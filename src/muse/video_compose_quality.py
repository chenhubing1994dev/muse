"""Tier-2 Hyper-Fusion deterministic video composition & color-science engine for One-Click Video.

Provides zero-GPU, deterministic FFmpeg filter builders upgraded with clean-room math
from Editly, Manim, MoneyPrinterTurbo, and LTX-Video:
1. Smooth non-linear eased camera motion (`easeInOutCubic` / `easeOutExpo` S-curves) for
   still/PIL/ComfyUI plates—eliminating robotic constant-velocity linear zoompan.
2. Filmic 3-way color grading (`colorbalance` + micro-contrast `curves` + `unsharp`)
   presets (`obsidian_gold`, `cinema_teal_orange`, `clean_editorial`, `cyber_emerald`).
3. Seamless scene crossfades (`xfade`) with normalized timebases, frame-rounding safety
   margin (`+0.08s` tail buffer so voiceover never clips on the final frame), and short
   intro/outro fades that stay below black-frame QA warning thresholds.
4. Real-time acoustic sidechain ducking (`sidechaincompress`) layered over subtitle-timed
   gain envelopes + warm harmonic ambient pad BGM synthesis.
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Any, Callable, Sequence

CAMERA_MOVE_PRESETS: tuple[str, ...] = (
    "slow_zoom_in",
    "pan_right",
    "slow_zoom_out",
    "pan_left",
)

_ARCHETYPE_LABELS: dict[str, str] = {
    "hero_monolith": "FOCUS",
    "data_telemetry": "DATA",
    "versus_split": "VS",
    "process_blueprint": "FLOW",
    "manifesto_seal": "SEAL",
}

_ARCH_CACHE: tuple[Callable[..., str], Callable[..., None]] | bool | None = None


def _load_archetype_fns() -> tuple[Callable[..., str], Callable[..., None]] | None:
    """Lazily load and cache visual archetype functions once per process."""
    global _ARCH_CACHE
    if _ARCH_CACHE is False:
        return None
    if _ARCH_CACHE is None:
        try:
            from muse.video_visual_archetypes import (
                render_archetype_graphic_overlay,
                select_scene_archetype,
            )

            _ARCH_CACHE = (select_scene_archetype, render_archetype_graphic_overlay)
        except Exception:
            _ARCH_CACHE = False
            return None
    return _ARCH_CACHE  # type: ignore[return-value]


_CJK_WRAPPER_CACHE: Callable[..., list[str]] | None = None


def _load_cjk_wrapper() -> Callable[..., list[str]]:
    """Lazily load and cache `split_cjk_balanced_lines` once per process."""
    global _CJK_WRAPPER_CACHE
    if _CJK_WRAPPER_CACHE is None:
        from muse.video_hyperfusion_engine import split_cjk_balanced_lines

        _CJK_WRAPPER_CACHE = split_cjk_balanced_lines
    return _CJK_WRAPPER_CACHE



def _wrap_text_to_pixel_width(
    draw: Any,
    text: str,
    font: Any,
    max_width_px: int,
    max_lines: int = 4,
) -> list[str]:
    """Wrap CJK/mixed text strictly by rendered pixel width so lines never overflow a card."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return []
    lines: list[str] = []
    cur = ""
    for ch in clean:
        cand = cur + ch
        if draw.textlength(cand, font=font) > max_width_px and cur:
            lines.append(cur)
            cur = ch.lstrip()
            if len(lines) >= max_lines:
                break
        else:
            cur = cand
    if cur and len(lines) < max_lines:
        lines.append(cur)
    elif cur and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width_px:
            last = last[:-1]
        lines[-1] = last + "…" if last else lines[-1]
    return lines


