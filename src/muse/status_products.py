"""Read-only product catalog, verification, subtitle review, and initiative timeline builders (extracted from status_api)."""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from muse.product_builder import LocalProductBuilder, ProductBuildError


class VideoProductBuilder:
    """Lazy compatibility facade: keep unrelated dashboard APIs importable if video extras are broken."""

    def __init__(self, workspace):
        self.workspace = Path(workspace)

    def _implementation(self):
        from muse.video_product_builder import VideoProductBuilder as Implementation
        return Implementation(self.workspace)

    def build_from_prompt(self, *args, **kwargs):
        return self._implementation().build_from_prompt(*args, **kwargs)

    def package_approved_subtitle_revision(self, *args, **kwargs):
        return self._implementation().package_approved_subtitle_revision(*args, **kwargs)

    def _source(self, *args, **kwargs):
        return self._implementation()._source(*args, **kwargs)

    @staticmethod
    def verify_path(*args, **kwargs):
        from muse.video_product_builder import VideoProductBuilder as Implementation
        return Implementation.verify_path(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._implementation(), name)



def _verified_product_files(products_dir: str | Path, initiative_id: str, version: str):
    if not re.fullmatch(r"[0-9a-f]{32}", initiative_id) or not re.fullmatch(r"[0-9a-f]{20}", version):
        raise ValueError("invalid product identity")
    root = Path(products_dir)
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError("product root and parent must not be symlinks")
    root = root.resolve()
    initiative_root = root / initiative_id
    product_dir = initiative_root / version
    if initiative_root.is_symlink() or product_dir.is_symlink():
        raise ValueError("product path must not contain symlinks")
    if not product_dir.is_dir() or product_dir.resolve().parent != initiative_root.resolve():
        raise FileNotFoundError("product not found")
    manifest_path = product_dir / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise FileNotFoundError("product manifest not found")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files")
    if manifest.get("product_kind") == "video_talking_head":
        expected = {"README.md", "video.mp4", "subtitles.srt", "review.json", "qa-report.json", "product.zip"}
        if (manifest.get("initiative_id") != initiative_id or manifest.get("version_id") != version
                or not isinstance(files, dict) or set(files) != expected):
            raise ValueError("talking-head product manifest is invalid")
        resolved = {}
        for name, digest in files.items():
            path = product_dir / name
            if (path.is_symlink() or not path.is_file() or path.resolve().parent != product_dir.resolve()
                    or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
                raise ValueError("talking-head product file is missing or unsafe")
            if path.stat().st_size > 2 * 1024 * 1024 * 1024:
                raise ValueError("talking-head product file exceeds the 2 GiB limit")
            checksum = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != digest:
                raise ValueError("talking-head product file integrity check failed")
            resolved[name] = (path, None if name in {"video.mp4", "product.zip"} else path.read_bytes())
        with zipfile.ZipFile(resolved["product.zip"][0]) as archive:
            if set(archive.namelist()) != expected - {"product.zip"} or archive.testzip() is not None:
                raise ValueError("talking-head product ZIP structure or CRC is invalid")
            for name in expected - {"product.zip"}:
                member_hash = hashlib.sha256()
                with archive.open(name) as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        member_hash.update(chunk)
                if member_hash.hexdigest() != files[name]:
                    raise ValueError("talking-head product ZIP member does not match its manifest")
        return product_dir, manifest, resolved
    if manifest.get("product_kind") == "video_creator":
        VideoProductBuilder.verify_path(root, initiative_id, version)
        resolved = {}
        for name in ("README.md", "storyboard.json", "video.mp4", "product.zip", "qa-report.json"):
            path = product_dir / name
            if name == "qa-report.json" and not path.is_file():
                continue
            resolved[name] = (path, None if name in {"video.mp4", "product.zip"} else path.read_bytes())
        return product_dir, manifest, resolved
    expected = {"index.html", "README.md", "product.zip"}
    if manifest.get("initiative_id") != initiative_id or not isinstance(files, dict) or set(files) != expected:
        raise ValueError("product manifest is invalid")
    resolved_files = {}
    for name, digest in files.items():
        path = product_dir / name
        if path.is_symlink() or not path.is_file() or path.resolve().parent != product_dir.resolve():
            raise FileNotFoundError("product file missing or unsafe")
        body = path.read_bytes()
        if len(body) > 20 * 1024 * 1024 or hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("product file integrity check failed")
        resolved_files[name] = (path, body)
    try:
        LocalProductBuilder._validate_html(resolved_files["index.html"][1].decode("utf-8"))
    except (UnicodeDecodeError, ProductBuildError) as exc:
        raise ValueError("product HTML does not match the trusted offline template") from exc
    with zipfile.ZipFile(resolved_files["product.zip"][0]) as archive:
        if set(archive.namelist()) != {"index.html", "README.md"} or archive.testzip() is not None:
            raise ValueError("product package structure is invalid")
        if archive.read("index.html") != resolved_files["index.html"][1]:
            raise ValueError("product package HTML mismatch")
        if archive.read("README.md") != resolved_files["README.md"][1]:
            raise ValueError("product package README mismatch")
    return product_dir, manifest, resolved_files

def _creator_initiative_map(products_root: Path) -> dict[str, str]:
    """Resolve product-directory identities to their owning Creator Initiatives."""
    database = products_root.parent / "initiatives" / "muse.sqlite3"
    if database.is_symlink() or database.parent.is_symlink() or not database.is_file():
        return {}
    uri = "file:" + quote(database.resolve().as_posix(), safe="/:") + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=3)
        try:
            rows = connection.execute(
                "SELECT initiative_id,details_json FROM initiative_events "
                "WHERE event_type='product_built' ORDER BY sequence DESC LIMIT 10000"
            ).fetchall()
        finally:
            connection.close()
    except (OSError, sqlite3.Error):
        return {}
    mapping: dict[str, str] = {}
    for initiative_id, encoded in rows:
        if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
            continue
        try:
            details = json.loads(encoded)
        except (TypeError, json.JSONDecodeError):
            continue
        relative_path = details.get("relative_path") if isinstance(details, dict) else None
        if isinstance(relative_path, str) and relative_path.startswith("data/products/"):
            mapping.setdefault(relative_path, initiative_id)
    return mapping


