"""Worker lease claim, heartbeat, and finish operations extracted from muse.task_queue."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any


def claim_next_task_impl(
    self, *, worker_id: str = "legacy-worker", lease_seconds: int = 60,
    max_attempts: int = 3, task_id: str | None = None,
) -> dict[str, Any] | None:
    if task_id is not None and (not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 128):
        raise ValueError("task_id must be non-empty text of at most 128 characters")
    if not worker_id.strip():
        raise ValueError("worker_id must not be empty")
    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be greater than zero")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    self._connection.execute("BEGIN IMMEDIATE")
    try:
        now = self._now_datetime()
        timestamp = now.isoformat()
        expires = (now + timedelta(seconds=lease_seconds)).isoformat()
        self._recover_expired_locked(timestamp, max_attempts)
        query = "SELECT id, payload_json, depends_on_json FROM tasks WHERE status = 'queued'"
        parameters: tuple[Any, ...] = ()
        if task_id is not None:
            query += " AND id = ?"
            parameters = (task_id,)
        query += " ORDER BY priority DESC, created_at, id"
        rows = self._connection.execute(query, parameters).fetchall()
        candidate_deps: dict[str, list[str]] = {}
        all_dep_ids: set[str] = set()
        for candidate in rows:
            deps = json.loads(candidate["depends_on_json"])
            candidate_deps[candidate["id"]] = deps
            if deps:
                all_dep_ids.update(deps)
        dependency_status_by_id: dict[str, str] = {}
        if all_dep_ids:
            dep_id_list = sorted(all_dep_ids)
            placeholders = ",".join("?" for _ in dep_id_list)
            dependency_rows = self._connection.execute(
                f"SELECT id, status FROM tasks WHERE id IN ({placeholders})",
                dep_id_list,
            ).fetchall()
            dependency_status_by_id = {row["id"]: row["status"] for row in dependency_rows}
        task_id = None
        failed_updates: list[tuple[str, str, str]] = []
        failed_events: list[str] = []
        for candidate in rows:
            if self.workflow_status(candidate["id"]) in {"paused", "cancelled"}:
                continue
            dependencies = candidate_deps[candidate["id"]]
            if dependencies:
                dependency_status = {
                    dep_id: dependency_status_by_id[dep_id]
                    for dep_id in dependencies
                    if dep_id in dependency_status_by_id
                }
                failed_dependencies = sorted(
                    dependency_id for dependency_id, status in dependency_status.items()
                    if status in {"failed", "cancelled"}
                )
                if failed_dependencies:
                    payload = json.loads(candidate["payload_json"])
                    payload["_dependency_failure"] = {"dependencies": failed_dependencies}
                    failed_updates.append((
                        json.dumps(payload, ensure_ascii=False),
                        timestamp,
                        candidate["id"],
                    ))
                    failed_events.append(candidate["id"])
                    dependency_status_by_id[candidate["id"]] = "failed"
                    continue
                if any(status != "succeeded" for status in dependency_status.values()):
                    continue
            task_id = candidate["id"]
            break
        if failed_updates:
            self._connection.executemany(
                "UPDATE tasks SET status='failed', payload_json=?, updated_at=? "
                "WHERE id=? AND status='queued'",
                failed_updates,
            )
            for failed_task_id in failed_events:
                self._record_event(failed_task_id, "ticket.status_changed", worker_id, {"status": "failed"})
                self._record_event(failed_task_id, "failure.classified", worker_id, {
                    "error_code": "dependency.failed", "failure_category": "dependency",
                    "retryable": False,
                    "recovery_guidance": "Resolve or replace the failed upstream Ticket before re-queuing this dependent task.",
                })
        if task_id is None:
            self._connection.commit()
            return None
        self._connection.execute(
            "UPDATE tasks SET status = 'running', updated_at = ?, lease_owner = ?, "
            "lease_expires_at = ?, heartbeat_at = ?, attempts = attempts + 1 "
            "WHERE id = ? AND status = 'queued'",
            (timestamp, worker_id, expires, timestamp, task_id),
        )
        attempts = int(self._connection.execute(
            "SELECT attempts FROM tasks WHERE id=?", (task_id,)
        ).fetchone()[0])
        lease_id = f"{task_id}:{attempts}"
        self._record_event(task_id, "assignment.claimed", worker_id, {
            "attempt": attempts,
            "lease_epoch": attempts,
            "lease_id": lease_id,
            "heartbeat_at": timestamp,
            "lease_expires_at": expires,
        })
        self._connection.commit()
        try:
            from muse.fascon_queue_bridge import mirror_task_claimed
            mirror_task_claimed(task_id)
        except Exception:
            pass
        return self.get(task_id)
    except Exception:
        self._connection.rollback()
        raise


def heartbeat_task_impl(
    self, task_id: str, *, worker_id: str, lease_seconds: int = 60
) -> dict[str, Any] | None:
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or lease_seconds <= 0:
        raise ValueError("lease_seconds must be a positive integer")
    if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
        raise ValueError("worker_id must be non-empty text of at most 120 characters")
    self._connection.execute("SAVEPOINT task_queue_heartbeat")
    try:
        # Acquire SQLite's writer lock before sampling the lease clock. A
        # busy_timeout wait must not let a stale pre-lock timestamp renew
        # a lease that expired while this heartbeat was waiting.
        self._connection.execute(
            "UPDATE tasks SET updated_at = updated_at WHERE id = ?",
            (task_id,),
        )
        now = self._now_datetime()
        timestamp = now.isoformat()
        expires = (now + timedelta(seconds=lease_seconds)).isoformat()
        cursor = self._connection.execute(
            "UPDATE tasks SET heartbeat_at = ?, lease_expires_at = ?, updated_at = ? "
            "WHERE id = ? AND status = 'running' AND lease_owner = ? "
            "AND lease_expires_at IS NOT NULL AND lease_expires_at > ?",
            (timestamp, expires, timestamp, task_id, worker_id.strip(), timestamp),
        )
        if cursor.rowcount != 1:
            self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
            return None
        attempts = int(self._connection.execute("SELECT attempts FROM tasks WHERE id = ?", (task_id,)).fetchone()[0])
        lease_id = f"{task_id}:{attempts}"
        self._record_event(task_id, "assignment.lease_heartbeat", worker_id.strip(), {
            "attempt": attempts,
            "lease_epoch": attempts,
            "lease_id": lease_id,
            "heartbeat_at": timestamp,
            "lease_expires_at": expires,
        })
        self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
        return self.get(task_id)
    except Exception:
        self._connection.execute("ROLLBACK TO SAVEPOINT task_queue_heartbeat")
        self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
        raise


def finish_task_impl(
    self, task_id: str, *, status: str, result: Any = None,
    worker_id: str | None = None,
) -> dict[str, Any] | None:
    if status not in {"succeeded", "failed", "cancelled", "waiting_approval"}:
        raise ValueError("invalid terminal or paused task status")
    now = self._now()
    owner_clause = " AND lease_owner = ?" if worker_id is not None else ""
    parameters: tuple[Any, ...] = (status, now, task_id)
    if worker_id is not None:
        parameters += (worker_id,)
    cursor = self._connection.execute(
        "UPDATE tasks SET status = ?, updated_at = ?, lease_owner = NULL, "
        "lease_expires_at = NULL, heartbeat_at = NULL "
        "WHERE id = ? AND status = 'running'" + owner_clause,
        parameters,
    )
    if cursor.rowcount != 1:
        self._connection.rollback()
        return None
    self._record_event(task_id, "ticket.status_changed", worker_id or "worker", {"status": status})
    if status == "failed" and isinstance(result, dict):
        error_code = result.get("error_code")
        failure_category = result.get("failure_category")
        retryable = result.get("retryable")
        recovery_guidance = result.get("recovery_guidance")
        exception_type = result.get("exception_type")
        allowed_categories = {
            "authorization", "configuration", "dependency", "execution", "input",
            "provider", "review", "storage", "system", "handler", "worker",
        }
        if (
            isinstance(error_code, str) and len(error_code) <= 80
            and re.fullmatch(r"[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*", error_code)
            and isinstance(failure_category, str) and failure_category in allowed_categories
            and isinstance(retryable, bool)
            and isinstance(recovery_guidance, str) and recovery_guidance.strip()
            and len(recovery_guidance) <= 240
        ):
            failure_payload = {
                "error_code": error_code, "failure_category": failure_category,
                "retryable": retryable, "recovery_guidance": recovery_guidance.strip(),
            }
            if (
                isinstance(exception_type, str) and len(exception_type) <= 80
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", exception_type)
            ):
                failure_payload["exception_type"] = exception_type
            self._record_event(
                task_id, "failure.classified", worker_id or "worker", failure_payload,
            )
    if result is not None:
        self._record_event(task_id, "report.submitted", worker_id or "worker", {"has_result": True})
        row = self._connection.execute(
            "SELECT payload_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        payload = json.loads(row["payload_json"])
        payload["_result"] = result
        self._connection.execute(
            "UPDATE tasks SET payload_json = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), task_id),
        )
    self._connection.commit()
    try:
        from muse.fascon_queue_bridge import mirror_task_finished
        mirror_task_finished(task_id, status=status)
    except Exception:
        pass
    return self.get(task_id)
