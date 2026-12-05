"""Fail-closed QA handoff for MP4 renders returned from OpenMotion Studio.

The sidecar binds technical inspection to a verified Muse source product, the
exact exported project tree and the Studio-rendered MP4. It never approves
publication or substitutes for human visual/editorial review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from muse.media import discover_media_tools
from muse.video_product_builder import VideoProductBuilder, VideoProductError
from muse.video_qa import inspect_video_file, map_warnings_to_storyboard_scenes


REPORT_SCHEMA = "muse-openmotion-render-qa@1"
DEFAULT_MAX_RENDER_BYTES = 500_000_000
DEFAULT_MAX_PROJECT_BYTES = 500_000_000
DEFAULT_MAX_PROJECT_FILES = 5_000
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_PRODUCT_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_VERSION_ID_RE = re.compile(r"^[a-f0-9]{20}$")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _load_json_object(path: Path, *, max_bytes: int = 5_000_000) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"required JSON artifact is missing or unsafe: {path.name}")
    raw = path.read_bytes()
    if not raw or len(raw) > max_bytes:
        raise ValueError(f"JSON artifact is empty or exceeds its size limit: {path.name}")
    value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError(f"JSON artifact must contain an object: {path.name}")
    return value, raw


def _load_project_manifest(path: Path) -> tuple[dict[str, Any], bytes, str]:
    value, raw = _load_json_object(path)
    if value.get("engine") != "openmotion" or value.get("format") != "hyperframes-html":
        raise ValueError("project manifest must be a Muse OpenMotion/HyperFrames manifest")
    source = value.get("source_product")
    if not isinstance(source, dict):
        raise ValueError("project manifest source_product binding is missing")
    for name in ("initiative_id", "version_id"):
        if not isinstance(source.get(name), str) or not source[name].strip():
            raise ValueError(f"source_product.{name} is missing")
    for name in ("manifest_sha256", "mp4_sha256"):
        if not isinstance(source.get(name), str) or not _SHA256_RE.fullmatch(source[name]):
            raise ValueError(f"source_product.{name} must be a lowercase SHA-256")
    target_version = value.get("target_hyperframes_version")
    if not isinstance(target_version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", target_version):
        raise ValueError("target_hyperframes_version is missing or invalid")
    return value, raw, hashlib.sha256(raw).hexdigest()


def _normalized_scene_facts(items: object) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("scene asset provenance must be a list")
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError("scene asset provenance record is invalid")
        name, size, digest = item.get("name"), item.get("bytes"), item.get("sha256")
        if (
            item.get("order", index) != index
            or not isinstance(name, str)
            or Path(name).name != name
            or not name.lower().endswith(".mp4")
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size <= 0
            or not isinstance(digest, str)
            or not _SHA256_RE.fullmatch(digest)
        ):
            raise ValueError("scene asset provenance record is invalid")
        normalized.append({"name": name, "bytes": size, "sha256": digest})
    return normalized


def _verify_source_product(
    *,
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    project_source: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    if not _PRODUCT_ID_RE.fullmatch(initiative_id) or not _VERSION_ID_RE.fullmatch(version_id):
        raise ValueError("source product identity is invalid")
    if project_source.get("initiative_id") != initiative_id or project_source.get("version_id") != version_id:
        raise ValueError("OpenMotion project is bound to a different Muse source product identity")

    verified = VideoProductBuilder.verify_path(products_root, initiative_id, version_id)
    if not isinstance(verified, dict) or verified.get("validated") is not True:
        raise VideoProductError("Muse source product has not passed integrity verification")

    product_root = Path(products_root).expanduser().absolute()
    product_dir = product_root / initiative_id / version_id
    if product_root.is_symlink() or product_dir.is_symlink() or not product_dir.is_dir():
        raise VideoProductError("Muse source product directory is missing or unsafe")
    product_manifest_path = product_dir / "manifest.json"
    storyboard_path = product_dir / "storyboard.json"
    product_manifest, _ = _load_json_object(product_manifest_path)
    storyboard, _ = _load_json_object(storyboard_path)

    manifest_sha = verified.get("manifest_sha256")
    mp4_sha = verified.get("mp4_sha256")
    storyboard_sha = verified.get("storyboard_sha256")
    if (
        not isinstance(manifest_sha, str) or not _SHA256_RE.fullmatch(manifest_sha)
        or _sha256_file(product_manifest_path) != manifest_sha
        or not isinstance(mp4_sha, str) or not _SHA256_RE.fullmatch(mp4_sha)
        or not isinstance(storyboard_sha, str) or not _SHA256_RE.fullmatch(storyboard_sha)
        or _sha256_file(storyboard_path) != storyboard_sha
    ):
        raise VideoProductError("verified Muse source product hashes do not match its artifacts")

    files = product_manifest.get("files")
    if (
        product_manifest.get("product_kind") != "video_creator"
        or product_manifest.get("initiative_id") != initiative_id
        or product_manifest.get("version_id") != version_id
        or not isinstance(files, dict)
        or files.get("video.mp4") != mp4_sha
        or files.get("storyboard.json") != storyboard_sha
        or project_source.get("manifest_sha256") != manifest_sha
        or project_source.get("mp4_sha256") != mp4_sha
    ):
        raise VideoProductError("OpenMotion project source hashes do not match the verified Muse product")

    scene_facts = _normalized_scene_facts(product_manifest.get("scene_assets", []))
    storyboard_facts = _normalized_scene_facts(storyboard.get("scene_assets", [])) if storyboard.get("scene_assets") is not None else []
    project_scene_facts = _normalized_scene_facts(project_source.get("scene_assets", [])) if project_source.get("scene_assets") is not None else []
    if scene_facts != storyboard_facts or (project_scene_facts and project_scene_facts != scene_facts):
        raise VideoProductError("Muse manifest, storyboard and OpenMotion scene provenance differ")

    video_metadata = product_manifest.get("video_metadata")
    scenes = storyboard.get("scenes")
    if not isinstance(video_metadata, dict) or not isinstance(scenes, list) or not scenes:
        raise VideoProductError("Muse source product video metadata or storyboard scenes are missing")
    if scene_facts and len(scene_facts) != len(scenes):
        raise VideoProductError("Muse source storyboard scene count differs from its archived source assets")
    return verified, product_manifest, scene_facts, scenes


def _project_tree_identity(
    root: Path,
    *,
    excluded_file: Path,
    max_files: int,
    max_bytes: int,
) -> tuple[str, list[dict[str, object]], int]:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("OpenMotion project directory is missing or unsafe")
    root = root.resolve()
    excluded = excluded_file.resolve()
    inventory: list[dict[str, object]] = []
    total_bytes = 0

    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        for name in list(directories):
            if (current_path / name).is_symlink():
                raise ValueError("project tree contains a symbolic-link directory")
        directories.sort()
        for name in sorted(filenames):
            candidate = current_path / name
            if candidate.is_symlink():
                raise ValueError("project tree contains a symbolic-link file")
            resolved = candidate.resolve()
            try:
                resolved.relative_to(root)
            except ValueError as exc:
                raise ValueError("project file escapes the project root") from exc
            if resolved == excluded:
                continue
            if not candidate.is_file():
                raise ValueError("project tree contains a non-regular file")
            size = candidate.stat().st_size
            total_bytes += size
            if total_bytes > max_bytes:
                raise ValueError("project tree exceeds the bounded project byte limit")
            if len(inventory) >= max_files:
                raise ValueError("project tree exceeds the bounded file-count limit")
            relative = candidate.relative_to(root).as_posix()
            if relative.startswith("/") or ".." in Path(relative).parts:
                raise ValueError("project tree contains an unsafe relative path")
            inventory.append({"path": relative, "bytes": size, "sha256": _sha256_file(candidate)})

    inventory.sort(key=lambda item: str(item["path"]))
    canonical = json.dumps(
        {"files": inventory}, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest(), inventory, total_bytes


def _verify_project_assets(
    root: Path,
    manifest: dict[str, Any],
    *,
    source_mp4_sha256: str,
    scene_assets: list[dict[str, Any]],
    max_bytes: int,
    max_files: int,
) -> list[dict[str, Any]]:
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets or len(assets) > max_files:
        raise ValueError("OpenMotion project asset manifest is missing or outside bounds")
    inventory: list[dict[str, Any]] = []
    footage_hashes: set[str] = set()
    program_hashes: set[str] = set()
    total = 0
    root_resolved = root.resolve()

    for item in assets:
        if not isinstance(item, dict):
            raise ValueError("OpenMotion project asset entry is invalid")
        relative_value = item.get("asset")
        if not isinstance(relative_value, str) or not relative_value or "\\" in relative_value:
            raise ValueError("OpenMotion project asset path is invalid")
        relative = PurePosixPath(relative_value)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError("OpenMotion project asset path is unsafe")
        candidate = root.joinpath(*relative.parts)
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError(f"OpenMotion project asset is missing or unsafe: {candidate.name}")
        resolved = candidate.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise ValueError("OpenMotion project asset escapes its project directory") from exc
        expected = item.get("sha256")
        if not isinstance(expected, str) or not _SHA256_RE.fullmatch(expected):
            raise ValueError("OpenMotion project asset SHA-256 is invalid")
        actual = _sha256_file(candidate)
        if actual != expected:
            raise ValueError(f"OpenMotion project asset SHA-256 mismatch: {candidate.name}")
        size = candidate.stat().st_size
        total += size
        if total > max_bytes:
            raise ValueError("OpenMotion project assets exceed the bounded project byte limit")
        role = item.get("role")
        if role == "footage":
            footage_hashes.add(actual)
        elif role == "program":
            program_hashes.add(actual)
        inventory.append({
            "id": str(item.get("id") or candidate.name),
            "role": str(role or "unknown"),
            "path": relative.as_posix(),
            "bytes": size,
            "sha256": actual,
        })

    expected_footage = {item["sha256"] for item in scene_assets} if scene_assets else {source_mp4_sha256}
    if footage_hashes != expected_footage:
        raise ValueError("OpenMotion footage assets do not match the verified Muse source scene hashes")
    if program_hashes and program_hashes != {source_mp4_sha256}:
        raise ValueError("OpenMotion program audio asset does not match the verified Muse source MP4")
    return inventory


def _validated_shot_map(
    manifest: dict[str, Any],
    *,
    scenes: list[dict[str, Any]],
    final_duration: float,
) -> list[dict[str, Any]]:
    mapping = manifest.get("shot_mapping")
    if not isinstance(mapping, dict) or mapping.get("status") != "restored":
        raise ValueError("project manifest has no restored shot mapping")
    shots = mapping.get("shots")
    if not isinstance(shots, list) or not shots or len(shots) != len(scenes) or len(shots) > DEFAULT_MAX_PROJECT_FILES:
        raise ValueError("project shot mapping count does not match source storyboard scenes")
    if mapping.get("scene_count") != len(shots):
        raise ValueError("project shot count does not match its mapping")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    previous_start = -1.0
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            raise ValueError("project shot mapping contains a non-object")
        shot_id = shot.get("id")
        start, end, duration = (
            shot.get("timeline_start_seconds"),
            shot.get("timeline_end_seconds"),
            shot.get("duration_seconds"),
        )
        if not isinstance(shot_id, str) or not shot_id.strip() or shot_id in seen_ids:
            raise ValueError("project shot identifiers must be unique non-empty strings")
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in (start, end, duration)
        ):
            raise ValueError("project shot timing must contain finite numeric values")
        if (
            start < 0 or end <= start or duration <= 0
            or abs((end - start) - duration) > 0.001
            or end > final_duration + 0.1
            or start < previous_start
        ):
            raise ValueError("project shot timing is invalid, non-chronological or outside the source duration")
        seen_ids.add(shot_id)
        previous_start = float(start)
        source_file = scenes[index].get("source_file", scenes[index].get("source_asset"))
        normalized.append({
            "id": shot_id,
            "source_file": source_file,
            "timeline_start_seconds": float(start),
            "timeline_end_seconds": float(end),
            "duration_seconds": float(duration),
        })
    return normalized
def _verify_transition_evidence(
    evidence_path: str | Path,
    *,
    project_manifest_sha256: str,
    render_sha256: str,
    expected_transitions: list[dict[str, Any]],
) -> dict[str, Any]:
    evidence_file = Path(evidence_path).expanduser()
    evidence, raw = _load_json_object(evidence_file, max_bytes=1_000_000)
    if evidence.get("schema") != "muse-openmotion-crossfade-pixel-evidence@1":
        raise ValueError("transition evidence schema is unsupported")
    if evidence.get("project_manifest_sha256") != project_manifest_sha256:
        raise ValueError("transition evidence project manifest hash does not match")
    if evidence.get("render_sha256") != render_sha256:
        raise ValueError("transition evidence render hash does not match")
    if not isinstance(evidence.get("studio_project_id"), str) or not evidence["studio_project_id"]:
        raise ValueError("transition evidence Studio project ID is missing")
    if not isinstance(evidence.get("render_job_id"), str) or not evidence["render_job_id"]:
        raise ValueError("transition evidence render job ID is missing")

    records = evidence.get("transitions")
    if not isinstance(records, list) or len(records) != len(expected_transitions):
        raise ValueError("transition evidence count does not match the project manifest")
    validated: list[dict[str, Any]] = []
    for expected, actual in zip(expected_transitions, records):
        if not isinstance(expected, dict) or not isinstance(actual, dict):
            raise ValueError("transition evidence record is invalid")
        for key in ("type", "implementation"):
            if expected.get(key) != actual.get(key):
                raise ValueError(f"transition evidence {key} does not match the project manifest")
        for key in ("start_seconds", "duration_seconds"):
            left, right = expected.get(key), actual.get(key)
            if (
                isinstance(left, bool) or not isinstance(left, (int, float)) or not math.isfinite(left)
                or isinstance(right, bool) or not isinstance(right, (int, float)) or not math.isfinite(right)
                or not math.isclose(float(left), float(right), rel_tol=0, abs_tol=0.001)
            ):
                raise ValueError(f"transition evidence {key} does not match the project manifest")
        expected_overlap = expected.get("overlap_seconds", expected.get("duration_seconds"))
        actual_overlap = actual.get("overlap_seconds")
        if (
            isinstance(expected_overlap, bool) or not isinstance(expected_overlap, (int, float))
            or isinstance(actual_overlap, bool) or not isinstance(actual_overlap, (int, float))
            or not math.isclose(float(expected_overlap), float(actual_overlap), rel_tol=0, abs_tol=0.001)
        ):
            raise ValueError("transition evidence overlap does not match the project manifest")

        metric_names = (
            "mae_output_to_source1",
            "mae_output_to_source2",
            "mae_output_to_50_50_midpoint",
            "mae_after_to_source2_expected",
        )
        metrics = {name: actual.get(name) for name in metric_names}
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0
            for value in metrics.values()
        ):
            raise ValueError("transition evidence pixel metrics are invalid")
        midpoint_passed = (
            metrics["mae_output_to_50_50_midpoint"]
            < min(metrics["mae_output_to_source1"], metrics["mae_output_to_source2"]) * 0.55
            and metrics["mae_after_to_source2_expected"] < 20
        )
        if actual.get("pixel_test_passed") is not True or not midpoint_passed:
            raise ValueError("transition evidence does not demonstrate a rendered crossfade")
        validated.append({
            "type": expected["type"],
            "implementation": expected["implementation"],
            "start_seconds": float(expected["start_seconds"]),
            "duration_seconds": float(expected["duration_seconds"]),
            "overlap_seconds": float(expected_overlap),
            "pixel_metrics": metrics,
            "pixel_test_passed": True,
        })

    return {
        "file_name": evidence_file.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "studio_project_id": evidence["studio_project_id"],
        "render_job_id": evidence["render_job_id"],
        "transitions": validated,
    }


def _write_report_exclusive(path: Path, report: dict[str, Any]) -> None:
    if path.exists() or path.is_symlink():
        raise FileExistsError("QA report destination already exists")
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise ValueError("QA report parent directory must already exist and be safe")
    encoded = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def inspect_openmotion_render(
    rendered_mp4: str | Path,
    project_manifest: str | Path,
    *,
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    ffprobe_path: str | None,
    ffmpeg_path: str | None,
    expected_render_sha256: str | None = None,
    expected_project_manifest_sha256: str | None = None,
    transition_evidence_path: str | Path | None = None,
    max_render_bytes: int = DEFAULT_MAX_RENDER_BYTES,
    max_project_bytes: int = DEFAULT_MAX_PROJECT_BYTES,
    max_project_files: int = DEFAULT_MAX_PROJECT_FILES,
    output_report: str | Path | None = None,
) -> dict[str, Any]:
    """Inspect Studio MP4 and bind it to verified Muse source/project hashes."""
    render_path = Path(rendered_mp4).expanduser()
    manifest_path = Path(project_manifest).expanduser()
    failure_codes: list[str] = []
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 1
           for value in (max_render_bytes, max_project_bytes, max_project_files)):
        raise ValueError("size and file-count limits must be positive integers")
    if expected_render_sha256 is not None and not _SHA256_RE.fullmatch(expected_render_sha256):
        raise ValueError("expected_render_sha256 must be a lowercase SHA-256")
    if expected_project_manifest_sha256 is not None and not _SHA256_RE.fullmatch(expected_project_manifest_sha256):
        raise ValueError("expected_project_manifest_sha256 must be a lowercase SHA-256")

    manifest, _manifest_bytes, manifest_sha = _load_project_manifest(manifest_path)
    source = manifest["source_product"]
    project_root = manifest_path.parent.resolve()
    report_path = Path(output_report).expanduser() if output_report is not None else None
    if report_path is not None:
        try:
            report_path.resolve().relative_to(project_root)
        except ValueError:
            pass
        else:
            raise ValueError("QA report must be outside the project tree to preserve project identity")

    project_tree_sha, project_files, project_bytes = _project_tree_identity(
        project_root, excluded_file=render_path, max_files=max_project_files, max_bytes=max_project_bytes,
    )
    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "status": "failed",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_product": {
            "initiative_id": source["initiative_id"],
            "version_id": source["version_id"],
            "manifest_sha256": source["manifest_sha256"],
            "mp4_sha256": source["mp4_sha256"],
            "verified": False,
        },
        "project_manifest_file": manifest_path.name,
        "project_manifest_sha256": manifest_sha,
        "project_version_id": f"sha256:{project_tree_sha}",
        "project_tree_sha256": project_tree_sha,
        "project_tree_file_count": len(project_files),
        "project_tree_bytes": project_bytes,
        "project_files": project_files,
        "project_assets": [],
        "render_file": render_path.name,
        "render_sha256": None,
        "technical_qa": None,
        "warning_mapping": [],
        "warning_mapping_status": "unavailable",
        "transition_visuals_applied": manifest.get("transition_visuals_applied", False),
        "transition_visuals_status": manifest.get("transition_visuals_status", "unknown"),
        "transition_visuals_applied": manifest.get("transition_visuals_applied", False),
        "transition_visuals_status": manifest.get("transition_visuals_status", "unknown"),
        "transition_visuals_verified": False,
        "transition_visuals_evidence": None,
        "publication_approved": False,
        "render_verified": False,
    }

    if expected_project_manifest_sha256 and expected_project_manifest_sha256 != manifest_sha:
        failure_codes.append("project_manifest_hash_mismatch")

    source_product: dict[str, Any] | None = None
    source_scenes: list[dict[str, Any]] = []
    scene_assets: list[dict[str, Any]] = []
    try:
        _verified, source_product, scene_assets, source_scenes = _verify_source_product(
            products_root=products_root,
            initiative_id=initiative_id,
            version_id=version_id,
            project_source=source,
        )
    except (OSError, ValueError, TypeError, KeyError, VideoProductError) as exc:
        failure_codes.append("source_product_binding_failed")
        report["source_product_verification_error"] = f"{type(exc).__name__}: {exc}"
    else:
        report["source_product"]["verified"] = True
        report["source_product"]["initiative_id"] = initiative_id
        report["source_product"]["version_id"] = version_id
        report["source_product"]["manifest_sha256"] = _verified["manifest_sha256"]
        report["source_product"]["mp4_sha256"] = _verified["mp4_sha256"]
        report["source_product"]["title"] = str(source_product.get("title") or "")

    project_assets: list[dict[str, Any]] = []
    if source_product is not None:
        try:
            project_assets = _verify_project_assets(
                project_root,
                manifest,
                source_mp4_sha256=str(report["source_product"]["mp4_sha256"]),
                scene_assets=scene_assets,
                max_bytes=max_project_bytes,
                max_files=max_project_files,
            )
        except (OSError, ValueError, TypeError) as exc:
            failure_codes.append("project_asset_integrity_failed")
            report["project_asset_verification_error"] = f"{type(exc).__name__}: {exc}"
    report["project_assets"] = project_assets

    final_duration = manifest.get("duration_seconds")
    if isinstance(final_duration, bool) or not isinstance(final_duration, (int, float)) or not math.isfinite(final_duration) or final_duration <= 0:
        failure_codes.append("project_duration_invalid")
        shots = []
    elif source_product is not None:
        try:
            shots = _validated_shot_map(manifest, scenes=source_scenes, final_duration=float(final_duration))
        except ValueError:
            shots = []
            failure_codes.append("shot_mapping_unavailable")
    else:
        shots = []
        failure_codes.append("shot_mapping_unavailable")

    if shots:
        report["shot_mapping_status"] = "validated"
        report["shot_count"] = len(shots)

    render_integrity_failures = {
        "project_manifest_hash_mismatch",
        "source_product_binding_failed",
        "project_asset_integrity_failed",
        "project_duration_invalid",
        "shot_mapping_unavailable",
    }
    if render_path.suffix.casefold() != ".mp4":
        failure_codes.append("render_extension_invalid")
    elif render_path.is_symlink() or not render_path.is_file():
        failure_codes.append("render_file")
    else:
        render_bytes = render_path.stat().st_size
        if render_bytes <= 0:
            failure_codes.append("render_file_empty")
        elif render_bytes > max_render_bytes:
            failure_codes.append("render_too_large")
        else:
            report["render_bytes"] = render_bytes
            render_sha = _sha256_file(render_path)
            report["render_sha256"] = render_sha
            if expected_render_sha256 and render_sha != expected_render_sha256:
                failure_codes.append("render_hash_mismatch")
            transitions = manifest.get("transitions", [])
            if not isinstance(transitions, list):
                failure_codes.append("transition_manifest_invalid")
                report["transition_visuals_status"] = "evidence_invalid"
            elif not transitions:
                if manifest.get("transition_visuals_applied") is True:
                    failure_codes.append("transition_manifest_missing")
                    report["transition_visuals_status"] = "evidence_invalid"
                else:
                    report["transition_visuals_verified"] = True
                    report["transition_visuals_status"] = "none_requested"
            elif manifest.get("transition_visuals_applied") is not True:
                failure_codes.append("transition_visuals_not_generated")
                report["transition_visuals_status"] = "not_generated"
            elif transition_evidence_path is None:
                failure_codes.append("transition_visual_evidence_missing")
                report["transition_visuals_status"] = "pending_studio_render"
            else:
                try:
                    transition_evidence = _verify_transition_evidence(
                        transition_evidence_path,
                        project_manifest_sha256=manifest_sha,
                        render_sha256=render_sha,
                        expected_transitions=transitions,
                    )
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    failure_codes.append("transition_visual_evidence_invalid")
                    report["transition_visuals_status"] = "evidence_invalid"
                    report["transition_visuals_evidence_error"] = f"{type(exc).__name__}: {exc}"
                else:
                    report["transition_visuals_verified"] = True
                    report["transition_visuals_status"] = "studio_render_verified"
                    report["transition_visuals_evidence"] = transition_evidence
            integrity_failures = render_integrity_failures | {
                "render_hash_mismatch", "render_file", "render_file_empty",
                "render_too_large", "render_extension_invalid",
            }
            if not any(code in integrity_failures for code in failure_codes):
                metadata = source_product.get("video_metadata", {}) if source_product else {}
                require_audio = isinstance(metadata, dict) and metadata.get("has_audio") is True
                try:
                    technical = inspect_video_file(
                        render_path,
                        ffprobe_path=ffprobe_path,
                        ffmpeg_path=ffmpeg_path,
                        expected_width=manifest.get("width"),
                        expected_height=manifest.get("height"),
                        require_audio=require_audio,
                    )
                except (OSError, ValueError) as exc:
                    technical = {
                        "status": "failed",
                        "checks": {"inspection": {"passed": False, "detail": f"{type(exc).__name__}: {exc}"}},
                        "warnings": [],
                    }
                if not isinstance(technical, dict):
                    technical = {"status": "failed", "checks": {}, "warnings": []}
                report["technical_qa"] = {
                    key: technical.get(key)
                    for key in (
                        "status", "missing_tools", "checks", "metadata",
                        "quality_signals", "audio_quality", "warnings", "sha256",
                    )
                    if key in technical
                }
                if technical.get("status") == "blocked":
                    failure_codes.append("technical_qa_blocked")
                    report["status"] = "blocked"
                elif technical.get("status") != "passed":
                    failure_codes.append("technical_qa_failed")
                elif technical.get("sha256") != render_sha or _sha256_file(render_path) != render_sha:
                    failure_codes.append("render_hash_changed_during_qa")

                if technical.get("status") == "passed" and shots:
                    warnings = list(technical.get("warnings", [])) if isinstance(technical.get("warnings"), list) else []
                    render_fps = (technical.get("metadata") or {}).get("fps") if isinstance(technical.get("metadata"), dict) else None
                    project_fps = manifest.get("fps")
                    if (
                        isinstance(render_fps, (int, float)) and not isinstance(render_fps, bool)
                        and isinstance(project_fps, (int, float)) and not isinstance(project_fps, bool)
                        and not math.isclose(float(render_fps), float(project_fps), rel_tol=0.01, abs_tol=0.05)
                    ):
                        warnings.append({
                            "code": "render_fps_differs_from_project",
                            "message": "Studio export frame rate differs from the OpenMotion project frame rate",
                            "project_fps": project_fps,
                            "render_fps": render_fps,
                        })
                    try:
                        mapped = map_warnings_to_storyboard_scenes(warnings, {"scenes": shots})
                    except (TypeError, ValueError):
                        mapped = []
                        failure_codes.append("warning_mapping_failed")
                    report["warning_mapping"] = mapped
                    report["warning_mapping_status"] = (
                        "complete" if all(item.get("mapping_status") != "outside_storyboard" for item in mapped)
                        else "incomplete"
                    )
                    if report["warning_mapping_status"] != "complete":
                        failure_codes.append("warning_mapping_incomplete")

                try:
                    project_tree_after, _, _ = _project_tree_identity(
                        project_root, excluded_file=render_path,
                        max_files=max_project_files, max_bytes=max_project_bytes,
                    )
                except (OSError, ValueError):
                    project_tree_after = None
                if project_tree_after != project_tree_sha:
                    failure_codes.append("project_changed_during_qa")

    if report["status"] != "blocked":
        report["status"] = "passed" if not failure_codes else "failed"
    report["render_verified"] = (
        report["status"] == "passed"
        and report["source_product"]["verified"] is True
        and report["transition_visuals_verified"] is True
    )
    report["failure_codes"] = sorted(set(failure_codes))
    report["notes"] = [
        "Technical FFprobe and full-decode acceptance only; it is not human visual or audio review.",
        "Studio transition effects, captions, creative intent and rights require separate review.",
        "Studio transition effects require a bound pixel-level render evidence record when transitions are declared.",
    ]
    if report_path is not None:
        report["report_file"] = report_path.name
        _write_report_exclusive(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bind OpenMotion Studio MP4 technical QA to a verified Muse source product and project",
    )
    parser.add_argument("--rendered-mp4", required=True)
    parser.add_argument("--project-manifest", required=True)
    parser.add_argument("--products-root", required=True)
    parser.add_argument("--initiative-id", required=True)
    parser.add_argument("--version-id", required=True)
    parser.add_argument("--output-report", required=True)
    parser.add_argument("--expected-render-sha256")
    parser.add_argument("--expected-project-manifest-sha256")
    parser.add_argument("--transition-evidence")
    parser.add_argument("--max-render-bytes", type=int, default=DEFAULT_MAX_RENDER_BYTES)
    parser.add_argument("--max-project-bytes", type=int, default=DEFAULT_MAX_PROJECT_BYTES)
    parser.add_argument("--max-project-files", type=int, default=DEFAULT_MAX_PROJECT_FILES)
    parser.add_argument("--ffprobe")
    parser.add_argument("--ffmpeg")
    args = parser.parse_args(argv)

    inventory = discover_media_tools()
    discovered = {item.tool_id: item.executable for item in inventory.tools}
    try:
        report = inspect_openmotion_render(
            args.rendered_mp4,
            args.project_manifest,
            products_root=args.products_root,
            initiative_id=args.initiative_id,
            version_id=args.version_id,
            ffprobe_path=args.ffprobe or discovered.get("ffprobe"),
            ffmpeg_path=args.ffmpeg or discovered.get("ffmpeg"),
            expected_render_sha256=args.expected_render_sha256,
            expected_project_manifest_sha256=args.expected_project_manifest_sha256,
            transition_evidence_path=args.transition_evidence,
            max_render_bytes=args.max_render_bytes,
            max_project_bytes=args.max_project_bytes,
            max_project_files=args.max_project_files,
            output_report=args.output_report,
        )
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({
            "schema": REPORT_SCHEMA,
            "status": "failed",
            "render_verified": False,
            "publication_approved": False,
            "failure_codes": ["input_or_report_invalid"],
            "error": f"{type(exc).__name__}: {exc}",
        }, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["status"] == "passed" else (2 if report["status"] == "blocked" else 1)


