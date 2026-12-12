"""Phase 1 Dual-Universe Convergence Bridge: Creative Studio <-> MuseCommander & RevenueLedger.

Unifies the ``creative_*`` studio subsystem with Muse's single control plane:
  - All mutating Creative Studio bridge actions run strictly inside a live
    ``MuseCommander`` ticket via ``commander_routes.submit_and_wait``
    (``HANDLER_CREATIVE_STUDIO = "route.creative_studio_action"``), failing closed
    with ``BypassCommanderError`` on any direct bypass.
  - All Creative Studio attention signals (views, likes), sponsor pipeline
    statements (``READY_FOR_INVOICE`` / ``PENDING_PROOF``), and direct project
    costs sync idempotently into Muse's canonical append-only hash-chained
    ``RevenueLedger`` without ever inflating ``settled_revenue`` (unverified
    sponsor statements stay ``pending_order`` signals; ``settled_revenue`` only
    moves via ``verify_provider_statement`` with a human-confirmed SHA-256).
  - Exposes unified read/write HTTP handlers for ``/api/v1/studio/workbench/*``
    directly on ``status_api.py`` (single Bearer-authenticated loopback API) and
    a unified CLI subcommand ``muse studio-bridge``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import parse_qs

from muse.commander_routes import HANDLER_CREATIVE_STUDIO, submit_and_wait
from muse.error_journal import record_suppressed_error
from muse.revenue_ledger import LedgerError, RevenueLedger, verify_provider_statement

MAX_BODY = 256 * 1024
BRIDGE_SCHEMA_VERSION = "muse_creative_commander_bridge_v1"

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9._:@/-]+")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_COMPUTE_COST_CATEGORIES = frozenset({"software_cloud", "equipment_power"})

POST_ACTION_MAP: dict[str, str] = {
    "/api/v1/studio/workbench/sync-ledger": "sync_ledger",
    "/api/v1/studio/workbench/reconcile-settlement": "reconcile_settlement",
    "/api/v1/studio/workbench/feedback": "record_feedback",
    "/api/v1/studio/workbench/costs": "record_cost",
    "/api/v1/studio/workbench/generate": "generate_pack",
    "/api/v1/studio/workbench/audit": "audit_deliveries",
}


def _safe_ledger_ident(raw: str, prefix: str) -> str:
    cleaned = _SAFE_ID_RE.sub("-", str(raw or "").strip()).strip("-")
    if not cleaned:
        cleaned = hashlib.sha256(str(raw).encode("utf-8")).hexdigest()[:16]
    candidate = f"{prefix}:{cleaned}"
    if len(candidate) > 158:
        digest = hashlib.sha256(candidate.encode("utf-8")).hexdigest()[:16]
        candidate = f"{prefix}:{cleaned[:120]}:{digest}"
    return candidate


def _resolve_workspace_paths(
    workspace_root: str | Path,
    *,
    artifacts_root: str | Path | None = None,
    ledger_db: str | Path | None = None,
) -> tuple[Path, Path, Path]:
    ws = Path(workspace_root).resolve()
    arts = (ws / "artifacts").resolve() if artifacts_root is None else Path(artifacts_root).resolve()
    if not arts.is_relative_to(ws):
        raise ValueError("artifacts_root must stay inside workspace_root")
    db = (ws / "data" / "commerce" / "revenue-ledger.sqlite3").resolve() if ledger_db is None else Path(ledger_db).resolve()
    if not db.is_relative_to(ws):
        raise ValueError("ledger_db must stay inside workspace_root")
    return ws, arts, db


def _resolve_jailed_file(workspace_root: Path, rel_or_abs: str | Path) -> Path:
    raw = str(rel_or_abs or "").strip()
    if not raw:
        raise ValueError("file path is required")
    p = Path(raw)
    if not p.is_absolute():
        p = workspace_root / p
    if p.is_symlink():
        raise ValueError("symlinks are not permitted")
    resolved = p.resolve()
    if not resolved.is_relative_to(workspace_root.resolve()):
        raise ValueError("path escapes workspace_root")
    return resolved


def _read_canonical_ledger_summary(ledger_db: Path, *, currencies: Sequence[str] = ("USD",)) -> dict[str, Any]:
    ordered = []
    for cur in ("USD", *currencies):
        code = str(cur or "").strip().upper()
        if _CURRENCY_RE.fullmatch(code) and code not in ordered:
            ordered.append(code)
    if not ledger_db.is_file():
        empty_by_cur = {}
        for code in ordered:
            empty_by_cur[code] = {
                "currency": code,
                "settled_revenue_minor": 0,
                "net_contribution_minor": 0,
                "settled_revenue_display": "US$0.00" if code == "USD" else f"{code} 0.00",
                "net_contribution_display": "US$0.00" if code == "USD" else f"{code} 0.00",
                "verified_settlements": 0,
                "signals_not_revenue": {
                    "cart_checkout": 0,
                    "inquiry": 0,
                    "lead": 0,
                    "like": 0,
                    "pending_order": 0,
                    "view": 0,
                },
                "chain_intact": True,
                "status_label": "NO_SETTLED_REVENUE_YET",
            }
        return {
            "ledger_exists": False,
            "ledger_db": str(ledger_db),
            "primary_usd": empty_by_cur["USD"],
            "by_currency": empty_by_cur,
        }
    with RevenueLedger(ledger_db) as ledger:
        by_cur = {code: ledger.summary(code) for code in ordered}
    return {
        "ledger_exists": True,
        "ledger_db": str(ledger_db),
        "primary_usd": by_cur["USD"],
        "by_currency": by_cur,
    }


def sync_creative_to_revenue_ledger_core(
    workspace_root: str | Path,
    *,
    artifacts_root: str | Path | None = None,
    ledger_db: str | Path | None = None,
) -> dict[str, Any]:
    """Idempotently sync creative_* signals, sponsor pipeline, and project costs into RevenueLedger.

    Accounting invariant:
      - Views/likes and sponsor statements (``READY_FOR_INVOICE`` / ``PENDING_PROOF``)
        are recorded strictly as non-revenue signals (``view``, ``like``, ``pending_order``).
      - Direct project costs are recorded as ``compute_cost`` or ``tool_cost`` in integer minor units.
      - ``settled_revenue`` NEVER increases here (requires verified receipt via ``reconcile_settlement``).
    """
    from muse.creative_performance_loop import load_performance_ledger
    from muse.creative_project_pnl import list_project_costs
    from muse.creative_revenue_ledger import build_studio_revenue_ledger

    _, arts, db = _resolve_workspace_paths(
        workspace_root, artifacts_root=artifacts_root, ledger_db=ledger_db
    )
    studio_rev = build_studio_revenue_ledger(arts) if arts.is_dir() else {"statements": [], "summary": {}}
    perf_ledger = load_performance_ledger(arts / "studio_memory" / "performance_ledger.json")
    costs = list_project_costs(arts) if arts.is_dir() else []

    counts = {
        "signals_added": 0,
        "signals_duplicate": 0,
        "costs_added": 0,
        "costs_duplicate": 0,
        "skipped": 0,
    }
    seen_currencies: set[str] = {"USD"}

    with RevenueLedger(db) as ledger:
        for st in studio_rev.get("statements") or []:
            if not isinstance(st, dict):
                counts["skipped"] += 1
                continue
            stmt_id = str(st.get("statement_id") or "").strip()
            if not stmt_id:
                counts["skipped"] += 1
                continue
            status = str(st.get("settlement_status") or "").strip().upper()
            cur = str(st.get("currency") or "").strip().upper()
            if _CURRENCY_RE.fullmatch(cur):
                seen_currencies.add(cur)
            prod_ref = str(st.get("campaign_code") or st.get("sponsor_name") or stmt_id)[:180]
            if status in {"READY_FOR_INVOICE", "PENDING_PROOF"}:
                row = ledger.record_signal(
                    "pending_order",
                    source="creative_studio",
                    external_id=_safe_ledger_ident(stmt_id, "studio:stmt"),
                    quantity=1,
                    product_ref=prod_ref,
                )
                counts["signals_duplicate" if row.get("duplicate") else "signals_added"] += 1
            views = int(st.get("verified_views") or 0)
            if views > 0:
                row = ledger.record_signal(
                    "view",
                    source="creative_studio",
                    external_id=_safe_ledger_ident(stmt_id, "studio:stmt-views"),
                    quantity=views,
                    product_ref=prod_ref,
                )
                counts["signals_duplicate" if row.get("duplicate") else "signals_added"] += 1

        for entry in perf_ledger.get("entries") or []:
            if not isinstance(entry, dict):
                counts["skipped"] += 1
                continue
            fingerprint = hashlib.sha256(
                json.dumps(
                    {
                        "recorded_at": entry.get("recorded_at"),
                        "topic": entry.get("topic"),
                        "platform": entry.get("platform"),
                        "rel_dir": entry.get("rel_dir"),
                        "views": int(entry.get("views") or 0),
                        "likes": int(entry.get("likes") or 0),
                    },
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode("utf-8")
            ).hexdigest()[:16]
            prod_ref = str(entry.get("rel_dir") or entry.get("topic") or "studio")[:180]
            views = int(entry.get("views") or 0)
            if views > 0:
                row = ledger.record_signal(
                    "view",
                    source="creative_studio",
                    external_id=f"studio:perf-view:{fingerprint}",
                    quantity=views,
                    product_ref=prod_ref,
                )
                counts["signals_duplicate" if row.get("duplicate") else "signals_added"] += 1
            likes = int(entry.get("likes") or 0)
            if likes > 0:
                row = ledger.record_signal(
                    "like",
                    source="creative_studio",
                    external_id=f"studio:perf-like:{fingerprint}",
                    quantity=likes,
                    product_ref=prod_ref,
                )
                counts["signals_duplicate" if row.get("duplicate") else "signals_added"] += 1

        for item in costs:
            if not isinstance(item, dict):
                counts["skipped"] += 1
                continue
            cost_id = str(item.get("cost_id") or "").strip()
            cur = str(item.get("currency") or "").strip().upper()
            try:
                amount_minor = int(round(float(item.get("amount") or 0.0) * 100))
            except (TypeError, ValueError):
                counts["skipped"] += 1
                continue
            if not cost_id or amount_minor <= 0 or not _CURRENCY_RE.fullmatch(cur):
                counts["skipped"] += 1
                continue
            seen_currencies.add(cur)
            category = str(item.get("category") or "other").strip().lower()
            kind = "compute_cost" if category in _COMPUTE_COST_CATEGORIES else "tool_cost"
            row = ledger.record_money(
                kind,
                amount_minor=amount_minor,
                currency=cur,
                source="creative_studio",
                external_id=_safe_ledger_ident(cost_id, "studio:cost"),
                product_ref=str(item.get("ref_code") or "")[:180],
                note=f"[{category}] {str(item.get('note') or '')}".strip()[:400],
            )
            counts["costs_duplicate" if row.get("duplicate") else "costs_added"] += 1

        chain_intact = ledger.verify_chain()
        by_cur = {c: ledger.summary(c) for c in sorted(seen_currencies)}

    return {
        "schema": BRIDGE_SCHEMA_VERSION,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(arts),
        "ledger_db": str(db),
        "counts": counts,
        "chain_intact": chain_intact,
        "settled_revenue_source": "verified_receipt_only",
        "canonical_ledger": by_cur,
    }


def dispatch_creative_studio_action(
    workspace_root: str | Path,
    action: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Execute one Creative Studio bridge action (called exclusively from commander_routes)."""
    ws, arts, db = _resolve_workspace_paths(
        workspace_root,
        artifacts_root=payload.get("artifacts_root"),
        ledger_db=payload.get("ledger_db"),
    )

    if action == "sync_ledger":
        return sync_creative_to_revenue_ledger_core(ws, artifacts_root=arts, ledger_db=db)

    if action == "reconcile_settlement":
        stmt_path = _resolve_jailed_file(ws, payload.get("statement_path") or "")
        expected_sha = str(payload.get("expected_sha256") or "").strip().lower()
        if not _SHA256_RE.fullmatch(expected_sha):
            raise ValueError("expected_sha256 must be a 64-character hex string")
        provider = str(payload.get("provider") or "").strip()
        external_id = str(payload.get("external_id") or "").strip()
        currency = str(payload.get("currency") or "USD").strip().upper()
        amount_minor = payload.get("amount_minor")
        if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
            raise ValueError("amount_minor must be a positive integer")
        receipt = verify_provider_statement(
            stmt_path,
            expected_sha256=expected_sha,
            provider=provider,
            external_id=external_id,
        )
        with RevenueLedger(db) as ledger:
            entry = ledger.record_money(
                "settlement",
                amount_minor=amount_minor,
                currency=currency,
                source=provider,
                external_id=external_id,
                receipt=receipt,
                product_ref=str(payload.get("product_ref") or "")[:200],
                note=str(payload.get("note") or "")[:500],
            )
            summary = ledger.summary(currency)
        return {
            "schema": BRIDGE_SCHEMA_VERSION,
            "entry": entry,
            "canonical_ledger_summary": summary,
        }

    if action == "record_feedback":
        from muse.creative_performance_loop import record_publish_metrics

        topic = str(payload.get("topic") or "").strip()
        platform = str(payload.get("platform") or "").strip()
        if not topic or not platform:
            raise ValueError("topic and platform are required")
        views = int(payload.get("views") or 0)
        likes = int(payload.get("likes") or 0)
        if views < 0 or likes < 0:
            raise ValueError("views and likes must be non-negative")
        ledger_file = arts / "studio_memory" / "performance_ledger.json"
        rec = record_publish_metrics(
            topic=topic,
            platform=platform,
            views=views,
            likes=likes,
            saves=int(payload.get("saves") or 0),
            comments=int(payload.get("comments") or 0),
            avg_watch_pct=float(payload.get("avg_watch_pct") or 0.0),
            style=str(payload.get("style") or "editorial"),
            language=str(payload.get("language") or "zh-HK"),
            cover_variant=str(payload.get("cover_variant") or "A"),
            persona=payload.get("persona"),
            title_used=payload.get("title_used"),
            rel_dir=payload.get("rel_dir"),
            ledger_path=ledger_file,
        )
        sync_res = sync_creative_to_revenue_ledger_core(ws, artifacts_root=arts, ledger_db=db)
        return {
            "schema": BRIDGE_SCHEMA_VERSION,
            "feedback": rec,
            "ledger_sync": sync_res["counts"],
            "chain_intact": sync_res["chain_intact"],
        }

    if action == "record_cost":
        from muse.creative_project_pnl import record_project_cost

        entry = record_project_cost(
            arts,
            ref_code=str(payload.get("ref_code") or "").strip(),
            category=str(payload.get("category") or "").strip(),
            amount=float(payload.get("amount") or 0.0),
            currency=str(payload.get("currency") or "CNY").strip().upper(),
            incurred_on=payload.get("incurred_on"),
            note=str(payload.get("note") or ""),
            cost_id=payload.get("cost_id"),
        )
        sync_res = sync_creative_to_revenue_ledger_core(ws, artifacts_root=arts, ledger_db=db)
        return {
            "schema": BRIDGE_SCHEMA_VERSION,
            "cost_entry": entry,
            "ledger_sync": sync_res["counts"],
            "chain_intact": sync_res["chain_intact"],
        }

    if action == "generate_pack":
        from muse.cantonese_copy_director import (
            compose_autonomous_creative_pack,
            write_creative_pack_artifacts,
        )
        from muse.creative_cover_studio import (
            apply_persona_post_audit,
            generate_dual_aspect_covers,
            resolve_persona_profile,
            write_delivery_handoff_readme,
        )
        from muse.creative_publish_studio import build_publish_kit
        from muse.creative_studio_workbench import _safe_slug

        topic = str(payload.get("topic") or "").strip()
        if not topic or len(topic) > 160:
            raise ValueError("topic must contain 1-160 characters")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        run_dir = (arts / "studio_runs" / f"{stamp}_{_safe_slug(topic)}_{uuid.uuid4().hex[:6]}").resolve()
        if not run_dir.is_relative_to(arts):
            raise ValueError("run_dir escapes artifacts_root")
        persona = resolve_persona_profile(str(payload["persona"])) if payload.get("persona") else None
        lang = str(payload.get("language") or (persona or {}).get("language") or "zh-HK")
        style = str(payload.get("style") or "editorial")
        theme = str(payload.get("cover_theme") or (persona or {}).get("theme") or "obsidian_gold")
        kps = [str(x).strip() for x in (payload.get("key_points") or []) if str(x).strip()]
        llm_ep = str(payload.get("llm_endpoint") or "none").strip()

        pack = compose_autonomous_creative_pack(
            topic,
            audience=str((persona or {}).get("audience") or "創作者同埋自媒體人"),
            style=style,
            language=lang,
            key_points=kps,
            brand_tag=str((persona or {}).get("brand_tag") or "MUSE STUDIO"),
            llm_endpoint=llm_ep,
        )
        pack = apply_persona_post_audit(pack, persona)
        arts_out = write_creative_pack_artifacts(pack, run_dir)
        covers = None
        if bool(payload.get("generate_covers", True)):
            covers = generate_dual_aspect_covers(
                title=str(pack.get("title_card") or topic),
                output_dir=run_dir,
                brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                subtitle=str(pack.get("outro_card") or ""),
                badge=(persona or {}).get("badge") or "實戰拆解",
                accent_hex=(persona or {}).get("accent_hex"),
                theme=theme,
                generate_ab_sheet=bool(payload.get("cover_ab", False)),
            )
            write_delivery_handoff_readme(output_dir=run_dir, creative_pack=pack, covers=covers)
        pub = build_publish_kit(run_dir)
        return {
            "schema": BRIDGE_SCHEMA_VERSION,
            "rel_dir": run_dir.relative_to(arts).as_posix(),
            "creative_pack": pack,
            "artifacts": arts_out,
            "covers": covers,
            "publish_kit": pub,
        }

    if action == "audit_deliveries":
        from muse.creative_studio_audit_all import audit_all_deliveries

        return audit_all_deliveries(
            arts,
            glossary_path=arts / "studio_memory" / "brand_glossary.json",
            output_dir=arts / "studio_audit_all",
        )

    raise ValueError(f"unsupported creative studio bridge action: {action}")


