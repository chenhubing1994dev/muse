"""Video approval-request and video-products POST routes for Status API.

Extracted from status_api.py to keep StatusHandler.do_POST modular while
preserving identical approval gates, job scheduling, and monkeypatch hooks.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from typing import Any

from muse.error_journal import record_suppressed_error


def handle_video_post_routes(
    self: Any,
    parsed: Any,
    *,
    initiatives_path: Path | None,
    memory_path: Path | None,
    products_path: Path | None,
    task_path: Path | None,
    workspace_root: Path | None,
    video_job_slot: Any,
    video_jobs: dict[str, Any],
    video_jobs_lock: Any,
    run_video_job: Any,
    build_video_commander_planner: Any,
    video_product_builder_cls: Any,
) -> bool:
    """Handle video approval & product POST routes; return True if matched."""
    if parsed.path == "/api/v1/video-approval-requests":
        if initiatives_path is None:
            self._send(503, {"error": "Creator Initiative store is not configured"})
            return True
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return True
        opportunity_id = None
        initiative_id = None
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 16384:
                raise ValueError("request body must contain 1-16384 bytes")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("body must be a JSON object")
            allowed = {
                "request_id", "title", "prompt", "negative_prompt", "aspect_ratio",
                "duration_seconds", "steps", "narration_script", "customer_segment",
                "customer_problem", "proposed_offer", "validation_test", "success_signal",
            }
            if set(payload) - allowed:
                raise ValueError("video approval request contains unsupported fields")
            request_id = payload.get("request_id")
            if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
                raise ValueError("request_id must be a 32-character lowercase UUID hex string")
            title = payload.get("title")
            if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
                raise ValueError("title must contain 1-120 characters")
            prompt = payload.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 1800:
                raise ValueError("prompt must contain 1-1800 characters")
            negative_prompt = payload.get("negative_prompt", "")
            if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
                raise ValueError("negative_prompt must be at most 1000 characters")
            aspect_ratio = payload.get("aspect_ratio", "9:16")
            if aspect_ratio not in {"9:16", "16:9"}:
                raise ValueError("aspect_ratio must be 9:16 or 16:9")
            duration_seconds = payload.get("duration_seconds", 5.0)
            if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not 2 <= duration_seconds <= 5:
                raise ValueError("duration_seconds must be between 2 and 5")
            steps = payload.get("steps", 20)
            if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
                raise ValueError("steps must be between 8 and 30")
            narration_script = payload.get("narration_script", "")
            if not isinstance(narration_script, str) or len(narration_script) > 12000:
                raise ValueError("narration_script must be at most 12000 characters")
            def business_text(name, default, maximum=4000):
                value = payload.get(name, default)
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
                    raise ValueError(f"{name} must contain 1-{maximum} characters")
                return value.strip()
            customer_segment = business_text(
                "customer_segment", "待研究的短视频受众（尚无独立客户访谈）", 500,
            )
            customer_problem = business_text(
                "customer_problem",
                f"待验证：围绕主题“{title.strip()}”的受众需求尚无独立证据。",
            )
            proposed_offer = business_text(
                "proposed_offer",
                f"围绕“{title.strip()}”的内容/服务概念；具体交付与定价待验证。",
            )
            validation_test = business_text(
                "validation_test",
                "先制作一条样片，再向真实目标受众展示并收集观看、点击、咨询或访谈反馈；当前尚未执行。",
            )
            success_signal = business_text(
                "success_signal",
                "获得至少一项可追溯的真实用户需求信号；阈值待预先设定。",
                1000,
            )
            video_brief = {
                "title": title.strip(),
                "prompt": prompt.strip(),
                "negative_prompt": negative_prompt,
                "aspect_ratio": aspect_ratio,
                "duration_seconds": float(duration_seconds),
                "steps": steps,
                "resolution_tier": "wan21_480p_master",
                "scenes": [
                    {
                        "prompt": prompt.strip(),
                        "duration_seconds": float(duration_seconds) / 2,
                    },
                    {
                        "prompt": (
                            prompt.strip()[:1400]
                            + "；第二镜头从另一机位展示同一主题的关键细节与完成状态，保持主体与视觉风格一致。"
                        )[:1800],
                        "duration_seconds": float(duration_seconds) / 2,
                    },
                ],
                "narration": {
                    "enabled": True,
                    "language": "zh-HK",
                    "style": "yujie_canto",
                    "segments": 3,
                    "research_text": narration_script.strip() or prompt.strip(),
                    "inspiration": "以沉稳、知性、自然的香港粤语讲解；不把假设说成已验证事实。",
                    "asr_enabled": True,
                },
            }
            business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
            from muse.business_opportunities import BusinessOpportunityStore
            with BusinessOpportunityStore(business_path) as business:
                opportunity = business.create(
                    idempotency_key=f"video-creation:{request_id}",
                    title=title.strip(),
                    customer_segment=customer_segment,
                    customer_problem=customer_problem,
                    proposed_offer=proposed_offer,
                    validation_test=validation_test,
                    success_signal=success_signal,
                    ratings={
                        "demand_signal": 1, "willingness_to_pay": 1,
                        "delivery_fit": 1, "competition_gap": 1,
                        "repeatability": 1, "risk": 5,
                    },
                    currency="USD",
                    estimated_price_minor=0,
                    estimated_cost_minor=0,
                )
                opportunity_id = opportunity["id"]
                business.add_evidence(
                    opportunity_id,
                    idempotency_key="creator-video-request",
                    evidence_type="creator_observation",
                    epistemic_status="assumption",
                    summary="用户提交了视频主题与创作要求；这不是市场需求、付费意愿、客户见证或收入的证据。",
                )
                promoted = business.promote_to_initiative(
                    opportunity_id,
                    initiative_database=initiatives_path,
                    video_brief=video_brief,
                )
                initiative_id = promoted["initiative"]["id"]
                existing_event = business.connection.execute(
                    "SELECT details_json FROM business_opportunity_events "
                    "WHERE opportunity_id=? AND event_type='video_approval_requested' "
                    "ORDER BY sequence DESC LIMIT 1",
                    (opportunity_id,),
                ).fetchone()
                requested = None
                if existing_event is not None:
                    details = json.loads(existing_event["details_json"])
                    existing_ticket_id = details.get("ticket_id") if isinstance(details, dict) else None
                    if isinstance(existing_ticket_id, str):
                        from muse.task_queue import TaskQueue
                        with TaskQueue(task_path) as queue:
                            existing_ticket = queue.get(existing_ticket_id)
                        if (isinstance(existing_ticket, dict)
                                and existing_ticket.get("payload", {}).get("video_brief") == video_brief):
                            requested = {"ticket": existing_ticket, "initiative_id": initiative_id}
                if requested is None:
                    planner = build_video_commander_planner(memory_path)
                    requested = business.request_video_approval(
                        opportunity_id,
                        initiative_database=initiatives_path,
                        task_database=task_path,
                        commander_planner=planner,
                    )
            ticket = requested["ticket"]
            if ticket.get("status") not in {"waiting_approval", "queued"}:
                raise ValueError("video approval ticket must start in waiting_approval state")
            self._send(202, {
                "api_version": 1,
                "approval_required": True,
                "request_id": request_id,
                "opportunity_id": opportunity_id,
                "initiative_id": initiative_id,
                "evidence_state": opportunity.get("evidence_summary", {}).get("validation_state", "needs_more_evidence"),
                "approval": {
                    "task_id": ticket["id"],
                    "status": ticket["status"],
                    "scope": "one_video_attempt_only",
                },
                "attempt_id": ticket.get("payload", {}).get("attempt_id"),
            })
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
            self._send(400, {"error": str(exc)[:300]})
        except Exception:
            self._send(503, {
                "error": "strict Commander video approval request could not be created",
                "opportunity_id": opportunity_id,
                "initiative_id": initiative_id,
                "approval_ticket_created": False,
                "retry_with_same_request_id": True,
            })
        return True

    approval_match = re.fullmatch(r"/api/v1/video-approval-requests/([0-9a-f]{32})/approve", parsed.path)
    if approval_match:
        task_id = approval_match.group(1)
        if initiatives_path is None:
            self._send(503, {"error": "Creator Initiative store is not configured"})
            return True
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return True
        approval_persisted = False
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 256:
                raise ValueError("approval confirmation body must contain 1-256 bytes")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            confirmation = json.loads(raw.decode("utf-8"))
            if not isinstance(confirmation, dict) or confirmation != {"confirmation": "APPROVE-VIDEO-ONCE"}:
                raise ValueError("explicit APPROVE-VIDEO-ONCE confirmation is required")
            from muse.task_queue import TaskQueue
            with TaskQueue(task_path) as queue:
                ticket = queue.get(task_id)
                if ticket is None:
                    self._send(404, {"error": "video approval ticket not found"})
                    return True
                ticket_payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
                approval_kind = ticket_payload.get("kind")
                if (approval_kind not in {"business_opportunity_video_approval", "creator_initiative_video_approval"}
                        or ticket_payload.get("approval_scope") != "one_video_attempt_only"):
                    self._send(404, {"error": "one-time video approval ticket not found"})
                    return True
                if ticket.get("status") == "waiting_approval":
                    ticket = queue.approve(task_id, approved_by="local-dashboard-user")
                    approval_persisted = True
                elif ticket.get("status") == "queued":
                    approval = ticket_payload.get("_approval")
                    if not isinstance(approval, dict) or not approval.get("approved_by"):
                        self._send(409, {"error": "queued ticket has no persisted human approval"})
                        return True
                    approval_persisted = True
                else:
                    self._send(409, {"error": "video approval ticket is no longer approvable"})
                    return True
                opportunity_id = ticket_payload.get("opportunity_id")
            if approval_kind == "creator_initiative_video_approval":
                from muse.video_factory_intake import queue_approved_video_pipeline
                queued = queue_approved_video_pipeline(workspace_root, task_id)
                attempt_id = queued["attempt_id"]
                execution_ticket_id = queued["execution_task_id"]
            else:
                business_path = workspace_root / "data" / "business" / "opportunities.sqlite3"
                from muse.business_opportunities import BusinessOpportunityStore
                with BusinessOpportunityStore(business_path) as business:
                    queued = business.queue_video_after_approval(
                        opportunity_id,
                        task_id,
                        initiative_database=initiatives_path,
                        task_database=task_path,
                    )
                attempt_id = queued["attempt"]["attempt_id"]
                execution_ticket_id = queued["execution_ticket_id"]
            self._send(202, {
                "api_version": 1,
                "approval_persisted": True,
                "execution_queued": True,
                "attempt_id": attempt_id,
                "execution_ticket_id": execution_ticket_id,
                "gpu_execution": "not_started",
                # B391-R4a: the loopback dashboard has no per-person accounts; the
                # approver is the authenticated local session, recorded honestly.
                "approved_by": "local-dashboard-user",
                "approver_scope": "local_single_user_session",
            })
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, PermissionError, KeyError) as exc:
            self._send(409, {
                "error": str(exc)[:300],
                "approval_persisted": approval_persisted,
                "execution_queued": False,
            })
        except Exception:
            self._send(503, {
                "error": "video approval could not be queued; retry only if approval_persisted is true",
                "approval_persisted": approval_persisted,
                "execution_queued": False,
            })
        return True

    if parsed.path == "/api/v1/video-products":
        if products_path is None:
            self._send(503, {"error": "product store is not configured"})
            return True
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            self._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 8192:
                raise ValueError("request body must contain 1-8192 bytes")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("body must be a JSON object")
            mode = payload.get("mode", "local_assets")
            if mode not in {"local_assets", "prompt_to_video"}:
                raise ValueError("mode must be local_assets or prompt_to_video")
            title = payload.get("title")
            if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
                raise ValueError("title must contain 1-160 characters")
            creator_initiative_id = payload.get("creator_initiative_id")
            evolution_cycle_id = payload.get("evolution_cycle_id")
            if creator_initiative_id is not None and (
                not isinstance(creator_initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", creator_initiative_id)
            ):
                raise ValueError("creator_initiative_id must be a 32-character lowercase UUID hex string")
            if evolution_cycle_id is not None and (
                not isinstance(evolution_cycle_id, str) or not re.fullmatch(r"cycle_[0-9a-f]{32}", evolution_cycle_id)
            ):
                raise ValueError("evolution_cycle_id must be a valid Muse Evolution Cycle ID")
            motion_profile = payload.get("motion_profile", "none")
            if motion_profile not in {"none", "brand_intro_outro", "brand_scene_transitions"}:
                raise ValueError("motion_profile must be none, brand_intro_outro or brand_scene_transitions")
            if payload.get("aspect_ratio", "16:9") not in {"16:9", "9:16", "1:1"}:
                raise ValueError("aspect_ratio must be 16:9, 9:16 or 1:1")
            if mode == "prompt_to_video":
                if motion_profile == "brand_scene_transitions":
                    raise ValueError("brand_scene_transitions is available for multi-scene local assets; AI clip uses brand_intro_outro")
                allowed = {"mode", "title", "prompt", "negative_prompt", "aspect_ratio", "duration_seconds", "steps", "seed", "creator_initiative_id", "evolution_cycle_id", "motion_profile", "recipe_sha256"}
                if set(payload) - allowed or "prompt" not in payload:
                    raise ValueError("AI video body requires title and prompt with only documented generation settings")
                prompt = payload["prompt"]
                negative_prompt = payload.get("negative_prompt", "")
                duration_seconds = payload.get("duration_seconds", 5.0)
                steps = payload.get("steps", 20)
                seed = payload.get("seed")
                if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
                    raise ValueError("prompt must contain 1-2000 characters")
                if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
                    raise ValueError("negative_prompt must be at most 1000 characters")
                if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or not 1 <= duration_seconds <= 5:
                    raise ValueError("duration_seconds must be between 1 and 5")
                if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
                    raise ValueError("steps must be between 8 and 30")
                if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1):
                    raise ValueError("seed must be an unsigned 32-bit integer")
                recipe_sha256 = payload.get("recipe_sha256")
                if recipe_sha256 is None and creator_initiative_id is not None and initiatives_path is not None:
                    from muse.initiative_engine import InitiativeStore
                    with InitiativeStore(initiatives_path) as source_store:
                        source_initiative = source_store.get_by_id(creator_initiative_id)
                    if source_initiative is not None:
                        try:
                            source_concept = json.loads(source_initiative["concept"])
                        except (TypeError, json.JSONDecodeError):
                            source_concept = {}
                        source_brief = source_concept.get("creator_brief") if isinstance(source_concept, dict) else None
                        source_video = source_brief.get("video") if isinstance(source_brief, dict) else None
                        if isinstance(source_video, dict):
                            recipe_sha256 = source_video.get("recipe_sha256")
                if recipe_sha256 is not None and (
                    not isinstance(recipe_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", recipe_sha256)
                ):
                    raise ValueError("creator brief recipe_sha256 must be a lowercase SHA-256 digest")
                payload["recipe_sha256"] = recipe_sha256
                self._send(409, {
                    "code": "video.commander_admission_required",
                    "error": "AI video generation must be submitted through Commander approval and Video Admission",
                    "approval_required": True,
                })
                return True
            else:
                allowed = {"mode", "source", "title", "audio", "audio_mode", "narration_script", "aspect_ratio", "fps", "image_seconds", "encoder", "creator_initiative_id", "evolution_cycle_id", "motion_profile"}
                if set(payload) - allowed or "source" not in payload:
                    raise ValueError("local asset mode requires source and title with only documented optional settings")
                workspace = products_path.parent.parent
                video_product_builder_cls(workspace)._source(payload["source"], payload.get("audio"))
                fps = payload.get("fps", 30)
                if isinstance(fps, bool) or not isinstance(fps, int) or fps not in {24, 25, 30, 50, 60}:
                    raise ValueError("fps must be one of 24, 25, 30, 50 or 60")
                image_seconds = payload.get("image_seconds", 4.0)
                if isinstance(image_seconds, bool) or not isinstance(image_seconds, (int, float)) or not 0.5 <= image_seconds <= 60:
                    raise ValueError("image_seconds must be between 0.5 and 60")
                if payload.get("encoder", "auto") not in {"auto", "amf", "software"}:
                    raise ValueError("encoder must be auto, amf or software")
                if payload.get("audio_mode", "music") not in {"music", "narration"}:
                    raise ValueError("audio_mode must be music or narration")
                narration_script = payload.get("narration_script")
                if narration_script is not None and (
                    not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20000
                ):
                    raise ValueError("narration_script must contain 1-20000 characters")
                if narration_script is not None and payload.get("audio") is not None and payload.get("audio_mode", "music") == "narration":
                    raise ValueError("when narration_script is supplied, an audio file can only be background music")
            if not video_job_slot.acquire(blocking=False):
                self._send(409, {"error": "another video render is already running"})
                return True
            job_id = secrets.token_hex(16)
            now = datetime.now(timezone.utc).isoformat()
            from muse.commander_routes import HANDLER_VIDEO_PRODUCT_ADMIT, submit_and_wait
            try:
                routed = submit_and_wait(
                    workspace_root,
                    handler=HANDLER_VIDEO_PRODUCT_ADMIT,
                    route_args={
                        "initiatives_path": str(initiatives_path),
                        "job_id": job_id,
                        "mode": mode,
                        "initiative_id": creator_initiative_id,
                        "evolution_cycle_id": payload.get("evolution_cycle_id"),
                        "recipe_sha256": payload.get("recipe_sha256"),
                    },
                    title="Admit video product job",
                    objective="通过 MuseCommander 登记并准入视频产品构建任务",
                    request_key=f"video-product:{job_id}",
                )
                if routed["status"] != "succeeded" or not (routed.get("output") or {}).get("ok"):
                    video_job_slot.release()
                    self._send(503 if routed["status"] in {"queued", "pending_approval"} else 502,
                               {"error": f"commander ticket {routed['status']}",
                                "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}})
                    return True
            except Exception:
                video_job_slot.release()
                raise
            cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")}
            with video_jobs_lock:
                if len(video_jobs) >= 50:
                    for old_id in list(video_jobs):
                        if video_jobs[old_id].get("status") in {"succeeded", "failed"}:
                            del video_jobs[old_id]
                            if len(video_jobs) < 40:
                                break
                video_jobs[job_id] = {"id": job_id, "status": "queued", "created_at": now, "updated_at": now}

            thread = Thread(target=run_video_job, args=(job_id, payload), daemon=True, name="MuseVideoProduct")
            try:
                thread.start()
            except RuntimeError:
                video_job_slot.release()
                try:
                    from muse.initiative_engine import InitiativeStore
                    with InitiativeStore(initiatives_path) as attempts_store:
                        attempts_store.fail_video_attempt(
                            job_id, error_type="RuntimeError",
                            failure_code="video.worker_start_failed",
                            initiative_id=creator_initiative_id,
                        )
                except Exception as _muse_suppressed:
                    record_suppressed_error("status_api.py:3621", _muse_suppressed)
                with video_jobs_lock:
                    video_jobs[job_id]["status"] = "failed"
                    video_jobs[job_id]["error"] = "video worker could not start"
                raise
            self._send(202, {"api_version": 1, "job": {"id": job_id, "status": "queued"}, "commander": cmd_meta})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, OSError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception:
            self._send(503, {"error": "video product request unavailable"})
        return True

    return False
