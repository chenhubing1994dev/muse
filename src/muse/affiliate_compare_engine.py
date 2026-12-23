"""High-conversion comparison / affiliate offer list generator (no fabricated links or prices)."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Mapping


def export_affiliate_compare_pack(
    brief: Mapping[str, Any],
    out_dir: str | Path,
) -> dict[str, Any]:
    """Generate ``compare-card.html`` and ``compare-offers.json`` with explicit placeholder URLs."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "方案选型对比").strip()

    offers = [
        {
            "id": "tier_starter",
            "name": "轻装起步方案（零成本自建）",
            "best_for": "刚入门、先跑通最小闭环的新手",
            "pros": "零订阅门槛，灵活可控",
            "tradeoff": "需投入手动搭建时间",
            "price_label": "自行核对实时价格",
            "placeholder_affiliate_url": "https://example.com/replace-with-real-affiliate-link-1",
            "is_placeholder": True,
        },
        {
            "id": "tier_workflow",
            "name": "效率进阶方案（自动化工作流）",
            "best_for": "需要稳定批量产出的个人创作者",
            "pros": "节省重复劳动，模板复用率高",
            "tradeoff": "需要基础配置与维护",
            "price_label": "自行核对实时价格",
            "placeholder_affiliate_url": "https://example.com/replace-with-real-affiliate-link-2",
            "is_placeholder": True,
        },
        {
            "id": "tier_pro",
            "name": "交付定制方案（完整成套交付）",
            "best_for": "追求快速上线与商业交付的团队/主理人",
            "pros": "开箱即用，节省试错周期",
            "tradeoff": "前期投入高于自建",
            "price_label": "自行核对实时价格",
            "placeholder_affiliate_url": "https://example.com/replace-with-real-affiliate-link-3",
            "is_placeholder": True,
        },
    ]

    rows_html = "\n".join(
        f'<tr><td><strong>{html.escape(o["name"])}</strong></td>'
        f'<td>{html.escape(o["best_for"])}</td>'
        f'<td>{html.escape(o["pros"])}</td>'
        f'<td>{html.escape(o["tradeoff"])}</td>'
        f'<td><a class="btn" href="{html.escape(o["placeholder_affiliate_url"])}">查看详情（待替换）</a></td></tr>'
        for o in offers
    )
    compare_html = f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(topic)} · 选型对比</title>
<style>
  body {{ margin:0; padding:40px 20px; background:#0b0e16; color:#f4efe3; font-family:"Noto Sans SC",system-ui,sans-serif; }}
  .wrap {{ max-width:960px; margin:0 auto; }}
  h1 {{ font-size:26px; margin:0 0 8px; }}
  .note {{ color:#9aa3b2; font-size:13px; margin:0 0 24px; }}
  table {{ width:100%; border-collapse:collapse; background:#111622; border:1px solid rgba(255,255,255,.12); border-radius:12px; overflow:hidden; }}
  th, td {{ text-align:left; padding:12px 14px; border-bottom:1px solid rgba(255,255,255,.08); font-size:13.5px; vertical-align:top; }}
  th {{ color:#e8c87a; font-size:12px; letter-spacing:.06em; }}
  .btn {{ display:inline-block; padding:5px 10px; border-radius:999px; border:1px solid rgba(232,200,122,.5); color:#e8c87a; text-decoration:none; font-size:12px; white-space:nowrap; }}
</style></head>
<body><main class="wrap">
  <h1>{html.escape(topic)} · 选型对比</h1>
  <p class="note">提示：当前链接与价格标签均为占位符，发布前请替换为真实可核验的联盟/商品链接。</p>
  <table>
    <thead><tr><th>方案层级</th><th>适用人群</th><th>核心优势</th><th>取舍</th><th>入口</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
</main></body></html>
"""
    html_path = target / "compare-card.html"
    html_path.write_text(compare_html, encoding="utf-8")

    data = {
        "schema": "muse.affiliate_compare.v1",
        "topic": topic,
        "offer_count": len(offers),
        "offers": offers,
        "html_path": str(html_path),
        "disclaimer": "所有链接均为 placeholder_affiliate_url 占位符，请替换为真实联盟链接并披露返佣关系。",
    }
    json_path = target / "compare-offers.json"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "schema": "muse.affiliate_compare.v1",
        "html_path": str(html_path),
        "offers_path": str(json_path),
        "offer_count": len(offers),
    }
