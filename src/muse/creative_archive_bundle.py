"""Verified Portable Delivery Archive & Zip-Slip-Safe Cross-Machine Restore (`muse archive`).

Packages any Muse delivery directory into a self-verifying `.zip` containing an embedded SHA-256
`ARCHIVE_MANIFEST.json`, skips orphaned temp/intermediate files by default, verifies every archived
member's cryptographic digest and path safety before extraction, and re-verifies extracted disk files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file

_INTERMEDIATE_SUFFIXES = {".tmp", ".part", ".bak"}
_SLUG_RE = re.compile(r"[^0-9A-Za-z_\-]+")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_safe_member_path(name: str) -> bool:
    clean = name.replace("\\", "/")
    if not clean or clean.startswith("/") or ":" in clean.split("/")[0]:
        return False
    parts = [p for p in clean.split("/") if p not in {"", "."}]
    return all(p != ".." for p in parts)


def _should_skip(rel_path: Path, exclude_intermediates: bool) -> bool:
    name = rel_path.name
    if name.startswith("._") or rel_path.suffix.lower() in _INTERMEDIATE_SUFFIXES:
        return True
    if "verified_archive" in rel_path.parts:
        return True
    if exclude_intermediates and any(p in {"tmp", "temp", "__pycache__"} for p in rel_path.parts):
        return True
    return False


def export_verified_archive(
    target_dir: str | Path,
    *,
    output_dir: str | Path | None = None,
    exclude_intermediates: bool = True,
) -> dict[str, Any]:
    """Export a delivery directory into a self-verifying ZIP bundle with embedded SHA-256 manifest."""
    src = Path(target_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "verified_archive")
    out_root.mkdir(parents=True, exist_ok=True)

    slug = _SLUG_RE.sub("_", src.name).strip("_") or "delivery"
    zip_name = f"{slug}_verified_bundle.zip"
    zip_path = out_root / zip_name

    members: list[dict[str, Any]] = []
    total_raw_bytes = 0

    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(src.rglob("*")):
            if not fp.is_file():
                continue
            rel = fp.relative_to(src)
            if _should_skip(rel, exclude_intermediates):
                continue
            arcname = rel.as_posix()
            if fp.resolve() == zip_path.resolve():
                continue
            digest = _sha256_file(fp)
            size = fp.stat().st_size
            total_raw_bytes += size
            zf.write(fp, arcname=arcname)
            members.append({"path": arcname, "bytes": size, "sha256": digest})

        embedded_manifest = {
            "schema": "muse_verified_archive_v19",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_name": src.name,
            "files_count": len(members),
            "total_uncompressed_bytes": total_raw_bytes,
            "members": members,
        }
        zf.writestr("ARCHIVE_MANIFEST.json", json.dumps(embedded_manifest, ensure_ascii=False, indent=2) + "\n")

    zip_sha = _sha256_file(zip_path)
    zip_bytes = zip_path.stat().st_size
    ratio_pct = round((zip_bytes / max(1, total_raw_bytes)) * 100.0, 1) if total_raw_bytes else 100.0
    checksum_lines = [f"{zip_sha}  {zip_name}"]

    md_lines = [
        f"# 可验证交付归档包报告：{src.name}",
        "",
        f"- **归档文件**：`{zip_name}`（压缩后 {round(zip_bytes / (1024 * 1024), 2)} MB / 原始 {round(total_raw_bytes / (1024 * 1024), 2)} MB，体积比 {ratio_pct}%）",
        f"- **归档文件数**：{len(members)} 个（已内嵌 `ARCHIVE_MANIFEST.json` 逐文件 SHA-256 指纹）",
        f"- **归档 SHA-256**：`{zip_sha}`",
        "",
        "## 跨机恢复校验命令",
        "",
        f"```powershell\npython -m muse.main archive verify \"{zip_path}\"\npython -m muse.main archive restore \"{zip_path}\" --dest \"./restored_{slug}\"\n```",
        "",
    ]
    md_path = out_root / "ARCHIVE_REPORT.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    summary = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "source_dir": str(src),
        "bundle_file": zip_name,
        "bundle_path": str(zip_path),
        "bundle_bytes": zip_bytes,
        "bundle_sha256": zip_sha,
        "files_count": len(members),
        "total_uncompressed_bytes": total_raw_bytes,
        "compression_ratio_pct": ratio_pct,
        "exclude_intermediates": bool(exclude_intermediates),
        "report_md": md_path.name,
    }
    man_path = out_root / "archive_manifest.json"
    man_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    summary["sha256sums_file"] = sums_path.name
    return summary


def verify_archive_bundle(zip_path: str | Path) -> dict[str, Any]:
    """Verify every member inside a verified archive bundle for path safety and exact SHA-256 integrity."""
    zp = Path(zip_path).resolve()
    if not zp.is_file():
        raise FileNotFoundError(f"Archive bundle not found: {zp}")

    errors: list[str] = []
    checked = 0
    unsafe_paths: list[str] = []
    hash_mismatches: list[str] = []
    missing_members: list[str] = []

    with zipfile.ZipFile(zp, mode="r") as zf:
        names = zf.namelist()
        for nm in names:
            if not _is_safe_member_path(nm):
                unsafe_paths.append(nm)
        if unsafe_paths:
            errors.append(f"Unsafe zip-slip paths detected: {unsafe_paths[:5]}")

        if "ARCHIVE_MANIFEST.json" not in names:
            errors.append("Missing embedded ARCHIVE_MANIFEST.json")
            manifest = {"members": []}
        else:
            manifest = json.loads(zf.read("ARCHIVE_MANIFEST.json").decode("utf-8-sig"))

        for entry in manifest.get("members") or []:
            rel = str(entry.get("path") or "")
            expected_sha = str(entry.get("sha256") or "")
            if rel not in names:
                missing_members.append(rel)
                continue
            actual_sha = _sha256_bytes(zf.read(rel))
            checked += 1
            if actual_sha != expected_sha:
                hash_mismatches.append(rel)

    if missing_members:
        errors.append(f"Missing archived members: {missing_members[:5]}")
    if hash_mismatches:
        errors.append(f"SHA-256 mismatch on members: {hash_mismatches[:5]}")

    return {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "bundle_path": str(zp),
        "bundle_sha256": _sha256_file(zp),
        "passed": len(errors) == 0 and checked == len(manifest.get("members") or []),
        "checked_members": checked,
        "unsafe_paths": unsafe_paths,
        "missing_members": missing_members,
        "hash_mismatches": hash_mismatches,
        "errors": errors,
    }


def restore_verified_archive(zip_path: str | Path, dest_dir: str | Path) -> dict[str, Any]:
    """Verify archive bundle first (refusing tampered/zip-slip bundles), extract safely, and re-verify disk files."""
    pre = verify_archive_bundle(zip_path)
    if not pre["passed"]:
        raise ValueError(f"Refusing to restore invalid archive: {'; '.join(pre['errors'])}")

    zp = Path(zip_path).resolve()
    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    restored_count = 0
    post_mismatches: list[str] = []
    with zipfile.ZipFile(zp, mode="r") as zf:
        manifest = json.loads(zf.read("ARCHIVE_MANIFEST.json").decode("utf-8-sig"))
        for entry in manifest.get("members") or []:
            rel = str(entry["path"])
            expected_sha = str(entry["sha256"])
            target = (dest / rel).resolve()
            if dest not in target.parents and target != dest:
                raise ValueError(f"Zip-slip target rejected: {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(rel))
            if _sha256_file(target) != expected_sha:
                post_mismatches.append(rel)
            restored_count += 1

    return {
        "restored_at": datetime.now(timezone.utc).isoformat(),
        "bundle_path": str(zp),
        "dest_dir": str(dest),
        "passed": len(post_mismatches) == 0,
        "restored_files": restored_count,
        "post_mismatches": post_mismatches,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse archive",
        description="Verified Portable Delivery Archive & Zip-Slip-Safe Cross-Machine Restore.",
    )
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_exp = sub.add_parser("export", help="Export a delivery directory to a self-verifying ZIP bundle")
    p_exp.add_argument("target_dir", help="Delivery directory to archive")
    p_exp.add_argument("--output-dir", default=None, help="Output directory (default: <target_dir>/verified_archive)")
    p_exp.add_argument("--include-intermediates", action="store_true", help="Also include tmp/temp folders")

    p_ver = sub.add_parser("verify", help="Verify every file hash & zip-slip safety inside an archive bundle")
    p_ver.add_argument("zip_path", help="Path to *_verified_bundle.zip")

    p_res = sub.add_parser("restore", help="Safely verify and restore an archive bundle into a destination folder")
    p_res.add_argument("zip_path", help="Path to *_verified_bundle.zip")
    p_res.add_argument("--dest", required=True, help="Destination directory for restored files")

    args = parser.parse_args(argv)
    if args.subcmd == "export":
        res: Any = export_verified_archive(
            args.target_dir,
            output_dir=args.output_dir,
            exclude_intermediates=not bool(args.include_intermediates),
        )
    elif args.subcmd == "verify":
        res = verify_archive_bundle(args.zip_path)
    else:
        res = restore_verified_archive(args.zip_path, args.dest)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
