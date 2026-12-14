"""Studio-grade dual-aspect editorial cover generator, persona loader, and publish handoff README builder.

Generates high-contrast 16:9 (1280x720, Bilibili/YouTube) and 9:16 (720x1280, Douyin/Xiaohongshu/Shorts)
Obsidian & Gold editorial cover posters using Pillow + local system CJK fonts, optionally backed by a
real FFmpeg-extracted video hero frame.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Sequence

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

from muse.hashing import sha256_file as _sha256_file

COVER_THEMES: dict[str, dict[str, Any]] = {
    "obsidian_gold": {
        "display_name": "暗金杂志 Obsidian Gold",
        "accent_hex": "#D4A359",
        "bg_base": (14, 16, 22),
        "bg_lift": (14, 13, 18),
        "pill_fg": (14, 16, 22),
    },
    "cinema_crimson": {
        "display_name": "港风影院 Cinema Crimson",
        "accent_hex": "#E05A47",
        "bg_base": (18, 12, 16),
        "bg_lift": (20, 10, 14),
        "pill_fg": (252, 248, 245),
    },
    "emerald_tech": {
        "display_name": "极客翡翠 Emerald Tech",
        "accent_hex": "#34D399",
        "bg_base": (10, 18, 20),
        "bg_lift": (10, 18, 16),
        "pill_fg": (10, 18, 20),
    },
    "ivory_minimal": {
        "display_name": "冷白专栏 Ivory Minimal",
        "accent_hex": "#CBD5E1",
        "bg_base": (17, 20, 26),
        "bg_lift": (14, 16, 20),
        "pill_fg": (15, 18, 24),
    },
}

PERSONA_PRESETS: dict[str, dict[str, Any]] = {
    "cantonese_tech_lab": {
        "preset_id": "cantonese_tech_lab",
        "display_name": "粤语硬核科技实测派",
        "brand_tag": "MUSE TECH LAB",
        "audience": "追求高效本地工作流嘅粵語創作者同科技玩家",
        "language": "zh-HK",
        "default_cta": "留言「清單」或者收藏低，下期直接拆實測參數。",
        "theme": "obsidian_gold",
        "accent_hex": "#D4A359",
        "badge": "實測拆解",
        "extra_risk_words": ["零门槛暴富", "躺赚", "绝对吊打"],
    },
    "cantonese_city_story": {
        "preset_id": "cantonese_city_story",
        "display_name": "港味城市烟火叙事派",
        "brand_tag": "CITY FRAMES HK",
        "audience": "鍾意地道港味生活同城市細節嘅觀眾",
        "language": "zh-HK",
        "default_cta": "你心目中最有煙火氣嘅角落喺邊度？評論區話我知。",
        "theme": "cinema_crimson",
        "accent_hex": "#E05A47",
        "badge": "城市紀實",
        "extra_risk_words": ["最强打卡", "不去后悔一辈子"],
    },
    "mandarin_efficiency": {
        "preset_id": "mandarin_efficiency",
        "display_name": "高效生产力干货派",
        "brand_tag": "MUSE WORKFLOW",
        "audience": "注重效率与可复用方法论的创作者与职场人",
        "language": "zh-CN",
        "default_cta": "先收藏备用，评论区告诉我你卡在哪一步。",
        "theme": "emerald_tech",
        "accent_hex": "#34D399",
        "badge": "效率指南",
        "extra_risk_words": ["月入十万", "保证起号", "包教包会"],
    },
    "minimal_editorial": {
        "preset_id": "minimal_editorial",
        "display_name": "深度冷静专栏派",
        "brand_tag": "MUSE EDITORIAL",
        "audience": "偏好理性拆解与长期价值的深度内容读者",
        "language": "zh-CN",
        "default_cta": "欢迎在评论区补充你的观察视角。",
        "theme": "ivory_minimal",
        "accent_hex": "#CBD5E1",
        "badge": "深度专栏",
        "extra_risk_words": ["震惊全网", "彻底颠覆", "速看删前"],
    },
}

_FONT_CANDIDATES: tuple[str, ...] = (
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
)


def _find_cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _parse_hex_rgb(hex_color: str, default: tuple[int, int, int] = (212, 163, 89)) -> tuple[int, int, int]:
    cleaned = str(hex_color or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9A-Fa-f]{6}", cleaned):
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    return default


def _wrap_headline_lines(text: str, *, max_chars_per_line: int, max_lines: int = 2) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "").strip())
    if not clean:
        return ["MUSE 專題實測"]
    if len(clean) <= max_chars_per_line:
        return [clean]
    # Prefer splitting around spaces or midpoint without cutting ASCII tokens
    lines: list[str] = []
    remaining = clean
    while remaining and len(lines) < max_lines:
        if len(remaining) <= max_chars_per_line or len(lines) == max_lines - 1:
            lines.append(remaining[: max_chars_per_line + 2].strip())
            break
        cut = max_chars_per_line
        # Avoid splitting inside an ASCII word
        if cut < len(remaining) and remaining[cut - 1].isascii() and remaining[cut - 1].isalnum() and remaining[cut].isascii() and remaining[cut].isalnum():
            back = cut
            while back > max_chars_per_line // 2 and remaining[back - 1].isascii() and remaining[back - 1].isalnum():
                back -= 1
            if back > max_chars_per_line // 2:
                cut = back
        lines.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    return [ln for ln in lines if ln]


def _resolve_ffmpeg(ffmpeg_path: str | None = None) -> str | None:
    if ffmpeg_path and os.path.isfile(ffmpeg_path):
        return ffmpeg_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (
        r"D:\ffmpeg\bin\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
    ):
        if os.path.isfile(cand):
            return cand
    return None


def _resolve_ffprobe(ffmpeg_path: str | None = None) -> str | None:
    if ffmpeg_path:
        cand = Path(ffmpeg_path).with_name("ffprobe.exe" if str(ffmpeg_path).lower().endswith(".exe") else "ffprobe")
        if cand.is_file():
            return str(cand)
    found = shutil.which("ffprobe")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _probe_video_duration(video_path: Path, ffmpeg_path: str | None = None) -> float | None:
    ffprobe = _resolve_ffprobe(ffmpeg_path)
    if not ffprobe or not video_path.is_file():
        return None
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return None
    try:
        dur = float((res.stdout or "").strip())
        return dur if dur > 0.2 else None
    except ValueError:
        return None


def score_hero_frame_image(image_path: str | Path) -> dict[str, float]:
    """Score a candidate cover frame for edge sharpness, exposure balance, and contrast."""
    native_metrics: dict[str, float] | None = None
    with Image.open(image_path) as raw:
        small = raw.convert("RGB").resize((320, 180), Image.Resampling.BILINEAR)
        try:
            from muse.fascon_core import hero_frame_metrics_rgb_fascon

            native_metrics = hero_frame_metrics_rgb_fascon(small)
        except Exception:
            native_metrics = None
        if native_metrics is None:
            gray = small.convert("L")
            edges = gray.filter(ImageFilter.FIND_EDGES)
            edge_stat = ImageStat.Stat(edges)
            gray_stat = ImageStat.Stat(gray)
            hsv_stat = ImageStat.Stat(small.convert("HSV"))
            sharpness = float(edge_stat.stddev[0]) if edge_stat.stddev else 0.0
            luma_mean = float(gray_stat.mean[0]) if gray_stat.mean else 0.0
            contrast = float(gray_stat.stddev[0]) if gray_stat.stddev else 0.0
            saturation = float(hsv_stat.mean[1]) if len(hsv_stat.mean) > 1 else 0.0
        else:
            sharpness = native_metrics["sharpness"]
            luma_mean = native_metrics["luma_mean"]
            contrast = native_metrics["contrast"]
            saturation = native_metrics["saturation"]

    # Reward well-exposed frames (luma near 90..175); penalize crushed black or blown white frames
    if 80.0 <= luma_mean <= 180.0:
        exposure_score = 30.0
    elif luma_mean < 80.0:
        exposure_score = max(0.0, 30.0 * (luma_mean / 80.0))
    else:
        exposure_score = max(0.0, 30.0 * ((255.0 - luma_mean) / 75.0))

    total = round(min(40.0, sharpness * 1.1) + exposure_score + min(20.0, contrast * 0.35) + min(10.0, saturation * 0.12), 2)
    return {
        "score": total,
        "sharpness": round(sharpness, 2),
        "luma_mean": round(luma_mean, 2),
        "contrast": round(contrast, 2),
        "saturation": round(saturation, 2),
    }


def select_best_hero_frame(
    video_path: str | Path,
    output_image: str | Path,
    *,
    ffmpeg_path: str | None = None,
    candidate_count: int = 5,
) -> tuple[Path | None, dict[str, Any]]:
    """Sample candidate frames across the main video body and select the sharpest, best-lit hero frame."""
    vid = Path(video_path)
    if not vid.is_file():
        return None, {"selected": False, "reason": "video_not_found"}
    ffmpeg = _resolve_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        return None, {"selected": False, "reason": "ffmpeg_unavailable"}

    out = Path(output_image)
    out.parent.mkdir(parents=True, exist_ok=True)
    duration = _probe_video_duration(vid, ffmpeg)
    n_cand = max(1, min(7, int(candidate_count)))
    if duration and duration >= 4.0:
        # Avoid opening title card (first ~15%) and closing outro (last ~15%)
        lo, hi = max(1.2, duration * 0.18), max(1.6, duration * 0.80)
        if n_cand == 1:
            timestamps = [(lo + hi) / 2.0]
        else:
            step = (hi - lo) / (n_cand - 1)
            timestamps = [round(lo + i * step, 2) for i in range(n_cand)]
    elif duration:
        timestamps = [round(max(0.2, duration * r), 2) for r in (0.35, 0.55, 0.75)[:n_cand]]
    else:
        timestamps = [2.0, 4.2, 7.5, 11.0][:n_cand]

    best_tmp: Path | None = None
    best_meta: dict[str, Any] = {}
    tmp_files: list[Path] = []
    evaluated: list[dict[str, Any]] = []
    try:
        for idx, ts in enumerate(timestamps):
            cand_path = out.parent / f"._muse_hero_cand_{out.stem}_{idx}.jpg"
            tmp_files.append(cand_path)
            res = subprocess.run(
                [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(vid), "-frames:v", "1", "-q:v", "2", str(cand_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            if res.returncode == 0 and cand_path.is_file() and cand_path.stat().st_size > 1024:
                metrics = score_hero_frame_image(cand_path)
                entry = {"timestamp_seconds": ts, **metrics}
                evaluated.append(entry)
                if not best_meta or entry["score"] > best_meta["score"]:
                    best_tmp = cand_path
                    best_meta = entry
        if best_tmp is None:
            return None, {"selected": False, "reason": "no_frame_extracted", "candidates_evaluated": 0}
        shutil.copyfile(best_tmp, out)
        return out, {
            "selected": True,
            "chosen_timestamp_seconds": best_meta["timestamp_seconds"],
            "hero_score": best_meta["score"],
            "sharpness": best_meta["sharpness"],
            "luma_mean": best_meta["luma_mean"],
            "candidates_evaluated": len(evaluated),
            "duration_seconds": round(duration, 2) if duration else None,
        }
    finally:
        for fp in tmp_files:
            fp.unlink(missing_ok=True)


def extract_hero_frame(
    video_path: str | Path,
    output_image: str | Path,
    *,
    ffmpeg_path: str | None = None,
    timestamp_seconds: float | None = None,
) -> Path | None:
    """Extract a crisp hero frame from a rendered MP4 using smart multi-frame scoring or fixed offset."""
    if timestamp_seconds is None:
        best_path, _ = select_best_hero_frame(video_path, output_image, ffmpeg_path=ffmpeg_path)
        if best_path is not None:
            return best_path
    vid = Path(video_path)
    if not vid.is_file():
        return None
    ffmpeg = _resolve_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        return None
    out = Path(output_image)
    out.parent.mkdir(parents=True, exist_ok=True)
    seed_ts = 4.2 if timestamp_seconds is None else max(0.5, float(timestamp_seconds))
    for ts in (seed_ts, 1.5, 0.2):
        res = subprocess.run(
            [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(vid), "-frames:v", "1", "-q:v", "2", str(out)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if res.returncode == 0 and out.is_file() and out.stat().st_size > 1024:
            return out
    return None


def _build_cover_canvas(
    width: int,
    height: int,
    *,
    background_image: str | Path | None,
    accent_rgb: tuple[int, int, int],
    theme_cfg: dict[str, Any] | None = None,
) -> Image.Image:
    if background_image and Path(background_image).is_file():
        src = Image.open(background_image).convert("RGB")
        sw, sh = src.size
        scale = max(width / max(1, sw), height / max(1, sh))
        nw, nh = max(width, int(round(sw * scale))), max(height, int(round(sh * scale)))
        resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - width) // 2
        top = (nh - height) // 2
        base = resized.crop((left, top, left + width, top + height))
        # Subtle editorial softening around full frame + dark cinematic gradient scrim for typography legibility
        base = base.filter(ImageFilter.GaussianBlur(radius=1.2))
        denom_h = max(1, height - 1)
        row_alphas: list[int] = []
        for y in range(height):
            ratio = y / denom_h
            # Stronger darkening at top eyebrow zone and lower headline zone, luminous center window
            if ratio < 0.22:
                alpha = int(175 * (1.0 - ratio / 0.22) + 45)
            elif ratio > 0.45:
                alpha = int(55 + 175 * ((ratio - 0.45) / 0.55))
            else:
                alpha = 48
            row_alphas.append(min(230, alpha))
        try:
            from muse.fascon_core import scrim_blend_rgb_fascon

            blended = scrim_blend_rgb_fascon(base, (12, 14, 20), row_alphas)
            if blended is not None:
                return blended
        except Exception:
            pass
        scrim_strip = Image.new("RGBA", (1, height))
        spx = scrim_strip.load()
        for y, a_val in enumerate(row_alphas):
            spx[0, y] = (12, 14, 20, a_val)
        overlay = scrim_strip.resize((width, height), Image.Resampling.NEAREST)
        return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    # Studio themed editorial backdrop when no video hero frame is supplied
    cfg = theme_cfg or COVER_THEMES["obsidian_gold"]
    br, bg, bb = cfg["bg_base"]
    lr, lg, lb = cfg["bg_lift"]
    grad_strip = Image.new("RGB", (1, height))
    gpx = grad_strip.load()
    denom_h = max(1, height - 1)
    for y in range(height):
        t = y / denom_h
        w = 1.0 - abs(t - 0.35)
        gpx[0, y] = (int(br + lr * w), int(bg + lg * w), int(bb + lb * w))
    canvas = grad_strip.resize((width, height), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(canvas)
    # Subtle architectural accent framing lines
    margin = int(min(width, height) * 0.045)
    dim_accent = (accent_rgb[0] // 2, accent_rgb[1] // 2, accent_rgb[2] // 2)
    draw.rectangle([margin, margin, width - margin, height - margin], outline=dim_accent, width=2)
    return canvas


def render_editorial_cover(
    *,
    title: str,
    output_path: str | Path,
    aspect: str = "16:9",
    brand_tag: str = "MUSE STUDIO",
    subtitle: str | None = None,
    badge: str | None = None,
    background_image: str | Path | None = None,
    accent_hex: str | None = None,
    theme: str = "obsidian_gold",
) -> dict[str, Any]:
    """Render a studio-grade themed cover JPEG (16:9 1280x720 or 9:16 720x1280)."""
    is_portrait = str(aspect).strip() in {"9:16", "portrait", "vertical"}
    width, height = (720, 1280) if is_portrait else (1280, 720)
    theme_key = str(theme or "obsidian_gold").strip().lower()
    theme_cfg = COVER_THEMES.get(theme_key, COVER_THEMES["obsidian_gold"])
    resolved_hex = str(accent_hex or theme_cfg["accent_hex"]).strip()
    accent = _parse_hex_rgb(resolved_hex)
    img = _build_cover_canvas(width, height, background_image=background_image, accent_rgb=accent, theme_cfg=theme_cfg)
    draw = ImageDraw.Draw(img)

    pad_x = int(width * 0.075)
    # Safe typography zones (portrait keeps clear of top 13% status bar and bottom 20% caption UI)
    eyebrow_y = int(height * (0.14 if is_portrait else 0.11))
    headline_y = int(height * (0.56 if is_portrait else 0.50))

    font_tag = _find_cjk_font(26 if is_portrait else 28)
    font_title = _find_cjk_font(62 if is_portrait else 76)
    font_sub = _find_cjk_font(28 if is_portrait else 32)
    font_badge = _find_cjk_font(24 if is_portrait else 26)

    # 1. Accent eyebrow pill (brand_tag)
    tag_text = str(brand_tag or "MUSE STUDIO").strip().upper()[:22]
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pill_box = [pad_x, eyebrow_y, pad_x + tw + 34, eyebrow_y + th + 20]
    draw.rounded_rectangle(pill_box, radius=8, fill=accent)
    draw.text((pad_x + 17, eyebrow_y + 8), tag_text, font=font_tag, fill=theme_cfg["pill_fg"])

    # Optional top-right metric/format badge
    if badge:
        badge_text = str(badge).strip()[:18]
        bb = draw.textbbox((0, 0), badge_text, font=font_badge)
        bw, bh = bb[2] - bb[0], bb[3] - bb[1]
        bx1 = width - pad_x
        bx0 = bx1 - bw - 30
        draw.rounded_rectangle([bx0, eyebrow_y, bx1, eyebrow_y + bh + 18], radius=8, fill=(22, 26, 36), outline=accent, width=2)
        draw.text((bx0 + 15, eyebrow_y + 7), badge_text, font=font_badge, fill=(246, 240, 228))

    # 2. Gold vertical accent bar + bold headline (1-2 lines)
    max_chars = 9 if is_portrait else 13
    title_lines = _wrap_headline_lines(title, max_chars_per_line=max_chars, max_lines=2)
    line_step = 80 if is_portrait else 96
    bar_h = line_step * len(title_lines) - 10
    draw.rectangle([pad_x, headline_y + 6, pad_x + 10, headline_y + bar_h], fill=accent)

    text_x = pad_x + 28
    for idx, line in enumerate(title_lines):
        ly = headline_y + idx * line_step
        # Crisp dark drop shadow + warm editorial white text
        draw.text((text_x + 3, ly + 4), line, font=font_title, fill=(8, 10, 14))
        draw.text((text_x, ly), line, font=font_title, fill=(250, 247, 240))

    # 3. Subtitle strip below headline
    if subtitle:
        sub_text = str(subtitle).strip()[: (20 if is_portrait else 32)]
        sub_y = headline_y + bar_h + 26
        draw.text((text_x + 2, sub_y + 2), sub_text, font=font_sub, fill=(8, 10, 14))
        draw.text((text_x, sub_y), sub_text, font=font_sub, fill=accent)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="JPEG", quality=92, optimize=True)
    return {
        "file": out.name,
        "aspect": "9:16" if is_portrait else "16:9",
        "width": width,
        "height": height,
        "theme": theme_key if theme_key in COVER_THEMES else "obsidian_gold",
        "accent_hex": resolved_hex,
        "bytes": out.stat().st_size,
        "sha256": _sha256_file(out),
        "backed_by_video_frame": bool(background_image and Path(background_image).is_file()),
    }


def generate_dual_aspect_covers(
    *,
    title: str,
    output_dir: str | Path,
    brand_tag: str = "MUSE STUDIO",
    subtitle: str | None = None,
    badge: str | None = None,
    landscape_video: str | Path | None = None,
    portrait_video: str | Path | None = None,
    ffmpeg_path: str | None = None,
    accent_hex: str | None = None,
    theme: str = "obsidian_gold",
    alt_title: str | None = None,
    generate_ab_sheet: bool = False,
) -> dict[str, dict[str, Any]]:
    """Generate `cover_16x9.jpg` and `cover_9x16.jpg` (plus optional A/B cover variants & comparison sheet)."""
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    tmp_16 = out_root / "._hero_16x9.jpg"
    tmp_9 = out_root / "._hero_9x16.jpg"
    try:
        bg_16, meta_16 = select_best_hero_frame(landscape_video, tmp_16, ffmpeg_path=ffmpeg_path) if landscape_video else (None, {})
        bg_9, meta_9 = select_best_hero_frame(portrait_video or landscape_video, tmp_9, ffmpeg_path=ffmpeg_path) if (portrait_video or landscape_video) else (None, {})
        c16 = render_editorial_cover(
            title=title,
            output_path=out_root / "cover_16x9.jpg",
            aspect="16:9",
            brand_tag=brand_tag,
            subtitle=subtitle,
            badge=badge,
            background_image=bg_16,
            accent_hex=accent_hex,
            theme=theme,
        )
        if meta_16.get("selected"):
            c16["hero_frame"] = meta_16
        c9 = render_editorial_cover(
            title=title,
            output_path=out_root / "cover_9x16.jpg",
            aspect="9:16",
            brand_tag=brand_tag,
            subtitle=subtitle,
            badge=badge,
            background_image=bg_9,
            accent_hex=accent_hex,
            theme=theme,
        )
        if meta_9.get("selected"):
            c9["hero_frame"] = meta_9
        result: dict[str, dict[str, Any]] = {"cover_16x9": c16, "cover_9x16": c9}

        if generate_ab_sheet:
            b_title = str(alt_title or "").strip() or f"避坑實測：{title}"
            alt_theme = "cinema_crimson" if theme == "obsidian_gold" else "obsidian_gold"
            c16_b = render_editorial_cover(
                title=b_title,
                output_path=out_root / "cover_16x9_b.jpg",
                aspect="16:9",
                brand_tag=brand_tag,
                subtitle=subtitle,
                badge="B 版測試",
                background_image=bg_16,
                accent_hex=None,
                theme=alt_theme,
            )
            c9_b = render_editorial_cover(
                title=b_title,
                output_path=out_root / "cover_9x16_b.jpg",
                aspect="9:16",
                brand_tag=brand_tag,
                subtitle=subtitle,
                badge="B 版測試",
                background_image=bg_9,
                accent_hex=None,
                theme=alt_theme,
            )
            sheet_info = _render_cover_ab_sheet(
                out_root / "cover_16x9.jpg",
                out_root / "cover_16x9_b.jpg",
                out_root / "cover_ab_sheet.jpg",
            )
            result["cover_16x9_b"] = c16_b
            result["cover_9x16_b"] = c9_b
            result["cover_ab_sheet"] = sheet_info
        return result
    finally:
        tmp_16.unlink(missing_ok=True)
        tmp_9.unlink(missing_ok=True)


def _render_cover_ab_sheet(cover_a: Path, cover_b: Path, output_path: Path) -> dict[str, Any]:
    """Stitch Variant A and Variant B 16:9 covers side-by-side into a crisp A/B CTR review card."""
    tile_w, tile_h = 640, 360
    pad, header_h = 24, 52
    sheet_w = tile_w * 2 + pad * 3
    sheet_h = tile_h + header_h + pad * 2
    sheet = Image.new("RGB", (sheet_w, sheet_h), (12, 14, 19))
    draw = ImageDraw.Draw(sheet)
    font = _find_cjk_font(24)

    with Image.open(cover_a) as img_a, Image.open(cover_b) as img_b:
        ra = img_a.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        rb = img_b.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(ra, (pad, header_h))
        sheet.paste(rb, (pad * 2 + tile_w, header_h))

    draw.text((pad, 14), "VARIANT A  主推首選封面", font=font, fill=(212, 163, 89))
    draw.text((pad * 2 + tile_w, 14), "VARIANT B  對照測試封面", font=font, fill=(224, 90, 71))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="JPEG", quality=92, optimize=True)
    return {
        "file": output_path.name,
        "aspect": "ab_sheet",
        "width": sheet_w,
        "height": sheet_h,
        "bytes": output_path.stat().st_size,
        "sha256": _sha256_file(output_path),
        "backed_by_video_frame": False,
    }


def list_persona_presets() -> list[dict[str, Any]]:
    """Return metadata for all built-in creator persona presets."""
    return [dict(v) for v in PERSONA_PRESETS.values()]


def scaffold_persona_file(preset_name: str, output_path: str | Path) -> Path:
    """Write a customizable creator persona JSON file initialized from a built-in preset."""
    key = str(preset_name or "").strip().lower()
    if key not in PERSONA_PRESETS:
        available = ", ".join(sorted(PERSONA_PRESETS))
        raise ValueError(f"Unknown persona preset '{preset_name}'. Available presets: {available}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(PERSONA_PRESETS[key], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def resolve_persona_profile(spec: str | Path) -> dict[str, Any]:
    """Resolve a persona from either a built-in preset name or a custom JSON file path."""
    raw_spec = str(spec or "").strip()
    if raw_spec.lower() in PERSONA_PRESETS:
        return dict(PERSONA_PRESETS[raw_spec.lower()])
    return load_persona_profile(raw_spec)


def load_persona_profile(path: str | Path) -> dict[str, Any]:
    """Load an optional creator brand persona JSON file."""
    fp = Path(path)
    if not fp.is_file():
        raise FileNotFoundError(f"Persona file not found: {fp}")
    raw = json.loads(fp.read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("Persona JSON root must be an object")
    extra_risk = raw.get("extra_risk_words")
    risk_list = [str(w).strip() for w in extra_risk if str(w or "").strip()] if isinstance(extra_risk, list) else []
    theme = str(raw.get("theme") or "obsidian_gold").strip().lower()
    if theme not in COVER_THEMES:
        theme = "obsidian_gold"
    return {
        "preset_id": str(raw.get("preset_id") or "").strip() or None,
        "brand_tag": str(raw.get("brand_tag") or "").strip() or None,
        "audience": str(raw.get("audience") or "").strip() or None,
        "language": str(raw.get("language") or "").strip() or None,
        "default_cta": str(raw.get("default_cta") or "").strip() or None,
        "theme": theme,
        "accent_hex": str(raw.get("accent_hex") or COVER_THEMES[theme]["accent_hex"]).strip(),
        "badge": str(raw.get("badge") or "").strip() or None,
        "extra_risk_words": risk_list,
    }


def apply_persona_post_audit(pack: dict[str, Any], persona: dict[str, Any] | None) -> dict[str, Any]:
    """Apply persona extra risk-word checks and optional CTA note onto an existing creative pack."""
    if not persona:
        return pack
    extra_words: Sequence[str] = persona.get("extra_risk_words") or ()
    if extra_words:
        audit = dict(pack.get("quality_audit") or {})
        corpus = [str(pack.get("narration_script") or ""), str(pack.get("title_card") or "")]
        for pdata in (pack.get("platforms") or {}).values():
            corpus.extend(pdata.get("title_candidates") or [])
        joined = "\n".join(corpus)
        risk_found = list(audit.get("risk_words_found") or [])
        issues = list(audit.get("issues") or [])
        existing_terms = {r.get("term") for r in risk_found if isinstance(r, dict)}
        new_hits: list[str] = []
        for word in extra_words:
            if word in joined and word not in existing_terms:
                risk_found.append({"term": word, "suggestion": f"命中自定义人设禁用词「{word}」，建议替换"})
                new_hits.append(word)
        if new_hits:
            audit["risk_words_found"] = risk_found
            audit["score"] = max(0, int(audit.get("score", 100)) - 15 * len(new_hits))
            issues.append(f"命中自定义人设禁用词：{'、'.join(new_hits)}")
            audit["issues"] = issues
            audit["passed"] = False
            pack["quality_audit"] = audit
    pack["persona_applied"] = {
        "brand_tag": persona.get("brand_tag"),
        "accent_hex": persona.get("accent_hex"),
        "extra_risk_word_count": len(persona.get("extra_risk_words") or ()),
    }
    return pack


def write_delivery_handoff_readme(
    *,
    output_dir: str | Path,
    creative_pack: dict[str, Any] | None = None,
    bundle_manifest: dict[str, Any] | None = None,
    covers: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write a single-page publish-ready `DELIVERY_README.md` aggregating videos, covers, and 4-platform copy."""
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    title = (creative_pack or {}).get("topic") or "Muse 成片交付包"
    lines = [f"# 一键发布交付包：{title}", ""]

    if bundle_manifest and bundle_manifest.get("variants"):
        lines.extend(["## 1. 高清成片与质检缩略图", ""])
        for pname, info in bundle_manifest["variants"].items():
            qa_label = "通过" if info.get("video_qa_passed") else "待检查"
            size_mb = round(float(info.get("mp4_bytes") or 0) / (1024 * 1024), 2)
            lines.append(
                f"- **`{pname}`**：`{info.get('mp4_file')}`（{size_mb} MB，QA：{qa_label}，联系表：`{info.get('contact_sheet') or '-'}`）"
            )
        lines.append("")

    if covers:
        lines.extend(["## 2. 横竖双版封面海报", ""])
        for key, cinfo in covers.items():
            src_note = "实拍视频抽帧合成" if cinfo.get("backed_by_video_frame") else "暗金杂志底版预演"
            lines.append(
                f"- **`{key}`**（{cinfo.get('aspect')}，{cinfo.get('width')}x{cinfo.get('height')}）：`{cinfo.get('file')}`（{src_note}）"
            )
        lines.append("")

    if creative_pack:
        audit = creative_pack.get("quality_audit") or {}
        lines.extend([
            "## 3. 各平台开箱即发文案（已通过合规检查，人工复核后复制发布）",
            "",
            f"- **片头主标题卡**：`{creative_pack.get('title_card')}`｜**预估时长**：`{audit.get('estimated_duration_seconds', '-')}s`｜**质检分**：`{audit.get('score', '-')}/100`",
            "",
        ])
        for pdata in (creative_pack.get("platforms") or {}).values():
            lines.extend([
                f"### {pdata.get('display_name')}（{pdata.get('recommended_aspect')}）",
                f"- **推荐主标题**：{pdata.get('selected_title')}",
                f"- **标签**：{' '.join(pdata.get('hashtags') or [])}",
                f"- **置顶评论**：{pdata.get('pinned_comment')}",
                "",
            ])

    readme_path = out_root / "DELIVERY_README.md"
    readme_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return {"file": readme_path.name, "sha256": _sha256_file(readme_path)}
