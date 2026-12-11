"""Unified Offline Studio Executive Cockpit (`muse cockpit`).

Read-only single-pane command center unifying all Muse Creator Studio operational, quality,
hardware telemetry, ROI attribution, and financial revenue signals into one offline portal:
  - Production & Compliance Ops Digest
  - Studio-Wide Release Readiness Matrix (`muse audit-all`)
  - Hardware & Pipeline Telemetry (`muse telemetry`)
  - Cross-Campaign Content ROI (`muse roi`)
  - Multi-Currency Revenue Ledger (`muse revenue`)
  - Deep-links to every generated offline HTML dashboard & Client Handover Portal under `artifacts_root`
  - Exports `STUDIO_COCKPIT.html`, `STUDIO_COCKPIT.md`, `studio_cockpit.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_revenue_ledger import build_studio_revenue_ledger
from muse.creative_studio_audit_all import audit_all_deliveries
from muse.creative_studio_roi import build_studio_roi_report
from muse.hashing import sha256_file as _sha256_file

_DASHBOARD_LABELS = {
    "STUDIO_WEEKLY_DIGEST.html": "运营周报仪表盘",
    "STUDIO_READINESS_MATRIX.html": "全库发布就绪矩阵",
    "STUDIO_TELEMETRY.html": "硬件吞吐遥测看板",
    "PODCAST_HUB.html": "播客 RSS 中心",
    "STUDIO_ROI_REPORT.html": "跨期内容 ROI 复盘",
    "SPRINT_BLUEPRINT.html": "下期选题蓝图",
    "STUDIO_REVENUE_LEDGER.html": "营收与回款台账",
    "STUDIO_RELEASE_CALENDAR.html": "多平台发布排期日历",
    "STUDIO_WATCH_REPORT.html": "巡检与异常告警快照",
    "REVISION_DIFF.html": "改稿验收对比单",
    "CLIENT_CRM_HUB.html": "客户与赞助商 CRM 档案库",
    "RETENTION_AUDIT.html": "分层归档与瘦身审计",
    "MEDIA_RATECARD.html": "对外媒体刊例与报价单",
    "EXECUTIVE_BRIEF.html": "管理层经营简报",
    "SPONSOR_PROPOSAL.html": "客户定制商单提案",
    "PRODUCTION_SCHEDULE.html": "商单排期甘特看板",
    "RECEIVABLES_LEDGER.html": "应收账款回款台账",
    "PROJECT_PNL_REPORT.html": "单项目成本与净利润台账",
    "QUARTERLY_TAX_PACK.html": "季度财税与发票备查包",
    "CLIENT_HANDOVER_PORTAL.html": "客户交付门户",
}


def _discover_dashboards(root: Path, out_root: Path | None) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    seen_names: set[str] = set()
    for fname, label in _DASHBOARD_LABELS.items():
        matches = sorted(root.rglob(fname), key=lambda p: p.stat().st_mtime, reverse=True)
        for fp in matches[: (3 if fname == "CLIENT_HANDOVER_PORTAL.html" else 1)]:
            rel = fp.relative_to(root).as_posix()
            if rel in seen_names:
                continue
            seen_names.add(rel)
            href = (
                os.path.relpath(str(fp.resolve()), str(out_root.resolve())).replace("\\", "/")
                if out_root is not None
                else rel
            )
            title = f"{label} ({fp.parent.parent.name})" if fname == "CLIENT_HANDOVER_PORTAL.html" else label
            found.append({"label": title, "filename": fname, "rel_path": rel, "href": href})
    return found


def _compute_health_index(
    *,
    ops: dict[str, Any],
    readiness: dict[str, Any],
    roi: dict[str, Any],
    revenue: dict[str, Any],
) -> float:
    """Compute a transparent 0-100 Studio Health Index across 4 executive pillars."""
    # 1. Production & Compliance (25 pts)
    comp_rate = float(ops["kpis"].get("compliance_pass_rate_pct", 100.0))
    prod_pts = (comp_rate / 100.0) * 25.0

    # 2. Pre-Release Readiness (25 pts)
    avg_ready = float(readiness.get("avg_readiness_score", 0.0)) if readiness.get("projects_audited", 0) > 0 else 80.0
    ready_pts = (avg_ready / 100.0) * 25.0

    # 3. ROI & Certification Hygiene (25 pts)
    roi_s = roi["summary"]
    if roi_s.get("receipts_count", 0) > 0:
        roi_pts = (float(roi_s.get("avg_roi_score", 0.0)) / 100.0) * 25.0
    else:
        roi_pts = 18.0

    # 4. Revenue Settlement Health (25 pts)
    rev_s = revenue["summary"]
    if rev_s.get("statements_count", 0) > 0:
        inv_ratio = rev_s["ready_for_invoice_count"] / rev_s["statements_count"]
        rev_pts = inv_ratio * 25.0
    else:
        rev_pts = 20.0

    return round(min(100.0, max(0.0, prod_pts + ready_pts + roi_pts + rev_pts)), 1)


def _render_cockpit_html(cockpit: dict[str, Any]) -> str:
    p = cockpit["pillars"]
    rev_chips = []
    for cur, b in p["revenue"]["by_currency"].items():
        rev_chips.append(
            f"<div class='kpi'><div class='lbl'>{html.escape(cur)} 商单营收（可开票 / 总额）</div>"
            f"<div class='val'>{html.escape(cur)} {b['ready_total']:,.2f}</div>"
            f"<div class='sub'>总额 {b['grand_total']:,.2f} · 有效 eCPM {b['effective_ecpm']:,.2f}</div></div>"
        )
    rev_block = "".join(rev_chips) or "<div class='kpi'><div class='lbl'>商单营收</div><div class='val'>暂无结算单</div></div>"
    links_html = "".join(
        f"<a class='btn' href='{html.escape(d['href'])}' target='_blank'>{html.escape(d['label'])}</a>"
        for d in cockpit["dashboards"]
    )
    alerts_html = "".join(f"<li>{html.escape(a)}</li>" for a in cockpit["executive_actions"])
    hi = cockpit["studio_health_index"]
    hi_cls = "ok" if hi >= 80 else "warn"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Creator Studio 高管总控驾驶舱</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1220px; margin:0 auto; }}
.hero {{ border:2px solid var(--gold); border-radius:16px; padding:22px; background:var(--card); margin-bottom:18px; }}
h1 {{ margin:0; font-size:25px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.bar {{ height:10px; background:#1c2436; border-radius:99px; overflow:hidden; margin-top:12px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:13px; margin-bottom:18px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:15px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.kpi .val {{ font-size:24px; font-weight:800; color:var(--gold); margin-top:6px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }}
.card h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
.links {{ display:flex; gap:9px; flex-wrap:wrap; }}
.btn {{ display:inline-block; padding:7px 13px; border-radius:8px; background:var(--gold); color:#11141c; font-size:13px; font-weight:700; text-decoration:none; }}
.pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
ul {{ margin:6px 0 0; padding-left:20px; line-height:1.75; }}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
    <h1>Muse Creator Studio 高管总控驾驶舱</h1>
    <span class="pill {hi_cls}">工作室健康指数 {hi}/100</span>
  </div>
  <div class="sub">扫描根目录：{html.escape(cockpit['artifacts_root'])} · 生成时间 (UTC)：{html.escape(cockpit['generated_at'])} · 总占用空间：{p['production']['total_storage_mb']} MB</div>
  <div class="bar"><i style="width:{hi}%"></i></div>
</div>
<div class="kpis">
  <div class="kpi"><div class="lbl">产能与合规</div><div class="val">{p['production']['creative_packs']} 包 / {p['production']['video_bundles']} 成片</div><div class="sub">合规通过率 {p['production']['compliance_pass_rate_pct']}% · 硬件加速 {p['telemetry']['hw_accel_ratio_pct']}%</div></div>
  <div class="kpi"><div class="lbl">全库发布就绪矩阵</div><div class="val">GO {p['readiness']['go_count']} / {p['readiness']['projects_audited']}</div><div class="sub">HOLD {p['readiness']['hold_count']} · NO-GO {p['readiness']['nogo_count']} · 均分 {p['readiness']['avg_readiness_score']}</div></div>
  <div class="kpi"><div class="lbl">跨期内容 ROI</div><div class="val">{p['roi']['avg_roi_score']}/100</div><div class="sub">{p['roi']['receipts_count']} 回执 · 播放 {p['roi']['total_views']:,} · 胜出 {html.escape(str(p['roi']['top_platform'] or '-'))}</div></div>
  {rev_block}
</div>
<div class="card">
  <h2>全局离线仪表盘直达入口 ({len(cockpit['dashboards'])})</h2>
  <div class="links">{links_html or "<span class='sub'>暂无已生成的子仪表盘 HTML</span>"}</div>
</div>
<div class="card">
  <h2>高管优先行动建议</h2>
  <ul>{alerts_html}</ul>
</div>
</div>
</body>
</html>
"""


