"""Commander-governed One-Click Video Production pipeline (Muse P0 flagship).

Runs the full local-first video creation loop strictly through MuseCommander
and TaskQueue (no second scheduler):

    plan_script -> synthesize_narration -> compose_video -> quality_gate
    -> package_product -> record_experience

Every artifact is verified by FFprobe + full FFmpeg decode + EBU R128 audio QA
(`muse.video_qa.inspect_video_file`), packaged into a `VideoProductBuilder`
verified `video_creator` product (`video.mp4` + `product.zip` + `manifest.json`
+ `qa-report.json` + `subtitles.srt` + `storyboard.json` + `README.md`) ready
for Dashboard playback/download, and written back to Agent Track experience.
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.cantonese_tts import (
    MODEL_LICENSE,
    MODEL_REPO,
    MODEL_REVISION,
    preflight_cantonese_tts_runtime,
    synthesize_cantonese_segment_payload_with_runtime,
)
from muse.dual_track_memory import DualTrackMemory
from muse.error_journal import record_suppressed_error
from muse.media import discover_media_tools
from muse.muse_commander import MuseCommander
from muse.process_utils import no_console_window_kwargs
from muse.research_wiki import ResearchWiki
from muse.video_product_builder import VideoProductBuilder
from muse.video_qa import inspect_video_file
from muse.video_workflow import validate_storyboard

from muse.video_comfy_wan_bridge import (  # noqa: F401
    WAN21_QUALITY_TIERS,
    _render_scene_via_comfyui,
    build_wan21_workflow,
    build_wan21_workflow_for_tier,
    probe_comfyui_shot_source,
    resolve_comfyui_portable_launch_spec,
    resolve_wan21_tier_spec,
    start_local_comfyui,
    validate_wan21_workflow,
    verify_wan21_execution_record,
)
from muse.video_plate_renderer import (  # noqa: F401
    _pick_cjk_font,
    _render_scene_plate,
    _wrap_text,
)
from muse.video_review_crypto import (  # noqa: F401
    HUMAN_REVIEW_CHECKLIST_ITEMS,
    HUMAN_REVIEW_CONFIRMATION_PHRASE,
    HUMAN_REVIEW_DECISIONS,
    HUMAN_REVIEW_FINGERPRINT_ENV,
    HUMAN_REVIEW_HEADER_NAME,
    HUMAN_REVIEW_HMAC_ALGORITHM,
    HUMAN_REVIEW_HMAC_DOMAIN,
    HUMAN_REVIEW_PASSPHRASE_MIN_LEN,
    HUMAN_REVIEW_SCRYPT_DKLEN,
    HUMAN_REVIEW_SCRYPT_MAXMEM,
    HUMAN_REVIEW_SCRYPT_MIN_N,
    HUMAN_REVIEW_SCRYPT_N,
    HUMAN_REVIEW_SCRYPT_P,
    HUMAN_REVIEW_SCRYPT_R,
    _HEX64_RE,
    _canonical_human_review_mac_payload,
    _derive_human_review_hmac_key,
    _load_passphrase_record,
    _validate_scrypt_params,
    approve_human_review_interactive,
    build_human_review_cli_command,
    build_human_review_package,
    compute_human_review_hmac,
    default_human_review_passphrase_path,
    get_passphrase_file_fingerprint,
    hash_human_review_passphrase,
    save_human_review_passphrase_hash,
    set_human_review_passphrase_interactive,
    submit_human_review,
    verify_human_review_binding,
    verify_human_review_passphrase,
    verify_publish_authorization_interactive,
)
from muse.video_tts_local import (  # noqa: F401
    _measure_wav_duration,
    _resolve_cantonese_tts_paths,
    _resolve_mandarin_piper_paths,
    _synthesize_mandarin_segments_with_piper,
    enrich_cantonese_narration_segments,
)
from muse.one_click_video_cli import run_one_click_video_cli
from muse.one_click_video_qa import (
    build_default_scenes,
    bundle_verified_product_for_workflow_c,
    classify_qa_failure,
)

PLATFORM_PROFILES: dict[str, dict[str, Any]] = {
    "douyin": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "抖音 / 竖屏短视频"},
    "xiaohongshu": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "小红书 / 竖屏短视频"},
    "youtube_shorts": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "YouTube Shorts"},
    "bilibili": {"aspect_ratio": "16:9", "width": 1920, "height": 1080, "fps": 24, "label": "Bilibili / 横屏视频"},
    "youtube": {"aspect_ratio": "16:9", "width": 1920, "height": 1080, "fps": 24, "label": "YouTube / 横屏视频"},
}

STEPS = (
    "plan_script",
    "synthesize_narration",
    "compose_video",
    "quality_gate",
    "package_product",
    "record_experience",
)

SHOT_SOURCES = ("pil", "comfyui", "wan21", "hybrid_hook", "auto")

from muse.one_click_video_helpers import (  # noqa: E402
    DEFAULT_COMFYUI_ROCM_SAFE_FLAGS,
    _ENCODER_PROBE_CACHE,
    _format_srt_timestamp,
    _read_state,
    _result,
    _run_ffmpeg,
    _sha256_file,
    _write_state,
    build_srt_from_segments,
    build_srt_with_rust,
    compute_storyboard_timing_with_rust,
    select_one_click_video_encoder,
)


def diagnose_video_environment(
    workspace: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run a read-only readiness check for the local Muse one-click video pipeline."""
    from muse.one_click_video_planning import diagnose_video_environment_impl

    return diagnose_video_environment_impl(
        workspace,
        comfyui_endpoint=comfyui_endpoint,
        tts_packages_dir=tts_packages_dir,
        tts_model_dir=tts_model_dir,
        discover_media_tools_fn=discover_media_tools,
        resolve_cantonese_tts_paths_fn=_resolve_cantonese_tts_paths,
        preflight_cantonese_tts_fn=preflight_cantonese_tts_runtime,
        resolve_mandarin_piper_paths_fn=_resolve_mandarin_piper_paths,
        probe_comfyui_fn=probe_comfyui_shot_source,
    )


