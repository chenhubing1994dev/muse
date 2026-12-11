"""Read-only runtime, attempt, and failure telemetry aggregates for TaskQueue."""
from __future__ import annotations

import json
import statistics
from datetime import datetime, timezone
from typing import Any


def runtime_estimate_seconds(
    connection: Any,
    *,
    workload_class: str = "general",
    default_estimate_seconds: int = 900,
    min_samples: int = 3,
    max_events: int = 4000,
) -> dict[str, Any]:
    """Calibrate a conservative class-specific estimate from successful attempts.

    Only lifecycle timestamps and the fixed succeeded status are read. Titles,
    payloads, worker identities and event contents are never returned.
    """
    if not isinstance(workload_class, str) or workload_class not in {
        "general",
        "research",
        "coding",
        "media",
        "writing",
        "operations",
    }:
        raise ValueError("workload_class must be a supported class")
    for name, value, minimum, maximum in (
        ("default_estimate_seconds", default_estimate_seconds, 1, 86400),
        ("min_samples", min_samples, 1, 100),
        ("max_events", max_events, 2, 20000),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(f"{name} is outside its allowed range")
    rows = connection.execute(
        """SELECT task_id, event_type, payload_json, created_at FROM (
            SELECT task_events.task_id, task_events.event_type,
                   task_events.payload_json, task_events.created_at,
                   task_events.rowid AS event_rowid
            FROM task_events
            JOIN tasks ON tasks.id = task_events.task_id
            WHERE task_events.event_type IN ('assignment.claimed', 'ticket.status_changed')
              AND tasks.workload_class = ?
            ORDER BY task_events.created_at DESC, task_events.rowid DESC LIMIT ?
        ) ORDER BY created_at ASC, event_rowid ASC""",
        (workload_class, max_events),
    ).fetchall()
    active_claims: dict[str, datetime] = {}
    durations: list[int] = []
    for row in rows:
        try:
            timestamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            timestamp = timestamp.astimezone(timezone.utc)
            if row["event_type"] == "assignment.claimed":
                active_claims[row["task_id"]] = timestamp
                continue
            payload = json.loads(row["payload_json"])
            if not isinstance(payload, dict) or payload.get("status") != "succeeded":
                continue
            started = active_claims.pop(row["task_id"], None)
            if started is None:
                continue
            duration = (timestamp - started).total_seconds()
            if 1 <= duration <= 86400:
                durations.append(int(round(duration)))
        except (TypeError, ValueError, AttributeError):
            continue
    sample_count = len(durations)
    if sample_count < min_samples:
        return {
            "estimated_seconds": default_estimate_seconds,
            "median_seconds": None,
            "sample_count": sample_count,
            "source": "configured_default",
            "minimum_samples": min_samples,
            "workload_class": workload_class,
        }
    median_seconds = int(round(statistics.median(durations)))
    return {
        "estimated_seconds": median_seconds,
        "median_seconds": median_seconds,
        "sample_count": sample_count,
        "source": "historical_median",
        "minimum_samples": min_samples,
        "workload_class": workload_class,
    }


def aggregate_attempt_metrics(connection: Any, *, since: str) -> dict[str, int]:
    """Return recent task/retry aggregates without reading titles or payloads."""
    if not isinstance(since, str) or not since.strip():
        raise ValueError("since must be a non-empty ISO-8601 timestamp")
    try:
        cutoff = datetime.fromisoformat(since.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("since must be a valid ISO-8601 timestamp") from exc
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("since must include a timezone")
    stamp = cutoff.astimezone(timezone.utc).isoformat()
    row = connection.execute(
        "SELECT COUNT(*) AS tasks_seen, "
        "COALESCE(SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END), 0) AS failed_tasks, "
        "COALESCE(SUM(CASE WHEN attempts > 1 THEN 1 ELSE 0 END), 0) AS retried_tasks, "
        "COALESCE(SUM(CASE WHEN attempts > 1 THEN attempts - 1 ELSE 0 END), 0) AS retry_attempts "
        "FROM tasks WHERE updated_at >= ?",
        (stamp,),
    ).fetchone()
    return {
        key: int(row[key])
        for key in ("tasks_seen", "failed_tasks", "retried_tasks", "retry_attempts")
    }


def aggregate_failure_metrics(
    connection: Any, *, since: str, max_events: int = 20000
) -> dict[str, Any]:
    """Aggregate sanitized failure classifications without exposing task content."""
    if not isinstance(since, str) or not since.strip():
        raise ValueError("since must be a non-empty ISO-8601 timestamp")
    try:
        cutoff = datetime.fromisoformat(since.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("since must be a valid ISO-8601 timestamp") from exc
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("since must include a timezone")
    if isinstance(max_events, bool) or not isinstance(max_events, int) or not 1 <= max_events <= 20000:
        raise ValueError("max_events must be an integer between 1 and 20000")
    rows = connection.execute(
        "SELECT payload_json FROM task_events WHERE event_type='failure.classified' "
        "AND created_at >= ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (cutoff.astimezone(timezone.utc).isoformat(), max_events),
    ).fetchall()
    by_code: dict[str, int] = {}
    by_code_detail: dict[str, dict[str, Any]] = {}
    by_category: dict[str, int] = {}
    retryable = non_retryable = 0
    for row in rows:
        try:
            payload = json.loads(row["payload_json"])
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        code = payload.get("error_code")
        category = payload.get("failure_category")
        can_retry = payload.get("retryable")
        if not isinstance(code, str) or not isinstance(category, str) or not isinstance(can_retry, bool):
            continue
        by_code[code] = by_code.get(code, 0) + 1
        by_category[category] = by_category.get(category, 0) + 1
        detail = by_code_detail.setdefault(
            code,
            {
                "category": category,
                "occurrences": 0,
                "retryable": 0,
                "non_retryable": 0,
            },
        )
        if detail["category"] != category:
            detail["category"] = "mixed"
        detail["occurrences"] += 1
        if can_retry:
            retryable += 1
            detail["retryable"] += 1
        else:
            non_retryable += 1
            detail["non_retryable"] += 1
    return {
        "total_failures": sum(by_code.values()),
        "by_code": dict(sorted(by_code.items())),
        "by_code_detail": {key: by_code_detail[key] for key in sorted(by_code_detail)},
        "by_category": dict(sorted(by_category.items())),
        "retryable": retryable,
        "non_retryable": non_retryable,
        "sample_limit": max_events,
    }
