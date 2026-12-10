"""SQLite schema initialization and version migrations for ResearchKnowledgeStore.

Extracted from research_knowledge.py to keep DDL and schema upgrade logic
cleanly separated from graph queries, search, and wiki audit operations.
"""
from __future__ import annotations

import sqlite3


def init_research_knowledge_schema(
    connection: sqlite3.Connection,
    *,
    schema_version: int,
) -> None:
    """Initialize tables, indexes, triggers, and run schema migrations."""
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS research_knowledge_meta (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS knowledge_nodes (
            id TEXT PRIMARY KEY,
            node_type TEXT NOT NULL CHECK(node_type IN
                ('source','idea','experiment','claim','decision','failure')),
            natural_key TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            external_ref TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            provenance_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_nodes_type_status
            ON knowledge_nodes(node_type, status, updated_at);
        CREATE INDEX IF NOT EXISTS idx_knowledge_nodes_external_ref
            ON knowledge_nodes(external_ref);
        CREATE TABLE IF NOT EXISTS knowledge_edges (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            target_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            edge_type TEXT NOT NULL CHECK(edge_type IN
                ('supports','refutes','relates','inspired_by','contradicts',
                 'supersedes','tested_by','addresses_gap','alternative')),
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            UNIQUE(source_id, target_id, edge_type),
            CHECK(source_id <> target_id)
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_edges_target
            ON knowledge_edges(target_id, edge_type);
        CREATE TABLE IF NOT EXISTS claim_evidence (
            id TEXT PRIMARY KEY,
            claim_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            source_node_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            direction TEXT NOT NULL CHECK(direction IN
                ('support_search_candidate','counter_search_candidate','context_candidate')),
            evidence_type TEXT NOT NULL,
            quality TEXT NOT NULL CHECK(quality IN
                ('unassessed','very_low','low','moderate','high')),
            independence TEXT NOT NULL CHECK(independence IN
                ('unassessed','independent','dependent','unclear')),
            search_query TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(claim_id,source_node_id,direction,search_query)
        );
        CREATE INDEX IF NOT EXISTS idx_claim_evidence_claim
            ON claim_evidence(claim_id,created_at);
        CREATE TRIGGER IF NOT EXISTS claim_evidence_no_update
            BEFORE UPDATE ON claim_evidence BEGIN
                SELECT RAISE(ABORT, 'claim evidence is append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS claim_evidence_no_delete
            BEFORE DELETE ON claim_evidence BEGIN
                SELECT RAISE(ABORT, 'claim evidence is append-only');
            END;
        CREATE TABLE IF NOT EXISTS source_relationships (
            id TEXT PRIMARY KEY,
            source_node_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            related_source_node_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            relationship TEXT NOT NULL CHECK(relationship IN
                ('cites','derived_from','syndicated_from','same_publisher',
                 'same_ownership','independent_of','related')),
            confidence TEXT NOT NULL CHECK(confidence IN
                ('unassessed','low','moderate','high')),
            basis TEXT NOT NULL,
            reviewer_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            CHECK(source_node_id <> related_source_node_id)
        );
        CREATE INDEX IF NOT EXISTS idx_source_relationships_source
            ON source_relationships(source_node_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_source_relationships_related
            ON source_relationships(related_source_node_id,created_at);
        CREATE TRIGGER IF NOT EXISTS source_relationships_no_update
            BEFORE UPDATE ON source_relationships BEGIN
                SELECT RAISE(ABORT, 'source relationships are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS source_relationships_no_delete
            BEFORE DELETE ON source_relationships BEGIN
                SELECT RAISE(ABORT, 'source relationships are append-only');
            END;
        CREATE TABLE IF NOT EXISTS claim_evidence_reviews (
            id TEXT PRIMARY KEY,
            claim_evidence_id TEXT NOT NULL REFERENCES claim_evidence(id),
            reviewer_id TEXT NOT NULL,
            verdict TEXT NOT NULL CHECK(verdict IN
                ('supports','refutes','mentions','insufficient')),
            quality TEXT NOT NULL CHECK(quality IN
                ('unassessed','very_low','low','moderate','high')),
            independence TEXT NOT NULL CHECK(independence IN
                ('unassessed','independent','dependent','unclear')),
            rationale TEXT NOT NULL,
            reviewed_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_claim_evidence_reviews_item
            ON claim_evidence_reviews(claim_evidence_id,reviewed_at);
        CREATE TRIGGER IF NOT EXISTS claim_evidence_reviews_no_update
            BEFORE UPDATE ON claim_evidence_reviews BEGIN
                SELECT RAISE(ABORT, 'claim evidence reviews are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS claim_evidence_reviews_no_delete
            BEFORE DELETE ON claim_evidence_reviews BEGIN
                SELECT RAISE(ABORT, 'claim evidence reviews are append-only');
            END;
        CREATE TABLE IF NOT EXISTS claim_evidence_review_citations (
            id TEXT PRIMARY KEY,
            review_id TEXT NOT NULL REFERENCES claim_evidence_reviews(id),
            source_url TEXT NOT NULL,
            source_sha256 TEXT NOT NULL CHECK(length(source_sha256)=64),
            excerpt TEXT NOT NULL,
            start_char INTEGER NOT NULL CHECK(start_char >= 0),
            end_char INTEGER NOT NULL CHECK(end_char > start_char),
            excerpt_sha256 TEXT NOT NULL CHECK(length(excerpt_sha256)=64),
            fetched_at TEXT NOT NULL,
            content_type TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_review_citations_review
            ON claim_evidence_review_citations(review_id);
        CREATE TRIGGER IF NOT EXISTS claim_evidence_review_citations_no_update
            BEFORE UPDATE ON claim_evidence_review_citations BEGIN
                SELECT RAISE(ABORT, 'review citations are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS claim_evidence_review_citations_no_delete
            BEFORE DELETE ON claim_evidence_review_citations BEGIN
                SELECT RAISE(ABORT, 'review citations are append-only');
            END;
        CREATE TABLE IF NOT EXISTS source_identity_candidates (
            id TEXT PRIMARY KEY,
            source_node_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            related_source_node_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
            candidate_type TEXT NOT NULL CHECK(candidate_type IN
                ('canonical_equivalent','same_publisher','same_author','cites','derived_from')),
            confidence REAL NOT NULL CHECK(confidence >= 0 AND confidence <= 1),
            evidence_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(source_node_id,related_source_node_id,candidate_type),
            CHECK(source_node_id <> related_source_node_id)
        );
        CREATE INDEX IF NOT EXISTS idx_source_identity_candidates_source
            ON source_identity_candidates(source_node_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_source_identity_candidates_related
            ON source_identity_candidates(related_source_node_id,created_at);
        CREATE TRIGGER IF NOT EXISTS source_identity_candidates_no_update
            BEFORE UPDATE ON source_identity_candidates BEGIN
                SELECT RAISE(ABORT, 'source identity candidates are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS source_identity_candidates_no_delete
            BEFORE DELETE ON source_identity_candidates BEGIN
                SELECT RAISE(ABORT, 'source identity candidates are append-only');
            END;
        CREATE TABLE IF NOT EXISTS source_identity_candidate_reviews (
            id TEXT PRIMARY KEY,
            candidate_id TEXT NOT NULL REFERENCES source_identity_candidates(id),
            reviewer_id TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected')),
            rationale TEXT NOT NULL,
            reviewed_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_source_identity_candidate_reviews
            ON source_identity_candidate_reviews(candidate_id,reviewed_at);
        CREATE TRIGGER IF NOT EXISTS source_identity_candidate_reviews_no_update
            BEFORE UPDATE ON source_identity_candidate_reviews BEGIN
                SELECT RAISE(ABORT, 'source identity candidate reviews are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS source_identity_candidate_reviews_no_delete
            BEFORE DELETE ON source_identity_candidate_reviews BEGIN
                SELECT RAISE(ABORT, 'source identity candidate reviews are append-only');
            END;
        CREATE TABLE IF NOT EXISTS knowledge_events (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL UNIQUE,
            entity_type TEXT NOT NULL CHECK(entity_type IN ('node','edge','task')),
            entity_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_events_entity
            ON knowledge_events(entity_type, entity_id, sequence);
        CREATE TRIGGER IF NOT EXISTS knowledge_events_no_update
            BEFORE UPDATE ON knowledge_events BEGIN
                SELECT RAISE(ABORT, 'knowledge events are append-only');
            END;
        CREATE TRIGGER IF NOT EXISTS knowledge_events_no_delete
            BEFORE DELETE ON knowledge_events BEGIN
                SELECT RAISE(ABORT, 'knowledge events are append-only');
            END;
    """)
    connection.execute(
        "INSERT OR IGNORE INTO research_knowledge_meta(key,value) VALUES('schema_version',?)",
        (str(schema_version),),
    )
    version = connection.execute(
        "SELECT value FROM research_knowledge_meta WHERE key='schema_version'"
    ).fetchone()["value"]

    if version in {"1", "2", "3", "4"}:
        with connection:
            edge_schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='knowledge_edges'"
            ).fetchone()
            if edge_schema is not None and "'alternative'" not in str(edge_schema["sql"]):
                connection.execute("ALTER TABLE knowledge_edges RENAME TO knowledge_edges_legacy")
                connection.execute("""
                    CREATE TABLE knowledge_edges (
                        id TEXT PRIMARY KEY,
                        source_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
                        target_id TEXT NOT NULL REFERENCES knowledge_nodes(id),
                        edge_type TEXT NOT NULL CHECK(edge_type IN
                            ('supports','refutes','relates','inspired_by','contradicts',
                             'supersedes','tested_by','addresses_gap','alternative')),
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        UNIQUE(source_id, target_id, edge_type),
                        CHECK(source_id <> target_id)
                    )
                """)
                connection.execute(
                    "INSERT INTO knowledge_edges(id,source_id,target_id,edge_type,metadata_json,created_at) "
                    "SELECT id,source_id,target_id,edge_type,metadata_json,created_at FROM knowledge_edges_legacy"
                )
                connection.execute("DROP TABLE knowledge_edges_legacy")
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_knowledge_edges_target ON knowledge_edges(target_id,edge_type)"
                )
            connection.execute(
                "UPDATE research_knowledge_meta SET value=? WHERE key='schema_version'",
                (str(schema_version),),
            )
        version = str(schema_version)
    if version != str(schema_version):
        connection.close()
        raise RuntimeError(f"unsupported research knowledge schema version: {version}")
    connection.commit()
