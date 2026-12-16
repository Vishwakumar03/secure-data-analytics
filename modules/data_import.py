"""Data Import module for CSV and Excel ingestion into real SQL tables."""

from __future__ import annotations

import html
import io
from typing import Any, List, Optional, Tuple

import pandas as pd
import streamlit as st

from database.connection import engine, get_db
from database.models import User
from database.repository import (
    delete_dataset,
    list_user_datasets,
    load_dataset_dataframe,
    sanitize_column_names,
    save_dataframe_to_sql,
)
from utils.storage import StorageManager

MISSING_STRATEGIES: List[str] = [
    "Keep",
    "Drop rows",
    "Fill numeric with median & text with 'Unknown'",
]


def _read_csv_bytes(raw_bytes: bytes) -> pd.DataFrame:
    """Parse CSV bytes with UTF-8 and Latin-1 fallback."""
    try:
        return pd.read_csv(io.BytesIO(raw_bytes), encoding="utf-8")
    except UnicodeDecodeError:
        return pd.read_csv(io.BytesIO(raw_bytes), encoding="latin-1")


def _auto_parse_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Parse likely date/time string columns safely without altering numeric data."""
    parsed_df = df.copy()
    for col in parsed_df.columns:
        series = parsed_df[col]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            continue
        if pd.api.types.is_datetime64_any_dtype(series):
            continue

        non_null = series.dropna()
        if non_null.empty:
            continue

        str_vals = non_null.astype(str).str.strip()
        if str_vals.str.fullmatch(r"-?\d+(\.\d+)?").all():
            continue

        looks_like_date_col = any(
            token in str(col).lower() for token in ("date", "time", "timestamp")
        )
        has_date_shape = (
            str_vals.str.contains(
                r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})",
                regex=True,
            ).mean()
            >= 0.7
        )
        if not (looks_like_date_col or has_date_shape):
            continue

        converted = pd.to_datetime(non_null, errors="coerce", format="mixed")
        success_ratio = float(converted.notna().mean())

        if (looks_like_date_col and success_ratio >= 0.6) or (
            has_date_shape and success_ratio >= 0.85
        ):
            parsed_df[col] = pd.to_datetime(series, errors="coerce", format="mixed")

    return parsed_df


def apply_cleaning_options(
    raw_df: pd.DataFrame,
    drop_duplicates: bool,
    missing_strategy: str,
    parse_dates: bool,
) -> pd.DataFrame:
    """Apply interactive data cleaning rules to a copied DataFrame."""
    df = raw_df.copy()

    if drop_duplicates:
        df = df.drop_duplicates().reset_index(drop=True)

    if missing_strategy == "Drop rows":
        df = df.dropna().reset_index(drop=True)
    elif missing_strategy == "Fill numeric with median & text with 'Unknown'":
        for col in df.columns:
            if not df[col].isna().any():
                continue
            if pd.api.types.is_numeric_dtype(df[col]):
                median_val = df[col].median()
                fill_val = 0 if pd.isna(median_val) else median_val
                df[col] = df[col].fillna(fill_val)
            elif pd.api.types.is_datetime64_any_dtype(df[col]):
                continue
            else:
                df[col] = df[col].astype("object").fillna("Unknown")

    if parse_dates:
        df = _auto_parse_dates(df)

    return df


def _detected_type_label(series: pd.Series) -> str:
    """Return a clean human-readable column type label."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "Datetime"
    if pd.api.types.is_bool_dtype(series):
        return "Boolean"
    if pd.api.types.is_integer_dtype(series):
        return "Integer"
    if pd.api.types.is_float_dtype(series):
        return "Decimal"
    return "Text"


def _read_uploaded_file() -> Tuple[Optional[pd.DataFrame], Optional[str], float, Optional[bytes], Optional[str]]:
    """Render file uploader (plus Excel sheet selector) and return parsed DataFrame."""
    uploaded_file = st.file_uploader(
        "Upload CSV or Excel File",
        type=["csv", "xlsx", "xls"],
        key="dataset_file_uploader",
        help="Accepted formats: .csv, .xlsx, .xls",
    )

    if uploaded_file is None:
        return None, None, 0.0, None, None

    raw_bytes = uploaded_file.getvalue()
    filename = uploaded_file.name
    file_size_kb = len(raw_bytes) / 1024.0
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    selected_sheet: Optional[str] = None

    try:
        if ext == "csv":
            df = _read_csv_bytes(raw_bytes)
        elif ext in {"xlsx", "xls"}:
            excel_file = pd.ExcelFile(io.BytesIO(raw_bytes))
            sheets = excel_file.sheet_names
            selected_sheet = str(sheets[0])
            if len(sheets) > 1:
                selected_sheet = str(
                    st.selectbox(
                        "Select Excel Sheet",
                        options=sheets,
                        key="excel_sheet_selector",
                    )
                )
            df = pd.read_excel(excel_file, sheet_name=selected_sheet)
        else:
            st.error(f"Unsupported file format: .{ext}")
            return None, None, 0.0, None, None
    except ImportError:
        st.error(
            "Excel support requires openpyxl (or xlrd for legacy binary .xls files). "
            "Please upload a .xlsx or .csv file."
        )
        return None, None, 0.0, None, None
    except Exception as exc:
        st.error(f"Could not read '{filename}': {exc}")
        return None, None, 0.0, None, None

    return df, filename, file_size_kb, raw_bytes, selected_sheet


