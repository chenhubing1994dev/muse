"""TaskQueue dual-database consistency auditing and safe SQLite-backup-first reconciliation.

Authoritative store policy:
- `data/tasks/muse.sqlite3` is the primary full-schema TaskQueue store (tasks, task_events,
  worker_runtime, approval_credentials, orchestration_runs, watchdog_checks).
- `data/commander/tasks.sqlite3` is a legacy/isolated Commander store when `MuseCommander`
  is instantiated without `task_db`.
- All audits are strictly read-only (`mode=ro`, `PRAGMA query_only=ON`).
- Reconciliation defaults to `dry_run=True`, uses SQLite Online Backup API (`Connection.backup`)
  before any write, is idempotent, never overwrites existing target rows, and never deletes
  the source database.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sqlite_online_backup(src_db: Path, dst_db: Path) -> dict[str, Any]:
    """Create a transactionally consistent SQLite backup using SQLite Online Backup API."""
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src_con = sqlite3.connect(f"file:{src_db.as_posix()}?mode=ro", uri=True, timeout=15)
    dst_con = sqlite3.connect(str(dst_db), timeout=15)
    try:
        src_con.backup(dst_con)
        dst_con.commit()
    finally:
        dst_con.close()
        src_con.close()
    return {
        "source": str(src_db),
        "backup": str(dst_db),
        "size_bytes": dst_db.stat().st_size,
        "sha256": _sha256_file(dst_db),
    }


def _read_tasks_ro(db_path: Path) -> dict[str, Any]:
    if not db_path.is_file():
        return {"exists": False, "rows": {}, "columns": [], "expired_running": [], "integrity": "missing"}
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        con.execute("PRAGMA query_only=ON")
        integ = con.execute("PRAGMA quick_check").fetchone()
        integrity = str(integ[0]) if integ else "unknown"
        has_tasks = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks'"
        ).fetchone()
        if not has_tasks:
            return {"exists": True, "rows": {}, "columns": [], "expired_running": [], "integrity": integrity}
        cols = [str(r[1]) for r in con.execute("PRAGMA table_info(tasks)").fetchall()]
        rows: dict[str, dict[str, Any]] = {}
        now_iso = datetime.now(timezone.utc).isoformat()
        expired_running: list[str] = []
        for tid, status, updated_at, lease_owner, lease_exp, idem in con.execute(
            "SELECT id, status, updated_at, lease_owner, lease_expires_at, idempotency_key FROM tasks"
        ).fetchall():
            rows[str(tid)] = {
                "status": str(status),
                "updated_at": str(updated_at or ""),
                "lease_owner": lease_owner,
                "lease_expires_at": lease_exp,
                "idempotency_key": idem,
            }
            if str(status) == "running" and lease_exp and str(lease_exp) < now_iso:
                expired_running.append(str(tid))
        return {
            "exists": True,
            "rows": rows,
            "columns": cols,
            "expired_running": expired_running,
            "integrity": integrity,
        }
    finally:
        con.close()


def audit_task_store_consistency(
    workspace_root: str | Path,
    *,
    commander_db: str | Path | None = None,
    runtime_db: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only consistency audit across Runtime and Commander TaskQueue SQLite stores."""
    ws = Path(workspace_root).resolve()
    rt_path = Path(runtime_db).resolve() if runtime_db is not None else (ws / "data" / "tasks" / "muse.sqlite3").resolve()
    cmd_path = Path(commander_db).resolve() if commander_db is not None else (ws / "data" / "commander" / "tasks.sqlite3").resolve()
    unified = rt_path == cmd_path

    rt = _read_tasks_ro(rt_path)
    cmd = rt if unified else _read_tasks_ro(cmd_path)

    rt_ids = set(rt["rows"])
    cmd_ids = set(cmd["rows"])
    overlap_ids = sorted(rt_ids & cmd_ids) if not unified else []
    divergent_ids = [
        {
            "task_id": tid,
            "runtime_status": rt["rows"][tid]["status"],
            "commander_status": cmd["rows"][tid]["status"],
        }
        for tid in overlap_ids
        if rt["rows"][tid]["status"] != cmd["rows"][tid]["status"]
    ]
    commander_only_count = 0 if unified else len(cmd_ids - rt_ids)
    runtime_only_count = 0 if unified else len(rt_ids - cmd_ids)

    if unified:
        verdict = "unified_single_store"
    elif divergent_ids:
        verdict = "divergent_split_brain"
    elif commander_only_count > 0:
        verdict = "split_non_overlapping"
    else:
        verdict = "split_clean"

    return {
        "verdict": verdict,
        "unified_store": unified,
        "runtime_store": {
            "exists": rt["exists"],
            "integrity": rt["integrity"],
            "task_count": len(rt["rows"]),
            "expired_running_leases": len(rt["expired_running"]),
            "schema_columns": len(rt["columns"]),
        },
        "commander_store": {
            "exists": cmd["exists"],
            "integrity": cmd["integrity"],
            "task_count": len(cmd["rows"]),
            "expired_running_leases": len(cmd["expired_running"]),
            "schema_columns": len(cmd["columns"]),
        },
        "overlap_count": len(overlap_ids),
        "divergent_count": len(divergent_ids),
        "divergent_sample": divergent_ids[:20],
        "commander_only_count": commander_only_count,
        "runtime_only_count": runtime_only_count,
    }


