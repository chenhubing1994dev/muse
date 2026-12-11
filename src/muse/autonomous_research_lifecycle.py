"""Cycle lifecycle, feedback sync, and inspiration brief helpers for AutonomousResearchEngine."""
from __future__ import annotations

import re
import sqlite3
from contextlib import ExitStack
from typing import Any, Callable

from muse.conversations import ConversationStore
from muse.improvement import ImprovementStore
from muse.inspiration_evolution import InspirationEngine
from muse.memory import MemoryStore
from muse.progress import ProgressEventStore
from muse.research_knowledge import ResearchKnowledgeStore


def refresh_browser_capabilities_impl(engine: Any, *, hybrid_reader_cls: Any) -> None:
    try:
        browser_probe = getattr(engine.ego_browser, "probe_runtime", None)
        engine.browser_status = browser_probe() if callable(browser_probe) else engine.ego_browser.doctor()
    except Exception as exc:
        engine.browser_status = {"status": "error", "available": False, "runtime_ready": False,
                                 "error": type(exc).__name__}
    browser_ready = engine.browser_status.get("runtime_ready", engine.browser_status.get("available"))
    engine.browser_search_enabled = not engine._custom_search and bool(browser_ready)
    if not engine._custom_reader and browser_ready and not isinstance(engine.reader, hybrid_reader_cls):
        engine.reader = hybrid_reader_cls(
            engine.reader, engine.ego_browser, workspace=engine.workspace,
            asset_download_enabled=engine.asset_download_enabled,
        )


def sync_initiative_feedback_impl(engine: Any) -> dict[str, Any]:
    """Queue creator feedback into Research Wiki and the approval-gated improvement radar."""
    if engine.improvement_db is None:
        return {"status": "not_configured", "created": 0, "existing": 0}
    try:
        from muse.initiative_feedback_bridge import sync_initiative_feedback
        return sync_initiative_feedback(engine.workspace, engine.improvement_db)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, RuntimeError) as exc:
        return {"status": "failed", "created": 0, "existing": 0,
                "error_type": type(exc).__name__}


def start_feedback_proposal_research_impl(engine: Any, topic: dict[str, Any]) -> dict[str, Any]:
    """Move a feedback proposal into research; never approve or implement it."""
    proposal_id = topic.get("improvement_proposal_id")
    if not proposal_id or engine.improvement_db is None:
        return {"status": "not_applicable"}
    try:
        with ImprovementStore(engine.improvement_db) as improvements:
            proposal = improvements.get(proposal_id)
            if proposal is None:
                return {"status": "proposal_missing"}
            if proposal["status"] == "proposed":
                updated = improvements.transition(
                    proposal_id, "researching", actor="muse-autonomous-research",
                    note="bounded support/counter research cycle started",
                )
                return {"status": "researching", "proposal_status": updated["status"]}
            if proposal["status"] == "researching":
                return {"status": "researching", "proposal_status": "researching", "resumed": True}
            return {"status": "not_researchable", "proposal_status": proposal["status"]}
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as exc:
        return {"status": "failed", "error_type": type(exc).__name__}


def build_inspiration_brief_impl(engine: Any, topic: dict[str, Any]) -> dict[str, Any] | None:
    """Read bounded local creator context for inspiration only; never send it to web search."""
    if not engine.memory_db.is_file() and not engine.conversation_db.is_file():
        if not engine.knowledge_db.is_file():
            return None
    with ExitStack() as stack:
        memory = stack.enter_context(MemoryStore(engine.memory_db))
        conversations = (
            stack.enter_context(ConversationStore(engine.conversation_db))
            if engine.conversation_db.is_file() else None
        )
        research_knowledge = (
            stack.enter_context(ResearchKnowledgeStore(engine.knowledge_db))
            if engine.knowledge_db.is_file() else None
        )
        return InspirationEngine(
            memory, conversations=conversations,
            research_knowledge=research_knowledge,
        ).build_brief(
            topic["question"], project=None, memory_limit=8,
            creator_intent=topic["question"],
            evolution_cycle_id=topic.get("evolution_cycle_id"),
        )


def interrupted_cycle_checkpoint_impl(engine: Any) -> tuple[str | None, str | None]:
    """Return the newest non-terminal cycle and its last topic checkpoint, if any."""
    with ProgressEventStore(engine.progress_db) as progress:
        events = progress.list_events(category="evolution", limit=200)
    latest_by_cycle: dict[str, dict[str, Any]] = {}
    topic_by_cycle: dict[str, str] = {}
    for event in events:
        cycle_id = event.get("subject_id")
        if not isinstance(cycle_id, str) or not re.fullmatch(r"cycle_[0-9a-f]{32}", cycle_id):
            continue
        latest_by_cycle.setdefault(cycle_id, event)
        summary = event.get("summary", "")
        if cycle_id not in topic_by_cycle and isinstance(summary, str) and summary.startswith("topic_key:"):
            topic_key = summary[len("topic_key:"):]
            if 1 <= len(topic_key) <= 400:
                topic_by_cycle[cycle_id] = topic_key
    for event in events:
        cycle_id = event.get("subject_id")
        if not isinstance(cycle_id, str) or latest_by_cycle.get(cycle_id, {}).get("id") != event.get("id"):
            continue
        if event.get("event") in {"started", "progress", "interrupted"}:
            return cycle_id, topic_by_cycle.get(cycle_id)
    return None, None


def run_once_scoped_impl(
    engine: Any,
    *,
    stop_event: Any | None = None,
    preferred_topic_key: str | None = None,
    new_cycle_id_fn: Callable[[], str],
    record_cycle_event_fn: Callable[..., Any],
) -> dict[str, Any]:
    cycle_id, resume_topic_key = engine._interrupted_cycle_checkpoint()
    resumed = cycle_id is not None
    if cycle_id is None:
        cycle_id = new_cycle_id_fn()
    target_topic_key = preferred_topic_key or resume_topic_key
    record_cycle_event_fn(
        engine.progress_db, cycle_id, "progress" if resumed else "started",
        summary="Resuming interrupted autonomous research cycle" if resumed else "Autonomous research cycle started",
    )
    try:
        result = engine._run_once_with_cycle(
            cycle_id=cycle_id, stop_event=stop_event, resume_topic_key=target_topic_key,
        )
    except Exception as exc:
        record_cycle_event_fn(
            engine.progress_db, cycle_id, "failed",
            summary=f"Autonomous research cycle raised {type(exc).__name__}",
            error_code="research.unexpected_error",
        )
        raise
    status = result.get("status")
    if status == "cancelled":
        event, summary, error_code = "cancelled", "Autonomous research cycle cancelled", None
    elif status == "interrupted":
        event, summary, error_code = "interrupted", "Autonomous research cycle interrupted and resumable", None
    elif status == "completed":
        event, summary, error_code = "completed", "Autonomous research cycle completed", None
    else:
        event, summary, error_code = (
            "failed", "Autonomous research cycle did not produce readable sources",
            "research.no_readable_sources" if status == "no_readable_sources" else "research.cycle_incomplete",
        )
    record_cycle_event_fn(
        engine.progress_db, cycle_id, event, summary=summary, error_code=error_code,
    )

    result["evolution_cycle_id"] = cycle_id
    return result
