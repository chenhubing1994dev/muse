"""Cryptographic Ed25519 independent review gate helpers for Muse TaskQueue."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def finish_pending_signed_review(
    queue: Any,
    task_id: str,
    *,
    worker_id: str,
    result: Any,
    binding: dict[str, str],
) -> dict[str, Any] | None:
    """Park a handler result for a signed Reviewer attestation: running -> waiting_approval.

    Lease-fenced: only the current, unexpired lease owner can park the result. The
    binding must name this ticket and the exact canonical SHA-256 of ``result``.
    Returns ``None`` when the lease was lost (the result is discarded).
    """
    from muse.reviewer_attestation import build_review_binding, canonical_json, sha256_hex

    if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
        raise ValueError("worker_id must be non-empty text of at most 120 characters")
    if not isinstance(binding, dict):
        raise ValueError("binding must be a review binding mapping")
    normalized = build_review_binding(**binding)
    if normalized["ticket_id"] != task_id:
        raise ValueError("review binding ticket_id must equal the task id")
    if sha256_hex(canonical_json(result)) != normalized["artifact_sha256"]:
        raise ValueError("review binding artifact_sha256 does not match the handler result")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        now = queue._now()
        row = queue._connection.execute(
            "SELECT payload_json FROM tasks WHERE id = ? AND status = 'running' AND lease_owner = ? "
            "AND lease_expires_at IS NOT NULL AND lease_expires_at > ?",
            (task_id, worker_id.strip(), now),
        ).fetchone()
        if row is None:
            queue._connection.rollback()
            return None
        payload = json.loads(row["payload_json"])
        payload["_result"] = result
        payload["_signed_review"] = {
            "status": "pending",
            "binding": normalized,
            "requested_at": now,
            "requested_by": worker_id.strip(),
        }
        cursor = queue._connection.execute(
            "UPDATE tasks SET status = 'waiting_approval', payload_json = ?, updated_at = ?, "
            "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
            "WHERE id = ? AND status = 'running' AND lease_owner = ?",
            (json.dumps(payload, ensure_ascii=False), now, task_id, worker_id.strip()),
        )
        if cursor.rowcount != 1:
            queue._connection.rollback()
            return None
        queue._record_event(task_id, "ticket.status_changed", worker_id.strip(), {"status": "waiting_approval"})
        queue._record_event(task_id, "report.submitted", worker_id.strip(), {"has_result": True})
        queue._record_event(task_id, "review.signature_requested", worker_id.strip(), {
            "artifact_sha256": normalized["artifact_sha256"],
            "test_evidence_sha256": normalized["test_evidence_sha256"],
            "proposer_id": normalized["proposer_id"],
        })
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    return queue.get(task_id)


def pending_signed_reviews(queue: Any, *, limit: int = 100) -> list[dict[str, Any]]:
    """Tickets parked for a signed Reviewer attestation, oldest first."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("limit must be an integer from 1 to 1000")
    rows = queue._connection.execute(
        "SELECT * FROM tasks WHERE status = 'waiting_approval' AND instr(payload_json, '\"_signed_review\"') > 0 "
        "ORDER BY updated_at, id"
    ).fetchall()
    pending = []
    for row in rows:
        task = queue._decode(row)
        review = task["payload"].get("_signed_review") if task else None
        if isinstance(review, dict) and review.get("status") == "pending":
            pending.append(task)
        if len(pending) >= limit:
            break
    return pending


def complete_signed_review(
    queue: Any,
    task_id: str,
    *,
    attestation: Any,
    verifier: Any,
    actor: str,
) -> dict[str, Any]:
    """Resolve a parked ticket with a verified Ed25519 Reviewer attestation.

    ``approve`` -> ``succeeded``; ``reject`` -> ``failed`` (``review.rejected``).
    Any verification failure raises ``ReviewAttestationError`` and leaves the ticket
    untouched in ``waiting_approval``. The one-time nonce is consumed only after every
    check passed; if the ticket update then fails the attestation is burned (fail-closed).
    """
    from muse.reviewer_attestation import ReviewAttestationVerifier

    if not isinstance(verifier, ReviewAttestationVerifier):
        raise PermissionError("signed review completion requires a ReviewAttestationVerifier")
    if Path(verifier.path).resolve() == queue.database.resolve():
        raise ValueError("Reviewer receipts must live in a database separate from the task queue")
    if not isinstance(actor, str) or not actor.strip() or len(actor) > 120:
        raise ValueError("actor must be non-empty text of at most 120 characters")
    queue._connection.execute("BEGIN IMMEDIATE")
    try:
        row = queue._connection.execute(
            "SELECT payload_json FROM tasks WHERE id = ? AND status = 'waiting_approval'", (task_id,)
        ).fetchone()
        if row is None:
            raise ValueError("task is not waiting for a signed review")
        payload = json.loads(row["payload_json"])
        review = payload.get("_signed_review")
        if (not isinstance(review, dict) or review.get("status") != "pending"
                or not isinstance(review.get("binding"), dict)):
            raise ValueError("task has no pending signed review")
        binding = dict(review["binding"])
        verifier.check(attestation, binding)
        facts = verifier.verify_and_consume(attestation, binding, require_approval=False)
        now = queue._now()
        approved = facts["verdict"] == "approve"
        review.update({
            "status": "attested" if approved else "rejected",
            "verdict": facts["verdict"], "key_id": facts["key_id"], "reviewer_id": facts["reviewer_id"],
            "key_purpose": facts["key_purpose"], "attestation_sha256": facts["attestation_sha256"],
            "verified_at": now, "submitted_by": actor.strip(),
        })
        payload["_signed_review"] = review
        new_status = "succeeded" if approved else "failed"
        cursor = queue._connection.execute(
            "UPDATE tasks SET status = ?, payload_json = ?, updated_at = ? "
            "WHERE id = ? AND status = 'waiting_approval'",
            (new_status, json.dumps(payload, ensure_ascii=False), now, task_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("task is no longer waiting for a signed review")
        queue._record_event(task_id, "review.attested" if approved else "review.rejected", facts["reviewer_id"][:120], {
            "key_id": facts["key_id"], "verdict": facts["verdict"],
            "key_purpose": facts["key_purpose"], "attestation_sha256": facts["attestation_sha256"],
        })
        queue._record_event(task_id, "ticket.status_changed", actor.strip(), {"status": new_status})
        if not approved:
            queue._record_event(task_id, "failure.classified", actor.strip(), {
                "error_code": "review.rejected", "failure_category": "review", "retryable": False,
                "recovery_guidance": "Address the signed Reviewer verdict and submit a new candidate for review.",
            })
        queue._connection.commit()
    except Exception:
        queue._connection.rollback()
        raise
    task = queue.get(task_id)
    assert task is not None
    return task
