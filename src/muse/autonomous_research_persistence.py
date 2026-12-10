"""Persistence helpers for AutonomousResearchEngine proposal & discrepancy records."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from muse.improvement import ImprovementStore
from muse.research_knowledge import ResearchKnowledgeStore


def complete_feedback_proposal_research(
    improvement_db: Path | None,
    knowledge_db: Path,
    topic: dict[str, Any],
    report: dict[str, Any],
) -> dict[str, Any]:
    """Attach unreviewed research sources and hand complete dossiers to a human."""
    proposal_id = topic.get("improvement_proposal_id")
    if not proposal_id or improvement_db is None:
        return {"status": "not_applicable"}
    sources = report.get("sources", [])
    support_urls = {item.get("url") for item in sources if item.get("query") == topic.get("support_query")}
    counter_urls = {item.get("url") for item in sources if item.get("query") == topic.get("counter_query")}
    complete = (
        report.get("read_source_count", 0) >= 2
        and bool(support_urls) and bool(counter_urls)
        and len({url for url in support_urls | counter_urls if isinstance(url, str)}) >= 2
        and all(isinstance(item.get("sha256"), str) and len(item["sha256"]) == 64 for item in sources[:8])
        and all(isinstance(item.get("chars"), int) and item["chars"] >= 200 for item in sources[:8])
    )
    try:
        with ImprovementStore(improvement_db) as improvements:
            proposal = improvements.get(proposal_id)
            if proposal is None:
                return {"status": "proposal_missing"}
            if proposal["status"] != "researching":
                return {"status": "not_researching", "proposal_status": proposal["status"]}
            added = existing = 0
            existing_urls = {
                str(r[0])
                for r in improvements.connection.execute(
                    "SELECT url FROM improvement_sources WHERE proposal_id=?",
                    (proposal_id,),
                ).fetchall()
            }
            for source in sources[:8]:
                url = source.get("url")
                title = source.get("title")
                if not isinstance(url, str) or not url.startswith(("https://", "http://")):
                    continue
                if url in existing_urls:
                    existing += 1
                    continue
                direction = (
                    "support_search_candidate"
                    if source.get("query") == topic.get("support_query")
                    else "counter_search_candidate"
                    if source.get("query") == topic.get("counter_query")
                    else "context_candidate"
                )
                notes = json.dumps({
                    "evidence_direction": direction,
                    "content_sha256": source.get("sha256"),
                    "query_is_search_intent_not_verdict": True,
                    "review_state": "unreviewed",
                }, ensure_ascii=False, sort_keys=True)[:2000]
                improvements.add_source(
                    proposal_id, title=str(title or "Research source")[:200], url=url,
                    license_status="unknown", security_status="needs_review", notes=notes,
                )
                existing_urls.add(url)
                added += 1
            if complete:
                updated = improvements.transition(
                    proposal_id, "ready_for_review", actor="muse-autonomous-research",
                    note="support and counter research dossier attached; source license/security review and explicit human approval remain required",
                )
                proposal_status = updated["status"]
            else:
                proposal_status = "researching"
        with ResearchKnowledgeStore(knowledge_db) as knowledge:
            matched_rows = knowledge.connection.execute(
                "SELECT * FROM knowledge_nodes "
                "WHERE deleted_at IS NULL "
                "AND node_type IN ('idea', 'experiment', 'claim') "
                "AND json_extract(metadata_json, '$.improvement_proposal_id')=? "
                "ORDER BY updated_at DESC",
                (proposal_id,),
            ).fetchall()
            for row in matched_rows:
                node = knowledge._decode_node(row)
                if node is None:
                    continue
                metadata = node.get("metadata", {})
                if metadata.get("improvement_proposal_id") != proposal_id:
                    continue
                next_metadata = {
                    **metadata,
                    "feedback_research_state": "ready_for_review" if complete else "researching",
                    "proposal_status": proposal_status,
                    "research_source_review_required": True,
                    "human_approval_required_before_code_changes": True,
                }
                knowledge.upsert_node(
                    node["node_type"], node["title"], summary=node["summary"],
                    external_ref=node.get("external_ref"), metadata=next_metadata,
                    provenance=tuple(node.get("provenance", [])), status=node.get("status", "proposed"),
                )
        return {
            "status": "ready_for_review" if complete else "evidence_incomplete",
            "proposal_status": proposal_status, "sources_added": added,
            "sources_existing": existing, "support_source_count": len(support_urls),
            "counter_source_count": len(counter_urls),
            "human_source_review_required": True,
        }
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as exc:
        return {"status": "failed", "error_type": type(exc).__name__}


def persist_cross_source_discrepancy_candidates(
    knowledge_db: Path,
    candidates: list[dict[str, Any]],
    *,
    claim_id: str,
    topic_key: str,
    counter_evidence_candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Persist unresolved discrepancy, counter-evidence and alternative ideas without verdict edges."""
    counter_evidence_candidates = counter_evidence_candidates or []
    if not candidates and not counter_evidence_candidates:
        return {
            "status": "no_candidates", "created_or_updated": 0, "linked_sources": 0,
            "alternative_nodes": 0, "counter_evidence_nodes": 0,
        }
    created_or_updated = linked_sources = alternative_nodes = counter_nodes = 0
    try:
        with ResearchKnowledgeStore(knowledge_db) as knowledge:
            source_nodes = {
                node.get("external_ref"): node
                for node in knowledge.list_nodes(node_type="source", limit=500)
                if node.get("external_ref")
            }
            for candidate in candidates[:8]:
                urls = [item["url"] for item in candidate.get("citations", []) if item.get("url")]
                node = knowledge.upsert_node(
                    "idea", "跨来源差异候选：" + str(candidate["candidate_id"]),
                    summary=str(candidate.get("statement", ""))[:2000],
                    external_ref="research-discrepancy:" + str(candidate["candidate_id"]),
                    metadata={
                        "candidate_kind": "reported_cross_source_discrepancy",
                        "epistemic_status": "unverified_candidate_not_a_finding",
                        "review_state": "pending_human_review",
                        "contradiction_confirmed": False,
                        "claim_status_changed": False,
                        "parent_topic_key": topic_key[:300],
                        "parent_claim_id": claim_id,
                        "source_ids": list(candidate.get("source_ids", []))[:4],
                        "possible_explanations": list(candidate.get("possible_explanations", []))[:6],
                        "relation_is_not_support_or_refutation": True,
                    },
                    provenance=urls[:32], status="proposed",
                )
                created_or_updated += 1
                for citation in candidate.get("citations", [])[:4]:
                    source_node = source_nodes.get(citation.get("url"))
                    if source_node is None:
                        continue
                    knowledge.add_edge(source_node["id"], node["id"], "relates", metadata={
                        "relationship": "source_context_for_discrepancy_candidate",
                        "relation_is_not_support_or_refutation": True,
                        "review_state": "pending_human_review",
                    })
                    linked_sources += 1
                knowledge.add_edge(node["id"], claim_id, "relates", metadata={
                    "relationship": "candidate_related_to_research_claim",
                    "relation_is_not_support_or_refutation": True,
                    "claim_status_changed": False,
                })
                explanation_labels = {
                    "different_time_scope_population_or_method": "资料可能采用不同时间范围、统计对象或研究方法",
                    "incomplete_or_ambiguous_source_reporting": "来源可能省略关键上下文或采用模糊表述",
                }
                for explanation_key, explanation_label in explanation_labels.items():
                    if explanation_key not in candidate.get("possible_explanations", []):
                        continue
                    alt_ref = f"research-alternative:{candidate['candidate_id']}:{explanation_key}"
                    alternative = knowledge.upsert_node(
                        "idea", "替代解释候选：" + explanation_label[:180],
                        summary="针对差异候选的待验证解释：" + str(candidate.get("statement", ""))[:1500],
                        external_ref=alt_ref,
                        metadata={
                            "candidate_kind": "alternative_explanation_candidate",
                            "epistemic_status": "alternative_explanation_only",
                            "review_state": "pending_human_review",
                            "parent_discrepancy_id": node["id"],
                            "contradiction_confirmed": False,
                            "is_evidence": False,
                            "requires_human_review": True,
                        },
                        provenance=urls[:32], status="proposed",
                    )
                    knowledge.add_edge(alternative["id"], node["id"], "alternative", metadata={
                        "relationship": "alternative_explanation_for_discrepancy",
                        "not_a_factual_verdict": True,
                        "review_state": "pending_human_review",
                    })
                    alternative_nodes += 1
            for candidate in counter_evidence_candidates[:8]:
                urls = [item["url"] for item in candidate.get("citations", []) if item.get("url")]
                node = knowledge.upsert_node(
                    "idea", "反证候选：" + str(candidate["candidate_id"]),
                    summary=str(candidate.get("statement", ""))[:2000],
                    external_ref="research-counter-evidence:" + str(candidate["candidate_id"]),
                    metadata={
                        "candidate_kind": "counter_evidence_candidate",
                        "epistemic_status": "unreviewed_counter_evidence_candidate",
                        "review_state": "pending_human_review",
                        "refutation_confirmed": False,
                        "claim_status_changed": False,
                        "parent_topic_key": topic_key[:300],
                        "parent_claim_id": claim_id,
                        "source_ids": list(candidate.get("source_ids", []))[:4],
                        "is_refutation_verdict": False,
                    },
                    provenance=urls[:32], status="proposed",
                )
                counter_nodes += 1
                created_or_updated += 1
                for citation in candidate.get("citations", [])[:4]:
                    source_node = source_nodes.get(citation.get("url"))
                    if source_node is None:
                        continue
                    knowledge.add_edge(source_node["id"], node["id"], "relates", metadata={
                        "relationship": "source_context_for_counter_evidence_candidate",
                        "relation_is_not_support_or_refutation": True,
                        "review_state": "pending_human_review",
                    })
                    linked_sources += 1
                knowledge.add_edge(node["id"], claim_id, "relates", metadata={
                    "relationship": "counter_evidence_candidate_related_to_claim",
                    "relation_is_not_support_or_refutation": True,
                    "claim_status_changed": False,
                })
        return {
            "status": "completed", "created_or_updated": created_or_updated,
            "linked_sources": linked_sources, "alternative_nodes": alternative_nodes,
            "counter_evidence_nodes": counter_nodes,
        }
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as exc:
        return {
            "status": "failed", "created_or_updated": created_or_updated,
            "linked_sources": linked_sources, "alternative_nodes": alternative_nodes,
            "counter_evidence_nodes": counter_nodes, "error_type": type(exc).__name__,
        }
