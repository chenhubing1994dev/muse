"""Data-Driven Media Kit & Commercial Rate Card Generator (`muse ratecard`).

Calibrates commercial sponsorship tiers from real studio performance telemetry:
  - V24/V25 Publish receipts & ROI (`build_studio_roi_report`)
  - V26 Historical commercial revenue & eCPM (`build_studio_revenue_ledger`)
  - V30 Client portfolio & VIP account count (`build_client_crm`)
  - V23 Studio-wide Release Gate quality benchmark (`audit_all_deliveries`)

Generates a client-ready, printable 4-tier Media Rate Card with optional add-ons,
SLA commitments, and SHA-256 manifest: `MEDIA_RATECARD.html`, `MEDIA_RATECARD.md`,
`media_ratecard.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_client_crm import build_client_crm
from muse.creative_revenue_ledger import build_studio_revenue_ledger
from muse.creative_studio_audit_all import audit_all_deliveries
from muse.creative_studio_roi import build_studio_roi_report
from muse.hashing import sha256_file as _sha256_file

_DEFAULT_ECPM = {"CNY": 160.0, "USD": 35.0, "HKD": 180.0, "EUR": 32.0}
_MIN_FLAGSHIP_FEE = {"CNY": 4800.0, "USD": 900.0, "HKD": 5200.0, "EUR": 850.0}


def _round_rate(amount: float, currency: str) -> float:
    step = 100.0 if currency in {"CNY", "HKD", "JPY"} else 25.0
    return max(step, round(amount / step) * step)


def _render_ratecard_html(card: dict[str, Any]) -> str:
    cur = card["currency"]
    bm = card["benchmarks"]
    pkg_cards = []
    for pkg in card["packages"]:
        rec_cls = " rec" if pkg["recommended"] else ""
        rec_badge = "<span class='badge rec-b'>推荐主推</span>" if pkg["recommended"] else ""
        delivs = "".join(f"<li>{html.escape(item)}</li>" for item in pkg["deliverables"])
        pkg_cards.append(
            f"<div class='pkg{rec_cls}'>"
            f"<div class='pkg-head'><b>{html.escape(pkg['name'])}</b> {rec_badge}</div>"
            f"<div class='price'>{html.escape(cur)} {pkg['list_price']:,.0f}</div>"
            f"<div class='meta'>参考周期：{html.escape(pkg['turnaround'])} · 保底目标：{pkg['est_views_target']:,} 播放</div>"
            f"<ul>{delivs}</ul>"
            "</div>"
        )

    addon_rows = []
    for a in card["addons"]:
        addon_rows.append(
            "<tr>"
            f"<td><b>{html.escape(a['name'])}</b></td>"
            f"<td>{html.escape(cur)} {a['price']:,.0f}</td>"
            f"<td>{html.escape(a['note'])}</td>"
            "</tr>"
        )

    sla_items = "".join(f"<li>{html.escape(s)}</li>" for s in card["sla_commitments"])

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(card['studio_name'])} — 媒体刊例与商单报价单</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1100px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:22px 26px; margin-bottom:18px; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  h2 {{ margin:0 0 12px; font-size:16px; color:#0f172a; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  .pkgs {{ display:grid; grid-template-columns:repeat(2,1fr); gap:14px; }}
  .pkg {{ border:1px solid #e2e8f0; border-radius:12px; padding:16px 18px; background:#fff; }}
  .pkg.rec {{ border:2px solid #b45309; background:#fffbeb; }}
  .pkg-head {{ display:flex; justify-content:space-between; align-items:center; font-size:15px; }}
  .price {{ font-size:26px; font-weight:800; color:#0f172a; margin:8px 0 4px; }}
  .pkg ul {{ margin:10px 0 0; padding-left:18px; font-size:13px; line-height:1.65; color:#334155; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .rec-b {{ background:#fef3c7; color:#92400e; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; }}
  th {{ background:#f8fafc; color:#475569; }}
  @media print {{ body {{ background:#fff; padding:0; }} .card {{ box-shadow:none; break-inside:avoid; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>{html.escape(card['studio_name'])} · 官方媒体刊例与商单报价单</h1>
    <div class="meta">报价币种：{html.escape(cur)} · 定价锚点 eCPM：{cur} {card['pricing_basis']['effective_ecpm']:,.2f}（来源：{html.escape(card['pricing_basis']['ecpm_source'])}）· 有效期至：{html.escape(card['valid_until'])}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">单条均播 / 累计触达</div><div class="val">{bm['avg_views_per_receipt']:,} / {bm['total_views']:,}</div></div>
      <div class="kpi"><div class="lbl">跨期平均互动率</div><div class="val">{bm['avg_engagement_rate_pct']}%</div></div>
      <div class="kpi"><div class="lbl">交付闸门均分 / 胜出平台</div><div class="val">{bm['avg_readiness_score']}/100 · {html.escape(bm['top_platform'])}</div></div>
      <div class="kpi"><div class="lbl">已服务归档客户</div><div class="val">{bm['clients_count']} 家（VIP {bm['vip_clients_count']}）</div></div>
    </div>
  </div>
  <div class="card">
    <h2>1. 商业合作阶梯套餐</h2>
    <div class="pkgs">{"".join(pkg_cards)}</div>
  </div>
  <div class="card">
    <h2>2. 可选增值服务与权益加项</h2>
    <table>
      <thead><tr><th>加项名称</th><th>参考报价</th><th>交付说明</th></tr></thead>
      <tbody>{"".join(addon_rows)}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>3. 交付质量与合规 SLA 承诺</h2>
    <ul style="margin:6px 0 0;padding-left:18px;font-size:13px;line-height:1.7;">{sla_items}</ul>
  </div>
</div>
</body>
</html>
"""


