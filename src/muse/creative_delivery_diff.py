"""Commercial Delivery Revision Diff & Client Change-Order Report (`muse diff-delivery`).

Compares two delivery directories (e.g. `v1` vs `v2` after client revision) in a strictly
read-only pass over both sources, quantifying:
  - File & SHA-256 change matrix (added / removed / modified / unchanged + byte delta)
  - V22 Release Gate verdict & 6-point check transitions (improved / regressed / unchanged)
  - Audio broadcast loudness delta vs -14.0 LUFS target
  - Media & copy companion readiness delta (MP4 / SRT cues / covers / copy score)
  - Governance provenance delta (V23 delivery certificate fingerprint & V26 rights status)

Exports `REVISION_DIFF.html`, `REVISION_DIFF.md`, `delivery_diff.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_release_gate import evaluate_release_gate
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_IGNORED_DIFF_DIRS = {
    "delivery_diff",
    "closeout_report",
    "studio_backups",
    "verified_archive",
    "studio_watch",
    "__pycache__",
}
_CHECK_RANK = {"fail": 0, "warn": 1, "pass": 2}
_SRT_TIME_RE = re.compile(r"\d{2}:\d{2}:\d{2},\d{3}\s*-->\s*\d{2}:\d{2}:\d{2},\d{3}")


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_delivery_diff._safe_json", exc)
        return {}


def _snapshot_files(root: Path) -> dict[str, dict[str, Any]]:
    snap: dict[str, dict[str, Any]] = {}
    for fp in sorted(root.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(root)
        if set(rel.parts) & _IGNORED_DIFF_DIRS:
            continue
        if fp.name.startswith("._") or fp.suffix.lower() in {".tmp", ".part"}:
            continue
        snap[rel.as_posix()] = {
            "bytes": int(fp.stat().st_size),
            "sha256": _sha256_file(fp),
        }
    return snap


def _extract_lufs(root: Path) -> float | None:
    for cand in (
        root / "bgm_mixed" / "bgm_mix_manifest.json",
        root / "audio_master" / "audio_master_report.json",
    ):
        d = _safe_json(cand)
        raw = d.get("measured_lufs")
        if raw is None and isinstance(d.get("after_metrics"), dict):
            raw = d["after_metrics"].get("integrated_lufs")
        if raw is not None:
            try:
                return round(float(raw), 2)
            except (TypeError, ValueError):
                return None
    return None


def _count_srt_cues(root: Path) -> int:
    total = 0
    for fp in sorted(root.rglob("*.srt")):
        rel = fp.relative_to(root)
        if set(rel.parts) & _IGNORED_DIFF_DIRS:
            continue
        try:
            text = fp.read_text(encoding="utf-8-sig", errors="replace")
            total += len(_SRT_TIME_RE.findall(text))
        except OSError:
            continue
    return total


def _collect_media_meta(root: Path) -> dict[str, Any]:
    mp4s = [
        p for p in root.rglob("*.mp4")
        if p.is_file() and not (set(p.relative_to(root).parts) & _IGNORED_DIFF_DIRS)
    ]
    covers = [
        p for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        and "cover" in p.name.lower()
        and not (set(p.relative_to(root).parts) & _IGNORED_DIFF_DIRS)
    ]
    pack = _safe_json(root / "creative_pack.json")
    qa = pack.get("quality_audit") if isinstance(pack.get("quality_audit"), dict) else {}
    q_score = qa.get("score")
    if q_score is None:
        q_score = pack.get("quality_score")
    cert = _safe_json(root / "delivery_certificate" / "delivery_certificate.json")
    rights = _safe_json(root / "rights_clearance" / "rights_clearance.json")
    return {
        "mp4_count": len(mp4s),
        "srt_cues": _count_srt_cues(root),
        "cover_count": len(covers),
        "topic": str(pack.get("topic") or "").strip(),
        "style": str(pack.get("style") or "").strip(),
        "quality_score": round(float(q_score), 1) if q_score is not None else None,
        "cert_root_fingerprint": cert.get("root_fingerprint_sha256"),
        "rights_status": rights.get("clearance_status"),
    }


def _render_diff_html(report: dict[str, Any]) -> str:
    verdict = report["revision_verdict"]
    v_cls = (
        "ok" if verdict == "IMPROVED"
        else ("err" if verdict == "REGRESSION_DETECTED" else "neu")
    )
    gd = report["gate_diff"]
    fd = report["file_diff"]
    ad = report["audio_diff"]

    check_rows = []
    for c in gd["check_transitions"]:
        tr = c["transition"]
        cls = "ok" if tr == "improved" else ("err" if tr == "regressed" else "neu")
        check_rows.append(
            "<tr>"
            f"<td><b>{html.escape(c['label'])}</b></td>"
            f"<td><code>{html.escape(c['base_status'])}</code></td>"
            f"<td><code>{html.escape(c['revised_status'])}</code></td>"
            f"<td><span class='badge {cls}'>{html.escape(tr.upper())}</span></td>"
            f"<td>{html.escape(c['revised_detail'])}</td>"
            "</tr>"
        )

    change_rows = []
    for p in fd["added"][:50]:
        change_rows.append(f"<tr><td><span class='badge ok'>ADDED</span></td><td><code>{html.escape(p)}</code></td></tr>")
    for p in fd["modified"][:50]:
        change_rows.append(f"<tr><td><span class='badge warn'>MODIFIED</span></td><td><code>{html.escape(p)}</code></td></tr>")
    for p in fd["removed"][:50]:
        change_rows.append(f"<tr><td><span class='badge err'>REMOVED</span></td><td><code>{html.escape(p)}</code></td></tr>")
    if not change_rows:
        change_rows.append("<tr><td colspan='2'>两版交付文件 SHA-256 完全一致，无文件增删改。</td></tr>")

    lufs_str = (
        f"{ad['base_lufs']} -> {ad['revised_lufs']} LUFS"
        if (ad["base_lufs"] is not None and ad["revised_lufs"] is not None)
        else "N/A"
    )
    delta_sign = "+" if gd["score_delta"] > 0 else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>商业交付改稿验收对比单 — {html.escape(report['label_base'])} vs {html.escape(report['label_revised'])}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1080px; margin:0 auto; }}
  .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:12px; padding:20px 24px; margin-bottom:18px; box-shadow:0 2px 8px rgba(15,23,42,.04); }}
  h1 {{ margin:0 0 8px; font-size:22px; }}
  h2 {{ margin:0 0 12px; font-size:16px; color:#0f172a; }}
  .meta {{ color:#64748b; font-size:13px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px; }}
  .kpi {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ font-size:12px; color:#64748b; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid #e2e8f0; }}
  th {{ background:#f8fafc; color:#475569; font-weight:600; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .ok {{ background:#dcfce7; color:#166534; }}
  .warn {{ background:#fef3c7; color:#92400e; }}
  .err {{ background:#fee2e2; color:#991b1b; }}
  .neu {{ background:#e2e8f0; color:#334155; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>商业交付改稿验收对比单 <span class="badge {v_cls}">{html.escape(verdict)}</span></h1>
    <div class="meta">对比基准：{html.escape(report['label_base'])} → 修订版：{html.escape(report['label_revised'])} · 生成时间 (UTC)：{html.escape(report['generated_at'])}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">发布闸门得分变化</div><div class="val">{gd['base_score']} → {gd['revised_score']} ({delta_sign}{gd['score_delta']})</div></div>
      <div class="kpi"><div class="lbl">放行结论迁移</div><div class="val">{html.escape(gd['base_verdict'])} → {html.escape(gd['revised_verdict'])}</div></div>
      <div class="kpi"><div class="lbl">文件变更统计</div><div class="val">+{len(fd['added'])} / ~{len(fd['modified'])} / -{len(fd['removed'])}</div></div>
      <div class="kpi"><div class="lbl">广播响度变化</div><div class="val">{html.escape(lufs_str)}</div></div>
    </div>
  </div>
  <div class="card">
    <h2>1. V22 发布前 6 项质量闸门对比</h2>
    <table>
      <thead><tr><th>检查项</th><th>基准版</th><th>修订版</th><th>变化</th><th>修订版详情</th></tr></thead>
      <tbody>{"".join(check_rows)}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>2. 文件与 SHA-256 变更明细（共比对 {fd['base_files_count']} → {fd['revised_files_count']} 个文件）</h2>
    <table>
      <thead><tr><th>变更类型</th><th>相对路径</th></tr></thead>
      <tbody>{"".join(change_rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def compare_deliveries(
    base_dir: str | Path,
    revised_dir: str | Path,
    *,
    glossary_path: str | Path | None = None,
    label_base: str = "v1 (Base)",
    label_revised: str = "v2 (Revised)",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Compare two delivery directories read-only and optionally export client diff reports."""
    base_p = Path(base_dir).resolve()
    rev_p = Path(revised_dir).resolve()
    if not base_p.is_dir():
        raise FileNotFoundError(f"Base delivery directory not found: {base_p}")
    if not rev_p.is_dir():
        raise FileNotFoundError(f"Revised delivery directory not found: {rev_p}")

    # 1. File & SHA-256 diff
    snap_a = _snapshot_files(base_p)
    snap_b = _snapshot_files(rev_p)
    keys_a, keys_b = set(snap_a.keys()), set(snap_b.keys())
    added = sorted(keys_b - keys_a)
    removed = sorted(keys_a - keys_b)
    modified = sorted(k for k in (keys_a & keys_b) if snap_a[k]["sha256"] != snap_b[k]["sha256"])
    unchanged_count = len(keys_a & keys_b) - len(modified)
    base_bytes = sum(v["bytes"] for v in snap_a.values())
    rev_bytes = sum(v["bytes"] for v in snap_b.values())

    # 2. Read-only V22 Release Gate comparison
    gate_a = evaluate_release_gate(base_p, glossary_path=glossary_path, write_files=False)
    gate_b = evaluate_release_gate(rev_p, glossary_path=glossary_path, write_files=False)
    checks_a = {str(c.get("check_id") or c.get("id") or ""): c for c in gate_a.get("checks") or []}
    checks_b = {str(c.get("check_id") or c.get("id") or ""): c for c in gate_b.get("checks") or []}
    transitions: list[dict[str, Any]] = []
    improvements = 0
    regressions = 0
    for cid in dict.fromkeys([*checks_a.keys(), *checks_b.keys()]):
        if not cid:
            continue
        ca = checks_a.get(cid) or {}
        cb = checks_b.get(cid) or {}
        sa = str(ca.get("status") or "warn")
        sb = str(cb.get("status") or "warn")
        ra = _CHECK_RANK.get(sa, 1)
        rb = _CHECK_RANK.get(sb, 1)
        if rb > ra:
            tr = "improved"
            improvements += 1
        elif rb < ra:
            tr = "regressed"
            regressions += 1
        else:
            tr = "unchanged"
        transitions.append(
            {
                "check_id": cid,
                "label": str(cb.get("name") or ca.get("name") or cb.get("label") or cid),
                "base_status": sa,
                "revised_status": sb,
                "transition": tr,
                "revised_detail": str(cb.get("summary") or cb.get("detail") or ""),
            }
        )
    score_a = round(float(gate_a.get("readiness_score") or 0.0), 1)
    score_b = round(float(gate_b.get("readiness_score") or 0.0), 1)
    score_delta = round(score_b - score_a, 1)

    # 3. Audio loudness delta
    lufs_a = _extract_lufs(base_p)
    lufs_b = _extract_lufs(rev_p)
    target_lufs = -14.0
    delta_lufs = round(lufs_b - lufs_a, 2) if (lufs_a is not None and lufs_b is not None) else None
    drift_improved: bool | None = None
    if lufs_a is not None and lufs_b is not None:
        drift_improved = abs(lufs_b - target_lufs) < abs(lufs_a - target_lufs)

    # 4. Media, copy & governance metadata
    meta_a = _collect_media_meta(base_p)
    meta_b = _collect_media_meta(rev_p)

    # 5. Overall verdict
    if regressions > 0 or score_delta < 0:
        verdict = "REGRESSION_DETECTED"
    elif improvements > 0 or score_delta > 0:
        verdict = "IMPROVED"
    elif not added and not removed and not modified:
        verdict = "UNCHANGED"
    else:
        verdict = "UPDATED_NEUTRAL"

    report: dict[str, Any] = {
        "schema": "muse_delivery_diff_v29",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "label_base": str(label_base or base_p.name),
        "label_revised": str(label_revised or rev_p.name),
        "base_dir": str(base_p),
        "revised_dir": str(rev_p),
        "revision_verdict": verdict,
        "file_diff": {
            "base_files_count": len(snap_a),
            "revised_files_count": len(snap_b),
            "added_count": len(added),
            "removed_count": len(removed),
            "modified_count": len(modified),
            "unchanged_count": unchanged_count,
            "base_bytes": base_bytes,
            "revised_bytes": rev_bytes,
            "delta_bytes": rev_bytes - base_bytes,
            "added": added,
            "removed": removed,
            "modified": modified,
        },
        "gate_diff": {
            "base_verdict": gate_a.get("verdict"),
            "revised_verdict": gate_b.get("verdict"),
            "base_score": score_a,
            "revised_score": score_b,
            "score_delta": score_delta,
            "improvements_count": improvements,
            "regressions_count": regressions,
            "check_transitions": transitions,
        },
        "audio_diff": {
            "target_lufs": target_lufs,
            "base_lufs": lufs_a,
            "revised_lufs": lufs_b,
            "delta_lufs": delta_lufs,
            "drift_improved": drift_improved,
        },
        "media_diff": {
            "base_mp4_count": meta_a["mp4_count"],
            "revised_mp4_count": meta_b["mp4_count"],
            "base_srt_cues": meta_a["srt_cues"],
            "revised_srt_cues": meta_b["srt_cues"],
            "base_cover_count": meta_a["cover_count"],
            "revised_cover_count": meta_b["cover_count"],
            "copy_topic_changed": meta_a["topic"] != meta_b["topic"],
            "base_quality_score": meta_a["quality_score"],
            "revised_quality_score": meta_b["quality_score"],
        },
        "governance_diff": {
            "base_cert_fingerprint": meta_a["cert_root_fingerprint"],
            "revised_cert_fingerprint": meta_b["cert_root_fingerprint"],
            "cert_changed": meta_a["cert_root_fingerprint"] != meta_b["cert_root_fingerprint"],
            "base_rights_status": meta_a["rights_status"],
            "revised_rights_status": meta_b["rights_status"],
        },
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "REVISION_DIFF.html"
        html_path.write_text(_render_diff_html(report), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        md_lines = [
            f"# 商业交付改稿验收对比单：{report['label_base']} -> {report['label_revised']}",
            "",
            f"- **修订判定**：`{verdict}`｜**发布闸门得分**：{score_a} -> {score_b}（差值 {score_delta:+.1f}）｜**放行结论**：`{gate_a.get('verdict')}` -> `{gate_b.get('verdict')}`",
            f"- **文件变更**：新增 {len(added)} / 修改 {len(modified)} / 删除 {len(removed)} / 未变 {unchanged_count}｜**体积差值**：{rev_bytes - base_bytes:+,} bytes",
            "",
            "## V22 发布闸门分项变化",
            "",
            "| 检查项 | 基准版 | 修订版 | 变化 |",
            "| --- | --- | --- | --- |",
        ]
        for c in transitions:
            md_lines.append(f"| {c['label']} | `{c['base_status']}` | `{c['revised_status']}` | `{c['transition']}` |")
        md_path = out / "REVISION_DIFF.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        report["output_dir"] = str(out)
        report["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "delivery_diff.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "delivery_diff.json"
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse diff-delivery",
        description="Compare two delivery versions (v1 vs v2) and generate a SHA-256 verified client revision diff report.",
    )
    parser.add_argument("base_dir", help="Baseline delivery directory (v1)")
    parser.add_argument("revised_dir", help="Revised delivery directory (v2)")
    parser.add_argument("--base-label", default=None, help="Display label for baseline version")
    parser.add_argument("--revised-label", default=None, help="Display label for revised version")
    parser.add_argument("--glossary", default=None, help="Optional brand_glossary.json path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <revised_dir>/delivery_diff)")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 if REGRESSION_DETECTED")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = args.output_dir if args.output_dir is not None else (Path(args.revised_dir) / "delivery_diff")
    res = compare_deliveries(
        args.base_dir,
        args.revised_dir,
        glossary_path=args.glossary,
        label_base=args.base_label or Path(args.base_dir).name,
        label_revised=args.revised_label or Path(args.revised_dir).name,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.strict and res["revision_verdict"] == "REGRESSION_DETECTED":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
