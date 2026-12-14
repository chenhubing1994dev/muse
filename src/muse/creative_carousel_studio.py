"""Multi-slide Xiaohongshu / WeChat / Bilibili Dynamic editorial graphic carousel generator.

Converts any `creative_pack.json` (or full video delivery directory) into a cohesive 3:4 (1080x1440)
or 1:1 (1080x1080) multi-card social carousel deck with optional real video frame insets, a studio
contact sheet (`CAROUSEL_CONTACT_SHEET.jpg`), ready-to-paste `CAROUSEL_POST.md`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from muse.creative_cover_studio import (
    COVER_THEMES,
    _find_cjk_font,
    _parse_hex_rgb,
    select_best_hero_frame,
)
from muse.hashing import sha256_file as _sha256_file

_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")


def _resolve_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _wrap_cjk_lines(text: str, max_units: float, max_lines: int = 5) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "").strip())
    if not clean:
        return []
    lines: list[str] = []
    cur: list[str] = []
    units = 0.0
    for ch in clean:
        w = 1.0 if ord(ch) > 127 else 0.56
        if units + w > max_units and cur:
            lines.append("".join(cur).strip())
            if len(lines) >= max_lines:
                if lines[-1] and not lines[-1].endswith("…"):
                    lines[-1] = lines[-1][:-1] + "…"
                return lines
            cur = [ch]
            units = w
        else:
            cur.append(ch)
            units += w
    if cur and len(lines) < max_lines:
        lines.append("".join(cur).strip())
    return lines


def _extract_frame_at(video_path: Path, timestamp_sec: float, out_path: Path, ffmpeg: str | None) -> Path | None:
    if not ffmpeg or not video_path.is_file():
        return None
    ts = max(0.2, float(timestamp_sec))
    res = subprocess.run(
        [
            ffmpeg, "-y", "-ss", f"{ts:.2f}", "-i", str(video_path),
            "-frames:v", "1", "-q:v", "3", str(out_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if res.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 2048:
        return out_path
    return None


def _build_card_canvas(
    width: int,
    height: int,
    theme_cfg: dict[str, Any],
    accent_rgb: tuple[int, int, int],
    *,
    bg_image: Path | None = None,
) -> Image.Image:
    base = theme_cfg["bg_base"]
    lift = theme_cfg["bg_lift"]
    if bg_image and bg_image.is_file():
        with Image.open(bg_image) as raw:
            src = raw.convert("RGB")
            ratio = max(width / src.width, height / src.height)
            resized = src.resize((max(1, int(src.width * ratio)), max(1, int(src.height * ratio))), Image.Resampling.LANCZOS)
            left = (resized.width - width) // 2
            top = (resized.height - height) // 2
            canvas = resized.crop((left, top, left + width, top + height)).filter(ImageFilter.GaussianBlur(radius=6))
        blended = None
        try:
            from muse.fascon_core import scrim_blend_rgb_fascon

            blended = scrim_blend_rgb_fascon(canvas, (base[0], base[1], base[2]), [178] * height)
        except Exception:
            blended = None
        if blended is not None:
            canvas = blended
        else:
            overlay = Image.new("RGBA", (width, height), (base[0], base[1], base[2], 178))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    else:
        strip_h = max(1, (height + 5) // 6)
        grad_strip = Image.new("RGB", (1, strip_h))
        gpx = grad_strip.load()
        denom_h = max(1, height)
        for idx_y in range(strip_h):
            t = (idx_y * 6) / denom_h
            r = int(base[0] + (lift[0] - base[0]) * t + (accent_rgb[0] - base[0]) * (0.06 * (1.0 - t)))
            g = int(base[1] + (lift[1] - base[1]) * t + (accent_rgb[1] - base[1]) * (0.06 * (1.0 - t)))
            b = int(base[2] + (lift[2] - base[2]) * t + (accent_rgb[2] - base[2]) * (0.06 * (1.0 - t)))
            gpx[0, idx_y] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
        canvas = grad_strip.resize((width, height), Image.Resampling.NEAREST)

    # Crisp editorial frame line
    d = ImageDraw.Draw(canvas)
    margin = int(width * 0.042)
    border_col = (
        int(base[0] * 0.55 + accent_rgb[0] * 0.45),
        int(base[1] * 0.55 + accent_rgb[1] * 0.45),
        int(base[2] * 0.55 + accent_rgb[2] * 0.45),
    )
    d.rounded_rectangle([margin, margin, width - margin, height - margin], radius=24, outline=border_col, width=2)
    return canvas


def build_carousel_plan(pack: dict[str, Any], *, max_slides: int = 7) -> list[dict[str, Any]]:
    """Convert a creative_pack dictionary into an ordered slide plan (Cover -> Core Points -> CTA Checklist)."""
    limit = max(3, min(10, int(max_slides)))
    platforms = pack.get("platforms") or {}
    xhs = platforms.get("xiaohongshu") if isinstance(platforms.get("xiaohongshu"), dict) else {}
    bili = platforms.get("bilibili") if isinstance(platforms.get("bilibili"), dict) else {}

    topic = str(pack.get("topic") or pack.get("title_card") or "内容拆解").strip()
    cover_title = str(xhs.get("selected_title") or pack.get("title_card") or topic).strip()
    brand_tag = str(pack.get("brand_tag") or "MUSE STUDIO").strip()
    hooks = pack.get("hook_variants") if isinstance(pack.get("hook_variants"), dict) else {}
    cover_sub = str(hooks.get("pain_point") or hooks.get("result_first") or pack.get("audience") or "").strip()[:48]

    slides: list[dict[str, Any]] = [
        {
            "slide_index": 1,
            "kind": "cover",
            "eyebrow": brand_tag,
            "badge": "图文滑卡",
            "headline": cover_title,
            "subtitle": cover_sub,
            "bullets": [],
            "timestamp_sec": None,
        }
    ]

    # Build middle point slides from visual_storyboard or key_points/narration
    point_budget = limit - 2
    storyboard = [s for s in (pack.get("visual_storyboard") or []) if isinstance(s, dict)]
    middle_raw: list[dict[str, Any]] = []
    for scene in storyboard:
        beat = str(scene.get("beat") or "").lower()
        if beat == "cta":
            continue
        narr = str(scene.get("narration_line") or "").strip()
        overlay = str(scene.get("on_screen_overlay") or scene.get("on_screen_text") or "").strip()
        headline = overlay if len(overlay) >= 4 else (narr[:18] if narr else topic)
        chunks = [c.strip() for c in _SENTENCE_SPLIT_RE.split(narr) if len(c.strip()) >= 4]
        if not chunks and narr:
            chunks = [narr]
        st = scene.get("start_sec")
        en = scene.get("end_sec")
        mid_ts = (float(st) + float(en)) / 2.0 if isinstance(st, (int, float)) and isinstance(en, (int, float)) else None
        middle_raw.append({
            "headline": headline,
            "bullets": chunks[:3],
            "beat": beat or "point",
            "timestamp_sec": round(mid_ts, 2) if mid_ts is not None else None,
        })

    if not middle_raw:
        kps = [str(k).strip() for k in (pack.get("key_points") or []) if str(k).strip()]
        if not kps:
            kps = [c.strip() for c in _SENTENCE_SPLIT_RE.split(str(pack.get("narration_script") or "")) if len(c.strip()) >= 6]
        for idx, kp in enumerate(kps[:point_budget], start=1):
            middle_raw.append({
                "headline": f"核心要点 0{idx}",
                "bullets": [kp],
                "beat": f"point_{idx}",
                "timestamp_sec": None,
            })

    for idx, item in enumerate(middle_raw[:point_budget], start=1):
        slides.append({
            "slide_index": len(slides) + 1,
            "kind": "point",
            "eyebrow": f"STEP {idx:02d}",
            "badge": str(item.get("beat") or "KEY POINT").upper()[:12],
            "headline": item["headline"],
            "subtitle": "",
            "bullets": item["bullets"],
            "timestamp_sec": item.get("timestamp_sec"),
        })

    # Final checklist + CTA slide
    checklist = [s["headline"] for s in slides[1:4] if s.get("headline")]
    if not checklist:
        checklist = [topic]
    cta_line = str(xhs.get("pinned_comment") or bili.get("pinned_comment") or pack.get("outro_card") or "收藏备用，评论区交流你的实操经验。").strip()
    hashtags = list(xhs.get("hashtags") or bili.get("hashtags") or [f"#{topic[:12]}"])[:5]

    slides.append({
        "slide_index": len(slides) + 1,
        "kind": "cta",
        "eyebrow": "SUMMARY & CHECKLIST",
        "badge": "收藏清单",
        "headline": "一图复习核心步骤",
        "subtitle": cta_line,
        "bullets": checklist,
        "hashtags": hashtags,
        "timestamp_sec": None,
    })
    return slides


def _render_slide_image(
    slide: dict[str, Any],
    total_slides: int,
    out_path: Path,
    *,
    width: int,
    height: int,
    theme_key: str,
    brand_tag: str,
    bg_image: Path | None = None,
    inset_image: Path | None = None,
) -> dict[str, Any]:
    theme_cfg = COVER_THEMES.get(theme_key, COVER_THEMES["obsidian_gold"])
    accent = _parse_hex_rgb(theme_cfg["accent_hex"])
    canvas = _build_card_canvas(width, height, theme_cfg, accent, bg_image=bg_image)
    draw = ImageDraw.Draw(canvas)

    pad_x = int(width * 0.085)
    top_y = int(height * 0.078)
    kind = slide["kind"]
    idx = int(slide["slide_index"])

    f_eyebrow = _find_cjk_font(28)
    f_badge = _find_cjk_font(24)
    f_h1 = _find_cjk_font(74 if kind == "cover" else 56)
    f_body = _find_cjk_font(36 if height >= 1200 else 32)
    f_sub = _find_cjk_font(30)
    f_foot = _find_cjk_font(24)

    # Top eyebrow pill + slide counter
    eyebrow = str(slide.get("eyebrow") or brand_tag).upper()[:24]
    eb = draw.textbbox((0, 0), eyebrow, font=f_eyebrow)
    ew, eh = eb[2] - eb[0], eb[3] - eb[1]
    draw.rounded_rectangle([pad_x, top_y, pad_x + ew + 34, top_y + eh + 20], radius=10, fill=accent)
    draw.text((pad_x + 17, top_y + 8), eyebrow, font=f_eyebrow, fill=theme_cfg["pill_fg"])

    counter_txt = f"{idx:02d} / {total_slides:02d}"
    cb = draw.textbbox((0, 0), counter_txt, font=f_badge)
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    cx1 = width - pad_x
    cx0 = cx1 - cw - 30
    draw.rounded_rectangle([cx0, top_y, cx1, top_y + ch + 20], radius=10, fill=(22, 26, 36), outline=accent, width=2)
    draw.text((cx0 + 15, top_y + 8), counter_txt, font=f_badge, fill=(246, 240, 228))

    if kind == "cover":
        head_y = int(height * 0.44)
        lines = _wrap_cjk_lines(slide["headline"], max_units=11.0, max_lines=3)
        step = 94
        bar_h = max(84, step * len(lines) - 10)
        draw.rectangle([pad_x, head_y + 8, pad_x + 12, head_y + bar_h], fill=accent)
        for i, ln in enumerate(lines):
            ly = head_y + i * step
            draw.text((pad_x + 34 + 3, ly + 4), ln, font=f_h1, fill=(8, 10, 14))
            draw.text((pad_x + 34, ly), ln, font=f_h1, fill=(250, 247, 240))
        sub_lines = _wrap_cjk_lines(slide.get("subtitle") or "", max_units=20.0, max_lines=3)
        sy = head_y + bar_h + 42
        for i, sln in enumerate(sub_lines):
            draw.text((pad_x + 34, sy + i * 44), sln, font=f_sub, fill=accent)
    else:
        head_y = int(height * 0.165)
        h_lines = _wrap_cjk_lines(slide["headline"], max_units=14.0, max_lines=2)
        h_step = 72
        draw.rectangle([pad_x, head_y + 6, pad_x + 10, head_y + h_step * max(1, len(h_lines)) - 8], fill=accent)
        for i, ln in enumerate(h_lines):
            draw.text((pad_x + 28, head_y + i * h_step), ln, font=f_h1, fill=(250, 247, 240))
        cur_y = head_y + h_step * max(1, len(h_lines)) + 34

        # Optional framed real video keyframe preview on point slides
        if inset_image and inset_image.is_file() and kind == "point":
            box_w = width - pad_x * 2
            box_h = int(box_w * 9 / 16)
            max_box_h = int(height * 0.34)
            if box_h > max_box_h:
                box_h = max_box_h
            with Image.open(inset_image) as raw_in:
                src = raw_in.convert("RGB")
                ratio = max(box_w / src.width, box_h / src.height)
                rsz = src.resize((max(1, int(src.width * ratio)), max(1, int(src.height * ratio))), Image.Resampling.LANCZOS)
                lx = (rsz.width - box_w) // 2
                ty = (rsz.height - box_h) // 2
                crop = rsz.crop((lx, ty, lx + box_w, ty + box_h))
            canvas.paste(crop, (pad_x, cur_y))
            draw.rounded_rectangle([pad_x, cur_y, pad_x + box_w, cur_y + box_h], radius=14, outline=accent, width=3)
            cur_y += box_h + 36

        # Structured bullets card
        bullets = slide.get("bullets") or []
        for b_idx, bullet in enumerate(bullets[:4], start=1):
            b_lines = _wrap_cjk_lines(bullet, max_units=20.0, max_lines=3)
            card_h = max(84, 34 + len(b_lines) * 48)
            if cur_y + card_h > height - int(height * 0.17):
                break
            draw.rounded_rectangle([pad_x, cur_y, width - pad_x, cur_y + card_h], radius=16, fill=(20, 25, 36), outline=(42, 52, 72), width=2)
            marker = f"0{b_idx}" if kind == "cta" else "▸"
            draw.text((pad_x + 24, cur_y + 20), marker, font=f_body, fill=accent)
            for li, bln in enumerate(b_lines):
                draw.text((pad_x + 76, cur_y + 18 + li * 48), bln, font=f_body, fill=(238, 241, 248))
            cur_y += card_h + 20

        if kind == "cta" and slide.get("subtitle"):
            cta_lines = _wrap_cjk_lines(slide["subtitle"], max_units=22.0, max_lines=3)
            for li, cln in enumerate(cta_lines):
                if cur_y + 42 < height - int(height * 0.13):
                    draw.text((pad_x, cur_y), cln, font=f_sub, fill=accent)
                    cur_y += 42
        if kind == "cta" and slide.get("hashtags"):
            tag_str = "  ".join(str(t) for t in slide["hashtags"][:4])
            if cur_y + 36 < height - int(height * 0.11):
                draw.text((pad_x, cur_y + 8), tag_str[:46], font=f_foot, fill=(160, 174, 196))

    # Footer progress bar + swipe cue
    foot_y = height - int(height * 0.088)
    bar_w = width - pad_x * 2
    draw.rounded_rectangle([pad_x, foot_y, pad_x + bar_w, foot_y + 8], radius=4, fill=(32, 38, 52))
    fill_w = max(24, int(bar_w * (idx / max(1, total_slides))))
    draw.rounded_rectangle([pad_x, foot_y, pad_x + fill_w, foot_y + 8], radius=4, fill=accent)
    cue = "已到末页 · 点赞收藏不迷路" if idx == total_slides else "← 左滑查看下一步"
    draw.text((pad_x, foot_y + 20), brand_tag[:22], font=f_foot, fill=(148, 163, 184))
    cb2 = draw.textbbox((0, 0), cue, font=f_foot)
    draw.text((width - pad_x - (cb2[2] - cb2[0]), foot_y + 20), cue, font=f_foot, fill=accent)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="JPEG", quality=92, optimize=True)
    return {
        "slide_index": idx,
        "kind": kind,
        "file": out_path.name,
        "width": width,
        "height": height,
        "headline": slide["headline"],
        "has_video_inset": bool(inset_image and inset_image.is_file()),
        "bytes": out_path.stat().st_size,
        "sha256": _sha256_file(out_path),
    }


def _render_contact_sheet(slide_paths: list[Path], out_path: Path) -> dict[str, Any] | None:
    if not slide_paths:
        return None
    thumb_w = 360
    with Image.open(slide_paths[0]) as first:
        thumb_h = max(200, int(thumb_w * first.height / max(1, first.width)))
    cols = min(4, len(slide_paths))
    rows = (len(slide_paths) + cols - 1) // cols
    gap = 20
    sheet = Image.new("RGB", (cols * thumb_w + (cols + 1) * gap, rows * thumb_h + (rows + 1) * gap), (11, 14, 21))
    for i, sp in enumerate(slide_paths):
        r, c = divmod(i, cols)
        with Image.open(sp) as im:
            tile = im.convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (gap + c * (thumb_w + gap), gap + r * (thumb_h + gap)))
    sheet.save(out_path, format="JPEG", quality=90, optimize=True)
    return {"file": out_path.name, "width": sheet.width, "height": sheet.height, "bytes": out_path.stat().st_size, "sha256": _sha256_file(out_path)}


def generate_social_carousel(
    source_path: str | Path,
    output_dir: str | Path | None = None,
    *,
    aspect: str = "3:4",
    theme: str = "obsidian_gold",
    max_slides: int = 7,
    include_video_frames: bool = True,
) -> dict[str, Any]:
    """Generate a ready-to-publish multi-slide Xiaohongshu / WeChat / Bilibili editorial carousel."""
    src = Path(source_path).resolve()
    if src.is_dir():
        pack_path = src / "creative_pack.json"
        base_dir = src
    else:
        pack_path = src
        base_dir = src.parent
    if not pack_path.is_file():
        raise FileNotFoundError(f"creative_pack.json not found: {pack_path}")

    pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
    out_root = Path(output_dir).resolve() if output_dir else (base_dir / "carousel_kit")
    out_root.mkdir(parents=True, exist_ok=True)

    is_square = str(aspect or "3:4").strip() in {"1:1", "square"}
    width, height = (1080, 1080) if is_square else (1080, 1440)
    theme_key = str(theme or "obsidian_gold").strip().lower()
    if theme_key not in COVER_THEMES:
        theme_key = "obsidian_gold"
    brand_tag = str(pack.get("brand_tag") or "MUSE STUDIO").strip()

    # Locate optional companion video for hero backdrop + per-scene insets
    video_cand: Path | None = None
    if include_video_frames:
        for cand in (
            *(sorted((base_dir / "landscape_720p").glob("*.mp4")) if (base_dir / "landscape_720p").is_dir() else []),
            *(sorted((base_dir / "portrait_720p").glob("*.mp4")) if (base_dir / "portrait_720p").is_dir() else []),
            *sorted(base_dir.glob("*.mp4")),
        ):
            if cand.is_file() and cand.stat().st_size > 4096:
                video_cand = cand
                break

    ffmpeg = _resolve_ffmpeg() if video_cand else None
    plan = build_carousel_plan(pack, max_slides=max_slides)
    rendered_slides: list[dict[str, Any]] = []
    slide_paths: list[Path] = []
    checksum_lines: list[str] = []
    tmp_files: list[Path] = []

    try:
        cover_bg: Path | None = None
        if video_cand and ffmpeg:
            hero_tmp = out_root / "._carousel_hero.jpg"
            tmp_files.append(hero_tmp)
            cover_bg, _ = select_best_hero_frame(video_cand, hero_tmp, ffmpeg_path=ffmpeg)

        for slide in plan:
            idx = int(slide["slide_index"])
            kind = slide["kind"]
            out_img = out_root / f"slide_{idx:02d}_{kind}.jpg"
            inset_img: Path | None = None
            if kind == "point" and video_cand and ffmpeg and slide.get("timestamp_sec") is not None:
                in_tmp = out_root / f"._inset_{idx:02d}.jpg"
                tmp_files.append(in_tmp)
                inset_img = _extract_frame_at(video_cand, float(slide["timestamp_sec"]), in_tmp, ffmpeg)

            meta = _render_slide_image(
                slide,
                len(plan),
                out_img,
                width=width,
                height=height,
                theme_key=theme_key,
                brand_tag=brand_tag,
                bg_image=cover_bg if kind == "cover" else None,
                inset_image=inset_img,
            )
            rendered_slides.append(meta)
            slide_paths.append(out_img)
            checksum_lines.append(f"{meta['sha256']}  {meta['file']}")
    finally:
        for tf in tmp_files:
            tf.unlink(missing_ok=True)

    sheet_path = out_root / "CAROUSEL_CONTACT_SHEET.jpg"
    sheet_meta = _render_contact_sheet(slide_paths, sheet_path)
    if sheet_meta:
        checksum_lines.append(f"{sheet_meta['sha256']}  {sheet_meta['file']}")

    # Export ready-to-paste Xiaohongshu / Bilibili Dynamic post markdown
    platforms = pack.get("platforms") or {}
    xhs = platforms.get("xiaohongshu") if isinstance(platforms.get("xiaohongshu"), dict) else {}
    post_lines = [
        f"# 图文滑卡发布包：{pack.get('topic') or pack_path.parent.name}",
        "",
        f"- **画幅规格**：`{'1:1' if is_square else '3:4'}`（{width}x{height}）｜**主题**：`{theme_key}`｜**总页数**：{len(rendered_slides)}",
        f"- **总览拼图**：`{sheet_path.name}`",
        "",
        "## 小红书 / B站动态推荐正文",
        "",
        f"**标题**：{xhs.get('selected_title') or plan[0]['headline']}",
        "",
        str(xhs.get("description") or pack.get("narration_script") or ""),
        "",
        "## 逐页图卡与 Alt-Text 清单",
        "",
        "| 页码 | 文件 | 类型 | 标题 | 实景插图 |",
        "|---|---|---|---|---|",
    ]
    for s in rendered_slides:
        post_lines.append(f"| {s['slide_index']:02d} | `{s['file']}` | `{s['kind']}` | {s['headline']} | {'是' if s['has_video_inset'] else '纯排版'} |")
    post_md = out_root / "CAROUSEL_POST.md"
    post_md.write_text("\n".join(post_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(post_md)}  {post_md.name}")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_pack": str(pack_path),
        "source_video_used": str(video_cand) if video_cand else None,
        "aspect": "1:1" if is_square else "3:4",
        "theme": theme_key,
        "slides_count": len(rendered_slides),
        "contact_sheet": sheet_meta,
        "post_md": post_md.name,
        "slides": rendered_slides,
    }
    man_path = out_root / "carousel_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest
