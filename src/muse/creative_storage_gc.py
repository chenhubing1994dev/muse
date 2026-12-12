"""Safe Creator Studio Storage Auditor, SHA-256 Duplicate Finder & Orphaned Temp Reclaimer.

Read-only by default (`apply_temp_cleanup=False`). Protects every file referenced in any
`SHA256SUMS.txt` manifest inside `artifacts_root`, breaks down disk usage by studio asset class,
detects exact SHA-256 duplicate large files, lists archival candidates, and optionally prunes
only verified non-protected transient temp files (`._*`, `*.tmp`, `*.part`).
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_TEMP_SUFFIXES = {".tmp", ".part", ".bak"}


def _collect_protected_paths(root: Path) -> set[Path]:
    protected: set[Path] = set()
    for sums_file in root.rglob("SHA256SUMS.txt"):
        protected.add(sums_file.resolve())
        try:
            for line in sums_file.read_text(encoding="utf-8-sig").splitlines():
                parts = line.strip().split(None, 1)
                if len(parts) == 2:
                    protected.add((sums_file.parent / parts[1].strip()).resolve())
        except Exception as exc:
            record_suppressed_error("creative_storage_gc._collect_protected_paths", exc)
            continue
    return protected


def _is_temp_file(path: Path) -> bool:
    name = path.name
    return name.startswith("._") or path.suffix.lower() in _TEMP_SUFFIXES


def _classify_asset(rel_posix: str, path: Path) -> str:
    low = rel_posix.lower()
    suf = path.suffix.lower()
    if _is_temp_file(path) or "/kinetic_shots/" in f"/{low}" or "/tmp/" in f"/{low}":
        return "temp_and_scratch"
    if "/audio_master/" in f"/{low}" or suf in {".mp3", ".wav"}:
        return "audio_masters"
    if "/highlight_slices/" in f"/{low}" or "/slices_" in f"/{low}":
        return "highlight_slices"
    if "/localized/" in f"/{low}":
        return "localized_media"
    if "/carousel" in f"/{low}" or suf in {".jpg", ".jpeg", ".png", ".webp"}:
        return "covers_and_carousels"
    if suf in {".mp4", ".mov", ".mkv"}:
        return "master_videos"
    return "other"


def audit_studio_storage(
    artifacts_root: str | Path = "artifacts",
    *,
    min_dup_bytes: int = 1_048_576,
    older_than_days: int = 14,
    apply_temp_cleanup: bool = False,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Audit disk usage, exact SHA-256 duplicates, archival runs, and optionally reclaim orphaned temp files."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts directory not found: {root}")

    protected = _collect_protected_paths(root)
    categories: dict[str, dict[str, Any]] = defaultdict(lambda: {"files": 0, "bytes": 0})
    size_buckets: dict[int, list[Path]] = defaultdict(list)
    orphaned_temps: list[dict[str, Any]] = []
    total_files = 0
    total_bytes = 0

    for fp in root.rglob("*"):
        if not fp.is_file():
            continue
        res_fp = fp.resolve()
        try:
            size = res_fp.stat().st_size
        except OSError:
            continue
        total_files += 1
        total_bytes += size
        rel = res_fp.relative_to(root).as_posix()
        cat = _classify_asset(rel, res_fp)
        categories[cat]["files"] += 1
        categories[cat]["bytes"] += size

        if size >= max(1024, int(min_dup_bytes)):
            size_buckets[size].append(res_fp)

        if _is_temp_file(res_fp) and res_fp not in protected:
            orphaned_temps.append({"rel_path": rel, "bytes": size, "abs_path": res_fp})

    # Exact SHA-256 duplicate detection among same-size large files
    duplicate_groups: list[dict[str, Any]] = []
    reclaimable_dup_bytes = 0
    for size, paths in size_buckets.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for p in paths:
            try:
                by_hash[_sha256_file(p)].append(p)
            except OSError:
                continue
        for digest, matches in by_hash.items():
            if len(matches) < 2:
                continue
            rels = sorted(m.relative_to(root).as_posix() for m in matches)
            extra_bytes = size * (len(matches) - 1)
            reclaimable_dup_bytes += extra_bytes
            duplicate_groups.append({
                "sha256": digest,
                "each_mb": round(size / (1024 * 1024), 2),
                "copies": len(matches),
                "reclaimable_mb": round(extra_bytes / (1024 * 1024), 2),
                "files": rels,
            })
    duplicate_groups.sort(key=lambda g: -float(g["reclaimable_mb"]))

    # Archival candidates (top-level directories older than N days)
    cutoff_ts = time.time() - max(1, int(older_than_days)) * 86400.0
    archival_candidates: list[dict[str, Any]] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        mtimes = [p.stat().st_mtime for p in child.rglob("*") if p.is_file()]
        if not mtimes:
            continue
        newest = max(mtimes)
        if newest < cutoff_ts:
            dir_bytes = sum(p.stat().st_size for p in child.rglob("*") if p.is_file())
            archival_candidates.append({
                "rel_dir": child.name,
                "size_mb": round(dir_bytes / (1024 * 1024), 2),
                "age_days": round((time.time() - newest) / 86400.0, 1),
            })

    # Optional safe cleanup of strictly non-protected orphaned temp files inside root
    deleted_files: list[str] = []
    freed_bytes = 0
    if apply_temp_cleanup:
        for item in orphaned_temps:
            p = item["abs_path"]
            if p in protected:
                continue
            try:
                p.relative_to(root)
            except ValueError:
                continue
            if p.is_file():
                p.unlink(missing_ok=True)
                deleted_files.append(item["rel_path"])
                freed_bytes += int(item["bytes"])

    cat_summary = {
        k: {"files": v["files"], "mb": round(v["bytes"] / (1024 * 1024), 2)}
        for k, v in sorted(categories.items(), key=lambda kv: -kv[1]["bytes"])
    }
    orphan_summary = [{"rel_path": x["rel_path"], "bytes": x["bytes"]} for x in orphaned_temps]
    reclaimable_temp_bytes = sum(x["bytes"] for x in orphaned_temps)

    report: dict[str, Any] = {
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "apply_temp_cleanup": bool(apply_temp_cleanup),
        "total_files": total_files,
        "total_storage_mb": round(total_bytes / (1024 * 1024), 2),
        "protected_manifest_files": len(protected),
        "by_category": cat_summary,
        "duplicate_groups_count": len(duplicate_groups),
        "reclaimable_duplicate_mb": round(reclaimable_dup_bytes / (1024 * 1024), 2),
        "duplicate_groups": duplicate_groups[:20],
        "orphaned_temp_count": len(orphan_summary),
        "reclaimable_temp_mb": round(reclaimable_temp_bytes / (1024 * 1024), 2),
        "orphaned_temp_files": orphan_summary[:30],
        "archival_candidates": archival_candidates,
        "cleanup_applied": {
            "deleted_count": len(deleted_files),
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "deleted_files": deleted_files,
        },
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        md_lines = [
            "# Muse Studio 存储空间体检与去重报告",
            "",
            f"- **扫描目录**：`{root}`",
            f"- **总占用**：**{report['total_storage_mb']} MB**（共 {total_files} 个文件，受 SHA256SUMS 保护文件 {len(protected)} 个）",
            f"- **大文件完全重复可回收**：`{report['reclaimable_duplicate_mb']} MB`（{len(duplicate_groups)} 组）",
            f"- **孤立临时文件可安全清理**：`{report['reclaimable_temp_mb']} MB`（{len(orphan_summary)} 个）",
            "",
            "## 按资产类型空间分布",
            "",
            "| 资产类别 | 文件数 | 占用 (MB) |",
            "|---|---|---|",
        ]
        for ck, cv in cat_summary.items():
            md_lines.append(f"| `{ck}` | {cv['files']} | {cv['mb']} |")
        if duplicate_groups:
            md_lines.extend(["", "## 重复大文件 Top 10", ""])
            for g in duplicate_groups[:10]:
                md_lines.append(f"- `{g['sha256'][:12]}..`（每份 {g['each_mb']} MB × {g['copies']}，可省 {g['reclaimable_mb']} MB）：{', '.join(g['files'])}")
        md_path = out / "STORAGE_AUDIT_REPORT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

        json_path = out / "storage_audit.json"
        json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["artifacts"] = {
            "markdown": {"file": md_path.name, "sha256": _sha256_file(md_path)},
            "json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        }

    return report
