"""Interactive Data Visualization module querying live SQL datasets."""

from __future__ import annotations

import html
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database.connection import engine, get_db
from database.repository import list_user_datasets, load_dataset_dataframe

IVORY_CORAL_PALETTE: List[str] = [
    "#F97360",
    "#F59E0B",
    "#0F766E",
    "#FB923C",
    "#475569",
    "#D97706",
]

CHART_TYPES: List[str] = [
    "Bar",
    "Horizontal Bar",
    "Stacked Bar",
    "Line",
    "Area",
    "Pie / Donut",
    "Scatter Plot",
    "Histogram",
    "Box Plot",
    "Treemap",
    "Correlation Heatmap",
]

AGGREGATIONS: List[str] = ["SUM", "AVG", "COUNT", "MIN", "MAX", "Raw Values"]

PLOTLY_CONFIG: Dict[str, Any] = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],
}


def detect_column_types(df: pd.DataFrame) -> Dict[str, List[str]]:
    """Classify DataFrame columns into datetime, numeric, and categorical lists.

    Safely parses date-like string columns into pandas datetime values in-place.
    """
    datetime_cols: List[str] = []
    numeric_cols: List[str] = []
    categorical_cols: List[str] = []

    for col in df.columns:
        series = df[col]
        if pd.api.types.is_datetime64_any_dtype(series):
            datetime_cols.append(col)
            continue

        if pd.api.types.is_bool_dtype(series):
            categorical_cols.append(col)
            continue

        if pd.api.types.is_numeric_dtype(series):
            numeric_cols.append(col)
            continue

        non_null = series.dropna()
        if not non_null.empty:
            str_vals = non_null.astype(str).str.strip()
            purely_numeric_strings = str_vals.str.fullmatch(r"-?\d+(\.\d+)?").all()
            if not purely_numeric_strings:
                looks_like_date = any(
                    tok in str(col).lower() for tok in ("date", "time", "timestamp")
                )
                has_date_shape = (
                    str_vals.str.contains(
                        r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4})",
                        regex=True,
                    ).mean()
                    >= 0.7
                )
                if looks_like_date or has_date_shape:
                    converted = pd.to_datetime(non_null, errors="coerce", format="mixed")
                    valid_ratio = float(converted.notna().mean())
                    if (looks_like_date and valid_ratio >= 0.6) or (
                        has_date_shape and valid_ratio >= 0.85
                    ):
                        df[col] = pd.to_datetime(series, errors="coerce", format="mixed")
                        datetime_cols.append(col)
                        continue

        categorical_cols.append(col)

    return {
        "datetime": datetime_cols,
        "numeric": numeric_cols,
        "categorical": categorical_cols,
    }


def _display_label(col_name: str) -> str:
    """Format a snake_case SQL column name into a clean title label."""
    cleaned = re.sub(r"_col$", "", str(col_name))
    return cleaned.replace("_", " ").strip().title() or str(col_name)


def _format_metric(value: float, col_name: str = "") -> str:
    """Format numeric values cleanly with compact scaling for large totals."""
    if pd.isna(value):
        return "0"
    name_lower = col_name.lower()
    is_currency = any(
        tok in name_lower
        for tok in ("revenue", "profit", "sales", "price", "cost", "amount", "income")
    )
    is_rate = any(tok in name_lower for tok in ("discount", "margin", "rate", "pct"))

    if is_rate and abs(value) <= 1.0:
        return f"{value * 100:.1f}%"

    prefix = "$" if is_currency else ""
    abs_val = abs(value)
    if abs_val >= 1_000_000_000:
        return f"{prefix}{value / 1_000_000_000:,.2f}B"
    if abs_val >= 1_000_000:
        return f"{prefix}{value / 1_000_000:,.2f}M"
    if abs_val >= 10_000:
        return f"{prefix}{value:,.0f}"
    if float(value).is_integer():
        return f"{prefix}{int(value):,}"
    return f"{prefix}{value:,.2f}"


def _prioritize_metrics(numeric_cols: List[str]) -> List[str]:
    """Order numeric columns so business metrics appear before ID/index fields."""
    non_ids = [
        c
        for c in numeric_cols
        if c.lower() not in {"id", "index", "row_id"} and not c.lower().endswith("_id")
    ]
    ids = [c for c in numeric_cols if c not in non_ids]
    return non_ids + ids


def _prioritize_categories(df: pd.DataFrame, categorical_cols: List[str]) -> List[str]:
    """Order categorical columns by suitability for grouping charts (2-25 unique values)."""
    scored: List[Tuple[int, int, str]] = []
    for col in categorical_cols:
        nunique = int(df[col].nunique(dropna=True))
        if 2 <= nunique <= 25:
            tier = 0
        elif nunique > 25:
            tier = 1
        else:
            tier = 2
        scored.append((tier, nunique, col))
    scored.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[2] for item in scored]


