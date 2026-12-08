import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from muse.task_queue import TaskQueue


class ApprovalCredentialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "tasks.sqlite3"
        with TaskQueue(self.database) as queue:
            self.first = queue.enqueue("first", {"goal": "first"})
            self.second = queue.enqueue("second", {"goal": "second"})

    def tearDown(self):
        self.temp.cleanup()

    def _issue(self, task_id, **kwargs):
        with TaskQueue(self.database) as queue:
            return queue.issue_approval_credential(
                task_id,
                issuer="human:alice",
                source="commander-api",
                confirmation="APPROVE",
                **kwargs,
            )

    def test_credential_is_ticket_bound_signed_and_one_time(self):
        credential = self._issue(self.first["id"], ttl_seconds=60)
        self.assertIsInstance(credential, str)
        with TaskQueue(self.database) as queue:
            claims = queue.consume_approval_credential(self.first["id"], credential)
            self.assertEqual(claims["ticket_id"], self.first["id"])
            self.assertEqual(claims["issuer"], "human:alice")
            self.assertEqual(claims["source"], "commander-api")
            self.assertTrue(claims["nonce"])
            with self.assertRaisesRegex(PermissionError, "consumed|replay"):
                queue.consume_approval_credential(self.first["id"], credential)
            rejected = [e for e in queue.events(self.first["id"]) if e["event_type"] == "approval.credential_rejected"]
            self.assertTrue(rejected)

    def test_wrong_ticket_is_rejected_and_audited(self):
        credential = self._issue(self.first["id"], ttl_seconds=60)
        with TaskQueue(self.database) as queue:
            with self.assertRaisesRegex(PermissionError, "ticket"):
                queue.consume_approval_credential(self.second["id"], credential)
            events = queue.events(self.second["id"])
            self.assertTrue(any(e["event_type"] == "approval.credential_rejected" for e in events))

    def test_expired_credential_is_rejected_and_audited(self):
        credential = self._issue(self.first["id"], ttl_seconds=1)
        with TaskQueue(self.database) as queue:
            future = queue._now_datetime() + timedelta(seconds=5)
            with patch.object(queue, "_now_datetime", return_value=future):
                with self.assertRaisesRegex(PermissionError, "expired"):
                    queue.consume_approval_credential(self.first["id"], credential)
            self.assertTrue(any(e["event_type"] == "approval.credential_rejected" for e in queue.events(self.first["id"])))

    def test_invalid_signature_is_rejected_and_audited(self):
        credential = self._issue(self.first["id"], ttl_seconds=60)
        forged = credential[:-1] + ("A" if credential[-1] != "A" else "B")
        with TaskQueue(self.database) as queue:
            with self.assertRaisesRegex(PermissionError, "signature|invalid"):
                queue.consume_approval_credential(self.first["id"], forged)
            self.assertTrue(any(e["event_type"] == "approval.credential_rejected" for e in queue.events(self.first["id"])))

    def test_concurrent_consumption_succeeds_exactly_once(self):
        credential = self._issue(self.first["id"], ttl_seconds=60)
        barrier = threading.Barrier(2)
        def consume():
            with TaskQueue(self.database) as queue:
                barrier.wait(timeout=5)
                try:
                    queue.consume_approval_credential(self.first["id"], credential)
                    return "accepted"
                except PermissionError:
                    return "rejected"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: consume(), range(2)))
        self.assertEqual(results.count("accepted"), 1)
        self.assertEqual(results.count("rejected"), 1)

    def test_event_hash_chain_detects_payload_tampering(self):
        with TaskQueue(self.database) as queue:
            queue.record_event(self.first["id"], "test.event", actor="test", payload={"value": 1})
            report = queue.verify_event_chain(self.first["id"])
            self.assertTrue(report["valid"])
            queue._connection.execute(
                "UPDATE task_events SET payload_json=? WHERE task_id=? AND event_type=?",
                ('{"value":2}', self.first["id"], "test.event"),
            )
            queue._connection.commit()
            report = queue.verify_event_chain(self.first["id"])
            self.assertFalse(report["valid"])
            self.assertEqual(report["reason"], "event_hash_mismatch")


if __name__ == "__main__":
    unittest.main()
