"""Build versioned Muse video products from local assets or local Wan prompts.

Uses the existing FFmpeg factory and local ComfyUI/Wan generation; it never
installs models or calls cloud video APIs.
"""

import argparse
import errno
import hashlib
import json
import re
import math
import secrets
import shutil
import sys
import subprocess
import tempfile
import zipfile
from fractions import Fraction
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Mapping, Sequence

from muse.media import discover_media_tools
from muse.video_factory import AUDIO_EXTENSIONS, assemble_video_from_folder, discover_video_assets
from muse.video_qa import inspect_video_file, map_warnings_to_storyboard_scenes

_SOURCE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_MAX_INPUT_BYTES = 8 * 1024 * 1024 * 1024
_MAX_PRODUCT_BYTES = 2 * 1024 * 1024 * 1024


from muse.video_product_helpers import (
    VideoProductError,
    _allocate_wan_scene_durations,
    _build_cantonese_narration_prosody_record,
    _build_visual_quality_evidence,
    _compile_cantonese_narration_payload,
    _content_aware_scene_motion_directives,
    _default_scene_motion_directives,
    _finalize_video_metadata,
    _hash_file,
    _quality_gate_summary,
    _require_mp4_qa_pass,
    _resolve_recipe_sha256,
    _revalidate_claim_grounded_contract,
    _safe_json,
    _validate_narration_timeline,
    _validate_recipe_sha256,
)
from muse.video_product_verify import verify_video_product_path

from muse.video_product_media_probe import (
    _inspect_product_video,
    _probe_media_duration_seconds,
    _probe_video_stream_metadata,
)



