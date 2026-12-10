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
