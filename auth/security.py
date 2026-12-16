"""Authentication security, validation, session tokens, audit logging, and URL guard."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple

import bcrypt
import streamlit as st
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import ActivityLog, User, UserSession

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")

SESSION_COOKIE_NAME = "sda_session"
SESSION_TTL_HOURS = 24
SESSION_TTL_SECONDS = SESSION_TTL_HOURS * 3600


def _hash_session_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw session token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_user_session(db: Session, user_id: int, ttl_hours: int = SESSION_TTL_HOURS) -> str:
    """Generate a cryptographic session token, persist its SHA-256 hash, and return raw token."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=ttl_hours)

    session_row = UserSession(
        user_id=int(user_id),
        token_hash=token_hash,
        created_at=now,
        expires_at=expires_at,
        revoked=False,
    )
    db.add(session_row)
    db.commit()
    return raw_token


def validate_user_session(db: Session, raw_token: str) -> Optional[User]:
    """Validate a raw session token against `user_sessions` and return active User or None."""
    if not raw_token or not isinstance(raw_token, str):
        return None

    cleaned = raw_token.strip()
    if not cleaned:
        return None

    token_hash = _hash_session_token(cleaned)
    session_row = (
        db.query(UserSession)
        .filter(
            UserSession.token_hash == token_hash,
            UserSession.revoked.is_(False),
        )
        .first()
    )
    if session_row is None:
        return None

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    else:
        expires_at = expires_at.astimezone(timezone.utc)

    if expires_at <= datetime.now(timezone.utc):
        return None

    user = session_row.user
    if user is None or not user.is_active:
        return None

    return user


def revoke_user_session(db: Session, raw_token: str) -> bool:
    """Mark the matching `user_sessions` row as revoked."""
    if not raw_token or not isinstance(raw_token, str):
        return False

    cleaned = raw_token.strip()
    if not cleaned:
        return False

    token_hash = _hash_session_token(cleaned)
    session_row = (
        db.query(UserSession)
        .filter(UserSession.token_hash == token_hash)
        .first()
    )
    if session_row is None:
        return False

    session_row.revoked = True
    db.commit()
    return True


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a fresh random salt."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def validate_username(username: str) -> Tuple[bool, str]:
    """Validate username format and length."""
    cleaned = username.strip()
    if not cleaned:
        return False, "Username is required."
    if not USERNAME_REGEX.match(cleaned):
        return (
            False,
            "Username must be 3-64 characters and contain only letters, numbers, '.', '_', or '-'.",
        )
    return True, ""


def validate_email(email: str) -> Tuple[bool, str]:
    """Validate email address format."""
    cleaned = email.strip().lower()
    if not cleaned:
        return False, "Email address is required."
    if len(cleaned) > 255 or not EMAIL_REGEX.match(cleaned):
        return False, "Please enter a valid email address."
    return True, ""


