"""Studio-Wide Batch Pre-Release Gate & Readiness Matrix (`muse audit-all`) — [DEPRECATED LEGACY MATRIX].

DEPRECATED (Phase 11 Convergence): Replaced by Muse's live Multimodal Autonomous Aesthetic
Self-Critic & Ops Hub (`src/muse/soul_aesthetic_podcast.py`, `/api/v1/soul/aesthetic-hub`,
`ui-prototype/src/lib/SoulStudioHubView.svelte`). Retained solely for backward-compatible offline exports.
"""
from __future__ import annotations

DEPRECATED_LEGACY_AUDIT_NOTICE = (
    "creative_studio_audit_all.py is deprecated as of Phase 11; use /api/v1/soul/aesthetic-hub "
    "and SoulStudioHubView.svelte multimodal self-critic instead."
)

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_release_gate import evaluate_release_gate
from muse.hashing import sha256_file as _sha256_file

_SKIP_PARTS = {
    "localized",
    "verified_archive",
    "release_gate",
    "channel_matrix",
    "studio_digest",
    "studio_telemetry",
    "podcast_rss",
    "studio_audit_all",
    "delivery_certificate",
    "publish_receipts",
    "studio_roi",
    "sprint_blueprint",
    "sponsor_settlement",
    "studio_revenue",
    "rights_clearance",
    "client_portal",
    "studio_cockpit",
    "closeout_report",
    "studio_backups",
    "delivery_diff",
    "studio_watch",
    "studio_crm",
    "studio_retention",
    "studio_ratecard",
    "studio_exec_brief",
    "studio_proposals",
    "studio_schedules",
    "studio_receivables",
    "studio_pnl",
    "studio_tax_packs",
    "templates",
}
_VERDICT_ORDER = {"NO-GO": 0, "HOLD": 1, "GO": 2}


def _discover_delivery_dirs(root: Path) -> list[Path]:
    dirs: list[Path] = []
    seen: set[Path] = set()
    for pack in sorted(root.rglob("creative_pack.json")):
        rel_parts = set(pack.relative_to(root).parts[:-1])
        if rel_parts & _SKIP_PARTS:
            continue
        if any(p.startswith("channel_production_") for p in rel_parts):
            continue
        d = pack.parent.resolve()
        if d not in seen:
            seen.add(d)
            dirs.append(d)
    return dirs


