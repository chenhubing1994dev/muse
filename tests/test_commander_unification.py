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
        self.single_calls: list[dict[str, Any]] = []

    def dispatch_commander_once(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {
            "status": "succeeded",
            "task_id": kwargs.get("task_id"),
            "result": {
                "plan_id": "ruflo-stub-plan",
                "orchestration_run_id": "orch-stub-001",
                "review": {"reviewer_id": "reviewer:stub", "review_id": "rev-stub-001", "approved": True},
            },
        }

    def dispatch_once(self, **kwargs: Any) -> dict[str, Any]:
        self.single_calls.append(kwargs)
        return {
            "status": "succeeded",
            "task_id": kwargs.get("task_id"),
            "result": {"agent_id": "agent-stub-01", "output": "ok"},
        }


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

    def test_submit_ruflo_dag_approval_receipt_chain_and_crash_recovery(self) -> None:
        from muse.audit import _verify_receipts

        cmd_root = self.ws / "data" / "commander"
        stub = _StubRuntime()
        with MuseCommander(cmd_root) as commander:
            submitted = commander.submit_ruflo_dag(
                "Audit Muse Ruflo DAG unification invariants",
                plan_id="p102-dag-001",
                require_approval=True,
            )
            self.assertEqual(submitted["status"], "waiting_approval")
            self.assertEqual(submitted["kind"], "ruflo_dag")
            # Idempotent re-submission returns exact same task_id
            dup = commander.submit_ruflo_dag(
                "Audit Muse Ruflo DAG unification invariants",
                plan_id="p102-dag-001",
                require_approval=True,
            )
            self.assertEqual(dup["task_id"], submitted["task_id"])

            with self.assertRaises(PermissionError):
                commander.approve_and_issue_credential(submitted["task_id"], approved_by="agent:bot")

            cred_info = commander.approve_and_issue_credential(
                submitted["task_id"], approved_by="user:owner"
            )
            self.assertTrue(cred_info["approval_credential"])

            first = commander.dispatch_runtime_ticket(
                submitted["task_id"],
                workspace=self.ws,
                approved=True,
                approval_credential=cred_info["approval_credential"],
                runtime=stub,
            )
            self.assertEqual(first["status"], "succeeded")
            self.assertTrue(first.get("receipt_sha256"))
            self.assertEqual(len(stub.calls), 1)
            self.assertTrue(commander.verify_receipt_chain()["ok"])
            self.assertEqual(commander.verify_receipt_chain()["count"], 1)
            self.assertTrue(_verify_receipts(cmd_root)["ok"])
            stored = commander.stored_result(submitted["task_id"])
            self.assertIsNotNone(stored)
            self.assertEqual(stored["receipt_sha256"], first["receipt_sha256"])

            # Second dispatch recovers from receipt without re-invoking runtime
            recovered = commander.dispatch_runtime_ticket(
                submitted["task_id"],
                workspace=self.ws,
                approved=True,
                approval_credential=cred_info["approval_credential"],
                runtime=stub,
            )
            self.assertTrue(recovered.get("recovered_from_receipt"))
            self.assertEqual(recovered["receipt_sha256"], first["receipt_sha256"])
            self.assertEqual(len(stub.calls), 1)

    def test_dispatch_runtime_ticket_single_agent_mode_and_corrupt_receipt_fail_closed(self) -> None:
        cmd_root = self.ws / "data" / "commander"
        stub = _StubRuntime()
        with MuseCommander(cmd_root) as commander:
            with self.assertRaises(ValueError):
                commander.dispatch_runtime_ticket("t-bad", workspace=self.ws, approved=True, runtime=stub, mode="invalid")

            res = commander.dispatch_runtime_ticket(
                "t-single-1", workspace=self.ws, approved=True, runtime=stub, mode="single_agent"
            )
            self.assertEqual(res["status"], "succeeded")
            self.assertEqual(len(stub.single_calls), 1)
            self.assertTrue(commander.verify_receipt_chain()["ok"])

            # Corrupt receipt chain fails closed before calling runtime
            commander.receipts.write_text("{not-valid-json\n", encoding="utf-8")
            corrupt = commander.dispatch_runtime_ticket(
                "t-single-2", workspace=self.ws, approved=True, runtime=stub, mode="single_agent"
            )
            self.assertEqual(corrupt["status"], "failed")
            self.assertEqual(corrupt["result"]["error_code"], "commander.receipt_chain_corrupt")
            self.assertEqual(len(stub.single_calls), 1)

    def test_unified_runtime_cli_dispatch_once_routes_through_commander_kill_switch(self) -> None:
        import io
        import json
        from contextlib import redirect_stdout
        from muse.unified_runtime import main as runtime_main

        cmd_root = self.ws / "data" / "commander"
        rt_db = self.ws / "data" / "tasks" / "muse.sqlite3"
        with MuseCommander(cmd_root, task_db=rt_db) as commander:
            commander.kill(actor="user:owner", reason="halt cli dispatch-once")
        with TaskQueue(rt_db) as q:
            t = q.enqueue("CLI single agent ticket", {"kind": "generic"})

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = runtime_main([
                "--database", str(rt_db),
                "--workspace", str(self.ws),
                "dispatch-once",
                "--approve",
                "--task-id", t["id"],
            ])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
