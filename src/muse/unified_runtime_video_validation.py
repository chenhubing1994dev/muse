"""Video pipeline execution ticket and independent completion verification for MuseRuntime."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from muse.artifact_evidence import ArtifactEvidenceError, LocalArtifactEvidenceVerifier
from muse.task_queue import TaskQueue
from muse.video_reviewer_attestation import verify_and_consume_video_reviewer_attestation


def validate_video_pipeline_execution_ticket(
    queue: TaskQueue,
    ticket: dict[str, Any],
    *,
    restore_commander_plan_snapshot_fn: Any,
    runtime_blocked_cls: type[Exception],
) -> dict[str, Any]:
    """Validate one queued video execution Ticket and its exact approved DAG snapshot."""
    if not isinstance(ticket, dict) or ticket.get("status") != "queued":
        raise runtime_blocked_cls("video_pipeline execution Ticket must exist and remain queued")
    payload = ticket.get("payload")
    if not isinstance(payload, dict) or payload.get("kind") != "video_pipeline":
        raise runtime_blocked_cls("dedicated video dispatcher accepts only kind=video_pipeline Tickets")
    required = (
        "approval_task_id", "approval_event_id", "approved_by", "attempt_id", "initiative_id",
        "brief_sha256", "commander_plan_id", "commander_plan_source",
        "commander_plan_snapshot", "dag_sha256",
    )
    if any(not isinstance(payload.get(field), str) or not payload[field].strip()
           for field in required if field not in {"commander_plan_snapshot"}):
        raise runtime_blocked_cls("video_pipeline execution Ticket is missing required approval or DAG bindings")
    for field in ("brief_sha256", "dag_sha256"):
        value = payload.get(field)
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in "0123456789abcdef" for char in value)):
            raise runtime_blocked_cls(f"video_pipeline execution Ticket {field} is malformed")
    plan = restore_commander_plan_snapshot_fn(
        payload.get("commander_plan_snapshot"), payload["dag_sha256"],
    )
    if (payload.get("commander_plan_id") != plan.plan_id
            or payload.get("commander_plan_source") != plan.source):
        raise runtime_blocked_cls("video_pipeline execution Ticket Commander plan identity differs from its snapshot")

    approval_ticket = queue.get(payload["approval_task_id"])
    if approval_ticket is None or approval_ticket.get("status") != "queued":
        raise runtime_blocked_cls("video_pipeline requires its exact approved Commander approval Ticket")
    approval_payload = approval_ticket.get("payload")
    approval_kind = approval_payload.get("kind") if isinstance(approval_payload, dict) else None
    if (not isinstance(approval_payload, dict)
            or not isinstance(approval_kind, str)
            or approval_kind not in {
                "business_opportunity_video_approval", "creator_initiative_video_approval",
            }
            or approval_payload.get("_approved") is not True
            or approval_payload.get("approval_scope") != "one_video_attempt_only"):
        raise runtime_blocked_cls("video_pipeline approval Ticket is not an approved one-attempt video authorization")
    for field, expected in (
        ("attempt_id", payload["attempt_id"]),
        ("initiative_id", payload["initiative_id"]),
        ("commander_plan_id", plan.plan_id),
        ("commander_plan_source", plan.source),
        ("commander_plan_snapshot", payload["commander_plan_snapshot"]),
        ("dag_sha256", payload["dag_sha256"]),
        ("video_brief_sha256", payload["brief_sha256"]),
    ):
        if approval_payload.get(field) != expected:
            raise runtime_blocked_cls(f"video_pipeline approval Ticket {field} differs from the execution Ticket")
    video_brief = approval_payload.get("video_brief")
    if (not isinstance(video_brief, dict)
            or not isinstance(video_brief.get("title"), str) or not video_brief["title"].strip()
            or not isinstance(video_brief.get("prompt"), str) or not video_brief["prompt"].strip()):
        raise runtime_blocked_cls("video_pipeline approval Ticket has no valid frozen video brief")
    brief_digest = hashlib.sha256(
        json.dumps(video_brief, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if brief_digest != payload["brief_sha256"]:
        raise runtime_blocked_cls("video_pipeline brief digest does not match the approved brief")

    approval = approval_payload.get("_approval")
    if (not isinstance(approval, dict)
            or not isinstance(approval.get("approved_by"), str)
            or not approval["approved_by"].strip()
            or not isinstance(approval.get("approved_at"), str)
            or not approval["approved_at"].strip()
            or approval["approved_by"] != payload["approved_by"]):
        raise runtime_blocked_cls("video_pipeline approval actor does not match the persisted approval")
    decisions = [
        event for event in queue.events(payload["approval_task_id"], limit=500)
        if event.get("event_type") == "human.decision"
    ]
    latest = decisions[-1] if decisions else None
    if (not isinstance(latest, dict)
            or latest.get("event_id") != payload["approval_event_id"]
            or latest.get("actor") != payload["approved_by"]
            or not isinstance(latest.get("payload"), dict)
            or latest["payload"].get("decision") != "approved"
            or not TaskQueue.approval_timestamp_matches_event(
                approval.get("approved_at"), latest.get("created_at"),
            )):
        raise runtime_blocked_cls("video_pipeline requires the latest matching persisted human approval event")
    return {
        "ticket": ticket,
        "approval_ticket": approval_ticket,
        "approval_evidence": {
            "approval_task_id": payload["approval_task_id"],
            "approval_event_id": payload["approval_event_id"],
            "approved_by": payload["approved_by"],
        },
        "video_brief": video_brief,
        "commander_plan": plan,
        "dag_sha256": payload["dag_sha256"],
    }


def validate_video_pipeline_completion(
    runtime: Any,
    queue: TaskQueue,
    *,
    task_id: str,
    context: dict[str, Any],
    worker_id: str,
    worker_result: dict[str, Any],
    runtime_blocked_cls: type[Exception],
) -> dict[str, Any]:
    """Independently verify one Worker artifact and its separate Reviewer decision."""
    evidence = worker_result.get("completion_evidence")
    required_fields = {
        "execution_task_id", "attempt_id", "initiative_id", "commander_plan_id", "dag_sha256",
        "approval_task_id", "approval_event_id", "approved_by", "worker_id", "manifest_sha256",
        "reviewer_id", "review_event_id", "reviewer_attestation",
    }
    if not isinstance(evidence, dict) or set(evidence) != required_fields:
        raise runtime_blocked_cls("video_pipeline Worker success requires the exact completion_evidence contract")

    payload = context["ticket"]["payload"]
    expected = {
        "execution_task_id": task_id,
        "attempt_id": payload["attempt_id"],
        "initiative_id": payload["initiative_id"],
        "commander_plan_id": context["commander_plan"].plan_id,
        "dag_sha256": context["dag_sha256"],
        "approval_task_id": context["approval_evidence"]["approval_task_id"],
        "approval_event_id": context["approval_evidence"]["approval_event_id"],
        "approved_by": context["approval_evidence"]["approved_by"],
        "worker_id": worker_id,
    }
    for field, expected_value in expected.items():
        if evidence.get(field) != expected_value:
            raise runtime_blocked_cls(f"video_pipeline completion evidence {field} does not match its approved Ticket")

    manifest_sha256 = evidence.get("manifest_sha256")
    if (not isinstance(manifest_sha256, str) or len(manifest_sha256) != 64
            or any(char not in "0123456789abcdef" for char in manifest_sha256)):
        raise runtime_blocked_cls("video_pipeline completion manifest SHA-256 is malformed")
    reviewer_id = evidence.get("reviewer_id")
    review_event_id = evidence.get("review_event_id")
    if (not isinstance(reviewer_id, str) or not reviewer_id.strip()
            or reviewer_id == worker_id
            or not isinstance(review_event_id, str) or not review_event_id.strip()):
        raise runtime_blocked_cls("video_pipeline completion requires a distinct independent Reviewer identity and event")

    approval_ticket = queue.get(expected["approval_task_id"])
    if approval_ticket is None or approval_ticket.get("status") != "queued":
        raise runtime_blocked_cls("video_pipeline approval Ticket is no longer queued at completion")
    approval_payload = approval_ticket.get("payload")
    approval = approval_payload.get("_approval") if isinstance(approval_payload, dict) else None
    decisions = [
        event for event in queue.events(expected["approval_task_id"], limit=500)
        if event.get("event_type") == "human.decision"
    ]
    latest_decision = decisions[-1] if decisions else None
    if (not isinstance(approval_payload, dict) or approval_payload.get("_approved") is not True
            or not isinstance(approval, dict)
            or approval.get("approved_by") != expected["approved_by"]
            or not isinstance(latest_decision, dict)
            or latest_decision.get("event_id") != expected["approval_event_id"]
            or latest_decision.get("actor") != expected["approved_by"]
            or not isinstance(latest_decision.get("payload"), dict)
            or latest_decision["payload"].get("decision") != "approved"
            or not TaskQueue.approval_timestamp_matches_event(
                approval.get("approved_at"), latest_decision.get("created_at"),
            )):
        raise runtime_blocked_cls("video_pipeline human approval was revoked or changed before completion")

    ticket_events = queue.events(task_id, limit=500)
    artifact_events = [event for event in ticket_events
                       if event.get("event_type") == "video_pipeline.artifacts_verified"]
    review_events = [event for event in ticket_events
                     if event.get("event_type") == "video_pipeline.review_approved"]
    completed_events = [event for event in ticket_events
                        if event.get("event_type") == "video_pipeline.completed"]
    if len(artifact_events) != 1 or len(review_events) != 1 or completed_events:
        raise runtime_blocked_cls("video_pipeline completion requires exactly one artifact event, one review event, and no prior completion")

    artifact_event = artifact_events[0]
    review_event = review_events[0]
    artifact_payload = artifact_event.get("payload")
    review_payload = review_event.get("payload")
    if artifact_event.get("actor") != worker_id or not isinstance(artifact_payload, dict):
        raise runtime_blocked_cls("video_pipeline artifact verification event must be persisted by the exact Worker")
    if not isinstance(review_payload, dict) or review_event.get("actor") != reviewer_id:
        raise runtime_blocked_cls("video_pipeline review event must be persisted by the independent Reviewer")
    if review_event.get("event_id") != review_event_id:
        raise runtime_blocked_cls("video_pipeline completion review_event_id does not match the persisted review event")
    if ticket_events.index(review_event) <= ticket_events.index(artifact_event):
        raise runtime_blocked_cls("video_pipeline independent review must follow artifact verification")

    for field, expected_value in {**expected, "manifest_sha256": manifest_sha256}.items():
        if artifact_payload.get(field) != expected_value or review_payload.get(field) != expected_value:
            raise runtime_blocked_cls(f"video_pipeline artifact/review event {field} binding mismatch")
    if review_payload.get("reviewer_id") != reviewer_id or review_payload.get("decision") != "approved":
        raise runtime_blocked_cls("video_pipeline independent review event is not an approval by the declared Reviewer")

    relative_path = artifact_payload.get("manifest_relative_path")
    manifest_bytes = artifact_payload.get("manifest_bytes")
    if (not isinstance(relative_path, str) or not relative_path
            or isinstance(manifest_bytes, bool) or not isinstance(manifest_bytes, int) or manifest_bytes < 1):
        raise runtime_blocked_cls("video_pipeline artifact event is missing a bounded manifest path/byte count")
    if (review_payload.get("manifest_relative_path") != relative_path
            or review_payload.get("manifest_bytes") != manifest_bytes):
        raise runtime_blocked_cls("video_pipeline Reviewer did not approve the exact verified manifest")
    try:
        verified_manifest = LocalArtifactEvidenceVerifier(runtime.workspace).verify(
            relative_path, manifest_sha256, expected_bytes=manifest_bytes,
        )
    except (ArtifactEvidenceError, OSError, ValueError) as exc:
        raise runtime_blocked_cls(
            f"video_pipeline manifest failed independent local verification: {type(exc).__name__}"
        ) from exc

    reviewer_attestation_sha256 = verify_and_consume_video_reviewer_attestation(
        runtime, task_id=task_id, evidence=evidence, expected=expected,
        reviewer_id=reviewer_id, review_payload=review_payload,
        relative_path=relative_path, manifest_bytes=manifest_bytes,
        manifest_sha256=manifest_sha256,
    )
    return {
        "execution_task_id": task_id,
        "attempt_id": payload["attempt_id"],
        "initiative_id": payload["initiative_id"],
        "commander_plan_id": context["commander_plan"].plan_id,
        "dag_sha256": context["dag_sha256"],
        "approval_task_id": context["approval_evidence"]["approval_task_id"],
        "approval_event_id": context["approval_evidence"]["approval_event_id"],
        "approved_by": context["approval_evidence"]["approved_by"],
        "worker_id": worker_id,
        "manifest": verified_manifest,
        "artifact_event_id": artifact_event["event_id"],
        "reviewer_id": reviewer_id,
        "review_event_id": review_event_id,
        "reviewer_attestation_sha256": reviewer_attestation_sha256,
    }
