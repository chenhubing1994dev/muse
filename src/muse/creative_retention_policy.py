"""Safety-First Storage Retention & Tiered Cleanup Engine (`muse retention`).

Implements a double-locked, dry-run-by-default cleanup policy for local video studios:
  - Tier 1 (`tier1_temp_junk`): orphaned `.tmp`, `.part`, `.bak`, `._*` temp files
  - Tier 2 (`tier2_archived_intermediates`): intermediate scratch dirs (`intermediates/`,
    `render_cache/`, `frames/`, `tmp/`, `cache/`) and scratch `.wav`/`.pcm` ONLY inside
    projects that carry BOTH a V23 delivery certificate AND a V19 verified archive ZIP!
  - Tier 3 (`tier3_stale_backups`): excess `muse_studio_backup_*.zip` snapshots beyond
    `keep_backups` (default 5 newest always preserved)

Hard-shielded (NEVER touched): `.mp4` masters, `.srt` subtitles, `cover*` images,
`creative_pack.json`, `studio_preview.html`, `audio_master/`, `studio_memory/`, and all
governance/certificate/settlement/portal/archive directories.

Exports `RETENTION_AUDIT.html`, `RETENTION_AUDIT.md`, `retention_plan.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_TEMP_SUFFIXES = {".tmp", ".part", ".bak"}
_SCRATCH_DIR_NAMES = {"intermediates", "render_cache", "frames", "tmp", "cache"}
_PROTECTED_DIR_PARTS = {
    "studio_memory",
    "delivery_certificate",
    "publish_receipts",
    "sponsor_settlement",
    "rights_clearance",
    "client_portal",
    "closeout_report",
    "verified_archive",
    "audio_master",
    "studio_crm",
    "studio_watch",
    "studio_retention",
    "studio_cockpit",
    "studio_digest",
    "studio_revenue",
    "studio_roi",
    "delivery_diff",
}
_PROTECTED_EXTS = {".mp4", ".srt", ".ass", ".env", ".toml", ".jsonc"}
_PROTECTED_FILENAMES = {
    "creative_pack.json",
    "studio_preview.html",
    "SHA256SUMS.txt",
    "delivery_manifest.json",
    "podcast_master.mp3",
}


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_retention_policy._safe_json", exc)
        return {}


def _is_hard_shielded(fp: Path, root: Path, *, allow_stale_backup_zip: bool = False) -> bool:
    try:
        rel = fp.resolve().relative_to(root.resolve())
    except ValueError:
        return True
    parts_low = {p.lower() for p in rel.parts[:-1]}
    if parts_low & _PROTECTED_DIR_PARTS:
        return True
    if "studio_backups" in parts_low and not allow_stale_backup_zip:
        return True
    name_low = fp.name.lower()
    if fp.name in _PROTECTED_FILENAMES:
        return True
    if fp.suffix.lower() in _PROTECTED_EXTS:
        return True
    if name_low.startswith("cover") and fp.suffix.lower() in {".jpg", ".jpeg", ".png"}:
        return True
    return False


def _project_is_double_locked(proj: Path) -> tuple[bool, bool]:
    cert_ok = (proj / "delivery_certificate" / "delivery_certificate.json").is_file()
    arch_manifest = _safe_json(proj / "verified_archive" / "archive_manifest.json")
    bundle_file = str(arch_manifest.get("bundle_file") or "").strip()
    arch_ok = bool(bundle_file and (proj / "verified_archive" / bundle_file).is_file())
    return cert_ok, arch_ok


def _render_retention_html(plan: dict[str, Any]) -> str:
    mode = "APPLIED (已执行清理)" if plan["applied"] else "DRY-RUN (安全演练 · 零删除)"
    m_cls = "warn" if plan["applied"] else "ok"
    s = plan["summary"]
    rows = []
    for c in plan["candidates"][:150]:
        kb = round(int(c["bytes"]) / 1024.0, 1)
        st_lbl = "DELETED" if c.get("deleted") else "PLANNED"
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(c['tier'])}</code></td>"
            f"<td><code>{html.escape(c['rel_path'])}</code></td>"
            f"<td>{kb:,.1f} KB</td>"
            f"<td>{html.escape(c['reason'])}</td>"
            f"<td><span class='badge'>{st_lbl}</span></td>"
            "</tr>"
        )
    if not rows:
        rows.append("<tr><td colspan='5'>当前无可安全清理项，或所有项目尚未同时满足 V23 证书 + V19 归档双重锁定条件。</td></tr>")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Muse Studio 分层归档与存储瘦身审计</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif; background:#f6f7fb; color:#1c2434; margin:0; padding:28px; }}
  .wrap {{ max-width:1080px; margin:0 auto; }}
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
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>Muse Studio 分层归档与存储瘦身审计 <span class="badge {m_cls}">{html.escape(mode)}</span></h1>
    <div class="meta">扫描目录：{html.escape(plan['artifacts_root'])} · 生成时间 (UTC)：{html.escape(plan['generated_at'])} · 保留冷备份数：{plan['keep_backups']}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">可回收文件数</div><div class="val">{s['candidates_count']}</div></div>
      <div class="kpi"><div class="lbl">预计可释放空间</div><div class="val">{s['reclaimable_mb']} MB</div></div>
      <div class="kpi"><div class="lbl">实际已释放 / 删除</div><div class="val">{s['freed_mb']} MB ({s['deleted_count']})</div></div>
      <div class="kpi"><div class="lbl">受双锁保护跳过项目</div><div class="val">{s['protected_projects_skipped']} / {s['projects_scanned']}</div></div>
    </div>
  </div>
  <div class="card">
    <h2>分级清理候选明细</h2>
    <table>
      <thead><tr><th>层级</th><th>相对路径</th><th>大小</th><th>原因</th><th>状态</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def run_retention_policy(
    artifacts_root: str | Path,
    *,
    apply: bool = False,
    keep_backups: int = 5,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Audit (and optionally apply) double-locked storage retention cleanup under artifacts_root."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    keep_n = max(1, int(keep_backups))
    candidates: list[dict[str, Any]] = []
    seen_paths: set[Path] = set()

    def _add_candidate(fp: Path, tier: str, reason: str, *, allow_stale_backup_zip: bool = False) -> None:
        r_fp = fp.resolve()
        if r_fp in seen_paths or not r_fp.is_file():
            return
        if _is_hard_shielded(r_fp, root, allow_stale_backup_zip=allow_stale_backup_zip):
            return
        seen_paths.add(r_fp)
        candidates.append(
            {
                "tier": tier,
                "rel_path": r_fp.relative_to(root).as_posix(),
                "abs_path": str(r_fp),
                "bytes": int(r_fp.stat().st_size),
                "reason": reason,
                "allow_stale_backup_zip": allow_stale_backup_zip,
                "deleted": False,
            }
        )

    # 1. Tier 1: Orphaned temp/junk files across artifacts_root (outside protected dirs)
    for fp in sorted(root.rglob("*")):
        if not fp.is_file():
            continue
        if fp.name.startswith("._") or fp.suffix.lower() in _TEMP_SUFFIXES:
            _add_candidate(fp, "tier1_temp_junk", "临时/半成品残留文件")

    # 2. Tier 2: Intermediate scratch files ONLY inside double-locked (V23 Cert + V19 Archive) projects
    projects_scanned = 0
    double_locked_projects = 0
    protected_projects_skipped = 0
    seen_proj: set[Path] = set()
    for pack in sorted(root.rglob("creative_pack.json")):
        rel_parts = set(pack.relative_to(root).parts[:-1])
        if rel_parts & _PROTECTED_DIR_PARTS or "studio_backups" in rel_parts:
            continue
        proj = pack.parent.resolve()
        if proj in seen_proj:
            continue
        seen_proj.add(proj)
        projects_scanned += 1
        cert_ok, arch_ok = _project_is_double_locked(proj)
        if not (cert_ok and arch_ok):
            protected_projects_skipped += 1
            continue
        double_locked_projects += 1
        for fp in sorted(proj.rglob("*")):
            if not fp.is_file():
                continue
            p_rel = fp.relative_to(proj)
            p_parts_low = {p.lower() for p in p_rel.parts[:-1]}
            if p_parts_low & _SCRATCH_DIR_NAMES:
                _add_candidate(fp, "tier2_archived_intermediates", f"项目 `{proj.name}` 已双锁归档，中间缓存目录可瘦身")
            elif fp.suffix.lower() in {".wav", ".pcm"} and not (p_parts_low & {"audio_master", "podcast", "podcast_rss"}):
                _add_candidate(fp, "tier2_archived_intermediates", f"项目 `{proj.name}` 已双锁归档，未压缩中间音频可瘦身")

    # 3. Tier 3: Excess cold backup ZIPs beyond keep_backups newest
    bdir = root / "studio_backups"
    if bdir.is_dir():
        zips = sorted(bdir.glob("muse_studio_backup_*.zip"), key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
        for old_zip in zips[keep_n:]:
            _add_candidate(
                old_zip,
                "tier3_stale_backups",
                f"超出保留上限（已保留最新 {keep_n} 份冷备包）",
                allow_stale_backup_zip=True,
            )

    reclaimable_bytes = sum(int(c["bytes"]) for c in candidates)
    deleted_count = 0
    freed_bytes = 0
    if apply:
        for c in candidates:
            target = Path(c["abs_path"]).resolve()
            if _is_hard_shielded(target, root, allow_stale_backup_zip=bool(c["allow_stale_backup_zip"])):
                continue
            if target.is_file():
                target.unlink()
                c["deleted"] = True
                deleted_count += 1
                freed_bytes += int(c["bytes"])

    # Clean internal fields before serialization
    public_candidates = [
        {k: v for k, v in c.items() if k not in {"abs_path", "allow_stale_backup_zip"}}
        for c in candidates
    ]

    tier_counts = {
        "tier1_temp_junk": sum(1 for c in public_candidates if c["tier"] == "tier1_temp_junk"),
        "tier2_archived_intermediates": sum(1 for c in public_candidates if c["tier"] == "tier2_archived_intermediates"),
        "tier3_stale_backups": sum(1 for c in public_candidates if c["tier"] == "tier3_stale_backups"),
    }

    plan: dict[str, Any] = {
        "schema": "muse_retention_policy_v30",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "applied": bool(apply),
        "keep_backups": keep_n,
        "summary": {
            "projects_scanned": projects_scanned,
            "double_locked_projects": double_locked_projects,
            "protected_projects_skipped": protected_projects_skipped,
            "candidates_count": len(public_candidates),
            "reclaimable_bytes": reclaimable_bytes,
            "reclaimable_mb": round(reclaimable_bytes / (1024 * 1024), 2),
            "deleted_count": deleted_count,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "by_tier": tier_counts,
        },
        "candidates": public_candidates,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "RETENTION_AUDIT.html"
        html_path.write_text(_render_retention_html(plan), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        mode_txt = "已执行清理 (--apply)" if apply else "安全演练 (dry-run)"
        md_lines = [
            f"# Muse Studio 分层归档与存储瘦身审计（{mode_txt}）",
            "",
            f"- **扫描项目**：{projects_scanned}（已双锁可瘦身 {double_locked_projects} / 受保护跳过 {protected_projects_skipped}）",
            f"- **候选清理项**：{len(public_candidates)}（预计可释放 {plan['summary']['reclaimable_mb']} MB；本次已释放 {plan['summary']['freed_mb']} MB）",
            f"- **分档统计**：临时残留 {tier_counts['tier1_temp_junk']} / 已归档中间文件 {tier_counts['tier2_archived_intermediates']} / 超额旧冷备 {tier_counts['tier3_stale_backups']}",
            "",
        ]
        md_path = out / "RETENTION_AUDIT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        plan["output_dir"] = str(out)
        plan["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "json": "retention_plan.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "retention_plan.json"
        json_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return plan


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse retention",
        description="Safety-first double-locked storage retention & tiered cleanup engine (dry-run by default).",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Target artifacts root")
    parser.add_argument("--apply", action="store_true", help="Actually delete eligible files (default: safe dry-run)")
    parser.add_argument("--keep-backups", type=int, default=5, help="Number of newest studio cold backups to preserve")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/studio_retention)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = args.output_dir if args.output_dir is not None else (Path(args.artifacts_root) / "studio_retention")
    res = run_retention_policy(
        args.artifacts_root,
        apply=bool(args.apply),
        keep_backups=args.keep_backups,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
