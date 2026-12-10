"""Muse Genesis Evolution X — Minimal Governed Evolution Loop (Phase 1).

Composes existing authoritative Muse primitives into one traceable, reversible,
approval-gated loop without creating a second Commander, TaskQueue,
ImprovementStore, MemoryStore, or ResearchKnowledgeStore:

  Real Signal -> ImprovementStore proposal -> TaskQueue Ticket (waiting_approval)
  -> Human Approval Credential (HMAC + diff/payload hash bound)
  -> ApprovedCodeChangeExecutor + EvolutionJournal + ExperimentBridge
  -> Rule Check + Independent Review (distinct identity & context; never rule-only)
  -> ImprovementStore.validate_and_promote()
  -> PhilosophyStore + DualTrackMemory(Agent Track) + ResearchKnowledgeStore
  -> Next-Round Ticket (waiting_approval)
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.dual_track_memory import DualTrackMemory
from muse.evolution_executor import (
    ApprovedCodeChangeExecutor,
    TestRunner,
)
from muse.evolution_guard import enforce_protected_surfaces
from muse.experiment_bridge import ExperimentBridge
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.review_gate import IndependentReviewGate, ReviewerCall, ReviewStore
from muse.task_queue import TaskQueue

HUMAN_APPROVER_PREFIXES = ("user:", "human:")
VALID_EPISTEMIC_LABELS = frozenset({
    "verified_fact",
    "experiment_result",
    "user_feedback",
    "experience_summary",
    "hypothesis",
    "inspiration",
})
DISALLOWED_SIGNAL_SOURCES = frozenset({"llm_opinion", "unverified_guess", "speculation"})


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_patch_digests(
    workspace: str | Path, patches: Sequence[dict[str, Any]]
) -> dict[str, Any]:
    """Compute deterministic diff_sha256 and candidate_fingerprint for a patch set."""
    root = Path(workspace).resolve(strict=True)
    if not patches:
        raise ValueError("patches must contain at least one patch")
    diff_parts: list[bytes] = []
    candidate_map: dict[str, str] = {}
    original_map: dict[str, str] = {}
    for patch in patches:
        rel = str(patch.get("path") or "").replace("\\", "/").strip()
        if not rel:
            raise ValueError("patch path is required")
        target = (root / rel).resolve(strict=True)
        if root not in target.parents or not target.is_file():
            raise ValueError(f"patch target must stay inside workspace: {rel}")
        raw = target.read_bytes()
        orig_sha = _sha256_bytes(raw)
        if patch.get("expected_sha256") != orig_sha:
            raise ValueError(f"expected_sha256 mismatch for {rel}")
        text = raw.decode("utf-8")
        old_text = str(patch.get("old_text") or "")
        new_text = str(patch.get("new_text") or "")
        if not old_text or text.count(old_text) != 1:
            raise ValueError(f"old_text must match exactly once in {rel}")
        candidate_bytes = text.replace(old_text, new_text, 1).encode("utf-8")
        cand_sha = _sha256_bytes(candidate_bytes)
        original_map[rel] = orig_sha
        candidate_map[rel] = cand_sha
        diff_parts.append(
            _canonical_json_bytes({
                "path": rel,
                "original_sha256": orig_sha,
                "candidate_sha256": cand_sha,
                "old_sha256": _sha256_bytes(old_text.encode("utf-8")),
                "new_sha256": _sha256_bytes(new_text.encode("utf-8")),
            })
        )
    diff_sha256 = _sha256_bytes(b"\n".join(diff_parts))
    candidate_fingerprint = _sha256_bytes(_canonical_json_bytes(candidate_map))
    return {
        "diff_sha256": diff_sha256,
        "candidate_fingerprint": candidate_fingerprint,
        "original_fingerprints": original_map,
        "candidate_fingerprints": candidate_map,
    }


def compute_approval_payload_hash(
    *,
    proposal_id: str,
    patches: Sequence[dict[str, Any]],
    diff_sha256: str,
    candidate_fingerprint: str,
    scope: str = "isolated_worktree_code_change",
    allowed_actions: Sequence[str] = ("apply_patch", "run_tests", "validate_and_promote"),
) -> str:
    """Bind proposal, exact patch set, diff hash, candidate fingerprint, scope and actions."""
    canonical = _canonical_json_bytes({
        "schema": "muse.genesis_x.approval_binding.v1",
        "proposal_id": proposal_id,
        "patches": list(patches),
        "diff_sha256": diff_sha256,
        "candidate_fingerprint": candidate_fingerprint,
        "scope": scope,
        "allowed_actions": list(allowed_actions),
    })
    return _sha256_bytes(canonical)


@dataclass(frozen=True)
class EvolutionSignal:
    """A real, evidence-backed signal entering the evolution loop."""

    signal_id: str
    source: str
    observed_at: str
    evidence: str
    confidence: float
    impact_scope: str
    title: str
    problem: str
    hypothesis: str
    reproduction_command: str
    priority: int = 75
    source_url: str = "https://muse.local/genesis-x/signal"

    def validate(self) -> None:
        if not self.signal_id.strip():
            raise ValueError("signal_id is required")
        if not self.source.strip() or self.source.strip().casefold() in DISALLOWED_SIGNAL_SOURCES:
            raise ValueError("signal source must be a real observed source, not LLM opinion")
        if not self.evidence.strip():
            raise ValueError("real evidence is required for an evolution signal")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError("confidence must be in [0.0, 1.0]")
        if not self.impact_scope.strip() or not self.title.strip() or not self.problem.strip():
            raise ValueError("impact_scope, title, and problem are required")
        if not self.hypothesis.strip() or not self.reproduction_command.strip():
            raise ValueError("hypothesis and reproduction_command are required")


@dataclass(frozen=True)
class IndependentReviewerSpec:
    """Explicit independent reviewer binding (distinct identity and execution context)."""

    reviewer_id: str
    context_id: str
    call: ReviewerCall
    review_mode: str = "independent_review"

    def validate_against(self, *, implementer_id: str, implementer_context_id: str) -> None:
        if self.review_mode != "independent_review":
            raise PermissionError(
                f"promotion requires review_mode='independent_review' (got {self.review_mode!r})"
            )
        if not self.reviewer_id.strip():
            raise ValueError("reviewer_id is required")
        if self.reviewer_id.strip() == implementer_id.strip():
            raise PermissionError("builder/implementer cannot review its own change")
        if not self.context_id.strip():
            raise ValueError("reviewer context_id is required")
        if self.context_id.strip() == implementer_context_id.strip():
            raise PermissionError("independent reviewer must run in a distinct execution context")
        if not callable(self.call):
            raise TypeError("independent reviewer call must be callable")


@dataclass(frozen=True)
class ExperienceRecord:
    """Structured experience payload persisted to Philosophy/Memory/Knowledge stores."""

    goal: str
    technique: str
    outcome_reason: str
    solution: str
    test_evidence: str
    performance_delta: str
    remaining_issues: tuple[str, ...] = ()
    reusable_lessons: tuple[str, ...] = ()
    next_step_recommendation: str = ""
    epistemic_label: str = "experiment_result"
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if self.epistemic_label not in VALID_EPISTEMIC_LABELS:
            raise ValueError(f"unsupported epistemic_label: {self.epistemic_label!r}")
        for attr in ("goal", "technique", "outcome_reason", "solution", "test_evidence"):
            if not str(getattr(self, attr)).strip():
                raise ValueError(f"{attr} is required in ExperienceRecord")


def run_mechanical_rule_checks(
    *,
    patches: Sequence[dict[str, Any]],
    baseline_metrics: dict[str, Any],
    candidate_metrics: dict[str, Any],
    baseline_fingerprint: str,
    candidate_fingerprint: str,
) -> dict[str, Any]:
    """Deterministic rule checks — explicitly NOT an independent review."""
    findings: list[dict[str, str]] = []
    try:
        enforce_protected_surfaces(patches)
    except Exception as exc:
        findings.append({"severity": "critical", "title": "protected_surface", "detail": str(exc)})

    base_run = int(baseline_metrics.get("tests_run", 0) or 0)
    cand_run = int(candidate_metrics.get("tests_run", 0) or 0)
    cand_fail = int(candidate_metrics.get("failures", 1) or 0)
    cand_err = int(candidate_metrics.get("errors", 1) or 0)

    if cand_run < base_run or base_run < 1:
        findings.append({
            "severity": "high",
            "title": "test_count_regression",
            "detail": f"candidate tests_run={cand_run} < baseline tests_run={base_run}",
        })
    if cand_fail != 0 or cand_err != 0:
        findings.append({
            "severity": "critical",
            "title": "candidate_test_failure",
            "detail": f"failures={cand_fail}, errors={cand_err}",
        })
    if baseline_fingerprint == candidate_fingerprint:
        findings.append({
            "severity": "high",
            "title": "no_code_change",
            "detail": "candidate fingerprint equals baseline fingerprint",
        })

    return {
        "review_mode": "rule_check",
        "sufficient_for_promotion": False,
        "passed": len(findings) == 0,
        "findings": findings,
    }


class GenesisEvolutionLoop:
    """Thin Phase 1 orchestrator wiring existing Muse stores into one closed loop."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        state_root: str | Path,
        implementer_id: str = "builder:genesis-x",
        implementer_context_id: str = "ctx:builder:genesis-x",
    ) -> None:
        self.workspace = Path(workspace).resolve(strict=True)
        self.state_root = Path(state_root).resolve()
        self.state_root.mkdir(parents=True, exist_ok=True)
        self.implementer_id = implementer_id.strip()
        self.implementer_context_id = implementer_context_id.strip()

        self.task_db = self.state_root / "tasks.sqlite3"
        self.improvement_db = self.state_root / "improvements.sqlite3"
        self.knowledge_db = self.state_root / "knowledge.sqlite3"
        self.review_db = self.state_root / "reviews.sqlite3"
        self.philosophy_db = self.state_root / "philosophy.sqlite3"
        self.memory_db = self.state_root / "memory.sqlite3"
        self.journal_db = self.state_root / "evolution_journal.sqlite3"
        self.progress_db = self.state_root / "progress.sqlite3"

    def ingest_signal(self, signal: EvolutionSignal) -> dict[str, Any]:
        """Convert one real observed signal into an ImprovementStore proposal + knowledge node."""
        signal.validate()
        with ImprovementStore(self.improvement_db) as imp, ResearchKnowledgeStore(self.knowledge_db) as knowledge:
            proposal = imp.create_proposal(
                title=signal.title,
                problem=signal.problem,
                hypothesis=signal.hypothesis,
                priority=signal.priority,
                metadata={
                    "signal_id": signal.signal_id,
                    "source": signal.source,
                    "observed_at": signal.observed_at,
                    "evidence": signal.evidence[:1000],
                    "confidence": float(signal.confidence),
                    "impact_scope": signal.impact_scope,
                    "reproduction_command": signal.reproduction_command,
                    "epistemic_label": "verified_fact",
                },
            )
            proposal_id = proposal["id"]
            imp.transition(
                proposal_id,
                "researching",
                actor=self.implementer_id,
                note=f"ingested real signal {signal.signal_id}",
            )
            src = imp.add_source(
                proposal_id,
                title=f"Observed Signal: {signal.signal_id} ({signal.source})",
                url=signal.source_url,
                license_status="not_applicable",
                security_status="reviewed",
                notes=f"repro={signal.reproduction_command}; evidence={signal.evidence[:300]}",
            )
            signal_node = knowledge.upsert_node(
                "failure",
                signal.title,
                summary=signal.evidence[:500],
                external_ref=f"genesis-signal:{signal.signal_id}",
                status="active",
                metadata={
                    "signal_id": signal.signal_id,
                    "source": signal.source,
                    "observed_at": signal.observed_at,
                    "confidence": float(signal.confidence),
                    "impact_scope": signal.impact_scope,
                    "proposal_id": proposal_id,
                    "epistemic_label": "verified_fact",
                },
            )
        return {
            "proposal_id": proposal_id,
            "source_id": src["id"],
            "signal_node_id": signal_node["id"],
            "status": "researching",
        }

    def prepare_change_ticket(
        self,
        *,
        proposal_id: str,
        patches: list[dict[str, Any]],
        cycle_id: str | None = None,
        scope: str = "isolated_worktree_code_change",
        allowed_actions: Sequence[str] = ("apply_patch", "run_tests", "validate_and_promote"),
    ) -> dict[str, Any]:
        """Validate patches against protected surfaces and enqueue a waiting_approval Ticket.

        Never self-approves or issues credentials; returns exact hashes for human approval.
        """
        enforce_protected_surfaces(patches)
        digests = compute_patch_digests(self.workspace, patches)
        payload_hash = compute_approval_payload_hash(
            proposal_id=proposal_id,
            patches=patches,
            diff_sha256=digests["diff_sha256"],
            candidate_fingerprint=digests["candidate_fingerprint"],
            scope=scope,
            allowed_actions=allowed_actions,
        )
        cycle = cycle_id or f"gx-cycle-{uuid.uuid4().hex[:12]}"
        ticket_payload = {
            "kind": "approved_code_change",
            "cycle_id": cycle,
            "proposal_id": proposal_id,
            "patches": patches,
            "diff_sha256": digests["diff_sha256"],
            "candidate_fingerprint": digests["candidate_fingerprint"],
            "approval_payload_hash": payload_hash,
            "scope": scope,
            "allowed_actions": list(allowed_actions),
            "implementer_id": self.implementer_id,
        }
        with ImprovementStore(self.improvement_db) as imp:
            prop = imp.get(proposal_id)
            if prop is not None and prop.get("status") == "researching":
                imp.transition(
                    proposal_id,
                    "ready_for_review",
                    actor=self.implementer_id,
                    note=f"prepared governed change ticket for cycle {cycle}",
                )
        with TaskQueue(self.task_db) as queue:
            ticket = queue.enqueue(
                f"Genesis Evolution Change [{cycle}] for proposal {proposal_id[:12]}",
                ticket_payload,
                priority=80,
                workload_class="coding",
                recovery_policy="manual",
                idempotency_key=f"genesis-change:{proposal_id}:{digests['diff_sha256']}",
                require_approval=True,
            )
        return {
            "cycle_id": cycle,
            "ticket_id": ticket["id"],
            "proposal_id": proposal_id,
            "status": ticket["status"],
            "diff_sha256": digests["diff_sha256"],
            "candidate_fingerprint": digests["candidate_fingerprint"],
            "approval_payload_hash": payload_hash,
            "scope": scope,
            "allowed_actions": list(allowed_actions),
        }

    def execute_and_promote(
        self,
        *,
        ticket_id: str,
        approval_credential: Any,
        run_tests: TestRunner,
        independent_reviewer: IndependentReviewerSpec | None,
        experience: ExperienceRecord,
        next_round_signal: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Verify credential & independent review, run isolated executor, persist experience."""
        experience.validate()

        # Reject boolean approved=True or non-string credentials
        if not isinstance(approval_credential, str) or not approval_credential.strip():
            raise PermissionError(
                "signed approval credential token is required; boolean approved=True is rejected"
            )

        with TaskQueue(self.task_db) as queue:
            ticket = queue.get(ticket_id)
            if ticket is None:
                raise LookupError(f"ticket not found: {ticket_id}")
            payload = dict(ticket.get("payload") or {})
            proposal_id = str(payload.get("proposal_id") or "")
            patches = payload.get("patches")
            if not proposal_id or not isinstance(patches, list) or not patches:
                raise ValueError("ticket payload missing proposal_id or patches")

            # Recompute live approval binding from current patches on disk; any drift fails closed.
            enforce_protected_surfaces(patches)
            live_digests = compute_patch_digests(self.workspace, patches)
            live_payload_hash = compute_approval_payload_hash(
                proposal_id=proposal_id,
                patches=patches,
                diff_sha256=live_digests["diff_sha256"],
                candidate_fingerprint=live_digests["candidate_fingerprint"],
                scope=str(payload.get("scope") or "isolated_worktree_code_change"),
                allowed_actions=payload.get("allowed_actions")
                or ("apply_patch", "run_tests", "validate_and_promote"),
            )
            if live_digests["diff_sha256"] != payload.get("diff_sha256"):
                raise PermissionError("diff changed after ticket preparation; approval invalidated")

            # Require genuine independent reviewer BEFORE consuming credential or mutating source!
            if independent_reviewer is None:
                return {
                    "status": "waiting_independent_review",
                    "ticket_id": ticket_id,
                    "proposal_id": proposal_id,
                    "review_mode": "rule_check_only",
                    "reason": "independent reviewer is required; deterministic rule check cannot promote",
                }
            independent_reviewer.validate_against(
                implementer_id=self.implementer_id,
                implementer_context_id=self.implementer_context_id,
            )

            # Atomically verify & consume signed HMAC approval credential bound to live_payload_hash
            consumed = queue.consume_approval_credential(
                ticket_id,
                approval_credential,
                expected_payload_hash=live_payload_hash,
            )
            approver = str(consumed.get("issuer") or "").strip()
            if not approver.startswith(HUMAN_APPROVER_PREFIXES):
                raise PermissionError("approver must be an explicit human identity (user:/human:)")
            if approver == self.implementer_id:
                raise PermissionError("implementer cannot self-approve its own change")

            # Claim ticket so executor sees persisted leased state
            claimed = queue.claim_next(worker_id=self.implementer_id, task_id=ticket_id)
            if claimed is None or claimed["id"] != ticket_id:
                raise RuntimeError(f"failed to claim approved ticket {ticket_id}")
            exec_payload = dict(claimed["payload"])
            exec_payload["_approved"] = True
            if "_approval" not in exec_payload:
                exec_payload["_approval"] = {
                    "approved_by": approver,
                    "approved_at": str(consumed.get("issued_at") or _utc_now()),
                }

        # Execute with ApprovedCodeChangeExecutor + EvolutionJournal + ExperimentBridge + ReviewGate
        with (
            ImprovementStore(self.improvement_db) as imp,
            ResearchKnowledgeStore(self.knowledge_db) as knowledge,
            ReviewStore(self.review_db) as review_store,
        ):
            prop = imp.get(proposal_id)
            if prop is not None and prop.get("status") == "ready_for_review":
                imp.approve(proposal_id, approved_by=approver)
            bridge = ExperimentBridge(knowledge)
            captured_metrics: dict[str, dict[str, Any]] = {}

            def _bridged_run_tests(
                *, phase: str, fingerprints: dict[str, str], task_id: str
            ) -> dict[str, Any]:
                raw = dict(run_tests(phase=phase, fingerprints=fingerprints, task_id=task_id))
                if raw.get("run_ref") and raw.get("status") in {"succeeded", "failed"}:
                    captured_metrics[phase] = dict(raw.get("metrics") or raw)
                    return raw
                passed = bool(raw.get("passed")) and int(raw.get("failures", 0) or 0) == 0 and int(raw.get("errors", 0) or 0) == 0
                status = "succeeded" if passed else "failed"
                metrics = {
                    "tests_run": int(raw.get("tests_run", 0) or 0),
                    "failures": int(raw.get("failures", 0) or 0),
                    "errors": int(raw.get("errors", 0) or 0),
                }
                if isinstance(raw.get("warnings"), (int, float)) and not isinstance(raw.get("warnings"), bool):
                    metrics["warnings"] = raw["warnings"]
                manifest = bridge.register_manifest(
                    title=f"Genesis X {phase} check [{task_id[:12]}]",
                    kind="test",
                    argv=["pytest", "-q"],
                    code_fingerprints=dict(fingerprints),
                    task_id=task_id,
                )
                recorded = bridge.record_result(
                    manifest["manifest_id"],
                    status=status,
                    duration_seconds=float(raw.get("duration_seconds", 0.01) or 0.01),
                    metrics=metrics,
                    summary=f"{phase} verification {status}: tests_run={metrics['tests_run']}, failures={metrics['failures']}",
                    exit_code=0 if passed else 1,
                )
                captured_metrics[phase] = metrics
                return recorded

            gate = IndependentReviewGate(
                review_store,
                reviewer_id=independent_reviewer.reviewer_id,
                call=independent_reviewer.call,
                task_kind="genesis_evolution_promotion",
            )
            executor = ApprovedCodeChangeExecutor(
                self.workspace,
                improvement_store=imp,
                experiment_bridge=bridge,
                review_gate=gate,
                run_tests=_bridged_run_tests,
                implementer_id=self.implementer_id,
                journal_database=self.journal_db,
                progress_database=self.progress_db,
            )
            exec_result = executor.execute(exec_payload, task_id=ticket_id)

        succeeded = exec_result.get("status") == "implemented"
        rule_check = run_mechanical_rule_checks(
            patches=patches,
            baseline_metrics=dict(captured_metrics.get("baseline") or exec_result.get("baseline_metrics") or {}),
            candidate_metrics=dict(captured_metrics.get("candidate") or exec_result.get("candidate_metrics") or {}),
            baseline_fingerprint=str(
                exec_result.get("baseline_fingerprint")
                or _sha256_bytes(_canonical_json_bytes(live_digests["original_fingerprints"]))
            ),
            candidate_fingerprint=str(
                exec_result.get("candidate_fingerprint")
                or live_digests["candidate_fingerprint"]
            ),
        )
        with TaskQueue(self.task_db) as queue:
            queue.finish(
                ticket_id,
                worker_id=self.implementer_id,
                status="succeeded" if succeeded else "failed",
                result={"evolution_status": exec_result.get("status"), "proposal_id": proposal_id},
            )

        # Persist experience (both success AND failure!) to Philosophy, DualTrackMemory (Agent Track), Knowledge
        exp_out = self.record_experience(
            cycle_id=str(payload.get("cycle_id") or ticket_id),
            ticket_id=ticket_id,
            proposal_id=proposal_id,
            succeeded=succeeded,
            experience=experience,
            exec_result=exec_result,
        )

        # Optionally generate next-round Ticket (waiting_approval) when evidence-backed follow-up exists
        next_ticket: dict[str, Any] | None = None
        if next_round_signal and str(next_round_signal.get("evidence") or "").strip():
            next_ticket = self.enqueue_next_round_ticket(
                parent_cycle_id=str(payload.get("cycle_id") or ticket_id),
                parent_ticket_id=ticket_id,
                title=str(next_round_signal["title"]),
                reason=str(next_round_signal["reason"]),
                evidence=str(next_round_signal["evidence"]),
            )

        return {
            "status": exec_result.get("status"),
            "succeeded": succeeded,
            "ticket_id": ticket_id,
            "proposal_id": proposal_id,
            "approver": approver,
            "reviewer_id": independent_reviewer.reviewer_id,
            "reviewer_context_id": independent_reviewer.context_id,
            "rule_check": rule_check,
            "diff_sha256": live_digests["diff_sha256"],
            "candidate_fingerprint": live_digests["candidate_fingerprint"],
            "exec_result": exec_result,
            "experience": exp_out,
            "next_ticket": next_ticket,
        }

    def recover_incomplete_transactions(self) -> list[dict[str, Any]]:
        """Recover any incomplete EvolutionJournal transactions after a crash."""
        with (
            ImprovementStore(self.improvement_db) as imp,
            ResearchKnowledgeStore(self.knowledge_db) as knowledge,
            ReviewStore(self.review_db) as review_store,
        ):
            bridge = ExperimentBridge(knowledge)
            gate = IndependentReviewGate(
                review_store,
                reviewer_id="recovery:noop",
                call=lambda _prompt: {"approved": False, "summary": "recovery-only"},
                task_kind="genesis_evolution_recovery",
            )
            executor = ApprovedCodeChangeExecutor(
                self.workspace,
                improvement_store=imp,
                experiment_bridge=bridge,
                review_gate=gate,
                run_tests=lambda _root: {"tests_run": 0, "failures": 0, "errors": 0, "passed": True},
                implementer_id=self.implementer_id,
                journal_database=self.journal_db,
                progress_database=self.progress_db,
            )
            return executor.recover_incomplete_transactions()

    def record_experience(
        self,
        *,
        cycle_id: str,
        ticket_id: str,
        proposal_id: str,
        succeeded: bool,
        experience: ExperienceRecord,
        exec_result: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist structured experience into PhilosophyStore, DualTrackMemory (Agent), Knowledge."""
        experience.validate()
        summary_lines = [
            f"goal={experience.goal}",
            f"technique={experience.technique}",
            f"outcome={'succeeded' if succeeded else 'failed'} ({experience.outcome_reason})",
            f"solution={experience.solution}",
            f"test_evidence={experience.test_evidence}",
            f"performance_delta={experience.performance_delta}",
            f"remaining_issues={list(experience.remaining_issues)}",
            f"reusable_lessons={list(experience.reusable_lessons)}",
            f"next_step={experience.next_step_recommendation}",
            f"epistemic_label={experience.epistemic_label}",
        ]
        summary_text = " | ".join(summary_lines)[:3800]
        phil_epistemic = (
            "evidence"
            if experience.epistemic_label in {"verified_fact", "experiment_result"}
            else ("hypothesis" if experience.epistemic_label in {"hypothesis", "inspiration"} else "experience")
        )

        with (
            PhilosophyStore(self.philosophy_db) as phil,
            DualTrackMemory(self.memory_db) as dtm,
            ResearchKnowledgeStore(self.knowledge_db) as knowledge,
        ):
            phil_exp = phil.capture_experience(
                "success" if succeeded else "failure",
                summary_text,
                source_ref=f"genesis-x:{cycle_id}:{ticket_id}",
                epistemic_status=phil_epistemic,
                metadata={
                    "cycle_id": cycle_id,
                    "ticket_id": ticket_id,
                    "proposal_id": proposal_id,
                    "exec_status": exec_result.get("status"),
                    "epistemic_label": experience.epistemic_label,
                },
            )
            principles = phil.distill_principles(phil_exp["id"])

            # Strictly write ONLY to Agent Track (never auto-write to User Track!)
            agent_mem = dtm.record_agent_experience(
                summary_text[:1500],
                source=f"genesis-x:{cycle_id}:{ticket_id}",
                tag="experience",
                kind="episode" if succeeded else "case",
                project="muse-genesis-x",
                confidence=0.85 if succeeded else 0.75,
                origin="agent_experience",
            )

            node_type = "decision" if succeeded else "failure"
            knowledge_node = knowledge.upsert_node(
                node_type,
                f"Genesis X [{cycle_id}] {experience.goal[:100]}",
                summary=summary_text[:800],
                external_ref=f"genesis-outcome:{cycle_id}:{ticket_id}",
                status="active",
                metadata={
                    "cycle_id": cycle_id,
                    "ticket_id": ticket_id,
                    "proposal_id": proposal_id,
                    "succeeded": succeeded,
                    "exec_status": exec_result.get("status"),
                    "goal": experience.goal,
                    "technique": experience.technique,
                    "outcome_reason": experience.outcome_reason,
                    "solution": experience.solution,
                    "test_evidence": experience.test_evidence,
                    "performance_delta": experience.performance_delta,
                    "remaining_issues": list(experience.remaining_issues),
                    "reusable_lessons": list(experience.reusable_lessons),
                    "next_step_recommendation": experience.next_step_recommendation,
                    "epistemic_label": experience.epistemic_label,
                },
            )

        return {
            "philosophy_experience_id": phil_exp["id"],
            "distilled_principles_count": len(principles),
            "agent_memory_id": agent_mem["id"],
            "agent_memory_track": "agent",
            "knowledge_node_id": knowledge_node["id"],
            "knowledge_node_type": node_type,
        }

    def enqueue_next_round_ticket(
        self,
        *,
        parent_cycle_id: str,
        parent_ticket_id: str,
        title: str,
        reason: str,
        evidence: str,
    ) -> dict[str, Any]:
        """Generate an idempotent waiting_approval next-round Ticket in TaskQueue."""
        if not evidence.strip():
            raise ValueError("next-round ticket requires real evidence (no idle spinning)")
        with TaskQueue(self.task_db) as queue:
            ticket = queue.enqueue(
                title.strip()[:160],
                {
                    "kind": "genesis_next_round_proposal",
                    "parent_cycle_id": parent_cycle_id,
                    "parent_ticket_id": parent_ticket_id,
                    "reason": reason.strip()[:500],
                    "evidence": evidence.strip()[:1000],
                },
                priority=65,
                workload_class="coding",
                recovery_policy="manual",
                idempotency_key=f"genesis-next:{parent_cycle_id}:{_sha256_bytes(title.encode('utf-8'))[:16]}",
                require_approval=True,
            )
        return {"ticket_id": ticket["id"], "status": ticket["status"], "title": ticket["title"]}
