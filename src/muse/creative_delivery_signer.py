"""Tamper-Proof Delivery Fingerprint Certificate & Client Acceptance Sheet (`muse sign`).

1. `issue_delivery_certificate`: Inventories all deliverable files under a delivery directory,
   computes a deterministic canonical SHA-256 Merkle root fingerprint (plus optional HMAC-SHA256
   authentication tag via `--secret-key` or `MUSE_SIGNING_KEY` env var without ever persisting the
   secret), and exports:
     - `DELIVERY_CERTIFICATE.html` (zero-CDN print-ready client handover & acceptance certificate)
     - `DELIVERY_CERTIFICATE.md`
     - `delivery_certificate.json`
     - `SHA256SUMS.txt`
2. `verify_delivery_certificate`: Re-hashes every certified member file, detects single-byte
   tampering or missing files, re-derives the canonical root fingerprint, and validates HMAC-SHA256
   in constant time when present.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file

_EXCLUDED_DIRS = {"delivery_certificate", "publish_receipts", "sponsor_settlement", "rights_clearance", "client_portal", "closeout_report", "delivery_diff", "studio_watch", "studio_crm", "studio_retention", "studio_ratecard", "studio_exec_brief", "studio_proposals", "studio_schedules", "studio_receivables", "studio_pnl", "studio_tax_packs", "__pycache__"}


def _canonical_root_fingerprint(entries: list[dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for row in sorted(entries, key=lambda r: str(r["path"])):
        line = f"{row['path']}|{int(row['bytes'])}|{row['sha256']}\n"
        h.update(line.encode("utf-8"))
    return h.hexdigest()


def _compute_hmac(root_fingerprint: str, secret_key: str) -> str:
    return hmac.new(
        secret_key.encode("utf-8"),
        root_fingerprint.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _collect_deliverable_files(delivery_dir: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for fp in sorted(delivery_dir.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(delivery_dir)
        if set(rel.parts) & _EXCLUDED_DIRS:
            continue
        if fp.name.startswith("._") or fp.suffix.lower() in {".tmp", ".part"}:
            continue
        entries.append(
            {
                "path": rel.as_posix(),
                "bytes": int(fp.stat().st_size),
                "sha256": _sha256_file(fp),
            }
        )
    return entries


def _render_certificate_html(cert: dict[str, Any]) -> str:
    file_rows = []
    for row in cert["files"][:120]:
        kb = round(int(row["bytes"]) / 1024.0, 1)
        file_rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(row['path']))}</code></td>"
            f"<td>{kb} KB</td>"
            f"<td><code>{html.escape(str(row['sha256'])[:20])}...</code></td>"
            "</tr>"
        )
    more_note = (
        f"<div class='sub'>仅展示前 120 项，全部 {cert['files_count']} 个文件指纹已完整记录于 delivery_certificate.json。</div>"
        if cert["files_count"] > 120
        else ""
    )
    sig_row = (
        f"<div class='kv'><span>HMAC-SHA256 认证签名</span><code>{html.escape(str(cert['hmac_signature']))}</code></div>"
        if cert.get("hmac_signature")
        else "<div class='kv'><span>签名模式</span><code>SHA-256 Canonical Root Fingerprint</code></div>"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 交付资产防篡改验收证书 - {html.escape(cert['project_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1080px; margin:0 auto; }}
.seal {{ border:2px solid var(--gold); border-radius:16px; padding:22px; background:var(--card); margin-bottom:18px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:6px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; margin-top:16px; }}
.kv {{ background:#0e131e; border:1px solid var(--line); border-radius:10px; padding:10px 12px; }}
.kv span {{ display:block; font-size:11px; color:var(--muted); margin-bottom:4px; }}
.kv b, .kv code {{ font-size:13px; word-break:break-all; color:var(--text); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }}
.card h2 {{ margin:0 0 10px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:12px; }}
th, td {{ text-align:left; padding:7px 8px; border-bottom:1px solid var(--line); }}
th {{ color:var(--muted); }}
.signoff {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; margin-top:16px; }}
.box {{ border:1px dashed var(--line); border-radius:10px; padding:14px; min-height:84px; font-size:12px; color:var(--muted); }}
@media print {{
  body {{ background:#fff; color:#111; padding:0; }}
  .seal, .card, .kv {{ background:#fff; color:#111; border-color:#bbb; }}
  h1, .card h2 {{ color:#111; }}
  .kv b, .kv code {{ color:#111; }}
}}
</style>
</head>
<body>
<div class="wrap">
<div class="seal">
  <h1>Muse 交付资产防篡改指纹证书 & 客户验收单</h1>
  <div class="sub">签发时间 (UTC)：{html.escape(cert['issued_at'])} · 项目代号：<b>{html.escape(cert['project_code'])}</b></div>
  <div class="grid">
    <div class="kv"><span>交付目录</span><b>{html.escape(cert['project_name'])}</b></div>
    <div class="kv"><span>签发方 / 制作团队</span><b>{html.escape(cert['issuer'])}</b></div>
    <div class="kv"><span>验收方 / 客户</span><b>{html.escape(cert['client'])}</b></div>
    <div class="kv"><span>认证文件总数 / 总大小</span><b>{cert['files_count']} 个 · {cert['total_mb']} MB</b></div>
  </div>
  <div class="grid" style="grid-template-columns:1fr;">
    <div class="kv"><span>规范根指纹 (Canonical Root SHA-256)</span><code>{html.escape(cert['root_fingerprint_sha256'])}</code></div>
    {sig_row}
  </div>
</div>
<div class="card">
  <h2>已签名交付资产清单</h2>
  <table>
    <thead><tr><th>相对路径</th><th>大小</th><th>SHA-256 指纹</th></tr></thead>
    <tbody>{"".join(file_rows)}</tbody>
  </table>
  {more_note}
</div>
<div class="card">
  <h2>离线复验指令与双方签收栏</h2>
  <div class="sub"><code>python -m muse.main sign verify "{html.escape(cert['delivery_dir'])}"</code></div>
  <div class="signoff">
    <div class="box">交付方确认签字 / 日期：<br><br>{html.escape(cert['issuer'])}</div>
    <div class="box">客户方验收签字 / 日期：<br><br>{html.escape(cert['client'])}</div>
  </div>
</div>
</div>
</body>
</html>
"""


