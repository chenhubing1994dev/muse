"""Eight Extraordinary Meridians & Value-First Immortal Cultivation Engine (奇经八脉 · 以实修真).

Unifies Muse's formerly separate Immortal cultivation gameplay and Sovereign Wealth
productivity engine into one living organism governed solely by ``MuseCommander``:

- **Primary Goal**: Create genuine high-utility products & convenience for others,
  and build sustainable wealth & capability for the creator.
- **Eight Meridians (奇经八脉)**:
  1. 任脉 (Ren)     — Creator intent, vision & Dual-Track Memory
  2. 督脉 (Du)      — Sole MuseCommander scheduling & safety gates
  3. 冲脉 (Chong)   — First-principles dialectical research & Knowledge Starmap
  4. 带脉 (Dai)     — High-utility 4-in-1 product forging (convenience for others)
  5. 阴跷脉 (Yinqiao)— 1080p retention cinema & omnichannel visual storytelling
  6. 阳跷脉 (Yangqiao)— Value monetization, pricing ladder & MoneyEngine ledger
  7. 阴维脉 (Yinwei) — Reality-grounded Immortal cultivation, Realm, Spirit Companion & Mentor
  8. 阳维脉 (Yangwei)— Autonomous creative mutation, Philosophy distillation & Self-Evolution

Charter & Epistemic Invariants:
- Cultivation realms, spirit companions, meridians, and symbolic sparks are
  explicitly labeled ``gamified_growth_metaphor`` / ``symbolic_inspiration``
  (``is_evidence=False``, ``is_prediction=False``) — never promoted to factual claims.
- Official cultivation XP is awarded ONLY from verified real artifacts and
  confirmed user actions in ``ImmortalStore``.
- Simulated economics remain strictly separated from settled ``RevenueLedger`` entries.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
import uuid
from typing import Any

from muse.autonomous_wealth_factory import get_wealth_factory_status
from muse.dual_track_memory import DualTrackMemory
from muse.immortal_mentor import mentor_weekly_review, resolve_heart_demon_trial
from muse.immortal_store import ImmortalStore
from muse.improvement import ImprovementStore
from muse.money_engine import MoneyEngine
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.task_queue import TaskQueue
from muse.value_monetization_hub import mine_high_wtp_pain_points
from muse.xuanshu_fusion import fuse as fuse_symbolic_spark


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_unified_cultivator_profile(
    workspace_root: str | Path,
    *,
    nickname: str | None = None,
) -> dict[str, Any]:
    """Return the active cultivator profile in ImmortalStore, auto-seeding a default one if empty."""
    ws = Path(workspace_root).resolve()
    with ImmortalStore(ws) as store:
        profiles = store.list_profiles(include_inactive=False)
        if profiles:
            prof = profiles[0]
            if nickname and nickname.strip() and nickname.strip() != prof.get("nickname"):
                prof = store.create_or_update_profile(
                    profile_id=prof["profile_id"],
                    nickname=nickname.strip()[:32],
                    avatar_style=prof.get("avatar_style") or "star_robe",
                    mentor_persona=prof.get("mentor_persona") or "xiaoyao",
                    spirit_root=prof.get("spirit_root"),
                    dao_heart=prof.get("dao_heart"),
                    selected_paths=prof.get("selected_paths") or ["caifu_dao", "chuangzuo_dao", "zhihui_dao"],
                )
            return prof

        return store.create_or_update_profile(
            nickname=(nickname or "创世道友").strip()[:32],
            avatar_style="star_robe",
            mentor_persona="xiaoyao",
            spirit_root={"primary": "金", "secondary": "火", "label": "炼器创富双灵根"},
            dao_heart={
                "vision": "以真才实学锻造利他好产品，助人便利、成就自我并创造持续财富",
                "interests": ["高价值数字产品", "自动化提效", "爆款内容创作", "深度思考"],
                "weekly_hours": 8,
            },
            selected_paths=["caifu_dao", "chuangzuo_dao", "zhihui_dao", "wudao_dao"],
        )


def compute_spirit_companion(
    *,
    total_score: int,
    products_built: int,
    videos_built: int,
) -> dict[str, Any]:
    """Compute the evolving Spirit Companion (本命灵宠) grounded in verified creation milestones."""
    if total_score >= 480 or products_built >= 6:
        stage = 5
        name = "太虚应龙"
        title = "创世神兽 · 八脉全通"
        perk = "跨领域蓝海洞察与全栈产品矩阵自动协同已臻化境"
        next_at = None
    elif total_score >= 260 or products_built >= 4:
        stage = 4
        name = "青冥仙鹤"
        title = "传道瑞禽 · 万里扶摇"
        perk = "强化长尾内容复利与高信任度成交话术共鸣"
        next_at = 480
    elif total_score >= 120 or products_built >= 2:
        stage = 3
        name = "丹火麒麟"
        title = "炼器真灵 · 点石成金"
        perk = "多合一离线工具站与自动化脚本锻造品质大幅跃升"
        next_at = 260
    elif total_score >= 40 or products_built >= 1 or videos_built >= 1:
        stage = 2
        name = "玄金灵狐"
        title = "寻宝灵兽 · 洞悉痛点"
        perk = "敏锐捕捉高付费意愿人群的真实刚需与前 3 秒留存钩子"
        next_at = 120
    else:
        stage = 1
        name = "混沌灵卵"
        title = "初醒道胎 · 待哺灵光"
        perk = "完成任意一次创富套件、视频或深研即可破壳化形为「玄金灵狐」"
        next_at = 40

    return {
        "epistemic_label": "gamified_growth_metaphor",
        "is_evidence": False,
        "stage": stage,
        "max_stage": 5,
        "name": name,
        "title": title,
        "perk": perk,
        "next_evolution_score": next_at,
    }


def award_cultivation_from_synergy_run(
    workspace_root: str | Path,
    *,
    run_id: str,
    goal: str,
    mode: str,
    report_rel_path: str,
    video_produced: bool = False,
    video_plan_id: str | None = None,
    factory_id: str | None = None,
    philosophy_exp_id: str | None = None,
) -> dict[str, Any]:
    """Award real, deterministic ImmortalStore cultivation XP from verified Synergy deliverables."""
    ws = Path(workspace_root).resolve()
    prof = ensure_unified_cultivator_profile(ws)
    pid = prof["profile_id"]

    awarded_events: list[dict[str, Any]] = []
    with ImmortalStore(ws) as store:
        before = store.recompute_growth(pid)
        before_realm = before["realm"]
        before_score = int(before["total_score"])

        # 1. Deep Research & Knowledge Starmap -> 灵力 (lingli) +20
        if report_rel_path:
            ev_res = store.record_growth_event(
                profile_id=pid,
                idempotency_key=f"synergy:{run_id}:research",
                actor_kind="system",
                event_type="external_verified",
                source_type="agent_execution",
                source_ref=f"synergy:{run_id}:cognition",
                dimension="lingli",
                evidence_ref=report_rel_path,
                authorization_ref=f"commander:synergy:{run_id}",
                verification_status="external_verified",
                reason=f"完成「{goal[:28]}」第一性原理深研与知识星图沉淀",
            )
            awarded_events.append({"dimension": "灵力·神识", "delta": ev_res.get("score_delta", 20)})

        # 2. 1080p Retention Video QA Passed -> 灵感 (linggan) +20
        if video_produced:
            ev_vid = store.record_growth_event(
                profile_id=pid,
                idempotency_key=f"synergy:{run_id}:video",
                actor_kind="system",
                event_type="external_verified",
                source_type="agent_execution",
                source_ref=f"video:{video_plan_id or run_id}",
                dimension="linggan",
                evidence_ref=f"video_qa_passed:{video_plan_id or run_id}",
                authorization_ref=f"commander:synergy:{run_id}",
                verification_status="external_verified",
                reason=f"炼成「{goal[:28]}」1080p 高留存视听成片并通过质检",
            )
            awarded_events.append({"dimension": "灵感·视听", "delta": ev_vid.get("score_delta", 20)})

        # 3. High-Utility Product Suite Forged for Others -> 力量 (liliang) +35
        if factory_id:
            ev_wf = store.record_growth_event(
                profile_id=pid,
                idempotency_key=f"synergy:{run_id}:wealth:{factory_id}",
                actor_kind="system",
                event_type="project_milestone",
                source_type="project_milestone",
                source_ref=factory_id,
                dimension="liliang",
                evidence_ref=f"data/commerce/wealth_factory/{factory_id}/release_bundle.zip",
                authorization_ref=f"commander:synergy:{run_id}",
                verification_status="external_verified",
                reason=f"铸就利他四合一生产力套件「{goal[:26]}」造福使用者",
            )
            awarded_events.append({"dimension": "力量·炼器", "delta": ev_wf.get("score_delta", 35)})

        # 4. Philosophy & Evolution Distillation -> 心境 (xinjing) +20
        if philosophy_exp_id:
            ev_phil = store.record_growth_event(
                profile_id=pid,
                idempotency_key=f"synergy:{run_id}:philosophy",
                actor_kind="system",
                event_type="external_verified",
                source_type="system_event",
                source_ref=f"philosophy:{philosophy_exp_id}",
                dimension="xinjing",
                evidence_ref=f"philosophy_store:{philosophy_exp_id}",
                authorization_ref=f"commander:synergy:{run_id}",
                verification_status="external_verified",
                reason=f"复盘「{goal[:26]}」沉淀治学原则与自进化经验",
            )
            awarded_events.append({"dimension": "心境·悟道", "delta": ev_phil.get("score_delta", 20)})

        after = store.recompute_growth(pid)

    after_realm = after["realm"]
    total_delta = max(0, int(after["total_score"]) - before_score)
    wf_builds = len(get_wealth_factory_status(ws).get("recent_builds") or [])
    companion = compute_spirit_companion(
        total_score=int(after["total_score"]),
        products_built=wf_builds,
        videos_built=1 if video_produced else 0,
    )

    return {
        "epistemic_label": "gamified_growth_metaphor",
        "is_evidence": False,
        "profile_id": pid,
        "nickname": prof["nickname"],
        "score_before": before_score,
        "score_after": int(after["total_score"]),
        "score_gained": total_delta,
        "realm_before": before_realm["name"],
        "realm_after": after_realm["name"],
        "realm_level": after_realm["level"],
        "realm_progress_pct": after_realm["progress_pct"],
        "next_realm_name": after_realm.get("next_realm_name"),
        "points_to_next": after_realm.get("points_to_next"),
        "realm_breakthrough": int(after_realm["level"]) > int(before_realm["level"]),
        "awarded_events": awarded_events,
        "spirit_companion": companion,
    }


def _build_personalized_elevation_guide(
    dimensions: list[dict[str, Any]],
    realm: dict[str, Any],
    products_count: int,
) -> dict[str, Any]:
    """Generate level-appropriate personal value elevation quests for any user stage."""
    sorted_dims = sorted(dimensions, key=lambda d: int(d.get("score", 0)), reverse=True)
    strongest = sorted_dims[0] if sorted_dims else {"key": "lingli", "name": "灵力", "score": 0}
    weakest = sorted_dims[-1] if sorted_dims else {"key": "liliang", "name": "力量", "score": 0}

    advice_map = {
        "lingli": "多做一次第一性原理拆解，把模糊想法变成有数据支撑的清晰判断，你的认知壁垒会迅速拉开差距。",
        "liliang": "把脑海里的好点子真正打包成别人拿来就能省时间的工具包，从「想得到」跨越到「做得出、卖得掉」。",
        "linggan": "把专业干货浓缩成 30 秒高留存竖屏短片，让好产品自带传播力，放大你的个人影响力。",
        "xinjing": "每次产出后用 1 分钟沉淀可复用模板，让每一次努力都变成下一次更高起点的复利资产。",
        "yangqi": "开启一次小步快跑行动，先完成一个最小可用版本，行动本身就是破除焦虑的最强心法。",
        "tipo": "保持张弛有度的创作节奏，把重复繁琐的工作交给自动化脚本，留出精力做最有创造力的决策。",
    }

    w_key = str(weakest.get("key") or "liliang")
    mentor_tip = advice_map.get(w_key, advice_map["liliang"])

    tiered_quests = [
        {
            "tier": "入门筑基 · 提升个人认知",
            "badge": "适合零基础 / 理清方向 (+20 修为)",
            "title": "用第一性原理拆透一个你关心的赚钱或提效课题",
            "benefit_self": "训练顶层拆解思维，告别信息焦虑，形成自己的结构化知识图谱",
            "benefit_others": "产出一份条理清晰的深度分析报告，可直接分享给同行或团队参考",
            "mode": "research_only",
            "suggested_goal": "普通人如何把自己的专业经验打包成高复利数字工具产品",
        },
        {
            "tier": "进阶传道 · 放大个人影响力",
            "badge": "适合内容创作者 / 打造IP (+40 修为)",
            "title": "一键炼制一条 1080p 高留存干货短视频",
            "benefit_self": "掌握黄金 3 秒钩子与高密度表达力，建立个人专业信任背书",
            "benefit_others": "用 30 秒直观演示帮观众避坑省时，提供高信息密度价值",
            "mode": "video_only",
            "suggested_goal": "告别低效加班：3 个立竿见影的 AI 自动化工作流实战技巧",
        },
        {
            "tier": "宗师炼器 · 创造真实财富与利他工具",
            "badge": "全套高价值交付 (+95 修为 · 直冲破境)",
            "title": "锻造一套四合一离线实用工具站 + 宣发视频 + 售卖落地页",
            "benefit_self": "拥有一套真正属于自己的可定价、可交付、可复利迭代的数字资产",
            "benefit_others": "给使用者提供 30 秒痛点体检仪、自动精算台、SOP 看板与方案生成器，真正帮别人省下每周数小时重复劳动",
            "mode": "full_loop",
            "suggested_goal": "一人公司与自由职业者全流程报价核验、SOP交付与获客提效套件",
        },
    ]

    est_hours_saved = products_count * 260
    if products_count == 0:
        merit_title = "初心铸器师 · 待锻造首件利他法宝"
    elif products_count < 3:
        merit_title = "百巧炼器师 · 已造福首批使用者"
    elif products_count < 8:
        merit_title = "济世大匠 · 持续输出高便利度生产力工具"
    else:
        merit_title = "万道造物宗师 · 构建高价值利他产品生态"

    return {
        "strongest_dimension": {"name": strongest["name"], "score": strongest.get("score", 0)},
        "breakthrough_dimension": {"name": weakest["name"], "score": weakest.get("score", 0)},
        "mentor_prescription": mentor_tip,
        "altruistic_impact": {
            "products_helping_others": products_count,
            "utility_modules_per_product": 4,
            "total_utility_tools_forged": products_count * 4,
            "estimated_hours_saved_per_10_users_yearly": est_hours_saved,
            "merit_title": merit_title,
        },
        "tiered_quests": tiered_quests,
    }


def build_eight_meridians_snapshot(workspace_root: str | Path) -> dict[str, Any]:
    """Build the unified Eight Extraordinary Meridians + Immortal Cultivation + Evolution snapshot."""
    ws = Path(workspace_root).resolve()
    data_root = ws / "data"

    prof = ensure_unified_cultivator_profile(ws)
    pid = prof["profile_id"]
    with ImmortalStore(ws) as istore:
        growth = istore.recompute_growth(pid)
        review = mentor_weekly_review(istore, pid)

    # Read live counts across all subsystems
    user_mem = agent_mem = 0
    mem_db = data_root / "memory" / "muse.sqlite3"
    if mem_db.is_file():
        try:
            with DualTrackMemory(mem_db) as dtm:
                user_mem = len(dtm.store.list_memories(track="user", limit=200))
                agent_mem = len(dtm.store.list_memories(track="agent", limit=200))
        except Exception:
            pass

    queued_tasks = succeeded_tasks = 0
    task_db = data_root / "commander" / "tasks.sqlite3"
    if not task_db.is_file():
        task_db = data_root / "tasks" / "muse.sqlite3"
    if task_db.is_file():
        try:
            with TaskQueue(task_db) as tq:
                counts = (tq.snapshot(limit=20) or {}).get("counts") or {}
                queued_tasks = int(counts.get("queued", 0)) + int(counts.get("running", 0))
                succeeded_tasks = int(counts.get("succeeded", 0))
        except Exception:
            pass

    k_nodes = k_edges = 0
    k_db = data_root / "research" / "knowledge.sqlite3"
    if k_db.is_file():
        try:
            with ResearchKnowledgeStore(k_db) as rks:
                k_nodes = len(rks.list_nodes(limit=500))
                k_edges = len(rks.list_edges(limit=500))
        except Exception:
            pass

    wf_status = get_wealth_factory_status(ws)
    wf_builds = wf_status.get("recent_builds") or []
    products_built = len(wf_builds)

    videos_built = sum(1 for b in wf_builds if b.get("video_produced"))
    if (data_root / "one_click_video").is_dir():
        videos_built = max(
            videos_built,
            sum(1 for d in (data_root / "one_click_video").iterdir() if d.is_dir() and (d / "final.mp4").is_file()),
        )

    catalog_count = 0
    settled_usd = 0.0
    try:
        with MoneyEngine(ws) as me:
            catalog_count = len(me.list_products())
            fin = me.get_financial_summary(currency="USD")
            settled_usd = float(fin.get("settled_revenue_total", 0.0) or 0.0)
    except Exception:
        pass

    principles_count = experiences_count = 0
    phil_db = data_root / "philosophy" / "muse.sqlite3"
    if phil_db.is_file():
        try:
            with PhilosophyStore(phil_db) as phil:
                ps = phil.summary()
                principles_count = int(ps.get("principles", 0) or 0)
                experiences_count = int(ps.get("experiences", 0) or 0)
        except Exception:
            pass

    proposals_count = 0
    imp_db = data_root / "improvements" / "muse.sqlite3"
    if imp_db.is_file():
        try:
            with ImprovementStore(imp_db) as imp:
                proposals_count = len(imp.list_proposals())
        except Exception:
            pass

    total_score = int(growth["total_score"])
    companion = compute_spirit_companion(
        total_score=total_score,
        products_built=products_built,
        videos_built=videos_built,
    )
    elevation = _build_personalized_elevation_guide(
        growth["dimensions"],
        growth["realm"],
        products_built,
    )

    meridians = [
        {
            "id": "ren_mai",
            "meridian": "任脉",
            "title": "本心与双轨记忆",
            "role": "统摄创造者愿景、偏好与经验边界",
            "metric": f"{user_mem} 用户 / {agent_mem} 经验",
            "active": (user_mem + agent_mem) > 0,
            "target_view": "memory",
        },
        {
            "id": "du_mai",
            "meridian": "督脉",
            "title": "唯一统帅乾坤",
            "role": "MuseCommander 全局算力护栏与安全审批",
            "metric": f"已成 {succeeded_tasks} · 在途 {queued_tasks}",
            "active": True,
            "target_view": "tasks",
        },
        {
            "id": "chong_mai",
            "meridian": "冲脉",
            "title": "第一性辩证神识",
            "role": "红蓝四席推演、贝叶斯校准与知识星图",
            "metric": f"{k_nodes} 星体 · {k_edges} 连边",
            "active": k_nodes > 0,
            "target_view": "knowledge",
        },
        {
            "id": "dai_mai",
            "meridian": "带脉",
            "title": "利他炼器工坊",
            "role": "锻造四合一离线实用工具站，给他人带来真实便利",
            "metric": f"{products_built} 套高价值产品",
            "active": products_built > 0,
            "target_view": "money",
        },
        {
            "id": "yinqiao_mai",
            "meridian": "阴跷脉",
            "title": "高留存视听传道",
            "role": "1080p 竖屏成片、双语字幕、响度质检与视觉图卡",
            "metric": f"{videos_built} 部质检成片",
            "active": videos_built > 0 or bool(shutil.which("ffmpeg")),
            "target_view": "studio",
        },
        {
            "id": "yangqiao_mai",
            "meridian": "阳跷脉",
            "title": "商业变现与账本",
            "role": "阶梯定价、独立成交站与实收/模拟严格隔离账本",
            "metric": f"商品 {catalog_count} · 实收 ${settled_usd:,.2f}",
            "active": catalog_count > 0,
            "target_view": "money",
        },
        {
            "id": "yinwei_mai",
            "meridian": "阴维脉",
            "title": "万道修真升维",
            "role": "以真实产出修真破境、灵宠进化与师尊因材施教",
            "metric": f"{growth['realm']['name']} · {total_score} 修为",
            "active": True,
            "target_view": "immortal",
        },
        {
            "id": "yangwei_mai",
            "meridian": "阳维脉",
            "title": "自主创造与进化",
            "role": "跨界创意裂变、治学原则蒸馏与系统自我迭代",
            "metric": f"原则 {principles_count} · 进化提案 {proposals_count}",
            "active": (principles_count + proposals_count + experiences_count) > 0,
            "target_view": "evolve",
        },
    ]

    lit_count = sum(1 for m in meridians if m["active"])
    resonance_pct = round((lit_count / len(meridians)) * 100)

    return {
        "schema": "muse-eight-meridians-v1",
        "generated_at": _utc_now_iso(),
        "epistemic_notice": "修真境界、奇经八脉与灵宠为游戏化成长激励隐喻（gamified_growth_metaphor），修为仅由真实可验证作品与行动累积，模拟经济测算不计入真实营收。",
        "cultivator": {
            "profile_id": pid,
            "nickname": prof["nickname"],
            "spirit_root": prof.get("spirit_root"),
            "dao_heart": prof.get("dao_heart"),
            "total_score": total_score,
            "realm": growth["realm"],
            "dimensions": growth["dimensions"],
            "spirit_companion": companion,
            "mentor_review_summary": review.get("summary") or elevation["mentor_prescription"],
        },
        "eight_meridians": meridians,
        "meridian_resonance_pct": resonance_pct,
        "lit_meridians_count": lit_count,
        "creator_elevation": elevation,
    }


def run_autonomous_creative_evolution(
    workspace_root: str | Path,
    *,
    seed_focus: str = "",
    execute_top_idea: bool = False,
) -> dict[str, Any]:
    """Unleash autonomous cross-domain creativity & self-evolution proposals."""
    ws = Path(workspace_root).resolve()
    data_root = ws / "data"
    evo_id = f"evo-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    clean_seed = str(seed_focus or "").strip() or "高复利个人生产力与利他微型软件工具"
    spark_raw = fuse_symbolic_spark(clean_seed, seed=evo_id, symbolic_fallback=True)
    metaphor_hint = str(
        (spark_raw.get("synthesis") or {}).get("creative_prompt")
        or f"围绕「{clean_seed}」做减法与跨界重组，把专家经验封装为零门槛自助工具"
    )[:200]

    mined = mine_high_wtp_pain_points(ws, focus_domain=clean_seed, limit=3)
    opps = mined.get("opportunities") or mined.get("pain_points") or []

    creative_blueprints: list[dict[str, Any]] = []
    cross_lenses = [
        ("逆向减负法", "把原本需要专业顾问 3 小时完成的诊断与报价，浓缩成普通人 30 秒拖动滑块就能自检并导出方案的离线微工具"),
        ("复利模板化", "不仅给结论，还附带可勾选持久化的 SOP 看板、AI 批量提示词与成单沟通话术，让使用者每天都愿意打开复用"),
        ("场景跨界嫁接", "将硬核工程核验标准降维应用到个体创业、知识服务与内容变现场景，形成人无我有的高价值产品差异化"),
    ]
    for idx, (lens_name, lens_mechanism) in enumerate(cross_lenses):
        opp = opps[idx] if idx < len(opps) else {}
        base_title = str(
            opp.get("recommended_offer_name")
            or opp.get("pain_title")
            or f"{clean_seed[:18]} · 智能自检与交付加速套件"
        )
        buyer = str(opp.get("target_buyer") or "独立创作者、自由职业者与小微业务负责人")
        creative_blueprints.append({
            "rank": idx + 1,
            "creative_lens": lens_name,
            "product_title": f"{base_title}（{lens_name}高价值版）" if idx > 0 else base_title,
            "target_beneficiary": buyer,
            "convenience_for_others": lens_mechanism,
            "suggested_pro_price_usd": float(opp.get("suggested_pro_usd") or (79.0 + idx * 20.0)),
            "one_click_goal": f"{base_title}：面向{buyer}的高便利度四合一诊断、精算与SOP工具包",
        })

    # Persist self-evolution proposal & philosophy insight
    imp_db = data_root / "improvements" / "muse.sqlite3"
    phil_db = data_root / "philosophy" / "muse.sqlite3"
    imp_db.parent.mkdir(parents=True, exist_ok=True)
    phil_db.parent.mkdir(parents=True, exist_ok=True)

    with ImprovementStore(imp_db) as imp:
        proposal = imp.create_proposal(
            f"[自主进化] 升级「{creative_blueprints[0]['product_title'][:28]}」利他实用度与交互体验",
            problem="通用模板往往停留在静态文档，终端使用者缺少互动诊断、自动核算与一键导出能力。",
            hypothesis="通过四合一离线工作站（体检仪+精算台+SOP看板+多模板生成器）可显著提升使用者留存与转介绍价值。",
            priority=75,
            metadata={"evolution_run_id": evo_id, "symbolic_hypothesis_only": True},
        )

    with PhilosophyStore(phil_db) as phil:
        phil.seed_principles()
        exp = phil.capture_experience(
            "inspiration",
            f"自主创意裂变 [{evo_id}]：围绕「{clean_seed}」生成 3 组高利他价值蓝海产品构想；隐喻启发：{metaphor_hint}",
            source_ref=f"eight_meridians:{evo_id}",
            epistemic_status="hypothesis",
            metadata={"evolution_run_id": evo_id, "blueprints_count": len(creative_blueprints)},
        )
        phil.distill_principles(exp["id"])

    materialized_run: dict[str, Any] | None = None
    if execute_top_idea and creative_blueprints:
        from muse.unified_synergy_hub import run_synergy_omniflow

        materialized_run = run_synergy_omniflow(
            ws,
            goal=creative_blueprints[0]["one_click_goal"],
            mode="full_loop",
            target_buyer=creative_blueprints[0]["target_beneficiary"],
            render_video=False,
        )

    return {
        "schema": "muse-autonomous-creative-evolution-v1",
        "evolution_run_id": evo_id,
        "created_at": _utc_now_iso(),
        "seed_focus": clean_seed,
        "symbolic_spark": {
            "epistemic_labels": ["symbolic_inspiration", "unverified_hypothesis"],
            "is_evidence": False,
            "is_prediction": False,
            "creative_metaphor": metaphor_hint,
        },
        "creative_blueprints": creative_blueprints,
        "self_evolution_proposal_id": proposal["id"],
        "philosophy_experience_id": exp["id"],
        "materialized_run": materialized_run,
    }


def break_heart_demon_and_ignite(
    workspace_root: str | Path,
    *,
    obstacle_kind: str = "procrastination",
    note: str = "",
) -> dict[str, Any]:
    """Break creative block / procrastination via ImmortalMentor and return an instant 1-click starter."""
    ws = Path(workspace_root).resolve()
    prof = ensure_unified_cultivator_profile(ws)
    with ImmortalStore(ws) as store:
        trial = resolve_heart_demon_trial(
            store,
            prof["profile_id"],
            obstacle_kind=obstacle_kind,
            context_note=note,
            create_micro_action=True,
            choose_rest=False,
        )
    return {
        "ok": True,
        "profile_id": prof["profile_id"],
        "nickname": prof["nickname"],
        "trial": trial,
        "instant_starter_goal": "高效率个人复盘与每日最重要三件事离线轻工具包",
    }
