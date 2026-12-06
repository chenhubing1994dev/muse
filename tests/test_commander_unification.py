"""Characterization and unification tests for MuseCommander / MuseRuntime (P0-1 / B1)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from muse.commander_api import handle_commander
from muse.muse_commander import MuseCommander, unified_queue_snapshot
from muse.task_queue import TaskQueue
from muse_sidecar_main import prepare_data_root


class _StubRuntime:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def dispatch_commander_once(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {"status": "succeeded", "task_id": kwargs.get("task_id")}


class CommanderUnificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_commander_can_bind_shared_task_db_and_deduplicates_snapshot(self) -> None:
        shared_db = self.ws / "data" / "tasks" / "muse.sqlite3"
        cmd_root = self.ws / "data" / "commander"

        with MuseCommander(cmd_root, task_db=shared_db) as commander:
            plan = commander.submit_goal(
                "Unified queue test",
                [{"key": "step1", "title": "Low risk step", "role": "researcher", "objective": "collect notes"}],
                plan_id="unified-001",
            )
            tid = plan["tickets"][0]["task_id"]

        # Runtime TaskQueue sees the exact same ticket without cross-DB duplication
        with TaskQueue(shared_db) as rt_queue:
            row = rt_queue.get(tid)
            self.assertIsNotNone(row)
            self.assertEqual(row["status"], "queued")

        snap = unified_queue_snapshot(self.ws, commander_db=shared_db, runtime_db=shared_db)
        self.assertTrue(snap["unified_store"])
        self.assertEqual(len(snap["stores"]), 1)
        self.assertEqual(snap["counts"].get("queued"), 1)

    def test_unified_snapshot_aggregates_separate_stores_and_api_exposes_it(self) -> None:
        cmd_root = self.ws / "data" / "commander"
        rt_db = self.ws / "data" / "tasks" / "muse.sqlite3"

        with MuseCommander(cmd_root) as commander:
            commander.submit_goal(
                "Commander ticket",
                [{"key": "a", "title": "Step A", "role": "developer", "objective": "edit module"}],
                plan_id="split-a",
            )
        with TaskQueue(rt_db) as rt_queue:
            rt_queue.enqueue("Runtime ticket", {"kind": "generic"}, require_approval=True)

        snap = unified_queue_snapshot(self.ws)
        self.assertFalse(snap["unified_store"])
        self.assertEqual(len(snap["stores"]), 2)
        self.assertEqual(snap["counts"].get("waiting_approval"), 2)

        code, body = handle_commander("GET", "/api/v1/commander/status", b"", self.ws)
        self.assertEqual(code, 200)
        self.assertIn("unified_queue", body["status"])
        self.assertEqual(body["status"]["unified_queue"]["counts"]["waiting_approval"], 2)

    def test_dispatch_runtime_ticket_obeys_kill_switch_and_delegates_when_open(self) -> None:
        cmd_root = self.ws / "data" / "commander"
        stub = _StubRuntime()
        with MuseCommander(cmd_root) as commander:
            res_ok = commander.dispatch_runtime_ticket(
                "t-123", workspace=self.ws, approved=True, runtime=stub
            )
            self.assertEqual(res_ok["status"], "succeeded")
            self.assertEqual(len(stub.calls), 1)

            commander.kill(actor="user:owner", reason="emergency stop")
            res_blocked = commander.dispatch_runtime_ticket(
                "t-456", workspace=self.ws, approved=True, runtime=stub
            )
            self.assertEqual(res_blocked["status"], "blocked")
            # Runtime must NOT have been called while kill switch is active
            self.assertEqual(len(stub.calls), 1)

    def test_sidecar_prepare_data_root_initializes_commander_dir(self) -> None:
        paths = prepare_data_root(self.ws / "sidecar-root")
        self.assertIn("commander_root", paths)
        self.assertTrue(paths["commander_root"].is_dir())


if __name__ == "__main__":
    unittest.main()
