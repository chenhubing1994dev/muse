"""Studio Memory & Configuration Cold Backup / Disaster-Recovery Pack (`muse studio-backup`).

.. deprecated:: Phase 12
    Superseded by ``muse.soul_dna_director.export_sovereign_soul_archive``
    (Commander-governed, secret-free SHA-256 Sovereign Soul Archive via
    ``/api/v1/soul/soul-archive`` and ``muse soul-dna export``). Retained only for
    backward compatibility.

Exports, SHA-256 verifies, and zip-slip-safely restores ONLY safe, non-secret studio operational
knowledge under `artifacts_root`:
  - `studio_memory/**` (channel profiles, brand glossary, performance & telemetry ledgers, personas)
  - Optional project commercial & publishing ledgers (`publish_receipts.json`, `sponsor_settlement.json`)
NEVER reads or packages `.env`, `config/muse.toml`, API keys, or credentials.
"""
from __future__ import annotations

DEPRECATED_LEGACY_BACKUP_NOTICE = (
    "creative_studio_backup.py is deprecated since Phase 12; use muse.soul_dna_director "
    "(/api/v1/soul/soul-archive or `muse soul-dna export`)."
)

import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file

_SAFE_MEMORY_EXTS = {".json", ".md", ".csv", ".txt"}
_BLOCKED_NAMES = {".env", "muse.toml", "opencode.local.jsonc", "credentials.json", "secrets.json"}
_LEDGER_NAMES = {"publish_receipts.json", "sponsor_settlement.json"}


