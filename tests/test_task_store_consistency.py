"""Tests for dual TaskQueue consistency auditing and safe backup-first reconciliation."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from muse.commander_api import handle_commander
from muse.muse_commander import MuseCommander
from muse.task_queue import TaskQueue
from muse.task_store_governance import (
    audit_task_store_consistency,
    migrate_tasks_to_authoritative_db,
)


class TaskStoreGovernanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.rt_db = self.ws / "data" / "tasks" / "muse.sqlite3"
        self.cmd_root = self.ws / "data" / "commander"
        self.cmd_db = self.cmd_root / "tasks.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_audit_detects_unified_vs_split_and_exposes_via_commander_api(self) -> None:
        with TaskQueue(self.rt_db) as rt_q:
            rt_q.enqueue("Runtime task", {"kind": "generic"})
        with MuseCommander(self.cmd_root) as cmd:
            cmd.submit_goal(
                "Commander task",
                [{"key": "s1", "title": "Step 1", "role": "researcher", "objective": "collect"}],
                plan_id="p-split-1",
            )

        audit = audit_task_store_consistency(self.ws)
        self.assertEqual(audit["verdict"], "split_non_overlapping")
        self.assertEqual(audit["runtime_store"]["task_count"], 1)
        self.assertEqual(audit["commander_store"]["task_count"], 1)
        self.assertEqual(audit["overlap_count"], 0)
        self.assertEqual(audit["divergent_count"], 0)

        code, body = handle_commander("GET", "/api/v1/commander/status", b"", self.ws)
        self.assertEqual(code, 200)
        self.assertIn("queue_consistency", body["status"])
        self.assertEqual(body["status"]["queue_consistency"]["verdict"], "split_non_overlapping")

        # Unified store verdict
        unified_audit = audit_task_store_consistency(self.ws, commander_db=self.rt_db, runtime_db=self.rt_db)
        self.assertEqual(unified_audit["verdict"], "unified_single_store")
        self.assertTrue(unified_audit["unified_store"])

    def test_safe_migration_dry_run_apply_idempotency_and_rollback(self) -> None:
        with TaskQueue(self.rt_db) as rt_q:
            rt_id = rt_q.enqueue("Runtime task", {"kind": "generic"})["id"]
        with MuseCommander(self.cmd_root) as cmd:
            plan = cmd.submit_goal(
                "Commander task",
                [{"key": "s1", "title": "Step 1", "role": "researcher", "objective": "collect"}],
                plan_id="p-mig-1",
            )
            cmd_id = plan["tickets"][0]["task_id"]

        # Dry-run writes nothing
        dry = migrate_tasks_to_authoritative_db(self.cmd_db, self.rt_db, dry_run=True)
        self.assertTrue(dry["ok"])
        self.assertEqual(dry["would_migrate_tasks"], 1)
        with TaskQueue(self.rt_db) as rt_q:
            self.assertIsNone(rt_q.get(cmd_id))

        # Apply with SQLite Online Backup API
        bdir = self.ws / "backups" / "mig-1"
        applied = migrate_tasks_to_authoritative_db(self.cmd_db, self.rt_db, dry_run=False, backup_dir=bdir)
        self.assertTrue(applied["ok"])
        self.assertEqual(applied["migrated_tasks"], 1)
        self.assertTrue(self.cmd_db.is_file())  # source never deleted
        self.assertTrue((bdir / "MIGRATION_BACKUP_MANIFEST.json").is_file())

        with TaskQueue(self.rt_db) as rt_q:
            self.assertIsNotNone(rt_q.get(rt_id))
            self.assertIsNotNone(rt_q.get(cmd_id))

        # Idempotent re-run copies 0 duplicates
        rerun = migrate_tasks_to_authoritative_db(self.cmd_db, self.rt_db, dry_run=False, backup_dir=self.ws / "backups" / "mig-2")
        self.assertTrue(rerun["ok"])
        self.assertEqual(rerun["migrated_tasks"], 0)
        self.assertEqual(rerun["skipped_existing"], 1)

        # Rollback from backup restores exact pre-migration state
        shutil.copy2(bdir / "target_tasks.sqlite3.bak", self.rt_db)
        with TaskQueue(self.rt_db) as rt_q:
            self.assertIsNotNone(rt_q.get(rt_id))
            self.assertIsNone(rt_q.get(cmd_id))


if __name__ == "__main__":
    unittest.main()
