"""Muse Genesis Evolution X — Phase 5 Advanced Capabilities.

Minimal viable, governance-compliant implementations built on existing Muse stores:
1. MetaArchitectScanner (read-only): scans `src/muse/` for structural hotspots
   (oversized modules, duplicate top-level helper names, unwired modules) and emits
   evidence-backed architectural proposals without ever modifying files.
2. EvolutionLab: runs 2–3 isolated variants on the exact same benchmark harness,
   verifies correctness against a reference oracle, ranks by primary metric, and
   records BOTH winning and losing/failing variants in `ResearchKnowledgeStore`.
3. CapabilityDNARegistry: manages reusable, revocable, provenance-pinned capabilities
   on top of `CapabilityRegistry` (repo, commit SHA, version, license, rollback command).
"""
from __future__ import annotations

import ast
import hashlib
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.capabilities import CapabilityRegistry
from muse.research_knowledge import ResearchKnowledgeStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. Meta Architect (Read-Only Structural & Bottleneck Scanner)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ArchitectureFinding:
    kind: str  # "oversized_module" | "duplicate_function" | "unwired_module"
    target: str
    evidence: str
    severity: str  # "low" | "medium" | "high"
    recommendation: str


class MetaArchitectScanner:
    """Read-only architectural scanner over a Python package directory."""

    def __init__(self, package_dir: str | Path, *, max_module_lines: int = 1200) -> None:
        self.package_dir = Path(package_dir).resolve(strict=True)
        self.max_module_lines = max(200, int(max_module_lines))

    def scan(self) -> dict[str, Any]:
        py_files = sorted(
            p for p in self.package_dir.glob("*.py")
            if p.is_file() and p.name != "__init__.py"
        )
        findings: list[ArchitectureFinding] = []
        fn_locations: dict[str, list[str]] = {}
        imported_modules: set[str] = set()
        module_stats: list[dict[str, Any]] = []

        for py_file in py_files:
            text = py_file.read_text(encoding="utf-8", errors="replace")
            line_count = len(text.splitlines())
            mod_name = py_file.stem
            module_stats.append({"module": mod_name, "lines": line_count})

            if line_count > self.max_module_lines:
                findings.append(
                    ArchitectureFinding(
                        kind="oversized_module",
                        target=py_file.name,
                        evidence=f"{py_file.name} has {line_count} lines (threshold={self.max_module_lines})",
                        severity="medium" if line_count < self.max_module_lines * 2 else "high",
                        recommendation=f"Extract cohesive submodules from {py_file.name} behind thin facade exports.",
                    )
                )

            try:
                tree = ast.parse(text, filename=str(py_file))
            except SyntaxError:
                continue

            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not node.name.startswith("_") and node.name not in {"main", "cli"}:
                        fn_locations.setdefault(node.name, []).append(py_file.name)

            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    parts = node.module.split(".")
                    if len(parts) >= 2 and parts[0] == self.package_dir.name:
                        imported_modules.add(parts[1])
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = alias.name.split(".")
                        if len(parts) >= 2 and parts[0] == self.package_dir.name:
                            imported_modules.add(parts[1])

        for fn_name, files in sorted(fn_locations.items()):
            if len(files) >= 2:
                findings.append(
                    ArchitectureFinding(
                        kind="duplicate_function",
                        target=fn_name,
                        evidence=f"Public function `{fn_name}` defined in {len(files)} modules: {', '.join(files[:5])}",
                        severity="low",
                        recommendation=f"Audit `{fn_name}` across modules to deduplicate shared logic where appropriate.",
                    )
                )

        unwired = [
            p.stem for p in py_files
            if p.stem not in imported_modules and not p.stem.startswith("_")
        ]
        module_stats.sort(key=lambda r: r["lines"], reverse=True)

        return {
            "scanned_at": _utc_now(),
            "package_dir": str(self.package_dir),
            "module_count": len(py_files),
            "top_largest_modules": module_stats[:8],
            "unwired_module_count": len(unwired),
            "unwired_modules_sample": unwired[:15],
            "finding_count": len(findings),
            "findings": [f.__dict__ for f in findings],
            "read_only": True,
        }


# ---------------------------------------------------------------------------
# 2. Evolution Lab (Multi-Variant Isolated Benchmark Comparison)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LabVariant:
    variant_id: str
    description: str
    fn: Callable[[], Any]


@dataclass(frozen=True)
class LabVariantResult:
    variant_id: str
    description: str
    passed_correctness: bool
    median_ms: float
    min_ms: float
    max_ms: float
    error: str | None = None


