"""Lease-bound video stage checkpoint persistence helpers for InitiativeStore."""
from __future__ import annotations

import json
import re
import time
from typing import Any


def record_video_stage_checkpoint(
    store: Any,
    attempt_id: str,
    *,
    worker_id: str,
    lease_epoch: int,
    dag_sha256: str,
    batch_id: str,
    batch_fingerprint: str,
    step_id: str,
    stage_id: str,
    checkpoint_key: str,
    input_sha256: str,
    output_sha256: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append verified batch-step evidence under the exact current Attempt lease epoch."""
    store._validate_video_attempt_id(attempt_id)
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise ValueError("lease_epoch must be a positive integer")
    if not isinstance(batch_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", batch_id):
        raise ValueError("batch_id must be a 1-128 character safe identifier")
    if not isinstance(step_id, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.:-]{0,127}", step_id):
        raise ValueError("step_id must be a 1-128 character safe identifier")
    if not isinstance(stage_id, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", stage_id):
        raise ValueError("stage_id must be a stable lowercase stage identifier")
    from muse.video_studio import load_video_stage_specs

    if stage_id not in load_video_stage_specs():
        raise ValueError("unknown video stage_id")
    for value, field in (
        (dag_sha256, "dag_sha256"),
        (batch_fingerprint, "batch_fingerprint"),
        (input_sha256, "input_sha256"),
        (output_sha256, "output_sha256"),
    ):
        store._validate_video_stage_digest(value, field)
    if not isinstance(checkpoint_key, str) or not re.fullmatch(r"[A-Za-z0-9:_-]{1,256}", checkpoint_key):
        raise ValueError("checkpoint_key must be 1-256 safe identifier characters")
    if not checkpoint_key.startswith(f"video-studio:{attempt_id}:"):
        raise ValueError("checkpoint_key must be bound to its parent attempt_id")
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a JSON object")
    try:
        metadata_json = json.dumps(
            metadata, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("metadata must be finite JSON data") from exc
    if len(metadata_json.encode("utf-8")) > 4096:
        raise ValueError("metadata must not exceed 4 KiB")
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        attempt = store.connection.execute(
            "SELECT * FROM initiative_video_attempts WHERE attempt_id=?", (attempt_id,)
        ).fetchone()
        if attempt is None:
            raise KeyError(attempt_id)
        if not attempt["approval_task_id"]:
            raise ValueError("video stage checkpoint requires an approval task")
        if not attempt["recipe_sha256"]:
            raise ValueError("video stage checkpoint requires a recipe SHA-256 digest")
        if int(attempt["attempt_count"]) != lease_epoch:
            raise ValueError("checkpoint lease epoch does not match current Attempt attempt_count")
        if (
            attempt["status"] != "running"
            or attempt["worker_id"] != worker_id
            or attempt["lease_expires_at"] is None
            or float(attempt["lease_expires_at"]) <= time.time()
        ):
            raise ValueError("only the current owning worker with an unexpired lease can write checkpoints")
        values = {
            "attempt_id": attempt_id,
            "dag_sha256": dag_sha256,
            "batch_id": batch_id,
            "batch_fingerprint": batch_fingerprint,
            "step_id": step_id,
            "stage_id": stage_id,
            "lease_epoch": lease_epoch,
            "checkpoint_key": checkpoint_key,
            "input_sha256": input_sha256,
            "output_sha256": output_sha256,
            "recipe_sha256": attempt["recipe_sha256"],
            "approval_task_id": attempt["approval_task_id"],
            "worker_id": worker_id,
            "metadata_json": metadata_json,
        }
        existing = store.connection.execute(
            """SELECT * FROM initiative_video_stage_checkpoints
            WHERE attempt_id=? AND dag_sha256=? AND batch_id=? AND step_id=? AND lease_epoch=?""",
            (attempt_id, dag_sha256, batch_id, step_id, lease_epoch),
        ).fetchone()
        if existing is not None:
            comparable = {key: existing[key] for key in values}
            if comparable != values:
                raise ValueError("video stage checkpoint idempotency key conflicts")
            store.connection.commit()
            result = dict(existing)
        else:
            now = store._now()
            store.connection.execute(
                """INSERT INTO initiative_video_stage_checkpoints
                (attempt_id,dag_sha256,batch_id,batch_fingerprint,step_id,stage_id,lease_epoch,
                 checkpoint_key,input_sha256,output_sha256,recipe_sha256,approval_task_id,
                 worker_id,metadata_json,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    attempt_id,
                    dag_sha256,
                    batch_id,
                    batch_fingerprint,
                    step_id,
                    stage_id,
                    lease_epoch,
                    checkpoint_key,
                    input_sha256,
                    output_sha256,
                    attempt["recipe_sha256"],
                    attempt["approval_task_id"],
                    worker_id,
                    metadata_json,
                    now,
                ),
            )
            store.connection.commit()
            result = dict(
                store.connection.execute(
                    """SELECT * FROM initiative_video_stage_checkpoints
                    WHERE attempt_id=? AND dag_sha256=? AND batch_id=? AND step_id=? AND lease_epoch=?""",
                    (attempt_id, dag_sha256, batch_id, step_id, lease_epoch),
                ).fetchone()
            )
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result
    except Exception:
        store.connection.rollback()
        raise


