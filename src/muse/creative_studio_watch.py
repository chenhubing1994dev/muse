"""Studio Health Watchdog, Drift & SLA Alert Snapshot (`muse studio-watch`).

.. deprecated:: Phase 8
   Static standalone HTML watch snapshots are superseded for live operations by Muse's unified
   Soul Pulse, Legacy Replacement Radar, and Autonomous Serendipity Cruise (`muse soul-parliament cruise`
   & `ui-prototype/src/lib/SoulStudioHubView.svelte`). Preserved for backward artifact audit compatibility.

Aggregates live read-only telemetry across an artifacts workspace:
  - V23 Studio-wide Release Gate audit matrix (`audit_all_deliveries`)
  - V26 Multi-sponsor Revenue & Settlement reconciliation (`build_studio_revenue_ledger`)
  - V24/V23 Post-publish certificate drift verification (`verify_publish_receipts`)
  - V28 Studio cold backup freshness (`list_studio_backups`)

Persists rolling snapshot history (`studio_watch_history.json`) and diffs against the prior
snapshot to surface regressions, post-publish drift, settlement discrepancies, NO-GO backlogs,
and stale cold backups. Exports `STUDIO_WATCH_REPORT.html`, `STUDIO_WATCH_REPORT.md`,
`studio_watch_latest.json`, `studio_watch_history.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

DEPRECATED_LEGACY_WATCH_NOTICE = (
    "muse.creative_studio_watch standalone HTML monitor is deprecated since Phase 8; "
    "use SoulStudioHubView live Soul Pulse & `muse soul-parliament cruise`."
)

import argparse
import html
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_publish_receipt import verify_publish_receipts
from muse.creative_revenue_ledger import build_studio_revenue_ledger
from muse.creative_studio_audit_all import audit_all_deliveries
from muse.creative_studio_backup import list_studio_backups
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_VERDICT_RANK = {"NO-GO": 0, "HOLD": 1, "GO": 2}
_SKIP_RECEIPT_PARTS = {"studio_backups", "studio_watch", "verified_archive", "delivery_diff"}


def _safe_load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        record_suppressed_error("creative_studio_watch._safe_load_json", exc)
        return None


def _check_receipt_drift(root: Path) -> list[dict[str, Any]]:
    drifted: list[dict[str, Any]] = []
    seen_proj: set[Path] = set()
    for ledger in sorted(root.rglob("publish_receipts.json")):
        rel_parts = set(ledger.relative_to(root).parts)
        if rel_parts & _SKIP_RECEIPT_PARTS:
            continue
        if any(p.startswith("backup_restore") or p.startswith("backup_e2e") for p in rel_parts):
            continue
        proj = ledger.parent.parent if ledger.parent.name == "publish_receipts" else ledger.parent
        proj_res = proj.resolve()
        if proj_res in seen_proj or not (proj_res / "creative_pack.json").is_file():
            continue
        seen_proj.add(proj_res)
        try:
            ver = verify_publish_receipts(proj_res, ledger_path=ledger)
        except Exception as exc:
            record_suppressed_error("creative_studio_watch._check_receipt_drift", exc)
            continue
        if not ver.get("all_verified"):
            drifted.append(
                {
                    "project": proj_res.relative_to(root).as_posix() if proj_res != root else proj_res.name,
                    "receipt_count": int(ver.get("receipt_count") or 0),
                    "verified_count": int(ver.get("verified_count") or 0),
                    "mismatches_count": len(ver.get("mismatches") or []),
                    "uncertified_count": len(ver.get("uncertified_receipts") or []),
                }
            )
    return drifted


def _latest_backup_age_hours(root: Path, backups_info: dict[str, Any]) -> float | None:
    items = backups_info.get("backups") or []
    if not items:
        return None
    newest = items[0]
    bf = root / "studio_backups" / str(newest.get("backup_file") or "")
    if not bf.is_file():
        return None
    age_sec = max(0.0, time.time() - bf.stat().st_mtime)
    return round(age_sec / 3600.0, 2)


def _render_watch_html(snap: dict[str, Any]) -> str:
    st = snap["watch_status"]
    st_cls = "ok" if st == "HEALTHY" else ("warn" if st == "WARNING" else "err")
    s = snap["summary"]
    alerts = snap["alerts"]
    delta = snap["delta_vs_previous"]

    alert_rows = []
    for a in alerts:
        sev = a["severity"]
        cls = "err" if sev == "critical" else "warn"
        alert_rows.append(
            "<tr>"
            f"<td><span class='badge {cls}'>{html.escape(sev.upper())}</span></td>"
            f"<td><code>{html.escape(a['code'])}</code></td>"
            f"<td><b>{html.escape(a['title'])}</b><br><span class='meta'>{html.escape(a['detail'])}</span></td>"
            f"<td><code>{html.escape(a['recommended_cmd'])}</code></td>"
            "</tr>"
        )
    if not alert_rows:
        alert_rows.append("<tr><td colspan='4'>当前零告警：项目放行、商单结算、证书一致性与冷备状态全部健康。</td></tr>")

    reg_rows = []
    for r in delta.get("regressed_projects") or []:
        reg_rows.append(
            "<tr>"
            f"<td><code>{html.escape(r['project'])}</code></td>"
            f"<td>{html.escape(str(r['prev_verdict']))} ({r['prev_score']})</td>"
            f"<td>{html.escape(str(r['curr_verdict']))} ({r['curr_score']})</td>"
            f"<td><span class='badge err'>{r['score_delta']:+.1f}</span></td>"
            "</tr>"
        )
    if not reg_rows:
        reg_rows.append("<tr><td colspan='4'>相较上一份巡检快照无项目退化。</td></tr>")

    b_age = f"{s['latest_backup_age_hours']} h" if s["latest_backup_age_hours"] is not None else "无冷备"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse Studio 运营巡检与告警快照 — {html.escape(st)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1080px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:20px 24px; margin-bottom:18px; box-shadow:0 2px 8px rgba(15,23,42,.04); }}
  h1 {{ margin:0 0 8px; font-size:22px; }}
  h2 {{ margin:0 0 12px; font-size:16px; color:#0f172a; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  th {{ background:#f8fafc; color:#475569; font-weight:600; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .ok {{ background:#dcfce7; color:#166534; }}
  .warn {{ background:#fef3c7; color:#92400e; }}
  .err {{ background:#fee2e2; color:#991b1b; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>Muse Studio 运营巡检与告警快照 <span class="badge {st_cls}">{html.escape(st)}</span></h1>
    <div class="meta">巡检目录：{html.escape(snap['artifacts_root'])} · 时间 (UTC)：{html.escape(snap['checked_at'])} · 历史快照数：{snap['history_count']}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">告警统计 (严重 / 提醒)</div><div class="val">{s['critical_alerts']} / {s['warning_alerts']}</div></div>
      <div class="kpi"><div class="lbl">放行矩阵 (GO / HOLD / NO-GO)</div><div class="val">{s['go_count']} / {s['hold_count']} / {s['nogo_count']}</div></div>
      <div class="kpi"><div class="lbl">商单阻断 / 待举证</div><div class="val">{s['hold_discrepancy_count']} / {s['pending_proof_count']}</div></div>
      <div class="kpi"><div class="lbl">冷备新鲜度 ({s['backups_count']} 份)</div><div class="val">{html.escape(b_age)}</div></div>
    </div>
  </div>
  <div class="card">
    <h2>1. 活跃异常与行动告警</h2>
    <table>
      <thead><tr><th>级别</th><th>代码</th><th>告警详情</th><th>建议命令</th></tr></thead>
      <tbody>{"".join(alert_rows)}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>2. 较上一份快照退化监控</h2>
    <table>
      <thead><tr><th>项目</th><th>上次快照</th><th>本次快照</th><th>分差</th></tr></thead>
      <tbody>{"".join(reg_rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def run_studio_watch(
    artifacts_root: str | Path,
    *,
    output_dir: str | Path | None = None,
    max_backup_age_hours: float = 168.0,
    history_limit: int = 30,
) -> dict[str, Any]:
    """Run studio-wide health & drift watchdog, diff against prior snapshot, and persist reports."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    out_root = Path(output_dir).resolve() if output_dir is not None else (root / "studio_watch")
    out_root.mkdir(parents=True, exist_ok=True)

    readiness = audit_all_deliveries(
        root,
        glossary_path=root / "studio_memory" / "brand_glossary.json",
        output_dir=None,
    )
    revenue = build_studio_revenue_ledger(root, output_dir=None)
    backups = list_studio_backups(root)
    backup_age_h = _latest_backup_age_hours(root, backups)
    drifted_receipts = _check_receipt_drift(root)

    # Current project snapshot map for cross-run regression tracking
    curr_projects: dict[str, dict[str, Any]] = {}
    for p in readiness.get("projects") or []:
        key = str(p.get("rel_dir") or p.get("project_name") or "")
        if key:
            curr_projects[key] = {
                "verdict": str(p.get("verdict") or "NO-GO"),
                "score": round(float(p.get("readiness_score") or 0.0), 1),
            }

    # Load previous history if available
    hist_path = out_root / "studio_watch_history.json"
    raw_hist = _safe_load_json(hist_path)
    history: list[dict[str, Any]] = raw_hist if isinstance(raw_hist, list) else []
    prev_entry = history[-1] if history and isinstance(history[-1], dict) else None

    regressed: list[dict[str, Any]] = []
    improved: list[dict[str, Any]] = []
    avg_delta = 0.0
    if prev_entry:
        prev_projects = prev_entry.get("projects") if isinstance(prev_entry.get("projects"), dict) else {}
        avg_delta = round(float(readiness["avg_readiness_score"]) - float(prev_entry.get("avg_readiness_score") or 0.0), 1)
        for proj_key, curr in curr_projects.items():
            prev = prev_projects.get(proj_key)
            if not isinstance(prev, dict):
                continue
            pv = str(prev.get("verdict") or "NO-GO")
            cv = curr["verdict"]
            ps = float(prev.get("score") or 0.0)
            cs = curr["score"]
            diff_s = round(cs - ps, 1)
            if _VERDICT_RANK.get(cv, 0) < _VERDICT_RANK.get(pv, 0) or diff_s < 0:
                regressed.append(
                    {
                        "project": proj_key,
                        "prev_verdict": pv,
                        "curr_verdict": cv,
                        "prev_score": ps,
                        "curr_score": cs,
                        "score_delta": diff_s,
                    }
                )
            elif _VERDICT_RANK.get(cv, 0) > _VERDICT_RANK.get(pv, 0) or diff_s > 0:
                improved.append(
                    {
                        "project": proj_key,
                        "prev_verdict": pv,
                        "curr_verdict": cv,
                        "prev_score": ps,
                        "curr_score": cs,
                        "score_delta": diff_s,
                    }
                )

    alerts: list[dict[str, str]] = []
    for r in regressed:
        alerts.append(
            {
                "severity": "critical",
                "code": "PROJECT_REGRESSION",
                "title": f"项目就绪度退化：{r['project']}",
                "detail": f"从 {r['prev_verdict']} ({r['prev_score']}) 降至 {r['curr_verdict']} ({r['curr_score']})。",
                "recommended_cmd": f'python -m muse.main gate "{root / r["project"]}"',
            }
        )
    for d in drifted_receipts:
        alerts.append(
            {
                "severity": "critical",
                "code": "RECEIPT_CERT_DRIFT",
                "title": f"发布回执证书校验未通过：{d['project']}",
                "detail": f"通过 {d['verified_count']}/{d['receipt_count']}（漂移 {d['mismatches_count']}，未绑定证书 {d['uncertified_count']}）。",
                "recommended_cmd": f'python -m muse.main receipt verify "{root / d["project"]}"',
            }
        )
    rev_s = revenue["summary"]
    if int(rev_s.get("hold_discrepancy_count") or 0) > 0:
        alerts.append(
            {
                "severity": "critical",
                "code": "SETTLEMENT_DISCREPANCY",
                "title": f"存在 {rev_s['hold_discrepancy_count']} 份商单结算单处于 HOLD_DISCREPANCY",
                "detail": "交付证书指纹与发布回执或保底 KPI 存在差异，暂不可开票。",
                "recommended_cmd": f'python -m muse.main revenue "{root}"',
            }
        )
    if int(readiness.get("nogo_count") or 0) > 0:
        alerts.append(
            {
                "severity": "warning",
                "code": "NOGO_BACKLOG",
                "title": f"全库存在 {readiness['nogo_count']} 个 NO-GO 待整改项目",
                "detail": f"已审计 {readiness['projects_audited']} 个项目，均分 {readiness['avg_readiness_score']}/100。",
                "recommended_cmd": f'python -m muse.main audit-all "{root}"',
            }
        )
    if int(rev_s.get("pending_proof_count") or 0) > 0:
        alerts.append(
            {
                "severity": "warning",
                "code": "PENDING_PROOF_SETTLEMENTS",
                "title": f"有 {rev_s['pending_proof_count']} 份商单待补录发布回执举证",
                "detail": "补录线上发布链接与数据后即可自动流转为 READY_FOR_INVOICE。",
                "recommended_cmd": f'python -m muse.main revenue "{root}"',
            }
        )
    if int(backups.get("backups_count") or 0) == 0:
        alerts.append(
            {
                "severity": "warning",
                "code": "BACKUP_MISSING",
                "title": "尚未创建工作室记忆与商单台账冷备包",
                "detail": "建议立即执行冷备，保护人设词典、历史复盘与商单结算台账。",
                "recommended_cmd": f'python -m muse.main studio-backup export "{root}"',
            }
        )
    elif backup_age_h is not None and backup_age_h > float(max_backup_age_hours):
        alerts.append(
            {
                "severity": "warning",
                "code": "BACKUP_STALE",
                "title": f"最新冷备包已超期（{backup_age_h} h > {max_backup_age_hours} h）",
                "detail": "建议重新生成工作室冷备快照并做 SHA-256 验签。",
                "recommended_cmd": f'python -m muse.main studio-backup export "{root}"',
            }
        )

    crit_n = sum(1 for a in alerts if a["severity"] == "critical")
    warn_n = sum(1 for a in alerts if a["severity"] == "warning")
    watch_status = "CRITICAL" if crit_n > 0 else ("WARNING" if warn_n > 0 else "HEALTHY")

    checked_at = datetime.now(timezone.utc).isoformat()
    compact_entry = {
        "checked_at": checked_at,
        "watch_status": watch_status,
        "critical_alerts": crit_n,
        "warning_alerts": warn_n,
        "projects_audited": readiness["projects_audited"],
        "go_count": readiness["go_count"],
        "hold_count": readiness["hold_count"],
        "nogo_count": readiness["nogo_count"],
        "avg_readiness_score": readiness["avg_readiness_score"],
        "projects": curr_projects,
    }
    history.append(compact_entry)
    history = history[-max(1, int(history_limit)):]
    hist_path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    snapshot: dict[str, Any] = {
        "schema": "muse_studio_watch_v29",
        "checked_at": checked_at,
        "artifacts_root": str(root),
        "watch_status": watch_status,
        "history_count": len(history),
        "summary": {
            "critical_alerts": crit_n,
            "warning_alerts": warn_n,
            "projects_audited": readiness["projects_audited"],
            "go_count": readiness["go_count"],
            "hold_count": readiness["hold_count"],
            "nogo_count": readiness["nogo_count"],
            "avg_readiness_score": readiness["avg_readiness_score"],
            "drifted_receipt_projects": len(drifted_receipts),
            "hold_discrepancy_count": int(rev_s.get("hold_discrepancy_count") or 0),
            "pending_proof_count": int(rev_s.get("pending_proof_count") or 0),
            "ready_for_invoice_count": int(rev_s.get("ready_for_invoice_count") or 0),
            "backups_count": int(backups.get("backups_count") or 0),
            "latest_backup_age_hours": backup_age_h,
        },
        "delta_vs_previous": {
            "has_previous": prev_entry is not None,
            "previous_checked_at": prev_entry.get("checked_at") if prev_entry else None,
            "avg_readiness_delta": avg_delta,
            "regressed_projects": regressed,
            "improved_projects": improved,
        },
        "drifted_receipts": drifted_receipts,
        "alerts": alerts,
    }

    checksum_lines: list[str] = []
    html_path = out_root / "STUDIO_WATCH_REPORT.html"
    html_path.write_text(_render_watch_html(snapshot), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# Muse Studio 运营巡检与告警快照（{watch_status}）",
        "",
        f"- **巡检时间 (UTC)**：{checked_at}｜**告警**：严重 {crit_n} / 提醒 {warn_n}",
        f"- **放行矩阵**：GO {readiness['go_count']} / HOLD {readiness['hold_count']} / NO-GO {readiness['nogo_count']}（均分 {readiness['avg_readiness_score']}/100，环比 {avg_delta:+.1f}）",
        f"- **商单台账**：可开票 {rev_s.get('ready_for_invoice_count', 0)} / 待举证 {rev_s.get('pending_proof_count', 0)} / 差异挂起 {rev_s.get('hold_discrepancy_count', 0)}",
        f"- **冷备状态**：共 {backups.get('backups_count', 0)} 份（最新距今 {backup_age_h if backup_age_h is not None else 'N/A'} h）",
        "",
        "## 活跃告警",
        "",
    ]
    if alerts:
        for a in alerts:
            md_lines.append(f"- **[{a['severity'].upper()}] `{a['code']}`** {a['title']} — {a['detail']}")
    else:
        md_lines.append("- 无活跃告警，工作室运行健康。")
    md_path = out_root / "STUDIO_WATCH_REPORT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    snapshot["output_dir"] = str(out_root)
    snapshot["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "studio_watch_latest.json",
        "history": hist_path.name,
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "studio_watch_latest.json"
    json_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")
    checksum_lines.append(f"{_sha256_file(hist_path)}  {hist_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return snapshot


def load_latest_studio_watch(artifacts_root: str | Path) -> dict[str, Any]:
    root = Path(artifacts_root).resolve()
    latest_p = root / "studio_watch" / "studio_watch_latest.json"
    data = _safe_load_json(latest_p)
    if isinstance(data, dict):
        return data
    return {
        "schema": "muse_studio_watch_v29",
        "artifacts_root": str(root),
        "watch_status": "UNINITIALIZED",
        "history_count": 0,
        "alerts": [],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse studio-watch",
        description="Run read-only studio health watchdog, regression tracker & SLA alert snapshot.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_watch)")
    parser.add_argument("--max-backup-age-hours", type=float, default=168.0, help="Stale backup threshold in hours")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 on CRITICAL alerts")
    parser.add_argument("--fail-on-warning", action="store_true", help="Exit with code 2 on CRITICAL or WARNING alerts")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = run_studio_watch(
        args.artifacts_root,
        output_dir=args.output_dir,
        max_backup_age_hours=args.max_backup_age_hours,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.fail_on_warning and res["watch_status"] in {"CRITICAL", "WARNING"}:
        return 2
    if args.strict and res["watch_status"] == "CRITICAL":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
