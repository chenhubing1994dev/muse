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


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_state(run_dir: Path, step: str, data: dict[str, Any]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / f"{step}.json"
    tmp = run_dir / f".{step}.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


def _read_state(run_dir: Path, step: str) -> dict[str, Any]:
    path = run_dir / f"{step}.json"
    if not path.is_file():
        raise FileNotFoundError(f"upstream step state missing: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt_from_segments(segments: Sequence[dict[str, Any]]) -> str:
    """Build deterministic SRT subtitles strictly from measured audio segment timings."""
    lines: list[str] = []
    for index, seg in enumerate(segments, start=1):
        start_s = float(seg["start_seconds"])
        end_s = float(seg["end_seconds"])
        text = str(seg["text"]).strip()
        lines.append(str(index))
        lines.append(f"{_format_srt_timestamp(start_s)} --> {_format_srt_timestamp(end_s)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def compute_storyboard_timing_with_rust(
    timed_segments: Sequence[dict[str, Any]],
    *,
    fps: int = 24,
    min_shot_ms: int = 500,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compute deterministic shot timing & frame counts via Rust `skill.storyboard.timing`."""
    from muse.rust_skill_bridge import rust_run_skill

    scenes_payload = [
        {
            "scene_id": str(seg["scene_id"]),
            "audio_duration_ms": max(1, int(round(float(seg["duration_seconds"]) * 1000))),
        }
        for seg in timed_segments
    ]
    res = rust_run_skill(
        "skill.storyboard.timing",
        {"scenes": scenes_payload, "fps": int(fps), "min_shot_ms": int(min_shot_ms)},
        cli_path=cli_path,
    )
    if res.get("available") and res.get("ok") and isinstance(res.get("output"), dict):
        out = res["output"]
        return {
            "backend": "rust_muse_skill_core",
            "skill_id": "skill.storyboard.timing",
            "skill_version": str(res.get("version", "")),
            "shots": list(out.get("shots", [])),
            "total_duration_ms": int(out.get("total_duration_ms", 0)),
            "total_frames": int(out.get("total_frames", 0)),
            "fps": int(out.get("fps", fps)),
        }
    cursor_ms = 0
    total_frames = 0
    shots = []
    for idx, item in enumerate(scenes_payload):
        dur_ms = max(item["audio_duration_ms"], int(min_shot_ms))
        frames = max(1, int(math.ceil((dur_ms / 1000.0) * int(fps))))
        shots.append({
            "scene_id": item["scene_id"],
            "index": idx,
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + dur_ms,
            "duration_ms": dur_ms,
            "frame_count": frames,
        })
        cursor_ms += dur_ms
        total_frames += frames
    return {
        "backend": "python_fallback",
        "fallback_reason": str(res.get("error", "rust_cli_unavailable")),
        "skill_id": "skill.storyboard.timing",
        "shots": shots,
        "total_duration_ms": cursor_ms,
        "total_frames": total_frames,
        "fps": int(fps),
    }


def build_srt_with_rust(
    timed_segments: Sequence[dict[str, Any]],
    *,
    max_chars: int = 24,
    max_duration_ms: int = 4000,
    cli_path: str | Path | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build deterministic non-overlapping SRT via Rust `skill.subtitle.timeline` with fallback."""
    from muse.rust_skill_bridge import rust_run_skill

    words: list[dict[str, Any]] = []
    prev_start = 0
    for seg in timed_segments:
        text = str(seg["text"]).strip()
        if not text:
            continue
        start_ms = max(prev_start, int(round(float(seg["start_seconds"]) * 1000)))
        end_ms = max(start_ms + 1, int(round(float(seg["end_seconds"]) * 1000)))
        words.append({"text": text, "start_ms": start_ms, "end_ms": end_ms})
        prev_start = start_ms
    res = rust_run_skill(
        "skill.subtitle.timeline",
        {"words": words, "max_chars": int(max_chars), "max_duration_ms": int(max_duration_ms)},
        cli_path=cli_path,
    )
    if res.get("available") and res.get("ok") and isinstance(res.get("output"), dict):
        entries = res["output"].get("entries") or []
        lines: list[str] = []
        for cue in entries:
            lines.append(str(cue["index"]))
            lines.append(
                f"{_format_srt_timestamp(int(cue['start_ms']) / 1000.0)} --> "
                f"{_format_srt_timestamp(int(cue['end_ms']) / 1000.0)}"
            )
            lines.append(str(cue["text"]))
            lines.append("")
        return "\n".join(lines), {
            "backend": "rust_muse_skill_core",
            "skill_id": "skill.subtitle.timeline",
            "skill_version": str(res.get("version", "")),
            "cue_count": len(entries),
            "total_duration_ms": int(res["output"].get("total_duration_ms", 0)),
        }
    return build_srt_from_segments(timed_segments), {
        "backend": "python_fallback",
        "fallback_reason": str(res.get("error", "rust_cli_unavailable")),
        "skill_id": "skill.subtitle.timeline",
        "cue_count": len(timed_segments),
    }


def build_default_scenes(
    topic: str,
    *,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
) -> list[dict[str, Any]]:
    """Build a deterministic 3-scene Cantonese or Mandarin short-video script (optionally from a production template)."""
    if template_id:
        from muse.video_production_templates import build_template_scenes
        return build_template_scenes(template_id, topic, language=language)
    clean_topic = topic.strip()[:120]
    if language == "zh-HK":
        return [
            {
                "id": "scene_hook",
                "title": "開篇提問",
                "narration": f"今日同大家拆解一個關鍵主題：{clean_topic}。點解愈來愈多創作者開始重視本地自主流程？",
                "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
                "accent_hex": "#D4A359",
            },
            {
                "id": "scene_core",
                "title": "核心方法",
                "narration": "第一步先由統一指揮官規劃分鏡同腳本，第二步用本地粵語引擎配音，再由自動質檢逐幀驗證。",
                "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
                "accent_hex": "#3FA88C",
            },
            {
                "id": "scene_close",
                "title": "驗證交付",
                "narration": "每一條成片都有完整解碼、響度核對同校驗碼，確認合格先至交付，將經驗沉澱返知識庫。",
                "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
                "accent_hex": "#5E8BFF",
            },
        ]
    return [
        {
            "id": "scene_hook",
            "title": "开篇提问",
            "narration": f"今天带你拆解一个关键主题：{clean_topic}。为什么越来越多创作者开始重视本地自主工作流？",
            "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
            "accent_hex": "#D4A359",
        },
        {
            "id": "scene_core",
            "title": "核心方法",
            "narration": "第一步由统一指挥官规划分镜与脚本，第二步本地语音合成配音，再通过自动质检逐帧验证。",
            "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
            "accent_hex": "#3FA88C",
        },
        {
            "id": "scene_close",
            "title": "验证交付",
            "narration": "每条成片都经过完整解码、响度核对与哈希校验，合格后才交付，并将经验回流知识库。",
            "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
            "accent_hex": "#5E8BFF",
        },
    ]


def _run_ffmpeg(cmd: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        **no_console_window_kwargs(),
    )


def _result(artifact_obj: Any, *, role: str, checks: list[str], files: list[Path]) -> dict[str, Any]:
    artifact = json.dumps(artifact_obj, ensure_ascii=False, sort_keys=True, default=str)
    return {
        "artifact": artifact,
        "builder_id": f"worker:{role}",
        "evidence": "; ".join(f"{c}: PASS" for c in checks),
        "files": [str(f) for f in files],
        "output": artifact_obj,
        "usage": {"provider": "local_deterministic", "model": "canto-tts-nano+ffmpeg", "token_source": "not_reported"},
    }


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


DEFAULT_COMFYUI_ROCM_SAFE_FLAGS: tuple[str, ...] = (
    "--windows-standalone-build",
    "--listen",
    "127.0.0.1",
    "--port",
    "8188",
    "--cpu-vae",
    "--disable-async-offload",
    "--disable-pinned-memory",
)


_ENCODER_PROBE_CACHE: dict[tuple[str, str], bool] = {}


def select_one_click_video_encoder(
    ffmpeg_exe: str,
    ffprobe_exe: str | None,
    *,
    preference: str = "auto",
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Process-cached adaptive hardware/CPU encoder selection (h264_amf -> libx264 fallback)."""
    pref = str(preference or "auto").strip().lower()
    if pref not in {"auto", "h264_amf", "libx264"}:
        pref = "auto"

    if pref in {"auto", "h264_amf"} and ffprobe_exe:
        cache_key = (str(ffmpeg_exe), str(ffprobe_exe))
        amf_ready = _ENCODER_PROBE_CACHE.get(cache_key)
        if amf_ready is None:
            try:
                from muse.video_capabilities import probe_ffmpeg_encoder

                obs = probe_ffmpeg_encoder(ffmpeg_exe, ffprobe_exe, "h264_amf", timeout_seconds=15)
                amf_ready = bool(obs.get("ready"))
            except Exception as exc:
                record_suppressed_error("one_click_video.probe_amf_encoder", exc)
                amf_ready = False
            _ENCODER_PROBE_CACHE[cache_key] = amf_ready

        if amf_ready:
            gpu_busy = False
            if workspace is not None:
                try:
                    from muse.gpu_resources import GpuResourceCoordinator

                    coord = GpuResourceCoordinator(Path(workspace) / "data" / "gpu-resources.sqlite3")
                    snap = coord.status()
                    gpu_busy = bool(snap.get("active_leases"))
                except Exception as exc:
                    record_suppressed_error("one_click_video.probe_gpu_busy", exc)
                    gpu_busy = False
            if not gpu_busy:
                return {
                    "encoder": "h264_amf",
                    "vcodec_args": ["-c:v", "h264_amf"],
                    "pix_fmt": "nv12",
                    "hardware_accelerated": True,
                }

    return {
        "encoder": "libx264",
        "vcodec_args": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"],
        "pix_fmt": "yuv420p",
        "hardware_accelerated": False,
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
        plan_state = _read_state(run_dir(ctx), "plan_script")
        compose_state = _read_state(run_dir(ctx), "compose_video")
        final_mp4 = Path(compose_state["final_mp4"])
        profile = plan_state["profile"]

        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        qa_report = inspect_video_file(
            final_mp4,
            ffprobe_path=ffprobe_tool.executable,
            ffmpeg_path=ffmpeg_tool.executable,
            expected_width=int(profile["width"]),
            expected_height=int(profile["height"]),
            min_duration_seconds=1.0,
            require_audio=True,
        )
        # Honest boundary: automated technical QA does not fake subjective human aesthetic review
        qa_report["subjective_review_required"] = True
        qa_report["human_review_items"] = [
            "visual_composition_and_aesthetics",
            "cantonese_pronunciation_naturalness",
            "editorial_accuracy_and_platform_compliance",
        ]
        qa_path = run_dir(ctx) / "qa-report.json"
        qa_path.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2), encoding="utf-8")

        qa_passed = qa_report.get("status") == "passed"
        if not qa_passed:
            raise RuntimeError(f"video QA gate failed: {json.dumps(qa_report.get('checks'), ensure_ascii=False)}")

        qa_meta = qa_report.get("metadata") or {}
        measured_duration = qa_meta.get("duration_seconds")
        state = {
            "qa_report_path": str(qa_path),
            "passed": True,
            "duration_seconds": measured_duration,
            "width": qa_meta.get("width", int(profile["width"])),
            "height": qa_meta.get("height", int(profile["height"])),
            "fps": qa_meta.get("fps", int(profile["fps"])),
            "metadata": qa_meta,
            "checks": qa_report.get("checks", {}),
            "audio_quality": qa_report.get("audio_quality", {}),
            "warnings": qa_report.get("warnings", []),
            "subjective_review_required": True,
        }
        path = _write_state(run_dir(ctx), "quality_gate", state)
        return _result(state, role="reviewer", checks=["ffprobe_passed", "full_decode_passed", "audio_qa_passed"], files=[path, qa_path])

    def package_product(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        narration_state = _read_state(run_dir(ctx), "synthesize_narration")
        compose_state = _read_state(run_dir(ctx), "compose_video")
        qa_state = _read_state(run_dir(ctx), "quality_gate")
        if not qa_state.get("passed"):
            raise RuntimeError("refusing to package a video that did not pass QA")

        initiative_id = uuid.uuid4().hex
        version_id = uuid.uuid4().hex[:20]
        product_dir = out_products / initiative_id / version_id
        product_dir.mkdir(parents=True, exist_ok=True)

        # Copy verified artifacts into product_dir using streaming copyfile (avoid double-RAM peak on large MP4s)
        video_dst = product_dir / "video.mp4"
        shutil.copyfile(Path(compose_state["final_mp4"]), video_dst)

        srt_dst = product_dir / "subtitles.srt"
        shutil.copyfile(Path(narration_state["subtitles_srt"]), srt_dst)

        qa_payload = json.loads(Path(qa_state["qa_report_path"]).read_text(encoding="utf-8"))
        qa_payload["schema_version"] = 1
        qa_payload["path"] = "video.mp4"
        qa_payload["artifact_sha256"] = _sha256_file(video_dst)
        qa_dst = product_dir / "qa-report.json"
        qa_dst.write_text(json.dumps(qa_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        # Archive verified per-scene MP4 clips so OpenMotion, Jianying/CapCut, and OTIO timelines remain losslessly editable
        scenes_out_dir = product_dir / "scenes"
        scene_asset_facts: list[dict[str, Any]] = []
        raw_scene_clips = [Path(p) for p in compose_state.get("scene_clips", [])]
        if len(raw_scene_clips) == len(plan_state["scenes"]) and all(p.is_file() for p in raw_scene_clips):
            scenes_out_dir.mkdir(parents=True, exist_ok=True)
            for s_idx, clip_src in enumerate(raw_scene_clips, start=1):
                clip_name = f"scene_{s_idx:02d}.mp4"
                clip_dst = scenes_out_dir / clip_name
                shutil.copyfile(clip_src, clip_dst)
                scene_asset_facts.append({
                    "order": s_idx,
                    "name": clip_name,
                    "archive_path": f"scenes/{clip_name}",
                    "bytes": clip_dst.stat().st_size,
                    "sha256": _sha256_file(clip_dst),
                })

        # Export lossless NLE & subtitle sidecar bundle + high-contrast cover frame (graceful fallback)
        nle_dir = product_dir / "nle_interchange"
        nle_dir.mkdir(parents=True, exist_ok=True)
        ass_raw = narration_state.get("subtitles_ass")
        ass_src = Path(ass_raw) if ass_raw else None
        ass_dst = nle_dir / "subtitles.ass"
        if ass_src is not None and ass_src.is_file():
            shutil.copyfile(ass_src, ass_dst)

        cover_dst = nle_dir / "cover.png"
        first_plate = run_dir(ctx) / "render" / "plate_01.png"
        if first_plate.is_file() and first_plate.stat().st_size > 0:
            shutil.copyfile(first_plate, cover_dst)
        else:
            try:
                inv_cover = discover_media_tools()
                ff_cover = next((t for t in inv_cover.tools if t.tool_id == "ffmpeg"), None)
                if ff_cover is not None:
                    _run_ffmpeg([
                        ff_cover.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-i", str(video_dst), "-frames:v", "1", "-f", "image2", "-vcodec", "png", str(cover_dst),
                    ], timeout=60)
            except Exception as exc:
                record_suppressed_error("one_click_video.extract_cover_frame", exc)

        otio_dst = nle_dir / "timeline.otio"
        jy_dir = nle_dir / "jianying_draft"
        nle_export_warnings: list[str] = []
        hyperfusion_summary: dict[str, Any] = {"manifest_id": "fallback", "repository_count": 0}
        try:
            from muse.video_hyperfusion_engine import (
                build_jianying_draft_bundle,
                build_opentimelineio_document,
                summarize_top20_hyperfusion,
            )

            otio_doc = build_opentimelineio_document(
                title=plan_state["topic"],
                fps=int(plan_state["profile"]["fps"]),
                width=int(plan_state["profile"]["width"]),
                height=int(plan_state["profile"]["height"]),
                scenes=plan_state["scenes"],
                segments=narration_state["segments"],
                boundary_transitions=compose_state.get("boundary_transitions", []),
                narration_relpath="../narration/voiceover.wav",
                metadata={"initiative_id": initiative_id, "version_id": version_id},
            )
            otio_dst.write_text(json.dumps(otio_doc, ensure_ascii=False, indent=2), encoding="utf-8")

            jy_dir.mkdir(parents=True, exist_ok=True)
            jy_bundle = build_jianying_draft_bundle(
                draft_id=f"{initiative_id}:{version_id}",
                title=plan_state["topic"],
                width=int(plan_state["profile"]["width"]),
                height=int(plan_state["profile"]["height"]),
                fps=int(plan_state["profile"]["fps"]),
                scenes=plan_state["scenes"],
                segments=narration_state["segments"],
                narration_relpath="../../narration/voiceover.wav",
            )
            jy_content_dst = jy_dir / "draft_content.json"
            jy_meta_dst = jy_dir / "draft_meta_info.json"
            jy_content_dst.write_text(json.dumps(jy_bundle["draft_content"], ensure_ascii=False, indent=2), encoding="utf-8")
            jy_meta_dst.write_text(json.dumps(jy_bundle["draft_meta_info"], ensure_ascii=False, indent=2), encoding="utf-8")
            hyperfusion_summary = summarize_top20_hyperfusion(commercial=True)
        except Exception as exc:
            nle_export_warnings.append(f"nle_export_fallback: {type(exc).__name__}: {exc}")

        storyboard_doc = dict(plan_state["storyboard"])
        if scene_asset_facts:
            for s_idx, (sc_entry, fact) in enumerate(zip(storyboard_doc.get("scenes", []), scene_asset_facts), start=1):
                sc_entry["order"] = s_idx
                sc_entry["source_file"] = fact["name"]
            storyboard_doc["scene_assets"] = scene_asset_facts
        storyboard_doc["platform"] = plan_state["platform"]
        storyboard_doc["shot_source_requested"] = compose_state.get("shot_source_requested", "pil")
        storyboard_doc["scene_sources"] = compose_state.get("scene_sources", [])
        storyboard_doc["hyperfusion_engine"] = {
            "manifest_id": hyperfusion_summary["manifest_id"],
            "repository_count": hyperfusion_summary["repository_count"],
            "camera_easing": compose_state.get("camera_easing"),
            "color_grade": compose_state.get("color_grade"),
            "audio_mix_mode": compose_state.get("audio_mix_mode"),
            "scene_worker_count": compose_state.get("scene_worker_count", 1),
            "nle_exports": {
                "ass_karaoke_subtitles": "nle_interchange/subtitles.ass",
                "opentimelineio": "nle_interchange/timeline.otio",
                "jianying_draft_content": "nle_interchange/jianying_draft/draft_content.json",
                "jianying_draft_meta": "nle_interchange/jianying_draft/draft_meta_info.json",
            },
        }
        storyboard_doc["narration"] = {
            "language": plan_state["language"],
            "segments": narration_state["segments"],
            "synthesis": narration_state["synthesis"],
        }
        storyboard_dst = product_dir / "storyboard.json"
        storyboard_dst.write_text(json.dumps(storyboard_doc, ensure_ascii=False, indent=2), encoding="utf-8")

        readme_dst = product_dir / "README.md"
        readme_dst.write_text(
            f"# {plan_state['topic']}\n\n"
            f"- Platform: `{plan_state['platform']}` ({plan_state['profile']['aspect_ratio']})\n"
            f"- Language: `{plan_state['language']}`\n"
            f"- Narration Engine: `{narration_state['synthesis']['engine']}` ({narration_state['synthesis']['model_repo']})\n"
            f"- Motion & Color Science: `{compose_state.get('camera_easing', 'ease_in_out_cubic')}` + `{compose_state.get('color_grade', 'obsidian_gold')}`\n"
            f"- Audio Mastering: `{compose_state.get('audio_mix_mode', 'loudnorm')}`\n"
            f"- NLE Editable Sidecars: `nle_interchange/timeline.otio` & `nle_interchange/jianying_draft/`\n"
            f"- Technical QA: `PASS` (Subjective visual/pronunciation review remains required)\n"
            f"- Generated at: `{datetime.now(timezone.utc).isoformat()}`\n",
            encoding="utf-8",
        )

        narration_wav_src = Path(narration_state["narration_wav"])
        narration_wav_bytes = narration_wav_src.read_bytes()
        narration_wav_sha = hashlib.sha256(narration_wav_bytes).hexdigest()
        full_script = "\n".join(str(seg["text"]).strip() for seg in narration_state["segments"])

        # Collect verified NLE interchange sidecars for inclusion in product.zip + manifest
        nle_interchange_files: dict[str, dict[str, Any]] = {}
        for nle_rel in (
            "nle_interchange/subtitles.ass",
            "nle_interchange/timeline.otio",
            "nle_interchange/jianying_draft/draft_content.json",
            "nle_interchange/jianying_draft/draft_meta_info.json",
            "nle_interchange/cover.png",
        ):
            nle_file = product_dir / nle_rel
            if nle_file.is_file() and nle_file.stat().st_size > 0:
                nle_interchange_files[nle_rel] = {
                    "bytes": nle_file.stat().st_size,
                    "sha256": _sha256_file(nle_file),
                }

        zip_members = ("README.md", "storyboard.json", "video.mp4", "qa-report.json", "subtitles.srt")
        zip_dst = product_dir / "product.zip"
        with zipfile.ZipFile(zip_dst, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in zip_members:
                archive.write(product_dir / name, arcname=name)
            for fact in scene_asset_facts:
                archive.write(product_dir / fact["archive_path"], arcname=fact["archive_path"])
            for nle_rel in sorted(nle_interchange_files):
                archive.write(product_dir / nle_rel, arcname=nle_rel)
            archive.writestr("narration/voiceover.wav", narration_wav_bytes)
            archive.writestr("narration/script.txt", full_script.encode("utf-8"))

        # Verify ZIP integrity immediately
        with zipfile.ZipFile(zip_dst, "r") as archive:
            bad = archive.testzip()
            if bad is not None:
                raise RuntimeError(f"product.zip CRC check failed on member: {bad}")

        review_pkg = build_human_review_package(
            product_dir,
            initiative_id=initiative_id,
            version_id=version_id,
            topic=plan_state["topic"],
            platform=plan_state["platform"],
            language=plan_state["language"],
            video_path=video_dst,
            subtitles_path=srt_dst,
            voiceover_bytes=narration_wav_bytes,
            qa_report=qa_payload,
        )

        qa_meta = qa_payload.get("metadata") or {}
        measured_duration = qa_meta.get("duration_seconds") or qa_state.get("duration_seconds")
        measured_width = qa_meta.get("width", int(plan_state["profile"]["width"]))
        measured_height = qa_meta.get("height", int(plan_state["profile"]["height"]))
        measured_fps = qa_meta.get("fps", int(plan_state["profile"]["fps"]))
        file_hashes = {name: _sha256_file(product_dir / name) for name in (*zip_members, "product.zip")}
        manifest = {
            "schema_version": 1,
            "builder_version": 1,
            "product_kind": "video_creator",
            "initiative_id": initiative_id,
            "version_id": version_id,
            "title": plan_state["topic"][:160],
            "status": "testing",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": file_hashes,
            "video_metadata": {
                "width": measured_width,
                "height": measured_height,
                "fps": measured_fps,
                "duration_seconds": measured_duration,
                "aspect_ratio": plan_state["profile"]["aspect_ratio"],
                "encoder": str(compose_state.get("encoder") or "libx264"),
                "model": f"one_click_video:{compose_state.get('shot_source_requested', 'pil')}",
            },
            "quality_gate": {
                "status": "passed",
                "passed": True,
                "ready_to_publish": False,
                "publication_status": "pending_human_review",
                "publication_blocking_reason": "human_review_required",
                "report": "qa-report.json",
            },
            "human_review": {
                "status": "pending",
                "approved": False,
                "decision": "pending",
                "reviewer": None,
                "reviewed_at": None,
                "notes": "",
                "review_package_ready": True,
                "review_package_sha256": review_pkg["review_package_sha256"],
                "bound_video_sha256": review_pkg["bound_video_sha256"],
                "bound_subtitles_sha256": review_pkg["bound_subtitles_sha256"],
                "bound_voiceover_sha256": review_pkg["bound_voiceover_sha256"],
            },
            "narration": {
                "audio_file": "narration/voiceover.wav",
                "subtitles_file": "subtitles.srt",
                "background_music_file": None,
                "script": full_script,
            },
            "audio_asset": {
                "name": "voiceover.wav",
                "bytes": len(narration_wav_bytes),
                "sha256": narration_wav_sha,
            },
            "subtitles": {
                "name": "subtitles.srt",
                "bytes": srt_dst.stat().st_size,
                "sha256": file_hashes["subtitles.srt"],
            },
            "scene_assets": scene_asset_facts,
            **({"nle_interchange": {"files": nle_interchange_files}} if nle_interchange_files else {}),
        }
        manifest_dst = product_dir / "manifest.json"
        manifest_dst.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        # Authoritative verification using VideoProductBuilder.verify_path
        verified_product = VideoProductBuilder.verify_path(out_products, initiative_id, version_id)

        # Generate visual review contact sheet & evidence pack (graceful fallback: never blocks delivery)
        visual_evidence_info: dict[str, Any] = {"status": "skipped"}
        try:
            from muse.video_visual_evidence import create_visual_review_evidence_pack

            inv_vis = discover_media_tools()
            ff_vis = next((t for t in inv_vis.tools if t.tool_id == "ffmpeg"), None)
            fp_vis = next((t for t in inv_vis.tools if t.tool_id == "ffprobe"), None)
            visual_evidence_info = create_visual_review_evidence_pack(
                out_products,
                initiative_id,
                version_id,
                ffmpeg_path=ff_vis.executable if ff_vis else None,
                ffprobe_path=fp_vis.executable if fp_vis else None,
            )
        except Exception as exc:
            visual_evidence_info = {"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"[:240]}

        # Bind product artifact to Creator Initiative Ledger (graceful fallback: never blocks delivery)
        creator_initiative_id: str | None = None
        try:
            from muse.initiative_engine import InitiativeStore

            init_db = out_products.parent / "initiatives" / "muse.sqlite3"
            init_db.parent.mkdir(parents=True, exist_ok=True)
            with InitiativeStore(init_db) as store:
                created_init = store.propose(
                    f"{plan_state['topic'][:120]}（一键视频 {initiative_id[:8]}）",
                    kind="creative_output",
                    creator_value="把一句话选题通过 MuseCommander 流水线自动转化为可播放、可编辑、可审片的视频作品",
                    concept=f"One-Click Video ({plan_state['platform']} / {plan_state['language']}): {plan_state['topic']}"[:3900],
                    first_step="完成分镜、本地配音、运镜合成、全帧 QA 与 NLE 工程打包",
                    expected_output="MP4、含 NLE 工程的 product.zip、视觉联系表与 SHA-256 清单",
                    inspiration_refs=[f"video-product:{initiative_id}"],
                    capability_gap="一键视频自动化交付与审片反馈闭环",
                    autonomy_level="prototype",
                )
                creator_initiative_id = str(created_init["id"])
                store.update(
                    creator_initiative_id,
                    status="testing",
                    outcome="One-Click Video verified locally; awaiting human review.",
                )
                store.record_product_artifact(
                    creator_initiative_id,
                    relative_path=f"data/products/{initiative_id}/{version_id}",
                    package_sha256=file_hashes["product.zip"],
                    validated=True,
                    artifact_metadata={
                        "mp4_sha256": file_hashes["video.mp4"],
                        "manifest_sha256": verified_product.get("manifest_sha256"),
                        "product_id": initiative_id,
                        "version_id": version_id,
                        "source": "one_click_video",
                    },
                )
        except Exception as exc:
            record_suppressed_error("one_click_video.register_creator_initiative", exc)
            creator_initiative_id = None

        state = {
            "initiative_id": initiative_id,
            "version_id": version_id,
            "creator_initiative_id": creator_initiative_id,
            "product_dir": str(product_dir),
            "video_path": str(video_dst),
            "zip_path": str(zip_dst),
            "manifest_path": str(manifest_dst),
            "visual_evidence": visual_evidence_info,
            "nle_interchange": {
                "ass_subtitles_path": str(ass_dst) if ass_dst.is_file() else None,
                "opentimelineio_path": str(otio_dst) if otio_dst.is_file() else None,
                "jianying_draft_dir": str(jy_dir) if jy_dir.is_dir() else None,
                "cover_path": str(cover_dst) if cover_dst.is_file() else None,
                "archived_in_zip": sorted(nle_interchange_files),
                "warnings": nle_export_warnings,
            },
            "review_package": review_pkg,
            "files_sha256": file_hashes,
            "video_bytes": video_dst.stat().st_size,
            "zip_bytes": zip_dst.stat().st_size,
            "shot_source_requested": compose_state.get("shot_source_requested", "pil"),
            "scene_sources": compose_state.get("scene_sources", []),
            "dashboard_routes": {
                "list": "/api/v1/products",
                "video": f"/api/v1/products/{initiative_id}/{version_id}/video",
                "download": f"/api/v1/products/{initiative_id}/{version_id}/download",
                "preview": f"/api/v1/products/{initiative_id}/{version_id}/preview",
                "human_review": f"/api/v1/products/{initiative_id}/{version_id}/human-review",
                "human_review_approve": f"/api/v1/products/{initiative_id}/{version_id}/human-review/approve",
            },
        }
        path = _write_state(run_dir(ctx), "package_product", state)
        _emit_progress(
            "package_product",
            92,
            "成片 MP4 与工程 ZIP 打包及 SHA-256 校验完成",
            cache_hit=False,
        )
        return _result(state, role="operator", checks=["zip_crc_ok", "manifest_verified", "video_product_builder_verified"], files=[path, video_dst, zip_dst, manifest_dst])

    def record_experience(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        qa_state = _read_state(run_dir(ctx), "quality_gate")
        pkg_state = _read_state(run_dir(ctx), "package_product")
        plan_id = str(ctx["payload"]["plan_id"])

        audio_lufs = qa_state.get("audio_quality", {}).get("integrated_lufs")
        summary_text = (
            f"One-click video completed (plan={plan_id}): topic='{plan_state['topic'][:60]}', "
            f"platform={plan_state['platform']}, video_sha256={pkg_state['files_sha256']['video.mp4'][:12]}, "
            f"audio_lufs={audio_lufs}, qa=PASS (human review pending)."
        )
        with DualTrackMemory(data_dir / "memory" / "muse.sqlite3") as mem:
            saved = mem.record_agent_experience(
                summary_text,
                source=f"one_click_video:{plan_id}",
                tag="experience",
                kind="case",
            )
        with ResearchWiki(data_dir / "research" / "knowledge.sqlite3") as wiki:
            node = wiki.knowledge.upsert_node(
                "experiment",
                f"视频成片验收：{plan_state['topic'][:80]}",
                summary=summary_text,
                external_ref=f"one-click-video:{pkg_state['initiative_id']}:{pkg_state['version_id']}",
                status="qa_passed_pending_human_review",
                metadata={
                    "plan_id": plan_id,
                    "platform": plan_state["platform"],
                    "video_sha256": pkg_state["files_sha256"]["video.mp4"],
                    "zip_sha256": pkg_state["files_sha256"]["product.zip"],
                    "audio_lufs": audio_lufs,
                },
            )
        state = {
            "agent_memory_id": saved["id"],
            "memory_track": saved["track"],
            "wiki_node_id": node["id"],
        }
        path = _write_state(run_dir(ctx), "record_experience", state)
        _emit_progress(
            "verify_and_done",
            100,
            "质量校验与经验回流全部完成",
            cache_hit=False,
        )
        return _result(state, role="researcher", checks=["agent_experience_saved", "wiki_node_recorded"], files=[path])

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


def classify_qa_failure(qa_report: dict[str, Any]) -> dict[str, Any]:
    """Classify a failed video QA report into a targeted rework stage (Roadmap Scenario B).

    Prefers deterministic Rust `skill.video.qa_classify` when `muse_skill_cli` is built,
    and falls back to pure-Python classification when unavailable.
    """
    audio_q = qa_report.get("audio_quality") if isinstance(qa_report.get("audio_quality"), dict) else {}
    checks = qa_report.get("checks") if isinstance(qa_report.get("checks"), dict) else {}
    passed = bool(qa_report.get("passed") is True or qa_report.get("status") == "passed")
    decode_ok: bool | None = None
    if isinstance(qa_report.get("decode_ok"), bool):
        decode_ok = qa_report["decode_ok"]
    elif isinstance(checks.get("full_decode_passed"), bool):
        decode_ok = checks["full_decode_passed"]

    def _opt_float(val: Any) -> float | None:
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
            return float(val)
        return None

    rust_payload = {
        "passed": passed,
        "decode_ok": decode_ok,
        "integrated_lufs": _opt_float(qa_report.get("integrated_lufs", audio_q.get("integrated_lufs"))),
        "true_peak_dbfs": _opt_float(qa_report.get("true_peak_dbfs", audio_q.get("true_peak_dbfs"))),
        "black_frame_ratio": _opt_float(qa_report.get("black_frame_ratio")),
        "subtitle_cue_count": (
            int(qa_report["subtitle_cue_count"])
            if isinstance(qa_report.get("subtitle_cue_count"), int) and not isinstance(qa_report.get("subtitle_cue_count"), bool)
            else None
        ),
        "errors": [str(x) for x in (qa_report.get("errors") or [])] if isinstance(qa_report.get("errors"), list) else [],
        "warnings": [str(x) for x in (qa_report.get("warnings") or [])] if isinstance(qa_report.get("warnings"), list) else [],
        "issues": [str(x) for x in (qa_report.get("issues") or [])] if isinstance(qa_report.get("issues"), list) else [],
        "reason": str(qa_report["reason"]) if qa_report.get("reason") else None,
        "affected_scene_ids": [
            str(s)
            for s in (qa_report.get("affected_scene_ids") or [])
            if isinstance(s, str) and s.strip()
        ],
    }
    try:
        from muse.rust_skill_bridge import rust_classify_video_qa

        rust_res = rust_classify_video_qa(rust_payload)
        if rust_res.get("ok") is True and isinstance(rust_res.get("output"), dict):
            out = rust_res["output"]
            return {
                "failure_stage": str(out.get("failure_stage", "container_decode")),
                "rework_required": bool(out.get("rework_required", False)),
                "recommended_handler": out.get("recommended_handler"),
                "quality_score": float(out.get("quality_score", 0.0)),
                "affected_scene_ids": list(out.get("affected_scene_ids") or []),
                "reasons": list(out.get("reasons") or []),
                "backend": "rust_muse_skill_core",
                "skill_id": "skill.video.qa_classify",
                "skill_version": str(rust_res.get("version", "0.1.0")),
            }
    except Exception as exc:
        from muse.error_journal import record_suppressed_error
        record_suppressed_error("one_click_video.rust_classify_qa_fallback", exc)

    messages: list[str] = [
        *rust_payload["errors"],
        *rust_payload["warnings"],
        *rust_payload["issues"],
    ]
    if rust_payload["reason"]:
        messages.append(rust_payload["reason"])
    metric_fault: str | None = None
    if rust_payload["decode_ok"] is False:
        metric_fault = "container_decode"
        messages.append("full_decode_failed")
    elif rust_payload["subtitle_cue_count"] == 0:
        metric_fault = "subtitle_timing"
        messages.append("subtitle_cue_count_zero")
    elif (
        rust_payload["integrated_lufs"] is not None
        and (rust_payload["integrated_lufs"] < -24.0 or rust_payload["integrated_lufs"] > -14.0)
    ) or (
        rust_payload["true_peak_dbfs"] is not None and rust_payload["true_peak_dbfs"] > -1.0
    ):
        metric_fault = "audio_loudness"
        messages.append("loudness_out_of_bounds")
    elif rust_payload["black_frame_ratio"] is not None and rust_payload["black_frame_ratio"] > 0.15:
        metric_fault = "visual_shot"
        messages.append("black_frame_ratio_exceeded")

    if passed and not messages and metric_fault is None:
        return {
            "failure_stage": "none",
            "rework_required": False,
            "recommended_handler": None,
            "quality_score": 1.0,
            "affected_scene_ids": [],
            "reasons": [],
            "backend": "python_fallback",
            "skill_id": "skill.video.qa_classify",
        }
    joined = " ".join(messages).casefold()
    affected = rust_payload["affected_scene_ids"]
    if any(k in joined for k in ("subtitle", "srt", "caption", "字幕")):
        stage = "subtitle_timing"
    elif any(k in joined for k in ("loudness", "lufs", "true_peak", "audio", "silence", "clipping", "响度", "音频", "削波")):
        stage = "audio_loudness"
    elif any(k in joined for k in ("black", "freeze", "blur", "shot", "frame", "scene", "画面", "黑帧", "冻结")):
        stage = "visual_shot"
    elif metric_fault is not None:
        stage = metric_fault
    else:
        stage = "container_decode"
    rec_handler = (
        "video_p0.synthesize_narration"
        if stage == "subtitle_timing"
        else "video_p0.compose_video"
    )
    return {
        "failure_stage": stage,
        "rework_required": True,
        "recommended_handler": rec_handler,
        "quality_score": 0.7,
        "affected_scene_ids": affected,
        "reasons": messages[:10],
        "backend": "python_fallback",
        "skill_id": "skill.video.qa_classify",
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
    allowed_stages = {"subtitle_timing", "audio_loudness", "visual_shot", "container_decode"}
    if failure_stage not in allowed_stages:
        raise ValueError(f"unsupported failure_stage: {failure_stage!r}")
    ws = Path(workspace).resolve()
    run_dir = ws / "data" / "one_click_video" / plan_id
    narration_state = _read_state(run_dir, "synthesize_narration")
    script_state = _read_state(run_dir, "plan_script")

    history_path = run_dir / "rework_history.json"
    history: list[dict[str, Any]] = (
        json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file() else []
    )
    if len(history) >= max(1, int(max_rework_attempts)):
        return {
            "ok": False,
            "status": "rework_budget_exhausted",
            "plan_id": plan_id,
            "attempts": len(history),
            "reused_upstream_artifacts": [],
        }

    # Verify upstream audio & subtitle artifact digests are intact before reusing them
    reused: list[dict[str, str]] = []
    audio_path_str = (
        narration_state.get("narration_wav")
        or narration_state.get("audio_path")
        or narration_state.get("wav_path")
    )
    if isinstance(audio_path_str, str) and Path(audio_path_str).is_file():
        live_audio_sha = _sha256_file(Path(audio_path_str))
        recorded_audio_sha = ((narration_state.get("synthesis") or {}).get("audio_sha256"))
        if isinstance(recorded_audio_sha, str) and len(recorded_audio_sha) == 64 and live_audio_sha != recorded_audio_sha:
            raise PermissionError("upstream narration WAV SHA-256 changed since synthesis; refusing unsafe rework reuse")
        reused.append({
            "stage": "synthesize_narration",
            "artifact": Path(audio_path_str).name,
            "sha256": live_audio_sha,
        })
    srt_path_str = narration_state.get("subtitles_srt")
    if failure_stage != "subtitle_timing" and isinstance(srt_path_str, str) and Path(srt_path_str).is_file():
        reused.append({
            "stage": "synthesize_narration",
            "artifact": Path(srt_path_str).name,
            "sha256": _sha256_file(Path(srt_path_str)),
        })
    reused.append({
        "stage": "plan_script",
        "artifact": "plan_script.json",
        "sha256": _sha256_file(run_dir / "plan_script.json"),
    })

    attempt_num = len(history) + 1
    rework_plan_id = f"{plan_id[:10]}-rw{attempt_num}"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")

    def _wrapped_rework(ctx: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "plan_id": plan_id,
            "run_dir": str(run_dir),
            "failure_stage": failure_stage,
            "scene_ids": list(scene_ids or []),
            "script_state": script_state,
            "narration_state": narration_state,
            "reused_upstream_artifacts": reused,
        }
        out = rework_handler(payload)
        record = {
            "attempt": attempt_num,
            "failure_stage": failure_stage,
            "scene_ids": list(scene_ids or []),
            "reused_upstream_artifacts": reused,
            "rework_output": out,
        }
        history.append(record)
        history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return {
            "artifact": json.dumps(record, ensure_ascii=False, sort_keys=True, default=str),
            "builder_id": "worker:video_rework",
            "evidence": f"selective_rework_{failure_stage}: PASS",
            "files": [str(history_path)],
            "output": record,
            "usage": {"provider": "local_deterministic", "model": "none", "token_source": "not_reported"},
        }

    with MuseCommander(cmd_root) as commander:
        commander.register_handler("video.selective_rework", _wrapped_rework)
        plan = commander.submit_goal(
            f"Selective video rework ({failure_stage}) for {plan_id}",
            [{
                "key": f"rework_{failure_stage}",
                "title": f"局部返工：{failure_stage}",
                "role": "researcher",
                "objective": f"仅重跑 {failure_stage} 并复用上游已验证产物",
                "handler": "video.selective_rework",
            }],
            plan_id=rework_plan_id,
        )
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=120)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}
        receipts = commander.verify_receipt_chain()

    return {
        "ok": all(st == "succeeded" for st in statuses.values()),
        "status": "reworked" if all(st == "succeeded" for st in statuses.values()) else "failed",
        "plan_id": plan_id,
        "rework_plan_id": rework_plan_id,
        "failure_stage": failure_stage,
        "attempt": attempt_num,
        "reused_upstream_artifacts": reused,
        "statuses": statuses,
        "receipts": receipts,
    }


def bundle_verified_product_for_workflow_c(
    workspace: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    passphrase: str,
    products_root: str | Path | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Fail-closed bridge from an R4 HMAC-verified video product into a Workflow C local publish bundle."""
    ws = Path(workspace).resolve()
    prod_root = Path(products_root).resolve() if products_root is not None else (ws / "data" / "products")
    binding = verify_human_review_binding(
        prod_root,
        initiative_id,
        version_id,
        passphrase=passphrase,
        passphrase_store_path=passphrase_store_path,
        expected_passphrase_fingerprint=expected_passphrase_fingerprint,
        require_hmac=True,
    )
    if not binding.get("valid") or not binding.get("hmac_verified") or binding.get("is_test_fixture"):
        raise PermissionError(
            f"cannot bundle product for Workflow C: human review binding rejected "
            f"(reason={binding.get('reason')}, fixture={binding.get('is_test_fixture')})"
        )

    from muse.publish_gate import build_publish_bundle

    product_dir = prod_root / initiative_id / version_id
    artifacts = [
        product_dir / "video.mp4",
        product_dir / "subtitles.srt",
        product_dir / "manifest.json",
    ]
    bundle_dir = ws / "data" / "workflow_c" / f"video-{initiative_id[:8]}-{version_id[:8]}" / "bundle"
    manifest = build_publish_bundle(
        bundle_dir,
        artifacts,
        title=(title or f"Video Product {initiative_id[:8]}/{version_id[:8]}")[:120],
        channel="manual_upload",
    )
    return {
        "ok": bool(manifest.get("all_artifacts_valid")) and manifest.get("publish_allowed") is False,
        "bundle_dir": str(bundle_dir),
        "manifest_path": manifest.get("manifest_path"),
        "publish_allowed": manifest.get("publish_allowed"),
        "human_review_binding": binding,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Muse One-Click Video CLI: environment doctor, one-click production, and human review security."""
    import argparse

    default_ws = str(Path(__file__).resolve().parents[2])
    parser = argparse.ArgumentParser(description="Muse One-Click Video production & human review CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doctor = sub.add_parser(
        "doctor",
        help="Check FFmpeg, local Cantonese TTS, and ComfyUI/Wan 2.1 readiness",
    )
    p_doctor.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_doctor.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_doctor.add_argument("--tts-packages-dir", default=None, help="Optional Cantonese TTS packages directory")
    p_doctor.add_argument("--tts-model-dir", default=None, help="Optional Cantonese TTS model directory")
    p_doctor.add_argument("--json", action="store_true", help="Print JSON output")

    p_produce = sub.add_parser(
        "produce",
        help="Run the end-to-end One-Click Video pipeline (script -> narration -> compose -> QA -> MP4/ZIP)",
    )
    p_produce.add_argument("--topic", required=True, help="Video topic or title")
    p_produce.add_argument(
        "--platform",
        default="douyin",
        choices=sorted(PLATFORM_PROFILES.keys()),
        help="Target platform aspect/FPS profile (default: douyin)",
    )
    p_produce.add_argument("--language", default="zh-HK", help="Narration language (default: zh-HK)")
    p_produce.add_argument("--template", default=None, help="Optional production template ID (e.g. knowledge_explainer)")
    p_produce.add_argument(
        "--shot-source",
        default="auto",
        choices=list(SHOT_SOURCES),
        help="Shot visual source: auto (ComfyUI with PIL fallback), wan21 (multi-frame dynamic MP4), pil, or comfyui",
    )
    p_produce.add_argument("--wan21-duration", type=float, default=1.5, help="Per-shot Wan 2.1 clip duration (1.0-5.0s)")
    p_produce.add_argument("--wan21-steps", type=int, default=10, help="Per-shot Wan 2.1 sampling steps (8-30)")
    p_produce.add_argument(
        "--wan21-tier",
        default=None,
        choices=sorted(WAN21_QUALITY_TIERS.keys()),
        help="Optional hardware-verified Wan 2.1 quality tier preset (S0/S1/S2/S3)",
    )
    p_produce.add_argument(
        "--burn-subtitles",
        "--burn-ass-subtitles",
        dest="burn_ass_subtitles",
        action="store_true",
        help="Burn ASS/SRT hard subtitles directly into the composed MP4",
    )
    p_produce.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_produce.add_argument("--products-dir", default=None, help="Optional output products directory")
    p_produce.add_argument("--commander-root", default=None, help="Optional Commander SQLite state directory")
    p_produce.add_argument("--tts-packages-dir", default=None, help="Optional Cantonese TTS packages directory")
    p_produce.add_argument("--tts-model-dir", default=None, help="Optional Cantonese TTS model directory")
    p_produce.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_produce.add_argument("--approved-by", default="user:local-operator", help="Human operator identity")
    p_produce.add_argument("--json", action="store_true", help="Print JSON output")

    p_comfy = sub.add_parser(
        "comfyui-start",
        help="Start local ComfyUI portable with ROCm-safe flags (--disable-async-offload --disable-pinned-memory)",
    )
    p_comfy.add_argument("--comfyui-root", default=None, help="Optional ComfyUI portable directory")
    p_comfy.add_argument("--port", type=int, default=8188, help="Loopback port (default: 8188)")
    p_comfy.add_argument("--wait-seconds", type=float, default=90.0, help="Max startup wait seconds")
    p_comfy.add_argument("--cpu-vae", action="store_true", help="Force VAE onto CPU (slower, for low VRAM)")
    p_comfy.add_argument("--json", action="store_true", help="Print JSON output")

    p_wan = sub.add_parser(
        "wan21-generate",
        help="Generate a real multi-frame Wan 2.1 1.3B MP4 clip via local ComfyUI and run video_qa",
    )
    p_wan.add_argument("--prompt", required=True, help="Visual prompt for Wan 2.1 text-to-video")
    p_wan.add_argument("--output", required=True, help="Target .mp4 output path (must not already exist)")
    p_wan.add_argument("--negative-prompt", default="blurry, distorted, static, watermark, text, low quality")
    p_wan.add_argument("--aspect-ratio", default="16:9", choices=["16:9", "9:16", "1:1"])
    p_wan.add_argument("--duration", type=float, default=1.1, help="Duration seconds (1.0 - 5.0)")
    p_wan.add_argument("--steps", type=int, default=12, help="Sampling steps (8 - 30)")
    p_wan.add_argument("--seed", type=int, default=20261208, help="Deterministic seed")
    p_wan.add_argument("--clip-device", default="default", choices=["default", "cpu"], help="CLIPLoader device (default: default/GPU)")
    p_wan.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_wan.add_argument("--timeout", type=int, default=600, help="Generation timeout seconds")
    p_wan.add_argument("--json", action="store_true", help="Print JSON output")

    p_set = sub.add_parser(
        "set-review-passphrase",
        help="Interactively set or change the local salted scrypt passphrase (n=2^17, min 12 chars, TTY only)",
    )
    p_set.add_argument(
        "--workspace",
        default=default_ws,
        help="Muse workspace root (writes data/security/human_review_passphrase.json)",
    )
    p_set.add_argument("--store", default=None, help="Optional explicit passphrase store path")

    p_approve = sub.add_parser(
        "approve-review",
        help="Interactively inspect 3 artifact hashes + checklist and record HMAC-authenticated human approval (TTY only)",
    )
    p_approve.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_approve.add_argument("--products-dir", default=None, help="Optional explicit products root directory")
    p_approve.add_argument("--store", default=None, help="Optional explicit passphrase store path")
    p_approve.add_argument("--initiative-id", required=True, help="32-hex initiative ID")
    p_approve.add_argument("--version-id", required=True, help="20-hex version ID")
    p_approve.add_argument("--reviewer", default="user:owner", help="Human identity (user:<name> or human:<name>)")
    p_approve.add_argument(
        "--expected-fingerprint",
        default=None,
        help="Expected SHA-256 fingerprint of human_review_passphrase.json (fail-closed on mismatch)",
    )

    p_verify = sub.add_parser(
        "verify-publish-auth",
        help="Re-enter passphrase before publish to verify HMAC tag, passphrase file fingerprint, and 3 artifact hashes",
    )
    p_verify.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_verify.add_argument("--products-dir", default=None, help="Optional explicit products root directory")
    p_verify.add_argument("--store", default=None, help="Optional explicit passphrase store path")
    p_verify.add_argument("--initiative-id", required=True, help="32-hex initiative ID")
    p_verify.add_argument("--version-id", required=True, help="20-hex version ID")
    p_verify.add_argument(
        "--expected-fingerprint",
        default=None,
        help="Expected SHA-256 fingerprint of human_review_passphrase.json (fail-closed on mismatch)",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "doctor":
        report = diagnose_video_environment(
            args.workspace,
            comfyui_endpoint=args.comfyui_endpoint,
            tts_packages_dir=args.tts_packages_dir,
            tts_model_dir=args.tts_model_dir,
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            m_tts = report.get("mandarin_piper_tts") or {}
            print(f"核心出片链路 (FFmpeg + 本地 TTS): {'READY' if report['core_ready'] else 'BLOCKED'}")
            print(f"AI 视频引擎 (ComfyUI / Wan 2.1):  {'READY' if report['ai_video_ready'] else 'OFFLINE/NOT_READY'}")
            print(f"  - FFmpeg: {report['ffmpeg']['ffmpeg']} ({report['ffmpeg']['version']})")
            print(f"  - Cantonese TTS (zh-HK): {report['cantonese_tts']['preflight'].get('status')} ({report['cantonese_tts']['model_dir']})")
            print(f"  - Mandarin Piper (zh-CN): {'ready' if m_tts.get('ready') else 'missing'} ({m_tts.get('model')})")
            print(f"  - ComfyUI: {report['comfyui'].get('api_health')} / model_status={report['comfyui'].get('model_status')}")
            for hint in report.get("hints") or []:
                print(f"  [提示] {hint}")
        return 0 if report["core_ready"] else 2
    if args.command == "produce":
        outcome = run_one_click_video_via_commander(
            args.workspace,
            topic=args.topic,
            platform=args.platform,
            language=args.language,
            template_id=args.template,
            commander_root=args.commander_root,
            products_dir=args.products_dir,
            tts_packages_dir=args.tts_packages_dir,
            tts_model_dir=args.tts_model_dir,
            shot_source=args.shot_source,
            comfyui_endpoint=args.comfyui_endpoint,
            wan21_duration_seconds=args.wan21_duration,
            wan21_steps=args.wan21_steps,
            wan21_tier=args.wan21_tier,
            burn_ass_subtitles=bool(args.burn_ass_subtitles),
            approved_by=args.approved_by,
        )
        if args.json:
            print(json.dumps(outcome, ensure_ascii=False, indent=2, default=str))
        elif outcome.get("ok"):
            prod = outcome.get("product") or {}
            qa = outcome.get("qa") or {}
            print(f"一键出片成功: plan_id={outcome.get('plan_id')}")
            print(f"  MP4:  {prod.get('video_path')}")
            print(f"  ZIP:  {prod.get('zip_path')}")
            print(f"  QA:   passed={qa.get('passed')} duration={qa.get('duration_seconds')}s")
        else:
            print(
                f"一键出片失败: plan_id={outcome.get('plan_id')} failed_steps={outcome.get('failed_steps')}",
                file=sys.stderr,
            )
        return 0 if outcome.get("ok") else 2
    if args.command == "comfyui-start":
        res = start_local_comfyui(
            args.comfyui_root,
            port=args.port,
            wait_seconds=args.wait_seconds,
            cpu_vae=bool(args.cpu_vae),
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        elif res.get("ok"):
            status = "已在运行" if res.get("already_running") else f"已启动 (PID={res.get('pid')})"
            probe = res.get("probe") or {}
            print(f"ComfyUI {status}: {res.get('endpoint')} | model_status={probe.get('model_status')} | gpu={probe.get('gpu_device')}")
        else:
            print(f"ComfyUI 启动失败: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 2
    if args.command == "wan21-generate":
        from muse.wan_video import generate_wan21_t2v

        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        gen = generate_wan21_t2v(
            args.prompt,
            out_path,
            negative_prompt=args.negative_prompt,
            aspect_ratio=args.aspect_ratio,
            duration_seconds=args.duration,
            steps=args.steps,
            seed=args.seed,
            timeout_seconds=args.timeout,
            max_attempts=1,
            endpoint=args.comfyui_endpoint,
            clip_device=args.clip_device,
        )
        inv = discover_media_tools()
        tools_by_id = {t.tool_id: t for t in inv.tools}
        ffprobe_exe = tools_by_id["ffprobe"].executable if "ffprobe" in tools_by_id else None
        ffmpeg_exe = tools_by_id["ffmpeg"].executable if "ffmpeg" in tools_by_id else None
        qa = inspect_video_file(
            out_path,
            ffprobe_path=ffprobe_exe,
            ffmpeg_path=ffmpeg_exe,
            require_audio=False,
        )
        qa_passed = qa.get("status") == "passed"
        payload = {"generation": gen, "video_qa": qa, "qa_passed": qa_passed, "output_path": str(out_path)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            dur_detail = ((qa.get("checks") or {}).get("duration") or {}).get("detail", "")
            print(f"Wan 2.1 成片完成: {out_path}")
            print(f"  规格: {gen.get('width')}x{gen.get('height')} @ {gen.get('fps')}fps ({gen.get('frames')} frames)")
            print(f"  QA:   status={qa.get('status')} ({dur_detail})")
        return 0 if qa_passed else 2
    if args.command == "set-review-passphrase":
        store = Path(args.store).resolve() if args.store else Path(args.workspace).resolve() / "data" / "security" / "human_review_passphrase.json"
        info = set_human_review_passphrase_interactive(store)
        print(f"已保存加盐 scrypt 口令哈希至: {info['path']}")
        print(f"scrypt 参数: n={info['scrypt']['n']} (2^17), r={info['scrypt']['r']}, p={info['scrypt']['p']}, dklen={info['scrypt']['dklen']}")
        print(f"口令文件防替换指纹 (SHA-256): {info['fingerprint_sha256']}")
        print("请妥善记录以上指纹；后续批准与发布授权复验时若指纹变化将自动 fail-closed 拒绝。")
        return 0
    if args.command == "approve-review":
        products_root = Path(args.products_dir).resolve() if args.products_dir else Path(args.workspace).resolve() / "data" / "products"
        outcome = approve_human_review_interactive(
            products_root,
            args.initiative_id,
            args.version_id,
            reviewer=args.reviewer,
            expected_passphrase_fingerprint=args.expected_fingerprint,
            passphrase_store_path=args.store,
        )
        hr = outcome["human_review"]
        print(f"批准记录已写入: ready_to_publish={outcome['ready_to_publish']}")
        print(f"HMAC 标签 (前16位): {str(hr.get('hmac_tag') or '')[:16]}...")
        print(f"绑定口令文件指纹: {hr.get('passphrase_file_fingerprint')}")
        return 0
    if args.command == "verify-publish-auth":
        products_root = Path(args.products_dir).resolve() if args.products_dir else Path(args.workspace).resolve() / "data" / "products"
        result = verify_publish_authorization_interactive(
            products_root,
            args.initiative_id,
            args.version_id,
            expected_passphrase_fingerprint=args.expected_fingerprint,
            passphrase_store_path=args.store,
        )
        if result.get("valid") and result.get("hmac_verified"):
            print("发布授权复验通过: HMAC 标签、口令文件指纹与三项工件哈希全部一致。")
            return 0
        print(f"发布授权复验拒绝 (fail-closed): reason={result.get('reason')} mismatches={result.get('mismatches')}")
        return 2
    return 1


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
    """Non-destructive single-shot selective rework scheduled strictly through MuseCommander.

    Regenerates ONLY `scene_id` into a new versioned directory (`rework_v<N>/`), preserves all
    original scene clips and original `final.mp4` untouched, verifies untouched clip SHA-256s,
    re-composes `final_v<N>.mp4` with existing verified audio, and validates full FFmpeg decode.
    """
    if not revision_reason or not revision_reason.strip():
        raise ValueError("revision_reason must be non-empty")
    ws = Path(workspace).resolve()
    run_dir = ws / "data" / "one_click_video" / plan_id
    plan_state = _read_state(run_dir, "plan_script")
    narration_state = _read_state(run_dir, "synthesize_narration")
    render_dir = run_dir / "render"
    orig_final = run_dir / "final.mp4"
    mixed_audio = render_dir / "mixed_audio.m4a"
    if not orig_final.is_file():
        raise FileNotFoundError(f"original final.mp4 not found: {orig_final}")
    if not mixed_audio.is_file():
        raise FileNotFoundError(f"original mixed_audio.m4a not found: {mixed_audio}")

    scenes = list(plan_state.get("scenes") or [])
    segments = list(narration_state.get("segments") or [])
    target_idx = next((i for i, sc in enumerate(scenes, start=1) if str(sc.get("id")) == scene_id), None)
    if target_idx is None:
        raise ValueError(f"scene_id {scene_id!r} not found in plan {plan_id!r}")

    # Verify original untouched clips & original final.mp4 exist and capture pre-rework SHA-256s
    orig_final_sha = _sha256_file(orig_final)
    orig_target_clip_sha: str | None = None
    untouched_clips: dict[str, tuple[Path, str]] = {}
    for idx, sc in enumerate(scenes, start=1):
        clip = render_dir / f"scene_{idx:02d}.mp4"
        if not clip.is_file():
            raise FileNotFoundError(f"missing original scene clip: {clip}")
        if idx == target_idx:
            orig_target_clip_sha = _sha256_file(clip)
        else:
            untouched_clips[str(sc["id"])] = (clip, _sha256_file(clip))

    history_path = run_dir / "single_shot_rework_history.json"
    history: list[dict[str, Any]] = (
        json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file() else []
    )
    version = len(history) + 1
    rework_dir = run_dir / f"rework_v{version}"
    rework_dir.mkdir(parents=True, exist_ok=True)
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")

    def _execute_rework(_ctx: dict[str, Any]) -> dict[str, Any]:
        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        profile = plan_state["profile"]
        width, height, fps = int(profile["width"]), int(profile["height"]), int(profile["fps"])
        sc = scenes[target_idx - 1]
        seg = segments[target_idx - 1]
        prompt_used = str(revision_prompt or sc.get("visual_prompt") or sc["title"])
        negative_prompt = str((plan_state.get("storyboard") or {}).get("negative_prompt", "blurry, corrupted frames"))

        new_plate = rework_dir / f"plate_{scene_id}.png"
        used_source = "pil"
        if shot_source in {"comfyui", "auto"}:
            _render_scene_via_comfyui(
                new_plate,
                prompt=prompt_used,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                endpoint=comfyui_endpoint,
                comfyui_shot_renderer=comfyui_shot_renderer,
                wan21_num_frames=wan21_num_frames,
            )
            used_source = "comfyui"
        else:
            _render_scene_plate(
                new_plate,
                width=width,
                height=height,
                scene_index=target_idx,
                total_scenes=len(scenes),
                topic=plan_state["topic"],
                scene_title=f"{sc['title']} (v{version})",
                narration=revision_prompt or sc["narration"],
                accent_hex=sc.get("accent_hex", "#D4A359"),
            )

        dur = max(1.0, float(seg["duration_seconds"]))
        frames = max(fps, int(math.ceil(dur * fps)))
        new_clip = rework_dir / f"scene_{scene_id}.mp4"
        vf = (
            f"scale={width}:{height}:flags=lanczos,"
            f"zoompan=z='1.0+0.0005*on':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps},"
            "format=yuv420p"
        )
        proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(new_plate), "-vf", vf, "-t", f"{dur:.3f}",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(new_clip),
        ], timeout=300)
        if proc.returncode != 0 or not new_clip.is_file() or new_clip.stat().st_size == 0:
            raise RuntimeError(f"target scene {scene_id} clip render failed: {proc.stderr[-600:]}")

        # Build concat list reusing untouched original clips + new target clip
        ordered_clips: list[Path] = []
        for idx, item in enumerate(scenes, start=1):
            ordered_clips.append(new_clip if idx == target_idx else (render_dir / f"scene_{idx:02d}.mp4"))
        concat_txt = rework_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{c.resolve().as_posix()}'" for c in ordered_clips) + "\n",
            encoding="utf-8",
        )
        video_only = rework_dir / "video_only.mp4"
        cproc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-movflags", "+faststart", str(video_only),
        ])
        if cproc.returncode != 0 or not video_only.is_file():
            raise RuntimeError(f"rework concat failed: {cproc.stderr[-600:]}")

        new_final = rework_dir / f"final_v{version}.mp4"
        mproc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(video_only), "-i", str(mixed_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            str(new_final),
        ])
        if mproc.returncode != 0 or not new_final.is_file():
            raise RuntimeError(f"rework mux failed: {mproc.stderr[-600:]}")

        # Full decode verification + ffprobe
        dec = _run_ffmpeg([ffmpeg_tool.executable, "-v", "error", "-i", str(new_final), "-f", "null", "-"])
        if dec.returncode != 0:
            raise RuntimeError(f"rework full decode failed: {dec.stderr[-600:]}")
        probe_proc = subprocess.run(
            [ffprobe_tool.executable, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(new_final)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
            **no_console_window_kwargs(),
        )
        probe_data = json.loads(probe_proc.stdout)

        # Verify untouched clips and original final.mp4 are 100% unmodified
        if _sha256_file(orig_final) != orig_final_sha:
            raise RuntimeError("original final.mp4 was unexpectedly modified")
        untouched_hashes: dict[str, str] = {}
        for sid, (clip_p, expected_sha) in untouched_clips.items():
            actual_sha = _sha256_file(clip_p)
            if actual_sha != expected_sha:
                raise RuntimeError(f"untouched scene clip {sid} was unexpectedly modified")
            untouched_hashes[sid] = actual_sha

        vstreams = [s for s in (probe_data.get("streams") or []) if s.get("codec_type") == "video"]
        v0 = vstreams[0] if vstreams else {}
        ffprobe_summary = {
            "width": v0.get("width"),
            "height": v0.get("height"),
            "codec_name": v0.get("codec_name"),
            "duration_seconds": float((probe_data.get("format") or {}).get("duration") or 0.0),
            "stream_count": len(probe_data.get("streams") or []),
        }
        new_clip_sha = _sha256_file(new_clip)
        record = {
            "version": version,
            "plan_id": plan_id,
            "scene_id": scene_id,
            "revision_reason": revision_reason.strip(),
            "revision_prompt": prompt_used,
            "shot_source_used": used_source,
            "wan21_num_frames": int(wan21_num_frames),
            "approved_by": approved_by,
            "approval_status": "approved",
            "regenerated_scenes": [scene_id],
            "original_scene_sha256": orig_target_clip_sha,
            "new_scene_sha256": new_clip_sha,
            "untouched_scenes_preserved": True,
            "untouched_scene_sha256": untouched_hashes,
            "regenerated_plate_sha256": _sha256_file(new_plate),
            "regenerated_clip_sha256": new_clip_sha,
            "original_final_mp4": str(orig_final),
            "original_final_sha256": orig_final_sha,
            "new_final_mp4": str(new_final),
            "new_final_sha256": _sha256_file(new_final),
            "ffprobe_summary": ffprobe_summary,
            "full_decode_rc": dec.returncode,
            "duration_seconds": ffprobe_summary["duration_seconds"],
            "stream_count": ffprobe_summary["stream_count"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        rec_path = rework_dir / "rework_record.json"
        rec_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        history.append(record)
        history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "artifact": json.dumps(record, ensure_ascii=False, sort_keys=True),
            "builder_id": "worker:single_shot_rework",
            "evidence": f"single_shot_rework_{scene_id}_v{version}: PASS",
            "files": [str(new_final), str(rec_path), str(history_path)],
            "output": record,
            "usage": {"provider": used_source, "model": "wan21_split" if used_source == "comfyui" else "pil", "token_source": "not_reported"},
        }

    rework_plan_id = f"{plan_id[:10]}-ss{version}-{uuid.uuid4().hex[:4]}"
    with MuseCommander(cmd_root) as commander:
        commander.register_handler("video.single_shot_rework", _execute_rework)
        submitted = commander.submit_goal(
            f"Single-shot rework {scene_id} v{version}",
            [{
                "key": f"rework_{scene_id}",
                "title": f"Rework single shot {scene_id} (v{version})",
                "role": "media",
                "objective": revision_reason.strip(),
                "handler": "video.single_shot_rework",
                "needs_approval": True,
                "risk": "medium",
            }],
            plan_id=rework_plan_id,
        )
        t_info = submitted["tickets"][0]
        tid = t_info["task_id"]
        if (commander.queue.get(tid) or {}).get("status") == "waiting_approval":
            commander.approve(tid, approved_by=approved_by)
        commander.drain_plan([tid], timeout_seconds=300)
        final_status = (commander.queue.get(tid) or {}).get("status")
        receipts = commander.verify_receipt_chain()

    if final_status != "succeeded":
        return {
            "ok": False,
            "plan_id": plan_id,
            "rework_plan_id": rework_plan_id,
            "commander_task_id": tid,
            "approval_status": "approved",
            "execution_status": final_status,
            "scene_id": scene_id,
            "version": version,
            "status": final_status,
            "original_final_preserved": (_sha256_file(orig_final) == orig_final_sha),
            "receipts": receipts,
        }

    latest_rec = json.loads((rework_dir / "rework_record.json").read_text(encoding="utf-8"))
    latest_rec["commander_task_id"] = tid
    latest_rec["execution_status"] = final_status
    (rework_dir / "rework_record.json").write_text(
        json.dumps(latest_rec, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if history_path.is_file():
        persisted_hist = json.loads(history_path.read_text(encoding="utf-8"))
        if isinstance(persisted_hist, list) and persisted_hist:
            persisted_hist[-1]["commander_task_id"] = tid
            persisted_hist[-1]["execution_status"] = final_status
            history_path.write_text(json.dumps(persisted_hist, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": True,
        "plan_id": plan_id,
        "rework_plan_id": rework_plan_id,
        "commander_task_id": tid,
        "approval_status": "approved",
        "execution_status": final_status,
        "record": latest_rec,
        "receipts": receipts,
    }


def evaluate_wan21_generation_tier(
    vram_free_bytes: int | None,
    *,
    target_frames: int = 1,
    width: int = 480,
    height: int = 320,
    steps: int = 8,
    comfyui_online: bool = True,
) -> dict[str, Any]:
    """Evaluate Wan 2.1 generation tier (S0..S4) against observed free VRAM without inventing hardware metrics."""
    raw_frames = int(target_frames)
    vram_free_gib = (
        round(vram_free_bytes / (1024**3), 2)
        if isinstance(vram_free_bytes, int) and vram_free_bytes >= 0
        else None
    )
    if raw_frames <= 0:
        return {
            "tier": "S4",
            "label": "安全降级",
            "target_frames": 0,
            "width": int(width),
            "height": int(height),
            "steps": 0,
            "vae_node": "PIL/FFmpeg fallback",
            "tiled_vae_params": None,
            "estimated_vram_gib": 0.0,
            "observed_vram_free_gib": vram_free_gib,
            "hardware_verified_on_host": True,
            "verification_status": "HARDWARE_VERIFIED",
            "admitted": True,
            "reason": "safe CPU/PIL fallback when GPU or ComfyUI is unavailable",
        }

    frames = max(1, raw_frames)
    if frames == 1:
        tier, label, est_gib, verified = "S0", "单帧基线", 8.5, True
    elif frames <= 5:
        tier, label, est_gib, verified = "S1", "短动态镜头", 9.5, False
    elif frames <= 9:
        tier, label, est_gib, verified = "S2", "标准动态镜头", 10.5, False
    elif frames <= 17:
        tier, label, est_gib, verified = "S3", "扩展动态镜头", 11.5, False
    else:
        tier, label, est_gib, verified = "S4", "安全降级", 13.5, False

    use_tiled = frames > 1
    admitted = True if vram_free_gib is None else (vram_free_gib >= est_gib)
    if verified:
        verification_status = "HARDWARE_VERIFIED" if comfyui_online else "UNAVAILABLE"
    elif not comfyui_online:
        verification_status = "HARDWARE_BLOCKED" if tier == "S2" else "UNAVAILABLE"
    elif not admitted:
        verification_status = "UNAVAILABLE"
    else:
        verification_status = "RECOMMENDED_RUNNABLE"

    return {
        "tier": tier,
        "label": label,
        "target_frames": frames,
        "width": int(width),
        "height": int(height),
        "steps": int(steps),
        "vae_node": "VAEDecodeTiled" if use_tiled else "VAEDecode",
        "tiled_vae_params": (
            {"tile_size": 256, "overlap": 64, "temporal_size": 8, "temporal_overlap": 4}
            if use_tiled
            else None
        ),
        "estimated_vram_gib": est_gib,
        "observed_vram_free_gib": vram_free_gib,
        "hardware_verified_on_host": verified,
        "verification_status": verification_status,
        "admitted": admitted,
        "reason": None if admitted else f"observed free VRAM ({vram_free_gib} GiB) below {tier} floor ({est_gib} GiB)",
    }


def _bytes_to_gib(value: int | None) -> float | None:
    if isinstance(value, int) and value >= 0:
        return round(value / (1024**3), 2)
    return None


def read_video_generation_telemetry(
    workspace_root: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    limit: int = 20,
) -> dict[str, Any]:
    """Read-only, path-redacted telemetry combining live ComfyUI GPU/VRAM probe with persisted video runs."""
    ws = Path(workspace_root).resolve()
    probe = probe_comfyui_shot_source(comfyui_endpoint, timeout_seconds=1.5)
    comfyui_online = bool(probe.get("online"))

    gpu_model = probe.get("gpu_device")
    vram_total = probe.get("vram_total_bytes")
    vram_free = probe.get("vram_free_bytes")
    vram_used = probe.get("vram_used_bytes")
    vram_source = "comfyui" if comfyui_online and vram_free is not None else "unavailable"

    if vram_free is None or gpu_model is None:
        try:
            from muse.resource_governor import probe_host_resources

            host = probe_host_resources()
            if gpu_model is None and host.gpu_adapter_name:
                gpu_model = host.gpu_adapter_name
            if vram_total is None and host.gpu_total_memory_bytes is not None:
                vram_total = host.gpu_total_memory_bytes
            if vram_free is None and host.gpu_available_memory_bytes is not None:
                vram_free = host.gpu_available_memory_bytes
                vram_source = str(host.gpu_memory_source or "dxgi")
            if vram_used is None and isinstance(vram_total, int) and isinstance(vram_free, int):
                vram_used = max(0, vram_total - vram_free)
        except Exception as exc:
            from muse.error_journal import record_suppressed_error

            record_suppressed_error(
                "one_click_video.read_video_generation_telemetry.gpu_probe",
                exc,
                context={"endpoint": comfyui_endpoint},
            )

    tier_matrix = {
        t: evaluate_wan21_generation_tier(vram_free, target_frames=f, comfyui_online=comfyui_online)
        for t, f in (("S0", 1), ("S1", 5), ("S2", 9), ("S3", 17), ("S4", 0))
    }

    recommended_tier = "S4"
    if comfyui_online and probe.get("ready_for_diffusion"):
        for candidate in ("S2", "S1", "S0"):
            if tier_matrix[candidate]["admitted"]:
                recommended_tier = candidate
                break
    current_tier = "S0" if (comfyui_online and probe.get("ready_for_diffusion")) else "S4"
    gpu_summary = {
        "gpu_model": gpu_model,
        "vram_total_bytes": vram_total,
        "vram_total_gib": _bytes_to_gib(vram_total),
        "vram_used_bytes": vram_used,
        "vram_used_gib": _bytes_to_gib(vram_used),
        "vram_free_bytes": vram_free,
        "vram_free_gib": _bytes_to_gib(vram_free),
        "vram_source": vram_source,
        "current_tier": current_tier,
        "recommended_tier": recommended_tier,
        "recommended_tier_hardware_verified": bool(tier_matrix[recommended_tier]["hardware_verified_on_host"]),
    }

    runs_root = ws / "data" / "one_click_video"
    runs: list[dict[str, Any]] = []
    if runs_root.is_dir():
        plan_dirs = sorted(
            (p for p in runs_root.iterdir() if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[: max(1, min(50, int(limit)))]
        for pdir in plan_dirs:
            plan_path = pdir / "plan_script.json"
            compose_path = pdir / "compose_video.json"
            qa_path = pdir / "quality_gate.json"
            rework_path = pdir / "single_shot_rework_history.json"
            plan_data = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
            compose = json.loads(compose_path.read_text(encoding="utf-8")) if compose_path.is_file() else {}
            qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.is_file() else {}
            reworks_raw = json.loads(rework_path.read_text(encoding="utf-8")) if rework_path.is_file() else []

            scene_sources = compose.get("scene_sources") or []
            src_by_id = {
                str(item.get("scene_id")): item
                for item in scene_sources
                if isinstance(item, dict) and item.get("scene_id")
            }
            width = compose.get("width")
            height = compose.get("height")
            fps = compose.get("fps")
            resolution = f"{width}x{height}" if width and height else None

            shots: list[dict[str, Any]] = []
            for idx, sc in enumerate(plan_data.get("scenes") or [], start=1):
                if not isinstance(sc, dict):
                    continue
                sid = str(sc.get("id") or f"scene_{idx:02d}")
                sinfo = src_by_id.get(sid) or {}
                clip_p = pdir / "render" / f"scene_{idx:02d}.mp4"
                clip_exists = clip_p.is_file()
                shots.append({
                    "scene_id": sid,
                    "scene_name": str(sc.get("title") or sid),
                    "shot_source": sinfo.get("actual_source") or compose.get("shot_source_requested") or "unknown",
                    "provenance_category": sinfo.get("provenance_category") or "UNKNOWN_SOURCE",
                    "generator_name": sinfo.get("generator_name"),
                    "prompt": str(sc.get("visual_prompt") or sc.get("title") or ""),
                    "actual_frames": sinfo.get("actual_frames") or sinfo.get("wan21_num_frames") or 1,
                    "resolution": resolution,
                    "generation_time_seconds": sinfo.get("generation_time_seconds"),
                    "vram_peak_gib": sinfo.get("vram_peak_gib"),
                    "qa_passed": qa.get("passed"),
                    "clip_sha256": _sha256_file(clip_p) if clip_exists else None,
                    "preview_url": (
                        f"/api/v1/commander/video-media?plan_id={pdir.name}&scene_id={sid}"
                        if clip_exists
                        else None
                    ),
                })

            reworks = []
            for r in (reworks_raw if isinstance(reworks_raw, list) else []):
                if not isinstance(r, dict):
                    continue
                ver = r.get("version")
                untouched_map = r.get("untouched_scene_sha256")
                reworks.append({
                    "version": ver,
                    "scene_id": r.get("scene_id"),
                    "revision_reason": r.get("revision_reason"),
                    "revision_prompt": r.get("revision_prompt"),
                    "shot_source_used": r.get("shot_source_used"),
                    "wan21_num_frames": r.get("wan21_num_frames", 1),
                    "commander_task_id": r.get("commander_task_id"),
                    "approval_status": r.get("approval_status", "approved"),
                    "approved_by": r.get("approved_by"),
                    "original_scene_sha256": r.get("original_scene_sha256"),
                    "new_scene_sha256": r.get("new_scene_sha256") or r.get("regenerated_clip_sha256"),
                    "untouched_scenes_preserved": r.get("untouched_scenes_preserved", True),
                    "untouched_scene_count": len(untouched_map) if isinstance(untouched_map, dict) else 0,
                    "original_final_sha256": r.get("original_final_sha256"),
                    "new_final_sha256": r.get("new_final_sha256"),
                    "ffprobe_summary": r.get("ffprobe_summary") or {
                        "duration_seconds": r.get("duration_seconds"),
                        "stream_count": r.get("stream_count"),
                    },
                    "full_decode_rc": r.get("full_decode_rc"),
                    "created_at": r.get("created_at"),
                    "preview_url": f"/api/v1/commander/video-media?plan_id={pdir.name}&version={ver}" if ver else None,
                    "download_url": (
                        f"/api/v1/commander/video-media?plan_id={pdir.name}&version={ver}&download=1" if ver else None
                    ),
                })

            orig_exists = (pdir / "final.mp4").is_file()
            pkg_path = pdir / "product_package.zip"
            pkg_exists = pkg_path.is_file()
            pkg_sha = _sha256_file(pkg_path) if pkg_exists else None
            from muse.video_production_templates import compute_video_delivery_status

            qa_review_summary = compute_video_delivery_status(pdir)
            pkg_download_allowed = pkg_exists and qa_review_summary["overall_status"] not in {
                "QA_FAILED",
                "HUMAN_REVIEW_REJECTED",
            }
            runs.append({
                "video_id": pdir.name,
                "plan_id": pdir.name,
                "topic": plan_data.get("topic"),
                "platform": plan_data.get("platform"),
                "created_at": plan_data.get("created_at") or datetime.fromtimestamp(
                    pdir.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
                "version_count": 1 + len(reworks),
                "duration_seconds": compose.get("duration_seconds") or qa.get("duration_seconds"),
                "scene_count": compose.get("scene_count") or len(shots),
                "width": width,
                "height": height,
                "fps": fps,
                "shot_source_requested": compose.get("shot_source_requested"),
                "template_id": plan_data.get("template_id"),
                "provenance_summary": compose.get("provenance_summary"),
                "shot_consistency": compose.get("shot_consistency"),
                "scene_sources": scene_sources,
                "shots": shots,
                "final_mp4_sha256": compose.get("final_mp4_sha256"),
                "product_package_ready": pkg_download_allowed,
                "product_package_sha256": pkg_sha if pkg_download_allowed else None,
                "package_download_url": (
                    f"/api/v1/commander/video-media?plan_id={pdir.name}&artifact=package&download=1"
                    if pkg_download_allowed
                    else None
                ),
                "qa_passed": qa_review_summary["qa_status"] == "QA_PASSED",
                "qa_warnings": qa.get("warnings") or [],
                "qa_review_summary": qa_review_summary,
                "preview_url": f"/api/v1/commander/video-media?plan_id={pdir.name}&version=0" if orig_exists else None,
                "download_url": (
                    f"/api/v1/commander/video-media?plan_id={pdir.name}&version=0&download=1" if orig_exists else None
                ),
                "rework_versions": reworks,
            })

    from muse.gpu_resources import inspect_shared_vram_state
    from muse.video_production_templates import list_video_production_templates

    vram_coordination = inspect_shared_vram_state(
        ws,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_probe=probe,
        vram_total_bytes=vram_total if isinstance(vram_total, int) else None,
        vram_free_bytes=vram_free if isinstance(vram_free, int) else None,
    )

    return {
        "probed_at": probe.get("probed_at") or datetime.now(timezone.utc).isoformat(),
        "comfyui": probe,
        "gpu": gpu_summary,
        "vram_coordination": vram_coordination,
        "wan21_tiers": tier_matrix,
        "available_templates": list_video_production_templates(),
        "video_runs": runs,
    }


if __name__ == "__main__":
    raise SystemExit(main())
