"""Tests for V18: Brand Glossary & Subtitle Guard + Intro/Outro Bumper Packager & Workbench UI Split."""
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


def _make_sample_mp4(mp4_path: Path, duration_sec: float = 4.0) -> None:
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


def test_glossary_guard_audit_safe_srt_fix_and_verify(tmp_path: Path, capsys) -> None:
    gl_path = tmp_path / "brand_glossary.json"
    assert muse_main(["glossary", "init", "--glossary", str(gl_path)]) == 0
    _ = capsys.readouterr()

    assert muse_main(["glossary", "add", "--glossary", str(gl_path), "--canonical", "RTX 4090", "--aliases", "4090显卡"]) == 0
    _ = capsys.readouterr()

    delivery = tmp_path / "run_gl"
    delivery.mkdir()
    srt_path = delivery / "subtitles.srt"
    srt_path.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\n今天用千问4和ffmpeg配合4090显卡做本地剪辑\n\n"
        "2\n00:00:03,000 --> 00:00:06,000\n配合wan21和comfyui跑全流程\n",
        encoding="utf-8",
    )
    (delivery / "COPY_KIT.md").write_text("# 标题\n使用 qwen 4 与 lufs 校准，绝不写全网第一。\n", encoding="utf-8")

    out_audit = tmp_path / "audit_read"
    assert muse_main(["glossary", "check", str(delivery), "--glossary", str(gl_path), "--output-dir", str(out_audit)]) == 0
    res_read = json.loads(capsys.readouterr().out)
    assert res_read["passed"] is False
    assert res_read["term_mismatches_count"] >= 6
    assert res_read["forbidden_hits_count"] == 1

    out_fix = tmp_path / "audit_fix"
    assert muse_main(["glossary", "check", str(delivery), "--glossary", str(gl_path), "--fix", "--output-dir", str(out_fix)]) == 0
    res_fix = json.loads(capsys.readouterr().out)
    assert res_fix["replacements_applied"] >= 6
    fixed_srt = srt_path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:03,000" in fixed_srt
    assert "Qwen4" in fixed_srt and "FFmpeg" in fixed_srt and "RTX 4090" in fixed_srt
    assert "Wan 2.1" in fixed_srt and "ComfyUI" in fixed_srt

    v = verify_delivery_directory(out_fix)
    assert v["passed"] is True, v


def test_intro_outro_bumper_packager_and_srt_shift_cli(tmp_path: Path, capsys) -> None:
    delivery = tmp_path / "run_bump"
    _make_sample_mp4(delivery / "landscape_720p" / "main.mp4", duration_sec=4.0)
    (delivery / "landscape_720p" / "subtitles.srt").write_text(
        "1\n00:00:00,500 --> 00:00:03,500\n欢迎收看本地创作实测\n",
        encoding="utf-8",
    )
    (delivery / "creative_pack.json").write_text(
        json.dumps(
            {
                "topic": "片头片尾封装实测",
                "title_card": "三步搞定片头片尾",
                "outro_card": "点赞订阅 · 下期见",
                "brand_tag": "MUSE LAB",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "bumper_out"
    rc = muse_main(
        [
            "bumper",
            str(delivery),
            "--intro-sec",
            "2.0",
            "--outro-sec",
            "2.0",
            "--theme",
            "emerald_tech",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["full_decode_ok"] is True
    assert res["total_duration_sec"] >= 7.5
    assert res["shifted_srt"] == "subtitles_shifted.srt"
    shifted = (out_dir / "subtitles_shifted.srt").read_text(encoding="utf-8")
    assert "00:00:02,500 --> 00:00:05,500" in shifted
    assert (out_dir / res["output_video"]).is_file()
    v = verify_delivery_directory(out_dir)
    assert v["passed"] is True, v


def test_workbench_v18_glossary_bumper_and_digest_kpis(tmp_path: Path) -> None:
    art_root = tmp_path / "artifacts"
    run = art_root / "wb_v18"
    _make_sample_mp4(run / "landscape_720p" / "clip.mp4", duration_sec=3.0)
    (run / "creative_pack.json").write_text(
        json.dumps({"topic": "V18测试", "narration_script": "使用 ffmpeg 和 qwen4 加速"}, ensure_ascii=False),
        encoding="utf-8",
    )

    server = create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        # 1. GET / serves extracted UI HTML
        with urllib.request.urlopen(f"{base}/", timeout=10) as resp:
            assert resp.status == 200
            html_body = resp.read().decode("utf-8")
            assert "Muse Local Studio Workbench" in html_body
            assert "片头片尾封装" in html_body

        # 2. GET /api/glossary
        with urllib.request.urlopen(f"{base}/api/glossary", timeout=10) as resp:
            assert resp.status == 200
            gl = json.loads(resp.read().decode("utf-8"))
            assert len(gl["terms"]) >= 6

        # 3. Path traversal rejection on both new POST endpoints
        for ep in ("/api/glossary-check", "/api/bumper"):
            bad = urllib.request.Request(
                f"{base}{ep}",
                data=json.dumps({"rel_dir": "../outside"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urllib.request.urlopen(bad, timeout=10)
                raise AssertionError(f"Expected 403 for {ep}")
            except urllib.error.HTTPError as exc:
                assert exc.code == 403

        # 4. POST /api/glossary-check with apply_fixes=True
        g_req = urllib.request.Request(
            f"{base}/api/glossary-check",
            data=json.dumps({"rel_dir": "wb_v18", "apply_fixes": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(g_req, timeout=15) as resp:
            assert resp.status == 200
            g_res = json.loads(resp.read().decode("utf-8"))
            assert g_res["replacements_applied"] == 2

        # 5. POST /api/bumper + serve packaged MP4
        b_req = urllib.request.Request(
            f"{base}/api/bumper",
            data=json.dumps({"rel_dir": "wb_v18", "intro_sec": 1.5, "outro_sec": 1.5}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(b_req, timeout=60) as resp:
            assert resp.status == 200
            b_res = json.loads(resp.read().decode("utf-8"))
            assert b_res["full_decode_ok"] is True
            assert b_res["packaged_url"].endswith("_packaged.mp4")
        with urllib.request.urlopen(f"{base}{b_res['packaged_url']}", timeout=10) as resp:
            assert resp.status == 200
            assert len(resp.read()) > 4096
    finally:
        server.shutdown()
        server.server_close()

    digest = build_studio_ops_digest(art_root)
    assert digest["kpis"]["glossary_audits"] == 1
    assert digest["kpis"]["bumper_packages"] == 1
