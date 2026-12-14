"""Zero-footage studio kinetic motion-graphic B-roll generator (Pillow + FFmpeg).

Synthesizes animated 1280x720 24fps themed editorial motion-graphic MP4 shots directly from a
creative pack's visual storyboard or key points, enabling 100% autonomous topic-to-video delivery
even when ComfyUI (:8188) is offline and no pre-recorded B-roll footage is supplied.
"""
from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any, Sequence

from PIL import Image, ImageDraw

from muse.creative_cover_studio import (
    COVER_THEMES,
    _find_cjk_font,
    _parse_hex_rgb,
    _resolve_ffmpeg,
    _wrap_headline_lines,
)
from muse.hashing import sha256_file as _sha256_file


def _render_kinetic_plate(
    *,
    beat_label: str,
    headline: str,
    subline: str,
    brand_tag: str,
    step_index: int,
    total_steps: int,
    output_png: Path,
    theme: str = "obsidian_gold",
    accent_hex: str | None = None,
    width: int = 1280,
    height: int = 720,
) -> Path:
    theme_key = str(theme or "obsidian_gold").strip().lower()
    cfg = COVER_THEMES.get(theme_key, COVER_THEMES["obsidian_gold"])
    accent = _parse_hex_rgb(str(accent_hex or cfg["accent_hex"]))
    br, bg, bb = cfg["bg_base"]
    lr, lg, lb = cfg["bg_lift"]

    # Diagonal-feel editorial gradient with subtle step-shifted highlight
    center_t = 0.25 + 0.5 * ((step_index - 1) / max(1, total_steps - 1))
    grad_strip = Image.new("RGB", (1, height))
    gpx = grad_strip.load()
    denom_h = max(1, height - 1)
    for y in range(height):
        t = y / denom_h
        w = max(0.0, 1.0 - abs(t - center_t) * 1.25)
        gpx[0, y] = (
            min(255, int(br + lr * 1.4 * w)),
            min(255, int(bg + lg * 1.4 * w)),
            min(255, int(bb + lb * 1.4 * w)),
        )
    img = grad_strip.resize((width, height), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)

    # Subtle architectural grid & corner accents
    dim = (max(24, accent[0] // 4), max(24, accent[1] // 4), max(24, accent[2] // 4))
    for gx in range(160, width, 160):
        draw.line([(gx, 48), (gx, height - 48)], fill=dim, width=1)
    for gy in range(144, height, 144):
        draw.line([(64, gy), (width - 64, gy)], fill=dim, width=1)

    # Outer editorial border
    draw.rectangle([48, 42, width - 48, height - 42], outline=(accent[0] // 2, accent[1] // 2, accent[2] // 2), width=2)

    # Decorative luminous geometric orb on the right third for visual depth during Ken Burns pan
    cx = int(width * (0.78 if step_index % 2 == 1 else 0.72))
    cy = int(height * (0.36 if step_index % 2 == 1 else 0.44))
    for radius, factor in ((190, 0.22), (130, 0.38), (72, 0.65)):
        ring_col = (
            min(255, int(br + accent[0] * factor)),
            min(255, int(bg + accent[1] * factor)),
            min(255, int(bb + accent[2] * factor)),
        )
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=ring_col, width=3)

    # Progress dots top-right
    font_small = _find_cjk_font(24)
    font_headline = _find_cjk_font(64)
    font_sub = _find_cjk_font(28)

    # Eyebrow brand + beat pill
    pill_text = f"{str(brand_tag or 'MUSE STUDIO').strip().upper()[:18]}  ·  {step_index:02d}/{total_steps:02d} {beat_label.upper()[:14]}"
    tb = draw.textbbox((0, 0), pill_text, font=font_small)
    pw, ph = tb[2] - tb[0], tb[3] - tb[1]
    px0, py0 = 96, 92
    draw.rounded_rectangle([px0, py0, px0 + pw + 34, py0 + ph + 18], radius=8, fill=accent)
    draw.text((px0 + 17, py0 + 8), pill_text, font=font_small, fill=cfg["pill_fg"])

    # Main kinetic card headline (centered vertically in upper-mid safe zone, clear of bottom subtitles!)
    lines = _wrap_headline_lines(headline, max_chars_per_line=14, max_lines=2)
    hy = 235
    step_y = 84
    bar_h = step_y * len(lines) - 10
    draw.rectangle([96, hy + 8, 108, hy + bar_h], fill=accent)
    for idx, line in enumerate(lines):
        ly = hy + idx * step_y
        draw.text((134, ly + 4), line, font=font_headline, fill=(8, 10, 14))
        draw.text((130, ly), line, font=font_headline, fill=(250, 247, 240))

    # Subline caption cue (still above lower-third burn-in subtitle zone!)
    if subline:
        clean_sub = str(subline).strip()[:36]
        sy = hy + bar_h + 28
        draw.text((132, sy + 2), clean_sub, font=font_sub, fill=(8, 10, 14))
        draw.text((130, sy), clean_sub, font=font_sub, fill=accent)

    # Subtle bottom progress bar above subtitle zone
    bar_y = 518
    bar_w = width - 192
    draw.rectangle([96, bar_y, 96 + bar_w, bar_y + 6], fill=dim)
    prog_w = int(bar_w * (step_index / max(1, total_steps)))
    draw.rectangle([96, bar_y, 96 + prog_w, bar_y + 6], fill=accent)

    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_png, format="PNG")
    return output_png


def synthesize_kinetic_motion_shots(
    *,
    topic: str,
    output_dir: str | Path,
    key_points: Sequence[str] = (),
    visual_storyboard: Sequence[dict[str, Any]] = (),
    brand_tag: str = "MUSE STUDIO",
    theme: str = "obsidian_gold",
    accent_hex: str | None = None,
    seconds_per_shot: float = 5.0,
    fps: int = 24,
    ffmpeg_path: str | None = None,
) -> dict[str, Any]:
    """Generate 3-5 animated 1280x720 kinetic motion-graphic MP4 shots locally via Pillow + FFmpeg."""
    ffmpeg = _resolve_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to synthesize kinetic motion shots")

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    beats: list[tuple[str, str, str]] = []
    if visual_storyboard:
        for idx, item in enumerate(visual_storyboard[:5], start=1):
            if not isinstance(item, dict):
                continue
            b_lbl = str(item.get("beat") or f"shot_{idx}")
            cue = str(item.get("visual_cue") or item.get("headline") or topic).strip()
            motion = str(item.get("camera_motion") or "slow_push_in")
            beats.append((b_lbl, cue, f"運鏡：{motion}"))
    if not beats:
        beats.append(("HOOK", topic, "三步拆解核心思路"))
        for idx, kp in enumerate([str(k).strip() for k in key_points if str(k).strip()][:3], start=1):
            beats.append((f"STEP {idx}", kp, topic[:26]))
        if len(beats) < 3:
            beats.append(("ACTION", "實操落地與覆核", "收藏即用工作流"))

    dur = max(2.5, min(10.0, float(seconds_per_shot)))
    out_fps = max(16, min(30, int(fps)))
    frames = max(40, int(round(dur * out_fps)))
    fade_out_st = max(0.4, round(dur - 0.35, 2))

    shots_meta: list[dict[str, Any]] = []
    shot_paths: list[Path] = []
    total = len(beats)

    for idx, (beat_lbl, headline, subline) in enumerate(beats, start=1):
        plate_png = out_root / f"._kinetic_plate_{idx:02d}.png"
        mp4_path = out_root / f"kinetic_shot_{idx:02d}.mp4"
        try:
            _render_kinetic_plate(
                beat_label=beat_lbl,
                headline=headline,
                subline=subline,
                brand_tag=brand_tag,
                step_index=idx,
                total_steps=total,
                output_png=plate_png,
                theme=theme,
                accent_hex=accent_hex,
            )
            # Alternate subtle Ken Burns push-in vs pull-out for dynamic shot pacing
            if idx % 2 == 1:
                z_expr = "min(zoom+0.0009,1.10)"
            else:
                z_expr = f"max(1.10-on*{0.10 / max(1, frames):.6f},1.0)"
            vf = (
                f"scale=1600:900:flags=lanczos,"
                f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1280x720:fps={out_fps},"
                f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_st}:d=0.35,format=yuv420p"
            )
            cmd = [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-i",
                str(plate_png),
                "-vf",
                vf,
                "-t",
                f"{dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-an",
                str(mp4_path),
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", check=False)
            if res.returncode != 0 or not mp4_path.is_file() or mp4_path.stat().st_size < 1024:
                raise RuntimeError(f"FFmpeg kinetic shot failed (code={res.returncode}): {(res.stderr or '')[-240:]}")
            shot_paths.append(mp4_path)
            shots_meta.append({
                "index": idx,
                "beat": beat_lbl,
                "file": mp4_path.name,
                "path": str(mp4_path),
                "duration_seconds": round(dur, 2),
                "width": 1280,
                "height": 720,
                "fps": out_fps,
                "bytes": mp4_path.stat().st_size,
                "sha256": _sha256_file(mp4_path),
            })
        finally:
            plate_png.unlink(missing_ok=True)

    return {
        "mode": "kinetic_motion_shots",
        "theme": theme,
        "total_shots": len(shots_meta),
        "total_duration_seconds": round(len(shots_meta) * dur, 2),
        "shot_paths": [str(p) for p in shot_paths],
        "shots": shots_meta,
    }
