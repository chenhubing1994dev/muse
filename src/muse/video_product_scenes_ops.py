"""Multi-scene Wan 2.1 video product build helpers extracted from muse.video_product_builder."""
from __future__ import annotations

import hashlib
import math
import re
import secrets
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


def build_video_product_from_scenes(
    self, title: str, scenes: list[dict[str, Any]], *, negative_prompt: str = "",
    aspect_ratio: str = "16:9", steps: int = 20, timeout_seconds: int = 1800,
    motion_profile: str = "none", narration_script: str | None = None,
    narration_prosody_plan: Mapping[str, Any] | None = None,
    narration_model_dir: str | Path | None = None,
    narration_asr_model_dir: str | Path | None = None,
    narration_evidence_contract: dict[str, Any] | None = None,
    narration_engine_config: Mapping[str, Any] | None = None,
    background_music_path: str | Path | None = None,
    background_music_metadata: Mapping[str, Any] | None = None,
    creator_initiative_id: str | None = None, evolution_cycle_id: str | None = None,
    recipe_sha256: str | None = None,
    staging_directory: str | Path | None = None,
    resume_scene_metadata: Mapping[str, Mapping[str, Any]] | None = None,
    reusable_step_ids: Sequence[str] = (),
    scene_checkpoint_callback: Callable[[str, Path, Mapping[str, Any]], Any] | None = None,
    scene_generation_guard: Callable[..., Any] | None = None,
    require_qa_pass: bool = False,
) -> dict[str, Any]:
    """Generate 2-20 independent local Wan shots, concatenate, then package once."""
    from muse import video_product_builder as _vpb
    VideoProductError = _vpb.VideoProductError
    _MAX_PRODUCT_BYTES = _vpb._MAX_PRODUCT_BYTES
    _allocate_wan_scene_durations = _vpb._allocate_wan_scene_durations
    _build_cantonese_narration_prosody_record = _vpb._build_cantonese_narration_prosody_record
    _compile_cantonese_narration_payload = _vpb._compile_cantonese_narration_payload
    _probe_media_duration_seconds = _vpb._probe_media_duration_seconds
    _probe_video_stream_metadata = _vpb._probe_video_stream_metadata
    _resolve_recipe_sha256 = _vpb._resolve_recipe_sha256
    _revalidate_claim_grounded_contract = _vpb._revalidate_claim_grounded_contract
    _validate_narration_timeline = _vpb._validate_narration_timeline
    discover_media_tools = _vpb.discover_media_tools
    subprocess = _vpb.subprocess
    recipe_sha256 = _resolve_recipe_sha256(self.workspace, creator_initiative_id, recipe_sha256)
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        raise ValueError("title must contain 1-160 characters")
    if not isinstance(scenes, list) or not 2 <= len(scenes) <= 20:
        raise ValueError("scenes must contain between 2 and 20 scene specifications")
    if aspect_ratio not in {"16:9", "9:16", "1:1"}:
        raise ValueError("aspect_ratio must be 16:9, 9:16 or 1:1")
    if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
        raise ValueError("steps must be between 8 and 30")
    if motion_profile not in {"none", "brand_intro_outro"}:
        raise ValueError("motion_profile must be none or brand_intro_outro")
    if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
        raise ValueError("negative_prompt must be at most 1000 characters")
    normalized: list[dict[str, Any]] = []
    planned_total = 0.0
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict) or set(scene) - {"prompt", "duration_seconds", "seed", "negative_prompt"}:
            raise ValueError("each scene must contain only prompt, duration_seconds and optional seed")
        scene_prompt = scene.get("prompt")
        duration = scene.get("duration_seconds")
        seed = scene.get("seed")
        scene_negative_prompt = scene.get("negative_prompt", "")
        if not isinstance(scene_negative_prompt, str) or len(scene_negative_prompt) > 1000:
            raise ValueError(f"scene {index} negative_prompt must be at most 1000 characters")
        effective_negative_prompt = "\n".join(
            item for item in (negative_prompt, scene_negative_prompt) if item
        )
        if len(effective_negative_prompt) > 1000:
            raise ValueError(f"scene {index} combined negative_prompt exceeds 1000 characters")
        if not isinstance(scene_prompt, str) or not scene_prompt.strip() or len(scene_prompt.strip()) > 2000:
            raise ValueError(f"scene {index} prompt must contain 1-2000 characters")
        if (isinstance(duration, bool) or not isinstance(duration, (int, float))
                or not math.isfinite(duration) or not 1 <= duration <= 5):
            raise ValueError(f"scene {index} duration_seconds must be between 1 and 5")
        if seed is None:
            seed = secrets.randbelow(2**32)
        if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1:
            raise ValueError(f"scene {index} seed must be an unsigned 32-bit integer")
        planned_total += float(duration)
        normalized.append({
            "order": index, "prompt": scene_prompt.strip(),
            "duration_seconds": float(duration), "seed": seed,
            "negative_prompt": scene_negative_prompt,
            "effective_negative_prompt": effective_negative_prompt,
        })
    if planned_total > 60:
        raise ValueError("multi-scene preview duration must not exceed 60 seconds")
    if narration_engine_config is not None:
        if not isinstance(narration_engine_config, Mapping):
            raise ValueError("narration_engine_config must be a mapping")
        if narration_model_dir is not None or narration_asr_model_dir is not None or narration_prosody_plan is not None:
            raise VideoProductError("external TTS engines do not accept Canto model/ASR/prosody controls; unsupported controls fail closed")
        engine_id = narration_engine_config.get("engine")
        if engine_id == "index_mlx":
            if not isinstance(narration_script, str) or not narration_script.strip():
                raise ValueError("IndexTTS requires narration_script")
            if __import__("platform").system() != "Darwin" or __import__("platform").machine().casefold() not in {"arm64", "aarch64"}:
                raise VideoProductError("unsupported: IndexTTS MLX requires macOS on Apple Silicon")
        elif engine_id == "soulx_podcast":
            dialogue = narration_engine_config.get("dialogue_script")
            if not isinstance(dialogue, Mapping) or not isinstance(dialogue.get("text"), list):
                raise ValueError("SoulX narration_engine_config requires a dialogue_script")
            if __import__("platform").system() != "Linux":
                raise VideoProductError("unsupported: SoulX-Podcast pinned runtime requires Linux + CUDA")
            if narration_script is None:
                narration_script = "\n".join(f"{turn[0]}: {turn[1]}" for turn in dialogue["text"] if isinstance(turn, (list, tuple)) and len(turn) == 2)
        else:
            raise VideoProductError("unknown narration engine; refusing silent fallback")
        if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 12000:
            raise ValueError("external TTS narration transcript must contain 1-12000 characters")
    elif narration_script is not None:
        if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 12000:
            raise ValueError("narration_script must contain 1-12000 characters")
        if narration_model_dir is None:
            raise ValueError("narration_model_dir is required when Cantonese narration_script is provided")
        from muse.cantonese_tts import preflight_cantonese_tts_runtime
        preflight_cantonese_tts_runtime(self.workspace / ".muse-canto-tts-py314", narration_model_dir)
        if narration_asr_model_dir is not None and sys.version_info[:2] != (3, 14):
            raise VideoProductError("Cantonese ASR currently requires the Python 3.14 main runtime")
        if narration_prosody_plan is not None:
            _compile_cantonese_narration_payload(narration_script, narration_prosody_plan)
    elif narration_model_dir is not None or narration_asr_model_dir is not None:
        raise ValueError("narration model paths require narration_script")
    elif narration_prosody_plan is not None:
        raise ValueError("narration_prosody_plan requires narration_script")
    if narration_evidence_contract is not None:
        if narration_script is None:
            raise ValueError("narration_evidence_contract requires narration_script")
        _revalidate_claim_grounded_contract(self.workspace, narration_evidence_contract)

    if resume_scene_metadata is None:
        resume_map: dict[str, Mapping[str, Any]] = {}
    elif isinstance(resume_scene_metadata, Mapping):
        resume_map = dict(resume_scene_metadata)
    else:
        raise ValueError("resume_scene_metadata must be a mapping")
    if (isinstance(reusable_step_ids, (str, bytes))
            or not isinstance(reusable_step_ids, Sequence)):
        raise ValueError("reusable_step_ids must be a sequence of unique scene step IDs")
    reusable_ids = tuple(reusable_step_ids)
    if (any(not isinstance(item, str) or not re.fullmatch(r"shot_[0-9]{3}", item) for item in reusable_ids)
            or len(reusable_ids) != len(set(reusable_ids))
            or any(not isinstance(key, str) for key in resume_map)
            or set(resume_map) != set(reusable_ids)):
        raise ValueError("reusable_step_ids must exactly match resume_scene_metadata keys")
    expected_scene_ids = {f"shot_{index:03d}" for index in range(1, len(normalized) + 1)}
    if not set(reusable_ids) <= expected_scene_ids:
        raise ValueError("reusable_step_ids contain a scene outside the current request")
    if scene_generation_guard is not None and not callable(scene_generation_guard):
        raise ValueError("scene_generation_guard must be callable")
    checkpoint_mode = bool(resume_map or reusable_ids or scene_checkpoint_callback is not None)
    if checkpoint_mode:
        if staging_directory is None or not callable(scene_checkpoint_callback):
            raise ValueError("checkpoint mode requires an attempt staging directory and scene callback")
        if narration_script is not None:
            raise VideoProductError(
                "scene checkpoint resume is not enabled with narration because TTS dynamically reallocates scene durations"
            )
    if staging_directory is None:
        staging_context = tempfile.TemporaryDirectory(prefix=".muse-wan-scenes-", dir=self.workspace)
    else:
        staging_context = nullcontext(self._resolve_attempt_staging_directory(staging_directory))

    inventory = discover_media_tools()
    tools = {item.tool_id: item.executable for item in inventory.tools}
    ffmpeg, ffprobe = tools.get("ffmpeg"), tools.get("ffprobe")
    if not ffmpeg or not ffprobe:
        raise VideoProductError("FFmpeg and FFprobe are required for multi-scene generation")
    from muse.wan_video import generate_wan21_t2v

    with staging_context as temporary_dir:
        staging = Path(temporary_dir)
        effective_scenes = normalized
        narration_synthesis: dict[str, Any] | None = None
        narration_prosody_record: dict[str, Any] | None = None
        narration_asr: dict[str, Any] | None = None
        subtitle_path: Path | None = None
        narration_audio: Path | None = None
        if narration_script is not None:
            narration_audio = staging / "voiceover.wav"
            if narration_engine_config is not None:
                engine_id = narration_engine_config["engine"]
                runtime_config = narration_engine_config.get("runtime")
                if not isinstance(runtime_config, Mapping):
                    raise VideoProductError("external TTS runtime config is missing; no fallback is permitted")
                runtime_config = dict(runtime_config)
                runtime_config["workspace"] = str(self.workspace)
                if engine_id == "soulx_podcast":
                    runtime_config["model_variant"] = narration_engine_config.get("model_variant", runtime_config.get("model_variant", "base"))
                if engine_id == "index_mlx":
                    from muse.tts_index_mlx import synthesize_index_mlx
                    narration_synthesis = synthesize_index_mlx(
                        narration_script, narration_audio, config=runtime_config,
                        reference_audio=narration_engine_config.get("reference_audio", {}),
                        parameters=narration_engine_config.get("parameters"),
                        segments=narration_engine_config.get("segments"),
                        timeout_seconds=min(timeout_seconds, int(narration_engine_config.get("timeout_seconds", timeout_seconds))),
                    )
                elif engine_id == "soulx_podcast":
                    from muse.tts_soulx_podcast import synthesize_soulx_podcast
                    narration_synthesis = synthesize_soulx_podcast(
                        narration_engine_config["dialogue_script"], narration_audio,
                        config=runtime_config,
                        reference_audio_sources=narration_engine_config.get("reference_audio_sources", {}),
                        timeout_seconds=min(timeout_seconds, int(narration_engine_config.get("timeout_seconds", timeout_seconds))),
                    )
                else:
                    raise VideoProductError("unknown narration engine; refusing silent fallback")
            elif narration_prosody_plan is not None:
                from muse.cantonese_tts import synthesize_cantonese_segment_payload_with_runtime
                payload = _compile_cantonese_narration_payload(narration_script, narration_prosody_plan)
                narration_synthesis = synthesize_cantonese_segment_payload_with_runtime(
                    payload, narration_audio, model_dir=narration_model_dir,
                    packages_dir=self.workspace / ".muse-canto-tts-py314", quality="duration_filter",
                )
                narration_prosody_record = _build_cantonese_narration_prosody_record(
                    narration_script, narration_prosody_plan, narration_synthesis,
                )
            else:
                from muse.cantonese_tts import synthesize_cantonese_segments_with_runtime
                narration_synthesis = synthesize_cantonese_segments_with_runtime(
                    narration_script, narration_audio, model_dir=narration_model_dir,
                    packages_dir=self.workspace / ".muse-canto-tts-py314", quality="duration_filter",
                )
            if narration_synthesis.get("status") != "completed" or not narration_audio.is_file():
                raise VideoProductError("TTS did not produce a completed narration WAV; Wan generation was not started")
            if narration_engine_config is not None and narration_synthesis.get("audio_sha256") != hashlib.sha256(narration_audio.read_bytes()).hexdigest():
                raise VideoProductError("external TTS did not produce a hash-bound validated WAV; Wan generation was not started")
            narration_duration = _probe_media_duration_seconds(narration_audio, ffprobe, stream_type="audio")
            effective_scenes = _allocate_wan_scene_durations(normalized, narration_duration)
            if narration_asr_model_dir is not None:
                from muse.cantonese_asr import transcribe_cantonese
                subtitle_path = staging / "subtitles.srt"
                narration_asr = transcribe_cantonese(
                    narration_audio, model_dir=narration_asr_model_dir, output_srt=subtitle_path,
                    reference_text=narration_script,
                )
                if narration_asr.get("status") != "passed":
                    comparison = narration_asr.get("comparison") or {}
                    raise VideoProductError(
                        f"Cantonese ASR CER gate failed (status={narration_asr.get('status')}, "
                        f"cer={comparison.get('cer')}); refusing to start Wan generation"
                )
        planned_effective_total = sum(float(item["duration_seconds"]) for item in effective_scenes)
        clip_paths: list[Path] = []
        scene_records: list[dict[str, Any]] = []
        first_metadata: dict[str, Any] | None = None
        stream_signature: tuple[int, int, float] | None = None
        actual_total = 0.0
        total_frames = 0
        for scene in effective_scenes:
            index = scene["order"]
            step_id = f"shot_{index:03d}"
            clip_path = staging / f"shot_{index:02d}.mp4"
            reused = step_id in reusable_ids
            if reused:
                entry = resume_map.get(step_id)
                if not isinstance(entry, Mapping):
                    raise VideoProductError(f"resume metadata for {step_id} must be an object")
                artifact_relative_path = entry.get("artifact_relative_path")
                generation = entry.get("generation")
                if not isinstance(generation, Mapping) or generation.get("status") != "completed":
                    raise VideoProductError(f"resume metadata for {step_id} lacks completed generation metadata")
                source_clip = self._resolve_checkpoint_scene_artifact(artifact_relative_path)
                attempt_staging_root = staging.parent if re.fullmatch(r"epoch_[1-9][0-9]{0,8}", staging.name) else staging
                try:                        source_clip.relative_to(attempt_staging_root)
                except ValueError as exc:
                    raise VideoProductError(f"resume artifact for {step_id} is outside this Attempt staging directory") from exc
                result = dict(generation)
                clip_path = source_clip
                generation_status = "reused"
            else:
                if clip_path.exists() or clip_path.is_symlink():
                    info = clip_path.lstat()
                    if (clip_path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)
                            or not clip_path.is_file()):
                        raise VideoProductError(f"uncheckpointed scene output {index} is not a regular file")
                    # An output without a persisted checkpoint is untrusted after a crash.
                    clip_path.unlink()
                wan_options: dict[str, Any] = {}
                if scene_generation_guard is not None:
                    wan_options["admission_guard"] = (
                        lambda lease_context, current_step=step_id, current_scene=scene:
                        scene_generation_guard(current_step, current_scene, lease_context)
                    )
                result = generate_wan21_t2v(
                    scene["prompt"], clip_path, negative_prompt=scene["effective_negative_prompt"],
                    aspect_ratio=aspect_ratio, duration_seconds=scene["duration_seconds"],
                    steps=steps, seed=scene["seed"], timeout_seconds=timeout_seconds,
                    resource_db=self.workspace / "data" / "gpu-resources.sqlite3",
                    workspace=self.workspace, **wan_options,
                )
                generation_status = (
                    "generated_after_retry"
                    if isinstance(result, Mapping) and int(result.get("retry_count", 0) or 0) > 0
                    else "generated"
                )
            if not isinstance(result, Mapping) or result.get("status") != "completed" or not clip_path.is_file():
                raise VideoProductError(f"Wan scene {index} did not produce a completed MP4; refusing partial delivery")
            clip_info = clip_path.lstat()
            if (clip_path.is_symlink() or bool(getattr(clip_info, "st_file_attributes", 0) & 0x400)
                    or not clip_path.is_file() or clip_info.st_size <= 12
                    or clip_info.st_size > _MAX_PRODUCT_BYTES):
                raise VideoProductError(f"Wan scene {index} output is not a regular bounded MP4")
            with clip_path.open("rb") as stream:
                if stream.read(12)[4:8] != b"ftyp":
                    raise VideoProductError(f"Wan scene {index} output is not an MP4 container")
            raw_fps = result.get("fps")
            if isinstance(raw_fps, bool) or not isinstance(raw_fps, (int, float)) or not math.isfinite(raw_fps):
                raise VideoProductError(f"Wan scene {index} returned invalid frame rate")
            signature = (result.get("width"), result.get("height"), float(raw_fps))
            if (isinstance(signature[0], bool) or not isinstance(signature[0], int)
                    or isinstance(signature[1], bool) or not isinstance(signature[1], int)
                    or signature[0] <= 0 or signature[1] <= 0 or signature[2] <= 0):
                raise VideoProductError(f"Wan scene {index} returned incomplete video stream metadata")
            if stream_signature is None:
                stream_signature = signature
                first_metadata = dict(result)
            elif signature != stream_signature:
                raise VideoProductError("Wan scenes have mismatched dimensions or frame rates; refusing unsafe stream-copy concatenation")
            measured_duration = _probe_media_duration_seconds(clip_path, ffprobe, stream_type="video")
            actual_total += measured_duration
            frames = result.get("frames")
            if isinstance(frames, bool) or not isinstance(frames, int) or frames <= 0:
                raise VideoProductError(f"Wan scene {index} returned invalid frame count")
            if checkpoint_mode:
                probed_width, probed_height, probed_fps, probed_frames = _probe_video_stream_metadata(clip_path, ffprobe)
                if ((probed_width, probed_height, probed_frames) != (signature[0], signature[1], frames)
                        or abs(probed_fps - signature[2]) > max(0.001, signature[2] * 0.0001)):
                    raise VideoProductError(
                        f"Wan scene {index} FFprobe stream metadata does not match generation metadata"
                    )
                signature = (probed_width, probed_height, probed_fps)
                frames = probed_frames
            total_frames += frames
            if not reused and checkpoint_mode:
                generation_metadata = {
                    "status": "completed",
                    "prompt_id": result.get("prompt_id"),
                    "model": result.get("model", "Wan 2.1 T2V 1.3B"),
                    "seed": result.get("seed", scene["seed"]),
                    "requested_seed": result.get("requested_seed", scene["seed"]),
                    "retry_count": int(result.get("retry_count", 0) or 0),
                    "generation_attempts": result.get("generation_attempts", []),
                    "ffprobe_validation": result.get("ffprobe_validation", {}),
                    "full_decode_status": result.get("full_decode_status", "not_reported"),
                    "width": signature[0], "height": signature[1],
                    "fps": signature[2], "frames": frames,
                }
                scene_checkpoint_callback(step_id, clip_path, generation_metadata)
            clip_paths.append(clip_path)
            scene_records.append({
                "order": index, "prompt": scene["prompt"], "prompt_id": result.get("prompt_id"),
                "negative_prompt": scene["effective_negative_prompt"],
                "seed": result.get("seed", scene["seed"]),
                "requested_seed": result.get("requested_seed", scene["seed"]),
                "retry_count": int(result.get("retry_count", 0) or 0),
                "generation_attempts": result.get("generation_attempts", []),
                "ffprobe_validation": result.get("ffprobe_validation", {}),
                "full_decode_status": result.get("full_decode_status", "not_reported"),
                "generation_status": generation_status,
                "source_file": clip_path.name, "duration_seconds": measured_duration,
                "frames": frames, "width": signature[0], "height": signature[1], "fps": signature[2],
            })
        concat_list = staging / "concat.txt"
        concat_lines = []
        for clip in clip_paths:
            safe_path = clip.resolve().as_posix().replace("'", "'\\''")
            concat_lines.append("file '" + safe_path + "'")
        concat_list.write_text(chr(10).join(concat_lines) + chr(10), encoding="utf-8")
        combined = staging / "combined.mp4"
        mux = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", "-movflags", "+faststart", str(combined)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=max(900, timeout_seconds * len(clip_paths)), check=False,
        )
        if mux.returncode != 0 or not combined.is_file() or combined.stat().st_size <= 12:
            raise VideoProductError("Wan multi-scene concatenation failed: " + str((mux.stderr or "")[-1000:]))
        with combined.open("rb") as stream:
            if stream.read(12)[4:8] != b"ftyp":
                raise VideoProductError("multi-scene concatenation did not produce an MP4")
        combined_duration = _probe_media_duration_seconds(combined, ffprobe, stream_type="video")
        if abs(combined_duration - actual_total) > max(0.25, 1.0 / (stream_signature[2] if stream_signature else 12.0)):
            raise VideoProductError("concatenated video duration does not match the sum of generated Wan scenes")
        if narration_audio is not None:
            narration_duration = _probe_media_duration_seconds(narration_audio, ffprobe, stream_type="audio")
            _validate_narration_timeline(combined_duration, narration_duration, tolerance_seconds=0.0)
        aggregate = {
            "status": "completed", "prompt_id": (first_metadata or {}).get("prompt_id"),
            "model": "Wan 2.1 T2V 1.3B", "seed": effective_scenes[0]["seed"],
            "aspect_ratio": aspect_ratio, "fps": stream_signature[2],
            "duration_seconds": combined_duration, "frames": total_frames,
            "width": stream_signature[0], "height": stream_signature[1],
            "steps": steps, "bytes": combined.stat().st_size, "has_audio": False,
            "scene_count": len(scene_records),
            "resolution_tier": "wan21_480p_master",
            "quality_profile": "wan21_t2v_1.3b_480p_quality_first",
        }
        if recipe_sha256 is not None:
            aggregate["recipe_sha256"] = recipe_sha256
        combined_prompt = ("多镜头分镜：" + "；".join(item["prompt"] for item in effective_scenes))[:2000]
        package_args = {
            "scene_asset_paths": clip_paths,
            "require_qa_pass": require_qa_pass,
            "negative_prompt": negative_prompt, "generation_metadata": aggregate,
            "scene_records": scene_records, "motion_profile": motion_profile,
            "creator_initiative_id": creator_initiative_id, "evolution_cycle_id": evolution_cycle_id,
            "narration_evidence_contract": narration_evidence_contract,
            "narration_prosody": narration_prosody_record,
            "narration_synthesis": narration_synthesis,
            "background_music_path": background_music_path,
            "background_music_metadata": background_music_metadata,
        }
        if narration_audio is not None:
            packaged = self.package_generated_clip(
                title.strip(), combined_prompt, combined,
                narration_path=narration_audio, narration_script=narration_script,
                subtitle_path=subtitle_path, narration_asr=narration_asr, **package_args,
            )
            if narration_prosody_record is not None:
                packaged["narration_prosody"] = narration_prosody_record
            if narration_asr is not None:
                packaged["narration_asr"] = narration_asr
        else:
            packaged = self.package_generated_clip(title.strip(), combined_prompt, combined, **package_args)
        if narration_synthesis is not None:
            packaged["narration_synthesis"] = narration_synthesis
        packaged["scene_generation"] = {
            "status": "completed", "scene_count": len(scene_records),
            "requested_duration_seconds": planned_total,
            "planned_duration_seconds": planned_effective_total,
            "generated_duration_seconds": combined_duration,
            "duration_planning": ((f"{narration_synthesis.get('engine', 'tts')}_narration_frame_quantized" if narration_engine_config is not None else "cantonese_narration_frame_quantized") if narration_audio is not None else "caller_requested"),                "scenes": scene_records,
            "concatenation": "ffmpeg_concat_demuxer_stream_copy",
        }
        return packaged
