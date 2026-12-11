from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.creative_clip_slicer import plan_highlight_slices
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_workbench import create_workbench_server
from muse.main import main


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, "ffmpeg.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _make_test_mp4(path: Path, duration_sec: int = 12) -> None:
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg not installed")
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={duration_sec}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k",
        str(path),
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)


def test_v12_highlight_slicer_chapters_srt_and_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src_mp4 = tmp_path / "long_master.mp4"
    _make_test_mp4(src_mp4, duration_sec=12)

    srt_file = tmp_path / "subtitles.srt"
    srt_file.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\n今日實測3個AI提速關鍵技巧？\n\n"
        "2\n00:00:03,000 --> 00:00:06,000\n第一個誤區千祈唔好踩坑！\n\n"
        "3\n00:00:06,000 --> 00:00:09,000\n第二個秘密可以令出片速度雙倍！\n\n"
        "4\n00:00:09,000 --> 00:00:12,000\n最後總結點樣一鍵搞掂！\n",
        encoding="utf-8",
    )
    chapters_file = tmp_path / "SERIES_CHAPTERS.txt"
    chapters_file.write_text(
        "00:00 EP01 AI提速實測\n00:06 EP02 雙倍產能秘密\n",
        encoding="utf-8",
    )

    # 1. Verify SRT hook-density strategy when chapters are omitted
    srt_plan = plan_highlight_slices(src_mp4, srt_path=srt_file, count=2, min_sec=4.0, max_sec=6.0)
    assert srt_plan["strategy"] == "srt_hook_windows"
    assert srt_plan["clips_planned"] == 2

    # 2. Verify CLI chapter-aligned slicing + shifted SRT + hero covers + SHA256 verify
    out_dir = tmp_path / "slices_out"
    rc = main([
        "slice",
        str(src_mp4),
        "--output-dir", str(out_dir),
        "--chapters-file", str(chapters_file),
        "--srt-file", str(srt_file),
        "--count", "2",
        "--aspect", "9:16",
        "--min-sec", "4",
        "--max-sec", "6",
        "--generate-covers",
        "--cover-theme", "emerald_tech",
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["strategy"] == "chapter_aligned"
    assert payload["aspect"] == "9:16"
    assert payload["clips_count"] == 2
    assert payload["all_decode_ok"] is True

    for idx in (1, 2):
        clip_info = payload["clips"][idx - 1]
        assert clip_info["width"] == 720
        assert clip_info["height"] == 1280
        assert clip_info["full_decode_ok"] is True
        assert (out_dir / f"clip_{idx:02d}.mp4").is_file()
        assert (out_dir / f"clip_{idx:02d}_cover.jpg").is_file()
        srt_out = out_dir / f"clip_{idx:02d}.srt"
        assert srt_out.is_file()
        assert "00:00:00,000 -->" in srt_out.read_text(encoding="utf-8")

    assert (out_dir / "SLICE_SUMMARY.md").is_file()
    assert (out_dir / "slices_manifest.json").is_file()
    assert (out_dir / "SHA256SUMS.txt").is_file()

    verify_res = verify_delivery_directory(out_dir)
    assert verify_res["passed"] is True
    assert verify_res["sha256_all_ok"] is True


def test_v12_ops_digest_aggregates_kpis_and_renders_offline_html(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    art_root = tmp_path / "artifacts"
    run1 = art_root / "run_01"
    run2 = art_root / "run_02"
    camp = art_root / "camp_01"
    radar = art_root / "radar_01"
    slices = art_root / "slices_01"
    for d in (run1, run2, camp, radar, slices):
        d.mkdir(parents=True, exist_ok=True)

    (run1 / "creative_pack.json").write_text(json.dumps({
        "topic": "本地显卡视频提速",
        "style": "cinematic",
        "language": "zh-HK",
        "quality_audit": {"score": 96, "risk_words_found": []},
    }, ensure_ascii=False), encoding="utf-8")
    (run1 / "delivery_manifest.json").write_text(json.dumps({"all_qa_passed": True}), encoding="utf-8")
    (run1 / "shot_backfill_plan.json").write_text(json.dumps({"real_coverage_pct": 50.0}), encoding="utf-8")
    (run1 / "localization_manifest.json").write_text(json.dumps({"locales_generated": ["zh-CN", "en-US"]}), encoding="utf-8")

    (run2 / "creative_pack.json").write_text(json.dumps({
        "topic": "AI副业避坑指南",
        "style": "punchy",
        "language": "zh-HK",
        "quality_audit": {"score": 84, "risk_words_found": [{"term": "最顶级"}]},
    }, ensure_ascii=False), encoding="utf-8")

    (camp / "campaign_plan.json").write_text(json.dumps({"campaign_name": "AI创作者周更"}), encoding="utf-8")
    (radar / "topic_radar.json").write_text(json.dumps({"niche": "AI工具"}), encoding="utf-8")
    (slices / "slices_manifest.json").write_text(json.dumps({"clips_count": 3}), encoding="utf-8")

    ledger = tmp_path / "ledger.json"
    ledger.write_text(json.dumps({
        "schema_version": 1,
        "entries": [
            {"topic": "本地显卡视频提速", "platform": "bilibili", "style": "cinematic", "cover_variant": "A", "views": 22000, "likes": 1800, "comments": 140, "saves": 210, "avg_watch_pct": 62.0},
            {"topic": "AI副业避坑指南", "platform": "douyin", "style": "punchy", "cover_variant": "B", "views": 13000, "likes": 620, "comments": 55, "saves": 40, "avg_watch_pct": 48.0},
        ],
    }, ensure_ascii=False), encoding="utf-8")

    out_dir = tmp_path / "digest_out"
    rc = main([
        "digest",
        "--artifacts-dir", str(art_root),
        "--feedback-ledger", str(ledger),
        "--output-dir", str(out_dir),
    ])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)

    k = res["kpis"]
    assert k["creative_packs"] == 2
    assert k["avg_quality_score"] == 90.0
    assert k["compliance_pass_rate_pct"] == 50.0
    assert k["video_bundles"] == 1
    assert k["video_qa_pass_rate_pct"] == 100.0
    assert k["campaigns"] == 1
    assert k["topic_radars"] == 1
    assert k["localized_editions"] == 2
    assert k["sliced_clips"] == 3
    assert k["avg_real_shot_coverage_pct"] == 50.0
    assert res["feedback_summary"]["total_records"] == 2
    assert res["feedback_summary"]["total_views"] == 35000

    html_file = out_dir / "STUDIO_WEEKLY_DIGEST.html"
    md_file = out_dir / "STUDIO_WEEKLY_DIGEST.md"
    json_file = out_dir / "studio_ops_digest.json"
    assert html_file.is_file() and md_file.is_file() and json_file.is_file()
    html_text = html_file.read_text(encoding="utf-8")
    assert "Muse Creator Studio 离线运营周报" in html_text
    assert "https://" not in html_text
    assert "http://" not in html_text


def test_v12_workbench_digest_and_slice_endpoints(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    vid_dir = art_root / "sample_video_run"
    vid_dir.mkdir(parents=True, exist_ok=True)
    src_mp4 = vid_dir / "sample.mp4"
    _make_test_mp4(src_mp4, duration_sec=6)

    server = create_workbench_server(
        host="127.0.0.1",
        port=0,
        workspace_root=tmp_path,
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        # 1. GET /api/digest
        with opener.open(f"http://127.0.0.1:{port}/api/digest", timeout=10) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert "kpis" in data

        # 2. POST /api/digest generates STUDIO_WEEKLY_DIGEST.html and serves it
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/digest",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=15) as resp:
            assert resp.status == 200
            posted = json.loads(resp.read().decode("utf-8"))
            digest_url = posted["digest_url"]
            assert digest_url.endswith("STUDIO_WEEKLY_DIGEST.html")

        with opener.open(f"http://127.0.0.1:{port}{digest_url}", timeout=10) as resp:
            assert resp.status == 200
            assert "Muse Creator Studio 离线运营周报" in resp.read().decode("utf-8")

        # 3. POST /api/slice blocks path traversal with 403
        bad_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/slice",
            data=json.dumps({"rel_dir": "../../outside"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(bad_req, timeout=10)
        assert exc_info.value.code == 403

        # 4. POST /api/slice slices a real MP4 inside artifacts
        ok_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/slice",
            data=json.dumps({"rel_dir": "sample_video_run", "count": 1, "aspect": "9:16", "generate_covers": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(ok_req, timeout=30) as resp:
            assert resp.status == 200
            sliced = json.loads(resp.read().decode("utf-8"))
            assert sliced["clips_count"] == 1
            assert sliced["all_decode_ok"] is True
            assert (vid_dir / "highlight_slices" / "clip_01.mp4").is_file()
    finally:
        server.shutdown()
        server.server_close()
