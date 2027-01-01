"""Read-only HTTP media & product asset streaming routes for Status API.

Extracted from status_api.py to keep StatusHandler.do_GET compact while
preserving identical HTTP Range, delivery-gate, and integrity semantics.
"""
from __future__ import annotations

import json
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from muse.status_read_models import parse_byte_range
from muse.status_products import (
    _find_product_subtitle_review,
    _verified_product_files,
)


def handle_commander_video_media_get(
    self: Any,
    parsed: Any,
    *,
    workspace_root: Path | None,
) -> None:
    """Serve `/api/v1/commander/video-media` with HTTP Range & delivery checks."""
    import re as _re
    qs = parse_qs(parsed.query)
    plan_id = (qs.get("plan_id") or [""])[0].strip()
    scene_id = (qs.get("scene_id") or [""])[0].strip()
    artifact_kind = (qs.get("artifact") or [""])[0].strip().lower()
    ver_raw = (qs.get("version") or ["0"])[0].strip()
    as_download = (qs.get("download") or ["0"])[0].strip() in {"1", "true", "yes"}
    if not _re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", plan_id):
        self._send(400, {"error": "invalid plan_id"})
        return
    videos_root = (Path(workspace_root).resolve() / "data" / "one_click_video").resolve()
    run_dir = (videos_root / plan_id).resolve()
    if not run_dir.is_relative_to(videos_root) or not run_dir.is_dir():
        self._send(404, {"error": "video plan not found"})
        return
    media_path: Path | None = None
    download_name = f"{plan_id}.mp4"
    content_type = "video/mp4"
    delivery_headers: dict[str, str] = {}
    if artifact_kind == "package":
        from muse.video_production_templates import compute_video_delivery_status

        d_status = compute_video_delivery_status(run_dir)
        if (
            d_status["overall_status"] in {"QA_FAILED", "HUMAN_REVIEW_REJECTED", "BLOCKED"}
            or d_status.get("stale_human_review")
            or d_status.get("stale_package_zip")
        ):
            self._send(409, {
                "error": (
                    f"product package download blocked ({d_status['overall_status']}"
                    f"{', stale=' + str(d_status.get('human_review_stale_reason') or 'package_zip_mismatch') if (d_status.get('stale_human_review') or d_status.get('stale_package_zip')) else ''})"
                ),
                "overall_status": d_status["overall_status"],
                "stale_human_review": bool(d_status.get("stale_human_review")),
                "stale_package_zip": bool(d_status.get("stale_package_zip")),
                "blocking_reasons": d_status["blocking_reasons"],
            })
            return
        media_path = (run_dir / "product_package.zip").resolve()
        download_name = f"{plan_id}_product_package.zip"
        content_type = "application/zip"
        as_download = True
        delivery_headers["X-Muse-Delivery-Status"] = str(d_status["overall_status"])
        delivery_headers["X-Muse-Final-Qualified"] = (
            "true" if d_status["final_qualified_product"] else "false"
        )
    elif artifact_kind == "cover":
        cover_candidate = run_dir / "render" / "plate_01.png"
        if cover_candidate.is_symlink():
            self._send(404, {"error": "video cover not found"})
            return
        media_path = cover_candidate.resolve()
        download_name = f"{plan_id}_cover.png"
        content_type = "image/png"
    elif scene_id:
        if not _re.fullmatch(r"[a-zA-Z0-9_-]{2,64}", scene_id):
            self._send(400, {"error": "invalid scene_id"})
            return
        plan_json = run_dir / "plan_script.json"
        if plan_json.is_file():
            plan_obj = json.loads(plan_json.read_text(encoding="utf-8"))
            for idx, sc in enumerate(plan_obj.get("scenes") or [], start=1):
                if isinstance(sc, dict) and str(sc.get("id")) == scene_id:
                    media_path = (run_dir / "render" / f"scene_{idx:02d}.mp4").resolve()
                    download_name = f"{plan_id}_{scene_id}.mp4"
                    break
    else:
        try:
            ver = int(ver_raw)
        except ValueError:
            self._send(400, {"error": "invalid version"})
            return
        if ver < 0 or ver > 999:
            self._send(400, {"error": "invalid version"})
            return
        if ver == 0:
            media_path = (run_dir / "final.mp4").resolve()
            download_name = f"{plan_id}_v0.mp4"
        else:
            media_path = (run_dir / f"rework_v{ver}" / f"final_v{ver}.mp4").resolve()
            download_name = f"{plan_id}_v{ver}.mp4"
    if media_path is None or not media_path.is_relative_to(run_dir) or not media_path.is_file():
        self._send(404, {"error": "video media file not found"})
        return
    size = media_path.stat().st_size
    if size > 2 * 1024 * 1024 * 1024:
        self._send(413, {"error": "video media exceeds 2 GiB"})
        return
    byte_range = parse_byte_range(self.headers.get("Range"), size)
    if byte_range == "unsatisfiable":
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return
    start, end = (byte_range if isinstance(byte_range, tuple) else (0, max(0, size - 1)))
    self.send_response(206 if isinstance(byte_range, tuple) else 200)
    self.send_header("Content-Type", content_type)
    self.send_header("Content-Length", str(max(0, end - start + 1) if size else 0))
    self.send_header("Accept-Ranges", "bytes")
    if isinstance(byte_range, tuple):
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    disp = "attachment" if as_download else "inline"
    self.send_header("Content-Disposition", f'{disp}; filename="{download_name}"')
    self.send_header("Cache-Control", "no-store")
    self.send_header("X-Content-Type-Options", "nosniff")
    for hk, hv in delivery_headers.items():
        self.send_header(hk, hv)
    self.end_headers()
    if size > 0:
        with media_path.open("rb") as fh:
            fh.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def handle_product_asset_get(
    self: Any,
    parsed: Any,
    *,
    products_path: Path | None,
    products_workspace: Path | None,
    workspace_root: Path | None,
    enable_http_human_review_approve: bool,
    verified_product_files: Any = _verified_product_files,
    find_product_subtitle_review: Any = _find_product_subtitle_review,
) -> None:
    """Serve `/api/v1/products/<id>/<ver>/<action>` read-only product & media routes."""
    if products_path is None:
        self._send(503, {"error": "product store is not configured"})
        return
    match = re.fullmatch(r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/(download|preview|video|subtitle-review|contact-sheet|visual-review|revision-brief|human-review)", parsed.path)
    if not match:
        self._send(400, {"error": "invalid product path"})
        return
    initiative_id, version, action = match.groups()
    try:
        product_dir, manifest, files = verified_product_files(products_path, initiative_id, version)
    except FileNotFoundError:
        self._send(404, {"error": "product not found"})
        return
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, json.JSONDecodeError):
        self._send(409, {"error": "product integrity check failed"})
        return
    is_video = manifest.get("product_kind") == "video_creator"
    is_video_asset = manifest.get("product_kind") in {"video_creator", "video_talking_head"}
    if action == "human-review":
        if not is_video:
            self._send(404, {"error": "video product not found"})
            return
        pkg_path = product_dir / "review_package" / "review-package.json"
        if pkg_path.is_symlink() or not pkg_path.is_file():
            self._send(404, {"error": "human review package not found"})
            return
        try:
            pkg_doc = json.loads(pkg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self._send(409, {"error": "human review package is unreadable"})
            return
        hr = manifest.get("human_review") if isinstance(manifest.get("human_review"), dict) else {}
        qg = manifest.get("quality_gate") if isinstance(manifest.get("quality_gate"), dict) else {}
        safe_artifacts = {}
        raw_artifacts = pkg_doc.get("artifacts") if isinstance(pkg_doc.get("artifacts"), dict) else {}
        for k in ("video", "subtitles", "voiceover", "checklist"):
            entry = raw_artifacts.get(k)
            if isinstance(entry, dict):
                safe_artifacts[k] = {
                    field: entry[field]
                    for field in ("relative_path", "bytes", "sha256")
                    if field in entry
                }
        raw_checklist = pkg_doc.get("checklist") if isinstance(pkg_doc.get("checklist"), list) else []
        safe_checklist = [
            {"id": str(c.get("id", ""))[:80], "label": str(c.get("label", ""))[:200], "status": str(c.get("status", "pending"))[:32]}
            for c in raw_checklist[:20] if isinstance(c, dict)
        ]
        from muse.one_click_video import build_human_review_cli_command, verify_human_review_binding
        binding = verify_human_review_binding(products_path, initiative_id, version, allow_test_fixture=False)
        hr_approved = bool(binding.get("valid"))
        hr_hmac_tag = hr.get("hmac_tag")
        hmac_present = (
            hr.get("hmac_algorithm") == "hmac-sha256-scrypt"
            and isinstance(hr_hmac_tag, str)
            and len(hr_hmac_tag) == 64
        )
        self._send(200, {
            "api_version": 1,
            "initiative_id": initiative_id,
            "version_id": version,
            "artifacts": safe_artifacts,
            "checklist": safe_checklist,
            "human_review": {
                "status": hr.get("status", "pending"),
                "approved": hr_approved,
                "real_human_approved": hr_approved,
                "test_fixture": hr.get("test_fixture") is True,
                "passphrase_verified": hr.get("passphrase_verified") is True,
                "hmac_present": hmac_present,
                "passphrase_fingerprint_valid": binding.get("reason") not in {
                    "passphrase_fingerprint_missing",
                    "passphrase_store_missing",
                    "passphrase_fingerprint_mismatch",
                    "expected_passphrase_fingerprint_mismatch",
                },
                "hash_binding_valid": binding.get("reason") != "artifact_hash_mismatch",
                "binding_reason": binding.get("reason"),
                "publish_requires_passphrase_reverify": True,
                "http_approve_enabled": bool(enable_http_human_review_approve),
                "cli_approve_command": build_human_review_cli_command(initiative_id, version, action="approve-review"),
                "cli_verify_command": build_human_review_cli_command(initiative_id, version, action="verify-publish-auth"),
                "decision": hr.get("decision"),
                "reviewer": hr.get("reviewer"),
                "reviewed_at": hr.get("reviewed_at"),
                "notes": hr.get("notes", ""),
            },
            "ready_to_publish": qg.get("ready_to_publish") is True and hr_approved,
        })
        return
    if action == "revision-brief":
        if not is_video:
            self._send(404, {"error": "video product not found"})
            return
        try:
            from muse.video_human_review import VisualReviewLedger, verify_visual_review_evidence, build_visual_revision_brief
            evidence = verify_visual_review_evidence(product_dir, initiative_id, version, files["video.mp4"][0])
            with VisualReviewLedger("data/reviews/visual-content-reviews.sqlite3", workspace_root=workspace_root) as ledger:
                records = ledger.list_reviews(initiative_id, version)
            latest = records[-1] if records else None
            status = None
            if latest is not None:
                from muse.video_publish_package import _review_record_status
                status = _review_record_status(
                    latest, category="visual_content", initiative_id=initiative_id,
                    version_id=version, video_sha256=evidence["video_sha256"],
                    required_artifacts=evidence["artifact_sha256"],
                    release_manifest_sha256=evidence["release_manifest_sha256"],
                )
                if status == "evidence_mismatch_or_incomplete":
                    self._send(409, {"error": "revision brief source evidence is no longer valid"})
                    return
            brief = build_visual_revision_brief(latest) if latest else None
            if brief is not None:
                brief["evidence_status"] = status
            self._send(200, {"api_version": 1, "active": brief is not None, "brief": brief,
                             "can_auto_modify_source": False, "new_version_created": False})
        except FileNotFoundError:
            self._send(404, {"error": "verified contact sheet is required"})
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            self._send(409, {"error": "revision brief evidence or review history is invalid"})
        return
    if action == "visual-review":
        if not is_video:
            self._send(404, {"error": "video product not found"})
            return
        from muse.video_human_review import VisualReviewLedger, verify_visual_review_evidence
        try:
            evidence = verify_visual_review_evidence(
                product_dir, initiative_id, version, files["video.mp4"][0],
            )
            ledger_path = "data/reviews/visual-content-reviews.sqlite3"
            with VisualReviewLedger(ledger_path, workspace_root=workspace_root) as ledger:
                records = ledger.list_reviews(initiative_id, version)
            from muse.video_publish_package import _review_record_status
            for record in records:
                record["evidence_status"] = _review_record_status(
                    record, category="visual_content", initiative_id=initiative_id,
                    version_id=version, video_sha256=evidence["video_sha256"],
                    required_artifacts=evidence["artifact_sha256"],
                    release_manifest_sha256=evidence["release_manifest_sha256"],
                )
            self._send(200, {
                "api_version": 1, "identity_assurance": "self_asserted_local_session",
                "evidence": {
                    "video_sha256": evidence["video_sha256"],
                    "artifact_sha256": evidence["artifact_sha256"],
                    "release_manifest_sha256": evidence["release_manifest_sha256"],
                    "visual_quality_report_sha256": evidence.get("visual_quality_report_sha256"),
                },
                "visual_quality": evidence.get("visual_quality"),
                "count": len(records), "reviews": records,
            })
        except FileNotFoundError:
            self._send(404, {"error": "verified contact sheet is required before visual review"})
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            self._send(409, {"error": "visual review evidence is unavailable or mismatched"})
        return
    if action == "contact-sheet":
        if not is_video:
            self._send(404, {"error": "video contact sheet not found"})
            return
        try:
            from muse.video_human_review import verify_visual_review_evidence
            evidence = verify_visual_review_evidence(
                product_dir, initiative_id, version, files["video.mp4"][0],
            )
            sheet_path = Path(evidence["contact_sheet_path"])
            if sheet_path.is_symlink() or not sheet_path.is_file():
                raise FileNotFoundError("verified contact sheet not found")
            sheet_bytes = sheet_path.read_bytes()
            if len(sheet_bytes) > 10 * 1024 * 1024:
                self._send(413, {"error": "contact sheet evidence exceeds the read limit"})
                return
        except FileNotFoundError:
            self._send(404, {"error": "verified contact sheet not found"})
            return
        except (OSError, ValueError, KeyError, TypeError):
            self._send(409, {"error": "contact sheet evidence is missing or mismatched"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(sheet_bytes)))
        self.send_header("Content-Disposition", 'inline; filename="contact-sheet.png"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(sheet_bytes)
        return
    if action == "subtitle-review":
        if not is_video:
            self._send(404, {"error": "video product not found"})
            return
        try:
            review = find_product_subtitle_review(products_workspace, manifest)
        except FileNotFoundError:
            self._send(404, {"error": "matching subtitle review not found"})
            return
        except ValueError as exc:
            self._send(409, {"error": str(exc)})
            return
        self._send(200, {"api_version": 1, "review": review})
        return
    if is_video_asset:
        if action == "preview":
            name, content_type, disposition = "video.mp4", "video/mp4", "inline"
        elif action == "video":
            name, content_type, disposition = "video.mp4", "video/mp4", "attachment"
        else:
            name, content_type, disposition = "product.zip", "application/zip", "attachment"
        file_path = files[name][0]
        size = file_path.stat().st_size
        if size > 2 * 1024 * 1024 * 1024:
            self._send(413, {"error": "video product exceeds 2 GiB"})
            return
        body = None
    else:
        if action == "video":
            self._send(404, {"error": "video file not found"})
            return
        name = "product.zip" if action == "download" else "index.html"
        body = files[name][1]
        file_path = files[name][0]
        size = len(body)
        content_type = "application/zip" if action == "download" else "text/html; charset=utf-8"
        disposition = "attachment" if action == "download" else "inline"
        if size > 20 * 1024 * 1024:
            self._send(413, {"error": "product exceeds 20 MiB"})
            return
    # B391-P2-11: single-range requests for vault media (seeking in <video>).
    byte_range = None
    if body is None and name == "video.mp4":
        byte_range = parse_byte_range(self.headers.get("Range"), size)
        if byte_range == "unsatisfiable":
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
    start, end = (byte_range if isinstance(byte_range, tuple) else (0, size - 1))
    self.send_response(206 if isinstance(byte_range, tuple) else 200)
    self.send_header("Content-Type", content_type)
    self.send_header("Content-Length", str(max(0, end - start + 1)))
    if body is None and name == "video.mp4":
        self.send_header("Accept-Ranges", "bytes")
    if isinstance(byte_range, tuple):
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    filename = (f"muse-video-{initiative_id[:8]}.mp4" if is_video_asset and name == "video.mp4"
                else f"muse-product-{initiative_id[:8]}.zip" if name == "product.zip" else "index.html")
    self.send_header("Content-Disposition", disposition + '; filename="' + filename + '"')
    self.send_header("Cache-Control", "no-store")
    self.send_header("X-Content-Type-Options", "nosniff")
    self.end_headers()
    if body is not None:
        self.wfile.write(body)
    elif size > 0:
        with file_path.open("rb") as stream:
            stream.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def handle_commander_tts_file_get(
    self: Any,
    parsed: Any,
    *,
    workspace_root: Path | None,
) -> None:
    """Serve `/api/v1/commander/tts-file/<filename>.wav` inline or as download with HTTP Range."""
    if workspace_root is None:
        self._send(503, {"error": "workspace root is not configured"})
        return
    prefix = "/api/v1/commander/tts-file/"
    raw_name = parsed.path[len(prefix):].strip() if parsed.path.startswith(prefix) else ""
    if not re.fullmatch(r"[a-zA-Z0-9._-]{4,96}\.(?:wav|mp4|png|jpe?g|webp|gif)", raw_name, re.IGNORECASE) or ".." in raw_name:
        self._send(400, {"error": "invalid media filename"})
        return
    ext = Path(raw_name).suffix.lower()
    mime_map = {
        ".wav": "audio/wav",
        ".mp4": "video/mp4",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    media_mime = mime_map.get(ext, "application/octet-stream")
    qs = parse_qs(parsed.query)
    as_download = (qs.get("download") or ["0"])[0].strip() in {"1", "true", "yes"}
    ws = Path(workspace_root).resolve()
    search_roots = [
        (ws / "outputs" / "tts_preview").resolve(),
        (ws / "outputs").resolve(),
    ]
    media_path: Path | None = None
    for sroot in search_roots:
        cand = (sroot / raw_name).resolve()
        if cand.is_relative_to(sroot) and cand.is_file():
            media_path = cand
            break
    if media_path is None:
        self._send(404, {"error": "tts wav not found"})
        return
    size = media_path.stat().st_size
    byte_range = parse_byte_range(self.headers.get("Range"), size)
    if byte_range == "unsatisfiable":
        self.send_response(416)
        self.send_header("Content-Range", f"bytes */{size}")
        self.send_header("Content-Length", "0")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return
    start, end = (byte_range if isinstance(byte_range, tuple) else (0, max(0, size - 1)))
    self.send_response(206 if isinstance(byte_range, tuple) else 200)
    self.send_header("Content-Type", media_mime)
    self.send_header("Content-Length", str(max(0, end - start + 1) if size else 0))
    self.send_header("Accept-Ranges", "bytes")
    if isinstance(byte_range, tuple):
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    disp = "attachment" if as_download else "inline"
    self.send_header("Content-Disposition", f'{disp}; filename="{raw_name}"')
    self.send_header("Cache-Control", "no-store")
    self.send_header("X-Content-Type-Options", "nosniff")
    self.end_headers()
    if size > 0:
        with media_path.open("rb") as fh:
            fh.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)
