"""Append-only video-to-commerce attribution ledger & human-gated publish draft approval.

Reuses existing BusinessOpportunityStore, LeadStore, and RevenueLedger without creating a duplicate
SQLite database. Strictly separates estimated, confirmed, settled, refunded, and unverified revenue
and never fabricates orders, users, or live platform publishing.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APPROVE_PUBLISH_DRAFT_TOKEN = "APPROVE-VIDEO-PUBLISH-DRAFT"
VALID_REVENUE_STATES = frozenset({"estimated", "confirmed", "settled", "refunded", "unverified"})
VALID_DATA_ORIGINS = frozenset({"production", "sandbox", "test", "sample", "unverified"})
_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,80}$")
_HUMAN_RE = re.compile(r"^(user|human):[\w.@-]{1,64}$")


def _ledger_path(workspace_root: str | Path) -> Path:
    return Path(workspace_root).resolve() / "data" / "commerce" / "video_attribution.jsonl"


def _append_event(workspace_root: str | Path, event: dict[str, Any]) -> dict[str, Any]:
    path = _ledger_path(workspace_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    return event


def _read_events(workspace_root: str | Path) -> list[dict[str, Any]]:
    path = _ledger_path(workspace_root)
    if not path.is_file():
        return []
    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if isinstance(obj, dict):
            events.append(obj)
    return events


def register_video_commercial_record(
    workspace_root: str | Path,
    *,
    video_plan_id: str,
    video_version: int = 0,
    platform: str = "bilibili",
    landing_page_slug: str = "",
    campaign_id: str = "",
    cost_minor: int = 0,
    currency: str = "USD",
    data_origin: str = "production",
) -> dict[str, Any]:
    """Register a video version in the commercialization pipeline (always draft_only by default)."""
    if not _ID_RE.fullmatch(video_plan_id):
        raise ValueError("invalid video_plan_id")
    if isinstance(video_version, bool) or not isinstance(video_version, int) or video_version < 0:
        raise ValueError("video_version must be a non-negative integer")
    if isinstance(cost_minor, bool) or not isinstance(cost_minor, int) or cost_minor < 0:
        raise ValueError("cost_minor must be a non-negative integer")
    cur = currency.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", cur):
        raise ValueError("currency must be a 3-letter ISO code")
    origin = data_origin.strip().lower()
    if origin not in VALID_DATA_ORIGINS:
        raise ValueError(f"data_origin must be one of {sorted(VALID_DATA_ORIGINS)}")

    record_id = f"cattr-{uuid.uuid4().hex[:12]}"
    event = {
        "event_type": "video_registered",
        "record_id": record_id,
        "video_plan_id": video_plan_id,
        "video_version": video_version,
        "platform": platform.strip() or "bilibili",
        "publish_status": "draft_only",
        "can_publish": False,
        "approved_by": None,
        "landing_page_slug": landing_page_slug.strip()[:120],
        "campaign_id": campaign_id.strip()[:80] or f"cmp-{video_plan_id[:12]}",
        "cost_minor": cost_minor,
        "currency": cur,
        "data_origin": origin,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return _append_event(workspace_root, event)


def approve_video_publish_draft(
    workspace_root: str | Path,
    *,
    record_id: str,
    approved_by: str,
    confirmation: str,
) -> dict[str, Any]:
    """Human-gated approval for manual publishing preparation; never triggers automated live publish."""
    if not _ID_RE.fullmatch(record_id):
        raise ValueError("invalid record_id")
    if not _HUMAN_RE.fullmatch(approved_by.strip()):
        raise PermissionError("publish draft approval requires a human identity (user: or human:)")
    if confirmation != APPROVE_PUBLISH_DRAFT_TOKEN:
        raise ValueError(f"explicit {APPROVE_PUBLISH_DRAFT_TOKEN} confirmation required")

    events = _read_events(workspace_root)
    if not any(e.get("event_type") == "video_registered" and e.get("record_id") == record_id for e in events):
        raise KeyError(f"commercial record not found: {record_id}")

    return _append_event(workspace_root, {
        "event_type": "publish_draft_approved",
        "record_id": record_id,
        "publish_status": "approved_for_manual_publish",
        "can_publish": False,
        "approved_by": approved_by.strip(),
        "approved_at": datetime.now(timezone.utc).isoformat(),
    })


def record_commercial_event(
    workspace_root: str | Path,
    *,
    record_id: str,
    lead_id: str | None = None,
    conversion_event: str | None = None,
    revenue_state: str | None = None,
    amount_minor: int = 0,
    currency: str = "USD",
    ledger_entry_id: str | None = None,
    idempotency_key: str | None = None,
    note: str = "",
) -> dict[str, Any]:
    """Attach a lead, conversion, or revenue/refund state to a registered video attribution record."""
    if not _ID_RE.fullmatch(record_id):
        raise ValueError("invalid record_id")
    if revenue_state is not None:
        if revenue_state not in VALID_REVENUE_STATES:
            raise ValueError(f"revenue_state must be one of {sorted(VALID_REVENUE_STATES)}")
        if revenue_state == "settled" and not (ledger_entry_id and str(ledger_entry_id).strip()):
            raise ValueError("settled revenue must reference a verified RevenueLedger entry_id")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor < 0:
        raise ValueError("amount_minor must be a non-negative integer")

    events = _read_events(workspace_root)
    if not any(e.get("event_type") == "video_registered" and e.get("record_id") == record_id for e in events):
        raise KeyError(f"commercial record not found: {record_id}")

    idem = idempotency_key.strip()[:120] if idempotency_key else None
    if idem:
        existing = next(
            (e for e in events if e.get("event_type") == "commercial_signal" and e.get("idempotency_key") == idem),
            None,
        )
        if existing is not None:
            return {**existing, "deduplicated": True}

    return _append_event(workspace_root, {
        "event_type": "commercial_signal",
        "record_id": record_id,
        "lead_id": lead_id.strip()[:80] if lead_id else None,
        "conversion_event": conversion_event.strip()[:80] if conversion_event else None,
        "revenue_state": revenue_state,
        "amount_minor": amount_minor,
        "currency": currency.strip().upper(),
        "ledger_entry_id": ledger_entry_id.strip()[:120] if ledger_entry_id else None,
        "idempotency_key": idem,
        "note": note.strip()[:300],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    })


def read_commercial_attribution_summary(
    workspace_root: str | Path,
    *,
    video_plan_id: str | None = None,
    platform: str | None = None,
    campaign_id: str | None = None,
    data_origin: str | None = None,
) -> dict[str, Any]:
    """Aggregate video-to-commerce attribution records with strict revenue-state & data-origin separation."""
    events = _read_events(workspace_root)
    records: dict[str, dict[str, Any]] = {}
    seen_settled_ledger_ids: set[str] = set()

    for ev in events:
        etype = ev.get("event_type")
        rid = str(ev.get("record_id") or "")
        if etype == "video_registered" and rid:
            records[rid] = {
                "record_id": rid,
                "video_plan_id": ev.get("video_plan_id"),
                "video_version": ev.get("video_version", 0),
                "platform": ev.get("platform"),
                "publish_status": ev.get("publish_status", "draft_only"),
                "can_publish": False,
                "approved_by": None,
                "landing_page_slug": ev.get("landing_page_slug", ""),
                "campaign_id": ev.get("campaign_id", ""),
                "cost_minor": int(ev.get("cost_minor") or 0),
                "currency": ev.get("currency", "USD"),
                "data_origin": ev.get("data_origin", "production"),
                "created_at": ev.get("created_at"),
                "lead_ids": [],
                "conversion_events": [],
                "revenue_by_state_minor": {st: 0 for st in sorted(VALID_REVENUE_STATES)},
                "ledger_entry_ids": [],
            }
        elif etype == "publish_draft_approved" and rid in records:
            records[rid]["publish_status"] = ev.get("publish_status", "approved_for_manual_publish")
            records[rid]["approved_by"] = ev.get("approved_by")
        elif etype == "commercial_signal" and rid in records:
            rec = records[rid]
            if ev.get("lead_id") and ev["lead_id"] not in rec["lead_ids"]:
                rec["lead_ids"].append(ev["lead_id"])
            if ev.get("conversion_event"):
                rec["conversion_events"].append(ev["conversion_event"])
            rstate = ev.get("revenue_state")
            amt = int(ev.get("amount_minor") or 0)
            leid = ev.get("ledger_entry_id")
            if rstate == "settled" and leid:
                if leid in seen_settled_ledger_ids:
                    continue  # prevent duplicate settled webhook double-counting
                seen_settled_ledger_ids.add(leid)
            if rstate in rec["revenue_by_state_minor"]:
                rec["revenue_by_state_minor"][rstate] += amt
            if leid and leid not in rec["ledger_entry_ids"]:
                rec["ledger_entry_ids"].append(leid)

    filtered = list(records.values())
    if video_plan_id:
        filtered = [r for r in filtered if r.get("video_plan_id") == video_plan_id]
    if platform:
        filtered = [r for r in filtered if r.get("platform") == platform]
    if campaign_id:
        filtered = [r for r in filtered if r.get("campaign_id") == campaign_id]
    if data_origin:
        filtered = [r for r in filtered if r.get("data_origin") == data_origin]

    totals_by_state = {st: 0 for st in sorted(VALID_REVENUE_STATES)}
    origin_counts: dict[str, int] = {}
    total_cost_minor = 0
    for r in filtered:
        total_cost_minor += int(r["cost_minor"])
        orig = str(r.get("data_origin") or "production")
        origin_counts[orig] = origin_counts.get(orig, 0) + 1
        for st in totals_by_state:
            totals_by_state[st] += int(r["revenue_by_state_minor"][st])

    settled_minor = totals_by_state["settled"]
    refunded_minor = totals_by_state["refunded"]
    settled_net = max(0, settled_minor - refunded_minor)
    roi_basis = (
        round((settled_net - total_cost_minor) / total_cost_minor, 4)
        if total_cost_minor > 0
        else None
    )
    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "attributed_video_count": len(filtered),
        "draft_only_count": sum(1 for r in filtered if r["publish_status"] == "draft_only"),
        "approved_for_manual_publish_count": sum(
            1 for r in filtered if r["publish_status"] == "approved_for_manual_publish"
        ),
        "attributed_leads_count": sum(len(r["lead_ids"]) for r in filtered),
        "attributed_conversions_count": sum(len(r["conversion_events"]) for r in filtered),
        "minor_unit_factor": 100,
        "total_cost_minor": total_cost_minor,
        "total_cost_major": round(total_cost_minor / 100.0, 2),
        "revenue_by_state_minor": totals_by_state,
        "settled_major": round(settled_minor / 100.0, 2),
        "refunded_major": round(refunded_minor / 100.0, 2),
        "settled_net_minor": settled_net,
        "settled_net_major": round(settled_net / 100.0, 2),
        "roi_formula": "(settled_net_minor - total_cost_minor) / total_cost_minor",
        "settled_roi_ratio": roi_basis,
        "data_origin_breakdown": origin_counts,
        "honesty_boundary": "estimated_and_unverified_never_counted_as_settled_revenue",
        "records": filtered,
    }


def reconcile_attribution_with_ledger(
    workspace_root: str | Path,
    *,
    currency: str = "USD",
) -> dict[str, Any]:
    """Cross-check settled video attribution records against the authoritative RevenueLedger SQLite."""
    import sqlite3

    ws = Path(workspace_root).resolve()
    summary = read_commercial_attribution_summary(ws)
    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    ledger_ids: set[str] = set()
    if ledger_db.is_file():
        con = sqlite3.connect(f"file:{ledger_db.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                q_tbl = '"' + str(tbl).replace('"', '""') + '"'
                cols = {r[1] for r in con.execute(f"PRAGMA table_info({q_tbl})").fetchall()}
                present_cols = [col for col in ("external_id", "event_id", "id") if col in cols]
                if not present_cols:
                    continue
                col_expr = ", ".join(f'"{c}"' for c in present_cols)
                where_expr = " OR ".join(f'"{c}" IS NOT NULL' for c in present_cols)
                for row in con.execute(f"SELECT {col_expr} FROM {q_tbl} WHERE {where_expr}").fetchall():
                    for val in row:
                        if val:
                            ledger_ids.add(str(val))
        finally:
            con.close()

    discrepancies: list[dict[str, Any]] = []
    verified_settled_ids: list[str] = []
    for rec in summary["records"]:
        if rec["revenue_by_state_minor"]["refunded"] > rec["revenue_by_state_minor"]["settled"]:
            discrepancies.append({
                "code": "refund_exceeds_settled",
                "record_id": rec["record_id"],
                "settled_minor": rec["revenue_by_state_minor"]["settled"],
                "refunded_minor": rec["revenue_by_state_minor"]["refunded"],
            })
        for leid in rec["ledger_entry_ids"]:
            if leid in ledger_ids:
                verified_settled_ids.append(leid)
            else:
                discrepancies.append({
                    "code": "ledger_entry_missing_in_revenue_ledger",
                    "record_id": rec["record_id"],
                    "ledger_entry_id": leid,
                })

    return {
        "reconciled_at": datetime.now(timezone.utc).isoformat(),
        "currency": currency.upper(),
        "ledger_db_present": ledger_db.is_file(),
        "verified_settled_ledger_ids": verified_settled_ids,
        "reconciliation_ok": len(discrepancies) == 0,
        "reconciliation_discrepancies": discrepancies,
    }
