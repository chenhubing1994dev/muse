"""V31 tests: Data-Driven Media Rate Card & Periodic Studio Executive Management Brief."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_exec_brief import build_executive_brief
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_media_ratecard import build_media_ratecard
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_release_gate import evaluate_release_gate
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.creative_studio_backup import export_studio_backup
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_workbench import create_workbench_server


def _seed_commercial_project(root: Path, name: str, *, views: int = 36000, client: str = "Zenith Tech") -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "creative_pack.json").write_text(
        json.dumps({"topic": f"{client} 深度实测", "style": "editorial", "quality_audit": {"compliant": True, "score": 95.0}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (d / "studio_preview.html").write_text("<html>preview</html>", encoding="utf-8")
    (d / "master.mp4").write_bytes(b"\x00" * 8192)
    (d / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nMuse\n", encoding="utf-8")
    (d / "cover_main.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    am = d / "audio_master"
    am.mkdir(exist_ok=True)
    (am / "audio_master_report.json").write_text(json.dumps({"after_metrics": {"integrated_lufs": -14.0}}), encoding="utf-8")
    evaluate_release_gate(d, write_files=True)
    issue_delivery_certificate(d, client=client)
    record_publish_receipt(
        d,
        platform="bilibili",
        post_url=f"https://b23.tv/{name}",
        published_at="2026-12-10T10:00:00+00:00",
        views=views,
        likes=int(views * 0.08),
    )
    build_sponsor_settlement(d, sponsor_name=client, base_fee=8000.0, cpm_rate=25.0, currency="CNY")
    return d


def test_media_ratecard_calibration_tiers_override_and_verify(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_commercial_project(art, "proj_rc1", views=40000, client="Zenith Tech")

    rc_out = art / "studio_ratecard"
    card = build_media_ratecard(art, studio_name="Muse Lab", currency="CNY", output_dir=rc_out)
    assert card["schema"] == "muse_media_ratecard_v31"
    assert card["pricing_basis"]["ecpm_source"] == "historical_settlements_CNY"
    assert card["pricing_basis"]["effective_ecpm"] > 100.0
    assert card["benchmarks"]["avg_views_per_receipt"] == 40000
    assert len(card["packages"]) == 4
    prices = [p["list_price"] for p in card["packages"]]
    assert prices == sorted(prices) and prices[0] < prices[1] < prices[2] < prices[3]
    assert len(card["addons"]) == 4

    ver = verify_delivery_directory(rc_out)
    assert ver["sha256_all_ok"] is True

    # Manual override in USD works cleanly
    usd_card = build_media_ratecard(art, currency="USD", base_ecpm=45.0, output_dir=None)
    assert usd_card["currency"] == "USD"
    assert usd_card["pricing_basis"]["ecpm_source"] == "manual_override"
    assert usd_card["pricing_basis"]["effective_ecpm"] == 45.0


def test_executive_brief_all_period_filtering_grade_and_verify(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_commercial_project(art, "proj_eb1", views=30000, client="Horizon AI")
    (art / "studio_memory").mkdir(parents=True, exist_ok=True)
    (art / "studio_memory" / "brand_glossary.json").write_text(json.dumps({"canonical_terms": {}}), encoding="utf-8")
    export_studio_backup(art, label="eb_ok")

    eb_out = art / "studio_exec_brief"
    brief_all = build_executive_brief(art, period="all", studio_name="Muse Lab", output_dir=eb_out)
    assert brief_all["schema"] == "muse_exec_brief_v31"
    assert brief_all["scorecard"]["health_grade"] in {"A+", "A", "B"}
    assert brief_all["scorecard"]["composite_score"] >= 80.0
    assert brief_all["commercial"]["period_ready_count"] == 1
    assert brief_all["commercial"]["period_views"] == 30000
    assert len(brief_all["strategic_priorities"]) >= 1
    ver = verify_delivery_directory(eb_out)
    assert ver["sha256_all_ok"] is True

    # Matching month period returns the 2026-12 receipt views accurately
    brief_dec = build_executive_brief(art, period="2026-12", output_dir=None)
    assert brief_dec["commercial"]["period_receipts_count"] == 1
    assert brief_dec["commercial"]["period_views"] == 30000

    # Non-matching month period returns 0 period statements and 0 period views
    brief_empty = build_executive_brief(art, period="2025-01", output_dir=None)
    assert brief_empty["commercial"]["period_statements_count"] == 0
    assert brief_empty["commercial"]["period_views"] == 0


def test_v31_workbench_api_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_commercial_project(art, "wb_v31", views=25000, client="Orbit Corp")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/ratecard") as r_get_rc:
            grc = json.loads(r_get_rc.read().decode("utf-8"))
            assert grc["schema"] == "muse_media_ratecard_v31"

        req_rc = urllib.request.Request(
            f"{base}/api/ratecard",
            data=json.dumps({"currency": "CNY"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rc) as rrc:
            drc = json.loads(rrc.read().decode("utf-8"))
            assert drc["ratecard_url"].endswith("/MEDIA_RATECARD.html")

        with urllib.request.urlopen(f"{base}/api/exec-brief") as r_get_eb:
            geb = json.loads(r_get_eb.read().decode("utf-8"))
            assert geb["schema"] == "muse_exec_brief_v31"

        req_eb = urllib.request.Request(
            f"{base}/api/exec-brief",
            data=json.dumps({"period": "all"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_eb) as reb:
            deb = json.loads(reb.read().decode("utf-8"))
            assert deb["brief_url"].endswith("/EXECUTIVE_BRIEF.html")
    finally:
        server.shutdown()
        server.server_close()

    cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
    dash_files = {d["filename"] for d in cockpit["dashboards"]}
    assert "MEDIA_RATECARD.html" in dash_files
    assert "EXECUTIVE_BRIEF.html" in dash_files

    digest = build_studio_ops_digest(art)
    assert digest["kpis"]["media_ratecards"] >= 1
    assert digest["kpis"]["exec_briefs"] >= 1