def _canonical_root(members: list[dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for row in sorted(members, key=lambda r: str(r["path"])):
        h.update(f"{row['path']}|{int(row['bytes'])}|{row['sha256']}\n".encode("utf-8"))
    return h.hexdigest()


def _is_safe_arcname(name: str) -> bool:
    if not name or name.startswith(("/", "\\")) or ":" in name:
        return False
    parts = Path(name).parts
    if any(p in {"..", ""} for p in parts):
        return False
    if Path(name).name.lower() in _BLOCKED_NAMES:
        return False
    return True


def _collect_backup_sources(root: Path, *, include_ledgers: bool) -> list[tuple[Path, str]]:
    collected: list[tuple[Path, str]] = []
    seen_arc: set[str] = set()

    mem_dir = root / "studio_memory"
    if mem_dir.is_dir():
        for fp in sorted(mem_dir.rglob("*")):
            if not fp.is_file() or fp.name.lower() in _BLOCKED_NAMES:
                continue
            if fp.suffix.lower() not in _SAFE_MEMORY_EXTS:
                continue
            arc = fp.relative_to(root).as_posix()
            if arc not in seen_arc:
                seen_arc.add(arc)
                collected.append((fp, arc))

    if include_ledgers:
        for fp in sorted(root.rglob("*.json")):
            if not fp.is_file() or fp.name not in _LEDGER_NAMES:
                continue
            rel = fp.relative_to(root)
            if "studio_backups" in rel.parts:
                continue
            arc = rel.as_posix()
            if arc not in seen_arc:
                seen_arc.add(arc)
                collected.append((fp, arc))

    return collected


def export_studio_backup(
    artifacts_root: str | Path,
    *,
    output_dir: str | Path | None = None,
    include_ledgers: bool = True,
    label: str | None = None,
) -> dict[str, Any]:
    """Export studio memory & commercial ledgers into a SHA-256 verified portable ZIP backup."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    out_root = Path(output_dir).resolve() if output_dir is not None else (root / "studio_backups")
    out_root.mkdir(parents=True, exist_ok=True)

    now_dt = datetime.now(timezone.utc)
    tag = f"_{''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in label)}" if label else ""
    zip_name = f"muse_studio_backup_{now_dt.strftime('%Y%m%d_%H%M%S')}{tag}.zip"
    zip_path = out_root / zip_name

    sources = _collect_backup_sources(root, include_ledgers=include_ledgers)
    members: list[dict[str, Any]] = []
    total_raw_bytes = 0

    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp, arc in sources:
            raw_bytes = fp.read_bytes()
            sha = hashlib.sha256(raw_bytes).hexdigest()
            size = len(raw_bytes)
            total_raw_bytes += size
            zf.writestr(arc, raw_bytes)
            members.append({"path": arc, "bytes": size, "sha256": sha})

        root_fp = _canonical_root(members)
        embedded = {
            "schema": "muse_studio_backup_v28",
            "created_at": now_dt.isoformat(),
            "source_root": str(root),
            "include_ledgers": bool(include_ledgers),
            "files_count": len(members),
            "total_uncompressed_bytes": total_raw_bytes,
            "root_fingerprint_sha256": root_fp,
            "members": members,
        }
        zf.writestr("BACKUP_MANIFEST.json", json.dumps(embedded, ensure_ascii=False, indent=2) + "\n")
        readme = (
            "# Muse Creator Studio Cold Backup\n\n"
            f"- Created (UTC): `{embedded['created_at']}`\n"
            f"- Files: `{len(members)}` ({total_raw_bytes} bytes)\n"
            f"- Canonical Root SHA-256: `{root_fp}`\n\n"
            "Verify: `python -m muse.main studio-backup verify <zip>`\n"
            "Restore: `python -m muse.main studio-backup restore <zip> <target_artifacts_root>`\n"
        )
        zf.writestr("BACKUP_README.md", readme)

    zip_sha = _sha256_file(zip_path)
    zip_bytes = zip_path.stat().st_size
    summary: dict[str, Any] = {
        "schema": "muse_studio_backup_v28",
        "created_at": now_dt.isoformat(),
        "artifacts_root": str(root),
        "output_dir": str(out_root),
        "backup_file": zip_name,
        "backup_path": str(zip_path),
        "backup_sha256": zip_sha,
        "backup_bytes": zip_bytes,
        "files_count": len(members),
        "total_uncompressed_bytes": total_raw_bytes,
        "root_fingerprint_sha256": root_fp,
        "include_ledgers": bool(include_ledgers),
        "members": members,
    }

    manifest_path = out_root / "studio_backup_manifest.json"
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text(
        f"{zip_sha}  {zip_name}\n{_sha256_file(manifest_path)}  {manifest_path.name}\n",
        encoding="utf-8",
    )
    return summary


def verify_studio_backup(zip_path: str | Path) -> dict[str, Any]:
    """Verify ZIP structure, zip-slip safety, every member SHA-256, and canonical root fingerprint."""
    zp = Path(zip_path).resolve()
    if not zp.is_file():
        raise FileNotFoundError(f"Backup archive not found: {zp}")

    unsafe_paths: list[str] = []
    missing_members: list[str] = []
    tampered_members: list[str] = []
    verified_entries: list[dict[str, Any]] = []

    with zipfile.ZipFile(zp, mode="r") as zf:
        names = zf.namelist()
        for n in names:
            if not _is_safe_arcname(n):
                unsafe_paths.append(n)
        if "BACKUP_MANIFEST.json" not in names:
            return {
                "verified_at": datetime.now(timezone.utc).isoformat(),
                "backup_path": str(zp),
                "valid": False,
                "error": "missing_backup_manifest",
                "unsafe_paths": unsafe_paths,
            }
        manifest = json.loads(zf.read("BACKUP_MANIFEST.json").decode("utf-8-sig"))
        expected = [m for m in (manifest.get("members") or []) if isinstance(m, dict)]
        name_set = set(names)
        for row in expected:
            arc = str(row["path"])
            if not _is_safe_arcname(arc):
                unsafe_paths.append(arc)
                continue
            if arc not in name_set:
                missing_members.append(arc)
                continue
            raw = zf.read(arc)
            sha = hashlib.sha256(raw).hexdigest()
            size = len(raw)
            if sha != str(row["sha256"]) or size != int(row["bytes"]):
                tampered_members.append(arc)
            verified_entries.append({"path": arc, "bytes": size, "sha256": sha})

    recomputed = _canonical_root(verified_entries)
    expected_root = str(manifest.get("root_fingerprint_sha256") or "")
    root_ok = (not unsafe_paths) and (not missing_members) and (not tampered_members) and (recomputed == expected_root)
    return {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "backup_path": str(zp),
        "valid": root_ok,
        "checked_members": len(expected),
        "unsafe_paths": unsafe_paths,
        "missing_members": missing_members,
        "tampered_members": tampered_members,
        "expected_root_fingerprint": expected_root,
        "recomputed_root_fingerprint": recomputed,
    }


def restore_studio_backup(
    zip_path: str | Path,
    target_artifacts_root: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Verify and safely restore a studio cold backup into target_artifacts_root."""
    ver = verify_studio_backup(zip_path)
    if not ver.get("valid"):
        raise ValueError(f"Backup verification failed; refusing restore: {ver}")

    zp = Path(zip_path).resolve()
    dest_root = Path(target_artifacts_root).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    restored: list[str] = []
    skipped: list[str] = []

    with zipfile.ZipFile(zp, mode="r") as zf:
        manifest = json.loads(zf.read("BACKUP_MANIFEST.json").decode("utf-8-sig"))
        for row in manifest.get("members") or []:
            arc = str(row["path"])
            out_fp = (dest_root / arc).resolve()
            if not str(out_fp).startswith(str(dest_root)):
                raise ValueError(f"Unsafe restore target outside root: {arc}")
            if out_fp.exists() and not overwrite:
                skipped.append(arc)
                continue
            out_fp.parent.mkdir(parents=True, exist_ok=True)
            out_fp.write_bytes(zf.read(arc))
            restored.append(arc)

    return {
        "restored_at": datetime.now(timezone.utc).isoformat(),
        "backup_path": str(zp),
        "target_artifacts_root": str(dest_root),
        "verified_ok": True,
        "restored_files": len(restored),
        "skipped_existing_files": len(skipped),
        "restored_paths": restored,
        "skipped_paths": skipped,
    }


def list_studio_backups(artifacts_root: str | Path) -> dict[str, Any]:
    root = Path(artifacts_root).resolve()
    bdir = root / "studio_backups"
    items: list[dict[str, Any]] = []
    if bdir.is_dir():
        for zp in sorted(bdir.glob("muse_studio_backup_*.zip"), reverse=True):
            items.append(
                {
                    "backup_file": zp.name,
                    "bytes": zp.stat().st_size,
                    "sha256": _sha256_file(zp),
                }
            )
    return {"artifacts_root": str(root), "backups_count": len(items), "backups": items}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse studio-backup",
        description="Export, verify, and restore safe cold backups of Muse Studio memory & commercial ledgers.",
    )
    sub = parser.add_subparsers(dest="action", required=True)

    p_exp = sub.add_parser("export", help="Create a verified studio cold backup ZIP")
    p_exp.add_argument("artifacts_root", nargs="?", default="artifacts")
    p_exp.add_argument("--output-dir", default=None)
    p_exp.add_argument("--no-ledgers", action="store_true", help="Backup studio_memory only without project ledgers")
    p_exp.add_argument("--label", default=None)

    p_ver = sub.add_parser("verify", help="Verify backup ZIP integrity and SHA-256 manifest")
    p_ver.add_argument("zip_path")

    p_res = sub.add_parser("restore", help="Verify and restore backup into a target artifacts directory")
    p_res.add_argument("zip_path")
    p_res.add_argument("target_artifacts_root")
    p_res.add_argument("--overwrite", action="store_true", help="Overwrite existing files at destination")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.action == "export":
        res = export_studio_backup(
            args.artifacts_root,
            output_dir=args.output_dir,
            include_ledgers=not bool(args.no_ledgers),
            label=args.label,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.action == "verify":
        res = verify_studio_backup(args.zip_path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("valid") else 2
    res = restore_studio_backup(args.zip_path, args.target_artifacts_root, overwrite=bool(args.overwrite))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
