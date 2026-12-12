"""Phase 1 Dual-Universe Convergence tests: creative_commander_bridge <-> MuseCommander, status_api & RevenueLedger."""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from muse import cli as muse_cli
from muse.commander_gate import BypassCommanderError
from muse.commander_routes import creative_studio_bridge_core
from muse.creative_commander_bridge import handle_creative_workbench_bridge
from muse.creative_studio_workbench import create_workbench_server
from muse.revenue_ledger import RevenueLedger
from muse.status_api import create_status_server


def _http_json(
    base: str,
    path: str,
    *,
    method: str = "GET",
    token: str | None = None,
    payload: dict | None = None,
) -> tuple[int, dict]:
    headers: dict[str, str] = {"Origin": "tauri://localhost"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(base + path, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        with exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))


def _seed_studio_workspace(ws: Path) -> None:
    for sub in ("tasks", "progress", "capabilities", "products", "commander", "commerce"):
        (ws / "data" / sub).mkdir(parents=True, exist_ok=True)
    stmt_dir = ws / "artifacts" / "studio_runs" / "20261212_demo_sponsor"
    stmt_dir.mkdir(parents=True, exist_ok=True)
    # Seed a V25 sponsor_settlement.json (READY_FOR_INVOICE, NOT yet settled via verified bank receipt)
    (stmt_dir / "sponsor_settlement.json").write_text(
        json.dumps(
            {
                "schema": "muse_sponsor_settlement_v25",
                "statement_id": "STMT-202612-DEMO01",
                "generated_at": "2026-12-12T01:00:00+00:00",
                "sponsor_name": "Acme Audio HK",
                "campaign_code": "CAMP-ACME-01",
                "settlement_status": "READY_FOR_INVOICE",
                "payment_terms": "Net 15",
                "financials": {
                    "currency": "CNY",
                    "base_fee": 10000.0,
                    "performance_bonus": 2000.0,
                    "subtotal": 12000.0,
                    "tax_amount": 800.0,
                    "grand_total": 12800.0,
                },
                "proof_of_delivery": {"verified_views": 50000},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    mem_dir = ws / "artifacts" / "studio_memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    (mem_dir / "performance_ledger.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "updated_at": "2026-12-12T01:10:00+00:00",
                "entries": [
                    {
                        "recorded_at": "2026-12-12T01:10:00+00:00",
                        "topic": "粤语AI实战拆解",
                        "platform": "bilibili",
                        "style": "editorial",
                        "language": "zh-HK",
                        "cover_variant": "A",
                        "rel_dir": "studio_runs/20261212_demo_sponsor",
                        "views": 8200,
                        "likes": 640,
                        "saves": 310,
                        "comments": 45,
                        "avg_watch_pct": 62.5,
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    costs_lines = [
        json.dumps(
            {
                "schema": "muse_project_cost_v34",
                "cost_id": "COST-20261212-CLOUD01",
                "recorded_at": "2026-12-12T01:15:00+00:00",
                "ref_code": "STMT-202612-DEMO01",
                "category": "software_cloud",
                "amount": 15.50,
                "currency": "USD",
                "incurred_on": "2026-12-12",
                "note": "cloud subtitle render",
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "schema": "muse_project_cost_v34",
                "cost_id": "COST-20261212-EDIT02",
                "recorded_at": "2026-12-12T01:16:00+00:00",
                "ref_code": "STMT-202612-DEMO01",
                "category": "outsourcing",
                "amount": 320.00,
                "currency": "CNY",
                "incurred_on": "2026-12-12",
                "note": "color grading",
            },
            ensure_ascii=False,
        ),
    ]
    (mem_dir / "project_costs.jsonl").write_text("\n".join(costs_lines) + "\n", encoding="utf-8")


def test_direct_bypass_of_creative_studio_bridge_core_is_rejected_and_audited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "bypass-ws"
    (ws / "data" / "commander").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    with pytest.raises(BypassCommanderError):
        creative_studio_bridge_core(ws, action="sync_ledger", payload={}, commander_ctx={})

    audit_log = ws / "data" / "commander" / "bypass_audit.jsonl"
    assert audit_log.is_file()
    assert "creative_studio_bridge_core" in audit_log.read_text(encoding="utf-8")


def test_sync_ledger_preserves_zero_settled_revenue_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "sync-ws"
    _seed_studio_workspace(ws)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    status, body = handle_creative_workbench_bridge(
        "POST", "/api/v1/studio/workbench/sync-ledger", "", b"{}", ws
    )
    assert status == 200, body
    assert body["ok"] is True
    assert body["commander"]["status"] == "succeeded"
    assert body["commander"]["ticket_id"]
    assert body["commander"]["receipt_sha256"]

    data = body["data"]
    assert data["chain_intact"] is True
    assert data["counts"]["signals_added"] == 4  # 1 pending_order + 2 views + 1 like
    assert data["counts"]["costs_added"] == 2
    assert data["counts"]["signals_duplicate"] == 0
    assert data["counts"]["costs_duplicate"] == 0

    # Ironclad invariant: unverified sponsor settlements NEVER inflate settled_revenue
    usd = data["canonical_ledger"]["USD"]
    cny = data["canonical_ledger"]["CNY"]
    assert usd["settled_revenue_minor"] == 0
    assert usd["settled_revenue_display"] == "US$0.00"
    assert usd["status_label"] == "NO_SETTLED_REVENUE_YET"
    assert usd["measured_compute_and_tool_costs_minor"] == 1550
    assert cny["settled_revenue_minor"] == 0
    assert cny["measured_compute_and_tool_costs_minor"] == 32000
    assert usd["signals_not_revenue"]["pending_order"] == 1
    assert usd["signals_not_revenue"]["view"] == 58200
    assert usd["signals_not_revenue"]["like"] == 640

    # Second run must be 100% idempotent with zero duplicates
    status2, body2 = handle_creative_workbench_bridge(
        "POST", "/api/v1/studio/workbench/sync-ledger", "", b"{}", ws
    )
    assert status2 == 200, body2
    assert body2["data"]["counts"]["signals_added"] == 0
    assert body2["data"]["counts"]["costs_added"] == 0
    assert body2["data"]["counts"]["signals_duplicate"] == 4
    assert body2["data"]["counts"]["costs_duplicate"] == 2
    assert body2["data"]["chain_intact"] is True


def test_reconcile_settlement_fail_closed_and_verified_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "reconcile-ws"
    _seed_studio_workspace(ws)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    receipt_file = ws / "artifacts" / "bank_statement_202612.csv"
    receipt_file.write_text("ref,amount,currency\nSTMT-202612-DEMO01,12800.00,CNY\n", encoding="utf-8")
    good_sha = hashlib.sha256(receipt_file.read_bytes()).hexdigest()

    # 1. Wrong SHA-256 rejected fail-closed
    bad_req = json.dumps(
        {
            "statement_path": "artifacts/bank_statement_202612.csv",
            "expected_sha256": "0" * 64,
            "provider": "bank_wire_hk",
            "external_id": "WIRE-202612-001",
            "amount_minor": 1280000,
            "currency": "CNY",
        }
    ).encode("utf-8")
    st_bad, body_bad = handle_creative_workbench_bridge(
        "POST", "/api/v1/studio/workbench/reconcile-settlement", "", bad_req, ws
    )
    assert st_bad == 400, body_bad

    # 2. Path traversal rejected fail-closed
    outside = tmp_path / "outside.csv"
    outside.write_text("secret", encoding="utf-8")
    trav_req = json.dumps(
        {
            "statement_path": "../outside.csv",
            "expected_sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
            "provider": "bank_wire_hk",
            "external_id": "WIRE-202612-002",
            "amount_minor": 100,
            "currency": "CNY",
        }
    ).encode("utf-8")
    st_trav, body_trav = handle_creative_workbench_bridge(
        "POST", "/api/v1/studio/workbench/reconcile-settlement", "", trav_req, ws
    )
    assert st_trav == 400, body_trav

    # 3. Genuine verified provider statement succeeds and updates canonical RevenueLedger
    good_req = json.dumps(
        {
            "statement_path": "artifacts/bank_statement_202612.csv",
            "expected_sha256": good_sha,
            "provider": "bank_wire_hk",
            "external_id": "WIRE-202612-001",
            "amount_minor": 1280000,
            "currency": "CNY",
            "product_ref": "CAMP-ACME-01",
        }
    ).encode("utf-8")
    st_ok, body_ok = handle_creative_workbench_bridge(
        "POST", "/api/v1/studio/workbench/reconcile-settlement", "", good_req, ws
    )
    assert st_ok == 200, body_ok
    summary = body_ok["data"]["canonical_ledger_summary"]
    assert summary["settled_revenue_minor"] == 1280000
    assert summary["verified_settlements"] == 1
    assert summary["status_label"] == "COMMERCIALLY_VALIDATED"
    assert summary["chain_intact"] is True


def test_unified_status_api_http_get_post_and_kill_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = tmp_path / "http-ws"
    _seed_studio_workspace(ws)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    server, token = create_status_server(
        task_db=ws / "data" / "tasks" / "muse.sqlite3",
        progress_db=ws / "data" / "tasks" / "muse.sqlite3",
        capability_db=ws / "data" / "capabilities.sqlite3",
        products_dir=ws / "data" / "products",
    )
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        # Unauthenticated rejected
        code_unauth, _ = _http_json(base, "/api/v1/studio/workbench/snapshot")
        assert code_unauth == 401

        # Authenticated GET views all return 200
        for ep in (
            "/api/v1/studio/workbench/snapshot",
            "/api/v1/studio/workbench/runs",
            "/api/v1/studio/workbench/revenue",
            "/api/v1/studio/workbench/pnl",
            "/api/v1/studio/workbench/receivables",
            "/api/v1/studio/workbench/cockpit",
            "/api/v1/studio/workbench/calendar",
            "/api/v1/studio/workbench/feedback",
            "/api/v1/studio/workbench/doctor",
            "/api/v1/studio/workbench/audit",
        ):
            code, body = _http_json(base, ep, token=token)
            assert code == 200, f"{ep} -> {code}: {body}"
            assert body["ok"] is True

        # POST feedback -> persists creative_performance_loop AND mirrors into RevenueLedger
        code_fb, body_fb = _http_json(
            base,
            "/api/v1/studio/workbench/feedback",
            method="POST",
            token=token,
            payload={"topic": "本地视频管线复盘", "platform": "youtube", "views": 1500, "likes": 120},
        )
        assert code_fb == 200, body_fb
        assert body_fb["commander"]["status"] == "succeeded"
        assert body_fb["data"]["chain_intact"] is True

        # POST cost -> persists creative_project_pnl AND mirrors into RevenueLedger
        code_cost, body_cost = _http_json(
            base,
            "/api/v1/studio/workbench/costs",
            method="POST",
            token=token,
            payload={
                "ref_code": "STMT-202612-DEMO01",
                "category": "music_license",
                "amount": 49.0,
                "currency": "USD",
                "note": "licensed bgm",
            },
        )
        assert code_cost == 200, body_cost
        assert body_cost["commander"]["status"] == "succeeded"

        # POST generate -> creates jailed studio delivery pack under Commander ticket
        code_gen, body_gen = _http_json(
            base,
            "/api/v1/studio/workbench/generate",
            method="POST",
            token=token,
            payload={"topic": "12GB 显存本地工作流", "generate_covers": False, "llm_endpoint": "none"},
        )
        assert code_gen == 200, body_gen
        assert body_gen["commander"]["status"] == "succeeded"
        rel_dir = body_gen["data"]["rel_dir"]
        assert (ws / "artifacts" / rel_dir / "creative_pack.json").is_file()

        # Verify RevenueLedger reflects mirrored signals & costs with settled_revenue == 0
        with RevenueLedger(ws / "data" / "commerce" / "revenue-ledger.sqlite3") as ledger:
            usd_sum = ledger.summary("USD")
            assert usd_sum["settled_revenue_minor"] == 0
            assert usd_sum["measured_compute_and_tool_costs_minor"] == 6450  # 15.50 + 49.00
            assert usd_sum["signals_not_revenue"]["view"] == 59700  # 50000 + 8200 + 1500
            assert usd_sum["signals_not_revenue"]["like"] == 760  # 640 + 120
            assert usd_sum["chain_intact"] is True

        # Kill Switch blocks POST with HTTP 409
        (ws / "data" / "commander" / "KILL_SWITCH").write_text("engaged-by-phase1-test\n", encoding="utf-8")
        code_kill, body_kill = _http_json(
            base,
            "/api/v1/studio/workbench/sync-ledger",
            method="POST",
            token=token,
            payload={},
        )
        assert code_kill == 409, f"expected 409, got {code_kill}: {body_kill}"
        assert body_kill.get("error") == "commander gate closed"
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=5)


def test_legacy_workbench_bridge_status_and_unified_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ws = tmp_path / "cli-ws"
    _seed_studio_workspace(ws)
    monkeypatch.setenv("MUSE_COMMANDER_ROOT", str(ws / "data" / "commander"))

    # Legacy standalone workbench exposes read-only /api/bridge-status pointing to MuseCommander
    srv = create_workbench_server(host="127.0.0.1", port=0, workspace_root=ws)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        with urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/bridge-status", timeout=10) as resp:
            assert resp.status == 200
            snap = json.loads(resp.read().decode("utf-8"))
        assert snap["authority"]["control_plane"] == "MuseCommander"
        assert snap["authority"]["canonical_api_prefix"] == "/api/v1/studio/workbench/"
        assert snap["studio_sponsor_pipeline"]["is_settled_revenue"] is False
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=5)

    # Unified CLI `muse studio-bridge` works end-to-end
    rc1 = muse_cli.main(["studio-bridge", "--workspace", str(ws), "snapshot"])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["ok"] is True
    assert out1["snapshot"]["authority"]["control_plane"] == "MuseCommander"

    rc2 = muse_cli.main(["studio-bridge", "--workspace", str(ws), "sync-ledger"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["ok"] is True
    assert out2["commander"]["status"] == "succeeded"
    assert out2["data"]["canonical_ledger"]["USD"]["settled_revenue_minor"] == 0
