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
from muse.video_hyperfusion_engine import (
    build_cinematic_ass_subtitles,
    measure_visual_units,
    split_cjk_balanced_lines,
)
from muse.cantonese_studio_bundle import (
    DELIVERY_PRESETS,
    compose_cantonese_dual_aspect_bundle,
    generate_video_contact_sheet,
)
from muse.video_qa import inspect_video_file

_SRT_TIMESTAMP_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)
_CLAUSE_BREAK_RE = re.compile(r"(?<=[。！？；，、：!?;,:])")


def _format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(float(seconds) * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def render_cues_to_srt(cues: Sequence[dict[str, Any]]) -> str:
    """Serialize timed cue dicts back to standard UTF-8 SRT text."""
    blocks: list[str] = []
    for idx, cue in enumerate(cues, 1):
        start_s = float(cue.get("start_seconds", 0.0))
        end_s = max(start_s + 0.1, float(cue.get("end_seconds", start_s + 1.0)))
        text = str(cue.get("text") or "").strip()
        if not text:
            continue
        blocks.append(f"{idx}\n{_format_srt_timestamp(start_s)} --> {_format_srt_timestamp(end_s)}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def build_broadcast_caption_cues(
    narration_text: str,
    asr_cues: Sequence[dict[str, Any]],
    audio_duration: float,
    *,
    max_units_per_cue: float = 15.0,
    pause_gap_seconds: float = 0.14,
) -> list[dict[str, Any]]:
    """Build typo-free, rhythmically paced broadcast cues anchored to Whisper ASR speech bounds.

    Eliminates two major "demo" defects:
    1. Garbled ASR homophone typos burned onto screen (`narration_text` is ground-truth copy, while
       ASR remains the objective acoustic CER gate).
    2. Monolithic 20s+ single-cue subtitle blocks that also prevent BGM breathing pauses.
    """
    clean_text = " ".join(str(narration_text or "").split()).strip()
    dur = max(0.5, float(audio_duration))
    if not clean_text:
        return list(asr_cues)

    if asr_cues:
        speech_start = max(0.0, min(dur - 0.3, float(asr_cues[0].get("start_seconds", 0.0))))
        speech_end = max(speech_start + 0.3, min(dur, float(asr_cues[-1].get("end_seconds", dur))))
    else:
        speech_start = 0.0
        speech_end = dur

    raw_clauses = [c.strip() for c in _CLAUSE_BREAK_RE.split(clean_text) if c.strip()]
    if not raw_clauses:
        raw_clauses = [clean_text]

    # Split any overly long punctuation-free clause before phrase assembly so no cue lingers > ~3.5s
    limit = max(6.0, float(max_units_per_cue))
    atomic_clauses: list[str] = []
    for cl in raw_clauses:
        if measure_visual_units(cl) > limit * 1.15:
            parts = split_cjk_balanced_lines(cl, max_units_per_line=limit * 0.82, max_lines=4)
            atomic_clauses.extend(p.strip() for p in parts if p.strip())
        else:
            atomic_clauses.append(cl)

    # Merge tiny non-terminal orphan fragments only when the combined phrase still respects limit
    phrases: list[str] = []
    buf = ""
    buf_u = 0.0
    for cl in atomic_clauses:
        cu = measure_visual_units(cl)
        if not buf:
            buf, buf_u = cl, cu
        elif (
            not buf.endswith(("。", "！", "？", "!", "?"))
            and (buf_u + cu <= limit or (buf_u < 5.0 and buf_u + cu <= limit * 1.12))
        ):
            buf += cl
            buf_u = measure_visual_units(buf)
        else:
            phrases.append(buf.rstrip("，,、"))
            buf, buf_u = cl, cu
    if buf:
        phrases.append(buf.rstrip("，,、"))

    n = len(phrases)
    if n == 1:
        return [{"start_seconds": round(speech_start, 3), "end_seconds": round(speech_end, 3), "text": phrases[0]}]

    span = max(0.4, speech_end - speech_start)
    gap = min(max(0.0, float(pause_gap_seconds)), (span * 0.16) / max(1, n - 1))
    speak_budget = max(0.3, span - gap * (n - 1))

    weights: list[float] = []
    for p in phrases:
        u = max(1.0, measure_visual_units(p))
        # Subtle weight bonus for sentence-ending prosodic cadence
        bonus = 1.2 if p.endswith(("。", "！", "？", "!", "?")) else 0.0
        weights.append(u + bonus)
    w_sum = sum(weights)

    cues: list[dict[str, Any]] = []
    cursor = speech_start
    for idx, (phrase, wt) in enumerate(zip(phrases, weights)):
        seg_len = speak_budget * (wt / w_sum)
        end_s = speech_end if idx == n - 1 else min(speech_end, cursor + seg_len)
        if end_s <= cursor + 0.12:
            end_s = min(speech_end, cursor + 0.12)
        cues.append({
            "start_seconds": round(cursor, 3),
            "end_seconds": round(end_s, 3),
            "text": phrase,
        })
        cursor = min(speech_end, end_s + gap)
    return cues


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


def _build_shot_variation_prefix(width: int, height: int, occurrence: int) -> str:
    """Return a subtle editorial reframing prefix for repeated shot occurrences to break loop monotony."""
    occ = max(0, int(occurrence))
    if occ == 0:
        return ""
    mode = occ % 4
    if mode == 1:
        # 1.10x punch-in medium close-up
        zw = int(round(width * 1.10)) + (int(round(width * 1.10)) % 2)
        zh = int(round(height * 1.10)) + (int(round(height * 1.10)) % 2)
        return f"scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},"
    if mode == 2:
        # 1.08x horizontal mirror reframing
        zw = int(round(width * 1.08)) + (int(round(width * 1.08)) % 2)
        zh = int(round(height * 1.08)) + (int(round(height * 1.08)) % 2)
        return f"hflip,scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},"
    if mode == 3:
        # 1.14x tight close-up with gentle upper-third framing lift
        zw = int(round(width * 1.14)) + (int(round(width * 1.14)) % 2)
        zh = int(round(height * 1.14)) + (int(round(height * 1.14)) % 2)
        cy = max(0, int(round((zh - height) * 0.35)))
        return f"scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}:(iw-{width})/2:{cy},"
    return ""


def _build_cinema_finish_chain(height: int) -> str:
    """Build subtle lower-third dark gradient scrim + optical vignette + organic micro film grain."""
    h = max(64, int(height))
    band_outer = max(32, int(round(h * 0.23)))
    band_inner = max(20, int(round(h * 0.13)))
    return (
        f"drawbox=x=0:y=ih-{band_outer}:w=iw:h={band_outer}:color=black@0.18:t=fill,"
        f"drawbox=x=0:y=ih-{band_inner}:w=iw:h={band_inner}:color=black@0.26:t=fill,"
        "vignette=angle=PI/6.5:eval=init,"
        "noise=alls=3:allf=t+u"
    )


def _build_portrait_blur_pillar_clip_filter(
    input_idx: int,
    out_label: str,
    *,
    width: int,
    height: int,
    fps: int,
    color_grade: str | None,
    occurrence: int = 0,
    enable_shot_variation: bool = True,
    with_avtb: bool = True,
) -> str:
    """Build a cinema 9:16 portrait clip chain: atmospheric blurred backdrop + crisp center-framed Wan window."""
    w = max(64, int(width))
    h = max(64, int(height))
    rate = max(1, int(fps))
    use_grade = bool(color_grade and str(color_grade).strip().lower() not in {"none", "off", "false"})
    # Subtle variation on repeated portrait occurrences (gentle mirror or rock-solid 1.08x punch-in inside same frame)
    hero_var = ""
    if enable_shot_variation and occurrence > 0:
        m = occurrence % 3
        if m == 1:
            hero_var = "crop=iw/1.08:ih/1.08,"
        elif m == 2:
            hero_var = "hflip,"
    fg_base = f"{hero_var}scale={w}:-2:flags=lanczos,unsharp=5:5:0.42:3:3:0.22"
    if use_grade:
        from muse.video_compose_quality import build_color_grade_vf
        grade = build_color_grade_vf(str(color_grade).strip())
        if grade:
            fg_base = f"{fg_base},{grade}"
    # Subtle warm-gold hairline top/bottom cinema border framing the landscape window inside portrait canvas
    fg_chain = f"{fg_base},pad=iw:ih+4:0:2:color=0xC8A15A@0.55"
    bg_chain = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{h},gblur=sigma=24,eq=brightness=-0.16:saturation=0.82"
    )
    tail = f"fps={rate},format=yuv420p,setsar=1,settb=AVTB" if with_avtb else f"fps={rate},format=yuv420p,setsar=1"
    return (
        f"[{input_idx}:v]split=2[pbg{input_idx}][pfg{input_idx}];"
        f"[pbg{input_idx}]{bg_chain}[pbgf{input_idx}];"
        f"[pfg{input_idx}]{fg_chain}[pfgf{input_idx}];"
        f"[pbgf{input_idx}][pfgf{input_idx}]overlay=(W-w)/2:(H-h)*0.44,{tail}[{out_label}]"
    )


