"""Behavioral tests covering governance contracts and CLI modules across the diagnostic matrix."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import muse.api_epistemics
import muse.capability_cli
import muse.chatgpt_bridge
import muse.cyber_cosmos
import muse.entrypoint_registry
import muse.epistemics
import muse.error_journal
import muse.expert_fleet
import muse.external_agents
import muse.intent_cli
import muse.legacy_memory_review
import muse.memory_migration
import muse.model_supervisor
import muse.obsidian_cli
import muse.progress_cli
import muse.redline_policy
import muse.research_wiki_review
import muse.source_freshness
import muse.workload_cli
from muse.memory import MemoryStore
from muse.progress import ProgressEventStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.task_queue import TaskQueue


class GovernanceAndCliMatrixTests(unittest.TestCase):
    def test_epistemics_and_api_epistemics_preserve_symbolic_locks_and_8_tag_contract(self) -> None:
        self.assertEqual(muse.epistemics.legacy_map_violations(), [])
        self.assertEqual(
            muse.epistemics.canonical_tag("engineering_experiment_comparison_not_external_evidence"),
            "experience",
        )
        sym = muse.epistemics.stamp("symbolic", source="yijing:seed", confidence=0.95)
        self.assertEqual(sym.tag, "symbolic_inspiration")
        self.assertLessEqual(sym.confidence, 0.6)
        self.assertFalse(sym.as_dict()["is_evidence"])

        # Symbolic routes can never be upgraded to fact even if payload pre-supplies epistemic_tag="fact"
        wrapped = muse.api_epistemics.attach_epistemic(
            {"epistemic_tag": "fact", "hexagram": 1}, "/api/v1/metaphysics/yijing"
        )
        self.assertEqual(wrapped["epistemic_tag"], "symbolic_inspiration")
        self.assertEqual(wrapped["epistemic_scope"], "response")

    def test_entrypoint_registry_and_redline_policy_invariants(self) -> None:
        entries = muse.entrypoint_registry.all_entries()
        self.assertGreater(len(entries), 25)
        for key, (cls, reason) in entries.items():
            self.assertIn(cls, muse.entrypoint_registry.CLASSES, key)
            self.assertTrue(reason.strip(), key)
        debt_count = sum(1 for cls, _ in muse.entrypoint_registry.STATUS_API_POST_BLOCKS.values() if cls == "debt")
        self.assertLessEqual(debt_count, muse.entrypoint_registry.DEBT_CEILING)
        self.assertIn("muse-autoresearch=muse.autoresearch_runner:main", muse.entrypoint_registry.CONSOLE_SCRIPTS)
        self.assertIn("muse.one_click_video", muse.entrypoint_registry.MAIN_MODULES)
        self.assertEqual(
            list(muse.redline_policy.USER_TRACK_WRITERS.keys()),
            ["src/muse/dual_track_memory.py"],
        )
        self.assertEqual(muse.redline_policy.OUTSIDE_WRITE_ALLOWLIST, {})

    def test_error_journal_records_and_reads_tail_in_isolated_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "suppressed.jsonl"
            with mock.patch.dict(os.environ, {"MUSE_ERROR_JOURNAL": str(jpath)}):
                entry = muse.error_journal.record_suppressed_error(
                    "test.matrix_component", ValueError("secondary boom"), step="cleanup"
                )
                self.assertEqual(entry["error_type"], "ValueError")
                tail = muse.error_journal.read_journal_tail(limit=5)
                self.assertEqual(len(tail), 1)
                self.assertEqual(tail[0]["component"], "test.matrix_component")
                stats = muse.error_journal.suppressed_error_stats()
                self.assertGreaterEqual(stats["total"], 1)

    def test_expert_fleet_bindings_and_external_agents_egress_guard(self) -> None:
        health = muse.expert_fleet.fleet_health()
        self.assertEqual(len(health), len(muse.expert_fleet.FLEET))
        self.assertTrue(all(item["executor_bound"] for item in health), health)
        self.assertTrue(muse.expert_fleet.permission_allows("researcher", "web_read"))
        self.assertFalse(muse.expert_fleet.permission_allows("architect", "media_exec"))

        with tempfile.TemporaryDirectory() as tmp:
            installed = muse.expert_fleet.install_fleet(
                specialist_db=Path(tmp) / "spec.sqlite3",
                agent_db=Path(tmp) / "agents.sqlite3",
            )
            self.assertEqual(installed["listed_count"], len(muse.expert_fleet.FLEET))

        ok = muse.external_agents.check_egress(
            {"model": "local", "messages": [{"role": "user", "content": "hello"}]},
            muse.external_agents.DEFAULT_EGRESS,
        )
        self.assertEqual(ok["chars"], 5)
        with self.assertRaises(muse.external_agents.EgressDenied):
            muse.external_agents.check_egress(
                {"model": "local", "secret_token": "leak", "messages": [{"role": "user", "content": "hi"}]},
                muse.external_agents.DEFAULT_EGRESS,
            )

    def test_memory_migration_and_legacy_memory_review_preserve_content_hash(self) -> None:
        from muse.memory_migration import migrate
        from muse.legacy_memory_review import ReviewerNotHuman, confirm, pending_reviews

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "mem.sqlite3"
            with MemoryStore(db_path) as store:
                mem = store.add("我习惯清晨阅读论文", project="profile", source="legacy", confidence=0.8, track="user")
            mig = migrate(db_path, backup_dir=root / "bak", report_dir=root / "rep", apply=True)
            self.assertEqual(mig["rows_added"], 1)
            self.assertEqual(mig["content_before"]["sha256"], mig["content_after"]["sha256"])

            pending = pending_reviews(db_path)
            self.assertEqual(len(pending), 1)
            with self.assertRaises(ReviewerNotHuman):
                confirm(
                    db_path,
                    mem["id"],
                    reviewer="agent:auto",
                    tag="fact",
                    backup_dir=root / "bak",
                    report_dir=root / "rep",
                )
            confirmed = confirm(
                db_path,
                mem["id"],
                reviewer="user:owner",
                tag="fact",
                backup_dir=root / "bak",
                report_dir=root / "rep",
            )
            self.assertEqual(confirmed["result"], "confirmed")
            self.assertEqual(pending_reviews(db_path), [])

    def test_cli_modules_progress_workload_capability_intent_and_research_wiki_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task_db = root / "tasks.sqlite3"
            with TaskQueue(task_db) as q:
                t = q.enqueue("整理研究综述", {"kind": "echo"}, priority=80, estimated_seconds=300, require_approval=False)
                self.assertEqual(t["status"], "queued")
            with ProgressEventStore(task_db) as ps:
                ps.record("task", "t1", "started", summary="Started task")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = muse.workload_cli.main(["--db", str(task_db), "--window-seconds", "1800", "--reserve-seconds", "120"])
            self.assertEqual(rc, 0)
            w_plan = json.loads(buf.getvalue())
            self.assertGreaterEqual(len(w_plan["selected"]), 1)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = muse.progress_cli.main(["--db", str(task_db), "--limit", "5"])
            self.assertEqual(rc, 0)
            self.assertGreaterEqual(len(json.loads(buf.getvalue())), 1)

            cap_db = root / "caps.sqlite3"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = muse.capability_cli.main(["--db", str(cap_db), "--no-sync"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(buf.getvalue())["count"], 0)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = muse.intent_cli.main(["帮我总结今天的研究笔记", "--capability-db", str(cap_db)])
            self.assertIn(rc, (0, 2))
            self.assertIn("classification", json.loads(buf.getvalue()))

            # Research Wiki review CLI + source_freshness direct call + valid JSON file output (regression for "\\n" bug)
            know_db = root / "knowledge.sqlite3"
            with ResearchKnowledgeStore(know_db) as ks:
                claim = ks.upsert_node("claim", "Test claim for review queue")
                src = ks.upsert_node("source", "Test source", external_ref="https://example.org/a")
                ks.record_claim_evidence(claim["id"], src["id"], direction="support_search_candidate")
                fresh = muse.source_freshness.refresh_dossier_citations(ks, ks.claim_dossier(claim["id"]))
                self.assertEqual(fresh["checked"], 0)

            out_json = root / "review_queue.json"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = muse.research_wiki_review.main(["--db", str(know_db), "--output", str(out_json)])
            self.assertEqual(rc, 0)
            parsed_file = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(parsed_file["count"], 1)
            self.assertTrue(parsed_file["read_only"])

    def test_chatgpt_bridge_cyber_cosmos_model_supervisor_and_obsidian_cli_contracts(self) -> None:
        # ChatGPT export message extraction
        conv = {
            "title": "Architecture Review",
            "current_node": "n2",
            "mapping": {
                "n1": {
                    "parent": None,
                    "message": {"author": {"role": "user"}, "content": {"parts": ["Check safety"]}, "create_time": 1.0},
                },
                "n2": {
                    "parent": "n1",
                    "message": {"author": {"role": "assistant"}, "content": {"parts": ["Verified"]}, "create_time": 2.0},
                },
            },
        }
        msgs = muse.chatgpt_bridge._extract_chatgpt_messages(conv, max_messages=10)
        self.assertEqual(len(msgs), 2)

        # Cyber cosmos Bagua structural integrity
        self.assertEqual(len(muse.cyber_cosmos.BAGUA_TRIGRAMS), 8)

        # Model supervisor rejects missing config fail-closed
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                muse.model_supervisor._load_runtime(tmp)
        self.assertIn(muse.model_supervisor._loopback_port_status(1, timeout_seconds=0.1), {"closed", "listening", "unknown"})

        # Obsidian CLI rejects path traversal in note path
        with self.assertRaises(ValueError):
            muse.obsidian_cli._validate_note_path("../outside.md")
        self.assertEqual(muse.obsidian_cli._validate_note_path("notes/daily.md"), "notes/daily.md")


if __name__ == "__main__":
    unittest.main()
