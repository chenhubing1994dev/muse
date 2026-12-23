"""Quality gate, product packaging, and experience recording stages for One-Click Video."""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.dual_track_memory import DualTrackMemory
from muse.error_journal import record_suppressed_error
from muse.one_click_video_helpers import (
    _read_state,
    _result,
    _run_ffmpeg,
    _sha256_file,
    _write_state,
)
from muse.research_wiki import ResearchWiki
from muse.video_product_builder import VideoProductBuilder
from muse.video_qa import inspect_video_file
from muse.video_review_crypto import build_human_review_package



def build_multi_platform_distribution_pack(
    *,
    topic: str,
    scenes: list[dict[str, Any]] | None = None,
    emphasis_tokens: list[str] | None = None,
    pacing_tempo: str = "steady",
    color_grade: str = "obsidian_gold",
) -> dict[str, Any]:
    """Generate zero-LLM deterministic distribution copy packs for 4 video platforms."""
    clean_topic = str(topic or "").strip() or "实用效率方法"
    tokens = [str(x).strip() for x in (emphasis_tokens or []) if str(x).strip()][:3]
    key_hint = " · ".join(tokens) if tokens else "可立即落地的实操框架"
    tempo_label = {
        "punchy": "高密度快节奏",
        "contemplative": "克制沉稳叙事",
    }.get(str(pacing_tempo or "").strip().lower(), "稳健清晰节奏")
    scene_count = len(scenes or [])
    summary_line = f"{clean_topic}（{scene_count} 镜结构 · {tempo_label}）" if scene_count else clean_topic

    hook_a = f"别再靠硬撑了：{clean_topic}，真正有效的做法只有这几步。"
    hook_b = f"花 30 秒看懂「{key_hint}」，把{clean_topic}一次做对。"

    platforms = [
        {
            "id": "douyin",
            "platform": "抖音",
            "title": f"{clean_topic}｜{key_hint}"[:30],
            "hook_a": hook_a,
            "hook_b": hook_b,
            "tags": ["#实用干货", "#效率提升", "#方法论", "#认知破局"],
            "pinned_comment": f"想要这份「{clean_topic}」执行清单的朋友，评论区扣【清单】，我按步骤整理好了。",
            "cta": "先收藏对照执行，关注持续更新实战模板。",
        },
        {
            "id": "wechat_channels",
            "platform": "视频号",
            "title": f"普通人也能直接照做的：{clean_topic}"[:32],
            "hook_a": f"越忙越要留出时间看这条：{clean_topic}的核心其实很简单。",
            "hook_b": hook_b,
            "tags": ["#自我提升", "#时间管理", "#实战经验", "#长期主义"],
            "pinned_comment": f"完整步骤已沉淀为图文版，私信或评论区回复【要点】获取「{clean_topic}」对照表。",
            "cta": "转发给正在做这件事的朋友，一起把动作跑顺。",
        },
        {
            "id": "bilibili",
            "platform": "B站",
            "title": f"【拆解】{summary_line}：从思路到落地完整复盘"[:48],
            "hook_a": f"这期不讲虚的，直接拆解{clean_topic}里最关键的 {key_hint}。",
            "hook_b": hook_a,
            "tags": ["#知识分享", "#效率工具", "#深度拆解", "#行动指南"],
            "pinned_comment": "视频涉及的关键指标与步骤已放在简介时间轴，觉得有用欢迎一键三连或留言你的卡点。",
            "cta": "订阅频道看后续同系列实战复盘。",
        },
        {
            "id": "youtube_shorts",
            "platform": "YouTube Shorts",
            "title": f"{clean_topic} | {key_hint} #Shorts"[:60],
            "hook_a": f"Stop guessing — here is the simple structure behind {clean_topic}.",
            "hook_b": hook_b,
            "tags": ["#Shorts", "#Productivity", "#Workflow", "#PracticalTips"],
            "pinned_comment": f"Key takeaways ({key_hint}). Comment which step you want broken down next.",
            "cta": "Save this Short and subscribe for concise practical breakdowns.",
        },
    ]

    for ch in platforms:
        tags_line = " ".join(ch["tags"])
        ch["copy_text"] = (
            f"【标题】{ch['title']}\n"
            f"【前3秒钩子A】{ch['hook_a']}\n"
            f"【前3秒钩子B】{ch['hook_b']}\n"
            f"【置顶评论】{ch['pinned_comment']}\n"
            f"【行动号召】{ch['cta']}\n"
            f"【标签】{tags_line}"
        )

    return {
        "schema": "muse.distribution_pack.v1",
        "topic": clean_topic,
        "color_grade": str(color_grade or "obsidian_gold"),
        "pacing_tempo": str(pacing_tempo or "steady"),
        "emphasis_tokens": tokens,
        "channels": platforms,
    }


