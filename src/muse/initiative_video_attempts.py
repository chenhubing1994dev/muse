"""Terminal completion and failure transitions for InitiativeStore video attempts."""
from __future__ import annotations

import json
import math
import re
import time
from typing import Any


def complete_video_attempt_impl(
    store: Any,
    attempt_id: Any,
    *,
    resolve_lease_fn: Any,
    initiative_id: Any = None,
    product_id: Any,
    version_id: Any,
    mp4_sha256: Any,
    package_sha256: Any,
    manifest_sha256: Any = None,
    worker_id: Any = None,
    lease_epoch: Any = None,
    now: Any = None,
) -> dict[str, Any]:
    """Complete only a queued Attempt or the exact current unexpired worker lease."""
    worker_id, lease_epoch = resolve_lease_fn(attempt_id, worker_id, lease_epoch)
    store._validate_video_attempt_id(attempt_id)
    for value, field in ((product_id, "product_id"), (version_id, "version_id")):
        if not isinstance(value, str) or not value or len(value) > 128:
            raise ValueError(f"{field} must be non-empty bounded text")
    for value, field in ((mp4_sha256, "mp4_sha256"), (package_sha256, "package_sha256")):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError(f"{field} must be a SHA-256 digest")
    if manifest_sha256 is not None and (
        not isinstance(manifest_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", manifest_sha256)
    ):
        raise ValueError("manifest_sha256 must be a SHA-256 digest")
    if worker_id is not None and (
        not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id)
    ):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if lease_epoch is not None and (
        isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1
    ):
        raise ValueError("lease_epoch must be a positive integer")
    current_override = None if now is None else float(now)
    if current_override is not None and (not math.isfinite(current_override) or current_override < 0):
        raise ValueError("now must be a finite non-negative timestamp")
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        current = time.time() if current_override is None else current_override
        row = store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if initiative_id is not None:
            if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
                raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
            if store.connection.execute("SELECT 1 FROM creator_initiatives WHERE id=?", (initiative_id,)).fetchone() is None:
                raise KeyError(initiative_id)
            if row["initiative_id"] not in {None, initiative_id}:
                raise ValueError("video attempt cannot be reassigned to another initiative")
        resolved_initiative_id = initiative_id or row["initiative_id"]
        expected = (resolved_initiative_id, product_id, version_id, mp4_sha256, package_sha256, manifest_sha256)
        actual = (
            row["initiative_id"], row["product_id"], row["version_id"],
            row["mp4_sha256"], row["package_sha256"], row["manifest_sha256"],
        )
        if row["status"] == "succeeded":
            if actual == expected:
                store.connection.commit()
                return dict(row)
            raise ValueError("video attempt already completed with different artifact data")
        if row["status"] not in {"queued", "running"}:
            raise ValueError("video attempt is already terminal")
        if row["status"] == "queued" and int(row["attempt_count"] or 0) > 0:
            raise ValueError("queued video Attempt with a prior worker lease must be reclaimed before terminal transition")
        now_text = store._now()
        if row["status"] == "running":
            if (worker_id is None or lease_epoch is None or row["worker_id"] != worker_id
                    or int(row["attempt_count"] or 0) != lease_epoch
                    or row["lease_expires_at"] is None or float(row["lease_expires_at"]) <= current):
                raise ValueError("video Attempt completion requires the current owning worker and an unexpired lease epoch")
            cursor = store.connection.execute(
                """UPDATE initiative_video_attempts SET status='succeeded',initiative_id=?,
                product_id=?,version_id=?,mp4_sha256=?,package_sha256=?,manifest_sha256=?,finished_at=?,
                worker_id=NULL,lease_expires_at=NULL
                WHERE attempt_id=? AND status='running' AND worker_id=? AND attempt_count=? AND lease_expires_at>?""",
                (*expected, now_text, attempt_id, worker_id, lease_epoch, current),
            )
        else:
            cursor = store.connection.execute(
                """UPDATE initiative_video_attempts SET status='succeeded',initiative_id=?,
                product_id=?,version_id=?,mp4_sha256=?,package_sha256=?,manifest_sha256=?,finished_at=?,
                worker_id=NULL,lease_expires_at=NULL WHERE attempt_id=? AND status='queued'""",
                (*expected, now_text, attempt_id),
            )
        if cursor.rowcount != 1:
            raise ValueError("video Attempt ownership changed before completion")
        store.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (attempt_id, "succeeded", json.dumps({
                "product_id": product_id, "version_id": version_id,
                "manifest_sha256": manifest_sha256,
                "recipe_sha256": row["recipe_sha256"],
            }, separators=(",", ":")), now_text),
        )
        store.connection.commit()
        return dict(store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise


def fail_video_attempt_impl(
    store: Any,
    attempt_id: Any,
    *,
    resolve_lease_fn: Any,
    error_type: str = "RuntimeError",
    failure_code: str = "video.product_job_failed",
    initiative_id: Any = None,
    worker_id: Any = None,
    lease_epoch: Any = None,
    now: Any = None,
) -> dict[str, Any]:
    """Fail only a queued Attempt or the exact current unexpired worker lease."""
    worker_id, lease_epoch = resolve_lease_fn(attempt_id, worker_id, lease_epoch)
    store._validate_video_attempt_id(attempt_id)
    if not isinstance(error_type, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", error_type):
        raise ValueError("error_type must be a bounded exception class name")
    if not isinstance(failure_code, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", failure_code):
        raise ValueError("failure_code must be a stable lowercase classification")
    if worker_id is not None and (
        not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id)
    ):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if lease_epoch is not None and (
        isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1
    ):
        raise ValueError("lease_epoch must be a positive integer")
    current_override = None if now is None else float(now)
    if current_override is not None and (not math.isfinite(current_override) or current_override < 0):
        raise ValueError("now must be a finite non-negative timestamp")
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        current = time.time() if current_override is None else current_override
        row = store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if initiative_id is not None:
            if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
                raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
            if store.connection.execute("SELECT 1 FROM creator_initiatives WHERE id=?", (initiative_id,)).fetchone() is None:
                raise KeyError(initiative_id)
            if row["initiative_id"] not in {None, initiative_id}:
                raise ValueError("video attempt cannot be reassigned to another initiative")
        resolved_initiative_id = initiative_id or row["initiative_id"]
        if row["status"] == "failed":
            if row["failure_code"] == failure_code and row["error_type"] == error_type and row["initiative_id"] == resolved_initiative_id:
                store.connection.commit()
                return dict(row)
            raise ValueError("video attempt already failed with different failure data")
        if row["status"] not in {"queued", "running"}:
            raise ValueError("video attempt is already terminal")
        if row["status"] == "queued" and int(row["attempt_count"] or 0) > 0:
            raise ValueError("queued video Attempt with a prior worker lease must be reclaimed before terminal transition")
        now_text = store._now()
        if row["status"] == "running":
            if (worker_id is None or lease_epoch is None or row["worker_id"] != worker_id
                    or int(row["attempt_count"] or 0) != lease_epoch
                    or row["lease_expires_at"] is None or float(row["lease_expires_at"]) <= current):
                raise ValueError("video Attempt failure requires the current owning worker and an unexpired lease epoch")
            cursor = store.connection.execute(
                """UPDATE initiative_video_attempts SET status='failed',failure_code=?,
                error_type=?,finished_at=?,worker_id=NULL,lease_expires_at=NULL
                WHERE attempt_id=? AND status='running' AND worker_id=? AND attempt_count=? AND lease_expires_at>?""",
                (failure_code, error_type, now_text, attempt_id, worker_id, lease_epoch, current),
            )
        else:
            cursor = store.connection.execute(
                """UPDATE initiative_video_attempts SET status='failed',failure_code=?,
                error_type=?,finished_at=?,worker_id=NULL,lease_expires_at=NULL
                WHERE attempt_id=? AND status='queued'""",
                (failure_code, error_type, now_text, attempt_id),
            )
        if cursor.rowcount != 1:
            raise ValueError("video Attempt ownership changed before failure was recorded")
        store.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (attempt_id, "failed", json.dumps({"failure_code": failure_code, "error_type": error_type}, separators=(",", ":")), now_text),
        )
        store.connection.commit()
        return dict(store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone())
    except Exception:
        store.connection.rollback()
        raise
