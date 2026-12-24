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
    try:
        from muse.cosyvoice_tts import resolve_cosyvoice_paths

        cosy_info = resolve_cosyvoice_paths(ws)
    except Exception as exc:
        cosy_info = {"ready": False, "error": f"{type(exc).__name__}: {exc}"}
    cosy_ready = bool(cosy_info.get("ready"))
    comfy = probe_comfyui_fn(comfyui_endpoint, timeout_seconds=2.0)

    ffmpeg_ready = ffmpeg_tool is not None and ffprobe_tool is not None
    tts_ready = tts_preflight.get("status") == "ready"
    comfy_ready = bool(comfy.get("online")) and bool(comfy.get("ready_for_diffusion"))
    core_ready = ffmpeg_ready and (tts_ready or mandarin_ready or cosy_ready)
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
        "cosyvoice_tts": {
            "ready": cosy_ready,
            "model_dir": str(cosy_info["model_dir"]) if cosy_info.get("model_dir") else None,
            "prompt_wav": str(cosy_info["prompt_wav"]) if cosy_info.get("prompt_wav") else None,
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

    voice_mode = str(payload.get("voice_mode") or "").strip().lower() or None
    podcast_cast = str(payload.get("podcast_cast") or "").strip().lower() or None
    if voice_mode == "podcast_dialogue":
        from muse.podcast_dialogue_director import build_podcast_dialogue_scenes, normalize_dialogue_scenes

        if explicit_scenes:
            scenes = normalize_dialogue_scenes(
                explicit_scenes,
                cast_id=podcast_cast,
                language=language,
                energy_profile=payload.get("energy_profile"),
            )
        else:
            scenes = build_podcast_dialogue_scenes(
                topic,
                cast_id=podcast_cast,
                language=language,
                energy_profile=payload.get("energy_profile"),
            )
            director_provenance = {
                "source": "podcast_dialogue_director",
                "reason": "dual_host_podcast_mode",
                "scene_count": len(scenes),
            }
    elif explicit_scenes:
        from muse.podcast_dialogue_director import has_podcast_dialogue_scenes, normalize_dialogue_scenes

        if has_podcast_dialogue_scenes(explicit_scenes):
            voice_mode = "podcast_dialogue"
            scenes = normalize_dialogue_scenes(
                explicit_scenes,
                cast_id=podcast_cast,
                language=language,
                energy_profile=payload.get("energy_profile"),
            )

    camera_descriptions = {
        "zoom_in": "smooth cinematic push-in toward focal subject",
        "zoom_out": "measured pull-back reveal with balanced headroom",
        "pan_left": "gentle horizontal track left across composition",
        "pan_right": "gentle horizontal track right across composition",
        "drift_up": "calm upward pedestal drift emphasizing depth",
        "dolly_push": "subtle forward dolly move for hook tension",
    }
    arc_fallback = ("dolly_push", "pan_right", "zoom_in", "drift_up", "pan_left", "zoom_out")
    storyboard_scenes: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenes):
        raw_move = str(sc.get("camera_move") or sc.get("camera") or "").strip().lower()
        if raw_move in camera_descriptions:
            camera_label = camera_descriptions[raw_move]
        elif raw_move and raw_move != "subtle slow zoom-in":
            camera_label = raw_move
        else:
            camera_label = camera_descriptions[arc_fallback[idx % len(arc_fallback)]]
        try:
            raw_dur = float(sc.get("duration_seconds", 5.0))
        except (TypeError, ValueError):
            raw_dur = 5.0
        bounded_dur = round(max(2.0, min(12.0, raw_dur)), 2)
        storyboard_scenes.append({
            "id": sc["id"],
            "prompt": sc["visual_prompt"],
            "duration_seconds": bounded_dur,
            "camera": camera_label,
            "depends_on": [],
        })

    storyboard_raw = {
        "schema_version": 1,
        "title": topic[:160],
        "aspect_ratio": profile["aspect_ratio"],
        "fps": profile["fps"],
        "style": f"Muse editorial {profile['label']} ({language})",
        "negative_prompt": (
            "blurry, soft focus, corrupted frames, flicker, color banding, "
            "overexposed highlights, crushed blacks, garbled text, watermark, "
            "logo, distorted anatomy, clipped audio"
        ),
        "scenes": storyboard_scenes,
    }
    validated = validate_storyboard_fn(storyboard_raw)
    state = {
        "topic": topic,
        "template_id": template_id,
        "template_spec": template_spec,
        "platform": platform,
        "profile": profile,
        "language": language,
        "tts_engine": str(payload.get("tts_engine") or "").strip().lower() or None,
        "allow_studio_guide_fallback": bool(payload.get("allow_studio_guide_fallback", False)),
        "voice_mode": voice_mode,
        "podcast_cast": podcast_cast,
        "voice_persona": str(payload.get("voice_persona") or "").strip().lower() or None,
        "energy_profile": str(payload.get("energy_profile") or "").strip().lower() or None,
        "subtitle_style": str(payload.get("subtitle_style") or "karaoke").strip().lower(),
        "title_card": str(payload.get("title_card") or "").strip() or None,
        "outro_card": str(payload.get("outro_card") or "").strip() or None,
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


def run_synthesize_narration_stage(
    ctx: dict[str, Any],
    *,
    run_dir: Path,
    workspace: Path,
    pkg_dir: Path,
    mdl_dir: Path,
    video_cache: Any,
    max_scene_workers: int | None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None,
    synth_fn: Callable[..., dict[str, Any]],
    model_repo: str,
    model_revision: str,
    model_license: str,
    read_state_fn: Callable[[Path, str], dict[str, Any]],
    write_state_fn: Callable[[Path, str, dict[str, Any]], Path],
    emit_progress_fn: Callable[..., None],
    result_fn: Callable[..., dict[str, Any]],
    resolve_mandarin_piper_paths_fn: Callable[[Path], tuple[Path | None, Path | None]],
    synthesize_mandarin_segments_fn: Callable[..., dict[str, Any]],
    preflight_cantonese_tts_fn: Callable[[Path, Path], dict[str, Any]],
    measure_wav_duration_fn: Callable[[Path], float],
    enrich_cantonese_narration_fn: Callable[..., tuple[list[dict[str, Any]], dict[str, Any]]],
    compute_storyboard_timing_fn: Callable[..., dict[str, Any]],
    build_srt_fn: Callable[..., tuple[str, dict[str, Any]]],
    sha256_file_fn: Callable[[Path], str],
) -> dict[str, Any]:
    """Execute the synthesize_narration stage of the One-Click Video pipeline."""
    plan_state = read_state_fn(run_dir, "plan_script")
    scenes = plan_state["scenes"]
    audio_dir = run_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    narration_wav = audio_dir / "narration.wav"
    from muse.voice_emotion_director import strip_expressive_markup

    segment_payload = [
        {"text": strip_expressive_markup(str(sc["narration"])).strip(), "pause_after_ms": 240}
        for sc in scenes
    ]
    expressive_segment_payload = [
        {
            "text": str(sc["narration"]).strip(),
            "pause_after_ms": int(sc.get("pause_after_ms", 240)),
            "role": str(sc.get("role") or ""),
            "speaker": sc.get("speaker"),
            "speaker_name": sc.get("speaker_name"),
            "speaker_gender": sc.get("speaker_gender"),
            "voice_persona": sc.get("voice_persona"),
            "persona_style_hint": sc.get("persona_style_hint"),
            "beat_intent": sc.get("beat_intent") or sc.get("intent"),
            "stereo_pan": float(sc.get("stereo_pan", 0.0) or 0.0),
            "tts_instruct": sc.get("tts_instruct"),
            "energy_profile": sc.get("energy_profile") or plan_state.get("energy_profile"),
        }
        for sc in scenes
    ]
    texts = [item["text"] for item in segment_payload]
    lang_key = str(plan_state.get("language") or "zh-HK").strip().lower()
    is_mandarin = lang_key.startswith(("zh-cn", "zh_cn", "cmn", "mandarin"))
    use_mandarin_piper = narration_synthesizer is None and is_mandarin

    if use_mandarin_piper:
        import os as _os
        from muse.cosyvoice_tts import resolve_cosyvoice_paths, synthesize_segments_with_cosyvoice3
        from muse.error_journal import record_suppressed_error

        preferred_engine = (
            str(plan_state.get("tts_engine") or _os.environ.get("MUSE_MANDARIN_TTS_ENGINE") or "auto")
            .strip()
            .lower()
        )
        cosy_paths = resolve_cosyvoice_paths(
            workspace,
            voice_persona=plan_state.get("voice_persona"),
        )
        synth_result = None
        if preferred_engine in {"auto", "cosyvoice", "cosyvoice3"} and cosy_paths.get("ready"):
            try:
                synth_result = synthesize_segments_with_cosyvoice3(
                    expressive_segment_payload,
                    narration_wav,
                    workspace=workspace,
                    language=lang_key,
                    voice_persona=plan_state.get("voice_persona"),
                    energy_profile=plan_state.get("energy_profile"),
                    cache=video_cache,
                )
            except Exception as exc:
                if preferred_engine in {"cosyvoice", "cosyvoice3"}:
                    raise
                record_suppressed_error("one_click_video.cosyvoice3_mandarin_fallback", exc)
                narration_wav.unlink(missing_ok=True)
        if synth_result is None:
            piper_exe, piper_model = resolve_mandarin_piper_paths_fn(workspace)
            if piper_exe is None or piper_model is None:
                if plan_state.get("allow_studio_guide_fallback"):
                    from muse.resilient_voice_synth import synthesize_resilient_studio_segments

                    synth_result = synthesize_resilient_studio_segments(
                        segment_payload,
                        narration_wav,
                        language=lang_key,
                    )
                else:
                    raise RuntimeError(
                        f"local Mandarin TTS is not ready (cosyvoice_ready={bool(cosy_paths.get('ready'))}, "
                        f"piper_executable={piper_exe}, piper_model={piper_model})"
                    )
            else:
                synth_result = synthesize_mandarin_segments_fn(
                    segment_payload,
                    narration_wav,
                    executable=piper_exe,
                    model_path=piper_model,
                    cache=video_cache,
                    max_workers=max_scene_workers,
                )
    else:
        import os as _os
        from muse.video_scene_cache import build_narration_cache_key, file_stat_fingerprint

        from muse.tts_fusion_router import (
            normalize_engine_preference,
            resolve_engine_preference,
            synthesize_with_fusion_router,
        )

        canto_preferred = resolve_engine_preference(plan_state, is_cantonese=True)
        is_canto_podcast = plan_state.get("voice_mode") == "podcast_dialogue"
        want_fusion_layer = canto_preferred in {"auto", "fusion", "moss_vd", "voxcpm2"}
        want_canto_cosyvoice = canto_preferred in {"cosyvoice", "cosyvoice3"} or (
            canto_preferred == "auto" and is_canto_podcast
        )
        synth_result = None
        if narration_synthesizer is None and want_fusion_layer:
            from muse.error_journal import record_suppressed_error

            try:
                synth_result = synthesize_with_fusion_router(
                    expressive_segment_payload,
                    narration_wav,
                    workspace=workspace,
                    language=lang_key,
                    preference=canto_preferred,
                )
            except Exception as exc:
                if canto_preferred in {"moss_vd", "voxcpm2"}:
                    raise
                record_suppressed_error("one_click_video.tts_fusion_cantonese_fallback", exc)
                narration_wav.unlink(missing_ok=True)
                synth_result = None
        if narration_synthesizer is None and synth_result is None and want_canto_cosyvoice:
            from muse.cosyvoice_tts import resolve_cosyvoice_paths, synthesize_segments_with_cosyvoice3
            from muse.error_journal import record_suppressed_error

            cosy_paths = resolve_cosyvoice_paths(
                workspace,
                voice_persona=plan_state.get("voice_persona"),
            )
            if cosy_paths.get("ready"):
                try:
                    synth_result = synthesize_segments_with_cosyvoice3(
                        expressive_segment_payload,
                        narration_wav,
                        workspace=workspace,
                        language=lang_key,
                        voice_persona=plan_state.get("voice_persona"),
                        energy_profile=plan_state.get("energy_profile"),
                        cache=video_cache,
                    )
                except Exception as exc:
                    if canto_preferred in {"cosyvoice", "cosyvoice3"}:
                        raise
                    record_suppressed_error("one_click_video.cosyvoice3_cantonese_fallback", exc)
                    narration_wav.unlink(missing_ok=True)
            elif canto_preferred in {"cosyvoice", "cosyvoice3"}:
                raise RuntimeError(f"local CosyVoice3 Cantonese runtime is not ready: {cosy_paths}")
        if synth_result is None:
            canto_cache_hit = False
            canto_cache_key = ""
            if narration_synthesizer is None:
                canto_cache_key = build_narration_cache_key(
                    engine="canto-tts-onnx-segmented",
                    model_fingerprint=f"{model_repo}:{model_revision}:{file_stat_fingerprint(mdl_dir)}",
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
                        "model_repo": str(cached_meta.get("model_repo", model_repo)),
                        "model_revision": str(cached_meta.get("model_revision", model_revision)),
                        "license": str(cached_meta.get("license", model_license)),
                        "segments": cached_meta.get("segments"),
                        "cache_stats": {"enabled": video_cache.enabled, "hits": 1, "misses": 0},
                    }
            if not canto_cache_hit:
                if narration_synthesizer is None:
                    preflight = preflight_cantonese_tts_fn(pkg_dir, mdl_dir)
                    if preflight.get("status") != "ready":
                        if plan_state.get("allow_studio_guide_fallback"):
                            from muse.resilient_voice_synth import synthesize_resilient_studio_segments

                            synth_result = synthesize_resilient_studio_segments(
                                segment_payload,
                                narration_wav,
                                language=lang_key,
                            )
                        else:
                            raise RuntimeError(f"local Cantonese TTS runtime is not ready: {preflight}")

                if synth_result is None:
                    synth_result = synth_fn(
                        segment_payload,
                        narration_wav,
                        model_dir=mdl_dir,
                        packages_dir=pkg_dir,
                        quality="duration_filter",
                    )
                if (
                    narration_synthesizer is None
                    and canto_cache_key
                    and narration_wav.is_file()
                    and narration_wav.stat().st_size >= 44
                ):
                    video_cache.put(
                        "tts_segments",
                        canto_cache_key,
                        narration_wav,
                        primary_ext=".wav",
                        metadata={
                            "engine": str((synth_result or {}).get("engine", "canto-tts-onnx-segmented")),
                            "model_repo": str((synth_result or {}).get("model_repo", model_repo)),
                            "model_revision": str((synth_result or {}).get("model_revision", model_revision)),
                            "license": str((synth_result or {}).get("license", model_license)),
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

    total_duration = measure_wav_duration_fn(narration_wav)
    raw_segments = synth_result.get("segments") if isinstance(synth_result, dict) else None
    timed_segments: list[dict[str, Any]] = []
    cursor = 0.0
    if isinstance(raw_segments, list) and len(raw_segments) == len(scenes):
        for sc, seg in zip(scenes, raw_segments):
            dur = float(seg.get("duration_seconds") or (total_duration / len(scenes)))
            start_s = float(seg.get("start_seconds", cursor))
            end_s = float(seg.get("end_seconds", start_s + dur))
            if end_s <= start_s:
                end_s = start_s + max(1.0, dur)
            timed_segments.append(
                {
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": strip_expressive_markup(str(sc["narration"])).strip(),
                    **({"speaker": sc["speaker"]} if sc.get("speaker") else {}),
                    **({"speaker_name": sc["speaker_name"]} if sc.get("speaker_name") else {}),
                    **({"speaker_gender": sc["speaker_gender"]} if sc.get("speaker_gender") else {}),
                    **({"speaker_color_hex": sc["speaker_color_hex"]} if sc.get("speaker_color_hex") else {}),
                    "start_seconds": round(start_s, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(end_s - start_s, 3),
                }
            )
            cursor = end_s
    else:
        char_counts = [max(1, len(t)) for t in texts]
        total_chars = sum(char_counts)
        for sc, count in zip(scenes, char_counts):
            dur = total_duration * (count / total_chars)
            end_s = min(total_duration, cursor + dur)
            timed_segments.append(
                {
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": strip_expressive_markup(str(sc["narration"])).strip(),
                    **({"speaker": sc["speaker"]} if sc.get("speaker") else {}),
                    **({"speaker_name": sc["speaker_name"]} if sc.get("speaker_name") else {}),
                    **({"speaker_gender": sc["speaker_gender"]} if sc.get("speaker_gender") else {}),
                    **({"speaker_color_hex": sc["speaker_color_hex"]} if sc.get("speaker_color_hex") else {}),
                    "start_seconds": round(cursor, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(max(0.5, end_s - cursor), 3),
                }
            )
            cursor = end_s

    timed_segments, cantonese_prosody_meta = enrich_cantonese_narration_fn(
        scenes,
        timed_segments,
    )
    profile_fps = int((plan_state.get("profile") or {}).get("fps", 24))
    rust_timing = compute_storyboard_timing_fn(timed_segments, fps=profile_fps)
    shots_by_id = {str(s["scene_id"]): s for s in rust_timing.get("shots", [])}
    for seg in timed_segments:
        shot = shots_by_id.get(str(seg["scene_id"]))
        if shot:
            seg["frame_count"] = int(shot["frame_count"])
            seg["start_ms"] = int(shot["start_ms"])
            seg["end_ms"] = int(shot["end_ms"])

    srt_text, rust_srt_meta = build_srt_fn(timed_segments)
    srt_path = run_dir / "subtitles.srt"
    srt_path.write_text(srt_text, encoding="utf-8")

    ass_path = run_dir / "subtitles.ass"
    ass_available = False
    ass_fallback_reason: str | None = None
    energy_pacing: dict[str, Any] = {"status": "skipped", "windows": []}
    try:
        from muse.video_hyperfusion_engine import (
            build_cinematic_ass_subtitles,
            compute_energy_keep_windows,
        )

        profile_cfg = plan_state.get("profile") or {}
        sub_style = str(plan_state.get("subtitle_style") or "karaoke").strip().lower()
        if sub_style not in {"karaoke", "editorial"}:
            sub_style = "karaoke"
        ass_text = build_cinematic_ass_subtitles(
            timed_segments,
            width=int(profile_cfg.get("width", 1080)),
            height=int(profile_cfg.get("height", 1920)),
            karaoke=(sub_style == "karaoke"),
            subtitle_style=sub_style,
            title_card=plan_state.get("title_card"),
            outro_card=plan_state.get("outro_card"),
            total_duration_seconds=total_duration,
        )
        ass_path.write_text(ass_text, encoding="utf-8")
        ass_available = True
        try:
            energy_pacing = compute_energy_keep_windows(narration_wav)
        except Exception as exc:
            energy_pacing = {"status": "fallback", "reason": f"{type(exc).__name__}: {exc}", "windows": []}
    except Exception as exc:
        ass_fallback_reason = f"{type(exc).__name__}: {exc}"

    audio_sha = sha256_file_fn(narration_wav)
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
            "model_repo": str(synth_result.get("model_repo", model_repo)),
            "model_revision": str(synth_result.get("model_revision", model_revision)),
            "license": str(synth_result.get("license", model_license)),
            "language": plan_state["language"],
            "voice_mode": plan_state.get("voice_mode") or "single_narrator",
            "voice_persona": synth_result.get("voice_persona"),
            "voice_personas_used": synth_result.get("voice_personas_used"),
            "stereo_soundstage": synth_result.get("stereo_soundstage"),
            "energy_profile": synth_result.get("energy_profile"),
            "expressive_director": synth_result.get("expressive_director"),
            "non_commercial": False,
            "audio_sha256": audio_sha,
            "tts_worker_count": synth_result.get("tts_worker_count", 1),
            "cache_stats": synth_result.get("cache_stats")
            or {"enabled": video_cache.enabled, "hits": 0, "misses": 0},
        },
    }
    path = write_state_fn(run_dir, "synthesize_narration", state)
    tts_cache_hit = bool((state.get("synthesis", {}).get("cache_stats") or {}).get("hits", 0) > 0)
    emit_progress_fn(
        "synthesize_tts",
        25,
        "本地配音与时间轴字幕生成完成" + ("（命中缓存）" if tts_cache_hit else ""),
        cache_hit=tts_cache_hit,
    )
    narration_files = [path, narration_wav, srt_path] + ([ass_path] if ass_available else [])
    narration_checks = ["local_tts_synthesized", "wav_verified", "srt_time_aligned"] + (
        ["ass_karaoke_typeset"] if ass_available else ["ass_karaoke_fallback"]
    )
    return result_fn(
        state,
        role="media",
        checks=narration_checks,
        files=narration_files,
    )
