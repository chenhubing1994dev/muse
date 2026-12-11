"""Artifact verification and digest helpers extracted from muse.video_task_worker."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any


def _video_generation_input_sha256(**fields: Any) -> str:
    payload = {"schema": "muse-video-worker-generation-input-v1", **fields}
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _workspace_artifact_path(workspace: str | Path, relative_path: str, *, maximum_bytes: int) -> Path:
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ValueError("video package artifact path is missing")
    relative = Path(relative_path)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise ValueError("video package artifact path must be workspace-relative")
    root = Path(workspace).resolve()
    cursor = root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("video package artifacts may not traverse symlinks")
    target = cursor.resolve(strict=True)
    if not target.is_relative_to(root) or not target.is_file() or target.stat().st_size > maximum_bytes:
        raise ValueError("video package artifact is missing, outside workspace or oversized")
    return target


def _artifact_json(workspace: str | Path, relative_path: str, *, maximum_bytes: int) -> dict[str, Any]:
    path = _workspace_artifact_path(workspace, relative_path, maximum_bytes=maximum_bytes)
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("video package artifact root must be a JSON object")
    return value


def _json_artifact_digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()


def _load_video_brief_reference(workspace: str | Path, reference: Mapping[str, Any]) -> dict[str, Any]:
    relative_path = reference.get("brief_path")
    expected = reference.get("brief_sha256")
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("video brief reference digest is invalid")
    wrapper = _artifact_json(workspace, relative_path, maximum_bytes=262_144)
    brief = wrapper.get("video_brief")
    digest = _json_artifact_digest(brief)
    if wrapper.get("schema_version") != 1 or wrapper.get("video_brief_sha256") != digest or digest != expected:
        raise ValueError("video brief artifact digest does not match its immutable reference")
    if not isinstance(brief, dict):
        raise ValueError("video brief artifact does not contain an object")
    return brief


def _verify_background_music_reference(
    reference: Any,
) -> tuple[Path, dict[str, Any]] | None:
    """Verify the exact local BGM file and attribution bound into the approved video brief."""
    if reference is None:
        return None
    if not isinstance(reference, Mapping):
        raise ValueError("background_music reference must be an object")
    raw_path = reference.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip() or len(raw_path) > 1024:
        raise ValueError("background_music path is missing or invalid")
    candidate = Path(raw_path).expanduser()
    if (not candidate.is_absolute()
            or any(parent.is_symlink() for parent in (candidate, *candidate.parents))):
        raise ValueError("background_music path must be absolute and must not traverse symlinks")
    resolved = candidate.resolve(strict=True)
    if (not resolved.is_file()
            or resolved.suffix.casefold() not in {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".aif"}):
        raise ValueError("background_music must reference a supported regular audio file")
    size = resolved.stat().st_size
    if size <= 0 or size > 8 * 1024 * 1024 * 1024:
        raise ValueError("background_music file is empty or exceeds the 8 GiB input limit")
    expected_sha256 = reference.get("sha256")
    if (reference.get("name") != resolved.name or reference.get("bytes") != size
            or not isinstance(expected_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)):
        raise ValueError("background_music file identity does not match the approved brief")
    digest = hashlib.sha256()
    with resolved.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected_sha256:
        raise ValueError("background_music SHA-256 differs from the approved brief")
    license_name = reference.get("license")
    source_url = reference.get("source_url")
    attribution = reference.get("attribution")
    modifications = reference.get("modifications")
    required_modifications = ["trimmed_to_video_duration", "faded_out", "sidechain_ducked_under_narration"]
    if (license_name != "CC BY 4.0" or not isinstance(source_url, str)
            or not source_url.startswith("https://") or not isinstance(attribution, str)
            or not attribution.strip() or len(attribution) > 1000
            or modifications != required_modifications):
        raise ValueError("background_music license, source, attribution or modification record is incomplete")
    metadata = {
        "license": license_name, "source_url": source_url,
        "attribution": attribution, "modifications": list(modifications),
    }
    return resolved, metadata


def load_prebuilt_narration_script(
    workspace: str | Path, narration: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Load an approved narration script only when its workspace path and SHA-256 match."""
    relative_path = narration.get("script_path")
    expected = narration.get("script_sha256")
    if relative_path is None and expected is None:
        return None
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("prebuilt narration script digest is invalid")
    wrapper = _artifact_json(workspace, relative_path, maximum_bytes=131_072)
    script = wrapper.get("script")
    digest = _json_artifact_digest(script)
    if (
        wrapper.get("schema_version") != 1
        or wrapper.get("script_sha256") != digest
        or digest != expected
        or not isinstance(script, dict)
        or not isinstance(script.get("segments"), list)
    ):
        raise ValueError("prebuilt narration script is missing, malformed or has a SHA-256 mismatch")
    return script


def verify_video_package_artifacts(
    workspace: str | Path, video_brief: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Verify the exact script/storyboard/story-bible files approved with a video brief."""
    reference_fields = (
        "script_path", "script_sha256", "storyboard_path", "storyboard_sha256",
        "story_bible_path", "story_bible_sha256",
    )
    present = [video_brief.get(field) is not None for field in reference_fields]
    if not any(present):
        return None
    if not all(present):
        raise ValueError("video package contains an incomplete artifact reference set")
    script = load_prebuilt_narration_script(workspace, video_brief.get("narration", {}))
    storyboard_wrapper = _artifact_json(
        workspace, video_brief["storyboard_path"], maximum_bytes=1_048_576,
    )
    story_bible_wrapper = _artifact_json(
        workspace, video_brief["story_bible_path"], maximum_bytes=131_072,
    )
    storyboard = storyboard_wrapper.get("storyboard")
    story_bible = story_bible_wrapper.get("story_bible")
    if (
        storyboard_wrapper.get("schema_version") != 1
        or story_bible_wrapper.get("schema_version") != 1
        or _json_artifact_digest(storyboard) != video_brief["storyboard_sha256"]
        or storyboard_wrapper.get("storyboard_sha256") != video_brief["storyboard_sha256"]
        or _json_artifact_digest(story_bible) != video_brief["story_bible_sha256"]
        or story_bible_wrapper.get("story_bible_sha256") != video_brief["story_bible_sha256"]
    ):
        raise ValueError("storyboard or story-bible artifact SHA-256 validation failed")
    from muse.story_bible import validate_story_continuity
    from muse.video_workflow import validate_storyboard
    normalized_storyboard = validate_storyboard(storyboard)
    validate_story_continuity(story_bible, normalized_storyboard)
    brief_scenes = video_brief.get("scenes")
    storyboard_scenes = normalized_storyboard.get("scenes")
    if not isinstance(brief_scenes, list) or not isinstance(storyboard_scenes, list) or len(brief_scenes) != len(storyboard_scenes):
        raise ValueError("approved video brief scene count differs from its storyboard")
    for index, (brief_scene, storyboard_scene) in enumerate(zip(brief_scenes, storyboard_scenes), start=1):
        if (
            not isinstance(brief_scene, dict)
            or brief_scene.get("prompt") != storyboard_scene.get("prompt")
            or float(brief_scene.get("duration_seconds", -1)) != float(storyboard_scene.get("duration_seconds", -2))
        ):
            raise ValueError(f"approved video brief scene {index} differs from its storyboard")
    return script
