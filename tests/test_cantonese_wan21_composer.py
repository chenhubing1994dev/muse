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