def _safe_storyboard_warning_mapping(mapping: object, warning: dict[str, Any]) -> dict[str, Any] | None:
    """Return a bounded, path-safe storyboard mapping for one verified QA warning."""
    if not isinstance(mapping, dict):
        return None
    if (mapping.get("code") != warning.get("code")
            or mapping.get("start_seconds") != warning.get("start_seconds")
            or mapping.get("duration_seconds") != warning.get("duration_seconds")):
        return None
    status = mapping.get("mapping_status")
    if status not in {"mapped", "outside_storyboard", "not_time_based"}:
        return None
    matches = []
    raw_matches = mapping.get("storyboard_matches")
    if isinstance(raw_matches, list):
        for match in raw_matches[:12]:
            if not isinstance(match, dict):
                continue
            scene_id = match.get("scene_id")
            source_file = match.get("source_file")
            if (not isinstance(scene_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", scene_id)
                    or not isinstance(source_file, str)
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,179}", source_file)
                    or source_file in {".", ".."}):
                continue
            numeric_keys = (
                "scene_start_seconds", "scene_end_seconds", "overlap_start_seconds",
                "overlap_end_seconds", "overlap_seconds",
            )
            values = [match.get(key) for key in numeric_keys]
            if any(isinstance(value, bool) or not isinstance(value, (int, float))
                   or not math.isfinite(value) or value < 0 for value in values):
                continue
            scene_start, scene_end, overlap_start, overlap_end, overlap_seconds = map(float, values)
            warning_start = float(warning["start_seconds"])
            warning_end = warning_start + float(warning["duration_seconds"])
            if (scene_end <= scene_start or overlap_end <= overlap_start
                    or overlap_start < scene_start - 1e-5 or overlap_end > scene_end + 1e-5
                    or overlap_start < warning_start - 1e-5 or overlap_end > warning_end + 1e-5
                    or abs((overlap_end - overlap_start) - overlap_seconds) > 1e-4):
                continue
            matches.append({
                "scene_id": scene_id, "source_file": source_file,
                "scene_start_seconds": scene_start, "scene_end_seconds": scene_end,
                "overlap_start_seconds": overlap_start, "overlap_end_seconds": overlap_end,
                "overlap_seconds": overlap_seconds,
            })
    if status == "mapped" and not matches:
        return None
    return {"mapping_status": status, "storyboard_matches": matches}