def validate_password(password: str) -> Tuple[bool, str]:
    """Validate password strength (min 8 chars, upper, lower, digit)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password.encode("utf-8")) > 72:
        return False, "Password must not exceed 72 bytes."
    if not re.search(r"[A-Z]", password):
        return False, "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must include at least one lowercase letter."
    if not re.search(r"[0-9]", password):
        return False, "Password must include at least one number."
    return True, ""


def log_activity(
    db: Session,
    user_id: Optional[int],
    action_type: str,
    details: str,
    status: str = "success",
) -> ActivityLog:
    """Persist an authentication or security event to `activity_logs`."""
    entry = ActivityLog(
        user_id=user_id,
        action_type=action_type,
        details=details,
        status=status,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def register_user(
    db: Session,
    username: str,
    email: str,
    password: str,
) -> Tuple[bool, str, Optional[User]]:
    """Register a new user; assigns `admin` to the first user and `analyst` thereafter."""
    clean_username = username.strip()
    clean_email = email.strip().lower()

    ok_user, msg_user = validate_username(clean_username)
    if not ok_user:
        return False, msg_user, None

    ok_email, msg_email = validate_email(clean_email)
    if not ok_email:
        return False, msg_email, None

    ok_pw, msg_pw = validate_password(password)
    if not ok_pw:
        return False, msg_pw, None

    existing_username = (
        db.query(User)
        .filter(func.lower(User.username) == clean_username.lower())
        .first()
    )
    if existing_username is not None:
        return False, "That username is already taken.", None

    existing_email = (
        db.query(User)
        .filter(func.lower(User.email) == clean_email)
        .first()
    )
    if existing_email is not None:
        return False, "An account with that email already exists.", None

    assigned_role = "admin" if db.query(User).count() == 0 else "analyst"

    new_user = User(
        username=clean_username,
        email=clean_email,
        password_hash=hash_password(password),
        role=assigned_role,
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    log_activity(
        db=db,
        user_id=new_user.id,
        action_type="REGISTER",
        details=f"Registered {assigned_role} account '{new_user.username}'.",
        status="success",
    )

    return (
        True,
        f"Account created with '{assigned_role}' role. You can now sign in.",
        new_user,
    )


def authenticate_user(
    db: Session,
    identifier: str,
    password: str,
) -> Tuple[bool, str, Optional[User]]:
    """Authenticate a user by username or email and record the audit event."""
    clean_id = identifier.strip()
    if not clean_id or not password:
        return False, "Please enter both your username or email and password.", None

    user = (
        db.query(User)
        .filter(
            or_(
                func.lower(User.username) == clean_id.lower(),
                func.lower(User.email) == clean_id.lower(),
            )
        )
        .first()
    )

    if user is None:
        log_activity(
            db=db,
            user_id=None,
            action_type="LOGIN_FAILED",
            details=f"Failed sign-in attempt for unrecognized identifier '{clean_id}'.",
            status="failed",
        )
        return False, "Invalid username/email or password.", None

    if not user.is_active:
        log_activity(
            db=db,
            user_id=user.id,
            action_type="LOGIN_FAILED",
            details=f"Blocked sign-in attempt for inactive account '{user.username}'.",
            status="blocked",
        )
        return False, "This account is currently inactive. Contact an administrator.", None

    if not verify_password(password, user.password_hash):
        log_activity(
            db=db,
            user_id=user.id,
            action_type="LOGIN_FAILED",
            details=f"Invalid password provided for account '{user.username}'.",
            status="failed",
        )
        return False, "Invalid username/email or password.", None

    log_activity(
        db=db,
        user_id=user.id,
        action_type="LOGIN_SUCCESS",
        details=f"User '{user.username}' signed in ({user.role}).",
        status="success",
    )
    return True, "Signed in successfully.", user


def reset_password_by_identity(
    db: Session,
    username: str,
    email: str,
    new_password: str,
) -> Tuple[bool, str]:
    """Verify matching username and registered email, then update password hash."""
    clean_username = username.strip()
    clean_email = email.strip().lower()

    if not clean_username or not clean_email:
        return False, "Please provide both your username and registered email."

    ok_pw, msg_pw = validate_password(new_password)
    if not ok_pw:
        return False, msg_pw

    user = (
        db.query(User)
        .filter(
            func.lower(User.username) == clean_username.lower(),
            func.lower(User.email) == clean_email,
        )
        .first()
    )

    if user is None or not user.is_active:
        return False, "No active account matched that username and email combination."

    user.password_hash = hash_password(new_password)
    db.commit()

    log_activity(
        db=db,
        user_id=user.id,
        action_type="PASSWORD_RESET",
        details=f"Password reset completed for '{user.username}'.",
        status="success",
    )
    return True, "Password updated successfully. You can now sign in with your new password."


def set_authenticated_session(
    user: User,
    session_token: Optional[str] = None,
    preserve_page: bool = False,
) -> None:
    """Initialize Streamlit session state for an authenticated user."""
    st.session_state["authenticated"] = True
    st.session_state["user_id"] = user.id
    st.session_state["username"] = user.username
    st.session_state["user_email"] = user.email
    st.session_state["user_role"] = user.role
    if session_token is not None:
        st.session_state["session_token"] = session_token
    st.session_state.pop("auth_warning", None)

    if not preserve_page:
        st.session_state["current_page"] = "Overview"
        st.query_params["page"] = "Overview"


def logout_current_user(cookie_controller: Any = None) -> None:
    """Revoke SQL session token, schedule cookie removal, log LOGOUT, and clear state."""
    user_id = st.session_state.get("user_id")
    username = st.session_state.get("username", "unknown")
    raw_token = st.session_state.get("session_token")
    if not raw_token and cookie_controller is not None:
        raw_token = cookie_controller.get(SESSION_COOKIE_NAME)

    with get_db() as db:
        if raw_token:
            revoke_user_session(db, raw_token)
        if user_id is not None:
            log_activity(
                db=db,
                user_id=user_id,
                action_type="LOGOUT",
                details=f"User '{username}' signed out.",
                status="success",
            )

    for key in (
        "authenticated",
        "user_id",
        "username",
        "user_email",
        "user_role",
        "session_token",
        "current_page",
        "auth_warning",
        "active_dataset_id",
        "active_dataset_name",
        "active_table_name",
        "active_dataset_dims",
        "preview_dataset_id",
        "import_success_msg",
        "filtered_df",
        "filter_summary",
        "active_dataset_schema",
        "generated_pdf_bytes",
        "generated_pdf_filename",
        "generated_pdf_dataset_id",
        "generated_pdf_rows",
        "generated_pdf_signature",
        "last_saved_import_sig",
        "import_saved_modal_info",
        "pending_import_toast",
        "pdf_ready_modal_info",
        "pending_pdf_toast",
        "viz_pending_toast",
        "viz_last_custom_sig",
        "signup_modal_info",
        "_pending_cookie_set",
    ):
        st.session_state.pop(key, None)

    st.session_state["auth_view"] = "signin"

    st.session_state["_pending_cookie_remove"] = True
    st.session_state["_cookie_hydrated"] = True
    st.query_params.clear()


def enforce_url_access_guard() -> bool:
    """Block unauthenticated direct URL navigation (`?page=...`) and log the attempt."""
    if st.session_state.get("authenticated", False):
        return True

    raw_page = st.query_params.get("page")
    requested_page = (
        raw_page[0] if isinstance(raw_page, list) and raw_page else raw_page
    )

    if requested_page:
        cleaned_page = str(requested_page).strip()
        if cleaned_page:
            st.query_params.clear()
            with get_db() as db:
                log_activity(
                    db=db,
                    user_id=None,
                    action_type="UNAUTHORIZED_ACCESS",
                    details=(
                        f"Blocked unauthenticated direct URL access to '?page={cleaned_page}'."
                    ),
                    status="blocked",
                )
            st.session_state["auth_warning"] = (
                f"Access blocked: please sign in before opening '{cleaned_page}'."
            )

    return False
