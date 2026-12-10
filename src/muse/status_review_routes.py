"""Product review and initiative performance/feedback POST route helpers for status_api."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult

from muse.product_builder import ProductBuildError
from muse.status_products import (
    VideoProductBuilder,
    _find_product_subtitle_review,
    _verified_product_files,
)


def dispatch_product_review_post(
    handler: Any,
    parsed: SplitResult,
    *,
    products_path: Path | None,
    products_workspace: Path,
    workspace_root: Path,
    enable_http_human_review_approve: bool,
    verified_product_files_fn: Any = _verified_product_files,
    find_product_subtitle_review_fn: Any = _find_product_subtitle_review,
    video_product_builder_cls: Any = VideoProductBuilder,
) -> bool:
    """Handle product visual-review, human-review/approve, and subtitle-review/approve POST routes."""
    visual_review_match = re.fullmatch(
        r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/visual-review",
        parsed.path,
    )
    if visual_review_match:
        if products_path is None:
            handler._send(503, {"error": "product store is not configured"})
            return True
        from muse.video_human_review import (
            VisualReviewEvidenceError, VisualReviewLedger,
            validate_visual_review_payload, verify_visual_review_evidence,
        )
        try:
            if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                handler._send(415, {"error": "application/json required"})
                return True
            length = int(handler.headers.get("Content-Length", "0"))
            if length < 1 or length > 64 * 1024:
                raise ValueError("request body must contain 1-65536 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            # C6: explicit human visual review requires payload["confirmation"] == "RECORD-VISUAL-REVIEW"
            payload = validate_visual_review_payload(json.loads(raw.decode("utf-8")))
            initiative_id, version = visual_review_match.groups()
            product_dir, manifest, files = verified_product_files_fn(products_path, initiative_id, version)
            if manifest.get("product_kind") != "video_creator":
                handler._send(404, {"error": "video product not found"})
                return True
            evidence = verify_visual_review_evidence(
                product_dir, initiative_id, version, files["video.mp4"][0],
            )
            ledger_path = "data/reviews/visual-content-reviews.sqlite3"
            with VisualReviewLedger(ledger_path, workspace_root=workspace_root) as ledger:
                record = ledger.append(initiative_id, version, payload, evidence)
            from muse.video_publish_package import _review_record_status
            record["evidence_status"] = _review_record_status(
                record, category="visual_content", initiative_id=initiative_id,
                version_id=version, video_sha256=evidence["video_sha256"],
                required_artifacts=evidence["artifact_sha256"],
                release_manifest_sha256=evidence["release_manifest_sha256"],
            )
            handler._send(201, {
                "api_version": 1, "identity_assurance": "self_asserted_local_session",
                "record": record, "append_only": True, "digital_signature": False,
            })
        except VisualReviewEvidenceError as exc:
            handler._send(409, {"error": str(exc)})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except FileNotFoundError:
            handler._send(404, {"error": "verified contact sheet is required before visual review"})
        except (KeyError, TypeError):
            handler._send(409, {"error": "visual review product evidence is incomplete"})
        except (OSError, sqlite3.Error):
            handler._send(503, {"error": "visual review ledger unavailable"})
        return True

    human_review_approval_match = re.fullmatch(
        r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/human-review/approve",
        parsed.path,
    )
    if human_review_approval_match:
        initiative_id, version = human_review_approval_match.groups()
        if not enable_http_human_review_approve:
            from muse.one_click_video import build_human_review_cli_command
            handler._send(403, {
                "error": "HTTP human-review approve endpoint is disabled by default; use the interactive CLI",
                "cli_command": build_human_review_cli_command(initiative_id, version, action="approve-review"),
            })
            return True
        if products_path is None:
            handler._send(503, {"error": "product store is not configured"})
            return True
        try:
            if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                handler._send(415, {"error": "application/json required"})
                return True
            if not (handler.headers.get("X-Muse-Human-Review") or "").strip():
                handler._send(403, {"error": "missing required custom header X-Muse-Human-Review"})
                return True
            length = int(handler.headers.get("Content-Length", "0"))
            if length < 1 or length > 64 * 1024:
                raise ValueError("request body must contain 1-65536 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            allowed_keys = {
                "reviewer",
                "decision",
                "notes",
                "confirmation",
                "passphrase",
                "expected_passphrase_fingerprint",
                "test_fixture",
                "checklist_checked",
            }
            if not set(payload).issubset(allowed_keys) or "reviewer" not in payload or "decision" not in payload:
                raise ValueError(
                    "body requires reviewer and decision (optional notes, confirmation, passphrase, expected_passphrase_fingerprint, test_fixture, checklist_checked)"
                )
            test_fixture_flag = payload.get("test_fixture", False)
            if not isinstance(test_fixture_flag, bool):
                raise ValueError("test_fixture must be a boolean")
            from muse.one_click_video import submit_human_review
            outcome = submit_human_review(
                products_path,
                initiative_id,
                version,
                reviewer=str(payload["reviewer"]),
                decision=str(payload["decision"]),
                notes=str(payload.get("notes", "")),
                confirmation=str(payload.get("confirmation", "")),
                passphrase=payload.get("passphrase") if isinstance(payload.get("passphrase"), str) else None,
                expected_passphrase_fingerprint=(
                    payload.get("expected_passphrase_fingerprint")
                    if isinstance(payload.get("expected_passphrase_fingerprint"), str)
                    else None
                ),
                test_fixture=test_fixture_flag,
                checklist_checked=payload.get("checklist_checked") if isinstance(payload.get("checklist_checked"), list) else None,
            )
            hr = outcome["human_review"]
            handler._send(200, {
                "api_version": 1,
                "initiative_id": initiative_id,
                "version_id": version,
                "ready_to_publish": outcome["ready_to_publish"],
                "test_fixture": hr.get("test_fixture") is True,
                "human_review": {
                    "status": hr["status"],
                    "approved": hr["approved"],
                    "real_human_approved": hr.get("real_human_approved") is True,
                    "test_fixture": hr.get("test_fixture") is True,
                    "passphrase_verified": hr.get("passphrase_verified") is True,
                    "decision": hr["decision"],
                    "reviewer": hr["reviewer"],
                    "reviewed_at": hr["reviewed_at"],
                    "notes": hr["notes"],
                },
            })
        except PermissionError as exc:
            handler._send(403, {"error": str(exc)})
        except FileNotFoundError:
            handler._send(404, {"error": "product not found"})
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            handler._send(409, {"error": str(exc)})
        return True

    subtitle_approval_match = re.fullmatch(
        r"/api/v1/products/([0-9a-f]{32})/([0-9a-f]{20})/subtitle-review/approve",
        parsed.path,
    )
    if subtitle_approval_match:
        if products_path is None:
            handler._send(503, {"error": "product store is not configured"})
            return True
        try:
            if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                handler._send(415, {"error": "application/json required"})
                return True
            length = int(handler.headers.get("Content-Length", "0"))
            if length < 1 or length > 64 * 1024:
                raise ValueError("request body must contain 1-65536 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            required = {
                "reviewed_segment_indexes", "corrections", "reviewer", "reviewer_id",
                "reviewer_role", "rationale", "evidence_refs", "confirmation",
            }
            if not isinstance(payload, dict) or set(payload) != required:
                raise ValueError("body requires reviewed segments, corrections, reviewer identity, role, rationale, evidence references and confirmation only")
            if payload["confirmation"] != "APPROVE-HUMAN-REVIEW":
                raise ValueError("explicit human approval confirmation is required")
            initiative_id, version = subtitle_approval_match.groups()
            _, manifest, _ = verified_product_files_fn(products_path, initiative_id, version)
            if manifest.get("product_kind") != "video_creator":
                handler._send(404, {"error": "video product not found"})
                return True
            review_document = find_product_subtitle_review_fn(products_workspace, manifest)
            from muse.subtitle_review import apply_human_subtitle_review
            approved_review = apply_human_subtitle_review(
                review_document,
                reviewed_segment_indexes=payload["reviewed_segment_indexes"],
                corrections=payload["corrections"],
                reviewer=payload["reviewer"],
                approve=True,
                reviewer_id=payload["reviewer_id"],
                reviewer_role=payload["reviewer_role"],
                rationale=payload["rationale"],
                evidence_refs=payload["evidence_refs"],
            )
            result = video_product_builder_cls(products_workspace).package_approved_subtitle_revision(
                initiative_id, version, approved_review,
            )
            handler._send(201, {
                "api_version": 1,
                "product": {
                    "initiative_id": result["initiative_id"],
                    "version_id": result["version_id"],
                    "creator_initiative_id": result.get("creator_initiative_id"),
                    "validated": result["validated"],
                    "status": result["status"],
                    "subtitle_review": result.get("subtitle_review"),
                    "quality_gate": result.get("quality_gate"),
                    "relative_path": result["relative_path"],
                },
            })
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except FileNotFoundError:
            handler._send(404, {"error": "matching subtitle review or product not found"})
        except (OSError, sqlite3.Error):
            handler._send(503, {"error": "subtitle review approval unavailable"})
        except Exception as exc:
            if type(exc).__name__ == "VideoProductError":
                handler._send(409, {"error": str(exc)})
            else:
                handler._send(503, {"error": "subtitle review approval unavailable"})
        return True

    return False


def dispatch_initiative_post(
    handler: Any,
    parsed: SplitResult,
    *,
    initiatives_path: Path | None,
    products_path: Path | None,
    knowledge_path: Path | None,
    workspace_root: Path,
    verified_product_files_fn: Any = _verified_product_files,
) -> bool:
    """Handle initiative performance and feedback POST routes."""
    initiative_performance_match = re.fullmatch(r"/api/v1/initiatives/([0-9a-f]{32})/performance", parsed.path)
    if initiative_performance_match:
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(503, {"error": "initiative store is not configured"})
            return True
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if length < 1 or length > 8192:
                raise ValueError("request body must contain 1-8192 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            allowed = {"idempotency_key", "platform", "source", "currency", "published_at", "source_reference", "notes", "metrics", "content_profile"}
            required = {"idempotency_key", "platform", "source", "metrics"}
            if not isinstance(payload, dict) or not required.issubset(payload) or set(payload) - allowed:
                raise ValueError("body requires idempotency_key, platform, source and metrics; only documented optional fields are accepted")
            from muse.commander_routes import HANDLER_INITIATIVE_PERFORMANCE, submit_and_wait
            routed = submit_and_wait(
                workspace_root,
                handler=HANDLER_INITIATIVE_PERFORMANCE,
                route_args={
                    "initiatives_path": str(initiatives_path),
                    "initiative_id": initiative_performance_match.group(1),
                    "payload": payload,
                },
                title="Record initiative performance",
                objective="通过 MuseCommander 记录创作者项目表现快照",
                request_key=uuid.uuid4().hex,
            )
            out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
            if routed["status"] == "succeeded" and out.get("ok"):
                handler._send(int(out.get("http_status", 201)), {
                    "api_version": 1,
                    "snapshot": out["snapshot"],
                    "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
                })
            elif routed["status"] == "succeeded" and out.get("error"):
                handler._send(int(out.get("http_status", 400)), {"error": out["error"]})
            else:
                handler._send(
                    503 if routed["status"] in {"queued", "pending_approval"} else 502,
                    {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")},
                )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            handler._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            handler._send(503, {"error": "initiative performance store unavailable"})
        return True

    initiative_feedback_match = re.fullmatch(r"/api/v1/initiatives/([0-9a-f]{32})/feedback", parsed.path)
    if initiative_feedback_match:
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(503, {"error": "initiative store is not configured"})
            return True
        if handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            handler._send(415, {"error": "application/json required"})
            return True
        try:
            length = int(handler.headers.get("Content-Length", "0"))
            if length < 1 or length > 8192:
                raise ValueError("request body must contain 1-8192 bytes")
            raw = handler.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete request body")
            payload = json.loads(raw.decode("utf-8"))
            allowed = {
                "feedback", "decision", "reviewer", "source", "evolution_cycle_id",
                "idempotency_key", "product_version", "feedback_kind",
            }
            required = {"feedback", "decision"}
            if not isinstance(payload, dict) or not required.issubset(payload) or set(payload) - allowed:
                raise ValueError("body requires feedback and decision with only documented optional fields")
            initiative_id = initiative_feedback_match.group(1)
            idempotency_key = payload.get("idempotency_key")
            product_version = payload.get("product_version")
            feedback_kind = payload.get("feedback_kind")
            feedback_kinds = {"usability", "support", "counter_evidence", "experiment_result", "other"}
            if idempotency_key is not None and (
                not isinstance(idempotency_key, str)
                or not re.fullmatch(r"[0-9a-f]{32}", idempotency_key)
            ):
                raise ValueError("idempotency_key must be a 32-character lowercase hexadecimal request ID")
            if product_version is not None:
                if not isinstance(product_version, str) or not re.fullmatch(r"[0-9a-f]{20}", product_version):
                    raise ValueError("product_version must be a valid 20-character product version ID")
                if idempotency_key is None:
                    raise ValueError("product feedback requires an idempotency_key")
                if feedback_kind not in feedback_kinds:
                    raise ValueError("product feedback requires a supported feedback_kind")
                if (not isinstance(payload["feedback"], str) or not payload["feedback"].strip()
                        or len(payload["feedback"].strip()) > 2000 or "\x00" in payload["feedback"]):
                    raise ValueError("product feedback must contain 1-2000 characters")
                if products_path is None or knowledge_path is None or not knowledge_path.is_file():
                    handler._send(503, {"error": "product feedback stores are not configured"})
                    return True
                try:
                    _, product_manifest, _ = verified_product_files_fn(products_path, initiative_id, product_version)
                except FileNotFoundError:
                    handler._send(404, {"error": "product version not found"})
                    return True
                except (ValueError, ProductBuildError):
                    handler._send(409, {"error": "product version failed integrity verification"})
                    return True
                if product_manifest.get("product_kind", "offline_product") != "offline_product":
                    handler._send(404, {"error": "feedback is only supported for offline product prototypes"})
                    return True
                if (product_manifest.get("initiative_id") not in (None, initiative_id)
                        or product_manifest.get("version_id") not in (None, product_version)):
                    handler._send(409, {"error": "product version does not match the requested initiative"})
                    return True
            elif feedback_kind is not None:
                raise ValueError("feedback_kind requires a product_version")
            from muse.commander_routes import HANDLER_INITIATIVE_FEEDBACK, submit_and_wait
            routed = submit_and_wait(
                workspace_root,
                handler=HANDLER_INITIATIVE_FEEDBACK,
                route_args={
                    "initiatives_path": str(initiatives_path),
                    "initiative_id": initiative_id,
                    "payload": payload,
                    "knowledge_path": str(knowledge_path) if knowledge_path is not None else None,
                },
                title="Record initiative feedback",
                objective="通过 MuseCommander 记录创作者项目反馈",
                request_key=uuid.uuid4().hex,
            )
            out = routed.get("output") if isinstance(routed.get("output"), dict) else {}
            if routed["status"] == "succeeded" and out.get("ok"):
                handler._send(int(out.get("http_status", 201)), {
                    "api_version": 1,
                    "feedback": out["feedback"],
                    "commander": {k: routed.get(k) for k in ("ticket_id", "status", "receipt_sha256")},
                })
            elif routed["status"] == "succeeded" and out.get("error"):
                handler._send(int(out.get("http_status", 400)), {"error": out["error"]})
            else:
                handler._send(
                    503 if routed["status"] in {"queued", "pending_approval"} else 502,
                    {"error": f"commander ticket {routed['status']}", "error_code": routed.get("error_code")},
                )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
            handler._send(400, {"error": str(exc)})
        except (OSError, sqlite3.Error):
            handler._send(503, {"error": "initiative feedback store unavailable"})
        return True

    return False
