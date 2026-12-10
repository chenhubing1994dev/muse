"""Human-approved subtitle revision packaging for video products (extracted from video_product_builder)."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any
import zipfile


def package_approved_subtitle_revision(
    self, initiative_id: str, version: str, review_document: dict[str, Any],
) -> dict[str, Any]:
    """Create a new immutable product version with a human-approved MP4 subtitle track.

    The existing product remains untouched. Technical QA and Creator publication
    readiness remain independent gates; subtitle approval alone never ships a product.
    """
    from muse.video_product_builder import (
        VideoProductError,
        _MAX_PRODUCT_BYTES,
        _build_visual_quality_evidence,
        _finalize_video_metadata,
        _hash_file,
        _inspect_product_video,
        _quality_gate_summary,
        _safe_json,
        discover_media_tools,
    )
    from muse.initiative_engine import InitiativeStore
    from muse.subtitle_review import parse_srt_cues, render_approved_subtitles

    verified = self.verify_path(self.workspace / "data" / "products", initiative_id, version)
    if not verified.get("validated") or not verified.get("subtitles") or not verified.get("narration_asr"):
        raise VideoProductError("approved subtitle replacement requires a verified narrated video product")
    if not isinstance(review_document, dict) or review_document.get("human_approved") is not True or review_document.get("review_status") != "approved":
        raise VideoProductError("explicit human subtitle approval is required")
    approved_by = review_document.get("approved_by")
    approval_timestamp = review_document.get("approval_timestamp")
    if not isinstance(approved_by, str) or not approved_by.strip() or not isinstance(approval_timestamp, str) or not approval_timestamp.strip():
        raise VideoProductError("approved subtitle review identity and timestamp are required")

    source_dir = (self.workspace / verified["relative_path"]).resolve(strict=True)
    if source_dir.is_symlink() or source_dir.parent.is_symlink():
        raise VideoProductError("source product path must not contain symlinks")
    manifest_path = source_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("subtitle_review") is not None:
        raise VideoProductError("this product version already has an approved subtitle revision")
    narration = manifest.get("narration")
    audio_fact = manifest.get("audio_asset")
    asr_fact = manifest.get("narration_asr")
    review_asr = review_document.get("asr")
    if (not isinstance(narration, dict) or not isinstance(audio_fact, dict)
            or not isinstance(asr_fact, dict) or not isinstance(review_asr, dict)
            or not isinstance(review_document.get("subtitle_file"), str)
            or Path(review_document.get("subtitle_file", "")).name != review_document.get("subtitle_file")
            or Path(review_document.get("subtitle_file", "")).suffix.casefold() != ".srt"
            or review_document.get("reference_script") != narration.get("script")
            or review_document.get("raw_asr_transcript") != asr_fact.get("transcript")
            or review_asr.get("audio_sha256") != audio_fact.get("sha256")
            or review_asr.get("audio_sha256") != asr_fact.get("audio_sha256")
            or review_asr.get("model_repo") != asr_fact.get("model_repo")
            or review_asr.get("model_revision") != asr_fact.get("model_revision")):
        raise VideoProductError("subtitle review does not match this product's narration, ASR model and audio")
    segments = review_document.get("segments")
    if (not isinstance(segments, list) or not segments
            or review_document.get("subtitle_cue_count") != len(segments)):
        raise VideoProductError("approved subtitle review cue count is invalid")
    approved_srt = render_approved_subtitles(review_document)
    cues = parse_srt_cues(approved_srt)
    if len(cues) != len(segments):
        raise VideoProductError("approved subtitle SRT cue count does not match the review")
    review_bytes = (json.dumps(review_document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    subtitle_bytes = approved_srt.encode("utf-8")
    review_sha256 = hashlib.sha256(review_bytes).hexdigest()
    subtitle_sha256 = hashlib.sha256(subtitle_bytes).hexdigest()

    # Resolve the exact existing Creator Initiative from its product_built ledger event.
    initiative_database = self.workspace / "data" / "initiatives" / "muse.sqlite3"
    creator_matches: list[tuple[str, str | None]] = []
    with InitiativeStore(initiative_database) as store:
        for row in store.connection.execute(
            "SELECT initiative_id,details_json FROM initiative_events WHERE event_type='product_built' ORDER BY sequence DESC"
        ):
            details = json.loads(row["details_json"])
            if not isinstance(details, dict):
                continue
            artifact = details.get("artifact_metadata", {})
            if not isinstance(artifact, dict):
                continue
            if (details.get("relative_path") == verified["relative_path"].replace("\\", "/")
                    and artifact.get("product_id") == initiative_id
                    and artifact.get("version_id") == version):
                creator_matches.append((row["initiative_id"], artifact.get("evolution_cycle_id")))
        if len(creator_matches) != 1:
            raise VideoProductError("could not resolve one exact Creator Initiative for this product version")
        creator_initiative_id, evolution_cycle_id = creator_matches[0]
        creator = store.get_by_id(creator_initiative_id)
        if creator is None or creator.get("status") in {"parked", "rejected", "shipped"}:
            raise VideoProductError("Creator Initiative does not permit a subtitle revision")

    inventory = discover_media_tools()
    tools = {item.tool_id: item.executable for item in inventory.tools}
    ffmpeg, ffprobe = tools.get("ffmpeg"), tools.get("ffprobe")
    if not ffmpeg or not ffprobe:
        raise VideoProductError("FFmpeg and FFprobe are required to mux approved subtitles")
    products_root = self.workspace / "data" / "products"
    initiative_root = products_root / initiative_id
    if (products_root.is_symlink() or initiative_root.is_symlink()
            or initiative_root.resolve().parent != products_root.resolve()):
        raise VideoProductError("video product destination is unsafe")
    staging = Path(tempfile.mkdtemp(prefix=".approved-subtitles-", dir=initiative_root))
    try:
        for name in ("README.md", "storyboard.json", "qa-report.json", "subtitles.srt"):
            source = source_dir / name
            if source.is_symlink() or not source.is_file() or source.resolve().parent != source_dir:
                raise VideoProductError("source product is missing a required safe artifact")
            shutil.copyfile(source, staging / name)
        source_video_copy = staging / "source-video.mp4"
        source_video = source_dir / "video.mp4"
        if source_video.is_symlink() or not source_video.is_file() or source_video.resolve().parent != source_dir:
            raise VideoProductError("source product MP4 is missing or unsafe")
        shutil.copyfile(source_video, source_video_copy)

        source_probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,avg_frame_rate",
             "-of", "json", str(source_video_copy)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
        )
        if source_probe.returncode != 0:
            raise VideoProductError("could not inspect the source MP4 before subtitle mux")
        try:
            source_streams = json.loads(source_probe.stdout).get("streams", [])
        except (json.JSONDecodeError, AttributeError) as exc:
            raise VideoProductError("source MP4 stream metadata is invalid") from exc
        source_video = next((item for item in source_streams if item.get("codec_type") == "video"), None)
        source_audio = [item for item in source_streams if item.get("codec_type") == "audio"]
        if not source_video or not source_audio:
            raise VideoProductError("source MP4 must contain video and narration audio streams")

        srt_path = staging / "approved-subtitles.srt"
        srt_path.write_bytes(subtitle_bytes)
        output_video = staging / "video.mp4"
        mux = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
             "-i", str(source_video_copy), "-i", str(srt_path),
             "-map", "0:v:0", "-map", "0:a?", "-map", "1:0",
             "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
             "-metadata:s:s:0", "language=yue",
             "-metadata:s:s:0", "title=粵語人工校對字幕",
             "-movflags", "+faststart", str(output_video)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False,
        )
        if mux.returncode != 0 or not output_video.is_file() or output_video.stat().st_size <= 12:
            raise VideoProductError("approved subtitle MP4 mux failed: " + str((mux.stderr or "")[-1000:]))
        # The temporary input copy is distinct from the mux output after FFmpeg succeeds.
        output_probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,avg_frame_rate:stream_tags=language,title",
             "-of", "json", str(output_video)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False,
        )
        if output_probe.returncode != 0:
            raise VideoProductError("could not inspect the remuxed MP4")
        try:
            output_streams = json.loads(output_probe.stdout).get("streams", [])
        except (json.JSONDecodeError, AttributeError) as exc:
            raise VideoProductError("remuxed MP4 stream metadata is invalid") from exc
        output_video_stream = next((item for item in output_streams if item.get("codec_type") == "video"), None)
        output_audio = [item for item in output_streams if item.get("codec_type") == "audio"]
        subtitle_streams = [item for item in output_streams if item.get("codec_type") == "subtitle"]
        if (not output_video_stream or not output_audio
                or any(output_video_stream.get(key) != source_video.get(key)
                       for key in ("codec_name", "width", "height", "avg_frame_rate"))
                or not any(item.get("codec_name") == "mov_text"
                           and item.get("tags", {}).get("language") == "yue"
                           for item in subtitle_streams)):
            raise VideoProductError("remuxed MP4 failed video/audio preservation or mov_text subtitle verification")
        source_video_copy.unlink()
        srt_path.unlink()

        qa_report = _inspect_product_video(
            output_video, ffprobe_path=ffprobe, ffmpeg_path=ffmpeg,
            expected_width=source_video.get("width"), expected_height=source_video.get("height"),
            expected_fps=None, require_audio=True,
        )
        visual_quality, visual_quality_bytes, visual_quality_summary = _build_visual_quality_evidence(output_video)
        quality_gate = _quality_gate_summary(qa_report)
        qa_report["quality_gate"] = quality_gate
        video_metadata = _finalize_video_metadata(
            manifest.get("video_metadata", {}), qa_report, output_video,
        )
        subtitle_fact = {
            "name": "subtitles.srt", "bytes": len(subtitle_bytes), "sha256": subtitle_sha256,
            "cue_count": len(cues), "review_status": "approved",
        }
        review_record = {
            "schema_version": 1, "status": "approved", "human_approved": True,
            "approved_by": approved_by.strip(), "approval_timestamp": approval_timestamp,
            "review_sha256": review_sha256, "approved_srt_sha256": subtitle_sha256,
            "video_sha256": _hash_file(output_video), "muxed_subtitle_codec": "mov_text",
            "language": "yue",
        }
        (staging / "subtitles.srt").write_bytes(subtitle_bytes)
        (staging / "subtitle-review.json").write_bytes(review_bytes)
        (staging / "qa-report.json").write_bytes(_safe_json(qa_report))
        (staging / "visual-quality-report.json").write_bytes(visual_quality_bytes)
        storyboard = json.loads((staging / "storyboard.json").read_text(encoding="utf-8"))
        storyboard_narration = storyboard.get("narration")
        if not isinstance(storyboard_narration, dict):
            raise VideoProductError("storyboard narration metadata is missing")
        storyboard_narration["subtitles"] = subtitle_fact
        storyboard_narration["subtitle_review"] = review_record
        (staging / "storyboard.json").write_bytes(_safe_json(storyboard))
        readme = (staging / "README.md").read_text(encoding="utf-8")
        readme += (
            "\n\n## 人工校对字幕\n\n"
            f"- 审核者：{approved_by.strip()}\n"
            f"- 审核时间：{approval_timestamp}\n"
            "- MP4 已封装可切换的粤语 mov_text 字幕轨；原视频与音频流均采用 stream copy。\n"
            "- 人工字幕批准不等于技术质检、版权/肖像、平台规则或正式发布审批。\n"
        )
        (staging / "README.md").write_text(readme, encoding="utf-8")

        archive_path = source_dir / "product.zip"
        if archive_path.is_symlink() or not archive_path.is_file():
            raise VideoProductError("source product ZIP is missing or unsafe")
        replaced = {"README.md", "storyboard.json", "qa-report.json", "visual-quality-report.json", "video.mp4", "subtitles.srt", "subtitle-review.json"}
        with zipfile.ZipFile(archive_path, "r") as original, zipfile.ZipFile(
            staging / "product.zip", "w", compression=zipfile.ZIP_DEFLATED,
        ) as updated:
            for info in original.infolist():
                if info.filename not in replaced:
                    updated.writestr(info, original.read(info.filename))
            for name in ("README.md", "storyboard.json", "qa-report.json", "visual-quality-report.json", "video.mp4", "subtitles.srt", "subtitle-review.json"):
                updated.write(staging / name, name)
        if (staging / "product.zip").stat().st_size > _MAX_PRODUCT_BYTES:
            raise VideoProductError("updated video product ZIP exceeds the 2 GiB limit")

        files = dict(manifest.get("files", {}))
        for name in ("README.md", "storyboard.json", "qa-report.json", "visual-quality-report.json", "video.mp4", "subtitles.srt", "subtitle-review.json", "product.zip"):
            files[name] = _hash_file(staging / name)
        fingerprint = hashlib.sha256(_safe_json({
            "source_version": version, "source_manifest_sha256": verified["manifest_sha256"],
            "review_sha256": review_sha256, "approved_srt_sha256": subtitle_sha256,
            "video_sha256": files["video.mp4"],
        })).hexdigest()
        new_version = fingerprint[:20]
        reviewer_identity = review_document.get("reviewer_identity")
        evidence_refs = review_document.get("approval_evidence_refs")
        rationale = review_document.get("approval_rationale")
        if (not isinstance(reviewer_identity, dict)
                or not all(isinstance(reviewer_identity.get(key), str) and reviewer_identity[key].strip()
                           for key in ("id", "role"))
                or reviewer_identity.get("identity_assurance") != "self_asserted_local_identity"
                or not isinstance(evidence_refs, list) or not evidence_refs
                or not isinstance(rationale, str) or not rationale.strip()):
            raise VideoProductError("structured subtitle reviewer identity, rationale and evidence are required")
        from muse.video_publish_package import _json_bytes
        subtitle_release_review = {
            "schema_version": 1, "category": "subtitle_review", "decision": "approved",
            "reviewer": {"id": reviewer_identity["id"], "role": reviewer_identity["role"],
                         "identity_assurance": "self_asserted_local_identity"},
            "reviewed_at": approval_timestamp,
            "subject": {
                "initiative_id": initiative_id, "version_id": new_version,
                "video_sha256": files["video.mp4"],
                "artifact_sha256": {
                    "subtitles.srt": files["subtitles.srt"],
                    "subtitle-review.json": files["subtitle-review.json"],
                },
            },
            "evidence_refs": evidence_refs, "rationale": rationale,
        }
        subtitle_release_review["review_sha256"] = hashlib.sha256(
            _json_bytes(subtitle_release_review)
        ).hexdigest()
        human_reviews = dict(manifest.get("human_reviews", {})) if isinstance(manifest.get("human_reviews"), dict) else {}
        human_reviews["subtitle_review"] = subtitle_release_review
        manifest.update({
            "version_id": new_version, "status": "testing",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "input_sha256": fingerprint, "files": files,
            "video_metadata": video_metadata, "quality_gate": quality_gate,
            "visual_quality": visual_quality_summary,
            "subtitles": subtitle_fact, "subtitle_review": review_record,
            "human_reviews": human_reviews,
        })
        manifest["video_metadata"]["output"] = "video.mp4"
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        target = initiative_root / new_version
        if target.exists():
            existing = self.verify_path(products_root, initiative_id, new_version)
            shutil.rmtree(staging, ignore_errors=True)
            return self._record_creator_artifact(
                existing, title=existing["title"], prompt="Human-approved Cantonese subtitle revision",
                creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
            )
        staging.rename(target)
        result = self.verify_path(products_root, initiative_id, new_version)
        return self._record_creator_artifact(
            result, title=result["title"], prompt="Human-approved Cantonese subtitle revision",
            creator_initiative_id=creator_initiative_id, evolution_cycle_id=evolution_cycle_id,
        )
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
