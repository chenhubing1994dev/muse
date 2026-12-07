"""Super Agent goal planning, L0–L4 risk tiering, and complete TaskQueue lifecycle controls.

Enforces strict separation between planning and execution:
- Planning (``plan_super_agent_goal``) is read-only: decomposes a goal into ordered steps
  with explicit ``depends_on``, checks the existing Agent Registry (``muse.expert_fleet``),
  and assigns canonical ``L0``–``L4`` risk tiers without executing or self-granting authority.
- Lifecycle transitions (``pause``, ``resume``, ``cancel``, ``retry``, ``verify_experience``)
  operate solely on the authoritative ``MuseCommander`` + ``TaskQueue`` + ``PhilosophyStore``
  (zero competing task stores or experience databases).
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RISK_TIERS: dict[str, dict[str, Any]] = {
    "L0": {
        "level": "L0",
        "label": "只读探测/分析",
        "commander_risk": "low",
        "auto_executable": True,
        "requires_human_approval": False,
        "audit_required": True,
    },
    "L1": {
        "level": "L1",
        "label": "可逆本地操作",
        "commander_risk": "low",
        "auto_executable": True,
        "requires_human_approval": False,
        "audit_required": True,
    },
    "L2": {
        "level": "L2",
        "label": "修改代码或本地业务数据",
        "commander_risk": "medium",
        "auto_executable": False,
        "requires_human_approval": True,
        "audit_required": True,
    },
    "L3": {
        "level": "L3",
        "label": "外部发布/系统写入/财务相关",
        "commander_risk": "high",
        "auto_executable": False,
        "requires_human_approval": True,
        "audit_required": True,
    },
    "L4": {
        "level": "L4",
        "label": "不可逆/破坏性/高危操作",
        "commander_risk": "critical",
        "auto_executable": False,
        "requires_human_approval": True,
        "audit_required": True,
        "explicit_human_authorization_only": True,
    },
}


def classify_step_risk(risk_tier: str) -> dict[str, Any]:
    """Return canonical risk policy metadata for L0–L4."""
    key = str(risk_tier or "").strip().upper()
    if key not in RISK_TIERS:
        raise ValueError(f"unsupported risk_tier {risk_tier!r}; expected one of {sorted(RISK_TIERS)}")
    return dict(RISK_TIERS[key])


def plan_super_agent_goal(
    workspace_root: str | Path,
    *,
    goal: str,
    requested_by: str,
    goal_kind: str = "auto",
) -> dict[str, Any]:
    """Decompose a user goal into a dependency-ordered execution plan without executing any step."""
    clean_goal = str(goal or "").strip()
    if not clean_goal or len(clean_goal) > 500:
        raise ValueError("goal must be non-empty and at most 500 characters")
    if not str(requested_by or "").strip():
        raise ValueError("requested_by is required")

    from muse.expert_fleet import fleet_health
    from muse.resource_governor import probe_host_resources

    fleet = fleet_health()
    host = probe_host_resources()
    lower = clean_goal.lower()

    resolved_kind = str(goal_kind or "auto").strip().lower()
    if resolved_kind == "auto":
        if any(k in lower for k in ("video", "视频", "分镜", "剪辑", "rework", "返工")):
            resolved_kind = "video_production"
        elif any(k in lower for k in ("commerce", "商业", "发布", "publish", "revenue", "收入", "线索")):
            resolved_kind = "commercial_ops"
        elif any(k in lower for k in ("research", "研究", "wiki", "实验", "autoresearch", "改进")):
            resolved_kind = "autonomous_research"
        else:
            resolved_kind = "general_ops"

    if resolved_kind == "video_production":
        raw_steps = [
            ("inspect_telemetry", "探测 GPU/ComfyUI 与视频工厂状态", "research", "L0", []),
            ("prepare_storyboard", "生成模板分镜与镜头一致性锚点", "media", "L1", ["inspect_telemetry"]),
            ("render_and_qa", "执行本地配音、剪辑与音视频质量门禁", "media", "L2", ["prepare_storyboard"]),
            ("prepare_publish_draft", "生成 draft_only 发布草稿等待人工审批", "distribution", "L3", ["render_and_qa"]),
        ]
    elif resolved_kind == "commercial_ops":
        raw_steps = [
            ("reconcile_ledger", "核对商业归因与 RevenueLedger 账本一致性", "finance", "L0", []),
            ("check_adapters", "检查外部平台适配器账号与授权状态", "distribution", "L0", ["reconcile_ledger"]),
            ("prepare_draft", "准备平台内容草稿（仅 draft_only）", "distribution", "L3", ["check_adapters"]),
        ]
    elif resolved_kind == "autonomous_research":
        raw_steps = [
            ("scan_gaps", "扫描 ResearchWiki 知识缺口与反证冲突", "research", "L0", []),
            ("run_experiment", "在隔离环境执行可复现 Autoresearch 实验", "engineering", "L2", ["scan_gaps"]),
            ("independent_review_promote", "独立审查后通过 ImprovementStore.validate_and_promote() 晋升", "reviewer", "L2", ["run_experiment"]),
        ]
    else:
        raw_steps = [
            ("audit_state", "只读检查系统状态与任务队列健康度", "research", "L0", []),
            ("propose_action", "生成受控执行提案并提交 Commander 审批", "engineering", "L2", ["audit_state"]),
        ]

    steps: list[dict[str, Any]] = []
    for key, title, role, tier, deps in raw_steps:
        policy = classify_step_risk(tier)
        steps.append({
            "step_key": key,
            "title": title,
            "role": role,
            "depends_on": list(deps),
            "risk_tier": policy["level"],
            "risk_label": policy["label"],
            "commander_risk": policy["commander_risk"],
            "needs_approval": policy["requires_human_approval"],
            "auto_executable": policy["auto_executable"],
        })

    highest_tier = max((s["risk_tier"] for s in steps), default="L0")
    return {
        "planned_at": datetime.now(timezone.utc).isoformat(),
        "planning_only": True,
        "executed": False,
        "sole_scheduler": "MuseCommander",
        "goal": clean_goal,
        "goal_kind": resolved_kind,
        "requested_by": requested_by,
        "highest_risk_tier": highest_tier,
        "requires_human_approval": any(s["needs_approval"] for s in steps),
        "self_grant_forbidden": True,
        "step_count": len(steps),
        "steps": steps,
        "agent_registry_snapshot": {
            "total_specialists": len(fleet.get("specialists") or []) if isinstance(fleet, dict) else 0,
            "fleet_ok": bool(fleet.get("ok", True)) if isinstance(fleet, dict) else True,
        },
        "resource_snapshot": {
            "cpu_count": getattr(host, "cpu_count", None) or getattr(host, "logical_cpus", None) or __import__("os").cpu_count(),
            "ram_available_bytes": getattr(host, "ram_available_bytes", None) or getattr(host, "available_memory_bytes", None),
            "gpu_adapter_name": getattr(host, "gpu_adapter_name", None),
            "gpu_available_memory_bytes": getattr(host, "gpu_available_memory_bytes", None),
        },
    }


def execute_lifecycle_action(
    workspace_root: str | Path,
    *,
    commander_root: str | Path,
    action: str,
    task_id: str,
    actor: str,
    reason: str = "",
) -> dict[str, Any]:
    """Execute a controlled TaskQueue lifecycle transition through MuseCommander (sole SSOT)."""
    from muse.muse_commander import MuseCommander
    from muse.philosophy import PhilosophyStore

    act = str(action or "").strip().lower()
    if act not in {"pause", "resume", "cancel", "retry", "verify_experience"}:
        raise ValueError(f"unsupported lifecycle action {action!r}")
    if not str(actor or "").startswith(("user:", "human:")):
        raise PermissionError("lifecycle actions require a named human identity (user: or human:)")
    tid = str(task_id or "").strip()
    if not tid:
        raise ValueError("task_id is required")

    ws = Path(workspace_root).resolve()
    with MuseCommander(commander_root) as commander:
        if act == "pause":
            task = commander.queue.pause_task(tid, actor=actor, reason=reason or "operator_paused")
            return {"ok": True, "action": "pause", "task_id": tid, "status": task["status"], "sole_scheduler": "MuseCommander"}
        if act == "resume":
            task = commander.queue.resume_task(tid, actor=actor, reason=reason or "operator_resumed")
            return {"ok": True, "action": "resume", "task_id": tid, "status": task["status"], "sole_scheduler": "MuseCommander"}
        if act == "cancel":
            res = commander.cancel(tid, by=actor, reason=reason or "operator_cancelled")
            return {"ok": True, "action": "cancel", "task_id": tid, "status": "cancelled", "detail": res, "sole_scheduler": "MuseCommander"}
        if act == "retry":
            task = commander.queue.retry_task(tid, actor=actor, reason=reason or "operator_retry")
            return {"ok": True, "action": "retry", "task_id": tid, "status": task["status"], "sole_scheduler": "MuseCommander"}

        # verify_experience: verify task state + receipt chain + record structured experience in PhilosophyStore
        row = commander.queue.get(tid)
        if row is None:
            raise ValueError(f"task not found: {tid}")
        receipts = commander.verify_receipt_chain()
        phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
        phil_db.parent.mkdir(parents=True, exist_ok=True)
        pstore = PhilosophyStore(phil_db)
        try:
            exp_text = (
                f"Task {tid} ({row.get('title', '')[:80]}) lifecycle verified by {actor}: "
                f"status={row.get('status')}, receipt_chain_ok={bool(receipts.get('ok'))}. "
                f"Conclusion: {reason or 'verified via MuseCommander SSOT'}."
            )
            pstore.capture_experience("research", exp_text)
        finally:
            pstore.close()
        commander.queue.record_event(
            tid,
            "super_agent.experience_recorded",
            actor=actor,
            payload={"status": row.get("status"), "receipt_chain_ok": bool(receipts.get("ok"))},
        )
        return {
            "ok": True,
            "action": "verify_experience",
            "task_id": tid,
            "status": row.get("status"),
            "receipt_chain_ok": bool(receipts.get("ok")),
            "experience_recorded": True,
            "sole_scheduler": "MuseCommander",
        }


def validate_approval_token(
    *,
    token_id: str,
    task_id: str,
    requested_task_id: str,
    action_scope: str,
    requested_scope: str,
    actor: str,
    expires_at: str,
    used_tokens: set[str] | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Enforce human identity, expiry, exact task/scope binding, and single-use replay protection."""
    clean_actor = str(actor or "").strip()
    if not clean_actor.startswith(("user:", "human:")):
        raise PermissionError("non-human identity cannot issue or exercise approval tokens")
    actor_suffix = clean_actor.split(":", 1)[1].strip()
    if not actor_suffix:
        raise PermissionError("human identity suffix after user:/human: must be non-empty")
    clean_tid = str(token_id or "").strip()
    if not clean_tid:
        raise PermissionError("approval token_id is required")
    if used_tokens is not None and clean_tid in used_tokens:
        raise PermissionError(f"approval token {clean_tid!r} has already been consumed (replay blocked)")
    if str(task_id or "").strip() != str(requested_task_id or "").strip():
        raise PermissionError("approval token task_id mismatch (scope expansion blocked)")
    if str(action_scope or "").strip().lower() != str(requested_scope or "").strip().lower():
        raise PermissionError("approval token action_scope mismatch (scope expansion blocked)")
    now = now_utc or datetime.now(timezone.utc)
    exp = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise PermissionError("approval token is expired")
    if used_tokens is not None:
        used_tokens.add(clean_tid)
    return {
        "valid": True,
        "token_id": clean_tid,
        "task_id": task_id,
        "action_scope": action_scope,
        "actor": clean_actor,
        "verified_at": now.isoformat(),
    }