class VideoProductBuilder:
    """Create a product-library entry from assets in data/video_sources/<key>."""

    BUILDER_VERSION = 17
    def __init__(self, workspace: str | Path, *, motion_workspace: str | Path | None = None) -> None:
        self.workspace = Path(workspace).resolve()
        if not self.workspace.is_dir():
            raise VideoProductError("workspace must be an existing directory")
        self.motion_workspace = Path(motion_workspace).resolve() if motion_workspace is not None else self.workspace
        if not self.motion_workspace.is_dir():
            raise VideoProductError("motion workspace must be an existing directory")


    def _roots(self) -> tuple[Path, Path]:
        data = self.workspace / "data"
        source_root = data / "video_sources"
        products_root = data / "products"
        for path in (data, source_root, products_root):
            if path.is_symlink():
                raise VideoProductError("video source and product roots must not contain symlinks")
        source_root.mkdir(parents=True, exist_ok=True)
        products_root.mkdir(parents=True, exist_ok=True)
        if source_root.resolve().parent != data.resolve() or products_root.resolve().parent != data.resolve():
            raise VideoProductError("video source or product root escapes the workspace")
        return source_root.resolve(), products_root.resolve()

    def _source(self, source_key: str, audio_name: str | None) -> tuple[Path, list[Path], Path | None]:
        if not isinstance(source_key, str) or not _SOURCE_KEY.fullmatch(source_key):
            raise ValueError("source must be a simple folder key (letters, numbers, _ or -)")
        source_root, _ = self._roots()
        source = source_root / source_key
        if source.is_symlink() or not source.is_dir() or source.resolve().parent != source_root:
            raise FileNotFoundError(f"copy source assets into data/video_sources/{source_key}")
        assets = discover_video_assets(source)
        for asset in assets:
            if asset.is_symlink() or asset.resolve().parent != source.resolve():
                raise VideoProductError("video source assets must be regular files inside the source folder")
        audio = None
        if audio_name is not None:
            if (not isinstance(audio_name, str) or not audio_name or Path(audio_name).name != audio_name
                    or Path(audio_name).suffix.casefold() not in AUDIO_EXTENSIONS):
                raise ValueError("audio must be a supported audio filename in the source folder")
            audio = source / audio_name
            if audio.is_symlink() or not audio.is_file() or audio.resolve().parent != source.resolve():
                raise FileNotFoundError("audio file not found inside the selected source folder")
        total = sum(path.stat().st_size for path in assets) + (audio.stat().st_size if audio else 0)
        if total > _MAX_INPUT_BYTES:
            raise ValueError("source assets exceed the 8 GiB input limit")
        return source, assets, audio

    def _apply_motion_profile(
        self, base_video: Path, output_video: Path, *, motion_profile: str,
        title: str, width: int, height: int, fps: int,
        ffmpeg_path: str, ffprobe_path: str, timeout_seconds: int, audio_mode: str = "narration",
        scene_assets: list[Path] | None = None, image_seconds: float = 4.0,
        shot_directives: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        from muse.video_product_staging import apply_motion_profile

        return apply_motion_profile(
            self.motion_workspace,
            base_video,
            output_video,
            motion_profile=motion_profile,
            title=title,
            width=width,
            height=height,
            fps=fps,
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            timeout_seconds=timeout_seconds,
            audio_mode=audio_mode,
            scene_assets=scene_assets,
            image_seconds=image_seconds,
            shot_directives=shot_directives,
            default_motion_directives_fn=_default_scene_motion_directives,
            error_cls=VideoProductError,
        )

    def build_from_source(
        self, source_key: str, title: str, *, audio_name: str | None = None,
        audio_mode: str = "music", narration_script: str | None = None,
        aspect_ratio: str = "16:9", fps: int = 30, image_seconds: float = 4.0,
        encoder: str = "auto", timeout_seconds: int = 3600, motion_profile: str = "none",
        creator_initiative_id: str | None = None, evolution_cycle_id: str | None = None,
        scene_analysis_metadata: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        from muse.video_product_source_ops import build_video_product_from_source
        return build_video_product_from_source(
            self,
            source_key,
            title,
            audio_name=audio_name,
            audio_mode=audio_mode,
            narration_script=narration_script,
            aspect_ratio=aspect_ratio,
            fps=fps,
            image_seconds=image_seconds,
            encoder=encoder,
            timeout_seconds=timeout_seconds,
            motion_profile=motion_profile,
            creator_initiative_id=creator_initiative_id,
            evolution_cycle_id=evolution_cycle_id,
            scene_analysis_metadata=scene_analysis_metadata,
            discover_media_tools_fn=discover_media_tools,
            assemble_video_from_folder_fn=assemble_video_from_folder,
            probe_media_duration_fn=_probe_media_duration_seconds,
            inspect_product_video_fn=_inspect_product_video,
            max_product_bytes=_MAX_PRODUCT_BYTES,
        )
    def _resolve_attempt_staging_directory(self, supplied: str | Path) -> Path:
        from muse.video_product_staging import resolve_attempt_staging_directory

        return resolve_attempt_staging_directory(
            self.workspace, supplied, error_cls=VideoProductError
        )

    def _resolve_checkpoint_scene_artifact(self, relative_path: str) -> Path:
        from muse.video_product_staging import resolve_checkpoint_scene_artifact

        return resolve_checkpoint_scene_artifact(
            self.workspace,
            relative_path,
            max_product_bytes=_MAX_PRODUCT_BYTES,
            error_cls=VideoProductError,
        )

    def build_from_scenes(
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
        from muse.video_product_scenes_ops import build_video_product_from_scenes
        return build_video_product_from_scenes(
            self, title, scenes,
            negative_prompt=negative_prompt, aspect_ratio=aspect_ratio, steps=steps,
            timeout_seconds=timeout_seconds, motion_profile=motion_profile,
            narration_script=narration_script, narration_prosody_plan=narration_prosody_plan,
            narration_model_dir=narration_model_dir, narration_asr_model_dir=narration_asr_model_dir,
            narration_evidence_contract=narration_evidence_contract,
            narration_engine_config=narration_engine_config,
            background_music_path=background_music_path, background_music_metadata=background_music_metadata,
            creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
            recipe_sha256=recipe_sha256, staging_directory=staging_directory,
            resume_scene_metadata=resume_scene_metadata, reusable_step_ids=reusable_step_ids,
            scene_checkpoint_callback=scene_checkpoint_callback,
            scene_generation_guard=scene_generation_guard, require_qa_pass=require_qa_pass,
        )

    def build_from_prompt(
        self, title: str, prompt: str, *, negative_prompt: str = "",
        aspect_ratio: str = "16:9", duration_seconds: float = 5.0,
        steps: int = 20, seed: int | None = None, timeout_seconds: int = 1800,
        motion_profile: str = "none",
        creator_initiative_id: str | None = None, evolution_cycle_id: str | None = None,
        narration_script: str | None = None,
        narration_prosody_plan: Mapping[str, Any] | None = None,
        narration_model_dir: str | Path | None = None,
        narration_asr_model_dir: str | Path | None = None,
        narration_evidence_contract: dict[str, Any] | None = None,
        narration_engine_config: Mapping[str, Any] | None = None,
        recipe_sha256: str | None = None,
        generation_guard: Callable[[Any], Any] | None = None,
        require_qa_pass: bool = False,
    ) -> dict[str, Any]:
        """Generate one local Wan 2.1 clip and optionally package verified Cantonese narration."""
        from muse.video_product_prompt_ops import build_video_product_from_prompt

        return build_video_product_from_prompt(
            self,
            title,
            prompt,
            negative_prompt=negative_prompt,
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
            steps=steps,
            seed=seed,
            timeout_seconds=timeout_seconds,
            motion_profile=motion_profile,
            creator_initiative_id=creator_initiative_id,
            evolution_cycle_id=evolution_cycle_id,
            narration_script=narration_script,
            narration_prosody_plan=narration_prosody_plan,
            narration_model_dir=narration_model_dir,
            narration_asr_model_dir=narration_asr_model_dir,
            narration_evidence_contract=narration_evidence_contract,
            narration_engine_config=narration_engine_config,
            recipe_sha256=recipe_sha256,
            generation_guard=generation_guard,
            require_qa_pass=require_qa_pass,
            discover_media_tools_fn=discover_media_tools,
            probe_duration_fn=_probe_media_duration_seconds,
            inspect_video_fn=_inspect_product_video,
        )

    def package_generated_clip(
        self, title: str, prompt: str, source_path: str | Path, *,
        negative_prompt: str = "", generation_metadata: dict[str, Any],
        scene_records: list[dict[str, Any]] | None = None,
        scene_asset_paths: list[str | Path] | None = None,
        narration_path: str | Path | None = None, narration_script: str | None = None,
        subtitle_path: str | Path | None = None, narration_asr: dict[str, Any] | None = None,
        narration_evidence_contract: dict[str, Any] | None = None,
        narration_prosody: dict[str, Any] | None = None,
        narration_synthesis: dict[str, Any] | None = None,
        background_music_path: str | Path | None = None,
        background_music_metadata: Mapping[str, Any] | None = None,
        motion_profile: str = "none",
        pre_rendered_motion: dict[str, Any] | None = None,
        source_assets: list[dict[str, Any]] | None = None,
        production_mode: str = "local_ai_text_to_video", ai_generation: str = "completed",
        creator_initiative_id: str | None = None, evolution_cycle_id: str | None = None,
        require_qa_pass: bool = False,
    ) -> dict[str, Any]:
        """Package a verified local MP4, optionally enforcing narration and source provenance."""
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
            raise ValueError("title must contain 1-160 characters")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 2000:
            raise ValueError("prompt must contain 1-2000 characters")
        if not isinstance(negative_prompt, str) or len(negative_prompt) > 1000:
            raise ValueError("negative_prompt must be at most 1000 characters")
        if not isinstance(generation_metadata, dict) or generation_metadata.get("status") != "completed":
            raise ValueError("generation_metadata must describe a completed local render")
        if production_mode not in {"local_ai_text_to_video", "local_asset_assembly"}:
            raise ValueError("production_mode is unsupported")
        expected_ai_generation = "completed" if production_mode == "local_ai_text_to_video" else "not_requested"
        if ai_generation != expected_ai_generation:
            raise ValueError("ai_generation does not match production_mode")
        if not isinstance(require_qa_pass, bool):
            raise ValueError("require_qa_pass must be a boolean")
        if motion_profile not in {"none", "brand_intro_outro"}:
            raise ValueError("motion_profile must be none or brand_intro_outro")
        if pre_rendered_motion is not None and motion_profile != "none":
            raise ValueError("pre_rendered_motion cannot be combined with a second motion_profile")
        if pre_rendered_motion is not None:
            if (not isinstance(pre_rendered_motion, dict)
                    or pre_rendered_motion.get("status") not in {"completed", "disabled"}
                    or pre_rendered_motion.get("profile") not in {"none", "brand_intro_outro", "brand_scene_transitions"}):
                raise ValueError("pre_rendered_motion must describe a completed supported Remotion profile")
            motion_keys = {
                "status", "profile", "transition", "renderer", "composition_id", "width", "height", "fps",
                "duration_seconds", "frames", "bytes", "sha256", "scene_count",
                "scene_transition_seconds", "scene_timeline",
            }
            pre_rendered_motion = {key: pre_rendered_motion[key] for key in motion_keys if key in pre_rendered_motion}
            if len(_safe_json(pre_rendered_motion)) > 64 * 1024:
                raise ValueError("pre_rendered_motion metadata exceeds 64 KiB")

        if scene_records is None:
            normalized_scenes = [{
                "order": 1, "prompt": prompt.strip(), "generation_status": "generated",
                "prompt_id": generation_metadata.get("prompt_id"), "seed": generation_metadata.get("seed"),
            }]
        else:
            if not isinstance(scene_records, list) or not 1 <= len(scene_records) <= 20:
                raise ValueError("scene_records must contain between 1 and 20 scenes")
            normalized_scenes = []
            for index, scene in enumerate(scene_records, start=1):
                if not isinstance(scene, dict) or set(scene) - {
                    "order", "prompt", "prompt_id", "seed", "generation_status", "source_file",
                    "duration_seconds", "frames", "width", "height", "fps",
                }:
                    raise ValueError("scene_records contains an invalid scene shape")
                order = scene.get("order", index)
                scene_prompt = scene.get("prompt")
                if (isinstance(order, bool) or not isinstance(order, int) or order != index
                        or not isinstance(scene_prompt, str) or not scene_prompt.strip() or len(scene_prompt) > 2000
                        or scene.get("generation_status", "generated") != "generated"):
                    raise ValueError("scene_records contains an invalid order, prompt or generation status")
                prompt_id, seed, source_file = scene.get("prompt_id"), scene.get("seed"), scene.get("source_file")
                if prompt_id is not None and (not isinstance(prompt_id, str) or not prompt_id or len(prompt_id) > 128):
                    raise ValueError("scene_records contains an invalid prompt_id")
                if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**32 - 1):
                    raise ValueError("scene_records contains an invalid seed")
                if source_file is not None and (not isinstance(source_file, str) or not source_file or Path(source_file).name != source_file):
                    raise ValueError("scene_records contains an invalid source_file")
                details = {key: scene[key] for key in ("duration_seconds", "frames", "width", "height", "fps") if key in scene}
                if "duration_seconds" in details and (
                    isinstance(details["duration_seconds"], bool) or not isinstance(details["duration_seconds"], (int, float))
                    or not math.isfinite(details["duration_seconds"]) or details["duration_seconds"] <= 0
                ):
                    raise ValueError("scene_records contains an invalid duration_seconds")
                for key in ("frames", "width", "height"):
                    if key in details and (isinstance(details[key], bool) or not isinstance(details[key], int) or details[key] <= 0):
                        raise ValueError(f"scene_records contains invalid {key}")
                if "fps" in details and (isinstance(details["fps"], bool) or not isinstance(details["fps"], (int, float)) or not math.isfinite(details["fps"]) or details["fps"] <= 0):
                    raise ValueError("scene_records contains invalid fps")
                normalized_scenes.append({
                    "order": order, "prompt": scene_prompt.strip(), "generation_status": "generated",
                    "prompt_id": prompt_id, "seed": seed,
                    **({"source_file": source_file} if source_file else {}), **details,
                })
            if len(_safe_json(normalized_scenes)) > 32 * 1024:
                raise ValueError("scene_records exceeds 32 KiB")
        scene_asset_sources: list[Path] = []
        scene_asset_facts: list[dict[str, Any]] = []
        if scene_asset_paths is not None:
            if not isinstance(scene_asset_paths, list) or len(scene_asset_paths) != len(normalized_scenes):
                raise ValueError("scene_asset_paths must match the number of normalized scenes")
            scene_asset_total = 0
            seen_scene_names: set[str] = set()
            for index, raw_path in enumerate(scene_asset_paths, start=1):
                path = Path(raw_path).expanduser()
                if (path.suffix.casefold() != ".mp4" or any(parent.is_symlink() for parent in (path, *path.parents))
                        or not path.is_file()):
                    raise VideoProductError(f"scene asset {index} must be a regular MP4 without symlink parents")
                path = path.resolve(strict=True)
                size = path.stat().st_size
                if size < 12:
                    raise VideoProductError(f"scene asset {index} is empty or invalid")
                scene_asset_total += size
                if scene_asset_total > _MAX_PRODUCT_BYTES:
                    raise VideoProductError("combined source scene assets exceed the 2 GiB product limit")
                if path.name in seen_scene_names:
                    raise VideoProductError("scene asset filenames must be unique")
                seen_scene_names.add(path.name)
                if normalized_scenes[index - 1].get("source_file") not in {None, path.name}:
                    raise VideoProductError("scene asset filename does not match its storyboard source_file")
                scene_asset_sources.append(path)
                scene_asset_facts.append({
                    "order": index, "name": path.name, "archive_path": f"scenes/{path.name}",
                    "bytes": size, "sha256": _hash_file(path),
                })

        source = Path(source_path).expanduser()
        if any(parent.is_symlink() for parent in (source, *source.parents)):
            raise VideoProductError("generated MP4 source must not contain symlinks")
        if source.suffix.casefold() != ".mp4" or not source.is_file():
            raise VideoProductError("generated clip source must be a regular MP4 file")
        source = source.resolve(strict=True)
        source_size = source.stat().st_size
        if scene_asset_sources and sum(fact["bytes"] for fact in scene_asset_facts) + source_size > _MAX_PRODUCT_BYTES:
            raise VideoProductError("combined scene sources and final MP4 exceed the 2 GiB product limit")
        if source_size < 12 or source_size > _MAX_PRODUCT_BYTES:
            raise VideoProductError("generated MP4 is empty, invalid or exceeds the 2 GiB product limit")
        with source.open("rb") as stream:
            header = stream.read(12)
        if len(header) < 12 or header[4:8] != b"ftyp":
            raise VideoProductError("generated clip source is not a valid MP4 container")
        source_sha256 = _hash_file(source)

        narration = Path(narration_path).expanduser() if narration_path is not None else None
        if narration_script is not None and (
            not isinstance(narration_script, str) or not narration_script.strip() or len(narration_script) > 20000
        ):
            raise ValueError("narration_script must contain 1-20000 characters when provided")
        if narration_evidence_contract is not None:
            contract = narration_evidence_contract
            if (not isinstance(contract, dict)
                    or contract.get("schema_version") != 1
                    or contract.get("contract") != "claim_grounded_narration"
                    or contract.get("publishable") is not True
                    or contract.get("status") != "ready"
                    or not isinstance(contract.get("segments"), list)
                    or not contract["segments"]):
                raise VideoProductError("claim-grounded narration evidence contract is blocked or invalid")
            if narration is None or narration_script is None:
                raise VideoProductError("claim-grounded narration requires matching narration audio and script")
            contract_text = []
            for segment in contract["segments"]:
                if (not isinstance(segment, dict) or not isinstance(segment.get("text"), str)
                        or not segment["text"].strip() or not isinstance(segment.get("factual"), bool)):
                    raise VideoProductError("claim-grounded narration contract contains an invalid segment")
                if segment["factual"]:
                    if (not isinstance(segment.get("claim_ids"), list) or not segment["claim_ids"]
                            or segment.get("gate_status") != "ready"):
                        raise VideoProductError("claim-grounded factual narration segment lacks verified Claim support")
                elif segment.get("gate_status") != "not_applicable":
                    raise VideoProductError("non-factual narration segment has an invalid gate state")
                contract_text.append("".join(segment["text"].split()))
            if "".join(contract_text) != "".join(narration_script.split()):
                raise VideoProductError("claim-grounded narration contract text does not match the packaged script")
            try:
                contract_bytes = _safe_json(contract)
            except (TypeError, ValueError):
                raise VideoProductError("claim-grounded narration contract is not valid bounded JSON") from None
            if len(contract_bytes) > 1024 * 1024:
                raise VideoProductError("claim-grounded narration contract exceeds 1 MiB")
            _revalidate_claim_grounded_contract(self.workspace, contract)
        if narration is not None:
            if (narration.suffix.casefold() not in AUDIO_EXTENSIONS
                    or any(parent.is_symlink() for parent in (narration, *narration.parents))
                    or not narration.is_file()):
                raise VideoProductError("narration_path must be a regular supported audio file without symlink parents")
            narration = narration.resolve(strict=True)
            if narration.stat().st_size <= 0 or narration.stat().st_size > _MAX_INPUT_BYTES:
                raise VideoProductError("narration audio is empty or exceeds the 8 GiB input limit")
        elif narration_script is not None:
            raise ValueError("narration_path is required when narration_script is provided")
        narration_fact = (
            {"name": narration.name, "bytes": narration.stat().st_size, "sha256": _hash_file(narration)}
            if narration else None
        )
        narration_synthesis_fact = None
        if narration_synthesis is not None:
            if (narration_fact is None or not isinstance(narration_synthesis, dict)
                    or narration_synthesis.get("status") != "completed"
                    or not isinstance(narration_synthesis.get("engine"), str)
                    or not narration_synthesis.get("engine")
                    or narration_synthesis.get("audio_sha256") != narration_fact["sha256"]):
                raise VideoProductError("narration synthesis provenance must bind the completed TTS engine to the exact WAV")
            synthesis_keys = (
                "status", "engine", "model_repo", "model_revision", "license", "non_commercial",
                "code_repository", "code_revision", "language", "sample_rate", "channels",
                "frames", "duration_seconds", "bytes", "segment_count", "speaker_count",
                "inserted_pause_frames", "inserted_pause_seconds", "audio_sha256", "raw_audio_sha256",
                "parameters", "seed", "reference_audio_sources", "output", "afftdn",
                "gpu_resource_lease",
                "applied_controls", "backend_capabilities", "unsupported_controls",
                "api_async_used", "single_scheduler", "written_authorization",
            )
            narration_synthesis_fact = {
                key: narration_synthesis[key] for key in synthesis_keys if key in narration_synthesis
            }
            if len(_safe_json(narration_synthesis_fact)) > 64 * 1024:
                raise VideoProductError("narration synthesis provenance exceeds 64 KiB")
        if production_mode == "local_asset_assembly" and narration_fact is None:
            raise VideoProductError("local asset assembly requires a real synthesized narration track")
        if production_mode == "local_asset_assembly" and narration_synthesis_fact is None:
            raise VideoProductError("local asset assembly requires auditable TTS synthesis provenance")
        if narration_prosody is not None:
            runtime_prosody = narration_prosody.get("runtime") if isinstance(narration_prosody, dict) else None
            prosody_segments = narration_prosody.get("segments") if isinstance(narration_prosody, dict) else None
            pause_frames = runtime_prosody.get("inserted_pause_frames") if isinstance(runtime_prosody, dict) else None
            expected_applied = ["pause_after"] if isinstance(pause_frames, int) and not isinstance(pause_frames, bool) and pause_frames > 0 else []
            if (narration is None or narration_script is None
                    or narration_prosody.get("schema") != "muse.narration.prosody.runtime.v1"
                    or not isinstance(runtime_prosody, dict)
                    or runtime_prosody.get("audio_sha256") != narration_fact["sha256"]
                    or not isinstance(prosody_segments, list) or not 1 <= len(prosody_segments) <= 16
                    or runtime_prosody.get("segment_count") != len(prosody_segments)
                    or narration_prosody.get("backend_capabilities") != ["pause_after"]
                    or runtime_prosody.get("backend_capabilities") != ["pause_after"]
                    or runtime_prosody.get("applied_controls") != expected_applied
                    or not isinstance(pause_frames, int) or isinstance(pause_frames, bool) or pause_frames < 0
                    or narration_prosody.get("audio_effects_verified") is not False
                    or narration_prosody.get("waveform_pause_accounting_verified") is not True
                    or narration_prosody.get("waveform_pause_verified") is not (pause_frames > 0)
                    or narration_prosody.get("human_listening_review_required") is not True):
                raise VideoProductError("narration prosody evidence must bind the actual narration WAV and preserve review status")

            try:
                prosody_bytes = _safe_json(narration_prosody)
            except (TypeError, ValueError):
                raise VideoProductError("narration prosody evidence is not bounded JSON") from None
            if len(prosody_bytes) > 64 * 1024:
                raise VideoProductError("narration prosody evidence exceeds 64 KiB")

        background_music = Path(background_music_path).expanduser() if background_music_path is not None else None
        if background_music is not None:
            if narration is None:
                raise ValueError("background_music_path requires narration_path so the voice can drive ducking")
            if (background_music.suffix.casefold() not in AUDIO_EXTENSIONS
                    or any(parent.is_symlink() for parent in (background_music, *background_music.parents))
                    or not background_music.is_file()):
                raise VideoProductError("background_music_path must be a regular supported audio file without symlink parents")
            background_music = background_music.resolve(strict=True)
            if background_music.stat().st_size <= 0 or background_music.stat().st_size > _MAX_INPUT_BYTES:
                raise VideoProductError("background music is empty or exceeds the 8 GiB input limit")
        background_music_fact = (
            {"name": background_music.name, "bytes": background_music.stat().st_size,
             "sha256": _hash_file(background_music)} if background_music else None
        )
        if background_music_metadata is not None:
            if background_music is None or not isinstance(background_music_metadata, Mapping):
                raise ValueError("background_music_metadata requires a verified background_music_path")
            background_music_metadata = dict(background_music_metadata)
            if set(background_music_metadata) != {"license", "source_url", "attribution", "modifications"}:
                raise ValueError("background_music_metadata contains unsupported or missing fields")
            if (background_music_metadata.get("license") != "CC BY 4.0"
                    or not isinstance(background_music_metadata.get("source_url"), str)
                    or not str(background_music_metadata.get("source_url")).startswith("https://")
                    or not isinstance(background_music_metadata.get("attribution"), str)
                    or not background_music_metadata["attribution"].strip()
                    or background_music_metadata.get("modifications") != [
                        "trimmed_to_video_duration", "faded_out", "sidechain_ducked_under_narration",
                    ]):
                raise ValueError("background_music license, source, attribution or modification record is incomplete")
        background_music_member = (
            "music/" + background_music.name if background_music else None
        )
        subtitles = Path(subtitle_path).expanduser() if subtitle_path is not None else None
        if subtitles is not None:
            if (subtitles.suffix.casefold() != ".srt"
                    or any(parent.is_symlink() for parent in (subtitles, *subtitles.parents))
                    or not subtitles.is_file() or subtitles.stat().st_size <= 0
                    or subtitles.stat().st_size > 4 * 1024 * 1024):
                raise VideoProductError("subtitle_path must be a regular non-empty SRT file no larger than 4 MiB")
            subtitles = subtitles.resolve(strict=True)
        if subtitles is not None and narration is None:
            raise ValueError("narration_path is required when subtitle_path is provided")
        subtitle_fact = ({"name": "subtitles.srt", "bytes": subtitles.stat().st_size,
                          "sha256": _hash_file(subtitles)} if subtitles else None)
        asr_fact = None
        if narration_asr is not None:
            if subtitles is None or narration_fact is None or not isinstance(narration_asr, dict):
                raise ValueError("narration_asr requires narration audio and a subtitle file")
            from muse.cantonese_asr import MODEL_REPO, MODEL_REVISION
            comparison = narration_asr.get("comparison")
            asr_subtitles = narration_asr.get("subtitles")
            if (narration_asr.get("status") not in {"passed", "needs_review"}
                    or narration_asr.get("model_repo") != MODEL_REPO
                    or narration_asr.get("model_revision") != MODEL_REVISION
                    or narration_asr.get("audio_sha256") != narration_fact["sha256"]
                    or not isinstance(narration_asr.get("model_sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", narration_asr["model_sha256"])
                    or not isinstance(narration_asr.get("transcript"), str)
                    or not isinstance(comparison, dict)
                    or comparison.get("status") != narration_asr.get("status")
                    or comparison.get("metric") != "character_error_rate"
                    or isinstance(comparison.get("cer"), bool)
                    or not isinstance(comparison.get("cer"), (int, float))
                    or not math.isfinite(comparison["cer"]) or not 0 <= comparison["cer"] <= 1
                    or not isinstance(asr_subtitles, dict)
                    or asr_subtitles.get("sha256") != subtitle_fact["sha256"]
                    or asr_subtitles.get("bytes") != subtitle_fact["bytes"]
                    or narration_asr.get("human_listening_review_required") is not True):
                raise ValueError("narration_asr provenance does not match the pinned model, audio and SRT assets")
            asr_fact = {key: narration_asr[key] for key in (
                "status", "engine", "model_repo", "model_revision", "model_sha256",
                "audio_sha256", "transcript", "segment_count", "subtitle_timing", "comparison",
                "human_listening_review_required",
            ) if key in narration_asr}
            if len(_safe_json(asr_fact)) > 64 * 1024:
                raise ValueError("narration_asr metadata exceeds 64 KiB")


        normalized_source_assets = []
        if source_assets is not None:
            if not isinstance(source_assets, list) or not 1 <= len(source_assets) <= 200:
                raise ValueError("source_assets must contain between 1 and 200 source records")
            seen_source_names = set()
            for item in source_assets:
                if (not isinstance(item, dict) or set(item) != {"name", "bytes", "sha256"}
                        or not isinstance(item.get("name"), str) or not item["name"]
                        or Path(item["name"]).name != item["name"] or item["name"] in seen_source_names
                        or isinstance(item.get("bytes"), bool) or not isinstance(item.get("bytes"), int)
                        or item["bytes"] <= 0 or not isinstance(item.get("sha256"), str)
                        or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])):
                    raise ValueError("source_assets contains an invalid provenance record")
                seen_source_names.add(item["name"])
                normalized_source_assets.append({
                    "name": item["name"], "bytes": item["bytes"], "sha256": item["sha256"],
                })
        if production_mode == "local_asset_assembly" and not normalized_source_assets:
            raise VideoProductError("local asset assembly requires source asset provenance")
        if production_mode == "local_asset_assembly" and (subtitle_fact is None or asr_fact is None):
            raise VideoProductError("local asset assembly requires passed local ASR and a subtitle file")

        metadata_keys = {
            "status", "prompt_id", "model", "seed", "aspect_ratio", "fps",
            "duration_seconds", "frames", "width", "height", "steps", "bytes", "has_audio",
            "recipe_sha256",
        }
        metadata = {key: generation_metadata[key] for key in metadata_keys if key in generation_metadata}
        if "recipe_sha256" in metadata:
            metadata["recipe_sha256"] = _validate_recipe_sha256(metadata["recipe_sha256"])
        try:
            metadata_bytes = _safe_json(metadata)
        except (TypeError, ValueError):
            raise ValueError("generation_metadata must contain bounded JSON values") from None
        if len(metadata_bytes) > 16 * 1024:
            raise ValueError("generation_metadata exceeds 16 KiB")
        effective_motion_profile = (
            pre_rendered_motion.get("profile") if pre_rendered_motion is not None else motion_profile
        )
        settings = {key: value for key, value in metadata.items() if key != "status"}
        settings.update({
            "production_mode": production_mode,
            "ai_generation": ai_generation,
            "motion_profile": effective_motion_profile,
        })
        identity_prefix = "muse-video-local:" if production_mode == "local_asset_assembly" else "muse-video-ai:"
        identity = hashlib.sha256((identity_prefix + title.strip() + ":" + prompt.strip()).encode("utf-8")).hexdigest()[:32]
        fingerprint_data = {
            "builder_version": self.BUILDER_VERSION, "prompt": prompt.strip(),
            "negative_prompt": negative_prompt, "generation_metadata": metadata,
            "production_mode": production_mode, "ai_generation": ai_generation,
            "scene_records": normalized_scenes, "generated_clip_sha256": source_sha256,
            "narration_asset": narration_fact, "narration_script": narration_script,
            "narration_prosody": narration_prosody, "narration_synthesis": narration_synthesis_fact,
            "motion_profile": effective_motion_profile, "pre_rendered_motion": pre_rendered_motion,
            "subtitle_asset": subtitle_fact, "narration_asr": asr_fact,
            "background_music_asset": background_music_fact,
            "scene_assets": scene_asset_facts, "source_assets": normalized_source_assets,
        }
        if narration_evidence_contract is not None:
            fingerprint_data["narration_evidence_contract"] = narration_evidence_contract
        fingerprint = hashlib.sha256(_safe_json(fingerprint_data)).hexdigest()
        version = fingerprint[:20]
        _, products_root = self._roots()
        initiative_root = products_root / identity
        target = initiative_root / version
        for path in (initiative_root, target):
            if path.is_symlink():
                raise VideoProductError("AI video product destination must not contain symlinks")
        if target.exists():
            result = self.verify_path(products_root, identity, version)
            return self._record_creator_artifact(
                result, title=title, prompt=prompt, creator_initiative_id=creator_initiative_id,
                evolution_cycle_id=evolution_cycle_id,
            )
        initiative_root.mkdir(parents=True, exist_ok=True)
        if initiative_root.is_symlink() or initiative_root.resolve().parent != products_root:
            raise VideoProductError("AI video product destination escapes product root")
        staging = Path(tempfile.mkdtemp(prefix=".wan-video-product-recovered-", dir=initiative_root))
        try:
            inventory = discover_media_tools()
            tools = {item.tool_id: item.executable for item in inventory.tools}
            ffmpeg, ffprobe = tools.get("ffmpeg"), tools.get("ffprobe")
            narration_timeline = None
            scene_asset_copies: list[tuple[Path, str]] = []
            for path, fact in zip(scene_asset_sources, scene_asset_facts):
                copy_path = staging / fact["archive_path"]
                copy_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, copy_path)
                if _hash_file(path) != fact["sha256"] or _hash_file(copy_path) != fact["sha256"]:
                    raise VideoProductError("source scene MP4 changed while being packaged")
                scene_asset_copies.append((copy_path, fact["archive_path"]))
            from muse.video_product_audio_mux import prepare_and_mux_narration_audio

            (
                base_rendered,
                rendered,
                narration_timeline,
                qa_speech_windows,
                background_music_mix,
                video_duration,
            ) = prepare_and_mux_narration_audio(
                staging=staging,
                source=source,
                source_sha256=source_sha256,
                narration=narration,
                narration_fact=narration_fact,
                narration_timeline=narration_timeline,
                subtitles=subtitles,
                background_music=background_music,
                background_music_fact=background_music_fact,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                probe_media_duration_fn=_probe_media_duration_seconds,
                validate_narration_timeline_fn=_validate_narration_timeline,
                hash_file_fn=_hash_file,
                error_cls=VideoProductError,
            )
            width, height, fps = metadata.get("width"), metadata.get("height"), metadata.get("fps")
            if motion_profile != "none" and any(
                isinstance(value, bool) or not isinstance(value, int) for value in (width, height, fps)
            ):
                raise VideoProductError("motion packaging requires verified integer width, height and fps metadata")
            if pre_rendered_motion is not None:
                shutil.copyfile(base_rendered, rendered)
                motion = pre_rendered_motion
            else:
                motion = self._apply_motion_profile(
                    base_rendered, rendered, motion_profile=motion_profile, title=title.strip(),
                    width=width or 0, height=height or 0, fps=fps or 0,
                    ffmpeg_path=ffmpeg or "", ffprobe_path=ffprobe or "", timeout_seconds=900,
                )
            if _hash_file(source) != source_sha256:
                raise VideoProductError("generated source MP4 changed during motion packaging")
            from muse.video_product_package_finalize import finalize_packaged_clip_qa_and_storyboard

            (
                qa_report, visual_quality, visual_quality_bytes,
                visual_quality_summary, quality_gate, video_metadata, storyboard,
            ) = finalize_packaged_clip_qa_and_storyboard(
                rendered=rendered, ffprobe=ffprobe, ffmpeg=ffmpeg, metadata=metadata, motion=motion,
                narration=narration, narration_script=narration_script, narration_fact=narration_fact,
                narration_synthesis_fact=narration_synthesis_fact, narration_prosody=narration_prosody,
                narration_timeline=narration_timeline, narration_evidence_contract=narration_evidence_contract,
                subtitles=subtitles, subtitle_fact=subtitle_fact, asr_fact=asr_fact,
                qa_speech_windows=qa_speech_windows, background_music=background_music,
                background_music_fact=background_music_fact, background_music_member=background_music_member,
                background_music_mix=background_music_mix, require_qa_pass=require_qa_pass,
                title=title, production_mode=production_mode, ai_generation=ai_generation,
                prompt=prompt, negative_prompt=negative_prompt, settings=settings,
                source_sha256=source_sha256, normalized_scenes=normalized_scenes,
                scene_asset_facts=scene_asset_facts, normalized_source_assets=normalized_source_assets,
                inspect_product_video_fn=_inspect_product_video, require_mp4_qa_pass_fn=_require_mp4_qa_pass,
                build_visual_quality_evidence_fn=_build_visual_quality_evidence,
                quality_gate_summary_fn=_quality_gate_summary, finalize_video_metadata_fn=_finalize_video_metadata,
            )
            from muse.video_product_staging import write_packaged_clip_artifacts

            write_packaged_clip_artifacts(
                staging=staging,
                rendered=rendered,
                source=source,
                source_size=source_size,
                source_sha256=source_sha256,
                title=title,
                production_mode=production_mode,
                metadata=metadata,
                video_metadata=video_metadata,
                video_duration=video_duration if background_music_fact else 0.0,
                motion=motion,
                effective_motion_profile=effective_motion_profile,
                visual_quality_summary=visual_quality_summary,
                visual_quality_bytes=visual_quality_bytes,
                storyboard=storyboard,
                qa_report=qa_report,
                quality_gate=quality_gate,
                ai_generation=ai_generation,
                fingerprint=fingerprint,
                builder_version=self.BUILDER_VERSION,
                identity=identity,
                version=version,
                normalized_source_assets=normalized_source_assets,
                scene_asset_facts=scene_asset_facts,
                scene_asset_copies=scene_asset_copies,
                narration=narration,
                narration_script=narration_script,
                narration_fact=narration_fact,
                narration_synthesis_fact=narration_synthesis_fact,
                narration_prosody=narration_prosody,
                narration_timeline=narration_timeline,
                narration_evidence_contract=narration_evidence_contract,
                subtitles=subtitles,
                subtitle_fact=subtitle_fact,
                asr_fact=asr_fact,
                background_music=background_music,
                background_music_member=background_music_member,
                background_music_fact=background_music_fact,
                background_music_metadata=background_music_metadata,
                background_music_mix=background_music_mix,
                safe_json_fn=_safe_json,
                hash_file_fn=_hash_file,
                error_cls=VideoProductError,
            )
            return self._publish_staging(
                staging, products_root, identity, version, title=title, prompt=prompt,
                creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
            )
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)


    def package_generated_clip_with_cantonese_narration(
        self, title: str, prompt: str, source_path: str | Path, *,
        narration_script: str, model_dir: str | Path,
        narration_prosody_plan: Mapping[str, Any] | None = None,
        asr_model_dir: str | Path | None = None, asr_max_cer: float | None = None,
        **package_options: Any,
    ) -> dict[str, Any]:
        """Synthesize Cantonese narration and optionally verify it with local ASR subtitles."""
        from muse.video_product_source_ops import package_generated_clip_with_cantonese_narration as _impl
        return _impl(
            self,
            title,
            prompt,
            source_path,
            narration_script=narration_script,
            model_dir=model_dir,
            narration_prosody_plan=narration_prosody_plan,
            asr_model_dir=asr_model_dir,
            asr_max_cer=asr_max_cer,
            **package_options,
        )


    def package_approved_subtitle_revision(
        self, initiative_id: str, version: str, review_document: dict[str, Any],
    ) -> dict[str, Any]:
        """Create a new immutable product version with a human-approved MP4 subtitle track."""
        from muse.video_product_subtitle_revision import package_approved_subtitle_revision as _impl
        return _impl(self, initiative_id, version, review_document)

    def _publish_staging(
        self, staging: Path, products_root: Path, identity: str, version: str, *,
        title: str, prompt: str, creator_initiative_id: str | None,
        evolution_cycle_id: str | None,
    ) -> dict[str, Any]:
        """Publish one staged version, or safely reuse a concurrent valid winner."""
        target = Path(products_root) / identity / version
        try:
            staging.rename(target)
        except OSError as exc:
            # Linux reports ENOTEMPTY when a directory rename races with an
            # already-published non-empty version; Windows commonly reports
            # FileExistsError/EEXIST for the same condition.
            if exc.errno not in {errno.EEXIST, errno.ENOTEMPTY} or not target.is_dir():
                raise
        result = self.verify_path(products_root, identity, version)
        return self._record_creator_artifact(
            result, title=title, prompt=prompt,
            creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
        )

    def _record_creator_artifact(
        self, result: dict[str, Any], *, title: str, prompt: str,
        creator_initiative_id: str | None, evolution_cycle_id: str | None,
    ) -> dict[str, Any]:
        """Attach a verified video package to the single Creator Initiative Ledger."""
        from muse.video_product_source_ops import record_creator_artifact
        return record_creator_artifact(
            self.workspace,
            result,
            title=title,
            prompt=prompt,
            creator_initiative_id=creator_initiative_id,
            evolution_cycle_id=evolution_cycle_id,
        )
    @staticmethod
    def verify_path(products_root: str | Path, initiative_id: str, version: str) -> dict[str, Any]:
        return verify_video_product_path(
            products_root,
            initiative_id,
            version,
            error_cls=VideoProductError,
            max_product_bytes=_MAX_PRODUCT_BYTES,
            hash_file_fn=_hash_file,
        )

def main(argv: Sequence[str] | None = None) -> int:
    from muse.video_product_package_finalize import run_video_product_builder_cli

    return run_video_product_builder_cli(argv, builder_cls=VideoProductBuilder, error_cls=VideoProductError)


if __name__ == "__main__":
    raise SystemExit(main())
