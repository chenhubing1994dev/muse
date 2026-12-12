"""Turnkey Idempotent Commercial Delivery Closeout Pipeline (`muse closeout`).

Runs the complete end-of-project handover sequence in a single command with checkpointed resume:
  1. `release_gate` (V22): 6-point pre-release quality & compliance sign-off gate
  2. `rights_clearance` (V26): Commercial asset rights & AI-disclosure clearance pack
  3. `delivery_certificate` (V23): Tamper-proof SHA-256 / HMAC canonical root certificate
  4. `sponsor_settlement` (V25, optional): Certified commercial settlement when sponsor & base_fee provided
  5. `client_portal` (V27): One-stop offline relative-linked client handover portal
  6. `verified_archive` (V19, optional): Self-verifying portable ZIP handover bundle

Exports `CLOSEOUT_SUMMARY.html`, `CLOSEOUT_SUMMARY.md`, `closeout_manifest.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_archive_bundle import export_verified_archive
from muse.creative_client_portal import build_client_handover_portal
from muse.creative_delivery_signer import issue_delivery_certificate
from muse.creative_release_gate import evaluate_release_gate
from muse.creative_rights_clearance import audit_delivery_rights
from muse.creative_sponsor_settlement import build_sponsor_settlement
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_delivery_closeout._safe_load_json", exc)
        return None


def _rel_href(target: Path, out_root: Path) -> str:
    return os.path.relpath(str(target.resolve()), str(out_root.resolve())).replace("\\", "/")


def _render_closeout_html(manifest: dict[str, Any]) -> str:
    st = manifest["overall_status"]
    st_cls = "ok" if st == "COMPLETED" else "bad"
    rows = []
    for stage in manifest["stages"]:
        s_st = stage["status"]
        cls = "ok" if s_st in {"executed", "resumed"} else ("bad" if s_st == "blocked" else "off")
        lnk = (
            f"<a class='btn' href='{html.escape(stage['report_href'])}' target='_blank'>打开报告</a>"
            if stage.get("report_href")
            else "-"
        )
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(stage['label'])}</b><div class='sub'><code>{html.escape(stage['stage_id'])}</code></div></td>"
            f"<td><span class='pill {cls}'>{html.escape(s_st.upper())}</span></td>"
            f"<td>{stage['elapsed_ms']} ms</td>"
            f"<td>{html.escape(stage['summary'])}</td>"
            f"<td>{lnk}</td>"
            "</tr>"
        )
    fp_val = html.escape(str(manifest.get("certificate_root_fingerprint") or "未签发"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 一键商业交付收官总单 - {html.escape(manifest['project_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --bad:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1120px; margin:0 auto; }}
.hero {{ border:2px solid var(--gold); border-radius:16px; padding:20px; background:var(--card); margin-bottom:16px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:12px; margin-top:14px; }}
.kpi {{ background:#0e131e; border:1px solid var(--line); border-radius:10px; padding:10px 12px; }}
.kpi span {{ display:block; font-size:11px; color:var(--muted); }}
.kpi b {{ font-size:18px; color:var(--gold); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.btn {{ display:inline-block; padding:4px 10px; border-radius:6px; background:var(--gold); color:#11141c; font-size:12px; font-weight:700; text-decoration:none; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.bad {{ background:rgba(248,113,113,.15); color:var(--bad); }}
.pill.off {{ background:rgba(149,163,184,.15); color:var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
    <h1>Muse 商业交付一键收官总单：{html.escape(manifest['project_name'])}</h1>
    <span class="pill {st_cls}">{html.escape(st)}</span>
  </div>
  <div class="sub">交付目录：{html.escape(manifest['delivery_dir'])} · 客户方：{html.escape(manifest['client'])} · 总耗时：{manifest['total_elapsed_ms']} ms · 完成时间 (UTC)：{html.escape(manifest['completed_at'])}</div>
  <div class="sub">V23 规范根指纹：<code>{fp_val}</code></div>
  <div class="kpis">
    <div class="kpi"><span>新执行阶段</span><b>{manifest['executed_stages']}</b></div>
    <div class="kpi"><span>断点复用阶段</span><b>{manifest['resumed_stages']}</b></div>
    <div class="kpi"><span>跳过阶段</span><b>{manifest['skipped_stages']}</b></div>
    <div class="kpi"><span>门户完整度</span><b>{manifest.get('portal_completeness_score', 0)}/100</b></div>
  </div>
</div>
<div class="card">
  <table>
    <thead><tr><th>收官阶段</th><th>执行状态</th><th>耗时</th><th>阶段结果摘要</th><th>直达报告</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def run_delivery_closeout(
    delivery_dir: str | Path,
    *,
    client: str = "Client Partner",
    issuer: str = "Muse Creator Studio",
    project_code: str | None = None,
    glossary_path: str | Path | None = None,
    secret_key: str | None = None,
    sponsor_name: str | None = None,
    base_fee: float | None = None,
    cpm_rate: float = 0.0,
    bonus_cap: float | None = None,
    currency: str = "CNY",
    tax_rate_pct: float = 0.0,
    min_views_kpi: int | None = None,
    create_archive: bool = False,
    strict: bool = False,
    resume: bool = True,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run idempotent checkpointed commercial closeout pipeline for a delivery directory."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "closeout_report")
    out_root.mkdir(parents=True, exist_ok=True)

    t0_all = time.perf_counter()
    stages: list[dict[str, Any]] = []
    blocked_at: str | None = None
    cert_fp: str | None = None
    portal_score: float = 0.0

    def _record(stage_id: str, label: str, status: str, elapsed_ms: int, summary: str, report_file: Path | None = None) -> None:
        stages.append(
            {
                "stage_id": stage_id,
                "label": label,
                "status": status,
                "elapsed_ms": elapsed_ms,
                "summary": summary,
                "report_href": _rel_href(report_file, out_root) if (report_file and report_file.is_file()) else None,
            }
        )

    # Stage 1: V22 Release Gate
    t0 = time.perf_counter()
    gate_json = src / "release_gate" / "release_gate.json"
    gate_html = src / "release_gate" / "RELEASE_GATE_REPORT.html"
    cached_gate = _safe_load_json(gate_json) if resume else None
    if cached_gate and gate_html.is_file():
        gate_res = cached_gate
        st_name = "resumed"
    else:
        gate_res = evaluate_release_gate(src, glossary_path=glossary_path, strict=strict, write_files=True)
        st_name = "executed"
    ms = int((time.perf_counter() - t0) * 1000)
    if strict and gate_res.get("verdict") == "NO-GO":
        blocked_at = "release_gate"
        _record("release_gate", "1. V22 发布前 6 项总闸门", "blocked", ms, f"严格模式阻断：{gate_res.get('verdict')} ({gate_res.get('readiness_score')}/100)", gate_html)
    else:
        _record("release_gate", "1. V22 发布前 6 项总闸门", st_name, ms, f"结论 {gate_res.get('verdict')} · {gate_res.get('readiness_score')}/100", gate_html)

    # Stage 2: V26 Rights Clearance
    if blocked_at is None:
        t0 = time.perf_counter()
        rt_json = src / "rights_clearance" / "rights_clearance.json"
        rt_html = src / "rights_clearance" / "RIGHTS_CLEARANCE_PACK.html"
        cached_rt = _safe_load_json(rt_json) if resume else None
        if cached_rt and rt_html.is_file():
            rt_res = cached_rt
            st_name = "resumed"
        else:
            rt_res = audit_delivery_rights(src, rights_holder=issuer)
            st_name = "executed"
        ms = int((time.perf_counter() - t0) * 1000)
        if strict and rt_res.get("clearance_status") == "REVIEW_REQUIRED":
            blocked_at = "rights_clearance"
            _record("rights_clearance", "2. V26 商用版权与 AI 披露清权", "blocked", ms, f"严格模式阻断：{rt_res.get('clearance_status')}", rt_html)
        else:
            _record("rights_clearance", "2. V26 商用版权与 AI 披露清权", st_name, ms, f"{rt_res.get('clearance_status')}（{rt_res['summary']['cleared_assets']}/{rt_res['summary']['total_assets']} 清权）", rt_html)

    # Stage 3: V23 Tamper-Proof Delivery Certificate
    if blocked_at is None:
        t0 = time.perf_counter()
        cert_json = src / "delivery_certificate" / "delivery_certificate.json"
        cert_html = src / "delivery_certificate" / "DELIVERY_CERTIFICATE.html"
        cached_cert = _safe_load_json(cert_json) if resume else None
        if cached_cert and cert_html.is_file():
            cert_res = cached_cert
            st_name = "resumed"
        else:
            cert_res = issue_delivery_certificate(
                src,
                issuer=issuer,
                client=client,
                project_code=project_code,
                secret_key=secret_key,
            )
            st_name = "executed"
        cert_fp = cert_res.get("root_fingerprint_sha256")
        ms = int((time.perf_counter() - t0) * 1000)
        _record(
            "delivery_certificate",
            "3. V23 防篡改交付验收证书",
            st_name,
            ms,
            f"{cert_res.get('files_count')} 文件 ({cert_res.get('total_mb')} MB) · {cert_res.get('signing_mode')}",
            cert_html,
        )

    # Stage 4: V25 Sponsor Settlement (Optional)
    if blocked_at is None:
        t0 = time.perf_counter()
        eff_sponsor = str(sponsor_name or "").strip()
        if eff_sponsor and base_fee is not None:
            sp_json = src / "sponsor_settlement" / "sponsor_settlement.json"
            sp_html = src / "sponsor_settlement" / "SPONSOR_SETTLEMENT.html"
            cached_sp = _safe_load_json(sp_json) if resume else None
            if cached_sp and sp_html.is_file():
                sp_res = cached_sp
                st_name = "resumed"
            else:
                sp_res = build_sponsor_settlement(
                    src,
                    sponsor_name=eff_sponsor,
                    base_fee=base_fee,
                    cpm_rate=cpm_rate,
                    bonus_cap=bonus_cap,
                    currency=currency,
                    tax_rate_pct=tax_rate_pct,
                    min_views_kpi=min_views_kpi,
                    issuer=issuer,
                    secret_key=secret_key,
                )
                st_name = "executed"
            ms = int((time.perf_counter() - t0) * 1000)
            fin = sp_res["financials"]
            _record(
                "sponsor_settlement",
                "4. V25 商单验收与财务结算单",
                st_name,
                ms,
                f"{sp_res['settlement_status']} · {fin['currency']} {fin['grand_total']:,.2f}",
                sp_html,
            )
        else:
            _record("sponsor_settlement", "4. V25 商单验收与财务结算单", "skipped", 0, "未传 --sponsor / --base-fee，按非商单跳过。")

    # Stage 5: V27 Client Handover Portal
    if blocked_at is None:
        t0 = time.perf_counter()
        cp_json = src / "client_portal" / "client_portal_manifest.json"
        cp_html = src / "client_portal" / "CLIENT_HANDOVER_PORTAL.html"
        # Re-run portal if any upstream stage executed so links stay fresh
        upstream_ran = any(s["status"] == "executed" for s in stages)
        cached_cp = _safe_load_json(cp_json) if (resume and not upstream_ran) else None
        if cached_cp and cp_html.is_file():
            cp_res = cached_cp
            st_name = "resumed"
        else:
            cp_res = build_client_handover_portal(src, client=client, issuer=issuer)
            st_name = "executed"
        portal_score = float(cp_res["summary"]["completeness_score"])
        ms = int((time.perf_counter() - t0) * 1000)
        _record(
            "client_portal",
            "5. V27 客户一站式离线交付门户",
            st_name,
            ms,
            f"完整度 {portal_score}/100 ({cp_res['summary']['pillars_ready']}/{cp_res['summary']['pillars_total']} 模块就绪)",
            cp_html,
        )

    # Stage 6: V19 Verified Archive (Optional)
    if blocked_at is None:
        t0 = time.perf_counter()
        if create_archive:
            ar_json = src / "verified_archive" / "archive_manifest.json"
            ar_md = src / "verified_archive" / "ARCHIVE_REPORT.md"
            upstream_ran = any(s["status"] == "executed" for s in stages)
            cached_ar = _safe_load_json(ar_json) if (resume and not upstream_ran) else None
            if cached_ar and ar_md.is_file():
                ar_res = cached_ar
                st_name = "resumed"
            else:
                ar_res = export_verified_archive(src, output_dir=src / "verified_archive")
                st_name = "executed"
            ms = int((time.perf_counter() - t0) * 1000)
            bundle_name = ar_res.get("bundle_file") or ar_res.get("archive_name") or "verified_bundle.zip"
            _record(
                "verified_archive",
                "6. V19 可验证便携 ZIP 归档包",
                st_name,
                ms,
                f"{bundle_name} ({ar_res.get('files_count')} 文件)",
                ar_md,
            )
        else:
            _record("verified_archive", "6. V19 可验证便携 ZIP 归档包", "skipped", 0, "未启用 --archive，跳过 ZIP 打包。")

    total_ms = int((time.perf_counter() - t0_all) * 1000)
    manifest: dict[str, Any] = {
        "schema": "muse_delivery_closeout_v28",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "project_name": src.name,
        "client": str(client or "Client Partner").strip(),
        "issuer": str(issuer or "Muse Creator Studio").strip(),
        "overall_status": "BLOCKED" if blocked_at else "COMPLETED",
        "blocked_at_stage": blocked_at,
        "executed_stages": sum(1 for s in stages if s["status"] == "executed"),
        "resumed_stages": sum(1 for s in stages if s["status"] == "resumed"),
        "skipped_stages": sum(1 for s in stages if s["status"] == "skipped"),
        "total_elapsed_ms": total_ms,
        "certificate_root_fingerprint": cert_fp,
        "portal_completeness_score": portal_score,
        "stages": stages,
    }

    checksum_lines: list[str] = []
    html_path = out_root / "CLOSEOUT_SUMMARY.html"
    html_path.write_text(_render_closeout_html(manifest), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 商业交付一键收官总单：{src.name}",
        "",
        f"- **总状态**：`{manifest['overall_status']}`｜**新执行**：{manifest['executed_stages']}｜**复用**：{manifest['resumed_stages']}｜**跳过**：{manifest['skipped_stages']}｜**耗时**：{total_ms} ms",
        f"- **V23 规范根指纹**：`{cert_fp or '未签发'}`｜**客户门户完整度**：{portal_score}/100",
        "",
        "| 阶段 | 状态 | 耗时 | 摘要 |",
        "| --- | --- | ---: | --- |",
    ]
    for s in stages:
        md_lines.append(f"| {s['label']} | `{s['status']}` | {s['elapsed_ms']} ms | {s['summary']} |")
    md_path = out_root / "CLOSEOUT_SUMMARY.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    manifest["output_dir"] = str(out_root)
    manifest["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "closeout_manifest.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "closeout_manifest.json"
    json_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse closeout",
        description="Run the idempotent turnkey commercial closeout pipeline (Gate -> Rights -> Sign -> Sponsor -> Portal -> Archive).",
    )
    parser.add_argument("delivery_dir", help="Target delivery folder")
    parser.add_argument("--client", default="Client Partner")
    parser.add_argument("--issuer", default="Muse Creator Studio")
    parser.add_argument("--project-code", default=None)
    parser.add_argument("--glossary", default=None)
    parser.add_argument("--secret-key", default=None)
    parser.add_argument("--sponsor", default=None, help="Optional sponsor name (enables V25 settlement stage)")
    parser.add_argument("--base-fee", type=float, default=None, help="Optional base production fee for V25 settlement")
    parser.add_argument("--cpm-rate", type=float, default=0.0)
    parser.add_argument("--bonus-cap", type=float, default=None)
    parser.add_argument("--currency", default="CNY")
    parser.add_argument("--tax-rate", type=float, default=0.0)
    parser.add_argument("--min-views-kpi", type=int, default=None)
    parser.add_argument("--archive", action="store_true", help="Also build V19 verified portable ZIP bundle")
    parser.add_argument("--strict", action="store_true", help="Halt with exit code 2 if Gate is NO-GO or Rights is REVIEW_REQUIRED")
    parser.add_argument("--force", action="store_true", help="Re-run all stages instead of reusing existing checkpoints")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = run_delivery_closeout(
        args.delivery_dir,
        client=args.client,
        issuer=args.issuer,
        project_code=args.project_code,
        glossary_path=args.glossary,
        secret_key=args.secret_key,
        sponsor_name=args.sponsor,
        base_fee=args.base_fee,
        cpm_rate=args.cpm_rate,
        bonus_cap=args.bonus_cap,
        currency=args.currency,
        tax_rate_pct=args.tax_rate,
        min_views_kpi=args.min_views_kpi,
        create_archive=bool(args.archive),
        strict=bool(args.strict),
        resume=not bool(args.force),
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["overall_status"] == "COMPLETED" else 2
