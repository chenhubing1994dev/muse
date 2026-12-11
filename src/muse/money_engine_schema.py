"""SQLite schema initialization extracted from muse.money_engine."""
from __future__ import annotations

import sqlite3


def init_money_engine_schema(connection: sqlite3.Connection) -> None:
    """Create MoneyEngine tables idempotently and commit."""
    connection.executescript(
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
    connection.commit()
