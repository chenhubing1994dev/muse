"""Environment readiness diagnostics and plan_script stage helpers for One-Click Video."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


def diagnose_video_environment_impl(
    workspace: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
    discover_media_tools_fn: Callable[[], Any],
    resolve_cantonese_tts_paths_fn: Callable[..., tuple[Path, Path]],
    preflight_cantonese_tts_fn: Callable[[Path, Path], dict[str, Any]],
    resolve_mandarin_piper_paths_fn: Callable[[Path], tuple[Path | None, Path | None]],
    probe_comfyui_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    """Run a read-only readiness check for the local Muse one-click video pipeline."""
    ws = Path(workspace).resolve()
    inv = discover_media_tools_fn()
    tools_by_id = {t.tool_id: t for t in inv.tools}
    ffmpeg_tool = tools_by_id.get("ffmpeg")
    ffprobe_tool = tools_by_id.get("ffprobe")
    pkg_dir, mdl_dir = resolve_cantonese_tts_paths_fn(ws, tts_packages_dir, tts_model_dir)
    try:
        tts_preflight = preflight_cantonese_tts_fn(pkg_dir, mdl_dir)
    except Exception as exc:
        tts_preflight = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    piper_exe, piper_model = resolve_mandarin_piper_paths_fn(ws)
    mandarin_ready = piper_exe is not None and piper_model is not None
    comfy = probe_comfyui_fn(comfyui_endpoint, timeout_seconds=2.0)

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
            str(
                comfy.get("actionable_hint")
                or f"Start local ComfyUI on {comfyui_endpoint} for Wan 2.1 AI shots; shot_source='auto' will fall back to PIL."
            )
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


def run_plan_script_stage(
    ctx: dict[str, Any],
    *,
    run_dir: Path,
    platform_profiles: dict[str, dict[str, Any]],
    build_default_scenes_fn: Callable[..., list[dict[str, Any]]],
    validate_storyboard_fn: Callable[[dict[str, Any]], dict[str, Any]],
    write_state_fn: Callable[[Path, str, dict[str, Any]], Path],
    emit_progress_fn: Callable[..., None],
    result_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    """Execute the plan_script stage of the One-Click Video pipeline."""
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
    profile = dict(platform_profiles.get(platform, platform_profiles["douyin"]))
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
            fallback_builder=build_default_scenes_fn,
        )
    else:
        scenes = build_default_scenes_fn(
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
    validated = validate_storyboard_fn(storyboard_raw)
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
    path = write_state_fn(run_dir, "plan_script", state)
    emit_progress_fn(
        "plan_script",
        10,
        f"脚本与分镜规划完成（共 {len(scenes)} 幕）",
        cache_hit=False,
    )
    return result_fn(
        state,
        role="researcher",
        checks=["storyboard_validated", "script_segmented"],
        files=[path],
    )
