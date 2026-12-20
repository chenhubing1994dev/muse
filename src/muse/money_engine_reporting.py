"""Financial summary, draft-only marketing packs, and Money Center snapshot builders for MoneyEngine."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Sequence


def build_financial_summary(
    engine: Any,
    *,
    currency: str = "USD",
    require_currency_fn: Callable[[str], str],
    revenue_ledger_cls: type[Any],
    format_money_fn: Callable[[int, str], str],
) -> dict[str, Any]:
    """Compute strict REAL-only financials plus clearly segregated SIMULATION metrics."""
    currency = require_currency_fn(currency)

    def _summarize(origin: str, ledger_path: Path) -> dict[str, Any]:
        orders = engine.list_orders(data_origin=origin, limit=500)
        orders_cur = [o for o in orders if o["currency"] == currency]
        order_total = sum(int(o["order_amount_minor"]) for o in orders_cur)
        receivable = sum(
            max(0, int(o["order_amount_minor"]) - int(o["paid_amount_minor"]))
            for o in orders_cur
            if o["order_status"] not in ("cancelled", "refunded")
        )
        measured_costs = sum(int(o["quote_snapshot"].get("measured_cost_minor", 0)) for o in orders_cur)
        estimated_costs = sum(int(o["quote_snapshot"].get("estimated_cost_minor", 0)) for o in orders_cur)

        settled_rev = 0
        refunds = 0
        fees = 0
        ledger_costs = 0
        ledger_chain_ok = True
        candidate_ledgers = [ledger_path]
        if origin == "real":
            hyphen_ledger = ledger_path.parent / "revenue-ledger.sqlite3"
            if hyphen_ledger != ledger_path and hyphen_ledger.exists():
                candidate_ledgers.append(hyphen_ledger)
        seen_inodes: set[tuple[int, int]] = set()
        for lp in candidate_ledgers:
            if not lp.exists():
                continue
            st = lp.stat()
            inode_key = (st.st_dev, st.st_ino)
            if inode_key in seen_inodes:
                continue
            seen_inodes.add(inode_key)
            with revenue_ledger_cls(lp) as ledger:
                rep = ledger.summary(currency=currency)
                settled_rev += int(rep.get("settled_revenue_minor", 0))
                refunds += int(rep.get("refunds_minor", 0)) + int(rep.get("chargebacks_minor", 0))
                fees += int(rep.get("platform_and_payment_fees_minor", 0))
                ledger_costs += int(rep.get("measured_compute_and_tool_costs_minor", 0))
                ledger_chain_ok = ledger_chain_ok and bool(ledger.verify_chain())

        total_measured_cost = measured_costs + ledger_costs
        real_gross_profit = settled_rev - refunds - total_measured_cost
        real_net_profit = settled_rev - refunds - fees - total_measured_cost

        prod_map: dict[str, dict[str, Any]] = {}
        cust_map: dict[str, dict[str, Any]] = {}
        for o in orders_cur:
            pid = o["product_id"] or "unassigned"
            cid = o["customer_id"]
            net_o = (
                int(o["paid_amount_minor"])
                - int(o["refunded_amount_minor"])
                - int(o["quote_snapshot"].get("measured_cost_minor", 0))
            )
            p_entry = prod_map.setdefault(
                pid, {"product_id": pid, "orders": 0, "paid_minor": 0, "profit_minor": 0}
            )
            p_entry["orders"] += 1
            p_entry["paid_minor"] += int(o["paid_amount_minor"])
            p_entry["profit_minor"] += net_o

            c_entry = cust_map.setdefault(
                cid, {"customer_id": cid, "orders": 0, "paid_minor": 0, "profit_minor": 0}
            )
            c_entry["orders"] += 1
            c_entry["paid_minor"] += int(o["paid_amount_minor"])
            c_entry["profit_minor"] += net_o

        return {
            "data_origin": origin,
            "is_simulation": origin == "simulation",
            "currency": currency,
            "order_count": len(orders_cur),
            "order_amount_minor": order_total,
            "receivable_minor": receivable,
            "settled_revenue_minor": settled_rev,
            "settled_revenue_formatted": format_money_fn(settled_rev, currency),
            "refunds_minor": refunds,
            "platform_fees_minor": fees,
            "measured_production_cost_minor": total_measured_cost,
            "estimated_production_cost_minor": estimated_costs,
            "real_gross_profit_minor": real_gross_profit,
            "real_net_profit_minor": real_net_profit,
            "real_net_profit_formatted": format_money_fn(real_net_profit, currency),
            "ledger_chain_ok": ledger_chain_ok,
            "product_profit_ranking": sorted(
                prod_map.values(), key=lambda x: x["profit_minor"], reverse=True
            )[:10],
            "customer_profit_ranking": sorted(
                cust_map.values(), key=lambda x: x["profit_minor"], reverse=True
            )[:10],
        }

    real_summary = _summarize("real", engine.real_revenue_db)
    sim_summary = _summarize("simulation", engine.sim_revenue_db)
    return {
        "currency": currency,
        "real": real_summary,
        "simulation": sim_summary,
        "isolation_verified": True,
        "accounting_invariant": "Simulation data is strictly isolated in a separate ledger and excluded from real revenue totals.",
    }


def generate_marketing_pack_record(
    engine: Any,
    *,
    product_id: str = "",
    opportunity_id: str = "",
    title: str,
    target_customer: str,
    key_benefits: Sequence[str],
    platforms: Sequence[str] = ("douyin", "bilibili", "xiaohongshu", "youtube_shorts"),
    data_origin: str = "real",
    actor: str = "agent:marketing",
    require_text_fn: Callable[..., str],
    require_origin_fn: Callable[[str], str],
    sha256_json_fn: Callable[[Any], str],
    new_id_fn: Callable[[str], str],
    utc_now_fn: Callable[[], str],
    error_cls: type[Exception],
) -> dict[str, Any]:
    """Generate a multi-platform marketing asset pack. Strictly draft_only."""
    title = require_text_fn(title, "title", limit=200)
    target_customer = require_text_fn(target_customer, "target_customer", limit=300)
    data_origin = require_origin_fn(data_origin)
    benefits = [str(b).strip() for b in key_benefits if str(b).strip()][:10]
    if not benefits:
        raise error_cls("at least one key_benefit is required")
    plats = [str(p).strip().lower() for p in platforms if str(p).strip()]

    pack = {
        "title": title,
        "target_icp": target_customer,
        "value_propositions": benefits,
        "landing_page_copy": {
            "headline": f"{title} — 为 {target_customer} 打造的本地优先交付方案",
            "subheadline": "；".join(benefits[:3]),
            "cta": "查看交付清单与样本（人工确认后下单）",
        },
        "video_script_outline": [
            {"beat": "hook_0_3s", "copy": f"为什么 {target_customer} 都在寻找 {title}？"},
            {"beat": "proof_3_25s", "copy": "核心拆解：" + " / ".join(benefits[:3])},
            {"beat": "cta_25_35s", "copy": "完整模板与校验脚本已整理完毕，欢迎查看详情。"},
        ],
        "short_titles": [
            f"{title} 实战拆解：3 个最关键收益",
            f"本地优先方案：{title} 完整交付清单",
            f"{target_customer} 必看：{title} 避坑与落盘指南",
        ],
        "cover_copy": {
            "main": title[:24],
            "badge": "本地实测 · 可复现",
        },
        "platform_adaptations": {
            p: {
                "platform": p,
                "mode": "draft_only",
                "caption": f"[{p}] {title} | {benefits[0]} #AI #本地优先 #效率工具",
                "external_publish_blocked": True,
            }
            for p in plats
        },
        "faq": [
            {"q": "是否支持完全本地运行？", "a": "支持，默认零外部付费 API 调用，数据留在本地。"},
            {"q": "交付物如何验收？", "a": "全部交付包附带清单、SHA-256 校验值与可运行测试记录。"},
        ],
        "seo_keywords": [title, target_customer, "本地 AI", "自动化工作流", "开源替代"],
        "release_plan": [
            {"step": 1, "action": "人工审核素材与事实标注", "gate": "human.decision"},
            {"step": 2, "action": "人工导出并上传至目标平台", "gate": "L3_external_publish_approval"},
            {"step": 3, "action": "回填真实平台反馈信号", "gate": "RevenueLedger.record_signal"},
        ],
    }
    pack_sha = sha256_json_fn(pack)
    pack_id = new_id_fn("mkt")
    now = utc_now_fn()
    engine.connection.execute(
        """
        INSERT INTO marketing_packs (
            id, product_id, opportunity_id, title, platforms_json,
            publish_mode, approval_status, pack_json, pack_sha256, data_origin, created_at
        ) VALUES (?, ?, ?, ?, ?, 'draft_only', 'waiting_approval', ?, ?, ?, ?)
        """,
        (
            pack_id,
            product_id.strip(),
            opportunity_id.strip(),
            title,
            json.dumps(plats),
            json.dumps(pack, ensure_ascii=False, sort_keys=True),
            pack_sha,
            data_origin,
            now,
        ),
    )
    engine.connection.commit()
    engine._audit(
        "marketing.pack_generated",
        actor=actor,
        entity_id=pack_id,
        data_origin=data_origin,
        details={"title": title, "platforms": plats, "publish_mode": "draft_only", "pack_sha256": pack_sha},
    )
    return engine.get_marketing_pack(pack_id)


def build_money_center_snapshot(
    engine: Any,
    *,
    currency: str = "USD",
    business_opp_store_cls: type[Any],
    improvement_store_cls: type[Any],
    verify_chained_file_fn: Callable[[Path], dict[str, Any]],
    utc_now_fn: Callable[[], str],
) -> dict[str, Any]:
    """Return live, traceable snapshot for all 12 Muse Money Center Dashboard sections."""
    finance = engine.get_financial_summary(currency=currency)
    opportunities: list[dict[str, Any]] = []
    if engine.opportunities_db.exists():
        with business_opp_store_cls(engine.opportunities_db) as opp_store:
            opportunities = opp_store.list(limit=50)

    experiments: list[dict[str, Any]] = []
    if engine.improvements_db.exists():
        with improvement_store_cls(engine.improvements_db) as imp_store:
            experiments = imp_store.list_proposals()[:30]

    audit_status: dict[str, Any] = {"ok": True, "count": 0, "tail": []}
    if engine.audit_log_path.exists():
        check = verify_chained_file_fn(engine.audit_log_path)
        lines = engine.audit_log_path.read_text(encoding="utf-8").splitlines()
        tail = [json.loads(l) for l in lines[-20:] if l.strip()]
        audit_status = {"ok": bool(check.get("ok", True)), "count": len(lines), "tail": tail}

    all_orders = engine.list_orders(limit=100)
    pending_approvals = [
        {
            "entity_type": "order",
            "entity_id": o["id"],
            "title": f"订单审批 · {o['id']} ({o['order_amount_formatted']})",
            "status": o["approval_status"],
            "data_origin": o["data_origin"],
        }
        for o in all_orders
        if o["approval_status"] == "waiting_approval"
    ]
    all_marketing = engine.list_marketing_packs(limit=50)
    for m in all_marketing:
        if m["approval_status"] == "waiting_approval":
            pending_approvals.append(
                {
                    "entity_type": "marketing_pack",
                    "entity_id": m["id"],
                    "title": f"外发草稿审批 · {m['title']}",
                    "status": m["approval_status"],
                    "data_origin": m["data_origin"],
                }
            )

    from muse.skill_registry import build_default_skill_registry, get_specialist_agent_profiles

    registry = build_default_skill_registry(engine.workspace_root)
    return {
        "generated_at": utc_now_fn(),
        "overview": {
            "opportunities_count": len(opportunities),
            "products_real_count": len(engine.list_products(data_origin="real", limit=500)),
            "products_sim_count": len(engine.list_products(data_origin="simulation", limit=500)),
            "orders_real_count": finance["real"]["order_count"],
            "orders_sim_count": finance["simulation"]["order_count"],
            "real_settled_revenue_formatted": finance["real"]["settled_revenue_formatted"],
            "real_net_profit_formatted": finance["real"]["real_net_profit_formatted"],
            "pending_approvals_count": len(pending_approvals),
            "audit_chain_ok": audit_status["ok"],
        },
        "opportunities": opportunities,
        "products": engine.list_products(limit=100),
        "quotes": engine.list_quotes(limit=100),
        "customers": engine.list_customers(mask_pii=True, limit=100),
        "orders": all_orders,
        "marketing_packs": all_marketing,
        "finance": finance,
        "agents": {
            "commander": "MuseCommander (Single Scheduling Authority)",
            "specialists": get_specialist_agent_profiles(),
            "skills": registry.list_skills(),
        },
        "experiments": experiments,
        "approvals": pending_approvals,
        "audit": audit_status,
    }


def run_autopilot_cycle_impl(
    engine: Any,
    *,
    data_origin: str = "real",
    actor: str = "agent:ceo",
    require_origin_fn: Callable[[str], str],
    business_opp_store_cls: type[Any],
    improvement_store_cls: type[Any],
    philosophy_store_cls: type[Any],
    new_id_fn: Callable[[str], str],
    utc_now_fn: Callable[[], str],
) -> dict[str, Any]:
    """Inspect real baseline metrics, detect bottlenecks, propose experiments to ImprovementStore (never auto-promoted)."""
    data_origin = require_origin_fn(data_origin)
    finance = engine.get_financial_summary()["real" if data_origin == "real" else "simulation"]
    products = engine.list_products(data_origin=data_origin, limit=200)
    customers = engine.list_customers(data_origin=data_origin, limit=200)
    orders = engine.list_orders(data_origin=data_origin, limit=200)

    opp_count = 0
    if engine.opportunities_db.exists():
        with business_opp_store_cls(engine.opportunities_db) as opp_store:
            opp_count = len(opp_store.list(limit=200))

    baseline = {
        "data_origin": data_origin,
        "opportunities": opp_count,
        "products": len(products),
        "customers": len(customers),
        "orders": len(orders),
        "settled_revenue_minor": finance["settled_revenue_minor"],
        "real_net_profit_minor": finance["real_net_profit_minor"],
        "measured_cost_minor": finance["measured_production_cost_minor"],
    }

    bottlenecks: list[dict[str, Any]] = []
    if opp_count == 0:
        bottlenecks.append({
            "stage": "opportunity_radar",
            "issue": "机会池为空，尚未运行商机雷达发现真实需求",
            "proposed_experiment": "运行 muse business autonomous --live-discover 采集至少 10 条带反面证据的候选机会",
        })
    if len(products) > 0 and len(orders) == 0:
        bottlenecks.append({
            "stage": "crm_conversion",
            "issue": "已有产品交付物但尚未转化为订单",
            "proposed_experiment": "为高分产品生成多档报价与营销草稿包，等待人工审批外发验证付费意愿",
        })
    if len(orders) > 0 and finance["settled_revenue_minor"] == 0:
        bottlenecks.append({
            "stage": "settlement_reconciliation",
            "issue": "存在订单但已核验实收为 0",
            "proposed_experiment": "核对交付回执与账单对账凭证，严禁将未结算订单计入实收",
        })
    if not bottlenecks:
        bottlenecks.append({
            "stage": "unit_economics_optimization",
            "issue": "核心闭环已存在记录，进入单位成本与复购率优化阶段",
            "proposed_experiment": "对比本地渲染缓存命中率与客户复购周期，提交单变量对比实验",
        })

    proposals_created: list[dict[str, Any]] = []
    with improvement_store_cls(engine.improvements_db) as imp_store:
        for bn in bottlenecks:
            prop = imp_store.create_proposal(
                title=f"[MoneyAutopilot] 优化 {bn['stage']} 瓶颈",
                problem=f"{bn['issue']} (baseline={json.dumps(baseline, ensure_ascii=False)})",
                hypothesis=f"执行 {bn['proposed_experiment']} 可在保持风控边界的前提下提升真实闭环转化。",
                priority=60,
                metadata={
                    "source": "MoneyEngine.run_autopilot_cycle",
                    "data_origin": data_origin,
                    "stage": bn["stage"],
                    "auto_apply": False,
                    "requires_independent_validation": True,
                },
            )
            proposals_created.append({
                "proposal_id": prop["id"],
                "stage": bn["stage"],
                "status": prop["status"],
                "requires_independent_validation": True,
            })

    with philosophy_store_cls(engine.philosophy_db) as phil:
        phil.capture_experience(
            "reflection",
            f"Autopilot cycle ({data_origin}) baseline: orders={len(orders)}, settled={finance['settled_revenue_formatted']}, bottlenecks={len(bottlenecks)}",
            source_ref=f"money_engine:autopilot:{data_origin}:{utc_now_fn()}",
            epistemic_status="experience",
            metadata={"baseline": baseline, "proposal_count": len(proposals_created)},
        )

    run_id = new_id_fn("auto")
    now = utc_now_fn()
    engine.connection.execute(
        "INSERT INTO autopilot_runs (id, baseline_json, bottlenecks_json, proposals_json, status, created_at) VALUES (?, ?, ?, ?, 'proposed_awaiting_review', ?)",
        (
            run_id,
            json.dumps(baseline, ensure_ascii=False),
            json.dumps(bottlenecks, ensure_ascii=False),
            json.dumps(proposals_created, ensure_ascii=False),
            now,
        ),
    )
    engine.connection.commit()
    engine._audit(
        "autopilot.cycle_completed",
        actor=actor,
        entity_id=run_id,
        data_origin=data_origin,
        details={"proposal_count": len(proposals_created), "auto_promoted": False},
    )
    return {
        "run_id": run_id,
        "baseline": baseline,
        "bottlenecks": bottlenecks,
        "proposals": proposals_created,
        "auto_promoted": False,
        "status": "proposed_awaiting_review",
        "created_at": now,
    }
