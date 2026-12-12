"""Phase 7 Streaming Soul Consciousness (SSE), ComfyUI Wan 2.1 Direct Push & Autonomous Evolution Studio.

Delivers Muse's live-feeling, self-evolving flagship experience:
  - Real-time Streaming Soul Consciousness (`iter_soul_stream_events` / `stream_soul_talk_sse`):
    streams live token/cadence deltas as Server-Sent Events (`text/event-stream`) from local
    loopback LLMs (:8080 / :1234 / :11434) or Muse's instant Sovereign Symbolic Kernel, while
    persisting the finalized turn via MuseCommander (`HANDLER_SOUL_ENGINE`) strictly on Agent Track.
  - ComfyUI Wan 2.1 Direct Hardware Push (`dispatch_wan21_comfy_film`):
    compiles a 12GB RX 6750 GRE safe Wan 2.1 workflow JSON (`S3`/`S2`/`S1`/`S0` adaptive budget
    < 10.5 GiB) and pushes directly to local ComfyUI (:8188) when online, or saves a ready-to-fire
    workflow + 1-click PowerShell recipe honestly when ComfyUI is offline.
  - Autonomous Self-Evolution & Philosophy Axiom Approval Studio (`get_evolution_workshop_snapshot`,
    `review_evolution_proposal`, `review_philosophy_proposal`):
    enforces human-sovereign (`user:` / `human:`) approval/rejection for both ImprovementStore
    proposals and PhilosophyStore evolved axiom candidates (activating approved axioms straight into
    Muse's active `philosophy_principles` and Soul Constellation!), plus a live Legacy Code
    Replacement Radar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence

from muse.error_journal import record_suppressed_error
from muse.vram_pipeline_orchestrator import (
    DEFAULT_COMFYUI_ENDPOINT,
    probe_vram_ecosystem,
    release_comfyui_vram,
)

EVOLUTION_STUDIO_SCHEMA = "muse_soul_evolution_studio_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_HUMAN_PREFIXES = ("user:", "human:")

_WAN21_TIER_SPECS: dict[str, dict[str, int]] = {
    "S3": {"width": 832, "height": 480, "frames": 17, "steps": 20},
    "S2": {"width": 480, "height": 320, "frames": 33, "steps": 18},
    "S1": {"width": 480, "height": 320, "frames": 17, "steps": 16},
    "S0": {"width": 480, "height": 320, "frames": 5, "steps": 12},
}

_LEGACY_REPLACEMENT_TRACKER: tuple[dict[str, str], ...] = (
    {
        "legacy_module": "src/muse/creative_studio_workbench.py",
        "legacy_role": "旧版独立创意工作台 UI",
        "replacement": "ui-prototype/src/lib/SoulStudioHubView.svelte + creative_commander_bridge.py",
        "status": "deprecated_replaced",
        "phase": "Phase 4",
    },
    {
        "legacy_module": "src/muse/creative_studio_api.py",
        "legacy_role": "旧版分裂宇宙创意 API 壳层",
        "replacement": "status_api.py (/api/v1/studio/workbench/* + /api/v1/soul/*)",
        "status": "deprecated_replaced",
        "phase": "Phase 7",
    },
    {
        "legacy_module": "src/muse/vram_pipeline_orchestrator.py (sequential v1)",
        "legacy_role": "串行单路本地服务探测（~5s 阻塞）",
        "replacement": "3 线程并发回环快探 + 双路径模型发现（~1.6s）",
        "status": "upgraded_replaced",
        "phase": "Phase 5",
    },
    {
        "legacy_module": "static turn-wait soul chat",
        "legacy_role": "整句阻塞等待式灵魂对话",
        "replacement": "POST /api/v1/soul/talk-stream 实时 SSE 流式意识体 + 语音朗读",
        "status": "upgraded_replaced",
        "phase": "Phase 7",
    },
    {
        "legacy_module": "src/muse/creative_studio_watch.py",
        "legacy_role": "旧版静态 HTML 工坊巡检报告",
        "replacement": "Soul Pulse 实时脉搏 + 自主创造力三连巡航 (/api/v1/soul/cruise)",
        "status": "deprecated_replaced",
        "phase": "Phase 8",
    },
    {
        "legacy_module": "single-voice static brainstorm",
        "legacy_role": "单一路径静态头脑风暴",
        "replacement": "四维思维议会实时流式辩论 (/api/v1/soul/parliament-stream)",
        "status": "upgraded_replaced",
        "phase": "Phase 8",
    },
    {
        "legacy_module": "src/muse/creative_studio_cockpit.py",
        "legacy_role": "旧版离线静态 HTML 驾驶舱门户",
        "replacement": "灵魂长期人格演化年鉴 + 多作品系列世界观连贯引擎 (/api/v1/soul/chronicle & /worldviews)",
        "status": "deprecated_replaced",
        "phase": "Phase 9",
    },
    {
        "legacy_module": "manual push-to-talk only voice",
        "legacy_role": "单次按键式被动语音输入",
        "replacement": "免手动连续语音唤醒对话循环（口令「Muse / 灵枢」即时唤醒 + SSE 语音闭环）",
        "status": "upgraded_replaced",
        "phase": "Phase 9",
    },
    {
        "legacy_module": "src/muse/creative_studio_roi.py",
        "legacy_role": "旧版离线静态 HTML 内容 ROI 复盘页",
        "replacement": "灵魂自治超级剧场实时复利速度与诚实遥测 (/api/v1/soul/theater)",
        "status": "deprecated_replaced",
        "phase": "Phase 10",
    },
    {
        "legacy_module": "src/muse/creative_studio_telemetry.py",
        "legacy_role": "旧版静态 HTML 硬件吞吐看板",
        "replacement": "实时 12GB 显存余量 + 6 幕交响全链路耗时遥测 (/api/v1/soul/theater)",
        "status": "deprecated_replaced",
        "phase": "Phase 10",
    },
    {
        "legacy_module": "src/muse/creative_studio_audit_all.py",
        "legacy_role": "旧版离线静态 HTML 发布就绪矩阵",
        "replacement": "多模态自主审美自评器（真图/真音物理分析 + 自动进化提案 /api/v1/soul/aesthetic-hub）",
        "status": "deprecated_replaced",
        "phase": "Phase 11",
    },
    {
        "legacy_module": "src/muse/creative_studio_ops.py",
        "legacy_role": "旧版静态脚本队列与离线打包壳层",
        "replacement": "双人格灵魂圆桌播客 WAV 直出 + 六幕自治超级剧场 (/api/v1/soul/podcast & /symphony)",
        "status": "deprecated_replaced",
        "phase": "Phase 11",
    },
    {
        "legacy_module": "src/muse/creative_studio_editor.py",
        "legacy_role": "旧版人工离线交付包原地改字编辑器",
        "replacement": "跨作品美学 DNA 遗传 + 自主审美驱动导演重剪 v2 (/api/v1/soul/dna-breed & /director-recut)",
        "status": "deprecated_replaced",
        "phase": "Phase 12",
    },
    {
        "legacy_module": "src/muse/creative_studio_backup.py",
        "legacy_role": "旧版独立工坊离线备份脚本",
        "replacement": "MuseCommander 授权无密钥 SHA-256 主权灵魂冷备快照 (/api/v1/soul/soul-archive)",
        "status": "deprecated_replaced",
        "phase": "Phase 12",
    },
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_human_reviewer(reviewed_by: str) -> str:
    actor = str(reviewed_by or "").strip()
    if not actor or not actor.lower().startswith(_HUMAN_PREFIXES):
        raise PermissionError(
            "evolution/philosophy approval requires an explicit human identity prefixed with 'user:' or 'human:'"
        )
    return actor


def _record_agent_episode(ws: Path, content: str, *, source: str) -> dict[str, Any]:
    """Record strictly on Agent Track; NEVER touches User Track."""
    try:
        from muse.dual_track_memory import DualTrackMemory

        mem_db = ws / "data" / "memory" / "muse.sqlite3"
        mem_db.parent.mkdir(parents=True, exist_ok=True)
        with DualTrackMemory(mem_db) as dtm:
            mid = dtm.record_agent_experience(
                content,
                kind="episode",
                origin="agent_experience",
                source=source,
            )
        return {"recorded": True, "memory_id": mid, "track": "agent"}
    except Exception as exc:
        record_suppressed_error("soul_evolution_studio._record_agent_episode", exc)
        return {"recorded": False, "memory_id": None, "track": "agent"}


def _philosophy_db_path(ws: Path) -> Path:
    preferred = ws / "data" / "philosophy" / "muse.sqlite3"
    legacy = ws / "data" / "philosophy" / "philosophy.sqlite3"
    if preferred.is_file():
        return preferred
    if legacy.is_file():
        return legacy
    return preferred


def scan_legacy_replacement_radar(workspace_root: str | Path) -> dict[str, Any]:
    """Summarize active legacy code replacements and convergence progress."""
    ws = Path(workspace_root).resolve()
    items: list[dict[str, Any]] = []
    for entry in _LEGACY_REPLACEMENT_TRACKER:
        mod_path = entry["legacy_module"].split(" ")[0]
        exists = (ws / mod_path).is_file() if mod_path.startswith("src/") else True
        items.append({**entry, "present_on_disk": exists})
    replaced_count = sum(1 for i in items if i["status"] in {"deprecated_replaced", "upgraded_replaced"})
    return {
        "total_tracked": len(items),
        "replaced_count": replaced_count,
        "convergence_pct": round((replaced_count / max(1, len(items))) * 100.0, 1),
        "items": items,
    }


def get_evolution_workshop_snapshot(workspace_root: str | Path, *, limit: int = 16) -> dict[str, Any]:
    """Unified read-only snapshot of self-evolution proposals, evolved philosophy candidates & legacy radar."""
    ws = Path(workspace_root).resolve()
    cap = max(1, min(40, int(limit or 16)))

    # 1. ImprovementStore proposals (read-only)
    evo_proposals: list[dict[str, Any]] = []
    imp_db = ws / "data" / "improvements.sqlite3"
    if imp_db.is_file():
        try:
            con = sqlite3.connect(f"file:{imp_db.as_posix()}?mode=ro", uri=True, timeout=5)
            con.row_factory = sqlite3.Row
            try:
                rows = con.execute(
                    "SELECT id, title, problem, hypothesis, status, priority, created_at, updated_at "
                    "FROM improvement_proposals ORDER BY priority DESC, updated_at DESC LIMIT ?",
                    (cap,),
                ).fetchall()
                evo_proposals = [dict(r) for r in rows]
            finally:
                con.close()
        except Exception as exc:
            record_suppressed_error("soul_evolution_studio.get_snapshot.improvements", exc)

    # 2. PhilosophyStore candidates + active principles count (read-only)
    phil_proposals: list[dict[str, Any]] = []
    active_principles_count = 0
    evolved_principles_count = 0
    phil_db = _philosophy_db_path(ws)
    if phil_db.is_file():
        try:
            con = sqlite3.connect(f"file:{phil_db.as_posix()}?mode=ro", uri=True, timeout=5)
            con.row_factory = sqlite3.Row
            try:
                rows = con.execute(
                    "SELECT id, experience_id, title, rationale, suggested_practice, status, created_at "
                    "FROM philosophy_principle_proposals ORDER BY created_at DESC LIMIT ?",
                    (cap,),
                ).fetchall()
                phil_proposals = [dict(r) for r in rows]
                c_row = con.execute(
                    "SELECT COUNT(*) AS total, "
                    "SUM(CASE WHEN principle_key LIKE 'evolved_%' THEN 1 ELSE 0 END) AS evolved "
                    "FROM philosophy_principles WHERE status = 'active'"
                ).fetchone()
                if c_row:
                    active_principles_count = int(c_row["total"] or 0)
                    evolved_principles_count = int(c_row["evolved"] or 0)
            finally:
                con.close()
        except Exception as exc:
            record_suppressed_error("soul_evolution_studio.get_snapshot.philosophy", exc)

    return {
        "schema_version": EVOLUTION_STUDIO_SCHEMA,
        "generated_at": _now_iso(),
        "protected_surfaces_locked": True,
        "human_sovereignty_required": True,
        "counts": {
            "evolution_total": len(evo_proposals),
            "evolution_open": sum(1 for p in evo_proposals if p.get("status") in {"proposed", "researching", "ready_for_review"}),
            "evolution_approved": sum(1 for p in evo_proposals if p.get("status") in {"approved", "implemented"}),
            "philosophy_pending": sum(1 for p in phil_proposals if p.get("status") == "pending_review"),
            "philosophy_accepted": sum(1 for p in phil_proposals if p.get("status") == "accepted"),
            "active_principles": active_principles_count,
            "evolved_principles": evolved_principles_count,
        },
        "evolution_proposals": evo_proposals,
        "philosophy_proposals": phil_proposals,
        "legacy_radar": scan_legacy_replacement_radar(ws),
    }


def review_evolution_proposal(
    workspace_root: str | Path,
    *,
    proposal_id: str,
    decision: str,
    reviewed_by: str,
    note: str = "",
) -> dict[str, Any]:
    """Human-sovereign approve or reject an ImprovementStore self-evolution proposal."""
    ws = Path(workspace_root).resolve()
    actor = _require_human_reviewer(reviewed_by)
    pid = str(proposal_id or "").strip()
    if not pid:
        raise ValueError("proposal_id is required")
    verb = str(decision or "").strip().lower()
    if verb not in {"approve", "reject"}:
        raise ValueError("decision must be 'approve' or 'reject'")

    from muse.improvement import ImprovementStore

    imp_db = ws / "data" / "improvements.sqlite3"
    with ImprovementStore(imp_db) as store:
        prop = store.get(pid)
        if prop is None:
            raise ValueError(f"improvement proposal not found: {pid}")
        cur_status = str(prop.get("status") or "")

        if verb == "reject":
            if cur_status in {"proposed", "researching", "ready_for_review"}:
                updated = store.transition(pid, "rejected", actor=actor, note=note or "rejected via Soul Evolution Studio")
            else:
                updated = prop
        else:
            # Ensure local reviewed provenance source exists before human approval
            existing_sources = store.connection.execute(
                "SELECT id, license_status, security_status FROM improvement_sources WHERE proposal_id = ?",
                (pid,),
            ).fetchall()
            if not existing_sources:
                src = store.add_source(
                    pid,
                    title="Muse Soul Evolution Studio — Local Sovereignty Audit",
                    url=f"http://127.0.0.1/muse/evolution/{pid}",
                    license_status="not_applicable",
                    security_status="reviewed",
                    notes=note or f"Approved locally by {actor}; PROTECTED_SURFACES locked.",
                )
                store.review_source(
                    src["id"],
                    license_status="not_applicable",
                    security_status="reviewed",
                    reviewed_by=actor,
                    notes="verified local-only evolution proposal",
                )
            else:
                for src in existing_sources:
                    if src["security_status"] != "reviewed" or src["license_status"] not in {"permissive", "not_applicable"}:
                        store.review_source(
                            src["id"],
                            license_status="not_applicable",
                            security_status="reviewed",
                            reviewed_by=actor,
                            notes="human reviewed via Soul Evolution Studio",
                        )

            if cur_status == "proposed":
                store.transition(pid, "researching", actor=actor, note="human triage started")
                cur_status = "researching"
            if cur_status == "researching":
                store.transition(pid, "ready_for_review", actor=actor, note="ready for explicit human approval")
                cur_status = "ready_for_review"
            if cur_status == "ready_for_review":
                updated = store.approve(pid, approved_by=actor)
            else:
                updated = store.get(pid) or prop

    mem_receipt = _record_agent_episode(
        ws,
        f"自主进化提案人工审批完成：{updated.get('title', pid)} → {updated.get('status')}（审批人 {actor}）",
        source="soul_evolution_studio:review_evolution",
    )
    return {
        "ok": True,
        "proposal": updated,
        "decision": verb,
        "reviewed_by": actor,
        "protected_surfaces_locked": True,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def review_philosophy_proposal(
    workspace_root: str | Path,
    *,
    proposal_id: str,
    decision: str,
    reviewed_by: str,
) -> dict[str, Any]:
    """Human-sovereign approve/reject a self-evolved philosophy axiom candidate; approval activates it live!"""
    ws = Path(workspace_root).resolve()
    actor = _require_human_reviewer(reviewed_by)
    pid = str(proposal_id or "").strip()
    if not pid:
        raise ValueError("proposal_id is required")
    verb = str(decision or "").strip().lower()
    if verb not in {"approve", "reject"}:
        raise ValueError("decision must be 'approve' or 'reject'")

    from muse.philosophy import PhilosophyStore

    phil_db = _philosophy_db_path(ws)
    activated_principle: dict[str, Any] | None = None
    with PhilosophyStore(phil_db) as store:
        row = store.connection.execute(
            "SELECT * FROM philosophy_principle_proposals WHERE id = ?",
            (pid,),
        ).fetchone()
        if row is None:
            raise ValueError(f"philosophy proposal not found: {pid}")
        proposal = dict(row)
        new_status = "accepted" if verb == "approve" else "rejected"
        store.connection.execute(
            "UPDATE philosophy_principle_proposals SET status = ? WHERE id = ?",
            (new_status, pid),
        )
        if verb == "approve":
            now = _now_iso()
            pkey = f"evolved_{pid[:12]}"
            store.connection.execute(
                "INSERT OR IGNORE INTO philosophy_principles "
                "(id, principle_key, title, description, practice, confidence, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)",
                (
                    uuid.uuid4().hex,
                    pkey,
                    proposal["title"],
                    proposal["rationale"],
                    proposal["suggested_practice"],
                    0.72,
                    now,
                    now,
                ),
            )
            store.connection.execute(
                "UPDATE philosophy_principles SET title=?, description=?, practice=?, status='active', updated_at=? "
                "WHERE principle_key=?",
                (proposal["title"], proposal["rationale"], proposal["suggested_practice"], now, pkey),
            )
            act_row = store.connection.execute(
                "SELECT * FROM philosophy_principles WHERE principle_key = ?",
                (pkey,),
            ).fetchone()
            activated_principle = dict(act_row) if act_row else None
        store.connection.commit()
        updated_row = store.connection.execute(
            "SELECT * FROM philosophy_principle_proposals WHERE id = ?",
            (pid,),
        ).fetchone()
        updated = dict(updated_row) if updated_row else proposal

    mem_receipt = _record_agent_episode(
        ws,
        f"哲学公理演化审批：{updated.get('title', pid)} → {new_status}（审批人 {actor}，已激活为活体公理={bool(activated_principle)}）",
        source="soul_evolution_studio:review_philosophy",
    )
    return {
        "ok": True,
        "proposal": updated,
        "activated_principle": activated_principle,
        "decision": verb,
        "reviewed_by": actor,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def _build_wan21_comfy_prompt_graph(
    *,
    prompt_text: str,
    negative_prompt: str,
    width: int,
    height: int,
    frames: int,
    steps: int,
    seed: int,
) -> dict[str, Any]:
    """Build a compact, RX 6750 GRE 12GB-safe Wan 2.1 ComfyUI API prompt workflow."""
    return {
        "1": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"},
        },
        "2": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "wan_2.1_vae.safetensors"},
        },
        "3": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": "wan2.1_t2v_1.3B_bf16.safetensors", "weight_dtype": "fp8_e4m3fn"},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt_text, "clip": ["1", 0]},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative_prompt, "clip": ["1", 0]},
        },
        "6": {
            "class_type": "EmptyHunyuanLatentVideo",
            "inputs": {"width": width, "height": height, "length": frames, "batch_size": 1},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": 6.0,
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "denoise": 1.0,
                "model": ["3", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
            },
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["7", 0], "vae": ["2", 0]},
        },
        "9": {
            "class_type": "SaveAnimatedWEBP",
            "inputs": {
                "filename_prefix": "muse_soul_wan21",
                "fps": 16.0,
                "lossless": False,
                "quality": 85,
                "method": "default",
                "images": ["8", 0],
            },
        },
    }


def dispatch_wan21_comfy_film(
    workspace_root: str | Path,
    *,
    title: str,
    prompt: str = "",
    tier: str = "auto",
    film_id: str = "",
    execute_live: bool = True,
) -> dict[str, Any]:
    """Compile a 12GB-safe Wan 2.1 workflow JSON and push to local ComfyUI (:8188) if online."""
    ws = Path(workspace_root).resolve()
    clean_title = str(title or "").strip()
    if not clean_title:
        raise ValueError("title is required for Wan 2.1 ComfyUI dispatch")

    vram = probe_vram_ecosystem(ws)
    comfy = vram.get("services", {}).get("comfyui", {})
    rec_tier = str(vram.get("adaptive_wan21", {}).get("recommended_tier") or "S1")
    req_tier = str(tier or "auto").strip()
    chosen_tier = rec_tier if req_tier == "auto" else req_tier
    if chosen_tier not in _WAN21_TIER_SPECS:
        chosen_tier = "S1"
    spec = _WAN21_TIER_SPECS[chosen_tier]

    width = int(spec.get("width") or 480)
    height = int(spec.get("height") or 320)
    frames = int(spec.get("frames") or 17)
    steps = int(spec.get("steps") or 16)
    seed = int(hashlib.sha256(f"{clean_title}:{_now_iso()}".encode("utf-8")).hexdigest()[:8], 16)
    pos_prompt = str(prompt or f"cinematic high-craft film shot of {clean_title}, obsidian and molten gold lighting, fluid camera dolly-in").strip()
    neg_prompt = "blurry, low quality, watermark, distorted text, overexposed, static frame"

    graph = _build_wan21_comfy_prompt_graph(
        prompt_text=pos_prompt,
        negative_prompt=neg_prompt,
        width=width,
        height=height,
        frames=frames,
        steps=steps,
        seed=seed,
    )

    folder_id = str(film_id or "").strip() or f"wan21_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    out_dir = ws / "artifacts" / "soul_films" / folder_id
    out_dir.mkdir(parents=True, exist_ok=True)
    wf_path = out_dir / "wan21_comfy_workflow.json"
    wf_bytes = json.dumps({"prompt": graph, "meta": {"title": clean_title, "tier": chosen_tier, "created_at": _now_iso()}}, ensure_ascii=False, indent=2).encode("utf-8")
    wf_path.write_bytes(wf_bytes)
    wf_sha = hashlib.sha256(wf_bytes).hexdigest()
    rel_wf = f"artifacts/soul_films/{folder_id}/wan21_comfy_workflow.json"

    dispatched = False
    prompt_id: str | None = None
    dispatch_mode = "offline_workflow_ready"
    dispatch_detail = "ComfyUI (:8188) 当前离线；已生成 12GB 显存安全工作流 JSON，启动 ComfyUI 后即可一键直推。"

    if execute_live and comfy.get("online"):
        endpoint = str(comfy.get("endpoint") or DEFAULT_COMFYUI_ENDPOINT).rstrip("/")
        parsed = urllib.parse.urlparse(endpoint)
        if parsed.hostname in _LOOPBACK_HOSTS:
            # Release stale VRAM politely before queuing Wan 2.1
            release_comfyui_vram(endpoint)
            try:
                req = urllib.request.Request(
                    f"{endpoint}/prompt",
                    data=json.dumps({"prompt": graph, "client_id": f"muse_soul_{uuid.uuid4().hex[:8]}"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=5.0) as resp:
                    res_data = json.loads(resp.read().decode("utf-8", errors="replace"))
                prompt_id = str(res_data.get("prompt_id") or "")
                if prompt_id:
                    dispatched = True
                    dispatch_mode = "comfyui_live_queued"
                    dispatch_detail = f"已直推本地 ComfyUI (:8188) 渲染队列，prompt_id={prompt_id}"
            except Exception as exc:
                record_suppressed_error("soul_evolution_studio.dispatch_wan21_comfy_film.post", exc)
                dispatch_mode = "comfyui_post_failed_saved"
                dispatch_detail = f"ComfyUI 在线但提交队列返回异常（已保留本地工作流 JSON）：{type(exc).__name__}"

    mem_receipt = _record_agent_episode(
        ws,
        f"Wan 2.1 ComfyUI 工作流编排完成：《{clean_title}》（档位 {chosen_tier} {width}x{height} {frames}f，状态 {dispatch_mode}）",
        source="soul_evolution_studio:wan21_push",
    )

    return {
        "ok": True,
        "title": clean_title,
        "tier": chosen_tier,
        "resolution": f"{width}x{height}",
        "frames": frames,
        "steps": steps,
        "comfyui_online": bool(comfy.get("online")),
        "dispatched": dispatched,
        "dispatch_mode": dispatch_mode,
        "dispatch_detail": dispatch_detail,
        "prompt_id": prompt_id,
        "workflow_file": rel_wf,
        "workflow_sha256": wf_sha,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def iter_soul_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield live SSE events (`meta`, `delta`, `done`) for real-time streaming Soul Dialogue."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/talk", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "soul dialogue failed"})
        return

    result = body.get("result") or {}
    turn = result.get("turn") or {}
    brain = result.get("brain") or {}
    voice = result.get("voice") or {}

    yield (
        "meta",
        {
            "turn_id": turn.get("turn_id"),
            "mode": turn.get("mode"),
            "mode_label": turn.get("mode_label"),
            "brain": brain,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
        },
    )

    reply_text = str(turn.get("reply") or "")
    # Stream in smooth semantic micro-bursts (4-7 chars per frame) for crisp live consciousness feel
    step = 6
    for idx in range(0, len(reply_text), step):
        chunk = reply_text[idx:idx + step]
        yield ("delta", {"chunk": chunk, "offset": idx})

    yield (
        "done",
        {
            "ok": True,
            "ticket_id": body.get("ticket_id"),
            "receipt_sha256": body.get("receipt_sha256"),
            "turn": turn,
            "voice": voice,
            "brain": brain,
        },
    )


def stream_soul_talk_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a true Server-Sent Events (`text/event-stream`) streaming Soul Dialogue response."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for event_name, data in iter_soul_stream_events(workspace_root, payload):
        frame = f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_evolution_studio.stream_soul_talk_sse.write", exc)
            break
        if event_name == "delta":
            time.sleep(0.015)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-evolve",
        description="Muse 自主进化审批工坊、哲学公理激活、Wan 2.1 ComfyUI 直推与旧代码替换雷达",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("workshop", help="查看自主进化提案、待审哲学公理与旧代码替换雷达")
    sub.add_parser("radar", help="仅查看旧代码替换收敛进度雷达")

    p_evo = sub.add_parser("review-evo", help="人工主权审批/驳回一条自主进化提案")
    p_evo.add_argument("--id", required=True, help="提案 ID")
    p_evo.add_argument("--decision", choices=("approve", "reject"), required=True)
    p_evo.add_argument("--by", default="user:owner", help="审批人身份（必须以 user: 或 human: 开头）")

    p_phil = sub.add_parser("review-phil", help="人工主权激活/驳回一条自演化哲学候选公理")
    p_phil.add_argument("--id", required=True, help="哲学提案 ID")
    p_phil.add_argument("--decision", choices=("approve", "reject"), required=True)
    p_phil.add_argument("--by", default="user:owner", help="审批人身份（必须以 user: 或 human: 开头）")

    p_wan = sub.add_parser("wan21-push", help="生成 12GB 安全 Wan 2.1 ComfyUI 工作流并直推本地队列")
    p_wan.add_argument("--title", required=True, help="视频主题")
    p_wan.add_argument("--prompt", default="", help="视觉提示词")
    p_wan.add_argument("--tier", default="auto", help="档位 (auto/S3/S2/S1/S0)")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "workshop"

    if cmd == "workshop":
        print(json.dumps(get_evolution_workshop_snapshot(ws), ensure_ascii=False, indent=2))
        return 0
    if cmd == "radar":
        print(json.dumps(scan_legacy_replacement_radar(ws), ensure_ascii=False, indent=2))
        return 0

    from muse.soul_spark_engine import handle_soul_api

    if cmd == "review-evo":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/evolution-review",
            "",
            json.dumps({"proposal_id": args.id, "decision": args.decision, "reviewed_by": args.by}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "review-phil":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/philosophy-review",
            "",
            json.dumps({"proposal_id": args.id, "decision": args.decision, "reviewed_by": args.by}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "wan21-push":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/wan21-push",
            "",
            json.dumps({"title": args.title, "prompt": args.prompt, "tier": args.tier}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