def style_plotly_figure(
    fig: go.Figure,
    title: str,
    height: int = 380,
    show_legend: bool = True,
    xaxis_title: Optional[str] = None,
    yaxis_title: Optional[str] = None,
) -> go.Figure:
    """Apply the Ivory & Coral design tokens cleanly to any Plotly figure."""
    bottom_margin = 82 if show_legend else 50
    fig.update_layout(
        title=dict(
            text=title,
            x=0.01,
            xanchor="left",
            y=0.96,
            yanchor="top",
            font=dict(family="Inter, sans-serif", size=15, color="#1C1917"),
        ),
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", size=12, color="#1C1917"),
        colorway=IVORY_CORAL_PALETTE,
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.20,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=11, color="#44403C"),
            title_text="",
        ),
        margin=dict(l=54, r=24, t=68, b=bottom_margin),
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#EFEAE2",
            font=dict(family="Inter, sans-serif", size=12, color="#1C1917"),
        ),
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#EFEAE2",
        tickfont=dict(color="#44403C", size=11),
        title_font=dict(color="#6B7280", size=12),
        automargin=True,
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="#F3EFE8",
        zerolinecolor="#EFEAE2",
        linecolor="#EFEAE2",
        tickfont=dict(color="#44403C", size=11),
        title_font=dict(color="#6B7280", size=12),
        automargin=True,
    )
    if xaxis_title is not None:
        fig.update_xaxes(title_text=xaxis_title)
    if yaxis_title is not None:
        fig.update_yaxes(title_text=yaxis_title)
    return fig


