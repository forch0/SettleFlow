"""Content-addressed file storage (implementation plan D-6).

Files land at ``<storage_dir>/<org_id>/<sha256>``. Hashing happens during the
streaming write, so arbitrarily large uploads never sit in memory, and the
hash doubles as the dedupe key. The interface is deliberately narrow so an
S3-backed store can replace it without touching import logic.
"""

import hashlib
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings
from app.core.exceptions import ValidationError

_CHUNK = 1024 * 1024  # 1 MiB

ALLOWED_EXTENSIONS = frozenset({".csv", ".xlsx"})


class FileStore:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or get_settings().storage_dir

    def save_stream(
        self, organization_id: object, stream: BinaryIO, *, max_bytes: int
    ) -> tuple[str, str, int]:
        """Persist ``stream``; return (relative_path, sha256_hex, size_bytes)."""
        digest = hashlib.sha256()
        size = 0
        tmp_dir = self.root / str(organization_id)
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_dir / ".uploading"
        with tmp_path.open("wb") as out:
            while chunk := stream.read(_CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    tmp_path.unlink(missing_ok=True)
                    raise ValidationError(
                        "File exceeds the maximum upload size",
                        code="FILE_TOO_LARGE",
                        details={"max_bytes": max_bytes},
                    )
                digest.update(chunk)
                out.write(chunk)
        file_hash = digest.hexdigest()
        final_path = tmp_dir / file_hash
        tmp_path.replace(final_path)  # idempotent: same content, same name
        return f"{organization_id}/{file_hash}", file_hash, size

    def open(self, relative_path: str) -> BinaryIO:
        return (self.root / relative_path).open("rb")

    def path(self, relative_path: str) -> Path:
        return self.root / relative_path


def validate_extension(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"Unsupported file type {suffix!r}; expected one of {sorted(ALLOWED_EXTENSIONS)}",
            code="INVALID_FILE_TYPE",
            details={"filename": filename},
        )
    return suffix


