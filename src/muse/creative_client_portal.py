"""One-Stop Offline Client Handover Portal (`muse client-portal`).

Unifies all client-facing handover deliverables for a project (media preview, review player,
V22 release gate, V23 tamper-proof certificate, V24 publish receipts, V25 commercial settlement,
and V26 rights & AI-disclosure clearance) into a single zero-CDN relative-linked executive portal:
  - `CLIENT_HANDOVER_PORTAL.html`
  - `CLIENT_HANDOVER_PORTAL.md`
  - `client_portal_manifest.json`
  - `SHA256SUMS.txt`
"""
from __future__ import annotations

import argparse
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_load_json(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_client_portal._safe_load_json", exc)
        return None


def _rel_href(target: Path, out_root: Path) -> str:
    return os.path.relpath(str(target.resolve()), str(out_root.resolve())).replace("\\", "/")


def _find_optional(src: Path, explicit: str | Path | None, default_rel: str) -> Path | None:
    if explicit is not None:
        p = Path(explicit).resolve()
        return p if p.is_file() else None
    cand = (src / default_rel).resolve()
    return cand if cand.is_file() else None


def _render_portal_html(portal: dict[str, Any]) -> str:
    s = portal["summary"]
    cards_html = []
    for p in portal["pillars"]:
        st = p["status"]
        cls = "ok" if st == "ready" else ("warn" if st == "partial" else "off")
        lbl = "已就绪" if st == "ready" else ("待补全" if st == "partial" else "未生成")
        links = []
        for lnk in p["links"]:
            links.append(
                f"<a class='btn' href='{html.escape(lnk['href'])}' target='_blank'>{html.escape(lnk['label'])}</a>"
            )
        link_block = f"<div class='links'>{''.join(links)}</div>" if links else ""
        cards_html.append(
            "<div class='card'>"
            f"<div class='chead'><h3>{html.escape(p['title'])}</h3><span class='pill {cls}'>{lbl}</span></div>"
            f"<div class='metric'>{html.escape(p['headline'])}</div>"
            f"<div class='sub'>{html.escape(p['detail'])}</div>"
            f"{link_block}"
            "</div>"
        )
    fp_text = html.escape(str(s.get("certificate_root_fingerprint") or "尚未签发 V23 交付根指纹"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 客户一站式交付门户 - {html.escape(portal['project_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1180px; margin:0 auto; }}
.hero {{ border:2px solid var(--gold); border-radius:16px; padding:22px; background:var(--card); margin-bottom:18px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:5px; line-height:1.6; }}
.bar {{ height:9px; background:#1c2436; border-radius:99px; overflow:hidden; margin-top:12px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
.fp {{ margin-top:12px; padding:9px 12px; background:#0d121c; border:1px solid var(--line); border-radius:9px; font-size:12px; word-break:break-all; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:14px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; display:flex; flex-direction:column; justify-content:space-between; }}
.chead {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
.chead h3 {{ margin:0; font-size:16px; color:var(--gold); }}
.metric {{ font-size:18px; font-weight:800; color:var(--text); margin-top:8px; }}
.links {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:12px; }}
.btn {{ display:inline-block; padding:5px 11px; border-radius:7px; background:var(--gold); color:#11141c; font-size:12px; font-weight:700; text-decoration:none; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.off {{ background:rgba(149,163,184,.15); color:var(--muted); }}
@media print {{
  body {{ background:#fff; color:#111; padding:0; }}
  .hero, .card, .fp {{ background:#fff; color:#111; border-color:#bbb; }}
  h1, .chead h3 {{ color:#111; }}
}}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
    <h1>Muse 客户一站式交付门户：{html.escape(portal['topic'])}</h1>
    <span class="pill {'ok' if s['completeness_score'] >= 80 else 'warn'}">交付完整度 {s['completeness_score']}/100 ({s['pillars_ready']}/{s['pillars_total']} 模块就绪)</span>
  </div>
  <div class="sub">客户方：{html.escape(portal['client'])} · 执行方：{html.escape(portal['issuer'])} · 项目目录：{html.escape(portal['project_name'])} · 生成时间 (UTC)：{html.escape(portal['generated_at'])}</div>
  <div class="bar"><i style="width:{s['completeness_score']}%"></i></div>
  <div class="fp">V23 防篡改规范根指纹 (SHA-256)：<code>{fp_text}</code></div>
</div>
<div class="grid">{''.join(cards_html)}</div>
</div>
</body>
</html>
"""


def build_client_handover_portal(
    delivery_dir: str | Path,
    *,
    client: str = "Client Partner",
    issuer: str = "Muse Creator Studio",
    cert_path: str | Path | None = None,
    ledger_path: str | Path | None = None,
    settlement_path: str | Path | None = None,
    rights_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Assemble a single-page offline client handover portal linking all project deliverables."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "client_portal")
    out_root.mkdir(parents=True, exist_ok=True)

    pack = _safe_load_json(src / "creative_pack.json") or {}
    topic = str(pack.get("topic") or src.name)

    pillars: list[dict[str, Any]] = []

    # Pillar 1: Media, Preview & Review Player
    media_links: list[dict[str, str]] = []
    for rel, label in (
        ("studio_preview.html", "离线看板预览"),
        ("omni_hub/OMNI_HUB.html", "全渠道交付中心"),
        ("review_pack/REVIEW_PLAYER.html", "离线审片播放器"),
        ("channel_matrix/CHANNEL_MATRIX_HUB.html", "多频道矩阵对比"),
    ):
        fp = src / rel
        if fp.is_file():
            media_links.append({"label": label, "href": _rel_href(fp, out_root)})
    mp4s = [p for p in sorted(src.rglob("*.mp4")) if "client_portal" not in p.parts]
    if mp4s:
        media_links.append({"label": f"主成片 ({mp4s[0].name})", "href": _rel_href(mp4s[0], out_root)})
    has_media = bool(media_links)
    pillars.append(
        {
            "pillar_id": "media_preview",
            "title": "一、成片素材与离线审片预览",
            "status": "ready" if has_media else "missing",
            "headline": f"{len(mp4s)} 个成片文件 · {len(media_links)} 个直达入口" if has_media else "尚未发现预览看板或成片",
            "detail": "包含离线 HTML 看板、审片播放器与双画幅渲染成片，断网可直接验收。",
            "links": media_links[:5],
        }
    )

    # Pillar 2: V22 Release Gate & Checklist
    gate_json = _find_optional(src, None, "release_gate/release_gate.json")
    gate_obj = _safe_load_json(gate_json)
    gate_links: list[dict[str, str]] = []
    if gate_json and (gate_json.parent / "RELEASE_GATE_REPORT.html").is_file():
        gate_links.append({"label": "发布前总闸门报告", "href": _rel_href(gate_json.parent / "RELEASE_GATE_REPORT.html", out_root)})
    chk_html = src / "publish_checklist" / "PUBLISH_CHECKLIST.html"
    if chk_html.is_file():
        gate_links.append({"label": "发布勾选清单", "href": _rel_href(chk_html, out_root)})
    pillars.append(
        {
            "pillar_id": "release_gate",
            "title": "二、发布前 6 项质量门禁 (V22)",
            "status": "ready" if gate_obj and gate_obj.get("verdict") == "GO" else ("partial" if gate_obj else "missing"),
            "headline": (
                f"{gate_obj.get('verdict')} · {gate_obj.get('readiness_score')}/100"
                if gate_obj
                else "未执行 muse gate 体检"
            ),
            "detail": "涵盖 SHA-256 完整性、四平台文案合规、术语防线、-14 LUFS 响度与审片阻断清零。",
            "links": gate_links,
        }
    )

    # Pillar 3: V23 Tamper-Proof Delivery Certificate
    cert_json = _find_optional(src, cert_path, "delivery_certificate/delivery_certificate.json")
    cert_obj = _safe_load_json(cert_json)
    cert_links: list[dict[str, str]] = []
    if cert_json and (cert_json.parent / "DELIVERY_CERTIFICATE.html").is_file():
        cert_links.append({"label": "打开防篡改验收证书", "href": _rel_href(cert_json.parent / "DELIVERY_CERTIFICATE.html", out_root)})
    cert_fp = cert_obj.get("root_fingerprint_sha256") if cert_obj else None
    pillars.append(
        {
            "pillar_id": "delivery_certificate",
            "title": "三、防篡改指纹验收证书 (V23)",
            "status": "ready" if cert_obj else "missing",
            "headline": (
                f"{cert_obj.get('files_count')} 文件 ({cert_obj.get('total_mb')} MB) · {cert_obj.get('signing_mode')}"
                if cert_obj
                else "未签发防篡改证书"
            ),
            "detail": f"项目代号 {cert_obj.get('project_code')}，支持任意单字节篡改离线复验。" if cert_obj else "建议执行 muse sign issue 留存交付基线。",
            "links": cert_links,
        }
    )

    # Pillar 4: V26 Commercial Rights & AI Disclosure
    rights_json = _find_optional(src, rights_path, "rights_clearance/rights_clearance.json")
    rights_obj = _safe_load_json(rights_json)
    rights_links: list[dict[str, str]] = []
    if rights_json and (rights_json.parent / "RIGHTS_CLEARANCE_PACK.html").is_file():
        rights_links.append({"label": "打开版权清权清单", "href": _rel_href(rights_json.parent / "RIGHTS_CLEARANCE_PACK.html", out_root)})
    r_status = rights_obj.get("clearance_status") if rights_obj else None
    pillars.append(
        {
            "pillar_id": "rights_clearance",
            "title": "四、商用版权与 AI 合规清单 (V26)",
            "status": "ready" if r_status in {"CLEARED_FOR_COMMERCIAL", "CLEARED_WITH_DISCLOSURE"} else ("partial" if rights_obj else "missing"),
            "headline": str(r_status or "未执行版权清权审计"),
            "detail": (
                f"已审计 {rights_obj['summary']['total_assets']} 类资产，清权 {rights_obj['summary']['cleared_assets']} 项。"
                if rights_obj
                else "建议执行 muse rights audit 生成商用授权与平台披露话术。"
            ),
            "links": rights_links,
        }
    )

    # Pillar 5: V24 Multi-Platform Publish Receipts
    ledger_json = _find_optional(src, ledger_path, "publish_receipts/publish_receipts.json")
    ledger_obj = _safe_load_json(ledger_json)
    ledger_links: list[dict[str, str]] = []
    if ledger_json and (ledger_json.parent / "PUBLISH_RECEIPT_LEDGER.html").is_file():
        ledger_links.append({"label": "打开发布回执账本", "href": _rel_href(ledger_json.parent / "PUBLISH_RECEIPT_LEDGER.html", out_root)})
    ltot = (ledger_obj.get("totals") or {}) if ledger_obj else {}
    pillars.append(
        {
            "pillar_id": "publish_receipts",
            "title": "五、多平台发布回执账本 (V24)",
            "status": "ready" if ltot.get("receipt_count", 0) > 0 else "missing",
            "headline": (
                f"{ltot['receipt_count']} 条回执 · 核验播放 {ltot.get('total_views', 0):,} · 证书率 {ltot.get('certified_rate_pct', 0)}%"
                if ltot.get("receipt_count", 0) > 0
                else "尚未登记发布回执"
            ),
            "detail": "记录各平台公开链接、播放/互动指标并与 V23 证书根指纹双向绑定。",
            "links": ledger_links,
        }
    )

    # Pillar 6: V25 Sponsor Commercial Settlement
    sp_json = _find_optional(src, settlement_path, "sponsor_settlement/sponsor_settlement.json")
    sp_obj = _safe_load_json(sp_json)
    sp_links: list[dict[str, str]] = []
    if sp_json and (sp_json.parent / "SPONSOR_SETTLEMENT.html").is_file():
        sp_links.append({"label": "打开商单验收结算单", "href": _rel_href(sp_json.parent / "SPONSOR_SETTLEMENT.html", out_root)})
    sp_fin = (sp_obj.get("financials") or {}) if sp_obj else {}
    sp_status = sp_obj.get("settlement_status") if sp_obj else None
    pillars.append(
        {
            "pillar_id": "sponsor_settlement",
            "title": "六、商单验收与财务结算单 (V25)",
            "status": "ready" if sp_status == "READY_FOR_INVOICE" else ("partial" if sp_obj else "missing"),
            "headline": (
                f"{sp_fin.get('currency')} {sp_fin.get('grand_total', 0):,.2f} · {sp_status}"
                if sp_obj
                else "未生成商单结算单"
            ),
            "detail": f"单号 {sp_obj.get('statement_id')} · 品牌方 {sp_obj.get('sponsor_name')}。" if sp_obj else "非商单项目可留空，商单项目执行 muse sponsor settle 生成。",
            "links": sp_links,
        }
    )

    ready_cnt = sum(1 for p in pillars if p["status"] == "ready")
    partial_cnt = sum(1 for p in pillars if p["status"] == "partial")
    score = round(((ready_cnt + 0.5 * partial_cnt) / len(pillars)) * 100.0, 1)

    portal: dict[str, Any] = {
        "schema": "muse_client_portal_v27",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "project_name": src.name,
        "topic": topic,
        "client": str(client or (sp_obj.get("sponsor_name") if sp_obj else "Client Partner")).strip(),
        "issuer": str(issuer or "Muse Creator Studio").strip(),
        "summary": {
            "pillars_total": len(pillars),
            "pillars_ready": ready_cnt,
            "pillars_partial": partial_cnt,
            "completeness_score": score,
            "certificate_root_fingerprint": cert_fp,
        },
        "pillars": pillars,
    }

    checksum_lines: list[str] = []
    html_path = out_root / "CLIENT_HANDOVER_PORTAL.html"
    html_path.write_text(_render_portal_html(portal), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 客户一站式交付门户：{topic}",
        "",
        f"- **客户方**：{portal['client']}｜**执行方**：{portal['issuer']}｜**完整度**：**{score}/100**（{ready_cnt}/{len(pillars)} 模块就绪）",
        f"- **V23 规范根指纹**：`{cert_fp or '未签发'}`",
        "",
        "| 交付模块 | 状态 | 摘要 |",
        "| --- | --- | --- |",
    ]
    for p in pillars:
        md_lines.append(f"| {p['title']} | `{p['status']}` | {p['headline']} |")
    md_path = out_root / "CLIENT_HANDOVER_PORTAL.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    portal["output_dir"] = str(out_root)
    portal["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "client_portal_manifest.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "client_portal_manifest.json"
    json_path.write_text(json.dumps(portal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return portal


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse client-portal",
        description="Build a one-stop offline client handover portal linking all project deliverables.",
    )
    parser.add_argument("delivery_dir", help="Target delivery folder")
    parser.add_argument("--client", default="Client Partner", help="Client or brand partner name")
    parser.add_argument("--issuer", default="Muse Creator Studio", help="Issuing studio name")
    parser.add_argument("--cert", default=None, help="Optional explicit delivery_certificate.json path")
    parser.add_argument("--ledger", default=None, help="Optional explicit publish_receipts.json path")
    parser.add_argument("--settlement", default=None, help="Optional explicit sponsor_settlement.json path")
    parser.add_argument("--rights", default=None, help="Optional explicit rights_clearance.json path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <delivery_dir>/client_portal)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = build_client_handover_portal(
        args.delivery_dir,
        client=args.client,
        issuer=args.issuer,
        cert_path=args.cert,
        ledger_path=args.ledger,
        settlement_path=args.settlement,
        rights_path=args.rights,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
