"""Knowledge graph and enriched node view builders extracted from muse.cyber_cosmos."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def build_knowledge_graph(
    knowledge_db: str | Path | None,
    *,
    limit: int = 160,
    node_type: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    """Return a bounded read-only Research Wiki subgraph for star-map visualization."""
    from muse import cyber_cosmos as _cc
    NODE_TYPES = _cc.NODE_TYPES
    _ro_connect = _cc._ro_connect
    _safe_count = _cc._safe_count
    _safe_rows = _cc._safe_rows
    audit_database = _cc.audit_database
    record_suppressed_error = _cc.record_suppressed_error
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 250:
        raise ValueError("limit must be between 1 and 250")
    if node_type is not None:
        if not isinstance(node_type, str) or node_type not in NODE_TYPES:
            raise ValueError("invalid knowledge node_type")
    if query is not None:
        if not isinstance(query, str) or len(query) > 120:
            raise ValueError("query must be at most 120 characters")
        query = query.strip()

    conn = _ro_connect(knowledge_db)
    if conn is None:
        return {
            "configured": False,
            "totals": {
                "active_nodes": 0,
                "active_edges": 0,
                "by_type": {t: 0 for t in sorted(NODE_TYPES)},
                "by_status": {},
                "by_edge_type": {},
                "claim_evidence_total": 0,
            },
            "governance": None,
            "nodes": [],
            "edges": [],
        }

    try:
        by_type = {t: 0 for t in sorted(NODE_TYPES)}
        for row in _safe_rows(
            conn,
            "SELECT node_type, COUNT(*) AS cnt FROM knowledge_nodes WHERE deleted_at IS NULL GROUP BY node_type",
        ):
            by_type[str(row["node_type"])] = int(row["cnt"])
        by_status = {
            str(row["status"]): int(row["cnt"])
            for row in _safe_rows(
                conn,
                "SELECT status, COUNT(*) AS cnt FROM knowledge_nodes WHERE deleted_at IS NULL GROUP BY status",
            )
        }
        by_edge_type = {
            str(row["edge_type"]): int(row["cnt"])
            for row in _safe_rows(
                conn,
                "SELECT e.edge_type, COUNT(*) AS cnt FROM knowledge_edges e "
                "JOIN knowledge_nodes s ON s.id=e.source_id "
                "JOIN knowledge_nodes t ON t.id=e.target_id "
                "WHERE s.deleted_at IS NULL AND t.deleted_at IS NULL GROUP BY e.edge_type",
            )
        }
        active_nodes_total = sum(by_type.values())
        active_edges_total = sum(by_edge_type.values())
        claim_evidence_total = _safe_count(conn, "SELECT COUNT(*) FROM claim_evidence")

        # Compute node degrees across active edges only.
        degree_map: dict[str, int] = {}
        for row in _safe_rows(
            conn,
            "SELECT e.source_id, e.target_id FROM knowledge_edges e "
            "JOIN knowledge_nodes s ON s.id=e.source_id "
            "JOIN knowledge_nodes t ON t.id=e.target_id "
            "WHERE s.deleted_at IS NULL AND t.deleted_at IS NULL",
        ):
            s_id = str(row["source_id"])
            t_id = str(row["target_id"])
            degree_map[s_id] = degree_map.get(s_id, 0) + 1
            degree_map[t_id] = degree_map.get(t_id, 0) + 1

        clauses = ["deleted_at IS NULL"]
        params: list[Any] = []
        if node_type is not None:
            clauses.append("node_type = ?")
            params.append(node_type)
        where_sql = " AND ".join(clauses)
        raw_nodes = _safe_rows(
            conn,
            f"SELECT id, node_type, title, summary, status, metadata_json, updated_at FROM knowledge_nodes WHERE {where_sql}",
            tuple(params),
        )
        needle = query.casefold() if query else ""
        filtered: list[tuple[int, str, str, dict[str, Any]]] = []
        for row in raw_nodes:
            title = str(row["title"] or "")
            summary = str(row["summary"] or "")
            if needle and needle not in title.casefold() and needle not in summary.casefold():
                continue
            node_id = str(row["id"])
            degree = degree_map.get(node_id, 0)
            try:
                meta = json.loads(row["metadata_json"])
            except (TypeError, json.JSONDecodeError):
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
            updated_at = str(row["updated_at"] or "")
            filtered.append(
                (
                    degree,
                    updated_at,
                    node_id,
                    {
                        "id": node_id,
                        "node_type": str(row["node_type"]),
                        "title": title[:140],
                        "summary": summary[:360],
                        "status": str(row["status"]),
                        "updated_at": updated_at,
                        "degree": degree,
                        "epistemic_status": str(meta.get("epistemic_status", ""))[:80] if isinstance(meta.get("epistemic_status"), str) else "",
                        "review_state": str(meta.get("review_state", ""))[:80] if isinstance(meta.get("review_state"), str) else "",
                        "origin": str(meta.get("origin", ""))[:80] if isinstance(meta.get("origin"), str) else "",
                    },
                )
            )
        filtered.sort(key=lambda item: item[2])
        filtered.sort(key=lambda item: item[1], reverse=True)
        filtered.sort(key=lambda item: item[0], reverse=True)
        selected_nodes = [item[3] for item in filtered[:limit]]
        selected_ids = {item["id"] for item in selected_nodes}

        edges: list[dict[str, Any]] = []
        if selected_ids:
            for row in _safe_rows(
                conn,
                "SELECT e.id, e.source_id, e.target_id, e.edge_type "
                "FROM knowledge_edges e "
                "JOIN knowledge_nodes s ON s.id=e.source_id "
                "JOIN knowledge_nodes t ON t.id=e.target_id "
                "WHERE s.deleted_at IS NULL AND t.deleted_at IS NULL "
                "ORDER BY e.created_at DESC LIMIT 2000",
            ):
                if row["source_id"] in selected_ids and row["target_id"] in selected_ids:
                    edges.append(
                        {
                            "id": str(row["id"]),
                            "source_id": str(row["source_id"]),
                            "target_id": str(row["target_id"]),
                            "edge_type": str(row["edge_type"]),
                        }
                    )
                    if len(edges) >= 600:
                        break
    finally:
        conn.close()

    governance = None
    try:
        governance = audit_database(knowledge_db, limit=5)["summary"]
    except Exception as _muse_suppressed:
        record_suppressed_error("cyber_cosmos.py:743", _muse_suppressed)
        governance = None

    fascon_topology: dict[str, Any] | None = None
    if selected_nodes:
        try:
            from muse.fascon_core import kg_bfs_distances_fascon
            id_to_idx = {node["id"]: idx for idx, node in enumerate(selected_nodes)}
            edge_pairs = [
                (id_to_idx[edge["source_id"]], id_to_idx[edge["target_id"]])
                for edge in edges
                if edge["source_id"] in id_to_idx and edge["target_id"] in id_to_idx
            ]
            bfs = kg_bfs_distances_fascon(len(selected_nodes), 0, edge_pairs)
            if bfs is not None:
                for idx, dist in enumerate(bfs["distances"]):
                    selected_nodes[idx]["hop_distance"] = dist
                fascon_topology = {
                    "engine": "fascon-bump-arena-bfs",
                    "hub_node_id": selected_nodes[0]["id"],
                    "reachable_count": bfs["reachable_count"],
                    "max_hops": bfs["max_hops"],
                }
        except Exception:
            fascon_topology = None

    return {
        "configured": True,
        "totals": {
            "active_nodes": active_nodes_total,
            "active_edges": active_edges_total,
            "by_type": by_type,
            "by_status": by_status,
            "by_edge_type": by_edge_type,
            "claim_evidence_total": claim_evidence_total,
        },
        "governance": governance,
        "fascon_topology": fascon_topology,
        "nodes": selected_nodes,
        "edges": edges,
    }


def build_knowledge_node_enriched(knowledge_db: str | Path, node_id: str) -> dict[str, Any] | None:
    """Return bounded node detail along with direct graph neighbors and evidence summary (read-only)."""
    from muse import cyber_cosmos as _cc
    _ro_connect = _cc._ro_connect
    _safe_count = _cc._safe_count
    _safe_rows = _cc._safe_rows
    if not isinstance(node_id, str) or not re.fullmatch(r"[0-9a-f]{32}", node_id):
        raise ValueError("invalid knowledge node id")
    conn = _ro_connect(knowledge_db)
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT * FROM knowledge_nodes WHERE id=? AND deleted_at IS NULL",
            (node_id,),
        ).fetchone()
        if row is None:
            return None
        try:
            metadata = json.loads(row["metadata_json"])
        except (TypeError, json.JSONDecodeError):
            metadata = {}
        if not isinstance(metadata, dict):
            metadata = {}
        try:
            provenance = json.loads(row["provenance_json"])
        except (TypeError, json.JSONDecodeError):
            provenance = []
        if not isinstance(provenance, list):
            provenance = []
        metadata_fields = (
            "origin",
            "epistemic_status",
            "review_state",
            "decision_kind",
            "independent_review_state",
            "improvement_proposal_id",
            "source_feedback_id",
            "evolution_cycle_id",
            "review_id",
            "reviewer_id",
            "approved",
            "creator_initiative_id",
            "candidate_fingerprint",
        )
        safe_metadata = {
            key: metadata[key]
            for key in metadata_fields
            if key in metadata and isinstance(metadata[key], (str, int, float, bool, type(None)))
        }
        node = {
            "id": str(row["id"]),
            "node_type": str(row["node_type"]),
            "title": str(row["title"]),
            "summary": str(row["summary"] or "")[:2000],
            "status": str(row["status"]),
            "provenance": [str(item)[:300] for item in provenance[:30]],
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
            "metadata": safe_metadata,
        }

        neighbors: list[dict[str, Any]] = []
        out_rows = _safe_rows(
            conn,
            "SELECT e.edge_type, n.id, n.node_type, n.title, n.status "
            "FROM knowledge_edges e "
            "JOIN knowledge_nodes n ON n.id=e.target_id "
            "WHERE e.source_id=? AND n.deleted_at IS NULL "
            "ORDER BY e.created_at DESC LIMIT 12",
            (node_id,),
        )
        for item in out_rows:
            neighbors.append(
                {
                    "id": str(item["id"]),
                    "node_type": str(item["node_type"]),
                    "title": str(item["title"])[:120],
                    "status": str(item["status"]),
                    "direction": "outgoing",
                    "edge_type": str(item["edge_type"]),
                }
            )
        in_rows = _safe_rows(
            conn,
            "SELECT e.edge_type, n.id, n.node_type, n.title, n.status "
            "FROM knowledge_edges e "
            "JOIN knowledge_nodes n ON n.id=e.source_id "
            "WHERE e.target_id=? AND n.deleted_at IS NULL "
            "ORDER BY e.created_at DESC LIMIT 12",
            (node_id,),
        )
        for item in in_rows:
            neighbors.append(
                {
                    "id": str(item["id"]),
                    "node_type": str(item["node_type"]),
                    "title": str(item["title"])[:120],
                    "status": str(item["status"]),
                    "direction": "incoming",
                    "edge_type": str(item["edge_type"]),
                }
            )

        by_direction: dict[str, int] = {}
        for item in _safe_rows(
            conn,
            "SELECT direction, COUNT(*) AS cnt FROM claim_evidence WHERE claim_id=? GROUP BY direction",
            (node_id,),
        ):
            by_direction[str(item["direction"])] = int(item["cnt"])
        evidence_total = sum(by_direction.values())
        reviewed_count = _safe_count(
            conn,
            "SELECT COUNT(DISTINCT r.claim_evidence_id) FROM claim_evidence_reviews r "
            "JOIN claim_evidence e ON e.id=r.claim_evidence_id WHERE e.claim_id=?",
            (node_id,),
        )
        return {
            "node": node,
            "neighbors": neighbors[:24],
            "evidence_summary": {
                "total": evidence_total,
                "by_direction": by_direction,
                "reviewed_count": reviewed_count,
            },
        }
    finally:
        conn.close()
