"""Read-only Wan 2.1 tier evaluation and video generation telemetry extracted from one_click_video."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error
from muse.hashing import sha256_file as _sha256_file
from muse.video_comfy_wan_bridge import probe_comfyui_shot_source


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
    probe_fn: Any = None,
) -> dict[str, Any]:
    """Read-only, path-redacted telemetry combining live ComfyUI GPU/VRAM probe with persisted video runs."""
    ws = Path(workspace_root).resolve()
    probe = (probe_fn or probe_comfyui_shot_source)(comfyui_endpoint, timeout_seconds=1.5)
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
            narration_path = pdir / "synthesize_narration.json"
            narration_data = json.loads(narration_path.read_text(encoding="utf-8")) if narration_path.is_file() else {}
            narration_segments = narration_data.get("segments") or []
            segment_by_id = {
                str(segment.get("scene_id")): segment
                for segment in narration_segments
                if isinstance(segment, dict) and segment.get("scene_id")
            }
            latest_timeline = next(
                (
                    record for record in reversed(reworks_raw if isinstance(reworks_raw, list) else [])
                    if isinstance(record, dict)
                    and record.get("revision_type") == "subtitle_timeline"
                    and record.get("execution_status") == "succeeded"
                ),
                None,
            )
            latest_subtitles = {
                str(item.get("scene_id")): str(item.get("subtitle_text") or "")
                for item in (latest_timeline or {}).get("timeline_subtitles", [])
                if isinstance(item, dict) and item.get("scene_id")
            }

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
                timed = segment_by_id.get(sid) or {}
                shots.append({
                    "scene_id": sid,
                    "scene_name": str(sc.get("title") or sid),
                    "start_seconds": timed.get("start_seconds"),
                    "end_seconds": timed.get("end_seconds"),
                    "duration_seconds": timed.get("duration_seconds"),
                    "narration_text": str(timed.get("text") or ""),
                    "subtitle_text": latest_subtitles.get(sid, str(timed.get("text") or "")),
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
                    "revision_type": r.get("revision_type") or "single_shot",
                    "edited_scene_count": r.get("edited_scene_count"),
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
                    "untouched_scene_count": len(untouched_map) if isinstance(untouched_map, dict) else int(r.get("untouched_scene_count") or 0),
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
