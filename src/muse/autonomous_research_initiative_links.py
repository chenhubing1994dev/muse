"""Creator video approval queueing and knowledge-to-initiative linking helpers."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable


def plan_and_queue_creator_video_approval(
    *,
    commander_planner: Any,
    initiatives: Any,
    progress_db: Path,
    initiative: dict[str, Any],
    topic: dict[str, Any],
    creator_brief: dict[str, Any],
    cycle_id: str,
    high_value: bool,
    report: dict[str, Any],
    queue_approval_fn: Callable[..., dict[str, Any]],
    planning_error_cls: type[Exception],
) -> dict[str, Any]:
    """Plan via Commander and queue a single creator video approval ticket when high-value."""
    video_task: dict[str, Any] = {"status": "not_queued_low_evidence"}
    if high_value and commander_planner is None:
        return {"status": "not_queued_planner_unavailable"}
    if not high_value:
        return video_task

    recipe_sha256 = (
        creator_brief.get("video", {}).get("recipe_sha256")
        if isinstance(creator_brief, dict) and isinstance(creator_brief.get("video"), dict)
        else None
    )
    plan_goal = (
        f"Produce one approved creator video for {topic.get('title', 'the research topic')[:160]}. "
        "Return shot_001 plus preflight, assemble and quality_review. Use only operator/video_preflight, "
        "developer/comfyui_generation, operator/ffmpeg+video_assembly and reviewer/media_review. Shots have no dependencies because the Worker "
        "performs preflight before generation; assemble depends on shot_001 and quality_review depends on assemble."
    )
    try:
        commander_plan = commander_planner.plan(plan_goal)
    except Exception as exc:
        raise planning_error_cls("autonomous video approval model planning failed") from exc
    if commander_plan.source != "model":
        raise planning_error_cls("autonomous video approval requires a model-authored Commander plan")
    commander_snapshot = commander_plan.to_snapshot()
    commander_digest = hashlib.sha256(
        json.dumps(
            commander_snapshot,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    approval_result = queue_approval_fn(
        initiatives,
        progress_db,
        initiative=initiative,
        topic=topic,
        video_brief=creator_brief["video"],
        recipe_sha256=recipe_sha256,
        evolution_cycle_id=cycle_id,
        commander_plan_snapshot=commander_snapshot,
        dag_sha256=commander_digest,
    )
    attempt = approval_result["attempt"]
    ticket = approval_result["ticket"]
    approval_payload = ticket.get("payload", {})
    approved = bool(approval_payload.get("_approved") is True and ticket.get("status") == "queued")
    video_task = {
        "attempt_id": attempt["attempt_id"],
        "status": attempt["status"],
        "mode": attempt["mode"],
        "approval_task_id": ticket["id"],
        "approval_status": ticket["status"],
        "gpu_started": attempt["status"] == "running",
    }
    report["creator_video_approval"] = {
        "task_id": ticket["id"],
        "status": ticket["status"],
        "approval_required": True,
        "approved": approved,
        "auto_approved": False,
        "scope": "one_video_attempt_only",
    }
    return video_task


def link_research_knowledge_and_build_product(
    *,
    knowledge_db: Path,
    auto_build_products: bool,
    workspace: Path,
    initiatives: Any,
    initiative: dict[str, Any],
    idea: dict[str, Any],
    result: dict[str, Any],
    experiment: dict[str, Any] | None,
    topic: dict[str, Any],
    cycle_id: str,
    source_refs: list[str],
    run_key: str,
    knowledge_store_cls: type[Any],
) -> tuple[list[str], list[str], dict[str, Any]]:
    """Link research knowledge nodes/proposals/feedback to an initiative and optionally build product."""
    linked_knowledge_nodes: list[str] = []
    link_errors: list[str] = []
    with knowledge_store_cls(knowledge_db) as link_store:
        node_candidates: dict[str, str] = {idea["id"]: "inspired_by"}
        run_nodes = result.get("knowledge_run") or {}
        for key in ("idea_id", "experiment_id"):
            value = run_nodes.get(key)
            if isinstance(value, str) and value:
                node_candidates[value] = "related"
        if experiment is not None:
            node_candidates[experiment["id"]] = "tested_by"
        for experiment_node in link_store.list_nodes(node_type="experiment", limit=500):
            metadata = experiment_node.get("metadata", {})
            cycle_ids = metadata.get("evolution_cycle_ids", [])
            if (
                cycle_id in cycle_ids
                or metadata.get("evolution_cycle_id") == cycle_id
                or metadata.get("improvement_proposal_id") == topic.get("improvement_proposal_id")
            ):
                node_candidates[experiment_node["id"]] = "tested_by"
        source_queries = {
            item["url"]: item.get("query")
            for item in result.get("sources", [])
            if isinstance(item, dict) and isinstance(item.get("url"), str)
        }
        for decision_node in link_store.list_nodes(node_type="decision", limit=500):
            metadata = decision_node.get("metadata", {})
            decision_kind = metadata.get("decision_kind")
            proposal_match = (
                topic.get("improvement_proposal_id") is not None
                and metadata.get("improvement_proposal_id") == topic.get("improvement_proposal_id")
            )
            reviewed_plan_match = (
                decision_kind == "independent_engineering_experiment_review"
                and metadata.get("research_plan_node_id") in node_candidates
            )
            if proposal_match or reviewed_plan_match:
                node_candidates[decision_node["id"]] = "related"
        for source_node in link_store.list_nodes(node_type="source", limit=500):
            source_ref = source_node.get("external_ref")
            if source_ref in source_queries:
                node_candidates[source_node["id"]] = (
                    "counter_evidence"
                    if source_queries[source_ref] == topic["counter_query"]
                    else "supports"
                )
        for claim_node in link_store.list_nodes(node_type="claim", limit=500):
            if (
                claim_node["metadata"].get("evolution_cycle_id") == cycle_id
                or set(claim_node.get("provenance", [])) & set(source_refs)
            ):
                node_candidates[claim_node["id"]] = "related"
        for failure_node in link_store.list_nodes(node_type="failure", limit=500):
            task_ids = failure_node["metadata"].get("task_ids", [])
            if run_key in task_ids or topic.get("improvement_proposal_id") in task_ids:
                node_candidates[failure_node["id"]] = "addresses_gap"
        for node_id, relationship in node_candidates.items():
            try:
                link_store.link_node_to_initiative(
                    initiatives,
                    initiative["id"],
                    node_id,
                    relationship=relationship,
                    evolution_cycle_id=cycle_id,
                )
                linked_knowledge_nodes.append(node_id)
            except (ValueError, KeyError, sqlite3.Error) as exc:
                link_errors.append(type(exc).__name__)
    if topic.get("improvement_proposal_id"):
        try:
            initiatives.record_knowledge_link(
                initiative["id"],
                topic["improvement_proposal_id"],
                node_type="improvement_proposal",
                relationship="improvement_candidate",
                evolution_cycle_id=cycle_id,
            )
        except (ValueError, KeyError, sqlite3.Error) as exc:
            link_errors.append(type(exc).__name__)
    if topic.get("source_feedback_id"):
        try:
            initiatives.record_knowledge_link(
                initiative["id"],
                topic["source_feedback_id"],
                node_type="feedback",
                relationship="improvement_candidate",
                evolution_cycle_id=cycle_id,
            )
        except (ValueError, KeyError, sqlite3.Error) as exc:
            link_errors.append(type(exc).__name__)
    product: dict[str, Any] = {"status": "not_enabled"}
    if auto_build_products:
        try:
            from muse.product_builder import LocalProductBuilder

            product = LocalProductBuilder(workspace).build(
                initiatives,
                initiative["id"],
                evolution_cycle_id=cycle_id,
            )
        except Exception as exc:
            product = {"status": "failed", "error_type": type(exc).__name__}
    return linked_knowledge_nodes, link_errors, product
