"""Muse Genesis Evolution X — Autonomous Discovery, Research & Scheduling (Phase 3).

Composes existing Muse primitives (`ResourcePolicy`, `probe_host_resources`,
`ImprovementStore`, `TaskQueue`, `ResearchKnowledgeStore`, `CapabilityRegistry`)
without introducing a second Commander or bypassing approval gates:

- Observation / Capability Health Radar: gathers only evidence-backed real signals
  (static compiler warnings, host resource telemetry, missing/unverified capabilities,
  and queue/proposal state). Rejects opinion-only signals.
- Discovery & Prioritization: scores candidates with the MASTER.md formula:
    (user_value + reliability + performance + business_value)
    / (cost + risk + dependencies + test_difficulty + resource_usage)
- Research Persistence: writes structured findings (source, version, license, SHA-256,
  pro/con evidence, uncertainty, epistemic_label) to `ResearchKnowledgeStore`.
- Resource-Governed Scheduling: respects `resource_governor` backpressure and explicit
  pause/stop controls; stays idle when no evidence-backed issues exist; enqueues
  idempotent `waiting_approval` Tickets in `TaskQueue`.
"""
from __future__ import annotations

import hashlib
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.capabilities import CapabilityRegistry
from muse.improvement import ImprovementStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.resource_governor import (
    HostResourceSnapshot,
    ResourceDecision,
    ResourcePolicy,
    probe_host_resources,
)
from muse.task_queue import TaskQueue

DISALLOWED_OBSERVATION_SOURCES = frozenset({"llm_opinion", "unverified_guess", "speculation"})
VALID_EPISTEMIC_LABELS = frozenset({
    "verified_fact",
    "experiment_result",
    "user_feedback",
    "experience_summary",
    "hypothesis",
    "inspiration",
})


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_rating(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= 5):
        raise ValueError(f"{name} must be an integer between 1 and 5 (got {value!r})")
    return value


@dataclass(frozen=True)
class ObservedIssue:
    """An evidence-backed observation feeding the Capability Health Radar."""

    issue_id: str
    source: str
    observed_at: str
    evidence: str
    confidence: float
    impact_scope: str
    category: str = "code_quality"

    def validate(self) -> None:
        if not self.issue_id.strip():
            raise ValueError("issue_id is required")
        if not self.source.strip() or self.source.strip().casefold() in DISALLOWED_OBSERVATION_SOURCES:
            raise ValueError("observation source must be real evidence, not LLM opinion")
        if not self.evidence.strip():
            raise ValueError("evidence must be non-empty")
        if not (0.0 <= float(self.confidence) <= 1.0):
            raise ValueError("confidence must be in [0.0, 1.0]")
        if not self.impact_scope.strip():
            raise ValueError("impact_scope is required")


@dataclass(frozen=True)
class CandidateScoreFactors:
    """Configurable 1..5 scoring factors from MASTER.md Phase 3."""

    user_value: int
    reliability: int
    performance: int
    business_value: int
    cost: int
    risk: int
    dependencies: int
    test_difficulty: int
    resource_usage: int

    def validate(self) -> None:
        for field_name in (
            "user_value",
            "reliability",
            "performance",
            "business_value",
            "cost",
            "risk",
            "dependencies",
            "test_difficulty",
            "resource_usage",
        ):
            _validate_rating(getattr(self, field_name), field_name)

    def compute_score(self) -> float:
        self.validate()
        numerator = (
            self.user_value + self.reliability + self.performance + self.business_value
        )
        denominator = (
            self.cost
            + self.risk
            + self.dependencies
            + self.test_difficulty
            + self.resource_usage
        )
        return round(numerator / denominator, 4)


