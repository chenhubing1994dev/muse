"""V24 tests: Multi-platform publish receipt ledger + certificate binding & cross-campaign ROI engine."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import (
    list_publish_receipts,
    record_publish_receipt,
    verify_publish_receipts,
)
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_studio_roi import build_studio_roi_report
from muse.creative_studio_workbench import create_workbench_server


def _seed_project(
    root: Path,
    name: str,
    *,
    topic: str,
    style: str = "editorial",
    persona: str = "cantonese_tech_host",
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
    (proj / "script.txt").write_text(f"口播稿：{topic}\n", encoding="utf-8")
    return proj


def test_publish_receipt_cert_binding_idempotent_update_and_drift_detection(tmp_path: Path) -> None:
    proj = _seed_project(tmp_path, "proj_certified", topic="本地双画幅自动化流水线")
    cert = issue_delivery_certificate(proj, issuer="Muse QA", client="Partner A")

    # 1. Record first receipt (alias normalized: 抖音 -> douyin)
    r1 = record_publish_receipt(
        proj,
        platform="抖音",
        post_url="https://www.douyin.com/video/700001",
        views=10000,
        likes=800,
        comments=120,
        shares=60,
        saves=140,
        completion_rate_pct=48.5,
        avg_watch_sec=26.4,
    )
    assert r1["schema"] == "muse_publish_receipts_v24"
    assert r1["totals"]["receipt_count"] == 1
    assert r1["totals"]["certified_count"] == 1
    assert r1["latest_receipt"]["platform"] == "douyin"
    assert r1["latest_receipt"]["revision"] == 1
    assert r1["latest_receipt"]["certificate_root_fingerprint"] == cert["root_fingerprint_sha256"]
    assert r1["latest_receipt"]["engagements"] == 1120
    assert r1["latest_receipt"]["engagement_rate_pct"] == 11.2

    # 2. Re-record same (platform, url) idempotently with fresher metrics -> revision 2, still 1 receipt
    r2 = record_publish_receipt(
        proj,
        platform="douyin",
        post_url="https://www.douyin.com/video/700001",
        views=25000,
        likes=2100,
        comments=300,
        shares=200,
        saves=400,
        completion_rate_pct=52.0,
    )
    assert r2["totals"]["receipt_count"] == 1
    assert r2["latest_receipt"]["revision"] == 2
    assert r2["totals"]["total_views"] == 25000

    # 3. Verify SHA-256 manifest on publish_receipts/ AND live certificate binding
    ver_sha = verify_delivery_directory(proj / "publish_receipts")
    assert ver_sha["sha256_all_ok"] is True
    assert ver_sha["sha256_manifests_checked"] == 1

    ver_rcpt = verify_publish_receipts(proj)
    assert ver_rcpt["all_verified"] is True
    assert ver_rcpt["verified_count"] == 1
    assert ver_rcpt["mismatches"] == []

    # 4. Simulate post-publish single-byte local drift -> must fail verification cleanly
    (proj / "script.txt").write_text("口播稿：被篡改的内容\n", encoding="utf-8")
    ver_drift = verify_publish_receipts(proj)
    assert ver_drift["all_verified"] is False
    assert len(ver_drift["mismatches"]) == 1
    assert "script.txt" in ver_drift["mismatches"][0]["tampered_files"]


def test_studio_roi_multi_dimension_attribution_readonly_and_verify(tmp_path: Path) -> None:
    p1 = _seed_project(tmp_path, "proj_a", topic="粤语 AI 剪片实测", style="contrarian", persona="host_alpha")
    issue_delivery_certificate(p1)
    record_publish_receipt(
        p1,
        platform="bilibili",
        post_url="https://www.bilibili.com/video/BV1test001",
        views=80000,
        likes=6400,
        comments=900,
        shares=700,
        saves=2000,
        completion_rate_pct=58.0,
    )
    record_publish_receipt(
        p1,
        platform="xiaohongshu",
        post_url="https://www.xiaohongshu.com/explore/abc001",
        views=12000,
        likes=900,
        comments=110,
        shares=80,
        saves=350,
        completion_rate_pct=46.0,
    )

    # Uncertified project with lower views to exercise warning + attribution ranking
    p2 = _seed_project(tmp_path, "proj_b", topic="基础入门教程", style="tutorial", persona="host_beta")
    record_publish_receipt(
        p2,
        platform="douyin",
        post_url="https://www.douyin.com/video/700002",
        views=320,
        likes=10,
        comments=2,
        shares=0,
        saves=3,
        completion_rate_pct=21.0,
    )

    # Snapshot p1 & p2 file counts to guarantee read-only scan
    before_p1 = sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*"))
    before_p2 = sorted(p.relative_to(p2).as_posix() for p in p2.rglob("*"))

    roi_out = tmp_path / "studio_roi"
    report = build_studio_roi_report(tmp_path, output_dir=roi_out, min_views_alert=500)
    assert report["schema"] == "muse_studio_roi_v24"
    assert report["summary"]["projects_count"] == 2
    assert report["summary"]["receipts_count"] == 3
    assert report["summary"]["certified_count"] == 2
    assert report["summary"]["top_platform"] == "bilibili"
    assert report["summary"]["top_style"] == "contrarian"
    assert report["summary"]["top_persona"] == "host_alpha"
    assert report["projects"][0]["project_name"] == "proj_a"
    assert any("未绑定 V23" in r for r in report["recommendations"])
    assert any("低于预警线" in r for r in report["recommendations"])

    # Scanned project directories remain completely untouched
    assert sorted(p.relative_to(p1).as_posix() for p in p1.rglob("*")) == before_p1
    assert sorted(p.relative_to(p2).as_posix() for p in p2.rglob("*")) == before_p2

    ver = verify_delivery_directory(roi_out)
    assert ver["sha256_all_ok"] is True
    assert (roi_out / "STUDIO_ROI_REPORT.html").is_file()

    idx = list_publish_receipts(tmp_path)
    assert idx["ledgers_found"] == 2
    assert idx["receipt_count"] == 3


def test_v24_workbench_receipt_roi_api_traversal_and_digest(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    proj = _seed_project(art_root, "proj_wb", topic="工作台 V24 闭环测试", style="editorial", persona="studio_main")
    issue_delivery_certificate(proj)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        # 1. Record receipt via POST /api/receipt-record
        req = urllib.request.Request(
            f"{base}/api/receipt-record",
            data=json.dumps(
                {
                    "rel_dir": "proj_wb",
                    "platform": "youtube",
                    "post_url": "https://youtu.be/v24test",
                    "views": 15000,
                    "likes": 1200,
                    "comments": 180,
                    "completion_rate_pct": 55.0,
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            rec_data = json.loads(resp.read().decode("utf-8"))
        assert rec_data["totals"]["receipt_count"] == 1
        assert rec_data["latest_receipt"]["certified"] is True
        assert rec_data["ledger_url"].endswith("PUBLISH_RECEIPT_LEDGER.html")

        # 2. Verify receipt via POST /api/receipt-verify
        req_ver = urllib.request.Request(
            f"{base}/api/receipt-verify",
            data=json.dumps({"rel_dir": "proj_wb"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ver, timeout=10) as resp:
            ver_data = json.loads(resp.read().decode("utf-8"))
        assert ver_data["all_verified"] is True

        # 3. GET /api/receipts and POST /api/roi
        with urllib.request.urlopen(f"{base}/api/receipts", timeout=10) as resp:
            ls_data = json.loads(resp.read().decode("utf-8"))
        assert ls_data["receipt_count"] == 1

        req_roi = urllib.request.Request(
            f"{base}/api/roi",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_roi, timeout=10) as resp:
            roi_data = json.loads(resp.read().decode("utf-8"))
        assert roi_data["summary"]["receipts_count"] == 1
        assert roi_data["roi_url"].endswith("STUDIO_ROI_REPORT.html")

        # 4. Path traversal must return 403 Forbidden
        req_bad = urllib.request.Request(
            f"{base}/api/receipt-record",
            data=json.dumps({"rel_dir": "../outside", "platform": "douyin", "post_url": "https://x.test/1"}).encode("utf-8"),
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

    # 5. Digest includes V24 KPIs
    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["publish_receipts"] == 1
    assert digest["kpis"]["roi_reports"] == 1
