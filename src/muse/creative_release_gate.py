"""Unified Pre-Release Quality & Sign-Off Gate (`muse gate`).

Aggregates 6 authoritative release-readiness checks over a delivery directory into a single
`GO` / `HOLD` / `NO-GO` verdict (0-100 score), remediation commands, zero-CDN HTML report
(`RELEASE_GATE_REPORT.html`), Markdown report (`RELEASE_GATE_REPORT.md`), JSON (`release_gate.json`),
and `SHA256SUMS.txt`:
  1. `sha256_integrity` — cryptographic checksum & manifest verification (`muse verify`)
  2. `copy_compliance`  — creative_pack quality score, platform title length & risk words
  3. `glossary_guard`   — brand/tech terminology & forbidden-word guard
  4. `audio_loudness`   — broadcast loudness compliance (`target -14.0 LUFS ± max_lufs_drift`)
  5. `review_signoff`   — client review blocker gate (`review_import_manifest.json`)
  6. `media_ready`      — playable MP4, covers & subtitle companion readiness
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_glossary_guard import audit_and_fix_glossary
from muse.creative_llm_bench import verify_delivery_directory
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_release_gate._safe_json", exc)
        return {}


def _render_gate_html(report: dict[str, Any]) -> str:
    verdict = str(report["verdict"])
    v_cls = "ok" if verdict == "GO" else ("warn" if verdict == "HOLD" else "err")
    rows = []
    for c in report["checks"]:
        st = str(c["status"])
        st_cls = "ok" if st == "pass" else ("warn" if st == "warn" else "err")
        remed = f"<code>{html.escape(str(c['remediation']))}</code>" if c.get("remediation") else "-"
        rows.append(
            "<tr>"
            f"<td><strong>{html.escape(str(c['name']))}</strong><div class='sub'>{html.escape(str(c['check_id']))}</div></td>"
            f"<td><span class='pill {st_cls}'>{html.escape(st.upper())}</span></td>"
            f"<td><b>{c['score']}/{c['weight']}</b></td>"
            f"<td>{html.escape(str(c['summary']))}</td>"
            f"<td>{remed}</td>"
            "</tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 发布前总闸门放行报告 - {html.escape(report['target_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --err:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1180px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; border-bottom:1px solid var(--line); padding-bottom:16px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.verdict {{ font-size:28px; font-weight:900; padding:10px 22px; border-radius:12px; letter-spacing:1px; }}
.verdict.ok {{ background:rgba(52,211,153,.18); color:var(--ok); border:1px solid rgba(52,211,153,.4); }}
.verdict.warn {{ background:rgba(245,158,11,.18); color:var(--warn); border:1px solid rgba(245,158,11,.4); }}
.verdict.err {{ background:rgba(248,113,113,.18); color:var(--err); border:1px solid rgba(248,113,113,.4); }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin-bottom:20px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; }}
.kpi .val {{ font-size:26px; font-weight:800; color:var(--gold); margin-top:6px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.err {{ background:rgba(248,113,113,.15); color:var(--err); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 发布前总闸门放行报告 · {html.escape(report['target_name'])}</h1>
    <div class="sub">目录：{html.escape(report['target_dir'])} · 评估时间 (UTC)：{html.escape(report['evaluated_at'])}</div>
  </div>
  <div class="verdict {v_cls}">{html.escape(verdict)} · {report['readiness_score']}/100</div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">放行判定</div><div class="val">{html.escape(verdict)}</div></div>
  <div class="kpi"><div class="lbl">总就绪评分</div><div class="val">{report['readiness_score']}/100</div></div>
  <div class="kpi"><div class="lbl">通过项</div><div class="val">{report['passed_checks']} / {len(report['checks'])}</div></div>
  <div class="kpi"><div class="lbl">阻断项 / 告警项</div><div class="val">{report['blocker_checks']} / {report['warning_checks']}</div></div>
</div>
<div class="card">
  <table>
    <thead><tr><th>检查项</th><th>状态</th><th>得分</th><th>实测摘要</th><th>修复指令</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def evaluate_release_gate(
    delivery_dir: str | Path,
    *,
    glossary_path: str | Path | None = None,
    target_lufs: float = -14.0,
    max_lufs_drift: float = 2.0,
    strict: bool = False,
    output_dir: str | Path | None = None,
    write_files: bool = True,
) -> dict[str, Any]:
    """Run unified 6-point pre-release quality & sign-off gate on a delivery directory."""
    root = Path(delivery_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")

    checks: list[dict[str, Any]] = []

    def _add(
        cid: str,
        name: str,
        status: str,
        weight: int,
        score: int,
        summary: str,
        remediation: str | None = None,
    ) -> None:
        checks.append(
            {
                "check_id": cid,
                "name": name,
                "status": status,  # pass | warn | fail
                "weight": weight,
                "score": score,
                "summary": summary,
                "remediation": remediation,
            }
        )

    # 1. SHA-256 Integrity (20 pts)
    ver = verify_delivery_directory(root)
    if ver["passed"] and ver.get("sha256_all_ok") is not False:
        _add(
            "sha256_integrity",
            "SHA-256 完整性与交付校验",
            "pass",
            20,
            20,
            f"已校验 {ver['sha256_manifests_checked']} 份 SHA256SUMS，0 错误。",
        )
    else:
        _add(
            "sha256_integrity",
            "SHA-256 完整性与交付校验",
            "fail",
            20,
            0,
            f"校验失败：{'; '.join(ver.get('errors') or ['未通过校验'])[:180]}",
            f'python -m muse.main verify "{root}"',
        )

    # 2. Copy & Platform Compliance (20 pts)
    pack_checks = ver.get("pack_checks") or []
    if not pack_checks:
        _add(
            "copy_compliance",
            "文案质检与四平台标题合规",
            "warn",
            20,
            10,
            "未检测到 creative_pack.json，跳过四平台标题上限检查。",
            f'python -m muse.main copy "<主题>" --output-dir "{root}"',
        )
    else:
        any_overflow = any(pc.get("title_overflows") for pc in pack_checks)
        any_risk = any(pc.get("risk_words") for pc in pack_checks)
        scores = [float(pc["quality_score"]) for pc in pack_checks if pc.get("quality_score") is not None]
        avg_q = round(sum(scores) / len(scores), 1) if scores else 85.0
        if any_overflow or any_risk:
            _add(
                "copy_compliance",
                "文案质检与四平台标题合规",
                "fail",
                20,
                0,
                f"存在标题超限或风险词命中（均分 {avg_q}/100）。",
                f'python -m muse.main verify "{root}"',
            )
        else:
            _add(
                "copy_compliance",
                "文案质检与四平台标题合规",
                "pass",
                20,
                20,
                f"已核验 {len(pack_checks)} 份文案包，均分 {avg_q}/100，无超限与风险词。",
            )

    # 3. Brand Glossary & Forbidden Term Guard (15 pts)
    gl_existing = _safe_json(root / "glossary_audit" / "glossary_audit.json")
    gl_res = (
        gl_existing
        if gl_existing
        else audit_and_fix_glossary(
            root,
            glossary_path=glossary_path,
            apply_fixes=False,
            output_dir=None,
            write_report=write_files,
        )
    )
    forbidden_cnt = int(gl_res.get("forbidden_hits_count") or len(gl_res.get("forbidden_hits") or []))
    alias_cnt = int(gl_res.get("findings_count") or len(gl_res.get("findings") or []))
    if forbidden_cnt > 0:
        _add(
            "glossary_guard",
            "品牌术语词典与禁词防线",
            "fail",
            15,
            0,
            f"命中 {forbidden_cnt} 处禁用词，需立即清理。",
            f'python -m muse.main glossary check "{root}" --fix',
        )
    elif alias_cnt > 0:
        _add(
            "glossary_guard",
            "品牌术语词典与禁词防线",
            "warn",
            15,
            8,
            f"发现 {alias_cnt} 处非标准术语写法，建议一键标准化。",
            f'python -m muse.main glossary check "{root}" --fix',
        )
    else:
        _add(
            "glossary_guard",
            "品牌术语词典与禁词防线",
            "pass",
            15,
            15,
            f"扫描 {gl_res.get('files_scanned', 0)} 个文件，0 禁词、0 术语偏差。",
        )

    # 4. Audio Broadcast Loudness (15 pts)
    measured_lufs: float | None = None
    lufs_source = ""
    for cand in (
        root / "bgm_mixed" / "bgm_mix_manifest.json",
        root / "audio_master" / "audio_master_report.json",
    ):
        d = _safe_json(cand)
        raw_lufs = d.get("measured_lufs")
        if raw_lufs is None and isinstance(d.get("after_metrics"), dict):
            raw_lufs = d["after_metrics"].get("integrated_lufs")
        if raw_lufs is not None:
            measured_lufs = float(raw_lufs)
            lufs_source = cand.parent.name
            break
    if measured_lufs is None:
        _add(
            "audio_loudness",
            "音频广播响度达标 (-14 LUFS)",
            "warn",
            15,
            8,
            "未检测到 audio_master 或 bgm_mixed 响度报告，建议执行母带处理。",
            f'python -m muse.main audio-master "{root}"',
        )
    else:
        drift = abs(measured_lufs - float(target_lufs))
        if drift <= float(max_lufs_drift):
            _add(
                "audio_loudness",
                "音频广播响度达标 (-14 LUFS)",
                "pass",
                15,
                15,
                f"实测 {measured_lufs:.1f} LUFS（来源 `{lufs_source}`，偏差 {drift:.1f} LU <= {max_lufs_drift} LU）。",
            )
        else:
            _add(
                "audio_loudness",
                "音频广播响度达标 (-14 LUFS)",
                "fail",
                15,
                0,
                f"实测 {measured_lufs:.1f} LUFS，偏离目标 {target_lufs} LUFS 达 {drift:.1f} LU。",
                f'python -m muse.main audio-master "{root}"',
            )

    # 5. Client Review Sign-Off (15 pts)
    rev_manifests = sorted(root.rglob("review_import_manifest.json"))
    if not rev_manifests:
        _add(
            "review_signoff",
            "审片批注与阻断项清零",
            "pass",
            15,
            15,
            "无未关闭的客户审片阻断项（尚未导入审片批注或已清空）。",
        )
    else:
        latest_rev = _safe_json(rev_manifests[-1])
        blockers = int(latest_rev.get("blockers_count") or 0)
        suggs = int(latest_rev.get("suggestions_count") or 0)
        if blockers > 0:
            _add(
                "review_signoff",
                "审片批注与阻断项清零",
                "fail",
                15,
                0,
                f"存在 {blockers} 条「必改」审片阻断批注（另有 {suggs} 条建议），禁止发布。",
                f'查看 {rev_manifests[-1].parent.name}/REVIEW_ACTION_LIST.md 并导入 review_markers.edl 整改',
            )
        elif suggs > 0:
            _add(
                "review_signoff",
                "审片批注与阻断项清零",
                "warn",
                15,
                12,
                f"0 条必改阻断项，仍有 {suggs} 条优化建议可供参考。",
            )
        else:
            _add(
                "review_signoff",
                "审片批注与阻断项清零",
                "pass",
                15,
                15,
                f"审片批注共 {latest_rev.get('total_comments', 0)} 条，0 阻断项，已签核放行。",
            )

    # 6. Playable Media & Companion Readiness (15 pts)
    mp4s = [p for p in root.rglob("*.mp4") if p.is_file() and p.stat().st_size > 4096]
    srts = [p for p in root.rglob("*.srt") if p.is_file() and p.stat().st_size > 5]
    covers = [p for p in root.rglob("*.jpg") if p.is_file() and "cover" in p.name.lower()] + [
        p for p in root.rglob("*.png") if p.is_file() and "cover" in p.name.lower()
    ]
    if not mp4s:
        _add(
            "media_ready",
            "可播放成片与封面/字幕就绪",
            "fail",
            15,
            0,
            "目录内未发现可播放 MP4 成片。",
            f'python -m muse.main video --from-pack "{root}/creative_pack.json" --auto-kinetic-shots',
        )
    elif not srts or not covers:
        missing_parts = []
        if not srts:
            missing_parts.append("SRT字幕")
        if not covers:
            missing_parts.append("封面图")
        _add(
            "media_ready",
            "可播放成片与封面/字幕就绪",
            "warn",
            15,
            10,
            f"已就绪 {len(mp4s)} 个 MP4，但缺少：{'、'.join(missing_parts)}。",
            f'python -m muse.main publish "{root}"',
        )
    else:
        _add(
            "media_ready",
            "可播放成片与封面/字幕就绪",
            "pass",
            15,
            15,
            f"已就绪 {len(mp4s)} 个 MP4、{len(srts)} 份字幕与 {len(covers)} 张封面。",
        )

    blocker_checks = sum(1 for c in checks if c["status"] == "fail")
    warning_checks = sum(1 for c in checks if c["status"] == "warn")
    passed_checks = sum(1 for c in checks if c["status"] == "pass")
    readiness_score = sum(int(c["score"]) for c in checks)

    if blocker_checks > 0 or (strict and warning_checks > 0):
        verdict = "NO-GO"
    elif warning_checks > 0:
        verdict = "HOLD"
    else:
        verdict = "GO"

    report: dict[str, Any] = {
        "schema": "muse_release_gate_v22",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "target_dir": str(root),
        "target_name": root.name,
        "verdict": verdict,
        "go_for_release": verdict == "GO",
        "readiness_score": readiness_score,
        "passed_checks": passed_checks,
        "warning_checks": warning_checks,
        "blocker_checks": blocker_checks,
        "strict_mode": bool(strict),
        "checks": checks,
    }

    if not write_files:
        return report

    out_root = Path(output_dir).resolve() if output_dir is not None else (root / "release_gate")
    out_root.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    html_path = out_root / "RELEASE_GATE_REPORT.html"
    html_path.write_text(_render_gate_html(report), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 发布前总闸门放行报告：{root.name}",
        "",
        f"- **最终判定**：**`{verdict}`**｜**就绪评分**：`{readiness_score}/100`｜**通过 / 告警 / 阻断**：`{passed_checks} / {warning_checks} / {blocker_checks}`",
        "",
        "| 检查项 | 状态 | 得分 | 实测摘要 | 修复建议 |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for c in checks:
        rem = f"`{c['remediation']}`" if c.get("remediation") else "-"
        md_lines.append(f"| {c['name']} | `{c['status'].upper()}` | {c['score']}/{c['weight']} | {c['summary']} | {rem} |")
    md_lines.append("")
    md_path = out_root / "RELEASE_GATE_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    report["output_dir"] = str(out_root)
    report["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "release_gate.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "release_gate.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse gate",
        description="Unified 6-Point Pre-Release Quality & Sign-Off Gate (GO / HOLD / NO-GO).",
    )
    parser.add_argument("delivery_dir", help="Target delivery directory to audit before publishing")
    parser.add_argument("--glossary", default=None, help="Optional custom brand_glossary.json path")
    parser.add_argument("--target-lufs", type=float, default=-14.0, help="Target loudness in LUFS (default: -14.0)")
    parser.add_argument("--max-lufs-drift", type=float, default=2.0, help="Allowed LUFS tolerance (default: 2.0)")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as NO-GO blockers")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <delivery_dir>/release_gate)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = evaluate_release_gate(
        args.delivery_dir,
        glossary_path=args.glossary,
        target_lufs=args.target_lufs,
        max_lufs_drift=args.max_lufs_drift,
        strict=bool(args.strict),
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["verdict"] != "NO-GO" else 2


if __name__ == "__main__":
    raise SystemExit(main())
