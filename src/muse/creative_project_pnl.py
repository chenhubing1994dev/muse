"""Offline Multi-Currency Project Cost & Net Margin P&L Ledger (`muse pnl`).

Combines commercial revenue from V25 Sponsor Settlements (`sponsor_settlement.json`),
V32 Sponsor Proposals (`sponsor_proposal.json`), actual cash collections from V33
(`studio_memory/receivables_payments.jsonl`), and an append-only local direct cost ledger
(`studio_memory/project_costs.jsonl`) to calculate per-engagement and per-currency
gross profit, net margin, cash net position, and cost-category breakdowns:
  - Strictly multi-currency isolated (never adds CNY and USD together)
  - Never mutates signed delivery directories
  - Exports `PROJECT_PNL_REPORT.html`, `PROJECT_PNL_REPORT.md`, `project_pnl_report.json`,
    UTF-8-BOM `project_pnl_report.csv`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_receivables_ledger import list_payment_events
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_COSTS_REL = Path("studio_memory") / "project_costs.jsonl"
VALID_COST_CATEGORIES = {
    "talent",
    "music_license",
    "software_cloud",
    "equipment_power",
    "outsourcing",
    "ads_boost",
    "other",
}
_CATEGORY_LABELS = {
    "talent": "出镜/配音人力",
    "music_license": "音乐/素材版权",
    "software_cloud": "软件与云服务",
    "equipment_power": "设备折旧与电费",
    "outsourcing": "外包剪辑/设计",
    "ads_boost": "流量投放加热",
    "other": "其他杂项",
}
_SKIP_DIRS = {
    "studio_backups",
    "studio_schedules",
    "studio_receivables",
    "studio_pnl",
    "studio_tax_packs",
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
        record_suppressed_error("creative_project_pnl._safe_json", exc)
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


def list_project_costs(artifacts_root: str | Path) -> list[dict[str, Any]]:
    """Read all direct cost entries from `<artifacts_root>/studio_memory/project_costs.jsonl`."""
    fp = Path(artifacts_root).resolve() / DEFAULT_COSTS_REL
    if not fp.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in fp.read_text(encoding="utf-8-sig").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("ref_code"):
            rows.append(obj)
    return rows


def record_project_cost(
    artifacts_root: str | Path,
    *,
    ref_code: str,
    category: str,
    amount: float,
    currency: str = "CNY",
    incurred_on: str | None = None,
    note: str = "",
    cost_id: str | None = None,
) -> dict[str, Any]:
    """Append a direct project cost voucher entry to `<artifacts_root>/studio_memory/project_costs.jsonl`."""
    clean_ref = str(ref_code or "").strip()
    if not clean_ref:
        raise ValueError("ref_code_required")
    clean_cat = str(category or "").strip().lower()
    if clean_cat not in VALID_COST_CATEGORIES:
        raise ValueError(f"invalid_cost_category: {clean_cat}")
    amt = round(float(amount), 2)
    if amt <= 0.0:
        raise ValueError("amount_must_be_positive")
    clean_cur = str(currency or "CNY").strip().upper()
    dt = _parse_iso_date(incurred_on) or datetime.now(timezone.utc).date()
    now_iso = datetime.now(timezone.utc).isoformat()

    cid = str(cost_id or "").strip()
    if not cid:
        digest = hashlib.sha256(f"{clean_ref}|{clean_cat}|{amt:.2f}|{clean_cur}|{dt.isoformat()}|{now_iso}".encode("utf-8")).hexdigest()[:10].upper()
        cid = f"COST-{dt.strftime('%Y%m%d')}-{digest}"

    root = Path(artifacts_root).resolve()
    fp = root / DEFAULT_COSTS_REL
    fp.parent.mkdir(parents=True, exist_ok=True)

    entry: dict[str, Any] = {
        "schema": "muse_project_cost_v34",
        "cost_id": cid,
        "recorded_at": now_iso,
        "ref_code": clean_ref,
        "category": clean_cat,
        "amount": amt,
        "currency": clean_cur,
        "incurred_on": dt.isoformat(),
        "note": str(note or "").strip(),
    }
    with fp.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return {**entry, "ledger_path": str(fp)}


def _discover_revenue_engagements(root: Path) -> list[dict[str, Any]]:
    engagements: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    for fp in sorted(root.rglob("sponsor_settlement.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        ref = str(doc.get("statement_id") or "").strip()
        if not ref or ref.upper() in seen_refs:
            continue
        seen_refs.add(ref.upper())
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        rev_inc = round(float(fin.get("grand_total") or 0.0), 2)
        tax_amt = round(float(fin.get("tax_amount") or 0.0), 2)
        rev_ex = round(float(fin.get("subtotal")) if fin.get("subtotal") is not None else max(0.0, rev_inc - tax_amt), 2)
        engagements.append(
            {
                "ref_code": ref,
                "source_type": "settlement",
                "client_name": str(doc.get("sponsor_name") or "未命名客户"),
                "title": str(doc.get("project_name") or doc.get("campaign_code") or ref),
                "currency": str(fin.get("currency") or "CNY").upper(),
                "revenue_ex_tax": rev_ex,
                "tax_amount": tax_amt,
                "revenue_inc_tax": rev_inc,
                "date": (_parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)).isoformat(),
                "rel_dir": fp.parent.relative_to(root).as_posix(),
            }
        )

    for fp in sorted(root.rglob("sponsor_proposal.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        ref = str(doc.get("proposal_code") or "").strip()
        if not ref or ref.upper() in seen_refs:
            continue
        seen_refs.add(ref.upper())
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        rev_inc = round(float(fin.get("grand_total") or 0.0), 2)
        tax_amt = round(float(fin.get("tax_amount") or 0.0), 2)
        rev_ex = round(float(fin.get("net_subtotal")) if fin.get("net_subtotal") is not None else max(0.0, rev_inc - tax_amt), 2)
        engagements.append(
            {
                "ref_code": ref,
                "source_type": "proposal",
                "client_name": str(doc.get("client_name") or "未命名客户"),
                "title": str(doc.get("campaign_title") or ref),
                "currency": str(doc.get("currency") or "CNY").upper(),
                "revenue_ex_tax": rev_ex,
                "tax_amount": tax_amt,
                "revenue_inc_tax": rev_inc,
                "date": (_parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)).isoformat(),
                "rel_dir": fp.parent.relative_to(root).as_posix(),
            }
        )

    return engagements


def _margin_health(margin_pct: float, gross_profit: float) -> str:
    if gross_profit < 0.0 or margin_pct < 20.0:
        return "LOSS_OR_LOW"
    if margin_pct < 50.0:
        return "THIN"
    return "HEALTHY"


def _render_pnl_html(report: dict[str, Any]) -> str:
    totals = report["totals_by_currency"]
    items = report["items"]
    costs = report["cost_entries"]

    kpi_cards = []
    for cur, t in sorted(totals.items()):
        kpi_cards.append(
            "<div class='kpi'>"
            f"<span>{html.escape(cur)} · 净利润 / 毛利率（{t['engagements_count']} 个项目）</span>"
            f"<b>{html.escape(cur)} {t['gross_profit_total']:,.2f}（{t['avg_margin_pct']}%）</b>"
            f"<div class='meta' style='margin-top:6px;'>不含税收入 {t['revenue_ex_tax_total']:,.2f} · 总成本 {t['total_cost_total']:,.2f} · 实收现金净头寸 {t['cash_net_position_total']:,.2f}</div>"
            "</div>"
        )
    if not kpi_cards:
        kpi_cards.append("<div class='kpi'><span>单项目净利润总览</span><b>暂无商单或提案记录</b></div>")

    item_rows = []
    for it in items:
        hlth = it["margin_health"]
        cls = "ok" if hlth == "HEALTHY" else ("bad" if hlth == "LOSS_OR_LOW" else "warn")
        item_rows.append(
            "<tr>"
            f"<td><code>{html.escape(it['ref_code'])}</code><br><span class='meta'>{html.escape(it['source_type'])} · {html.escape(it['title'])}</span></td>"
            f"<td>{html.escape(it['client_name'])}</td>"
            f"<td>{html.escape(it['currency'])} {it['revenue_ex_tax']:,.2f}</td>"
            f"<td>{html.escape(it['currency'])} {it['total_cost']:,.2f}</td>"
            f"<td><b>{html.escape(it['currency'])} {it['gross_profit']:,.2f}</b></td>"
            f"<td><span class='pill {cls}'>{it['gross_margin_pct']}% · {html.escape(hlth)}</span></td>"
            f"<td>{html.escape(it['currency'])} {it['cash_net_position']:,.2f}</td>"
            "</tr>"
        )

    cost_rows = "".join(
        f"<tr><td><code>{html.escape(str(c.get('cost_id') or ''))}</code></td>"
        f"<td><code>{html.escape(str(c.get('ref_code') or ''))}</code></td>"
        f"<td>{html.escape(_CATEGORY_LABELS.get(str(c.get('category') or ''), str(c.get('category') or '')))}</td>"
        f"<td><b>{html.escape(str(c.get('currency') or 'CNY'))} {float(c.get('amount') or 0.0):,.2f}</b></td>"
        f"<td><code>{html.escape(str(c.get('incurred_on') or ''))}</code></td>"
        f"<td>{html.escape(str(c.get('note') or '—'))}</td></tr>"
        for c in costs
    ) or "<tr><td colspan='6' class='meta'>尚未录入直接成本凭证，可使用 `muse pnl cost` 登记。</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse 单项目成本与净利润核算台账</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#0d111a; color:#eef2f7; margin:0; padding:26px; }}
  .wrap {{ max-width:1180px; margin:0 auto; }}
  .card {{ background:#141b29; border:1px solid #253047; border-radius:12px; padding:18px 22px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:22px; color:#d4a359; }}
  h2 {{ margin:0 0 12px; font-size:15.5px; color:#d4a359; }}
  .meta {{ color:#94a3b8; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; margin-top:14px; }}
  .kpi {{ background:#0e1420; border:1px solid #253047; border-radius:10px; padding:14px; }}
  .kpi span {{ display:block; font-size:12px; color:#94a3b8; margin-bottom:5px; }}
  .kpi b {{ font-size:20px; color:#f8fafc; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid #253047; vertical-align:top; }}
  th {{ color:#94a3b8; background:#0f1623; }}
  .pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
  .pill.ok {{ background:rgba(52,211,153,.15); color:#34d399; }}
  .pill.warn {{ background:rgba(245,158,11,.15); color:#f59e0b; }}
  .pill.bad {{ background:rgba(248,113,113,.15); color:#f87171; }}
  @media print {{ body {{ background:#fff; color:#111; padding:0; }} .card, .kpi {{ background:#fff; color:#111; border-color:#cbd5e1; }} h1, h2, .kpi b {{ color:#111; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>{html.escape(report['studio_name'])} · 单项目成本与净利润核算台账（P&amp;L）</h1>
    <div class="meta">核算项目：{report['summary']['total_engagements']} 笔 · 成本凭证：{report['summary']['recorded_costs']} 笔 · 健康利润率项目：{report['summary']['healthy_count']} / 低毛利预警：{report['summary']['low_margin_count']}</div>
    <div class="kpis">{"".join(kpi_cards)}</div>
  </div>
  <div class="card">
    <h2>1. 单项目利润与现金流净头寸明细（严格分币种）</h2>
    <table>
      <thead><tr><th>单据编号与项目</th><th>客户</th><th>不含税收入</th><th>总成本</th><th>毛利润</th><th>毛利率与健康度</th><th>实收现金净头寸</th></tr></thead>
      <tbody>{"".join(item_rows) if item_rows else "<tr><td colspan='7' class='meta'>暂无商单或提案记录。</td></tr>"}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>2. 项目直接成本凭证流水（只追加 JSONL）</h2>
    <table>
      <thead><tr><th>成本单号</th><th>关联项目</th><th>科目分类</th><th>金额</th><th>发生日期</th><th>备注</th></tr></thead>
      <tbody>{cost_rows}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def _render_pnl_csv(items: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ref_code", "source_type", "client_name", "title", "currency", "revenue_ex_tax", "tax_amount", "revenue_inc_tax", "cash_received", "direct_costs", "compute_overhead", "total_cost", "gross_profit", "gross_margin_pct", "cash_net_position", "margin_health"])
    for it in items:
        writer.writerow([
            it["ref_code"],
            it["source_type"],
            it["client_name"],
            it["title"],
            it["currency"],
            f"{it['revenue_ex_tax']:.2f}",
            f"{it['tax_amount']:.2f}",
            f"{it['revenue_inc_tax']:.2f}",
            f"{it['cash_received']:.2f}",
            f"{it['direct_costs']:.2f}",
            f"{it['compute_overhead']:.2f}",
            f"{it['total_cost']:.2f}",
            f"{it['gross_profit']:.2f}",
            f"{it['gross_margin_pct']:.1f}",
            f"{it['cash_net_position']:.2f}",
            it["margin_health"],
        ])
    return "\ufeff" + buf.getvalue()


def build_project_pnl(
    artifacts_root: str | Path,
    *,
    client_filter: str | None = None,
    compute_overhead_per_project: float = 0.0,
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a multi-currency per-project Cost, Gross Margin, and Cash Net Position P&L report."""
    root = Path(artifacts_root).resolve()
    cfilter = str(client_filter or "").strip().lower()
    overhead_val = max(0.0, round(float(compute_overhead_per_project or 0.0), 2))

    engagements = _discover_revenue_engagements(root) if root.is_dir() else []
    costs = list_project_costs(root) if root.is_dir() else []
    payments = list_payment_events(root) if root.is_dir() else []

    if cfilter:
        engagements = [e for e in engagements if cfilter in e["client_name"].lower()]

    cost_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for c in costs:
        key = (str(c.get("ref_code") or "").strip().upper(), str(c.get("currency") or "CNY").strip().upper())
        cost_by_key[key].append(c)

    pay_by_key: dict[tuple[str, str], float] = defaultdict(float)
    for p in payments:
        key = (str(p.get("ref_code") or "").strip().upper(), str(p.get("currency") or "CNY").strip().upper())
        pay_by_key[key] = round(pay_by_key[key] + float(p.get("amount") or 0.0), 2)

    matched_cost_keys: set[tuple[str, str]] = set()
    rows: list[dict[str, Any]] = []
    totals_by_currency: dict[str, dict[str, Any]] = {}

    for eng in engagements:
        key = (eng["ref_code"].upper(), eng["currency"])
        matched_costs = cost_by_key.get(key, [])
        if matched_costs:
            matched_cost_keys.add(key)

        cat_breakdown: dict[str, float] = defaultdict(float)
        for mc in matched_costs:
            cat = str(mc.get("category") or "other")
            cat_breakdown[cat] = round(cat_breakdown[cat] + float(mc.get("amount") or 0.0), 2)

        direct_costs = round(sum(cat_breakdown.values()), 2)
        comp_oh = overhead_val if eng["currency"] == "CNY" else 0.0
        total_cost = round(direct_costs + comp_oh, 2)
        rev_ex = round(float(eng["revenue_ex_tax"]), 2)
        gross_profit = round(rev_ex - total_cost, 2)
        margin_pct = round((gross_profit / rev_ex) * 100.0, 1) if rev_ex > 0.0 else 0.0
        cash_rcvd = round(float(pay_by_key.get(key, 0.0)), 2)
        cash_net = round(cash_rcvd - total_cost, 2)
        hlth = _margin_health(margin_pct, gross_profit)

        row = {
            **eng,
            "cash_received": cash_rcvd,
            "direct_costs": direct_costs,
            "compute_overhead": comp_oh,
            "total_cost": total_cost,
            "gross_profit": gross_profit,
            "gross_margin_pct": margin_pct,
            "cash_net_position": cash_net,
            "margin_health": hlth,
            "cost_breakdown": dict(sorted(cat_breakdown.items())),
        }
        rows.append(row)

        cur = eng["currency"]
        if cur not in totals_by_currency:
            totals_by_currency[cur] = {
                "engagements_count": 0,
                "revenue_ex_tax_total": 0.0,
                "tax_amount_total": 0.0,
                "revenue_inc_tax_total": 0.0,
                "cash_received_total": 0.0,
                "direct_costs_total": 0.0,
                "compute_overhead_total": 0.0,
                "total_cost_total": 0.0,
                "gross_profit_total": 0.0,
                "cash_net_position_total": 0.0,
                "avg_margin_pct": 0.0,
                "cost_by_category": defaultdict(float),
            }
        agg = totals_by_currency[cur]
        agg["engagements_count"] += 1
        agg["revenue_ex_tax_total"] = round(agg["revenue_ex_tax_total"] + rev_ex, 2)
        agg["tax_amount_total"] = round(agg["tax_amount_total"] + float(eng["tax_amount"]), 2)
        agg["revenue_inc_tax_total"] = round(agg["revenue_inc_tax_total"] + float(eng["revenue_inc_tax"]), 2)
        agg["cash_received_total"] = round(agg["cash_received_total"] + cash_rcvd, 2)
        agg["direct_costs_total"] = round(agg["direct_costs_total"] + direct_costs, 2)
        agg["compute_overhead_total"] = round(agg["compute_overhead_total"] + comp_oh, 2)
        agg["total_cost_total"] = round(agg["total_cost_total"] + total_cost, 2)
        agg["gross_profit_total"] = round(agg["gross_profit_total"] + gross_profit, 2)
        agg["cash_net_position_total"] = round(agg["cash_net_position_total"] + cash_net, 2)
        for cat, val in cat_breakdown.items():
            agg["cost_by_category"][cat] = round(agg["cost_by_category"][cat] + val, 2)

    for agg in totals_by_currency.values():
        agg["avg_margin_pct"] = (
            round((agg["gross_profit_total"] / agg["revenue_ex_tax_total"]) * 100.0, 1)
            if agg["revenue_ex_tax_total"] > 0.0
            else 0.0
        )
        agg["cost_by_category"] = dict(sorted(agg["cost_by_category"].items()))

    unmatched_costs = [
        c
        for c in costs
        if (str(c.get("ref_code") or "").strip().upper(), str(c.get("currency") or "CNY").strip().upper()) not in matched_cost_keys
    ]

    rows.sort(key=lambda r: (r["gross_margin_pct"], r["ref_code"]))

    summary = {
        "total_engagements": len(rows),
        "healthy_count": sum(1 for r in rows if r["margin_health"] == "HEALTHY"),
        "thin_count": sum(1 for r in rows if r["margin_health"] == "THIN"),
        "low_margin_count": sum(1 for r in rows if r["margin_health"] == "LOSS_OR_LOW"),
        "recorded_costs": len(costs),
        "unmatched_costs_count": len(unmatched_costs),
        "currencies": sorted(totals_by_currency.keys()),
    }

    report: dict[str, Any] = {
        "schema": "muse_project_pnl_v34",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "studio_name": studio_name,
        "artifacts_root": str(root),
        "client_filter": client_filter or None,
        "summary": summary,
        "totals_by_currency": totals_by_currency,
        "items": rows,
        "cost_entries": costs,
        "unmatched_costs": unmatched_costs,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_fp = out / "PROJECT_PNL_REPORT.html"
        md_fp = out / "PROJECT_PNL_REPORT.md"
        json_fp = out / "project_pnl_report.json"
        csv_fp = out / "project_pnl_report.csv"
        sums_fp = out / "SHA256SUMS.txt"

        html_fp.write_text(_render_pnl_html(report), encoding="utf-8")
        md_lines = [
            f"# {studio_name} · 单项目成本与净利润核算台账（P&L）",
            "",
            f"- **核算项目**：{summary['total_engagements']} 笔 · **成本凭证**：{summary['recorded_costs']} 笔 · **健康/偏薄/预警**：{summary['healthy_count']} / {summary['thin_count']} / {summary['low_margin_count']}",
            "",
            "## 分币种汇总",
            "",
        ]
        for cur, t in sorted(totals_by_currency.items()):
            md_lines.append(
                f"- **{cur}**：不含税收入 {t['revenue_ex_tax_total']:,.2f} · 总成本 {t['total_cost_total']:,.2f} · 毛利润 **{t['gross_profit_total']:,.2f}**（毛利率 {t['avg_margin_pct']}%）· 实收现金净头寸 {t['cash_net_position_total']:,.2f}"
            )
        md_lines.extend(["", "## 项目明细", "", "| 单据编号 | 客户 | 币种 | 不含税收入 | 总成本 | 毛利润 | 毛利率 |", "| :--- | :--- | :--- | ---: | ---: | ---: | ---: |"])
        for it in rows:
            md_lines.append(
                f"| `{it['ref_code']}` | {it['client_name']} | {it['currency']} | {it['revenue_ex_tax']:,.2f} | {it['total_cost']:,.2f} | {it['gross_profit']:,.2f} | {it['gross_margin_pct']}% |"
            )
        md_lines.append("")
        md_fp.write_text("\n".join(md_lines), encoding="utf-8")
        csv_fp.write_text(_render_pnl_csv(rows), encoding="utf-8")

        report["output_dir"] = str(out)
        report["artifacts"] = {
            "html": html_fp.name,
            "markdown": md_fp.name,
            "json": json_fp.name,
            "csv": csv_fp.name,
            "sha256sums": sums_fp.name,
        }
        json_fp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sums_fp.write_text(
            "\n".join(f"{_sha256_file(fp)}  {fp.name}" for fp in (html_fp, md_fp, json_fp, csv_fp)) + "\n",
            encoding="utf-8",
        )

    return report


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else []
    if raw and raw[0] == "cost":
        cp = argparse.ArgumentParser(prog="muse pnl cost", description="Record a direct project cost voucher.")
        cp.add_argument("artifacts_root", nargs="?", default="artifacts")
        cp.add_argument("--ref", required=True, help="Proposal code or settlement statement ID")
        cp.add_argument("--category", required=True, choices=sorted(VALID_COST_CATEGORIES))
        cp.add_argument("--amount", type=float, required=True, help="Cost amount (> 0)")
        cp.add_argument("--currency", default="CNY", help="Currency code (default: CNY)")
        cp.add_argument("--date", dest="incurred_on", default=None, help="Incurred date YYYY-MM-DD")
        cp.add_argument("--note", default="", help="Optional voucher/vendor note")
        args = cp.parse_args(raw[1:])
        res = record_project_cost(
            args.artifacts_root,
            ref_code=args.ref,
            category=args.category,
            amount=args.amount,
            currency=args.currency,
            incurred_on=args.incurred_on,
            note=args.note,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if raw and raw[0] == "report":
        raw = raw[1:]

    parser = argparse.ArgumentParser(
        prog="muse pnl",
        description="Build offline multi-currency project cost & net margin P&L ledger.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts")
    parser.add_argument("--client", default=None, help="Optional client name filter")
    parser.add_argument("--overhead", type=float, default=0.0, help="Optional fixed compute overhead per CNY project")
    parser.add_argument("--studio-name", default="Muse Creator Studio")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <artifacts_root>/studio_pnl)")
    args = parser.parse_args(raw)

    root = Path(args.artifacts_root).resolve()
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (root / "studio_pnl")
    res = build_project_pnl(
        root,
        client_filter=args.client,
        compute_overhead_per_project=args.overhead,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
