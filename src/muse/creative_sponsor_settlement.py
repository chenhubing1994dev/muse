"""Client / Sponsor Commercial Settlement & Certified Proof-of-Delivery Packet (`muse sponsor`).

Generates an auditable commercial settlement & proof-of-delivery statement binding:
  - Base production fee + optional CPM performance bonus (with optional bonus cap) + tax calculation
  - Live V23 SHA-256 / HMAC Delivery Certificate verification (`verify_delivery_certificate`)
  - Live V24 Multi-Platform Publish Receipt verification (`verify_publish_receipts`)
  - Optional guaranteed views KPI SLA check (`--min-views-kpi`)
  - Exports print-ready zero-CDN `SPONSOR_SETTLEMENT.html`, `SPONSOR_SETTLEMENT.md`,
    `sponsor_settlement.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_delivery_signer import verify_delivery_certificate
from muse.creative_publish_receipt import verify_publish_receipts
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_sponsor_settlement._safe_load_json", exc)
        return None


def _render_settlement_html(stmt: dict[str, Any]) -> str:
    fin = stmt["financials"]
    proof = stmt["proof_of_delivery"]
    cur = html.escape(str(fin["currency"]))
    status = stmt["settlement_status"]
    st_cls = "ok" if status == "READY_FOR_INVOICE" else ("bad" if status == "HOLD_DISCREPANCY" else "warn")

    sla_rows = []
    for chk in stmt["sla_checks"]:
        c_cls = "ok" if chk["status"] == "pass" else ("bad" if chk["status"] == "fail" else "warn")
        sla_rows.append(
            "<tr>"
            f"<td><b>{html.escape(chk['name'])}</b></td>"
            f"<td><span class='pill {c_cls}'>{html.escape(chk['status'].upper())}</span></td>"
            f"<td>{html.escape(chk['detail'])}</td>"
            "</tr>"
        )

    post_rows = []
    for p in proof["published_posts"]:
        post_rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(p['platform']))}</code></td>"
            f"<td><a href='{html.escape(str(p['post_url']))}' target='_blank'>{html.escape(str(p['post_url']))}</a></td>"
            f"<td>{html.escape(str(p.get('published_at') or '')[:19].replace('T', ' '))}</td>"
            f"<td><b>{int(p.get('views') or 0):,}</b></td>"
            f"<td>{int(p.get('engagements') or 0):,} ({p.get('engagement_rate_pct', 0.0)}%)</td>"
            "</tr>"
        )

    cap_note = f"（封顶 {fin['bonus_cap']:,.2f}）" if fin["bonus_cap"] is not None else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 商业合作验收与结算单 - {html.escape(stmt['sponsor_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --bad:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1080px; margin:0 auto; }}
.hero {{ border:2px solid var(--gold); border-radius:16px; padding:20px; background:var(--card); margin-bottom:16px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:5px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-top:14px; }}
.kv {{ background:#0e131e; border:1px solid var(--line); border-radius:10px; padding:10px 12px; }}
.kv span {{ display:block; font-size:11px; color:var(--muted); margin-bottom:4px; }}
.kv b, .kv code {{ font-size:14px; color:var(--text); word-break:break-all; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }}
.card h2 {{ margin:0 0 10px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
a {{ color:#7dd3fc; word-break:break-all; }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.bad {{ background:rgba(248,113,113,.15); color:var(--bad); }}
.total-row td {{ font-size:15px; font-weight:800; color:var(--gold); border-top:2px solid var(--gold); }}
.signoff {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-top:12px; }}
.box {{ border:1px dashed var(--line); border-radius:10px; padding:14px; min-height:78px; font-size:12px; color:var(--muted); }}
@media print {{
  body {{ background:#fff; color:#111; padding:0; }}
  .hero, .card, .kv {{ background:#fff; color:#111; border-color:#bbb; }}
  h1, .card h2, .total-row td {{ color:#111; }}
  .kv b, .kv code {{ color:#111; }}
}}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
    <h1>Muse 商单交付验收与财务结算单</h1>
    <span class="pill {st_cls}">{html.escape(status)}</span>
  </div>
  <div class="sub">结算单号：{html.escape(stmt['statement_id'])} · 账期：{html.escape(stmt['payment_terms'])} · 生成时间 (UTC)：{html.escape(stmt['generated_at'])}</div>
  <div class="grid">
    <div class="kv"><span>品牌 / 客户方</span><b>{html.escape(stmt['sponsor_name'])}</b></div>
    <div class="kv"><span>执行方</span><b>{html.escape(stmt['issuer'])}</b></div>
    <div class="kv"><span>项目代号</span><code>{html.escape(stmt['campaign_code'])}</code></div>
    <div class="kv"><span>应付总额</span><b>{cur} {fin['grand_total']:,.2f}</b></div>
  </div>
</div>

<div class="card">
  <h2>一、费用明细与绩效激励核算</h2>
  <table>
    <thead><tr><th>结算科目</th><th>计费依据</th><th style="text-align:right;">金额 ({cur})</th></tr></thead>
    <tbody>
      <tr><td>基础制作与分发服务费</td><td>固定合同制作费</td><td style="text-align:right;">{fin['base_fee']:,.2f}</td></tr>
      <tr><td>播放绩效激励 (CPM)</td><td>核验播放 {proof['verified_views']:,} × {cur} {fin['cpm_rate']:,.2f} / 千次{cap_note}</td><td style="text-align:right;">{fin['performance_bonus']:,.2f}</td></tr>
      <tr><td>小计</td><td>税前合计</td><td style="text-align:right;">{fin['subtotal']:,.2f}</td></tr>
      <tr><td>税费 ({fin['tax_rate_pct']}%)</td><td>适用发票税率</td><td style="text-align:right;">{fin['tax_amount']:,.2f}</td></tr>
      <tr class="total-row"><td>结算应付总额</td><td>含税结算总计</td><td style="text-align:right;">{cur} {fin['grand_total']:,.2f}</td></tr>
    </tbody>
  </table>
</div>

<div class="card">
  <h2>二、SLA 履约核验与防篡改存证</h2>
  <div class="sub" style="margin-bottom:10px;">V23 交付根指纹 (SHA-256)：<code>{html.escape(str(proof.get('certificate_root_fingerprint') or '未签发'))}</code></div>
  <table>
    <thead><tr><th>核验项</th><th>状态</th><th>实测详情</th></tr></thead>
    <tbody>{''.join(sla_rows)}</tbody>
  </table>
</div>

<div class="card">
  <h2>三、已发布平台回执清单</h2>
  <table>
    <thead><tr><th>平台</th><th>公开链接</th><th>发布时间</th><th>核验播放</th><th>互动 (率)</th></tr></thead>
    <tbody>{''.join(post_rows) or "<tr><td colspan='5'>暂无已登记发布回执</td></tr>"}</tbody>
  </table>
  <div class="signoff">
    <div class="box">执行方确认签章（{html.escape(stmt['issuer'])}）：<br><br>日期：________________</div>
    <div class="box">品牌方验收签章（{html.escape(stmt['sponsor_name'])}）：<br><br>日期：________________</div>
  </div>
</div>
</div>
</body>
</html>
"""


