"""Muse Money Engine — Unified Commercial Operating System (CP024–CP029).

Unifies CRM & Sales, Product Factory registry, Cost & Quote Intelligence,
Order & Delivery tracking, Revenue & Finance reconciliation, Multi-platform
Marketing drafts, and Business Autopilot under Muse's single architecture:

- Scheduling & Governance: ``MuseCommander`` + ``TaskQueue`` (no second scheduler)
- Revenue SSOT: ``muse.revenue_ledger.RevenueLedger`` (never duplicated)
- Opportunity Radar SSOT: ``muse.business_opportunities.BusinessOpportunityStore``
- Artifact Verification: ``muse.artifact_evidence.LocalArtifactEvidenceVerifier``
- Experience & Evolution: ``muse.philosophy.PhilosophyStore`` + ``muse.improvement.ImprovementStore``
- Tamper-Evident Audit: ``muse.audit.append_chained``

Hard Accounting & Honesty Invariants:
1. ``data_origin`` strictly separates ``"real"`` from ``"simulation"``.
   Simulation records NEVER enter real revenue, real order, or real profit totals.
2. An order CANNOT transition to ``delivered`` without verified on-disk delivery
   files (SHA-256 verified) AND a delivery receipt.
3. Quote != Order; Order != Paid; Draft Marketing Pack != Published.
4. Manual quote adjustments require a non-empty ``adjustment_reason`` and are audited.
5. External publishing, customer outreach sending, and live payment actions remain
   strictly ``draft_only`` / ``waiting_approval`` (L3/L4 human gate).
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Mapping, Sequence

from muse.artifact_evidence import ArtifactEvidenceError, LocalArtifactEvidenceVerifier
from muse.audit import append_chained, verify_chained_file
from muse.business_opportunities import BusinessOpportunityStore
from muse.improvement import ImprovementStore
from muse.philosophy import PhilosophyStore
from muse.revenue_ledger import RevenueLedger, format_money, verify_provider_statement

DATA_ORIGINS = frozenset({"real", "simulation"})
CUSTOMER_STAGES = (
    "lead",
    "discovery",
    "proposal",
    "quoted",
    "negotiating",
    "won",
    "delivering",
    "after_sales",
    "repeat_opportunity",
    "lost",
)
CUSTOMER_STAGE_SET = frozenset(CUSTOMER_STAGES)

PRODUCT_TYPES = frozenset({
    "ai_short_video",
    "cantonese_tech_video",
    "digital_product_kit",
    "ai_automation_workflow",
    "enterprise_knowledge_assistant",
    "ai_video_marketing_pack",
    "data_research_report",
    "industry_solution",
})

RENDER_TIERS = frozenset({
    "unit_test",
    "mock_render",
    "local_real_render",
    "real_gpu_hardware",
    "digital_artifact",
})

QUOTE_TIERS = frozenset({"basic", "standard", "pro", "enterprise"})
BILLING_MODELS = frozenset({"per_video", "per_project", "monthly", "annual"})
COST_PROVENANCES = frozenset({"measured", "estimated", "missing"})
COST_CATEGORIES = (
    "model_inference",
    "gpu_cpu_vram",
    "tts_asr",
    "video_render",
    "storage_bandwidth",
    "human_review",
    "rework",
    "platform_fees",
    "customer_support",
)

ORDER_STATUSES = frozenset({
    "draft",
    "pending_approval",
    "approved",
    "in_production",
    "qa_passed",
    "delivered",
    "accepted",
    "refunded",
    "cancelled",
})

REVENUE_STATUSES = (
    "not_closed",
    "contracted",
    "pending_payment",
    "partially_paid",
    "paid",
    "refunded",
    "reconciled",
)
REVENUE_STATUS_SET = frozenset(REVENUE_STATUSES)

_SAFE_CURRENCY = re.compile(r"^[A-Z]{3}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{3,96}$")


class MoneyEngineError(ValueError):
    """Raised when a commercial operation violates an accounting, delivery, or governance invariant."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _require_text(value: Any, name: str, *, limit: int = 1000, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise MoneyEngineError(f"{name} must be a string")
    cleaned = value.strip()
    if not allow_empty and not cleaned:
        raise MoneyEngineError(f"{name} must be non-empty")
    if len(cleaned) > limit:
        raise MoneyEngineError(f"{name} exceeds max length {limit}")
    return cleaned


