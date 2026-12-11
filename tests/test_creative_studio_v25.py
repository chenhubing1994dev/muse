"""V25 tests: ROI-driven Sprint Blueprint & Certified Sponsor Commercial Settlement."""
from __future__ import annotations

import csv
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_sprint_blueprint import build_sprint_blueprint
from muse.creative_studio_workbench import create_workbench_server


def _seed_project(
    root: Path,
    name: str,
    *,
    topic: str,
    style: str = "contrarian",
    persona: str = "cantonese_pro",
) -> Path:
    proj = root / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": topic,
                "style": style,
                "persona": persona,
                "language": "zh-HK",
                "title_card": topic,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (proj / "script.txt").write_text(f"口播脚本：{topic}\n", encoding="utf-8")
    return proj


def test_roi_driven_sprint_blueprint_dedup_csv_readonly_and_verify(tmp_path: Path) -> None:
    p1 = _seed_project(
        tmp_path,
        "proj_winner",
        topic="90% 创作者做 本地AI剪片 都踩过的 3 个隐形效率黑洞",
        style="contrarian",
        persona="host_hk",
    )
    issue_delivery_certificate(p1)
    record_publish_receipt(
        p1,
        platform="bilibili",
        post_url="https://www.bilibili.com/video/BV1win25",
        views=60000,
        likes=5000,
        comments=700,
        shares=500,
        saves=1500,
        completion_rate_pct=57.0,
    )

    before_p1 = sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*"))
    out_dir = tmp_path / "sprint_blueprint"
    bp = build_sprint_blueprint(
        tmp_path,
        niche="本地AI剪片",
        episodes=4,
        start_date="2026-12-15",
        cadence_days=3,
        output_dir=out_dir,
    )
    assert bp["schema"] == "muse_sprint_blueprint_v25"
    assert bp["attribution"]["data_driven"] is True
    assert bp["attribution"]["primary_style"] == "contrarian"
    assert bp["attribution"]["primary_persona"] == "host_hk"
    assert bp["attribution"]["priority_platforms"][0] == "bilibili"
    assert bp["episodes_count"] == 4
    # First episode avoids exact duplicate of already-published topic
    assert "升级复盘篇" in bp["episodes"][0]["working_title"]
    # Portfolio includes both core winners and at least 1 A/B challenger slot
    roles = [ep["slot_role"] for ep in bp["episodes"]]
    assert "core_winner" in roles and "ab_challenger" in roles
    assert bp["episodes"][1]["scheduled_date"] == "2026-12-18"

    # CSV queue has header + 4 rows
    csv_path = out_dir / "sprint_batch_queue.csv"
    rows = list(csv.DictReader(csv_path.read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == 4
    assert rows[0]["style"] == "contrarian"

    # Read-only guarantee + SHA-256 verification
    assert sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*")) == before_p1
    ver = verify_delivery_directory(out_dir)
    assert ver["sha256_all_ok"] is True


def test_sponsor_settlement_financials_sla_and_tamper_hold(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path, "proj_sponsor", topic="高端 NAS 本地渲染实测")
    issue_delivery_certificate(proj, issuer="Muse Tech Lab", client="Acme Hardware")
    record_publish_receipt(
        proj,
        platform="bilibili",
        post_url="https://www.bilibili.com/video/BV1spn01",
        views=30000,
        likes=2400,
        comments=300,
        shares=200,
        saves=800,
        completion_rate_pct=55.0,
    )
    record_publish_receipt(
        proj,
        platform="douyin",
        post_url="https://www.douyin.com/video/7500001",
        views=20000,
        likes=1500,
        comments=180,
        shares=120,
        saves=300,
        completion_rate_pct=49.0,
    )

    # 1. Verified delivery with 50,000 views, CPM 40 -> raw bonus 2,000 capped at 1,500; + 8,000 base = 9,500; + 6% tax = 570 -> 10,070
    stmt = build_sponsor_settlement(
        proj,
        sponsor_name="Acme Hardware Ltd.",
        base_fee=8000.0,
        cpm_rate=40.0,
        bonus_cap=1500.0,
        currency="CNY",
        tax_rate_pct=6.0,
        min_views_kpi=40000,
    )
    assert stmt["schema"] == "muse_sponsor_settlement_v25"
    assert stmt["settlement_status"] == "READY_FOR_INVOICE"
    assert stmt["proof_of_delivery"]["verified_views"] == 50000
    assert stmt["financials"]["performance_bonus"] == 1500.0
    assert stmt["financials"]["subtotal"] == 9500.0
    assert stmt["financials"]["tax_amount"] == 570.0
    assert stmt["financials"]["grand_total"] == 10070.0

    ver = verify_delivery_directory(proj / "sponsor_settlement")
    assert ver["sha256_all_ok"] is True

    # 2. KPI shortfall triggers HOLD_DISCREPANCY
    stmt_short = build_sponsor_settlement(
        proj,
        sponsor_name="Acme Hardware Ltd.",
        base_fee=8000.0,
        min_views_kpi=100000,
        output_dir=tmp_path / "settle_shortfall",
    )
    assert stmt_short["settlement_status"] == "HOLD_DISCREPANCY"

    # 3. Single-byte local file tampering triggers HOLD_DISCREPANCY
    (proj / "script.txt").write_text("口播脚本：篡改内容\n", encoding="utf-8")
    stmt_tamper = build_sponsor_settlement(
        proj,
        sponsor_name="Acme Hardware Ltd.",
        base_fee=8000.0,
        output_dir=tmp_path / "settle_tamper",
    )
    assert stmt_tamper["settlement_status"] == "HOLD_DISCREPANCY"
    assert stmt_tamper["proof_of_delivery"]["certificate_valid"] is False


def test_v25_workbench_blueprint_sponsor_api_traversal_and_digest(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    proj = _seed_project(art_root, "proj_v25", topic="工作台 V25 闭环测试", style="editorial", persona="studio_lead")
    issue_delivery_certificate(proj)
    record_publish_receipt(
        proj,
        platform="youtube",
        post_url="https://youtu.be/v25wb",
        views=22000,
        likes=1800,
        comments=220,
        completion_rate_pct=54.0,
    )

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        # 1. GET & POST /api/blueprint
        with urllib.request.urlopen(f"{base}/api/blueprint", timeout=10) as resp:
            bp_get = json.loads(resp.read().decode("utf-8"))
        assert bp_get["attribution"]["data_driven"] is True

        req_bp = urllib.request.Request(
            f"{base}/api/blueprint",
            data=json.dumps({"niche": "粤语科技工作流", "episodes": 3}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_bp, timeout=10) as resp:
            bp_post = json.loads(resp.read().decode("utf-8"))
        assert bp_post["episodes_count"] == 3
        assert bp_post["blueprint_url"].endswith("SPRINT_BLUEPRINT.html")
        assert bp_post["csv_url"].endswith("sprint_batch_queue.csv")

        # 2. POST /api/sponsor-settle
        req_sp = urllib.request.Request(
            f"{base}/api/sponsor-settle",
            data=json.dumps(
                {
                    "rel_dir": "proj_v25",
                    "sponsor_name": "Nova Tech",
                    "base_fee": 6000,
                    "cpm_rate": 25,
                    "tax_rate_pct": 6,
                    "min_views_kpi": 15000,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_sp, timeout=10) as resp:
            sp_data = json.loads(resp.read().decode("utf-8"))
        assert sp_data["settlement_status"] == "READY_FOR_INVOICE"
        assert sp_data["financials"]["performance_bonus"] == 550.0
        assert sp_data["settlement_url"].endswith("SPONSOR_SETTLEMENT.html")

        # 3. Path traversal must return 403 Forbidden
        req_bad = urllib.request.Request(
            f"{base}/api/sponsor-settle",
            data=json.dumps({"rel_dir": "../escape", "sponsor_name": "Evil", "base_fee": 100}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req_bad, timeout=10)
            raise AssertionError("Expected 403 for path traversal")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["sprint_blueprints"] == 1
    assert digest["kpis"]["sponsor_settlements"] == 1
