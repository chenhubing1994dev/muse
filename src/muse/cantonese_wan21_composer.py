"""Compose Wan 2.1 multi-shot clips with offline Cantonese TTS, ASR word-timed subtitles, and FFmpeg muxing."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.cantonese_asr import transcribe_cantonese
from muse.cantonese_tts import (
    preflight_cantonese_tts_runtime,
    synthesize_cantonese_segments_with_runtime,
)
from muse.media import discover_media_tools


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def plan_shot_sequence_for_duration(
    shot_durations: list[float],
    target_duration_seconds: float,
) -> list[int]:
    """Return ordered shot indices repeating cleanly until total video duration covers target audio."""
    if not shot_durations or any(float(d) <= 0.0 for d in shot_durations):
        raise ValueError("shot_durations must be a non-empty list of positive durations")
    target = float(target_duration_seconds)
    if target <= 0.0:
        raise ValueError("target_duration_seconds must be positive")
    sequence: list[int] = []
    accumulated = 0.0
    idx = 0
    while accumulated + 1e-6 < target:
        shot_idx = idx % len(shot_durations)
        sequence.append(shot_idx)
        accumulated += float(shot_durations[shot_idx])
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
    )
    val = float(out.stdout.strip())
    if not math.isfinite(val) or val <= 0.0:
        raise RuntimeError(f"Invalid media duration for {media_path}: {out.stdout!r}")
    return val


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
) -> dict[str, Any]:
    """End-to-end offline Cantonese TTS + Whisper ASR word-timed SRT + Wan 2.1 multi-shot composition."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = [Path(p) for p in shot_paths]
    if not shots or not all(p.is_file() for p in shots):
        raise FileNotFoundError("All Wan 2.1 shot_paths must exist as regular files")

    ffmpeg, ffprobe = _resolve_media_binaries()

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
    asr_result = transcribe_cantonese(
        wav_path,
        model_dir=asr_model_dir,
        output_srt=srt_path,
        reference_text=narration_text,
        max_cer=max_cer,
        device="cpu",
        compute_type="int8",
    )
    asr_elapsed = round(time.monotonic() - t_asr, 2)

    shot_durations = [_probe_duration_seconds(ffprobe, p) for p in shots]
    seq_indices = plan_shot_sequence_for_duration(shot_durations, audio_duration)

    cmd = [ffmpeg, "-y"]
    for idx in seq_indices:
        cmd.extend(["-i", str(shots[idx])])
    audio_input_idx = len(seq_indices)
    cmd.extend(["-i", str(wav_path)])

    filter_parts: list[str] = []
    for i in range(len(seq_indices)):
        filter_parts.append(
            f"[{i}:v]scale={int(width)}:{int(height)}:flags=lanczos,fps={int(fps)},setsar=1[v{i}]"
        )
    concat_inputs = "".join(f"[v{i}]" for i in range(len(seq_indices)))
    srt_escaped = escape_ffmpeg_subtitle_path(srt_path)
    sub_style = (
        "FontName=Microsoft YaHei,FontSize=20,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,BackColour=&H64000000,BorderStyle=1,Outline=2,Shadow=1,MarginV=24"
    )
    filter_parts.append(f"{concat_inputs}concat=n={len(seq_indices)}:v=1:a=0[vcat]")
    filter_parts.append(f"[vcat]subtitles='{srt_escaped}':force_style='{sub_style}'[vsub]")
    filter_complex = ";".join(filter_parts)

    final_mp4 = out_dir / output_filename
    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[vsub]", "-map", f"{audio_input_idx}:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-b:a", "192k",
        "-t", f"{audio_duration:.3f}",
        "-movflags", "+faststart",
        str(final_mp4),
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    ffprobe_out = subprocess.run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(final_mp4)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    ffprobe_json = json.loads(ffprobe_out.stdout)
    decode_check = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(final_mp4), "-f", "null", "-"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    full_decode_ok = decode_check.returncode == 0 and not decode_check.stderr.strip()

    wav_sha = _sha256_file(wav_path)
    srt_sha = _sha256_file(srt_path)
    mp4_sha = _sha256_file(final_mp4)
    evidence = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "pipeline": "cantonese_tts_48k + whisper_small_cantonese_asr_srt + wan21_multishot_burnin",
        "tts_elapsed_seconds": tts_elapsed,
        "asr_elapsed_seconds": asr_elapsed,
        "audio_duration_seconds": round(audio_duration, 3),
        "shot_sequence_indices": seq_indices,
        "shot_sources": [str(p) for p in shots],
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
        f"{mp4_sha}  {final_mp4.name}",
        f"{_sha256_file(ev_path)}  {ev_path.name}",
    ]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    return evidence
