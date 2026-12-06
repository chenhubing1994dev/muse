"""Strictly read-only capacity, integrity, and retention audit for `data/handoff/` SQLite snapshots.

Never modifies, moves, or deletes any snapshot file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def audit_snapshots(
    handoff_dir: str | Path,
    *,
    sample_integrity: int = 25,
    keep_recent_hours: int = 24,
) -> dict[str, Any]:
    root = Path(handoff_dir).resolve()
    if not root.is_dir():
        return {"ok": False, "error": f"directory not found: {root}"}

    files = sorted(
        (p for p in root.iterdir() if p.is_file() and p.name.endswith(".sqlite3")),
        key=lambda p: p.stat().st_mtime,
    )
    total_count = len(files)
    total_bytes = 0
    size_buckets: Counter[str] = Counter()
    by_day: Counter[str] = Counter()
    prefix_counts: Counter[str] = Counter()
    earliest_mtime: float | None = None
    latest_mtime: float | None = None

    now_ts = datetime.now(timezone.utc).timestamp()
    recent_cutoff = now_ts - max(1, int(keep_recent_hours)) * 3600
    recent_count = 0
    archivable_count = 0
    archivable_bytes = 0

    for p in files:
        st = p.stat()
        sz = st.st_size
        mt = st.st_mtime
        total_bytes += sz
        if earliest_mtime is None or mt < earliest_mtime:
            earliest_mtime = mt
        if latest_mtime is None or mt > latest_mtime:
            latest_mtime = mt
        if sz < 16 * 1024:
            size_buckets["<16KiB"] += 1
        elif sz < 64 * 1024:
            size_buckets["16KiB-64KiB"] += 1
        elif sz < 256 * 1024:
            size_buckets["64KiB-256KiB"] += 1
        else:
            size_buckets[">=256KiB"] += 1
        day = datetime.fromtimestamp(mt, tz=timezone.utc).strftime("%Y-%m-%d")
        by_day[day] += 1
        prefix = p.name.split("-202", 1)[0]
        prefix_counts[prefix] += 1
        if mt >= recent_cutoff:
            recent_count += 1
        else:
            archivable_count += 1
            archivable_bytes += sz

    # Deterministic stratified sample for PRAGMA quick_check & content dedup check
    sample_paths: list[Path] = []
    if total_count > 0 and sample_integrity > 0:
        step = max(1, total_count // sample_integrity)
        sample_paths = files[::step][:sample_integrity]
        if files[-1] not in sample_paths:
            sample_paths.append(files[-1])

    integrity_ok = 0
    integrity_failed: list[str] = []
    sample_tables: Counter[str] = Counter()
    sample_hashes: set[str] = set()
    for sp in sample_paths:
        try:
            sample_hashes.add(hashlib.sha256(sp.read_bytes()).hexdigest())
            con = sqlite3.connect(f"file:{sp.as_posix()}?mode=ro", uri=True, timeout=5)
            try:
                con.execute("PRAGMA query_only=ON")
                chk = con.execute("PRAGMA quick_check").fetchone()
                if chk and str(chk[0]).lower() == "ok":
                    integrity_ok += 1
                else:
                    integrity_failed.append(sp.name)
                tbls = tuple(sorted(r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()))
                sample_tables[",".join(tbls)] += 1
            finally:
                con.close()
        except Exception:
            integrity_failed.append(sp.name)

    return {
        "ok": True,
        "read_only": True,
        "handoff_dir": str(root),
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "total_sqlite_files": total_count,
        "total_bytes": total_bytes,
        "total_mib": round(total_bytes / (1024 * 1024), 2),
        "earliest_mtime_utc": datetime.fromtimestamp(earliest_mtime, tz=timezone.utc).isoformat() if earliest_mtime else None,
        "latest_mtime_utc": datetime.fromtimestamp(latest_mtime, tz=timezone.utc).isoformat() if latest_mtime else None,
        "size_distribution": dict(size_buckets),
        "prefix_distribution": dict(prefix_counts),
        "by_day_utc": dict(sorted(by_day.items())),
        "retention_preview": {
            "keep_recent_hours": keep_recent_hours,
            "keep_recent_count": recent_count,
            "archivable_candidate_count": archivable_count,
            "archivable_candidate_mib": round(archivable_bytes / (1024 * 1024), 2),
        },
        "integrity_sample": {
            "sampled": len(sample_paths),
            "ok": integrity_ok,
            "failed": len(integrity_failed),
            "failed_names": integrity_failed[:10],
            "unique_sha256_in_sample": len(sample_hashes),
            "table_schemas_seen": dict(sample_tables),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only audit of Muse handoff SQLite snapshots")
    parser.add_argument("--handoff-dir", default="data/handoff")
    parser.add_argument("--sample-integrity", type=int, default=25)
    parser.add_argument("--keep-recent-hours", type=int, default=24)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)
    report = audit_snapshots(
        args.handoff_dir,
        sample_integrity=args.sample_integrity,
        keep_recent_hours=args.keep_recent_hours,
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
