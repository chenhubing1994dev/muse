"""Pure prosody, timeline, recipe-contract, motion, and QA helpers extracted from video_product_builder."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from muse.hashing import sha256_file as _hash_file


class VideoProductError(RuntimeError):
    """A video product could not be safely built or verified."""



def _compile_cantonese_narration_payload(
    narration_script: str, narration_prosody_plan: Mapping[str, Any],
) -> list[dict[str, Any]]:
    if not isinstance(narration_script, str) or not narration_script.strip():
        raise ValueError("narration_script is required for a structured prosody plan")
    if not isinstance(narration_prosody_plan, Mapping):
        raise ValueError("narration_prosody_plan must be a mapping")
    from muse.narration_prosody_bridge import build_cantonese_tts_segments
    payload = build_cantonese_tts_segments(narration_prosody_plan)
    expected_script = "\n".join(item["text"] for item in payload)
    if expected_script != narration_script:
        raise VideoProductError("structured narration segment text does not match narration_script")
    return payload


def _build_cantonese_narration_prosody_record(
    narration_script: str, plan: Mapping[str, Any], synthesis: Mapping[str, Any],
) -> dict[str, Any]:
    payload = _compile_cantonese_narration_payload(narration_script, plan)
    plan_segments = plan.get("segments")
    runtime_segments = synthesis.get("segment_metadata")
    audio_sha256 = synthesis.get("audio_sha256")
    backend_capabilities = synthesis.get("backend_capabilities")
    applied_controls = synthesis.get("applied_controls")
    unsupported_controls = synthesis.get("unsupported_controls")
    if (synthesis.get("status") != "completed"
            or not isinstance(plan_segments, list) or len(plan_segments) != len(payload)
            or not isinstance(runtime_segments, list) or len(runtime_segments) != len(payload)
            or not isinstance(audio_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", audio_sha256)
            or backend_capabilities != ["pause_after"]
            or not isinstance(applied_controls, list) or set(applied_controls) - {"pause_after"}
            or not isinstance(unsupported_controls, list)
            or synthesis.get("segment_count") != len(payload)
            or synthesis.get("waveform_pause_accounting_verified") is not True):
        raise VideoProductError("structured narration runtime returned incomplete or inconsistent evidence")

    segment_records: list[dict[str, Any]] = []
    total_pause_frames = 0
    for index, (planned, item, actual) in enumerate(zip(plan_segments, payload, runtime_segments)):
        if not isinstance(planned, Mapping) or not isinstance(actual, Mapping):
            raise VideoProductError("structured narration segment evidence must contain mappings")
        text_sha256 = hashlib.sha256(item["text"].encode("utf-8")).hexdigest()
        pause_after_ms = int(item.get("pause_after_ms", 0))
        pause_frames = 48_000 * pause_after_ms // 1000
        if (actual.get("index") != index or actual.get("text_sha256") != text_sha256
                or actual.get("pause_after_ms") != pause_after_ms
                or actual.get("inserted_pause_frames") != pause_frames):
            raise VideoProductError(f"structured narration runtime evidence does not match segment {index}")
        requested = planned.get("requested_controls")
        unsupported = planned.get("unsupported_controls")
        planned_supported = planned.get("applied_controls")
        if (not isinstance(requested, list) or not isinstance(unsupported, list)
                or not isinstance(planned_supported, Mapping)):
            raise VideoProductError(f"structured narration plan controls are invalid for segment {index}")
        segment_records.append({
            "index": index,
            "text_sha256": text_sha256,
            "requested_controls": list(requested),
            "planned_supported_controls": sorted(planned_supported),
            "unsupported_controls": list(unsupported),
            "pause_after_ms": pause_after_ms,
            "inserted_pause_frames": pause_frames,
        })
        total_pause_frames += pause_frames

    if synthesis.get("inserted_pause_frames") != total_pause_frames:
        raise VideoProductError("structured narration total pause frames do not match per-segment evidence")
    if synthesis.get("waveform_pause_verified") is not bool(total_pause_frames):
        raise VideoProductError("structured narration waveform pause verification does not match requested pauses")

    record = {
        "schema": "muse.narration.prosody.runtime.v1",
        "backend": "canto-tts-nano",
        "backend_capabilities": list(backend_capabilities),
        "audio_effects_verified": False,
        "backend_runtime_validation": "passed",
        "waveform_pause_accounting_verified": True,
        "waveform_pause_verified": synthesis.get("waveform_pause_verified") is True,
        "human_listening_review_required": True,
        "requires_acoustic_review": True,
        "script_sha256": hashlib.sha256(narration_script.encode("utf-8")).hexdigest(),
        "segments": segment_records,
        "runtime": {
            "audio_sha256": audio_sha256,
            "sample_rate": synthesis.get("sample_rate"),
            "channels": synthesis.get("channels"),
            "frames": synthesis.get("frames"),
            "duration_seconds": synthesis.get("duration_seconds"),
            "segment_count": synthesis.get("segment_count"),
            "inserted_pause_frames": total_pause_frames,
            "inserted_pause_seconds": synthesis.get("inserted_pause_seconds"),
            "backend_capabilities": list(backend_capabilities),
            "applied_controls": list(applied_controls),
            "unsupported_controls": list(unsupported_controls),
        },
    }
    return record


def _validate_narration_timeline(video_duration: float, narration_duration: float, *, tolerance_seconds: float = 0.0) -> dict[str, Any]:
    """Reject narration that would be silently truncated by FFmpeg -shortest."""
    values = (video_duration, narration_duration, tolerance_seconds)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in values):
        raise VideoProductError("video and narration durations must be finite numbers")
    if video_duration <= 0 or narration_duration <= 0 or tolerance_seconds < 0:
        raise VideoProductError("video and narration durations must be positive")
    if narration_duration > video_duration + tolerance_seconds:
        raise VideoProductError(
            f"narration ({narration_duration:.3f}s) exceeds generated video ({video_duration:.3f}s); "
            "refusing to truncate voiceover—generate additional shots or extend the video first"
        )
    return {
        "status": "passed", "video_duration_seconds": round(float(video_duration), 6),
        "narration_duration_seconds": round(float(narration_duration), 6),
        "tolerance_seconds": float(tolerance_seconds),
        "policy": "narration_must_fit_video_no_silent_truncation",
    }


def _allocate_wan_scene_durations(
    scenes: list[dict[str, Any]], narration_duration: float, *, fps: int = 16,
    max_total_seconds: float = 60.0,
) -> list[dict[str, Any]]:
    """Extend shots in Wan's 4n+1 frame increments so narration fits before GPU work."""
    if (isinstance(narration_duration, bool) or not isinstance(narration_duration, (int, float))
            or not math.isfinite(narration_duration) or narration_duration <= 0):
        raise VideoProductError("Cantonese narration duration must be finite and positive")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise ValueError("fps must be a positive integer")
    frame_counts: list[int] = []
    for scene in scenes:
        frames = max(17, min(81, int(round(float(scene["duration_seconds"]) * fps))))
        frames = min(81, ((frames - 1 + 3) // 4) * 4 + 1)
        frame_counts.append(frames)
    target_frames = math.ceil((float(narration_duration) + 1.0 / fps) * fps - 1e-9)
    while sum(frame_counts) < target_frames:
        candidates = [index for index, frames in enumerate(frame_counts) if frames <= 77]
        if not candidates:
            raise VideoProductError(
                "Cantonese narration exceeds the maximum duration of the supplied Wan scenes; add more scenes"
            )
        index = min(candidates, key=lambda item: (frame_counts[item] / max(1.0, float(scenes[item]["duration_seconds"])), item))
        frame_counts[index] += 4
        planned_seconds = sum((frames - 1) / fps for frames in frame_counts)
        if planned_seconds > max_total_seconds + 1e-9:
            raise VideoProductError(
                "Cantonese narration cannot fit within the 60-second multi-scene preview limit; add more scenes"
            )
    planned_seconds = sum((frames - 1) / fps for frames in frame_counts)
    if planned_seconds > max_total_seconds + 1e-9:
        raise VideoProductError(
            "Cantonese narration cannot fit within the 60-second multi-scene preview limit; add more scenes"
        )
    return [
        {**scene, "duration_seconds": (frames - 1) / fps}
        for scene, frames in zip(scenes, frame_counts)
    ]


def _safe_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")

def _validate_recipe_sha256(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("recipe_sha256 must be a lowercase SHA-256 digest")
    return value

def _resolve_recipe_sha256(
    workspace: str | Path, creator_initiative_id: str | None, supplied: str | None,
) -> str | None:
    requested = _validate_recipe_sha256(supplied)
    if creator_initiative_id is None:
        return requested
    database = Path(workspace) / "data" / "initiatives" / "muse.sqlite3"
    if database.is_symlink() or not database.is_file():
        return requested
    from muse.initiative_engine import InitiativeStore

    with InitiativeStore(database) as store:
        initiative = store.get_by_id(creator_initiative_id)
        active_attempts = store.connection.execute(
            """SELECT recipe_sha256 FROM initiative_video_attempts
               WHERE initiative_id=? AND status IN ('queued','running')
               ORDER BY created_at DESC LIMIT 8""",
            (creator_initiative_id,),
        ).fetchall()
    if initiative is None:
        return requested
    try:
        concept = json.loads(initiative["concept"])
    except (TypeError, json.JSONDecodeError):
        concept = {}
    brief = concept.get("creator_brief") if isinstance(concept, dict) else None
    video = brief.get("video") if isinstance(brief, dict) else None
    brief_hash = _validate_recipe_sha256(video.get("recipe_sha256")) if isinstance(video, dict) and video.get("recipe_sha256") is not None else None

    if active_attempts:
        active_hashes = {row["recipe_sha256"] for row in active_attempts}
        if len(active_hashes) != 1:
            raise ValueError("active video attempts for this initiative have conflicting recipe fingerprints")
        active_hash = _validate_recipe_sha256(next(iter(active_hashes)))
        if requested is not None and requested != active_hash:
            raise ValueError("requested recipe fingerprint does not match the active video attempt")
        if brief_hash is not None and brief_hash != active_hash:
            raise ValueError("creator brief recipe fingerprint does not match the active video attempt")
        return active_hash
    if requested is not None and brief_hash is not None and requested != brief_hash:
        raise ValueError("requested recipe fingerprint does not match the creator brief")
    return requested if requested is not None else brief_hash





def _revalidate_claim_grounded_contract(workspace: Path, contract: dict[str, Any]) -> None:
    """Rebuild a publishable contract from the live local ResearchKnowledgeStore."""
    from muse.narration_evidence_contract import (
        build_evidence_by_claim_from_dossier,
        build_narration_evidence_contract,
    )
    from muse.research_knowledge import ResearchKnowledgeStore

    database = workspace / "data" / "research" / "knowledge.sqlite3"
    if database.is_symlink() or not database.is_file():
        raise VideoProductError("claim-grounded narration requires the live ResearchKnowledgeStore database")
    segments: list[dict[str, Any]] = []
    claim_ids: list[str] = []
    for item in contract["segments"]:
        segment = {
            "index": item["index"],
            "text": item["text"],
            "factual": item["factual"],
            "claim_ids": item["claim_ids"],
        }
        timecode = item.get("timecode")
        if isinstance(timecode, dict):
            segment["start_seconds"] = timecode.get("start_seconds")
            segment["end_seconds"] = timecode.get("end_seconds")
        segments.append(segment)
        for claim_id in item["claim_ids"]:
            if not isinstance(claim_id, str) or not re.fullmatch(r"[a-f0-9]{32}", claim_id):
                raise VideoProductError("claim-grounded narration contains an invalid Claim ID")
            if claim_id not in claim_ids:
                claim_ids.append(claim_id)

    evidence_by_claim: dict[str, list[dict[str, Any]]] = {}
    try:
        with ResearchKnowledgeStore(database) as research:
            for claim_id in claim_ids:
                try:
                    dossier = research.claim_dossier(claim_id, evidence_limit=50)
                except ValueError:
                    continue
                evidence_by_claim.update(build_evidence_by_claim_from_dossier(dossier))
        rebuilt = build_narration_evidence_contract(segments, evidence_by_claim)
    except (TypeError, ValueError, KeyError, RuntimeError) as exc:
        raise VideoProductError(
            f"claim-grounded narration could not be revalidated against ResearchKnowledgeStore: {type(exc).__name__}"
        ) from None
    if rebuilt != contract:
        raise VideoProductError(
            "claim-grounded narration contract does not match live ResearchKnowledgeStore reviews and citations"
        )


def _build_visual_quality_evidence(video_path: Path) -> tuple[dict[str, Any], bytes, dict[str, Any]]:
    """Create bounded visual diagnostics and a manifest summary without granting release approval."""
    from muse.video_visual_quality import analyze_video_visual_quality
    try:
        report = analyze_video_visual_quality(video_path)
    except Exception as exc:
        report = {
            "schema_version": 1, "status": "unavailable",
            "method": "opencv_sampled_visual_diagnostics_v1",
            "semantic_recognition": False, "reason": f"analysis_failed:{type(exc).__name__}",
            "frames": [], "temporal": None, "signals": [],
        }
    report_bytes = _safe_json(report)
    digest = hashlib.sha256(report_bytes).hexdigest()
    signals = report.get("signals") if isinstance(report, dict) else []
    if not isinstance(signals, list):
        signals = []
    summary = {
        "status": report.get("status", "unavailable"),
        "report": "visual-quality-report.json",
        "sha256": digest,
        "method": report.get("method"),
        "signal_count": len(signals),
        "semantic_recognition": False,
        "review_required": True,
    }
    return report, report_bytes, summary


def _finalize_video_metadata(
    source_metadata: dict[str, Any], qa_report: dict[str, Any], output_path: Path,
    *, motion: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Keep generated-source facts while making the product metrics describe the final MP4."""
    result = dict(source_metadata)
    source_duration = (motion or {}).get("source_duration_seconds")
    if not isinstance(source_duration, (int, float)) or isinstance(source_duration, bool) or not math.isfinite(source_duration):
        source_duration = result.get("duration_seconds")
    source_frames = result.get("frames")
    if isinstance(source_duration, (int, float)) and not isinstance(source_duration, bool) and math.isfinite(source_duration):
        result["source_duration_seconds"] = float(source_duration)
    if isinstance(source_frames, int) and not isinstance(source_frames, bool) and source_frames >= 0:
        result["source_frames"] = source_frames

    media = qa_report.get("metadata") if isinstance(qa_report, dict) else None
    if isinstance(media, dict):
        for key in ("duration_seconds", "width", "height", "fps"):
            value = media.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                result[key] = value
        audio_codecs = media.get("audio_codecs")
        if isinstance(audio_codecs, list):
            result["has_audio"] = bool(audio_codecs)
    fps, duration = result.get("fps"), result.get("duration_seconds")
    if (isinstance(fps, (int, float)) and not isinstance(fps, bool) and math.isfinite(fps)
            and isinstance(duration, (int, float)) and not isinstance(duration, bool) and math.isfinite(duration)):
        result["frames"] = max(0, int(round(float(fps) * float(duration))))
    result["bytes"] = output_path.stat().st_size
    return result


def _default_scene_motion_directives(scene_count: int) -> list[dict[str, str]]:
    """Apply subtle deterministic camera motion so imported static shots do not remain inert."""
    if isinstance(scene_count, bool) or not isinstance(scene_count, int) or scene_count < 1:
        raise ValueError("scene_count must be a positive integer")
    camera_moves = ("push_in", "drift_left", "pull_out", "rise", "drift_right")
    return [
        {"camera_move": camera_moves[index % len(camera_moves)], "vfx": "none"}
        for index in range(scene_count)
    ]

_SCENE_COMPOSITION_FIELDS = (
    "subject_center_x", "subject_center_y", "subject_scale",
    "negative_space_left", "negative_space_right",
    "negative_space_top", "negative_space_bottom", "motion_level",
)


def _content_aware_scene_motion_directives(
    scene_analysis_metadata: Any, *, scene_count: int | None = None,
    metadata_source: str = "caller_supplied",
) -> list[dict[str, Any]]:
    """Choose conservative camera moves from caller-supplied, normalized composition facts.
    This deliberately does not infer visual facts from media. Missing, malformed or
    mismatched metadata falls back for the entire sequence to the stable legacy cycle.
    """
    count = scene_count
    if count is None and isinstance(scene_analysis_metadata, list):
        count = len(scene_analysis_metadata)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("scene_count must be a positive integer")

    valid = isinstance(scene_analysis_metadata, list) and len(scene_analysis_metadata) == count
    normalized: list[dict[str, float]] = []
    if valid:
        for scene in scene_analysis_metadata:
            if not isinstance(scene, dict) or any(
                isinstance(scene.get(field), bool)
                or not isinstance(scene.get(field), (int, float))
                or not math.isfinite(scene[field])
                or not 0.0 <= scene[field] <= 1.0
                for field in _SCENE_COMPOSITION_FIELDS
            ):
                valid = False
                break
            normalized.append({field: float(scene[field]) for field in _SCENE_COMPOSITION_FIELDS})

    if not valid:
        return _default_scene_motion_directives(count)
    directives: list[dict[str, Any]] = []
    for scene in normalized:
        move = "none"
        if scene["motion_level"] >= 0.7:
            move = "none"
        elif scene["subject_scale"] <= 0.3:
            move = "push_in"
        elif scene["subject_scale"] >= 0.7:
            move = "pull_out"
        if move == "none" and scene["subject_center_x"] <= 0.5:
            if scene["negative_space_right"] - scene["negative_space_left"] >= 0.25:
                move = "drift_right"
        elif move == "none" and scene["subject_center_x"] >= 0.5:
            if scene["negative_space_left"] - scene["negative_space_right"] >= 0.25:
                move = "drift_left"


        directives.append({
            "camera_move": move, "vfx": "none", "strategy": "explicit_composition_v1",
            "metadata_source": metadata_source, "scene_analysis": scene,
        })
    return directives

def _quality_gate_summary(report: dict[str, Any]) -> dict[str, Any]:
    status = report.get("status")
    if status not in {"passed", "failed", "blocked"}:
        status = "failed"
    reason = {
        "passed": "editorial_rights_disclosure_platform_and_account_review_required",
        "failed": "technical_qa_failed",
        "blocked": "technical_qa_blocked_missing_or_unavailable_tools",
    }[status]
    publication_status = {
        "passed": "pending_human_editorial_rights_and_platform_review",
        "failed": "blocked_technical_qa",
        "blocked": "blocked_environment_or_missing_tools",
    }[status]
    raw_warnings = report.get("warnings")
    warnings = [item for item in raw_warnings if isinstance(item, dict)] if isinstance(raw_warnings, list) else []
    warning_codes = sorted({item["code"] for item in warnings if isinstance(item.get("code"), str)})
    return {
        "schema_version": 1,
        "status": status,
        "status_semantics": "technical_mp4_qa_only",
        "technical_qa_status": status,
        "passed": status == "passed",
        "ready_to_publish": False,
        "publication_status": publication_status,
        "publication_blocking_reason": reason,
        "blocking_reason": reason,
        "review_warning_count": len(warnings),
        "review_warning_codes": warning_codes,
        "warning_review_required": bool(warnings),
        "report": "qa-report.json",
    }


def _require_mp4_qa_pass(report: dict[str, Any], *, context: str) -> None:
    """Fail closed unless FFprobe metadata and the complete FFmpeg decode passed."""
    if not isinstance(report, dict):
        raise VideoProductError(f"{context} MP4 QA report is missing; refusing to publish")
    checks = report.get("checks")
    required_checks = (
        "container", "video_stream", "duration", "dimensions",
        "frame_rate", "audio_stream", "file_size", "full_decode",
    )
    failed = [
        name for name in required_checks
        if not isinstance(checks, dict)
        or not isinstance(checks.get(name), dict)
        or checks[name].get("passed") is not True
    ]
    metadata = report.get("metadata")
    digest = report.get("sha256")
    metadata_valid = (
        isinstance(metadata, dict)
        and isinstance(metadata.get("format_name"), str)
        and "mp4" in metadata["format_name"].lower().split(",")
        and isinstance(metadata.get("duration_seconds"), (int, float))
        and math.isfinite(metadata["duration_seconds"])
        and metadata["duration_seconds"] > 0
        and isinstance(metadata.get("width"), int) and metadata["width"] > 0
        and isinstance(metadata.get("height"), int) and metadata["height"] > 0
        and isinstance(metadata.get("fps"), (int, float))
        and math.isfinite(metadata["fps"]) and metadata["fps"] > 0
        and isinstance(metadata.get("file_bytes"), int) and metadata["file_bytes"] > 0
    )
    if (
        report.get("status") != "passed" or failed or not metadata_valid
        or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        status = report.get("status")
        failed_text = ",".join(failed) if failed else "none"
        raise VideoProductError(
            f"{context} MP4 integrity gate failed (status={status}; failed_checks={failed_text}; "
            f"metadata_valid={metadata_valid}); refusing to publish"
        )
