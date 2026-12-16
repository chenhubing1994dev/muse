"""Muse Immortal M2 Ecosystem Hyper-Fusion Bridge.

Connects Muse Immortal cleanly into Muse's authoritative stores WITHOUT duplicating
any knowledge graph, proposal ledger, or commercial accounting system:
- ResearchKnowledgeStore (`data/research/knowledge.sqlite3`) -> 藏经阁
- ImprovementStore (`data/improvements/improvements.sqlite3`) -> 功法进化
- MoneyEngine (`data/money_engine/...`) -> 财富道 (real vs simulation strictly isolated)
- Tiandao Simulator -> multi-path scenario comparison (marked `ai_simulation`, 0 official score)
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.immortal_store import (
    DIMENSIONS,
    ImmortalStore,
    ImmortalStoreError,
)
from muse.improvement import ImprovementStore
from muse.money_engine import MoneyEngine
from muse.research_knowledge import NODE_TYPES, ResearchKnowledgeStore

_QUALIFYING_ORDER_STATUSES = frozenset({"delivered", "accepted", "paid", "settled", "completed"})

_ECO_CACHE_LOCK = threading.Lock()
_KNOWLEDGE_CACHE: dict[tuple[str, str], tuple[tuple[int, int], list[dict[str, Any]]]] = {}
_IMPROVEMENTS_CACHE: dict[tuple[str, str], tuple[tuple[int, int], list[dict[str, Any]]]] = {}
_MONEY_BRIDGE_CACHE: dict[tuple[str, str], tuple[tuple[int, int, int, int, int, int], dict[str, Any]]] = {}


def _stat_sig(path: Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return (0, 0)


def resolve_ecosystem_paths(workspace_root: str | Path) -> dict[str, Path]:
    ws = Path(workspace_root).resolve()
    return {
        "knowledge_db": ws / "data" / "research" / "knowledge.sqlite3",
        "improvements_db": ws / "data" / "improvements" / "improvements.sqlite3",
    }


# ------------------------------------------------------------------ 藏经阁 (ResearchKnowledgeStore)


def capture_immortal_knowledge(
    store: ImmortalStore,
    profile_id: str,
    *,
    title: str,
    summary: str = "",
    node_type: str = "idea",
    event_id: str | None = None,
    evidence_ref: str = "",
) -> dict[str, Any]:
    """Store a profile-scoped knowledge card in Muse's authoritative ResearchKnowledgeStore."""
    store.require_active_profile(profile_id)
    clean_title = str(title or "").strip()
    if not clean_title or len(clean_title) > 200:
        raise ImmortalStoreError("title must contain 1-200 characters")
    clean_summary = str(summary or "").strip()[:1800]
    clean_type = str(node_type or "idea").strip()
    if clean_type not in NODE_TYPES:
        raise ImmortalStoreError(f"unsupported node_type: {clean_type}")

    provenance: list[str] = []
    if event_id:
        events = store.list_growth_events(profile_id, limit=500, include_revoked=False)
        matched = next((e for e in events if e["event_id"] == event_id), None)
        if matched is None:
            raise LookupError(f"active growth event not found: {event_id}")
        if matched["evidence_ref"]:
            provenance.append(matched["evidence_ref"])
        provenance.append(f"immortal_event:{event_id}")
    if evidence_ref and str(evidence_ref).strip():
        provenance.append(str(evidence_ref).strip()[:500])

    paths = resolve_ecosystem_paths(store.workspace_root)
    ext_ref = f"immortal:{profile_id}:{event_id}" if event_id else f"immortal:{profile_id}:{uuid.uuid4().hex[:12]}"
    with ResearchKnowledgeStore(paths["knowledge_db"]) as rk:
        node = rk.upsert_node(
            clean_type,
            clean_title,
            summary=clean_summary,
            external_ref=ext_ref,
            provenance=provenance,
            metadata={
                "profile_id": profile_id,
                "source": "muse_immortal",
                "growth_event_id": event_id,
            },
        )
    return {"node": node}


