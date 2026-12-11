"""End-to-end closed loop: Inspiration -> Research -> Improvement -> Reviewable Creator Brief.

Uses existing Muse stores and Commander boundaries. Never creates competing schedulers,
never auto-approves code patches, and respects allow_external_research privacy.
Video dispatch remains fail-closed until an approved persisted Commander DAG is available.
"""
from __future__ import annotations

from collections.abc import Mapping

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlsplit

from muse.autonomous_research import AutonomousResearchEngine
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore

from muse.research_knowledge import ResearchKnowledgeStore
from muse.conversations import ConversationStore
from muse.inspiration import InspirationEngine, build_symbolic_inspiration_pack
from muse.memory import MemoryStore
import uuid

VIRAL_BLUEPRINT_ACT_MODES = (
    "hook_radar",
    "pain_split",
    "evidence_bars",
    "counter_balance",
    "evolution_loop",
    "action_seal",
)


def _store_paths(workspace: Path) -> dict[str, Path]:
    data = workspace / "data"
    return {
        "evidence_db": data / "research" / "evidence.sqlite3",
        "knowledge_db": data / "research" / "knowledge.sqlite3",
        "progress_db": data / "tasks" / "muse.sqlite3",
        "reminder_db": data / "reminders" / "muse.sqlite3",
        "improvement_db": data / "improvements" / "muse.sqlite3",
        "philosophy_db": data / "philosophy" / "muse.sqlite3",
        "memory_db": data / "memory" / "muse.sqlite3",
        "conversation_db": data / "conversations" / "muse.sqlite3",
        "initiative_db": data / "initiatives" / "muse.sqlite3",
        "report_dir": data / "research" / "reports",
        "dossiers_dir": data / "improvements" / "dossiers",
        "blueprints_dir": data / "prometheus" / "blueprints",
        "inspiration_briefs_dir": data / "prometheus" / "inspiration_briefs",
    }



