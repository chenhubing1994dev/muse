"""CP027–CP030 verification suite: Autonomous Money Operating System, 7 capabilities, Timeline, Commander HTTP API, and `muse money` CLI."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from muse.improvement import ImprovementStore
from muse.money_center_api import handle_money_center
from muse.money_cli import main as money_cli_main
from muse.money_engine import MoneyEngineError
from muse.money_os import COST_CATEGORIES_V2, AutonomousMoneyOS


def test_autonomous_business_research_epistemic_guards_and_priority(tmp_path: Path) -> None:
    """Capability 1: Structured research report enforces epistemic labels & counter-evidence."""
    with AutonomousMoneyOS(tmp_path) as mos:
        # Cannot claim VERIFIED market demand with zero evidence sources
        with pytest.raises(MoneyEngineError, match="VERIFIED without evidence_sources"):
            mos.create_research_report(
                title="未经证实的爆款项目",
                target_customer="中小团队",
                market_demand={"summary": "需求巨大", "epistemic_status": "VERIFIED"},
                pain_points=["缺工具"],
                competitors=[],
                competitor_price_range={"min_minor": 1000, "max_minor": 5000, "epistemic_status": "ESTIMATED"},
                estimated_cost_minor=500,
                estimated_price_minor=4900,
                evidence_sources=[],
                counter_evidence=["可能存在伪需求"],
                validation_tasks=["访谈 5 位客户"],
            )

        # Must provide at least one counter-evidence item
        with pytest.raises(MoneyEngineError, match="counter_evidence"):
            mos.create_research_report(
                title="无反向证据报告",
                target_customer="中小团队",
                market_demand={"summary": "有需求", "epistemic_status": "ESTIMATED"},
                pain_points=["成本高"],
                competitors=[],
                competitor_price_range={"min_minor": 1000, "max_minor": 5000, "epistemic_status": "ESTIMATED"},
                estimated_cost_minor=500,
                estimated_price_minor=4900,
                evidence_sources=[],
                counter_evidence=[],
                validation_tasks=["访谈"],
            )

        rep = mos.create_research_report(
            title="粤语科技短视频本地批量生产套件",
            target_customer="大湾区科技自媒体与 MCN 团队",
            market_demand={"summary": "本地可控算力替代云端月费", "epistemic_status": "VERIFIED"},
            pain_points=["云端 API 按分钟计费昂贵", "粤语口语自然度不足"],
            competitors=[{"name": "CloudSaaS A", "price_minor": 9900}],
            competitor_price_range={"min_minor": 4900, "max_minor": 19900, "epistemic_status": "VERIFIED"},
            estimated_cost_minor=800,
            estimated_price_minor=6900,
            fixed_setup_cost_minor=12200,
            currency="USD",
            evidence_sources=[{"url": "https://example.com/pricing", "note": "公开定价页面"}],
            counter_evidence=["客户可能已有现成剪辑外包团队"],
            validation_tasks=["投放 3 条粤语样片测试自然线索转化"],
            confidence_score=0.78,
            category="ai_content",
            data_origin="real",
        )
        assert rep["id"].startswith("res-")
        assert rep["break_even_units"] == 2  # ceil(12200 / 6100)
        assert rep["epistemic_summary"]["market_demand"] == "VERIFIED"
        assert rep["priority_score"] > 50.0


def test_cost_and_quote_intelligence_2_0_fifteen_categories(tmp_path: Path) -> None:
    """Capability 3: 15 cost categories, fixed vs variable, low/mid/high forecast, local GPU vs cloud."""
    with AutonomousMoneyOS(tmp_path) as mos:
        res = mos.analyze_costs_and_quote_v2(
            tier="pro",
            billing_model="per_unit",
            units=10,
            currency="USD",
            quoted_price_minor=2900,
            cloud_gpu_comparable_minor=1500,
            cost_items={
                "gpu_compute": {"amount_minor": 120, "provenance": "MEASURED", "note": "RX 6750 GRE 电费折旧"},
                "cpu_compute": {"amount_minor": 40, "provenance": "MEASURED", "note": "FFmpeg CPU"},
                "tts_cost": {"amount_minor": 20, "provenance": "MEASURED", "note": "本地离线 TTS"},
                "human_time": {"amount_minor": 400, "provenance": "ESTIMATED", "note": "人工审核"},
                "rd_one_time": {"amount_minor": 5000, "provenance": "MEASURED", "note": "一次性模板研发"},
                "tax_and_platform_fees": {"amount_minor": 150, "provenance": "ESTIMATED", "note": "支付手续费"},
            },
            data_origin="real",
        )
        assert set(res["breakdown"].keys()) == set(COST_CATEGORIES_V2)
        assert len(COST_CATEGORIES_V2) == 15
        assert res["fixed_cost_minor"] == 5000
        assert res["variable_cost_minor"] == 730
        assert res["forecast"]["mid_minor"] == 5000 + 730 * 10
        assert res["forecast"]["low_minor"] < res["forecast"]["mid_minor"] < res["forecast"]["high_minor"]
        assert res["local_vs_cloud"]["estimated_savings_minor"] == 1380
        assert len(res["missing_categories"]) == 9
        assert res["break_even_units"] == 3  # ceil(5000 / (2900 - 730))


def test_crm_sales_bundle_safe_zip_delivery_and_traversal_rejection(tmp_path: Path) -> None:
    """Capabilities 4 & 5: 6-doc draft_only sales bundle + safe ZIP delivery + unsafe ZIP rejection."""
    f1 = tmp_path / "artifacts" / "video_master.mp4"
    f1.parent.mkdir(parents=True, exist_ok=True)
    f1.write_bytes(b"\x00\x00\x00\x18ftypmp42cp027-real-master")

    with AutonomousMoneyOS(tmp_path) as mos:
        cust = mos.engine.create_customer(name="黄总", organization="星海科技", value_score=88.0, data_origin="real")
        bundle = mos.generate_sales_bundle(
            customer_id=cust["id"],
            product_name="企业本地 AI 知识库与视频工厂",
            value_proposition="零云端数据外传、一次性交付",
            quoted_price_formatted="US$199.00",
            lifecycle_stage="quoted",
        )
        assert bundle["mode"] == "draft_only"
        assert bundle["external_send_requires_l3_approval"] is True
        assert bundle["customer_tier"] == "A"
        assert len(bundle["documents"]) == 6

        qt = mos.engine.create_quote(
            tier="pro",
            billing_model="per_project",
            currency="USD",
            cost_items={"gpu_render": {"amount_minor": 100, "provenance": "measured"}},
            quoted_price_minor=19900,
            customer_id=cust["id"],
            data_origin="real",
        )
        order = mos.engine.create_order(customer_id=cust["id"], quote_id=qt["id"], approval_credential="human-ok", data_origin="real")
        pkg = mos.build_and_verify_delivery_zip(
            order_id=order["id"],
            artifact_paths=[str(f1)],
            output_zip_relpath="artifacts/deliveries/order_pkg.zip",
        )
        assert pkg["verification"]["ok"] is True
        assert pkg["verification"]["member_count"] == 2  # deliverable + DELIVERY_MANIFEST.json

        delivered = mos.engine.mark_order_delivered(order["id"])
        assert delivered["order_status"] == "delivered"

        # Negative test: malicious ZIP with path traversal MUST be rejected
        bad_zip = tmp_path / "artifacts" / "evil.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr("../../evil.txt", "pwned")
        check = AutonomousMoneyOS.verify_delivery_zip(bad_zip)
        assert check["ok"] is False
        assert "unsafe_member_path" in check["reason"]


def test_operating_report_optimizer_timeline_commander_api_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Capabilities 6 & 7 + Timeline + Commander HTTP API + `muse money` CLI."""
    # 1. CLI product create (routed via Commander!)
    rc = money_cli_main(["--workspace", str(tmp_path), "product", "create", "--name", "粤语 AI 模板包", "--data-origin", "real"])
    assert rc == 0
    created_prod = json.loads(capsys.readouterr().out)
    assert created_prod["ok"] is True
    assert created_prod["ticket_id"]

    # 2. CLI research create (routed via Commander!)
    rc2 = money_cli_main(["--workspace", str(tmp_path), "research", "--title", "本地 AI 自动化工作流服务", "--data-origin", "real"])
    assert rc2 == 0
    created_res = json.loads(capsys.readouterr().out)
    assert created_res["ok"] is True

    # 3. CLI optimize (routed via Commander -> pending ImprovementStore proposals, auto_promoted=False)
    rc3 = money_cli_main(["--workspace", str(tmp_path), "optimize", "--data-origin", "real"])
    assert rc3 == 0
    opt_out = json.loads(capsys.readouterr().out)
    assert opt_out["result"]["auto_promoted"] is False
    assert opt_out["result"]["current_stage"] == "Propose"

    with ImprovementStore(tmp_path / "data" / "improvements" / "muse.sqlite3") as imp:
        assert len(imp.list_proposals()) >= 1
        assert all(p["status"] != "promoted" for p in imp.list_proposals())

    # 4. CLI read subcommands (`status`, `report`, `finance`, `profit`, `audit`)
    for cmd in ("status", "report", "finance", "profit", "audit", "products", "costs", "customers", "orders", "delivery"):
        assert money_cli_main(["--workspace", str(tmp_path), cmd]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert isinstance(payload, dict)

    # 5. Commander HTTP API for timeline & operating report
    st_tl, tl_resp = handle_money_center("GET", "/api/v1/money-center/timeline", "", b"", tmp_path)
    assert st_tl == 200
    assert len(tl_resp["timeline"]) >= 2

    st_rep, rep_resp = handle_money_center("GET", "/api/v1/money-center/finance/report", "currency=USD", b"", tmp_path)
    assert st_rep == 200
    assert rep_resp["report"]["isolation_verified"] is True
    assert rep_resp["report"]["real_operating_metrics"]["settled_revenue_minor"] == 0
