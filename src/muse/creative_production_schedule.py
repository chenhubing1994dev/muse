"""Offline Multi-Project Production Schedule, Gantt Board & Capacity Conflict Detector (`muse schedule`).

Scans an artifacts workspace read-only across V32 sponsor proposals (`sponsor_proposal.json`)
and active/delivered project runs (`creative_pack.json`, `release_gate.json`, `closeout_manifest.json`,
`sponsor_settlement.json`) to construct a unified production schedule:
  - Visual zero-CDN Gantt timeline across active & proposed engagements
  - Daily concurrency workload vs. studio workstation capacity (`--max-concurrent`, default 2)
  - Automatic detection of capacity overload days, milestone date collisions, and overdue milestones
  - Exports `PRODUCTION_SCHEDULE.html`, `PRODUCTION_SCHEDULE.md`, `production_schedule.json`,
    UTF-8-BOM `production_schedule.csv`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_SKIP_DIRS = {
    "studio_backups",
    "studio_schedules",
    "studio_receivables",
    "studio_retention",
    "studio_crm",
    "studio_watch",
    "studio_cockpit",
    "studio_digest",
    "studio_revenue",
    "studio_roi",
    "studio_audit_all",
    "studio_ratecard",
    "studio_exec_brief",
    "delivery_diff",
    "verified_archive",
    "templates",
    "__pycache__",
}


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_production_schedule._safe_json", exc)
        return {}


def _parse_iso_date(raw: Any) -> date | None:
    if not raw:
        return None
    text = str(raw).strip()
    if len(text) >= 10:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    return None


def _is_skipped(root: Path, path: Path) -> bool:
    rel_parts = set(path.relative_to(root).parts[:-1])
    if rel_parts & _SKIP_DIRS:
        return True
    return any(p.startswith(("backup_restore", "backup_e2e", "channel_production_")) for p in rel_parts)


def _discover_schedule_items(root: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    # 1. Discover V32 sponsor proposals
    for fp in sorted(root.rglob("sponsor_proposal.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        if not doc or not doc.get("proposal_code"):
            continue
        code = str(doc["proposal_code"])
        if code in seen_codes:
            continue
        seen_codes.add(code)

        raw_ms = doc.get("milestones") if isinstance(doc.get("milestones"), list) else []
        milestones: list[dict[str, Any]] = []
        dates: list[date] = []
        for m in raw_ms:
            if not isinstance(m, dict):
                continue
            dt = _parse_iso_date(m.get("target_date"))
            if dt:
                dates.append(dt)
                milestones.append(
                    {
                        "phase": str(m.get("phase") or "Milestone"),
                        "target_date": dt.isoformat(),
                        "deliverable": str(m.get("deliverable") or ""),
                    }
                )
        fallback_dt = _parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)
        start_dt = min(dates) if dates else fallback_dt
        end_dt = max(dates) if dates else (start_dt + timedelta(days=7))
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        pkg = doc.get("selected_package") if isinstance(doc.get("selected_package"), dict) else {}

        items.append(
            {
                "item_id": code,
                "source_type": "proposal",
                "title": str(doc.get("campaign_title") or code),
                "client_name": str(doc.get("client_name") or "未命名客户"),
                "status": "PROPOSED",
                "start_date": start_dt.isoformat(),
                "end_date": end_dt.isoformat(),
                "episodes": int(doc.get("episodes") or 1),
                "tier_name": str(pkg.get("name") or pkg.get("tier_id") or "—"),
                "currency": str(doc.get("currency") or "CNY"),
                "contract_value": float(fin.get("grand_total") or 0.0),
                "rel_dir": fp.parent.relative_to(root).as_posix(),
                "milestones": milestones,
            }
        )

    # 2. Discover project deliveries & scaffold runs
    seen_dirs: set[Path] = set()
    for pack_fp in sorted(root.rglob("creative_pack.json")):
        if _is_skipped(root, pack_fp):
            continue
        d = pack_fp.parent.resolve()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)

        pack = _safe_json(pack_fp)
        closeout = _safe_json(d / "closeout_report" / "closeout_manifest.json")
        gate = _safe_json(d / "release_gate" / "release_gate.json")
        stmt = _safe_json(d / "sponsor_settlement" / "sponsor_settlement.json")
        origin = _safe_json(d / "TEMPLATE_ORIGIN.json")

        if closeout or stmt.get("settlement_status") == "READY_FOR_INVOICE":
            status = "CLOSED"
        elif gate.get("verdict") == "GO":
            status = "READY"
        else:
            status = "IN_PROGRESS"

        base_dt = (
            _parse_iso_date(origin.get("applied_at"))
            or _parse_iso_date(pack.get("generated_at"))
            or _parse_iso_date(stmt.get("generated_at"))
            or date.fromtimestamp(pack_fp.stat().st_mtime)
        )
        span_days = 4 if status == "IN_PROGRESS" else 2
        end_dt = base_dt + timedelta(days=span_days)
        client_name = str(
            stmt.get("sponsor_name")
            or closeout.get("client")
            or origin.get("client")
            or "自制栏目"
        ).strip()
        fin = stmt.get("financials") if isinstance(stmt.get("financials"), dict) else {}
        rel_dir = d.relative_to(root).as_posix()

        milestones = [
            {
                "phase": "P1 · 制作启动",
                "target_date": base_dt.isoformat(),
                "deliverable": f"脚本/素材建档（{pack.get('style') or 'default'}）",
            },
            {
                "phase": "P2 · 目标交付",
                "target_date": end_dt.isoformat(),
                "deliverable": "通过 V22 总闸门与 V23 交付签收",
            },
        ]
        items.append(
            {
                "item_id": f"PROJ-{d.name.upper()[:24]}",
                "source_type": "project",
                "title": str(pack.get("topic") or d.name),
                "client_name": client_name,
                "status": status,
                "start_date": base_dt.isoformat(),
                "end_date": end_dt.isoformat(),
                "episodes": 1,
                "tier_name": f"模板:{origin['template_id']}" if origin.get("template_id") else str(pack.get("style") or "studio"),
                "currency": str(fin.get("currency") or "CNY"),
                "contract_value": float(fin.get("grand_total") or 0.0),
                "rel_dir": rel_dir,
                "milestones": milestones,
            }
        )

    items.sort(key=lambda r: (r["start_date"], r["status"], r["item_id"]))
    return items


def _render_schedule_html(report: dict[str, Any]) -> str:
    summary = report["summary"]
    items = report["items"]
    conflicts = report["capacity_conflicts"]
    collisions = report["milestone_collisions"]
    overdue = report["overdue_milestones"]

    health = summary["schedule_health"]
    health_cls = "ok" if health == "HEALTHY" else ("bad" if health == "CRITICAL" else "warn")

    # Compute Gantt axis bounds
    all_starts = [_parse_iso_date(it["start_date"]) for it in items]
    all_ends = [_parse_iso_date(it["end_date"]) for it in items]
    valid_starts = [d for d in all_starts if d is not None]
    valid_ends = [d for d in all_ends if d is not None]
    if valid_starts and valid_ends:
        axis_min = min(valid_starts)
        axis_max = max(valid_ends)
    else:
        axis_min = _parse_iso_date(report["as_of"]) or date.today()
        axis_max = axis_min + timedelta(days=14)
    total_days = max(1, (axis_max - axis_min).days + 1)

    status_color = {
        "PROPOSED": "#60a5fa",
        "IN_PROGRESS": "#f59e0b",
        "READY": "#34d399",
        "CLOSED": "#64748b",
    }

    gantt_rows = []
    for it in items:
        s_dt = _parse_iso_date(it["start_date"]) or axis_min
        e_dt = _parse_iso_date(it["end_date"]) or s_dt
        left_pct = max(0.0, ((s_dt - axis_min).days / total_days) * 100.0)
        width_pct = max(4.0, (((e_dt - s_dt).days + 1) / total_days) * 100.0)
        width_pct = min(width_pct, 100.0 - left_pct)
        bar_bg = status_color.get(it["status"], "#d4a359")
        val_txt = f"{it['currency']} {it['contract_value']:,.2f}" if it["contract_value"] > 0 else "—"
        gantt_rows.append(
            "<tr>"
            f"<td><b>{html.escape(it['item_id'])}</b><br><span class='meta'>{html.escape(it['title'])}</span></td>"
            f"<td>{html.escape(it['client_name'])}</td>"
            f"<td><span class='badge' style='background:{bar_bg}22;color:{bar_bg};border:1px solid {bar_bg}55;'>{html.escape(it['status'])}</span></td>"
            f"<td><code>{html.escape(it['start_date'])}</code> → <code>{html.escape(it['end_date'])}</code></td>"
            f"<td>{html.escape(val_txt)}</td>"
            "<td class='gantt-cell'>"
            f"<div class='gantt-track'><div class='gantt-bar' style='left:{left_pct:.1f}%;width:{width_pct:.1f}%;background:{bar_bg};' title='{html.escape(it['start_date'])} ~ {html.escape(it['end_date'])}'></div></div>"
            "</td>"
            "</tr>"
        )

    conflict_rows = "".join(
        f"<tr><td><code>{html.escape(c['date'])}</code></td><td><b>{c['concurrent_count']} / {c['max_concurrent']}</b></td>"
        f"<td><span class='pill {'bad' if c['severity']=='CRITICAL' else 'warn'}'>{html.escape(c['severity'])}</span></td>"
        f"<td>{html.escape('、'.join(c['items']))}</td></tr>"
        for c in conflicts
    ) or "<tr><td colspan='4' class='meta'>无产能过载日期，当前工作站排期安全。</td></tr>"

    overdue_rows = "".join(
        f"<tr><td><code>{html.escape(o['ref_code'])}</code></td><td>{html.escape(o['client_name'])}</td>"
        f"<td>{html.escape(o['phase'])}</td><td><code>{html.escape(o['target_date'])}</code></td>"
        f"<td><span class='pill bad'>逾期 {o['days_overdue']} 天</span></td></tr>"
        for o in overdue
    ) or "<tr><td colspan='5' class='meta'>暂无逾期里程碑。</td></tr>"

    collision_note = (
        f"检测到 <b>{len(collisions)}</b> 个日期存在多项目里程碑同日交付撞期，建议错峰审片与渲染。"
        if collisions
        else "未检测到多项目同日里程碑撞期。"
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse 商单排期甘特看板与产能冲突检测</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#0d111a; color:#eef2f7; margin:0; padding:26px; }}
  .wrap {{ max-width:1180px; margin:0 auto; }}
  .card {{ background:#141b29; border:1px solid #253047; border-radius:12px; padding:18px 22px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:22px; color:#d4a359; }}
  h2 {{ margin:0 0 12px; font-size:15.5px; color:#d4a359; }}
  .meta {{ color:#94a3b8; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-top:14px; }}
  .kpi {{ background:#0e1420; border:1px solid #253047; border-radius:10px; padding:12px; }}
  .kpi span {{ display:block; font-size:11.5px; color:#94a3b8; margin-bottom:4px; }}
  .kpi b {{ font-size:20px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid #253047; vertical-align:middle; }}
  th {{ color:#94a3b8; background:#0f1623; }}
  .gantt-cell {{ min-width:240px; }}
  .gantt-track {{ position:relative; height:14px; background:#0b0f18; border:1px solid #253047; border-radius:999px; overflow:hidden; }}
  .gantt-bar {{ position:absolute; top:1px; bottom:1px; border-radius:999px; }}
  .badge, .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .pill.ok {{ background:rgba(52,211,153,.15); color:#34d399; }}
  .pill.warn {{ background:rgba(245,158,11,.15); color:#f59e0b; }}
  .pill.bad {{ background:rgba(248,113,113,.15); color:#f87171; }}
  @media print {{ body {{ background:#fff; color:#111; padding:0; }} .card, .kpi {{ background:#fff; color:#111; border-color:#cbd5e1; }} h1, h2 {{ color:#111; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>{html.escape(report['studio_name'])} · 商单排期甘特看板与产能冲突检测</h1>
    <div class="meta">基准日期：<code>{html.escape(report['as_of'])}</code> · 时间轴范围：<code>{axis_min.isoformat()}</code> ~ <code>{axis_max.isoformat()}</code>（共 {total_days} 天）· 单机并行上限：{report['max_concurrent']} 个项目 · 排期健康度：<span class="pill {health_cls}">{html.escape(health)}</span></div>
    <div class="kpis">
      <div class="kpi"><span>总排期项目 / 提案</span><b>{summary['total_items']}</b></div>
      <div class="kpi"><span>提案待启动 / 进行中</span><b>{summary['proposed_count']} / {summary['in_progress_count']}</b></div>
      <div class="kpi"><span>峰值单日并行数</span><b>{summary['peak_daily_concurrency']}</b></div>
      <div class="kpi"><span>产能过载天数</span><b>{summary['overloaded_days_count']}</b></div>
      <div class="kpi"><span>逾期里程碑</span><b>{summary['overdue_milestones_count']}</b></div>
    </div>
  </div>
  <div class="card">
    <h2>1. 多项目排期甘特时间轴</h2>
    <table>
      <thead><tr><th>编号与主题</th><th>客户</th><th>状态</th><th>起止周期</th><th>合同额</th><th>甘特时间条（{axis_min.isoformat()} → {axis_max.isoformat()}）</th></tr></thead>
      <tbody>{"".join(gantt_rows) if gantt_rows else "<tr><td colspan='6' class='meta'>暂无排期记录。</td></tr>"}</tbody>
    </table>
    <div class="meta" style="margin-top:10px;">{collision_note}</div>
  </div>
  <div class="card">
    <h2>2. 工作站产能过载冲突（上限 {report['max_concurrent']} 并行）</h2>
    <table>
      <thead><tr><th>过载日期</th><th>并行负载</th><th>严重度</th><th>冲突项目列表</th></tr></thead>
      <tbody>{conflict_rows}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>3. 逾期里程碑预警</h2>
    <table>
      <thead><tr><th>项目/提案编号</th><th>客户</th><th>里程碑阶段</th><th>原定日期</th><th>状态</th></tr></thead>
      <tbody>{overdue_rows}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def _render_schedule_csv(items: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["item_id", "source_type", "client_name", "title", "status", "start_date", "end_date", "episodes", "currency", "contract_value", "rel_dir"])
    for it in items:
        writer.writerow([
            it["item_id"],
            it["source_type"],
            it["client_name"],
            it["title"],
            it["status"],
            it["start_date"],
            it["end_date"],
            it["episodes"],
            it["currency"],
            f"{it['contract_value']:.2f}",
            it["rel_dir"],
        ])
    return "\ufeff" + buf.getvalue()


def build_production_schedule(
    artifacts_root: str | Path,
    *,
    as_of: str | None = None,
    max_concurrent: int = 2,
    window_days: int = 45,
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build an offline multi-project Gantt production schedule and detect capacity conflicts."""
    root = Path(artifacts_root).resolve()
    as_of_dt = _parse_iso_date(as_of) or datetime.now(timezone.utc).date()
    cap_limit = max(1, int(max_concurrent))
    win_days = max(7, int(window_days))

    items = _discover_schedule_items(root) if root.is_dir() else []

    daily_active: dict[str, list[str]] = defaultdict(list)
    daily_milestones: dict[str, list[dict[str, str]]] = defaultdict(list)
    overdue_milestones: list[dict[str, Any]] = []
    total_milestones = 0

    for it in items:
        active_load = it["status"] in {"PROPOSED", "IN_PROGRESS"}
        s_dt = _parse_iso_date(it["start_date"])
        e_dt = _parse_iso_date(it["end_date"])
        if active_load and s_dt and e_dt:
            cur_dt = s_dt
            step_cap = 0
            while cur_dt <= e_dt and step_cap < win_days * 2:
                daily_active[cur_dt.isoformat()].append(it["item_id"])
                cur_dt += timedelta(days=1)
                step_cap += 1

        for ms in it["milestones"]:
            total_milestones += 1
            m_dt = _parse_iso_date(ms["target_date"])
            if not m_dt:
                continue
            daily_milestones[m_dt.isoformat()].append(
                {
                    "ref_code": it["item_id"],
                    "client_name": it["client_name"],
                    "phase": ms["phase"],
                }
            )
            if it["status"] in {"PROPOSED", "IN_PROGRESS"} and m_dt < as_of_dt:
                overdue_milestones.append(
                    {
                        "ref_code": it["item_id"],
                        "client_name": it["client_name"],
                        "phase": ms["phase"],
                        "target_date": m_dt.isoformat(),
                        "days_overdue": (as_of_dt - m_dt).days,
                    }
                )

    capacity_conflicts: list[dict[str, Any]] = []
    peak_concurrency = 0
    for day_str in sorted(daily_active):
        active_list = daily_active[day_str]
        cnt = len(active_list)
        peak_concurrency = max(peak_concurrency, cnt)
        if cnt > cap_limit:
            capacity_conflicts.append(
                {
                    "date": day_str,
                    "concurrent_count": cnt,
                    "max_concurrent": cap_limit,
                    "severity": "CRITICAL" if cnt >= cap_limit + 2 else "WARN",
                    "items": active_list,
                }
            )

    milestone_collisions: list[dict[str, Any]] = []
    for day_str in sorted(daily_milestones):
        ms_list = daily_milestones[day_str]
        distinct_refs = {m["ref_code"] for m in ms_list}
        if len(distinct_refs) >= 2:
            milestone_collisions.append(
                {
                    "date": day_str,
                    "count": len(ms_list),
                    "milestones": ms_list,
                }
            )

    has_critical_cap = any(c["severity"] == "CRITICAL" for c in capacity_conflicts)
    if overdue_milestones or has_critical_cap:
        schedule_health = "CRITICAL"
    elif capacity_conflicts or milestone_collisions:
        schedule_health = "WARN"
    else:
        schedule_health = "HEALTHY"

    summary = {
        "total_items": len(items),
        "proposed_count": sum(1 for it in items if it["status"] == "PROPOSED"),
        "in_progress_count": sum(1 for it in items if it["status"] == "IN_PROGRESS"),
        "ready_count": sum(1 for it in items if it["status"] == "READY"),
        "closed_count": sum(1 for it in items if it["status"] == "CLOSED"),
        "total_milestones": total_milestones,
        "peak_daily_concurrency": peak_concurrency,
        "overloaded_days_count": len(capacity_conflicts),
        "milestone_collisions_count": len(milestone_collisions),
        "overdue_milestones_count": len(overdue_milestones),
        "schedule_health": schedule_health,
    }

    report: dict[str, Any] = {
        "schema": "muse_production_schedule_v33",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "studio_name": studio_name,
        "artifacts_root": str(root),
        "as_of": as_of_dt.isoformat(),
        "max_concurrent": cap_limit,
        "window_days": win_days,
        "summary": summary,
        "items": items,
        "capacity_conflicts": capacity_conflicts,
        "milestone_collisions": milestone_collisions,
        "overdue_milestones": overdue_milestones,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_fp = out / "PRODUCTION_SCHEDULE.html"
        md_fp = out / "PRODUCTION_SCHEDULE.md"
        json_fp = out / "production_schedule.json"
        csv_fp = out / "production_schedule.csv"
        sums_fp = out / "SHA256SUMS.txt"

        html_fp.write_text(_render_schedule_html(report), encoding="utf-8")
        md_lines = [
            f"# {studio_name} · 商单排期甘特看板与产能冲突报告",
            "",
            f"- **基准日期**：{report['as_of']} · **健康度**：`{schedule_health}`",
            f"- **项目/提案总数**：{summary['total_items']}（提案 {summary['proposed_count']} / 进行中 {summary['in_progress_count']} / 就绪 {summary['ready_count']} / 已结案 {summary['closed_count']}）",
            f"- **峰值并行 / 上限**：{peak_concurrency} / {cap_limit} · **过载天数**：{len(capacity_conflicts)} · **里程碑撞期**：{len(milestone_collisions)} · **逾期里程碑**：{len(overdue_milestones)}",
            "",
            "## 排期清单",
            "",
            "| 编号 | 客户 | 状态 | 起止周期 | 合同额 |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for it in items:
            val_txt = f"{it['currency']} {it['contract_value']:,.2f}" if it["contract_value"] > 0 else "—"
            md_lines.append(f"| `{it['item_id']}` | {it['client_name']} | `{it['status']}` | {it['start_date']} ~ {it['end_date']} | {val_txt} |")
        md_lines.append("")
        md_fp.write_text("\n".join(md_lines), encoding="utf-8")
        csv_fp.write_text(_render_schedule_csv(items), encoding="utf-8")

        report["output_dir"] = str(out)
        report["artifacts"] = {
            "html": html_fp.name,
            "markdown": md_fp.name,
            "json": json_fp.name,
            "csv": csv_fp.name,
            "sha256sums": sums_fp.name,
        }
        json_fp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        sums_lines = [
            f"{_sha256_file(fp)}  {fp.name}"
            for fp in (html_fp, md_fp, json_fp, csv_fp)
        ]
        sums_fp.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse schedule",
        description="Build offline multi-project Gantt production schedule and detect capacity conflicts.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--as-of", default=None, help="Reference date YYYY-MM-DD (default: today UTC)")
    parser.add_argument("--max-concurrent", type=int, default=2, help="Max concurrent active projects before overload")
    parser.add_argument("--window-days", type=int, default=45, help="Scheduling horizon days")
    parser.add_argument("--studio-name", default="Muse Creator Studio", help="Studio display name")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <artifacts_root>/studio_schedules)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = Path(args.artifacts_root).resolve()
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (root / "studio_schedules")
    res = build_production_schedule(
        root,
        as_of=args.as_of,
        max_concurrent=args.max_concurrent,
        window_days=args.window_days,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
