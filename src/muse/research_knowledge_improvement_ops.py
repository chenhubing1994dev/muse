"""Commander outcome & improvement proposal sync operations extracted from muse.research_knowledge."""
from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any


def record_commander_outcome_impl(
    self, *, task_id: str, goal: str, run_id: str, plan_id: str,
    status: str, review_approved: bool, reviewer_id: str | None,
    researcher_outputs: Iterable[dict[str, str]] = (),
) -> dict[str, Any]:
    """Persist Commander notes as proposed claims, never self-approved facts."""
    if status not in {"succeeded", "failed"}:
        raise ValueError("Commander outcome status must be succeeded or failed")
    task_ref = self._text(task_id, "task_id", 160)
    goal = self._text(goal, "goal", 2000)
    run_id = self._text(run_id, "run_id", 160)
    plan_id = self._text(plan_id, "plan_id", 160)
    idea = self.upsert_node(
        "idea", goal[:500], summary="Commander goal captured for research continuity.",
        external_ref=f"commander-goal:{task_ref}", metadata={"task_ids": [task_ref]},
        provenance=(f"task:{task_ref}",),
    )
    experiment = self.upsert_node(
        "experiment", "Commander run " + run_id[:80],
        summary=f"Commander outcome: {status}; independent_review={bool(review_approved)}.",
        external_ref="commander-run:" + run_id,
        metadata={"task_id": task_ref, "plan_id": plan_id, "status": status,
                  "review_approved": bool(review_approved), "reviewer_id": reviewer_id},
        provenance=(f"task:{task_ref}", f"commander-plan:{plan_id}"),
    )
    self.add_edge(idea["id"], experiment["id"], "tested_by")
    proposed_claim_ids = []
    for item in list(researcher_outputs)[:8]:
        if not isinstance(item, dict):
            continue
        step_id = self._text(str(item.get("step_id", "researcher")), "step_id", 120)
        summary = self._text(str(item.get("output", "")), "research output", 2000, optional=True)
        if len(summary) < 40:
            continue
        claim = self.upsert_node(
            "claim", "Proposed research note from " + step_id, summary=summary,
            external_ref=f"commander-claim:{task_ref}:{step_id}",
            metadata={"author_id": step_id, "task_ids": [task_ref], "review_state": "proposed_not_fact_checked"},
            provenance=(f"task:{task_ref}", f"commander-run:{run_id}"),
        )
        self.add_edge(experiment["id"], claim["id"], "relates")
        proposed_claim_ids.append(claim["id"])
    if status == "failed":
        failure = self.record_failure(
            "Commander run failed", summary=f"Commander task {task_ref} failed.",
            signature="commander:execution_failed",
            reason_to_avoid="Inspect Ticket events and independent review findings before retrying.",
            task_id=task_ref, provenance=(f"commander-run:{run_id}",),
        )
        self.add_edge(experiment["id"], failure["id"], "relates", metadata={
            "relationship": "failure_observed_in_commander_run", "task_id": task_ref,
        })
        self.add_edge(failure["id"], idea["id"], "addresses_gap", metadata={
            "relationship": "failure_in_commander_goal", "run_id": run_id,
        })
    return {"idea_id": idea["id"], "experiment_id": experiment["id"], "proposed_claim_ids": proposed_claim_ids}


def aggregate_improvement_signals_impl(self, *, since: datetime) -> dict[str, int]:
    """Return privacy-safe research improvement counts for an explicit time window."""
    if not isinstance(since, datetime):
        raise ValueError("since must be a datetime")
    if since.tzinfo is None or since.utcoffset() is None:
        since = since.replace(tzinfo=timezone.utc)
    cutoff = since.astimezone(timezone.utc).isoformat()
    recent = [node for node in self.list_nodes(limit=500) if node["updated_at"] >= cutoff]
    failures = [node for node in recent if node["node_type"] == "failure"]
    repeated_groups = 0
    repeat_count = 0
    for node in failures:
        task_ids = node["metadata"].get("task_ids", [])
        occurrences = len(task_ids) if isinstance(task_ids, list) else 1
        if occurrences >= 2:
            repeated_groups += 1
            repeat_count += occurrences - 1
    proposed_claims = sum(
        node["node_type"] == "claim"
        and node["status"] in {"proposed", "unverified"}
        and node["metadata"].get("epistemic_status") != "symbolic_hypothesis_only"
        for node in recent
    )
    symbolic_hypotheses = sum(
        node["node_type"] == "claim"
        and node["status"] in {"proposed", "unverified"}
        and node["metadata"].get("epistemic_status") == "symbolic_hypothesis_only"
        and node["metadata"].get("review_state") == "not_researched"
        for node in recent
    )
    failed_experiments = sum(
        node["node_type"] == "experiment" and node["metadata"].get("status") == "failed"
        for node in recent
    )
    return {
        "failure_signature_groups": len(failures),
        "repeated_failure_groups": repeated_groups,
        "repeated_failure_occurrences": repeat_count,
        "proposed_claim_backlog": proposed_claims,
        "unreviewed_symbolic_hypotheses": symbolic_hypotheses,
        "failed_experiments": failed_experiments,
    }


