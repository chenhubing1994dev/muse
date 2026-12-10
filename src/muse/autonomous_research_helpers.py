"""Pure creator-initiative approval and reminder formatting helpers extracted from autonomous_research."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any


def _creator_initiative_title(topic: dict[str, Any]) -> str:
    """Stable initiative identity for repeated research cycles on the same topic."""
    topic_key = str(topic.get("key") or topic.get("title") or "creator-inspiration").strip()
    display_title = str(topic.get("title") or topic_key).strip()[:62]
    fingerprint = hashlib.sha256(topic_key.encode("utf-8")).hexdigest()[:8]
    return f"创意机会：{display_title}｜{fingerprint}"


def _creator_video_attempt_id(
    topic_key: str, initiative_id: str, recipe_sha256: str | None, video_brief_sha256: str,
) -> str:
    identity = f"{topic_key}:{initiative_id}:{recipe_sha256 or ''}:{video_brief_sha256}"
    return "research-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]


def _queue_creator_video_approval(
    initiative_store: Any, task_database: Path | str, *, initiative: dict[str, Any],
    topic: dict[str, Any], video_brief: dict[str, Any], recipe_sha256: str | None,
    evolution_cycle_id: str,
    commander_plan_snapshot: dict[str, Any],
    dag_sha256: str,
) -> dict[str, Any]:
    """Create an idempotent human-approval ticket and bind it to one queued preview."""
    from muse.task_queue import TaskQueue

    topic_key = str(topic.get("key") or "").strip()
    if not topic_key:
        raise ValueError("creator video approval requires a stable research topic key")
    if not isinstance(video_brief, dict) or not video_brief.get("title") or not video_brief.get("prompt"):
        raise ValueError("creator video approval requires a valid video brief")
    video_brief_sha256 = hashlib.sha256(
        json.dumps(video_brief, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    attempt_id = _creator_video_attempt_id(
        topic_key, initiative["id"], recipe_sha256, video_brief_sha256,
    )
    source_claim_id = (
        topic.get("creator_inspiration_node_id")
        or topic.get("creator_inspired_hypothesis_node_id")
        or topic.get("source_claim_id")
        or ""
    )
    payload = {
        "kind": "creator_initiative_video_approval",
        "initiative_id": initiative["id"],
        "attempt_id": attempt_id,
        "topic_key": topic_key,
        "source_claim_id": source_claim_id,
        "video_brief_sha256": video_brief_sha256,
        "video_brief": video_brief,
        "approval_scope": "one_video_attempt_only",
        "requires_human_approval": True,
        "auto_publish": False,
    }
    if not isinstance(commander_plan_snapshot, dict) or not isinstance(dag_sha256, str):
        raise ValueError("video approval requires a Commander model plan snapshot and DAG digest")
    plan_id = commander_plan_snapshot.get("plan_id")
    plan_source = commander_plan_snapshot.get("source")
    encoded_plan = json.dumps(
        commander_plan_snapshot, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    if (
        not isinstance(plan_id, str) or not plan_id.strip()
        or plan_source != "model"
        or hashlib.sha256(encoded_plan).hexdigest() != dag_sha256
    ):
        raise ValueError("Commander plan snapshot identity or DAG digest is invalid")
    payload.update({
        "commander_plan_id": plan_id,
        "commander_plan_source": plan_source,
        "commander_plan_snapshot": commander_plan_snapshot,
        "dag_sha256": dag_sha256,
    })
    with TaskQueue(task_database) as queue:
        ticket = queue.enqueue(
            f"审批创作者视频预览：{str(initiative.get('title') or 'Muse 创作预览')[:100]}",
            payload,
            priority=max(0, min(100, int(initiative.get("priority", 70) or 70))),
            recovery_policy="manual",
            idempotency_key=f"creator-video-approval:{attempt_id}",
            require_approval=True,
            workload_class="media",
        )
    stored = ticket.get("payload", {})
    expected_fields = (
        "kind", "initiative_id", "attempt_id", "topic_key", "source_claim_id",
        "video_brief_sha256", "video_brief", "approval_scope",
    ) + (
        ("commander_plan_id", "commander_plan_source", "commander_plan_snapshot", "dag_sha256")
        if commander_plan_snapshot is not None else ()
    )
    if any(stored.get(field) != payload[field] for field in expected_fields):
        raise ValueError("Commander idempotency key is already bound to a different creator video approval")

    attempt = initiative_store.get_video_attempt(attempt_id)
    if attempt is None:
        try:
            attempt = initiative_store.start_video_attempt(
                attempt_id, mode="prompt_to_video", initiative_id=initiative["id"],
                evolution_cycle_id=evolution_cycle_id, approval_task_id=ticket["id"],
                recipe_sha256=recipe_sha256,
            )
        except ValueError as exc:
            # A concurrent cycle may have committed the same deterministic attempt first.
            attempt = initiative_store.get_video_attempt(attempt_id)
            if attempt is None:
                raise
            if attempt.get("recipe_sha256") != recipe_sha256 or attempt.get("initiative_id") != initiative["id"]:
                raise ValueError("concurrent creator video attempt has a different identity") from exc
    if attempt.get("recipe_sha256") != recipe_sha256 or attempt.get("initiative_id") != initiative["id"]:
        raise ValueError("existing creator video attempt has a different recipe or initiative")
    linked_approval_id = attempt.get("approval_task_id")
    if linked_approval_id is None:
        attempt = initiative_store.attach_video_attempt_approval(attempt_id, ticket["id"])
    elif linked_approval_id != ticket["id"]:
        raise ValueError("creator video attempt is already bound to a different approval ticket")
    return {
        "attempt": attempt,
        "ticket": ticket,
        "attempt_id": attempt_id,
        "video_brief_sha256": video_brief_sha256,
    }


def _compact_reminder_field(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    if limit <= 1:
        return "…"[:limit]
    return text[:limit - 1].rstrip() + "…"


def _build_research_reminder_message(
    evidence_label: str,
    evidence_coverage_score: int,
    readable: int,
    question: str,
    report_path: str | None,
    hypothesis: str,
) -> str:
    """Keep the actionable research handoff within ReminderStore's 2,000-char limit."""
    prefix = (
        f"状态：{evidence_label}。检索覆盖启发式指数 {evidence_coverage_score}/90；"
        f"已读取 {readable} 个公开来源。"
    )
    report_location = report_path or "报告保存失败，请检查本机报告目录"
    suffix = "低覆盖结果也会保留，供后续补充和迭代；未审核前不要当作事实。"
    fixed_length = len(
        prefix + "\n研究问题：\n报告文件：\n象征性灵感（待验证假设）：\n" + suffix
    )
    available = max(0, 2000 - fixed_length)
    question_limit = min(500, available // 3)
    path_limit = min(500, available // 3)
    hypothesis_limit = max(0, available - question_limit - path_limit)
    message = (
        prefix
        + "\n研究问题：" + _compact_reminder_field(question, question_limit)
        + "\n报告文件：" + _compact_reminder_field(report_location, path_limit)
        + "\n象征性灵感（待验证假设）：" + _compact_reminder_field(hypothesis, hypothesis_limit)
        + "\n" + suffix
    )
    if len(message) > 2000:
        raise AssertionError("research reminder message budget calculation exceeded 2,000 characters")
    return message
