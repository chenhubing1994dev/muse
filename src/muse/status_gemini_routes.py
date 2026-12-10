"""Gemini sidecar artifact and approval route helpers for status_api."""
from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit


def send_gemini_artifact(
    handler: Any,
    ticket_id: str,
    artifact_index: int,
    *,
    workspace_root: Path,
) -> None:
    """Serve a SHA-256 verified Gemini sidecar artifact within the workspace."""
    if not handler._gemini_host_ok() or not handler._gemini_origin_ok():
        handler._send(403, {"error": "verified artifact access requires the local Dashboard origin"})
        return
    try:
        service = handler._gemini_service()
        detail = service.task_detail(ticket_id)
        artifacts = detail.get("artifacts") if detail.get("status") == "verified_artifact" else None
        if not isinstance(artifacts, list) or not 0 <= artifact_index < len(artifacts):
            handler._send(409, {"error": "Gemini artifact is not verified or is unavailable"})
            return
        from muse.gemini_api_cli import GeminiApiCliAdapter
        from muse.philosophy import PhilosophyStore
        candidate = Path(artifacts[artifact_index])
        GeminiApiCliAdapter._reject_reparse_components(candidate)
        path = candidate.resolve(strict=True)
        workspace = Path(workspace_root).resolve(strict=True)
        workspace_key = os.path.normcase(str(workspace))
        artifact_key = os.path.normcase(str(path))
        if os.path.commonpath([workspace_key, artifact_key]) != workspace_key:
            handler._send(403, {"error": "Gemini artifact is outside the Muse workspace"})
            return
        if not path.is_file() or path.is_symlink():
            handler._send(404, {"error": "Gemini artifact is unavailable"})
            return
        with PhilosophyStore(workspace / "data" / "philosophy" / "muse.sqlite3") as philosophy:
            row = philosophy.connection.execute(
                "SELECT metadata_json FROM philosophy_experiences "
                "WHERE source_ref=? AND kind='success' ORDER BY created_at DESC LIMIT 1",
                (f"gemini:ticket:{ticket_id}",),
            ).fetchone()
        metadata = json.loads(row["metadata_json"]) if row else {}
        manifest = metadata.get("artifact_manifest") if isinstance(metadata, dict) else None
        expected = next((
            item for item in manifest if isinstance(item, dict)
            and item.get("path") == str(path)
        ), None) if isinstance(manifest, list) else None
        if (
            not isinstance(expected, dict)
            or not isinstance(expected.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected["sha256"])
            or isinstance(expected.get("size_bytes"), bool)
            or not isinstance(expected.get("size_bytes"), int)
        ):
            handler._send(409, {"error": "Gemini artifact integrity manifest is unavailable"})
            return
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            size = 0
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(chunk)
                digest.update(chunk)
            if size != expected["size_bytes"] or not hmac.compare_digest(digest.hexdigest(), expected["sha256"]):
                handler._send(409, {"error": "Gemini artifact integrity check failed"})
                return
            stream.seek(0)
            filename = re.sub(r"[^A-Za-z0-9._-]", "_", path.name) or "artifact"
            download = parse_qs(urlsplit(handler.path).query).get("download") == ["1"]
            disposition = "attachment" if download else "inline"
            handler.send_response(200)
            handler.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            handler.send_header("Content-Length", str(size))
            handler.send_header("Content-Disposition", f'{disposition}; filename="{filename}"')
            handler.send_header("Cache-Control", "no-store")
            handler.send_header("X-Content-Type-Options", "nosniff")
            handler.end_headers()
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                handler.wfile.write(chunk)
    except FileNotFoundError:
        handler._send(404, {"error": "Gemini artifact is unavailable"})
    except PermissionError:
        handler._send(403, {"error": "Gemini artifact access denied"})
    except (OSError, ValueError, KeyError, TypeError):
        handler._send(409, {"error": "Gemini artifact could not be verified"})