def build_one_click_video_handlers(
    workspace: Path,
    *,
    products_dir: Path | None = None,
    tts_packages_dir: Path | None = None,
    tts_model_dir: Path | None = None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None = None,
    wan21_duration_seconds: float = 1.5,
    wan21_steps: int = 10,
    wan21_tier: str | None = None,
    bgm_path: str | Path | None = None,
    transition_seconds: float = 0.35,
    camera_easing: str = "auto",
    color_grade: str | None = "obsidian_gold",
    burn_ass_subtitles: bool = False,
    max_scene_workers: int | None = None,
    enable_cache: bool = True,
    cache_dir: str | Path | None = None,
    video_encoder: str = "auto",
    transition_style: str = "auto",
    bgm_style: str = "classic",
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Build MuseCommander step handlers for the One-Click Video pipeline."""
    from muse.video_scene_cache import ContentHashVideoCache

    if shot_source not in SHOT_SOURCES:
        raise ValueError(f"unsupported shot_source: {shot_source!r} (expected one of {SHOT_SOURCES})")
    resolved_wan21_tier_spec = resolve_wan21_tier_spec(wan21_tier) if wan21_tier is not None else None
    resolved_wan21_tier_name = str(resolved_wan21_tier_spec["tier"]) if resolved_wan21_tier_spec is not None else None
    effective_wan21_duration = (
        max(1.0, min(5.0, round(float(resolved_wan21_tier_spec["num_frames"]) / float(resolved_wan21_tier_spec["fps"]), 4)))
        if resolved_wan21_tier_spec is not None
        else wan21_duration_seconds
    )
    effective_wan21_steps = int(resolved_wan21_tier_spec["steps"]) if resolved_wan21_tier_spec is not None else wan21_steps
    effective_wan21_timeout = int(resolved_wan21_tier_spec["timeout_seconds"]) if resolved_wan21_tier_spec is not None else 480
    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    out_products = Path(products_dir).resolve() if products_dir is not None else (data_dir / "products")
    resolved_cache_dir = Path(cache_dir).resolve() if cache_dir is not None else (data_dir / "video_cache")
    video_cache = ContentHashVideoCache(resolved_cache_dir, enabled=bool(enable_cache))
    pkg_dir, mdl_dir = _resolve_cantonese_tts_paths(ws, tts_packages_dir, tts_model_dir)
    synth_fn = narration_synthesizer or synthesize_cantonese_segment_payload_with_runtime
    pipeline_started_at = time.monotonic()
    progress_lock = threading.Lock()

    def _emit_progress(
        stage: str,
        percent: int | float,
        message: str,
        *,
        cache_hit: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> None:
        if progress_callback is None:
            return
        event: dict[str, Any] = {
            "stage": str(stage),
            "percent": int(max(0, min(100, round(float(percent))))),
            "message": str(message),
            "elapsed_seconds": round(max(0.0, time.monotonic() - pipeline_started_at), 3),
            "cache_hit": bool(cache_hit),
        }
        if extra:
            event.update(extra)
        with progress_lock:
            try:
                progress_callback(event)
            except Exception as exc:
                record_suppressed_error("one_click_video.progress_callback", exc)

    def run_dir(ctx: dict[str, Any]) -> Path:
        return data_dir / "one_click_video" / str(ctx["payload"]["plan_id"])

    def plan_script(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_planning import run_plan_script_stage

        return run_plan_script_stage(
            ctx,
            run_dir=run_dir(ctx),
            platform_profiles=PLATFORM_PROFILES,
            build_default_scenes_fn=build_default_scenes,
            validate_storyboard_fn=validate_storyboard,
            write_state_fn=_write_state,
            emit_progress_fn=_emit_progress,
            result_fn=_result,
        )

    def synthesize_narration(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_planning import run_synthesize_narration_stage

        return run_synthesize_narration_stage(
            ctx,
            run_dir=run_dir(ctx),
            workspace=ws,
            pkg_dir=pkg_dir,
            mdl_dir=mdl_dir,
            video_cache=video_cache,
            max_scene_workers=max_scene_workers,
            narration_synthesizer=narration_synthesizer,
            synth_fn=synth_fn,
            model_repo=MODEL_REPO,
            model_revision=MODEL_REVISION,
            model_license=MODEL_LICENSE,
            read_state_fn=_read_state,
            write_state_fn=_write_state,
            emit_progress_fn=_emit_progress,
            result_fn=_result,
            resolve_mandarin_piper_paths_fn=_resolve_mandarin_piper_paths,
            synthesize_mandarin_segments_fn=_synthesize_mandarin_segments_with_piper,
            preflight_cantonese_tts_fn=preflight_cantonese_tts_runtime,
            measure_wav_duration_fn=_measure_wav_duration,
            enrich_cantonese_narration_fn=enrich_cantonese_narration_segments,
            compute_storyboard_timing_fn=compute_storyboard_timing_with_rust,
            build_srt_fn=build_srt_with_rust,
            sha256_file_fn=_sha256_file,
        )

    def compose_video(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_compose import run_compose_video_stage

        return run_compose_video_stage(
            ctx,
            run_dir=run_dir,
            ws=ws,
            data_dir=data_dir,
            video_cache=video_cache,
            shot_source=shot_source,
            comfyui_endpoint=comfyui_endpoint,
            comfyui_shot_renderer=comfyui_shot_renderer,
            wan21_video_renderer=wan21_video_renderer,
            effective_wan21_duration=effective_wan21_duration,
            effective_wan21_steps=effective_wan21_steps,
            effective_wan21_timeout=effective_wan21_timeout,
            resolved_wan21_tier_name=resolved_wan21_tier_name,
            bgm_path=bgm_path,
            transition_seconds=transition_seconds,
            camera_easing=camera_easing,
            color_grade=color_grade,
            burn_ass_subtitles=burn_ass_subtitles,
            max_scene_workers=max_scene_workers,
            video_encoder=video_encoder,
            transition_style=transition_style,
            bgm_style=bgm_style,
            SHOT_SOURCES=SHOT_SOURCES,
            _emit_progress=_emit_progress,
            _read_state=_read_state,
            _write_state=_write_state,
            _result=_result,
            discover_media_tools=discover_media_tools,
            _render_scene_plate=_render_scene_plate,
            _render_scene_via_comfyui=_render_scene_via_comfyui,
            _run_ffmpeg=_run_ffmpeg,
            _sha256_file=_sha256_file,
            select_one_click_video_encoder=select_one_click_video_encoder,
        )

    def quality_gate(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_packaging import run_quality_gate_stage
        return run_quality_gate_stage(
            ctx,
            run_dir_fn=run_dir,
            discover_media_tools_fn=discover_media_tools,
        )

    def package_product(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_packaging import run_package_product_stage
        return run_package_product_stage(
            ctx,
            run_dir_fn=run_dir,
            out_products=out_products,
            emit_progress_fn=_emit_progress,
            discover_media_tools_fn=discover_media_tools,
        )

    def record_experience(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.one_click_video_packaging import run_record_experience_stage
        return run_record_experience_stage(
            ctx,
            run_dir_fn=run_dir,
            data_dir=data_dir,
            emit_progress_fn=_emit_progress,
        )
    return {
        "video_p0.plan_script": plan_script,
        "video_p0.synthesize_narration": synthesize_narration,
        "video_p0.compose_video": compose_video,
        "video_p0.quality_gate": quality_gate,
        "video_p0.package_product": package_product,
        "video_p0.record_experience": record_experience,
    }


def run_one_click_video_via_commander(
    workspace: str | Path,
    *,
    topic: str,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
    scenes: Sequence[dict[str, Any]] | None = None,
    commander_root: str | Path | None = None,
    products_dir: str | Path | None = None,
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None = None,
    wan21_duration_seconds: float = 1.5,
    wan21_steps: int = 10,
    wan21_tier: str | None = None,
    bgm_path: str | Path | None = None,
    transition_seconds: float = 0.35,
    camera_easing: str = "auto",
    color_grade: str | None = "obsidian_gold",
    burn_ass_subtitles: bool = False,
    max_scene_workers: int | None = None,
    enable_cache: bool = True,
    cache_dir: str | Path | None = None,
    video_encoder: str = "auto",
    subtitle_style: str = "karaoke",
    transition_style: str = "auto",
    bgm_style: str = "classic",
    title_card: str | None = None,
    outro_card: str | None = None,
    allow_studio_guide_fallback: bool = False,
    approved_by: str = "user:local-operator",
    plan_id: str | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute the complete One-Click Video DAG through MuseCommander."""
    from muse.one_click_video_commander import execute_one_click_video_via_commander

    return execute_one_click_video_via_commander(
        workspace,
        topic=topic,
        platform=platform,
        language=language,
        template_id=template_id,
        scenes=scenes,
        commander_root=commander_root,
        products_dir=products_dir,
        tts_packages_dir=tts_packages_dir,
        tts_model_dir=tts_model_dir,
        narration_synthesizer=narration_synthesizer,
        shot_source=shot_source,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_shot_renderer=comfyui_shot_renderer,
        wan21_video_renderer=wan21_video_renderer,
        wan21_duration_seconds=wan21_duration_seconds,
        wan21_steps=wan21_steps,
        wan21_tier=wan21_tier,
        bgm_path=bgm_path,
        transition_seconds=transition_seconds,
        camera_easing=camera_easing,
        color_grade=color_grade,
        burn_ass_subtitles=burn_ass_subtitles,
        max_scene_workers=max_scene_workers,
        enable_cache=enable_cache,
        cache_dir=cache_dir,
        video_encoder=video_encoder,
        subtitle_style=subtitle_style,
        transition_style=transition_style,
        bgm_style=bgm_style,
        title_card=title_card,
        outro_card=outro_card,
        allow_studio_guide_fallback=allow_studio_guide_fallback,
        approved_by=approved_by,
        plan_id=plan_id,
        progress_callback=progress_callback,
        build_handlers_fn=build_one_click_video_handlers,
        commander_cls=MuseCommander,
        read_state_fn=_read_state,
    )




def rework_video_stage_via_commander(
    workspace: str | Path,
    plan_id: str,
    *,
    failure_stage: str,
    scene_ids: Sequence[str] | None = None,
    rework_handler: Callable[[dict[str, Any]], dict[str, Any]],
    max_rework_attempts: int = 1,
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Re-run ONLY the failed video stage through MuseCommander while reusing verified upstream artifacts."""
    from muse.one_click_video_rework import rework_video_stage_via_commander as _impl
    return _impl(
        workspace,
        plan_id,
        failure_stage=failure_stage,
        scene_ids=scene_ids,
        rework_handler=rework_handler,
        max_rework_attempts=max_rework_attempts,
        commander_root=commander_root,
    )


def main(argv: Sequence[str] | None = None) -> int:
    return run_one_click_video_cli(argv, api_mod=sys.modules[__name__])


def rework_single_shot_via_commander(
    workspace: str | Path,
    plan_id: str,
    *,
    scene_id: str,
    revision_reason: str,
    revision_prompt: str | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_num_frames: int = 1,
    approved_by: str = "user:local-operator",
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Non-destructive single-shot selective rework scheduled strictly through MuseCommander."""
    from muse.one_click_video_rework import rework_single_shot_via_commander as _impl
    return _impl(
        workspace,
        plan_id,
        scene_id=scene_id,
        revision_reason=revision_reason,
        revision_prompt=revision_prompt,
        shot_source=shot_source,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_shot_renderer=comfyui_shot_renderer,
        wan21_num_frames=wan21_num_frames,
        approved_by=approved_by,
        commander_root=commander_root,
    )


from muse.video_generation_telemetry import (  # noqa: E402
    _bytes_to_gib,
    evaluate_wan21_generation_tier,
    read_video_generation_telemetry as _read_video_generation_telemetry_impl,
)


def read_video_generation_telemetry(
    workspace_root: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    limit: int = 20,
) -> dict[str, Any]:
    """Forward to video_generation_telemetry while preserving one_click_video monkeypatches."""
    return _read_video_generation_telemetry_impl(
        workspace_root,
        comfyui_endpoint=comfyui_endpoint,
        limit=limit,
        probe_fn=probe_comfyui_shot_source,
    )


if __name__ == "__main__":
    raise SystemExit(main())
