"""Phase 3 tests for GenesisAutonomousPlanner (Health Radar, Research, Scoring, Scheduling)."""
from __future__ import annotations

from pathlib import Path

import pytest

from muse.capabilities import CapabilityRegistry
from muse.genesis_autonomous_planner import (
    CandidateScoreFactors,
    DiscoveryCandidate,
    GenesisAutonomousPlanner,
    ObservedIssue,
    ResearchFinding,
)
from muse.research_knowledge import ResearchKnowledgeStore
from muse.resource_governor import HostResourceSnapshot, ResourcePolicy


def _healthy_snapshot() -> HostResourceSnapshot:
    return HostResourceSnapshot(
        logical_cpu_count=8,
        available_memory_bytes=16 * 1024**3,
        total_memory_bytes=32 * 1024**3,
        gpu_available_memory_bytes=8 * 1024**3,
        gpu_total_memory_bytes=12 * 1024**3,
        gpu_memory_source="test_probe",
    )


def _pressured_snapshot() -> HostResourceSnapshot:
    return HostResourceSnapshot(
        logical_cpu_count=8,
        available_memory_bytes=512 * 1024**2,  # below 2 GiB reserve
        total_memory_bytes=16 * 1024**3,
    )


def _make_candidate(cid: str, *, user_value: int, cost: int, source: str = "cprofile") -> DiscoveryCandidate:
    return DiscoveryCandidate(
        candidate_id=cid,
        title=f"Candidate {cid}",
        why_needed="Eliminate measured bottleneck",
        problem="Observed hotspot consumes 56% of workload time",
        gap="No cached/compiled fast path exists",
        plan="Add isolated pure-CPU optimization behind reversible flag",
        evidence="cProfile total_ms=1479.37ms, cumtime=0.884s",
        source=source,
        impact_scope="src/muse/video_hyperfusion_engine.py",
        acceptance_criteria="All unit tests pass and benchmark improves >= 2x",
        recovery_plan="Revert single module or set FAST_ANYTHING_DISABLE=1",
        factors=CandidateScoreFactors(
            user_value=user_value,
            reliability=4,
            performance=5,
            business_value=4,
            cost=cost,
            risk=2,
            dependencies=1,
            test_difficulty=2,
            resource_usage=1,
        ),
    )


def test_scoring_formula_and_validation() -> None:
    f = CandidateScoreFactors(
        user_value=5, reliability=4, performance=5, business_value=4,
        cost=1, risk=2, dependencies=1, test_difficulty=2, resource_usage=1,
    )
    # (5+4+5+4) / (1+2+1+2+1) = 18 / 7 = 2.5714
    assert f.compute_score() == round(18 / 7, 4)

    bad = CandidateScoreFactors(
        user_value=6, reliability=4, performance=5, business_value=4,
        cost=1, risk=2, dependencies=1, test_difficulty=2, resource_usage=1,
    )
    with pytest.raises(ValueError, match="between 1 and 5"):
        bad.compute_score()


def test_health_radar_scans_compile_warnings_and_missing_capabilities(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "src" / "muse").mkdir(parents=True)
    (ws / "src" / "muse" / "clean_mod.py").write_text("X = 1\n", encoding="utf-8")
    (ws / "src" / "muse" / "warn_mod.py").write_text('"""Bad \\k escape."""\nY = 2\n', encoding="utf-8")

    state_root = tmp_path / "state"
    planner = GenesisAutonomousPlanner(
        ws,
        state_root=state_root,
        resource_policy=ResourcePolicy(maximum_workers=3),
        resource_probe=_healthy_snapshot,
    )
    with CapabilityRegistry(planner.capabilities_db) as reg:
        reg.register(
            capability_id="perf.fast_anything",
            domain="performance",
            name="fast-anything",
            description="profiler",
            status="missing",
            trust="unverified",
            license="MIT OR Apache-2.0",
        )

    radar = planner.observe_health_radar()
    assert radar["resource_decision"]["status"] == "ready"
    assert radar["resource_decision"]["recommended_workers"] == 3
    assert "perf.fast_anything" in radar["missing_capabilities"]
    categories = {i["category"] for i in radar["issues"]}
    assert "compile_warning" in categories
    assert "capability_gap" in categories

    # Opinion-only issue rejected
    with pytest.raises(ValueError, match="not LLM opinion"):
        planner.observe_health_radar(
            extra_issues=[
                ObservedIssue(
                    issue_id="bad",
                    source="llm_opinion",
                    observed_at="2026-12-10T00:00:00Z",
                    evidence="looks ugly",
                    confidence=0.5,
                    impact_scope="src/muse/clean_mod.py",
                )
            ]
        )


