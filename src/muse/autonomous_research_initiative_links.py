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


def propose_and_merge_creator_initiative(
    *,
    initiatives: Any,
    topic: dict[str, Any],
    synthesis: dict[str, Any],
    creator_brief: dict[str, Any],
    executive_summary: str,
    hypothesis_brief: str,
    experiment_candidates: list[str],
    source_candidates: list[dict[str, Any]],
    initiative_title_fn: Callable[[dict[str, Any]], str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build bounded concept JSON, propose/resolve the creator initiative, and merge new evidence safely."""
    raw_hypotheses = synthesis.get("creator_inspired_hypotheses")
    if not isinstance(raw_hypotheses, list):
        raw_hypotheses = []
    if topic.get("hypothesis"):
        raw_hypotheses = [topic.get("hypothesis"), *raw_hypotheses]
    creator_hypotheses = [
        str(item)[:1000]
        for item in raw_hypotheses[:3]
        if isinstance(item, (str, int, float)) and str(item).strip()
    ]
    if not experiment_candidates:
        for hypothesis in creator_hypotheses:
            if "检验：" not in hypothesis:
                continue
            candidate = hypothesis.split("检验：", 1)[1]
            for stop_marker in ("；证伪条件：", "证伪条件："):
                candidate = candidate.split(stop_marker, 1)[0]
            candidate = candidate.strip("；。 ")
            if candidate:
                experiment_candidates.append(candidate[:500])
                break
    raw_uncertainties = synthesis.get("uncertainties")
    if not isinstance(raw_uncertainties, list):
        raw_uncertainties = []
    uncertainties = [
        str(item)[:500]
        for item in raw_uncertainties[:3]
        if isinstance(item, (str, int, float)) and str(item).strip()
    ]
    if not uncertainties:
        uncertainties = [
            "来源候选尚未人工复核全文；证据质量与来源独立性仍为 unassessed。",
            "跨语言、语料与任务的停顿时长结果不能直接外推到粤语。",
        ]
    research_domains = topic.get("creator_research_domains") or topic.get("research_domains") or []
    if not isinstance(research_domains, list):
        research_domains = []
    tags = topic.get("creator_tags") or topic.get("tags") or []
    if not isinstance(tags, list):
        tags = []
    counter_evidence = [
        f"{item['title']} — {item['url']}"
        for item in source_candidates
        if item["direction"] == "counter_search_candidate"
    ]
    raw_counter_evidence = synthesis.get("counter_evidence")
    if isinstance(raw_counter_evidence, list):
        counter_evidence.extend(
            str(item)[:220]
            for item in raw_counter_evidence[:3]
            if isinstance(item, (str, int, float)) and str(item).strip()
        )
    epistemic_status = topic.get("creator_epistemic_status") or (
        "creator_inspired_hypothesis_only"
        if topic.get("creator_inspiration_node_id")
        else "research_hypothesis_only"
    )
    evidence_review_state = "unreviewed" if source_candidates else "not_researched"
    initiative_title = initiative_title_fn(topic)
    key_discoveries = {
        "executive_summary": executive_summary[:500],
        "creator_inspired_hypotheses": creator_hypotheses,
        "uncertainties": uncertainties,
        "sources": source_candidates,
        "counter_evidence": counter_evidence[:6],
        "testable_experiments": experiment_candidates[:3],
        "research_domains": [str(item)[:120] for item in research_domains[:12] if isinstance(item, str)],
        "tags": [str(item)[:100] for item in tags[:12] if isinstance(item, str)],
        "epistemic_status": epistemic_status,
        "evidence_review_state": evidence_review_state,
    }
    stable_report_path = str(topic.get("creator_research_report_path") or "")[:500]
    if stable_report_path and isinstance(creator_brief, dict):
        creator_brief["research_report_path"] = stable_report_path
    concept_data = {
        "research_question": topic.get("question", ""),
        "creator_hypothesis_summary": hypothesis_brief,
        "key_discoveries": key_discoveries,
        "bookmark_driven": bool(topic.get("bookmark_sources")),
        "report_path": stable_report_path,
        "inspiration_refs": [stable_report_path or f"research:{topic['key']}"],
        "creator_brief": creator_brief,
    }
    concept_text = json.dumps(concept_data, ensure_ascii=False, default=str)
    if len(concept_text) > 3900:
        creator_brief["video"]["prompt"] = creator_brief["video"]["prompt"][:700]
        concept_data["creator_hypothesis_summary"] = hypothesis_brief[:1200]
        key_discoveries["executive_summary"] = executive_summary[:300]
        key_discoveries["sources"] = source_candidates[:4]
        key_discoveries["counter_evidence"] = counter_evidence[:3]
        key_discoveries["uncertainties"] = uncertainties[:3]
        key_discoveries["testable_experiments"] = experiment_candidates[:2]
        key_discoveries["creator_inspired_hypotheses"] = creator_hypotheses[:1]
        concept_text = json.dumps(concept_data, ensure_ascii=False, default=str)
    if len(concept_text) > 3900:
        creator_brief["video"]["prompt"] = creator_brief["video"]["prompt"][:450]
        concept_data["creator_hypothesis_summary"] = hypothesis_brief[:700]
        key_discoveries["sources"] = source_candidates[:2]
        key_discoveries["counter_evidence"] = counter_evidence[:2]
        key_discoveries["uncertainties"] = uncertainties[:2]
        key_discoveries["testable_experiments"] = experiment_candidates[:1]
        concept_text = json.dumps(concept_data, ensure_ascii=False, default=str)
    if len(concept_text) > 3900:
        creator_brief["video"]["prompt"] = creator_brief["video"]["prompt"][:240]
        for scene in creator_brief["video"]["scenes"]:
            scene["prompt"] = scene["prompt"][:60]
        narration = creator_brief["video"]["narration"]
        narration["research_text"] = narration["research_text"][:120]
        concept_text = json.dumps(concept_data, ensure_ascii=False, default=str)
    if len(concept_text) > 3900:
        raise ValueError("creator brief and evidence context exceed the initiative concept storage limit")
    initiative = initiatives.propose(
        initiative_title,
        kind="tool",
        creator_value="把创造者关注的领域转化为可使用、可持续积累的本地能力与成果",
        concept=concept_text,
        first_step="先检查创作 Brief 与证据边界；通过资源调度后生成短视频预览，同时构建离线研究产品",
        expected_output="可验证的离线研究产品，以及排队等待本机 GPU 资源的短视频预览任务",
        interest_signals=[str(item.get("title", "")) for item in topic.get("bookmark_sources", [])[:12]],
        inspiration_refs=[stable_report_path or f"research:{topic['key']}"],
        capability_gap="把研究洞察自动转化为原型、测试和可交付成果",
        priority=85 if topic.get("bookmark_sources") else 70,
        autonomy_level="prototype",
    )
    try:
        persisted_concept = json.loads(initiative.get("concept") or "{}")
    except (TypeError, json.JSONDecodeError):
        persisted_concept = {}
    if not isinstance(persisted_concept, dict):
        persisted_concept = {}
    persisted_brief = persisted_concept.get("creator_brief")
    stable_report_path = str(
        topic.get("creator_research_report_path") or persisted_concept.get("report_path") or ""
    )[:500]
    if initiative.get("status") == "proposed":
        new_brief = concept_data.get("creator_brief")
        if not isinstance(new_brief, dict):
            new_brief = {}
        if isinstance(persisted_brief, dict):
            stored_video = persisted_brief.get("video")
            if isinstance(stored_video, dict):
                new_brief["video"] = stored_video
            for stable_field in (
                "source_evolution_cycle_id",
                "source_research_topic_key",
                "research_report_path",
            ):
                if persisted_brief.get(stable_field):
                    new_brief[stable_field] = persisted_brief[stable_field]
        if stable_report_path:
            new_brief["research_report_path"] = stable_report_path
        concept_data["creator_brief"] = new_brief
        concept_data["report_path"] = stable_report_path
        current_concept_text = str(initiative.get("concept") or "{}")
        merged_concept_text = json.dumps(
            concept_data, ensure_ascii=False, sort_keys=True, default=str,
        )
        if merged_concept_text != current_concept_text:
            current_concept_sha256 = hashlib.sha256(
                current_concept_text.encode("utf-8")
            ).hexdigest()
            try:
                initiative = initiatives.update_concept(
                    initiative["id"],
                    concept_data,
                    expected_current_sha256=current_concept_sha256,
                    actor="researcher",
                    source="autonomous_research",
                )
            except ValueError:
                latest = initiatives.get_by_id(initiative["id"])
                if latest and latest.get("status") == "proposed":
                    latest_text = str(latest.get("concept") or "{}")
                    latest_sha256 = hashlib.sha256(latest_text.encode("utf-8")).hexdigest()
                    initiative = initiatives.update_concept(
                        initiative["id"],
                        concept_data,
                        expected_current_sha256=latest_sha256,
                        actor="researcher",
                        source="autonomous_research",
                    )
                else:
                    initiative = latest or initiative
    return initiative, creator_brief
