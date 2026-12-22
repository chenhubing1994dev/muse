"""Dual-engine SQL accelerator backed by Turso (`pyturso` / Rust SQLite) with tuned SQLite3 fallback.

Supports `MUSE_SQL_ENGINE=auto|turso|sqlite`:
- `auto` (default): uses `pyturso` (`import turso`) when installed and compatible with the requested
  connection options, otherwise falls back transparently to stdlib `sqlite3` with tuned WAL,
  mmap, and page-cache PRAGMAs.
- `turso`: prefers `pyturso` (raises RuntimeError if unavailable when `strict=True`).
- `sqlite`: forces stdlib `sqlite3` with tuned performance PRAGMAs.

Provides:
- `connect_sql(database, ...)`: drop-in accelerated connection factory.
- `concurrent_write(conn)`: context manager issuing `BEGIN CONCURRENT` on Turso MVCC connections
  or `BEGIN IMMEDIATE` on stdlib SQLite3 connections.
- `get_sql_engine_status()`: runtime diagnostic snapshot of active engine and PRAGMA profile.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import turso as _turso_mod  # type: ignore[import-not-found]
except Exception:
    _turso_mod = None

DEFAULT_BUSY_TIMEOUT_MS = 10_000
DEFAULT_CACHE_SIZE_KIB = -64_000  # 64 MiB page cache
DEFAULT_MMAP_SIZE_BYTES = 268_435_456  # 256 MiB mmap I/O

_FAST_PRAGMAS: tuple[str, ...] = (
    f"PRAGMA busy_timeout={DEFAULT_BUSY_TIMEOUT_MS}",
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA temp_store=MEMORY",
    f"PRAGMA cache_size={DEFAULT_CACHE_SIZE_KIB}",
    f"PRAGMA mmap_size={DEFAULT_MMAP_SIZE_BYTES}",
)


def is_turso_available() -> bool:
    """Return True if the `pyturso` Rust SQLite engine is importable."""
    return _turso_mod is not None and hasattr(_turso_mod, "connect")


def resolve_sql_engine(preference: str | None = None) -> str:
    """Resolve effective SQL engine: `'turso'` or `'sqlite3'`."""
    pref = str(preference or os.getenv("MUSE_SQL_ENGINE", "auto")).strip().lower()
    if pref in {"sqlite", "sqlite3"}:
        return "sqlite3"
    if pref == "turso":
        return "turso" if is_turso_available() else "sqlite3"
    return "turso" if is_turso_available() else "sqlite3"


def is_turso_connection(conn: Any) -> bool:
    """Heuristic check whether a connection object originates from `pyturso`."""
    if conn is None:
        return False
    return type(conn).__module__.startswith("turso")


def _apply_fast_pragmas(
    conn: Any,
    *,
    wal: bool = True,
    foreign_keys: bool = False,
    read_only: bool = False,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> None:
    if foreign_keys:
        try:
            conn.execute("PRAGMA foreign_keys=ON")
        except Exception:
            pass
    if busy_timeout_ms > 0:
        try:
            conn.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        except Exception:
            pass
    if read_only:
        try:
            conn.execute("PRAGMA temp_store=MEMORY")
            conn.execute(f"PRAGMA cache_size={DEFAULT_CACHE_SIZE_KIB}")
            conn.execute(f"PRAGMA mmap_size={DEFAULT_MMAP_SIZE_BYTES}")
        except Exception:
            pass
        return
    if wal:
        for pragma in _FAST_PRAGMAS[1:]:
            try:
                conn.execute(pragma)
            except Exception:
                pass
    else:
        for pragma in _FAST_PRAGMAS[2:]:
            try:
                conn.execute(pragma)
            except Exception:
                pass


def connect_sql(
    database: str | Path,
    *,
    timeout: float = 10.0,
    isolation_level: str | None = "",
    check_same_thread: bool = True,
    uri: bool = False,
    row_factory: Any = None,
    wal: bool = True,
    foreign_keys: bool = False,
    read_only: bool = False,
    engine: str | None = None,
    strict_turso: bool = False,
) -> Any:
    """Open a Turso-accelerated connection when available, else tuned stdlib `sqlite3`."""
    db_arg: str | Path = database
    is_memory = str(database) == ":memory:"
    chosen = resolve_sql_engine(engine)
    pref = str(engine or os.getenv("MUSE_SQL_ENGINE", "auto")).strip().lower()

    if strict_turso and pref == "turso" and not is_turso_available():
        raise RuntimeError("MUSE_SQL_ENGINE=turso requested, but pyturso is not installed")

    use_turso = (
        chosen == "turso"
        and _turso_mod is not None
        and not uri
        and not read_only
    )

    if use_turso:
        try:
            conn = _turso_mod.connect(str(db_arg))
            if row_factory is not None and row_factory is not sqlite3.Row:
                conn.row_factory = row_factory
            _apply_fast_pragmas(
                conn,
                wal=wal and not is_memory,
                foreign_keys=foreign_keys,
                read_only=read_only,
                busy_timeout_ms=int(max(1.0, float(timeout)) * 1000),
            )
            return conn
        except Exception:
            if strict_turso:
                raise

    kwargs: dict[str, Any] = {
        "timeout": timeout,
        "check_same_thread": check_same_thread,
        "uri": uri,
    }
    if isolation_level != "":
        kwargs["isolation_level"] = isolation_level

    conn = sqlite3.connect(db_arg, **kwargs)
    if row_factory is not None:
        conn.row_factory = row_factory
    _apply_fast_pragmas(
        conn,
        wal=wal and not is_memory,
        foreign_keys=foreign_keys,
        read_only=read_only,
        busy_timeout_ms=int(max(1.0, float(timeout)) * 1000),
    )
    return conn


@contextmanager
def concurrent_write(conn: Any) -> Iterator[Any]:
    """Begin an optimistic MVCC write txn on Turso (`BEGIN CONCURRENT`) or `BEGIN IMMEDIATE` on SQLite3."""
    begin_sql = "BEGIN CONCURRENT" if is_turso_connection(conn) else "BEGIN IMMEDIATE"
    conn.execute(begin_sql)
    try:
        yield conn
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    else:
        conn.execute("COMMIT")


def get_sql_engine_status() -> dict[str, Any]:
    """Return runtime SQL engine capability and tuning diagnostics."""
    pref = str(os.getenv("MUSE_SQL_ENGINE", "auto")).strip().lower() or "auto"
    turso_ok = is_turso_available()
    active = resolve_sql_engine(pref)
    return {
        "active_engine": active,
        "engine_preference": pref,
        "turso_available": turso_ok,
        "turso_package": "pyturso" if turso_ok else None,
        "mvcc_concurrent_writes": active == "turso",
        "sqlite_version": sqlite3.sqlite_version,
        "pragmas": {
            "busy_timeout_ms": DEFAULT_BUSY_TIMEOUT_MS,
            "journal_mode": "WAL",
            "synchronous": "NORMAL",
            "temp_store": "MEMORY",
            "cache_size_kib": abs(DEFAULT_CACHE_SIZE_KIB),
            "mmap_size_bytes": DEFAULT_MMAP_SIZE_BYTES,
        },
    }
