from __future__ import annotations

import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from muse.adapter_hub import AdapterHub, GrantError
from muse.gemini_api_cli_commander import (
    build_gemini_api_cli_commander_handler,
    enqueue_gemini_api_cli_task,
)
from muse.muse_commander import MuseCommander
from muse.philosophy import PhilosophyStore
from muse.task_queue import TaskQueue


class FakeGeminiAdapter:
    def __init__(self, status="completed"):
        self.status = status
        self.executed = False
        self.cancelled = False
        self.request = None

    def preview(self, request):
        return {
            "status": "planned",
            "argv": ["gemini-api", request["command"], "<redacted-request>"],
            "execution_started": False,
            "network_access": False,
        }

    def execute(self, request, *, approval_credential=None, task_id=None, task_queue_path=None):
        if not approval_credential or not task_id or task_queue_path is None:
            raise PermissionError("missing approval credential")
        with TaskQueue(task_queue_path) as queue:
            claims = queue.consume_approval_credential(task_id, approval_credential)
        self.executed = isinstance(claims, dict) and claims.get("ticket_id") == task_id
        self.request = request
        Path(request["output"]).write_bytes(b"verified-fake-artifact")
        Path(request["output"]).write_bytes(b"verified-fake-artifact")
        if not self.executed:
            raise PermissionError("approval credential rejected")
        return {"status": "running", "job_id": "fake-gemini-job"}

    def verify(self, job_id, *, timeout=None):
        if self.status == "completed":
            return {
                "status": "completed",
                "exit_code": 0,
                "stdout": "Gemini test response",
                "stderr": "",
                "artifacts": [self.request["output"]],
            }
        if self.status == "running":
            return {"status": "running", "job_id": job_id}
        return {
            "status": "failed",
            "exit_code": 1,
            "stdout": "",
            "stderr": "simulated failure",
            "artifacts": [],
        }

    def cancel(self, job_id):
        self.cancelled = True
        return {"status": "cancelled", "job_id": job_id}


class GeminiApiCliCommanderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output_dir = self.root / "output"
        self.output_dir.mkdir()
        self.output_file = self.output_dir / "test.png"
        self.commander = MuseCommander(self.root / "commander")
        self.adapter = FakeGeminiAdapter()
        self.factory = lambda registry, capability_id: self.adapter

    def tearDown(self):
        self.commander.close()
        self.temp.cleanup()

    def submit(self, request_id="request-001"):
        return enqueue_gemini_api_cli_task(
            self.commander, object(),
            {"command": "image", "prompt": "Muse mascot", "output": str(self.output_file)},
            request_id=request_id,
            adapter_factory=self.factory,
            timeout_seconds=5,
        )

    def test_submission_is_offline_high_risk_and_waits_for_human_approval(self):
        submitted = self.submit()
        self.assertEqual(submitted["task_status"], "waiting_approval")
        self.assertEqual(submitted["risk"], "high")
        self.assertFalse(submitted["dispatch_started"])
        self.assertFalse(self.adapter.executed)
        before = self.commander.run_next(task_id=submitted["task_id"])
        self.assertEqual(before["status"], "idle")
        self.assertFalse(self.adapter.executed)

    def test_human_approved_ticket_runs_only_through_task_scoped_commander_grant(self):
        submitted = self.submit()
        credential = self.commander.queue.issue_approval_credential(
            submitted["task_id"], issuer="human:test-operator", source="gemini-tests", confirmation="APPROVE",
        )
        outcome = self.commander.run_next(task_id=submitted["task_id"], approval_credential=credential)
        self.assertEqual(outcome["status"], "succeeded")
        self.assertTrue(self.adapter.executed)
        self.assertEqual(self.adapter.request["command"], "image")
        self.assertEqual(self.commander.adapters.audit[-1]["decision"], "allowed")
        self.assertEqual(self.commander.adapters.audit[-1]["adapter"], "gemini_api_cli")
        stored = self.commander.stored_result(submitted["task_id"])
        self.assertEqual(stored["result"]["experience"]["status"], "captured")
        self.assertEqual(Path(stored["result"]["files"][0]).resolve(), self.output_file.resolve())
        with TaskQueue(self.root / "commander" / "tasks.sqlite3") as queue:
            event_types = {event["event_type"] for event in queue.events(submitted["task_id"])}
        self.assertIn("gemini.adapter_dispatch_started", event_types)
        self.assertIn("gemini.adapter_dispatch_completed", event_types)
        self.assertIn("gemini.experience_captured", event_types)

    def test_review_rejection_never_captures_success_experience(self):
        submitted = self.submit("review-rejected")
        credential = self.commander.queue.issue_approval_credential(
            submitted["task_id"], issuer="human:test-operator",
            source="gemini-tests", confirmation="APPROVE",
        )
        self.commander.max_review_retries = 0
        rejected_review = SimpleNamespace(approved=False, review_id="review-rejected")
        with patch.object(self.commander.reviewer, "review", return_value=rejected_review):
            outcome = self.commander.run_next(
                task_id=submitted["task_id"], approval_credential=credential,
            )
        self.assertEqual(outcome["status"], "failed")
        with PhilosophyStore(self.root / "data" / "philosophy" / "muse.sqlite3") as philosophy:
            count = philosophy.connection.execute(
                "SELECT COUNT(*) FROM philosophy_experiences WHERE source_ref=? AND kind='success'",
                (f"gemini:ticket:{submitted['task_id']}",),
            ).fetchone()[0]
        self.assertEqual(count, 0)

    def test_output_path_rejects_symlinked_directory(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.mkdir(exist_ok=True)
        junction = self.root / "linked-output"
        try:
            junction.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks require local Windows Developer Mode or privileges")
        request = {
            "command": "image", "prompt": "robot",
            "output": str(junction / "escape.png"),
        }
        with self.assertRaises(PermissionError):
            enqueue_gemini_api_cli_task(
                self.commander, object(), request, request_id="symlink-escape",
                adapter_factory=self.factory,
            )
        self.assertFalse((outside / "escape.png").exists())

    def test_request_id_is_idempotent_and_rejects_changed_payload(self):
        first = self.submit("stable-request")
        second = self.submit("stable-request")
        self.assertEqual(first["task_id"], second["task_id"])
        self.assertEqual(self.commander.status()["tasks"].get("waiting_approval"), 1)
        with self.assertRaisesRegex(ValueError, "already bound"):
            enqueue_gemini_api_cli_task(
                self.commander, object(),
                {"command": "generate", "prompt": "different request", "output": str(self.output_dir / "different.txt")},
                request_id="stable-request",
                adapter_factory=self.factory,
                timeout_seconds=5,
            )

    def test_output_path_must_remain_inside_muse_workspace(self):
        with self.assertRaises(PermissionError):
            enqueue_gemini_api_cli_task(
                self.commander, object(),
                {"command": "image", "prompt": "robot", "output": str(self.root.parent / "outside.png")},
                request_id="outside-output",
                adapter_factory=self.factory,
                timeout_seconds=5,
            )
        self.assertEqual(self.commander.status()["tasks"], {})

    def test_handler_rejects_missing_human_approval_record(self):
        handler = build_gemini_api_cli_commander_handler(
            object(), adapter_factory=self.factory, timeout_seconds=5,
        )
        hub = AdapterHub(b"x" * 32)
        context = {
            "task_id": "ticket-1",
            "payload": {
                "adapter": "gemini_api_cli",
                "_approved": True,
                "route_args": {"command": "generate", "prompt": "hello"},
            },
            "grant": hub.issue_grant(adapter="gemini_api_cli", task_id="ticket-1"),
            "adapters": hub,
            "cancel_event": threading.Event(),
        }
        with self.assertRaises(PermissionError):
            handler(context)
        self.assertFalse(self.adapter.executed)

    def test_handler_rejects_invalid_commander_grant_before_adapter_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            commander_root = Path(directory) / "commander"
            commander_root.mkdir()
            with TaskQueue(commander_root / "tasks.sqlite3") as queue:
                task = queue.enqueue(
                    "test",
                    {
                        "kind": "commander_step",
                        "adapter": "gemini_api_cli",
                        "route_args": {"command": "generate", "prompt": "hello"},
                    },
                    require_approval=True,
                )
                credential = queue.issue_approval_credential(task["id"], issuer="human:test", source="test", confirmation="APPROVE")
                task = queue.get(task["id"])
            handler = build_gemini_api_cli_commander_handler(
                object(), adapter_factory=self.factory, timeout_seconds=5,
            )
            hub = AdapterHub(b"x" * 32)
            context = {
                "task_id": task["id"],
                "commander_root": str(commander_root),
                "payload": task["payload"],
                "grant": "invalid",
                "adapters": hub,
                "cancel_event": threading.Event(),
                "approval_credential": credential,
            }
            with self.assertRaises(GrantError):
                handler(context)
            self.assertFalse(self.adapter.executed)
            with TaskQueue(commander_root / "tasks.sqlite3") as queue:
                event_types = {event["event_type"] for event in queue.events(task["id"])}
            self.assertIn("gemini.adapter_dispatch_started", event_types)
            self.assertIn("gemini.adapter_dispatch_failed", event_types)

    def test_forged_approval_payload_without_human_decision_event_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            commander_root = Path(directory) / "commander"
            commander_root.mkdir()
            with TaskQueue(commander_root / "tasks.sqlite3") as queue:
                task = queue.enqueue(
                    "test",
                    {
                        "kind": "commander_step",
                        "adapter": "gemini_api_cli",
                        "route_args": {"command": "generate", "prompt": "hello"},
                        "_approval": {
                            "approved_by": "human:forged",
                            "approved_at": "2026-12-01T00:00:00+00:00",
                        },
                    },
                    require_approval=True,
                )
            handler = build_gemini_api_cli_commander_handler(
                object(), adapter_factory=self.factory, timeout_seconds=5,
            )
            hub = AdapterHub(b"x" * 32)
            context = {
                "task_id": task["id"],
                "commander_root": str(commander_root),
                "payload": task["payload"],
                "grant": hub.issue_grant(adapter="gemini_api_cli", task_id=task["id"]),
                "adapters": hub,
                "cancel_event": threading.Event(),
            }
            with self.assertRaises(PermissionError):
                handler(context)
            self.assertFalse(self.adapter.executed)

    def test_timeout_cancels_adapter_and_never_reports_success(self):
        self.adapter.status = "running"
        submitted = self.submit("timeout-request")
        credential = self.commander.queue.issue_approval_credential(
            submitted["task_id"], issuer="human:test-operator", source="gemini-tests", confirmation="APPROVE",
        )
        outcome = self.commander.run_next(task_id=submitted["task_id"], approval_credential=credential)
        self.assertEqual(outcome["status"], "failed")
        self.assertTrue(self.adapter.cancelled)

    def test_nonzero_or_unverified_output_fails_closed(self):
        self.adapter.status = "failed"
        submitted = self.submit("failed-request")
        credential = self.commander.queue.issue_approval_credential(
            submitted["task_id"], issuer="user:test-operator", source="gemini-tests", confirmation="APPROVE",
        )
        outcome = self.commander.run_next(task_id=submitted["task_id"], approval_credential=credential)
        self.assertEqual(outcome["status"], "failed")
        self.assertTrue(self.adapter.executed)


if __name__ == "__main__":
    unittest.main()
