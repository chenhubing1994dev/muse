"""Tests for V16: Non-destructive Video Branding Engine & Multi-Project Studio Release Calendar."""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_workbench import create_workbench_server
from muse.main import main as muse_main


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, "ffmpeg.exe")
        if os.path.isfile(cand):
            return cand
    raise RuntimeError("ffmpeg binary not found in test environment")


def _make_sample_mp4(mp4_path: Path, duration_sec: float = 6.0) -> None:
    mp4_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_ffmpeg()
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", f"color=c=#182436:s=640x360:d={duration_sec}:r=24",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k",
            "-shortest", str(mp4_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )


def test_video_branding_engine_cli_and_verify(tmp_path: Path, capsys) -> None:
    delivery = tmp_path / "demo_run"
    _make_sample_mp4(delivery / "landscape_720p" / "demo_master.mp4", duration_sec=6.0)
    (delivery / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "本地创作者提效实测",
                "title_card": "本地创作者 6 秒提效",
                "outro_card": "点赞收藏 · 评论区领参数",
                "brand_tag": "MUSE LAB",
                "audience": "自媒体与独立创作者",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "branded_out"
    rc = muse_main(
        [
            "brand-video",
            str(delivery),
            "--theme",
            "emerald_tech",
            "--corner",
            "top_right",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["full_decode_ok"] is True
    assert payload["audio_stream_copied"] is True
    assert payload["theme"] == "emerald_tech"
    assert payload["corner"] == "top_right"
    assert (out_dir / payload["output_video"]).is_file()
    assert (out_dir / "BRANDING_REPORT.md").is_file()
    assert (out_dir / "branding_manifest.json").is_file()
    assert (out_dir / "SHA256SUMS.txt").is_file()

    v = verify_delivery_directory(out_dir)
    assert v["passed"] is True, v


def test_release_calendar_wave_scheduler_and_exports(tmp_path: Path, capsys) -> None:
    art_root = tmp_path / "artifacts"

    # Project A: full 6-format ready delivery
    proj_a = art_root / "run_a"
    (proj_a / "landscape_720p").mkdir(parents=True)
    (proj_a / "landscape_720p" / "master.mp4").write_bytes(b"\x00" * 8192)
    (proj_a / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "粤语工作流提效",
                "platforms": {
                    "bilibili": {"selected_title": "B站实测：粤语工作流提效"},
                    "xiaohongshu": {"selected_title": "小红书滑卡：粤语提效笔记"},
                    "douyin": {"selected_title": "抖音高光：6秒双画幅成片"},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (proj_a / "carousel_kit").mkdir()
    (proj_a / "carousel_kit" / "carousel_manifest.json").write_text(json.dumps({"slides_count": 5}), encoding="utf-8")
    (proj_a / "highlight_slices").mkdir()
    (proj_a / "highlight_slices" / "slices_manifest.json").write_text(
        json.dumps({"clips": [{"file": "short_01.mp4"}, {"file": "short_02.mp4"}]}),
        encoding="utf-8",
    )
    (proj_a / "audio_master").mkdir()
    (proj_a / "audio_master" / "podcast_master.mp3").write_bytes(b"ID3" + b"\x00" * 512)
    (proj_a / "article_kit").mkdir()
    (proj_a / "article_kit" / "ARTICLE_WECHAT.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
    (proj_a / "localized").mkdir()
    (proj_a / "localized" / "localization_manifest.json").write_text(
        json.dumps({"locales_generated": ["zh-CN", "en-US"]}),
        encoding="utf-8",
    )
    # Localized child pack must NOT be double-scheduled as an independent project
    (proj_a / "localized" / "zh-CN").mkdir(parents=True)
    (proj_a / "localized" / "zh-CN" / "creative_pack.json").write_text(
        json.dumps({"topic": "普通话衍生版"}, ensure_ascii=False),
        encoding="utf-8",
    )

    # Project B: pack-only planned topic
    proj_b = art_root / "run_b"
    proj_b.mkdir(parents=True)
    (proj_b / "creative_pack.json").write_text(
        json.dumps({"topic": "待渲染新选题"}, ensure_ascii=False),
        encoding="utf-8",
    )

    out_dir = tmp_path / "calendar_out"
    rc = muse_main(
        [
            "calendar",
            "--artifacts-dir",
            str(art_root),
            "--start-date",
            "2026-12-12",
            "--cadence-days",
            "2",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    cal = json.loads(capsys.readouterr().out)
    assert cal["projects_scheduled"] == 2
    assert cal["events_count"] == 7
    dates = {ev["publish_date"] for ev in cal["events"]}
    assert {"2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15"}.issubset(dates)

    ics_text = (out_dir / "STUDIO_RELEASE_CALENDAR.ics").read_text(encoding="utf-8")
    assert "BEGIN:VCALENDAR" in ics_text
    assert ics_text.count("BEGIN:VEVENT") == 7

    csv_raw = (out_dir / "STUDIO_RELEASE_CALENDAR.csv").read_bytes()
    assert csv_raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(csv_raw.decode("utf-8-sig"))))
    assert len(rows) == 7

    html_text = (out_dir / "STUDIO_RELEASE_CALENDAR.html").read_text(encoding="utf-8")
    assert "http://" not in html_text and "https://" not in html_text

    v = verify_delivery_directory(out_dir)
    assert v["passed"] is True, v


def test_workbench_v16_calendar_brand_video_and_digest_kpi(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run_dir = art_root / "wb_run"
    _make_sample_mp4(run_dir / "landscape_720p" / "clip.mp4", duration_sec=4.0)
    (run_dir / "creative_pack.json").write_text(
        json.dumps({"topic": "工作台品牌封装测试", "brand_tag": "MUSE WB"}, ensure_ascii=False),
        encoding="utf-8",
    )

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. GET /api/calendar
        with urllib.request.urlopen(f"{base}/api/calendar", timeout=10) as resp:
            assert resp.status == 200
            cal_get = json.loads(resp.read().decode("utf-8"))
            assert cal_get["projects_scheduled"] == 1

        # 2. POST /api/calendar + serve HTML
        req = urllib.request.Request(
            f"{base}/api/calendar",
            data=json.dumps({"start_date": "2026-12-12", "cadence_days": 2}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200
            cal_post = json.loads(resp.read().decode("utf-8"))
            assert cal_post["calendar_url"].endswith("STUDIO_RELEASE_CALENDAR.html")
        with urllib.request.urlopen(f"{base}{cal_post['calendar_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert "Muse Creator Studio" in resp.read().decode("utf-8")

        # 3. POST /api/brand-video rejects path traversal with 403
        bad_req = urllib.request.Request(
            f"{base}/api/brand-video",
            data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_req, timeout=10)
            raise AssertionError("Expected HTTP 403 for path traversal")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        # 4. POST /api/brand-video on valid run
        brand_req = urllib.request.Request(
            f"{base}/api/brand-video",
            data=json.dumps({"rel_dir": "wb_run", "theme": "cinema_crimson", "corner": "bottom_right"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(brand_req, timeout=60) as resp:
            assert resp.status == 200
            brand_res = json.loads(resp.read().decode("utf-8"))
            assert brand_res["full_decode_ok"] is True
            assert brand_res["branded_url"].endswith("_branded.mp4")

        with urllib.request.urlopen(f"{base}{brand_res['branded_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert len(resp.read()) > 4096
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["branded_videos"] == 1
