"""SQLite schema initialization and column migrations for Muse InitiativeStore.

Extracted from initiative_engine.py to separate DDL/migrations from runtime
initiative lifecycle, leasing, and state-transition logic.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable


def init_initiative_schema(
    connection: sqlite3.Connection,
    *,
    migrate_stage_checkpoints: Callable[[], None],
) -> None:
    """Create all InitiativeStore tables, indexes, triggers, and column migrations."""
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS creator_initiatives(
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            kind TEXT NOT NULL,
            creator_value TEXT NOT NULL,
            concept TEXT NOT NULL,
            first_step TEXT NOT NULL,
            expected_output TEXT NOT NULL,
            interest_signals_json TEXT NOT NULL DEFAULT '[]',
            inspiration_refs_json TEXT NOT NULL DEFAULT '[]',
            capability_gap TEXT NOT NULL DEFAULT '',
            priority INTEGER NOT NULL DEFAULT 50,
            autonomy_level TEXT NOT NULL DEFAULT 'prototype',
            status TEXT NOT NULL DEFAULT 'proposed',
            outcome TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(title,kind)
        );
        CREATE INDEX IF NOT EXISTS idx_creator_initiatives_queue
        ON creator_initiatives(status,priority DESC,created_at);
        CREATE TABLE IF NOT EXISTS initiative_feedback(
            id TEXT PRIMARY KEY,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE CASCADE,
            feedback TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('accept','revise','reject')),
            reviewer TEXT NOT NULL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL,
            evolution_cycle_id TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_feedback_timeline
        ON initiative_feedback(initiative_id,created_at,id);
        CREATE TABLE IF NOT EXISTS initiative_events(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            id TEXT NOT NULL UNIQUE,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            event_type TEXT NOT NULL CHECK(event_type IN (
                'created','status_changed','feedback_recorded','product_built'
            )),
            from_status TEXT,
            to_status TEXT,
            actor TEXT NOT NULL,
            source TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            event_key TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(initiative_id,event_key)
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_events_timeline
        ON initiative_events(initiative_id,sequence);
        CREATE TRIGGER IF NOT EXISTS initiative_events_no_update
        BEFORE UPDATE ON initiative_events
        BEGIN SELECT RAISE(ABORT,'initiative events are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_events_no_delete
        BEFORE DELETE ON initiative_events
        BEGIN SELECT RAISE(ABORT,'initiative events are append-only'); END;
        CREATE TABLE IF NOT EXISTS initiative_knowledge_links(
            id TEXT PRIMARY KEY,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            knowledge_node_id TEXT NOT NULL,
            node_type TEXT NOT NULL CHECK(node_type IN (
                'source','idea','experiment','claim','decision','failure','feedback','improvement_proposal'
            )),
            relationship TEXT NOT NULL CHECK(relationship IN (
                'related','inspired_by','supports','refutes','counter_evidence',
                'tested_by','improvement_candidate','addresses_gap'
            )),
            evolution_cycle_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(initiative_id,knowledge_node_id,relationship,evolution_cycle_id)
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_knowledge_links_timeline
        ON initiative_knowledge_links(initiative_id,created_at,id);
        CREATE TRIGGER IF NOT EXISTS initiative_knowledge_links_no_update
        BEFORE UPDATE ON initiative_knowledge_links
        BEGIN SELECT RAISE(ABORT,'initiative knowledge links are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_knowledge_links_no_delete
        BEFORE DELETE ON initiative_knowledge_links
        BEGIN SELECT RAISE(ABORT,'initiative knowledge links are append-only'); END;
    """)
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS initiative_concept_updates(
            id TEXT PRIMARY KEY,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            previous_sha256 TEXT NOT NULL,
            new_sha256 TEXT NOT NULL,
            actor TEXT NOT NULL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(initiative_id,new_sha256)
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_concept_updates_timeline
            ON initiative_concept_updates(initiative_id,created_at,id);
        CREATE TRIGGER IF NOT EXISTS initiative_concept_updates_no_update
            BEFORE UPDATE ON initiative_concept_updates
            BEGIN SELECT RAISE(ABORT,'initiative concept updates are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_concept_updates_no_delete
            BEFORE DELETE ON initiative_concept_updates
            BEGIN SELECT RAISE(ABORT,'initiative concept updates are append-only'); END;
    """)
    feedback_columns = {row["name"] for row in connection.execute("PRAGMA table_info(initiative_feedback)")}
    if "evolution_cycle_id" not in feedback_columns:
        connection.execute("ALTER TABLE initiative_feedback ADD COLUMN evolution_cycle_id TEXT NOT NULL DEFAULT ''")
    connection.commit()

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS initiative_failures(
            id TEXT PRIMARY KEY,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            failure_code TEXT NOT NULL,
            error_type TEXT NOT NULL,
            evolution_cycle_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_failures_timeline
            ON initiative_failures(initiative_id,created_at,id);
        CREATE TRIGGER IF NOT EXISTS initiative_failures_no_update
            BEFORE UPDATE ON initiative_failures
            BEGIN SELECT RAISE(ABORT,'initiative failures are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_failures_no_delete
            BEFORE DELETE ON initiative_failures
            BEGIN SELECT RAISE(ABORT,'initiative failures are append-only'); END;
    """)

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS initiative_video_attempts(
            attempt_id TEXT PRIMARY KEY,
            mode TEXT NOT NULL CHECK(mode IN ('prompt_to_video','local_assets')),
            status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed','cancelled')),
            initiative_id TEXT REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            product_id TEXT,
            version_id TEXT,
            mp4_sha256 TEXT,
            package_sha256 TEXT,
            manifest_sha256 TEXT,
            failure_code TEXT,
            error_type TEXT,
            created_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_video_attempts_status
            ON initiative_video_attempts(status,created_at);
        CREATE INDEX IF NOT EXISTS idx_video_attempts_initiative
            ON initiative_video_attempts(initiative_id,created_at);
        CREATE TABLE IF NOT EXISTS initiative_video_attempt_events(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            attempt_id TEXT NOT NULL REFERENCES initiative_video_attempts(attempt_id) ON DELETE RESTRICT,
            event_type TEXT NOT NULL CHECK(event_type IN ('queued','started','succeeded','failed','cancelled')),
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS initiative_video_attempt_events_no_update
            BEFORE UPDATE ON initiative_video_attempt_events
            BEGIN SELECT RAISE(ABORT,'video attempt events are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_video_attempt_events_no_delete
            BEFORE DELETE ON initiative_video_attempt_events
            BEGIN SELECT RAISE(ABORT,'video attempt events are append-only'); END;
        CREATE TABLE IF NOT EXISTS initiative_video_stage_checkpoints(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            attempt_id TEXT NOT NULL REFERENCES initiative_video_attempts(attempt_id) ON DELETE RESTRICT,
            dag_sha256 TEXT NOT NULL CHECK(length(dag_sha256)=64),
            batch_id TEXT NOT NULL,
            batch_fingerprint TEXT NOT NULL CHECK(length(batch_fingerprint)=64),
            step_id TEXT NOT NULL,
            stage_id TEXT NOT NULL,
            lease_epoch INTEGER NOT NULL CHECK(lease_epoch>=1),
            checkpoint_key TEXT NOT NULL,
            input_sha256 TEXT NOT NULL CHECK(length(input_sha256)=64),
            output_sha256 TEXT NOT NULL CHECK(length(output_sha256)=64),
            recipe_sha256 TEXT NOT NULL CHECK(length(recipe_sha256)=64),
            approval_task_id TEXT NOT NULL,
            worker_id TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            UNIQUE(attempt_id,dag_sha256,batch_id,step_id,lease_epoch)
        );
        CREATE INDEX IF NOT EXISTS idx_video_stage_checkpoints_timeline
            ON initiative_video_stage_checkpoints(attempt_id,dag_sha256,sequence);
        CREATE TRIGGER IF NOT EXISTS initiative_video_stage_checkpoints_no_update
            BEFORE UPDATE ON initiative_video_stage_checkpoints
            BEGIN SELECT RAISE(ABORT,'video stage checkpoints are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_video_stage_checkpoints_no_delete
            BEFORE DELETE ON initiative_video_stage_checkpoints
            BEGIN SELECT RAISE(ABORT,'video stage checkpoints are append-only'); END;
        CREATE TABLE IF NOT EXISTS initiative_video_admission_grants(
            grant_id TEXT PRIMARY KEY CHECK(length(grant_id)=32),
            grant_key TEXT NOT NULL UNIQUE CHECK(length(grant_key)=64),
            attempt_id TEXT NOT NULL REFERENCES initiative_video_attempts(attempt_id) ON DELETE RESTRICT,
            worker_id TEXT NOT NULL,
            lease_epoch INTEGER NOT NULL CHECK(lease_epoch>=1),
            lease_expires_at REAL NOT NULL,
            recipe_sha256 TEXT NOT NULL CHECK(length(recipe_sha256)=64),
            input_sha256 TEXT NOT NULL CHECK(length(input_sha256)=64),
            dag_sha256 TEXT NOT NULL CHECK(length(dag_sha256)=64),
            batch_id TEXT NOT NULL,
            batch_fingerprint TEXT NOT NULL CHECK(length(batch_fingerprint)=64),
            handler_digest TEXT NOT NULL CHECK(length(handler_digest)=64),
            resource_digest TEXT NOT NULL CHECK(length(resource_digest)=64),
            cost_digest TEXT NOT NULL CHECK(length(cost_digest)=64),
            approval_task_id TEXT NOT NULL,
            approval_event_id TEXT NOT NULL,
            approved_by TEXT NOT NULL,
            scope TEXT NOT NULL,
            role TEXT NOT NULL,
            required_capabilities_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('active','consumed','revoked','expired')),
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            consumed_at REAL,
            revoked_at REAL,
            expired_at REAL,
            revoke_reason TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_video_admission_grants_attempt
            ON initiative_video_admission_grants(attempt_id,status,expires_at);
        CREATE TABLE IF NOT EXISTS initiative_video_admission_grant_events(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            grant_id TEXT NOT NULL REFERENCES initiative_video_admission_grants(grant_id) ON DELETE RESTRICT,
            event_type TEXT NOT NULL CHECK(event_type IN ('created','consumed','revoked','expired')),
            actor TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_video_admission_grant_events_timeline
            ON initiative_video_admission_grant_events(grant_id,sequence);
        CREATE TRIGGER IF NOT EXISTS video_admission_grant_events_no_update
            BEFORE UPDATE ON initiative_video_admission_grant_events
            BEGIN SELECT RAISE(ABORT,'video admission grant events are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS video_admission_grant_events_no_delete
            BEFORE DELETE ON initiative_video_admission_grant_events
            BEGIN SELECT RAISE(ABORT,'video admission grant events are append-only'); END;
    """)
    migrate_stage_checkpoints()
    connection.execute("""CREATE INDEX IF NOT EXISTS idx_video_stage_checkpoints_step_history
        ON initiative_video_stage_checkpoints(attempt_id,dag_sha256,batch_id,step_id,lease_epoch,sequence)""")

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS initiative_performance_snapshots(
            id TEXT PRIMARY KEY,
            initiative_id TEXT NOT NULL REFERENCES creator_initiatives(id) ON DELETE RESTRICT,
            idempotency_key TEXT NOT NULL,
            platform TEXT NOT NULL CHECK(platform IN ('youtube','tiktok','douyin','instagram','facebook','bilibili','other')),
            source TEXT NOT NULL CHECK(source IN ('official_analytics','manual_entry')),
            currency TEXT NOT NULL CHECK(length(currency)=3),
            published_at TEXT,
            captured_at TEXT NOT NULL,
            source_reference TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            views INTEGER NOT NULL DEFAULT 0 CHECK(views>=0),
            likes INTEGER NOT NULL DEFAULT 0 CHECK(likes>=0),
            comments INTEGER NOT NULL DEFAULT 0 CHECK(comments>=0),
            saves INTEGER NOT NULL DEFAULT 0 CHECK(saves>=0),
            shares INTEGER NOT NULL DEFAULT 0 CHECK(shares>=0),
            cta_clicks INTEGER NOT NULL DEFAULT 0 CHECK(cta_clicks>=0),
            qualified_leads INTEGER NOT NULL DEFAULT 0 CHECK(qualified_leads>=0),
            orders INTEGER NOT NULL DEFAULT 0 CHECK(orders>=0),
            reported_revenue_minor INTEGER NOT NULL DEFAULT 0 CHECK(reported_revenue_minor>=0),
            settled_revenue_minor INTEGER NOT NULL DEFAULT 0 CHECK(settled_revenue_minor>=0),
            production_cost_minor INTEGER NOT NULL DEFAULT 0 CHECK(production_cost_minor>=0),
            three_second_retention_pct REAL CHECK(three_second_retention_pct IS NULL OR (three_second_retention_pct>=0 AND three_second_retention_pct<=100)),
            completion_rate_pct REAL CHECK(completion_rate_pct IS NULL OR (completion_rate_pct>=0 AND completion_rate_pct<=100)),
            avg_watch_seconds REAL CHECK(avg_watch_seconds IS NULL OR avg_watch_seconds>=0),
            UNIQUE(initiative_id,idempotency_key)
        );
        CREATE INDEX IF NOT EXISTS idx_initiative_performance_timeline
            ON initiative_performance_snapshots(initiative_id,captured_at,id);
        CREATE TRIGGER IF NOT EXISTS initiative_performance_no_update
            BEFORE UPDATE ON initiative_performance_snapshots
            BEGIN SELECT RAISE(ABORT,'initiative performance snapshots are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS initiative_performance_no_delete
            BEFORE DELETE ON initiative_performance_snapshots
            BEGIN SELECT RAISE(ABORT,'initiative performance snapshots are append-only'); END;
    """)

    attempt_columns = {row["name"] for row in connection.execute("PRAGMA table_info(initiative_video_attempts)")}
    performance_columns = {row["name"] for row in connection.execute("PRAGMA table_info(initiative_performance_snapshots)")}
    if "content_profile_json" not in performance_columns:
        connection.execute("ALTER TABLE initiative_performance_snapshots ADD COLUMN content_profile_json TEXT NOT NULL DEFAULT '{}'")
    connection.commit()


    if "evolution_cycle_id" not in attempt_columns:
        connection.execute("ALTER TABLE initiative_video_attempts ADD COLUMN evolution_cycle_id TEXT NOT NULL DEFAULT ''")
    for column, declaration in (
        ("worker_id", "TEXT"), ("lease_expires_at", "REAL"),
        ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
        ("cancel_requested", "INTEGER NOT NULL DEFAULT 0"),
        ("approval_task_id", "TEXT"), ("manifest_sha256", "TEXT"),
        ("recipe_sha256", "TEXT"),
    ):
        if column not in attempt_columns:
            connection.execute(f"ALTER TABLE initiative_video_attempts ADD COLUMN {column} {declaration}")
    connection.commit()
