"""Video approval/job/timeline GET and fusion/creative-studio POST routes for status_api."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs


def dispatch_video_get(
    handler: Any,
    parsed: Any,
    *,
    task_path: Path,
    workspace_root: Path,
    initiatives_path: Path | None,
    video_jobs_lock: Any,
    video_jobs: dict[str, Any],
    build_initiative_timeline_fn: Callable[..., dict[str, Any] | None],
    record_suppressed_error_fn: Callable[[str, BaseException], Any],
) -> bool:
    """Handle video-approval, video-job, video-recipe-trace, and initiative-timeline GET routes."""
    if parsed.path == "/api/v1/video-approval-requests":
        try:
            limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
            if not 1 <= limit <= 100:
                raise ValueError("limit must be between 1 and 100")
            from muse.task_queue import TaskQueue

            with TaskQueue(task_path) as queue:
                tickets = []
                for kind in ("business_opportunity_video_approval", "creator_initiative_video_approval"):
                    tickets.extend(queue.list_tasks(kind=kind, limit=limit))
                ticket_by_id = {
                    item["id"]: item
                    for item in tickets
                    if isinstance(item, dict) and isinstance(item.get("id"), str)
                }
                execution_by_approval: dict[str, dict[str, Any]] = {}
                for execution_ticket in queue.list_tasks(kind="video_pipeline", limit=200):
                    execution_payload = (
                        execution_ticket.get("payload")
                        if isinstance(execution_ticket.get("payload"), dict)
                        else {}
                    )
                    approval_id = execution_payload.get("approval_task_id")
                    if isinstance(approval_id, str) and approval_id not in execution_by_approval:
                        execution_by_approval[approval_id] = {
                            "execution_ticket_id": execution_ticket.get("id")
                        }
                business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
                if business_path.is_file():
                    from muse.business_opportunities import BusinessOpportunityStore

                    with BusinessOpportunityStore(business_path) as business:
                        rows = business.connection.execute(
                            "SELECT details_json FROM business_opportunity_events "
                            "WHERE event_type='video_attempt_queued' ORDER BY sequence DESC LIMIT 500"
                        ).fetchall()
                    for row in rows:
                        try:
                            details = json.loads(row["details_json"])
                        except (TypeError, json.JSONDecodeError):
                            continue
                        approval_id = (
                            details.get("approval_task_id") if isinstance(details, dict) else None
                        )
                        if isinstance(approval_id, str) and approval_id not in execution_by_approval:
                            execution_by_approval[approval_id] = details
                approval_requests = []
                for ticket in ticket_by_id.values():
                    payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
                    approval_kind = payload.get("kind")
                    if approval_kind not in {
                        "business_opportunity_video_approval",
                        "creator_initiative_video_approval",
                    }:
                        continue
                    approval = (
                        payload.get("_approval") if isinstance(payload.get("_approval"), dict) else {}
                    )
                    queued = execution_by_approval.get(ticket["id"], {})
                    execution_ticket_id = queued.get("execution_ticket_id")
                    execution_ticket = (
                        queue.get(execution_ticket_id)
                        if isinstance(execution_ticket_id, str)
                        else None
                    )
                    approval_requests.append(
                        {
                            "id": ticket["id"],
                            "title": str(ticket.get("title") or "")[:160],
                            "kind": approval_kind,
                            "status": ticket.get("status"),
                            "created_at": ticket.get("created_at"),
                            "updated_at": ticket.get("updated_at"),
                            "opportunity_id": payload.get("opportunity_id"),
                            "initiative_id": payload.get("initiative_id"),
                            "attempt_id": payload.get("attempt_id"),
                            "approval_scope": payload.get("approval_scope"),
                            "approved_by": approval.get("approved_by"),
                            "execution_ticket_id": execution_ticket_id,
                            "execution_status": (
                                execution_ticket.get("status")
                                if isinstance(execution_ticket, dict)
                                else None
                            ),
                            "can_approve": ticket.get("status") == "waiting_approval",
                        }
                    )
                approval_requests.sort(
                    key=lambda item: str(item.get("created_at") or ""), reverse=True
                )
                approval_requests = approval_requests[:limit]
            handler._send(
                200,
                {
                    "api_version": 1,
                    "count": len(approval_requests),
                    "approval_requests": approval_requests,
                },
            )
        except (ValueError, OSError, sqlite3.Error) as exc:
            handler._send(400, {"error": str(exc)[:300]})
        except Exception:
            handler._send(503, {"error": "video approval request list unavailable"})
        return True

    if re.fullmatch(r"/api/v1/video-jobs/(?:[0-9a-f]{32}|biz-[0-9a-f]{32})", parsed.path):
        job_id = parsed.path.rsplit("/", 1)[-1]
        with video_jobs_lock:
            job = video_jobs.get(job_id)
        if job is not None:
            handler._send(200, {"api_version": 1, "job": {**dict(job), "worker_available": True}})
            return True
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(404, {"error": "video job not found"})
            return True
        from muse.initiative_engine import InitiativeStore

        with InitiativeStore(initiatives_path) as attempts_store:
            attempt = attempts_store.get_video_attempt(job_id)
        if attempt is None:
            handler._send(404, {"error": "video job not found"})
            return True
        worker_available = False
        execution_ticket_id = None
        if attempt["status"] in {"queued", "running"}:
            try:
                from muse.task_queue import TaskQueue

                with TaskQueue(task_path) as queue:
                    for execution in queue.list_tasks(kind="video_pipeline", limit=200):
                        execution_payload = (
                            execution.get("payload")
                            if isinstance(execution.get("payload"), dict)
                            else {}
                        )
                        if execution_payload.get("attempt_id") == job_id:
                            execution_ticket_id = execution.get("id")
                            worker_available = execution.get("status") in {"queued", "running"}
                            break
            except Exception as _muse_suppressed:
                record_suppressed_error_fn("status_api.py:2215", _muse_suppressed)
                worker_available = False
        recovered: dict[str, Any] = {
            "id": job_id,
            "status": attempt["status"],
            "worker_available": worker_available,
            "worker_mode": "commander_background" if execution_ticket_id else "none",
            "execution_ticket_id": execution_ticket_id,
        }
        if attempt["status"] == "failed":
            recovered["error"] = (
                "视频任务已失败 · "
                + str(attempt.get("failure_code") or "video.product_job_failed")
                + " · "
                + str(attempt.get("error_type") or "UnknownError")
            )
        elif attempt["status"] == "succeeded":
            recovered["product"] = {
                "initiative_id": attempt.get("product_id"),
                "version_id": attempt.get("version_id"),
                "kind": "video_creator",
            }
        handler._send(200, {"api_version": 1, "job": recovered})
        return True

    if re.fullmatch(r"/api/v1/video-recipe-traces/[A-Za-z0-9_-]{1,64}", parsed.path):
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(503, {"error": "initiative store is not configured"})
            return True
        attempt_id = parsed.path.rsplit("/", 1)[-1]
        from muse.video_recipe_trace import build_video_recipe_trace

        trace = build_video_recipe_trace(
            workspace_root,
            attempt_id,
            initiative_db=initiatives_path,
            task_db=task_path,
        )
        if trace is None:
            handler._send(404, {"error": "video recipe trace not found"})
        else:
            handler._send(200, {"api_version": 1, "trace": trace})
        return True

    if re.fullmatch(r"/api/v1/initiatives/[0-9a-f]{32}/timeline", parsed.path):
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(503, {"error": "initiative store is not configured"})
            return True
        initiative_id = parsed.path.split("/")[-2]
        limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
        timeline = build_initiative_timeline_fn(
            initiatives_path,
            initiative_id,
            limit=limit,
        )
        if timeline is None:
            handler._send(404, {"error": "initiative not found"})
        else:
            handler._send(200, {"api_version": 1, **timeline})
        return True

    return False


def dispatch_fusion_and_studio_post(
    handler: Any,
    parsed: Any,
    *,
    workspace_root: Path,
    capability_path: Path,
    studio_db: Path,
    memory_path: Path | None,
    record_suppressed_error_fn: Callable[[str, BaseException], Any],
) -> bool:
    """Handle skill-fusion and creative-studio authenticated POST routes."""
    if parsed.path == "/api/v1/fusion/submit" or re.fullmatch(
        r"/api/v1/fusion/jobs/[a-f0-9]{32}/(?:approve|rollback)", parsed.path
    ):
        from muse.skill_fusion import FusionError, SkillFusionService

        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if not 1 <= length <= 12 * 1024 * 1024:
                raise ValueError("request body must contain 1-12582912 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            service = SkillFusionService(workspace_root, capability_path)
            if parsed.path == "/api/v1/fusion/submit":
                if set(payload) - {"source_url", "archive_base64", "file_name"}:
                    raise ValueError("unsupported fusion submission fields")
                result = service.submit(
                    source_url=payload.get("source_url"),
                    archive_base64=payload.get("archive_base64"),
                    file_name=payload.get("file_name"),
                )
                handler._send(201, result)
            else:
                operation = parsed.path.rsplit("/", 1)[-1]
                expected_confirmation = (
                    "FUSE-CAPABILITIES" if operation == "approve" else "ROLLBACK-FUSION"
                )
                if set(payload) != {"confirmation"} or payload.get("confirmation") != expected_confirmation:
                    raise ValueError("explicit fusion operation confirmation is required")
                fusion_id = parsed.path.split("/")[-2]
                if operation == "approve":
                    result = service.approve(fusion_id, approved_by="local-user")
                else:
                    result = service.rollback(fusion_id, rolled_back_by="local-user")
                handler._send(200, result)
        except FusionError as exc:
            handler._send(409, {"error": str(exc)})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            handler._send(503, {"error": "fusion storage is unavailable"})
        except Exception:
            handler._send(503, {"error": "fusion operation unavailable"})
        return True

    if parsed.path in {
        "/api/v1/studio/search-media",
        "/api/v1/studio/generate-script",
        "/api/v1/studio/render",
        "/api/v1/studio/philosophy-inject",
    }:
        from muse.commander_routes import HANDLER_STUDIO_ACTION, submit_and_wait
        from muse.creative_studio_api import validate_render_request

        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if not 1 <= length <= 65536:
                raise ValueError("request body must contain 1-65536 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            request = validate_render_request(payload)
            action = parsed.path.rsplit("/", 1)[-1]
            if action == "render":
                if len(request["topic"]) > 160:
                    raise ValueError("topic must contain 1-160 characters for the video factory")
                if request["narration_style"] == "none":
                    raise ValueError("一键成片需要粤语旁白；请选择御姐、可爱或新闻粤语风格")
            routed = submit_and_wait(
                workspace_root,
                handler=HANDLER_STUDIO_ACTION,
                route_args={
                    "studio_db": str(studio_db),
                    "memory_path": str(memory_path) if memory_path is not None else None,
                    "action": action,
                    "request": request,
                },
                title=f"Creative studio {action}",
                objective=f"通过 MuseCommander 审计创意工坊请求 ({action})",
                request_key=uuid.uuid4().hex,
            )
            out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
            cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}
            if routed["status"] == "succeeded" and out.get("ok"):
                body = out.get("data") if isinstance(out.get("data"), dict) else {"result": out.get("data")}
                handler._send(int(out.get("http_status", 200)), {**body, "commander": cmd_meta})
            elif routed["status"] == "succeeded" and out.get("error"):
                handler._send(int(out.get("http_status", 400)), {"error": out["error"], "commander": cmd_meta})
            elif routed.get("gate"):
                handler._send(409, {"error": "commander gate closed", "gate": routed["gate"], "commander": cmd_meta})
            else:
                handler._send(
                    503 if routed["status"] in {"queued", "pending_approval"} else 502,
                    {"error": f"commander ticket {routed['status']}", "commander": cmd_meta},
                )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except Exception as exc:
            record_suppressed_error_fn("status_api.studio_post", exc)
            handler._send(503, {"error": "creative studio operation unavailable"})
        return True

    return False
