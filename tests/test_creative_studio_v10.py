"""Tests for V10: multi-locale localization (zh-CN/en-US + bilingual SRT), resumable campaign video rendering & series compilation."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest

from muse import creative_campaign_planner as ccp
from muse import creative_llm_bench as clb
from muse import creative_localization as cloc
from muse import creative_studio_ops as cso
from muse import creative_studio_workbench as csw
from muse import main as muse_main
from muse.hashing import sha256_file


def _resolve_ffmpeg() -> str | None:
    return shutil.which("ffmpeg") or (r"D:\ffmpeg\bin\ffmpeg.exe" if Path(r"D:\ffmpeg\bin\ffmpeg.exe").is_file() else None)


def test_localization_zh_cn_and_en_us_preserves_srt_and_verify(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    delivery = tmp_path / "cantonese_master"
    rc = muse_main.main([
        "copy",
        "--topic", "點樣用本地工作流雙倍提速實測",
        "--persona", "cantonese_tech_lab",
        "--generate-covers",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(delivery),
    ])
    assert rc == 0
    capsys.readouterr()

    # Seed realistic master SRT + SHA256SUMS.txt
    srt_dir = delivery / "landscape_720p"
    srt_dir.mkdir(parents=True, exist_ok=True)
    master_srt = srt_dir / "subtitles.srt"
    master_srt.write_text(
        "1\n00:00:00,000 --> 00:00:02,500\n今日我哋實測點樣用本地工作流雙倍提速。\n\n"
        "2\n00:00:02,600 --> 00:00:05,200\n唔使等雲端排隊，橫豎雙畫幅一次過搞掂。\n",
        encoding="utf-8",
    )
    tracked = ["creative_pack.json", "COPY_KIT.md", "cover_16x9.jpg"]
    (delivery / "SHA256SUMS.txt").write_text(
        "\n".join(f"{sha256_file(delivery / n)}  {n}" for n in tracked) + "\n",
        encoding="utf-8",
    )

    # Run `muse localize` CLI for both zh-CN and en-US with localized covers
    rc_loc = muse_main.main([
        "localize",
        str(delivery),
        "--locales", "zh-CN,en-US",
        "--generate-covers",
        "--cover-theme", "emerald_tech",
    ])
    assert rc_loc == 0
    loc_out = json.loads(capsys.readouterr().out)
    assert loc_out["master_srt_found"] is True
    assert loc_out["master_srt_cues"] == 2
    assert set(loc_out["locales_generated"]) == {"zh-CN", "en-US"}

    # Verify zh-CN Cantonese->Mandarin adaptation & timestamp preservation
    zh_srt = (delivery / "localized" / "zh-CN" / "subtitles_zh-CN.srt").read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:02,500" in zh_srt
    assert "我们实测怎么用本地工作流双倍提速" in zh_srt
    assert "不用等云端排队，横竖双画幅一次性搞定" in zh_srt
    assert (delivery / "localized" / "zh-CN" / "cover_16x9.jpg").is_file()

    # Verify en-US overseas pack + bilingual SRT + covers
    en_pack = json.loads((delivery / "localized" / "en-US" / "creative_pack_en-US.json").read_text(encoding="utf-8"))
    assert set(en_pack["platforms"].keys()) >= {"youtube_shorts", "tiktok", "instagram_reels"}
    en_bi_srt = (delivery / "localized" / "en-US" / "subtitles_bilingual_en-US.srt").read_text(encoding="utf-8")
    assert "00:00:02,600 --> 00:00:05,200" in en_bi_srt
    assert "唔使等雲端排隊" in en_bi_srt
    assert (delivery / "localized" / "en-US" / "cover_9x16.jpg").is_file()

    # Master delivery SHA-256 verification must remain 100% intact
    vrep = clb.verify_delivery_directory(delivery)
    assert vrep["passed"] is True
    assert vrep["sha256_all_ok"] is True

    # Portable ZIP includes localized assets
    zres = cso.package_delivery_zip(delivery)
    with zipfile.ZipFile(zres["zip_file"], "r") as zf:
        names = zf.namelist()
    assert any("localized/zh-CN/subtitles_zh-CN.srt" in n for n in names)
    assert any("localized/en-US/PUBLISH_COPY_en-US.md" in n for n in names)


def test_campaign_series_resumable_render_and_real_ffmpeg_compilation(tmp_path: Path) -> None:
    ff = _resolve_ffmpeg()
    camp_dir = tmp_path / "season_demo"
    plan = ccp.plan_content_campaign(
        "本地AI視頻量產實戰",
        output_dir=camp_dir,
        episodes=2,
        execute=True,
        generate_covers=False,
        llm_endpoint="http://127.0.0.1:19999/v1",
    )
    assert plan["executed"] is True

    # Stub dual-aspect bundle generator that writes valid 2s MP4s when FFmpeg is available
    shot_pool = tmp_path / "pool"
    shot_pool.mkdir(parents=True, exist_ok=True)
    seed_shot = shot_pool / "clip_01.mp4"
    if ff:
        subprocess.run(
            [
                ff, "-y", "-f", "lavfi", "-i", "color=c=0x112233:s=640x360:r=24:d=2",
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(seed_shot),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    else:
        seed_shot.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 4096)

    call_count = 0

    def _stub_bundle(**kwargs: Any) -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        ep_out = Path(kwargs["output_dir"])
        land_dir = ep_out / "landscape_720p"
        land_dir.mkdir(parents=True, exist_ok=True)
        mp4_path = land_dir / "muse_cantonese_landscape_720p.mp4"
        shutil.copy2(seed_shot, mp4_path)
        manifest = {
            "all_qa_passed": True,
            "variants": {
                "landscape_720p": {
                    "mp4_file": "landscape_720p/muse_cantonese_landscape_720p.mp4",
                    "video_qa_passed": True,
                }
            },
        }
        (ep_out / "delivery_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    # Pass 1: renders both episodes and stitches full-season compilation
    r1 = ccp.render_campaign_series(
        camp_dir,
        auto_kinetic=False,
        shot_pool_dir=shot_pool,
        resume=True,
        build_compilation=True,
        bundle_fn=_stub_bundle,
    )
    assert call_count == 2
    assert r1["rendered_episodes"] == 2
    assert r1["skipped_episodes"] == 0
    assert r1["all_episodes_passed"] is True
    assert (camp_dir / "SERIES_CHAPTERS.txt").is_file()
    assert (camp_dir / "series_render_manifest.json").is_file()
    chapters_txt = (camp_dir / "SERIES_CHAPTERS.txt").read_text(encoding="utf-8")
    assert "00:00 EP01 " in chapters_txt
    assert "EP02 " in chapters_txt
    if ff:
        assert r1["compilation"]["stitched"] is True
        assert (camp_dir / "series_compilation_16x9.mp4").is_file()
        assert (camp_dir / "series_compilation_16x9.mp4").stat().st_size > 4096

    # Pass 2: resume=True skips both already-completed episodes cleanly
    r2 = ccp.render_campaign_series(
        camp_dir,
        auto_kinetic=False,
        shot_pool_dir=shot_pool,
        resume=True,
        build_compilation=True,
        bundle_fn=_stub_bundle,
    )
    assert call_count == 2
    assert r2["rendered_episodes"] == 0
    assert r2["skipped_episodes"] == 2

    # ZIP packager includes series compilation metadata & chapters
    zres = cso.package_delivery_zip(camp_dir)
    with zipfile.ZipFile(zres["zip_file"], "r") as zf:
        names = zf.namelist()
    assert any(n.endswith("SERIES_CHAPTERS.txt") for n in names)
    assert any(n.endswith("series_render_manifest.json") for n in names)


def test_workbench_v10_localize_and_jail(tmp_path: Path) -> None:
    assert cloc.convert_hk_to_zh_cn("我哋點樣搞掂雙畫幅") == "我们怎么搞定双画幅"
    server = csw.create_workbench_server(host="127.0.0.1", port=0, workspace_root=tmp_path)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        req_gen = urllib.request.Request(
            f"{base}/api/generate",
            data=json.dumps({
                "topic": "V10多語言衍生測試",
                "mode": "single",
                "llm_endpoint": "http://127.0.0.1:19999/v1",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_gen, timeout=20.0) as resp:
            gen_out = json.loads(resp.read().decode("utf-8"))
        rel_dir = gen_out["rel_dir"]

        req_loc = urllib.request.Request(
            f"{base}/api/localize",
            data=json.dumps({"rel_dir": rel_dir, "locales": ["zh-CN", "en-US"]}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req_loc, timeout=15.0) as resp:
            loc_res = json.loads(resp.read().decode("utf-8"))
        assert set(loc_res["locales_generated"]) == {"zh-CN", "en-US"}

        # Path-traversal jail must reject escaping artifacts/
        for ep in ("/api/localize", "/api/render-campaign"):
            bad = urllib.request.Request(
                f"{base}{ep}",
                data=json.dumps({"rel_dir": "../../Windows"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                opener.open(bad, timeout=5.0)
            assert exc_info.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)