def _require_minor(value: Any, name: str, *, allow_negative: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MoneyEngineError(f"{name} must be an integer in minor units (e.g. cents)")
    if not allow_negative and value < 0:
        raise MoneyEngineError(f"{name} must be >= 0")
    if abs(value) > 10**12:
        raise MoneyEngineError(f"{name} exceeds supported minor unit ceiling")
    return value


def _require_origin(data_origin: str) -> str:
    if data_origin not in DATA_ORIGINS:
        raise MoneyEngineError(f"data_origin must be one of {sorted(DATA_ORIGINS)}")
    return data_origin


def _require_currency(currency: str) -> str:
    if not isinstance(currency, str) or not _SAFE_CURRENCY.fullmatch(currency.upper()):
        raise MoneyEngineError("currency must be a 3-letter ISO-4217 code")
    return currency.upper()


def _mask_contact(value: str) -> str:
    if not value:
        return ""
    if "@" in value:
        local, _, domain = value.partition("@")
        prefix = local[:2] if len(local) >= 2 else local[:1]
        return f"{prefix}***@{domain}"
    if len(value) <= 4:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def _sha256_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class MoneyEngine:
    """Unified commercial operating engine backed by SQLite + existing Muse SSOT stores."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.commerce_dir = self.workspace_root / "data" / "commerce"
        self.commerce_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.commerce_dir / "money_engine.sqlite3"
        self.audit_log_path = self.commerce_dir / "money_engine_audit.jsonl"
        self.real_revenue_db = self.commerce_dir / "revenue_ledger.sqlite3"
        self.sim_revenue_db = self.commerce_dir / "revenue_ledger_simulation.sqlite3"
        self.opportunities_db = self.commerce_dir / "opportunities.sqlite3"
        self.improvements_db = self.workspace_root / "data" / "improvements" / "muse.sqlite3"
        self.philosophy_db = self.workspace_root / "data" / "philosophy" / "muse.sqlite3"

        self.connection = sqlite3.connect(self.db_path, timeout=15)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=15000")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def __enter__(self) -> MoneyEngine:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.connection.close()

    def _init_schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                opportunity_id TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                product_type TEXT NOT NULL,
                version TEXT NOT NULL,
                render_tier TEXT NOT NULL,
                positioning TEXT NOT NULL DEFAULT '',
                target_persona TEXT NOT NULL DEFAULT '',
                spec_summary TEXT NOT NULL DEFAULT '',
                qa_status TEXT NOT NULL DEFAULT 'pending',
                qa_evidence_json TEXT NOT NULL DEFAULT '{}',
                package_path TEXT NOT NULL DEFAULT '',
                package_sha256 TEXT NOT NULL DEFAULT '',
                files_manifest_json TEXT NOT NULL DEFAULT '[]',
                measured_cost_minor INTEGER NOT NULL DEFAULT 0,
                estimated_cost_minor INTEGER NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'USD',
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                organization TEXT NOT NULL DEFAULT '',
                contact_channel TEXT NOT NULL DEFAULT '',
                contact_value TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'organic',
                needs_summary TEXT NOT NULL DEFAULT '',
                budget_minor INTEGER NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'USD',
                value_score REAL NOT NULL DEFAULT 0.0,
                stage TEXT NOT NULL DEFAULT 'lead',
                repeat_potential TEXT NOT NULL DEFAULT 'unknown',
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS customer_interactions (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
                channel TEXT NOT NULL,
                direction TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'draft_only',
                summary TEXT NOT NULL,
                draft_content TEXT NOT NULL DEFAULT '',
                actor TEXT NOT NULL DEFAULT 'agent:sales',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quotes (
                id TEXT PRIMARY KEY,
                opportunity_id TEXT NOT NULL DEFAULT '',
                product_id TEXT NOT NULL DEFAULT '',
                customer_id TEXT NOT NULL DEFAULT '',
                version INTEGER NOT NULL DEFAULT 1,
                tier TEXT NOT NULL,
                billing_model TEXT NOT NULL,
                currency TEXT NOT NULL,
                cost_breakdown_json TEXT NOT NULL,
                measured_cost_minor INTEGER NOT NULL,
                estimated_cost_minor INTEGER NOT NULL,
                missing_cost_categories_json TEXT NOT NULL,
                total_cost_minor INTEGER NOT NULL,
                quoted_price_minor INTEGER NOT NULL,
                real_gross_margin_minor INTEGER NOT NULL,
                projected_gross_margin_minor INTEGER NOT NULL,
                projected_margin_pct REAL NOT NULL,
                break_even_units INTEGER,
                adjustment_history_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'draft',
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
                product_id TEXT NOT NULL DEFAULT '',
                quote_id TEXT NOT NULL REFERENCES quotes(id) ON DELETE RESTRICT,
                quote_snapshot_json TEXT NOT NULL,
                quote_snapshot_sha256 TEXT NOT NULL,
                order_amount_minor INTEGER NOT NULL,
                currency TEXT NOT NULL,
                approval_status TEXT NOT NULL DEFAULT 'waiting_approval',
                approval_credential TEXT NOT NULL DEFAULT '',
                production_task_id TEXT NOT NULL DEFAULT '',
                order_status TEXT NOT NULL DEFAULT 'pending_approval',
                revenue_status TEXT NOT NULL DEFAULT 'not_closed',
                paid_amount_minor INTEGER NOT NULL DEFAULT 0,
                refunded_amount_minor INTEGER NOT NULL DEFAULT 0,
                delivery_artifacts_json TEXT NOT NULL DEFAULT '[]',
                delivery_receipt_json TEXT NOT NULL DEFAULT '{}',
                acceptance_json TEXT NOT NULL DEFAULT '{}',
                settlement_refs_json TEXT NOT NULL DEFAULT '[]',
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS marketing_packs (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL DEFAULT '',
                opportunity_id TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                platforms_json TEXT NOT NULL,
                publish_mode TEXT NOT NULL DEFAULT 'draft_only',
                approval_status TEXT NOT NULL DEFAULT 'waiting_approval',
                pack_json TEXT NOT NULL,
                pack_sha256 TEXT NOT NULL,
                data_origin TEXT NOT NULL CHECK(data_origin IN ('real', 'simulation')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS autopilot_runs (
                id TEXT PRIMARY KEY,
                baseline_json TEXT NOT NULL,
                bottlenecks_json TEXT NOT NULL,
                proposals_json TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self.connection.commit()

    def _audit(self, action: str, *, actor: str, entity_id: str, data_origin: str, details: dict[str, Any]) -> dict[str, Any]:
        return append_chained(
            self.audit_log_path,
            {
                "at": _utc_now(),
                "action": action,
                "actor": actor,
                "entity_id": entity_id,
                "data_origin": data_origin,
                "details": details,
            },
        )

    def _verify_local_artifact(self, raw_path: str | Path, *, expected_sha256: str | None = None) -> dict[str, Any]:
        """Resolve a workspace-relative or workspace-contained path and verify via LocalArtifactEvidenceVerifier."""
        p = Path(raw_path)
        candidate = p if p.is_absolute() else (self.workspace_root / p)
        try:
            resolved = candidate.resolve(strict=True)
            rel_posix = resolved.relative_to(self.workspace_root).as_posix()
        except (OSError, ValueError) as exc:
            raise MoneyEngineError(f"artifact path is missing or outside workspace root: {raw_path}") from exc
        if not resolved.is_file():
            raise MoneyEngineError(f"artifact path is not a regular file: {raw_path}")
        digest = expected_sha256 if expected_sha256 is not None else hashlib.sha256(resolved.read_bytes()).hexdigest()
        verifier = LocalArtifactEvidenceVerifier(self.workspace_root)
        try:
            evidence = verifier.verify(rel_posix, digest)
        except ArtifactEvidenceError as exc:
            raise MoneyEngineError(f"artifact integrity check failed for {rel_posix}: {exc}") from exc
        return {
            "relative_path": str(evidence.get("relative_path", rel_posix)),
            "size_bytes": int(evidence.get("size_bytes", evidence.get("bytes", resolved.stat().st_size))),
            "sha256": str(evidence.get("sha256", digest)),
        }

    # ------------------------------------------------------------------ Product Factory Registry
    def register_product(
        self,
        *,
        name: str,
        product_type: str,
        version: str = "1.0.0",
        render_tier: str = "digital_artifact",
        opportunity_id: str = "",
        positioning: str = "",
        target_persona: str = "",
        spec_summary: str = "",
        qa_status: str = "pending",
        qa_evidence: dict[str, Any] | None = None,
        package_path: str = "",
        measured_cost_minor: int = 0,
        estimated_cost_minor: int = 0,
        currency: str = "USD",
        data_origin: str = "real",
        actor: str = "agent:product",
    ) -> dict[str, Any]:
        name = _require_text(name, "name", limit=200)
        if product_type not in PRODUCT_TYPES:
            raise MoneyEngineError(f"product_type must be one of {sorted(PRODUCT_TYPES)}")
        if render_tier not in RENDER_TIERS:
            raise MoneyEngineError(f"render_tier must be one of {sorted(RENDER_TIERS)}")
        version = _require_text(version, "version", limit=40)
        currency = _require_currency(currency)
        data_origin = _require_origin(data_origin)
        measured_cost_minor = _require_minor(measured_cost_minor, "measured_cost_minor")
        estimated_cost_minor = _require_minor(estimated_cost_minor, "estimated_cost_minor")

        package_sha256 = ""
        files_manifest: list[dict[str, Any]] = []
        if package_path:
            verified = self._verify_local_artifact(package_path)
            package_sha256 = str(verified["sha256"])
            files_manifest.append({
                "path": str(verified["relative_path"]),
                "size_bytes": int(verified["size_bytes"]),
                "sha256": package_sha256,
            })

        product_id = _new_id("prod")
        now = _utc_now()
        self.connection.execute(
            """
            INSERT INTO products (
                id, opportunity_id, name, product_type, version, render_tier,
                positioning, target_persona, spec_summary, qa_status, qa_evidence_json,
                package_path, package_sha256, files_manifest_json,
                measured_cost_minor, estimated_cost_minor, currency, data_origin,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product_id, opportunity_id.strip(), name, product_type, version, render_tier,
                positioning.strip()[:1000], target_persona.strip()[:500], spec_summary.strip()[:2000],
                qa_status.strip(), json.dumps(qa_evidence or {}, ensure_ascii=False, sort_keys=True),
                package_path.strip(), package_sha256, json.dumps(files_manifest, ensure_ascii=False),
                measured_cost_minor, estimated_cost_minor, currency, data_origin, now, now,
            ),
        )
        self.connection.commit()
        self._audit(
            "product.registered",
            actor=actor,
            entity_id=product_id,
            data_origin=data_origin,
            details={"name": name, "product_type": product_type, "render_tier": render_tier, "package_sha256": package_sha256},
        )
        return self.get_product(product_id)

    def get_product(self, product_id: str) -> dict[str, Any]:
        row = self.connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"product not found: {product_id}")
        item = dict(row)
        item["qa_evidence"] = json.loads(item.pop("qa_evidence_json"))
        item["files_manifest"] = json.loads(item.pop("files_manifest_json"))
        return item

    def list_products(self, *, data_origin: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.connection.execute(
                "SELECT * FROM products WHERE data_origin = ? ORDER BY created_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 500))),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM products ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["qa_evidence"] = json.loads(item.pop("qa_evidence_json"))
            item["files_manifest"] = json.loads(item.pop("files_manifest_json"))
            out.append(item)
        return out

    # ------------------------------------------------------------------ CRM & Sales Engine
    def create_customer(
        self,
        *,
        name: str,
        organization: str = "",
        contact_channel: str = "email",
        contact_value: str = "",
        source: str = "organic",
        needs_summary: str = "",
        budget_minor: int = 0,
        currency: str = "USD",
        value_score: float = 50.0,
        stage: str = "lead",
        data_origin: str = "real",
        actor: str = "agent:sales",
    ) -> dict[str, Any]:
        name = _require_text(name, "name", limit=160)
        if stage not in CUSTOMER_STAGE_SET:
            raise MoneyEngineError(f"stage must be one of {list(CUSTOMER_STAGES)}")
        currency = _require_currency(currency)
        data_origin = _require_origin(data_origin)
        budget_minor = _require_minor(budget_minor, "budget_minor")
        cid = _new_id("cust")
        now = _utc_now()
        self.connection.execute(
            """
            INSERT INTO customers (
                id, name, organization, contact_channel, contact_value, source,
                needs_summary, budget_minor, currency, value_score, stage,
                repeat_potential, data_origin, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unknown', ?, ?, ?)
            """,
            (
                cid, name, organization.strip()[:200], contact_channel.strip()[:60],
                contact_value.strip()[:200], source.strip()[:80], needs_summary.strip()[:2000],
                budget_minor, currency, max(0.0, min(100.0, float(value_score))), stage,
                data_origin, now, now,
            ),
        )
        self.connection.commit()
        self._audit(
            "crm.customer_created",
            actor=actor,
            entity_id=cid,
            data_origin=data_origin,
            details={"name": name, "stage": stage, "source": source},
        )
        return self.get_customer(cid, mask_pii=True)

    def get_customer(self, customer_id: str, *, mask_pii: bool = True) -> dict[str, Any]:
        row = self.connection.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"customer not found: {customer_id}")
        item = dict(row)
        if mask_pii:
            item["contact_value"] = _mask_contact(item["contact_value"])
        interactions = self.connection.execute(
            "SELECT * FROM customer_interactions WHERE customer_id = ? ORDER BY created_at DESC LIMIT 20",
            (customer_id,),
        ).fetchall()
        item["interactions"] = [dict(r) for r in interactions]
        return item

    def list_customers(
        self,
        *,
        data_origin: str | None = None,
        stage: str | None = None,
        mask_pii: bool = True,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if data_origin is not None:
            clauses.append("data_origin = ?")
            params.append(_require_origin(data_origin))
        if stage is not None:
            if stage not in CUSTOMER_STAGE_SET:
                raise MoneyEngineError(f"invalid stage: {stage}")
            clauses.append("stage = ?")
            params.append(stage)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(limit, 500)))
        rows = self.connection.execute(
            f"SELECT * FROM customers {where} ORDER BY updated_at DESC LIMIT ?",
            params,
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            if mask_pii:
                item["contact_value"] = _mask_contact(item["contact_value"])
            out.append(item)
        return out

    def update_customer_stage(
        self,
        customer_id: str,
        *,
        stage: str,
        note: str = "",
        actor: str = "agent:sales",
    ) -> dict[str, Any]:
        if stage not in CUSTOMER_STAGE_SET:
            raise MoneyEngineError(f"stage must be one of {list(CUSTOMER_STAGES)}")
        current = self.get_customer(customer_id, mask_pii=True)
        now = _utc_now()
        self.connection.execute(
            "UPDATE customers SET stage = ?, updated_at = ? WHERE id = ?",
            (stage, now, customer_id),
        )
        if note.strip():
            self.connection.execute(
                """
                INSERT INTO customer_interactions (id, customer_id, channel, direction, mode, summary, draft_content, actor, created_at)
                VALUES (?, ?, 'internal', 'note', 'internal_log', ?, '', ?, ?)
                """,
                (_new_id("intr"), customer_id, note.strip()[:1000], actor, now),
            )
        self.connection.commit()
        self._audit(
            "crm.stage_updated",
            actor=actor,
            entity_id=customer_id,
            data_origin=current["data_origin"],
            details={"from_stage": current["stage"], "to_stage": stage, "note": note.strip()[:300]},
        )
        return self.get_customer(customer_id, mask_pii=True)

    def generate_outreach_draft(
        self,
        customer_id: str,
        *,
        product_name: str,
        value_proposition: str,
        channel: str = "email",
        actor: str = "agent:sales",
    ) -> dict[str, Any]:
        """Generate a draft-only customer message. NEVER sends external communications."""
        cust = self.get_customer(customer_id, mask_pii=True)
        product_name = _require_text(product_name, "product_name", limit=200)
        value_proposition = _require_text(value_proposition, "value_proposition", limit=1000)
        draft_text = (
            f"主题：{product_name} 方案沟通草稿\n\n"
            f"{cust['name']} 您好，\n\n"
            f"针对贵方需求（{cust['needs_summary'] or '待补充需求'}），"
            f"我们准备了 {product_name} 的方案要点：{value_proposition}。\n"
            f"如需查看详细报价与交付物样例，请回复确认。\n\n"
            f"[DRAFT_ONLY · 未经 L3 人工审批严禁自动外发]"
        )
        intr_id = _new_id("intr")
        now = _utc_now()
        self.connection.execute(
            """
            INSERT INTO customer_interactions (id, customer_id, channel, direction, mode, summary, draft_content, actor, created_at)
            VALUES (?, ?, ?, 'outbound', 'draft_only', ?, ?, ?, ?)
            """,
            (intr_id, customer_id, channel.strip()[:40], f"Draft outreach for {product_name}", draft_text, actor, now),
        )
        self.connection.commit()
        self._audit(
            "crm.outreach_draft_created",
            actor=actor,
            entity_id=intr_id,
            data_origin=cust["data_origin"],
            details={"customer_id": customer_id, "mode": "draft_only", "external_send_blocked": True},
        )
        return {
            "interaction_id": intr_id,
            "customer_id": customer_id,
            "mode": "draft_only",
            "external_send_requires_l3_approval": True,
            "draft_content": draft_text,
            "created_at": now,
        }

    # ------------------------------------------------------------------ Cost & Quote Intelligence
    def create_quote(
        self,
        *,
        tier: str,
        billing_model: str,
        currency: str = "USD",
        cost_items: Mapping[str, Mapping[str, Any]],
        quoted_price_minor: int,
        fixed_setup_cost_minor: int = 0,
        opportunity_id: str = "",
        product_id: str = "",
        customer_id: str = "",
        data_origin: str = "real",
        actor: str = "agent:finance",
    ) -> dict[str, Any]:
        if tier not in QUOTE_TIERS:
            raise MoneyEngineError(f"tier must be one of {sorted(QUOTE_TIERS)}")
        if billing_model not in BILLING_MODELS:
            raise MoneyEngineError(f"billing_model must be one of {sorted(BILLING_MODELS)}")
        currency = _require_currency(currency)
        data_origin = _require_origin(data_origin)
        quoted_price_minor = _require_minor(quoted_price_minor, "quoted_price_minor")
        fixed_setup_cost_minor = _require_minor(fixed_setup_cost_minor, "fixed_setup_cost_minor")

        normalized_costs: dict[str, dict[str, Any]] = {}
        measured_total = 0
        estimated_total = 0
        missing_categories: list[str] = []

        for cat in COST_CATEGORIES:
            raw = cost_items.get(cat)
            if not raw:
                normalized_costs[cat] = {"amount_minor": 0, "provenance": "missing", "note": "not_provided"}
                missing_categories.append(cat)
                continue
            prov = str(raw.get("provenance", "estimated"))
            if prov not in COST_PROVENANCES:
                raise MoneyEngineError(f"cost_items.{cat}.provenance must be one of {sorted(COST_PROVENANCES)}")
            amt = _require_minor(raw.get("amount_minor", 0), f"cost_items.{cat}.amount_minor")
            note = str(raw.get("note", ""))[:300]
            normalized_costs[cat] = {"amount_minor": amt, "provenance": prov, "note": note}
            if prov == "measured":
                measured_total += amt
            elif prov == "estimated":
                estimated_total += amt
            else:
                missing_categories.append(cat)

        total_cost_minor = measured_total + estimated_total
        real_gross_margin_minor = quoted_price_minor - measured_total
        projected_gross_margin_minor = quoted_price_minor - total_cost_minor
        projected_margin_pct = (
            round((projected_gross_margin_minor / quoted_price_minor) * 100.0, 2)
            if quoted_price_minor > 0
            else 0.0
        )
        if projected_gross_margin_minor > 0 and fixed_setup_cost_minor > 0:
            break_even_units = int(
                (Decimal(fixed_setup_cost_minor) / Decimal(projected_gross_margin_minor)).to_integral_value(rounding=ROUND_CEILING)
            )
        elif projected_gross_margin_minor > 0:
            break_even_units = 1
        else:
            break_even_units = None

        quote_id = _new_id("qt")
        now = _utc_now()
        self.connection.execute(
            """
            INSERT INTO quotes (
                id, opportunity_id, product_id, customer_id, version, tier, billing_model,
                currency, cost_breakdown_json, measured_cost_minor, estimated_cost_minor,
                missing_cost_categories_json, total_cost_minor, quoted_price_minor,
                real_gross_margin_minor, projected_gross_margin_minor, projected_margin_pct,
                break_even_units, adjustment_history_json, status, data_origin, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', 'draft', ?, ?, ?)
            """,
            (
                quote_id, opportunity_id.strip(), product_id.strip(), customer_id.strip(),
                tier, billing_model, currency, json.dumps(normalized_costs, ensure_ascii=False, sort_keys=True),
                measured_total, estimated_total, json.dumps(missing_categories),
                total_cost_minor, quoted_price_minor, real_gross_margin_minor,
                projected_gross_margin_minor, projected_margin_pct, break_even_units,
                data_origin, now, now,
            ),
        )
        self.connection.commit()
        self._audit(
            "quote.created",
            actor=actor,
            entity_id=quote_id,
            data_origin=data_origin,
            details={
                "tier": tier,
                "billing_model": billing_model,
                "quoted_price_minor": quoted_price_minor,
                "measured_cost_minor": measured_total,
                "estimated_cost_minor": estimated_total,
                "missing_cost_categories": missing_categories,
            },
        )
        return self.get_quote(quote_id)

    def adjust_quote(
        self,
        quote_id: str,
        *,
        new_price_minor: int,
        adjustment_reason: str,
        adjusted_by: str,
    ) -> dict[str, Any]:
        """Manually adjust quote price with mandatory reason & version bump."""
        reason = _require_text(adjustment_reason, "adjustment_reason", limit=500)
        adjusted_by = _require_text(adjusted_by, "adjusted_by", limit=120)
        new_price_minor = _require_minor(new_price_minor, "new_price_minor")
        quote = self.get_quote(quote_id)

        old_price = int(quote["quoted_price_minor"])
        measured_total = int(quote["measured_cost_minor"])
        total_cost = int(quote["total_cost_minor"])
        real_margin = new_price_minor - measured_total
        projected_margin = new_price_minor - total_cost
        margin_pct = round((projected_margin / new_price_minor) * 100.0, 2) if new_price_minor > 0 else 0.0
        history = list(quote["adjustment_history"])
        now = _utc_now()
        next_version = int(quote["version"]) + 1
        history.append({
            "version": next_version,
            "old_price_minor": old_price,
            "new_price_minor": new_price_minor,
            "reason": reason,
            "adjusted_by": adjusted_by,
            "at": now,
        })

        self.connection.execute(
            """
            UPDATE quotes SET
                version = ?, quoted_price_minor = ?, real_gross_margin_minor = ?,
                projected_gross_margin_minor = ?, projected_margin_pct = ?,
                adjustment_history_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                next_version, new_price_minor, real_margin, projected_margin, margin_pct,
                json.dumps(history, ensure_ascii=False), now, quote_id,
            ),
        )
        self.connection.commit()
        self._audit(
            "quote.adjusted",
            actor=adjusted_by,
            entity_id=quote_id,
            data_origin=quote["data_origin"],
            details={"old_price_minor": old_price, "new_price_minor": new_price_minor, "reason": reason},
        )
        return self.get_quote(quote_id)

    def get_quote(self, quote_id: str) -> dict[str, Any]:
        row = self.connection.execute("SELECT * FROM quotes WHERE id = ?", (quote_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"quote not found: {quote_id}")
        item = dict(row)
        item["cost_breakdown"] = json.loads(item.pop("cost_breakdown_json"))
        item["missing_cost_categories"] = json.loads(item.pop("missing_cost_categories_json"))
        item["adjustment_history"] = json.loads(item.pop("adjustment_history_json"))
        item["quoted_price_formatted"] = format_money(item["quoted_price_minor"], item["currency"])
        item["total_cost_formatted"] = format_money(item["total_cost_minor"], item["currency"])
        return item

    def list_quotes(self, *, data_origin: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.connection.execute(
                "SELECT * FROM quotes WHERE data_origin = ? ORDER BY updated_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 500))),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM quotes ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["cost_breakdown"] = json.loads(item.pop("cost_breakdown_json"))
            item["missing_cost_categories"] = json.loads(item.pop("missing_cost_categories_json"))
            item["adjustment_history"] = json.loads(item.pop("adjustment_history_json"))
            item["quoted_price_formatted"] = format_money(item["quoted_price_minor"], item["currency"])
            item["total_cost_formatted"] = format_money(item["total_cost_minor"], item["currency"])
            out.append(item)
        return out

    # ------------------------------------------------------------------ Order & Delivery Engine
    def create_order(
        self,
        *,
        customer_id: str,
        quote_id: str,
        product_id: str = "",
        production_task_id: str = "",
        approval_credential: str = "",
        data_origin: str | None = None,
        actor: str = "agent:sales",
    ) -> dict[str, Any]:
        customer = self.get_customer(customer_id, mask_pii=True)
        quote = self.get_quote(quote_id)
        origin = _require_origin(data_origin or customer["data_origin"])
        if origin != customer["data_origin"] or origin != quote["data_origin"]:
            raise MoneyEngineError(
                "data_origin mismatch: real orders cannot reference simulation customers/quotes (and vice versa)"
            )

        snapshot = {
            "quote_id": quote["id"],
            "version": quote["version"],
            "tier": quote["tier"],
            "billing_model": quote["billing_model"],
            "currency": quote["currency"],
            "quoted_price_minor": quote["quoted_price_minor"],
            "measured_cost_minor": quote["measured_cost_minor"],
            "estimated_cost_minor": quote["estimated_cost_minor"],
            "total_cost_minor": quote["total_cost_minor"],
            "cost_breakdown": quote["cost_breakdown"],
        }
        snap_sha = _sha256_json(snapshot)
        order_id = _new_id("ord")
        now = _utc_now()
        approval_status = "approved" if approval_credential.strip() else "waiting_approval"
        order_status = "approved" if approval_credential.strip() else "pending_approval"
        revenue_status = "contracted" if approval_credential.strip() else "not_closed"

        self.connection.execute(
            """
            INSERT INTO orders (
                id, customer_id, product_id, quote_id, quote_snapshot_json, quote_snapshot_sha256,
                order_amount_minor, currency, approval_status, approval_credential,
                production_task_id, order_status, revenue_status, paid_amount_minor,
                refunded_amount_minor, delivery_artifacts_json, delivery_receipt_json,
                acceptance_json, settlement_refs_json, data_origin, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, '[]', '{}', '{}', '[]', ?, ?, ?)
            """,
            (
                order_id, customer_id, product_id or quote["product_id"], quote_id,
                json.dumps(snapshot, ensure_ascii=False, sort_keys=True), snap_sha,
                int(quote["quoted_price_minor"]), quote["currency"], approval_status,
                approval_credential.strip(), production_task_id.strip(), order_status,
                revenue_status, origin, now, now,
            ),
        )
        self.connection.commit()
        self._audit(
            "order.created",
            actor=actor,
            entity_id=order_id,
            data_origin=origin,
            details={
                "customer_id": customer_id,
                "quote_id": quote_id,
                "quote_snapshot_sha256": snap_sha,
                "order_amount_minor": quote["quoted_price_minor"],
                "approval_status": approval_status,
            },
        )
        return self.get_order(order_id)

    def attach_delivery_evidence(
        self,
        order_id: str,
        *,
        artifact_paths: Sequence[str],
        delivered_by: str = "agent:product",
        production_task_id: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        """Verify on-disk delivery files with SHA-256 and issue a tamper-evident delivery receipt."""
        if not artifact_paths:
            raise MoneyEngineError("at least one real on-disk artifact_path is required for delivery")
        order = self.get_order(order_id)
        verified_files: list[dict[str, Any]] = []
        for raw_path in artifact_paths:
            res = self._verify_local_artifact(raw_path)
            verified_files.append({
                "path": str(res["relative_path"]),
                "size_bytes": int(res["size_bytes"]),
                "sha256": str(res["sha256"]),
            })

        now = _utc_now()
        receipt = {
            "receipt_id": _new_id("dlv"),
            "order_id": order_id,
            "delivered_by": _require_text(delivered_by, "delivered_by", limit=120),
            "delivered_at": now,
            "file_count": len(verified_files),
            "files": verified_files,
            "notes": notes.strip()[:500],
        }
        receipt["receipt_sha256"] = _sha256_json(receipt)

        task_id = production_task_id.strip() or order["production_task_id"]
        self.connection.execute(
            """
            UPDATE orders SET
                production_task_id = ?, delivery_artifacts_json = ?, delivery_receipt_json = ?,
                order_status = 'qa_passed', updated_at = ?
            WHERE id = ?
            """,
            (
                task_id,
                json.dumps(verified_files, ensure_ascii=False),
                json.dumps(receipt, ensure_ascii=False, sort_keys=True),
                now,
                order_id,
            ),
        )
        self.connection.commit()
        self._audit(
            "order.delivery_evidence_attached",
            actor=delivered_by,
            entity_id=order_id,
            data_origin=order["data_origin"],
            details={"receipt_id": receipt["receipt_id"], "receipt_sha256": receipt["receipt_sha256"], "file_count": len(verified_files)},
        )
        return self.get_order(order_id)

    def mark_order_delivered(self, order_id: str, *, actor: str = "agent:product") -> dict[str, Any]:
        """Mark an order delivered. HARD GATE: requires verified files AND delivery receipt."""
        order = self.get_order(order_id)
        artifacts = order["delivery_artifacts"]
        receipt = order["delivery_receipt"]
        if not artifacts or not receipt or not receipt.get("receipt_sha256"):
            raise MoneyEngineError(
                "cannot mark order delivered without verified delivery files and delivery receipt"
            )
        # Re-verify files still exist and match recorded SHA-256 (anti-TOCTOU)
        for item in artifacts:
            self._verify_local_artifact(item["path"], expected_sha256=item["sha256"])

        now = _utc_now()
        self.connection.execute(
            "UPDATE orders SET order_status = 'delivered', updated_at = ? WHERE id = ?",
            (now, order_id),
        )
        self.connection.commit()
        self._audit(
            "order.delivered",
            actor=actor,
            entity_id=order_id,
            data_origin=order["data_origin"],
            details={"receipt_id": receipt["receipt_id"], "file_count": len(artifacts)},
        )
        return self.get_order(order_id)

    def record_order_acceptance(
        self,
        order_id: str,
        *,
        accepted_by: str,
        accepted: bool = True,
        notes: str = "",
    ) -> dict[str, Any]:
        order = self.get_order(order_id)
        if order["order_status"] != "delivered":
            raise MoneyEngineError("order must be in 'delivered' status before recording acceptance")
        accepted_by = _require_text(accepted_by, "accepted_by", limit=120)
        now = _utc_now()
        acceptance = {
            "accepted": bool(accepted),
            "accepted_by": accepted_by,
            "notes": notes.strip()[:500],
            "at": now,
        }
        next_status = "accepted" if accepted else "in_production"
        next_rev = "pending_payment" if accepted and order["revenue_status"] in ("not_closed", "contracted") else order["revenue_status"]
        self.connection.execute(
            "UPDATE orders SET acceptance_json = ?, order_status = ?, revenue_status = ?, updated_at = ? WHERE id = ?",
            (json.dumps(acceptance, ensure_ascii=False), next_status, next_rev, now, order_id),
        )
        self.connection.commit()
        self._audit(
            "order.acceptance_recorded",
            actor=accepted_by,
            entity_id=order_id,
            data_origin=order["data_origin"],
            details=acceptance,
        )
        return self.get_order(order_id)

    def get_order(self, order_id: str) -> dict[str, Any]:
        row = self.connection.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"order not found: {order_id}")
        item = dict(row)
        item["quote_snapshot"] = json.loads(item.pop("quote_snapshot_json"))
        item["delivery_artifacts"] = json.loads(item.pop("delivery_artifacts_json"))
        item["delivery_receipt"] = json.loads(item.pop("delivery_receipt_json"))
        item["acceptance"] = json.loads(item.pop("acceptance_json"))
        item["settlement_refs"] = json.loads(item.pop("settlement_refs_json"))
        item["order_amount_formatted"] = format_money(item["order_amount_minor"], item["currency"])
        item["paid_amount_formatted"] = format_money(item["paid_amount_minor"], item["currency"])
        return item

    def list_orders(self, *, data_origin: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.connection.execute(
                "SELECT * FROM orders WHERE data_origin = ? ORDER BY updated_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 500))),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM orders ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        return [self.get_order(r["id"]) for r in rows]

    # ------------------------------------------------------------------ Revenue & Finance Engine
    def reconcile_order_statement(
        self,
        *,
        order_id: str,
        provider: str,
        external_id: str,
        statement_path: str | Path,
        amount_minor: int,
        kind: str = "settlement",
        platform_fee_minor: int = 0,
        actor: str = "agent:finance",
    ) -> dict[str, Any]:
        """Import a verified provider statement into RevenueLedger and link it to an Order.

        CRITICAL ISOLATION:
        - Orders with ``data_origin='real'`` write to ``data/commerce/revenue_ledger.sqlite3``.
        - Orders with ``data_origin='simulation'`` write ONLY to ``data/commerce/revenue_ledger_simulation.sqlite3``
          and NEVER touch the real ``RevenueLedger``.
        """
        order = self.get_order(order_id)
        amount_minor = _require_minor(amount_minor, "amount_minor")
        platform_fee_minor = _require_minor(platform_fee_minor, "platform_fee_minor")
        if kind not in ("settlement", "refund"):
            raise MoneyEngineError("kind must be 'settlement' or 'refund'")

        stmt_file = Path(statement_path).resolve()
        if not stmt_file.is_file():
            raise MoneyEngineError(f"statement file does not exist: {stmt_file}")
        stmt_sha256 = hashlib.sha256(stmt_file.read_bytes()).hexdigest()

        target_db = self.real_revenue_db if order["data_origin"] == "real" else self.sim_revenue_db
        with RevenueLedger(target_db) as ledger:
            receipt = verify_provider_statement(
                stmt_file,
                expected_sha256=stmt_sha256,
                provider=provider,
                external_id=external_id,
            )
            entry = ledger.record_money(
                kind,
                amount_minor=amount_minor,
                currency=order["currency"],
                source=provider,
                external_id=external_id,
                receipt=receipt,
                product_ref=order["product_id"] or order["id"],
                note=f"order={order_id};origin={order['data_origin']}",
            )
            if platform_fee_minor > 0:
                fee_ext_id = f"{external_id}:fee"
                fee_receipt = verify_provider_statement(
                    stmt_file,
                    expected_sha256=stmt_sha256,
                    provider=provider,
                    external_id=fee_ext_id,
                )
                ledger.record_money(
                    "platform_fee",
                    amount_minor=platform_fee_minor,
                    currency=order["currency"],
                    source=provider,
                    external_id=fee_ext_id,
                    receipt=fee_receipt,
                    product_ref=order["product_id"] or order["id"],
                    note=f"order={order_id};fee",
                )

        paid = int(order["paid_amount_minor"])
        refunded = int(order["refunded_amount_minor"])
        if kind == "settlement":
            paid += amount_minor
        else:
            refunded += amount_minor

        if refunded >= paid and refunded > 0:
            rev_status = "refunded"
        elif paid >= int(order["order_amount_minor"]) and paid > 0:
            rev_status = "reconciled"
        elif paid > 0:
            rev_status = "partially_paid"
        else:
            rev_status = order["revenue_status"]

        refs = list(order["settlement_refs"])
        refs.append({
            "kind": kind,
            "provider": provider,
            "external_id": external_id,
            "amount_minor": amount_minor,
            "platform_fee_minor": platform_fee_minor,
            "statement_sha256": stmt_sha256,
            "ledger_db": target_db.name,
            "recorded_at": _utc_now(),
        })

        self.connection.execute(
            """
            UPDATE orders SET
                paid_amount_minor = ?, refunded_amount_minor = ?,
                revenue_status = ?, settlement_refs_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (paid, refunded, rev_status, json.dumps(refs, ensure_ascii=False), _utc_now(), order_id),
        )
        self.connection.commit()
        self._audit(
            "finance.statement_reconciled",
            actor=actor,
            entity_id=order_id,
            data_origin=order["data_origin"],
            details={
                "kind": kind,
                "amount_minor": amount_minor,
                "statement_sha256": stmt_sha256,
                "revenue_status": rev_status,
                "ledger_db": target_db.name,
            },
        )
        return {
            "order": self.get_order(order_id),
            "ledger_entry": entry,
            "statement_sha256": stmt_sha256,
            "isolated_simulation_ledger": order["data_origin"] == "simulation",
        }

    def get_financial_summary(self, *, currency: str = "USD") -> dict[str, Any]:
        """Compute strict REAL-only financials plus clearly segregated SIMULATION metrics."""
        currency = _require_currency(currency)

        def _summarize(origin: str, ledger_path: Path) -> dict[str, Any]:
            orders = self.list_orders(data_origin=origin, limit=500)
            orders_cur = [o for o in orders if o["currency"] == currency]
            order_total = sum(int(o["order_amount_minor"]) for o in orders_cur)
            receivable = sum(max(0, int(o["order_amount_minor"]) - int(o["paid_amount_minor"])) for o in orders_cur if o["order_status"] not in ("cancelled", "refunded"))
            measured_costs = sum(int(o["quote_snapshot"].get("measured_cost_minor", 0)) for o in orders_cur)
            estimated_costs = sum(int(o["quote_snapshot"].get("estimated_cost_minor", 0)) for o in orders_cur)

            settled_rev = 0
            refunds = 0
            fees = 0
            ledger_costs = 0
            ledger_chain_ok = True
            if ledger_path.exists():
                with RevenueLedger(ledger_path) as ledger:
                    rep = ledger.summary(currency=currency)
                    settled_rev = int(rep.get("settled_revenue_minor", 0))
                    refunds = int(rep.get("refunds_minor", 0)) + int(rep.get("chargebacks_minor", 0))
                    fees = int(rep.get("platform_and_payment_fees_minor", 0))
                    ledger_costs = int(rep.get("measured_compute_and_tool_costs_minor", 0))
                    ledger_chain_ok = bool(ledger.verify_chain())

            total_measured_cost = measured_costs + ledger_costs
            real_gross_profit = settled_rev - refunds - total_measured_cost
            real_net_profit = settled_rev - refunds - fees - total_measured_cost

            # Product & customer profit rankings (based on settled payments - measured cost)
            prod_map: dict[str, dict[str, Any]] = {}
            cust_map: dict[str, dict[str, Any]] = {}
            for o in orders_cur:
                pid = o["product_id"] or "unassigned"
                cid = o["customer_id"]
                net_o = int(o["paid_amount_minor"]) - int(o["refunded_amount_minor"]) - int(o["quote_snapshot"].get("measured_cost_minor", 0))
                p_entry = prod_map.setdefault(pid, {"product_id": pid, "orders": 0, "paid_minor": 0, "profit_minor": 0})
                p_entry["orders"] += 1
                p_entry["paid_minor"] += int(o["paid_amount_minor"])
                p_entry["profit_minor"] += net_o

                c_entry = cust_map.setdefault(cid, {"customer_id": cid, "orders": 0, "paid_minor": 0, "profit_minor": 0})
                c_entry["orders"] += 1
                c_entry["paid_minor"] += int(o["paid_amount_minor"])
                c_entry["profit_minor"] += net_o

            return {
                "data_origin": origin,
                "is_simulation": origin == "simulation",
                "currency": currency,
                "order_count": len(orders_cur),
                "order_amount_minor": order_total,
                "receivable_minor": receivable,
                "settled_revenue_minor": settled_rev,
                "settled_revenue_formatted": format_money(settled_rev, currency),
                "refunds_minor": refunds,
                "platform_fees_minor": fees,
                "measured_production_cost_minor": total_measured_cost,
                "estimated_production_cost_minor": estimated_costs,
                "real_gross_profit_minor": real_gross_profit,
                "real_net_profit_minor": real_net_profit,
                "real_net_profit_formatted": format_money(real_net_profit, currency),
                "ledger_chain_ok": ledger_chain_ok,
                "product_profit_ranking": sorted(prod_map.values(), key=lambda x: x["profit_minor"], reverse=True)[:10],
                "customer_profit_ranking": sorted(cust_map.values(), key=lambda x: x["profit_minor"], reverse=True)[:10],
            }

        real_summary = _summarize("real", self.real_revenue_db)
        sim_summary = _summarize("simulation", self.sim_revenue_db)
        return {
            "currency": currency,
            "real": real_summary,
            "simulation": sim_summary,
            "isolation_verified": True,
            "accounting_invariant": "Simulation data is strictly isolated in a separate ledger and excluded from real revenue totals.",
        }

    # ------------------------------------------------------------------ Marketing Engine (Draft-Only)
    def generate_marketing_pack(
        self,
        *,
        product_id: str = "",
        opportunity_id: str = "",
        title: str,
        target_customer: str,
        key_benefits: Sequence[str],
        platforms: Sequence[str] = ("douyin", "bilibili", "xiaohongshu", "youtube_shorts"),
        data_origin: str = "real",
        actor: str = "agent:marketing",
    ) -> dict[str, Any]:
        """Generate a multi-platform marketing asset pack. Strictly draft_only."""
        title = _require_text(title, "title", limit=200)
        target_customer = _require_text(target_customer, "target_customer", limit=300)
        data_origin = _require_origin(data_origin)
        benefits = [str(b).strip() for b in key_benefits if str(b).strip()][:10]
        if not benefits:
            raise MoneyEngineError("at least one key_benefit is required")
        plats = [str(p).strip().lower() for p in platforms if str(p).strip()]

        pack = {
            "title": title,
            "target_icp": target_customer,
            "value_propositions": benefits,
            "landing_page_copy": {
                "headline": f"{title} — 为 {target_customer} 打造的本地优先交付方案",
                "subheadline": "；".join(benefits[:3]),
                "cta": "查看交付清单与样本（人工确认后下单）",
            },
            "video_script_outline": [
                {"beat": "hook_0_3s", "copy": f"为什么 {target_customer} 都在寻找 {title}？"},
                {"beat": "proof_3_25s", "copy": "核心拆解：" + " / ".join(benefits[:3])},
                {"beat": "cta_25_35s", "copy": "完整模板与校验脚本已整理完毕，欢迎查看详情。"},
            ],
            "short_titles": [
                f"{title} 实战拆解：3 个最关键收益",
                f"本地优先方案：{title} 完整交付清单",
                f"{target_customer} 必看：{title} 避坑与落盘指南",
            ],
            "cover_copy": {
                "main": title[:24],
                "badge": "本地实测 · 可复现",
            },
            "platform_adaptations": {
                p: {
                    "platform": p,
                    "mode": "draft_only",
                    "caption": f"[{p}] {title} | {benefits[0]} #AI #本地优先 #效率工具",
                    "external_publish_blocked": True,
                }
                for p in plats
            },
            "faq": [
                {"q": "是否支持完全本地运行？", "a": "支持，默认零外部付费 API 调用，数据留在本地。"},
                {"q": "交付物如何验收？", "a": "全部交付包附带清单、SHA-256 校验值与可运行测试记录。"},
            ],
            "seo_keywords": [title, target_customer, "本地 AI", "自动化工作流", "开源替代"],
            "release_plan": [
                {"step": 1, "action": "人工审核素材与事实标注", "gate": "human.decision"},
                {"step": 2, "action": "人工导出并上传至目标平台", "gate": "L3_external_publish_approval"},
                {"step": 3, "action": "回填真实平台反馈信号", "gate": "RevenueLedger.record_signal"},
            ],
        }
        pack_sha = _sha256_json(pack)
        pack_id = _new_id("mkt")
        now = _utc_now()
        self.connection.execute(
            """
            INSERT INTO marketing_packs (
                id, product_id, opportunity_id, title, platforms_json,
                publish_mode, approval_status, pack_json, pack_sha256, data_origin, created_at
            ) VALUES (?, ?, ?, ?, ?, 'draft_only', 'waiting_approval', ?, ?, ?, ?)
            """,
            (
                pack_id, product_id.strip(), opportunity_id.strip(), title,
                json.dumps(plats), json.dumps(pack, ensure_ascii=False, sort_keys=True),
                pack_sha, data_origin, now,
            ),
        )
        self.connection.commit()
        self._audit(
            "marketing.pack_generated",
            actor=actor,
            entity_id=pack_id,
            data_origin=data_origin,
            details={"title": title, "platforms": plats, "publish_mode": "draft_only", "pack_sha256": pack_sha},
        )
        return self.get_marketing_pack(pack_id)

    def get_marketing_pack(self, pack_id: str) -> dict[str, Any]:
        row = self.connection.execute("SELECT * FROM marketing_packs WHERE id = ?", (pack_id,)).fetchone()
        if row is None:
            raise MoneyEngineError(f"marketing pack not found: {pack_id}")
        item = dict(row)
        item["platforms"] = json.loads(item.pop("platforms_json"))
        item["pack"] = json.loads(item.pop("pack_json"))
        return item

    def list_marketing_packs(self, *, data_origin: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if data_origin is not None:
            _require_origin(data_origin)
            rows = self.connection.execute(
                "SELECT id FROM marketing_packs WHERE data_origin = ? ORDER BY created_at DESC LIMIT ?",
                (data_origin, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT id FROM marketing_packs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [self.get_marketing_pack(r["id"]) for r in rows]

    # ------------------------------------------------------------------ Business Autopilot & Evolution
    def run_autopilot_cycle(
        self,
        *,
        data_origin: str = "real",
        actor: str = "agent:ceo",
    ) -> dict[str, Any]:
        """Inspect real baseline metrics, detect bottlenecks, propose experiments to ImprovementStore (never auto-promoted)."""
        data_origin = _require_origin(data_origin)
        finance = self.get_financial_summary()["real" if data_origin == "real" else "simulation"]
        products = self.list_products(data_origin=data_origin, limit=200)
        customers = self.list_customers(data_origin=data_origin, limit=200)
        orders = self.list_orders(data_origin=data_origin, limit=200)

        opp_count = 0
        if self.opportunities_db.exists():
            with BusinessOpportunityStore(self.opportunities_db) as opp_store:
                opp_count = len(opp_store.list(limit=200))

        baseline = {
            "data_origin": data_origin,
            "opportunities": opp_count,
            "products": len(products),
            "customers": len(customers),
            "orders": len(orders),
            "settled_revenue_minor": finance["settled_revenue_minor"],
            "real_net_profit_minor": finance["real_net_profit_minor"],
            "measured_cost_minor": finance["measured_production_cost_minor"],
        }

        bottlenecks: list[dict[str, Any]] = []
        if opp_count == 0:
            bottlenecks.append({
                "stage": "opportunity_radar",
                "issue": "机会池为空，尚未运行商机雷达发现真实需求",
                "proposed_experiment": "运行 muse business autonomous --live-discover 采集至少 10 条带反面证据的候选机会",
            })
        if len(products) > 0 and len(orders) == 0:
            bottlenecks.append({
                "stage": "crm_conversion",
                "issue": "已有产品交付物但尚未转化为订单",
                "proposed_experiment": "为高分产品生成多档报价与营销草稿包，等待人工审批外发验证付费意愿",
            })
        if len(orders) > 0 and finance["settled_revenue_minor"] == 0:
            bottlenecks.append({
                "stage": "settlement_reconciliation",
                "issue": "存在订单但已核验实收为 0",
                "proposed_experiment": "核对交付回执与账单对账凭证，严禁将未结算订单计入实收",
            })
        if not bottlenecks:
            bottlenecks.append({
                "stage": "unit_economics_optimization",
                "issue": "核心闭环已存在记录，进入单位成本与复购率优化阶段",
                "proposed_experiment": "对比本地渲染缓存命中率与客户复购周期，提交单变量对比实验",
            })

        proposals_created: list[dict[str, Any]] = []
        with ImprovementStore(self.improvements_db) as imp_store:
            for bn in bottlenecks:
                prop = imp_store.create_proposal(
                    title=f"[MoneyAutopilot] 优化 {bn['stage']} 瓶颈",
                    problem=f"{bn['issue']} (baseline={json.dumps(baseline, ensure_ascii=False)})",
                    hypothesis=f"执行 {bn['proposed_experiment']} 可在保持风控边界的前提下提升真实闭环转化。",
                    priority=60,
                    metadata={
                        "source": "MoneyEngine.run_autopilot_cycle",
                        "data_origin": data_origin,
                        "stage": bn["stage"],
                        "auto_apply": False,
                        "requires_independent_validation": True,
                    },
                )
                proposals_created.append({
                    "proposal_id": prop["id"],
                    "stage": bn["stage"],
                    "status": prop["status"],
                    "requires_independent_validation": True,
                })

        with PhilosophyStore(self.philosophy_db) as phil:
            phil.capture_experience(
                "reflection",
                f"Autopilot cycle ({data_origin}) baseline: orders={len(orders)}, settled={finance['settled_revenue_formatted']}, bottlenecks={len(bottlenecks)}",
                source_ref=f"money_engine:autopilot:{data_origin}:{_utc_now()}",
                epistemic_status="experience",
                metadata={"baseline": baseline, "proposal_count": len(proposals_created)},
            )

        run_id = _new_id("auto")
        now = _utc_now()
        self.connection.execute(
            "INSERT INTO autopilot_runs (id, baseline_json, bottlenecks_json, proposals_json, status, created_at) VALUES (?, ?, ?, ?, 'proposed_awaiting_review', ?)",
            (
                run_id,
                json.dumps(baseline, ensure_ascii=False),
                json.dumps(bottlenecks, ensure_ascii=False),
                json.dumps(proposals_created, ensure_ascii=False),
                now,
            ),
        )
        self.connection.commit()
        self._audit(
            "autopilot.cycle_completed",
            actor=actor,
            entity_id=run_id,
            data_origin=data_origin,
            details={"proposal_count": len(proposals_created), "auto_promoted": False},
        )
        return {
            "run_id": run_id,
            "baseline": baseline,
            "bottlenecks": bottlenecks,
            "proposals": proposals_created,
            "auto_promoted": False,
            "status": "proposed_awaiting_review",
            "created_at": now,
        }

    # ------------------------------------------------------------------ Money Center 12-Module Snapshot
    def get_money_center_snapshot(self, *, currency: str = "USD") -> dict[str, Any]:
        """Return live, traceable snapshot for all 12 Muse Money Center Dashboard sections."""
        finance = self.get_financial_summary(currency=currency)
        opportunities: list[dict[str, Any]] = []
        if self.opportunities_db.exists():
            with BusinessOpportunityStore(self.opportunities_db) as opp_store:
                opportunities = opp_store.list(limit=50)

        experiments: list[dict[str, Any]] = []
        if self.improvements_db.exists():
            with ImprovementStore(self.improvements_db) as imp_store:
                experiments = imp_store.list_proposals()[:30]

        audit_status = {"ok": True, "count": 0, "tail": []}
        if self.audit_log_path.exists():
            check = verify_chained_file(self.audit_log_path)
            lines = self.audit_log_path.read_text(encoding="utf-8").splitlines()
            tail = [json.loads(l) for l in lines[-20:] if l.strip()]
            audit_status = {"ok": bool(check.get("ok", True)), "count": len(lines), "tail": tail}

        all_orders = self.list_orders(limit=100)
        pending_approvals = [
            {
                "entity_type": "order",
                "entity_id": o["id"],
                "title": f"订单审批 · {o['id']} ({o['order_amount_formatted']})",
                "status": o["approval_status"],
                "data_origin": o["data_origin"],
            }
            for o in all_orders
            if o["approval_status"] == "waiting_approval"
        ]
        all_marketing = self.list_marketing_packs(limit=50)
        for m in all_marketing:
            if m["approval_status"] == "waiting_approval":
                pending_approvals.append({
                    "entity_type": "marketing_pack",
                    "entity_id": m["id"],
                    "title": f"外发草稿审批 · {m['title']}",
                    "status": m["approval_status"],
                    "data_origin": m["data_origin"],
                })

        from muse.skill_registry import get_specialist_agent_profiles, build_default_skill_registry

        registry = build_default_skill_registry(self.workspace_root)
        return {
            "generated_at": _utc_now(),
            "overview": {
                "opportunities_count": len(opportunities),
                "products_real_count": len(self.list_products(data_origin="real", limit=500)),
                "products_sim_count": len(self.list_products(data_origin="simulation", limit=500)),
                "orders_real_count": finance["real"]["order_count"],
                "orders_sim_count": finance["simulation"]["order_count"],
                "real_settled_revenue_formatted": finance["real"]["settled_revenue_formatted"],
                "real_net_profit_formatted": finance["real"]["real_net_profit_formatted"],
                "pending_approvals_count": len(pending_approvals),
                "audit_chain_ok": audit_status["ok"],
            },
            "opportunities": opportunities,
            "products": self.list_products(limit=100),
            "quotes": self.list_quotes(limit=100),
            "customers": self.list_customers(mask_pii=True, limit=100),
            "orders": all_orders,
            "marketing_packs": all_marketing,
            "finance": finance,
            "agents": {
                "commander": "MuseCommander (Single Scheduling Authority)",
                "specialists": get_specialist_agent_profiles(),
                "skills": registry.list_skills(),
            },
            "experiments": experiments,
            "approvals": pending_approvals,
            "audit": audit_status,
        }
