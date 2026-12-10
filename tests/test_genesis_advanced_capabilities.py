"""Tests for Phase 5 Advanced Capabilities: Meta Architect, Evolution Lab, Capability DNA."""
from __future__ import annotations

from pathlib import Path
import pytest

from muse.genesis_advanced_capabilities import (
    CapabilityDNARegistry,
    CapabilityDNASpec,
    EvolutionLab,
    LabVariant,
    MetaArchitectScanner,
)
from muse.research_knowledge import ResearchKnowledgeStore


def test_meta_architect_scanner_is_read_only_and_detects_findings(tmp_path: Path) -> None:
    pkg = tmp_path / "samplepkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "big_mod.py").write_text("def shared_helper():\n    return 1\n" + "\n" * 250, encoding="utf-8")
    (pkg / "other_mod.py").write_text("def shared_helper():\n    return 2\n", encoding="utf-8")

    scanner = MetaArchitectScanner(pkg, max_module_lines=200)
    report = scanner.scan()

    assert report["read_only"] is True
    assert report["module_count"] == 2
    kinds = {f["kind"] for f in report["findings"]}
    assert "oversized_module" in kinds
    assert "duplicate_function" in kinds


def test_evolution_lab_compares_variants_and_records_failures(tmp_path: Path) -> None:
    db = tmp_path / "research.sqlite3"
    lab = EvolutionLab(db)

    variants = [
        LabVariant("v_slow", "Slow baseline", lambda: sum(range(20000))),
        LabVariant("v_fast", "Closed-form math", lambda: 19999 * 20000 // 2),
        LabVariant("v_wrong", "Wrong output", lambda: -1),
    ]
    expected = 19999 * 20000 // 2
    report = lab.run_comparison(
        experiment_name="sum_20k",
        variants=variants,
        oracle_validator=lambda val: val == expected,
        repeats=4,
    )

    assert report["winner_variant_id"] == "v_fast"
    assert report["promotion_requires_human_approval"] is True
    assert len(report["recorded_node_ids"]) == 3

    by_id = {r["variant_id"]: r for r in report["results"]}
    assert by_id["v_wrong"]["passed_correctness"] is False
    assert by_id["v_wrong"]["error"] == "oracle_validation_failed"

    with ResearchKnowledgeStore(db) as store:
        nodes = store.list_nodes(limit=20)
        assert len(nodes) == 3
        failures = [n for n in nodes if n.get("node_type") == "failure"]
        assert len(failures) == 1


def test_capability_dna_register_and_revoke(tmp_path: Path) -> None:
    db = tmp_path / "caps.sqlite3"
    reg = CapabilityDNARegistry(db)
    spec = CapabilityDNASpec(
        capability_id="perf.fast_anything.split_cjk",
        domain="performance",
        name="split_cjk_balanced_lines Rust port",
        description="PyO3 port of split_cjk_balanced_lines",
        upstream_repo="https://github.com/EL4CTEO/fast-anything",
        commit_sha="27cb75353acedd90265336cb78297d2052f60275",
        version="1.8.2",
        license="MIT OR Apache-2.0",
        rollback_command="fast-anything disable muse.video_hyperfusion_engine.split_cjk_balanced_lines",
        verified_evidence_path="artifacts/genesis_x/cycle2_bench_result.json",
        capabilities=("perf.split_cjk_balanced_lines",),
    )

    registered = reg.register_dna(spec, status="ready")
    assert registered["status"] == "ready"
    assert registered["trust"] == "verified_dna"
    assert len(reg.list_dna()) == 1

    revoked = reg.revoke_dna(spec.capability_id, reason="regression_test")
    assert revoked["status"] == "disabled"
    assert revoked["trust"] == "revoked"
    assert revoked["metadata"]["revocation_reason"] == "regression_test"

def test_meta_architect_scanner_cache_parity_and_invalidation(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "sample_pkg"
    pkg_dir.mkdir()
    mod_a = pkg_dir / "alpha.py"
    mod_a.write_text("def shared_helper():\n    return 1\n", encoding="utf-8")
    mod_b = pkg_dir / "beta.py"
    mod_b.write_text("from sample_pkg import alpha\ndef shared_helper():\n    return 2\n", encoding="utf-8")

    cache_file = tmp_path / "ma_cache.json"
    s_uncached = MetaArchitectScanner(pkg_dir, cache_path=None, use_cache=False).scan()
    s_cached_1 = MetaArchitectScanner(pkg_dir, cache_path=cache_file, use_cache=True).scan()
    s_cached_2 = MetaArchitectScanner(pkg_dir, cache_path=cache_file, use_cache=True).scan()

    assert cache_file.is_file()
    for d in (s_uncached, s_cached_1, s_cached_2):
        d.pop("scanned_at", None)
    assert s_cached_1 == s_uncached
    assert s_cached_2 == s_uncached

    # Mutate mod_b to remove duplicate function and verify instant cache invalidation
    mod_b.write_text("from sample_pkg import alpha\ndef unique_helper():\n    return 2\n", encoding="utf-8")
    s_after = MetaArchitectScanner(pkg_dir, cache_path=cache_file, use_cache=True).scan()
    assert s_after["finding_count"] == 0


def test_evolution_lab_interleaved_verdicts_and_fail_closed_promotion(tmp_path: Path) -> None:
    db = tmp_path / "research_r30.sqlite3"
    lab = EvolutionLab(db)

    # 1. Interleaved PASS with statistical summary
    call_order: list[str] = []
    variants = [
        LabVariant("v_base", "Baseline", lambda: (call_order.append("base"), sum(range(15000)))[1]),
        LabVariant("v_opt", "Optimized", lambda: (call_order.append("opt"), 14999 * 15000 // 2)[1]),
    ]
    expected = 14999 * 15000 // 2
    rep = lab.run_comparison(
        experiment_name="r30_interleaved",
        variants=variants,
        oracle_validator=lambda v: v == expected,
        repeats=4,
        interleaved=True,
        baseline_variant_id="v_base",
        min_speedup_ratio=1.2,
        min_samples=3,
    )
    assert rep["interleaved"] is True
    assert call_order[:4] == ["base", "opt", "opt", "base"]
    assert rep["verdict"] == "PASS"
    assert rep["can_promote"] is True
    assert rep["promotion_requires_human_approval"] is True
    assert rep["speedup_vs_baseline"] is not None and rep["speedup_vs_baseline"] >= 1.2
    for r in rep["results"]:
        assert r["samples_count"] == 4
        assert r["p95_ms"] is not None

    # 2. INCONCLUSIVE when samples < min_samples (fail-closed)
    inc = lab.run_comparison(
        experiment_name="r30_too_few_samples",
        variants=variants,
        oracle_validator=lambda v: v == expected,
        repeats=2,
        min_samples=4,
    )
    assert inc["verdict"] == "INCONCLUSIVE"
    assert inc["can_promote"] is False

    # 3. FAIL when no variant passes oracle (fail-closed)
    fail = lab.run_comparison(
        experiment_name="r30_all_fail",
        variants=[
            LabVariant("a", "bad a", lambda: 0),
            LabVariant("b", "bad b", lambda: -1),
        ],
        oracle_validator=lambda v: v == 42,
        repeats=3,
    )
    assert fail["verdict"] == "FAIL"
    assert fail["can_promote"] is False
    assert fail["winner_variant_id"] is None


def test_capability_dna_dependency_graph_audit_detects_missing_disabled_cycle_and_expiry(tmp_path: Path) -> None:
    db = tmp_path / "caps_r30.sqlite3"
    reg = CapabilityDNARegistry(db)

    def _spec(cid: str, *, deps: tuple[str, ...] = (), level: str = "L2", expires_at: str | None = None) -> CapabilityDNASpec:
        return CapabilityDNASpec(
            capability_id=cid,
            domain="core",
            name=cid,
            description=cid,
            upstream_repo="local://muse",
            commit_sha="main",
            version="1.0.0",
            license="MIT",
            rollback_command="git revert HEAD",
            verified_evidence_path="artifacts/genesis_x/main_self_improve_r30_evidence.json",
            dependencies=deps,
            evidence_level=level,
            expires_at=expires_at,
        )

    # Invalid evidence level must be rejected
    with pytest.raises(ValueError, match="evidence_level"):
        reg.register_dna(_spec("bad.level", level="L9"))

    # Clean acyclic graph
    reg.register_dna(_spec("cap.base"))
    reg.register_dna(_spec("cap.child", deps=("cap.base",), expires_at="2099-01-01T00:00:00+00:00"))
    clean = reg.audit_dependency_graph(now_iso="2026-12-10T17:00:00+00:00")
    assert clean["ok"] is True
    assert clean["node_count"] == 2
    assert clean["edge_count"] == 1

    # Add missing dep + cycle (cyc.a <-> cyc.b) + expired evidence + revoke cap.base
    reg.register_dna(_spec("cap.missing_ref", deps=("cap.nonexistent",)))
    reg.register_dna(_spec("cap.cyc_a", deps=("cap.cyc_b",), expires_at="2020-01-01T00:00:00+00:00"))
    reg.register_dna(_spec("cap.cyc_b", deps=("cap.cyc_a",)))
    reg.revoke_dna("cap.base", reason="r30_test_revoke")

    audit = reg.audit_dependency_graph(now_iso="2026-12-10T17:00:00+00:00")
    assert audit["ok"] is False
    assert any(m["missing_dependency"] == "cap.nonexistent" for m in audit["missing_dependencies"])
    assert any(d["dependency"] == "cap.base" for d in audit["disabled_dependencies"])
    assert len(audit["cycles"]) >= 1
    assert any(e["capability_id"] == "cap.cyc_a" for e in audit["expired_evidence"])


def test_r30_one_click_video_helper_extraction_parity_and_size_guard() -> None:
    from muse import one_click_video, one_click_video_helpers

    for sym in (
        "build_srt_from_segments",
        "compute_storyboard_timing_with_rust",
        "build_srt_with_rust",
        "select_one_click_video_encoder",
        "DEFAULT_COMFYUI_ROCM_SAFE_FLAGS",
    ):
        assert getattr(one_click_video, sym) is getattr(one_click_video_helpers, sym)

    ocv_lines = len(Path(one_click_video.__file__).read_text(encoding="utf-8").splitlines())
    assert ocv_lines < 2250, f"one_click_video.py line count regressed: {ocv_lines}"
