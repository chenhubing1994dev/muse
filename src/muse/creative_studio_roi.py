"""Studio-Wide Cross-Campaign Content ROI & Attribution Retrospective (`muse roi`) — [DEPRECATED LEGACY REPORT].

DEPRECATED (Phase 10 Convergence): Replaced by Muse's live Autonomous Soul Grand Theater
Telemetry & Compounding Velocity cockpit (`src/muse/soul_autonomous_theater.py`,
`/api/v1/soul/theater`, `ui-prototype/src/lib/SoulStudioHubView.svelte`). Retained solely
for backward-compatible offline HTML export.
"""
from __future__ import annotations

DEPRECATED_LEGACY_ROI_NOTICE = (
    "creative_studio_roi.py is deprecated as of Phase 10; use /api/v1/soul/theater "
    "and SoulStudioHubView.svelte live compounding telemetry instead."
)

import argparse
import html
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_publish_receipt import list_publish_receipts
from muse.hashing import sha256_file as _sha256_file


def _compute_receipt_roi_score(row: dict[str, Any]) -> float:
    """Compute a transparent 0-100 composite ROI score for a single publish receipt.

    Weights:
      - Reach (35 pts): log10(views) scaled to 100,000 views = 35 pts
      - Engagement Rate (30 pts): 12% engagement rate = 30 pts
      - Completion Rate (25 pts): 60% completion = 25 pts (neutral 12.5 if unrecorded)
      - Certificate Hygiene (10 pts): 10 pts if bound to V23 delivery certificate
    """
    views = max(0, int(row.get("views") or 0))
    reach_pts = min(35.0, (math.log10(max(1, views)) / 5.0) * 35.0) if views > 0 else 0.0
    eng_rate = max(0.0, float(row.get("engagement_rate_pct") or 0.0))
    eng_pts = min(30.0, (eng_rate / 12.0) * 30.0)
    comp = row.get("completion_rate_pct")
    comp_pts = min(25.0, (max(0.0, float(comp)) / 60.0) * 25.0) if comp is not None else 12.5
    cert_pts = 10.0 if row.get("certified") else 0.0
    return round(reach_pts + eng_pts + comp_pts + cert_pts, 1)


def _aggregate_bucket(rows: list[dict[str, Any]], key_field: str) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        k = str(r.get(key_field) or "unknown")
        groups.setdefault(k, []).append(r)

    result: list[dict[str, Any]] = []
    for k, items in groups.items():
        views = sum(int(i.get("views") or 0) for i in items)
        eng = sum(int(i.get("engagements") or 0) for i in items)
        eng_rate = round((eng / views) * 100.0, 2) if views > 0 else 0.0
        comps = [float(i["completion_rate_pct"]) for i in items if i.get("completion_rate_pct") is not None]
        avg_comp = round(sum(comps) / len(comps), 2) if comps else None
        cert_cnt = sum(1 for i in items if i.get("certified"))
        scores = [float(i["roi_score"]) for i in items]
        result.append(
            {
                key_field: k,
                "posts": len(items),
                "views": views,
                "engagements": eng,
                "engagement_rate_pct": eng_rate,
                "avg_completion_rate_pct": avg_comp,
                "certified_posts": cert_cnt,
                "certified_rate_pct": round((cert_cnt / len(items)) * 100.0, 1),
                "avg_roi_score": round(sum(scores) / len(scores), 1),
            }
        )
    result.sort(key=lambda x: (-x["avg_roi_score"], -x["views"], x[key_field]))
    return result


