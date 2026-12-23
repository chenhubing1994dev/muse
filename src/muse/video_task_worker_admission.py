"""Lease heartbeats, Commander approval verification & one-shot grant consumption for video_task_worker."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.turso_sql import connect_sql

from muse.initiative_engine import InitiativeStore
from muse.task_queue import TaskQueue
from muse.video_commander_admission import VideoAdmissionBlocked, VideoAdmissionRequest


class _VideoAttemptLeaseHeartbeat:
    """Renew one exact Attempt lease from a separate SQLite connection."""

    def __init__(
        self,
        database: Path,
        attempt_id: str,
        worker_id: str,
        lease_epoch: int,
        *,
        lease_seconds: int,
        interval_seconds: float,
    ) -> None:
        if (
            isinstance(interval_seconds, bool)
            or not isinstance(interval_seconds, (int, float))
            or not 0.001 <= interval_seconds < lease_seconds
        ):
            raise ValueError("lease renewal interval must be positive and shorter than the lease")
        self.database = database
        self.attempt_id = attempt_id
        self.worker_id = worker_id
        self.lease_epoch = lease_epoch
        self.lease_seconds = lease_seconds
        self.interval_seconds = float(interval_seconds)
        self._stop_event = threading.Event()
        self._lease_lost = threading.Event()
        self._error_type: str | None = None
        self._thread: threading.Thread | None = None

    @property
    def lease_lost(self) -> bool:
        return self._lease_lost.is_set()

    @property
    def error_type(self) -> str | None:
        return self._error_type

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("lease heartbeat has already been started")
        self._thread = threading.Thread(
            target=self._run, name=f"video-lease-{self.attempt_id[:8]}", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        from muse import video_task_worker as _vtw

        while not self._stop_event.wait(self.interval_seconds):
            try:
                if self.database.is_symlink():
                    raise ValueError("video Attempt database must not be a symlink")
                with _vtw.InitiativeStore(self.database) as store:
                    store.renew_video_attempt_lease(
                        self.attempt_id,
                        worker_id=self.worker_id,
                        lease_epoch=self.lease_epoch,
                        lease_seconds=self.lease_seconds,
                    )
            except Exception as exc:
                self._error_type = type(exc).__name__
                self._lease_lost.set()
                return

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.ident is not None and thread is not threading.current_thread():
            thread.join(timeout=max(5.0, self.interval_seconds * 2))
            if thread.is_alive():
                self._error_type = self._error_type or "HeartbeatStopTimeout"
                self._lease_lost.set()


class _TaskTicketLeaseHeartbeat:
    """Renew a Runtime-owned TaskQueue lease while the video worker is busy."""

    def __init__(
        self,
        database: Path,
        task_id: str,
        worker_id: str,
        *,
        lease_seconds: int = 60,
        interval_seconds: float = 15.0,
    ):
        if not 0.1 <= interval_seconds < lease_seconds:
            raise ValueError("TaskQueue heartbeat interval must be shorter than its lease")
        self.database, self.task_id, self.worker_id = database, task_id, worker_id
        self.lease_seconds, self.interval_seconds = lease_seconds, interval_seconds
        self._stop = threading.Event()
        self._lost = threading.Event()
        self.error_type: str | None = None
        self._thread: threading.Thread | None = None

    @property
    def lease_lost(self) -> bool:
        return self._lost.is_set()

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("TaskQueue heartbeat already started")
        self._thread = threading.Thread(
            target=self._run, name=f"ticket-lease-{self.task_id[:8]}", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        from muse import video_task_worker as _vtw

        while not self._stop.wait(self.interval_seconds):
            try:
                if self.database.is_symlink():
                    raise ValueError("TaskQueue database must not be a symlink")
                with _vtw.TaskQueue(self.database) as queue:
                    renewed = queue.heartbeat(
                        self.task_id, worker_id=self.worker_id, lease_seconds=self.lease_seconds
                    )
                if renewed is None:
                    raise RuntimeError("TaskQueue execution lease was lost or expired")
            except Exception as exc:
                self.error_type = type(exc).__name__
                self._lost.set()
                return

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread.ident is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=max(5.0, self.interval_seconds * 2))
            if self._thread.is_alive():
                self.error_type = self.error_type or "HeartbeatStopTimeout"
                self._lost.set()


def build_commander_approval_evidence(
    store: Any,
    queue: Any,
    attempt: Mapping[str, Any],
    workspace: str | Path | None = None,
    *,
    load_brief_ref_fn: Callable[[str | Path, Mapping[str, Any]], dict[str, Any]] | None = None,
    task_queue_cls: type[Any] = TaskQueue,
) -> dict[str, str] | None:
    """Return the exact live human-decision evidence bound to this video attempt."""
    task_id = attempt.get("approval_task_id")
    initiative_id = attempt.get("initiative_id")
    attempt_id = attempt.get("attempt_id")
    if (
        not isinstance(task_id, str)
        or not task_id
        or not isinstance(initiative_id, str)
        or not isinstance(attempt_id, str)
        or not attempt_id
    ):
        return None
    initiative = store.get_by_id(initiative_id)
    if initiative is None or initiative.get("status") in {"rejected", "parked"}:
        return None
    try:
        concept = json.loads(initiative["concept"])
    except (TypeError, json.JSONDecodeError, KeyError):
        return None
    creator_brief = concept.get("creator_brief") if isinstance(concept, dict) else None
    brief = creator_brief.get("video") if isinstance(creator_brief, dict) else None
    if not isinstance(brief, dict):
        return None
    if "brief_path" in brief or "brief_sha256" in brief:
        if workspace is None:
            return None
        if load_brief_ref_fn is None:
            from muse.video_task_worker import _load_video_brief_reference

            load_brief_ref_fn = _load_video_brief_reference
        try:
            brief = load_brief_ref_fn(workspace, brief)
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            return None

    digest = hashlib.sha256(json.dumps(brief, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    ticket = queue.get(task_id)
    if ticket is None or ticket.get("status") != "queued":
        return None
    payload = ticket.get("payload", {})
    if not isinstance(payload, dict):
        return None
    approval = payload.get("_approval", {})
    approved_by = approval.get("approved_by") if isinstance(approval, dict) else None
    approval_kind = payload.get("kind")
    if approval_kind not in {"business_opportunity_video_approval", "creator_initiative_video_approval"}:
        return None
    if approval_kind == "creator_initiative_video_approval":
        topic_key = payload.get("topic_key")
        if not isinstance(topic_key, str) or not topic_key.strip():
            return None
        expected_attempt_id = "research-" + hashlib.sha256(
            f"{topic_key}:{initiative_id}:{attempt.get('recipe_sha256') or ''}:{digest}".encode("utf-8")
        ).hexdigest()[:32]
        if attempt_id != expected_attempt_id:
            return None
    if (
        payload.get("initiative_id") != initiative_id
        or payload.get("attempt_id") != attempt_id
        or payload.get("approval_scope") != "one_video_attempt_only"
        or payload.get("_approved") is not True
        or payload.get("video_brief_sha256") != digest
        or not isinstance(payload.get("video_brief"), dict)
        or hashlib.sha256(
            json.dumps(payload["video_brief"], sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        != digest
        or not isinstance(approved_by, str)
        or not approved_by.strip()
    ):
        return None
    decisions = [
        event for event in queue.events(task_id, limit=500) if event.get("event_type") == "human.decision"
    ]
    if not decisions:
        return None
    latest_decision = decisions[-1]
    latest_payload = latest_decision.get("payload")
    event_id = latest_decision.get("event_id")
    if (
        latest_decision.get("actor") != approved_by
        or not isinstance(latest_payload, dict)
        or latest_payload.get("decision") != "approved"
        or not task_queue_cls.approval_timestamp_matches_event(
            approval.get("approved_at"), latest_decision.get("created_at")
        )
        or not isinstance(event_id, str)
        or not event_id
    ):
        return None
    return {
        "approval_task_id": task_id,
        "approval_event_id": event_id,
        "approved_by": approved_by,
        "video_brief_sha256": digest,
    }


def consume_commander_admission_grant(
    worker: Any,
    store: Any,
    attempt: Mapping[str, Any],
    video_brief: Any,
    *,
    step_id: str,
    input_sha256: str,
    approval_evidence: Mapping[str, str],
    actual_handler: Callable[..., Any],
    lease_lost: Callable[[], bool],
    commander_plan: Any,
    commander_batches: tuple[Any, ...],
    admission_batch: Any,
    scene_context: Mapping[str, Any],
    lease_context: Any | None = None,
    commander_plan_id: str = "",
    commander_plan_source: str = "",
    workflow_ticket_id: str = "",
    task_queue_cls: type[Any] = TaskQueue,
) -> dict[str, str]:
    """Issue and atomically consume one least-privilege grant for one exact Wan dispatch."""
    if worker.admission_provider is None or worker.admission_request_factory is None:
        raise VideoAdmissionBlocked("Commander admission provider/request factory is not injected")
    if not isinstance(input_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", input_sha256):
        raise VideoAdmissionBlocked("Wan dispatch input fingerprint is unavailable")
    if lease_context is None:
        raise VideoAdmissionBlocked("Wan dispatch did not provide its active GPU lease context")
    assert_valid = getattr(lease_context, "assert_valid", None)
    if not callable(assert_valid):
        raise VideoAdmissionBlocked("Wan admission requires a live GpuLeaseSession")
    try:
        assert_valid()
    except Exception as exc:
        raise VideoAdmissionBlocked("GPU lease is not valid before Commander grant creation") from exc
    try:
        request = worker.admission_request_factory(
            attempt=attempt,
            video_brief=video_brief,
            step_id=step_id,
            input_sha256=input_sha256,
            approval_evidence=dict(approval_evidence),
            actual_handler=actual_handler,
            workspace_root=worker.workspace,
            commander_plan=commander_plan,
            commander_batches=commander_batches,
            admission_batch=admission_batch,
            scene_context=dict(scene_context),
            lease_context=lease_context,
            commander_plan_id=commander_plan_id,
            commander_plan_source=commander_plan_source,
            workflow_ticket_id=workflow_ticket_id,
        )
    except VideoAdmissionBlocked:
        raise
    except Exception as exc:
        raise VideoAdmissionBlocked(
            f"Commander admission request factory failed closed ({type(exc).__name__})"
        ) from exc
    if not isinstance(request, VideoAdmissionRequest):
        raise VideoAdmissionBlocked("Commander admission factory did not return VideoAdmissionRequest")
    resource_context = request.resource_context
    lease_binding = resource_context.get("gpu_lease") if isinstance(resource_context, Mapping) else None
    expected_lease = {
        "status": "active",
        "lease_id": getattr(lease_context, "lease_id", None),
        "owner_id": getattr(lease_context, "owner_id", None),
        "coordination": dict(getattr(lease_context, "coordination", {}) or {}),
    }
    if not isinstance(lease_binding, Mapping) or dict(lease_binding) != expected_lease:
        raise VideoAdmissionBlocked("admission request GPU lease binding does not match the live Wan lease")
    try:
        supplied_batches = tuple(request.all_batches)
    except (TypeError, AttributeError):
        raise VideoAdmissionBlocked("Commander admission factory omitted the original batch sequence")
    if (
        request.plan is not commander_plan
        or request.batch is not admission_batch
        or len(supplied_batches) != len(commander_batches)
        or any(actual is not expected for actual, expected in zip(supplied_batches, commander_batches))
    ):
        raise VideoAdmissionBlocked("Commander admission factory substituted the Worker-supplied DAG or batch identity")

    expected_approval = {
        "approval_task_id": approval_evidence.get("approval_task_id"),
        "approval_event_id": approval_evidence.get("approval_event_id"),
        "approved_by": approval_evidence.get("approved_by"),
    }
    expected_attempt = {
        "attempt_id": attempt.get("attempt_id"),
        "worker_id": attempt.get("worker_id"),
        "lease_epoch": int(attempt.get("attempt_count") or 0),
        "recipe_sha256": attempt.get("recipe_sha256"),
        "input_sha256": input_sha256,
        **expected_approval,
    }
    for field, expected in expected_attempt.items():
        if getattr(request, field, None) != expected:
            raise VideoAdmissionBlocked(f"admission request {field} does not match the live Worker context")
    if request.scope != "video_studio" or request.step_ids != (step_id,):
        raise VideoAdmissionBlocked("one-shot grant must be scoped to one video_studio step")
    request_approval = request.approval_evidence
    if (
        request_approval.get("approval_task_id") != expected_approval["approval_task_id"]
        or request_approval.get("approval_event_id") != expected_approval["approval_event_id"]
        or request_approval.get("approved_by") != expected_approval["approved_by"]
    ):
        raise VideoAdmissionBlocked("request approval evidence does not match the latest TaskQueue decision")
    if request.actual_handler is not actual_handler or Path(request.workspace_root).resolve() != worker.workspace:
        raise VideoAdmissionBlocked("request handler or workspace does not match the actual local executor")
    if not isinstance(request.expected_input_sha256, Mapping) or request.expected_input_sha256.get(step_id) != input_sha256:
        raise VideoAdmissionBlocked("request DAG does not bind this step to the exact generation input")
    if not re.fullmatch(r"[0-9a-f]{64}", str(request.recipe_sha256 or "")):
        raise VideoAdmissionBlocked("current Attempt has no valid recipe fingerprint")
    if not re.fullmatch(r"[0-9a-f]{64}", str(request.dag_sha256 or "")) or not re.fullmatch(
        r"[0-9a-f]{64}", str(request.batch_fingerprint or "")
    ):
        raise VideoAdmissionBlocked("request DAG/batch fingerprint is invalid")
    if not isinstance(request.required_capabilities, tuple) or (
        "comfyui_generation" not in request.required_capabilities
        or len(request.required_capabilities) != len(set(request.required_capabilities))
    ):
        raise VideoAdmissionBlocked("one-shot Wan grant must name unique comfyui_generation capability")
    plan_steps = tuple(
        step for step in getattr(request.plan, "steps", ()) if getattr(step, "step_id", None) == step_id
    )
    if (
        len(plan_steps) != 1
        or getattr(plan_steps[0], "role", None) != request.role
        or tuple(getattr(plan_steps[0], "required_capabilities", ())) != request.required_capabilities
    ):
        raise VideoAdmissionBlocked("request DAG must contain exactly one matching Commander step for this Wan dispatch")
    batch = request.batch
    if (
        getattr(batch, "batch_id", None) != request.batch_id
        or getattr(batch, "batch_fingerprint", None) != request.batch_fingerprint
        or getattr(batch, "dag_sha256", None) != request.dag_sha256
        or tuple(getattr(batch, "step_ids", ())) != (step_id,)
        or tuple(getattr(batch, "required_completed_steps", ()))
    ):
        raise VideoAdmissionBlocked("request batch is not a dependency-free one-step dispatch batch")

    try:
        grant = worker.admission_provider.issue_video_admission_grant(store, request)
    except VideoAdmissionBlocked:
        raise
    except Exception as exc:
        raise VideoAdmissionBlocked(f"Commander admission provider denied dispatch ({type(exc).__name__})") from exc
    if not isinstance(grant, Mapping) or grant.get("status") != "active" or not isinstance(grant.get("grant_id"), str):
        raise VideoAdmissionBlocked("Commander provider did not persist an active one-shot grant")
    grant_id = grant["grant_id"]

    def revoke(reason: str) -> None:
        try:
            store.revoke_video_admission_grant(grant_id, actor=worker.worker_id, reason=reason)
        except (KeyError, ValueError, OSError):
            pass

    for field, expected in (
        ("attempt_id", request.attempt_id),
        ("worker_id", request.worker_id),
        ("lease_epoch", request.lease_epoch),
        ("input_sha256", request.input_sha256),
        ("dag_sha256", request.dag_sha256),
        ("batch_id", request.batch_id),
        ("batch_fingerprint", request.batch_fingerprint),
        ("approval_task_id", request.approval_task_id),
        ("approval_event_id", request.approval_event_id),
        ("approved_by", request.approved_by),
        ("scope", request.scope),
        ("role", request.role),
    ):
        if grant.get(field) != expected:
            revoke("worker_rejected_grant_binding")
            raise VideoAdmissionBlocked(f"persisted grant {field} differs from the requested dispatch")
    digests = {key: grant.get(key) for key in ("handler_digest", "resource_digest", "cost_digest")}
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in digests.values()):
        revoke("worker_rejected_grant_digest")
        raise VideoAdmissionBlocked("persisted grant lacks valid handler/resource/cost digests")
    if grant.get("required_capabilities") != list(request.required_capabilities):
        revoke("worker_rejected_grant_capabilities")
        raise VideoAdmissionBlocked("persisted grant capabilities differ from the one-step request")

    with task_queue_cls(worker.task_database) as live_approvals:
        latest_approval = worker._commander_approval_evidence(store, live_approvals, attempt, worker.workspace)
    if (
        lease_lost()
        or latest_approval is None
        or latest_approval.get("approval_task_id") != request.approval_task_id
        or latest_approval.get("approval_event_id") != request.approval_event_id
        or latest_approval.get("approved_by") != request.approved_by
    ):
        revoke("approval_changed_before_consume" if not lease_lost() else "lease_lost_before_consume")
        raise VideoAdmissionBlocked("lease or human approval changed after grant issuance; grant revoked before dispatch")

    try:
        consumed = store.consume_video_admission_grant(
            grant_id,
            attempt_id=request.attempt_id,
            worker_id=request.worker_id,
            lease_epoch=request.lease_epoch,
            recipe_sha256=request.recipe_sha256,
            input_sha256=request.input_sha256,
            dag_sha256=request.dag_sha256,
            batch_id=request.batch_id,
            batch_fingerprint=request.batch_fingerprint,
            handler_digest=digests["handler_digest"],
            resource_digest=digests["resource_digest"],
            cost_digest=digests["cost_digest"],
            approval_task_id=request.approval_task_id,
            approval_event_id=request.approval_event_id,
            approved_by=request.approved_by,
            scope=request.scope,
            role=request.role,
            required_capabilities=request.required_capabilities,
        )
    except Exception as exc:
        revoke("grant_consume_failed")
        raise VideoAdmissionBlocked(f"InitiativeStore refused one-shot grant consumption ({type(exc).__name__})") from exc
    if not isinstance(consumed, Mapping) or consumed.get("status") != "consumed":
        raise VideoAdmissionBlocked("InitiativeStore did not confirm one-shot grant consumption")
    return {"grant_id": grant_id, "step_id": step_id, "status": "consumed"}


def finalize_approved_ticket_impl(
    worker: Any,
    *,
    execution_task_id: str,
    worker_id: str,
    attempt_commit: dict[str, Any],
    completion_evidence: dict[str, Any],
    completion: dict[str, Any],
    cleanup_staging_fn: Any,
    trigger_publish_bundle_fn: Any,
) -> dict[str, Any]:
    """Commit the video Attempt only after Runtime verified and consumed the Reviewer nonce."""
    if worker_id != worker.worker_id or not isinstance(attempt_commit, dict) or set(attempt_commit) != {
        "attempt_id", "lease_epoch", "initiative_id", "version_id",
        "mp4_sha256", "package_sha256", "manifest_sha256",
    }:
        raise VideoAdmissionBlocked("Runtime finalization requires the exact Worker lease and commit receipt")
    if (not isinstance(completion_evidence, dict)
            or completion_evidence.get("execution_task_id") != execution_task_id
            or completion_evidence.get("worker_id") != worker_id
            or completion_evidence.get("attempt_id") != attempt_commit.get("attempt_id")
            or completion_evidence.get("initiative_id") != attempt_commit.get("initiative_id")
            or completion_evidence.get("manifest_sha256") != attempt_commit.get("manifest_sha256")
            or not isinstance(completion, dict)
            or completion.get("attempt_id") != attempt_commit.get("attempt_id")
            or completion.get("review_event_id") != completion_evidence.get("review_event_id")
            or completion.get("reviewer_id") != completion_evidence.get("reviewer_id")
            or completion.get("reviewer_attestation_sha256") is None):
        raise VideoAdmissionBlocked("Runtime-verified completion receipt does not match the pending Attempt")
    attestation = completion_evidence.get("reviewer_attestation")
    if not isinstance(attestation, dict) or not isinstance(attestation.get("nonce"), str):
        raise VideoAdmissionBlocked("Runtime finalization is missing the signed Reviewer nonce")
    attestation_sha256 = hashlib.sha256(json.dumps(
        attestation, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()
    if attestation_sha256 != completion.get("reviewer_attestation_sha256"):
        raise VideoAdmissionBlocked("Runtime finalization Reviewer attestation digest mismatch")
    nonce_sha256 = hashlib.sha256(attestation["nonce"].encode("utf-8")).hexdigest()
    connection = connect_sql(worker.task_database, timeout=10, wal=True)
    try:
        row = connection.execute(
            "SELECT task_id, attestation_sha256 FROM muse_video_reviewer_attestation_nonces WHERE nonce_sha256=?",
            (nonce_sha256,),
        ).fetchone()
    except sqlite3.Error as exc:
        raise VideoAdmissionBlocked("Runtime has not consumed the Reviewer nonce") from exc
    finally:
        connection.close()
    if row is None or row[0] != execution_task_id or row[1] != attestation_sha256:
        raise VideoAdmissionBlocked("Reviewer nonce was not consumed for this exact execution Ticket")

    with TaskQueue(worker.task_database) as queue:
        ticket = queue.get(execution_task_id)
        if not isinstance(ticket, dict) or ticket.get("status") != "running" or ticket.get("lease_owner") != worker_id:
            raise VideoAdmissionBlocked("execution Ticket lease changed before final Attempt commit")
        try:
            ticket_expiry = datetime.fromisoformat(str(ticket.get("lease_expires_at", "")).replace("Z", "+00:00"))
        except ValueError as exc:
            raise VideoAdmissionBlocked("execution Ticket lease expiry is malformed at final commit") from exc
        if ticket_expiry.tzinfo is None or ticket_expiry <= datetime.now(timezone.utc):
            raise VideoAdmissionBlocked("execution Ticket lease expired before final Attempt commit")
        ticket_payload = ticket.get("payload")
        if (not isinstance(ticket_payload, dict)
                or ticket_payload.get("attempt_id") != attempt_commit["attempt_id"]
                or ticket_payload.get("initiative_id") != attempt_commit["initiative_id"]
                or ticket_payload.get("approval_task_id") != completion_evidence.get("approval_task_id")
                or ticket_payload.get("approval_event_id") != completion_evidence.get("approval_event_id")
                or ticket_payload.get("approved_by") != completion_evidence.get("approved_by")):
            raise VideoAdmissionBlocked("final Attempt commit does not match the persisted execution Ticket")
        approval_ticket = queue.get(ticket_payload["approval_task_id"])
        decisions = [e for e in queue.events(ticket_payload["approval_task_id"], limit=500)
                     if e.get("event_type") == "human.decision"]
        if (approval_ticket is None or approval_ticket.get("status") != "queued"
                or not decisions or decisions[-1].get("event_id") != ticket_payload.get("approval_event_id")
                or decisions[-1].get("actor") != ticket_payload.get("approved_by")
                or decisions[-1].get("payload", {}).get("decision") != "approved"):
            raise VideoAdmissionBlocked("human approval changed after Runtime signature verification")
        review_events = [e for e in queue.events(execution_task_id, limit=500)
                         if e.get("event_type") == "video_pipeline.review_approved"]
        if (len(review_events) != 1 or review_events[0].get("event_id") != completion_evidence.get("review_event_id")
                or review_events[0].get("payload", {}).get("reviewer_attestation") != attestation
                or review_events[0].get("payload", {}).get("review_record_sha256") != attestation.get("review_record_sha256")):
            raise VideoAdmissionBlocked("persisted Reviewer event changed before final Attempt commit")
        artifact_events = [e for e in queue.events(execution_task_id, limit=500)
                           if e.get("event_type") == "video_pipeline.artifacts_verified"]
        if (len(artifact_events) != 1
                or artifact_events[0].get("event_id") != completion.get("artifact_event_id")
                or artifact_events[0].get("payload", {}).get("execution_task_id") != execution_task_id
                or artifact_events[0].get("payload", {}).get("attempt_id") != attempt_commit["attempt_id"]
                or artifact_events[0].get("payload", {}).get("initiative_id") != attempt_commit["initiative_id"]
                or artifact_events[0].get("payload", {}).get("version_id") != attempt_commit["version_id"]
                or artifact_events[0].get("payload", {}).get("manifest_sha256") != attempt_commit["manifest_sha256"]
                or artifact_events[0].get("payload", {}).get("mp4_sha256") != attempt_commit["mp4_sha256"]
                or artifact_events[0].get("payload", {}).get("package_sha256") != attempt_commit["package_sha256"]):
            raise VideoAdmissionBlocked("exact artifact evidence is unavailable or changed at final Attempt commit")
    with InitiativeStore(worker.database) as store:
        attempt = store.get_video_attempt(attempt_commit["attempt_id"])
        if (not isinstance(attempt, dict) or attempt.get("status") != "running"
                or attempt.get("worker_id") != worker_id
                or int(attempt.get("attempt_count") or 0) != attempt_commit["lease_epoch"]):
            raise VideoAdmissionBlocked("InitiativeStore Attempt lease changed before final commit")
        completed = store.complete_video_attempt(
            attempt_commit["attempt_id"], product_id=attempt_commit["initiative_id"],
            version_id=attempt_commit["version_id"], mp4_sha256=attempt_commit["mp4_sha256"],
            package_sha256=attempt_commit["package_sha256"], manifest_sha256=attempt_commit["manifest_sha256"],
            worker_id=worker_id, lease_epoch=attempt_commit["lease_epoch"],
        )
        if completed.get("status") != "succeeded":
            raise VideoAdmissionBlocked("InitiativeStore rejected the Runtime-verified Attempt commit")
        try:
            cleanup_staging_fn(worker.workspace, attempt_commit["attempt_id"], store)
        except Exception:
            logging.getLogger(__name__).warning(
                "Could not clean committed video Attempt staging %s",
                attempt_commit["attempt_id"], exc_info=True,
            )
    trigger_publish_bundle_fn(worker.workspace, initiative_id=attempt_commit["initiative_id"],
                              package_sha256=attempt_commit["package_sha256"],
                              initiative_db=worker.database)
    return {"status": "succeeded", "attempt_id": completed["attempt_id"],
            "product_id": completed["product_id"], "version_id": completed["version_id"]}
