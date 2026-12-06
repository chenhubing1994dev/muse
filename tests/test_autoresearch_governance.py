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
    validate_and_promote_autoresearch_proposal,
)
from muse.commander_api import handle_commander
from muse.improvement import ImprovementStore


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

    def test_full_commander_api_autoresearch_to_validate_and_promote_closed_loop(self) -> None:
        # 1. Submit via Commander HTTP handler
        code, body = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/submit",
            json.dumps({
                "title": "API Closed Loop Trial",
                "hypothesis": "Candidate reduces latency from 100ms to 60ms",
                "baseline_script": self.baseline,
                "candidate_script": self.improved,
                "objective_metric": "latency_ms",
                "direction": "minimize",
                "minimum_improvement": 10.0,
                "confirmation": "SUBMIT-AUTORESEARCH",
            }).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 201)
        exp_id = body["submission"]["experiment_id"]

        # 2. Running before approval returns 409 waiting_approval
        code, _ = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/run",
            json.dumps({"experiment_id": exp_id, "confirmation": "RUN-APPROVED-AUTORESEARCH"}).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 409)

        # 3. Agent approval rejected (403); human approval succeeds (200)
        code, _ = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/approve",
            json.dumps({
                "experiment_id": exp_id,
                "approved_by": "agent:self",
                "confirmation": "APPROVE-AUTORESEARCH",
            }).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 403)

        code, _ = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/approve",
            json.dumps({
                "experiment_id": exp_id,
                "approved_by": "user:owner",
                "confirmation": "APPROVE-AUTORESEARCH",
            }).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 200)

        # 4. Run in OS sandbox -> KEEP + proposal_id
        code, run_body = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/run",
            json.dumps({"experiment_id": exp_id, "confirmation": "RUN-APPROVED-AUTORESEARCH"}).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 200)
        self.assertEqual(run_body["outcome"]["result"]["decision"], "keep")
        proposal_id = run_body["outcome"]["result"]["proposal_id"]
        self.assertIsNotNone(proposal_id)

        # 5. Self-review must be rejected
        base_reg = 'import json\nprint(json.dumps({"tests_run": 10, "failures": 0, "errors": 0}))\n'
        cand_reg = 'import json\n# candidate\nprint(json.dumps({"tests_run": 12, "failures": 0, "errors": 0}))\n'
        with self.assertRaises(PermissionError):
            validate_and_promote_autoresearch_proposal(
                self.ws,
                exp_id,
                approved_by="user:owner",
                baseline_test_script=base_reg,
                candidate_test_script=cand_reg,
                implementer_id="builder:same",
                reviewer_id="builder:same",
            )

        # 6. Independent review + regression suite promotes proposal to implemented
        code, promo_body = handle_commander(
            "POST",
            "/api/v1/commander/autoresearch/promote",
            json.dumps({
                "experiment_id": exp_id,
                "approved_by": "user:owner",
                "baseline_test_script": base_reg,
                "candidate_test_script": cand_reg,
                "confirmation": "PROMOTE-AUTORESEARCH",
            }).encode("utf-8"),
            self.ws,
        )
        self.assertEqual(code, 200, f"Promote failed: {promo_body}")
        self.assertTrue(promo_body["promotion"]["ok"])
        self.assertEqual(promo_body["promotion"]["promotion_status"], "implemented")

        with ImprovementStore(self.ws / "data" / "improvements" / "muse.sqlite3") as store:
            prop = store.get(proposal_id)
            self.assertIsNotNone(prop)
            self.assertEqual(prop["status"], "implemented")
            self.assertIsNotNone(prop["validation"])
            self.assertNotEqual(prop["validation"]["reviewer_id"], prop["validation"]["implementer_id"])

    def test_tampered_candidate_script_after_submission_fails_closed(self) -> None:
        sub = submit_autoresearch_experiment(
            self.ws,
            title="Tamper guard check",
            hypothesis="Hash mismatch after submission must block execution",
            baseline_script="import json; print(json.dumps({'val_loss': 1.0}))\n",
            candidate_script="import json; print(json.dumps({'val_loss': 0.5}))\n",
            objective_metric="val_loss",
            direction="minimize",
            timeout_seconds=15,
        )
        exp_id = sub["experiment_id"]
        approve_autoresearch_experiment(self.ws, exp_id, approved_by="user:owner")

        # Tamper with candidate script after human approval
        cand_file = self.ws / "data" / "autoresearch" / exp_id / "candidate" / "trial.py"
        cand_file.write_text("import json; print(json.dumps({'val_loss': 0.01}))\n", encoding="utf-8")

        out = run_approved_autoresearch_experiment(self.ws, exp_id)
        self.assertFalse(out["ok"])
        self.assertEqual(out["statuses"]["baseline"], "succeeded")
        self.assertEqual(out["statuses"]["candidate"], "failed")
        self.assertIsNone(out["result"])
        self.assertFalse((self.ws / "data" / "improvements" / "muse.sqlite3").exists())

    def test_guardrail_regression_discards_without_proposal_or_user_track_write(self) -> None:
        from muse.dual_track_memory import DualTrackMemory

        sub = submit_autoresearch_experiment(
            self.ws,
            title="Guardrail discard check",
            hypothesis="Lower loss at unacceptable VRAM cost must discard",
            baseline_script="import json; print(json.dumps({'val_loss': 1.0, 'peak_vram_mb': 1000.0}))\n",
            candidate_script="import json; print(json.dumps({'val_loss': 0.8, 'peak_vram_mb': 1500.0}))\n",
            objective_metric="val_loss",
            direction="minimize",
            guardrails={"peak_vram_mb": {"direction": "minimize", "max_relative_regression": 0.05}},
            timeout_seconds=15,
        )
        exp_id = sub["experiment_id"]
        approve_autoresearch_experiment(self.ws, exp_id, approved_by="user:owner")

        out = run_approved_autoresearch_experiment(self.ws, exp_id)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["decision"], "discard")
        self.assertIsNone(out["result"]["proposal_id"])
        self.assertFalse((self.ws / "data" / "improvements" / "muse.sqlite3").exists())

        self.assertIsNotNone(out["result"]["agent_memory_id"])
        with DualTrackMemory(self.ws / "data" / "memory" / "muse.sqlite3") as mem:
            audit = mem.contamination_audit()
            self.assertTrue(audit["clean"], audit)
            self.assertEqual(audit["user_track_rows"], 0)

    def test_kill_switch_blocks_approved_autoresearch_execution(self) -> None:
        sub = submit_autoresearch_experiment(
            self.ws,
            title="Kill switch check",
            hypothesis="KILL_SWITCH must halt approved autoresearch execution",
            baseline_script="import json; print(json.dumps({'val_loss': 1.0}))\n",
            candidate_script="import json; print(json.dumps({'val_loss': 0.5}))\n",
            objective_metric="val_loss",
            direction="minimize",
            timeout_seconds=15,
        )
        exp_id = sub["experiment_id"]
        approve_autoresearch_experiment(self.ws, exp_id, approved_by="user:owner")
        (self.ws / "KILL_SWITCH").write_text("emergency-stop", encoding="utf-8")

        out = run_approved_autoresearch_experiment(self.ws, exp_id)
        self.assertFalse(out["ok"])
        self.assertEqual(out["statuses"]["baseline"], "queued")
        self.assertIsNone(out["result"])


if __name__ == "__main__":
    unittest.main()
