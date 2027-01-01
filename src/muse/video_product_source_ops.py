"""Source-folder assembly, Cantonese narration wrapper, and creator artifact recording for VideoProductBuilder."""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.video_product_helpers import (
    VideoProductError,
    _build_cantonese_narration_prosody_record,
    _compile_cantonese_narration_payload,
    _content_aware_scene_motion_directives,
    _finalize_video_metadata,
    _hash_file,
    _quality_gate_summary,
    _safe_json,
)
from muse.video_qa import map_warnings_to_storyboard_scenes


def _read_user_storyboard(source: Path, assets: list[Path]) -> tuple[dict[str, Any] | None, list[dict[str, Any]] | None]:
    """Load the optional first-party storyboard and translate its camera choices to Remotion presets."""
    manifest_path = source / "storyboard.json"
    if not manifest_path.exists():
        return None, None
    if manifest_path.is_symlink() or not manifest_path.is_file() or manifest_path.stat().st_size > 128 * 1024:
        raise VideoProductError("storyboard.json must be a regular file no larger than 128 KiB")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VideoProductError("storyboard.json could not be read as valid UTF-8 JSON") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != "magic-button.storyboard.v1":
        raise VideoProductError("storyboard.json uses an unsupported schema")
    scenes = manifest.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != len(assets) or not scenes:
        raise VideoProductError("storyboard scene count must match the imported image count")
    expected_names = [path.name for path in assets]
    if [item.get("file") if isinstance(item, dict) else None for item in scenes] != expected_names:
        raise VideoProductError("storyboard scene files must match the imported image order")
    camera_map = {
        "固定镜头": "none", "快速推近": "push_in", "缓慢推近": "push_in",
        "缓慢拉远": "pull_out", "轻微横移": "drift_left", "跟随拍摄": "drift_right",
        "环绕主体": "rise", "俯拍": "rise",
    }
    framing_map = {
        "特写": "close_up", "近景": "close", "中近景": "medium_close",
        "中景": "medium", "全景": "wide", "远景": "extreme_wide",
    }
    vfx_map = {
        "直接切": "none", "动作匹配": "embers", "叠化": "mist",
        "节奏切": "ink", "淡出": "moonlight", "闪白": "moonlight",
    }
    transition_map = {
        "直接切": "cut", "动作匹配": "wipe", "叠化": "fade",
        "节奏切": "cut", "淡出": "fade", "闪白": "wipe",
    }
    accents = ["#789b88", "#d8c49a", "#a8cbb4"]
    directives: list[dict[str, Any]] = []
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise VideoProductError(f"storyboard scene {index + 1} must be an object")
        movement = scene.get("movement", "固定镜头")
        framing = scene.get("framing", "中景")
        transition = scene.get("transition", "直接切")
        subtitle = scene.get("subtitle", "")
        seconds = scene.get("seconds", 4)
        if movement not in camera_map or framing not in framing_map or transition not in vfx_map:
            raise VideoProductError(f"storyboard scene {index + 1} has an unsupported framing, camera or transition choice")
        if not isinstance(subtitle, str) or len(subtitle) > 240:
            raise VideoProductError(f"storyboard scene {index + 1} subtitle must be a string of at most 240 characters")
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or not 0.5 <= seconds <= 60:
            raise VideoProductError(f"storyboard scene {index + 1} duration must be between 0.5 and 60 seconds")
        directives.append({
            "camera_move": camera_map[movement], "framing": framing_map[framing],
            "vfx": vfx_map[transition], "transition": transition_map[transition],
            "duration_seconds": float(seconds), "subtitle": subtitle.strip(),
            "accent": accents[index % len(accents)],
        })
    return manifest, directives


