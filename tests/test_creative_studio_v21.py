"""Tests for V21 Muse Creator Studio: Multi-Channel Matrix Batch Producer & Offline Review/EDL Pack."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

from muse.creative_channel_matrix import run_channel_matrix_production
from muse.creative_llm_bench import verify_delivery_directory
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_review_pack import build_review_pack, import_review_notes, seconds_to_smpte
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


def _make_sample_delivery(root: Path, name: str = "sample_delivery_v21") -> Path:
    d = root / name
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
        "1\n00:00:00,250 --> 00:00:01,500\n多频道矩阵一键派生测试\n\n2\n00:00:01,600 --> 00:00:02,800\n离线审片时间码导出 EDL\n",
        encoding="utf-8",
    )
    (d / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "多频道矩阵与审片批注实测",
                "title_card": "V21 矩阵实测",
                "outro_card": "关注领取工程包",
                "audience": "内容团队与剪辑师",
                "style": "editorial",
                "brand_tag": "MUSE STUDIO",
                "narration_script": "一条母片自动派生多频道成片，并支持离线审片与 DaVinci 标记回流。",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return d


def test_multi_channel_matrix_real_ffmpeg_resume_and_verify(tmp_path: Path) -> None:
    delivery = _make_sample_delivery(tmp_path)
    bgm_lib = tmp_path / "bgm_lib"
    tel_ledger = tmp_path / "studio_memory" / "telemetry_ledger.json"
    out_dir = tmp_path / "matrix_out"

    dry = run_channel_matrix_production(
        delivery,
        profile_ids=["cantonese_tech_main", "mandarin_tutorial_fast"],
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        output_dir=out_dir,
        dry_run=True,
    )
    assert dry["dry_run"] is True
    assert dry["channels_count"] == 2

    res = run_channel_matrix_production(
        delivery,
        profile_ids=["cantonese_tech_main", "mandarin_tutorial_fast"],
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        output_dir=out_dir,
        skip_checklist=True,
        resume=True,
    )
    assert res["channels_count"] == 2
    assert res["total_executed_stages"] == 8
    assert res["total_resumed_stages"] == 0
    hub_html = (out_dir / "CHANNEL_MATRIX_HUB.html").read_text(encoding="utf-8")
    assert "Muse 多频道矩阵派生总控台" in hub_html
    assert "MUSE TECH LAB" in hub_html
    assert "MUSE FAST FLOW" in hub_html

    ver = verify_delivery_directory(out_dir)
    assert ver["passed"] is True, ver
    assert ver["sha256_all_ok"] is True
    assert ver["sha256_manifests_checked"] >= 10

    res2 = run_channel_matrix_production(
        delivery,
        profile_ids=["cantonese_tech_main", "mandarin_tutorial_fast"],
        bgm_library_dir=bgm_lib,
        telemetry_ledger_path=tel_ledger,
        output_dir=out_dir,
        skip_checklist=True,
        resume=True,
    )
    assert res2["total_executed_stages"] == 0
    assert res2["total_resumed_stages"] == 8
    assert muse_main(["matrix", str(delivery), "--profiles", "cantonese_tech_main", "--dry-run"]) == 0


def test_offline_review_pack_and_cmx3600_edl_import(tmp_path: Path) -> None:
    assert seconds_to_smpte(65.5, 24.0) == "00:01:05:12"
    delivery = _make_sample_delivery(tmp_path)
    rev_dir = tmp_path / "review_out"

    built = build_review_pack(delivery, reviewer="Director Lin", output_dir=rev_dir)
    assert built["srt_cues_count"] == 2
    assert (rev_dir / "REVIEW_PLAYER.html").is_file()
    player_html = (rev_dir / "REVIEW_PLAYER.html").read_text(encoding="utf-8")
    assert "多频道矩阵一键派生测试" in player_html
    assert "Director Lin" in player_html
    assert verify_delivery_directory(rev_dir)["passed"] is True

    notes_file = tmp_path / "client_notes.json"
    notes_file.write_text(
        json.dumps(
            {
                "title": "V21_Review",
                "fps": 24.0,
                "comments": [
                    {"time_sec": 2.25, "severity": "建议", "category": "字幕", "reviewer": "Lin", "comment": "放大末尾CTA字号"},
                    {"time_sec": 0.5, "severity": "必改", "category": "画面", "reviewer": "Lin", "comment": "首帧亮度微调"},
                    {"time_sec": 1.5, "severity": "通过", "category": "配音", "reviewer": "Lin", "comment": "响度清晰"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert muse_main(["review", "import", str(notes_file), "--output-dir", str(rev_dir)]) == 0
    edl = (rev_dir / "review_markers.edl").read_text(encoding="utf-8")
    assert "FCM: NON-DROP FRAME" in edl
    assert "00:00:00:12" in edl
    assert "ResolveColorRed" in edl
    assert "ResolveColorYellow" in edl
    assert "ResolveColorGreen" in edl
    action_md = (rev_dir / "REVIEW_ACTION_LIST.md").read_text(encoding="utf-8")
    assert "首帧亮度微调" in action_md
    assert verify_delivery_directory(rev_dir)["passed"] is True


def test_v21_workbench_matrix_review_api_and_digest(tmp_path: Path) -> None:
    artifacts_root = tmp_path / "artifacts"
    delivery = _make_sample_delivery(artifacts_root, "wb_v21_run")

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        req_mat = urllib.request.Request(
            f"{base}/api/matrix",
            data=json.dumps({"rel_dir": delivery.name, "profiles": ["cantonese_tech_main"], "dry_run": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_mat, timeout=10) as r:
            mat = json.loads(r.read().decode("utf-8"))
        assert mat["dry_run"] is True
        assert mat["channels_count"] == 1

        req_rev = urllib.request.Request(
            f"{base}/api/review-pack",
            data=json.dumps({"rel_dir": delivery.name, "reviewer": "QA Lead"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_rev, timeout=10) as r:
            rev = json.loads(r.read().decode("utf-8"))
        assert rev["review_url"].endswith("REVIEW_PLAYER.html")
        with urllib.request.urlopen(f"{base}{rev['review_url']}", timeout=10) as r:
            assert "Muse 离线审片与时间码批注台" in r.read().decode("utf-8")

        req_imp = urllib.request.Request(
            f"{base}/api/review-import",
            data=json.dumps(
                {
                    "rel_dir": delivery.name,
                    "comments": [{"time_sec": 1.0, "severity": "必改", "category": "画面", "comment": "调整角标"}],
                }
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_imp, timeout=10) as r:
            imp = json.loads(r.read().decode("utf-8"))
        assert imp["release_blocked"] is True
        assert imp["edl_url"].endswith("review_markers.edl")

        for ep in ("/api/matrix", "/api/review-pack", "/api/review-import"):
            bad = urllib.request.Request(
                f"{base}{ep}",
                data=json.dumps({"rel_dir": "../escape"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urllib.request.urlopen(bad, timeout=5)
                assert False, f"Expected 403 on {ep}"
            except urllib.error.HTTPError as exc:
                assert exc.code == 403

        digest = build_studio_ops_digest(artifacts_root)
        assert digest["kpis"]["review_packs"] == 1
    finally:
        server.shutdown()
        server.server_close()
