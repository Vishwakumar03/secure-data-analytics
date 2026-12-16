"""SQLAlchemy 2.x engine, session factory, and schema initialization."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Generator, List

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from config.settings import settings
from database.models import Base


def _build_engine() -> Engine:
    """Create a configured SQLAlchemy Engine for SQLite, PostgreSQL, or MySQL."""
    if settings.is_sqlite:
        db_engine = create_engine(
            settings.database_url,
            echo=settings.db_echo,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()

        return db_engine

    return create_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


engine: Engine = _build_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session with guaranteed cleanup."""
    session: Session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> List[str]:
    """Initialize all registered ORM tables and return sorted table names."""
    import database.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    return sorted(inspector.get_table_names())
