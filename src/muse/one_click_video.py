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
    ws = Path(workspace).resolve()
    inv = discover_media_tools()
    tools_by_id = {t.tool_id: t for t in inv.tools}
    ffmpeg_tool = tools_by_id.get("ffmpeg")
    ffprobe_tool = tools_by_id.get("ffprobe")
    pkg_dir, mdl_dir = _resolve_cantonese_tts_paths(ws, tts_packages_dir, tts_model_dir)
    try:
        tts_preflight = preflight_cantonese_tts_runtime(pkg_dir, mdl_dir)
    except Exception as exc:
        tts_preflight = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    piper_exe, piper_model = _resolve_mandarin_piper_paths(ws)
    mandarin_ready = piper_exe is not None and piper_model is not None
    comfy = probe_comfyui_shot_source(comfyui_endpoint, timeout_seconds=2.0)

    ffmpeg_ready = ffmpeg_tool is not None and ffprobe_tool is not None
    tts_ready = tts_preflight.get("status") == "ready"
    comfy_ready = bool(comfy.get("online")) and bool(comfy.get("ready_for_diffusion"))
    core_ready = ffmpeg_ready and (tts_ready or mandarin_ready)
    hints: list[str] = []
    if not ffmpeg_ready:
        hints.append("Install FFmpeg/FFprobe and ensure they are on PATH or configured in muse.media.")
    if not tts_ready:
        hints.append(
            f"Cantonese TTS runtime not ready (packages={pkg_dir}, model={mdl_dir}); "
            "set MUSE_CANTO_TTS_PACKAGES_DIR / MUSE_CANTO_TTS_MODEL_DIR or install canto-tts-nano."
        )
    if not mandarin_ready:
        hints.append(
            "Mandarin Piper TTS not ready; place zh_CN-huayan-medium.onnx (+ .onnx.json) in Piper models dir "
            "or set MUSE_PIPER_EXECUTABLE / MUSE_PIPER_MODEL."
        )
    if not comfy_ready:
        hints.append(
            str(comfy.get("actionable_hint") or f"Start local ComfyUI on {comfyui_endpoint} for Wan 2.1 AI shots; shot_source='auto' will fall back to PIL.")
        )
    return {
        "core_ready": core_ready,
        "ai_video_ready": comfy_ready,
        "ffmpeg": {
            "ready": ffmpeg_ready,
            "ffmpeg": ffmpeg_tool.executable if ffmpeg_tool else None,
            "ffprobe": ffprobe_tool.executable if ffprobe_tool else None,
            "version": inv.ffmpeg_version,
            "hardware_encoders": list(inv.hardware_encoders),
        },
        "cantonese_tts": {
            "ready": tts_ready,
            "packages_dir": str(pkg_dir),
            "model_dir": str(mdl_dir),
            "preflight": tts_preflight,
        },
        "mandarin_piper_tts": {
            "ready": mandarin_ready,
            "executable": str(piper_exe) if piper_exe else None,
            "model": str(piper_model) if piper_model else None,
        },
        "comfyui": comfy,
        "hints": hints,
    }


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
        raw_payload = ctx["payload"]
        nested = (
            raw_payload.get("step_payload")
            if isinstance(raw_payload.get("step_payload"), dict)
            else (raw_payload.get("payload") if isinstance(raw_payload.get("payload"), dict) else {})
        )
        payload = {**raw_payload, **nested}
        topic = str(payload.get("topic") or payload.get("goal") or "").strip()
        template_id = str(payload.get("template_id") or "").strip().lower() or None
        platform = str(payload.get("platform", "douyin")).strip().lower()
        language = str(payload.get("language", "zh-HK")).strip()
        template_spec = None
        if template_id:
            from muse.video_production_templates import get_video_production_template
            template_spec = get_video_production_template(template_id)
            if not payload.get("platform"):
                platform = str(template_spec.get("platform_default") or platform)
        profile = dict(PLATFORM_PROFILES.get(platform, PLATFORM_PROFILES["douyin"]))
        if template_spec is not None:
            profile["width"] = int(template_spec["width"])
            profile["height"] = int(template_spec["height"])
            profile["fps"] = int(template_spec["fps"])
            profile["aspect_ratio"] = str(template_spec["aspect_ratio"])
        explicit_scenes = payload.get("scenes")
        if explicit_scenes:
            scenes = explicit_scenes
            director_provenance: dict[str, Any] = {
                "source": "user_supplied_scenes",
                "reason": "explicit_scenes_provided",
                "scene_count": len(scenes),
            }
        elif bool(payload.get("use_llm_director", True)):
            from muse.video_script_director import plan_dynamic_scenes

            scenes, director_provenance = plan_dynamic_scenes(
                topic,
                platform=platform,
                language=language,
                template_id=template_id,
                fallback_builder=build_default_scenes,
            )
        else:
            scenes = build_default_scenes(
                topic, platform=platform, language=language, template_id=template_id
            )
            director_provenance = {
                "source": "deterministic_template_fallback",
                "reason": "llm_director_disabled",
                "scene_count": len(scenes),
            }

        storyboard_raw = {
            "schema_version": 1,
            "title": topic[:160],
            "aspect_ratio": profile["aspect_ratio"],
            "fps": profile["fps"],
            "style": f"Muse editorial {profile['label']} ({language})",
            "negative_prompt": "blurry, corrupted frames, clipped audio, watermark",
            "scenes": [
                {
                    "id": sc["id"],
                    "prompt": sc["visual_prompt"],
                    "duration_seconds": 5.0,
                    "camera": "subtle slow zoom-in",
                    "depends_on": [],
                }
                for sc in scenes
            ],
        }
        validated = validate_storyboard(storyboard_raw)
        state = {
            "topic": topic,
            "template_id": template_id,
            "template_spec": template_spec,
            "platform": platform,
            "profile": profile,
            "language": language,
            "scenes": scenes,
            "director_provenance": director_provenance,
            "storyboard": validated,
        }
        path = _write_state(run_dir(ctx), "plan_script", state)
        _emit_progress(
            "plan_script",
            10,
            f"脚本与分镜规划完成（共 {len(scenes)} 幕）",
            cache_hit=False,
        )
        return _result(state, role="researcher", checks=["storyboard_validated", "script_segmented"], files=[path])

    def synthesize_narration(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        scenes = plan_state["scenes"]
        audio_dir = run_dir(ctx) / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        narration_wav = audio_dir / "narration.wav"
        segment_payload = [
            {"text": str(sc["narration"]).strip(), "pause_after_ms": 240}
            for sc in scenes
        ]
        texts = [item["text"] for item in segment_payload]
        lang_key = str(plan_state.get("language") or "zh-HK").strip().lower()
        use_mandarin_piper = narration_synthesizer is None and lang_key.startswith(("zh-cn", "zh_cn", "cmn", "mandarin"))

        if use_mandarin_piper:
            piper_exe, piper_model = _resolve_mandarin_piper_paths(ws)
            if piper_exe is None or piper_model is None:
                raise RuntimeError(
                    f"local Mandarin Piper TTS is not ready (executable={piper_exe}, model={piper_model})"
                )
            synth_result = _synthesize_mandarin_segments_with_piper(
                segment_payload,
                narration_wav,
                executable=piper_exe,
                model_path=piper_model,
                cache=video_cache,
                max_workers=max_scene_workers,
            )
        else:
            from muse.video_scene_cache import build_narration_cache_key, file_stat_fingerprint

            canto_cache_hit = False
            canto_cache_key = ""
            if narration_synthesizer is None:
                canto_cache_key = build_narration_cache_key(
                    engine="canto-tts-onnx-segmented",
                    model_fingerprint=f"{MODEL_REPO}:{MODEL_REVISION}:{file_stat_fingerprint(mdl_dir)}",
                    language=lang_key,
                    segment_payload=segment_payload,
                    quality="duration_filter",
                )
                cached_meta = video_cache.get(
                    "tts_segments",
                    canto_cache_key,
                    narration_wav,
                    primary_ext=".wav",
                )
                if cached_meta is not None and narration_wav.is_file() and narration_wav.stat().st_size >= 44:
                    canto_cache_hit = True
                    synth_result = {
                        "engine": str(cached_meta.get("engine", "canto-tts-onnx-segmented")),
                        "model_repo": str(cached_meta.get("model_repo", MODEL_REPO)),
                        "model_revision": str(cached_meta.get("model_revision", MODEL_REVISION)),
                        "license": str(cached_meta.get("license", MODEL_LICENSE)),
                        "segments": cached_meta.get("segments"),
                        "cache_stats": {"enabled": video_cache.enabled, "hits": 1, "misses": 0},
                    }
            if not canto_cache_hit:
                if narration_synthesizer is None:
                    preflight = preflight_cantonese_tts_runtime(pkg_dir, mdl_dir)
                    if preflight.get("status") != "ready":
                        raise RuntimeError(f"local Cantonese TTS runtime is not ready: {preflight}")

                synth_result = synth_fn(
                    segment_payload,
                    narration_wav,
                    model_dir=mdl_dir,
                    packages_dir=pkg_dir,
                    quality="duration_filter",
                )
                if narration_synthesizer is None and canto_cache_key and narration_wav.is_file() and narration_wav.stat().st_size >= 44:
                    video_cache.put(
                        "tts_segments",
                        canto_cache_key,
                        narration_wav,
                        primary_ext=".wav",
                        metadata={
                            "engine": str((synth_result or {}).get("engine", "canto-tts-onnx-segmented")),
                            "model_repo": str((synth_result or {}).get("model_repo", MODEL_REPO)),
                            "model_revision": str((synth_result or {}).get("model_revision", MODEL_REVISION)),
                            "license": str((synth_result or {}).get("license", MODEL_LICENSE)),
                            "segments": (synth_result or {}).get("segments"),
                        },
                    )
                if isinstance(synth_result, dict) and "cache_stats" not in synth_result:
                    synth_result = {
                        **synth_result,
                        "cache_stats": {"enabled": video_cache.enabled, "hits": 0, "misses": 1},
                    }
        if not narration_wav.is_file() or narration_wav.stat().st_size < 44:
            raise RuntimeError("narration WAV was not generated")

        total_duration = _measure_wav_duration(narration_wav)
        raw_segments = synth_result.get("segments") if isinstance(synth_result, dict) else None
        timed_segments: list[dict[str, Any]] = []
        cursor = 0.0
        if isinstance(raw_segments, list) and len(raw_segments) == len(scenes):
            for idx, (sc, seg) in enumerate(zip(scenes, raw_segments)):
                dur = float(seg.get("duration_seconds") or (total_duration / len(scenes)))
                start_s = float(seg.get("start_seconds", cursor))
                end_s = float(seg.get("end_seconds", start_s + dur))
                if end_s <= start_s:
                    end_s = start_s + max(1.0, dur)
                timed_segments.append({
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": sc["narration"],
                    "start_seconds": round(start_s, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(end_s - start_s, 3),
                })
                cursor = end_s
        else:
            # Proportional fallback based on actual character count and measured total WAV duration
            char_counts = [max(1, len(t)) for t in texts]
            total_chars = sum(char_counts)
            for sc, count in zip(scenes, char_counts):
                dur = total_duration * (count / total_chars)
                end_s = min(total_duration, cursor + dur)
                timed_segments.append({
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": sc["narration"],
                    "start_seconds": round(cursor, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(max(0.5, end_s - cursor), 3),
                })
                cursor = end_s

        timed_segments, cantonese_prosody_meta = enrich_cantonese_narration_segments(
            scenes,
            timed_segments,
        )
        profile_fps = int((plan_state.get("profile") or {}).get("fps", 24))
        rust_timing = compute_storyboard_timing_with_rust(timed_segments, fps=profile_fps)
        shots_by_id = {str(s["scene_id"]): s for s in rust_timing.get("shots", [])}
        for seg in timed_segments:
            shot = shots_by_id.get(str(seg["scene_id"]))
            if shot:
                seg["frame_count"] = int(shot["frame_count"])
                seg["start_ms"] = int(shot["start_ms"])
                seg["end_ms"] = int(shot["end_ms"])

        srt_text, rust_srt_meta = build_srt_with_rust(timed_segments)
        srt_path = run_dir(ctx) / "subtitles.srt"
        srt_path.write_text(srt_text, encoding="utf-8")

        ass_path = run_dir(ctx) / "subtitles.ass"
        ass_available = False
        ass_fallback_reason: str | None = None
        energy_pacing: dict[str, Any] = {"status": "skipped", "windows": []}
        try:
            from muse.video_hyperfusion_engine import (
                build_cinematic_ass_subtitles,
                compute_energy_keep_windows,
            )

            profile_cfg = plan_state.get("profile") or {}
            ass_text = build_cinematic_ass_subtitles(
                timed_segments,
                width=int(profile_cfg.get("width", 1080)),
                height=int(profile_cfg.get("height", 1920)),
                karaoke=True,
            )
            ass_path.write_text(ass_text, encoding="utf-8")
            ass_available = True
            try:
                energy_pacing = compute_energy_keep_windows(narration_wav)
            except Exception as exc:
                energy_pacing = {"status": "fallback", "reason": f"{type(exc).__name__}: {exc}", "windows": []}
        except Exception as exc:
            ass_fallback_reason = f"{type(exc).__name__}: {exc}"

        audio_sha = _sha256_file(narration_wav)
        state = {
            "narration_wav": str(narration_wav),
            "subtitles_srt": str(srt_path),
            "subtitles_ass": str(ass_path) if ass_available else None,
            "ass_fallback_reason": ass_fallback_reason,
            "total_duration_seconds": round(total_duration, 3),
            "total_frames": int(rust_timing.get("total_frames", 0)),
            "segments": timed_segments,
            "energy_pacing_analysis": energy_pacing,
            "rust_skill_provenance": {
                "storyboard_timing": {
                    "backend": rust_timing["backend"],
                    "skill_id": rust_timing["skill_id"],
                    "skill_version": rust_timing.get("skill_version", ""),
                    "total_frames": rust_timing.get("total_frames", 0),
                },
                "subtitle_timeline": rust_srt_meta,
            },
            "cantonese_prosody_provenance": cantonese_prosody_meta,
            "synthesis": {
                "engine": str(synth_result.get("engine", "canto-tts-onnx-segmented")),
                "model_repo": str(synth_result.get("model_repo", MODEL_REPO)),
                "model_revision": str(synth_result.get("model_revision", MODEL_REVISION)),
                "license": str(synth_result.get("license", MODEL_LICENSE)),
                "language": plan_state["language"],
                "non_commercial": False,
                "audio_sha256": audio_sha,
                "tts_worker_count": synth_result.get("tts_worker_count", 1),
                "cache_stats": synth_result.get("cache_stats") or {"enabled": video_cache.enabled, "hits": 0, "misses": 0},
            },
        }
        path = _write_state(run_dir(ctx), "synthesize_narration", state)
        tts_cache_hit = bool((state.get("synthesis", {}).get("cache_stats") or {}).get("hits", 0) > 0)
        _emit_progress(
            "synthesize_tts",
            25,
            "本地配音与时间轴字幕生成完成" + ("（命中缓存）" if tts_cache_hit else ""),
            cache_hit=tts_cache_hit,
        )
        narration_files = [path, narration_wav, srt_path] + ([ass_path] if ass_available else [])
        narration_checks = ["local_tts_synthesized", "wav_verified", "srt_time_aligned"] + (
            ["ass_karaoke_typeset"] if ass_available else ["ass_karaoke_fallback"]
        )
        return _result(
            state,
            role="media",
            checks=narration_checks,
            files=narration_files,
        )

    def compose_video(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        narration_state = _read_state(run_dir(ctx), "synthesize_narration")
        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        profile = plan_state["profile"]
        width, height, fps = int(profile["width"]), int(profile["height"]), int(profile["fps"])
        scenes = plan_state["scenes"]
        segments = narration_state["segments"]
        narration_wav = Path(narration_state["narration_wav"])
        total_duration = float(narration_state["total_duration_seconds"])

        from concurrent.futures import Future, ThreadPoolExecutor
        import time as _time
        from muse.video_compose_quality import (
            allocate_ffmpeg_threads,
            build_ambient_bgm_lavfi,
            build_hybrid_ducking_audio_filter,
            build_still_motion_vf,
            build_wan_enhance_vf,
            build_xfade_filter_complex,
            compute_bounded_scene_workers,
            compute_cpu_thread_budget,
            compute_scene_render_durations,
            pick_camera_easing,
            pick_camera_move,
            resolve_bgm_source,
        )
        from muse.video_scene_cache import (
            build_audio_mix_cache_key,
            build_scene_clip_cache_key,
            file_stat_fingerprint,
        )

        render_dir = run_dir(ctx) / "render"
        render_dir.mkdir(parents=True, exist_ok=True)
        scene_clips: list[Path] = []
        scene_sources: list[dict[str, Any]] = []
        camera_moves: list[str] = []
        camera_easings: list[str] = []
        encode_jobs: list[dict[str, Any]] = []
        negative_prompt = str(plan_state["storyboard"].get("negative_prompt", "blurry, corrupted frames"))
        cpu_thread_budget = compute_cpu_thread_budget()
        substage_seconds: dict[str, float] = {}
        scene_cache_hits = 0
        scene_cache_misses = 0
        total_scenes = max(1, len(scenes))
        rendered_scenes_count = 0
        scene_progress_lock = threading.Lock()

        def _emit_scene_rendered(scene_idx: int, scene_id: str, hit: bool) -> None:
            nonlocal rendered_scenes_count
            with scene_progress_lock:
                rendered_scenes_count += 1
                completed = rendered_scenes_count
            pct = 25 + int(round((completed / total_scenes) * 30))
            _emit_progress(
                "render_scenes",
                min(55, pct),
                f"镜头 {completed}/{total_scenes} 渲染完成" + ("（命中缓存）" if hit else ""),
                cache_hit=hit,
                extra={"scene_index": scene_idx, "scene_id": scene_id, "total_scenes": total_scenes},
            )

        aspect_ratio = str(profile.get("aspect_ratio") or ("16:9" if width >= height else "9:16"))
        if aspect_ratio not in {"16:9", "9:16", "1:1"}:
            aspect_ratio = "16:9" if width >= height else "9:16"

        seg_base_durations = [float(seg["duration_seconds"]) for seg in segments]
        if seg_base_durations:
            # +0.08s frame-rounding safety margin on final scene (MoneyPrinterTurbo technique)
            seg_base_durations[-1] = round(seg_base_durations[-1] + 0.08, 3)

        render_durations, boundary_transitions = compute_scene_render_durations(
            seg_base_durations,
            transition_seconds=transition_seconds,
        )

        # Prepare concurrent audio mastering (depends ONLY on narration.wav + subtitles.srt, zero video dependency)
        mixed_audio = render_dir / "mixed_audio.m4a"
        bgm_duration = max(total_duration + 0.5, 2.0)
        srt_file = Path(narration_state.get("subtitles_srt", ""))
        bgm_file, bgm_source_kind = resolve_bgm_source(ws, bgm_path)
        narration_sha = str((narration_state.get("synthesis") or {}).get("audio_sha256") or "")
        if not narration_sha and narration_wav.is_file():
            narration_sha = _sha256_file(narration_wav)
        srt_sha = _sha256_file(srt_file) if srt_file.is_file() else "none"
        audio_cache_key = build_audio_mix_cache_key(
            narration_wav_sha256=narration_sha,
            srt_sha256=srt_sha,
            bgm_source_kind=bgm_source_kind,
            bgm_fingerprint=file_stat_fingerprint(bgm_file),
            bgm_duration=bgm_duration,
        )

        def _produce_mixed_audio(audio_threads: int) -> dict[str, Any]:
            t0 = _time.perf_counter()
            cached_audio = video_cache.get(
                "audio_mix",
                audio_cache_key,
                mixed_audio,
                primary_ext=".m4a",
            )
            if cached_audio is not None and mixed_audio.is_file() and mixed_audio.stat().st_size > 0:
                return {
                    "audio_mix_mode": str(cached_audio.get("audio_mix_mode", "subtitle_envelope+amix_loudnorm")),
                    "sidechain_active": bool(cached_audio.get("sidechain_active", True)),
                    "cache_hit": True,
                    "seconds": round(_time.perf_counter() - t0, 3),
                }

            local_ducking_mode = "constant_bed"
            local_sidechain = False
            local_vol_expr = "0.055"
            try:
                from muse.video_audio_mix import build_bgm_envelope_expression, parse_srt_speech_windows
                speech_windows: list[tuple[float, float]] = []
                if srt_file.is_file():
                    speech_windows = parse_srt_speech_windows(srt_file.read_text(encoding="utf-8"), bgm_duration)
                if not speech_windows:
                    speech_windows = [
                        (max(0.0, float(seg["start_seconds"])), min(bgm_duration, float(seg["end_seconds"])))
                        for seg in segments
                        if float(seg.get("end_seconds", 0.0)) > float(seg.get("start_seconds", 0.0))
                    ]
                if speech_windows:
                    local_vol_expr = build_bgm_envelope_expression(
                        speech_windows,
                        bgm_duration,
                        base_gain=0.14 if bgm_file is not None else 0.075,
                        duck_gain=0.055 if bgm_file is not None else 0.028,
                        attack_ms=80,
                        release_ms=420,
                        fade_out_seconds=min(0.8, bgm_duration * 0.25),
                    )
                    local_ducking_mode = "subtitle_envelope+amix_loudnorm"
            except Exception:
                local_vol_expr = "0.045"
                local_ducking_mode = "constant_bed_fallback"

            bgm_tone_filter = "highpass=f=80,lowpass=f=6000," if bgm_file is not None else "highpass=f=80,lowpass=f=950,"
            bgm_input_args = (
                ["-stream_loop", "-1", "-i", str(bgm_file)]
                if bgm_file is not None
                else ["-f", "lavfi", "-i", build_ambient_bgm_lavfi(bgm_duration)]
            )
            audio_filter = build_hybrid_ducking_audio_filter(
                bgm_tone_filter=bgm_tone_filter,
                bgm_vol_expr=local_vol_expr,
                enable_sidechain=True,
            )
            a_threads = str(max(1, int(audio_threads)))
            audio_proc = _run_ffmpeg([
                ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-threads", a_threads,
                "-i", str(narration_wav),
                *bgm_input_args,
                "-filter_complex", audio_filter,
                "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                str(mixed_audio),
            ])
            if audio_proc.returncode == 0 and mixed_audio.is_file():
                local_sidechain = True
            else:
                # Tier-2 graceful fallback if custom FFmpeg build lacks sidechaincompress filter
                fallback_filter = build_hybrid_ducking_audio_filter(
                    bgm_tone_filter=bgm_tone_filter,
                    bgm_vol_expr=local_vol_expr,
                    enable_sidechain=False,
                )
                audio_proc = _run_ffmpeg([
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-threads", a_threads,
                    "-i", str(narration_wav),
                    *bgm_input_args,
                    "-filter_complex", fallback_filter,
                    "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    str(mixed_audio),
                ])
                if audio_proc.returncode != 0 or not mixed_audio.is_file():
                    # Tier-3 deterministic baseline fallback: constant low BGM bed + loudnorm
                    local_ducking_mode = "constant_bed_loudnorm_fallback"
                    safe_audio_filter = build_hybrid_ducking_audio_filter(
                        bgm_tone_filter="lowpass=f=950,",
                        bgm_vol_expr="0.045",
                        enable_sidechain=False,
                    )
                    audio_proc = _run_ffmpeg([
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-threads", a_threads,
                        "-i", str(narration_wav),
                        *bgm_input_args,
                        "-filter_complex", safe_audio_filter,
                        "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                        str(mixed_audio),
                    ])
            if audio_proc.returncode != 0 or not mixed_audio.is_file():
                raise RuntimeError(f"audio mix/loudnorm failed: {audio_proc.stderr[-800:]}")
            video_cache.put(
                "audio_mix",
                audio_cache_key,
                mixed_audio,
                primary_ext=".m4a",
                metadata={
                    "audio_mix_mode": local_ducking_mode,
                    "sidechain_active": local_sidechain,
                },
            )
            return {
                "audio_mix_mode": local_ducking_mode,
                "sidechain_active": local_sidechain,
                "cache_hit": False,
                "seconds": round(_time.perf_counter() - t0, 3),
            }

        # Prepare concurrent audio overlap (launched right before xfade+ass so scene encoding uses full 50% CPU budget)
        overlap_audio = cpu_thread_budget >= 2
        audio_executor: ThreadPoolExecutor | None = None
        audio_future: Future[dict[str, Any]] | None = None
        video_thread_budget = cpu_thread_budget

        try:
            t_scenes_0 = _time.perf_counter()
            for idx, (sc, seg) in enumerate(zip(scenes, segments), start=1):
                plate_png = render_dir / f"plate_{idx:02d}.png"
                raw_wan_mp4 = render_dir / f"wan21_raw_{idx:02d}.mp4"
                scene_req = str(sc.get("shot_source") or shot_source).strip().lower()
                if scene_req not in SHOT_SOURCES:
                    scene_req = shot_source
                used_source = "pil"
                fallback_reason: str | None = None
                wan_meta: dict[str, Any] = {}
                dur = render_durations[idx - 1]
                frames = max(fps, int(math.ceil(dur * fps)))
                clip_mp4 = render_dir / f"scene_{idx:02d}.mp4"

                if scene_req == "hybrid_hook":
                    if idx == 1:
                        # Golden 3-second Hook: try Wan2.1 -> ComfyUI -> PIL fallback
                        try:
                            wan_dur = max(1.0, min(5.0, float(sc.get("wan21_duration_seconds") or effective_wan21_duration)))
                            wan_st = max(8, min(30, int(sc.get("wan21_steps") or effective_wan21_steps)))
                            wan_seed = abs(hash(f"{plan_state['topic']}:{sc['id']}:{idx}")) % (2**31 - 1)
                            if wan21_video_renderer is not None:
                                res = wan21_video_renderer(
                                    output_mp4=raw_wan_mp4,
                                    prompt=str(sc.get("visual_prompt") or sc["title"]),
                                    negative_prompt=negative_prompt,
                                    aspect_ratio=aspect_ratio,
                                    duration_seconds=wan_dur,
                                    steps=wan_st,
                                    seed=wan_seed,
                                    endpoint=comfyui_endpoint,
                                )
                                if isinstance(res, dict):
                                    wan_meta = dict(res)
                                    produced_mp4 = Path(str(res.get("output_path") or raw_wan_mp4))
                                else:
                                    produced_mp4 = Path(res)
                            else:
                                from muse.wan_video import generate_wan21_t2v

                                gen = generate_wan21_t2v(
                                    str(sc.get("visual_prompt") or sc["title"]),
                                    raw_wan_mp4,
                                    negative_prompt=negative_prompt,
                                    aspect_ratio=aspect_ratio,
                                    duration_seconds=wan_dur,
                                    steps=wan_st,
                                    seed=wan_seed,
                                    timeout_seconds=effective_wan21_timeout,
                                    max_attempts=1,
                                    endpoint=comfyui_endpoint,
                                    clip_device="default",
                                    resource_db=data_dir / "gpu-resources.sqlite3",
                                    workspace=ws,
                                    auto_unload_lmstudio=True,
                                )
                                wan_meta = dict(gen)
                                produced_mp4 = raw_wan_mp4
                            if not produced_mp4.is_file() or produced_mp4.stat().st_size == 0:
                                raise RuntimeError("wan21_video_renderer did not produce a valid MP4 file")
                            raw_wan_mp4 = produced_mp4
                            used_source = "wan21"
                        except Exception as wan_exc:
                            try:
                                _render_scene_via_comfyui(
                                    plate_png,
                                    prompt=str(sc.get("visual_prompt") or sc["title"]),
                                    negative_prompt=negative_prompt,
                                    width=width,
                                    height=height,
                                    endpoint=comfyui_endpoint,
                                    comfyui_shot_renderer=comfyui_shot_renderer,
                                    wan21_tier=resolved_wan21_tier_name,
                                )
                                used_source = "comfyui"
                                fallback_reason = f"hybrid_hook_wan21_fallback:{type(wan_exc).__name__}"
                            except Exception as comfy_exc:
                                used_source = "pil_fallback"
                                fallback_reason = (
                                    f"hybrid_hook_fallback:wan21={type(wan_exc).__name__};"
                                    f"comfyui={type(comfy_exc).__name__}"
                                )
                    else:
                        used_source = "pil"
                elif scene_req == "wan21":
                    try:
                        wan_dur = max(1.0, min(5.0, float(sc.get("wan21_duration_seconds") or effective_wan21_duration)))
                        wan_st = max(8, min(30, int(sc.get("wan21_steps") or effective_wan21_steps)))
                        wan_seed = abs(hash(f"{plan_state['topic']}:{sc['id']}:{idx}")) % (2**31 - 1)
                        if wan21_video_renderer is not None:
                            res = wan21_video_renderer(
                                output_mp4=raw_wan_mp4,
                                prompt=str(sc.get("visual_prompt") or sc["title"]),
                                negative_prompt=negative_prompt,
                                aspect_ratio=aspect_ratio,
                                duration_seconds=wan_dur,
                                steps=wan_st,
                                seed=wan_seed,
                                endpoint=comfyui_endpoint,
                            )
                            if isinstance(res, dict):
                                wan_meta = dict(res)
                                produced_mp4 = Path(str(res.get("output_path") or raw_wan_mp4))
                            else:
                                produced_mp4 = Path(res)
                        else:
                            from muse.wan_video import generate_wan21_t2v

                            gen = generate_wan21_t2v(
                                str(sc.get("visual_prompt") or sc["title"]),
                                raw_wan_mp4,
                                negative_prompt=negative_prompt,
                                aspect_ratio=aspect_ratio,
                                duration_seconds=wan_dur,
                                steps=wan_st,
                                seed=wan_seed,
                                timeout_seconds=effective_wan21_timeout,
                                max_attempts=1,
                                endpoint=comfyui_endpoint,
                                clip_device="default",
                                resource_db=data_dir / "gpu-resources.sqlite3",
                                workspace=ws,
                                auto_unload_lmstudio=True,
                            )
                            wan_meta = dict(gen)
                            produced_mp4 = raw_wan_mp4
                        if not produced_mp4.is_file() or produced_mp4.stat().st_size == 0:
                            raise RuntimeError("wan21_video_renderer did not produce a valid MP4 file")
                        raw_wan_mp4 = produced_mp4
                        used_source = "wan21"
                    except Exception as exc:
                        used_source = "pil_fallback"
                        fallback_reason = f"{type(exc).__name__}: {exc}"
                elif scene_req in {"comfyui", "auto"}:
                    try:
                        _render_scene_via_comfyui(
                            plate_png,
                            prompt=str(sc.get("visual_prompt") or sc["title"]),
                            negative_prompt=negative_prompt,
                            width=width,
                            height=height,
                            endpoint=comfyui_endpoint,
                            comfyui_shot_renderer=comfyui_shot_renderer,
                            wan21_tier=resolved_wan21_tier_name,
                        )
                        used_source = "comfyui"
                    except Exception as exc:
                        used_source = "pil_fallback"
                        fallback_reason = f"{type(exc).__name__}: {exc}"

                scene_grade = sc.get("color_grade", color_grade)
                scene_cache_hit = False
                if used_source == "wan21":
                    cam_move = "wan21_native"
                    cam_easing = "native"
                    camera_moves.append(cam_move)
                    camera_easings.append(cam_easing)
                    raw_wan_sha = _sha256_file(raw_wan_mp4)
                    scene_cache_key = build_scene_clip_cache_key(
                        source_kind="wan21",
                        width=width,
                        height=height,
                        fps=fps,
                        duration_seconds=dur,
                        frames=frames,
                        camera_move=cam_move,
                        camera_easing=cam_easing,
                        color_grade=scene_grade,
                        compact_for_ass=bool(burn_ass_subtitles),
                        visual_payload={"raw_wan_sha256": raw_wan_sha},
                    )
                    cached_scene = video_cache.get(
                        "scene_clips",
                        scene_cache_key,
                        clip_mp4,
                        primary_ext=".mp4",
                    )
                    if cached_scene is not None and clip_mp4.is_file() and clip_mp4.stat().st_size > 0:
                        scene_cache_hit = True
                        scene_cache_hits += 1
                    else:
                        scene_cache_misses += 1
                        vf = build_wan_enhance_vf(width, height, fps, color_grade=scene_grade)
                        encode_jobs.append({
                            "idx": idx,
                            "scene_id": sc["id"],
                            "source_kind": "wan21",
                            "vf": vf,
                            "clip_mp4": clip_mp4,
                            "plate_png": plate_png,
                            "raw_wan_mp4": raw_wan_mp4,
                            "dur": dur,
                            "cache_key": scene_cache_key,
                            "render_plate_kwargs": None,
                        })
                else:
                    cam_move = pick_camera_move(idx, sc.get("camera_move"))
                    cam_easing = pick_camera_easing(idx, len(scenes), sc.get("camera_easing") or camera_easing)
                    camera_moves.append(cam_move)
                    camera_easings.append(cam_easing)
                    if used_source == "comfyui":
                        visual_payload: dict[str, Any] = {"comfyui_plate_sha256": _sha256_file(plate_png)}
                        render_plate_kwargs = None
                    else:
                        visual_payload = {
                            "layout_ver": "editorial_v2",
                            "topic": plan_state["topic"],
                            "scene_index": idx,
                            "total_scenes": len(scenes),
                            "scene_title": sc["title"],
                            "narration": sc["narration"],
                            "accent_hex": sc.get("accent_hex", "#D4A359"),
                            "compact_for_ass": bool(burn_ass_subtitles),
                            "scene_role": sc.get("scene_role"),
                            "highlight_keywords": list(sc.get("highlight_keywords") or []),
                        }
                        render_plate_kwargs = {
                            "width": width,
                            "height": height,
                            "scene_index": idx,
                            "total_scenes": len(scenes),
                            "topic": plan_state["topic"],
                            "scene_title": sc["title"],
                            "narration": sc["narration"],
                            "accent_hex": sc.get("accent_hex", "#D4A359"),
                            "compact_for_ass": bool(burn_ass_subtitles),
                            "scene_role": sc.get("scene_role"),
                            "highlight_keywords": list(sc.get("highlight_keywords") or []),
                        }
                    scene_cache_key = build_scene_clip_cache_key(
                        source_kind=used_source,
                        width=width,
                        height=height,
                        fps=fps,
                        duration_seconds=dur,
                        frames=frames,
                        camera_move=cam_move,
                        camera_easing=cam_easing,
                        color_grade=scene_grade,
                        compact_for_ass=bool(burn_ass_subtitles),
                        visual_payload=visual_payload,
                    )
                    cached_scene = video_cache.get(
                        "scene_clips",
                        scene_cache_key,
                        clip_mp4,
                        primary_ext=".mp4",
                        dest_companion=plate_png if render_plate_kwargs is not None else None,
                        companion_ext=".png" if render_plate_kwargs is not None else None,
                    )
                    if cached_scene is not None and clip_mp4.is_file() and clip_mp4.stat().st_size > 0:
                        scene_cache_hit = True
                        scene_cache_hits += 1
                    else:
                        scene_cache_misses += 1
                        vf = build_still_motion_vf(
                            width,
                            height,
                            fps,
                            frames,
                            cam_move,
                            easing=cam_easing,
                            color_grade=scene_grade,
                        )
                        encode_jobs.append({
                            "idx": idx,
                            "scene_id": sc["id"],
                            "source_kind": used_source,
                            "vf": vf,
                            "clip_mp4": clip_mp4,
                            "plate_png": plate_png,
                            "raw_wan_mp4": None,
                            "dur": dur,
                            "cache_key": scene_cache_key,
                            "render_plate_kwargs": render_plate_kwargs,
                        })

                src_record: dict[str, Any] = {
                    "scene_id": sc["id"],
                    "requested_source": scene_req,
                    "actual_source": used_source,
                    "fallback_reason": fallback_reason,
                    "cache_hit": scene_cache_hit,
                }
                if used_source == "wan21":
                    src_record["wan21_num_frames"] = wan_meta.get("frames")
                    src_record["prompt_id"] = wan_meta.get("prompt_id")
                    src_record["raw_mp4_sha256"] = _sha256_file(raw_wan_mp4)
                scene_sources.append(src_record)
                scene_clips.append(clip_mp4)
                if scene_cache_hit:
                    _emit_scene_rendered(idx, str(sc["id"]), True)

            # Resource-aware bounded parallel CPU scene encoding (strict <=50% CPU core ceiling)
            encoder_info = select_one_click_video_encoder(
                ffmpeg_tool.executable,
                ffprobe_tool.executable if ffprobe_tool else None,
                preference=video_encoder,
                workspace=ws,
            )
            primary_vcodec_args: list[str] = list(encoder_info["vcodec_args"])
            primary_pix_fmt: str = str(encoder_info["pix_fmt"])
            scene_worker_count = compute_bounded_scene_workers(len(encode_jobs), max_scene_workers) if encode_jobs else 0
            ffmpeg_threads_per_worker = (
                allocate_ffmpeg_threads(scene_worker_count, video_thread_budget)
                if scene_worker_count > 0
                else 0
            )

            def _encode_one(job: dict[str, Any]) -> None:
                s_idx = int(job["idx"])
                s_out: Path = job["clip_mp4"]
                s_plate: Path = job["plate_png"]
                s_wan: Path | None = job["raw_wan_mp4"]
                s_dur = float(job["dur"])
                s_vf = str(job["vf"])
                s_plate_kwargs = job["render_plate_kwargs"]
                s_threads = str(max(1, ffmpeg_threads_per_worker))

                if s_plate_kwargs is not None:
                    _render_scene_plate(s_plate, **s_plate_kwargs)

                if s_wan is not None:
                    s_cmd = [
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-threads", s_threads,
                        "-stream_loop", "-1", "-i", str(s_wan),
                        "-t", f"{s_dur:.3f}",
                        "-vf", s_vf,
                        "-an", *primary_vcodec_args,
                        "-r", str(fps), "-pix_fmt", primary_pix_fmt, "-movflags", "+faststart",
                        str(s_out),
                    ]
                else:
                    s_cmd = [
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-threads", s_threads,
                        "-i", str(s_plate),
                        "-vf", s_vf,
                        "-t", f"{s_dur:.3f}",
                        "-an", *primary_vcodec_args,
                        "-r", str(fps), "-pix_fmt", primary_pix_fmt, "-movflags", "+faststart",
                        str(s_out),
                    ]

                proc = _run_ffmpeg(s_cmd, timeout=300)
                if proc.returncode != 0 or not s_out.is_file() or s_out.stat().st_size == 0:
                    # Deterministic baseline fallback: if advanced easing/colorgrade filter fails, re-encode cleanly
                    safe_vf = (
                        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#0B1020,"
                        f"fps={fps},format=yuv420p"
                    )
                    if s_wan is not None and s_wan.is_file():
                        fb_cmd = [
                            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                            "-threads", s_threads,
                            "-stream_loop", "-1", "-i", str(s_wan),
                            "-t", f"{s_dur:.3f}",
                            "-vf", safe_vf,
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                            "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            str(s_out),
                        ]
                    else:
                        fb_cmd = [
                            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                            "-threads", s_threads,
                            "-loop", "1", "-i", str(s_plate),
                            "-t", f"{s_dur:.3f}",
                            "-vf", safe_vf,
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                            "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            str(s_out),
                        ]
                    fb_proc = _run_ffmpeg(fb_cmd, timeout=300)
                    if fb_proc.returncode != 0 or not s_out.is_file() or s_out.stat().st_size == 0:
                        raise RuntimeError(
                            f"scene {s_idx} render failed (primary: {proc.stderr[-400:]}; fallback: {fb_proc.stderr[-400:]})"
                        )
                    scene_sources[s_idx - 1]["filter_fallback"] = True
                    scene_sources[s_idx - 1]["filter_fallback_reason"] = (proc.stderr or "primary filter failed")[-200:]

                # Populate L2 content-hash scene cache atomically after verified encode
                video_cache.put(
                    "scene_clips",
                    str(job["cache_key"]),
                    s_out,
                    primary_ext=".mp4",
                    src_companion=s_plate if (s_plate_kwargs is not None and s_plate.is_file()) else None,
                    companion_ext=".png" if s_plate_kwargs is not None else None,
                    metadata={"source_kind": job["source_kind"], "duration_seconds": s_dur},
                )
                _emit_scene_rendered(s_idx, str(job.get("scene_id") or f"scene_{s_idx:02d}"), False)

            if len(encode_jobs) == 1 or scene_worker_count <= 1:
                for job in encode_jobs:
                    _encode_one(job)
            elif encode_jobs:
                with ThreadPoolExecutor(max_workers=scene_worker_count) as pool:
                    list(pool.map(_encode_one, encode_jobs))
            substage_seconds["scenes_render"] = round(_time.perf_counter() - t_scenes_0, 3)

            # Single-pass fused xfade + optional ASS karaoke burn-in (eliminates redundant full-video re-encode)
            t_xfade_0 = _time.perf_counter()
            video_only = render_dir / "video_only.mp4"
            ass_burned = False
            ass_burn_fallback_reason: str | None = None
            fused_xfade_ass = False
            ass_raw_path = narration_state.get("subtitles_ass")
            ass_file = Path(ass_raw_path) if ass_raw_path else None
            want_ass_burn = bool(
                (burn_ass_subtitles or any(s.get("actual_source") in {"comfyui", "wan21"} for s in scene_sources))
                and ass_file is not None
                and ass_file.is_file()
            )
            ass_expr: str | None = None
            if want_ass_burn and ass_file is not None:
                ass_escaped = (
                    ass_file.resolve().as_posix()
                    .replace("\\", r"\\")
                    .replace(":", r"\:")
                    .replace("'", r"\'")
                )
                ass_expr = f"ass='{ass_escaped}'"

            # Overlap audio mastering with fused xfade+ass while honoring strict <=50% CPU thread ceiling
            if overlap_audio:
                audio_executor = ThreadPoolExecutor(max_workers=1)
                audio_future = audio_executor.submit(_produce_mixed_audio, 1)

            xfade_threads = str(max(1, cpu_thread_budget - 1) if overlap_audio else cpu_thread_budget)
            transition_mode = "xfade" if len(scene_clips) > 1 else "single_fade"
            xfade_fc, xfade_out, _expected_dur = build_xfade_filter_complex(
                render_durations,
                boundary_transitions,
                fps=fps,
                ass_filter_expr=ass_expr,
            )
            xfade_cmd: list[str] = [
                ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-threads", xfade_threads,
            ]
            for clip_path in scene_clips:
                xfade_cmd.extend(["-i", str(clip_path)])
            xfade_cmd.extend([
                "-filter_complex", xfade_fc,
                "-map", xfade_out,
                "-an", *primary_vcodec_args,
                "-r", str(fps), "-pix_fmt", primary_pix_fmt, "-movflags", "+faststart",
                str(video_only),
            ])
            concat_proc = _run_ffmpeg(xfade_cmd, timeout=300)
            if concat_proc.returncode == 0 and video_only.is_file() and video_only.stat().st_size > 0:
                if ass_expr is not None:
                    ass_burned = True
                    fused_xfade_ass = True
                    transition_mode = f"{transition_mode}+ass"
            else:
                # Graceful fallback 1: retry xfade without fused ASS, then attempt separate ASS burn-in
                if ass_expr is not None:
                    ass_burn_fallback_reason = (concat_proc.stderr or "fused xfade+ass failed")[-200:]
                    xfade_fc_plain, xfade_out_plain, _ = build_xfade_filter_complex(
                        render_durations,
                        boundary_transitions,
                        fps=fps,
                    )
                    plain_cmd: list[str] = [
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-threads", xfade_threads,
                    ]
                    for clip_path in scene_clips:
                        plain_cmd.extend(["-i", str(clip_path)])
                    plain_cmd.extend([
                        "-filter_complex", xfade_fc_plain,
                        "-map", xfade_out_plain,
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(video_only),
                    ])
                    concat_proc = _run_ffmpeg(plain_cmd, timeout=300)

                if concat_proc.returncode != 0 or not video_only.is_file() or video_only.stat().st_size == 0:
                    transition_mode = "concat_fallback"
                    concat_txt = render_dir / "concat.txt"
                    concat_txt.write_text(
                        "\n".join(f"file '{c.resolve().as_posix()}'" for c in scene_clips) + "\n",
                        encoding="utf-8",
                    )
                    concat_proc = _run_ffmpeg([
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                        "-c:v", "copy", "-movflags", "+faststart", str(video_only),
                    ])
                    if concat_proc.returncode != 0 or not video_only.is_file():
                        raise RuntimeError(f"scene concat failed: {concat_proc.stderr[-800:]}")

                if ass_expr is not None and not ass_burned:
                    subbed_video = render_dir / "video_subbed.mp4"
                    ass_proc = _run_ffmpeg([
                        ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-threads", xfade_threads,
                        "-i", str(video_only),
                        "-vf", ass_expr,
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(subbed_video),
                    ])
                    if ass_proc.returncode == 0 and subbed_video.is_file() and subbed_video.stat().st_size > 0:
                        video_only = subbed_video
                        ass_burned = True
                        ass_burn_fallback_reason = None
                    else:
                        ass_burn_fallback_reason = (ass_proc.stderr or "ass burn-in failed")[-200:]
            substage_seconds["xfade_and_ass"] = round(_time.perf_counter() - t_xfade_0, 3)

            # Join concurrent audio mastering (or run now if single-core budget)
            if audio_future is not None:
                audio_meta = audio_future.result()
            else:
                audio_meta = _produce_mixed_audio(cpu_thread_budget)
            bgm_ducking_mode = str(audio_meta["audio_mix_mode"])
            sidechain_active = bool(audio_meta["sidechain_active"])
            audio_cache_hit = bool(audio_meta["cache_hit"])
            substage_seconds["audio_mix_wall"] = float(audio_meta["seconds"])
        finally:
            if audio_executor is not None:
                audio_executor.shutdown(wait=True)

        t_mux_0 = _time.perf_counter()
        final_mp4 = run_dir(ctx) / "final.mp4"
        mux_proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(video_only),
            "-i", str(mixed_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy",
            "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ])
        if mux_proc.returncode != 0 or not final_mp4.is_file() or final_mp4.stat().st_size == 0:
            raise RuntimeError(f"final MP4 mux failed: {mux_proc.stderr[-800:]}")
        substage_seconds["mux"] = round(_time.perf_counter() - t_mux_0, 3)

        from muse.video_production_templates import (
            classify_shot_provenance,
            evaluate_shot_consistency,
            summarize_video_provenance,
        )
        shot_provenance_records: list[dict[str, Any]] = []
        consistency_inputs: list[dict[str, Any]] = []
        for idx, (sc, src_info) in enumerate(zip(scenes, scene_sources), start=1):
            plate_p = render_dir / f"plate_{idx:02d}.png"
            clip_p = render_dir / f"scene_{idx:02d}.mp4"
            prov = classify_shot_provenance(
                scene_id=sc["id"],
                actual_source=str(src_info.get("actual_source") or "unknown"),
                requested_source=str(src_info.get("requested_source") or shot_source),
                prompt=str(sc.get("visual_prompt") or sc.get("title") or ""),
                source_asset_path=plate_p if plate_p.is_file() else None,
                shot_clip_path=clip_p if clip_p.is_file() else None,
                task_id=str(ctx.get("task_id") or "") or None,
                video_version=0,
                audio_version=0,
                qa_gate_status="pending",
                fallback_reason=src_info.get("fallback_reason"),
            )
            src_info["provenance_category"] = prov["provenance_category"]
            src_info["generator_name"] = prov["generator_name"]
            shot_provenance_records.append(prov)
            consistency_inputs.append({
                "scene_id": sc["id"],
                "image_path": str(plate_p) if plate_p.is_file() else None,
                "prompt": str(sc.get("visual_prompt") or sc.get("title") or ""),
                "consistency_anchors": sc.get("consistency_anchors") or {},
            })
        provenance_summary = summarize_video_provenance(shot_provenance_records)
        shot_consistency = evaluate_shot_consistency(consistency_inputs)

        state = {
            "final_mp4": str(final_mp4),
            "final_mp4_bytes": final_mp4.stat().st_size,
            "final_mp4_sha256": _sha256_file(final_mp4),
            "scene_count": len(scene_clips),
            "scene_clips": [str(c) for c in scene_clips],
            "boundary_transitions": boundary_transitions,
            "scene_worker_count": scene_worker_count,
            "encoder": encoder_info["encoder"],
            "hardware_accelerated": encoder_info["hardware_accelerated"],
            "cpu_thread_budget": cpu_thread_budget,
            "ffmpeg_threads_per_worker": ffmpeg_threads_per_worker,
            "fused_xfade_ass": fused_xfade_ass,
            "audio_overlap_parallel": overlap_audio,
            "cache_stats": {
                "enabled": video_cache.enabled,
                "tts_hit": bool((narration_state.get("synthesis", {}).get("cache_stats") or {}).get("hits", 0) > 0),
                "scene_hits": scene_cache_hits,
                "scene_misses": scene_cache_misses,
                "audio_mix_hit": audio_cache_hit,
            },
            "substage_seconds": substage_seconds,
            "camera_easing": camera_easing,
            "camera_easings": camera_easings,
            "color_grade": color_grade,
            "ass_subtitles_burned": ass_burned,
            "ass_burn_fallback_reason": ass_burn_fallback_reason,
            "width": width,
            "height": height,
            "fps": fps,
            "shot_source_requested": shot_source,
            "scene_sources": scene_sources,
            "provenance_summary": provenance_summary,
            "shot_consistency": shot_consistency,
            "audio_mix_mode": bgm_ducking_mode,
            "sidechain_ducking_active": sidechain_active,
            "bgm_source": bgm_source_kind,
            "transition_mode": transition_mode,
            "camera_moves": camera_moves,
        }
        path = _write_state(run_dir(ctx), "compose_video", state)
        _emit_progress(
            "compose_and_mix",
            80,
            "画面转场合成与混音均衡完成" + ("（混音命中缓存）" if audio_cache_hit else ""),
            cache_hit=bool(audio_cache_hit),
        )
        return _result(state, role="media", checks=["scenes_rendered", "audio_mixed_loudnorm", "mp4_muxed"], files=[path, final_mp4])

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
    approved_by: str = "user:local-operator",
    plan_id: str | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute the complete One-Click Video DAG through MuseCommander."""
    ws = Path(workspace).resolve()
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")
    resolved_plan_id = plan_id.strip() if isinstance(plan_id, str) and plan_id.strip() else ("vid-" + uuid.uuid4().hex[:12])
    plan_id = resolved_plan_id

    handlers = build_one_click_video_handlers(
        ws,
        products_dir=Path(products_dir) if products_dir is not None else None,
        tts_packages_dir=Path(tts_packages_dir) if tts_packages_dir is not None else None,
        tts_model_dir=Path(tts_model_dir) if tts_model_dir is not None else None,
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
        progress_callback=progress_callback,
    )

    step_specs = [
        {
            "key": "plan_script",
            "title": "规划选题与分镜",
            "role": "researcher",
            "objective": f"规划选题与分镜：{topic[:60]}",
            "handler": "video_p0.plan_script",
            "payload": {
                "topic": topic,
                "platform": platform,
                "language": language,
                **({"template_id": template_id} if template_id else {}),
                **({"scenes": [dict(s) for s in scenes]} if scenes is not None else {}),
            },
        },
        {
            "key": "synthesize_narration",
            "title": "本地粤语配音与时间轴字幕",
            "role": "media",
            "objective": "本地粤语/语音配音与时间轴字幕生成",
            "handler": "video_p0.synthesize_narration",
            "depends_on": ["plan_script"],
        },
        {
            "key": "compose_video",
            "title": "分镜渲染、混音均衡与合成",
            "role": "media",
            "objective": "渲染分镜素材、混音均衡与 FFmpeg 合成",
            "handler": "video_p0.compose_video",
            "depends_on": ["synthesize_narration"],
        },
        {
            "key": "quality_gate",
            "title": "自动技术质检",
            "role": "reviewer",
            "objective": "自动技术质检（ffprobe、全片解码、响度与黑帧检测）",
            "handler": "video_p0.quality_gate",
            "depends_on": ["compose_video"],
        },
        {
            "key": "package_product",
            "title": "打包 MP4 + ZIP + SHA-256 清单",
            "role": "operator",
            "objective": "生成 MP4 + 工程 ZIP + SHA-256 清单并通过校验",
            "handler": "video_p0.package_product",
            "depends_on": ["quality_gate"],
        },
        {
            "key": "record_experience",
            "title": "经验回流知识库",
            "role": "researcher",
            "objective": "将运行指标与经验回流知识库",
            "handler": "video_p0.record_experience",
            "depends_on": ["package_product"],
        },
    ]

    with MuseCommander(cmd_root) as commander:
        for name, fn in handlers.items():
            commander.register_handler(name, fn)

        plan = commander.submit_goal(topic, step_specs, plan_id=plan_id)
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=approved_by)
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=300)
        statuses = {}
        step_errors: dict[str, str] = {}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            st = row["status"] if row is not None else "unknown"
            statuses[t["key"]] = st
            if st != "succeeded" and row is not None and row.get("last_error"):
                step_errors[t["key"]] = str(row["last_error"])[:500]
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        return {
            "ok": False,
            "plan_id": plan_id,
            "failed_steps": failed,
            "errors": step_errors,
            "ticket_ids": ticket_ids,
            "statuses": statuses,
            "receipts": receipts,
        }

    run_dir = ws / "data" / "one_click_video" / plan_id
    return {
        "ok": True,
        "plan_id": plan_id,
        "ticket_ids": ticket_ids,
        "statuses": statuses,
        "receipts": receipts,
        "qa": _read_state(run_dir, "quality_gate"),
        "product": _read_state(run_dir, "package_product"),
        "experience": _read_state(run_dir, "record_experience"),
    }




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
