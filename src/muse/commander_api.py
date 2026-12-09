"""HTTP surface for Muse Commander, mounted inside status_api's authenticated handler.

Routes (loopback + Bearer + Origin are enforced by status_api before dispatch here):
  GET  /api/v1/commander/status      task counts, safety state, receipt-chain verdict
  GET  /api/v1/commander/approvals   tickets waiting for a human decision
  GET  /api/v1/commander/capacity    observed host capacity (unknown stays unknown)
  GET  /api/v1/commander/adapters    four-state adapter health
  GET  /api/v1/commander/fleet       expert fleet executor bindings
  POST /api/v1/commander/approve     {"task_id", "approved_by": "user:…", "confirmation": "APPROVE"}
  POST /api/v1/commander/cancel      {"task_id", "by": "user:…"}
  POST /api/v1/commander/kill        {"actor": "user:…", "reason", "confirmation": "KILL"}
"""
from __future__ import annotations

from collections.abc import Iterator
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

MAX_BODY = 65536
PREFIX = "/api/v1/commander/"
_TASK_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_MAX_VIDEO_PRODUCE_TASKS = 64


class _VideoProduceTaskState:
    """Thread-safe in-memory progress & SSE event log for a MuseCommander video-produce run."""

    def __init__(self, task_id: str, meta: dict[str, Any] | None = None) -> None:
        now = time.time()
        self.task_id = task_id
        self.plan_id = task_id
        self.meta: dict[str, Any] = dict(meta or {})
        self.status: str = "queued"
        self.stage: str = "queued"
        self.percent: int = 0
        self.message: str = "已提交至 MuseCommander 任务队列"
        self.elapsed_seconds: float = 0.0
        self.cache_hit: bool = False
        self.events: list[dict[str, Any]] = []
        self.production: dict[str, Any] | None = None
        self.error: str | None = None
        self.created_at: float = now
        self.updated_at: float = now
        self.started_mono: float = time.monotonic()
        self._lock = threading.Lock()
        self.cond = threading.Condition(self._lock)
        self._seq: int = 0

    def append_event(self, payload: dict[str, Any], *, event_type: str = "progress") -> dict[str, Any]:
        with self.cond:
            self._seq += 1
            elapsed = payload.get("elapsed_seconds")
            if not isinstance(elapsed, (int, float)):
                elapsed = round(max(0.0, time.monotonic() - self.started_mono), 3)
            pct = payload.get("percent", self.percent)
            pct_int = int(max(0, min(100, round(float(pct)))))
            stage = str(payload.get("stage") or self.stage)
            msg = str(payload.get("message") or "")
            hit = bool(payload.get("cache_hit", False))
            data: dict[str, Any] = {
                **payload,
                "task_id": self.task_id,
                "plan_id": self.plan_id,
                "stage": stage,
                "percent": pct_int,
                "message": msg,
                "elapsed_seconds": round(float(elapsed), 3),
                "cache_hit": hit,
            }
            record = {"id": self._seq, "event": event_type, "data": data}
            self.events.append(record)
            self.stage = stage
            self.percent = pct_int
            self.message = msg
            self.elapsed_seconds = round(float(elapsed), 3)
            self.cache_hit = hit
            if event_type == "done":
                self.status = "done"
                if isinstance(payload.get("production"), dict):
                    self.production = payload["production"]
            elif event_type == "error":
                self.status = "error"
                self.error = str(payload.get("error") or msg or "video production failed")
                if isinstance(payload.get("production"), dict):
                    self.production = payload["production"]
            else:
                if self.status == "queued":
                    self.status = "running"
            self.updated_at = time.time()
            self.cond.notify_all()
            return record

    def snapshot(self) -> dict[str, Any]:
        with self.cond:
            return {
                "task_id": self.task_id,
                "plan_id": self.plan_id,
                "status": self.status,
                "stage": self.stage,
                "percent": self.percent,
                "message": self.message,
                "elapsed_seconds": self.elapsed_seconds,
                "cache_hit": self.cache_hit,
                "events": [
                    {"id": ev["id"], "event": ev["event"], **ev["data"]}
                    for ev in self.events
                ],
                "production": self.production,
                "error": self.error,
                "sole_scheduler": "MuseCommander",
            }


_VIDEO_PRODUCE_LOCK = threading.Lock()
_VIDEO_PRODUCE_TASKS: dict[str, _VideoProduceTaskState] = {}


def _prune_video_produce_tasks_locked() -> None:
    if len(_VIDEO_PRODUCE_TASKS) <= _MAX_VIDEO_PRODUCE_TASKS:
        return
    ordered = sorted(_VIDEO_PRODUCE_TASKS.items(), key=lambda kv: kv[1].updated_at)
    for tid, st in ordered:
        if len(_VIDEO_PRODUCE_TASKS) <= _MAX_VIDEO_PRODUCE_TASKS:
            break
        if st.status in {"done", "error"}:
            _VIDEO_PRODUCE_TASKS.pop(tid, None)


