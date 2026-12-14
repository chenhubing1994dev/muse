"""Branded Intro/Outro Bumper Synthesizer & Seamless Concat Packager with SRT Timestamp Shifting.

Synthesizes resolution-matched CJK Pillow Intro & Outro cards with gentle harmonic chime audio,
concatenates `[intro][main][outro]` seamlessly via FFmpeg (`h264_amf` hardware-first with `libx264`
fallback), shifts companion `subtitles.srt` timestamps by `+intro_sec`, verifies full decode, and
exports `BUMPER_PACKAGE_REPORT.md`, `bumper_manifest.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from muse.creative_cover_studio import COVER_THEMES, _find_cjk_font, _parse_hex_rgb
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_SRT_CUE_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})"
)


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
        return {"width": 1280, "height": 720, "fps": 25.0, "duration_sec": 30.0}
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate:format=duration",
            "-of", "json",
            str(mp4_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return {"width": 1280, "height": 720, "fps": 25.0, "duration_sec": 30.0}
    payload = json.loads(res.stdout or "{}")
    st = (payload.get("streams") or [{}])[0]
    dur = float((payload.get("format") or {}).get("duration") or 30.0)
    fps = 25.0
    rfr = str(st.get("r_frame_rate") or "25/1")
    if "/" in rfr:
        num, den = rfr.split("/", 1)
        try:
            fps = max(15.0, min(60.0, float(num) / max(1.0, float(den))))
        except Exception:
            fps = 25.0
    return {
        "width": int(st.get("width") or 1280),
        "height": int(st.get("height") or 720),
        "fps": round(fps, 3),
        "duration_sec": max(1.0, round(dur, 2)),
    }


def _resolve_source_and_srt(target: Path) -> tuple[Path, Path | None, Path, dict[str, Any]]:
    pack: dict[str, Any] = {}
    if target.is_file():
        for cp in (target.parent / "creative_pack.json", target.parent.parent / "creative_pack.json"):
            if cp.is_file():
                try:
                    pack = json.loads(cp.read_text(encoding="utf-8-sig"))
                except Exception as exc:
                    record_suppressed_error("creative_intro_outro._resolve_source_and_srt", exc)
                    pack = {}
                break
        srt = target.parent / "subtitles.srt"
        return target, srt if srt.is_file() else None, target.parent / "bumper_packaged", pack

    if not target.is_dir():
        raise FileNotFoundError(f"Target video or delivery directory not found: {target}")
    if (target / "creative_pack.json").is_file():
        try:
            pack = json.loads((target / "creative_pack.json").read_text(encoding="utf-8-sig"))
        except Exception as exc:
            record_suppressed_error("creative_intro_outro._resolve_source_and_srt", exc)
            pack = {}

    src_mp4 = None
    for cand in (
        *(sorted((target / "branded_video").glob("*_branded.mp4")) if (target / "branded_video").is_dir() else []),
        *(sorted((target / "bgm_mixed").glob("*_bgm.mp4")) if (target / "bgm_mixed").is_dir() else []),
        *(sorted((target / "audio_master").glob("*_mastered.mp4")) if (target / "audio_master").is_dir() else []),
        *(sorted((target / "landscape_720p").glob("*.mp4")) if (target / "landscape_720p").is_dir() else []),
        *sorted(target.glob("*.mp4")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            src_mp4 = cand
            break
    if src_mp4 is None:
        raise FileNotFoundError(f"No playable MP4 video found under: {target}")

    srt_cand = None
    for s in (target / "landscape_720p" / "subtitles.srt", target / "subtitles.srt"):
        if s.is_file():
            srt_cand = s
            break
    return src_mp4, srt_cand, target / "bumper_packaged", pack


def _render_card_png(
    out_path: Path,
    *,
    width: int,
    height: int,
    theme_cfg: dict[str, Any],
    accent: tuple[int, int, int],
    brand_tag: str,
    headline: str,
    subtitle: str,
    is_outro: bool,
) -> Path:
    bg = theme_cfg["bg_base"]
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    pad = max(24, int(min(width, height) * 0.06))

    # Subtle framing border & accent bar
    draw.rounded_rectangle(
        [pad, pad, width - pad, height - pad],
        radius=20,
        outline=(accent[0], accent[1], accent[2]),
        width=3,
    )
    bar_w = max(80, int(width * 0.16))
    draw.rounded_rectangle(
        [(width - bar_w) // 2, int(height * 0.24), (width + bar_w) // 2, int(height * 0.24) + 6],
        radius=3,
        fill=accent,
    )

    f_tag = _find_cjk_font(max(18, int(min(width, height) * 0.036)))
    f_main = _find_cjk_font(max(26, int(min(width, height) * 0.068)))
    f_sub = _find_cjk_font(max(16, int(min(width, height) * 0.034)))

    def _center_text(y: int, txt: str, font: Any, fill: tuple[int, int, int]) -> None:
        clean = txt.strip()[:34]
        bb = draw.textbbox((0, 0), clean, font=font)
        tw = bb[2] - bb[0]
        draw.text(((width - tw) // 2, y), clean, font=font, fill=fill)

    _center_text(int(height * 0.30), f"◆  {brand_tag.upper()}  ◆", f_tag, accent)
    _center_text(int(height * 0.44), headline, f_main, (250, 247, 240))
    _center_text(
        int(height * 0.62),
        subtitle if subtitle else ("感谢观看 · 点赞收藏订阅更新" if is_outro else "原创实测 · 本地全链路工作流"),
        f_sub,
        (195, 206, 222),
    )
    img.save(out_path, format="PNG")
    return out_path


def shift_srt_timestamps(srt_text: str, offset_sec: float) -> str:
    """Shift every SRT cue timestamp forward by `offset_sec` seconds."""
    offset_ms = max(0, int(round(offset_sec * 1000.0)))

    def _fmt(total_ms: int) -> str:
        hrs, rem = divmod(total_ms, 3600000)
        mins, rem = divmod(rem, 60000)
        secs, ms = divmod(rem, 1000)
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"

    def _repl(m: re.Match[str]) -> str:
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in m.groups())
        t1 = (((h1 * 60 + m1) * 60 + s1) * 1000 + ms1) + offset_ms
        t2 = (((h2 * 60 + m2) * 60 + s2) * 1000 + ms2) + offset_ms
        return f"{_fmt(t1)} --> {_fmt(t2)}"

    return _SRT_CUE_RE.sub(_repl, srt_text)


def package_video_with_bumpers(
    target_path: str | Path,
    *,
    intro_sec: float = 2.5,
    outro_sec: float = 3.0,
    theme: str = "obsidian_gold",
    brand_tag: str | None = None,
    intro_title: str | None = None,
    intro_subtitle: str | None = None,
    outro_cta: str | None = None,
    shift_subtitles: bool = True,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Synthesize matching Intro/Outro bumpers, concatenate `[intro][main][outro]`, and shift SRT cues."""
    ffmpeg = _resolve_bin("ffmpeg")
    ffprobe = _resolve_bin("ffprobe")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for intro/outro bumper packaging")

    src_mp4, srt_path, default_out, pack = _resolve_source_and_srt(Path(target_path).resolve())
    out_root = Path(output_dir).resolve() if output_dir is not None else default_out
    out_root.mkdir(parents=True, exist_ok=True)

    meta = _probe_video(src_mp4, ffprobe)
    w, h, fps, main_dur = meta["width"], meta["height"], meta["fps"], meta["duration_sec"]
    in_dur = max(1.0, min(8.0, float(intro_sec)))
    out_dur = max(1.0, min(8.0, float(outro_sec)))

    theme_key = str(theme or "obsidian_gold").strip().lower()
    theme_cfg = COVER_THEMES.get(theme_key, COVER_THEMES["obsidian_gold"])
    accent = _parse_hex_rgb(theme_cfg["accent_hex"])

    eff_brand = str(brand_tag or pack.get("brand_tag") or "MUSE STUDIO").strip()
    eff_title = str(intro_title or pack.get("title_card") or pack.get("topic") or src_mp4.stem).strip()
    eff_sub = str(intro_subtitle or pack.get("audience") or "原创实测 · 全链路创作工作流").strip()
    eff_cta = str(outro_cta or pack.get("outro_card") or "点赞收藏 · 评论区领完整参数").strip()

    intro_png = out_root / "._intro_card.png"
    outro_png = out_root / "._outro_card.png"
    out_mp4 = out_root / f"{src_mp4.stem}_packaged.mp4"

    try:
        _render_card_png(
            intro_png, width=w, height=h, theme_cfg=theme_cfg, accent=accent,
            brand_tag=eff_brand, headline=eff_title, subtitle=eff_sub, is_outro=False,
        )
        _render_card_png(
            outro_png, width=w, height=h, theme_cfg=theme_cfg, accent=accent,
            brand_tag=eff_brand, headline=eff_cta, subtitle="感谢观看 · 下期实战拆解见", is_outro=True,
        )

        intro_fade_out = max(0.3, round(in_dur - 0.5, 2))
        outro_fade_out = max(0.3, round(out_dur - 0.6, 2))
        fc = (
            f"[0:v]fps={fps},scale={w}:{h},setsar=1,fade=t=in:st=0:d=0.45,fade=t=out:st={intro_fade_out}:d=0.45,format=yuv420p[v0];"
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:st=0:d=0.25,afade=t=out:st={intro_fade_out}:d=0.45,volume=-14dB[a0];"
            f"[2:v]fps={fps},scale={w}:{h},setsar=1,format=yuv420p[v1];"
            "[2:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
            f"[3:v]fps={fps},scale={w}:{h},setsar=1,fade=t=in:st=0:d=0.45,fade=t=out:st={outro_fade_out}:d=0.55,format=yuv420p[v2];"
            f"[4:a]aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:st=0:d=0.35,afade=t=out:st={outro_fade_out}:d=0.55,volume=-16dB[a2];"
            "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[vout][aout]"
        )
        in_expr = "0.18*sin(2*PI*523.25*t)*exp(-1.4*t)+0.14*sin(2*PI*659.25*t)*exp(-1.2*t)"
        out_expr = "0.15*sin(2*PI*392.00*t)+0.11*sin(2*PI*493.88*t)+0.09*sin(2*PI*587.33*t)"
        base_inputs = [
            "-loop", "1", "-t", f"{in_dur:.2f}", "-i", str(intro_png),
            "-f", "lavfi", "-i", f"aevalsrc={in_expr}|{in_expr}:s=48000:d={in_dur:.2f}",
            "-i", str(src_mp4),
            "-loop", "1", "-t", f"{out_dur:.2f}", "-i", str(outro_png),
            "-f", "lavfi", "-i", f"aevalsrc={out_expr}|{out_expr}:s=48000:d={out_dur:.2f}",
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[aout]",
        ]

        used_encoder = "h264_amf"
        amf_cmd = [
            ffmpeg, "-y", *base_inputs,
            "-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "22", "-qp_p", "24",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
        ]
        res = subprocess.run(amf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
            used_encoder = "libx264"
            x264_cmd = [
                ffmpeg, "-y", *base_inputs,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
            ]
            subprocess.run(x264_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    finally:
        intro_png.unlink(missing_ok=True)
        outro_png.unlink(missing_ok=True)

    dec = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", check=False,
    )
    full_decode_ok = dec.returncode == 0 and not dec.stderr.strip()
    final_meta = _probe_video(out_mp4, ffprobe)
    mp4_sha = _sha256_file(out_mp4)
    checksum_lines = [f"{mp4_sha}  {out_mp4.name}"]

    shifted_srt_name = None
    if shift_subtitles and srt_path is not None and srt_path.is_file():
        shifted_path = out_root / "subtitles_shifted.srt"
        shifted_path.write_text(shift_srt_timestamps(srt_path.read_text(encoding="utf-8-sig"), in_dur), encoding="utf-8")
        shifted_srt_name = shifted_path.name
        checksum_lines.append(f"{_sha256_file(shifted_path)}  {shifted_path.name}")

    md_lines = [
        f"# 模板化片头片尾封装报告：{src_mp4.name}",
        "",
        f"- **封装成品**：`{out_mp4.name}`（{w}x{h} @ {fps}fps，总时长 {final_meta['duration_sec']}s = 片头 {in_dur}s + 正片 {main_dur}s + 片尾 {out_dur}s）",
        f"- **编码器**：`{used_encoder}`｜**解码核验**：`{'PASS' if full_decode_ok else 'CHECK'}`｜**主题**：`{theme_key}`",
        f"- **片头主标**：`{eff_title}`｜**片尾 CTA**：`{eff_cta}`",
        f"- **字幕同步偏移**：`{shifted_srt_name or '未检测到伴随 SRT'}`（偏移 `+{in_dur}s`）",
        "",
    ]
    md_path = out_root / "BUMPER_PACKAGE_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest: dict[str, Any] = {
        "packaged_at": datetime.now(timezone.utc).isoformat(),
        "source_video": str(src_mp4),
        "output_video": out_mp4.name,
        "width": w,
        "height": h,
        "fps": fps,
        "intro_sec": in_dur,
        "main_duration_sec": main_dur,
        "outro_sec": out_dur,
        "total_duration_sec": final_meta["duration_sec"],
        "bytes": out_mp4.stat().st_size,
        "sha256": mp4_sha,
        "used_encoder": used_encoder,
        "full_decode_ok": full_decode_ok,
        "theme": theme_key,
        "brand_tag": eff_brand,
        "shifted_srt": shifted_srt_name,
        "report_md": md_path.name,
    }
    man_path = out_root / "bumper_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse bumper",
        description="Synthesize matching CJK Intro/Outro bumpers, seamlessly concat `[intro][main][outro]`, and shift SRT cues.",
    )
    parser.add_argument("target_path", help="Delivery directory or MP4 file")
    parser.add_argument("--intro-sec", type=float, default=2.5, help="Intro bumper duration in seconds (default: 2.5)")
    parser.add_argument("--outro-sec", type=float, default=3.0, help="Outro bumper duration in seconds (default: 3.0)")
    parser.add_argument("--theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold")
    parser.add_argument("--brand-tag", default=None, help="Brand pill text")
    parser.add_argument("--title", default=None, help="Intro headline")
    parser.add_argument("--subtitle", default=None, help="Intro subtitle")
    parser.add_argument("--cta", default=None, help="Outro CTA headline")
    parser.add_argument("--no-shift-subtitles", action="store_true", help="Skip generating shifted subtitles_shifted.srt")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <target_dir>/bumper_packaged)")
    args = parser.parse_args(argv)
    res = package_video_with_bumpers(
        args.target_path,
        intro_sec=args.intro_sec,
        outro_sec=args.outro_sec,
        theme=args.theme,
        brand_tag=args.brand_tag,
        intro_title=args.title,
        intro_subtitle=args.subtitle,
        outro_cta=args.cta,
        shift_subtitles=not bool(args.no_shift_subtitles),
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
