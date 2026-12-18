"""HTTP API facade and Muse Commander bridge for Muse Immortal (万道纪元).

Architecture invariants:
- Mounted under `/api/v1/immortal/*` by `muse.status_api` and `muse.status_domain_routes`,
  inheriting loopback-only, Origin allowlist, and Bearer authentication.
- ALL mutating POST routes execute strictly inside a Muse Commander ticket via
  `commander_routes.submit_and_wait(..., handler=HANDLER_IMMORTAL)`.
- Dispatching a cultivation action creates a real Commander Ticket in SQLite `TaskQueue`
  (with `waiting_approval` enforced for medium/high risk actions).
- Never bypasses Commander, never fabricates task completion or agent readiness.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from muse.commander_routes import HANDLER_IMMORTAL, commander_root_for, submit_and_wait
from muse.dual_track_memory import DualTrackMemory
from muse.immortal_ecosystem import (
    build_ecosystem_snapshot,
    capture_immortal_knowledge,
    confirm_external_evidence_candidate,
    execute_chronicle_video_handoff,
    generate_breakthrough_chronicle,
    generate_growth_portfolio_report,
    propose_method_improvement,
    scan_local_artifact_candidates,
    scan_local_git_evidence_candidates,
    simulate_tiandao_paths,
    sync_real_money_milestone,
)
from muse.immortal_experts import (
    delete_lore_note,
    get_lore_index_stats,
    list_lore_notes,
    read_lore_note,
    search_lore,
    update_lore_note,
)
from muse.immortal_mentor import (
    MENTOR_PERSONAS,
    ask_mentor_guidance,
    discover_local_mentor_models,
    distill_growth_to_philosophy,
    inspect_digital_avatars,
    mentor_weekly_review,
    plan_with_mentor,
    resolve_heart_demon_trial,
)
from muse.immortal_sect import (
    audit_and_import_method_pack,
    compute_sect_founding_status,
    dismiss_sect_disciple,
    export_method_pack,
    found_custom_sect,
    get_sect_catalog,
    import_local_connector_data,
    join_sect_challenge,
    recruit_sect_disciple,
    revoke_local_connector,
)
from muse.immortal_store import (
    CONFIRM_DEACTIVATE_PHRASE,
    CONFIRM_HARD_DELETE_PHRASE,
    DIMENSIONS,
    RULE_VERSION,
    TWELVE_DAO_PATHS,
    ImmortalAccessError,
    ImmortalStore,
    ImmortalStoreError,
)
from muse.task_queue import TaskQueue

MAX_BODY = 128 * 1024

_LLM_AUTOSTART_STATE: dict[str, float] = {}
_AVATARS_CACHE_LOCK = threading.Lock()
_AVATARS_CACHE_TTL_SECS = 15.0
_AVATARS_REPORT_CACHE: dict[str, tuple[float, tuple[int, int, int, int], dict[str, Any]]] = {}


def _file_stat_sig(path: Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return (0, 0)


def _cached_avatars_report(workspace_root: str | Path, *, force_refresh: bool = False) -> dict[str, Any]:
    """Cache `inspect_digital_avatars` briefly so frequent `/snapshot` polls avoid re-probing host adapters."""
    root = Path(workspace_root).resolve()
    key = str(root)
    sig = (
        *_file_stat_sig(root / "data" / "agents.sqlite3"),
        *_file_stat_sig(root / "data" / "capabilities.sqlite3"),
    )
    now = time.monotonic()
    if not force_refresh:
        with _AVATARS_CACHE_LOCK:
            cached = _AVATARS_REPORT_CACHE.get(key)
            if cached is not None and cached[1] == sig and (now - cached[0]) < _AVATARS_CACHE_TTL_SECS:
                return cached[2]
    report = inspect_digital_avatars(workspace_root)
    with _AVATARS_CACHE_LOCK:
        _AVATARS_REPORT_CACHE[key] = (time.monotonic(), sig, report)
        if len(_AVATARS_REPORT_CACHE) > 32:
            oldest = min(_AVATARS_REPORT_CACHE.items(), key=lambda kv: kv[1][0])[0]
            _AVATARS_REPORT_CACHE.pop(oldest, None)
    return report


def ensure_local_llm_started(workspace_root: Any) -> str:
    """Launch the configured local llama-server (config/model-runtime.json) if its port is closed.

    Returns '', 'already_running', 'started' or 'error:<reason>'. Never blocks on model load.
    """
    import json as _json
    import socket
    import subprocess
    import time as _time
    from pathlib import Path as _P
    from urllib.parse import urlsplit

    try:
        cands = [_P(str(workspace_root)), _P(__file__).resolve().parents[2]]
        env_root = os.environ.get("MUSE_WORKSPACE_ROOT", "").strip()
        if env_root:
            cands.append(_P(env_root))
        from muse.config import resolve_model_runtime_config_path

        resolved = next((p for c in cands if (p := resolve_model_runtime_config_path(c)).is_file()), None)
        if resolved is None:
            return ""
        cfg_path = resolved
        workspace_root = cfg_path.parent.parent
        cfg = _json.loads(cfg_path.read_text(encoding="utf-8"))
        port = urlsplit(str(cfg.get("health_url") or "")).port or 8081
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                return "already_running"
        except OSError:
            pass
        key = str(cfg_path)
        now = _time.time()
        if now - _LLM_AUTOSTART_STATE.get(key, 0.0) < 300:
            return "starting"
        exe = str(cfg.get("executable") or "")
        if not _P(exe).is_file():
            return "error:executable_missing"
        log_dir = _P(str(cfg.get("log_dir") or cfg.get("cwd") or "."))
        log_dir.mkdir(parents=True, exist_ok=True)
        flags = 0
        if os.name == "nt":
            flags = 0x00000008 | 0x08000000 | 0x00000200  # DETACHED | NO_WINDOW | NEW_GROUP
        scripts = sorted(_P(str(workspace_root)).glob("*一键启动.bat"))
        if scripts and os.name == "nt":
            subprocess.Popen(
                ["cmd.exe", "/c", str(scripts[0])],
                cwd=str(cfg.get("cwd")),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )
            _LLM_AUTOSTART_STATE[key] = now
            return "started"
        out = open(log_dir / "autostart_out.log", "ab")
        err = open(log_dir / "autostart_err.log", "ab")
        subprocess.Popen(
            [exe, *[str(a) for a in cfg.get("args", [])]],
            cwd=str(cfg.get("cwd")),
            stdout=out,
            stderr=err,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
        _LLM_AUTOSTART_STATE[key] = now
        return "started"
    except Exception as exc:  # noqa: BLE001
        return f"error:{type(exc).__name__}"


_POST_ACTION_MAP: dict[str, str] = {
    "/api/v1/immortal/profile": "upsert_profile",
    "/api/v1/immortal/goals": "upsert_goal",
    "/api/v1/immortal/mentor/plan": "mentor_plan",
    "/api/v1/immortal/mentor/ask": "mentor_ask",
    "/api/v1/immortal/mentor/clear": "clear_mentor_messages",
    "/api/v1/immortal/mentor/start_llm": "start_local_llm",
    "/api/v1/immortal/mentor/lore": "save_lore_note",
    "/api/v1/immortal/mentor/lore/update": "update_lore_note",
    "/api/v1/immortal/mentor/lore/delete": "delete_lore_note",
    "/api/v1/immortal/mentor/lore/export": "export_lore_pack",
    "/api/v1/immortal/mentor/lore/import": "import_lore_pack",
    "/api/v1/immortal/mentor/lore/import_folder": "import_lore_folder",
    "/api/v1/immortal/mentor/review": "mentor_review",
    "/api/v1/immortal/mentor/obstacle": "mentor_obstacle",
    "/api/v1/immortal/actions/respond": "respond_action",
    "/api/v1/immortal/actions/dispatch": "dispatch_action_ticket",
    "/api/v1/immortal/actions/execute_worker": "execute_action_worker",
    "/api/v1/immortal/actions/complete": "complete_action",
    "/api/v1/immortal/events/record": "record_growth_event",
    "/api/v1/immortal/events/revoke": "revoke_growth_event",
    "/api/v1/immortal/philosophy/distill": "distill_philosophy",
    "/api/v1/immortal/memory/propose": "propose_memory",
    "/api/v1/immortal/memory/confirm": "confirm_memory",
    "/api/v1/immortal/memory/retract": "retract_memory",
    "/api/v1/immortal/data/delete": "delete_profile",
    "/api/v1/immortal/knowledge/capture": "capture_knowledge",
    "/api/v1/immortal/improvements/propose": "propose_improvement",
    "/api/v1/immortal/money/sync_milestone": "sync_money_milestone",
    "/api/v1/immortal/simulator/run": "run_tiandao_simulator",
    "/api/v1/immortal/chronicle/generate": "generate_chronicle",
    "/api/v1/immortal/chronicle/execute": "execute_chronicle",
    "/api/v1/immortal/chronicle/report": "generate_growth_report",
    "/api/v1/immortal/evidence/scan_local": "scan_local_evidence",
    "/api/v1/immortal/evidence/scan_artifacts": "scan_local_artifacts",
    "/api/v1/immortal/evidence/confirm": "confirm_local_evidence",
    "/api/v1/immortal/sect/join_challenge": "join_sect_challenge",
    "/api/v1/immortal/sect/export_pack": "export_method_pack",
    "/api/v1/immortal/sect/import_pack": "import_method_pack",
    "/api/v1/immortal/connectors/import_local": "import_local_connector",
    "/api/v1/immortal/connectors/revoke": "revoke_local_connector",
    "/api/v1/immortal/sect/found": "found_custom_sect",
    "/api/v1/immortal/sect/recruit": "recruit_sect_disciple",
    "/api/v1/immortal/sect/dismiss": "dismiss_sect_disciple",
}


def _generate_action_draft_via_llm(
    store: ImmortalStore,
    profile_id: str,
    act: dict[str, Any],
    *,
    timeout: float = 150.0,
) -> tuple[str, str, str]:
    """Use local loopback LLM (streaming internally to avoid timeouts) to draft a real artifact.

    Returns (draft_markdown, mode, model_id).
    """
    import urllib.request

    ensure_local_llm_started(store.workspace_root)
    disc = discover_local_mentor_models(store.workspace_root, timeout=1.0)
    online_ep = next((ep for ep in disc["endpoints"] if ep["online"]), None)
    if not online_ep:
        return "", "offline_template", ""
    from muse.local_llm_advisor import select_chat_model

    chosen = select_chat_model(online_ep["models"], preferred=disc.get("default_model") or "")
    if not chosen:
        return "", "offline_template", ""

    sys_prompt = (
        "你是用户的「护法分身」草稿助手。请直接替用户完成这项修炼功课的初稿，输出结构清晰、拿来就能用的中文 Markdown 内容。"
        "不要客套，不要重复题目废话，直接给出完整可落地的拆解/清单/正文草稿。"
    )
    user_prompt = (
        f"功课标题：{act['title']}\n"
        f"具体要求：{act['concrete_step']}\n"
        f"核验标准：{act['verification_hint']}\n"
        "请直接生成高质量的实用草稿正文。"
    )
    req = urllib.request.Request(
        f"{online_ep['base_url'].rstrip('/')}/v1/chat/completions",
        data=json.dumps(
            {
                "model": chosen,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.65,
                "max_tokens": 2048,
                "stream": True,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    parts: list[str] = []
    in_think = False
    try:
        with opener.open(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                ds = line[5:].strip()
                if ds == "[DONE]":
                    break
                try:
                    chunk = json.loads(ds)
                except Exception:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                ct = (choices[0].get("delta") or {}).get("content")
                if not ct:
                    continue
                piece = str(ct)
                if "<think>" in piece:
                    before, after = piece.split("<think>", 1)
                    if before:
                        parts.append(before)
                    in_think = True
                    piece = after
                if in_think:
                    if "</think>" in piece:
                        _, after = piece.split("</think>", 1)
                        in_think = False
                        if after:
                            parts.append(after)
                elif piece:
                    parts.append(piece)
        text = "".join(parts).strip()
        if text:
            return text[:12000], "local_llm", chosen
    except Exception:
        pass
    return "", "offline_template", ""


def _resolve_tasks_db(workspace_root: str | Path, task_db: str | Path | None = None) -> Path:
    """Resolve the authoritative TaskQueue SQLite path shared with `/api/v1/control/approvals`."""
    if task_db is not None and str(task_db).strip():
        return Path(task_db)
    return commander_root_for(workspace_root) / "tasks.sqlite3"


def _read_ticket_statuses(
    workspace_root: str | Path,
    ticket_ids: list[str],
    *,
    task_db: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Read authoritative ticket statuses directly from SQLite TaskQueue (no duplicated state machine)."""
    if not ticket_ids:
        return {}
    tasks_db = _resolve_tasks_db(workspace_root, task_db)
    if not tasks_db.is_file():
        return {}
    result: dict[str, dict[str, Any]] = {}
    with TaskQueue(tasks_db) as queue:
        for tid in ticket_ids:
            task = queue.get(tid)
            if task is not None:
                task_payload = task.get("payload") if isinstance(task.get("payload"), dict) else {}
                approval_meta = task_payload.get("_approval") if isinstance(task_payload.get("_approval"), dict) else {}
                task_result = task.get("result") if isinstance(task.get("result"), dict) else {}
                result[tid] = {
                    "ticket_id": task["id"],
                    "status": task["status"],
                    "title": task["title"],
                    "updated_at": task["updated_at"],
                    "attempts": task["attempts"],
                    "approved_by": approval_meta.get("approved_by"),
                    "artifact_path": task_result.get("artifact_path"),
                    "artifact_sha256": task_result.get("artifact_sha256"),
                    "evidence_ref": task_result.get("evidence_ref"),
                }
    return result


