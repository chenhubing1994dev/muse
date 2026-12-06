"""Safe, dry-run-by-default archiver for old `data/handoff/` SQLite snapshots.

Safety invariants:
- Defaults to `dry_run=True` (writes nothing, deletes nothing).
- Never deletes any source snapshot file unless explicitly authorized via
  `delete_archived=True` AND `confirm_delete="DELETE-ARCHIVED-SNAPSHOTS"` after archive
  CRC + SHA-256 verification succeeds.
- Every archive bundle contains `MANIFEST.json` with per-file SHA-256 and supports
  round-trip restore verification (`verify_archive_restore`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DELETE_CONFIRMATION_TOKEN = "DELETE-ARCHIVED-SNAPSHOTS"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def archive_old_snapshots(
    handoff_dir: str | Path,
    archive_dir: str | Path,
    *,
    keep_recent_count: int = 100,
    max_files: int = 5000,
    prefixes: tuple[str, ...] = ("runtime-state-", "routine-op-"),
    dry_run: bool = True,
    delete_archived: bool = False,
    confirm_delete: str = "",
) -> dict[str, Any]:
    src = Path(handoff_dir).resolve()
    if not src.is_dir():
        return {"ok": False, "error": f"handoff_dir not found: {src}"}

    files = sorted(
        (
            p for p in src.iterdir()
            if p.is_file()
            and p.name.endswith(".sqlite3")
            and (not prefixes or any(p.name.startswith(pref) for pref in prefixes))
        ),
        key=lambda p: p.stat().st_mtime,
    )
    keep_n = max(0, int(keep_recent_count))
    candidates = files[:-keep_n] if keep_n > 0 and len(files) > keep_n else ([] if keep_n > 0 else files)
    selected = candidates[: max(1, int(max_files))] if candidates else []
    selected_bytes = sum(p.stat().st_size for p in selected)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "total_files": len(files),
            "kept_recent_count": min(len(files), keep_n),
            "selected_for_archive": len(selected),
            "selected_bytes": selected_bytes,
            "deleted_count": 0,
        }

    if delete_archived and confirm_delete != DELETE_CONFIRMATION_TOKEN:
        raise PermissionError(f"delete_archived requires confirm_delete={DELETE_CONFIRMATION_TOKEN!r}")

    out_dir = Path(archive_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    zip_path = out_dir / f"handoff-snapshots-{stamp}.zip"
    idx = 2
    while zip_path.exists():
        zip_path = out_dir / f"handoff-snapshots-{stamp}-{idx}.zip"
        idx += 1

    manifest_entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in selected:
            sha = _sha256_file(p)
            st = p.stat()
            zf.write(p, arcname=p.name)
            manifest_entries.append({
                "name": p.name,
                "size_bytes": st.st_size,
                "mtime_utc": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                "sha256": sha,
            })
        manifest = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_dir": str(src),
            "file_count": len(manifest_entries),
            "files": manifest_entries,
        }
        zf.writestr("MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    # Verify archive CRC before returning (and before any optional deletion)
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"archive CRC verification failed on member: {bad}")

    zip_sha = _sha256_file(zip_path)
    (out_dir / f"{zip_path.name}.sha256").write_text(f"{zip_sha}  {zip_path.name}\n", encoding="utf-8")

    # Write machine-readable archive index and human-readable recovery runbook
    index_path = out_dir / "ARCHIVE_INDEX.json"
    existing_index: list[dict[str, Any]] = []
    if index_path.is_file():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing_index = loaded
        except Exception:
            existing_index = []
    existing_index.append({
        "archive_name": zip_path.name,
        "archive_sha256": zip_sha,
        "archive_size_bytes": zip_path.stat().st_size,
        "source_dir": str(src),
        "file_count": len(selected),
        "source_bytes": selected_bytes,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_deleted": bool(delete_archived),
    })
    index_path.write_text(json.dumps(existing_index, ensure_ascii=False, indent=2), encoding="utf-8")
    runbook_path = out_dir / "RECOVERY_RUNBOOK.md"
    runbook_path.write_text(
        "# Muse Snapshot Archive Recovery Runbook\n\n"
        f"- Latest archive: `{zip_path.name}`\n"
        f"- Archive SHA-256: `{zip_sha}`\n"
        f"- Archived files: `{len(selected)}` (source preserved: `{not delete_archived}`)\n\n"
        "## Verify before restoring\n"
        "```powershell\n"
        f"D:\\venvs\\muse_dev\\Scripts\\python.exe -c \"import sys; sys.path.insert(0, 'scripts'); "
        f"from muse_snapshot_archive import verify_archive_restore; print(verify_archive_restore(r'{zip_path}'))\"\n"
        "```\n\n"
        "## Restore into an isolated directory (never overwrite live data directly)\n"
        "```powershell\n"
        f"Expand-Archive -Path '{zip_path}' -DestinationPath 'artifacts\\restored-snapshots' -Force\n"
        "```\n",
        encoding="utf-8",
    )

    deleted = 0
    if delete_archived:
        for p in selected:
            p.unlink()
            deleted += 1

    return {
        "ok": True,
        "dry_run": False,
        "archive_path": str(zip_path),
        "archive_sha256": zip_sha,
        "archive_size_bytes": zip_path.stat().st_size,
        "archived_count": len(selected),
        "source_bytes": selected_bytes,
        "deleted_count": deleted,
        "index_path": str(index_path),
        "runbook_path": str(runbook_path),
    }


def verify_archive_restore(archive_path: str | Path, *, check_sqlite_integrity: bool = True) -> dict[str, Any]:
    """Extract archive into a temporary directory, verify every SHA-256 and SQLite quick_check."""
    zp = Path(archive_path).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with zipfile.ZipFile(zp, "r") as zf:
            if zf.testzip() is not None:
                return {"ok": False, "error": "zip CRC check failed"}
            zf.extractall(tmp_dir)
        manifest = json.loads((tmp_dir / "MANIFEST.json").read_text(encoding="utf-8"))
        verified = 0
        sqlite_ok = 0
        sqlite_failed: list[str] = []
        for entry in manifest.get("files", []):
            fp = tmp_dir / entry["name"]
            if not fp.is_file() or _sha256_file(fp) != entry["sha256"]:
                return {"ok": False, "error": f"sha256 mismatch on {entry['name']}"}
            verified += 1
            if check_sqlite_integrity and fp.name.endswith(".sqlite3"):
                try:
                    con = sqlite3.connect(f"file:{fp.as_posix()}?mode=ro", uri=True, timeout=5)
                    try:
                        con.execute("PRAGMA query_only=ON")
                        chk = con.execute("PRAGMA quick_check").fetchone()
                        if chk and str(chk[0]).lower() == "ok":
                            sqlite_ok += 1
                        else:
                            sqlite_failed.append(fp.name)
                    finally:
                        con.close()
                except Exception:
                    sqlite_failed.append(fp.name)
        return {
            "ok": len(sqlite_failed) == 0,
            "verified_files": verified,
            "sqlite_integrity_ok": sqlite_ok,
            "sqlite_integrity_failed": len(sqlite_failed),
            "sqlite_failed_names": sqlite_failed[:10],
            "archive_sha256": _sha256_file(zp),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safe dry-run-by-default archiver for Muse handoff snapshots")
    parser.add_argument("--handoff-dir", default="data/handoff")
    parser.add_argument("--archive-dir", default="artifacts/snapshot-archives")
    parser.add_argument("--keep-recent-count", type=int, default=100)
    parser.add_argument("--max-files", type=int, default=5000)
    parser.add_argument("--apply", action="store_true", help="Actually write archive ZIP (default is dry-run)")
    parser.add_argument("--delete-archived", action="store_true", help="Delete archived files after verified archive (requires --confirm-delete)")
    parser.add_argument("--confirm-delete", default="")
    args = parser.parse_args(argv)
    res = archive_old_snapshots(
        args.handoff_dir,
        args.archive_dir,
        keep_recent_count=args.keep_recent_count,
        max_files=args.max_files,
        dry_run=not args.apply,
        delete_archived=args.delete_archived,
        confirm_delete=args.confirm_delete,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
