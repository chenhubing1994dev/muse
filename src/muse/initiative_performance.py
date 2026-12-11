"""Platform performance snapshot recording, aggregation & cohort analytics for InitiativeStore."""

from __future__ import annotations

import json
import math
import re
import uuid
from datetime import datetime
from typing import Any, Collection


def record_initiative_performance(
    store: Any,
    initiative_id: str,
    *,
    idempotency_key: str,
    platform: str,
    source: str,
    currency: str = "SGD",
    metrics: dict[str, Any],
    published_at: str | None = None,
    source_reference: str = "",
    notes: str = "",
    content_profile: dict[str, Any] | None = None,
    content_profile_fields: Collection[str],
) -> dict[str, Any]:
    """Append one validated platform-performance snapshot; identical replays are idempotent."""
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
    if not isinstance(idempotency_key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", idempotency_key):
        raise ValueError("idempotency_key must contain 1-128 safe characters")
    if not isinstance(platform, str) or platform not in {
        "youtube", "tiktok", "douyin", "instagram", "facebook", "bilibili", "other"
    }:
        raise ValueError("unsupported platform")
    if not isinstance(source, str) or source not in {"official_analytics", "manual_entry"}:
        raise ValueError("source must be official_analytics or manual_entry")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("currency must be a three-letter uppercase ISO currency code")
    if published_at is not None:
        if not isinstance(published_at, str) or len(published_at) > 64:
            raise ValueError("published_at must be an ISO-8601 timestamp")
        try:
            parsed_published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("published_at must be an ISO-8601 timestamp") from exc
        if parsed_published.tzinfo is None or parsed_published.utcoffset() is None:
            raise ValueError("published_at must include a timezone")
        published_at = parsed_published.isoformat()
    for value, field, maximum in (
        (source_reference, "source_reference", 500),
        (notes, "notes", 1000),
    ):
        if not isinstance(value, str) or len(value) > maximum:
            raise ValueError(f"{field} must be a string of at most {maximum} characters")
    if not isinstance(metrics, dict) or not metrics:
        raise ValueError("metrics must be a non-empty object")
    if content_profile is None:
        content_profile = {}
    if not isinstance(content_profile, dict) or set(content_profile) - set(content_profile_fields):
        raise ValueError("content_profile must contain only documented creative dimensions")
    normalized_profile = {}
    for field, value in content_profile.items():
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 80
            or any(ord(char) < 32 for char in value)
        ):
            raise ValueError(f"content_profile.{field} must be non-empty text of at most 80 characters")
        normalized_profile[field] = value.strip()
    content_profile_json = json.dumps(
        normalized_profile, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    count_fields = {
        "views", "likes", "comments", "saves", "shares", "cta_clicks",
        "qualified_leads", "orders", "reported_revenue_minor",
        "settled_revenue_minor", "production_cost_minor",
    }
    rate_fields = {"three_second_retention_pct", "completion_rate_pct", "avg_watch_seconds"}
    if set(metrics) - count_fields - rate_fields:
        raise ValueError("metrics contains unsupported fields")
    normalized: dict[str, Any] = {}
    for field in sorted(count_fields):
        value = metrics.get(field, 0)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 2**63 - 1:
            raise ValueError(f"{field} must be a non-negative integer")
        normalized[field] = value
    for field in sorted(rate_fields):
        if field not in metrics:
            normalized[field] = None
            continue
        value = metrics[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be a finite non-negative number")
        value = float(value)
        if not math.isfinite(value) or value < 0 or (field != "avg_watch_seconds" and value > 100):
            raise ValueError(f"{field} is outside its allowed range")
        normalized[field] = value
    exists = store.connection.execute(
        "SELECT 1 FROM creator_initiatives WHERE id=?", (initiative_id,)
    ).fetchone()
    if exists is None:
        raise KeyError(initiative_id)
    columns = [
        "views", "likes", "comments", "saves", "shares", "cta_clicks",
        "qualified_leads", "orders", "reported_revenue_minor", "settled_revenue_minor",
        "production_cost_minor", "three_second_retention_pct", "completion_rate_pct", "avg_watch_seconds",
    ]
    values = [normalized[field] for field in columns]

    def same_snapshot(row: Any) -> bool:
        return (
            json.loads(row["content_profile_json"] or "{}") == normalized_profile
            and row["platform"] == platform
            and row["source"] == source
            and row["currency"] == currency
            and row["published_at"] == published_at
            and row["source_reference"] == source_reference
            and row["notes"] == notes
            and all(row[field] == value for field, value in zip(columns, values))
        )

    existing = store.connection.execute(
        "SELECT * FROM initiative_performance_snapshots WHERE initiative_id=? AND idempotency_key=?",
        (initiative_id, idempotency_key),
    ).fetchone()
    if existing is not None:
        if not same_snapshot(existing):
            raise ValueError("idempotency_key was already used with different performance data")
        return store._decode_performance_snapshot(existing)
    snapshot_id = uuid.uuid4().hex
    captured_at = store._now()
    insert_columns = [
        "id", "initiative_id", "idempotency_key", "platform", "source", "currency",
        "published_at", "captured_at", "source_reference", "notes", *columns, "content_profile_json",
    ]
    cursor = store.connection.execute(
        f"INSERT OR IGNORE INTO initiative_performance_snapshots({','.join(insert_columns)}) "
        f"VALUES({','.join('?' for _ in insert_columns)})",
        [
            snapshot_id, initiative_id, idempotency_key, platform, source, currency,
            published_at, captured_at, source_reference, notes, *values, content_profile_json,
        ],
    )
    if cursor.rowcount == 0:
        existing = store.connection.execute(
            "SELECT * FROM initiative_performance_snapshots WHERE initiative_id=? AND idempotency_key=?",
            (initiative_id, idempotency_key),
        ).fetchone()
        if existing is None or not same_snapshot(existing):
            raise ValueError("idempotency_key was already used with different performance data")
        return store._decode_performance_snapshot(existing)
    store.connection.commit()
    return store._decode_performance_snapshot(
        store.connection.execute(
            "SELECT * FROM initiative_performance_snapshots WHERE id=?", (snapshot_id,)
        ).fetchone()
    )


def list_initiative_performance(store: Any, *, initiative_id: str, limit: int = 50) -> list[dict[str, Any]]:
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")
    exists = store.connection.execute(
        "SELECT 1 FROM creator_initiatives WHERE id=?", (initiative_id,)
    ).fetchone()
    if exists is None:
        raise KeyError(initiative_id)
    rows = store.connection.execute(
        "SELECT * FROM initiative_performance_snapshots WHERE initiative_id=? ORDER BY captured_at DESC,id DESC LIMIT ?",
        (initiative_id, limit),
    ).fetchall()
    return [store._decode_performance_snapshot(row) for row in rows]


def aggregate_initiative_performance(store: Any, *, initiative_id: str) -> list[dict[str, Any]]:
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
    rows = store.connection.execute(
        """SELECT currency,COUNT(*) AS snapshots,
        SUM(views) AS views,SUM(likes) AS likes,SUM(comments) AS comments,
        SUM(saves) AS saves,SUM(shares) AS shares,SUM(cta_clicks) AS cta_clicks,
        SUM(qualified_leads) AS qualified_leads,SUM(orders) AS orders,
        SUM(reported_revenue_minor) AS reported_revenue_minor,
        SUM(settled_revenue_minor) AS settled_revenue_minor,
        SUM(production_cost_minor) AS production_cost_minor,
        AVG(three_second_retention_pct) AS avg_three_second_retention_pct,
        AVG(completion_rate_pct) AS avg_completion_rate_pct,
        AVG(avg_watch_seconds) AS avg_avg_watch_seconds
        FROM initiative_performance_snapshots WHERE initiative_id=? GROUP BY currency ORDER BY currency""",
        (initiative_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def analyze_initiative_performance(
    store: Any, *, initiative_id: str, min_sample_count: int = 3, min_views: int = 1000
) -> dict[str, Any]:
    """Return cautious per-platform cohorts using only each identified item's latest snapshot."""
    if not isinstance(initiative_id, str) or not re.fullmatch(r"[0-9a-f]{32}", initiative_id):
        raise ValueError("initiative_id must be a 32-character lowercase UUID hex string")
    if isinstance(min_sample_count, bool) or not isinstance(min_sample_count, int) or not 2 <= min_sample_count <= 100:
        raise ValueError("min_sample_count must be between 2 and 100")
    if isinstance(min_views, bool) or not isinstance(min_views, int) or not 0 <= min_views <= 2**63 - 1:
        raise ValueError("min_views must be a non-negative integer")
    if store.connection.execute("SELECT 1 FROM creator_initiatives WHERE id=?", (initiative_id,)).fetchone() is None:
        raise KeyError(initiative_id)

    rows = store.connection.execute(
        "SELECT * FROM initiative_performance_snapshots WHERE initiative_id=? ORDER BY captured_at,id",
        (initiative_id,),
    ).fetchall()
    latest: dict[tuple[Any, ...], dict[str, Any]] = {}
    unidentified = 0
    for row in rows:
        reference = row["source_reference"].strip()
        if not reference:
            unidentified += 1
            continue
        key = (row["platform"], row["source"], row["currency"], reference)
        previous = latest.get(key)
        if previous is None or (row["captured_at"], row["id"]) > (previous["captured_at"], previous["id"]):
            latest[key] = dict(row)

    cohorts: dict[tuple[Any, ...], dict[str, Any]] = {}
    count_fields = (
        "likes", "comments", "saves", "shares", "cta_clicks",
        "qualified_leads", "orders", "reported_revenue_minor",
        "settled_revenue_minor", "production_cost_minor",
    )
    for (platform, source, currency, _reference), snapshot in latest.items():
        key = (platform, source, currency)
        cohort = cohorts.setdefault(
            key,
            {
                "platform": platform,
                "source": source,
                "currency": currency,
                "sample_count": 0,
                "total_views": 0,
                **{field: 0 for field in count_fields},
                "_retention_sum": 0.0,
                "_retention_views": 0,
                "_completion_sum": 0.0,
                "_completion_views": 0,
                "_watch_sum": 0.0,
                "_watch_views": 0,
                "_items": [],
            },
        )
        cohort["sample_count"] += 1
        views = int(snapshot["views"] or 0)
        item_rates = {
            "engagement_per_view_pct": (
                100.0 * sum(int(snapshot[field] or 0) for field in ("likes", "comments", "saves", "shares")) / views
                if views
                else None
            ),
            "cta_clicks_per_view_pct": 100.0 * int(snapshot["cta_clicks"] or 0) / views if views else None,
            "qualified_leads_per_view_pct": 100.0 * int(snapshot["qualified_leads"] or 0) / views if views else None,
            "orders_per_view_pct": 100.0 * int(snapshot["orders"] or 0) / views if views else None,
            "three_second_retention_pct": snapshot["three_second_retention_pct"],
            "completion_rate_pct": snapshot["completion_rate_pct"],
            "avg_watch_seconds": snapshot["avg_watch_seconds"],
        }
        cohort["_items"].append(
            {
                "source_reference": _reference,
                "views": views,
                "rates": item_rates,
                "content_profile": json.loads(snapshot["content_profile_json"] or "{}"),
                "revenue_minor": {
                    "reported": int(snapshot["reported_revenue_minor"] or 0),
                    "settled": int(snapshot["settled_revenue_minor"] or 0),
                    "production_cost": int(snapshot["production_cost_minor"] or 0),
                },
            }
        )
        cohort["total_views"] += views
        for field in count_fields:
            cohort[field] += int(snapshot[field] or 0)
        if views:
            for field, total_key, weight_key in (
                ("three_second_retention_pct", "_retention_sum", "_retention_views"),
                ("completion_rate_pct", "_completion_sum", "_completion_views"),
                ("avg_watch_seconds", "_watch_sum", "_watch_views"),
            ):
                value = snapshot[field]
                if value is not None:
                    cohort[total_key] += float(value) * views
                    cohort[weight_key] += views

    results = []
    for cohort in cohorts.values():
        views = cohort["total_views"]
        enough_samples = cohort["sample_count"] >= min_sample_count
        enough_views = views >= min_views
        warnings = []
        if not enough_samples:
            warnings.append("insufficient_content_samples")
        if not enough_views:
            warnings.append("insufficient_views")
        if unidentified:
            warnings.append("unidentified_snapshots_excluded")
        rates = {
            "engagement_per_view_pct": (
                100.0 * sum(cohort[f] for f in ("likes", "comments", "saves", "shares")) / views if views else None
            ),
            "cta_clicks_per_view_pct": 100.0 * cohort["cta_clicks"] / views if views else None,
            "qualified_leads_per_view_pct": 100.0 * cohort["qualified_leads"] / views if views else None,
            "orders_per_view_pct": 100.0 * cohort["orders"] / views if views else None,
            "three_second_retention_pct": (
                cohort["_retention_sum"] / cohort["_retention_views"] if cohort["_retention_views"] else None
            ),
            "completion_rate_pct": (
                cohort["_completion_sum"] / cohort["_completion_views"] if cohort["_completion_views"] else None
            ),
            "avg_watch_seconds": cohort["_watch_sum"] / cohort["_watch_views"] if cohort["_watch_views"] else None,
        }
        ranked_metrics = {}
        for metric in (
            "three_second_retention_pct",
            "completion_rate_pct",
            "cta_clicks_per_view_pct",
            "orders_per_view_pct",
        ):
            eligible = [
                item for item in cohort["_items"] if item["views"] >= 100 and item["rates"][metric] is not None
            ]
            eligible.sort(key=lambda item: (float(item["rates"][metric]), item["source_reference"]))
            comparable = enough_samples and enough_views and len(eligible) >= 3
            ranked_metrics[metric] = {
                "status": "descriptive_comparison" if comparable else "insufficient_item_samples",
                "eligible_item_count": len(eligible),
                "top": (eligible[-3:][::-1] if len(eligible) >= 6 else ([eligible[-1]] if comparable else [])),
                "bottom": (eligible[:3] if len(eligible) >= 6 else ([eligible[0]] if comparable else [])),
            }
        results.append(
            {
                "platform": cohort["platform"],
                "source": cohort["source"],
                "currency": cohort["currency"],
                "sample_count": cohort["sample_count"],
                "min_sample_count": min_sample_count,
                "total_views": views,
                "min_views": min_views,
                "status": "ready_for_review" if enough_samples and enough_views else "insufficient_sample",
                "rates": rates,
                "item_comparisons": ranked_metrics,
                "item_comparison_min_views": 100,
                "comparison_note": "Metric-specific descriptive ranking only; not an overall success score or causal evidence.",
                "counts": {field: cohort[field] for field in count_fields[:7]},
                "revenue_minor": {
                    "reported": cohort["reported_revenue_minor"],
                    "settled": cohort["settled_revenue_minor"],
                    "production_cost": cohort["production_cost_minor"],
                },
                "warnings": warnings,
                "interpretation": "descriptive_observation_not_causal_evidence",
            }
        )
    results.sort(key=lambda item: (item["platform"], item["source"], item["currency"]))
    return {
        "initiative_id": initiative_id,
        "status": "ready" if results else "insufficient_data",
        "cohorts": results,
        "unidentified_snapshots_excluded": unidentified,
        "deduplication": "latest_snapshot_per_platform_source_currency_source_reference",
    }
