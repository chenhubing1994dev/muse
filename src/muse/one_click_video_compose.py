"""Compose-video stage extracted from muse.one_click_video."""
from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any, Callable


def run_compose_video_stage(
    ctx: dict[str, Any],
    *,
    run_dir: Callable[[dict[str, Any]], Path],
    ws: Path,
    data_dir: Path,
    video_cache: Any,
    shot_source: str,
    comfyui_endpoint: str,
    comfyui_shot_renderer: Callable[..., Path | str] | None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None,
    effective_wan21_duration: float,
    effective_wan21_steps: int,
    effective_wan21_timeout: int,
    resolved_wan21_tier_name: str | None,
    bgm_path: str | Path | None,
    transition_seconds: float,
    camera_easing: str,
    color_grade: str | None,
    burn_ass_subtitles: bool,
    max_scene_workers: int | None,
    video_encoder: str,
    transition_style: str = "auto",
    bgm_style: str = "classic",
    SHOT_SOURCES: tuple[str, ...],
    _emit_progress: Callable[..., None],
    _read_state: Callable[..., dict[str, Any]],
    _write_state: Callable[..., Path],
    _result: Callable[..., dict[str, Any]],
    discover_media_tools: Callable[..., Any],
    _render_scene_plate: Callable[..., Path],
    _render_scene_via_comfyui: Callable[..., Path],
    _run_ffmpeg: Callable[..., Any],
    _sha256_file: Callable[[Path], str],
    select_one_click_video_encoder: Callable[..., Any],
) -> dict[str, Any]:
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
    from muse.one_click_video_helpers import DEFAULT_X264_QUALITY_ARGS
    from muse.video_compose_quality import (
        adapt_filter_for_vaapi_zero_copy,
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
    from muse.video_visual_archetypes import select_scene_archetype
    from muse.voice_emotion_director import strip_expressive_markup

    render_dir = run_dir(ctx) / "render"
    render_dir.mkdir(parents=True, exist_ok=True)
    scene_clips: list[Path] = []
    scene_sources: list[dict[str, Any]] = []
    camera_moves: list[str] = []
    camera_easings: list[str] = []
    prev_archetype: str | None = None
    prev_camera_move: str | None = None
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
        bgm_style=bgm_style,
    )

    def _produce_mixed_audio(audio_threads: int) -> dict[str, Any]:
        from muse.one_click_video_audio import produce_mixed_audio_track

        return produce_mixed_audio_track(
            audio_threads=audio_threads,
            video_cache=video_cache,
            audio_cache_key=audio_cache_key,
            mixed_audio=mixed_audio,
            srt_file=srt_file,
            segments=segments,
            bgm_duration=bgm_duration,
            bgm_file=bgm_file,
            narration_wav=narration_wav,
            ffmpeg_executable=ffmpeg_tool.executable,
            run_ffmpeg_fn=_run_ffmpeg,
            build_ambient_bgm_lavfi_fn=lambda d: build_ambient_bgm_lavfi(d, style=bgm_style),
            build_hybrid_ducking_audio_filter_fn=build_hybrid_ducking_audio_filter,
        )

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
                    visual_payload={"raw_wan_sha256": raw_wan_sha, "color_matrix": "bt709"},
                    encoder_preset="libx264_crf17_bt709",
                    crf=17,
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
                cam_move = pick_camera_move(idx, sc.get("camera_move"), prev_move=prev_camera_move)
                prev_camera_move = cam_move
                cam_easing = pick_camera_easing(idx, len(scenes), sc.get("camera_easing") or camera_easing)
                camera_moves.append(cam_move)
                camera_easings.append(cam_easing)
                if used_source == "comfyui":
                    visual_payload: dict[str, Any] = {
                        "comfyui_plate_sha256": _sha256_file(plate_png),
                        "color_matrix": "bt709",
                    }
                    render_plate_kwargs = None
                else:
                    clean_card_narration = strip_expressive_markup(str(sc["narration"])).strip()
                    card_accent = str(sc.get("speaker_color_hex") or sc.get("accent_hex") or "#D4A359")
                    card_role = sc.get("scene_role") or (
                        f"双人播客 · {sc['speaker_name']}" if sc.get("speaker_name") else None
                    )
                    chosen_archetype = select_scene_archetype(
                        scene_index=idx,
                        total_scenes=len(scenes),
                        scene_title=sc["title"],
                        narration=clean_card_narration,
                        explicit_archetype=sc.get("visual_archetype"),
                        prev_archetype=prev_archetype,
                    )
                    prev_archetype = chosen_archetype
                    render_plate_kwargs = {
                        "width": width,
                        "height": height,
                        "scene_index": idx,
                        "total_scenes": len(scenes),
                        "topic": plan_state["topic"],
                        "scene_title": sc["title"],
                        "narration": clean_card_narration,
                        "accent_hex": card_accent,
                        "compact_for_ass": bool(burn_ass_subtitles),
                        "scene_role": card_role,
                        "highlight_keywords": list(sc.get("highlight_keywords") or []),
                        "visual_archetype": chosen_archetype,
                    }
                    visual_payload = {
                        **{k: v for k, v in render_plate_kwargs.items() if k not in {"width", "height"}},
                        "layout_ver": "editorial_v4_safezone",
                        "color_matrix": "bt709",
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
                    encoder_preset="libx264_crf17_bt709",
                    crf=17,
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
        primary_encoder_name: str = str(encoder_info["encoder"])
        primary_vcodec_args: list[str] = list(encoder_info["vcodec_args"])
        primary_pix_fmt: str = str(encoder_info["pix_fmt"])
        vaapi_device: str | None = str(encoder_info["vaapi_device"]) if encoder_info.get("vaapi_device") else None
        use_vaapi = primary_encoder_name == "h264_vaapi" and bool(vaapi_device)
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

            hw_init_args: list[str] = ["-vaapi_device", vaapi_device] if (use_vaapi and vaapi_device) else []
            effective_vf = adapt_filter_for_vaapi_zero_copy(s_vf) if use_vaapi else s_vf
            pix_fmt_args: list[str] = [] if use_vaapi else ["-pix_fmt", primary_pix_fmt]

            if s_wan is not None:
                # Ping-pong boomerang loop eliminates jarring hard-cut restarts when AI clips < narration beat
                boomerang_fc = (
                    f"[0:v]split=2[wf][wr];[wr]reverse[wrev];"
                    f"[wf][wrev]concat=n=2:v=1:a=0,{effective_vf}[wout]"
                )
                s_cmd = [
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-threads", s_threads,
                    *hw_init_args,
                    "-stream_loop", "-1", "-i", str(s_wan),
                    "-t", f"{s_dur:.3f}",
                    "-filter_complex", boomerang_fc,
                    "-map", "[wout]",
                    "-an", *primary_vcodec_args,
                    "-r", str(fps), *pix_fmt_args, "-movflags", "+faststart",
                    str(s_out),
                ]
            else:
                s_cmd = [
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-threads", s_threads,
                    *hw_init_args,
                    "-i", str(s_plate),
                    "-vf", effective_vf,
                    "-t", f"{s_dur:.3f}",
                    "-an", *primary_vcodec_args,
                    "-r", str(fps), *pix_fmt_args, "-movflags", "+faststart",
                    str(s_out),
                ]

            proc = _run_ffmpeg(s_cmd, timeout=300)
            if proc.returncode != 0 or not s_out.is_file() or s_out.stat().st_size == 0:
                # Deterministic baseline fallback: if advanced easing/colorgrade filter fails, re-encode cleanly
                safe_vf = (
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,"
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
                        "-an", *DEFAULT_X264_QUALITY_ARGS,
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
                        "-an", *DEFAULT_X264_QUALITY_ARGS,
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
            fonts_clause = ""
            try:
                from muse.video_visual_archetypes import resolve_ass_fonts_dir

                b_fonts = resolve_ass_fonts_dir()
                if b_fonts is not None:
                    f_esc = (
                        b_fonts.as_posix()
                        .replace("\\", r"\\")
                        .replace(":", r"\:")
                        .replace("'", r"\'")
                    )
                    fonts_clause = f":fontsdir='{f_esc}'"
            except Exception:
                fonts_clause = ""
            ass_expr = f"ass='{ass_escaped}'{fonts_clause}"

        # Overlap audio mastering with fused xfade+ass while honoring strict <=50% CPU thread ceiling
        if overlap_audio:
            audio_executor = ThreadPoolExecutor(max_workers=1)
            audio_future = audio_executor.submit(_produce_mixed_audio, 1)

        xfade_threads = str(max(1, cpu_thread_budget - 1) if overlap_audio else cpu_thread_budget)
        transition_mode = "xfade" if len(scene_clips) > 1 else "single_fade"
        director_directives: list[dict[str, Any]] = []
        director_transitions: list[str] | None = None
        if len(scene_clips) > 1 and scenes:
            try:
                from muse.video_visual_archetypes import plan_director_scene_directives

                director_directives = plan_director_scene_directives(scenes[: len(scene_clips)])
                cands = [str(d.get("transition_to_next") or "") for d in director_directives[:-1]]
                if len(cands) == len(render_durations) - 1 and all(cands):
                    director_transitions = cands
            except Exception:
                director_directives = []
                director_transitions = None

        xfade_fc, xfade_out, _expected_dur = build_xfade_filter_complex(
            render_durations,
            boundary_transitions,
            fps=fps,
            transition_style=transition_style,
            ass_filter_expr=ass_expr,
            transition_names=director_transitions,
        )
        if use_vaapi and vaapi_device:
            xfade_fc = adapt_filter_for_vaapi_zero_copy(xfade_fc, out_label=xfade_out)
        xfade_cmd: list[str] = [
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-threads", xfade_threads,
            *(["-vaapi_device", vaapi_device] if (use_vaapi and vaapi_device) else []),
        ]
        for clip_path in scene_clips:
            xfade_cmd.extend(["-i", str(clip_path)])
        xfade_cmd.extend([
            "-filter_complex", xfade_fc,
            "-map", xfade_out,
            "-an", *primary_vcodec_args,
            "-r", str(fps), *([] if use_vaapi else ["-pix_fmt", primary_pix_fmt]), "-movflags", "+faststart",
            str(video_only),
        ])
        concat_proc = _run_ffmpeg(xfade_cmd, timeout=300)
        if concat_proc.returncode == 0 and video_only.is_file() and video_only.stat().st_size > 0:
            if ass_expr is not None:
                ass_burned = True
                fused_xfade_ass = True
                transition_mode = f"{transition_mode}+ass"
        else:
            # Graceful fallback 1: retry xfade on CPU libx264 (without fused ASS or when HW encoder rejects software filterframes)
            if ass_expr is not None or list(primary_vcodec_args) != list(DEFAULT_X264_QUALITY_ARGS):
                if ass_expr is not None:
                    ass_burn_fallback_reason = (concat_proc.stderr or "fused xfade+ass failed")[-200:]
                xfade_fc_plain, xfade_out_plain, _ = build_xfade_filter_complex(
                    render_durations,
                    boundary_transitions,
                    fps=fps,
                    transition_style=transition_style,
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
                    "-an", *DEFAULT_X264_QUALITY_ARGS,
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
                    "-an", *DEFAULT_X264_QUALITY_ARGS,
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
        two_pass_loudnorm = bool(audio_meta.get("two_pass_loudnorm", False))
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
        consistency_img_p = plate_p
        if not consistency_img_p.is_file() and clip_p.is_file():
            extracted_frame = render_dir / f"wan_frame_{idx:02d}.png"
            if not extracted_frame.is_file():
                _run_ffmpeg([
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-i", str(clip_p), "-frames:v", "1", str(extracted_frame),
                ], timeout=30)
            if extracted_frame.is_file():
                consistency_img_p = extracted_frame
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
            "image_path": str(consistency_img_p) if consistency_img_p.is_file() else None,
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
        "vaapi_zero_copy": bool(use_vaapi),
        "director_transitions": list(director_transitions or []),
        "director_directives": director_directives,
        "cache_stats": {
            "enabled": video_cache.enabled,
            "tts_hit": bool((narration_state.get("synthesis", {}).get("cache_stats") or {}).get("hits", 0) > 0),
            "scene_hits": scene_cache_hits,
            "scene_misses": scene_cache_misses,
            "scene_hit_rate": round(
                scene_cache_hits / (scene_cache_hits + scene_cache_misses), 4
            ) if (scene_cache_hits + scene_cache_misses) > 0 else 0.0,
            "audio_mix_hit": audio_cache_hit,
            "store": video_cache.stats_snapshot() if hasattr(video_cache, "stats_snapshot") else {},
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
        "two_pass_loudnorm": two_pass_loudnorm,
        "bgm_source": bgm_source_kind,
        "bgm_style": bgm_style,
        "transition_mode": transition_mode,
        "transition_style": transition_style,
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