@dataclass(frozen=True)
class DiscoveryCandidate:
    """Structured candidate feature, fix, or optimization ready for scoring & scheduling."""

    candidate_id: str
    title: str
    why_needed: str
    problem: str
    gap: str
    plan: str
    evidence: str
    source: str
    impact_scope: str
    acceptance_criteria: str
    recovery_plan: str
    factors: CandidateScoreFactors
    risk_level: str = "low"
    dependencies: tuple[str, ...] = ()
    estimated_cost_usd: float = 0.0
    expected_benefit: str = ""
    resource_budget: dict[str, Any] = field(
        default_factory=lambda: {"max_workers": 2, "timeout_seconds": 300, "memory_mb": 2048}
    )
    source_url: str = "https://muse.local/genesis-x/discovery"

    def validate(self) -> float:
        if not self.candidate_id.strip() or not self.title.strip():
            raise ValueError("candidate_id and title are required")
        if not self.source.strip() or self.source.strip().casefold() in DISALLOWED_OBSERVATION_SOURCES:
            raise ValueError("candidate source must be evidence-backed, not LLM opinion")
        for attr in (
            "why_needed",
            "problem",
            "gap",
            "plan",
            "evidence",
            "impact_scope",
            "acceptance_criteria",
            "recovery_plan",
        ):
            if not str(getattr(self, attr)).strip():
                raise ValueError(f"{attr} is required on DiscoveryCandidate")
        if self.risk_level not in {"low", "medium", "high", "critical"}:
            raise ValueError(f"invalid risk_level: {self.risk_level!r}")
        return self.factors.compute_score()


@dataclass(frozen=True)
class ResearchFinding:
    """Structured external/internal research artifact for ResearchKnowledgeStore."""

    finding_id: str
    title: str
    source_url: str
    version: str
    license_spdx: str
    sha256: str
    pro_evidence: tuple[str, ...]
    con_evidence: tuple[str, ...]
    uncertainty: str
    epistemic_label: str = "hypothesis"
    summary: str = ""

    def validate(self) -> None:
        if self.epistemic_label not in VALID_EPISTEMIC_LABELS:
            raise ValueError(f"unsupported epistemic_label: {self.epistemic_label!r}")
        for attr in ("finding_id", "title", "source_url", "version", "license_spdx", "sha256", "uncertainty"):
            if not str(getattr(self, attr)).strip():
                raise ValueError(f"{attr} is required in ResearchFinding")
        if not self.pro_evidence:
            raise ValueError("at least one pro_evidence item is required")


def scan_python_compile_warnings(
    workspace: str | Path,
    *,
    relative_dir: str = "src/muse",
    max_files: int = 500,
) -> list[ObservedIssue]:
    """Read-only static scan of Python modules for DeprecationWarning/SyntaxWarning."""
    root = Path(workspace).resolve(strict=True)
    scan_dir = (root / relative_dir).resolve()
    if not scan_dir.is_dir():
        return []
    issues: list[ObservedIssue] = []
    now = _utc_now()
    for py_file in sorted(scan_dir.rglob("*.py"))[:max_files]:
        rel = py_file.relative_to(root).as_posix()
        try:
            source_text = py_file.read_text(encoding="utf-8")
        except OSError:
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            warnings.simplefilter("always", SyntaxWarning)
            try:
                compile(source_text, rel, "exec")
            except SyntaxError as exc:
                issues.append(
                    ObservedIssue(
                        issue_id=f"syntax:{hashlib.sha256(rel.encode('utf-8')).hexdigest()[:12]}",
                        source="static_compile_scan",
                        observed_at=now,
                        evidence=f"SyntaxError at {rel}:{exc.lineno}: {exc.msg}",
                        confidence=1.0,
                        impact_scope=rel,
                        category="syntax_error",
                    )
                )
                continue
        if caught:
            lines = sorted({int(getattr(w, "lineno", 0) or 0) for w in caught})
            first_msg = str(caught[0].message)
            issues.append(
                ObservedIssue(
                    issue_id=f"warn:{hashlib.sha256(rel.encode('utf-8')).hexdigest()[:12]}",
                    source="static_compile_scan",
                    observed_at=now,
                    evidence=(
                        f"{len(caught)} compile warning(s) in {rel} at lines {lines}: {first_msg}"
                    ),
                    confidence=1.0,
                    impact_scope=rel,
                    category="compile_warning",
                )
            )
    return issues