def build_media_ratecard(
    artifacts_root: str | Path,
    *,
    studio_name: str = "Muse Creator Studio",
    currency: str = "CNY",
    base_ecpm: float | None = None,
    valid_days: int = 30,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a data-calibrated offline commercial media kit & rate card."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    cur = str(currency or "CNY").strip().upper()
    roi = build_studio_roi_report(root, output_dir=None)
    rev = build_studio_revenue_ledger(root, output_dir=None)
    crm = build_client_crm(root, output_dir=None)
    readiness = audit_all_deliveries(
        root,
        glossary_path=root / "studio_memory" / "brand_glossary.json",
        output_dir=None,
    )

    roi_s = roi["summary"]
    receipts_n = int(roi_s.get("receipts_count") or 0)
    total_views = int(roi_s.get("total_views") or 0)
    avg_views = int(round(total_views / receipts_n)) if receipts_n > 0 else 15000
    avg_eng = float(roi_s.get("avg_engagement_rate_pct") or 0.0)
    top_platform = str(roi_s.get("top_platform") or "bilibili")
    top_style = str(roi_s.get("top_style") or "editorial")

    # Determine eCPM calibration basis
    ecpm_source = "studio_default"
    cal_ecpm = _DEFAULT_ECPM.get(cur, 120.0)
    if base_ecpm is not None and float(base_ecpm) > 0:
        cal_ecpm = round(float(base_ecpm), 2)
        ecpm_source = "manual_override"
    else:
        cur_row = (rev.get("by_currency") or {}).get(cur)
        if isinstance(cur_row, dict) and cur_row.get("effective_ecpm"):
            hist_ecpm = float(cur_row["effective_ecpm"])
            if hist_ecpm > 0:
                cal_ecpm = round(hist_ecpm, 2)
                ecpm_source = f"historical_settlements_{cur}"

    # Calibrate flagship dual-aspect fee from (avg_views / 1000) * cal_ecpm with quality multiplier
    avg_gate = float(readiness.get("avg_readiness_score") or 85.0)
    quality_mult = 1.08 if avg_gate >= 90.0 else (1.0 if avg_gate >= 75.0 else 0.92)
    raw_flagship = max(_MIN_FLAGSHIP_FEE.get(cur, 3000.0), (avg_views / 1000.0) * cal_ecpm * quality_mult)
    flagship_price = _round_rate(raw_flagship, cur)

    packages = [
        {
            "tier_id": "tier1_carousel_copy",
            "name": "Tier 1 · 图文滑卡与多平台文案植入",
            "recommended": False,
            "list_price": _round_rate(flagship_price * 0.45, cur),
            "turnaround": "2–3 个工作日",
            "est_views_target": max(5000, int(round(avg_views * 0.45 / 500) * 500)),
            "deliverables": [
                "小红书/社区 6–8 页图文滑卡 + 四平台合规文案包",
                "品牌术语词典 0 误差校对 + 1 轮客户修改",
                "附 V26 商用版权清权说明与上线回执截图",
            ],
        },
        {
            "tier_id": "tier2_vertical_short",
            "name": "Tier 2 · 竖屏高光短视频定制（9:16）",
            "recommended": False,
            "list_price": _round_rate(flagship_price * 0.85, cur),
            "turnaround": "3–5 个工作日",
            "est_views_target": max(10000, int(round(avg_views * 0.85 / 1000) * 1000)),
            "deliverables": [
                "45–60s 竖屏精剪成片 + -14 LUFS 广播级人声母带",
                "双版本 A/B 高转化封面 + 精准时间轴烧录字幕",
                "附 V22 发布闸门报告 + V23 SHA-256 防篡改验收证书",
            ],
        },
        {
            "tier_id": "tier3_flagship_dual",
            "name": "Tier 3 · 横竖双画幅深度评测定制（主推）",
            "recommended": True,
            "list_price": flagship_price,
            "turnaround": "5–7 个工作日",
            "est_views_target": max(15000, int(round(avg_views / 1000) * 1000)),
            "deliverables": [
                "16:9 横屏主成片 + 9:16 竖屏重构版 + 3 条高光切片",
                "离线客户审片批注包（SMPTE 时间码 + EDL）与改稿对比单",
                "完整 V27 离线客户交付门户 + V23 证书 + V25 商单验收结算单",
            ],
        },
        {
            "tier_id": "tier4_omnichannel_matrix",
            "name": "Tier 4 · 全渠道矩阵大满贯（视频 + 播客 + 长文）",
            "recommended": False,
            "list_price": _round_rate(flagship_price * 1.55, cur),
            "turnaround": "7–10 个工作日",
            "est_views_target": max(25000, int(round(avg_views * 1.5 / 1000) * 1000)),
            "deliverables": [
                "涵盖 Tier 3 全套成片 + 公众号/知乎深度长文 + 播客音频母带",
                "多频道差异化包装与错峰发布日历（.ics / CSV）",
                "V19 可验证便携 ZIP 归档包 + 发布后 14 天跨平台数据复盘",
            ],
        },
    ]

    addons = [
        {
            "addon_id": "multilingual_pack",
            "name": "多语言本地化衍生（粤语 / 普通话 / 英语）",
            "price": _round_rate(flagship_price * 0.25, cur),
            "note": "含字幕翻译、术语一致性校对与烧录版导出。",
        },
        {
            "addon_id": "commercial_buyout",
            "name": "素材全平台商业投放授权（含信息流二创）",
            "price": _round_rate(flagship_price * 0.35, cur),
            "note": "附 V26 中英双语版权清权与 AI 合成披露声明。",
        },
        {
            "addon_id": "rush_48h",
            "name": "48 小时加急排期通道",
            "price": _round_rate(flagship_price * 0.30, cur),
            "note": "优先占用本地渲染管线并开通专属夜间审片窗口。",
        },
        {
            "addon_id": "extra_revision",
            "name": "额外整版改稿轮次（含 V29 改稿验收对比单）",
            "price": _round_rate(flagship_price * 0.15, cur),
            "note": "超出合同含改稿次数后按轮次计费，提供逐项差异对比单。",
        },
    ]

    sla_commitments = [
        "每份商单交付前必须通过 Muse V22 发布前 6 项质量总闸门（含 -14 LUFS 响度、四平台标题上限与品牌术语词典 0 禁词校验）。",
        "交付同时签发 V23 规范 SHA-256 防篡改验收证书与 V26 商用版权及 AI 披露清权包，确保交付件可追溯、无版权争议。",
        "上线后 24 小时内登记 V24 多平台发布回执并绑定交付证书指纹；结算阶段自动输出 V25 对账单与播放 KPI 核验结果。",
        "支持交付后 30 天内通过 V19 便携归档包随时复验或补发客户离线交付门户。",
    ]

    now_utc = datetime.now(timezone.utc)
    valid_until = (now_utc + timedelta(days=max(1, int(valid_days)))).date().isoformat()
    card: dict[str, Any] = {
        "schema": "muse_media_ratecard_v31",
        "generated_at": now_utc.isoformat(),
        "valid_until": valid_until,
        "studio_name": str(studio_name or "Muse Creator Studio").strip(),
        "artifacts_root": str(root),
        "currency": cur,
        "pricing_basis": {
            "effective_ecpm": cal_ecpm,
            "ecpm_source": ecpm_source,
            "quality_multiplier": quality_mult,
            "flagship_anchor_price": flagship_price,
        },
        "benchmarks": {
            "receipts_count": receipts_n,
            "total_views": total_views,
            "avg_views_per_receipt": avg_views,
            "avg_engagement_rate_pct": avg_eng,
            "avg_roi_score": float(roi_s.get("avg_roi_score") or 0.0),
            "avg_readiness_score": round(avg_gate, 1),
            "top_platform": top_platform,
            "top_style": top_style,
            "clients_count": crm["summary"]["clients_count"],
            "vip_clients_count": crm["summary"]["vip_clients_count"],
        },
        "packages": packages,
        "addons": addons,
        "sla_commitments": sla_commitments,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "MEDIA_RATECARD.html"
        html_path.write_text(_render_ratecard_html(card), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            f"# {card['studio_name']} · 媒体刊例与商单报价单",
            "",
            f"- **报价币种**：`{cur}`｜**校准 eCPM**：{cur} {cal_ecpm:,.2f}（{ecpm_source}）｜**有效期至**：{valid_until}",
            f"- **历史实测基准**：均播 {avg_views:,}｜互动率 {avg_eng}%｜发布闸门均分 {round(avg_gate, 1)}/100｜胜出平台 `{top_platform}` / 风格 `{top_style}`",
            "",
            "## 阶梯合作套餐",
            "",
            "| 套餐 | 刊例价 | 周期 | 预估曝光 |",
            "| --- | ---: | --- | ---: |",
        ]
        for p in packages:
            md_lines.append(f"| {p['name']} | {cur} {p['list_price']:,.0f} | {p['turnaround']} | {p['est_views_target']:,} |")
        md_lines.extend(["", "## 可选加项", ""])
        for a in addons:
            md_lines.append(f"- **{a['name']}**：{cur} {a['price']:,.0f} — {a['note']}")
        md_path = out / "MEDIA_RATECARD.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        card["output_dir"] = str(out)
        card["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "media_ratecard.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "media_ratecard.json"
        json_path.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return card


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse ratecard",
        description="Generate a data-calibrated offline Media Kit & 4-tier Commercial Rate Card.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--studio-name", default="Muse Creator Studio")
    parser.add_argument("--currency", default="CNY", help="Quote currency (CNY / USD / HKD / EUR)")
    parser.add_argument("--base-ecpm", type=float, default=None, help="Optional manual eCPM anchor override")
    parser.add_argument("--valid-days", type=int, default=30, help="Quote validity window in days")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_ratecard)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = args.output_dir if args.output_dir is not None else (Path(args.artifacts_root) / "studio_ratecard")
    res = build_media_ratecard(
        args.artifacts_root,
        studio_name=args.studio_name,
        currency=args.currency,
        base_ecpm=args.base_ecpm,
        valid_days=args.valid_days,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
