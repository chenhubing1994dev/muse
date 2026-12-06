"""Commander-owned bridge for Google Gemini API CLI tasks.

Submission creates a high-risk waiting_approval ticket. Execution reuses the
existing Muse Commander and AdapterHub; no second queue or scheduler exists.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

from muse.adapters import create_adapter
from muse.gemini_api_cli import CAPABILITY_ID
from muse.task_queue import TaskQueue

HUMAN_PREFIXES = ("user:", "human:")
ADAPTER_NAME = "gemini_api_cli"
HANDLER_NAME = "gemini_api_cli"
AUDIT_ACTOR = "commander:gemini_api_cli"


def _json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _has_human_approval(payload: dict[str, Any], commander_root: str, task_id: str) -> bool:
    approval = payload.get("_approval")
    if not isinstance(approval, dict):
        return False
    actor = approval.get("approved_by")
    approved_at = approval.get("approved_at")
    if (
        not isinstance(actor, str)
        or not actor.startswith(HUMAN_PREFIXES)
        or not isinstance(approved_at, str)
        or not approved_at.strip()
    ):
        return False
    with TaskQueue(Path(commander_root) / "tasks.sqlite3") as queue:
        stored = queue.get(task_id)
        if stored is None:
            return False
        stored_payload = stored.get("payload")
        if not isinstance(stored_payload, dict):
            return False
        if (
            stored_payload.get("_approval") != approval
            or stored_payload.get("adapter") != ADAPTER_NAME
            or stored_payload.get("route_args") != payload.get("route_args")
        ):
            return False
        approval_metadata = payload.get("gemini_approval")
        expected_payload_hash = approval_metadata.get("payload_hash") if isinstance(approval_metadata, dict) else None
        if not queue.verify_event_chain(task_id).get("valid"):
            return False
        decisions = queue.events(task_id, limit=500)
    return any(
        event.get("event_type") == "human.decision"
        and event.get("actor") == actor
        and event.get("created_at") == approved_at
        and isinstance(event.get("payload"), dict)
        and ((expected_payload_hash is None and "payload_hash" not in event["payload"])
             or (expected_payload_hash is not None and event["payload"].get("payload_hash") == expected_payload_hash))
        for event in decisions
    )

def _workspace_root(commander: Any) -> Path:
    supplied = getattr(commander, "root", None)
    if supplied is None:
        raise ValueError("Gemini CLI task submission requires an existing MuseCommander root")
    root = Path(supplied).expanduser().resolve(strict=True)
    if root.name.casefold() == "commander" and root.parent.name.casefold() == "data":
        return root.parent.parent.resolve(strict=True)
    return root.parent.resolve(strict=True)


def _normalize_output_scope(request: dict[str, Any], commander: Any, *, allow_existing: bool = False) -> None:
    output = request.get("output")
    if output is None:
        return
    if not isinstance(output, str) or not output.strip():
        raise ValueError("Gemini output must be a non-empty path")
    workspace = _workspace_root(commander)
    candidate = Path(output).expanduser()
    if not candidate.is_absolute():
        candidate = workspace / candidate
    if not candidate.name or candidate.name in {".", ".."}:
        raise ValueError("Gemini output must name a new file inside the Muse workspace")
    if candidate.exists() and not allow_existing:
        raise ValueError("Gemini output must not already exist; refusing overwrite")
    if candidate.exists() and not candidate.is_file():
        raise ValueError("Gemini output path must be a regular file")
    parent_input = candidate.parent
    for ancestor in (candidate, parent_input, *parent_input.parents):
        try:
            info = ancestor.lstat()
        except OSError:
            continue
        attributes = getattr(info, "st_file_attributes", 0)
        if ancestor.is_symlink() or (attributes & 0x400):
            raise PermissionError("Gemini output path cannot contain symlinks, junctions or reparse points")
        if ancestor == workspace:
            break
    parent = parent_input.resolve(strict=True)
    workspace_key = os.path.normcase(str(workspace.resolve(strict=True)))
    parent_key = os.path.normcase(str(parent))
    try:
        common = os.path.commonpath((workspace_key, parent_key))
    except ValueError as exc:
        raise PermissionError("Gemini output path must remain inside the Muse workspace") from exc
    if common != workspace_key:
        raise PermissionError("Gemini output path must remain inside the Muse workspace")
    if not parent.is_dir():
        raise ValueError("Gemini output parent must be an existing directory")
    request["output"] = str(parent / candidate.name)


def _record_task_event(context: dict[str, Any], event_type: str, payload: dict[str, Any]) -> None:
    task_id = context["task_id"]
    commander_root = context.get("commander_root")
    if not isinstance(commander_root, str) or not commander_root.strip():
        raise RuntimeError("Gemini CLI audit requires the existing Commander task database")
    database = Path(commander_root) / "tasks.sqlite3"
    with TaskQueue(database) as queue:
        queue.record_event(task_id, event_type, actor=AUDIT_ACTOR, payload=payload)


def build_gemini_api_cli_commander_handler(
    registry: Any,
    *,
    adapter_factory: Callable[[Any, str], Any] = create_adapter,
    timeout_seconds: float = 3600,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Build a handler that can only reach Gemini through a Commander HMAC grant."""
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not 1 <= timeout_seconds <= 3600:
        raise ValueError("timeout_seconds must be between 1 and 3600 seconds")

    def handle(context: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(context, dict):
            raise TypeError("Commander execution context must be a mapping")
        payload = context.get("payload")
        if not isinstance(payload, dict) or payload.get("adapter") != ADAPTER_NAME:
            raise PermissionError("Gemini CLI handler requires a Gemini adapter ticket")
        task_id = context.get("task_id")
        commander_root = context.get("commander_root")
        if not isinstance(task_id, str) or not task_id.strip():
            raise PermissionError("Gemini CLI execution requires an exact Commander task id")
        if not isinstance(commander_root, str) or not commander_root.strip():
            raise PermissionError("Gemini CLI execution requires the authoritative Commander task database")
        if not _has_human_approval(payload, commander_root, task_id):
            raise PermissionError("Gemini CLI execution requires a matching human.decision approval event")
        request = payload.get("route_args")
        if not isinstance(request, dict):
            raise ValueError("Gemini CLI ticket is missing its validated route_args")
        grant = context.get("grant")
        hub = context.get("adapters")
        if not isinstance(grant, str) or not grant:
            raise PermissionError("Gemini CLI execution requires a Commander-issued adapter grant")
        if hub is None or not callable(getattr(hub, "dispatch", None)) or not callable(getattr(hub, "register", None)):
            raise PermissionError("Gemini CLI execution requires the existing Commander AdapterHub")
        cancel_event = context.get("cancel_event")
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Gemini CLI task was cancelled before execution")
        approval_metadata = payload.get("gemini_approval")
        approved_manifest = {"input_files": []}
        if isinstance(approval_metadata, dict):
            try:
                from muse.gemini_sidecar_api import approval_payload, payload_digest
                approved_manifest = approval_payload(
                    request,
                    timeout_seconds=int(approval_metadata["timeout_seconds"]),
                    max_cost_usd=float(approval_metadata["max_cost_usd"]),
                )
                recomputed_hash = payload_digest(
                    request,
                    timeout_seconds=int(approval_metadata["timeout_seconds"]),
                    max_cost_usd=float(approval_metadata["max_cost_usd"]),
                )
            except (KeyError, TypeError, ValueError, OSError, PermissionError):
                raise PermissionError("Gemini approval payload can no longer be verified") from None
            if not hmac.compare_digest(recomputed_hash, str(approval_metadata.get("payload_hash", ""))):
                raise PermissionError("Gemini approval payload changed after the human decision")
        approval_credential = context.get("approval_credential")
        if not isinstance(approval_credential, str) or not approval_credential:
            raise PermissionError("Gemini CLI execution requires a single-use human approval credential")
        expected_request = _json_copy(request)
        request_sha256 = hashlib.sha256(
            json.dumps(expected_request, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
        ).hexdigest()

        adapter = adapter_factory(registry, CAPABILITY_ID)

        def execute_via_hub(dispatched_request: dict[str, Any]) -> dict[str, Any]:
            if _json_copy(dispatched_request) != expected_request:
                raise PermissionError("AdapterHub request differs from the approved ticket payload")
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Gemini CLI task was cancelled before subprocess launch")
            started = adapter.execute(
                dispatched_request,
                approval_credential=approval_credential,
                task_id=task_id,
                task_queue_path=Path(commander_root) / "tasks.sqlite3",
            )
            if started.get("status") != "running" or not isinstance(started.get("job_id"), str):
                raise RuntimeError(f"Gemini CLI adapter did not start: {started.get('status', 'unknown')}")
            job_id = started["job_id"]
            result = adapter.verify(job_id, timeout=float(timeout_seconds))
            if result.get("status") == "running":
                adapter.cancel(job_id)
                raise TimeoutError("Gemini CLI task exceeded its execution budget and was cancelled")
            if cancel_event is not None and cancel_event.is_set():
                adapter.cancel(job_id)
                raise RuntimeError("Gemini CLI task was cancelled during execution")
            if result.get("status") != "completed" or result.get("exit_code") != 0:
                raise RuntimeError("Gemini CLI task failed process or output-artifact verification")
            artifacts = result.get("artifacts", [])
            if not isinstance(artifacts, list) or any(not isinstance(item, str) for item in artifacts):
                raise RuntimeError("Gemini CLI returned an invalid artifact manifest")
            return result

        hub.register(ADAPTER_NAME, execute_via_hub)
        _record_task_event(context, "gemini.adapter_dispatch_started", {
            "command": expected_request.get("command"),
            "request_sha256": request_sha256,
        })
        try:
            result = hub.dispatch(ADAPTER_NAME, expected_request, task_id=task_id, grant=grant)
        except Exception as exc:
            _record_task_event(context, "gemini.adapter_dispatch_failed", {
                "request_sha256": request_sha256,
                "error_type": type(exc).__name__,
            })
            raise
        artifacts = list(result.get("artifacts", []))
        if not artifacts:
            raise RuntimeError("Gemini CLI produced no verified artifact; refusing to mark the task complete")
        stdout = str(result.get("stdout", ""))[:12000]
        stderr = str(result.get("stderr", ""))[:12000]
        _record_task_event(context, "gemini.adapter_dispatch_completed", {
            "request_sha256": request_sha256,
            "exit_code": result.get("exit_code"),
            "artifacts": artifacts[:16],
            "stdout_sha256": hashlib.sha256(stdout.encode("utf-8")).hexdigest(),
            "stderr_sha256": hashlib.sha256(stderr.encode("utf-8")).hexdigest(),
        })
        artifact = json.dumps({
            "adapter": ADAPTER_NAME,
            "command": expected_request.get("command"),
            "exit_code": result.get("exit_code"),
            "artifacts": artifacts,
            "stdout": stdout,
            "stderr": stderr,
        }, ensure_ascii=False, sort_keys=True)
        evidence = (
            f"PASS: Commander grant accepted; Gemini CLI exit_code=0; "
            f"artifact_count={len(artifacts)}; output verification completed; experience capture is queued for Commander success."
        )

        def capture_verified_experience() -> dict[str, Any]:
            root_path = Path(commander_root).resolve()
            workspace = root_path.parent.parent if root_path.parent.name.lower() == "data" else root_path.parent
            artifact_manifest = []
            from muse.gemini_api_cli import GeminiApiCliAdapter
            for raw_path in artifacts:
                candidate = Path(raw_path)
                GeminiApiCliAdapter._reject_reparse_components(candidate)
                path = candidate.resolve(strict=True)
                workspace_key = os.path.normcase(str(workspace.resolve()))
                artifact_key = os.path.normcase(str(path))
                if os.path.commonpath([workspace_key, artifact_key]) != workspace_key:
                    raise PermissionError("verified Gemini artifact escaped the Muse workspace")
                if not path.is_file() or path.stat().st_size <= 0:
                    raise RuntimeError("Gemini artifact disappeared before experience capture")
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                artifact_manifest.append({
                    "path": str(path), "sha256": digest.hexdigest(), "size_bytes": path.stat().st_size,
                })
            source_ref = f"gemini:ticket:{task_id}"
            payload_hash = (
                approval_metadata.get("payload_hash") if isinstance(approval_metadata, dict) else None
            )
            provenance = {
                "schema_version": 1,
                "execution_kind": "gemini_api_cli_task",
                "run_stage": "commander_review_approved_and_artifacts_verified",
                "ticket_id": task_id,
                "payload_hash": payload_hash,
                "command": expected_request.get("command"),
                "model": expected_request.get("model"),
                "input_files": approved_manifest.get("input_files", []),
                "artifact_manifest": artifact_manifest,
                "exit_code": 0,
            }
            summary = (
                f"Gemini CLI {expected_request.get('command')} task completed through Muse Commander; "
                f"model={expected_request.get('model') or 'CLI default'}; "
                f"verified_artifacts={len(artifact_manifest)}; ticket={task_id}."
            )
            from muse.philosophy import PhilosophyStore
            with PhilosophyStore(workspace / "data" / "philosophy" / "muse.sqlite3") as philosophy:
                experience = philosophy.capture_experience(
                    "success", summary, source_ref=source_ref, epistemic_status="experience",
                    metadata={
                        "schema_version": 1,
                        "provider": "google-gemini-api-cli",
                        "ticket_id": task_id,
                        "command": expected_request.get("command"),
                        "model": expected_request.get("model"),
                        "payload_hash": payload_hash,
                        "prompt_sha256": hashlib.sha256(
                            str(expected_request.get("prompt", "")).encode("utf-8")
                        ).hexdigest(),
                        "input_count": len(approved_manifest.get("input_files", [])),
                        "artifact_manifest": artifact_manifest,
                        "execution_provenance": provenance,
                    },
                )
                try:
                    principle_links = philosophy.distill_principles(experience["id"])
                except Exception as exc:
                    from muse.error_journal import record_suppressed_error
                    record_suppressed_error("gemini_api_cli_commander.distill_principles", exc)
                    principle_links = []
            receipt = {
                "status": "captured",
                "experience_id": experience["id"],
                "source_ref": source_ref,
                "kind": "success",
                "epistemic_status": "experience",
                "artifact_count": len(artifact_manifest),
                "principle_links": len(principle_links),
            }
            _record_task_event(context, "gemini.experience_captured", receipt)
            return receipt

        return {
            "adapter": ADAPTER_NAME,
            "status": "completed",
            "artifact": artifact,
            "evidence": evidence,
            "files": artifacts,
            "output": stdout,
            "_post_success": capture_verified_experience,
        }

    return handle


def register_gemini_api_cli_commander_handler(
    commander: Any,
    registry: Any,
    *,
    adapter_factory: Callable[[Any, str], Any] = create_adapter,
    timeout_seconds: float = 3600,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    """Register the Gemini handler on an existing MuseCommander instance."""
    handler = build_gemini_api_cli_commander_handler(
        registry, adapter_factory=adapter_factory, timeout_seconds=timeout_seconds,
    )
    commander.register_handler(HANDLER_NAME, handler)
    return handler


def enqueue_gemini_api_cli_task(
    commander: Any,
    registry: Any,
    request: dict[str, Any],
    *,
    request_id: str,
    adapter_factory: Callable[[Any, str], Any] = create_adapter,
    timeout_seconds: float = 3600,
) -> dict[str, Any]:
    """Preview and enqueue one Gemini task; never approve or dispatch."""
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}", request_id):
        raise ValueError("request_id must be stable bounded text using letters, digits, . _ : or -")
    if not isinstance(request, dict):
        raise ValueError("Gemini CLI request must be a mapping")
    safe_request = _json_copy(request)
    command_name = safe_request.get("command")
    if command_name == "models":
        raise ValueError("offline models listing is not a Commander creation task")
    if not isinstance(safe_request.get("output"), str) or not safe_request["output"].strip():
        raise ValueError("Gemini Commander tasks require an approved durable output path")
    plan_id = f"gemini-api-{request_id}"
    idempotency_key = f"commander:{plan_id}:gemini_api_cli"
    existing_row = commander.queue._connection.execute(
        "SELECT id FROM tasks WHERE idempotency_key=?", (idempotency_key,),
    ).fetchone()
    if existing_row:
        _normalize_output_scope(safe_request, commander, allow_existing=True)
        stored = commander.queue.get(existing_row["id"])
        if stored is None or stored.get("payload", {}).get("route_args") != safe_request:
            raise ValueError("request_id is already bound to a different Gemini request")
        preview = stored.get("payload", {}).get("gemini_preview") or {
            "status": "planned", "execution_started": False, "network_access": False,
            "command": command_name, "model": safe_request.get("model"),
            "output": safe_request.get("output"), "idempotent_replay": True,
        }
        return {
            "task_id": stored["id"], "task_status": stored["status"],
            "risk": stored.get("payload", {}).get("risk", "high"),
            "preview": preview, "dispatch_started": False,
        }
    _normalize_output_scope(safe_request, commander)
    adapter = adapter_factory(registry, CAPABILITY_ID)
    preview = adapter.preview(safe_request)
    if preview.get("status") != "planned" or preview.get("execution_started") is not False:
        raise RuntimeError("Gemini CLI adapter did not produce an offline preview")
    if preview.get("network_access") is not False:
        raise RuntimeError("Gemini CLI preview must explicitly confirm that no network access occurred")
    register_gemini_api_cli_commander_handler(
        commander, registry, adapter_factory=adapter_factory, timeout_seconds=timeout_seconds,
    )
    command = safe_request.get("command", "request")
    plan = commander.submit_goal(
        f"Gemini API CLI task: {command}",
        [{
            "key": "gemini_api_cli",
            "title": f"Gemini API CLI: {command}",
            "role": "operator",
            "objective": f"Execute the approved external Gemini API call with an explicit paid-cloud credential for {command}, then verify its returned artifacts.",
            "handler": HANDLER_NAME,
            "adapter": ADAPTER_NAME,
            "route_args": safe_request,
            "risk_override": "high",
        }],
        plan_id=plan_id,
    )
    ticket = plan["tickets"][0]
    stored = commander.queue.get(ticket["task_id"])
    if stored is None or stored.get("payload", {}).get("route_args") != safe_request:
        raise ValueError("request_id is already bound to a different Gemini request")
    stored_payload = stored.get("payload") or {}
    stored_payload["gemini_preview"] = preview
    commander.queue._connection.execute(
        "UPDATE tasks SET payload_json=?,updated_at=? WHERE id=? AND status='waiting_approval'",
        (json.dumps(stored_payload, ensure_ascii=False), commander.queue._now(), ticket["task_id"]),
    )
    commander.queue._connection.commit()
    return {
        "task_id": ticket["task_id"], "task_status": ticket["status"],
        "risk": ticket["risk"], "preview": preview, "dispatch_started": False,
    }
