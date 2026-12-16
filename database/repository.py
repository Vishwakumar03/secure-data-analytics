"""SQL repository layer for sanitized dataset ingestion, listing, loading, and deletion."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd
from sqlalchemy import desc, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from database.connection import SessionLocal
from database.models import UploadedDataset

SQL_RESERVED_KEYWORDS = frozenset(
    {
        "all",
        "alter",
        "and",
        "as",
        "asc",
        "between",
        "by",
        "case",
        "check",
        "column",
        "constraint",
        "create",
        "cross",
        "database",
        "date",
        "default",
        "delete",
        "desc",
        "distinct",
        "drop",
        "else",
        "end",
        "exists",
        "false",
        "foreign",
        "from",
        "full",
        "group",
        "having",
        "in",
        "index",
        "inner",
        "insert",
        "into",
        "is",
        "join",
        "key",
        "left",
        "like",
        "limit",
        "not",
        "null",
        "offset",
        "on",
        "or",
        "order",
        "outer",
        "primary",
        "references",
        "right",
        "select",
        "set",
        "status",
        "table",
        "then",
        "time",
        "timestamp",
        "true",
        "union",
        "unique",
        "update",
        "user",
        "users",
        "using",
        "value",
        "values",
        "when",
        "where",
        "with",
    }
)

SAFE_TABLE_NAME_REGEX = re.compile(r"^[a-z][a-z0-9_]{2,63}$")


def sanitize_single_column(raw_name: Any) -> str:
    """Convert an arbitrary column header into a safe lowercase snake_case identifier."""
    text_val = str(raw_name).strip().lower()
    text_val = re.sub(r"[\s\-/]+", "_", text_val)
    text_val = re.sub(r"[^a-z0-9_]", "", text_val)
    text_val = re.sub(r"_+", "_", text_val).strip("_")

    if not text_val:
        text_val = "column"
    if text_val[0].isdigit():
        text_val = f"col_{text_val}"
    if text_val in SQL_RESERVED_KEYWORDS:
        text_val = f"{text_val}_col"

    return text_val[:64]


def sanitize_column_names(columns: Iterable[Any]) -> List[str]:
    """Sanitize a sequence of column names, resolving collisions deterministically."""
    seen: Dict[str, int] = {}
    sanitized: List[str] = []

    for col in columns:
        base = sanitize_single_column(col)
        if base not in seen:
            seen[base] = 1
            sanitized.append(base)
        else:
            count = seen[base] + 1
            seen[base] = count
            suffix = f"_{count}"
            candidate = f"{base[: 64 - len(suffix)]}{suffix}"
            while candidate in seen:
                count += 1
                suffix = f"_{count}"
                candidate = f"{base[: 64 - len(suffix)]}{suffix}"
            seen[candidate] = 1
            sanitized.append(candidate)

    return sanitized


def generate_table_name(db: Session, user_id: int, original_filename: str) -> str:
    """Generate a unique SQL-safe table name: `ds_<user_id>_<timestamp>_<slug>`."""
    stem = Path(original_filename).stem.lower()
    slug = re.sub(r"[^a-z0-9]+", "_", stem).strip("_") or "dataset"
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    prefix = f"ds_{int(user_id)}_{timestamp}_"
    max_slug_len = max(4, 60 - len(prefix))
    base_name = f"{prefix}{slug[:max_slug_len]}".rstrip("_")

    candidate = base_name
    counter = 2
    while (
        db.query(UploadedDataset)
        .filter(UploadedDataset.table_name == candidate)
        .first()
        is not None
    ):
        suffix = f"_{counter}"
        candidate = f"{base_name[: 64 - len(suffix)]}{suffix}"
        counter += 1

    return candidate


def save_dataframe_to_sql(
    engine: Engine,
    db: Session,
    user_id: int,
    df: pd.DataFrame,
    original_filename: str,
    file_size_kb: float,
) -> UploadedDataset:
    """Sanitize DataFrame columns, persist rows to a SQL table, and log metadata."""
    if df is None or df.empty or len(df.columns) == 0:
        raise ValueError("Cannot save an empty dataset.")

    clean_df = df.copy()
    clean_df.columns = sanitize_column_names(clean_df.columns)

    table_name = generate_table_name(db, user_id, original_filename)
    if not SAFE_TABLE_NAME_REGEX.match(table_name):
        raise ValueError(f"Generated unsafe table name: {table_name!r}")

    clean_df.to_sql(
        name=table_name,
        con=engine,
        if_exists="replace",
        index=False,
        chunksize=500,
    )

    dataset = UploadedDataset(
        user_id=int(user_id),
        original_filename=Path(original_filename).name,
        table_name=table_name,
        row_count=int(len(clean_df)),
        col_count=int(len(clean_df.columns)),
        file_size_kb=round(float(file_size_kb), 2),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)

    from auth.security import log_activity

    log_activity(
        db=db,
        user_id=int(user_id),
        action_type="DATASET_UPLOADED",
        details=(
            f"Saved '{dataset.original_filename}' to table '{dataset.table_name}' "
            f"({dataset.row_count} rows, {dataset.col_count} columns)."
        ),
        status="success",
    )
    return dataset


def list_user_datasets(
    db: Session,
    user_id: int,
    role: str,
) -> List[UploadedDataset]:
    """Return stored datasets visible to the current user (`admin` sees all)."""
    query = db.query(UploadedDataset)
    if str(role).lower() != "admin":
        query = query.filter(UploadedDataset.user_id == int(user_id))
    return query.order_by(
        desc(UploadedDataset.uploaded_at),
        desc(UploadedDataset.id),
    ).all()


def load_dataset_dataframe(
    engine: Engine,
    table_name: str,
    db: Optional[Session] = None,
) -> pd.DataFrame:
    """Validate `table_name` against `uploaded_datasets` and load into a DataFrame."""
    if not table_name or not SAFE_TABLE_NAME_REGEX.match(table_name):
        raise ValueError(f"Invalid dataset table name: {table_name!r}")

    if db is not None:
        record = (
            db.query(UploadedDataset)
            .filter(UploadedDataset.table_name == table_name)
            .first()
        )
    else:
        with SessionLocal() as local_db:
            record = (
                local_db.query(UploadedDataset)
                .filter(UploadedDataset.table_name == table_name)
                .first()
            )

    if record is None:
        raise ValueError(f"Dataset table '{table_name}' is not registered.")

    if not inspect(engine).has_table(table_name):
        raise ValueError(f"Registered table '{table_name}' does not exist in SQL.")

    return pd.read_sql_table(table_name, con=engine)


def delete_dataset(
    engine: Engine,
    db: Session,
    dataset_id: int,
    user_id: int,
    role: str,
) -> Tuple[bool, str]:
    """Drop the underlying SQL table, remove metadata, and record `DATASET_DELETED`."""
    dataset = (
        db.query(UploadedDataset)
        .filter(UploadedDataset.id == int(dataset_id))
        .first()
    )
    if dataset is None:
        return False, "Dataset not found."

    if str(role).lower() != "admin" and dataset.user_id != int(user_id):
        return False, "You do not have permission to delete this dataset."

    table_name = dataset.table_name
    if not SAFE_TABLE_NAME_REGEX.match(table_name):
        return False, "Refusing to drop invalid table identifier."

    quoted_table = engine.dialect.identifier_preparer.quote(table_name)
    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {quoted_table}"))

    deleted_name = dataset.original_filename
    db.delete(dataset)
    db.commit()

    from auth.security import log_activity

    log_activity(
        db=db,
        user_id=int(user_id),
        action_type="DATASET_DELETED",
        details=f"Deleted dataset '{deleted_name}' (table '{table_name}').",
        status="success",
    )
    return True, f"Deleted '{deleted_name}' from SQL database."