class EvolutionLab:
    """Runs 2–3 competing variants on the same benchmark and persists all outcomes."""

    def __init__(self, research_db: str | Path) -> None:
        self.research_db = Path(research_db)

    def run_comparison(
        self,
        *,
        experiment_name: str,
        variants: Sequence[LabVariant],
        oracle_validator: Callable[[Any], bool],
        repeats: int = 5,
    ) -> dict[str, Any]:
        if len(variants) < 2:
            raise ValueError("EvolutionLab requires at least 2 variants to compare")
        n_runs = max(2, min(int(repeats), 30))
        results: list[LabVariantResult] = []

        for variant in variants:
            samples_ms: list[float] = []
            passed = True
            err_msg: str | None = None
            for _ in range(n_runs):
                t0 = time.perf_counter()
                try:
                    output = variant.fn()
                    if not oracle_validator(output):
                        passed = False
                        err_msg = "oracle_validation_failed"
                        break
                except Exception as exc:
                    passed = False
                    err_msg = f"{type(exc).__name__}: {exc}"
                    break
                samples_ms.append((time.perf_counter() - t0) * 1000.0)

            if samples_ms:
                med = round(statistics.median(samples_ms), 4)
                lo = round(min(samples_ms), 4)
                hi = round(max(samples_ms), 4)
            else:
                med = lo = hi = float("inf")

            results.append(
                LabVariantResult(
                    variant_id=variant.variant_id,
                    description=variant.description,
                    passed_correctness=passed,
                    median_ms=med,
                    min_ms=lo,
                    max_ms=hi,
                    error=err_msg,
                )
            )

        passing = [r for r in results if r.passed_correctness]
        passing.sort(key=lambda r: r.median_ms)
        winner = passing[0] if passing else None

        # Persist BOTH winning and non-winning/failing outcomes in ResearchKnowledgeStore
        recorded_node_ids: list[str] = []
        with ResearchKnowledgeStore(self.research_db) as store:
            for r in results:
                is_winner = winner is not None and r.variant_id == winner.variant_id
                node_type = "claim" if r.passed_correctness else "failure"
                status = "proposed" if r.passed_correctness else "active"
                node = store.upsert_node(
                    node_type,
                    f"EvolutionLab[{experiment_name}]::{r.variant_id}",
                    summary=(
                        f"{r.description} | passed={r.passed_correctness} "
                        f"median_ms={r.median_ms} winner={is_winner} error={r.error}"
                    ),
                    status=status,
                    metadata={
                        "experiment_name": experiment_name,
                        "variant_id": r.variant_id,
                        "passed_correctness": r.passed_correctness,
                        "median_ms": None if r.median_ms == float("inf") else r.median_ms,
                        "winner": is_winner,
                        "outcome": "passed" if r.passed_correctness else "failed",
                        "epistemic_label": "experiment_result",
                    },
                )
                recorded_node_ids.append(str(node.get("node_id") or node.get("id") or ""))

        return {
            "experiment_name": experiment_name,
            "ran_at": _utc_now(),
            "repeats": n_runs,
            "winner_variant_id": winner.variant_id if winner else None,
            "winner_median_ms": winner.median_ms if winner else None,
            "results": [
                {
                    **r.__dict__,
                    "median_ms": None if r.median_ms == float("inf") else r.median_ms,
                    "min_ms": None if r.min_ms == float("inf") else r.min_ms,
                    "max_ms": None if r.max_ms == float("inf") else r.max_ms,
                }
                for r in results
            ],
            "recorded_node_ids": recorded_node_ids,
            "promotion_requires_human_approval": True,
        }


# ---------------------------------------------------------------------------
# 3. Capability DNA (Provenance-Pinned, Revocable Reusable Capabilities)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CapabilityDNASpec:
    capability_id: str
    domain: str
    name: str
    description: str
    upstream_repo: str
    commit_sha: str
    version: str
    license: str
    rollback_command: str
    verified_evidence_path: str
    capabilities: tuple[str, ...] = ()
    executable: str | None = None

    def fingerprint(self) -> str:
        raw = f"{self.capability_id}|{self.upstream_repo}|{self.commit_sha}|{self.version}|{self.license}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CapabilityDNARegistry:
    """Registers, audits, and revokes provenance-pinned capabilities on CapabilityRegistry."""

    def __init__(self, capabilities_db: str | Path) -> None:
        self.capabilities_db = Path(capabilities_db)

    def register_dna(self, spec: CapabilityDNASpec, *, status: str = "ready") -> dict[str, Any]:
        if not spec.commit_sha.strip() or not spec.license.strip() or not spec.rollback_command.strip():
            raise ValueError("Capability DNA requires commit_sha, license, and rollback_command")
        dna_fp = spec.fingerprint()
        with CapabilityRegistry(self.capabilities_db) as reg:
            return reg.register(
                capability_id=spec.capability_id,
                domain=spec.domain,
                name=spec.name,
                description=spec.description,
                status=status,
                executable=spec.executable,
                capabilities=spec.capabilities,
                trust="verified_dna" if status == "ready" else "revoked",
                license=spec.license,
                version=spec.version,
                metadata={
                    "dna_fingerprint": dna_fp,
                    "upstream_repo": spec.upstream_repo,
                    "commit_sha": spec.commit_sha,
                    "rollback_command": spec.rollback_command,
                    "verified_evidence_path": spec.verified_evidence_path,
                    "revocable": True,
                    "registered_at": _utc_now(),
                },
            )

    def revoke_dna(self, capability_id: str, *, reason: str) -> dict[str, Any]:
        with CapabilityRegistry(self.capabilities_db) as reg:
            existing = [c for c in reg.list_all() if c["capability_id"] == capability_id]
            if not existing:
                raise KeyError(f"capability not found: {capability_id}")
            current = existing[0]
            meta = dict(current.get("metadata") or {})
            meta["revoked_at"] = _utc_now()
            meta["revocation_reason"] = str(reason or "operator_revoked")
            return reg.register(
                capability_id=current["capability_id"],
                domain=current["domain"],
                name=current["name"],
                description=current["description"],
                status="disabled",
                executable=None,
                capabilities=tuple(current.get("capabilities") or ()),
                trust="revoked",
                license=current.get("license"),
                version=current.get("version"),
                metadata=meta,
            )

    def list_dna(self) -> list[dict[str, Any]]:
        with CapabilityRegistry(self.capabilities_db) as reg:
            return [
                c for c in reg.list_all()
                if isinstance(c.get("metadata"), dict) and "dna_fingerprint" in c["metadata"]
            ]
