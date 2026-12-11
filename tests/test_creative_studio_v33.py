"""Tests for Muse Creator Studio V33: Production Schedule & Multi-Currency Receivables Ledger."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_production_schedule import build_production_schedule
from muse.creative_receivables_ledger import build_receivables_ledger, record_payment_event
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _seed_v33_workspace(root: Path) -> None:
    # Proposal 1 (CNY): 2026-12-10 -> 2026-12-17
    _write_json(
        root / "studio_proposals" / "prop_alpha" / "sponsor_proposal.json",
        {
            "schema": "muse_sponsor_proposal_v32",
            "generated_at": "2026-12-08T08:00:00+00:00",
            "proposal_code": "PROP-20261208-ALPHA",
            "client_name": "Alpha Tech",
            "campaign_title": "Alpha 年度测评系列",
            "currency": "CNY",
            "episodes": 2,
            "selected_package": {"tier_id": "tier3_flagship_dual", "name": "Tier 3 双画幅"},
            "financials": {"grand_total": 12000.0, "deposit_amount": 6000.0, "balance_amount": 6000.0},
            "milestones": [
                {"phase": "M1 立项", "target_date": "2026-12-10", "deliverable": "脚本定稿"},
                {"phase": "M2 初剪", "target_date": "2026-12-13", "deliverable": "离线审片"},
                {"phase": "M3 终版", "target_date": "2026-12-15", "deliverable": "V23签收"},
                {"phase": "M4 结案", "target_date": "2026-12-17", "deliverable": "结算对账"},
            ],
        },
    )
    # Proposal 2 (CNY): overlaps heavily on 2026-12-12..15 + collides on 2026-12-15
    _write_json(
        root / "studio_proposals" / "prop_beta" / "sponsor_proposal.json",
        {
            "schema": "muse_sponsor_proposal_v32",
            "generated_at": "2026-12-09T08:00:00+00:00",
            "proposal_code": "PROP-20261209-BETA",
            "client_name": "Beta Audio",
            "campaign_title": "Beta 降噪耳机实测",
            "currency": "CNY",
            "episodes": 1,
            "selected_package": {"tier_id": "tier2_vertical_short", "name": "Tier 2 竖屏专场"},
            "financials": {"grand_total": 5000.0, "deposit_amount": 2500.0, "balance_amount": 2500.0},
            "milestones": [
                {"phase": "M1 立项", "target_date": "2026-12-12", "deliverable": "脚本确认"},
                {"phase": "M3 终版", "target_date": "2026-12-15", "deliverable": "终版交付"},
            ],
        },
    )
    # Active in-progress project overlapping 2026-12-12..16 (triggers 3 concurrent > max_concurrent=2)
    _write_json(
        root / "active_run_1" / "creative_pack.json",
        {
            "topic": "本地工作流极速剪辑",
            "style": "editorial",
            "language": "zh-HK",
            "generated_at": "2026-12-12T06:00:00+00:00",
        },
    )
    # Settled CNY delivery (issued 2026-11-20, Net 15 -> due 2026-12-05)
    _write_json(
        root / "settled_cny" / "creative_pack.json",
        {"topic": "CNY 商单结案", "style": "tutorial", "generated_at": "2026-11-18T00:00:00+00:00"},
    )
    _write_json(
        root / "settled_cny" / "sponsor_settlement" / "sponsor_settlement.json",
        {
            "schema": "muse_sponsor_settlement_v25",
            "generated_at": "2026-11-20T10:00:00+00:00",
            "statement_id": "STMT-20261120-CNY",
            "project_name": "settled_cny",
            "sponsor_name": "Alpha Tech",
            "payment_terms": "Net 15",
            "settlement_status": "READY_FOR_INVOICE",
            "financials": {"currency": "CNY", "grand_total": 8480.0},
        },
    )
    # Settled USD delivery (issued 2026-11-10, Net 15 -> due 2026-11-25, overdue on 2026-12-14)
    _write_json(
        root / "settled_usd" / "sponsor_settlement" / "sponsor_settlement.json",
        {
            "schema": "muse_sponsor_settlement_v25",
            "generated_at": "2026-11-10T10:00:00+00:00",
            "statement_id": "STMT-20261110-USD",
            "project_name": "settled_usd",
            "sponsor_name": "Global Sponsor Inc",
            "payment_terms": "Net 15",
            "settlement_status": "READY_FOR_INVOICE",
            "financials": {"currency": "USD", "grand_total": 1500.0},
        },
    )


def test_production_schedule_gantt_conflicts_overdue_and_verify(tmp_path: Path) -> None:
    _seed_v33_workspace(tmp_path)
    out_dir = tmp_path / "studio_schedules"
    res = build_production_schedule(
        tmp_path,
        as_of="2026-12-14",
        max_concurrent=2,
        output_dir=out_dir,
    )
    assert res["schema"] == "muse_production_schedule_v33"
    assert res["summary"]["total_items"] == 4
    assert res["summary"]["proposed_count"] == 2
    assert res["summary"]["in_progress_count"] == 1
    assert res["summary"]["closed_count"] == 1
    # 3 active items overlap on 2026-12-12..2026-12-15 -> overloaded days detected
    assert res["summary"]["peak_daily_concurrency"] == 3
    assert res["summary"]["overloaded_days_count"] >= 4
    # Both proposals have milestone on 2026-12-15
    collision_dates = {c["date"] for c in res["milestone_collisions"]}
    assert "2026-12-15" in collision_dates
    # Milestones before 2026-12-14 on PROPOSED/IN_PROGRESS items are overdue
    assert res["summary"]["overdue_milestones_count"] >= 3
    assert res["summary"]["schedule_health"] == "CRITICAL"

    csv_text = (out_dir / "production_schedule.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("\ufeffitem_id,")
    assert "PROP-20261208-ALPHA" in (out_dir / "PRODUCTION_SCHEDULE.html").read_text(encoding="utf-8")

    v = verify_delivery_directory(out_dir)
    assert v["sha256_all_ok"] is True
    assert v["sha_reports"][0]["checked_files"] == 4


def test_receivables_ledger_multicurrency_payments_aging_and_verify(tmp_path: Path) -> None:
    _seed_v33_workspace(tmp_path)

    # Record 50% deposit on Alpha proposal (6,000 CNY) + full settlement payment (8,480 CNY) + 1 unmatched
    p1 = record_payment_event(
        tmp_path,
        ref_code="PROP-20261208-ALPHA",
        client_name="Alpha Tech",
        amount=6000.0,
        currency="CNY",
        kind="deposit",
        paid_on="2026-12-11",
        note="Bank transfer 50% deposit",
    )
    assert p1["payment_id"].startswith("PAY-20261211-")

    record_payment_event(
        tmp_path,
        ref_code="STMT-20261120-CNY",
        client_name="Alpha Tech",
        amount=8480.0,
        currency="CNY",
        kind="full",
        paid_on="2026-12-04",
    )
    record_payment_event(
        tmp_path,
        ref_code="PROP-ORPHAN-999",
        client_name="Unknown",
        amount=100.0,
        currency="CNY",
        kind="partial",
        paid_on="2026-12-11",
    )

    with pytest.raises(ValueError):
        record_payment_event(tmp_path, ref_code="X", client_name="Y", amount=-10.0)

    out_dir = tmp_path / "studio_receivables"
    ledger = build_receivables_ledger(tmp_path, as_of="2026-12-14", output_dir=out_dir)
    assert ledger["schema"] == "muse_receivables_ledger_v33"
    assert sorted(ledger["totals_by_currency"].keys()) == ["CNY", "USD"]

    cny = ledger["totals_by_currency"]["CNY"]
    assert cny["contracted_total"] == 25480.0  # 12000 + 5000 + 8480
    assert cny["received_total"] == 14480.0    # 6000 + 8480
    assert cny["outstanding_total"] == 11000.0 # 6000 + 5000
    assert cny["collection_rate_pct"] == 56.8

    usd = ledger["totals_by_currency"]["USD"]
    assert usd["contracted_total"] == 1500.0
    assert usd["received_total"] == 0.0
    assert usd["overdue_total"] == 1500.0
    assert usd["aging_buckets"]["1_30_DAYS"] == 1500.0  # 2026-11-25 -> 2026-12-14 = 19 days

    by_ref = {it["ref_code"]: it for it in ledger["items"]}
    assert by_ref["STMT-20261120-CNY"]["payment_status"] == "PAID"
    # Deposit paid -> due date shifts to balance due date (2026-12-17 + 7d = 2026-12-24) -> PARTIAL
    assert by_ref["PROP-20261208-ALPHA"]["payment_status"] == "PARTIAL"
    assert by_ref["PROP-20261208-ALPHA"]["due_date"] == "2026-12-24"
    assert by_ref["STMT-20261110-USD"]["payment_status"] == "OVERDUE"
    assert by_ref["STMT-20261110-USD"]["days_past_due"] == 19
    assert ledger["summary"]["unmatched_payments_count"] == 1

    csv_text = (out_dir / "receivables_ledger.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("\ufeffref_code,")

    v = verify_delivery_directory(out_dir)
    assert v["sha256_all_ok"] is True
    assert v["sha_reports"][0]["checked_files"] == 4


def test_v33_workbench_api_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_v33_workspace(art)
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

        sched = _post("/api/schedule", {"as_of": "2026-12-14", "max_concurrent": 2})
        assert sched["schema"] == "muse_production_schedule_v33"
        assert sched["schedule_url"].endswith("PRODUCTION_SCHEDULE.html")
        assert _get("/api/schedule")["summary"]["total_items"] == 4

        rec = _post(
            "/api/receivables-record",
            {
                "ref_code": "STMT-20261110-USD",
                "client_name": "Global Sponsor Inc",
                "amount": 1500.0,
                "currency": "USD",
                "kind": "full",
                "paid_on": "2026-12-14",
            },
        )
        assert rec["schema"] == "muse_payment_event_v33"

        # Invalid negative amount must return 400
        bad_req = urllib.request.Request(
            base + "/api/receivables-record",
            data=json.dumps({"ref_code": "X", "client_name": "Y", "amount": -5}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(bad_req, timeout=10)
        assert exc_info.value.code == 400

        ar = _post("/api/receivables", {"as_of": "2026-12-14"})
        assert ar["receivables_url"].endswith("RECEIVABLES_LEDGER.html")
        assert ar["totals_by_currency"]["USD"]["outstanding_total"] == 0.0
        assert _get("/api/receivables")["summary"]["recorded_payments"] == 1

        cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
        dash_labels = {d["label"] for d in cockpit["dashboards"]}
        assert "商单排期甘特看板" in dash_labels
        assert "应收账款回款台账" in dash_labels

        digest = build_studio_ops_digest(art)
        assert digest["kpis"]["production_schedules"] >= 1
        assert digest["kpis"]["receivables_ledgers"] >= 1
    finally:
        srv.shutdown()
        srv.server_close()