def build_sponsor_settlement(
    delivery_dir: str | Path,
    *,
    sponsor_name: str,
    base_fee: float,
    cpm_rate: float = 0.0,
    bonus_cap: float | None = None,
    currency: str = "CNY",
    tax_rate_pct: float = 0.0,
    min_views_kpi: int | None = None,
    campaign_code: str | None = None,
    issuer: str = "Muse Creator Studio",
    payment_terms: str = "Net 15",
    cert_path: str | Path | None = None,
    ledger_path: str | Path | None = None,
    secret_key: str | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a certified commercial settlement & proof-of-delivery statement for a delivery."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")
    clean_sponsor = str(sponsor_name or "").strip()
    if not clean_sponsor:
        raise ValueError("sponsor_name must be non-empty")
    if float(base_fee) < 0:
        raise ValueError("base_fee must be non-negative")

    eff_cert = (
        Path(cert_path).resolve()
        if cert_path is not None
        else (src / "delivery_certificate" / "delivery_certificate.json")
    )
    eff_ledger = (
        Path(ledger_path).resolve()
        if ledger_path is not None
        else (src / "publish_receipts" / "publish_receipts.json")
    )

    # 1. Verify V23 Delivery Certificate live
    cert_present = eff_cert.is_file()
    cert_valid = False
    cert_root_fp: str | None = None
    cert_detail = "未检测到 V23 delivery_certificate.json，请先执行 muse sign issue。"
    if cert_present:
        cv = verify_delivery_certificate(src, cert_path=eff_cert, secret_key=secret_key)
        cert_valid = bool(cv.get("valid"))
        cert_root_fp = cv.get("expected_root_fingerprint")
        if cert_valid:
            cert_detail = f"已实时复验 {cv['checked_files']} 个交付文件，SHA-256 根指纹完全一致。"
        else:
            cert_detail = (
                f"证书复验失败：缺失 {len(cv.get('missing_files', []))} 个，"
                f"篡改 {len(cv.get('tampered_files', []))} 个。"
            )

    # 2. Verify V24 Publish Receipts live
    ledger_present = eff_ledger.is_file()
    receipts_verified = False
    published_posts: list[dict[str, Any]] = []
    verified_views = 0
    verified_engagements = 0
    rcpt_detail = "未检测到 V24 publish_receipts.json，请先执行 muse receipt record。"
    if ledger_present:
        ledger_obj = _safe_load_json(eff_ledger) or {}
        published_posts = [r for r in (ledger_obj.get("receipts") or []) if isinstance(r, dict)]
        rv = verify_publish_receipts(src, cert_path=eff_cert if cert_present else None, ledger_path=eff_ledger, secret_key=secret_key)
        receipts_verified = bool(rv.get("all_verified"))
        verified_views = sum(int(p.get("views") or 0) for p in published_posts)
        verified_engagements = sum(int(p.get("engagements") or 0) for p in published_posts)
        if receipts_verified:
            rcpt_detail = f"全部 {rv['verified_count']}/{rv['receipt_count']} 条发布回执与交付证书指纹核验通过。"
        else:
            rcpt_detail = (
                f"回执核验异常：通过 {rv['verified_count']}/{rv['receipt_count']}，"
                f"未绑定 {len(rv.get('uncertified_receipts', []))}，漂移/不匹配 {len(rv.get('mismatches', []))}。"
            )

    # 3. Release gate status (optional info)
    gate_obj = _safe_load_json(src / "release_gate" / "release_gate.json")
    gate_verdict = gate_obj.get("verdict") if gate_obj else None

    # 4. Financials
    bf = round(float(base_fee), 2)
    cpm = max(0.0, float(cpm_rate))
    raw_bonus = round((verified_views / 1000.0) * cpm, 2) if cpm > 0 else 0.0
    cap_val = round(float(bonus_cap), 2) if bonus_cap is not None else None
    perf_bonus = min(raw_bonus, cap_val) if cap_val is not None else raw_bonus
    subtotal = round(bf + perf_bonus, 2)
    tax_pct = max(0.0, float(tax_rate_pct))
    tax_amt = round(subtotal * (tax_pct / 100.0), 2)
    grand_total = round(subtotal + tax_amt, 2)

    # 5. SLA evaluation
    sla_checks: list[dict[str, Any]] = [
        {
            "check_id": "v23_certificate",
            "name": "V23 防篡改交付证书实时复验",
            "status": "pass" if cert_valid else ("fail" if cert_present else "warn"),
            "detail": cert_detail,
        },
        {
            "check_id": "v24_publish_receipts",
            "name": "V24 多平台发布回执指纹核验",
            "status": "pass" if receipts_verified else ("fail" if ledger_present else "warn"),
            "detail": rcpt_detail,
        },
    ]
    kpi_passed = True
    if min_views_kpi is not None:
        kpi_target = max(0, int(min_views_kpi))
        kpi_passed = verified_views >= kpi_target
        sla_checks.append(
            {
                "check_id": "views_kpi_sla",
                "name": f"保底播放量 SLA (>= {kpi_target:,})",
                "status": "pass" if kpi_passed else "fail",
                "detail": f"当前核验总播放 {verified_views:,}（目标 {kpi_target:,}）。",
            }
        )
    if gate_verdict is not None:
        sla_checks.append(
            {
                "check_id": "v22_release_gate",
                "name": "V22 发布前 6 项总闸门",
                "status": "pass" if gate_verdict == "GO" else ("warn" if gate_verdict == "HOLD" else "fail"),
                "detail": f"总闸门结论：{gate_verdict}（{gate_obj.get('readiness_score')}/100）。",
            }
        )

    has_fail = any(c["status"] == "fail" for c in sla_checks)
    has_warn = any(c["status"] == "warn" for c in sla_checks)
    if has_fail:
        settlement_status = "HOLD_DISCREPANCY"
    elif has_warn:
        settlement_status = "PENDING_PROOF"
    else:
        settlement_status = "READY_FOR_INVOICE"

    now_dt = datetime.now(timezone.utc)
    code = str(campaign_code or f"SPN-{src.name[:16].upper()}").strip()
    stmt_id = f"STMT-{now_dt.strftime('%Y%m%d')}-{src.name[:12].upper()}"

    stmt: dict[str, Any] = {
        "schema": "muse_sponsor_settlement_v25",
        "generated_at": now_dt.isoformat(),
        "statement_id": stmt_id,
        "delivery_dir": str(src),
        "project_name": src.name,
        "campaign_code": code,
        "sponsor_name": clean_sponsor,
        "issuer": str(issuer or "Muse Creator Studio").strip(),
        "payment_terms": str(payment_terms or "Net 15").strip(),
        "settlement_status": settlement_status,
        "financials": {
            "currency": str(currency or "CNY").strip().upper(),
            "base_fee": bf,
            "cpm_rate": cpm,
            "bonus_cap": cap_val,
            "performance_bonus": perf_bonus,
            "subtotal": subtotal,
            "tax_rate_pct": tax_pct,
            "tax_amount": tax_amt,
            "grand_total": grand_total,
        },
        "proof_of_delivery": {
            "certificate_valid": cert_valid,
            "certificate_root_fingerprint": cert_root_fp,
            "receipts_verified": receipts_verified,
            "published_posts_count": len(published_posts),
            "verified_views": verified_views,
            "verified_engagements": verified_engagements,
            "gate_verdict": gate_verdict,
            "published_posts": published_posts,
        },
        "sla_checks": sla_checks,
    }

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "sponsor_settlement")
    out_root.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    html_path = out_root / "SPONSOR_SETTLEMENT.html"
    html_path.write_text(_render_settlement_html(stmt), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    fin = stmt["financials"]
    md_lines = [
        f"# 商单交付验收与财务结算单：{clean_sponsor}",
        "",
        f"- **结算单号**：`{stmt_id}`｜**状态**：`{settlement_status}`｜**项目代号**：`{code}`",
        f"- **基础制作费**：{fin['currency']} {fin['base_fee']:,.2f}｜**CPM 激励**：{fin['currency']} {fin['performance_bonus']:,.2f}｜**税费 ({fin['tax_rate_pct']}%)**：{fin['currency']} {fin['tax_amount']:,.2f}",
        f"- **应付总额**：**{fin['currency']} {fin['grand_total']:,.2f}**（账期：{stmt['payment_terms']}）",
        f"- **V23 根指纹**：`{cert_root_fp or '未签发'}`｜**核验播放**：{verified_views:,}（{len(published_posts)} 条回执）",
        "",
        "## SLA 核验明细",
        "",
        *[f"- [{c['status'].upper()}] **{c['name']}**：{c['detail']}" for c in sla_checks],
    ]
    md_path = out_root / "SPONSOR_SETTLEMENT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    stmt["output_dir"] = str(out_root)
    stmt["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "sponsor_settlement.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "sponsor_settlement.json"
    json_path.write_text(json.dumps(stmt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return stmt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse sponsor",
        description="Generate certified client/sponsor commercial settlement & proof-of-delivery packets.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    p_set = sub.add_parser("settle", help="Build a certified sponsor settlement statement")
    p_set.add_argument("delivery_dir", help="Target delivery folder")
    p_set.add_argument("--sponsor", required=True, help="Sponsor / client organization name")
    p_set.add_argument("--base-fee", type=float, required=True, help="Fixed production & distribution fee")
    p_set.add_argument("--cpm-rate", type=float, default=0.0, help="Optional CPM performance bonus per 1,000 views")
    p_set.add_argument("--bonus-cap", type=float, default=None, help="Optional ceiling on CPM performance bonus")
    p_set.add_argument("--currency", default="CNY", help="Currency code (CNY/HKD/USD)")
    p_set.add_argument("--tax-rate", type=float, default=0.0, help="Tax rate percentage (e.g. 6.0)")
    p_set.add_argument("--min-views-kpi", type=int, default=None, help="Optional guaranteed views SLA threshold")
    p_set.add_argument("--campaign-code", default=None, help="Optional contract / campaign code")
    p_set.add_argument("--issuer", default="Muse Creator Studio", help="Issuing studio name")
    p_set.add_argument("--payment-terms", default="Net 15", help="Invoice payment terms")
    p_set.add_argument("--cert", default=None, help="Optional explicit delivery_certificate.json path")
    p_set.add_argument("--ledger", default=None, help="Optional explicit publish_receipts.json path")
    p_set.add_argument("--secret-key", default=None, help="Optional HMAC key for certificate verification")
    p_set.add_argument("--output-dir", default=None, help="Output directory (default <delivery_dir>/sponsor_settlement)")
    p_set.add_argument("--strict", action="store_true", help="Exit with code 2 unless settlement_status == READY_FOR_INVOICE")

    args = parser.parse_args(list(argv) if argv is not None else None)
    res = build_sponsor_settlement(
        args.delivery_dir,
        sponsor_name=args.sponsor,
        base_fee=args.base_fee,
        cpm_rate=args.cpm_rate,
        bonus_cap=args.bonus_cap,
        currency=args.currency,
        tax_rate_pct=args.tax_rate,
        min_views_kpi=args.min_views_kpi,
        campaign_code=args.campaign_code,
        issuer=args.issuer,
        payment_terms=args.payment_terms,
        cert_path=args.cert,
        ledger_path=args.ledger,
        secret_key=args.secret_key,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.strict and res["settlement_status"] != "READY_FOR_INVOICE":
        return 2
    return 0
