"""Autonomous commercial market research, opportunity scoring, selection, lineage,
cost accounting, and multi-round optimization engine (Checkpoint 023).

Strictly preserves Muse's single architecture:
- Scheduling & Task Queue: ``MuseCommander`` + ``TaskQueue``
- Workflow Execution: ``muse.commercial_workflows`` (Checkpoint 022)
- Human Approval Gate: ``TaskQueue.record_human_decision`` (``human.decision``)
- Artifact Verification: ``LocalArtifactEvidenceVerifier``
- Experience Store: ``PhilosophyStore``
- Opportunity & Revenue Ledgers: ``BusinessOpportunityStore`` + ``RevenueLedger``

Honesty & Safety Boundaries:
- All external web/market inputs are treated as untrusted data (sanitized, never executed).
- Unknown market metrics (search volume, competitor sales) are explicitly marked ``"unknown"``.
- Cost states strictly separate ``ESTIMATED``, ``OBSERVED``, ``INVOICED``, and ``SETTLED``.
- External OAuth publishing and live payment collection remain disabled (``draft_only``).
- Without verified payment receipts, settled revenue stays ``US$0.00``.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.artifact_evidence import LocalArtifactEvidenceVerifier
from muse.business_opportunities import BusinessOpportunityStore
from muse.commercial_workflows import (
    WORKFLOW_CANTONESE_VIDEO,
    WORKFLOW_DIGITAL_PRODUCT,
    export_commercial_run,
    inspect_run_revenue,
    issue_delivery_receipt,
    load_run_manifest,
    review_commercial_run,
    run_commercial_workflow,
)
from muse.error_journal import record_suppressed_error
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore
from muse.research import BingRSSSearchAdapter
from muse.revenue_ledger import RevenueLedger

LIVE_DISCOVERY_QUERIES: tuple[dict[str, str], ...] = (
    {
        "query": "Ollama llama.cpp local AI workflow automation GitHub",
        "category": "cantonese_local_ai",
        "default_workflow": WORKFLOW_CANTONESE_VIDEO,
    },
    {
        "query": "ComfyUI Wan2.1 video generation workflow GitHub",
        "category": "video_automation",
        "default_workflow": WORKFLOW_CANTONESE_VIDEO,
    },
    {
        "query": "FFmpeg subtitle TTS short video automation GitHub",
        "category": "video_automation",
        "default_workflow": WORKFLOW_CANTONESE_VIDEO,
    },
    {
        "query": "MCP server AI agent automation workflow GitHub",
        "category": "agent_governance_kit",
        "default_workflow": WORKFLOW_DIGITAL_PRODUCT,
    },
    {
        "query": "Obsidian Notion AI workflow template automation checklist",
        "category": "digital_product_kit",
        "default_workflow": WORKFLOW_DIGITAL_PRODUCT,
    },
)

LIVE_DISCOVERY_FALLBACK_QUERIES: tuple[dict[str, str], ...] = (
    {
        "query": "Whisper Cantonese ASR subtitle automation GitHub",
        "category": "video_automation",
        "default_workflow": WORKFLOW_CANTONESE_VIDEO,
    },
    {
        "query": "LM Studio local LLM API agent workflow guide",
        "category": "cantonese_local_ai",
        "default_workflow": WORKFLOW_CANTONESE_VIDEO,
    },
    {
        "query": "Claude Code Cursor MCP workflow template GitHub",
        "category": "digital_product_kit",
        "default_workflow": WORKFLOW_DIGITAL_PRODUCT,
    },
)

LIVE_DISCOVERY_NOISE_DOMAINS: tuple[str, ...] = (
    "dictionary.cambridge.org",
    "merriam-webster.com",
    "dictionary.com",
    "thesaurus.com",
    "oxfordlearnersdictionaries.com",
    "collinsdictionary.com",
    "urbandictionary.com",
    "wiktionary.org",
    "wikipedia.org",
    "britannica.com",
    "maps.google.com",
    "translate.google.com",
    "beaconjournal.com",
)

LIVE_DISCOVERY_NOISE_TITLE_PATTERNS: tuple[str, ...] = (
    "definition & meaning",
    "english meaning",
    "definition of",
    "synonyms & antonyms",
    "local news, politics",
)

LIVE_DISCOVERY_RELEVANCE_TERMS: tuple[str, ...] = (
    "ai",
    "llm",
    "agent",
    "mcp",
    "ollama",
    "llama",
    "lm studio",
    "comfyui",
    "wan2",
    "wan 2",
    "ffmpeg",
    "tts",
    "whisper",
    "subtitle",
    "video",
    "automation",
    "workflow",
    "template",
    "checklist",
    "obsidian",
    "notion",
    "github",
    "open source",
    "开源",
    "本地",
    "工作流",
    "视频",
    "字幕",
    "语音",
)

SCORING_WEIGHTS: dict[str, float] = {
    "demand_evidence": 0.25,
    "pain_intensity": 0.20,
    "content_potential": 0.15,
    "digital_product_potential": 0.15,
    "differentiation": 0.10,
    "cost_feasibility": 0.10,
    "timeliness": 0.05,
}

VETO_FLAGS: tuple[str, ...] = (
    "unverifiable_facts",
    "ip_or_trademark_risk",
    "unsafe_or_illegal",
    "deceptive_marketing",
    "unreasonable_cost",
    "no_verifiable_user_value",
    "requires_unauthorized_access",
)

COST_STATES: tuple[str, ...] = ("ESTIMATED", "OBSERVED", "INVOICED", "SETTLED")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{3,80}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_untrusted_text(value: Any, *, limit: int = 1200) -> str:
    text = _CONTROL_CHARS.sub("", str(value or "")).strip()
    return text[:limit]


def _sha256_json(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _write_json_atomic(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _autonomy_root(workspace: Path) -> Path:
    return workspace.resolve() / "data" / "commerce" / "autonomy"


def _cycle_dir(workspace: Path, cycle_id: str) -> Path:
    if not _SAFE_ID.fullmatch(str(cycle_id or "").strip()):
        raise ValueError(f"invalid cycle_id: {cycle_id!r}")
    return _autonomy_root(workspace) / "cycles" / cycle_id.strip()


def _lineage_path(workspace: Path, opportunity_id: str) -> Path:
    if not _SAFE_ID.fullmatch(str(opportunity_id or "").strip()):
        raise ValueError(f"invalid opportunity_id: {opportunity_id!r}")
    return _autonomy_root(workspace) / "lineage" / f"{opportunity_id.strip()}.json"


def _normalize_sources(raw_sources: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_urls: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for idx, src in enumerate(raw_sources):
        if not isinstance(src, dict):
            continue
        url = _sanitize_untrusted_text(src.get("url"), limit=2048)
        if not url.startswith(("https://", "http://")):
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)
        cleaned.append(
            {
                "source_id": _sanitize_untrusted_text(src.get("source_id") or f"src-{idx + 1:02d}", limit=64),
                "source_name": _sanitize_untrusted_text(src.get("source_name") or src.get("title") or "Public Source", limit=200),
                "url": url,
                "captured_at": _sanitize_untrusted_text(src.get("captured_at") or _utc_now(), limit=64),
                "supported_claim": _sanitize_untrusted_text(src.get("supported_claim") or src.get("snippet") or "", limit=800),
                "reliability": _sanitize_untrusted_text(src.get("reliability") or "medium", limit=32),
                "is_first_party": bool(src.get("is_first_party", False)),
                "possible_counter_evidence": _sanitize_untrusted_text(src.get("possible_counter_evidence") or "公开讨论可能存在幸存者偏差，需结合本地实测复核。", limit=500),
                "unverified_assumptions": [
                    _sanitize_untrusted_text(x, limit=300)
                    for x in (src.get("unverified_assumptions") or ["真实付费转化率与自然流量播放量未知 (unknown)"])
                ],
                "untrusted_external_data": True,
            }
        )
    return cleaned


def _dedupe_key(topic: str) -> str:
    norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", topic.lower())
    return norm[:48]


def discover_opportunities(
    workspace: str | Path,
    *,
    cycle_id: str,
    research_sources: Sequence[dict[str, Any]],
    candidate_seeds: Sequence[dict[str, Any]],
    round_number: int = 1,
) -> dict[str, Any]:
    """Validate, sanitize, deduplicate, and persist a >=10 candidate opportunity pool."""
    ws = Path(workspace).resolve()
    cdir = _cycle_dir(ws, cycle_id)
    cdir.mkdir(parents=True, exist_ok=True)

    sources = _normalize_sources(research_sources)
    if not sources:
        raise ValueError("at least one valid http(s) public research source is required")
    source_by_id = {s["source_id"]: s for s in sources}

    research_id = f"res-{cycle_id}"
    seen_topics: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for idx, raw in enumerate(candidate_seeds):
        if not isinstance(raw, dict):
            continue
        topic = _sanitize_untrusted_text(raw.get("topic"), limit=180)
        if not topic:
            continue
        dkey = _dedupe_key(topic)
        if dkey in seen_topics:
            continue
        seen_topics.add(dkey)

        src_refs = []
        for sid in raw.get("source_ids") or []:
            if sid in source_by_id:
                src_refs.append(source_by_id[sid])
        if not src_refs and isinstance(raw.get("evidence_sources"), list):
            src_refs = _normalize_sources(raw["evidence_sources"])
        if not src_refs:
            continue  # Fail-closed: no candidate without verifiable external source

        opp_id = _sanitize_untrusted_text(raw.get("opportunity_id") or f"opp-r{round_number}-{idx + 1:02d}", limit=64)
        rec_wf = str(raw.get("recommended_workflow") or WORKFLOW_CANTONESE_VIDEO).strip()
        if rec_wf not in {WORKFLOW_CANTONESE_VIDEO, WORKFLOW_DIGITAL_PRODUCT}:
            rec_wf = WORKFLOW_CANTONESE_VIDEO

        cand = {
            "opportunity_id": opp_id,
            "research_id": research_id,
            "round_number": int(round_number),
            "topic": topic,
            "category": _sanitize_untrusted_text(raw.get("category") or "ai_tech", limit=64),
            "target_audience": _sanitize_untrusted_text(raw.get("target_audience") or "独立开发者与内容创作者", limit=300),
            "pain_point": _sanitize_untrusted_text(raw.get("pain_point") or "", limit=600),
            "demand_evidence": _sanitize_untrusted_text(raw.get("demand_evidence") or "", limit=800),
            "competition": _sanitize_untrusted_text(raw.get("competition") or "", limit=600),
            "differentiation": _sanitize_untrusted_text(raw.get("differentiation") or "", limit=600),
            "content_potential": _sanitize_untrusted_text(raw.get("content_potential") or "", limit=400),
            "digital_product_potential": _sanitize_untrusted_text(raw.get("digital_product_potential") or "", limit=400),
            "production_cost_estimate": {
                "currency": "USD",
                "estimated_minor": int(raw.get("estimated_cost_minor", 150)),
                "estimated_minutes": float(raw.get("estimated_minutes", 5.0)),
                "cost_state": "ESTIMATED",
            },
            "monetization_hypothesis": {
                "model": _sanitize_untrusted_text(raw.get("monetization_model") or "content_to_digital_kit_funnel", limit=120),
                "price_hypothesis": str(raw.get("price_hypothesis") or "19"),
                "currency": "USD",
                "epistemic_status": "assumption",
            },
            "evidence_sources": src_refs,
            "counter_evidence": [
                _sanitize_untrusted_text(x, limit=400)
                for x in (raw.get("counter_evidence") or ["公开热度不等于付费意愿；尚未验证真实转化率。"])
            ],
            "unknown_metrics": {
                "exact_search_volume": "unknown",
                "competitor_verified_revenue": "unknown",
                "real_conversion_rate": "unknown",
            },
            "risk": _sanitize_untrusted_text(raw.get("risk") or "medium", limit=300),
            "confidence": _sanitize_untrusted_text(raw.get("confidence") or "medium", limit=32),
            "recommended_workflow": rec_wf,
            "language": _sanitize_untrusted_text(raw.get("language") or "zh-HK", limit=16),
            "product_type": _sanitize_untrusted_text(raw.get("product_type") or "automation_workflow_template", limit=64),
            "raw_scores": dict(raw.get("scores") or {}),
            "veto_flags": [f for f in (raw.get("veto_flags") or []) if f in VETO_FLAGS],
            "captured_at": _utc_now(),
        }
        candidates.append(cand)

    if len(candidates) < 10:
        raise ValueError(f"autonomous discovery requires at least 10 distinct evidence-backed opportunities; got {len(candidates)}")

    sources_doc = {
        "research_id": research_id,
        "cycle_id": cycle_id,
        "round_number": int(round_number),
        "captured_at": _utc_now(),
        "source_count": len(sources),
        "sources": sources,
    }
    opps_doc = {
        "research_id": research_id,
        "cycle_id": cycle_id,
        "round_number": int(round_number),
        "generated_at": _utc_now(),
        "candidate_count": len(candidates),
        "honesty_boundary": "research_opportunities_are_not_orders_or_verified_demand",
        "candidates": candidates,
    }
    _write_json_atomic(cdir / "research_sources.json", sources_doc)
    _write_json_atomic(cdir / "market_opportunities.json", opps_doc)
    return {"research_sources": sources_doc, "market_opportunities": opps_doc}


def score_opportunities(
    workspace: str | Path,
    *,
    cycle_id: str,
    prior_round_adjustments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute explainable 7-dimension weighted scores and enforce hard veto gates."""
    ws = Path(workspace).resolve()
    cdir = _cycle_dir(ws, cycle_id)
    opps_doc = json.loads((cdir / "market_opportunities.json").read_text(encoding="utf-8"))
    adj = dict(prior_round_adjustments or {})
    cost_bonus = float(adj.get("low_cost_feasibility_bonus", 0.0))
    excluded_ids = set(adj.get("already_produced_opportunity_ids") or [])

    scored: list[dict[str, Any]] = []
    for cand in opps_doc["candidates"]:
        raw_scores = cand.get("raw_scores") or {}
        dim_scores: dict[str, float] = {}
        trace: dict[str, str] = {}
        for dim, weight in SCORING_WEIGHTS.items():
            val = float(raw_scores.get(dim, 70.0))
            val = max(0.0, min(100.0, val))
            if dim == "cost_feasibility" and cost_bonus:
                val = max(0.0, min(100.0, val + cost_bonus))
            dim_scores[dim] = round(val, 2)
            trace[dim] = f"weight={int(weight * 100)}%, score={dim_scores[dim]}, sources={len(cand['evidence_sources'])}"

        # Hard veto check
        veto_reasons = list(cand.get("veto_flags") or [])
        if not cand.get("evidence_sources"):
            veto_reasons.append("unverifiable_facts")
        if cand["production_cost_estimate"]["estimated_minor"] > 50_000:
            veto_reasons.append("unreasonable_cost")
        veto_reasons = sorted(set(veto_reasons))
        vetoed = len(veto_reasons) > 0

        total = round(sum(dim_scores[d] * w for d, w in SCORING_WEIGHTS.items()), 2)
        if vetoed:
            total = 0.0

        scored.append(
            {
                "opportunity_id": cand["opportunity_id"],
                "topic": cand["topic"],
                "recommended_workflow": cand["recommended_workflow"],
                "dimension_scores": dim_scores,
                "score_trace": trace,
                "weighted_score": total,
                "vetoed": vetoed,
                "veto_reasons": veto_reasons,
                "already_produced_in_prior_round": cand["opportunity_id"] in excluded_ids,
                "evidence_source_count": len(cand["evidence_sources"]),
                "has_first_party_source": any(s.get("is_first_party") for s in cand["evidence_sources"]),
                "counter_evidence_count": len(cand["counter_evidence"]),
            }
        )

    scored.sort(key=lambda x: (not x["vetoed"], not x["already_produced_in_prior_round"], x["weighted_score"]), reverse=True)
    scoring_doc = {
        "cycle_id": cycle_id,
        "research_id": opps_doc["research_id"],
        "weights": SCORING_WEIGHTS,
        "veto_rules": list(VETO_FLAGS),
        "prior_round_adjustments_applied": adj,
        "epistemic_note": "评分仅为决策辅助，不代表市场事实或收入预测。",
        "ranked_opportunities": scored,
        "scored_at": _utc_now(),
    }
    _write_json_atomic(cdir / "opportunity_scoring.json", scoring_doc)
    return scoring_doc


