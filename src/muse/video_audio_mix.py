"""Safe, subtitle-timed background-music ducking helpers.

Subtitle windows provide a coarse speech-presence envelope; the existing
FFmpeg sidechain compressor remains responsible for fast, signal-driven dips.
This module deliberately emits numeric FFmpeg expressions only.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Iterable

_MAX_SRT_BYTES = 4 * 1024 * 1024
_MAX_CUES = 2000
_TIMECODE = re.compile(
    r"^\s*(\d+):([0-5]\d):([0-5]\d)[,.](\d{3})\s*-->\s*"
    r"(\d+):([0-5]\d):([0-5]\d)[,.](\d{3})(?:\s+.*)?$"
)


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, ValueError):
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def _duration(value: object) -> float:
    result = _finite_number(value, "duration_seconds")
    if not 0 < result <= 86400:
        raise ValueError("duration_seconds must be between 0 and 86400 seconds")
    return result


def _timecode_seconds(parts: tuple[str, ...]) -> tuple[float, float]:
    values = [int(item) for item in parts]
    start = values[0] * 3600 + values[1] * 60 + values[2] + values[3] / 1000
    end = values[4] * 3600 + values[5] * 60 + values[6] + values[7] / 1000
    return start, end


def normalize_speech_windows(
    windows: Iterable[tuple[float, float] | list[float]],
    duration_seconds: float,
    *,
    max_cues: int = _MAX_CUES,
    merge_gap_seconds: float = 0.06,
) -> list[tuple[float, float]]:
    """Validate, sort and merge speech windows without inventing timestamps."""
    duration = _duration(duration_seconds)
    if isinstance(max_cues, bool) or not isinstance(max_cues, int) or not 1 <= max_cues <= _MAX_CUES:
        raise ValueError(f"max_cues must be between 1 and {_MAX_CUES}")
    merge_gap = _finite_number(merge_gap_seconds, "merge_gap_seconds")
    if not 0 <= merge_gap <= 5:
        raise ValueError("merge_gap_seconds must be between 0 and 5 seconds")

    normalized: list[tuple[float, float]] = []
    for index, window in enumerate(windows):
        if index >= max_cues:
            raise ValueError(f"speech windows exceed the {max_cues}-cue limit")
        if not isinstance(window, (list, tuple)) or len(window) != 2:
            raise ValueError(f"speech window {index} must be [start, end]")
        start = _finite_number(window[0], f"speech window {index} start")
        end = _finite_number(window[1], f"speech window {index} end")
        if start < 0 or end <= start or end > duration:
            raise ValueError(f"speech window {index} is outside the media duration")
        normalized.append((start, end))

    normalized.sort()
    merged: list[tuple[float, float]] = []
    for start, end in normalized:
        if merged and start <= merged[-1][1] + merge_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def parse_srt_speech_windows(
    srt_text: str,
    duration_seconds: float,
    *,
    max_cues: int = _MAX_CUES,
) -> list[tuple[float, float]]:
    """Extract only SRT timing lines; cue text is never interpreted as a filter."""
    _duration(duration_seconds)
    if isinstance(max_cues, bool) or not isinstance(max_cues, int) or not 1 <= max_cues <= _MAX_CUES:
        raise ValueError(f"max_cues must be between 1 and {_MAX_CUES}")
    if not isinstance(srt_text, str) or not srt_text.strip():
        raise ValueError("SRT text must be non-empty")
    try:
        srt_size = len(srt_text.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ValueError("SRT text must be valid UTF-8 text") from exc
    if srt_size > _MAX_SRT_BYTES:
        raise ValueError("SRT text exceeds 4 MiB")

    windows: list[tuple[float, float]] = []
    for line in srt_text.splitlines():
        if "-->" not in line:
            continue
        match = _TIMECODE.fullmatch(line)
        if match is None:
            raise ValueError("SRT contains a malformed timing line")
        windows.append(_timecode_seconds(match.groups()))
        if len(windows) > max_cues:
            raise ValueError(f"SRT exceeds the {max_cues}-cue limit")
    if not windows:
        return []
    return normalize_speech_windows(windows, duration_seconds, max_cues=max_cues)


def _fmt(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


def build_bgm_envelope_expression(
    speech_windows: Iterable[tuple[float, float] | list[float]],
    duration_seconds: float,
    *,
    base_gain: float = 0.22,
    duck_gain: float = 0.10,
    attack_ms: float = 80,
    release_ms: float = 450,
    fade_out_seconds: float = 1.5,
    max_cues: int = _MAX_CUES,
) -> str:
    """Build a smooth FFmpeg volume expression for a low BGM bed.

    The speech windows should come from reviewed/ASR-aligned subtitles. They
    are a coarse baseline only; retain sidechaincompress for actual voice peaks.
    """
    duration = _duration(duration_seconds)
    base = _finite_number(base_gain, "base_gain")
    duck = _finite_number(duck_gain, "duck_gain")
    attack = _finite_number(attack_ms, "attack_ms") / 1000
    release = _finite_number(release_ms, "release_ms") / 1000
    if not 0 <= duck <= base <= 1:
        raise ValueError("gains must satisfy 0 <= duck_gain <= base_gain <= 1")
    fade_out = _finite_number(fade_out_seconds, "fade_out_seconds")
    if not 0 <= attack <= 2 or not 0 <= release <= 3:
        raise ValueError("attack_ms must be 0-2000 and release_ms 0-3000")
    if not 0 <= fade_out <= min(10.0, duration):
        raise ValueError("fade_out_seconds must be between 0 and min(10, duration)")

    merged = normalize_speech_windows(
        speech_windows,
        duration,
        max_cues=max_cues,
        merge_gap_seconds=min(5.0, attack + release),
    )
    base_text, duck_text = _fmt(base), _fmt(duck)
    expression = base_text

    for start, end in reversed(merged):
        ramp_start = max(0.0, start - attack)
        ramp_duration = start - ramp_start
        if ramp_duration > 0:
            ramp_down = f"{base_text}+({duck_text}-{base_text})*(t-{_fmt(ramp_start)})/{_fmt(ramp_duration)}"
        else:
            ramp_down = duck_text

        if release > 0:
            ramp_up = f"{duck_text}+({base_text}-{duck_text})*(t-{_fmt(end)})/{_fmt(release)}"
            tail = f"if(lt(t,{_fmt(end + release)}),{ramp_up},{base_text})"
        else:
            tail = base_text

        local = f"if(lt(t,{_fmt(start)}),{ramp_down},if(lt(t,{_fmt(end)}),{duck_text},{tail}))"
        expression = (
            f"if(between(t,{_fmt(ramp_start)},{_fmt(end + release)}),"
            f"{local},{expression})"
        )
    if fade_out > 0:
        fade_start = max(0.0, duration - fade_out)
        fade = f"if(isnan(t),1,if(lt(t,{_fmt(fade_start)}),1,max(0,({_fmt(duration)}-t)/{_fmt(fade_out)})))"
        expression = f"({expression})*{fade}"
    return expression


def _sha256_path(path: "Path") -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evaluate_audio_quality_gate(
    media_path: "str | Path",
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    voice_wav_path: "str | Path | None" = None,
    bgm_wav_path: "str | Path | None" = None,
    lufs_range: tuple[float, float] = (-24.0, -14.0),
    max_true_peak_dbfs: float = -1.0,
    max_lra_lu: float = 15.0,
    max_noise_floor_dbfs: float = -28.0,
    max_silence_ratio: float = 0.65,
    max_channel_imbalance_db: float = 6.0,
    min_voice_bgm_delta_db: float = 8.0,
) -> dict[str, object]:
    """Measure real audio quality metrics via FFmpeg/FFprobe and enforce a multi-metric quality gate.

    Never treats synthesis success or a single volume scalar as passing quality.
    """
    import json
    import subprocess
    from pathlib import Path
    from muse.process_utils import no_console_window_kwargs

    src = Path(media_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"audio media not found: {src}")

    probe_proc = subprocess.run(
        [ffprobe_path, "-v", "error", "-select_streams", "a:0", "-show_streams", "-show_format", "-of", "json", str(src)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    if probe_proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {src.name}: {probe_proc.stderr[-400:]}")
    pdata = json.loads(probe_proc.stdout or "{}")
    astreams = pdata.get("streams") or []
    if not astreams:
        return {
            "passed": False,
            "file_name": src.name,
            "sha256": _sha256_path(src),
            "metrics": {},
            "checks": {"audio_stream_present": False},
            "issues": ["no_audio_stream_found"],
        }
    a0 = astreams[0]
    duration = float((pdata.get("format") or {}).get("duration") or a0.get("duration") or 0.0)
    channels = int(a0.get("channels") or 0)
    sample_rate = int(a0.get("sample_rate") or 0)
    codec_name = str(a0.get("codec_name") or "unknown")

    # 1. EBU R128 integrated LUFS, True Peak, Loudness Range (LRA)
    ebur_proc = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(src), "-filter:a", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    ebur_err = ebur_proc.stderr or ""
    summary_pos = ebur_err.rfind("Summary:")
    summary_tail = ebur_err[summary_pos:] if summary_pos >= 0 else ebur_err
    m_i = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", summary_tail)
    m_lra = re.search(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", summary_tail)
    m_tp = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", summary_tail)
    integrated_lufs = float(m_i.group(1)) if m_i else None
    lra_lu = float(m_lra.group(1)) if m_lra else None
    true_peak_dbfs = float(m_tp.group(1)) if m_tp else None

    # 2. astats: RMS level, Noise Floor / RMS trough, L/R channel balance, clipping
    astats_proc = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(src), "-filter:a", "astats=metadata=0:reset=0", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    aerr = astats_proc.stderr or ""
    rms_matches = [float(x) for x in re.findall(r"RMS level dB:\s*(-?\d+(?:\.\d+)?)", aerr)]
    trough_matches = [
        float(x) for x in re.findall(r"RMS trough dB:\s*(-?\d+(?:\.\d+)?)", aerr)
        if float(x) > -110.0
    ]
    peak_matches = [float(x) for x in re.findall(r"Peak level dB:\s*(-?\d+(?:\.\d+)?)", aerr)]
    noise_floor_dbfs = trough_matches[-1] if trough_matches else None
    overall_rms_dbfs = rms_matches[-1] if rms_matches else None
    left_peak_dbfs = peak_matches[0] if len(peak_matches) >= 2 else (peak_matches[0] if peak_matches else None)
    right_peak_dbfs = peak_matches[1] if len(peak_matches) >= 2 else left_peak_dbfs
    channel_imbalance_db = abs(rms_matches[0] - rms_matches[1]) if len(rms_matches) >= 3 else 0.0
    clipping_detected = bool(
        (true_peak_dbfs is not None and true_peak_dbfs > -0.1)
        or any(p > -0.1 for p in peak_matches)
    )
    encoding_type = (
        "lossless"
        if codec_name.lower().startswith(("pcm_", "flac", "alac", "wavpack"))
        else "lossy"
    )

    # 3. silencedetect
    sil_proc = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(src), "-filter:a", "silencedetect=noise=-45dB:d=0.6", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    sil_durs = [float(x) for x in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)", sil_proc.stderr or "")]
    silence_total = sum(sil_durs)
    silence_ratio = round(min(1.0, silence_total / duration), 4) if duration > 0 else 0.0

    # 4. Optional voice-to-mix & voice-to-BGM loudness delta (if reference WAVs provided)
    voice_lufs = None
    voice_to_mix_delta_db = None
    bgm_lufs = None
    voice_to_bgm_delta_db = None
    if voice_wav_path is not None:
        vpath = Path(voice_wav_path).resolve()
        if vpath.is_file():
            vp = subprocess.run(
                [ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(vpath), "-filter:a", "ebur128=peak=true", "-f", "null", "-"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                **no_console_window_kwargs(),
            )
            vt = (vp.stderr or "")
            vpos = vt.rfind("Summary:")
            vm = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", vt[vpos:] if vpos >= 0 else vt)
            if vm:
                voice_lufs = float(vm.group(1))
                if integrated_lufs is not None:
                    voice_to_mix_delta_db = round(integrated_lufs - voice_lufs, 2)
    if bgm_wav_path is not None:
        bpath = Path(bgm_wav_path).resolve()
        if bpath.is_file():
            bp = subprocess.run(
                [ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(bpath), "-filter:a", "ebur128=peak=true", "-f", "null", "-"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                **no_console_window_kwargs(),
            )
            bt = (bp.stderr or "")
            bpos = bt.rfind("Summary:")
            bm = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", bt[bpos:] if bpos >= 0 else bt)
            if bm:
                bgm_lufs = float(bm.group(1))
                if voice_lufs is not None:
                    voice_to_bgm_delta_db = round(voice_lufs - bgm_lufs, 2)

    is_voice_too_quiet = bool(voice_lufs is not None and voice_lufs < -28.0)
    is_bgm_too_loud = bool(
        bgm_lufs is not None and (bgm_lufs > -20.0 or (voice_to_bgm_delta_db is not None and voice_to_bgm_delta_db < 6.0))
    )
    is_voice_bgm_conflict = bool(
        voice_to_bgm_delta_db is not None and voice_to_bgm_delta_db < min_voice_bgm_delta_db
    )

    # Edge-case classification: pure silence, very low volume, very short clip, mono vs stereo, noise-dominated
    is_pure_silence = bool(
        (integrated_lufs is None or integrated_lufs <= -65.0)
        and (overall_rms_dbfs is None or overall_rms_dbfs <= -65.0)
        and (true_peak_dbfs is None or true_peak_dbfs <= -60.0)
    )
    is_very_low_volume = bool(
        not is_pure_silence
        and integrated_lufs is not None
        and integrated_lufs < -35.0
    )
    is_very_short = duration < 0.5
    is_mono = channels == 1
    snr_estimate_db = (
        round(overall_rms_dbfs - noise_floor_dbfs, 2)
        if (overall_rms_dbfs is not None and noise_floor_dbfs is not None)
        else None
    )
    is_noise_dominated = bool(
        not is_pure_silence
        and noise_floor_dbfs is not None
        and noise_floor_dbfs > max_noise_floor_dbfs
        and (snr_estimate_db is not None and snr_estimate_db < 6.0)
    )

    checks = {
        "audio_stream_present": True,
        "decode_ok": (ebur_proc.returncode == 0 and astats_proc.returncode == 0),
        "not_pure_silence": not is_pure_silence,
        "integrated_lufs_in_range": (
            integrated_lufs is not None and lufs_range[0] <= integrated_lufs <= lufs_range[1]
        ),
        "true_peak_safe": (true_peak_dbfs is not None and true_peak_dbfs <= max_true_peak_dbfs),
        "lra_controlled": (lra_lu is None or duration < 5.0 or lra_lu <= max_lra_lu),
        "noise_floor_acceptable": (noise_floor_dbfs is None or noise_floor_dbfs <= max_noise_floor_dbfs),
        "not_noise_dominated": not is_noise_dominated,
        "no_clipping": not clipping_detected,
        "silence_ratio_ok": silence_ratio <= max_silence_ratio,
        "stereo_balance_ok": (True if is_mono else channel_imbalance_db <= max_channel_imbalance_db),
    }
    if bgm_wav_path is not None:
        checks["voice_bgm_separation_ok"] = not is_voice_bgm_conflict
        checks["voice_level_adequate"] = not is_voice_too_quiet
        checks["bgm_level_controlled"] = not is_bgm_too_loud
    issues = [name for name, ok in checks.items() if not ok]
    passed_checks = [name for name, ok in checks.items() if ok]
    warnings: list[str] = []
    if duration < 5.0:
        warnings.append("short_clip_lra_advisory_only")
    if is_very_short:
        warnings.append("very_short_audio_under_0_5s")
    if is_very_low_volume:
        warnings.append("very_low_volume_detected")
    if is_mono:
        warnings.append("mono_stream_stereo_balance_not_applicable")
    return {
        "passed": len(issues) == 0,
        "file_name": src.name,
        "sha256": _sha256_path(src),
        "encoding_type": encoding_type,
        "listening_review_status": "LISTENING_REVIEW_PENDING",
        "human_review_separation": {
            "technical_metrics_measured": True,
            "automated_checks_completed": True,
            "human_listening_review": "LISTENING_REVIEW_PENDING",
            "human_visual_review": "VISUAL_REVIEW_PENDING",
            "unverified_items": ["human_listening_naturalness", "cantonese_accent_and_prosody_audit"],
        },
        "edge_cases": {
            "pure_silence": is_pure_silence,
            "very_low_volume": is_very_low_volume,
            "very_short_audio": is_very_short,
            "mono_audio": is_mono,
            "noise_dominated": is_noise_dominated,
            "clipping_detected": clipping_detected,
            "voice_too_quiet": is_voice_too_quiet,
            "bgm_too_loud": is_bgm_too_loud,
            "voice_bgm_conflict": is_voice_bgm_conflict,
            "snr_estimate_db": snr_estimate_db,
        },
        "metrics": {
            "codec": codec_name,
            "encoding_type": encoding_type,
            "sample_rate": sample_rate,
            "channels": channels,
            "duration_seconds": round(duration, 3),
            "integrated_lufs": integrated_lufs,
            "true_peak_dbfs": true_peak_dbfs,
            "left_peak_dbfs": left_peak_dbfs,
            "right_peak_dbfs": right_peak_dbfs,
            "loudness_range_lu": lra_lu,
            "overall_rms_dbfs": overall_rms_dbfs,
            "noise_floor_dbfs": noise_floor_dbfs,
            "snr_estimate_db": snr_estimate_db,
            "channel_imbalance_db": 0.0 if is_mono else round(channel_imbalance_db, 3),
            "clipping_detected": clipping_detected,
            "silence_total_seconds": round(silence_total, 3),
            "silence_ratio": silence_ratio,
            "voice_reference_lufs": voice_lufs,
            "voice_to_mix_delta_db": voice_to_mix_delta_db,
            "bgm_reference_lufs": bgm_lufs,
            "voice_to_bgm_delta_db": voice_to_bgm_delta_db,
        },
        "checks": checks,
        "passed_checks": passed_checks,
        "failed_checks": issues,
        "warnings": warnings,
        "issues": issues,
    }


def run_audio_ab_comparison(
    narration_wav: "str | Path",
    output_dir: "str | Path",
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    srt_text: str = "",
) -> dict[str, object]:
    """Non-destructive A/B audio mix test preserving original narration WAV untouched.

    Variant A: constant BGM bed without denoise/loudnorm (baseline problem reproduction).
    Variant B: highpass + gentle afftdn + subtitle-timed BGM ducking + EBU R128 loudnorm.
    """
    import subprocess
    from pathlib import Path
    from muse.process_utils import no_console_window_kwargs

    src = Path(narration_wav).resolve()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    orig_sha_before = _sha256_path(src)

    # Probe duration of narration
    dur_proc = subprocess.run(
        [ffprobe_path, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(src)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        **no_console_window_kwargs(),
    )
    dur = max(1.0, float((dur_proc.stdout or "2.5").strip()))

    var_a = out / "mix_variant_a_baseline.m4a"
    var_b = out / "mix_variant_b_ducked_loudnorm.m4a"

    bgm_src = f"aevalsrc=0.35*sin(2*PI*220*t)+0.25*sin(2*PI*277.18*t)+0.2*sin(2*PI*329.63*t):s=48000:d={dur:.2f}"
    # Variant A: flat BGM bed, no denoise, no loudnorm
    filter_a = "[0:a]aresample=48000,volume=0.65[vox];[1:a]aresample=48000,volume=0.30[bgm];[vox][bgm]amix=inputs=2:duration=first:normalize=0[out]"
    pa = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), "-f", "lavfi", "-i", bgm_src,
         "-filter_complex", filter_a, "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(var_a)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    if pa.returncode != 0 or not var_a.is_file():
        raise RuntimeError(f"Variant A mix failed: {pa.stderr[-400:]}")

    # Variant B: subtitle-timed ducking + highpass + gentle afftdn + EBU R128 loudnorm
    windows = parse_srt_speech_windows(srt_text, dur) if srt_text.strip() else [(0.1, max(0.2, dur - 0.1))]
    bgm_expr = build_bgm_envelope_expression(
        windows, dur, base_gain=0.14, duck_gain=0.028, attack_ms=80, release_ms=420, fade_out_seconds=min(0.6, dur * 0.2),
    )
    filter_b = (
        "[0:a]aresample=48000,highpass=f=75,afftdn=nf=-25,loudnorm=I=-16:TP=-2.0:LRA=11[vox];"
        f"[1:a]aresample=48000,volume='{bgm_expr}':eval=frame,afade=t=in:st=0:d=0.4[bgm];"
        "[vox][bgm]amix=inputs=2:duration=first:dropout_transition=1:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[out]"
    )
    pb = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), "-f", "lavfi", "-i", bgm_src,
         "-filter_complex", filter_b, "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(var_b)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    if pb.returncode != 0 or not var_b.is_file():
        raise RuntimeError(f"Variant B mix failed: {pb.stderr[-400:]}")

    qa_a = evaluate_audio_quality_gate(var_a, ffmpeg_path=ffmpeg_path, ffprobe_path=ffprobe_path, voice_wav_path=src)
    qa_b = evaluate_audio_quality_gate(var_b, ffmpeg_path=ffmpeg_path, ffprobe_path=ffprobe_path, voice_wav_path=src)
    orig_sha_after = _sha256_path(src)
    if orig_sha_after != orig_sha_before:
        raise RuntimeError("original narration WAV was unexpectedly modified")

    return {
        "schema": "muse.audio_ab_comparison.v1",
        "original_wav_preserved": True,
        "original_wav_sha256": orig_sha_before,
        "variant_a_baseline": qa_a,
        "variant_b_ducked_loudnorm": qa_b,
        "recommended_variant": "variant_b_ducked_loudnorm" if qa_b["passed"] else "review_required",
    }


def _read_pcm16_mono_wav(path: Path) -> tuple[int, Any]:
    import wave
    import numpy as np

    with wave.open(str(path), "rb") as wf:
        sr = int(wf.getframerate())
        ch = int(wf.getnchannels())
        sw = int(wf.getsampwidth())
        if sw != 2:
            raise ValueError(f"only 16-bit PCM WAV is supported, got {sw * 8}-bit")
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    return sr, pcm


def master_voice_bgm_wav_fascon(
    voice_wav: str | Path,
    bgm_wav: str | Path | None,
    out_wav: str | Path,
    *,
    target_rms_dbfs: float = -16.0,
    base_gain: float = 0.22,
    duck_gain: float = 0.06,
    threshold: float = 0.05,
    attack_ms: float = 15.0,
    release_ms: float = 240.0,
    ceiling: float = 0.90,
) -> dict[str, Any]:
    """Master PCM16 WAV narration + optional looping BGM natively via Fascon v1.0.0 kernels.

    Executes speech-driven sidechain ducking (`sidechain_duck_mix_fascon`), single-pass
    loudness/peak diagnostics (`audio_loudness_stats_fascon`), and soft-knee PCM16 shaping
    (`shape_and_encode_pcm16_fascon`) with zero FFmpeg filtergraph subprocess overhead.
    """
    import wave
    import numpy as np
    from muse.fascon_core import (
        audio_loudness_stats_fascon,
        shape_and_encode_pcm16_fascon,
        sidechain_duck_mix_fascon,
    )

    v_path = Path(voice_wav)
    o_path = Path(out_wav)
    sr, voice = _read_pcm16_mono_wav(v_path)
    n = int(voice.size)
    if n == 0:
        raise ValueError("voice_wav contains 0 audio samples")

    if bgm_wav is not None and Path(bgm_wav).is_file():
        b_sr, bgm = _read_pcm16_mono_wav(Path(bgm_wav))
        if b_sr != sr and bgm.size > 1:
            x_old = np.linspace(0.0, 1.0, bgm.size, dtype=np.float64)
            x_new = np.linspace(0.0, 1.0, max(1, int(round(bgm.size * (sr / float(b_sr))))), dtype=np.float64)
            bgm = np.interp(x_new, x_old, bgm)
        if bgm.size < n:
            reps = (n + bgm.size - 1) // max(1, bgm.size)
            bgm = np.tile(bgm, reps)[:n]
        else:
            bgm = bgm[:n]
    else:
        # Subtle warm harmonic ambient floor when no custom BGM file is supplied
        t = np.arange(n, dtype=np.float64) / float(sr)
        bgm = 0.12 * np.sin(2.0 * math.pi * 110.0 * t) + 0.06 * np.sin(2.0 * math.pi * 165.0 * t)

    pre_stats = audio_loudness_stats_fascon(voice, target_rms_dbfs=target_rms_dbfs, ceiling=ceiling)
    voice_gain = float(pre_stats["recommended_gain"]) if pre_stats is not None else 1.0

    mixed = sidechain_duck_mix_fascon(
        voice,
        bgm,
        sample_rate=sr,
        voice_gain=voice_gain,
        base_gain=base_gain,
        duck_gain=duck_gain,
        threshold=threshold,
        attack_ms=attack_ms,
        release_ms=release_ms,
        ceiling=ceiling,
    )
    if mixed is None:
        raise RuntimeError("Fascon native sidechain_duck_mix kernel is unavailable")

    post_stats = audio_loudness_stats_fascon(mixed, target_rms_dbfs=target_rms_dbfs, ceiling=ceiling)
    pcm16_bytes = shape_and_encode_pcm16_fascon(
        mixed,
        sr,
        silence_threshold=0.0,
        lead_pad_ms=0,
        tail_pad_ms=0,
        target_rms_dbfs=target_rms_dbfs,
        gain_db=0.0,
        soft_knee=0.78,
        ceiling=ceiling,
        fade_in_ms=10,
        fade_out_ms=40,
    )
    if not pcm16_bytes:
        raise RuntimeError("Fascon native PCM16 encoder returned empty buffer")

    o_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(o_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16_bytes)

    return {
        "engine": "fascon-native-audio-master-v1",
        "output_wav": str(o_path),
        "sample_rate": sr,
        "samples": len(pcm16_bytes) // 2,
        "duration_seconds": round((len(pcm16_bytes) // 2) / float(sr), 3),
        "voice_pre_stats": pre_stats,
        "mix_post_stats": post_stats,
    }