def sync_improvement_proposal_state_impl(
    self, proposal_id: str, *, proposal_status: str,
    events: Iterable[dict[str, Any]],
) -> dict[str, int]:
    """Mirror allowlisted ImprovementStore lifecycle events without copying free-text audit data."""
    proposal_id = self._text(proposal_id, "proposal_id", 128)
    status_to_review = {
        "proposed": "awaiting_research",
        "researching": "research_in_progress",
        "ready_for_review": "pending_human_review",
        "approved": "human_approved",
        "rejected": "human_rejected",
        "implemented": "implemented_after_validation",
        "rolled_back": "rolled_back_after_validation",
    }
    if not isinstance(proposal_status, str) or proposal_status not in status_to_review:
        raise ValueError("proposal_status is not a supported ImprovementStore state")
    if isinstance(events, (str, bytes)):
        raise ValueError("events must be an iterable of audit event objects")

    history_by_id: dict[str, dict[str, str]] = {}
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("each improvement event must be an object")
        event_id = self._text(event.get("id"), "event id", 128)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", event_id):
            raise ValueError("event id must be a safe stable reference")
        from_status = event.get("from_status")
        to_status = event.get("to_status")
        if not isinstance(to_status, str) or to_status not in status_to_review or (
            from_status is not None and (not isinstance(from_status, str) or from_status not in status_to_review)
        ):
            raise ValueError("improvement event status is not supported")
        created_at = self._text(event.get("created_at"), "event created_at", 80)
        try:
            stamp = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("event created_at must be valid ISO-8601") from exc
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("event created_at must include a timezone")
        if from_status == to_status:
            continue
        history_by_id[event_id] = {
            "event_id": event_id,
            "from_status": from_status or "unknown",
            "to_status": to_status,
            "created_at": stamp.astimezone(timezone.utc).isoformat(),
        }

    incoming_history = sorted(
        history_by_id.values(), key=lambda item: (item["created_at"], item["event_id"])
    )[-100:]
    nodes = [
        node for node in self.list_nodes(node_type="idea", limit=500)
        if node["metadata"].get("improvement_proposal_id") == proposal_id
        and node["metadata"].get("epistemic_status") == "hypothesis"
    ]
    updated_nodes = unchanged_nodes = 0
    for node in nodes:
        old_metadata = node["metadata"]
        combined = {
            item["event_id"]: item
            for item in old_metadata.get("review_history", [])
            if isinstance(item, dict) and isinstance(item.get("event_id"), str)
        }
        combined.update({item["event_id"]: item for item in incoming_history})
        review_history = sorted(
            combined.values(), key=lambda item: (item.get("created_at", ""), item["event_id"])
        )[-100:]
        approval_required = proposal_status in {"proposed", "researching", "ready_for_review"}
        human_decision = (
            "approved" if proposal_status in {"approved", "implemented", "rolled_back"}
            else "rejected" if proposal_status == "rejected" else None
        )
        patch = {
            "improvement_status": proposal_status,
            "review_state": status_to_review[proposal_status],
            "approval_required": approval_required,
            "human_decision": human_decision,
            "review_history": review_history,
        }
        if all(old_metadata.get(key) == value for key, value in patch.items()):
            unchanged_nodes += 1
            continue
        self.upsert_node(
            "idea", node["title"], summary=node["summary"],
            external_ref=node["external_ref"], metadata=patch,
            provenance=node["provenance"],
        )
        updated_nodes += 1
    return {"updated_nodes": updated_nodes, "unchanged_nodes": unchanged_nodes}
