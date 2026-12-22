"""Audio mastering and hybrid ducking stage extracted from muse.one_click_video."""
from __future__ import annotations

# Broadcast-grade 48 kHz stereo AAC mastering headroom for post-platform re-encoding.
MASTER_AUDIO_CODEC_ARGS: tuple[str, ...] = ("-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2")

import json
import math
import re
import time as _time
from pathlib import Path
from typing import Any, Callable, Sequence


_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def _parse_loudnorm_stats(stderr: str) -> dict[str, str] | None:
    """Extract validated EBU R128 first-pass stats JSON emitted by FFmpeg loudnorm."""
    if not stderr:
        return None
    matches = _LOUDNORM_JSON_RE.findall(stderr)
    if not matches:
        return None
    try:
        data = json.loads(matches[-1])
    except (json.JSONDecodeError, TypeError):
        return None
    required = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    stats: dict[str, str] = {}
    for key in required:
        raw = str(data.get(key) or "").strip()
        try:
            val = float(raw)
        except ValueError:
            return None
        if not math.isfinite(val):
            return None
        stats[key] = raw
    # Reject effectively silent clips (below -70 LUFS) where linear scaling can explode
    if float(stats["input_i"]) < -69.0:
        return None
    return stats


def _with_linear_loudnorm(filter_complex: str, stats: dict[str, str], *, out_lra: int = 15) -> str:
    """Upgrade a single-pass loudnorm filter_complex tail to linear 2-pass mastering."""
    target = (
        f"loudnorm=I=-16:TP=-1.5:LRA={out_lra}:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true:print_format=summary[out]"
    )
    replaced, count = re.subn(
        r"loudnorm=I=-16:TP=-1\.5:LRA=\d+\[out\]$",
        target,
        filter_complex,
    )
    return replaced if count == 1 else filter_complex


def _measure_loudnorm_filter(filter_complex: str, *, out_lra: int = 15) -> str:
    """Rewrite a loudnorm output stage for first-pass JSON measurement."""
    replaced, count = re.subn(
        r"loudnorm=I=-16:TP=-1\.5:LRA=\d+\[out\]$",
        f"loudnorm=I=-16:TP=-1.5:LRA={out_lra}:print_format=json[out]",
        filter_complex,
    )
    return replaced if count == 1 else filter_complex