def _build_video_filter_complex(
    *,
    clip_durations: Sequence[float],
    width: int,
    height: int,
    fps: int,
    color_grade: str | None,
    transition_seconds: float,
    subtitle_filter_expr: str,
    shot_indices: Sequence[int] | None = None,
    enable_shot_variation: bool = True,
    cinema_finish: bool = True,
    transition_style: str = "cinema",
    layout_mode: str = "auto",
) -> tuple[str, str]:
    """Build video filter_complex with Wan filmic grading, shot micro-variation, portrait blur-pillar, cinema xfade, scrim/grain, and subtitles."""
    n = len(clip_durations)
    w = max(64, int(width))
    h = max(64, int(height))
    rate = max(1, int(fps))

    resolved_layout = str(layout_mode or "auto").strip().lower()
    if resolved_layout == "auto":
        resolved_layout = "cinema_blur" if h > w else "fill"
    use_blur_pillar = resolved_layout == "cinema_blur" and h > w

    use_grade = bool(color_grade and str(color_grade).strip().lower() not in {"none", "off", "false"})
    base_clip_vf = (
        build_wan_enhance_vf(w, h, rate, color_grade=str(color_grade).strip())
        if use_grade
        else f"scale={w}:{h}:flags=lanczos,fps={rate},format=yuv420p"
    )

    per_clip_specs: list[str] = []
    seen_counts: dict[int, int] = {}
    t_req = max(0.0, min(1.0, float(transition_seconds)))
    use_xfade = n > 1 and t_req > 0.0
    for i in range(n):
        s_idx = int(shot_indices[i]) if (shot_indices is not None and i < len(shot_indices)) else i
        occ = seen_counts.get(s_idx, 0)
        seen_counts[s_idx] = occ + 1
        if use_blur_pillar:
            per_clip_specs.append(
                _build_portrait_blur_pillar_clip_filter(
                    i,
                    f"v{i}",
                    width=w,
                    height=h,
                    fps=rate,
                    color_grade=color_grade,
                    occurrence=occ,
                    enable_shot_variation=enable_shot_variation,
                    with_avtb=use_xfade,
                )
            )
        else:
            var_prefix = _build_shot_variation_prefix(w, h, occ) if enable_shot_variation else ""
            tail = "setsar=1,settb=AVTB" if use_xfade else "setsar=1"
            per_clip_specs.append(f"[{i}:v]{var_prefix}{base_clip_vf},{tail}[v{i}]")

    post_grade_sub = (
        f"{_build_cinema_finish_chain(h)},{subtitle_filter_expr}"
        if cinema_finish
        else subtitle_filter_expr
    )

    if use_xfade:
        boundary_transitions = [t_req] * (n - 1)
        xf_fc, out_pad, _ = build_xfade_filter_complex(
            clip_durations,
            boundary_transitions,
            fps=rate,
            transition_style=transition_style,
            fade_in_seconds=0.25,
            fade_out_seconds=0.35,
            ass_filter_expr=post_grade_sub,
        )
        # Replace the n input normalization stages with our enhanced per-clip specs
        parts = xf_fc.split(";")
        tail_parts = parts[n:]
        return ";".join([*per_clip_specs, *tail_parts]), out_pad

    filter_parts: list[str] = list(per_clip_specs)
    if n == 1:
        filter_parts.append(f"[v0]{post_grade_sub},format=yuv420p[vsub]")
    else:
        concat_inputs = "".join(f"[v{i}]" for i in range(n))
        filter_parts.append(f"{concat_inputs}concat=n={n}:v=1:a=0[vcat]")
        filter_parts.append(f"[vcat]{post_grade_sub},format=yuv420p[vsub]")
    return ";".join(filter_parts), "[vsub]"


