"""One-shot video admission grant validation, lifecycle, and audit helpers for InitiativeStore."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import uuid
from typing import Any, Callable


def validate_video_admission_grant_fields(
    validate_stage_digest_fn: Callable[[Any, str], None],
    *,
    worker_id: Any,
    lease_epoch: Any,
    input_sha256: Any,
    dag_sha256: Any,
    batch_id: Any,
    batch_fingerprint: Any,
    handler_digest: Any,
    resource_digest: Any,
    cost_digest: Any,
    approval_task_id: Any,
    approval_event_id: Any,
    approved_by: Any,
    scope: Any,
    role: Any,
    required_capabilities: Any,
) -> list[str]:
    """Validate all admission grant binding fields and return sorted unique capabilities."""
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise ValueError("lease_epoch must be a positive integer")
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", batch_id):
        raise ValueError("batch_id must be a 1-128 character safe identifier")
    for value, field in (
        (input_sha256, "input_sha256"), (dag_sha256, "dag_sha256"),
        (batch_fingerprint, "batch_fingerprint"), (handler_digest, "handler_digest"),
        (resource_digest, "resource_digest"), (cost_digest, "cost_digest"),
    ):
        validate_stage_digest_fn(value, field)
    for value, field in ((approval_task_id, "approval_task_id"), (approval_event_id, "approval_event_id")):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
            raise ValueError(f"{field} must be 1-128 safe identifier characters")
    if not isinstance(approved_by, str) or not approved_by.strip() or len(approved_by) > 200 or any(ord(ch) < 32 for ch in approved_by):
        raise ValueError("approved_by must be non-empty bounded text")
    if not isinstance(scope, str) or not re.fullmatch(r"[a-z][a-z0-9_.:-]{0,127}", scope):
        raise ValueError("scope must be a lowercase scoped identifier")
    if not isinstance(role, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", role):
        raise ValueError("role must be a lowercase role identifier")
    if (not isinstance(required_capabilities, (list, tuple)) or not required_capabilities
            or len(required_capabilities) > 64):
        raise ValueError("required_capabilities must contain 1-64 capability identifiers")
    capabilities = []
    for capability in required_capabilities:
        if not isinstance(capability, str) or not re.fullmatch(r"[a-z][a-z0-9_.:-]{0,127}", capability):
            raise ValueError("required_capabilities contains an invalid capability identifier")
        if capability in capabilities:
            raise ValueError("required_capabilities must be unique")
        capabilities.append(capability)
    return sorted(capabilities)


def create_video_admission_grant(
    store: Any,
    attempt_id: str,
    *,
    worker_id: str,
    lease_epoch: int,
    input_sha256: str,
    dag_sha256: str,
    batch_id: str,
    batch_fingerprint: str,
    handler_digest: str,
    resource_digest: str,
    cost_digest: str,
    approval_task_id: str,
    approval_event_id: str,
    approved_by: str,
    scope: str,
    role: str,
    required_capabilities: list[str] | tuple[str, ...],
    ttl_seconds: int = 60,
    now: float | None = None,
    time_fn: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Bind a short-lived one-shot capability grant to the current Attempt lease and approval evidence."""
    store._validate_video_attempt_id(attempt_id)
    capabilities = store._validate_video_admission_grant_fields(
        worker_id=worker_id, lease_epoch=lease_epoch, input_sha256=input_sha256,
        dag_sha256=dag_sha256, batch_id=batch_id, batch_fingerprint=batch_fingerprint,
        handler_digest=handler_digest, resource_digest=resource_digest, cost_digest=cost_digest,
        approval_task_id=approval_task_id, approval_event_id=approval_event_id,
        approved_by=approved_by, scope=scope, role=role,
        required_capabilities=required_capabilities,
    )
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 300:
        raise ValueError("ttl_seconds must be between 1 and 300")
    current = time_fn() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(float(current)):
        raise ValueError("now must be a finite timestamp")
    current = float(current)
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        attempt = store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if attempt is None:
            raise KeyError(attempt_id)
        lease_expiry = float(attempt["lease_expires_at"] or 0)
        if (attempt["status"] != "running" or attempt["worker_id"] != worker_id
                or int(attempt["attempt_count"] or 0) != lease_epoch
                or lease_expiry <= current):
            raise ValueError("admission grant requires the current owning worker and an unexpired lease epoch")
        if not attempt["recipe_sha256"] or attempt["approval_task_id"] != approval_task_id:
            raise ValueError("admission grant approval task and recipe must match the current Attempt")
        binding = {
            "attempt_id": attempt_id, "worker_id": worker_id, "lease_epoch": lease_epoch,
            "lease_expires_at": lease_expiry, "recipe_sha256": attempt["recipe_sha256"],
            "input_sha256": input_sha256, "dag_sha256": dag_sha256, "batch_id": batch_id,
            "batch_fingerprint": batch_fingerprint, "handler_digest": handler_digest,
            "resource_digest": resource_digest, "cost_digest": cost_digest,
            "approval_task_id": approval_task_id, "approval_event_id": approval_event_id,
            "approved_by": approved_by.strip(), "scope": scope, "role": role,
            "required_capabilities": capabilities,
        }
        grant_key = hashlib.sha256(json.dumps(
            binding, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")).hexdigest()
        existing = store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_key=?", (grant_key,)
        ).fetchone()
        if existing is not None:
            if existing["status"] == "active" and float(existing["expires_at"]) > current:
                store.connection.commit()
                return store._decode_video_admission_grant(existing)
            raise ValueError("matching admission grant was already consumed, revoked, or expired")
        expires_at = min(lease_expiry, current + ttl_seconds)
        grant_id = uuid.uuid4().hex
        store.connection.execute(
            """INSERT INTO initiative_video_admission_grants
            (grant_id,grant_key,attempt_id,worker_id,lease_epoch,lease_expires_at,recipe_sha256,
             input_sha256,dag_sha256,batch_id,batch_fingerprint,handler_digest,resource_digest,
             cost_digest,approval_task_id,approval_event_id,approved_by,scope,role,
             required_capabilities_json,status,created_at,expires_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'active',?,?)""",
            (grant_id, grant_key, attempt_id, worker_id, lease_epoch, lease_expiry,
             attempt["recipe_sha256"], input_sha256, dag_sha256, batch_id, batch_fingerprint,
             handler_digest, resource_digest, cost_digest, approval_task_id, approval_event_id,
             approved_by.strip(), scope, role,
             json.dumps(capabilities, separators=(",", ":")), current, expires_at),
        )
        store.connection.execute(
            "INSERT INTO initiative_video_admission_grant_events(grant_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)",
            (grant_id, "created", approved_by.strip(), json.dumps({"scope": scope, "role": role, "lease_epoch": lease_epoch}, sort_keys=True), current),
        )
        store.connection.commit()
        return store._decode_video_admission_grant(store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise


def consume_video_admission_grant(
    store: Any,
    grant_id: str,
    *,
    attempt_id: str,
    worker_id: str,
    lease_epoch: int,
    recipe_sha256: str,
    input_sha256: str,
    dag_sha256: str,
    batch_id: str,
    batch_fingerprint: str,
    handler_digest: str,
    resource_digest: str,
    cost_digest: str,
    approval_task_id: str,
    approval_event_id: str,
    approved_by: str,
    scope: str,
    role: str,
    required_capabilities: list[str] | tuple[str, ...],
    now: float | None = None,
    time_fn: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Atomically consume a matching one-shot grant while revalidating the live lease and every binding."""
    store._validate_video_admission_grant_id(grant_id)
    store._validate_video_attempt_id(attempt_id)
    capabilities = store._validate_video_admission_grant_fields(
        worker_id=worker_id, lease_epoch=lease_epoch, input_sha256=input_sha256,
        dag_sha256=dag_sha256, batch_id=batch_id, batch_fingerprint=batch_fingerprint,
        handler_digest=handler_digest, resource_digest=resource_digest, cost_digest=cost_digest,
        approval_task_id=approval_task_id, approval_event_id=approval_event_id,
        approved_by=approved_by, scope=scope, role=role,
        required_capabilities=required_capabilities,
    )
    store._validate_video_stage_digest(recipe_sha256, "recipe_sha256")
    current = time_fn() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(float(current)):
        raise ValueError("now must be a finite timestamp")
    current = float(current)
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        grant = store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone()
        if grant is None:
            raise KeyError(grant_id)
        if grant["status"] != "active":
            raise ValueError("admission grant is not active or has already been consumed")
        if float(grant["expires_at"]) <= current:
            raise ValueError("admission grant has expired")
        attempt = store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if attempt is None:
            raise KeyError(attempt_id)
        lease_expiry = float(attempt["lease_expires_at"] or 0)
        if (attempt["status"] != "running" or attempt["worker_id"] != worker_id
                or int(attempt["attempt_count"] or 0) != lease_epoch
                or lease_expiry <= current or lease_expiry != float(grant["lease_expires_at"])):
            raise ValueError("admission grant requires the same current unexpired Attempt lease epoch")
        expected = {
            "attempt_id": attempt_id, "worker_id": worker_id, "lease_epoch": lease_epoch,
            "recipe_sha256": recipe_sha256, "input_sha256": input_sha256,
            "dag_sha256": dag_sha256, "batch_id": batch_id,
            "batch_fingerprint": batch_fingerprint, "handler_digest": handler_digest,
            "resource_digest": resource_digest, "cost_digest": cost_digest,
            "approval_task_id": approval_task_id, "approval_event_id": approval_event_id,
            "approved_by": approved_by.strip(), "scope": scope, "role": role,
            "required_capabilities_json": json.dumps(capabilities, separators=(",", ":")),
        }
        if attempt["recipe_sha256"] != recipe_sha256 or attempt["approval_task_id"] != approval_task_id:
            raise ValueError("admission grant recipe or approval task no longer matches the Attempt")
        if any(grant[key] != value for key, value in expected.items()):
            raise ValueError("admission grant binding does not match the requested execution")
        cursor = store.connection.execute(
            "UPDATE initiative_video_admission_grants SET status='consumed',consumed_at=? WHERE grant_id=? AND status='active' AND expires_at>?",
            (current, grant_id, current),
        )
        if cursor.rowcount != 1:
            raise ValueError("admission grant was consumed or revoked concurrently")
        store.connection.execute(
            "INSERT INTO initiative_video_admission_grant_events(grant_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)",
            (grant_id, "consumed", worker_id, json.dumps({"scope": scope, "role": role, "lease_epoch": lease_epoch}, sort_keys=True), current),
        )
        store.connection.commit()
        return store._decode_video_admission_grant(store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise


def revoke_video_admission_grant(
    store: Any,
    grant_id: str,
    *,
    actor: str,
    reason: str,
    now: float | None = None,
    time_fn: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Revoke an active admission grant."""
    store._validate_video_admission_grant_id(grant_id)
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
        raise ValueError("actor must be non-empty bounded text")
    if not isinstance(reason, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", reason):
        raise ValueError("reason must be a stable lowercase revocation code")
    current = time_fn() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(float(current)):
        raise ValueError("now must be a finite timestamp")
    current = float(current)
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        row = store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone()
        if row is None:
            raise KeyError(grant_id)
        if row["status"] == "consumed":
            raise ValueError("consumed admission grants cannot be revoked")
        if row["status"] in {"revoked", "expired"}:
            store.connection.commit()
            return store._decode_video_admission_grant(row)
        store.connection.execute(
            "UPDATE initiative_video_admission_grants SET status='revoked',revoked_at=?,revoke_reason=? WHERE grant_id=? AND status='active'",
            (current, reason, grant_id),
        )
        store.connection.execute(
            "INSERT INTO initiative_video_admission_grant_events(grant_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)",
            (grant_id, "revoked", actor.strip(), json.dumps({"reason": reason}, sort_keys=True), current),
        )
        store.connection.commit()
        return store._decode_video_admission_grant(store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise


def expire_video_admission_grant(
    store: Any,
    grant_id: str,
    *,
    now: float | None = None,
    time_fn: Callable[[], float] = time.time,
) -> dict[str, Any]:
    """Transition an active admission grant to expired once its TTL or lease expires."""
    store._validate_video_admission_grant_id(grant_id)
    current = time_fn() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(float(current)):
        raise ValueError("now must be a finite timestamp")
    current = float(current)
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        row = store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone()
        if row is None:
            raise KeyError(grant_id)
        if row["status"] == "active" and min(float(row["expires_at"]), float(row["lease_expires_at"])) <= current:
            store.connection.execute(
                "UPDATE initiative_video_admission_grants SET status='expired',expired_at=? WHERE grant_id=? AND status='active'",
                (current, grant_id),
            )
            store.connection.execute(
                "INSERT INTO initiative_video_admission_grant_events(grant_id,event_type,actor,details_json,created_at) VALUES(?,?,?,?,?)",
                (grant_id, "expired", "system", "{}", current),
            )
        store.connection.commit()
        return store._decode_video_admission_grant(store.connection.execute(
            "SELECT * FROM initiative_video_admission_grants WHERE grant_id=?", (grant_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise


def list_video_admission_grant_events(store: Any, grant_id: str) -> list[dict[str, Any]]:
    """Return ordered audit events for one video admission grant."""
    store._validate_video_admission_grant_id(grant_id)
    rows = store.connection.execute(
        "SELECT * FROM initiative_video_admission_grant_events WHERE grant_id=? ORDER BY sequence",
        (grant_id,),
    ).fetchall()
    return [{**dict(row), "details": json.loads(row["details_json"])} for row in rows]
