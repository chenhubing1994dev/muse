"""Compose Wan 2.1 multi-shot clips with offline Cantonese TTS, ASR word-timed subtitles, and FFmpeg muxing."""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.cantonese_asr import CantoneseASRError, transcribe_cantonese
from muse.cantonese_tts import (
    _child_environment,
    _python314_command,
    preflight_cantonese_tts_runtime,
    synthesize_cantonese_segments_with_runtime,
)
from muse.hashing import sha256_file as _sha256_file
from muse.media import discover_media_tools
from muse.one_click_video_helpers import select_one_click_video_encoder
from muse.video_audio_mix import (
    build_bgm_envelope_expression,
    parse_srt_speech_windows,
)
from muse.video_compose_quality import (
    build_ambient_bgm_lavfi,
    build_hybrid_ducking_audio_filter,
    build_wan_enhance_vf,
    build_xfade_filter_complex,
)
from muse.video_hyperfusion_engine import build_cinematic_ass_subtitles
from muse.video_qa import inspect_video_file

_SRT_TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def _resolve_media_binaries() -> tuple[str, str]:
    tools = discover_media_tools()
    ffmpeg = (
        getattr(tools, "ffmpeg", None)
        or (tools.get("ffmpeg") if isinstance(tools, dict) else None)
        or shutil.which("ffmpeg")
        or "ffmpeg"
    )
    ffprobe = (
        getattr(tools, "ffprobe", None)
        or (tools.get("ffprobe") if isinstance(tools, dict) else None)
        or shutil.which("ffprobe")
        or "ffprobe"
    )
    return str(ffmpeg), str(ffprobe)


def escape_ffmpeg_subtitle_path(srt_path: Path, *, cwd: Path | None = None) -> str:
    """Escape a subtitle path for FFmpeg's libass subtitles filter (Windows-safe)."""
    resolved = Path(srt_path).resolve()
    base = Path(cwd).resolve() if cwd is not None else Path.cwd().resolve()
    try:
        rel = resolved.relative_to(base)
        raw = rel.as_posix()
    except ValueError:
        raw = resolved.as_posix()
    return raw.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def parse_srt_cues(srt_text: str) -> list[dict[str, Any]]:
    """Parse an SRT string into timed segment dicts compatible with `build_cinematic_ass_subtitles`."""
    cues: list[dict[str, Any]] = []
    blocks = re.split(r"\r?\n\s*\r?\n", srt_text.strip())
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        ts_idx = -1
        match = None
        for i, line in enumerate(lines):
            m = _SRT_TIMESTAMP_RE.search(line)
            if m:
                ts_idx = i
                match = m
                break
        if match is None or ts_idx < 0:
            continue
        sh, sm, ss, sms, eh, em, es, ems = (int(g) for g in match.groups())
        start_s = sh * 3600 + sm * 60 + ss + sms / 1000.0
        end_s = eh * 3600 + em * 60 + es + ems / 1000.0
        text = " ".join(lines[ts_idx + 1 :]).strip()
        if not text:
            continue
        if end_s <= start_s:
            end_s = start_s + 0.2
        cues.append(
            {
                "start_seconds": round(start_s, 3),
                "end_seconds": round(end_s, 3),
                "text": text,
            }
        )
    return cues


def plan_shot_sequence_for_duration(
    shot_durations: list[float],
    target_duration_seconds: float,
    *,
    avoid_adjacent_repeat: bool = False,
    transition_seconds: float = 0.0,
) -> list[int]:
    """Return ordered shot indices repeating cleanly until total video duration covers target audio.

    When ``transition_seconds > 0``, accounts for xfade overlap loss at each shot boundary so
    the stitched visual timeline still covers ``target_duration_seconds``.
    When ``avoid_adjacent_repeat=True`` and at least two shots exist, guarantees no two
    consecutive clips use the same shot index.
    """
    if not shot_durations or any(float(d) <= 0.0 for d in shot_durations):
        raise ValueError("shot_durations must be a non-empty list of positive durations")
    target = float(target_duration_seconds)
    if target <= 0.0:
        raise ValueError("target_duration_seconds must be positive")
    t_req = max(0.0, min(1.0, float(transition_seconds)))
    n = len(shot_durations)

    sequence: list[int] = []
    accumulated = 0.0
    idx = 0
    while accumulated + 1e-6 < target:
        shot_idx = idx % n
        if avoid_adjacent_repeat and n >= 2 and sequence and shot_idx == sequence[-1]:
            shot_idx = (shot_idx + 1) % n
            idx += 1
        dur = float(shot_durations[shot_idx])
        if sequence and t_req > 0.0:
            overlap = min(t_req, min(accumulated, dur) * 0.45)
            accumulated += max(0.1, dur - overlap)
        else:
            accumulated += dur
        sequence.append(shot_idx)
        idx += 1
        if len(sequence) > 128:
            raise ValueError("shot sequence exceeded 128-clip safety limit")
    return sequence