def list_immortal_knowledge(workspace_root: str | Path, profile_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
    paths = resolve_ecosystem_paths(workspace_root)
    db = paths["knowledge_db"]
    if not db.is_file():
        return []
    sig = _stat_sig(db)
    cache_key = (str(db), profile_id)
    with _ECO_CACHE_LOCK:
        hit = _KNOWLEDGE_CACHE.get(cache_key)
        if hit is not None and hit[0] == sig:
            return [dict(n) for n in hit[1][:limit]]
    try:
        with ResearchKnowledgeStore(db) as rk:
            all_nodes = rk.list_nodes(limit=200)
        matched = [
            n
            for n in all_nodes
            if isinstance(n.get("metadata"), dict) and n["metadata"].get("profile_id") == profile_id
        ]
        with _ECO_CACHE_LOCK:
            _KNOWLEDGE_CACHE[cache_key] = (sig, matched)
            if len(_KNOWLEDGE_CACHE) > 64:
                _KNOWLEDGE_CACHE.pop(next(iter(_KNOWLEDGE_CACHE)))
        return [dict(n) for n in matched[:limit]]
    except Exception:
        return []


# ------------------------------------------------------------------ 功法进化 (ImprovementStore)


def propose_method_improvement(
    store: ImmortalStore,
    profile_id: str,
    *,
    title: str,
    problem: str,
    hypothesis: str,
    baseline_metric: str = "",
    target_metric: str = "",
    priority: int = 60,
) -> dict[str, Any]:
    """Create a human-approval-gated cultivation method proposal in ImprovementStore.

    Proposer / AI NEVER self-approves or upgrades methods.
    """
    store.require_active_profile(profile_id)
    clean_title = str(title or "").strip()[:180]
    clean_problem = str(problem or "").strip()[:600]
    clean_hyp = str(hypothesis or "").strip()[:600]
    if not clean_title or not clean_problem or not clean_hyp:
        raise ImmortalStoreError("title, problem, and hypothesis are required")
    safe_prio = max(0, min(100, int(priority)))

    paths = resolve_ecosystem_paths(store.workspace_root)
    with ImprovementStore(paths["improvements_db"]) as imp:
        proposal = imp.create_proposal(
            clean_title,
            clean_problem,
            clean_hyp,
            priority=safe_prio,
            metadata={
                "profile_id": profile_id,
                "source": "muse_immortal",
                "baseline_metric": str(baseline_metric or "").strip()[:160],
                "target_metric": str(target_metric or "").strip()[:160],
                "proposer_cannot_self_approve": True,
            },
        )
    return {"proposal": proposal}


def list_immortal_improvements(workspace_root: str | Path, profile_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
    paths = resolve_ecosystem_paths(workspace_root)
    db = paths["improvements_db"]
    if not db.is_file():
        return []
    sig = _stat_sig(db)
    cache_key = (str(db), profile_id)
    with _ECO_CACHE_LOCK:
        hit = _IMPROVEMENTS_CACHE.get(cache_key)
        if hit is not None and hit[0] == sig:
            return [dict(p) for p in hit[1][:limit]]
    try:
        with ImprovementStore(db) as imp:
            all_props = imp.list_proposals()
        matched = [
            p
            for p in all_props
            if isinstance(p.get("metadata"), dict) and p["metadata"].get("profile_id") == profile_id
        ]
        with _ECO_CACHE_LOCK:
            _IMPROVEMENTS_CACHE[cache_key] = (sig, matched)
            if len(_IMPROVEMENTS_CACHE) > 64:
                _IMPROVEMENTS_CACHE.pop(next(iter(_IMPROVEMENTS_CACHE)))
        return [dict(p) for p in matched[:limit]]
    except Exception:
        return []


# ------------------------------------------------------------------ 财富道 (MoneyEngine real-only bridge)


def inspect_money_bridge(workspace_root: str | Path, *, currency: str = "USD") -> dict[str, Any]:
    """Read real-only commercial status from MoneyEngine (strictly segregated from simulation)."""
    ws = Path(workspace_root).resolve()
    commerce_dir = ws / "data" / "commerce"
    money_db = commerce_dir / "money_engine.sqlite3"
    if not money_db.is_file():
        return {
            "available": True,
            "currency": currency,
            "real_orders_count": 0,
            "simulation_orders_isolated_count": 0,
            "real_orders": [],
            "financial_summary": None,
            "honesty_note": "仅 real 且已交付/验收的真实商业订单可计入财富道里程碑；simulation 数据严格隔离，Quote ≠ Order、Order ≠ Paid。",
        }
    sig = (
        *_stat_sig(money_db),
        *_stat_sig(commerce_dir / "revenue_ledger.sqlite3"),
        *_stat_sig(commerce_dir / "revenue_ledger_simulation.sqlite3"),
    )
    cache_key = (str(ws), currency)
    with _ECO_CACHE_LOCK:
        hit = _MONEY_BRIDGE_CACHE.get(cache_key)
        if hit is not None and hit[0] == sig:
            return dict(hit[1])
    try:
        with MoneyEngine(ws) as engine:
            summary = engine.get_financial_summary(currency=currency)
            real_orders = engine.list_orders(data_origin="real", limit=20)
            sim_orders = engine.list_orders(data_origin="simulation", limit=20)
        qualifying = [
            {
                "order_id": o["id"],
                "title": o.get("title") or o.get("product_name") or o["id"],
                "status": o.get("order_status") or o.get("status"),
                "data_origin": o.get("data_origin"),
                "total_minor": o.get("quoted_price_minor") or o.get("total_minor") or 0,
                "currency": o.get("currency", currency),
                "qualifies_for_milestone": str(o.get("order_status") or o.get("status") or "").lower()
                in _QUALIFYING_ORDER_STATUSES,
            }
            for o in real_orders
            if o is not None
        ]
        result = {
            "available": True,
            "currency": currency,
            "real_orders_count": len(qualifying),
            "simulation_orders_isolated_count": len([o for o in sim_orders if o is not None]),
            "real_orders": qualifying,
            "financial_summary": summary,
            "honesty_note": "仅 real 且已交付/验收的真实商业订单可计入财富道里程碑；simulation 数据严格隔离，Quote ≠ Order、Order ≠ Paid。",
        }
        with _ECO_CACHE_LOCK:
            _MONEY_BRIDGE_CACHE[cache_key] = (sig, result)
            if len(_MONEY_BRIDGE_CACHE) > 32:
                _MONEY_BRIDGE_CACHE.pop(next(iter(_MONEY_BRIDGE_CACHE)))
        return dict(result)
    except Exception as exc:
        return {
            "available": False,
            "currency": currency,
            "real_orders_count": 0,
            "simulation_orders_isolated_count": 0,
            "real_orders": [],
            "financial_summary": None,
            "honesty_note": f"MoneyEngine 暂未初始化或不可用（{type(exc).__name__}）",
        }


def sync_real_money_milestone(
    store: ImmortalStore,
    profile_id: str,
    *,
    order_id: str,
    dimension: str = "liliang",
) -> dict[str, Any]:
    """Idempotently credit a verified REAL delivered/accepted MoneyEngine order into Immortal ledger."""
    store.require_active_profile(profile_id)
    clean_order_id = str(order_id or "").strip()
    if not clean_order_id:
        raise ImmortalStoreError("order_id is required")
    if dimension not in {d["key"] for d in DIMENSIONS}:
        raise ImmortalStoreError(f"unsupported dimension: {dimension}")

    with MoneyEngine(store.workspace_root) as engine:
        order = engine.get_order(clean_order_id)
    if order is None:
        raise LookupError(f"MoneyEngine order not found: {clean_order_id}")
    if order.get("data_origin") != "real":
        raise ImmortalStoreError("simulation orders cannot be credited to real growth ledger")
    status = str(order.get("order_status") or order.get("status") or "").lower()
    if status not in _QUALIFYING_ORDER_STATUSES:
        raise ImmortalStoreError(
            f"order {clean_order_id} has status '{status}'; only delivered/accepted/settled real orders qualify"
        )

    evidence = f"money_engine:real_order:{clean_order_id}:status={status}"
    ledger = store.record_growth_event(
        profile_id=profile_id,
        idempotency_key=f"money_order:{profile_id}:{clean_order_id}",
        actor_kind="external_tool",
        event_type="project_milestone",
        source_type="project_milestone",
        source_ref=f"money_order:{clean_order_id}",
        dimension=dimension,
        evidence_ref=evidence,
        authorization_ref=f"money_engine:verified:{clean_order_id}",
        verification_status="external_verified",
        reason=f"完成真实商业订单交付里程碑「{order.get('title') or clean_order_id}」",
    )
    return {"order_id": clean_order_id, "order_status": status, **ledger}


# ------------------------------------------------------------------ 天道模拟器 (Multi-path Scenario Simulator)


def simulate_tiandao_paths(
    store: ImmortalStore,
    profile_id: str,
    *,
    wish: str,
    weekly_hours: int = 5,
    horizon_weeks: int = 4,
    dimension: str = "lingli",
    record_simulation_event: bool = True,
) -> dict[str, Any]:
    """Compare Conservative / Baseline / Optimistic execution paths honestly.

    All outputs are explicitly labeled `ai_simulation` (0 official growth score).
    NEVER predicts fate or guarantees health/income outcomes.
    """
    store.require_active_profile(profile_id)
    clean_wish = str(wish or "").strip()
    if not clean_wish or len(clean_wish) > 300:
        raise ImmortalStoreError("wish must contain 1-300 characters")
    hrs = max(1, min(60, int(weekly_hours)))
    weeks = max(1, min(52, int(horizon_weeks)))
    if dimension not in {d["key"] for d in DIMENSIONS}:
        dimension = "lingli"

    total_hours = hrs * weeks
    scenarios = [
        {
            "key": "conservative",
            "label": "保守路径（低阻力稳态）",
            "weekly_hours": max(1, round(hrs * 0.6)),
            "total_hours": max(1, round(total_hours * 0.6)),
            "difficulty": "低",
            "expected_milestones": [
                f"第 1 周：完成围绕「{clean_wish[:24]}」的 2 次 15 分钟微练习",
                f"第 {weeks} 周：沉淀 1 份个人可复用笔记或基础样品",
            ],
            "risks": ["节奏偏慢，外部可见产出周期拉长"],
            "suitable_when": "近期工作/生活负荷较重，需要零焦虑保持连贯性",
        },
        {
            "key": "baseline",
            "label": "基准路径（现实可持续）",
            "weekly_hours": hrs,
            "total_hours": total_hours,
            "difficulty": "中",
            "expected_milestones": [
                f"第 1 周：确立 1 个可核验小目标并完成 3 次真实行动",
                f"第 {max(2, weeks // 2)} 周：产出 1 份可展示的中期产物并记录复盘",
                f"第 {weeks} 周：完成首个阶段里程碑并沉淀经验到 PhilosophyStore",
            ],
            "risks": ["若并行目标超过 3 个，容易在中途出现启动摩擦"],
            "suitable_when": "每周能稳定留出固定专注时段",
        },
        {
            "key": "optimistic",
            "label": "冲刺路径（高投入高产出）",
            "weekly_hours": min(60, round(hrs * 1.4)),
            "total_hours": round(total_hours * 1.4),
            "difficulty": "高",
            "expected_milestones": [
                f"第 1 周：快速完成最小可用原型并获取 1 次真实外部反馈",
                f"第 {weeks} 周：形成完整可交付作品集或可核算商业/技能成果",
            ],
            "risks": ["透支风险高，一旦中断易产生挫败感；需主动安排休整日"],
            "suitable_when": "短期有明确窗口期且其他干扰项已清理",
        },
    ]

    low_cost_validation = (
        f"明天花 20 分钟完成 1 个与「{clean_wish[:28]}」直接相关的最小可验证动作，并记录真实耗时与体感，"
        "再用实测数据决定选择保守还是基准路径。"
    )

    sim_event = None
    if record_simulation_event:
        sim_event = store.record_growth_event(
            profile_id=profile_id,
            idempotency_key=f"tiandao-sim:{profile_id}:{uuid.uuid4().hex[:12]}",
            actor_kind="agent",
            event_type="ai_simulation",
            source_type="simulation",
            source_ref="tiandao_simulator:v1",
            dimension=dimension,
            evidence_ref=f"simulation:wish={clean_wish[:60]}:hours={hrs}x{weeks}w",
            authorization_ref=f"profile:{profile_id}:simulator",
            verification_status="simulation_only",
            reason=f"天道模拟器推演「{clean_wish[:36]}」（仅推演参考，不计入正式成长值）",
        )["event"]

    return {
        "wish": clean_wish,
        "inputs": {"weekly_hours": hrs, "horizon_weeks": weeks, "dimension": dimension},
        "epistemic_status": "ESTIMATED",
        "assumptions": [
            f"假设每周可稳定投入约 {hrs} 小时，持续 {weeks} 周（共约 {total_hours} 小时）",
            "假设每次行动均以可核验现实产物收尾，而非纯被动阅读",
        ],
        "unknowns": [
            "未纳入突发生活/工作事件对时间预算的占用",
            "不同领域从练习到外部反馈的真实转化周期存在显著个体差异",
        ],
        "scenarios": scenarios,
        "low_cost_validation_step": low_cost_validation,
        "disclaimer": "天道模拟器基于输入参数进行情景推演，不预测命运，不保证健康或收入结果；模拟记录严格隔离，计 0 正式成长值。",
        "simulation_event": sim_event,
    }


def build_ecosystem_snapshot(workspace_root: str | Path, profile_id: str) -> dict[str, Any]:
    """Aggregate read-only M2 ecosystem state for a profile."""
    return {
        "knowledge_nodes": list_immortal_knowledge(workspace_root, profile_id, limit=25),
        "improvement_proposals": list_immortal_improvements(workspace_root, profile_id, limit=25),
        "money_bridge": inspect_money_bridge(workspace_root),
    }


# ------------------------------------------------------------------ 渡劫纪录片 (Video Factory Bridge)


def generate_breakthrough_chronicle(
    store: ImmortalStore,
    profile_id: str,
    *,
    topic: str = "",
    platform: str = "douyin",
    language: str = "zh-CN",
    dispatch_video_factory: bool = False,
    task_db: str | Path | None = None,
) -> dict[str, Any]:
    """Build a real evidence-backed growth chronicle storyboard for Video Factory.

    Strict honesty invariant:
    - Never fakes an MP4 video; produces a real SHA-256 verified storyboard JSON artifact
      from verified growth events and optionally enqueues an approval-gated Video Factory
      Commander ticket (`waiting_approval`).
    """
    profile = store.require_active_profile(profile_id)
    summary = store.recompute_growth(profile_id)
    events = [
        e
        for e in store.list_growth_events(profile_id, limit=20, include_revoked=False)
        if e["score_delta"] > 0
    ]
    realm = summary["realm"]
    clean_topic = str(topic or "").strip()[:120] or f"{profile['nickname']}的现实修行纪实：{realm['name']}"

    scenes = [
        {
            "scene_index": 1,
            "title": "道心启程",
            "narration": f"道号{profile['nickname']}，当前境界{realm['name']}，累计真实成长值 {summary['total_score']} 分。",
            "visual_cue": "东方星图天道中枢与灵根微光",
        },
        {
            "scene_index": 2,
            "title": "现实履历",
            "narration": (
                "最近已核验行动："
                + "；".join(f"{e['reason'][:36]}（+{e['score_delta']}）" for e in events[:3])
                if events
                else "当前正处于初入道途阶段，即将完成第一笔可核验现实行动。"
            ),
            "visual_cue": "真实产物证据卡片与成长时间线",
        },
        {
            "scene_index": 3,
            "title": "下一重突破",
            "narration": (
                f"距离下一境界「{realm['next_realm_name']}」还差 {realm['points_to_next']} 分真实成长。"
                if realm.get("next_realm_name")
                else "已达当前最高展示境界，持续在现实中创造可核验作品。"
            ),
            "visual_cue": "星环破境与下一阶段行动卡",
        },
    ]

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    artifact_dir = store.workspace_root / "data" / "immortal" / "artifacts" / profile_id
    artifact_dir.mkdir(parents=True, exist_ok=True)
    storyboard_path = artifact_dir / f"chronicle_{ts}.json"
    package = {
        "schema": "muse_immortal_video_chronicle_v1",
        "profile_id": profile_id,
        "topic": clean_topic,
        "platform": platform,
        "language": language,
        "realm": realm["name"],
        "total_score": summary["total_score"],
        "verified_event_ids": [e["event_id"] for e in events[:10]],
        "scenes": scenes,
        "video_rendered": False,
        "honesty_note": "本产物为真实成长分镜包（SHA-256 可校验），需经 Video Factory 实际渲染并通过 MP4/QA 验收后才算视频成片。",
    }
    raw_bytes = (json.dumps(package, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    storyboard_path.write_bytes(raw_bytes)
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    rel_path = storyboard_path.relative_to(store.workspace_root).as_posix()

    video_ticket = None
    if dispatch_video_factory:
        from muse.commander_routes import commander_root_for
        from muse.task_queue import TaskQueue

        resolved_db = Path(task_db) if task_db else (commander_root_for(store.workspace_root) / "tasks.sqlite3")
        with TaskQueue(resolved_db) as queue:
            t = queue.enqueue(
                f"Immortal Video Factory 渡劫纪录片: {clean_topic[:48]}",
                {
                    "kind": "immortal_video_chronicle",
                    "profile_id": profile_id,
                    "storyboard_path": rel_path,
                    "storyboard_sha256": sha256_hex,
                    "platform": platform,
                    "language": language,
                    "pipeline": "one_click_video_commander",
                },
                priority=55,
                workload_class="media",
                recovery_policy="retry",
                require_approval=True,
            )
            video_ticket = {
                "ticket_id": t["id"],
                "status": t["status"],
                "requires_approval": t["status"] == "waiting_approval",
            }

    return {
        "topic": clean_topic,
        "storyboard_path": rel_path,
        "storyboard_sha256": sha256_hex,
        "scenes_count": len(scenes),
        "video_rendered": False,
        "video_ticket": video_ticket,
        "honesty_note": package["honesty_note"],
    }


def execute_chronicle_video_handoff(
    store: ImmortalStore,
    profile_id: str,
    *,
    ticket_id: str,
    task_db: str | Path | None = None,
) -> dict[str, Any]:
    """Claim an approved (`queued`) Video Factory chronicle ticket, generate a SHA-256
    render handoff manifest, and honestly report whether a real MP4 exists.

    NEVER fabricates a rendered MP4 when Video Factory/ComfyUI has not produced one.
    """
    from muse.commander_routes import commander_root_for
    from muse.immortal_store import ImmortalAccessError
    from muse.task_queue import TaskQueue

    store.require_active_profile(profile_id)
    clean_tid = str(ticket_id or "").strip()
    if not clean_tid:
        raise ImmortalStoreError("ticket_id is required")

    resolved_db = Path(task_db) if task_db else (commander_root_for(store.workspace_root) / "tasks.sqlite3")
    if not resolved_db.is_file():
        raise ImmortalStoreError("Commander TaskQueue database not found")

    worker_id = "immortal_video_handoff_worker"
    with TaskQueue(resolved_db) as queue:
        ticket = queue.get(clean_tid)
        if ticket is None:
            raise LookupError(f"chronicle ticket not found: {clean_tid}")
        payload = ticket.get("payload") if isinstance(ticket.get("payload"), dict) else {}
        if payload.get("profile_id") != profile_id or payload.get("kind") != "immortal_video_chronicle":
            raise ImmortalAccessError(f"ticket {clean_tid} is not an accessible chronicle ticket for {profile_id}")
        if ticket["status"] == "waiting_approval":
            raise ImmortalAccessError(
                f"ticket {clean_tid} is waiting_approval; approve via /api/v1/control/approvals/{clean_tid}/decide first"
            )
        if ticket["status"] == "succeeded":
            existing_res = ticket.get("result") if isinstance(ticket.get("result"), dict) else {}
            return {
                "ticket_id": clean_tid,
                "status": "succeeded",
                "already_handed_off": True,
                **existing_res,
            }
        claimed = queue.claim_next(worker_id=worker_id, task_id=clean_tid)
        if claimed is None:
            raise ImmortalStoreError(f"ticket {clean_tid} cannot be claimed (status={ticket['status']})")

        sb_rel = str(payload.get("storyboard_path") or "")
        sb_sha = str(payload.get("storyboard_sha256") or "")
        artifact_dir = store.workspace_root / "data" / "immortal" / "artifacts" / profile_id
        artifact_dir.mkdir(parents=True, exist_ok=True)
        handoff_file = artifact_dir / f"video_handoff_{clean_tid[:12]}.json"
        expected_mp4 = artifact_dir / f"chronicle_{clean_tid[:12]}.mp4"
        video_rendered = expected_mp4.is_file() and expected_mp4.stat().st_size > 0
        mp4_sha256 = hashlib.sha256(expected_mp4.read_bytes()).hexdigest() if video_rendered else ""

        manifest = {
            "schema": "muse_immortal_video_handoff_v1",
            "ticket_id": clean_tid,
            "profile_id": profile_id,
            "pipeline": "one_click_video_commander",
            "storyboard_path": sb_rel,
            "storyboard_sha256": sb_sha,
            "expected_mp4_path": expected_mp4.relative_to(store.workspace_root).as_posix(),
            "video_rendered": video_rendered,
            "mp4_sha256": mp4_sha256,
            "handed_off_at": datetime.now(timezone.utc).isoformat(),
            "honesty_note": (
                "已检测到真实 MP4 成片并通过 SHA-256 校验。"
                if video_rendered
                else "已完成 Video Factory 审批交接清单（SHA-256），尚未检测到实际渲染的 MP4 成片；请前往 Video Factory 触发音画合成后再验收。"
            ),
        }
        raw = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        handoff_file.write_bytes(raw)
        handoff_sha = hashlib.sha256(raw).hexdigest()
        handoff_rel = handoff_file.relative_to(store.workspace_root).as_posix()
        result_payload = {
            "handoff_path": handoff_rel,
            "handoff_sha256": handoff_sha,
            "storyboard_path": sb_rel,
            "video_rendered": video_rendered,
            "mp4_sha256": mp4_sha256,
            "honesty_note": manifest["honesty_note"],
        }
        queue.finish(clean_tid, status="succeeded", worker_id=worker_id, result=result_payload)
        return {"ticket_id": clean_tid, "status": "succeeded", "already_handed_off": False, **result_payload}


# ------------------------------------------------------------------ 外部真实成果采集桥 (Local Git Evidence)


def scan_local_git_evidence_candidates(
    store: ImmortalStore,
    profile_id: str,
    *,
    max_commits: int = 5,
    dimension: str = "lingli",
) -> dict[str, Any]:
    """Read recent local Git commits in workspace_root and record them honestly as
    unverified candidates (`agent_observed_candidate`, score_delta=0) awaiting user confirmation.
    """
    import subprocess

    store.require_active_profile(profile_id)
    limit = max(1, min(10, int(max_commits)))
    if dimension not in {d["key"] for d in DIMENSIONS}:
        dimension = "lingli"

    try:
        proc = subprocess.run(
            ["git", "log", f"-n{limit}", "--pretty=format:%H|%s|%aI"],
            cwd=str(store.workspace_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
        )
    except Exception as exc:
        return {
            "available": False,
            "scanned_count": 0,
            "candidates": [],
            "honesty_note": f"本地 Git 扫描不可用：{type(exc).__name__}",
        }

    if proc.returncode != 0 or not proc.stdout.strip():
        return {
            "available": False,
            "scanned_count": 0,
            "candidates": [],
            "honesty_note": "当前目录未检测到可用 Git 提交历史。",
        }

    recorded: list[dict[str, Any]] = []
    for line in proc.stdout.strip().splitlines():
        parts = line.split("|", 2)
        if len(parts) < 2:
            continue
        sha = parts[0].strip()
        subject = parts[1].strip()[:120]
        if not sha or not subject:
            continue
        idem_key = f"git-candidate:{profile_id}:{sha[:16]}"
        res = store.record_growth_event(
            profile_id=profile_id,
            idempotency_key=idem_key,
            actor_kind="agent",
            event_type="agent_observed_candidate",
            source_type="external_tool",
            source_ref=f"git:commit:{sha[:12]}",
            dimension=dimension,
            evidence_ref=f"git:{sha}",
            authorization_ref=f"candidate_scan:{profile_id}",
            verification_status="candidate_unverified",
            reason=f"Git 提交候选实证：{subject}",
        )
        recorded.append({"commit_sha": sha, "subject": subject, "deduplicated": res["deduplicated"], "event": res["event"]})

    return {
        "available": True,
        "scanned_count": len(recorded),
        "candidates": recorded,
        "honesty_note": "Git 提交已作为未核验候选（0 分）入库，需用户主动确认属于本人真实成果后才计入正式成长值。",
    }


def confirm_external_evidence_candidate(
    store: ImmortalStore,
    profile_id: str,
    *,
    candidate_event_id: str,
    dimension: str | None = None,
) -> dict[str, Any]:
    """Promote a profile-owned `candidate_unverified` event into an idempotent `external_verified` (+25) growth event."""
    from muse.immortal_store import ImmortalAccessError

    store.require_active_profile(profile_id)
    clean_eid = str(candidate_event_id or "").strip()
    events = store.list_growth_events(profile_id, limit=200, include_revoked=False)
    cand = next((e for e in events if e["event_id"] == clean_eid), None)
    if cand is None:
        raise ImmortalAccessError(f"candidate event {clean_eid} not accessible for profile {profile_id}")
    if cand["verification_status"] != "candidate_unverified":
        raise ImmortalStoreError(f"event {clean_eid} is not a candidate_unverified event")

    target_dim = dimension if (dimension and dimension in {d["key"] for d in DIMENSIONS}) else cand["dimension"]
    idem_key = f"external-confirmed:{profile_id}:{cand['evidence_ref'] or clean_eid}"
    return store.record_growth_event(
        profile_id=profile_id,
        idempotency_key=idem_key,
        actor_kind="user",
        event_type="external_verified",
        source_type="external_tool",
        source_ref=cand["source_ref"],
        dimension=target_dim,
        evidence_ref=cand["evidence_ref"] or clean_eid,
        authorization_ref=f"user_confirmed_candidate:{clean_eid}",
        verification_status="external_verified",
        reason=(
            "用户确认外部实证："
            + cand["reason"].replace("Git 提交候选实证：", "").replace("本地作品候选实证：", "")
        ),
    )


# ------------------------------------------------------------------ 非 Git 本地作品文件实证扫描 & 渡劫成就报告

_ARTIFACT_ALLOWED_EXTS = {
    ".md", ".txt", ".py", ".ts", ".js", ".svelte", ".html", ".css",
    ".json", ".yaml", ".yml", ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".mp4",
}
_ARTIFACT_SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache",
    ".pytest_cache", "dist", "build", ".svelte-kit", "immortal_chronicles", "immortal_reports",
}


def scan_local_artifact_candidates(
    store: ImmortalStore,
    profile_id: str,
    *,
    subdir: str = "docs",
    max_files: int = 6,
    dimension: str = "linggan",
) -> dict[str, Any]:
    """Read-only scan of recently modified local work files inside workspace_root (path-traversal guarded).

    Records each file as `agent_observed_candidate` (`candidate_unverified`, score_delta=0) with real SHA-256
    so non-coding paths (writing, notes, images, designs) also have verifiable evidence after user confirmation.
    """
    store.require_active_profile(profile_id)
    limit = max(1, min(12, int(max_files)))
    if dimension not in {d["key"] for d in DIMENSIONS}:
        dimension = "linggan"

    ws_root = store.workspace_root.resolve()
    clean_sub = str(subdir or "").strip().lstrip("/\\")
    target_dir = (ws_root / clean_sub).resolve() if clean_sub else ws_root
    try:
        target_dir.relative_to(ws_root)
    except ValueError as exc:
        raise ImmortalStoreError("subdir must stay strictly within workspace_root") from exc

    if not target_dir.exists() or not target_dir.is_dir():
        return {
            "available": False,
            "subdir": clean_sub or ".",
            "scanned_count": 0,
            "candidates": [],
            "honesty_note": f"目录 {clean_sub or '.'} 不存在，未扫描到作品文件。",
        }

    found_files: list[tuple[float, Path]] = []
    for item in target_dir.rglob("*"):
        if len(found_files) >= 200:
            break
        if any(part in _ARTIFACT_SKIP_DIRS for part in item.parts):
            continue
        if not item.is_file():
            continue
        if item.suffix.lower() not in _ARTIFACT_ALLOWED_EXTS:
            continue
        try:
            st = item.stat()
            if st.st_size <= 0 or st.st_size > 20 * 1024 * 1024:
                continue
            found_files.append((st.st_mtime, item))
        except OSError:
            continue

    found_files.sort(key=lambda pair: pair[0], reverse=True)
    recorded: list[dict[str, Any]] = []
    for _mtime, fpath in found_files[:limit]:
        try:
            raw = fpath.read_bytes()
        except OSError:
            continue
        sha = hashlib.sha256(raw).hexdigest()
        rel = fpath.resolve().relative_to(ws_root).as_posix()
        idem_key = f"artifact-candidate:{profile_id}:{sha[:16]}"
        res = store.record_growth_event(
            profile_id=profile_id,
            idempotency_key=idem_key,
            actor_kind="agent",
            event_type="agent_observed_candidate",
            source_type="external_tool",
            source_ref=f"file:{rel}",
            dimension=dimension,
            evidence_ref=f"sha256:{sha[:16]}:{rel}",
            authorization_ref=f"artifact_scan:{profile_id}",
            verification_status="candidate_unverified",
            reason=f"本地作品候选实证：{rel} ({len(raw)} bytes)",
        )
        recorded.append(
            {
                "relative_path": rel,
                "size_bytes": len(raw),
                "sha256": sha,
                "deduplicated": res["deduplicated"],
                "event": res["event"],
            }
        )

    return {
        "available": True,
        "subdir": clean_sub or ".",
        "scanned_count": len(recorded),
        "candidates": recorded,
        "honesty_note": "本地作品文件已计算真实 SHA-256 并以未核验候选（0 分）入库，需用户主动确认属于本人成果后才计入正式成长值。",
    }


def generate_growth_portfolio_report(
    store: ImmortalStore,
    profile_id: str,
) -> dict[str, Any]:
    """Generate an honest Breakthrough Achievement Card & Markdown Growth Portfolio Report (渡劫成就卡与成长报告).

    Separates verified real growth from unverified candidates and simulations; never fabricates metrics.
    """
    profile = store.require_active_profile(profile_id)
    growth = store.recompute_growth(profile_id)
    weekly = store.build_weekly_summary(profile_id)
    goals = store.list_goals(profile_id)
    events = store.list_growth_events(profile_id, limit=100, include_revoked=False)

    verified_events = [
        e for e in events
        if e["verification_status"] in {"user_confirmed", "external_verified"} and e["score_delta"] > 0
    ]
    unverified_candidates = [e for e in events if e["verification_status"] == "candidate_unverified"]
    sim_events = [e for e in events if e["source_type"] == "simulation"]
    active_goals = [g for g in goals if g["status"] == "active"]
    completed_goals = [g for g in goals if g["status"] == "completed"]

    now_iso = datetime.now(timezone.utc).isoformat()
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    realm_title = growth["realm"]["name"]
    total_score = int(growth["total_score"])

    md_lines = [
        "# 万道纪元 · 渡劫成就卡与成长报告",
        "",
        f"- **道号**：{profile['nickname']}",
        f"- **当前境界**：{realm_title}（真实核验总修为 {total_score}）",
        f"- **生成时间**：{now_iso}",
        f"- **规则版本**：{growth['rule_version']}",
        "",
        "## 一、六维基础成长（仅计真实核验事件）",
        "",
        "| 维度 | 现实映射 | 当前修为 | 近7日增量 | 核验事件数 |",
        "|---|---|---:|---:|---:|",
    ]
    for dim in growth["dimensions"]:
        w_delta = int(weekly["dimension_deltas"].get(dim["key"], 0))
        md_lines.append(
            f"| {dim['name']} | {dim['theme']} | {dim['score']} | +{w_delta} | {dim['event_count']} |"
        )

    md_lines.extend([
        "",
        "## 二、道心与目标进展",
        "",
        f"- **进行中目标**：{len(active_goals)} 项",
        f"- **已完成目标**：{len(completed_goals)} 项",
        f"- **近 7 日核验完成**：{weekly['completed_count']} 项（休整/延期 {weekly['rest_or_decline_count']} 次，零扣分）",
        f"- **下一境界提示**：{weekly['next_breakthrough']}",
        "",
        "## 三、近期真实可核验成果（最多列出 10 条）",
        "",
    ])
    if verified_events:
        for ev in verified_events[:10]:
            md_lines.append(
                f"- `+{ev['score_delta']}` [{ev['verification_status']}] {ev['reason']} "
                f"（证据：`{ev['evidence_ref'] or ev['source_ref']}`）"
            )
    else:
        md_lines.append("- 暂无已核验成果记录，完成首个每日天命或确认外部实证后将自动收录。")

    md_lines.extend([
        "",
        "## 四、诚实边界说明",
        "",
        f"- 未核验候选事件（0 分，未计入境界）：{len(unverified_candidates)} 条",
        f"- 天道模拟推演记录（0 分，与真实成长严格隔离）：{len(sim_events)} 条",
        "- 本报告仅基于本地 SQLite 成长账本实时重算生成，不虚构任何指标或视频交付。",
        "",
    ])

    markdown = "\n".join(md_lines)
    out_dir = store.workspace_root / "immortal_reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    report_file = out_dir / f"{profile_id}_growth_report_{ts_slug}.md"
    raw = markdown.encode("utf-8")
    report_file.write_bytes(raw)
    sha256 = hashlib.sha256(raw).hexdigest()
    rel_path = report_file.relative_to(store.workspace_root).as_posix()

    return {
        "card": {
            "nickname": profile["nickname"],
            "realm_title": realm_title,
            "total_score": total_score,
            "weekly_score_delta": int(weekly["weekly_score_delta"]),
            "verified_events_count": len(verified_events),
            "active_goals_count": len(active_goals),
            "completed_goals_count": len(completed_goals),
            "unverified_candidates_count": len(unverified_candidates),
            "simulation_events_count": len(sim_events),
            "next_breakthrough": weekly["next_breakthrough"],
            "generated_at": now_iso,
            "dimensions": [
                {"key": d["key"], "name": d["name"], "score": d["score"]}
                for d in growth["dimensions"]
            ],
        },
        "report_path": rel_path,
        "report_sha256": sha256,
        "markdown": markdown,
    }
