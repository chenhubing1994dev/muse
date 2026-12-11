"""Tailored Client Commercial Proposal & Statement of Work Generator (`muse proposal`).

Builds a client-specific commercial sponsorship proposal anchored in V31 Media
Rate Card pricing and V30 Client CRM relationship history:
  - Package tier selection (tier1..tier4), multi-episode volume, add-ons,
    loyalty/bundle discount, and tax calculation
  - Automated delivery milestone timeline & payment terms (50% deposit / 50% on V23 sign-off)
  - Printable client-ready `SPONSOR_PROPOSAL.html` (with signature block),
    `SPONSOR_PROPOSAL.md`, `sponsor_proposal.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_client_crm import build_client_crm
from muse.creative_media_ratecard import build_media_ratecard
from muse.hashing import sha256_file as _sha256_file

_TIER_ALIASES = {
    "1": "tier1_carousel_copy",
    "tier1": "tier1_carousel_copy",
    "tier1_carousel_copy": "tier1_carousel_copy",
    "2": "tier2_vertical_short",
    "tier2": "tier2_vertical_short",
    "tier2_vertical_short": "tier2_vertical_short",
    "3": "tier3_flagship_dual",
    "tier3": "tier3_flagship_dual",
    "tier3_flagship_dual": "tier3_flagship_dual",
    "4": "tier4_omnichannel_matrix",
    "tier4": "tier4_omnichannel_matrix",
    "tier4_omnichannel_matrix": "tier4_omnichannel_matrix",
}


def _slugify(text: str) -> str:
    raw = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "_", text.strip()).strip("_").lower()
    return raw[:40] or "client"


def _render_proposal_html(prop: dict[str, Any]) -> str:
    cur = prop["currency"]
    fin = prop["financials"]
    pkg = prop["selected_package"]
    crm_ctx = prop["client_history"]

    item_rows = [
        "<tr>"
        f"<td><b>{html.escape(pkg['name'])}</b><br><span class='meta'>{html.escape('；'.join(pkg['deliverables']))}</span></td>"
        f"<td>{prop['episodes']} 期</td>"
        f"<td>{html.escape(cur)} {pkg['list_price']:,.2f}</td>"
        f"<td><b>{html.escape(cur)} {fin['package_subtotal']:,.2f}</b></td>"
        "</tr>"
    ]
    for ad in prop["selected_addons"]:
        item_rows.append(
            "<tr>"
            f"<td><b>[加项] {html.escape(ad['name'])}</b><br><span class='meta'>{html.escape(ad['note'])}</span></td>"
            f"<td>{prop['episodes']} 期</td>"
            f"<td>{html.escape(cur)} {ad['price']:,.2f}</td>"
            f"<td>{html.escape(cur)} {ad['line_total']:,.2f}</td>"
            "</tr>"
        )

    ms_rows = "".join(
        f"<tr><td><b>{html.escape(m['phase'])}</b></td><td>{html.escape(m['target_date'])}</td><td>{html.escape(m['deliverable'])}</td></tr>"
        for m in prop["milestones"]
    )
    loyalty_banner = (
        f"<div class='banner'>老客户复购档案：历史已合作 <b>{crm_ctx['prior_projects']}</b> 个项目（分级 <code>{html.escape(str(crm_ctx['client_tier']))}</code>，累计触达 <b>{crm_ctx['prior_views']:,}</b> 播放）。</div>"
        if crm_ctx["returning_client"]
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>商业合作提案与工作说明书 — {html.escape(prop['proposal_code'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1020px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:22px 26px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:23px; }}
  h2 {{ margin:0 0 10px; font-size:15.5px; color:#0f172a; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .banner {{ margin-top:12px; padding:10px 14px; border-radius:8px; background:#eff6ff; border:1px solid #bfdbfe; color:#1e40af; font-size:13px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  th {{ background:#f8fafc; color:#475569; }}
  .totals {{ margin-top:14px; max-width:360px; margin-left:auto; font-size:13.5px; }}
  .totals div {{ display:flex; justify-content:space-between; padding:4px 0; }}
  .totals .grand {{ font-size:18px; font-weight:800; border-top:2px solid #0f172a; margin-top:6px; padding-top:8px; }}
  .sig {{ display:grid; grid-template-columns:1fr 1fr; gap:24px; margin-top:14px; font-size:13px; }}
  .sig-box {{ border:1px dashed #cbd5e1; border-radius:8px; padding:14px; min-height:76px; }}
  @media print {{ body {{ background:#fff; padding:0; }} .card {{ box-shadow:none; break-inside:avoid; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>商业合作提案与工作说明书（SOW）</h1>
    <div class="meta">提案编号：<code>{html.escape(prop['proposal_code'])}</code> · 客户：<b>{html.escape(prop['client_name'])}</b> · 承制方：{html.escape(prop['studio_name'])} · 有效期至：{html.escape(prop['valid_until'])}</div>
    <div class="meta" style="margin-top:4px;">合作主题：{html.escape(prop['campaign_title'])} · 预计总曝光目标：{prop['est_total_views']:,} 播放</div>
    {loyalty_banner}
  </div>
  <div class="card">
    <h2>1. 报价明细与交付清单（{html.escape(cur)}）</h2>
    <table>
      <thead><tr><th>服务项目与交付标准</th><th>数量</th><th>单期刊例价</th><th>小计</th></tr></thead>
      <tbody>{"".join(item_rows)}</tbody>
    </table>
    <div class="totals">
      <div><span>服务原价小计</span><span>{html.escape(cur)} {fin['gross_subtotal']:,.2f}</span></div>
      <div><span>商务折扣 ({fin['discount_pct']}%)</span><span>-{html.escape(cur)} {fin['discount_amount']:,.2f}</span></div>
      <div><span>折后未税合计</span><span>{html.escape(cur)} {fin['net_subtotal']:,.2f}</span></div>
      <div><span>税费 ({fin['tax_rate_pct']}%)</span><span>{html.escape(cur)} {fin['tax_amount']:,.2f}</span></div>
      <div class="grand"><span>含税总报价</span><span>{html.escape(cur)} {fin['grand_total']:,.2f}</span></div>
      <div class="meta"><span>首款 50% 定金</span><span>{html.escape(cur)} {fin['deposit_amount']:,.2f}</span></div>
      <div class="meta"><span>尾款 50%（V23 验收后）</span><span>{html.escape(cur)} {fin['balance_amount']:,.2f}</span></div>
    </div>
  </div>
  <div class="card">
    <h2>2. 排期里程碑与付款条件</h2>
    <table>
      <thead><tr><th>阶段</th><th>预计日期</th><th>核心交付与签收节点</th></tr></thead>
      <tbody>{ms_rows}</tbody>
    </table>
    <p class="meta" style="margin-top:10px;">付款条款：{html.escape(prop['payment_terms'])}</p>
  </div>
  <div class="card">
    <h2>3. 双方确认签收栏</h2>
    <div class="sig">
      <div class="sig-box"><b>甲方（客户）：</b>{html.escape(prop['client_name'])}<br><br>授权签字 / 盖章：__________________　日期：__________</div>
      <div class="sig-box"><b>乙方（工作室）：</b>{html.escape(prop['studio_name'])}<br><br>授权签字 / 盖章：__________________　日期：__________</div>
    </div>
  </div>
</div>
</body>
</html>
"""


