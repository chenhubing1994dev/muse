"""V26 tests: Studio-wide multi-currency revenue ledger & commercial asset rights clearance."""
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
from muse.creative_revenue_ledger import build_studio_revenue_ledger
from muse.creative_rights_clearance import audit_delivery_rights
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_studio_workbench import create_workbench_server


def _seed_project(root: Path, name: str, *, topic: str) -> Path:
    proj = root / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "creative_pack.json").write_text(
        json.dumps({"topic": topic, "style": "editorial", "quality_audit": {"compliant": True}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (proj / "script.txt").write_text(f"脚本：{topic}\n", encoding="utf-8")
    return proj


def test_revenue_ledger_multi_currency_ecpm_csv_readonly_and_verify(tmp_path: Path) -> None:
    p1 = _seed_project(tmp_path, "deal_cny_1", topic="国产品牌商单 A")
    issue_delivery_certificate(p1)
    record_publish_receipt(p1, platform="bilibili", post_url="https://b23.tv/cny1", views=40000, likes=3200)
    build_sponsor_settlement(p1, sponsor_name="Alpha Tech", base_fee=10000.0, cpm_rate=25.0, currency="CNY", tax_rate_pct=6.0)

    p2 = _seed_project(tmp_path, "deal_usd_1", topic="Overseas SaaS Review")
    issue_delivery_certificate(p2)
    record_publish_receipt(p2, platform="youtube", post_url="https://youtu.be/usd1", views=20000, likes=1500)
    build_sponsor_settlement(p2, sponsor_name="GlobalCloud Inc.", base_fee=2000.0, cpm_rate=10.0, currency="USD", min_views_kpi=50000)

    before_p1 = sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*"))
    out_dir = tmp_path / "studio_revenue"
    ledger = build_studio_revenue_ledger(tmp_path, output_dir=out_dir)

    assert ledger["schema"] == "muse_studio_revenue_v26"
    assert ledger["summary"]["statements_count"] == 2
    assert ledger["summary"]["ready_for_invoice_count"] == 1
    assert ledger["summary"]["hold_discrepancy_count"] == 1
    assert ledger["summary"]["currencies"] == ["CNY", "USD"]

    cny = ledger["by_currency"]["CNY"]
    assert cny["ready_total"] == 11660.0  # (10000 + 1000) * 1.06
    assert cny["effective_ecpm"] == 275.0  # 11000 / 40

    usd = ledger["by_currency"]["USD"]
    assert usd["hold_total"] == 2200.0  # KPI shortfall 20k < 50k
    assert usd["ready_total"] == 0.0

    # CSV export has 2 rows + read-only guarantee + SHA-256 check
    rows = list(csv.DictReader((out_dir / "studio_revenue_ledger.csv").read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == 2
    assert sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*")) == before_p1
    ver = verify_delivery_directory(out_dir)
    assert ver["sha256_all_ok"] is True


def test_rights_clearance_disclosure_and_third_party_bgm_review(tmp_path: Path) -> None:
    # 1. Procedural BGM + local TTS audio master -> CLEARED_WITH_DISCLOSURE
    p_ok = _seed_project(tmp_path, "proj_cleared", topic="原创实测视频")
    (p_ok / "audio_master").mkdir()
    (p_ok / "audio_master" / "audio_master_report.json").write_text(json.dumps({"after_metrics": {"integrated_lufs": -14.0}}), encoding="utf-8")
    (p_ok / "bgm_mixed").mkdir()
    (p_ok / "bgm_mixed" / "bgm_mix_manifest.json").write_text(json.dumps({"bgm_track": "starter_lofi_bed.wav"}), encoding="utf-8")

    r_ok = audit_delivery_rights(p_ok, rights_holder="Muse Lab")
    assert r_ok["schema"] == "muse_rights_clearance_v26"
    assert r_ok["clearance_status"] == "CLEARED_WITH_DISCLOSURE"
    assert r_ok["summary"]["ai_voice_used"] is True
    assert r_ok["summary"]["needs_review_assets"] == 0
    assert "合成配音" in r_ok["disclosure_notices"]["zh"]
    ver = verify_delivery_directory(p_ok / "rights_clearance")
    assert ver["sha256_all_ok"] is True

    # 2. Unverified external third-party BGM -> REVIEW_REQUIRED
    p_ext = _seed_project(tmp_path, "proj_ext_bgm", topic="外部配乐测试")
    (p_ext / "bgm_mixed").mkdir()
    (p_ext / "bgm_mixed" / "bgm_mix_manifest.json").write_text(json.dumps({"bgm_track": "commercial_pop_hit.mp3"}), encoding="utf-8")
    r_ext = audit_delivery_rights(p_ext)
    assert r_ext["clearance_status"] == "REVIEW_REQUIRED"
    assert r_ext["summary"]["needs_review_assets"] == 1


def test_v26_workbench_revenue_rights_api_traversal_and_digest(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    proj = _seed_project(art_root, "proj_v26", topic="工作台 V26 闭环测试")
    issue_delivery_certificate(proj)
    record_publish_receipt(proj, platform="bilibili", post_url="https://b23.tv/v26", views=10000, likes=900)
    build_sponsor_settlement(proj, sponsor_name="Zen Brand", base_fee=5000.0, currency="CNY")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        with urllib.request.urlopen(f"{base}/api/revenue", timeout=10) as resp:
            rev_get = json.loads(resp.read().decode("utf-8"))
        assert rev_get["summary"]["statements_count"] == 1

        req_rev = urllib.request.Request(f"{base}/api/revenue", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req_rev, timeout=10) as resp:
            rev_post = json.loads(resp.read().decode("utf-8"))
        assert rev_post["revenue_url"].endswith("STUDIO_REVENUE_LEDGER.html")
        assert rev_post["csv_url"].endswith("studio_revenue_ledger.csv")

        req_rt = urllib.request.Request(
            f"{base}/api/rights-audit",
            data=json.dumps({"rel_dir": "proj_v26", "rights_holder": "Muse Studio"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rt, timeout=10) as resp:
            rt_data = json.loads(resp.read().decode("utf-8"))
        assert rt_data["clearance_status"] == "CLEARED_FOR_COMMERCIAL"
        assert rt_data["rights_url"].endswith("RIGHTS_CLEARANCE_PACK.html")

        req_bad = urllib.request.Request(
            f"{base}/api/rights-audit",
            data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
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
    assert digest["kpis"]["revenue_ledgers"] == 1
    assert digest["kpis"]["rights_clearances"] == 1
