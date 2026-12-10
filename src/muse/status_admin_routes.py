"""Admin GET/POST route helpers for companion, plugins, and signed reviews in status_api."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import SplitResult, parse_qs


def read_bounded_json_bytes(handler: Any, max_bytes: int) -> bytes | None:
    """Validate application/json Content-Type and read a bounded raw request body."""
    if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
        handler._send(415, {"error": "application/json required"})
        return None
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError:
        length = -1
    if not 1 <= length <= max_bytes:
        handler._send(413 if length > 0 else 400, {"error": "request body size not allowed"})
        return None
    raw = handler.rfile.read(length)
    if len(raw) != length:
        handler._send(400, {"error": "incomplete request body"})
        return None
    return raw


def dispatch_admin_get(
    handler: Any,
    parsed: SplitResult,
    *,
    companion_db_path: Path,
    plugin_path: Path,
    task_path: str | Path,
    workspace_root: Path,
    review_vault_fn: Callable[[], Any],
) -> bool:
    """Handle companion, plugin, and signed-review GET routes. Returns True if handled."""
    if parsed.path == "/api/v1/companion/pairings":
        from muse.companion_security import CompanionDeviceStore
        limit = int(parse_qs(parsed.query).get("limit", ["20"])[0])
        with CompanionDeviceStore(companion_db_path) as companion:
            handler._send(200, {"api_version": 1, "pairings": companion.list_pending_pairings(limit=limit)})
        return True
    if parsed.path == "/api/v1/companion/devices":
        from muse.companion_security import CompanionDeviceStore
        limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
        with CompanionDeviceStore(companion_db_path) as companion:
            handler._send(200, {"api_version": 1, "devices": companion.list_devices(limit=limit)})
        return True
    if parsed.path == "/api/v1/companion/audit":
        from muse.companion_security import CompanionDeviceStore
        limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
        with CompanionDeviceStore(companion_db_path) as companion:
            handler._send(200, {"api_version": 1, "events": companion.list_audit_events(limit=limit)})
        return True
    if parsed.path == "/api/v1/plugins":
        from muse.plugin_platform import PluginRegistry
        limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
        with PluginRegistry(plugin_path) as plugins:
            handler._send(200, {"api_version": 1, "plugins": plugins.list_plugins(limit=limit)})
        return True
    if parsed.path == "/api/v1/plugins/audit":
        from muse.plugin_platform import PluginRegistry
        limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
        with PluginRegistry(plugin_path) as plugins:
            handler._send(200, {"api_version": 1, "events": plugins.list_audit_events(limit=limit)})
        return True
    if parsed.path == "/api/v1/signed-reviews":
        from muse.commander_gate import commander_root as _cmd_root_sr
        from muse.review_desk import list_pending
        merged = list_pending(task_path)
        seen_ids = {r.get("task_id") for r in merged}
        cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
        if cmd_sr_db.is_file() and cmd_sr_db != Path(task_path).resolve():
            for extra in list_pending(cmd_sr_db):
                if extra.get("task_id") not in seen_ids:
                    merged.append(extra)
                    seen_ids.add(extra.get("task_id"))
        handler._send(200, {"api_version": 1, "reviews": merged, "key": review_vault_fn().status()})
        return True
    if re.fullmatch(r"/api/v1/signed-reviews/[0-9a-f]{32}", parsed.path):
        from muse.commander_gate import commander_root as _cmd_root_sr
        from muse.review_desk import detail
        target_id = parsed.path.rsplit("/", 1)[-1]
        item = detail(task_path, target_id)
        if item is None:
            cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
            if cmd_sr_db.is_file() and cmd_sr_db != Path(task_path).resolve():
                item = detail(cmd_sr_db, target_id)
        handler._send(200 if item else 404, {"api_version": 1, "review": item} if item else {"error": "review not found"})
        return True
    if parsed.path == "/api/v1/reviewer-key/status":
        handler._send(200, {"api_version": 1, "key": review_vault_fn().status()})
        return True
    return False


def dispatch_admin_post(
    handler: Any,
    parsed: SplitResult,
    *,
    companion_db_path: Path,
    plugin_path: Path,
    task_path: str | Path,
    workspace_root: Path,
    review_receipts_path: Path,
    review_vault_fn: Callable[[], Any],
) -> bool:
    """Handle signed-review, plugin, and companion POST routes. Returns True if handled."""
    decide_match = re.fullmatch(r"/api/v1/signed-reviews/([0-9a-f]{32})/decide", parsed.path)
    if decide_match or parsed.path == "/api/v1/reviewer-key/initialize":
        from muse.review_desk import ReviewDeskError, decide
        from muse.reviewer_attestation import ReviewAttestationError
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if not 1 <= length <= 8 * 1024:
                raise ValueError("request body must contain 1-8192 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            if decide_match:
                if set(payload) - {"verdict", "passphrase", "note", "confirmation"} \
                        or payload.get("confirmation") != "SIGN-REVIEW":
                    raise ValueError("explicit SIGN-REVIEW confirmation required")
                from muse.commander_gate import commander_root as _cmd_root_sr
                from muse.review_desk import detail as _sr_detail
                target_id = decide_match.group(1)
                target_db = Path(task_path)
                if _sr_detail(target_db, target_id) is None:
                    cmd_sr_db = (_cmd_root_sr(workspace_root) / "tasks.sqlite3").resolve()
                    if cmd_sr_db.is_file() and cmd_sr_db != target_db.resolve() and _sr_detail(cmd_sr_db, target_id) is not None:
                        target_db = cmd_sr_db
                result = decide(
                    target_db, target_id, verdict=payload.get("verdict"),
                    passphrase=payload.get("passphrase"), vault=review_vault_fn(),
                    receipts_db=review_receipts_path, note=payload.get("note") or "",
                )
                handler._send(200, {"api_version": 1, "result": result})
            else:
                if set(payload) != {"passphrase", "confirm_passphrase", "confirmation"} \
                        or payload.get("confirmation") != "INIT-REVIEWER-KEY":
                    raise ValueError("explicit INIT-REVIEWER-KEY confirmation required")
                key = review_vault_fn().initialize(
                    payload["passphrase"], confirm_passphrase=payload["confirm_passphrase"],
                )
                handler._send(201, {"api_version": 1, "key": key})
        except (ReviewDeskError, ReviewAttestationError, PermissionError) as exc:
            handler._send(409, {"error": str(exc)[:300]})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)[:300]})
        except Exception:
            handler._send(503, {"error": "signed review operation unavailable"})
        return True

    if parsed.path == "/api/v1/plugins/discover" or parsed.path.startswith("/api/v1/plugins/"):
        from muse.plugin_platform import PluginError, PluginRegistry, commander_task_queue_adapter
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if not 1 <= length <= 64 * 1024:
                raise ValueError("plugin request body must contain 1-65536 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("plugin request body must be a JSON object")
            with PluginRegistry(plugin_path) as plugins:
                if parsed.path == "/api/v1/plugins/discover":
                    result = plugins.discover(payload)
                    handler._send(201, {"api_version": 1, "plugin": result})
                else:
                    approve_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/approve", parsed.path)
                    enable_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/enable", parsed.path)
                    disable_match = re.fullmatch(r"/api/v1/plugins/([a-z0-9.-]{1,96})/disable", parsed.path)
                    request_match = re.fullmatch(
                        r"/api/v1/plugins/([a-z0-9.-]{1,96})/capabilities/([a-z0-9._-]{1,96})/request",
                        parsed.path,
                    )
                    if approve_match:
                        if payload != {"confirmation": "APPROVE-PLUGIN"}:
                            raise ValueError("explicit APPROVE-PLUGIN confirmation required")
                        result = plugins.approve(approve_match.group(1), approved_by="local-host")
                        handler._send(200, {"api_version": 1, "plugin": result})
                    elif enable_match:
                        if payload != {"confirmation": "ENABLE-PLUGIN"}:
                            raise ValueError("explicit ENABLE-PLUGIN confirmation required")
                        result = plugins.enable(enable_match.group(1), enabled_by="local-host")
                        handler._send(200, {"api_version": 1, "plugin": result})
                    elif disable_match:
                        if payload != {"confirmation": "DISABLE-PLUGIN"}:
                            raise ValueError("explicit DISABLE-PLUGIN confirmation required")
                        result = plugins.disable(disable_match.group(1), disabled_by="local-host")
                        handler._send(200, {"api_version": 1, "plugin": result})
                    elif request_match:
                        if set(payload) != {"payload"} or not isinstance(payload["payload"], dict):
                            raise ValueError("capability request requires one JSON object field: payload")
                        result = plugins.commander_request(
                            request_match.group(1), request_match.group(2), payload["payload"],
                            enqueue=commander_task_queue_adapter(task_path), requested_by="local-host",
                        )
                        handler._send(202, {"api_version": 1, **result})
                    else:
                        handler._send(404, {"error": "plugin operation not found"})
        except PluginError as exc:
            handler._send(409, {"error": str(exc)})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except Exception:
            handler._send(503, {"error": "plugin management operation unavailable"})
        return True

    if parsed.path.startswith("/api/v1/companion/"):
        from muse.companion_security import CompanionDeviceStore, CompanionSecurityError
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if not 1 <= length <= 8192:
                raise ValueError("request body must contain 1-8192 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            with CompanionDeviceStore(companion_db_path) as companion:
                if parsed.path == "/api/v1/companion/pairing/start":
                    if set(payload) - {"expires_in_seconds"}:
                        raise ValueError("unsupported pairing start fields")
                    challenge = companion.create_pairing_challenge(
                        expires_in_seconds=payload.get("expires_in_seconds", 180),
                    )
                    handler._send(201, {"api_version": 1, "challenge": challenge})
                else:
                    approve_match = re.fullmatch(r"/api/v1/companion/pairings/([a-f0-9]{32})/approve", parsed.path)
                    deny_match = re.fullmatch(r"/api/v1/companion/pairings/([a-f0-9]{32})/deny", parsed.path)
                    revoke_match = re.fullmatch(r"/api/v1/companion/devices/([a-f0-9]{32})/revoke", parsed.path)
                    if payload:
                        raise ValueError("this operation does not accept request fields")
                    if approve_match:
                        result = companion.approve_pairing(approve_match.group(1), approved_by="local-host")
                        handler._send(200, {"api_version": 1, "pairing": result})
                    elif deny_match:
                        changed = companion.deny_pairing(deny_match.group(1), denied_by="local-host")
                        handler._send(200 if changed else 404, {"api_version": 1, "denied": changed})
                    elif revoke_match:
                        changed = companion.revoke_device(revoke_match.group(1), revoked_by="local-host")
                        handler._send(200 if changed else 404, {"api_version": 1, "revoked": changed})
                    else:
                        handler._send(404, {"error": "companion operation not found"})
        except CompanionSecurityError as exc:
            handler._send(409, {"error": str(exc)})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except Exception:
            handler._send(503, {"error": "companion management operation unavailable"})
        return True

    return False
