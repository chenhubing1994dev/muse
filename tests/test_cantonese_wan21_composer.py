"""Unit tests for muse.cantonese_wan21_composer."""
from __future__ import annotations

from pathlib import Path
import json

import pytest

from muse import cantonese_wan21_composer as mod
from muse import cli as muse_cli
from muse.cantonese_wan21_composer import (
    escape_ffmpeg_subtitle_path,
    plan_shot_sequence_for_duration,
    resolve_shot_paths,
)


def test_plan_shot_sequence_for_duration_covers_full_audio() -> None:
    seq = plan_shot_sequence_for_duration([1.0625, 4.125, 2.125], 11.68)
    # 1.0625 + 4.125 + 2.125 = 7.3125; + 1.0625 = 8.375; + 4.125 = 12.5 >= 11.68
    assert seq == [0, 1, 2, 0, 1]


def test_plan_shot_sequence_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        plan_shot_sequence_for_duration([], 5.0)
    with pytest.raises(ValueError, match="positive"):
        plan_shot_sequence_for_duration([1.0], 0.0)


def test_escape_ffmpeg_subtitle_path_relative_and_windows_safe(tmp_path: Path) -> None:
    sub = tmp_path / "out" / "subtitles.srt"
    sub.parent.mkdir(parents=True, exist_ok=True)
    sub.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    escaped = escape_ffmpeg_subtitle_path(sub, cwd=tmp_path)
    assert escaped == "out/subtitles.srt"


def test_resolve_shot_paths_from_dir_and_explicit(tmp_path: Path) -> None:
    d = tmp_path / "shots"
    d.mkdir()
    s1 = d / "01_a.mp4"
    s2 = d / "02_b.mp4"
    extra = tmp_path / "00_intro.mp4"
    for p in (s1, s2, extra):
        p.write_bytes(b"mp4")
    resolved = resolve_shot_paths([extra], d)
    assert resolved == [extra, s1, s2]
    with pytest.raises(ValueError, match="At least one shot"):
        resolve_shot_paths([], None)


