"""Shared Muse-native FFmpeg rendering, media QA and immutable product packaging.

This module contains no upstream Herk/Chengfeng code. Both adapters call these
small local primitives; TaskQueue and InitiativeStore remain the only workflow
and product-ledger authorities.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any, Callable


class VideoRenderError(RuntimeError):
    """A local render, verification or product-package operation failed."""


Runner = Callable[..., Any]


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_media_file(value: str | Path, label: str) -> Path:
    path = Path(value).expanduser()
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        raise VideoRenderError(f"{label} path must not contain symlinks")
    if not path.is_file():
        raise FileNotFoundError(f"{label} does not exist: {path}")
    return path.resolve(strict=True)


def safe_workspace_output_path(
    workspace: str | Path, candidate: str | Path, label: str = "output",
) -> Path:
    """Resolve a workspace output path while rejecting traversal and symlinked ancestors."""
    root = Path(workspace).resolve()
    raw = Path(candidate)
    if not raw.is_absolute():
        raw = root / raw
    try:
        relative = raw.relative_to(root)
    except ValueError as exc:
        raise VideoRenderError(f"{label} path is outside the Muse workspace") from exc
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise VideoRenderError(f"{label} path contains an unsafe component")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise VideoRenderError(f"{label} path contains a symlink")
    resolved = raw.resolve()
    if resolved == root or root not in resolved.parents:
        raise VideoRenderError(f"{label} path resolves outside the Muse workspace")
    return resolved


def _run(runner: Runner, argv: list[str], *, timeout: int) -> Any:
    try:
        return runner(
            argv, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise VideoRenderError(f"media command failed: {type(exc).__name__}: {exc}") from exc


def probe_media(ffprobe: str | None, runner: Runner, media: str | Path) -> dict[str, Any]:
    path = safe_media_file(media, "media")
    if not ffprobe:
        raise VideoRenderError("ffprobe is missing")
    result = _run(runner, [
        ffprobe, "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,codec_name,width,height,duration,avg_frame_rate,r_frame_rate",
        "-of", "json", str(path),
    ], timeout=60)
    if result.returncode != 0:
        raise VideoRenderError("ffprobe rejected the media")
    try:
        payload = json.loads(result.stdout)
        streams = payload["streams"]
        container_duration = float(payload["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise VideoRenderError("ffprobe returned incomplete media metadata") from exc
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    if video is None or audio is None or not math.isfinite(container_duration) or container_duration <= 0:
        raise VideoRenderError("media must contain valid video/audio streams and positive duration")
    # The edit timeline is the video stream, not the container's maximum stream
    # duration. AAC padding can make format.duration/audio.duration exceed the
    # actual video by one packet (e.g. 47 ms), otherwise creating an audio tail.
    try:
        video_duration = float(video.get("duration"))
        if not math.isfinite(video_duration) or video_duration <= 0:
            raise ValueError("invalid video duration")
    except (TypeError, ValueError):
        video_duration = container_duration
    audio_duration = None
    try:
        raw_audio_duration = audio.get("duration")
        audio_duration = float(raw_audio_duration) if raw_audio_duration is not None else None
        if audio_duration is not None and (not math.isfinite(audio_duration) or audio_duration <= 0):
            audio_duration = None
    except (TypeError, ValueError):
        audio_duration = None
    duration = video_duration
    raw_rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/0"
    frame_rate = 0.0
    try:
        numerator, denominator = (float(part) for part in str(raw_rate).split("/", 1))
        if denominator > 0 and numerator > 0:
            frame_rate = numerator / denominator
    except (TypeError, ValueError, ZeroDivisionError):
        frame_rate = 0.0
    return {
        "duration": duration, "container_duration": container_duration,
        "video_duration": video_duration, "audio_duration": audio_duration,
        "streams": streams, "video_stream": video,
        "audio_stream": audio, "frame_rate": frame_rate,
        "frame_duration_seconds": 1.0 / frame_rate if frame_rate > 0 else None,
    }

def merge_intervals(
    intervals: list[tuple[float, float]], duration: float, *, merge_gap_seconds: float = 0.04,
) -> list[tuple[float, float]]:
    bounded = sorted((max(0.0, float(a)), min(duration, float(b))) for a, b in intervals if b > a)
    merged: list[list[float]] = []
    for start, end in bounded:
        if end <= start:
            continue
        if merged and start <= merged[-1][1] + merge_gap_seconds:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def validate_non_overlapping_cuts(
    cuts: list[tuple[float, float]], duration: float, *, epsilon: float = 0.000001,
) -> list[tuple[float, float]]:
    normalized: list[tuple[float, float]] = []
    for start, end in cuts:
        if (
            isinstance(start, bool) or isinstance(end, bool)
            or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
            or not math.isfinite(float(start)) or not math.isfinite(float(end))
            or start < 0 or end <= start or end > duration + epsilon
        ):
            raise VideoRenderError("approved cut interval is invalid or outside the source duration")
        normalized.append((float(start), float(end)))
    normalized.sort()
    for previous, current in zip(normalized, normalized[1:]):
        if current[0] < previous[1] - epsilon:
            raise VideoRenderError("approved cut intervals overlap")
    return normalized



def keep_intervals(duration: float, cuts: list[tuple[float, float]], *, min_keep: float = 0.12) -> list[tuple[float, float]]:
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in merge_intervals(cuts, duration, merge_gap_seconds=0.0):
        if start - cursor >= min_keep:
            keep.append((cursor, start))
        cursor = max(cursor, end)
    if duration - cursor >= min_keep:
        keep.append((cursor, duration))
    if not keep:
        raise VideoRenderError("approved cuts would remove the entire video")
    return keep


def retime_segments(
    segments: list[dict[str, Any]], keep: list[tuple[float, float]], *, min_piece: float = 0.08,
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    offset = 0.0
    for keep_start, keep_end in keep:
        for segment in segments:
            start, end = float(segment["start"]), float(segment["end"])
            left, right = max(start, keep_start), min(end, keep_end)
            if right - left >= min_piece:
                result.append({
                    "start": round(offset + left - keep_start, 3),
                    "end": round(offset + right - keep_start, 3),
                    "text": str(segment["text"]).strip(),
                })
        offset += keep_end - keep_start
    result.sort(key=lambda item: (item["start"], item["end"]))
    return result


def retime_word_segments(
    segments: list[dict[str, Any]], keep: list[tuple[float, float]], *,
    max_chars: int = 16, max_seconds: float = 4.5,
) -> list[dict[str, Any]]:
    """Map whole ASR words onto the edited timeline; reject a cut through a word."""
    cues: list[dict[str, Any]] = []
    offset = 0.0
    for keep_start, keep_end in keep:
        for segment in segments:
            words = segment.get("words")
            if not isinstance(words, list) or not words:
                raise VideoRenderError("Herk subtitle remapping requires word-level ASR timestamps")
            selected: list[tuple[float, float, str]] = []
            for word in words:
                start, end, text = word.get("start"), word.get("end"), str(word.get("text", ""))
                if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
                    raise VideoRenderError("ASR word timestamp is missing or invalid")
                if end <= keep_start or start >= keep_end:
                    continue
                if start < keep_start - 0.001 or end > keep_end + 0.001:
                    raise VideoRenderError("approved cut boundary bisects an ASR word")
                if end > start and text.strip():
                    selected.append((float(start), float(end), text))
            selected.sort(key=lambda item: (item[0], item[1]))
            chunk_text = ""
            chunk_start: float | None = None
            chunk_end: float | None = None
            for start, end, text in selected:
                if chunk_text and (
                    len(chunk_text) + len(text) > max_chars
                    or end - float(chunk_start) > max_seconds
                    or chunk_text.rstrip().endswith(("。", "！", "？", "；", ".", "!", "?"))
                ):
                    cues.append({
                        "start": round(offset + float(chunk_start) - keep_start, 3),
                        "end": round(offset + float(chunk_end) - keep_start, 3),
                        "text": chunk_text,
                    })
                    chunk_text, chunk_start, chunk_end = "", None, None
                if chunk_start is None:
                    chunk_start = start
                chunk_text += text
                chunk_end = end
            if chunk_text and chunk_start is not None and chunk_end is not None:
                cues.append({
                    "start": round(offset + chunk_start - keep_start, 3),
                    "end": round(offset + chunk_end - keep_start, 3),
                    "text": chunk_text,
                })
        offset += keep_end - keep_start
    cues.sort(key=lambda item: (item["start"], item["end"]))
    return cues


def write_srt(path: str | Path, segments: list[dict[str, Any]]) -> int:
    target = Path(path)
    cues: list[str] = []

    def stamp(value: float) -> str:
        milliseconds = max(0, int(round(value * 1000)))
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        seconds, millis = divmod(remainder, 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    for item in segments:
        start, end, text = float(item["start"]), float(item["end"]), str(item["text"]).strip()
        if text and end > start:
            cues.append(f"{len(cues) + 1}\n{stamp(start)} --> {stamp(end)}\n{text}")
    if not cues:
        raise VideoRenderError("approved transcript produced no valid subtitle cues")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text("\n\n".join(cues) + "\n", encoding="utf-8-sig", newline="\n")
    os.replace(temporary, target)
    return len(cues)


def verify_video(
    input_video: str | Path, output_video: str | Path, *,
    ffmpeg: str | None, ffprobe: str | None, runner: Runner = subprocess.run,
    max_av_delta_seconds: float = 0.25, expected_duration_seconds: float | None = None,
    duration_tolerance_seconds: float | None = None,
    subtitle_segments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    source = safe_media_file(input_video, "source video")
    output = safe_media_file(output_video, "rendered video")
    if not ffmpeg:
        raise VideoRenderError("ffmpeg is missing")
    source_info = probe_media(ffprobe, runner, source)
    output_info = probe_media(ffprobe, runner, output)
    video_stream, audio_stream = output_info["video_stream"], output_info["audio_stream"]
    video_duration = float(video_stream.get("duration") or output_info["duration"])
    audio_duration = float(audio_stream.get("duration") or output_info["duration"])
    av_delta = abs(video_duration - audio_duration)
    if av_delta > max_av_delta_seconds + 1e-9:
        raise VideoRenderError(
            f"audio/video duration delta exceeds {max_av_delta_seconds * 1000:.3f} ms: {av_delta:.3f}s"
        )
    duration_error = None
    if expected_duration_seconds is not None:
        duration_error = abs(output_info["duration"] - expected_duration_seconds)
        if duration_tolerance_seconds is None or duration_error > duration_tolerance_seconds + 1e-9:
            raise VideoRenderError(
                f"rendered duration differs from expected by {duration_error:.3f}s "
                f"(limit {duration_tolerance_seconds if duration_tolerance_seconds is not None else 'N/A'}s)"
            )
    decode = _run(runner, [
        ffmpeg, "-nostdin", "-v", "error", "-i", str(output), "-f", "null", "-",
    ], timeout=1200)
    if decode.returncode != 0 or (decode.stderr or "").strip():
        raise VideoRenderError("full-file FFmpeg decode reported errors")
    cues = subtitle_segments or []
    output_duration = output_info["duration"]
    out_of_bounds = sum(
        1 for cue in cues
        if float(cue["start"]) < -0.001 or float(cue["end"]) > output_duration + 0.001
        or float(cue["end"]) <= float(cue["start"])
    )
    if out_of_bounds:
        raise VideoRenderError("subtitle cues exceed the edited timeline")
    return {
        "status": "passed",
        "ffprobe": {
            "input_duration_seconds": source_info["duration"],
            "output_duration_seconds": output_info["duration"],
            "video_codec": video_stream.get("codec_name"),
            "audio_codec": audio_stream.get("codec_name"),
            "width": video_stream.get("width"), "height": video_stream.get("height"),
            "frame_rate": output_info["frame_rate"],
            "frame_duration_seconds": output_info["frame_duration_seconds"],
        },
        "audio_video_duration_delta_seconds": round(av_delta, 6),
        "audio_video_tolerance_seconds": max_av_delta_seconds,
        "audio_video_within_tolerance": av_delta <= max_av_delta_seconds + 1e-9,
        "duration_reduction_seconds": round(source_info["duration"] - output_info["duration"], 6),
        "duration_error_seconds": round(duration_error, 6) if duration_error is not None else None,
        "duration_tolerance_seconds": duration_tolerance_seconds,
        "full_decode": "passed",
        "subtitle_timing": "word_timestamp_mapped" if cues else "timestamped_sidecar_and_burned_track",
    }


def render_video_segments(
    input_video: str | Path, output_video: str | Path, *,
    ffmpeg: str | None, ffprobe: str | None, cuts: list[tuple[float, float]],
    subtitle_segments: list[dict[str, Any]], runner: Runner = subprocess.run,
    audio_fade_ms: int = 0, max_av_delta_seconds: float = 0.25,
    enforce_one_frame_duration: bool = False,
) -> dict[str, Any]:
    source = safe_media_file(input_video, "source video")
    if not ffmpeg or not ffprobe:
        raise VideoRenderError("ffmpeg and ffprobe are required for rendering")
    source_info = probe_media(ffprobe, runner, source)
    duration = source_info["duration"]
    normalized_cuts = validate_non_overlapping_cuts(cuts, duration)
    keep = keep_intervals(duration, normalized_cuts)
    retimed = list(subtitle_segments)
    output = Path(output_video).expanduser()
    if output.is_symlink() or output.exists():
        raise VideoRenderError("render output already exists; use the idempotent recovery path")
    output.parent.mkdir(parents=True, exist_ok=True)
    subtitle = output.with_name("subtitles.srt")
    cue_count = write_srt(subtitle, retimed)
    filters: list[str] = []
    labels: list[str] = []
    fade_seconds = max(0.0, min(0.03, audio_fade_ms / 1000.0))
    for index, (start, end) in enumerate(keep):
        segment_duration = end - start
        filters.append(f"[0:v]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS[v{index}]")
        audio_filter = f"[0:a]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS"
        if fade_seconds > 0 and segment_duration > 2 * fade_seconds:
            if start > 0.001:
                audio_filter += f",afade=t=in:st=0:d={fade_seconds:.6f}"
            if end < duration - 0.001:
                fade_out_start = max(0.0, segment_duration - fade_seconds)
                audio_filter += f",afade=t=out:st={fade_out_start:.6f}:d={fade_seconds:.6f}"
        filters.append(audio_filter + f"[a{index}]")
        labels.append(f"[v{index}][a{index}]")
    filters.append("".join(labels) + f"concat=n={len(keep)}:v=1:a=1[vcat][acat]")
    subtitle_path = subtitle.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")
    filters.append(f"[vcat]subtitles=filename='{subtitle_path}':charenc=UTF-8[vout]")
    partial = output.with_name(output.stem + ".partial" + output.suffix)
    if partial.is_symlink():
        raise VideoRenderError("partial render path must not be a symlink")
    if partial.exists():
        partial.unlink()
    try:
        result = _run(runner, [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(source), "-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "[acat]", "-c:v", "libx264", "-preset", "medium",
            "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(partial),
        ], timeout=1800)
        if result.returncode != 0 or not partial.is_file() or partial.stat().st_size <= 1024:
            raise VideoRenderError("FFmpeg render failed: " + str((result.stderr or "")[-1000:]))
        expected = sum(end - start for start, end in keep)
        # One-frame acceptance is based on the actual encoded output rate, not
        # the source rate or a fixed 40 ms constant (important for VFR inputs).
        output_info = probe_media(ffprobe, runner, partial)
        frame_tolerance = output_info["frame_duration_seconds"] if enforce_one_frame_duration else None
        if enforce_one_frame_duration and (frame_tolerance is None or frame_tolerance <= 0):
            raise VideoRenderError("rendered output frame rate is unavailable for one-frame QA")
        qa = verify_video(
            source, partial, ffmpeg=ffmpeg, ffprobe=ffprobe, runner=runner,
            max_av_delta_seconds=frame_tolerance if frame_tolerance is not None else max_av_delta_seconds,
            expected_duration_seconds=expected if enforce_one_frame_duration else None,
            duration_tolerance_seconds=frame_tolerance,
            subtitle_segments=retimed,
        )
        os.replace(partial, output)
        qa["subtitle_cue_count"] = cue_count
        qa["subtitle_max_end_seconds"] = max((float(item["end"]) for item in retimed), default=0.0)
        return {
            "status": "completed", "video_path": str(output), "video_sha256": sha256_file(output),
            "subtitle_path": str(subtitle), "subtitle_sha256": sha256_file(subtitle),
            "cut_intervals": normalized_cuts, "keep_intervals": keep,
            "retimed_segments": retimed, "qa": qa,
        }
    except Exception:
        partial.unlink(missing_ok=True)
        if subtitle.exists() and not subtitle.is_symlink():
            subtitle.unlink(missing_ok=True)
        raise


def finalize_product_package(
    staging_dir: str | Path, product_dir: str | Path, *, manifest_base: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    staging, product = Path(staging_dir), Path(product_dir)
    if staging.is_symlink() or product.is_symlink():
        raise VideoRenderError("product staging and destination must not be symlinks")
    if staging.exists():
        if not staging.is_dir():
            raise VideoRenderError("product staging path is not a directory")
        if any(item.is_symlink() for item in staging.iterdir()):
            raise VideoRenderError("product staging contains a symlink")
    else:
        staging.mkdir(parents=True, exist_ok=False)
    product.parent.mkdir(parents=True, exist_ok=True)
    packaged = sorted(
        item for item in staging.iterdir()
        if item.is_file() and not item.is_symlink() and item.name not in {"manifest.json", "product.zip"}
    )
    if not packaged:
        raise VideoRenderError("product package has no files")
    archive_path = staging / "product.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in packaged:
            archive.write(item, item.name)
    files = {item.name: sha256_file(item) for item in packaged}
    files["product.zip"] = sha256_file(archive_path)
    manifest = {**manifest_base, "files": files}
    manifest_path = staging / "manifest.json"
    temporary = staging / "manifest.json.tmp"
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, manifest_path)
    verify_product_package(staging)
    if product.exists():
        existing_manifest, existing_files = verify_product_package(product)
        if (
            existing_manifest.get("task_id") != manifest.get("task_id")
            or existing_files != files
        ):
            shutil.rmtree(staging)
            raise VideoRenderError("existing immutable product version does not match this task")
        shutil.rmtree(staging)
        return existing_manifest, existing_files
    os.replace(staging, product)
    return verify_product_package(product)


def verify_product_package(product_dir: str | Path) -> tuple[dict[str, Any], dict[str, str]]:
    root = Path(product_dir)
    if root.is_symlink() or not root.is_dir():
        raise VideoRenderError("product directory is missing or unsafe")
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise VideoRenderError("product manifest is missing or unsafe")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        declared = manifest["files"]
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise VideoRenderError("product manifest is unreadable") from exc
    if not isinstance(declared, dict) or "product.zip" not in declared:
        raise VideoRenderError("product manifest file hashes are incomplete")
    actual: dict[str, str] = {}
    for name, expected in declared.items():
        if not isinstance(name, str) or Path(name).name != name or name in {"manifest.json", "manifest.json.tmp"}:
            raise VideoRenderError("product manifest contains an unsafe file name")
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise VideoRenderError(f"product file is missing or unsafe: {name}")
        actual[name] = sha256_file(path)
        if actual[name] != expected:
            raise VideoRenderError(f"product SHA-256 mismatch: {name}")
    archive_path = root / "product.zip"
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            if archive.testzip() is not None:
                raise VideoRenderError("product ZIP CRC check failed")
            members = set(archive.namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        raise VideoRenderError("product ZIP is invalid") from exc
    expected_members = set(declared) - {"product.zip"}
    if members != expected_members:
        raise VideoRenderError("product ZIP member set does not match the manifest")
    return manifest, actual
