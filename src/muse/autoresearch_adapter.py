"""Metric-gated experiment comparison for Muse.

This adapter evaluates already-recorded, comparable ExperimentBridge runs. It
does not execute code, schedule work, approve tickets, or promote production changes.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Any

from muse.experiment_bridge import ExperimentBridge
from muse.philosophy import PhilosophyStore


_METRIC_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_SUPPORTED_KINDS = frozenset({"test", "benchmark", "research", "verification"})
_COMPARABLE_MANIFEST_FIELDS = (
    "kind",
    "argv",
    "cwd",
    "timeout_seconds",
    "memory_budget_mb",
    "budget_mode",
    "environment_keys",
    "environment",
)


class AutoresearchEvaluator:
    """Compare one candidate with its baseline and persist the decision as experience.

    A Commander-approved worker must run both trials through an existing trusted
    executor and persist them with ExperimentBridge before calling this evaluator.
    """

    def __init__(
        self, *, experiment_bridge: ExperimentBridge, philosophy_store: PhilosophyStore,
    ) -> None:
        if not isinstance(experiment_bridge, ExperimentBridge):
            raise TypeError("experiment_bridge must be a trusted ExperimentBridge")
        if not isinstance(philosophy_store, PhilosophyStore):
            raise TypeError("philosophy_store must be a trusted PhilosophyStore")
        self.experiment_bridge = experiment_bridge
        self.knowledge = experiment_bridge.knowledge
        self.philosophy = philosophy_store

    @staticmethod
    def _metric_number(value: Any, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be a finite numeric value")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{field} must be a finite numeric value")
        return number

    @staticmethod
    def _metric_key(value: Any, field: str) -> str:
        if not isinstance(value, str) or not _METRIC_KEY.fullmatch(value):
            raise ValueError(f"{field} must be a lowercase metric identifier")
        return value

    def _load_run(self, run_ref: str) -> tuple[dict[str, Any], dict[str, Any]]:
        if (
            not isinstance(run_ref, str)
            or not run_ref.startswith("experiment-run:")
            or not 1 <= len(run_ref) <= 200
            or "\x00" in run_ref
        ):
            raise ValueError("run reference must identify a stored ExperimentBridge run")
        row = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE node_type='experiment' "
            "AND external_ref=? AND deleted_at IS NULL",
            (run_ref,),
        ).fetchone()
        if row is None:
            raise ValueError("baseline and candidate must reference stored experiment runs")
        run = self.knowledge.get_node(row["id"])
        if run is None:
            raise ValueError("experiment run disappeared during comparison")
        metadata = run.get("metadata", {})
        manifest_id = metadata.get("manifest_id")
        if not isinstance(manifest_id, str) or not manifest_id:
            raise ValueError("experiment run is missing its registered manifest")
        manifest_ref = f"experiment-manifest:{manifest_id}"
        manifest_row = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE node_type='experiment' "
            "AND external_ref=? AND deleted_at IS NULL",
            (manifest_ref,),
        ).fetchone()
        if manifest_row is None:
            raise ValueError("experiment run manifest is missing")
        manifest_node = self.knowledge.get_node(manifest_row["id"])
        if manifest_node is None:
            raise ValueError("experiment manifest disappeared during comparison")
        relationship = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_edges WHERE source_id=? AND target_id=? AND edge_type='tested_by'",
            (manifest_node["id"], run["id"]),
        ).fetchone()
        if relationship is None:
            raise ValueError("stored ExperimentBridge tested_by relationship is missing")
        manifest = manifest_node.get("metadata", {})
        if manifest.get("manifest_hash") != metadata.get("manifest_hash"):
            raise ValueError("experiment run manifest hash does not match its registered manifest")
        if manifest.get("kind") not in _SUPPORTED_KINDS:
            raise ValueError("experiment manifest kind is not supported for comparison")
        return run, manifest

    @staticmethod
    def _validate_fingerprints(manifest: dict[str, Any], label: str) -> dict[str, str]:
        fingerprints = manifest.get("code_fingerprints")
        if not isinstance(fingerprints, dict) or not fingerprints:
            raise ValueError(f"{label} manifest must include SHA-256 code fingerprints")
        clean: dict[str, str] = {}
        for path, digest in fingerprints.items():
            if (
                not isinstance(path, str) or not path.strip() or len(path) > 500
                or path.startswith(("/", "\\"))
                or re.match(r"^[A-Za-z]:", path)
                or ".." in path.replace("\\", "/").split("/")
                or not isinstance(digest, str) or not _SHA256.fullmatch(digest)
            ):
                raise ValueError(f"{label} manifest contains an invalid code fingerprint")
            clean[path] = digest
        return clean

    @staticmethod
    def _normalize_guardrails(
        guardrails: Mapping[str, Mapping[str, Any]] | None, objective_metric: str,
    ) -> dict[str, dict[str, float | str]]:
        if guardrails is None:
            return {}
        if not isinstance(guardrails, Mapping) or len(guardrails) > 30:
            raise ValueError("guardrails must be a bounded metric mapping")
        normalized: dict[str, dict[str, float | str]] = {}
        for raw_key, raw_rule in sorted(guardrails.items()):
            key = AutoresearchEvaluator._metric_key(raw_key, "guardrail metric")
            if key == objective_metric:
                raise ValueError("objective metric cannot also be a guardrail")
            if not isinstance(raw_rule, Mapping) or set(raw_rule) != {
                "direction", "max_relative_regression",
            }:
                raise ValueError(
                    "each guardrail requires direction and max_relative_regression"
                )
            direction = raw_rule.get("direction")
            if direction not in {"minimize", "maximize"}:
                raise ValueError("guardrail direction must be minimize or maximize")
            maximum = AutoresearchEvaluator._metric_number(
                raw_rule.get("max_relative_regression"), f"{key}.max_relative_regression",
            )
            if not 0 <= maximum <= 10:
                raise ValueError("max_relative_regression must be between 0 and 10")
            normalized[key] = {
                "direction": direction,
                "max_relative_regression": maximum,
            }
        return normalized

    @staticmethod
    def _guardrail_result(
        key: str, rule: dict[str, float | str],
        baseline_metrics: dict[str, Any], candidate_metrics: dict[str, Any],
    ) -> dict[str, Any]:
        if key not in baseline_metrics or key not in candidate_metrics:
            return {"metric": key, "status": "missing"}
        baseline = AutoresearchEvaluator._metric_number(
            baseline_metrics[key], f"baseline.{key}",
        )
        candidate = AutoresearchEvaluator._metric_number(
            candidate_metrics[key], f"candidate.{key}",
        )
        direction = str(rule["direction"])
        degradation = candidate - baseline if direction == "minimize" else baseline - candidate
        if degradation <= 0:
            relative_regression: float | None = 0.0
        elif abs(baseline) <= 1e-12:
            relative_regression = None
        else:
            relative_regression = degradation / abs(baseline)
        maximum = float(rule["max_relative_regression"])
        exceeded = relative_regression is None or relative_regression > maximum
        return {
            "metric": key,
            "direction": direction,
            "baseline": baseline,
            "candidate": candidate,
            "relative_regression": relative_regression,
            "max_relative_regression": maximum,
            "status": "exceeded" if exceeded else "within_limit",
        }

    def evaluate_candidate(
        self, baseline_run_ref: str, candidate_run_ref: str, *,
        objective_metric: str, direction: str = "minimize",
        minimum_improvement: int | float = 0,
        guardrails: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Persist a keep/discard/inconclusive decision for a comparable run pair.

        minimum_improvement is an absolute delta in the objective metric's units.
        A candidate must strictly improve the objective and satisfy every guardrail.
        Missing evidence is inconclusive, never a win.
        """
        objective_metric = self._metric_key(objective_metric, "objective_metric")
        if direction not in {"minimize", "maximize"}:
            raise ValueError("direction must be minimize or maximize")
        minimum = self._metric_number(minimum_improvement, "minimum_improvement")
        if minimum < 0:
            raise ValueError("minimum_improvement cannot be negative")
        clean_guardrails = self._normalize_guardrails(guardrails, objective_metric)

        if baseline_run_ref == candidate_run_ref:
            raise ValueError("baseline and candidate runs must be different")
        baseline, baseline_manifest = self._load_run(baseline_run_ref)
        candidate, candidate_manifest = self._load_run(candidate_run_ref)
        for field in _COMPARABLE_MANIFEST_FIELDS:
            if baseline_manifest.get(field) != candidate_manifest.get(field):
                raise ValueError(f"baseline and candidate manifests differ in {field}")
        baseline_fingerprints = self._validate_fingerprints(baseline_manifest, "baseline")
        candidate_fingerprints = self._validate_fingerprints(candidate_manifest, "candidate")
        if baseline_fingerprints == candidate_fingerprints:
            raise ValueError("candidate code fingerprints must differ from the baseline")

        baseline_metadata = baseline.get("metadata", {})
        candidate_metadata = candidate.get("metadata", {})
        baseline_status = baseline_metadata.get("status")
        candidate_status = candidate_metadata.get("status")
        baseline_metrics = baseline_metadata.get("metrics", {})
        candidate_metrics = candidate_metadata.get("metrics", {})
        if not isinstance(baseline_metrics, dict) or not isinstance(candidate_metrics, dict):
            raise ValueError("stored experiment metrics must be objects")

        decision = "inconclusive"
        reason_codes: list[str] = []
        baseline_value: float | None = None
        candidate_value: float | None = None
        improvement: float | None = None
        relative_improvement: float | None = None
        guardrail_results: list[dict[str, Any]] = []

        if baseline_status != "succeeded":
            reason_codes.append("baseline_run_not_successful")
        elif candidate_status in {"failed", "budget_exceeded"}:
            decision = "discard"
            reason_codes.append("candidate_run_failed_or_exceeded_budget")
        elif candidate_status != "succeeded":
            reason_codes.append("candidate_run_not_conclusive")
        elif objective_metric not in baseline_metrics or objective_metric not in candidate_metrics:
            reason_codes.append("objective_metric_missing")
        else:
            baseline_value = self._metric_number(
                baseline_metrics[objective_metric], f"baseline.{objective_metric}",
            )
            candidate_value = self._metric_number(
                candidate_metrics[objective_metric], f"candidate.{objective_metric}",
            )
            improvement = (
                baseline_value - candidate_value
                if direction == "minimize"
                else candidate_value - baseline_value
            )
            relative_improvement = (
                improvement / abs(baseline_value)
                if abs(baseline_value) > 1e-12 else None
            )
            for key, rule in clean_guardrails.items():
                guardrail_results.append(self._guardrail_result(
                    key, rule, baseline_metrics, candidate_metrics,
                ))
            missing_guardrails = [
                item["metric"] for item in guardrail_results if item["status"] == "missing"
            ]
            exceeded_guardrails = [
                item["metric"] for item in guardrail_results if item["status"] == "exceeded"
            ]
            if missing_guardrails:
                reason_codes.append("guardrail_metric_missing")
            elif exceeded_guardrails:
                decision = "discard"
                reason_codes.append("guardrail_regression_exceeded")
            elif improvement <= 0:
                decision = "discard"
                reason_codes.append("objective_not_improved")
            elif improvement < minimum:
                decision = "discard"
                reason_codes.append("objective_improvement_below_threshold")
            else:
                decision = "keep"
                reason_codes.append("objective_improved_and_guardrails_passed")

        policy = {
            "objective_metric": objective_metric,
            "direction": direction,
            "minimum_improvement": minimum,
            "guardrails": clean_guardrails,
        }
        identity = {
            "baseline_run_ref": baseline_run_ref,
            "candidate_run_ref": candidate_run_ref,
            "policy": policy,
        }
        digest = hashlib.sha256(json.dumps(
            identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")).hexdigest()
        comparison_ref = f"autoresearch-comparison:{digest}"
        shared_configuration = {
            field: baseline_manifest.get(field) for field in _COMPARABLE_MANIFEST_FIELDS
        }
        shared_configuration_sha256 = hashlib.sha256(json.dumps(
            shared_configuration, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        baseline_fingerprints_sha256 = hashlib.sha256(json.dumps(
            baseline_fingerprints, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        candidate_fingerprints_sha256 = hashlib.sha256(json.dumps(
            candidate_fingerprints, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        metadata = {
            "schema_version": 1,
            "adapter": "karpathy_autoresearch_metric_evaluator",
            "upstream_project": "karpathy/autoresearch",
            "decision": decision,
            "reason_codes": reason_codes,
            "objective": {
                **policy,
                "baseline_value": baseline_value,
                "candidate_value": candidate_value,
                "improvement": improvement,
                "relative_improvement": relative_improvement,
            },
            "guardrail_results": guardrail_results,
            "baseline_run_ref": baseline_run_ref,
            "candidate_run_ref": candidate_run_ref,
            "baseline_status": baseline_status,
            "candidate_status": candidate_status,
            "comparison_basis": {
                "baseline_manifest_ref": f"experiment-manifest:{baseline_metadata['manifest_id']}",
                "candidate_manifest_ref": f"experiment-manifest:{candidate_metadata['manifest_id']}",
                "baseline_manifest_sha256": baseline_manifest["manifest_hash"],
                "candidate_manifest_sha256": candidate_manifest["manifest_hash"],
                "shared_configuration_sha256": shared_configuration_sha256,
            },
            "baseline_code_fingerprints_sha256": baseline_fingerprints_sha256,
            "candidate_code_fingerprints_sha256": candidate_fingerprints_sha256,
            "epistemic_status": "engineering_experiment_comparison_not_external_evidence",
            "not_claim_evidence": True,
            "not_code_approval": True,
            "not_production_promotion": True,
        }
        if decision == "keep":
            summary = (
                f"Kept candidate: {objective_metric} improved from {baseline_value:g} "
                f"to {candidate_value:g}."
            )
        elif decision == "discard":
            summary = (
                f"Discarded candidate for {objective_metric}: "
                + ", ".join(reason_codes)
                + "."
            )
        else:
            summary = (
                f"Autoresearch comparison inconclusive for {objective_metric}: "
                + ", ".join(reason_codes)
                + "."
            )

        existing_row = self.knowledge.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE node_type='decision' "
            "AND external_ref=? AND deleted_at IS NULL",
            (comparison_ref,),
        ).fetchone()
        if existing_row is not None:
            node = self.knowledge.get_node(existing_row["id"])
            if (
                node is None or node.get("status") != decision
                or node.get("metadata") != metadata
            ):
                raise ValueError("autoresearch comparison identity already exists with different evidence")
        else:
            node = self.knowledge.upsert_node(
                "decision", f"Autoresearch candidate {decision}",
                summary=summary, external_ref=comparison_ref, metadata=metadata,
                provenance=(baseline_run_ref, candidate_run_ref), status=decision,
            )
        assert node is not None

        for role, run in (("baseline", baseline), ("candidate", candidate)):
            edge = self.knowledge.connection.execute(
                "SELECT id FROM knowledge_edges WHERE source_id=? AND target_id=? AND edge_type='relates'",
                (node["id"], run["id"]),
            ).fetchone()
            if edge is None:
                self.knowledge.add_edge(
                    node["id"], run["id"], "relates",
                    metadata={"autoresearch_role": role, "not_claim_evidence": True},
                )

        experience_kind = {
            "keep": "success",
            "discard": "failure",
            "inconclusive": "reflection",
        }[decision]
        experience = self.philosophy.capture_experience(
            experience_kind,
            summary,
            source_ref=comparison_ref,
            epistemic_status="experience",
            metadata={
                "comparison_ref": comparison_ref,
                "comparison_node_id": node["id"],
                "decision": decision,
                "reason_codes": reason_codes,
                "baseline_run_ref": baseline_run_ref,
                "candidate_run_ref": candidate_run_ref,
                "objective_metric": objective_metric,
                "baseline_value": baseline_value,
                "candidate_value": candidate_value,
                "improvement": improvement,
                "not_claim_evidence": True,
                "not_production_promotion": True,
            },
        )
        return {
            "decision": decision,
            "reason_codes": reason_codes,
            "comparison_ref": comparison_ref,
            "comparison_node_id": node["id"],
            "baseline_run_ref": baseline_run_ref,
            "candidate_run_ref": candidate_run_ref,
            "objective": metadata["objective"],
            "guardrail_results": guardrail_results,
            "experience_id": experience["id"],
            "promotion": "not_attempted",
        }
