"""Standalone verification routine for Muse video product packages.

Extracted from video_product_builder.py behind VideoProductBuilder.verify_path.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import zipfile
from pathlib import Path
from typing import Any


def verify_video_product_path(products_root: str | Path, initiative_id: str, version: str, *, error_cls: type[Exception], max_product_bytes: int, hash_file_fn: Any) -> dict[str, Any]:
    root = Path(products_root)
    if root.is_symlink() or root.parent.is_symlink():
        raise error_cls("video product root must not contain symlinks")
    if not re.fullmatch(r"[0-9a-f]{32}", initiative_id) or not re.fullmatch(r"[0-9a-f]{20}", version):
        raise ValueError("invalid video product identity")
    initiative_root = root / initiative_id
    directory = initiative_root / version
    if initiative_root.is_symlink() or directory.is_symlink() or not directory.is_dir() or directory.resolve().parent != initiative_root.resolve():
        raise FileNotFoundError("video product not found")
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise error_cls("video product manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    recipe_provenance = manifest.get("recipe_provenance")
    if recipe_provenance is not None and (
        not isinstance(recipe_provenance, dict)
        or recipe_provenance.get("schema_version") != 1
        or recipe_provenance.get("relationship") != "recipe_reference"
        or not isinstance(recipe_provenance.get("recipe_sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", recipe_provenance["recipe_sha256"])
    ):
        raise error_cls("video recipe provenance is invalid")
    legacy_expected = {"README.md", "storyboard.json", "video.mp4", "product.zip"}
    qa_expected = legacy_expected | {"qa-report.json"}
    subtitle_expected = qa_expected | {"subtitles.srt"}
    reviewed_subtitle_expected = subtitle_expected | {"subtitle-review.json"}
    clip_expected = qa_expected | {"clip-captions.srt"}
    visual_qa_expected = qa_expected | {"visual-quality-report.json"}
    visual_subtitle_expected = subtitle_expected | {"visual-quality-report.json"}
    visual_reviewed_subtitle_expected = reviewed_subtitle_expected | {"visual-quality-report.json"}
    visual_clip_expected = clip_expected | {"visual-quality-report.json"}
    files = manifest.get("files")
    background_music_manifest = manifest.get("background_music")
    background_music_provenance_keys = {"license", "source_url", "attribution", "modifications"}
    has_background_music_provenance = (
        isinstance(background_music_manifest, dict)
        and background_music_provenance_keys.issubset(background_music_manifest)
    )
    expected_file_sets = (
        legacy_expected, qa_expected, subtitle_expected, reviewed_subtitle_expected, clip_expected,
        visual_qa_expected, visual_subtitle_expected, visual_reviewed_subtitle_expected, visual_clip_expected,
    )
    allowed_file_sets = list(expected_file_sets)
    if has_background_music_provenance:
        allowed_file_sets.extend(
            expected_set | {"publish-copy.md"}
            for expected_set in expected_file_sets if "qa-report.json" in expected_set
        )
    if (manifest.get("product_kind") != "video_creator" or manifest.get("initiative_id") != initiative_id
            or manifest.get("version_id") != version or not isinstance(files, dict)
            or not any(set(files) == expected_set for expected_set in allowed_file_sets)
            or ("publish-copy.md" in files) != has_background_music_provenance):
        raise error_cls("video product manifest is invalid")
    scene_assets = manifest.get("scene_assets", [])
    if not isinstance(scene_assets, list) or len(scene_assets) > 20:
        raise error_cls("video scene asset manifest is invalid")
    scene_asset_paths: dict[str, Path] = {}
    for index, fact in enumerate(scene_assets, start=1):
        if not isinstance(fact, dict):
            raise error_cls("video scene asset metadata is invalid")
        name, archive_path = fact.get("name"), fact.get("archive_path")
        size, digest = fact.get("bytes"), fact.get("sha256")
        if (fact.get("order") != index or not isinstance(name, str) or Path(name).name != name
                or not name.lower().endswith(".mp4") or archive_path != f"scenes/{name}"
                or isinstance(size, bool) or not isinstance(size, int) or size <= 0
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or archive_path in scene_asset_paths):
            raise error_cls("video scene asset provenance is invalid")
        asset_path = directory / archive_path
        scenes_dir = directory / "scenes"
        if (scenes_dir.is_symlink() or asset_path.is_symlink() or not asset_path.is_file()
                or not asset_path.resolve().is_relative_to(directory.resolve())
                or asset_path.stat().st_size != size or hash_file_fn(asset_path) != digest):
            raise error_cls("video scene asset is missing, unsafe or has changed")
        scene_asset_paths[archive_path] = asset_path

    expected = set(files)
    resolved: dict[str, tuple[Path, bytes | None]] = {}
    for name, digest in files.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.resolve().parent != directory.resolve():
            raise error_cls("video product file is missing or unsafe")
        if path.stat().st_size > max_product_bytes or hash_file_fn(path) != digest:
            raise error_cls("video product file integrity check failed")
        resolved[name] = (path, None if name in {"video.mp4", "product.zip"} else path.read_bytes())

    visual_quality = None
    visual_quality_report_sha256 = None
    visual_quality_summary = manifest.get("visual_quality")
    if "visual-quality-report.json" in expected:
        visual_report_path = resolved["visual-quality-report.json"][0]
        if visual_report_path.stat().st_size > 2 * 1024 * 1024:
            raise error_cls("video visual quality report exceeds the 2 MiB limit")
        try:
            visual_quality = json.loads(visual_report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise error_cls("video visual quality report is invalid") from exc
        visual_quality_report_sha256 = files["visual-quality-report.json"]
        signals = visual_quality.get("signals") if isinstance(visual_quality, dict) else None
        frames = visual_quality.get("frames") if isinstance(visual_quality, dict) else None
        if (not isinstance(visual_quality, dict)
                or visual_quality.get("schema_version") != 1
                or visual_quality.get("status") not in {"observed", "unavailable"}
                or visual_quality.get("semantic_recognition") is not False
                or not isinstance(frames, list) or len(frames) > 48
                or not isinstance(signals, list) or len(signals) > 512
                or not isinstance(visual_quality_summary, dict)
                or visual_quality_summary.get("report") != "visual-quality-report.json"
                or visual_quality_summary.get("sha256") != visual_quality_report_sha256
                or visual_quality_summary.get("status") != visual_quality.get("status")
                or visual_quality_summary.get("method") != visual_quality.get("method")
                or visual_quality_summary.get("signal_count") != len(signals)
                or visual_quality_summary.get("semantic_recognition") is not False
                or visual_quality_summary.get("review_required") is not True):
            raise error_cls("video visual quality report is not bound to the product manifest")
    elif visual_quality_summary is not None:
        raise error_cls("video visual quality metadata exists without its report artifact")

    subtitle_fact = manifest.get("subtitles")
    narration_asr = manifest.get("narration_asr")
    background_music_fact = manifest.get("background_music")
    if background_music_fact is not None and not isinstance(background_music_fact, dict):
        raise error_cls("video background music manifest is invalid")
    if background_music_fact is not None and manifest.get("narration") is None:
        raise error_cls("video background music requires a narration manifest")
    if background_music_fact is not None:
        provenance_present = background_music_provenance_keys.intersection(background_music_fact)
        if provenance_present and not background_music_provenance_keys.issubset(background_music_fact):
            raise error_cls("video background music attribution provenance is incomplete")
        if has_background_music_provenance:
            name = background_music_fact.get("name")
            size = background_music_fact.get("bytes")
            digest = background_music_fact.get("sha256")
            archive_path = background_music_fact.get("archive_path")
            source_url = background_music_fact.get("source_url")
            attribution = background_music_fact.get("attribution")
            modifications = background_music_fact.get("modifications")
            if (background_music_fact.get("license") != "CC BY 4.0"
                    or not isinstance(name, str) or Path(name).name != name
                    or not name.lower().endswith((".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".aif"))
                    or isinstance(size, bool) or not isinstance(size, int) or size <= 0
                    or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or archive_path != f"music/{name}"
                    or not isinstance(source_url, str) or not source_url.startswith("https://")
                    or not isinstance(attribution, str) or not attribution.strip() or len(attribution) > 1000
                    or modifications != ["trimmed_to_video_duration", "faded_out", "sidechain_ducked_under_narration"]):
                raise error_cls("video background music attribution provenance is invalid")
            publish_copy = resolved["publish-copy.md"][0].read_text(encoding="utf-8")
            if attribution not in publish_copy:
                raise error_cls("video publication copy does not contain the exact music attribution")
            try:
                with zipfile.ZipFile(resolved["product.zip"][0]) as archive:
                    info = archive.getinfo(archive_path)
                    digest_check = hashlib.sha256()
                    with archive.open(info, "r") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest_check.update(chunk)
                    if info.file_size != size or digest_check.hexdigest() != digest:
                        raise error_cls("archived background music is missing or has changed")
            except (KeyError, OSError, zipfile.BadZipFile) as exc:
                raise error_cls("archived background music is invalid") from exc
    if "subtitles.srt" in expected:
        subtitle_path = resolved["subtitles.srt"][0]
        if (not isinstance(subtitle_fact, dict) or subtitle_fact.get("name") != "subtitles.srt"
                or subtitle_fact.get("bytes") != subtitle_path.stat().st_size
                or subtitle_fact.get("sha256") != files["subtitles.srt"]):
            raise error_cls("video subtitle manifest does not match the SRT artifact")
    elif subtitle_fact is not None or narration_asr is not None:
        raise error_cls("video subtitle/ASR metadata exists without a subtitle artifact")
    clip_provenance = manifest.get("clip_provenance")
    if "clip-captions.srt" in expected:
        caption_path = resolved["clip-captions.srt"][0]
        if (not isinstance(clip_provenance, dict)
                or clip_provenance.get("schema_version") != 1
                or clip_provenance.get("captions_sha256") != files["clip-captions.srt"]
                or caption_path.stat().st_size > 2 * 1024 * 1024):
            raise error_cls("highlight clip caption provenance is invalid")
    elif isinstance(clip_provenance, dict) and clip_provenance.get("captions_sha256") is not None:
        raise error_cls("highlight caption hash exists without its SRT artifact")
    if clip_provenance is not None:
        if (not isinstance(clip_provenance, dict)
                or clip_provenance.get("schema_version") != 1
                or not isinstance(clip_provenance.get("source_name"), str)
                or Path(clip_provenance.get("source_name", "")).name != clip_provenance.get("source_name")
                or not isinstance(clip_provenance.get("source_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", clip_provenance["source_sha256"])
                or isinstance(clip_provenance.get("source_bytes"), bool)
                or not isinstance(clip_provenance.get("source_bytes"), int)
                or clip_provenance["source_bytes"] <= 0
                or any(isinstance(clip_provenance.get(key), bool)
                       or not isinstance(clip_provenance.get(key), (int, float))
                       or not math.isfinite(clip_provenance[key])
                       for key in ("start_seconds", "end_seconds", "score"))
                or clip_provenance["start_seconds"] < 0
                or clip_provenance["end_seconds"] <= clip_provenance["start_seconds"]
                or not 0 <= clip_provenance["score"] <= 1
                or not isinstance(clip_provenance.get("analysis_mode"), str)
                or not isinstance(clip_provenance.get("transcript"), str)
                or len(clip_provenance["transcript"]) > 12000):
            raise error_cls("highlight clip provenance is invalid")
    elif "clip-captions.srt" in expected:
        raise error_cls("highlight captions require clip provenance")


    subtitle_review_fact = manifest.get("subtitle_review")
    if "subtitle-review.json" in expected:
        review_document = json.loads(resolved["subtitle-review.json"][0].read_text(encoding="utf-8"))
        if (not isinstance(review_document, dict)
                or not isinstance(subtitle_review_fact, dict)
                or subtitle_review_fact.get("schema_version") != 1
                or subtitle_review_fact.get("status") != "approved"
                or not isinstance(subtitle_review_fact.get("approved_by"), str)
                or not subtitle_review_fact.get("approved_by", "").strip()
                or not isinstance(subtitle_review_fact.get("approval_timestamp"), str)
                or not subtitle_review_fact.get("approval_timestamp", "").strip()
                or subtitle_review_fact.get("human_approved") is not True
                or subtitle_review_fact.get("muxed_subtitle_codec") != "mov_text"
                or subtitle_review_fact.get("language") != "yue"
                or subtitle_review_fact.get("review_sha256") != files["subtitle-review.json"]
                or subtitle_review_fact.get("approved_srt_sha256") != files.get("subtitles.srt")
                or subtitle_review_fact.get("video_sha256") != files.get("video.mp4")
                or review_document.get("human_approved") is not True
                or review_document.get("review_status") != "approved"
                or review_document.get("approved_by") != subtitle_review_fact.get("approved_by")
                or review_document.get("approval_timestamp") != subtitle_review_fact.get("approval_timestamp")):
            raise error_cls("approved subtitle review provenance does not match the product artifacts")
        from muse.subtitle_review import render_approved_subtitles
        if render_approved_subtitles(review_document).encode("utf-8") != resolved["subtitles.srt"][0].read_bytes():
            raise error_cls("approved subtitle SRT does not match its human review document")
    elif subtitle_review_fact is not None:
        raise error_cls("subtitle review metadata exists without its review artifact")

    if narration_asr is not None:
        audio_fact = manifest.get("audio_asset")
        from muse.cantonese_asr import MODEL_REPO, MODEL_REVISION
        comparison = narration_asr.get("comparison") if isinstance(narration_asr, dict) else None
        if (not isinstance(audio_fact, dict)
                or narration_asr.get("status") not in {"passed", "needs_review"}
                or narration_asr.get("model_repo") != MODEL_REPO
                or narration_asr.get("model_revision") != MODEL_REVISION
                or narration_asr.get("audio_sha256") != audio_fact.get("sha256")
                or not isinstance(narration_asr.get("model_sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", narration_asr["model_sha256"])
                or narration_asr.get("human_listening_review_required") is not True
                or not isinstance(comparison, dict)
                or comparison.get("status") != narration_asr.get("status")
                or comparison.get("metric") != "character_error_rate"):
            raise error_cls("video narration ASR provenance is invalid")

    with resolved["video.mp4"][0].open("rb") as stream:
        header = stream.read(12)
    if len(header) < 12 or header[4:8] != b"ftyp":
        raise error_cls("video product is not a valid MP4 container")
    quality_gate = None
    if "qa-report.json" in resolved:
        try:
            qa_report = json.loads(resolved["qa-report.json"][0].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise error_cls("video technical QA report is invalid") from exc
        quality_gate = manifest.get("quality_gate")
        human_review = manifest.get("human_review")
        voiceover_review_path = directory / "review_package" / "voiceover.wav"
        voiceover_live_sha = (
            hash_file_fn(voiceover_review_path)
            if voiceover_review_path.is_file() and not voiceover_review_path.is_symlink()
            else None
        )
        subtitles_bound_ok = (
            "subtitles.srt" not in files
            or (
                isinstance(human_review, dict)
                and human_review.get("bound_subtitles_sha256") == files["subtitles.srt"]
            )
        )
        voiceover_bound_ok = (
            voiceover_live_sha is None
            or (
                isinstance(human_review, dict)
                and human_review.get("bound_voiceover_sha256") == voiceover_live_sha
            )
        )
        passphrase_store = root.parent / "security" / "human_review_passphrase.json"
        passphrase_fp_live = (
            hash_file_fn(passphrase_store)
            if passphrase_store.is_file() and not passphrase_store.is_symlink()
            else None
        )
        bound_hmac_tag = human_review.get("hmac_tag") if isinstance(human_review, dict) else None
        bound_fp = human_review.get("passphrase_file_fingerprint") if isinstance(human_review, dict) else None
        hmac_and_fp_ok = (
            isinstance(human_review, dict)
            and human_review.get("hmac_algorithm") == "hmac-sha256-scrypt"
            and isinstance(bound_hmac_tag, str)
            and len(bound_hmac_tag) == 64
            and all(ch in "0123456789abcdef" for ch in bound_hmac_tag)
            and isinstance(bound_fp, str)
            and isinstance(passphrase_fp_live, str)
            and bound_fp == passphrase_fp_live
        )
        human_review_approved = (
            isinstance(human_review, dict)
            and human_review.get("approved") is True
            and human_review.get("test_fixture") is not True
            and human_review.get("passphrase_verified") is True
            and hmac_and_fp_ok
            and human_review.get("decision") == "approved"
            and isinstance(human_review.get("reviewer"), str)
            and (human_review["reviewer"].startswith("user:") or human_review["reviewer"].startswith("human:"))
            and isinstance(human_review.get("reviewed_at"), str)
            and bool(human_review["reviewed_at"].strip())
            and human_review.get("bound_video_sha256") == files["video.mp4"]
            and subtitles_bound_ok
            and voiceover_bound_ok
            and qa_report.get("status") == "passed"
        )
        ready_flag = quality_gate.get("ready_to_publish") if isinstance(quality_gate, dict) else None
        ready_flag_valid = (ready_flag is False) or (ready_flag is True and human_review_approved)
        status_valid = (
            manifest.get("status") == "testing"
            or (human_review_approved and manifest.get("status") == "reviewed_ready")
        )
        if (not isinstance(qa_report, dict)
                or qa_report.get("schema_version") != 1
                or qa_report.get("status") not in {"passed", "failed", "blocked"}
                or qa_report.get("path") != "video.mp4"
                or qa_report.get("artifact_sha256") != files["video.mp4"]
                or not isinstance(quality_gate, dict)
                or quality_gate.get("status") != qa_report.get("status")
                or quality_gate.get("passed") is not (qa_report.get("status") == "passed")
                or not ready_flag_valid
                or quality_gate.get("report") != "qa-report.json"
                or not status_valid):
            raise error_cls("video technical QA gate does not match its MP4 artifact")

    with zipfile.ZipFile(resolved["product.zip"][0]) as archive:
        names = archive.namelist()
        expected_members = expected - {"product.zip"}
        narration = manifest.get("narration")
        allowed_members = set(expected_members)
        allowed_members.update(scene_asset_paths)
        nle_asset_checks: dict[str, tuple[int, str]] = {}
        nle_interchange = manifest.get("nle_interchange")
        if nle_interchange is not None:
            _allowed_nle_paths = frozenset({
                "nle_interchange/subtitles.ass",
                "nle_interchange/timeline.otio",
                "nle_interchange/jianying_draft/draft_content.json",
                "nle_interchange/jianying_draft/draft_meta_info.json",
                "nle_interchange/cover.png",
            })
            if not isinstance(nle_interchange, dict) or not isinstance(nle_interchange.get("files"), dict):
                raise error_cls("video NLE interchange manifest is invalid")
            for nle_rel, nle_fact in nle_interchange["files"].items():
                if (
                    not isinstance(nle_rel, str)
                    or nle_rel not in _allowed_nle_paths
                    or not isinstance(nle_fact, dict)
                    or isinstance(nle_fact.get("bytes"), bool)
                    or not isinstance(nle_fact.get("bytes"), int)
                    or nle_fact["bytes"] <= 0
                    or not isinstance(nle_fact.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", nle_fact["sha256"])
                ):
                    raise error_cls("video NLE interchange provenance is invalid")
                nle_disk = directory / nle_rel
                nle_root = directory / "nle_interchange"
                if (
                    nle_root.is_symlink()
                    or nle_disk.parent.is_symlink()
                    or nle_disk.is_symlink()
                    or not nle_disk.is_file()
                    or not nle_disk.resolve().is_relative_to(directory.resolve())
                    or nle_disk.stat().st_size != nle_fact["bytes"]
                    or hash_file_fn(nle_disk) != nle_fact["sha256"]
                ):
                    raise error_cls("video NLE interchange asset is missing, unsafe or has changed")
                allowed_members.add(nle_rel)
                nle_asset_checks[nle_rel] = (nle_fact["bytes"], nle_fact["sha256"])
        narration_member = None
        background_music_member = None
        if background_music_fact is not None:
            background_music_member = background_music_fact.get("archive_path")
            if (not isinstance(background_music_member, str)
                    or not background_music_member.startswith("music/")
                    or background_music_member != f"music/{background_music_fact.get('name')}"
                    or Path(background_music_member).name != background_music_member.split("/")[-1]
                    or not isinstance(background_music_fact.get("bytes"), int)
                    or isinstance(background_music_fact.get("bytes"), bool)
                    or background_music_fact["bytes"] <= 0
                    or not isinstance(background_music_fact.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", background_music_fact["sha256"])):
                raise error_cls("video background music provenance is invalid")
            allowed_members.add(background_music_member)

        if narration is not None:
            if not isinstance(narration, dict):
                raise error_cls("video narration manifest is invalid")
            if narration.get("subtitles_file") != ("subtitles.srt" if subtitle_fact else None):
                raise error_cls("video narration subtitle reference is invalid")
            if narration.get("background_music_file") != background_music_member:
                raise error_cls("video narration background music reference is invalid")
            narration_member = narration.get("audio_file")
            if not isinstance(narration_member, str) or not narration_member.startswith("narration/voiceover"):
                raise error_cls("video narration audio reference is invalid")
            allowed_members.add(narration_member)
            if narration.get("script"):
                allowed_members.add("narration/script.txt")
            if narration_asr is not None and narration.get("asr_status") != narration_asr.get("status"):
                raise error_cls("video narration ASR status does not match the manifest")
        elif subtitle_fact is not None or narration_asr is not None:
            raise error_cls("video subtitles/ASR require a narration manifest")
        elif background_music_member is not None:
            raise error_cls("video background music requires a narration manifest")

        if len(names) != len(allowed_members) or set(names) != allowed_members or archive.testzip() is not None:
            raise error_cls("video product ZIP structure is invalid")
        for name in expected_members:
            with archive.open(name) as zipped, resolved[name][0].open("rb") as original:
                while True:
                    left, right = zipped.read(1024 * 1024), original.read(1024 * 1024)
                    if left != right:
                        raise error_cls("video product ZIP content mismatch")
                    if not left:
                        break
        if background_music_member:
            music_bytes = archive.read(background_music_member)
            if (len(music_bytes) != background_music_fact.get("bytes")
                    or hashlib.sha256(music_bytes).hexdigest() != background_music_fact.get("sha256")):
                raise error_cls("video background music integrity check failed")
        for archive_path, asset_path in scene_asset_paths.items():
            scene_bytes = archive.read(archive_path)
            if (len(scene_bytes) != asset_path.stat().st_size
                    or hashlib.sha256(scene_bytes).hexdigest() != hash_file_fn(asset_path)):
                raise error_cls("video scene asset ZIP integrity check failed")
        for nle_rel, (nle_size, nle_sha) in nle_asset_checks.items():
            nle_bytes = archive.read(nle_rel)
            if len(nle_bytes) != nle_size or hashlib.sha256(nle_bytes).hexdigest() != nle_sha:
                raise error_cls("video NLE interchange ZIP integrity check failed")
        if narration_member:
            audio_fact = manifest.get("audio_asset")
            if not isinstance(audio_fact, dict):
                raise error_cls("video narration audio metadata is missing")
            audio_bytes = archive.read(narration_member)
            if (len(audio_bytes) != audio_fact.get("bytes")
                    or hashlib.sha256(audio_bytes).hexdigest() != audio_fact.get("sha256")):
                raise error_cls("video narration audio integrity check failed")
            if narration.get("script") and archive.read("narration/script.txt").decode("utf-8") != narration["script"]:
                raise error_cls("video narration script integrity check failed")
    return {
        "relative_path": str(directory.relative_to(root.parent.parent)), "initiative_id": initiative_id,
        "version_id": version, "title": manifest["title"], "kind": "video_creator",
        "status": manifest.get("status", "testing"), "video_metadata": manifest.get("video_metadata", {}),
        "quality_gate": quality_gate, "source_assets": manifest.get("source_assets", []),
        "visual_quality": visual_quality_summary,
        "visual_quality_report_sha256": visual_quality_report_sha256,
        "subtitles": subtitle_fact, "narration_asr": narration_asr,
        "clip_provenance": clip_provenance,
        "subtitle_review": subtitle_review_fact,
        "background_music": background_music_fact,
        "package_sha256": files["product.zip"], "mp4_sha256": files["video.mp4"],
        "manifest_sha256": hash_file_fn(manifest_path),
        "recipe_sha256": recipe_provenance.get("recipe_sha256") if recipe_provenance else None,
        "storyboard_sha256": files["storyboard.json"], "readme_sha256": files["README.md"],
        "validation_summary": {"validated": True, "checks": ["mp4_container", "sha256", "zip_crc", "zip_members", "zip_content_hashes"]},            "created": False, "validated": True,
    }
