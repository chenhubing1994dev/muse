"""Unified Commercial Platform Adapter interface and local draft/sandbox registry.

Keeps platform-specific draft, authorization, lead, conversion, and readback
contracts decoupled from Muse core business logic while strictly enforcing:
- default ``draft_only`` mode (no unauthorized external publishing or ad spend),
- truthful ``unconfigured_no_credentials`` reporting when no real account exists,
- idempotent draft/lead/conversion ingestion,
- hard isolation preventing simulated callbacks from writing into production ledgers.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.commerce_attribution import (
    VALID_DATA_ORIGINS,
    VALID_REVENUE_STATES,
    record_commercial_event,
    register_video_commercial_record,
)


class CommercialPlatformAdapter:
    """Base adapter contract for external publishing and commercialization platforms."""

    platform_id: str = "generic"
    display_name: str = "Generic Platform"
    supported_aspect_ratios: tuple[str, ...] = ("9:16", "16:9")
    title_max_chars: int = 100
    description_max_chars: int = 1000
    max_duration_seconds: int = 600
    supported_formats: tuple[str, ...] = ("mp4",)
    cover_requirements: str = "jpg/png, >= 720p, matching aspect ratio"
    supports_subtitles: bool = True
    supports_tags: bool = True

    def get_platform_spec(self) -> dict[str, Any]:
        """Return platform publishing limits, auth readiness, error handling, and retry policies."""
        acct = self.check_account_status()
        auth = self.check_authorization_status()
        return {
            "platform": self.platform_id,
            "display_name": self.display_name,
            "title_max_chars": self.title_max_chars,
            "description_max_chars": self.description_max_chars,
            "supported_aspect_ratios": list(self.supported_aspect_ratios),
            "max_duration_seconds": self.max_duration_seconds,
            "supported_formats": list(self.supported_formats),
            "cover_requirements": self.cover_requirements,
            "supports_subtitles": self.supports_subtitles,
            "supports_tags": self.supports_tags,
            "credential_status": acct["status"],
            "configured": acct["configured"],
            "auth_scope": "draft_only_local" if not acct["configured"] else "scoped_oauth",
            "token_expiry_handling": "fail_closed_require_human_reauth",
            "rate_limit_policy": "exponential_backoff_with_jitter",
            "retry_policy": "idempotent_key_dedup_max_3_retries",
            "error_codes": ["ERR_NO_CREDENTIALS", "ERR_TOKEN_EXPIRED", "ERR_RATE_LIMITED", "ERR_APPROVAL_REQUIRED"],
            "publish_chain": [
                "content_prepare", "quality_gate", "local_draft",
                "human_approval", "valid_authorization", "publish_task",
                "platform_readback", "audit_record",
            ],
            "external_publish_authorized": auth["external_publish_authorized"],
        }

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()

    def _draft_dir(self) -> Path:
        d = self.workspace_root / "data" / "commerce" / "adapter_drafts" / self.platform_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _draft_index_path(self) -> Path:
        return self._draft_dir() / "drafts.jsonl"

    def _read_drafts(self) -> list[dict[str, Any]]:
        p = self._draft_index_path()
        if not p.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for ln in p.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                rows.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
        return rows

    def check_account_status(self) -> dict[str, Any]:
        """Report truthful account configuration state without inventing credentials."""
        return {
            "platform": self.platform_id,
            "display_name": self.display_name,
            "configured": False,
            "account_id": None,
            "status": "unconfigured_no_credentials",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def check_authorization_status(self) -> dict[str, Any]:
        """Report publish authorization status (strictly draft_only by default)."""
        return {
            "platform": self.platform_id,
            "default_mode": "draft_only",
            "external_publish_authorized": False,
            "paid_spend_authorized": False,
            "requires_human_approval": True,
            "approval_token_required": "APPROVE-VIDEO-PUBLISH-DRAFT",
        }

    def create_content_draft(
        self,
        *,
        video_plan_id: str,
        title: str,
        video_version: int = 0,
        idempotency_key: str,
        cost_minor: int = 0,
        currency: str = "USD",
        campaign_id: str = "",
        landing_page_slug: str = "",
        data_origin: str = "sandbox",
    ) -> dict[str, Any]:
        """Create a local idempotent draft and register attribution without publishing externally."""
        if data_origin not in VALID_DATA_ORIGINS:
            raise ValueError(f"invalid data_origin {data_origin!r}")
        if not idempotency_key or len(idempotency_key) > 80:
            raise ValueError("idempotency_key must be 1..80 characters")

        for existing in self._read_drafts():
            if existing.get("idempotency_key") == idempotency_key:
                return {**existing, "deduplicated": True}

        reg = register_video_commercial_record(
            self.workspace_root,
            video_plan_id=video_plan_id,
            video_version=video_version,
            platform=self.platform_id,
            landing_page_slug=landing_page_slug,
            campaign_id=campaign_id,
            cost_minor=cost_minor,
            currency=currency,
            data_origin=data_origin,
        )
        draft_id = f"drf-{self.platform_id[:4]}-{uuid.uuid4().hex[:10]}"
        draft = {
            "draft_id": draft_id,
            "platform": self.platform_id,
            "video_plan_id": video_plan_id,
            "video_version": int(video_version),
            "title": str(title or "").strip()[:160],
            "attribution_record_id": reg["record_id"],
            "idempotency_key": idempotency_key,
            "publish_status": "draft_only",
            "can_publish": False,
            "external_content_id": None,
            "data_origin": data_origin,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "deduplicated": False,
        }
        payload_hash = hashlib.sha256(
            json.dumps(draft, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        draft["draft_sha256"] = payload_hash
        with self._draft_index_path().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(draft, ensure_ascii=False) + "\n")
        return draft

    def read_publish_status(self, draft_id: str) -> dict[str, Any]:
        """Read current publish status for a draft (never claims external publish without live receipt)."""
        for item in self._read_drafts():
            if item.get("draft_id") == draft_id:
                return {
                    "found": True,
                    "draft_id": draft_id,
                    "platform": self.platform_id,
                    "publish_status": item.get("publish_status", "draft_only"),
                    "external_content_id": item.get("external_content_id"),
                    "can_publish": False,
                    "data_origin": item.get("data_origin", "sandbox"),
                }
        return {"found": False, "draft_id": draft_id, "platform": self.platform_id}

    def ingest_lead_source(
        self,
        *,
        draft_id: str,
        lead_id: str,
        source_channel: str,
        idempotency_key: str,
        data_origin: str = "sandbox",
    ) -> dict[str, Any]:
        """Record an idempotent lead attributed to a platform draft."""
        draft = next((d for d in self._read_drafts() if d.get("draft_id") == draft_id), None)
        if draft is None:
            raise ValueError(f"unknown draft_id {draft_id!r} for platform {self.platform_id}")
        if draft.get("data_origin") != "production" and data_origin == "production":
            raise PermissionError("cannot promote a non-production draft lead into production data_origin")
        ev = record_commercial_event(
            self.workspace_root,
            record_id=draft["attribution_record_id"],
            lead_id=lead_id,
            conversion_event=f"lead:{source_channel}",
            revenue_state="estimated",
            amount_minor=0,
            idempotency_key=idempotency_key,
            note=f"adapter={self.platform_id};data_origin={data_origin}",
        )
        return {"ok": True, "platform": self.platform_id, "draft_id": draft_id, "event": ev}

    def ingest_conversion_event(
        self,
        *,
        draft_id: str,
        conversion_event: str,
        amount_minor: int,
        currency: str = "USD",
        revenue_state: str = "estimated",
        ledger_entry_id: str | None = None,
        idempotency_key: str,
        data_origin: str = "sandbox",
        simulated_callback: bool = True,
    ) -> dict[str, Any]:
        """Record a conversion event while blocking simulated callbacks from production ledgers."""
        if revenue_state not in VALID_REVENUE_STATES:
            raise ValueError(f"invalid revenue_state {revenue_state!r}")
        if simulated_callback and data_origin == "production":
            raise PermissionError("simulated platform callbacks are forbidden from writing to production data_origin")
        draft = next((d for d in self._read_drafts() if d.get("draft_id") == draft_id), None)
        if draft is None:
            raise ValueError(f"unknown draft_id {draft_id!r} for platform {self.platform_id}")
        ev = record_commercial_event(
            self.workspace_root,
            record_id=draft["attribution_record_id"],
            conversion_event=conversion_event,
            revenue_state=revenue_state,
            amount_minor=int(amount_minor),
            currency=currency,
            ledger_entry_id=ledger_entry_id,
            idempotency_key=idempotency_key,
            note=f"adapter={self.platform_id};data_origin={data_origin};simulated={simulated_callback}",
        )
        return {"ok": True, "platform": self.platform_id, "draft_id": draft_id, "event": ev}

    def readback_platform_metrics(self, draft_id: str) -> dict[str, Any]:
        """Return truthful readback state: live external metrics are unavailable without credentials."""
        status = self.read_publish_status(draft_id)
        return {
            "platform": self.platform_id,
            "draft_id": draft_id,
            "found": bool(status.get("found")),
            "live_metrics_available": False,
            "reason": "platform_account_unconfigured_draft_only",
            "publish_status": status.get("publish_status"),
            "external_content_id": status.get("external_content_id"),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }


class DouyinAdapter(CommercialPlatformAdapter):
    platform_id = "douyin"
    display_name = "抖音 (Douyin)"
    supported_aspect_ratios = ("9:16",)
    title_max_chars = 55
    description_max_chars = 1000
    max_duration_seconds = 900
    cover_requirements = "9:16 jpg/png, 1080x1920 recommended"


class BilibiliAdapter(CommercialPlatformAdapter):
    platform_id = "bilibili"
    display_name = "哔哩哔哩 (Bilibili)"
    supported_aspect_ratios = ("16:9", "9:16")
    title_max_chars = 80
    description_max_chars = 2000
    max_duration_seconds = 36000
    cover_requirements = "16:9 jpg/png, >= 1146x717"


class XiaohongshuAdapter(CommercialPlatformAdapter):
    platform_id = "xiaohongshu"
    display_name = "小红书 (Xiaohongshu)"
    supported_aspect_ratios = ("9:16", "3:4")
    title_max_chars = 20
    description_max_chars = 1000
    max_duration_seconds = 900
    cover_requirements = "3:4 or 9:16 jpg/png, >= 1080x1440"


class YouTubeShortsAdapter(CommercialPlatformAdapter):
    platform_id = "youtube_shorts"
    display_name = "YouTube Shorts"
    supported_aspect_ratios = ("9:16", "16:9")
    title_max_chars = 100
    description_max_chars = 5000
    max_duration_seconds = 180
    cover_requirements = "9:16 or 16:9 jpg/png, >= 1080x1920"


class PlatformAdapterRegistry:
    """Unified registry of commercialization adapters for Muse."""

    _CLASSES: dict[str, type[CommercialPlatformAdapter]] = {
        "douyin": DouyinAdapter,
        "bilibili": BilibiliAdapter,
        "xiaohongshu": XiaohongshuAdapter,
        "youtube_shorts": YouTubeShortsAdapter,
    }

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()

    def get(self, platform_id: str) -> CommercialPlatformAdapter:
        key = str(platform_id or "").strip().lower()
        cls = self._CLASSES.get(key)
        if cls is None:
            raise ValueError(f"unsupported platform adapter {platform_id!r}; expected one of {sorted(self._CLASSES)}")
        return cls(self.workspace_root)

    def summary(self) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        for key in sorted(self._CLASSES):
            ad = self._CLASSES[key](self.workspace_root)
            acct = ad.check_account_status()
            auth = ad.check_authorization_status()
            drafts = ad._read_drafts()
            items.append({
                "platform": key,
                "display_name": ad.display_name,
                "configured": acct["configured"],
                "account_status": acct["status"],
                "default_mode": auth["default_mode"],
                "external_publish_authorized": auth["external_publish_authorized"],
                "requires_human_approval": auth["requires_human_approval"],
                "local_draft_count": len(drafts),
                "platform_spec": ad.get_platform_spec(),
            })
        return {
            "adapter_count": len(items),
            "configured_count": sum(1 for i in items if i["configured"]),
            "default_mode": "draft_only",
            "adapters": items,
            "honesty_boundary": "unconfigured_adapters_never_publish_externally_or_fake_metrics",
        }