def migrate_tasks_to_authoritative_db(
    source_db: str | Path,
    target_db: str | Path,
    *,
    dry_run: bool = True,
    backup_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Safely and idempotently copy missing tasks/events from source_db into target_db.

    - Defaults to `dry_run=True` (no writes).
    - When `dry_run=False`, requires `backup_dir` and creates SQLite Online Backup API
      snapshots of both databases with SHA-256 manifest before modifying `target_db`.
    - Never overwrites existing task IDs in `target_db` and never deletes `source_db`.
    """
    src_path = Path(source_db).resolve()
    dst_path = Path(target_db).resolve()
    if src_path == dst_path:
        return {"ok": True, "dry_run": dry_run, "status": "already_unified", "migrated_tasks": 0, "skipped_existing": 0}
    if not src_path.is_file():
        return {"ok": False, "dry_run": dry_run, "error": "source_db does not exist"}
    if not dst_path.is_file():
        return {"ok": False, "dry_run": dry_run, "error": "target_db does not exist"}

    src_info = _read_tasks_ro(src_path)
    dst_info = _read_tasks_ro(dst_path)
    missing_ids = sorted(set(src_info["rows"]) - set(dst_info["rows"]))
    existing_ids = sorted(set(src_info["rows"]) & set(dst_info["rows"]))
    divergent = [
        tid for tid in existing_ids
        if src_info["rows"][tid]["status"] != dst_info["rows"][tid]["status"]
    ]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "would_migrate_tasks": len(missing_ids),
            "would_skip_existing": len(existing_ids),
            "divergent_existing_ids": divergent,
            "source_preserved": True,
        }

    if backup_dir is None:
        raise ValueError("backup_dir is required when dry_run=False")
    bdir = Path(backup_dir).resolve()
    bdir.mkdir(parents=True, exist_ok=True)
    src_bak = sqlite_online_backup(src_path, bdir / "source_tasks.sqlite3.bak")
    dst_bak = sqlite_online_backup(dst_path, bdir / "target_tasks.sqlite3.bak")
    (bdir / "MIGRATION_BACKUP_MANIFEST.json").write_text(
        json.dumps(
            {
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source_backup": src_bak,
                "target_backup": dst_bak,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    common_cols = [c for c in src_info["columns"] if c in set(dst_info["columns"])]
    if not common_cols or "id" not in common_cols:
        return {"ok": False, "dry_run": False, "error": "incompatible tasks table schema"}

    col_sql = ", ".join(common_cols)
    placeholders = ", ".join("?" for _ in common_cols)

    src_con = sqlite3.connect(f"file:{src_path.as_posix()}?mode=ro", uri=True, timeout=15)
    dst_con = sqlite3.connect(str(dst_path), timeout=15)
    migrated_tasks = 0
    migrated_events = 0
    try:
        src_con.execute("PRAGMA query_only=ON")
        dst_con.execute("BEGIN IMMEDIATE")
        chunk_size = 400
        for start in range(0, len(missing_ids), chunk_size):
            chunk = missing_ids[start : start + chunk_size]
            id_ph = ", ".join("?" for _ in chunk)
            rows = src_con.execute(
                f"SELECT {col_sql} FROM tasks WHERE id IN ({id_ph})",
                chunk,
            ).fetchall()
            if rows:
                before_changes = dst_con.total_changes
                dst_con.executemany(
                    f"INSERT OR IGNORE INTO tasks ({col_sql}) VALUES ({placeholders})",
                    rows,
                )
                migrated_tasks += dst_con.total_changes - before_changes
        # Copy task_events for migrated task IDs if table exists in both
        has_src_ev = src_con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_events'").fetchone()
        has_dst_ev = dst_con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_events'").fetchone()
        if has_src_ev and has_dst_ev and missing_ids:
            src_ev_cols = [str(r[1]) for r in src_con.execute("PRAGMA table_info(task_events)").fetchall()]
            dst_ev_cols = {str(r[1]) for r in dst_con.execute("PRAGMA table_info(task_events)").fetchall()}
            ev_cols = [c for c in src_ev_cols if c in dst_ev_cols and c != "id"]
            if ev_cols and "task_id" in ev_cols:
                ev_col_sql = ", ".join(ev_cols)
                ev_ph = ", ".join("?" for _ in ev_cols)
                for start in range(0, len(missing_ids), chunk_size):
                    chunk = missing_ids[start : start + chunk_size]
                    id_ph = ", ".join("?" for _ in chunk)
                    ev_rows = src_con.execute(
                        f"SELECT {ev_col_sql} FROM task_events WHERE task_id IN ({id_ph})",
                        chunk,
                    ).fetchall()
                    if ev_rows:
                        dst_con.executemany(
                            f"INSERT INTO task_events ({ev_col_sql}) VALUES ({ev_ph})",
                            ev_rows,
                        )
                        migrated_events += len(ev_rows)
        dst_con.commit()
    except Exception:
        dst_con.rollback()
        raise
    finally:
        src_con.close()
        dst_con.close()

    return {
        "ok": True,
        "dry_run": False,
        "migrated_tasks": migrated_tasks,
        "migrated_events": migrated_events,
        "skipped_existing": len(existing_ids),
        "divergent_existing_ids": divergent,
        "backup_manifest": str(bdir / "MIGRATION_BACKUP_MANIFEST.json"),
        "source_preserved": True,
    }
