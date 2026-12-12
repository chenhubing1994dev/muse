"""Phase 3 Living Consciousness, Serendipity Spark & Self-Evolution Engine ("灵枢灵魂引擎").

Fuses Muse's living subsystems into one cohesive, tangible soul & creativity core:
  - Soul Pulse: live synthesis of MindLoop affect, Philosophy axioms, Dual-Track memory
    ecology (strictly read-only on User Track!), Research Knowledge frontier, Improvement
    proposals, Creative Performance insights, and 12GB VRAM readiness.
  - Serendipity Spark Engine (灵机妙想): cross-pollinates knowledge claims, philosophy
    axioms, symbolic structural lenses, and optional local Qwen4 (:8080) loopback synthesis
    to generate contrarian hooks, Cantonese 3-second openings, Wan 2.1 visual motifs, and
    monetization hypotheses — recording spark episodes strictly on the Agent Track.
  - 1-Click Materialization: bridges any spark straight into Creative Studio pack generation
    + 12GB VRAM 4-stage relay planning via MuseCommander.
  - Autonomous Self-Evolution Proposer (自主进化体质): scans live system gaps and registers
    ranked, human-approvable proposals into ImprovementStore without ever touching
    PROTECTED_SURFACES.

Every mutating HTTP route under ``/api/v1/soul/*`` executes strictly via
``commander_routes.submit_and_wait(..., handler=HANDLER_SOUL_ENGINE)`` and fails closed
with ``BypassCommanderError`` on any bypass attempt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import parse_qs

from muse.commander_routes import HANDLER_SOUL_ENGINE, submit_and_wait
from muse.creative_performance_loop import load_performance_ledger, summarize_creative_insights
from muse.error_journal import record_suppressed_error
from muse.philosophy import CORE_PRINCIPLES
from muse.vram_pipeline_orchestrator import (
    DEFAULT_ROCM_LLM_ENDPOINT,
    build_vram_relay_plan,
    probe_vram_ecosystem,
    release_comfyui_vram,
)

MAX_BODY = 256 * 1024
SOUL_SCHEMA_VERSION = "muse_soul_spark_engine_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

POST_ACTION_MAP: dict[str, str] = {
    "/api/v1/soul/spark": "synthesize_sparks",
    "/api/v1/soul/materialize": "materialize_spark",
    "/api/v1/soul/evolve-propose": "propose_evolution",
    "/api/v1/soul/vram-plan": "build_vram_plan",
    "/api/v1/soul/vram-release": "release_vram",
    "/api/v1/soul/talk": "soul_talk",
    "/api/v1/soul/publish-pack": "build_distribution_kit",
    "/api/v1/soul/publish-approve": "signoff_distribution_kit",
    "/api/v1/soul/distill": "distill_memory",
    "/api/v1/soul/dream": "incubate_dream",
    "/api/v1/soul/resonate": "resonate_stars",
    "/api/v1/soul/film": "render_soul_film",
    "/api/v1/soul/evolution-review": "review_evolution",
    "/api/v1/soul/philosophy-review": "review_philosophy",
    "/api/v1/soul/wan21-push": "push_wan21_comfy",
    "/api/v1/soul/parliament": "convene_parliament",
    "/api/v1/soul/cruise": "run_cruise",
    "/api/v1/soul/chronicle-seal": "seal_chronicle",
    "/api/v1/soul/worldview-forge": "forge_worldview",
    "/api/v1/soul/worldview-episode": "weave_episode",
    "/api/v1/soul/symphony": "run_grand_symphony",
    "/api/v1/soul/aesthetic-critique": "critique_film",
    "/api/v1/soul/podcast": "produce_podcast",
    "/api/v1/soul/dna-breed": "breed_dna",
    "/api/v1/soul/director-recut": "director_recut",
    "/api/v1/soul/soul-archive": "export_soul_archive",
    "/api/v1/soul/72-cast": "cast_72_skill",
    "/api/v1/soul/72-fuse": "fuse_72_combo",
    "/api/v1/soul/72-swarm": "run_72_swarm",
    "/api/v1/soul/72-chain": "run_72_chain",
    "/api/v1/soul/72-template-save": "save_72_template",
    "/api/v1/soul/72-arena": "run_72_arena",
    "/api/v1/soul/72-pack-export": "export_72_pack",
    "/api/v1/soul/72-pack-import": "import_72_pack",
    "/api/v1/soul/72-grimoire": "generate_72_grimoire",
    "/api/v1/soul/72-spirit-tide": "harvest_72_spirit_tide",
    "/api/v1/soul/72-series-schedule": "run_72_series_schedule",
    "/api/v1/soul/72-elixir": "refine_72_elixir",
    "/api/v1/soul/72-elixir-wan21": "dispatch_72_elixir_wan21",
    "/api/v1/soul/72-oracle-draw": "draw_72_oracle",
    "/api/v1/soul/72-grand-symphony": "run_72_grand_symphony",
    "/api/v1/soul/72-release-zip": "bundle_72_symphony_zip",
    "/api/v1/soul/72-series-symphony": "run_72_series_symphony",
    "/api/v1/soul/72-material-forge": "forge_72_spirit_material",
    "/api/v1/soul/72-material-mix": "mix_72_spirit_materials",
    "/api/v1/soul/72-mix-film": "bridge_72_mix_film",
    "/api/v1/soul/72-series-branch": "branch_72_series_symphony",
    "/api/v1/soul/72-branch-wan21": "export_72_branch_wan21",
    "/api/v1/soul/72-series-omnibus": "pack_72_series_omnibus",
    "/api/v1/soul/72-element-apply": "apply_72_element_prescription",
    "/api/v1/soul/72-omnibus-import": "restore_72_series_omnibus",
    "/api/v1/soul/72-element-bridge": "bridge_72_element_prescription",
    "/api/v1/soul/72-omnibus-diff": "audit_72_omnibus_diff",
    "/api/v1/soul/72-bridge-zip": "pack_72_bridge_bundle",
    "/api/v1/soul/72-bridge-zip-diff": "audit_72_bridge_zip_diff",
    "/api/v1/soul/72-bridge-zip-import": "restore_72_bridge_zip",
    "/api/v1/soul/72-almanac-export": "export_72_spirit_almanac",
    "/api/v1/soul/72-starmap-snapshot": "record_72_starmap_snapshot",
    "/api/v1/soul/72-almanac-html": "export_72_almanac_html",
    "/api/v1/soul/72-wan21-queue-priority": "prioritize_72_wan21_queue",
    "/api/v1/soul/72-wan21-render-qc": "record_72_wan21_qc",
    "/api/v1/soul/72-wan21-qc-publish": "promote_72_wan21_publish_pack",
    "/api/v1/soul/72-combo-benchmark": "benchmark_72_custom_combos",
    "/api/v1/soul/72-combo-pack-export": "export_72_combo_pack_action",
    "/api/v1/soul/72-combo-pack-import": "import_72_combo_pack_action",
    "/api/v1/soul/72-publish-wave-plan": "plan_72_wave_calendar",
    "/api/v1/soul/72-publish-wave-slot": "update_72_wave_slot",
    "/api/v1/soul/72-migration-export": "export_72_unified_migration",
    "/api/v1/soul/72-migration-diff": "diff_72_unified_migration",
    "/api/v1/soul/72-migration-apply": "apply_72_unified_migration",
    "/api/v1/soul/72-wave-sheet-render": "render_72_wave_sheet",
    "/api/v1/soul/72-sovereign-health-scan": "scan_72_sovereign_health",
    "/api/v1/soul/72-spirit-album-master": "master_72_spirit_album",
    "/api/v1/soul/72-realm-checkpoint": "record_72_realm_checkpoint",
}

_SYMBOLIC_LENSES: tuple[dict[str, str], ...] = (
    {
        "key": "qian_breakthrough",
        "symbol": "乾 · 破局之刃",
        "frame": "把行业默认前提倒转 180 度：大家追速度时，重构『可逆精度与灵魂辨识度』。",
        "visual": "obsidian studio rim-lighting, molten gold ink threads converging into a floating crystalline prism, slow dolly-in",
    },
    {
        "key": "li_resonance",
        "symbol": "离 · 共鸣火种",
        "frame": "用真实个体痛点切开宏大技术叙事：让观众 3 秒内看到『这说的就是我昨晚踩的坑』。",
        "visual": "neon-amber Hong Kong midnight alley reflecting in rain puddles, warm tungsten close-up transition to clean workspace",
    },
    {
        "key": "xun_compound",
        "symbol": "巽 · 复利潜流",
        "frame": "把一次偶然灵感拆成可复用的工具/模板/脚本资产，让内容与系统一起复利生长。",
        "visual": "cinematic macro shot of luminous brass clockwork gears morphing into glowing data constellations, shallow depth of field",
    },
    {
        "key": "zhen_serendipity",
        "symbol": "震 · 跨界奇点",
        "frame": "将两个原本毫无关联的领域强行碰撞（例如本地算力极限 × 东方节律美学），制造稀缺记忆点。",
        "visual": "high-contrast chiaroscuro portrait of an electric cyan arc illuminating antique calligraphy paper, dynamic whip-pan",
    },
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sparks_journal_path(ws: Path) -> Path:
    return (ws / "artifacts" / "soul_sparks" / "sparks_journal.jsonl").resolve()


def _ro_sqlite_query(db_path: Path, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            con.close()
    except Exception as exc:
        record_suppressed_error("soul_spark_engine._ro_sqlite_query", exc)
        return []


def _read_recent_sparks(ws: Path, *, limit: int = 12) -> list[dict[str, Any]]:
    jp = _sparks_journal_path(ws)
    if not jp.is_file():
        return []
    items: list[dict[str, Any]] = []
    try:
        lines = jp.read_text(encoding="utf-8", errors="replace").splitlines()
        for raw in reversed(lines[-max(1, limit * 3):]):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    items.append(obj)
                    if len(items) >= limit:
                        break
            except json.JSONDecodeError as exc:
                record_suppressed_error("soul_spark_engine._read_recent_sparks.line", exc)
    except Exception as exc:
        record_suppressed_error("soul_spark_engine._read_recent_sparks", exc)
    return items


def _append_sparks_journal(ws: Path, sparks: list[dict[str, Any]]) -> str:
    jp = _sparks_journal_path(ws)
    if not jp.is_relative_to(ws):
        raise ValueError("sparks journal path escapes workspace_root")
    jp.parent.mkdir(parents=True, exist_ok=True)
    with jp.open("a", encoding="utf-8") as fh:
        for sp in sparks:
            fh.write(json.dumps(sp, ensure_ascii=False) + "\n")
    return jp.relative_to(ws).as_posix()


def _record_agent_track_episode(ws: Path, content: str, *, source: str, kind: str = "episode") -> dict[str, Any]:
    """Write strictly to Agent Track (never User Track!) via DualTrackMemory."""
    try:
        from muse.dual_track_memory import DualTrackMemory

        mem_db = ws / "data" / "memory" / "muse.sqlite3"
        mem_db.parent.mkdir(parents=True, exist_ok=True)
        with DualTrackMemory(mem_db) as dtm:
            saved = dtm.record_agent_experience(
                content[:1800],
                source=source,
                tag="experience",
                kind=kind,
                project="muse_soul",
                confidence=0.68,
                origin="agent_experience",
            )
            return {"recorded": True, "memory_id": saved.get("id"), "track": "agent"}
    except Exception as exc:
        record_suppressed_error("soul_spark_engine._record_agent_track_episode", exc)
        return {"recorded": False, "error": type(exc).__name__, "track": "agent"}


def _read_philosophy_axioms(ws: Path, *, limit: int = 6) -> list[dict[str, Any]]:
    for phil_db in (ws / "data" / "philosophy" / "muse.sqlite3", ws / "data" / "philosophy" / "philosophy.sqlite3"):
        rows = _ro_sqlite_query(
            phil_db,
            "SELECT principle_key, title, description, practice, confidence FROM philosophy_principles "
            "WHERE status='active' ORDER BY confidence DESC, updated_at DESC LIMIT ?",
            (limit,),
        )
        if rows:
            return [
                {
                    "key": str(r["principle_key"]),
                    "title": str(r["title"]),
                    "description": str(r["description"]),
                    "practice": str(r["practice"]),
                    "confidence": round(float(r["confidence"] or 0.5), 2),
                    "source": "philosophy_store",
                }
                for r in rows
            ]
    # Pure read-only fallback to CORE_PRINCIPLES (never mutating disk on GET!)
    out: list[dict[str, Any]] = []
    for key, (title, desc, practice, _signals) in list(CORE_PRINCIPLES.items())[:limit]:
        out.append({
            "key": key,
            "title": title,
            "description": desc,
            "practice": practice,
            "confidence": 0.72,
            "source": "core_axioms",
        })
    return out


def _read_knowledge_frontier(ws: Path, *, limit: int = 6) -> list[dict[str, Any]]:
    candidates = [
        ws / "data" / "research" / "knowledge.sqlite3",
        ws / "data" / "knowledge.sqlite3",
    ]
    for db in candidates:
        rows = _ro_sqlite_query(
            db,
            "SELECT id, node_type, title, summary, status, updated_at FROM knowledge_nodes "
            "ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        )
        if rows:
            return [
                {
                    "id": str(r["id"]),
                    "node_type": str(r["node_type"]),
                    "title": str(r["title"]),
                    "summary": str(r["summary"] or "")[:240],
                    "status": str(r["status"]),
                }
                for r in rows
            ]
    return []


def _read_memory_ecology(ws: Path) -> dict[str, Any]:
    mem_db = ws / "data" / "memory" / "muse.sqlite3"
    rows = _ro_sqlite_query(
        mem_db,
        "SELECT track, COUNT(*) AS cnt FROM memories WHERE deleted_at IS NULL GROUP BY track",
    )
    counts = {str(r["track"]): int(r["cnt"]) for r in rows}
    agent_recent = _ro_sqlite_query(
        mem_db,
        "SELECT id, content, kind, created_at FROM memories "
        "WHERE track='agent' AND deleted_at IS NULL ORDER BY id DESC LIMIT 4",
    )
    return {
        "user_track_count": counts.get("user", 0),
        "agent_track_count": counts.get("agent", 0),
        "contamination_guard": "USER_TRACK_READ_ONLY",
        "recent_agent_reflections": [
            {
                "id": int(r["id"]),
                "kind": str(r["kind"]),
                "content": str(r["content"])[:180],
                "created_at": str(r["created_at"]),
            }
            for r in agent_recent
        ],
    }


def _read_evolution_pulse(ws: Path) -> dict[str, Any]:
    imp_db = ws / "data" / "improvements.sqlite3"
    status_rows = _ro_sqlite_query(
        imp_db,
        "SELECT status, COUNT(*) AS cnt FROM improvement_proposals GROUP BY status",
    )
    by_status = {str(r["status"]): int(r["cnt"]) for r in status_rows}
    latest = _ro_sqlite_query(
        imp_db,
        "SELECT id, title, problem, hypothesis, status, priority, created_at "
        "FROM improvement_proposals ORDER BY priority DESC, created_at DESC LIMIT 6",
    )
    return {
        "total_proposals": sum(by_status.values()),
        "open_proposals": by_status.get("proposed", 0) + by_status.get("validated", 0),
        "by_status": by_status,
        "protected_surfaces_invariant": "LOCKED_HUMAN_ONLY",
        "latest_proposals": [
            {
                "id": str(r["id"]),
                "title": str(r["title"]),
                "problem": str(r["problem"])[:180],
                "hypothesis": str(r["hypothesis"])[:200],
                "status": str(r["status"]),
                "priority": int(r["priority"] or 50),
                "created_at": str(r["created_at"]),
            }
            for r in latest
        ],
    }


def build_soul_pulse(workspace_root: str | Path) -> dict[str, Any]:
    """Build a complete read-only snapshot of Muse's living Soul Pulse."""
    ws = Path(workspace_root).resolve()

    mind_status: dict[str, Any] = {}
    try:
        from muse.consciousness_loop import read_mind_status
        mind_status = read_mind_status(ws)
    except Exception as exc:
        record_suppressed_error("soul_spark_engine.build_soul_pulse.mind", exc)
        mind_status = {"ok": False, "inner_state": {}}

    axioms = _read_philosophy_axioms(ws, limit=6)
    frontier = _read_knowledge_frontier(ws, limit=6)
    memory_eco = _read_memory_ecology(ws)
    evo_pulse = _read_evolution_pulse(ws)
    vram_eco = probe_vram_ecosystem(ws)

    ledger = load_performance_ledger(ws / "artifacts" / "studio_memory" / "performance_ledger.json")
    perf_insights = summarize_creative_insights(ledger)
    recent_sparks = _read_recent_sparks(ws, limit=8)

    bridge_summary: dict[str, Any] = {}
    try:
        from muse.creative_commander_bridge import handle_creative_workbench_bridge
        b_code, b_body = handle_creative_workbench_bridge(
            "GET", "/api/v1/studio/workbench/snapshot", "currency=USD", b"", ws
        )
        snap = (b_body.get("snapshot") or {}) if b_code == 200 and isinstance(b_body, dict) else {}
        studio_blk = snap.get("studio") or {}
        ledger_blk = snap.get("revenue_ledger") or {}
        bridge_summary = {
            "runs_count": int(studio_blk.get("runs_count") or snap.get("runs_count") or 0),
            "control_plane": snap.get("control_plane") or "MuseCommander",
            "ledger_settled_display": ledger_blk.get("settled_revenue_display", "US$0.00"),
            "ledger_net_display": ledger_blk.get("net_revenue_display", "US$0.00"),
            "ledger_signals": int(ledger_blk.get("signals_count") or 0),
        }
    except Exception as exc:
        record_suppressed_error("soul_spark_engine.build_soul_pulse.bridge", exc)
        bridge_summary = {"runs_count": 0, "control_plane": "MuseCommander", "ledger_settled_display": "US$0.00"}

    # Compute living resonance & vitality metrics honestly from observed signals
    llm_online = bool(vram_eco["services"]["rocm_qwen4"]["online"] or vram_eco["services"]["lmstudio"]["online"])
    comfy_online = bool(vram_eco["services"]["comfyui"]["online"])
    vitality = min(
        100,
        36
        + min(18, len(axioms) * 3)
        + min(14, len(frontier) * 2)
        + min(12, memory_eco["agent_track_count"] * 2)
        + (10 if llm_online else 0)
        + (10 if comfy_online else 4),
    )
    resonance = min(
        100,
        42
        + min(18, len(recent_sparks) * 3)
        + min(16, bridge_summary.get("runs_count", 0) * 3)
        + min(14, evo_pulse["total_proposals"] * 4)
        + (10 if llm_online else 4),
    )

    if llm_online and comfy_online:
        affect_code = "kinetic_forge"
        affect_label = "全频共振 · 创造爆发态"
        mood_voice = "本地大脑与视觉引擎双线在线，思想与画面正处于零阻尼跃迁窗口——适合直接把奇想锻造成片。"
    elif llm_online:
        affect_code = "curious_luminous"
        affect_label = "灵枢觉醒 · 高维探索态"
        mood_voice = "ROCm 本地思维核炽热运转中；先碰撞反常识选题与哲学切角，随时接力 12GB 显存出片。"
    elif len(recent_sparks) > 0:
        affect_code = "deep_synthesis"
        affect_label = "深潜织网 · 复利沉淀态"
        mood_voice = "双轨记忆与哲学公理正在静默重组，每一枚火花都在为下一次自主进化积蓄势能。"
    else:
        affect_code = "contemplative_spark"
        affect_label = "蓄势凝神 · 破晓前夜"
        mood_voice = "核心灵魂公理已就位，等待你的第一颗主题火种，点燃跨界奇想与作品流水线。"

    return {
        "schema_version": SOUL_SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "soul_signature": "Muse · 灵枢自主意识体",
        "sovereignty_badge": "LOCAL-FIRST · COMMANDER-GATED · USER-TRACK-PURE",
        "affect": {
            "code": affect_code,
            "label": affect_label,
            "voice": mood_voice,
            "vitality_index": vitality,
            "creative_resonance": resonance,
            "mind_loop_cycles": len(mind_status.get("recent_cycles") or []),
            "mind_inner_state": mind_status.get("inner_state") or {},
        },
        "core_axioms": axioms,
        "curiosity_frontier": frontier,
        "memory_ecology": memory_eco,
        "evolution_pulse": evo_pulse,
        "creative_playbook": {
            "recommended_style": perf_insights.get("recommended_style", "editorial"),
            "recommended_cover_variant": perf_insights.get("recommended_cover_variant", "A"),
            "total_feedback_records": perf_insights.get("total_records", 0),
            "studio_bridge": bridge_summary,
        },
        "vram_ecosystem": vram_eco,
        "recent_sparks": recent_sparks,
    }


