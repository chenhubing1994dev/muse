"""Phase 1 tests for Muse Genesis Evolution X minimal governed evolution loop."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from muse.dual_track_memory import DualTrackMemory
from muse.evolution_journal import EvolutionJournal
from muse.genesis_evolution_loop import (
    EvolutionSignal,
    ExperienceRecord,
    GenesisEvolutionLoop,
    IndependentReviewerSpec,
    run_mechanical_rule_checks,
)
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.task_queue import TaskQueue


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_sample_workspace(tmp_path: Path) -> tuple[Path, Path]:
    ws = tmp_path / "ws"
    (ws / "src" / "muse").mkdir(parents=True)
    target = ws / "src" / "muse" / "sample_module.py"
    target.write_text(
        '"""Sample module with invalid escape \\k."""\n\n'
        "def compute(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )
    return ws, target


def _make_signal() -> EvolutionSignal:
    return EvolutionSignal(
        signal_id="sig-deprecation-001",
        source="pytest_warning",
        observed_at="2026-12-10T01:00:00Z",
        evidence="DeprecationWarning: invalid escape sequence '\\k' in src/muse/sample_module.py:1",
        confidence=0.98,
        impact_scope="src/muse/sample_module.py",
        title="Fix invalid escape sequence warning in sample_module",
        problem="Unescaped \\k in docstring emits DeprecationWarning under Python 3.11+.",
        hypothesis="Escaping \\\\k eliminates the warning with zero behavior regression.",
        reproduction_command="python -W error::DeprecationWarning -c 'import sample_module'",
    )


def _make_experience(outcome_reason: str = "verified zero warnings and passing tests") -> ExperienceRecord:
    return ExperienceRecord(
        goal="Eliminate DeprecationWarning in sample_module",
        technique="Minimal docstring escape patch through governed evolution loop",
        outcome_reason=outcome_reason,
        solution="Escaped \\k to \\\\k in module docstring",
        test_evidence="baseline tests_run=2, candidate tests_run=2, failures=0, warnings=0",
        performance_delta="warning_count: 1 -> 0; latency unchanged",
        remaining_issues=("Check other modules for invalid escape sequences",),
        reusable_lessons=("Keep patches minimal and verify with -W error::DeprecationWarning",),
        next_step_recommendation="Scan remaining video engine modules for escape warnings",
        epistemic_label="experiment_result",
    )


def _passing_runner(
    *, phase: str, fingerprints: dict[str, str], task_id: str
) -> dict[str, Any]:
    return {
        "tests_run": 2,
        "failures": 0,
        "errors": 0,
        "passed": True,
        "phase": phase,
        "fingerprints": fingerprints,
        "task_id": task_id,
    }


def _approving_reviewer() -> IndependentReviewerSpec:
    return IndependentReviewerSpec(
        reviewer_id="reviewer:independent-audit",
        context_id="ctx:reviewer:isolated-audit-1",
        call=lambda _prompt: json.dumps({
            "approved": True,
            "summary": "Minimal docstring escape fix verified in isolated context.",
            "findings": [],
        }),
    )


def _issue_human_token(
    loop: GenesisEvolutionLoop,
    ticket: dict[str, Any],
    *,
    issuer: str = "user:owner",
    source: str = "human_cli",
    confirmation: str = "APPROVE",
    payload_hash: str | None = None,
) -> str:
    with TaskQueue(loop.task_db) as q:
        return q.issue_approval_credential(
            ticket["ticket_id"],
            issuer=issuer,
            source=source,
            confirmation=confirmation,
            ttl_seconds=300,
            payload_hash=payload_hash if payload_hash is not None else ticket["approval_payload_hash"],
        )


def test_full_governed_evolution_loop_end_to_end(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")

    ingested = loop.ingest_signal(_make_signal())
    assert ingested["status"] == "researching"

    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": '"""Sample module with invalid escape \\k."""',
            "new_text": '"""Sample module with invalid escape \\\\k."""',
        }
    ]
    ticket = loop.prepare_change_ticket(
        proposal_id=ingested["proposal_id"],
        patches=patches,
        cycle_id="gx-cycle-happy-1",
    )
    assert ticket["status"] == "waiting_approval"

    token = _issue_human_token(loop, ticket)
    result = loop.execute_and_promote(
        ticket_id=ticket["ticket_id"],
        approval_credential=token,
        run_tests=_passing_runner,
        independent_reviewer=_approving_reviewer(),
        experience=_make_experience(),
        next_round_signal={
            "title": "Audit remaining video modules for escape warnings",
            "reason": "Prevent future Python 3.12+ SyntaxWarning regressions",
            "evidence": "pytest --collect-only showed warnings in sibling modules",
        },
    )

    assert result["succeeded"] is True
    assert result["status"] == "implemented"
    assert result["approver"] == "user:owner"
    assert result["reviewer_id"] == "reviewer:independent-audit"
    assert result["rule_check"]["review_mode"] == "rule_check"
    assert result["rule_check"]["sufficient_for_promotion"] is False
    assert result["rule_check"]["passed"] is True

    # Source file promoted
    assert "\\\\k" in target.read_text(encoding="utf-8")

    # ImprovementStore transitioned to implemented
    with ImprovementStore(loop.improvement_db) as imp:
        prop = imp.get(ingested["proposal_id"])
        assert prop is not None
        assert prop["status"] == "implemented"

    # PhilosophyStore received experience
    with PhilosophyStore(loop.philosophy_db) as phil:
        summary = phil.summary()
        assert summary["experiences"] >= 1

    # DualTrackMemory wrote ONLY to Agent Track (User Track untouched!)
    with DualTrackMemory(loop.memory_db) as dtm:
        agent_items = dtm.store.list_memories(track="agent", limit=10)
        user_items = dtm.store.list_memories(track="user", limit=10)
        assert len(agent_items) == 1
        assert len(user_items) == 0
        assert dtm.contamination_audit()["clean"] is True

    # ResearchKnowledgeStore recorded signal + outcome decision
    with ResearchKnowledgeStore(loop.knowledge_db) as ks:
        node = ks.get_node(result["experience"]["knowledge_node_id"])
        assert node is not None
        assert node["node_type"] == "decision"
        assert node["metadata"]["epistemic_label"] == "experiment_result"

    # Next-round ticket created in waiting_approval
    assert result["next_ticket"] is not None
    assert result["next_ticket"]["status"] == "waiting_approval"


def test_negative_1_self_approval_and_boolean_bypass_rejected(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    loop = GenesisEvolutionLoop(
        ws, state_root=tmp_path / "state", implementer_id="user:same-actor"
    )
    ingested = loop.ingest_signal(_make_signal())
    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 2",
        }
    ]
    ticket = loop.prepare_change_ticket(proposal_id=ingested["proposal_id"], patches=patches)

    # Boolean approved=True bypass MUST be rejected
    with pytest.raises(PermissionError, match="boolean approved=True is rejected"):
        loop.execute_and_promote(
            ticket_id=ticket["ticket_id"],
            approval_credential=True,
            run_tests=_passing_runner,
            independent_reviewer=_approving_reviewer(),
            experience=_make_experience(),
        )

    # Non-human issuer (builder:...) MUST be rejected at credential issuance
    with pytest.raises(PermissionError, match="explicit human identity"):
        _issue_human_token(loop, ticket, issuer="builder:genesis-x")

    # Same identity as implementer MUST be rejected even with user: prefix
    patches2 = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 3",
        }
    ]
    ticket2 = loop.prepare_change_ticket(
        proposal_id=ingested["proposal_id"],
        patches=patches2,
        cycle_id="gx-self-approve-2",
    )
    self_token = _issue_human_token(loop, ticket2, issuer="user:same-actor")
    with pytest.raises(PermissionError, match="cannot self-approve"):
        loop.execute_and_promote(
            ticket_id=ticket2["ticket_id"],
            approval_credential=self_token,
            run_tests=_passing_runner,
            independent_reviewer=_approving_reviewer(),
            experience=_make_experience(),
        )


def test_negative_2_approval_invalidated_after_diff_change(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")
    ingested = loop.ingest_signal(_make_signal())
    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 2",
        }
    ]
    ticket = loop.prepare_change_ticket(proposal_id=ingested["proposal_id"], patches=patches)
    token = _issue_human_token(loop, ticket)

    # Modify the target file on disk AFTER approval was issued
    target.write_text(target.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")

    with pytest.raises((ValueError, PermissionError)):
        loop.execute_and_promote(
            ticket_id=ticket["ticket_id"],
            approval_credential=token,
            run_tests=_passing_runner,
            independent_reviewer=_approving_reviewer(),
            experience=_make_experience(),
        )


def test_negative_3_missing_or_non_independent_review_blocks_promotion(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")
    ingested = loop.ingest_signal(_make_signal())
    original_content = target.read_text(encoding="utf-8")
    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 2",
        }
    ]
    ticket = loop.prepare_change_ticket(proposal_id=ingested["proposal_id"], patches=patches)
    token = _issue_human_token(loop, ticket)

    # Rule-check alone (independent_reviewer=None) MUST NOT promote
    blocked = loop.execute_and_promote(
        ticket_id=ticket["ticket_id"],
        approval_credential=token,
        run_tests=_passing_runner,
        independent_reviewer=None,
        experience=_make_experience(),
    )
    assert blocked["status"] == "waiting_independent_review"
    assert blocked["review_mode"] == "rule_check_only"
    assert target.read_text(encoding="utf-8") == original_content

    # Same reviewer_id as implementer MUST be rejected
    same_id_reviewer = IndependentReviewerSpec(
        reviewer_id=loop.implementer_id,
        context_id="ctx:other",
        call=lambda _p: {"approved": True, "summary": "self"},
    )
    with pytest.raises(PermissionError, match="cannot review its own change"):
        loop.execute_and_promote(
            ticket_id=ticket["ticket_id"],
            approval_credential=token,
            run_tests=_passing_runner,
            independent_reviewer=same_id_reviewer,
            experience=_make_experience(),
        )

    # Same execution context as implementer MUST be rejected
    same_ctx_reviewer = IndependentReviewerSpec(
        reviewer_id="reviewer:other",
        context_id=loop.implementer_context_id,
        call=lambda _p: {"approved": True, "summary": "same ctx"},
    )
    with pytest.raises(PermissionError, match="distinct execution context"):
        loop.execute_and_promote(
            ticket_id=ticket["ticket_id"],
            approval_credential=token,
            run_tests=_passing_runner,
            independent_reviewer=same_ctx_reviewer,
            experience=_make_experience(),
        )

    # Mechanical rule checks explicitly advertise sufficient_for_promotion=False
    rc = run_mechanical_rule_checks(
        patches=patches,
        baseline_metrics={"tests_run": 2, "failures": 0, "errors": 0},
        candidate_metrics={"tests_run": 2, "failures": 0, "errors": 0},
        baseline_fingerprint="aaa",
        candidate_fingerprint="bbb",
    )
    assert rc["review_mode"] == "rule_check"
    assert rc["sufficient_for_promotion"] is False


def test_negative_4_candidate_test_failure_rolls_back_and_persists_failure(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    original_content = target.read_text(encoding="utf-8")
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")
    ingested = loop.ingest_signal(_make_signal())
    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 999",
        }
    ]
    ticket = loop.prepare_change_ticket(proposal_id=ingested["proposal_id"], patches=patches)
    token = _issue_human_token(loop, ticket)

    def _failing_candidate_runner(
        *, phase: str, fingerprints: dict[str, str], task_id: str
    ) -> dict[str, Any]:
        if phase == "candidate":
            return {"tests_run": 2, "failures": 1, "errors": 0, "passed": False}
        return {"tests_run": 2, "failures": 0, "errors": 0, "passed": True}

    result = loop.execute_and_promote(
        ticket_id=ticket["ticket_id"],
        approval_credential=token,
        run_tests=_failing_candidate_runner,
        independent_reviewer=_approving_reviewer(),
        experience=_make_experience(outcome_reason="candidate regression detected by unit test"),
    )

    assert result["succeeded"] is False
    assert result["status"] != "implemented"
    # Source file restored to original
    assert target.read_text(encoding="utf-8") == original_content

    # Failure experience recorded in Philosophy, Agent Memory (not User), and Knowledge
    with PhilosophyStore(loop.philosophy_db) as phil:
        summary = phil.summary()
        assert summary["experiences"] == 1
    with DualTrackMemory(loop.memory_db) as dtm:
        assert len(dtm.store.list_memories(track="agent", limit=10)) == 1
        assert len(dtm.store.list_memories(track="user", limit=10)) == 0
        assert dtm.contamination_audit()["clean"] is True
    with ResearchKnowledgeStore(loop.knowledge_db) as ks:
        node = ks.get_node(result["experience"]["knowledge_node_id"])
        assert node is not None
        assert node["node_type"] == "failure"


def test_negative_5_rollback_stops_on_concurrent_edit_conflict(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")
    ingested = loop.ingest_signal(_make_signal())
    patches = [
        {
            "path": "src/muse/sample_module.py",
            "expected_sha256": _sha256_file(target),
            "old_text": "return x + 1",
            "new_text": "return x + 2",
        }
    ]
    ticket = loop.prepare_change_ticket(proposal_id=ingested["proposal_id"], patches=patches)
    token = _issue_human_token(loop, ticket)

    concurrent_marker = "# concurrent human edit during test run\n"

    def _concurrent_edit_runner(
        *, phase: str, fingerprints: dict[str, str], task_id: str
    ) -> dict[str, Any]:
        if phase == "candidate":
            # Simulate a human editing the source file while candidate tests run, then test fails
            target.write_text(target.read_text(encoding="utf-8") + concurrent_marker, encoding="utf-8")
            return {"tests_run": 2, "failures": 1, "errors": 0, "passed": False}
        return {"tests_run": 2, "failures": 0, "errors": 0, "passed": True}

    result = loop.execute_and_promote(
        ticket_id=ticket["ticket_id"],
        approval_credential=token,
        run_tests=_concurrent_edit_runner,
        independent_reviewer=_approving_reviewer(),
        experience=_make_experience(outcome_reason="concurrent edit detected"),
    )

    assert result["succeeded"] is False
    # Concurrent human edit MUST NOT be silently overwritten!
    assert concurrent_marker in target.read_text(encoding="utf-8")


def test_negative_6_crash_recovery_restores_incomplete_transaction(tmp_path: Path) -> None:
    ws, target = _make_sample_workspace(tmp_path)
    original_bytes = target.read_bytes()
    original_sha = _sha256_file(target)
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")

    # Simulate an incomplete transaction crashed after modifying the target file
    mutated_text = target.read_text(encoding="utf-8").replace("return x + 1", "return x + 42")
    target.write_text(mutated_text, encoding="utf-8")
    mutated_sha = _sha256_file(target)

    journal = EvolutionJournal(loop.journal_db)
    journal.begin(
        task_id="task-crash-test",
        proposal_id="prop-crash-test",
        files=[
            {
                "relative_path": "src/muse/sample_module.py",
                "original_bytes": original_bytes,
                "original_sha256": original_sha,
                "candidate_sha256": mutated_sha,
            }
        ],
    )

    recovered = loop.recover_incomplete_transactions()
    assert len(recovered) == 1
    assert recovered[0]["status"] == "rolled_back"
    assert target.read_bytes() == original_bytes


def test_protected_surface_and_invalid_signal_rejected(tmp_path: Path) -> None:
    ws, _ = _make_sample_workspace(tmp_path)
    protected = ws / "src" / "muse" / "review_gate.py"
    protected.write_text("# protected\n", encoding="utf-8")
    loop = GenesisEvolutionLoop(ws, state_root=tmp_path / "state")

    # LLM opinion signal rejected
    bad_sig = EvolutionSignal(
        signal_id="sig-bad",
        source="llm_opinion",
        observed_at="2026-12-10T01:00:00Z",
        evidence="I think this might be nicer",
        confidence=0.5,
        impact_scope="src/muse/sample_module.py",
        title="Refactor",
        problem="Looks messy",
        hypothesis="Rewrite it",
        reproduction_command="none",
    )
    with pytest.raises(ValueError, match="not LLM opinion"):
        loop.ingest_signal(bad_sig)

    # Protected surface patch rejected before Ticket creation
    ingested = loop.ingest_signal(_make_signal())
    with pytest.raises(PermissionError):
        loop.prepare_change_ticket(
            proposal_id=ingested["proposal_id"],
            patches=[
                {
                    "path": "src/muse/review_gate.py",
                    "expected_sha256": _sha256_file(protected),
                    "old_text": "# protected",
                    "new_text": "# bypassed",
                }
            ],
        )
