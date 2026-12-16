"""Database package exposing connection utilities, ORM models, and repository helpers."""

from database.connection import SessionLocal, engine, get_db, init_db
from database.models import ActivityLog, Base, UploadedDataset, User, UserSession
from database.repository import (
    delete_dataset,
    list_user_datasets,
    load_dataset_dataframe,
    sanitize_column_names,
    save_dataframe_to_sql,
)

__all__ = [
    "ActivityLog",
    "Base",
    "SessionLocal",
    "UploadedDataset",
    "User",
    "UserSession",
    "delete_dataset",
    "engine",
    "get_db",
    "init_db",
    "list_user_datasets",
    "load_dataset_dataframe",
    "sanitize_column_names",
    "save_dataframe_to_sql",
]