def issue_delivery_certificate(
    delivery_dir: str | Path,
    *,
    issuer: str = "Muse Creator Studio",
    client: str = "Client Partner",
    project_code: str | None = None,
    secret_key: str | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Issue a tamper-evident SHA-256 / HMAC-SHA256 certificate & printable handover sheet."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")

    entries = _collect_deliverable_files(src)
    if not entries:
        raise ValueError(f"No deliverable files found under: {src}")

    root_fp = _canonical_root_fingerprint(entries)
    total_bytes = sum(int(e["bytes"]) for e in entries)
    eff_key = secret_key if secret_key is not None else os.environ.get("MUSE_SIGNING_KEY")
    hmac_sig = _compute_hmac(root_fp, eff_key) if eff_key else None

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "delivery_certificate")
    out_root.mkdir(parents=True, exist_ok=True)
    code = str(project_code or f"MUSE-{src.name[:20].upper()}").strip()

    cert: dict[str, Any] = {
        "schema": "muse_delivery_certificate_v23",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "project_name": src.name,
        "project_code": code,
        "issuer": str(issuer or "Muse Creator Studio").strip(),
        "client": str(client or "Client Partner").strip(),
        "files_count": len(entries),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024.0 * 1024.0), 2),
        "signing_mode": "hmac-sha256" if hmac_sig else "sha256-merkle",
        "root_fingerprint_sha256": root_fp,
        "hmac_signature": hmac_sig,
        "files": entries,
    }

    checksum_lines: list[str] = []
    html_path = out_root / "DELIVERY_CERTIFICATE.html"
    html_path.write_text(_render_certificate_html(cert), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 交付资产防篡改指纹证书：{src.name}",
        "",
        f"- **项目代号**：`{code}`｜**签发方**：{cert['issuer']}｜**客户方**：{cert['client']}",
        f"- **文件总数**：{len(entries)} 个（{cert['total_mb']} MB）｜**签名模式**：`{cert['signing_mode']}`",
        f"- **规范根指纹 (SHA-256)**：`{root_fp}`",
        "",
    ]
    if hmac_sig:
        md_lines.append(f"- **HMAC-SHA256 签名**：`{hmac_sig}`")
        md_lines.append("")
    md_lines.extend(
        [
            "## 离线复验命令",
            "",
            f'```powershell\npython -m muse.main sign verify "{src}"\n```',
            "",
        ]
    )
    md_path = out_root / "DELIVERY_CERTIFICATE.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    cert["output_dir"] = str(out_root)
    cert["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "delivery_certificate.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "delivery_certificate.json"
    json_path.write_text(json.dumps(cert, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return cert


def verify_delivery_certificate(
    delivery_dir: str | Path,
    *,
    cert_path: str | Path | None = None,
    secret_key: str | None = None,
) -> dict[str, Any]:
    """Verify every file hash, canonical root fingerprint, and optional HMAC-SHA256 signature."""
    src = Path(delivery_dir).resolve()
    cpath = Path(cert_path).resolve() if cert_path is not None else (src / "delivery_certificate" / "delivery_certificate.json")
    if not cpath.is_file():
        raise FileNotFoundError(f"Delivery certificate not found: {cpath}")

    cert = json.loads(cpath.read_text(encoding="utf-8-sig"))
    expected_files = [f for f in (cert.get("files") or []) if isinstance(f, dict)]
    missing_files: list[str] = []
    tampered_files: list[str] = []
    verified_entries: list[dict[str, Any]] = []

    for row in expected_files:
        rel = str(row["path"])
        fp = (src / rel).resolve()
        if not str(fp).startswith(str(src)) or not fp.is_file():
            missing_files.append(rel)
            continue
        actual_sha = _sha256_file(fp)
        actual_size = int(fp.stat().st_size)
        if actual_sha != str(row["sha256"]) or actual_size != int(row["bytes"]):
            tampered_files.append(rel)
        verified_entries.append({"path": rel, "bytes": actual_size, "sha256": actual_sha})

    recomputed_root = _canonical_root_fingerprint(verified_entries)
    expected_root = str(cert.get("root_fingerprint_sha256") or "")
    root_matches = (not missing_files) and (not tampered_files) and (recomputed_root == expected_root)

    hmac_verified: bool | None = None
    expected_hmac = cert.get("hmac_signature")
    if expected_hmac:
        eff_key = secret_key if secret_key is not None else os.environ.get("MUSE_SIGNING_KEY")
        if not eff_key:
            hmac_verified = False
        else:
            computed_hmac = _compute_hmac(recomputed_root, eff_key)
            hmac_verified = hmac.compare_digest(computed_hmac, str(expected_hmac))

    valid = root_matches and (hmac_verified is not False)
    return {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "certificate_file": str(cpath),
        "valid": valid,
        "signing_mode": cert.get("signing_mode"),
        "checked_files": len(expected_files),
        "missing_files": missing_files,
        "tampered_files": tampered_files,
        "root_fingerprint_matches": root_matches,
        "expected_root_fingerprint": expected_root,
        "recomputed_root_fingerprint": recomputed_root,
        "hmac_verified": hmac_verified,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse sign",
        description="Tamper-proof Delivery Certificate & Client Acceptance Sheet (issue / verify).",
    )
    sub = parser.add_subparsers(dest="action")

    p_i = sub.add_parser("issue", help="Issue SHA-256 / HMAC-SHA256 delivery certificate & handover HTML")
    p_i.add_argument("delivery_dir", help="Target delivery directory to certify")
    p_i.add_argument("--issuer", default="Muse Creator Studio", help="Issuing studio / creator name")
    p_i.add_argument("--client", default="Client Partner", help="Recipient / client name")
    p_i.add_argument("--project-code", default=None, help="Optional project reference code")
    p_i.add_argument("--secret-key", default=None, help="Optional HMAC-SHA256 secret key (or set MUSE_SIGNING_KEY)")
    p_i.add_argument("--output-dir", default=None, help="Output directory (default: <delivery_dir>/delivery_certificate)")

    p_v = sub.add_parser("verify", help="Verify delivery files against issued certificate & optional HMAC key")
    p_v.add_argument("delivery_dir", help="Target delivery directory")
    p_v.add_argument("--cert", default=None, help="Optional explicit path to delivery_certificate.json")
    p_v.add_argument("--secret-key", default=None, help="Optional HMAC-SHA256 secret key (or set MUSE_SIGNING_KEY)")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.action == "issue":
        res = issue_delivery_certificate(
            args.delivery_dir,
            issuer=args.issuer,
            client=args.client,
            project_code=args.project_code,
            secret_key=args.secret_key,
            output_dir=args.output_dir,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.action == "verify":
        res = verify_delivery_certificate(args.delivery_dir, cert_path=args.cert, secret_key=args.secret_key)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["valid"] else 2
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
