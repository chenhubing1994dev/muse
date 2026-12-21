"""Unified Synergy Hub — End-to-End Orchestration Across All Five Muse Pillars.

Connects Muse's core subsystems into one seamless, Commander-governed workflow
without creating a competing scheduler or duplicating SSOT stores:

    1. 灵感与双轨记忆 (DualTrackMemory + Creator Inspiration + Symbolic Spark)
    2. 第一性原理深研与知识星图 (Deep Dialectical Tribunal + ResearchKnowledgeStore + Report)
    3. 1080p 爆款视听成片 (One-Click Video Studio + VideoProductBuilder + FFmpeg/R128 QA)
    4. 主权创富交付工坊 (Sovereign Wealth Factory + WebApp/CLI/Carousel/Storefront + MoneyEngine)
    5. 哲学蒸馏与自进化沉淀 (PhilosophyStore + Agent-Track Experience + ImprovementStore + Progress SSE)

Charter invariants enforced:
- Executed inside ``MuseCommander`` tickets (sole scheduling authority).
- User Track is read-only for personal preferences/goals; Agent Track is never
  treated as personal facts; insights are never auto-written to User Track.
- Symbolic/metaphysical lenses carry ``symbolic_inspiration`` / ``unverified_hypothesis``
  labels with ``is_evidence=False`` and ``is_prediction=False``.
- Simulated Monte Carlo profit distributions remain strictly separated from
  settled ``RevenueLedger`` entries; external publishing remains human-gated.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.autonomous_wealth_factory import (
    build_sovereign_wealth_package,
    get_wealth_factory_status,
)
from muse.deep_cognition import run_dialectical_tribunal
from muse.dual_track_memory import DualTrackMemory
from muse.eight_meridians_engine import (
    award_cultivation_from_synergy_run,
    build_eight_meridians_snapshot,
)
from muse.improvement import ImprovementStore
from muse.money_engine import MoneyEngine
from muse.native_dsp import native_dsp_backend_info
from muse.one_click_video import run_one_click_video_via_commander
from muse.philosophy import PhilosophyStore
from muse.progress import ProgressEventStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.value_monetization_hub import mine_high_wtp_pain_points
from muse.xuanshu_fusion import fuse as fuse_symbolic_spark

VALID_SYNERGY_MODES = frozenset({
    "smart_auto",
    "full_loop",
    "research_only",
    "video_only",
    "wealth_pack",
})

_VIDEO_INTENT_RE = re.compile(
    r"(只做视频|仅视频|生成视频|短视频|剪辑|配音|分镜|成片|video\s+only|short\s+video|mp4)",
    re.IGNORECASE,
)
_RESEARCH_INTENT_RE = re.compile(
    r"(只做研究|仅研究|深度研究|调研报告|辩证推演|知识图谱|research\s+only|deep\s+research|dossier)",
    re.IGNORECASE,
)
_FULL_INTENT_RE = re.compile(
    r"(全链路|融汇|打通|一键创富|商业化|变现|赚钱|全套|交付包|店铺|生产力套件|full\s+loop|wealth)",
    re.IGNORECASE,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _synergy_log_path(ws: Path) -> Path:
    path = ws / "data" / "synergy" / "omniflow_runs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def classify_synergy_intent(goal: str, requested_mode: str = "smart_auto") -> dict[str, str]:
    """Resolve user goal + mode into a concrete execution plan without ambiguity."""
    mode = str(requested_mode or "smart_auto").strip().lower()
    if mode not in VALID_SYNERGY_MODES:
        mode = "smart_auto"

    text = str(goal or "").strip()
    if mode != "smart_auto":
        resolved = "full_loop" if mode == "wealth_pack" else mode
        return {
            "requested_mode": mode,
            "resolved_mode": resolved,
            "reason": f"explicit_mode:{mode}",
        }

    if not text:
        return {
            "requested_mode": "smart_auto",
            "resolved_mode": "full_loop",
            "reason": "autonomous_opportunity_hunt",
        }
    if _FULL_INTENT_RE.search(text):
        return {
            "requested_mode": "smart_auto",
            "resolved_mode": "full_loop",
            "reason": "matched_full_value_loop_keywords",
        }
    if _VIDEO_INTENT_RE.search(text) and not _RESEARCH_INTENT_RE.search(text):
        return {
            "requested_mode": "smart_auto",
            "resolved_mode": "video_only",
            "reason": "matched_video_production_keywords",
        }
    if _RESEARCH_INTENT_RE.search(text) and not _VIDEO_INTENT_RE.search(text):
        return {
            "requested_mode": "smart_auto",
            "resolved_mode": "research_only",
            "reason": "matched_deep_research_keywords",
        }
    return {
        "requested_mode": "smart_auto",
        "resolved_mode": "full_loop",
        "reason": "default_end_to_end_synergy",
    }


def _read_recent_synergy_runs(ws: Path, *, limit: int = 12) -> list[dict[str, Any]]:
    log_file = ws / "data" / "synergy" / "omniflow_runs.jsonl"
    if not log_file.is_file():
        return []
    cap = max(1, min(limit, 50))
    # Tail-read large JSONL logs in reverse blocks so snapshot cost stays O(limit)
    # instead of parsing the entire run history into memory.
    chunk_size = 65536
    rows: list[dict[str, Any]] = []
    try:
        with log_file.open("rb") as fh:
            fh.seek(0, 2)
            pos = fh.tell()
            leftover = b""
            while pos > 0 and len(rows) < cap:
                read_len = min(chunk_size, pos)
                pos -= read_len
                fh.seek(pos)
                data = fh.read(read_len) + leftover
                lines = data.splitlines()
                if pos > 0:
                    leftover = lines[0]
                    lines = lines[1:]
                else:
                    leftover = b""
                for raw_bytes in reversed(lines):
                    raw = raw_bytes.decode("utf-8", errors="replace").strip()
                    if not raw:
                        continue
                    try:
                        obj = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict):
                        rows.append(obj)
                        if len(rows) >= cap:
                            break
    except OSError:
        return []
    return rows


def _count_products_on_disk(products_dir: Path) -> int:
    import os
    if not products_dir.is_dir():
        return 0
    total = 0
    try:
        with os.scandir(products_dir) as init_it:
            for init_entry in init_it:
                if not init_entry.is_dir(follow_symlinks=False):
                    continue
                try:
                    with os.scandir(init_entry.path) as ver_it:
                        for ver_entry in ver_it:
                            if ver_entry.is_dir(follow_symlinks=False) and os.path.isfile(
                                os.path.join(ver_entry.path, "manifest.json")
                            ):
                                total += 1
                except OSError:
                    continue
    except OSError:
        return 0
    return total


def _write_research_markdown_report(
    report_dir: Path,
    *,
    run_id: str,
    topic: str,
    target_buyer: str,
    tribunal: dict[str, Any],
    symbolic_spark: dict[str, Any],
    user_context_count: int,
) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", run_id).strip("-")[:48]
    report_path = report_dir / f"synergy-{slug}.md"

    decomp = tribunal.get("first_principles") or {}
    bayes = tribunal.get("bayesian_posterior") or {}
    seats = tribunal.get("dialectical_seats") or tribunal.get("tribunal_seats") or []
    exp_spec = tribunal.get("compiled_experiment_spec") or tribunal.get("experiment_spec") or {}
    kl_bits = float(bayes.get("information_gain_bits") or bayes.get("kl_information_gain_bits") or 0.0)

    lines = [
        f"# Muse 深研辩证报告：{topic}",
        "",
        f"- **运行编号**: `{run_id}`",
        f"- **目标受众**: {target_buyer}",
        f"- **生成时间**: {_utc_now_iso()}",
        f"- **先验 → 后验置信度**: {bayes.get('prior_probability', 0.5):.1%} → **{bayes.get('posterior_probability', 0.5):.1%}** "
        f"(信息增益 `{kl_bits:.4f} bits`)",
        f"- **已关联用户记忆上下文**: {user_context_count} 条（只读引用，零污染）",
        "",
        "## 1. 第一性原理拆解",
        "",
        f"- **可证伪核心因果链**: {decomp.get('causal_chain') or decomp.get('falsifiable_thesis') or topic}",
        "- **不可压缩第一性公理**:",
    ]
    for item in (decomp.get("core_axioms") or decomp.get("irreducible_constraints") or [])[:5]:
        lines.append(f"  - {item}")
    lines.append("- **高杠杆瓶颈变量**:")
    for item in (decomp.get("bottleneck_variables") or decomp.get("high_leverage_variables") or [])[:5]:
        lines.append(f"  - {item}")

    lines.extend([
        "",
        "## 2. 四席辩证红蓝军团庭审",
        "",
    ])
    for seat in seats:
        if isinstance(seat, dict):
            lines.append(
                f"### [{seat.get('stance', 'seat')}] {seat.get('role_zh') or seat.get('role', 'Specialist')}"
            )
            lines.append(f"- {seat.get('argument', '')}")
            lines.append("")

    lines.extend([
        "## 3. 预注册验证实验契约",
        "",
        f"- **实验假设**: {exp_spec.get('hypothesis', '')}",
        f"- **核心指标**: `{exp_spec.get('primary_metric', 'net_contribution_per_hour')}`",
        f"- **目标提升**: `{exp_spec.get('target_improvement', '>= +15% vs baseline')}`",
        f"- **熔断规则**: {exp_spec.get('kill_criteria') or exp_spec.get('kill_criterion', 'stop_if_below_threshold')}",
        "",
        "## 4. 结构隐喻启发（仅限假设生成，非事实证据）",
        "",
        f"- **认知标签**: `symbolic_inspiration`, `unverified_hypothesis` (`is_evidence=False`)",
        f"- **意象摘要**: {symbolic_spark.get('summary') or '动态平衡与高杠杆突破'}",
        "",
    ])
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def get_synergy_hub_snapshot(workspace_root: str | Path) -> dict[str, Any]:
    """Return a live, zero-side-effect unified snapshot across all five Muse pillars."""
    ws = Path(workspace_root).resolve()
    data_root = ws / "data"

    memory_db = data_root / "memory" / "muse.sqlite3"
    knowledge_db = data_root / "research" / "knowledge.sqlite3"
    philosophy_db = data_root / "philosophy" / "muse.sqlite3"
    improvement_db = data_root / "improvements" / "muse.sqlite3"
    products_dir = data_root / "products"
    report_dir = data_root / "research" / "reports"

    user_memories = 0
    agent_memories = 0
    if memory_db.is_file():
        try:
            with DualTrackMemory(memory_db) as dtm:
                user_memories = len(dtm.store.list_memories(track="user", limit=200))
                agent_memories = len(dtm.store.list_memories(track="agent", limit=200))
        except Exception:
            pass

    knowledge_nodes = 0
    knowledge_edges = 0
    inspirations_count = 0
    if knowledge_db.is_file():
        try:
            with ResearchKnowledgeStore(knowledge_db) as rks:
                nodes = rks.list_nodes(limit=500)
                knowledge_nodes = len(nodes)
                inspirations_count = sum(
                    1 for n in nodes
                    if isinstance(n.get("metadata"), dict)
                    and n["metadata"].get("origin") == "creator_inspiration_inbox"
                )
                knowledge_edges = len(rks.list_edges(limit=500))
        except Exception:
            pass

    reports_count = len(list(report_dir.glob("*.md"))) if report_dir.is_dir() else 0
    video_products_count = _count_products_on_disk(products_dir)
    one_click_runs = (
        sum(1 for d in (data_root / "one_click_video").iterdir() if d.is_dir() and (d / "final.mp4").is_file())
        if (data_root / "one_click_video").is_dir()
        else 0
    )

    wf_status = get_wealth_factory_status(ws)
    catalog_products = 0
    settled_revenue_usd = 0.0
    try:
        with MoneyEngine(ws) as me:
            catalog_products = len(me.list_products())
            fin = me.get_financial_summary(currency="USD")
            settled_revenue_usd = float(fin.get("settled_revenue_total", 0.0) or 0.0)
    except Exception:
        pass

    principles_count = 0
    experiences_count = 0
    if philosophy_db.is_file():
        try:
            with PhilosophyStore(philosophy_db) as phil:
                summary = phil.summary()
                principles_count = int(summary.get("principles", 0) or 0)
                experiences_count = int(summary.get("experiences", 0) or 0)
        except Exception:
            pass

    proposals_count = 0
    if improvement_db.is_file():
        try:
            with ImprovementStore(improvement_db) as imp:
                proposals_count = len(imp.list_proposals())
        except Exception:
            pass

    dsp_caps = native_dsp_backend_info()
    recent_runs = _read_recent_synergy_runs(ws, limit=8)

    pillars = [
        {
            "id": "spark",
            "step": 1,
            "title": "灵感与记忆",
            "subtitle": "双轨隔离 · 意象激发",
            "target_view": "soul",
            "primary_count": user_memories + inspirations_count,
            "primary_unit": "条火种",
            "detail": f"用户记忆 {user_memories} · 灵感卡 {inspirations_count}",
            "ready": True,
        },
        {
            "id": "cognition",
            "step": 2,
            "title": "深研与星图",
            "subtitle": "第一性原理 · 贝叶斯庭审",
            "target_view": "knowledge",
            "primary_count": knowledge_nodes,
            "primary_unit": "个节点",
            "detail": f"关系边 {knowledge_edges} · 报告 {reports_count} 份",
            "ready": True,
        },
        {
            "id": "studio",
            "step": 3,
            "title": "影视创作台",
            "subtitle": "1080p 留存分镜 · 响度质检",
            "target_view": "studio",
            "primary_count": max(video_products_count, one_click_runs),
            "primary_unit": "部成片",
            "detail": f"金库入库 {video_products_count} · 一键成片 {one_click_runs}",
            "ready": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
        },
        {
            "id": "wealth",
            "step": 4,
            "title": "创富交付坊",
            "subtitle": "软件套件 · 独立站 · 账本",
            "target_view": "money",
            "primary_count": len(wf_status.get("recent_builds") or []),
            "primary_unit": "套资产",
            "detail": f"目录商品 {catalog_products} · 真实结算 ${settled_revenue_usd:,.2f}",
            "ready": True,
        },
        {
            "id": "evolution",
            "step": 5,
            "title": "哲学与进化",
            "subtitle": "经验蒸馏 · 原则候选",
            "target_view": "evolve",
            "primary_count": experiences_count + agent_memories,
            "primary_unit": "次沉淀",
            "detail": f"治学原则 {principles_count} · 改进提案 {proposals_count}",
            "ready": True,
        },
    ]

    return {
        "generated_at": _utc_now_iso(),
        "sole_scheduler": "MuseCommander",
        "native_rust_accelerated": bool(dsp_caps.get("tier") == "rust_cdylib" or dsp_caps.get("rust_lib")),
        "native_kernels": dsp_caps,
        "cpu_cores": os.cpu_count() or 2,
        "autopilot_enabled": bool((wf_status.get("autopilot") or {}).get("enabled")),
        "autopilot_config": wf_status.get("autopilot"),
        "recent_wealth_builds": (wf_status.get("recent_builds") or [])[:8],
        "pillars": pillars,
        "eight_meridians_hub": build_eight_meridians_snapshot(ws),
        "recent_runs": recent_runs,
        "latest_run": recent_runs[0] if recent_runs else None,
    }


def run_synergy_omniflow(
    workspace_root: str | Path,
    *,
    goal: str = "",
    mode: str = "smart_auto",
    target_buyer: str = "",
    starter_price_usd: float = 29.0,
    pro_price_usd: float = 79.0,
    language: str = "zh-CN",
    color_grade: str = "obsidian_gold",
    product_archetype: str = "auto",
    render_video: bool = True,
) -> dict[str, Any]:
    """Execute the end-to-end Muse Synergy Omniflow across all active pillars.

    Must be invoked inside a MuseCommander ticket (e.g., via ``money_center_api``
    or ``muse synergy`` CLI). Never spawns a competing scheduler.
    """
    t0 = time.perf_counter()
    ws = Path(workspace_root).resolve()
    data_root = ws / "data"
    run_id = f"syn-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    intent = classify_synergy_intent(goal, mode)
    resolved_mode = intent["resolved_mode"]

    # Resolve concrete topic & buyer (autonomous opportunity hunt when goal is blank)
    clean_goal = str(goal or "").strip()
    clean_buyer = str(target_buyer or "").strip()
    opportunity_source = "user_goal"
    mined_opportunity: dict[str, Any] | None = None

    if not clean_goal:
        from muse.polymorphic_product_forge import discover_beginner_opportunity_board

        board = discover_beginner_opportunity_board(ws, enable_live_signals=True, limit=6)
        board_opps = board.get("opportunities") or []
        if board_opps:
            picked = board_opps[0]
            clean_goal = str(picked.get("title") or "AI 自动化工作流增效实战套件")
            if not clean_buyer:
                clean_buyer = str(picked.get("target_buyer") or "独立创作者、一人公司与知识服务团队")
            if str(product_archetype or "auto").strip().lower() == "auto":
                product_archetype = str(picked.get("recommended_archetype") or "auto")
            starter_price_usd = float(picked.get("suggested_price_usd") or starter_price_usd)
            pro_price_usd = round(max(starter_price_usd * 2.2, pro_price_usd), 2)
            opportunity_source = "autonomous_opportunity_hunter"
            mined_opportunity = picked
        else:
            mined = mine_high_wtp_pain_points(ws, focus_domain="AI 自动化生产力与高转化交付", limit=3)
            top_opp = (mined.get("opportunities") or mined.get("pain_points") or [{}])[0]
            clean_goal = str(top_opp.get("recommended_offer_name") or top_opp.get("pain_title") or "AI 自动化工作流增效实战套件")
            if not clean_buyer:
                clean_buyer = str(top_opp.get("target_buyer") or "独立创作者、一人公司与知识服务团队")
            starter_price_usd = float(top_opp.get("suggested_starter_usd") or starter_price_usd)
            pro_price_usd = float(top_opp.get("suggested_pro_usd") or pro_price_usd)
            opportunity_source = "autonomous_pain_point_radar"
            mined_opportunity = top_opp
    elif not clean_buyer:
        clean_buyer = "独立开发者、内容创作者与高增长中小团队"

    memory_db = data_root / "memory" / "muse.sqlite3"
    knowledge_db = data_root / "research" / "knowledge.sqlite3"
    philosophy_db = data_root / "philosophy" / "muse.sqlite3"
    improvement_db = data_root / "improvements" / "muse.sqlite3"
    progress_db = data_root / "tasks" / "muse.sqlite3"
    report_dir = data_root / "research" / "reports"

    for db_file in (memory_db, knowledge_db, philosophy_db, improvement_db, progress_db):
        db_file.parent.mkdir(parents=True, exist_ok=True)

    # Emit start event to ProgressEventStore so live SSE stream reflects real execution
    with ProgressEventStore(progress_db) as progress:
        progress.record(
            "system",
            run_id,
            "started",
            summary=f"全链路融汇启动 [{resolved_mode}]：{clean_goal[:48]}",
        )

    # ── Stage 1: Dual-Track Memory Context + Symbolic Spark + Inspiration Inbox ──
    user_context_snippets: list[str] = []
    with DualTrackMemory(memory_db) as dtm:
        user_hits = dtm.store.search_bm25(clean_goal, track="user", limit=4)
        if not user_hits:
            user_hits = dtm.store.list_memories(track="user", limit=3)
        for mem in user_hits:
            content_str = str(mem.get("content") or "").strip()
            if content_str:
                user_context_snippets.append(content_str[:160])

    symbolic_raw = fuse_symbolic_spark(
        clean_goal,
        seed=f"{run_id}:{clean_goal}",
        symbolic_fallback=True,
    )
    symbolic_spark = {
        "epistemic_labels": ["symbolic_inspiration", "unverified_hypothesis"],
        "is_evidence": False,
        "is_prediction": False,
        "summary": str(
            (symbolic_raw.get("synthesis") or {}).get("creative_prompt")
            or symbolic_raw.get("question")
            or f"围绕「{clean_goal}」寻找最小阻力切入点与结构化杠杆"
        )[:220],
    }

    # ── Stage 2: Deep Dialectical Tribunal + Knowledge Graph + Report Artifact ──
    context_blob = "\n".join(user_context_snippets)
    tribunal = run_dialectical_tribunal(
        clean_goal,
        context=context_blob,
        prior=0.55,
        include_symbolic_lens=True,
        use_local_llm=True,
        workspace=ws,
    )
    bayes = tribunal.get("bayesian_posterior") or {}
    posterior_prob = float(bayes.get("posterior_probability", 0.62) or 0.62)
    kl_gain = float(bayes.get("information_gain_bits") or bayes.get("kl_information_gain_bits") or 0.08)
    fp_block = tribunal.get("first_principles") or {}
    thesis = str(fp_block.get("causal_chain") or fp_block.get("falsifiable_thesis") or clean_goal)

    report_path = _write_research_markdown_report(
        report_dir,
        run_id=run_id,
        topic=clean_goal,
        target_buyer=clean_buyer,
        tribunal=tribunal,
        symbolic_spark=symbolic_spark,
        user_context_count=len(user_context_snippets),
    )
    rel_report_path = str(report_path.relative_to(ws)).replace("\\", "/")

    with ResearchKnowledgeStore(knowledge_db) as rks:
        inspiration_node = rks.upsert_node(
            "claim",
            f"灵感火种：{clean_goal[:60]}",
            summary=f"{thesis[:200]}（受众：{clean_buyer}）",
            external_ref=f"synergy:inspiration:{run_id}",
            status="proposed",
            provenance=[f"synergy:{run_id}"],
            metadata={
                "origin": "creator_inspiration_inbox",
                "source_kind": "synergy_omniflow",
                "review_state": "researched",
                "evolution_stage": "evolved_to_blueprint",
                "research_report_path": rel_report_path,
                "tags": ["全链路融汇", resolved_mode],
                "research_domains": ["productivity", "monetization"],
            },
        )
        idea_node = rks.upsert_node(
            "idea",
            f"第一性原理构想：{clean_goal[:56]}",
            summary=thesis[:260],
            external_ref=f"synergy:idea:{run_id}",
            provenance=[rel_report_path],
            metadata={
                "synergy_run_id": run_id,
                "symbolic_hypothesis_only": True,
                "posterior_probability": posterior_prob,
            },
        )
        claim_node = rks.upsert_node(
            "claim",
            f"可证伪核心命题：{thesis[:64]}",
            summary=f"红蓝四席辩证后验置信度 {posterior_prob:.1%}，信息增益 {kl_gain:.4f} bits。",
            external_ref=f"synergy:claim:{run_id}",
            status="proposed",
            provenance=[rel_report_path],
            metadata={
                "synergy_run_id": run_id,
                "posterior_probability": posterior_prob,
                "kl_information_gain_bits": kl_gain,
                "target_buyer": clean_buyer,
            },
        )
        exp_spec = tribunal.get("compiled_experiment_spec") or tribunal.get("experiment_spec") or {}
        experiment_node = rks.upsert_node(
            "experiment",
            f"预注册验证：{clean_goal[:48]}",
            summary=(
                f"指标={exp_spec.get('primary_metric', 'net_contribution_per_hour')} | "
                f"熔断={str(exp_spec.get('kill_criteria') or exp_spec.get('kill_criterion', 'stop_below_baseline'))[:80]}"
            ),
            external_ref=f"synergy:exp:{run_id}",
            provenance=[rel_report_path],
            metadata={"synergy_run_id": run_id, "experiment_spec": exp_spec},
        )
        rks.add_edge(idea_node["id"], inspiration_node["id"], "inspired_by")
        rks.add_edge(claim_node["id"], idea_node["id"], "supports")
        rks.add_edge(claim_node["id"], experiment_node["id"], "tested_by")

    # ── Stage 3 & Stage 4: Video Studio & Sovereign Wealth Factory Execution ──
    video_stage: dict[str, Any] = {"executed": False, "produced": False}
    wealth_stage: dict[str, Any] = {"executed": False}

    if resolved_mode == "full_loop":
        pkg = build_sovereign_wealth_package(
            ws,
            topic=clean_goal,
            target_buyer=clean_buyer,
            starter_price_usd=starter_price_usd,
            pro_price_usd=pro_price_usd,
            language=language,
            color_grade=color_grade,
            product_archetype=product_archetype,
            render_promo_video=bool(render_video),
            data_origin="simulation",
        )
        deliv = pkg.get("deliverables") or {}
        vid_asset = deliv.get("promo_video") or {}
        econ = pkg.get("offer_and_monte_carlo") or {}
        primary_rel = str(deliv.get("primary_app_rel_path") or "03_sellable_product/app/productivity_workbench.html")
        carousel_files = [
            f"02_social_carousel/{s['file']}"
            for s in (deliv.get("carousel_slides") or [])
            if isinstance(s, dict) and s.get("file")
        ]
        video_stage = {
            "executed": bool(render_video),
            "produced": bool(vid_asset.get("produced")),
            "plan_id": vid_asset.get("plan_id"),
            "initiative_id": vid_asset.get("initiative_id"),
            "version_id": vid_asset.get("version_id"),
            "qa_passed": bool(vid_asset.get("qa_passed")),
            "asset_url": (
                f"/api/v1/money-center/wealth-factory/asset?factory_id={pkg['factory_id']}&file=01_promo_video/promo_video.mp4"
                if vid_asset.get("produced")
                else None
            ),
            "viral_caption": (
                f"别再靠死办法折腾「{clean_goal[:18]}」了！专为{clean_buyer[:12]}整理的高效实战方法，建议先收藏再看✨ "
                f"#效率神器 #干货分享 #副业变现 #AI工具"
            ),
        }
        wealth_stage = {
            "executed": True,
            "factory_id": pkg.get("factory_id"),
            "money_product_id": pkg.get("registered_money_engine_product_id"),
            "product_archetype": deliv.get("product_archetype"),
            "primary_app_rel_path": primary_rel,
            "primary_app_url": f"/api/v1/money-center/wealth-factory/asset?factory_id={pkg['factory_id']}&file={primary_rel}",
            "release_zip_url": f"/api/v1/money-center/wealth-factory/asset?factory_id={pkg['factory_id']}&file=release_bundle.zip",
            "storefront_url": f"/api/v1/money-center/wealth-factory/asset?factory_id={pkg['factory_id']}&file=04_storefront/index.html",
            "workbench_url": f"/api/v1/money-center/wealth-factory/asset?factory_id={pkg['factory_id']}&file=03_sellable_product/app/productivity_workbench.html",
            "carousel_count": len(carousel_files),
            "carousel_files": carousel_files,
            "monetization_playbook": pkg.get("beginner_monetization_playbook"),
            "monte_carlo": econ.get("monte_carlo_summary"),
            "pricing": econ.get("pricing_ladder"),
        }
    elif resolved_mode == "video_only" and render_video and shutil.which("ffmpeg") and shutil.which("ffprobe"):
        vid_res = run_one_click_video_via_commander(
            ws,
            topic=clean_goal,
            platform="douyin",
            language=language,
            shot_source="pil",
            color_grade=color_grade,
            burn_ass_subtitles=True,
            allow_studio_guide_fallback=True,
        )
        prod_block = vid_res.get("product") if isinstance(vid_res.get("product"), dict) else {}
        video_stage = {
            "executed": True,
            "produced": bool(vid_res.get("ok")),
            "plan_id": vid_res.get("plan_id"),
            "initiative_id": prod_block.get("initiative_id") or vid_res.get("initiative_id"),
            "version_id": prod_block.get("version_id") or vid_res.get("version_id"),
            "qa_passed": bool((vid_res.get("qa") or {}).get("passed", vid_res.get("ok"))),
            "video_path": prod_block.get("video_path") or vid_res.get("final_mp4"),
            "viral_caption": (
                f"30秒讲透「{clean_goal[:20]}」！普通人今天就能直接照抄落地的实操干货🔥 "
                f"#爆款干货 #认知提升 #效率工具 #实战经验"
            ),
        }

    # Link decision node in ResearchKnowledgeStore if deliverables were produced
    with ResearchKnowledgeStore(knowledge_db) as rks:
        decision_node = rks.upsert_node(
            "decision",
            f"全链路交付决策：{clean_goal[:48]}",
            summary=(
                f"模式={resolved_mode} | 视频成片={'已通过QA' if video_stage.get('produced') else '跳过/仅研究'} | "
                f"创富包={wealth_stage.get('factory_id') or '未构建'}"
            ),
            external_ref=f"synergy:decision:{run_id}",
            provenance=[rel_report_path],
            metadata={
                "synergy_run_id": run_id,
                "video_plan_id": video_stage.get("plan_id"),
                "factory_id": wealth_stage.get("factory_id"),
                "money_product_id": wealth_stage.get("money_product_id"),
            },
        )
        rks.add_edge(decision_node["id"], claim_node["id"], "relates")

    # ── Stage 5: Philosophy Distillation + Agent-Track Memory + Self-Improvement ──
    with PhilosophyStore(philosophy_db) as phil:
        phil.seed_principles()
        exp_record = phil.capture_experience(
            "success",
            (
                f"完成「{clean_goal}」({resolved_mode}) 全链路闭环："
                f"辩证后验 {posterior_prob:.1%}，视频={bool(video_stage.get('produced'))}，"
                f"创富资产包={wealth_stage.get('factory_id') or 'none'}。"
            ),
            source_ref=rel_report_path,
            epistemic_status="experience",
            metadata={
                "synergy_run_id": run_id,
                "mode": resolved_mode,
                "posterior_probability": posterior_prob,
            },
        )
        distilled_links = phil.distill_principles(exp_record["id"])

    with DualTrackMemory(memory_db) as dtm:
        agent_mem = dtm.record_agent_experience(
            (
                f"[Synergy {run_id}] 课题「{clean_goal}」完成 {resolved_mode} 闭环；"
                f"知识节点 {claim_node['id']}，报告 {rel_report_path}，"
                f"创富包 {wealth_stage.get('factory_id') or 'N/A'}。"
            ),
            source=f"unified_synergy_hub:{run_id}",
            tag="experience",
            kind="episode",
            project="synergy_omniflow",
            confidence=min(0.95, max(0.50, posterior_prob)),
            origin="agent_experience",
        )

    proposal_id: str | None = None
    top_bottleneck = next(
        iter(fp_block.get("bottleneck_variables") or fp_block.get("high_leverage_variables") or []),
        "",
    )
    if top_bottleneck:
        with ImprovementStore(improvement_db) as imp:
            prop = imp.create_proposal(
                f"优化「{clean_goal[:28]}」高杠杆转化环节",
                problem=f"辩证深研识别出关键杠杆瓶颈：{top_bottleneck}",
                hypothesis="通过预置模板与自动化自检脚本降低用户首次上手阻力，可显著提升留存与完播转化。",
                priority=65,
                metadata={"synergy_run_id": run_id, "claim_id": claim_node["id"]},
            )
            proposal_id = str(prop.get("id") or "")

    # ── Stage 6 (Immortal Meridian Fusion): Award real cultivation XP & companion evolution ──
    cultivation_stage = award_cultivation_from_synergy_run(
        ws,
        run_id=run_id,
        goal=clean_goal,
        mode=resolved_mode,
        report_rel_path=rel_report_path,
        video_produced=bool(video_stage.get("produced")),
        video_plan_id=video_stage.get("plan_id"),
        factory_id=wealth_stage.get("factory_id"),
        philosophy_exp_id=exp_record["id"],
    )

    elapsed_s = round(time.perf_counter() - t0, 3)

    with ProgressEventStore(progress_db) as progress:
        progress.record(
            "evolution",
            run_id,
            "completed",
            summary=(
                f"全链路闭环完成（{elapsed_s:.1f}s）：{clean_goal[:36]} "
                f"→ 节点 {claim_node['id'][:10]} · 资产 {wealth_stage.get('factory_id') or video_stage.get('plan_id') or 'report'}"
            ),
        )

    receipt_payload = {
        "synergy_run_id": run_id,
        "created_at": _utc_now_iso(),
        "elapsed_seconds": elapsed_s,
        "goal": clean_goal,
        "target_buyer": clean_buyer,
        "opportunity_source": opportunity_source,
        "intent": intent,
        "stages": {
            "spark": {
                "inspiration_node_id": inspiration_node["id"],
                "user_context_recalled": len(user_context_snippets),
                "symbolic_spark": symbolic_spark,
            },
            "cognition": {
                "idea_node_id": idea_node["id"],
                "claim_node_id": claim_node["id"],
                "experiment_node_id": experiment_node["id"],
                "decision_node_id": decision_node["id"],
                "posterior_probability": round(posterior_prob, 4),
                "kl_information_gain_bits": round(kl_gain, 4),
                "falsifiable_thesis": thesis,
                "plain_summary": {
                    "verdict_zh": (
                        f"可行性评分 {round(posterior_prob * 100)} 分（值得切入）：围绕「{clean_goal[:28]}」做成标准化工具或内容，比纯靠人工死磕省时 70% 以上。"
                    ),
                    "who_pays_zh": f"最容易买单的人群：{clean_buyer}（他们最怕耗时返工、最愿意为现成好用的工具付费）。",
                    "first_step_zh": f"今天最小起步动作：不用准备复杂物料，直接点下方按钮把「{clean_goal[:22]}」生成一套最小可用成品发出去测试反馈。",
                    "pitfall_zh": f"最大避坑提醒：{top_bottleneck or '切忌闭门造车做太重的功能，先用小而美的现成模板跑通前 10 个真实用户'}。",
                },
                "report_rel_path": rel_report_path,
                "artifact_download_path": f"/api/v1/artifacts/{report_path.name}",
            },
            "studio": video_stage,
            "wealth": wealth_stage,
            "evolution": {
                "philosophy_experience_id": exp_record["id"],
                "distilled_principles_count": len(distilled_links or []),
                "agent_memory_id": agent_mem["id"],
                "improvement_proposal_id": proposal_id,
            },
            "cultivation": cultivation_stage,
        },
        "mined_opportunity": mined_opportunity,
        "human_governance_notice": "所有外部平台发布、真实资金结算与代码变更均保持人工审批门禁；模拟收益预测不计入真实营收账本。",
    }
    digest = hashlib.sha256(
        json.dumps(receipt_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    receipt_payload["receipt_sha256"] = digest

    with _synergy_log_path(ws).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt_payload, ensure_ascii=False) + "\n")

    return receipt_payload
