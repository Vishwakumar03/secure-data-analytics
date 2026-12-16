"""Main application shell for Secure Data Analyst."""

from __future__ import annotations

import html
from typing import Any, Dict, List

import pandas as pd
import streamlit as st
from sqlalchemy import desc
from streamlit_cookies_controller import CookieController

from auth.auth_ui import render_auth_page
from auth.security import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    enforce_url_access_guard,
    logout_current_user,
    set_authenticated_session,
    validate_user_session,
)
from config.settings import settings
from database.connection import get_db, init_db
from database.models import ActivityLog, UploadedDataset, User
from modules.data_import import render_data_import_page
from modules.report_export import render_report_export_page
from modules.visualization import render_visualization_page
from utils.styling import apply_custom_styling

NAV_PAGES: List[str] = [
    "Overview",
    "Import Data",
    "Visualize",
    "Export Reports",
    "Activity Logs",
]

PAGE_ALIASES: Dict[str, str] = {page.lower(): page for page in NAV_PAGES}
PAGE_ALIASES.update(
    {
        "import": "Import Data",
        "import_data": "Import Data",
        "export": "Export Reports",
        "export_reports": "Export Reports",
        "logs": "Activity Logs",
        "activity_logs": "Activity Logs",
    }
)


@st.cache_resource
def _startup_init_db() -> List[str]:
    """Initialize database tables once per server lifecycle."""
    return init_db()


def _resolve_active_page() -> str:
    """Resolve and synchronize the active navigation page with `?page=` query params."""
    raw_page = st.query_params.get("page")
    param_page = (
        raw_page[0] if isinstance(raw_page, list) and raw_page else raw_page
    )

    if param_page:
        matched = PAGE_ALIASES.get(str(param_page).strip().lower())
        if matched:
            st.session_state["current_page"] = matched
            if st.query_params.get("page") != matched:
                st.query_params["page"] = matched
            return matched

    current = st.session_state.get("current_page", "Overview")
    if current not in NAV_PAGES:
        current = "Overview"
    st.session_state["current_page"] = current
    st.query_params["page"] = current
    return current


