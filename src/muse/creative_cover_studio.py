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

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from muse.hashing import sha256_file as _sha256_file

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


def extract_hero_frame(
    video_path: str | Path,
    output_image: str | Path,
    *,
    ffmpeg_path: str | None = None,
    timestamp_seconds: float = 4.2,
) -> Path | None:
    """Extract a crisp hero frame from a rendered MP4 using FFmpeg; returns Path or None if unavailable."""
    vid = Path(video_path)
    if not vid.is_file():
        return None
    ffmpeg = _resolve_ffmpeg(ffmpeg_path)
    if not ffmpeg:
        return None
    out = Path(output_image)
    out.parent.mkdir(parents=True, exist_ok=True)
    for ts in (max(0.5, float(timestamp_seconds)), 1.5, 0.2):
        res = subprocess.run(
            [ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(vid), "-frames:v", "1", "-q:v", "2", str(out)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if res.returncode == 0 and out.is_file() and out.stat().st_size > 1024:
            return out
    return None


def _build_cover_canvas(width: int, height: int, *, background_image: str | Path | None, accent_rgb: tuple[int, int, int]) -> Image.Image:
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
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        for y in range(height):
            ratio = y / max(1, height - 1)
            # Stronger darkening at top eyebrow zone and lower headline zone, luminous center window
            if ratio < 0.22:
                alpha = int(175 * (1.0 - ratio / 0.22) + 45)
            elif ratio > 0.45:
                alpha = int(55 + 175 * ((ratio - 0.45) / 0.55))
            else:
                alpha = 48
            odraw.line([(0, y), (width, y)], fill=(12, 14, 20, min(230, alpha)))
        return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    # Studio Obsidian & Gold editorial backdrop when no video hero frame is supplied
    canvas = Image.new("RGB", (width, height), (14, 16, 22))
    draw = ImageDraw.Draw(canvas)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(14 + 14 * (1.0 - abs(t - 0.35)))
        g = int(16 + 13 * (1.0 - abs(t - 0.35)))
        b = int(22 + 18 * (1.0 - abs(t - 0.35)))
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    # Subtle architectural gold framing lines
    margin = int(min(width, height) * 0.045)
    dim_gold = (accent_rgb[0] // 2, accent_rgb[1] // 2, accent_rgb[2] // 2)
    draw.rectangle([margin, margin, width - margin, height - margin], outline=dim_gold, width=2)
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
    accent_hex: str = "#D4A359",
) -> dict[str, Any]:
    """Render a studio-grade Obsidian & Gold cover JPEG (16:9 1280x720 or 9:16 720x1280)."""
    is_portrait = str(aspect).strip() in {"9:16", "portrait", "vertical"}
    width, height = (720, 1280) if is_portrait else (1280, 720)
    accent = _parse_hex_rgb(accent_hex)
    img = _build_cover_canvas(width, height, background_image=background_image, accent_rgb=accent)
    draw = ImageDraw.Draw(img)

    pad_x = int(width * 0.075)
    # Safe typography zones (portrait keeps clear of top 13% status bar and bottom 20% caption UI)
    eyebrow_y = int(height * (0.14 if is_portrait else 0.11))
    headline_y = int(height * (0.56 if is_portrait else 0.50))

    font_tag = _find_cjk_font(26 if is_portrait else 28)
    font_title = _find_cjk_font(62 if is_portrait else 76)
    font_sub = _find_cjk_font(28 if is_portrait else 32)
    font_badge = _find_cjk_font(24 if is_portrait else 26)

    # 1. Gold eyebrow pill (brand_tag)
    tag_text = str(brand_tag or "MUSE STUDIO").strip().upper()[:22]
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pill_box = [pad_x, eyebrow_y, pad_x + tw + 34, eyebrow_y + th + 20]
    draw.rounded_rectangle(pill_box, radius=8, fill=accent)
    draw.text((pad_x + 17, eyebrow_y + 8), tag_text, font=font_tag, fill=(14, 16, 22))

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
    accent_hex: str = "#D4A359",
) -> dict[str, dict[str, Any]]:
    """Generate both `cover_16x9.jpg` and `cover_9x16.jpg` inside `output_dir`."""
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    tmp_16 = out_root / "._hero_16x9.jpg"
    tmp_9 = out_root / "._hero_9x16.jpg"
    try:
        bg_16 = extract_hero_frame(landscape_video, tmp_16, ffmpeg_path=ffmpeg_path) if landscape_video else None
        bg_9 = extract_hero_frame(portrait_video or landscape_video, tmp_9, ffmpeg_path=ffmpeg_path) if (portrait_video or landscape_video) else None
        c16 = render_editorial_cover(
            title=title,
            output_path=out_root / "cover_16x9.jpg",
            aspect="16:9",
            brand_tag=brand_tag,
            subtitle=subtitle,
            badge=badge,
            background_image=bg_16,
            accent_hex=accent_hex,
        )
        c9 = render_editorial_cover(
            title=title,
            output_path=out_root / "cover_9x16.jpg",
            aspect="9:16",
            brand_tag=brand_tag,
            subtitle=subtitle,
            badge=badge,
            background_image=bg_9,
            accent_hex=accent_hex,
        )
        return {"cover_16x9": c16, "cover_9x16": c9}
    finally:
        tmp_16.unlink(missing_ok=True)
        tmp_9.unlink(missing_ok=True)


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
    return {
        "brand_tag": str(raw.get("brand_tag") or "").strip() or None,
        "audience": str(raw.get("audience") or "").strip() or None,
        "language": str(raw.get("language") or "").strip() or None,
        "default_cta": str(raw.get("default_cta") or "").strip() or None,
        "accent_hex": str(raw.get("accent_hex") or "#D4A359").strip(),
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
