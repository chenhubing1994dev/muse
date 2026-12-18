"""Deterministic DAG wave planner and GPU-serial / CPU-parallel batch scheduler.

Pure library slice aligned with `docs/design/MUSE_PLANNER_SCHEDULER.md`:
- Muse Commander remains the sole scheduling, approval, and persistence authority.
- Never writes TaskQueue, never dispatches, never retries, and never calls an LLM.
- Fails closed when GPU state is UNKNOWN or BUSY, or when a skill is blocked/unregistered.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence


class GpuState(str, Enum):
    FREE = "free"
    BUSY = "busy"
    UNKNOWN = "unknown"


class ResourceKind(str, Enum):
    CPU = "cpu"
    IO = "io"
    NETWORK = "network"
    GPU = "gpu"


class CostKind(str, Enum):
    LOCAL_FREE = "local_free"
    CLOUD_PAID = "cloud_paid"


_RESOURCE_MAP: dict[str, ResourceKind] = {
    "cpu": ResourceKind.CPU,
    "io": ResourceKind.IO,
    "network": ResourceKind.NETWORK,
    "gpu": ResourceKind.GPU,
}
_COST_MAP: dict[str, CostKind] = {
    "local_free": CostKind.LOCAL_FREE,
    "cloud_paid": CostKind.CLOUD_PAID,
}


@dataclass(frozen=True)
class SkillSpec:
    skill_id: str
    resource: ResourceKind = ResourceKind.CPU
    cost: CostKind = CostKind.LOCAL_FREE
    blocked_reason: str | None = None


@dataclass(frozen=True)
class PlanStep:
    key: str
    skill: str
    depends_on: tuple[str, ...] = ()
    payload: Mapping[str, Any] = field(default_factory=dict)
    risk: str = "low"


@dataclass(frozen=True)
class Plan:
    plan_id: str
    steps: tuple[PlanStep, ...]


@dataclass(frozen=True)
class ResourceSnapshot:
    cpu_slots_free: int
    gpu: GpuState = GpuState.UNKNOWN


class PlanError(ValueError):
    """Structured validation error matching the C2 planner contract."""

    def __init__(self, code: str, message: str, *, details: Mapping[str, Any] | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.details = dict(details or {})


def validate_plan(plan: Plan, registry: Mapping[str, SkillSpec]) -> list[list[str]]:
    """Validate a DAG plan and return deterministic topological execution waves.

    Enforces:
    1. Unique step keys (`DuplicateKey`).
    2. All dependencies exist (`MissingDependency`).
    3. Every skill is registered (`UnknownSkill`) and unblocked (`SkillBlocked`).
    4. Graph is acyclic via Kahn's algorithm (`Cycle`).
    """
    steps_by_key: dict[str, PlanStep] = {}
    for step in plan.steps:
        if not isinstance(step.key, str) or not step.key.strip():
            raise PlanError("InvalidKey", "step key must be a non-empty string")
        if step.key in steps_by_key:
            raise PlanError("DuplicateKey", f"duplicate step key: {step.key}", details={"key": step.key})
        steps_by_key[step.key] = step

    for step in plan.steps:
        spec = registry.get(step.skill)
        if spec is None:
            raise PlanError(
                "UnknownSkill",
                f"skill not registered: {step.skill}",
                details={"step": step.key, "skill": step.skill},
            )
        if spec.blocked_reason:
            raise PlanError(
                "SkillBlocked",
                f"skill {step.skill} is blocked: {spec.blocked_reason}",
                details={"step": step.key, "skill": step.skill, "reason": spec.blocked_reason},
            )
        for dep in step.depends_on:
            if dep not in steps_by_key:
                raise PlanError(
                    "MissingDependency",
                    f"step {step.key} depends on missing step {dep}",
                    details={"step": step.key, "dep": dep},
                )

    in_degree: dict[str, int] = {key: 0 for key in steps_by_key}
    dependents: dict[str, list[str]] = {key: [] for key in steps_by_key}
    for key, step in steps_by_key.items():
        unique_deps = set(step.depends_on)
        in_degree[key] = len(unique_deps)
        for dep in unique_deps:
            dependents[dep].append(key)

    waves: list[list[str]] = []
    ready = sorted(key for key, deg in in_degree.items() if deg == 0)
    visited = 0

    while ready:
        wave = list(ready)
        waves.append(wave)
        visited += len(wave)
        next_ready: list[str] = []
        for key in wave:
            for child in dependents[key]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    next_ready.append(child)
        ready = sorted(next_ready)

    if visited != len(steps_by_key):
        cycle_nodes = sorted(key for key, deg in in_degree.items() if deg > 0)
        raise PlanError(
            "Cycle",
            f"plan contains dependency cycle among: {', '.join(cycle_nodes)}",
            details={"nodes": cycle_nodes},
        )

    return waves


def next_batch(
    ready: Sequence[PlanStep],
    registry: Mapping[str, SkillSpec],
    resources: ResourceSnapshot,
    hard_cap: int,
) -> list[str]:
    """Select the next deterministic batch of step keys obeying GPU-serial / CPU-parallel rules.

    Rules:
    - Evaluated in sorted `step.key` order.
    - `CostKind.CLOUD_PAID` skills are never selected automatically.
    - Unregistered or blocked skills are skipped fail-closed.
    - `ResourceKind.GPU`: at most 1 step per batch, and only when `resources.gpu == GpuState.FREE`.
    - `ResourceKind.CPU` / `IO` / `NETWORK`: capped by `max(0, min(resources.cpu_slots_free, hard_cap))`.
    """
    cpu_budget = max(0, min(int(resources.cpu_slots_free), int(hard_cap)))
    gpu_used = False
    cpu_used = 0
    selected: list[str] = []

    for step in sorted(ready, key=lambda item: item.key):
        spec = registry.get(step.skill)
        if spec is None or spec.blocked_reason:
            continue
        if spec.cost is CostKind.CLOUD_PAID:
            continue
        if spec.resource is ResourceKind.GPU:
            if resources.gpu is GpuState.FREE and not gpu_used:
                selected.append(step.key)
                gpu_used = True
            continue
        # CPU, IO, and NETWORK share the bounded CPU slot budget.
        if cpu_used < cpu_budget:
            selected.append(step.key)
            cpu_used += 1

    return selected


def simulate_execution(
    plan: Plan,
    registry: Mapping[str, SkillSpec],
    resources: ResourceSnapshot,
    hard_cap: int = 32,
) -> dict[str, Any]:
    """Simulate full multi-round execution respecting dependencies, GPU-serial, and CPU caps.

    Pure and deterministic: stops cleanly when no further runnable step can make progress
    (e.g., GPU is busy/unknown, CPU budget is 0, or remaining steps depend on excluded paid steps).
    """
    steps_by_key = {step.key: step for step in plan.steps}
    pending = set(steps_by_key)
    completed: set[str] = set()
    batches: list[dict[str, Any]] = []

    while pending:
        ready = [
            steps_by_key[k]
            for k in sorted(pending)
            if all(dep in completed for dep in steps_by_key[k].depends_on)
        ]
        batch_keys = next_batch(ready, registry, resources, hard_cap=hard_cap)
        if not batch_keys:
            break
        gpu_in_batch = [k for k in batch_keys if registry[steps_by_key[k].skill].resource is ResourceKind.GPU]
        batches.append(
            {
                "round": len(batches) + 1,
                "steps": batch_keys,
                "uses_gpu": bool(gpu_in_batch),
            }
        )
        for k in batch_keys:
            pending.remove(k)
            completed.add(k)

    return {
        "execution_batches": batches,
        "deferred_steps": sorted(pending),
        "estimated_rounds": len(batches),
    }


def _build_bottlenecks(
    *,
    waves: Sequence[Sequence[str]],
    gpu_steps: Sequence[str],
    paid_steps: Sequence[str],
    deferred_steps: Sequence[str],
    critical_path: Sequence[str],
    total_steps: int,
    resources: ResourceSnapshot,
    hard_cap: int,
) -> list[str]:
    """Produce concise, actionable scheduling bottleneck hints."""
    hints: list[str] = []
    if gpu_steps and resources.gpu is not GpuState.FREE:
        hints.append(
            f"GPU 当前为 {resources.gpu.value}，{len(gpu_steps)} 个 GPU 步骤将保持保守阻断"
        )
    elif len(gpu_steps) > 1:
        hints.append(f"存在 {len(gpu_steps)} 个 GPU 步骤，已按串行保护拆为多轮执行")
    cpu_budget = max(0, min(int(resources.cpu_slots_free), int(hard_cap)))
    if cpu_budget == 0 and total_steps > len(gpu_steps):
        hints.append("CPU 可用槽位或单批上限为 0，CPU/IO/NET 步骤无法启动")
    elif any(len(w) > cpu_budget for w in waves):
        hints.append(f"部分波次宽度超过单批预算 ({cpu_budget})，将自动分批执行")
    if paid_steps:
        hints.append(f"已自动排除 {len(paid_steps)} 个云端付费步骤（需人工授权后单独执行）")
    if total_steps >= 3 and len(critical_path) / total_steps >= 0.75:
        hints.append(
            f"关键路径占总步数 {len(critical_path)}/{total_steps}，建议拆解长串行链路提升并发"
        )
    if deferred_steps and not hints:
        hints.append(f"有 {len(deferred_steps)} 个步骤因前置依赖未满足而暂缓")
    return hints


def build_execution_plan_summary(
    plan: Plan,
    registry: Mapping[str, SkillSpec],
    resources: ResourceSnapshot,
    hard_cap: int = 32,
) -> dict[str, Any]:
    """Return a read-only structured summary of DAG waves, resource mix, and first runnable batch.

    Designed for Commander previews, dashboards, and CLI status output without executing
    or queuing any work.
    """
    waves = validate_plan(plan, registry)
    steps_by_key = {step.key: step for step in plan.steps}
    gpu_steps: list[str] = []
    cpu_steps: list[str] = []
    paid_steps: list[str] = []
    for step in sorted(plan.steps, key=lambda item: item.key):
        spec = registry[step.skill]
        if spec.cost is CostKind.CLOUD_PAID:
            paid_steps.append(step.key)
        if spec.resource is ResourceKind.GPU:
            gpu_steps.append(step.key)
        else:
            cpu_steps.append(step.key)

    # Compute deterministic longest dependency chain (critical path) across validated waves.
    best_len: dict[str, int] = {}
    best_prev: dict[str, str | None] = {}
    for wave in waves:
        for key in wave:
            step = steps_by_key[key]
            cur_len = 1
            cur_prev: str | None = None
            for dep in sorted(step.depends_on):
                cand = best_len.get(dep, 0) + 1
                if cand > cur_len:
                    cur_len = cand
                    cur_prev = dep
            best_len[key] = cur_len
            best_prev[key] = cur_prev

    critical_path: list[str] = []
    if best_len:
        node: str | None = min(best_len, key=lambda k: (-best_len[k], k))
        while node is not None:
            critical_path.append(node)
            node = best_prev[node]
        critical_path.reverse()

    max_wave_width = max((len(wave) for wave in waves), default=0)
    parallelism_ratio = round(len(plan.steps) / len(waves), 2) if waves else 0.0
    gpu_serial_rounds = len(gpu_steps)

    first_wave_steps = [steps_by_key[k] for k in waves[0]] if waves else []
    first_batch = next_batch(first_wave_steps, registry, resources, hard_cap=hard_cap)
    sim = simulate_execution(plan, registry, resources, hard_cap=hard_cap)
    bottlenecks = _build_bottlenecks(
        waves=waves,
        gpu_steps=gpu_steps,
        paid_steps=paid_steps,
        deferred_steps=sim["deferred_steps"],
        critical_path=critical_path,
        total_steps=len(plan.steps),
        resources=resources,
        hard_cap=hard_cap,
    )
    return {
        "plan_id": plan.plan_id,
        "total_steps": len(plan.steps),
        "wave_count": len(waves),
        "waves": waves,
        "gpu_steps": gpu_steps,
        "cpu_steps": cpu_steps,
        "paid_excluded_steps": paid_steps,
        "gpu_state": resources.gpu.value,
        "cpu_slots_free": int(resources.cpu_slots_free),
        "hard_cap": int(hard_cap),
        "first_runnable_batch": first_batch,
        "critical_path": critical_path,
        "max_wave_width": max_wave_width,
        "parallelism_ratio": parallelism_ratio,
        "gpu_serial_rounds": gpu_serial_rounds,
        "execution_batches": sim["execution_batches"],
        "deferred_steps": sim["deferred_steps"],
        "estimated_rounds": sim["estimated_rounds"],
        "bottlenecks": bottlenecks,
    }


def preview_plan_payload(
    payload: Mapping[str, Any],
    *,
    cpu_slots: int = 4,
    gpu_state: str = "unknown",
    hard_cap: int = 32,
) -> dict[str, Any]:
    """Parse a JSON-compatible plan dict and return its read-only wave/batch summary."""
    steps_raw = payload.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise PlanError("EmptyPlan", "plan must include a non-empty 'steps' list")
    res_map = _RESOURCE_MAP
    cost_map = _COST_MAP
    steps: list[PlanStep] = []
    registry: dict[str, SkillSpec] = {}
    for item in steps_raw:
        if not isinstance(item, Mapping):
            raise PlanError("InvalidStep", "each plan step must be an object")
        key = str(item.get("key", "")).strip()
        skill_id = str(item.get("skill") or key)
        deps_raw = item.get("depends_on") or ()
        if not isinstance(deps_raw, (list, tuple)):
            raise PlanError("InvalidDependency", f"step '{key}' depends_on must be a list")
        deps = tuple(str(d) for d in deps_raw)
        steps.append(PlanStep(key=key, skill=skill_id, depends_on=deps))
        registry[skill_id] = SkillSpec(
            skill_id=skill_id,
            resource=res_map.get(str(item.get("resource", "cpu")).strip().lower(), ResourceKind.CPU),
            cost=cost_map.get(str(item.get("cost", "local_free")).strip().lower(), CostKind.LOCAL_FREE),
            blocked_reason=str(item["blocked_reason"]) if item.get("blocked_reason") else None,
        )
    gpu_key = str(gpu_state).strip().lower()
    if gpu_key not in ("free", "busy", "unknown"):
        raise PlanError("InvalidGpuState", f"gpu_state must be free, busy, or unknown (got {gpu_state!r})")
    plan = Plan(plan_id=str(payload.get("plan_id") or "preview"), steps=tuple(steps))
    resources = ResourceSnapshot(cpu_slots_free=int(cpu_slots), gpu=GpuState(gpu_key))
    return build_execution_plan_summary(plan, registry, resources, hard_cap=int(hard_cap))


def main(argv: Sequence[str] | None = None) -> int:
    """Read-only CLI preview for DAG execution waves and GPU/CPU batch scheduling."""
    import argparse
    import json
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(
        prog="muse plan-preview",
        description="Preview deterministic DAG execution waves and first runnable batch (read-only).",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("plan_file", nargs="?", help="Path to a JSON plan file.")
    source.add_argument("--stdin", action="store_true", help="Read JSON plan from stdin.")
    parser.add_argument("--cpu-slots", type=int, default=4, help="Available CPU/IO/Network slots (default: 4).")
    parser.add_argument(
        "--gpu-state",
        choices=("free", "busy", "unknown"),
        default="unknown",
        help="Measured GPU state; defaults to unknown (fail-closed).",
    )
    parser.add_argument("--hard-cap", type=int, default=32, help="Max CPU-class steps per batch (default: 32).")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    raw = sys.stdin.read() if args.stdin else Path(args.plan_file).read_text(encoding="utf-8")
    payload = json.loads(raw)
    try:
        summary = preview_plan_payload(
            payload,
            cpu_slots=args.cpu_slots,
            gpu_state=args.gpu_state,
            hard_cap=args.hard_cap,
        )
    except PlanError as exc:
        if args.as_json:
            print(json.dumps({"ok": False, "error": str(exc), "code": exc.code}, ensure_ascii=False, indent=2))
        else:
            print(f"计划校验未通过: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps({"ok": True, **summary}, ensure_ascii=False, indent=2))
        return 0

    print(f"计划 {summary['plan_id']} — 共 {summary['total_steps']} 步 / {summary['wave_count']} 波")
    print(f"资源状态: GPU={summary['gpu_state']} | CPU空闲={summary['cpu_slots_free']} | 上限={summary['hard_cap']}")
    print(
        f"调度指标: 加速比={summary['parallelism_ratio']}x | "
        f"峰值并发={summary['max_wave_width']} | "
        f"GPU串行={summary['gpu_serial_rounds']}轮"
    )
    print(f"关键路径: {' -> '.join(summary['critical_path']) or '(无)'}")
    for idx, wave in enumerate(summary["waves"], 1):
        print(f"  第 {idx} 波: {', '.join(wave)}")
    print(f"首波可直接运行: {', '.join(summary['first_runnable_batch']) or '(无)'}")
    if summary["execution_batches"]:
        print(f"全程模拟轮次: {summary['estimated_rounds']} 轮")
        for b in summary["execution_batches"]:
            tag = " [GPU]" if b["uses_gpu"] else ""
            print(f"  第 {b['round']} 轮{tag}: {', '.join(b['steps'])}")
    if summary["deferred_steps"]:
        print(f"暂缓/阻断步骤: {', '.join(summary['deferred_steps'])}")
    if summary["bottlenecks"]:
        print("瓶颈提示:")
        for hint in summary["bottlenecks"]:
            print(f"  - {hint}")
    return 0
