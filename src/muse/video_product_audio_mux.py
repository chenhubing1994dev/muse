"""Narration timeline verification, BGM sidechain ducking & two-pass loudnorm muxing."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any


def prepare_and_mux_narration_audio(
    *,
    staging: Path,
    source: Path,
    source_sha256: str,
    narration: Path | None,
    narration_fact: dict[str, Any] | None,
    narration_timeline: dict[str, Any] | None,
    subtitles: Path | None,
    background_music: Path | None,
    background_music_fact: dict[str, Any] | None,
    ffmpeg: str | None,
    ffprobe: str | None,
    probe_media_duration_fn: Any,
    validate_narration_timeline_fn: Any,
    hash_file_fn: Any,
    error_cls: type[Exception],
) -> tuple[Path, Path, dict[str, Any] | None, list[tuple[float, float]] | None, dict[str, Any] | None, float]:
    """Validate narration/BGM alignment, stage base video, and mux audio with two-pass loudnorm."""
    background_music_mix = None
    qa_speech_windows: list[tuple[float, float]] | None = None
    video_duration = 0.0
    volume_expression = ""
    if narration is not None:
        if not ffprobe:
            raise error_cls("FFprobe is required to verify narration/video duration alignment")
        video_duration = probe_media_duration_fn(source, ffprobe, stream_type="video")
        narration_duration = probe_media_duration_fn(narration, ffprobe, stream_type="audio")
        narration_timeline = validate_narration_timeline_fn(video_duration, narration_duration)
        if subtitles is not None:
            from muse.video_audio_mix import parse_srt_speech_windows
            try:
                srt_text = subtitles.read_text(encoding="utf-8-sig")
                qa_speech_windows = parse_srt_speech_windows(srt_text, video_duration)
            except (OSError, UnicodeError, ValueError) as exc:
                raise error_cls(
                    f"subtitle timing could not be validated for audio QA and BGM ducking: {type(exc).__name__}"
                ) from None
        if background_music is not None:
            from muse.video_audio_mix import build_bgm_envelope_expression
            speech_windows = qa_speech_windows or []
            timing_source = "subtitle_srt" if qa_speech_windows is not None else "sidechain_only"
            fade_out_seconds = min(1.5, video_duration)
            volume_expression = build_bgm_envelope_expression(
                speech_windows, video_duration, base_gain=0.22, duck_gain=0.10,
                attack_ms=80, release_ms=450, fade_out_seconds=fade_out_seconds,
            )
            background_music_mix = {
                "method": "subtitle_timed_volume_plus_sidechaincompress" if subtitles is not None
                          else "fade_out_volume_plus_sidechaincompress",
                "speech_timing_source": timing_source,
                "speech_window_count": len(speech_windows),
                "base_gain": 0.22, "duck_gain": 0.10,
                "speech_attack_ms": 80, "speech_release_ms": 450,
                "fade_out_seconds": fade_out_seconds,
                "trim_method": "ffmpeg_atrim_to_video_duration",
                "trimmed_duration_seconds": round(video_duration, 6),
                "fade_out_applied": True,
                "sidechain_ducking_applied": True,
                "volume_expression_sha256": hashlib.sha256(volume_expression.encode("ascii")).hexdigest(),
                "sidechain_threshold": 0.025, "sidechain_ratio": 8,
                "sidechain_attack_ms": 20, "sidechain_release_ms": 450,
                "loudness_normalization": {"method": "ffmpeg_loudnorm_two_pass", "target_lufs": -16,
                                            "true_peak_db": -1.5, "lra": 11},
            }
    base_rendered, rendered = staging / "base-video.mp4", staging / "video.mp4"
    shutil.copyfile(source, base_rendered)
    if hash_file_fn(source) != source_sha256 or hash_file_fn(base_rendered) != source_sha256:
        raise error_cls("generated MP4 changed while it was being packaged")
    if narration is not None:
        if not ffmpeg:
            raise error_cls("FFmpeg is required to mux the narration track")
        narrated = staging / "narrated-video.mp4"
        if background_music is not None:
            input_args = [
                "-i", str(base_rendered), "-i", str(narration),
                "-stream_loop", "-1", "-i", str(background_music),
            ]
            mix_filter = (
                "[1:a]aresample=48000,apad,volume=2.0,asplit=2[voice_sc][voice_mix];"
                f"[2:a]aresample=48000,atrim=duration={video_duration:.6f},asetpts=PTS-STARTPTS,volume='{volume_expression}':eval=frame[music];"
                "[music][voice_sc]sidechaincompress=threshold=0.025:ratio=8:attack=20:release=450[ducked];"
                "[voice_mix][ducked]amix=inputs=2:duration=first:dropout_transition=2[mixed]"
            )
            analysis_filter = mix_filter + ";[mixed]loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json[aout]"
            analysis_args = [
                ffmpeg, "-hide_banner", "-loglevel", "info", "-nostdin",
                *input_args, "-filter_complex", analysis_filter,
                "-map", "[aout]", "-t", f"{video_duration:.6f}", "-f", "null", "-",
            ]
            analysis = subprocess.run(
                analysis_args, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=900, check=False,
            )
            analysis_text = analysis.stderr or ""
            json_start, json_end = analysis_text.rfind("{"), analysis_text.rfind("}")
            if analysis.returncode != 0 or json_start < 0 or json_end <= json_start:
                raise error_cls(
                    "background music loudness analysis failed: " + analysis_text[-1000:]
                )
            try:
                loudness_stats = json.loads(analysis_text[json_start:json_end + 1])
                measured = {
                    key: float(loudness_stats[key])
                    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
                }
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                raise error_cls("background music loudness analysis returned incomplete measurements") from None
            if any(not math.isfinite(value) for value in measured.values()):
                raise error_cls("background music loudness analysis returned non-finite measurements")
            normalizer = (
                "loudnorm=I=-16:TP=-1.5:LRA=11:"
                f"measured_I={measured['input_i']:.2f}:"
                f"measured_TP={measured['input_tp']:.2f}:"
                f"measured_LRA={measured['input_lra']:.2f}:"
                f"measured_thresh={measured['input_thresh']:.2f}:"
                f"offset={measured['target_offset']:.2f}:linear=true:print_format=summary[aout]"
            )
            background_music_mix["loudness_normalization"].update({
                "analysis_input_lufs": measured["input_i"],
                "analysis_input_true_peak_dbfs": measured["input_tp"],
                "analysis_input_lra": measured["input_lra"],
                "analysis_target_offset_db": measured["target_offset"],
            })
            mux_args = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                *input_args, "-filter_complex", mix_filter + ";[mixed]" + normalizer,
                "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-shortest",
                "-movflags", "+faststart", str(narrated),
            ]
        else:
            mux_args = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                "-i", str(base_rendered), "-i", str(narration),
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad", "-shortest",
                "-movflags", "+faststart", str(narrated),
            ]
        mux = subprocess.run(
            mux_args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False,
        )
        if mux.returncode != 0 or not narrated.is_file() or narrated.stat().st_size == 0:
            raise error_cls("narration mux failed: " + str((mux.stderr or "")[-1000:]))
        base_rendered.unlink()
        narrated.replace(base_rendered)
        if hash_file_fn(narration) != narration_fact["sha256"]:
            raise error_cls("narration audio changed during packaging")
        if background_music is not None and hash_file_fn(background_music) != background_music_fact["sha256"]:
            raise error_cls("background music changed during packaging")
    return base_rendered, rendered, narration_timeline, qa_speech_windows, background_music_mix, video_duration
