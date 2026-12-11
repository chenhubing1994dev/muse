"""FFprobe media stream probing & technical QA report helpers for video_product_builder."""

from __future__ import annotations

import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any

from muse.video_product_helpers import VideoProductError, _hash_file


def _probe_media_duration_seconds(path: Path, ffprobe_path: str, *, stream_type: str) -> float:
    """Read one media stream's duration; fail closed when ffprobe cannot prove it."""
    from muse import video_product_builder as _vpb

    if stream_type not in {"video", "audio"}:
        raise ValueError("stream_type must be video or audio")
    result = _vpb.subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise VideoProductError(
            f"FFprobe could not measure {stream_type} duration: " + str((result.stderr or "")[-500:])
        )
    try:
        document = json.loads(result.stdout)
        streams = document.get("streams") if isinstance(document, dict) else None
        stream = next(item for item in streams if isinstance(item, dict) and item.get("codec_type") == stream_type)
        raw_duration = stream.get("duration") or document.get("format", {}).get("duration")
        duration = float(raw_duration)
    except (TypeError, ValueError, KeyError, StopIteration, AttributeError):
        raise VideoProductError(f"FFprobe did not return a usable {stream_type} duration") from None
    if not math.isfinite(duration) or duration <= 0:
        raise VideoProductError(f"FFprobe returned an invalid {stream_type} duration")
    return duration


def _probe_video_stream_metadata(path: Path, ffprobe_path: str) -> tuple[int, int, float, int]:
    """Read actual video dimensions, frame rate and decoded frame count from FFprobe."""
    from muse import video_product_builder as _vpb

    result = _vpb.subprocess.run(
        [
            ffprobe_path,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=codec_type,width,height,avg_frame_rate,r_frame_rate,nb_read_frames,nb_frames",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if result.returncode != 0:
        raise VideoProductError(
            "FFprobe could not inspect video stream metadata: " + str((result.stderr or "")[-500:])
        )
    try:
        document = json.loads(result.stdout)
        streams = document.get("streams") if isinstance(document, dict) else None
        stream = next(
            item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"
        )
        width = int(stream["width"])
        height = int(stream["height"])
        raw_rate = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
        frame_rate = float(Fraction(raw_rate))
        raw_frames = stream.get("nb_read_frames") or stream.get("nb_frames")
        frames = int(raw_frames)
    except (TypeError, ValueError, KeyError, StopIteration, AttributeError, ZeroDivisionError):
        raise VideoProductError(
            "FFprobe did not return usable video dimensions, frame rate and frame count"
        ) from None
    if width <= 0 or height <= 0 or not math.isfinite(frame_rate) or frame_rate <= 0 or frames <= 0:
        raise VideoProductError("FFprobe returned invalid video stream metadata")
    return width, height, frame_rate, frames


def _inspect_product_video(
    path: Path,
    *,
    ffprobe_path: str | None,
    ffmpeg_path: str | None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    expected_fps: float | None = None,
    require_audio: bool = False,
    speech_windows: list[tuple[float, float]] | None = None,
    timeout_seconds: int = 900,
) -> dict[str, Any]:
    """Persist a portable technical QA report for one rendered MP4."""
    from muse import video_product_builder as _vpb

    raw = _vpb.inspect_video_file(
        path,
        ffprobe_path=ffprobe_path,
        ffmpeg_path=ffmpeg_path,
        expected_width=expected_width,
        expected_height=expected_height,
        expected_fps=expected_fps,
        require_audio=require_audio,
        speech_windows=speech_windows,
        timeout_seconds=timeout_seconds,
    )
    report = (
        dict(raw)
        if isinstance(raw, dict)
        else {
            "status": "failed",
            "missing_tools": [],
            "checks": {"inspection": {"passed": False, "detail": "QA returned an invalid result"}},
            "metadata": {},
        }
    )
    if report.get("status") not in {"passed", "failed", "blocked"}:
        report["status"] = "failed"
        checks = report.get("checks")
        if not isinstance(checks, dict):
            checks = {}
        checks["inspection"] = {"passed": False, "detail": "QA returned an unknown status"}
        report["checks"] = checks
    report["schema_version"] = 1
    report["path"] = "video.mp4"
    report["artifact_sha256"] = _hash_file(path)
    audio_quality = report.get("audio_quality")
    noise_floor = audio_quality.get("noise_floor") if isinstance(audio_quality, dict) else None
    if not isinstance(noise_floor, dict):
        noise_floor = {
            "status": "unavailable",
            "value_dbfs": None,
            "detail": "未取得噪声底测量值",
            "method": "ffmpeg_astats",
            "measurement_scope": "not_measured",
            "window_count": 0,
            "measured_duration_seconds": None,
        }
    report["noise_floor"] = dict(noise_floor)
    return report