def verify_task_artifact_consistency(
    commander_root: str | Path,
    task_id: str,
    *,
    expected_artifacts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify TaskQueue task status against actual on-disk artifacts and SHA-256 hashes (sole MuseCommander SSOT)."""
    import hashlib
    from muse.muse_commander import MuseCommander

    tid = str(task_id or "").strip()
    if not tid:
        raise ValueError("task_id is required")

    with MuseCommander(commander_root) as commander:
        row = commander.queue.get(tid)
    if row is None:
        return {
            "consistent": False,
            "task_id": tid,
            "task_status": None,
            "sole_scheduler": "MuseCommander",
            "checked_artifacts": [],
            "issues": [f"task_not_found:{tid}"],
        }

    issues: list[str] = []
    checked: list[dict[str, Any]] = []
    specs: list[dict[str, Any]] = list(expected_artifacts or [])

    if not specs and isinstance(row.get("result"), dict):
        res = row["result"]
        if res.get("artifact_path"):
            specs.append({"path": res["artifact_path"], "expected_sha256": res.get("artifact_sha256")})

    for spec in specs:
        p = Path(str(spec.get("path") or ""))
        expected_h = str(spec.get("expected_sha256") or "").strip().lower() or None
        exists = p.is_file()
        actual_h: str | None = None
        if exists:
            h = hashlib.sha256()
            with p.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            actual_h = h.hexdigest()
        else:
            issues.append(f"artifact_missing:{p.name}")
        if exists and expected_h and actual_h != expected_h:
            issues.append(f"artifact_sha256_mismatch:{p.name}")
        checked.append({
            "name": p.name,
            "exists": exists,
            "expected_sha256": expected_h,
            "actual_sha256": actual_h,
            "matched": exists and (expected_h is None or actual_h == expected_h),
        })

    return {
        "consistent": len(issues) == 0,
        "task_id": tid,
        "task_status": row.get("status"),
        "sole_scheduler": "MuseCommander",
        "checked_artifacts": checked,
        "issues": issues,
    }
