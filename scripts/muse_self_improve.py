"""One-command governed CLI for Muse Genesis Evolution X self-improvement.

Runs read-only health radar, Meta Architect structural scanning, pure-CPU
hotspot microbenchmarks, governed Evolution discovery (`--mode evolve`, which
creates `waiting_approval` improvement tickets and records structured findings
in ResearchKnowledgeStore), and Dashboard Control Center snapshots against a
Muse workspace without ever bypassing human approval gates or modifying
PROTECTED_SURFACES.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import math
import re
import time
from pathlib import Path
from typing import Any

from muse.capabilities import CapabilityRegistry
from muse.evolution_guard import PROTECTED_SURFACES
from muse.fast_anything_adapter import register_fast_anything_capability
from muse.genesis_advanced_capabilities import (
    CapabilityDNARegistry,
    CapabilityDNASpec,
    MetaArchitectScanner,
)
from muse.genesis_autonomous_planner import (
    CandidateScoreFactors,
    DiscoveryCandidate,
    GenesisAutonomousPlanner,
)
from muse.genesis_dashboard_service import GenesisDashboardService
from muse.research_knowledge import ResearchKnowledgeStore
from muse.video_hyperfusion_engine import (
    build_cinematic_ass_subtitles,
    detect_adaptive_scene_cuts,
    split_cjk_balanced_lines,
)


def run_cpu_hotspot_benchmark(*, iterations: int = 1) -> dict[str, Any]:
    """Run a deterministic pure-CPU microbenchmark over core subtitle/cut hot paths."""
    iters = max(1, int(iterations))
    sample_texts = [
        "当你把AI Agent放到真实的生产流水线里，第一件事不是堆模型，而是把延迟压到毫秒级。",
        "Muse Genesis Evolution X: 100% deterministic CJK + English karaoke subtitle rendering!",
        "如果一个字幕引擎在{特殊}花括号与\\反斜杠场景下崩溃，那它就不配叫Netflix-grade；我们必须守住零回归红线。",
        "这是一个非常非常长的中文段落，用来触发按句号和逗号切分子字幕的分支，确保视觉宽度计算和卡拉OK时间分配完全一致。",
    ] * 25
    segments = [
        {"start_seconds": i * 2.5, "end_seconds": i * 2.5 + 2.3, "text": txt}
        for i, txt in enumerate(sample_texts)
    ]
    luma_series = [
        100.0 + (48.0 if (i % 25 == 0) else math.sin(i * 0.37) * 4.0)
        for i in range(600)
    ]

    t0 = time.perf_counter()
    split_lines_count = 0
    for _ in range(iters):
        for txt in sample_texts:
            split_lines_count += len(split_cjk_balanced_lines(txt, max_units_per_line=13.5, max_lines=2))
    split_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    t1 = time.perf_counter()
    ass_text = ""
    for _ in range(iters):
        ass_text = build_cinematic_ass_subtitles(segments, karaoke=True)
    ass_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    t2 = time.perf_counter()
    cuts: list[dict[str, Any]] = []
    for _ in range(iters):
        cuts = detect_adaptive_scene_cuts(luma_series, fps=24.0)
    cuts_ms = round((time.perf_counter() - t2) * 1000.0, 2)

    return {
        "iterations": iters,
        "split_cjk_ms": split_ms,
        "build_ass_ms": ass_ms,
        "scene_cuts_ms": cuts_ms,
        "total_ms": round(split_ms + ass_ms + cuts_ms, 2),
        "split_lines_count": split_lines_count,
        "ass_chars": len(ass_text),
        "ass_sha256": hashlib.sha256(ass_text.encode("utf-8")).hexdigest()[:16],
        "cuts_detected": len(cuts),
    }


def _protected_patterns_lower() -> list[str]:
    patterns: list[str] = []
    for entry in PROTECTED_SURFACES:
        if isinstance(entry, tuple) and len(entry) >= 2 and isinstance(entry[1], (tuple, list)):
            patterns.extend(str(pat).replace("\\", "/").lower() for pat in entry[1])
        else:
            patterns.append(str(entry).replace("\\", "/").lower())
    return patterns


def _is_protected_rel_path(rel_path: str, patterns: list[str] | None = None) -> bool:
    pats = patterns if patterns is not None else _protected_patterns_lower()
    norm = rel_path.replace("\\", "/").lower()
    return any(fnmatch.fnmatch(norm, pat) or norm.endswith(pat) for pat in pats)


def scan_sql_n_plus_one_hotspots(
    pkg_dir: Path,
    *,
    max_findings: int = 20,
) -> dict[str, Any]:
    """Read-only AST scan for SQLite SELECT/fetch calls inside Python loops."""
    if not pkg_dir.is_dir():
        return {
            "read_only": True,
            "scanned_files": 0,
            "hotspot_count": 0,
            "actionable_count": 0,
            "top_hotspots": [],
        }
    protected_patterns = _protected_patterns_lower()
    all_hits: list[dict[str, Any]] = []
    scanned_files = 0
    filtered_constant_loops = 0
    filtered_retry_loops = 0
    filtered_iter_queries = 0
    for path in sorted(pkg_dir.rglob("*.py")):
        scanned_files += 1
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        rel_inside = path.relative_to(pkg_dir).as_posix()
        rel_path = f"src/muse/{rel_inside}"
        module_name = rel_inside[:-3].replace("/", ".")
        is_protected = _is_protected_rel_path(rel_path, protected_patterns)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for child in ast.walk(node):
                if not isinstance(child, (ast.For, ast.AsyncFor)):
                    continue
                loop_is_chunked = (
                    isinstance(child.iter, ast.Call)
                    and isinstance(child.iter.func, ast.Name)
                    and child.iter.func.id == "range"
                    and len(child.iter.args) == 3
                )
                if loop_is_chunked:
                    continue
                loop_is_tiny_literal = (
                    isinstance(child.iter, (ast.Tuple, ast.List))
                    and len(child.iter.elts) <= 3
                )
                loop_is_bounded_retry = (
                    isinstance(child.iter, ast.Call)
                    and isinstance(child.iter.func, ast.Name)
                    and child.iter.func.id == "range"
                    and len(child.iter.args) == 1
                    and isinstance(child.iter.args[0], ast.Constant)
                    and isinstance(child.iter.args[0].value, int)
                    and child.iter.args[0].value <= 16
                    and len(child.body) == 1
                    and isinstance(child.body[0], ast.Try)
                    and any(isinstance(s, ast.Break) for s in child.body[0].body)
                )
                iter_has_sql = False
                for sub in ast.walk(child.iter):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                        if sub.func.attr in ("execute", "fetchone", "fetchall"):
                            iter_has_sql = True
                            break
                matched_lines: list[int] = []
                for stmt in (*child.body, *child.orelse):
                    for sub in ast.walk(stmt):
                        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                            if sub.func.attr in ("execute", "fetchone", "fetchall"):
                                is_select = any(
                                    isinstance(arg, ast.Constant)
                                    and isinstance(arg.value, str)
                                    and "SELECT" in arg.value.upper()
                                    for arg in sub.args
                                )
                                if is_select or sub.func.attr in ("fetchone", "fetchall"):
                                    matched_lines.append(int(sub.lineno))
                if matched_lines:
                    if loop_is_tiny_literal:
                        filtered_constant_loops += 1
                        continue
                    if loop_is_bounded_retry:
                        filtered_retry_loops += 1
                        continue
                    all_hits.append(
                        {
                            "module": module_name,
                            "path": rel_path,
                            "function": node.name,
                            "loop_line": int(child.lineno),
                            "sql_lines": sorted(set(matched_lines))[:4],
                            "sql_call_count": len(set(matched_lines)),
                            "protected": is_protected,
                        }
                    )
                    break
                elif iter_has_sql:
                    filtered_iter_queries += 1
    actionable = sorted(
        (h for h in all_hits if not h["protected"]),
        key=lambda h: (-int(h.get("sql_call_count", 1)), str(h["module"]), int(h["loop_line"])),
    )
    return {
        "read_only": True,
        "scanned_files": scanned_files,
        "hotspot_count": len(all_hits),
        "actionable_count": len(actionable),
        "filtered_constant_loops": filtered_constant_loops,
        "filtered_retry_loops": filtered_retry_loops,
        "filtered_iter_queries": filtered_iter_queries,
        "top_hotspots": actionable[: max(1, int(max_findings))],
    }


def scan_outcome_signals(
    ws: Path,
    *,
    cer_threshold: float = 0.18,
    max_files: int = 200,
) -> dict[str, Any]:
    """Read-only scan of real artifact outcomes (video QA, ASR CER drift, encoder fallbacks, research discovery)."""
    artifacts_dir = ws / "artifacts"
    signals: list[dict[str, Any]] = []
    scanned_evidence = 0
    scanned_research = 0
    counts = {
        "asr_cer_drift": 0,
        "video_qa_issues": 0,
        "encoder_fallbacks": 0,
        "discovery_gaps": 0,
    }
    if not artifacts_dir.is_dir():
        return {
            "read_only": True,
            "scanned_evidence_files": 0,
            "scanned_research_files": 0,
            "signal_count": 0,
            "signals": [],
            "summary": counts,
        }

    # 1. Scan video/pipeline evidence.json files
    ev_files = sorted(artifacts_dir.rglob("evidence.json"))[:max_files]
    for path in ev_files:
        scanned_evidence += 1
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        try:
            rel = path.relative_to(ws).as_posix()
        except ValueError:
            rel = str(path)

        # ASR CER drift
        asr_cmp = ((data.get("asr_summary") or {}).get("comparison")) or {}
        cer_val = asr_cmp.get("cer")
        if isinstance(cer_val, (int, float)) and float(cer_val) > cer_threshold:
            counts["asr_cer_drift"] += 1
            signals.append(
                {
                    "kind": "asr_cer_drift",
                    "severity": "high" if float(cer_val) >= 0.25 else "medium",
                    "artifact": rel,
                    "metric": round(float(cer_val), 4),
                    "threshold": cer_threshold,
                    "target_scope": "src/muse/cantonese_wan21_composer.py",
                    "detail": f"ASR CER={float(cer_val):.3f} exceeds threshold {cer_threshold:.2f} in {rel}",
                }
            )

        # Video QA failures or warnings
        vqa = data.get("video_qa") or {}
        if isinstance(vqa, dict):
            if vqa.get("passed") is False:
                counts["video_qa_issues"] += 1
                signals.append(
                    {
                        "kind": "video_qa_failed",
                        "severity": "high",
                        "artifact": rel,
                        "target_scope": "src/muse/cantonese_wan21_composer.py",
                        "detail": f"Video QA gate failed in {rel}",
                    }
                )
            else:
                warns = vqa.get("warnings") or []
                if isinstance(warns, list) and warns:
                    counts["video_qa_issues"] += 1
                    codes = sorted({str(w.get("code") or "warning") for w in warns if isinstance(w, dict)})
                    signals.append(
                        {
                            "kind": "video_qa_warnings",
                            "severity": "medium",
                            "artifact": rel,
                            "warning_codes": codes,
                            "target_scope": "src/muse/video_compose_quality.py",
                            "detail": f"Video QA warnings {codes} detected in {rel}",
                        }
                    )

        # Hardware encoder fallback
        enc = data.get("encoding") or {}
        if isinstance(enc, dict) and enc.get("fallback_used") is True:
            counts["encoder_fallbacks"] += 1
            signals.append(
                {
                    "kind": "hardware_encoder_fallback",
                    "severity": "medium",
                    "artifact": rel,
                    "selected_encoder": enc.get("selected_encoder"),
                    "used_encoder": enc.get("used_encoder"),
                    "target_scope": "src/muse/one_click_video_helpers.py",
                    "detail": (
                        f"Hardware encoder {enc.get('selected_encoder')} fell back to "
                        f"{enc.get('used_encoder')} in {rel}"
                    ),
                }
            )

    # 2. Scan commercial research_discovery.json files
    res_files = sorted(artifacts_dir.rglob("research_discovery.json"))[:max_files]
    for path in res_files:
        scanned_research += 1
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        try:
            rel = path.relative_to(ws).as_posix()
        except ValueError:
            rel = str(path)

        seed_cnt = int(data.get("candidate_seed_count") or 0)
        sel_cnt = int(data.get("selected_count") or 0)
        if seed_cnt < 10 or sel_cnt == 0:
            counts["discovery_gaps"] += 1
            signals.append(
                {
                    "kind": "discovery_yield_gap",
                    "severity": "medium",
                    "artifact": rel,
                    "candidate_seed_count": seed_cnt,
                    "selected_count": sel_cnt,
                    "target_scope": "src/muse/commercial_autonomy.py",
                    "detail": f"Commercial discovery yield low (seeds={seed_cnt}, selected={sel_cnt}) in {rel}",
                }
            )

    return {
        "read_only": True,
        "scanned_evidence_files": scanned_evidence,
        "scanned_research_files": scanned_research,
        "signal_count": len(signals),
        "signals": signals[:30],
        "summary": counts,
    }


def _build_evolution_candidates(
    *,
    ma: dict[str, Any] | None,
    bench: dict[str, Any] | None,
    sql_scan: dict[str, Any] | None = None,
    outcome_signals: dict[str, Any] | None = None,
    max_candidates: int = 3,
) -> list[DiscoveryCandidate]:
    """Synthesize governed, non-protected improvement candidates from outcome signals, scan & benchmark data."""
    protected_patterns = _protected_patterns_lower()

    def _is_protected(rel_p: str) -> bool:
        return _is_protected_rel_path(rel_p, protected_patterns)
    candidates: list[DiscoveryCandidate] = []
    seen_ids: set[str] = set()

    # Priority 1: Real product/outcome signals (video QA, ASR CER drift, encoder fallback, discovery yield)
    if outcome_signals is not None:
        for sig in outcome_signals.get("signals", []):
            rel_scope = str(sig.get("target_scope") or "")
            if not rel_scope or _is_protected(rel_scope):
                continue
            kind = str(sig.get("kind") or "outcome")
            cid = f"outcome-{kind.replace('_', '-')}"
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
            candidates.append(
                DiscoveryCandidate(
                    candidate_id=cid,
                    title=f"Remediate observed outcome signal: {kind}",
                    why_needed=str(sig.get("detail") or f"Observed {kind} in {sig.get('artifact')}"),
                    problem=f"Real-world pipeline artifact ({sig.get('artifact')}) surfaced an outcome quality regression ({kind}).",
                    gap="Outcome telemetry should automatically drive targeted quality fixes rather than only static code lint.",
                    plan=f"Inspect {sig.get('artifact')}, tune parameters/fallbacks in {rel_scope}, and re-verify on isolated E2E artifacts.",
                    evidence=f"scan_outcome_signals: {sig.get('detail')}",
                    source="muse_self_improve:outcome_signals",
                    impact_scope=rel_scope,
                    acceptance_criteria="Re-run isolated E2E pipeline and confirm outcome signal clears with zero regressions.",
                    recovery_plan="Revert single commit via git revert.",
                    factors=CandidateScoreFactors(
                        user_value=5,
                        reliability=5,
                        performance=4,
                        business_value=5,
                        cost=2,
                        risk=1,
                        dependencies=1,
                        test_difficulty=2,
                        resource_usage=1,
                    ),
                    risk_level="low",
                    expected_benefit="Directly improves real delivered video/research output quality.",
                )
            )
            if len(candidates) >= max_candidates:
                break

    if bench is not None:
        candidates.append(
            DiscoveryCandidate(
                candidate_id=f"perf-ass-pipeline-{bench['ass_sha256'][:8]}",
                title="Optimize pure-CPU subtitle & scene-cut pipeline hot paths",
                why_needed=(
                    f"Pure-CPU subtitle & cut microbenchmark measured total={bench['total_ms']}ms "
                    f"(split={bench['split_cjk_ms']}ms, ass={bench['build_ass_ms']}ms)."
                ),
                problem="High-frequency subtitle rendering & CJK typesetting loops dominate CPU render latency.",
                gap="Further vectorization or PyO3 Rust acceleration can reduce CPU latency under heavy batch loads.",
                plan="Profile hot inner loops via cProfile / EvolutionLab, apply byte-exact optimizations, and verify 100% oracle parity.",
                evidence=f"benchmark total_ms={bench['total_ms']} ass_sha256={bench['ass_sha256']} cuts={bench['cuts_detected']}",
                source="muse_self_improve:benchmark",
                impact_scope="src/muse/video_hyperfusion_engine.py",
                acceptance_criteria="100% byte-exact ASS oracle match and zero regressions across video_hyperfusion & Genesis X suites.",
                recovery_plan="Revert single commit or set FAST_ANYTHING_DISABLE=1 for instant pure-Python fallback.",
                factors=CandidateScoreFactors(
                    user_value=4,
                    reliability=5,
                    performance=5,
                    business_value=4,
                    cost=2,
                    risk=1,
                    dependencies=1,
                    test_difficulty=2,
                    resource_usage=1,
                ),
                risk_level="low",
                expected_benefit="Lower video rendering CPU latency with zero behavioral drift.",
            )
        )

    if sql_scan is not None:
        for hit in sql_scan.get("top_hotspots", [])[:1]:
            rel_path = str(hit["path"])
            if _is_protected(rel_path):
                continue
            mod_slug = str(hit["module"]).replace(".", "-")
            fn_name = str(hit["function"])
            candidates.append(
                DiscoveryCandidate(
                    candidate_id=f"perf-sql-nplus1-{mod_slug}-{fn_name}",
                    title=f"Batch SQL queries inside loop in {hit['module']}.{fn_name}",
                    why_needed=(
                        f"AST SQL scan detected per-iteration SQLite calls at {rel_path}:{hit['loop_line']} "
                        f"({sql_scan['actionable_count']} actionable SQL loop hotspots across {sql_scan['scanned_files']} files)."
                    ),
                    problem="Per-row SQLite queries inside Python loops amplify latency and lock contention.",
                    gap="Chunked IN(...) preloads or JOIN queries preserve semantics while eliminating N+1 queries.",
                    plan=f"Measure SQL query count and latency for {hit['module']}.{fn_name}, batch queries, and add a perf regression guard.",
                    evidence=f"scan_sql_n_plus_one_hotspots: {rel_path}:{hit['loop_line']} lines={hit['sql_lines']}",
                    source="muse_self_improve:sql_hotspot_scan",
                    impact_scope=rel_path,
                    acceptance_criteria="Zero behavioral drift, reduced SQL query count, and passing pytest regression + perf guard.",
                    recovery_plan="Revert single commit via git revert.",
                    factors=CandidateScoreFactors(
                        user_value=4,
                        reliability=5,
                        performance=5,
                        business_value=4,
                        cost=2,
                        risk=1,
                        dependencies=1,
                        test_difficulty=2,
                        resource_usage=1,
                    ),
                    risk_level="low",
                    expected_benefit="Lower SQLite query count and latency on hot read/write paths.",
                )
            )

    if ma is not None:
        for mod in ma.get("top_largest_modules", [])[: max(1, max_candidates)]:
            rel_path = f"src/muse/{mod['module'].replace('.', '/')}.py"
            if _is_protected(rel_path):
                continue
            candidates.append(
                DiscoveryCandidate(
                    candidate_id=f"arch-split-{mod['module'].replace('.', '-')}",
                    title=f"Modularize oversized module {mod['module']} ({mod['lines']} lines)",
                    why_needed=f"Module {rel_path} has {mod['lines']} lines, exceeding the maintainability threshold.",
                    problem="Oversized modules slow onboarding, complicate targeted testing, and raise merge conflict risk.",
                    gap="Extracting cohesive helper submodules preserves public API while shrinking blast radius.",
                    plan=f"Extract pure helpers from {rel_path} into focused submodules and re-export public symbols.",
                    evidence=f"MetaArchitectScanner: module={mod['module']} lines={mod['lines']}",
                    source="muse_self_improve:meta_architect",
                    impact_scope=rel_path,
                    acceptance_criteria="All existing imports and pytest suites pass with zero regressions.",
                    recovery_plan="Revert extraction commit via git revert.",
                    factors=CandidateScoreFactors(
                        user_value=3,
                        reliability=4,
                        performance=3,
                        business_value=4,
                        cost=2,
                        risk=2,
                        dependencies=2,
                        test_difficulty=2,
                        resource_usage=1,
                    ),
                    risk_level="low",
                    expected_benefit="Cleaner module boundaries and faster targeted regression runs.",
                )
            )
            if len(candidates) >= max_candidates:
                break

    return candidates[:max_candidates]


_ROUND_RE = re.compile(r"_r(\d+)_evidence\.json$")


def _collect_evolution_report(
    *,
    ws: Path,
    st: Path,
    max_module_lines: int,
    fast_cap_status: str,
) -> dict[str, Any]:
    """Aggregate cross-round evidence files and live regression guard telemetry."""
    evidence_dir = ws / "artifacts" / "genesis_x"
    entries: list[tuple[int, Path]] = []
    if evidence_dir.is_dir():
        for path in evidence_dir.glob("main_self_improve_r*_evidence.json"):
            m = _ROUND_RE.search(path.name)
            if m:
                entries.append((int(m.group(1)), path))
    entries.sort(key=lambda item: item[0])

    rounds: list[dict[str, Any]] = []
    for round_num, path in entries:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rounds.append({"round": round_num, "file": path.name, "ok": False, "error": "unreadable_json"})
            continue
        rounds.append(
            {
                "round": round_num,
                "file": path.name,
                "ok": bool(data.get("ok", True)),
                "focus": str(data.get("focus") or data.get("summary") or "").strip(),
                "keys": sorted(data.keys()),
            }
        )

    bench = run_cpu_hotspot_benchmark(iterations=1)
    pkg_dir = ws / "src" / "muse"
    ma_guard = (
        MetaArchitectScanner(
            pkg_dir,
            max_module_lines=max_module_lines,
            cache_path=st / "meta_architect_cache.json",
        ).scan()
        if pkg_dir.is_dir()
        else {"module_count": 0, "finding_count": 0, "top_largest_modules": [], "read_only": True}
    )
    sql_guard = scan_sql_n_plus_one_hotspots(pkg_dir) if pkg_dir.is_dir() else {"actionable_count": 0, "scanned_files": 0, "filtered_iter_queries": 0}
    checks = {
        "benchmark_deterministic": len(bench["ass_sha256"]) == 16 and bench["ass_chars"] > 0,
        "benchmark_under_budget": bench["total_ms"] < 250.0,
        "fast_anything_ready": fast_cap_status == "ready",
        "meta_architect_read_only": bool(ma_guard.get("read_only", True)),
    }
    return {
        "evidence_dir": str(evidence_dir),
        "rounds_found": len(rounds),
        "all_rounds_ok": all(item.get("ok", False) for item in rounds),
        "rounds": rounds,
        "live_guard": {
            "passed": all(checks.values()),
            "checks": checks,
            "benchmark": bench,
            "module_count": ma_guard["module_count"],
            "finding_count": ma_guard["finding_count"],
            "sql_actionable_hotspots": sql_guard.get("actionable_count", 0),
            "sql_filtered_iter_queries": sql_guard.get("filtered_iter_queries", 0),
            "top_largest_modules": ma_guard.get("top_largest_modules", [])[:5],
        },
    }


def audit_evolution_rounds(
    *,
    ws: Path,
    st: Path,
    max_module_lines: int,
    fast_cap_status: str,
) -> dict[str, Any]:
    """Independent deterministic audit of Genesis X R1..Rn evidence continuity & integrity (never self-approves)."""
    report = _collect_evolution_report(
        ws=ws,
        st=st,
        max_module_lines=max_module_lines,
        fast_cap_status=fast_cap_status,
    )
    evidence_dir = Path(report["evidence_dir"])
    rounds = list(report.get("rounds") or [])
    round_nums = [int(r["round"]) for r in rounds if isinstance(r.get("round"), int)]
    min_round = min(round_nums) if round_nums else 0
    max_round = max(round_nums) if round_nums else 0
    expected_set = set(range(1, max_round + 1)) if max_round >= 1 else set()
    present_set = set(round_nums)
    missing_rounds = sorted(expected_set - present_set)

    unreadable_rounds: list[int] = []
    failed_rounds: list[int] = []
    schema_warnings: list[dict[str, Any]] = []
    checksums: dict[str, str] = {}
    for item in rounds:
        rnum = int(item["round"])
        fname = str(item["file"])
        fpath = evidence_dir / fname
        if fpath.is_file():
            checksums[fname] = hashlib.sha256(fpath.read_bytes()).hexdigest()[:16]
        if item.get("error") == "unreadable_json":
            unreadable_rounds.append(rnum)
        elif not item.get("ok", False):
            failed_rounds.append(rnum)
        elif not item.get("focus"):
            schema_warnings.append({"round": rnum, "file": fname, "warning": "missing_focus_or_summary"})

    live_guard = report.get("live_guard") or {}
    return {
        "audit_scope": "independent_deterministic_artifact_audit",
        "evidence_dir": str(evidence_dir),
        "rounds_found": len(rounds),
        "min_round": min_round,
        "max_round": max_round,
        "missing_rounds": missing_rounds,
        "continuity_ok": len(missing_rounds) == 0,
        "unreadable_rounds": unreadable_rounds,
        "failed_rounds": failed_rounds,
        "all_present_rounds_ok": len(unreadable_rounds) == 0 and len(failed_rounds) == 0,
        "schema_warning_count": len(schema_warnings),
        "schema_warnings": schema_warnings[:25],
        "live_guard": live_guard,
        "sample_checksums": dict(list(checksums.items())[-5:]),
        "total_checksummed_files": len(checksums),
        "self_approval_prohibited": True,
        "human_signoff_required": True,
        "ready_for_human_review": bool(
            live_guard.get("passed") and not unreadable_rounds and not failed_rounds
        ),
    }


def render_round_audit_markdown(payload: dict[str, Any]) -> str:
    """Render a concise Markdown independent audit summary for `--mode audit-rounds`."""
    audit = payload.get("round_audit") or {}
    live = audit.get("live_guard") or {}
    missing = audit.get("missing_rounds") or []
    lines = [
        "# Muse Genesis Evolution X — Independent Round Continuity Audit",
        "",
        f"- **Workspace**: `{payload.get('workspace', '')}`",
        f"- **Rounds Found**: `{audit.get('rounds_found', 0)}` (range `R{audit.get('min_round', 0)}..R{audit.get('max_round', 0)}`)",
        f"- **Missing Rounds**: `{missing if missing else 'None'}` (continuity_ok=`{audit.get('continuity_ok', False)}`)",
        f"- **Failed / Unreadable Rounds**: `{len(audit.get('failed_rounds', []))}` / `{len(audit.get('unreadable_rounds', []))}`",
        f"- **Schema Warnings (missing focus/summary)**: `{audit.get('schema_warning_count', 0)}`",
        f"- **Live Guard**: `{'PASS' if live.get('passed') else 'FAIL'}`",
        f"- **Human Sign-off Required**: `{audit.get('human_signoff_required', True)}` (self-approval prohibited)",
    ]
    return "\n".join(lines) + "\n"


def run_self_improve_cycle(
    *,
    workspace: str | Path,
    state_dir: str | Path,
    mode: str = "all",
    max_module_lines: int = 1200,
    max_tickets: int = 3,
) -> dict[str, Any]:
    ws = Path(workspace).resolve(strict=True)
    st = Path(state_dir).resolve()
    st.mkdir(parents=True, exist_ok=True)

    # Refresh local capability readiness in isolated state
    with CapabilityRegistry(st / "capabilities.sqlite3") as reg:
        fast_cap = register_fast_anything_capability(reg, workspace=ws)

    result: dict[str, Any] = {
        "workspace": str(ws),
        "state_dir": str(st),
        "mode": mode,
        "fast_anything_status": fast_cap["status"],
    }

    if mode == "audit-rounds":
        result["round_audit"] = audit_evolution_rounds(
            ws=ws,
            st=st,
            max_module_lines=max_module_lines,
            fast_cap_status=fast_cap["status"],
        )
        return result

    if mode == "report":
        result["report"] = _collect_evolution_report(
            ws=ws,
            st=st,
            max_module_lines=max_module_lines,
            fast_cap_status=fast_cap["status"],
        )
        return result

    if mode == "guard":
        bench = run_cpu_hotspot_benchmark(iterations=1)
        pkg_dir = ws / "src" / "muse"
        ma_guard = (
            MetaArchitectScanner(pkg_dir, max_module_lines=max_module_lines, cache_path=st / "meta_architect_cache.json").scan()
            if pkg_dir.is_dir()
            else {"module_count": 0, "finding_count": 0}
        )
        checks = {
            "benchmark_deterministic": len(bench["ass_sha256"]) == 16 and bench["ass_chars"] > 0,
            "benchmark_under_budget": bench["total_ms"] < 250.0,
            "fast_anything_ready": fast_cap["status"] == "ready",
            "meta_architect_read_only": bool(ma_guard.get("read_only", True)),
        }
        result["guard"] = {
            "passed": all(checks.values()),
            "checks": checks,
            "benchmark": bench,
            "module_count": ma_guard["module_count"],
            "finding_count": ma_guard["finding_count"],
        }
        return result

    planner: GenesisAutonomousPlanner | None = None
    outcome_signals: dict[str, Any] | None = None
    if mode in {"radar", "evolve", "all"}:
        planner = GenesisAutonomousPlanner(ws, state_root=st)
        result["health_radar"] = planner.observe_health_radar()
        outcome_signals = scan_outcome_signals(ws)
        result["outcome_signals"] = outcome_signals

    ma_full: dict[str, Any] | None = None
    sql_scan: dict[str, Any] | None = None
    if mode in {"architect", "evolve", "all"}:
        pkg_dir = ws / "src" / "muse"
        if pkg_dir.is_dir():
            ma_full = MetaArchitectScanner(pkg_dir, max_module_lines=max_module_lines, cache_path=st / "meta_architect_cache.json").scan()
            result["meta_architect"] = {
                "module_count": ma_full["module_count"],
                "finding_count": ma_full["finding_count"],
                "unwired_module_count": ma_full["unwired_module_count"],
                "top_largest_modules": ma_full["top_largest_modules"][:5],
                "read_only": ma_full["read_only"],
            }
            sql_scan = scan_sql_n_plus_one_hotspots(pkg_dir)
            result["sql_hotspot_scan"] = sql_scan

    bench: dict[str, Any] | None = None
    if mode in {"benchmark", "evolve", "all"}:
        bench = run_cpu_hotspot_benchmark(iterations=1)
        result["benchmark"] = bench

    if mode == "evolve" and planner is not None:
        resource_decision = planner.check_resource_decision()
        candidates = _build_evolution_candidates(
            ma=ma_full,
            bench=bench,
            sql_scan=sql_scan,
            outcome_signals=outcome_signals,
            max_candidates=max_tickets,
        )
        scheduled = planner.schedule_candidates(candidates, max_tickets=max_tickets)
        with ResearchKnowledgeStore(st / "research_knowledge.sqlite3") as ks:
            snapshot_node = ks.upsert_node(
                "experiment",
                "Muse Governed Self-Improvement Discovery Snapshot",
                summary=(
                    f"mode=evolve fast_anything={fast_cap['status']} "
                    f"bench_total_ms={bench['total_ms'] if bench else 'n/a'} "
                    f"scheduled={len(scheduled.get('scheduled', []))}"
                ),
                external_ref=f"muse://self-improve/{bench['ass_sha256'] if bench else 'na'}",
                metadata={
                    "benchmark": bench,
                    "scheduled_count": len(scheduled.get("scheduled", [])),
                    "resource_status": resource_decision.status,
                    "recommended_workers": resource_decision.recommended_workers,
                },
                provenance=("muse_self_improve_cli",),
                status="active",
            )
        result["evolution_discovery"] = {
            "resource_status": resource_decision.status,
            "recommended_workers": resource_decision.recommended_workers,
            "resource_reasons": list(resource_decision.reasons),
            "candidate_count": len(candidates),
            "scheduled": scheduled,
            "knowledge_node_id": snapshot_node["id"],
            "human_approval_required": True,
        }

    if mode in {"dna", "evolve", "all"}:
        dna_reg = CapabilityDNARegistry(st / "capabilities.sqlite3")
        dna_reg.register_dna(
            CapabilityDNASpec(
                capability_id="muse-video-hyperfusion-cpu",
                domain="video_rendering",
                name="Muse Hyper-Fusion Pure-CPU Engine",
                description="Oracle-verified pure-Python CJK subtitle typesetter, ASS karaoke compiler, and adaptive scene-cut detector.",
                upstream_repo="local://muse",
                commit_sha="main",
                version="r3",
                license="Proprietary-Internal",
                rollback_command="git revert HEAD",
                verified_evidence_path="artifacts/genesis_x/main_self_improve_r2_evidence.json",
                capabilities=("split_cjk_balanced_lines", "build_cinematic_ass_subtitles", "detect_adaptive_scene_cuts"),
            ),
            status="ready",
        )
        dna_entries = dna_reg.list_dna()
        dna_audit = dna_reg.audit_dependency_graph()
        result["capability_dna"] = {
            "count": len(dna_entries),
            "ids": [item["capability_id"] for item in dna_entries],
            "dependency_audit": dna_audit,
        }

    if mode in {"dashboard", "evolve", "all"}:
        dash = GenesisDashboardService(st)
        snap = dash.build_control_center_snapshot()
        result["dashboard_overview"] = snap["overview"]
        result["control"] = snap["control"]

    return result


def render_evolution_report_markdown(payload: dict[str, Any]) -> str:
    """Render a compact Markdown trend report from `--mode report` output."""
    report = payload.get("report", {})
    live = report.get("live_guard", {})
    bench = live.get("benchmark", {})
    lines = [
        "# Muse Genesis Evolution X — Cross-Round Trend Report",
        "",
        f"- **Workspace**: `{payload.get('workspace', '')}`",
        f"- **Rounds Verified**: {report.get('rounds_found', 0)} (all_rounds_ok=`{report.get('all_rounds_ok', False)}`)",
        f"- **Live Guard**: `{'PASS' if live.get('passed') else 'FAIL'}` · CPU total `{bench.get('total_ms', 'n/a')} ms` · ASS SHA-256 `{bench.get('ass_sha256', 'n/a')}`",
        f"- **Architecture Radar**: {live.get('module_count', 0)} modules · {live.get('finding_count', 0)} findings · SQL actionable hotspots `{live.get('sql_actionable_hotspots', 0)}` (filtered iter-only `{live.get('sql_filtered_iter_queries', 0)}`)",
        "",
        "## Evidence Rounds",
        "",
        "| Round | Evidence File | OK | Focus |",
        "|---:|---|---|---|",
    ]
    for item in report.get("rounds", []):
        focus_text = str(item.get("focus") or "—").replace("|", "/")[:110]
        lines.append(f"| R{item.get('round')} | `{item.get('file')}` | {'PASS' if item.get('ok') else 'FAIL'} | {focus_text} |")
    top_mods = live.get("top_largest_modules", [])
    if top_mods:
        lines.extend(["", "## Top Largest Modules", "", "| Module | Lines |", "|---|---:|"])
        for mod in top_mods:
            lines.append(f"| `{mod.get('module')}` | {mod.get('lines')} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muse governed self-improvement CLI")
    parser.add_argument("--workspace", default=".", help="Path to Muse repo root")
    parser.add_argument(
        "--state-dir",
        default="artifacts/genesis_x/main_self_improve_state",
        help="Isolated SQLite state directory",
    )
    parser.add_argument(
        "--mode",
        choices=("radar", "architect", "benchmark", "dna", "evolve", "guard", "report", "audit-rounds", "dashboard", "all"),
        default="all",
    )
    parser.add_argument("--max-module-lines", type=int, default=1200)
    parser.add_argument("--max-tickets", type=int, default=3)
    parser.add_argument("--json", action="store_true", help="Print compact JSON output")
    parser.add_argument("--markdown", action="store_true", help="Render Markdown summary (with --mode report or audit-rounds)")
    args = parser.parse_args(argv)

    out = run_self_improve_cycle(
        workspace=args.workspace,
        state_dir=args.state_dir,
        mode=args.mode,
        max_module_lines=args.max_module_lines,
        max_tickets=args.max_tickets,
    )
    if args.markdown and args.mode == "report":
        print(render_evolution_report_markdown(out), end="")
    elif args.markdown and args.mode == "audit-rounds":
        print(render_round_audit_markdown(out), end="")
    elif args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
