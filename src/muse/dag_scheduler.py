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


def _find_redundant_edges(plan: Plan) -> list[list[str]]:
    """Detect transitive redundant dependency edges (e.g. A -> B -> C with direct A -> C)."""
    direct: dict[str, set[str]] = {s.key: set(s.depends_on) for s in plan.steps}
    ancestors: dict[str, set[str]] = {}

    def _get_ancestors(node: str) -> set[str]:
        if node in ancestors:
            return ancestors[node]
        seen: set[str] = set()
        for dep in direct.get(node, ()):
            seen.add(dep)
            seen.update(_get_ancestors(dep))
        ancestors[node] = seen
        return seen

    redundant: list[list[str]] = []
    for step in sorted(plan.steps, key=lambda item: item.key):
        deps = sorted(direct[step.key])
        if len(deps) < 2:
            continue
        for dep in deps:
            if any(dep in _get_ancestors(other) for other in deps if other != dep):
                redundant.append([dep, step.key])
    return redundant


def prune_redundant_edges(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a slimmed copy of a plan payload with transitive redundant edges removed."""
    steps_raw = payload.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise PlanError("EmptyPlan", "plan must include a non-empty 'steps' list")
    plan = Plan(
        plan_id=str(payload.get("plan_id") or "preview"),
        steps=tuple(
            PlanStep(
                key=str(item.get("key", "")).strip(),
                skill=str(item.get("skill") or item.get("key", "")),
                depends_on=tuple(str(d) for d in (item.get("depends_on") or ())),
            )
            for item in steps_raw
            if isinstance(item, Mapping)
        ),
    )
    redundant = _find_redundant_edges(plan)
    drop_by_target: dict[str, set[str]] = {}
    for src, dst in redundant:
        drop_by_target.setdefault(dst, set()).add(src)
    new_steps: list[dict[str, Any]] = []
    for item in steps_raw:
        if not isinstance(item, Mapping):
            continue
        copied = dict(item)
        key = str(copied.get("key", "")).strip()
        if key in drop_by_target and isinstance(copied.get("depends_on"), (list, tuple)):
            kept = [d for d in copied["depends_on"] if str(d) not in drop_by_target[key]]
            if kept:
                copied["depends_on"] = kept
            else:
                copied.pop("depends_on", None)
        new_steps.append(copied)
    return {
        "plan": {**dict(payload), "steps": new_steps},
        "removed_edges": redundant,
    }


def draft_plan_from_goal(goal: str) -> dict[str, Any]:
    """Deterministically compile a natural-language goal into a parallel Muse DAG draft.

    Zero-latency, offline-first, no LLM required: composes modular capability branches
    based on intent keywords, enforces GPU/IO/CPU classification, and marks cloud polish
    steps as `cloud_paid` so Commander's cost gate always excludes them by default.
    """
    text = (goal or "").strip()
    if not text:
        raise PlanError("EmptyGoal", "goal must be a non-empty string")
    low = text.lower()

    def _has(*keywords: str) -> bool:
        return any(k in low for k in keywords)

    steps: list[dict[str, Any]] = []
    matched_tags: list[str] = []
    seen_keys: set[str] = set()

    def _add(
        key: str,
        skill: str,
        resource: str = "cpu",
        depends_on: list[str] | None = None,
        cost: str = "local_free",
    ) -> None:
        if key in seen_keys:
            return
        seen_keys.add(key)
        item: dict[str, Any] = {"key": key, "skill": skill, "resource": resource}
        if depends_on:
            item["depends_on"] = list(depends_on)
        if cost != "local_free":
            item["cost"] = cost
        steps.append(item)

    want_research = _has("研究", "调研", "检索", "资料", "wiki", "research", "论文", "量化", "财经", "分析", "对比")
    want_metaphysics = _has("八字", "玄学", "九宫", "灵境", "奇门", "紫微", "风水", "黄历", "bazi", "metaphysics")
    want_audio = _has("粤语", "配音", "旁白", "语音", "播客", "音频", "tts", "audio", "podcast", "cantonese")
    want_video = _has("视频", "短片", "短视频", "动画", "画面", "剪辑", "wan", "video", "clip", "reel")
    want_subtitle = _has("字幕", "srt", "timeline", "subtitle")
    want_cover = _has("封面", "海报", "配图", "视觉", "cover", "poster", "image")
    want_code = _has("代码", "重构", "脚本", "网页", "ui", "api", "code", "app", "web", "网站")
    want_report = _has("报告", "文档", "文章", "脚本", "文案", "总结", "手册", "doc", "report", "blog")
    want_pack = _has("打包", "导出", "归档", "发布", "zip", "release", "package", "交付")
    want_paid = _has("云端", "润色", "精修", "付费", "cloud", "polish")

    roots: list[str] = []
    if want_research:
        matched_tags.append("深度研究")
        _add("web_fetch", "research_fetch", "network")
        _add("mem_lookup", "memory_lookup", "io")
        _add("research_synth", "research_synth", "cpu", ["web_fetch", "mem_lookup"])
        roots.append("research_synth")

    if want_metaphysics:
        matched_tags.append("九宫玄学")
        _add("bazi_chart", "metaphysics_bazi", "cpu")
        roots.append("bazi_chart")

    if want_code:
        matched_tags.append("工程开发")
        _add("code_plan", "architect_plan", "cpu", roots[:1] if roots else None)
        _add("code_impl", "code_builder", "cpu", ["code_plan"])
        roots = ["code_impl"]

    if want_report or not (want_research or want_metaphysics or want_video or want_audio or want_code):
        if want_report:
            matched_tags.append("文案脚本")
        _add("draft_script", "copy_director", "cpu", roots or None)
        script_node = "draft_script"
    else:
        script_node = roots[0] if roots else ""

    media_heads: list[str] = []
    if want_audio:
        matched_tags.append("语音合成")
        _add("tts_audio", "cantonese_tts" if "粤语" in low or "cantonese" in low else "tts_synth", "io", [script_node] if script_node else None)
        media_heads.append("tts_audio")

    if want_cover:
        matched_tags.append("视觉封面")
        _add("cover_art", "wan_cover", "gpu", [script_node] if script_node else None)
        media_heads.append("cover_art")

    if want_video:
        matched_tags.append("视频工厂")
        video_deps = ["tts_audio"] if "tts_audio" in seen_keys else ([script_node] if script_node else None)
        _add("wan_video", "wan21_render", "gpu", video_deps)
        if want_subtitle or "tts_audio" in seen_keys:
            _add("subtitle_sync", "subtitle_timeline", "cpu", ["tts_audio"] if "tts_audio" in seen_keys else ["wan_video"])
        qa_deps = [d for d in ("wan_video", "subtitle_sync") if d in seen_keys]
        _add("video_qa_mux", "video_qa_mux", "cpu", qa_deps)
        media_heads.append("video_qa_mux")

    if want_research and not want_video:
        _add("wiki_audit", "wiki_review", "cpu", ["research_synth"])
        media_heads.append("wiki_audit")

    final_deps = media_heads or ([script_node] if script_node else [])
    if want_pack:
        matched_tags.append("交付打包")
        _add("package_zip", "release_bundle", "io", final_deps or None)

    if want_paid:
        matched_tags.append("云端润色(默认排除)")
        _add("cloud_polish", "cloud_api", "network", None, cost="cloud_paid")

    if not matched_tags:
        matched_tags.append("通用编排")

    slug_base = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in low).strip("-")
    slug = "-".join(part for part in slug_base.split("-") if part)[:28] or "custom-plan"
    rationale = f"已根据意图识别出 {' / '.join(matched_tags)} 分支，自动构建可并行拓扑与 GPU 串行保护。"

    return {
        "plan_id": f"draft-{slug}",
        "goal": text,
        "engine": "offline",
        "matched_tags": matched_tags,
        "rationale": rationale,
        "steps": steps,
    }


def draft_plan_with_local_llm(
    goal: str,
    *,
    endpoint: str = "http://127.0.0.1:8080/v1/chat/completions",
    timeout: float = 4.0,
    model: str = "local",
) -> dict[str, Any]:
    """Optional local Qwen4 DAG draft enhancer with fail-safe offline fallback.

    Reuses `muse.structured_output.extract_json` to strip `<think>` blocks and validates
    the resulting graph with `preview_plan_payload` before returning it. Never raises
    for network/timeout/model issues: seamlessly falls back to `draft_plan_from_goal`.
    """
    import json
    import urllib.request

    text = (goal or "").strip()
    if not text:
        raise PlanError("EmptyGoal", "goal must be a non-empty string")

    system_prompt = (
        "你是 Muse 的 DAG 工作流规划器。只输出一个 JSON 对象，格式为："
        '{"plan_id":"英文短id","rationale":"一句话中文说明","steps":[{"key":"snake_case","skill":"snake_case","resource":"cpu|io|network|gpu","depends_on":["..."],"cost":"local_free|cloud_paid"}]}。'
        "要求：步骤 3-8 个，尽量让无依赖分支并行，视频/封面渲染标 gpu，云端付费标 cloud_paid，禁止环路。"
    )
    body = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "max_tokens": 768,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
        },
        ensure_ascii=False,
    ).encode("utf-8")

    try:
        req = urllib.request.Request(
            endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_resp = json.loads(resp.read().decode("utf-8"))
        content = raw_resp["choices"][0]["message"]["content"]
        from muse.structured_output import extract_json

        parsed = extract_json(content, expect=dict)
        # Validate DAG structure fail-closed before trusting LLM output.
        preview_plan_payload(parsed, cpu_slots=4, gpu_state="unknown", hard_cap=32)
        return {
            "plan_id": str(parsed.get("plan_id") or "qwen4-draft"),
            "goal": text,
            "engine": "local_llm",
            "matched_tags": ["本地 Qwen4 编排"],
            "rationale": str(parsed.get("rationale") or "由本地 Qwen4 推理生成的并行工作流草稿。"),
            "steps": list(parsed["steps"]),
        }
    except Exception:
        fallback = draft_plan_from_goal(text)
        fallback["engine"] = "offline_fallback"
        fallback["rationale"] = f"本地模型暂不可用，已无感回退：{fallback['rationale']}"
        return fallback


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
    redundant_edges = _find_redundant_edges(plan)
    what_if_gpu_free_rounds = sim["estimated_rounds"]
    if gpu_steps and resources.gpu is not GpuState.FREE:
        free_sim = simulate_execution(
            plan,
            registry,
            ResourceSnapshot(cpu_slots_free=resources.cpu_slots_free, gpu=GpuState.FREE),
            hard_cap=hard_cap,
        )
        what_if_gpu_free_rounds = free_sim["estimated_rounds"]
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
    resource_counts: dict[str, int] = {"cpu": 0, "io": 0, "network": 0, "gpu": 0}
    blocked_steps: list[str] = []
    for step in plan.steps:
        spec = registry[step.skill]
        r_key = spec.resource.value
        resource_counts[r_key] = resource_counts.get(r_key, 0) + 1
        if spec.blocked_reason:
            blocked_steps.append(step.key)
    risk_tier = "high" if (paid_steps or blocked_steps) else ("medium" if gpu_steps else "low")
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
        "redundant_edges": redundant_edges,
        "what_if_gpu_free_rounds": what_if_gpu_free_rounds,
        "risk_profile": {
            "tier": risk_tier,
            "gpu_steps": len(gpu_steps),
            "paid_steps": len(paid_steps),
            "blocked_steps": len(blocked_steps),
            "resource_counts": resource_counts,
        },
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


def render_mermaid(payload: Mapping[str, Any], *, critical_path: Sequence[str] = ()) -> str:
    """Render a DAG plan payload as a Mermaid `flowchart LR` diagram."""
    crit = set(critical_path)
    lines = ["flowchart LR"]
    for s in payload.get("steps") or []:
        if not isinstance(s, Mapping):
            continue
        key = str(s.get("key", ""))
        node_id = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in key)
        res = str(s.get("resource", "cpu")).upper()
        paid = " · 付费" if s.get("cost") == "cloud_paid" else ""
        lines.append(f'  {node_id}["{key} ({res}{paid})"]')
        for dep in s.get("depends_on") or []:
            dep_id = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in str(dep))
            lines.append(f"  {dep_id} --> {node_id}")
        if key in crit:
            lines.append(f"  style {node_id} stroke:#f59e0b,stroke-width:2.5px")
    return "\n".join(lines)


def format_plan_brief(
    summary: Mapping[str, Any],
    payload: Mapping[str, Any],
    *,
    markdown: bool = False,
    mermaid: bool = False,
) -> str:
    """Format a DAG preview summary as compact terminal text or a Markdown briefing."""
    rp = summary.get("risk_profile") or {}
    tier = rp.get("tier", "low")
    crit = " -> ".join(summary["critical_path"]) or "(无)"
    if markdown:
        lines = [
            f"## Muse DAG 作战方案：{summary['plan_id']}（风险 {tier}）",
            f"- **规模**：{summary['total_steps']} 步 / {summary['wave_count']} 波 · 加速比 `{summary['parallelism_ratio']}x` · 峰值并发 `{summary['max_wave_width']}`",
            f"- **资源态**：GPU=`{summary['gpu_state']}` · CPU 空闲=`{summary['cpu_slots_free']}` · GPU 串行=`{summary['gpu_serial_rounds']}` 轮 · 预估总轮次=`{summary['estimated_rounds']}`",
            f"- **风险画像**：GPU {rp.get('gpu_steps', 0)} · 付费 {rp.get('paid_steps', 0)} · 阻断 {rp.get('blocked_steps', 0)}",
            f"- **关键路径**：`{crit}`",
            "",
            "### 波次拆解",
        ]
        for idx, wave in enumerate(summary["waves"], 1):
            lines.append(f"- 第 {idx} 波：{', '.join(f'`{k}`' for k in wave)}")
        if summary["bottlenecks"]:
            lines.append("\n### 瓶颈提示")
            for hint in summary["bottlenecks"]:
                lines.append(f"- {hint}")
        if mermaid:
            lines.extend(["", "```mermaid", render_mermaid(payload, critical_path=summary["critical_path"]), "```"])
        return "\n".join(lines)

    lines = [
        f"计划 {summary['plan_id']} [风险 {tier}] — 共 {summary['total_steps']} 步 / {summary['wave_count']} 波",
        f"资源状态: GPU={summary['gpu_state']} | CPU空闲={summary['cpu_slots_free']} | 上限={summary['hard_cap']}",
        f"调度指标: 加速比={summary['parallelism_ratio']}x | 峰值并发={summary['max_wave_width']} | GPU串行={summary['gpu_serial_rounds']}轮",
        f"关键路径: {crit}",
    ]
    for idx, wave in enumerate(summary["waves"], 1):
        lines.append(f"  第 {idx} 波: {', '.join(wave)}")
    lines.append(f"首波可直接运行: {', '.join(summary['first_runnable_batch']) or '(无)'}")
    if summary["execution_batches"]:
        lines.append(f"全程模拟轮次: {summary['estimated_rounds']} 轮")
        for b in summary["execution_batches"]:
            tag = " [GPU]" if b["uses_gpu"] else ""
            lines.append(f"  第 {b['round']} 轮{tag}: {', '.join(b['steps'])}")
    if summary["deferred_steps"]:
        lines.append(f"暂缓/阻断步骤: {', '.join(summary['deferred_steps'])}")
    if summary["bottlenecks"]:
        lines.append("瓶颈提示:")
        for hint in summary["bottlenecks"]:
            lines.append(f"  - {hint}")
    if mermaid:
        lines.extend(["```mermaid", render_mermaid(payload, critical_path=summary["critical_path"]), "```"])
    return "\n".join(lines)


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
    source.add_argument("--goal", help="Compile a natural-language goal into a DAG draft first.")
    parser.add_argument("--use-llm", action="store_true", help="With --goal, try local Qwen4 (fail-safe offline fallback).")
    parser.add_argument("--prune", action="store_true", help="Remove transitive redundant edges before preview.")
    parser.add_argument("--mermaid", action="store_true", help="Print a Mermaid flowchart LR diagram.")
    parser.add_argument("--markdown", action="store_true", help="Print a shareable Markdown DAG briefing.")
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

    if args.goal:
        payload = draft_plan_with_local_llm(args.goal) if args.use_llm else draft_plan_from_goal(args.goal)
    else:
        raw = sys.stdin.read() if args.stdin else Path(args.plan_file).read_text(encoding="utf-8")
        payload = json.loads(raw)
    if args.prune:
        payload = prune_redundant_edges(payload)["plan"]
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

    print(format_plan_brief(summary, payload, markdown=args.markdown, mermaid=args.mermaid))
    return 0