def _archetype_reserved_bottom_px(chosen_arch: str | None, span_h: int) -> int:
    """Single source of truth for footer clearance reserved for each visual archetype."""
    if chosen_arch == "data_telemetry":
        return min(180, max(124, int(span_h * 0.46))) + 42
    if chosen_arch == "versus_split":
        return min(68, max(48, int(span_h * 0.24))) + 28
    if chosen_arch == "process_blueprint":
        return 104
    if chosen_arch == "manifesto_seal":
        return max(30, min(48, span_h // 5)) * 2 + 26
    return 36


CAMERA_EASING_MODES: tuple[str, ...] = (
    "auto",
    "ease_in_out_cubic",
    "ease_out_expo",
    "ease_out_cubic",
    "ease_in_out_sine",
    "linear",
)

COLOR_GRADE_PRESETS: dict[str, str] = {
    "obsidian_gold": (
        "colorbalance=rs=-0.025:gs=-0.015:bs=0.035:rm=0.018:gm=0.008:bm=-0.015:rh=0.030:gh=0.016:bh=-0.025,"
        "eq=contrast=1.04:saturation=1.05:gamma=0.99"
    ),
    "cinema_teal_orange": (
        "colorbalance=rs=-0.045:gs=0.010:bs=0.055:rm=0.020:gm=0.005:bm=-0.020:rh=0.045:gh=0.015:bh=-0.035,"
        "eq=contrast=1.06:saturation=1.08:gamma=0.98"
    ),
    "clean_editorial": (
        "colorbalance=rs=-0.010:gs=-0.005:bs=0.015:rh=0.015:gh=0.010:bh=-0.010,"
        "eq=contrast=1.03:saturation=1.03"
    ),
    "cyber_emerald": (
        "colorbalance=rs=-0.035:gs=0.025:bs=0.030:rm=-0.010:gm=0.022:bm=0.010:rh=0.010:gh=0.035:bh=0.020,"
        "eq=contrast=1.05:saturation=1.07"
    ),
    "hk_neon_cinema": (
        "colorbalance=rs=-0.030:gs=0.018:bs=0.042:rm=0.025:gm=-0.008:bm=0.012:rh=0.048:gh=0.012:bh=-0.028,"
        "eq=contrast=1.07:saturation=1.10:gamma=0.97"
    ),
    "vermilion_ink": (
        "colorbalance=rs=-0.020:gs=-0.020:bs=0.025:rm=0.028:gm=0.006:bm=-0.018:rh=0.038:gh=0.018:bh=-0.020,"
        "eq=contrast=1.06:saturation=1.04:gamma=0.98"
    ),
    "midnight_slate": (
        "colorbalance=rs=-0.020:gs=-0.010:bs=0.040:rm=-0.006:gm=0.002:bm=0.014:rh=0.012:gh=0.012:bh=0.016,"
        "eq=contrast=1.05:saturation=0.94:gamma=0.99"
    ),
    "shanhai_kunlun": (
        "colorbalance=rs=-0.032:gs=0.036:bs=0.024:rm=-0.012:gm=0.026:bm=0.010:rh=0.042:gh=0.028:bh=-0.022,"
        "eq=contrast=1.07:saturation=1.08:gamma=0.98"
    ),
    "wuxia_ink_blade": (
        "colorbalance=rs=-0.026:gs=-0.018:bs=0.028:rm=-0.010:gm=-0.006:bm=0.008:rh=0.036:gh=0.006:bh=-0.018,"
        "eq=contrast=1.12:saturation=0.84:gamma=0.96"
    ),
    "xianxia_jade_sword": (
        "colorbalance=rs=-0.028:gs=0.032:bs=0.042:rm=-0.008:gm=0.022:bm=0.026:rh=0.046:gh=0.036:bh=-0.010,"
        "eq=contrast=1.08:saturation=1.12:gamma=0.97"
    ),
}

_CAMERA_MOVE_ALIASES: dict[str, str] = {
    "zoom_in": "slow_zoom_in",
    "zoom_out": "slow_zoom_out",
    "drift_up": "drift_up",
    "dolly_push": "dolly_push",
}

XFADE_TRANSITIONS: tuple[str, ...] = (
    "fade",
    "smoothleft",
    "dissolve",
    "smoothright",
)

CINEMA_XFADE_TRANSITIONS: tuple[str, ...] = (
    "dissolve",
    "fade",
)

BGM_AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"})


def pick_camera_move(
    scene_index: int,
    requested: str | None = None,
    *,
    prev_move: str | None = None,
) -> str:
    """Select a deterministic camera move preset, honoring overrides and avoiding adjacent repeats."""
    if requested:
        clean = str(requested).strip().lower()
        if clean in CAMERA_MOVE_PRESETS:
            pick = clean
        elif clean in _CAMERA_MOVE_ALIASES:
            pick = _CAMERA_MOVE_ALIASES[clean]
        else:
            pick = ""
        if pick:
            if not prev_move or pick != prev_move:
                return pick
    idx = max(0, int(scene_index) - 1)
    candidate = CAMERA_MOVE_PRESETS[idx % len(CAMERA_MOVE_PRESETS)]
    if prev_move and candidate == prev_move:
        candidate = CAMERA_MOVE_PRESETS[(idx + 1) % len(CAMERA_MOVE_PRESETS)]
    return candidate


def pick_camera_easing(
    scene_index: int,
    total_scenes: int = 3,
    requested: str | None = None,
) -> str:
    """Select a rhythm-aware non-linear camera easing curve for each scene role.

    - Opening hook (`scene_index == 1`): `ease_out_expo` for immediate visual energy from frame 1
      (also preventing `freezedetect` false positives caused by near-zero initial cubic velocity).
    - Closing scene (`scene_index >= total_scenes` when `total_scenes >= 2`): `ease_out_cubic`
      for a graceful, resolving settle.
    - Middle core scenes: `ease_in_out_sine` for smooth cinema breathing motion.
    """
    if requested:
        clean = str(requested).strip().lower()
        if clean in CAMERA_EASING_MODES and clean != "auto":
            return clean
    idx = max(1, int(scene_index))
    total = max(1, int(total_scenes))
    if idx == 1:
        return "ease_out_expo"
    if total >= 2 and idx >= total:
        return "ease_out_cubic"
    return "ease_in_out_sine"


def build_eased_progress_expr(frames: int, easing: str = "ease_in_out_cubic") -> str:
    """Build an FFmpeg-safe normalized progress expression `p(on) in [0, 1]` with smooth acceleration.

    Clean-room translation of Editly (`easings.ts`) & Manim (`rate_functions.smooth`) curves into
    FFmpeg's `libavutil/eval` expression syntax (avoiding commas inside single expressions or
    escaping them only inside outer single-quoted filter args).
    """
    denom = max(1, int(frames))
    u = f"(on/{denom})"
    if easing == "linear":
        return f"min(1,max(0,{u}))"
    if easing == "ease_out_expo":
        # Blend 18% gentle cinema drift so tail frames glide smoothly into xfade without stalling
        return f"if(gte(on,{denom}),1,0.82*(1-pow(2,-8*{u}))+0.18*{u})"
    if easing == "ease_out_cubic":
        return f"0.80*(1-pow(1-min(1,max(0,{u})),3))+0.20*min(1,max(0,{u}))"
    if easing == "ease_in_out_sine":
        return f"(1-cos(PI*min(1,max(0,{u}))))/2"
    # Default: ease_in_out_cubic S-curve: 4*u^3 for u < 0.5 else 1 - (-2*u + 2)^3 / 2
    return f"if(lt({u},0.5),4*{u}*{u}*{u},1-pow(-2*{u}+2,3)/2)"


_CINEMA_STYLE_BUNDLES: dict[str, dict[str, str]] = {
    "obsidian_gold": {"subtitle_style": "editorial", "transition_style": "cinema", "bgm_style": "cinema_warm"},
    "midnight_slate": {"subtitle_style": "editorial", "transition_style": "auto", "bgm_style": "classic"},
    "clean_editorial": {"subtitle_style": "editorial", "transition_style": "auto", "bgm_style": "classic"},
    "cinema_teal_orange": {"subtitle_style": "karaoke", "transition_style": "cinema", "bgm_style": "cinema_warm"},
    "hk_neon_cinema": {"subtitle_style": "karaoke", "transition_style": "cinema", "bgm_style": "cinema_warm"},
    "cyber_emerald": {"subtitle_style": "karaoke", "transition_style": "auto", "bgm_style": "classic"},
    "vermilion_ink": {"subtitle_style": "editorial", "transition_style": "cinema", "bgm_style": "cinema_warm"},
    "shanhai_kunlun": {"subtitle_style": "editorial", "transition_style": "cinema", "bgm_style": "cinema_warm"},
    "wuxia_ink_blade": {"subtitle_style": "editorial", "transition_style": "cinema", "bgm_style": "classic"},
    "xianxia_jade_sword": {"subtitle_style": "karaoke", "transition_style": "cinema", "bgm_style": "cinema_warm"},
}


def resolve_cinema_style_bundle(color_grade: str | None = "obsidian_gold") -> dict[str, str]:
    """Return harmonious subtitle/transition/BGM defaults paired with a color grade preset."""
    key = str(color_grade or "obsidian_gold").strip().lower()
    return dict(_CINEMA_STYLE_BUNDLES.get(key, _CINEMA_STYLE_BUNDLES["obsidian_gold"]))


def build_color_grade_vf(color_grade: str | None = "obsidian_gold") -> str:
    """Resolve a deterministic filmic 3-way color grade filter string (or empty string if 'none')."""
    if not color_grade or str(color_grade).strip().lower() in {"none", "off", "raw"}:
        return ""
    key = str(color_grade).strip().lower()
    return COLOR_GRADE_PRESETS.get(key, COLOR_GRADE_PRESETS["obsidian_gold"])


def compute_cpu_thread_budget(max_threads: int | None = None) -> int:
    """Compute the strict CPU thread ceiling reserving at least 50% of host logical cores.

    Honors Muse's resource-aware parallelism charter: never exceed half of observed
    logical cores (minimum 1).
    """
    cpu_total = os.cpu_count() or 2
    half_budget = max(1, cpu_total // 2)
    if max_threads is not None:
        return max(1, min(half_budget, int(max_threads)))
    return half_budget


def allocate_ffmpeg_threads(worker_count: int, cpu_budget: int | None = None) -> int:
    """Allocate per-FFmpeg-process ``-threads`` so ``worker_count * threads <= cpu_budget``."""
    budget = compute_cpu_thread_budget() if cpu_budget is None else max(1, int(cpu_budget))
    workers = max(1, int(worker_count))
    return max(1, budget // workers)


def compute_bounded_scene_workers(scene_count: int, max_workers: int | None = None) -> int:
    """Compute a resource-aware bounded worker count for parallel CPU scene encoding.

    Follows Muse's resource-aware parallelism charter and MoneyPrinterTurbo's bounded
    clip concurrency: reserves at least 50% of host CPU headroom and caps default
    concurrency at 4.
    """
    n_scenes = max(1, int(scene_count))
    if n_scenes <= 1:
        return 1
    cpu_budget = compute_cpu_thread_budget()
    if max_workers is not None:
        return max(1, min(n_scenes, 8, cpu_budget, int(max_workers)))
    safe_parallel = max(1, min(4, cpu_budget))
    return min(n_scenes, safe_parallel)


def build_still_motion_vf(
    width: int,
    height: int,
    fps: int,
    frames: int,
    camera_move: str = "slow_zoom_in",
    *,
    easing: str = "ease_in_out_cubic",
    color_grade: str | None = None,
) -> str:
    """Build a bounded FFmpeg zoompan filter string with smooth non-linear eased motion.

    Upsamples 1.65x via Lanczos prior to `zoompan` to suppress sub-pixel integer jitter,
    and drives zoom/pan along a smooth S-curve (`ease_in_out_cubic` by default).
    """
    w = max(64, int(width))
    h = max(64, int(height))
    # 1.65x Lanczos supersampling suppresses integer zoompan coordinate stair-stepping jitter
    rw = int(round(w * 1.65))
    rh = int(round(h * 1.65))
    pre_w = rw + (rw & 1)
    pre_h = rh + (rh & 1)
    rate = max(1, int(fps))
    total_frames = max(1, int(frames))
    norm_move = _CAMERA_MOVE_ALIASES.get(str(camera_move).strip().lower(), camera_move)
    move = norm_move if norm_move in (*CAMERA_MOVE_PRESETS, "drift_up", "dolly_push") else "slow_zoom_in"
    prog = build_eased_progress_expr(total_frames, easing=easing)

    if move == "slow_zoom_out":
        zp = (
            f"zoompan=z='max(1.0,1.12-0.10*({prog}))':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={rate}"
        )
    elif move == "pan_right":
        # Subtle Ken Burns dolly-pan (gentle 1.06 -> 1.10 drift) avoids flat 2D slideshow panning
        zp = (
            f"zoompan=z='1.06+0.04*({prog})':d={total_frames}:"
            f"x='(iw-iw/zoom)*({prog})':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={rate}"
        )
    elif move == "pan_left":
        zp = (
            f"zoompan=z='1.06+0.04*({prog})':d={total_frames}:"
            f"x='(iw-iw/zoom)*(1-({prog}))':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={rate}"
        )
    elif move == "drift_up":
        zp = (
            f"zoompan=z='1.07+0.04*({prog})':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-({prog}))':s={w}x{h}:fps={rate}"
        )
    elif move == "dolly_push":
        zp = (
            f"zoompan=z='min(1.16,1.0+0.14*({prog}))':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih*0.46-(ih/zoom*0.46)':s={w}x{h}:fps={rate}"
        )
    else:
        zp = (
            f"zoompan=z='min(1.12,1.0+0.10*({prog}))':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={rate}"
        )

    grade = build_color_grade_vf(color_grade)
    # Explicit BT.709 matrix & TV range right before format=yuv420p guarantees RGB plates
    # match BT709_COLOR_TAGS instead of silently converting via FFmpeg's default BT.601 matrix.
    chain = [
        f"scale={pre_w}:{pre_h}:flags=lanczos",
        zp,
        "unsharp=3:3:0.25:3:3:0.12",
    ]
    if grade:
        chain.append(grade)
    # Subtle luma-only temporal micro-dither suppresses 8-bit yuv420p dark gradient banding
    chain.append("noise=c0s=2:c0f=t")
    chain.append("scale=out_color_matrix=bt709:out_range=tv")
    chain.append("format=yuv420p")
    return ",".join(chain)


def build_wan_enhance_vf(
    width: int,
    height: int,
    fps: int,
    *,
    color_grade: str | None = "obsidian_gold",
) -> str:
    """Build upscale + detail sharpen + filmic 3-way color grade filter for Wan 2.1 / LTX AI shots."""
    w = max(64, int(width))
    h = max(64, int(height))
    rate = max(1, int(fps))
    grade = build_color_grade_vf(color_grade) or "eq=contrast=1.04:saturation=1.06"
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w}:{h},"
        f"unsharp=5:5:0.45:3:3:0.25,"
        f"{grade},"
        f"scale=out_color_matrix=bt709:out_range=tv,"
        f"fps={rate},format=yuv420p"
    )


def build_hybrid_ducking_audio_filter(
    *,
    bgm_tone_filter: str,
    bgm_vol_expr: str,
    enable_sidechain: bool = True,
    cinema_voice_polish: bool = False,
    expressive_energy: bool = False,
    tail_pad_seconds: float = 0.0,
) -> str:
    """Build a broadcast-grade dual-stage voiceover + BGM mastering filter_complex.

    Combines:
    1. Voice restoration & presence chain: 48 kHz stereo -> 85 Hz rumble highpass -> FFT denoise
       (breath-safe ``nf=-40`` when ``expressive_energy=True``) ->
       broadcast vocal EQ (-1.8 dB @ 300 Hz de-mud, +2.2 dB @ 3.2 kHz presence, +1.4 dB @ 8.5 kHz air)
       -> optional cinema chest warmth (+1.2 dB @ 180 Hz) & de-ess (-1.6 dB @ 6.6 kHz)
       -> optional expressive vocal energy (+1.0 dB @ 135 Hz chest body, +1.4 dB @ 4.6 kHz
       projection, warm ``asoftclip=type=tanh:threshold=0.90`` harmonic sheen, lively dynamic range)
       -> gentle dynamics leveling -> EBU R128 pre-level.
    2. BGM spectral vocal-pocket carving (-3.5 dB @ 2.2 kHz, Q=0.9) + subtitle-timed gain envelope.
    3. Fast-onset, smooth-release real-time acoustic sidechain ducking (`sidechaincompress`) keyed
       off the voice waveform so first syllables stay crisp and BGM breathes without pumping.
    4. Final EBU R128 master normalization (`I=-16 LUFS, TP=-1.5 dBFS`).
    """
    polish_eq = (
        "equalizer=f=180:t=q:w=1.1:g=1.2,equalizer=f=2800:t=q:w=1.8:g=-1.2,equalizer=f=6600:t=q:w=2.0:g=-1.6,"
        if cinema_voice_polish
        else ""
    )
    denoise_filter = "afftdn=nf=-40," if expressive_energy else "afftdn=nf=-25,"
    energy_eq = (
        "equalizer=f=135:t=q:w=1.0:g=1.0,equalizer=f=4600:t=q:w=1.5:g=1.4,"
        if expressive_energy
        else ""
    )
    warm_clip = "asoftclip=type=tanh:threshold=0.90," if expressive_energy else ""
    comp_filter = (
        "acompressor=threshold=-14dB:ratio=1.5:attack=22:release=140:makeup=1.1,"
        if expressive_energy
        else "acompressor=threshold=-20dB:ratio=2.4:attack=12:release=140:makeup=1.5,"
    )
    vox_lra = 15 if expressive_energy else 11
    out_lra = 15 if expressive_energy else 11
    tail_pad = max(0.0, min(2.0, float(tail_pad_seconds)))
    apad_expr = f",apad=pad_dur={tail_pad:.3f}" if tail_pad > 0.0 else ""
    vox_chain = (
        f"[0:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=85,{denoise_filter}"
        f"{polish_eq}{energy_eq}"
        "equalizer=f=300:t=q:w=1.2:g=-1.8,equalizer=f=3200:t=q:w=1.4:g=2.2,treble=g=1.4:f=8500,"
        f"{warm_clip}{comp_filter}"
        f"alimiter=limit=0.89:attack=5:release=50{apad_expr}"
    )
    bgm_pocket = "equalizer=f=2200:t=q:w=0.9:g=-3.5,"
    if enable_sidechain:
        return (
            f"{vox_chain},asplit=2[vox_main][vox_key];"
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,{bgm_tone_filter}{bgm_pocket}"
            f"volume='{bgm_vol_expr}':eval=frame,afade=t=in:st=0:d=0.5[bgm_env];"
            "[bgm_env][vox_key]sidechaincompress=threshold=0.025:ratio=5.5:attack=15:release=380:knee=4:makeup=1[bgm_ducked];"
            "[vox_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=1:normalize=0,"
            f"loudnorm=I=-16:TP=-1.5:LRA={out_lra}[out]"
        )
    return (
        f"{vox_chain}[vox];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,{bgm_tone_filter}{bgm_pocket}"
        f"volume='{bgm_vol_expr}':eval=frame,afade=t=in:st=0:d=0.5[bgm];"
        "[vox][bgm]amix=inputs=2:duration=first:dropout_transition=1:normalize=0,"
        f"loudnorm=I=-16:TP=-1.5:LRA={out_lra}[out]"
    )


def compute_scene_render_durations(
    segment_durations: Sequence[float],
    *,
    transition_seconds: float = 0.35,
) -> tuple[list[float], list[float]]:
    """Compute per-scene render durations padded for xfade overlaps so total length stays aligned.

    Returns ``(render_durations, boundary_transitions)`` where ``len(boundary_transitions) == max(0, N - 1)``.
    """
    base = [max(1.0, float(d)) for d in segment_durations]
    n = len(base)
    if n <= 1:
        return base, []

    t_req = max(0.0, min(1.0, float(transition_seconds)))
    transitions: list[float] = []
    for idx in range(n - 1):
        max_safe = min(base[idx], base[idx + 1]) * 0.25
        transitions.append(round(min(t_req, max_safe), 3))

    render_durations = list(base)
    for idx, t_dur in enumerate(transitions):
        if t_dur > 0:
            render_durations[idx] = round(render_durations[idx] + t_dur, 3)
    return render_durations, transitions


def build_xfade_filter_complex(
    render_durations: Sequence[float],
    boundary_transitions: Sequence[float],
    *,
    fps: int = 24,
    transition_style: str = "auto",
    fade_in_seconds: float = 0.20,
    fade_out_seconds: float = 0.25,
    ass_filter_expr: str | None = None,
    transition_names: Sequence[str] | None = None,
) -> tuple[str, str, float]:
    """Build an FFmpeg filter_complex string chaining normalized inputs via xfade + intro/outro fade.

    When ``ass_filter_expr`` (e.g. ``ass='path/to/subtitles.ass'``) is supplied, it is fused
    into the final output pad so xfade + fade + ASS subtitle burn-in execute in a single pass.

    Returns ``(filter_complex, output_pad_label, expected_total_duration)``.
    """
    durations = [max(0.5, float(d)) for d in render_durations]
    if not durations:
        raise ValueError("render_durations must not be empty")
    rate = max(1, int(fps))
    n = len(durations)

    parts: list[str] = []
    for idx in range(n):
        parts.append(f"[{idx}:v]settb=AVTB,fps={rate},format=yuv420p[v{idx}]")

    if n == 1:
        total_out = durations[0]
        prev = "v0"
    else:
        if len(boundary_transitions) != n - 1:
            raise ValueError("boundary_transitions length must equal len(render_durations) - 1")
        prev = "v0"
        timeline = durations[0]
        style_key = str(transition_style or "").strip().lower()
        explicit_trans = style_key if style_key in XFADE_TRANSITIONS else None
        trans_pool = CINEMA_XFADE_TRANSITIONS if style_key == "cinema" else XFADE_TRANSITIONS
        pool_len = len(trans_pool)
        for idx in range(1, n):
            t_dur = max(0.05, min(float(boundary_transitions[idx - 1]), min(timeline, durations[idx]) * 0.45))
            offset = max(0.0, round(timeline - t_dur, 3))
            planned_trans = None
            if transition_names is not None and (idx - 1) < len(transition_names):
                cand = str(transition_names[idx - 1] or "").strip().lower()
                if cand in XFADE_TRANSITIONS:
                    planned_trans = cand
            trans_name = planned_trans or explicit_trans or trans_pool[(idx - 1) % pool_len]
            out_label = f"xf{idx}"
            parts.append(
                f"[{prev}][v{idx}]xfade=transition={trans_name}:duration={t_dur:.3f}:offset={offset:.3f}[{out_label}]"
            )
            prev = out_label
            timeline = round(offset + durations[idx], 3)
        total_out = timeline

    fin = max(0.0, min(0.4, float(fade_in_seconds)))
    fout = max(0.0, min(0.4, float(fade_out_seconds)))
    tail_filters: list[str] = []
    if total_out >= 1.5 and (fin > 0 or fout > 0):
        if fin > 0:
            tail_filters.append(f"fade=t=in:st=0:d={fin:.3f}")
        if fout > 0:
            fade_start = max(0.0, round(total_out - fout, 3))
            tail_filters.append(f"fade=t=out:st={fade_start:.3f}:d={fout:.3f}")
    if ass_filter_expr:
        tail_filters.append(str(ass_filter_expr).strip())
    # Explicitly stamp BT.709 VUI params before format=yuv420p so xfade outputs never drop
    # color_primaries / color_transfer to null, while preserving VAAPI hwupload string replacement.
    tail_filters.append("setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv")
    tail_filters.append("format=yuv420p")
    parts.append(f"[{prev}]{','.join(tail_filters)}[vout]")
    return ";".join(parts), "[vout]", total_out



def adapt_filter_for_vaapi_zero_copy(filter_expr: str, *, out_label: str = "") -> str:
    """Adapt a software FFmpeg video filter string for zero-redundant-copy VAAPI upload.

    Replaces ``format=yuv420p`` directly with ``format=nv12`` (avoiding a wasted
    ``yuv420p -> nv12`` software swscale pass before GPU upload) while preserving
    BT.709 ``setparams`` metadata and appending ``hwupload`` exactly once before
    ``out_label`` (or at the end of the chain).
    """
    expr = str(filter_expr or "").strip()
    if not expr:
        return "format=nv12,hwupload" + out_label

    if out_label and expr.endswith(out_label):
        body = expr[: -len(out_label)]
        suffix = out_label
    else:
        body = expr
        suffix = ""

    # Replace tail format=yuv420p directly with format=nv12 so CPU doesn't convert twice.
    if body.endswith("format=yuv420p"):
        body = body[: -len("format=yuv420p")] + "format=nv12"
    elif "format=yuv420p" in body and "hwupload" not in body:
        # Only convert the last format=yuv420p right before upload so xfade inputs stay uniform.
        head, tail = body.rsplit("format=yuv420p", 1)
        body = f"{head}format=nv12{tail}"

    if "hwupload" not in body:
        if "format=nv12" in body.split(",")[-1]:
            body = f"{body},hwupload"
        elif "format=nv12" in body.rsplit(",", 2)[-1]:
            body = f"{body},hwupload"
        else:
            body = f"{body},format=nv12,hwupload"

    return f"{body}{suffix}"


def resolve_bgm_source(workspace: Path, bgm_path: str | Path | None = None) -> tuple[Path | None, str]:
    """Resolve an optional local BGM audio file from explicit path or ``data/bgm/``."""
    if bgm_path is not None:
        candidate = Path(bgm_path).expanduser()
        if candidate.is_file() and candidate.suffix.casefold() in BGM_AUDIO_EXTENSIONS:
            return candidate.resolve(), "custom_file"
    bgm_dir = Path(workspace).resolve() / "data" / "bgm"
    if bgm_dir.is_dir():
        candidates = sorted(
            (
                item
                for item in bgm_dir.iterdir()
                if item.is_file() and item.suffix.casefold() in BGM_AUDIO_EXTENSIONS
            ),
            key=lambda p: p.name.casefold(),
        )
        if candidates:
            return candidates[0].resolve(), "workspace_bgm"
    return None, "warm_ambient_pad"


_AMBIENT_BGM_CINEMA_WARM_PREFIX = (
    "aevalsrc="
    "(0.14*sin(2*PI*55*t)+0.22*sin(2*PI*110*t)+0.17*sin(2*PI*164.81*t)"
    "+0.12*sin(2*PI*220*t)*(0.65+0.35*sin(2*PI*0.07*t))"
    "+0.08*sin(2*PI*246.94*t)*(0.55+0.45*cos(2*PI*0.09*t))"
    "+0.05*sin(2*PI*329.63*t)*(0.50+0.50*sin(2*PI*0.05*t)))"
    "*(0.20+0.05*sin(2*PI*0.11*t))"
    "|"
    "(0.14*sin(2*PI*55.08*t)+0.22*sin(2*PI*110.18*t)+0.17*sin(2*PI*165.11*t)"
    "+0.12*sin(2*PI*220.28*t)*(0.65+0.35*cos(2*PI*0.07*t))"
    "+0.08*sin(2*PI*247.24*t)*(0.55+0.45*sin(2*PI*0.09*t))"
    "+0.05*sin(2*PI*329.96*t)*(0.50+0.50*cos(2*PI*0.05*t)))"
    "*(0.20+0.05*cos(2*PI*0.11*t))"
    ":c=stereo:s=48000:d="
)
_AMBIENT_BGM_CLASSIC_PREFIX = (
    "aevalsrc="
    "(0.14*sin(2*PI*55*t)*(0.72+0.28*sin(2*PI*0.5*t))"
    "+0.20*sin(2*PI*110*t)+0.16*sin(2*PI*164.81*t)+0.13*sin(2*PI*220*t)"
    "+0.09*sin(2*PI*246.94*t)+0.07*sin(2*PI*329.63*t)"
    "+0.05*sin(2*PI*392.00*t)*(0.5+0.5*sin(2*PI*0.08*t)))"
    "*(0.18+0.05*sin(2*PI*0.125*t))"
    "|"
    "(0.14*sin(2*PI*55.06*t)*(0.72+0.28*sin(2*PI*0.5*t))"
    "+0.20*sin(2*PI*110.22*t)+0.16*sin(2*PI*165.16*t)+0.13*sin(2*PI*220.35*t)"
    "+0.09*sin(2*PI*247.30*t)+0.07*sin(2*PI*330.05*t)"
    "+0.05*sin(2*PI*392.42*t)*(0.5+0.5*cos(2*PI*0.08*t)))"
    "*(0.18+0.05*cos(2*PI*0.125*t))"
    ":c=stereo:s=48000:d="
)


def build_ambient_bgm_lavfi(duration_seconds: float, *, style: str = "classic") -> str:
    """Synthesize a wide stereo, slow-breathing Aadd9 harmonic ambient pad around centered vocals."""
    raw_dur = float(duration_seconds)
    dur = max(1.0, raw_dur) if math.isfinite(raw_dur) else 5.0
    prefix = (
        _AMBIENT_BGM_CINEMA_WARM_PREFIX
        if str(style or "classic").strip().lower() == "cinema_warm"
        else _AMBIENT_BGM_CLASSIC_PREFIX
    )
    return f"{prefix}{dur:.2f}"


_HIGHLIGHT_TOKEN_RE = re.compile(
    r"(「[^」]{1,18}」|“[^”]{1,18}”|【[^】]{1,18}】|\d+(?:\.\d+)?(?:%|秒|分钟|小时|倍|帧|kHz|Hz|dB|LUFS|fps|px|GB)?)"
)


def _draw_highlighted_line(
    draw: Any,
    xy: tuple[int, int],
    line: str,
    font: Any,
    base_fill: tuple[int, int, int, int],
    accent_fill: tuple[int, int, int, int],
) -> None:
    """Draw one line of text with automatic accent highlighting on numbers and quoted terms."""
    x, y = xy
    pos = 0
    for match in _HIGHLIGHT_TOKEN_RE.finditer(line):
        if match.start() > pos:
            plain = line[pos : match.start()]
            draw.text((x, y), plain, fill=base_fill, font=font)
            x += int(round(draw.textlength(plain, font=font)))
        tok = match.group(0)
        draw.text((x, y), tok, fill=accent_fill, font=font)
        x += int(round(draw.textlength(tok, font=font)))
        pos = match.end()
    if pos < len(line):
        draw.text((x, y), line[pos:], fill=base_fill, font=font)


from functools import lru_cache as _lru_cache


@_lru_cache(maxsize=8)
def _render_editorial_backdrop_cached(
    w: int,
    h: int,
    accent_rgb: tuple[int, int, int],
) -> Any:
    """Build and cache the studio obsidian backdrop (Fascon native radial+gradient + hairline grid + Fascon vignette)."""
    from PIL import Image, ImageDraw, ImageFilter

    short_side = min(w, h)
    # Tier 0 Fast Path: Compiled Rust `muse_native_dsp` single-pass dual-spotlight + grid + vignette
    try:
        from muse.native_dsp import render_editorial_backdrop_rgb_fast

        grid_step_native = max(44, int(short_side * 0.055))
        rust_rgb = render_editorial_backdrop_rgb_fast(
            w,
            h,
            accent_rgb,
            secondary_rgb=(56, 108, 178),
            grid_step=grid_step_native,
        )
        if rust_rgb is not None:
            return Image.frombytes("RGB", (w, h), rust_rgb).convert("RGBA")
    except Exception:
        pass

    # Fast path 2: Fascon Pillar 22b single-pass radial-glow + vertical gradient + Pillar 22a zero-copy vignette scrim
    try:
        import numpy as np
        from muse.fascon_core import render_radial_backdrop_rgb_fascon, scrim_blend_rgb_fascon

        glow_r = min(255, int(accent_rgb[0] * 0.22))
        glow_g = min(255, int(accent_rgb[1] * 0.22))
        glow_b = min(255, int(accent_rgb[2] * 0.22))
        rad = float(max(64, int(short_side * 0.72)))
        native_rgb = render_radial_backdrop_rgb_fascon(
            w,
            h,
            cx=float(w) * 0.86,
            cy=float(h) * 0.16,
            rx=rad,
            ry=rad,
            base_rgb=(10, 13, 20),
            grad_rgb=(12, 15, 22),
            glow_rgb=(glow_r, glow_g, glow_b),
        )
        if native_rgb is not None:
            # Subtle hairline editorial grid blended directly on the sparse grid lines (<2.5% pixels, zero RGBA temp buffer)
            grid_step = max(44, int(short_side * 0.055))
            if grid_step < h:
                rows_view = native_rgb[grid_step::grid_step, :, :].astype(np.uint16)
                native_rgb[grid_step::grid_step, :, :] = ((rows_view * 245 + 2550) >> 8).astype(np.uint8)
            if grid_step < w:
                cols_view = native_rgb[:, grid_step::grid_step, :].astype(np.uint16)
                native_rgb[:, grid_step::grid_step, :] = ((cols_view * 245 + 2550) >> 8).astype(np.uint8)

            # Soft top/bottom vignette via Fascon Pillar 22a row-alpha scrim blend
            vig_h = max(40, int(h * 0.10))
            row_alphas = np.zeros(h, dtype=np.uint8)
            if vig_h > 0:
                idx = np.arange(min(vig_h, h), dtype=np.float32)
                ramp = (58.0 * ((1.0 - idx / float(vig_h)) ** 2)).astype(np.uint8)
                row_alphas[: ramp.size] = ramp
                row_alphas[h - ramp.size :] = np.maximum(row_alphas[h - ramp.size :], ramp[::-1])
            scrimmed = scrim_blend_rgb_fascon(native_rgb, (4, 6, 12), row_alphas)
            if scrimmed is not None:
                return Image.frombuffer("RGB", (w, h), scrimmed, "raw", "RGB", 0, 1).convert("RGBA")
    except Exception:
        pass

    # Fallback: pure Pillow pipeline
    # 1. Smooth banding-free vertical studio gradient
    grad_strip = Image.new("RGB", (1, 256))
    grad_px = grad_strip.load()
    for y in range(256):
        ratio = y / 255.0
        warmth = math.exp(-((ratio - 0.28) ** 2) / 0.14)
        r = min(255, int(10 + ratio * 12 + accent_rgb[0] * 0.08 * warmth))
        g = min(255, int(13 + ratio * 15 + accent_rgb[1] * 0.08 * warmth))
        b = min(255, int(20 + ratio * 22 + accent_rgb[2] * 0.09 * warmth))
        grad_px[0, y] = (r, g, b)
    base_img = grad_strip.resize((w, h), Image.Resampling.BILINEAR).convert("RGBA")

    # 2. Atmospheric radial glows computed at 1/4 resolution (~16x faster GaussianBlur, visually identical)
    scale = 4
    gw, gh = max(64, w // scale), max(64, h // scale)
    g_short = min(gw, gh)
    glow_small = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_small)
    r1 = int(g_short * 0.62)
    cx1, cy1 = int(gw * 0.86), int(gh * 0.16)
    glow_draw.ellipse(
        [(cx1 - r1, cy1 - r1), (cx1 + r1, cy1 + r1)],
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 44),
    )
    r2 = int(g_short * 0.54)
    cx2, cy2 = int(gw * 0.14), int(gh * 0.84)
    glow_draw.ellipse(
        [(cx2 - r2, cy2 - r2), (cx2 + r2, cy2 + r2)],
        fill=(56, 98, 168, 30),
    )
    blur_r = max(6, int(round(max(24, int(short_side * 0.11)) / scale)))
    glow_layer = glow_small.filter(ImageFilter.GaussianBlur(radius=blur_r)).resize(
        (w, h), Image.Resampling.BILINEAR
    )
    base_img = Image.alpha_composite(base_img, glow_layer)

    # 3. Subtle hairline editorial grid + soft top/bottom vignette framing
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    grid_step = max(44, int(short_side * 0.055))
    grid_col = (255, 255, 255, 10)
    for gx in range(grid_step, w, grid_step):
        odraw.line([(gx, 0), (gx, h)], fill=grid_col, width=1)
    for gy in range(grid_step, h, grid_step):
        odraw.line([(0, gy), (w, gy)], fill=grid_col, width=1)
    vig_h = max(40, int(h * 0.10))
    vig_strip = Image.new("RGBA", (1, h), (0, 0, 0, 0))
    vpx = vig_strip.load()
    for i in range(vig_h):
        alpha = int(58 * ((1.0 - i / vig_h) ** 2))
        vpx[0, i] = (4, 6, 12, alpha)
        vpx[0, h - 1 - i] = (4, 6, 12, alpha)
    vig_layer = vig_strip.resize((w, h), Image.Resampling.NEAREST)
    base_img = Image.alpha_composite(base_img, overlay)
    return Image.alpha_composite(base_img, vig_layer)


def render_editorial_scene_plate(
    output_png: Path,
    *,
    width: int,
    height: int,
    scene_index: int,
    total_scenes: int,
    topic: str,
    scene_title: str,
    narration: str,
    accent_hex: str,
    font_picker: Callable[[int], Any],
    compact_for_ass: bool = False,
    scene_role: str | None = None,
    highlight_keywords: Sequence[str] | None = None,
    visual_archetype: str | None = None,
) -> Path:
    """Render an editorial dark-obsidian + warm-accent studio scene plate using PIL.

    Upgrades first-impression visual craft:
    - Smooth bilinear studio gradient + atmospheric radial spotlight + hairline grid + vignette.
    - Role-aware frosted glass header pill & large translucent magazine watermark index (`01`, `02`, ...).
    - CJK-balanced wrapped hero title (never clips on 9:16) with soft drop shadow & capsule accent bar.
    - Frosted glass content card with breathable line-height and automatic gold highlight on metrics/quotes.
    - ASS safe-zone coordination (`compact_for_ass=True` leaves the lower third open for karaoke captions).
    """
    from PIL import Image, ImageDraw

    split_cjk_balanced_lines = _load_cjk_wrapper()

    w, h = max(320, int(width)), max(320, int(height))
    short_side = min(w, h)
    is_portrait = h > w

    raw_hex = str(accent_hex or "#D4A359").strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw_hex):
        raw_hex = "D4A359"
    accent_rgb = tuple(int(raw_hex[i : i + 2], 16) for i in (0, 2, 4))
    accent_bright = tuple(min(255, int(c * 1.18 + 20)) for c in accent_rgb)

    base_img = _render_editorial_backdrop_cached(w, h, accent_rgb).copy()

    ui_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ui_layer)

    margin = int(w * (0.078 if is_portrait else 0.068))
    content_w = w - 2 * margin

    # Typography scaled off short_side so both 9:16 and 16:9 stay balanced
    font_watermark = font_picker(max(96, int(short_side * 0.25)))
    font_badge = font_picker(max(20, int(short_side * 0.026)))
    font_topic = font_picker(max(24, int(short_side * 0.030)))
    font_title = font_picker(max(44, int(short_side * (0.066 if is_portrait else 0.060))))
    font_eyebrow = font_picker(max(20, int(short_side * 0.024)))
    font_body = font_picker(max(28, int(short_side * (0.039 if is_portrait else 0.035))))

    # 4. Large translucent editorial watermark number in upper-right
    wm_text = f"{int(scene_index):02d}"
    wm_w = int(round(draw.textlength(wm_text, font=font_watermark)))
    draw.text(
        (w - margin - wm_w + int(short_side * 0.015), int(h * (0.045 if is_portrait else 0.03))),
        wm_text,
        fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 24),
        font=font_watermark,
    )

    # 5. Frosted glass role pill header
    role_label = scene_role
    if not role_label:
        if scene_index <= 1:
            role_label = "开篇破冰"
        elif total_scenes >= 2 and scene_index >= total_scenes:
            role_label = "总结收束"
        else:
            role_label = "核心拆解"
    badge_text = f"璇玑工坊  ·  {int(scene_index):02d}/{int(total_scenes):02d}  ·  {role_label}"
    badge_y = int(h * (0.068 if is_portrait else 0.075))
    badge_tw = int(round(draw.textlength(badge_text, font=font_badge)))
    pill_h = max(44, int(short_side * 0.048))
    pill_w = min(content_w, badge_tw + 58)
    draw.rounded_rectangle(
        [(margin, badge_y), (margin + pill_w, badge_y + pill_h)],
        radius=pill_h // 2,
        fill=(20, 26, 39, 185),
        outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 140),
        width=2,
    )
    dot_r = max(5, int(short_side * 0.006))
    dot_cx = margin + 22
    dot_cy = badge_y + pill_h // 2
    draw.ellipse([(dot_cx - dot_r, dot_cy - dot_r), (dot_cx + dot_r, dot_cy + dot_r)], fill=(*accent_bright, 255))
    draw.text(
        (margin + 38, badge_y + pill_h / 2),
        badge_text,
        fill=(232, 238, 248, 245),
        font=font_badge,
        anchor="lm",
    )

    # 6. Topic context eyebrow (balanced CJK wrap)
    topic_y = badge_y + pill_h + int(h * (0.032 if is_portrait else 0.042))
    topic_lines = split_cjk_balanced_lines(topic, max_units_per_line=17.5 if is_portrait else 32.0, max_lines=2)
    topic_step = max(34, int(short_side * 0.044))
    for i, tline in enumerate(topic_lines):
        draw.text((margin, topic_y + i * topic_step), tline, fill=(184, 196, 218, 230), font=font_topic)

    # 7. Hero Scene Title (CJK balanced wrap + soft drop shadow + capsule underline)
    title_y = int(h * (0.255 if is_portrait else 0.25))
    title_lines = split_cjk_balanced_lines(scene_title, max_units_per_line=10.5 if is_portrait else 20.0, max_lines=2)
    title_step = max(56, int(short_side * (0.088 if is_portrait else 0.078)))
    for i, hline in enumerate(title_lines):
        ly = title_y + i * title_step
        draw.text((margin, ly + 4), hline, fill=(4, 7, 14, 150), font=font_title)
        draw.text((margin, ly), hline, fill=(248, 250, 253, 255), font=font_title)

    accent_bar_y = title_y + len(title_lines) * title_step + int(short_side * 0.016)
    bar_len = int(content_w * (0.28 if is_portrait else 0.18))
    draw.rounded_rectangle(
        [(margin, accent_bar_y), (margin + bar_len, accent_bar_y + 8)],
        radius=4,
        fill=(*accent_bright, 255),
    )

    # 8. Frosted Glass Editorial Card (ASS-safe upper-mid focal layout when ASS captions are burned)
    if compact_for_ass:
        card_top = max(accent_bar_y + int(h * 0.032), int(h * (0.45 if is_portrait else 0.46)))
        card_bottom = int(h * (0.69 if is_portrait else 0.78))
        # When ASS subtitles are burned at the bottom, keep the card concise (max 2 lines)
        # so the viewer never faces two competing full copies of the same narration.
        max_card_lines = 2
        eyebrow_label = "核心看点  ·  KEY FOCUS"
    else:
        card_top = max(accent_bar_y + int(h * 0.036), int(h * (0.47 if is_portrait else 0.46)))
        card_bottom = int(h * (0.81 if is_portrait else 0.84))
        max_card_lines = 5 if is_portrait else 4
        eyebrow_label = "要点拆解  ·  INSIGHT"

    # Pre-select archetype via cached loader so we reserve exact non-overlapping footer space
    # and render ambient background geometry (hero_monolith reticle) behind the frosted card.
    chosen_arch: str | None = None
    _arch_renderer: Callable[..., None] | None = None
    _arch_fns = _load_archetype_fns()
    if _arch_fns is not None:
        _arch_selector, _arch_renderer = _arch_fns
        try:
            chosen_arch = _arch_selector(
                scene_index=scene_index,
                total_scenes=total_scenes,
                scene_title=scene_title,
                narration=narration,
                explicit_archetype=visual_archetype,
            )
        except Exception:
            chosen_arch = None

    card_left = margin - 8
    card_right = w - margin + 8
    span_h = max(0, card_bottom - card_top)
    reserved_bottom_px = _archetype_reserved_bottom_px(chosen_arch, span_h)

    # Render hero_monolith orbital reticle behind the card so it adds depth without colliding with text
    if chosen_arch == "hero_monolith" and _arch_renderer is not None:
        try:
            _arch_renderer(
                draw,
                archetype=chosen_arch,
                width=w,
                height=h,
                margin=margin,
                zone_top=max(int(h * 0.12), card_top - int(short_side * 0.16)),
                zone_bottom=card_bottom,
                accent_rgb=accent_rgb,
                accent_bright=accent_bright,
                topic=topic,
                scene_title=scene_title,
                narration=narration,
                highlight_keywords=highlight_keywords,
                font_small=font_eyebrow,
                font_metric=font_badge,
            )
        except Exception:
            pass

    draw.rounded_rectangle(
        [(card_left, card_top + 10), (card_right, card_bottom + 10)],
        radius=28,
        fill=(3, 5, 11, 120),
    )
    draw.rounded_rectangle(
        [(card_left, card_top), (card_right, card_bottom)],
        radius=28,
        fill=(14, 18, 28, 214),
        outline=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 132),
        width=2,
    )
    # Subtle top specular rim highlight for refined glass depth (Atelier style)
    draw.line(
        [(card_left + 32, card_top + 2), (card_right - 32, card_top + 2)],
        fill=(255, 246, 224, 62),
        width=2,
    )
    draw.rounded_rectangle(
        [(card_left + 20, card_top + 28), (card_left + 27, card_bottom - 28)],
        radius=4,
        fill=(*accent_bright, 240),
    )

    inner_x = card_left + 48
    eyebrow_y = card_top + 28
    draw.text((inner_x, eyebrow_y), eyebrow_label, fill=(*accent_bright, 235), font=font_eyebrow)
    arch_tag = _ARCHETYPE_LABELS.get(chosen_arch or "", "")
    if arch_tag:
        tag_w = int(round(draw.textlength(arch_tag, font=font_eyebrow))) + 22
        tag_h = max(24, int(short_side * 0.028))
        tag_x1 = card_right - 26
        tag_x0 = tag_x1 - tag_w
        tag_y0 = eyebrow_y - 2
        draw.rounded_rectangle(
            [(tag_x0, tag_y0), (tag_x1, tag_y0 + tag_h)],
            radius=tag_h // 2,
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 34),
            outline=(accent_bright[0], accent_bright[1], accent_bright[2], 135),
            width=1,
        )
        draw.text(
            ((tag_x0 + tag_x1) / 2, tag_y0 + tag_h / 2),
            arch_tag,
            fill=(*accent_bright, 235),
            font=font_eyebrow,
            anchor="mm",
        )

    body_units = 14.2 if is_portrait else 28.0
    body_max_px = max(120, int((card_right - 36) - inner_x))
    wrapped_body = _wrap_text_to_pixel_width(draw, narration, font_body, body_max_px, max_lines=max_card_lines)
    line_step = max(42, int(short_side * (0.058 if is_portrait else 0.052)))
    text_y = eyebrow_y + max(36, int(short_side * 0.046))

    # Optional keyword highlight badges (rendered above body text with font-metric vertical centering)
    clean_kws = [str(k).strip()[:16] for k in (highlight_keywords or []) if str(k).strip()][:4]
    if clean_kws:
        kw_x = inner_x
        kw_h = max(32, int(short_side * 0.036))
        for kw in clean_kws:
            kw_w = int(round(draw.textlength(kw, font=font_eyebrow))) + 28
            if kw_x + kw_w > card_right - 24:
                break
            draw.rounded_rectangle(
                [(kw_x, text_y), (kw_x + kw_w, text_y + kw_h)],
                radius=kw_h // 2,
                fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 46),
                outline=(accent_bright[0], accent_bright[1], accent_bright[2], 180),
                width=1,
            )
            draw.text(
                (kw_x + 14, text_y + kw_h / 2),
                kw,
                fill=(*accent_bright, 255),
                font=font_eyebrow,
                anchor="lm",
            )
            kw_x += kw_w + 10
        text_y += kw_h + max(14, int(short_side * 0.018))

    # Reserve exact bottom space for archetype infographic so body text never collides with charts/nodes
    text_max_y = card_bottom - reserved_bottom_px
    # On manifesto_seal the crest lives strictly in the bottom-right corner; full line fits above it
    if chosen_arch == "manifesto_seal":
        text_max_y = card_bottom - max(42, int(short_side * 0.055))
    body_right_margin = (card_right - max(90, min(140, span_h // 3))) if chosen_arch == "manifesto_seal" else card_right - 24
    for bline in wrapped_body[:max_card_lines]:
        if text_y + line_step > text_max_y:
            break
        if chosen_arch == "manifesto_seal" and text_y + line_step > card_bottom - reserved_bottom_px:
            # Trim overflow only on the line overlapping the bottom-right seal corner
            while bline and inner_x + draw.textlength(bline, font=font_body) > body_right_margin:
                bline = bline[:-1]
            if not bline:
                break
        _draw_highlighted_line(
            draw,
            (inner_x, text_y),
            bline,
            font_body,
            base_fill=(238, 243, 250, 248),
            accent_fill=(*accent_bright, 255),
        )
        text_y += line_step

    # 8b. Art-Directed Visual Archetype Overlay (foreground infographics safely inside reserved footer zone)
    if chosen_arch is not None and chosen_arch != "hero_monolith" and _arch_renderer is not None:
        try:
            _arch_renderer(
                draw,
                archetype=chosen_arch,
                width=w,
                height=h,
                margin=margin,
                zone_top=card_top,
                zone_bottom=card_bottom,
                accent_rgb=accent_rgb,
                accent_bright=accent_bright,
                topic=topic,
                scene_title=scene_title,
                narration=narration,
                highlight_keywords=highlight_keywords,
                font_small=font_eyebrow,
                font_metric=font_badge,
            )
        except Exception:
            pass

    # 9. Minimal segmented progress bar (clean safe-zone placement, no internal debug jargon)
    seg_count = max(1, int(total_scenes))
    bar_y = int(h * (0.942 if is_portrait else 0.925))
    gap = 12
    seg_w = max(16, (content_w - gap * (seg_count - 1)) // seg_count)
    for s_i in range(seg_count):
        sx0 = margin + s_i * (seg_w + gap)
        sx1 = sx0 + seg_w
        if s_i + 1 == scene_index:
            seg_fill = (*accent_bright, 255)
        elif s_i + 1 < scene_index:
            seg_fill = (accent_rgb[0], accent_rgb[1], accent_rgb[2], 145)
        else:
            seg_fill = (255, 255, 255, 38)
        draw.rounded_rectangle([(sx0, bar_y), (sx1, bar_y + 8)], radius=4, fill=seg_fill)

    final_img = Image.alpha_composite(base_img, ui_layer).convert("RGB")
    output_png.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(output_png, format="PNG")
    return output_png
