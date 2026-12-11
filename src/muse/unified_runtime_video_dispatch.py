"""Video pipeline dispatch implementation extracted from muse.unified_runtime."""
from __future__ import annotations

from typing import Any


def dispatch_video_pipeline_once_impl(
    self,
    *,
    task_id: str,
    approved: bool = False,
    worker_id: str = "muse-video-commander",
    video_worker: Any | None = None,
) -> dict[str, Any]:
    """Claim one approved video_pipeline execution Ticket, bind workflow.bound, then route to VideoTaskWorker.

    This is the sole Commander entry point for video execution. Generic dispatch is forbidden.
    The VideoTaskWorker is responsible for all GPU admission and generation; this method only
    claims the ticket, validates/restores the DAG snapshot, persists workflow.bound, and hands off.
    """
    from muse import unified_runtime as _ur
    RuntimeBlocked = _ur.RuntimeBlocked
    TaskQueue = _ur.TaskQueue
    WorkflowContract = _ur.WorkflowContract
    WorkflowController = _ur.WorkflowController
    WorkflowProfile = _ur.WorkflowProfile
    record_suppressed_error = _ur.record_suppressed_error
    if not approved:
        raise RuntimeBlocked("video pipeline dispatch requires explicit per-ticket approval")
    if not isinstance(task_id, str) or not task_id.strip():
        raise RuntimeBlocked("video pipeline dispatch requires an explicit task_id")
    with TaskQueue(self.database) as queue:
        ticket = queue.get(task_id)
        if ticket is None or ticket.get("status") != "queued":
            raise RuntimeBlocked("video_pipeline execution Ticket must exist and remain queued")
        payload = ticket.get("payload") or {}
        if not isinstance(payload, dict) or payload.get("kind") != "video_pipeline":
            raise RuntimeBlocked("dedicated video dispatcher accepts only kind=video_pipeline Tickets")
        # Validate the full ticket (approval Ticket, DAG digest, approval event, etc.)
        context = self._validate_video_pipeline_execution_ticket(queue, ticket)
        if not callable(getattr(video_worker, "run_approved_ticket", None)):
            raise RuntimeBlocked(
                "video_pipeline requires a dedicated run_approved_ticket Worker; no ticket was claimed"
            )
        claimed = queue.claim_next(
            worker_id=worker_id, lease_seconds=3600, task_id=task_id,
        )
        if claimed is None:
            raise RuntimeBlocked("video_pipeline execution Ticket is no longer claimable")
    # Under the active lease, reconstruct the plan and persist workflow.bound.
    plan = context["commander_plan"]
    try:
        with TaskQueue(self.database) as queue:
            workflow = WorkflowController(queue, artifact_root=self.workspace)
            workflow_contract = WorkflowContract.from_plan(plan)
            workflow.bind_plan_to_ticket(
                plan, task_id, worker_id=worker_id,
                profile=WorkflowProfile.team(),
                contract=workflow_contract,
            )
            queue.record_event(
                task_id, "commander.video_pipeline_bound", actor="commander",
                payload={
                    "plan_id": plan.plan_id,
                    "plan_source": plan.source,
                    "step_ids": [step.step_id for step in plan.steps],
                    "approval_task_id": payload["approval_task_id"],
                    "approval_event_id": payload["approval_event_id"],
                    "attempt_id": payload["attempt_id"],
                    "initiative_id": payload["initiative_id"],
                },
            )
    except Exception as exc:
        # On binding failure, release the lease and fail the ticket.
        with TaskQueue(self.database) as queue:
            queue.record_event(
                task_id, "commander.video_pipeline_bind_failed", actor="commander",
                payload={"error_type": type(exc).__name__, "message": str(exc)[:500]},
            )
            queue.finish(
                task_id, status="failed",
                result={"error": type(exc).__name__, "message": str(exc)[:500]},
                worker_id=worker_id,
            )
        raise RuntimeBlocked(
            f"video_pipeline workflow binding failed ({type(exc).__name__}): {exc}"
        ) from exc

    # Route to the dedicated VideoTaskWorker.  The worker owns all GPU/generation
    # decisions; this dispatcher must not start generation directly.
    if callable(getattr(video_worker, "run_approved_ticket", None)):
        try:
            worker_result = video_worker.run_approved_ticket(
                execution_task_id=task_id,
                commander_plan=plan,
                dag_sha256=context["dag_sha256"],
                approval_task_id=context["approval_evidence"]["approval_task_id"],
                approval_event_id=context["approval_evidence"]["approval_event_id"],
                approved_by=context["approval_evidence"]["approved_by"],
                worker_id=worker_id,
            )
            if not isinstance(worker_result, dict):
                worker_result = {"status": "invalid_worker_result", "result_type": type(worker_result).__name__}
        except Exception as exc:
            with TaskQueue(self.database) as queue:
                queue.record_event(
                    task_id, "commander.video_pipeline_worker_failed", actor="commander",
                    payload={"error_type": type(exc).__name__, "message": str(exc)[:500]},
                )
                queue.finish(
                    task_id, status="failed",
                    result={"error": type(exc).__name__, "message": str(exc)[:500]},
                    worker_id=worker_id,
                )
            raise
        with TaskQueue(self.database) as queue:
            if worker_result.get("status") == "succeeded":
                try:
                    completion = self._validate_video_pipeline_completion(
                        queue, task_id=task_id, context=context, worker_id=worker_id,
                        worker_result=worker_result,
                    )
                except RuntimeBlocked as exc:
                    abort = getattr(video_worker, "abort_approved_ticket", None)
                    if callable(abort) and isinstance(worker_result.get("attempt_commit"), dict):
                        try:
                            abort(
                                attempt_commit=worker_result["attempt_commit"], worker_id=worker_id,
                                reason="completion_evidence_rejected",
                            )
                        except Exception as _muse_suppressed:
                            record_suppressed_error("unified_runtime.py:1813", _muse_suppressed)
                    rejected_result = {
                        **worker_result,
                        "status": "completion_evidence_rejected",
                        "error_code": "video_pipeline_completion_evidence_invalid",
                        "message": str(exc)[:500],
                        "failure_category": "review",
                        "retryable": True,
                        "recovery_guidance": "Retry only after the Worker supplies matching artifact verification and independent Reviewer approval evidence.",
                    }
                    queue.record_event(
                        task_id, "video_pipeline.completion_rejected", actor="commander",
                        payload={"error_code": rejected_result["error_code"], "message": rejected_result["message"]},
                    )
                    queue.finish(task_id, status="failed", result=rejected_result, worker_id=worker_id)
                    worker_result = rejected_result
                else:
                    finalizer = getattr(video_worker, "finalize_approved_ticket", None)
                    try:
                        if not callable(finalizer):
                            raise RuntimeBlocked(
                                "video_pipeline Worker must implement finalize_approved_ticket; Attempt completion is withheld"
                            )
                        finalized = finalizer(
                            execution_task_id=task_id, worker_id=worker_id,
                            attempt_commit=worker_result.get("attempt_commit"),
                            completion_evidence=worker_result.get("completion_evidence"),
                            completion=completion,
                        )
                        if not isinstance(finalized, dict) or finalized.get("status") != "succeeded":
                            raise RuntimeBlocked("Worker did not confirm the exact Runtime-verified Attempt commit")
                    except Exception as exc:
                        abort = getattr(video_worker, "abort_approved_ticket", None)
                        if callable(abort) and isinstance(worker_result.get("attempt_commit"), dict):
                            try:
                                abort(
                                    attempt_commit=worker_result["attempt_commit"], worker_id=worker_id,
                                    reason="runtime_finalization_failed",
                                )
                            except Exception as _muse_suppressed:
                                record_suppressed_error("unified_runtime.py:1853", _muse_suppressed)
                        failed_result = {
                            **worker_result, "status": "attempt_finalize_failed",
                            "error_code": "video_pipeline_attempt_finalize_failed",
                            "message": str(exc)[:500],
                            "failure_category": "review", "retryable": True,
                            "recovery_guidance": "Retry only after the exact Reviewer signature and Attempt lease can be revalidated.",
                        }
                        queue.record_event(
                            task_id, "video_pipeline.attempt_finalize_failed", actor="commander",
                            payload={"error_code": failed_result["error_code"], "message": failed_result["message"]},
                        )
                        queue.finish(task_id, status="failed", result=failed_result, worker_id=worker_id)
                        worker_result = failed_result
                    else:
                        queue.record_event(
                            task_id, "video_pipeline.completed", actor="commander",
                            payload={**completion, "attempt_finalized": True},
                        )
                        queue.finish(task_id, status="succeeded", result=worker_result, worker_id=worker_id)
            else:
                abort = getattr(video_worker, "abort_approved_ticket", None)
                if callable(abort) and isinstance(worker_result.get("attempt_commit"), dict):
                    try:
                        abort(
                            attempt_commit=worker_result["attempt_commit"], worker_id=worker_id,
                            reason="worker_result_not_succeeded",
                        )
                    except Exception as _muse_suppressed:
                        record_suppressed_error("unified_runtime.py:1882", _muse_suppressed)
                queue.finish(task_id, status="failed", result=worker_result, worker_id=worker_id)
        return {
            "status": worker_result.get("status", "unknown"),
            "task_id": task_id,
            "attempt_id": payload["attempt_id"],
            "initiative_id": payload["initiative_id"],
            "workflow_bound": True,
            "worker_result": worker_result,
        }
    # A bound plan is not execution; absence of a worker is a retryable failure.
    with TaskQueue(self.database) as queue:
        queue.record_event(
            task_id, "commander.video_pipeline_worker_unavailable", actor="commander",
            payload={"error_code": "video_worker_unavailable", "execution_started": False,
                     "workflow_bound": True},
        )
        queue.finish(
            task_id, status="failed",
            result={"error_code": "video_worker_unavailable", "failure_category": "worker", "retryable": True, "recovery_guidance": "Inject the dedicated VideoTaskWorker and retry this approved ticket."},
            worker_id=worker_id,
        )
    return {
        "status": "worker_unavailable",
        "task_id": task_id,
        "attempt_id": payload["attempt_id"],
        "initiative_id": payload["initiative_id"],
        "workflow_bound": True,
        "execution_started": False,
        "error_code": "video_worker_unavailable",
        "commander_plan_id": plan.plan_id,
        "commander_plan_source": plan.source,
    }
