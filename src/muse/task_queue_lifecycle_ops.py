"""Task lifecycle state-transition operations extracted from muse.task_queue."""
from __future__ import annotations

import json
from typing import Any


def cancel_task_impl(
    queue: Any,
    task_id: str,
    *,
    cancelled_by: str,
    reason: str = "",
    workflow_expected_revision: int | None = None,
) -> dict[str, Any]:
    """Cancel work that has not started; running handlers require cooperative stop."""
    if not isinstance(cancelled_by, str) or not cancelled_by.strip() or len(cancelled_by) > 120:
        raise ValueError("cancelled_by must be non-empty text of at most 120 characters")
    if not isinstance(reason, str) or len(reason) > 500:
        raise ValueError("reason must be text of at most 500 characters")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        row = queue._connection.execute(
            "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None or row["status"] not in {"queued", "waiting_approval"}:
            raise ValueError("only queued or waiting_approval tasks can be cancelled")
        if workflow_expected_revision is not None:
            if (isinstance(workflow_expected_revision, bool)
                    or not isinstance(workflow_expected_revision, int)
                    or workflow_expected_revision < 0):
                raise ValueError("workflow_expected_revision must be a non-negative integer")
            actual_revision = queue.workflow_revision(task_id)
            if actual_revision != workflow_expected_revision:
                raise RuntimeError(
                    f"workflow revision conflict: expected {workflow_expected_revision}, found {actual_revision}"
                )
        now = queue._now()
        payload = json.loads(row["payload_json"])
        payload["_cancellation"] = {
            "cancelled_by": cancelled_by.strip(),
            "cancelled_at": now,
            "reason": reason.strip(),
        }
        cursor = queue._connection.execute(
            "UPDATE tasks SET status = 'cancelled', payload_json = ?, updated_at = ?, "
            "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
            "WHERE id = ? AND status IN ('queued', 'waiting_approval')",
            (json.dumps(payload, ensure_ascii=False), now, task_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("task is no longer cancellable")
        queue._record_event(task_id, "ticket.cancelled", cancelled_by.strip(), {"reason": reason.strip()})
        if workflow_expected_revision is not None:
            queue._record_event(
                task_id, "workflow.cancelled", cancelled_by.strip(),
                {"stop_reason": reason.strip() or "operator_cancel", "next_action": None},
            )
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    task = queue.get(task_id)
    assert task is not None
    return task


def pause_task_impl(queue: Any, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
    """Pause a queued task by parking it in waiting_approval with an explicit paused marker."""
    if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
        raise PermissionError("pause_task requires a named human identity (user: or human:)")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        row = queue._connection.execute(
            "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"task not found: {task_id}")
        if row["status"] != "queued":
            raise ValueError(f"only queued tasks can be paused (current status: {row['status']})")
        payload = json.loads(row["payload_json"])
        now = queue._now()
        lc = dict(payload.get("_lifecycle") or {})
        lc.update({"paused": True, "paused_by": actor.strip(), "paused_at": now, "pause_reason": reason[:300]})
        payload["_lifecycle"] = lc
        queue._connection.execute(
            "UPDATE tasks SET status = 'waiting_approval', payload_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), now, task_id),
        )
        queue._record_event(task_id, "task.paused", actor.strip(), {"reason": reason[:300]})
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    task = queue.get(task_id)
    assert task is not None
    return task


def resume_task_impl(queue: Any, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
    """Resume a previously paused task back to queued (cannot bypass normal approval gates)."""
    if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
        raise PermissionError("resume_task requires a named human identity (user: or human:)")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        row = queue._connection.execute(
            "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"task not found: {task_id}")
        payload = json.loads(row["payload_json"])
        lc = dict(payload.get("_lifecycle") or {})
        if row["status"] != "waiting_approval" or not lc.get("paused"):
            raise PermissionError("only explicitly paused tasks can be resumed via resume_task; unapproved tasks require approve()")
        now = queue._now()
        lc.update({"paused": False, "resumed_by": actor.strip(), "resumed_at": now, "resume_reason": reason[:300]})
        payload["_lifecycle"] = lc
        queue._connection.execute(
            "UPDATE tasks SET status = 'queued', payload_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), now, task_id),
        )
        queue._record_event(task_id, "task.resumed", actor.strip(), {"reason": reason[:300]})
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    task = queue.get(task_id)
    assert task is not None
    return task


def retry_task_impl(queue: Any, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
    """Re-queue a failed or cancelled task with full audit trail."""
    if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
        raise PermissionError("retry_task requires a named human identity (user: or human:)")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        row = queue._connection.execute(
            "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"task not found: {task_id}")
        if row["status"] not in {"failed", "cancelled"}:
            raise ValueError(f"only failed or cancelled tasks can be retried (current status: {row['status']})")
        payload = json.loads(row["payload_json"])
        now = queue._now()
        lc = dict(payload.get("_lifecycle") or {})
        lc["retry_count"] = int(lc.get("retry_count", 0)) + 1
        lc["last_retried_by"] = actor.strip()
        lc["last_retried_at"] = now
        lc["retry_reason"] = reason[:300]
        payload["_lifecycle"] = lc
        queue._connection.execute(
            "UPDATE tasks SET status = 'queued', lease_owner = NULL, lease_expires_at = NULL, "
            "payload_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), now, task_id),
        )
        queue._record_event(task_id, "task.retried", actor.strip(), {"reason": reason[:300], "retry_count": lc["retry_count"]})
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    task = queue.get(task_id)
    assert task is not None
    return task
