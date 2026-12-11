"""Tests for V17: Interactive Multi-Platform Publish Checklist & Local BGM Asset Library / Sidechain Mixer."""
from __future__ import annotations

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


def _make_sample_mp4(mp4_path: Path, duration_sec: float = 5.0) -> None:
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


def test_publish_checklist_cli_single_and_workspace_verify(tmp_path: Path, capsys) -> None:
    art_root = tmp_path / "artifacts"
    run = art_root / "demo_omni"
    (run / "landscape_720p").mkdir(parents=True)
    (run / "landscape_720p" / "master.mp4").write_bytes(b"\x00" * 8192)
    (run / "covers").mkdir()
    (run / "covers" / "cover_16x9.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    (run / "carousel_kit").mkdir()
    (run / "carousel_kit" / "carousel_manifest.json").write_text(json.dumps({"slides_count": 5}), encoding="utf-8")
    (run / "carousel_kit" / "CAROUSEL_CONTACT_SHEET.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 64)
    (run / "audio_master").mkdir()
    (run / "audio_master" / "podcast_master.mp3").write_bytes(b"ID3" + b"\x00" * 256)
    (run / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "全渠道工作流实测",
                "style": "editorial",
                "platforms": {
                    "bilibili": {"selected_title": "B站主标题：全渠道提效", "caption": "B站简介", "hashtags": ["AI剪辑", "提效"]},
                    "xiaohongshu": {"selected_title": "小红书滑卡标题", "caption": "笔记正文", "hashtags": ["#自媒体"]},
                    "douyin": {"selected_title": "抖音高光标题", "caption": "竖屏导语", "hashtags": ["短视频"]},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "checklist_out"
    rc = muse_main(["checklist", str(run), "--output-dir", str(out_dir)])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["projects_count"] == 1
    assert res["total_tasks"] == 6
    assert res["ready_tasks"] == 3
    assert res["pending_tasks"] == 3
    html_text = (out_dir / "PUBLISH_CHECKLIST.html").read_text(encoding="utf-8")
    assert "http://" not in html_text and "https://" not in html_text
    assert "localStorage" in html_text
    assert "muse.main feedback" in html_text
    assert (out_dir / "PUBLISH_CHECKLIST.md").is_file()
    v = verify_delivery_directory(out_dir)
    assert v["passed"] is True, v


def test_bgm_library_init_scan_and_sidechain_mix_cli(tmp_path: Path, capsys) -> None:
    lib_dir = tmp_path / "bgm_lib"
    rc1 = muse_main(["bgm", "scan", "--library-dir", str(lib_dir), "--init-starters"])
    assert rc1 == 0
    scan_res = json.loads(capsys.readouterr().out)
    assert scan_res["tracks_count"] == 3
    assert {t["mood"] for t in scan_res["tracks"]} == {"editorial", "story", "tutorial"}
    v_lib = verify_delivery_directory(lib_dir)
    assert v_lib["passed"] is True, v_lib

    delivery = tmp_path / "video_run"
    _make_sample_mp4(delivery / "landscape_720p" / "clip.mp4", duration_sec=5.0)
    (delivery / "creative_pack.json").write_text(json.dumps({"topic": "配乐测试", "style": "tutorial"}), encoding="utf-8")

    out_mix = tmp_path / "mix_out"
    rc2 = muse_main(
        [
            "bgm",
            "mix",
            str(delivery),
            "--library-dir",
            str(lib_dir),
            "--mood",
            "tutorial",
            "--output-dir",
            str(out_mix),
        ]
    )
    assert rc2 == 0
    mix_res = json.loads(capsys.readouterr().out)
    assert mix_res["video_stream_copied"] is True
    assert mix_res["full_decode_ok"] is True
    assert mix_res["bgm_name"] == "tech_focus_pulse.wav"
    assert (out_mix / mix_res["output_video"]).is_file()
    assert (out_mix / "BGM_MIX_REPORT.md").is_file()
    v_mix = verify_delivery_directory(out_mix)
    assert v_mix["passed"] is True, v_mix


def test_workbench_v17_checklist_bgm_and_digest_kpis(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run = art_root / "wb_v17"
    _make_sample_mp4(run / "landscape_720p" / "demo.mp4", duration_sec=4.0)
    (run / "creative_pack.json").write_text(json.dumps({"topic": "V17工作台实测", "style": "story"}), encoding="utf-8")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. GET /api/bgm initializes starter beds & indexes them
        with urllib.request.urlopen(f"{base}/api/bgm", timeout=30) as resp:
            assert resp.status == 200
            bgm_data = json.loads(resp.read().decode("utf-8"))
            assert bgm_data["tracks_count"] == 3

        # 2. POST /api/checklist rejects path traversal with 403
        bad_chk = urllib.request.Request(
            f"{base}/api/checklist",
            data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_chk, timeout=10)
            raise AssertionError("Expected 403")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        # 3. POST /api/checklist on valid run + serve HTML
        chk_req = urllib.request.Request(
            f"{base}/api/checklist",
            data=json.dumps({"rel_dir": "wb_v17"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(chk_req, timeout=15) as resp:
            assert resp.status == 200
            chk_res = json.loads(resp.read().decode("utf-8"))
            assert chk_res["checklist_url"].endswith("PUBLISH_CHECKLIST.html")
        with urllib.request.urlopen(f"{base}{chk_res['checklist_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert "Muse 多平台发布执行清单" in resp.read().decode("utf-8")

        # 4. POST /api/bgm-mix rejects path traversal & mixes valid run
        bad_mix = urllib.request.Request(
            f"{base}/api/bgm-mix",
            data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_mix, timeout=10)
            raise AssertionError("Expected 403")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        mix_req = urllib.request.Request(
            f"{base}/api/bgm-mix",
            data=json.dumps({"rel_dir": "wb_v17", "mood": "story"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(mix_req, timeout=45) as resp:
            assert resp.status == 200
            mix_res = json.loads(resp.read().decode("utf-8"))
            assert mix_res["video_stream_copied"] is True
            assert mix_res["full_decode_ok"] is True
            assert mix_res["mixed_url"].endswith("_bgm.mp4")
        with urllib.request.urlopen(f"{base}{mix_res['mixed_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert len(resp.read()) > 4096
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["publish_checklists"] == 1
    assert digest["kpis"]["bgm_mixes"] == 1
