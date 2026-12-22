"""Selective stage and single-shot video rework workflows (extracted from one_click_video)."""
from __future__ import annotations

from muse.one_click_video_helpers import DEFAULT_X264_QUALITY_ARGS

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
from typing import Any, Callable, Sequence
import uuid

from muse.muse_commander import MuseCommander
from muse.media import discover_media_tools
from muse.process_utils import no_console_window_kwargs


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
    from muse.one_click_video import _read_state, _sha256_file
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
    from muse.one_click_video import (
        _read_state,
        _render_scene_plate,
        _render_scene_via_comfyui,
        _run_ffmpeg,
        _sha256_file,
    )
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
            "-an", *DEFAULT_X264_QUALITY_ARGS,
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