def build_sponsor_proposal(
    artifacts_root: str | Path,
    *,
    client_name: str,
    campaign_title: str = "定制商业内容合作项目",
    tier: str = "tier3_flagship_dual",
    addons: Sequence[str] | None = None,
    episodes: int = 1,
    discount_pct: float = 0.0,
    tax_rate_pct: float = 6.0,
    currency: str = "CNY",
    base_ecpm: float | None = None,
    start_date: str | None = None,
    valid_days: int = 14,
    studio_name: str = "Muse Creator Studio",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a tailored commercial sponsorship proposal & SOW anchored in live studio telemetry."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")
    cname = str(client_name or "").strip()
    if not cname:
        raise ValueError("client_name is required")

    tier_key = _TIER_ALIASES.get(str(tier or "tier3").strip().lower())
    if not tier_key:
        raise ValueError(f"Unsupported tier: {tier}. Use tier1..tier4.")

    qty = max(1, int(episodes))
    disc = max(0.0, min(50.0, float(discount_pct)))
    tax = max(0.0, min(30.0, float(tax_rate_pct)))

    ratecard = build_media_ratecard(
        root,
        studio_name=studio_name,
        currency=currency,
        base_ecpm=base_ecpm,
        valid_days=valid_days,
        output_dir=None,
    )
    crm = build_client_crm(root, client_filter=cname, output_dir=None)
    matched_client = next((c for c in crm["clients"] if c["client_name"].lower() == cname.lower()), None)
    if matched_client is None and crm["clients"]:
        matched_client = crm["clients"][0]

    pkg = next(p for p in ratecard["packages"] if p["tier_id"] == tier_key)
    addon_map = {a["addon_id"]: a for a in ratecard["addons"]}
    selected_addons: list[dict[str, Any]] = []
    for raw_aid in addons or []:
        aid = str(raw_aid).strip()
        if not aid:
            continue
        if aid not in addon_map:
            raise ValueError(f"Unknown addon_id: {aid}. Valid: {sorted(addon_map.keys())}")
        a = dict(addon_map[aid])
        a["line_total"] = round(float(a["price"]) * qty, 2)
        selected_addons.append(a)

    pkg_sub = round(float(pkg["list_price"]) * qty, 2)
    addons_sub = round(sum(float(a["line_total"]) for a in selected_addons), 2)
    gross = round(pkg_sub + addons_sub, 2)
    disc_amt = round(gross * (disc / 100.0), 2)
    net = round(gross - disc_amt, 2)
    tax_amt = round(net * (tax / 100.0), 2)
    grand = round(net + tax_amt, 2)
    deposit = round(grand * 0.5, 2)
    balance = round(grand - deposit, 2)

    if start_date:
        start_d = date.fromisoformat(str(start_date).strip()[:10])
    else:
        start_d = datetime.now(timezone.utc).date() + timedelta(days=3)

    milestones = [
        {"phase": "M1 · 签约立项与脚本文案定稿", "target_date": start_d.isoformat(), "deliverable": "确认品牌术语词典、四平台合规文案包与分镜脚本（首款 50% 到账启动）。"},
        {"phase": "M2 · 成片初剪与离线审片批注", "target_date": (start_d + timedelta(days=3)).isoformat(), "deliverable": "交付 V21 离线审片包（SMPTE 时间码 + SRT 字幕），汇总客户批注并出 V29 改稿对比单。"},
        {"phase": "M3 · 终版交付与防篡改签收", "target_date": (start_d + timedelta(days=5)).isoformat(), "deliverable": "通过 V22 发布总闸门与 V26 清权，交付 V27 离线客户门户与 V23 SHA-256 验收证书。"},
        {"phase": "M4 · 线上发布与商单结案对账", "target_date": (start_d + timedelta(days=7)).isoformat(), "deliverable": "登记 V24 多平台发布回执并出具 V25 验收结算单，7 个工作日内结清 50% 尾款。"},
    ]

    now_utc = datetime.now(timezone.utc)
    slug = _slugify(cname)
    prop_code = f"PROP-{now_utc.strftime('%Y%m%d')}-{slug.upper()[:14]}"
    valid_until = (now_utc + timedelta(days=max(1, int(valid_days)))).date().isoformat()

    proposal: dict[str, Any] = {
        "schema": "muse_sponsor_proposal_v32",
        "generated_at": now_utc.isoformat(),
        "proposal_code": prop_code,
        "valid_until": valid_until,
        "studio_name": ratecard["studio_name"],
        "client_name": cname,
        "campaign_title": str(campaign_title or "定制商业内容合作项目").strip(),
        "currency": ratecard["currency"],
        "episodes": qty,
        "est_total_views": int(pkg["est_views_target"]) * qty,
        "pricing_basis": ratecard["pricing_basis"],
        "selected_package": pkg,
        "selected_addons": selected_addons,
        "financials": {
            "package_subtotal": pkg_sub,
            "addons_subtotal": addons_sub,
            "gross_subtotal": gross,
            "discount_pct": disc,
            "discount_amount": disc_amt,
            "net_subtotal": net,
            "tax_rate_pct": tax,
            "tax_amount": tax_amt,
            "grand_total": grand,
            "deposit_amount": deposit,
            "balance_amount": balance,
        },
        "client_history": {
            "returning_client": matched_client is not None,
            "client_tier": matched_client["client_tier"] if matched_client else "NEW",
            "prior_projects": matched_client["projects_count"] if matched_client else 0,
            "prior_views": matched_client["total_views"] if matched_client else 0,
        },
        "milestones": milestones,
        "payment_terms": "签约后 3 个工作日内支付 50% 启动定金；终版通过 V23 交付证书验收并上线回执绑定后 7 个工作日内支付 50% 尾款。",
        "sla_commitments": ratecard["sla_commitments"],
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "SPONSOR_PROPOSAL.html"
        html_path.write_text(_render_proposal_html(proposal), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            f"# 商业合作提案与工作说明书：{prop_code}",
            "",
            f"- **客户**：{cname}｜**主题**：{proposal['campaign_title']}｜**有效期至**：{valid_until}",
            f"- **套餐**：{pkg['name']} × {qty} 期｜**加项**：{len(selected_addons)} 项",
            f"- **含税总报价**：**{ratecard['currency']} {grand:,.2f}**（原价 {gross:,.2f}，折扣 -{disc_amt:,.2f}，税费 {tax_amt:,.2f}）",
            f"- **付款拆分**：定金 50%（{deposit:,.2f}）/ 验收尾款 50%（{balance:,.2f}）",
            "",
            "## 里程碑排期",
            "",
            *[f"- **{m['phase']}**（{m['target_date']}）：{m['deliverable']}" for m in milestones],
        ]
        md_path = out / "SPONSOR_PROPOSAL.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        proposal["output_dir"] = str(out)
        proposal["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "sponsor_proposal.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "sponsor_proposal.json"
        json_path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return proposal


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse proposal",
        description="Generate a tailored printable Client Commercial Proposal & Statement of Work (SOW).",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--client", required=True, help="Client / sponsor name")
    parser.add_argument("--title", default="定制商业内容合作项目", help="Campaign title")
    parser.add_argument("--tier", default="tier3_flagship_dual", help="Package tier (tier1..tier4)")
    parser.add_argument("--addons", default="", help="Comma-separated addon IDs (e.g. multilingual_pack,rush_48h)")
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--discount", type=float, default=0.0, help="Discount percentage (0-50)")
    parser.add_argument("--tax-rate", type=float, default=6.0, help="Tax rate percentage (0-30)")
    parser.add_argument("--currency", default="CNY")
    parser.add_argument("--base-ecpm", type=float, default=None)
    parser.add_argument("--start-date", default=None, help="ISO start date (YYYY-MM-DD)")
    parser.add_argument("--valid-days", type=int, default=14)
    parser.add_argument("--studio-name", default="Muse Creator Studio")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    addon_list = [x.strip() for x in str(args.addons or "").split(",") if x.strip()]
    out_dir = (
        args.output_dir
        if args.output_dir is not None
        else (Path(args.artifacts_root) / "studio_proposals" / f"prop_{_slugify(args.client)}")
    )
    res = build_sponsor_proposal(
        args.artifacts_root,
        client_name=args.client,
        campaign_title=args.title,
        tier=args.tier,
        addons=addon_list,
        episodes=args.episodes,
        discount_pct=args.discount,
        tax_rate_pct=args.tax_rate,
        currency=args.currency,
        base_ecpm=args.base_ecpm,
        start_date=args.start_date,
        valid_days=args.valid_days,
        studio_name=args.studio_name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