def produce_mixed_audio_track(
    *,
    audio_threads: int,
    video_cache: Any,
    audio_cache_key: str,
    mixed_audio: Path,
    srt_file: Path,
    segments: Sequence[dict[str, Any]],
    bgm_duration: float,
    bgm_file: Path | None,
    narration_wav: Path,
    ffmpeg_executable: str,
    run_ffmpeg_fn: Callable[..., Any],
    build_ambient_bgm_lavfi_fn: Callable[[float], str],
    build_hybrid_ducking_audio_filter_fn: Callable[..., str],
    enable_two_pass_loudnorm: bool = True,
) -> dict[str, Any]:
    """Master narration + BGM with envelope/sidechain ducking, 2-pass linear loudnorm, 3-tier fallback, and cache."""
    t0 = _time.perf_counter()
    cached_audio = video_cache.get(
        "audio_mix",
        audio_cache_key,
        mixed_audio,
        primary_ext=".m4a",
    )
    if cached_audio is not None and mixed_audio.is_file() and mixed_audio.stat().st_size > 0:
        return {
            "audio_mix_mode": str(cached_audio.get("audio_mix_mode", "subtitle_envelope+amix_loudnorm")),
            "sidechain_active": bool(cached_audio.get("sidechain_active", True)),
            "two_pass_loudnorm": bool(cached_audio.get("two_pass_loudnorm", False)),
            "cache_hit": True,
            "seconds": round(_time.perf_counter() - t0, 3),
        }

    local_ducking_mode = "constant_bed"
    local_sidechain = False
    local_two_pass = False
    local_vol_expr = "0.055"
    try:
        from muse.video_audio_mix import build_bgm_envelope_expression, parse_srt_speech_windows
        speech_windows: list[tuple[float, float]] = []
        if srt_file.is_file():
            speech_windows = parse_srt_speech_windows(srt_file.read_text(encoding="utf-8"), bgm_duration)
        if not speech_windows:
            speech_windows = [
                (max(0.0, float(seg["start_seconds"])), min(bgm_duration, float(seg["end_seconds"])))
                for seg in segments
                if float(seg.get("end_seconds", 0.0)) > float(seg.get("start_seconds", 0.0))
            ]
        if speech_windows:
            local_vol_expr = build_bgm_envelope_expression(
                speech_windows,
                bgm_duration,
                base_gain=0.14 if bgm_file is not None else 0.075,
                duck_gain=0.055 if bgm_file is not None else 0.028,
                attack_ms=80,
                release_ms=420,
                fade_out_seconds=min(0.8, bgm_duration * 0.25),
            )
            local_ducking_mode = "subtitle_envelope+amix_loudnorm"
    except Exception:
        local_vol_expr = "0.045"
        local_ducking_mode = "constant_bed_fallback"

    bgm_tone_filter = "highpass=f=80,lowpass=f=6000," if bgm_file is not None else "highpass=f=80,lowpass=f=950,"
    bgm_input_args = (
        ["-stream_loop", "-1", "-i", str(bgm_file)]
        if bgm_file is not None
        else ["-f", "lavfi", "-i", build_ambient_bgm_lavfi_fn(bgm_duration)]
    )
    audio_filter = build_hybrid_ducking_audio_filter_fn(
        bgm_tone_filter=bgm_tone_filter,
        bgm_vol_expr=local_vol_expr,
        enable_sidechain=True,
        cinema_voice_polish=True,
        expressive_energy=True,
    )
    a_threads = str(max(1, int(audio_threads)))

    # Optional Pass 1 EBU R128 measurement eliminates opening-3s loudness pumping on short videos.
    # Falls back cleanly to single-pass loudnorm on any measurement error or silence.
    effective_audio_filter = audio_filter
    if enable_two_pass_loudnorm:
        measure_filter = _measure_loudnorm_filter(audio_filter, out_lra=15)
        if measure_filter != audio_filter:
            measure_proc = run_ffmpeg_fn([
                ffmpeg_executable, "-hide_banner", "-nostats", "-loglevel", "info", "-nostdin",
                "-threads", a_threads,
                "-i", str(narration_wav),
                *bgm_input_args,
                "-filter_complex", measure_filter,
                "-map", "[out]", "-f", "null", "-",
            ])
            if getattr(measure_proc, "returncode", 1) == 0:
                stats = _parse_loudnorm_stats(str(getattr(measure_proc, "stderr", "") or ""))
                if stats is not None:
                    upgraded = _with_linear_loudnorm(audio_filter, stats, out_lra=15)
                    if upgraded != audio_filter:
                        effective_audio_filter = upgraded
                        local_two_pass = True

    audio_proc = run_ffmpeg_fn([
        ffmpeg_executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-threads", a_threads,
        "-i", str(narration_wav),
        *bgm_input_args,
        "-filter_complex", effective_audio_filter,
        "-map", "[out]", *MASTER_AUDIO_CODEC_ARGS,
        str(mixed_audio),
    ])
    if audio_proc.returncode != 0 and local_two_pass:
        # Retry single-pass if linear 2-pass rejected edge-case filter params
        local_two_pass = False
        audio_proc = run_ffmpeg_fn([
            ffmpeg_executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-threads", a_threads,
            "-i", str(narration_wav),
            *bgm_input_args,
            "-filter_complex", audio_filter,
            "-map", "[out]", *MASTER_AUDIO_CODEC_ARGS,
            str(mixed_audio),
        ])
    if audio_proc.returncode == 0 and mixed_audio.is_file():
        local_sidechain = True
        if local_two_pass:
            local_ducking_mode = f"{local_ducking_mode}_2pass"
    else:
        # Tier-2 graceful fallback if custom FFmpeg build lacks sidechaincompress filter
        local_two_pass = False
        fallback_filter = build_hybrid_ducking_audio_filter_fn(
            bgm_tone_filter=bgm_tone_filter,
            bgm_vol_expr=local_vol_expr,
            enable_sidechain=False,
            cinema_voice_polish=True,
            expressive_energy=True,
        )
        audio_proc = run_ffmpeg_fn([
            ffmpeg_executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-threads", a_threads,
            "-i", str(narration_wav),
            *bgm_input_args,
            "-filter_complex", fallback_filter,
            "-map", "[out]", *MASTER_AUDIO_CODEC_ARGS,
            str(mixed_audio),
        ])
        if audio_proc.returncode != 0 or not mixed_audio.is_file():
            # Tier-3 deterministic baseline fallback: constant low BGM bed + loudnorm
            local_ducking_mode = "constant_bed_loudnorm_fallback"
            safe_audio_filter = build_hybrid_ducking_audio_filter_fn(
                bgm_tone_filter="lowpass=f=950,",
                bgm_vol_expr="0.045",
                enable_sidechain=False,
            )
            audio_proc = run_ffmpeg_fn([
                ffmpeg_executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-threads", a_threads,
                "-i", str(narration_wav),
                *bgm_input_args,
                "-filter_complex", safe_audio_filter,
                "-map", "[out]", *MASTER_AUDIO_CODEC_ARGS,
                str(mixed_audio),
            ])
    if audio_proc.returncode != 0 or not mixed_audio.is_file():
        raise RuntimeError(f"audio mix/loudnorm failed: {audio_proc.stderr[-800:]}")
    video_cache.put(
        "audio_mix",
        audio_cache_key,
        mixed_audio,
        primary_ext=".m4a",
        metadata={
            "audio_mix_mode": local_ducking_mode,
            "sidechain_active": local_sidechain,
            "two_pass_loudnorm": local_two_pass,
        },
    )
    return {
        "audio_mix_mode": local_ducking_mode,
        "sidechain_active": local_sidechain,
        "two_pass_loudnorm": local_two_pass,
        "cache_hit": False,
        "seconds": round(_time.perf_counter() - t0, 3),
    }
