"""Extracted pure/environment helper functions for `muse.one_click_video`.

Keeps `one_click_video.py` focused on pipeline orchestration while preserving
100% public & internal symbol re-exports.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error
from muse.process_utils import no_console_window_kwargs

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

_ENCODER_PROBE_CACHE: dict[tuple[str, ...], bool] = {}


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


def _build_balanced_srt_fallback(
    timed_segments: Sequence[dict[str, Any]],
    *,
    max_chars: int = 24,
) -> tuple[str, int]:
    """Split long narration segments into readable, non-overlapping SRT cues in pure Python."""
    try:
        from muse.video_hyperfusion_engine import _split_segment_chunks_cached, split_cjk_balanced_lines
    except Exception:
        return build_srt_from_segments(timed_segments), len(timed_segments)

    chunk_limit = max(8.0, float(max_chars))
    lines: list[str] = []
    cue_index = 0
    prev_end_ms = 0
    for seg in timed_segments:
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        start_ms = max(prev_end_ms, int(round(float(seg["start_seconds"]) * 1000)))
        end_ms = max(start_ms + 100, int(round(float(seg["end_seconds"]) * 1000)))
        chunks, weights, total_w = _split_segment_chunks_cached(text, chunk_limit)
        if not chunks:
            continue
        span_ms = end_ms - start_ms
        cursor_ms = start_ms
        last_idx = len(chunks) - 1
        for idx, chunk in enumerate(chunks):
            if idx == last_idx:
                cue_end_ms = end_ms
            else:
                share = (weights[idx] / total_w) if total_w > 0 else (1.0 / len(chunks))
                cue_end_ms = min(end_ms - (last_idx - idx) * 80, max(cursor_ms + 80, int(round(cursor_ms + span_ms * share))))
            wrapped = split_cjk_balanced_lines(chunk, max_units_per_line=min(chunk_limit, 18.0), max_lines=2)
            cue_text = "\n".join(wrapped) if wrapped else chunk
            cue_index += 1
            lines.append(str(cue_index))
            lines.append(f"{_format_srt_timestamp(cursor_ms / 1000.0)} --> {_format_srt_timestamp(cue_end_ms / 1000.0)}")
            lines.append(cue_text)
            lines.append("")
            cursor_ms = cue_end_ms
        prev_end_ms = end_ms
    if cue_index == 0:
        return build_srt_from_segments(timed_segments), len(timed_segments)
    return "\n".join(lines), cue_index


def build_srt_with_rust(
    timed_segments: Sequence[dict[str, Any]],
    *,
    max_chars: int = 24,
    max_duration_ms: int = 4000,
    cli_path: str | Path | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build deterministic non-overlapping SRT via Rust `skill.subtitle.timeline` with balanced fallback."""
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
    fb_srt, fb_cue_count = _build_balanced_srt_fallback(timed_segments, max_chars=max_chars)
    return fb_srt, {
        "backend": "python_fallback",
        "fallback_reason": str(res.get("error", "rust_cli_unavailable")),
        "skill_id": "skill.subtitle.timeline",
        "cue_count": fb_cue_count,
    }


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


# Explicit Rec.709 signaling prevents BT.601/BT.709 color drift and washed-out skin tones
# across QuickTime, Safari, Chrome, and Douyin/Xiaohongshu transcoding pipelines.
BT709_COLOR_TAGS: tuple[str, ...] = (
    "-colorspace", "bt709",
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-color_range", "tv",
)

# Dark-scene-biased adaptive quantization (aq-mode=3) eliminates banding in obsidian/night
# frames while keeping crisp CJK subtitle edges and fine UI typography intact.
DEFAULT_X264_QUALITY_ARGS: tuple[str, ...] = (
    "-c:v", "libx264", "-preset", "medium", "-crf", "17",
    "-profile:v", "high", "-level:v", "4.1",
    "-x264-params", "aq-mode=3:aq-strength=0.95:deblock=-1,-1:psy-rd=1.0,0.15:ref=3:bframes=3",
    *BT709_COLOR_TAGS,
)


def _is_gpu_busy(workspace: Path | None) -> bool:
    if workspace is None:
        return False
    try:
        from muse.gpu_resources import GpuResourceCoordinator

        coord = GpuResourceCoordinator(Path(workspace) / "data" / "gpu-resources.sqlite3")
        return coord.active_lease() is not None
    except Exception as exc:
        record_suppressed_error("one_click_video.probe_gpu_busy", exc)
        return False


def select_one_click_video_encoder(
    ffmpeg_exe: str,
    ffprobe_exe: str | None,
    *,
    preference: str = "auto",
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Process-cached adaptive hardware/CPU encoder selection (h264_amf -> h264_vaapi -> libx264)."""
    pref = str(preference or "auto").strip().lower()
    if pref not in {"auto", "h264_amf", "h264_vaapi", "libx264"}:
        pref = "auto"

    import os as _os
    import sys as _sys

    is_linux = _sys.platform.startswith("linux")
    gpu_busy: bool | None = None

    def _gpu_busy_cached() -> bool:
        nonlocal gpu_busy
        if gpu_busy is None:
            gpu_busy = _is_gpu_busy(workspace)
        return gpu_busy

    # Skip AMF probe on Linux auto-mode so we jump straight to VAAPI without wasting up to 15s.
    if ffprobe_exe and (pref == "h264_amf" or (pref == "auto" and not is_linux)):
        cache_key = (str(ffmpeg_exe), str(ffprobe_exe), "h264_amf")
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

        if amf_ready and not _gpu_busy_cached():
            return {
                "encoder": "h264_amf",
                "vcodec_args": [
                    "-c:v", "h264_amf", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22",
                    "-profile:v", "high", "-level:v", "4.1", "-quality", "quality",
                    *BT709_COLOR_TAGS,
                ],
                "pix_fmt": "nv12",
                "hardware_accelerated": True,
            }

    if pref in {"auto", "h264_vaapi"} and ffprobe_exe and is_linux:
        vaapi_device = _os.environ.get("MUSE_VAAPI_DEVICE") or "/dev/dri/renderD128"
        if Path(vaapi_device).exists():
            vaapi_key = (str(ffmpeg_exe), str(ffprobe_exe), f"h264_vaapi:{vaapi_device}")
            vaapi_ready = _ENCODER_PROBE_CACHE.get(vaapi_key)
            if vaapi_ready is None:
                try:
                    from muse.video_capabilities import probe_ffmpeg_encoder

                    obs = probe_ffmpeg_encoder(
                        ffmpeg_exe, ffprobe_exe, "h264_vaapi",
                        timeout_seconds=15, vaapi_device=vaapi_device,
                    )
                    vaapi_ready = bool(obs.get("ready"))
                except Exception as exc:
                    record_suppressed_error("one_click_video.probe_vaapi_encoder", exc)
                    vaapi_ready = False
                _ENCODER_PROBE_CACHE[vaapi_key] = vaapi_ready
            if vaapi_ready and not _gpu_busy_cached():
                return {
                    "encoder": "h264_vaapi",
                    "vcodec_args": [
                        "-c:v", "h264_vaapi", "-qp", "19",
                        "-profile:v", "high", "-level:v", "4.1",
                        *BT709_COLOR_TAGS,
                    ],
                    "pix_fmt": "nv12",
                    "vaapi_device": vaapi_device,
                    "hardware_accelerated": True,
                }

    return {
        "encoder": "libx264",
        "vcodec_args": list(DEFAULT_X264_QUALITY_ARGS),
        "pix_fmt": "yuv420p",
        "hardware_accelerated": False,
    }