def dispatch_gemini_get(
    handler: Any,
    parsed_path: str,
    *,
    gemini_csrf_token: str,
) -> bool:
    """Handle Gemini sidecar and approval GET routes. Returns True if handled."""
    if parsed_path.startswith("/api/v1/approvals/") and not handler._gemini_origin_ok():
        handler._send(403, {"error": "approval Origin is required and must exactly match the local Sidecar host"})
        return True
    if parsed_path == "/api/v1/approvals/pending":
        if not handler._gemini_host_ok():
            handler._send(421, {"error": "host not allowed"})
        else:
            handler._send(200, {"api_version": 1, "approvals": handler._gemini_service().pending_approvals()})
        return True
    if parsed_path == "/api/v1/approvals/csrf":
        if not handler._gemini_host_ok():
            handler._send(421, {"error": "host not allowed"})
        else:
            handler._send(200, {"api_version": 1, "csrf_token": gemini_csrf_token})
        return True
    if parsed_path.startswith("/v1/gemini/tasks/"):
        if not handler._gemini_host_ok() or not handler._gemini_task_authorized():
            handler._send(403, {"error": "task scope required"})
            return True
        if handler.headers.get("Origin") and not handler._gemini_origin_ok():
            handler._send(403, {"error": "origin not allowed"})
            return True
        match = re.fullmatch(r"/v1/gemini/tasks/([0-9a-f]{32})", parsed_path)
        if not match:
            handler._send(404, {"error": "Gemini task not found"})
            return True
        try:
            handler._send(200, handler._gemini_service().task_detail(match.group(1)))
        except KeyError:
            handler._send(404, {"error": "Gemini task not found"})
        except (PermissionError, ValueError):
            handler._send(403, {"error": "Gemini task access denied"})
        return True
    artifact_match = re.fullmatch(
        r"/api/v1/gemini/tasks/([0-9a-f]{32})/artifacts/([0-9]{1,2})", parsed_path,
    )
    if artifact_match:
        handler._send_gemini_artifact(artifact_match.group(1), int(artifact_match.group(2)))
        return True
    match = re.fullmatch(r"/api/v1/gemini/tasks/([0-9a-f]{32})", parsed_path)
    if match:
        if not handler._gemini_host_ok():
            handler._send(421, {"error": "host not allowed"})
            return True
        try:
            handler._send(200, handler._gemini_service().task_detail(match.group(1)))
        except KeyError:
            handler._send(404, {"error": "Gemini task not found"})
        return True
    return False


def dispatch_gemini_post_pre_auth(handler: Any, parsed_path: str) -> bool:
    """Handle task-scoped Gemini POST routes before admin bearer authentication."""
    if parsed_path == "/v1/gemini/tasks":
        if not handler._gemini_host_ok() or not handler._gemini_task_authorized():
            handler._send(403, {"error": "task scope required"})
            return True
        if handler.headers.get("Origin") and not handler._gemini_origin_ok():
            handler._send(403, {"error": "origin not allowed"})
            return True
        body = handler._gemini_json_body()
        if body is None:
            return True
        try:
            # Enqueues a waiting_approval Commander ticket (HTTP 202); never executes unapproved work.
            handler._send(202, handler._gemini_service().enqueue(body))
        except PermissionError:
            handler._send(403, {"error": "Gemini task rejected by security policy"})
        except (ValueError, KeyError) as exc:
            handler._send(400, {"error": str(exc)[:200]})
        except Exception:
            handler._send(503, {"error": "Gemini task submission unavailable"})
        return True
    if parsed_path.startswith("/api/v1/approvals/") and handler._gemini_task_authorized():
        handler._send(403, {"error": "task scope cannot access the approval domain"})
        return True
    return False


def dispatch_gemini_post_authed(
    handler: Any,
    parsed_path: str,
    *,
    gemini_csrf_token: str,
) -> bool:
    """Handle admin-authenticated Gemini approval decision POST routes."""
    if not re.fullmatch(r"/api/v1/approvals/[0-9a-f]{32}/decision", parsed_path):
        return False
    if not handler._gemini_host_ok():
        handler._send(421, {"error": "host not allowed"})
        return True
    if not handler._gemini_origin_ok():
        handler._send(403, {"error": "approval Origin is required and must exactly match the local Sidecar host"})
        return True
    supplied_csrf = handler.headers.get("X-Muse-CSRF", "")
    if not supplied_csrf or not hmac.compare_digest(supplied_csrf, gemini_csrf_token):
        handler._send(403, {"error": "CSRF validation failed"})
        return True
    body = handler._gemini_json_body()
    if body is None:
        return True
    try:
        result = handler._gemini_service().decide(
            parsed_path.split("/")[-2], body, approver="human:local-dashboard",
        )
        handler._send(200, {"api_version": 1, **result})
    except PermissionError:
        handler._send(403, {"error": "approval rejected by security policy"})
    except (ValueError, KeyError) as exc:
        handler._send(409, {"error": str(exc)[:200]})
    except Exception:
        handler._send(503, {"error": "Gemini approval operation unavailable"})
    return True
