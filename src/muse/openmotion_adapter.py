"""Export Muse timelines as portable OpenMotion/HyperFrames projects.

This adapter writes native HTML and relative media assets. It does not install,
launch, authenticate with, or call the OpenMotion Cloud service.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
import shutil
from pathlib import Path
from typing import Any


TARGET_HYPERFRAMES_VERSION = "0.9.7"
GSAP_RUNTIME_VERSION = "3.15.0"
GSAP_RUNTIME_SHA256 = "92bb9a96476f983d212a2bc4f54c889039c1696dd4461d40a736860938570fbb"
GSAP_RUNTIME_PATH = Path(__file__).resolve().parent / "assets" / "openmotion" / "gsap.min.js"
GSAP_LICENSE_PATH = Path(__file__).resolve().parent / "assets" / "openmotion" / "GSAP-LICENSE.txt"
_ALLOWED_AUDIO_KINDS = {"program", "narration", "dialogue", "music", "ambience", "sfx"}


class OpenMotionExportError(ValueError):
    """A portable OpenMotion project could not be exported safely."""


def _number(value: Any, field: str, *, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OpenMotionExportError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or number < minimum:
        raise OpenMotionExportError(f"{field} must be finite and >= {minimum}")
    return number


def _safe_source(value: Any) -> Path:
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise OpenMotionExportError("media source must be a non-empty path")
    source = Path(value).expanduser()
    for candidate in (source, *source.parents):
        if candidate.exists() and candidate.is_symlink():
            raise OpenMotionExportError("media source paths may not traverse symlinks")
    if not source.is_file():
        raise OpenMotionExportError("media source must be a regular file")
    return source.resolve(strict=True)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_asset(source: Path, assets_dir: Path, index: int) -> tuple[str, str]:
    suffix = source.suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        raise OpenMotionExportError("media source must have a simple file extension")
    before = _sha256_file(source)
    name = f"asset-{index:04d}-{before[:12]}{suffix}"
    target = assets_dir / name
    shutil.copy2(source, target)
    after = _sha256_file(target)
    if before != after:
        target.unlink(missing_ok=True)
        raise OpenMotionExportError("media source changed while it was copied")
    return f"assets/{name}", after


def _copy_gsap_runtime(
    assets_dir: Path,
    manifest_assets: list[dict[str, Any]],
) -> str:
    runtime_source = _safe_source(GSAP_RUNTIME_PATH)
    license_source = _safe_source(GSAP_LICENSE_PATH)
    if _sha256_file(runtime_source) != GSAP_RUNTIME_SHA256:
        raise OpenMotionExportError(
            "pinned GSAP runtime SHA-256 mismatch; refusing an unverified transition runtime"
        )
    license_text = license_source.read_text(encoding="utf-8-sig")
    if "gsap.com/standard-license" not in license_text:
        raise OpenMotionExportError("GSAP license notice is missing its upstream license URL")

    vendor_dir = assets_dir / "vendor"
    vendor_dir.mkdir(parents=True, exist_ok=True)
    runtime_target = vendor_dir / "gsap.min.js"
    license_target = vendor_dir / "GSAP-LICENSE.txt"
    shutil.copy2(runtime_source, runtime_target)
    shutil.copy2(license_source, license_target)
    runtime_hash = _sha256_file(runtime_target)
    license_hash = _sha256_file(license_target)
    if runtime_hash != GSAP_RUNTIME_SHA256:
        raise OpenMotionExportError("bundled GSAP runtime changed while it was copied")
    manifest_assets.extend([
        {
            "role": "runtime",
            "id": "gsap-runtime",
            "source_name": runtime_source.name,
            "asset": "assets/vendor/gsap.min.js",
            "sha256": runtime_hash,
            "bytes": runtime_target.stat().st_size,
            "version": GSAP_RUNTIME_VERSION,
            "license": "GSAP Standard No-Charge License",
        },
        {
            "role": "license",
            "id": "gsap-license",
            "source_name": license_source.name,
            "asset": "assets/vendor/GSAP-LICENSE.txt",
            "sha256": license_hash,
            "bytes": license_target.stat().st_size,
        },
    ])
    return "assets/vendor/gsap.min.js"


def _allocate_lanes(intervals: list[tuple[float, float]]) -> tuple[list[int], int]:
    """Assign intervals to the lowest lane with no temporal overlap."""
    lane_ends: list[float] = []
    assignments = [0] * len(intervals)
    order = sorted(
        range(len(intervals)),
        key=lambda index: (intervals[index][0], intervals[index][1], index),
    )
    for index in order:
        start, end = intervals[index]
        lane = next(
            (number for number, lane_end in enumerate(lane_ends) if lane_end <= start + 0.000001),
            len(lane_ends),
        )
        if lane == len(lane_ends):
            lane_ends.append(end)
        else:
            lane_ends[lane] = end
        assignments[index] = lane
    return assignments, len(lane_ends)


def _build_transitions(shots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if shots and shots[0]["transition_in_seconds"] > 0:
        raise OpenMotionExportError("the first shot cannot declare a transition-in without a preceding shot")
    if shots and shots[-1]["transition_out_seconds"] > 0:
        raise OpenMotionExportError("the final shot cannot declare a transition-out without a following shot")

    transitions: list[dict[str, Any]] = []
    participating_ids: set[str] = set()
    for previous, current in zip(shots, shots[1:]):
        overlap = previous["at"] + previous["duration"] - current["at"]
        requested = (
            previous["transition_out_seconds"] > 0
            or current["transition_in_seconds"] > 0
            or previous["transition_label"] is not None
            or current["transition_label"] is not None
        )
        if not requested:
            continue
        if overlap <= 0:
            raise OpenMotionExportError("a visual transition requires overlapping adjacent shots")
        previous_out = previous["transition_out_seconds"]
        current_in = current["transition_in_seconds"]
        if (
            previous_out <= 0
            or current_in <= 0
            or not math.isclose(previous_out, overlap, rel_tol=0, abs_tol=0.001)
            or not math.isclose(current_in, overlap, rel_tol=0, abs_tol=0.001)
        ):
            raise OpenMotionExportError(
                "crossfade transition-in/out values must both equal the actual adjacent-shot overlap"
            )
        label = current["transition_label"] or previous["transition_label"] or "crossfade"
        if label.casefold() != "crossfade":
            raise OpenMotionExportError("only the verified crossfade transition type is currently supported")
        if (
            previous["transition_label"] is not None
            and current["transition_label"] is not None
            and previous["transition_label"].casefold() != current["transition_label"].casefold()
        ):
            raise OpenMotionExportError("adjacent shots declare conflicting transition labels")
        transitions.append({
            "from_shot_id": previous["id"],
            "to_shot_id": current["id"],
            "type": "crossfade",
            "implementation": "gsap_opacity",
            "label": label,
            "start_seconds": current["at"],
            "duration_seconds": overlap,
            "overlap_seconds": overlap,
        })
        participating_ids.update((previous["id"], current["id"]))

    for shot in shots:
        if shot["transition_label"] is not None and shot["id"] not in participating_ids:
            raise OpenMotionExportError("transition label is not attached to a valid overlapping shot pair")
    return transitions


def _markdown_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def export_openmotion_project(
    output_dir: str | Path,
    *,
    shots: list[dict[str, Any]],
    audio_tracks: list[dict[str, Any]] | None = None,
    title_cues: list[dict[str, Any]] | None = None,
    title: str = "Muse Film",
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
) -> dict[str, Any]:
    """Create a native HyperFrames folder with index.html, assets and Motion.md."""
    audio_tracks = [] if audio_tracks is None else audio_tracks
    title_cues = [] if title_cues is None else title_cues
    if not isinstance(shots, list) or not 1 <= len(shots) <= 100:
        raise OpenMotionExportError("shots must contain between 1 and 100 entries")
    if not isinstance(audio_tracks, list) or len(audio_tracks) > 100:
        raise OpenMotionExportError("audio_tracks must contain at most 100 entries")
    if not isinstance(title_cues, list) or len(title_cues) > 500:
        raise OpenMotionExportError("title_cues must contain at most 500 entries")
    for field, value, minimum, maximum in (
        ("width", width, 320, 7680),
        ("height", height, 320, 7680),
        ("fps", fps, 1, 120),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise OpenMotionExportError(f"{field} must be an integer in [{minimum}, {maximum}]")
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise OpenMotionExportError("title must be a non-empty string of at most 160 characters")

    prepared_shots: list[dict[str, Any]] = []
    duration_end = 0.0
    seen_ids: set[str] = set()
    for index, item in enumerate(shots, start=1):
        if not isinstance(item, dict):
            raise OpenMotionExportError("each shot must be an object")
        source = _safe_source(item.get("source"))
        start = _number(item.get("at"), "shot.at")
        duration = _number(item.get("duration"), "shot.duration", minimum=0.001)
        media_start = _number(item.get("in_point", 0), "shot.in_point")
        shot_id = item.get("id", f"shot-{index:03d}")
        if not isinstance(shot_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", shot_id):
            raise OpenMotionExportError("shot id contains unsupported characters")
        if shot_id in seen_ids:
            raise OpenMotionExportError("shot ids must be unique")
        seen_ids.add(shot_id)
        volume = _number(item.get("volume", 1.0), "shot.volume")
        if volume > 3.98:
            raise OpenMotionExportError("shot.volume must be <= 3.98 for HyperFrames")
        shot_title = item.get("title")
        if shot_title is not None and (not isinstance(shot_title, str) or len(shot_title) > 200):
            raise OpenMotionExportError("shot title must be a string of at most 200 characters")
        transition_label = item.get("transition_label")
        if transition_label is not None and (
            not isinstance(transition_label, str)
            or not transition_label.strip()
            or len(transition_label) > 80
        ):
            raise OpenMotionExportError("shot transition_label must contain 1-80 characters")
        transition_in = _number(item.get("transition_in_seconds", 0), "shot.transition_in_seconds")
        transition_out = _number(item.get("transition_out_seconds", 0), "shot.transition_out_seconds")
        if transition_in > duration or transition_out > duration:
            raise OpenMotionExportError("shot transition duration cannot exceed its clip duration")
        prepared_shots.append({
            "id": shot_id,
            "source": source,
            "at": start,
            "duration": duration,
            "in_point": media_start,
            "volume": volume,
            "title": shot_title,
            "transition_label": transition_label,
            "transition_in_seconds": transition_in,
            "transition_out_seconds": transition_out,
        })
        duration_end = max(duration_end, start + duration)

    if any(
        current["at"] < previous["at"]
        for previous, current in zip(prepared_shots, prepared_shots[1:])
    ):
        raise OpenMotionExportError("shots must be supplied in non-decreasing timeline order")
    transitions = _build_transitions(prepared_shots)

    prepared_audio: list[dict[str, Any]] = []
    for index, item in enumerate(audio_tracks, start=1):
        if not isinstance(item, dict):
            raise OpenMotionExportError("each audio track must be an object")
        source = _safe_source(item.get("source"))
        start = _number(item.get("at"), "audio.at")
        duration = _number(item.get("duration"), "audio.duration", minimum=0.001)
        media_start = _number(item.get("in_point", 0), "audio.in_point")
        volume = _number(item.get("volume", 1.0), "audio.volume")
        kind = item.get("kind", "sfx")
        if kind not in _ALLOWED_AUDIO_KINDS:
            raise OpenMotionExportError("audio kind must be program, narration, dialogue, music, ambience or sfx")
        if volume > 3.98:
            raise OpenMotionExportError("audio.volume must be <= 3.98 for HyperFrames")
        prepared_audio.append({
            "id": f"audio-{index:03d}",
            "source": source,
            "kind": kind,
            "at": start,
            "duration": duration,
            "in_point": media_start,
            "volume": volume,
        })
        duration_end = max(duration_end, start + duration)

    prepared_cues: list[dict[str, Any]] = []
    for index, cue in enumerate(title_cues, start=1):
        if not isinstance(cue, dict) or set(cue) != {"start", "end", "text"}:
            raise OpenMotionExportError("title cue must contain only start, end and text")
        start = _number(cue.get("start"), "title_cue.start")
        end = _number(cue.get("end"), "title_cue.end")
        text = cue.get("text")
        if end <= start or not isinstance(text, str) or not text.strip() or len(text) > 200:
            raise OpenMotionExportError("title cue timing or text is invalid")
        prepared_cues.append({
            "id": f"caption-{index:03d}",
            "start": start,
            "end": end,
            "text": text.strip(),
        })
        duration_end = max(duration_end, end)

    for item in prepared_shots:
        if item["title"] is not None:
            prepared_cues.append({
                "id": f"shot-title-{item['id']}",
                "start": item["at"],
                "end": item["at"] + item["duration"],
                "text": item["title"],
            })

    video_lanes, video_lane_count = _allocate_lanes(
        [(item["at"], item["at"] + item["duration"]) for item in prepared_shots]
    )
    caption_lanes, caption_lane_count = _allocate_lanes(
        [(item["start"], item["end"]) for item in prepared_cues]
    )

    output = Path(output_dir).expanduser().absolute()
    if output.is_symlink():
        raise OpenMotionExportError("output directory must not be a symlink")
    for parent in (output.parent, *output.parent.parents):
        if parent.exists() and parent.is_symlink():
            raise OpenMotionExportError("output path may not traverse symlinks")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise OpenMotionExportError("output directory must be new or empty")
    output.mkdir(parents=True, exist_ok=True)
    assets_dir = output / "assets"
    assets_dir.mkdir(exist_ok=True)

    manifest_assets: list[dict[str, Any]] = []
    asset_index = 0
    video_markup: list[str] = []
    track_records: list[dict[str, Any]] = [
        {"index": lane, "kind": "footage"} for lane in range(video_lane_count)
    ]
    for index, (item, lane) in enumerate(zip(prepared_shots, video_lanes), start=1):
        asset_index += 1
        asset_ref, digest = _copy_asset(item["source"], assets_dir, asset_index)
        manifest_assets.append({
            "role": "footage",
            "id": item["id"],
            "source_name": item["source"].name,
            "asset": asset_ref,
            "sha256": digest,
            "bytes": (assets_dir / Path(asset_ref).name).stat().st_size,
        })
        sound_attrs = (
            f' data-has-audio="true" data-volume="{item["volume"]:.3f}"'
            if item["volume"] > 0 else " muted"
        )
        video_markup.append(
            f'<video id="video-{index:03d}" data-hf-id="video-{index:03d}" class="clip" '
            f'src="{html.escape(asset_ref, quote=True)}" data-start="{item["at"]:.3f}" '
            f'data-duration="{item["duration"]:.3f}" data-media-start="{item["in_point"]:.3f}" '
            f'data-track-index="{lane}"{sound_attrs} playsinline '
            f'style="position:absolute;inset:0;width:100%;height:100%;object-fit:contain;z-index:{index}"></video>'
        )

    caption_markup: list[str] = []
    caption_base = video_lane_count
    for item, lane in zip(prepared_cues, caption_lanes):
        track_index = caption_base + lane
        duration = item["end"] - item["start"]
        caption_id = item["id"]
        caption_markup.append(
            f'<div id="{html.escape(caption_id, quote=True)}" data-hf-id="{html.escape(caption_id, quote=True)}" '
            f'class="clip caption" data-start="{item["start"]:.3f}" data-duration="{duration:.3f}" '
            f'data-track-index="{track_index}" style="z-index:{track_index + 1}">'
            f'<span data-hf-id="{html.escape(caption_id, quote=True)}-text">{html.escape(item["text"])}</span></div>'
        )
    for lane in range(caption_lane_count):
        track_records.append({"index": caption_base + lane, "kind": "captions"})

    audio_base = caption_base + caption_lane_count
    audio_kinds = list(dict.fromkeys(item["kind"] for item in prepared_audio))
    audio_markup: list[str] = []
    audio_lane_cursor = audio_base
    for kind in audio_kinds:
        group = [item for item in prepared_audio if item["kind"] == kind]
        lanes, lane_count = _allocate_lanes(
            [(item["at"], item["at"] + item["duration"]) for item in group]
        )
        for lane in range(lane_count):
            track_records.append({"index": audio_lane_cursor + lane, "kind": kind})
        for item, lane in zip(group, lanes):
            item["track_index"] = audio_lane_cursor + lane
            asset_index += 1
            asset_ref, digest = _copy_asset(item["source"], assets_dir, asset_index)
            manifest_assets.append({
                "role": kind,
                "id": item["id"],
                "source_name": item["source"].name,
                "asset": asset_ref,
                "sha256": digest,
                "bytes": (assets_dir / Path(asset_ref).name).stat().st_size,
            })
            audio_markup.append(
                f'<audio id="{item["id"]}" data-hf-id="{item["id"]}" '
                f'src="{html.escape(asset_ref, quote=True)}" data-start="{item["at"]:.3f}" '
                f'data-duration="{item["duration"]:.3f}" data-media-start="{item["in_point"]:.3f}" '
                f'data-track-index="{item["track_index"]}" data-volume="{item["volume"]:.3f}"></audio>'
            )
        audio_lane_cursor += lane_count

    gsap_runtime_asset = _copy_gsap_runtime(assets_dir, manifest_assets) if transitions else None
    if duration_end <= 0:
        raise OpenMotionExportError("project duration must be positive")

    safe_title = html.escape(title, quote=True)
    gsap_script = ""
    no_timeline_attr = " data-no-timeline" if not transitions else ""
    if transitions:
        shot_dom_ids = {
            item["id"]: f"video-{index:03d}"
            for index, item in enumerate(prepared_shots, start=1)
        }
        timeline_lines = [
            '<script src="assets/vendor/gsap.min.js"></script>',
            "<script>",
            "const tl = gsap.timeline({ paused: true });",
            f'tl.to("#muse-main", {{ opacity: 1, duration: {duration_end:.3f}, ease: "none" }}, 0);',
        ]
        for transition in transitions:
            video_id = shot_dom_ids[transition["to_shot_id"]]
            timeline_lines.append(
                f'tl.fromTo("#{video_id}", {{ opacity: 0 }}, '
                f'{{ opacity: 1, duration: {transition["duration_seconds"]:.3f}, ease: "none" }}, '
                f'{transition["start_seconds"]:.3f});'
            )
        timeline_lines.extend([
            "window.__timelines = window.__timelines || {};",
            'window.__timelines["muse-main"] = tl;',
            "</script>",
        ])
        gsap_script = "\n".join(timeline_lines) + "\n"

    index_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width={width},height={height}">'
        f'<title>{safe_title}</title><style>'
        '*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#000}'
        'body{font-family:Arial,"Microsoft YaHei",sans-serif}.clip{visibility:hidden}'
        '.caption{position:absolute;inset:0;display:flex;align-items:flex-end;justify-content:center;'
        f'padding:0 7% {max(72, int(height * 0.10))}px;text-align:center;pointer-events:none}}'
        '.caption span{max-width:92%;padding:.24em .52em;color:#fff;font-weight:700;'
        f'font-size:{max(28, min(80, int(width * 0.043)))}px;line-height:1.28;'
        'text-shadow:0 3px 14px rgba(0,0,0,.95),0 1px 3px #000;background:rgba(0,0,0,.16);'
        'white-space:pre-wrap;overflow-wrap:anywhere}'
        '</style></head><body>'
        f'<div id="muse-main" data-composition-id="muse-main" data-start="0" '
        f'data-duration="{duration_end:.3f}" data-width="{width}" data-height="{height}"{no_timeline_attr} '
        f'style="position:relative;width:{width}px;height:{height}px;overflow:hidden;background:#000">'
        + "".join(video_markup) + "".join(caption_markup) + "".join(audio_markup)
        + '</div>' + gsap_script + '</body></html>\n'
    )
    index_path = output / "index.html"
    index_path.write_text(index_html, encoding="utf-8")

    project_config = {
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
        "paths": {
            "blocks": "compositions",
            "components": "compositions/components",
            "assets": "assets",
        },
        "media": {"autoProxy": True},
    }
    project_config_path = output / "hyperframes.json"
    project_config_path.write_text(
        json.dumps(project_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    motion_lines = [
        "# Motion",
        "",
        f"- Project: {_markdown_cell(title)}",
        "- Format: OpenMotion / HyperFrames native HTML composition",
        f"- Canvas: {width} × {height} at {fps} fps",
        f"- Duration: {duration_end:.3f} s",
        "- Render state: not rendered by Muse during export",
        "",
        "## Shots",
        "",
        "| ID | Start (s) | Duration (s) | Source in (s) | Track | Transition in (s) | Transition out (s) | Transition label |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for item, lane in zip(prepared_shots, video_lanes):
        motion_lines.append(
            f'| {_markdown_cell(item["id"])} | {item["at"]:.3f} | {item["duration"]:.3f} '
            f'| {item["in_point"]:.3f} | {lane} | {item["transition_in_seconds"]:.3f} '
            f'| {item["transition_out_seconds"]:.3f} | {_markdown_cell(item["transition_label"] or "none")} |'
        )
    if transitions:
        motion_lines.extend([
            "",
            "## Transitions",
            "",
            "| From | To | Start (s) | Duration (s) | Overlap (s) | Effect |",
            "|---|---|---:|---:|---:|---|",
        ])
        for transition in transitions:
            motion_lines.append(
                f'| {transition["from_shot_id"]} | {transition["to_shot_id"]} '
                f'| {transition["start_seconds"]:.3f} | {transition["duration_seconds"]:.3f} '
                f'| {transition["overlap_seconds"]:.3f} | GSAP opacity crossfade |'
            )

    motion_lines.extend([
        "",
        "## Captions",
        "",
        "| ID | Start (s) | End (s) | Track | Text |",
        "|---|---:|---:|---:|---|",
    ])
    for item, lane in zip(prepared_cues, caption_lanes):
        motion_lines.append(
            f'| {_markdown_cell(item["id"])} | {item["start"]:.3f} | {item["end"]:.3f} '
            f'| {caption_base + lane} | {_markdown_cell(item["text"])} |'
        )

    motion_lines.extend([
        "",
        "## Audio",
        "",
        "| ID | Kind | Start (s) | Duration (s) | Gain | Track |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for item in prepared_audio:
        motion_lines.append(
            f'| {item["id"]} | {item["kind"]} | {item["at"]:.3f} '
            f'| {item["duration"]:.3f} | {item["volume"]:.3f} | {item["track_index"]} |'
        )

    motion_lines.extend([
        "",
        "## Editing notes",
        "",
        "- Timed footage, captions and audio are native HyperFrames clips on separate editable lanes.",
        "- Overlapping footage uses separate video lanes; each source shot remains an independent clip.",
        "- Requested crossfades are generated as GSAP opacity animations in the native HTML composition.",
        "- The pinned GSAP 3.15.0 runtime and its license notice are bundled locally and SHA-256 inventoried.",
        "- Muse transition labels remain in Motion.md and the manifest; unsupported data-transition-label and data-muse-transition-* attributes are not emitted.",
        "- Studio render verification remains pending until the exported MP4 passes hash-bound Muse QA and pixel-level transition evidence.",
        "- Media paths are relative and all packaged assets are SHA-256 inventoried.",
        "- This package is an editable handoff, not a rendered MP4 or publication approval.",
        "",
    ])
    motion_path = output / "Motion.md"
    motion_path.write_text("\n".join(motion_lines), encoding="utf-8")

    manifest = {
        "schema_version": 1,
        "engine": "openmotion",
        "format": "hyperframes-html",
        "target_hyperframes_version": TARGET_HYPERFRAMES_VERSION,
        "title": title,
        "width": width,
        "height": height,
        "fps": fps,
        "duration_seconds": round(duration_end, 3),
        "assets": manifest_assets,
        "tracks": track_records,
        "transitions": transitions,
        "transition_visuals_applied": bool(transitions),
        "transition_visuals_status": (
            "gsap_timeline_generated_pending_studio_render" if transitions else "none_requested"
        ),
        "transition_runtime": (
            {
                "name": "GSAP",
                "version": GSAP_RUNTIME_VERSION,
                "asset": gsap_runtime_asset,
                "sha256": GSAP_RUNTIME_SHA256,
                "license": "GSAP Standard No-Charge License",
            }
            if transitions else None
        ),
        "subtitle_cue_count": len(prepared_cues),
        "creator_review_state": "content_review_pending",
        "render_verified": False,
        "publication_approved": False,
        "native_import_note": "index.html is required; OpenMotion supplies default hyperframes.json paths when the native marker is absent.",
    }
    manifest_path = output / "muse-openmotion-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "project_dir": str(output),
        "index_html": str(index_path),
        "motion_md": str(motion_path),
        "manifest": str(manifest_path),
        "hyperframes_json": str(project_config_path),
        "duration_seconds": manifest["duration_seconds"],
        "asset_count": len(manifest_assets),
        "track_count": len(track_records),
        "subtitle_cue_count": len(prepared_cues),
        "target_hyperframes_version": TARGET_HYPERFRAMES_VERSION,
        "render_verified": False,
        "transition_count": len(transitions),
        "transition_visuals_applied": bool(transitions),
        "transition_visuals_status": manifest["transition_visuals_status"],
        "gsap_runtime_version": GSAP_RUNTIME_VERSION if transitions else None,
        "manifest_sha256": _sha256_file(manifest_path),
    }