def _render_restoring_session() -> None:
    """Display a minimal Ivory & Coral session restoration state during cookie mount."""
    _, center_col, _ = st.columns([1, 1.2, 1])
    with center_col:
        st.markdown(
            (
                '<div class="empty-state-card" style="margin-top: 3rem; padding: 2.25rem 1.75rem;">'
                '<div class="auth-brand-pill" style="margin-bottom: 1rem;">'
                '<span class="brand-dot"></span>'
                f'<span class="brand-name">{html.escape(settings.app_name)}</span>'
                "</div>"
                '<div class="empty-state-title" style="font-size: 1.12rem;">Restoring session...</div>'
                '<div class="empty-state-desc" style="margin-bottom: 0;">'
                "Verifying workspace credentials securely."
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )


@st.fragment(run_every=0.25)
def _wait_for_cookie_hydration() -> None:
    """Wait briefly for the browser cookie component to emit initial cookies."""
    attempts = int(st.session_state.get("_cookie_probe_attempts", 0)) + 1
    st.session_state["_cookie_probe_attempts"] = attempts
    cookies_state = st.session_state.get("cookies")
    has_token = isinstance(cookies_state, dict) and bool(
        cookies_state.get(SESSION_COOKIE_NAME)
    )
    if has_token or attempts >= 2:
        st.session_state["_cookie_hydrated"] = True
        st.rerun(scope="app")


def _safe_remove_cookie(cookie_controller: Any) -> None:
    """Remove the session cookie only if present in controller state."""
    if cookie_controller.get(SESSION_COOKIE_NAME) is not None:
        cookie_controller.remove(SESSION_COOKIE_NAME, same_site="lax")


def _restore_session_from_cookies(cookie_controller: Any) -> bool:
    """Attempt to restore an authenticated session from the browser cookie.

    Stops execution cleanly while the cookie component mounts initially so the
    login page does not flash and protected `?page=` params are not prematurely cleared.
    """
    if st.session_state.pop("_pending_cookie_remove", False):
        _safe_remove_cookie(cookie_controller)
        return False

    cookies = cookie_controller.getAll()
    if cookies is None:
        if not st.session_state.get("_cookie_hydrated", False):
            _render_restoring_session()
            st.stop()
        cookies = {}

    raw_token = cookies.get(SESSION_COOKIE_NAME) if isinstance(cookies, dict) else None
    if raw_token:
        with get_db() as db:
            restored_user = validate_user_session(db, str(raw_token))
        if restored_user is not None:
            st.session_state["_cookie_hydrated"] = True
            set_authenticated_session(
                restored_user,
                session_token=str(raw_token),
                preserve_page=True,
            )
            st.rerun()
        else:
            _safe_remove_cookie(cookie_controller)
            st.session_state["_cookie_hydrated"] = True
            return False

    has_browser_headers = bool(getattr(st.context, "headers", None))
    if has_browser_headers and not st.session_state.get("_cookie_hydrated", False):
        _render_restoring_session()
        _wait_for_cookie_hydration()
        st.stop()

    st.session_state["_cookie_hydrated"] = True
    return False


def _render_sidebar(active_page: str, cookie_controller: Any) -> None:
    """Render white Ivory & Coral sidebar with brand mark, pill navigation, active dataset, and profile footer."""
    username = str(st.session_state.get("username", "User"))
    role = str(st.session_state.get("user_role", "analyst"))
    active_ds_name = st.session_state.get("active_dataset_name")
    active_ds_dims = st.session_state.get("active_dataset_dims")

    with st.sidebar:
        st.markdown(
            (
                '<div class="brand-wrap">'
                '<span class="brand-dot"></span>'
                "<div>"
                f'<div class="brand-name">{html.escape(settings.app_name)}</div>'
                '<div class="brand-sub">Analytics &amp; Governance</div>'
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )

        for page_name in NAV_PAGES:
            is_active = page_name == active_page
            if st.button(
                page_name,
                key=f"nav_{page_name}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                st.session_state["current_page"] = page_name
                st.query_params["page"] = page_name
                st.rerun()

        active_label = (
            html.escape(str(active_ds_name))
            if active_ds_name
            else "No dataset selected"
        )
        active_sub = (
            html.escape(str(active_ds_dims))
            if active_ds_dims
            else "Go to Import Data to load one"
        )
        st.markdown(
            (
                '<div class="profile-chip" style="margin-top: 1.25rem; margin-bottom: 0.5rem;">'
                '<div class="kpi-label" style="font-size: 0.68rem; margin-bottom: 0.2rem;">Active Dataset</div>'
                f'<div class="profile-name" style="font-size: 0.85rem;">{active_label}</div>'
                f'<div style="font-size: 0.75rem; color: #6B7280;">{active_sub}</div>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )

        st.markdown(
            (
                '<div class="profile-chip" style="margin-top: 0.5rem;">'
                f'<div class="profile-name">{html.escape(username)}</div>'
                f'<span class="role-badge">{html.escape(role)}</span>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )

        if st.button(
            "Sign Out",
            key="sidebar_sign_out",
            type="secondary",
            width="stretch",
        ):
            logout_current_user(cookie_controller=cookie_controller)
            st.rerun()


def _render_page_header(kicker: str, title: str, subtitle: str) -> None:
    """Render a consistent Ivory & Coral section header."""
    st.markdown(
        (
            '<div class="page-header">'
            f'<div class="page-kicker">{html.escape(kicker)}</div>'
            f'<h1 class="page-title">{html.escape(title)}</h1>'
            f'<p class="page-subtitle">{html.escape(subtitle)}</p>'
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_overview_page() -> None:
    """Render Executive Overview with live SQL counts and quick navigation guide."""
    username = str(st.session_state.get("username", "Analyst"))
    user_id = int(st.session_state["user_id"])
    role = str(st.session_state.get("user_role", "analyst"))

    _render_page_header(
        kicker="Executive Overview",
        title=f"Welcome back, {username}",
        subtitle="Live governance metrics across workspace accounts, stored datasets, and security audit logs.",
    )

    with get_db() as db:
        registered_users = db.query(User).count()
        dataset_query = db.query(UploadedDataset)
        if role.lower() != "admin":
            dataset_query = dataset_query.filter(UploadedDataset.user_id == user_id)
        stored_datasets = dataset_query.count()
        logged_events = db.query(ActivityLog).count()

    col1, col2, col3 = st.columns(3, gap="medium")

    with col1:
        st.markdown(
            (
                '<div class="kpi-card">'
                '<div class="kpi-top">'
                '<span class="kpi-label">Registered Users</span>'
                '<span class="kpi-badge">Directory</span>'
                "</div>"
                f'<div class="kpi-value">{registered_users}</div>'
                '<div class="kpi-caption">Active accounts in workspace</div>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            (
                '<div class="kpi-card">'
                '<div class="kpi-top">'
                '<span class="kpi-label">Stored Datasets</span>'
                '<span class="kpi-badge">SQL Catalog</span>'
                "</div>"
                f'<div class="kpi-value">{stored_datasets}</div>'
                '<div class="kpi-caption">Ingested tables ready for analysis</div>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            (
                '<div class="kpi-card">'
                '<div class="kpi-top">'
                '<span class="kpi-label">Logged Security Events</span>'
                '<span class="kpi-badge">Audit Trail</span>'
                "</div>"
                f'<div class="kpi-value">{logged_events}</div>'
                '<div class="kpi-caption">Recorded authentication &amp; data events</div>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )

    st.markdown(
        (
            '<div class="saas-panel">'
            '<div class="kpi-label" style="margin-bottom: 0.7rem;">Quick Navigation Guide</div>'
            '<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem;">'
            '<div><div style="font-weight: 700; color: #1C1917; margin-bottom: 0.2rem;">Import Data</div>'
            '<div style="font-size: 0.88rem; color: #6B7280;">Ingest, clean, and save CSV or Excel files into SQL tables.</div></div>'
            '<div><div style="font-weight: 700; color: #1C1917; margin-bottom: 0.2rem;">Visualize</div>'
            '<div style="font-size: 0.88rem; color: #6B7280;">Explore trends and KPIs through interactive visual charts.</div></div>'
            '<div><div style="font-weight: 700; color: #1C1917; margin-bottom: 0.2rem;">Export Reports</div>'
            '<div style="font-size: 0.88rem; color: #6B7280;">Generate executive PDF briefings and audited data extracts.</div></div>'
            '<div><div style="font-weight: 700; color: #1C1917; margin-bottom: 0.2rem;">Activity Logs</div>'
            '<div style="font-size: 0.88rem; color: #6B7280;">Inspect real-time authentication, upload, and access-control records.</div></div>'
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_activity_logs_page() -> None:
    """Render live filterable SQL security audit trail."""
    _render_page_header(
        kicker="Security & Governance",
        title="Activity Logs",
        subtitle="Real-time audit trail of registrations, sign-ins, dataset events, sign-outs, and blocked requests.",
    )

    with get_db() as db:
        rows = (
            db.query(ActivityLog, User.username)
            .outerjoin(User, ActivityLog.user_id == User.id)
            .order_by(desc(ActivityLog.timestamp), desc(ActivityLog.id))
            .limit(250)
            .all()
        )

    if not rows:
        st.markdown(
            (
                '<div class="empty-state-card">'
                '<div class="empty-state-icon">&#9679;</div>'
                '<div class="empty-state-title">No security events recorded yet</div>'
                '<div class="empty-state-desc">'
                "Authentication and data activity events will appear here automatically."
                "</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )
        return

    records = []
    for log_entry, actor_username in rows:
        ts_str = (
            log_entry.timestamp.strftime("%Y-%m-%d %H:%M:%S UTC")
            if log_entry.timestamp
            else "-"
        )
        records.append(
            {
                "Timestamp": ts_str,
                "User": actor_username if actor_username else "Anonymous",
                "Action": log_entry.action_type,
                "Details": log_entry.details or "",
                "Status": log_entry.status.upper(),
            }
        )

    df = pd.DataFrame(records)

    filter_col1, filter_col2 = st.columns([1.2, 1.2], gap="medium")
    with filter_col1:
        action_options = ["All Actions"] + sorted(df["Action"].unique().tolist())
        selected_action = st.selectbox("Filter by Action", action_options)
    with filter_col2:
        status_options = ["All Statuses"] + sorted(df["Status"].unique().tolist())
        selected_status = st.selectbox("Filter by Status", status_options)

    filtered_df = df.copy()
    if selected_action != "All Actions":
        filtered_df = filtered_df[filtered_df["Action"] == selected_action]
    if selected_status != "All Statuses":
        filtered_df = filtered_df[filtered_df["Status"] == selected_status]

    with st.container(border=True):
        st.dataframe(
            filtered_df,
            width="stretch",
            hide_index=True,
        )


def _render_module_placeholder(
    kicker: str,
    title: str,
    subtitle: str,
    icon_symbol: str,
    module_title: str,
    module_desc: str,
) -> None:
    """Render a clean branded empty-state card for upcoming workspace modules."""
    _render_page_header(kicker=kicker, title=title, subtitle=subtitle)
    st.markdown(
        (
            '<div class="empty-state-card">'
            f'<div class="empty-state-icon">{icon_symbol}</div>'
            f'<div class="empty-state-title">{html.escape(module_title)}</div>'
            f'<div class="empty-state-desc">{html.escape(module_desc)}</div>'
            '<span class="empty-state-pill">Scheduled for upcoming integration</span>'
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def main() -> None:
    """Initialize DB, restore cookie session or enforce auth, and render workspace views."""
    is_auth_initial = bool(st.session_state.get("authenticated", False))
    st.set_page_config(
        page_title=settings.app_name,
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded" if is_auth_initial else "collapsed",
    )

    _startup_init_db()
    if st.session_state.get("_cookie_hydrated") and st.session_state.get("cookies") is None:
        st.session_state["cookies"] = {}
    cookie_controller = CookieController()

    if not is_auth_initial:
        apply_custom_styling(hide_sidebar=True)
        _restore_session_from_cookies(cookie_controller)
        is_authenticated = enforce_url_access_guard()
        if not is_authenticated:
            render_auth_page(cookie_controller=cookie_controller)
            return

    pending_token = st.session_state.pop("_pending_cookie_set", None)
    if pending_token:
        cookie_controller.set(
            SESSION_COOKIE_NAME,
            pending_token,
            max_age=SESSION_TTL_SECONDS,
            same_site="lax",
        )

    apply_custom_styling(hide_sidebar=False)
    active_page = _resolve_active_page()
    _render_sidebar(active_page, cookie_controller=cookie_controller)

    if active_page == "Overview":
        _render_overview_page()
    elif active_page == "Import Data":
        render_data_import_page()
    elif active_page == "Visualize":
        render_visualization_page()
    elif active_page == "Export Reports":
        render_report_export_page()
    elif active_page == "Activity Logs":
        _render_activity_logs_page()


if __name__ == "__main__":
    main()
