"""Newsletter issue & 3-email nurture funnel generator for Muse."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Mapping


def export_newsletter_funnel(
    brief: Mapping[str, Any],
    out_dir: str | Path,
) -> dict[str, Any]:
    """Generate mobile-safe HTML newsletter, Markdown edition, and 3-email funnel sequence."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "实用行动指南").strip()
    hook = str(brief.get("hook_angle") or "把零散经验变成可复用闭环。").strip()
    perspectives = [p for p in (brief.get("perspectives") or []) if isinstance(p, Mapping)]

    md_lines = [f"# {topic}", "", f"> {hook}", ""]
    for p in perspectives:
        md_lines.append(f"## {p.get('label', '')}")
        md_lines.append(f"- {p.get('takeaway', '')}")
        md_lines.append("")
    md_lines.append("---")
    md_lines.append("回复本邮件你的当前卡点，我会整理对应的执行清单。")
    md_path = target / "newsletter-issue.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    sections_html = "".join(
        f'<div style="margin:0 0 18px;padding:14px 16px;border-left:3px solid #c8a24a;background:#f7f5f0;">'
        f'<strong style="display:block;margin-bottom:6px;color:#1a1d24;">{html.escape(str(p.get("label") or ""))}</strong>'
        f'<span style="color:#3c4250;">{html.escape(str(p.get("takeaway") or ""))}</span></div>'
        for p in perspectives
    )
    nl_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/></head>
<body style="margin:0;padding:24px 16px;background:#f2efe9;font-family:-apple-system,BlinkMacSystemFont,'Noto Sans SC',sans-serif;color:#1a1d24;">
  <div style="max-width:600px;margin:0 auto;background:#ffffff;border-radius:12px;padding:28px 24px;border:1px solid #e4ddd0;">
    <p style="margin:0 0 8px;font-size:11px;letter-spacing:.14em;color:#8c6e2f;font-family:monospace;">MUSE BRIEF · ISSUE</p>
    <h1 style="margin:0 0 12px;font-size:22px;line-height:1.35;">{html.escape(topic)}</h1>
    <p style="margin:0 0 22px;font-size:15px;color:#4f5665;">{html.escape(hook)}</p>
    {sections_html}
    <p style="margin:24px 0 0;font-size:13px;color:#6c7382;">直接回复这封邮件，或将本页链接替换为你的真实订阅 / 购买入口。</p>
  </div>
</body></html>
"""
    html_path = target / "newsletter-issue.html"
    html_path.write_text(nl_html, encoding="utf-8")

    sequence = [
        {
            "step": 1,
            "stage": "welcome",
            "send_delay_hours": 0,
            "subject": f"欢迎加入：你的「{topic}」行动清单已就绪",
            "body": f"你好！这里是你的开篇清单：{hook}。今天先挑 1 个最小动作完成首次闭环。",
        },
        {
            "step": 2,
            "stage": "value_breakdown",
            "send_delay_hours": 24,
            "subject": f"为什么大部分人在「{topic}」上卡住？",
            "body": str((perspectives[2] if len(perspectives) > 2 else {}).get("takeaway") or "最大卡点是步骤太多、反馈太慢。"),
        },
        {
            "step": 3,
            "stage": "conversion",
            "send_delay_hours": 72,
            "subject": f"想把「{topic}」变成可复用模板？",
            "body": "如果你想直接复用完整的 SOP、电子书与图文模板，点击此处查看详情（请替换为真实收款链接）。",
        },
    ]
    funnel_data = {
        "schema": "muse.newsletter_funnel.v1",
        "topic": topic,
        "sequence_count": len(sequence),
        "emails": sequence,
        "html_path": str(html_path),
        "markdown_path": str(md_path),
        "delivery_note": "请接入真实 ESP / 公众号后台发送，并替换收款链接。",
    }
    funnel_path = target / "funnel-sequence.json"
    funnel_path.write_text(json.dumps(funnel_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "schema": "muse.newsletter_funnel.v1",
        "html_path": str(html_path),
        "markdown_path": str(md_path),
        "funnel_path": str(funnel_path),
        "sequence_count": len(sequence),
    }