def build_style_roi_profile(
    compose_state: dict[str, Any] | None,
    qa_report: dict[str, Any] | None = None,
    *,
    subtitle_style: str | None = None,
) -> dict[str, Any]:
    """Build an honest production-efficiency & preset-attribution summary (no fake revenue)."""
    cs = compose_state if isinstance(compose_state, dict) else {}
    qr = qa_report if isinstance(qa_report, dict) else {}
    cache_stats = cs.get("cache_stats") if isinstance(cs.get("cache_stats"), dict) else {}
    store = cache_stats.get("store") if isinstance(cache_stats.get("store"), dict) else {}
    digest = qr.get("alert_digest") if isinstance(qr.get("alert_digest"), dict) else {}
    counts = digest.get("counts") if isinstance(digest.get("counts"), dict) else {}
    directives = cs.get("director_directives") if isinstance(cs.get("director_directives"), list) else []
    tempos = [str(d.get("pacing_tempo")) for d in directives if isinstance(d, dict) and d.get("pacing_tempo")]
    dominant_tempo = max(set(tempos), key=tempos.count) if tempos else "steady"

    return {
        "schema": "muse.style_roi_profile.v1",
        "color_grade": str(cs.get("color_grade") or "obsidian_gold"),
        "subtitle_style": str(subtitle_style or cs.get("subtitle_style") or "editorial"),
        "transition_style": str(cs.get("transition_style") or "cinema"),
        "pacing_tempo": dominant_tempo,
        "encoder": str(cs.get("encoder") or "unknown"),
        "hardware_accelerated": bool(cs.get("hardware_accelerated", False)),
        "vaapi_zero_copy": bool(cs.get("vaapi_zero_copy", False)),
        "cache_hit_rate": float(cache_stats.get("scene_hit_rate", store.get("hit_rate", 0.0)) or 0.0),
        "bytes_saved": int(store.get("bytes_saved", 0) or 0),
        "qa_passed": qr.get("status") == "passed" if qr else None,
        "qa_alert_counts": {
            "critical": int(counts.get("critical", 0) or 0),
            "warning": int(counts.get("warning", 0) or 0),
            "info": int(counts.get("info", 0) or 0),
            "total": int(counts.get("total", 0) or 0),
        },
        "substage_seconds": dict(cs.get("substage_seconds") or {}),
    }


def run_quality_gate_stage(
    ctx: dict[str, Any],
    *,
    run_dir_fn: Callable[[dict[str, Any]], Path],
    discover_media_tools_fn: Callable[[], Any],
) -> dict[str, Any]:
    """Run automated FFprobe + full decode + audio QA gate on the composed MP4."""
    run_dir = run_dir_fn(ctx)
    plan_state = _read_state(run_dir, "plan_script")
    compose_state = _read_state(run_dir, "compose_video")
    final_mp4 = Path(compose_state["final_mp4"])
    profile = plan_state["profile"]

    inventory = discover_media_tools_fn()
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
    # Structured UI-ready alert digest (safe-zone checks + FFmpeg QA warnings)
    try:
        from muse.video_qa import build_qa_alert_digest

        storyboard_scenes = plan_state.get("scenes") if isinstance(plan_state, dict) else None
        alert_digest = build_qa_alert_digest(
            qa_report,
            storyboard_scenes=storyboard_scenes if isinstance(storyboard_scenes, list) else None,
        )
    except Exception:
        alert_digest = {"counts": {"critical": 0, "warning": 0, "info": 0, "total": 0}, "alerts": []}
    qa_report["alert_digest"] = alert_digest

    # Honest boundary: automated technical QA does not fake subjective human aesthetic review
    qa_report["subjective_review_required"] = True
    qa_report["human_review_items"] = [
        "visual_composition_and_aesthetics",
        "cantonese_pronunciation_naturalness",
        "editorial_accuracy_and_platform_compliance",
    ]
    qa_path = run_dir / "qa-report.json"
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
        "alert_digest": alert_digest,
        "subjective_review_required": True,
    }
    path = _write_state(run_dir, "quality_gate", state)
    return _result(state, role="reviewer", checks=["ffprobe_passed", "full_decode_passed", "audio_qa_passed"], files=[path, qa_path])


