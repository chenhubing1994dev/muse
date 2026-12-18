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

    first_wave_steps = [steps_by_key[k] for k in waves[0]] if waves else []
    first_batch = next_batch(first_wave_steps, registry, resources, hard_cap=hard_cap)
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
    }
