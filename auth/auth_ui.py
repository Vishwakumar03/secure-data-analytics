"""Ivory & Coral authentication UI connected to the SQL backend."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from auth.security import (
    SESSION_TTL_HOURS,
    authenticate_user,
    create_user_session,
    register_user,
    reset_password_by_identity,
    set_authenticated_session,
)
from config.settings import settings
from database.connection import get_db


def _render_brand_header() -> None:
    """Render centered brand header above the authentication card."""
    st.markdown(
        (
            '<div class="auth-brand-header">'
            '<div class="auth-brand-pill">'
            '<span class="brand-dot"></span>'
            f'<span class="brand-name">{html.escape(settings.app_name)}</span>'
            "</div>"
            '<h1 class="auth-brand-title">Welcome to your analytics workspace</h1>'
            f'<p class="auth-brand-subtitle">{html.escape(settings.app_tagline)}</p>'
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_warning_banner() -> None:
    """Render any access-control warning banner in clean coral styling."""
    warning_msg = st.session_state.get("auth_warning")
    if not warning_msg:
        return

    st.markdown(
        (
            '<div class="coral-warning-banner">'
            '<div class="coral-warning-title">Security Notice</div>'
            f'<div>{html.escape(str(warning_msg))}</div>'
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_sign_in_tab(cookie_controller: Any = None) -> None:
    """Render Sign In form and Forgot Password expander."""
    with st.form("sign_in_form", clear_on_submit=False):
        identifier = st.text_input(
            "Username or Email",
            placeholder="alex@company.com or alex_mercer",
            key="login_identifier",
        )
        password = st.text_input(
            "Password",
            type="password",
            placeholder="Enter your password",
            key="login_password",
        )
        submitted = st.form_submit_button(
            "Sign In",
            type="primary",
            width="stretch",
        )

    if submitted:
        if not identifier.strip() or not password:
            st.error("Please enter both your username or email and password.")
        else:
            raw_token = None
            with get_db() as db:
                ok, msg, user = authenticate_user(db, identifier, password)
                if ok and user is not None:
                    raw_token = create_user_session(
                        db, user.id, ttl_hours=SESSION_TTL_HOURS
                    )
            if ok and user is not None and raw_token is not None:
                if cookie_controller is not None:
                    st.session_state["_pending_cookie_set"] = raw_token
                set_authenticated_session(user, session_token=raw_token)
                st.rerun()
            else:
                st.error(msg)

    with st.expander("Forgot Password?"):
        st.caption(
            "Verify your username and registered email address to set a new password."
        )
        with st.form("forgot_password_form", clear_on_submit=True):
            reset_username = st.text_input(
                "Username",
                placeholder="Your account username",
                key="reset_username",
            )
            reset_email = st.text_input(
                "Registered Email",
                placeholder="you@company.com",
                key="reset_email",
            )
            new_pw = st.text_input(
                "New Password",
                type="password",
                placeholder="Min 8 chars, uppercase, lowercase, number",
                key="reset_new_password",
            )
            confirm_new_pw = st.text_input(
                "Confirm New Password",
                type="password",
                placeholder="Re-enter your new password",
                key="reset_confirm_password",
            )
            reset_submitted = st.form_submit_button(
                "Reset Password",
                type="primary",
                width="stretch",
            )

        if reset_submitted:
            if (
                not reset_username.strip()
                or not reset_email.strip()
                or not new_pw
                or not confirm_new_pw
            ):
                st.error("Please fill in all password reset fields.")
            elif new_pw != confirm_new_pw:
                st.error("New passwords do not match.")
            else:
                with get_db() as db:
                    ok_reset, msg_reset = reset_password_by_identity(
                        db, reset_username, reset_email, new_pw
                    )
                if ok_reset:
                    st.success(msg_reset)
                else:
                    st.error(msg_reset)


def _render_create_account_tab() -> None:
    """Render Create Account registration form."""
    with st.form("create_account_form", clear_on_submit=False):
        reg_username = st.text_input(
            "Username",
            placeholder="alex_mercer",
            key="register_username",
        )
        reg_email = st.text_input(
            "Email",
            placeholder="alex@company.com",
            key="register_email",
        )
        reg_password = st.text_input(
            "Create Password",
            type="password",
            placeholder="Min 8 chars, uppercase, lowercase, number",
            key="register_password",
        )
        reg_confirm = st.text_input(
            "Confirm Password",
            type="password",
            placeholder="Re-enter your password",
            key="register_confirm_password",
        )
        reg_submitted = st.form_submit_button(
            "Create Account",
            type="primary",
            width="stretch",
        )

    if reg_submitted:
        if (
            not reg_username.strip()
            or not reg_email.strip()
            or not reg_password
            or not reg_confirm
        ):
            st.error("Please fill in all required registration fields.")
        elif reg_password != reg_confirm:
            st.error("Passwords do not match.")
        else:
            with get_db() as db:
                ok, msg, _user = register_user(db, reg_username, reg_email, reg_password)
            if ok:
                st.success(msg)
            else:
                st.error(msg)


def render_auth_page(cookie_controller: Any = None) -> None:
    """Render the centered Ivory & Coral authentication card."""
    _, center_col, _ = st.columns([1, 1.35, 1])
    with center_col:
        _render_brand_header()
        _render_warning_banner()
        with st.container(border=True):
            sign_in_tab, create_account_tab = st.tabs(["Sign In", "Create Account"])
            with sign_in_tab:
                _render_sign_in_tab(cookie_controller=cookie_controller)
            with create_account_tab:
                _render_create_account_tab()