def _probe_duration_seconds(ffprobe: str, media_path: Path) -> float:
    out = subprocess.run(
        [
            ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(media_path),
        ],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    val = float(out.stdout.strip())
    if not math.isfinite(val) or val <= 0.0:
        raise RuntimeError(f"Invalid media duration for {media_path}: {out.stdout!r}")
    return val


def _build_video_filter_complex(
    *,
    clip_durations: Sequence[float],
    width: int,
    height: int,
    fps: int,
    color_grade: str | None,
    transition_seconds: float,
    subtitle_filter_expr: str,
) -> tuple[str, str]:
    """Build video filter_complex with optional Wan filmic color grading, xfade transitions, and subtitle burn-in."""
    n = len(clip_durations)
    w = max(64, int(width))
    h = max(64, int(height))
    rate = max(1, int(fps))

    use_grade = bool(color_grade and str(color_grade).strip().lower() not in {"none", "off", "false"})
    per_clip_vf = (
        build_wan_enhance_vf(w, h, rate, color_grade=str(color_grade).strip())
        if use_grade
        else f"scale={w}:{h}:flags=lanczos,fps={rate},format=yuv420p"
    )

    t_req = max(0.0, min(1.0, float(transition_seconds)))
    if n > 1 and t_req > 0.0:
        boundary_transitions = [t_req] * (n - 1)
        xf_fc, out_pad, _ = build_xfade_filter_complex(
            clip_durations,
            boundary_transitions,
            fps=rate,
            transition_style="auto",
            fade_in_seconds=0.20,
            fade_out_seconds=0.25,
            ass_filter_expr=subtitle_filter_expr,
        )
        # Upgrade each input's normalization stage to include scaling, aspect/crop, and optional color grade.
        parts = xf_fc.split(";")
        for i in range(n):
            parts[i] = f"[{i}:v]{per_clip_vf},setsar=1,settb=AVTB[v{i}]"
        return ";".join(parts), out_pad

    filter_parts: list[str] = []
    for i in range(n):
        filter_parts.append(f"[{i}:v]{per_clip_vf},setsar=1[v{i}]")
    if n == 1:
        filter_parts.append(f"[v0]{subtitle_filter_expr},format=yuv420p[vsub]")
    else:
        concat_inputs = "".join(f"[v{i}]" for i in range(n))
        filter_parts.append(f"{concat_inputs}concat=n={n}:v=1:a=0[vcat]")
        filter_parts.append(f"[vcat]{subtitle_filter_expr},format=yuv420p[vsub]")
    return ";".join(filter_parts), "[vsub]"


def _master_audio_with_bgm(
    *,
    ffmpeg: str,
    voice_wav: Path,
    out_wav: Path,
    audio_duration: float,
    speech_windows: list[tuple[float, float]],
    bgm_path: str | Path | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Master 48 kHz narration with ambient/custom BGM, subtitle-timed envelope + sidechain ducking, and -16 LUFS loudnorm."""
    bgm_vol_expr = build_bgm_envelope_expression(
        speech_windows,
        audio_duration,
        base_gain=0.20,
        duck_gain=0.075,
        attack_ms=80,
        release_ms=420,
        fade_out_seconds=min(1.2, max(0.3, audio_duration * 0.12)),
    )
    resolved_bgm = Path(bgm_path) if bgm_path else None
    using_custom_bgm = bool(resolved_bgm and resolved_bgm.is_file())
    if using_custom_bgm:
        bgm_input_args = ["-stream_loop", "-1", "-i", str(resolved_bgm)]
        bgm_source = str(resolved_bgm)
        bgm_tone = "lowpass=f=9000,highpass=f=60,"
    else:
        bgm_input_args = ["-f", "lavfi", "-i", build_ambient_bgm_lavfi(audio_duration + 0.5)]
        bgm_source = "warm_ambient_pad_aadd9"
        bgm_tone = "lowpass=f=5500,highpass=f=80,"

    attempts: list[tuple[str, bool]] = [
        ("hybrid_sidechain_loudnorm", True),
        ("envelope_only_loudnorm", False),
    ]
    last_err = ""
    for mode_name, enable_sc in attempts:
        audio_fc = build_hybrid_ducking_audio_filter(
            bgm_tone_filter=bgm_tone,
            bgm_vol_expr=bgm_vol_expr,
            enable_sidechain=enable_sc,
        )
        cmd = [
            ffmpeg, "-y",
            "-i", str(voice_wav),
            *bgm_input_args,
            "-filter_complex", audio_fc,
            "-map", "[out]",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            "-t", f"{audio_duration:.3f}",
            str(out_wav),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        if proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 44:
            return out_wav, {
                "enabled": True,
                "mode": mode_name,
                "bgm_source": bgm_source,
                "speech_window_count": len(speech_windows),
                "target_lufs": -16.0,
                "sha256": _sha256_file(out_wav),
            }
        last_err = (proc.stderr or "")[-400:]

    # Tier 3 fallback: voice-only broadcast loudnorm
    cmd_vox = [
        ffmpeg, "-y",
        "-i", str(voice_wav),
        "-af", "aresample=48000,aformat=channel_layouts=stereo,highpass=f=85,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        "-t", f"{audio_duration:.3f}",
        str(out_wav),
    ]
    proc_vox = subprocess.run(cmd_vox, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if proc_vox.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 44:
        return out_wav, {
            "enabled": True,
            "mode": "voice_only_loudnorm_fallback",
            "bgm_source": "none",
            "speech_window_count": len(speech_windows),
            "target_lufs": -16.0,
            "fallback_reason": last_err,
            "sha256": _sha256_file(out_wav),
        }

    return voice_wav, {
        "enabled": False,
        "mode": "raw_voice_fallback",
        "bgm_source": "none",
        "speech_window_count": len(speech_windows),
        "fallback_reason": (proc_vox.stderr or last_err)[-400:],
    }


def _transcribe_cantonese_with_runtime(
    wav_path: Path,
    *,
    model_dir: str | Path,
    packages_dir: str | Path,
    output_srt: Path,
    reference_text: str,
    max_cer: float,
) -> dict[str, Any]:
    """Run local Cantonese Whisper ASR in-process, or delegate to isolated Python 3.14 runtime when faster-whisper lives there."""
    try:
        return transcribe_cantonese(
            wav_path,
            model_dir=model_dir,
            output_srt=output_srt,
            reference_text=reference_text,
            max_cer=max_cer,
            device="cpu",
            compute_type="int8",
        )
    except CantoneseASRError as exc:
        pkg_dir = Path(packages_dir).resolve()
        if "faster-whisper" not in str(exc).lower() or not (pkg_dir / "faster_whisper").is_dir():
            raise
        src_root = Path(__file__).resolve().parents[1]
        helper = (
            "import json, sys; "
            f"sys.path.insert(0, {str(pkg_dir)!r}); "
            f"sys.path.insert(0, {str(src_root)!r}); "
            "from muse.cantonese_asr import transcribe_cantonese; "
            f"res = transcribe_cantonese({str(wav_path.resolve())!r}, "
            f"model_dir={str(Path(model_dir).resolve())!r}, "
            f"output_srt={str(output_srt.resolve())!r}, "
            f"reference_text={reference_text!r}, "
            f"max_cer={float(max_cer)!r}, device='cpu', compute_type='int8'); "
            "print('__MUSE_ASR_JSON__' + json.dumps(res, ensure_ascii=False))"
        )
        cmd = [*_python314_command(), "-c", helper]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_child_environment(),
            timeout=240,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "")[-800:]
            raise CantoneseASRError(f"isolated Python 3.14 ASR failed: {detail}") from exc
        marker = "__MUSE_ASR_JSON__"
        payload = next(
            (line[len(marker):] for line in reversed((proc.stdout or "").splitlines()) if line.startswith(marker)),
            None,
        )
        if not payload:
            raise CantoneseASRError("isolated Python 3.14 ASR returned no structured result") from exc
        return json.loads(payload)


def compose_cantonese_wan21_video(
    *,
    narration_text: str,
    shot_paths: list[str | Path],
    output_dir: str | Path,
    output_filename: str = "muse_cantonese_wan21_subtitled.mp4",
    tts_model_dir: str | Path = "data/models/canto-tts-nano",
    tts_packages_dir: str | Path = ".muse-canto-tts-py314",
    asr_model_dir: str | Path = "data/models/whisper-small-cantonese",
    existing_wav: str | Path | None = None,
    width: int = 832,
    height: int = 480,
    fps: int = 16,
    max_cer: float = 0.25,
    video_encoder: str = "auto",
    color_grade: str | None = "obsidian_gold",
    transition_seconds: float = 0.35,
    subtitle_mode: str = "ass",
    enable_bgm_ducking: bool = True,
    bgm_path: str | Path | None = None,
    avoid_adjacent_repeat: bool = True,
    workspace: str | Path | None = None,
) -> dict[str, Any]:
    """End-to-end offline Cantonese TTS + Whisper ASR word-timed subtitles + Wan 2.1 multi-shot composition."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = [Path(p) for p in shot_paths]
    if not shots or not all(p.is_file() for p in shots):
        raise FileNotFoundError("All Wan 2.1 shot_paths must exist as regular files")

    ffmpeg, ffprobe = _resolve_media_binaries()
    ws_path = Path(workspace).resolve() if workspace is not None else Path.cwd().resolve()

    wav_path = out_dir / "cantonese_narration_48k.wav"
    tts_result: dict[str, Any]
    tts_elapsed = 0.0
    if existing_wav is not None and Path(existing_wav).is_file():
        if Path(existing_wav).resolve() != wav_path.resolve():
            shutil.copy2(existing_wav, wav_path)
        audio_duration = _probe_duration_seconds(ffprobe, wav_path)
        tts_result = {
            "status": "reused_existing_wav",
            "duration_seconds": audio_duration,
            "bytes": wav_path.stat().st_size,
            "sha256": _sha256_file(wav_path),
        }
    else:
        preflight_cantonese_tts_runtime(tts_packages_dir, tts_model_dir)
        t0 = time.monotonic()
        tts_result = synthesize_cantonese_segments_with_runtime(
            narration_text,
            wav_path,
            model_dir=tts_model_dir,
            packages_dir=tts_packages_dir,
            quality="duration_filter",
        )
        tts_elapsed = round(time.monotonic() - t0, 2)
        audio_duration = float(tts_result["duration_seconds"])

    srt_path = out_dir / "subtitles.srt"
    t_asr = time.monotonic()
    asr_result = _transcribe_cantonese_with_runtime(
        wav_path,
        model_dir=asr_model_dir,
        packages_dir=tts_packages_dir,
        output_srt=srt_path,
        reference_text=narration_text,
        max_cer=max_cer,
    )
    asr_elapsed = round(time.monotonic() - t_asr, 2)

    srt_text = srt_path.read_text(encoding="utf-8") if srt_path.is_file() else ""
    speech_windows = parse_srt_speech_windows(srt_text, audio_duration) if srt_text else []

    # Build cinematic ASS subtitles (Netflix/karaoke safe-zone typography) when requested and cues exist
    ass_path: Path | None = None
    effective_subtitle_mode = "srt"
    requested_sub_mode = str(subtitle_mode or "ass").strip().lower()
    if requested_sub_mode == "ass" and srt_text:
        cues = parse_srt_cues(srt_text)
        if cues:
            ass_content = build_cinematic_ass_subtitles(
                cues,
                width=int(width),
                height=int(height),
                karaoke=True,
            )
            ass_path = out_dir / "subtitles.ass"
            ass_path.write_text(ass_content, encoding="utf-8")
            effective_subtitle_mode = "ass"

    if effective_subtitle_mode == "ass" and ass_path is not None:
        ass_escaped = escape_ffmpeg_subtitle_path(ass_path)
        subtitle_filter_expr = f"ass='{ass_escaped}'"
    else:
        srt_escaped = escape_ffmpeg_subtitle_path(srt_path)
        sub_style = (
            "FontName=Microsoft YaHei,FontSize=20,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BackColour=&H64000000,BorderStyle=1,Outline=2,Shadow=1,MarginV=24"
        )
        subtitle_filter_expr = f"subtitles='{srt_escaped}':force_style='{sub_style}'"

    # Broadcast audio mastering with BGM + sidechain ducking + -16 LUFS loudnorm
    mastered_wav_path = out_dir / "mastered_audio_48k.wav"
    if enable_bgm_ducking:
        mux_audio_path, audio_mix_info = _master_audio_with_bgm(
            ffmpeg=ffmpeg,
            voice_wav=wav_path,
            out_wav=mastered_wav_path,
            audio_duration=audio_duration,
            speech_windows=speech_windows,
            bgm_path=bgm_path,
        )
    else:
        mux_audio_path = wav_path
        audio_mix_info = {
            "enabled": False,
            "mode": "direct_voiceover",
            "bgm_source": "none",
            "speech_window_count": len(speech_windows),
        }

    shot_durations = [_probe_duration_seconds(ffprobe, p) for p in shots]
    seq_indices = plan_shot_sequence_for_duration(
        shot_durations,
        audio_duration,
        avoid_adjacent_repeat=avoid_adjacent_repeat,
        transition_seconds=transition_seconds,
    )
    clip_durations = [shot_durations[idx] for idx in seq_indices]

    filter_complex, video_out_pad = _build_video_filter_complex(
        clip_durations=clip_durations,
        width=int(width),
        height=int(height),
        fps=int(fps),
        color_grade=color_grade,
        transition_seconds=transition_seconds,
        subtitle_filter_expr=subtitle_filter_expr,
    )

    enc_spec = select_one_click_video_encoder(
        ffmpeg,
        ffprobe,
        preference=str(video_encoder or "auto"),
        workspace=ws_path,
    )
    selected_encoder = str(enc_spec.get("encoder") or "libx264")
    used_encoder = selected_encoder
    fallback_used = False
    fallback_reason: str | None = None

    final_mp4 = out_dir / output_filename

    def _build_encode_cmd(vcodec_args: list[str], pix_fmt: str) -> list[str]:
        c = [ffmpeg, "-y"]
        for idx in seq_indices:
            c.extend(["-i", str(shots[idx])])
        audio_input_idx = len(seq_indices)
        c.extend(["-i", str(mux_audio_path)])
        c.extend([
            "-filter_complex", filter_complex,
            "-map", video_out_pad, "-map", f"{audio_input_idx}:a:0",
            *vcodec_args, "-pix_fmt", pix_fmt,
            "-c:a", "aac", "-ar", "48000", "-b:a", "192k",
            "-t", f"{audio_duration:.3f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ])
        return c

    t_enc = time.monotonic()
    primary_cmd = _build_encode_cmd(
        list(enc_spec.get("vcodec_args") or ["-c:v", "libx264"]),
        str(enc_spec.get("pix_fmt") or "yuv420p"),
    )
    enc_proc = subprocess.run(
        primary_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace"
    )
    if enc_proc.returncode != 0 and bool(enc_spec.get("hardware_accelerated")):
        fallback_used = True
        fallback_reason = (enc_proc.stderr or f"exit={enc_proc.returncode}")[-400:]
        used_encoder = "libx264"
        t_enc = time.monotonic()
        fallback_cmd = _build_encode_cmd(["-c:v", "libx264", "-preset", "medium", "-crf", "20"], "yuv420p")
        subprocess.run(fallback_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    elif enc_proc.returncode != 0:
        raise subprocess.CalledProcessError(
            enc_proc.returncode, primary_cmd, output=enc_proc.stdout, stderr=enc_proc.stderr
        )
    encode_elapsed = round(time.monotonic() - t_enc, 3)

    ffprobe_out = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(final_mp4)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    ffprobe_json = json.loads(ffprobe_out.stdout)
    decode_check = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(final_mp4), "-f", "null", "-"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace",
    )
    full_decode_ok = decode_check.returncode == 0 and not decode_check.stderr.strip()

    qa_report = inspect_video_file(
        final_mp4,
        ffprobe_path=ffprobe,
        ffmpeg_path=ffmpeg,
        expected_width=int(width),
        expected_height=int(height),
        require_audio=True,
        speech_windows=speech_windows or None,
    )

    wav_sha = _sha256_file(wav_path)
    srt_sha = _sha256_file(srt_path)
    mp4_sha = _sha256_file(final_mp4)
    evidence = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "pipeline": (
            f"cantonese_tts_48k + whisper_small_cantonese_asr_{effective_subtitle_mode} "
            f"+ wan21_multishot_{used_encoder}"
        ),
        "tts_elapsed_seconds": tts_elapsed,
        "asr_elapsed_seconds": asr_elapsed,
        "encode_elapsed_seconds": encode_elapsed,
        "audio_duration_seconds": round(audio_duration, 3),
        "shot_sequence_indices": seq_indices,
        "shot_sources": [str(p) for p in shots],
        "visual_craft": {
            "color_grade": color_grade,
            "transition_seconds": transition_seconds,
            "subtitle_mode": effective_subtitle_mode,
            "avoid_adjacent_repeat": avoid_adjacent_repeat,
        },
        "encoding": {
            "requested_encoder": str(video_encoder or "auto"),
            "selected_encoder": selected_encoder,
            "used_encoder": used_encoder,
            "hardware_accelerated": bool(used_encoder == "h264_amf"),
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
            "encode_elapsed_seconds": encode_elapsed,
        },
        "audio_mix": audio_mix_info,
        "tts_summary": tts_result,
        "asr_summary": {
            "status": asr_result.get("status"),
            "engine": asr_result.get("engine"),
            "model_repo": asr_result.get("model_repo"),
            "language": asr_result.get("language"),
            "language_probability": asr_result.get("language_probability"),
            "transcript": asr_result.get("transcript"),
            "comparison": asr_result.get("comparison"),
            "subtitle_timing": asr_result.get("subtitle_timing"),
            "cue_count": (asr_result.get("subtitles") or {}).get("cue_count"),
        },
        "video_qa": {
            "status": qa_report.get("status"),
            "passed": qa_report.get("status") == "passed",
            "warnings": qa_report.get("warnings"),
            "audio_quality": qa_report.get("audio_quality"),
            "quality_signals": qa_report.get("quality_signals"),
            "checks": qa_report.get("checks"),
        },
        "final_mp4": {
            "file": final_mp4.name,
            "bytes": final_mp4.stat().st_size,
            "sha256": mp4_sha,
            "full_decode_ok": full_decode_ok,
            "streams": [
                {
                    "codec_type": s.get("codec_type"),
                    "codec_name": s.get("codec_name"),
                    "width": s.get("width"),
                    "height": s.get("height"),
                    "r_frame_rate": s.get("r_frame_rate"),
                    "sample_rate": s.get("sample_rate"),
                    "channels": s.get("channels"),
                    "duration": s.get("duration"),
                }
                for s in (ffprobe_json.get("streams") or [])
            ],
        },
    }
    ev_path = out_dir / "evidence.json"
    ev_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    checksums = [
        f"{wav_sha}  {wav_path.name}",
        f"{srt_sha}  {srt_path.name}",
    ]
    if ass_path is not None and ass_path.is_file():
        checksums.append(f"{_sha256_file(ass_path)}  {ass_path.name}")
    if mux_audio_path.resolve() != wav_path.resolve() and mux_audio_path.is_file():
        checksums.append(f"{_sha256_file(mux_audio_path)}  {mux_audio_path.name}")
    checksums.extend([
        f"{mp4_sha}  {final_mp4.name}",
        f"{_sha256_file(ev_path)}  {ev_path.name}",
    ])
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    return evidence


def resolve_shot_paths(
    shots: Sequence[str | Path] | None = None,
    shots_dir: str | Path | None = None,
) -> list[Path]:
    """Resolve explicit shot paths and/or sorted *.mp4 files from a directory."""
    resolved: list[Path] = []
    if shots:
        for item in shots:
            p = Path(item)
            if not p.is_file():
                raise FileNotFoundError(f"Shot file not found: {p}")
            resolved.append(p)
    if shots_dir is not None:
        d = Path(shots_dir)
        if not d.is_dir():
            raise FileNotFoundError(f"Shots directory not found: {d}")
        for p in sorted(d.glob("*.mp4")):
            if p.is_file() and p not in resolved:
                resolved.append(p)
    if not resolved:
        raise ValueError("At least one shot MP4 must be provided via --shot or --shots-dir")
    return resolved


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="muse canto-video",
        description="Compose Wan 2.1 multi-shot clips with offline Cantonese TTS and Whisper ASR word-timed hard subtitles.",
    )
    text_group = parser.add_mutually_exclusive_group(required=True)
    text_group.add_argument("--text", help="Cantonese narration script text")
    text_group.add_argument("--text-file", help="Path to UTF-8 text file containing Cantonese narration script")
    parser.add_argument("--shot", action="append", default=[], help="Shot MP4 file path (repeatable)")
    parser.add_argument("--shots-dir", default=None, help="Directory containing shot *.mp4 files (sorted)")
    parser.add_argument("--output-dir", required=True, help="Output directory for WAV, SRT, ASS, MP4, evidence.json, and SHA256SUMS.txt")
    parser.add_argument("--output-filename", default="muse_cantonese_wan21_subtitled.mp4", help="Output MP4 filename")
    parser.add_argument("--existing-wav", default=None, help="Optional existing 48 kHz Cantonese WAV to reuse")
    parser.add_argument("--tts-model-dir", default="data/models/canto-tts-nano", help="Local Cantonese ONNX TTS model directory")
    parser.add_argument("--tts-packages-dir", default=".muse-canto-tts-py314", help="Isolated Python 3.14 TTS packages directory")
    parser.add_argument("--asr-model-dir", default="data/models/whisper-small-cantonese", help="Local Cantonese Whisper ASR model directory")
    parser.add_argument("--width", type=int, default=832, help="Output video width (default: 832)")
    parser.add_argument("--height", type=int, default=480, help="Output video height (default: 480)")
    parser.add_argument("--fps", type=int, default=16, help="Output video FPS (default: 16)")
    parser.add_argument("--max-cer", type=float, default=0.25, help="Maximum allowed ASR CER threshold (default: 0.25)")
    parser.add_argument("--encoder", choices=("auto", "h264_amf", "libx264"), default="auto", help="Video encoder preference (default: auto)")
    parser.add_argument("--color-grade", default="obsidian_gold", help="Filmic color grade preset or 'none' (default: obsidian_gold)")
    parser.add_argument("--transition-seconds", type=float, default=0.35, help="Smooth xfade transition duration in seconds; 0 disables xfade (default: 0.35)")
    parser.add_argument("--subtitle-mode", choices=("ass", "srt"), default="ass", help="Burn-in subtitle mode (default: ass)")
    parser.add_argument("--bgm", default=None, help="Optional custom BGM audio file path")
    parser.add_argument("--no-bgm", action="store_true", help="Disable ambient BGM + sidechain ducking mastering")
    parser.add_argument("--allow-adjacent-repeat", action="store_true", help="Allow consecutive identical shots when looping")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.text_file:
        narration_text = Path(args.text_file).read_text(encoding="utf-8").strip()
    else:
        narration_text = str(args.text).strip()
    if not narration_text:
        parser.error("Narration text must not be empty")
    shot_paths = resolve_shot_paths(args.shot, args.shots_dir)
    result = compose_cantonese_wan21_video(
        narration_text=narration_text,
        shot_paths=shot_paths,
        output_dir=args.output_dir,
        output_filename=args.output_filename,
        tts_model_dir=args.tts_model_dir,
        tts_packages_dir=args.tts_packages_dir,
        asr_model_dir=args.asr_model_dir,
        existing_wav=args.existing_wav,
        width=args.width,
        height=args.height,
        fps=args.fps,
        max_cer=args.max_cer,
        video_encoder=args.encoder,
        color_grade=args.color_grade,
        transition_seconds=args.transition_seconds,
        subtitle_mode=args.subtitle_mode,
        enable_bgm_ducking=not args.no_bgm,
        bgm_path=args.bgm,
        avoid_adjacent_repeat=not args.allow_adjacent_repeat,
    )
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
