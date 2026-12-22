"""Non-destructive video branding engine: translucent corner watermark, timed lower-third & closing CTA banner.

Renders crisp anti-aliased RGBA CJK PNG overlays via Pillow (immune to Windows FFmpeg drawtext font
escaping issues) and composites them onto any 16:9 or 9:16 MP4 using hardware-first `h264_amf`
encoding (`libx264` fallback) while copying the audio stream bit-for-bit (`-c:a copy`) to preserve
EBU R128 broadcast loudness mastering untouched.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from muse.creative_cover_studio import COVER_THEMES, _find_cjk_font, _parse_hex_rgb
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


@lru_cache(maxsize=8)
def _resolve_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _probe_video(mp4_path: Path, ffprobe: str | None) -> dict[str, Any]:
    if not ffprobe:
        return {"width": 1280, "height": 720, "duration": 30.0}
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "json",
            str(mp4_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
        timeout=15,
    )
    if res.returncode != 0:
        return {"width": 1280, "height": 720, "duration": 30.0}
    payload = json.loads(res.stdout or "{}")
    st = (payload.get("streams") or [{}])[0]
    dur = float((payload.get("format") or {}).get("duration") or 30.0)
    return {
        "width": int(st.get("width") or 1280),
        "height": int(st.get("height") or 720),
        "duration": max(1.0, round(dur, 2)),
    }


def _resolve_source_video(target: Path) -> tuple[Path, Path, dict[str, Any]]:
    pack: dict[str, Any] = {}
    if target.is_file():
        cand_pack = target.parent / "creative_pack.json"
        if not cand_pack.is_file():
            cand_pack = target.parent.parent / "creative_pack.json"
        if cand_pack.is_file():
            try:
                pack = json.loads(cand_pack.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                record_suppressed_error("creative_video_branding._resolve_source_video", exc)
                pack = {}
        return target, target.parent / "branded_video", pack

    if not target.is_dir():
        raise FileNotFoundError(f"Target video or delivery directory not found: {target}")
    if (target / "creative_pack.json").is_file():
        try:
            pack = json.loads((target / "creative_pack.json").read_text(encoding="utf-8-sig"))
        except Exception as exc:
            record_suppressed_error("creative_video_branding._resolve_source_video", exc)
            pack = {}

    for cand in (
        *(sorted((target / "audio_master").glob("*_mastered.mp4")) if (target / "audio_master").is_dir() else []),
        target / "series_compilation_16x9.mp4",
        *(sorted((target / "landscape_720p").glob("*.mp4")) if (target / "landscape_720p").is_dir() else []),
        *sorted(target.glob("*.mp4")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            return cand, target / "branded_video", pack
    raise FileNotFoundError(f"No MP4 video found in directory: {target}")


def _render_watermark_png(
    brand_tag: str,
    theme_cfg: dict[str, Any],
    accent: tuple[int, int, int],
    out_path: Path,
    *,
    is_portrait: bool,
) -> Path:
    font = _find_cjk_font(22 if is_portrait else 24)
    label = str(brand_tag or "MUSE STUDIO").strip().upper()[:24]
    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    d0 = ImageDraw.Draw(dummy)
    bb = d0.textbbox((0, 0), label, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 20, 10
    w, h = tw + pad_x * 2 + 16, th + pad_y * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bg = theme_cfg["bg_base"]
    draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=10, fill=(bg[0], bg[1], bg[2], 188), outline=(accent[0], accent[1], accent[2], 220), width=2)
    draw.ellipse([12, h // 2 - 5, 22, h // 2 + 5], fill=(accent[0], accent[1], accent[2], 245))
    draw.text((30, pad_y - 2), label, font=font, fill=(248, 245, 238, 240))
    img.save(out_path, format="PNG")
    return out_path


def _render_banner_png(
    title: str,
    subtitle: str,
    theme_cfg: dict[str, Any],
    accent: tuple[int, int, int],
    out_path: Path,
    *,
    max_width: int,
    is_cta: bool = False,
) -> Path:
    f_main = _find_cjk_font(28 if not is_cta else 26)
    f_sub = _find_cjk_font(20)
    t_txt = str(title or "").strip()[:26]
    s_txt = str(subtitle or "").strip()[:36]

    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    d0 = ImageDraw.Draw(dummy)
    tb = d0.textbbox((0, 0), t_txt, font=f_main)
    sb = d0.textbbox((0, 0), s_txt, font=f_sub) if s_txt else (0, 0, 0, 0)
    content_w = max(tb[2] - tb[0], sb[2] - sb[0])
    w = min(max_width, max(280, content_w + 64))
    h = 90 if s_txt else 60

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bg = theme_cfg["bg_base"]
    draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=14, fill=(bg[0], bg[1], bg[2], 218), outline=(accent[0], accent[1], accent[2], 225), width=2)
    draw.rounded_rectangle([12, 12, 20, h - 12], radius=4, fill=(accent[0], accent[1], accent[2], 255))
    draw.text((34, 14 if s_txt else 16), t_txt, font=f_main, fill=(250, 247, 240, 250))
    if s_txt:
        draw.text((34, 52), s_txt, font=f_sub, fill=(accent[0], accent[1], accent[2], 240))
    img.save(out_path, format="PNG")
    return out_path


def apply_video_branding(
    target_path: str | Path,
    *,
    output_dir: str | Path | None = None,
    brand_tag: str | None = None,
    lower_third_title: str | None = None,
    lower_third_subtitle: str | None = None,
    cta_text: str | None = None,
    theme: str = "obsidian_gold",
    corner: str = "top_right",
) -> dict[str, Any]:
    """Composite corner brand pill, timed opening lower-third & closing CTA banner onto MP4 (audio stream copied)."""
    ffmpeg = _resolve_bin("ffmpeg")
    ffprobe = _resolve_bin("ffprobe")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for video branding")

    src_mp4, default_out, pack = _resolve_source_video(Path(target_path).resolve())
    out_root = Path(output_dir).resolve() if output_dir else default_out
    out_root.mkdir(parents=True, exist_ok=True)

    meta = _probe_video(src_mp4, ffprobe)
    w, h, dur = meta["width"], meta["height"], meta["duration"]
    is_portrait = h > w

    theme_key = str(theme or "obsidian_gold").strip().lower()
    theme_cfg = COVER_THEMES.get(theme_key, COVER_THEMES["obsidian_gold"])
    accent = _parse_hex_rgb(theme_cfg["accent_hex"])

    eff_brand = str(brand_tag or pack.get("brand_tag") or "MUSE STUDIO").strip()
    eff_lt_title = str(lower_third_title or pack.get("title_card") or pack.get("topic") or src_mp4.stem).strip()
    eff_lt_sub = str(lower_third_subtitle or pack.get("audience") or "Muse Creator Studio 原创实测").strip()
    eff_cta = str(cta_text or pack.get("outro_card") or "点赞收藏 · 评论区交流实操参数").strip()

    wm_png = out_root / "._wm_badge.png"
    lt_png = out_root / "._lower_third.png"
    cta_png = out_root / "._cta_banner.png"
    out_mp4 = out_root / f"{src_mp4.stem}_branded.mp4"

    # Safe margins (portrait avoids top status bar & bottom caption/action rail)
    margin_x = int(w * 0.045)
    top_y = int(h * (0.08 if is_portrait else 0.045))
    bottom_y = int(h * (0.76 if is_portrait else 0.80))

    corner_key = str(corner or "top_right").strip().lower()
    if corner_key == "top_left":
        wm_pos = f"{margin_x}:{top_y}"
    elif corner_key == "bottom_left":
        wm_pos = f"{margin_x}:H-h-{top_y}"
    elif corner_key == "bottom_right":
        wm_pos = f"W-w-{margin_x}:H-h-{top_y}"
    else:
        corner_key = "top_right"
        wm_pos = f"W-w-{margin_x}:{top_y}"

    lt_start = round(min(1.0, dur * 0.15), 2)
    lt_end = round(min(max(lt_start + 1.5, 6.0), dur * 0.55), 2)
    cta_start = round(max(lt_end + 0.3, dur - min(4.5, dur * 0.30)), 2)

    try:
        _render_watermark_png(eff_brand, theme_cfg, accent, wm_png, is_portrait=is_portrait)
        _render_banner_png(eff_lt_title, eff_lt_sub, theme_cfg, accent, lt_png, max_width=int(w * 0.82), is_cta=False)
        _render_banner_png(eff_cta, eff_brand, theme_cfg, accent, cta_png, max_width=int(w * 0.84), is_cta=True)

        fc = (
            f"[0:v][1:v]overlay={wm_pos}[v1];"
            f"[v1][2:v]overlay={margin_x}:{bottom_y}:enable='between(t,{lt_start:.2f},{lt_end:.2f})'[v2];"
            f"[v2][3:v]overlay=(W-w)/2:{bottom_y}:enable='gte(t,{cta_start:.2f})',format=yuv420p[vout]"
        )

        used_encoder = "h264_amf"
        amf_cmd = [
            ffmpeg, "-y",
            "-i", str(src_mp4),
            "-i", str(wm_png),
            "-i", str(lt_png),
            "-i", str(cta_png),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "0:a?",
            "-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "22", "-qp_p", "24",
            "-c:a", "copy", "-movflags", "+faststart", str(out_mp4),
        ]
        res = subprocess.run(amf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
            used_encoder = "libx264"
            x264_cmd = [
                ffmpeg, "-y",
                "-i", str(src_mp4),
                "-i", str(wm_png),
                "-i", str(lt_png),
                "-i", str(cta_png),
                "-filter_complex", fc,
                "-map", "[vout]", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-c:a", "copy", "-movflags", "+faststart", str(out_mp4),
            ]
            subprocess.run(x264_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    finally:
        wm_png.unlink(missing_ok=True)
        lt_png.unlink(missing_ok=True)
        cta_png.unlink(missing_ok=True)

    dec = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    full_decode_ok = dec.returncode == 0 and not dec.stderr.strip()
    mp4_sha = _sha256_file(out_mp4)
    checksum_lines = [f"{mp4_sha}  {out_mp4.name}"]

    md_lines = [
        f"# 频道品牌包装与角标封装报告：{src_mp4.name}",
        "",
        f"- **输出成品**：`{out_mp4.name}`（{w}x{h}，{round(out_mp4.stat().st_size / (1024 * 1024), 2)} MB）",
        f"- **视频编码器**：`{used_encoder}`｜**音频流处理**：`copy`（无损保留原响度母带）｜**解码核验**：`{'PASS' if full_decode_ok else 'CHECK'}`",
        f"- **品牌角标**：`{eff_brand}`（位置 `{corner_key}`，主题 `{theme_key}`）",
        f"- **开场信息条 (Lower-Third)**：`{lt_start}s – {lt_end}s` · `{eff_lt_title}`",
        f"- **片尾互动条 (CTA Banner)**：`{cta_start}s – {dur}s` · `{eff_cta}`",
        "",
    ]
    md_path = out_root / "BRANDING_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest = {
        "branded_at": datetime.now(timezone.utc).isoformat(),
        "source_video": str(src_mp4),
        "output_video": out_mp4.name,
        "width": w,
        "height": h,
        "duration_sec": dur,
        "bytes": out_mp4.stat().st_size,
        "sha256": mp4_sha,
        "used_encoder": used_encoder,
        "audio_stream_copied": True,
        "full_decode_ok": full_decode_ok,
        "theme": theme_key,
        "corner": corner_key,
        "brand_tag": eff_brand,
        "lower_third": {"title": eff_lt_title, "subtitle": eff_lt_sub, "start_sec": lt_start, "end_sec": lt_end},
        "cta_banner": {"text": eff_cta, "start_sec": cta_start, "end_sec": dur},
        "report_md": md_path.name,
    }
    man_path = out_root / "branding_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="muse brand-video",
        description="Composite non-destructive CJK corner watermark, lower-third & CTA banner onto MP4 (audio stream copied).",
    )
    parser.add_argument("target_path", help="Delivery directory or MP4 file path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <target_dir>/branded_video)")
    parser.add_argument("--brand-tag", default=None, help="Corner watermark brand text")
    parser.add_argument("--title", default=None, help="Opening lower-third headline")
    parser.add_argument("--subtitle", default=None, help="Opening lower-third subtitle")
    parser.add_argument("--cta", default=None, help="Closing CTA banner text")
    parser.add_argument("--theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold")
    parser.add_argument("--corner", choices=("top_right", "top_left", "bottom_right", "bottom_left"), default="top_right")
    args = parser.parse_args(argv)
    res = apply_video_branding(
        args.target_path,
        output_dir=args.output_dir,
        brand_tag=args.brand_tag,
        lower_third_title=args.title,
        lower_third_subtitle=args.subtitle,
        cta_text=args.cta,
        theme=args.theme,
        corner=args.corner,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