def _master_audio_with_bgm(
    *,
    ffmpeg: str,
    voice_wav: Path,
    out_wav: Path,
    audio_duration: float,
    speech_windows: list[tuple[float, float]],
    bgm_path: str | Path | None = None,
    tail_pad_seconds: float = 0.45,
) -> tuple[Path, dict[str, Any]]:
    """Master 48 kHz narration with warm cinema ambient/custom BGM, phrase-timed ducking, and -16 LUFS loudnorm."""
    tail_pad = max(0.0, min(2.0, float(tail_pad_seconds)))
    master_duration = round(float(audio_duration) + tail_pad, 3)
    bgm_vol_expr = build_bgm_envelope_expression(
        speech_windows,
        master_duration,
        base_gain=0.22,
        duck_gain=0.075,
        attack_ms=70,
        release_ms=340,
        fade_out_seconds=min(1.4, max(0.45, master_duration * 0.10)),
    )
    resolved_bgm = Path(bgm_path) if bgm_path else None
    using_custom_bgm = bool(resolved_bgm and resolved_bgm.is_file())
    if using_custom_bgm:
        bgm_input_args = ["-stream_loop", "-1", "-i", str(resolved_bgm)]
        bgm_source = str(resolved_bgm)
        bgm_tone = "lowpass=f=8500,highpass=f=55,"
    else:
        bgm_input_args = ["-f", "lavfi", "-i", build_ambient_bgm_lavfi(master_duration + 0.5, style="cinema_warm")]
        bgm_source = "cinema_warm_ambient_pad_aadd9"
        bgm_tone = "lowpass=f=4200,highpass=f=50,"

    attempts: list[tuple[str, bool]] = [
        ("hybrid_sidechain_loudnorm_cinema", True),
        ("envelope_only_loudnorm_cinema", False),
    ]
    last_err = ""
    for mode_name, enable_sc in attempts:
        audio_fc = build_hybrid_ducking_audio_filter(
            bgm_tone_filter=bgm_tone,
            bgm_vol_expr=bgm_vol_expr,
            enable_sidechain=enable_sc,
            cinema_voice_polish=True,
            tail_pad_seconds=tail_pad,
        )
        cmd = [
            ffmpeg, "-y",
            "-i", str(voice_wav),
            *bgm_input_args,
            "-filter_complex", audio_fc,
            "-map", "[out]",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            "-t", f"{master_duration:.3f}",
            str(out_wav),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        if proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 44:
            return out_wav, {
                "enabled": True,
                "mode": mode_name,
                "bgm_source": bgm_source,
                "speech_window_count": len(speech_windows),
                "master_duration_seconds": master_duration,
                "tail_pad_seconds": tail_pad,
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
    subtitle_style: str = "editorial",
    caption_source: str = "script_aligned",
    title_card: str | None = None,
    brand_tag: str = "MUSE STUDIO",
    outro_card: str | None = None,
    layout_mode: str = "auto",
    enable_bgm_ducking: bool = True,
    bgm_path: str | Path | None = None,
    avoid_adjacent_repeat: bool = True,
    enable_shot_variation: bool = True,
    cinema_finish: bool = True,
    audio_tail_seconds: float = 0.45,
    workspace: str | Path | None = None,
    precomputed_asr: dict[str, Any] | None = None,
    precomputed_asr_srt_path: str | Path | None = None,
    precomputed_mastered_wav: str | Path | None = None,
    precomputed_audio_mix_info: dict[str, Any] | None = None,
    generate_contact_sheet: bool = False,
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

    asr_srt_path = out_dir / "subtitles_asr.srt"
    srt_path = out_dir / "subtitles.srt"
    asr_reused = False
    if precomputed_asr is not None:
        asr_result = dict(precomputed_asr)
        asr_elapsed = 0.0
        asr_reused = True
        if precomputed_asr_srt_path is not None and Path(precomputed_asr_srt_path).is_file():
            if Path(precomputed_asr_srt_path).resolve() != asr_srt_path.resolve():
                shutil.copy2(precomputed_asr_srt_path, asr_srt_path)
    else:
        t_asr = time.monotonic()
        asr_result = _transcribe_cantonese_with_runtime(
            wav_path,
            model_dir=asr_model_dir,
            packages_dir=tts_packages_dir,
            output_srt=asr_srt_path,
            reference_text=narration_text,
            max_cer=max_cer,
        )
        asr_elapsed = round(time.monotonic() - t_asr, 2)

    asr_srt_text = asr_srt_path.read_text(encoding="utf-8") if asr_srt_path.is_file() else ""
    asr_cues = parse_srt_cues(asr_srt_text) if asr_srt_text else []

    effective_caption_source = str(caption_source or "script_aligned").strip().lower()
    if effective_caption_source == "script_aligned" and narration_text.strip():
        broadcast_cues = build_broadcast_caption_cues(
            narration_text,
            asr_cues,
            audio_duration,
            max_units_per_cue=15.0,
            pause_gap_seconds=0.14,
        )
        srt_text = render_cues_to_srt(broadcast_cues)
        srt_path.write_text(srt_text, encoding="utf-8")
    else:
        effective_caption_source = "asr_raw"
        broadcast_cues = asr_cues
        srt_text = asr_srt_text
        if asr_srt_path.is_file():
            shutil.copy2(asr_srt_path, srt_path)

    effective_tail_pad = max(0.0, min(2.0, float(audio_tail_seconds))) if enable_bgm_ducking else 0.0
    target_duration = round(audio_duration + effective_tail_pad, 3)

    if broadcast_cues:
        speech_windows = [
            (float(c["start_seconds"]), min(target_duration, float(c["end_seconds"])))
            for c in broadcast_cues
            if float(c["end_seconds"]) > float(c["start_seconds"])
        ]
    else:
        speech_windows = parse_srt_speech_windows(srt_text, target_duration) if srt_text else []

    # Build cinematic ASS subtitles (editorial or karaoke typography) when requested and cues exist
    ass_path: Path | None = None
    effective_subtitle_mode = "srt"
    effective_subtitle_style = str(subtitle_style or "editorial").strip().lower()
    requested_sub_mode = str(subtitle_mode or "ass").strip().lower()
    if requested_sub_mode == "ass" and broadcast_cues:
        ass_content = build_cinematic_ass_subtitles(
            broadcast_cues,
            width=int(width),
            height=int(height),
            karaoke=(effective_subtitle_style == "karaoke"),
            subtitle_style=effective_subtitle_style,
            title_card=title_card,
            brand_tag=brand_tag,
            outro_card=outro_card,
            total_duration_seconds=target_duration,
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

    # Broadcast audio mastering with warm cinema BGM + phrase-timed sidechain ducking + -16 LUFS loudnorm
    mastered_wav_path = out_dir / "mastered_audio_48k.wav"
    if enable_bgm_ducking:
        if precomputed_mastered_wav is not None and Path(precomputed_mastered_wav).is_file():
            if Path(precomputed_mastered_wav).resolve() != mastered_wav_path.resolve():
                shutil.copy2(precomputed_mastered_wav, mastered_wav_path)
            mux_audio_path = mastered_wav_path
            audio_mix_info = {
                **dict(precomputed_audio_mix_info or {}),
                "enabled": True,
                "reused_master": True,
            }
        else:
            mux_audio_path, audio_mix_info = _master_audio_with_bgm(
                ffmpeg=ffmpeg,
                voice_wav=wav_path,
                out_wav=mastered_wav_path,
                audio_duration=audio_duration,
                speech_windows=speech_windows,
                bgm_path=bgm_path,
                tail_pad_seconds=effective_tail_pad,
            )
        target_duration = float(audio_mix_info.get("master_duration_seconds") or target_duration)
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
        target_duration,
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
        shot_indices=seq_indices,
        enable_shot_variation=enable_shot_variation,
        cinema_finish=cinema_finish,
        transition_style="cinema",
        layout_mode=layout_mode,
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
            "-t", f"{target_duration:.3f}",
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
        "target_duration_seconds": round(target_duration, 3),
        "shot_sequence_indices": seq_indices,
        "shot_sources": [str(p) for p in shots],
        "visual_craft": {
            "color_grade": color_grade,
            "transition_seconds": transition_seconds,
            "transition_style": "cinema",
            "subtitle_mode": effective_subtitle_mode,
            "subtitle_style": effective_subtitle_style,
            "caption_source": effective_caption_source,
            "broadcast_cue_count": len(broadcast_cues),
            "title_card": title_card,
            "outro_card": outro_card,
            "layout_mode": layout_mode,
            "avoid_adjacent_repeat": avoid_adjacent_repeat,
            "enable_shot_variation": enable_shot_variation,
            "cinema_finish": cinema_finish,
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
            "cue_count": (asr_result.get("subtitles") or {}).get("cue_count") or asr_result.get("cue_count"),
            "reused": asr_reused,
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
    sheet_path: Path | None = None
    if generate_contact_sheet:
        sheet_path = out_dir / "contact_sheet.jpg"
        evidence["contact_sheet"] = generate_video_contact_sheet(
            final_mp4,
            sheet_path,
            ffmpeg_path=ffmpeg,
            duration_seconds=target_duration,
            tile_width=240 if int(height) > int(width) else 426,
        )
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
    checksums.append(f"{mp4_sha}  {final_mp4.name}")
    if sheet_path is not None and sheet_path.is_file():
        checksums.append(f"{_sha256_file(sheet_path)}  {sheet_path.name}")
    checksums.append(f"{_sha256_file(ev_path)}  {ev_path.name}")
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
    from muse.cantonese_copy_director import register_creative_cli_args

    text_group = parser.add_mutually_exclusive_group(required=True)
    text_group.add_argument("--text", help="Cantonese narration script text")
    text_group.add_argument("--text-file", help="Path to UTF-8 text file containing Cantonese narration script")
    register_creative_cli_args(parser, text_group)
    parser.add_argument("--shot", action="append", default=[], help="Shot MP4 file path (repeatable)")
    parser.add_argument("--shots-dir", default=None, help="Directory containing shot *.mp4 files (sorted)")
    parser.add_argument("--output-dir", required=True, help="Output directory for WAV, SRT, ASS, MP4, evidence.json, and SHA256SUMS.txt")
    parser.add_argument("--output-filename", default="muse_cantonese_wan21_subtitled.mp4", help="Output MP4 filename")
    parser.add_argument("--existing-wav", default=None, help="Optional existing 48 kHz Cantonese WAV to reuse")
    parser.add_argument("--tts-model-dir", default="data/models/canto-tts-nano", help="Local Cantonese ONNX TTS model directory")
    parser.add_argument("--tts-packages-dir", default=".muse-canto-tts-py314", help="Isolated Python 3.14 TTS packages directory")
    parser.add_argument("--asr-model-dir", default="data/models/whisper-small-cantonese", help="Local Cantonese Whisper ASR model directory")
    parser.add_argument("--preset", choices=tuple(DELIVERY_PRESETS.keys()), default=None, help="Delivery preset overriding width/height/fps/layout (landscape_480p, landscape_720p, portrait_720p)")
    parser.add_argument("--dual-aspect", action="store_true", help="One-command studio delivery: render both landscape_720p and portrait_720p with single-pass TTS/ASR/audio mastering and contact sheets")
    parser.add_argument("--presets", default=None, help="Comma-separated delivery presets for single-pass batch bundle (e.g. landscape_720p,portrait_720p)")
    parser.add_argument("--contact-sheet", action="store_true", help="Generate a 3x2 visual QA contact_sheet.jpg alongside each output video")
    parser.add_argument("--no-contact-sheet", action="store_true", help="Disable automatic contact_sheet.jpg generation in --dual-aspect / --presets mode")
    parser.add_argument("--width", type=int, default=832, help="Output video width (default: 832)")
    parser.add_argument("--height", type=int, default=480, help="Output video height (default: 480)")
    parser.add_argument("--fps", type=int, default=16, help="Output video FPS (default: 16)")
    parser.add_argument("--layout-mode", choices=("auto", "fill", "cinema_blur"), default="auto", help="Framing layout mode (default: auto)")
    parser.add_argument("--max-cer", type=float, default=0.25, help="Maximum allowed ASR CER threshold (default: 0.25)")
    parser.add_argument("--encoder", choices=("auto", "h264_amf", "libx264"), default="auto", help="Video encoder preference (default: auto)")
    parser.add_argument("--color-grade", default="obsidian_gold", help="Filmic color grade preset or 'none' (default: obsidian_gold)")
    parser.add_argument("--transition-seconds", type=float, default=0.35, help="Smooth xfade transition duration in seconds; 0 disables xfade (default: 0.35)")
    parser.add_argument("--subtitle-mode", choices=("ass", "srt"), default="ass", help="Burn-in subtitle mode (default: ass)")
    parser.add_argument("--subtitle-style", choices=("editorial", "karaoke"), default="editorial", help="ASS subtitle style (default: editorial)")
    parser.add_argument("--caption-source", choices=("script_aligned", "asr_raw"), default="script_aligned", help="Caption copy source (default: script_aligned)")
    parser.add_argument("--title-card", default=None, help="Optional opening editorial title card text")
    parser.add_argument("--brand-tag", default="MUSE STUDIO", help="Optional brand eyebrow tag above title card")
    parser.add_argument("--outro-card", default=None, help="Optional closing editorial outro card text")
    parser.add_argument("--bgm", default=None, help="Optional custom BGM audio file path")
    parser.add_argument("--no-bgm", action="store_true", help="Disable ambient BGM + sidechain ducking mastering")
    parser.add_argument("--allow-adjacent-repeat", action="store_true", help="Allow consecutive identical shots when looping")
    parser.add_argument("--no-shot-variation", action="store_true", help="Disable editorial punch-in/mirror reframing on repeated shots")
    parser.add_argument("--no-cinema-finish", action="store_true", help="Disable lower-third gradient scrim, optical vignette, and micro film grain")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    from muse.cantonese_copy_director import resolve_cli_creative_inputs

    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    narration_text, eff_title_card, eff_outro_card, creative_pack, creative_artifacts = resolve_cli_creative_inputs(args)
    if args.copy_only and creative_pack is not None:
        print(json.dumps({"creative_pack": creative_pack, "artifacts": creative_artifacts}, ensure_ascii=True, indent=2))
        return 0
    if not narration_text:
        parser.error("Narration text must not be empty")
    shot_paths = resolve_shot_paths(args.shot, args.shots_dir)
    if args.dual_aspect or args.presets:
        preset_names = [p.strip() for p in str(args.presets).split(",") if p.strip()] if args.presets else ["landscape_720p", "portrait_720p"]
        result = compose_cantonese_dual_aspect_bundle(
            narration_text=narration_text,
            shot_paths=shot_paths,
            output_dir=args.output_dir,
            presets=preset_names,
            filename_stem=Path(args.output_filename).stem or "muse_cantonese",
            generate_contact_sheet=not args.no_contact_sheet,
            tts_model_dir=args.tts_model_dir,
            tts_packages_dir=args.tts_packages_dir,
            asr_model_dir=args.asr_model_dir,
            existing_wav=args.existing_wav,
            max_cer=args.max_cer,
            video_encoder=args.encoder,
            color_grade=args.color_grade,
            transition_seconds=args.transition_seconds,
            subtitle_mode=args.subtitle_mode,
            subtitle_style=args.subtitle_style,
            caption_source=args.caption_source,
            title_card=eff_title_card,
            brand_tag=args.brand_tag,
            outro_card=eff_outro_card,
            enable_bgm_ducking=not args.no_bgm,
            bgm_path=args.bgm,
            avoid_adjacent_repeat=not args.allow_adjacent_repeat,
            enable_shot_variation=not args.no_shot_variation,
            cinema_finish=not args.no_cinema_finish,
            creative_pack=creative_pack,
        )
    else:
        preset_cfg = DELIVERY_PRESETS.get(args.preset) if args.preset else None
        result = compose_cantonese_wan21_video(
            narration_text=narration_text,
            shot_paths=shot_paths,
            output_dir=args.output_dir,
            output_filename=args.output_filename,
            tts_model_dir=args.tts_model_dir,
            tts_packages_dir=args.tts_packages_dir,
            asr_model_dir=args.asr_model_dir,
            existing_wav=args.existing_wav,
            width=int(preset_cfg["width"]) if preset_cfg else args.width,
            height=int(preset_cfg["height"]) if preset_cfg else args.height,
            fps=int(preset_cfg["fps"]) if preset_cfg else args.fps,
            max_cer=args.max_cer,
            video_encoder=args.encoder,
            color_grade=args.color_grade,
            transition_seconds=args.transition_seconds,
            subtitle_mode=args.subtitle_mode,
            subtitle_style=args.subtitle_style,
            caption_source=args.caption_source,
            title_card=eff_title_card,
            brand_tag=args.brand_tag,
            outro_card=eff_outro_card,
            layout_mode=str(preset_cfg["layout_mode"]) if preset_cfg else args.layout_mode,
            enable_bgm_ducking=not args.no_bgm,
            bgm_path=args.bgm,
            avoid_adjacent_repeat=not args.allow_adjacent_repeat,
            enable_shot_variation=not args.no_shot_variation,
            cinema_finish=not args.no_cinema_finish,
            generate_contact_sheet=bool(args.contact_sheet),
        )
    if creative_artifacts is not None:
        result["creative_artifacts"] = creative_artifacts
        result["creative_generation"] = (creative_pack or {}).get("generation")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
