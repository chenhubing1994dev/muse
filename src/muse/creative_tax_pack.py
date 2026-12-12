"""Offline Quarterly Tax, VAT & Invoice Readiness Handoff Pack (`muse tax-pack`).

Aggregates period-filtered commercial invoices/settlements (V25), proposals (V32),
cash collections (V33), and direct deductible cost vouchers (V34) into an offline
accountant-ready quarterly bookkeeping package:
  - Fiscal quarter filtering (`YYYY-Q1`..`YYYY-Q4` or `all`)
  - Strictly multi-currency isolated invoicable subtotal, output VAT/tax, cash collected,
    deductible expense vouchers, and estimated net taxable surplus
  - Pre-invoicing compliance readiness audit (separating `READY_FOR_INVOICE` settlements
    from blocked/pending-proof settlements missing V23 certificates or V24 receipts)
  - Exports `QUARTERLY_TAX_PACK.html`, `QUARTERLY_TAX_PACK.md`, `quarterly_tax_pack.json`,
    UTF-8-BOM `quarterly_tax_pack.csv`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_project_pnl import list_project_costs
from muse.creative_receivables_ledger import list_payment_events
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$", re.IGNORECASE)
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
        record_suppressed_error("creative_tax_pack._safe_json", exc)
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


def _date_to_quarter(dt: date) -> str:
    q = ((dt.month - 1) // 3) + 1
    return f"{dt.year}-Q{q}"


def _parse_quarter_bounds(quarter: str | None) -> tuple[str, date | None, date | None]:
    raw = str(quarter or "all").strip().upper()
    if not raw or raw == "ALL":
        return ("ALL", None, None)
    m = _QUARTER_RE.match(raw)
    if not m:
        raise ValueError(f"invalid_quarter_format: {quarter} (expected YYYY-Q1..YYYY-Q4 or all)")
    yr = int(m.group(1))
    qn = int(m.group(2))
    start_month = (qn - 1) * 3 + 1
    end_month = start_month + 2
    start_dt = date(yr, start_month, 1)
    if end_month == 12:
        end_dt = date(yr, 12, 31)
    else:
        end_dt = date(yr, end_month + 1, 1).fromordinal(date(yr, end_month + 1, 1).toordinal() - 1)
    return (f"{yr}-Q{qn}", start_dt, end_dt)


def _in_bounds(dt: date | None, start_dt: date | None, end_dt: date | None) -> bool:
    if start_dt is None or end_dt is None:
        return True
    if dt is None:
        return False
    return start_dt <= dt <= end_dt


def _is_skipped(root: Path, path: Path) -> bool:
    rel_parts = set(path.relative_to(root).parts[:-1])
    if rel_parts & _SKIP_DIRS:
        return True
    return any(p.startswith(("backup_restore", "backup_e2e", "channel_production_")) for p in rel_parts)


def _discover_settlements(root: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for fp in sorted(root.rglob("sponsor_settlement.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        sid = str(doc.get("statement_id") or "").strip()
        if not sid or sid.upper() in seen:
            continue
        seen.add(sid.upper())
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        proof = doc.get("proof_of_delivery") if isinstance(doc.get("proof_of_delivery"), dict) else {}
        issued = _parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)
        grand = round(float(fin.get("grand_total") or 0.0), 2)
        tax = round(float(fin.get("tax_amount") or 0.0), 2)
        sub = round(float(fin.get("subtotal")) if fin.get("subtotal") is not None else max(0.0, grand - tax), 2)
        status = str(doc.get("settlement_status") or "PENDING_PROOF")
        items.append(
            {
                "statement_id": sid,
                "client_name": str(doc.get("sponsor_name") or "未命名客户"),
                "project_name": str(doc.get("project_name") or sid),
                "issued_date": issued.isoformat(),
                "quarter": _date_to_quarter(issued),
                "currency": str(fin.get("currency") or "CNY").upper(),
                "subtotal_ex_tax": sub,
                "tax_rate_pct": float(fin.get("tax_rate_pct") or 0.0),
                "tax_amount": tax,
                "grand_total": grand,
                "settlement_status": status,
                "invoice_ready": status == "READY_FOR_INVOICE",
                "certificate_valid": bool(proof.get("certificate_valid", False)),
                "receipts_verified": bool(proof.get("receipts_verified", False)),
                "rel_dir": fp.parent.relative_to(root).as_posix(),
            }
        )
    return items


def _render_tax_pack_html(pack: dict[str, Any]) -> str:
    cur_cards = []
    for cur, t in sorted(pack["summary_by_currency"].items()):
        cur_cards.append(
            "<div class='kpi'>"
            f"<span>{html.escape(cur)} · 可开票含税额 / 销项税额</span>"
            f"<b>{html.escape(cur)} {t['invoicable_gross_total']:,.2f}（税 {t['output_tax_total']:,.2f}）</b>"
            f"<div class='meta' style='margin-top:6px;'>本期实收现金 {t['cash_collected_total']:,.2f} · 可抵扣成本凭证 {t['deductible_costs_total']:,.2f} · 估算应税结余 {t['estimated_net_surplus']:,.2f}</div>"
            "</div>"
        )
    if not cur_cards:
        cur_cards.append("<div class='kpi'><span>财税归集总览</span><b>本周期暂无结算单、收款或成本记录</b></div>")

    stmt_rows = []
    for s in pack["settlements"]:
        cls = "ok" if s["invoice_ready"] else "warn"
        proof_txt = f"V23:{'OK' if s['certificate_valid'] else 'NO'} / V24:{'OK' if s['receipts_verified'] else 'NO'}"
        stmt_rows.append(
            "<tr>"
            f"<td><code>{html.escape(s['statement_id'])}</code><br><span class='meta'>{html.escape(s['project_name'])}</span></td>"
            f"<td>{html.escape(s['client_name'])}</td>"
            f"<td><code>{html.escape(s['issued_date'])}</code></td>"
            f"<td>{html.escape(s['currency'])} {s['subtotal_ex_tax']:,.2f}</td>"
            f"<td>{html.escape(s['currency'])} {s['tax_amount']:,.2f} ({s['tax_rate_pct']}%)</td>"
            f"<td><b>{html.escape(s['currency'])} {s['grand_total']:,.2f}</b></td>"
            f"<td><span class='pill {cls}'>{html.escape(s['settlement_status'])}</span><br><span class='meta'>{proof_txt}</span></td>"
            "</tr>"
        )

    chk_rows = "".join(
        f"<tr><td><b>{html.escape(c['item'])}</b></td><td><span class='pill {'ok' if c['ok'] else 'warn'}'>{'PASS' if c['ok'] else 'CHECK'}</span></td><td>{html.escape(c['detail'])}</td></tr>"
        for c in pack["compliance_checklist"]
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse 季度财税汇算与发票备查包 — {html.escape(pack['quarter'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f8fafc; color:#0f172a; margin:0; padding:26px; }}
  .wrap {{ max-width:1120px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #cbd5e1; border-radius:12px; padding:18px 22px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:22px; }}
  h2 {{ margin:0 0 10px; font-size:15.5px; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #cbd5e1; border-radius:10px; padding:14px; }}
  .kpi span {{ display:block; font-size:12px; color:#475569; margin-bottom:4px; }}
  .kpi b {{ font-size:19px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  th {{ background:#f1f5f9; color:#475569; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .pill.ok {{ background:#dcfce7; color:#166534; }}
  .pill.warn {{ background:#fef3c7; color:#92400e; }}
  .note {{ font-size:12px; color:#475569; background:#f1f5f9; padding:10px 14px; border-radius:8px; }}
  @media print {{ body {{ background:#fff; padding:0; }} .card {{ break-inside:avoid; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>{html.escape(pack['studio_name'])} · 季度财税汇算与发票备查包（{html.escape(pack['quarter'])}）</h1>
    <div class="meta">归集周期：{html.escape(pack['period_label'])} · 结算单：{pack['counts']['settlements']} 份（可开票 {pack['counts']['invoice_ready']} / 待补证 {pack['counts']['invoice_blocked']}）· 收款凭证：{pack['counts']['payments']} 笔 · 成本凭证：{pack['counts']['costs']} 笔</div>
    <div class="kpis">{"".join(cur_cards)}</div>
  </div>
  <div class="card">
    <h2>1. 可开票与待补证商单结算明细</h2>
    <table>
      <thead><tr><th>结算单号与项目</th><th>客户</th><th>出具日期</th><th>不含税金额</th><th>税额与税率</th><th>含税总额</th><th>开票就绪与佐证</th></tr></thead>
      <tbody>{"".join(stmt_rows) if stmt_rows else "<tr><td colspan='7' class='meta'>本周期暂无商单结算单。</td></tr>"}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>2. 财务归档与开票合规核查清单</h2>
    <table>
      <thead><tr><th>核查项</th><th>状态</th><th>核查说明</th></tr></thead>
      <tbody>{chk_rows}</tbody>
    </table>
    <div class="note" style="margin-top:12px;">{html.escape(pack['disclaimer'])}</div>
  </div>
</div>
</body>
</html>
"""


