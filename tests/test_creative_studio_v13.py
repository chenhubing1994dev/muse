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


def _make_sample_video(path: Path, duration_sec: int = 8) -> None:
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        pytest.skip("FFmpeg not installed")
    # Intentionally quiet (-26 dB) tone so EBU R128 loudnorm performs genuine measurable gain correction
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={duration_sec}",
        "-f", "lavfi", "-i", f"sine=frequency=330:duration={duration_sec},volume=-24dB",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        str(path),
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)


def _write_sample_pack(target_dir: Path) -> Path:
    pack = {
        "topic": "RX 6750 GRE 本地 AI 创作工作流提速实测",
        "audience": "效率导向的自媒体创作者",
        "style": "editorial",
        "language": "zh-HK",
        "brand_tag": "MUSE TECH LAB",
        "title_card": "本地 AI 创作双倍提速",
        "outro_card": "收藏清单 · 下期拆解更多参数",
        "narration_script": "三步搞掂本地AI工作流提速。第一步用硬编加速出片。第二步自动切竖屏滑卡。第三步广播级响度母带一次搞掂。",
        "hook_variants": {"pain_point": "每次剪片出图文都要折腾半日？三步一套工作流直接搞掂。"},
        "visual_storyboard": [
            {"scene_id": "scene_01", "beat": "hook", "start_sec": 0.0, "end_sec": 2.5, "narration_line": "每次剪片出图文都要折腾半日？试试本地一条龙工作流。", "on_screen_overlay": "本地一条龙创作流"},
            {"scene_id": "scene_02", "beat": "point_1", "start_sec": 2.5, "end_sec": 5.5, "narration_line": "第一步用显卡硬编直出双画幅视频，速度翻倍。", "on_screen_overlay": "显卡硬编双画幅出片"},
            {"scene_id": "scene_03", "beat": "point_2", "start_sec": 5.5, "end_sec": 7.5, "narration_line": "第二步一键派生小红书图文滑卡同播客母带。", "on_screen_overlay": "一鱼四吃多平台分发"},
            {"scene_id": "scene_04", "beat": "cta", "start_sec": 7.5, "end_sec": 8.0, "narration_line": "记得收藏点赞。", "on_screen_overlay": "收藏备用"},
        ],
        "platforms": {
            "xiaohongshu": {
                "selected_title": "本地AI创作提速3步清单",
                "description": "一套命令同时产出双画幅视频、竖屏切片、小红书图文与播客音频。",
                "hashtags": ["#AI创作工作流", "#效率工具", "#本地部署"],
                "pinned_comment": "完整命令行参数都整理在卡片里，先收藏！",
            }
        },
        "quality_audit": {"score": 94, "risk_words_found": []},
    }
    p = target_dir / "creative_pack.json"
    p.write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def test_v13_carousel_studio_renders_slides_insets_sheet_and_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    delivery = tmp_path / "run_demo"
    (delivery / "landscape_720p").mkdir(parents=True, exist_ok=True)
    _write_sample_pack(delivery)
    _make_sample_video(delivery / "landscape_720p" / "master_16x9.mp4", duration_sec=8)

    out_dir = delivery / "carousel_kit"
    rc = main([
        "carousel",
        str(delivery),
        "--output-dir", str(out_dir),
        "--aspect", "3:4",
        "--theme", "emerald_tech",
    ])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["aspect"] == "3:4"
    assert res["theme"] == "emerald_tech"
    assert res["slides_count"] == 5  # cover + 3 scene points + cta
    assert any(s["has_video_inset"] for s in res["slides"])
    assert (out_dir / "CAROUSEL_CONTACT_SHEET.jpg").is_file()
    assert (out_dir / "CAROUSEL_POST.md").is_file()
    assert (out_dir / "carousel_manifest.json").is_file()
    assert (out_dir / "SHA256SUMS.txt").is_file()

    vrep = verify_delivery_directory(out_dir)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True


def test_v13_audio_master_lufs_normalization_ambient_bed_and_podcast(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    delivery = tmp_path / "audio_run"
    (delivery / "landscape_720p").mkdir(parents=True, exist_ok=True)
    src_mp4 = delivery / "landscape_720p" / "quiet_master.mp4"
    _make_sample_video(src_mp4, duration_sec=6)

    out_dir = delivery / "audio_master"
    rc = main([
        "audio-master",
        str(delivery),
        "--output-dir", str(out_dir),
        "--preset", "video_social",
        "--ambient-bed", "warm_studio",
    ])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["preset"] == "video_social"
    assert res["ambient_bed"] == "warm_studio"
    assert res["before_metrics"]["integrated_lufs"] < -20.0
    assert abs(res["after_metrics"]["integrated_lufs"] - (-14.0)) <= 1.5
    assert res["within_tolerance"] is True
    assert res["mastered_video"]["video_stream_copied"] is True
    assert res["mastered_video"]["full_decode_ok"] is True
    assert (out_dir / res["mastered_video"]["file"]).is_file()
    assert (out_dir / "podcast_master.mp3").is_file()
    assert (out_dir / "AUDIO_MASTER_REPORT.md").is_file()

    vrep = verify_delivery_directory(out_dir)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True


def test_v13_workbench_carousel_audio_master_and_digest_kpis(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run_dir = art_root / "studio_item"
    (run_dir / "landscape_720p").mkdir(parents=True, exist_ok=True)
    _write_sample_pack(run_dir)
    _make_sample_video(run_dir / "landscape_720p" / "demo.mp4", duration_sec=5)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        # 1. Path traversal rejected with 403 on both new endpoints
        for ep in ("/api/carousel", "/api/audio-master"):
            bad = urllib.request.Request(
                f"http://127.0.0.1:{port}{ep}",
                data=json.dumps({"rel_dir": "../../secret"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as exc:
                opener.open(bad, timeout=10)
            assert exc.value.code == 403

        # 2. POST /api/carousel succeeds
        c_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/carousel",
            data=json.dumps({"rel_dir": "studio_item", "aspect": "1:1", "theme": "obsidian_gold"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(c_req, timeout=20) as resp:
            assert resp.status == 200
            cdata = json.loads(resp.read().decode("utf-8"))
            assert cdata["aspect"] == "1:1"
            assert cdata["slides_count"] >= 4

        # 3. POST /api/audio-master succeeds
        a_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/audio-master",
            data=json.dumps({"rel_dir": "studio_item", "preset": "podcast", "ambient_bed": "minimal_tech"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(a_req, timeout=30) as resp:
            assert resp.status == 200
            adata = json.loads(resp.read().decode("utf-8"))
            assert adata["preset"] == "podcast"
            assert adata["within_tolerance"] is True

        # 4. Digest counts both new V13 artifact types
        digest = build_studio_ops_digest(art_root)
        assert digest["kpis"]["carousel_decks"] == 1
        assert digest["kpis"]["audio_masters"] == 1
    finally:
        server.shutdown()
        server.server_close()
