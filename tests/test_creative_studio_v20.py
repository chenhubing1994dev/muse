"""Tests for V20 Muse Creator Studio: Studio Telemetry Ledger & Channel-Profile Full-Stack Producer."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_channel_producer import run_channel_production
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_telemetry import (
    export_studio_telemetry_report,
    record_telemetry_event,
    summarize_studio_telemetry,
)
from muse.creative_studio_workbench import create_workbench_server
from muse.main import main as muse_main


def _resolve_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if os.path.isfile(cand):
            return cand
    raise RuntimeError("FFmpeg not found")


def _make_sample_delivery(root: Path) -> Path:
    d = root / "sample_delivery_v20"
    vdir = d / "landscape_720p"
    vdir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _resolve_ffmpeg()
    mp4 = vdir / "cantonese_master.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x162238:s=640x360:r=24:d=3.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=3.0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(mp4),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    (vdir / "subtitles.srt").write_text(
        "1\n00:00:00,200 --> 00:00:01,500\nMuse 本地工作流实测\n\n2\n00:00:01,600 --> 00:00:02,800\n全链路一键频道精制\n",
        encoding="utf-8",
    )
    (d / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "本地频道自动化精制工作流",
                "title_card": "频道精制实测",
                "outro_card": "点赞收藏 · 评论区领模板",
                "audience": "自媒体与独立开发者",
                "style": "tutorial",
                "brand_tag": "MUSE STUDIO",
                "narration_script": "今日用 Muse 频道配置一键完成配乐、片头片尾、品牌包装与发布清单。",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return d


def test_studio_telemetry_ledger_and_report_verify(tmp_path: Path) -> None:
    ledger = tmp_path / "studio_memory" / "telemetry_ledger.json"
    record_telemetry_event(
        "brand_video",
        duration_sec=2.5,
        encoder="h264_amf",
        media_duration_sec=40.0,
        output_bytes=12 * 1024 * 1024,
        profile_id="cantonese_tech_main",
        target="ep01",
        ledger_path=ledger,
    )
    record_telemetry_event(
        "bumper_package",
        duration_sec=4.0,
        encoder="libx264",
        media_duration_sec=44.0,
        output_bytes=14 * 1024 * 1024,
        profile_id="cantonese_tech_main",
        target="ep01",
        ledger_path=ledger,
    )
    record_telemetry_event(
        "bgm_mix",
        duration_sec=1.5,
        encoder="copy",
        media_duration_sec=40.0,
        output_bytes=13 * 1024 * 1024,
        profile_id="cantonese_tech_main",
        target="ep01",
        ledger_path=ledger,
    )

    summary = summarize_studio_telemetry(ledger)
    assert summary["total_runs"] == 3
    assert summary["hw_video_encodes"] == 1
    assert summary["total_video_encodes"] == 2
    assert summary["hw_accel_ratio_pct"] == 50.0
    assert summary["avg_speed_x"] > 10.0

    rep_dir = tmp_path / "telemetry_out"
    exported = export_studio_telemetry_report(rep_dir, ledger_path=ledger)
    assert (rep_dir / "STUDIO_TELEMETRY.html").is_file()
    assert (rep_dir / "STUDIO_TELEMETRY.md").is_file()
    assert (rep_dir / "studio_telemetry.json").is_file()
    assert exported["artifacts"]["html"] == "STUDIO_TELEMETRY.html"

    ver = verify_delivery_directory(rep_dir)
    assert ver["passed"] is True, ver
    assert ver["sha256_all_ok"] is True
    assert ver["sha256_manifests_checked"] == 1

    cli_rc = muse_main(["telemetry", "report", "--ledger", str(ledger)])
    assert cli_rc == 0


def test_channel_producer_real_ffmpeg_resume_and_telemetry(tmp_path: Path) -> None:
    delivery = _make_sample_delivery(tmp_path)
    bgm_lib = tmp_path / "bgm_lib"
    tel_ledger = tmp_path / "studio_memory" / "telemetry_ledger.json"

    dry = run_channel_production(
        delivery,
        profile_id="mandarin_tutorial_fast",
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        with_archive=True,
        dry_run=True,
    )
    assert dry["dry_run"] is True
    assert dry["profile"]["profile_id"] == "mandarin_tutorial_fast"
    assert all(s["status"] == "would_run" for s in dry["stages"])

    res = run_channel_production(
        delivery,
        profile_id="mandarin_tutorial_fast",
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        with_archive=True,
        resume=True,
    )
    out_dir = Path(res["output_dir"])
    assert res["profile_id"] == "mandarin_tutorial_fast"
    assert res["executed_stages"] == 6
    assert res["resumed_stages"] == 0
    assert (out_dir / res["final_video"]).is_file()
    assert (out_dir / "bumper_packaged" / "subtitles_shifted.srt").is_file()
    assert "00:00:02,200" in (out_dir / "bumper_packaged" / "subtitles_shifted.srt").read_text(encoding="utf-8")
    assert (out_dir / "PRODUCTION_RECEIPT.md").is_file()
    assert res["archive_bundle"] and (out_dir / res["archive_bundle"]).is_file()

    ver = verify_delivery_directory(out_dir)
    assert ver["passed"] is True, ver
    assert ver["sha256_all_ok"] is True
    assert ver["sha256_manifests_checked"] >= 6

    assert muse_main(["produce", str(delivery), "--profile", "mandarin_tutorial_fast", "--dry-run"]) == 0

    tel = summarize_studio_telemetry(tel_ledger)
    assert tel["total_runs"] == 6

    res_resume = run_channel_production(
        delivery,
        profile_id="mandarin_tutorial_fast",
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        with_archive=True,
        resume=True,
    )
    assert res_resume["executed_stages"] == 0
    assert res_resume["resumed_stages"] == 6


def test_v20_workbench_telemetry_and_produce_api(tmp_path: Path) -> None:
    artifacts_root = tmp_path / "artifacts"
    delivery = _make_sample_delivery(artifacts_root)
    tel_ledger = artifacts_root / "studio_memory" / "telemetry_ledger.json"
    record_telemetry_event(
        "brand_video",
        duration_sec=1.2,
        encoder="h264_amf",
        media_duration_sec=24.0,
        output_bytes=5 * 1024 * 1024,
        profile_id="cantonese_tech_main",
        ledger_path=tel_ledger,
    )

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(f"{base}/api/telemetry", timeout=5) as r:
            tel_get = json.loads(r.read().decode("utf-8"))
        assert tel_get["total_runs"] == 1
        assert tel_get["hw_accel_ratio_pct"] == 100.0

        req_post_tel = urllib.request.Request(
            f"{base}/api/telemetry",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_post_tel, timeout=5) as r:
            tel_post = json.loads(r.read().decode("utf-8"))
        assert tel_post["telemetry_url"].endswith("STUDIO_TELEMETRY.html")
        with urllib.request.urlopen(f"{base}{tel_post['telemetry_url']}", timeout=5) as r:
            html_body = r.read().decode("utf-8")
        assert "Muse Studio 硬件吞吐与管线遥测看板" in html_body

        req_prod = urllib.request.Request(
            f"{base}/api/produce",
            data=json.dumps({"rel_dir": delivery.name, "dry_run": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_prod, timeout=5) as r:
            prod_dry = json.loads(r.read().decode("utf-8"))
        assert prod_dry["dry_run"] is True
        assert prod_dry["profile"]["profile_id"] == "cantonese_tech_main"

        req_bad = urllib.request.Request(
            f"{base}/api/produce",
            data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req_bad, timeout=5)
            assert False, "Expected 403 for path traversal"
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        digest = build_studio_ops_digest(artifacts_root)
        assert digest["kpis"]["telemetry_runs"] == 1
        assert digest["kpis"]["hw_accel_ratio_pct"] == 100.0
    finally:
        server.shutdown()
        server.server_close()
