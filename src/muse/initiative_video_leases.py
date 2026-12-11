"""Video attempt lease claim, renew, release, cancel, and retry operations extracted from muse.initiative_engine."""
from __future__ import annotations

import json
import math
import re
import time
from typing import Any


def claim_next_video_attempt_impl(self, worker_id, *, lease_seconds=3600, now=None, attempt_id=None):
    """Atomically claim one queued attempt; recover only expired worker leases."""
    from muse.initiative_engine import _bind_video_attempt_lease
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 15 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds must be between 15 and 3600")
    if attempt_id is not None:
        self._validate_video_attempt_id(attempt_id)
    current_override = None if now is None else float(now)
    if current_override is not None and (not math.isfinite(current_override) or current_override < 0):
        raise ValueError("now must be a finite non-negative timestamp")
    self.connection.execute("BEGIN IMMEDIATE")
    try:
        current = time.time() if current_override is None else current_override
        expired = self.connection.execute(
            "SELECT attempt_id FROM initiative_video_attempts WHERE status='running' AND lease_expires_at IS NOT NULL AND lease_expires_at<=?",
            (current,),
        ).fetchall()
        for item in expired:
            self.connection.execute(
                "UPDATE initiative_video_attempts SET status='queued',worker_id=NULL,lease_expires_at=NULL,started_at=NULL WHERE attempt_id=? AND status='running'",
                (item["attempt_id"],),
            )
            self.connection.execute(
                "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
                (item["attempt_id"], "queued", json.dumps({"reason": "expired_worker_lease_recovered"}), self._now()),
            )
        if attempt_id is None:
            row = self.connection.execute(
                "SELECT * FROM initiative_video_attempts WHERE status='queued' AND cancel_requested=0 ORDER BY created_at,attempt_id LIMIT 1"
            ).fetchone()
        else:
            row = self.connection.execute(
                "SELECT * FROM initiative_video_attempts WHERE attempt_id=? AND status='queued' AND cancel_requested=0 AND approval_task_id IS NOT NULL",
                (attempt_id,),
            ).fetchone()
        if row is None:
            self.connection.commit()
            return None
        cursor = self.connection.execute(
            "UPDATE initiative_video_attempts SET status='running',worker_id=?,lease_expires_at=?,attempt_count=attempt_count+1,started_at=? WHERE attempt_id=? AND status='queued'",
            (worker_id, current + lease_seconds, self._now(), row["attempt_id"]),
        )
        if cursor.rowcount != 1:
            self.connection.rollback()
            return None
        self.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (row["attempt_id"], "started", json.dumps({"worker_id": worker_id}), self._now()),
        )
        self.connection.commit()
    except Exception:
        self.connection.rollback()
        raise
    claimed = self.get_video_attempt(row["attempt_id"])
    _bind_video_attempt_lease(claimed)
    return claimed


def renew_video_attempt_lease_impl(
    self, attempt_id, *, worker_id, lease_epoch, lease_seconds=3600, now=None,
):
    """Extend only the current unexpired Attempt lease without changing its fencing epoch."""
    self._validate_video_attempt_id(attempt_id)
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise ValueError("lease_epoch must be a positive integer")
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 15 <= lease_seconds <= 3600:
        raise ValueError("lease_seconds must be between 15 and 3600")
    current_override = None if now is None else float(now)
    if current_override is not None and (not math.isfinite(current_override) or current_override < 0):
        raise ValueError("now must be a finite non-negative timestamp")
    self.connection.execute("BEGIN IMMEDIATE")
    try:
        current = time.time() if current_override is None else current_override
        row = self.connection.execute(
            "SELECT status,worker_id,attempt_count,lease_expires_at FROM initiative_video_attempts WHERE attempt_id=?",
            (attempt_id,),
        ).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if (row["status"] != "running" or row["worker_id"] != worker_id
                or int(row["attempt_count"] or 0) != lease_epoch
                or row["lease_expires_at"] is None
                or float(row["lease_expires_at"]) <= current):
            raise ValueError("only the current owning worker with an unexpired lease epoch can renew")
        renewed_expiry = max(float(row["lease_expires_at"]), current + lease_seconds)
        cursor = self.connection.execute(
            """UPDATE initiative_video_attempts SET lease_expires_at=?
               WHERE attempt_id=? AND status='running' AND worker_id=? AND attempt_count=?
               AND lease_expires_at>?""",
            (renewed_expiry, attempt_id, worker_id, lease_epoch, current),
        )
        if cursor.rowcount != 1:
            raise ValueError("video Attempt lease changed while renewal was being committed")
        self.connection.commit()
    except Exception:
        self.connection.rollback()
        raise
    return self.get_video_attempt(attempt_id)