def build_convergence_snapshot(
    workspace_root: str | Path,
    *,
    currency: str = "USD",
    artifacts_root: str | Path | None = None,
    ledger_db: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only unified snapshot joining Creative Studio artifacts with canonical RevenueLedger."""
    from muse.creative_performance_loop import load_performance_ledger, summarize_creative_insights
    from muse.creative_project_pnl import build_project_pnl
    from muse.creative_receivables_ledger import build_receivables_ledger
    from muse.creative_revenue_ledger import build_studio_revenue_ledger
    from muse.creative_studio_cockpit import build_studio_cockpit
    from muse.creative_studio_workbench import list_studio_runs

    ws, arts, db = _resolve_workspace_paths(
        workspace_root, artifacts_root=artifacts_root, ledger_db=ledger_db
    )
    runs = list_studio_runs(arts) if arts.is_dir() else []
    studio_rev = build_studio_revenue_ledger(arts) if arts.is_dir() else {"summary": {}, "by_currency": {}}
    receivables = build_receivables_ledger(arts) if arts.is_dir() else {"summary": {}, "by_currency": {}}
    pnl = build_project_pnl(arts) if arts.is_dir() else {"summary": {}, "by_currency": {}}
    cockpit = build_studio_cockpit(arts) if arts.is_dir() else {"summary": {}}
    perf = summarize_creative_insights(load_performance_ledger(arts / "studio_memory" / "performance_ledger.json"))

    currencies = list(studio_rev.get("summary", {}).get("currencies") or [])
    if currency and currency.upper() not in currencies:
        currencies.append(currency.upper())
    canonical_ledger = _read_canonical_ledger_summary(db, currencies=currencies)

    return {
        "schema": BRIDGE_SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": {
            "control_plane": "MuseCommander",
            "handler": HANDLER_CREATIVE_STUDIO,
            "canonical_api_prefix": "/api/v1/studio/workbench/",
            "settled_revenue_source": "verified_receipt_only",
        },
        "workspace_root": str(ws),
        "artifacts_root": str(arts),
        "runs_count": len(runs),
        "recent_runs": runs[:10],
        "studio_cockpit_summary": cockpit.get("summary") or {},
        "studio_sponsor_pipeline": {
            "summary": studio_rev.get("summary") or {},
            "by_currency": studio_rev.get("by_currency") or {},
            "is_settled_revenue": False,
        },
        "studio_receivables_summary": receivables.get("summary") or {},
        "studio_pnl_summary": pnl.get("summary") or {},
        "feedback_total_records": int(perf.get("total_records") or 0),
        "canonical_revenue_ledger": canonical_ledger,
    }


def handle_creative_workbench_bridge(
    method: str,
    path: str,
    query: str,
    raw_body: bytes,
    workspace_root: str | Path,
) -> tuple[int, dict[str, Any]]:
    """Unified GET/POST HTTP facade under ``/api/v1/studio/workbench/*`` for ``status_api.py``."""
    qs = parse_qs(query or "")
    currency = (qs.get("currency", ["USD"])[0] or "USD").strip().upper()
    if not _CURRENCY_RE.fullmatch(currency):
        return 400, {"error": "currency must be a 3-letter ISO-4217 code"}
    ws = Path(workspace_root).resolve()
    arts = ws / "artifacts"
    db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"

    if method == "GET":
        try:
            if path == "/api/v1/studio/workbench/snapshot":
                return 200, {"api_version": 1, "ok": True, "snapshot": build_convergence_snapshot(ws, currency=currency)}
            if path == "/api/v1/studio/workbench/runs":
                from muse.creative_studio_workbench import list_studio_runs

                limit = int(qs.get("limit", ["30"])[0])
                if not 1 <= limit <= 200:
                    return 400, {"error": "limit must be between 1 and 200"}
                runs = list_studio_runs(arts, limit=limit) if arts.is_dir() else []
                return 200, {"api_version": 1, "ok": True, "count": len(runs), "runs": runs}
            if path == "/api/v1/studio/workbench/cockpit":
                from muse.creative_studio_cockpit import build_studio_cockpit

                return 200, {"api_version": 1, "ok": True, "cockpit": build_studio_cockpit(arts)}
            if path == "/api/v1/studio/workbench/revenue":
                from muse.creative_revenue_ledger import build_studio_revenue_ledger

                studio_rev = build_studio_revenue_ledger(arts) if arts.is_dir() else {"summary": {}, "statements": []}
                cur_list = list(studio_rev.get("summary", {}).get("currencies") or []) + [currency]
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "studio_sponsor_ledger": studio_rev,
                    "canonical_revenue_ledger": _read_canonical_ledger_summary(db, currencies=cur_list),
                }
            if path == "/api/v1/studio/workbench/pnl":
                from muse.creative_project_pnl import build_project_pnl

                return 200, {"api_version": 1, "ok": True, "pnl": build_project_pnl(arts)}
            if path == "/api/v1/studio/workbench/receivables":
                from muse.creative_receivables_ledger import build_receivables_ledger

                return 200, {"api_version": 1, "ok": True, "receivables": build_receivables_ledger(arts)}
            if path == "/api/v1/studio/workbench/calendar":
                from muse.creative_release_calendar import build_studio_release_calendar

                return 200, {"api_version": 1, "ok": True, "calendar": build_studio_release_calendar(arts)}
            if path == "/api/v1/studio/workbench/feedback":
                from muse.creative_performance_loop import load_performance_ledger, summarize_creative_insights

                insights = summarize_creative_insights(
                    load_performance_ledger(arts / "studio_memory" / "performance_ledger.json")
                )
                return 200, {"api_version": 1, "ok": True, "feedback": insights}
            if path == "/api/v1/studio/workbench/doctor":
                from muse.creative_publish_studio import run_studio_doctor

                return 200, {"api_version": 1, "ok": True, "doctor": run_studio_doctor(workspace_root=ws)}
            if path == "/api/v1/studio/workbench/audit":
                from muse.creative_studio_audit_all import audit_all_deliveries

                res = audit_all_deliveries(
                    arts, glossary_path=arts / "studio_memory" / "brand_glossary.json"
                )
                return 200, {"api_version": 1, "ok": True, "audit": res}
            return 404, {"error": f"unknown studio workbench route: {path}"}
        except (ValueError, LedgerError) as exc:
            return 400, {"error": str(exc)[:300]}
        except Exception as exc:
            record_suppressed_error("creative_commander_bridge.handle_get", exc)
            return 503, {"error": "studio workbench bridge unavailable"}

    if method == "POST":
        action = POST_ACTION_MAP.get(path)
        if action is None:
            return 404, {"error": f"unknown studio workbench POST route: {path}"}
        if len(raw_body) > MAX_BODY:
            return 413, {"error": f"request body exceeds {MAX_BODY} bytes"}
        try:
            payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return 400, {"error": f"invalid JSON body: {exc}"}
        if not isinstance(payload, dict):
            return 400, {"error": "request body must be a JSON object"}
        req_key = str(payload.pop("request_key", "") or uuid.uuid4().hex)
        try:
            routed = submit_and_wait(
                ws,
                handler=HANDLER_CREATIVE_STUDIO,
                route_args={"action": action, "payload": payload},
                title=f"Creative studio bridge: {action}",
                objective=f"通过 MuseCommander 统一治理创意工坊操作 ({action})",
                request_key=req_key,
            )
            cmd_meta = {
                k: routed.get(k)
                for k in ("ticket_id", "plan_id", "status", "receipt_sha256", "replayed")
            }
            if routed["status"] == "succeeded":
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "action": action,
                    "data": routed.get("output"),
                    "commander": cmd_meta,
                }
            if routed.get("gate") or routed["status"] == "queued":
                return 409, {
                    "error": "commander gate closed",
                    "gate": routed.get("gate"),
                    "commander": cmd_meta,
                }
            if routed["status"] == "failed":
                detail = str(routed.get("detail") or "creative studio bridge action failed")
                return 400, {"error": detail[:300], "commander": cmd_meta}
            return 503, {
                "error": f"commander ticket {routed['status']}",
                "detail": routed.get("detail"),
                "commander": cmd_meta,
            }
        except (ValueError, LedgerError) as exc:
            return 400, {"error": str(exc)[:300]}
        except (OSError, sqlite3.Error) as exc:
            record_suppressed_error("creative_commander_bridge.handle_post_io", exc)
            return 503, {"error": "studio workbench storage unavailable"}
        except Exception as exc:
            record_suppressed_error("creative_commander_bridge.handle_post", exc)
            return 503, {"error": "studio workbench bridge unavailable"}

    return 405, {"error": f"method not allowed: {method}"}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse studio-bridge",
        description="Muse Creative Studio <-> MuseCommander & RevenueLedger convergence CLI.",
    )
    parser.add_argument("--workspace", default=".", help="Muse workspace root directory")
    parser.add_argument("--currency", default="USD", help="Primary ISO-4217 currency code")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("snapshot", help="Print unified Creative Studio + RevenueLedger snapshot")
    sub.add_parser("revenue", help="Compare studio sponsor pipeline vs canonical settled RevenueLedger")
    sub.add_parser("runs", help="List Creative Studio delivery runs")
    sync_p = sub.add_parser("sync-ledger", help="Sync studio signals/costs into RevenueLedger via MuseCommander")
    sync_p.add_argument("--request-key", default="", help="Optional idempotency request key")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    try:
        if args.command == "snapshot":
            status, body = handle_creative_workbench_bridge(
                "GET", "/api/v1/studio/workbench/snapshot", f"currency={args.currency}", b"", ws
            )
        elif args.command == "revenue":
            status, body = handle_creative_workbench_bridge(
                "GET", "/api/v1/studio/workbench/revenue", f"currency={args.currency}", b"", ws
            )
        elif args.command == "runs":
            status, body = handle_creative_workbench_bridge(
                "GET", "/api/v1/studio/workbench/runs", "", b"", ws
            )
        else:
            payload: dict[str, Any] = {}
            if args.request_key:
                payload["request_key"] = args.request_key
            status, body = handle_creative_workbench_bridge(
                "POST",
                "/api/v1/studio/workbench/sync-ledger",
                "",
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                ws,
            )
    except Exception as exc:
        record_suppressed_error("creative_commander_bridge.main", exc)
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(body, ensure_ascii=False, indent=2))
    return 0 if 200 <= status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())
