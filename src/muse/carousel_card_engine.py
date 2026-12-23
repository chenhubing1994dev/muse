"""md2card / Xiaohongshu-inspired 3:4 (1080x1440) carousel card engine.

Generates BOTH editable zero-CDN Atelier HTML cards AND real Pillow PNG images.
"""
from __future__ import annotations

import html
import textwrap
from pathlib import Path
from typing import Any, Mapping

_CARD_THEMES: dict[str, dict[str, Any]] = {
    "obsidian_gold": {"bg": (11, 14, 22), "panel": (19, 23, 34), "accent": (232, 200, 122), "ink": (244, 239, 227), "muted": (154, 163, 178), "hex_bg": "#0b0e16", "hex_accent": "#e8c87a"},
    "midnight_slate": {"bg": (9, 13, 20), "panel": (17, 24, 36), "accent": (183, 201, 222), "ink": (238, 242, 247), "muted": (142, 156, 175), "hex_bg": "#090d14", "hex_accent": "#b7c9de"},
    "clean_editorial": {"bg": (18, 21, 28), "panel": (28, 32, 42), "accent": (230, 235, 242), "ink": (245, 247, 250), "muted": (154, 163, 178), "hex_bg": "#12151c", "hex_accent": "#e6ebf2"},
}


def _build_card_specs(brief: Mapping[str, Any]) -> list[dict[str, str]]:
    topic = str(brief.get("topic") or "实用方法拆解").strip()
    perspectives = {str(p.get("role")): p for p in (brief.get("perspectives") or []) if isinstance(p, Mapping)}
    return [
        {"kind": "cover", "kicker": "01 / COVER", "title": topic[:24], "body": str(brief.get("hook_angle") or "可立即执行的闭环框架")},
        {"kind": "insight", "kicker": "02 / INSIGHT", "title": "核心洞察", "body": str(perspectives.get("creator", {}).get("takeaway") or "先抛出反常识切入点，再用具体动作收束。")},
        {"kind": "versus", "kicker": "03 / PITFALL", "title": "避坑对比", "body": str(perspectives.get("skeptic", {}).get("takeaway") or "避开目标过重与多余步骤，把动作压到最小。")},
        {"kind": "steps", "kicker": "04 / PLAYBOOK", "title": "立刻落地的 3 步", "body": str(perspectives.get("execution", {}).get("takeaway") or "① 明确目标；② 最小闭环；③ 沉淀模板。")},
        {"kind": "cta", "kicker": "05 / NEXT STEP", "title": "收藏照做", "body": "点赞收藏这份清单，按步骤先跑完第一轮。"},
    ]


def export_carousel_cards(
    brief: Mapping[str, Any],
    out_dir: str | Path,
    *,
    color_grade: str = "obsidian_gold",
    max_cards: int = 5,
) -> dict[str, Any]:
    """Export 3-5 Atelier-styled 3:4 HTML + PNG carousel cards."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    theme = _CARD_THEMES.get(str(color_grade or "").strip().lower(), _CARD_THEMES["obsidian_gold"])
    specs = _build_card_specs(brief)[: max(3, min(5, int(max_cards)))]
    html_files: list[str] = []
    png_files: list[str] = []

    try:
        from PIL import Image, ImageDraw
        has_pillow = True
    except Exception:
        has_pillow = False

    for idx, spec in enumerate(specs, start=1):
        html_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8" /><title>Card {idx:02d}</title>
<style>
  html,body{{margin:0;width:1080px;height:1440px;background:{theme['hex_bg']};color:#f4efe3;font-family:"Noto Sans SC",system-ui,sans-serif;display:flex;align-items:center;justify-content:center;}}
  .card{{width:920px;height:1240px;border-radius:36px;padding:84px 72px;box-sizing:border-box;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.14);display:flex;flex-direction:column;justify-content:center;gap:34px;}}
  .k{{font:600 24px/1 ui-monospace,monospace;letter-spacing:.18em;color:{theme['hex_accent']};}}
  h1{{margin:0;font-size:74px;line-height:1.18;}}
  p{{margin:0;font-size:40px;line-height:1.58;color:#b8c0cc;}}
</style></head>
<body><article class="card"><div class="k">{html.escape(spec['kicker'])}</div><h1>{html.escape(spec['title'])}</h1><p>{html.escape(spec['body'])}</p></article></body></html>
"""
        hp = target / f"card_{idx:02d}_{spec['kind']}.html"
        hp.write_text(html_doc, encoding="utf-8")
        html_files.append(str(hp))

        if has_pillow:
            img = Image.new("RGB", (1080, 1440), theme["bg"])
            draw = ImageDraw.Draw(img, "RGBA")
            draw.rounded_rectangle([(80, 100), (1000, 1340)], radius=36, fill=(*theme["panel"], 235), outline=(255, 255, 255, 36), width=2)
            draw.rectangle([(150, 220), (260, 228)], fill=(*theme["accent"], 235))
            draw.text((150, 260), spec["kicker"], fill=(*theme["accent"], 255))
            y = 350
            for line in textwrap.wrap(spec["title"], width=12)[:3]:
                draw.text((150, y), line, fill=(*theme["ink"], 255))
                y += 72
            y += 32
            for line in textwrap.wrap(spec["body"], width=20)[:8]:
                draw.text((150, y), line, fill=(*theme["muted"], 255))
                y += 48
            pp = target / f"card_{idx:02d}_{spec['kind']}.png"
            img.save(pp, format="PNG")
            png_files.append(str(pp))

    return {
        "schema": "muse.carousel_cards.v1",
        "size": [1080, 1440],
        "color_grade": color_grade,
        "card_count": len(specs),
        "html_files": html_files,
        "png_files": png_files,
        "png_rendered": has_pillow,
    }
