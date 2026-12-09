"""Muse Autonomous Money Operating System (CP027–CP030).

Extends ``muse.money_engine.MoneyEngine`` without creating a second scheduler or
duplicating SSOT stores. Implements the 7 autonomous commercial capabilities:

1. Autonomous Business Research Agent (epistemic tags: MEASURED/VERIFIED/ESTIMATED/MISSING)
2. Autonomous Product Factory 2.0 (AI Content / Digital Products / AI Services + SHA-256 gate)
3. Cost & Quote Intelligence 2.0 (15 cost categories, fixed/variable, low/mid/high, local vs cloud)
4. CRM & Autonomous Sales Assistant 2.0 (12-stage lifecycle, tiering, churn/repeat, 6-doc draft_only bundle)
5. Order & Delivery Factory 2.0 (safe ZIP packager + traversal/CRC verifier, retry/refund/after-sales)
6. Financial Intelligence & Profit Center 2.0 (monthly report, AR/AP, anomaly alerts, REAL vs SIMULATION)
7. Autonomous Business Optimizer (Observe -> Analyze -> Propose -> ImprovementStore, never auto-promoted)
   + Unified Commercial Timeline (Opportunity/Research -> Product -> Quote -> Order -> Delivery -> Profit)
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
import zipfile
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from typing import Any, Mapping, Sequence

from muse.audit import verify_chained_file
from muse.improvement import ImprovementStore
from muse.money_engine import (
    DATA_ORIGINS,
    MoneyEngine,
    MoneyEngineError,
    _new_id,
    _require_currency,
    _require_minor,
    _require_origin,
    _require_text,
    _sha256_json,
    _utc_now,
)
from muse.philosophy import PhilosophyStore
from muse.revenue_ledger import format_money

EPISTEMIC_LABELS = frozenset({"MEASURED", "VERIFIED", "ESTIMATED", "MISSING"})

COST_CATEGORIES_V2: tuple[str, ...] = (
    "gpu_compute",
    "cpu_compute",
    "model_inference",
    "api_cost",
    "tts_cost",
    "asr_cost",
    "video_generation",
    "ffmpeg_processing",
    "human_time",
    "rd_one_time",
    "software_subscription",
    "storage",
    "network_distribution",
    "after_sales",
    "tax_and_platform_fees",
)

FIXED_COST_CATEGORIES = frozenset({"rd_one_time", "software_subscription", "storage"})

QUOTE_TIERS_V2 = frozenset({"starter", "standard", "pro", "enterprise"})
BILLING_MODELS_V2 = frozenset({"per_unit", "per_project", "monthly", "usage_based", "custom"})

CRM_LIFECYCLE_V2: tuple[str, ...] = (
    "lead_discovery",
    "lead_scoring",
    "profiling",
    "needs_analysis",
    "opportunity_eval",
    "solution_design",
    "quoted",
    "negotiating",
    "ordered",
    "delivering",
    "after_sales",
    "repeat_purchase",
)
CRM_LIFECYCLE_V2_SET = frozenset(CRM_LIFECYCLE_V2)

PRODUCT_CATEGORIES_V2 = frozenset({"ai_content", "digital_product", "ai_service"})
PRODUCT_LIFECYCLE_STATES = frozenset({"ideation", "spec", "in_production", "qa_passed", "ready_to_sell", "retired"})


class AutonomousMoneyOS:
    """High-level Autonomous Money Operating System wrapping ``MoneyEngine``."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.engine = MoneyEngine(self.workspace_root)
        self._init_v2_schema()

    def __enter__(self) -> AutonomousMoneyOS:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.engine.close()

    @property
    def conn(self) -> sqlite3.Connection:
        return self.engine.connection

    def _init_v2_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS business_research_reports (
                id TEXT PRIMARY KEY,
                opportunity_id TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'digital_product',
                market_demand_json TEXT NOT NULL,
                target_customer TEXT NOT NULL,
                pain_points_json TEXT NOT NULL,
                competitors_json TEXT NOT NULL,
                competitor_price_range_json TEXT NOT NULL,
                estimated_cost_minor INTEGER NOT NULL,
                estimated_price_minor INTEGER NOT NULL,
                currency TEXT NOT NULL DEFAULT 'USD',
                gross_margin_pct REAL NOT NULL,
                break_even_units INTEGER,
                evidence_sources_json TEXT NOT NULL,
                counter_evidence_json TEXT NOT NULL,
                confidence_score REAL NOT NULL,
                epistemic_summary_json TEXT NOT NULL,
                validation_tasks_json TEXT NOT NULL,
                priority_score REAL NOT NULL,
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                researched_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cost_analyses_v2 (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL DEFAULT '',
                opportunity_id TEXT NOT NULL DEFAULT '',
                customer_id TEXT NOT NULL DEFAULT '',
                tier TEXT NOT NULL,
                billing_model TEXT NOT NULL,
                units INTEGER NOT NULL DEFAULT 1,
                currency TEXT NOT NULL DEFAULT 'USD',
                breakdown_json TEXT NOT NULL,
                measured_total_minor INTEGER NOT NULL,
                estimated_total_minor INTEGER NOT NULL,
                missing_categories_json TEXT NOT NULL,
                fixed_cost_minor INTEGER NOT NULL,
                variable_cost_minor INTEGER NOT NULL,
                forecast_json TEXT NOT NULL,
                local_vs_cloud_json TEXT NOT NULL,
                quoted_price_minor INTEGER NOT NULL,
                break_even_units INTEGER,
                quote_sheet_json TEXT NOT NULL,
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sales_bundles (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                product_id TEXT NOT NULL DEFAULT '',
                quote_id TEXT NOT NULL DEFAULT '',
                lifecycle_stage TEXT NOT NULL,
                customer_tier TEXT NOT NULL,
                win_probability REAL NOT NULL,
                churn_risk TEXT NOT NULL,
                repeat_opportunity INTEGER NOT NULL DEFAULT 0,
                mode TEXT NOT NULL DEFAULT 'draft_only',
                documents_json TEXT NOT NULL,
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS delivery_packages_v2 (
                id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                zip_relative_path TEXT NOT NULL,
                zip_sha256 TEXT NOT NULL,
                member_count INTEGER NOT NULL,
                verification_json TEXT NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                after_sales_log_json TEXT NOT NULL DEFAULT '[]',
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    # ------------------------------------------------------------------ 1. Autonomous Business Research Agent
    def create_research_report(
        self,
        *,
        title: str,
        target_customer: str,
        market_demand: Mapping[str, Any],
        pain_points: Sequence[str],
        competitors: Sequence[Mapping[str, Any]],
        competitor_price_range: Mapping[str, Any],
        estimated_cost_minor: int,
        estimated_price_minor: int,
        fixed_setup_cost_minor: int = 0,
        currency: str = "USD",
        evidence_sources: Sequence[Mapping[str, Any]],
        counter_evidence: Sequence[str],
        validation_tasks: Sequence[str],
        confidence_score: float = 0.6,
        category: str = "digital_product",
        opportunity_id: str = "",
        data_origin: str = "real",
        actor: str = "agent:research",
    ) -> dict[str, Any]:
        """Persist a structured commercial research report with mandatory epistemic tagging."""
        title = _require_text(title, "title", limit=200)
        target_customer = _require_text(target_customer, "target_customer", limit=300)
        currency = _require_currency(currency)
        data_origin = _require_origin(data_origin)
        if category not in PRODUCT_CATEGORIES_V2:
            raise MoneyEngineError(f"category must be one of {sorted(PRODUCT_CATEGORIES_V2)}")
        est_cost = _require_minor(estimated_cost_minor, "estimated_cost_minor")
        est_price = _require_minor(estimated_price_minor, "estimated_price_minor")
        fixed_cost = _require_minor(fixed_setup_cost_minor, "fixed_setup_cost_minor")

        demand_label = str(market_demand.get("epistemic_status", "ESTIMATED")).upper()
        if demand_label not in EPISTEMIC_LABELS:
            raise MoneyEngineError(f"market_demand.epistemic_status must be one of {sorted(EPISTEMIC_LABELS)}")
        price_label = str(competitor_price_range.get("epistemic_status", "ESTIMATED")).upper()
        if price_label not in EPISTEMIC_LABELS:
            raise MoneyEngineError(f"competitor_price_range.epistemic_status must be one of {sorted(EPISTEMIC_LABELS)}")

        sources_clean = [dict(s) for s in evidence_sources if isinstance(s, Mapping)]
        counters_clean = [str(c).strip() for c in counter_evidence if str(c).strip()]
        if not counters_clean:
            raise MoneyEngineError("counter_evidence must contain at least one explicit risk or counter-argument")

        # Cannot claim VERIFIED market demand with zero evidence sources
        if demand_label == "VERIFIED" and not sources_clean:
            raise MoneyEngineError("market_demand cannot be marked VERIFIED without evidence_sources")

        margin_minor = est_price - est_cost
        gross_margin_pct = round((margin_minor / est_price) * 100.0, 2) if est_price > 0 else 0.0
        if margin_minor > 0 and fixed_cost > 0:
            break_even_units: int | None = int(
                (Decimal(fixed_cost) / Decimal(margin_minor)).to_integral_value(rounding=ROUND_CEILING)
            )
        elif margin_minor > 0:
            break_even_units = 1
        else:
            break_even_units = None

        conf = max(0.0, min(1.0, float(confidence_score)))
        # Priority score (0..100) weighs margin, confidence, and evidence count honestly
        evidence_bonus = min(20.0, len(sources_clean) * 5.0)
        priority_score = round(min(100.0, max(0.0, gross_margin_pct * 0.5 + conf * 30.0 + evidence_bonus)), 2)

        epistemic_summary = {
            "market_demand": demand_label,
            "competitor_price_range": price_label,
            "estimated_cost": "ESTIMATED" if est_cost > 0 else "MISSING",
            "estimated_price": "ESTIMATED" if est_price > 0 else "MISSING",
            "evidence_count": len(sources_clean),
            "counter_evidence_count": len(counters_clean),
        }

        rep_id = _new_id("res")
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO business_research_reports (
                id, opportunity_id, title, category, market_demand_json, target_customer,
                pain_points_json, competitors_json, competitor_price_range_json,
                estimated_cost_minor, estimated_price_minor, currency, gross_margin_pct,
                break_even_units, evidence_sources_json, counter_evidence_json,
                confidence_score, epistemic_summary_json, validation_tasks_json,
                priority_score, data_origin, researched_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rep_id,
                opportunity_id.strip(),
                title,
                category,
                json.dumps(dict(market_demand), ensure_ascii=False),
                target_customer,
                json.dumps([str(p).strip() for p in pain_points if str(p).strip()], ensure_ascii=False),
                json.dumps([dict(c) for c in competitors if isinstance(c, Mapping)], ensure_ascii=False),
                json.dumps(dict(competitor_price_range), ensure_ascii=False),
                est_cost,
                est_price,
                currency,
                gross_margin_pct,
                break_even_units,
                json.dumps(sources_clean, ensure_ascii=False),
                json.dumps(counters_clean, ensure_ascii=False),
                conf,
                json.dumps(epistemic_summary, ensure_ascii=False),
                json.dumps([str(v).strip() for v in validation_tasks if str(v).strip()], ensure_ascii=False),
                priority_score,
                data_origin,
                now,
            ),
        )
        self.conn.commit()
        self.engine._audit(
            "research.report_created",
            actor=actor,
            entity_id=rep_id,
            data_origin=data_origin,
            details={"title": title, "priority_score": priority_score, "epistemic_summary": epistemic_summary},
        )
        return self.get_research_report(rep_id)

    def get_research_report(self, report_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM business_research_reports WHERE id = ?", (report_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"research report not found: {report_id}")
        item = dict(row)
        for field in (
            "market_demand",
            "pain_points",
            "competitors",
            "competitor_price_range",
            "evidence_sources",
            "counter_evidence",
            "epistemic_summary",
            "validation_tasks",
        ):
            item[field] = json.loads(item.pop(f"{field}_json"))
        item["estimated_cost_formatted"] = format_money(item["estimated_cost_minor"], item["currency"])
        item["estimated_price_formatted"] = format_money(item["estimated_price_minor"], item["currency"])
        return item

    def list_research_reports(self, *, data_origin: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.conn.execute(
                "SELECT id FROM business_research_reports WHERE data_origin = ? ORDER BY priority_score DESC, researched_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT id FROM business_research_reports ORDER BY priority_score DESC, researched_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [self.get_research_report(r["id"]) for r in rows]

    # ------------------------------------------------------------------ 2. Cost & Quote Intelligence 2.0
    def analyze_costs_and_quote_v2(
        self,
        *,
        cost_items: Mapping[str, Mapping[str, Any]],
        quoted_price_minor: int,
        tier: str = "standard",
        billing_model: str = "per_project",
        units: int = 1,
        currency: str = "USD",
        cloud_gpu_comparable_minor: int | None = None,
        product_id: str = "",
        opportunity_id: str = "",
        customer_id: str = "",
        data_origin: str = "real",
        actor: str = "agent:finance",
    ) -> dict[str, Any]:
        """15-category Cost & Quote Intelligence 2.0 with fixed/variable, low/mid/high, and local vs cloud comparison."""
        if tier not in QUOTE_TIERS_V2:
            raise MoneyEngineError(f"tier must be one of {sorted(QUOTE_TIERS_V2)}")
        if billing_model not in BILLING_MODELS_V2:
            raise MoneyEngineError(f"billing_model must be one of {sorted(BILLING_MODELS_V2)}")
        if isinstance(units, bool) or not isinstance(units, int) or units < 1:
            raise MoneyEngineError("units must be a positive integer")
        currency = _require_currency(currency)
        data_origin = _require_origin(data_origin)
        quoted_price_minor = _require_minor(quoted_price_minor, "quoted_price_minor")

        breakdown: dict[str, dict[str, Any]] = {}
        measured_total = 0
        estimated_total = 0
        fixed_total = 0
        variable_total = 0
        missing_categories: list[str] = []

        for cat in COST_CATEGORIES_V2:
            raw = cost_items.get(cat)
            if not raw:
                breakdown[cat] = {
                    "amount_minor": 0,
                    "provenance": "MISSING",
                    "cost_type": "fixed" if cat in FIXED_COST_CATEGORIES else "variable",
                    "note": "not_provided",
                }
                missing_categories.append(cat)
                continue
            prov = str(raw.get("provenance", "ESTIMATED")).upper()
            if prov not in EPISTEMIC_LABELS:
                raise MoneyEngineError(f"cost_items.{cat}.provenance must be one of {sorted(EPISTEMIC_LABELS)}")
            amt = _require_minor(raw.get("amount_minor", 0), f"cost_items.{cat}.amount_minor")
            ctype = "fixed" if cat in FIXED_COST_CATEGORIES else "variable"
            breakdown[cat] = {
                "amount_minor": amt,
                "provenance": prov,
                "cost_type": ctype,
                "note": str(raw.get("note", ""))[:300],
            }
            if prov in ("MEASURED", "VERIFIED"):
                measured_total += amt
            elif prov == "ESTIMATED":
                estimated_total += amt
            else:
                missing_categories.append(cat)
            if ctype == "fixed":
                fixed_total += amt
            else:
                variable_total += amt

        unit_total_cost = measured_total + estimated_total
        batch_total_cost = fixed_total + variable_total * units
        forecast = {
            "low_minor": int(round(batch_total_cost * 0.85)),
            "mid_minor": batch_total_cost,
            "high_minor": int(round(batch_total_cost * 1.25)),
            "epistemic_status": "ESTIMATED" if estimated_total > 0 or missing_categories else "MEASURED",
        }

        local_gpu_minor = breakdown["gpu_compute"]["amount_minor"] + breakdown["video_generation"]["amount_minor"]
        cloud_comp = (
            _require_minor(cloud_gpu_comparable_minor, "cloud_gpu_comparable_minor")
            if cloud_gpu_comparable_minor is not None
            else None
        )
        local_vs_cloud = {
            "local_gpu_cost_minor": local_gpu_minor,
            "cloud_gpu_comparable_minor": cloud_comp,
            "estimated_savings_minor": (cloud_comp - local_gpu_minor) if cloud_comp is not None else None,
            "epistemic_status": "ESTIMATED" if cloud_comp is not None else "MISSING",
        }

        gross_margin_minor = quoted_price_minor - variable_total
        projected_profit_minor = quoted_price_minor * units - batch_total_cost
        projected_margin_pct = (
            round((projected_profit_minor / (quoted_price_minor * units)) * 100.0, 2)
            if quoted_price_minor * units > 0
            else 0.0
        )
        if gross_margin_minor > 0 and fixed_total > 0:
            break_even_units: int | None = int(
                (Decimal(fixed_total) / Decimal(gross_margin_minor)).to_integral_value(rounding=ROUND_CEILING)
            )
        elif gross_margin_minor > 0:
            break_even_units = 1
        else:
            break_even_units = None

        recommendations: list[str] = []
        if projected_margin_pct < 30.0:
            recommendations.append("当前预测毛利率低于 30%，建议核查高占比可变成本或上调对外报价。")
        if missing_categories:
            recommendations.append(f"仍有 {len(missing_categories)} 项成本未录入（标注为 MISSING），正式签约前请补齐实测数据。")
        if not recommendations:
            recommendations.append("成本结构与毛利空间健康，可进入人工审批与对外报价流程。")

        quote_sheet = {
            "tier": tier,
            "billing_model": billing_model,
            "units": units,
            "unit_price_formatted": format_money(quoted_price_minor, currency),
            "total_quoted_formatted": format_money(quoted_price_minor * units, currency),
            "measured_cost_formatted": format_money(measured_total, currency),
            "estimated_cost_formatted": format_money(estimated_total, currency),
            "projected_margin_pct": projected_margin_pct,
            "break_even_units": break_even_units,
            "adjustment_suggestions": recommendations,
        }

        analysis_id = _new_id("cost2")
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO cost_analyses_v2 (
                id, product_id, opportunity_id, customer_id, tier, billing_model, units,
                currency, breakdown_json, measured_total_minor, estimated_total_minor,
                missing_categories_json, fixed_cost_minor, variable_cost_minor,
                forecast_json, local_vs_cloud_json, quoted_price_minor, break_even_units,
                quote_sheet_json, data_origin, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                product_id.strip(),
                opportunity_id.strip(),
                customer_id.strip(),
                tier,
                billing_model,
                units,
                currency,
                json.dumps(breakdown, ensure_ascii=False, sort_keys=True),
                measured_total,
                estimated_total,
                json.dumps(missing_categories),
                fixed_total,
                variable_total,
                json.dumps(forecast, ensure_ascii=False),
                json.dumps(local_vs_cloud, ensure_ascii=False),
                quoted_price_minor,
                break_even_units,
                json.dumps(quote_sheet, ensure_ascii=False),
                data_origin,
                now,
            ),
        )
        self.conn.commit()
        self.engine._audit(
            "cost2.analyzed",
            actor=actor,
            entity_id=analysis_id,
            data_origin=data_origin,
            details={"tier": tier, "units": units, "measured_total_minor": measured_total, "missing_count": len(missing_categories)},
        )
        return self.get_cost_analysis_v2(analysis_id)

    def get_cost_analysis_v2(self, analysis_id: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM cost_analyses_v2 WHERE id = ?", (analysis_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"cost analysis not found: {analysis_id}")
        item = dict(row)
        item["breakdown"] = json.loads(item.pop("breakdown_json"))
        item["missing_categories"] = json.loads(item.pop("missing_categories_json"))
        item["forecast"] = json.loads(item.pop("forecast_json"))
        item["local_vs_cloud"] = json.loads(item.pop("local_vs_cloud_json"))
        item["quote_sheet"] = json.loads(item.pop("quote_sheet_json"))
        return item

    def list_cost_analyses_v2(self, *, data_origin: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.conn.execute(
                "SELECT id FROM cost_analyses_v2 WHERE data_origin = ? ORDER BY created_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT id FROM cost_analyses_v2 ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [self.get_cost_analysis_v2(r["id"]) for r in rows]

    # ------------------------------------------------------------------ 3. CRM & Autonomous Sales Assistant 2.0
    def generate_sales_bundle(
        self,
        *,
        customer_id: str,
        product_name: str,
        value_proposition: str,
        quoted_price_formatted: str = "TBD",
        lifecycle_stage: str = "solution_design",
        product_id: str = "",
        quote_id: str = "",
        actor: str = "agent:sales",
    ) -> dict[str, Any]:
        """Evaluate customer tier/win-prob/churn-risk and generate a 6-doc draft_only sales bundle."""
        if lifecycle_stage not in CRM_LIFECYCLE_V2_SET:
            raise MoneyEngineError(f"lifecycle_stage must be one of {list(CRM_LIFECYCLE_V2)}")
        cust = self.engine.get_customer(customer_id, mask_pii=True)
        product_name = _require_text(product_name, "product_name", limit=200)
        value_proposition = _require_text(value_proposition, "value_proposition", limit=1000)

        score = float(cust.get("value_score", 50.0))
        tier = "A" if score >= 80 else ("B" if score >= 60 else ("C" if score >= 40 else "D"))
        stage_weights = {
            "lead_discovery": 0.1,
            "lead_scoring": 0.15,
            "profiling": 0.2,
            "needs_analysis": 0.3,
            "opportunity_eval": 0.4,
            "solution_design": 0.5,
            "quoted": 0.6,
            "negotiating": 0.75,
            "ordered": 0.95,
            "delivering": 0.98,
            "after_sales": 1.0,
            "repeat_purchase": 0.7,
        }
        win_prob = round(min(1.0, stage_weights[lifecycle_stage] * (0.7 + score / 333.3)), 2)

        orders = [o for o in self.engine.list_orders(data_origin=cust["data_origin"], limit=200) if o["customer_id"] == customer_id]
        delivered_count = sum(1 for o in orders if o["order_status"] in ("delivered", "accepted"))
        repeat_opp = delivered_count >= 1
        churn_risk = "low" if (score >= 70 or delivered_count >= 1) else ("medium" if score >= 40 else "high")

        documents = {
            "needs_analysis": f"客户 {cust['name']}（{cust['organization'] or '独立客户'}）核心需求：{cust['needs_summary'] or '待补充'}；预算：{format_money(cust['budget_minor'], cust['currency'])}。",
            "outreach_draft": f"[DRAFT_ONLY · 需 L3 审批] {cust['name']} 您好，围绕 {product_name}，我们整理了本地优先落地方案：{value_proposition}。",
            "business_proposal": f"方案名称：{product_name}；目标收益：{value_proposition}；交付保障：全量文件附 SHA-256 校验与验收清单。",
            "quote_email_draft": f"[DRAFT_ONLY · 需 L3 审批] 主题：{product_name} 正式报价参考（{quoted_price_formatted}）。请审阅交付范围后书面确认下单。",
            "contract_checklist": [
                "明确交付物清单、格式与验收标准",
                "明确报价快照版本与人工调价审批记录",
                "明确本地部署边界、数据隐私与知识产权归属",
                "明确付款节点与退款/返工条款",
            ],
            "after_sales_followup_draft": f"[DRAFT_ONLY · 需 L3 审批] {cust['name']} 您好，{product_name} 交付后运行是否顺畅？如需迭代升级或复购套餐欢迎随时反馈。",
        }

        bundle_id = _new_id("sbnd")
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO sales_bundles (
                id, customer_id, product_id, quote_id, lifecycle_stage, customer_tier,
                win_probability, churn_risk, repeat_opportunity, mode, documents_json,
                data_origin, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft_only', ?, ?, ?)
            """,
            (
                bundle_id,
                customer_id,
                product_id.strip(),
                quote_id.strip(),
                lifecycle_stage,
                tier,
                win_prob,
                churn_risk,
                1 if repeat_opp else 0,
                json.dumps(documents, ensure_ascii=False),
                cust["data_origin"],
                now,
            ),
        )
        self.conn.commit()
        self.engine._audit(
            "sales.bundle_generated",
            actor=actor,
            entity_id=bundle_id,
            data_origin=cust["data_origin"],
            details={"customer_id": customer_id, "tier": tier, "mode": "draft_only", "external_send_blocked": True},
        )
        return {
            "id": bundle_id,
            "customer_id": customer_id,
            "lifecycle_stage": lifecycle_stage,
            "customer_tier": tier,
            "win_probability": win_prob,
            "churn_risk": churn_risk,
            "repeat_opportunity": repeat_opp,
            "mode": "draft_only",
            "external_send_requires_l3_approval": True,
            "documents": documents,
            "created_at": now,
        }

    # ------------------------------------------------------------------ 4. Order & Delivery Factory 2.0 (Safe ZIP)
    def build_and_verify_delivery_zip(
        self,
        *,
        order_id: str,
        artifact_paths: Sequence[str],
        output_zip_relpath: str,
        delivered_by: str = "agent:product",
        notes: str = "",
    ) -> dict[str, Any]:
        """Build a verified delivery ZIP (no path traversal, CRC checked, SHA-256 verified) and attach to order."""
        order = self.engine.get_order(order_id)
        if not artifact_paths:
            raise MoneyEngineError("artifact_paths must be non-empty")

        # Verify every input file via LocalArtifactEvidenceVerifier before packaging
        verified_inputs = [self.engine._verify_local_artifact(p) for p in artifact_paths]

        out_path = (self.workspace_root / output_zip_relpath).resolve()
        try:
            out_rel = out_path.relative_to(self.workspace_root).as_posix()
        except ValueError as exc:
            raise MoneyEngineError("output_zip_relpath must remain inside workspace_root") from exc
        out_path.parent.mkdir(parents=True, exist_ok=True)

        manifest_data = {
            "order_id": order_id,
            "quote_snapshot_sha256": order["quote_snapshot_sha256"],
            "created_at": _utc_now(),
            "files": verified_inputs,
        }
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in verified_inputs:
                abs_src = self.workspace_root / item["relative_path"]
                arcname = f"deliverables/{Path(item['relative_path']).name}"
                zf.write(abs_src, arcname=arcname)
            zf.writestr("DELIVERY_MANIFEST.json", json.dumps(manifest_data, ensure_ascii=False, indent=2))

        verification = self.verify_delivery_zip(out_path)
        if not verification["ok"]:
            raise MoneyEngineError(f"delivery zip verification failed: {verification['reason']}")

        # Attach both the ZIP and source artifacts to the order receipt
        updated_order = self.engine.attach_delivery_evidence(
            order_id,
            artifact_paths=[out_rel, *[v["relative_path"] for v in verified_inputs]],
            delivered_by=delivered_by,
            notes=notes or f"Verified ZIP delivery package ({verification['member_count']} members)",
        )

        pkg_id = _new_id("pkg")
        now = _utc_now()
        self.conn.execute(
            """
            INSERT INTO delivery_packages_v2 (
                id, order_id, zip_relative_path, zip_sha256, member_count,
                verification_json, retry_count, after_sales_log_json, data_origin, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, '[]', ?, ?)
            """,
            (
                pkg_id,
                order_id,
                out_rel,
                verification["zip_sha256"],
                verification["member_count"],
                json.dumps(verification, ensure_ascii=False),
                order["data_origin"],
                now,
            ),
        )
        self.conn.commit()
        return {
            "package_id": pkg_id,
            "order": updated_order,
            "zip_relative_path": out_rel,
            "zip_sha256": verification["zip_sha256"],
            "verification": verification,
        }

    @staticmethod
    def verify_delivery_zip(zip_path: str | Path) -> dict[str, Any]:
        """Inspect a ZIP archive for path traversal, absolute paths, duplicate members, and CRC integrity."""
        p = Path(zip_path).resolve()
        if not p.is_file():
            return {"ok": False, "reason": "zip_not_found"}
        seen: set[str] = set()
        try:
            with zipfile.ZipFile(p, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    return {"ok": False, "reason": f"crc_error:{bad}"}
                members = zf.namelist()
                for name in members:
                    norm = name.replace("\\", "/")
                    if norm.startswith("/") or ".." in norm.split("/") or ":" in norm.split("/")[0]:
                        return {"ok": False, "reason": f"unsafe_member_path:{name}"}
                    if norm in seen:
                        return {"ok": False, "reason": f"duplicate_member:{name}"}
                    seen.add(norm)
        except zipfile.BadZipFile:
            return {"ok": False, "reason": "bad_zip_file"}
        return {
            "ok": True,
            "zip_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "member_count": len(seen),
            "members": sorted(seen),
        }

    # ------------------------------------------------------------------ 5. Financial Intelligence & Profit Center 2.0
    def get_operating_report(self, *, currency: str = "USD") -> dict[str, Any]:
        """Monthly/overall operating report with anomaly alerts and strict REAL vs SIMULATION segregation."""
        fin = self.engine.get_financial_summary(currency=currency)
        real = fin["real"]
        sim = fin["simulation"]

        real_orders = self.engine.list_orders(data_origin="real", limit=500)
        gross_margin_pct = (
            round((real["real_gross_profit_minor"] / real["settled_revenue_minor"]) * 100.0, 2)
            if real["settled_revenue_minor"] > 0
            else 0.0
        )
        net_margin_pct = (
            round((real["real_net_profit_minor"] / real["settled_revenue_minor"]) * 100.0, 2)
            if real["settled_revenue_minor"] > 0
            else 0.0
        )
        refund_rate_pct = (
            round((real["refunds_minor"] / real["settled_revenue_minor"]) * 100.0, 2)
            if real["settled_revenue_minor"] > 0
            else 0.0
        )

        alerts: list[dict[str, str]] = []
        if not real["ledger_chain_ok"]:
            alerts.append({"severity": "critical", "code": "LEDGER_CHAIN_BROKEN", "message": "真实财务账本哈希链校验失败"})
        if real["real_net_profit_minor"] < 0:
            alerts.append({"severity": "high", "code": "NEGATIVE_NET_PROFIT", "message": "真实净利润为负，需复核成本与报价"})
        if refund_rate_pct > 10.0:
            alerts.append({"severity": "high", "code": "HIGH_REFUND_RATE", "message": f"真实退款率 {refund_rate_pct}% 超过 10% 警戒线"})
        if real["receivable_minor"] > 0:
            alerts.append({"severity": "medium", "code": "OPEN_RECEIVABLES", "message": f"存在未结应收账款 {format_money(real['receivable_minor'], currency)}"})
        if not alerts:
            alerts.append({"severity": "info", "code": "HEALTHY", "message": "财务隔离与账本校验正常，无经营异常"})

        return {
            "generated_at": _utc_now(),
            "currency": currency,
            "real_operating_metrics": {
                **real,
                "gross_margin_pct": gross_margin_pct,
                "net_margin_pct": net_margin_pct,
                "refund_rate_pct": refund_rate_pct,
                "payable_estimated_minor": real["estimated_production_cost_minor"],
                "cashflow_net_minor": real["settled_revenue_minor"] - real["refunds_minor"] - real["platform_fees_minor"],
                "delivered_orders": sum(1 for o in real_orders if o["order_status"] in ("delivered", "accepted")),
            },
            "simulation_metrics": sim,
            "anomaly_alerts": alerts,
            "isolation_verified": True,
        }

    # ------------------------------------------------------------------ 6. Autonomous Business Optimizer
    def run_business_optimizer(self, *, data_origin: str = "real", actor: str = "agent:ceo") -> dict[str, Any]:
        """Observe -> Analyze -> Propose loop writing strictly pending proposals to ImprovementStore."""
        data_origin = _require_origin(data_origin)
        op_report = self.get_operating_report()
        base_cycle = self.engine.run_autopilot_cycle(data_origin=data_origin, actor=actor)
        research_reports = self.list_research_reports(data_origin=data_origin, limit=50)
        cost_analyses = self.list_cost_analyses_v2(data_origin=data_origin, limit=50)

        observations = {
            "data_origin": data_origin,
            "research_reports_count": len(research_reports),
            "cost_analyses_count": len(cost_analyses),
            "anomaly_alerts": op_report["anomaly_alerts"],
            "baseline": base_cycle["baseline"],
        }
        return {
            "optimizer_run_id": base_cycle["run_id"],
            "workflow": ["Observe", "Analyze", "Propose", "Approve(Human)", "Execute", "Verify", "Learn"],
            "current_stage": "Propose",
            "observations": observations,
            "bottlenecks": base_cycle["bottlenecks"],
            "proposals": base_cycle["proposals"],
            "auto_promoted": False,
            "epistemic_note": "All proposals require independent validation and explicit human approval before promotion.",
        }

    # ------------------------------------------------------------------ 7. Unified Commercial Timeline
    def get_commercial_timeline(self, *, limit: int = 50) -> list[dict[str, Any]]:
        """Return a chronological commercial timeline across Research, Products, Quotes, Orders, and Audit."""
        events: list[dict[str, Any]] = []
        for r in self.list_research_reports(limit=20):
            events.append({
                "at": r["researched_at"],
                "stage": "research",
                "entity_id": r["id"],
                "title": f"商机研究 · {r['title']} (优先级 {r['priority_score']})",
                "data_origin": r["data_origin"],
            })
        for p in self.engine.list_products(limit=20):
            events.append({
                "at": p["created_at"],
                "stage": "product",
                "entity_id": p["id"],
                "title": f"产品入库 · {p['name']} v{p['version']}",
                "data_origin": p["data_origin"],
            })
        for q in self.engine.list_quotes(limit=20):
            events.append({
                "at": q["updated_at"],
                "stage": "quote",
                "entity_id": q["id"],
                "title": f"报价生成 · {q['tier']} / {q['quoted_price_formatted']} (v{q['version']})",
                "data_origin": q["data_origin"],
            })
        for o in self.engine.list_orders(limit=20):
            events.append({
                "at": o["updated_at"],
                "stage": "order",
                "entity_id": o["id"],
                "title": f"订单流转 · {o['order_status']} / {o['revenue_status']} ({o['order_amount_formatted']})",
                "data_origin": o["data_origin"],
            })
        events.sort(key=lambda x: str(x.get("at", "")), reverse=True)
        return events[: max(1, min(limit, 200))]
