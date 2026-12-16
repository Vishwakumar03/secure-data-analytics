"""Branded Executive PDF Report Builder and Filtered CSV/Excel Export module."""

from __future__ import annotations

import html
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from fpdf import FPDF  # noqa: E402
from sqlalchemy import desc  # noqa: E402

from auth.security import log_activity  # noqa: E402
from database.connection import engine, get_db  # noqa: E402
from database.models import ActivityLog, User  # noqa: E402
from database.repository import list_user_datasets, load_dataset_dataframe  # noqa: E402
from modules.visualization import (  # noqa: E402
    _aggregate_time_series,
    _build_category_agg,
    _display_label,
    _format_metric,
    _prioritize_categories,
    _prioritize_metrics,
    compute_business_insights,
    detect_column_types,
)

# Ivory & Coral RGB tuples for FPDF
RGB_IVORY = (250, 247, 242)
RGB_WHITE = (255, 255, 255)
RGB_BORDER = (239, 234, 226)
RGB_CORAL = (249, 115, 96)
RGB_CHARCOAL = (28, 25, 23)
RGB_SECONDARY = (68, 64, 60)
RGB_MUTED = (107, 114, 128)


def _pdf_safe_text(value: Any, max_len: Optional[int] = None) -> str:
    """Convert arbitrary values to Latin-1 safe text for standard PDF fonts."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        text = "-"
    else:
        text = str(value)

    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00d7": "x",
        "\u00b7": "|",
        "\u2026": "...",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)

    text = " ".join(text.split())
    text = text.encode("latin-1", "replace").decode("latin-1")

    if max_len is not None and len(text) > max_len:
        if max_len <= 3:
            return text[:max_len]
        return text[: max_len - 3] + "..."
    return text


class ExecutivePDF(FPDF):
    """Branded Ivory & Coral executive report PDF document."""

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(*RGB_BORDER)
        self.line(14, self.get_y(), 196, self.get_y())
        self.set_y(-11)
        self.set_font("Helvetica", size=8)
        self.set_text_color(*RGB_MUTED)
        self.cell(120, 6, "Secure Data Analyst - Confidential Report", align="L")
        self.cell(0, 6, f"Page {self.page_no()}/{{nb}}", align="R")


def _render_matplotlib_category_chart(
    df: pd.DataFrame,
    primary_cat: Optional[str],
    primary_metric: Optional[str],
    numeric_cols: List[str],
) -> bytes:
    """Render a 200-DPI Ivory & Coral horizontal category bar chart as PNG bytes."""
    fig, ax = plt.subplots(figsize=(6.2, 3.6), dpi=200)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    metric_label = _display_label(primary_metric) if primary_metric else "Record Count"

    if primary_cat is not None:
        agg = _build_category_agg(df, primary_cat, primary_metric).head(8)
        agg = agg.sort_values("value", ascending=True)
        labels = [_pdf_safe_text(v, max_len=20) for v in agg[primary_cat]]
        values = agg["value"].astype(float).tolist()
        ax.barh(labels, values, color="#F97360", height=0.62, edgecolor="none")
        ax.set_title(
            f"Top {_display_label(primary_cat)} by {metric_label}",
            loc="left",
            fontsize=11,
            fontweight="bold",
            color="#1C1917",
            pad=10,
        )
        ax.set_xlabel(metric_label, fontsize=9, color="#6B7280")
    elif numeric_cols:
        cols = numeric_cols[:6]
        labels = [_pdf_safe_text(_display_label(c), max_len=18) for c in cols]
        values = [float(pd.to_numeric(df[c], errors="coerce").sum()) for c in cols]
        ax.barh(labels, values, color="#F97360", height=0.6, edgecolor="none")
        ax.set_title(
            "Metric Totals Overview",
            loc="left",
            fontsize=11,
            fontweight="bold",
            color="#1C1917",
            pad=10,
        )
    else:
        ax.text(
            0.5,
            0.5,
            f"Total Records: {len(df):,}",
            ha="center",
            va="center",
            fontsize=12,
            color="#1C1917",
        )
        ax.set_axis_off()

    ax.grid(axis="x", color="#F3EFE8", linestyle="-", linewidth=0.9)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#EFEAE2")
    ax.tick_params(colors="#44403C", labelsize=8.5)

    fig.tight_layout(pad=1.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return buf.getvalue()


def _render_matplotlib_secondary_chart(
    df: pd.DataFrame,
    date_col: Optional[str],
    primary_metric: Optional[str],
    primary_cat: Optional[str],
) -> bytes:
    """Render a 200-DPI Ivory & Coral trend line or distribution histogram as PNG bytes."""
    fig, ax = plt.subplots(figsize=(6.2, 3.6), dpi=200)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#FFFFFF")

    metric_label = _display_label(primary_metric) if primary_metric else "Record Count"
    plotted_trend = False

    if date_col is not None:
        ts_df, gran = _aggregate_time_series(df, date_col, primary_metric)
        if len(ts_df) >= 2:
            ax.plot(
                ts_df["period"],
                ts_df["value"],
                color="#F97360",
                linewidth=2.2,
                marker="o",
                markersize=4,
            )
            ax.fill_between(ts_df["period"], ts_df["value"], color="#F97360", alpha=0.14)
            ax.set_title(
                f"{metric_label} Trend by {gran}",
                loc="left",
                fontsize=11,
                fontweight="bold",
                color="#1C1917",
                pad=10,
            )
            ax.set_ylabel(metric_label, fontsize=9, color="#6B7280")
            ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
            ax.xaxis.set_major_formatter(
                mdates.ConciseDateFormatter(ax.xaxis.get_major_locator())
            )
            plotted_trend = True

    if not plotted_trend:
        if primary_metric is not None:
            series = pd.to_numeric(df[primary_metric], errors="coerce").dropna()
            if not series.empty:
                ax.hist(
                    series,
                    bins=min(20, max(5, series.nunique())),
                    color="#F59E0B",
                    edgecolor="#FFFFFF",
                )
                ax.set_title(
                    f"{metric_label} Distribution",
                    loc="left",
                    fontsize=11,
                    fontweight="bold",
                    color="#1C1917",
                    pad=10,
                )
                ax.set_xlabel(metric_label, fontsize=9, color="#6B7280")
                ax.set_ylabel("Frequency", fontsize=9, color="#6B7280")
            else:
                ax.text(
                    0.5, 0.5, "No numeric data", ha="center", va="center", color="#6B7280"
                )
        elif primary_cat is not None:
            vc = df[primary_cat].dropna().astype(str).value_counts().head(8)
            ax.bar(
                [_pdf_safe_text(v, max_len=14) for v in vc.index],
                vc.values,
                color="#0F766E",
            )
            ax.set_title(
                f"{_display_label(primary_cat)} Frequency",
                loc="left",
                fontsize=11,
                fontweight="bold",
                color="#1C1917",
                pad=10,
            )
            plt.setp(ax.get_xticklabels(), rotation=25, ha="right")

    ax.grid(axis="y", color="#F3EFE8", linestyle="-", linewidth=0.9)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#EFEAE2")
    ax.tick_params(colors="#44403C", labelsize=8.5)

    fig.tight_layout(pad=1.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return buf.getvalue()


def build_executive_pdf(
    df: pd.DataFrame,
    schema: Dict[str, List[str]],
    dataset_name: str,
    report_title: str,
    executive_notes: str,
    generated_by: str,
    primary_metric: Optional[str],
    primary_cat: Optional[str],
    include_kpis: bool = True,
    include_charts: bool = True,
    include_insights: bool = True,
    include_table: bool = True,
    total_source_rows: Optional[int] = None,
    scope_mode: str = "Full SQL Table",
) -> bytes:
    """Assemble a branded Ivory & Coral executive PDF report in memory."""
    pdf = ExecutivePDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_margins(left=14, top=14, right=14)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    printable_w = 182.0
    timestamp_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    safe_title = _pdf_safe_text(
        report_title.strip() or "Executive Analytics Report", max_len=70
    )
    safe_notes = (
        _pdf_safe_text(executive_notes.strip(), max_len=240)
        if executive_notes.strip()
        else ""
    )
    safe_ds = _pdf_safe_text(dataset_name, max_len=55)
    safe_user = _pdf_safe_text(generated_by, max_len=35)

    # 1. Branded Header Banner
    banner_y = pdf.get_y()
    banner_h = 30.0 if not safe_notes else 38.0
    pdf.set_fill_color(*RGB_IVORY)
    pdf.set_draw_color(*RGB_BORDER)
    pdf.rect(14, banner_y, printable_w, banner_h, style="DF")

    pdf.set_fill_color(*RGB_CORAL)
    pdf.rect(14, banner_y, 3.5, banner_h, style="F")

    pdf.set_xy(21, banner_y + 4)
    pdf.set_font("Helvetica", style="B", size=8.5)
    pdf.set_text_color(*RGB_CORAL)
    pdf.cell(0, 4.5, "SECURE DATA ANALYST  |  EXECUTIVE BRIEFING")

    pdf.set_xy(21, banner_y + 9.5)
    pdf.set_font("Helvetica", style="B", size=16)
    pdf.set_text_color(*RGB_CHARCOAL)
    pdf.cell(printable_w - 10, 7.5, safe_title)

    meta_y = banner_y + 18.5
    if safe_notes:
        pdf.set_xy(21, banner_y + 17.5)
        pdf.set_font("Helvetica", size=9)
        pdf.set_text_color(*RGB_SECONDARY)
        pdf.multi_cell(printable_w - 12, 4.5, safe_notes)
        meta_y = banner_y + banner_h - 7.5

    pdf.set_xy(21, meta_y)
    pdf.set_font("Helvetica", size=8.5)
    pdf.set_text_color(*RGB_MUTED)
    pdf.cell(
        printable_w - 12,
        4.5,
        f"Dataset: {safe_ds}   |   Generated by: {safe_user}   |   {timestamp_str}",
    )
    pdf.set_y(banner_y + banner_h + 6)

    # 2. 4-Box KPI Summary Strip
    if include_kpis:
        kpi_y = pdf.get_y()
        gap = 4.0
        box_w = (printable_w - 3 * gap) / 4.0
        box_h = 24.0

        if primary_metric is not None:
            s_m = pd.to_numeric(df[primary_metric], errors="coerce").dropna()
            total_str = _pdf_safe_text(
                _format_metric(float(s_m.sum()) if not s_m.empty else 0.0, primary_metric),
                16,
            )
            avg_str = _pdf_safe_text(
                _format_metric(float(s_m.mean()) if not s_m.empty else 0.0, primary_metric),
                16,
            )
            metric_hdr = _pdf_safe_text(_display_label(primary_metric).upper(), 18)
        else:
            total_str = f"{len(df.columns)}"
            avg_str = f"{(1.0 - df.isna().mean().mean()) * 100:.1f}%"
            metric_hdr = "COLUMNS"

        top_cat_val = "N/A"
        top_cat_sub = "No category field"
        if primary_cat is not None:
            agg_cat = _build_category_agg(df, primary_cat, primary_metric)
            if not agg_cat.empty:
                top_cat_val = _pdf_safe_text(agg_cat.iloc[0][primary_cat], 15)
                denom = float(agg_cat["value"].sum())
                share = (
                    (float(agg_cat.iloc[0]["value"]) / denom * 100.0) if denom else 0.0
                )
                top_cat_sub = f"{share:.1f}% of {_pdf_safe_text(_display_label(primary_cat), 12)}"

        total_rows_val = total_source_rows if total_source_rows is not None else len(df)
        if scope_mode == "Filtered View":
            records_scope_label = (
                f"Filtered export scope ({len(df):,} of {total_rows_val:,} rows)"
            )
        else:
            records_scope_label = "Full SQL table scope"

        kpi_boxes = [
            ("TOTAL RECORDS", f"{len(df):,}", records_scope_label),
            (metric_hdr, total_str, "Aggregate total"),
            ("AVERAGE / RECORD", avg_str, "Mean per record"),
            ("TOP CATEGORY", top_cat_val, top_cat_sub),
        ]

        for idx, (lbl, val, sub) in enumerate(kpi_boxes):
            bx = 14 + idx * (box_w + gap)
            pdf.set_fill_color(*RGB_WHITE)
            pdf.set_draw_color(*RGB_BORDER)
            pdf.rect(bx, kpi_y, box_w, box_h, style="DF")
            pdf.set_fill_color(*RGB_CORAL)
            pdf.rect(bx, kpi_y, box_w, 1.4, style="F")

            pdf.set_xy(bx + 2.5, kpi_y + 3)
            pdf.set_font("Helvetica", style="B", size=7)
            pdf.set_text_color(*RGB_MUTED)
            pdf.cell(box_w - 5, 3.5, _pdf_safe_text(lbl, 20))

            pdf.set_xy(bx + 2.5, kpi_y + 7.5)
            pdf.set_font("Helvetica", style="B", size=12)
            pdf.set_text_color(*RGB_CHARCOAL)
            pdf.cell(box_w - 5, 6, val)

            pdf.set_xy(bx + 2.0, kpi_y + 14.5)
            pdf.set_font("Helvetica", size=6.6)
            pdf.set_text_color(*RGB_MUTED)
            pdf.multi_cell(box_w - 4.0, 3.3, _pdf_safe_text(sub, 52))

        pdf.set_y(kpi_y + box_h + 6)

    # 3. 2 Crisp 200-DPI Matplotlib Charts
    date_col = schema["datetime"][0] if schema["datetime"] else None
    numeric_cols = _prioritize_metrics(schema["numeric"])
    if include_charts:
        if pdf.get_y() > 210:
            pdf.add_page()

        chart1_png = _render_matplotlib_category_chart(
            df, primary_cat, primary_metric, numeric_cols
        )
        chart2_png = _render_matplotlib_secondary_chart(
            df, date_col, primary_metric, primary_cat
        )

        chart_y = pdf.get_y()
        chart_w = 88.0
        chart_h = 52.0
        gap = printable_w - 2 * chart_w

        pdf.set_fill_color(*RGB_WHITE)
        pdf.set_draw_color(*RGB_BORDER)
        pdf.rect(14, chart_y, chart_w, chart_h + 3, style="DF")
        pdf.rect(14 + chart_w + gap, chart_y, chart_w, chart_h + 3, style="DF")

        pdf.image(io.BytesIO(chart1_png), x=15, y=chart_y + 1.5, w=chart_w - 2, h=chart_h)
        pdf.image(
            io.BytesIO(chart2_png),
            x=15 + chart_w + gap,
            y=chart_y + 1.5,
            w=chart_w - 2,
            h=chart_h,
        )
        pdf.set_y(chart_y + chart_h + 9)

    # 4. Key Business Insights
    if include_insights:
        if pdf.get_y() > 230:
            pdf.add_page()

        secondary_metric = (
            numeric_cols[1]
            if len(numeric_cols) >= 2 and numeric_cols[1] != primary_metric
            else (
                numeric_cols[0]
                if numeric_cols and numeric_cols[0] != primary_metric
                else None
            )
        )
        insights = compute_business_insights(
            filtered_df=df,
            total_rows=total_source_rows or len(df),
            dataset_name=dataset_name,
            primary_metric=primary_metric,
            secondary_metric=secondary_metric,
            primary_cat=primary_cat,
            date_col=date_col,
        )

        pdf.set_font("Helvetica", style="B", size=11.5)
        pdf.set_text_color(*RGB_CHARCOAL)
        pdf.cell(0, 6.5, "Key Business Insights", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*RGB_CORAL)
        pdf.line(14, pdf.get_y(), 52, pdf.get_y())
        pdf.ln(3)

        for title, body in insights:
            pdf.set_x(16)
            pdf.set_font("Helvetica", style="B", size=9)
            pdf.set_text_color(*RGB_CORAL)
            pdf.cell(4, 5, "*")
            pdf.set_text_color(*RGB_CHARCOAL)
            line_text = _pdf_safe_text(f"{title}: {body}", max_len=165)
            pdf.set_font("Helvetica", size=9)
            pdf.multi_cell(printable_w - 8, 5, line_text)
            pdf.ln(0.8)

        pdf.ln(3)

    # 5. Top 15 Rows Data Preview Table
    if include_table and not df.empty:
        if pdf.get_y() > 215:
            pdf.add_page()

        prioritized_cols: List[str] = []
        for candidate in (date_col, primary_cat, primary_metric):
            if candidate and candidate in df.columns and candidate not in prioritized_cols:
                prioritized_cols.append(candidate)
        for c in df.columns:
            if c not in prioritized_cols:
                prioritized_cols.append(c)

        max_cols = min(7, len(prioritized_cols))
        display_cols = prioritized_cols[:max_cols]
        preview_df = df[display_cols].head(15)

        pdf.set_font("Helvetica", style="B", size=11.5)
        pdf.set_text_color(*RGB_CHARCOAL)
        suffix = (
            f" (showing {max_cols} of {len(df.columns)} columns)"
            if len(df.columns) > max_cols
            else ""
        )
        pdf.cell(
            0,
            6.5,
            _pdf_safe_text(f"Data Sample Preview - Top {len(preview_df)} Rows{suffix}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_draw_color(*RGB_CORAL)
        pdf.line(14, pdf.get_y(), 58, pdf.get_y())
        pdf.ln(3)

        col_w = printable_w / max_cols
        max_chars = max(8, int(col_w * 0.45))

        pdf.set_fill_color(*RGB_CHARCOAL)
        pdf.set_text_color(*RGB_WHITE)
        pdf.set_draw_color(*RGB_BORDER)
        pdf.set_font("Helvetica", style="B", size=7.8)
        for col in display_cols:
            pdf.cell(
                col_w,
                7,
                _pdf_safe_text(_display_label(col), max_len=max_chars),
                border=1,
                fill=True,
                align="L",
            )
        pdf.ln()

        pdf.set_font("Helvetica", size=7.5)
        for row_idx, (_, row) in enumerate(preview_df.iterrows()):
            if pdf.get_y() > 272:
                pdf.add_page()
            fill_rgb = RGB_IVORY if row_idx % 2 == 1 else RGB_WHITE
            pdf.set_fill_color(*fill_rgb)
            pdf.set_text_color(*RGB_SECONDARY)
            for col in display_cols:
                val = row[col]
                if pd.api.types.is_datetime64_any_dtype(preview_df[col]) and pd.notna(val):
                    cell_str = val.strftime("%Y-%m-%d")
                elif isinstance(val, float) and not pd.isna(val):
                    cell_str = f"{val:,.2f}" if not val.is_integer() else f"{int(val):,}"
                else:
                    cell_str = _pdf_safe_text(val, max_len=max_chars)
                pdf.cell(
                    col_w,
                    6.2,
                    _pdf_safe_text(cell_str, max_len=max_chars),
                    border=1,
                    fill=True,
                    align="L",
                )
            pdf.ln()

    return bytes(pdf.output())


def build_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize DataFrame to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def build_excel_bytes(
    df: pd.DataFrame,
    schema: Dict[str, List[str]],
    dataset_name: str,
) -> bytes:
    """Build a multi-sheet Excel workbook (`Data` + `Summary_Stats`) in memory."""
    export_df = df.copy()
    for col in export_df.columns:
        if isinstance(export_df[col].dtype, pd.DatetimeTZDtype):
            export_df[col] = export_df[col].dt.tz_localize(None)

    summary_rows: List[Dict[str, Any]] = [
        {"Metric": "Source Dataset", "Value": dataset_name},
        {"Metric": "Exported Rows", "Value": int(len(export_df))},
        {"Metric": "Exported Columns", "Value": int(len(export_df.columns))},
        {
            "Metric": "Generated At (UTC)",
            "Value": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
        {"Metric": "", "Value": ""},
    ]

    numeric_cols = schema.get("numeric", [])
    if numeric_cols:
        desc_df = export_df[numeric_cols].describe().T.reset_index()
        desc_df = desc_df.rename(columns={"index": "Numeric Column"})
    else:
        desc_df = pd.DataFrame([{"Numeric Column": "No numeric columns detected"}])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        export_df.to_excel(writer, sheet_name="Data", index=False)
        pd.DataFrame(summary_rows).to_excel(
            writer, sheet_name="Summary_Stats", index=False, startrow=0
        )
        desc_df.to_excel(
            writer,
            sheet_name="Summary_Stats",
            index=False,
            startrow=len(summary_rows) + 2,
        )

    return buf.getvalue()


def _clear_generated_pdf() -> None:
    """Clear previously generated PDF bytes whenever scope, filters, or options change."""
    for key in (
        "generated_pdf_bytes",
        "generated_pdf_filename",
        "generated_pdf_dataset_id",
        "generated_pdf_rows",
        "generated_pdf_signature",
        "pdf_ready_modal_info",
        "pending_pdf_toast",
    ):
        st.session_state.pop(key, None)


def _log_export_event(user_id: int, action_type: str, details: str) -> None:
    """Callback invoked when a user downloads PDF, CSV, or Excel exports."""
    with get_db() as db:
        log_activity(
            db=db,
            user_id=int(user_id),
            action_type=action_type,
            details=details,
            status="success",
        )
    st.toast("Download started — your report/extract has been saved.", icon="📥")


@st.dialog("PDF Report Ready")
def _show_pdf_ready_dialog(info: Dict[str, Any]) -> None:
    """Display confirmation modal after generating an executive PDF report."""
    st.markdown(
        (
            '<div style="padding: 0.3rem 0 0.9rem 0;">'
            '<div style="font-size: 0.95rem; color: #44403C; margin-bottom: 0.75rem;">'
            "Your Ivory &amp; Coral executive PDF report is ready for download below."
            "</div>"
            '<div class="profile-chip" style="margin: 0;">'
            f'<div class="profile-name">{html.escape(str(info["filename"]))}</div>'
            f'<div style="font-size: 0.84rem; color: #6B7280; margin-bottom: 0.35rem;">'
            f'Source: {html.escape(str(info["dataset"]))}'
            "</div>"
            f'<span class="role-badge">{info["rows"]:,} rows &middot; {info["size_kb"]:.1f} KB</span>'
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )
    if st.button(
        "Got It",
        key="pdf_ready_modal_close_btn",
        type="primary",
        width="stretch",
    ):
        st.session_state.pop("pdf_ready_modal_info", None)
        st.rerun()


def _select_export_dataset() -> Optional[Tuple[int, str, str]]:
    """Render top dataset selector and return `(id, filename, table_name)`."""
    user_id = int(st.session_state["user_id"])
    role = str(st.session_state.get("user_role", "analyst"))

    with get_db() as db:
        datasets = list_user_datasets(db, user_id=user_id, role=role)

    if not datasets:
        st.markdown(
            (
                '<div class="empty-state-card">'
                '<div class="empty-state-icon">&#10515;</div>'
                '<div class="empty-state-title">No datasets available to export</div>'
                '<div class="empty-state-desc">'
                "Upload a CSV or Excel dataset in Import Data before generating executive PDF reports or data extracts."
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )
        _, btn_col, _ = st.columns([1.2, 1, 1.2])
        with btn_col:
            if st.button(
                "Go to Import Data",
                key="export_goto_import_btn",
                type="primary",
                width="stretch",
            ):
                st.session_state["current_page"] = "Import Data"
                st.query_params["page"] = "Import Data"
                st.rerun()
        return None

    ds_map = {ds.id: ds for ds in datasets}
    active_id = st.session_state.get("active_dataset_id")
    if active_id not in ds_map:
        active_id = datasets[0].id
        ds_def = datasets[0]
        st.session_state["active_dataset_id"] = ds_def.id
        st.session_state["active_dataset_name"] = ds_def.original_filename
        st.session_state["active_table_name"] = ds_def.table_name
        st.session_state["active_dataset_dims"] = (
            f"{ds_def.row_count:,} rows × {ds_def.col_count} cols"
        )

    options = [ds.id for ds in datasets]
    default_idx = options.index(active_id)

    with st.container(border=True):
        sel_col, mode_col = st.columns([2.0, 1.4], gap="medium")
        with sel_col:
            selected_id = st.selectbox(
                "Select Dataset to Export",
                options=options,
                index=default_idx,
                format_func=lambda ds_id: (
                    f"{ds_map[ds_id].original_filename} "
                    f"({ds_map[ds_id].row_count:,} rows × {ds_map[ds_id].col_count} cols)"
                ),
                key="export_dataset_switcher",
            )
        selected_ds = ds_map[selected_id]
        if selected_ds.id != st.session_state.get("active_dataset_id"):
            st.session_state["active_dataset_id"] = selected_ds.id
            st.session_state["active_dataset_name"] = selected_ds.original_filename
            st.session_state["active_table_name"] = selected_ds.table_name
            st.session_state["active_dataset_dims"] = (
                f"{selected_ds.row_count:,} rows × {selected_ds.col_count} cols"
            )
            _clear_generated_pdf()
            st.rerun()

        with mode_col:
            st.radio(
                "Export Scope",
                options=["Full SQL Table", "Filtered View"],
                horizontal=True,
                key="export_scope_mode",
                on_change=_clear_generated_pdf,
            )

    return selected_ds.id, selected_ds.original_filename, selected_ds.table_name


def _apply_export_filters(
    raw_df: pd.DataFrame,
    schema: Dict[str, List[str]],
    dataset_id: int,
) -> pd.DataFrame:
    """Apply optional date and category filters on the Export page."""
    if st.session_state.get("export_scope_mode") != "Filtered View":
        return raw_df

    filtered = raw_df.copy()
    viz_summary = st.session_state.get("filter_summary") or {}
    has_viz_filter = (
        viz_summary.get("dataset_id") == dataset_id
        and isinstance(st.session_state.get("filtered_df"), pd.DataFrame)
    )

    datetime_cols = schema["datetime"]
    cat_cols = _prioritize_categories(raw_df, schema["categorical"])[:2]

    with st.container(border=True):
        st.markdown("**Quick Export Filters**")
        if has_viz_filter:
            use_viz = st.checkbox(
                f"Reuse active Visualize filters ({len(st.session_state['filtered_df']):,} of {len(raw_df):,} rows)",
                value=True,
                key=f"export_reuse_viz_{dataset_id}",
                on_change=_clear_generated_pdf,
            )
            if use_viz:
                return st.session_state["filtered_df"].copy()

        cols_needed = (1 if datetime_cols else 0) + len(cat_cols)
        if cols_needed == 0:
            st.caption(
                "No date or category columns detected for filtering; exporting full table."
            )
            return filtered

        f_cols = st.columns(cols_needed, gap="medium")
        idx = 0
        if datetime_cols:
            date_col = datetime_cols[0]
            valid = filtered[date_col].dropna()
            if not valid.empty:
                min_d, max_d = valid.min().date(), valid.max().date()
                with f_cols[idx]:
                    picked_dates = st.date_input(
                        f"{_display_label(date_col)} Range",
                        value=(min_d, max_d),
                        min_value=min_d,
                        max_value=max_d,
                        key=f"exp_flt_{dataset_id}_date",
                        on_change=_clear_generated_pdf,
                    )
                if isinstance(picked_dates, (tuple, list)) and len(picked_dates) == 2:
                    s_d, e_d = picked_dates
                    if s_d > e_d:
                        s_d, e_d = e_d, s_d
                    filtered = filtered[filtered[date_col].dt.date.between(s_d, e_d)]
            idx += 1

        for cat_c in cat_cols:
            opts = sorted(raw_df[cat_c].dropna().astype(str).unique().tolist())[:200]
            with f_cols[idx]:
                picked_cats = st.multiselect(
                    _display_label(cat_c),
                    options=opts,
                    default=[],
                    placeholder="All values",
                    key=f"exp_flt_{dataset_id}_{cat_c}",
                    on_change=_clear_generated_pdf,
                )
            if picked_cats:
                filtered = filtered[filtered[cat_c].astype(str).isin(picked_cats)]
            idx += 1

    return filtered


def _render_recent_export_history() -> None:
    """Display recent EXPORT_% activity log rows at the bottom of the Export page."""
    with get_db() as db:
        rows = (
            db.query(ActivityLog, User.username)
            .outerjoin(User, ActivityLog.user_id == User.id)
            .filter(ActivityLog.action_type.like("EXPORT_%"))
            .order_by(desc(ActivityLog.timestamp), desc(ActivityLog.id))
            .limit(25)
            .all()
        )

    with st.container(border=True):
        st.markdown("**Recent Export History**")
        if not rows:
            st.caption(
                "No exports recorded yet. Generated PDF, CSV, and Excel downloads appear here."
            )
            return

        history_records = [
            {
                "Timestamp": log.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")
                if log.timestamp
                else "-",
                "User": uname or "Anonymous",
                "Action": log.action_type,
                "Details": log.details or "",
                "Status": log.status.upper(),
            }
            for log, uname in rows
        ]
        st.dataframe(pd.DataFrame(history_records), width="stretch", hide_index=True)


def render_report_export_page() -> None:
    """Render Executive PDF Report Builder and Filtered CSV/Excel Export view."""
    if st.session_state.get("pending_pdf_toast"):
        st.toast(st.session_state.pop("pending_pdf_toast"), icon="✅")

    if st.session_state.get("pdf_ready_modal_info"):
        _show_pdf_ready_dialog(st.session_state["pdf_ready_modal_info"])

    st.markdown(
        (
            '<div class="page-header">'
            '<div class="page-kicker">Reporting &amp; Extracts</div>'
            '<h1 class="page-title">Export Reports</h1>'
            '<p class="page-subtitle">'
            "Generate Ivory &amp; Coral executive PDF briefings and audited CSV or Excel data extracts."
            "</p>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )

    selection = _select_export_dataset()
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
    export_df = _apply_export_filters(typed_df, schema, dataset_id)

    if export_df.empty:
        st.warning("No rows match the selected export filter. Adjust your scope above.")
        return

    user_id = int(st.session_state["user_id"])
    username = str(st.session_state.get("username", "Analyst"))
    numeric_cols = _prioritize_metrics(schema["numeric"])
    cat_cols = _prioritize_categories(export_df, schema["categorical"])
    stem = Path(dataset_name).stem
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")

    # Section 1: Executive PDF Report Builder
    with st.container(border=True):
        st.markdown("### Executive PDF Report Builder")
        st.caption(
            f"Configure sections and generate a branded PDF briefing for **{dataset_name}** ({len(export_df):,} rows)."
        )

        r1_left, r1_right = st.columns([1.4, 1.0], gap="medium")
        with r1_left:
            report_title = st.text_input(
                "Report Title",
                value="Executive Analytics Report",
                key="pdf_report_title",
                on_change=_clear_generated_pdf,
            )
            executive_notes = st.text_area(
                "Executive Notes / Subtitle (Optional)",
                placeholder="Summarize key findings, reporting period, or stakeholder context...",
                height=86,
                key="pdf_executive_notes",
                on_change=_clear_generated_pdf,
            )
        with r1_right:
            primary_metric: Optional[str] = None
            if numeric_cols:
                primary_metric = st.selectbox(
                    "Primary Metric",
                    options=numeric_cols,
                    format_func=_display_label,
                    key="pdf_primary_metric",
                    on_change=_clear_generated_pdf,
                )
            else:
                st.caption("No numeric metrics detected; using record counts.")

            primary_cat: Optional[str] = None
            if cat_cols:
                primary_cat = st.selectbox(
                    "Breakdown Category",
                    options=cat_cols,
                    format_func=_display_label,
                    key="pdf_primary_category",
                    on_change=_clear_generated_pdf,
                )
            else:
                st.caption("No categorical columns detected.")

        chk1, chk2, chk3, chk4 = st.columns(4, gap="small")
        with chk1:
            inc_kpis = st.checkbox(
                "KPI Summary",
                value=True,
                key="pdf_inc_kpis",
                on_change=_clear_generated_pdf,
            )
        with chk2:
            inc_charts = st.checkbox(
                "Trend & Category Charts",
                value=True,
                key="pdf_inc_charts",
                on_change=_clear_generated_pdf,
            )
        with chk3:
            inc_insights = st.checkbox(
                "Auto-Generated Insights",
                value=True,
                key="pdf_inc_insights",
                on_change=_clear_generated_pdf,
            )
        with chk4:
            inc_table = st.checkbox(
                "Data Sample Table",
                value=True,
                key="pdf_inc_table",
                on_change=_clear_generated_pdf,
            )

        scope_mode = str(st.session_state.get("export_scope_mode", "Full SQL Table"))
        active_filter_state = (
            str(st.session_state.get(f"export_reuse_viz_{dataset_id}")),
            str(st.session_state.get(f"exp_flt_{dataset_id}_date")),
            tuple(
                (k, tuple(v) if isinstance(v, list) else str(v))
                for k, v in sorted(st.session_state.items())
                if k.startswith(f"exp_flt_{dataset_id}_")
            ),
            str(st.session_state.get("filter_summary") or {}),
        )
        current_pdf_signature = (
            dataset_id,
            scope_mode,
            active_filter_state,
            len(export_df),
            tuple(export_df.index[:5].tolist()),
            report_title,
            executive_notes,
            primary_metric,
            primary_cat,
            inc_kpis,
            inc_charts,
            inc_insights,
            inc_table,
        )
        if (
            st.session_state.get("generated_pdf_bytes") is not None
            and st.session_state.get("generated_pdf_signature") != current_pdf_signature
        ):
            _clear_generated_pdf()

        pdf_already_generated = bool(
            st.session_state.get("generated_pdf_bytes")
            and st.session_state.get("generated_pdf_signature") == current_pdf_signature
        )

        if st.button(
            "PDF Generated ✓" if pdf_already_generated else "Generate PDF Report",
            type="primary",
            width="stretch",
            key="generate_pdf_btn",
            disabled=pdf_already_generated,
        ):
            with st.spinner("Rendering charts and assembling PDF report..."):
                pdf_bytes = build_executive_pdf(
                    df=export_df,
                    schema=schema,
                    dataset_name=dataset_name,
                    report_title=report_title,
                    executive_notes=executive_notes,
                    generated_by=username,
                    primary_metric=primary_metric,
                    primary_cat=primary_cat,
                    include_kpis=inc_kpis,
                    include_charts=inc_charts,
                    include_insights=inc_insights,
                    include_table=inc_table,
                    total_source_rows=len(typed_df),
                    scope_mode=scope_mode,
                )
            pdf_filename = f"{stem}_executive_report_{stamp}.pdf"
            st.session_state["generated_pdf_bytes"] = pdf_bytes
            st.session_state["generated_pdf_filename"] = pdf_filename
            st.session_state["generated_pdf_dataset_id"] = dataset_id
            st.session_state["generated_pdf_rows"] = len(export_df)
            st.session_state["generated_pdf_signature"] = current_pdf_signature
            st.session_state["pdf_ready_modal_info"] = {
                "filename": pdf_filename,
                "size_kb": len(pdf_bytes) / 1024.0,
                "rows": len(export_df),
                "dataset": dataset_name,
            }
            st.session_state["pending_pdf_toast"] = (
                f"PDF ready ({len(pdf_bytes) / 1024:.1f} KB)."
            )
            st.rerun()

        if pdf_already_generated:
            pdf_data = st.session_state["generated_pdf_bytes"]
            pdf_fname = st.session_state["generated_pdf_filename"]
            pdf_rows = st.session_state["generated_pdf_rows"]
            st.success(
                f"Executive PDF ready ({len(pdf_data) / 1024:.1f} KB, {pdf_rows:,} rows analyzed)."
            )
            st.download_button(
                label="Download PDF Report",
                data=pdf_data,
                file_name=pdf_fname,
                mime="application/pdf",
                type="primary",
                width="stretch",
                key="download_pdf_btn",
                on_click=_log_export_event,
                args=(
                    user_id,
                    "EXPORT_PDF",
                    f"Downloaded PDF report '{pdf_fname}' ({pdf_rows} rows from '{dataset_name}').",
                ),
            )

    # Section 2: Filtered Data Extracts (CSV & Excel)
    with st.container(border=True):
        st.markdown("### Filtered Data Extracts (CSV & Excel)")
        st.caption(
            f"Ready for export: **{len(export_df):,} rows × {len(export_df.columns)} columns** "
            f"(showing preview of first 20 rows)."
        )
        st.dataframe(export_df.head(20), width="stretch", hide_index=True)

        csv_bytes = build_csv_bytes(export_df)
        excel_bytes = build_excel_bytes(export_df, schema, dataset_name)
        csv_fname = f"{stem}_export_{stamp}.csv"
        xlsx_fname = f"{stem}_export_{stamp}.xlsx"

        dl1, dl2 = st.columns(2, gap="medium")
        with dl1:
            st.download_button(
                label="Download CSV",
                data=csv_bytes,
                file_name=csv_fname,
                mime="text/csv",
                type="secondary",
                width="stretch",
                key="download_csv_btn",
                on_click=_log_export_event,
                args=(
                    user_id,
                    "EXPORT_CSV",
                    f"Exported CSV '{csv_fname}' ({len(export_df)} rows, {len(export_df.columns)} cols).",
                ),
            )
        with dl2:
            st.download_button(
                label="Download Excel (.xlsx)",
                data=excel_bytes,
                file_name=xlsx_fname,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="secondary",
                width="stretch",
                key="download_excel_btn",
                on_click=_log_export_event,
                args=(
                    user_id,
                    "EXPORT_EXCEL",
                    f"Exported Excel workbook '{xlsx_fname}' ({len(export_df)} rows, sheets: Data, Summary_Stats).",
                ),
            )

    _render_recent_export_history()
