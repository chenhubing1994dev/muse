"""Offline Multi-Currency Accounts Receivable, Aging & Payment Reconciliation Ledger (`muse receivables`).

Unifies billable commercial commitments across V32 Sponsor Proposals (`sponsor_proposal.json`),
V25 Commercial Settlement Statements (`sponsor_settlement.json`), and an append-only local payment
journal (`studio_memory/receivables_payments.jsonl`) without mutating signed delivery directories:
  - Strictly multi-currency isolated totals (never mixes CNY / USD / HKD)
  - Automated deposit/balance & Net-N due-date derivation and 4-bucket aging (`CURRENT`, `1_30_DAYS`,
    `31_60_DAYS`, `60_PLUS_DAYS`)
  - Append-only payment recording (`muse receivables record ...`) with deterministic reconciliation
  - Exports `RECEIVABLES_LEDGER.html`, `RECEIVABLES_LEDGER.md`, `receivables_ledger.json`,
    UTF-8-BOM `receivables_ledger.csv`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_PAYMENTS_REL = Path("studio_memory") / "receivables_payments.jsonl"
_VALID_PAYMENT_KINDS = {"deposit", "balance", "full", "partial"}
_NET_DAYS_RE = re.compile(r"net\s*(\d+)", re.IGNORECASE)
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
        record_suppressed_error("creative_receivables_ledger._safe_json", exc)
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


def _parse_net_days(payment_terms: Any, default: int = 15) -> int:
    if not payment_terms:
        return default
    m = _NET_DAYS_RE.search(str(payment_terms))
    if m:
        return max(1, int(m.group(1)))
    return default


def _is_skipped(root: Path, path: Path) -> bool:
    rel_parts = set(path.relative_to(root).parts[:-1])
    if rel_parts & _SKIP_DIRS:
        return True
    return any(p.startswith(("backup_restore", "backup_e2e", "channel_production_")) for p in rel_parts)


def list_payment_events(artifacts_root: str | Path) -> list[dict[str, Any]]:
    """Read all recorded payment events from the append-only local JSONL journal."""
    ledger_fp = Path(artifacts_root).resolve() / DEFAULT_PAYMENTS_REL
    if not ledger_fp.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in ledger_fp.read_text(encoding="utf-8-sig").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("ref_code"):
            events.append(obj)
    return events


def record_payment_event(
    artifacts_root: str | Path,
    *,
    ref_code: str,
    client_name: str,
    amount: float,
    currency: str = "CNY",
    kind: str = "deposit",
    paid_on: str | None = None,
    note: str = "",
    payment_id: str | None = None,
) -> dict[str, Any]:
    """Append a verified payment receipt entry to `<artifacts_root>/studio_memory/receivables_payments.jsonl`."""
    clean_ref = str(ref_code or "").strip()
    clean_client = str(client_name or "").strip()
    if not clean_ref:
        raise ValueError("ref_code_required")
    if not clean_client:
        raise ValueError("client_name_required")
    amt = round(float(amount), 2)
    if amt <= 0:
        raise ValueError("amount_must_be_positive")
    clean_kind = str(kind or "deposit").strip().lower()
    if clean_kind not in _VALID_PAYMENT_KINDS:
        raise ValueError(f"invalid_payment_kind: {clean_kind}")
    clean_cur = str(currency or "CNY").strip().upper()
    paid_dt = _parse_iso_date(paid_on) or datetime.now(timezone.utc).date()
    now_iso = datetime.now(timezone.utc).isoformat()

    pid = str(payment_id or "").strip()
    if not pid:
        digest = hashlib.sha256(f"{clean_ref}|{clean_client}|{amt:.2f}|{clean_cur}|{paid_dt.isoformat()}|{now_iso}".encode("utf-8")).hexdigest()[:10].upper()
        pid = f"PAY-{paid_dt.strftime('%Y%m%d')}-{digest}"

    root = Path(artifacts_root).resolve()
    ledger_fp = root / DEFAULT_PAYMENTS_REL
    ledger_fp.parent.mkdir(parents=True, exist_ok=True)

    event: dict[str, Any] = {
        "schema": "muse_payment_event_v33",
        "payment_id": pid,
        "recorded_at": now_iso,
        "ref_code": clean_ref,
        "client_name": clean_client,
        "amount": amt,
        "currency": clean_cur,
        "kind": clean_kind,
        "paid_on": paid_dt.isoformat(),
        "note": str(note or "").strip(),
    }
    with ledger_fp.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    return {**event, "ledger_path": str(ledger_fp)}


def _discover_receivable_items(root: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    # 1. V25 Commercial Settlement Statements
    for fp in sorted(root.rglob("sponsor_settlement.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        ref = str(doc.get("statement_id") or "").strip()
        if not ref or ref.upper() in seen_refs:
            continue
        seen_refs.add(ref.upper())
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        issued_dt = _parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)
        net_days = _parse_net_days(doc.get("payment_terms"), default=15)
        due_dt = issued_dt + timedelta(days=net_days)
        items.append(
            {
                "ref_code": ref,
                "source_type": "settlement",
                "client_name": str(doc.get("sponsor_name") or "未命名客户"),
                "title": str(doc.get("project_name") or doc.get("campaign_code") or ref),
                "currency": str(fin.get("currency") or "CNY").upper(),
                "contracted_amount": round(float(fin.get("grand_total") or 0.0), 2),
                "deposit_expected": 0.0,
                "issued_date": issued_dt.isoformat(),
                "due_date": due_dt.isoformat(),
                "source_status": str(doc.get("settlement_status") or "READY_FOR_INVOICE"),
                "rel_dir": fp.parent.relative_to(root).as_posix(),
            }
        )

    # 2. V32 Sponsor Proposals
    for fp in sorted(root.rglob("sponsor_proposal.json")):
        if _is_skipped(root, fp):
            continue
        doc = _safe_json(fp)
        ref = str(doc.get("proposal_code") or "").strip()
        if not ref or ref.upper() in seen_refs:
            continue
        seen_refs.add(ref.upper())
        fin = doc.get("financials") if isinstance(doc.get("financials"), dict) else {}
        issued_dt = _parse_iso_date(doc.get("generated_at")) or date.fromtimestamp(fp.stat().st_mtime)
        raw_ms = doc.get("milestones") if isinstance(doc.get("milestones"), list) else []
        ms_dates = [_parse_iso_date(m.get("target_date")) for m in raw_ms if isinstance(m, dict)]
        valid_ms = [d for d in ms_dates if d is not None]
        deposit_due = (min(valid_ms) + timedelta(days=3)) if valid_ms else (issued_dt + timedelta(days=3))
        balance_due = (max(valid_ms) + timedelta(days=7)) if valid_ms else (issued_dt + timedelta(days=14))
        items.append(
            {
                "ref_code": ref,
                "source_type": "proposal",
                "client_name": str(doc.get("client_name") or "未命名客户"),
                "title": str(doc.get("campaign_title") or ref),
                "currency": str(doc.get("currency") or "CNY").upper(),
                "contracted_amount": round(float(fin.get("grand_total") or 0.0), 2),
                "deposit_expected": round(float(fin.get("deposit_amount") or 0.0), 2),
                "issued_date": issued_dt.isoformat(),
                "due_date": deposit_due.isoformat(),
                "balance_due_date": balance_due.isoformat(),
                "source_status": "PROPOSED",
                "rel_dir": fp.parent.relative_to(root).as_posix(),
            }
        )

    return items


def _aging_bucket(outstanding: float, days_past_due: int) -> str:
    if outstanding <= 0.0:
        return "PAID"
    if days_past_due <= 0:
        return "CURRENT"
    if days_past_due <= 30:
        return "1_30_DAYS"
    if days_past_due <= 60:
        return "31_60_DAYS"
    return "60_PLUS_DAYS"


def _render_receivables_html(ledger: dict[str, Any]) -> str:
    totals = ledger["totals_by_currency"]
    items = ledger["items"]
    payments = ledger["payments"]

    cur_cards = []
    for cur, t in sorted(totals.items()):
        cur_cards.append(
            "<div class='kpi'>"
            f"<span>{html.escape(cur)} · 合同/结算总额（{t['items_count']} 笔）</span>"
            f"<b>{html.escape(cur)} {t['contracted_total']:,.2f}</b>"
            f"<div class='meta' style='margin-top:6px;'>已收 {t['received_total']:,.2f} · 待收 {t['outstanding_total']:,.2f} · 逾期 {t['overdue_total']:,.2f} · 回款率 {t['collection_rate_pct']}%</div>"
            "</div>"
        )
    if not cur_cards:
        cur_cards.append("<div class='kpi'><span>应收账款总览</span><b>暂无商单或提案记录</b></div>")

    item_rows = []
    for it in items:
        st = it["payment_status"]
        cls = "ok" if st == "PAID" else ("bad" if st == "OVERDUE" else "warn")
        due_note = f"逾期 {it['days_past_due']} 天" if it["days_past_due"] > 0 else f"账期 {it['due_date']}"
        item_rows.append(
            "<tr>"
            f"<td><code>{html.escape(it['ref_code'])}</code><br><span class='meta'>{html.escape(it['source_type'])} · {html.escape(it['title'])}</span></td>"
            f"<td>{html.escape(it['client_name'])}</td>"
            f"<td>{html.escape(it['currency'])} {it['contracted_amount']:,.2f}</td>"
            f"<td>{html.escape(it['currency'])} {it['paid_amount']:,.2f}</td>"
            f"<td><b>{html.escape(it['currency'])} {it['outstanding_amount']:,.2f}</b></td>"
            f"<td>{html.escape(due_note)}<br><span class='meta'>{html.escape(it['aging_bucket'])}</span></td>"
            f"<td><span class='pill {cls}'>{html.escape(st)}</span></td>"
            "</tr>"
        )

    pay_rows = "".join(
        f"<tr><td><code>{html.escape(str(p.get('payment_id') or ''))}</code></td>"
        f"<td><code>{html.escape(str(p.get('ref_code') or ''))}</code></td>"
        f"<td>{html.escape(str(p.get('client_name') or ''))}</td>"
        f"<td>{html.escape(str(p.get('kind') or ''))}</td>"
        f"<td><b>{html.escape(str(p.get('currency') or 'CNY'))} {float(p.get('amount') or 0.0):,.2f}</b></td>"
        f"<td><code>{html.escape(str(p.get('paid_on') or ''))}</code></td>"
        f"<td>{html.escape(str(p.get('note') or '—'))}</td></tr>"
        for p in payments
    ) or "<tr><td colspan='7' class='meta'>尚未录入实收款项，可使用 `muse receivables record` 登记到账。</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse 商单应收账款与回款对账台账</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#0d111a; color:#eef2f7; margin:0; padding:26px; }}
  .wrap {{ max-width:1180px; margin:0 auto; }}
  .card {{ background:#141b29; border:1px solid #253047; border-radius:12px; padding:18px 22px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:22px; color:#d4a359; }}
  h2 {{ margin:0 0 12px; font-size:15.5px; color:#d4a359; }}
  .meta {{ color:#94a3b8; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:12px; margin-top:14px; }}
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
    <h1>{html.escape(ledger['studio_name'])} · 商单应收账款与回款对账台账</h1>
    <div class="meta">账龄基准日：<code>{html.escape(ledger['as_of'])}</code> · 应收条目：{ledger['summary']['total_items']} 笔（已结清 {ledger['summary']['paid_items']} / 逾期 {ledger['summary']['overdue_items']}）· 实收流水：{ledger['summary']['recorded_payments']} 笔</div>
    <div class="kpis">{"".join(cur_cards)}</div>
  </div>
  <div class="card">
    <h2>1. 应收账款与账龄核销明细（严格分币种）</h2>
    <table>
      <thead><tr><th>单据编号与来源</th><th>客户</th><th>应收总额</th><th>已收金额</th><th>待收余额</th><th>账期与账龄</th><th>状态</th></tr></thead>
      <tbody>{"".join(item_rows) if item_rows else "<tr><td colspan='7' class='meta'>暂无应收账款记录。</td></tr>"}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>2. 实收款项登记流水（只追加 JSONL）</h2>
    <table>
      <thead><tr><th>流水号</th><th>关联单据</th><th>客户</th><th>款项类型</th><th>实收金额</th><th>到账日期</th><th>备注</th></tr></thead>
      <tbody>{pay_rows}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def _render_receivables_csv(items: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ref_code", "source_type", "client_name", "title", "currency", "contracted_amount", "paid_amount", "outstanding_amount", "issued_date", "due_date", "days_past_due", "aging_bucket", "payment_status"])
    for it in items:
        writer.writerow([
            it["ref_code"],
            it["source_type"],
            it["client_name"],
            it["title"],
            it["currency"],
            f"{it['contracted_amount']:.2f}",
            f"{it['paid_amount']:.2f}",
            f"{it['outstanding_amount']:.2f}",
            it["issued_date"],
            it["due_date"],
            it["days_past_due"],
            it["aging_bucket"],
            it["payment_status"],
        ])
    return "\ufeff" + buf.getvalue()


def build_receivables_ledger(
    artifacts_root: str | Path,
    *,
    as_of: str | None = None,
    client_filter: str | None = None,
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Reconcile proposals, settlements, and append-only payment records into a multi-currency AR ledger."""
    root = Path(artifacts_root).resolve()
    as_of_dt = _parse_iso_date(as_of) or datetime.now(timezone.utc).date()
    cfilter = str(client_filter or "").strip().lower()

    raw_items = _discover_receivable_items(root) if root.is_dir() else []
    payments = list_payment_events(root) if root.is_dir() else []

    if cfilter:
        raw_items = [it for it in raw_items if cfilter in it["client_name"].lower()]
        payments = [p for p in payments if cfilter in str(p.get("client_name") or "").lower()]

    pay_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for p in payments:
        key = (str(p.get("ref_code") or "").strip().upper(), str(p.get("currency") or "CNY").strip().upper())
        pay_by_key[key].append(p)

    matched_keys: set[tuple[str, str]] = set()
    reconciled: list[dict[str, Any]] = []
    totals_by_currency: dict[str, dict[str, Any]] = {}

    for it in raw_items:
        key = (it["ref_code"].upper(), it["currency"])
        matched = pay_by_key.get(key, [])
        if matched:
            matched_keys.add(key)

        paid_amt = round(sum(float(p.get("amount") or 0.0) for p in matched), 2)
        contracted = round(float(it["contracted_amount"]), 2)
        outstanding = round(max(0.0, contracted - paid_amt), 2)
        overpaid = round(max(0.0, paid_amt - contracted), 2)

        # For proposals where deposit is already received, advance active due date to balance due date
        eff_due_str = it["due_date"]
        if it["source_type"] == "proposal" and it.get("balance_due_date") and paid_amt >= it.get("deposit_expected", 0.0) > 0:
            eff_due_str = str(it["balance_due_date"])
        due_dt = _parse_iso_date(eff_due_str) or as_of_dt
        days_past_due = (as_of_dt - due_dt).days if outstanding > 0.0 else 0
        bucket = _aging_bucket(outstanding, days_past_due)

        if outstanding <= 0.0:
            pstatus = "PAID"
        elif days_past_due > 0:
            pstatus = "OVERDUE"
        elif paid_amt > 0.0:
            pstatus = "PARTIAL"
        elif -7 <= days_past_due <= 0:
            pstatus = "DUE_SOON"
        else:
            pstatus = "OPEN"

        rec = {
            **it,
            "due_date": eff_due_str,
            "paid_amount": paid_amt,
            "outstanding_amount": outstanding,
            "overpaid_amount": overpaid,
            "payment_count": len(matched),
            "days_past_due": max(0, days_past_due) if outstanding > 0.0 else 0,
            "aging_bucket": bucket,
            "payment_status": pstatus,
        }
        reconciled.append(rec)

        cur = it["currency"]
        if cur not in totals_by_currency:
            totals_by_currency[cur] = {
                "items_count": 0,
                "contracted_total": 0.0,
                "received_total": 0.0,
                "outstanding_total": 0.0,
                "overdue_total": 0.0,
                "collection_rate_pct": 0.0,
                "aging_buckets": {"CURRENT": 0.0, "1_30_DAYS": 0.0, "31_60_DAYS": 0.0, "60_PLUS_DAYS": 0.0},
            }
        agg = totals_by_currency[cur]
        agg["items_count"] += 1
        agg["contracted_total"] = round(agg["contracted_total"] + contracted, 2)
        agg["received_total"] = round(agg["received_total"] + paid_amt, 2)
        agg["outstanding_total"] = round(agg["outstanding_total"] + outstanding, 2)
        if pstatus == "OVERDUE":
            agg["overdue_total"] = round(agg["overdue_total"] + outstanding, 2)
        if bucket in agg["aging_buckets"]:
            agg["aging_buckets"][bucket] = round(agg["aging_buckets"][bucket] + outstanding, 2)

    for agg in totals_by_currency.values():
        agg["collection_rate_pct"] = (
            round((agg["received_total"] / agg["contracted_total"]) * 100.0, 1)
            if agg["contracted_total"] > 0
            else 0.0
        )

    unmatched_payments = [
        p
        for p in payments
        if (str(p.get("ref_code") or "").strip().upper(), str(p.get("currency") or "CNY").strip().upper()) not in matched_keys
    ]

    status_rank = {"OVERDUE": 0, "DUE_SOON": 1, "PARTIAL": 2, "OPEN": 3, "PAID": 4}
    reconciled.sort(key=lambda r: (status_rank.get(r["payment_status"], 9), -r["days_past_due"], r["ref_code"]))

    summary = {
        "total_items": len(reconciled),
        "paid_items": sum(1 for r in reconciled if r["payment_status"] == "PAID"),
        "partial_items": sum(1 for r in reconciled if r["payment_status"] == "PARTIAL"),
        "overdue_items": sum(1 for r in reconciled if r["payment_status"] == "OVERDUE"),
        "open_items": sum(1 for r in reconciled if r["payment_status"] in {"OPEN", "DUE_SOON"}),
        "recorded_payments": len(payments),
        "unmatched_payments_count": len(unmatched_payments),
        "currencies": sorted(totals_by_currency.keys()),
    }

    ledger: dict[str, Any] = {
        "schema": "muse_receivables_ledger_v33",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "studio_name": studio_name,
        "artifacts_root": str(root),
        "as_of": as_of_dt.isoformat(),
        "client_filter": client_filter or None,
        "summary": summary,
        "totals_by_currency": totals_by_currency,
        "items": reconciled,
        "payments": payments,
        "unmatched_payments": unmatched_payments,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        html_fp = out / "RECEIVABLES_LEDGER.html"
        md_fp = out / "RECEIVABLES_LEDGER.md"
        json_fp = out / "receivables_ledger.json"
        csv_fp = out / "receivables_ledger.csv"
        sums_fp = out / "SHA256SUMS.txt"

        html_fp.write_text(_render_receivables_html(ledger), encoding="utf-8")
        md_lines = [
            f"# {studio_name} · 商单应收账款与回款对账台账",
            "",
            f"- **账龄基准日**：{ledger['as_of']} · **应收笔数**：{summary['total_items']}（已结清 {summary['paid_items']} / 逾期 {summary['overdue_items']}）· **实收流水**：{summary['recorded_payments']} 笔",
            "",
            "## 分币种汇总",
            "",
        ]
        for cur, t in sorted(totals_by_currency.items()):
            md_lines.append(
                f"- **{cur}**：应收总额 {t['contracted_total']:,.2f} · 已收 {t['received_total']:,.2f} · 待收 {t['outstanding_total']:,.2f} · 逾期 {t['overdue_total']:,.2f}（回款率 {t['collection_rate_pct']}%）"
            )
        md_lines.extend(["", "## 应收明细", "", "| 单据编号 | 客户 | 币种 | 应收总额 | 已收 | 待收 | 状态 |", "| :--- | :--- | :--- | ---: | ---: | ---: | :--- |"])
        for it in reconciled:
            md_lines.append(
                f"| `{it['ref_code']}` | {it['client_name']} | {it['currency']} | {it['contracted_amount']:,.2f} | {it['paid_amount']:,.2f} | {it['outstanding_amount']:,.2f} | `{it['payment_status']}` |"
            )
        md_lines.append("")
        md_fp.write_text("\n".join(md_lines), encoding="utf-8")
        csv_fp.write_text(_render_receivables_csv(reconciled), encoding="utf-8")

        ledger["output_dir"] = str(out)
        ledger["artifacts"] = {
            "html": html_fp.name,
            "markdown": md_fp.name,
            "json": json_fp.name,
            "csv": csv_fp.name,
            "sha256sums": sums_fp.name,
        }
        json_fp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        sums_lines = [
            f"{_sha256_file(fp)}  {fp.name}"
            for fp in (html_fp, md_fp, json_fp, csv_fp)
        ]
        sums_fp.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    return ledger


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else []
    if raw and raw[0] == "record":
        rec_p = argparse.ArgumentParser(prog="muse receivables record", description="Record an incoming payment receipt.")
        rec_p.add_argument("artifacts_root", nargs="?", default="artifacts")
        rec_p.add_argument("--ref", required=True, help="Proposal code or settlement statement ID")
        rec_p.add_argument("--client", required=True, help="Client / sponsor name")
        rec_p.add_argument("--amount", type=float, required=True, help="Payment amount received")
        rec_p.add_argument("--currency", default="CNY", help="Currency code (default: CNY)")
        rec_p.add_argument("--kind", default="deposit", choices=sorted(_VALID_PAYMENT_KINDS))
        rec_p.add_argument("--paid-on", default=None, help="Payment date YYYY-MM-DD")
        rec_p.add_argument("--note", default="", help="Optional bank/transfer note")
        args = rec_p.parse_args(raw[1:])
        res = record_payment_event(
            args.artifacts_root,
            ref_code=args.ref,
            client_name=args.client,
            amount=args.amount,
            currency=args.currency,
            kind=args.kind,
            paid_on=args.paid_on,
            note=args.note,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if raw and raw[0] == "report":
        raw = raw[1:]

    parser = argparse.ArgumentParser(
        prog="muse receivables",
        description="Build offline multi-currency accounts receivable & payment reconciliation ledger.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--as-of", default=None, help="Aging reference date YYYY-MM-DD")
    parser.add_argument("--client", default=None, help="Optional case-insensitive client name filter")
    parser.add_argument("--studio-name", default="Muse Creator Studio", help="Studio display name")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <artifacts_root>/studio_receivables)")
    args = parser.parse_args(raw)

    root = Path(args.artifacts_root).resolve()
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (root / "studio_receivables")
    res = build_receivables_ledger(
        root,
        as_of=args.as_of,
        client_filter=args.client,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
