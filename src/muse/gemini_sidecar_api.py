"""Two-domain authenticated Sidecar API for Gemini CLI Commander tasks.

Task credentials can enqueue/read only. Dashboard credentials plus CSRF can decide.
All execution is delegated to the existing MuseCommander and its AdapterHub.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from muse.adapters import create_adapter
from muse.capabilities import CapabilityRegistry
from muse.commander_gate import commander_root as resolve_commander_root
from muse.gemini_api_cli_commander import (
    enqueue_gemini_api_cli_task,
    register_gemini_api_cli_commander_handler,
)
from muse.muse_commander import MuseCommander
from muse.task_queue import TaskQueue

REQUEST_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")
APPROVAL_TTL_SECONDS = 600


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _reject_reparse_components(path: Path) -> None:
    absolute = Path(os.path.abspath(path))
    for ancestor in (absolute, *absolute.parents):
        try:
            info = ancestor.lstat()
        except OSError:
            continue
        if ancestor.is_symlink() or (getattr(info, "st_file_attributes", 0) & 0x400):
            raise PermissionError("Gemini paths cannot contain symbolic links, junctions or reparse points")


def _input_manifest(request: dict[str, Any]) -> list[dict[str, str]]:
    manifest = []
    for raw in request.get("inputs", []):
        supplied = Path(raw).expanduser()
        _reject_reparse_components(supplied)
        if supplied.is_symlink():
            raise PermissionError("Gemini input must not be a symbolic link or reparse point")
        path = supplied.resolve(strict=True)
        if not path.is_file():
            raise PermissionError("Gemini input must be a regular file")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        manifest.append({"path": str(path), "sha256": digest.hexdigest()})
    return manifest


def approval_payload(request: dict[str, Any], *, timeout_seconds: int, max_cost_usd: float) -> dict[str, Any]:
    output = request.get("output")
    if output:
        _reject_reparse_components(Path(output).expanduser())
        if Path(output).expanduser().exists():
            raise PermissionError("Gemini output path must remain new until execution")
    output_directory = str(Path(output).expanduser().parent.resolve(strict=True)) if output else None
    return {
        "prompt": request.get("prompt"),
        "input_files": _input_manifest(request),
        "model": request.get("model"),
        "output_directory": output_directory,
        "output_file": str(Path(output).expanduser().resolve(strict=False)) if output else None,
        "timeout_seconds": timeout_seconds,
        "max_cost_usd": max_cost_usd,
        "cost_limit_enforcement": "approval_ceiling_only; provider-side billing cap is not enforced by Gemini CLI",
        "command": request.get("command"),
        "system_context": request.get("system"),
        "voice": request.get("voice"),
        "voice_context": request.get("voice_prompt"),
        "style_context": request.get("style"),
        "format": request.get("format"),
    }


def payload_digest(request: dict[str, Any], *, timeout_seconds: int, max_cost_usd: float) -> str:
    return hashlib.sha256(_canonical(approval_payload(
        request, timeout_seconds=timeout_seconds, max_cost_usd=max_cost_usd,
    ))).hexdigest()


def _result_path(root: Path, task_id: str) -> Path:
    return root / "results" / f"{task_id}.json"


def _queued_approval_is_recoverable(queue: TaskQueue, ticket: dict[str, Any], payload: dict[str, Any]) -> bool:
    """A queued Gemini ticket is resumable only when approval exists but dispatch never consumed it."""
    approval = payload.get("_approval")
    metadata = payload.get("gemini_approval")
    if not isinstance(approval, dict) or not isinstance(metadata, dict):
        return False
    actor = approval.get("approved_by")
    approved_at = approval.get("approved_at")
    payload_hash = metadata.get("payload_hash")
    if (
        not isinstance(actor, str) or not actor.startswith(("human:", "user:"))
        or not isinstance(approved_at, str) or not approved_at
        or not isinstance(payload_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", payload_hash)
    ):
        return False
    if not queue.verify_event_chain(ticket["id"]).get("valid"):
        return False
    events = queue.events(ticket["id"], limit=500)
    approval_recorded = any(
        event.get("event_type") == "human.decision"
        and event.get("actor") == actor
        and event.get("created_at") == approved_at
        and isinstance(event.get("payload"), dict)
        and event["payload"].get("decision") == "approved"
        and event["payload"].get("payload_hash") == payload_hash
        for event in events
    )
    dispatch_started = any(event.get("event_type") == "gemini.adapter_dispatch_started" for event in events)
    credential_consumed = any(event.get("event_type") == "approval.credential_consumed" for event in events)
    return approval_recorded and not dispatch_started and not credential_consumed


def _dispatch_interrupted_after_lease_recovery(
    ticket: dict[str, Any], payload: dict[str, Any], events: list[dict[str, Any]],
) -> bool:
    """Do not replay a high-risk Gemini call when a recovered lease shows dispatch may have started."""
    recovery = payload.get("_recovery")
    if (
        ticket.get("status") != "waiting_approval"
        or not isinstance(recovery, dict)
        or recovery.get("reason") != "worker_lease_expired"
    ):
        return False
    return any(event.get("event_type") == "gemini.adapter_dispatch_started" for event in events)


class GeminiSidecarService:
    def __init__(
        self, workspace_root: str | Path, capability_db: str | Path, *,
        adapter_factory: Any = None,
    ) -> None:
        self.workspace = Path(workspace_root).resolve(strict=True)
        self.commander_root = resolve_commander_root(self.workspace)
        self.capability_db = Path(capability_db).resolve()
        self.task_db = self.commander_root / "tasks.sqlite3"
        self.adapter_factory = adapter_factory

    def _commander(self) -> MuseCommander:
        commander = MuseCommander(self.commander_root)
        registry = CapabilityRegistry(self.capability_db)
        from muse.gemini_api_cli import sync_gemini_api_cli_capability
        sync_gemini_api_cli_capability(registry)
        factory = self.adapter_factory or create_adapter
        register_gemini_api_cli_commander_handler(commander, registry, adapter_factory=factory)
        commander._gemini_registry = registry
        return commander

    @staticmethod
    def _ticket_payload(queue: TaskQueue, task_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        ticket = queue.get(task_id)
        if not ticket:
            raise KeyError(task_id)
        payload = ticket.get("payload") or {}
        if payload.get("adapter") != "gemini_api_cli":
            raise PermissionError("ticket is not a Gemini CLI task")
        if not isinstance(payload.get("route_args"), dict):
            raise ValueError("Gemini ticket payload is invalid")
        return ticket, payload

    def enqueue(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict) or set(body) != {"request_id", "request", "timeout_seconds", "max_cost_usd"}:
            raise ValueError("request_id, request, timeout_seconds and max_cost_usd are required")
        request_id, request = body["request_id"], body["request"]
        timeout_seconds, max_cost = body["timeout_seconds"], body["max_cost_usd"]
        if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
            raise ValueError("invalid request_id")
        if not isinstance(request, dict):
            raise ValueError("request must be a JSON object")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 3600:
            raise ValueError("timeout_seconds must be between 1 and 3600")
        if isinstance(max_cost, bool) or not isinstance(max_cost, (int, float)) or not 0 < max_cost <= 100:
            raise ValueError("max_cost_usd must be greater than 0 and at most 100")
        with self._commander() as commander:
            registry = commander._gemini_registry
            result = enqueue_gemini_api_cli_task(
                commander, registry, request, request_id=request_id,
                adapter_factory=self.adapter_factory or create_adapter,
                timeout_seconds=timeout_seconds,
            )
            task_id = result["task_id"]
            with TaskQueue(self.task_db) as queue:
                ticket, payload = self._ticket_payload(queue, task_id)
                events = queue.events(task_id, limit=300)
                decisions = [
                    event.get("payload", {}).get("decision")
                    for event in events if event.get("event_type") == "human.decision"
                ]
                if ticket["status"] != "waiting_approval":
                    if "rejected" in decisions:
                        status = "rejected"
                    elif any(event.get("event_type") == "gemini.approval_expired" for event in events):
                        status = "expired"
                    elif any(event.get("event_type") == "gemini.payload_changed" for event in events):
                        status = "payload_changed"
                    else:
                        status = ticket["status"]
                    return {
                        "ticket_id": task_id,
                        "preview": payload.get("gemini_preview") or result["preview"],
                        "status": status,
                    }
                try:
                    digest = payload_digest(
                        payload["route_args"], timeout_seconds=timeout_seconds,
                        max_cost_usd=float(max_cost),
                    )
                except (OSError, ValueError, KeyError, TypeError, PermissionError):
                    queue.cancel(task_id, cancelled_by="system:gemini-sidecar", reason="Gemini approval payload is no longer verifiable")
                    queue.record_event(
                        task_id, "gemini.payload_unverifiable", actor="system:gemini-sidecar",
                        payload={"request_id": request_id},
                    )
                    return {
                        "ticket_id": task_id,
                        "preview": payload.get("gemini_preview") or result["preview"],
                        "status": "payload_unverifiable",
                    }
                metadata = payload.get("gemini_approval") or {}
                if metadata and not hmac.compare_digest(str(metadata.get("payload_hash", "")), digest):
                    queue.cancel(task_id, cancelled_by="system:gemini-sidecar", reason="Gemini approval payload changed")
                    queue.record_event(
                        task_id, "gemini.payload_changed", actor="system:gemini-sidecar",
                        payload={"request_id": request_id, "stored_payload_hash": metadata.get("payload_hash"), "current_payload_hash": digest},
                    )
                    return {
                        "ticket_id": task_id,
                        "preview": payload.get("gemini_preview") or result["preview"],
                        "status": "payload_changed",
                    }
                if not metadata:
                    expires_at = (
                        datetime.now(timezone.utc) + timedelta(seconds=APPROVAL_TTL_SECONDS)
                    ).isoformat()
                    payload["gemini_approval"] = {
                        "payload_hash": digest,
                        "timeout_seconds": timeout_seconds,
                        "max_cost_usd": float(max_cost),
                        "expires_at": expires_at,
                        "request_id": request_id,
                    }
                    metadata = payload["gemini_approval"]
                if not payload.get("gemini_preview"):
                    payload["gemini_preview"] = result["preview"]
                try:
                    expiry_time = datetime.fromisoformat(metadata["expires_at"])
                    expired = expiry_time <= datetime.now(timezone.utc)
                except (KeyError, TypeError, ValueError):
                    expired = True
                if expired:
                    queue.cancel(task_id, cancelled_by="system:gemini-sidecar", reason="Gemini approval expired")
                    queue.record_event(
                        task_id, "gemini.approval_expired", actor="system:gemini-sidecar",
                        payload={"decision": "expired", "payload_hash": metadata.get("payload_hash")},
                    )
                    status = "expired"
                else:
                    status = "pending_approval"
                queue._connection.execute(
                    "UPDATE tasks SET payload_json=?,updated_at=? WHERE id=? AND status='waiting_approval'",
                    (json.dumps(payload, ensure_ascii=False), queue._now(), task_id),
                )
                queue._connection.commit()
            return {
                "ticket_id": task_id,
                "preview": payload.get("gemini_preview") or result["preview"],
                "status": status,
            }

    def _experience_detail(self, task_id: str) -> dict[str, Any] | None:
        database = self.workspace / "data" / "philosophy" / "muse.sqlite3"
        if not database.is_file():
            return None
        source_ref = f"gemini:ticket:{task_id}"
        try:
            from muse.philosophy import PhilosophyStore
            with PhilosophyStore(database) as philosophy:
                row = philosophy.connection.execute(
                    "SELECT id, kind, source_ref, epistemic_status, created_at, metadata_json "
                    "FROM philosophy_experiences WHERE source_ref=? AND kind='success'",
                    (source_ref,),
                ).fetchone()
            if row is None:
                return None
            metadata = json.loads(row["metadata_json"])
            manifest = metadata.get("artifact_manifest") or []
            integrity_ok = bool(manifest)
            for item in manifest:
                try:
                    path = Path(item["path"])
                    _reject_reparse_components(path)
                    resolved = path.resolve(strict=True)
                    if not resolved.is_file() or resolved.stat().st_size != int(item["size_bytes"]):
                        integrity_ok = False
                        break
                    digest = hashlib.sha256()
                    with resolved.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(chunk)
                    if not hmac.compare_digest(digest.hexdigest(), str(item["sha256"])):
                        integrity_ok = False
                        break
                except (OSError, KeyError, TypeError, ValueError, PermissionError):
                    integrity_ok = False
                    break
            return {
                "status": "captured" if integrity_ok else "integrity_failed",
                "experience_id": row["id"],
                "source_ref": row["source_ref"],
                "kind": row["kind"],
                "epistemic_status": row["epistemic_status"],
                "created_at": row["created_at"],
                "artifact_integrity": integrity_ok,
                "artifact_count": len(manifest),
            }
        except Exception:
            return {
                "status": "unverifiable", "experience_id": None,
                "source_ref": source_ref, "artifact_integrity": False,
            }

    def task_detail(self, task_id: str) -> dict[str, Any]:
        if not re.fullmatch(r"[0-9a-f]{32}", task_id):
            raise ValueError("invalid ticket id")
        with TaskQueue(self.task_db) as queue:
            ticket, payload = self._ticket_payload(queue, task_id)
            events = queue.events(task_id, limit=300)
            metadata = payload.get("gemini_approval") or {}
            result_file = _result_path(self.commander_root, task_id)
            result = json.loads(result_file.read_text(encoding="utf-8")) if result_file.is_file() else None
            if result is None and isinstance(payload.get("_result"), dict):
                result = {
                    "status": ticket["status"],
                    "task_id": task_id,
                    "result": payload["_result"],
                    "recovered_from_task_queue": True,
                }
            decisions = [
                event.get("payload", {}).get("decision")
                for event in events if event.get("event_type") == "human.decision"
            ]
            interrupted = _dispatch_interrupted_after_lease_recovery(ticket, payload, events)
            status = "execution_interrupted" if interrupted else ticket["status"]
            if not interrupted and status == "queued" and any(
                event.get("event_type") == "gemini.dispatch_blocked" for event in events
            ):
                status = "execution_blocked"
            if status in {"waiting_approval", "execution_blocked"}:
                approval_state = status
                try:
                    expires = metadata.get("expires_at")
                    if not isinstance(expires, str):
                        raise ValueError("approval expiry is missing")
                    expiry_time = datetime.fromisoformat(expires)
                    if expiry_time <= datetime.now(timezone.utc):
                        status = "expired"
                    else:
                        current_hash = payload_digest(
                            payload.get("route_args") or {},
                            timeout_seconds=int(metadata["timeout_seconds"]),
                            max_cost_usd=float(metadata["max_cost_usd"]),
                        )
                        if not hmac.compare_digest(current_hash, str(metadata.get("payload_hash", ""))):
                            status = "payload_changed"
                        else:
                            status = "pending_approval" if approval_state == "waiting_approval" else "execution_blocked"
                except (OSError, ValueError, KeyError, TypeError, PermissionError):
                    status = "payload_unverifiable"
            if "rejected" in decisions:
                status = "rejected"
            if any(event.get("event_type") == "gemini.approval_expired" for event in events):
                status = "expired"
            result_body = (result or {}).get("result") or {}
            experience = self._experience_detail(task_id)
            artifacts = result_body.get("files") or []
            dispatch_event = next((
                event for event in reversed(events)
                if event.get("event_type") == "gemini.adapter_dispatch_completed"
            ), None)
            dispatch_payload = dispatch_event.get("payload", {}) if isinstance(dispatch_event, dict) else {}
            if not isinstance(dispatch_payload, dict):
                dispatch_payload = {}
            dispatch_artifacts = dispatch_payload.get("artifacts")
            if not isinstance(dispatch_artifacts, list) or any(not isinstance(item, str) for item in dispatch_artifacts):
                dispatch_artifacts = []
            exit_code = dispatch_payload.get("exit_code")
            exit_code_valid = isinstance(exit_code, int) and not isinstance(exit_code, bool)
            artifact_integrity = bool(experience and experience.get("artifact_integrity") is True)
            dispatch_verified = (
                exit_code_valid and exit_code == 0
                and bool(dispatch_artifacts) and dispatch_artifacts == artifacts
            )
            verification = None
            if dispatch_event is not None:
                verification = (
                    f"exit_code={exit_code if exit_code_valid else 'unknown'}; "
                    f"artifact_count={len(dispatch_artifacts)}; "
                    f"artifact_integrity={'verified' if artifact_integrity else 'failed'}; "
                    f"experience={experience.get('status') if experience else 'missing'}"
                )
            if result and result.get("status") == "succeeded" and artifacts:
                status = "verified_artifact" if dispatch_verified and artifact_integrity else ("experience_pending" if experience is None else "artifact_integrity_failed")
            elif result and result.get("status") == "failed":
                status = "failed"
            elif result and result.get("status") == "succeeded":
                status = "failed"
            return {
                "ticket_id": task_id,
                "status": status,
                "events": events,
                "artifacts": artifacts,
                "verification": verification,
                "experience": experience,
                "result": result,
                "payload_hash": metadata.get("payload_hash"),
            }
    def pending_approvals(self) -> list[dict[str, Any]]:
        rows = []
        with TaskQueue(self.task_db) as queue:
            for ticket in queue.list_tasks(limit=200):
                payload = ticket.get("payload") or {}
                events = queue.events(ticket["id"], limit=500)
                interrupted = _dispatch_interrupted_after_lease_recovery(ticket, payload, events)
                waiting = ticket.get("status") == "waiting_approval" and not interrupted
                recoverable = (
                    ticket.get("status") == "queued"
                    and payload.get("adapter") == "gemini_api_cli"
                    and _queued_approval_is_recoverable(queue, ticket, payload)
                )
                if payload.get("adapter") != "gemini_api_cli" or not (waiting or recoverable or interrupted):
                    continue
                request = payload.get("route_args") or {}
                metadata = payload.get("gemini_approval") or {}
                expires = metadata.get("expires_at")
                try:
                    if not isinstance(expires, str):
                        raise ValueError("approval expiry is missing")
                    expired = datetime.fromisoformat(expires) <= datetime.now(timezone.utc)
                    expiry_unverifiable = False
                except (TypeError, ValueError):
                    expired = False
                    expiry_unverifiable = True
                try:
                    detail = approval_payload(
                        request,
                        timeout_seconds=int(metadata["timeout_seconds"]),
                        max_cost_usd=float(metadata["max_cost_usd"]),
                    )
                    current_hash = payload_digest(
                        request,
                        timeout_seconds=int(metadata["timeout_seconds"]),
                        max_cost_usd=float(metadata["max_cost_usd"]),
                    )
                    payload_changed = not hmac.compare_digest(
                        current_hash, str(metadata.get("payload_hash", "")),
                    )
                    preview_error = None
                except (OSError, ValueError, KeyError, TypeError, PermissionError) as exc:
                    detail = {}
                    payload_changed = True
                    preview_error = str(exc)
                status = "execution_interrupted" if interrupted else (
                    "expired" if expired else (
                        "payload_unverifiable" if preview_error or expiry_unverifiable else (
                            "payload_changed" if payload_changed else (
                                "execution_blocked" if recoverable else "pending_approval"
                            )
                        )
                    )
                )
                rows.append({
                    "ticket_id": ticket["id"],
                    "title": ticket.get("title"),
                    "created_at": ticket.get("created_at"),
                    "status": status,
                    "payload_hash": metadata.get("payload_hash"),
                    "preview": detail,
                    "preview_error": preview_error,
                    "request_preview": {
                        "command": request.get("command"),
                        "model": request.get("model"),
                        "prompt": request.get("prompt"),
                        "output": request.get("output"),
                        "inputs": detail.get("input_files", []),
                    },
                    "max_cost_usd": metadata.get("max_cost_usd"),
                    "timeout_seconds": metadata.get("timeout_seconds"),
                    "expires_at": expires,
                })
        return rows

    def decide(self, ticket_id: str, body: dict[str, Any], *, approver: str) -> dict[str, Any]:
        if set(body) != {"decision", "payload_hash", "confirmation"}:
            raise ValueError("decision, payload_hash and confirmation are required")
        decision, supplied_hash = body["decision"], body["payload_hash"]
        if decision not in {"approve", "reject"}:
            raise ValueError("decision must be approve or reject")
        expected_confirmation = "APPROVE-GEMINI" if decision == "approve" else "REJECT-GEMINI"
        if body["confirmation"] != expected_confirmation:
            raise PermissionError("explicit Dashboard confirmation is required")
        if not isinstance(supplied_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied_hash):
            raise ValueError("payload_hash must be a SHA-256 hex digest")
        with self._commander() as commander:
            with TaskQueue(self.task_db) as queue:
                ticket, payload = self._ticket_payload(queue, ticket_id)
                events = queue.events(ticket_id, limit=500)
                if _dispatch_interrupted_after_lease_recovery(ticket, payload, events):
                    raise PermissionError("Gemini dispatch may have started before interruption; manual reconciliation is required")
                recovering_queued = ticket["status"] == "queued"
                if ticket["status"] != "waiting_approval" and not (
                    recovering_queued
                    and decision == "approve"
                    and _queued_approval_is_recoverable(queue, ticket, payload)
                ):
                    raise PermissionError("ticket is no longer pending approval or safely recoverable")
                metadata = payload.get("gemini_approval") or {}
                expires = metadata.get("expires_at")
                try:
                    expiry_time = datetime.fromisoformat(expires) if isinstance(expires, str) else None
                except (TypeError, ValueError):
                    expiry_time = None
                if expiry_time is None or expiry_time <= datetime.now(timezone.utc):
                    queue.cancel(ticket_id, cancelled_by=approver, reason="Gemini approval expired")
                    queue.record_event(
                        ticket_id, "gemini.approval_expired", actor=approver,
                        payload={"decision": "expired", "payload_hash": metadata.get("payload_hash")},
                    )
                    raise PermissionError("approval has expired")
                request = payload.get("route_args") or {}
                current_hash = payload_digest(
                    request,
                    timeout_seconds=int(metadata["timeout_seconds"]),
                    max_cost_usd=float(metadata["max_cost_usd"]),
                )
                if (
                    not hmac.compare_digest(current_hash, supplied_hash)
                    or not hmac.compare_digest(current_hash, str(metadata.get("payload_hash", "")))
                ):
                    raise PermissionError("approval payload changed; refusing dispatch")
                if decision == "reject":
                    queue.cancel(ticket_id, cancelled_by=approver, reason="Gemini task rejected by Dashboard")
                    queue.record_human_decision(
                        ticket_id, decision="rejected", actor=approver,
                        confirmation="REJECT", source="gemini-dashboard",
                        payload_hash=current_hash,
                    )
                    return {"ticket_id": ticket_id, "status": "rejected"}
            credential = commander.queue.issue_approval_credential(
                ticket_id, issuer=approver, source="gemini-dashboard",
                confirmation="APPROVE", ttl_seconds=180, payload_hash=current_hash,
            )
            # The single-use credential remains in memory; only Commander receives it.
            execution = commander.run_next(
                task_id=ticket_id,
                timeout_seconds=int(metadata["timeout_seconds"]),
                approval_credential=credential,
            )
            execution_status = execution.get("status")
            if execution_status in {"blocked", "idle"}:
                with TaskQueue(self.task_db) as queue:
                    queue.record_event(
                        ticket_id, "gemini.dispatch_blocked", actor="system:gemini-sidecar",
                        payload={"status": execution_status, "reason": (execution.get("gate") or {}).get("reason")},
                    )
                return {"ticket_id": ticket_id, "status": "execution_blocked"}
            return {"ticket_id": ticket_id, "status": execution_status}
