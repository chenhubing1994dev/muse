"""Tests for V11: Topic Opportunity Radar & Title Structure Analyzer + bilingual hard-subtitled video burn-in."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import urllib.request
from pathlib import Path

import pytest

from muse import creative_batch_factory as cbf
from muse import creative_llm_bench as clb
from muse import creative_performance_loop as cpl
from muse import creative_studio_workbench as csw
from muse import creative_topic_radar as ctr
from muse import main as muse_main
from muse.hashing import sha256_file


def _resolve_ffmpeg() -> str | None:
    return shutil.which("ffmpeg") or (r"D:\ffmpeg\bin\ffmpeg.exe" if Path(r"D:\ffmpeg\bin\ffmpeg.exe").is_file() else None)


def test_topic_radar_title_diagnostics_and_feedback_boost(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    good = ctr.analyze_title_structure("90%新手剪片都踩過嘅3個坑，實測提速2倍？")
    bad = ctr.analyze_title_structure("史上最強全網第一剪片工具")
    assert good["compliant"] is True
    assert good["signals"]["has_number"] is True
    assert good["signals"]["has_contrarian"] is True
    assert good["signals"]["has_outcome"] is True
    assert good["signals"]["has_curiosity"] is True
    assert good["hook_score"] > bad["hook_score"]
    assert bad["compliant"] is False
    assert len(bad["risk_words"]) >= 2

    # Seed feedback ledger where 'story' clearly wins
    ledger = tmp_path / "ledger.json"
    cpl.record_publish_metrics(
        topic="本地AI故事",
        platform="xiaohongshu",
        views=12000,
        likes=1100,
        saves=700,
        comments=120,
        avg_watch_pct=65.0,
        style="story",
        cover_variant="B",
        ledger_path=ledger,
    )

    out_dir = tmp_path / "radar_out"
    rc = muse_main.main([
        "radar",
        "--niche", "本地AI剪片工作流",
        "--ref-title", "90%新手剪片都踩過嘅3個坑",
        "--ref-title", "史上最強全網第一工具",
        "--feedback-ledger", str(ledger),
        "--persona", "cantonese_tech_lab",
        "--output-dir", str(out_dir),
    ])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["feedback_style_boost"] == "story"
    assert res["reference_titles_analyzed"] == 2
    assert res["proposals_count"] == 6
    story_prop = next(p for p in res["proposals"] if p["style"] == "story")
    assert any("story" in r for r in story_prop["boost_reasons"])

    assert (out_dir / "TOPIC_RADAR_REPORT.md").is_file()
    csv_path = out_dir / "topics_radar.csv"
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
    # Confirm direct compatibility with `muse batch --topics-file`
    loaded_topics = cbf.load_topics_file(csv_path)
    assert len(loaded_topics) == 6


def test_localized_hard_subtitled_video_burn_in(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    ff = _resolve_ffmpeg()
    if not ff:
        pytest.skip("FFmpeg unavailable in test environment")

    delivery = tmp_path / "master_vid"
    rc = muse_main.main([
        "copy",
        "--topic", "本地工作流雙倍提速",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(delivery),
    ])
    assert rc == 0
    capsys.readouterr()

    land_dir = delivery / "landscape_720p"
    land_dir.mkdir(parents=True, exist_ok=True)
    master_mp4 = land_dir / "muse_cantonese_landscape_720p.mp4"
    subprocess.run(
        [
            ff, "-y", "-f", "lavfi", "-i", "color=c=0x161b26:s=640x360:r=24:d=2.5",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", "2.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(master_mp4),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    (land_dir / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,200\n今日我哋實測本地工作流雙倍提速。\n\n"
        "2\n00:00:01,300 --> 00:00:02,400\n橫豎雙畫幅一次過搞掂。\n",
        encoding="utf-8",
    )
    (delivery / "SHA256SUMS.txt").write_text(
        f"{sha256_file(delivery / 'creative_pack.json')}  creative_pack.json\n",
        encoding="utf-8",
    )

    rc_loc = muse_main.main([
        "localize",
        str(delivery),
        "--locales", "en-US",
        "--burn-video",
        "--subtitle-layout", "bilingual",
    ])
    assert rc_loc == 0
    out = json.loads(capsys.readouterr().out)
    burned = out["outputs"]["en-US"]["burned_videos"]
    assert len(burned) == 1
    assert burned[0]["full_decode_ok"] is True
    assert burned[0]["bytes"] > 4096
    assert (delivery / burned[0]["file"]).is_file()
    assert (delivery / burned[0]["ass_file"]).is_file()

    # Master SHA256SUMS stays intact
    vrep = clb.verify_delivery_directory(delivery)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True


def test_workbench_v11_radar_endpoint(tmp_path: Path) -> None:
    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req = urllib.request.Request(
            f"{base}/api/radar",
            data=json.dumps({
                "niche": "本地AI短視頻工作流",
                "reference_titles": ["90%創作者都忽略嘅3個提速技巧"],
                "language": "zh-HK",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        assert data["proposals_count"] == 6
        assert data["reference_titles_analyzed"] == 1
        assert data["artifacts"]["topics_radar_csv"]["file"] == "topics_radar.csv"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
