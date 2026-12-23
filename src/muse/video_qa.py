"""Fail-closed technical quality gate for locally rendered MP4 files.

The gate verifies container metadata and performs a full FFmpeg decode. It does
not claim editorial, factual, rights, or platform-policy approval.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from typing import Callable
import argparse

from muse.media import discover_media_tools


def _rate(value: object) -> float | None:
    try:
        result = float(Fraction(str(value)))
    except (ValueError, ZeroDivisionError, TypeError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def _check(passed: bool, detail: str) -> dict[str, object]:
    return {"passed": bool(passed), "detail": detail}


def _detected_intervals(stderr: str, detector: str) -> list[dict[str, float]]:
    """Parse bounded FFmpeg detector summaries without treating them as verdicts."""
    pattern = re.compile(
        rf"{re.escape(detector)}_start:\s*(-?\d+(?:\.\d+)?).*?"
        rf"{re.escape(detector)}_duration:\s*(\d+(?:\.\d+)?)",
        re.IGNORECASE | re.DOTALL,
    )
    intervals: list[dict[str, float]] = []
    for match in pattern.finditer(stderr):
        try:
            start, duration = float(match.group(1)), float(match.group(2))
        except ValueError:
            continue
        if math.isfinite(start) and math.isfinite(duration) and duration >= 0:
            intervals.append({"start_seconds": start, "duration_seconds": duration})
    return intervals


def _quality_signal_report(stderr: str, *, has_audio: bool,
                           black_warning_seconds: float,
                           freeze_warning_seconds: float,
                           silence_warning_seconds: float) -> tuple[dict[str, object], list[dict[str, object]]]:
    black = _detected_intervals(stderr, "black")
    frozen = _detected_intervals(stderr, "freeze")
    silent = _detected_intervals(stderr, "silence") if has_audio else []
    warnings: list[dict[str, object]] = []
    for code, label, intervals, threshold in (
        ("sustained_black", "Sustained black frames detected", black, black_warning_seconds),
        ("frozen_frames", "Potential frozen frame interval detected", frozen, freeze_warning_seconds),
        ("sustained_silence", "Sustained audio silence detected", silent, silence_warning_seconds),
    ):
        for interval in intervals:
            if interval["duration_seconds"] >= threshold:
                warnings.append({"code": code, "message": label, **interval,
                                 "review_threshold_seconds": threshold})
    return ({"status": "observed", "method": "ffmpeg_blackdetect_freezedetect_silencedetect",
             "black_intervals": black, "frozen_intervals": frozen,
             "silent_intervals": silent,
             "note": "Heuristic signals only; intentional fades, pauses or static shots require editorial review."},
            warnings)


def _audio_quality_report(
    stderr: str, *, has_audio: bool, noise_floor_stderr: str | None = None,
    noise_floor_scope: str = "full_audio_fallback", noise_floor_window_count: int = 0,
    noise_floor_duration_seconds: float | None = None,
) -> tuple[dict[str, object], list[dict[str, object]]]: 
    """Parse FFmpeg EBU R128/astats measurements; absent metrics never count as a pass."""
    if not has_audio:
        return ({"status": "not_applicable", "method": "ffmpeg_ebur128_astats",
                 "noise_floor": {"status": "not_applicable", "value_dbfs": None,
                                 "detail": "无音频轨道", "method": "ffmpeg_astats",
                                 "measurement_scope": "not_applicable"},
                 "missing_metrics": []}, [])

    def number(pattern: str) -> float | None:
        match = re.search(pattern, stderr, re.IGNORECASE | re.DOTALL)
        if not match:
            return None
        try:
            value = float(match.group(1))
        except (TypeError, ValueError):
            return None
        return value if math.isfinite(value) else None

    # Anchor to the final EBU R128 summary, not the early-window rolling I: values.
    integrated = number(r"Integrated loudness:\s*I:\s*(-?\d+(?:\.\d+)?)\s*LUFS")
    true_peak = number(r"True peak:\s*Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS")
    peak_level = number(r"Overall\s+.*?Peak level dB:\s*(-?\d+(?:\.\d+)?)")
    rms = number(r"Overall\s+.*?RMS level dB:\s*(-?\d+(?:\.\d+)?)")
    noise_source = noise_floor_stderr if noise_floor_stderr is not None else stderr
    noise_match = re.search(
        r"Overall\s+.*?Noise floor dB:\s*([+-]?(?:inf|\d+(?:\.\d+)?))",
        noise_source, re.IGNORECASE | re.DOTALL,
    )
    if noise_match is None:
        noise_floor = {"status": "unavailable", "value_dbfs": None,
                       "detail": "未取得噪声底测量值", "method": "ffmpeg_astats",
                       "measurement_scope": noise_floor_scope}
    elif "inf" in noise_match.group(1).casefold():
        noise_floor = {"status": "unmeasurable", "value_dbfs": None,
                       "detail": "无法测得（数字静音）", "method": "ffmpeg_astats",
                       "measurement_scope": noise_floor_scope}
    else:
        noise_value = float(noise_match.group(1))
        noise_floor = {"status": "measured", "value_dbfs": noise_value,
                       "detail": f"噪声底 {noise_value:.1f} dBFS", "method": "ffmpeg_astats",
                       "measurement_scope": noise_floor_scope}
    noise_floor["window_count"] = noise_floor_window_count
    noise_floor["measured_duration_seconds"] = (
        round(noise_floor_duration_seconds, 6)
        if isinstance(noise_floor_duration_seconds, (int, float)) and math.isfinite(noise_floor_duration_seconds)
        else None
    )
    missing = [name for name, value in (
        ("integrated_lufs", integrated), ("true_peak_dbfs", true_peak),
        ("peak_level_dbfs", peak_level),
    ) if value is None]
    clipping_suspected = peak_level is not None and peak_level >= -0.1
    report: dict[str, object] = {
        "status": "observed" if not missing else "unavailable",
        "method": "ffmpeg_ebur128_astats",
        "integrated_lufs": integrated, "true_peak_dbfs": true_peak,
        "peak_level_dbfs": peak_level, "rms_dbfs": rms,
        "noise_floor": noise_floor,
        "clipping_suspected": clipping_suspected,
        "clipping_detection": "peak_level_heuristic_not_exact_sample_count",
        "missing_metrics": missing,
        "thresholds": {"integrated_lufs_min": -24.0, "integrated_lufs_max": -14.0,
                       "true_peak_max_dbfs": -1.0, "peak_level_clipping_suspect_dbfs": -0.1},
    }
    warnings: list[dict[str, object]] = []
    if integrated is not None and integrated > -14.0:
        warnings.append({"code": "audio_loudness_high", "message": "Integrated loudness is above the review target", "value": integrated, "unit": "LUFS"})
    elif integrated is not None and integrated < -24.0:
        warnings.append({"code": "audio_loudness_low", "message": "Integrated loudness is below the review target", "value": integrated, "unit": "LUFS"})
    if true_peak is not None and true_peak > -1.0:
        warnings.append({"code": "audio_true_peak_high", "message": "True peak exceeds the -1 dBFS review ceiling", "value": true_peak, "unit": "dBFS"})
    if clipping_suspected:
        warnings.append({"code": "audio_clipping_suspected", "message": "Sample peak is at the digital ceiling; inspect for clipping (heuristic, not a clipped-sample count)", "value": peak_level, "unit": "dBFS"})
    if missing:
        warnings.append({"code": "audio_metrics_incomplete", "message": "Audio quality measurements are incomplete", "missing_metrics": missing})
    return report, warnings




def map_warnings_to_storyboard_scenes(
    warnings: list[dict[str, object]],
    storyboard: dict[str, object],
    *,
    timeline_offset_seconds: float = 0.0,
) -> list[dict[str, object]]:
    """Attach heuristic QA intervals to explicit or sequential storyboard timing.

    Explicit timeline_start_seconds/timeline_end_seconds already include all
    transitions and offsets. Otherwise scene durations are accumulated and the
    caller must provide any intro/bookend offset; this function never guesses.
    """
    if not isinstance(warnings, list):
        raise ValueError("warnings must be a list")
    if not isinstance(storyboard, dict) or not isinstance(storyboard.get("scenes"), list):
        raise ValueError("storyboard must contain a scenes list")
    if (isinstance(timeline_offset_seconds, bool)
            or not isinstance(timeline_offset_seconds, (int, float))
            or not math.isfinite(timeline_offset_seconds)
            or timeline_offset_seconds < 0):
        raise ValueError("timeline_offset_seconds must be finite and non-negative")

    scene_ranges: list[dict[str, object]] = []
    scenes = storyboard["scenes"]
    if any(not isinstance(scene, dict) for scene in scenes):
        raise ValueError("each storyboard scene must be an object")
    explicit_timing_flags = [
        "timeline_start_seconds" in scene or "timeline_end_seconds" in scene
        for scene in scenes
    ]
    if any(explicit_timing_flags) and not all(
        "timeline_start_seconds" in scene and "timeline_end_seconds" in scene
        for scene in scenes
    ):
        raise ValueError("each scene must provide both timeline_start_seconds and timeline_end_seconds")
    explicit_timeline = bool(explicit_timing_flags and all(explicit_timing_flags))
    if explicit_timeline and timeline_offset_seconds != 0:
        raise ValueError("timeline_offset_seconds must be zero when explicit scene timeline intervals are provided")
    cursor = float(timeline_offset_seconds)
    for index, scene in enumerate(scenes, start=1):
        if explicit_timeline:
            start = scene.get("timeline_start_seconds")
            end = scene.get("timeline_end_seconds")
            if (isinstance(start, bool) or not isinstance(start, (int, float))
                    or not math.isfinite(start) or start < 0
                    or isinstance(end, bool) or not isinstance(end, (int, float))
                    or not math.isfinite(end) or end <= start):
                raise ValueError(f"scene timeline interval must be finite and increasing (scene {index})")
            scene_start, scene_end = float(start), float(end)
        else:
            duration = scene.get("duration_seconds", scene.get("source_duration_seconds"))
            if (isinstance(duration, bool) or not isinstance(duration, (int, float))
                    or not math.isfinite(duration) or duration <= 0):
                raise ValueError(f"scene duration must be positive and finite (scene {index})")
            scene_start = cursor
            scene_end = round(cursor + float(duration), 6)
            cursor = scene_end
        scene_ranges.append({
            "scene_id": scene.get("id"),
            "source_file": scene.get("source_file", scene.get("source_asset")),
            "scene_start_seconds": round(scene_start, 6),
            "scene_end_seconds": round(scene_end, 6),
        })
    mapped: list[dict[str, object]] = []
    for warning in warnings:
        if not isinstance(warning, dict):
            raise ValueError("warning interval must be an object")
        start, duration = warning.get("start_seconds"), warning.get("duration_seconds")
        if start is None and duration is None:
            mapped.append({
                **warning,
                "mapping_status": "not_time_based",
                "storyboard_matches": [],
            })
            continue
        if (isinstance(start, bool) or not isinstance(start, (int, float))
                or not math.isfinite(start) or start < 0
                or isinstance(duration, bool) or not isinstance(duration, (int, float))
                or not math.isfinite(duration) or duration <= 0):
            raise ValueError("warning interval must have finite non-negative start and positive duration")
        warning_start, warning_end = float(start), float(start) + float(duration)
        matches: list[dict[str, object]] = []
        for scene_range in scene_ranges:
            overlap_start = max(warning_start, float(scene_range["scene_start_seconds"]))
            overlap_end = min(warning_end, float(scene_range["scene_end_seconds"]))
            # FFmpeg and storyboard timestamps are rounded independently; ignore
            # sub-10-microsecond boundary noise rather than inventing a second match.
            if overlap_end - overlap_start <= 1e-5:
                continue
            matches.append({
                **scene_range,
                "overlap_start_seconds": round(overlap_start, 6),
                "overlap_end_seconds": round(overlap_end, 6),
                "overlap_seconds": round(overlap_end - overlap_start, 6),
            })
        mapped.append({
            **warning,
            "mapping_status": "mapped" if matches else "outside_storyboard",
            "storyboard_matches": matches,
        })
    return mapped


def inspect_video_file(
    path: str | Path,
    *,
    ffprobe_path: str | None,
    ffmpeg_path: str | None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    expected_fps: float | None = None,
    min_duration_seconds: float = 0.1,
    max_duration_seconds: float | None = None,
    require_audio: bool = False,
    speech_windows: list[tuple[float, float]] | None = None,
    black_warning_seconds: float = 0.5,
    freeze_warning_seconds: float = 1.0,
    silence_warning_seconds: float = 1.0,
    runner: Callable = subprocess.run,
    timeout_seconds: int = 900,
) -> dict[str, object]:
    """Probe and fully decode an MP4; missing tools are blocked, never passed."""
    source = Path(path)
    if source.suffix.casefold() != ".mp4":
        raise ValueError("video QA currently accepts .mp4 files only")
    if not source.is_file() or source.is_symlink():
        raise FileNotFoundError("video file is missing or unsafe")
    if timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    for name, value in (("expected_width", expected_width), ("expected_height", expected_height)):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
            raise ValueError(f"{name} must be a positive integer")
    if expected_fps is not None and (isinstance(expected_fps, bool) or not isinstance(expected_fps, (int, float)) or not math.isfinite(expected_fps) or expected_fps <= 0):
        raise ValueError("expected_fps must be positive and finite")
    if not math.isfinite(min_duration_seconds) or min_duration_seconds <= 0:
        raise ValueError("min_duration_seconds must be positive and finite")
    if max_duration_seconds is not None and (not math.isfinite(max_duration_seconds) or max_duration_seconds < min_duration_seconds):
        raise ValueError("max_duration_seconds must be finite and >= min_duration_seconds")
    for name, value in (("black_warning_seconds", black_warning_seconds),
                        ("freeze_warning_seconds", freeze_warning_seconds),
                        ("silence_warning_seconds", silence_warning_seconds)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be positive and finite")

    missing = [name for name, executable in (("ffprobe", ffprobe_path), ("ffmpeg", ffmpeg_path)) if not executable]
    if missing:
        return {"status": "blocked", "path": str(source), "missing_tools": missing,
                "checks": {}, "metadata": {},
                "quality_signals": {"status": "unavailable", "method": "ffmpeg_blackdetect_freezedetect_silencedetect"},
                "audio_quality": {"status": "unavailable", "method": "ffmpeg_ebur128_astats",
                                  "noise_floor": {"status": "unavailable", "value_dbfs": None,
                                                  "detail": "未取得噪声底测量值", "method": "ffmpeg_astats",
                                                  "measurement_scope": "not_measured"},
                                  "missing_metrics": []},
                "warnings": []}

    checks: dict[str, dict[str, object]] = {}
    metadata: dict[str, object] = {}
    try:
        probe = runner(
            [str(ffprobe_path), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(source)],
            capture_output=True, text=True, timeout=timeout_seconds, check=False,
        )
        if probe.returncode != 0:
            detail = (probe.stderr or "ffprobe returned a non-zero exit code")[-1200:]
            return {"status": "failed", "path": str(source), "missing_tools": [],
                    "checks": {"probe": _check(False, detail)}, "metadata": {},
                    "quality_signals": {"status": "unavailable", "method": "ffmpeg_blackdetect_freezedetect_silencedetect"},
                    "audio_quality": {"status": "unavailable", "method": "ffmpeg_ebur128_astats",
                                      "noise_floor": {"status": "unavailable", "value_dbfs": None,
                                                      "detail": "未取得噪声底测量值", "method": "ffmpeg_astats",
                                                      "measurement_scope": "not_measured"},
                                      "missing_metrics": []},
                    "warnings": []}
        document = json.loads(probe.stdout)
        if not isinstance(document, dict) or not isinstance(document.get("streams"), list):
            raise ValueError("ffprobe returned an invalid document")
        format_info = document.get("format") if isinstance(document.get("format"), dict) else {}
        streams = document["streams"]
        video_streams = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"]
        audio_streams = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == "audio"]
        video = video_streams[0] if video_streams else {}
        duration_raw = format_info.get("duration") or video.get("duration")
        try:
            duration = float(duration_raw)
        except (TypeError, ValueError):
            duration = None
        normalized_speech_windows: list[tuple[float, float]] = []
        non_speech_windows: list[tuple[float, float]] = []
        if speech_windows is not None:
            if not isinstance(speech_windows, list):
                raise ValueError("speech_windows must be a list of [start, end] pairs")
            if duration is not None and math.isfinite(duration) and duration > 0 and speech_windows:
                from muse.video_audio_mix import normalize_speech_windows
                normalized_speech_windows = normalize_speech_windows(
                    speech_windows, duration, merge_gap_seconds=0.0,
                )
                cursor = 0.0
                for start, end in normalized_speech_windows:
                    if start - cursor >= 0.1:
                        non_speech_windows.append((cursor, start))
                    cursor = max(cursor, end)
                if duration - cursor >= 0.1:
                    non_speech_windows.append((cursor, duration))
        fps = _rate(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        width, height = video.get("width"), video.get("height")
        metadata = {
            "format_name": format_info.get("format_name"), "duration_seconds": duration,
            "width": width, "height": height, "fps": fps,
            "video_codec": video.get("codec_name"),
            "audio_codecs": [item.get("codec_name") for item in audio_streams],
            "file_bytes": source.stat().st_size,
        }
        format_name = str(format_info.get("format_name") or "").lower().split(",")
        checks["container"] = _check(bool(format_name and any(name in {"mp4", "mov", "m4a", "3gp", "3g2", "mj2"} for name in format_name)), f"format_name={format_info.get('format_name')}")
        checks["video_stream"] = _check(bool(video_streams), f"video_stream_count={len(video_streams)}")
        checks["duration"] = _check(duration is not None and math.isfinite(duration) and min_duration_seconds <= duration and (max_duration_seconds is None or duration <= max_duration_seconds), f"duration_seconds={duration}")
        checks["dimensions"] = _check(bool(video_streams) and isinstance(width, int) and isinstance(height, int) and width > 0 and height > 0 and (expected_width is None or width == expected_width) and (expected_height is None or height == expected_height), f"actual={width}x{height}; expected={expected_width}x{expected_height}")
        checks["frame_rate"] = _check(fps is not None and (expected_fps is None or math.isclose(fps, float(expected_fps), rel_tol=0.01, abs_tol=0.05)), f"actual_fps={fps}; expected_fps={expected_fps}")
        checks["audio_stream"] = _check(bool(audio_streams) or not require_audio, f"audio_stream_count={len(audio_streams)}; required={require_audio}")
        if source.stat().st_size <= 0:
            checks["file_size"] = _check(False, "file is empty")
        else:
            checks["file_size"] = _check(True, f"bytes={source.stat().st_size}")
        black_detect_seconds = min(0.5, float(black_warning_seconds))
        freeze_detect_seconds = min(1.0, float(freeze_warning_seconds))
        silence_detect_seconds = min(1.0, float(silence_warning_seconds))
        filters = (f"blackdetect=d={black_detect_seconds:g}:pix_th=0.10,"
                   f"freezedetect=n=-50dB:d={freeze_detect_seconds:g}")
        decode_command = [str(ffmpeg_path), "-hide_banner", "-v", "info", "-nostdin",
                          "-i", str(source), "-map", "0:v:0", "-map", "0:a?",
                          "-vf", filters]
        if audio_streams:
            decode_command.extend(["-af", f"silencedetect=n=-50dB:d={silence_detect_seconds:g},ebur128=peak=true,astats=metadata=0:reset=0"])
        decode_command.extend(["-f", "null", "-"])
        need_noise_pass = bool(audio_streams and normalized_speech_windows and non_speech_windows)
        noise_command: list[str] | None = None
        if need_noise_pass:
            selection = "not(" + "+".join(
                f"between(t,{start:.6f},{end:.6f})" for start, end in normalized_speech_windows
            ) + ")"
            noise_command = [
                str(ffmpeg_path), "-hide_banner", "-v", "info", "-nostdin", "-i", str(source),
                "-vn", "-af", f"aselect='{selection}',asetpts=N/SR/TB,astats=metadata=0:reset=0",
                "-f", "null", "-",
            ]

        def _hash_source() -> hashlib._Hash:
            h = hashlib.sha256()
            with source.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(chunk)
            return h

        def _run_noise() -> Any:
            assert noise_command is not None
            try:
                return runner(
                    noise_command, capture_output=True, text=True, timeout=timeout_seconds, check=False,
                )
            except (OSError, subprocess.SubprocessError):
                return None

        if runner is subprocess.run:
            with ThreadPoolExecutor(max_workers=3 if need_noise_pass else 2) as pool:
                decode_fut = pool.submit(
                    runner, decode_command, capture_output=True, text=True, timeout=timeout_seconds, check=False,
                )
                hash_fut = pool.submit(_hash_source)
                noise_fut = pool.submit(_run_noise) if need_noise_pass else None
                decoded = decode_fut.result()
                noise_result = noise_fut.result() if noise_fut is not None else None
                digest = hash_fut.result()
        else:
            decoded = runner(
                decode_command, capture_output=True, text=True, timeout=timeout_seconds, check=False,
            )
            noise_result = _run_noise() if need_noise_pass else None
            digest = _hash_source()

        checks["full_decode"] = _check(decoded.returncode == 0, "full decode completed" if decoded.returncode == 0 else (decoded.stderr or "ffmpeg decode failed")[-1200:])
        quality_signals, warnings = _quality_signal_report(
            decoded.stderr or "", has_audio=bool(audio_streams),
            black_warning_seconds=float(black_warning_seconds),
            freeze_warning_seconds=float(freeze_warning_seconds),
            silence_warning_seconds=float(silence_warning_seconds),
        )
        quality_signals["status"] = "observed" if decoded.returncode == 0 else "partial"
        noise_floor_stderr = decoded.stderr or ""
        noise_floor_scope = "full_audio_fallback"
        noise_floor_window_count = 0
        noise_floor_duration = duration
        if need_noise_pass:
            if noise_result is not None and noise_result.returncode == 0 and "Noise floor dB:" in (noise_result.stderr or ""):
                noise_floor_stderr = noise_result.stderr or ""
                noise_floor_scope = "non_speech_windows"
                noise_floor_window_count = len(non_speech_windows)
                noise_floor_duration = sum(end - start for start, end in non_speech_windows)
            else:
                noise_floor_scope = "full_audio_fallback_after_non_speech_measurement_failed"
        elif normalized_speech_windows:
            noise_floor_scope = "full_audio_fallback_no_non_speech_windows"
        audio_quality, audio_warnings = _audio_quality_report(
            decoded.stderr or "", has_audio=bool(audio_streams),
            noise_floor_stderr=noise_floor_stderr,
            noise_floor_scope=noise_floor_scope,
            noise_floor_window_count=noise_floor_window_count,
            noise_floor_duration_seconds=noise_floor_duration,
        )
        warnings.extend(audio_warnings)
        passed = all(item["passed"] for item in checks.values())
        return {"status": "passed" if passed else "failed", "path": str(source), "missing_tools": [],
                "checks": checks, "metadata": metadata, "quality_signals": quality_signals,
                "audio_quality": audio_quality, "warnings": warnings, "sha256": digest.hexdigest()}
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return {"status": "failed", "path": str(source), "missing_tools": [],
                "checks": {**checks, "inspection": _check(False, f"{type(exc).__name__}: {exc}")},
                "metadata": metadata,
                "quality_signals": {"status": "unavailable", "method": "ffmpeg_blackdetect_freezedetect_silencedetect"},
                "audio_quality": {"status": "unavailable", "method": "ffmpeg_ebur128_astats",
                                  "noise_floor": {"status": "unavailable", "value_dbfs": None,
                                                  "detail": "未取得噪声底测量值", "method": "ffmpeg_astats",
                                                  "measurement_scope": "not_measured"},
                                  "missing_metrics": []},
                "warnings": []}



def probe_audio_envelope_pcm16_fast(
    source: str | Path,
    *,
    ffmpeg_path: str = "ffmpeg",
    sample_rate: int = 16000,
    window_ms: int = 100,
    silence_threshold_dbfs: float = -42.0,
    timeout_seconds: float = 20.0,
    runner=subprocess.run,
) -> dict[str, object]:
    """Decode audio to mono PCM16 and analyze RMS/peak/noise-floor via Rust DSP kernel.

    Falls back automatically to the exact pure-Python path inside
    ``compute_audio_envelope_i16_fast`` when the native library is unavailable.
    """
    src = Path(source)
    if not src.is_file():
        return {"status": "unavailable", "detail": "source file missing"}
    sr = max(8000, int(sample_rate))
    samples_per_win = max(1, (sr * max(10, int(window_ms))) // 1000)
    cmd = [
        ffmpeg_path, "-hide_banner", "-loglevel", "error", "-nostdin",
        "-i", str(src), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-",
    ]
    try:
        proc = runner(cmd, capture_output=True, timeout=timeout_seconds, check=False)
        if proc.returncode != 0 or not proc.stdout:
            return {"status": "unavailable", "detail": "audio decode failed or empty"}
        from muse.native_dsp import compute_audio_envelope_i16_fast

        env = compute_audio_envelope_i16_fast(
            proc.stdout,
            samples_per_win,
            silence_threshold_dbfs=silence_threshold_dbfs,
        )
        return {
            "status": "observed",
            "backend": env["backend"],
            "noise_floor_dbfs": env["noise_floor_dbfs"],
            "silence_runs": env["silence_runs"],
            "window_count": len(env["window_rms_dbfs"]),
            "duration_seconds": round((len(proc.stdout) // 2) / sr, 3),
        }
    except Exception as exc:
        return {"status": "unavailable", "detail": f"{type(exc).__name__}: {exc}"}


def detect_storyboard_subtitle_safe_zone_risks(
    scenes: list[dict[str, object]],
    *,
    max_chars_per_line: int = 18,
    max_lines: int = 2,
) -> list[dict[str, object]]:
    """Flag storyboard scenes whose narration exceeds comfortable subtitle safe-zone density."""
    risks: list[dict[str, object]] = []
    limit = max(1, int(max_chars_per_line)) * max(1, int(max_lines))
    for idx, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            continue
        text = str(scene.get("narration") or "").strip()
        if not text:
            continue
        # Split into natural clauses to inspect longest single display segment
        clauses = [c.strip() for c in re.split(r"[，。！？；、,.!?;\n]+", text) if c.strip()]
        longest = max((len(c) for c in clauses), default=len(text))
        if longest > limit:
            risks.append({
                "kind": "subtitle_safe_zone_risk",
                "severity": "warning",
                "scene_id": scene.get("id", f"scene_{idx:02d}"),
                "scene_index": idx,
                "start_seconds": scene.get("timeline_start_seconds"),
                "duration_seconds": scene.get("duration_seconds"),
                "longest_clause_chars": longest,
                "limit_chars": limit,
                "detail": f"分镜 {idx} 单句字幕偏长（{longest} 字，建议 ≤{limit} 字以免遮挡主体或安全区）",
                "action_hint": "拆分长句或开启纪实精排双行换行",
            })
    return risks


_QA_ALERT_HINTS: dict[str, tuple[str, str]] = {
    "black_frame": ("critical", "检查转场淡入淡出或素材空帧"),
    "blackdetect": ("critical", "检查转场淡入淡出或素材空帧"),
    "freeze_frame": ("warning", "检查静帧持续时长，建议补充轻度推拉运镜"),
    "freezedetect": ("warning", "检查静帧持续时长，建议补充轻度推拉运镜"),
    "silence_gap": ("warning", "检查配音停顿或背景音乐衔接"),
    "silencedetect": ("warning", "检查配音停顿或背景音乐衔接"),
    "clipping_risk": ("critical", "降低峰值增益并重新执行响度限幅"),
    "noise_floor_high": ("warning", "启用人声降噪或在无声段压低底噪"),
    "loudness_drift": ("info", "执行双遍 loudnorm 校准至 -14~-16 LUFS"),
    "subtitle_safe_zone_risk": ("warning", "拆分长句或调高字幕底部安全边距"),
}


def build_qa_alert_digest(
    qa_report: dict[str, object],
    *,
    storyboard_scenes: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Build a deterministic, UI-ready structured QA alert digest from a QA report."""
    raw_warnings = qa_report.get("warnings") if isinstance(qa_report, dict) else []
    alerts: list[dict[str, object]] = []
    if isinstance(raw_warnings, list):
        for w in raw_warnings:
            if not isinstance(w, dict):
                continue
            code = str(w.get("kind") or w.get("type") or w.get("detector") or "quality_warning").strip().lower()
            default_sev, hint = _QA_ALERT_HINTS.get(code, ("warning", "建议在审片台逐帧复核"))
            sev = str(w.get("severity") or default_sev).strip().lower()
            if sev not in ("critical", "warning", "info"):
                sev = default_sev
            alerts.append({
                "code": code,
                "severity": sev,
                "start_seconds": w.get("start_seconds"),
                "duration_seconds": w.get("duration_seconds"),
                "scene_id": w.get("scene_id"),
                "detail": str(w.get("detail") or w.get("message") or code),
                "action_hint": str(w.get("action_hint") or hint),
            })

    if storyboard_scenes:
        for risk in detect_storyboard_subtitle_safe_zone_risks(storyboard_scenes):
            alerts.append({
                "code": str(risk["kind"]),
                "severity": str(risk["severity"]),
                "start_seconds": risk.get("start_seconds"),
                "duration_seconds": risk.get("duration_seconds"),
                "scene_id": risk.get("scene_id"),
                "detail": str(risk["detail"]),
                "action_hint": str(risk["action_hint"]),
            })

    counts = {"critical": 0, "warning": 0, "info": 0}
    for a in alerts:
        counts[str(a["severity"])] = counts.get(str(a["severity"]), 0) + 1
    return {
        "counts": {**counts, "total": len(alerts)},
        "alerts": alerts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Muse's fail-closed MP4 technical QA gate")
    parser.add_argument("video", help="MP4 file to inspect")
    parser.add_argument("--expect-width", type=int)
    parser.add_argument("--expect-height", type=int)
    parser.add_argument("--expect-fps", type=float)
    parser.add_argument("--min-duration", type=float, default=0.1)
    parser.add_argument("--max-duration", type=float)
    parser.add_argument("--require-audio", action="store_true")
    parser.add_argument("--black-warning-seconds", type=float, default=0.5)
    parser.add_argument("--freeze-warning-seconds", type=float, default=1.0)
    parser.add_argument("--silence-warning-seconds", type=float, default=1.0)
    parser.add_argument("--storyboard", type=Path, help="Optional storyboard JSON for mapping QA warning times to source scenes")
    parser.add_argument("--storyboard-offset-seconds", type=float, default=0.0, help="Seconds before the first storyboard scene (for example, an intro card)")
    parser.add_argument("--motion-diagnostics", action="store_true",
                        help="Add advisory OpenCV optical-flow diagnostics; does not affect QA pass/fail")
    parser.add_argument("--motion-max-frames", type=int, default=180,
                        help="Maximum frames sampled by optional motion diagnostics")
    args = parser.parse_args(argv)
    inventory = discover_media_tools()
    tools = {item.tool_id: item.executable for item in inventory.tools}
    result = inspect_video_file(
        args.video, ffprobe_path=tools.get("ffprobe"), ffmpeg_path=tools.get("ffmpeg"),
        expected_width=args.expect_width, expected_height=args.expect_height,
        expected_fps=args.expect_fps, min_duration_seconds=args.min_duration,
        max_duration_seconds=args.max_duration, require_audio=args.require_audio,
        black_warning_seconds=args.black_warning_seconds,
        freeze_warning_seconds=args.freeze_warning_seconds,
        silence_warning_seconds=args.silence_warning_seconds,
    )
    if args.motion_diagnostics:
        from muse.video_motion_diagnostics import inspect_video_motion
        try:
            result["motion_diagnostics"] = inspect_video_motion(
                args.video, max_frames=args.motion_max_frames,
            )
        except (OSError, ValueError) as exc:
            result["motion_diagnostics"] = {
                "status": "failed", "reason": f"{type(exc).__name__}: {exc}",
                "note": "Advisory diagnostics only; technical QA status is unchanged.",
            }
    if args.storyboard is not None:
        try:
            storyboard = json.loads(args.storyboard.read_text(encoding="utf-8"))
            result["storyboard_mapping"] = map_warnings_to_storyboard_scenes(
                result.get("warnings", []), storyboard,
                timeline_offset_seconds=args.storyboard_offset_seconds,
            )
        except (OSError, UnicodeError, ValueError) as exc:
            result["storyboard_mapping_error"] = f"{type(exc).__name__}: {exc}"
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "passed" else (2 if result["status"] == "blocked" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