def _aggregate_projects(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(str(r.get("project_name") or "unknown"), []).append(r)

    projects: list[dict[str, Any]] = []
    for pname, items in groups.items():
        first = items[0]
        views = sum(int(i.get("views") or 0) for i in items)
        eng = sum(int(i.get("engagements") or 0) for i in items)
        eng_rate = round((eng / views) * 100.0, 2) if views > 0 else 0.0
        comps = [float(i["completion_rate_pct"]) for i in items if i.get("completion_rate_pct") is not None]
        cert_cnt = sum(1 for i in items if i.get("certified"))
        scores = [float(i["roi_score"]) for i in items]
        projects.append(
            {
                "project_name": pname,
                "topic": str(first.get("topic") or pname),
                "style": str(first.get("style") or "editorial"),
                "persona": str(first.get("persona") or "default"),
                "platforms": sorted({str(i.get("platform") or "") for i in items if i.get("platform")}),
                "posts": len(items),
                "views": views,
                "engagements": eng,
                "engagement_rate_pct": eng_rate,
                "avg_completion_rate_pct": round(sum(comps) / len(comps), 2) if comps else None,
                "certified_posts": cert_cnt,
                "avg_roi_score": round(sum(scores) / len(scores), 1),
            }
        )
    projects.sort(key=lambda x: (-x["avg_roi_score"], -x["views"], x["project_name"]))
    return projects


def _build_recommendations(
    *,
    rows: list[dict[str, Any]],
    by_platform: list[dict[str, Any]],
    by_style: list[dict[str, Any]],
    by_persona: list[dict[str, Any]],
    min_views_alert: int,
) -> list[str]:
    if not rows:
        return [
            "当前工作区尚未录入多平台发布回执；完成发布后执行 `python -m muse.main receipt record <交付目录> --platform douyin --url <链接> --views <播放>` 即可启动跨期 ROI 归因复盘。"
        ]
    recs: list[str] = []
    top_plat = by_platform[0]
    recs.append(
        f"优先加码高回报平台 `{top_plat['platform']}`（均分 {top_plat['avg_roi_score']}/100，总播放 {top_plat['views']:,}，互动率 {top_plat['engagement_rate_pct']}%）。"
    )
    if by_style:
        top_st = by_style[0]
        recs.append(
            f"下期主力选题风格锁定 `{top_st['style']}`（均分 {top_st['avg_roi_score']}/100，覆盖 {top_st['posts']} 条发布）。"
        )
    if len(by_persona) >= 2:
        top_pe = by_persona[0]
        recs.append(
            f"跨人设归因显示 `{top_pe['persona']}` 综合转化领先（均分 {top_pe['avg_roi_score']}/100），建议优先承接核心商单与系列企划。"
        )
    uncert = [r for r in rows if not r.get("certified")]
    if uncert:
        recs.append(
            f"检测到 {len(uncert)} 条已发布回执未绑定 V23 防篡改证书指纹，建议后续发布前统一执行 `muse sign issue <目录>` 留存交付基线。"
        )
    low_posts = [r for r in rows if int(r.get("views") or 0) < min_views_alert]
    if low_posts:
        recs.append(
            f"有 {len(low_posts)} 条发布播放量低于预警线（{min_views_alert:,}），建议结合 `muse radar` 重构前 3 秒钩子并做封面 A/B 替换复测。"
        )
    return recs


def _render_bar_rows(items: list[dict[str, Any]], label_key: str) -> str:
    if not items:
        return "<div class='sub'>暂无数据</div>"
    blocks = []
    for item in items:
        score = min(100.0, max(0.0, float(item["avg_roi_score"])))
        blocks.append(
            "<div class='bar-row'>"
            f"<div class='bar-head'><span><b>{html.escape(str(item[label_key]))}</b> · {item['posts']} 条 · {item['views']:,} 播放 · 互动率 {item['engagement_rate_pct']}%</span>"
            f"<span class='score'>{score}/100</span></div>"
            f"<div class='bar'><i style='width:{score}%'></i></div>"
            "</div>"
        )
    return "".join(blocks)


def _render_roi_html(report: dict[str, Any]) -> str:
    s = report["summary"]
    proj_rows = []
    for p in report["projects"]:
        comp = f"{p['avg_completion_rate_pct']}%" if p.get("avg_completion_rate_pct") is not None else "-"
        proj_rows.append(
            "<tr>"
            f"<td><strong>{html.escape(p['topic'])}</strong><div class='sub'>{html.escape(p['project_name'])}</div></td>"
            f"<td><code>{html.escape(p['style'])}</code> / <code>{html.escape(p['persona'])}</code></td>"
            f"<td>{html.escape(', '.join(p['platforms']))}</td>"
            f"<td><b>{p['views']:,}</b></td>"
            f"<td>{p['engagements']:,} ({p['engagement_rate_pct']}%)</td>"
            f"<td>{comp}</td>"
            f"<td>{p['certified_posts']}/{p['posts']}</td>"
            f"<td><span class='pill ok'>{p['avg_roi_score']}</span></td>"
            "</tr>"
        )
    rec_html = "".join(f"<li>{html.escape(r)}</li>" for r in report["recommendations"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Creator Studio 跨期内容 ROI 与归因复盘报告</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1200px; margin:0 auto; }}
header {{ border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:14px; margin-bottom:20px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:15px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.kpi .val {{ font-size:26px; font-weight:800; color:var(--gold); margin-top:6px; }}
.grid2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:16px; margin-bottom:18px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
.card h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
.bar-row {{ margin-bottom:10px; }}
.bar-head {{ display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px; }}
.score {{ color:var(--ok); font-weight:700; }}
.bar {{ height:8px; background:#1c2436; border-radius:99px; overflow:hidden; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
ul {{ margin:6px 0 0; padding-left:20px; line-height:1.75; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>Muse Creator Studio 跨期内容 ROI 与多维归因复盘</h1>
  <div class="sub">扫描目录：{html.escape(report['artifacts_root'])} · 生成时间 (UTC)：{html.escape(report['generated_at'])} · 评分口径：触达 35 + 互动率 30 + 完播率 25 + 证书合规 10</div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">综合 ROI 均分</div><div class="val">{s['avg_roi_score']}/100</div></div>
  <div class="kpi"><div class="lbl">已归因项目 / 回执</div><div class="val">{s['projects_count']} / {s['receipts_count']}</div></div>
  <div class="kpi"><div class="lbl">全平台总播放</div><div class="val">{s['total_views']:,}</div></div>
  <div class="kpi"><div class="lbl">全平台总互动 (率)</div><div class="val">{s['total_engagements']:,}</div><div class="sub">{s['overall_engagement_rate_pct']}%</div></div>
  <div class="kpi"><div class="lbl">V23 证书绑定率</div><div class="val">{s['certified_rate_pct']}%</div></div>
</div>
<div class="grid2">
  <div class="card"><h2>按发布平台归因排行</h2>{_render_bar_rows(report['by_platform'], 'platform')}</div>
  <div class="card"><h2>按选题风格归因排行</h2>{_render_bar_rows(report['by_style'], 'style')}</div>
</div>
<div class="card">
  <h2>下期制作与分发决策建议</h2>
  <ul>{rec_html}</ul>
</div>
<div class="card">
  <h2>跨期项目 ROI 排行榜</h2>
  <table>
    <thead><tr><th>主题与项目</th><th>风格 / 人设</th><th>分发平台</th><th>播放量</th><th>互动 (率)</th><th>均完播率</th><th>证书绑定</th><th>ROI 评分</th></tr></thead>
    <tbody>{"".join(proj_rows) or "<tr><td colspan='8'>暂无发布回执记录</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def build_studio_roi_report(
    artifacts_root: str | Path,
    *,
    output_dir: str | Path | None = None,
    min_views_alert: int = 500,
) -> dict[str, Any]:
    """Build a read-only studio-wide cross-campaign ROI & attribution retrospective report."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    index = list_publish_receipts(root)
    enriched: list[dict[str, Any]] = []
    for r in index["receipts"]:
        score = _compute_receipt_roi_score(r)
        enriched.append({**r, "roi_score": score})

    by_platform = _aggregate_bucket(enriched, "platform")
    by_style = _aggregate_bucket(enriched, "style")
    by_persona = _aggregate_bucket(enriched, "persona")
    projects = _aggregate_projects(enriched)

    avg_roi = round(sum(r["roi_score"] for r in enriched) / len(enriched), 1) if enriched else 0.0
    summary = {
        "ledgers_found": index["ledgers_found"],
        "projects_count": len(projects),
        "receipts_count": len(enriched),
        "certified_count": index["certified_count"],
        "certified_rate_pct": index["certified_rate_pct"],
        "total_views": index["total_views"],
        "total_engagements": index["total_engagements"],
        "overall_engagement_rate_pct": index["engagement_rate_pct"],
        "avg_completion_rate_pct": index["avg_completion_rate_pct"],
        "avg_roi_score": avg_roi,
        "top_platform": by_platform[0]["platform"] if by_platform else None,
        "top_style": by_style[0]["style"] if by_style else None,
        "top_persona": by_persona[0]["persona"] if by_persona else None,
    }
    recommendations = _build_recommendations(
        rows=enriched,
        by_platform=by_platform,
        by_style=by_style,
        by_persona=by_persona,
        min_views_alert=int(min_views_alert),
    )

    report: dict[str, Any] = {
        "schema": "muse_studio_roi_v24",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "summary": summary,
        "by_platform": by_platform,
        "by_style": by_style,
        "by_persona": by_persona,
        "projects": projects,
        "recommendations": recommendations,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "STUDIO_ROI_REPORT.html"
        html_path.write_text(_render_roi_html(report), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            "# Muse Creator Studio 跨期内容 ROI 与归因复盘报告",
            "",
            f"- **扫描目录**：`{root}`",
            f"- **已归因项目 / 回执**：{summary['projects_count']} 项目 / {summary['receipts_count']} 条回执（V23 证书绑定率 {summary['certified_rate_pct']}%）",
            f"- **全平台表现**：总播放 {summary['total_views']:,}｜总互动 {summary['total_engagements']:,}（{summary['overall_engagement_rate_pct']}%）｜综合 ROI 均分 **{summary['avg_roi_score']}/100**",
            f"- **胜出维度**：平台 `{summary['top_platform']}`｜风格 `{summary['top_style']}`｜人设 `{summary['top_persona']}`",
            "",
            "## 下期决策建议",
            "",
            *[f"- {rec}" for rec in recommendations],
            "",
            "## 平台归因排行",
            "",
            "| 平台 | 回执数 | 总播放 | 互动率 | 均完播率 | 证书率 | ROI 均分 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for b in by_platform:
            comp_s = f"{b['avg_completion_rate_pct']}%" if b.get("avg_completion_rate_pct") is not None else "-"
            md_lines.append(
                f"| `{b['platform']}` | {b['posts']} | {b['views']:,} | {b['engagement_rate_pct']}% | {comp_s} | {b['certified_rate_pct']}% | **{b['avg_roi_score']}** |"
            )
        md_path = out / "STUDIO_ROI_REPORT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        report["output_dir"] = str(out)
        report["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "studio_roi_report.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "studio_roi_report.json"
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse roi",
        description="Build studio-wide cross-campaign content ROI & attribution retrospective dashboard.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_roi)")
    parser.add_argument("--min-views-alert", type=int, default=500, help="Views threshold for low-performing alert")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = Path(args.output_dir) if args.output_dir else (Path(args.artifacts_root) / "studio_roi")
    res = build_studio_roi_report(
        args.artifacts_root,
        output_dir=out_dir,
        min_views_alert=args.min_views_alert,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