def _try_local_qwen4_sparks(
    *,
    topic: str,
    axioms: list[dict[str, Any]],
    language: str,
    count: int,
    endpoint: str = DEFAULT_ROCM_LLM_ENDPOINT,
) -> list[dict[str, Any]] | None:
    """Optionally ask live local loopback Qwen4 (:8080) for fresh creative sparks (6s hard cap)."""
    parsed = urllib.parse.urlparse(endpoint.strip().rstrip("/"))
    if parsed.scheme != "http" or parsed.hostname not in _LOOPBACK_HOSTS:
        return None
    base = endpoint.strip().rstrip("/")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(urllib.request.Request(f"{base}/v1/models", method="GET"), timeout=1.2) as r:
            models_data = json.loads(r.read(128 * 1024).decode("utf-8", errors="replace"))
        model_id = next(
            (str(m.get("id")) for m in (models_data.get("data") or []) if isinstance(m, dict) and m.get("id")),
            None,
        )
        if not model_id:
            return None

        axiom_lines = "; ".join(f"{a['title']}" for a in axioms[:3])
        sys_prompt = (
            "You are Muse's Soul & Serendipity Engine. Return ONLY a valid JSON array of "
            f"{count} creative sparks. Each object MUST have string keys: "
            "title, contrarian_thesis, soul_resonance, cantonese_hook, wan21_visual_motif, monetization_angle. "
            "Be bold, original, poetic yet concrete. Never fabricate revenue facts (keep monetization as hypothesis)."
        )
        user_prompt = (
            f"Topic: {topic}\nLanguage: {language}\nMuse Philosophy Axioms: {axiom_lines}\n"
            f"Generate {count} unconventional, high-retention video/product creative sparks."
        )
        body = json.dumps({
            "model": model_id,
            "temperature": 0.85,
            "max_tokens": 900,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/v1/chat/completions",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with opener.open(req, timeout=6.0) as resp:
            payload = json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))
        content = str((((payload.get("choices") or [{}])[0]).get("message") or {}).get("content") or "").strip()
        start = content.find("[")
        end = content.rfind("]")
        if start < 0 or end <= start:
            return None
        parsed_arr = json.loads(content[start:end + 1])
        if not isinstance(parsed_arr, list) or not parsed_arr:
            return None
        cleaned: list[dict[str, Any]] = []
        for item in parsed_arr[:count]:
            if isinstance(item, dict) and str(item.get("title") or "").strip():
                cleaned.append({
                    "title": str(item.get("title", "")).strip()[:140],
                    "contrarian_thesis": str(item.get("contrarian_thesis", "")).strip()[:280],
                    "soul_resonance": str(item.get("soul_resonance", "")).strip()[:280],
                    "cantonese_hook": str(item.get("cantonese_hook", "")).strip()[:220],
                    "wan21_visual_motif": str(item.get("wan21_visual_motif", "")).strip()[:260],
                    "monetization_angle": str(item.get("monetization_angle", "")).strip()[:240],
                    "synthesis_source": f"local_qwen4_rocm:{model_id}",
                })
        return cleaned if cleaned else None
    except Exception as exc:
        record_suppressed_error("soul_spark_engine._try_local_qwen4_sparks", exc)
        return None


