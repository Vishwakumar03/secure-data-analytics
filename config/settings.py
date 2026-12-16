"""Application settings and environment configuration.

Loads `DATABASE_URL` and storage settings from `.env` at the project root,
defaulting to `sqlite:///analytics.db` and local `uploads/` storage.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

BASE_DIR: Path = Path(__file__).resolve().parent.parent
ENV_PATH: Path = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_PATH, override=False)

DEFAULT_SQLITE_URL = "sqlite:///analytics.db"


def _normalize_database_url(raw_url: str) -> str:
    """Normalize supported database URLs for SQLAlchemy drivers."""
    url = raw_url.strip()
    if not url:
        url = DEFAULT_SQLITE_URL

    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    elif url.startswith("mysql://"):
        url = "mysql+pymysql://" + url[len("mysql://") :]

    if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
        relative_part = url[len("sqlite:///") :]
        db_path = Path(relative_part)
        if not db_path.is_absolute():
            resolved = (BASE_DIR / db_path).resolve()
            url = f"sqlite:///{resolved.as_posix()}"

    return url


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Parse common boolean environment variable values."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_dir(raw_path: str, default_subpath: str) -> Path:
    """Resolve a configured directory path against the project root."""
    cleaned = raw_path.strip() or default_subpath
    candidate = Path(cleaned)
    if not candidate.is_absolute():
        candidate = (BASE_DIR / candidate).resolve()
    return candidate


@dataclass(frozen=True)
class Settings:
    """Immutable application settings container."""

    app_name: str
    app_tagline: str
    app_version: str
    database_url: str
    db_echo: bool
    storage_backend: str
    upload_dir: Path

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured backend is SQLite."""
        return self.database_url.startswith("sqlite")

    @property
    def is_mysql(self) -> bool:
        """Return True when configured backend is MySQL."""
        return self.database_url.startswith("mysql")

    @property
    def is_postgres(self) -> bool:
        """Return True when configured backend is PostgreSQL."""
        return self.database_url.startswith("postgresql")

    @property
    def database_dialect(self) -> str:
        """Return human-readable database dialect label."""
        try:
            return make_url(self.database_url).get_backend_name().upper()
        except Exception:
            return "UNKNOWN"

    @property
    def safe_database_url(self) -> str:
        """Return a password-masked database URI safe for logging."""
        try:
            parsed = make_url(self.database_url)
            return parsed.render_as_string(hide_password=True)
        except Exception:
            return "<invalid database url>"


def _resolve_database_url() -> str:
    """Resolve DATABASE_URL from env vars, then Streamlit secrets, else SQLite default."""
    env_url = os.getenv("DATABASE_URL")
    if env_url and env_url.strip():
        return env_url

    try:
        import streamlit as st

        secret_url = st.secrets.get("DATABASE_URL")
        if secret_url and str(secret_url).strip():
            return str(secret_url)
    except Exception:
        pass

    return DEFAULT_SQLITE_URL


def get_settings() -> Settings:
    """Build and return application settings from environment variables or secrets."""
    raw_db_url = _resolve_database_url()
    storage_backend = os.getenv("STORAGE_BACKEND", "local").strip().lower() or "local"
    upload_dir = _resolve_dir(os.getenv("UPLOAD_DIR", "uploads"), "uploads")

    return Settings(
        app_name="Secure Data Analyst",
        app_tagline="Enterprise Analytics & Governance Workspace",
        app_version="1.0.0",
        database_url=_normalize_database_url(raw_db_url),
        db_echo=_parse_bool(os.getenv("DB_ECHO"), default=False),
        storage_backend=storage_backend,
        upload_dir=upload_dir,
    )


settings: Settings = get_settings()
