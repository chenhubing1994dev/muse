"""Regression tests for Commander-routed write endpoints (T2 / P1-11).

Verifies that inspiration capture, inspiration evolution, and Xuanshu Wiki writes
cannot bypass Muse Commander tickets, fail closed under the global KILL_SWITCH,
gate GPU/product evolutions behind human approval, and isolate ticket replay per store.
"""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from muse.audit import verify_chained_file
from muse.commander_gate import BypassCommanderError, commander_root
from muse.commander_routes import (
    HANDLER_CAPTURE,
    HANDLER_EVOLVE,
    HANDLER_XUANSHU,
    capture_inspiration_core,
    enqueue_evolution_core,
    require_commander_ticket,
    submit_and_wait,
    write_xuanshu_hypotheses_core,
)
from muse.metaphysics_label import symbolic_to_hypotheses
from muse.research_knowledge import ResearchKnowledgeStore
from muse.task_queue import TaskQueue
from muse.xuanshu_fusion import fuse


class CommanderRoutesTests(unittest.TestCase):
    def test_core_functions_fail_closed_without_running_commander_ticket_and_audit(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            knowledge_db = ws / "data" / "research" / "knowledge.sqlite3"
            task_db = ws / "data" / "tasks.sqlite3"
            fields = {
                "content": "Direct write attempt without ticket",
                "title": "Bypass attempt",
                "allow_external_research": False,
                "tags": [],
                "research_domains": [],
                "source": "user_manual",
            }
            with self.assertRaises(BypassCommanderError):
                capture_inspiration_core(ws, knowledge_db, fields, commander_ctx=None)
            with self.assertRaises(BypassCommanderError):
                enqueue_evolution_core(
                    ws,
                    task_db,
                    {"kind": "inspiration_evolution", "request_id": "a" * 32},
                    commander_ctx={"task_id": "fake-task", "commander_root": str(commander_root(ws))},
                )
            with self.assertRaises(BypassCommanderError):
                write_xuanshu_hypotheses_core(
                    ws,
                    knowledge_db,
                    {"hypotheses": []},
                    commander_ctx={"task_id": "fake-task", "commander_root": str(ws / "other")},
                )

            audit_path = commander_root(ws) / "bypass_audit.jsonl"
            self.assertTrue(audit_path.is_file())
            chain = verify_chained_file(audit_path)
            self.assertTrue(chain["ok"], chain)
            self.assertGreaterEqual(chain["count"], 3)
            self.assertFalse(knowledge_db.exists())
            self.assertFalse(task_db.exists())

    def test_capture_inspiration_routes_through_commander_ticket_with_receipt_and_replay(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            knowledge_db = ws / "data" / "research" / "knowledge.sqlite3"
            fields = {
                "content": "Use modular hooks for Cantonese retention experiments",
                "title": "Cantonese hook structure",
                "allow_external_research": True,
                "tags": ["cantonese", "hooks"],
                "research_domains": ["video"],
                "source": "muse_local_dashboard",
            }
            req_key = hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()

            first = submit_and_wait(
                ws,
                handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(knowledge_db), "fields": fields},
                title="Capture creator inspiration",
                objective="Record creator inspiration hypothesis",
                request_key=req_key,
            )
            self.assertEqual(first["status"], "succeeded")
            self.assertFalse(first["replayed"])
            self.assertTrue(first["ticket_id"])
            self.assertTrue(first["receipt_sha256"])
            self.assertEqual(first["output"]["title"], "Cantonese hook structure")

            with ResearchKnowledgeStore(knowledge_db) as store:
                node = store.get_node(first["output"]["id"])
            self.assertIsNotNone(node)
            self.assertEqual(node["metadata"]["commander_task_id"], first["ticket_id"])
            self.assertEqual(node["metadata"]["epistemic_status"], "creator_inspired_hypothesis_only")
            self.assertFalse(node["metadata"]["creator_context_is_evidence"])

            second = submit_and_wait(
                ws,
                handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(knowledge_db), "fields": fields},
                title="Capture creator inspiration",
                objective="Record creator inspiration hypothesis",
                request_key=req_key,
            )
            self.assertEqual(second["status"], "succeeded")
            self.assertTrue(second["replayed"])
            self.assertEqual(second["ticket_id"], first["ticket_id"])

            # Different store path must produce a distinct ticket, never replaying another store's output.
            other_db = ws / "data" / "research" / "knowledge_other.sqlite3"
            other = submit_and_wait(
                ws,
                handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(other_db), "fields": fields},
                title="Capture creator inspiration",
                objective="Record creator inspiration hypothesis",
                request_key=req_key,
            )
            self.assertEqual(other["status"], "succeeded")
            self.assertFalse(other["replayed"])
            self.assertNotEqual(other["ticket_id"], first["ticket_id"])
            self.assertTrue(other_db.is_file())

    def test_evolution_medium_risk_waits_for_human_approval_and_low_risk_enqueues(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            task_db = ws / "data" / "tasks.sqlite3"

            low_payload = {
                "kind": "inspiration_evolution",
                "request_id": "1" * 32,
                "inspiration_id": None,
                "enqueue_video": False,
                "aspect_ratios": ["9:16"],
                "create_offline_product": False,
            }
            low = submit_and_wait(
                ws,
                handler=HANDLER_EVOLVE,
                route_args={"task_path": str(task_db), "task_payload": low_payload},
                title="Evolve creator inspiration",
                objective="Low-risk inspiration evolution handoff",
                request_key=low_payload["request_id"],
            )
            self.assertEqual(low["status"], "succeeded")
            self.assertTrue(low["output"]["runtime_task_id"])
            with TaskQueue(task_db) as queue:
                queued = queue.get(low["output"]["runtime_task_id"])
            self.assertIsNotNone(queued)

            med_payload = {
                "kind": "inspiration_evolution",
                "request_id": "2" * 32,
                "inspiration_id": None,
                "enqueue_video": True,
                "aspect_ratios": ["9:16"],
                "create_offline_product": False,
            }
            med = submit_and_wait(
                ws,
                handler=HANDLER_EVOLVE,
                route_args={"task_path": str(task_db), "task_payload": med_payload},
                title="Evolve creator inspiration",
                objective="GPU video evolution handoff",
                request_key=med_payload["request_id"],
                risk_override="medium",
            )
            self.assertEqual(med["status"], "pending_approval")
            self.assertEqual(med["risk"], "medium")
            self.assertIsNone(med["output"])
            with TaskQueue(task_db) as queue:
                self.assertIsNone(queue.get_by_idempotency_key("inspiration-evolution:" + med_payload["request_id"]))

    def test_kill_switch_blocks_commander_routed_capture(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            knowledge_db = ws / "data" / "research" / "knowledge.sqlite3"
            kill_file = ws / "KILL_SWITCH"
            kill_file.write_text("emergency-stop", encoding="utf-8")

            fields = {
                "content": "Should not execute while KILL_SWITCH is present",
                "title": "Blocked inspiration",
                "allow_external_research": False,
                "tags": [],
                "research_domains": [],
                "source": "user_manual",
            }
            blocked = submit_and_wait(
                ws,
                handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(knowledge_db), "fields": fields},
                title="Capture creator inspiration",
                objective="Blocked by KILL_SWITCH",
                request_key="blocked-by-kill-switch",
            )
            self.assertEqual(blocked["status"], "queued")
            self.assertIsNotNone(blocked["gate"])
            self.assertFalse(knowledge_db.exists())

    def test_xuanshu_write_routes_through_commander_ticket_with_hypothesis_label(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            knowledge_db = ws / "data" / "research" / "knowledge.sqlite3"
            fused = fuse("How to improve retention?", seed="test-seed", symbolic_fallback=True)
            hypotheses = symbolic_to_hypotheses(fused)

            routed = submit_and_wait(
                ws,
                handler=HANDLER_XUANSHU,
                route_args={"knowledge_path": str(knowledge_db), "hypotheses": hypotheses},
                title="Write symbolic hypotheses to Research Wiki",
                objective="Persist labelled symbolic hypotheses",
                request_key="xuanshu-test-1",
            )
            self.assertEqual(routed["status"], "succeeded")
            self.assertTrue(routed["receipt_sha256"])
            self.assertIsInstance(routed["output"], dict)
            self.assertTrue(knowledge_db.is_file())

    def test_require_commander_ticket_rejects_handler_mismatch(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            # Even if a ticket exists, once succeeded (not running) it cannot be reused to bypass.
            knowledge_db = ws / "data" / "research" / "knowledge.sqlite3"
            fields = {
                "content": "Valid ticket first",
                "title": "Valid",
                "allow_external_research": False,
                "tags": [],
                "research_domains": [],
                "source": "user_manual",
            }
            routed = submit_and_wait(
                ws,
                handler=HANDLER_CAPTURE,
                route_args={"knowledge_path": str(knowledge_db), "fields": fields},
                title="Capture",
                objective="Valid",
                request_key="valid-then-reuse",
            )
            self.assertEqual(routed["status"], "succeeded")
            stale_ctx = {"task_id": routed["ticket_id"], "commander_root": str(commander_root(ws))}
            with self.assertRaises(BypassCommanderError):
                require_commander_ticket(
                    stale_ctx,
                    handler=HANDLER_CAPTURE,
                    function="capture_inspiration_core",
                    workspace_root=ws,
                )


if __name__ == "__main__":
    unittest.main()
