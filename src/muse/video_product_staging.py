"""Motion profile, attempt staging directory, and checkpoint artifact helpers for VideoProductBuilder."""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any, Callable


def apply_motion_profile(
    motion_workspace: Path,
    base_video: Path,
    output_video: Path,
    *,
    motion_profile: str,
    title: str,
    width: int,
    height: int,
    fps: int,
    ffmpeg_path: str,
    ffprobe_path: str,
    timeout_seconds: int,
    audio_mode: str = "narration",
    scene_assets: list[Path] | None = None,
    image_seconds: float = 4.0,
    shot_directives: list[dict[str, Any]] | None = None,
    default_motion_directives_fn: Callable[[int], list[dict[str, Any]]],
    error_cls: type[Exception],
) -> dict[str, Any]:
    """Apply optional Remotion motion stage to a video clip."""
    if motion_profile == "none":
        base_video.replace(output_video)
        return {"status": "disabled", "profile": "none"}
    if motion_profile not in {"brand_intro_outro", "brand_scene_transitions"}:
        raise ValueError("motion_profile must be none, brand_intro_outro or brand_scene_transitions")
    from muse.remotion_motion import RemotionMotionAdapter, RemotionMotionError

    try:
        adapter = RemotionMotionAdapter(
            motion_workspace,
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            timeout_seconds=timeout_seconds,
        )
        scene_motion = None
        motion_source = base_video
        if motion_profile == "brand_scene_transitions":
            if not scene_assets:
                raise ValueError("brand_scene_transitions requires at least one source scene")
            motion_source = base_video.parent / "scene-timeline.mp4"
            scene_motion = adapter.render_scene_timeline(
                scene_assets,
                base_video,
                motion_source,
                width=width,
                height=height,
                fps=fps,
                image_seconds=image_seconds,
                shot_directives=shot_directives or default_motion_directives_fn(len(scene_assets)),
            )
        result = adapter.render(
            motion_source,
            output_video,
            title=title,
            width=width,
            height=height,
            fps=fps,
            audio_mode=audio_mode,
        )
        if scene_motion is not None:
            result["scene_timeline"] = scene_motion
            result["transition"] = scene_motion["transition"] + "_plus_bookend_crossfade"
            result["scene_count"] = scene_motion["scene_count"]
            result["scene_transition_seconds"] = scene_motion["transition_seconds"]
    except (OSError, ValueError, RemotionMotionError) as exc:
        raise error_cls(f"Remotion motion stage failed: {exc}") from exc
    if result.get("status") != "completed" or not output_video.is_file():
        raise error_cls("Remotion motion stage did not produce a verified MP4")
    return result


def resolve_attempt_staging_directory(
    workspace: Path,
    supplied: str | Path,
    *,
    error_cls: type[Exception],
) -> Path:
    """Validate and resolve a bounded attempt staging directory inside the workspace."""
    raw = Path(supplied)
    candidate = raw if raw.is_absolute() else workspace / raw
    if any(part in {".", ".."} for part in candidate.parts[1:]):
        raise error_cls("attempt staging directory must not traverse directories")
    supplied_cursor = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        supplied_cursor = supplied_cursor / part
        try:
            supplied_info = supplied_cursor.lstat()
        except FileNotFoundError as exc:
            raise error_cls("attempt staging directory must already exist") from exc
        if supplied_cursor.is_symlink() or bool(getattr(supplied_info, "st_file_attributes", 0) & 0x400):
            raise error_cls("attempt staging path must not contain symlinks or reparse points")
    root = workspace.resolve(strict=True)
    try:
        resolved_candidate = candidate.resolve(strict=True)
        relative = resolved_candidate.relative_to(root)
    except (OSError, ValueError) as exc:
        raise error_cls("attempt staging directory must be inside the workspace") from exc
    parts = relative.parts
    if (
        len(parts) not in {3, 4}
        or parts[:2] != ("data", "video_attempt_staging")
        or not re.fullmatch(r"[0-9a-f]{32}", parts[2])
        or (len(parts) == 4 and not re.fullmatch(r"epoch_[1-9][0-9]{0,8}", parts[3]))
    ):
        raise error_cls(
            "attempt staging directory must be data/video_attempt_staging/<attempt_id>[/epoch_<lease_epoch>]"
        )
    current = root
    for part in parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError as exc:
            raise error_cls("attempt staging directory must already exist") from exc
        if (
            current.is_symlink()
            or bool(getattr(info, "st_file_attributes", 0) & 0x400)
            or not current.is_dir()
        ):
            raise error_cls("attempt staging path must contain only regular directories")
    resolved = current.resolve(strict=True)
    if resolved != current or not resolved.is_relative_to(root):
        raise error_cls("attempt staging directory escapes the workspace")
    return resolved


def resolve_checkpoint_scene_artifact(
    workspace: Path,
    relative_path: str,
    *,
    max_product_bytes: int,
    error_cls: type[Exception],
) -> Path:
    """Validate and resolve a bounded workspace-relative MP4 checkpoint scene artifact."""
    if (
        not isinstance(relative_path, str)
        or not relative_path
        or len(relative_path) > 1024
        or "\\" in relative_path
        or ":" in relative_path
    ):
        raise error_cls("resume artifact path must be a bounded workspace-relative POSIX path")
    relative = PurePosixPath(relative_path)
    if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise error_cls("resume artifact path must not be absolute or traverse directories")
    root = workspace.resolve(strict=True)
    current = root
    for part in relative.parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError as exc:
            raise error_cls("resume artifact is missing") from exc
        if current.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400):
            raise error_cls("resume artifact path must not contain symlinks or reparse points")
    resolved = current.resolve(strict=True)
    info = resolved.stat()
    if (
        not resolved.is_relative_to(root)
        or not resolved.is_file()
        or info.st_size <= 12
        or info.st_size > max_product_bytes
    ):
        raise error_cls("resume artifact must be a regular bounded MP4 inside the workspace")
    with resolved.open("rb") as stream:
        if stream.read(12)[4:8] != b"ftyp":
            raise error_cls("resume artifact is not a valid MP4 container")
    return resolved
