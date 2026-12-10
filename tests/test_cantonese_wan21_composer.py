"""Unit tests for muse.cantonese_wan21_composer."""
from __future__ import annotations

from pathlib import Path

import pytest

from muse.cantonese_wan21_composer import (
    escape_ffmpeg_subtitle_path,
    plan_shot_sequence_for_duration,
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
