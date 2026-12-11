"""Classified failure research observation & deterministic experiment helpers for ResearchKnowledgeStore."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable


def record_classified_failure_research_impl(
    store: Any,
    *,
    error_code: str,
    category: str,
    occurrences: int,
    retryable: int,
    non_retryable: int,
    lookback_hours: int,
    observed_at: str,
    proposal_id: str,
) -> dict[str, str]:
    """Persist only redacted aggregate observations and an explicitly unverified hypothesis."""
    error_code = store._text(error_code, "error_code", 80)
    category = store._text(category, "category", 40)
    proposal_id = store._text(proposal_id, "proposal_id", 128)
    observed_at = store._text(observed_at, "observed_at", 80)
    try:
        observed_stamp = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("observed_at must be a valid ISO-8601 timestamp") from exc
    if observed_stamp.tzinfo is None or observed_stamp.utcoffset() is None:
        raise ValueError("observed_at must include a timezone")
    observed_at = observed_stamp.astimezone(timezone.utc).isoformat()
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", error_code):
        raise ValueError("error_code must be a stable lowercase classification code")
    if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,39}", category):
        raise ValueError("category must be a stable lowercase classification")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", proposal_id):
        raise ValueError("proposal_id must be a safe proposal reference")
    for value in (occurrences, retryable, non_retryable, lookback_hours):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("failure aggregate counts and lookback must be integers")
    if occurrences < 2 or retryable < 0 or non_retryable < 0 or retryable + non_retryable != occurrences:
        raise ValueError("failure aggregate counts are inconsistent")
    if not 1 <= lookback_hours <= 720:
        raise ValueError("lookback_hours must be between 1 and 720")

    snapshot = {
        "error_code": error_code, "category": category,
        "occurrences": occurrences, "retryable": retryable,
        "non_retryable": non_retryable, "lookback_hours": lookback_hours,
        "observed_at": observed_at,
    }
    failure = store.upsert_node(
        "failure", f"Classified failure observation: {error_code}",
        summary=f"Observed {occurrences} classified occurrences in a {lookback_hours}h window; no task content was retained.",
        external_ref=f"classified-failure:{error_code}",
        metadata={"observation_kind": "classified_failure_aggregate", **snapshot},
    )
    existing_row = store.connection.execute(
        "SELECT metadata_json FROM knowledge_nodes WHERE natural_key=? AND deleted_at IS NULL",
        (f"idea:classified-failure-hypothesis:{error_code}",),
    ).fetchone()
    existing_metadata = json.loads(existing_row["metadata_json"]) if existing_row else {}
    lifecycle_metadata = {
        "review_state": existing_metadata.get("review_state", "pending_human_review"),
        "approval_required": existing_metadata.get("approval_required", True),
        "improvement_status": existing_metadata.get("improvement_status"),
        "human_decision": existing_metadata.get("human_decision"),
        "review_history": existing_metadata.get("review_history", []),
        "counter_evidence": existing_metadata.get(
            "counter_evidence", {"status": "not_collected", "experiment_ids": []}
        ),
    }
    hypothesis = store.upsert_node(
        "idea", f"Root-cause hypothesis: {error_code}",
        summary="The repeated failure code identifies a recurring failure class; its owning stage and root cause remain unverified.",
        external_ref=f"classified-failure-hypothesis:{error_code}",
        metadata={
            "epistemic_status": "hypothesis",
            "failure_observation_id": failure["id"],
            "improvement_proposal_id": proposal_id,
            **lifecycle_metadata,
            "evidence_snapshot": snapshot,
            "alternative_explanations": [
                "provider-side transient unavailability",
                "local configuration or endpoint mismatch",
                "timeout or network-path instability",
            ],
        },
    )
    store.add_edge(failure["id"], hypothesis["id"], "addresses_gap", metadata={
        "kind": "root_cause_investigation", "improvement_proposal_id": proposal_id,
    })
    store.add_edge(hypothesis["id"], failure["id"], "relates", metadata={
        "improvement_proposal_id": proposal_id,
    })
    return {"failure_id": failure["id"], "hypothesis_id": hypothesis["id"]}


def record_classified_failure_experiment_impl(
    store: Any,
    hypothesis_id: str,
    *,
    run_id: str,
    outcome: str,
    test_count: int,
    passed_count: int,
    failed_count: int,
    evidence_refs: Iterable[str] = (),
) -> dict[str, Any]:
    """Append a redacted deterministic test record and link its support/refutation direction."""
    hypothesis_id = store._text(hypothesis_id, "hypothesis_id", 128)
    run_id = store._text(run_id, "run_id", 120)
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", run_id):
        raise ValueError("run_id must be a safe stable experiment reference")
    if not isinstance(outcome, str) or outcome not in {"supports", "refutes", "inconclusive"}:
        raise ValueError("outcome must be supports, refutes, or inconclusive")
    for value in (test_count, passed_count, failed_count):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("experiment counts must be non-negative integers")
    if test_count < 1 or passed_count + failed_count != test_count:
        raise ValueError("experiment counts must sum to a positive test count")
    if isinstance(evidence_refs, (str, bytes)):
        raise ValueError("evidence_refs must be an iterable of stored references")
    refs = list(dict.fromkeys(store._text(ref, "evidence reference", 4096) for ref in evidence_refs))
    if len(refs) > 16:
        raise ValueError("at most 16 experiment evidence references are supported")
    hypothesis = store.get_node(hypothesis_id)
    if hypothesis is None or hypothesis["node_type"] != "idea" or hypothesis["metadata"].get("epistemic_status") != "hypothesis":
        raise ValueError("hypothesis_id must identify a classified-failure hypothesis")
    resolved_evidence = store.batch_resolve_nodes_by_ref(refs)
    evidence_nodes = []
    for ref in refs:
        node = resolved_evidence.get(ref)
        if node is None or node["node_type"] not in {"source", "experiment"}:
            raise ValueError("experiment evidence reference must identify a stored source or experiment")
        evidence_nodes.append(node["id"])
    error_code = hypothesis["metadata"].get("evidence_snapshot", {}).get("error_code", "unknown")
    experiment_ref = f"classified-failure-experiment:{hypothesis_id}:{run_id}"
    experiment_metadata = {
        "experiment_kind": "classified_failure_reproduction",
        "hypothesis_id": hypothesis_id, "run_id": run_id,
        "outcome": outcome, "test_count": test_count,
        "passed_count": passed_count, "failed_count": failed_count,
        "evidence_refs": evidence_nodes,
        "raw_output_retained": False,
    }
    existing_row = store.connection.execute(
        "SELECT id FROM knowledge_nodes WHERE natural_key=? AND deleted_at IS NULL",
        (f"experiment:{experiment_ref}",),
    ).fetchone()
    if existing_row is not None:
        experiment = store.get_node(existing_row["id"])
        assert experiment is not None
        if any(experiment["metadata"].get(key) != value for key, value in experiment_metadata.items()):
            raise ValueError("experiment run_id already recorded with a different result")
    else:
        experiment = store.upsert_node(
            "experiment", f"Failure hypothesis experiment: {error_code}",
            summary=f"Deterministic test record outcome: {outcome}; {passed_count}/{test_count} passed.",
            external_ref=experiment_ref, metadata=experiment_metadata,
        )
    edge_type = {"supports": "supports", "refutes": "refutes", "inconclusive": "relates"}[outcome]
    store.add_edge(hypothesis_id, experiment["id"], edge_type, metadata={"run_id": run_id})
    for source_id in evidence_nodes:
        store.add_edge(experiment["id"], source_id, "relates", metadata={"evidence_role": "experiment_reference"})
    if outcome == "refutes":
        counter = hypothesis["metadata"].get("counter_evidence", {"experiment_ids": []})
        experiment_ids = list(dict.fromkeys([*counter.get("experiment_ids", []), experiment["id"]]))
        store.upsert_node(
            "idea", hypothesis["title"], summary=hypothesis["summary"],
            external_ref=hypothesis["external_ref"],
            metadata={**hypothesis["metadata"],
                      "counter_evidence": {"status": "recorded", "experiment_ids": experiment_ids}},
        )
    return {
        "experiment_id": experiment["id"], "outcome": outcome,
        "test_count": test_count, "passed_count": passed_count,
        "failed_count": failed_count, "evidence_count": len(evidence_nodes),
    }