def _enrich_actions_with_tickets(
    workspace_root: str | Path,
    actions: list[dict[str, Any]],
    *,
    task_db: str | Path | None = None,
) -> list[dict[str, Any]]:
    ticket_ids = [a["commander_ticket_id"] for a in actions if a.get("commander_ticket_id")]
    ticket_map = _read_ticket_statuses(workspace_root, ticket_ids, task_db=task_db)
    artifacts_root = Path(workspace_root) / "data" / "immortal" / "artifacts"
    enriched = []
    for action in actions:
        tid = action.get("commander_ticket_id")
        pid = str(action.get("profile_id") or "")
        aid = str(action.get("action_id") or "")
        has_draft = bool(pid and aid and (artifacts_root / pid / f"{aid}.md").is_file())
        enriched.append({
            **action,
            "commander_ticket": ticket_map.get(tid) if tid else None,
            "has_draft": has_draft,
        })
    return enriched


def dispatch_immortal_action(
    workspace_root: str | Path,
    action: str,
    payload: dict[str, Any],
    *,
    commander_ticket_id: str | None = None,
) -> dict[str, Any]:
    """Execute one Immortal domain action inside an active Muse Commander ticket."""
    with ImmortalStore(workspace_root) as store:
        if action == "upsert_profile":
            req_pid = payload.get("profile_id")
            existing = store.get_profile(str(req_pid)) if req_pid else None
            raw_nick = str(payload.get("nickname") or "").strip()
            eff_nick = raw_nick or (str(existing.get("nickname") or "") if existing else "")
            raw_avatar = str(payload.get("avatar_style") or "").strip()
            eff_avatar = raw_avatar or (str(existing.get("avatar_style") or "") if existing else "") or "star_robe"
            raw_persona = str(payload.get("mentor_persona") or "").strip()
            eff_persona = raw_persona or (str(existing.get("mentor_persona") or "") if existing else "") or "xiaoyao"
            profile = store.create_or_update_profile(
                nickname=eff_nick,
                profile_id=req_pid,
                avatar_style=eff_avatar,
                mentor_persona=eff_persona,
                spirit_root=payload.get("spirit_root"),
                dao_heart=payload.get("dao_heart"),
                selected_paths=payload.get("selected_paths"),
            )
            return {"profile": profile, "growth_summary": store.recompute_growth(profile["profile_id"])}

        if action == "upsert_goal":
            profile_id = str(payload.get("profile_id") or "")
            goal_id = payload.get("goal_id")
            if goal_id:
                goal = store.update_goal(
                    profile_id,
                    str(goal_id),
                    title=payload.get("title"),
                    description=payload.get("description"),
                    status=payload.get("status"),
                    dimension=payload.get("dimension"),
                    dao_path=payload.get("dao_path"),
                    target_days=payload.get("target_days"),
                )
            else:
                goal = store.create_goal(
                    profile_id,
                    title=str(payload.get("title") or ""),
                    description=str(payload.get("description") or ""),
                    dao_path=str(payload.get("dao_path") or "zhihui_dao"),
                    dimension=str(payload.get("dimension") or "lingli"),
                    target_days=int(payload.get("target_days") or 7),
                    mentor_notes=str(payload.get("mentor_notes") or ""),
                )
            return {"goal": goal}

        if action == "mentor_plan":
            profile_id = str(payload.get("profile_id") or "")
            base_url = payload.get("local_llm_base_url")
            if not (base_url is not None and str(base_url).strip()):
                base_url = payload.get("mentor_base_url")
            model_name = str(payload.get("local_llm_model") or payload.get("mentor_model") or "")
            wish = str(payload.get("wish") or "").strip()
            if not wish and profile_id:
                try:
                    active_goals = [g for g in store.list_goals(profile_id) if g.get("status") == "active"]
                    if active_goals:
                        wish = f"围绕当前目标「{active_goals[0]['title']}」安排今日三件可落地修炼功课"
                    else:
                        wish = "制定今日三件轻松可落地的修炼功课"
                except Exception:
                    wish = "制定今日三件轻松可落地的修炼功课"
            return plan_with_mentor(
                store,
                profile_id,
                wish=wish,
                create_goal=bool(payload.get("create_goal", True)),
                propose_interest_memory=bool(payload.get("propose_interest_memory", True)),
                action_date=payload.get("action_date"),
                use_local_llm=bool(payload.get("use_local_llm", True)),
                local_llm_base_url=base_url,
                local_llm_model=model_name,
            )

        if action == "mentor_review":
            profile_id = str(payload.get("profile_id") or "")
            return mentor_weekly_review(store, profile_id)

        if action == "start_local_llm":
            st = ensure_local_llm_started(store.workspace_root)
            msgs = {
                "already_running": "本地大模型已在运行",
                "started": "已运行启动脚本，模型加载约1-3分钟",
                "starting": "启动脚本已运行，模型仍在加载中",
            }
            return {"ok": bool(st) and not st.startswith("error"), "status": st or "no_runtime_config", "message": msgs.get(st, st or "未找到 config/model-runtime.json")}

        if action == "clear_mentor_messages":
            profile_id = str(payload.get("profile_id") or "")
            deleted = store.clear_mentor_messages(profile_id)
            return {"ok": True, "deleted": deleted}

        if action == "save_lore_note":
            from muse.immortal_experts import save_lore_note

            saved_path = save_lore_note(
                store.workspace_root,
                domain=str(payload.get("domain") or "misc"),
                title=str(payload.get("title") or "秘阁摘录"),
                text=str(payload.get("text") or ""),
                source=str(payload.get("source") or ""),
                tier=str(payload.get("tier") or "T4"),
            )
            return {"ok": True, "path": saved_path}

        if action == "update_lore_note":
            try:
                return update_lore_note(
                    store.workspace_root,
                    domain=str(payload.get("domain") or ""),
                    filename=str(payload.get("filename") or ""),
                    title=payload.get("title"),
                    text=payload.get("text"),
                    source=payload.get("source"),
                    tier=payload.get("tier"),
                )
            except ValueError as exc:
                return {"_immortal_error": str(exc), "_http_status": 400}
            except FileNotFoundError as exc:
                return {"_immortal_error": str(exc), "_http_status": 404}

        if action == "delete_lore_note":
            try:
                return delete_lore_note(
                    store.workspace_root,
                    domain=str(payload.get("domain") or ""),
                    filename=str(payload.get("filename") or ""),
                )
            except ValueError as exc:
                return {"_immortal_error": str(exc), "_http_status": 400}
            except FileNotFoundError as exc:
                return {"_immortal_error": str(exc), "_http_status": 404}

        if action == "export_lore_pack":
            from muse.immortal_experts import export_lore_pack

            pack = export_lore_pack(
                store.workspace_root,
                domain=str(payload.get("domain") or ""),
                pack_title=str(payload.get("pack_title") or ""),
                author=str(payload.get("author") or ""),
            )
            return {"ok": True, "pack": pack}

        if action == "import_lore_pack":
            from muse.immortal_experts import import_lore_pack

            raw_pack = payload.get("pack")
            if raw_pack is None:
                raw_pack = payload.get("pack_json")
            if raw_pack is None:
                raise ValueError("pack or pack_json is required")
            return import_lore_pack(
                store.workspace_root,
                raw_pack,
                verify_checksum=bool(payload.get("verify_checksum", True)),
            )

        if action == "import_lore_folder":
            from muse.immortal_experts import import_lore_folder

            try:
                return import_lore_folder(
                    store.workspace_root,
                    source_dir=str(payload.get("source_dir") or ""),
                    domain=str(payload.get("domain") or "classics"),
                    tier=str(payload.get("tier") or "T4"),
                    max_files=int(payload.get("max_files") or 30),
                    dry_run=bool(payload.get("dry_run", False)),
                )
            except ValueError as exc:
                return {"_immortal_error": str(exc), "_http_status": 400}

        if action == "mentor_ask":
            profile_id = str(payload.get("profile_id") or "")
            base_url = payload.get("local_llm_base_url")
            if not (base_url is not None and str(base_url).strip()):
                base_url = payload.get("mentor_base_url")
            model_name = str(payload.get("local_llm_model") or payload.get("mentor_model") or "")
            if base_url and str(base_url).strip():
                import socket as _sk
                from urllib.parse import urlsplit as _us
                _pu = _us(str(base_url).strip())
                try:
                    with _sk.create_connection((_pu.hostname or "127.0.0.1", _pu.port or 80), timeout=0.4):
                        pass
                except OSError:
                    base_url, model_name = None, ""
            boot = ensure_local_llm_started(store.workspace_root) if bool(payload.get("use_local_llm", True)) else ""
            res = ask_mentor_guidance(
                store,
                profile_id,
                question=str(payload.get("question") or ""),
                use_local_llm=bool(payload.get("use_local_llm", True)),
                local_llm_base_url=base_url,
                local_llm_model=model_name,
                mentor_persona=str(payload.get("mentor_persona") or "").strip() or None,
            )
            pm = res.get("planner_meta")
            if isinstance(pm, dict) and boot in {"started", "starting"} and pm.get("mode") != "local_llm":
                pm["fallback_reason"] = "本地大模型正在自动启动加载中（约1-3分钟），请稍后再问"
            return res

        if action == "respond_action":
            profile_id = str(payload.get("profile_id") or "")
            return store.respond_to_daily_action(
                profile_id,
                str(payload.get("action_id") or ""),
                decision=str(payload.get("decision") or ""),
                note=str(payload.get("note") or ""),
                updated_title=payload.get("updated_title"),
                updated_step=payload.get("updated_step"),
            )

        if action == "dispatch_action_ticket":
            profile_id = str(payload.get("profile_id") or "")
            action_id = str(payload.get("action_id") or "")
            store.require_active_profile(profile_id)
            act = store.get_daily_action(profile_id, action_id)
            if act is None:
                raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")

            # Enqueue a real cultivation ticket in the authoritative Commander TaskQueue.
            # Medium/high risk actions stay `waiting_approval` until a human approval credential is issued.
            risk_level = str(payload.get("risk_level") or act["risk_level"] or "low")
            if risk_level not in {"low", "medium", "high"}:
                raise ImmortalStoreError("risk_level must be low, medium, or high")
            tasks_db = _resolve_tasks_db(workspace_root, payload.get("_task_db"))
            idem_key = f"immortal-cultivation:{profile_id}:{action_id}"
            ticket_payload = {
                "kind": "immortal_cultivation_action",
                "profile_id": profile_id,
                "action_id": action_id,
                "goal_id": act["goal_id"],
                "dimension": act["dimension"],
                "concrete_step": act["concrete_step"],
                "verification_hint": act["verification_hint"],
                "risk_level": risk_level,
                "parent_commander_ticket_id": commander_ticket_id,
            }
            with TaskQueue(tasks_db) as queue:
                existing = queue.get_by_idempotency_key(idem_key)
                if existing is not None:
                    ticket = existing
                else:
                    ticket = queue.enqueue(
                        f"Immortal 修炼: {act['title']}",
                        ticket_payload,
                        priority=60,
                        workload_class="general",
                        recovery_policy="retry",
                        idempotency_key=idem_key,
                        require_approval=(risk_level in {"medium", "high"}),
                    )
            updated_action = store.attach_commander_ticket(profile_id, action_id, ticket["id"])
            return {
                "action": updated_action,
                "commander_ticket": {
                    "ticket_id": ticket["id"],
                    "status": ticket["status"],
                    "title": ticket["title"],
                    "risk_level": risk_level,
                    "requires_approval": ticket["status"] == "waiting_approval",
                },
            }

        if action == "execute_action_worker":
            profile_id = str(payload.get("profile_id") or "")
            action_id = str(payload.get("action_id") or "")
            work_notes = str(payload.get("work_notes") or "").strip()[:1500]
            store.require_active_profile(profile_id)
            act = store.get_daily_action(profile_id, action_id)
            if act is None:
                raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")
            ticket_id = act.get("commander_ticket_id")
            tasks_db = _resolve_tasks_db(workspace_root, payload.get("_task_db"))
            if not ticket_id:
                if payload.get("auto_dispatch") is True:
                    risk_level = str(payload.get("risk_level") or act.get("risk_level") or "low")
                    if risk_level not in {"low", "medium", "high"}:
                        risk_level = "low"
                    tasks_db.parent.mkdir(parents=True, exist_ok=True)
                    idem_key = f"immortal_action:{profile_id}:{action_id}"
                    with TaskQueue(tasks_db) as queue:
                        existing = queue.get_by_idempotency_key(idem_key)
                        if existing is not None:
                            ticket = existing
                        else:
                            ticket = queue.enqueue(
                                title=f"Immortal 修炼行动：{act['title']}",
                                payload={
                                    "kind": "immortal_cultivation_action",
                                    "profile_id": profile_id,
                                    "action_id": action_id,
                                    "goal_id": act["goal_id"],
                                    "dimension": act["dimension"],
                                    "concrete_step": act["concrete_step"],
                                    "verification_hint": act["verification_hint"],
                                    "risk_level": risk_level,
                                    "parent_commander_ticket_id": commander_ticket_id,
                                },
                                idempotency_key=idem_key,
                                require_approval=(risk_level in {"medium", "high"}),
                            )
                    act = store.attach_commander_ticket(profile_id, action_id, ticket["id"])
                    ticket_id = ticket["id"]
                    if ticket["status"] == "waiting_approval":
                        return {
                            "action": act,
                            "commander_ticket_id": ticket_id,
                            "commander_ticket_status": "waiting_approval",
                            "requires_user_approval": True,
                        }
                else:
                    raise ImmortalStoreError("action must be dispatched to Commander before worker execution")

            if not tasks_db.is_file():
                raise ImmortalStoreError("Commander TaskQueue database not found")

            worker_id = "immortal_local_worker"
            with TaskQueue(tasks_db) as queue:
                ticket = queue.get(ticket_id)
                if ticket is None:
                    raise ImmortalStoreError(f"commander ticket not found: {ticket_id}")
                if ticket["status"] == "waiting_approval":
                    raise ImmortalAccessError(
                        f"commander ticket {ticket_id} is waiting_approval; approve via /api/v1/control/approvals/{ticket_id}/decide first"
                    )
                if ticket["status"] in {"cancelled", "failed"}:
                    raise ImmortalStoreError(f"commander ticket {ticket_id} is {ticket['status']} and cannot execute")
                artifact_dir = Path(workspace_root) / "data" / "immortal" / "artifacts" / profile_id
                artifact_dir.mkdir(parents=True, exist_ok=True)
                artifact_file = artifact_dir / f"{action_id}.md"

                if ticket["status"] == "succeeded" and payload.get("regenerate") is not True:
                    existing_res = ticket.get("result") if isinstance(ticket.get("result"), dict) else {}
                    draft_txt = artifact_file.read_text(encoding="utf-8", errors="ignore") if artifact_file.is_file() else ""
                    return {
                        "action": act,
                        "commander_ticket_id": ticket_id,
                        "commander_ticket_status": "succeeded",
                        "worker_id": worker_id,
                        "artifact_path": existing_res.get("artifact_path"),
                        "artifact_abs_path": str(artifact_file),
                        "artifact_sha256": existing_res.get("artifact_sha256"),
                        "evidence_ref": existing_res.get("evidence_ref"),
                        "draft_content": draft_txt,
                        "draft_mode": existing_res.get("draft_mode") or "offline_template",
                        "already_executed": True,
                        "requires_user_confirmation": True,
                    }

                need_claim = ticket["status"] != "succeeded"
                if need_claim:
                    claimed = queue.claim_next(worker_id=worker_id, task_id=ticket_id)
                    if claimed is None:
                        raise ImmortalStoreError(f"commander ticket {ticket_id} could not be claimed (status={ticket['status']})")

                ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                approval_info = (ticket.get("payload") or {}).get("_approval") or {}
                use_llm = bool(payload.get("use_local_llm") or payload.get("auto_dispatch") or payload.get("regenerate"))
                llm_draft, draft_mode, draft_model = (
                    _generate_action_draft_via_llm(store, profile_id, act)
                    if use_llm
                    else ("", "offline_template", "")
                )
                lines = [
                    f"# 护法分身草稿：{act['title']}",
                    "",
                    f"- 生成方式：`{draft_mode}`" + (f"（{draft_model}）" if draft_model else ""),
                    f"- 生成时间（UTC）：`{ts}`",
                    f"- 修炼维度：`{act['dimension']}`",
                ]
                if approval_info.get("approved_by"):
                    lines.append(f"- approved_by: `{approval_info['approved_by']}`")
                lines.extend([
                    "",
                    "## 功课要求",
                    act["concrete_step"],
                    "",
                ])
                if llm_draft:
                    lines.extend(["## 分身代拟正文草稿", "", llm_draft, ""])
                else:
                    lines.extend([
                        "## 核验标准",
                        act["verification_hint"],
                        "",
                        "（注：当前本地大模型未在线，已先生成结构化占位草稿；待模型在线后可点击「重拟」。）",
                    ])
                if work_notes:
                    lines.extend(["", "## 实作记录", work_notes])
                full_markdown = "\n".join(lines) + "\n"
                artifact_bytes = full_markdown.encode("utf-8")
                artifact_file.write_bytes(artifact_bytes)
                artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
                rel_path = artifact_file.relative_to(Path(workspace_root)).as_posix()
                evidence_ref = f"artifact:{rel_path}#sha256:{artifact_sha256[:16]}"

                if need_claim:
                    queue.finish(
                        ticket_id,
                        status="succeeded",
                        worker_id=worker_id,
                        result={
                            "artifact_path": rel_path,
                            "artifact_sha256": artifact_sha256,
                            "bytes": len(artifact_bytes),
                            "evidence_ref": evidence_ref,
                            "draft_mode": draft_mode,
                            "draft_model": draft_model,
                            "executed_at_utc": ts,
                        },
                    )

            return {
                "action": act,
                "commander_ticket_id": ticket_id,
                "commander_ticket_status": "succeeded",
                "worker_id": worker_id,
                "artifact_path": rel_path,
                "artifact_abs_path": str(artifact_file),
                "artifact_sha256": artifact_sha256,
                "evidence_ref": evidence_ref,
                "draft_content": full_markdown,
                "draft_mode": draft_mode,
                "draft_model": draft_model,
                "already_executed": not need_claim,
                "requires_user_confirmation": True,
            }

        if action == "complete_action":
            profile_id = str(payload.get("profile_id") or "")
            action_id = str(payload.get("action_id") or "")
            evidence_ref = str(payload.get("evidence_ref") or payload.get("evidence_summary") or "").strip()
            if not evidence_ref:
                raise ImmortalStoreError("evidence_ref is required to confirm real action completion")
            store.require_active_profile(profile_id)
            act = store.get_daily_action(profile_id, action_id)
            if act is None:
                raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")

            # If a linked Commander ticket exists and is still queued, mark it completed with evidence
            # (never bypassing waiting_approval tickets without approval!).
            ticket_id = act.get("commander_ticket_id")
            ticket_status_after: str | None = None
            if ticket_id:
                tasks_db = _resolve_tasks_db(workspace_root, payload.get("_task_db"))
                if tasks_db.is_file():
                    with TaskQueue(tasks_db) as queue:
                        t = queue.get(ticket_id)
                        if t is not None:
                            if t["status"] == "waiting_approval":
                                raise ImmortalAccessError(
                                    f"commander ticket {ticket_id} is waiting_approval and cannot be completed without approval"
                                )
                            if t["status"] == "queued":
                                claimed = queue.claim_next(worker_id=f"immortal:{profile_id}", task_id=ticket_id)
                                if claimed is not None:
                                    queue.finish(
                                        ticket_id,
                                        status="succeeded",
                                        worker_id=f"immortal:{profile_id}",
                                        result={"evidence_ref": evidence_ref, "confirmed_by": f"profile:{profile_id}"},
                                    )
                            refreshed = queue.get(ticket_id)
                            ticket_status_after = refreshed["status"] if refreshed else None

            updated_action = store.mark_action_completed(profile_id, action_id, evidence_ref)
            idem_key = str(payload.get("idempotency_key") or f"complete:{profile_id}:{action_id}")
            source_ref = f"ticket:{ticket_id}" if ticket_id else f"action:{action_id}"
            auth_ref = (
                f"commander_ticket:{commander_ticket_id}"
                if commander_ticket_id
                else f"profile:{profile_id}:user_confirm"
            )
            event_type = str(payload.get("event_type") or "user_completed")
            if event_type not in {"user_completed", "user_confirmed", "external_verified", "project_milestone"}:
                raise ImmortalStoreError("invalid completion event_type")
            verification_status = "external_verified" if event_type == "external_verified" else "user_confirmed"

            ledger = store.record_growth_event(
                profile_id=profile_id,
                idempotency_key=idem_key,
                actor_kind="user",
                event_type=event_type,
                source_type="user_action",
                source_ref=source_ref,
                dimension=act["dimension"],
                evidence_ref=evidence_ref,
                authorization_ref=auth_ref,
                verification_status=verification_status,
                reason=f"完成修炼行动「{act['title']}」：{evidence_ref[:140]}",
                goal_id=act["goal_id"],
                action_id=action_id,
            )

            philosophy_result = None
            if payload.get("distill_to_philosophy") is True and str(payload.get("reflection") or "").strip():
                philosophy_result = distill_growth_to_philosophy(
                    store,
                    profile_id,
                    event_id=ledger["event"]["event_id"],
                    reflection=str(payload["reflection"]),
                    user_authorized=True,
                )

            return {
                "action": updated_action,
                "commander_ticket_status": ticket_status_after,
                "event": ledger["event"],
                "deduplicated": ledger["deduplicated"],
                "growth_summary": ledger["growth_summary"],
                "philosophy": philosophy_result,
            }

        if action == "record_growth_event":
            profile_id = str(payload.get("profile_id") or "")
            event_type = str(payload.get("event_type") or "")
            reason = str(payload.get("reason") or "")
            idem_key = str(payload.get("idempotency_key") or "").strip() or (
                f"ui:{profile_id}:{event_type}:{uuid.uuid4().hex[:12]}"
            )
            source_type = str(payload.get("source_type") or "").strip() or "user_action"
            source_ref = str(payload.get("source_ref") or "").strip() or f"ui:{event_type or 'event'}"
            evidence_ref = str(
                payload.get("evidence_ref")
                or payload.get("evidence_summary")
                or reason
                or ("用户主动休养记录" if event_type == "user_rest_or_decline" else "")
            ).strip()
            verification_status = str(payload.get("verification_status") or "").strip() or "user_confirmed"
            return store.record_growth_event(
                profile_id=profile_id,
                idempotency_key=idem_key,
                actor_kind=str(payload.get("actor_kind") or "user"),
                event_type=event_type,
                source_type=source_type,
                source_ref=source_ref,
                dimension=str(payload.get("dimension") or "lingli"),
                evidence_ref=evidence_ref,
                authorization_ref=str(
                    payload.get("authorization_ref")
                    or (f"commander_ticket:{commander_ticket_id}" if commander_ticket_id else "")
                ),
                verification_status=verification_status,
                reason=reason,
                goal_id=payload.get("goal_id"),
                action_id=payload.get("action_id"),
            )

        if action == "revoke_growth_event":
            return store.revoke_growth_event(
                str(payload.get("profile_id") or ""),
                str(payload.get("event_id") or ""),
                reason=str(payload.get("reason") or ""),
            )

        if action == "distill_philosophy":
            return distill_growth_to_philosophy(
                store,
                str(payload.get("profile_id") or ""),
                event_id=str(payload.get("event_id") or ""),
                reflection=str(payload.get("reflection") or ""),
                user_authorized=bool(payload.get("user_authorized", False)),
            )

        if action == "propose_memory":
            profile_id = str(payload.get("profile_id") or "")
            store.require_active_profile(profile_id)
            store.memory_db.parent.mkdir(parents=True, exist_ok=True)
            with DualTrackMemory(store.memory_db) as dtm:
                cand = dtm.propose_user_promotion(
                    str(payload.get("content") or ""),
                    source=str(payload.get("source") or "immortal_agent"),
                    tag=str(payload.get("tag") or "interpretation"),
                    kind=str(payload.get("kind") or "interest"),
                    project=store._memory_project_key(profile_id),
                    confidence=float(payload.get("confidence", 0.6)),
                )
            return {"candidate": cand}

        if action == "confirm_memory":
            profile_id = str(payload.get("profile_id") or "")
            store.require_active_profile(profile_id)
            candidate_id = int(payload.get("candidate_id"))
            with DualTrackMemory(store.memory_db) as dtm:
                cand = dtm.store.get_candidate(candidate_id)
                if cand is None or cand["project"] != store._memory_project_key(profile_id):
                    raise ImmortalAccessError(f"candidate {candidate_id} does not belong to profile {profile_id}")
                approved = dtm.confirm_promotion(candidate_id, approved_by=f"user:{profile_id}")
            return {"approved": approved}

        if action == "retract_memory":
            return store.retract_user_memory(
                str(payload.get("profile_id") or ""),
                int(payload.get("memory_id")),
            )

        if action == "delete_profile":
            return store.delete_or_deactivate_profile(
                str(payload.get("profile_id") or ""),
                mode=str(payload.get("mode") or ""),
                confirmation_phrase=str(payload.get("confirmation_phrase") or ""),
            )

        if action == "capture_knowledge":
            return capture_immortal_knowledge(
                store,
                str(payload.get("profile_id") or ""),
                title=str(payload.get("title") or ""),
                summary=str(payload.get("summary") or ""),
                node_type=str(payload.get("node_type") or "idea"),
                event_id=payload.get("event_id"),
                evidence_ref=str(payload.get("evidence_ref") or ""),
            )

        if action == "propose_improvement":
            return propose_method_improvement(
                store,
                str(payload.get("profile_id") or ""),
                title=str(payload.get("title") or ""),
                problem=str(payload.get("problem") or ""),
                hypothesis=str(payload.get("hypothesis") or ""),
                baseline_metric=str(payload.get("baseline_metric") or ""),
                target_metric=str(payload.get("target_metric") or ""),
                priority=int(payload.get("priority") or 60),
            )

        if action == "sync_money_milestone":
            return sync_real_money_milestone(
                store,
                str(payload.get("profile_id") or ""),
                order_id=str(payload.get("order_id") or ""),
                dimension=str(payload.get("dimension") or "liliang"),
            )

        if action == "run_tiandao_simulator":
            return simulate_tiandao_paths(
                store,
                str(payload.get("profile_id") or ""),
                wish=str(payload.get("wish") or ""),
                weekly_hours=int(payload.get("weekly_hours") or 5),
                horizon_weeks=int(payload.get("horizon_weeks") or 4),
                dimension=str(payload.get("dimension") or "lingli"),
                record_simulation_event=bool(payload.get("record_simulation_event", True)),
            )

        if action == "generate_chronicle":
            return generate_breakthrough_chronicle(
                store,
                str(payload.get("profile_id") or ""),
                topic=str(payload.get("topic") or ""),
                platform=str(payload.get("platform") or "douyin"),
                language=str(payload.get("language") or "zh-CN"),
                dispatch_video_factory=bool(payload.get("dispatch_video_factory", False)),
                task_db=payload.get("_task_db"),
            )

        if action == "execute_chronicle":
            return execute_chronicle_video_handoff(
                store,
                str(payload.get("profile_id") or ""),
                ticket_id=str(payload.get("ticket_id") or ""),
                task_db=payload.get("_task_db"),
            )

        if action == "scan_local_evidence":
            return scan_local_git_evidence_candidates(
                store,
                str(payload.get("profile_id") or ""),
                max_commits=int(payload.get("max_commits") or 5),
                dimension=str(payload.get("dimension") or "lingli"),
            )

        if action == "confirm_local_evidence":
            return confirm_external_evidence_candidate(
                store,
                str(payload.get("profile_id") or ""),
                candidate_event_id=str(payload.get("candidate_event_id") or ""),
                dimension=payload.get("dimension"),
            )

        if action == "mentor_obstacle":
            return resolve_heart_demon_trial(
                store,
                str(payload.get("profile_id") or ""),
                obstacle_kind=str(payload.get("obstacle_kind") or "procrastination"),
                context_note=str(payload.get("context_note") or ""),
                create_micro_action=bool(payload.get("create_micro_action", True)),
                choose_rest=bool(payload.get("choose_rest", False)),
            )

        if action == "scan_local_artifacts":
            return scan_local_artifact_candidates(
                store,
                str(payload.get("profile_id") or ""),
                subdir=str(payload.get("subdir") or "docs"),
                max_files=int(payload.get("max_files") or 6),
                dimension=str(payload.get("dimension") or "linggan"),
            )

        if action == "generate_growth_report":
            return generate_growth_portfolio_report(
                store,
                str(payload.get("profile_id") or ""),
            )

        if action == "join_sect_challenge":
            return join_sect_challenge(
                store,
                str(payload.get("profile_id") or ""),
                sect_id=str(payload.get("sect_id") or ""),
            )

        if action == "export_method_pack":
            return export_method_pack(
                store,
                str(payload.get("profile_id") or ""),
                pack_title=str(payload.get("pack_title") or ""),
            )

        if action == "import_method_pack":
            return audit_and_import_method_pack(
                store,
                str(payload.get("profile_id") or ""),
                pack=payload.get("pack") if isinstance(payload.get("pack"), dict) else {},
                dry_run=bool(payload.get("dry_run", False)),
            )

        if action == "import_local_connector":
            return import_local_connector_data(
                store,
                str(payload.get("profile_id") or ""),
                connector_type=str(payload.get("connector_type") or "local_ics_calendar"),
                raw_content=str(payload.get("raw_content") or ""),
                consent_granted=bool(payload.get("consent_granted", False)),
                scope=str(payload.get("scope") or "minimal_read_only"),
                dimension=str(payload.get("dimension") or ""),
            )

        if action == "revoke_local_connector":
            return revoke_local_connector(
                store,
                str(payload.get("profile_id") or ""),
                connector_id=str(payload.get("connector_id") or ""),
                revoke_unverified_candidates=bool(payload.get("revoke_unverified_candidates", True)),
            )

        if action == "found_custom_sect":
            return found_custom_sect(
                store,
                str(payload.get("profile_id") or ""),
                name=str(payload.get("name") or ""),
                dao_path=str(payload.get("dao_path") or "yangsheng_dao"),
                dimension=str(payload.get("dimension") or "yangqi"),
                creed=str(payload.get("creed") or ""),
                challenge_title=str(payload.get("challenge_title") or ""),
            )

        if action == "recruit_sect_disciple":
            return recruit_sect_disciple(
                store,
                str(payload.get("profile_id") or ""),
                sect_id=str(payload.get("sect_id") or ""),
                disciple_name=str(payload.get("disciple_name") or ""),
                disciple_kind=str(payload.get("disciple_kind") or "local_member"),
                role_title=str(payload.get("role_title") or "记名弟子"),
                bound_agent_id=str(payload.get("bound_agent_id") or ""),
                note=str(payload.get("note") or ""),
            )

        if action == "dismiss_sect_disciple":
            return dismiss_sect_disciple(
                store,
                str(payload.get("profile_id") or ""),
                disciple_id=str(payload.get("disciple_id") or ""),
            )

    raise ImmortalStoreError(f"unsupported immortal action: {action}")


