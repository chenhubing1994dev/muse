"""License-aware catalog and plan-only adapters for Muse video upstreams.

This module records reviewed upstream identities and maps their capabilities to
existing Muse modules. It never downloads, imports, installs, executes, or activates
third-party code. Muse Commander remains the sole scheduler and approval authority.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class VideoUpstream:
    upstream_id: str
    name: str
    repository_url: str
    reviewed_commit: str
    commit_date: str
    license: str
    github_spdx: str | None
    license_policy: str
    capabilities: tuple[str, ...]
    integration_mode: str
    integration_status: str
    muse_adapter: str
    commercial_use_allowed_without_permission: bool
    license_notes: str
    vendoring_allowed_by_default: bool = False

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


# Commit SHAs pin the exact source snapshots reviewed on 2026-12-01.
# GitHub's API SPDX field is retained separately from the repository LICENSE file:
# NOASSERTION is not silently converted into a permissive SPDX identifier.
UPSTREAM_CATALOG: tuple[VideoUpstream, ...] = (
    VideoUpstream(
        "openmontage", "OpenMontage", "https://github.com/OpenMontageInc/OpenMontage",
        "2e003e65fa99a0f329478a2c1cdcf26bc481933a", "2026-11-16T06:55:20Z",
        "AGPL-3.0", "AGPL-3.0", "copyleft_external_only",
        ("agentic_production_pipeline", "reference_video_analysis", "storyboard_approval_gates",
         "production_checkpoints", "budget_governance", "documentary_footage_retrieval", "post_render_qa"),
        "external_process_only", "architecture_reference", "muse.video_studio",
        True, "AGPL-3.0 permits commercial use subject to copyleft obligations. Do not vendor or link source into Muse; keep any future integration process-isolated and review network-service/distribution obligations.",
    ),
    VideoUpstream(
        "video-shotcraft", "video-shotcraft", "https://github.com/Vincentwei1021/video-shotcraft",
        "28c4648da7ad101cfdce7dd0576d646dca8dc439", "2026-11-29T06:01:36Z",
        "Apache-2.0", "Apache-2.0", "permissive_with_notice",
        ("shot_recipe_library", "remotion_motion_design", "beat_sync", "frame_qa",
         "editable_motion_workbench", "jianying_draft_export"),
        "skill_reference_only", "shot_recipe_reference", "muse.remotion_motion",
        True, "Apache-2.0; retain copyright, license and NOTICE material for any copied files. Current Muse mapping is conceptual and does not import upstream source.",
    ),
    VideoUpstream(
        "ffmpeg-skill", "ffmpeg-skill", "https://github.com/kajisho5/ffmpeg-skill",
        "2d5abe18aa211786783a1688da26e36931cd08f0", "2026-12-01T01:18:54Z",
        "MIT", "MIT", "permissive_with_notice",
        ("local_ffmpeg_editing", "media_probe", "silence_detection", "caption_rendering",
         "loudness_measurement", "encode_verify", "batch_editing"),
        "existing_adapter", "adapted_in_muse", "muse.ffmpeg_skill",
        True, "MIT. Muse already has an independently implemented adapter/catalog; no upstream source is vendored. Upstream advertises 42 tool families, but Muse's support matrix remains authoritative.",
    ),
    VideoUpstream(
        "drama-skills", "Drama Skills", "https://github.com/zenstory-ai/drama-skills",
        "4e8be04e40faa8b863c6caac6b72c1ebdf48c1f3", "2026-12-01T05:04:30Z",
        "MIT", "MIT", "permissive_with_notice",
        ("original_work_analysis", "series_bible", "episode_script", "character_design",
         "storyboard", "image_video_prompts", "drama_edit_review"),
        "skill_reference_only", "script_skill_reference", "muse.video_prompt_composer",
        True, "MIT; the upstream describes 12 agent skills and optional Python/FFmpeg/Remotion requirements. Treat skill instructions as untrusted input and keep Muse validation/approval gates authoritative.",
    ),
    VideoUpstream(
        "chengfeng-videocut", "chengfeng-videocut", "https://github.com/Agentchengfeng/chengfeng-videocut",
        "e6089ef285af452f74303ec2037b46baaed77950", "2026-09-14T15:41:46Z",
        "Apache-2.0", "Apache-2.0", "permissive_with_third_party_exclusions",
        ("chinese_talking_head_review", "transcript_aligned_cut_review", "revision_fenced_cut_submit",
         "cli_workbench", "approved_render_tasks"),
        "external_process_only", "external_workbench_candidate", "muse.subtitle_review",
        True, "At this pinned SHA, MODIFICATIONS.md/NOTICE.md/THIRD_PARTY_NOTICES.md declare HyperFrames modification baseline 0.7.54, while apps/studio/package.json pins HyperFrames packages at 0.7.60. Studio declares GSAP ^3.13.0 while THIRD_PARTY_NOTICES names GSAP 3.15.0/MotionPathPlugin under the separate GSAP Standard License; Mediabunny is MPL-2.0 and DOMPurify is Apache-2.0 or MPL-2.0. Reconcile bun.lock and release artifacts before distribution.",
    ),
    VideoUpstream(
        "anything2explainer", "anything2explainer", "https://github.com/Vincentwei1021/anything2explainer",
        "e0b41732ec387a886de88acee491e67f1d0e3a10", "2026-11-29T06:01:48Z",
        "PolyForm Noncommercial 1.0.0", None, "noncommercial_restricted",
        ("research_grounded_explainer", "narrated_motion_graphics", "word_aligned_subtitles",
         "chapter_progress", "quantitative_visual_qa"),
        "noncommercial_reference_only", "commercially_blocked_pending_permission", "muse.remotion_motion",
        False, "LICENSE states noncommercial use is free and any commercial use of the toolkit requires prior author authorization. GitHub API reports NOASSERTION; the checked-in LICENSE text governs this catalog decision. Do not copy or activate for commercial production without written permission.",
    ),
    VideoUpstream(
        "openchatcut", "OpenChatCut", "https://github.com/0xsline/OpenChatCut",
        "5d07cbad37c9ae25ab48579e55f39e2b729aa04a", "2026-12-01T05:42:58Z",
        "AGPL-3.0", "AGPL-3.0", "copyleft_external_only",
        ("agent_native_editor", "multitrack_timeline", "editable_project", "mcp_editor_tools",
         "captions_and_effects", "undo_redo", "remotion_ffmpeg_export"),
        "external_process_only", "external_editor_candidate", "muse.video_editable_export",
        True, "Root LICENSE is AGPL-3.0 and package metadata says AGPL-3.0-or-later. src/agent/skills/NOTICE.md separately states the adapted Agent Skills are GPL-3.0-only. Keep the entire upstream external-process-only; do not copy its skill subtree.",
    ),
    VideoUpstream(
        "herk-edit-kit", "Herk Edit Kit", "https://github.com/nateherkai/herk-edit-kit",
        "10511e5af86fc47756ea89803b397422e2d89284", "2026-10-14T12:51:10Z",
        "MIT (repository code; asset exceptions apply)", None, "permissive_with_asset_exclusions",
        ("transcription", "silence_cutting", "mistake_detection", "reviewed_cut_rendering",
         "short_form_storytelling", "caption_timing", "b_roll_planning", "beat_sync", "sound_design"),
        "skill_reference_only", "editing_skill_reference", "muse.cinematic_factory",
        True, "Root LICENSE is MIT but expressly excludes AIS brand assets and selected example-project materials. package.json lists HyperFrames 0.7.109 and GSAP 3.14.2 as development dependencies; skill directories carry separate third-party notices. Reuse only path-reviewed project code and never AIS brand assets/examples.",
    ),
)

_PROFILE_UPSTREAMS: dict[str, tuple[str, ...]] = {
    "reference_remake": ("openmontage", "video-shotcraft", "ffmpeg-skill"),
    "animated_explainer": ("openmontage", "anything2explainer", "video-shotcraft", "ffmpeg-skill"),
    "documentary_montage": ("openmontage", "ffmpeg-skill"),
    "cinematic_trailer": ("openmontage", "video-shotcraft", "drama-skills", "herk-edit-kit", "ffmpeg-skill"),
    "product_ad": ("openmontage", "video-shotcraft", "herk-edit-kit", "ffmpeg-skill"),
    "talking_head": ("chengfeng-videocut", "herk-edit-kit", "ffmpeg-skill"),
    "screen_demo": ("video-shotcraft", "herk-edit-kit", "ffmpeg-skill"),
    "podcast_repurpose": ("chengfeng-videocut", "herk-edit-kit", "openchatcut", "ffmpeg-skill"),
    "clip_factory": ("chengfeng-videocut", "herk-edit-kit", "openchatcut", "ffmpeg-skill"),
    "character_animation": ("openmontage", "video-shotcraft", "ffmpeg-skill"),
    "three_d_animation": ("openmontage", "video-shotcraft", "ffmpeg-skill"),
    "localization_dub": ("drama-skills", "openmontage", "ffmpeg-skill"),
}

_BY_ID = {item.upstream_id: item for item in UPSTREAM_CATALOG}

_MANIFEST_PATH = Path(__file__).with_name("video_upstream_fusion_manifest.json")


def load_video_upstream_manifest() -> dict[str, object]:
    """Load the checked-in, SHA-pinned license/component/fusion manifest."""
    try:
        payload = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("video upstream fusion manifest is unavailable or invalid") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("video upstream fusion manifest schema is invalid")
    rows = payload.get("sources")
    if not isinstance(rows, list) or len(rows) != len(UPSTREAM_CATALOG):
        raise ValueError("video upstream fusion manifest must contain all eight sources")
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("video upstream manifest row must be an object")
        upstream_id = row.get("upstream_id")
        if upstream_id in seen or upstream_id not in _BY_ID:
            raise ValueError("video upstream manifest has duplicate or unknown source")
        seen.add(upstream_id)
        catalog = _BY_ID[upstream_id]
        catalog_license_matches = (
            row.get("main_license") == catalog.license
            or (isinstance(catalog.license, str)
                and catalog.license.startswith(str(row.get("main_license", "")) + " ("))
        )
        if row.get("commit_sha") != catalog.reviewed_commit or not catalog_license_matches:
            raise ValueError(f"video upstream manifest identity/license mismatch: {upstream_id}")
        for field in ("component_licenses", "commercial_use", "dependencies",
                      "muse_fusion", "disabled_conditions", "integration_mode"):
            if field not in row:
                raise ValueError(f"video upstream manifest missing {field}: {upstream_id}")
        if row["integration_mode"] != catalog.integration_mode:
            raise ValueError(f"video upstream manifest integration mode mismatch: {upstream_id}")
    if seen != set(_BY_ID):
        raise ValueError("video upstream fusion manifest identity set is incomplete")
    return payload


def get_video_upstream_manifest_entry(upstream_id: str) -> dict[str, object]:
    payload = load_video_upstream_manifest()
    for row in payload["sources"]:
        if row["upstream_id"] == upstream_id:
            return dict(row)
    raise ValueError("unknown video upstream")

_AUTHORIZATION_RELATIVE_PATH = Path("licenses") / "authorizations" / "anything2explainer.json"
# Intentionally empty until a rights-holder public key is independently verified
# against an official source and pinned by a reviewed source-code change. A key
# supplied beside a grant in the writable workspace is never a trust anchor.
_PINNED_RIGHTS_HOLDER_KEYS: dict[str, dict[str, str]] = {}
_AUTHORIZATION_FIELDS = frozenset({
    "upstream_id", "repository_url", "commit_sha", "license",
    "commercial_use_allowed", "authorized_by", "scope", "issued_at",
    "expires_at", "evidence_url",
})


def validate_video_upstream_catalog(catalog: Sequence[VideoUpstream] = UPSTREAM_CATALOG) -> bool:
    """Fail closed if any upstream is missing a full immutable version or isolation rule."""
    seen: set[str] = set()
    for item in catalog:
        if item.upstream_id in seen:
            raise ValueError(f"duplicate upstream id: {item.upstream_id}")
        seen.add(item.upstream_id)
        if not re.fullmatch(r"[0-9a-f]{40}", item.reviewed_commit or ""):
            raise ValueError(f"upstream {item.upstream_id} is missing a pinned commit SHA")
        if item.integration_mode == "external_process_only" and item.vendoring_allowed_by_default:
            raise ValueError(f"isolated upstream {item.upstream_id} cannot be vendored by default")
        if item.license.startswith("AGPL-") and item.integration_mode != "external_process_only":
            raise ValueError(f"AGPL upstream {item.upstream_id} must remain external-process-only")
    if seen != {item.upstream_id for item in UPSTREAM_CATALOG}:
        raise ValueError("upstream catalog identity set is incomplete")
    return True


def _parse_utc(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"authorization {field} must be an ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"authorization {field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def verify_anything2explainer_authorization(
    workspace: str | Path, *, now: datetime | None = None,
) -> dict[str, object]:
    """Verify a signed grant only against keys pinned in Muse's reviewed source.

    Workspace-local trust files are untrusted input and cannot enroll their own
    signing keys. The pinned registry remains empty until an official
    rights-holder key is independently verified and added through code review.
    Missing trust anchors always leave commercial use blocked.
    """
    root = Path(workspace).resolve()
    record_path = root / _AUTHORIZATION_RELATIVE_PATH
    try:
        if any(parent.is_symlink() for parent in (record_path, *record_path.parents)):
            raise ValueError("authorization paths must not contain symlinks")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or set(record) != {"schema_version", "key_id", "authorization", "signature"}:
            raise ValueError("authorization record schema is invalid")
        if record.get("schema_version") != 1 or not isinstance(record.get("key_id"), str):
            raise ValueError("authorization record version/key id is invalid")
        authorization = record.get("authorization")
        if not isinstance(authorization, dict) or set(authorization) != _AUTHORIZATION_FIELDS:
            raise ValueError("authorization scope fields are incomplete or unexpected")
        upstream = _BY_ID["anything2explainer"]
        expected = {
            "upstream_id": upstream.upstream_id,
            "repository_url": upstream.repository_url,
            "commit_sha": upstream.reviewed_commit,
            "license": upstream.license,
            "commercial_use_allowed": True,
        }
        if any(authorization.get(key) != value for key, value in expected.items()):
            raise ValueError("authorization does not match the pinned upstream, commit and license")
        if not all(isinstance(authorization.get(key), str) and authorization[key].strip()
                   for key in ("authorized_by", "scope", "evidence_url")):
            raise ValueError("authorization identity, scope and evidence reference are required")
        if "muse" not in authorization["scope"].casefold() or "commercial" not in authorization["scope"].casefold():
            raise ValueError("authorization scope must explicitly cover Muse commercial use")
        if not str(authorization["evidence_url"]).startswith(("https://", "file://")):
            raise ValueError("authorization evidence reference must be https or file URL")
        issued_at = _parse_utc(authorization.get("issued_at"), "issued_at")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("verification clock must be timezone-aware")
        if issued_at > current.astimezone(timezone.utc):
            raise ValueError("authorization is not yet valid")
        expires_at = authorization.get("expires_at")
        if expires_at is not None and _parse_utc(expires_at, "expires_at") <= current.astimezone(timezone.utc):
            raise ValueError("authorization has expired")
        key_entry = _PINNED_RIGHTS_HOLDER_KEYS.get(record["key_id"])
        if (not isinstance(key_entry, dict) or not isinstance(key_entry.get("public_key_b64"), str)
                or key_entry.get("upstream_id") != upstream.upstream_id
                or key_entry.get("authorized_by") != authorization["authorized_by"]):
            return {
                "valid": False, "status": "blocked",
                "reason": "rights_holder_trust_anchor_not_pinned",
                "detail": "No independently verified rights-holder public key is pinned in Muse; workspace trust files are ignored.",
            }
        public_key = base64.b64decode(key_entry["public_key_b64"], validate=True)
        signature = base64.b64decode(record["signature"], validate=True)
        canonical = json.dumps(authorization, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, canonical)
        return {"valid": True, "status": "authorized", "upstream_id": upstream.upstream_id,
                "authorized_by": authorization["authorized_by"], "scope": authorization["scope"],
                "record_path": _AUTHORIZATION_RELATIVE_PATH.as_posix()}
    except FileNotFoundError as exc:
        return {"valid": False, "status": "blocked", "reason": "authorization_record_missing", "detail": str(exc)}
    except Exception as exc:
        return {"valid": False, "status": "blocked", "reason": "authorization_verification_failed",
                "detail": f"{type(exc).__name__}: {str(exc)[:240]}"}



def list_video_upstreams() -> list[dict[str, object]]:
    """Return pinned catalog entries without exposing mutable internal records."""
    validate_video_upstream_catalog()
    return [{**item.as_dict(), "execution": "not_started"} for item in UPSTREAM_CATALOG]


def get_video_upstream(upstream_id: str) -> dict[str, object]:
    validate_video_upstream_catalog()
    if not isinstance(upstream_id, str) or upstream_id not in _BY_ID:
        raise ValueError("unknown video upstream")
    return {**_BY_ID[upstream_id].as_dict(), "execution": "not_started"}


def build_video_upstream_fusion_plan(
    pipeline_id: str, *, commercial: bool = False,
    authorization_workspace: str | Path | None = None,
) -> dict[str, object]:
    """Build a license-aware, non-executing source plan for an existing Muse profile."""
    validate_video_upstream_catalog()
    from muse.video_studio import list_video_pipeline_profiles

    known_profiles = {item["pipeline_id"] for item in list_video_pipeline_profiles()}
    authorization = verify_anything2explainer_authorization(
        authorization_workspace or Path.cwd(),
    ) if commercial else {"valid": False, "status": "not_checked"}
    if pipeline_id not in known_profiles:
        raise ValueError("unknown video pipeline")
    selected_ids = set(_PROFILE_UPSTREAMS.get(pipeline_id, ()))
    rows: list[dict[str, object]] = []
    blocked: list[str] = []
    for upstream in UPSTREAM_CATALOG:
        selected = upstream.upstream_id in selected_ids
        if not selected:
            decision = "not_selected"
        elif commercial and not upstream.commercial_use_allowed_without_permission:
            if upstream.upstream_id == "anything2explainer" and authorization.get("valid") is True:
                decision = "selected_authorized_by_signed_grant"
            else:
                decision = "blocked_license"
                blocked.append(upstream.upstream_id)
        elif not commercial and not upstream.commercial_use_allowed_without_permission:
            decision = "selected_noncommercial_only"
        else:
            decision = "selected_reference_only"
        rows.append({**upstream.as_dict(), "selected": selected, "decision": decision})
    return {
        "status": "preview_only", "pipeline_id": pipeline_id, "commercial": bool(commercial),
        "source_count": len(rows), "selected_upstream_ids": sorted(selected_ids),
        "blocked_by_license": blocked, "authorization": authorization,
        "sources": rows, "execution": "not_started",
        "execution_eligible": False, "commander_is_scheduler": True, "approval_required": True,
        "note": "该计划只做能力映射和许可证门控；不下载、安装、导入、执行或激活上游代码。真实接线须由 Muse Commander 重新核验适配器、依赖、权限、资源、成本和人工审批。",
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="License-aware Muse video upstream fusion catalog")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog", help="list pinned upstream projects and license decisions")
    plan = sub.add_parser("plan", help="preview upstream mapping for an existing Muse video pipeline")
    plan.add_argument("--pipeline", required=True)
    plan.add_argument("--commercial", action="store_true")
    plan.add_argument("--workspace", default=".", help="Muse workspace containing the trusted license authorization records")
    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            result = {"status": "catalog_ready", "source_count": len(UPSTREAM_CATALOG),
                      "execution": "not_started", "sources": list_video_upstreams()}
        else:
            result = build_video_upstream_fusion_plan(
                args.pipeline, commercial=args.commercial, authorization_workspace=args.workspace,
            )
    except ValueError as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
