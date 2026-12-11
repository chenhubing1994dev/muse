"""Source identity candidate persistence and review helpers for ResearchKnowledgeStore."""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any


def record_source_identity_candidate(
    store: Any,
    source_ref: str,
    related_source_ref: str,
    *,
    candidate_type: str,
    confidence: float,
    evidence: dict[str, Any],
    candidate_types: frozenset[str] | set[str],
) -> dict[str, Any]:
    """Persist an inferred source relationship as an unreviewed candidate only."""
    source_ref = store._text(source_ref, "source_ref", 4096)
    related_source_ref = store._text(related_source_ref, "related_source_ref", 4096)
    if candidate_type not in candidate_types:
        raise ValueError("unsupported source identity candidate type")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("candidate confidence must be between 0 and 1")
    clean_evidence = store._json_object(evidence, "evidence")
    nodes = []
    for ref in (source_ref, related_source_ref):
        row = store.connection.execute(
            "SELECT id FROM knowledge_nodes WHERE deleted_at IS NULL "
            "AND node_type='source' AND (id=? OR external_ref=?)",
            (ref, ref),
        ).fetchone()
        if row is None:
            raise ValueError("source identity candidate requires two stored source nodes")
        nodes.append(row["id"])
    if nodes[0] == nodes[1]:
        raise ValueError("source identity candidate endpoints must differ")
    candidate_id = hashlib.sha256(
        f"{nodes[0]}:{nodes[1]}:{candidate_type}".encode("utf-8")
    ).hexdigest()[:32]
    created_at = store._now()
    with store.connection:
        cursor = store.connection.execute(
            "INSERT OR IGNORE INTO source_identity_candidates("
            "id,source_node_id,related_source_node_id,candidate_type,confidence,evidence_json,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                candidate_id,
                nodes[0],
                nodes[1],
                candidate_type,
                float(confidence),
                json.dumps(clean_evidence, ensure_ascii=False, sort_keys=True),
                created_at,
            ),
        )
        if cursor.rowcount:
            store._event(
                "node",
                nodes[0],
                "source_identity_candidate_created",
                {
                    "candidate_id": candidate_id,
                    "related_source_node_id": nodes[1],
                    "candidate_type": candidate_type,
                    "confidence": float(confidence),
                    "candidate_is_not_verified": True,
                },
            )
    row = store.connection.execute(
        "SELECT * FROM source_identity_candidates WHERE id=?", (candidate_id,)
    ).fetchone()
    latest_decision = store.connection.execute(
        "SELECT decision FROM source_identity_candidate_reviews WHERE candidate_id=? "
        "ORDER BY reviewed_at DESC,id DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()
    return {
        **dict(row),
        "evidence": json.loads(row["evidence_json"]),
        "status": latest_decision["decision"] if latest_decision else "pending",
    }


def list_source_identity_candidates(
    store: Any, *, status: str = "pending", limit: int = 100
) -> list[dict[str, Any]]:
    """List pending/accepted/rejected source identity hints with their audit history."""
    if status not in {"pending", "accepted", "rejected", "all"}:
        raise ValueError("status must be pending, accepted, rejected or all")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("limit must be between 1 and 500")
    latest_decision = (
        "(SELECT decision FROM source_identity_candidate_reviews x "
        "WHERE x.candidate_id=c.id ORDER BY reviewed_at DESC,id DESC LIMIT 1)"
    )
    where = "s.deleted_at IS NULL AND r.deleted_at IS NULL"
    params: list[Any] = []
    if status != "all":
        where += f" AND COALESCE({latest_decision},'pending')=?"
        params.append(status)
    params.append(limit)
    rows = store.connection.execute(
        "SELECT c.*,s.title AS source_title,s.external_ref AS source_ref,"
        "r.title AS related_source_title,r.external_ref AS related_source_ref,"
        f"{latest_decision} AS latest_decision "
        "FROM source_identity_candidates c "
        "JOIN knowledge_nodes s ON s.id=c.source_node_id "
        "JOIN knowledge_nodes r ON r.id=c.related_source_node_id "
        f"WHERE {where} "
        "ORDER BY c.created_at DESC,c.id LIMIT ?",
        tuple(params),
    ).fetchall()
    if not rows:
        return []
    items = [dict(row) for row in rows]
    cand_ids = [str(item["id"]) for item in items]
    placeholders = ",".join("?" for _ in cand_ids)
    reviews_by_cand: dict[str, list[dict[str, Any]]] = {}
    for review in store.connection.execute(
        "SELECT * FROM source_identity_candidate_reviews "
        f"WHERE candidate_id IN ({placeholders}) ORDER BY reviewed_at,id",
        cand_ids,
    ):
        review_dict = dict(review)
        reviews_by_cand.setdefault(str(review_dict["candidate_id"]), []).append(review_dict)
    result = []
    for item in items:
        raw_evidence = item.pop("evidence_json")
        item["evidence"] = {} if raw_evidence == "{}" else json.loads(raw_evidence)
        item["status"] = item.pop("latest_decision") or "pending"
        item["reviews"] = reviews_by_cand.get(str(item["id"]), [])
        result.append(item)
    return result


def review_source_identity_candidate(
    store: Any,
    candidate_id: str,
    *,
    reviewer_id: str,
    decision: str,
    rationale: str,
    source_relationships: frozenset[str] | set[str],
) -> dict[str, Any]:
    """Append an explicit review; accepted supported types also enter reviewed lineage."""
    candidate_id = store._text(candidate_id, "candidate_id", 128)
    reviewer_id = store._text(reviewer_id, "reviewer_id", 120)
    rationale = store._text(rationale, "rationale", 1600)
    if decision not in {"accepted", "rejected"}:
        raise ValueError("candidate decision must be accepted or rejected")
    candidate = store.connection.execute(
        "SELECT * FROM source_identity_candidates WHERE id=?", (candidate_id,)
    ).fetchone()
    if candidate is None:
        raise ValueError("source identity candidate does not exist")
    review = {
        "id": uuid.uuid4().hex,
        "candidate_id": candidate_id,
        "reviewer_id": reviewer_id,
        "decision": decision,
        "rationale": rationale,
        "reviewed_at": store._now(),
    }
    with store.connection:
        store.connection.execute(
            "INSERT INTO source_identity_candidate_reviews(id,candidate_id,reviewer_id,decision,rationale,reviewed_at) "
            "VALUES(?,?,?,?,?,?)",
            (review["id"], candidate_id, reviewer_id, decision, rationale, review["reviewed_at"]),
        )
        store._event(
            "node",
            candidate["source_node_id"],
            "source_identity_candidate_reviewed",
            {
                **review,
                "candidate_type": candidate["candidate_type"],
            },
        )
        if decision == "accepted" and candidate["candidate_type"] in source_relationships:
            confidence = float(candidate["confidence"])
            level = "high" if confidence >= 0.85 else "moderate" if confidence >= 0.65 else "low"
            store.record_source_relationship(
                candidate["source_node_id"],
                candidate["related_source_node_id"],
                relationship=candidate["candidate_type"],
                reviewer_id=reviewer_id,
                basis=f"Accepted source identity candidate: {rationale}",
                confidence=level,
            )
    return review
