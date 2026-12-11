"""V29 tests: Commercial Delivery Revision Diff & Studio Health Watchdog / Regression Tracker."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_delivery_diff import compare_deliveries, main as diff_main
from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import record_publish_receipt
from muse.creative_studio_backup import export_studio_backup
from muse.creative_studio_cockpit import build_studio_cockpit
from muse.creative_studio_watch import main as watch_main, run_studio_watch
from muse.creative_studio_workbench import create_workbench_server


def _seed_delivery(
    root: Path,
    name: str,
    *,
    lufs: float = -14.0,
    include_mp4: bool = True,
    include_srt_cover: bool = True,
    topic: str = "本地AI工作流实测",
) -> Path:
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "creative_pack.json").write_text(
        json.dumps({"topic": topic, "style": "editorial", "quality_audit": {"compliant": True, "score": 92.0}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (d / "studio_preview.html").write_text("<html>preview</html>", encoding="utf-8")
    if include_mp4:
        (d / "master.mp4").write_bytes(b"\x00" * 8192)
    if include_srt_cover:
        (d / "subtitles.srt").write_text(
            "1\n00:00:00,000 --> 00:00:02,000\nMuse Studio\n\n2\n00:00:02,000 --> 00:00:04,000\nRevision OK\n",
            encoding="utf-8",
        )
        (d / "cover_main.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    am = d / "audio_master"
    am.mkdir(exist_ok=True)
    (am / "audio_master_report.json").write_text(
        json.dumps({"after_metrics": {"integrated_lufs": lufs}}),
        encoding="utf-8",
    )
    return d


def test_delivery_diff_improved_regression_strict_and_readonly(tmp_path: Path) -> None:
    v1 = _seed_delivery(tmp_path, "proj_v1", lufs=-21.5, include_srt_cover=False)
    v2 = _seed_delivery(tmp_path, "proj_v2", lufs=-14.1, include_srt_cover=True)

    # Read-only comparison (output_dir=None) writes nothing into v1 or v2
    r_mem = compare_deliveries(v1, v2, output_dir=None)
    assert r_mem["schema"] == "muse_delivery_diff_v29"
    assert r_mem["revision_verdict"] == "IMPROVED"
    assert r_mem["gate_diff"]["score_delta"] > 0
    assert r_mem["gate_diff"]["improvements_count"] >= 2
    assert r_mem["audio_diff"]["drift_improved"] is True
    assert r_mem["media_diff"]["base_srt_cues"] == 0
    assert r_mem["media_diff"]["revised_srt_cues"] == 2
    assert not (v1 / "release_gate").exists()
    assert not (v2 / "release_gate").exists()

    # Exporting diff report to dedicated output_dir passes SHA-256 verify
    out_diff = tmp_path / "diff_out"
    r_out = compare_deliveries(v1, v2, label_base="v1 初剪", label_revised="v2 终版", output_dir=out_diff)
    assert r_out["revision_verdict"] == "IMPROVED"
    ver = verify_delivery_directory(out_diff)
    assert ver["sha256_all_ok"] is True

    # Reverse comparison (v2 -> v1) detects regression and fails --strict with exit code 2
    rc_strict = diff_main([str(v2), str(v1), "--output-dir", str(tmp_path / "diff_reg"), "--strict"])
    assert rc_strict == 2

    # Self comparison is UNCHANGED
    r_same = compare_deliveries(v2, v2, output_dir=None)
    assert r_same["revision_verdict"] == "UNCHANGED"
    assert r_same["file_diff"]["added_count"] == 0
    assert r_same["file_diff"]["modified_count"] == 0


def test_studio_watch_baseline_regression_drift_and_backup_alerts(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    proj = _seed_delivery(art, "proj_watch", lufs=-14.0)
    (art / "studio_memory").mkdir(parents=True, exist_ok=True)
    (art / "studio_memory" / "brand_glossary.json").write_text(json.dumps({"canonical_terms": {}}), encoding="utf-8")

    issue_delivery_certificate(proj, client="Client A")
    record_publish_receipt(proj, platform="bilibili", post_url="https://b23.tv/v29ok", views=15000, likes=1200)
    export_studio_backup(art, label="fresh")

    # Pass 1: everything healthy -> 0 critical, 0 warning -> HEALTHY
    w1 = run_studio_watch(art)
    assert w1["schema"] == "muse_studio_watch_v29"
    assert w1["watch_status"] == "HEALTHY"
    assert w1["summary"]["critical_alerts"] == 0
    assert w1["summary"]["warning_alerts"] == 0
    assert w1["history_count"] == 1
    ver = verify_delivery_directory(art / "studio_watch")
    assert ver["sha256_all_ok"] is True

    # Now mutate project: break audio loudness & remove MP4 -> triggers BOTH PROJECT_REGRESSION & RECEIPT_CERT_DRIFT!
    (proj / "master.mp4").unlink()
    (proj / "audio_master" / "audio_master_report.json").write_text(
        json.dumps({"after_metrics": {"integrated_lufs": -24.0}}),
        encoding="utf-8",
    )

    w2 = run_studio_watch(art)
    assert w2["watch_status"] == "CRITICAL"
    assert w2["history_count"] == 2
    codes = {a["code"] for a in w2["alerts"]}
    assert "PROJECT_REGRESSION" in codes
    assert "RECEIPT_CERT_DRIFT" in codes
    assert "NOGO_BACKLOG" in codes
    assert len(w2["delta_vs_previous"]["regressed_projects"]) == 1

    # CLI --strict exits with code 2 when CRITICAL
    assert watch_main([str(art), "--strict"]) == 2


def test_v29_workbench_api_traversal_cockpit_and_digest(tmp_path: Path) -> None:
    art = tmp_path / "artifacts"
    _seed_delivery(art, "ep_v1", lufs=-20.0, include_srt_cover=False)
    _seed_delivery(art, "ep_v2", lufs=-14.0, include_srt_cover=True)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # 1. GET /api/studio-watch before run -> UNINITIALIZED
        with urllib.request.urlopen(f"{base}/api/studio-watch") as r0:
            u0 = json.loads(r0.read().decode("utf-8"))
            assert u0["watch_status"] == "UNINITIALIZED"

        # 2. POST /api/studio-watch
        req_w = urllib.request.Request(
            f"{base}/api/studio-watch",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_w) as rw:
            dw = json.loads(rw.read().decode("utf-8"))
            assert dw["schema"] == "muse_studio_watch_v29"
            assert dw["watch_url"].endswith("/STUDIO_WATCH_REPORT.html")

        # 3. POST /api/diff-delivery
        req_d = urllib.request.Request(
            f"{base}/api/diff-delivery",
            data=json.dumps({"base_dir": "ep_v1", "revised_dir": "ep_v2"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_d) as rd:
            dd = json.loads(rd.read().decode("utf-8"))
            assert dd["revision_verdict"] == "IMPROVED"
            assert dd["diff_url"].endswith("/REVISION_DIFF.html")

        # 4. Path traversal guard on /api/diff-delivery -> 403
        req_bad = urllib.request.Request(
            f"{base}/api/diff-delivery",
            data=json.dumps({"base_dir": "../outside", "revised_dir": "ep_v2"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req_bad)
        assert exc_info.value.code == 403
    finally:
        server.shutdown()
        server.server_close()

    # Cockpit links both STUDIO_WATCH_REPORT.html and REVISION_DIFF.html
    cockpit = build_studio_cockpit(art, output_dir=art / "studio_cockpit")
    dash_files = {d["filename"] for d in cockpit["dashboards"]}
    assert "STUDIO_WATCH_REPORT.html" in dash_files
    assert "REVISION_DIFF.html" in dash_files

    # Ops Digest counts V29 artifacts
    digest = build_studio_ops_digest(art)
    assert digest["kpis"]["delivery_diffs"] >= 1
    assert digest["kpis"]["studio_watch_runs"] >= 1
