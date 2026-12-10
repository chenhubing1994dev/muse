"""Single-prompt Wan 2.1 video product build helpers extracted from video_product_builder."""

from __future__ import annotations

import hashlib
import json
import math
import secrets
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from muse.media import discover_media_tools
from muse.video_product_helpers import (
    VideoProductError,
    _build_visual_quality_evidence,
    _compile_cantonese_narration_payload,
    _finalize_video_metadata,
    _hash_file,
    _quality_gate_summary,
    _require_mp4_qa_pass,
    _resolve_recipe_sha256,
    _revalidate_claim_grounded_contract,
    _safe_json,
)

_MAX_PRODUCT_BYTES = 2 * 1024 * 1024 * 1024


def build_video_product_from_prompt(
    builder: Any,
    title: str,
    prompt: str,
    *,
    negative_prompt: str = "",
    aspect_ratio: str = "16:9",
    duration_seconds: float = 5.0,
    steps: int = 20,
    seed: int | None = None,
    timeout_seconds: int = 1800,
    motion_profile: str = "none",
    creator_initiative_id: str | None = None,
    evolution_cycle_id: str | None = None,
    narration_script: str | None = None,
    narration_prosody_plan: Mapping[str, Any] | None = None,
    narration_model_dir: str | Path | None = None,
    narration_asr_model_dir: str | Path | None = None,
    narration_evidence_contract: dict[str, Any] | None = None,
    narration_engine_config: Mapping[str, Any] | None = None,
    recipe_sha256: str | None = None,
    generation_guard: Callable[[Any], Any] | None = None,
    require_qa_pass: bool = False,
    discover_media_tools_fn: Callable[[], Any] = discover_media_tools,
    probe_duration_fn: Callable[..., float] | None = None,
    inspect_video_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate one local Wan 2.1 clip and optionally package verified narration."""
    recipe_sha256 = _resolve_recipe_sha256(builder.workspace, creator_initiative_id, recipe_sha256)
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        raise ValueError("title must contain 1-160 characters")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
        raise ValueError("prompt must contain 1-2000 characters")
    if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
        raise ValueError("negative_prompt must be at most 1000 characters")
    if aspect_ratio not in {"16:9", "9:16", "1:1"}:
        raise ValueError("aspect_ratio must be 16:9, 9:16 or 1:1")
    if (
        isinstance(duration_seconds, bool)
        or not isinstance(duration_seconds, (int, float))
        or not math.isfinite(duration_seconds)
        or not 1 <= duration_seconds <= 5
    ):
        raise ValueError("duration_seconds must be between 1 and 5")
    if isinstance(steps, bool) or not isinstance(steps, int) or not 8 <= steps <= 30:
        raise ValueError("steps must be between 8 and 30")
    if seed is None:
        seed = secrets.randbelow(2**32)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed must be an unsigned 32-bit integer")
    if motion_profile not in {"none", "brand_intro_outro"}:
        raise ValueError("motion_profile must be none or brand_intro_outro")
    if narration_engine_config is not None:
        if not isinstance(narration_engine_config, Mapping):
            raise ValueError("narration_engine_config must be a mapping")
        if narration_model_dir is not None or narration_asr_model_dir is not None or narration_prosody_plan is not None:
            raise VideoProductError("external TTS engines do not accept Canto model/ASR/prosody controls")
        engine_id = narration_engine_config.get("engine")
        if engine_id == "index_mlx":
            if not isinstance(narration_script, str) or not narration_script.strip():
                raise ValueError("IndexTTS requires narration_script")
            if (
                __import__("platform").system() != "Darwin"
                or __import__("platform").machine().casefold() not in {"arm64", "aarch64"}
            ):
                raise VideoProductError("unsupported: IndexTTS MLX requires macOS on Apple Silicon")
        elif engine_id == "soulx_podcast":
            dialogue = narration_engine_config.get("dialogue_script")
            if not isinstance(dialogue, Mapping) or not isinstance(dialogue.get("text"), list):
                raise ValueError("SoulX narration_engine_config requires dialogue_script")
            if __import__("platform").system() != "Linux":
                raise VideoProductError("unsupported: SoulX-Podcast pinned runtime requires Linux + CUDA")
            if narration_script is None:
                narration_script = "\n".join(
                    f"{turn[0]}: {turn[1]}"
                    for turn in dialogue["text"]
                    if isinstance(turn, (list, tuple)) and len(turn) == 2
                )
        else:
            raise VideoProductError("unknown narration engine; refusing silent fallback")
        if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 12000:
            raise ValueError("external TTS narration transcript must contain 1-12000 characters")
    elif narration_script is not None:
        if not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20000:
            raise ValueError("narration_script must contain 1-20000 characters")
        if narration_model_dir is None:
            raise ValueError("narration_model_dir is required when Cantonese narration_script is provided")
        if narration_prosody_plan is not None:
            _compile_cantonese_narration_payload(narration_script, narration_prosody_plan)
    elif narration_model_dir is not None or narration_asr_model_dir is not None:
        raise ValueError("narration model paths require narration_script")
    elif narration_prosody_plan is not None:
        raise ValueError("narration_prosody_plan requires narration_script")
    if narration_evidence_contract is not None and narration_script is None:
        raise ValueError("narration_evidence_contract requires narration_script")
    if narration_evidence_contract is not None:
        _revalidate_claim_grounded_contract(builder.workspace, narration_evidence_contract)
    if generation_guard is not None and not callable(generation_guard):
        raise ValueError("generation_guard must be callable")

    from muse.wan_video import generate_wan21_t2v

    settings = {
        "model": "Wan 2.1 T2V 1.3B",
        "aspect_ratio": aspect_ratio,
        "duration_seconds": float(duration_seconds),
        "steps": steps,
        "seed": seed,
        "fps": 16,
        "resolution_tier": "wan21_480p_master",
        "quality_profile": "wan21_t2v_1.3b_480p_quality_first",
        "negative_prompt": negative_prompt,
        "vae_decode_mode": "tiled_temporal_8",
        "motion_profile": motion_profile,
    }
    identity = hashlib.sha256(("muse-video-ai:" + title.strip() + ":" + prompt.strip()).encode("utf-8")).hexdigest()[:32]
    fingerprint_data: dict[str, Any] = {
        "builder_version": builder.BUILDER_VERSION,
        "prompt": prompt.strip(),
        "settings": settings,
        "motion_profile": motion_profile,
        "narration_script": narration_script,
        "narration_prosody_plan": narration_prosody_plan,
    }
    if narration_engine_config is not None:
        runtime_identity = (
            narration_engine_config.get("runtime")
            if isinstance(narration_engine_config.get("runtime"), Mapping)
            else {}
        )
        reference_sources = narration_engine_config.get("reference_audio_sources")
        if not isinstance(reference_sources, Mapping):
            reference_sources = {"speaker": narration_engine_config.get("reference_audio", {})}
        fingerprint_data["narration_engine"] = {
            "engine": narration_engine_config.get("engine"),
            "model_revision": runtime_identity.get("model_revision"),
            "model_variant": runtime_identity.get("model_variant"),
            "parameters": narration_engine_config.get("parameters"),
            "segments": narration_engine_config.get("segments"),
            "dialogue_sha256": hashlib.sha256(
                _safe_json(narration_engine_config.get("dialogue_script", {}))
            ).hexdigest(),
            "reference_audio_sha256": sorted(
                str(value.get("sha256", ""))
                for value in reference_sources.values()
                if isinstance(value, Mapping)
            ),
        }
    if narration_evidence_contract is not None:
        fingerprint_data["narration_evidence_contract"] = narration_evidence_contract
    if recipe_sha256 is not None:
        fingerprint_data["recipe_sha256"] = recipe_sha256
    fingerprint = hashlib.sha256(_safe_json(fingerprint_data)).hexdigest()
    version = fingerprint[:20]
    _, products_root = builder._roots()
    initiative_root = products_root / identity
    target = initiative_root / version
    for path in (initiative_root, target):
        if path.is_symlink():
            raise VideoProductError("AI video product destination must not contain symlinks")
    if target.exists():
        result = builder.verify_path(products_root, identity, version)
        return builder._record_creator_artifact(
            result,
            title=title,
            prompt=prompt,
            creator_initiative_id=creator_initiative_id,
            evolution_cycle_id=evolution_cycle_id,
        )
    if narration_script is not None and narration_engine_config is None:
        from muse.cantonese_tts import preflight_cantonese_tts_runtime

        preflight_cantonese_tts_runtime(builder.workspace / ".muse-canto-tts-py314", narration_model_dir)
        if narration_asr_model_dir is not None and sys.version_info[:2] != (3, 14):
            raise VideoProductError("Cantonese ASR currently requires the Python 3.14 main runtime")
    initiative_root.mkdir(parents=True, exist_ok=True)
    if initiative_root.is_symlink() or initiative_root.resolve().parent != products_root:
        raise VideoProductError("AI video product destination escapes product root")
    staging = Path(tempfile.mkdtemp(prefix=".wan-video-product-", dir=initiative_root))
    try:
        base_rendered = staging / "base-video.mp4"
        rendered = staging / "video.mp4"
        wan_options: dict[str, Any] = {}
        if generation_guard is not None:
            wan_options["admission_guard"] = generation_guard
        external_narration_audio: Path | None = None
        external_narration_synthesis: dict[str, Any] | None = None
        if narration_engine_config is not None:
            runtime_config = narration_engine_config.get("runtime")
            if not isinstance(runtime_config, Mapping):
                raise VideoProductError("external TTS runtime config is missing; no fallback is permitted")
            runtime_config = dict(runtime_config)
            runtime_config["workspace"] = str(builder.workspace)
            external_narration_audio = staging / "voiceover.wav"
            engine_id = narration_engine_config["engine"]
            if engine_id == "soulx_podcast":
                runtime_config["model_variant"] = narration_engine_config.get(
                    "model_variant", runtime_config.get("model_variant", "base")
                )
            if engine_id == "index_mlx":
                from muse.tts_index_mlx import synthesize_index_mlx

                external_narration_synthesis = synthesize_index_mlx(
                    narration_script,
                    external_narration_audio,
                    config=runtime_config,
                    reference_audio=narration_engine_config.get("reference_audio", {}),
                    parameters=narration_engine_config.get("parameters"),
                    segments=narration_engine_config.get("segments"),
                    timeout_seconds=min(
                        timeout_seconds, int(narration_engine_config.get("timeout_seconds", timeout_seconds))
                    ),
                )
            elif engine_id == "soulx_podcast":
                from muse.tts_soulx_podcast import synthesize_soulx_podcast

                external_narration_synthesis = synthesize_soulx_podcast(
                    narration_engine_config["dialogue_script"],
                    external_narration_audio,
                    config=runtime_config,
                    reference_audio_sources=narration_engine_config.get("reference_audio_sources", {}),
                    timeout_seconds=min(
                        timeout_seconds, int(narration_engine_config.get("timeout_seconds", timeout_seconds))
                    ),
                )
            else:
                raise VideoProductError("unknown narration engine; refusing silent fallback")
            if (
                not isinstance(external_narration_synthesis, dict)
                or external_narration_synthesis.get("status") != "completed"
                or not external_narration_audio.is_file()
                or external_narration_synthesis.get("audio_sha256")
                != hashlib.sha256(external_narration_audio.read_bytes()).hexdigest()
            ):
                raise VideoProductError(
                    "external TTS did not produce a hash-bound validated WAV; Wan generation was not started"
                )
            media_tools = discover_media_tools_fn()
            ffprobe_for_tts = next((item.executable for item in media_tools.tools if item.tool_id == "ffprobe"), None)
            if not ffprobe_for_tts:
                raise VideoProductError("FFprobe is required to align narration before single-shot video generation")
            if probe_duration_fn is None:
                from muse.video_product_builder import _probe_media_duration_seconds

                probe_duration_fn = _probe_media_duration_seconds
            voice_duration = probe_duration_fn(external_narration_audio, ffprobe_for_tts, stream_type="audio")
            if voice_duration > float(duration_seconds) + 0.05:
                raise VideoProductError(
                    f"single-shot narration is {voice_duration:.3f}s but video is limited to {float(duration_seconds):.3f}s; "
                    "use the multi-scene narration path rather than truncating voice audio"
                )
        generated = generate_wan21_t2v(
            prompt.strip(),
            base_rendered,
            negative_prompt=negative_prompt,
            aspect_ratio=aspect_ratio,
            duration_seconds=float(duration_seconds),
            steps=steps,
            seed=seed,
            timeout_seconds=timeout_seconds,
            resource_db=builder.workspace / "data" / "gpu-resources.sqlite3",
            workspace=builder.workspace,
            **wan_options,
        )
        if generated.get("status") != "completed" or not base_rendered.is_file():
            raise VideoProductError("local Wan generation did not return a completed MP4")
        if recipe_sha256 is not None:
            generated["recipe_sha256"] = recipe_sha256
        if narration_script is not None and narration_engine_config is None:
            return builder.package_generated_clip_with_cantonese_narration(
                title.strip(),
                prompt.strip(),
                base_rendered,
                narration_script=narration_script,
                model_dir=narration_model_dir,
                narration_prosody_plan=narration_prosody_plan,
                asr_model_dir=narration_asr_model_dir,
                negative_prompt=negative_prompt,
                generation_metadata=generated,
                motion_profile=motion_profile,
                creator_initiative_id=creator_initiative_id,
                evolution_cycle_id=evolution_cycle_id,
                narration_evidence_contract=narration_evidence_contract,
                require_qa_pass=require_qa_pass,
            )
        if external_narration_audio is not None:
            return builder.package_generated_clip(
                title.strip(),
                prompt.strip(),
                base_rendered,
                narration_path=external_narration_audio,
                narration_script=narration_script,
                narration_synthesis=external_narration_synthesis,
                negative_prompt=negative_prompt,
                generation_metadata=generated,
                motion_profile=motion_profile,
                creator_initiative_id=creator_initiative_id,
                evolution_cycle_id=evolution_cycle_id,
                narration_evidence_contract=narration_evidence_contract,
                require_qa_pass=require_qa_pass,
            )
        inventory = discover_media_tools_fn()
        tools = {item.tool_id: item.executable for item in inventory.tools}
        motion = builder._apply_motion_profile(
            base_rendered,
            rendered,
            motion_profile=motion_profile,
            title=title.strip(),
            width=int(generated.get("width") or 0),
            height=int(generated.get("height") or 0),
            fps=int(generated.get("fps") or 0),
            ffmpeg_path=tools.get("ffmpeg", ""),
            ffprobe_path=tools.get("ffprobe", ""),
            timeout_seconds=timeout_seconds,
        )
        if inspect_video_fn is None:
            from muse.video_product_builder import _inspect_product_video

            inspect_video_fn = _inspect_product_video
        qa_report = inspect_video_fn(
            rendered,
            ffprobe_path=tools.get("ffprobe"),
            ffmpeg_path=tools.get("ffmpeg"),
            expected_width=generated.get("width"),
            expected_height=generated.get("height"),
            expected_fps=generated.get("fps"),
            timeout_seconds=timeout_seconds,
        )
        if require_qa_pass:
            _require_mp4_qa_pass(qa_report, context="one-click video")
        visual_quality, visual_quality_bytes, visual_quality_summary = _build_visual_quality_evidence(rendered)
        quality_gate = _quality_gate_summary(qa_report)
        qa_report["quality_gate"] = quality_gate
        video_metadata = _finalize_video_metadata(generated, qa_report, rendered, motion=motion)
        if rendered.stat().st_size > _MAX_PRODUCT_BYTES:
            raise VideoProductError("generated MP4 exceeds the 2 GiB product limit")
        storyboard = {
            "schema_version": 1,
            "title": title.strip(),
            "production_mode": "local_ai_text_to_video",
            "final_output": {
                key: video_metadata[key]
                for key in ("duration_seconds", "frames", "width", "height", "fps", "has_audio", "bytes")
                if key in video_metadata
            },
            "ai_generation": "completed",
            "model": settings["model"],
            "prompt": prompt.strip(),
            "negative_prompt": negative_prompt,
            "settings": settings,
            "motion": motion,
            "scenes": [
                {
                    "order": 1,
                    "prompt": prompt.strip(),
                    "generation_status": "generated",
                    "prompt_id": generated.get("prompt_id"),
                    "seed": seed,
                }
            ],
        }
        readme = (
            f"# {title.strip()}\n\nMuse 本地 AI 视频产品。镜头由本机 ComfyUI + Wan 2.1 T2V 1.3B 生成，未调用云端视频 API。\n\n"
            f"- 模型：{settings['model']}\n- 画幅：{aspect_ratio}\n- 分辨率：{generated.get('width')}×{generated.get('height')}\n"
            f"- 帧率：{video_metadata.get('fps')} fps\n"
            f"- AI 原始镜头：约 {video_metadata.get('source_duration_seconds', generated.get('duration_seconds'))} 秒 / {video_metadata.get('source_frames', generated.get('frames'))} 帧\n"
            f"- Remotion 后成片：{video_metadata.get('duration_seconds')} 秒 / {video_metadata.get('frames')} 帧\n"
            f"- 采样步数：{steps}\n- Seed：{seed}\n- 成片：`video.mp4`\n\n"
            f"- Remotion 动效：{motion.get('profile')}；转场：{motion.get('transition', '无')}\n"
            f"- 技术质检：{quality_gate['status']}；产品状态仍为 testing。\n"
            f"- 视觉诊断：{visual_quality_summary['status']}；信号 {visual_quality_summary['signal_count']}；必须人工审片。\n"
            "技术质检通过不代表内容、版权、披露或平台审核通过。\n"
            "本版本为 480P 生成母版；发布前必须使用真实 AI 超分达到至少 720P，并完成逐镜人工审片。\n"
        ).encode("utf-8")
        (staging / "README.md").write_bytes(readme)
        (staging / "storyboard.json").write_bytes(_safe_json(storyboard))
        (staging / "qa-report.json").write_bytes(_safe_json(qa_report))
        (staging / "visual-quality-report.json").write_bytes(visual_quality_bytes)
        with zipfile.ZipFile(staging / "product.zip", "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(staging / "README.md", "README.md")
            archive.write(staging / "storyboard.json", "storyboard.json")
            archive.write(staging / "qa-report.json", "qa-report.json")
            archive.write(staging / "visual-quality-report.json", "visual-quality-report.json")
            archive.write(rendered, "video.mp4")
        files = {
            name: _hash_file(staging / name)
            for name in (
                "README.md",
                "storyboard.json",
                "qa-report.json",
                "visual-quality-report.json",
                "video.mp4",
                "product.zip",
            )
        }
        video_metadata["output"] = "video.mp4"
        video_metadata["motion"] = motion
        manifest = {
            "schema_version": 1,
            "builder_version": builder.BUILDER_VERSION,
            "product_kind": "video_creator",
            "initiative_id": identity,
            "version_id": version,
            "title": title.strip(),
            "status": "testing",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "input_sha256": fingerprint,
            "files": files,
            "video_metadata": video_metadata,
            "quality_gate": quality_gate,
            "visual_quality": visual_quality_summary,
            **(
                {
                    "recipe_provenance": {
                        "schema_version": 1,
                        "recipe_sha256": video_metadata["recipe_sha256"],
                        "relationship": "recipe_reference",
                    }
                }
                if video_metadata.get("recipe_sha256")
                else {}
            ),
            "source_assets": [],
            "audio_asset": None,
            "execution": {
                "arbitrary_code_executed": False,
                "network_access": False,
                "local_tools_invoked": ["comfyui", "wan21"]
                + (["node", "remotion", "ffmpeg"] if motion_profile != "none" else []),
                "ai_generation": "completed",
            },
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return builder._publish_staging(
            staging,
            products_root,
            identity,
            version,
            title=title,
            prompt=prompt,
            creator_initiative_id=creator_initiative_id,
            evolution_cycle_id=evolution_cycle_id,
        )
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
