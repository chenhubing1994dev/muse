"""B398 Omega API surface for the Status API (loopback + Bearer + Origin enforced by the caller).

One dispatcher keeps the large ``status_api`` diff tiny. Every handler validates its own input,
returns JSON-serialisable data, and never echoes secrets. Mutating routes require an explicit
confirmation phrase where the action is destructive or safety-relevant.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

MAX_JSON_BYTES = 64 * 1024
MAX_UPLOAD_JSON_BYTES = 12 * 1024 * 1024
UPLOAD_ROUTES = frozenset({"/api/v1/omega/feedback/upload", "/api/v1/omega/quotes/extract"})
OMEGA_PAGES = (
    {"href": "./review-desk.html", "label": "待签名审查台", "icon": "✍"},
    {"href": "./unit-economics.html", "label": "单位经济 · 报价识别", "icon": "¥"},
    {"href": "./consciousness-map.html", "label": "十维意识星图", "icon": "✶"},
    {"href": "./xuanshu-lab.html", "label": "玄枢灵感工坊", "icon": "☯"},
    {"href": "./evolution-lab.html", "label": "自我进化实验室", "icon": "⟳"},
    {"href": "./research-bridge.html", "label": "深度研究 · 反馈回传", "icon": "⌕"},
    {"href": "./video-factory.html", "label": "一键电影级视频工坊", "icon": "🎬"},
    {"href": "./portal.html", "label": "普罗米修斯计划门户", "icon": "∞"},
    {"href": "./os.html", "label": "Super Agent OS 调度中心", "icon": "☯"},
)
_CLAIM = re.compile(r"[a-z0-9][a-z0-9._-]{0,95}\Z")


class OmegaNotFound(LookupError):
    pass


def _paths(workspace: Path) -> dict[str, Path]:
    data = workspace / "data"
    opp = data / "business" / "opportunities.sqlite3"
    if not opp.is_file() and (data / "opportunities.sqlite3").is_file():
        opp = data / "opportunities.sqlite3"
    return {"safety": data / "autonomy" / "safety.sqlite3", "versions": data / "evolution" / "versions.sqlite3",
            "claims": data / "research" / "claims.sqlite3", "feedback": data / "research" / "feedback.sqlite3",
            "memory": data / "memory" / "muse.sqlite3", "kill": workspace / "KILL_SWITCH",
            "opportunities": opp, "leads": data / "leads.sqlite3",
            "ledger": data / "commerce" / "revenue-ledger.sqlite3"}


def max_body_bytes(path: str) -> int:
    return MAX_UPLOAD_JSON_BYTES if path in UPLOAD_ROUTES else MAX_JSON_BYTES


def _b64(value: Any) -> bytes:
    if not isinstance(value, str):
        raise ValueError("content_base64 is required")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("content_base64 is not valid base64") from exc


def _get(path: str, query: str, workspace: Path) -> dict[str, Any]:
    p = _paths(workspace)
    if path == "/api/v1/omega/nav":
        return {"pages": list(OMEGA_PAGES)}
    if path == "/api/v1/omega/consciousness":
        from muse.consciousness_core import read_core_status
        return read_core_status(workspace)
    if path == "/api/v1/omega/safety":
        from muse.autonomy_safety import SafetyController
        with SafetyController(p["safety"], kill_switch_file=p["kill"]) as safety:
            return {"status": safety.status(), "events": safety.events(limit=30)}
    if path == "/api/v1/omega/evolution/versions":
        from muse.evolution_guard import PROTECTED_SURFACES, EvolutionVersionLedger
        with EvolutionVersionLedger(p["versions"], workspace) as ledger:
            return {"versions": ledger.list_versions(), "protected_surfaces": [label for label, _ in PROTECTED_SURFACES]}
    if path == "/api/v1/omega/commerce/summary":
        from muse.business_opportunities import BusinessOpportunityStore
        from muse.lead_intake import LeadStore
        from muse.revenue_ledger import RevenueLedger

        q = parse_qs(query or "")
        currency = str((q.get("currency") or ["USD"])[0]).upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            currency = "USD"
        opp_count = 0
        opp_items: list[dict[str, Any]] = []
        if p["opportunities"].is_file():
            with BusinessOpportunityStore(p["opportunities"]) as ostore:
                opp_count = int(ostore.connection.execute("SELECT COUNT(*) FROM business_opportunities").fetchone()[0])
                rows = ostore.shortlist(limit=6)
                opp_items = [
                    {
                        "id": r.get("id"),
                        "title": str(r.get("title") or "")[:120],
                        "status": r.get("status"),
                        "score": r.get("score"),
                        "validation_state": (r.get("evidence_summary") or {}).get("validation_state"),
                    }
                    for r in rows[:6]
                ]
        lead_count = 0
        if p["leads"].is_file():
            lead_count = LeadStore(p["leads"]).count()
        with RevenueLedger(p["ledger"]) as rledger:
            ledger_summary = rledger.summary(currency=currency)
        from muse.commerce_attribution import (
            read_commercial_attribution_summary,
            reconcile_attribution_with_ledger,
        )
        video_attribution = read_commercial_attribution_summary(
            workspace,
            video_plan_id=str((q.get("video_plan_id") or [""])[0]).strip() or None,
            platform=str((q.get("platform") or [""])[0]).strip() or None,
            campaign_id=str((q.get("campaign_id") or [""])[0]).strip() or None,
            data_origin=str((q.get("data_origin") or [""])[0]).strip() or None,
        )
        ledger_reconciliation = reconcile_attribution_with_ledger(workspace, currency=currency)
        from muse.commerce_adapters import PlatformAdapterRegistry
        platform_adapters = PlatformAdapterRegistry(workspace).summary()
        from muse.commercial_workflows import read_commercial_workflows_summary
        commercial_workflows = read_commercial_workflows_summary(workspace)
        from muse.commercial_autonomy import read_commercial_autonomy_summary
        commercial_autonomy = read_commercial_autonomy_summary(workspace)
        return {
            "commerce": {
                "opportunity_count": opp_count,
                "opportunities": opp_items,
                "consented_leads_count": lead_count,
                "revenue_ledger": ledger_summary,
                "video_attribution": video_attribution,
                "ledger_reconciliation": ledger_reconciliation,
                "platform_adapters": platform_adapters,
                "commercial_workflows": commercial_workflows,
                "commercial_autonomy": commercial_autonomy,
                "honesty_boundary": "settled_revenue_requires_verified_receipt_never_simulated",
            }
        }
    if path == "/api/v1/omega/external-ai/status":
        from muse.external_agents import adapters as load_ext_adapters
        ext = {name: ad.health() for name, ad in load_ext_adapters().items()}
        cmd_db = workspace / "data" / "commander" / "tasks.sqlite3"
        gemini_counts = {"waiting_approval": 0, "queued": 0, "running": 0, "succeeded": 0, "failed": 0, "cancelled": 0}
        if cmd_db.is_file():
            import sqlite3
            con = sqlite3.connect(f"file:{cmd_db.as_posix()}?mode=ro", uri=True, timeout=5)
            try:
                rows = con.execute(
                    "SELECT status, COUNT(*) FROM tasks "
                    "WHERE json_extract(payload_json, '$.adapter') = 'gemini_api_cli' GROUP BY status"
                ).fetchall()
                for st, cnt in rows:
                    if st in gemini_counts:
                        gemini_counts[st] = int(cnt)
            finally:
                con.close()
        return {
            "external_ai": {
                "sole_scheduler": "MuseCommander",
                "competing_schedulers": 0,
                "gemini_cli_tickets": gemini_counts,
                "loopback_gateways": ext,
            }
        }
    if path == "/api/v1/omega/film/status":
        from muse.one_click_video import probe_comfyui_shot_source
        from muse.rust_skill_bridge import rust_health_report

        comfy = probe_comfyui_shot_source(timeout_seconds=1.2)
        rust_core = rust_health_report()
        ocv_root = workspace / "data" / "one_click_video"
        plans: list[dict[str, Any]] = []
        if ocv_root.is_dir():
            plan_dirs = sorted(
                (d for d in ocv_root.iterdir() if d.is_dir() and re.fullmatch(r"vid-[0-9a-f]{12}", d.name)),
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )[:15]
            for d in plan_dirs:
                p_script = d / "plan_script.json"
                if not p_script.is_file():
                    continue
                try:
                    ps = json.loads(p_script.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                comp = {}
                if (d / "compose_video.json").is_file():
                    try:
                        comp = json.loads((d / "compose_video.json").read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        comp = {}
                synth = {}
                if (d / "synthesize_narration.json").is_file():
                    try:
                        synth = json.loads((d / "synthesize_narration.json").read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        synth = {}
                rw_hist: list[dict[str, Any]] = []
                if (d / "single_shot_rework_history.json").is_file():
                    try:
                        rw_hist = json.loads((d / "single_shot_rework_history.json").read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        rw_hist = []
                latest_rw = rw_hist[-1] if rw_hist else None
                plans.append({
                    "plan_id": d.name,
                    "topic": str(ps.get("topic") or "")[:120],
                    "platform": ps.get("platform"),
                    "language": ps.get("language"),
                    "scene_ids": [str(s.get("id")) for s in (ps.get("scenes") or []) if isinstance(s, dict)],
                    "has_final_mp4": (d / "final.mp4").is_file(),
                    "audio_mix_mode": comp.get("audio_mix_mode"),
                    "total_frames": synth.get("total_frames"),
                    "single_shot_rework_count": len(rw_hist),
                    "latest_rework": (
                        {
                            "version": latest_rw.get("version"),
                            "scene_id": latest_rw.get("scene_id"),
                            "shot_source_used": latest_rw.get("shot_source_used"),
                            "new_final_name": f"rework_v{latest_rw.get('version')}/final_v{latest_rw.get('version')}.mp4",
                            "new_final_sha256": latest_rw.get("new_final_sha256"),
                            "original_final_sha256": latest_rw.get("original_final_sha256"),
                            "full_decode_rc": latest_rw.get("full_decode_rc"),
                            "created_at": latest_rw.get("created_at"),
                        }
                        if isinstance(latest_rw, dict)
                        else None
                    ),
                })
        return {
            "film_status": {
                "sole_scheduler": "MuseCommander",
                "comfyui": comfy,
                "rust_skill_core": {
                    "ok": bool(rust_core.get("ok")),
                    "available": bool(rust_core.get("available")),
                    "skills": [s.get("id") for s in (rust_core.get("skills") or []) if isinstance(s, dict)],
                },
                "plans": plans,
            }
        }
    match = re.fullmatch(r"/api/v1/omega/claims/([a-z0-9][a-z0-9._-]{0,95})", path)
    if match:
        from muse.feedback_bridge import FeedbackBridge
        from muse.research_closed_loop import ClaimDossierStore
        with ClaimDossierStore(p["claims"]) as claims:
            dossier = claims.latest(match.group(1))
            if dossier is None:
                raise OmegaNotFound("claim not found")
            with FeedbackBridge(p["feedback"], claims) as bridge:
                return {"dossier": dossier, "feedback": bridge.list_for_claim(match.group(1))}
    raise OmegaNotFound("unknown omega route")


def _post(path: str, payload: dict[str, Any], workspace: Path) -> tuple[int, dict[str, Any]]:
    p = _paths(workspace)
    if path == "/api/v1/omega/safety/control":
        from muse.autonomy_safety import KILL_RESET_PHRASE, SafetyController
        action = payload.get("action")
        with SafetyController(p["safety"], kill_switch_file=p["kill"]) as safety:
            if action == "pause":
                return 200, {"status": safety.pause(actor="dashboard", reason=str(payload.get("reason", ""))[:200])}
            if action == "resume":
                return 200, {"status": safety.resume(actor="dashboard")}
            if action == "kill":
                if payload.get("confirmation") != "KILL-SWITCH":
                    raise ValueError("explicit KILL-SWITCH confirmation required")
                return 200, {"status": safety.engage_kill_switch(actor="dashboard", reason=str(payload.get("reason", "")))}
            if action == "reset":
                return 200, {"status": safety.reset_kill_switch(actor="dashboard", confirmation=payload.get("confirmation", ""))}
        raise ValueError(f"action must be pause/resume/kill/reset ({KILL_RESET_PHRASE} for reset)")
    if path == "/api/v1/omega/evolution/rollback":
        from muse.evolution_guard import EvolutionVersionLedger
        version = payload.get("version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ValueError("version must be a positive integer")
        if payload.get("confirmation") != f"ROLLBACK-{version}":
            raise ValueError(f"explicit ROLLBACK-{version} confirmation required")
        # C5: rolling back rewrites project files → high-risk Commander ticket; a user:/human: approval in
        # the Commander panel runs it. The confirmation phrase alone no longer touches files.
        from muse.commander_routes import HANDLER_ROLLBACK, submit_and_wait
        routed = submit_and_wait(workspace, handler=HANDLER_ROLLBACK, route_args={"version": version, "workspace": str(workspace)},
                                 title=f"Evolution rollback v{version}", objective=f"回滚进化版本 {version}（改写项目文件）",
                                 request_key=f"rollback:{version}", risk_override="high")
        return 202, {"result": {"status": routed["status"], "version": version},
                     "commander": {k: routed.get(k) for k in ("ticket_id", "status", "risk")}}
    if path == "/api/v1/omega/xuanshu/fuse":
        from muse.xuanshu_fusion import fuse
        from muse.xuanshu_symbolic_fallback import today_in_shanghai
        # External chart engines are optional; the stdlib symbolic fallback keeps the lab usable everywhere.
        return 200, {"result": fuse(str(payload.get("question", "")), seed=str(payload.get("seed", "")),
                                    symbolic_fallback=True, moment=today_in_shanghai())}
    if path == "/api/v1/omega/feedback/upload":
        import uuid as _uuid
        from muse.commander_routes import HANDLER_OMEGA_FEEDBACK_UPLOAD, submit_and_wait

        req_key = str(payload.get("idempotency_key") or _uuid.uuid4().hex)[:64]
        routed = submit_and_wait(
            workspace,
            handler=HANDLER_OMEGA_FEEDBACK_UPLOAD,
            route_args={"payload": payload},
            title="Omega feedback upload",
            objective="通过 MuseCommander 登记 Omega 反馈回传文件",
            request_key=f"omega-fb:{req_key}",
        )
        out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
        if routed["status"] == "queued" and routed.get("gate"):
            raise PermissionError(f"commander kill switch engaged ({routed.get('gate')})")
        if routed["status"] != "succeeded" or not out.get("ok"):
            raise ValueError(str(routed.get("detail") or routed.get("error_code") or f"commander ticket {routed['status']}"))
        cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256", "replayed")}
        return int(out.get("http_status", 201)), {"result": out["result"], "commander": cmd_meta}
    if path == "/api/v1/omega/research/investigate":
        import uuid as _uuid
        from muse.commander_routes import HANDLER_OMEGA_RESEARCH_INVESTIGATE, submit_and_wait

        # Validate input shape upfront for crisp 400 errors before ticket creation
        for _k in ("support_sources", "counter_sources"):
            _items = payload.get(_k) or []
            if not isinstance(_items, list) or len(_items) > 40:
                raise ValueError(f"{_k} must be a list of at most 40 sources")
            for _item in _items:
                if not isinstance(_item, dict) or not str(_item.get("url", "")).startswith(("https://", "http://")):
                    raise ValueError("each source needs an http(s) url")
        req_key = str(payload.get("idempotency_key") or _uuid.uuid4().hex)[:64]
        routed = submit_and_wait(
            workspace,
            handler=HANDLER_OMEGA_RESEARCH_INVESTIGATE,
            route_args={"payload": payload},
            title="Omega research investigate",
            objective="通过 MuseCommander 执行深度研究并持久化主张档案",
            request_key=f"omega-inv:{req_key}",
        )
        out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
        if routed["status"] == "queued" and routed.get("gate"):
            raise PermissionError(f"commander kill switch engaged ({routed.get('gate')})")
        if routed["status"] != "succeeded" or not out.get("ok"):
            raise ValueError(str(routed.get("detail") or routed.get("error_code") or f"commander ticket {routed['status']}"))
        cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256", "replayed")}
        return int(out.get("http_status", 201)), {"dossier": out["dossier"], "commander": cmd_meta}
    if path == "/api/v1/omega/unit-economics/simulate":
        from muse.unit_economics import simulate
        return 200, {"simulation": simulate(payload.get("hypothesis") or {})}
    if path == "/api/v1/omega/quotes/extract":
        from muse.quote_ingest import extract_csv, extract_pdf_text, extract_xlsx
        name = str(payload.get("filename", ""))
        if not re.fullmatch(r"[\w\u4e00-\u9fff .()-]{1,120}\.(csv|xlsx|pdf)", name, re.I):
            raise ValueError("filename must be a plain .csv/.xlsx/.pdf name")
        data = _b64(payload.get("content_base64"))
        extractor = {"csv": extract_csv, "xlsx": extract_xlsx, "pdf": extract_pdf_text}[name.rsplit(".", 1)[1].casefold()]
        return 200, {"extraction": extractor(data, name)}
    if path == "/api/v1/omega/film/plan":
        from muse.cinematic_factory import CinematicFactory, request_from_payload
        return 200, {"manifest": CinematicFactory().plan(request_from_payload(payload))}
    if path == "/api/v1/omega/film/retention":
        import uuid as _uuid
        from muse.commander_routes import HANDLER_OMEGA_FILM_RETENTION, submit_and_wait

        csv_text = payload.get("csv_text")
        if not isinstance(csv_text, str) or len(csv_text) > 2 * 1024 * 1024:
            raise ValueError("csv_text must be at most 2 MiB")
        req_key = str(payload.get("idempotency_key") or _uuid.uuid4().hex)[:64]
        routed = submit_and_wait(
            workspace,
            handler=HANDLER_OMEGA_FILM_RETENTION,
            route_args={"payload": payload},
            title="Omega film retention import",
            objective="通过 MuseCommander 导入视频留存曲线并生成 Agent-Track 候选",
            request_key=f"omega-ret:{req_key}",
        )
        out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
        if routed["status"] == "queued" and routed.get("gate"):
            raise PermissionError(f"commander kill switch engaged ({routed.get('gate')})")
        if routed["status"] != "succeeded" or not out.get("ok"):
            raise ValueError(str(routed.get("detail") or routed.get("error_code") or f"commander ticket {routed['status']}"))
        cmd_meta = {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256", "replayed")}
        return int(out.get("http_status", 201)), {
            "curve": out["curve"],
            "agent_track_candidates": out["agent_track_candidates"],
            "commander": cmd_meta,
        }
    if path == "/api/v1/omega/film/rework-shot":
        from muse.one_click_video import rework_single_shot_via_commander

        if payload.get("confirmation") != "REWORK-SINGLE-SHOT":
            raise PermissionError("confirmation phrase REWORK-SINGLE-SHOT is required")
        approved_by = str(payload.get("approved_by") or "").strip()
        if not re.fullmatch(r"(user|human):[A-Za-z0-9_.-]{1,64}", approved_by):
            raise PermissionError("approved_by must be a named human identity (user:<name> or human:<name>)")
        plan_id = str(payload.get("plan_id") or "").strip()
        if not re.fullmatch(r"vid-[0-9a-f]{12}", plan_id):
            raise ValueError("plan_id must match vid-<12 lowercase hex>")
        scene_id = str(payload.get("scene_id") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", scene_id):
            raise ValueError("scene_id must be 1..64 safe identifier characters")
        shot_source = str(payload.get("shot_source") or "pil").strip().lower()
        if shot_source not in {"pil", "comfyui", "auto"}:
            raise ValueError("shot_source must be pil, comfyui, or auto")
        raw_frames = payload.get("wan21_num_frames", 1)
        if isinstance(raw_frames, bool) or not isinstance(raw_frames, int) or not 1 <= raw_frames <= 33:
            raise ValueError("wan21_num_frames must be an integer between 1 and 33")
        revision_reason = str(payload.get("revision_reason") or "").strip()[:300]
        if not revision_reason:
            raise ValueError("revision_reason is required")
        revision_prompt_raw = payload.get("revision_prompt")
        revision_prompt = (
            str(revision_prompt_raw).strip()[:600]
            if isinstance(revision_prompt_raw, str) and revision_prompt_raw.strip()
            else None
        )
        out = rework_single_shot_via_commander(
            workspace,
            plan_id,
            scene_id=scene_id,
            revision_reason=revision_reason,
            revision_prompt=revision_prompt,
            shot_source=shot_source,
            wan21_num_frames=raw_frames,
            approved_by=approved_by,
        )
        rec = out.get("record") if isinstance(out.get("record"), dict) else None
        sanitized = {
            "ok": bool(out.get("ok")),
            "plan_id": out.get("plan_id"),
            "rework_plan_id": out.get("rework_plan_id"),
            "status": "succeeded" if out.get("ok") else out.get("status", "failed"),
            "original_final_preserved": bool(
                rec.get("original_final_sha256") if rec else out.get("original_final_preserved")
            ),
            "record": (
                {
                    "version": rec.get("version"),
                    "scene_id": rec.get("scene_id"),
                    "shot_source_used": rec.get("shot_source_used"),
                    "regenerated_scenes": rec.get("regenerated_scenes"),
                    "untouched_scene_sha256": rec.get("untouched_scene_sha256"),
                    "original_final_sha256": rec.get("original_final_sha256"),
                    "new_final_name": f"rework_v{rec.get('version')}/final_v{rec.get('version')}.mp4",
                    "new_final_sha256": rec.get("new_final_sha256"),
                    "full_decode_rc": rec.get("full_decode_rc"),
                    "duration_seconds": rec.get("duration_seconds"),
                    "created_at": rec.get("created_at"),
                }
                if rec
                else None
            ),
        }
        return (200 if sanitized["ok"] else 409), {"rework": sanitized}
    raise OmegaNotFound("unknown omega route")


def handle_omega(method: str, path: str, query: str, body: bytes, workspace: str | Path) -> tuple[int, dict[str, Any]]:
    """Return ``(http_status, json_body)``; never raises."""
    root = Path(workspace)
    try:
        if method == "GET":
            parse_qs(query or "")
            return 200, {"api_version": 1, **_get(path, query, root)}
        if method == "POST":
            if len(body) > max_body_bytes(path):
                return 413, {"error": "request body too large"}
            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return 400, {"error": "request body must be UTF-8 JSON"}
            if not isinstance(payload, dict):
                return 400, {"error": "request body must be a JSON object"}
            status, result = _post(path, payload, root)
            return status, {"api_version": 1, **result}
        return 405, {"error": "method not allowed"}
    except OmegaNotFound as exc:
        return 404, {"error": str(exc)}
    except PermissionError as exc:
        return 409, {"error": str(exc)[:300]}
    except (ValueError, TypeError, KeyError) as exc:
        return 400, {"error": str(exc)[:300]}
    except Exception as exc:
        return 503, {"error": f"omega operation unavailable ({type(exc).__name__})"}
