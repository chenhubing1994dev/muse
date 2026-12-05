from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from muse.gemini_sidecar_api import GeminiSidecarService, payload_digest
from muse.gemini_api_cli import GeminiApiCliAdapter
from muse.philosophy import PhilosophyStore
from muse.status_api import create_status_server
from muse.task_queue import TaskQueue


class FakeGeminiAdapter:
    def __init__(self):
        self.request = None
        self.output = None
        self.executed = False

    def preview(self, request):
        return {
            "status": "planned",
            "argv": ["fake-gemini-api", request["command"], "<redacted>"],
            "execution_started": False,
            "network_access": False,
            "outbound_inputs": list(request.get("inputs", [])),
        }

    def execute(self, request, *, approval_credential=None, task_id=None, task_queue_path=None):
        if not approval_credential or not task_id or task_queue_path is None:
            raise PermissionError("approval credential required")
        with TaskQueue(task_queue_path) as queue:
            claims = queue.consume_approval_credential(task_id, approval_credential)
        if not isinstance(claims, dict) or claims.get("ticket_id") != task_id:
            raise PermissionError("approval credential invalid")
        self.executed = True
        self.request = dict(request)
        self.output = request.get("output")
        if self.output:
            Path(self.output).write_bytes(b"fake-cli-verified-artifact")
        return {"status": "running", "job_id": "fake-cli-job"}

    def verify(self, job_id, *, timeout=None):
        artifacts = [self.output] if self.output else []
        return {
            "status": "completed", "exit_code": 0,
            "stdout": "fake CLI success", "stderr": "", "artifacts": artifacts,
        }

    def cancel(self, job_id):
        return {"status": "cancelled", "tree_terminated": True}


class GeminiSidecarServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()
        self.output_dir = self.root / "generated"
        self.output_dir.mkdir()
        self.input_file = self.root / "brief.pdf"
        self.input_file.write_bytes(b"brief-content-v1")
        self.adapters = []

        def factory(registry, capability_id):
            adapter = FakeGeminiAdapter()
            self.adapters.append(adapter)
            return adapter

        self.service = GeminiSidecarService(
            self.root, self.root / "data" / "capabilities.sqlite3",
            adapter_factory=factory,
        )
        self.request = {
            "command": "image",
            "prompt": "Create a cinematic Muse mascot concept",
            "model": "gemini-nano-banana-2.1",
            "inputs": [str(self.input_file)],
            "output": str(self.output_dir / "mascot.png"),
        }
        self.body = {
            "request_id": "e2e-request-001",
            "request": self.request,
            "timeout_seconds": 90,
            "max_cost_usd": 1.25,
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_end_to_end_submit_approve_commander_verify_and_persist(self):
        submitted = self.service.enqueue(self.body)
        self.assertEqual(submitted["status"], "pending_approval")
        self.assertEqual(set(submitted), {"ticket_id", "preview", "status"})
        self.assertEqual(submitted["preview"]["status"], "planned")
        self.assertFalse(submitted["preview"]["execution_started"])
        self.assertFalse(any(adapter.executed for adapter in self.adapters))

        pending = self.service.pending_approvals()
        self.assertEqual(len(pending), 1)
        item = pending[0]
        self.assertEqual(item["payload_hash"], payload_digest(
            self.request, timeout_seconds=90, max_cost_usd=1.25,
        ))
        self.assertEqual(item["preview"]["input_files"][0]["path"], str(self.input_file.resolve()))
        self.assertEqual(item["preview"]["input_files"][0]["sha256"], __import__("hashlib").sha256(b"brief-content-v1").hexdigest())
        self.assertEqual(item["max_cost_usd"], 1.25)

        captured = []
        original = TaskQueue.issue_approval_credential

        def capture(queue, *args, **kwargs):
            credential = original(queue, *args, **kwargs)
            captured.append(credential)
            return credential

        with patch.object(TaskQueue, "issue_approval_credential", capture):
            decision = self.service.decide(
                submitted["ticket_id"],
                {
                    "decision": "approve",
                    "payload_hash": item["payload_hash"],
                    "confirmation": "APPROVE-GEMINI",
                },
                approver="human:dashboard-test",
            )
        self.assertEqual(decision, {"ticket_id": submitted["ticket_id"], "status": "succeeded"})
        self.assertTrue(any(adapter.executed for adapter in self.adapters))
        self.assertTrue((self.output_dir / "mascot.png").is_file())
        detail = self.service.task_detail(submitted["ticket_id"])
        with PhilosophyStore(self.root / "data" / "philosophy" / "muse.sqlite3") as philosophy:
            stored_experience = philosophy.connection.execute(
                "SELECT * FROM philosophy_experiences WHERE source_ref=? AND kind='success'",
                (f"gemini:ticket:{submitted['ticket_id']}",),
            ).fetchone()
            self.assertIsNotNone(stored_experience)
            self.assertEqual(stored_experience["epistemic_status"], "experience")
            metadata = json.loads(stored_experience["metadata_json"])
            self.assertEqual(
                metadata["execution_provenance"]["run_stage"],
                "commander_review_approved_and_artifacts_verified",
            )
        self.assertEqual(detail["status"], "verified_artifact")
        repeated = self.service.enqueue(self.body)
        self.assertEqual(repeated["ticket_id"], submitted["ticket_id"])
        self.assertEqual(repeated["status"], "succeeded")
        (self.output_dir / "mascot.png").write_bytes(b"tampered-after-success")
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "artifact_integrity_failed")
        with TaskQueue(self.service.task_db) as queue:
            self.assertNotIn("_approved", queue.get(submitted["ticket_id"])["payload"])
        self.assertTrue(Path(detail["artifacts"][0]).samefile(self.output_dir / "mascot.png"))
        self.assertTrue(any(event["event_type"] == "human.decision" for event in detail["events"]))
        self.assertTrue(any(event["event_type"] == "gemini.adapter_dispatch_completed" for event in detail["events"]))
        response_text = json.dumps(decision, ensure_ascii=False)
        self.assertTrue(captured)
        self.assertNotIn(captured[0], response_text)
        self.assertNotIn("grant.secret", response_text)

        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {
                    "decision": "approve",
                    "payload_hash": item["payload_hash"],
                    "confirmation": "APPROVE-GEMINI",
                },
                approver="human:dashboard-test",
            )

    def test_task_detail_returns_verification_evidence_from_dispatch_and_experience(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        self.service.decide(
            submitted["ticket_id"],
            {
                "decision": "approve",
                "payload_hash": pending["payload_hash"],
                "confirmation": "APPROVE-GEMINI",
            },
            approver="human:verification-test",
        )
        detail = self.service.task_detail(submitted["ticket_id"])
        self.assertEqual(detail["status"], "verified_artifact")
        self.assertIsInstance(detail["verification"], str)
        self.assertIn("exit_code=0", detail["verification"])
        self.assertIn("artifact_integrity=verified", detail["verification"])
        self.assertIn("experience=captured", detail["verification"])

    def test_cloud_and_paid_switches_remain_closed_after_dashboard_approval(self):
        configurations = (
            (
                "cloud-disabled",
                {
                    "MUSE_GEMINI_API_ENABLED": "0",
                    "MUSE_GEMINI_API_ALLOW_PAID": "1",
                    "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1",
                    "GEMINI_API_KEY": "fake-local-secret",
                },
            ),
            (
                "paid-disabled",
                {
                    "MUSE_GEMINI_API_ENABLED": "1",
                    "MUSE_GEMINI_API_ALLOW_PAID": "0",
                    "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1",
                    "GEMINI_API_KEY": "fake-local-secret",
                },
            ),
        )
        for suffix, environ in configurations:
            with self.subTest(policy=suffix), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "data").mkdir()
                output_dir = root / "output"
                output_dir.mkdir()
                process_starts = []

                def forbidden_popen(*args, **kwargs):
                    process_starts.append(args)
                    raise AssertionError("Gemini CLI must not start while cloud policy is disabled")

                adapter = GeminiApiCliAdapter(environ=environ, popen=forbidden_popen)
                service = GeminiSidecarService(
                    root, root / "data" / "capabilities.sqlite3",
                    adapter_factory=lambda registry, capability_id: adapter,
                )
                body = {
                    "request_id": f"policy-{suffix}",
                    "request": {
                        "command": "image", "prompt": "policy gate test",
                        "output": str(output_dir / "result.png"),
                    },
                    "timeout_seconds": 30,
                    "max_cost_usd": 0.5,
                }
                submitted = service.enqueue(body)
                pending = service.pending_approvals()[0]
                result = service.decide(
                    submitted["ticket_id"],
                    {
                        "decision": "approve",
                        "payload_hash": pending["payload_hash"],
                        "confirmation": "APPROVE-GEMINI",
                    },
                    approver=f"human:test-{suffix}",
                )
                self.assertEqual(result["status"], "failed")
                self.assertEqual(process_starts, [])
                self.assertEqual(service.task_detail(submitted["ticket_id"])["status"], "failed")

    def test_payload_digest_binds_prompt_model_output_timeout_and_cost_ceiling(self):
        base = payload_digest(self.request, timeout_seconds=90, max_cost_usd=1.25)
        for field, value in (
            ("prompt", "altered prompt"),
            ("model", "different-model"),
            ("output", str(self.output_dir / "different.png")),
        ):
            changed = dict(self.request)
            changed[field] = value
            self.assertNotEqual(
                payload_digest(changed, timeout_seconds=90, max_cost_usd=1.25), base,
            )
        self.assertNotEqual(payload_digest(self.request, timeout_seconds=91, max_cost_usd=1.25), base)
        self.assertNotEqual(payload_digest(self.request, timeout_seconds=90, max_cost_usd=1.26), base)

    def test_input_symlink_is_rejected_from_approval_manifest(self):
        linked = self.root / "linked-brief.txt"
        try:
            linked.symlink_to(self.input_file)
        except (OSError, NotImplementedError):
            self.skipTest("input symlink creation requires local privileges")
        request = dict(self.request)
        request["inputs"] = [str(linked)]
        with self.assertRaises(PermissionError):
            payload_digest(request, timeout_seconds=90, max_cost_usd=1.25)

    def test_payload_mutation_and_input_content_change_invalidate_approval(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        with TaskQueue(self.service.task_db) as queue:
            ticket = queue.get(submitted["ticket_id"])
            payload = ticket["payload"]
            payload["route_args"]["prompt"] = "different prompt"
            queue._connection.execute(
                "UPDATE tasks SET payload_json=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), submitted["ticket_id"]),
            )
            queue._connection.commit()
        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertFalse(any(adapter.executed for adapter in self.adapters))

    def test_input_file_hash_change_invalidates_approval(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        self.input_file.write_bytes(b"brief-content-v2")
        self.assertEqual(self.service.pending_approvals()[0]["status"], "payload_changed")
        repeated = self.service.enqueue(self.body)
        self.assertEqual(repeated["ticket_id"], submitted["ticket_id"])
        self.assertEqual(repeated["status"], "payload_changed")
        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )

    def test_payload_tampered_after_approval_is_rejected_by_commander_handler(self):
        from muse.muse_commander import MuseCommander
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        original = MuseCommander.run_next

        def tamper_then_dispatch(commander, **kwargs):
            with TaskQueue(self.service.task_db) as queue:
                ticket = queue.get(submitted["ticket_id"])
                payload = ticket["payload"]
                payload["route_args"]["prompt"] = "changed after approval"
                queue._connection.execute(
                    "UPDATE tasks SET payload_json=? WHERE id=?",
                    (json.dumps(payload, ensure_ascii=False), submitted["ticket_id"]),
                )
                queue._connection.commit()
            return original(commander, **kwargs)

        with patch.object(MuseCommander, "run_next", tamper_then_dispatch):
            result = self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertEqual(result["status"], "failed")
        self.assertFalse(any(adapter.executed for adapter in self.adapters))
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "failed")
        with PhilosophyStore(self.root / "data" / "philosophy" / "muse.sqlite3") as philosophy:
            captured = philosophy.connection.execute(
                "SELECT COUNT(*) FROM philosophy_experiences WHERE source_ref=? AND kind='success'",
                (f"gemini:ticket:{submitted['ticket_id']}",),
            ).fetchone()[0]
            self.assertEqual(captured, 0)

    def test_expired_approval_is_cancelled_and_cannot_be_replayed(self):
        submitted = self.service.enqueue(self.body)
        with TaskQueue(self.service.task_db) as queue:
            ticket = queue.get(submitted["ticket_id"])
            payload = ticket["payload"]
            payload["gemini_approval"]["expires_at"] = "2000-01-01T00:00:00+00:00"
            queue._connection.execute(
                "UPDATE tasks SET payload_json=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), submitted["ticket_id"]),
            )
            queue._connection.commit()
        pending = self.service.pending_approvals()[0]
        self.assertEqual(pending["status"], "expired")
        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "expired")
        repeated = self.service.enqueue(self.body)
        self.assertEqual(repeated["ticket_id"], submitted["ticket_id"])
        self.assertEqual(repeated["status"], "expired")

    def test_approved_ticket_can_resume_after_commander_gate_blocks_dispatch(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        original = __import__("muse.muse_commander", fromlist=["MuseCommander"]).MuseCommander.run_next
        calls = []

        def blocked_once(commander, **kwargs):
            calls.append(True)
            if len(calls) == 1:
                return {"status": "blocked", "gate": {"allowed": False, "reason": "safety_pause"}}
            return original(commander, **kwargs)

        with patch("muse.muse_commander.MuseCommander.run_next", blocked_once):
            first = self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
            self.assertEqual(first["status"], "execution_blocked")
            recovered = next(item for item in self.service.pending_approvals() if item["ticket_id"] == submitted["ticket_id"])
            self.assertEqual(recovered["status"], "execution_blocked")
            self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "execution_blocked")
            second = self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertEqual(second["status"], "succeeded")
        self.assertTrue(any(adapter.executed for adapter in self.adapters))
        with TaskQueue(self.service.task_db) as queue:
            credential_states = [
                row["status"] for row in queue._connection.execute(
                    "SELECT status FROM approval_credentials WHERE ticket_id=?",
                    (submitted["ticket_id"],),
                ).fetchall()
            ]
        self.assertCountEqual(credential_states, ["expired", "consumed"])

    def test_blocked_approval_expiry_is_reflected_in_task_detail_and_cannot_resume(self):
        from muse.muse_commander import MuseCommander
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]

        with patch.object(
            MuseCommander, "run_next",
            return_value={"status": "blocked", "gate": {"allowed": False, "reason": "safety_pause"}},
        ):
            blocked = self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertEqual(blocked["status"], "execution_blocked")
        with TaskQueue(self.service.task_db) as queue:
            ticket = queue.get(submitted["ticket_id"])
            payload = ticket["payload"]
            payload["gemini_approval"]["expires_at"] = "2000-01-01T00:00:00+00:00"
            queue._connection.execute(
                "UPDATE tasks SET payload_json=? WHERE id=?",
                (json.dumps(payload, ensure_ascii=False), submitted["ticket_id"]),
            )
            queue._connection.commit()

        pending_after_expiry = next(
            item for item in self.service.pending_approvals()
            if item["ticket_id"] == submitted["ticket_id"]
        )
        self.assertEqual(pending_after_expiry["status"], "expired")
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "expired")
        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertFalse(any(adapter.executed for adapter in self.adapters))
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "expired")

    def test_interrupted_dispatch_after_credential_consumption_is_quarantined_from_reapproval(self):
        from muse.muse_commander import MuseCommander

        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]

        def simulate_process_interruption(commander, **kwargs):
            claimed = commander.queue.claim_next(
                worker_id="simulated-crash", lease_seconds=30, task_id=submitted["ticket_id"],
            )
            self.assertIsNotNone(claimed)
            commander.queue.record_event(
                submitted["ticket_id"], "gemini.adapter_dispatch_started",
                actor="commander:gemini_api_cli",
                payload={"command": "image", "request_sha256": "a" * 64},
            )
            commander.queue.consume_approval_credential(
                submitted["ticket_id"], kwargs["approval_credential"],
            )
            raise SystemExit("simulated abrupt process termination")

        with patch.object(MuseCommander, "run_next", simulate_process_interruption):
            with self.assertRaises(SystemExit):
                self.service.decide(
                    submitted["ticket_id"],
                    {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                    approver="human:dashboard-test",
                )

        with TaskQueue(self.service.task_db) as queue:
            queue._connection.execute(
                "UPDATE tasks SET lease_expires_at=?, heartbeat_at=? WHERE id=?",
                ("2000-01-01T00:00:00+00:00", "2000-01-01T00:00:00+00:00", submitted["ticket_id"]),
            )
            queue._connection.commit()
            self.assertEqual(queue.recover_expired(now=queue._now()), 1)

        recovered = next(
            item for item in self.service.pending_approvals()
            if item["ticket_id"] == submitted["ticket_id"]
        )
        self.assertEqual(recovered["status"], "execution_interrupted")
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "execution_interrupted")
        with self.assertRaises(PermissionError):
            self.service.decide(
                submitted["ticket_id"],
                {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
                approver="human:dashboard-test",
            )
        self.assertFalse(any(adapter.executed for adapter in self.adapters))
        with TaskQueue(self.service.task_db) as queue:
            credential_states = [
                row["status"] for row in queue._connection.execute(
                    "SELECT status FROM approval_credentials WHERE ticket_id=?",
                    (submitted["ticket_id"],),
                ).fetchall()
            ]
        self.assertEqual(credential_states, ["consumed"])

    def test_task_detail_reconstructs_verified_result_when_commander_result_file_is_missing(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        decided = self.service.decide(
            submitted["ticket_id"],
            {"decision": "approve", "payload_hash": pending["payload_hash"], "confirmation": "APPROVE-GEMINI"},
            approver="human:dashboard-test",
        )
        self.assertEqual(decided["status"], "succeeded")
        result_file = self.service.commander_root / "results" / f"{submitted['ticket_id']}.json"
        self.assertTrue(result_file.is_file())
        result_file.unlink()

        detail = self.service.task_detail(submitted["ticket_id"])
        self.assertEqual(detail["status"], "verified_artifact")
        self.assertTrue(detail["result"]["recovered_from_task_queue"])
        self.assertEqual([Path(item).resolve() for item in detail["artifacts"]], [Path(self.request["output"]).resolve()])
        self.assertEqual(detail["experience"]["status"], "captured")

    def test_rejected_request_id_is_idempotent_and_never_reactivated(self):
        submitted = self.service.enqueue(self.body)
        pending = self.service.pending_approvals()[0]
        rejected = self.service.decide(
            submitted["ticket_id"],
            {"decision": "reject", "payload_hash": pending["payload_hash"], "confirmation": "REJECT-GEMINI"},
            approver="human:dashboard-test",
        )
        self.assertEqual(rejected["status"], "rejected")
        repeated = self.service.enqueue(self.body)
        self.assertEqual(repeated["ticket_id"], submitted["ticket_id"])
        self.assertEqual(repeated["status"], "rejected")
        self.assertEqual(self.service.task_detail(submitted["ticket_id"])["status"], "rejected")
        self.assertFalse(any(adapter.executed for adapter in self.adapters))


class GeminiSidecarHttpSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "data" / "tasks").mkdir(parents=True)
        (self.root / "data" / "products").mkdir(parents=True)
        self.task_token = "task-scope-secret-token-value-0123456789"
        self.dashboard_token = "dashboard-session-secret-value-0123456789"
        self.env = patch.dict(os.environ, {"MUSE_GEMINI_TASK_TOKEN": self.task_token}, clear=False)
        self.env.start()
        self.server, _ = create_status_server(
            task_db=self.root / "data" / "tasks" / "muse.sqlite3",
            progress_db=self.root / "data" / "progress.sqlite3",
            capability_db=self.root / "data" / "capabilities.sqlite3",
            products_dir=self.root / "data" / "products",
            token=self.dashboard_token,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.origin = self.base

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.env.stop()
        self.temp.cleanup()

    def _request(self, path, *, token=None, origin=None, host=None, method="GET", body=None, csrf=None):
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        if origin is not None:
            headers["Origin"] = origin
        if host is not None:
            headers["Host"] = host
        if csrf is not None:
            headers["X-Muse-CSRF"] = csrf
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_task_scope_cannot_read_or_post_to_approval_domain(self):
        status, _ = self._request("/api/v1/approvals/pending", token=self.task_token, origin=self.origin)
        self.assertEqual(status, 403)
        ticket_id = "a" * 32
        status, _ = self._request(
            f"/api/v1/approvals/{ticket_id}/decision",
            token=self.task_token, origin=self.origin, method="POST",
            body={"decision": "approve", "payload_hash": "0" * 64, "confirmation": "APPROVE-GEMINI"},
        )
        self.assertEqual(status, 403)

    def test_wrong_origin_host_and_missing_csrf_are_rejected(self):
        status, _ = self._request("/api/v1/approvals/pending", token=self.dashboard_token)
        self.assertEqual(status, 403)
        status, _ = self._request("/api/v1/approvals/pending", token=self.dashboard_token, origin=self.base + ":9")
        self.assertEqual(status, 403)
        status, _ = self._request(
            "/api/v1/approvals/pending", token=self.dashboard_token,
            origin=self.origin, host="attacker.example",
        )
        self.assertEqual(status, 421)
        status, _ = self._request(
            "/api/v1/approvals/" + "a" * 32 + "/decision",
            token=self.dashboard_token, origin=self.origin, method="POST",
            body={"decision": "approve", "payload_hash": "0" * 64, "confirmation": "APPROVE-GEMINI"},
        )
        self.assertEqual(status, 403)

    def test_http_end_to_end_task_scope_to_dashboard_approval_and_commander_execution(self):
        output_dir = self.root / "http-output"
        output_dir.mkdir()
        input_file = self.root / "http-brief.txt"
        input_file.write_text("local input context", encoding="utf-8")
        adapters = []

        fake_cli_script = self.root / "fake-gemini-api.py"
        fake_cli_script.write_text(
            "import os, pathlib, sys\n"
            "args=sys.argv[1:]\n"
            "if '--out' in args: pathlib.Path(args[args.index('--out')+1]).write_bytes(b'fake-cli-output')\n"
            "print('fake_cli_key=' + os.environ.get('GEMINI_API_KEY',''))\n",
            encoding="utf-8",
        )
        fake_env = {
            "MUSE_GEMINI_API_ENABLED": "1",
            "MUSE_GEMINI_API_ALLOW_PAID": "1",
            "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1",
            "GEMINI_API_KEY": "fake-local-cli-secret",
        }

        def fake_cli_popen(argv, **kwargs):
            return subprocess.Popen([sys.executable, str(fake_cli_script), *argv[1:]], **kwargs)

        def factory(registry, capability_id):
            adapter = GeminiApiCliAdapter(
                executable="fake-gemini-api", environ=fake_env, popen=fake_cli_popen,
            )
            adapters.append(adapter)
            return adapter
        service = GeminiSidecarService(
            self.root, self.root / "data" / "http-capabilities.sqlite3",
            adapter_factory=factory,
        )
        body = {
            "request_id": "http-e2e-001",
            "request": {
                "command": "image", "prompt": "render Muse mascot",
                "model": "gemini-nano-banana-2.1",
                "inputs": [str(input_file)],
                "output": str(output_dir / "http-mascot.png"),
            },
            "timeout_seconds": 60,
            "max_cost_usd": 2.0,
        }
        captured = []
        original = TaskQueue.issue_approval_credential

        def capture(queue, *args, **kwargs):
            token = original(queue, *args, **kwargs)
            captured.append(token)
            return token

        with patch("muse.gemini_sidecar_api.GeminiSidecarService", return_value=service):
            status, submitted = self._request(
                "/v1/gemini/tasks", token=self.task_token, method="POST", body=body,
            )
            self.assertEqual(status, 202)
            ticket_id = submitted["ticket_id"]
            self.assertEqual(submitted["status"], "pending_approval")
            self.assertEqual(
                set(submitted),
                {
                    "ticket_id", "preview", "status",
                    # T5: status_api attaches the epistemic envelope to every JSON body.
                    "epistemic_tag", "epistemic_label_zh", "epistemic_scope",
                },
            )
            self.assertFalse(any(adapter._jobs for adapter in adapters))

            status, pending = self._request(
                "/api/v1/approvals/pending", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            approval = next(item for item in pending["approvals"] if item["ticket_id"] == ticket_id)
            status, csrf = self._request(
                "/api/v1/approvals/csrf", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)

            with patch.object(TaskQueue, "issue_approval_credential", capture):
                status, decided = self._request(
                    f"/api/v1/approvals/{ticket_id}/decision",
                    token=self.dashboard_token, origin=self.origin, method="POST",
                    csrf=csrf["csrf_token"],
                    body={
                        "decision": "approve",
                        "payload_hash": approval["payload_hash"],
                        "confirmation": "APPROVE-GEMINI",
                    },
                )
            self.assertEqual(status, 200)
            self.assertEqual(decided["status"], "succeeded")
            self.assertTrue((output_dir / "http-mascot.png").is_file())

            status, dashboard_detail = self._request(
                f"/api/v1/gemini/tasks/{ticket_id}", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            self.assertEqual(dashboard_detail["status"], "verified_artifact")
            self.assertEqual(dashboard_detail["experience"]["status"], "captured")
            self.assertTrue(any(event["event_type"] == "gemini.experience_captured" for event in dashboard_detail["events"]))
            status, task_detail = self._request(
                f"/v1/gemini/tasks/{ticket_id}", token=self.task_token,
            )
            self.assertEqual(status, 200)
            self.assertEqual(task_detail["status"], "verified_artifact")
            all_responses = json.dumps([submitted, pending, csrf, decided, dashboard_detail, task_detail])
            self.assertTrue(captured)
            self.assertNotIn(captured[0], all_responses)
            self.assertNotIn("grant.secret", all_responses)
            self.assertNotIn(self.task_token, all_responses)
            self.assertNotIn(self.dashboard_token, all_responses)
            self.assertNotIn("fake-local-cli-secret", all_responses)
            self.assertTrue(any(adapter._jobs for adapter in adapters))
            self.assertNotIn("fake-local-cli-secret", all_responses)

    def test_http_ticket_recovers_after_commander_gate_block_with_same_id_and_single_use_credentials(self):
        from muse.muse_commander import MuseCommander

        output_dir = self.root / "http-recovery-output"
        output_dir.mkdir()
        input_file = self.root / "http-recovery-brief.txt"
        input_file.write_text("local-only test input", encoding="utf-8")
        fake_cli_script = self.root / "fake-gemini-recovery-cli.py"
        fake_cli_script.write_text(
            "import pathlib, sys\n"
            "args=sys.argv[1:]\n"
            "if '--out' in args: pathlib.Path(args[args.index('--out')+1]).write_bytes(b'fake-cli-output')\n"
            "print('fake_cli_completed')\n",
            encoding="utf-8",
        )
        fake_env = {
            "MUSE_GEMINI_API_ENABLED": "1",
            "MUSE_GEMINI_API_ALLOW_PAID": "1",
            "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1",
            "GEMINI_API_KEY": "fake-local-cli-secret",
        }
        adapters = []

        def fake_cli_popen(argv, **kwargs):
            return subprocess.Popen([sys.executable, str(fake_cli_script), *argv[1:]], **kwargs)

        def factory(registry, capability_id):
            adapter = GeminiApiCliAdapter(
                executable="fake-gemini-api", environ=fake_env, popen=fake_cli_popen,
            )
            adapters.append(adapter)
            return adapter

        service = GeminiSidecarService(
            self.root, self.root / "data" / "http-recovery-capabilities.sqlite3",
            adapter_factory=factory,
        )
        body = {
            "request_id": "http-recovery-stable-001",
            "request": {
                "command": "image", "prompt": "local fake CLI recovery test",
                "model": "gemini-nano-banana-2.1", "inputs": [str(input_file)],
                "output": str(output_dir / "recovered.png"),
            },
            "timeout_seconds": 60,
            "max_cost_usd": 0.5,
        }

        with patch("muse.gemini_sidecar_api.GeminiSidecarService", return_value=service):
            status, submitted = self._request(
                "/v1/gemini/tasks", token=self.task_token, method="POST", body=body,
            )
            self.assertEqual(status, 202)
            ticket_id = submitted["ticket_id"]
            self.assertEqual(submitted["status"], "pending_approval")

            status, replayed = self._request(
                "/v1/gemini/tasks", token=self.task_token, method="POST", body=body,
            )
            self.assertEqual(status, 202)
            self.assertEqual(replayed["ticket_id"], ticket_id)
            with TaskQueue(service.task_db) as queue:
                self.assertEqual(len([row for row in queue.list_tasks(limit=50) if row["id"] == ticket_id]), 1)

            status, pending = self._request(
                "/api/v1/approvals/pending", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            approval = next(item for item in pending["approvals"] if item["ticket_id"] == ticket_id)
            self.assertEqual(approval["status"], "pending_approval")
            status, csrf = self._request(
                "/api/v1/approvals/csrf", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)

            original_run_next = MuseCommander.run_next
            dispatch_calls = []

            def block_first_dispatch(commander, **kwargs):
                dispatch_calls.append(True)
                if len(dispatch_calls) == 1:
                    return {"status": "blocked", "gate": {"allowed": False, "reason": "test_safety_pause"}}
                return original_run_next(commander, **kwargs)

            issued_credentials = []
            original_issue = TaskQueue.issue_approval_credential

            def capture_credential(queue, *args, **kwargs):
                credential = original_issue(queue, *args, **kwargs)
                issued_credentials.append(credential)
                return credential

            decision_body = {
                "decision": "approve",
                "payload_hash": approval["payload_hash"],
                "confirmation": "APPROVE-GEMINI",
            }
            with patch.object(MuseCommander, "run_next", block_first_dispatch), patch.object(
                TaskQueue, "issue_approval_credential", capture_credential,
            ):
                status, blocked = self._request(
                    f"/api/v1/approvals/{ticket_id}/decision",
                    token=self.dashboard_token, origin=self.origin, method="POST",
                    csrf=csrf["csrf_token"], body=decision_body,
                )
                self.assertEqual(status, 200)
                self.assertEqual(blocked["ticket_id"], ticket_id)
                self.assertEqual(blocked["status"], "execution_blocked")

                status, recoverable = self._request(
                    "/api/v1/approvals/pending", token=self.dashboard_token, origin=self.origin,
                )
                self.assertEqual(status, 200)
                recovered_item = next(item for item in recoverable["approvals"] if item["ticket_id"] == ticket_id)
                self.assertEqual(recovered_item["status"], "execution_blocked")

                status, blocked_detail = self._request(
                    f"/v1/gemini/tasks/{ticket_id}", token=self.task_token, origin=self.origin,
                )
                self.assertEqual(status, 200)
                self.assertEqual(blocked_detail["ticket_id"], ticket_id)
                self.assertEqual(blocked_detail["status"], "execution_blocked")

                status, resumed = self._request(
                    f"/api/v1/approvals/{ticket_id}/decision",
                    token=self.dashboard_token, origin=self.origin, method="POST",
                    csrf=csrf["csrf_token"], body=decision_body,
                )
                self.assertEqual(status, 200)
                self.assertEqual(resumed["ticket_id"], ticket_id)
                self.assertEqual(resumed["status"], "succeeded")

            status, final_detail = self._request(
                f"/v1/gemini/tasks/{ticket_id}", token=self.task_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            self.assertEqual(final_detail["ticket_id"], ticket_id)
            self.assertEqual(final_detail["status"], "verified_artifact")
            self.assertEqual(final_detail["experience"]["status"], "captured")
            self.assertEqual(final_detail["verification"].split("; ")[0], "exit_code=0")
            self.assertEqual([Path(item).resolve() for item in final_detail["artifacts"]], [(output_dir / "recovered.png").resolve()])
            self.assertTrue((output_dir / "recovered.png").is_file())
            self.assertEqual(len(dispatch_calls), 2)
            self.assertEqual(len(issued_credentials), 2)
            self.assertNotEqual(issued_credentials[0], issued_credentials[1])

            with TaskQueue(service.task_db) as queue:
                credential_states = [
                    row["status"] for row in queue._connection.execute(
                        "SELECT status FROM approval_credentials WHERE ticket_id=?",
                        (ticket_id,),
                    ).fetchall()
                ]
                event_types = [event["event_type"] for event in queue.events(ticket_id)]
                with self.assertRaises(PermissionError):
                    queue.consume_approval_credential(ticket_id, issued_credentials[1])
            self.assertCountEqual(credential_states, ["expired", "consumed"])
            self.assertIn("gemini.dispatch_blocked", event_types)
            self.assertIn("gemini.adapter_dispatch_started", event_types)
            self.assertIn("gemini.adapter_dispatch_completed", event_types)
            self.assertIn("gemini.experience_captured", event_types)
            self.assertTrue(any(adapter._jobs for adapter in adapters))

    def test_dashboard_marks_interrupted_gemini_tasks_without_approve_or_reject_actions(self):
        source = (Path(__file__).resolve().parents[1] / "ui-prototype" / "os.js").read_text(encoding="utf-8")
        self.assertIn('execution_interrupted: "执行中断，需人工核对"', source)
        self.assertIn('if (["pending_approval", "execution_blocked"].includes(item.status)', source)
        self.assertNotIn('["pending_approval", "execution_blocked", "execution_interrupted"]', source)
        self.assertIn("if (!recovering)", source)

    def test_dashboard_can_view_and_download_only_integrity_verified_gemini_artifacts(self):
        output_dir = self.root / "gemini-download-output"
        output_dir.mkdir()
        service = GeminiSidecarService(
            self.root, self.root / "data" / "capabilities.sqlite3",
            adapter_factory=lambda registry, capability_id: FakeGeminiAdapter(),
        )
        body = {
            "request_id": "artifact-download-http-001",
            "request": {
                "command": "image", "prompt": "local artifact download verification",
                "output": str(output_dir / "verified.png"),
            },
            "timeout_seconds": 60,
            "max_cost_usd": 0.5,
        }
        with patch("muse.gemini_sidecar_api.GeminiSidecarService", return_value=service):
            status, submitted = self._request(
                "/v1/gemini/tasks", token=self.task_token, method="POST", body=body,
            )
            self.assertEqual(status, 202)
            ticket_id = submitted["ticket_id"]
            status, pending = self._request(
                "/api/v1/approvals/pending", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            approval = next(item for item in pending["approvals"] if item["ticket_id"] == ticket_id)
            status, csrf = self._request(
                "/api/v1/approvals/csrf", token=self.dashboard_token, origin=self.origin,
            )
            self.assertEqual(status, 200)
            status, decision = self._request(
                f"/api/v1/approvals/{ticket_id}/decision",
                token=self.dashboard_token, origin=self.origin, method="POST",
                csrf=csrf["csrf_token"], body={
                    "decision": "approve", "payload_hash": approval["payload_hash"],
                    "confirmation": "APPROVE-GEMINI",
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(decision["status"], "succeeded")
            detail = service.task_detail(ticket_id)
            self.assertEqual(detail["status"], "verified_artifact")
            artifact = Path(detail["artifacts"][0])
            expected = artifact.read_bytes()

            for suffix, disposition in (("?download=1", "attachment"), ("", "inline")):
                request = Request(
                    self.base + f"/api/v1/gemini/tasks/{ticket_id}/artifacts/0" + suffix,
                    headers={"Authorization": "Bearer " + self.dashboard_token, "Origin": self.origin},
                )
                with urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.headers["Content-Disposition"].startswith(disposition))
                    self.assertEqual(response.read(), expected)

            artifact.write_bytes(b"tampered-after-verification")
            request = Request(
                self.base + f"/api/v1/gemini/tasks/{ticket_id}/artifacts/0?download=1",
                headers={"Authorization": "Bearer " + self.dashboard_token, "Origin": self.origin},
            )
            with self.assertRaises(HTTPError) as caught:
                urlopen(request, timeout=5)
            self.assertEqual(caught.exception.code, 409)

    def test_dashboard_exposes_view_and_download_links_for_verified_gemini_artifacts(self):
        source = (Path(__file__).resolve().parents[1] / "ui-prototype" / "os.js").read_text(encoding="utf-8")
        self.assertIn("查看产物", source)
        self.assertIn("下载产物", source)
        self.assertIn('"/artifacts/" + String(index)', source)
        self.assertIn("gemini_ticket", source)
        self.assertIn("new URLSearchParams(location.search)", source)

    def test_csrf_token_is_only_available_to_dashboard_session(self):
        status, _ = self._request("/api/v1/approvals/csrf", token=self.task_token, origin=self.origin)
        self.assertEqual(status, 403)
        status, payload = self._request("/api/v1/approvals/csrf", token=self.dashboard_token, origin=self.origin)
        self.assertEqual(status, 200)
        self.assertTrue(payload["csrf_token"])
        self.assertNotIn(self.task_token, json.dumps(payload))
        self.assertNotIn(self.dashboard_token, json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
