"""Tests for V8: multi-episode campaign planner, closed-loop feedback-weighted generation, and workbench campaign mode."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

import pytest

from muse import creative_performance_loop as cpl
from muse import creative_studio_workbench as csw
from muse import main as muse_main


def test_campaign_planner_and_feedback_closed_loop(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. Seed feedback ledger where 'story' + Cover Variant 'B' clearly won
    ledger = tmp_path / "feedback_ledger.json"
    cpl.record_publish_metrics(
        topic="本地AI工作流",
        platform="bilibili",
        views=5000,
        likes=120,
        saves=40,
        comments=10,
        avg_watch_pct=35.0,
        style="editorial",
        cover_variant="A",
        ledger_path=ledger,
    )
    cpl.record_publish_metrics(
        topic="港味夜拍故事",
        platform="xiaohongshu",
        views=10000,
        likes=900,
        saves=600,
        comments=90,
        avg_watch_pct=62.0,
        style="story",
        cover_variant="B",
        ledger_path=ledger,
    )

    fb_defaults = cpl.resolve_feedback_defaults(ledger)
    assert fb_defaults["has_history"] is True
    assert fb_defaults["recommended_style"] == "story"
    assert fb_defaults["recommended_cover_variant"] == "B"

    # 2. `muse copy --feedback-ledger` automatically adopts learned winning 'story' style
    copy_dir = tmp_path / "copy_feedback"
    rc_copy = muse_main.main([
        "copy",
        "--topic", "香港深夜茶餐廳實測",
        "--feedback-ledger", str(ledger),
        "--generate-covers",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(copy_dir),
    ])
    assert rc_copy == 0
    capsys.readouterr()
    pack = json.loads((copy_dir / "creative_pack.json").read_text(encoding="utf-8"))
    assert pack["style"] == "story"

    # 3. `muse campaign --execute --cover-ab` builds 3-episode series calendar, Excel-safe CSV, covers & publish_kit
    camp_dir = tmp_path / "campaign_demo"
    rc_camp = muse_main.main([
        "campaign",
        "--series", "本地AI創作周更實戰",
        "--episodes", "3",
        "--start-date", "2026-12-14",
        "--cadence-days", "2",
        "--persona", "cantonese_tech_lab",
        "--feedback-ledger", str(ledger),
        "--execute",
        "--cover-ab",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(camp_dir),
    ])
    assert rc_camp == 0
    camp = json.loads(capsys.readouterr().out)
    assert camp["episodes_count"] == 3
    assert camp["episodes"][0]["style"] == "story"  # closed-loop learned winning style applied to EP01!
    assert camp["episodes"][1]["publish_date"] == "2026-12-16"
    assert (camp_dir / "CAMPAIGN_CALENDAR.md").is_file()
    assert (camp_dir / "topics_campaign.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (camp_dir / "studio_preview.html").is_file()
    assert (camp_dir / "publish_kit" / "publish_calendar.csv").is_file()

    # 4. Workbench campaign mode over loopback HTTP
    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"{base}/api/generate",
            data=json.dumps({
                "topic": "粵語高效剪片系列",
                "mode": "campaign",
                "angles": 2,
                "persona": "cantonese_tech_lab",
                "cover_ab": True,
                "llm_endpoint": "http://127.0.0.1:19999/v1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=20.0) as resp:
            out = json.loads(resp.read().decode("utf-8"))
            assert out["status"] == "ok"
            assert out["result"]["episodes_count"] == 2
            assert out["result"]["executed"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
