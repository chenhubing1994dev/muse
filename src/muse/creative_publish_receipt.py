"""Multi-Platform Publish Receipt Ledger & Delivery Certificate Binding (`muse receipt`).

Closes the post-delivery publishing loop:
1. `record_publish_receipt`: Records or idempotently updates a published post receipt (platform,
   live URL, publish timestamp, views/likes/comments/shares/saves, completion rate, avg watch sec)
   and automatically binds it to the delivery's V23 SHA-256/HMAC `delivery_certificate.json` root
   fingerprint, V22 `release_gate.json` verdict, and `creative_pack.json` metadata. Exports:
     - `PUBLISH_RECEIPT_LEDGER.html` (zero-CDN offline publish audit ledger)
     - `PUBLISH_RECEIPT_LEDGER.md`
     - `publish_receipts.json`
     - `SHA256SUMS.txt`
2. `list_publish_receipts`: Aggregates all publish receipts under a delivery folder or studio root.
3. `verify_publish_receipts`: Cross-checks every receipt's bound certificate root fingerprint
   against live delivery files via V23 `verify_delivery_certificate` to detect post-publish drift.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_delivery_signer import verify_delivery_certificate
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_PLATFORM_ALIASES = {
    "dy": "douyin",
    "douyin": "douyin",
    "抖音": "douyin",
    "tiktok": "tiktok",
    "xhs": "xiaohongshu",
    "red": "xiaohongshu",
    "xiaohongshu": "xiaohongshu",
    "小红书": "xiaohongshu",
    "bili": "bilibili",
    "b站": "bilibili",
    "bilibili": "bilibili",
    "yt": "youtube",
    "youtube": "youtube",
    "youtube_shorts": "youtube",
    "shorts": "youtube",
    "wechat": "wechat_channels",
    "weixin": "wechat_channels",
    "视频号": "wechat_channels",
    "wechat_channels": "wechat_channels",
    "podcast": "podcast",
    "播客": "podcast",
    "zhihu": "zhihu",
    "知乎": "zhihu",
}


def normalize_platform(platform: str) -> str:
    raw = str(platform or "").strip().lower()
    if not raw:
        raise ValueError("platform must be non-empty")
    return _PLATFORM_ALIASES.get(raw, raw.replace(" ", "_"))


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_publish_receipt._safe_load_json", exc)
        return None


def _receipt_id(platform: str, post_url: str) -> str:
    key = f"{platform}|{post_url.strip()}".encode("utf-8")
    return "rcpt_" + hashlib.sha256(key).hexdigest()[:12]


def _extract_pack_meta(delivery_dir: Path) -> dict[str, Any]:
    pack = _safe_load_json(delivery_dir / "creative_pack.json") or {}
    meta = pack.get("meta") if isinstance(pack.get("meta"), dict) else {}
    return {
        "topic": str(pack.get("topic") or meta.get("topic") or delivery_dir.name),
        "style": str(pack.get("style") or meta.get("style") or "editorial"),
        "persona": str(pack.get("persona") or meta.get("persona") or "default"),
        "language": str(pack.get("language") or meta.get("language") or "zh-HK"),
        "title_card": str(pack.get("title_card") or ""),
    }


def _extract_gate_meta(delivery_dir: Path) -> dict[str, Any]:
    gate = _safe_load_json(delivery_dir / "release_gate" / "release_gate.json")
    if not gate:
        return {"gate_verdict": None, "gate_score": None}
    return {
        "gate_verdict": gate.get("verdict"),
        "gate_score": gate.get("readiness_score"),
    }


def _resolve_certificate_meta(delivery_dir: Path, cert_path: str | Path | None) -> dict[str, Any]:
    cpath = (
        Path(cert_path).resolve()
        if cert_path is not None
        else (delivery_dir / "delivery_certificate" / "delivery_certificate.json")
    )
    cert = _safe_load_json(cpath)
    if not cert:
        return {
            "certified": False,
            "certificate_file": None,
            "certificate_root_fingerprint": None,
            "signing_mode": None,
            "project_code": None,
        }
    try:
        rel_cert = cpath.relative_to(delivery_dir).as_posix()
    except ValueError:
        rel_cert = str(cpath)
    root_fp = str(cert.get("root_fingerprint_sha256") or "").strip() or None
    return {
        "certified": bool(root_fp),
        "certificate_file": rel_cert,
        "certificate_root_fingerprint": root_fp,
        "signing_mode": cert.get("signing_mode"),
        "project_code": cert.get("project_code"),
    }


def _compute_totals(receipts: list[dict[str, Any]]) -> dict[str, Any]:
    total_views = sum(int(r.get("views") or 0) for r in receipts)
    total_likes = sum(int(r.get("likes") or 0) for r in receipts)
    total_comments = sum(int(r.get("comments") or 0) for r in receipts)
    total_shares = sum(int(r.get("shares") or 0) for r in receipts)
    total_saves = sum(int(r.get("saves") or 0) for r in receipts)
    total_eng = total_likes + total_comments + total_shares + total_saves
    eng_rate = round((total_eng / total_views) * 100.0, 2) if total_views > 0 else 0.0
    comp_vals = [float(r["completion_rate_pct"]) for r in receipts if r.get("completion_rate_pct") is not None]
    avg_comp = round(sum(comp_vals) / len(comp_vals), 2) if comp_vals else None
    cert_cnt = sum(1 for r in receipts if r.get("certified"))
    return {
        "receipt_count": len(receipts),
        "certified_count": cert_cnt,
        "certified_rate_pct": round((cert_cnt / len(receipts)) * 100.0, 1) if receipts else 0.0,
        "platforms": sorted({str(r.get("platform") or "") for r in receipts if r.get("platform")}),
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "total_saves": total_saves,
        "total_engagements": total_eng,
        "engagement_rate_pct": eng_rate,
        "avg_completion_rate_pct": avg_comp,
    }


def _render_ledger_html(ledger: dict[str, Any]) -> str:
    t = ledger["totals"]
    rows = []
    for r in ledger["receipts"]:
        cert_pill = (
            f"<span class='pill ok'>已绑定 {html.escape(str(r.get('certificate_root_fingerprint'))[:12])}…</span>"
            if r.get("certified")
            else "<span class='pill warn'>未签发证书</span>"
        )
        comp = f"{r['completion_rate_pct']}%" if r.get("completion_rate_pct") is not None else "-"
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(r['platform']))}</code></td>"
            f"<td><a href='{html.escape(str(r['post_url']))}' target='_blank'>{html.escape(str(r['post_url']))}</a>"
            f"<div class='sub'>ID: {html.escape(str(r.get('post_id') or r['receipt_id']))} · 修订 v{r.get('revision', 1)}</div></td>"
            f"<td>{html.escape(str(r['published_at'])[:19].replace('T', ' '))}</td>"
            f"<td><b>{int(r.get('views') or 0):,}</b></td>"
            f"<td>{int(r.get('engagements') or 0):,} ({r.get('engagement_rate_pct', 0.0)}%)</td>"
            f"<td>{comp}</td>"
            f"<td>{cert_pill}</td>"
            "</tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 多平台发布回执账本 - {html.escape(ledger['project_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1180px; margin:0 auto; }}
header {{ border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:18px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-bottom:18px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.kpi .val {{ font-size:24px; font-weight:800; color:var(--gold); margin-top:4px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
a {{ color:#7dd3fc; word-break:break-all; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>Muse 多平台发布回执账本：{html.escape(ledger['topic'])}</h1>
  <div class="sub">交付目录：{html.escape(ledger['delivery_dir'])} · 风格：{html.escape(ledger['style'])} · 人设：{html.escape(ledger['persona'])} · 更新时间 (UTC)：{html.escape(ledger['updated_at'])}</div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">已登记发布回执</div><div class="val">{t['receipt_count']}</div></div>
  <div class="kpi"><div class="lbl">证书指纹绑定率</div><div class="val">{t['certified_rate_pct']}%</div></div>
  <div class="kpi"><div class="lbl">累计播放量</div><div class="val">{t['total_views']:,}</div></div>
  <div class="kpi"><div class="lbl">总互动 / 互动率</div><div class="val">{t['total_engagements']:,}</div><div class="sub">{t['engagement_rate_pct']}%</div></div>
  <div class="kpi"><div class="lbl">平均完播率</div><div class="val">{f"{t['avg_completion_rate_pct']}%" if t['avg_completion_rate_pct'] is not None else '-'}</div></div>
</div>
<div class="card">
  <table>
    <thead><tr><th>平台</th><th>发布链接与帖子 ID</th><th>发布时间</th><th>播放量</th><th>互动 (率)</th><th>完播率</th><th>V23 证书指纹</th></tr></thead>
    <tbody>{"".join(rows) or "<tr><td colspan='7'>暂无发布回执</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def record_publish_receipt(
    delivery_dir: str | Path,
    *,
    platform: str,
    post_url: str,
    published_at: str | None = None,
    post_id: str | None = None,
    views: int = 0,
    likes: int = 0,
    comments: int = 0,
    shares: int = 0,
    saves: int = 0,
    avg_watch_sec: float | None = None,
    completion_rate_pct: float | None = None,
    channel_profile: str | None = None,
    notes: str | None = None,
    cert_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Record or idempotently update a multi-platform publish receipt bound to a V23 certificate."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")
    norm_plat = normalize_platform(platform)
    clean_url = str(post_url or "").strip()
    if not clean_url:
        raise ValueError("post_url must be non-empty")

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "publish_receipts")
    out_root.mkdir(parents=True, exist_ok=True)
    json_path = out_root / "publish_receipts.json"

    existing = _safe_load_json(json_path)
    receipts: list[dict[str, Any]] = [
        r for r in (existing.get("receipts") or []) if isinstance(r, dict)
    ] if existing else []

    now_iso = datetime.now(timezone.utc).isoformat()
    rid = _receipt_id(norm_plat, clean_url)
    pack_meta = _extract_pack_meta(src)
    gate_meta = _extract_gate_meta(src)
    cert_meta = _resolve_certificate_meta(src, cert_path)

    v = max(0, int(views))
    lk = max(0, int(likes))
    cm = max(0, int(comments))
    sh = max(0, int(shares))
    sv = max(0, int(saves))
    eng = lk + cm + sh + sv
    eng_rate = round((eng / v) * 100.0, 2) if v > 0 else 0.0

    prev_idx = next((i for i, r in enumerate(receipts) if r.get("receipt_id") == rid), None)
    prev = receipts[prev_idx] if prev_idx is not None else None
    entry: dict[str, Any] = {
        "receipt_id": rid,
        "platform": norm_plat,
        "post_url": clean_url,
        "post_id": str(post_id).strip() if post_id else (prev.get("post_id") if prev else None),
        "published_at": str(published_at).strip() if published_at else (prev.get("published_at") if prev else now_iso),
        "created_at": prev.get("created_at") if prev else now_iso,
        "updated_at": now_iso,
        "revision": int(prev.get("revision") or 1) + 1 if prev else 1,
        "views": v,
        "likes": lk,
        "comments": cm,
        "shares": sh,
        "saves": sv,
        "engagements": eng,
        "engagement_rate_pct": eng_rate,
        "avg_watch_sec": round(float(avg_watch_sec), 2) if avg_watch_sec is not None else None,
        "completion_rate_pct": round(float(completion_rate_pct), 2) if completion_rate_pct is not None else None,
        "channel_profile": str(channel_profile).strip() if channel_profile else None,
        "notes": str(notes).strip() if notes else None,
        "gate_verdict": gate_meta["gate_verdict"],
        "gate_score": gate_meta["gate_score"],
        **cert_meta,
    }
    if prev_idx is not None:
        receipts[prev_idx] = entry
    else:
        receipts.append(entry)

    receipts.sort(key=lambda r: str(r.get("published_at") or ""), reverse=True)
    totals = _compute_totals(receipts)
    ledger: dict[str, Any] = {
        "schema": "muse_publish_receipts_v24",
        "updated_at": now_iso,
        "delivery_dir": str(src),
        "project_name": src.name,
        "topic": pack_meta["topic"],
        "style": pack_meta["style"],
        "persona": pack_meta["persona"],
        "language": pack_meta["language"],
        "totals": totals,
        "latest_receipt": entry,
        "receipts": receipts,
        "output_dir": str(out_root),
    }

    checksum_lines: list[str] = []
    html_path = out_root / "PUBLISH_RECEIPT_LEDGER.html"
    html_path.write_text(_render_ledger_html(ledger), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 多平台发布回执账本：{pack_meta['topic']}",
        "",
        f"- **项目目录**：`{src.name}`｜**风格**：`{pack_meta['style']}`｜**人设**：`{pack_meta['persona']}`",
        f"- **回执总数**：{totals['receipt_count']} 条｜**证书绑定率**：{totals['certified_rate_pct']}%｜**累计播放**：{totals['total_views']:,}｜**综合互动率**：{totals['engagement_rate_pct']}%",
        "",
        "| 平台 | 链接 | 播放 | 互动(率) | 完播率 | 证书指纹 |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for r in receipts:
        fp_short = str(r.get("certificate_root_fingerprint") or "未绑定")[:16]
        comp_s = f"{r['completion_rate_pct']}%" if r.get("completion_rate_pct") is not None else "-"
        md_lines.append(
            f"| `{r['platform']}` | {r['post_url']} | {r['views']:,} | {r['engagements']:,} ({r['engagement_rate_pct']}%) | {comp_s} | `{fp_short}` |"
        )
    md_path = out_root / "PUBLISH_RECEIPT_LEDGER.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    ledger["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": json_path.name,
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return ledger


def list_publish_receipts(target_dir: str | Path) -> dict[str, Any]:
    """Scan a delivery directory or studio root and list all recorded publish receipts."""
    root = Path(target_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")
    flat: list[dict[str, Any]] = []
    ledgers_found = 0
    for fp in sorted(root.rglob("publish_receipts.json")):
        data = _safe_load_json(fp)
        if not data or not isinstance(data.get("receipts"), list):
            continue
        ledgers_found += 1
        proj_name = str(data.get("project_name") or fp.parent.parent.name)
        topic = str(data.get("topic") or proj_name)
        style = str(data.get("style") or "editorial")
        persona = str(data.get("persona") or "default")
        for r in data["receipts"]:
            if isinstance(r, dict):
                flat.append(
                    {
                        **r,
                        "project_name": proj_name,
                        "topic": topic,
                        "style": style,
                        "persona": persona,
                        "ledger_file": str(fp.relative_to(root).as_posix()),
                    }
                )
    flat.sort(key=lambda r: str(r.get("published_at") or ""), reverse=True)
    totals = _compute_totals(flat)
    return {
        "schema": "muse_publish_receipts_index_v24",
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "target_dir": str(root),
        "ledgers_found": ledgers_found,
        **totals,
        "receipts": flat,
    }


def verify_publish_receipts(
    delivery_dir: str | Path,
    *,
    cert_path: str | Path | None = None,
    ledger_path: str | Path | None = None,
    secret_key: str | None = None,
) -> dict[str, Any]:
    """Verify every recorded publish receipt's bound V23 certificate against live files."""
    src = Path(delivery_dir).resolve()
    lpath = Path(ledger_path).resolve() if ledger_path is not None else (src / "publish_receipts" / "publish_receipts.json")
    if not lpath.is_file():
        raise FileNotFoundError(f"Publish receipts ledger not found: {lpath}")

    ledger = json.loads(lpath.read_text(encoding="utf-8-sig"))
    receipts = [r for r in (ledger.get("receipts") or []) if isinstance(r, dict)]
    uncertified: list[str] = []
    mismatches: list[dict[str, Any]] = []
    cert_cache: dict[str, dict[str, Any]] = {}
    verified_count = 0

    for r in receipts:
        rid = str(r.get("receipt_id") or "")
        bound_fp = str(r.get("certificate_root_fingerprint") or "").strip()
        if not bound_fp:
            uncertified.append(rid)
            continue
        if cert_path is not None:
            eff_cert = Path(cert_path).resolve()
        elif r.get("certificate_file"):
            cand = Path(str(r["certificate_file"]))
            eff_cert = cand if cand.is_absolute() else (src / cand).resolve()
        else:
            eff_cert = (src / "delivery_certificate" / "delivery_certificate.json").resolve()
        cache_key = str(eff_cert)
        if cache_key not in cert_cache:
            try:
                cert_cache[cache_key] = verify_delivery_certificate(src, cert_path=eff_cert, secret_key=secret_key)
            except FileNotFoundError:
                cert_cache[cache_key] = {"valid": False, "error": f"certificate_not_found:{eff_cert}"}
        vres = cert_cache[cache_key]
        recomputed = str(vres.get("recomputed_root_fingerprint") or "")
        if vres.get("valid") and recomputed == bound_fp:
            verified_count += 1
        else:
            mismatches.append(
                {
                    "receipt_id": rid,
                    "platform": r.get("platform"),
                    "bound_root_fingerprint": bound_fp,
                    "live_root_fingerprint": recomputed or None,
                    "cert_valid": bool(vres.get("valid")),
                    "tampered_files": vres.get("tampered_files", []),
                    "missing_files": vres.get("missing_files", []),
                    "error": vres.get("error"),
                }
            )

    all_verified = bool(receipts) and (not uncertified) and (not mismatches)
    return {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "ledger_file": str(lpath),
        "receipt_count": len(receipts),
        "verified_count": verified_count,
        "uncertified_receipts": uncertified,
        "mismatches": mismatches,
        "all_verified": all_verified,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse receipt",
        description="Record, list, and certificate-verify multi-platform publish receipts.",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    p_rec = sub.add_parser("record", help="Record or update a published post receipt")
    p_rec.add_argument("delivery_dir", help="Target delivery folder")
    p_rec.add_argument("--platform", required=True, help="Platform (douyin/xiaohongshu/bilibili/youtube/wechat_channels/podcast)")
    p_rec.add_argument("--url", required=True, help="Published post URL")
    p_rec.add_argument("--published-at", default=None, help="ISO-8601 publish timestamp (default UTC now)")
    p_rec.add_argument("--post-id", default=None, help="Optional platform post/video ID")
    p_rec.add_argument("--views", type=int, default=0)
    p_rec.add_argument("--likes", type=int, default=0)
    p_rec.add_argument("--comments", type=int, default=0)
    p_rec.add_argument("--shares", type=int, default=0)
    p_rec.add_argument("--saves", type=int, default=0)
    p_rec.add_argument("--avg-watch-sec", type=float, default=None)
    p_rec.add_argument("--completion-rate", type=float, default=None, help="Completion rate percentage (0-100)")
    p_rec.add_argument("--channel-profile", default=None)
    p_rec.add_argument("--notes", default=None)
    p_rec.add_argument("--cert", default=None, help="Optional explicit delivery_certificate.json path")
    p_rec.add_argument("--output-dir", default=None, help="Optional output directory (default <delivery_dir>/publish_receipts)")

    p_ls = sub.add_parser("list", help="List all publish receipts under a directory or studio root")
    p_ls.add_argument("target_dir", nargs="?", default="artifacts", help="Delivery folder or artifacts root")

    p_ver = sub.add_parser("verify", help="Verify receipt certificate bindings against live delivery files")
    p_ver.add_argument("delivery_dir", help="Target delivery folder")
    p_ver.add_argument("--cert", default=None, help="Optional explicit delivery_certificate.json path")
    p_ver.add_argument("--ledger", default=None, help="Optional explicit publish_receipts.json path")
    p_ver.add_argument("--secret-key", default=None, help="Optional HMAC key (or MUSE_SIGNING_KEY env)")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.action == "record":
        res = record_publish_receipt(
            args.delivery_dir,
            platform=args.platform,
            post_url=args.url,
            published_at=args.published_at,
            post_id=args.post_id,
            views=args.views,
            likes=args.likes,
            comments=args.comments,
            shares=args.shares,
            saves=args.saves,
            avg_watch_sec=args.avg_watch_sec,
            completion_rate_pct=args.completion_rate,
            channel_profile=args.channel_profile,
            notes=args.notes,
            cert_path=args.cert,
            output_dir=args.output_dir,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.action == "list":
        res = list_publish_receipts(args.target_dir)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    res = verify_publish_receipts(
        args.delivery_dir,
        cert_path=args.cert,
        ledger_path=args.ledger,
        secret_key=args.secret_key,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["all_verified"] else 2
