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
from muse.error_journal import record_suppressed_error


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
        except Exception as exc:
            record_suppressed_error("genesis_advanced_capabilities._load_disk_cache", exc)
            return {}

    def _save_disk_cache(self, payload: dict[str, list[Any]]) -> None:
        if not self.use_cache or self.cache_path is None:
            return
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.cache_path)
        except Exception as exc:
            record_suppressed_error("genesis_advanced_capabilities._save_disk_cache", exc)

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
    p95_ms: float = float("inf")
    stdev_ms: float = 0.0
    samples_count: int = 0
    error: str | None = None


def _percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return float("inf")
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


class EvolutionLab:
    """Runs 2–3 competing variants on the same benchmark (interleaved A/B) and persists all outcomes."""

    def __init__(self, research_db: str | Path) -> None:
        self.research_db = Path(research_db)

    def run_comparison(
        self,
        *,
        experiment_name: str,
        variants: Sequence[LabVariant],
        oracle_validator: Callable[[Any], bool],
        repeats: int = 5,
        interleaved: bool = True,
        baseline_variant_id: str | None = None,
        min_speedup_ratio: float = 1.0,
        min_samples: int = 3,
    ) -> dict[str, Any]:
        if len(variants) < 2:
            raise ValueError("EvolutionLab requires at least 2 variants to compare")
        n_runs = max(2, min(int(repeats), 30))
        min_req_samples = max(2, int(min_samples))
        samples_by_id: dict[str, list[float]] = {v.variant_id: [] for v in variants}
        passed_by_id: dict[str, bool] = {v.variant_id: True for v in variants}
        err_by_id: dict[str, str | None] = {v.variant_id: None for v in variants}

        def _exec_one(variant: LabVariant) -> None:
            if not passed_by_id[variant.variant_id]:
                return
            t0 = time.perf_counter()
            try:
                output = variant.fn()
                if not oracle_validator(output):
                    passed_by_id[variant.variant_id] = False
                    err_by_id[variant.variant_id] = "oracle_validation_failed"
                    return
            except Exception as exc:
                passed_by_id[variant.variant_id] = False
                err_by_id[variant.variant_id] = f"{type(exc).__name__}: {exc}"
                return
            samples_by_id[variant.variant_id].append((time.perf_counter() - t0) * 1000.0)

        if interleaved:
            v_list = list(variants)
            for round_idx in range(n_runs):
                order = v_list if (round_idx % 2 == 0) else list(reversed(v_list))
                for variant in order:
                    _exec_one(variant)
        else:
            for variant in variants:
                for _ in range(n_runs):
                    _exec_one(variant)

        results: list[LabVariantResult] = []
        for variant in variants:
            samples_ms = samples_by_id[variant.variant_id]
            if samples_ms:
                med = round(statistics.median(samples_ms), 4)
                lo = round(min(samples_ms), 4)
                hi = round(max(samples_ms), 4)
                p95 = round(_percentile(samples_ms, 95.0), 4)
                sd = round(statistics.stdev(samples_ms), 4) if len(samples_ms) >= 2 else 0.0
            else:
                med = lo = hi = p95 = float("inf")
                sd = 0.0

            results.append(
                LabVariantResult(
                    variant_id=variant.variant_id,
                    description=variant.description,
                    passed_correctness=passed_by_id[variant.variant_id],
                    median_ms=med,
                    min_ms=lo,
                    max_ms=hi,
                    p95_ms=p95,
                    stdev_ms=sd,
                    samples_count=len(samples_ms),
                    error=err_by_id[variant.variant_id],
                )
            )

        passing = [r for r in results if r.passed_correctness]
        passing.sort(key=lambda r: r.median_ms)
        winner = passing[0] if passing else None

        base_id = baseline_variant_id or variants[0].variant_id
        by_id = {r.variant_id: r for r in results}
        baseline_res = by_id.get(base_id)
        speedup_vs_baseline: float | None = None
        if (
            winner is not None
            and baseline_res is not None
            and baseline_res.passed_correctness
            and winner.median_ms > 0
            and baseline_res.median_ms != float("inf")
        ):
            speedup_vs_baseline = round(baseline_res.median_ms / winner.median_ms, 4)

        if winner is None:
            verdict = "FAIL"
            verdict_reason = "no_variant_passed_oracle"
        elif n_runs < min_req_samples:
            verdict = "INCONCLUSIVE"
            verdict_reason = f"insufficient_samples({n_runs}<{min_req_samples})"
        elif speedup_vs_baseline is not None and speedup_vs_baseline < float(min_speedup_ratio):
            verdict = "INCONCLUSIVE"
            verdict_reason = f"speedup_below_threshold({speedup_vs_baseline}<{min_speedup_ratio})"
        else:
            verdict = "PASS"
            verdict_reason = "oracle_verified_and_statistically_qualified"

        can_promote = verdict == "PASS" and winner is not None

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
                        f"median_ms={r.median_ms} p95_ms={r.p95_ms} winner={is_winner} "
                        f"verdict={verdict} error={r.error}"
                    ),
                    status=status,
                    metadata={
                        "experiment_name": experiment_name,
                        "variant_id": r.variant_id,
                        "passed_correctness": r.passed_correctness,
                        "median_ms": None if r.median_ms == float("inf") else r.median_ms,
                        "p95_ms": None if r.p95_ms == float("inf") else r.p95_ms,
                        "stdev_ms": r.stdev_ms,
                        "samples_count": r.samples_count,
                        "winner": is_winner,
                        "verdict": verdict,
                        "outcome": "passed" if r.passed_correctness else "failed",
                        "epistemic_label": "experiment_result",
                    },
                )
                recorded_node_ids.append(str(node.get("node_id") or node.get("id") or ""))

        return {
            "experiment_name": experiment_name,
            "ran_at": _utc_now(),
            "repeats": n_runs,
            "interleaved": bool(interleaved),
            "baseline_variant_id": base_id,
            "winner_variant_id": winner.variant_id if winner else None,
            "winner_median_ms": winner.median_ms if winner else None,
            "speedup_vs_baseline": speedup_vs_baseline,
            "verdict": verdict,
            "verdict_reason": verdict_reason,
            "can_promote": can_promote,
            "results": [
                {
                    **r.__dict__,
                    "median_ms": None if r.median_ms == float("inf") else r.median_ms,
                    "min_ms": None if r.min_ms == float("inf") else r.min_ms,
                    "max_ms": None if r.max_ms == float("inf") else r.max_ms,
                    "p95_ms": None if r.p95_ms == float("inf") else r.p95_ms,
                }
                for r in results
            ],
            "recorded_node_ids": recorded_node_ids,
            "promotion_requires_human_approval": True,
        }


