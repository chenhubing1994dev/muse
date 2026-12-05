"""Commander bridge for approval-gated isolated video capability execution.

This is a handler on the existing MuseCommander/AdapterHub. It creates no queue,
scheduler, approval store, or product ledger.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable

from muse.video_capability_registry import VideoCapabilityRegistry

ADAPTER_NAME = "muse_video_isolated_process"
HANDLER_NAME = "muse_video_isolated_process"


def _json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _plan_digest(plan: dict[str, Any]) -> str:
    encoded = json.dumps(
        plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_video_isolated_commander_handler(
    registry: VideoCapabilityRegistry,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Build a Commander handler; all subprocess work remains behind AdapterHub grants."""
    if not isinstance(registry, VideoCapabilityRegistry):
        raise TypeError("a VideoCapabilityRegistry instance is required")

    def handle(context: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(context, dict):
            raise TypeError("Commander execution context must be a mapping")
        payload = context.get("payload")
        if not isinstance(payload, dict) or payload.get("adapter") != ADAPTER_NAME:
            raise PermissionError("isolated video handler requires its exact Commander adapter ticket")
        task_id = context.get("task_id")
        commander_root = context.get("commander_root")
        if not isinstance(task_id, str) or not task_id.strip():
            raise PermissionError("isolated video execution requires an exact Commander task id")
        if not isinstance(commander_root, str) or not commander_root.strip():
            raise PermissionError("isolated video execution requires the authoritative Commander task database")
        plan = payload.get("route_args")
        if not isinstance(plan, dict):
            raise ValueError("Commander ticket is missing its approved video execution plan")
        plan = _json_copy(plan)
        adapter_id = plan.get("adapter_id")
        adapter = registry.get(adapter_id)
        database = (Path(commander_root) / "tasks.sqlite3").resolve(strict=False)
        if Path(adapter.task_database).resolve(strict=False) != database:
            raise PermissionError("video adapter is not bound to this Commander TaskQueue database")

        credential = context.get("approval_credential")
        if not isinstance(credential, str) or not credential:
            raise PermissionError("isolated video execution requires a single-use human approval credential")
        grant = context.get("grant")
        hub = context.get("adapters")
        if not isinstance(grant, str) or not grant:
            raise PermissionError("isolated video execution requires a Commander-issued AdapterHub grant")
        if hub is None or not callable(getattr(hub, "register", None)) or not callable(getattr(hub, "dispatch", None)):
            raise PermissionError("isolated video execution requires the existing Commander AdapterHub")

        cancel_event = context.get("cancel_event")
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Commander cancellation was signalled before video dispatch")

        expected_digest = _plan_digest(plan)

        def execute_via_hub(request: dict[str, Any]) -> dict[str, Any]:
            if _json_copy(request) != plan:
                raise PermissionError("AdapterHub request differs from the approved video execution plan")
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Commander cancellation was signalled before subprocess launch")
            result = adapter.run(
                plan,
                approval={"task_id": task_id, "credential": credential},
                cancel_event=cancel_event,
            )
            if result.get("plan_sha256") != expected_digest:
                raise PermissionError("video executor returned a different plan digest")
            if result.get("status") not in {"completed", "degraded"}:
                raise RuntimeError(
                    f"isolated video subprocess did not complete: {result.get('status', 'unknown')}"
                )
            validation = adapter.validate(result)
            if not isinstance(validation, dict) or validation.get("valid") is not True:
                raise RuntimeError("isolated video artifact validation failed")
            if not result.get("artifacts"):
                raise RuntimeError("isolated video capability produced no allowlisted artifact")
            return result

        hub.register(ADAPTER_NAME, execute_via_hub)
        result = hub.dispatch(ADAPTER_NAME, plan, task_id=task_id, grant=grant)
        artifact_manifest = result["artifacts"]
        artifact_root = Path(result["artifact_directory"])
        files = [str(artifact_root / item["path"]) for item in artifact_manifest]
        artifact = json.dumps({
            "adapter": ADAPTER_NAME,
            "status": result["status"],
            "upstream_id": plan["upstream_id"],
            "plan_sha256": expected_digest,
            "artifacts": artifact_manifest,
            "degraded_from": result.get("degraded_from"),
        }, ensure_ascii=False, sort_keys=True)
        evidence = (
            f"PASS: Commander approval credential consumed; AdapterHub grant accepted; "
            f"isolated subprocess exit_code=0; artifact_count={len(files)}; "
            f"sha256 validation passed; status={result['status']}."
        )
        return {
            "adapter": ADAPTER_NAME,
            "status": "completed",
            "artifact": artifact,
            "evidence": evidence,
            "files": files,
            "output": f"video capability {result['status']}; artifacts={len(files)}",
        }

    return handle


def register_video_isolated_commander_handler(
    commander: Any,
    registry: VideoCapabilityRegistry,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Register the isolated video handler on an existing MuseCommander instance."""
    handler = build_video_isolated_commander_handler(registry)
    commander.register_handler(HANDLER_NAME, handler)
    return handler


def enqueue_video_isolated_task(
    commander: Any,
    registry: VideoCapabilityRegistry,
    request: dict[str, Any],
    *,
    request_id: str,
) -> dict[str, Any]:
    """Create one high-risk Commander ticket; never approve or dispatch it."""
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}", request_id):
        raise ValueError("request_id must be stable bounded text using letters, digits, . _ : or -")
    if not isinstance(request, dict):
        raise ValueError("video execution request must be a mapping")
    safe_request = _json_copy(request)
    adapter_id = safe_request.get("adapter_id")
    adapter = registry.get(adapter_id)
    plan = adapter.plan(safe_request)
    if not isinstance(plan, dict):
        raise TypeError("video adapter plan() must return a dictionary")
    register_video_isolated_commander_handler(commander, registry)

    plan_id = f"video-isolated-{request_id}"
    idempotency_key = f"commander:{plan_id}:video_isolated"
    existing = commander.queue.get_by_idempotency_key(idempotency_key)
    if existing is not None:
        if existing.get("payload", {}).get("route_args") != plan:
            raise ValueError("request_id is already bound to a different video execution plan")
        return {
            "task_id": existing["id"],
            "task_status": existing["status"],
            "risk": existing.get("payload", {}).get("risk", "high"),
            "plan_sha256": _plan_digest(plan),
            "dispatch_started": False,
            "idempotent_replay": True,
        }

    submitted = commander.submit_goal(
        f"Isolated video capability: {plan.get('upstream_id')}",
        [{
            "key": "video_isolated",
            "title": f"Isolated video: {plan.get('upstream_id')}",
            "role": "operator",
            "objective": (
                "Execute the exact human-approved external video capability using a single-use approval credential "
                "in a bounded subprocess, verify allowlisted artifacts and SHA-256, and preserve TaskQueue event evidence."
            ),
            "handler": HANDLER_NAME,
            "adapter": ADAPTER_NAME,
            "route_args": plan,
            "risk_override": "high",
        }],
        plan_id=plan_id,
    )
    ticket = submitted["tickets"][0]
    stored = commander.queue.get(ticket["task_id"])
    if stored is None or stored.get("payload", {}).get("route_args") != plan:
        raise RuntimeError("Commander did not persist the exact video execution plan")
    return {
        "task_id": ticket["task_id"],
        "task_status": ticket["status"],
        "risk": ticket["risk"],
        "plan_sha256": _plan_digest(plan),
        "dispatch_started": False,
    }


__all__ = [
    "build_video_isolated_commander_handler",
    "register_video_isolated_commander_handler",
    "enqueue_video_isolated_task",
]