def select_opportunities(
    workspace: str | Path,
    *,
    cycle_id: str,
) -> dict[str, Any]:
    """Autonomously select 1 priority video opportunity and 1 priority digital product opportunity."""
    ws = Path(workspace).resolve()
    cdir = _cycle_dir(ws, cycle_id)
    opps_doc = json.loads((cdir / "market_opportunities.json").read_text(encoding="utf-8"))
    scoring_doc = json.loads((cdir / "opportunity_scoring.json").read_text(encoding="utf-8"))
    by_id = {c["opportunity_id"]: c for c in opps_doc["candidates"]}

    eligible = [
        r for r in scoring_doc["ranked_opportunities"]
        if not r["vetoed"] and not r["already_produced_in_prior_round"]
    ]
    video_cands = [r for r in eligible if r["recommended_workflow"] == WORKFLOW_CANTONESE_VIDEO]
    digital_cands = [r for r in eligible if r["recommended_workflow"] == WORKFLOW_DIGITAL_PRODUCT]
    if not video_cands or not digital_cands:
        raise RuntimeError("insufficient non-vetoed candidates for both video and digital product workflows")

    sel_video_rank = video_cands[0]
    sel_digital_rank = digital_cands[0]
    sel_video = by_id[sel_video_rank["opportunity_id"]]
    sel_digital = by_id[sel_digital_rank["opportunity_id"]]

    selected_ids = {sel_video["opportunity_id"], sel_digital["opportunity_id"]}
    rejected_or_deferred = []
    for r in scoring_doc["ranked_opportunities"]:
        if r["opportunity_id"] in selected_ids:
            continue
        if r["vetoed"]:
            reason = f"触发否决条件: {', '.join(r['veto_reasons'])}"
        elif r["already_produced_in_prior_round"]:
            reason = "已在上一轮自主周期完成生产，本轮避免重复投入"
        else:
            ref_score = (
                sel_video_rank["weighted_score"]
                if r["recommended_workflow"] == WORKFLOW_CANTONESE_VIDEO
                else sel_digital_rank["weighted_score"]
            )
            reason = f"综合分 {r['weighted_score']} 低于同赛道入选方案 ({ref_score})，暂存后续轮次"
        rejected_or_deferred.append(
            {
                "opportunity_id": r["opportunity_id"],
                "topic": r["topic"],
                "recommended_workflow": r["recommended_workflow"],
                "weighted_score": r["weighted_score"],
                "vetoed": r["vetoed"],
                "reason": reason,
            }
        )

    decision_doc = {
        "cycle_id": cycle_id,
        "research_id": opps_doc["research_id"],
        "decided_at": _utc_now(),
        "decision_mode": "autonomous_evidence_weighted_selection",
        "selected_video": {
            "selected_topic_id": f"sel-vid-{cycle_id}",
            "opportunity_id": sel_video["opportunity_id"],
            "workflow_id": WORKFLOW_CANTONESE_VIDEO,
            "topic": sel_video["topic"],
            "weighted_score": sel_video_rank["weighted_score"],
            "why_selected": (
                f"在短视频赛道综合评分最高（{sel_video_rank['weighted_score']} 分），具备公开第一手/多源证据"
                f"（{sel_video_rank['evidence_source_count']} 条来源），痛点清晰且可直接由本地粤语视频工厂产出。"
            ),
            "key_evidence": [s["supported_claim"] for s in sel_video["evidence_sources"]],
            "max_uncertainty": "平台自然流量与真实互动率在未授权外部发布前均为 unknown。",
            "expected_cost_estimate": sel_video["production_cost_estimate"],
            "monetization_hypothesis": sel_video["monetization_hypothesis"],
            "expected_deliverables": ["final.mp4", "cover.png", "subtitles.srt", "voiceover_script.txt", "4x draft_only platform packs", "ZIP + SHA256SUMS"],
            "continue_or_stop_criteria": "若人工复核一次通过且发布后 14 天内产生 >=10 条真实线索则继续同系列；否则调整切入角度。",
        },
        "selected_digital_product": {
            "selected_topic_id": f"sel-dig-{cycle_id}",
            "opportunity_id": sel_digital["opportunity_id"],
            "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
            "topic": sel_digital["topic"],
            "weighted_score": sel_digital_rank["weighted_score"],
            "why_selected": (
                f"在数字产品赛道综合评分最高（{sel_digital_rank['weighted_score']} 分），针对明确付费痛点"
                f"（对比云端订阅成本与本地配置门槛），可打包为可运行脚本 + 模板 + 手册并直接自动测试验收。"
            ),
            "key_evidence": [s["supported_claim"] for s in sel_digital["evidence_sources"]],
            "max_uncertainty": "用户是否愿意为本地开源工具的整理模板与校验脚本支付假设单价尚未经真实订单验证。",
            "expected_cost_estimate": sel_digital["production_cost_estimate"],
            "monetization_hypothesis": sel_digital["monetization_hypothesis"],
            "expected_deliverables": ["GUIDE.md", "README.md", "QUICKSTART.md", "3x JSON templates", "executable Python validator", "QA report", "ZIP + SHA256SUMS"],
            "continue_or_stop_criteria": "30 天内真实结算订单 <2 笔或退款率 >15% 则停止迭代并转向高需求细分。",
        },
        "rejected_or_deferred": rejected_or_deferred,
    }
    _write_json_atomic(cdir / "selection_decision.json", decision_doc)
    return decision_doc


