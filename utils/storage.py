"""File storage abstraction supporting local disk with a cloud/S3 extension hook."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config.settings import settings


class StorageManager:
    """Manages persisted raw dataset uploads across configured storage backends."""

    def __init__(
        self,
        backend: Optional[str] = None,
        base_dir: Optional[Path] = None,
    ) -> None:
        self.backend = (backend or settings.storage_backend).strip().lower()
        self.base_dir = Path(base_dir or settings.upload_dir)

    @staticmethod
    def _safe_filename(filename: str) -> str:
        """Strip directory components and unsafe characters from an upload name."""
        base = Path(filename).name
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
        return cleaned or "dataset.csv"

    def save_file(self, user_id: int, filename: str, data: bytes) -> str:
        """Persist raw upload bytes and return a backend storage reference."""
        safe_name = self._safe_filename(filename)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        stamped_name = f"{timestamp}_{safe_name}"

        if self.backend == "local":
            user_dir = self.base_dir / f"user_{int(user_id)}"
            user_dir.mkdir(parents=True, exist_ok=True)
            target_path = user_dir / stamped_name
            target_path.write_bytes(data)
            return str(target_path)

        if self.backend == "s3":
            raise NotImplementedError(
                "S3 storage backend hook is configured for boto3 integration; "
                "set STORAGE_BACKEND=local for local workspace persistence."
            )

        raise ValueError(f"Unsupported STORAGE_BACKEND: {self.backend!r}")

    def delete_file(self, storage_ref: str) -> bool:
        """Remove a stored file if using local backend."""
        if self.backend != "local" or not storage_ref:
            return False
        path = Path(storage_ref)
        if path.exists() and path.is_file():
            path.unlink()
            return True
        return False
