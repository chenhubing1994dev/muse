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
import json
import os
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


_AST_STMT_CONTAINERS: tuple[type[ast.AST], ...] = (
    ast.Module,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.ExceptHandler,
)
if hasattr(ast, "TryStar"):
    _AST_STMT_CONTAINERS = _AST_STMT_CONTAINERS + (ast.TryStar,)
if hasattr(ast, "Match"):
    _AST_STMT_CONTAINERS = _AST_STMT_CONTAINERS + (ast.Match, ast.match_case)

_SCANNER_MEM_CACHE: dict[tuple[str, int, int, str], tuple[int, tuple[str, ...], tuple[str, ...]]] = {}


def _extract_module_ast_facts(
    text: str, filename: str, pkg_name: str
) -> tuple[int, tuple[str, ...], tuple[str, ...]]:
    """Extract (line_count, public_top_level_fns, package_imports) via statement-only AST walk."""
    line_count = len(text.splitlines())
    try:
        tree = ast.parse(text, filename=filename)
    except SyntaxError:
        return line_count, (), ()

    public_fns: list[str] = []
    imports: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") and node.name not in {"main", "cli"}:
                public_fns.append(node.name)

    stack: list[ast.AST] = list(tree.body)
    while stack:
        n = stack.pop()
        if isinstance(n, ast.ImportFrom):
            if n.module:
                parts = n.module.split(".")
                if len(parts) >= 2 and parts[0] == pkg_name:
                    imports.add(parts[1])
        elif isinstance(n, ast.Import):
            for alias in n.names:
                parts = alias.name.split(".")
                if len(parts) >= 2 and parts[0] == pkg_name:
                    imports.add(parts[1])
        elif isinstance(n, _AST_STMT_CONTAINERS):
            body = getattr(n, "body", None)
            if body:
                stack.extend(body)
            orelse = getattr(n, "orelse", None)
            if orelse:
                stack.extend(orelse)
            handlers = getattr(n, "handlers", None)
            if handlers:
                stack.extend(handlers)
            finalbody = getattr(n, "finalbody", None)
            if finalbody:
                stack.extend(finalbody)
            cases = getattr(n, "cases", None)
            if cases:
                stack.extend(cases)

    return line_count, tuple(public_fns), tuple(sorted(imports))


class MetaArchitectScanner:
    """Read-only architectural health scanner for Muse source packages.

    Identifies oversized modules, duplicate public function names across modules,
    and potentially unwired modules. Uses statement-only AST traversal plus
    stat-keyed `(mtime_ns, st_size)` caching (in-memory and optional JSON cache)
    for fast incremental scans without sacrificing exactness. Never modifies files.
    """

    def __init__(
        self,
        package_dir: str | Path,
        *,
        max_module_lines: int = 1200,
        cache_path: str | Path | None = None,
        use_cache: bool = True,
    ) -> None:
        self.package_dir = Path(package_dir).resolve(strict=True)
        self.max_module_lines = max(100, int(max_module_lines))
        self.cache_path = Path(cache_path).resolve() if cache_path is not None else None
        self.use_cache = bool(use_cache)

    def _load_disk_cache(self) -> dict[str, list[Any]]:
        if not self.use_cache or self.cache_path is None or not self.cache_path.is_file():
            return {}
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}

    def _save_disk_cache(self, payload: dict[str, list[Any]]) -> None:
        if not self.use_cache or self.cache_path is None:
            return
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.cache_path)
        except Exception:
            pass

    def scan(self) -> dict[str, Any]:
        pkg_name = self.package_dir.name
        entries = sorted(
            (
                e
                for e in os.scandir(self.package_dir)
                if e.is_file() and e.name.endswith(".py") and e.name != "__init__.py"
            ),
            key=lambda e: e.name,
        )
        findings: list[ArchitectureFinding] = []
        fn_locations: dict[str, list[str]] = {}
        imported_modules: set[str] = set()
        module_stats: list[dict[str, Any]] = []

        disk_cache = self._load_disk_cache()
        updated_disk_cache: dict[str, list[Any]] = {}
        disk_dirty = False

        for entry in entries:
            st = entry.stat()
            mtime_ns = st.st_mtime_ns
            size = st.st_size
            mem_key = (entry.path, mtime_ns, size, pkg_name)
            facts = _SCANNER_MEM_CACHE.get(mem_key) if self.use_cache else None

            if facts is None and self.use_cache:
                cached = disk_cache.get(entry.name)
                if (
                    isinstance(cached, list)
                    and len(cached) == 5
                    and cached[0] == mtime_ns
                    and cached[1] == size
                ):
                    facts = (int(cached[2]), tuple(cached[3]), tuple(cached[4]))
                    _SCANNER_MEM_CACHE[mem_key] = facts

            if facts is None:
                text = Path(entry.path).read_text(encoding="utf-8", errors="replace")
                facts = _extract_module_ast_facts(text, entry.path, pkg_name)
                if self.use_cache:
                    _SCANNER_MEM_CACHE[mem_key] = facts
                disk_dirty = True

            line_count, public_fns, imports = facts
            if self.use_cache and self.cache_path is not None:
                updated_disk_cache[entry.name] = [
                    mtime_ns,
                    size,
                    line_count,
                    list(public_fns),
                    list(imports),
                ]

            mod_name = entry.name[:-3]
            module_stats.append({"module": mod_name, "lines": line_count})

            if line_count > self.max_module_lines:
                findings.append(
                    ArchitectureFinding(
                        kind="oversized_module",
                        target=entry.name,
                        evidence=f"{entry.name} has {line_count} lines (threshold={self.max_module_lines})",
                        severity="medium" if line_count < self.max_module_lines * 2 else "high",
                        recommendation=f"Extract cohesive submodules from {entry.name} behind thin facade exports.",
                    )
                )

            for fn_name in public_fns:
                fn_locations.setdefault(fn_name, []).append(entry.name)
            imported_modules.update(imports)

        if disk_dirty or (self.cache_path is not None and len(updated_disk_cache) != len(disk_cache)):
            self._save_disk_cache(updated_disk_cache)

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
            e.name[:-3]
            for e in entries
            if e.name[:-3] not in imported_modules and not e.name[:-3].startswith("_")
        ]
        module_stats.sort(key=lambda r: r["lines"], reverse=True)

        return {
            "scanned_at": _utc_now(),
            "package_dir": str(self.package_dir),
            "module_count": len(entries),
            "top_largest_modules": module_stats[:8],
            "unwired_module_count": len(unwired),
            "unwired_modules_sample": unwired[:15],
            "finding_count": len(findings),
            "findings": [f.__dict__ for f in findings],
            "read_only": True,
        }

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
