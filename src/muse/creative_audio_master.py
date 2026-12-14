"""Broadcast-grade EBU R128 loudness mastering, voice clarity chain, procedural ambient bed & podcast MP3 export.

Performs true two-pass FFmpeg `loudnorm` measurement and normalization (-14 LUFS social video / -16 LUFS
podcast / -23 LUFS broadcast), optional procedural copyright-free stereo ambient pad mixing with
sidechain speech auto-ducking, lossless video stream-copy remuxing (`-c:v copy`), standalone 192kbps
`podcast_master.mp3` export, before/after LUFS verification, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import struct
import subprocess
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file

LOUDNESS_PRESETS: dict[str, dict[str, Any]] = {
    "video_social": {
        "display_name": "YouTube / B站 / 抖音 / 小红书 (-14 LUFS)",
        "target_i": -14.0,
        "target_tp": -1.5,
        "target_lra": 11.0,
    },
    "podcast": {
        "display_name": "播客平台 Apple / 小宇宙 / Spotify (-16 LUFS)",
        "target_i": -16.0,
        "target_tp": -1.5,
        "target_lra": 9.0,
    },
    "broadcast_cn": {
        "display_name": "广电 EBU R128 / GY/T 262 (-23 LUFS)",
        "target_i": -23.0,
        "target_tp": -1.5,
        "target_lra": 7.0,
    },
}

AMBIENT_STYLES: dict[str, list[float]] = {
    "warm_studio": [130.81, 196.00, 246.94, 293.66],     # Cmaj9 warm pad
    "lo_fi_pulse": [146.83, 220.00, 261.63, 329.63],     # Dm9 mellow chill
    "minimal_tech": [164.81, 246.94, 329.63, 392.00],    # Em7 clean studio tech
}

_LOUDNORM_JSON_RE = re.compile(r"\{\s*\"input_i\"\s*:.*?\}", re.DOTALL)


def _resolve_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _probe_duration_and_streams(media_path: Path, ffprobe: str | None) -> dict[str, Any]:
    if not ffprobe:
        return {"duration": 30.0, "has_video": media_path.suffix.lower() in {".mp4", ".mov", ".mkv"}, "has_audio": True}
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "stream=codec_type:format=duration",
            "-of", "json",
            str(media_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return {"duration": 30.0, "has_video": media_path.suffix.lower() in {".mp4", ".mov", ".mkv"}, "has_audio": True}
    payload = json.loads(res.stdout or "{}")
    types = {s.get("codec_type") for s in (payload.get("streams") or [])}
    dur = float((payload.get("format") or {}).get("duration") or 30.0)
    return {
        "duration": max(1.0, round(dur, 2)),
        "has_video": "video" in types,
        "has_audio": "audio" in types,
    }


def measure_loudness(
    media_path: str | Path,
    *,
    target_i: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
    ffmpeg_path: str | None = None,
) -> dict[str, Any]:
    """Run FFmpeg EBU R128 pass-1 loudnorm analysis and return measured LUFS, True Peak & LRA."""
    src = Path(media_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Media file not found: {src}")
    ffmpeg = ffmpeg_path or _resolve_bin("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for loudness measurement")

    res = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-nostats", "-i", str(src),
            "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
            "-f", "null", "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    matches = _LOUDNORM_JSON_RE.findall(res.stderr or "")
    if not matches:
        raise RuntimeError(f"Unable to parse loudnorm metrics for {src.name}: {res.stderr[-300:]}")
    raw = json.loads(matches[-1])

    def _safe_float(key: str, default: float) -> float:
        val = str(raw.get(key, "")).strip()
        if not val or val.lower() in {"-inf", "inf", "nan"}:
            return default
        try:
            return round(float(val), 2)
        except ValueError:
            return default

    return {
        "integrated_lufs": _safe_float("input_i", -24.0),
        "true_peak_dbtp": _safe_float("input_tp", -3.0),
        "lra_lu": _safe_float("input_lra", 6.0),
        "threshold_lufs": _safe_float("input_thresh", -34.0),
        "target_offset_lu": _safe_float("target_offset", 0.0),
        "raw": raw,
    }


def synthesize_ambient_bed_wav(
    output_wav: str | Path,
    duration_sec: float,
    *,
    style: str = "warm_studio",
    sample_rate: int = 44100,
) -> Path:
    """Synthesize a royalty-free stereo warm harmonic ambient bed WAV with gentle fade-in/out."""
    out = Path(output_wav).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.0, float(duration_sec) + 0.5)
    freqs = AMBIENT_STYLES.get(str(style or "warm_studio").strip().lower(), AMBIENT_STYLES["warm_studio"])
    n_samples = int(dur * sample_rate)
    fade_samples = min(n_samples // 4, int(1.5 * sample_rate))

    pcm: bytes | None = None
    try:
        from muse.fascon_core import synth_ambient_bed_pcm16_fascon

        pcm = synth_ambient_bed_pcm16_fascon(n_samples, sample_rate, freqs, fade_samples)
    except Exception:
        pcm = None

    if pcm is None:
        try:
            import numpy as np  # type: ignore

            t = np.arange(n_samples, dtype=np.float32) / float(sample_rate)
            lfo = 0.78 + 0.22 * np.sin(2.0 * np.pi * 0.14 * t)
            left = np.zeros(n_samples, dtype=np.float32)
            right = np.zeros(n_samples, dtype=np.float32)
            for idx, f in enumerate(freqs):
                amp = 0.16 / (1.0 + idx * 0.25)
                left += amp * np.sin(2.0 * np.pi * f * t + idx * 0.4)
                right += amp * np.sin(2.0 * np.pi * (f * 1.003) * t + idx * 0.7)
            left *= lfo
            right *= lfo
            if fade_samples > 0:
                env = np.ones(n_samples, dtype=np.float32)
                ramp = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
                env[:fade_samples] = ramp
                env[-fade_samples:] = ramp[::-1]
                left *= env
                right *= env
            stereo = np.stack([left, right], axis=1)
            pcm = np.clip(stereo * 32767.0, -32767, 32767).astype("<i2").tobytes()
        except Exception:
            buf = bytearray()
            for i in range(n_samples):
                t_s = i / float(sample_rate)
                lfo = 0.78 + 0.22 * math.sin(2.0 * math.pi * 0.14 * t_s)
                env = 1.0
                if fade_samples > 0 and i < fade_samples:
                    env = i / fade_samples
                elif fade_samples > 0 and i >= n_samples - fade_samples:
                    env = (n_samples - 1 - i) / fade_samples
                lv = 0.0
                rv = 0.0
                for idx, f in enumerate(freqs):
                    amp = 0.16 / (1.0 + idx * 0.25)
                    lv += amp * math.sin(2.0 * math.pi * f * t_s + idx * 0.4)
                    rv += amp * math.sin(2.0 * math.pi * (f * 1.003) * t_s + idx * 0.7)
                li = max(-32767, min(32767, int(lv * lfo * env * 32767.0)))
                ri = max(-32767, min(32767, int(rv * lfo * env * 32767.0)))
                buf.extend(struct.pack("<hh", li, ri))
            pcm = bytes(buf)

    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return out


def _resolve_source_media(target_path: Path) -> tuple[Path, Path]:
    if target_path.is_file():
        return target_path, target_path.parent / "audio_master"
    if not target_path.is_dir():
        raise FileNotFoundError(f"Target path not found: {target_path}")
    for cand in (
        target_path / "series_compilation_16x9.mp4",
        *(sorted((target_path / "landscape_720p").glob("*.mp4")) if (target_path / "landscape_720p").is_dir() else []),
        *sorted(target_path.glob("*.mp4")),
        *sorted(target_path.glob("*.wav")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            return cand, target_path / "audio_master"
    raise FileNotFoundError(f"No MP4/WAV media found in directory: {target_path}")


def master_delivery_audio(
    target_path: str | Path,
    *,
    output_dir: str | Path | None = None,
    preset: str = "video_social",
    ambient_bed: str | None = None,
    bed_volume_db: float = -22.0,
    voice_clarity: bool = True,
    export_podcast_mp3: bool = True,
) -> dict[str, Any]:
    """Master audio to broadcast EBU R128 LUFS, optionally duck a procedural ambient bed, remux video losslessly, and export podcast MP3."""
    ffmpeg = _resolve_bin("ffmpeg")
    ffprobe = _resolve_bin("ffprobe")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for audio mastering")

    src_media, default_out = _resolve_source_media(Path(target_path).resolve())
    out_root = Path(output_dir).resolve() if output_dir else default_out
    out_root.mkdir(parents=True, exist_ok=True)

    preset_key = str(preset or "video_social").strip().lower()
    cfg = LOUDNESS_PRESETS.get(preset_key, LOUDNESS_PRESETS["video_social"])
    target_i = float(cfg["target_i"])
    target_tp = float(cfg["target_tp"])
    target_lra = float(cfg["target_lra"])

    probe = _probe_duration_and_streams(src_media, ffprobe)
    if not probe["has_audio"]:
        raise RuntimeError(f"Source media has no audio stream: {src_media.name}")

    before = measure_loudness(src_media, target_i=target_i, target_tp=target_tp, target_lra=target_lra, ffmpeg_path=ffmpeg)

    # Step 1: Prepare voice clarity + optional auto-ducked procedural ambient bed into intermediate 48kHz WAV
    tmp_pre = out_root / "._pre_norm.wav"
    tmp_bed = out_root / "._ambient_bed.wav"
    tmp_master_wav = out_root / "._mastered_48k.wav"
    checksum_lines: list[str] = []

    try:
        voice_chain = (
            "highpass=f=75,equalizer=f=2800:t=q:w=1.2:g=2.2,acompressor=threshold=-20dB:ratio=2.5:attack=15:release=140"
            if voice_clarity
            else "anull"
        )
        bed_key = str(ambient_bed).strip().lower() if ambient_bed else None
        if bed_key and bed_key not in {"none", "off"}:
            synthesize_ambient_bed_wav(tmp_bed, probe["duration"], style=bed_key)
            vol_db = max(-36.0, min(-10.0, float(bed_volume_db)))
            fc = (
                f"[0:a]{voice_chain},asplit=2[vox_mix][vox_sc];"
                f"[1:a]volume={vol_db:.1f}dB[bed_lvl];"
                f"[bed_lvl][vox_sc]sidechaincompress=threshold=0.02:ratio=6:attack=25:release=320[bed_duck];"
                f"[vox_mix][bed_duck]amix=inputs=2:duration=first:dropout_transition=2,aresample=48000[aout]"
            )
            subprocess.run(
                [ffmpeg, "-y", "-i", str(src_media), "-i", str(tmp_bed), "-filter_complex", fc, "-map", "[aout]", "-c:a", "pcm_s16le", str(tmp_pre)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )
        else:
            bed_key = None
            subprocess.run(
                [ffmpeg, "-y", "-i", str(src_media), "-vn", "-af", f"{voice_chain},aresample=48000", "-c:a", "pcm_s16le", str(tmp_pre)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )

        # Step 2: True two-pass EBU R128 linear loudnorm on the prepared master bus
        pre_stats = measure_loudness(tmp_pre, target_i=target_i, target_tp=target_tp, target_lra=target_lra, ffmpeg_path=ffmpeg)
        ln_filter = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
            f"measured_I={pre_stats['integrated_lufs']}:"
            f"measured_TP={pre_stats['true_peak_dbtp']}:"
            f"measured_LRA={pre_stats['lra_lu']}:"
            f"measured_thresh={pre_stats['threshold_lufs']}:"
            f"offset={pre_stats['target_offset_lu']}:linear=true"
        )
        subprocess.run(
            [ffmpeg, "-y", "-i", str(tmp_pre), "-af", ln_filter, "-ar", "48000", "-c:a", "pcm_s16le", str(tmp_master_wav)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
        )

        # Step 3: Lossless video remux (-c:v copy) if source has video
        mastered_video_meta: dict[str, Any] | None = None
        if probe["has_video"]:
            out_mp4 = out_root / f"{src_media.stem}_mastered.mp4"
            subprocess.run(
                [
                    ffmpeg, "-y", "-i", str(src_media), "-i", str(tmp_master_wav),
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", str(out_mp4),
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )
            dec = subprocess.run(
                [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", check=False,
            )
            mp4_sha = _sha256_file(out_mp4)
            checksum_lines.append(f"{mp4_sha}  {out_mp4.name}")
            mastered_video_meta = {
                "file": out_mp4.name,
                "bytes": out_mp4.stat().st_size,
                "sha256": mp4_sha,
                "video_stream_copied": True,
                "full_decode_ok": dec.returncode == 0 and not dec.stderr.strip(),
            }

        # Step 4: Standalone broadcast podcast MP3
        podcast_meta: dict[str, Any] | None = None
        if export_podcast_mp3:
            out_mp3 = out_root / "podcast_master.mp3"
            subprocess.run(
                [
                    ffmpeg, "-y", "-i", str(tmp_master_wav),
                    "-c:a", "libmp3lame", "-b:a", "192k",
                    "-metadata", f"title={src_media.stem}",
                    "-metadata", "artist=Muse Creator Studio",
                    str(out_mp3),
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )
            mp3_sha = _sha256_file(out_mp3)
            checksum_lines.append(f"{mp3_sha}  {out_mp3.name}")
            podcast_meta = {
                "file": out_mp3.name,
                "bytes": out_mp3.stat().st_size,
                "sha256": mp3_sha,
                "bitrate": "192k",
            }

        # Step 5: Verify final mastered loudness
        verify_target = (out_root / mastered_video_meta["file"]) if mastered_video_meta else (out_root / podcast_meta["file"] if podcast_meta else tmp_master_wav)
        after = measure_loudness(verify_target, target_i=target_i, target_tp=target_tp, target_lra=target_lra, ffmpeg_path=ffmpeg)
    finally:
        tmp_pre.unlink(missing_ok=True)
        tmp_bed.unlink(missing_ok=True)
        tmp_master_wav.unlink(missing_ok=True)

    lufs_err = round(abs(after["integrated_lufs"] - target_i), 2)
    within_tol = lufs_err <= 1.5 and after["true_peak_dbtp"] <= -0.5

    md_lines = [
        f"# 广播级音频母带与响度质检报告：{src_media.name}",
        "",
        f"- **目标标准**：`{preset_key}`（{cfg['display_name']}）",
        f"- **人声清晰链路**：`{'开启' if voice_clarity else '关闭'}`｜**无版权氛围铺底**：`{bed_key or '无'}`",
        f"- **响度达标判定**：{'PASS（误差 ' + str(lufs_err) + ' LU）' if within_tol else 'CHECK（误差 ' + str(lufs_err) + ' LU）'}",
        "",
        "| 指标 | 母带前 (Before) | 母带后 (After) | 目标值 |",
        "|---|---|---|---|",
        f"| 综合响度 (Integrated) | `{before['integrated_lufs']} LUFS` | **`{after['integrated_lufs']} LUFS`** | `{target_i} LUFS` |",
        f"| 真实峰值 (True Peak) | `{before['true_peak_dbtp']} dBTP` | **`{after['true_peak_dbtp']} dBTP`** | `<= {target_tp} dBTP` |",
        f"| 动态范围 (LRA) | `{before['lra_lu']} LU` | **`{after['lra_lu']} LU`** | `<= {target_lra} LU` |",
    ]
    report_md = out_root / "AUDIO_MASTER_REPORT.md"
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(report_md)}  {report_md.name}")

    result = {
        "mastered_at": datetime.now(timezone.utc).isoformat(),
        "source_media": str(src_media),
        "preset": preset_key,
        "target": {"integrated_lufs": target_i, "true_peak_dbtp": target_tp, "lra_lu": target_lra},
        "voice_clarity": bool(voice_clarity),
        "ambient_bed": bed_key,
        "before_metrics": {k: v for k, v in before.items() if k != "raw"},
        "after_metrics": {k: v for k, v in after.items() if k != "raw"},
        "lufs_delta_to_target": lufs_err,
        "within_tolerance": within_tol,
        "mastered_video": mastered_video_meta,
        "podcast_mp3": podcast_meta,
        "report_md": report_md.name,
    }
    json_path = out_root / "audio_master_report.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    result["sha256sums_file"] = sums_path.name
    return result