def run_package_product_stage(
    ctx: dict[str, Any],
    *,
    run_dir_fn: Callable[[dict[str, Any]], Path],
    out_products: Path,
    emit_progress_fn: Callable[..., None],
    discover_media_tools_fn: Callable[[], Any],
) -> dict[str, Any]:
    """Package verified MP4, NLE sidecars, ZIP archive, manifest, visual evidence, and ledger binding."""
    run_dir = run_dir_fn(ctx)
    plan_state = _read_state(run_dir, "plan_script")
    narration_state = _read_state(run_dir, "synthesize_narration")
    compose_state = _read_state(run_dir, "compose_video")
    qa_state = _read_state(run_dir, "quality_gate")
    _cached_inventory: Any | None = None

    def _get_media_tools() -> tuple[Any | None, Any | None]:
        nonlocal _cached_inventory
        if _cached_inventory is None:
            _cached_inventory = discover_media_tools_fn()
        ff_tool = next((t for t in _cached_inventory.tools if t.tool_id == "ffmpeg"), None)
        fp_tool = next((t for t in _cached_inventory.tools if t.tool_id == "ffprobe"), None)
        return ff_tool, fp_tool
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
    first_plate = run_dir / "render" / "plate_01.png"
    if first_plate.is_file() and first_plate.stat().st_size > 0:
        shutil.copyfile(first_plate, cover_dst)
    else:
        try:
            ff_cover, _ = _get_media_tools()
            if ff_cover is not None:
                dur = float(qa_state.get("duration_seconds") or 0.0)
                # Seek past the 0.20s intro fade-in so fallback covers are properly lit.
                seek_sec = min(0.80, max(0.35, dur * 0.08)) if dur >= 1.0 else 0.0
                cover_cmd = [
                    ff_cover.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                ]
                if seek_sec > 0.0:
                    cover_cmd.extend(["-ss", f"{seek_sec:.3f}"])
                cover_cmd.extend([
                    "-i", str(video_dst), "-frames:v", "1", "-f", "image2", "-vcodec", "png", str(cover_dst),
                ])
                _run_ffmpeg(cover_cmd, timeout=60)
                if seek_sec > 0.0 and (not cover_dst.is_file() or cover_dst.stat().st_size == 0):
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
    # Backfill measured narration durations & timeline intervals so QA warning mapping
    # and NLE tools use true audio-aligned timing instead of the pre-TTS 5.0s placeholder.
    measured_segments = narration_state.get("segments") or []
    raw_sb_scenes = storyboard_doc.get("scenes") or []
    if len(measured_segments) == len(raw_sb_scenes):
        for sc_entry, seg in zip(raw_sb_scenes, measured_segments):
            if not isinstance(sc_entry, dict) or not isinstance(seg, dict):
                continue
            try:
                seg_start = round(float(seg.get("start_seconds", 0.0)), 3)
                seg_end = round(float(seg.get("end_seconds", seg_start)), 3)
                seg_dur = round(max(0.1, float(seg.get("duration_seconds", seg_end - seg_start))), 3)
            except (TypeError, ValueError):
                continue
            sc_entry["duration_seconds"] = seg_dur
            sc_entry["timeline_start_seconds"] = seg_start
            sc_entry["timeline_end_seconds"] = round(max(seg_start + 0.1, seg_end), 3)
    if scene_asset_facts:
        for s_idx, (sc_entry, fact) in enumerate(zip(raw_sb_scenes, scene_asset_facts), start=1):
            sc_entry["order"] = s_idx
            sc_entry["source_file"] = fact["name"]
        storyboard_doc["scene_assets"] = scene_asset_facts
    # Build grounded publish caption strictly from the actual script title, hook, and keywords.
    kw_pool: list[str] = []
    for sc in plan_state.get("scenes") or []:
        for kw in sc.get("highlight_keywords") or []:
            clean_kw = str(kw or "").strip().lstrip("#").replace(" ", "")[:14]
            if clean_kw and clean_kw not in kw_pool:
                kw_pool.append(clean_kw)
            if len(kw_pool) >= 5:
                break
        if len(kw_pool) >= 5:
            break
    hook_title = str((plan_state.get("scenes") or [{}])[0].get("title") or "").strip()
    hook_line = str((measured_segments[0].get("text") if measured_segments else "") or "").strip()
    caption_head = hook_title if hook_title else plan_state["topic"][:32]
    caption_tags = " ".join(f"#{tag}" for tag in (kw_pool[:4] or ["干货分享", "实用方法"]))
    grounded_caption = (
        f"{caption_head}\n{hook_line[:90]}\n{caption_tags}" if hook_line else f"{caption_head}\n{caption_tags}"
    )
    storyboard_doc["publish_caption"] = grounded_caption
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

        ff_vis, fp_vis = _get_media_tools()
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

    # Build deterministic multi-platform distribution pack & honest ROI attribution profile
    try:
        _dir_directives = compose_state.get("director_directives") if isinstance(compose_state.get("director_directives"), list) else []
        _emp_tokens: list[str] = []
        for _d in _dir_directives:
            if isinstance(_d, dict):
                for _tok in (_d.get("emphasis_tokens") or []):
                    if _tok and _tok not in _emp_tokens:
                        _emp_tokens.append(str(_tok))
        _qa_for_roi = qa_state if isinstance(qa_state, dict) else {}
        if "status" not in _qa_for_roi and _qa_for_roi.get("passed"):
            _qa_for_roi = {**_qa_for_roi, "status": "passed"}
        _dominant_tempo = str((_dir_directives[0] or {}).get("pacing_tempo") or "steady") if _dir_directives else "steady"
        distribution_pack = build_multi_platform_distribution_pack(
            topic=str(plan_state.get("topic") or plan_state.get("title") or ""),
            scenes=plan_state.get("scenes") if isinstance(plan_state.get("scenes"), list) else None,
            emphasis_tokens=_emp_tokens[:3],
            pacing_tempo=_dominant_tempo,
            color_grade=str(compose_state.get("color_grade") or "obsidian_gold"),
        )
        (product_dir / "distribution-pack.json").write_text(
            json.dumps(distribution_pack, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        style_roi_profile = build_style_roi_profile(
            compose_state,
            _qa_for_roi,
            subtitle_style=str(plan_state.get("subtitle_style") or ""),
        )
    except Exception:
        distribution_pack = {"schema": "muse.distribution_pack.v1", "channels": []}
        style_roi_profile = {"schema": "muse.style_roi_profile.v1"}

    # Auto-emit 3:4 & 4:3 dual covers + honest publish-manifest.json (non-blocking graceful fallback)
    dual_covers_info: dict[str, Any] = {"status": "skipped", "covers": {}, "spec_only": True}
    publish_manifest: dict[str, Any] = {"schema": "muse.publish_manifest.v1", "tasks": []}
    hyperframes_render_mode = "html_ready_fallback_pillow"
    try:
        from muse.hyperframes_motion import detect_headless_browser_mode
        from muse.multi_platform_publish import (
            build_publish_manifest,
            evaluate_platform_session_state,
            generate_dual_covers,
        )

        hyperframes_render_mode = str(detect_headless_browser_mode().get("render_mode") or "html_ready_fallback_pillow")
        _cover_src = cover_dst if cover_dst.is_file() else video_dst
        if _cover_src.is_file():
            dual_covers_info = generate_dual_covers(
                _cover_src,
                product_dir / "covers",
                title=str(plan_state.get("title") or plan_state.get("topic") or ""),
                subtitle=" · ".join(distribution_pack.get("emphasis_tokens") or [])[:32],
                color_grade=str(compose_state.get("color_grade") or "obsidian_gold"),
            )
        _cookies_dir = out_products.parent / "publish_cookies"
        _session_states = evaluate_platform_session_state(_cookies_dir)
        publish_manifest = build_publish_manifest(
            distribution_pack,
            video_path=video_dst,
            covers=dual_covers_info.get("covers") or {},
            session_states=_session_states,
            output_path=product_dir / "publish-manifest.json",
        )
    except Exception as _pub_exc:
        record_suppressed_error("one_click_video.auto_publish_bundle", _pub_exc)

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
        "publish_caption": grounded_caption,
        "distribution_pack": distribution_pack,
        "style_roi_profile": style_roi_profile,
        "dual_covers": dual_covers_info,
        "publish_manifest": publish_manifest,
        "hyperframes_render_mode": hyperframes_render_mode,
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
    path = _write_state(run_dir, "package_product", state)
    emit_progress_fn(
        "package_product",
        92,
        "成片 MP4 与工程 ZIP 打包及 SHA-256 校验完成",
        cache_hit=False,
    )
    return _result(state, role="operator", checks=["zip_crc_ok", "manifest_verified", "video_product_builder_verified"], files=[path, video_dst, zip_dst, manifest_dst])


def run_record_experience_stage(
    ctx: dict[str, Any],
    *,
    run_dir_fn: Callable[[dict[str, Any]], Path],
    data_dir: Path,
    emit_progress_fn: Callable[..., None],
) -> dict[str, Any]:
    """Write QA-verified video product outcome back to Agent Track memory and ResearchWiki."""
    run_dir = run_dir_fn(ctx)
    plan_state = _read_state(run_dir, "plan_script")
    qa_state = _read_state(run_dir, "quality_gate")
    pkg_state = _read_state(run_dir, "package_product")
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
    path = _write_state(run_dir, "record_experience", state)
    emit_progress_fn(
        "verify_and_done",
        100,
        "质量校验与经验回流全部完成",
        cache_hit=False,
    )
    return _result(state, role="researcher", checks=["agent_experience_saved", "wiki_node_recorded"], files=[path])