def _render_preview_kpis(df: pd.DataFrame) -> None:
    """Render 4 Ivory & Coral preview KPI cards for the cleaned DataFrame."""
    total_rows = int(len(df))
    total_cols = int(len(df.columns))
    missing_vals = int(df.isna().sum().sum())
    duplicate_rows = int(df.duplicated().sum())

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    cards = [
        (c1, "Total Rows", "Records", f"{total_rows:,}", "Rows ready for SQL"),
        (c2, "Total Columns", "Schema", f"{total_cols:,}", "Sanitized SQL fields"),
        (c3, "Missing Values", "Quality", f"{missing_vals:,}", "Null cells remaining"),
        (c4, "Duplicate Rows", "Quality", f"{duplicate_rows:,}", "Exact duplicate records"),
    ]
    for col_ctx, label, badge, value, caption in cards:
        with col_ctx:
            st.markdown(
                (
                    '<div class="kpi-card">'
                    '<div class="kpi-top">'
                    f'<span class="kpi-label">{html.escape(label)}</span>'
                    f'<span class="kpi-badge">{html.escape(badge)}</span>'
                    "</div>"
                    f'<div class="kpi-value">{html.escape(value)}</div>'
                    f'<div class="kpi-caption">{html.escape(caption)}</div>'
                    "</div>"
                ),
                unsafe_allow_html=True,
            )


def _render_schema_summary(df: pd.DataFrame) -> None:
    """Render column schema summary table mapping Original Name to Sanitized SQL Name."""
    sql_names = sanitize_column_names(df.columns)
    rows = [
        {
            "Original Name": str(orig_col),
            "Sanitized SQL Name": sql_col,
            "Detected Type": _detected_type_label(df[orig_col]),
            "Null Count": int(df[orig_col].isna().sum()),
        }
        for orig_col, sql_col in zip(df.columns, sql_names)
    ]

    with st.container(border=True):
        st.markdown("**Column Schema Summary**")
        st.dataframe(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
        )