def test_research_finding_persists_with_epistemic_metadata(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    planner = GenesisAutonomousPlanner(ws, state_root=tmp_path / "state", resource_probe=_healthy_snapshot)
    saved = planner.record_research_finding(
        ResearchFinding(
            finding_id="fast-anything-v1.8.2",
            title="EL4CTEO/fast-anything v1.8.2 upstream audit",
            source_url="https://github.com/EL4CTEO/fast-anything",
            version="1.8.2",
            license_spdx="MIT OR Apache-2.0",
            sha256="27cb75353acedd90265336cb78297d2052f60275",
            pro_evidence=("Zero network/telemetry crates in Cargo.toml", "Reversible FAST_ANYTHING_DISABLE=1"),
            con_evidence=("Requires MSVC build tools on Windows for PyO3 builds",),
            uncertainty="Real speedup on split_cjk_balanced_lines pending PERM-02 install & bench",
            epistemic_label="verified_fact",
        )
    )
    with ResearchKnowledgeStore(planner.knowledge_db) as ks:
        node = ks.get_node(saved["node_id"])
        assert node is not None
        assert node["metadata"]["license_spdx"] == "MIT OR Apache-2.0"
        assert node["metadata"]["epistemic_label"] == "verified_fact"
        assert len(node["metadata"]["pro_evidence"]) == 2


def test_scheduler_ranking_backpressure_idle_and_pause_controls(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    planner = GenesisAutonomousPlanner(
        ws,
        state_root=tmp_path / "state",
        resource_policy=ResourcePolicy(maximum_workers=2),
        resource_probe=_healthy_snapshot,
    )

    # Idle when no evidence-backed candidates
    idle = planner.schedule_candidates([])
    assert idle["status"] == "idle"
    assert idle["scheduled"] == []

    # Pause & stop controls
    planner.pause()
    assert planner.schedule_candidates([_make_candidate("c1", user_value=5, cost=1)])["status"] == "paused"
    planner.stop()
    assert planner.schedule_candidates([_make_candidate("c1", user_value=5, cost=1)])["status"] == "stopped"
    planner.resume()

    # Ranks by score descending and caps at recommended_workers=2 (defers 3rd)
    low = _make_candidate("c-low", user_value=1, cost=5)
    high = _make_candidate("c-high", user_value=5, cost=1)
    mid = _make_candidate("c-mid", user_value=3, cost=2)
    out = planner.schedule_candidates([low, high, mid])
    assert out["status"] == "scheduled"
    assert [s["candidate_id"] for s in out["scheduled"]] == ["c-high", "c-mid"]
    assert all(s["ticket_status"] == "waiting_approval" for s in out["scheduled"])
    assert out["deferred_count"] == 1

    # Backpressure pauses scheduling when memory pressure triggers
    pressured_planner = GenesisAutonomousPlanner(
        ws,
        state_root=tmp_path / "state2",
        resource_policy=ResourcePolicy(maximum_workers=2),
        resource_probe=_pressured_snapshot,
    )
    bp = pressured_planner.schedule_candidates([high])
    assert bp["status"] == "backpressure_paused"
    assert bp["scheduled"] == []