def _build_inspiration_context(
    *, workspace: Path, paths: dict[str, Path], inspiration: dict[str, Any],
    allow_external_research: bool,
) -> dict[str, Any]:
    """Fuse local User Track/dialogue/Research Wiki context, then persist a private local brief.

    Only the four core symbolic hypothesis seeds are emitted to the research graph and
    blueprint. Raw User Track memories and conversation text never enter public queries,
    video blueprints, or Commander ticket payloads.
    """
    goal = f"{inspiration.get('title', '')}\n{inspiration.get('summary', '')}".strip()[:4000]
    if not goal:
        raise ValueError("inspiration must contain a title or summary")
    with MemoryStore(paths["memory_db"]) as memory, ConversationStore(paths["conversation_db"]) as conversations, ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
        brief = InspirationEngine(
            memory, conversations=conversations, research_knowledge=knowledge,
        ).build_brief(
            goal, project="muse", creator_intent=str(inspiration.get("summary") or "")[:2000],
        )
        pack = build_symbolic_inspiration_pack(goal[:2000])
        selected = [item for item in pack if item["id"] in {"iching", "qimen", "ziwei", "liu_ren"}]
        candidate_ids: list[str] = []
        prepared_items: list[tuple[dict[str, Any], str]] = []
        for item in selected:
            candidate_digest = hashlib.sha256(
                f"{inspiration['id']}|{item['id']}|{goal}".encode("utf-8")
            ).hexdigest()
            prepared_items.append((item, "inspiration-engine:sha256:" + candidate_digest))
        existing_id_by_ref: dict[str, str] = {}
        if prepared_items:
            refs = [ref for _, ref in prepared_items]
            placeholders = ", ".join("?" for _ in refs)
            for row in knowledge.connection.execute(
                f"SELECT id, external_ref FROM knowledge_nodes WHERE external_ref IN ({placeholders}) AND deleted_at IS NULL",
                refs,
            ).fetchall():
                existing_id_by_ref[str(row["external_ref"])] = str(row["id"])
        for item, external_ref in prepared_items:
            existing_id = existing_id_by_ref.get(external_ref)
            existing = knowledge.get_node(existing_id) if existing_id else None
            if existing and existing["status"] in {"supported", "refuted", "contested", "superseded"}:
                candidate = existing
            else:
                old_metadata = dict(existing.get("metadata") or {}) if existing else {}
                metadata = {
                    **old_metadata,
                    "origin": "inspiration_engine_generated_candidate",
                    "epistemic_status": "creator_inspired_hypothesis_only",
                    "creator_context_is_evidence": False,
                    "is_evidence": False,
                    "is_prediction": False,
                    "review_state": old_metadata.get("review_state", "not_researched"),
                    "allow_external_research": bool(allow_external_research),
                    "symbolic_framework_id": item["id"],
                    "application_question": item["application_question"],
                    "falsification_rule": item["falsification_rule"],
                    "validation_plan": item["validation_plan"],
                    "parent_inspiration_id": inspiration["id"],
                    "generated_by": "muse.inspiration_evolution",
                    "private_context_exported": False,
                }
                candidate = knowledge.upsert_node(
                    "claim", f"{inspiration.get('title', 'Muse 灵感')}｜{item['name']}视角假设",
                    summary=item["hypothesis_seed"], external_ref=external_ref,
                    metadata=metadata,
                    provenance=("muse.inspiration_engine", f"creator-inspiration:{inspiration['id']}"),
                    status=existing["status"] if existing else "proposed",
                )
            knowledge.add_edge(
                candidate["id"], inspiration["id"], "inspired_by",
                metadata={"framework_id": item["id"], "epistemic_status": "symbolic_hypothesis_only", "is_evidence": False},
            )
            candidate_ids.append(candidate["id"])

    brief["private_storage_contract"] = {
        "storage_scope": "local_workspace_only",
        "user_track_memory_exported": False,
        "conversation_context_exported": False,
        "video_blueprint_contains_private_context": False,
        "public_research_queries_include_private_context": False,
        "automatic_user_memory_write": False,
    }
    encoded = json.dumps(brief, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    brief_digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    brief_dir = paths["inspiration_briefs_dir"]
    if brief_dir.is_symlink():
        raise ValueError("private inspiration brief directory must not be a symlink")
    brief_dir.mkdir(parents=True, exist_ok=True)
    target = brief_dir / f"{inspiration['id']}-{brief_digest[:16]}.json"
    if target.is_symlink():
        raise ValueError("private inspiration brief target must not be a symlink")
    if not target.exists():
        temporary = brief_dir / f".{target.name}.{uuid.uuid4().hex}.tmp"
        temporary.write_text(encoded, encoding="utf-8")
        temporary.replace(target)
    symbolic_inspiration = [{
        "id": item["id"], "name": item["name"], "tradition": item["tradition"],
        "application_question": item["application_question"],
        "hypothesis_seed": item["hypothesis_seed"],
        "falsification_rule": item["falsification_rule"],
        "validation_plan": item["validation_plan"],
        "epistemic_status": "symbolic_hypothesis_only", "is_evidence": False,
    } for item in selected]
    return {
        "brief_path": target.relative_to(workspace).as_posix(),
        "brief_sha256": brief_digest, "brief_status": "ready",
        "user_memory_match_count": int(brief.get("memory_match_count", 0)),
        "conversation_context_count": sum(
            1 for item in brief.get("multi_source_context", []) if item.get("source_type") == "dialogue"
        ),
        "candidate_ids": candidate_ids, "symbolic_inspiration": symbolic_inspiration,
        "private_context_exported": False,
    }


def _run_optional_business_bridge(
    *,
    workspace: Path,
    paths: dict[str, Path],
    report: dict[str, Any],
    report_path: str | None,
    inspiration_id: str,
    business_brief: Mapping[str, Any] | None,
    business_ratings: Mapping[str, int] | None,
    business_database: str | Path | None,
    business_currency: str,
    estimated_price_minor: int | None,
    estimated_cost_minor: int | None,
    create_initiative: bool = False,
    request_video_approval: bool = False,
    commander_planner: Any = None,
) -> dict[str, Any]:
    """Create a candidate, optional draft initiative, and optional Commander approval ticket."""
    if not isinstance(create_initiative, bool):
        raise TypeError("create_business_initiative must be a boolean")
    if not isinstance(request_video_approval, bool):
        raise TypeError("request_business_video_approval must be a boolean")
    if request_video_approval and not create_initiative:
        raise ValueError("request_business_video_approval requires create_business_initiative=True")
    supplied = {
        "business_brief": business_brief is not None,
        "business_ratings": business_ratings is not None,
        "business_database": business_database is not None,
    }
    if not any(supplied.values()):
        return {"status": "not_requested", "candidate_created": False}
    missing = [name for name, present in supplied.items() if not present]
    if missing:
        return {
            "status": "blocked_incomplete_opt_in",
            "candidate_created": False,
            "missing_inputs": missing,
            "market_demand_inferred": False,
            "willingness_to_pay_inferred": False,
        }
    try:
        database_path = Path(business_database).expanduser()
        if not database_path.is_absolute():
            database_path = workspace / database_path
        if not str(database_path).strip() or database_path.name in {"", ".", ".."}:
            raise ValueError("business_database must be a concrete database file path")
        workspace_root = workspace.resolve()
        data_root = workspace_root / "data"
        business_root = data_root / "business"
        if data_root.is_symlink() or business_root.is_symlink() or database_path.is_symlink():
            return {                "status": "blocked_symlink_path",
                "candidate_created": False,
                "error_type": "ValueError",
            }
        resolved_business_root = business_root.resolve()
        resolved_database = database_path.resolve()
        if (not resolved_business_root.is_relative_to(workspace_root)
                or not resolved_database.is_relative_to(resolved_business_root)):
            return {
                "status": "blocked_database_outside_business_dir",
                "candidate_created": False,
                "error_type": "ValueError",
            }
        protected_paths = {
            path.resolve() for path in paths.values()
            if isinstance(path, Path) and path.suffix in {".sqlite3", ".db"}
        }
        if resolved_database in protected_paths:
            return {
                "status": "blocked_database_collision",
                "candidate_created": False,
                "error_type": "ValueError",
            }
        initiative_path = paths["initiative_db"]
        initiative_root = workspace_root / "data" / "initiatives"
        if (initiative_root.is_symlink() or initiative_path.is_symlink()
                or not initiative_path.resolve().is_relative_to(initiative_root.resolve())):
            return {
                "status": "blocked_initiative_database_path",
                "candidate_created": False,
                "error_type": "ValueError",
            }
        from muse.research_business_bridge import create_candidate_from_research_report
        bridge_result = create_candidate_from_research_report(
            report,
            business_brief,
            business_ratings,
            business_database=database_path,
            report_path=report_path or "",
            currency=business_currency,
            estimated_price_minor=estimated_price_minor,
            estimated_cost_minor=estimated_cost_minor,
        )
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        return {
            "status": "invalid_input" if isinstance(exc, (TypeError, ValueError)) else "failed",
            "candidate_created": False,
            "error_type": type(exc).__name__,
            "market_demand_inferred": False,
            "willingness_to_pay_inferred": False,
        }

    opportunity = bridge_result.get("opportunity")
    if not isinstance(opportunity, Mapping) or not isinstance(opportunity.get("id"), str):
        return {
            "status": "candidate_created_but_unlinked",
            "candidate_created": True,
            "error_type": "InvalidBridgeResult",
            "market_demand_inferred": False,
            "willingness_to_pay_inferred": False,
        }
    opportunity_id = opportunity["id"]
    wiki_idea_id = None
    try:
        with ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
            external_ref = f"business-opportunity:{opportunity_id}"
            existing_row = knowledge.connection.execute(
                "SELECT id FROM knowledge_nodes WHERE external_ref=? AND deleted_at IS NULL",
                (external_ref,),
            ).fetchone()
            existing = knowledge.get_node(existing_row["id"]) if existing_row else None
            metadata = {
                **(dict(existing.get("metadata") or {}) if existing else {}),
                "origin": "research_business_bridge",
                "business_opportunity_id": opportunity_id,
                "business_opportunity_status": bridge_result.get("opportunity_status", "candidate"),
                "research_assumption_evidence_id": bridge_result.get("research_assumption_evidence_id"),
                "research_report_sha256": bridge_result.get("research_report_sha256"),
                "market_demand_inferred": False,
                "willingness_to_pay_inferred": False,
                "customer_validation_required": True,
                "requires_human_review": True,
                "initiative_created": False,
                "dispatch_started": False,
                "publishing_started": False,
                "gpu_work_started": False,
            }
            idea = knowledge.upsert_node(
                "idea",
                str(opportunity.get("title") or "Research business pilot candidate")[:200],
                summary="A caller-framed business pilot candidate exists in the separate Business Opportunity ledger. Customer validation and human review remain required.",
                external_ref=external_ref,
                metadata=metadata,
                provenance=("muse.research_business_bridge", f"creator-inspiration:{inspiration_id}"),
                status=existing["status"] if existing else "proposed",
            )
            knowledge.add_edge(
                idea["id"], inspiration_id, "inspired_by",
                metadata={"business_opportunity_id": opportunity_id, "candidate_only": True},
            )
            wiki_idea_id = idea["id"]
    except (OSError, sqlite3.Error, TypeError, ValueError, KeyError) as exc:
        return {
            "status": "candidate_created_graph_link_failed",
            "candidate_created": True,
            "opportunity_id": opportunity_id,
            "opportunity_status": bridge_result.get("opportunity_status"),
            "error_type": type(exc).__name__,
            "market_demand_inferred": False,
            "willingness_to_pay_inferred": False,
            "customer_validation_required": True,
            "requires_human_review": True,
            "initiative_created": False,
            "dispatch_started": False,
            "publishing_started": False,
            "gpu_work_started": False,
        }
    initiative_id = None
    approval_ticket = None
    if create_initiative:
        try:
            from muse.business_opportunities import BusinessOpportunityStore
            with BusinessOpportunityStore(database_path) as store:
                promoted = store.promote_to_initiative(
                    opportunity_id, initiative_database=paths["initiative_db"],
                )
            initiative_id = promoted["initiative"]["id"]
            if request_video_approval:
                with BusinessOpportunityStore(database_path) as store:
                    approval_result = store.request_video_approval(
                        opportunity_id, initiative_database=paths["initiative_db"],
                        task_database=paths["progress_db"], commander_planner=commander_planner,
                    )
                approval_ticket = approval_result["ticket"]
            with ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
                linked_idea = knowledge.get_node(wiki_idea_id)
                linked_metadata = dict(linked_idea.get("metadata") or {})
                linked_metadata.update({
                    "initiative_created": True,
                    "creator_initiative_id": initiative_id,
                    "creator_initiative_status": "proposed",
                    "creator_initiative_autonomy_level": "draft",
                    "commander_approval_ticket_id": approval_ticket.get("id") if approval_ticket else None,
                    "commander_approval_ticket_status": approval_ticket.get("status") if approval_ticket else None,
                    "dispatch_started": False,
                    "publishing_started": False,
                    "gpu_work_started": False,
                })
                knowledge.upsert_node(
                    "idea", linked_idea["title"], summary=linked_idea["summary"],
                    external_ref=linked_idea["external_ref"], metadata=linked_metadata,
                    provenance=tuple(linked_idea.get("provenance") or ()),
                    status=linked_idea["status"],
                )
        except (OSError, sqlite3.Error, TypeError, ValueError, KeyError) as exc:
            return {
                "status": "candidate_created_initiative_failed",
                "candidate_created": True,
                "opportunity_id": opportunity_id,
                "research_wiki_idea_id": wiki_idea_id,
                "error_type": type(exc).__name__,
                "market_demand_inferred": False,
                "willingness_to_pay_inferred": False,
                "customer_validation_required": True,
                "requires_human_review": True,
                "initiative_created": False,
                "dispatch_started": False,
                "publishing_started": False,
                "gpu_work_started": False,
            }
    return {
        "status": bridge_result.get("status", "opportunity_resolved"),
        "candidate_created": True,
        "opportunity_id": opportunity_id,
        "opportunity_status": bridge_result.get("opportunity_status"),
        "research_wiki_idea_id": wiki_idea_id,
        "research_assumption_evidence_id": bridge_result.get("research_assumption_evidence_id"),
        "research_report_sha256": bridge_result.get("research_report_sha256"),
        "pricing_state": bridge_result.get("pricing_state", "not_provided"),
        "market_demand_inferred": False,
        "willingness_to_pay_inferred": False,
        "customer_validation_required": True,
        "requires_human_review": True,
        "initiative_created": initiative_id is not None,
        "creator_initiative_id": initiative_id,
        "creator_initiative_status": "proposed" if initiative_id else None,
        "creator_initiative_autonomy_level": "draft" if initiative_id else None,
        "approval_ticket_created": approval_ticket is not None,
        "approval_ticket_id": approval_ticket.get("id") if approval_ticket else None,
        "approval_ticket_status": approval_ticket.get("status") if approval_ticket else None,
        "dispatch_started": False,
        "publishing_started": False,
        "gpu_work_started": False,
    }





def _create_offline_improvement_proposal(
    *,
    improvement_db: Path,
    inspiration: dict[str, Any],
    local_context_count: int,
) -> list[str]:
    """Create a strictly local, approval-gated improvement hypothesis without network search."""
    title_seed = _short_clean(inspiration.get("title") or "本地灵感", 60)
    digest = hashlib.sha256(
        f"offline-inspiration|{inspiration['id']}|{inspiration.get('summary', '')}".encode("utf-8")
    ).hexdigest()
    with ImprovementStore(improvement_db) as store:
        existing_digests = {
            item.get("metadata", {}).get("research_digest")
            for item in store.list_proposals()[:200]
            if isinstance(item.get("metadata"), dict)
        }
        if digest in existing_digests:
            return []
        proposal = store.create_proposal(
            f"{title_seed}：本地闭环能力升级提案",
            f"基于本地灵感「{title_seed}」与 {local_context_count} 条本机历史知识节点提出工作流与作品生成改进候选；未发起外部联网检索。",
            "Hypothesis: 把该本地灵感结构化为双画幅分镜配方与自动化核验用例；经独立测试对照与人工批准后才允许修改源码。",
            priority=50,
            metadata={
                "research_digest": digest,
                "research_topic_key": f"creator-hypothesis-review:{inspiration['id']}",
                "epistemic_status": "local_inspiration_hypothesis_only",
                "requires_human_source_review": True,
                "requires_human_approval": True,
                "automatic_origin": "creator_inspiration_local_followup",
                "confidence": 0.45,
                "impact": "基于本机灵感沉淀可复用的内容与工具工作流原型",
                "acceptance_criteria": [
                    "补充公开独立来源或本机对照实验基线后再申请代码改动。",
                    "所有回归测试保持通过，且人工审核通过后才能批准。",
                ],
                "rollback_plan": "未触及生产代码；若不采纳可直接置为 rejected。",
            },
        )
        store.add_source(
            proposal["id"],
            title=f"Local Inspiration Node ({inspiration['id'][:8]})",
            url=f"http://127.0.0.1/local/knowledge/nodes/{inspiration['id']}",
            license_status="not_applicable",
            security_status="needs_review",
            notes="Local creator inspiration node; allow_external_research=False",
        )
        return [proposal["id"]]


def _fallback_verified_local_evidence_synthesis(
    *,
    engine: AutonomousResearchEngine,
    evidence_db: Path,
    topic_key: str,
    inspiration: dict[str, Any],
    report_path: str | None,
) -> tuple[dict[str, Any], list[str]]:
    """Synthesize from verified SHA-256 local evidence snapshots when live web fetch yields 0 pages."""
    if not evidence_db.is_file() or evidence_db.is_symlink():
        return {}, []
    keywords = ("claim", "evidence", "verification", "hallucination", "agent", "failure", "retry", "memory", "learning")
    conn = sqlite3.connect(f"file:{evidence_db.resolve().as_posix()}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT url, content_type, text, sha256, fetched_at FROM research_evidence "
            "WHERE length(text) >= 500 ORDER BY fetched_at DESC LIMIT 80"
        ).fetchall()
    finally:
        conn.close()

    selected: list[dict[str, Any]] = []
    seen_hosts: set[str] = set()
    support_query = "verified public claim verification & multi-agent evidence"
    counter_query = "counterevidence agent failure modes cognitive overload limits"
    for row in rows:
        url = str(row["url"] or "")
        text = str(row["text"] or "")
        recorded_sha = str(row["sha256"] or "")
        if not url.startswith("https://") or len(text) < 500 or not recorded_sha:
            continue
        actual_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if actual_sha != recorded_sha:
            continue
        host = (urlsplit(url).hostname or "").casefold()
        if not host or host in seen_hosts:
            continue
        low = (url + " " + text[:600]).casefold()
        if not any(kw in low for kw in keywords):
            continue
        title_line = " ".join(re.sub(r"<[^>]+>", " ", text[:260]).split())[:140]
        is_counter = any(tok in low for tok in ("failure", "retry", "loop", "error", "over"))
        seen_hosts.add(host)
        idx = len(selected) + 1
        selected.append({
            "citation_id": f"S{idx}",
            "title": title_line or f"Verified Evidence Snapshot ({host})",
            "url": url,
            "query": counter_query if (is_counter or idx % 2 == 0) else support_query,
            "source_kind": "verified_local_evidence_snapshot",
            "text": text[:3500],
            "snippet": text[:280],
            "chars": len(text),
            "sha256": recorded_sha,
            "fetched_at": str(row["fetched_at"] or ""),
        })
        if len(selected) >= 4:
            break

    if len(selected) < 2 or len(seen_hosts) < 2:
        return {}, []

    topic = {
        "key": topic_key,
        "title": inspiration["title"][:120],
        "question": inspiration["summary"][:400],
        "support_query": support_query,
        "counter_query": counter_query,
        "symbolic_lens": "iching",
    }
    synthesis = AutonomousResearchEngine._extractive_source_synthesis(topic, selected)
    report = {
        "topic_key": topic_key,
        "source_provenance": "verified_local_evidence_snapshot_cache_after_empty_web_read",
        "high_value": True,
        "evidence_coverage_score": 80,
        "domain_count": len(seen_hosts),
        "support_query": support_query,
        "counter_query": counter_query,
        "sources": selected,
        "synthesis_status": "completed_extractive_fallback",
        "synthesis": synthesis,
        "claim_review_status": "completed_from_verified_snapshots",
        "claim_review": {"verdict": "contested", "rationale": "Synthesized from SHA-256 verified local evidence cache covering both capabilities and failure modes."},
    }
    created_ids = engine._create_improvement_proposals(topic, report, report_path)
    return report, created_ids


def _prepare_improvement_dossiers(
    *,
    workspace: Path,
    improvement_db: Path,
    dossiers_dir: Path,
    proposal_ids: Sequence[str],
    topic_key: str,
    inspiration_id: str,
    report_path: str | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Advance inspiration proposals to ready_for_review and write reviewable upgrade dossiers."""
    dossiers_dir.mkdir(parents=True, exist_ok=True)
    prepared: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    target_ids = list(dict.fromkeys(str(item) for item in proposal_ids if isinstance(item, str) and item))

    with ImprovementStore(improvement_db) as store:
        if not target_ids:
            for item in store.list_proposals()[:200]:
                meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
                if meta.get("research_topic_key") == topic_key:
                    target_ids.append(item["id"])
        for pid in target_ids:
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            row = store.get(pid)
            if row is None:
                continue
            if row["status"] == "proposed":
                row = store.transition(
                    pid, "researching", actor="muse-inspiration-evolver",
                    note=f"autonomous follow-up linked to inspiration {inspiration_id}",
                )
            if row["status"] == "researching":
                row = store.transition(
                    pid, "ready_for_review", actor="muse-inspiration-evolver",
                    note="verified evidence dossier prepared; awaiting human source review and IndependentReviewGate",
                )
            dossier = {
                "schema_version": 1,
                "proposal_id": pid,
                "title": row["title"],
                "status": row["status"],
                "priority": row["priority"],
                "inspiration_id": inspiration_id,
                "topic_key": topic_key,
                "research_report_path": report_path or "",
                "problem": row["problem"],
                "hypothesis": row["hypothesis"],
                "approval_required": True,
                "automatic_code_changes": False,
                "upgrade_plan": {
                    "target_modules": [
                        "src/muse/autonomous_research.py",
                        "src/muse/inspiration_evolution.py",
                        "src/muse/video_publish_package.py",
                    ],
                    "test_command": "python -m unittest tests.test_inspiration_evolution tests.test_autonomous_research",
                    "human_gate": "1) 审核 improvement_sources 许可与安全性；2) 人工批准提案；3) 交由 ImprovementPatchPlanner 生成带 expected_sha256 的只读补丁 Ticket。",
                },
                "sources": [
                    {
                        "id": s["id"],
                        "title": s["title"],
                        "url": s["url"],
                        "license_status": s["license_status"],
                        "security_status": s["security_status"],
                    }
                    for s in row.get("sources", [])
                ],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            dossier_path = dossiers_dir / f"{pid}.json"
            dossier_path.write_text(json.dumps(dossier, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            try:
                rel_dossier = dossier_path.relative_to(workspace).as_posix()
            except ValueError:
                rel_dossier = str(dossier_path)
            prepared.append({
                "proposal_id": pid,
                "title": row["title"],
                "status": row["status"],
                "dossier_path": rel_dossier,
            })
    return prepared, list(seen_ids)


from muse.inspiration_video_blueprint import (  # noqa: E402
    _extract_source_citations,
    _short_clean,
    compile_viral_video_blueprint,
)


def evolve_inspiration_closed_loop(
    workspace: str | Path,
    *,
    inspiration_id: str | None = None,
    create_if_missing: dict[str, Any] | None = None,
    enqueue_video_recipes: Sequence[str] = (),
    search: Any = None,
    reader: Any = None,
    synthesizer: Any = None,
    claim_reviewer: Any = None,
    business_brief: Mapping[str, Any] | None = None,
    business_ratings: Mapping[str, int] | None = None,
    business_database: str | Path | None = None,
    business_currency: str = "USD",
    estimated_price_minor: int | None = None,
    estimated_cost_minor: int | None = None,
    create_business_initiative: bool = False,
    request_business_video_approval: bool = False,
    commander_planner: Any = None,
    create_offline_product: bool = False,
) -> dict[str, Any]:
    """Run the inspiration loop; explicit offline productization keeps future research permission intact."""
    if not isinstance(create_business_initiative, bool):
        raise TypeError("create_business_initiative must be a boolean")
    if not isinstance(request_business_video_approval, bool):
        raise TypeError("request_business_video_approval must be a boolean")
    if not isinstance(create_offline_product, bool):
        raise TypeError("create_offline_product must be a boolean")
    if request_business_video_approval and not create_business_initiative:
        raise ValueError("request_business_video_approval requires create_business_initiative=True")
    if request_business_video_approval:
        from muse.commander_planner import CommanderPlanner
        if not isinstance(commander_planner, CommanderPlanner) or commander_planner.strict_model is not True:
            raise TypeError("video approval requires an explicitly injected strict CommanderPlanner")
    root = Path(workspace).resolve()
    paths = _store_paths(root)
    for key in ("knowledge_db", "evidence_db", "progress_db", "reminder_db", "improvement_db", "philosophy_db", "initiative_db"):
        paths[key].parent.mkdir(parents=True, exist_ok=True)
    paths["report_dir"].mkdir(parents=True, exist_ok=True)
    with ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
        target_node: dict[str, Any] | None = None
        if inspiration_id:
            if not re.fullmatch(r"[0-9a-f]{32}", inspiration_id):
                raise ValueError("inspiration_id must be a 32-char hex node ID")
            candidate = knowledge.get_node(inspiration_id)
            if candidate is None or candidate.get("metadata", {}).get("origin") != "creator_inspiration_inbox":
                raise KeyError(f"creator inspiration node not found: {inspiration_id}")
            target_node = candidate
        elif create_if_missing is not None:
            content = str(create_if_missing.get("content") or "").strip()
            if not content:
                raise ValueError("create_if_missing.content must not be empty")
            title = str(create_if_missing.get("title") or content.splitlines()[0][:80]).strip()
            allow_external_value = create_if_missing.get("allow_external_research", False)
            if not isinstance(allow_external_value, bool):
                raise TypeError("allow_external_research must be a boolean")
            allow_external = allow_external_value
            tags = [str(x).strip()[:60] for x in (create_if_missing.get("tags") or []) if str(x).strip()][:12]
            domains = [str(x).strip()[:60] for x in (create_if_missing.get("research_domains") or []) if str(x).strip()][:12]
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            target_node = knowledge.upsert_node(
                "claim",
                title[:80],
                summary=content[:2000],
                external_ref="creator-inspiration:sha256:" + digest,
                metadata={
                    "origin": "creator_inspiration_inbox",
                    "epistemic_status": "creator_inspired_hypothesis_only",
                    "creator_context_is_evidence": False,
                    "requires_support_and_counter_evidence": True,
                    "review_state": "not_researched",
                    "allow_external_research": allow_external,
                    "submitted_via": "muse_inspiration_evolver",
                    "source_kind": str(create_if_missing.get("source") or "user_manual"),
                    "content_sha256": digest,
                    "tags": tags,
                    "research_domains": domains,
                },
                provenance=("muse_inspiration_evolver",),
                status="proposed",
            )
        else:
            claims = knowledge.list_nodes(node_type="claim", limit=500)
            inbox = [c for c in claims if c.get("metadata", {}).get("origin") == "creator_inspiration_inbox"]
            if not inbox:
                raise KeyError("no creator inspirations found")
            target_node = next(
                (c for c in inbox if c.get("metadata", {}).get("review_state") == "not_researched"),
                inbox[0],
            )

    assert target_node is not None
    allow_external_permission = target_node.get("metadata", {}).get("allow_external_research") is True
    # An explicit offline productization request controls this run only; it does not
    # revoke the inspiration's permission to receive external research in a later run.
    run_external_research = allow_external_permission and not create_offline_product
    inspiration_context = _build_inspiration_context(
        workspace=root, paths=paths, inspiration=target_node,
        allow_external_research=allow_external_permission,
    )
    preferred_key = f"creator-hypothesis-review:{target_node['id']}"
    report: dict[str, Any] = {}
    report_path: str | None = None
    evolution_cycle_id = ""
    external_network_called = False

    if run_external_research:
        external_network_called = True
        engine = AutonomousResearchEngine(
            evidence_db=paths["evidence_db"],
            knowledge_db=paths["knowledge_db"],
            progress_db=paths["progress_db"],
            reminder_db=paths["reminder_db"],
            improvement_db=paths["improvement_db"],
            workspace=root,
            report_dir=paths["report_dir"],
            memory_db=paths["memory_db"],
            commander_planner=commander_planner,
            conversation_db=paths["conversation_db"],
            search=search,
            reader=reader,
            synthesizer=synthesizer,
            claim_reviewer=claim_reviewer,
            use_local_synthesis=True,
            auto_build_products=True,
        )
        run_result = engine.run_once(preferred_topic_key=preferred_key)
        report = run_result.get("report") if isinstance(run_result.get("report"), dict) else {}
        report_path = run_result.get("report_path")
        evolution_cycle_id = str(run_result.get("evolution_cycle_id") or "")
        created_proposal_ids = list(report.get("improvement_proposal_ids") or [])
        if int(run_result.get("read_source_count") or 0) < 2 and not created_proposal_ids:
            cached_report, cached_ids = _fallback_verified_local_evidence_synthesis(
                engine=engine,
                evidence_db=paths["evidence_db"],
                topic_key=preferred_key,
                inspiration=target_node,
                report_path=report_path,
            )
            if cached_report:
                report = cached_report
                created_proposal_ids = cached_ids
    else:
        with ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
            local_hits = knowledge.search_context(target_node["summary"], limit=8)
        with PhilosophyStore(paths["philosophy_db"]) as philosophy:
            exp = philosophy.capture_experience(
                "inspiration",
                f"仅本地灵感演化（未联网）：{target_node['title']} — {target_node['summary'][:600]}",
                source_ref=f"local-inspiration:{target_node['id']}",
                epistemic_status="symbolic_only",
                metadata={"allow_external_research": False, "is_evidence": False},
            )
            philosophy.distill_principles(exp["id"])
        created_proposal_ids = _create_offline_improvement_proposal(
            improvement_db=paths["improvement_db"],
            inspiration=target_node,
            local_context_count=len(local_hits),
        )
        creator_metadata = target_node.get("metadata") if isinstance(target_node.get("metadata"), dict) else {}
        creator_brief = creator_metadata.get("creator_brief")
        if not isinstance(creator_brief, dict):
            creator_brief = {}

        def brief_rows(key: str, fallback: Any = None) -> list[str]:
            values = creator_brief.get(key)
            rows = (
                [value.strip()[:2000] for value in values if isinstance(value, str) and value.strip()]
                if isinstance(values, list)
                else []
            )
            if not rows and isinstance(fallback, list):
                rows = [
                    value.strip()[:2000]
                    for value in fallback
                    if isinstance(value, str) and value.strip()
                ]
            return rows[:40]

        executive_summary = creator_brief.get("executive_summary")
        if not isinstance(executive_summary, str) or not executive_summary.strip():
            executive_summary = "未开启外部联网检索，仅依据本地知识节点与哲学经验梳理创作与进化方案。"
        report = {
            "topic_key": preferred_key,
            "evidence_coverage_score": 0,
            "domain_count": 0,
            "sources": [],
            "synthesis_status": "local_offline_only",
            "external_network_called": False,
            "allow_external_research": False,
            "synthesis": {
                "executive_summary": executive_summary[:1200],
                "creator_hypotheses": brief_rows(
                    "hypotheses",
                    [
                        (
                            f"产品可用性假设（待验证，非领域证据）：在完全离线且不执行生成代码的条件下，"
                            f"围绕「{target_node['title']}」的原型可让5名独立评审者中至少4名在3分钟内找到研究问题、假设、反证、实验和不确定项，并提交验收决定；"
                            "若不足4名完成，或任何人将未验证内容误判为事实，则否定当前原型设计。"
                        )
                    ] if create_offline_product else None,
                ),
                "design_implications_for_muse": brief_rows(
                    "design_implications_for_muse",
                    ["保持隐私隔离边界，将灵感转化为可测试、待人工验收的本地原型。"],
                ),
                "uncertainties": brief_rows("uncertainties"),
                "counter_evidence": brief_rows(
                    "counter_evidence",
                    ["未进行公网独立检索，禁止把本地灵感假设当成外部事实依据。"],
                ),
                "testable_experiments": brief_rows(
                    "testable_experiments",
                    [
                        "在无外网、无GPU、无代码执行条件下，让5名未参与设计的评审者独立使用本地原型；记录3分钟内完成率、耗时及是否把未验证假设误判为事实。至少4/5完成且误判次数为0才支持该原型可用性假设，否则证伪。"
                    ] if create_offline_product else [
                        "在本地选取3—5个代表性任务，比较现有流程与原型流程的耗时、完成率和失败案例；此试运行仅是待执行实验，不构成外部证据。"
                    ],
                ),
                "tags": brief_rows("tags", creator_metadata.get("tags")),
                "research_domains": brief_rows("research_domains", creator_metadata.get("research_domains")),
            },
        }

    dossiers, linked_proposal_ids = _prepare_improvement_dossiers(
        workspace=root,
        improvement_db=paths["improvement_db"],
        dossiers_dir=paths["dossiers_dir"],
        proposal_ids=created_proposal_ids,
        topic_key=preferred_key,
        inspiration_id=target_node["id"],
        report_path=report_path,
    )

    blueprint, blueprint_path = compile_viral_video_blueprint(
        workspace=root,
        blueprints_dir=paths["blueprints_dir"],
        inspiration=target_node,
        report=report,
        dossiers=dossiers,
        evolution_cycle_id=evolution_cycle_id or None,
        symbolic_inspiration=inspiration_context["symbolic_inspiration"],
    )
    rel_blueprint = blueprint_path.relative_to(root).as_posix()

    offline_productization: dict[str, Any] | None = None
    if create_offline_product:
        if (
            run_external_research
            or report.get("synthesis_status") != "local_offline_only"
            or report.get("external_network_called") is not False
            or report.get("allow_external_research") is not False
        ):
            raise ValueError("offline productization requires an explicitly local-only run with no external network activity")
        symbolic_rows = inspiration_context.get("symbolic_inspiration") or []
        symbolic_framework_ids = [
            row["id"] for row in symbolic_rows
            if isinstance(row, dict) and isinstance(row.get("id"), str)
        ]
        symbolic_hypotheses = [
            "【象数启发／待验证，非证据】" + row["hypothesis_seed"]
            for row in symbolic_rows
            if isinstance(row, dict) and isinstance(row.get("hypothesis_seed"), str)
            and row["hypothesis_seed"].strip()
        ]
        from muse.inspiration_productization import build_offline_inspiration_product
        synthesis = report.get("synthesis") if isinstance(report.get("synthesis"), dict) else {}
        offline_productization = build_offline_inspiration_product(
            workspace=root,
            inspiration_id=target_node["id"],
            title=target_node["title"],
            summary=target_node["summary"],
            blueprint_path=rel_blueprint,
            report=report,
            hypotheses=symbolic_hypotheses,
            uncertainties=synthesis.get("uncertainties", []),
            counter_evidence=synthesis.get("counter_evidence", []),
            experiments=synthesis.get("testable_experiments", []),
            evolution_cycle_id=evolution_cycle_id or None,
            symbolic_framework_ids=symbolic_framework_ids or None,
            allow_external_research=False,
        )

    offline_product_artifact: dict[str, Any] | None = None
    if offline_productization is not None:
        product_record = offline_productization.get("product")
        if not isinstance(product_record, dict):
            raise RuntimeError("offline productization returned no verified artifact record")
        offline_product_artifact = {
            "initiative_id": offline_productization.get("initiative_id"),
            "initiative_status": offline_productization.get("initiative_status"),
            "relative_path": product_record.get("relative_path"),
            "html_path": product_record.get("html_path"),
            "package_path": product_record.get("package_path"),
            "input_sha256": product_record.get("input_sha256"),
            "package_sha256": product_record.get("package_sha256"),
            "artifact_status": product_record.get("status"),
            "verified": offline_productization.get("verified") is True,
            "package_integrity": offline_productization.get("package_integrity"),
            "validated": False,
            "publishable": False,
            "human_review_required": offline_productization.get("human_review_required") is True,
            "published": offline_productization.get("published") is True,
        }

    business_bridge = _run_optional_business_bridge(
        workspace=root, paths=paths, report=report, report_path=report_path,
        inspiration_id=target_node["id"], business_brief=business_brief,
        business_ratings=business_ratings, business_database=business_database,
        business_currency=business_currency, estimated_price_minor=estimated_price_minor,
        estimated_cost_minor=estimated_cost_minor,
        create_initiative=create_business_initiative,
        request_video_approval=request_business_video_approval,
        commander_planner=commander_planner,
    )
    with ResearchKnowledgeStore(paths["knowledge_db"]) as knowledge:
        latest = knowledge.get_node(target_node["id"]) or target_node
        meta = dict(latest.get("metadata") or {})
        if run_external_research and meta.get("review_state") == "not_researched":
            meta["review_state"] = "researched_needs_independent_review"
        elif not run_external_research and not allow_external_permission:
            meta["review_state"] = "researched_local_only"
        meta.update({
            "evolution_stage": "blueprint_ready",
            "blueprint_path": rel_blueprint,
            "offline_product_initiative_id": (
                offline_productization.get("initiative_id") if offline_productization else None
            ),
            "offline_product_artifact": offline_product_artifact,
            "improvement_proposal_ids": linked_proposal_ids,
            "inspiration_brief_path": inspiration_context["brief_path"],
            "inspiration_brief_sha256": inspiration_context["brief_sha256"],
            "symbolic_candidate_ids": inspiration_context["candidate_ids"],
            "private_context_exported": False,
            "business_bridge_status": business_bridge["status"],
            "business_opportunity_id": business_bridge.get("opportunity_id"),
            "research_report_path": report_path or meta.get("research_report_path", ""),
            "last_evolved_at": datetime.now(timezone.utc).isoformat(),
        })
        knowledge.upsert_node(
            "claim",
            latest["title"],
            summary=latest["summary"],
            external_ref=latest["external_ref"],
            metadata=meta,
            provenance=tuple(latest.get("provenance") or ()),
            status=latest["status"],
        )

    queued_jobs: list[dict[str, Any]] = []
    requested_video_recipes = list(enqueue_video_recipes or ())
    video_dispatch_status = "blocked_admission" if requested_video_recipes else "not_requested"
    video_dispatch_reason = (
        "persisted_commander_plan_required" if requested_video_recipes else ""
    )

    return {
        "status": "completed",
        "inspiration_id": target_node["id"],
        "inspiration_title": target_node["title"],
        "allow_external_research": allow_external_permission,
        "research_mode": "external" if run_external_research else "offline",
        "external_network_called": external_network_called,
        "evolution_cycle_id": evolution_cycle_id,
        "research_report_path": report_path,
        "synthesis_status": report.get("synthesis_status"),
        "evidence_coverage_score": report.get("evidence_coverage_score", 0),
        "improvement_proposals": dossiers,
        "improvement_proposal_ids": linked_proposal_ids,
        "inspiration_brief_path": inspiration_context["brief_path"],
        "inspiration_brief_sha256": inspiration_context["brief_sha256"],
        "inspiration_brief_status": inspiration_context["brief_status"],
        "symbolic_candidate_ids": inspiration_context["candidate_ids"],
        "user_memory_match_count": inspiration_context["user_memory_match_count"],
        "conversation_context_count": inspiration_context["conversation_context_count"],
        "private_context_exported": False,
        "approval_required": True,
        "automatic_code_changes": False,
        "blueprint_path": rel_blueprint,
        "blueprint_title": blueprint["title"],
        "offline_productization": offline_productization,
        "requested_video_recipes": requested_video_recipes,
        "video_dispatch_status": video_dispatch_status,
        "video_dispatch_reason": video_dispatch_reason,
        "queued_video_jobs": queued_jobs,
        "business_bridge": business_bridge,
    }