def build_studio_cockpit(
    artifacts_root: str | Path,
    *,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a read-only unified Studio Executive Cockpit across all operational pillars."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    out_root = Path(output_dir).resolve() if output_dir is not None else None
    ops = build_studio_ops_digest(root, output_dir=None)
    readiness = audit_all_deliveries(
        root,
        glossary_path=root / "studio_memory" / "brand_glossary.json",
        output_dir=None,
    )
    roi = build_studio_roi_report(root, output_dir=None)
    revenue = build_studio_revenue_ledger(root, output_dir=None)
    dashboards = _discover_dashboards(root, out_root)

    health_index = _compute_health_index(ops=ops, readiness=readiness, roi=roi, revenue=revenue)

    actions: list[str] = []
    if readiness["nogo_count"] > 0:
        actions.append(f"全库放行矩阵存在 {readiness['nogo_count']} 个 NO-GO 阻断项目，建议优先补齐缺失成片或清零审片阻断项。")
    if revenue["summary"]["hold_discrepancy_count"] > 0:
        actions.append(f"财务台账有 {revenue['summary']['hold_discrepancy_count']} 份商单结算单处于 HOLD_DISCREPANCY，请核验 V23 证书与保底播放 SLA。")
    if roi["summary"]["receipts_count"] > 0:
        actions.append(
            f"跨期 ROI 均分 {roi['summary']['avg_roi_score']}/100，胜出平台 `{roi['summary']['top_platform']}` / 风格 `{roi['summary']['top_style']}`，可直接运行 `muse blueprint` 生成下期排期。"
        )
    else:
        actions.append("尚未登记多平台发布回执，发布后执行 `muse receipt record` 即可激活跨期 ROI 与商单结算闭环。")
    if not actions:
        actions.append("工作室全链路指标健康，可按 `muse blueprint` 排期持续批量生产。")

    cockpit: dict[str, Any] = {
        "schema": "muse_studio_cockpit_v27",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "studio_health_index": health_index,
        "pillars": {
            "production": {
                "creative_packs": ops["kpis"]["creative_packs"],
                "video_bundles": ops["kpis"]["video_bundles"],
                "compliance_pass_rate_pct": ops["kpis"]["compliance_pass_rate_pct"],
                "total_storage_mb": ops["kpis"]["total_storage_mb"],
            },
            "telemetry": ops["telemetry_summary"],
            "readiness": {
                "projects_audited": readiness["projects_audited"],
                "go_count": readiness["go_count"],
                "hold_count": readiness["hold_count"],
                "nogo_count": readiness["nogo_count"],
                "avg_readiness_score": readiness["avg_readiness_score"],
            },
            "roi": roi["summary"],
            "revenue": {
                "summary": revenue["summary"],
                "by_currency": revenue["by_currency"],
            },
        },
        "dashboards": dashboards,
        "executive_actions": actions,
    }

    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out_root / "STUDIO_COCKPIT.html"
        html_path.write_text(_render_cockpit_html(cockpit), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            "# Muse Creator Studio 高管总控驾驶舱",
            "",
            f"- **工作室健康指数**：**{health_index}/100**｜**扫描目录**：`{root}`",
            f"- **产能与放行**：{ops['kpis']['creative_packs']} 文案包 / {ops['kpis']['video_bundles']} 双画幅成片｜放行矩阵 GO {readiness['go_count']}/{readiness['projects_audited']}（均分 {readiness['avg_readiness_score']}）",
            f"- **ROI 与商业营收**：ROI 均分 {roi['summary']['avg_roi_score']}/100（{roi['summary']['receipts_count']} 回执，总播放 {roi['summary']['total_views']:,}）｜商单结算单 {revenue['summary']['statements_count']} 份（可开票 {revenue['summary']['ready_for_invoice_count']}）",
            "",
            "## 优先行动建议",
            "",
            *[f"- {a}" for a in actions],
        ]
        md_path = out_root / "STUDIO_COCKPIT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        cockpit["output_dir"] = str(out_root)
        cockpit["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "studio_cockpit.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out_root / "studio_cockpit.json"
        json_path.write_text(json.dumps(cockpit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out_root / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return cockpit


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse cockpit",
        description="Build the unified offline Muse Creator Studio Executive Cockpit dashboard.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_cockpit)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = Path(args.output_dir) if args.output_dir else (Path(args.artifacts_root) / "studio_cockpit")
    res = build_studio_cockpit(args.artifacts_root, output_dir=out_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