def _render_no_dataset_empty_state() -> None:
    """Display a clean prompt to import data when no SQL datasets exist yet."""
    st.markdown(
        (
            '<div class="empty-state-card">'
            '<div class="empty-state-icon">&#9636;</div>'
            '<div class="empty-state-title">No datasets available in SQL yet</div>'
            '<div class="empty-state-desc">'
            "Upload a CSV or Excel dataset in Import Data to unlock the Executive Dashboard "
            "and Custom Chart Explorer."
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    _, btn_col, _ = st.columns([1.2, 1, 1.2])
    with btn_col:
        if st.button(
            "Go to Import Data",
            key="viz_goto_import_btn",
            type="primary",
            width="stretch",
        ):
            st.session_state["current_page"] = "Import Data"
            st.query_params["page"] = "Import Data"
            st.rerun()


def _select_active_dataset() -> Optional[Tuple[int, str, str]]:
    """Render dataset switcher at the top and return `(id, filename, table_name)`."""
    user_id = int(st.session_state["user_id"])
    role = str(st.session_state.get("user_role", "analyst"))

    with get_db() as db:
        datasets = list_user_datasets(db, user_id=user_id, role=role)

    if not datasets:
        _render_no_dataset_empty_state()
        return None

    ds_map = {ds.id: ds for ds in datasets}
    active_id = st.session_state.get("active_dataset_id")
    if active_id not in ds_map:
        active_id = datasets[0].id
        ds_default = datasets[0]
        st.session_state["active_dataset_id"] = ds_default.id
        st.session_state["active_dataset_name"] = ds_default.original_filename
        st.session_state["active_table_name"] = ds_default.table_name
        st.session_state["active_dataset_dims"] = (
            f"{ds_default.row_count:,} rows × {ds_default.col_count} cols"
        )

    options = [ds.id for ds in datasets]
    default_idx = options.index(active_id)

    with st.container(border=True):
        sel_col, meta_col = st.columns([2.2, 1.4], gap="medium")
        with sel_col:
            selected_id = st.selectbox(
                "Active SQL Dataset",
                options=options,
                index=default_idx,
                format_func=lambda ds_id: (
                    f"{ds_map[ds_id].original_filename} "
                    f"({ds_map[ds_id].row_count:,} rows × {ds_map[ds_id].col_count} cols)"
                ),
                key="viz_dataset_switcher",
            )
        selected_ds = ds_map[selected_id]
        if selected_ds.id != st.session_state.get("active_dataset_id"):
            st.session_state["active_dataset_id"] = selected_ds.id
            st.session_state["active_dataset_name"] = selected_ds.original_filename
            st.session_state["active_table_name"] = selected_ds.table_name
            st.session_state["active_dataset_dims"] = (
                f"{selected_ds.row_count:,} rows × {selected_ds.col_count} cols"
            )
            st.session_state["viz_pending_toast"] = (
                f"Active dataset switched to '{selected_ds.original_filename}'."
            )
            st.rerun()

        with meta_col:
            st.markdown(
                (
                    '<div style="padding-top: 0.45rem;">'
                    '<div class="kpi-label" style="font-size: 0.72rem; margin-bottom: 0.2rem;">SQL Source Table</div>'
                    f'<div style="font-size: 0.86rem; font-weight: 600; color: #1C1917;"><code>{html.escape(selected_ds.table_name)}</code></div>'
                    "</div>"
                ),
                unsafe_allow_html=True,
            )

    return selected_ds.id, selected_ds.original_filename, selected_ds.table_name


def _render_filter_bar(
    df: pd.DataFrame,
    schema: Dict[str, List[str]],
    dataset_id: int,
    dataset_name: str,
) -> pd.DataFrame:
    """Render collapsible filter bar and store filtered DataFrame + summary in session state."""
    datetime_cols = schema["datetime"]
    cat_cols = _prioritize_categories(df, schema["categorical"])[:3]

    filter_key_prefix = f"viz_flt_{dataset_id}"
    date_key = f"{filter_key_prefix}_date"
    cat_keys = [f"{filter_key_prefix}_cat_{c}" for c in cat_cols]

    filtered = df.copy()
    filter_summary: Dict[str, Any] = {
        "dataset_id": dataset_id,
        "dataset_name": dataset_name,
        "total_rows": int(len(df)),
        "date_column": None,
        "date_range": None,
        "category_filters": {},
    }

    has_filters = bool(datetime_cols or cat_cols)
    if not has_filters:
        filter_summary["filtered_rows"] = int(len(filtered))
        st.session_state["filtered_df"] = filtered
        st.session_state["filter_summary"] = filter_summary
        st.session_state["active_dataset_schema"] = schema
        return filtered

    with st.expander("Filter Bar (Date & Category Scope)", expanded=False):
        top_left, top_right = st.columns([3.2, 0.9], gap="medium")
        with top_left:
            st.caption(
                "Filter records below; all charts, KPIs, and insights update dynamically."
            )
        with top_right:
            if st.button(
                "Reset Filters",
                key=f"{filter_key_prefix}_reset",
                type="secondary",
                width="stretch",
            ):
                st.session_state.pop(date_key, None)
                for ck in cat_keys:
                    st.session_state.pop(ck, None)
                st.session_state["viz_pending_toast"] = (
                    "Filters reset — showing full dataset."
                )
                st.rerun()

        cols_needed = (1 if datetime_cols else 0) + len(cat_cols)
        filter_cols = st.columns(max(1, cols_needed), gap="medium")
        col_idx = 0

        if datetime_cols:
            date_col = datetime_cols[0]
            valid_dates = filtered[date_col].dropna()
            if not valid_dates.empty:
                min_d = valid_dates.min().date()
                max_d = valid_dates.max().date()
                with filter_cols[col_idx]:
                    selected_range = st.date_input(
                        f"{_display_label(date_col)} Range",
                        value=(min_d, max_d),
                        min_value=min_d,
                        max_value=max_d,
                        key=date_key,
                    )
                if isinstance(selected_range, (tuple, list)) and len(selected_range) == 2:
                    start_d, end_d = selected_range
                    if start_d > end_d:
                        start_d, end_d = end_d, start_d
                    mask = filtered[date_col].dt.date.between(start_d, end_d)
                    filtered = filtered[mask]
                    filter_summary["date_column"] = date_col
                    filter_summary["date_range"] = (str(start_d), str(end_d))
                elif hasattr(selected_range, "year"):
                    mask = filtered[date_col].dt.date == selected_range
                    filtered = filtered[mask]
                    filter_summary["date_column"] = date_col
                    filter_summary["date_range"] = (
                        str(selected_range),
                        str(selected_range),
                    )
            col_idx += 1

        for c_name, c_key in zip(cat_cols, cat_keys):
            unique_vals = sorted(
                df[c_name].dropna().astype(str).unique().tolist()
            )[:200]
            with filter_cols[col_idx]:
                picked = st.multiselect(
                    _display_label(c_name),
                    options=unique_vals,
                    default=[],
                    placeholder="All values",
                    key=c_key,
                )
            if picked:
                filtered = filtered[filtered[c_name].astype(str).isin(picked)]
                filter_summary["category_filters"][c_name] = picked
            col_idx += 1

    filter_summary["filtered_rows"] = int(len(filtered))
    st.session_state["filtered_df"] = filtered
    st.session_state["filter_summary"] = filter_summary
    st.session_state["active_dataset_schema"] = schema
    return filtered


def _render_dashboard_kpis(
    filtered_df: pd.DataFrame,
    total_rows: int,
    prioritized_metrics: List[str],
) -> None:
    """Render 4 KPI summary cards for filtered records and top 3 numeric metrics."""
    cards: List[Tuple[str, str, str, str]] = [
        (
            "Filtered Records",
            "Scope",
            f"{len(filtered_df):,}",
            f"of {total_rows:,} total rows ({(len(filtered_df) / max(1, total_rows)) * 100:.1f}%)",
        )
    ]

    for metric in prioritized_metrics[:3]:
        series = pd.to_numeric(filtered_df[metric], errors="coerce").dropna()
        total_val = float(series.sum()) if not series.empty else 0.0
        avg_val = float(series.mean()) if not series.empty else 0.0
        cards.append(
            (
                _display_label(metric),
                "Metric",
                _format_metric(total_val, metric),
                f"Avg: {_format_metric(avg_val, metric)}",
            )
        )

    while len(cards) < 4:
        cards.append(
            ("Active Columns", "Schema", f"{len(filtered_df.columns)}", "Available fields")
        )

    cols = st.columns(4, gap="medium")
    for col_ctx, (label, badge, value, caption) in zip(cols, cards):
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


def _aggregate_time_series(
    df: pd.DataFrame,
    date_col: str,
    metric_col: Optional[str],
) -> Tuple[pd.DataFrame, str]:
    """Aggregate a metric (or record count) cleanly by day, week, or month."""
    work = df.dropna(subset=[date_col]).copy()
    if work.empty:
        return pd.DataFrame(), "Period"

    span_days = int((work[date_col].max() - work[date_col].min()).days)
    if span_days <= 45:
        granularity = "Day"
        work["period"] = work[date_col].dt.to_period("D").dt.to_timestamp()
    elif span_days <= 180:
        granularity = "Week"
        work["period"] = work[date_col].dt.to_period("W").dt.start_time
    else:
        granularity = "Month"
        work["period"] = work[date_col].dt.to_period("M").dt.to_timestamp()

    if metric_col is None:
        grouped = work.groupby("period", as_index=False).size().rename(columns={"size": "value"})
    else:
        grouped = (
            work.groupby("period", as_index=False)[metric_col]
            .sum()
            .rename(columns={metric_col: "value"})
        )
    grouped = grouped.sort_values("period")
    return grouped, granularity


def compute_business_insights(
    filtered_df: pd.DataFrame,
    total_rows: int,
    dataset_name: str,
    primary_metric: Optional[str],
    secondary_metric: Optional[str],
    primary_cat: Optional[str],
    date_col: Optional[str],
) -> List[Tuple[str, str]]:
    """Compute 4-6 dynamic business insights as `(title, body)` tuples."""
    insights: List[Tuple[str, str]] = [
        (
            "Dataset Scope",
            f"Analyzing {len(filtered_df):,} of {total_rows:,} rows from {dataset_name}.",
        )
    ]

    if primary_metric is not None:
        s_primary = pd.to_numeric(filtered_df[primary_metric], errors="coerce").dropna()
        if not s_primary.empty:
            p_sum = float(s_primary.sum())
            p_avg = float(s_primary.mean())
            p_med = float(s_primary.median())
            insights.append(
                (
                    f"{_display_label(primary_metric)} Performance",
                    f"Total of {_format_metric(p_sum, primary_metric)} with an average of "
                    f"{_format_metric(p_avg, primary_metric)} and median of "
                    f"{_format_metric(p_med, primary_metric)} per record.",
                )
            )

            if primary_cat is not None:
                cat_grp = (
                    filtered_df.dropna(subset=[primary_cat])
                    .groupby(primary_cat, as_index=False)[primary_metric]
                    .sum()
                    .sort_values(primary_metric, ascending=False)
                )
                if not cat_grp.empty and p_sum != 0:
                    top_cat = str(cat_grp.iloc[0][primary_cat])
                    top_val = float(cat_grp.iloc[0][primary_metric])
                    share_pct = (top_val / p_sum) * 100.0
                    insights.append(
                        (
                            f"Top {_display_label(primary_cat)}",
                            f"{top_cat} leads with {_format_metric(top_val, primary_metric)} "
                            f"({share_pct:.1f}% share of total {_display_label(primary_metric).lower()}).",
                        )
                    )

            if date_col is not None:
                ts_df, gran = _aggregate_time_series(filtered_df, date_col, primary_metric)
                if len(ts_df) >= 2:
                    peak_row = ts_df.loc[ts_df["value"].idxmax()]
                    low_row = ts_df.loc[ts_df["value"].idxmin()]
                    fmt = "%Y-%m-%d" if gran != "Month" else "%b %Y"
                    peak_lbl = peak_row["period"].strftime(fmt)
                    low_lbl = low_row["period"].strftime(fmt)
                    insights.append(
                        (
                            f"Peak & Low {gran}",
                            f"Highest {_display_label(primary_metric)} occurred in {peak_lbl} "
                            f"({_format_metric(float(peak_row['value']), primary_metric)}), while the lowest was in "
                            f"{low_lbl} ({_format_metric(float(low_row['value']), primary_metric)}).",
                        )
                    )

            if secondary_metric is not None:
                s_sec = pd.to_numeric(filtered_df[secondary_metric], errors="coerce").dropna()
                if not s_sec.empty:
                    sec_sum = float(s_sec.sum())
                    sec_avg = float(s_sec.mean())
                    if (
                        "profit" in secondary_metric.lower()
                        and "revenue" in primary_metric.lower()
                        and p_sum != 0
                    ):
                        margin = (sec_sum / p_sum) * 100.0
                        insights.append(
                            (
                                "Profitability Summary",
                                f"{_display_label(secondary_metric)} totaled "
                                f"{_format_metric(sec_sum, secondary_metric)} "
                                f"(overall margin of {margin:.1f}%, avg {_format_metric(sec_avg, secondary_metric)}).",
                            )
                        )
                    else:
                        insights.append(
                            (
                                f"Secondary Metric ({_display_label(secondary_metric)})",
                                f"Total of {_format_metric(sec_sum, secondary_metric)} and average of "
                                f"{_format_metric(sec_avg, secondary_metric)} per record.",
                            )
                        )
    elif primary_cat is not None:
        vc = filtered_df[primary_cat].dropna().astype(str).value_counts()
        if not vc.empty:
            insights.append(
                (
                    f"Leading {_display_label(primary_cat)}",
                    f"{vc.index[0]} accounts for {int(vc.iloc[0]):,} records "
                    f"({(vc.iloc[0] / max(1, len(filtered_df))) * 100:.1f}%).",
                )
            )

    return insights


def _render_insights_card(
    filtered_df: pd.DataFrame,
    total_rows: int,
    dataset_name: str,
    primary_metric: Optional[str],
    secondary_metric: Optional[str],
    primary_cat: Optional[str],
    date_col: Optional[str],
) -> None:
    """Dynamically compute and render 4-6 executive business insights."""
    insights = compute_business_insights(
        filtered_df=filtered_df,
        total_rows=total_rows,
        dataset_name=dataset_name,
        primary_metric=primary_metric,
        secondary_metric=secondary_metric,
        primary_cat=primary_cat,
        date_col=date_col,
    )
    items_html = "".join(
        f"<li style='margin-bottom:0.45rem; color:#44403C;'>"
        f"<strong>{html.escape(title)}:</strong> {html.escape(body)}</li>"
        for title, body in insights
    )
    st.markdown(
        (
            '<div class="saas-panel">'
            '<div class="kpi-label" style="margin-bottom: 0.65rem;">Key Business Insights</div>'
            f'<ul style="margin: 0; padding-left: 1.2rem; line-height: 1.55;">{items_html}</ul>'
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _build_category_agg(
    df: pd.DataFrame,
    cat_col: str,
    metric_col: Optional[str],
) -> pd.DataFrame:
    """Aggregate a DataFrame by `cat_col` for executive dashboard bar/donut charts."""
    work = df.dropna(subset=[cat_col]).copy()
    work[cat_col] = work[cat_col].astype(str)
    if metric_col is None:
        agg = work.groupby(cat_col, as_index=False).size().rename(columns={"size": "value"})
    else:
        agg = (
            work.groupby(cat_col, as_index=False)[metric_col]
            .sum()
            .rename(columns={metric_col: "value"})
        )
    return agg.sort_values("value", ascending=False)


def _render_executive_dashboard(
    filtered_df: pd.DataFrame,
    total_rows: int,
    dataset_name: str,
    schema: Dict[str, List[str]],
) -> None:
    """Render Tab 1: auto-generated 4 KPI cards, 2x2 chart grid, and key insights."""
    prioritized_metrics = _prioritize_metrics(schema["numeric"])
    prioritized_cats = _prioritize_categories(filtered_df, schema["categorical"])
    date_col = schema["datetime"][0] if schema["datetime"] else None

    _render_dashboard_kpis(filtered_df, total_rows, prioritized_metrics)
    st.markdown("<div style='height: 0.9rem;'></div>", unsafe_allow_html=True)

    ctrl1, ctrl2 = st.columns(2, gap="medium")
    with ctrl1:
        if prioritized_metrics:
            selected_metric: Optional[str] = st.selectbox(
                "Primary Dashboard Metric",
                options=prioritized_metrics,
                format_func=_display_label,
                key="exec_dash_metric",
            )
        else:
            selected_metric = None
            st.caption("No numeric metrics detected; displaying record counts.")

    with ctrl2:
        if prioritized_cats:
            selected_cat: Optional[str] = st.selectbox(
                "Primary Breakdown Dimension",
                options=prioritized_cats,
                format_func=_display_label,
                key="exec_dash_cat",
            )
        else:
            selected_cat = None
            st.caption("No categorical dimensions detected for breakdown charts.")

    metric_label = _display_label(selected_metric) if selected_metric else "Record Count"

    # Row 1: Trend Over Time + Category Performance
    r1_c1, r1_c2 = st.columns(2, gap="medium")
    with r1_c1:
        with st.container(border=True):
            if date_col is not None:
                ts_df, granularity = _aggregate_time_series(
                    filtered_df, date_col, selected_metric
                )
                if not ts_df.empty:
                    fig_trend = go.Figure(
                        go.Scatter(
                            x=ts_df["period"],
                            y=ts_df["value"],
                            mode="lines+markers",
                            name=metric_label,
                            line=dict(color="#F97360", width=2.8),
                            marker=dict(color="#F97360", size=6),
                            fill="tozeroy",
                            fillcolor="rgba(249, 115, 96, 0.14)",
                        )
                    )
                    style_plotly_figure(
                        fig_trend,
                        title=f"{metric_label} Trend by {granularity}",
                        show_legend=False,
                        xaxis_title=_display_label(date_col),
                        yaxis_title=metric_label,
                    )
                    st.plotly_chart(fig_trend, width="stretch", config=PLOTLY_CONFIG)
                else:
                    st.info("No valid date values available to plot trend.")
            elif selected_cat is not None:
                top_bar = _build_category_agg(filtered_df, selected_cat, selected_metric).head(10)
                fig_rank = px.bar(
                    top_bar,
                    x=selected_cat,
                    y="value",
                    color_discrete_sequence=["#F97360"],
                )
                style_plotly_figure(
                    fig_rank,
                    title=f"Top {_display_label(selected_cat)} by {metric_label}",
                    show_legend=False,
                    xaxis_title=_display_label(selected_cat),
                    yaxis_title=metric_label,
                )
                st.plotly_chart(fig_rank, width="stretch", config=PLOTLY_CONFIG)
            else:
                st.info("Add a date or category column to display trend comparisons.")

    with r1_c2:
        with st.container(border=True):
            if selected_cat is not None:
                cat_agg = _build_category_agg(filtered_df, selected_cat, selected_metric).head(10)
                cat_agg = cat_agg.sort_values("value", ascending=True)
                fig_hbar = px.bar(
                    cat_agg,
                    x="value",
                    y=selected_cat,
                    orientation="h",
                    color_discrete_sequence=["#0F766E"],
                )
                style_plotly_figure(
                    fig_hbar,
                    title=f"{_display_label(selected_cat)} Performance ({metric_label})",
                    show_legend=False,
                    xaxis_title=metric_label,
                    yaxis_title="",
                )
                st.plotly_chart(fig_hbar, width="stretch", config=PLOTLY_CONFIG)
            elif len(prioritized_metrics) >= 2:
                totals = pd.DataFrame(
                    [
                        {
                            "Metric": _display_label(m),
                            "Total": float(pd.to_numeric(filtered_df[m], errors="coerce").sum()),
                        }
                        for m in prioritized_metrics[:6]
                    ]
                )
                fig_metrics = px.bar(
                    totals,
                    x="Total",
                    y="Metric",
                    orientation="h",
                    color_discrete_sequence=["#0F766E"],
                )
                style_plotly_figure(
                    fig_metrics,
                    title="Metric Totals Comparison",
                    show_legend=False,
                    xaxis_title="Total",
                    yaxis_title="",
                )
                st.plotly_chart(fig_metrics, width="stretch", config=PLOTLY_CONFIG)
            else:
                st.info("No categorical dimension available for ranking.")

    # Row 2: Share Breakdown + Metric Distribution
    r2_c1, r2_c2 = st.columns(2, gap="medium")
    with r2_c1:
        with st.container(border=True):
            if selected_cat is not None:
                share_df = _build_category_agg(filtered_df, selected_cat, selected_metric)
                share_df = share_df[share_df["value"] > 0]
                if len(share_df) > 6:
                    top_slices = share_df.iloc[:6].copy()
                    other_sum = float(share_df.iloc[6:]["value"].sum())
                    other_row = pd.DataFrame([{selected_cat: "Other", "value": other_sum}])
                    share_df = pd.concat([top_slices, other_row], ignore_index=True)

                if not share_df.empty:
                    fig_donut = px.pie(
                        share_df,
                        names=selected_cat,
                        values="value",
                        hole=0.52,
                        color_discrete_sequence=IVORY_CORAL_PALETTE,
                    )
                    fig_donut.update_traces(textposition="inside", textinfo="percent")
                    style_plotly_figure(
                        fig_donut,
                        title=f"{metric_label} Share by {_display_label(selected_cat)}",
                        show_legend=True,
                    )
                    st.plotly_chart(fig_donut, width="stretch", config=PLOTLY_CONFIG)
                else:
                    st.info("Positive values are required to display proportional share.")
            else:
                st.info("No categorical dimension available for share breakdown.")

    with r2_c2:
        with st.container(border=True):
            if selected_metric is not None:
                hist_series = pd.to_numeric(filtered_df[selected_metric], errors="coerce").dropna()
                if not hist_series.empty:
                    fig_hist = px.histogram(
                        filtered_df.dropna(subset=[selected_metric]),
                        x=selected_metric,
                        nbins=24,
                        color_discrete_sequence=["#F59E0B"],
                    )
                    style_plotly_figure(
                        fig_hist,
                        title=f"{metric_label} Distribution",
                        show_legend=False,
                        xaxis_title=metric_label,
                        yaxis_title="Frequency",
                    )
                    st.plotly_chart(fig_hist, width="stretch", config=PLOTLY_CONFIG)
                else:
                    st.info("No numeric values available to plot distribution.")
            elif selected_cat is not None:
                vc_df = (
                    filtered_df[selected_cat]
                    .astype(str)
                    .value_counts()
                    .head(12)
                    .reset_index()
                )
                vc_df.columns = [selected_cat, "Count"]
                fig_cat_dist = px.bar(
                    vc_df,
                    x=selected_cat,
                    y="Count",
                    color_discrete_sequence=["#F59E0B"],
                )
                style_plotly_figure(
                    fig_cat_dist,
                    title=f"{_display_label(selected_cat)} Record Frequency",
                    show_legend=False,
                    xaxis_title=_display_label(selected_cat),
                    yaxis_title="Records",
                )
                st.plotly_chart(fig_cat_dist, width="stretch", config=PLOTLY_CONFIG)

    secondary_metric = (
        prioritized_metrics[1]
        if len(prioritized_metrics) >= 2 and prioritized_metrics[1] != selected_metric
        else (
            prioritized_metrics[0]
            if prioritized_metrics and prioritized_metrics[0] != selected_metric
            else None
        )
    )
    _render_insights_card(
        filtered_df=filtered_df,
        total_rows=total_rows,
        dataset_name=dataset_name,
        primary_metric=selected_metric,
        secondary_metric=secondary_metric,
        primary_cat=selected_cat,
        date_col=date_col,
    )


def _aggregate_custom_data(
    df: pd.DataFrame,
    x_col: str,
    y_col: Optional[str],
    color_col: Optional[str],
    agg_mode: str,
) -> Tuple[pd.DataFrame, str]:
    """Aggregate DataFrame for the Custom Chart Explorer."""
    if agg_mode == "Raw Values" or y_col is None:
        cols = [x_col]
        if y_col and y_col not in cols:
            cols.append(y_col)
        if color_col and color_col not in cols:
            cols.append(color_col)
        return df[cols].dropna(subset=[x_col]).copy(), (y_col or "Record Count")

    group_cols = [x_col]
    if color_col and color_col != x_col:
        group_cols.append(color_col)

    work = df.dropna(subset=[x_col]).copy()
    if agg_mode == "COUNT":
        summary = work.groupby(group_cols, as_index=False)[y_col].count()
        return summary, f"Count of {_display_label(y_col)}"

    agg_map = {"SUM": "sum", "AVG": "mean", "MIN": "min", "MAX": "max"}
    func_name = agg_map.get(agg_mode, "sum")
    summary = work.groupby(group_cols, as_index=False)[y_col].agg(func_name)
    return summary, f"{agg_mode} of {_display_label(y_col)}"


def _render_custom_explorer(
    filtered_df: pd.DataFrame,
    schema: Dict[str, List[str]],
) -> None:
    """Render Tab 2: Custom Chart Explorer with 11 chart types and summary table."""
    all_cols = list(filtered_df.columns)
    numeric_cols = _prioritize_metrics(schema["numeric"])
    categorical_cols = _prioritize_categories(filtered_df, schema["categorical"])
    datetime_cols = schema["datetime"]

    x_candidates = datetime_cols + categorical_cols + numeric_cols
    if not x_candidates:
        x_candidates = all_cols

    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns([1.2, 1.1, 1.1, 1.1, 0.9], gap="small")
        with c1:
            chart_type = st.selectbox("Chart Type", CHART_TYPES, key="custom_chart_type")
        with c2:
            x_col = st.selectbox(
                "X-Axis / Dimension",
                x_candidates,
                format_func=_display_label,
                key="custom_x_col",
            )
        with c3:
            y_options = numeric_cols if numeric_cols else all_cols
            y_disabled = chart_type in {"Histogram", "Correlation Heatmap"}
            y_col = st.selectbox(
                "Y-Axis / Metric",
                y_options,
                format_func=_display_label,
                disabled=y_disabled,
                key="custom_y_col",
            )
        with c4:
            color_options = ["None"] + [
                c for c in (categorical_cols + datetime_cols) if c != x_col
            ]
            color_disabled = chart_type in {"Pie / Donut", "Correlation Heatmap"}
            color_choice = st.selectbox(
                "Color / Group By",
                color_options,
                format_func=lambda v: "None" if v == "None" else _display_label(v),
                disabled=color_disabled,
                key="custom_color_col",
            )
        with c5:
            agg_disabled = chart_type in {
                "Scatter Plot",
                "Histogram",
                "Box Plot",
                "Correlation Heatmap",
            }
            agg_mode = st.selectbox(
                "Aggregation",
                AGGREGATIONS,
                disabled=agg_disabled,
                key="custom_agg_mode",
            )

    color_col = None if (color_choice == "None" or color_disabled) else color_choice

    custom_sig = (chart_type, x_col, y_col, color_col, agg_mode)
    prev_custom_sig = st.session_state.get("viz_last_custom_sig")
    if prev_custom_sig is not None and prev_custom_sig != custom_sig:
        st.toast(f"Chart updated: {chart_type} ({agg_mode})", icon="📊")
    st.session_state["viz_last_custom_sig"] = custom_sig

    summary_df: pd.DataFrame
    fig: Optional[go.Figure] = None

    if chart_type == "Correlation Heatmap":
        if len(numeric_cols) < 2:
            st.info(
                "Correlation Heatmap requires at least 2 numeric columns in the dataset."
            )
            return
        corr_df = filtered_df[numeric_cols].corr(numeric_only=True).round(3)
        summary_df = corr_df.reset_index().rename(columns={"index": "Metric"})
        fig = px.imshow(
            corr_df,
            text_auto=".2f",
            color_continuous_scale=[[0.0, "#0F766E"], [0.5, "#FAF7F2"], [1.0, "#F97360"]],
            aspect="auto",
        )
        style_plotly_figure(
            fig,
            title="Numeric Correlation Matrix",
            height=430,
            show_legend=False,
            xaxis_title="",
            yaxis_title="",
        )
    elif chart_type == "Histogram":
        target_col = x_col
        summary_df = (
            filtered_df[[target_col]]
            .dropna()
            .describe()
            .reset_index()
            .rename(columns={"index": "Statistic"})
        )
        fig = px.histogram(
            filtered_df.dropna(subset=[target_col]),
            x=target_col,
            color=color_col,
            nbins=25,
            color_discrete_sequence=IVORY_CORAL_PALETTE,
        )
        style_plotly_figure(
            fig,
            title=f"Distribution of {_display_label(target_col)}",
            height=430,
            show_legend=bool(color_col),
            xaxis_title=_display_label(target_col),
            yaxis_title="Count",
        )
    elif chart_type == "Box Plot":
        if not numeric_cols:
            st.info("Box Plot requires a numeric Y-Axis column.")
            return
        summary_df = (
            filtered_df[[x_col, y_col]]
            .dropna()
            .groupby(x_col, as_index=False)[y_col]
            .agg(["count", "min", "median", "mean", "max"])
            .reset_index()
        )
        fig = px.box(
            filtered_df.dropna(subset=[x_col, y_col]),
            x=x_col,
            y=y_col,
            color=color_col,
            color_discrete_sequence=IVORY_CORAL_PALETTE,
        )
        style_plotly_figure(
            fig,
            title=f"{_display_label(y_col)} Spread by {_display_label(x_col)}",
            height=430,
            show_legend=bool(color_col),
            xaxis_title=_display_label(x_col),
            yaxis_title=_display_label(y_col),
        )
    elif chart_type == "Scatter Plot":
        if not numeric_cols:
            st.info("Scatter Plot requires a numeric Y-Axis column.")
            return
        cols = [x_col, y_col] + ([color_col] if color_col else [])
        summary_df = filtered_df[cols].dropna().head(500)
        fig = px.scatter(
            summary_df,
            x=x_col,
            y=y_col,
            color=color_col,
            color_discrete_sequence=IVORY_CORAL_PALETTE,
        )
        style_plotly_figure(
            fig,
            title=f"{_display_label(y_col)} vs {_display_label(x_col)}",
            height=430,
            show_legend=bool(color_col),
            xaxis_title=_display_label(x_col),
            yaxis_title=_display_label(y_col),
        )
    else:
        if y_col not in numeric_cols and agg_mode != "COUNT":
            st.info("Select a numeric Y-Axis metric or choose COUNT aggregation.")
            return

        summary_df, y_axis_label = _aggregate_custom_data(
            filtered_df, x_col=x_col, y_col=y_col, color_col=color_col, agg_mode=agg_mode
        )
        if summary_df.empty:
            st.info("No records available for the selected axis combination.")
            return

        if chart_type in {"Line", "Area"}:
            summary_df = summary_df.sort_values(x_col)

        if chart_type == "Bar":
            fig = px.bar(
                summary_df,
                x=x_col,
                y=y_col,
                color=color_col,
                barmode="group",
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} by {_display_label(x_col)}",
                height=430,
                show_legend=bool(color_col),
                xaxis_title=_display_label(x_col),
                yaxis_title=y_axis_label,
            )
        elif chart_type == "Stacked Bar":
            fig = px.bar(
                summary_df,
                x=x_col,
                y=y_col,
                color=color_col,
                barmode="stack",
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"Stacked {y_axis_label} by {_display_label(x_col)}",
                height=430,
                show_legend=bool(color_col),
                xaxis_title=_display_label(x_col),
                yaxis_title=y_axis_label,
            )
        elif chart_type == "Horizontal Bar":
            ordered = summary_df.sort_values(y_col, ascending=True).tail(20)
            fig = px.bar(
                ordered,
                x=y_col,
                y=x_col,
                color=color_col,
                orientation="h",
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} by {_display_label(x_col)}",
                height=440,
                show_legend=bool(color_col),
                xaxis_title=y_axis_label,
                yaxis_title="",
            )
        elif chart_type == "Line":
            fig = px.line(
                summary_df,
                x=x_col,
                y=y_col,
                color=color_col,
                markers=True,
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} over {_display_label(x_col)}",
                height=430,
                show_legend=bool(color_col),
                xaxis_title=_display_label(x_col),
                yaxis_title=y_axis_label,
            )
        elif chart_type == "Area":
            fig = px.area(
                summary_df,
                x=x_col,
                y=y_col,
                color=color_col,
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} Area by {_display_label(x_col)}",
                height=430,
                show_legend=bool(color_col),
                xaxis_title=_display_label(x_col),
                yaxis_title=y_axis_label,
            )
        elif chart_type == "Pie / Donut":
            pos_df = summary_df[
                pd.to_numeric(summary_df[y_col], errors="coerce") > 0
            ].copy()
            if pos_df.empty:
                st.info("Pie / Donut charts require positive values.")
                return
            fig = px.pie(
                pos_df,
                names=x_col,
                values=y_col,
                hole=0.48,
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            fig.update_traces(textposition="inside", textinfo="percent")
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} Share by {_display_label(x_col)}",
                height=430,
                show_legend=True,
            )
        elif chart_type == "Treemap":
            pos_df = summary_df[
                pd.to_numeric(summary_df[y_col], errors="coerce") > 0
            ].copy()
            if pos_df.empty:
                st.info("Treemap charts require positive values.")
                return
            path_cols = [x_col] + ([color_col] if color_col else [])
            fig = px.treemap(
                pos_df,
                path=path_cols,
                values=y_col,
                color_discrete_sequence=IVORY_CORAL_PALETTE,
            )
            style_plotly_figure(
                fig,
                title=f"{y_axis_label} Hierarchy",
                height=450,
                show_legend=False,
            )

    if fig is not None:
        with st.container(border=True):
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

        with st.expander("Aggregated Data Summary", expanded=False):
            display_df = summary_df.copy()
            for col in display_df.columns:
                if display_df[col].dtype == "object":
                    display_df[col] = display_df[col].astype(str)
            st.dataframe(display_df, width="stretch", hide_index=True)