def _render_tax_csv(settlements: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["statement_id", "client_name", "project_name", "issued_date", "quarter", "currency", "subtotal_ex_tax", "tax_rate_pct", "tax_amount", "grand_total", "settlement_status", "invoice_ready", "certificate_valid", "receipts_verified"])
    for s in settlements:
        writer.writerow([
            s["statement_id"],
            s["client_name"],
            s["project_name"],
            s["issued_date"],
            s["quarter"],
            s["currency"],
            f"{s['subtotal_ex_tax']:.2f}",
            f"{s['tax_rate_pct']:.2f}",
            f"{s['tax_amount']:.2f}",
            f"{s['grand_total']:.2f}",
            s["settlement_status"],
            "YES" if s["invoice_ready"] else "NO",
            "YES" if s["certificate_valid"] else "NO",
            "YES" if s["receipts_verified"] else "NO",
        ])
    return "\ufeff" + buf.getvalue()


def build_quarterly_tax_pack(
    artifacts_root: str | Path,
    *,
    quarter: str = "all",
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Compile a multi-currency offline quarterly tax, VAT, and invoice readiness handoff packet."""
    root = Path(artifacts_root).resolve()
    q_label, start_dt, end_dt = _parse_quarter_bounds(quarter)

    all_stmts = _discover_settlements(root) if root.is_dir() else []
    all_pays = list_payment_events(root) if root.is_dir() else []
    all_costs = list_project_costs(root) if root.is_dir() else []

    stmts = [s for s in all_stmts if _in_bounds(_parse_iso_date(s["issued_date"]), start_dt, end_dt)]
    pays = [p for p in all_pays if _in_bounds(_parse_iso_date(p.get("paid_on")), start_dt, end_dt)]
    costs = [c for c in all_costs if _in_bounds(_parse_iso_date(c.get("incurred_on")), start_dt, end_dt)]

    summary_by_currency: dict[str, dict[str, Any]] = {}

    def _ensure(cur: str) -> dict[str, Any]:
        if cur not in summary_by_currency:
            summary_by_currency[cur] = {
                "settlements_count": 0,
                "invoice_ready_count": 0,
                "invoice_blocked_count": 0,
                "invoicable_ex_tax_total": 0.0,
                "output_tax_total": 0.0,
                "invoicable_gross_total": 0.0,
                "blocked_gross_total": 0.0,
                "cash_collected_total": 0.0,
                "deductible_costs_total": 0.0,
                "estimated_net_surplus": 0.0,
            }
        return summary_by_currency[cur]

    for s in stmts:
        agg = _ensure(s["currency"])
        agg["settlements_count"] += 1
        if s["invoice_ready"]:
            agg["invoice_ready_count"] += 1
            agg["invoicable_ex_tax_total"] = round(agg["invoicable_ex_tax_total"] + s["subtotal_ex_tax"], 2)
            agg["output_tax_total"] = round(agg["output_tax_total"] + s["tax_amount"], 2)
            agg["invoicable_gross_total"] = round(agg["invoicable_gross_total"] + s["grand_total"], 2)
        else:
            agg["invoice_blocked_count"] += 1
            agg["blocked_gross_total"] = round(agg["blocked_gross_total"] + s["grand_total"], 2)

    for p in pays:
        cur = str(p.get("currency") or "CNY").upper()
        agg = _ensure(cur)
        agg["cash_collected_total"] = round(agg["cash_collected_total"] + float(p.get("amount") or 0.0), 2)

    for c in costs:
        cur = str(c.get("currency") or "CNY").upper()
        agg = _ensure(cur)
        agg["deductible_costs_total"] = round(agg["deductible_costs_total"] + float(c.get("amount") or 0.0), 2)

    for agg in summary_by_currency.values():
        base_rev = max(agg["invoicable_ex_tax_total"], agg["cash_collected_total"])
        agg["estimated_net_surplus"] = round(max(0.0, base_rev - agg["deductible_costs_total"]), 2)

    ready_cnt = sum(1 for s in stmts if s["invoice_ready"])
    blocked_cnt = len(stmts) - ready_cnt
    checklist = [
        {
            "item": "可开票结算单佐证闭环（V23 交付证书 + V24 发布回执）",
            "ok": blocked_cnt == 0,
            "detail": f"共 {len(stmts)} 份结算单，{ready_cnt} 份满足开票放行条件，{blocked_cnt} 份需先补齐防篡改证书或发布回执。",
        },
        {
            "item": "价税分离与分币种隔离核算",
            "ok": True,
            "detail": f"涉及 {len(summary_by_currency)} 个币种（{', '.join(sorted(summary_by_currency)) or '无'}），已严格按币种拆分不含税额与销项税额。",
        },
        {
            "item": "收款流水与成本抵扣凭证归集",
            "ok": len(pays) > 0 or len(costs) > 0 or len(stmts) == 0,
            "detail": f"本周期归集实收流水 {len(pays)} 笔、直接成本凭证 {len(costs)} 笔（来源 studio_memory 只追加台账）。",
        },
    ]

    period_label = f"{start_dt.isoformat()} ~ {end_dt.isoformat()}" if (start_dt and end_dt) else "全历史周期（ALL）"
    pack: dict[str, Any] = {
        "schema": "muse_quarterly_tax_pack_v34",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "studio_name": studio_name,
        "artifacts_root": str(root),
        "quarter": q_label,
        "period_label": period_label,
        "counts": {
            "settlements": len(stmts),
            "invoice_ready": ready_cnt,
            "invoice_blocked": blocked_cnt,
            "payments": len(pays),
            "costs": len(costs),
        },
        "summary_by_currency": summary_by_currency,
        "settlements": stmts,
        "payments": pays,
        "costs": costs,
        "compliance_checklist": checklist,
        "disclaimer": "说明：本备查包为本地离线财务数据归集与对账底稿，正式发票开具与税务申报请结合执业会计师或当地税务机关规定核验。",
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_fp = out / "QUARTERLY_TAX_PACK.html"
        md_fp = out / "QUARTERLY_TAX_PACK.md"
        json_fp = out / "quarterly_tax_pack.json"
        csv_fp = out / "quarterly_tax_pack.csv"
        sums_fp = out / "SHA256SUMS.txt"

        html_fp.write_text(_render_tax_pack_html(pack), encoding="utf-8")
        md_lines = [
            f"# {studio_name} · 季度财税汇算与发票备查包（{q_label}）",
            "",
            f"- **周期**：{period_label} · **结算单**：{len(stmts)}（可开票 {ready_cnt} / 待补证 {blocked_cnt}）· **收款**：{len(pays)} 笔 · **成本**：{len(costs)} 笔",
            "",
            "## 分币种财税汇总",
            "",
        ]
        for cur, t in sorted(summary_by_currency.items()):
            md_lines.append(
                f"- **{cur}**：可开票不含税 {t['invoicable_ex_tax_total']:,.2f} · 销项税额 {t['output_tax_total']:,.2f} · 可开票含税 **{t['invoicable_gross_total']:,.2f}** · 实收现金 {t['cash_collected_total']:,.2f} · 可抵扣成本 {t['deductible_costs_total']:,.2f}"
            )
        md_lines.extend(["", f"> {pack['disclaimer']}", ""])
        md_fp.write_text("\n".join(md_lines), encoding="utf-8")
        csv_fp.write_text(_render_tax_csv(stmts), encoding="utf-8")

        pack["output_dir"] = str(out)
        pack["artifacts"] = {
            "html": html_fp.name,
            "markdown": md_fp.name,
            "json": json_fp.name,
            "csv": csv_fp.name,
            "sha256sums": sums_fp.name,
        }
        json_fp.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sums_fp.write_text(
            "\n".join(f"{_sha256_file(fp)}  {fp.name}" for fp in (html_fp, md_fp, json_fp, csv_fp)) + "\n",
            encoding="utf-8",
        )

    return pack


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse tax-pack",
        description="Build offline quarterly tax, VAT & invoice readiness handoff pack.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts")
    parser.add_argument("--quarter", default="all", help="Fiscal quarter YYYY-Q1..YYYY-Q4 or all (default: all)")
    parser.add_argument("--studio-name", default="Muse Creator Studio")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <artifacts_root>/studio_tax_packs)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = Path(args.artifacts_root).resolve()
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (root / "studio_tax_packs")
    res = build_quarterly_tax_pack(
        root,
        quarter=args.quarter,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