def build_products(
    products_dir: str | Path,
    *,
    limit: int = 50,
    verified_files_fn=None,
    subtitle_review_fn=None,
) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    root = Path(products_dir)
    if root.is_symlink() or not root.is_dir():
        return []
    verify_files = verified_files_fn if verified_files_fn is not None else _verified_product_files
    find_subtitle_review = subtitle_review_fn if subtitle_review_fn is not None else _find_product_subtitle_review
    rows = []
    creator_initiatives = _creator_initiative_map(root)
    for initiative_root in sorted(root.iterdir(), key=lambda item: item.name):
        if initiative_root.is_symlink() or not initiative_root.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", initiative_root.name):
            continue
        for product_dir in sorted(initiative_root.iterdir(), key=lambda item: item.name):
            if product_dir.is_symlink() or not product_dir.is_dir() or not re.fullmatch(r"[0-9a-f]{20}", product_dir.name):
                continue
            try:
                _, manifest, files = verify_files(root, initiative_root.name, product_dir.name)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, json.JSONDecodeError):
                continue
            modified = max(path.stat().st_mtime for path, _ in files.values())
            product_kind = manifest.get("product_kind", "offline_product")
            row = {
                "id": initiative_root.name + "-" + product_dir.name,
                "initiative_id": initiative_root.name,
                "creator_initiative_id": creator_initiatives.get(
                    f"data/products/{initiative_root.name}/{product_dir.name}"
                ),
                "creator_feedback_enabled": (
                    f"data/products/{initiative_root.name}/{product_dir.name}" in creator_initiatives
                ),
                "version_id": product_dir.name,
                "name": manifest.get("title") if isinstance(manifest.get("title"), str) else "Muse 本地产品 " + initiative_root.name[:8],
                "kind": product_kind,
                "status": manifest.get("status", "testing"),
                "version": "v" + str(manifest.get("builder_version", 1)),
                "size_bytes": files["product.zip"][0].stat().st_size,
                "modified_at": datetime.fromtimestamp(modified, timezone.utc).isoformat(),
                "download_path": f"/api/v1/products/{initiative_root.name}/{product_dir.name}/download",
                "preview_path": f"/api/v1/products/{initiative_root.name}/{product_dir.name}/preview",
            }
            if product_kind in {"video_creator", "video_talking_head"}:
                row["video_path"] = f"/api/v1/products/{initiative_root.name}/{product_dir.name}/video"
                row["video_bytes"] = files["video.mp4"][0].stat().st_size
            if product_kind == "video_creator":
                storyboard_entry = files.get("storyboard.json")
                if storyboard_entry and isinstance(storyboard_entry[1], bytes):
                    try:
                        storyboard_data = json.loads(storyboard_entry[1].decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        storyboard_data = {}
                    if isinstance(storyboard_data, dict):
                        narration_data = storyboard_data.get("narration")
                        synthesis = narration_data.get("synthesis") if isinstance(narration_data, dict) else None
                        if isinstance(synthesis, dict):
                            engine = synthesis.get("engine")
                            model_repo = synthesis.get("model_repo")
                            model_revision = synthesis.get("model_revision")
                            license_name = synthesis.get("license")
                            audio_sha256 = synthesis.get("audio_sha256")
                            non_commercial = synthesis.get("non_commercial")
                            reference_sources = synthesis.get("reference_audio_sources")
                            if (isinstance(engine, str) and re.fullmatch(r"[a-z0-9_-]{1,80}", engine)
                                    and isinstance(license_name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", license_name)
                                    and isinstance(audio_sha256, str) and re.fullmatch(r"[0-9a-f]{64}", audio_sha256)
                                    and isinstance(non_commercial, bool)):
                                narration_summary = {
                                    "engine": engine, "license": license_name,
                                    "non_commercial": non_commercial, "audio_sha256": audio_sha256,
                                }
                                if isinstance(model_repo, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_repo):
                                    narration_summary["model_repo"] = model_repo
                                if isinstance(model_revision, str) and re.fullmatch(r"[0-9a-f]{40,64}", model_revision):
                                    narration_summary["model_revision"] = model_revision
                                if isinstance(reference_sources, list):
                                    narration_summary["reference_source_count"] = min(len(reference_sources), 32)
                                row["narration"] = narration_summary
                    raw_scenes = storyboard_data.get("scenes", []) if isinstance(storyboard_data, dict) else []
                    safe_scenes = []
                    if isinstance(raw_scenes, list):
                        for scene in raw_scenes[:100]:
                            if not isinstance(scene, dict):
                                continue
                            scene_id = scene.get("id")
                            source_asset = scene.get("source_asset")
                            if not isinstance(scene_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", scene_id):
                                continue
                            if not isinstance(source_asset, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,179}", source_asset) or source_asset in {".", ".."}:
                                continue
                            summary = {"scene_id": scene_id, "source_asset": source_asset}
                            camera_move = scene.get("camera_move")
                            if camera_move in {"push_in", "drift_left", "pull_out", "rise", "drift_right"}:
                                summary["camera_move"] = camera_move
                            for key in ("timeline_start_seconds", "timeline_end_seconds", "duration_seconds", "transition_in_seconds", "transition_out_seconds"):
                                value = scene.get(key)
                                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
                                    summary[key] = value
                            if ("timeline_start_seconds" in summary and "timeline_end_seconds" in summary
                                    and summary["timeline_end_seconds"] < summary["timeline_start_seconds"]):
                                summary.pop("timeline_start_seconds", None)
                                summary.pop("timeline_end_seconds", None)
                            safe_scenes.append(summary)
                    if safe_scenes:
                        row["scene_timeline"] = safe_scenes
                metadata = manifest.get("video_metadata", {})
                if isinstance(metadata, dict):
                    motion = metadata.get("motion")
                    if isinstance(motion, dict):
                        motion_summary = {
                            key: value[:80] for key in ("profile", "renderer", "remotion_version", "composition_id", "transition", "audio_mode")
                            if isinstance((value := motion.get(key)), str) and value and len(value) <= 80
                        }
                        for key in ("transition_seconds", "scene_transition_seconds", "scene_count", "intro_seconds", "outro_seconds"):
                            value = motion.get(key)
                            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):                                motion_summary[key] = value
                        if motion_summary:
                            row["motion"] = motion_summary
                    metric_keys = (
                        "duration_seconds", "fps", "frames", "width", "height",
                        "encoder", "model", "seed", "steps", "aspect_ratio",
                    )
                    row["video_metrics"] = {
                        key: value for key in metric_keys
                        if isinstance((value := metadata.get(key)), (str, int, float))
                        and not isinstance(value, bool)
                        and (not isinstance(value, float) or math.isfinite(value))
                    }
                    motion_duration = motion.get("duration_seconds") if isinstance(motion, dict) else None
                    if (isinstance(motion_duration, (int, float)) and not isinstance(motion_duration, bool)
                            and math.isfinite(motion_duration)):
                        row["video_metrics"]["duration_seconds"] = motion_duration
                        fps_value = row["video_metrics"].get("fps")
                        if isinstance(fps_value, (int, float)) and not isinstance(fps_value, bool) and math.isfinite(fps_value):
                            row["video_metrics"]["frames"] = max(0, int(round(float(fps_value) * float(motion_duration))))
                manifest_files = manifest.get("files", {})
                quality_gate = manifest.get("quality_gate")
                human_review_raw = manifest.get("human_review")
                human_review_safe: dict[str, Any] | None = None
                if isinstance(human_review_raw, dict):
                    hr_status = human_review_raw.get("status")
                    hr_decision = human_review_raw.get("decision")
                    hr_reviewer = human_review_raw.get("reviewer")
                    hr_reviewed_at = human_review_raw.get("reviewed_at")
                    hr_notes = human_review_raw.get("notes")
                    hr_test_fixture = human_review_raw.get("test_fixture") is True
                    hr_passphrase_verified = human_review_raw.get("passphrase_verified") is True
                    hr_bound_video = human_review_raw.get("bound_video_sha256")
                    hr_bound_subtitles = human_review_raw.get("bound_subtitles_sha256")
                    hr_bound_voiceover = human_review_raw.get("bound_voiceover_sha256")

                    def _live_sha(p: Path) -> str | None:
                        if not p.is_file() or p.is_symlink():
                            return None
                        h = hashlib.sha256()
                        with p.open("rb") as fh:
                            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                                h.update(chunk)
                        return h.hexdigest()

                    live_video_sha = _live_sha(product_dir / "video.mp4")
                    live_srt_sha = _live_sha(product_dir / "subtitles.srt")
                    live_wav_sha = _live_sha(product_dir / "review_package" / "voiceover.wav")
                    video_hash_matches = (
                        isinstance(hr_bound_video, str)
                        and isinstance(live_video_sha, str)
                        and hmac.compare_digest(hr_bound_video, live_video_sha)
                    )
                    srt_hash_matches = (
                        live_srt_sha is None
                        or (isinstance(hr_bound_subtitles, str) and hmac.compare_digest(hr_bound_subtitles, live_srt_sha))
                    )
                    wav_hash_matches = (
                        live_wav_sha is None
                        or (isinstance(hr_bound_voiceover, str) and hmac.compare_digest(hr_bound_voiceover, live_wav_sha))
                    )
                    hash_binding_valid = video_hash_matches and srt_hash_matches and wav_hash_matches
                    hr_hmac_algo = human_review_raw.get("hmac_algorithm")
                    hr_hmac_tag = human_review_raw.get("hmac_tag")
                    hr_bound_fp = human_review_raw.get("passphrase_file_fingerprint")
                    hmac_present = (
                        hr_hmac_algo == "hmac-sha256-scrypt"
                        and isinstance(hr_hmac_tag, str)
                        and len(hr_hmac_tag) == 64
                        and all(ch in "0123456789abcdef" for ch in hr_hmac_tag)
                    )
                    live_pass_fp = _live_sha(root.parent / "security" / "human_review_passphrase.json")
                    passphrase_fingerprint_valid = (
                        isinstance(hr_bound_fp, str)
                        and isinstance(live_pass_fp, str)
                        and hmac.compare_digest(hr_bound_fp, live_pass_fp)
                    )
                    hr_approved = (
                        human_review_raw.get("approved") is True
                        and not hr_test_fixture
                        and hr_passphrase_verified
                        and hmac_present
                        and passphrase_fingerprint_valid
                        and hr_decision == "approved"
                        and isinstance(hr_reviewer, str)
                        and (hr_reviewer.startswith("user:") or hr_reviewer.startswith("human:"))
                        and hash_binding_valid
                    )
                    review_pkg_exists = (product_dir / "review_package" / "review-package.json").is_file()
                    if hr_decision == "approved" and not hash_binding_valid:
                        safe_status = "invalidated_hash_mismatch"
                    elif hr_decision == "approved" and not passphrase_fingerprint_valid:
                        safe_status = "invalidated_fingerprint_mismatch"
                    elif hr_decision == "approved" and not hmac_present:
                        safe_status = "invalidated_hmac_missing"
                    else:
                        safe_status = (
                            hr_status
                            if hr_status in {"pending", "approved", "approved_test_fixture", "rejected", "changes_requested"}
                            else "unknown"
                        )
                    cli_approve_cmd = (
                        f"python -m muse.one_click_video approve-review "
                        f"--initiative-id {initiative_root.name} --version-id {product_dir.name}"
                    )
                    cli_verify_cmd = (
                        f"python -m muse.one_click_video verify-publish-auth "
                        f"--initiative-id {initiative_root.name} --version-id {product_dir.name}"
                    )
                    human_review_safe = {
                        "status": safe_status,
                        "approved": hr_approved,
                        "real_human_approved": hr_approved,
                        "test_fixture": hr_test_fixture,
                        "passphrase_verified": hr_passphrase_verified,
                        "hmac_present": hmac_present,
                        "passphrase_fingerprint_valid": passphrase_fingerprint_valid,
                        "hash_binding_valid": hash_binding_valid,
                        "publish_requires_passphrase_reverify": True,
                        "http_approve_enabled": False,
                        "cli_approve_command": cli_approve_cmd,
                        "cli_verify_command": cli_verify_cmd,
                        "decision": hr_decision if hr_decision in {"pending", "approved", "rejected", "changes_requested"} else None,
                        "reviewer": hr_reviewer[:120] if isinstance(hr_reviewer, str) and hr_reviewer else None,
                        "reviewed_at": hr_reviewed_at[:64] if isinstance(hr_reviewed_at, str) and hr_reviewed_at else None,
                        "notes": hr_notes[:300] if isinstance(hr_notes, str) else "",
                        "review_package_ready": review_pkg_exists,
                    }
                    if review_pkg_exists:
                        human_review_safe["review_package_path"] = (
                            f"/api/v1/products/{initiative_root.name}/{product_dir.name}/human-review"
                        )
                    row["human_review"] = human_review_safe
                if isinstance(quality_gate, dict):
                    technical_status = quality_gate.get("status") if quality_gate.get("status") in {"passed", "failed", "blocked"} else "unknown"
                    human_gate_ok = True if human_review_safe is None else bool(human_review_safe["approved"])
                    ready_to_publish = (
                        technical_status == "passed"
                        and quality_gate.get("ready_to_publish") is True
                        and quality_gate.get("warning_review_required") is not True
                        and human_gate_ok
                    )
                    row["quality_gate"] = {
                        "status": technical_status,
                        "status_semantics": quality_gate.get("status_semantics", "technical_mp4_qa_only"),
                        "technical_qa_status": quality_gate.get("technical_qa_status", technical_status),
                        "publication_status": quality_gate.get(
                            "publication_status", "ready" if ready_to_publish else "not_ready"
                        ) if ready_to_publish else (
                            "pending_human_review" if (human_review_safe is not None and not human_review_safe["approved"]) else quality_gate.get("publication_status", "not_ready")
                        ),
                        "publication_blocking_reason": (
                            None if ready_to_publish else (
                                quality_gate.get("publication_blocking_reason", quality_gate.get("blocking_reason"))
                                or ("human_review_required" if human_review_safe is not None else None)
                            )
                        ),
                        "review_warning_count": quality_gate.get("review_warning_count", 0) if isinstance(quality_gate.get("review_warning_count"), int) else 0,
                        "review_warning_codes": [code for code in quality_gate.get("review_warning_codes", []) if isinstance(code, str)][:20] if isinstance(quality_gate.get("review_warning_codes"), list) else [],
                        "warning_review_required": quality_gate.get("warning_review_required") is True,
                        "ready_to_publish": ready_to_publish,
                    }
                noise_floor = manifest.get("noise_floor")
                if isinstance(noise_floor, dict):
                    noise_status = noise_floor.get("status")
                    noise_value = noise_floor.get("value_dbfs")
                    row["noise_floor"] = {
                        "status": noise_status if noise_status in {"measured", "unmeasurable", "unavailable", "not_applicable"} else "unavailable",
                        "value_dbfs": noise_value if isinstance(noise_value, (int, float)) and not isinstance(noise_value, bool) and math.isfinite(noise_value) else None,
                        "detail": noise_floor.get("detail")[:160] if isinstance(noise_floor.get("detail"), str) else "未取得噪声底测量值",
                        "measurement_scope": noise_floor.get("measurement_scope") if isinstance(noise_floor.get("measurement_scope"), str) else "unknown",
                        "window_count": noise_floor.get("window_count") if isinstance(noise_floor.get("window_count"), int) and not isinstance(noise_floor.get("window_count"), bool) and noise_floor.get("window_count") >= 0 else 0,
                        "measured_duration_seconds": noise_floor.get("measured_duration_seconds") if isinstance(noise_floor.get("measured_duration_seconds"), (int, float)) and not isinstance(noise_floor.get("measured_duration_seconds"), bool) and math.isfinite(noise_floor.get("measured_duration_seconds")) and noise_floor.get("measured_duration_seconds") >= 0 else None,
                    }
                subtitle_review = manifest.get("subtitle_review")
                if isinstance(manifest.get("subtitles"), dict):
                    if isinstance(subtitle_review, dict) and subtitle_review.get("human_approved") is True:
                        review_status = "approved"
                        review_available = True
                    else:
                        try:
                            review_document = find_subtitle_review(root.parent.parent, manifest)
                        except FileNotFoundError:
                            review_status = "unavailable"
                            review_available = False
                        except ValueError:
                            review_status = "ambiguous"
                            review_available = False
                        else:
                            review_available = True
                            review_status = "approved" if review_document.get("human_approved") is True else "pending_human_review"
                    row["subtitle_review"] = {
                        "status": review_status,
                        "human_approved": review_status == "approved",
                        "review_available": review_available,
                        **({
                            "approved_by": subtitle_review["approved_by"],
                            "approval_timestamp": subtitle_review["approval_timestamp"],
                            "language": subtitle_review.get("language", "yue"),
                            "muxed_subtitle_codec": subtitle_review.get("muxed_subtitle_codec", "mov_text"),
                        } if review_status == "approved" and isinstance(subtitle_review, dict)
                           and isinstance(subtitle_review.get("approved_by"), str)
                           and isinstance(subtitle_review.get("approval_timestamp"), str) else {}),
                    }
                qa_entry = files.get("qa-report.json")
                if qa_entry and qa_entry[0].is_file():
                    try:
                        qa_report = json.loads(qa_entry[0].read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        qa_report = {}
                    raw_warnings = qa_report.get("warnings", []) if isinstance(qa_report, dict) else []
                    raw_mappings = qa_report.get("storyboard_mapping", []) if isinstance(qa_report, dict) else []
                    safe_warnings = []
                    if isinstance(raw_warnings, list):
                        for warning_index, warning in enumerate(raw_warnings[:50]):
                            if not isinstance(warning, dict) or not isinstance(warning.get("code"), str):
                                continue
                            summary = {
                                "code": warning["code"],
                                "message": warning.get("message", "")[:500] if isinstance(warning.get("message"), str) else "",
                            }
                            start, duration = warning.get("start_seconds"), warning.get("duration_seconds")
                            valid_timing = (
                                isinstance(start, (int, float)) and not isinstance(start, bool)
                                and math.isfinite(start) and start >= 0
                                and isinstance(duration, (int, float)) and not isinstance(duration, bool)
                                and math.isfinite(duration) and duration > 0
                            )
                            if valid_timing:
                                summary["start_seconds"] = start
                                summary["duration_seconds"] = duration
                            threshold = warning.get("review_threshold_seconds")
                            if isinstance(threshold, (int, float)) and not isinstance(threshold, bool) and math.isfinite(threshold):
                                summary["review_threshold_seconds"] = threshold
                            value, unit = warning.get("value"), warning.get("unit")
                            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                                summary["value"] = value
                            if isinstance(unit, str) and unit in {"LUFS", "dBFS", "dB", "seconds"}:
                                summary["unit"] = unit
                            if isinstance(raw_mappings, list) and warning_index < len(raw_mappings):
                                mapping_summary = _safe_storyboard_warning_mapping(raw_mappings[warning_index], warning)
                                if mapping_summary is not None:
                                    summary.update(mapping_summary)
                            safe_warnings.append(summary)
                    row["quality_warnings"] = safe_warnings

                if isinstance(manifest_files, dict):
                    row["video_mp4_sha256"] = manifest_files.get("video.mp4")
                    row["video_package_sha256"] = manifest_files.get("product.zip")
            rows.append(row)
    return sorted(rows, key=lambda item: item["modified_at"], reverse=True)[:limit]



def _find_product_subtitle_review(workspace: str | Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Find the exact run-side subtitle review bound to a verified product's audio/script/SRT."""
    run_root = Path(workspace) / "data" / "prometheus" / "runs"
    if run_root.is_symlink() or not run_root.is_dir():
        raise FileNotFoundError("subtitle review run store is not configured")
    initiative_id = manifest.get("initiative_id")
    version_id = manifest.get("version_id")
    if (not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id)
            or not isinstance(version_id, str) or not re.fullmatch(r"[0-9a-f]{20}", version_id)):
        raise FileNotFoundError("product identity is missing for subtitle review provenance")
    expected_product_path = f"data/products/{initiative_id}/{version_id}"
    narration = manifest.get("narration")
    asr_fact = manifest.get("narration_asr")
    subtitle_fact = manifest.get("subtitles")
    if not isinstance(narration, dict) or not isinstance(asr_fact, dict) or not isinstance(subtitle_fact, dict):
        raise FileNotFoundError("product has no narration subtitle review source")
    expected = {
        "audio_sha256": asr_fact.get("audio_sha256"),
        "model_repo": asr_fact.get("model_repo"),
        "model_revision": asr_fact.get("model_revision"),
        "reference_script": narration.get("script"),
        "raw_asr_transcript": asr_fact.get("transcript"),
        "subtitle_sha256": subtitle_fact.get("sha256"),
    }
    if any(not isinstance(value, str) or not value for value in expected.values()):
        raise FileNotFoundError("product subtitle review binding metadata is incomplete")
    root = run_root.resolve()
    matches: list[dict[str, Any]] = []
    inspected = 0
    for path in root.glob("*/*/subtitle-review.json"):
        inspected += 1
        if inspected > 2000:
            raise ValueError("subtitle review lookup exceeded its bounded run limit")
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            continue
        resolved = path.resolve()
        if resolved.parent.parent.parent != root or resolved.stat().st_size > 512 * 1024:
            continue
        generation_path = resolved.parent / "generation.json"
        if generation_path.is_symlink() or not generation_path.is_file() or generation_path.stat().st_size > 512 * 1024:
            continue
        try:
            generation = json.loads(generation_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        product_source = generation.get("product") if isinstance(generation, dict) else None
        if not isinstance(product_source, dict):
            continue
        relative_product_path = product_source.get("relative_path")
        if (product_source.get("initiative_id") != initiative_id
                or product_source.get("version_id") != version_id
                or not isinstance(relative_product_path, str)
                or relative_product_path.replace("\\", "/") != expected_product_path):
            continue
        try:
            review = json.loads(resolved.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        asr = review.get("asr") if isinstance(review, dict) else None
        if not isinstance(asr, dict):
            continue
        subtitle_file = review.get("subtitle_file")
        if (not isinstance(subtitle_file, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}\.srt", subtitle_file)):
            continue
        if any((
            asr.get("audio_sha256") != expected["audio_sha256"],
            asr.get("model_repo") != expected["model_repo"],
            asr.get("model_revision") != expected["model_revision"],
            review.get("reference_script") != expected["reference_script"],
            review.get("raw_asr_transcript") != expected["raw_asr_transcript"],
        )):
            continue
        srt_path = resolved.parent / subtitle_file
        if srt_path.is_symlink() or not srt_path.is_file() or srt_path.stat().st_size > 4 * 1024 * 1024:
            continue
        if hashlib.sha256(srt_path.read_bytes()).hexdigest() != expected["subtitle_sha256"]:
            continue
        segments = review.get("segments")
        if (review.get("schema_version") != 1 or not isinstance(segments, list)
                or not 1 <= len(segments) <= 500 or review.get("subtitle_cue_count") != len(segments)):
            continue
        matches.append(review)
        if len(matches) > 1:
            raise ValueError("multiple subtitle review documents match this product; manual reconciliation is required")
    if not matches:
        raise FileNotFoundError("matching subtitle review document not found")
    return matches[0]

def build_initiative_timeline(
    initiative_db: str | Path, initiative_id: str, *, limit: int = 100,
) -> dict[str, Any] | None:
    """Read a bounded, allowlisted initiative timeline without creating or mutating its database."""
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("invalid initiative id")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    path = Path(initiative_db)
    if not path.is_file():
        raise FileNotFoundError("initiative store is not configured")
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=3)
    connection.row_factory = sqlite3.Row
    try:
        try:
            initiative = connection.execute(
                """SELECT id,title,kind,status,created_at,updated_at
                FROM creator_initiatives WHERE id=?""",
                (initiative_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
        if initiative is None:
            return None
        history_complete = False
        try:
            rows = connection.execute(
                """SELECT id,event_type,from_status,to_status,actor,source,
                    details_json,created_at,sequence
                FROM (
                    SELECT * FROM initiative_events WHERE initiative_id=?
                    ORDER BY sequence DESC LIMIT ?
                ) ORDER BY sequence ASC""",
                (initiative_id, limit),
            ).fetchall()
            history_complete = connection.execute(
                """SELECT 1 FROM initiative_events
                WHERE initiative_id=? AND event_type='created' LIMIT 1""",
                (initiative_id,),
            ).fetchone() is not None
        except sqlite3.OperationalError:
            rows = []
            history_complete = False
        events = []
        event_order: dict[str, int] = {}
        for row in rows:
            try:
                details = json.loads(row["details_json"])
            except (TypeError, json.JSONDecodeError):
                details = {}
            if not isinstance(details, dict):
                details = {}
            event_type = row["event_type"]
            if event_type == "feedback_recorded":
                details = {
                    "feedback_id": details.get("feedback_id")
                    if isinstance(details.get("feedback_id"), str)
                    and re.fullmatch(r"[0-9a-f]{32}", details["feedback_id"]) else "",
                    "decision": details.get("decision")
                    if details.get("decision") in {"accept", "revise", "reject"} else "",
                    "evolution_cycle_id": details.get("evolution_cycle_id")
                    if isinstance(details.get("evolution_cycle_id"), str)
                    and re.fullmatch(r"cycle_[0-9a-f]{32}", details["evolution_cycle_id"]) else None,
                }
            elif event_type == "product_built":
                relative_path = details.get("relative_path")
                if (
                    not isinstance(relative_path, str)
                    or not relative_path.startswith("data/products/")
                    or chr(92) in relative_path
                    or ".." in relative_path.split("/")
                ):
                    relative_path = ""
                artifact = details.get("artifact_metadata")
                if not isinstance(artifact, dict):
                    artifact = {}
                artifact_allowlist = {
                    key: artifact[key] for key in (
                        "mp4_sha256", "manifest_sha256", "storyboard_sha256", "readme_sha256",
                        "source_asset_hashes", "generation_metadata", "validation",
                        "evolution_cycle_id", "product_id", "version_id",
                    ) if key in artifact
                }
                details = {
                    "relative_path": relative_path,
                    "package_sha256": details.get("package_sha256")
                    if isinstance(details.get("package_sha256"), str)
                    and re.fullmatch(r"[0-9a-f]{64}", details["package_sha256"]) else "",
                    "validated": details.get("validated") is True,
                    "artifact_metadata": artifact_allowlist,
                }
            elif event_type == "status_changed":
                details = {"outcome_recorded": details.get("outcome_recorded") is True}
            else:
                details = {}
            events.append({
                "id": row["id"],
                "event_type": event_type,
                "from_status": row["from_status"],
                "to_status": row["to_status"],
                "actor": row["actor"],
                "source": row["source"],
                "created_at": row["created_at"],
                "details": details,
            })
            event_order[row["id"]] = row["sequence"]
        try:
            links = connection.execute(
                "SELECT id,knowledge_node_id,node_type,relationship,evolution_cycle_id,created_at "
                "FROM initiative_knowledge_links WHERE initiative_id=? ORDER BY created_at,id LIMIT ?",
                (initiative_id, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            links = []
        for link in links:
            events.append({
                "id": link["id"], "event_type": "knowledge_linked",
                "from_status": None, "to_status": None, "actor": "system",
                "source": "research_knowledge", "created_at": link["created_at"],
                "details": {
                    "knowledge_node_id": link["knowledge_node_id"],
                    "node_type": link["node_type"], "relationship": link["relationship"],
                    "evolution_cycle_id": link["evolution_cycle_id"],
                },
            })
            event_order[link["id"]] = 2**63 - 1
        try:
            failures = connection.execute(
                "SELECT id,failure_code,error_type,evolution_cycle_id,created_at "
                "FROM initiative_failures WHERE initiative_id=? ORDER BY created_at,id LIMIT ?",
                (initiative_id, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            failures = []
        for failure in failures:
            events.append({
                "id": failure["id"], "event_type": "product_failed",
                "from_status": None, "to_status": None, "actor": "system",
                "source": "video_product_job", "created_at": failure["created_at"],
                "details": {
                    "failure_code": failure["failure_code"],
                    "error_type": failure["error_type"],
                    "evolution_cycle_id": failure["evolution_cycle_id"] or None,
                },
            })
            event_order[failure["id"]] = 2**63 - 1
        events.sort(key=lambda item: (
            item["created_at"], event_order.get(item["id"], 2**63 - 1), item["id"]
        ))
        return {
            "initiative": dict(initiative),
            "events": events,
            "history_complete": history_complete,
        }
    finally:
        connection.close()