def register_video_produce_task(task_id: str, *, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    if not _TASK_ID_RE.fullmatch(task_id):
        raise ValueError("invalid task_id")
    state = _VideoProduceTaskState(task_id, meta=meta)
    with _VIDEO_PRODUCE_LOCK:
        _VIDEO_PRODUCE_TASKS[task_id] = state
        _prune_video_produce_tasks_locked()
    return state.snapshot()


def _get_video_produce_state_obj(task_id: str) -> _VideoProduceTaskState | None:
    if not _TASK_ID_RE.fullmatch(task_id):
        return None
    with _VIDEO_PRODUCE_LOCK:
        return _VIDEO_PRODUCE_TASKS.get(task_id)


def append_video_produce_event(
    task_id: str,
    payload: dict[str, Any],
    *,
    event_type: str = "progress",
) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        return None
    return state.append_event(payload, event_type=event_type)


def complete_video_produce_task(
    task_id: str,
    *,
    ok: bool,
    production: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        return None
    elapsed = round(max(0.0, time.monotonic() - state.started_mono), 3)
    if ok:
        return state.append_event(
            {
                "stage": "verify_and_done",
                "percent": 100,
                "message": "一次成片完成并通过校验",
                "elapsed_seconds": elapsed,
                "cache_hit": state.cache_hit,
                "production": production or {},
            },
            event_type="done",
        )
    return state.append_event(
        {
            "stage": state.stage or "error",
            "percent": state.percent,
            "message": str(error or "video production failed"),
            "elapsed_seconds": elapsed,
            "cache_hit": False,
            "error": str(error or "video production failed"),
            **({"production": production} if production is not None else {}),
        },
        event_type="error",
    )


def get_video_produce_task_state(task_id: str) -> dict[str, Any] | None:
    state = _get_video_produce_state_obj(task_id)
    return state.snapshot() if state is not None else None


def format_sse_frame(event_id: int, event_name: str, data: dict[str, Any]) -> str:
    payload_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"id: {event_id}\nevent: {event_name}\ndata: {payload_json}\n\n"


def iter_video_produce_sse_frames(
    task_id: str,
    *,
    last_event_id: int = 0,
    heartbeat_interval: float = 5.0,
    max_duration: float = 300.0,
) -> Iterator[bytes]:
    """Yield UTF-8 SSE frames for a video-produce task with Last-Event-ID resume & heartbeats."""
    state = _get_video_produce_state_obj(task_id)
    if state is None:
        raise KeyError(task_id)

    cursor = max(0, int(last_event_id))
    hb = max(0.05, float(heartbeat_interval))
    deadline = time.monotonic() + max(0.5, float(max_duration))

    while True:
        with state.cond:
            pending = [ev for ev in state.events if ev["id"] > cursor]
            is_terminal = state.status in {"done", "error"}
            if not pending and not is_terminal:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                state.cond.wait(timeout=min(hb, remaining))
                pending = [ev for ev in state.events if ev["id"] > cursor]
                is_terminal = state.status in {"done", "error"}

        if pending:
            terminal_sent = False
            for ev in pending:
                yield format_sse_frame(ev["id"], ev["event"], ev["data"]).encode("utf-8")
                cursor = ev["id"]
                if ev["event"] in {"done", "error"}:
                    terminal_sent = True
            if terminal_sent:
                return
        elif is_terminal:
            return
        else:
            if time.monotonic() >= deadline:
                return
            yield b": keep-alive\n\n"


def _build_video_produce_http_payload(
    outcome: dict[str, Any],
    *,
    topic: str,
    platform: str,
    language: str,
    template_id: str | None,
    shot_source: str,
    color_grade: str | None,
    camera_easing: str,
    burn_ass_subtitles: bool,
) -> tuple[int, dict[str, Any]]:
    plan_id = str(outcome.get("plan_id") or "")
    if not outcome.get("ok"):
        step_errors = outcome.get("errors") or {}
        first_err = next(iter(step_errors.values()), "")
        return 422, {
            "api_version": 1,
            "error": first_err or f"video production failed at steps: {', '.join(outcome.get('failed_steps') or [])}",
            "production": {
                "ok": False,
                "plan_id": plan_id,
                "failed_steps": outcome.get("failed_steps") or [],
                "errors": step_errors,
                "statuses": outcome.get("statuses") or {},
            },
        }
    prod = outcome.get("product") or {}
    qa = outcome.get("qa") or {}
    qa_meta = qa.get("metadata") or {}
    duration_s = qa.get("duration_seconds") if qa.get("duration_seconds") is not None else qa_meta.get("duration_seconds")
    files_sha = prod.get("files_sha256") or {}
    return 201, {
        "api_version": 1,
        "production": {
            "ok": True,
            "plan_id": plan_id,
            "initiative_id": prod.get("initiative_id"),
            "version_id": prod.get("version_id"),
            "topic": topic,
            "platform": platform,
            "language": language,
            "template_id": template_id,
            "shot_source": shot_source,
            "color_grade": color_grade,
            "camera_easing": camera_easing,
            "burn_ass_subtitles": burn_ass_subtitles,
            "statuses": outcome.get("statuses") or {},
            "qa_passed": bool(qa.get("passed")),
            "duration_seconds": duration_s,
            "width": qa.get("width") or qa_meta.get("width"),
            "height": qa.get("height") or qa_meta.get("height"),
            "fps": qa.get("fps") or qa_meta.get("fps"),
            "audio_lufs": (qa.get("audio_quality") or {}).get("integrated_lufs"),
            "video_bytes": prod.get("video_bytes"),
            "zip_bytes": prod.get("zip_bytes"),
            "video_sha256": files_sha.get("video.mp4"),
            "zip_sha256": files_sha.get("product.zip"),
            "scene_sources": prod.get("scene_sources") or [],
            "dashboard_routes": prod.get("dashboard_routes") or {},
            "preview_url": f"/api/v1/commander/video-media?plan_id={plan_id}&version=0",
            "download_url": f"/api/v1/commander/video-media?plan_id={plan_id}&version=0&download=1",
        },
    }


def commander_root(workspace_root: str | Path) -> Path:
    # Single resolver shared with commander_routes / commander_gate (honours MUSE_COMMANDER_ROOT).
    from muse.commander_gate import commander_root as shared_root
    return shared_root(workspace_root)


def _super_agent_overview(workspace_root: Path, commander_root: Path) -> dict[str, Any]:
    """Read-only global Super Agent overview grounded solely in live authoritative stores."""
    import sqlite3
    from muse.autoresearch_runner import list_autoresearch_experiments
    from muse.commerce_attribution import read_commercial_attribution_summary
    from muse.muse_commander import MuseCommander, unified_queue_snapshot
    from muse.one_click_video import read_video_generation_telemetry
    from muse.task_store_governance import audit_task_store_consistency

    ws = Path(workspace_root).resolve()
    with MuseCommander(commander_root) as commander:
        cmd_status = commander.status()
        uq = unified_queue_snapshot(ws, commander_db=commander.task_db)
        qc = audit_task_store_consistency(ws, commander_db=commander.task_db)
        pending_signed = _pending_signed_reviews_summary(ws, commander_db=commander.task_db)

    # Research Wiki (only open when DB already exists; never creates DB)
    wiki_summary = {"available": False, "claims_count": 0, "knowledge_gaps_count": 0, "contested_claims_count": 0}
    wiki_db = ws / "data" / "research" / "knowledge.sqlite3"
    if wiki_db.is_file():
        from muse.research_wiki import ResearchWiki
        with ResearchWiki(wiki_db) as wiki:
            claims = wiki.knowledge.list_nodes(node_type="claim", limit=500)
            contested = sum(
                1 for c in claims if (wiki.evidence_split(c).get("refuting_raw") or 0) > 0
            )
            gaps = wiki.detect_knowledge_gaps(limit=50)
            wiki_summary = {
                "available": True,
                "claims_count": len(claims),
                "knowledge_gaps_count": len(gaps.get("prioritized_next_topics") or []),
                "contested_claims_count": contested,
            }

    # PhilosophyStore (strictly read-only; never creates DB)
    phil_summary = {"available": False, "experiences_count": 0}
    phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
    if phil_db.is_file():
        con = sqlite3.connect(f"file:{phil_db.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            cnt = int(con.execute("SELECT COUNT(*) FROM philosophy_experiences").fetchone()[0])
            phil_summary = {"available": True, "experiences_count": cnt}
        except sqlite3.Error as exc:
            from muse.error_journal import record_suppressed_error
            record_suppressed_error("commander_api.super_agent_overview.philosophy_ro", exc)
        finally:
            con.close()

    # Autoresearch experiments
    exps = list_autoresearch_experiments(ws, limit=50)
    ar_summary = {
        "total_experiments": len(exps),
        "waiting_approval": sum(1 for e in exps if e.get("status") == "waiting_approval"),
        "kept_count": sum(1 for e in exps if e.get("decision") == "keep"),
        "promoted_count": sum(1 for e in exps if e.get("promotion_status") in {"promoted", "implemented"}),
    }

    # Video Factory telemetry (path-redacted)
    vt = read_video_generation_telemetry(ws, limit=10)
    vf_summary = {
        "comfyui_online": bool((vt.get("comfyui") or {}).get("online")),
        "gpu_model": (vt.get("gpu") or {}).get("gpu_model"),
        "vram_free_gib": (vt.get("gpu") or {}).get("vram_free_gib"),
        "vram_total_gib": (vt.get("gpu") or {}).get("vram_total_gib"),
        "recommended_tier": (vt.get("gpu") or {}).get("recommended_tier"),
        "video_runs_count": len(vt.get("video_runs") or []),
        "rework_versions_total": sum(len(r.get("rework_versions") or []) for r in (vt.get("video_runs") or [])),
    }

    # Commerce attribution summary
    commerce_summary = read_commercial_attribution_summary(ws)

    # Derived alerts (only from live signals)
    alerts: list[dict[str, str]] = []
    safety_mode = str((cmd_status.get("safety") or {}).get("mode") or "unknown")
    if safety_mode == "killed":
        alerts.append({"severity": "critical", "code": "kill_switch_active", "message": "Commander Kill Switch 已触发"})
    if not vf_summary["comfyui_online"]:
        alerts.append({"severity": "warn", "code": "comfyui_offline", "message": "ComfyUI :8188 离线，多帧扩散待手动启动"})
    counts = uq.get("counts") or {}
    if int(counts.get("waiting_approval", 0)) > 0:
        alerts.append({"severity": "info", "code": "approvals_pending", "message": f"有 {counts['waiting_approval']} 项任务等待人工审批"})
    if int(counts.get("failed", 0)) > 0:
        alerts.append({"severity": "warn", "code": "tasks_failed", "message": f"TaskQueue 中存在 {counts['failed']} 项失败任务"})

    return {
        "sole_scheduler": "MuseCommander",
        "commander": {
            "safety": cmd_status.get("safety"),
            "unified_queue": uq,
            "queue_consistency_verdict": qc.get("verdict"),
            "pending_signed_reviews_count": pending_signed.get("count", 0),
        },
        "research_wiki": wiki_summary,
        "autoresearch": ar_summary,
        "philosophy_store": phil_summary,
        "video_factory": vf_summary,
        "commerce": {
            "attributed_video_count": commerce_summary["attributed_video_count"],
            "attributed_leads_count": commerce_summary["attributed_leads_count"],
            "settled_net_minor": commerce_summary["settled_net_minor"],
            "revenue_by_state_minor": commerce_summary["revenue_by_state_minor"],
        },
        "alerts": alerts,
    }


def _approvals(root: Path) -> list[dict[str, Any]]:
    db = root / "tasks.sqlite3"
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        rows = con.execute("SELECT id, title, payload_json, created_at FROM tasks WHERE status='waiting_approval' "
                           "ORDER BY created_at LIMIT 200").fetchall()
    finally:
        con.close()
    out = []
    for task_id, title, payload_json, created_at in rows:
        payload = json.loads(payload_json or "{}")
        out.append({"task_id": task_id, "title": title, "created_at": created_at,
                    "risk": payload.get("risk"), "risk_reasons": payload.get("risk_reasons", []),
                    "plan_id": payload.get("plan_id"), "goal": payload.get("goal")})
    return out


def _pending_signed_reviews_summary(workspace_root: str | Path, *, commander_db: Path, limit: int = 25) -> dict[str, Any]:
    """Read-only deduplicated scan for tickets parked at `_signed_review.status == 'pending'`."""
    from muse.error_journal import record_suppressed_error

    ws = Path(workspace_root).resolve()
    cmd_path = commander_db.resolve()
    rt_path = (ws / "data" / "tasks" / "muse.sqlite3").resolve()
    dbs: list[tuple[str, Path]] = [("commander", cmd_path)]
    if rt_path != cmd_path:
        dbs.append(("runtime", rt_path))

    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for store_name, db_path in dbs:
        if not db_path.is_file():
            continue
        try:
            con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=5)
            try:
                con.execute("PRAGMA query_only=ON")
                has_tasks = con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks'"
                ).fetchone()
                if not has_tasks:
                    continue
                rows = con.execute(
                    "SELECT id, title, payload_json, updated_at FROM tasks "
                    "WHERE status='waiting_approval' AND instr(payload_json, '\"_signed_review\"') > 0 "
                    "ORDER BY updated_at, id LIMIT ?",
                    (max(1, min(200, int(limit))),),
                ).fetchall()
            finally:
                con.close()
        except sqlite3.Error as exc:
            record_suppressed_error("commander_api.pending_signed_reviews", exc)
            continue
        for tid, title, payload_json, updated_at in rows:
            task_id = str(tid)
            if task_id in seen:
                continue
            try:
                payload = json.loads(payload_json or "{}")
            except json.JSONDecodeError:
                continue
            rev = payload.get("_signed_review") if isinstance(payload, dict) else None
            if not isinstance(rev, dict) or rev.get("status") != "pending":
                continue
            seen.add(task_id)
            items.append({
                "task_id": task_id,
                "title": str(title),
                "kind": payload.get("kind"),
                "store": store_name,
                "requested_at": rev.get("requested_at") or str(updated_at),
            })
            if len(items) >= limit:
                break
    return {
        "count": len(items),
        "review_desk_href": "/review-desk.html",
        "items": items[:limit],
    }


def handle_commander(method: str, path: str, raw: bytes, workspace_root: str | Path) -> tuple[int, dict[str, Any]]:
    from muse.muse_commander import MuseCommander

    route = path[len(PREFIX):] if path.startswith(PREFIX) else ""
    root = commander_root(workspace_root)
    if method == "GET":
        if route == "capacity":
            return 200, {"api_version": 1, "capacity": MuseCommander.capacity()}
        if route == "adapters":
            from muse.adapter_hub import health_report
            return 200, {"api_version": 1, "adapters": health_report()}
        if route == "fleet":
            from muse.expert_fleet import fleet_health
            return 200, {"api_version": 1, "fleet": fleet_health()}
        if route == "rust-skills":
            from muse.rust_skill_bridge import rust_health_report
            return 200, {"api_version": 1, "rust_skill_core": rust_health_report()}
        if route == "autoresearch":
            from muse.autoresearch_runner import list_autoresearch_experiments
            return 200, {"api_version": 1, "experiments": list_autoresearch_experiments(workspace_root, limit=50)}
        if route == "video-telemetry":
            from muse.one_click_video import read_video_generation_telemetry
            return 200, {"api_version": 1, "telemetry": read_video_generation_telemetry(workspace_root)}
        if route.startswith("video-produce/"):
            task_id = route[len("video-produce/"):].strip("/")
            if not _TASK_ID_RE.fullmatch(task_id):
                return 400, {"error": "invalid task_id"}
            snap = get_video_produce_task_state(task_id)
            if snap is None:
                return 404, {"error": "video-produce task not found"}
            return 200, {"api_version": 1, "task": snap}
        if route == "super-agent-overview":
            return 200, {"api_version": 1, "overview": _super_agent_overview(workspace_root, root)}
        if route == "super-agent-risk-tiers":
            from muse.super_agent_lifecycle import RISK_TIERS
            return 200, {"api_version": 1, "risk_tiers": RISK_TIERS}
        if route == "research-gaps":
            from muse.research_wiki import ResearchWiki
            wiki_db = Path(workspace_root).resolve() / "data" / "research" / "knowledge.sqlite3"
            if not wiki_db.is_file():
                return 200, {"api_version": 1, "gaps": {"counts": {}, "prioritized_next_topics": []}}
            with ResearchWiki(wiki_db) as wiki:
                return 200, {"api_version": 1, "gaps": wiki.detect_knowledge_gaps(limit=50)}
        if route == "approvals":
            return 200, {"api_version": 1, "approvals": _approvals(root)}
        if route == "status":
            from muse.muse_commander import unified_queue_snapshot
            from muse.rust_skill_bridge import rust_health_report
            from muse.task_store_governance import audit_task_store_consistency
            with MuseCommander(root) as commander:
                payload = commander.status()
                payload["unified_queue"] = unified_queue_snapshot(workspace_root, commander_db=commander.task_db)
                try:
                    payload["queue_consistency"] = audit_task_store_consistency(
                        workspace_root, commander_db=commander.task_db
                    )
                except Exception as exc:
                    payload["queue_consistency"] = {"verdict": "error", "error": str(exc)[:200]}
                try:
                    payload["rust_skill_core"] = rust_health_report()
                except Exception as exc:
                    payload["rust_skill_core"] = {
                        "ok": False,
                        "available": False,
                        "backend": "unavailable",
                        "error": str(exc)[:200],
                    }
                payload["pending_signed_reviews"] = _pending_signed_reviews_summary(
                    workspace_root, commander_db=commander.task_db
                )
                return 200, {"api_version": 1, "status": payload}
        return 404, {"error": "unknown commander route"}
    if method != "POST":
        return 405, {"error": "method not allowed"}
    body_limit = 65536 if route.startswith("autoresearch/") else 4096
    if len(raw) > body_limit:
        return 413, {"error": "body too large"}
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 400, {"error": "invalid JSON"}
    if not isinstance(body, dict):
        return 400, {"error": "JSON object required"}
    try:
        if route == "autoresearch/submit":
            if body.get("confirmation") != "SUBMIT-AUTORESEARCH":
                return 400, {"error": "explicit SUBMIT-AUTORESEARCH confirmation required"}
            title = str(body.get("title") or "").strip()
            hypothesis = str(body.get("hypothesis") or "").strip()
            baseline_script = str(body.get("baseline_script") or "")
            candidate_script = str(body.get("candidate_script") or "")
            objective_metric = str(body.get("objective_metric") or "").strip()
            direction = str(body.get("direction") or "minimize").strip()
            if not title or len(title) > 160 or not hypothesis or len(hypothesis) > 2000 or not objective_metric or len(objective_metric) > 80:
                return 400, {"error": "title, hypothesis and objective_metric are required and bounded"}
            if direction not in {"minimize", "maximize"}:
                return 400, {"error": "direction must be minimize or maximize"}
            if not baseline_script.strip() or not candidate_script.strip() or len(baseline_script) > 24000 or len(candidate_script) > 24000:
                return 400, {"error": "baseline_script and candidate_script must be non-empty bounded Python scripts"}
            min_imp = float(body.get("minimum_improvement", 0.0) or 0.0)
            timeout_s = max(5, min(300, int(body.get("timeout_seconds", 60) or 60)))
            from muse.autoresearch_runner import submit_autoresearch_experiment
            submitted = submit_autoresearch_experiment(
                workspace_root,
                title=title,
                hypothesis=hypothesis,
                baseline_script=baseline_script,
                candidate_script=candidate_script,
                objective_metric=objective_metric,
                direction=direction,
                minimum_improvement=min_imp,
                timeout_seconds=timeout_s,
                commander_root=root,
            )
            return 201, {"api_version": 1, "submission": submitted}
        if route == "autoresearch/approve":
            if body.get("confirmation") != "APPROVE-AUTORESEARCH":
                return 400, {"error": "explicit APPROVE-AUTORESEARCH confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not approved_by.startswith(("user:", "human:")):
                return 403, {"error": "Autoresearch approval requires a human identity (user: or human:)"}
            exp_id = str(body.get("experiment_id") or "").strip()
            from muse.autoresearch_runner import approve_autoresearch_experiment
            approved_exp = approve_autoresearch_experiment(
                workspace_root, exp_id, approved_by=approved_by, commander_root=root
            )
            return 200, {"api_version": 1, "approval": approved_exp}
        if route == "autoresearch/run":
            if body.get("confirmation") != "RUN-APPROVED-AUTORESEARCH":
                return 400, {"error": "explicit RUN-APPROVED-AUTORESEARCH confirmation required"}
            exp_id = str(body.get("experiment_id") or "").strip()
            sandbox_mode = str(body.get("sandbox_mode") or "auto").strip()
            from muse.autoresearch_runner import run_approved_autoresearch_experiment
            outcome = run_approved_autoresearch_experiment(
                workspace_root, exp_id, commander_root=root, sandbox_mode=sandbox_mode
            )
            http_code = 200 if outcome.get("ok") else (409 if outcome.get("status") == "waiting_approval" else 422)
            return http_code, {"api_version": 1, "outcome": outcome}
        if route == "autoresearch/promote":
            if body.get("confirmation") != "PROMOTE-AUTORESEARCH":
                return 400, {"error": "explicit PROMOTE-AUTORESEARCH confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not approved_by.startswith(("user:", "human:")):
                return 403, {"error": "Autoresearch promotion requires a human identity (user: or human:)"}
            exp_id = str(body.get("experiment_id") or "").strip()
            base_test = str(body.get("baseline_test_script") or "")
            cand_test = str(body.get("candidate_test_script") or "")
            if not base_test.strip() or not cand_test.strip() or len(base_test) > 24000 or len(cand_test) > 24000:
                return 400, {"error": "baseline_test_script and candidate_test_script must be non-empty bounded scripts"}
            from muse.autoresearch_runner import validate_and_promote_autoresearch_proposal
            promo = validate_and_promote_autoresearch_proposal(
                workspace_root,
                exp_id,
                approved_by=approved_by,
                baseline_test_script=base_test,
                candidate_test_script=cand_test,
                commander_root=root,
            )
            return (200 if promo.get("ok") else 422), {"api_version": 1, "promotion": promo}

        if route == "research-gaps/enqueue":
            if body.get("confirmation") != "ENQUEUE-NEXT-RESEARCH":
                return 400, {"error": "explicit ENQUEUE-NEXT-RESEARCH confirmation required"}
            max_tasks = max(1, min(10, int(body.get("max_tasks", 3) or 3)))
            from muse.workflow_a import enqueue_next_round_research_from_gaps
            out = enqueue_next_round_research_from_gaps(workspace_root, max_tasks=max_tasks, commander_root=root)
            return 201, {"api_version": 1, "next_round": out}

        if route == "video-human-review":
            import re as _re
            if body.get("confirmation") != "RECORD-VIDEO-HUMAN-REVIEW":
                return 400, {"error": "explicit RECORD-VIDEO-HUMAN-REVIEW confirmation required"}
            reviewed_by = str(body.get("reviewed_by") or "").strip()
            if not _re.fullmatch(r"(user|human):[\w.@-]{1,64}", reviewed_by):
                return 403, {"error": "video human review requires a valid human identity (user: or human: prefix)"}
            plan_id = str(body.get("plan_id") or "").strip()
            if not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", plan_id):
                return 400, {"error": "invalid plan_id"}
            visual_decision = str(body.get("visual_decision") or "pending").strip().lower()
            listening_decision = str(body.get("listening_decision") or "pending").strip().lower()
            notes = str(body.get("notes") or "").strip()[:500]
            project_id = str(body.get("project_id") or "").strip()[:64] or None
            videos_root = (Path(workspace_root).resolve() / "data" / "one_click_video").resolve()
            run_dir = (videos_root / plan_id).resolve()
            if not run_dir.is_relative_to(videos_root) or not run_dir.is_dir():
                return 404, {"error": "video plan not found"}
            from muse.video_production_templates import record_video_human_review
            try:
                out = record_video_human_review(
                    run_dir,
                    reviewer=reviewed_by,
                    visual_decision=visual_decision,
                    listening_decision=listening_decision,
                    notes=notes,
                    project_id=project_id,
                )
            except PermissionError as exc:
                return 403, {"error": str(exc)}
            except ValueError as exc:
                msg = str(exc)
                return (409 if "QA_FAILED" in msg else 400), {"error": msg}
            return 200, {"api_version": 1, **out}

        if route == "video-package":
            import re as _re
            if body.get("confirmation") != "BUILD-VIDEO-PACKAGE":
                return 400, {"error": "explicit BUILD-VIDEO-PACKAGE confirmation required"}
            plan_id = str(body.get("plan_id") or "").strip()
            if not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", plan_id):
                return 400, {"error": "invalid plan_id"}
            require_human = bool(body.get("require_human_approval", False))
            videos_root = (Path(workspace_root).resolve() / "data" / "one_click_video").resolve()
            run_dir = (videos_root / plan_id).resolve()
            if not run_dir.is_relative_to(videos_root) or not run_dir.is_dir():
                return 404, {"error": "video plan not found"}
            from muse.video_production_templates import (
                build_video_product_package,
                compute_video_delivery_status,
            )
            try:
                pkg = build_video_product_package(run_dir, require_human_approval=require_human)
            except ValueError as exc:
                summary = compute_video_delivery_status(run_dir)
                return 409, {"error": str(exc), "qa_review_summary": summary}
            except FileNotFoundError as exc:
                return 404, {"error": str(exc)}
            summary = compute_video_delivery_status(run_dir)
            safe_pkg = {k: v for k, v in pkg.items() if k != "zip_path"}
            safe_pkg["zip_name"] = Path(str(pkg.get("zip_path", "product_package.zip"))).name
            safe_pkg["download_url"] = f"/api/v1/commander/video-media?plan_id={plan_id}&artifact=package&download=1"
            return 200, {"api_version": 1, "package": safe_pkg, "qa_review_summary": summary}

        if route == "video-produce":
            import re as _re
            if body.get("confirmation") != "PRODUCE-ONE-CLICK-VIDEO":
                return 400, {"error": "explicit PRODUCE-ONE-CLICK-VIDEO confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not _re.fullmatch(r"(user|human):[\w.@-]{1,64}", approved_by):
                return 403, {"error": "one-click video production requires a valid human identity (user: or human: prefix)"}
            topic = str(body.get("topic") or "").strip()
            if not topic or len(topic) > 160:
                return 400, {"error": "topic is required and must be 1..160 chars"}
            from muse.one_click_video import (
                PLATFORM_PROFILES,
                SHOT_SOURCES,
                run_one_click_video_via_commander,
            )
            from muse.video_compose_quality import CAMERA_EASING_MODES, COLOR_GRADE_PRESETS
            from muse.video_production_templates import VIDEO_PRODUCTION_TEMPLATES

            platform = str(body.get("platform") or "douyin").strip().lower()
            if platform not in PLATFORM_PROFILES:
                return 400, {"error": f"unsupported platform; choose from {sorted(PLATFORM_PROFILES)}"}
            language = str(body.get("language") or "zh-HK").strip()
            if language not in {"zh-HK", "zh-CN"}:
                return 400, {"error": "language must be zh-HK or zh-CN"}
            shot_source = str(body.get("shot_source") or "auto").strip().lower()
            if shot_source not in SHOT_SOURCES:
                return 400, {"error": f"shot_source must be one of {list(SHOT_SOURCES)}"}
            template_id = str(body.get("template_id") or "").strip().lower() or None
            if template_id is not None and template_id not in VIDEO_PRODUCTION_TEMPLATES:
                return 400, {"error": f"unsupported template_id; choose from {sorted(VIDEO_PRODUCTION_TEMPLATES)}"}
            color_grade_raw = body.get("color_grade", "obsidian_gold")
            color_grade = None if color_grade_raw in {None, "", "none", "off", "raw"} else str(color_grade_raw).strip().lower()
            if color_grade is not None and color_grade not in COLOR_GRADE_PRESETS:
                return 400, {"error": f"unsupported color_grade; choose from {sorted(COLOR_GRADE_PRESETS)} or none"}
            camera_easing = str(body.get("camera_easing") or "ease_in_out_cubic").strip().lower()
            if camera_easing not in CAMERA_EASING_MODES:
                return 400, {"error": f"unsupported camera_easing; choose from {list(CAMERA_EASING_MODES)}"}
            burn_ass_subtitles = bool(body.get("burn_ass_subtitles", False))
            try:
                wan21_duration = max(1.0, min(5.0, float(body.get("wan21_duration_seconds", 1.5) or 1.5)))
                wan21_steps = max(8, min(30, int(body.get("wan21_steps", 10) or 10)))
                transition_seconds = max(0.0, min(1.5, float(body.get("transition_seconds", 0.35))))
            except (TypeError, ValueError):
                return 400, {"error": "invalid wan21_duration_seconds, wan21_steps, or transition_seconds"}

            run_async = bool(body.get("async") or body.get("stream"))
            if run_async:
                task_id = "vid-" + uuid.uuid4().hex[:12]
                register_video_produce_task(
                    task_id,
                    meta={
                        "topic": topic,
                        "platform": platform,
                        "language": language,
                        "template_id": template_id,
                        "shot_source": shot_source,
                        "color_grade": color_grade,
                        "camera_easing": camera_easing,
                        "burn_ass_subtitles": burn_ass_subtitles,
                    },
                )
                ws_resolved = Path(workspace_root).resolve()

                def _run_async_video_produce() -> None:
                    try:
                        outcome = run_one_click_video_via_commander(
                            ws_resolved,
                            topic=topic,
                            platform=platform,
                            language=language,
                            template_id=template_id,
                            commander_root=root,
                            shot_source=shot_source,
                            wan21_duration_seconds=wan21_duration,
                            wan21_steps=wan21_steps,
                            color_grade=color_grade,
                            camera_easing=camera_easing,
                            burn_ass_subtitles=burn_ass_subtitles,
                            transition_seconds=transition_seconds,
                            approved_by=approved_by,
                            plan_id=task_id,
                            progress_callback=lambda ev: append_video_produce_event(task_id, ev, event_type="progress"),
                        )
                        http_code, resp_payload = _build_video_produce_http_payload(
                            outcome,
                            topic=topic,
                            platform=platform,
                            language=language,
                            template_id=template_id,
                            shot_source=shot_source,
                            color_grade=color_grade,
                            camera_easing=camera_easing,
                            burn_ass_subtitles=burn_ass_subtitles,
                        )
                        if http_code == 201 and resp_payload.get("production", {}).get("ok"):
                            complete_video_produce_task(
                                task_id,
                                ok=True,
                                production=resp_payload["production"],
                            )
                        else:
                            complete_video_produce_task(
                                task_id,
                                ok=False,
                                production=resp_payload.get("production"),
                                error=str(resp_payload.get("error") or "video production failed"),
                            )
                    except Exception as exc:
                        complete_video_produce_task(task_id, ok=False, error=f"{type(exc).__name__}: {exc}"[:500])

                worker = threading.Thread(
                    target=_run_async_video_produce,
                    name=f"muse-video-produce-{task_id}",
                    daemon=True,
                )
                worker.start()
                return 202, {
                    "api_version": 1,
                    "accepted": True,
                    "async": True,
                    "task_id": task_id,
                    "plan_id": task_id,
                    "status": "running",
                    "events_url": f"/api/video-produce/{task_id}/events",
                    "status_url": f"/api/v1/commander/video-produce/{task_id}",
                    "sole_scheduler": "MuseCommander",
                }

            outcome = run_one_click_video_via_commander(
                workspace_root,
                topic=topic,
                platform=platform,
                language=language,
                template_id=template_id,
                commander_root=root,
                shot_source=shot_source,
                wan21_duration_seconds=wan21_duration,
                wan21_steps=wan21_steps,
                color_grade=color_grade,
                camera_easing=camera_easing,
                burn_ass_subtitles=burn_ass_subtitles,
                transition_seconds=transition_seconds,
                approved_by=approved_by,
            )
            return _build_video_produce_http_payload(
                outcome,
                topic=topic,
                platform=platform,
                language=language,
                template_id=template_id,
                shot_source=shot_source,
                color_grade=color_grade,
                camera_easing=camera_easing,
                burn_ass_subtitles=burn_ass_subtitles,
            )

        if route == "comfyui-start":
            import re as _re
            if body.get("confirmation") != "START-LOCAL-COMFYUI":
                return 400, {"error": "explicit START-LOCAL-COMFYUI confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not _re.fullmatch(r"(user|human):[\w.@-]{1,64}", approved_by):
                return 403, {"error": "starting local ComfyUI requires a valid human identity (user: or human: prefix)"}
            try:
                port = int(body.get("port", 8188) or 8188)
                wait_seconds = max(5.0, min(90.0, float(body.get("wait_seconds", 60.0) or 60.0)))
            except (TypeError, ValueError):
                return 400, {"error": "invalid port or wait_seconds"}
            if not 1024 <= port <= 65535:
                return 400, {"error": "port must be between 1024 and 65535"}
            cpu_vae = bool(body.get("cpu_vae", False))
            from muse.one_click_video import start_local_comfyui

            res = start_local_comfyui(port=port, wait_seconds=wait_seconds, cpu_vae=cpu_vae)
            safe_res = {
                "ok": bool(res.get("ok")),
                "already_running": bool(res.get("already_running", False)),
                "pid": res.get("pid"),
                "endpoint": res.get("endpoint"),
                "cpu_vae": cpu_vae,
                "error": res.get("error"),
                "probe": res.get("probe"),
            }
            return (200 if safe_res["ok"] else 503), {"api_version": 1, "comfyui_start": safe_res}

        if route == "vram-coordinate":
            import re as _re
            if body.get("confirmation") != "COORDINATE-SHARED-VRAM":
                return 400, {"error": "explicit COORDINATE-SHARED-VRAM confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not _re.fullmatch(r"(user|human):[\w.@-]{1,64}", approved_by):
                return 403, {"error": "shared VRAM coordination requires a valid human identity (user: or human: prefix)"}
            action = str(body.get("action") or "").strip().lower()
            if action not in {"yield_to_comfyui", "yield_to_lmstudio"}:
                return 400, {"error": "action must be yield_to_comfyui or yield_to_lmstudio"}
            from muse.gpu_resources import coordinate_shared_vram

            out = coordinate_shared_vram(
                workspace_root,
                action=action,
                timeout_seconds=25.0,
            )
            return (200 if out.get("ok") else 409), {"api_version": 1, "coordination": out}

        if route == "video-rework":
            import re as _re
            if body.get("confirmation") != "REWORK-VIDEO-SHOT":
                return 400, {"error": "explicit REWORK-VIDEO-SHOT confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not approved_by.startswith(("user:", "human:")):
                return 403, {"error": "single-shot rework requires a human identity (user: or human:)"}
            plan_id = str(body.get("plan_id") or "").strip()
            scene_id = str(body.get("scene_id") or "").strip()
            revision_reason = str(body.get("revision_reason") or "").strip()
            if not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", plan_id) or not _re.fullmatch(r"[a-zA-Z0-9_-]{2,64}", scene_id):
                return 400, {"error": "invalid plan_id or scene_id"}
            if not revision_reason or len(revision_reason) > 500:
                return 400, {"error": "revision_reason is required and must be <= 500 chars"}
            shot_source = str(body.get("shot_source") or "pil").strip()
            if shot_source not in {"pil", "comfyui", "wan21", "auto"}:
                return 400, {"error": "shot_source must be pil, comfyui, wan21, or auto"}
            revision_prompt = str(body.get("revision_prompt") or "").strip()[:500] or None
            num_frames = max(1, min(17, int(body.get("wan21_num_frames", 1) or 1)))
            from muse.one_click_video import rework_single_shot_via_commander
            res = rework_single_shot_via_commander(
                workspace_root,
                plan_id,
                scene_id=scene_id,
                revision_reason=revision_reason,
                revision_prompt=revision_prompt,
                shot_source=shot_source,
                wan21_num_frames=num_frames,
                approved_by=approved_by,
                commander_root=root,
            )
            if not res.get("ok"):
                return 422, {
                    "api_version": 1,
                    "rework": {
                        "ok": False,
                        "plan_id": plan_id,
                        "rework_plan_id": res.get("rework_plan_id"),
                        "commander_task_id": res.get("commander_task_id"),
                        "approval_status": res.get("approval_status"),
                        "execution_status": res.get("execution_status"),
                        "scene_id": scene_id,
                        "status": res.get("status"),
                        "original_final_preserved": res.get("original_final_preserved"),
                    },
                }
            rec = dict(res.get("record") or {})
            # Redact absolute host filesystem paths before returning over HTTP
            for k in ("original_final_mp4", "new_final_mp4"):
                if isinstance(rec.get(k), str):
                    rec[k] = Path(rec[k]).name
            ver = rec.get("version")
            if ver is not None:
                rec["preview_url"] = f"/api/v1/commander/video-media?plan_id={plan_id}&version={ver}"
                rec["download_url"] = f"/api/v1/commander/video-media?plan_id={plan_id}&version={ver}&download=1"
            return 200, {
                "api_version": 1,
                "rework": {
                    "ok": True,
                    "plan_id": plan_id,
                    "rework_plan_id": res.get("rework_plan_id"),
                    "commander_task_id": res.get("commander_task_id"),
                    "approval_status": res.get("approval_status", "approved"),
                    "execution_status": res.get("execution_status", "succeeded"),
                    "record": rec,
                },
            }

        if route == "super-agent-dispatch":
            import re as _re
            if body.get("confirmation") != "DISPATCH-SUPER-AGENT-TASK":
                return 400, {"error": "explicit DISPATCH-SUPER-AGENT-TASK confirmation required"}
            requested_by = str(body.get("requested_by") or "").strip()
            if not requested_by.startswith(("user:", "human:")):
                return 403, {"error": "super-agent dispatch requires a human identity (user: or human:)"}
            task_kind = str(body.get("task_kind") or "").strip()
            objective = str(body.get("objective") or "").strip()
            if not objective or len(objective) > 300:
                return 400, {"error": "objective is required and must be <= 300 chars"}
            kind_policy = {
                "research_gap_scan": ("research", "low", False),
                "commerce_reconcile": ("finance", "low", False),
                "improvement_audit": ("engineering", "medium", True),
                "publish_draft_prep": ("distribution", "high", True),
            }
            if task_kind not in kind_policy:
                return 400, {"error": f"unsupported task_kind; choose from {sorted(kind_policy)}"}
            role, risk, needs_approval = kind_policy[task_kind]
            idem_key = str(body.get("idempotency_key") or "").strip()[:64]
            if idem_key and not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", idem_key):
                return 400, {"error": "invalid idempotency_key"}

            from muse.muse_commander import MuseCommander
            from muse.philosophy import PhilosophyStore

            ws = Path(workspace_root).resolve()
            plan_id = f"sa-{idem_key}" if idem_key else f"sa-{task_kind[:10]}-{int(os.getpid())}"

            def _exec_super_agent_task(_ctx: dict[str, Any]) -> dict[str, Any]:
                if task_kind == "research_gap_scan":
                    wiki_db = ws / "data" / "research" / "knowledge.sqlite3"
                    if not wiki_db.is_file():
                        summary = {"available": False, "prioritized_next_topics": []}
                    else:
                        from muse.research_wiki import ResearchWiki
                        with ResearchWiki(wiki_db) as wiki:
                            summary = wiki.detect_knowledge_gaps(limit=20)
                else:
                    from muse.commerce_attribution import reconcile_attribution_with_ledger
                    summary = reconcile_attribution_with_ledger(ws)
                phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
                phil_db.parent.mkdir(parents=True, exist_ok=True)
                pstore = PhilosophyStore(phil_db)
                try:
                    pstore.capture_experience(
                        "research",
                        f"SuperAgent {task_kind} executed via MuseCommander for '{objective[:120]}' with verified structured output.",
                    )
                finally:
                    pstore.close()
                return {
                    "artifact": json.dumps(summary, ensure_ascii=False, sort_keys=True),
                    "builder_id": f"worker:super_agent_{task_kind}",
                    "evidence": f"super_agent_{task_kind}: PASS",
                    "checks": [f"{task_kind}_completed"],
                    "files": [str(phil_db)],
                    "output": summary,
                }

            with MuseCommander(root) as commander:
                # Idempotent lookup: if an existing ticket already matches plan_id + key, return it without re-running!
                if idem_key:
                    existing_rows = commander.queue.list_tasks(limit=200)
                    match = next(
                        (
                            t for t in existing_rows
                            if (t.get("payload") or {}).get("plan_id") == plan_id
                            and (t.get("payload") or {}).get("step_key") == task_kind
                        ),
                        None,
                    )
                    if match is not None:
                        return 200, {
                            "api_version": 1,
                            "dispatch": {
                                "ok": True,
                                "deduplicated": True,
                                "task_id": match.get("id") or match.get("task_id"),
                                "task_kind": task_kind,
                                "risk": risk,
                                "status": match["status"],
                                "approval_status": "waiting_approval" if match["status"] == "waiting_approval" else "not_required",
                                "sole_scheduler": "MuseCommander",
                            },
                        }

                handler_name = f"super_agent.{task_kind}"
                commander.register_handler(handler_name, _exec_super_agent_task)
                submitted = commander.submit_goal(
                    f"SuperAgent {task_kind}: {objective[:80]}",
                    [{
                        "key": task_kind,
                        "title": f"SuperAgent {task_kind}",
                        "role": role,
                        "objective": objective,
                        "handler": handler_name,
                        "needs_approval": needs_approval,
                        "risk": risk,
                        "payload": {"requested_by": requested_by, "task_kind": task_kind, "idempotency_key": idem_key or None},
                    }],
                    plan_id=plan_id,
                )
                tid = submitted["tickets"][0]["task_id"]
                if needs_approval:
                    row = commander.queue.get(tid) or {}
                    return 201, {
                        "api_version": 1,
                        "dispatch": {
                            "ok": True,
                            "deduplicated": False,
                            "task_id": tid,
                            "task_kind": task_kind,
                            "risk": risk,
                            "status": row.get("status", "waiting_approval"),
                            "approval_status": "waiting_approval",
                            "sole_scheduler": "MuseCommander",
                        },
                    }
                run_res = commander.run_next(task_id=tid, timeout_seconds=30)
                receipts = commander.verify_receipt_chain()
                return 200, {
                    "api_version": 1,
                    "dispatch": {
                        "ok": run_res.get("status") == "succeeded",
                        "deduplicated": False,
                        "task_id": tid,
                        "task_kind": task_kind,
                        "risk": risk,
                        "status": run_res.get("status"),
                        "approval_status": "not_required",
                        "receipt_chain_ok": bool(receipts.get("ok")),
                        "sole_scheduler": "MuseCommander",
                    },
                }

        if route == "super-agent-plan":
            requested_by = str(body.get("requested_by") or "").strip()
            if not requested_by.startswith(("user:", "human:")):
                return 403, {"error": "super-agent planning requires a human identity (user: or human:)"}
            goal = str(body.get("goal") or "").strip()
            if not goal or len(goal) > 500:
                return 400, {"error": "goal is required and must be <= 500 chars"}
            goal_kind = str(body.get("goal_kind") or "auto").strip()
            from muse.super_agent_lifecycle import plan_super_agent_goal
            plan = plan_super_agent_goal(
                workspace_root,
                goal=goal,
                requested_by=requested_by,
                goal_kind=goal_kind,
            )
            return 200, {"api_version": 1, "plan": plan}

        if route == "super-agent-lifecycle":
            if body.get("confirmation") != "SUPER-AGENT-LIFECYCLE":
                return 400, {"error": "explicit SUPER-AGENT-LIFECYCLE confirmation required"}
            actor = str(body.get("actor") or "").strip()
            if not actor.startswith(("user:", "human:")):
                return 403, {"error": "lifecycle transitions require a human identity (user: or human:)"}
            action = str(body.get("action") or "").strip().lower()
            task_id = str(body.get("task_id") or "").strip()
            reason = str(body.get("reason") or "").strip()[:300]
            from muse.super_agent_lifecycle import execute_lifecycle_action
            result = execute_lifecycle_action(
                workspace_root,
                commander_root=root,
                action=action,
                task_id=task_id,
                actor=actor,
                reason=reason,
            )
            return 200, {"api_version": 1, "lifecycle": result}

        with MuseCommander(root) as commander:
            if route == "approve":
                if body.get("confirmation") != "APPROVE":
                    return 400, {"error": "explicit APPROVE confirmation required"}
                task_id = str(body.get("task_id", ""))
                approved = commander.approve(task_id, approved_by=str(body.get("approved_by", "")))
                execution = None
                handler = str((approved.get("payload") or {}).get("handler", ""))
                if handler.startswith("route."):
                    # Commander-routed API tickets have a known in-process handler: run it now.
                    from muse.commander_routes import build_route_handlers
                    for name, fn in build_route_handlers(workspace_root).items():
                        commander.register_handler(name, fn)
                    execution = commander.run_next(task_id=task_id, timeout_seconds=30)
                    execution = {"status": execution.get("status"), "task_id": execution.get("task_id")}
                return 200, {"api_version": 1, "task": approved, "execution": execution}
            if route == "cancel":
                by = str(body.get("by", ""))
                if not by.startswith(("user:", "human:")):
                    return 403, {"error": "cancel requires a human identity"}
                return 200, {"api_version": 1, "result": commander.cancel(str(body.get("task_id", "")), by=by,
                                                                           reason=str(body.get("reason", ""))[:500])}
            if route == "kill":
                actor = str(body.get("actor", ""))
                if body.get("confirmation") != "KILL" or not actor.startswith(("user:", "human:")):
                    return 400, {"error": "explicit KILL confirmation and human actor required"}
                return 200, {"api_version": 1, "result": commander.kill(actor=actor, reason=str(body.get("reason", "manual"))[:300])}
    except PermissionError as exc:
        return 403, {"error": str(exc)[:300]}
    except (ValueError, RuntimeError) as exc:
        return 409, {"error": str(exc)[:300]}
    return 404, {"error": "unknown commander route"}