def list_video_stage_checkpoints(
    store: Any,
    attempt_id: str,
    *,
    worker_id: str,
    lease_epoch: int,
    dag_sha256: str,
    batch_id: str | None = None,
    batch_fingerprint: str | None = None,
    step_id: str | None = None,
) -> list[dict[str, Any]]:
    """Read historical step evidence only while holding the current valid Attempt lease."""
    store._validate_video_attempt_id(attempt_id)
    store._validate_video_stage_digest(dag_sha256, "dag_sha256")
    if not isinstance(worker_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", worker_id):
        raise ValueError("worker_id must be 1-64 safe identifier characters")
    if isinstance(lease_epoch, bool) or not isinstance(lease_epoch, int) or lease_epoch < 1:
        raise ValueError("lease_epoch must be a positive integer")
    filters = (("batch_id", batch_id), ("batch_fingerprint", batch_fingerprint), ("step_id", step_id))
    for field, value in filters:
        if value is not None and (not isinstance(value, str) or not value or len(value) > 128):
            raise ValueError(f"{field} must be non-empty bounded text")
    if batch_fingerprint is not None:
        store._validate_video_stage_digest(batch_fingerprint, "batch_fingerprint")
    store.connection.execute("BEGIN IMMEDIATE")
    try:
        attempt = store.connection.execute(
            """SELECT status,worker_id,lease_expires_at,attempt_count,recipe_sha256,approval_task_id
               FROM initiative_video_attempts WHERE attempt_id=?""",
            (attempt_id,),
        ).fetchone()
        if attempt is None:
            raise KeyError(attempt_id)
        if (
            attempt["status"] != "running"
            or attempt["worker_id"] != worker_id
            or int(attempt["attempt_count"] or 0) != lease_epoch
            or attempt["lease_expires_at"] is None
            or float(attempt["lease_expires_at"]) <= time.time()
        ):
            raise ValueError("checkpoint read requires the current owning worker and an unexpired lease epoch")
        if not attempt["recipe_sha256"] or not attempt["approval_task_id"]:
            store.connection.commit()
            return []
        clauses = ["attempt_id=?", "dag_sha256=?", "recipe_sha256=?", "approval_task_id=?"]
        values: list[Any] = [attempt_id, dag_sha256, attempt["recipe_sha256"], attempt["approval_task_id"]]
        for field, value in filters:
            if value is not None:
                clauses.append(f"{field}=?")
                values.append(value)
        rows = store.connection.execute(
            "SELECT * FROM initiative_video_stage_checkpoints WHERE "
            + " AND ".join(clauses)
            + " ORDER BY sequence",
            values,
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json"))
            items.append(item)
        store.connection.commit()
        return items
    except Exception:
        store.connection.rollback()
        raise
