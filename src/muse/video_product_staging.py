"""Motion profile, attempt staging directory, and checkpoint artifact helpers for VideoProductBuilder."""
from __future__ import annotations

import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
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


def write_packaged_clip_artifacts(
    *,
    staging: Path,
    rendered: Path,
    source: Path,
    source_size: int,
    source_sha256: str,
    title: str,
    production_mode: str,
    metadata: dict[str, Any],
    video_metadata: dict[str, Any],
    video_duration: float,
    motion: dict[str, Any],
    effective_motion_profile: str,
    visual_quality_summary: dict[str, Any],
    visual_quality_bytes: bytes,
    storyboard: dict[str, Any],
    qa_report: dict[str, Any],
    quality_gate: dict[str, Any],
    ai_generation: dict[str, Any],
    fingerprint: str,
    builder_version: str,
    identity: str,
    version: str,
    normalized_source_assets: list[dict[str, Any]],
    scene_asset_facts: list[dict[str, Any]],
    scene_asset_copies: list[tuple[Path, str]],
    narration: Path | None,
    narration_script: str | None,
    narration_fact: dict[str, Any] | None,
    narration_synthesis_fact: dict[str, Any] | None,
    narration_prosody: dict[str, Any] | None,
    narration_timeline: dict[str, Any] | None,
    narration_evidence_contract: dict[str, Any] | None,
    subtitles: Path | None,
    subtitle_fact: dict[str, Any] | None,
    asr_fact: dict[str, Any] | None,
    background_music: Path | None,
    background_music_member: str | None,
    background_music_fact: dict[str, Any] | None,
    background_music_metadata: dict[str, Any] | None,
    background_music_mix: dict[str, Any] | None,
    safe_json_fn: Callable[[Any], bytes],
    hash_file_fn: Callable[[Path], dict[str, Any]],
    error_cls: type[Exception],
) -> None:
    """Write README, storyboard, QA reports, product.zip, and manifest.json into staging."""
    if production_mode == "local_asset_assembly":
        readme = (
            f"# {title.strip()}\n\nMuse 本地素材 + Cantonese TTS + Remotion / FFmpeg 视频产品。\n\n"
            f"- 来源素材：{len(normalized_source_assets)} 项（文件名、字节数与 SHA-256 已记录）\n"
            f"- 渲染器：{metadata.get('model', 'Remotion + FFmpeg')}\n"
            f"- 分辨率：{metadata.get('width', '未知')}×{metadata.get('height', '未知')}\n"
            f"- 帧率：{video_metadata.get('fps', '未知')} fps\n"
            f"- 时长：{video_metadata.get('duration_seconds', '未知')} 秒\n"
            f"- 旁白引擎：{narration_synthesis_fact.get('engine') if narration_synthesis_fact else '未提供'}；"
            f"许可证：{narration_synthesis_fact.get('license') if narration_synthesis_fact else '未记录'}；"
            f"语言：{narration_synthesis_fact.get('language') if narration_synthesis_fact else '未记录'}；"
            f"ASR：{asr_fact.get('status') if asr_fact else '未执行'}；"
            f"字幕：{'已加入' if subtitles else '未提供'}。\n"
            f"- Remotion 动效：{motion.get('profile', 'none')}；视觉诊断：{visual_quality_summary['status']}；必须人工审片。\n"
            "AI 镜头生成：未执行；本路径不调用 ComfyUI / Wan。\n"
            "技术质检通过不代表内容、事实、版权/肖像、披露或平台审核通过。\n"
        ).encode("utf-8")
    else:
        readme = (
            f"# {title.strip()}\n\nMuse 本地 AI 视频产品。此包由已完成的本机生成 MP4 恢复封装。\n\n"
            f"- 模型：{metadata.get('model', '未记录')}\n- 画幅：{metadata.get('aspect_ratio', '未记录')}\n"
            f"- 分辨率：{metadata.get('width', '未知')}×{metadata.get('height', '未知')}\n"
            f"- 帧率：{video_metadata.get('fps', '未知')} fps\n"
            f"- 时长：{video_metadata.get('duration_seconds', '未知')} 秒\n"
            f"- 旁白：{'已加入音轨' if narration else '未提供音轨'}；引擎：{narration_synthesis_fact.get('engine') if narration_synthesis_fact else '未记录'}；"
            f"许可证：{narration_synthesis_fact.get('license') if narration_synthesis_fact else '未记录'}；字幕：{'已加入' if subtitles else '未提供'}。\n"
            f"- 视觉诊断：{visual_quality_summary['status']}；信号 {visual_quality_summary['signal_count']}；必须人工审片。\n"
            "本版本为 480P 生成母版；发布前必须使用真实 AI 超分达到至少 720P，并完成逐镜人工审片。\n"
            "技术质检通过不代表内容、事实、版权/肖像、披露或平台审核通过。\n"
        ).encode("utf-8")
    (staging / "README.md").write_bytes(readme)
    (staging / "storyboard.json").write_bytes(safe_json_fn(storyboard))
    (staging / "qa-report.json").write_bytes(safe_json_fn(qa_report))
    (staging / "visual-quality-report.json").write_bytes(visual_quality_bytes)
    if background_music_metadata is not None:
        publish_copy = (
            "# 发布文案草稿\n\n"
            f"{title.strip()}\n\n"
            "发布时请在视频描述中保留以下音乐署名：\n\n"
            f"{background_music_metadata['attribution']}\n"
        )
        (staging / "publish-copy.md").write_text(publish_copy, encoding="utf-8")
    with zipfile.ZipFile(staging / "product.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(staging / "README.md", "README.md")
        archive.write(staging / "storyboard.json", "storyboard.json")
        archive.write(staging / "qa-report.json", "qa-report.json")
        archive.write(staging / "visual-quality-report.json", "visual-quality-report.json")
        archive.write(rendered, "video.mp4")
        if background_music_metadata is not None:
            archive.write(staging / "publish-copy.md", "publish-copy.md")
        for copy_path, archive_path in scene_asset_copies:
            archive.write(copy_path, archive_path)
        if narration is not None:
            archive.write(narration, "narration/voiceover" + narration.suffix.casefold())
            if narration_script:
                script_path = staging / "narration-script.txt"
                script_path.write_text(narration_script, encoding="utf-8")
                archive.write(script_path, "narration/script.txt")
        if background_music is not None and background_music_member is not None:
            archive.write(background_music, background_music_member)
        if subtitles is not None:
            archive.write(subtitles, "subtitles.srt")
    file_names = [
        "README.md",
        "storyboard.json",
        "qa-report.json",
        "visual-quality-report.json",
        "video.mp4",
        "product.zip",
    ]
    if background_music_metadata is not None:
        file_names.append("publish-copy.md")
    if subtitles is not None:
        shutil.copyfile(subtitles, staging / "subtitles.srt")
        if subtitle_fact is None or hash_file_fn(staging / "subtitles.srt") != subtitle_fact["sha256"]:
            raise error_cls("subtitle SRT changed while being packaged")
        file_names.append("subtitles.srt")
    files = {name: hash_file_fn(staging / name) for name in file_names}
    video_metadata["output"] = "video.mp4"
    video_metadata["motion"] = motion
    if production_mode == "local_asset_assembly":
        local_tools_invoked = ["ffmpeg", "ffprobe"]
        if narration is not None:
            local_tools_invoked.append(
                str(narration_synthesis_fact.get("engine") or "canto_tts")
                if narration_synthesis_fact
                else "canto_tts"
            )
        if asr_fact is not None:
            local_tools_invoked.append("cantonese_asr")
        if effective_motion_profile != "none":
            local_tools_invoked.extend(["node", "remotion"])
    else:
        local_tools_invoked = ["comfyui", "wan21"]
        if narration_synthesis_fact is not None:
            local_tools_invoked.append(str(narration_synthesis_fact.get("engine") or "tts"))
        elif narration is not None:
            local_tools_invoked.append("canto_tts")
        if narration is not None:
            local_tools_invoked.append("ffmpeg")
        if effective_motion_profile != "none":
            local_tools_invoked.extend(["node", "remotion", "ffmpeg"])
    manifest = {
        "schema_version": 1,
        "builder_version": builder_version,
        "product_kind": "video_creator",
        "initiative_id": identity,
        "version_id": version,
        "title": title.strip(),
        "status": "testing",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "production_mode": production_mode,
        "ai_generation": ai_generation,
        "input_sha256": fingerprint,
        "files": files,
        "video_metadata": video_metadata,
        "quality_gate": quality_gate,
        "noise_floor": qa_report.get("noise_floor"),
        "visual_quality": visual_quality_summary,
        "generated_clip": {"name": source.name, "bytes": source_size, "sha256": source_sha256},
        **(
            {
                "recipe_provenance": {
                    "schema_version": 1,
                    "recipe_sha256": metadata["recipe_sha256"],
                    "relationship": "recipe_reference",
                }
            }
            if metadata.get("recipe_sha256")
            else {}
        ),
        "scene_assets": scene_asset_facts,
        "subtitles": subtitle_fact,
        "narration_asr": asr_fact,
        "narration_timeline": narration_timeline,
        "background_music": (
            {
                **background_music_fact,
                **(dict(background_music_metadata) if background_music_metadata is not None else {}),
                "archive_path": background_music_member,
                "mix": {
                    "method": "ffmpeg_sidechaincompress",
                    "voice_gain": 2.0,
                    "music_gain": 0.22,
                    "threshold": 0.025,
                    "ratio": 8,
                    "attack_ms": 20,
                    "release_ms": 450,
                    "trim_method": "ffmpeg_atrim_to_video_duration",
                    "trimmed_duration_seconds": round(video_duration, 6),
                    "fade_out_seconds": background_music_mix.get("fade_out_seconds", 0)
                    if background_music_mix
                    else 0,
                    "loudness_normalization": {
                        "method": "ffmpeg_loudnorm_two_pass",
                        "target_lufs": -16,
                        "true_peak_db": -1.5,
                        "lra": 11,
                    },
                },
            }
            if background_music_fact
            else None
        ),
        "source_assets": normalized_source_assets,
        "audio_asset": narration_fact,
        "narration_synthesis": narration_synthesis_fact,
        "narration": (
            {
                "script": narration_script,
                "language": (narration_synthesis_fact.get("language") or "zh-HK")
                if narration_synthesis_fact
                else "zh-HK",
                "loudness_normalization": {
                    "method": "ffmpeg_loudnorm",
                    "target_lufs": -16,
                    "true_peak_db": -1.5,
                    "lra": 11,
                },
                "audio_file": "narration/voiceover" + narration.suffix.casefold(),
                **({"synthesis": narration_synthesis_fact} if narration_synthesis_fact is not None else {}),
                **({"prosody": narration_prosody} if narration_prosody is not None else {}),
                **({"subtitles_file": "subtitles.srt"} if subtitles else {}),
                **({"asr_status": asr_fact["status"]} if asr_fact else {}),
                **({"background_music_file": background_music_member} if background_music_member else {}),
            }
            if narration
            else None
        ),
        **(
            {"narration_evidence_contract": narration_evidence_contract}
            if narration_evidence_contract is not None
            else {}
        ),
        **({"background_music_mix": background_music_mix} if background_music_mix else {}),
        "execution": {
            "local_tools_invoked": local_tools_invoked,
            "ai_generation": ai_generation,
        },
    }
    (staging / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