def handle_immortal(
    method: str,
    path: str,
    query: str,
    raw_body: bytes,
    workspace_root: str | Path,
    *,
    task_db: str | Path | None = None,
) -> tuple[int, dict[str, Any]]:
    """Handle GET/POST requests under `/api/v1/immortal/*`."""
    qs = parse_qs(query or "")
    profile_id = (qs.get("profile_id", [None])[0] or "").strip() or None

    if method == "GET":
        try:
            with ImmortalStore(workspace_root) as store:
                if path == "/api/v1/immortal/profiles":
                    include_inactive = qs.get("include_inactive", ["0"])[0] in {"1", "true", "yes"}
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "profiles": store.list_profiles(include_inactive=include_inactive),
                    }

                if path == "/api/v1/immortal/avatars":
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "avatars_report": _cached_avatars_report(workspace_root, force_refresh=True),
                    }

                if path == "/api/v1/immortal/tickets":
                    status_filter = (qs.get("status", [""])[0] or "").strip().lower()
                    try:
                        limit_param = max(1, min(int((qs.get("limit", ["25"])[0] or "25")), 60))
                    except ValueError:
                        limit_param = 25
                    tasks_db_path = _resolve_tasks_db(workspace_root, task_db)
                    counts = {
                        "waiting_approval": 0,
                        "queued": 0,
                        "running": 0,
                        "succeeded": 0,
                        "failed": 0,
                        "total": 0,
                    }
                    if not tasks_db_path.is_file():
                        return 200, {
                            "api_version": 1,
                            "ok": True,
                            "tickets": [],
                            "counts": counts,
                        }
                    with TaskQueue(tasks_db_path) as queue:
                        raw_tasks = queue.list_tasks(limit=200)
                    tickets_out: list[dict[str, Any]] = []
                    for t in raw_tasks:
                        st = str(t.get("status") or "").lower()
                        counts["total"] += 1
                        if st in counts:
                            counts[st] += 1
                        if status_filter and status_filter != "all" and st != status_filter:
                            continue
                        if len(tickets_out) < limit_param:
                            tickets_out.append(
                                {
                                    "task_id": str(t.get("task_id") or t.get("id") or ""),
                                    "title": str(t.get("title") or "")[:160],
                                    "kind": str(t.get("kind") or ""),
                                    "status": st,
                                    "risk_level": str(t.get("risk_level") or "low"),
                                    "created_at": str(t.get("created_at") or ""),
                                    "updated_at": str(t.get("updated_at") or ""),
                                    "worker_id": str(t.get("worker_id") or ""),
                                }
                            )
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "tickets": tickets_out,
                        "counts": counts,
                    }

                if path == "/api/v1/immortal/actions/draft":
                    act_id = (qs.get("action_id", [None])[0] or "").strip()
                    if not profile_id or not act_id:
                        return 400, {"ok": False, "error": "profile_id and action_id are required"}
                    act = store.get_daily_action(profile_id, act_id)
                    if act is None:
                        return 404, {"ok": False, "error": f"action {act_id} not found"}
                    af = Path(workspace_root) / "data" / "immortal" / "artifacts" / profile_id / f"{act_id}.md"
                    if not af.is_file():
                        return 404, {"ok": False, "error": "草稿文件尚未生成，请先点击「分身」"}
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "title": act["title"],
                        "artifact_path": af.relative_to(Path(workspace_root)).as_posix(),
                        "artifact_abs_path": str(af),
                        "draft_content": af.read_text(encoding="utf-8", errors="ignore"),
                    }

                if path == "/api/v1/immortal/mentor/models":
                    ensure_local_llm_started(workspace_root)
                    custom_base = (qs.get("base_url", [None])[0] or "").strip() or None
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        **discover_local_mentor_models(workspace_root, custom_base_url=custom_base),
                    }

                if path == "/api/v1/immortal/mentor/lore/note":
                    dom_param = (qs.get("domain", [""])[0] or "").strip()
                    fname_param = (qs.get("filename", [""])[0] or "").strip()
                    try:
                        note = read_lore_note(
                            workspace_root, domain=dom_param, filename=fname_param
                        )
                    except ValueError as exc:
                        return 400, {"api_version": 1, "ok": False, "error": str(exc)}
                    except FileNotFoundError as exc:
                        return 404, {"api_version": 1, "ok": False, "error": str(exc)}
                    return 200, {"api_version": 1, "ok": True, "note": note}

                if path == "/api/v1/immortal/mentor/lore":
                    q_param = (qs.get("q", [""])[0] or "").strip()
                    persona_param = (qs.get("persona", [""])[0] or "").strip()
                    domain_param = (qs.get("domain", [""])[0] or "").strip()
                    stats = get_lore_index_stats(workspace_root)
                    notes = list_lore_notes(workspace_root, limit=60, domain=domain_param)
                    search_res = (
                        search_lore(workspace_root, q_param, persona=persona_param, limit=8)
                        if q_param
                        else {
                            "query": "",
                            "stats": stats,
                            "user_hits": [],
                            "builtin_hits": [],
                            "hybrid_hits": [],
                            "rerank_backend": "empty",
                        }
                    )
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "stats": stats,
                        "notes": notes,
                        "query": q_param,
                        "user_hits": search_res["user_hits"],
                        "builtin_hits": search_res["builtin_hits"],
                        "hybrid_hits": search_res.get("hybrid_hits", []),
                        "rerank_backend": search_res.get("rerank_backend", "empty"),
                    }

                if path == "/api/v1/immortal/sect/catalog":
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        **get_sect_catalog(),
                    }

                # Resolve target profile (explicit profile_id or first active local owner profile)
                active_profiles = store.list_profiles(include_inactive=False)
                selected_profile = (
                    store.get_profile(profile_id)
                    if profile_id
                    else (active_profiles[0] if active_profiles else None)
                )

                if path == "/api/v1/immortal/snapshot":
                    if selected_profile is None:
                        return 200, {
                            "api_version": 1,
                            "ok": True,
                            "needs_onboarding": True,
                            "profile": None,
                            "profiles": active_profiles,
                            "dimensions_meta": list(DIMENSIONS),
                            "dao_paths": list(TWELVE_DAO_PATHS),
                            "mentor_personas": list(MENTOR_PERSONAS.values()),
                            "lore_stats": get_lore_index_stats(workspace_root),
                            "avatars_report": _cached_avatars_report(workspace_root),
                            "rule_version": RULE_VERSION,
                            "confirmation_phrases": {
                                "deactivate": CONFIRM_DEACTIVATE_PHRASE,
                                "hard_delete": CONFIRM_HARD_DELETE_PHRASE,
                            },
                        }
                    pid = selected_profile["profile_id"]
                    growth_summary = store.recompute_growth(pid)
                    goals = store.list_goals(pid)
                    active_goals_count = sum(1 for g in goals if g.get("status") == "active")
                    actions = _enrich_actions_with_tickets(
                        workspace_root,
                        store.list_daily_actions(pid, limit=30),
                        task_db=task_db,
                    )
                    mem = store._list_profile_memories(pid)
                    phil = store._list_profile_philosophy(pid)
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "needs_onboarding": False,
                        "profile": selected_profile,
                        "profiles": active_profiles,
                        "growth_summary": growth_summary,
                        "goals": goals,
                        "daily_actions": actions,
                        "timeline": store.list_growth_events(pid, limit=80, include_revoked=True),
                        "weekly_summary": store.build_weekly_summary(
                            pid,
                            growth_summary=growth_summary,
                            active_goals_count=active_goals_count,
                        ),
                        "user_memories": mem["user_track"],
                        "memory_candidates": mem["pending_candidates"],
                        "mentor_messages": store.list_mentor_messages(pid, limit=20),
                        "connectors": store.list_connectors(pid),
                        "sect_catalog": get_sect_catalog()["sects"],
                        "custom_sects": store.list_custom_sects(pid),
                        "sect_founding_status": compute_sect_founding_status(
                            store, pid, growth_summary=growth_summary
                        ),
                        "philosophy_experiences": phil,
                        "ecosystem": build_ecosystem_snapshot(workspace_root, pid),
                        "data_inventory": store.get_data_inventory(
                            pid, profile=selected_profile, mem=mem, phil=phil
                        ),
                        "avatars_report": _cached_avatars_report(workspace_root),
                        "dimensions_meta": list(DIMENSIONS),
                        "dao_paths": list(TWELVE_DAO_PATHS),
                        "mentor_personas": list(MENTOR_PERSONAS.values()),
                        "lore_stats": get_lore_index_stats(workspace_root),
                        "rule_version": RULE_VERSION,
                        "confirmation_phrases": {
                            "deactivate": CONFIRM_DEACTIVATE_PHRASE,
                            "hard_delete": CONFIRM_HARD_DELETE_PHRASE,
                        },
                    }

                if selected_profile is None:
                    return 404, {"error": "immortal profile not found"}
                pid = selected_profile["profile_id"]

                if path == "/api/v1/immortal/timeline":
                    tl_growth = store.recompute_growth(pid)
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "profile_id": pid,
                        "growth_summary": tl_growth,
                        "weekly_summary": store.build_weekly_summary(
                            pid, growth_summary=tl_growth
                        ),
                        "events": store.list_growth_events(pid, limit=150, include_revoked=True),
                    }

                if path == "/api/v1/immortal/data/inventory":
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "inventory": store.get_data_inventory(pid),
                    }

                if path == "/api/v1/immortal/data/export":
                    exported = store.export_profile_bundle(pid)
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        **exported,
                    }

                return 404, {"error": f"unknown immortal endpoint: {path}"}
        except LookupError as exc:
            return 404, {"error": str(exc)}
        except ImmortalAccessError as exc:
            return 403, {"error": str(exc)}
        except ImmortalStoreError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"immortal read error: {type(exc).__name__}"}

    if method == "POST":
        action = _POST_ACTION_MAP.get(path)
        if not action:
            return 404, {"error": f"unknown immortal write endpoint: {path}"}
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 400, {"error": "invalid JSON body"}
        if not isinstance(body, dict):
            return 400, {"error": "JSON object body required"}

        body.pop("_task_db", None)
        if task_db is not None:
            body["_task_db"] = str(task_db)
        request_key = str(body.pop("request_key", "") or f"immortal-{action}-{uuid.uuid4().hex[:12]}")
        risk_override: str | None = None
        if action == "delete_profile":
            mode = str(body.get("mode") or "")
            phrase = str(body.get("confirmation_phrase") or "")
            expected_phrase = (
                CONFIRM_HARD_DELETE_PHRASE if mode == "hard_delete"
                else CONFIRM_DEACTIVATE_PHRASE if mode == "deactivate"
                else ""
            )
            if not expected_phrase:
                return 400, {"error": "mode must be 'deactivate' or 'hard_delete'"}
            if phrase != expected_phrase:
                return 403, {"error": f"confirmation_phrase must equal {expected_phrase}"}
            risk_override = "low"

        elif action == "delete_lore_note":
            if not str(body.get("domain") or "").strip() or not str(body.get("filename") or "").strip():
                return 400, {"error": "domain and filename are required"}
            risk_override = "low"

        ticket_title = (
            "Muse Immortal: profile_lifecycle"
            if action == "delete_profile"
            else "Muse Immortal: lore_note_cleanup"
            if action == "delete_lore_note"
            else f"Muse Immortal: {action}"
        )
        ticket_objective = (
            "Execute user-confirmed Muse Immortal profile lifecycle request under MuseCommander governance"
            if action == "delete_profile"
            else "Execute user-confirmed Muse Immortal private lore note removal under MuseCommander governance"
            if action == "delete_lore_note"
            else f"Execute Muse Immortal action '{action}' under MuseCommander governance"
        )
        outcome = submit_and_wait(
            workspace_root,
            handler=HANDLER_IMMORTAL,
            route_args={"action": action, "payload": body},
            title=ticket_title,
            objective=ticket_objective,
            request_key=request_key,
            risk_override=risk_override,
            wait_seconds=180.0 if action in {"mentor_ask", "mentor_plan", "mentor_review", "mentor_obstacle", "execute_action_worker"} else 30.0,
        )
        if outcome["status"] == "succeeded":
            out_data = outcome["output"]
            if isinstance(out_data, dict) and "_immortal_error" in out_data:
                return int(out_data.get("_http_status") or 400), {
                    "error": str(out_data["_immortal_error"]),
                    "ticket_id": outcome["ticket_id"],
                }
            return 200, {
                "api_version": 1,
                "ok": True,
                "action": action,
                "ticket_id": outcome["ticket_id"],
                "receipt_sha256": outcome["receipt_sha256"],
                "result": out_data,
            }
        if outcome["status"] == "pending_approval":
            return 202, {
                "api_version": 1,
                "ok": False,
                "status": "pending_approval",
                "ticket_id": outcome["ticket_id"],
                "detail": "action requires human approval",
            }
        if outcome.get("gate"):
            return 409, {"error": "commander gate closed", "gate": outcome["gate"], "ticket_id": outcome["ticket_id"]}
        detail = str(outcome.get("detail") or outcome.get("error_code") or f"immortal action failed ({outcome['status']})")
        status_code = 403 if ("permission" in detail.casefold() or "not accessible" in detail.casefold() or "confirmation_phrase" in detail.casefold() or "waiting_approval" in detail.casefold() or "开宗立派" in detail) else 400
        return status_code, {"error": detail, "ticket_id": outcome["ticket_id"]}

    return 405, {"error": "method not allowed"}