class GenesisAutonomousPlanner:
    """Phase 3 orchestrator: Capability Health Radar + Research + Resource-Governed Scheduler."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        state_root: str | Path,
        resource_policy: ResourcePolicy | None = None,
        resource_probe: Callable[[], HostResourceSnapshot] = probe_host_resources,
        actor_id: str = "planner:genesis-x",
    ) -> None:
        self.workspace = Path(workspace).resolve(strict=True)
        self.state_root = Path(state_root).resolve()
        self.state_root.mkdir(parents=True, exist_ok=True)
        self.resource_policy = resource_policy or ResourcePolicy(maximum_workers=4)
        self._probe = resource_probe
        self.actor_id = actor_id.strip()

        self.task_db = self.state_root / "tasks.sqlite3"
        self.improvement_db = self.state_root / "improvements.sqlite3"
        self.knowledge_db = self.state_root / "knowledge.sqlite3"
        self.capabilities_db = self.state_root / "capabilities.sqlite3"

        self._paused: bool = False
        self._stopped: bool = False

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def check_resource_decision(self) -> ResourceDecision:
        return self.resource_policy.decide(self._probe())

    def observe_health_radar(
        self,
        *,
        extra_issues: Sequence[ObservedIssue] = (),
        scan_relative_dir: str = "src/muse",
    ) -> dict[str, Any]:
        """Build a real, evidence-backed capability health profile."""
        decision = self.check_resource_decision()
        issues: list[ObservedIssue] = []
        issues.extend(scan_python_compile_warnings(self.workspace, relative_dir=scan_relative_dir))

        for item in extra_issues:
            item.validate()
            issues.append(item)

        missing_capabilities: list[str] = []
        if self.capabilities_db.exists():
            with CapabilityRegistry(self.capabilities_db) as reg:
                for cap in reg.list_all():
                    if cap.get("status") in {"missing", "unverified"}:
                        cap_id = str(cap["capability_id"])
                        missing_capabilities.append(cap_id)
                        issues.append(
                            ObservedIssue(
                                issue_id=f"cap:{cap_id}",
                                source="capability_registry",
                                observed_at=_utc_now(),
                                evidence=f"capability {cap_id} has status={cap.get('status')}",
                                confidence=1.0,
                                impact_scope=cap_id,
                                category="capability_gap",
                            )
                        )

        return {
            "observed_at": _utc_now(),
            "resource_decision": decision.as_dict(),
            "issue_count": len(issues),
            "missing_capabilities": missing_capabilities,
            "issues": [
                {
                    "issue_id": i.issue_id,
                    "source": i.source,
                    "observed_at": i.observed_at,
                    "evidence": i.evidence,
                    "confidence": i.confidence,
                    "impact_scope": i.impact_scope,
                    "category": i.category,
                }
                for i in issues
            ],
        }

    def record_research_finding(self, finding: ResearchFinding) -> dict[str, Any]:
        """Persist a verified or hypothesized research finding into ResearchKnowledgeStore."""
        finding.validate()
        summary = (
            finding.summary.strip()
            or f"{finding.title} ({finding.version}, {finding.license_spdx}); uncertainty={finding.uncertainty}"
        )
        with ResearchKnowledgeStore(self.knowledge_db) as ks:
            node = ks.upsert_node(
                "claim",
                finding.title[:180],
                summary=summary[:800],
                external_ref=f"genesis-research:{finding.finding_id}",
                status="proposed",
                metadata={
                    "finding_id": finding.finding_id,
                    "source_url": finding.source_url,
                    "version": finding.version,
                    "license_spdx": finding.license_spdx,
                    "sha256": finding.sha256,
                    "pro_evidence": list(finding.pro_evidence),
                    "con_evidence": list(finding.con_evidence),
                    "uncertainty": finding.uncertainty,
                    "epistemic_label": finding.epistemic_label,
                    "author_id": self.actor_id,
                },
            )
        return {
            "node_id": node["id"],
            "finding_id": finding.finding_id,
            "epistemic_label": finding.epistemic_label,
        }

    def schedule_candidates(
        self,
        candidates: Sequence[DiscoveryCandidate],
        *,
        max_tickets: int | None = None,
    ) -> dict[str, Any]:
        """Rank evidence-backed candidates and enqueue waiting_approval Tickets under resource limits."""
        if self._stopped:
            return {"status": "stopped", "scheduled": [], "skipped_reason": "scheduler_stopped"}
        if self._paused:
            return {"status": "paused", "scheduled": [], "skipped_reason": "scheduler_paused"}

        decision = self.check_resource_decision()
        if decision.status != "ready" or decision.recommended_workers <= 0:
            return {
                "status": "backpressure_paused",
                "resource_decision": decision.as_dict(),
                "scheduled": [],
                "skipped_reason": f"resource_pressure:{decision.status}",
            }

        if not candidates:
            return {
                "status": "idle",
                "resource_decision": decision.as_dict(),
                "scheduled": [],
                "skipped_reason": "no_evidence_backed_candidates",
            }

        scored: list[tuple[float, DiscoveryCandidate]] = []
        for cand in candidates:
            score = cand.validate()
            scored.append((score, cand))

        # Higher score first; deterministic tie-breaker by candidate_id
        scored.sort(key=lambda pair: (-pair[0], pair[1].candidate_id))
        cap = decision.recommended_workers if max_tickets is None else min(
            max(1, int(max_tickets)), decision.recommended_workers
        )
        selected = scored[:cap]

        scheduled: list[dict[str, Any]] = []
        with ImprovementStore(self.improvement_db) as imp, TaskQueue(self.task_db) as queue:
            for score, cand in selected:
                prop = imp.create_proposal(
                    title=cand.title,
                    problem=cand.problem,
                    hypothesis=cand.plan,
                    priority=min(99, max(10, int(round(score * 30)))),
                    metadata={
                        "candidate_id": cand.candidate_id,
                        "why_needed": cand.why_needed,
                        "gap": cand.gap,
                        "evidence": cand.evidence[:1000],
                        "source": cand.source,
                        "impact_scope": cand.impact_scope,
                        "score": score,
                        "risk_level": cand.risk_level,
                        "estimated_cost_usd": cand.estimated_cost_usd,
                        "acceptance_criteria": cand.acceptance_criteria,
                        "recovery_plan": cand.recovery_plan,
                    },
                )
                ticket = queue.enqueue(
                    f"[GX-P3 score={score:.2f}] {cand.title}"[:160],
                    {
                        "kind": "genesis_scheduled_candidate",
                        "candidate_id": cand.candidate_id,
                        "proposal_id": prop["id"],
                        "score": score,
                        "problem": cand.problem,
                        "evidence": cand.evidence[:1000],
                        "plan": cand.plan,
                        "dependencies": list(cand.dependencies),
                        "risk_level": cand.risk_level,
                        "resource_budget": dict(cand.resource_budget),
                        "estimated_cost_usd": cand.estimated_cost_usd,
                        "acceptance_criteria": cand.acceptance_criteria,
                        "recovery_plan": cand.recovery_plan,
                    },
                    priority=min(99, max(10, int(round(score * 30)))),
                    workload_class="coding",
                    recovery_policy="manual",
                    idempotency_key=f"genesis-p3:{cand.candidate_id}",
                    require_approval=True,
                )
                scheduled.append({
                    "candidate_id": cand.candidate_id,
                    "proposal_id": prop["id"],
                    "ticket_id": ticket["id"],
                    "ticket_status": ticket["status"],
                    "score": score,
                    "risk_level": cand.risk_level,
                })

        return {
            "status": "scheduled",
            "resource_decision": decision.as_dict(),
            "scheduled": scheduled,
            "deferred_count": max(0, len(scored) - len(selected)),
        }
