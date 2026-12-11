"""Tests for dual-aspect editorial cover studio, creator persona audit, batch video resume, and muse.main CLI."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from muse import creative_batch_factory as cbf
from muse import creative_cover_studio as ccs
from muse import main as muse_main


def test_generate_dual_aspect_covers_and_delivery_readme(tmp_path: Path) -> None:
    covers = ccs.generate_dual_aspect_covers(
        title="本地工作流雙倍提速",
        output_dir=tmp_path,
        brand_tag="MUSE STUDIO",
        subtitle="Qwen4 寫稿 · 粵語雙畫幅",
        badge="35s 實戰",
    )
    p16 = tmp_path / covers["cover_16x9"]["file"]
    p9 = tmp_path / covers["cover_9x16"]["file"]
    assert p16.is_file() and p9.is_file()
    with Image.open(p16) as im16:
        assert im16.size == (1280, 720)
    with Image.open(p9) as im9:
        assert im9.size == (720, 1280)
    assert len(covers["cover_16x9"]["sha256"]) == 64

    readme = ccs.write_delivery_handoff_readme(
        output_dir=tmp_path,
        creative_pack={
            "topic": "本地工作流雙倍提速",
            "title_card": "本地工作流雙倍提速",
            "quality_audit": {"estimated_duration_seconds": 36.2, "score": 100},
            "platforms": {
                "xiaohongshu": {
                    "display_name": "小红书",
                    "recommended_aspect": "9:16 / 3:4",
                    "selected_title": "本地工作流實戰拆解",
                    "hashtags": ["#本地工作流"],
                    "pinned_comment": "留言交流",
                }
            },
        },
        covers=covers,
    )
    readme_text = (tmp_path / readme["file"]).read_text(encoding="utf-8")
    assert "cover_16x9.jpg" in readme_text
    assert "cover_9x16.jpg" in readme_text
    assert "本地工作流實戰拆解" in readme_text


def test_persona_profile_and_batch_covers_plus_resume(tmp_path: Path) -> None:
    persona_path = tmp_path / "persona.json"
    persona_path.write_text(
        json.dumps(
            {
                "brand_tag": "CHEN STUDIO",
                "audience": "獨立硬件玩家",
                "accent_hex": "#E0A44A",
                "extra_risk_words": ["神奇特效"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    persona = ccs.load_persona_profile(persona_path)
    assert persona["brand_tag"] == "CHEN STUDIO"

    shot = tmp_path / "shot.mp4"
    shot.write_bytes(b"mp4")
    render_calls: list[str] = []

    def _fake_bundle(**kwargs: object) -> dict[str, object]:
        out_dir = Path(str(kwargs["output_dir"]))
        render_calls.append(out_dir.name)
        manifest = {"all_qa_passed": True, "variants": {}, "covers": None}
        (out_dir / "delivery_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    items = [
        {"topic": "本地工作流神奇特效測試", "style": "editorial", "language": "zh-HK", "key_points": ["快速剪輯"]},
        {"topic": "本地剪片自動化覆核", "style": "tutorial", "language": "zh-HK", "key_points": ["自動響度檢測"]},
    ]
    out_batch = tmp_path / "batch_run"
    res1 = cbf.run_batch_creative_factory(
        items,
        out_batch,
        llm_endpoint="http://127.0.0.1:19999/v1",
        render_dual_aspect=True,
        shot_paths=[shot],
        persona=persona,
        bundle_fn=_fake_bundle,
    )
    assert len(render_calls) == 2
    assert res1["all_videos_qa_passed"] is True
    # Item 1 hit persona custom forbidden word '神奇特效'
    assert res1["items"][0]["quality_passed"] is False
    assert res1["items"][1]["quality_passed"] is True

    # Resume skips both already-completed QA-passed items
    res2 = cbf.run_batch_creative_factory(
        items,
        out_batch,
        llm_endpoint="http://127.0.0.1:19999/v1",
        render_dual_aspect=True,
        shot_paths=[shot],
        resume=True,
        persona=persona,
        bundle_fn=_fake_bundle,
    )
    assert len(render_calls) == 2  # zero new render calls!
    assert all(r["resumed_skipped"] is True for r in res2["items"])


def test_muse_main_unified_cli_subcommands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. llm-status --json
    rc_status = muse_main.main(["llm-status", "--json"])
    assert rc_status == 0
    status_data = json.loads(capsys.readouterr().out)
    assert status_data["llm_endpoints"][0]["port"] == 8080
    assert "comfyui" in status_data

    # 2. copy subcommand
    copy_dir = tmp_path / "main_copy"
    rc_copy = muse_main.main([
        "copy",
        "--topic", "本地AI剪片提效",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(copy_dir),
    ])
    assert rc_copy == 0
    capsys.readouterr()
    assert (copy_dir / "COPY_KIT.md").is_file()

    # 3. batch subcommand with --generate-covers
    batch_dir = tmp_path / "main_batch"
    rc_batch = muse_main.main([
        "batch",
        "--topic", "本地AI剪片提效",
        "--angles", "2",
        "--generate-covers",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(batch_dir),
    ])
    assert rc_batch == 0
    batch_json = json.loads(capsys.readouterr().out)
    assert batch_json["total_items"] == 2
    assert (batch_dir / "01_contrarian_pitfall" / "cover_16x9.jpg").is_file()
    assert (batch_dir / "01_contrarian_pitfall" / "cover_9x16.jpg").is_file()
    assert (batch_dir / "01_contrarian_pitfall" / "DELIVERY_README.md").is_file()
    assert (batch_dir / "studio_preview.html").is_file()
    assert (batch_dir / "publish_kit" / "publish_calendar.csv").is_file()
    assert (batch_dir / "publish_kit" / "wan21_shots_queue.json").is_file()


def test_cover_ab_themes_persona_presets_and_publish_doctor(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. Cover A/B variants + side-by-side comparison sheet + non-default theme
    ab_covers = ccs.generate_dual_aspect_covers(
        title="本地AI剪片三步提速",
        alt_title="別再手動切字幕了",
        output_dir=tmp_path / "ab",
        brand_tag="MUSE TECH LAB",
        subtitle="實戰對比測試",
        theme="emerald_tech",
        generate_ab_sheet=True,
    )
    assert (tmp_path / "ab" / "cover_16x9_b.jpg").is_file()
    assert (tmp_path / "ab" / "cover_9x16_b.jpg").is_file()
    sheet_path = tmp_path / "ab" / ab_covers["cover_ab_sheet"]["file"]
    assert sheet_path.is_file()
    with Image.open(sheet_path) as im_sheet:
        assert im_sheet.size == (1352, 460)
    assert ab_covers["cover_16x9"]["theme"] == "emerald_tech"

    # 2. Hero frame scoring distinguishes sharp textured frame from flat dark frame
    dark_img = tmp_path / "dark.jpg"
    sharp_img = tmp_path / "sharp.jpg"
    Image.new("RGB", (320, 180), (5, 5, 5)).save(dark_img, format="JPEG")
    bright = Image.new("RGB", (320, 180), (130, 125, 118))
    px = bright.load()
    for y in range(20, 160, 8):
        for x in range(20, 300):
            px[x, y] = (230, 185, 90)
    bright.save(sharp_img, format="JPEG")
    assert ccs.score_hero_frame_image(sharp_img)["score"] > ccs.score_hero_frame_image(dark_img)["score"]

    # 3. Built-in persona presets + CLI scaffold + resolve_persona_profile
    rc_list = muse_main.main(["persona", "--list", "--json"])
    assert rc_list == 0
    presets = json.loads(capsys.readouterr().out)
    assert len(presets) == 4
    scaffold_path = tmp_path / "my_persona.json"
    rc_init = muse_main.main(["persona", "--init", "cantonese_tech_lab", "--output", str(scaffold_path), "--json"])
    assert rc_init == 0
    capsys.readouterr()
    assert scaffold_path.is_file()
    assert ccs.resolve_persona_profile("cantonese_tech_lab")["brand_tag"] == "MUSE TECH LAB"
    assert ccs.resolve_persona_profile(scaffold_path)["theme"] == "obsidian_gold"

    # 4. Batch with built-in persona + --cover-ab + standalone `muse publish` refresh
    batch_dir = tmp_path / "batch_v4"
    rc_b = muse_main.main([
        "batch",
        "--topic", "本地工作流實測",
        "--angles", "2",
        "--persona", "cantonese_city_story",
        "--cover-ab",
        "--llm-endpoint", "http://127.0.0.1:19999/v1",
        "--output-dir", str(batch_dir),
    ])
    assert rc_b == 0
    capsys.readouterr()
    assert (batch_dir / "01_contrarian_pitfall" / "cover_ab_sheet.jpg").is_file()
    rc_pub = muse_main.main(["publish", str(batch_dir), "--start-date", "2026-12-12", "--interval-days", "2"])
    assert rc_pub == 0
    pub_json = json.loads(capsys.readouterr().out)
    assert pub_json["mode"] == "batch"
    assert pub_json["calendar_rows"] == 8  # 2 items x 4 platforms
    assert pub_json["wan21_shots_count"] >= 4
    csv_raw = (batch_dir / "publish_kit" / "publish_calendar.csv").read_bytes()
    assert csv_raw.startswith(b"\xef\xbb\xbf")  # UTF-8-SIG BOM for Windows Excel
    html_text = (batch_dir / "studio_preview.html").read_text(encoding="utf-8")
    assert "copyField(" in html_text and "Muse Studio 离线交付预览看板" in html_text

    # 5. Full-stack read-only doctor CLI
    rc_doc = muse_main.main(["doctor", "--json"])
    assert rc_doc == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["checks"]["offline_creative_engine_ready"] is True
    assert doc["checks"]["cover_studio_ready"] is True
    assert doc["workspace"]["free_gb"] > 0