# ---------------------------------------------------------------------------
# 3. Capability DNA (Provenance-Pinned, Revocable Reusable Capabilities)
# ---------------------------------------------------------------------------

VALID_DNA_EVIDENCE_LEVELS: tuple[str, ...] = ("L0", "L1", "L2", "L3", "L4")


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
    dependencies: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    evidence_level: str = "L1"
    expires_at: str | None = None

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
        if spec.evidence_level not in VALID_DNA_EVIDENCE_LEVELS:
            raise ValueError(f"Invalid evidence_level {spec.evidence_level!r}; expected one of {VALID_DNA_EVIDENCE_LEVELS}")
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
                    "dependencies": list(spec.dependencies),
                    "permissions": list(spec.permissions),
                    "evidence_level": spec.evidence_level,
                    "expires_at": spec.expires_at,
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

    def audit_dependency_graph(self, *, now_iso: str | None = None) -> dict[str, Any]:
        """Read-only audit of Capability DNA dependencies, cycles, disabled refs, and expired evidence."""
        entries = self.list_dna()
        by_id = {str(e["capability_id"]): e for e in entries}
        graph: dict[str, list[str]] = {}
        missing_dependencies: list[dict[str, str]] = []
        disabled_dependencies: list[dict[str, str]] = []
        expired_evidence: list[dict[str, str]] = []
        edge_count = 0
        now_dt = datetime.fromisoformat(now_iso) if now_iso else datetime.now(timezone.utc)
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=timezone.utc)

        for cid, entry in sorted(by_id.items()):
            meta = entry.get("metadata") or {}
            deps = [str(d) for d in (meta.get("dependencies") or []) if str(d).strip()]
            graph[cid] = deps
            edge_count += len(deps)
            for dep in deps:
                target = by_id.get(dep)
                if target is None:
                    missing_dependencies.append({"capability_id": cid, "missing_dependency": dep})
                elif str(target.get("status")) != "ready" or str(target.get("trust")) == "revoked":
                    disabled_dependencies.append({
                        "capability_id": cid,
                        "dependency": dep,
                        "dependency_status": str(target.get("status")),
                    })
            exp = meta.get("expires_at")
            if isinstance(exp, str) and exp.strip():
                try:
                    exp_dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if exp_dt < now_dt:
                        expired_evidence.append({"capability_id": cid, "expires_at": exp})
                except ValueError:
                    expired_evidence.append({"capability_id": cid, "expires_at": exp})

        # DFS cycle detection over registered DNA nodes
        state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
        path_stack: list[str] = []
        cycles: list[list[str]] = []

        def _dfs(node: str) -> None:
            state[node] = 1
            path_stack.append(node)
            for nxt in graph.get(node, ()):
                if nxt not in by_id:
                    continue
                st = state.get(nxt, 0)
                if st == 1:
                    idx = path_stack.index(nxt)
                    cycles.append(path_stack[idx:] + [nxt])
                elif st == 0:
                    _dfs(nxt)
            path_stack.pop()
            state[node] = 2

        for cid in sorted(by_id):
            if state.get(cid, 0) == 0:
                _dfs(cid)

        ok = not (missing_dependencies or disabled_dependencies or cycles or expired_evidence)
        return {
            "ok": ok,
            "read_only": True,
            "node_count": len(by_id),
            "edge_count": edge_count,
            "missing_dependencies": missing_dependencies,
            "disabled_dependencies": disabled_dependencies,
            "cycles": cycles,
            "expired_evidence": expired_evidence,
            "graph": graph,
        }
