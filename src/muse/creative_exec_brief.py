"""Periodic Studio Executive Management Brief (`muse exec-brief`).

Synthesizes an executive, board/partner-ready printable 1-page management brief
across production, hardware telemetry, pre-release readiness, multi-platform ROI,
commercial revenue, client CRM health, watchdog status, and backup posture.

Supports optional `--period YYYY-MM` filtering on dated settlements and publish
receipts while also reporting cumulative studio posture. Exports `EXECUTIVE_BRIEF.html`,
`EXECUTIVE_BRIEF.md`, `executive_brief.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_client_crm import build_client_crm
from muse.creative_ops_digest import build_studio_ops_digest
from muse.creative_publish_receipt import list_publish_receipts
from muse.creative_revenue_ledger import build_studio_revenue_ledger
from muse.creative_studio_audit_all import audit_all_deliveries
from muse.creative_studio_backup import list_studio_backups
from muse.creative_studio_roi import build_studio_roi_report
from muse.creative_studio_watch import load_latest_studio_watch
from muse.hashing import sha256_file as _sha256_file


def _grade_score(score: float) -> str:
    if score >= 92.0:
        return "A+"
    if score >= 85.0:
        return "A"
    if score >= 75.0:
        return "B"
    if score >= 60.0:
        return "C"
    return "D"


def _filter_by_period(items: list[dict[str, Any]], period: str | None, date_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    p = str(period or "").strip()
    if not p or p.lower() == "all":
        return list(items)
    out: list[dict[str, Any]] = []
    for row in items:
        matched = False
        for k in date_keys:
            val = str(row.get(k) or "")
            if val.startswith(p):
                matched = True
                break
        if matched:
            out.append(row)
    return out


def _render_brief_html(brief: dict[str, Any]) -> str:
    sc = brief["scorecard"]
    prod = brief["production"]
    comm = brief["commercial"]
    g_cls = "ok" if sc["health_grade"] in {"A+", "A"} else ("warn" if sc["health_grade"] == "B" else "err")

    rev_lines = " · ".join(
        f"{cur} {vals['total']:,.2f}（可开票 {vals['ready']:,.2f}）"
        for cur, vals in sorted(comm["period_revenue_by_currency"].items())
    ) or "暂无当期结算"

    priorities = "".join(f"<li>{html.escape(p)}</li>" for p in brief["strategic_priorities"])
    risks = "".join(f"<li>{html.escape(r)}</li>" for r in brief["risk_register"]) or "<li>当期无高危经营风险项。</li>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(brief['studio_name'])} — 管理层经营简报 ({html.escape(brief['period'])})</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1040px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:20px 24px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:23px; }}
  h2 {{ margin:0 0 10px; font-size:15.5px; color:#0f172a; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  .badge {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:12px; font-weight:700; }}
  .ok {{ background:#dcfce7; color:#166534; }}
  .warn {{ background:#fef3c7; color:#92400e; }}
  .err {{ background:#fee2e2; color:#991b1b; }}
  ul {{ margin:6px 0 0; padding-left:18px; font-size:13px; line-height:1.7; }}
  @media print {{ body {{ background:#fff; padding:0; }} .card {{ box-shadow:none; break-inside:avoid; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>{html.escape(brief['studio_name'])} · 管理层经营简报 <span class="badge {g_cls}">评级 {html.escape(sc['health_grade'])} ({sc['composite_score']}/100)</span></h1>
    <div class="meta">报告周期：{html.escape(brief['period'])} · 生成时间 (UTC)：{html.escape(brief['generated_at'])} · 巡检状态：{html.escape(sc['watchdog_status'])}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">交付产能 (文案 / 视频)</div><div class="val">{prod['creative_packs']} / {prod['video_bundles']}</div></div>
      <div class="kpi"><div class="lbl">发布闸门均分 (GO/总数)</div><div class="val">{sc['avg_readiness_score']}/100 ({sc['go_count']}/{sc['projects_audited']})</div></div>
      <div class="kpi"><div class="lbl">当期曝光 / ROI 均分</div><div class="val">{comm['period_views']:,} / {comm['avg_roi_score']}</div></div>
      <div class="kpi"><div class="lbl">客户数 (VIP) / 冷备份</div><div class="val">{comm['clients_count']} ({comm['vip_clients_count']}) / {sc['backups_count']} 份</div></div>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <h2>1. 产能与本地算力效率</h2>
      <ul>
        <li>文案合规通过率：<b>{prod['compliance_pass_rate_pct']}%</b> · 视频 QA 通过率：<b>{prod['video_qa_pass_rate_pct']}%</b></li>
        <li>本地硬件加速占比：<b>{prod['hw_accel_ratio_pct']}%</b> · 平均渲染倍速：<b>{prod['avg_speed_x']}x</b></li>
        <li>一键收官数：<b>{prod['closeout_runs']}</b> · 客户门户：<b>{prod['client_portals']}</b> · 磁盘占用：<b>{prod['total_storage_mb']} MB</b></li>
      </ul>
    </div>
    <div class="card">
      <h2>2. 商业营收与客户组合</h2>
      <ul>
        <li>当期商单结算额：<b>{html.escape(rev_lines)}</b></li>
        <li>结算分布：可开票 <b>{comm['period_ready_count']}</b> / 待举证 <b>{comm['period_pending_count']}</b> / 差异挂起 <b>{comm['period_hold_count']}</b></li>
        <li>胜出渠道与风格：<code>{html.escape(comm['top_platform'])}</code> / <code>{html.escape(comm['top_style'])}</code> · 需关注客户：<b>{comm['attention_clients_count']}</b></li>
      </ul>
    </div>
  </div>
  <div class="grid2">
    <div class="card">
      <h2>3. 风险与阻断清单</h2>
      <ul>{risks}</ul>
    </div>
    <div class="card">
      <h2>4. 下周期管理层优先行动</h2>
      <ul>{priorities}</ul>
    </div>
  </div>
</div>
</body>
</html>
"""


