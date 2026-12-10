"""Creative, radar, inspiration, galaxy, yijing, and feedback POST routes (extracted from status_api)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Any
import uuid

from muse.cyber_cosmos import run_yijing_inquiry
from muse.pipeline_control import PipelineError


def handle_creative_post_routes(
    self: Any,
    parsed: Any,
    *,
    task_path: Path | None,
    agent_path: Path | None,
    improvement_path: Path | None,
    knowledge_path: Path | None,
    workspace_root: Path,
    validate_json_nesting: Any,
) -> None:
    _validate_json_nesting = validate_json_nesting
    if parsed.path == "/api/v1/radar/scan":
        if improvement_path is None:
            self._send(503, {"error": "improvement store is not configured"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid content length"})
            return
        if length != 0:
            self._send(400, {"error": "radar scan does not accept a request body"})
            return
        if not Path(task_path).is_file():  # same 400 contract as before C5
            self._send(400, {"error": f"task database does not exist: {task_path}"})
            return
        try:
            # C5: the scan writes improvement proposals → runs as a Commander ticket.
            from muse.commander_routes import HANDLER_RADAR, submit_and_wait
            routed = submit_and_wait(
                workspace_root, handler=HANDLER_RADAR,
                route_args={"task_path": str(task_path), "improvement_path": str(improvement_path)},
                title="Capability radar scan", objective="能力雷达扫描（生成待审批改进提案）",
                request_key=uuid.uuid4().hex)
            if routed["status"] != "succeeded" or not isinstance(routed.get("output"), dict):
                self._send(409 if routed["status"] == "queued" else 503,
                           {"error": f"commander ticket {routed['status']}", "detail": routed.get("detail"),
                            "commander": {k: routed.get(k) for k in ("ticket_id", "status", "gate")}})
                return
            result = routed["output"]
            self._send(200, {
                "api_version": 1,
                "signals_seen": result["signals_seen"],
                "created": result["created"],
                "existing": result["existing"],
                "trend": result["trend"],
                "approval_required": True,
                "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
            })
        except (ValueError, FileNotFoundError) as exc:
            self._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            self._send(503, {"error": "capability scan unavailable"})
        except Exception:
            self._send(503, {"error": "capability scan unavailable"})
        return
    if parsed.path == "/api/v1/inspirations/evolve":
        if knowledge_path is None:
            self._send(503, {"error": "inspiration store is not configured"})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid content length"})
            return
        if length < 0:
            self._send(400, {"error": "invalid content length"})
            return
        if length > 4096:
            self._send(413, {"error": "request body exceeds 4096 bytes"})
            return
        try:
            payload: dict[str, Any] = {}
            if length > 0:
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("incomplete request body")
                _validate_json_nesting(raw)
                payload = json.loads(raw.decode("utf-8"))
            allowed_fields = {"inspiration_id", "request_id", "enqueue_video", "aspect_ratios", "create_offline_product"}
            if not isinstance(payload, dict) or set(payload) - allowed_fields:
                raise ValueError("body accepts request_id and optional inspiration_id, enqueue_video, aspect_ratios, create_offline_product")
            request_id = payload.get("request_id")
            if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
                raise ValueError("request_id must be a 32-char hex string")
            insp_id = payload.get("inspiration_id")
            if insp_id is not None and (not isinstance(insp_id, str) or not re.fullmatch(r"[0-9a-f]{32}", insp_id)):
                raise ValueError("inspiration_id must be a 32-char hex string")
            enqueue_video = payload.get("enqueue_video", False)
            if not isinstance(enqueue_video, bool):
                raise ValueError("enqueue_video must be boolean")
            create_offline_product = payload.get("create_offline_product", False)
            if not isinstance(create_offline_product, bool):
                raise ValueError("create_offline_product must be boolean")
            ratios = payload.get("aspect_ratios") or ["9:16"]
            if (not isinstance(ratios, list) or not 1 <= len(ratios) <= 2
                    or any(not isinstance(r, str) or r not in {"9:16", "16:9"} for r in ratios)
                    or len(set(ratios)) != len(ratios)):
                raise ValueError("aspect_ratios must contain one or two unique supported ratios")
            task_payload = {
                "kind": "inspiration_evolution", "request_id": request_id,
                "inspiration_id": insp_id, "enqueue_video": enqueue_video,
                "aspect_ratios": ratios,
                "create_offline_product": create_offline_product,
            }
            # T2: the runtime enqueue happens only inside a Muse Commander ticket; video/product
            # evolutions spend GPU or create products, so they wait for a human approval.
            from muse.commander_routes import HANDLER_EVOLVE, submit_and_wait
            payload_digest = hashlib.sha256(json.dumps(task_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            from muse.task_queue import TaskQueue  # read-only conflict check, function-local by design (B391-P2-29)
            with TaskQueue(task_path) as queue:
                existing = queue.get_by_idempotency_key("inspiration-evolution:" + request_id)
            if existing is not None and isinstance(existing.get("payload"), dict):
                existing_request = {key: existing["payload"].get(key, False) if key == "create_offline_product"
                                    else existing["payload"].get(key) for key in task_payload}
                if existing_request != task_payload:
                    raise ValueError("request_id was already used for a different inspiration evolution")
            routed = submit_and_wait(
                workspace_root, handler=HANDLER_EVOLVE,
                route_args={"task_path": str(task_path), "task_payload": task_payload},
                title="Evolve creator inspiration", objective="灵感进化交接到运行时队列",
                request_key=request_id + ":" + payload_digest,
                risk_override="medium" if (enqueue_video or create_offline_product) else None,
            )
            commander_info = {key: routed.get(key) for key in ("ticket_id", "status", "risk", "receipt_sha256", "gate")}
            if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                out = routed["output"]
                # Report the runtime ticket's *current* status (the stored output is a handoff snapshot).
                with TaskQueue(task_path) as queue:
                    runtime_task = queue.get(out["runtime_task_id"])
                current_status = runtime_task["status"] if runtime_task is not None else out["runtime_status"]
                self._send(202, {
                    "api_version": 1, "accepted": True, "task_id": out["runtime_task_id"],
                    "status": current_status, "deduplicated": bool(out["deduplicated"] or routed.get("replayed")),
                    "execution": "commander_ticket_then_runtime_queue", "commander": commander_info,
                })
            elif routed["status"] == "pending_approval":
                self._send(202, {
                    "api_version": 1, "accepted": True, "task_id": None, "status": "pending_approval",
                    "deduplicated": bool(routed.get("replayed")),
                    "execution": "commander_ticket_waiting_human_approval", "commander": commander_info,
                })
            else:
                self._send(503 if routed["status"] == "queued" else 502,
                           {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code"),
                            "commander": commander_info})
        except KeyError as exc:
            self._send(404, {"error": str(exc)})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, PipelineError) as exc:
            self._send(400, {"error": str(exc)})
        except RecursionError:
            self._send(400, {"error": "request nesting exceeds the supported limit"})
        except (OSError, sqlite3.Error):
            self._send(503, {"error": "inspiration evolution store unavailable"})
        return
    if parsed.path == "/api/v1/inspirations":
        if knowledge_path is None:

            self._send(503, {"error": "inspiration store is not configured"})
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid content length"})
            return
        if length < 1:
            self._send(400, {"error": "request body is required"})
            return
        if length > 8192:
            self._send(413, {"error": "request body exceeds 8192 bytes"})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            required_fields = {"content", "allow_external_research"}
            optional_fields = {"title", "tags", "research_domains", "source"}
            if (
                not isinstance(payload, dict)
                or not required_fields.issubset(payload)
                or set(payload) - required_fields - optional_fields
            ):
                raise ValueError("body must contain content and allow_external_research, with optional title/tags/research_domains/source")
            content = payload["content"]
            allow_external = payload["allow_external_research"]
            if not isinstance(content, str) or not content.strip() or len(content.strip()) > 2000:
                raise ValueError("content must contain 1-2000 characters")
            if not isinstance(allow_external, bool):
                raise ValueError("allow_external_research must be boolean")
            content = content.strip()
            raw_title = payload.get("title")
            if raw_title is not None and (
                not isinstance(raw_title, str) or not raw_title.strip() or len(raw_title.strip()) > 80
            ):
                raise ValueError("title must contain 1-80 characters")
            title = raw_title.strip() if isinstance(raw_title, str) else (content.splitlines()[0].strip()[:80] or "未命名灵感")

            def normalize_labels(field: str) -> list[str]:
                values = payload.get(field, [])
                if not isinstance(values, list) or len(values) > 12:
                    raise ValueError(f"{field} must be a list containing at most 12 labels")
                normalized: list[str] = []
                seen: set[str] = set()
                for value in values:
                    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 60:
                        raise ValueError(f"{field} labels must contain 1-60 characters")
                    label = " ".join(value.split())
                    if label.casefold() not in seen:
                        normalized.append(label)
                        seen.add(label.casefold())
                return normalized

            tags = normalize_labels("tags")
            research_domains = normalize_labels("research_domains")
            source_kind = payload.get("source", "muse_local_dashboard")
            if not isinstance(source_kind, str) or source_kind not in {"chatgpt_daily_inspiration", "muse_local_dashboard", "user_manual"}:
                raise ValueError("source must be chatgpt_daily_inspiration, muse_local_dashboard, or user_manual")
            # T2: no direct write — the capture runs inside a Muse Commander ticket.
            from muse.commander_routes import HANDLER_CAPTURE, submit_and_wait
            fields = {"content": content, "title": title, "allow_external_research": allow_external,
                      "tags": tags, "research_domains": research_domains, "source": source_kind}
            routed = submit_and_wait(
                workspace_root, handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(knowledge_path), "fields": fields},
                title="Capture creator inspiration", objective="记录创作者灵感（待验证假设）",
                request_key=hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
            )
            commander_info = {key: routed.get(key) for key in ("ticket_id", "status", "risk", "receipt_sha256", "gate")}
            if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                self._send(201, {"api_version": 1, "inspiration": routed["output"], "commander": commander_info})
            else:
                self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                           {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code"),
                            "commander": commander_info})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            self._send(503, {"error": "inspiration store unavailable"})
        return
    if parsed.path == "/api/v1/galaxy/route-preview":
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid content length"})
            return
        if length < 1 or length > 2048:
            self._send(413 if length > 2048 else 400, {"error": "request body must be 1-2048 bytes"})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict) or set(payload) != {"goal"}:
                raise ValueError("body accepts goal only")
            goal_val = payload["goal"]
            if not isinstance(goal_val, str) or not goal_val.strip() or len(goal_val.strip()) > 500:
                raise ValueError("goal must contain 1-500 non-whitespace characters")
            from muse.commander_routes import HANDLER_ROUTE_PREVIEW, submit_and_wait
            routed = submit_and_wait(
                workspace_root,
                handler=HANDLER_ROUTE_PREVIEW,
                route_args={
                    "goal": goal_val,
                    "task_db": str(task_path) if task_path else None,
                    "agent_db": str(agent_path) if agent_path else None,
                },
                title="Specialist route preview",
                objective="只读评估专家路由评分（不触发派发）",
                request_key=uuid.uuid4().hex,
            )
            if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                self._send(200, {"api_version": 1, **routed["output"],
                                 "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
            else:
                self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                           {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            self._send(503, {"error": "route preview unavailable"})
        return
    if parsed.path == "/api/v1/metaphysics/yijing":
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid content length"})
            return
        if length < 1 or length > 4096:
            self._send(413 if length > 4096 else 400, {"error": "request body must be 1-4096 bytes"})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            allowed = {"mode", "seed", "line_values", "lower_bits", "upper_bits", "goal", "frameworks"}
            if not isinstance(payload, dict) or set(payload) - allowed:
                raise ValueError("body contains unsupported fields")
            # Pre-validate synchronous input shape so malformed inputs return 400 before creating a ticket.
            run_yijing_inquiry(payload)
            from muse.commander_routes import HANDLER_YIJING, submit_and_wait
            routed = submit_and_wait(
                workspace_root,
                handler=HANDLER_YIJING,
                route_args={"payload": payload},
                title="Symbolic Yijing inquiry",
                objective="执行周易象数结构推演（仅象征假设，非实证）",
                request_key=uuid.uuid4().hex,
            )
            if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
                self._send(200, {"api_version": 1, **routed["output"],
                                 "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
            else:
                self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                           {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send(400, {"error": str(exc)})
        return
    if parsed.path != "/api/v1/feedback":
        self._send(405, {"error": "mutation not allowed"})
        return
    if improvement_path is None:
        self._send(503, {"error": "feedback store is not configured"})
        return
    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
        self._send(415, {"error": "application/json required"})
        return
    try:
        length = int(self.headers.get("Content-Length", "0"))
    except ValueError:
        self._send(400, {"error": "invalid content length"})
        return
    if length < 1:
        self._send(400, {"error": "request body is required"})
        return
    if length > 4096:
        self._send(413, {"error": "request body exceeds 4096 bytes"})
        return
    try:
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("incomplete request body")
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or set(payload) != {"category", "tag", "severity"}:
            raise ValueError("body must contain category, tag and severity only")
        if not isinstance(payload["category"], str) or not isinstance(payload["tag"], str):
            raise ValueError("category and tag must be strings")
        severity = payload["severity"]
        if isinstance(severity, bool) or not isinstance(severity, int) or not 1 <= severity <= 5:
            raise ValueError("severity must be an integer from 1 to 5")
        from muse.improvement import _FEEDBACK_CATEGORIES, _FEEDBACK_TAGS
        if payload["category"] not in _FEEDBACK_CATEGORIES:
            raise ValueError("unsupported feedback category")
        if payload["tag"] not in _FEEDBACK_TAGS:
            raise ValueError("unsupported feedback tag")
        from muse.commander_routes import HANDLER_FEEDBACK, submit_and_wait
        routed = submit_and_wait(
            workspace_root,
            handler=HANDLER_FEEDBACK,
            route_args={
                "improvement_path": str(improvement_path),
                "category": payload["category"],
                "tag": payload["tag"],
                "severity": severity,
            },
            title="Record structured feedback",
            objective="登记白名单结构化使用反馈",
            request_key=uuid.uuid4().hex,
        )
        if routed["status"] == "succeeded" and isinstance(routed.get("output"), dict):
            self._send(201, {"api_version": 1, "feedback": routed["output"],
                             "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
        else:
            self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                       {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")})
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        self._send(400, {"error": str(exc)})
    except (OSError, sqlite3.Error):
        self._send(503, {"error": "feedback store unavailable"})
