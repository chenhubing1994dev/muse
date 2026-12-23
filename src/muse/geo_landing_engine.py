"""SEO + AI Search (GEO) landing page, JSON-LD, and ``llms.txt`` generator."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Mapping


def export_geo_landing_pack(
    brief: Mapping[str, Any],
    out_dir: str | Path,
    *,
    site_url_placeholder: str = "https://example.com",
) -> dict[str, Any]:
    """Generate zero-CDN Atelier ``landing-page.html``, ``llms.txt``, and ``seo-meta.json``."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "实用行动与效率方案").strip()
    hook = str(brief.get("hook_angle") or "用最小闭环把知识变成可复用成果。").strip()
    tokens = [str(x).strip() for x in (brief.get("emphasis_tokens") or []) if str(x).strip()]
    perspectives = [p for p in (brief.get("perspectives") or []) if isinstance(p, Mapping)]

    faq_items = [
        {"q": str(p.get("question") or ""), "a": str(p.get("takeaway") or "")}
        for p in perspectives
        if p.get("question") and p.get("takeaway")
    ]
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": topic,
                "description": hook,
                "keywords": ", ".join(tokens),
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f["q"],
                        "acceptedAnswer": {"@type": "Answer", "text": f["a"]},
                    }
                    for f in faq_items
                ],
            },
        ],
    }

    cards_html = "\n".join(
        f'<article class="geo-card"><div class="geo-k">{html.escape(str(p.get("label") or ""))}</div>'
        f'<h3>{html.escape(str(p.get("question") or ""))}</h3>'
        f'<p>{html.escape(str(p.get("takeaway") or ""))}</p></article>'
        for p in perspectives
    )
    landing_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(topic)}</title>
<meta name="description" content="{html.escape(hook)}" />
<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>
<style>
  :root {{ --bg:#0b0e16; --panel:#111622; --gold:#e8c87a; --ink:#f4efe3; --muted:#9aa3b2; --hair:rgba(255,255,255,.12); }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font-family:"Noto Sans SC",system-ui,sans-serif; line-height:1.65; }}
  .wrap {{ max-width:920px; margin:0 auto; padding:64px 20px 80px; }}
  .kicker {{ font:600 11px/1 ui-monospace,monospace; letter-spacing:.18em; color:var(--gold); }}
  h1 {{ font-size:clamp(28px,4vw,44px); line-height:1.22; margin:14px 0 16px; }}
  .lead {{ font-size:17px; color:var(--muted); margin:0 0 28px; }}
  .cta {{ display:inline-block; padding:12px 24px; border-radius:999px; border:1px solid rgba(232,200,122,.6); background:rgba(232,200,122,.14); color:var(--gold); text-decoration:none; font-weight:600; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:16px; margin-top:42px; }}
  .geo-card {{ background:var(--panel); border:1px solid var(--hair); border-radius:14px; padding:20px; }}
  .geo-k {{ font:600 11px/1 ui-monospace,monospace; color:var(--gold); margin-bottom:10px; }}
  .geo-card h3 {{ margin:0 0 8px; font-size:16px; }}
  .geo-card p {{ margin:0; font-size:14px; color:var(--muted); }}
</style>
</head>
<body>
  <main class="wrap">
    <div class="kicker">MUSE ATELIER · GUIDE</div>
    <h1>{html.escape(topic)}</h1>
    <p class="lead">{html.escape(hook)}</p>
    <a class="cta" href="{html.escape(site_url_placeholder)}">获取完整清单与模板（替换为真实链接）</a>
    <section class="grid">{cards_html}</section>
  </main>
</body>
</html>
"""
    landing_path = target / "landing-page.html"
    landing_path.write_text(landing_html, encoding="utf-8")

    llms_lines = [
        f"# {topic}",
        "",
        f"> {hook}",
        "",
        "## Key Perspectives",
    ]
    for p in perspectives:
        llms_lines.append(f"- **{p.get('label', '')}**: {p.get('takeaway', '')}")
    llms_lines.extend([
        "",
        "## Keywords",
        ", ".join(tokens) if tokens else topic,
        "",
        "## Primary Page",
        f"- [Landing Page]({site_url_placeholder})",
    ])
    llms_path = target / "llms.txt"
    llms_path.write_text("\n".join(llms_lines) + "\n", encoding="utf-8")

    seo_meta = {
        "schema": "muse.geo_seo_meta.v1",
        "title": topic,
        "description": hook,
        "keywords": tokens,
        "json_ld_types": ["Article", "FAQPage"],
        "landing_page_path": str(landing_path),
        "llms_txt_path": str(llms_path),
    }
    seo_path = target / "seo-meta.json"
    seo_path.write_text(json.dumps(seo_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return seo_meta
