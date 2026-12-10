"""Canonical streaming file-hashing helpers for Muse."""
from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Return the lowercase SHA-256 hex digest of a file using streaming reads."""
    file_path = Path(path)
    with file_path.open("rb") as handle:
        if hasattr(hashlib, "file_digest"):
            return hashlib.file_digest(handle, "sha256").hexdigest()
        digest = hashlib.sha256()
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
        return digest.hexdigest()
