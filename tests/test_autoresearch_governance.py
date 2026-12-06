"""Governance, approval-gate, and OS-sandbox tests for muse.autoresearch_runner (P0-2)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from muse.autoresearch_runner import (
    approve_autoresearch_experiment,
    list_autoresearch_experiments,
    main as autoresearch_main,
    run_approved_autoresearch_experiment,
    run_autoresearch_experiment_via_commander,
    submit_autoresearch_experiment,
)


class AutoresearchGovernanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)
        self.baseline = 'import json\nprint(json.dumps({"latency_ms": 100.0, "accuracy": 0.95}))\n'
        self.improved = 'import json\nprint(json.dumps({"latency_ms": 60.0, "accuracy": 0.96}))\n'

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_submit_stops_at_waiting_approval_and_blocks_unapproved_run(self) -> None:
        submitted = submit_autoresearch_experiment(
            self.ws,
            title="Latency Trial",
            hypothesis="Candidate cuts latency",
            baseline_script=self.baseline,
            candidate_script=self.improved,
            objective_metric="latency_ms",
            direction="minimize",
            minimum_improvement=10.0,
        )
        self.assertEqual(submitted["status"], "waiting_approval")
        self.assertEqual(submitted["execution"], "not_started")
        exp_id = submitted["experiment_id"]
        self.assertEqual(submitted["statuses"]["baseline"], "waiting_approval")
        self.assertEqual(submitted["statuses"]["candidate"], "waiting_approval")

        # Running before human approval must fail closed without executing scripts
        blocked = run_approved_autoresearch_experiment(self.ws, exp_id)
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["status"], "waiting_approval")
        self.assertFalse((self.ws / "data" / "autoresearch" / exp_id / "baseline_result.json").exists())

    def test_agent_actor_approval_is_rejected_and_human_approval_unlocks_sandbox_run(self) -> None:
        submitted = submit_autoresearch_experiment(
            self.ws,
            title="Sandbox Verified Trial",
            hypothesis="Candidate cuts latency under OS sandbox",
            baseline_script=self.baseline,
            candidate_script=self.improved,
            objective_metric="latency_ms",
            direction="minimize",
            minimum_improvement=10.0,
            guardrails={"accuracy": {"direction": "maximize", "max_relative_regression": 0.02}},
        )
        exp_id = submitted["experiment_id"]

        with self.assertRaises(PermissionError):
            approve_autoresearch_experiment(self.ws, exp_id, approved_by="agent:self-approver")

        approved = approve_autoresearch_experiment(self.ws, exp_id, approved_by="user:local-owner")
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["execution"], "not_started")
        self.assertGreaterEqual(len(approved["approved_task_ids"]), 2)

        res = run_approved_autoresearch_experiment(self.ws, exp_id)
        self.assertTrue(res["ok"], f"Approved run failed: {res}")
        self.assertEqual(res["result"]["decision"], "keep")
        self.assertIsNotNone(res["result"]["proposal_id"])
        self.assertTrue(res["receipts"]["ok"])

        base_state = json.loads((self.ws / "data" / "autoresearch" / exp_id / "baseline_result.json").read_text(encoding="utf-8"))
        self.assertIn("sandbox", base_state)
        if os.name == "nt":
            self.assertTrue(base_state["sandbox"].get("windows_job_object"))
            self.assertTrue(base_state["sandbox"].get("windows_appcontainer"))
            self.assertTrue(base_state["sandbox"].get("network_isolated"))

    def test_default_via_commander_does_not_auto_approve(self) -> None:
        res = run_autoresearch_experiment_via_commander(
            self.ws,
            title="No Silent Self-Approve",
            hypothesis="Must not self-approve by default",
            baseline_script=self.baseline,
            candidate_script=self.improved,
            objective_metric="latency_ms",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "waiting_approval")
        self.assertIsNone(res["result"])

    def test_list_experiments_hides_host_paths_and_cli_works(self) -> None:
        base_file = self.ws / "b.py"
        cand_file = self.ws / "c.py"
        base_file.write_text(self.baseline, encoding="utf-8")
        cand_file.write_text(self.improved, encoding="utf-8")

        rc = autoresearch_main([
            "submit",
            "--workspace", str(self.ws),
            "--title", "CLI Trial",
            "--hypothesis", "Test CLI",
            "--baseline-file", str(base_file),
            "--candidate-file", str(cand_file),
            "--objective-metric", "latency_ms",
        ])
        self.assertEqual(rc, 0)

        rows = list_autoresearch_experiments(self.ws)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "CLI Trial")
        self.assertNotIn(str(self.ws), json.dumps(rows))


if __name__ == "__main__":
    unittest.main()