def _render_matrix_html(payload: dict[str, Any]) -> str:
    rows = []
    for p in payload["projects"]:
        v = str(p["verdict"])
        cls = "ok" if v == "GO" else ("warn" if v == "HOLD" else "err")
        issues = []
        for c in p["checks"]:
            if c["status"] != "pass":
                issues.append(f"<li><span class='pill {('err' if c['status']=='fail' else 'warn')}'>{html.escape(c['status'].upper())}</span> <b>{html.escape(c['name'])}</b>: {html.escape(c['summary'])}</li>")
        issues_html = f"<ul class='iss'>{''.join(issues)}</ul>" if issues else "<span class='sub'>全部 6 项通过，可直接发布</span>"
        rows.append(
            "<tr>"
            f"<td><strong>{html.escape(str(p['rel_dir']))}</strong></td>"
            f"<td><span class='pill {cls}'>{html.escape(v)}</span></td>"
            f"<td><b>{p['readiness_score']}/100</b><div class='bar'><i style='width:{p['readiness_score']}%'></i></div></td>"
            f"<td>{p['passed_checks']} / {p['warning_checks']} / {p['blocker_checks']}</td>"
            f"<td>{issues_html}</td>"
            "</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 全库发布就绪矩阵总览</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --err:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1280px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin-bottom:20px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; }}
.kpi .val {{ font-size:26px; font-weight:800; color:var(--gold); margin-top:6px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.bar {{ height:6px; background:#1c2436; border-radius:99px; overflow:hidden; margin-top:5px; width:110px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.err {{ background:rgba(248,113,113,.15); color:var(--err); }}
.iss {{ margin:0; padding-left:16px; line-height:1.55; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 全库发布就绪矩阵总览</h1>
    <div class="sub">扫描根目录：{html.escape(payload['artifacts_root'])} · 生成时间 (UTC)：{html.escape(payload['generated_at'])}</div>
  </div>
  <div class="sub">直通率 (GO)：<b>{payload['go_rate_pct']}%</b> · 均分：<b>{payload['avg_readiness_score']}/100</b></div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">已审计交付项目</div><div class="val">{payload['projects_audited']}</div></div>
  <div class="kpi"><div class="lbl">可直接放行 (GO)</div><div class="val" style="color:var(--ok);">{payload['go_count']}</div></div>
  <div class="kpi"><div class="lbl">待完善告警 (HOLD)</div><div class="val" style="color:var(--warn);">{payload['hold_count']}</div></div>
  <div class="kpi"><div class="lbl">存在阻断项 (NO-GO)</div><div class="val" style="color:var(--err);">{payload['nogo_count']}</div></div>
  <div class="kpi"><div class="lbl">全库就绪均分</div><div class="val">{payload['avg_readiness_score']}/100</div></div>
</div>
<div class="card">
  <table>
    <thead><tr><th>交付目录</th><th>判定</th><th>就绪评分</th><th>通过 / 告警 / 阻断</th><th>待整改详情（按阻断优先排序）</th></tr></thead>
    <tbody>{"".join(rows) or "<tr><td colspan='5'>未发现包含 creative_pack.json 的交付目录</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def audit_all_deliveries(
    artifacts_root: str | Path = "artifacts",
    *,
    glossary_path: str | Path | None = None,
    target_lufs: float = -14.0,
    max_lufs_drift: float = 2.0,
    strict: bool = False,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only batch release-gate audit across all deliveries under artifacts_root."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts directory not found: {root}")

    delivery_dirs = _discover_delivery_dirs(root)
    projects: list[dict[str, Any]] = []
    for d in delivery_dirs:
        gate = evaluate_release_gate(
            d,
            glossary_path=glossary_path,
            target_lufs=target_lufs,
            max_lufs_drift=max_lufs_drift,
            strict=strict,
            write_files=False,
        )
        rel_dir = d.relative_to(root).as_posix() if d != root else "."
        projects.append(
            {
                "rel_dir": rel_dir,
                "target_name": gate["target_name"],
                "verdict": gate["verdict"],
                "readiness_score": gate["readiness_score"],
                "passed_checks": gate["passed_checks"],
                "warning_checks": gate["warning_checks"],
                "blocker_checks": gate["blocker_checks"],
                "checks": gate["checks"],
            }
        )

    projects.sort(key=lambda p: (_VERDICT_ORDER.get(p["verdict"], 9), p["readiness_score"], p["rel_dir"]))
    total = len(projects)
    go_cnt = sum(1 for p in projects if p["verdict"] == "GO")
    hold_cnt = sum(1 for p in projects if p["verdict"] == "HOLD")
    nogo_cnt = sum(1 for p in projects if p["verdict"] == "NO-GO")
    avg_score = round(sum(int(p["readiness_score"]) for p in projects) / total, 1) if total else 0.0
    go_rate = round((go_cnt / total) * 100.0, 1) if total else 0.0

    payload: dict[str, Any] = {
        "schema": "muse_studio_readiness_matrix_v23",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "strict_mode": bool(strict),
        "projects_audited": total,
        "go_count": go_cnt,
        "hold_count": hold_cnt,
        "nogo_count": nogo_cnt,
        "go_rate_pct": go_rate,
        "avg_readiness_score": avg_score,
        "projects": projects,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "STUDIO_READINESS_MATRIX.html"
        html_path.write_text(_render_matrix_html(payload), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            "# Muse 全库发布就绪矩阵总览",
            "",
            f"- **审计项目数**：{total}｜**GO / HOLD / NO-GO**：`{go_cnt} / {hold_cnt} / {nogo_cnt}`｜**直通率**：`{go_rate}%`｜**均分**：`{avg_score}/100`",
            "",
            "| 交付目录 | 判定 | 评分 | 通过 / 告警 / 阻断 | 需关注检查项 |",
            "| --- | --- | ---: | --- | --- |",
        ]
        for p in projects:
            flagged = [f"`{c['check_id']}`({c['status']})" for c in p["checks"] if c["status"] != "pass"]
            md_lines.append(
                f"| `{p['rel_dir']}` | **{p['verdict']}** | {p['readiness_score']}/100 | {p['passed_checks']} / {p['warning_checks']} / {p['blocker_checks']} | {', '.join(flagged) or '全部通过'} |"
            )
        md_lines.append("")
        md_path = out / "STUDIO_READINESS_MATRIX.md"
        md_path.write_text("\n".join(md_lines), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        payload["output_dir"] = str(out)
        payload["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "studio_readiness_matrix.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "studio_readiness_matrix.json"
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse audit-all",
        description="Read-only studio-wide batch pre-release gate scanner & readiness matrix (GO / HOLD / NO-GO).",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Root artifacts folder to scan (default: artifacts)")
    parser.add_argument("--glossary", default=None, help="Optional custom brand_glossary.json path")
    parser.add_argument("--target-lufs", type=float, default=-14.0, help="Target loudness in LUFS (default: -14.0)")
    parser.add_argument("--max-lufs-drift", type=float, default=2.0, help="Allowed LUFS tolerance (default: 2.0)")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as NO-GO blockers")
    parser.add_argument("--output-dir", default=None, help="Optional output directory for STUDIO_READINESS_MATRIX.html")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = audit_all_deliveries(
        args.artifacts_root,
        glossary_path=args.glossary,
        target_lufs=args.target_lufs,
        max_lufs_drift=args.max_lufs_drift,
        strict=bool(args.strict),
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