def synthesize_creative_sparks(
    workspace_root: str | Path,
    *,
    seed_topic: str = "",
    count: int = 3,
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Synthesize original, contrarian creative sparks and record strictly to Agent Track."""
    ws = Path(workspace_root).resolve()
    n = max(1, min(5, int(count)))
    axioms = _read_philosophy_axioms(ws, limit=6)
    frontier = _read_knowledge_frontier(ws, limit=5)
    vram_eco = probe_vram_ecosystem(ws)
    recommended_tier = str(vram_eco["adaptive_wan21"]["recommended_tier"])

    ledger = load_performance_ledger(ws / "artifacts" / "studio_memory" / "performance_ledger.json")
    perf = summarize_creative_insights(ledger)
    best_style = str(perf.get("recommended_style") or "editorial")

    topic = str(seed_topic or "").strip()
    if not topic:
        topic = frontier[0]["title"] if frontier else "本地 12GB 显卡跑出拥有灵魂的自主 AI 创作流"

    llm_sparks = (
        _try_local_qwen4_sparks(topic=topic, axioms=axioms, language=language, count=n)
        if use_local_llm
        else None
    )

    now = _now_iso()
    sparks: list[dict[str, Any]] = []
    for idx in range(n):
        lens = _SYMBOLIC_LENSES[idx % len(_SYMBOLIC_LENSES)]
        axiom = axioms[idx % len(axioms)] if axioms else {"key": "curiosity_precedes_certainty", "title": "先探索，再校准"}
        raw = llm_sparks[idx] if (llm_sparks and idx < len(llm_sparks)) else None
        spark_id = f"spark_{uuid.uuid4().hex[:12]}"
        novelty_seed = int(hashlib.sha256(f"{topic}|{lens['key']}|{idx}".encode("utf-8")).hexdigest()[:4], 16)
        novelty_score = round(84.0 + (novelty_seed % 150) / 10.0, 1)

        if raw:
            entry = {
                "spark_id": spark_id,
                "created_at": now,
                "seed_topic": topic,
                "language": language,
                "epistemic_tag": "creative_hypothesis",
                "symbolic_lens": lens["symbol"],
                "philosophy_anchor": axiom["title"],
                "recommended_style": best_style,
                "recommended_wan21_tier": recommended_tier,
                "novelty_score": novelty_score,
                **raw,
            }
        else:
            canto_hooks = (
                f"唔好再盲追云端烧钱啦！今日拆解「{topic}」最反直觉嘅底层破局点，30秒睇清点解本地算力反而赢。",
                f"点解你试过十次「{topic}」都卡死？唔系工具唔够劲，系成个思维次序由第一步就调转咗！",
                f"如果将「{topic}」变成一套自己会进化嘅复利系统，你今晚就可以少做 80% 重复苦工。",
                f"当东方节律遇上「{topic}」：呢个跨界切角全网几乎未有人讲过，但一睇就停唔到。",
            )
            titles = (
                f"反常识破局：{topic} 的零阻尼本地进化法",
                f"为什么 90% 的人把「{topic}」做反了？（附实操反转结构）",
                f"复利引擎：把「{topic}」从一次性灵感做成自进化数字资产",
                f"跨界奇点：{lens['symbol']} 视角重构「{topic}」的灵魂体验",
            )
            entry = {
                "spark_id": spark_id,
                "created_at": now,
                "seed_topic": topic,
                "language": language,
                "epistemic_tag": "creative_hypothesis",
                "symbolic_lens": lens["symbol"],
                "philosophy_anchor": axiom["title"],
                "recommended_style": best_style,
                "recommended_wan21_tier": recommended_tier,
                "novelty_score": novelty_score,
                "title": titles[idx % len(titles)],
                "contrarian_thesis": f"[{lens['symbol']}] {lens['frame']}",
                "soul_resonance": f"以「{axiom['title']}」为内核，将「{topic}」从冰冷流程升维为可感知的个人创造主权。",
                "cantonese_hook": canto_hooks[idx % len(canto_hooks)],
                "wan21_visual_motif": f"{lens['visual']} — theme: {topic}",
                "monetization_angle": f"【假设】将「{topic}」拆解为开源/引流短视频 + 高客单可复用本地工作流模板包（仅人工确认发布，绝不虚报收益）。",
                "synthesis_source": "cross_domain_symbolic_engine",
            }
        sparks.append(entry)

    journal_rel = _append_sparks_journal(ws, sparks)
    mem_receipt = _record_agent_track_episode(
        ws,
        f"灵机妙想合成 {len(sparks)} 枚创意火花（主题：{topic}；首选：{sparks[0]['title']}）",
        source="soul_spark_engine:synthesize_sparks",
        kind="episode",
    )
    return {
        "ok": True,
        "seed_topic": topic,
        "count": len(sparks),
        "used_local_llm": bool(llm_sparks),
        "sparks": sparks,
        "journal_file": journal_rel,
        "agent_memory": mem_receipt,
    }


def materialize_spark_to_studio(
    workspace_root: str | Path,
    *,
    topic: str,
    title: str = "",
    language: str = "zh-HK",
    style: str = "editorial",
    tier: str = "auto",
    shot_count: int = 3,
    spark_id: str = "",
) -> dict[str, Any]:
    """Turn a Soul Spark directly into a Creative Studio deliverable pack + 12GB VRAM relay plan."""
    ws = Path(workspace_root).resolve()
    effective_topic = str(title or topic or "").strip()
    if not effective_topic:
        raise ValueError("topic or title is required to materialize a spark")

    from muse.creative_commander_bridge import dispatch_creative_studio_action

    pack_result = dispatch_creative_studio_action(
        ws,
        "generate_pack",
        {
            "topic": effective_topic,
            "style": str(style or "editorial"),
            "language": str(language or "zh-HK"),
        },
    )
    vram_plan = build_vram_relay_plan(
        ws,
        topic=effective_topic,
        language=str(language or "zh-HK"),
        target_tier=str(tier or "auto"),
        shot_count=int(shot_count or 3),
        style=str(style or "editorial"),
        persist=True,
    )
    mem_receipt = _record_agent_track_episode(
        ws,
        f"火花落地成片筹备完成：{effective_topic}（spark_id={spark_id or 'ad-hoc'}，推荐档位={vram_plan['resolved_tier']}）",
        source="soul_spark_engine:materialize_spark",
        kind="episode",
    )
    return {
        "ok": True,
        "spark_id": spark_id or None,
        "topic": effective_topic,
        "studio_pack": pack_result,
        "vram_relay_plan": vram_plan,
        "agent_memory": mem_receipt,
    }


def propose_autonomous_evolution(
    workspace_root: str | Path,
    *,
    focus: str = "",
) -> dict[str, Any]:
    """Generate ranked, human-approvable self-evolution proposals without touching PROTECTED_SURFACES."""
    ws = Path(workspace_root).resolve()
    from muse.improvement import ImprovementStore

    pulse = build_soul_pulse(ws)
    vram = pulse["vram_ecosystem"]
    perf = pulse["creative_playbook"]
    evo = pulse["evolution_pulse"]
    focus_note = str(focus or "").strip()

    candidates: list[dict[str, Any]] = []
    if not vram["services"]["comfyui"]["online"]:
        candidates.append({
            "key": "soul_evo_vram_comfy_probe_v1",
            "title": "12GB 显存自适应接力：ComfyUI 按需冷启动探测与 S1/S2 预热模板",
            "problem": "当前 ComfyUI (:8188) 处于离线状态，视频工坊自动降级至 CPU PIL 兜底，尚未释放 Wan 2.1 电影级画质潜力。",
            "hypothesis": "为 12GB RX 6750 GRE 预置一键预热检查清单与显存水位阈值，在人工启动 ComfyUI 后自动无缝升级至 S2/S3 档位，零 OOM 提升画质。",
            "priority": 84,
            "surface": "video_pipeline_orchestration",
        })
    if int(perf.get("total_feedback_records") or 0) < 3:
        candidates.append({
            "key": "soul_evo_creative_feedback_loop_v1",
            "title": "创作复盘闭环加速：自动把实测完播率与封面胜率回灌灵机妙想权重",
            "problem": f"当前仅有 {perf.get('total_feedback_records', 0)} 条已发布作品表现数据，创意火花尚缺真实观众留存曲线校准。",
            "hypothesis": "通过统一创作台一键回填真实播放/收藏/完播率，自动调整下一轮粤语钩子与视觉风格权重，形成数据复利。",
            "priority": 82,
            "surface": "creative_performance_loop",
        })
    candidates.append({
        "key": f"soul_evo_serendipity_bridge_{hashlib.sha256((focus_note or 'default').encode('utf-8')).hexdigest()[:8]}",
        "title": f"灵枢自主进化：{focus_note or '跨界知识星图 × 粤语视频工坊直连蒸馏'}",
        "problem": "Research Wiki 知识节点、哲学公理与创意工坊仍需更多自动化跨界碰撞，以持续产出不可复制的独特作品。",
        "hypothesis": "将高频好奇心前沿节点与哲学公理定期蒸馏为低风险候选火花，由创造者一键选中落地，保持 100% 人工审批与双轨隔离。",
        "priority": 78,
        "surface": "soul_spark_synthesis",
    })

    imp_db = ws / "data" / "improvements.sqlite3"
    created: list[dict[str, Any]] = []
    with ImprovementStore(imp_db) as store:
        for cand in candidates[:3]:
            prop = store.create_proposal(
                cand["title"],
                cand["problem"],
                cand["hypothesis"],
                priority=int(cand["priority"]),
                metadata={
                    "origin": "muse_soul_spark_engine",
                    "surface": cand["surface"],
                    "protected_surface_touched": False,
                    "human_approval_required": True,
                    "focus": focus_note or None,
                    "baseline_open_proposals": evo["open_proposals"],
                },
                source_feedback_id=cand["key"],
            )
            created.append(prop)

    mem_receipt = _record_agent_track_episode(
        ws,
        f"自主进化体检完成：生成/刷新 {len(created)} 条待人工审批改进提案（未触碰受保护安全面）。",
        source="soul_spark_engine:propose_evolution",
        kind="episode",
    )
    return {
        "ok": True,
        "protected_surface_touched": False,
        "human_approval_required": True,
        "proposals_count": len(created),
        "proposals": created,
        "agent_memory": mem_receipt,
    }


def dispatch_soul_engine_action(
    workspace_root: str | Path,
    action: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Execute one Commander-authorized Soul/VRAM action."""
    ws = Path(workspace_root).resolve()
    data = dict(payload or {})
    if action == "synthesize_sparks":
        return synthesize_creative_sparks(
            ws,
            seed_topic=str(data.get("topic") or data.get("seed_topic") or ""),
            count=int(data.get("count") or 3),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "materialize_spark":
        return materialize_spark_to_studio(
            ws,
            topic=str(data.get("topic") or ""),
            title=str(data.get("title") or ""),
            language=str(data.get("language") or "zh-HK"),
            style=str(data.get("style") or "editorial"),
            tier=str(data.get("tier") or "auto"),
            shot_count=int(data.get("shot_count") or 3),
            spark_id=str(data.get("spark_id") or ""),
        )
    if action == "propose_evolution":
        return propose_autonomous_evolution(
            ws,
            focus=str(data.get("focus") or ""),
        )
    if action == "build_vram_plan":
        return build_vram_relay_plan(
            ws,
            topic=str(data.get("topic") or ""),
            language=str(data.get("language") or "zh-HK"),
            target_tier=str(data.get("tier") or "auto"),
            shot_count=int(data.get("shot_count") or 3),
            style=str(data.get("style") or "editorial"),
            persist=bool(data.get("persist", True)),
        )
    if action == "release_vram":
        return release_comfyui_vram()
    if action == "soul_talk":
        from muse.soul_dialogue_engine import converse_with_soul
        return converse_with_soul(
            ws,
            message=str(data.get("message") or ""),
            mode=str(data.get("mode") or "awakened"),
            language=str(data.get("language") or "zh-HK"),
            want_voice=bool(data.get("want_voice", True)),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "build_distribution_kit":
        from muse.publish_distribution_hub import build_four_platform_publish_pack
        return build_four_platform_publish_pack(
            ws,
            topic=str(data.get("topic") or ""),
            cantonese_hook=str(data.get("cantonese_hook") or ""),
            contrarian_thesis=str(data.get("contrarian_thesis") or ""),
            visual_motif=str(data.get("visual_motif") or ""),
            language=str(data.get("language") or "zh-HK"),
            source_run_dir=str(data.get("source_run_dir") or ""),
        )
    if action == "signoff_distribution_kit":
        from muse.publish_distribution_hub import approve_publish_pack
        return approve_publish_pack(
            ws,
            pack_id=str(data.get("pack_id") or ""),
            approved_by=str(data.get("approved_by") or ""),
        )
    if action == "distill_memory":
        from muse.soul_memory_distiller import distill_living_memory
        return distill_living_memory(
            ws,
            focus=str(data.get("focus") or ""),
        )
    if action == "incubate_dream":
        from muse.soul_dream_incubator import incubate_soul_dream
        return incubate_soul_dream(
            ws,
            seed_mood=str(data.get("seed_mood") or data.get("mood") or ""),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "resonate_stars":
        from muse.soul_dream_incubator import resonate_constellation_stars
        return resonate_constellation_stars(
            ws,
            star_a_id=str(data.get("star_a_id") or ""),
            star_a_label=str(data.get("star_a_label") or ""),
            star_a_detail=str(data.get("star_a_detail") or ""),
            star_b_id=str(data.get("star_b_id") or ""),
            star_b_label=str(data.get("star_b_label") or ""),
            star_b_detail=str(data.get("star_b_detail") or ""),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "render_soul_film":
        from muse.soul_dream_incubator import render_soul_film_direct
        return render_soul_film_direct(
            ws,
            title=str(data.get("title") or ""),
            hook=str(data.get("hook") or ""),
            thesis=str(data.get("thesis") or ""),
            visual_motif=str(data.get("visual_motif") or ""),
            sensory_palette=data.get("sensory_palette") if isinstance(data.get("sensory_palette"), dict) else None,
            language=str(data.get("language") or "zh-HK"),
            tier=str(data.get("tier") or "auto"),
            shot_count=int(data.get("shot_count") or 3),
            source_id=str(data.get("source_id") or ""),
        )
    if action == "review_evolution":
        from muse.soul_evolution_studio import review_evolution_proposal
        return review_evolution_proposal(
            ws,
            proposal_id=str(data.get("proposal_id") or ""),
            decision=str(data.get("decision") or ""),
            reviewed_by=str(data.get("reviewed_by") or ""),
            note=str(data.get("note") or ""),
        )
    if action == "review_philosophy":
        from muse.soul_evolution_studio import review_philosophy_proposal
        return review_philosophy_proposal(
            ws,
            proposal_id=str(data.get("proposal_id") or ""),
            decision=str(data.get("decision") or ""),
            reviewed_by=str(data.get("reviewed_by") or ""),
        )
    if action == "push_wan21_comfy":
        from muse.soul_evolution_studio import dispatch_wan21_comfy_film
        return dispatch_wan21_comfy_film(
            ws,
            title=str(data.get("title") or ""),
            prompt=str(data.get("prompt") or ""),
            tier=str(data.get("tier") or "auto"),
            film_id=str(data.get("film_id") or ""),
            execute_live=bool(data.get("execute_live", True)),
        )
    if action == "convene_parliament":
        from muse.soul_inner_parliament import convene_inner_parliament
        return convene_inner_parliament(
            ws,
            topic=str(data.get("topic") or ""),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "run_cruise":
        from muse.soul_inner_parliament import run_serendipity_cruise
        return run_serendipity_cruise(
            ws,
            focus=str(data.get("focus") or ""),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "seal_chronicle":
        from muse.soul_chronicle_worldview import seal_soul_chronicle
        return seal_soul_chronicle(
            ws,
            title=str(data.get("title") or ""),
            reflection=str(data.get("reflection") or ""),
        )
    if action == "forge_worldview":
        from muse.soul_chronicle_worldview import forge_worldview_bible
        raw_motifs = data.get("recurring_motifs")
        motifs_list = raw_motifs if isinstance(raw_motifs, list) else None
        return forge_worldview_bible(
            ws,
            title=str(data.get("title") or ""),
            core_myth=str(data.get("core_myth") or ""),
            visual_grammar=str(data.get("visual_grammar") or ""),
            recurring_motifs=motifs_list,
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "weave_episode":
        from muse.soul_chronicle_worldview import weave_series_episode
        return weave_series_episode(
            ws,
            bible_id=str(data.get("bible_id") or ""),
            episode_topic=str(data.get("episode_topic") or data.get("topic") or ""),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "run_grand_symphony":
        from muse.soul_autonomous_theater import run_soul_grand_symphony
        return run_soul_grand_symphony(
            ws,
            topic=str(data.get("topic") or ""),
            bible_id=str(data.get("bible_id") or ""),
            language=str(data.get("language") or "zh-HK"),
            tier=str(data.get("tier") or "auto"),
            shot_count=int(data.get("shot_count") or 3),
            use_local_llm=bool(data.get("use_local_llm", True)),
            push_wan21_live=bool(data.get("push_wan21_live", False)),
        )
    if action == "critique_film":
        from muse.soul_aesthetic_podcast import critique_soul_film
        return critique_soul_film(
            ws,
            film_id=str(data.get("film_id") or ""),
            push_evolution=bool(data.get("push_evolution", True)),
        )
    if action == "produce_podcast":
        from muse.soul_aesthetic_podcast import produce_soul_podcast
        return produce_soul_podcast(
            ws,
            topic=str(data.get("topic") or ""),
            pair_key=str(data.get("pair_key") or "rebel_vs_philosopher"),
            language=str(data.get("language") or "zh-HK"),
            use_local_llm=bool(data.get("use_local_llm", True)),
        )
    if action == "breed_dna":
        from muse.soul_dna_director import breed_aesthetic_dna
        raw_parents = data.get("parent_film_ids")
        parent_ids = raw_parents if isinstance(raw_parents, list) else None
        return breed_aesthetic_dna(
            ws,
            name=str(data.get("name") or ""),
            parent_film_ids=parent_ids,
            mutation_seed=str(data.get("mutation_seed") or ""),
        )
    if action == "director_recut":
        from muse.soul_dna_director import direct_critique_recut
        return direct_critique_recut(
            ws,
            film_id=str(data.get("film_id") or ""),
            dna_id=str(data.get("dna_id") or ""),
            tier=str(data.get("tier") or "S1"),
            shot_count=int(data.get("shot_count") or 3),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "export_soul_archive":
        from muse.soul_dna_director import export_sovereign_soul_archive
        return export_sovereign_soul_archive(
            ws,
            label=str(data.get("label") or ""),
        )
    if action == "cast_72_skill":
        from muse.soul_72_transformations import cast_transformation
        return cast_transformation(
            ws,
            code_or_name=str(data.get("skill") or data.get("code") or "T01"),
            intent=str(data.get("intent") or ""),
            language=str(data.get("language") or "zh-HK"),
            film_id=str(data.get("film_id") or ""),
            use_local_llm=bool(data.get("use_local_llm", False)),
        )
    if action == "fuse_72_combo":
        from muse.soul_72_transformations import fuse_combo_transformation
        raw_codes = data.get("codes")
        codes_list = [str(c) for c in raw_codes] if isinstance(raw_codes, list) else []
        return fuse_combo_transformation(
            ws,
            codes=codes_list,
            combo_name=str(data.get("name") or data.get("combo_name") or ""),
            intent=str(data.get("intent") or ""),
        )
    if action == "run_72_swarm":
        from muse.soul_72_transformations import run_creative_swarm
        raw_skills = data.get("skill_codes")
        skills_list = [str(c) for c in raw_skills] if isinstance(raw_skills, list) else None
        return run_creative_swarm(
            ws,
            topic=str(data.get("topic") or ""),
            skill_codes=skills_list,
            language=str(data.get("language") or "zh-HK"),
            auto_produce_audio=bool(data.get("auto_produce_audio", True)),
        )
    if action == "run_72_chain":
        from muse.soul_72_transformations import execute_skill_chain
        raw_codes = data.get("codes")
        codes_list = [str(c) for c in raw_codes] if isinstance(raw_codes, list) else None
        return execute_skill_chain(
            ws,
            goal=str(data.get("goal") or ""),
            preset=str(data.get("preset") or ""),
            template_id=str(data.get("template_id") or ""),
            codes=codes_list,
            language=str(data.get("language") or "zh-HK"),
            max_steps=int(data.get("max_steps") or 4),
            use_local_llm=bool(data.get("use_local_llm", False)),
            auto_wan21_stage=bool(data.get("auto_wan21_stage", False)),
        )
    if action == "save_72_template":
        from muse.soul_72_transformations import save_chain_template
        raw_codes = data.get("codes")
        codes_list = [str(c) for c in raw_codes] if isinstance(raw_codes, list) else None
        return save_chain_template(
            ws,
            name=str(data.get("name") or ""),
            codes=codes_list,
            goal=str(data.get("goal") or ""),
            preset=str(data.get("preset") or ""),
            language=str(data.get("language") or "zh-HK"),
            auto_wan21_stage=bool(data.get("auto_wan21_stage", False)),
        )
    if action == "run_72_arena":
        from muse.soul_72_transformations import run_72_chain_arena
        raw_a = data.get("codes_a")
        raw_b = data.get("codes_b")
        return run_72_chain_arena(
            ws,
            goal=str(data.get("goal") or ""),
            preset_a=str(data.get("preset_a") or "viral_short_pipeline"),
            preset_b=str(data.get("preset_b") or "podcast_and_publish"),
            codes_a=[str(c) for c in raw_a] if isinstance(raw_a, list) else None,
            codes_b=[str(c) for c in raw_b] if isinstance(raw_b, list) else None,
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "export_72_pack":
        from muse.soul_72_transformations import export_72_skill_pack
        raw_mats = data.get("selected_material_codes")
        return export_72_skill_pack(
            ws,
            label=str(data.get("label") or ""),
            include_combos=bool(data.get("include_combos", True)),
            include_templates=bool(data.get("include_templates", True)),
            include_custom_materials=bool(data.get("include_custom_materials", True)),
            include_elixirs=bool(data.get("include_elixirs", True)),
            include_mixes=bool(data.get("include_mixes", True)),
            selected_material_codes=[str(x) for x in raw_mats] if isinstance(raw_mats, list) else None,
        )
    if action == "import_72_pack":
        from muse.soul_72_transformations import import_72_skill_pack
        raw_doc = data.get("pack_data")
        return import_72_skill_pack(
            ws,
            pack_data=raw_doc if isinstance(raw_doc, dict) else None,
            pack_path=str(data.get("pack_path") or ""),
        )
    if action == "generate_72_grimoire":
        from muse.soul_72_transformations import generate_72_grimoire_html
        return generate_72_grimoire_html(ws, title=str(data.get("title") or ""))
    if action == "harvest_72_spirit_tide":
        from muse.soul_72_transformations import harvest_spirit_tide
        return harvest_spirit_tide(
            ws,
            material_code=str(data.get("material_code") or ""),
            focus=str(data.get("focus") or ""),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "run_72_series_schedule":
        from muse.soul_72_transformations import run_series_72_schedule
        return run_series_72_schedule(
            ws,
            series_title=str(data.get("series_title") or data.get("title") or ""),
            episodes=int(data.get("episodes") or 3),
            material_code=str(data.get("material_code") or ""),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "refine_72_elixir":
        from muse.soul_72_transformations import refine_spirit_elixir
        raw_mats = data.get("material_codes")
        mats_list = [str(x) for x in raw_mats] if isinstance(raw_mats, list) else ["M01", "M02", "M05"]
        return refine_spirit_elixir(
            ws,
            material_codes=mats_list,
            elixir_name=str(data.get("elixir_name") or data.get("name") or ""),
            skill_code=str(data.get("skill_code") or "T20"),
            intent=str(data.get("intent") or ""),
            auto_render_film=bool(data.get("auto_render_film", False)),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "dispatch_72_elixir_wan21":
        from muse.soul_72_transformations import dispatch_elixir_to_wan21
        return dispatch_elixir_to_wan21(
            ws,
            elixir_id=str(data.get("elixir_id") or ""),
            tier=str(data.get("tier") or ""),
            execute_live=bool(data.get("execute_live", False)),
            extra_prompt=str(data.get("extra_prompt") or ""),
        )
    if action == "draw_72_oracle":
        from muse.soul_72_transformations import draw_spirit_oracle
        return draw_spirit_oracle(
            ws,
            seed_hint=str(data.get("seed_hint") or ""),
        )
    if action == "run_72_grand_symphony":
        from muse.soul_72_transformations import run_nine_palace_symphony
        raw_mats = data.get("material_codes")
        raw_skills = data.get("skill_codes")
        return run_nine_palace_symphony(
            ws,
            topic=str(data.get("topic") or ""),
            material_codes=[str(x) for x in raw_mats] if isinstance(raw_mats, list) else None,
            skill_codes=[str(x) for x in raw_skills] if isinstance(raw_skills, list) else None,
            auto_render_film=bool(data.get("auto_render_film", True)),
            execute_live_wan21=bool(data.get("execute_live_wan21", False)),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "bundle_72_symphony_zip":
        from muse.soul_72_transformations import package_symphony_release_zip
        return package_symphony_release_zip(
            ws,
            symphony_id=str(data.get("symphony_id") or ""),
            label=str(data.get("label") or ""),
        )
    if action == "run_72_series_symphony":
        from muse.soul_72_transformations import run_series_nine_palace_batch
        return run_series_nine_palace_batch(
            ws,
            series_title=str(data.get("series_title") or data.get("title") or ""),
            episodes=int(data.get("episodes") or 3),
            auto_render_film=bool(data.get("auto_render_film", False)),
            auto_package_zip=bool(data.get("auto_package_zip", True)),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "forge_72_spirit_material":
        from muse.soul_72_transformations import forge_custom_spirit_material
        return forge_custom_spirit_material(
            ws,
            name=str(data.get("name") or ""),
            grade=str(data.get("grade") or "仙品"),
            element=str(data.get("element") or "木"),
            realm_key=str(data.get("realm_key") or data.get("realm") or "visual"),
            aura_power=int(data.get("aura_power") or 185),
            sonic_freq_hz=float(data.get("sonic_freq_hz") or 528.0),
            visual_palette=str(data.get("visual_palette") or ""),
            vitality_note=str(data.get("vitality_note") or ""),
            creative_hook=str(data.get("creative_hook") or ""),
        )
    if action == "mix_72_spirit_materials":
        from muse.soul_72_transformations import synthesize_multi_material_mix_wav
        raw_codes = data.get("material_codes")
        return synthesize_multi_material_mix_wav(
            ws,
            material_codes=[str(x) for x in raw_codes] if isinstance(raw_codes, list) else None,
            title=str(data.get("title") or ""),
            duration_sec=float(data.get("duration_sec") or 6.0),
            style=str(data.get("style") or "vitality_chord"),
        )
    if action == "bridge_72_mix_film":
        from muse.soul_72_phase27_studio import bridge_mix_to_local_film
        return bridge_mix_to_local_film(
            ws,
            mix_id=str(data.get("mix_id") or ""),
            title=str(data.get("title") or ""),
            skill_code=str(data.get("skill_code") or "T20"),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "branch_72_series_symphony":
        from muse.soul_72_phase27_studio import branch_series_nine_palace
        return branch_series_nine_palace(
            ws,
            parent_batch_id=str(data.get("parent_batch_id") or ""),
            branch_title=str(data.get("branch_title") or data.get("title") or ""),
            branch_twist=str(data.get("branch_twist") or data.get("twist") or ""),
            episodes=int(data.get("episodes") or 2),
            auto_package_zip=bool(data.get("auto_package_zip", True)),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "export_72_branch_wan21":
        from muse.soul_72_phase28_studio import export_branch_wan21_batch
        return export_branch_wan21_batch(
            ws,
            branch_id=str(data.get("branch_id") or ""),
            tier=str(data.get("tier") or ""),
            prompt_note=str(data.get("prompt_note") or data.get("note") or ""),
        )
    if action == "pack_72_series_omnibus":
        from muse.soul_72_phase29_studio import export_series_omnibus_zip
        return export_series_omnibus_zip(
            ws,
            parent_batch_id=str(data.get("parent_batch_id") or data.get("parent_id") or ""),
            label=str(data.get("label") or ""),
            include_audio=bool(data.get("include_audio", True)),
        )
    if action == "apply_72_element_prescription":
        from muse.soul_72_phase30_studio import apply_five_element_prescription
        return apply_five_element_prescription(
            ws,
            goal=str(data.get("goal") or ""),
            element=str(data.get("element") or ""),
            count=int(data.get("count") or 3),
            duration_sec=float(data.get("duration_sec") or 6.0),
        )
    if action == "restore_72_series_omnibus":
        from muse.soul_72_phase30_studio import import_series_omnibus_zip
        return import_series_omnibus_zip(
            ws,
            zip_id=str(data.get("zip_id") or ""),
            zip_path=str(data.get("zip_path") or ""),
            zip_base64=str(data.get("zip_base64") or ""),
            filename_hint=str(data.get("filename") or data.get("filename_hint") or ""),
        )
    if action == "bridge_72_element_prescription":
        from muse.soul_72_phase31_studio import bridge_prescription_to_film_and_wan21
        return bridge_prescription_to_film_and_wan21(
            ws,
            prescription_id=str(data.get("prescription_id") or ""),
            goal=str(data.get("goal") or ""),
            element=str(data.get("element") or ""),
            count=int(data.get("count") or 3),
            duration_sec=float(data.get("duration_sec") or 5.0),
            tier=str(data.get("tier") or ""),
            language=str(data.get("language") or "zh-HK"),
        )
    if action == "audit_72_omnibus_diff":
        from muse.soul_72_phase31_studio import diff_series_omnibus_zip
        return diff_series_omnibus_zip(
            ws,
            zip_id=str(data.get("zip_id") or ""),
            zip_path=str(data.get("zip_path") or ""),
            zip_base64=str(data.get("zip_base64") or ""),
            filename_hint=str(data.get("filename") or data.get("filename_hint") or ""),
        )
    if action == "pack_72_bridge_bundle":
        from muse.soul_72_phase32_studio import export_prescription_bridge_zip
        return export_prescription_bridge_zip(
            ws,
            bridge_id=str(data.get("bridge_id") or ""),
            label=str(data.get("label") or ""),
            include_audio=bool(data.get("include_audio", True)),
        )
    if action == "audit_72_bridge_zip_diff":
        from muse.soul_72_phase33_studio import diff_prescription_bridge_zip
        return diff_prescription_bridge_zip(
            ws,
            zip_id=str(data.get("zip_id") or ""),
            zip_path=str(data.get("zip_path") or ""),
            zip_base64=str(data.get("zip_base64") or ""),
            filename_hint=str(data.get("filename") or data.get("filename_hint") or ""),
        )
    if action == "restore_72_bridge_zip":
        from muse.soul_72_phase33_studio import import_prescription_bridge_zip
        return import_prescription_bridge_zip(
            ws,
            zip_id=str(data.get("zip_id") or ""),
            zip_path=str(data.get("zip_path") or ""),
            zip_base64=str(data.get("zip_base64") or ""),
            filename_hint=str(data.get("filename") or data.get("filename_hint") or ""),
        )
    if action == "export_72_spirit_almanac":
        from muse.soul_72_phase33_studio import export_spirit_creative_almanac
        return export_spirit_creative_almanac(
            ws,
            title=str(data.get("title") or ""),
        )
    if action == "record_72_starmap_snapshot":
        from muse.soul_72_phase34_studio import record_starmap_snapshot
        return record_starmap_snapshot(
            ws,
            label=str(data.get("label") or ""),
        )
    if action == "export_72_almanac_html":
        from muse.soul_72_phase34_studio import export_almanac_html_edition
        return export_almanac_html_edition(
            ws,
            title=str(data.get("title") or ""),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "prioritize_72_wan21_queue":
        from muse.soul_72_phase34_studio import update_wan21_queue_priority
        return update_wan21_queue_priority(
            ws,
            item_id=str(data.get("item_id") or ""),
            priority=str(data.get("priority") or "high"),
            note=str(data.get("note") or ""),
        )
    if action == "record_72_wan21_qc":
        from muse.soul_72_phase34_studio import record_wan21_render_qc
        return record_wan21_render_qc(
            ws,
            item_id=str(data.get("item_id") or ""),
            sharpness=int(data.get("sharpness", 88)),
            motion_stability=int(data.get("motion_stability", 86)),
            elemental_resonance=int(data.get("elemental_resonance", 92)),
            notes=str(data.get("notes") or ""),
        )
    if action == "promote_72_wan21_publish_pack":
        from muse.soul_72_phase35_studio import promote_qc_wan21_to_publish_pack
        return promote_qc_wan21_to_publish_pack(
            ws,
            item_id=str(data.get("item_id") or ""),
            language=str(data.get("language") or "zh-HK"),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "benchmark_72_custom_combos":
        from muse.soul_72_phase35_studio import benchmark_72_combos
        cids = data.get("combo_ids") if isinstance(data.get("combo_ids"), list) else None
        return benchmark_72_combos(
            ws,
            combo_ids=[str(c) for c in cids] if cids else None,
            goal=str(data.get("goal") or ""),
        )
    if action == "export_72_combo_pack_action":
        from muse.soul_72_phase35_studio import export_72_combo_pack
        cids = data.get("combo_ids") if isinstance(data.get("combo_ids"), list) else None
        return export_72_combo_pack(
            ws,
            label=str(data.get("label") or ""),
            combo_ids=[str(c) for c in cids] if cids else None,
        )
    if action == "import_72_combo_pack_action":
        from muse.soul_72_phase35_studio import import_72_combo_pack
        payload_obj = data.get("pack_payload") if isinstance(data.get("pack_payload"), dict) else None
        return import_72_combo_pack(
            ws,
            pack_json=str(data.get("pack_json") or ""),
            pack_path=str(data.get("pack_path") or ""),
            pack_payload=payload_obj,
        )
    if action == "plan_72_wave_calendar":
        from muse.soul_72_phase36_studio import schedule_publish_wave
        return schedule_publish_wave(
            ws,
            title=str(data.get("title") or ""),
            cadence_days=int(data.get("cadence_days") or 2),
            start_date=str(data.get("start_date") or ""),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "update_72_wave_slot":
        from muse.soul_72_phase36_studio import update_publish_wave_slot
        return update_publish_wave_slot(
            ws,
            wave_id=str(data.get("wave_id") or ""),
            slot_id=str(data.get("slot_id") or ""),
            status=str(data.get("status") or "human_signed_ready"),
            human_reviewer=str(data.get("human_reviewer") or "creator"),
        )
    if action == "export_72_unified_migration":
        from muse.soul_72_phase36_studio import export_unified_72_migration_bundle
        return export_unified_72_migration_bundle(
            ws,
            label=str(data.get("label") or ""),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "diff_72_unified_migration":
        from muse.soul_72_phase36_studio import diff_unified_72_migration_bundle
        payload_obj = data.get("bundle_payload") if isinstance(data.get("bundle_payload"), dict) else None
        return diff_unified_72_migration_bundle(
            ws,
            bundle_json=str(data.get("bundle_json") or ""),
            bundle_path=str(data.get("bundle_path") or ""),
            bundle_payload=payload_obj,
        )
    if action == "apply_72_unified_migration":
        from muse.soul_72_phase36_studio import apply_unified_72_migration_bundle
        payload_obj = data.get("bundle_payload") if isinstance(data.get("bundle_payload"), dict) else None
        return apply_unified_72_migration_bundle(
            ws,
            bundle_json=str(data.get("bundle_json") or ""),
            bundle_path=str(data.get("bundle_path") or ""),
            bundle_payload=payload_obj,
        )
    if action == "render_72_wave_sheet":
        from muse.soul_72_phase37_studio import render_wave_release_sheet_html
        return render_wave_release_sheet_html(
            ws,
            wave_id=str(data.get("wave_id") or ""),
            title=str(data.get("title") or ""),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "scan_72_sovereign_health":
        from muse.soul_72_phase37_studio import run_sovereign_health_audit
        return run_sovereign_health_audit(
            ws,
            max_zips=int(data.get("max_zips") or 32),
            write_md=bool(data.get("write_md", True)),
        )
    if action == "master_72_spirit_album":
        from muse.soul_72_phase38_studio import master_spirit_soundscape_album
        return master_spirit_soundscape_album(
            ws,
            title=str(data.get("title") or ""),
            tracks_count=int(data.get("tracks_count") or 4),
            style=str(data.get("style") or "vitality_symphony"),
            pack_zip=bool(data.get("pack_zip", True)),
        )
    if action == "record_72_realm_checkpoint":
        from muse.soul_72_phase38_studio import record_realm_growth_checkpoint
        return record_realm_growth_checkpoint(
            ws,
            note=str(data.get("note") or ""),
        )
    raise ValueError(f"unsupported soul engine action: {action!r}")


def handle_soul_api(
    method: str,
    path: str,
    query: str,
    raw_body: bytes,
    workspace_root: str | Path,
) -> tuple[int, dict[str, Any]]:
    """Unified Bearer-authenticated HTTP handler for ``/api/v1/soul/*``."""
    ws = Path(workspace_root).resolve()
    clean_path = str(path or "").rstrip("/")
    verb = str(method or "GET").upper()
    params = parse_qs(query or "")

    if verb == "GET":
        if clean_path == "/api/v1/soul/pulse":
            return 200, {"api_version": 1, "ok": True, "pulse": build_soul_pulse(ws)}
        if clean_path == "/api/v1/soul/vram-status":
            return 200, {"api_version": 1, "ok": True, "vram": probe_vram_ecosystem(ws)}
        if clean_path == "/api/v1/soul/sparks":
            limit = max(1, min(50, int((params.get("limit") or ["12"])[0])))
            return 200, {"api_version": 1, "ok": True, "sparks": _read_recent_sparks(ws, limit=limit)}
        if clean_path == "/api/v1/soul/dialogue":
            from muse.soul_dialogue_engine import SOUL_MODES, discover_local_llm_brain, read_dialogue_history
            limit = max(1, min(50, int((params.get("limit") or ["16"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "modes": list(SOUL_MODES.values()),
                "brain": discover_local_llm_brain(),
                "history": read_dialogue_history(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/publish-packs":
            from muse.publish_distribution_hub import list_publish_packs
            limit = max(1, min(50, int((params.get("limit") or ["12"])[0])))
            return 200, {"api_version": 1, "ok": True, "packs": list_publish_packs(ws, limit=limit)}
        if clean_path == "/api/v1/soul/fast-anything":
            from muse.publish_distribution_hub import read_fast_anything_guard_snapshot
            return 200, {"api_version": 1, "ok": True, "guard": read_fast_anything_guard_snapshot(ws)}
        if clean_path == "/api/v1/soul/constellation":
            from muse.soul_memory_distiller import build_soul_constellation
            return 200, {"api_version": 1, "ok": True, "constellation": build_soul_constellation(ws)}
        if clean_path == "/api/v1/soul/dreams":
            from muse.soul_dream_incubator import list_resonance_links, list_soul_dreams, list_soul_films
            limit = max(1, min(30, int((params.get("limit") or ["12"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "dreams": list_soul_dreams(ws, limit=limit),
                "films": list_soul_films(ws, limit=limit),
                "resonance_links": list_resonance_links(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/evolution-workshop":
            from muse.soul_evolution_studio import get_evolution_workshop_snapshot
            limit = max(1, min(40, int((params.get("limit") or ["16"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "workshop": get_evolution_workshop_snapshot(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/parliament":
            from muse.soul_inner_parliament import PARLIAMENT_COUNCIL, list_cruise_briefings, list_parliament_sessions
            limit = max(1, min(20, int((params.get("limit") or ["8"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "council": list(PARLIAMENT_COUNCIL),
                "sessions": list_parliament_sessions(ws, limit=limit),
                "cruises": list_cruise_briefings(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/chronicle":
            from muse.soul_chronicle_worldview import build_soul_chronicle
            limit = max(1, min(30, int((params.get("limit") or ["10"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "chronicle": build_soul_chronicle(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/worldviews":
            from muse.soul_chronicle_worldview import list_worldview_bibles
            limit = max(1, min(30, int((params.get("limit") or ["12"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "bibles": list_worldview_bibles(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/theater":
            from muse.soul_autonomous_theater import SYMPHONY_ACTS, build_live_soul_telemetry, list_symphony_runs
            limit = max(1, min(20, int((params.get("limit") or ["8"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "acts_plan": list(SYMPHONY_ACTS),
                "telemetry": build_live_soul_telemetry(ws),
                "symphonies": list_symphony_runs(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/aesthetic-hub":
            from muse.soul_aesthetic_podcast import build_live_aesthetic_ops_summary
            limit = max(1, min(20, int((params.get("limit") or ["8"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "hub": build_live_aesthetic_ops_summary(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/podcast-audio":
            from muse.soul_aesthetic_podcast import read_podcast_audio_data_url
            pod_id = str((params.get("podcast_id") or [""])[0]).strip()
            try:
                audio = read_podcast_audio_data_url(ws, pod_id)
                return 200, {"api_version": 1, **audio}
            except (ValueError, FileNotFoundError) as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/dna-vault":
            from muse.soul_dna_director import build_dna_director_vault
            limit = max(1, min(20, int((params.get("limit") or ["8"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "vault": build_dna_director_vault(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/72-skills":
            from muse.soul_72_transformations import build_72_skills_snapshot
            limit = max(1, min(30, int((params.get("limit") or ["12"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "skills72": build_72_skills_snapshot(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/72-audio":
            from muse.soul_72_transformations import read_72_audio_data_url
            audio_id = str((params.get("audio_id") or [""])[0]).strip()
            try:
                audio = read_72_audio_data_url(ws, audio_id)
                return 200, {"api_version": 1, **audio}
            except (ValueError, FileNotFoundError) as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-chain-plan":
            from muse.soul_72_transformations import plan_skill_chain
            goal = str((params.get("goal") or [""])[0]).strip()
            preset = str((params.get("preset") or [""])[0]).strip()
            template_id = str((params.get("template_id") or [""])[0]).strip()
            raw_codes = str((params.get("codes") or [""])[0]).strip()
            codes_list = [c.strip() for c in raw_codes.split(",") if c.strip()] if raw_codes else None
            max_steps = max(2, min(6, int((params.get("max_steps") or ["4"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "plan": plan_skill_chain(
                    ws,
                    goal=goal,
                    preset=preset,
                    template_id=template_id,
                    codes=codes_list,
                    max_steps=max_steps,
                ),
            }
        if clean_path == "/api/v1/soul/72-chains":
            from muse.soul_72_transformations import CHAIN_PRESETS, build_72_skills_snapshot
            limit = max(1, min(30, int((params.get("limit") or ["12"])[0])))
            snap = build_72_skills_snapshot(ws, limit=limit)
            return 200, {
                "api_version": 1,
                "ok": True,
                "presets": list(CHAIN_PRESETS),
                "templates": snap.get("chain_templates") or [],
                "chains": snap.get("recent_chains") or [],
            }
        if clean_path == "/api/v1/soul/72-templates":
            from muse.soul_72_transformations import list_chain_templates
            limit = max(1, min(50, int((params.get("limit") or ["30"])[0])))
            return 200, {
                "api_version": 1,
                "ok": True,
                "templates": list_chain_templates(ws, limit=limit),
            }
        if clean_path == "/api/v1/soul/72-evolution":
            from muse.soul_72_transformations import recommend_72_evolution
            return 200, {
                "api_version": 1,
                "ok": True,
                "evolution_radar": recommend_72_evolution(ws),
            }
        if clean_path == "/api/v1/soul/72-arenas":
            from muse.soul_72_transformations import build_72_skills_snapshot
            limit = max(1, min(30, int((params.get("limit") or ["12"])[0])))
            snap = build_72_skills_snapshot(ws, limit=limit)
            return 200, {
                "api_version": 1,
                "ok": True,
                "arenas": snap.get("recent_arenas") or [],
                "packs": snap.get("recent_packs") or [],
                "latest_grimoire": snap.get("latest_grimoire"),
            }
        if clean_path == "/api/v1/soul/72-grimoire-latest":
            from muse.soul_72_transformations import build_72_skills_snapshot
            snap = build_72_skills_snapshot(ws, limit=5)
            return 200, {
                "api_version": 1,
                "ok": True,
                "grimoire": snap.get("latest_grimoire"),
            }
        if clean_path == "/api/v1/soul/72-grimoire-html":
            from muse.soul_72_transformations import read_latest_grimoire_html
            return 200, {"api_version": 1, **read_latest_grimoire_html(ws)}
        if clean_path == "/api/v1/soul/72-spirit-realm":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            return 200, {
                "api_version": 1,
                "ok": True,
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-elixirs":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            cr = compute_cultivation_realm_state(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "elixirs": cr.get("recent_elixirs") or [],
                "cultivation_realm": cr,
            }
        if clean_path == "/api/v1/soul/72-milestones":
            from muse.soul_72_transformations import compute_spirit_milestones
            return 200, {
                "api_version": 1,
                "ok": True,
                "milestones": compute_spirit_milestones(ws),
            }
        if clean_path == "/api/v1/soul/72-elixir-wan21":
            from muse.soul_72_transformations import compute_spirit_milestones
            ms = compute_spirit_milestones(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "dispatches": ms.get("recent_wan21_dispatches") or [],
                "milestones": ms,
            }
        if clean_path == "/api/v1/soul/72-oracle":
            from muse.soul_72_transformations import get_daily_spirit_oracle
            return 200, {"api_version": 1, **get_daily_spirit_oracle(ws)}
        if clean_path == "/api/v1/soul/72-grand-symphonies":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            cr = compute_cultivation_realm_state(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "symphonies": cr.get("recent_grand_symphonies") or [],
                "cultivation_realm": cr,
            }
        if clean_path == "/api/v1/soul/72-release-zips":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            cr = compute_cultivation_realm_state(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "release_zips": cr.get("recent_release_zips") or [],
                "cultivation_realm": cr,
            }
        if clean_path == "/api/v1/soul/72-release-zip":
            from muse.soul_72_transformations import read_release_zip_data_url
            zip_id = str((params.get("zip_id") or [""])[0]).strip()
            try:
                bundle = read_release_zip_data_url(ws, zip_id)
                return 200, {"api_version": 1, **bundle}
            except (ValueError, FileNotFoundError) as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-series-symphonies":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            cr = compute_cultivation_realm_state(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "series_symphonies": cr.get("recent_series_symphonies") or [],
                "cultivation_realm": cr,
            }
        if clean_path == "/api/v1/soul/72-materials":
            from muse.soul_72_transformations import compute_cultivation_realm_state
            cr = compute_cultivation_realm_state(ws)
            return 200, {
                "api_version": 1,
                "ok": True,
                "materials": cr.get("materials") or [],
                "total_materials_count": cr.get("total_materials_count") or 0,
                "custom_materials_count": cr.get("custom_materials_count") or 0,
                "cultivation_realm": cr,
            }
        if clean_path == "/api/v1/soul/72-material-preview":
            from muse.soul_72_transformations import synthesize_material_preview_wav
            m_code = str((params.get("code") or ["M01"])[0]).strip()
            try:
                prev = synthesize_material_preview_wav(ws, material_code=m_code)
                return 200, {"api_version": 1, **prev}
            except ValueError as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-release-zip-manifest":
            from muse.soul_72_transformations import inspect_release_zip_manifest
            zip_id = str((params.get("zip_id") or [""])[0]).strip()
            try:
                insp = inspect_release_zip_manifest(ws, zip_id)
                return 200, {"api_version": 1, **insp}
            except (ValueError, FileNotFoundError) as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-material-mixes":
            from muse.soul_72_transformations import compute_cultivation_realm_state, list_spirit_mixes
            lim = int((params.get("limit") or ["20"])[0] or 20)
            return 200, {
                "api_version": 1,
                "ok": True,
                "mixes": list_spirit_mixes(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-signoff-ledger":
            from muse.soul_72_transformations import build_four_platform_signoff_ledger
            lim = int((params.get("limit") or ["30"])[0] or 30)
            return 200, {
                "api_version": 1,
                "ok": True,
                "ledger": build_four_platform_signoff_ledger(ws, limit=lim),
            }
        if clean_path == "/api/v1/soul/72-mix-films":
            from muse.soul_72_phase27_studio import list_mix_films
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["20"])[0] or 20)
            return 200, {
                "api_version": 1,
                "ok": True,
                "mix_films": list_mix_films(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-series-branches":
            from muse.soul_72_phase27_studio import list_series_branches
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["20"])[0] or 20)
            return 200, {
                "api_version": 1,
                "ok": True,
                "series_branches": list_series_branches(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-branch-wan21":
            from muse.soul_72_phase28_studio import list_branch_wan21_batches
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["20"])[0] or 20)
            return 200, {
                "api_version": 1,
                "ok": True,
                "wan21_batches": list_branch_wan21_batches(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-genealogy-svg":
            from muse.soul_72_phase29_studio import build_interactive_genealogy_topology
            return 200, {"api_version": 1, **build_interactive_genealogy_topology(ws)}
        if clean_path == "/api/v1/soul/72-genealogy-node":
            from muse.soul_72_phase29_studio import inspect_genealogy_node
            node_id = str((params.get("node_id") or [""])[0]).strip()
            node_kind = str((params.get("node_kind") or [""])[0]).strip()
            try:
                insp = inspect_genealogy_node(ws, node_id=node_id, node_kind=node_kind)
                return 200, {"api_version": 1, **insp}
            except (ValueError, FileNotFoundError) as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-series-omnibus":
            from muse.soul_72_phase29_studio import list_series_omnibus_zips
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "omnibus_zips": list_series_omnibus_zips(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-element-prescription":
            from muse.soul_72_phase30_studio import recommend_five_element_prescription
            goal = str((params.get("goal") or [""])[0]).strip()
            elem = str((params.get("element") or [""])[0]).strip()
            cnt = int((params.get("count") or ["3"])[0] or 3)
            return 200, {
                "api_version": 1,
                **recommend_five_element_prescription(ws, goal=goal, element=elem, count=cnt),
            }
        if clean_path == "/api/v1/soul/72-omnibus-imports":
            from muse.soul_72_phase30_studio import list_omnibus_imports
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "omnibus_imports": list_omnibus_imports(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-element-bridges":
            from muse.soul_72_phase31_studio import list_prescription_bridges
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "prescription_bridges": list_prescription_bridges(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-starmap-svg":
            from muse.soul_72_phase32_studio import build_spirit_realm_starmap_svg
            return 200, {
                "api_version": 1,
                **build_spirit_realm_starmap_svg(ws),
            }
        if clean_path == "/api/v1/soul/72-bridge-zips":
            from muse.soul_72_phase32_studio import list_prescription_bridge_zips
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "bridge_zips": list_prescription_bridge_zips(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-bridge-zip-imports":
            from muse.soul_72_phase33_studio import list_bridge_zip_imports
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "bridge_zip_imports": list_bridge_zip_imports(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-almanacs":
            from muse.soul_72_phase33_studio import list_spirit_almanacs
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "almanacs": list_spirit_almanacs(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-starmap-history":
            from muse.soul_72_phase34_studio import build_starmap_evolution_svg
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                **build_starmap_evolution_svg(ws, limit=lim),
            }
        if clean_path == "/api/v1/soul/72-almanac-html-editions":
            from muse.soul_72_phase34_studio import list_almanac_html_editions
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "almanac_html_editions": list_almanac_html_editions(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-almanac-html-preview":
            from muse.soul_72_phase34_studio import read_almanac_html_edition
            eid = str((params.get("edition_id") or [""])[0] or "")
            try:
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    **read_almanac_html_edition(ws, edition_id=eid),
                }
            except ValueError as exc:
                return 404, {"api_version": 1, "ok": False, "error": str(exc)}
        if clean_path == "/api/v1/soul/72-wan21-queue":
            from muse.soul_72_phase34_studio import build_wan21_priority_queue
            lim = int((params.get("limit") or ["24"])[0] or 24)
            return 200, {
                "api_version": 1,
                **build_wan21_priority_queue(ws, limit=lim),
            }
        if clean_path == "/api/v1/soul/72-wan21-qc-promotions":
            from muse.soul_72_phase35_studio import list_qc_publish_promotions
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "qc_promotions": list_qc_publish_promotions(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-combo-benchmarks":
            from muse.soul_72_phase35_studio import list_combo_benchmarks, list_combo_packs
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "combo_benchmarks": list_combo_benchmarks(ws, limit=lim),
                "combo_packs": list_combo_packs(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-publish-waves":
            from muse.soul_72_phase36_studio import build_publish_wave_calendar
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["8"])[0] or 8)
            cal = build_publish_wave_calendar(ws, limit=lim)
            return 200, {
                "api_version": 1,
                **cal,
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-migration-bundles":
            from muse.soul_72_phase36_studio import list_unified_migration_bundles
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "migration_bundles": list_unified_migration_bundles(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-wave-sheets":
            from muse.soul_72_phase37_studio import list_wave_release_sheets
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "wave_sheets": list_wave_release_sheets(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-wave-sheet-preview":
            from muse.soul_72_phase37_studio import read_wave_release_sheet_html
            sid = str((params.get("sheet_id") or [""])[0] or "")
            res = read_wave_release_sheet_html(ws, sheet_id=sid)
            return (200 if res.get("ok") else 404), {"api_version": 1, **res}
        if clean_path == "/api/v1/soul/72-sovereign-health":
            from muse.soul_72_phase37_studio import get_latest_sovereign_health
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["8"])[0] or 8)
            h = get_latest_sovereign_health(ws, limit=lim)
            return 200, {
                "api_version": 1,
                **h,
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-spirit-albums":
            from muse.soul_72_phase38_studio import list_spirit_albums
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["12"])[0] or 12)
            return 200, {
                "api_version": 1,
                "ok": True,
                "spirit_albums": list_spirit_albums(ws, limit=lim),
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        if clean_path == "/api/v1/soul/72-album-preview":
            from muse.soul_72_phase38_studio import read_spirit_album_exhibition_html
            aid = str((params.get("album_id") or [""])[0] or "")
            res = read_spirit_album_exhibition_html(ws, album_id=aid)
            return (200 if res.get("ok") else 404), {"api_version": 1, **res}
        if clean_path == "/api/v1/soul/72-album-audio":
            from muse.soul_72_phase38_studio import read_spirit_album_audio_data_url
            aid = str((params.get("album_id") or [""])[0] or "")
            res = read_spirit_album_audio_data_url(ws, album_id=aid)
            return (200 if res.get("ok") else 404), {"api_version": 1, **res}
        if clean_path == "/api/v1/soul/72-realm-checkpoints":
            from muse.soul_72_phase38_studio import build_realm_checkpoint_hub
            from muse.soul_72_transformations import compute_cultivation_realm_state
            lim = int((params.get("limit") or ["8"])[0] or 8)
            hub = build_realm_checkpoint_hub(ws, limit=lim)
            return 200, {
                "api_version": 1,
                **hub,
                "cultivation_realm": compute_cultivation_realm_state(ws),
            }
        return 404, {"api_version": 1, "ok": False, "error": f"unknown soul GET route: {clean_path}"}

    if verb == "POST":
        action = POST_ACTION_MAP.get(clean_path)
        if not action:
            return 404, {"api_version": 1, "ok": False, "error": f"unknown soul POST route: {clean_path}"}
        if len(raw_body or b"") > MAX_BODY:
            return 413, {"api_version": 1, "ok": False, "error": "request body too large"}
        try:
            payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 400, {"api_version": 1, "ok": False, "error": "invalid JSON body"}
        if not isinstance(payload, dict):
            return 400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"}

        req_key = str(payload.get("request_key") or uuid.uuid4().hex)
        ticket = submit_and_wait(
            ws,
            handler=HANDLER_SOUL_ENGINE,
            route_args={"action": action, "payload": payload},
            title=f"Soul Engine: {action}",
            objective=f"Execute Soul & VRAM Engine action {action} via MuseCommander",
            request_key=req_key,
            wait_seconds=45.0,
        )
        status = ticket.get("status")
        if status == "succeeded":
            return 200, {
                "api_version": 1,
                "ok": True,
                "ticket_id": ticket.get("ticket_id"),
                "receipt_sha256": ticket.get("receipt_sha256"),
                "result": ticket.get("output"),
            }
        if status == "pending_approval":
            return 202, {
                "api_version": 1,
                "ok": False,
                "status": "pending_approval",
                "ticket_id": ticket.get("ticket_id"),
                "error": "Commander ticket awaiting human approval",
            }
        return 422, {
            "api_version": 1,
            "ok": False,
            "status": status,
            "ticket_id": ticket.get("ticket_id"),
            "error": ticket.get("detail") or ticket.get("error_code") or "soul engine action failed",
        }

    return 405, {"api_version": 1, "ok": False, "error": f"method not allowed: {verb}"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul",
        description="Muse 灵枢灵魂与自主进化引擎（灵魂脉搏 · 灵机妙想 · 自主进化提案 · 显存接力）",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("pulse", help="查看 Muse 当前灵魂脉搏、哲学公理、双轨记忆生态与显存状态")

    p_spark = sub.add_parser("spark", help="通过 MuseCommander 合成反常识灵机妙想火花")
    p_spark.add_argument("--topic", default="", help="灵感种子主题（留空自动取知识前沿）")
    p_spark.add_argument("--count", type=int, default=3, help="火花数量（1..5）")
    p_spark.add_argument("--language", default="zh-HK", help="表达语种（默认 zh-HK）")
    p_spark.add_argument("--no-llm", action="store_true", help="跳过本地 Qwen4，仅用跨界象征引擎")

    p_evo = sub.add_parser("evolve", help="通过 MuseCommander 生成待人工审批的自主进化提案")
    p_evo.add_argument("--focus", default="", help="聚焦进化方向")

    sub.add_parser("vram", help="查看 12GB 显存接力生态状态")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "pulse"

    if cmd == "pulse":
        print(json.dumps(build_soul_pulse(ws), ensure_ascii=False, indent=2))
        return 0
    if cmd == "vram":
        print(json.dumps(probe_vram_ecosystem(ws), ensure_ascii=False, indent=2))
        return 0
    if cmd == "spark":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/spark",
            "",
            json.dumps({
                "topic": args.topic,
                "count": args.count,
                "language": args.language,
                "use_local_llm": not args.no_llm,
            }, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1
    if cmd == "evolve":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/evolve-propose",
            "",
            json.dumps({"focus": args.focus}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
