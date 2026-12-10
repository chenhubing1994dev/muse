"""Self-improvement and Research Wiki read-model builders extracted from status_api."""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from muse.improvement import ImprovementStore
from muse.progress import ProgressEventStore
from muse.research_knowledge import ResearchKnowledgeStore


def build_self_improvement_status(
    improvement_db: str | Path, progress_db: str | Path,
) -> dict[str, Any]:
    """Expose aggregate improvement blockers and safe cycle state, never private checkpoint IDs."""
    with ImprovementStore(improvement_db) as improvements:
        rows = improvements.connection.execute(
            "SELECT status, COUNT(*) AS count FROM improvement_proposals GROUP BY status"
        ).fetchall()
    counts = {str(row["status"]): int(row["count"]) for row in rows}
    for state in ("proposed", "researching", "ready_for_review", "approved",
                  "implemented", "rejected", "rolled_back"):
        counts.setdefault(state, 0)
    with ProgressEventStore(progress_db) as progress:
        events = progress.list_events(category="evolution", limit=200)
    latest_cycle = next((event for event in events if isinstance(event.get("subject_id"), str)
                         and re.fullmatch(r"cycle_[0-9a-f]{32}", event["subject_id"])), None)
    cycle_state = latest_cycle.get("event") if latest_cycle else "not_started"
    cycle_resumable = cycle_state in {"started", "progress"}
    review_blockers = counts["ready_for_review"]
    execution_blockers = counts["approved"]
    research_backlog = counts["proposed"] + counts["researching"]
    return {
        "status": "available", "proposal_counts": counts,
        "pending_research": research_backlog,
        "pending_human_review": review_blockers,
        "approved_waiting_execution": execution_blockers,
        "next_action": (
            "human_review_required" if review_blockers else
            "approved_ticket_required" if execution_blockers else
            "continue_research" if research_backlog else
            "discover_new_improvements"
        ),
        "cycle_state": cycle_state,
        "cycle_resumable": cycle_resumable,
        "cycle_updated_at": latest_cycle.get("created_at") if latest_cycle else None,
        "topic_checkpoint_saved": bool(
            latest_cycle and any(
                event.get("subject_id") == latest_cycle.get("subject_id")
                and isinstance(event.get("summary"), str)
                and event["summary"].startswith("topic_key:")
                for event in events
            )
        ),
        "approval_required": True,
        "automatic_code_changes": False,
    }


def build_improvement_detail(improvement_db: str | Path, proposal_id: str) -> dict[str, Any] | None:
    """Return a bounded, allowlisted proposal detail without arbitrary metadata or audit notes."""
    if not isinstance(proposal_id, str) or len(proposal_id) != 32 or any(c not in "0123456789abcdef" for c in proposal_id):
        raise ValueError("invalid proposal id")
    with ImprovementStore(improvement_db) as store:
        row = store.get(proposal_id)
    if row is None:
        return None
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    evidence = metadata.get("evidence") if isinstance(metadata.get("evidence"), dict) else {}
    safe_evidence = {
        key: evidence[key] for key in (
            "lookback_hours", "signal_count", "failed_tasks", "recent_task_failure_events",
            "test_failures", "retry_attempts", "retried_tasks", "observed_at",
        ) if key in evidence and isinstance(evidence[key], (str, int, float, bool, type(None)))
    }
    criteria = metadata.get("acceptance_criteria", [])
    if not isinstance(criteria, list):
        criteria = []
    sources = [{
        key: source.get(key) for key in (
            "id", "title", "url", "license_status", "security_status", "created_at"
        )
    } for source in row.get("sources", [])[:30]]
    events = [{
        key: event.get(key) for key in ("from_status", "to_status", "actor", "created_at")
    } for event in row.get("events", [])[-30:]]
    return {
        key: row.get(key) for key in (
            "id", "title", "problem", "hypothesis", "status", "priority", "created_at", "updated_at"
        )
    } | {
        "confidence": metadata.get("confidence") if isinstance(metadata.get("confidence"), (int, float)) else None,
        "impact": metadata.get("impact") if isinstance(metadata.get("impact"), str) else "",
        "evidence": safe_evidence,
        "acceptance_criteria": [item[:500] for item in criteria[:20] if isinstance(item, str)],
        "rollback_plan": (metadata.get("rollback_plan")[:2000]
                          if isinstance(metadata.get("rollback_plan"), str) else ""),
        "sources": sources,
        "events": events,
        "approval_required": True,
    }


def build_knowledge_node(knowledge_db: str | Path, node_id: str) -> dict[str, Any] | None:
    """Return one safe, bounded Research Wiki node for local timeline traversal."""
    if not isinstance(node_id, str) or not re.fullmatch(r"[0-9a-f]{32}", node_id):
        raise ValueError("invalid knowledge node id")
    with ResearchKnowledgeStore(knowledge_db) as store:
        node = store.get_node(node_id)
    if node is None:
        return None
    metadata = node.get("metadata", {}) if isinstance(node.get("metadata"), dict) else {}
    metadata_fields = (
        "origin", "epistemic_status", "review_state", "decision_kind",
        "independent_review_state", "improvement_proposal_id", "source_feedback_id",
        "evolution_cycle_id", "review_id", "reviewer_id", "approved",
        "creator_initiative_id", "candidate_fingerprint",
    )
    safe_metadata = {
        key: metadata[key] for key in metadata_fields
        if key in metadata and isinstance(metadata[key], (str, int, float, bool, type(None)))
    }
    return {
        "id": node["id"], "node_type": node["node_type"], "title": node["title"],
        "summary": str(node.get("summary", ""))[:2000], "status": node["status"],
        "provenance": [str(item)[:300] for item in node.get("provenance", [])[:30]],
        "created_at": node["created_at"], "updated_at": node["updated_at"],
        "metadata": safe_metadata,
    }


def build_claim_dossier(knowledge_db: str | Path, claim_id: str, *, evidence_limit: int = 12) -> dict[str, Any] | None:
    """Expose a bounded claim dossier; retrieval metadata never becomes a verdict."""
    if not isinstance(claim_id, str) or not re.fullmatch(r"[0-9a-f]{32}", claim_id):
        raise ValueError("invalid claim id")
    if isinstance(evidence_limit, bool) or not isinstance(evidence_limit, int) or not 1 <= evidence_limit <= 100:
        raise ValueError("evidence_limit must be between 1 and 100")
    with ResearchKnowledgeStore(knowledge_db) as store:
        try:
            return store.claim_dossier(claim_id, evidence_limit=evidence_limit)
        except ValueError as exc:
            if "active claim node" in str(exc):
                return None
            raise
