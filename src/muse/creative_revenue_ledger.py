"""Studio-Wide Multi-Sponsor Revenue Reconciliation & Cashflow Ledger (`muse revenue`).

Scans an artifacts root read-only for all V25 `sponsor_settlement.json` packets, aggregates
invoice-ready, pending-proof, and discrepancy-held totals safely separated by currency (never
blindly mixing CNY/HKD/USD), computes effective eCPM and sponsor/monthly breakdowns, and exports:
  - `STUDIO_REVENUE_LEDGER.html` (zero-CDN executive financial reconciliation dashboard)
  - `STUDIO_REVENUE_LEDGER.md`
  - `studio_revenue_ledger.csv` (UTF-8-SIG, accounting / Excel / Notion ready)
  - `studio_revenue_ledger.json`
  - `SHA256SUMS.txt`
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_revenue_ledger._safe_load_json", exc)
        return None


def _render_revenue_html(ledger: dict[str, Any]) -> str:
    s = ledger["summary"]
    cur_cards = []
    for cur, row in ledger["by_currency"].items():
        cur_cards.append(
            "<div class='kpi'>"
            f"<div class='lbl'>{html.escape(cur)} 合同应付总额 ({row['statements']} 单)</div>"
            f"<div class='val'>{html.escape(cur)} {row['grand_total']:,.2f}</div>"
            f"<div class='sub'>可开票 {row['ready_total']:,.2f} · 待补证 {row['pending_total']:,.2f} · 阻断 {row['hold_total']:,.2f}</div>"
            f"<div class='sub'>有效 eCPM：{html.escape(cur)} {row['effective_ecpm']:,.2f} · 核验播放 {row['verified_views']:,}</div>"
            "</div>"
        )
    sp_rows = []
    for sp in ledger["by_sponsor"]:
        sp_rows.append(
            "<tr>"
            f"<td><strong>{html.escape(sp['sponsor_name'])}</strong></td>"
            f"<td><code>{html.escape(sp['currency'])}</code></td>"
            f"<td>{sp['statements']} (可开票 {sp['ready_count']} / 阻断 {sp['hold_count']})</td>"
            f"<td>{sp['verified_views']:,}</td>"
            f"<td>{sp['effective_ecpm']:,.2f}</td>"
            f"<td style='text-align:right;'><b>{sp['grand_total']:,.2f}</b></td>"
            "</tr>"
        )
    st_rows = []
    for item in ledger["statements"]:
        st = item["settlement_status"]
        cls = "ok" if st == "READY_FOR_INVOICE" else ("bad" if st == "HOLD_DISCREPANCY" else "warn")
        st_rows.append(
            "<tr>"
            f"<td><code>{html.escape(item['statement_id'])}</code></td>"
            f"<td>{html.escape(item['sponsor_name'])}<div class='sub'>{html.escape(item['campaign_code'])}</div></td>"
            f"<td><span class='pill {cls}'>{html.escape(st)}</span></td>"
            f"<td>{html.escape(item['month'])} · {html.escape(item['payment_terms'])}</td>"
            f"<td>{item['verified_views']:,}</td>"
            f"<td style='text-align:right;'><b>{html.escape(item['currency'])} {item['grand_total']:,.2f}</b></td>"
            "</tr>"
        )
    cur_section = "".join(cur_cards) or "<div class='kpi'><div class='lbl'>商单总额</div><div class='val'>0.00</div></div>"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Creator Studio 营收汇总与商单回款台账</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --bad:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1200px; margin:0 auto; }}
header {{ border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:18px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin-bottom:18px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:15px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.kpi .val {{ font-size:24px; font-weight:800; color:var(--gold); margin-top:6px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:18px; }}
.card h2 {{ margin:0 0 12px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.bad {{ background:rgba(248,113,113,.15); color:var(--bad); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>Muse Creator Studio 多商单营收与财务对账台账</h1>
  <div class="sub">扫描目录：{html.escape(ledger['artifacts_root'])} · 生成时间 (UTC)：{html.escape(ledger['generated_at'])} · 结算单总数：{s['statements_count']}（可开票 {s['ready_for_invoice_count']} / 待补证 {s['pending_proof_count']} / 阻断 {s['hold_discrepancy_count']}）</div>
</header>
<div class="kpis">{cur_section}</div>
<div class="card">
  <h2>品牌 / 客户方营收排行</h2>
  <table>
    <thead><tr><th>品牌方</th><th>币种</th><th>结算单状态</th><th>核验播放</th><th>有效 eCPM</th><th style="text-align:right;">含税总额</th></tr></thead>
    <tbody>{"".join(sp_rows) or "<tr><td colspan='6'>暂无商单结算记录</td></tr>"}</tbody>
  </table>
</div>
<div class="card">
  <h2>全量结算单明细</h2>
  <table>
    <thead><tr><th>结算单号</th><th>品牌与代号</th><th>状态</th><th>账期月份</th><th>核验播放</th><th style="text-align:right;">应付总额</th></tr></thead>
    <tbody>{"".join(st_rows) or "<tr><td colspan='6'>暂无商单结算记录</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def build_studio_revenue_ledger(
    artifacts_root: str | Path,
    *,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a read-only studio-wide multi-sponsor revenue reconciliation & cashflow ledger."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    statements: list[dict[str, Any]] = []
    for fp in sorted(root.rglob("sponsor_settlement.json")):
        data = _safe_load_json(fp)
        if not data or not isinstance(data.get("financials"), dict):
            continue
        fin = data["financials"]
        proof = data.get("proof_of_delivery") if isinstance(data.get("proof_of_delivery"), dict) else {}
        gen_at = str(data.get("generated_at") or "")
        month = gen_at[:7] if len(gen_at) >= 7 else "unknown"
        statements.append(
            {
                "statement_id": str(data.get("statement_id") or fp.parent.name),
                "sponsor_name": str(data.get("sponsor_name") or "Unknown Sponsor"),
                "campaign_code": str(data.get("campaign_code") or "-"),
                "project_name": str(data.get("project_name") or fp.parent.parent.name),
                "settlement_status": str(data.get("settlement_status") or "PENDING_PROOF"),
                "currency": str(fin.get("currency") or "CNY").upper(),
                "base_fee": round(float(fin.get("base_fee") or 0.0), 2),
                "performance_bonus": round(float(fin.get("performance_bonus") or 0.0), 2),
                "subtotal": round(float(fin.get("subtotal") or 0.0), 2),
                "tax_amount": round(float(fin.get("tax_amount") or 0.0), 2),
                "grand_total": round(float(fin.get("grand_total") or 0.0), 2),
                "verified_views": int(proof.get("verified_views") or 0),
                "payment_terms": str(data.get("payment_terms") or "Net 15"),
                "generated_at": gen_at,
                "month": month,
                "rel_path": fp.relative_to(root).as_posix(),
            }
        )
    statements.sort(key=lambda x: (x["generated_at"], x["statement_id"]), reverse=True)

    by_currency: dict[str, dict[str, Any]] = {}
    sponsor_map: dict[tuple[str, str], list[dict[str, Any]]] = {}
    month_map: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for st in statements:
        cur = st["currency"]
        bucket = by_currency.setdefault(
            cur,
            {
                "currency": cur,
                "statements": 0,
                "ready_count": 0,
                "pending_count": 0,
                "hold_count": 0,
                "base_fee_total": 0.0,
                "performance_bonus_total": 0.0,
                "subtotal_total": 0.0,
                "tax_total": 0.0,
                "grand_total": 0.0,
                "ready_total": 0.0,
                "pending_total": 0.0,
                "hold_total": 0.0,
                "verified_views": 0,
            },
        )
        bucket["statements"] += 1
        bucket["base_fee_total"] = round(bucket["base_fee_total"] + st["base_fee"], 2)
        bucket["performance_bonus_total"] = round(bucket["performance_bonus_total"] + st["performance_bonus"], 2)
        bucket["subtotal_total"] = round(bucket["subtotal_total"] + st["subtotal"], 2)
        bucket["tax_total"] = round(bucket["tax_total"] + st["tax_amount"], 2)
        bucket["grand_total"] = round(bucket["grand_total"] + st["grand_total"], 2)
        bucket["verified_views"] += st["verified_views"]
        if st["settlement_status"] == "READY_FOR_INVOICE":
            bucket["ready_count"] += 1
            bucket["ready_total"] = round(bucket["ready_total"] + st["grand_total"], 2)
        elif st["settlement_status"] == "HOLD_DISCREPANCY":
            bucket["hold_count"] += 1
            bucket["hold_total"] = round(bucket["hold_total"] + st["grand_total"], 2)
        else:
            bucket["pending_count"] += 1
            bucket["pending_total"] = round(bucket["pending_total"] + st["grand_total"], 2)

        sponsor_map.setdefault((st["sponsor_name"], cur), []).append(st)
        month_map.setdefault((st["month"], cur), []).append(st)

    for b in by_currency.values():
        b["effective_ecpm"] = (
            round(b["subtotal_total"] / (b["verified_views"] / 1000.0), 2) if b["verified_views"] > 0 else 0.0
        )

    by_sponsor: list[dict[str, Any]] = []
    for (sp_name, cur), items in sponsor_map.items():
        views = sum(i["verified_views"] for i in items)
        sub = round(sum(i["subtotal"] for i in items), 2)
        tot = round(sum(i["grand_total"] for i in items), 2)
        by_sponsor.append(
            {
                "sponsor_name": sp_name,
                "currency": cur,
                "statements": len(items),
                "ready_count": sum(1 for i in items if i["settlement_status"] == "READY_FOR_INVOICE"),
                "hold_count": sum(1 for i in items if i["settlement_status"] == "HOLD_DISCREPANCY"),
                "verified_views": views,
                "grand_total": tot,
                "effective_ecpm": round(sub / (views / 1000.0), 2) if views > 0 else 0.0,
            }
        )
    by_sponsor.sort(key=lambda x: (-x["grand_total"], x["sponsor_name"]))

    by_month: list[dict[str, Any]] = []
    for (m, cur), items in sorted(month_map.items(), reverse=True):
        by_month.append(
            {
                "month": m,
                "currency": cur,
                "statements": len(items),
                "ready_total": round(
                    sum(i["grand_total"] for i in items if i["settlement_status"] == "READY_FOR_INVOICE"), 2
                ),
                "grand_total": round(sum(i["grand_total"] for i in items), 2),
            }
        )

    summary = {
        "statements_count": len(statements),
        "ready_for_invoice_count": sum(1 for s in statements if s["settlement_status"] == "READY_FOR_INVOICE"),
        "pending_proof_count": sum(1 for s in statements if s["settlement_status"] == "PENDING_PROOF"),
        "hold_discrepancy_count": sum(1 for s in statements if s["settlement_status"] == "HOLD_DISCREPANCY"),
        "currencies": sorted(by_currency.keys()),
        "sponsors_count": len({s["sponsor_name"] for s in statements}),
        "total_verified_views": sum(s["verified_views"] for s in statements),
    }

    ledger: dict[str, Any] = {
        "schema": "muse_studio_revenue_v26",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "summary": summary,
        "by_currency": dict(sorted(by_currency.items())),
        "by_sponsor": by_sponsor,
        "by_month": by_month,
        "statements": statements,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "STUDIO_REVENUE_LEDGER.html"
        html_path.write_text(_render_revenue_html(ledger), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        csv_buf = io.StringIO()
        writer = csv.writer(csv_buf)
        writer.writerow(
            [
                "statement_id",
                "month",
                "sponsor_name",
                "campaign_code",
                "settlement_status",
                "currency",
                "base_fee",
                "performance_bonus",
                "tax_amount",
                "grand_total",
                "verified_views",
                "payment_terms",
            ]
        )
        for st in statements:
            writer.writerow(
                [
                    st["statement_id"],
                    st["month"],
                    st["sponsor_name"],
                    st["campaign_code"],
                    st["settlement_status"],
                    st["currency"],
                    st["base_fee"],
                    st["performance_bonus"],
                    st["tax_amount"],
                    st["grand_total"],
                    st["verified_views"],
                    st["payment_terms"],
                ]
            )
        csv_path = out / "studio_revenue_ledger.csv"
        csv_path.write_text(csv_buf.getvalue(), encoding="utf-8-sig")
        checksum_lines.append(f"{_sha256_file(csv_path)}  {csv_path.name}")

        md_lines = [
            "# Muse Creator Studio 营收汇总与商单回款台账",
            "",
            f"- **扫描目录**：`{root}`",
            f"- **结算单统计**：共 {summary['statements_count']} 份（可开票 {summary['ready_for_invoice_count']} / 待补证 {summary['pending_proof_count']} / 阻断 {summary['hold_discrepancy_count']}）",
            "",
            "## 分币种资金汇总",
            "",
            "| 币种 | 结算单 | 可开票金额 | 待补证 | 阻断金额 | 含税总额 | 核验播放 | 有效 eCPM |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for cur, b in ledger["by_currency"].items():
            md_lines.append(
                f"| `{cur}` | {b['statements']} | {b['ready_total']:,.2f} | {b['pending_total']:,.2f} | {b['hold_total']:,.2f} | **{b['grand_total']:,.2f}** | {b['verified_views']:,} | {b['effective_ecpm']:,.2f} |"
            )
        md_path = out / "STUDIO_REVENUE_LEDGER.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        ledger["output_dir"] = str(out)
        ledger["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "csv": csv_path.name,
            "json": "studio_revenue_ledger.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "studio_revenue_ledger.json"
        json_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return ledger


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse revenue",
        description="Build a studio-wide multi-sponsor revenue reconciliation & cashflow ledger.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_revenue)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = Path(args.output_dir) if args.output_dir else (Path(args.artifacts_root) / "studio_revenue")
    res = build_studio_revenue_ledger(args.artifacts_root, output_dir=out_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