@st.dialog("Dataset Saved Successfully")
def _show_dataset_saved_dialog(info: dict) -> None:
    """Render confirmation modal after persisting a dataset into SQL."""
    st.markdown(
        (
            '<div style="padding: 0.3rem 0 0.9rem 0;">'
            '<div style="font-size: 0.95rem; color: #44403C; margin-bottom: 0.75rem;">'
            "Your cleaned dataset is now persisted in SQL and set as the active dataset."
            "</div>"
            '<div class="profile-chip" style="margin: 0;">'
            f'<div class="profile-name">{html.escape(str(info["filename"]))}</div>'
            f'<div style="font-size: 0.84rem; color: #6B7280; margin-bottom: 0.35rem;">'
            f'SQL Table: <code>{html.escape(str(info["table_name"]))}</code>'
            "</div>"
            f'<span class="role-badge">{info["rows"]:,} rows &times; {info["cols"]} columns</span>'
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    b1, b2 = st.columns(2, gap="small")
    with b1:
        if st.button(
            "Open in Visualize",
            key="import_modal_goto_viz_btn",
            type="primary",
            width="stretch",
        ):
            st.session_state.pop("import_saved_modal_info", None)
            st.session_state["current_page"] = "Visualize"
            st.query_params["page"] = "Visualize"
            st.rerun()
    with b2:
        if st.button(
            "Done",
            key="import_modal_done_btn",
            type="secondary",
            width="stretch",
        ):
            st.session_state.pop("import_saved_modal_info", None)
            st.rerun()


def _render_upload_tab() -> None:
    """Render Upload New File workflow tab."""
    if st.session_state.get("pending_import_toast"):
        st.toast(st.session_state.pop("pending_import_toast"), icon="✅")

    if st.session_state.get("import_saved_modal_info"):
        _show_dataset_saved_dialog(st.session_state["import_saved_modal_info"])

    if st.session_state.get("import_success_msg"):
        st.success(st.session_state.pop("import_success_msg"))

    with st.container(border=True):
        raw_df, filename, file_size_kb, raw_bytes, selected_sheet = _read_uploaded_file()

    if raw_df is None or filename is None or raw_bytes is None:
        st.markdown(
            (
                '<div class="empty-state-card">'
                '<div class="empty-state-icon">&#8679;</div>'
                '<div class="empty-state-title">Upload a CSV or Excel dataset</div>'
                '<div class="empty-state-desc">'
                "Select a .csv, .xlsx, or .xls file above to inspect its schema, apply optional "
                "data-cleaning rules, and save it as a governed SQL table."
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )
        return

    with st.container(border=True):
        st.markdown("**Data Cleaning Options**")
        opt1, opt2, opt3 = st.columns([1, 1.4, 1], gap="medium")
        with opt1:
            drop_dups = st.checkbox(
                "Drop duplicate rows",
                value=False,
                key="clean_drop_dups",
            )
        with opt2:
            missing_strategy = st.selectbox(
                "Handle missing values",
                options=MISSING_STRATEGIES,
                key="clean_missing_strategy",
            )
        with opt3:
            parse_dates = st.checkbox(
                "Auto-parse date columns",
                value=True,
                key="clean_parse_dates",
            )

    cleaned_df = apply_cleaning_options(
        raw_df=raw_df,
        drop_duplicates=drop_dups,
        missing_strategy=missing_strategy,
        parse_dates=parse_dates,
    )

    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
    _render_preview_kpis(cleaned_df)
    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
    _render_schema_summary(cleaned_df)

    with st.container(border=True):
        st.markdown(f"**Data Preview: {filename}** (showing up to 100 rows)")
        st.dataframe(
            cleaned_df.head(100),
            width="stretch",
            hide_index=True,
        )

    current_import_sig = (
        filename,
        int(len(raw_bytes)),
        selected_sheet,
        bool(drop_dups),
        str(missing_strategy),
        bool(parse_dates),
    )
    already_saved = st.session_state.get("last_saved_import_sig") == current_import_sig

    if st.button(
        "Saved to SQL ✓" if already_saved else "Save Dataset to SQL Database",
        type="primary",
        width="stretch",
        key="save_dataset_to_sql_btn",
        disabled=already_saved,
    ):
        if cleaned_df.empty:
            st.error("Cannot save an empty dataset after cleaning filters.")
            return

        user_id = int(st.session_state["user_id"])
        storage = StorageManager()
        try:
            storage.save_file(user_id=user_id, filename=filename, data=raw_bytes)
            with get_db() as db:
                saved = save_dataframe_to_sql(
                    engine=engine,
                    db=db,
                    user_id=user_id,
                    df=cleaned_df,
                    original_filename=filename,
                    file_size_kb=file_size_kb,
                )
        except Exception as exc:
            st.error(f"Failed to save dataset to SQL: {exc}")
            return

        st.session_state["last_saved_import_sig"] = current_import_sig
        st.session_state["active_dataset_id"] = saved.id
        st.session_state["active_dataset_name"] = saved.original_filename
        st.session_state["active_table_name"] = saved.table_name
        st.session_state["active_dataset_dims"] = (
            f"{saved.row_count:,} rows × {saved.col_count} cols"
        )
        st.session_state["preview_dataset_id"] = saved.id
        st.session_state["import_saved_modal_info"] = {
            "filename": saved.original_filename,
            "table_name": saved.table_name,
            "rows": saved.row_count,
            "cols": saved.col_count,
        }
        st.session_state["pending_import_toast"] = (
            f"Saved '{saved.original_filename}' to SQL ({saved.row_count:,} rows)."
        )
        st.session_state["import_success_msg"] = (
            f"Saved '{saved.original_filename}' ({saved.row_count:,} rows, "
            f"{saved.col_count} columns) to SQL table '{saved.table_name}'."
        )
        st.rerun()


def _render_saved_datasets_tab() -> None:
    """Render stored SQL datasets with Set Active, Preview, and Delete actions."""
    user_id = int(st.session_state["user_id"])
    role = str(st.session_state.get("user_role", "analyst"))
    active_id = st.session_state.get("active_dataset_id")
    preview_id = st.session_state.get("preview_dataset_id")

    with get_db() as db:
        datasets = list_user_datasets(db, user_id=user_id, role=role)
        owner_map = {u.id: u.username for u in db.query(User).all()}

    if not datasets:
        st.markdown(
            (
                '<div class="empty-state-card">'
                '<div class="empty-state-icon">&#9636;</div>'
                '<div class="empty-state-title">No saved datasets in SQL yet</div>'
                '<div class="empty-state-desc">'
                "Upload a CSV or Excel file on the Upload New File tab to create your first SQL dataset."
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )
        return

    ds_by_id = {ds.id: ds for ds in datasets}

    for ds in datasets:
        is_active = ds.id == active_id
        uploaded_str = (
            ds.uploaded_at.strftime("%Y-%m-%d %H:%M UTC")
            if ds.uploaded_at
            else "-"
        )
        owner_name = owner_map.get(ds.user_id, f"User #{ds.user_id}")
        badge_html = (
            '<span class="kpi-badge">Active Dataset</span>'
            if is_active
            else '<span class="role-badge">SQL Table</span>'
        )

        with st.container(border=True):
            info_col, act_col, prev_col, del_col = st.columns(
                [3.0, 0.85, 0.75, 0.75], gap="small"
            )
            with info_col:
                st.markdown(
                    (
                        '<div style="display:flex; align-items:center; gap:0.6rem; margin-bottom:0.25rem;">'
                        f'<span style="font-size:1rem; font-weight:700; color:#1C1917;">{html.escape(ds.original_filename)}</span>'
                        f"{badge_html}"
                        "</div>"
                        '<div style="font-size:0.84rem; color:#6B7280;">'
                        f'Table: <code>{html.escape(ds.table_name)}</code> &middot; '
                        f"{ds.row_count:,} rows &times; {ds.col_count} cols &middot; "
                        f"{ds.file_size_kb:.1f} KB &middot; "
                        f"Owner: {html.escape(owner_name)} &middot; "
                        f"Uploaded: {html.escape(uploaded_str)}"
                        "</div>"
                    ),
                    unsafe_allow_html=True,
                )

            with act_col:
                if st.button(
                    "Active" if is_active else "Set Active",
                    key=f"set_active_ds_{ds.id}",
                    type="primary" if is_active else "secondary",
                    width="stretch",
                    disabled=is_active,
                ):
                    try:
                        with get_db() as db:
                            loaded_df = load_dataset_dataframe(engine, ds.table_name, db=db)
                        st.session_state["active_dataset_id"] = ds.id
                        st.session_state["active_dataset_name"] = ds.original_filename
                        st.session_state["active_table_name"] = ds.table_name
                        st.session_state["active_dataset_dims"] = (
                            f"{len(loaded_df):,} rows × {len(loaded_df.columns)} cols"
                        )
                        st.session_state["preview_dataset_id"] = ds.id
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Failed to load dataset: {exc}")

            with prev_col:
                if st.button(
                    "Preview",
                    key=f"preview_ds_{ds.id}",
                    type="secondary",
                    width="stretch",
                ):
                    st.session_state["preview_dataset_id"] = (
                        None if preview_id == ds.id else ds.id
                    )
                    st.rerun()

            with del_col:
                if st.button(
                    "Delete",
                    key=f"delete_ds_{ds.id}",
                    type="secondary",
                    width="stretch",
                ):
                    with get_db() as db:
                        ok_del, msg_del = delete_dataset(
                            engine=engine,
                            db=db,
                            dataset_id=ds.id,
                            user_id=user_id,
                            role=role,
                        )
                    if ok_del:
                        if st.session_state.get("active_dataset_id") == ds.id:
                            for k in (
                                "active_dataset_id",
                                "active_dataset_name",
                                "active_table_name",
                                "active_dataset_dims",
                            ):
                                st.session_state.pop(k, None)
                        if st.session_state.get("preview_dataset_id") == ds.id:
                            st.session_state.pop("preview_dataset_id", None)
                        st.rerun()
                    else:
                        st.error(msg_del)

    target_preview_ds = ds_by_id.get(preview_id) or ds_by_id.get(active_id)
    if target_preview_ds is not None:
        try:
            with get_db() as db:
                preview_df = load_dataset_dataframe(
                    engine, target_preview_ds.table_name, db=db
                )
            with st.container(border=True):
                st.markdown(
                    f"**SQL Table Preview: {target_preview_ds.original_filename}** "
                    f"(`{target_preview_ds.table_name}`)"
                )
                st.dataframe(preview_df.head(25), width="stretch", hide_index=True)
        except Exception as exc:
            st.warning(f"Could not preview dataset: {exc}")


def render_data_import_page() -> None:
    """Render the complete Import Data workspace view."""
    st.markdown(
        (
            '<div class="page-header">'
            '<div class="page-kicker">Data Ingestion</div>'
            '<h1 class="page-title">Import Data</h1>'
            '<p class="page-subtitle">'
            "Upload CSV or Excel datasets, inspect schema quality, and persist sanitized tables into SQL."
            "</p>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )

    upload_tab, saved_tab = st.tabs(["Upload New File", "Saved Datasets in SQL"])
    with upload_tab:
        _render_upload_tab()
    with saved_tab:
        _render_saved_datasets_tab()
