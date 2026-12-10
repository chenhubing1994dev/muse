"""SQLite schema initialization, migrations, and additive indexes for TaskQueue.

Extracted from task_queue.py to separate DDL/migrations from runtime queue logic.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable


def init_task_queue_schema(
    connection: sqlite3.Connection,
    *,
    add_column_idempotent: Callable[[str, str, str], None],
    migrate_event_hash_chain: Callable[[], None],
) -> None:
    """Initialize TaskQueue tables, legacy migrations, and performance indexes."""
    connection.execute(
        """CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE,
            title TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN
                ('queued', 'running', 'waiting_approval', 'succeeded', 'failed', 'cancelled')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            lease_owner TEXT,
            lease_expires_at TEXT,
            heartbeat_at TEXT,
            attempts INTEGER NOT NULL DEFAULT 0,
            priority INTEGER NOT NULL DEFAULT 50,
            estimated_seconds INTEGER NOT NULL DEFAULT 900,
            workload_class TEXT NOT NULL DEFAULT 'general',
            recovery_policy TEXT NOT NULL DEFAULT 'retry',
            depends_on_json TEXT NOT NULL DEFAULT '[]'
        )"""
    )
    # Backward-compatible migration for databases created by earlier Muse versions.
    columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(tasks)")
    }
    for name, declaration in (
        ("idempotency_key", "TEXT"),
        ("lease_owner", "TEXT"),
        ("lease_expires_at", "TEXT"),
        ("heartbeat_at", "TEXT"),
        ("attempts", "INTEGER NOT NULL DEFAULT 0"),
        ("priority", "INTEGER NOT NULL DEFAULT 50"),
        ("estimated_seconds", "INTEGER NOT NULL DEFAULT 900"),
        ("workload_class", "TEXT NOT NULL DEFAULT 'general'"),
        ("recovery_policy", "TEXT NOT NULL DEFAULT 'retry'"),
        ("depends_on_json", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        if name not in columns:
            add_column_idempotent("tasks", name, declaration)
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_idempotency_key "
        "ON tasks(idempotency_key) WHERE idempotency_key IS NOT NULL"
    )
    if "recovery_policy" not in columns:
        legacy_media = connection.execute(
            "SELECT id, payload_json FROM tasks"
        ).fetchall()
        for row in legacy_media:
            try:
                payload = json.loads(row["payload_json"])
            except (TypeError, ValueError):
                continue
            if isinstance(payload, dict) and payload.get("kind") == "ffmpeg_transcode":
                connection.execute(
                    "UPDATE tasks SET recovery_policy = 'manual' WHERE id = ?",
                    (row["id"],),
                )
    connection.execute("""CREATE TABLE IF NOT EXISTS task_events (
        event_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, event_type TEXT NOT NULL,
        actor TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
        previous_hash TEXT NOT NULL DEFAULT '', event_hash TEXT NOT NULL DEFAULT '',
        FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
    )""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_task_time ON task_events(task_id, created_at, event_id)")
    # Additive index for runtime_estimate_seconds(), which runs on every enqueue without an explicit
    # estimate: filter by event_type and read newest-first without a full scan + sort.
    connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_type_time ON task_events(event_type, created_at)")
    event_columns = {row["name"] for row in connection.execute("PRAGMA table_info(task_events)")}
    if "previous_hash" not in event_columns:
        add_column_idempotent("task_events", "previous_hash", "TEXT NOT NULL DEFAULT ''")
    if "event_hash" not in event_columns:
        add_column_idempotent("task_events", "event_hash", "TEXT NOT NULL DEFAULT ''")
    connection.execute("""CREATE TABLE IF NOT EXISTS approval_credentials (
        nonce_hash TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, issuer TEXT NOT NULL,
        source TEXT NOT NULL, issued_at TEXT NOT NULL, expires_at TEXT NOT NULL,
        signature TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('issued','consumed','expired')),
        consumed_at TEXT, FOREIGN KEY(ticket_id) REFERENCES tasks(id) ON DELETE CASCADE
    )""")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_created_at_id "
        "ON tasks(created_at DESC, id DESC)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_tasks_kind_created_at "
        "ON tasks(json_extract(payload_json, '$.kind'), created_at DESC, id DESC)"
    )
    migrate_event_hash_chain()
