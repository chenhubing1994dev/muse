"""Export a verified Muse video product as an editable timeline project."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
import shutil
from typing import Any

from muse.openfilm_adapter import export_openfilm_project
from muse.openmotion_adapter import export_openmotion_project
from muse.subtitle_review import parse_srt_cues
from muse.video_product_builder import VideoProductBuilder, VideoProductError


class VideoEditableExportError(ValueError):
    """A verified video product cannot be exported as an editable project."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _positive_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VideoEditableExportError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise VideoEditableExportError(f"{field} must be finite and positive")
    return number


def _nonnegative_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VideoEditableExportError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise VideoEditableExportError(f"{field} must be finite and non-negative")
    return number


def _safe_member(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise VideoEditableExportError(f"{field} archive path is invalid")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise VideoEditableExportError(f"{field} archive path is unsafe")
    return value


def _read_archive_asset(
    archive: zipfile.ZipFile,
    member: str,
    destination: Path,
    *,
    expected_bytes: int | None = None,
    expected_sha256: str | None = None,
    max_size_bytes: int = 8 * 1024 * 1024 * 1024,
) -> Path:
    try:
        info = archive.getinfo(member)
    except KeyError as exc:
        raise VideoEditableExportError("required source asset is missing from product ZIP") from exc
    if info.is_dir() or info.file_size <= 0 or info.file_size > max_size_bytes:
        raise VideoEditableExportError("source asset size is invalid")
    if expected_bytes is not None and info.file_size != expected_bytes:
        raise VideoEditableExportError("source asset size does not match its verified provenance")
    digest = hashlib.sha256()
    copied = 0
    with archive.open(member, "r") as source, destination.open("xb") as target:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            copied += len(chunk)
            if copied > max_size_bytes:
                raise VideoEditableExportError("source asset expanded beyond its allowed size")
            digest.update(chunk)
            target.write(chunk)
    if copied != info.file_size or destination.stat().st_size != info.file_size:
        raise VideoEditableExportError("source asset size changed while extracting")
    if expected_sha256 is not None and digest.hexdigest() != expected_sha256:
        raise VideoEditableExportError("source asset SHA-256 does not match its verified provenance")
    return destination


def _restore_openmotion_scene_sources(
    archive: zipfile.ZipFile,
    manifest: dict[str, Any],
    storyboard: dict[str, Any],
    temporary_root: Path,
    *,
    final_duration: float,
    fps: int,
) -> tuple[list[dict[str, Any]] | None, dict[str, Any]]:
    scenes = storyboard.get("scenes")
    facts = manifest.get("scene_assets", [])
    if scenes is None:
        scenes = []
    if not isinstance(scenes, list) or any(not isinstance(item, dict) for item in scenes):
        raise VideoEditableExportError("OpenMotion storyboard scenes are invalid")
    if not isinstance(facts, list):
        raise VideoEditableExportError("OpenMotion scene asset provenance is invalid")
    if len(scenes) <= 1 and not facts:
        return None, {"status": "single_master_fallback", "scene_count": len(scenes)}
    if len(scenes) > 1 and len(facts) != len(scenes):
        raise VideoEditableExportError(
            "multi-scene product requires matching archived multi-scene source assets"
        )
    if not scenes or len(facts) != len(scenes):
        raise VideoEditableExportError("OpenMotion scene records and archived scene assets do not match")
    storyboard_facts = storyboard.get("scene_assets")
    if storyboard_facts != facts:
        raise VideoEditableExportError("OpenMotion storyboard and manifest scene assets do not match")
    if len(archive.infolist()) > 5000:
        raise VideoEditableExportError("OpenMotion source archive exceeds the 5000-file import limit")

    motion = storyboard.get("motion")
    if motion is not None and not isinstance(motion, dict):
        raise VideoEditableExportError("OpenMotion motion metadata is invalid")
    motion = motion or {}
    timeline = motion.get("scene_timeline")
    timing_records = None
    timing_source = "storyboard_scene_durations"
    if timeline is not None:
        if not isinstance(timeline, dict) or not isinstance(timeline.get("scene_timings"), list):
            raise VideoEditableExportError("OpenMotion Remotion scene timeline is invalid")
        timing_records = timeline["scene_timings"]
        if len(timing_records) != len(scenes):
            raise VideoEditableExportError("OpenMotion Remotion scene timing count does not match storyboard")
        if motion.get("scene_count") not in (None, len(scenes)):
            raise VideoEditableExportError("OpenMotion Remotion scene count does not match storyboard")
        timing_source = "remotion_scene_timeline"

    transition_label = motion.get("transition", "crossfade")
    if transition_label is None:
        transition_label = "crossfade"
    if transition_label is not None and (
        not isinstance(transition_label, str) or not transition_label.strip() or len(transition_label) > 80
    ):
        raise VideoEditableExportError("OpenMotion transition label is invalid")

    plans: list[dict[str, Any]] = []
    cursor = 0.0
    previous_start = -1.0
    total_source_bytes = 0
    tolerance = max(0.1, 1.0 / fps)
    for index, (scene, fact) in enumerate(zip(scenes, facts), start=1):
        if not isinstance(fact, dict):
            raise VideoEditableExportError("OpenMotion scene asset provenance is invalid")
        if (
            fact.get("order") != index
            or not isinstance(fact.get("name"), str)
            or Path(fact["name"]).name != fact["name"]
            or fact.get("archive_path") != f'scenes/{fact["name"]}'
            or not fact["name"].casefold().endswith(".mp4")
            or not isinstance(fact.get("bytes"), int)
            or isinstance(fact.get("bytes"), bool)
            or fact["bytes"] <= 0
            or not isinstance(fact.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", fact["sha256"])
            or scene.get("order") != index
            or scene.get("source_file") != fact["name"]
        ):
            raise VideoEditableExportError("OpenMotion scene source identity or provenance is invalid")
        source_duration = _positive_number(scene.get("duration_seconds"), "scene.duration_seconds")
        if timing_records is None:
            start, end = cursor, cursor + source_duration
            transition_in = transition_out = 0.0
            cursor = end
        else:
            timing = timing_records[index - 1]
            if not isinstance(timing, dict) or timing.get("scene_index", index) != index:
                raise VideoEditableExportError("OpenMotion Remotion scene order is invalid")
            start = _nonnegative_number(timing.get("timeline_start_seconds"), "scene.timeline_start_seconds")
            end = _positive_number(timing.get("timeline_end_seconds"), "scene.timeline_end_seconds")
            if end <= start:
                raise VideoEditableExportError("OpenMotion Remotion scene interval must increase")
            declared_duration = _positive_number(timing.get("duration_seconds", end - start), "scene.duration_seconds")
            if abs((end - start) - declared_duration) > 0.001:
                raise VideoEditableExportError("OpenMotion Remotion scene duration conflicts with its interval")
            transition_in = _nonnegative_number(timing.get("transition_in_seconds", 0), "scene.transition_in_seconds")
            transition_out = _nonnegative_number(timing.get("transition_out_seconds", 0), "scene.transition_out_seconds")
            if transition_in > declared_duration or transition_out > declared_duration:
                raise VideoEditableExportError("OpenMotion transition duration exceeds its scene")
            if end > final_duration + tolerance:
                raise VideoEditableExportError("OpenMotion scene extends beyond the verified product duration")
            if start < previous_start:
                raise VideoEditableExportError("OpenMotion Remotion scene intervals are out of order")
            if declared_duration > source_duration + tolerance:
                raise VideoEditableExportError("OpenMotion timeline would extend beyond its source scene media")
            plans.append({
                "id": f"shot-{index:03d}", "at": start, "duration": declared_duration,
                "transition_in_seconds": transition_in, "transition_out_seconds": transition_out,
            })
            previous_start = start
        if timing_records is None:
            if source_duration > final_duration + tolerance:
                raise VideoEditableExportError("OpenMotion storyboard scene extends beyond the verified product")
            plans.append({
                "id": f"shot-{index:03d}", "at": start, "duration": source_duration,
                "transition_in_seconds": 0.0, "transition_out_seconds": 0.0,
            })
        total_source_bytes += fact["bytes"]
        if total_source_bytes > 500_000_000:
            raise VideoEditableExportError("OpenMotion source assets exceed the 500 MB import limit")
        member = _safe_member(fact["archive_path"], "scene")
        if member != fact["archive_path"]:
            raise VideoEditableExportError("OpenMotion scene archive path is not canonical")
        source_path = _read_archive_asset(
            archive, member, temporary_root / f"scene-{index:03d}.mp4",
            expected_bytes=fact["bytes"], expected_sha256=fact["sha256"],
            max_size_bytes=500_000_000,
        )
        plans[-1]["source"] = source_path
        plans[-1]["volume"] = 0.0
        plans[-1]["in_point"] = 0.0
        if transition_in > 0 or transition_out > 0:
            plans[-1]["transition_label"] = transition_label or "timeline-overlap"

    if timing_records is None and abs(cursor - final_duration) > tolerance:
        raise VideoEditableExportError("OpenMotion storyboard scene durations do not cover the verified product")
    if timing_records is not None:
        if abs(max(item["at"] + item["duration"] for item in plans) - final_duration) > tolerance:
            raise VideoEditableExportError("OpenMotion Remotion scene timeline does not cover the verified product")
        for index, plan in enumerate(plans):
            previous_end = plans[index - 1]["at"] + plans[index - 1]["duration"] if index else plan["at"]
            next_start = plans[index + 1]["at"] if index + 1 < len(plans) else plan["at"] + plan["duration"]
            observed_in = max(0.0, previous_end - plan["at"]) if index else 0.0
            observed_out = max(0.0, plan["at"] + plan["duration"] - next_start) if index + 1 < len(plans) else 0.0
            for name, declared, observed in (
                ("transition_in_seconds", plan["transition_in_seconds"], observed_in),
                ("transition_out_seconds", plan["transition_out_seconds"], observed_out),
            ):
                if declared > 0 and abs(declared - observed) > tolerance:
                    raise VideoEditableExportError("OpenMotion Remotion transition metadata conflicts with clip overlap")
            if observed_in > 0 and "transition_label" not in plan:
                plan["transition_label"] = transition_label or "crossfade"
            plan["transition_in_seconds"] = observed_in
            plan["transition_out_seconds"] = observed_out

    return plans, {
        "status": "restored",
        "scene_count": len(plans),
        "timing_source": timing_source,
        "transition_label": transition_label,
        "transition_visuals_applied": False,
        "transition_visuals_status": "studio_edit_pending" if any(
            item["transition_in_seconds"] > 0 or item["transition_out_seconds"] > 0 for item in plans
        ) else "none_requested",
        "shots": [
            {
                "id": item["id"], "timeline_start_seconds": round(item["at"], 6),
                "timeline_end_seconds": round(item["at"] + item["duration"], 6),
                "duration_seconds": round(item["duration"], 6),
                "transition_in_seconds": round(item["transition_in_seconds"], 6),
                "transition_out_seconds": round(item["transition_out_seconds"], 6),
            }
            for item in plans
        ],
    }


def export_verified_video_product(
    products_root: str | Path,
    initiative_id: str,
    version: str,
    output_dir: str | Path,
    *,
    engine: str = "openfilm",
) -> dict[str, Any]:
    """Export a verified product to an editable OpenFilm or OpenMotion timeline.

    Narration and music are restored as separate editable tracks from the
    integrity-checked product ZIP. This is not a new render or publication approval.
    """
    if engine not in {"openfilm", "openmotion"}:
        raise VideoEditableExportError("engine must be openfilm or openmotion")
    verified = VideoProductBuilder.verify_path(products_root, initiative_id, version)
    if not isinstance(verified, dict) or verified.get("validated") is not True:
        raise VideoEditableExportError("source video product has not passed integrity verification")

    root = Path(products_root).expanduser().absolute()
    product_dir = root / initiative_id / version
    initiative_root = root / initiative_id
    if (root.is_symlink() or initiative_root.is_symlink() or product_dir.is_symlink()
            or not product_dir.is_dir() or product_dir.resolve().parent != initiative_root.resolve()):
        raise VideoEditableExportError("verified product directory is unsafe")
    try:
        manifest = json.loads((product_dir / "manifest.json").read_text(encoding="utf-8"))
        storyboard = json.loads((product_dir / "storyboard.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VideoEditableExportError("video product manifest or storyboard is invalid") from exc
    if not isinstance(manifest, dict) or not isinstance(storyboard, dict):
        raise VideoEditableExportError("video product metadata must be JSON objects")
    expected_hashes = {
        "manifest.json": verified.get("manifest_sha256"),
        "storyboard.json": verified.get("storyboard_sha256"),
        "video.mp4": verified.get("mp4_sha256"),
        "product.zip": verified.get("package_sha256"),
    }
    manifest_files = manifest.get("files")
    if not isinstance(manifest_files, dict):
        raise VideoEditableExportError("video product file hash map is invalid")
    if "subtitles.srt" in manifest_files:
        expected_hashes["subtitles.srt"] = manifest_files["subtitles.srt"]
    for name, expected_hash in expected_hashes.items():
        candidate = product_dir / name
        if (candidate.is_symlink() or not isinstance(expected_hash, str) or len(expected_hash) != 64
                or _sha256_file(candidate) != expected_hash):
            raise VideoEditableExportError(f"verified product artifact changed after verification: {name}")

    metadata = manifest.get("video_metadata")
    if not isinstance(metadata, dict):
        raise VideoEditableExportError("verified video metadata is missing")
    duration = _positive_number(metadata.get("duration_seconds"), "duration_seconds")
    width, height = metadata.get("width"), metadata.get("height")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 320 or value > 7680
           for value in (width, height)):
        raise VideoEditableExportError("verified video dimensions are invalid")
    fps_value = _positive_number(metadata.get("fps"), "fps")
    fps = int(round(fps_value))
    if not 1 <= fps <= 120 or abs(fps_value - fps) > 0.01:
        raise VideoEditableExportError("editable video projects require an integer frame rate between 1 and 120")

    video_path = product_dir / "video.mp4"
    if video_path.is_symlink() or not video_path.is_file():
        raise VideoEditableExportError("verified MP4 is missing or unsafe")

    title_cues: list[dict[str, Any]] = []
    subtitle_path = product_dir / "subtitles.srt"
    if subtitle_path.exists():
        if subtitle_path.is_symlink() or not subtitle_path.is_file():
            raise VideoEditableExportError("subtitle file is unsafe")
        try:
            parsed = parse_srt_cues(subtitle_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise VideoEditableExportError("subtitle file could not be parsed") from exc
        for cue in parsed:
            if cue["end"] > duration + 0.05:
                raise VideoEditableExportError("subtitle cue extends beyond the final video duration")
            if len(cue["text"]) > 200:
                raise VideoEditableExportError("subtitle cue exceeds the 200-character editable caption limit")
            title_cues.append({"start": cue["start"], "end": cue["end"], "text": cue["text"]})
        subtitle_expected_hash = manifest_files.get("subtitles.srt")
        if not isinstance(subtitle_expected_hash, str) or _sha256_file(subtitle_path) != subtitle_expected_hash:
            raise VideoEditableExportError("subtitle file changed after product verification")

    narration = manifest.get("narration")
    background_music = manifest.get("background_music")
    audio_tracks: list[dict[str, Any]] = []
    output = Path(output_dir).expanduser().absolute()
    zip_output = output.with_name(output.name + ".zip")
    if zip_output.exists() or zip_output.is_symlink():
        raise VideoEditableExportError("editable project ZIP already exists; refusing to overwrite")
    for parent in (output.parent, *output.parent.parents):
        if parent.exists() and parent.is_symlink():
            raise VideoEditableExportError("editable project output path contains a symlink")

    with tempfile.TemporaryDirectory(prefix="muse-editable-audio-") as temporary:
        temporary_root = Path(temporary)
        with zipfile.ZipFile(product_dir / "product.zip", "r") as archive:
            if engine == "openmotion":
                openmotion_shots, shot_mapping = _restore_openmotion_scene_sources(
                    archive, manifest, storyboard, temporary_root,
                    final_duration=duration, fps=fps,
                )
            else:
                openmotion_shots, shot_mapping = None, {"status": "not_applicable"}
            if narration is not None:
                if not isinstance(narration, dict):
                    raise VideoEditableExportError("narration manifest is invalid")
                member = _safe_member(narration.get("audio_file"), "narration")
                suffix = Path(member).suffix.casefold()
                if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}:
                    raise VideoEditableExportError("narration audio format is unsupported")
                voice = _read_archive_asset(
                    archive, member, temporary_root / ("voiceover" + suffix),
                    max_size_bytes=500_000_000 if engine == "openmotion" else 8 * 1024 * 1024 * 1024,
                )
                audio_tracks.append({
                    "source": voice, "kind": "narration", "at": 0.0,
                    "duration": duration, "volume": 1.0,
                })
            if background_music is not None:
                if narration is None:
                    raise VideoEditableExportError("background music cannot be exported without its narration track")
                if not isinstance(background_music, dict):
                    raise VideoEditableExportError("background music manifest is invalid")
                member = _safe_member(background_music.get("archive_path"), "background music")
                suffix = Path(member).suffix.casefold()
                if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}:
                    raise VideoEditableExportError("background music format is unsupported")
                music = _read_archive_asset(
                    archive, member, temporary_root / ("background" + suffix),
                    max_size_bytes=500_000_000 if engine == "openmotion" else 8 * 1024 * 1024 * 1024,
                )
                mix = background_music.get("mix")
                music_gain = mix.get("music_gain", 0.22) if isinstance(mix, dict) else 0.22
                music_gain = _nonnegative_number(music_gain, "music_gain")
                if music_gain > (3.98 if engine == "openmotion" else 4.0):
                    raise VideoEditableExportError("music_gain exceeds the selected editor's supported volume")
                audio_tracks.append({
                    "source": music, "kind": "music", "at": 0.0,
                    "duration": duration, "volume": music_gain,
                })

        if _sha256_file(product_dir / "product.zip") != verified.get("package_sha256"):
            raise VideoEditableExportError("product ZIP changed while audio tracks were being extracted")

        if engine == "openmotion":
            if openmotion_shots is not None:
                if metadata.get("has_audio") is True and not audio_tracks:
                    audio_tracks.append({
                        "source": video_path, "kind": "program", "at": 0.0,
                        "duration": duration, "volume": 1.0,
                    })
                shots = openmotion_shots
            else:
                shots = [{
                    "id": "final-video", "source": video_path, "at": 0.0,
                    "in_point": 0.0, "duration": duration, "volume": 0.0 if audio_tracks else 1.0,
                }]
            source_asset_bytes = sum(Path(item["source"]).stat().st_size for item in shots + audio_tracks)
            if source_asset_bytes > 500_000_000:
                raise VideoEditableExportError("OpenMotion source assets exceed the 500 MB import limit")
        else:
            shots = [{
                "id": "final-video", "source": video_path, "at": 0.0,
                "in_point": 0.0, "duration": duration, "volume": 0.0 if audio_tracks else 1.0,
            }]
            shot_mapping = {"status": "not_applicable"}
        exporter = export_openfilm_project if engine == "openfilm" else export_openmotion_project
        exported = exporter(
            output,
            title=str(manifest.get("title") or storyboard.get("title") or "Muse Film"),
            width=width, height=height, fps=fps,
            shots=shots,
            audio_tracks=audio_tracks,
            title_cues=title_cues,
        )

    manifest_path = Path(exported["manifest"])
    editor_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    footage_assets = [item for item in editor_manifest.get("assets", []) if item.get("role") == "footage"]
    if engine == "openmotion" and openmotion_shots is not None:
        expected_scene_hashes = {
            item["sha256"] for item in manifest.get("scene_assets", [])
        }
        actual_scene_hashes = {item.get("sha256") for item in footage_assets}
        if len(footage_assets) != len(openmotion_shots) or actual_scene_hashes != expected_scene_hashes:
            raise VideoEditableExportError("source scene assets changed while they were copied into the editable project")
    elif len(footage_assets) != 1 or footage_assets[0].get("sha256") != verified.get("mp4_sha256"):
        raise VideoEditableExportError("source MP4 changed while it was copied into the editable project")
    editor_manifest["source_product"] = {
        "initiative_id": initiative_id,
        "version_id": version,
        "manifest_sha256": verified.get("manifest_sha256"),
        "mp4_sha256": verified.get("mp4_sha256"),
        "editable_source_audio": (
            "scene footage muted; final product mix is restored as a separate editable track"
            if engine == "openmotion" and openmotion_shots is not None and audio_tracks
            else "muted; narration/music are separate tracks" if audio_tracks
            else "original MP4 audio retained"
        ),
    }
    shot_mapping["transition_visuals_applied"] = exported.get("transition_visuals_applied", False)
    shot_mapping["transition_visuals_status"] = exported.get("transition_visuals_status", "none_requested")
    editor_manifest["shot_mapping"] = shot_mapping
    if engine == "openmotion" and openmotion_shots is not None:
        editor_manifest["source_product"]["scene_assets"] = [
            {"name": item.get("name"), "bytes": item.get("bytes"), "sha256": item.get("sha256")}
            for item in manifest.get("scene_assets", [])
        ]
    editor_manifest["mix_note"] = (
        "The original product mix may use FFmpeg sidechain ducking and loudness normalization. "
        "This editable handoff preserves source tracks and nominal gains; it does not recreate "
        "dynamic sidechain automation. Review the mix in the editor."
        if background_music is not None else
        "Narration is a separate editable track; review sync and loudness in the editor."
        if narration is not None else
        "The original MP4 audio is retained as part of the footage clip."
    )
    manifest_path.write_text(json.dumps(editor_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if engine == "openmotion":
        project_entries = list(output.rglob("*"))
        if any(path.is_symlink() for path in project_entries):
            raise VideoEditableExportError("OpenMotion package contains a symlink")
        project_files = [path for path in project_entries if path.is_file()]
        expanded_bytes = sum(path.stat().st_size for path in project_files)
        if len(project_files) > 5000 or expanded_bytes > 500_000_000:
            raise VideoEditableExportError("OpenMotion project exceeds its 500 MB or 5000-file import limit")
    with zipfile.ZipFile(zip_output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(output.rglob("*")):
            if path.is_symlink():
                raise VideoEditableExportError("editable project contains a symlink")
            if path.is_file():
                archive.write(path, path.relative_to(output).as_posix())
    with zipfile.ZipFile(zip_output, "r") as archive:
        if archive.testzip() is not None:
            raise VideoEditableExportError("editable project ZIP CRC verification failed")
    if engine == "openmotion" and zip_output.stat().st_size > 500_000_000:
        zip_output.unlink(missing_ok=True)
        raise VideoEditableExportError("OpenMotion ZIP exceeds its 500 MB import limit")

    zip_digest = _sha256_file(zip_output)
    entry_html = exported.get("film_html") or exported.get("index_html")
    result = {
        "status": "exported",
        "engine": engine,
        "project_dir": str(output),
        "project_zip": str(zip_output),
        "entry_html": str(entry_html),
        "manifest": str(manifest_path),
        "manifest_sha256": _sha256_file(manifest_path),
        "zip_sha256": zip_digest,
        "duration_seconds": duration,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "subtitle_cue_count": len(title_cues),
        "shot_count": len(openmotion_shots) if engine == "openmotion" and openmotion_shots is not None else 1,
        "shot_mapping_status": shot_mapping.get("status"),
        "audio_tracks": [item["kind"] for item in audio_tracks],
        "asset_count": exported["asset_count"],
        "track_count": exported.get("track_count"),
        "transition_count": exported.get("transition_count", 0),
        "transition_visuals_applied": exported.get("transition_visuals_applied", False),
        "transition_visuals_status": exported.get("transition_visuals_status", "none_requested"),
        "source_product": f"{initiative_id}/{version}",
        "publication_approved": False,
        "render_verified": exported.get("render_verified", False),
    }
    result["film_html" if engine == "openfilm" else "index_html"] = str(entry_html)
    if engine == "openmotion":
        result["motion_md"] = exported["motion_md"]
        result["hyperframes_json"] = exported["hyperframes_json"]
        result["shot_mapping"] = shot_mapping
        result["target_hyperframes_version"] = exported["target_hyperframes_version"]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a verified video product to an editable timeline project")
    parser.add_argument("--products-root", default="data/products")
    parser.add_argument("--initiative-id", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--engine", choices=("openfilm", "openmotion"), default="openfilm")
    args = parser.parse_args(argv)
    try:
        result = export_verified_video_product(
            args.products_root, args.initiative_id, args.version, args.output_dir,
            engine=args.engine,
        )
    except (OSError, ValueError, VideoProductError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