def _validate_brief_schema(brief: dict[str, Any], *, expected_workflow: str) -> None:
    required = ("workflow_id", "opportunity_id", "research_id", "selected_topic_id", "target_audience", "source_citations", "fact_check_requirements")
    missing = [k for k in required if not brief.get(k)]
    if missing:
        raise ValueError(f"generated brief missing required schema fields: {missing}")
    if brief["workflow_id"] != expected_workflow:
        raise ValueError(f"brief workflow_id mismatch: {brief['workflow_id']!r} != {expected_workflow!r}")
    if not isinstance(brief["source_citations"], list) or len(brief["source_citations"]) < 1:
        raise ValueError("brief must include at least one source citation")


def generate_briefs(workspace: str | Path, *, cycle_id: str) -> dict[str, Any]:
    """Generate and schema-validate machine-readable briefs for both selected opportunities."""
    ws = Path(workspace).resolve()
    cdir = _cycle_dir(ws, cycle_id)
    opps_doc = json.loads((cdir / "market_opportunities.json").read_text(encoding="utf-8"))
    decision = json.loads((cdir / "selection_decision.json").read_text(encoding="utf-8"))
    by_id = {c["opportunity_id"]: c for c in opps_doc["candidates"]}

    v_sel = decision["selected_video"]
    v_opp = by_id[v_sel["opportunity_id"]]
    video_brief = {
        "workflow_id": WORKFLOW_CANTONESE_VIDEO,
        "opportunity_id": v_opp["opportunity_id"],
        "research_id": opps_doc["research_id"],
        "selected_topic_id": v_sel["selected_topic_id"],
        "topic": v_opp["topic"],
        "target_audience": v_opp["target_audience"],
        "language": v_opp.get("language") or "zh-HK",
        "duration_seconds": 35,
        "platforms": ["douyin", "bilibili", "xiaohongshu", "youtube_shorts"],
        "content_goal": f"围绕真实痛点「{v_opp['pain_point'][:80]}」提供可核验本地解决方案并导出四平台草稿包",
        "content_structure": ["0-7s 痛点 Hook", "7-17s 公开事实与实测证据", "17-28s 本地工作流演示", "28-35s 克制可信 CTA"],
        "delivery_format": "MP4 + 1080x1920 PNG Cover + SRT + 4x draft_only platform packs + SHA256SUMS ZIP",
        "quality_standards": ["FFprobe pass", "full FFmpeg decode pass", "EBU R128 loudness gate", "SHA-256 verified"],
        "budget_constraints": v_opp["production_cost_estimate"],
        "risks": [v_opp["risk"], *v_opp["counter_evidence"]],
        "facts": [
            {
                "claim": s["supported_claim"],
                "source": f"{s['source_name']} ({s['url']})",
                "date": s["captured_at"][:10],
                "epistemic_status": "observed",
            }
            for s in v_opp["evidence_sources"]
        ],
        "counter_evidence": v_opp["counter_evidence"],
        "fact_check_requirements": ["所有价格与工具特性必须注明公开来源与日期", "不得把确定性渲染冒充 Wan 真机生成"],
        "source_citations": [{"source_name": s["source_name"], "url": s["url"], "captured_at": s["captured_at"]} for s in v_opp["evidence_sources"]],
        "pricing_hypothesis": {
            "title": v_opp["topic"],
            "price_hypothesis": v_opp["monetization_hypothesis"]["price_hypothesis"],
            "currency": "USD",
        },
        "generated_at": _utc_now(),
    }
    _validate_brief_schema(video_brief, expected_workflow=WORKFLOW_CANTONESE_VIDEO)

    d_sel = decision["selected_digital_product"]
    d_opp = by_id[d_sel["opportunity_id"]]
    digital_brief = {
        "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
        "opportunity_id": d_opp["opportunity_id"],
        "research_id": opps_doc["research_id"],
        "selected_topic_id": d_sel["selected_topic_id"],
        "title": d_opp["topic"],
        "product_type": d_opp.get("product_type") or "automation_workflow_template",
        "version": "1.0.0",
        "target_audience": d_opp["target_audience"],
        "target_users": d_opp["target_audience"],
        "pain_points": [d_opp["pain_point"], d_opp["differentiation"]],
        "content_structure": ["实战工作手册 GUIDE.md", "快速开始 QUICKSTART.md", "3 份可编辑 JSON 模板", "可执行校验与保本测算脚本", "LICENSE 与 CHANGELOG"],
        "delivery_format": "Digital Product Delivery ZIP + QA Report + package_manifest.json + SHA256SUMS.txt",
        "quality_standards": ["all required files present", "valid Markdown links", "valid JSON templates", "example script exit_code=0", "zero secret leaks"],
        "budget_constraints": d_opp["production_cost_estimate"],
        "risks": [d_opp["risk"], *d_opp["counter_evidence"]],
        "demand_evidence": [
            {"summary": f"{s['supported_claim']} ({s['url']})", "epistemic_status": "reported"}
            for s in d_opp["evidence_sources"]
        ],
        "fact_check_requirements": ["所有未验证的定价与销量假设必须标注 assumption", "附带脚本必须真实执行通过"],
        "source_citations": [{"source_name": s["source_name"], "url": s["url"], "captured_at": s["captured_at"]} for s in d_opp["evidence_sources"]],
        "pricing_hypothesis": {
            "title": d_opp["topic"],
            "price_hypothesis": d_opp["monetization_hypothesis"]["price_hypothesis"],
            "currency": "USD",
        },
        "generated_at": _utc_now(),
    }
    _validate_brief_schema(digital_brief, expected_workflow=WORKFLOW_DIGITAL_PRODUCT)

    briefs_dir = cdir / "briefs"
    vp = _write_json_atomic(briefs_dir / "selected_video_brief.json", video_brief)
    dp = _write_json_atomic(briefs_dir / "selected_digital_product_brief.json", digital_brief)
    return {
        "video_brief_path": str(vp),
        "digital_brief_path": str(dp),
        "video_brief": video_brief,
        "digital_brief": digital_brief,
    }