def render_visualization_page() -> None:
    """Render the complete Interactive Data Visualization studio."""
    if st.session_state.get("viz_pending_toast"):
        st.toast(st.session_state.pop("viz_pending_toast"), icon="✨")

    st.markdown(
        (
            '<div class="page-header">'
            '<div class="page-kicker">Analytics Studio</div>'
            '<h1 class="page-title">Visualize</h1>'
            '<p class="page-subtitle">'
            "Explore executive KPIs, auto-detected trends, and custom multi-dimensional charts from live SQL tables."
            "</p>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )

    selection = _select_active_dataset()
    if selection is None:
        return

    dataset_id, dataset_name, table_name = selection
    try:
        with get_db() as db:
            raw_df = load_dataset_dataframe(engine, table_name, db=db)
    except Exception as exc:
        st.error(f"Could not load SQL dataset '{table_name}': {exc}")
        return

    if raw_df.empty:
        st.warning("The selected SQL table contains zero rows.")
        return

    typed_df = raw_df.copy()
    schema = detect_column_types(typed_df)
    filtered_df = _render_filter_bar(typed_df, schema, dataset_id, dataset_name)

    if filtered_df.empty:
        st.warning(
            "No records match the current filter selection. Adjust or reset filters above."
        )
        return

    exec_tab, custom_tab = st.tabs(
        ["Executive Dashboard", "Custom Chart Explorer (Visualize Any Way)"]
    )
    with exec_tab:
        _render_executive_dashboard(
            filtered_df=filtered_df,
            total_rows=len(typed_df),
            dataset_name=dataset_name,
            schema=schema,
        )
    with custom_tab:
        _render_custom_explorer(filtered_df=filtered_df, schema=schema)
