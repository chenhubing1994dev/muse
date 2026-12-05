from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from muse.muse_commander import MuseCommander
from muse.task_queue import TaskQueue
from muse.video_capability_registry import VideoCapabilityRegistry
from muse.video_isolated_executor import IsolatedVideoCapabilityAdapter
from muse.video_isolated_executor_commander import enqueue_video_isolated_task


class VideoIsolatedCommanderIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.commander = MuseCommander(self.root / "commander", max_review_retries=0)
        self.work_root = self.root / "video-runs"
        self.work_root.mkdir()
        self.script = self.root / "render.py"
        self.script.write_text(
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'clip.mp4').write_bytes(b'commander-approved-video-stub')\n",
            encoding="utf-8",
        )
        self.adapter = IsolatedVideoCapabilityAdapter(
            workspace_root=self.root,
            task_database=self.commander.root / "tasks.sqlite3",
            work_root=self.work_root,
            adapter_id="stub-adapter",
            version="test",
            executable=sys.executable,
        )
        self.registry = VideoCapabilityRegistry()
        self.registry.register(self.adapter)
        self.plan = {
            "schema_version": 1,
            "adapter_id": "stub-adapter",
            "upstream_id": "ffmpeg-skill",
            "reviewed_commit": "2d5abe18aa211786783a1688da26e36931cd08f0",
            "license": "MIT",
            "commercial": False,
            "integration_mode": "external_process_only",
            "execution_mode": "external_process",
            "executable": sys.executable,
            "argv": ["{input_dir}/render.py", "{output_dir}"],
            "inputs": {"render.py": "render.py"},
            "output_allowlist": ["clip.mp4"],
            "timeout_seconds": 5,
            "max_stdout_bytes": 1024,
            "max_stderr_bytes": 1024,
            "max_file_bytes": 1024 * 1024,
            "max_total_output_bytes": 2 * 1024 * 1024,
            "allow_degradation": False,
        }

    def tearDown(self):
        self.commander.close()
        self.temp.cleanup()

    def submit(self, request_id="video-run-001"):
        return enqueue_video_isolated_task(
            self.commander, self.registry, self.plan, request_id=request_id,
        )

    def approve(self, submission):
        return self.commander.queue.issue_approval_credential(
            submission["task_id"],
            issuer="human:video-reviewer",
            source="video-isolated-commander-test",
            confirmation="APPROVE",
            payload_hash=submission["plan_sha256"],
        )

    def test_submission_waits_for_human_approval_and_does_not_launch(self):
        submission = self.submit()
        self.assertEqual(submission["task_status"], "waiting_approval")
        self.assertEqual(submission["risk"], "high")
        self.assertFalse(submission["dispatch_started"])
        outcome = self.commander.run_next(task_id=submission["task_id"])
        self.assertEqual(outcome["status"], "idle")
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_human_approved_ticket_runs_through_commander_grant_and_hash_bound_credential(self):
        submission = self.submit()
        credential = self.approve(submission)
        outcome = self.commander.run_next(
            task_id=submission["task_id"], approval_credential=credential, timeout_seconds=10,
        )

        self.assertEqual(outcome["status"], "succeeded", outcome)
        self.assertEqual(len(outcome["result"]["files"]), 1)
        artifact = Path(outcome["result"]["files"][0])
        expected = b"commander-approved-video-stub"
        self.assertEqual(artifact.read_bytes(), expected)
        self.assertEqual(
            hashlib.sha256(artifact.read_bytes()).hexdigest(),
            hashlib.sha256(expected).hexdigest(),
        )
        self.assertEqual(self.commander.adapters.audit[-1]["decision"], "allowed")
        self.assertEqual(self.commander.adapters.audit[-1]["adapter"], "muse_video_isolated_process")

        with TaskQueue(self.commander.root / "tasks.sqlite3") as queue:
            self.assertTrue(queue.verify_event_chain(submission["task_id"])["valid"])
            events = {event["event_type"] for event in queue.events(submission["task_id"], limit=100)}
        self.assertIn("approval.credential_consumed", events)
        self.assertIn("video.external_execution_started", events)
        self.assertIn("video.external_execution_completed", events)

    def test_rejected_latest_human_decision_revokes_commander_ticket_before_process_start(self):
        marker = self.root / "started.marker"
        self.script.write_text(
            "from pathlib import Path\nimport sys\n"
            f"Path({str(marker)!r}).write_text('started')\n"
            "(Path(sys.argv[1])/'clip.mp4').write_bytes(b'not-allowed')\n",
            encoding="utf-8",
        )
        submission = self.submit("video-revoked")
        credential = self.approve(submission)
        self.commander.queue.record_human_decision(
            submission["task_id"],
            decision="rejected",
            actor="human:video-reviewer",
            confirmation="REJECT",
            source="rejected-before-dispatch",
            payload_hash=submission["plan_sha256"],
        )
        outcome = self.commander.run_next(
            task_id=submission["task_id"], approval_credential=credential, timeout_seconds=10,
        )
        self.assertEqual(outcome["status"], "failed")
        self.assertFalse(marker.exists())
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_commander_timeout_signal_terminates_subprocess_and_cleans_staging(self):
        self.script.write_text(
            "import time\ntime.sleep(30)\n",
            encoding="utf-8",
        )
        self.plan["timeout_seconds"] = 20
        submission = self.submit("video-commander-timeout")
        credential = self.approve(submission)
        outcome = self.commander.run_next(
            task_id=submission["task_id"], approval_credential=credential, timeout_seconds=1,
        )
        self.assertEqual(outcome["status"], "failed")
        self.assertEqual(outcome["result"]["error_code"], "commander.timeout")
        self.assertIn("cleanup_wait=finished", outcome["result"]["detail"])
        self.assertEqual(list(self.work_root.iterdir()), [])
    def test_request_id_is_idempotent_and_rejects_a_changed_plan(self):
        first = self.submit("stable-video")
        second = self.submit("stable-video")
        self.assertEqual(first["task_id"], second["task_id"])
        self.assertTrue(second["idempotent_replay"])
        changed = dict(self.plan)
        changed["argv"] = ["{input_dir}/render.py", "{output_dir}", "--different"]
        with self.assertRaisesRegex(ValueError, "already bound"):
            enqueue_video_isolated_task(
                self.commander, self.registry, changed, request_id="stable-video",
            )


if __name__ == "__main__":
    unittest.main()
