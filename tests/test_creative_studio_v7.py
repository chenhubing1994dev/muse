"""Tests for V7: zero-footage kinetic motion B-roll synthesis, publish feedback learning loop, and workbench feedback API."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import pytest

from muse import creative_motion_shots as cms
from muse import creative_performance_loop as cpl
from muse import creative_studio_ops as cso
from muse import creative_studio_workbench as csw
from muse import main as muse_main


def test_synthesize_kinetic_motion_shots_real_ffmpeg(tmp_path: Path) -> None:
    res = cms.synthesize_kinetic_motion_shots(
        topic="本地工作流雙倍提速",
        output_dir=tmp_path / "kshots",
        key_points=["Qwen4 自動寫稿", "橫豎雙畫幅成片"],
        brand_tag="MUSE TECH LAB",
        theme="emerald_tech",
        seconds_per_shot=2.5,
        fps=24,
    )
    assert res["total_shots"] == 3
    for shot in res["shots"]:
        mp4 = Path(shot["path"])
        assert mp4.is_file() and mp4.stat().st_size > 5000
        assert len(shot["sha256"]) == 64

    # Verify real FFprobe sees crisp 1280x720 24fps landscape video streams
    catalog = cso.scan_shot_library([tmp_path / "kshots"], min_duration=1.5)
    assert catalog["total_clips"] == 3
    for clip in catalog["clips"]:
        assert clip["width"] == 1280 and clip["height"] == 720
        assert clip["aspect"] == "landscape"
        assert clip["duration"] >= 2.3


def test_performance_feedback_loop_cli_and_workbench_api(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ledger = tmp_path / "ledger.json"

    # Record Variant A (editorial) vs Variant B (contrarian) metrics via CLI
    rc1 = muse_main.main([
        "feedback",
        "--ledger", str(ledger),
        "--add",
        "--topic", "本地工作流提速",
        "--platform", "douyin",
        "--views", "10000",
        "--likes", "420",
        "--saves", "180",
        "--comments", "35",
        "--watch-pct", "46.5",
        "--style", "editorial",
        "--cover-variant", "A",
    ])
    assert rc1 == 0
    capsys.readouterr()

    rc2 = muse_main.main([
        "feedback",
        "--ledger", str(ledger),
        "--add",
        "--topic", "新手剪輯避坑清單",
        "--platform", "xiaohongshu",
        "--views", "12000",
        "--likes", "950",
        "--saves", "640",
        "--comments", "110",
        "--watch-pct", "61.0",
        "--style", "contrarian",
        "--cover-variant", "B",
    ])
    assert rc2 == 0
    capsys.readouterr()

    rc_rep = muse_main.main(["feedback", "--ledger", str(ledger), "--json"])
    assert rc_rep == 0
    insights = json.loads(capsys.readouterr().out)
    assert insights["total_records"] == 2
    assert insights["recommended_style"] == "contrarian"
    assert insights["recommended_cover_variant"] == "B"
    assert insights["cover_ab_comparison"]["B"]["avg_score"] > insights["cover_ab_comparison"]["A"]["avg_score"]

    # Verify Workbench /api/feedback POST + GET over real loopback HTTP
    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"{base}/api/feedback",
            data=json.dumps({
                "topic": "茶餐廳夜拍",
                "platform": "bilibili",
                "views": 8000,
                "likes": 600,
                "saves": 320,
                "comments": 45,
                "avg_watch_pct": 54.0,
                "style": "story",
                "cover_variant": "B",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=5.0) as resp:
            post_res = json.loads(resp.read().decode("utf-8"))
            assert post_res["insights"]["total_records"] == 1
        with opener.open(f"{base}/api/feedback", timeout=5.0) as resp:
            get_res = json.loads(resp.read().decode("utf-8"))
            assert get_res["recommended_style"] == "story"
            assert get_res["recommended_cover_variant"] == "B"
        with opener.open(f"{base}/api/jobs", timeout=5.0) as resp:
            assert json.loads(resp.read().decode("utf-8")) == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