def build_executive_brief(
    artifacts_root: str | Path,
    *,
    period: str = "all",
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Synthesize a read-only periodic Studio Executive Management Brief."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    eff_period = str(period or "all").strip() or "all"
    ops = build_studio_ops_digest(root, output_dir=None)
    readiness = audit_all_deliveries(
        root,
        glossary_path=root / "studio_memory" / "brand_glossary.json",
        output_dir=None,
    )
    roi = build_studio_roi_report(root, output_dir=None)
    rev = build_studio_revenue_ledger(root, output_dir=None)
    crm = build_client_crm(root, output_dir=None)
    watch = load_latest_studio_watch(root)
    backups = list_studio_backups(root)

    # Period-filtered settlements & receipts
    all_statements = rev.get("statements") if isinstance(rev.get("statements"), list) else []
    p_statements = _filter_by_period(all_statements, eff_period, ("generated_at", "issued_at"))
    period_rev: dict[str, dict[str, float]] = defaultdict(lambda: {"total": 0.0, "ready": 0.0, "pending_or_hold": 0.0})
    p_ready = 0
    p_pending = 0
    p_hold = 0
    for st in p_statements:
        cur = str(st.get("currency") or "CNY").upper()
        amt = round(float(st.get("grand_total") or 0.0), 2)
        status = str(st.get("settlement_status") or "")
        period_rev[cur]["total"] = round(period_rev[cur]["total"] + amt, 2)
        if status == "READY_FOR_INVOICE":
            p_ready += 1
            period_rev[cur]["ready"] = round(period_rev[cur]["ready"] + amt, 2)
        elif status == "HOLD_DISCREPANCY":
            p_hold += 1
            period_rev[cur]["pending_or_hold"] = round(period_rev[cur]["pending_or_hold"] + amt, 2)
        else:
            p_pending += 1
            period_rev[cur]["pending_or_hold"] = round(period_rev[cur]["pending_or_hold"] + amt, 2)

    listed_receipts = list_publish_receipts(root)
    all_receipts = listed_receipts.get("receipts") if isinstance(listed_receipts.get("receipts"), list) else []
    p_receipts = _filter_by_period(all_receipts, eff_period, ("published_at", "recorded_at", "updated_at"))
    period_views = sum(int(r.get("views") or 0) for r in p_receipts)

    # Composite executive score (0-100)
    comp_rate = float(ops["kpis"].get("compliance_pass_rate_pct", 100.0))
    avg_ready = float(readiness.get("avg_readiness_score") or 0.0) if readiness.get("projects_audited", 0) > 0 else 80.0
    roi_score = float(roi["summary"].get("avg_roi_score") or 75.0) if roi["summary"].get("receipts_count", 0) > 0 else 75.0
    penalty = (8.0 if p_hold > 0 else 0.0) + (5.0 if backups.get("backups_count", 0) == 0 else 0.0)
    composite = round(max(0.0, min(100.0, comp_rate * 0.30 + avg_ready * 0.35 + roi_score * 0.35 - penalty)), 1)
    grade = _grade_score(composite)

    risks: list[str] = []
    if readiness.get("nogo_count", 0) > 0:
        risks.append(f"发布放行矩阵存在 {readiness['nogo_count']} 个 NO-GO 项目待整改，影响批量交付周期。")
    if p_hold > 0:
        risks.append(f"当期有 {p_hold} 份商单结算单处于 HOLD_DISCREPANCY，需核对 V23 证书与发布回执后方可开票。")
    if crm["summary"]["attention_clients_count"] > 0:
        risks.append(f"CRM 档案中有 {crm['summary']['attention_clients_count']} 家客户处于 ATTENTION 状态，需优先跟进验收与回款。")
    if backups.get("backups_count", 0) == 0:
        risks.append("尚未生成工作室记忆与台账冷备包，存在换机或意外丢失运营资产风险。")

    priorities: list[str] = []
    if p_hold > 0 or readiness.get("nogo_count", 0) > 0:
        priorities.append("优先清零 NO-GO 与 HOLD_DISCREPANCY 阻断项，再执行 `muse closeout --strict` 完成商业收官。")
    if roi["summary"].get("receipts_count", 0) > 0:
        priorities.append(
            f"围绕高 ROI 组合（平台 `{roi['summary']['top_platform']}` / 风格 `{roi['summary']['top_style']}`）执行 `muse blueprint` 锁定下期排期。"
        )
    if crm["summary"]["vip_clients_count"] > 0:
        priorities.append(f"使用 `muse ratecard` 输出最新媒体刊例，向 {crm['summary']['vip_clients_count']} 家 VIP 客户发起下季度续约提案。")
    if backups.get("backups_count", 0) == 0:
        priorities.append("立即运行 `muse studio-backup export` 建立 SHA-256 验签冷备，并定期执行 `muse studio-watch` 追踪退化。")
    if not priorities:
        priorities.append("各项指标健康，保持按周运行 `muse cockpit` 与 `muse studio-watch` 持续扩产。")

    tel = ops["telemetry_summary"]
    brief: dict[str, Any] = {
        "schema": "muse_exec_brief_v31",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "studio_name": str(studio_name or "Muse Creator Studio").strip(),
        "period": eff_period,
        "artifacts_root": str(root),
        "scorecard": {
            "composite_score": composite,
            "health_grade": grade,
            "projects_audited": readiness["projects_audited"],
            "go_count": readiness["go_count"],
            "hold_count": readiness["hold_count"],
            "nogo_count": readiness["nogo_count"],
            "avg_readiness_score": readiness["avg_readiness_score"],
            "watchdog_status": str(watch.get("watch_status") or "UNINITIALIZED"),
            "backups_count": int(backups.get("backups_count") or 0),
        },
        "production": {
            "creative_packs": ops["kpis"]["creative_packs"],
            "video_bundles": ops["kpis"]["video_bundles"],
            "compliance_pass_rate_pct": ops["kpis"]["compliance_pass_rate_pct"],
            "video_qa_pass_rate_pct": ops["kpis"]["video_qa_pass_rate_pct"],
            "closeout_runs": ops["kpis"].get("closeout_runs", 0),
            "client_portals": ops["kpis"].get("client_portals", 0),
            "total_storage_mb": ops["kpis"]["total_storage_mb"],
            "hw_accel_ratio_pct": tel.get("hw_accel_ratio_pct", 100.0),
            "avg_speed_x": tel.get("avg_speed_x", 0.0),
        },
        "commercial": {
            "period_statements_count": len(p_statements),
            "period_ready_count": p_ready,
            "period_pending_count": p_pending,
            "period_hold_count": p_hold,
            "period_revenue_by_currency": {k: dict(v) for k, v in sorted(period_rev.items())},
            "period_receipts_count": len(p_receipts),
            "period_views": period_views,
            "avg_roi_score": float(roi["summary"].get("avg_roi_score") or 0.0),
            "top_platform": str(roi["summary"].get("top_platform") or "—"),
            "top_style": str(roi["summary"].get("top_style") or "—"),
            "clients_count": crm["summary"]["clients_count"],
            "vip_clients_count": crm["summary"]["vip_clients_count"],
            "attention_clients_count": crm["summary"]["attention_clients_count"],
        },
        "risk_register": risks,
        "strategic_priorities": priorities,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "EXECUTIVE_BRIEF.html"
        html_path.write_text(_render_brief_html(brief), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            f"# {brief['studio_name']} · 管理层经营简报（{eff_period}）",
            "",
            f"- **经营评级**：`{grade}`（综合分 {composite}/100）｜**巡检状态**：`{brief['scorecard']['watchdog_status']}`",
            f"- **产能与质量**：{ops['kpis']['creative_packs']} 文案包 / {ops['kpis']['video_bundles']} 双画幅成片｜放行矩阵 GO {readiness['go_count']}/{readiness['projects_audited']}（均分 {readiness['avg_readiness_score']}）",
            f"- **当期商业表现**：商单 {len(p_statements)} 份（可开票 {p_ready} / 待举证 {p_pending} / 挂起 {p_hold}）｜当期曝光 {period_views:,}｜客户 {crm['summary']['clients_count']} 家（VIP {crm['summary']['vip_clients_count']}）",
            "",
            "## 风险清单",
            "",
            *([f"- {r}" for r in risks] if risks else ["- 无高危经营风险项。"]),
            "",
            "## 下周期优先行动",
            "",
            *[f"- {p}" for p in priorities],
        ]
        md_path = out / "EXECUTIVE_BRIEF.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        brief["output_dir"] = str(out)
        brief["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "executive_brief.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "executive_brief.json"
        json_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return brief


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse exec-brief",
        description="Generate a printable 1-page Studio Executive Management Brief.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--period", default="all", help="Period filter prefix (e.g. 2026-12 or all)")
    parser.add_argument("--studio-name", default="Muse Creator Studio")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_exec_brief)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = args.output_dir if args.output_dir is not None else (Path(args.artifacts_root) / "studio_exec_brief")
    res = build_executive_brief(
        args.artifacts_root,
        period=args.period,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