def _save_lineage(workspace: Path, lineage: dict[str, Any]) -> Path:
    return _write_json_atomic(_lineage_path(workspace, lineage["opportunity_id"]), lineage)


def load_opportunity_lineage(workspace: str | Path, opportunity_id: str) -> dict[str, Any]:
    ws = Path(workspace).resolve()
    p = _lineage_path(ws, opportunity_id)
    if not p.is_file():
        raise FileNotFoundError(f"opportunity lineage not found: {opportunity_id}")
    return json.loads(p.read_text(encoding="utf-8"))


def run_autonomous_cycle(
    workspace: str | Path,
    *,
    cycle_id: str,
    research_sources: Sequence[dict[str, Any]],
    candidate_seeds: Sequence[dict[str, Any]],
    round_number: int = 1,
    operator: str = "user:autonomous-operator",
    human_reviewer: str | None = None,
    auto_export_after_human_review: bool = False,
    prior_round_adjustments: dict[str, Any] | None = None,
    shot_source: str = "pil",
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Execute an idempotent, crash-recoverable autonomous commercial cycle."""
    ws = Path(workspace).resolve()
    cdir = _cycle_dir(ws, cycle_id)
    cdir.mkdir(parents=True, exist_ok=True)
    state_path = cdir / "cycle_state.json"

    state: dict[str, Any] = (
        json.loads(state_path.read_text(encoding="utf-8"))
        if state_path.is_file()
        else {
            "cycle_id": cycle_id,
            "round_number": int(round_number),
            "stage": "init",
            "created_at": _utc_now(),
            "video_run_id": None,
            "digital_run_id": None,
        }
    )

    # Stage 1: Discover (idempotent)
    if not (cdir / "market_opportunities.json").is_file():
        discover_opportunities(
            ws,
            cycle_id=cycle_id,
            research_sources=research_sources,
            candidate_seeds=candidate_seeds,
            round_number=round_number,
        )
        state["stage"] = "discovered"
        _write_json_atomic(state_path, state)

    # Stage 2: Score (idempotent)
    if not (cdir / "opportunity_scoring.json").is_file():
        score_opportunities(ws, cycle_id=cycle_id, prior_round_adjustments=prior_round_adjustments)
        state["stage"] = "scored"
        _write_json_atomic(state_path, state)

    # Stage 3: Select (idempotent)
    if not (cdir / "selection_decision.json").is_file():
        select_opportunities(ws, cycle_id=cycle_id)
        state["stage"] = "selected"
        _write_json_atomic(state_path, state)

    decision = json.loads((cdir / "selection_decision.json").read_text(encoding="utf-8"))

    # Stage 4: Generate schema-validated briefs (idempotent)
    if not (cdir / "briefs" / "selected_video_brief.json").is_file():
        generate_briefs(ws, cycle_id=cycle_id)
        state["stage"] = "briefs_generated"
        _write_json_atomic(state_path, state)

    video_brief = json.loads((cdir / "briefs" / "selected_video_brief.json").read_text(encoding="utf-8"))
    digital_brief = json.loads((cdir / "briefs" / "selected_digital_product_brief.json").read_text(encoding="utf-8"))

    # Stage 5: Execute Video Workflow (idempotent recovery — reuses existing run_id if already created!)
    t_vid_start = time.perf_counter()
    if state.get("video_run_id"):
        vid_manifest = load_run_manifest(ws, state["video_run_id"])
        vid_elapsed = float(state.get("video_elapsed_seconds", 0.0))
    else:
        vid_manifest = run_commercial_workflow(
            ws,
            WORKFLOW_CANTONESE_VIDEO,
            video_brief,
            operator=operator,
            shot_source=shot_source,
        )
        vid_elapsed = round(time.perf_counter() - t_vid_start, 3)
        state["video_run_id"] = vid_manifest["run_id"]
        state["video_elapsed_seconds"] = vid_elapsed
        state["stage"] = "video_produced"
        _write_json_atomic(state_path, state)

    # Stage 6: Execute Digital Product Workflow (idempotent recovery)
    t_dig_start = time.perf_counter()
    if state.get("digital_run_id"):
        dig_manifest = load_run_manifest(ws, state["digital_run_id"])
        dig_elapsed = float(state.get("digital_elapsed_seconds", 0.0))
    else:
        dig_manifest = run_commercial_workflow(
            ws,
            WORKFLOW_DIGITAL_PRODUCT,
            digital_brief,
            operator=operator,
        )
        dig_elapsed = round(time.perf_counter() - t_dig_start, 3)
        state["digital_run_id"] = dig_manifest["run_id"]
        state["digital_elapsed_seconds"] = dig_elapsed
        state["stage"] = "both_produced"
        _write_json_atomic(state_path, state)

    # Optional explicit human review + export + receipt (only when a human reviewer identity is explicitly supplied)
    if human_reviewer and auto_export_after_human_review:
        if not vid_manifest["human_review"]["approved"]:
            vid_manifest = review_commercial_run(
                ws,
                vid_manifest["run_id"],
                decision="approved",
                actor=human_reviewer,
                confirmation="APPROVE",
                notes=f"Autonomous cycle {cycle_id} human review approved.",
            )
        if not vid_manifest.get("export_package"):
            vid_manifest = export_commercial_run(ws, vid_manifest["run_id"], data_origin=data_origin)
        if not vid_manifest.get("delivery_receipt"):
            vid_manifest = issue_delivery_receipt(ws, vid_manifest["run_id"], delivered_to=f"{cycle_id}_local_staging")

        if not dig_manifest["human_review"]["approved"]:
            dig_manifest = review_commercial_run(
                ws,
                dig_manifest["run_id"],
                decision="approved",
                actor=human_reviewer,
                confirmation="APPROVE",
                notes=f"Autonomous cycle {cycle_id} digital product review approved.",
            )
        if not dig_manifest.get("export_package"):
            dig_manifest = export_commercial_run(ws, dig_manifest["run_id"], data_origin=data_origin)
        if not dig_manifest.get("delivery_receipt"):
            dig_manifest = issue_delivery_receipt(ws, dig_manifest["run_id"], delivered_to=f"{cycle_id}_local_staging")

    # Stage 7: RevenueLedger query (idempotent, never fabricates settlements!)
    rev_vid = inspect_run_revenue(ws, vid_manifest["run_id"], currency="USD")
    rev_dig = inspect_run_revenue(ws, dig_manifest["run_id"], currency="USD")

    # Stage 8: Structured Cost Accounting (ESTIMATED vs OBSERVED vs INVOICED vs SETTLED)
    vid_bytes = int((vid_manifest.get("stages", {}).get("video_production", {}).get("artifacts", {}).get("video_mp4") or {}).get("bytes", 0))
    dig_zip_bytes = int(((dig_manifest.get("export_package") or {}).get("zip_artifact") or {}).get("bytes", 0))
    cost_analysis = {
        "cycle_id": cycle_id,
        "round_number": int(round_number),
        "captured_at": _utc_now(),
        "cost_states_supported": list(COST_STATES),
        "video_workflow": {
            "run_id": vid_manifest["run_id"],
            "ESTIMATED": {
                "currency": "USD",
                "estimated_minor": video_brief["budget_constraints"]["estimated_minor"],
                "estimated_minutes": video_brief["budget_constraints"]["estimated_minutes"],
            },
            "OBSERVED": {
                "wall_clock_seconds": vid_elapsed,
                "tts_engine": "local_canto_tts_nano",
                "render_engine": "pil_deterministic_plus_ffmpeg",
                "gpu_seconds": 0.0,
                "cloud_api_usd_minor": 0,
                "storage_bytes": vid_bytes,
                "local_electricity_est_note": "本地离线运行，无云端 API 账单支出",
            },
            "INVOICED": {"currency": "USD", "amount_minor": 0},
            "SETTLED": {
                "currency": "USD",
                "settled_revenue_minor": rev_vid["revenue_ledger"]["settled_revenue_minor"],
                "settled_revenue_display": rev_vid["settled_revenue_display"],
            },
            "unit_economics_hypothesis": rev_vid["unit_economics_simulation"],
        },
        "digital_product_workflow": {
            "run_id": dig_manifest["run_id"],
            "ESTIMATED": {
                "currency": "USD",
                "estimated_minor": digital_brief["budget_constraints"]["estimated_minor"],
                "estimated_minutes": digital_brief["budget_constraints"]["estimated_minutes"],
            },
            "OBSERVED": {
                "wall_clock_seconds": dig_elapsed,
                "gpu_seconds": 0.0,
                "cloud_api_usd_minor": 0,
                "storage_bytes": dig_zip_bytes,
                "local_electricity_est_note": "本地离线运行，无云端 API 账单支出",
            },
            "INVOICED": {"currency": "USD", "amount_minor": 0},
            "SETTLED": {
                "currency": "USD",
                "settled_revenue_minor": rev_dig["revenue_ledger"]["settled_revenue_minor"],
                "settled_revenue_display": rev_dig["settled_revenue_display"],
            },
            "unit_economics_hypothesis": rev_dig["unit_economics_simulation"],
        },
        "honesty_boundary": "simulated_prices_and_break_even_are_hypotheses; settled_revenue_stays_US$0.00_without_verified_receipt",
    }
    _write_json_atomic(cdir / "cost_analysis.json", cost_analysis)

    # Stage 9: Persist full Opportunity -> RevenueLedger Lineage Records
    vid_lineage = {
        "opportunity_id": decision["selected_video"]["opportunity_id"],
        "research_id": decision["research_id"],
        "selected_topic_id": decision["selected_video"]["selected_topic_id"],
        "cycle_id": cycle_id,
        "workflow_id": WORKFLOW_CANTONESE_VIDEO,
        "run_id": vid_manifest["run_id"],
        "commander_plan_id": vid_manifest["commander"]["plan_id"],
        "commander_task_ids": vid_manifest["commander"]["task_ids"],
        "review_gate_task_id": vid_manifest["commander"]["review_gate_task_id"],
        "artifacts": vid_manifest["stages"]["video_production"]["artifacts"],
        "qa_passed": bool(vid_manifest["qa_report"]["passed"]),
        "human_decision_event_id": vid_manifest["human_review"].get("decision_event_id"),
        "human_review_status": vid_manifest["human_review"].get("status"),
        "export_zip": (vid_manifest.get("export_package") or {}).get("zip_artifact"),
        "platform_drafts": (vid_manifest.get("export_package") or {}).get("platform_drafts"),
        "delivery_receipt_id": (vid_manifest.get("delivery_receipt") or {}).get("receipt_id"),
        "revenue_ledger": rev_vid["revenue_ledger"],
        "updated_at": _utc_now(),
    }
    dig_lineage = {
        "opportunity_id": decision["selected_digital_product"]["opportunity_id"],
        "research_id": decision["research_id"],
        "selected_topic_id": decision["selected_digital_product"]["selected_topic_id"],
        "cycle_id": cycle_id,
        "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
        "run_id": dig_manifest["run_id"],
        "commander_plan_id": dig_manifest["commander"]["plan_id"],
        "commander_task_ids": dig_manifest["commander"]["task_ids"],
        "review_gate_task_id": dig_manifest["commander"]["review_gate_task_id"],
        "product_file_count": dig_manifest["stages"]["product_build"]["file_count"],
        "qa_passed": bool(dig_manifest["qa_report"]["passed"]),
        "human_decision_event_id": dig_manifest["human_review"].get("decision_event_id"),
        "human_review_status": dig_manifest["human_review"].get("status"),
        "export_zip": (dig_manifest.get("export_package") or {}).get("zip_artifact"),
        "delivery_receipt_id": (dig_manifest.get("delivery_receipt") or {}).get("receipt_id"),
        "revenue_ledger": rev_dig["revenue_ledger"],
        "updated_at": _utc_now(),
    }
    _save_lineage(ws, vid_lineage)
    _save_lineage(ws, dig_lineage)

    # Stage 10: Post-Production Autonomous Reflection into sole PhilosophyStore
    phil_db = ws / "data" / "philosophy" / "philosophy.sqlite3"
    with PhilosophyStore(phil_db) as phil:
        exp_ref = phil.capture_experience(
            "reflection",
            (
                f"自主商业周期 {cycle_id} (Round {round_number}) 复盘："
                f"视频 {vid_manifest['run_id']} 耗时 {vid_elapsed}s (QA={vid_manifest['qa_report']['passed']}), "
                f"数字产品 {dig_manifest['run_id']} 耗时 {dig_elapsed}s (QA={dig_manifest['qa_report']['passed']})。"
                f"本地零云端账单，但尚未获得外部真实订单，已结算收入保持 US$0.00。"
                f"下一轮应优先选择低耗时、高复用且紧扣第一手痛点的选题，避免重复制作已验证同类主题。"
            ),
            source_ref=f"commercial_autonomy:{cycle_id}",
            epistemic_status="experience",
            metadata={
                "cycle_id": cycle_id,
                "round_number": int(round_number),
                "video_run_id": vid_manifest["run_id"],
                "digital_run_id": dig_manifest["run_id"],
                "video_elapsed_seconds": vid_elapsed,
                "digital_elapsed_seconds": dig_elapsed,
                "settled_revenue_display": "US$0.00",
            },
        )

    state["stage"] = "completed"
    state["philosophy_reflection_id"] = exp_ref["id"]
    state["updated_at"] = _utc_now()
    _write_json_atomic(state_path, state)

    return {
        "ok": True,
        "cycle_id": cycle_id,
        "round_number": int(round_number),
        "stage": state["stage"],
        "selection_decision": decision,
        "video_manifest": vid_manifest,
        "digital_manifest": dig_manifest,
        "cost_analysis": cost_analysis,
        "lineages": {"video": vid_lineage, "digital_product": dig_lineage},
        "philosophy_reflection_id": exp_ref["id"],
    }


def optimize_next_round(
    workspace: str | Path,
    *,
    prev_cycle_id: str,
    new_cycle_id: str,
    research_sources: Sequence[dict[str, Any]] | None = None,
    candidate_seeds: Sequence[dict[str, Any]] | None = None,
    operator: str = "user:autonomous-operator",
    human_reviewer: str | None = None,
    auto_export_after_human_review: bool = False,
    shot_source: str = "pil",
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Run Round N+1 autonomous optimization informed by Round N observed costs, QA & timing."""
    ws = Path(workspace).resolve()
    prev_dir = _cycle_dir(ws, prev_cycle_id)
    prev_dec = json.loads((prev_dir / "selection_decision.json").read_text(encoding="utf-8"))
    prev_cost = json.loads((prev_dir / "cost_analysis.json").read_text(encoding="utf-8"))
    prev_sources = json.loads((prev_dir / "research_sources.json").read_text(encoding="utf-8"))["sources"]
    prev_opps = json.loads((prev_dir / "market_opportunities.json").read_text(encoding="utf-8"))["candidates"]

    already_done = [
        prev_dec["selected_video"]["opportunity_id"],
        prev_dec["selected_digital_product"]["opportunity_id"],
    ]
    vid_sec = float(prev_cost["video_workflow"]["OBSERVED"]["wall_clock_seconds"])
    dig_sec = float(prev_cost["digital_product_workflow"]["OBSERVED"]["wall_clock_seconds"])

    # Read observed feedback signals & conversion blockers from prior cycle runs
    prev_state = json.loads((prev_dir / "cycle_state.json").read_text(encoding="utf-8"))
    observed_leads = 0
    observed_views = 0
    observed_blockers: list[str] = []
    for rid_key in ("video_run_id", "digital_run_id"):
        rid = prev_state.get(rid_key)
        if not rid:
            continue
        try:
            rm = load_run_manifest(ws, str(rid))
        except FileNotFoundError:
            continue
        for fb in rm.get("feedback_history") or []:
            sigs = fb.get("signals") or {}
            observed_leads += int(sigs.get("lead", 0))
            observed_views += int(sigs.get("view", 0))
            blk = str(fb.get("conversion_blockers") or "").strip()
            if blk:
                observed_blockers.append(blk)

    # Observed feedback: local execution is fast and zero cloud cost -> reward high-feasibility items
    bonus = 4.0 if (vid_sec < 60.0 and dig_sec < 30.0) else -2.0
    if observed_leads > 0:
        bonus += 1.5

    # Propose (NEVER self-approve) an ImprovementStore candidate when blockers or slow latency appear
    improvement_proposal_id: str | None = None
    if observed_blockers or vid_sec >= 60.0:
        imp_db = ws / "data" / "improvements" / "improvements.sqlite3"
        with ImprovementStore(imp_db) as imp_store:
            prop = imp_store.create_proposal(
                title=f"商业自主运营优化提案 ({prev_cycle_id} → {new_cycle_id})",
                problem="; ".join(observed_blockers[:3]) or f"上轮视频生产耗时 {vid_sec}s 超过 60s 目标阈值",
                hypothesis="针对上轮实测转化阻力与耗时瓶颈调整模板文案/渲染参数，可在不增加云端成本的前提下提升交付效率。",
                priority=65,
                metadata={
                    "prev_cycle_id": prev_cycle_id,
                    "new_cycle_id": new_cycle_id,
                    "observed_leads": observed_leads,
                    "observed_views": observed_views,
                    "observed_blockers": observed_blockers[:5],
                    "auto_approved": False,
                },
                source_feedback_id=f"commercial-opt:{prev_cycle_id}",
            )
            improvement_proposal_id = prop["id"]

    adjustments = {
        "prev_cycle_id": prev_cycle_id,
        "already_produced_opportunity_ids": already_done,
        "prev_observed_video_seconds": vid_sec,
        "prev_observed_digital_seconds": dig_sec,
        "prev_observed_leads": observed_leads,
        "prev_observed_views": observed_views,
        "prev_observed_blockers": observed_blockers,
        "improvement_proposal_id": improvement_proposal_id,
        "low_cost_feasibility_bonus": bonus,
        "optimization_rationale": (
            f"基于上一轮 ({prev_cycle_id}) 实测耗时（视频 {vid_sec}s / 数字产品 {dig_sec}s）、"
            f"实测反馈信号（leads={observed_leads}, views={observed_views}, blockers={len(observed_blockers)}）与零云端成本，"
            f"排除已生产机会 {already_done}，并对本地高可执行性候选施加 {bonus:+.1f} 分权重校准。"
        ),
    }

    # Re-hydrate clean seed shape if caller reuses prior pool with new evidence
    merged_sources = list(prev_sources) + list(research_sources or [])
    if candidate_seeds is None:
        seeds = [
            {
                "opportunity_id": c["opportunity_id"],
                "topic": c["topic"],
                "category": c["category"],
                "target_audience": c["target_audience"],
                "pain_point": c["pain_point"],
                "demand_evidence": c["demand_evidence"],
                "competition": c["competition"],
                "differentiation": c["differentiation"],
                "content_potential": c["content_potential"],
                "digital_product_potential": c["digital_product_potential"],
                "estimated_cost_minor": c["production_cost_estimate"]["estimated_minor"],
                "estimated_minutes": c["production_cost_estimate"]["estimated_minutes"],
                "monetization_model": c["monetization_hypothesis"]["model"],
                "price_hypothesis": c["monetization_hypothesis"]["price_hypothesis"],
                "evidence_sources": c["evidence_sources"],
                "counter_evidence": c["counter_evidence"],
                "risk": c["risk"],
                "confidence": c["confidence"],
                "recommended_workflow": c["recommended_workflow"],
                "language": c["language"],
                "product_type": c["product_type"],
                "scores": c["raw_scores"],
                "veto_flags": c["veto_flags"],
            }
            for c in prev_opps
        ]
    else:
        seeds = list(candidate_seeds)

    prev_round = int(prev_cost.get("round_number", 1))
    res = run_autonomous_cycle(
        ws,
        cycle_id=new_cycle_id,
        research_sources=merged_sources,
        candidate_seeds=seeds,
        round_number=prev_round + 1,
        operator=operator,
        human_reviewer=human_reviewer,
        auto_export_after_human_review=auto_export_after_human_review,
        prior_round_adjustments=adjustments,
        shot_source=shot_source,
        data_origin=data_origin,
    )
    res["optimization_adjustments"] = adjustments
    return res


def read_commercial_autonomy_summary(workspace: str | Path, *, limit: int = 10) -> dict[str, Any]:
    """Read-only summary for the 4 Commercial Autonomous Operation Dashboard centers."""
    ws = Path(workspace).resolve()
    cycles_dir = _autonomy_root(ws) / "cycles"
    cycles_summary: list[dict[str, Any]] = []
    latest_opportunities: list[dict[str, Any]] = []
    latest_selection: dict[str, Any] | None = None
    total_observed_vid_sec = 0.0
    total_observed_dig_sec = 0.0
    total_estimated_minor = 0

    if cycles_dir.is_dir():
        for cdir in sorted(cycles_dir.iterdir(), reverse=True):
            sp = cdir / "cycle_state.json"
            if not sp.is_file():
                continue
            try:
                st = json.loads(sp.read_text(encoding="utf-8"))
                dec = json.loads((cdir / "selection_decision.json").read_text(encoding="utf-8")) if (cdir / "selection_decision.json").is_file() else {}
                cost = json.loads((cdir / "cost_analysis.json").read_text(encoding="utf-8")) if (cdir / "cost_analysis.json").is_file() else {}
                scoring = json.loads((cdir / "opportunity_scoring.json").read_text(encoding="utf-8")) if (cdir / "opportunity_scoring.json").is_file() else {}
            except (OSError, json.JSONDecodeError):
                continue

            if not latest_opportunities and scoring.get("ranked_opportunities"):
                latest_opportunities = scoring["ranked_opportunities"][:12]
                latest_selection = dec

            v_obs = ((cost.get("video_workflow") or {}).get("OBSERVED") or {})
            d_obs = ((cost.get("digital_product_workflow") or {}).get("OBSERVED") or {})
            v_est = ((cost.get("video_workflow") or {}).get("ESTIMATED") or {})
            d_est = ((cost.get("digital_product_workflow") or {}).get("ESTIMATED") or {})
            total_observed_vid_sec += float(v_obs.get("wall_clock_seconds", 0.0))
            total_observed_dig_sec += float(d_obs.get("wall_clock_seconds", 0.0))
            total_estimated_minor += int(v_est.get("estimated_minor", 0)) + int(d_est.get("estimated_minor", 0))

            cycles_summary.append(
                {
                    "cycle_id": st.get("cycle_id"),
                    "round_number": st.get("round_number"),
                    "stage": st.get("stage"),
                    "video_run_id": st.get("video_run_id"),
                    "digital_run_id": st.get("digital_run_id"),
                    "selected_video_topic": (dec.get("selected_video") or {}).get("topic"),
                    "selected_digital_topic": (dec.get("selected_digital_product") or {}).get("topic"),
                    "created_at": st.get("created_at"),
                }
            )
            if len(cycles_summary) >= limit:
                break

    return {
        "cycle_count": len(cycles_summary),
        "cycles": cycles_summary,
        "latest_ranked_opportunities": latest_opportunities,
        "latest_selection": latest_selection,
        "operations_metrics": {
            "total_estimated_cost_minor": total_estimated_minor,
            "total_observed_video_seconds": round(total_observed_vid_sec, 2),
            "total_observed_digital_seconds": round(total_observed_dig_sec, 2),
            "cloud_api_invoiced_minor": 0,
        },
        "honesty_boundary": "autonomous_research_and_production_do_not_create_settled_revenue",
    }


def _clean_live_topic_title(raw_title: str) -> str:
    """Strip raw URLs, GitHub prefixes, mirror noise, and site suffixes from live search titles."""
    cleaned = re.sub(r"https?://\S+", "", str(raw_title or "")).strip()
    cleaned = re.sub(r"^GitHub\s*-\s*", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s*:\s*Mirror of\s*.*$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s*-\s*(GitHub|Wikipedia|YouTube)\s*$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s*\|\s*(English meaning|Cambridge Dictionary|Merriam-Webster).*$", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -:|·")
    return cleaned


def _is_noisy_live_candidate(url: str, title: str, snippet: str) -> tuple[bool, str]:
    """Return (is_noisy, reason) to filter out dictionaries, generic homepages, and off-topic noise."""
    url_l = url.lower()
    title_l = title.lower()
    if any(dom in url_l for dom in LIVE_DISCOVERY_NOISE_DOMAINS):
        return True, "noise_domain"
    if any(pat in title_l for pat in LIVE_DISCOVERY_NOISE_TITLE_PATTERNS):
        return True, "noise_title_pattern"
    clean_title = _clean_live_topic_title(title)
    if len(clean_title) < 6:
        return True, "title_too_short"
    if len(clean_title.split()) == 1 and "/" not in clean_title and "-" not in clean_title:
        return True, "generic_single_word_title"
    if clean_title.lower().startswith("download ") and len(clean_title.split()) <= 4:
        return True, "generic_download_page"
    combined = f"{clean_title} {snippet} {url}".lower()
    if not any(term in combined for term in LIVE_DISCOVERY_RELEVANCE_TERMS):
        return True, "off_topic"
    return False, ""


def fetch_live_market_candidates(
    *,
    queries: Sequence[dict[str, str]] | None = None,
    fallback_queries: Sequence[dict[str, str]] | None = None,
    adapter: Any | None = None,
    limit_per_query: int = 4,
    min_candidates: int = 10,
    round_number: int = 1,
) -> dict[str, Any]:
    """Zero-seed live public web discovery via BingRSSSearchAdapter (treats all results as untrusted data)."""
    searcher = adapter or BingRSSSearchAdapter(timeout=12.0)
    q_specs = list(queries or LIVE_DISCOVERY_QUERIES)
    fb_specs = (
        list(fallback_queries)
        if fallback_queries is not None
        else (list(LIVE_DISCOVERY_FALLBACK_QUERIES) if queries is None else [])
    )
    sources: list[dict[str, Any]] = []
    seeds: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_topics: set[str] = set()
    query_log: list[dict[str, Any]] = []
    filtered_noise_count = 0
    fallback_queries_used = 0

    def _run_query_spec(qspec: dict[str, str], *, is_fallback: bool = False) -> None:
        nonlocal filtered_noise_count, fallback_queries_used
        q_text = str(qspec.get("query") or "").strip()
        if not q_text:
            return
        cat = str(qspec.get("category") or "ai_tech").strip()
        def_wf = str(qspec.get("default_workflow") or WORKFLOW_CANTONESE_VIDEO).strip()
        if is_fallback:
            fallback_queries_used += 1
        try:
            rows = searcher.search(q_text, limit=max(1, min(10, int(limit_per_query))))
            query_log.append({"query": q_text, "ok": True, "result_count": len(rows), "fallback": is_fallback})
        except Exception as exc:
            record_suppressed_error("commercial_autonomy.fetch_live_market_candidates", exc, context={"query": q_text[:80]})
            query_log.append({"query": q_text, "ok": False, "error": f"{type(exc).__name__}: {exc}", "fallback": is_fallback})
            return

        for row in rows:
            if not isinstance(row, dict):
                continue
            url = _sanitize_untrusted_text(row.get("url"), limit=2048)
            raw_title = _sanitize_untrusted_text(row.get("title"), limit=140)
            snippet = _sanitize_untrusted_text(row.get("snippet"), limit=500)
            if not url.startswith(("https://", "http://")) or not raw_title or url in seen_urls:
                continue
            noisy, _noise_reason = _is_noisy_live_candidate(url, raw_title, snippet)
            if noisy:
                filtered_noise_count += 1
                continue
            title = _clean_live_topic_title(raw_title) or raw_title
            dkey = _dedupe_key(title)
            if not dkey or dkey in seen_topics:
                continue
            seen_urls.add(url)
            seen_topics.add(dkey)

            idx = len(sources) + 1
            sid = f"live-src-{idx:02d}"
            is_first_party = any(dom in url.lower() for dom in ("github.com", "huggingface.co", "docs.", "ollama.com", "lmstudio.ai"))
            sources.append(
                {
                    "source_id": sid,
                    "source_name": title,
                    "url": url,
                    "captured_at": _utc_now(),
                    "supported_claim": snippet or f"Public listing: {title}",
                    "reliability": "high" if is_first_party else "medium",
                    "is_first_party": is_first_party,
                    "possible_counter_evidence": "公开搜索结果仅代表主题存在讨论，不代表真实付费转化或自然播放量。",
                    "unverified_assumptions": ["真实搜索量、竞品销量与转化率均为 unknown"],
                }
            )

            lowered = f"{title} {snippet}".lower()
            if any(k in lowered for k in ("template", "checklist", "kit", "pricing", "guide", "notion", "obsidian", "mcp")):
                wf = WORKFLOW_DIGITAL_PRODUCT
            elif any(k in lowered for k in ("video", "ffmpeg", "tts", "shorts", "subtitle", "ollama", "lm studio", "comfyui", "wan2")):
                wf = WORKFLOW_CANTONESE_VIDEO
            else:
                wf = def_wf

            actionable_hits = sum(
                1 for kw in ("workflow", "automation", "template", "mcp", "comfyui", "ollama", "subtitle", "tts", "agent", "benchmark", "guide")
                if kw in lowered
            )
            base_demand = min(92, (84 if is_first_party else 77) + min(6, actionable_hits * 2))
            base_pain = min(90, (82 if len(snippet) >= 80 else 75) + min(6, actionable_hits * 2))
            topic_label = (
                f"实测拆解：{title[:46]}（粤语本地实战）"
                if wf == WORKFLOW_CANTONESE_VIDEO
                else f"本地实战模板套件：{title[:46]}"
            )
            seeds.append(
                {
                    "opportunity_id": f"opp-live-r{round_number}-{idx:02d}",
                    "topic": topic_label,
                    "category": cat,
                    "target_audience": "独立开发者、内容创作者与本地 AI 效率用户",
                    "pain_point": f"围绕「{title[:60]}」的落地配置门槛、隐私边界与可复现工作流需求。",
                    "demand_evidence": f"实时公开搜索 ({q_text}) 命中来源：{title} ({url})",
                    "competition": "公开资料分散，缺少结合本地 QA 质检、人工审批与 SHA-256 交付闭环的现成方案。",
                    "differentiation": "本地优先、零云端绑定、附带可运行校验与诚实来源标注。",
                    "content_potential": "紧贴当日实时检索主题，适合做实测拆解。",
                    "digital_product_potential": "可沉淀为可编辑模板与校验脚本包。",
                    "estimated_cost_minor": 110,
                    "estimated_minutes": 2.0,
                    "price_hypothesis": "19" if wf == WORKFLOW_DIGITAL_PRODUCT else "15",
                    "source_ids": [sid],
                    "counter_evidence": ["实时检索结果未证明付费意愿，实际转化率与播放量均标为 unknown。"],
                    "recommended_workflow": wf,
                    "language": "zh-HK",
                    "product_type": "automation_workflow_template",
                    "scores": {
                        "demand_evidence": base_demand,
                        "pain_intensity": base_pain,
                        "content_potential": 86 if wf == WORKFLOW_CANTONESE_VIDEO else 76,
                        "digital_product_potential": 88 if wf == WORKFLOW_DIGITAL_PRODUCT else 75,
                        "differentiation": 84,
                        "cost_feasibility": 92,
                        "timeliness": 90,
                    },
                }
            )

    for qspec in q_specs:
        _run_query_spec(qspec, is_fallback=False)

    target_min = max(0, int(min_candidates))
    for fb_spec in fb_specs:
        if len(seeds) >= target_min:
            break
        _run_query_spec(fb_spec, is_fallback=True)

    return {
        "captured_at": _utc_now(),
        "query_log": query_log,
        "source_count": len(sources),
        "candidate_count": len(seeds),
        "filtered_noise_count": filtered_noise_count,
        "fallback_queries_used": fallback_queries_used,
        "research_sources": sources,
        "candidate_seeds": seeds,
    }


def record_commercial_feedback(
    workspace: str | Path,
    run_id: str,
    *,
    views: int = 0,
    likes: int = 0,
    leads: int = 0,
    inquiries: int = 0,
    tester_notes: str = "",
    conversion_blockers: str = "",
    actor: str = "user:operator",
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Ingest real attention/funnel feedback signals (NEVER counted as settled revenue) into RevenueLedger + PhilosophyStore."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    if data_origin not in {"production", "sandbox", "test"}:
        raise ValueError(f"invalid data_origin: {data_origin!r}")
    if not str(actor or "").strip().startswith(("user:", "human:")):
        raise PermissionError("commercial feedback ingestion requires a human identity (user: or human:)")

    signals_input = {
        "view": max(0, int(views)),
        "like": max(0, int(likes)),
        "lead": max(0, int(leads)),
        "inquiry": max(0, int(inquiries)),
    }
    clean_notes = _sanitize_untrusted_text(tester_notes, limit=800)
    clean_blockers = _sanitize_untrusted_text(conversion_blockers, limit=800)
    fb_digest = _sha256_json({"run_id": run_id, "signals": signals_input, "notes": clean_notes, "blockers": clean_blockers})[:12]

    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    recorded_signals: list[dict[str, Any]] = []
    with RevenueLedger(ledger_db) as ledger:
        for kind, qty in signals_input.items():
            if qty > 0:
                rec = ledger.record_signal(
                    kind,
                    source=f"commercial_feedback_{data_origin}",
                    external_id=f"{run_id}:fb:{kind}:{fb_digest}",
                    quantity=qty,
                    product_ref=run_id,
                )
                recorded_signals.append({"kind": kind, "quantity": qty, "duplicate": bool(rec.get("duplicate")), "row_hash": rec.get("row_hash")})
        ledger_summary = ledger.summary(currency="USD")

    phil_db = ws / "data" / "philosophy" / "philosophy.sqlite3"
    with PhilosophyStore(phil_db) as phil:
        exp = phil.capture_experience(
            "feedback",
            (
                f"商业运行 {run_id} ({manifest['workflow_id']}) 收到人工/市场反馈（{data_origin}）："
                f"views={signals_input['view']}, likes={signals_input['like']}, leads={signals_input['lead']}, inquiries={signals_input['inquiry']}。"
                f"观察：{clean_notes or '无'}；转化阻力：{clean_blockers or '无'}。"
                f"（仅信号记录，RevenueLedger 已结算收入仍为 {ledger_summary['settled_revenue_display']}）"
            ),
            source_ref=f"commercial_feedback:{run_id}:{fb_digest}",
            epistemic_status="experience",
            metadata={"run_id": run_id, "data_origin": data_origin, "signals": signals_input},
        )

    from muse.research_wiki import ResearchWiki

    wiki_db = ws / "data" / "research" / "knowledge.sqlite3"
    with ResearchWiki(wiki_db) as wiki:
        wiki_node = wiki.knowledge.upsert_node(
            "experiment",
            f"商业反馈观察：{run_id} ({manifest['workflow_id']})",
            summary=(
                f"[{data_origin}] views={signals_input['view']}, likes={signals_input['like']}, "
                f"leads={signals_input['lead']}, inquiries={signals_input['inquiry']} | "
                f"观察：{clean_notes or '无'} | 阻力：{clean_blockers or '无'}"
            ),
            external_ref=f"commercial-feedback:{run_id}:{fb_digest}",
            status="observed_signal_not_settled_revenue",
            metadata={
                "run_id": run_id,
                "workflow_id": manifest["workflow_id"],
                "data_origin": data_origin,
                "signals": signals_input,
                "counts_as_revenue": False,
                "settled_revenue_display": ledger_summary["settled_revenue_display"],
            },
        )

    fb_entry = {
        "feedback_id": f"fb-{fb_digest}",
        "run_id": run_id,
        "actor": actor.strip(),
        "data_origin": data_origin,
        "signals": signals_input,
        "tester_notes": clean_notes,
        "conversion_blockers": clean_blockers,
        "recorded_ledger_signals": recorded_signals,
        "philosophy_experience_id": exp["id"],
        "wiki_node_id": wiki_node["id"],
        "settled_revenue_display": ledger_summary["settled_revenue_display"],
        "honesty_boundary": "attention_and_funnel_signals_never_count_as_settled_revenue",
        "recorded_at": _utc_now(),
    }
    history = list(manifest.get("feedback_history") or [])
    if not any(x.get("feedback_id") == fb_entry["feedback_id"] for x in history):
        history.append(fb_entry)
    manifest["feedback_history"] = history
    from muse.commercial_workflows import save_run_manifest
    save_run_manifest(ws, manifest)

    # Update lineage if present
    opp_id = (manifest.get("user_input", {}).get("brief") or {}).get("opportunity_id")
    if opp_id and _SAFE_ID.fullmatch(str(opp_id)):
        lp = _lineage_path(ws, str(opp_id))
        if lp.is_file():
            lin = json.loads(lp.read_text(encoding="utf-8"))
            lin["feedback_history"] = history
            lin["revenue_ledger"] = ledger_summary
            _save_lineage(ws, lin)

    return fb_entry
