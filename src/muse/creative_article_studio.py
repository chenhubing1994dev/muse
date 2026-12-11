"""Long-form illustrated article studio for WeChat Official Account, Zhihu, Bilibili Column & Substack.

Transforms any `creative_pack.json` (plus optional master video & subtitles.srt) into:
- `ARTICLE_WECHAT.html`: Zero-CDN rich HTML with inline styles ready to copy-paste into WeChat MP editor
- `ARTICLE_MARKDOWN.md`: YAML-frontmatter Markdown for Zhihu, Substack, Notion & static blogs
- `fig_01.jpg`..`fig_NN.jpg`: Real extracted 16:9 video scene stills (when companion video exists)
- `article_manifest.json` & `SHA256SUMS.txt` (compatible with `muse verify`)
"""
from __future__ import annotations

import html
import json
import math
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file

_SENT_RE = re.compile(r"[。！？!?；;\n]+")


def _resolve_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _extract_still(video_path: Path, ts_sec: float, out_path: Path, ffmpeg: str | None) -> Path | None:
    if not ffmpeg or not video_path.is_file():
        return None
    res = subprocess.run(
        [
            ffmpeg, "-y", "-ss", f"{max(0.2, float(ts_sec)):.2f}", "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "2", str(out_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if res.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 2048:
        return out_path
    return None


def _find_companion_video(base_dir: Path) -> Path | None:
    for cand in (
        base_dir / "series_compilation_16x9.mp4",
        *(sorted((base_dir / "landscape_720p").glob("*.mp4")) if (base_dir / "landscape_720p").is_dir() else []),
        *sorted(base_dir.glob("*.mp4")),
    ):
        if cand.is_file() and cand.stat().st_size > 4096:
            return cand
    return None


def _build_article_sections(pack: dict[str, Any]) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    storyboard = [s for s in (pack.get("visual_storyboard") or []) if isinstance(s, dict)]
    for idx, sc in enumerate(storyboard, start=1):
        beat = str(sc.get("beat") or f"part_{idx}").strip()
        narr = str(sc.get("narration_line") or "").strip()
        overlay = str(sc.get("on_screen_overlay") or sc.get("on_screen_text") or "").strip()
        heading = overlay if len(overlay) >= 4 else f"第 {idx} 步：{beat.upper()}"
        st = sc.get("start_sec")
        en = sc.get("end_sec")
        mid_ts = round((float(st) + float(en)) / 2.0, 2) if isinstance(st, (int, float)) and isinstance(en, (int, float)) else None
        paragraphs = [p.strip() for p in _SENT_RE.split(narr) if len(p.strip()) >= 4]
        if not paragraphs and narr:
            paragraphs = [narr]
        sections.append({
            "index": idx,
            "beat": beat,
            "heading": heading,
            "paragraphs": paragraphs or [str(pack.get("topic") or "")],
            "pull_quote": overlay or (paragraphs[0][:36] if paragraphs else ""),
            "timestamp_sec": mid_ts,
        })

    if not sections:
        script = str(pack.get("narration_script") or "")
        chunks = [c.strip() for c in _SENT_RE.split(script) if len(c.strip()) >= 6]
        for idx, ch in enumerate(chunks[:6], start=1):
            sections.append({
                "index": idx,
                "beat": f"section_{idx}",
                "heading": f"核心拆解 {idx:02d}",
                "paragraphs": [ch],
                "pull_quote": ch[:36],
                "timestamp_sec": None,
            })
    return sections


def _render_wechat_html(
    *,
    title: str,
    subtitle: str,
    brand_tag: str,
    reading_min: int,
    sections: list[dict[str, Any]],
    checklist: list[str],
    cta: str,
    hashtags: list[str],
) -> str:
    esc = html.escape
    sec_blocks: list[str] = []
    for sec in sections:
        fig_html = ""
        if sec.get("figure_file"):
            fig_html = (
                f"<figure style='margin:16px 0;text-align:center;'>"
                f"<img src='{esc(sec['figure_file'])}' alt='{esc(sec['heading'])}' "
                f"style='width:100%;border-radius:10px;border:1px solid #e5e7eb;display:block;'>"
                f"<figcaption style='font-size:12px;color:#6b7280;margin-top:6px;'>图 {sec['index']}：{esc(sec['heading'])}</figcaption>"
                f"</figure>"
            )
        p_html = "".join(
            f"<p style='margin:0 0 14px;font-size:16px;line-height:1.85;color:#1f2937;'>{esc(p)}。</p>"
            for p in sec["paragraphs"]
        )
        quote_html = (
            f"<blockquote style='margin:14px 0;padding:12px 16px;background:#fef9ec;border-left:4px solid #d4a359;"
            f"border-radius:0 8px 8px 0;color:#78350f;font-weight:600;font-size:15px;'>"
            f"「{esc(sec['pull_quote'])}」</blockquote>"
            if sec.get("pull_quote")
            else ""
        )
        sec_blocks.append(
            f"<section style='margin:28px 0;'>"
            f"<h2 style='margin:0 0 12px;font-size:19px;color:#111827;border-left:4px solid #d4a359;padding-left:10px;'>"
            f"0{sec['index']} · {esc(sec['heading'])}</h2>"
            f"{fig_html}{p_html}{quote_html}</section>"
        )

    check_html = "".join(
        f"<li style='margin:6px 0;color:#1f2937;font-size:15px;'>{esc(item)}</li>" for item in checklist
    )
    tags_html = " ".join(
        f"<span style='display:inline-block;background:#f3f4f6;color:#4b5563;padding:3px 10px;border-radius:999px;font-size:12px;margin:3px 4px 0 0;'>{esc(t)}</span>"
        for t in hashtags
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
</head>
<body style="margin:0;padding:24px 16px;background:#f8fafc;font-family:'PingFang SC','Microsoft YaHei',system-ui,sans-serif;">
<article style="max-width:740px;margin:0 auto;background:#ffffff;border:1px solid #e5e7eb;border-radius:16px;padding:32px 28px;">
  <div style="display:inline-block;background:#111827;color:#d4a359;padding:4px 12px;border-radius:999px;font-size:12px;font-weight:700;letter-spacing:0.6px;">{esc(brand_tag)}</div>
  <h1 style="margin:14px 0 10px;font-size:26px;line-height:1.35;color:#111827;">{esc(title)}</h1>
  <div style="font-size:13px;color:#6b7280;padding-bottom:18px;border-bottom:1px solid #f1f5f9;">
    预计阅读时间：{reading_min} 分钟 · Muse Creator Studio 离线图文排版（可直接全选复制粘贴至公众号编辑器）
  </div>
  <p style="margin:18px 0;padding:14px 16px;background:#f8fafc;border-radius:10px;font-size:15px;line-height:1.75;color:#374151;">
    <strong>核心导读：</strong>{esc(subtitle)}
  </p>
  {''.join(sec_blocks)}
  <section style="margin:30px 0 20px;padding:18px 20px;background:#0f172a;color:#f8fafc;border-radius:12px;">
    <h3 style="margin:0 0 10px;font-size:17px;color:#d4a359;">一图带走：实操检查清单</h3>
    <ol style="margin:0;padding-left:20px;color:#e2e8f0;">
      {''.join(f"<li style='margin:6px 0;font-size:14px;line-height:1.6;'>{esc(c)}</li>" for c in checklist)}
    </ol>
  </section>
  <section style="margin-top:20px;padding-top:16px;border-top:1px solid #f1f5f9;">
    <p style="margin:0 0 10px;font-size:15px;color:#111827;font-weight:600;">{esc(cta)}</p>
    <div>{tags_html}</div>
  </section>
</article>
</body>
</html>
"""


def generate_longform_article(
    source_path: str | Path,
    output_dir: str | Path | None = None,
    *,
    include_video_stills: bool = True,
) -> dict[str, Any]:
    """Generate a WeChat MP HTML & Zhihu/Substack Markdown long-form illustrated article from a delivery pack."""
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
    out_root = Path(output_dir).resolve() if output_dir else (base_dir / "article_kit")
    out_root.mkdir(parents=True, exist_ok=True)

    platforms = pack.get("platforms") or {}
    bili = platforms.get("bilibili") if isinstance(platforms.get("bilibili"), dict) else {}
    xhs = platforms.get("xiaohongshu") if isinstance(platforms.get("xiaohongshu"), dict) else {}
    hooks = pack.get("hook_variants") if isinstance(pack.get("hook_variants"), dict) else {}

    topic = str(pack.get("topic") or base_dir.name).strip()
    title = str(bili.get("selected_title") or xhs.get("selected_title") or pack.get("title_card") or topic).strip()
    subtitle = str(hooks.get("pain_point") or hooks.get("result_first") or pack.get("narration_script") or topic).strip()[:160]
    brand_tag = str(pack.get("brand_tag") or "MUSE STUDIO").strip()
    cta = str(xhs.get("pinned_comment") or bili.get("pinned_comment") or pack.get("outro_card") or "欢迎收藏转发，并在评论区留下你的实操问题。").strip()
    hashtags = list(xhs.get("hashtags") or bili.get("hashtags") or [f"#{topic[:12]}"])[:6]

    sections = _build_article_sections(pack)
    video_cand = _find_companion_video(base_dir) if include_video_stills else None
    ffmpeg = _resolve_ffmpeg() if video_cand else None

    checksum_lines: list[str] = []
    stills_generated = 0
    for sec in sections:
        sec["figure_file"] = None
        if video_cand and ffmpeg and sec.get("timestamp_sec") is not None:
            fig_path = out_root / f"fig_{sec['index']:02d}.jpg"
            extracted = _extract_still(video_cand, float(sec["timestamp_sec"]), fig_path, ffmpeg)
            if extracted:
                sec["figure_file"] = extracted.name
                stills_generated += 1
                checksum_lines.append(f"{_sha256_file(extracted)}  {extracted.name}")

    total_chars = len(title) + len(subtitle) + sum(sum(len(p) for p in s["paragraphs"]) for s in sections)
    reading_min = max(1, int(math.ceil(total_chars / 350.0)))
    checklist = [s["heading"] for s in sections[:5]] or [topic]

    # 1. Markdown with YAML frontmatter (Zhihu / Substack / Hugo / Notion)
    tag_yaml = ", ".join(f'"{t.lstrip("#")}"' for t in hashtags)
    md_lines = [
        "---",
        f'title: "{title.replace(chr(34), chr(39))}"',
        f'author: "{brand_tag}"',
        f'language: "{pack.get("language") or "zh-CN"}"',
        f"reading_time_min: {reading_min}",
        f"tags: [{tag_yaml}]",
        f'generated_at: "{datetime.now(timezone.utc).isoformat()}"',
        "---",
        "",
        f"# {title}",
        "",
        f"> **核心导读**：{subtitle}",
        "",
    ]
    for sec in sections:
        md_lines.append(f"## 0{sec['index']} · {sec['heading']}")
        md_lines.append("")
        if sec.get("figure_file"):
            md_lines.append(f"![{sec['heading']}]({sec['figure_file']})")
            md_lines.append("")
        for p in sec["paragraphs"]:
            md_lines.append(f"{p}。")
            md_lines.append("")
        if sec.get("pull_quote"):
            md_lines.append(f"> 「{sec['pull_quote']}」")
            md_lines.append("")
    md_lines.extend([
        "## 实操检查清单",
        "",
        *[f"- [ ] {item}" for item in checklist],
        "",
        "## 互动与延伸",
        "",
        cta,
        "",
        " ".join(hashtags),
        "",
    ])
    md_path = out_root / "ARTICLE_MARKDOWN.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    # 2. Inline-styled WeChat Official Account HTML (zero CDN)
    html_path = out_root / "ARTICLE_WECHAT.html"
    html_path.write_text(
        _render_wechat_html(
            title=title,
            subtitle=subtitle,
            brand_tag=brand_tag,
            reading_min=reading_min,
            sections=sections,
            checklist=checklist,
            cta=cta,
            hashtags=hashtags,
        ),
        encoding="utf-8",
    )
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_pack": str(pack_path),
        "source_video_used": str(video_cand) if video_cand else None,
        "title": title,
        "reading_time_min": reading_min,
        "char_count": total_chars,
        "sections_count": len(sections),
        "stills_generated": stills_generated,
        "wechat_html": html_path.name,
        "markdown_file": md_path.name,
        "sections": sections,
    }
    man_path = out_root / "article_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest
