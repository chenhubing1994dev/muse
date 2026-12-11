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

from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_studio_workbench import create_workbench_server
from muse.hashing import sha256_file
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
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={duration_sec}",
        "-f", "lavfi", "-i", f"sine=frequency=330:duration={duration_sec},volume=-22dB",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        str(path),
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)


def _seed_delivery(target: Path) -> None:
    (target / "landscape_720p").mkdir(parents=True, exist_ok=True)
    _make_sample_video(target / "landscape_720p" / "master.mp4", duration_sec=8)
    (target / "landscape_720p" / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:04,000\n今日實測一鍵全渠道工作流提速！\n\n"
        "2\n00:00:04,000 --> 00:00:08,000\n一次產出五種平台成品！\n",
        encoding="utf-8",
    )
    pack = {
        "topic": "一鍵全渠道工作流實測",
        "audience": "效率創作者",
        "style": "editorial",
        "language": "zh-HK",
        "brand_tag": "MUSE STUDIO",
        "title_card": "一魚五吃全渠道提速",
        "outro_card": "收藏即用",
        "narration_script": "今日實測一鍵全渠道工作流提速。一次產出五種平台成品。",
        "visual_storyboard": [
            {"scene_id": "scene_01", "beat": "hook", "start_sec": 0.0, "end_sec": 4.0, "narration_line": "今日實測一鍵全渠道工作流提速！", "on_screen_overlay": "全渠道工作流"},
            {"scene_id": "scene_02", "beat": "point_1", "start_sec": 4.0, "end_sec": 8.0, "narration_line": "一次產出五種平台成品！", "on_screen_overlay": "一魚五吃"},
        ],
        "platforms": {
            "xiaohongshu": {"selected_title": "一魚五吃工作流清單", "description": "全渠道自動化交付", "hashtags": ["#AI工具"], "pinned_comment": "先收藏！"},
            "bilibili": {"selected_title": "一魚五吃全渠道提速實測", "description": "全流程拆解", "hashtags": ["#效率"], "pinned_comment": "三連支持"},
        },
        "quality_audit": {"score": 95, "risk_words_found": []},
    }
    (target / "creative_pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
    (target / "publish_kit").mkdir(parents=True, exist_ok=True)
    q = target / "publish_kit" / "wan21_shots_queue.json"
    q.write_text('{"generated_at": "2026-01-01T00:00:00Z"}\n', encoding="utf-8")
    (target / "SHA256SUMS.txt").write_text(f"{sha256_file(q)}  publish_kit/wan21_shots_queue.json\n", encoding="utf-8")


def test_v14_omni_pipeline_dry_run_full_execution_and_resume(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    delivery = tmp_path / "omni_demo"
    _seed_delivery(delivery)

    # 1. Dry-run preview
    assert main(["omni", str(delivery), "--dry-run"]) == 0
    dry = json.loads(capsys.readouterr().out)
    assert dry["dry_run"] is True
    assert dry["planned_stages"]["audio_master"]["eligible"] is True

    # 2. Full real omnichannel execution
    assert main([
        "omni", str(delivery),
        "--slice-count", "2",
        "--slice-max-sec", "4",
        "--ambient-bed", "warm_studio",
        "--locales", "zh-CN,en-US",
    ]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["verification"]["passed"] is True
    assert first["verification"]["sha256_all_ok"] is True
    assert all(first["formats_ready"].values())
    assert first["stages"]["audio_master"]["status"] == "executed"
    assert first["stages"]["highlight_slices"]["status"] == "executed"
    assert first["stages"]["social_carousel"]["status"] == "executed"
    assert first["stages"]["localization"]["status"] == "executed"

    hub = delivery / "OMNI_HUB.html"
    assert hub.is_file()
    hub_text = hub.read_text(encoding="utf-8")
    assert "OMNI HUB" in hub_text
    assert "https://" not in hub_text
    assert "http://" not in hub_text

    # 3. Idempotent resume skips already-verified stages cleanly
    assert main(["omni", str(delivery), "--slice-count", "2", "--slice-max-sec", "4"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["stages"]["audio_master"]["status"] == "resumed"
    assert second["stages"]["highlight_slices"]["status"] == "resumed"
    assert second["stages"]["social_carousel"]["status"] == "resumed"
    assert second["stages"]["localization"]["status"] == "resumed"
    assert second["verification"]["passed"] is True


def test_v14_storage_auditor_duplicates_and_protected_temp_cleanup(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    art = tmp_path / "artifacts"
    r1 = art / "run_a"
    r2 = art / "run_b"
    r1.mkdir(parents=True)
    r2.mkdir(parents=True)

    payload = b"MUSE_DUPLICATE_PAYLOAD" * 2048  # ~45 KB
    f1 = r1 / "clip_copy.mp4"
    f2 = r2 / "clip_copy.mp4"
    f1.write_bytes(payload)
    f2.write_bytes(payload)

    # Protected temp-named file listed in SHA256SUMS must NEVER be deleted
    prot = r1 / "._protected.tmp"
    prot.write_bytes(b"keep-me")
    (r1 / "SHA256SUMS.txt").write_text(f"{sha256_file(prot)}  ._protected.tmp\n", encoding="utf-8")

    # Unprotected orphaned temp file SHOULD be detected and cleaned when --apply-temp-cleanup is passed
    orphan = r2 / "._orphan_scratch.tmp"
    orphan.write_bytes(b"trash" * 100)

    # Read-only audit first
    out_dir = tmp_path / "storage_out"
    assert main(["storage", "--artifacts-dir", str(art), "--min-dup-mb", "0.01", "--output-dir", str(out_dir)]) == 0
    dry = json.loads(capsys.readouterr().out)
    assert dry["duplicate_groups_count"] == 1
    assert dry["orphaned_temp_count"] == 1
    assert dry["cleanup_applied"]["deleted_count"] == 0
    assert orphan.is_file()
    assert (out_dir / "STORAGE_AUDIT_REPORT.md").is_file()

    # Apply safe temp cleanup
    assert main(["storage", "--artifacts-dir", str(art), "--min-dup-mb", "0.01", "--apply-temp-cleanup"]) == 0
    applied = json.loads(capsys.readouterr().out)
    assert applied["cleanup_applied"]["deleted_count"] == 1
    assert not orphan.is_file()
    assert prot.is_file()  # SHA256SUMS protected file survived intact


def test_v14_workbench_omni_storage_and_digest_integration(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run_dir = art_root / "omni_wb"
    _seed_delivery(run_dir)

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    try:
        # 1. GET /api/storage
        with opener.open(f"http://127.0.0.1:{port}/api/storage", timeout=10) as resp:
            assert resp.status == 200
            st_data = json.loads(resp.read().decode("utf-8"))
            assert st_data["apply_temp_cleanup"] is False
            assert st_data["total_files"] >= 3

        # 2. POST /api/omni blocks path traversal with 403
        bad = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/omni",
            data=json.dumps({"rel_dir": "../../outside"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            opener.open(bad, timeout=10)
        assert exc.value.code == 403

        # 3. POST /api/omni runs and serves OMNI_HUB.html
        ok = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/omni",
            data=json.dumps({"rel_dir": "omni_wb", "slice_count": 1, "ambient_bed": None}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(ok, timeout=45) as resp:
            assert resp.status == 200
            odata = json.loads(resp.read().decode("utf-8"))
            assert odata["verification"]["passed"] is True
            hub_url = odata["hub_url"]
            assert hub_url.endswith("OMNI_HUB.html")

        with opener.open(f"http://127.0.0.1:{port}{hub_url}", timeout=10) as resp:
            assert resp.status == 200
            assert "OMNI HUB" in resp.read().decode("utf-8")

        digest = build_studio_ops_digest(art_root)
        assert digest["kpis"]["omni_hubs"] == 1
    finally:
        server.shutdown()
        server.server_close()
