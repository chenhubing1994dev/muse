"""Tests for Muse Creator Studio V34: Project Cost/Net Margin P&L and Quarterly Tax/Invoice Pack."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_project_pnl import build_project_pnl, record_project_cost
from muse.creative_receivables_ledger import record_payment_event
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server
from muse.creative_tax_pack import build_quarterly_tax_pack


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _seed_v34_workspace(root: Path) -> None:
    # 1. Q4 2026 READY_FOR_INVOICE CNY settlement
    _write_json(
        root / "proj_q4_cny" / "sponsor_settlement" / "sponsor_settlement.json",
        {
            "schema": "muse_sponsor_settlement_v25",
            "generated_at": "2026-11-15T10:00:00+00:00",
            "statement_id": "STMT-20261115-CNY",
            "project_name": "proj_q4_cny",
            "sponsor_name": "Alpha Tech",
            "settlement_status": "READY_FOR_INVOICE",
            "financials": {
                "currency": "CNY",
                "subtotal": 10000.0,
                "tax_rate_pct": 6.0,
                "tax_amount": 600.0,
                "grand_total": 10600.0,
            },
            "proof_of_delivery": {"certificate_valid": True, "receipts_verified": True},
        },
    )
    # 2. Q4 2026 PENDING_PROOF CNY settlement (blocked from invoicing)
    _write_json(
        root / "proj_q4_blocked" / "sponsor_settlement" / "sponsor_settlement.json",
        {
            "schema": "muse_sponsor_settlement_v25",
            "generated_at": "2026-12-01T10:00:00+00:00",
            "statement_id": "STMT-20261201-HOLD",
            "project_name": "proj_q4_blocked",
            "sponsor_name": "Beta Audio",
            "settlement_status": "PENDING_PROOF",
            "financials": {
                "currency": "CNY",
                "subtotal": 5000.0,
                "tax_rate_pct": 6.0,
                "tax_amount": 300.0,
                "grand_total": 5300.0,
            },
            "proof_of_delivery": {"certificate_valid": False, "receipts_verified": False},
        },
    )
    # 3. Q3 2026 USD settlement (outside Q4 filter)
    _write_json(
        root / "proj_q3_usd" / "sponsor_settlement" / "sponsor_settlement.json",
        {
            "schema": "muse_sponsor_settlement_v25",
            "generated_at": "2026-08-20T10:00:00+00:00",
            "statement_id": "STMT-20260820-USD",
            "project_name": "proj_q3_usd",
            "sponsor_name": "Global Sponsor Inc",
            "settlement_status": "READY_FOR_INVOICE",
            "financials": {
                "currency": "USD",
                "subtotal": 2000.0,
                "tax_rate_pct": 0.0,
                "tax_amount": 0.0,
                "grand_total": 2000.0,
            },
            "proof_of_delivery": {"certificate_valid": True, "receipts_verified": True},
        },
    )


def test_project_pnl_multicurrency_costs_margins_and_verify(tmp_path: Path) -> None:
    _seed_v34_workspace(tmp_path)

    c1 = record_project_cost(
        tmp_path,
        ref_code="STMT-20261115-CNY",
        category="music_license",
        amount=1200.0,
        currency="CNY",
        incurred_on="2026-11-12",
        note="Commercial BGM license",
    )
    assert c1["cost_id"].startswith("COST-20261112-")

    record_project_cost(
        tmp_path,
        ref_code="STMT-20261115-CNY",
        category="outsourcing",
        amount=1800.0,
        currency="CNY",
        incurred_on="2026-11-14",
    )
    # High cost on blocked project -> LOSS_OR_LOW
    record_project_cost(
        tmp_path,
        ref_code="STMT-20261201-HOLD",
        category="ads_boost",
        amount=4500.0,
        currency="CNY",
        incurred_on="2026-12-02",
    )
    record_payment_event(
        tmp_path,
        ref_code="STMT-20261115-CNY",
        client_name="Alpha Tech",
        amount=10600.0,
        currency="CNY",
        kind="full",
        paid_on="2026-11-20",
    )

    with pytest.raises(ValueError):
        record_project_cost(tmp_path, ref_code="X", category="invalid_cat", amount=100.0)
    with pytest.raises(ValueError):
        record_project_cost(tmp_path, ref_code="X", category="talent", amount=0.0)

    out_dir = tmp_path / "studio_pnl"
    pnl = build_project_pnl(tmp_path, compute_overhead_per_project=200.0, output_dir=out_dir)
    assert pnl["schema"] == "muse_project_pnl_v34"
    assert sorted(pnl["totals_by_currency"].keys()) == ["CNY", "USD"]

    by_ref = {r["ref_code"]: r for r in pnl["items"]}
    # STMT-20261115-CNY: rev_ex=10000, direct=3000, overhead=200 -> profit=6800 (68.0% HEALTHY)
    assert by_ref["STMT-20261115-CNY"]["total_cost"] == 3200.0
    assert by_ref["STMT-20261115-CNY"]["gross_profit"] == 6800.0
    assert by_ref["STMT-20261115-CNY"]["gross_margin_pct"] == 68.0
    assert by_ref["STMT-20261115-CNY"]["margin_health"] == "HEALTHY"
    assert by_ref["STMT-20261115-CNY"]["cash_net_position"] == 7400.0

    # STMT-20261201-HOLD: rev_ex=5000, direct=4500, overhead=200 -> profit=300 (6.0% LOSS_OR_LOW)
    assert by_ref["STMT-20261201-HOLD"]["margin_health"] == "LOSS_OR_LOW"
    # USD unaffected by CNY compute overhead
    assert by_ref["STMT-20260820-USD"]["compute_overhead"] == 0.0
    assert by_ref["STMT-20260820-USD"]["gross_profit"] == 2000.0

    csv_text = (out_dir / "project_pnl_report.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("\ufeffref_code,")

    v = verify_delivery_directory(out_dir)
    assert v["sha256_all_ok"] is True
    assert v["sha_reports"][0]["checked_files"] == 4


def test_quarterly_tax_pack_filtering_vat_and_verify(tmp_path: Path) -> None:
    _seed_v34_workspace(tmp_path)
    record_payment_event(
        tmp_path,
        ref_code="STMT-20261115-CNY",
        client_name="Alpha Tech",
        amount=10600.0,
        currency="CNY",
        kind="full",
        paid_on="2026-11-22",
    )
    record_project_cost(
        tmp_path,
        ref_code="STMT-20261115-CNY",
        category="music_license",
        amount=1200.0,
        currency="CNY",
        incurred_on="2026-11-12",
    )

    with pytest.raises(ValueError):
        build_quarterly_tax_pack(tmp_path, quarter="2026-Q9")

    out_dir = tmp_path / "studio_tax_packs"
    pack = build_quarterly_tax_pack(tmp_path, quarter="2026-Q4", output_dir=out_dir)
    assert pack["schema"] == "muse_quarterly_tax_pack_v34"
    assert pack["quarter"] == "2026-Q4"
    # Q3 USD settlement excluded from Q4
    assert list(pack["summary_by_currency"].keys()) == ["CNY"]
    assert pack["counts"]["settlements"] == 2
    assert pack["counts"]["invoice_ready"] == 1
    assert pack["counts"]["invoice_blocked"] == 1

    cny = pack["summary_by_currency"]["CNY"]
    assert cny["invoicable_ex_tax_total"] == 10000.0
    assert cny["output_tax_total"] == 600.0
    assert cny["invoicable_gross_total"] == 10600.0
    assert cny["blocked_gross_total"] == 5300.0
    assert cny["cash_collected_total"] == 10600.0
    assert cny["deductible_costs_total"] == 1200.0

    csv_text = (out_dir / "quarterly_tax_pack.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("\ufeffstatement_id,")

    v = verify_delivery_directory(out_dir)
    assert v["sha256_all_ok"] is True
    assert v["sha_reports"][0]["checked_files"] == 4


def test_v34_workbench_api_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_v34_workspace(art)
    srv = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def _post(ep: str, payload: dict) -> dict:
            req = urllib.request.Request(
                base + ep,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))

        def _get(ep: str) -> dict:
            with opener.open(base + ep, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))

        c_res = _post(
            "/api/pnl-cost",
            {
                "ref_code": "STMT-20261115-CNY",
                "category": "talent",
                "amount": 1500.0,
                "currency": "CNY",
                "incurred_on": "2026-11-14",
            },
        )
        assert c_res["schema"] == "muse_project_cost_v34"

        # Invalid category returns 400
        bad_req = urllib.request.Request(
            base + "/api/pnl-cost",
            data=json.dumps({"ref_code": "X", "category": "bogus", "amount": 50}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(bad_req, timeout=10)
        assert exc_info.value.code == 400

        pnl = _post("/api/pnl", {})
        assert pnl["pnl_url"].endswith("PROJECT_PNL_REPORT.html")
        assert _get("/api/pnl")["summary"]["recorded_costs"] == 1

        tax = _post("/api/tax-pack", {"quarter": "2026-Q4"})
        assert tax["tax_pack_url"].endswith("QUARTERLY_TAX_PACK.html")
        assert _get("/api/tax-pack")["counts"]["settlements"] == 3

        cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
        labels = {d["label"] for d in cockpit["dashboards"]}
        assert "单项目成本与净利润台账" in labels
        assert "季度财税与发票备查包" in labels

        digest = build_studio_ops_digest(art)
        assert digest["kpis"]["project_pnl_reports"] >= 1
        assert digest["kpis"]["quarterly_tax_packs"] >= 1
    finally:
        srv.shutdown()
        srv.server_close()