def test_cli_canto_video_dispatch_and_args(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert "canto-video" in muse_cli.SUBCOMMANDS
    assert muse_cli.SUBCOMMANDS["canto-video"][0] == "muse.cantonese_wan21_composer"

    shots_dir = tmp_path / "shots"
    shots_dir.mkdir()
    shot_a = shots_dir / "shot_a.mp4"
    shot_a.write_bytes(b"mp4")
    script_file = tmp_path / "script.txt"
    script_file.write_text("大家好，測試字幕合成。", encoding="utf-8")
    out_dir = tmp_path / "out"

    captured: dict[str, object] = {}

    def _fake_compose(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"pipeline": "mock", "final_mp4": {"file": "demo.mp4", "full_decode_ok": True}}

    monkeypatch.setattr(mod, "compose_cantonese_wan21_video", _fake_compose)
    rc = muse_cli.main([
        "canto-video",
        "--text-file", str(script_file),
        "--shots-dir", str(shots_dir),
        "--output-dir", str(out_dir),
        "--width", "832",
        "--height", "480",
        "--fps", "16",
    ])
    assert rc == 0
    assert captured["narration_text"] == "大家好，測試字幕合成。"
    assert captured["shot_paths"] == [shot_a]
    assert captured["output_dir"] == str(out_dir)
    payload = json.loads(capsys.readouterr().out)
    assert payload["final_mp4"]["full_decode_ok"] is True


def test_one_click_video_cli_forwards_burn_subtitles(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from muse import one_click_video as ocv

    captured: dict[str, object] = {}

    def _fake_run(workspace: str, **kwargs: object) -> dict[str, object]:
        captured.clear()
        captured.update(kwargs)
        return {"ok": True, "plan_id": "vid-test", "product": {}, "qa": {"passed": True}}

    monkeypatch.setattr(ocv, "run_one_click_video_via_commander", _fake_run)
    rc_off = ocv.main(["produce", "--topic", "demo", "--json"])
    assert rc_off == 0
    assert captured["burn_ass_subtitles"] is False
    capsys.readouterr()

    rc_on = ocv.main(["produce", "--topic", "demo", "--burn-subtitles", "--json"])
    assert rc_on == 0
    assert captured["burn_ass_subtitles"] is True
    capsys.readouterr()


def test_sha256_file_deduplicated_to_muse_hashing() -> None:
    from muse import hashing

    assert mod._sha256_file is hashing.sha256_file


def test_parse_srt_cues_and_ass_generation() -> None:
    from muse.video_hyperfusion_engine import build_cinematic_ass_subtitles

    srt = (
        "1\n"
        "00:00:00,200 --> 00:00:02,450\n"
        "大家好，歡迎來到 Muse 本地創作工場。\n\n"
        "2\n"
        "00:00:02,600 --> 00:00:05,100\n"
        "今日實測粵語字幕同硬件加速。\n"
    )
    cues = mod.parse_srt_cues(srt)
    assert len(cues) == 2
    assert cues[0]["start_seconds"] == pytest.approx(0.2)
    assert cues[0]["end_seconds"] == pytest.approx(2.45)
    assert "Muse" in cues[0]["text"]
    ass_text = build_cinematic_ass_subtitles(cues, width=832, height=480, karaoke=True)
    assert "[V4+ Styles]" in ass_text
    assert "PlayResX: 832" in ass_text
    assert "Dialogue:" in ass_text


def test_plan_shot_sequence_accounts_for_xfade_and_avoids_adjacent_repeat() -> None:
    seq = plan_shot_sequence_for_duration([2.0, 2.0], 5.4, avoid_adjacent_repeat=True, transition_seconds=0.35)
    assert len(seq) == 4
    assert all(seq[i] != seq[i + 1] for i in range(len(seq) - 1))


def test_build_video_filter_complex_xfade_and_concat_modes() -> None:
    fc_xfade, pad_xfade = mod._build_video_filter_complex(
        clip_durations=[2.0, 2.5, 2.0],
        width=832,
        height=480,
        fps=16,
        color_grade="obsidian_gold",
        transition_seconds=0.35,
        subtitle_filter_expr="ass='out/subtitles.ass'",
    )
    assert pad_xfade == "[vout]"
    assert "xfade=" in fc_xfade
    assert "unsharp=" in fc_xfade
    assert "ass='out/subtitles.ass'" in fc_xfade

    fc_concat, pad_concat = mod._build_video_filter_complex(
        clip_durations=[2.0, 2.5],
        width=832,
        height=480,
        fps=16,
        color_grade="none",
        transition_seconds=0.0,
        subtitle_filter_expr="subtitles='out/subtitles.srt'",
    )
    assert pad_concat == "[vsub]"
    assert "concat=n=2" in fc_concat
    assert "xfade=" not in fc_concat


def test_cli_canto_video_forwards_quality_and_encoder_flags(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    shot_a = tmp_path / "shot_a.mp4"
    shot_a.write_bytes(b"mp4")
    captured: dict[str, object] = {}

    def _fake_compose(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"pipeline": "mock", "final_mp4": {"file": "demo.mp4", "full_decode_ok": True}}

    monkeypatch.setattr(mod, "compose_cantonese_wan21_video", _fake_compose)
    rc = mod.main([
        "--text", "測試新參數",
        "--shot", str(shot_a),
        "--output-dir", str(tmp_path / "out"),
        "--encoder", "h264_amf",
        "--color-grade", "teal_amber",
        "--transition-seconds", "0.25",
        "--subtitle-mode", "srt",
        "--no-bgm",
        "--allow-adjacent-repeat",
    ])
    assert rc == 0
    assert captured["video_encoder"] == "h264_amf"
    assert captured["color_grade"] == "teal_amber"
    assert captured["transition_seconds"] == pytest.approx(0.25)
    assert captured["subtitle_mode"] == "srt"
    assert captured["enable_bgm_ducking"] is False
    assert captured["avoid_adjacent_repeat"] is False
    capsys.readouterr()


def test_broadcast_caption_cues_splits_clean_script_and_preserves_breath_gaps() -> None:
    script = (
        "大家好！今日同大家分享本地工作流點樣幫創作者省時又高質。"
        "呢條片全程離線合成，用到粵語語音、卡拉OK字幕、電影級調色同埋平滑轉場。"
        "硬件加速導出之後，自動通過響度同畫質檢測，即刻可以交付。"
    )
    asr_cues = [{"start_seconds": 0.1, "end_seconds": 23.4, "text": "garbled single block"}]
    cues = mod.build_broadcast_caption_cues(script, asr_cues, 23.6, max_units_per_cue=15.0, pause_gap_seconds=0.14)
    assert len(cues) >= 5
    assert cues[0]["start_seconds"] == pytest.approx(0.1)
    assert cues[-1]["end_seconds"] == pytest.approx(23.4)
    joined = "".join(c["text"] for c in cues)
    assert "離線合成" in joined
    assert "即刻可以交付" in joined
    assert "garbled" not in joined
    # Verify monotonic timing with breath gaps between phrases
    for prev, nxt in zip(cues, cues[1:]):
        assert nxt["start_seconds"] >= prev["end_seconds"]


def test_editorial_ass_subtitles_and_title_card() -> None:
    from muse.video_hyperfusion_engine import build_cinematic_ass_subtitles

    cues = [
        {"start_seconds": 0.2, "end_seconds": 2.8, "text": "呢條片全程離線合成，Muse 48kHz 實測通過。"},
    ]
    ass = build_cinematic_ass_subtitles(
        cues,
        width=832,
        height=480,
        subtitle_style="editorial",
        title_card="MUSE 本地創作流",
        brand_tag="MUSE STUDIO",
    )
    assert "Style: MuseTitle," in ass
    assert "Style: MuseTag," in ass
    assert "MUSE 本地創作流" in ass
    assert "MUSE STUDIO" in ass
    assert r"\kf" not in ass
    assert r"\fscx97" not in ass
    assert r"{\c&H" in ass  # gold highlight on Muse / 48


def test_cinema_video_filter_has_shot_variation_scrim_grain_and_no_ppt_wipes() -> None:
    fc, pad = mod._build_video_filter_complex(
        clip_durations=[2.0, 2.0, 2.0, 2.0],
        width=832,
        height=480,
        fps=24,
        color_grade="obsidian_gold",
        transition_seconds=0.35,
        subtitle_filter_expr="ass='out/subtitles.ass'",
        shot_indices=[0, 1, 0, 0],
        enable_shot_variation=True,
        cinema_finish=True,
        transition_style="cinema",
    )
    assert pad == "[vout]"
    assert "smoothleft" not in fc
    assert "smoothright" not in fc
    assert "transition=dissolve" in fc
    assert "hflip," in fc
    assert "drawbox=" in fc
    assert "vignette=" in fc
    assert "noise=alls=3" in fc


def test_cinema_warm_ambient_bgm_and_voice_polish_filter() -> None:
    from muse.video_compose_quality import build_ambient_bgm_lavfi, build_hybrid_ducking_audio_filter

    lavfi = build_ambient_bgm_lavfi(24.0, style="cinema_warm")
    assert "55*t" in lavfi
    assert "aevalsrc=" in lavfi

    afc = build_hybrid_ducking_audio_filter(
        bgm_tone_filter="lowpass=f=4200,highpass=f=50,",
        bgm_vol_expr="0.15",
        enable_sidechain=True,
        cinema_voice_polish=True,
        tail_pad_seconds=0.45,
    )
    assert "equalizer=f=180" in afc
    assert "equalizer=f=6600" in afc
    assert "apad=pad_dur=0.450" in afc


def test_broadcast_caption_cues_splits_long_opening_clause_crisply() -> None:
    from muse.video_hyperfusion_engine import measure_visual_units

    script = (
        "大家好！今日同大家分享本地工作流點樣幫創作者省時又高質。"
        "呢條片全程離線合成，用到粵語語音、卡拉OK字幕、電影級調色同埋平滑轉場。"
        "硬件加速導出之後，自動通過響度同畫質檢測，即刻可以交付。"
    )
    asr_cues = [{"start_seconds": 0.1, "end_seconds": 23.4, "text": "raw"}]
    cues = mod.build_broadcast_caption_cues(script, asr_cues, 23.6, max_units_per_cue=15.0, pause_gap_seconds=0.14)
    assert len(cues) >= 7
    assert max(measure_visual_units(c["text"]) for c in cues) <= 18.0
    assert cues[0]["end_seconds"] - cues[0]["start_seconds"] < 4.5


def test_editorial_ass_outro_card_emits_closing_tag() -> None:
    from muse.video_hyperfusion_engine import build_cinematic_ass_subtitles

    cues = [{"start_seconds": 0.2, "end_seconds": 22.0, "text": "硬件加速導出之後，即刻可以交付。"}]
    ass = build_cinematic_ass_subtitles(
        cues,
        width=1280,
        height=720,
        subtitle_style="editorial",
        title_card="MUSE 本地創作流",
        brand_tag="MUSE STUDIO · CANTONESE",
        outro_card="MUSE STUDIO · 100% 本地離線交付",
        total_duration_seconds=24.0,
    )
    assert "MUSE STUDIO · 100% 本地離線交付" in ass
    assert r"{\an8\blur0.6\fad(260,340)}MUSE STUDIO · 100% 本地離線交付" in ass


def test_portrait_cinema_blur_filter_builds_bokeh_backdrop_and_gold_framed_hero() -> None:
    fc, pad = mod._build_video_filter_complex(
        clip_durations=[3.0, 3.0, 3.0],
        width=720,
        height=1280,
        fps=24,
        color_grade="obsidian_gold",
        transition_seconds=0.35,
        subtitle_filter_expr="ass='out/subtitles.ass'",
        shot_indices=[0, 1, 0],
        enable_shot_variation=True,
        cinema_finish=True,
        transition_style="cinema",
        layout_mode="cinema_blur",
    )
    assert pad == "[vout]"
    assert "split=2[pbg0][pfg0]" in fc
    assert "gblur=sigma=24" in fc
    assert "pad=iw:ih+4:0:2:color=0xC8A15A@0.55" in fc
    assert "overlay=(W-w)/2:(H-h)*0.44" in fc
    assert "crop=iw/1.08:ih/1.08," in fc


def test_cli_preset_portrait_720p_and_outro_card_forwarding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    shot_a = tmp_path / "shot_a.mp4"
    shot_a.write_bytes(b"mp4")
    captured: dict[str, object] = {}

    def _fake_compose(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"pipeline": "mock", "final_mp4": {"file": "shorts.mp4", "full_decode_ok": True}}

    monkeypatch.setattr(mod, "compose_cantonese_wan21_video", _fake_compose)
    rc = mod.main([
        "--text", "測試豎屏交付",
        "--shot", str(shot_a),
        "--output-dir", str(tmp_path / "out_9x16"),
        "--preset", "portrait_720p",
        "--outro-card", "MUSE STUDIO · 100% 本地離線交付",
    ])
    assert rc == 0
    assert captured["width"] == 720
    assert captured["height"] == 1280
    assert captured["fps"] == 24
    assert captured["layout_mode"] == "cinema_blur"
    assert captured["outro_card"] == "MUSE STUDIO · 100% 本地離線交付"
    capsys.readouterr()


def test_dual_aspect_bundle_reuses_asr_and_audio_master_across_presets(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shot_a = tmp_path / "shot_a.mp4"
    shot_a.write_bytes(b"mp4")
    calls: list[dict[str, object]] = []

    def _fake_compose(**kwargs: object) -> dict[str, object]:
        calls.append(dict(kwargs))
        out_dir = Path(str(kwargs["output_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "cantonese_narration_48k.wav").write_bytes(b"wav")
        (out_dir / "subtitles_asr.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\n測試\n", encoding="utf-8")
        (out_dir / "mastered_audio_48k.wav").write_bytes(b"master")
        mp4 = out_dir / str(kwargs["output_filename"])
        mp4.write_bytes(b"mp4data")
        sheet = out_dir / "contact_sheet.jpg"
        sheet.write_bytes(b"jpgdata")
        reused_asr = kwargs.get("precomputed_asr") is not None
        reused_audio = kwargs.get("precomputed_mastered_wav") is not None
        return {
            "encode_elapsed_seconds": 3.2,
            "asr_elapsed_seconds": 0.0 if reused_asr else 9.5,
            "asr_summary": {"status": "passed", "cue_count": 1, "reused": reused_asr},
            "audio_mix": {"enabled": True, "master_duration_seconds": 12.0, "reused_master": reused_audio},
            "video_qa": {"passed": True, "warnings": []},
            "final_mp4": {"file": mp4.name, "bytes": 7, "sha256": "a" * 64},
            "contact_sheet": {"file": sheet.name, "bytes": 7, "sha256": "b" * 64},
        }

    monkeypatch.setattr(mod, "compose_cantonese_wan21_video", _fake_compose)
    manifest = mod.compose_cantonese_dual_aspect_bundle(
        narration_text="雙畫幅測試",
        shot_paths=[shot_a],
        output_dir=tmp_path / "bundle",
        filename_stem="demo",
    )
    assert len(calls) == 2
    assert calls[0]["width"] == 1280 and calls[0]["height"] == 720 and calls[0]["layout_mode"] == "fill"
    assert calls[1]["width"] == 720 and calls[1]["height"] == 1280 and calls[1]["layout_mode"] == "cinema_blur"
    assert calls[0].get("precomputed_asr") is None
    assert calls[1].get("precomputed_asr") is not None
    assert calls[1].get("precomputed_mastered_wav") is not None
    assert manifest["all_qa_passed"] is True
    assert manifest["shared_reuse"]["asr_calls"] == 1
    assert manifest["variants"]["landscape_720p"]["asr_reused"] is False
    assert manifest["variants"]["portrait_720p"]["asr_reused"] is True
    assert manifest["variants"]["portrait_720p"]["audio_master_reused"] is True
    assert (tmp_path / "bundle" / "delivery_manifest.json").is_file()
    assert (tmp_path / "bundle" / "SHA256SUMS.txt").is_file()


def test_cli_dual_aspect_flag_invokes_bundle_builder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    shot_a = tmp_path / "shot_a.mp4"
    shot_a.write_bytes(b"mp4")
    captured: dict[str, object] = {}

    def _fake_bundle(**kwargs: object) -> dict[str, object]:
        captured.update(kwargs)
        return {"mode": "dual_aspect_studio_bundle", "all_qa_passed": True}

    monkeypatch.setattr(mod, "compose_cantonese_dual_aspect_bundle", _fake_bundle)
    rc = mod.main([
        "--text", "一鍵雙畫幅",
        "--shot", str(shot_a),
        "--output-dir", str(tmp_path / "bundle_out"),
        "--output-filename", "showcase.mp4",
        "--dual-aspect",
        "--title-card", "MUSE",
        "--outro-card", "DONE",
    ])
    assert rc == 0
    assert captured["presets"] == ["landscape_720p", "portrait_720p"]
    assert captured["filename_stem"] == "showcase"
    assert captured["generate_contact_sheet"] is True
    assert captured["title_card"] == "MUSE"
    assert captured["outro_card"] == "DONE"
    capsys.readouterr()