def release_video_attempt_impl(
    self, attempt_id, *, worker_id, lease_epoch=None, reason="worker_yielded", now=None,
):
    """Release only the current owning worker's unexpired lease epoch."""
    from muse.initiative_engine import _resolve_video_attempt_lease
    worker_id, lease_epoch = _resolve_video_attempt_lease(attempt_id, worker_id, lease_epoch)
    self._validate_video_attempt_id(attempt_id)
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise ValueError("lease_epoch must be a positive integer")
    if not isinstance(reason, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", reason):
        raise ValueError("reason must be a stable lowercase release code")
    current_override = None if now is None else float(now)
    if current_override is not None and (not math.isfinite(current_override) or current_override < 0):
        raise ValueError("now must be a finite non-negative timestamp")
    self.connection.execute("BEGIN IMMEDIATE")
    try:
        current = time.time() if current_override is None else current_override
        row = self.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if (row["status"] != "running" or row["worker_id"] != worker_id
                or int(row["attempt_count"] or 0) != lease_epoch
                or row["lease_expires_at"] is None or float(row["lease_expires_at"]) <= current):
            raise ValueError("only the current owning worker with an unexpired lease epoch can release")
        now_text = self._now()
        cursor = self.connection.execute(
            """UPDATE initiative_video_attempts SET status='queued',worker_id=NULL,
            lease_expires_at=NULL,started_at=NULL WHERE attempt_id=? AND status='running'
            AND worker_id=? AND attempt_count=? AND lease_expires_at>?""",
            (attempt_id, worker_id, lease_epoch, current),
        )
        if cursor.rowcount != 1:
            raise ValueError("video Attempt ownership changed before release")
        self.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (attempt_id, "queued", json.dumps({"reason": reason, "worker_id": worker_id, "lease_epoch": lease_epoch}), now_text),
        )
        self.connection.commit()
    except Exception:
        self.connection.rollback()
        raise
    return self.get_video_attempt(attempt_id)


def cancel_video_attempt_impl(self, attempt_id, *, reason="creator_cancelled"):
    self._validate_video_attempt_id(attempt_id)
    if not isinstance(reason, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", reason):
        raise ValueError("reason must be a stable lowercase cancellation code")
    self.connection.execute("BEGIN IMMEDIATE")
    try:
        row = self.connection.execute("SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if row["status"] == "cancelled":
            self.connection.commit()
            return dict(row)
        if row["status"] != "queued":
            raise ValueError("only queued video attempts can be cancelled safely")
        now = self._now()
        self.connection.execute(
            "UPDATE initiative_video_attempts SET status='cancelled',finished_at=? WHERE attempt_id=? AND status='queued'",
            (now, attempt_id),
        )
        self.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (attempt_id, "cancelled", json.dumps({"reason": reason}), now),
        )
        self.connection.commit()
    except Exception:
        self.connection.rollback()
        raise
    return self.get_video_attempt(attempt_id)


def retry_failed_video_attempt_impl(self, attempt_id, *, max_attempts=2):
    self._validate_video_attempt_id(attempt_id)
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts must be between 1 and 5")
    self.connection.execute("BEGIN IMMEDIATE")
    try:
        row = self.connection.execute("SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if row is None:
            raise KeyError(attempt_id)
        if row["status"] != "failed":
            raise ValueError("only failed video attempts can be retried")
        if int(row["attempt_count"] or 0) >= max_attempts:
            raise ValueError("video attempt retry budget exhausted")
        now = self._now()
        self.connection.execute(
            "UPDATE initiative_video_attempts SET status='queued',failure_code=NULL,error_type=NULL,finished_at=NULL,worker_id=NULL,lease_expires_at=NULL,cancel_requested=0 WHERE attempt_id=? AND status='failed'",
            (attempt_id,),
        )
        self.connection.execute(
            "INSERT INTO initiative_video_attempt_events(attempt_id,event_type,details_json,created_at) VALUES(?,?,?,?)",
            (attempt_id, "queued", json.dumps({"reason": "explicit_retry", "previous_attempt_count": int(row["attempt_count"] or 0)}), now),
        )
        self.connection.commit()
    except Exception:
        self.connection.rollback()
        raise
    return self.get_video_attempt(attempt_id)
