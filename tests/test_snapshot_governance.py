"""Isolated tests for handoff snapshot audit and dry-run-by-default archiver."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from muse_snapshot_archive import DELETE_CONFIRMATION_TOKEN, archive_old_snapshots, verify_archive_restore
from muse_snapshot_audit import audit_snapshots


class SnapshotGovernanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.handoff = self.ws / "handoff"
        self.handoff.mkdir()
        for i in range(6):
            p = self.handoff / f"runtime-state-20261202T00000{i}Z-test{i}.sqlite3"
            con = sqlite3.connect(str(p))
            con.execute("CREATE TABLE state (k TEXT PRIMARY KEY, v TEXT)")
            con.execute("INSERT INTO state VALUES ('idx', ?)", (str(i),))
            con.commit()
            con.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_audit_and_dry_run_archive_and_verified_restore(self) -> None:
        rep = audit_snapshots(self.handoff, sample_integrity=6, keep_recent_hours=0)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["read_only"])
        self.assertEqual(rep["total_sqlite_files"], 6)
        self.assertEqual(rep["integrity_sample"]["ok"], 6)
        self.assertEqual(rep["integrity_sample"]["failed"], 0)

        # Dry-run writes nothing
        arc_dir = self.ws / "archives"
        dry = archive_old_snapshots(self.handoff, arc_dir, keep_recent_count=2, dry_run=True)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["selected_for_archive"], 4)
        self.assertFalse(arc_dir.exists())

        # Apply archive without deleting source
        applied = archive_old_snapshots(self.handoff, arc_dir, keep_recent_count=2, dry_run=False)
        self.assertTrue(applied["ok"])
        self.assertEqual(applied["archived_count"], 4)
        self.assertEqual(applied["deleted_count"], 0)
        self.assertEqual(len(list(self.handoff.glob("*.sqlite3"))), 6)

        # Verify round-trip restore SHA-256
        restored = verify_archive_restore(applied["archive_path"])
        self.assertTrue(restored["ok"])
        self.assertEqual(restored["verified_files"], 4)

        # Delete without confirmation token must fail closed
        with self.assertRaises(PermissionError):
            archive_old_snapshots(self.handoff, arc_dir, keep_recent_count=2, dry_run=False, delete_archived=True)

        # Explicit confirmation deletes only archived files
        deleted = archive_old_snapshots(
            self.handoff, arc_dir, keep_recent_count=2, dry_run=False,
            delete_archived=True, confirm_delete=DELETE_CONFIRMATION_TOKEN,
        )
        self.assertEqual(deleted["deleted_count"], 4)
        self.assertEqual(len(list(self.handoff.glob("*.sqlite3"))), 2)


if __name__ == "__main__":
    unittest.main()