def build_video_product_from_source(
    builder: Any,
    source_key: str,
    title: str,
    *,
    audio_name: str | None = None,
    audio_mode: str = "music",
    narration_script: str | None = None,
    aspect_ratio: str = "16:9",
    fps: int = 30,
    image_seconds: float = 4.0,
    encoder: str = "auto",
    timeout_seconds: int = 3600,
    motion_profile: str = "none",
    creator_initiative_id: str | None = None,
    evolution_cycle_id: str | None = None,
    scene_analysis_metadata: list[dict[str, Any]] | None = None,
    discover_media_tools_fn: Callable[[], Any],
    assemble_video_from_folder_fn: Callable[..., dict[str, Any]],
    probe_media_duration_fn: Callable[..., float],
    inspect_product_video_fn: Callable[..., dict[str, Any]],
    max_product_bytes: int,
) -> dict[str, Any]:
    """Assemble and package a verified video product from a local data/video_sources/<key> folder."""
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        raise ValueError("title must contain 1-160 characters")
    if audio_mode not in {"music", "narration"}:
        raise ValueError("audio_mode must be music or narration")
    if narration_script is not None:
        if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20_000:
            raise ValueError("narration_script must contain 1-20000 characters")
        if audio_name is not None and audio_mode == "narration":
            raise ValueError("use narration_script for voiceover; an audio file can only be background music in this mode")
    if isinstance(image_seconds, bool) or not isinstance(image_seconds, (int, float)) or not math.isfinite(image_seconds) or not 0.5 <= image_seconds <= 60:
        raise ValueError("image_seconds must be between 0.5 and 60")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or timeout_seconds < 1:
        raise ValueError("timeout_seconds must be a positive integer")
    if aspect_ratio not in {"16:9", "9:16", "1:1"}:
        raise ValueError("aspect_ratio must be 16:9, 9:16 or 1:1")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps not in {24, 25, 30, 50, 60}:
        raise ValueError("fps must be one of 24, 25, 30, 50 or 60")

    if encoder not in {"auto", "amf", "software"}:
        raise ValueError("encoder must be auto, amf or software")
    if motion_profile not in {"none", "brand_intro_outro", "brand_scene_transitions"}:
        raise ValueError("motion_profile must be none, brand_intro_outro or brand_scene_transitions")
    source, assets, audio = builder._source(source_key, audio_name)
    user_storyboard, user_shot_directives = _read_user_storyboard(source, assets)
    analysis_source = "caller_supplied"
    scene_analysis_report = None
    if motion_profile == "brand_scene_transitions" and scene_analysis_metadata is None and user_shot_directives is None:
        try:
            from .scene_analysis import analyze_scene_assets
            analysis = analyze_scene_assets(assets)
            if isinstance(analysis, dict):
                scene_analysis_report = {
                    key: analysis[key] for key in (
                        "status", "source", "semantic_recognition", "reason", "motion_diagnostics",
                    ) if key in analysis
                }
            if analysis.get("status") == "completed" and isinstance(analysis.get("scenes"), list):
                scene_analysis_metadata = analysis["scenes"]
                analysis_source = str(analysis.get("source") or "local_visual_heuristic")
        except Exception:
            # Optional analysis must never prevent the established safe fallback.
            scene_analysis_metadata = None
            scene_analysis_report = {"status": "unavailable", "reason": "analysis_exception"}
    shot_directives = (
        user_shot_directives or _content_aware_scene_motion_directives(
            scene_analysis_metadata, scene_count=len(assets), metadata_source=analysis_source,
        )
        if motion_profile == "brand_scene_transitions" else None
    )
    inventory = discover_media_tools_fn()
    tools = {item.tool_id: item.executable for item in inventory.tools}
    ffmpeg, ffprobe = tools.get("ffmpeg"), tools.get("ffprobe")
    if not ffmpeg or not ffprobe:
        raise VideoProductError("FFmpeg and FFprobe must both be installed")
    source_facts = [{"name": path.name, "bytes": path.stat().st_size, "sha256": _hash_file(path)} for path in assets]
    audio_fact = ({"name": audio.name, "bytes": audio.stat().st_size, "sha256": _hash_file(audio)} if audio else None)
    identity = hashlib.sha256(("muse-video:" + source_key + ":" + title.strip()).encode("utf-8")).hexdigest()[:32]
    settings = {"aspect_ratio": aspect_ratio, "fps": fps, "image_seconds": float(image_seconds), "encoder": encoder, "audio_mode": audio_mode, "motion_profile": motion_profile}
    if narration_script is not None:
        settings["narration_script_sha256"] = hashlib.sha256(narration_script.strip().encode("utf-8")).hexdigest()
        settings["narration_tts_engine"] = "canto-tts-nano"
        settings["narration_asr_model"] = "whisper-small-cantonese"
    if shot_directives is not None:
        settings["shot_directives"] = shot_directives
    if scene_analysis_report is not None:
        settings["scene_analysis"] = scene_analysis_report
    if user_storyboard is not None:
        settings["user_storyboard_sha256"] = _hash_file(source / "storyboard.json")
        settings["user_storyboard_schema"] = user_storyboard["schema"]
    fingerprint = hashlib.sha256(_safe_json({"builder_version": builder.BUILDER_VERSION, "assets": source_facts, "audio": audio_fact, "settings": settings})).hexdigest()
    version = fingerprint[:20]
    _, products_root = builder._roots()
    initiative_root = products_root / identity
    target = initiative_root / version
    for path in (initiative_root, target):
        if path.is_symlink():
            raise VideoProductError("video product destination must not contain symlinks")

    if target.exists():
        result = builder.verify_path(products_root, identity, version)
        return builder._record_creator_artifact(result, title=title, prompt="", creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id)
    initiative_root.mkdir(parents=True, exist_ok=True)
    if initiative_root.is_symlink() or initiative_root.resolve().parent != products_root:
        raise VideoProductError("video product destination escapes product root")
    width, height = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}[aspect_ratio]
    staging = Path(tempfile.mkdtemp(prefix=".video-product-", dir=initiative_root))
    try:
        base_rendered = staging / "base-video.mp4"
        rendered = staging / "video.mp4"
        result = assemble_video_from_folder_fn(
            source, base_rendered, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe,
            available_encoders=inventory.hardware_encoders,
            audio_path=audio if narration_script is None else None,
            audio_mode=audio_mode, image_seconds=float(image_seconds), width=width,
            height=height, fps=fps, encoder_preference=encoder, timeout_seconds=timeout_seconds,
        )
        if result.get("status") != "completed":
            raise VideoProductError("video assembly failed: " + str(result.get("error") or result.get("stage") or result.get("status")))
        source_root = builder.workspace / "data" / "video_sources"
        if source.is_symlink() or source.resolve().parent != source_root.resolve() or any(path.is_symlink() or path.resolve().parent != source.resolve() for path in assets):
            raise VideoProductError("video source path changed or became unsafe during rendering")
        if audio and (audio.is_symlink() or audio.resolve().parent != source.resolve()):
            raise VideoProductError("audio source path changed or became unsafe during rendering")
        current_source_facts = [{"name": path.name, "bytes": path.stat().st_size, "sha256": _hash_file(path)} for path in assets]
        current_audio_fact = ({"name": audio.name, "bytes": audio.stat().st_size, "sha256": _hash_file(audio)} if audio else None)
        if current_source_facts != source_facts or current_audio_fact != audio_fact:
            raise VideoProductError("source assets changed during rendering; refusing to publish an inconsistent product")
        motion = builder._apply_motion_profile(
            base_rendered, rendered, motion_profile=motion_profile, title=title.strip(),
            width=width, height=height, fps=fps, ffmpeg_path=ffmpeg,
            ffprobe_path=ffprobe, timeout_seconds=timeout_seconds, audio_mode=audio_mode,
            scene_assets=assets if motion_profile == "brand_scene_transitions" else None,
            image_seconds=float(image_seconds), shot_directives=shot_directives,
        )
        current_source_facts = [{"name": path.name, "bytes": path.stat().st_size, "sha256": _hash_file(path)} for path in assets]
        current_audio_fact = ({"name": audio.name, "bytes": audio.stat().st_size, "sha256": _hash_file(audio)} if audio else None)
        if current_source_facts != source_facts or current_audio_fact != audio_fact:
            raise VideoProductError("source assets changed during motion rendering; refusing to publish an inconsistent product")
        if narration_script is not None:
            rendered_duration = probe_media_duration_fn(rendered, ffprobe, stream_type="video")
            if rendered_duration is None or rendered_duration <= 0:
                raise VideoProductError("local motion render duration could not be verified")
            actual_fps = float(result.get("fps") or fps)
            motion_record = dict(motion) if isinstance(motion, dict) else {}
            motion_record["profile"] = motion_profile
            generation_metadata = {
                "status": "completed",
                "model": "Muse local asset assembly (Remotion + FFmpeg)",
                "aspect_ratio": aspect_ratio,
                "width": width,
                "height": height,
                "fps": actual_fps,
                "duration_seconds": rendered_duration,
                "frames": max(1, round(rendered_duration * actual_fps)),
                "has_audio": bool(result.get("has_audio", False)),
                "bytes": rendered.stat().st_size,
                "encoder": result.get("encoder", encoder),
            }
            return builder.package_generated_clip_with_cantonese_narration(
                title,
                f"Local asset assembly from data/video_sources/{source_key}; source SHA-256 recorded.",
                rendered,
                narration_script=narration_script,
                model_dir=builder.workspace / "data" / "models" / "canto-tts-nano",
                asr_model_dir=builder.workspace / "models" / "whisper-small-cantonese",
                # Fixed local acceptance sample: Whisper-small shows ~0.26 CER on Cantonese
                # homophone/English-word mixing (muse->miss, 玄學->然後). Keep the real CER in
                # the product record and human review flag; loosen only this deterministic gate.
                asr_max_cer=0.30,
                background_music_path=audio if audio_mode == "music" else None,
                motion_profile="none",
                pre_rendered_motion=motion_record,
                source_assets=source_facts,
                production_mode="local_asset_assembly",
                ai_generation="not_requested",
                generation_metadata=generation_metadata,
                creator_initiative_id=creator_initiative_id,
                evolution_cycle_id=evolution_cycle_id,
            )
        if not rendered.is_file() or rendered.stat().st_size > max_product_bytes:
            raise VideoProductError("rendered MP4 is missing or exceeds the 2 GiB product limit")
        qa_report = inspect_product_video_fn(
            rendered, ffprobe_path=ffprobe, ffmpeg_path=ffmpeg,
            expected_width=width, expected_height=height, expected_fps=float(fps),
            require_audio=audio is not None, timeout_seconds=timeout_seconds,
        )
        quality_gate = _quality_gate_summary(qa_report)
        qa_report["quality_gate"] = quality_gate
        result = _finalize_video_metadata(result, qa_report, rendered, motion=motion)
        storyboard_scenes = [
            {"id": f"shot-{index:02d}", "order": index, "source_asset": path.name,
             "source_sha256": fact["sha256"], "generation_status": "imported_asset",
             **({key: directive[key] for key in (
                 "camera_move", "framing", "subtitle", "vfx", "transition", "duration_seconds", "strategy", "metadata_source", "scene_analysis",
             ) if key in directive} if shot_directives and (directive := shot_directives[index - 1]) else {}),
             **({key: user_scene[key] for key in ("label", "seconds", "framing", "movement", "subtitle", "asset_source")
                 if key in user_scene} if user_storyboard and (user_scene := user_storyboard["scenes"][index - 1]) else {}),
             **({"user_transition": user_scene["transition"]} if user_storyboard and "transition" in user_scene else {})}
            for index, (path, fact) in enumerate(zip(assets, source_facts), start=1)
        ]

        scene_timeline = motion.get("scene_timeline") if isinstance(motion, dict) else None
        scene_timings = scene_timeline.get("scene_timings") if isinstance(scene_timeline, dict) else None
        if scene_timeline is not None:
            if not isinstance(scene_timings, list) or len(scene_timings) != len(storyboard_scenes):
                raise VideoProductError("Remotion scene timeline is missing per-scene timing records")
            for scene, timing in zip(storyboard_scenes, scene_timings):
                if (not isinstance(timing, dict)
                        or not isinstance(timing.get("timeline_start_seconds"), (int, float))
                        or not isinstance(timing.get("timeline_end_seconds"), (int, float))
                        or not isinstance(timing.get("duration_seconds"), (int, float))):
                    raise VideoProductError("Remotion scene timeline contains invalid per-scene timing records")
                scene.update({
                    "duration_seconds": timing["duration_seconds"],
                    "timeline_start_seconds": timing["timeline_start_seconds"],
                    "timeline_end_seconds": timing["timeline_end_seconds"],
                    "transition_in_seconds": timing.get("transition_in_seconds", 0.0),
                    "transition_out_seconds": timing.get("transition_out_seconds", 0.0),
                })
            qa_report["storyboard_mapping"] = map_warnings_to_storyboard_scenes(
                qa_report.get("warnings", []), {"scenes": storyboard_scenes},
            )
        storyboard = {
            "schema_version": 1, "title": title.strip(), "production_mode": "local_asset_assembly",
            "final_output": {key: result[key] for key in ("duration_seconds", "frames", "width", "height", "fps", "has_audio", "bytes") if key in result},
            "ai_generation": "not_requested", "source_folder": source_key, "settings": settings,
            "motion": motion, "scenes": storyboard_scenes,
        }
        (staging / "qa-report.json").write_bytes(_safe_json(qa_report))
        readme = (
            f"# {title.strip()}\n\nMuse 视频产品（本地素材合成版）。本次流程只组合你提供的图片/视频素材，没有声称生成 AI 镜头。\n\n"
            f"- 来源目录：`data/video_sources/{source_key}`\n- 场景素材：{len(assets)}\n"
            f"- 画幅：{aspect_ratio}\n- 帧率：{fps} fps\n- 时长：{result['duration_seconds']} 秒\n"
            f"- 编码器：{result['encoder']}\n- 音轨：{audio_mode if audio else '无'}\n"
            f"- Remotion 动效：{motion.get('profile')}；转场：{motion.get('transition', '无')}\n"
            f"- 技术质检：{quality_gate['status']}；产品仍为 testing。\n"
            "通过技术质检不等于内容、事实、版权/肖像、披露或平台发布审批。\n"
            "- AI 镜头生成：未执行（ComfyUI/Velorn 需要单独配置并验收）\n\n"
            "文件：`video.mp4` 为成片；`storyboard.json` 记录导入素材顺序和制作参数。\n"
        ).encode("utf-8")
        storyboard_bytes = _safe_json(storyboard)
        (staging / "README.md").write_bytes(readme)
        (staging / "storyboard.json").write_bytes(storyboard_bytes)
        with zipfile.ZipFile(staging / "product.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(staging / "README.md", "README.md")
            archive.write(staging / "storyboard.json", "storyboard.json")
            archive.write(staging / "qa-report.json", "qa-report.json")
            archive.write(rendered, "video.mp4")
        files = {name: _hash_file(staging / name) for name in ("README.md", "storyboard.json", "qa-report.json", "video.mp4", "product.zip")}
        video_metadata = {key: value for key, value in result.items() if key != "output"}
        video_metadata["output"] = "video.mp4"
        video_metadata["motion"] = motion
        manifest = {
            "schema_version": 1, "builder_version": builder.BUILDER_VERSION,
            "product_kind": "video_creator", "initiative_id": identity, "version_id": version,
            "title": title.strip(), "status": "testing", "generated_at": datetime.now(timezone.utc).isoformat(),
            "input_sha256": fingerprint, "files": files, "video_metadata": video_metadata,
            "quality_gate": quality_gate,
            "source_assets": source_facts, "audio_asset": audio_fact,
            "execution": {"arbitrary_code_executed": False, "network_access": False,
                          "local_tools_invoked": ["ffmpeg", "ffprobe"] + (["node", "remotion"] if motion_profile != "none" else []), "ai_generation": "not_requested"},
        }
        (staging / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return builder._publish_staging(
            staging, products_root, identity, version, title=title, prompt="",
            creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
        )
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def package_generated_clip_with_cantonese_narration(
    builder: Any,
    title: str,
    prompt: str,
    source_path: str | Path,
    *,
    narration_script: str,
    model_dir: str | Path,
    narration_prosody_plan: Mapping[str, Any] | None = None,
    asr_model_dir: str | Path | None = None,
    asr_max_cer: float | None = None,
    **package_options: Any,
) -> dict[str, Any]:
    """Synthesize Cantonese narration and optionally verify it with local ASR subtitles."""
    if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20_000:
        raise ValueError("narration_script must contain 1-20000 characters")
    if any(key in package_options for key in (
        "narration_path", "narration_script", "subtitle_path", "narration_asr", "narration_prosody", "narration_synthesis",
    )):
        raise ValueError("narration and ASR assets are managed by the Cantonese narration wrapper")
    payload = (
        _compile_cantonese_narration_payload(narration_script, narration_prosody_plan)
        if narration_prosody_plan is not None else None
    )
    with tempfile.TemporaryDirectory(prefix=".muse-cantonese-", dir=builder.workspace) as temporary_dir:
        audio_path = Path(temporary_dir) / "voiceover.wav"
        if payload is not None:
            from muse.cantonese_tts import synthesize_cantonese_segment_payload_with_runtime
            synthesis = synthesize_cantonese_segment_payload_with_runtime(
                payload, audio_path, model_dir=model_dir,
                packages_dir=builder.workspace / ".muse-canto-tts-py314", quality="duration_filter",
            )
            narration_prosody = _build_cantonese_narration_prosody_record(
                narration_script, narration_prosody_plan, synthesis,
            )
        else:
            from muse.cantonese_tts import synthesize_cantonese_segments_with_runtime
            synthesis = synthesize_cantonese_segments_with_runtime(
                narration_script, audio_path, model_dir=model_dir,
                packages_dir=builder.workspace / ".muse-canto-tts-py314", quality="duration_filter",
            )
            narration_prosody = None
        asr_result = None
        subtitle_path = None
        if asr_model_dir is not None:
            from muse.cantonese_asr import transcribe_cantonese
            subtitle_path = Path(temporary_dir) / "subtitles.srt"
            asr_kwargs: dict[str, Any] = {}
            if asr_max_cer is not None:
                asr_kwargs["max_cer"] = asr_max_cer
            asr_result = transcribe_cantonese(
                audio_path, model_dir=asr_model_dir, output_srt=subtitle_path,
                reference_text=narration_script, **asr_kwargs,
            )
            if asr_result.get("status") != "passed":
                comparison = asr_result.get("comparison") or {}
                cer = comparison.get("cer")
                raise VideoProductError(
                    f"Cantonese ASR CER gate failed (status={asr_result.get('status')}, cer={cer}); refusing to package narration"
                )
        synthesis_summary = {
            key: synthesis[key] for key in (
                "status", "engine", "model_repo", "model_revision", "license",
                "language", "sample_rate", "channels", "frames", "duration_seconds", "bytes",
                "segment_count", "inserted_pause_frames", "inserted_pause_seconds",
                "audio_sha256", "applied_controls", "backend_capabilities", "unsupported_controls",
            ) if key in synthesis
        }
        packaged = builder.package_generated_clip(
            title, prompt, source_path, narration_path=audio_path,
            narration_script=narration_script, narration_prosody=narration_prosody,
            narration_synthesis=synthesis_summary,
            subtitle_path=subtitle_path, narration_asr=asr_result, **package_options,
        )
    packaged["narration_synthesis"] = synthesis_summary
    if narration_prosody is not None:
        packaged["narration_prosody"] = narration_prosody
    if asr_result is not None:
        packaged["narration_asr"] = asr_result
    return packaged


def record_creator_artifact(
    workspace: Path,
    result: dict[str, Any],
    *,
    title: str,
    prompt: str,
    creator_initiative_id: str | None,
    evolution_cycle_id: str | None,
) -> dict[str, Any]:
    """Attach a verified video package to the single Creator Initiative Ledger."""
    from muse.initiative_engine import InitiativeStore

    if evolution_cycle_id is not None and not re.fullmatch(r"cycle_[0-9a-f]{32}", evolution_cycle_id):
        raise ValueError("evolution_cycle_id must be a valid Muse Evolution Cycle ID")
    database = workspace / "data" / "initiatives" / "muse.sqlite3"
    with InitiativeStore(database) as store:
        if creator_initiative_id is None:
            item = store.propose(
                f"{title.strip()}（视频 {result['initiative_id'][:8]}）",
                kind="creative_output",
                creator_value="把研究、灵感或用户创意转化为可播放、可下载、可复核的视频作品",
                concept=(prompt.strip() or f"本地素材合成视频：{title.strip()}")[:3900],
                first_step="生成 MP4、工程 ZIP 与可追溯素材清单，并完成完整性验证",
                expected_output="MP4、工程 ZIP、manifest、素材来源和验证摘要",
                inspiration_refs=[f"video-product:{result['initiative_id']}"],
                capability_gap="研究知识、创作资产与演化经验尚未完全贯通",
                autonomy_level="prototype",
            )
        else:
            item = store.get_by_id(creator_initiative_id)
            if item is None:
                raise KeyError(creator_initiative_id)
        if item.get("status") in {"parked", "rejected", "shipped"}:
            raise VideoProductError("creator initiative status does not permit new video artifacts")
        if item.get("status") != "testing":
            store.update(item["id"], status="testing", outcome="Video package verified locally; awaiting human review.")
        generation = result.get("video_metadata", {})
        generation_allowlist = (
            "model", "prompt_id", "seed", "steps", "fps", "width", "height",
            "frames", "duration_seconds", "aspect_ratio", "resolution_tier",
        )
        generation_summary = {key: generation[key] for key in generation_allowlist if key in generation}
        source_hashes = [
            {"name": str(item.get("name", ""))[:120], "sha256": item.get("sha256", "")}
            for item in result.get("source_assets", [])[:8] if isinstance(item, dict)
        ]
        artifact_metadata = {
            "mp4_sha256": result["mp4_sha256"],
            "manifest_sha256": result["manifest_sha256"],
            "storyboard_sha256": result["storyboard_sha256"],
            "readme_sha256": result["readme_sha256"],
            "source_asset_hashes": source_hashes,
            "generation_metadata": generation_summary,
            "validation": result["validation_summary"],
            "quality_gate": result.get("quality_gate"),
            **({"clip_provenance": {key: result["clip_provenance"].get(key) for key in ("source_sha256", "start_seconds", "end_seconds", "score", "analysis_mode", "captions_sha256")}} if isinstance(result.get("clip_provenance"), dict) else {}),
            **({"subtitle_review": result["subtitle_review"]} if result.get("subtitle_review") else {}),
            "product_id": result["initiative_id"],
            "version_id": result["version_id"],
            **({"recipe_sha256": result["recipe_sha256"]} if result.get("recipe_sha256") else {}),
        }
        if evolution_cycle_id:
            artifact_metadata["evolution_cycle_id"] = evolution_cycle_id
        event = store.record_product_artifact(
            item["id"], relative_path=result["relative_path"],
            package_sha256=result["package_sha256"], validated=result["validated"],
            artifact_metadata=artifact_metadata,
        )
        knowledge_linkage = {"status": "not_initialized", "linked_cycle_nodes": 0}
        knowledge_database = workspace / "data" / "research" / "knowledge.sqlite3"
        if knowledge_database.is_symlink():
            knowledge_linkage = {"status": "blocked_unsafe_path", "linked_cycle_nodes": 0}
        elif knowledge_database.is_file():
            try:
                from muse.research_knowledge import ResearchKnowledgeStore

                with ResearchKnowledgeStore(knowledge_database) as knowledge:
                    artifact_node = knowledge.upsert_node(
                        "source", f"视频创作资产：{title.strip()}",
                        summary="Muse 本地视频产品；MP4、工程 ZIP、manifest 与素材哈希均已通过产品完整性验证。",
                        external_ref=f"muse-video-product:{result['initiative_id']}:{result['version_id']}",
                        metadata={
                            "source_kind": "creative_artifact",
                            "artifact_format": "video/mp4+application/zip",
                            "creator_initiative_id": item["id"],
                            "product_id": result["initiative_id"],
                            "version_id": result["version_id"],
                            "relative_path": result["relative_path"],
                            "mp4_sha256": result["mp4_sha256"],
                            "package_sha256": result["package_sha256"],
                            "manifest_sha256": result["manifest_sha256"],
                            **({"recipe_sha256": result["recipe_sha256"]} if result.get("recipe_sha256") else {}),
                            "storyboard_sha256": result["storyboard_sha256"],
                            "readme_sha256": result["readme_sha256"],
                            "source_asset_hashes": source_hashes,
                            "generation_metadata": generation_summary,
                            "validation": result["validation_summary"],
                            "quality_gate": result.get("quality_gate"),
                            **({"subtitle_review": result["subtitle_review"]} if result.get("subtitle_review") else {}),
                            **({"evolution_cycle_id": evolution_cycle_id} if evolution_cycle_id else {}),
                        },
                        provenance=(result["relative_path"],),
                    )
                    knowledge.link_node_to_initiative(
                        store, item["id"], artifact_node["id"],
                        relationship="related", evolution_cycle_id=evolution_cycle_id,
                    )
                    linked_cycle_nodes = 0
                    already_linked_cycle_nodes = 0
                    truncated = False
                    if evolution_cycle_id:
                        cycle_nodes = knowledge.list_nodes_for_evolution_cycle(evolution_cycle_id, limit=500)
                        truncated = len(cycle_nodes) == 500
                        for node in cycle_nodes:
                            if node["id"] == artifact_node["id"]:
                                continue
                            node_metadata = node.get("metadata", {})
                            linked_initiatives = node_metadata.get("creator_initiative_ids", [])
                            linked_cycles = node_metadata.get("evolution_cycle_ids", [])
                            if item["id"] in linked_initiatives and evolution_cycle_id in linked_cycles:
                                already_linked_cycle_nodes += 1
                            else:
                                knowledge.link_node_to_initiative(
                                    store, item["id"], node["id"],
                                    relationship="related", evolution_cycle_id=evolution_cycle_id,
                                )
                            linked_cycle_nodes += 1
                    knowledge_linkage = {
                        "status": "linked_bounded" if truncated else "linked",
                        "artifact_node_id": artifact_node["id"],
                        "linked_cycle_nodes": linked_cycle_nodes,
                        "already_linked_cycle_nodes": already_linked_cycle_nodes,
                        "new_cycle_links": linked_cycle_nodes - already_linked_cycle_nodes,
                        "evolution_cycle_id": evolution_cycle_id,
                        "scan_limit": 500,
                    }
            except Exception as exc:
                knowledge_linkage = {
                    "status": "failed", "linked_cycle_nodes": 0,
                    "error_type": type(exc).__name__,
                }
    result["creator_initiative_id"] = item["id"]
    result["ledger_event_id"] = event["id"]
    result["knowledge_linkage"] = knowledge_linkage
    if evolution_cycle_id:
        result["evolution_cycle_id"] = evolution_cycle_id
    return result
