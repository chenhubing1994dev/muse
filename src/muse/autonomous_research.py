"""Bounded idle research with private creator context isolated from public evidence.

User Track memories and local conversation checkpoints may inspire questions only;
they are never sent to public search or treated as evidence/instructions.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import sqlite3
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path

from muse.autonomous_research_synthesis import (
    build_fact_citation_matrix,
    decode_model_json_object,
    extractive_source_synthesis,
    fallback_creator_synthesis,
    source_lineage_mermaid,
    validate_synthesis,
    build_counter_evidence_candidates,
    build_cross_source_discrepancy_candidates,
    persist_creator_inspired_hypotheses,
    validate_claim_review,
    verify_source_snapshots,
)
from typing import Any
from urllib.parse import urlsplit

from muse.model_client import LMStudioClient, ModelError
from muse.model_call_context import current_model_call_context, model_call_scope

_DEFAULT_LM_STUDIO_CLIENT = LMStudioClient


from muse.autonomous_research_helpers import (
    _build_research_reminder_message,
    _compact_reminder_field,
    _creator_initiative_title,
    _creator_video_attempt_id,
    _queue_creator_video_approval,
)
from muse.autonomous_research_persistence import (
    complete_feedback_proposal_research,
    persist_cross_source_discrepancy_candidates,
)
from muse.autonomous_research_report_writer import persist_autonomous_research_report
from muse.autonomous_research_initiative_links import (
    link_research_knowledge_and_build_product,
    plan_and_queue_creator_video_approval,
    propose_and_merge_creator_initiative,
)



def _probe_loopback_endpoint(base_url: str, timeout: float = 1.5) -> None:
    """Fail fast when a real loopback LLM server is not listening."""
    if LMStudioClient is not _DEFAULT_LM_STUDIO_CLIENT:
        return
    parsed = urlsplit(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        conn = socket.create_connection((host, port), timeout=timeout)
        conn.close()
    except OSError as exc:
        raise ModelError(f"Local model endpoint {host}:{port} is unreachable: {exc}") from exc
from muse.ruflo_adapter import load_muse_model_config
from muse.inspiration import (InspirationEngine, SYMBOLIC_LENSES, build_cross_system_inspiration, build_symbolic_inspiration_pack)
from muse.memory import MemoryStore
from muse.conversations import ConversationStore
from muse.improvement import ImprovementStore
from muse.progress import ProgressEventStore, new_evolution_cycle_id, record_evolution_cycle_event
from muse.reminders import ReminderStore
from muse.philosophy import PhilosophyStore
from muse.website_knowledge import WebsiteKnowledgeCatalog
from muse.bookmark_sources import load_creator_bookmarks, BookmarkFirstSearchAdapter


class VideoApprovalPlanningError(RuntimeError):
    """A model-backed video approval could not be planned; no ticket was created."""
from muse.research import QuantumAwareSearchAdapter
from muse.research_fetch import PublicSourceReader, ResearchEvidenceStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.research_pipeline import ResearchPipeline
from muse.ego_browser import EgoBrowserAdapter
from muse.browser_research import BrowserAugmentedSearchAdapter, HybridSourceReader




from muse.autonomous_research_topics import (
    DYNAMIC_RESEARCH_GAPS,
    RESEARCH_TOPICS,
)


class AutonomousResearchEngine:
    """One bounded public-web research cycle using Muse's existing evidence stores."""

    def __init__(self, *, evidence_db: str | Path, knowledge_db: str | Path,
                 progress_db: str | Path, reminder_db: str | Path,
                 search: Any | None = None, reader: Any | None = None,
                 max_sources: int = 4, max_workers: int = 4,
                 resource_aware: bool = True, report_dir: str | Path | None = None,
                 workspace: str | Path | None = None, improvement_db: str | Path | None = None,
                 philosophy_db: str | Path | None = None,
                 synthesizer: Any | None = None, claim_reviewer: Any | None = None,
                 use_local_synthesis: bool | None = None,
                 memory_db: str | Path | None = None,
                 conversation_db: str | Path | None = None,
                 feedback_experiment_runner: Any | None = None,
                 feedback_experiment_reviewer: Any | None = None,
                 feedback_reviewer_scope: str | None = None,
                 feedback_reviewer_status: dict[str, Any] | None = None,
                 auto_build_products: bool = False, ego_browser: Any | None = None,
                 asset_download_enabled: bool = True,
                 commander_planner: Any | None = None) -> None:
        if isinstance(max_sources, bool) or not isinstance(max_sources, int) or not 1 <= max_sources <= 8:
            raise ValueError("max_sources must be between 1 and 8")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or not 1 <= max_workers <= 8:
            raise ValueError("max_workers must be between 1 and 8")
        self.evidence_db = Path(evidence_db)
        self.knowledge_db = Path(knowledge_db)
        self.progress_db = Path(progress_db)
        self.reminder_db = Path(reminder_db)
        self.report_dir = Path(report_dir) if report_dir is not None else self.knowledge_db.parent / "reports"
        self.workspace = Path(workspace) if workspace is not None else Path.cwd()
        if not isinstance(auto_build_products, bool):
            raise TypeError("auto_build_products must be a boolean")
        self.auto_build_products = auto_build_products
        self.improvement_db = Path(improvement_db) if improvement_db is not None else None
        self.philosophy_db = Path(philosophy_db) if philosophy_db is not None else self.workspace / "data/philosophy/muse.sqlite3"
        self.memory_db = Path(memory_db) if memory_db is not None else self.workspace / "data/memory/muse.sqlite3"
        self.conversation_db = Path(conversation_db) if conversation_db is not None else self.workspace / "data/conversations/muse.sqlite3"
        if feedback_experiment_runner is not None and not callable(feedback_experiment_runner):
            raise TypeError("feedback_experiment_runner must be a trusted callable")
        if feedback_experiment_reviewer is not None:
            from muse.review_gate import IndependentReviewGate
            if not isinstance(feedback_experiment_reviewer, IndependentReviewGate):
                raise TypeError("feedback_experiment_reviewer must be a trusted IndependentReviewGate")
        if feedback_reviewer_status is not None and not isinstance(feedback_reviewer_status, dict):
            raise TypeError("feedback_reviewer_status must be a dictionary")
        self.feedback_experiment_runner = feedback_experiment_runner
        self.feedback_experiment_reviewer = feedback_experiment_reviewer
        self.feedback_reviewer_scope = feedback_reviewer_scope
        self.feedback_reviewer_status = dict(feedback_reviewer_status or {"status": "not_configured"})
        self.synthesizer = synthesizer
        self.claim_reviewer = claim_reviewer
        if use_local_synthesis is not None and not isinstance(use_local_synthesis, bool):
            raise TypeError("use_local_synthesis must be a boolean")
        self.use_local_synthesis = ((search is None and reader is None)
                                   if use_local_synthesis is None else use_local_synthesis)
        self._custom_search = search is not None
        self.search = search or QuantumAwareSearchAdapter()
        if not isinstance(asset_download_enabled, bool):
            raise TypeError("asset_download_enabled must be a boolean")
        self.ego_browser = ego_browser or EgoBrowserAdapter(
            workspace=self.workspace, executable=os.environ.get("MUSE_EGO_BROWSER"),
        )
        browser_probe = getattr(self.ego_browser, "probe_runtime", None)
        self.browser_status = browser_probe() if callable(browser_probe) else self.ego_browser.doctor()
        browser_ready = self.browser_status.get("runtime_ready", self.browser_status.get("available"))
        self.browser_search_enabled = search is None and bool(browser_ready)
        self._custom_reader = reader is not None
        self.reader = reader or PublicSourceReader(timeout=8)
        if reader is None and browser_ready:
            self.reader = HybridSourceReader(
                self.reader, self.ego_browser, workspace=self.workspace,
                asset_download_enabled=asset_download_enabled,
            )
        self.asset_download_enabled = asset_download_enabled
        if commander_planner is not None:
            from muse.commander_planner import CommanderPlanner
            if not isinstance(commander_planner, CommanderPlanner) or commander_planner.strict_model is not True:
                raise TypeError("autonomous video approvals require an injected strict CommanderPlanner")
        self.commander_planner = commander_planner
        self.max_sources = max_sources
        self.max_workers = max_workers
        if not isinstance(resource_aware, bool):
            raise TypeError("resource_aware must be a boolean")
        self.resource_aware = resource_aware

    def _refresh_browser_capabilities(self) -> None:
        from muse.autonomous_research_lifecycle import refresh_browser_capabilities_impl
        refresh_browser_capabilities_impl(self, hybrid_reader_cls=HybridSourceReader)

    def _sync_initiative_feedback(self) -> dict[str, Any]:
        """Queue creator feedback into Research Wiki and the approval-gated improvement radar."""
        from muse.autonomous_research_lifecycle import sync_initiative_feedback_impl
        return sync_initiative_feedback_impl(self)

    def _start_feedback_proposal_research(self, topic: dict[str, Any]) -> dict[str, Any]:
        """Move a feedback proposal into research; never approve or implement it."""
        from muse.autonomous_research_lifecycle import start_feedback_proposal_research_impl
        return start_feedback_proposal_research_impl(self, topic)

    def _complete_feedback_proposal_research(
        self, topic: dict[str, Any], report: dict[str, Any],
    ) -> dict[str, Any]:
        """Attach unreviewed research sources and hand complete dossiers to a human."""
        return complete_feedback_proposal_research(
            self.improvement_db, self.knowledge_db, topic, report,
        )

    def _next_topic(self, *, preferred_key: str | None = None) -> dict[str, Any]:
        from muse.autonomous_research_topic_selector import select_next_research_topic
        return select_next_research_topic(self, preferred_key=preferred_key)
    _decode_model_json_object = staticmethod(decode_model_json_object)

    _validate_synthesis = staticmethod(validate_synthesis)

    def _build_inspiration_brief(self, topic: dict[str, Any]) -> dict[str, Any] | None:
        """Read bounded local creator context for inspiration only; never send it to web search."""
        from muse.autonomous_research_lifecycle import build_inspiration_brief_impl
        return build_inspiration_brief_impl(self, topic)

    _fallback_creator_synthesis = staticmethod(fallback_creator_synthesis)

    _extractive_source_synthesis = staticmethod(extractive_source_synthesis)

    _build_fact_citation_matrix = staticmethod(build_fact_citation_matrix)

    _verify_source_snapshots = staticmethod(verify_source_snapshots)

    _build_cross_source_discrepancy_candidates = staticmethod(build_cross_source_discrepancy_candidates)

    _build_counter_evidence_candidates = staticmethod(build_counter_evidence_candidates)

    def _persist_cross_source_discrepancy_candidates(
        self, candidates: list[dict[str, Any]], *, claim_id: str, topic_key: str,
        counter_evidence_candidates: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Persist unresolved discrepancy, counter-evidence and alternative ideas without verdict edges."""
        return persist_cross_source_discrepancy_candidates(
            self.knowledge_db,
            candidates,
            claim_id=claim_id,
            topic_key=topic_key,
            counter_evidence_candidates=counter_evidence_candidates,
        )
    def _synthesize_report(
        self, topic: dict[str, Any], sources: list[dict[str, Any]],
        inspiration_brief: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        from muse.autonomous_research_llm_ops import synthesize_research_report

        return synthesize_research_report(
            self,
            topic,
            sources,
            inspiration_brief,
            load_model_config_fn=load_muse_model_config,
            probe_loopback_fn=_probe_loopback_endpoint,
            lm_client_cls=LMStudioClient,
        )

    _validate_claim_review = staticmethod(validate_claim_review)

    def _review_claim(self, topic: dict[str, Any], claim: dict[str, Any],
                      sources: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str]:
        from muse.autonomous_research_llm_ops import review_research_claim

        return review_research_claim(
            self,
            topic,
            claim,
            sources,
            load_model_config_fn=load_muse_model_config,
            probe_loopback_fn=_probe_loopback_endpoint,
            lm_client_cls=LMStudioClient,
        )

    _source_lineage_mermaid = staticmethod(source_lineage_mermaid)

    def _persist_report(self, topic_key: str, report: dict[str, Any], generated_at: str) -> str:
        return persist_autonomous_research_report(
            self.report_dir,
            topic_key,
            report,
            generated_at,
            lineage_mermaid_fn=self._source_lineage_mermaid,
        )

    def _create_improvement_proposals(
        self, topic: dict[str, Any], report: dict[str, Any], report_path: str | None,
    ) -> list[str]:
        """Turn cited high-value research implications into unapproved proposals."""
        from muse.autonomous_research_llm_ops import create_research_improvement_proposals

        return create_research_improvement_proposals(
            self.improvement_db,
            topic,
            report,
            report_path,
            improvement_store_cls=ImprovementStore,
        )

    _persist_creator_inspired_hypotheses = persist_creator_inspired_hypotheses

    def _interrupted_cycle_checkpoint(self) -> tuple[str | None, str | None]:
        """Return the newest non-terminal cycle and its last topic checkpoint, if any."""
        from muse.autonomous_research_lifecycle import interrupted_cycle_checkpoint_impl
        return interrupted_cycle_checkpoint_impl(self)

    def run_once(self, *, stop_event: Any | None = None, preferred_topic_key: str | None = None) -> dict[str, Any]:
        if current_model_call_context() is not None:
            return self._run_once_scoped(stop_event=stop_event, preferred_topic_key=preferred_topic_key)
        with model_call_scope(self.progress_db, task_id=None, agent_id=None, project_id="muse"):
            return self._run_once_scoped(stop_event=stop_event, preferred_topic_key=preferred_topic_key)

    def _run_once_scoped(self, *, stop_event: Any | None = None, preferred_topic_key: str | None = None) -> dict[str, Any]:
        from muse.autonomous_research_lifecycle import run_once_scoped_impl
        return run_once_scoped_impl(
            self,
            stop_event=stop_event,
            preferred_topic_key=preferred_topic_key,
            new_cycle_id_fn=new_evolution_cycle_id,
            record_cycle_event_fn=record_evolution_cycle_event,
        )

    def _run_once_with_cycle(
        self, *, cycle_id: str, stop_event: Any | None = None,
        resume_topic_key: str | None = None,
    ) -> dict[str, Any]:
        from muse.autonomous_research_cycle import run_once_with_cycle_impl

        return run_once_with_cycle_impl(
            self,
            cycle_id=cycle_id,
            stop_event=stop_event,
            resume_topic_key=resume_topic_key,
        )
