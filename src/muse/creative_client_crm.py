"""Offline Client & Sponsor CRM Portfolio + Dossier Hub (`muse client-crm`).

Scans an artifacts workspace read-only across commercial settlements (V25),
delivery certificates (V23), client portals (V27), closeout manifests (V28),
publish receipts (V24), rights clearance (V26), and release gates (V22) to build
per-client/sponsor lifetime portfolios:
  - Total projects, multi-currency revenue (billed / ready / pending-hold)
  - Total views, engagement rate, average release gate readiness & certification rate
  - Preferred styles & platforms, account tier (VIP / ACTIVE / PROSPECT), account health

Exports `CLIENT_CRM_HUB.html`, per-client `dossiers/<slug>_dossier.html`,
`CLIENT_CRM_HUB.md`, `client_crm.json`, UTF-8-BOM `client_crm.csv`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_SKIP_DIRS = {
    "studio_backups",
    "studio_crm",
    "studio_watch",
    "studio_retention",
    "studio_cockpit",
    "studio_digest",
    "studio_revenue",
    "studio_roi",
    "studio_audit_all",
    "delivery_diff",
    "verified_archive",
    "__pycache__",
}
_GENERIC_CLIENT_NAMES = {"", "client partner", "muse studio", "muse creator studio"}


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_client_crm._safe_json", exc)
        return {}


def _slugify(name: str) -> str:
    raw = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "_", name.strip()).strip("_").lower()
    return raw[:48] or "client"


def _discover_projects(root: Path) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    for pack in sorted(root.rglob("creative_pack.json")):
        rel_parts = set(pack.relative_to(root).parts[:-1])
        if rel_parts & _SKIP_DIRS:
            continue
        if any(p.startswith(("backup_restore", "backup_e2e", "channel_production_")) for p in rel_parts):
            continue
        d = pack.parent.resolve()
        if d not in seen:
            seen.add(d)
            dirs.append(d)
    return dirs


def _extract_client_name(
    *,
    sponsor_doc: dict[str, Any],
    cert_doc: dict[str, Any],
    portal_doc: dict[str, Any],
    closeout_doc: dict[str, Any],
) -> str | None:
    candidates = [
        sponsor_doc.get("sponsor_name"),
        (sponsor_doc.get("contract") or {}).get("sponsor_name") if isinstance(sponsor_doc.get("contract"), dict) else None,
        cert_doc.get("client"),
        portal_doc.get("client"),
        closeout_doc.get("client"),
    ]
    cleaned = [str(c).strip() for c in candidates if c and str(c).strip()]
    for name in cleaned:
        if name.lower() not in _GENERIC_CLIENT_NAMES:
            return name
    return cleaned[0] if cleaned else None


def _render_dossier_html(client: dict[str, Any], generated_at: str) -> str:
    proj_rows = []
    for p in client["projects"]:
        rev_parts = [f"{cur} {amt:,.2f}" for cur, amt in sorted(p["revenue_by_currency"].items())]
        rev_txt = " / ".join(rev_parts) if rev_parts else "—"
        proj_rows.append(
            "<tr>"
            f"<td><code>{html.escape(p['rel_dir'])}</code><br><span class='meta'>{html.escape(p['topic'] or '未命名主题')}</span></td>"
            f"<td>{html.escape(p['style'] or '—')}</td>"
            f"<td>{html.escape(str(p['verdict'] or '—'))} ({p['readiness_score'] if p['readiness_score'] is not None else '—'})</td>"
            f"<td>{p['views']:,}</td>"
            f"<td>{html.escape(str(p['settlement_status'] or '非商单'))}</td>"
            f"<td>{html.escape(rev_txt)}</td>"
            "</tr>"
        )
    rev_summary = " · ".join(
        f"{cur} {vals['total']:,.2f}（可开票 {vals['ready']:,.2f}）"
        for cur, vals in sorted(client["revenue_by_currency"].items())
    ) or "暂无商单结算"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>客户合作复盘档案 — {html.escape(client['client_name'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1040px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:20px 24px; margin-bottom:18px; }}
  h1 {{ margin:0 0 6px; font-size:22px; }}
  .meta {{ color:#64748b; font-size:12.5px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:19px; font-weight:700; margin-top:4px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; vertical-align:top; }}
  th {{ background:#f8fafc; color:#475569; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; background:#e2e8f0; color:#334155; }}
  .ok {{ background:#dcfce7; color:#166534; }}
  .warn {{ background:#fef3c7; color:#92400e; }}
  a {{ color:#2563eb; text-decoration:none; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <div class="meta"><a href="../CLIENT_CRM_HUB.html">← 返回客户 CRM 总览</a> · 生成时间 (UTC)：{html.escape(generated_at)}</div>
    <h1>{html.escape(client['client_name'])} <span class="badge">{html.escape(client['client_tier'])}</span> <span class="badge {'ok' if client['account_health']=='HEALTHY' else 'warn'}">{html.escape(client['account_health'])}</span></h1>
    <div class="meta">累计商单营收：{html.escape(rev_summary)} · 偏好风格：{html.escape(', '.join(client['preferred_styles']) or '—')} · 主投平台：{html.escape(', '.join(client['preferred_platforms']) or '—')}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">合作交付项目</div><div class="val">{client['projects_count']}（{client['certified_projects_count']} 已签证书）</div></div>
      <div class="kpi"><div class="lbl">累计触达播放量</div><div class="val">{client['total_views']:,}</div></div>
      <div class="kpi"><div class="lbl">平均互动率</div><div class="val">{client['avg_engagement_rate_pct']}%</div></div>
      <div class="kpi"><div class="lbl">平均发布闸门分</div><div class="val">{client['avg_readiness_score']}/100</div></div>
    </div>
  </div>
  <div class="card">
    <h2>历史合作交付明细</h2>
    <table>
      <thead><tr><th>项目目录 / 主题</th><th>风格</th><th>发布闸门</th><th>播放量</th><th>结算状态</th><th>结算金额</th></tr></thead>
      <tbody>{"".join(proj_rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def _render_hub_html(crm: dict[str, Any]) -> str:
    s = crm["summary"]
    rows = []
    for c in crm["clients"]:
        rev_txt = " / ".join(
            f"{cur} {vals['total']:,.2f}" for cur, vals in sorted(c["revenue_by_currency"].items())
        ) or "—"
        href = html.escape(c.get("dossier_href") or "#")
        h_cls = "ok" if c["account_health"] == "HEALTHY" else "warn"
        rows.append(
            "<tr>"
            f"<td><a href='{href}'><b>{html.escape(c['client_name'])}</b></a></td>"
            f"<td><span class='badge'>{html.escape(c['client_tier'])}</span></td>"
            f"<td><span class='badge {h_cls}'>{html.escape(c['account_health'])}</span></td>"
            f"<td>{c['projects_count']} ({c['certified_projects_count']} 证)</td>"
            f"<td>{c['total_views']:,}</td>"
            f"<td>{c['avg_readiness_score']}/100</td>"
            f"<td>{html.escape(rev_txt)}</td>"
            "</tr>"
        )
    if not rows:
        rows.append("<tr><td colspan='7'>暂未发现带客户或赞助商记录的交付项目。</td></tr>")

    rev_totals = " · ".join(
        f"{cur} {vals['total']:,.2f}" for cur, vals in sorted(s["revenue_by_currency"].items())
    ) or "0.00"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse Studio 客户与赞助商 CRM 档案库</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1100px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:20px 24px; margin-bottom:18px; }}
  h1 {{ margin:0 0 8px; font-size:22px; }}
  .meta {{ color:#64748b; font-size:13px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; }}
  th {{ background:#f8fafc; color:#475569; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; background:#e2e8f0; color:#334155; }}
  .ok {{ background:#dcfce7; color:#166534; }}
  .warn {{ background:#fef3c7; color:#92400e; }}
  a {{ color:#2563eb; text-decoration:none; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>Muse Studio 客户与赞助商 CRM 档案库</h1>
    <div class="meta">扫描目录：{html.escape(crm['artifacts_root'])} · 生成时间 (UTC)：{html.escape(crm['generated_at'])} · 累计商单额：{html.escape(rev_totals)}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">归档客户 / 赞助商</div><div class="val">{s['clients_count']}（VIP {s['vip_clients_count']}）</div></div>
      <div class="kpi"><div class="lbl">关联交付项目</div><div class="val">{s['linked_projects_count']}</div></div>
      <div class="kpi"><div class="lbl">客户总触达播放</div><div class="val">{s['total_views']:,}</div></div>
      <div class="kpi"><div class="lbl">需关注账户</div><div class="val">{s['attention_clients_count']}</div></div>
    </div>
  </div>
  <div class="card">
    <h2>客户档案明细（点击客户名打开独立离线复盘档案）</h2>
    <table>
      <thead><tr><th>客户 / 赞助商</th><th>分级</th><th>健康度</th><th>合作项目</th><th>累计播放</th><th>闸门均分</th><th>累计商单额</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def build_client_crm(
    artifacts_root: str | Path,
    *,
    client_filter: str | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Aggregate read-only client & sponsor CRM portfolios across artifacts_root."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    grouped: dict[str, dict[str, Any]] = {}
    filter_norm = str(client_filter or "").strip().lower()

    for proj in _discover_projects(root):
        pack = _safe_json(proj / "creative_pack.json")
        sponsor = _safe_json(proj / "sponsor_settlement" / "sponsor_settlement.json")
        cert = _safe_json(proj / "delivery_certificate" / "delivery_certificate.json")
        portal = _safe_json(proj / "client_portal" / "client_portal_manifest.json")
        closeout = _safe_json(proj / "closeout_report" / "closeout_manifest.json")
        receipts_doc = _safe_json(proj / "publish_receipts" / "publish_receipts.json")
        rights = _safe_json(proj / "rights_clearance" / "rights_clearance.json")
        gate = _safe_json(proj / "release_gate" / "release_gate.json")

        cname = _extract_client_name(
            sponsor_doc=sponsor,
            cert_doc=cert,
            portal_doc=portal,
            closeout_doc=closeout,
        )
        if not cname:
            continue
        if filter_norm and filter_norm not in cname.lower():
            continue

        ckey = cname.lower()
        bucket = grouped.setdefault(
            ckey,
            {
                "client_name": cname,
                "projects": [],
                "rev_by_cur": defaultdict(lambda: {"total": 0.0, "ready": 0.0, "pending_or_hold": 0.0}),
                "styles": Counter(),
                "platforms": Counter(),
                "views": 0,
                "engagements": 0,
                "scores": [],
                "certified": 0,
                "attention": False,
            },
        )

        # Receipt metrics
        receipts = receipts_doc.get("receipts") if isinstance(receipts_doc.get("receipts"), list) else []
        p_views = 0
        p_eng = 0
        for r in receipts:
            if not isinstance(r, dict):
                continue
            v = int(r.get("views") or 0)
            p_views += v
            p_eng += int(r.get("likes") or 0) + int(r.get("comments") or 0) + int(r.get("shares") or 0) + int(r.get("saves") or 0)
            plat = str(r.get("platform") or "").strip()
            if plat:
                bucket["platforms"][plat] += 1

        # Sponsor settlement financials
        p_rev: dict[str, float] = {}
        st_status = sponsor.get("settlement_status")
        fin = sponsor.get("financials") if isinstance(sponsor.get("financials"), dict) else {}
        if fin and fin.get("grand_total") is not None:
            cur = str(fin.get("currency") or "CNY").upper()
            amt = round(float(fin["grand_total"]), 2)
            p_rev[cur] = amt
            bucket["rev_by_cur"][cur]["total"] = round(bucket["rev_by_cur"][cur]["total"] + amt, 2)
            if st_status == "READY_FOR_INVOICE":
                bucket["rev_by_cur"][cur]["ready"] = round(bucket["rev_by_cur"][cur]["ready"] + amt, 2)
            else:
                bucket["rev_by_cur"][cur]["pending_or_hold"] = round(bucket["rev_by_cur"][cur]["pending_or_hold"] + amt, 2)
        if st_status == "HOLD_DISCREPANCY":
            bucket["attention"] = True

        # Release gate & certification
        verdict = gate.get("verdict")
        r_score = round(float(gate["readiness_score"]), 1) if gate.get("readiness_score") is not None else None
        if r_score is not None:
            bucket["scores"].append(r_score)
        if verdict == "NO-GO":
            bucket["attention"] = True
        is_cert = bool(cert.get("root_fingerprint_sha256"))
        if is_cert:
            bucket["certified"] += 1

        style = str(pack.get("style") or "").strip()
        if style:
            bucket["styles"][style] += 1

        bucket["views"] += p_views
        bucket["engagements"] += p_eng
        rel_dir = proj.relative_to(root).as_posix() if proj != root else proj.name
        bucket["projects"].append(
            {
                "rel_dir": rel_dir,
                "topic": str(pack.get("topic") or "").strip(),
                "style": style,
                "verdict": verdict,
                "readiness_score": r_score,
                "views": p_views,
                "certified": is_cert,
                "rights_status": rights.get("clearance_status"),
                "settlement_status": st_status,
                "revenue_by_currency": p_rev,
            }
        )

    clients_out: list[dict[str, Any]] = []
    global_rev: dict[str, dict[str, float]] = defaultdict(lambda: {"total": 0.0, "ready": 0.0, "pending_or_hold": 0.0})
    used_slugs: set[str] = set()

    for b in grouped.values():
        rev_dict = {k: dict(v) for k, v in sorted(b["rev_by_cur"].items())}
        for cur, vals in rev_dict.items():
            global_rev[cur]["total"] = round(global_rev[cur]["total"] + vals["total"], 2)
            global_rev[cur]["ready"] = round(global_rev[cur]["ready"] + vals["ready"], 2)
            global_rev[cur]["pending_or_hold"] = round(global_rev[cur]["pending_or_hold"] + vals["pending_or_hold"], 2)

        ready_sum = sum(v["ready"] for v in rev_dict.values())
        total_sum = sum(v["total"] for v in rev_dict.values())
        n_proj = len(b["projects"])
        if n_proj >= 2 or b["views"] >= 20000 or ready_sum >= 10000.0:
            tier = "VIP"
        elif total_sum > 0 or b["views"] > 0 or b["certified"] > 0:
            tier = "ACTIVE"
        else:
            tier = "PROSPECT"

        slug = _slugify(b["client_name"])
        idx = 2
        cand_slug = slug
        while cand_slug in used_slugs:
            cand_slug = f"{slug}_{idx}"
            idx += 1
        used_slugs.add(cand_slug)

        avg_score = round(sum(b["scores"]) / len(b["scores"]), 1) if b["scores"] else 0.0
        avg_eng = round((b["engagements"] / b["views"]) * 100.0, 2) if b["views"] > 0 else 0.0
        clients_out.append(
            {
                "client_name": b["client_name"],
                "slug": cand_slug,
                "client_tier": tier,
                "account_health": "ATTENTION" if b["attention"] else "HEALTHY",
                "projects_count": n_proj,
                "certified_projects_count": b["certified"],
                "total_views": b["views"],
                "avg_engagement_rate_pct": avg_eng,
                "avg_readiness_score": avg_score,
                "preferred_styles": [k for k, _ in b["styles"].most_common(3)],
                "preferred_platforms": [k for k, _ in b["platforms"].most_common(4)],
                "revenue_by_currency": rev_dict,
                "dossier_href": f"dossiers/{cand_slug}_dossier.html",
                "projects": b["projects"],
            }
        )

    clients_out.sort(
        key=lambda c: (
            -sum(v["total"] for v in c["revenue_by_currency"].values()),
            -c["total_views"],
            -c["projects_count"],
            c["client_name"].lower(),
        )
    )

    generated_at = datetime.now(timezone.utc).isoformat()
    crm: dict[str, Any] = {
        "schema": "muse_client_crm_v30",
        "generated_at": generated_at,
        "artifacts_root": str(root),
        "client_filter": client_filter,
        "summary": {
            "clients_count": len(clients_out),
            "vip_clients_count": sum(1 for c in clients_out if c["client_tier"] == "VIP"),
            "attention_clients_count": sum(1 for c in clients_out if c["account_health"] == "ATTENTION"),
            "linked_projects_count": sum(c["projects_count"] for c in clients_out),
            "total_views": sum(c["total_views"] for c in clients_out),
            "revenue_by_currency": {k: dict(v) for k, v in sorted(global_rev.items())},
        },
        "clients": clients_out,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        dossiers_dir = out / "dossiers"
        dossiers_dir.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        # Per-client offline dossier HTML pages
        for c in clients_out:
            dp = dossiers_dir / f"{c['slug']}_dossier.html"
            dp.write_text(_render_dossier_html(c, generated_at), encoding="utf-8")
            checksum_lines.append(f"{_sha256_file(dp)}  dossiers/{dp.name}")

        # Hub HTML
        hub_html = out / "CLIENT_CRM_HUB.html"
        hub_html.write_text(_render_hub_html(crm), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(hub_html)}  {hub_html.name}")

        # Markdown summary
        md_lines = [
            "# Muse Studio 客户与赞助商 CRM 档案库",
            "",
            f"- **归档客户数**：{crm['summary']['clients_count']}（VIP {crm['summary']['vip_clients_count']}，需关注 {crm['summary']['attention_clients_count']}）",
            f"- **关联交付项目**：{crm['summary']['linked_projects_count']}｜**累计播放**：{crm['summary']['total_views']:,}",
            "",
            "| 客户 / 赞助商 | 分级 | 健康度 | 项目数 | 累计播放 | 闸门均分 |",
            "| --- | --- | --- | ---: | ---: | ---: |",
        ]
        for c in clients_out:
            md_lines.append(
                f"| {c['client_name']} | `{c['client_tier']}` | `{c['account_health']}` | {c['projects_count']} | {c['total_views']:,} | {c['avg_readiness_score']} |"
            )
        hub_md = out / "CLIENT_CRM_HUB.md"
        hub_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(hub_md)}  {hub_md.name}")

        # UTF-8-BOM CSV for Excel
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["client_name", "tier", "health", "projects", "certified_projects", "total_views", "avg_engagement_pct", "avg_readiness_score", "revenue_summary"])
        for c in clients_out:
            rev_s = "; ".join(f"{cur} {vals['total']:.2f}" for cur, vals in sorted(c["revenue_by_currency"].items()))
            writer.writerow([
                c["client_name"], c["client_tier"], c["account_health"], c["projects_count"],
                c["certified_projects_count"], c["total_views"], c["avg_engagement_rate_pct"],
                c["avg_readiness_score"], rev_s,
            ])
        csv_path = out / "client_crm.csv"
        csv_path.write_text("\ufeff" + buf.getvalue(), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(csv_path)}  {csv_path.name}")

        crm["output_dir"] = str(out)
        crm["artifacts"] = {
            "html": hub_html.name,
            "markdown": hub_md.name,
            "csv": csv_path.name,
            "json": "client_crm.json",
            "dossiers_count": len(clients_out),
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "client_crm.json"
        json_path.write_text(json.dumps(crm, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return crm


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse client-crm",
        description="Build offline Client & Sponsor CRM portfolio hub and per-client dossiers.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--client", default=None, help="Optional case-insensitive client/sponsor substring filter")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_crm)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = args.output_dir if args.output_dir is not None else (Path(args.artifacts_root) / "studio_crm")
    res = build_client_crm(args.artifacts_root, client_filter=args.client, output_dir=out_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
