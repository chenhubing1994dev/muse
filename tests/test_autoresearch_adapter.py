from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from muse.autoresearch_adapter import AutoresearchEvaluator
from muse.experiment_bridge import ExperimentBridge
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore


class AutoresearchEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.knowledge = ResearchKnowledgeStore(root / "knowledge.sqlite3")
        self.bridge = ExperimentBridge(self.knowledge)
        self.philosophy = PhilosophyStore(root / "philosophy.sqlite3")
        self.evaluator = AutoresearchEvaluator(
            experiment_bridge=self.bridge,
            philosophy_store=self.philosophy,
        )

    def tearDown(self) -> None:
        self.philosophy.close()
        self.knowledge.close()
        self.temp_dir.cleanup()

    def _run(
        self, run_id: str, *, fingerprint: str, metrics: dict[str, float],
        status: str = "succeeded", argv: tuple[str, ...] = ("python", "benchmark.py"),
    ) -> str:
        manifest = self.bridge.register_manifest(
            title=f"Benchmark {run_id}",
            kind="benchmark",
            argv=argv,
            timeout_seconds=300,
            memory_budget_mb=1024,
            environment_keys=("PYTHONHASHSEED",),
            environment={
                "python_version": "3.11.9",
                "platform": "Windows",
                "machine": "AMD64",
                "runtime": "local",
            },
            code_fingerprints={"train.py": fingerprint},
        )
        result = self.bridge.record_result(
            manifest["manifest_id"],
            status=status,
            duration_seconds=301 if status == "budget_exceeded" else 120,
            metrics=metrics,
            summary=f"Recorded benchmark {run_id}.",
            run_id=run_id,
            raw_evidence=f"benchmark output {run_id}",
        )
        return result["run_ref"]

    def test_keeps_improved_candidate_and_ingests_idempotent_experience(self) -> None:
        baseline = self._run(
            "base-keep", fingerprint="a" * 64,
            metrics={"val_bpb": 1.0, "peak_vram_mb": 1000},
        )
        candidate = self._run(
            "candidate-keep", fingerprint="b" * 64,
            metrics={"val_bpb": 0.97, "peak_vram_mb": 1040},
        )
        rules = {
            "peak_vram_mb": {
                "direction": "minimize",
                "max_relative_regression": 0.05,
            },
        }

        first = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
            direction="minimize", minimum_improvement=0.02, guardrails=rules,
        )
        replay = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
            direction="minimize", minimum_improvement=0.02, guardrails=rules,
        )

        self.assertEqual(first["decision"], "keep")
        self.assertEqual(first["reason_codes"], ["objective_improved_and_guardrails_passed"])
        self.assertEqual(first["experience_id"], replay["experience_id"])
        node = self.knowledge.get_node(first["comparison_node_id"])
        self.assertEqual(node["node_type"], "decision")
        self.assertEqual(node["metadata"]["decision"], "keep")
        self.assertTrue(node["metadata"]["not_claim_evidence"])
        self.assertEqual(
            len(self.knowledge.list_edges(node_id=node["id"], edge_type="relates")),
            2,
        )
        experience = self.philosophy.get_experience(first["experience_id"])
        self.assertEqual(experience["kind"], "success")
        self.assertEqual(experience["epistemic_status"], "experience")

    def test_discards_candidate_when_guardrail_regression_exceeds_limit(self) -> None:
        baseline = self._run(
            "base-guard", fingerprint="c" * 64,
            metrics={"val_bpb": 1.0, "peak_vram_mb": 1000},
        )
        candidate = self._run(
            "candidate-guard", fingerprint="d" * 64,
            metrics={"val_bpb": 0.95, "peak_vram_mb": 1200},
        )

        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
            guardrails={
                "peak_vram_mb": {
                    "direction": "minimize",
                    "max_relative_regression": 0.05,
                },
            },
        )

        self.assertEqual(result["decision"], "discard")
        self.assertIn("guardrail_regression_exceeded", result["reason_codes"])
        self.assertEqual(result["guardrail_results"][0]["status"], "exceeded")
        experience = self.philosophy.get_experience(result["experience_id"])
        self.assertEqual(experience["kind"], "failure")

    def test_missing_guardrail_metric_is_inconclusive(self) -> None:
        baseline = self._run(
            "base-guardrail-missing", fingerprint="9" * 64,
            metrics={"val_bpb": 1.0, "peak_vram_mb": 1000},
        )
        candidate = self._run(
            "candidate-guardrail-missing", fingerprint="a" * 64,
            metrics={"val_bpb": 0.9},
        )
        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
            guardrails={
                "peak_vram_mb": {
                    "direction": "minimize",
                    "max_relative_regression": 0.05,
                },
            },
        )
        self.assertEqual(result["decision"], "inconclusive")
        self.assertIn("guardrail_metric_missing", result["reason_codes"])
        self.assertEqual(result["guardrail_results"][0]["status"], "missing")

    def test_maximize_objective_keeps_increased_candidate(self) -> None:
        baseline = self._run(
            "base-maximize", fingerprint="b" * 64, metrics={"quality_score": 0.6},
        )
        candidate = self._run(
            "candidate-maximize", fingerprint="c" * 64,
            metrics={"quality_score": 0.72},
        )
        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="quality_score",
            direction="maximize", minimum_improvement=0.1,
        )
        self.assertEqual(result["decision"], "keep")
        self.assertAlmostEqual(result["objective"]["improvement"], 0.12)

    def test_rejects_run_without_experiment_bridge_relationship(self) -> None:
        baseline = self._run(
            "base-unlinked", fingerprint="d" * 64, metrics={"val_bpb": 1.0},
        )
        candidate = self._run(
            "candidate-unlinked", fingerprint="e" * 64, metrics={"val_bpb": 0.9},
        )
        baseline_node = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE external_ref=?", (baseline,),
        ).fetchone()
        manifest_id = self.knowledge.get_node(baseline_node["id"])["metadata"]["manifest_id"]
        manifest_node = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE external_ref=?",
            (f"experiment-manifest:{manifest_id}",),
        ).fetchone()
        self.knowledge.connection.execute(
            "DELETE FROM knowledge_edges WHERE source_id=? AND target_id=? AND edge_type='tested_by'",
            (manifest_node["id"], baseline_node["id"]),
        )
        self.knowledge.connection.commit()
        with self.assertRaisesRegex(ValueError, "tested_by relationship"):
            self.evaluator.evaluate_candidate(
                baseline, candidate, objective_metric="val_bpb",
            )

    def test_non_improving_candidate_is_discarded(self) -> None:
        baseline = self._run(
            "base-worse", fingerprint="e" * 64, metrics={"val_bpb": 1.0},
        )
        candidate = self._run(
            "candidate-worse", fingerprint="f" * 64, metrics={"val_bpb": 1.01},
        )
        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb", direction="minimize",
        )
        self.assertEqual(result["decision"], "discard")
        self.assertEqual(result["reason_codes"], ["objective_not_improved"])

    def test_failed_or_over_budget_candidate_is_discarded_without_metric(self) -> None:
        baseline = self._run(
            "base-budget", fingerprint="1" * 64, metrics={"val_bpb": 1.0},
        )
        candidate = self._run(
            "candidate-budget", fingerprint="2" * 64,
            metrics={"peak_vram_mb": 1500}, status="budget_exceeded",
        )
        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
        )
        self.assertEqual(result["decision"], "discard")
        self.assertIn(
            "candidate_run_failed_or_exceeded_budget", result["reason_codes"],
        )

    def test_missing_metric_is_inconclusive_not_a_win(self) -> None:
        baseline = self._run(
            "base-missing", fingerprint="3" * 64, metrics={"val_bpb": 1.0},
        )
        candidate = self._run(
            "candidate-missing", fingerprint="4" * 64, metrics={"peak_vram_mb": 900},
        )
        result = self.evaluator.evaluate_candidate(
            baseline, candidate, objective_metric="val_bpb",
        )
        self.assertEqual(result["decision"], "inconclusive")
        self.assertEqual(result["reason_codes"], ["objective_metric_missing"])
        experience = self.philosophy.get_experience(result["experience_id"])
        self.assertEqual(experience["kind"], "reflection")

    def test_rejects_incomparable_manifests_and_unchanged_candidates(self) -> None:
        baseline = self._run(
            "base-command", fingerprint="5" * 64, metrics={"val_bpb": 1.0},
        )
        mismatch = self._run(
            "candidate-command", fingerprint="6" * 64,
            metrics={"val_bpb": 0.9}, argv=("python", "other.py"),
        )
        with self.assertRaisesRegex(ValueError, "differ in argv"):
            self.evaluator.evaluate_candidate(
                baseline, mismatch, objective_metric="val_bpb",
            )

        same_code = self._run(
            "candidate-same-code", fingerprint="5" * 64,
            metrics={"val_bpb": 0.9},
        )
        with self.assertRaisesRegex(ValueError, "fingerprints must differ"):
            self.evaluator.evaluate_candidate(
                baseline, same_code, objective_metric="val_bpb",
            )

    def test_rejects_invalid_objective_policy(self) -> None:
        baseline = self._run(
            "base-policy", fingerprint="7" * 64, metrics={"val_bpb": 1.0},
        )
        candidate = self._run(
            "candidate-policy", fingerprint="8" * 64, metrics={"val_bpb": 0.9},
        )
        with self.assertRaisesRegex(ValueError, "direction"):
            self.evaluator.evaluate_candidate(
                baseline, candidate, objective_metric="val_bpb", direction="faster",
            )
        with self.assertRaisesRegex(ValueError, "cannot be negative"):
            self.evaluator.evaluate_candidate(
                baseline, candidate, objective_metric="val_bpb", minimum_improvement=-1,
            )


if __name__ == "__main__":
    unittest.main()
