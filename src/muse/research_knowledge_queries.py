"""Read-only claim evidence, coverage, dossier, and lexical/graph context queries for ResearchKnowledgeStore."""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

_SEARCH_TOKEN_RE = re.compile(r"[a-z0-9_]+|[\u3400-\u9fff]")

CLAIM_EVIDENCE_DIRECTIONS = frozenset({
    "support_search_candidate", "counter_search_candidate", "context_candidate",
})
EVIDENCE_QUALITY_LEVELS = frozenset({"unassessed", "very_low", "low", "moderate", "high"})
SOURCE_INDEPENDENCE_LEVELS = frozenset({"unassessed", "independent", "dependent", "unclear"})
EVIDENCE_REVIEW_VERDICTS = frozenset({"supports", "refutes", "mentions", "insufficient"})


def list_claim_evidence(store: Any, claim_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
    """Return claim evidence items with hydrated reviews, citations, freshness, and source relationships."""
    claim_id = store._text(claim_id, "claim_id", 128)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    rows = store.connection.execute(
        "SELECT e.*,s.title AS source_title,s.external_ref AS source_ref,"
        "s.metadata_json AS source_metadata_json "
        "FROM claim_evidence e JOIN knowledge_nodes s ON s.id=e.source_node_id "
        "WHERE e.claim_id=? AND s.deleted_at IS NULL "
        "ORDER BY e.created_at DESC,e.id LIMIT ?",
        (claim_id, limit),
    ).fetchall()
    if not rows:
        return []
    items = [dict(row) for row in rows]
    evidence_ids = [str(item["id"]) for item in items]
    source_node_ids = list(dict.fromkeys(str(item["source_node_id"]) for item in items))

    ev_placeholders = ",".join("?" for _ in evidence_ids)
    reviews_by_ev: dict[str, list[dict[str, Any]]] = {}
    review_ids: list[str] = []
    rev_to_ev: dict[str, str] = {}
    for review in store.connection.execute(
        "SELECT * FROM claim_evidence_reviews "
        f"WHERE claim_evidence_id IN ({ev_placeholders}) ORDER BY reviewed_at,id",
        evidence_ids,
    ):
        review_dict = dict(review)
        ev_id = str(review_dict["claim_evidence_id"])
        rev_id = str(review_dict["id"])
        reviews_by_ev.setdefault(ev_id, []).append(review_dict)
        review_ids.append(rev_id)
        rev_to_ev[rev_id] = ev_id

    citations_by_review: dict[str, list[dict[str, Any]]] = {}
    ev_ids_with_citations: list[str] = []
    ev_ids_with_citations_seen: set[str] = set()
    if review_ids:
        for start in range(0, len(review_ids), 900):
            chunk = review_ids[start:start + 900]
            cit_placeholders = ",".join("?" for _ in chunk)
            for citation in store.connection.execute(
                "SELECT id,review_id,source_url,source_sha256,excerpt,start_char,end_char,"
                "excerpt_sha256,fetched_at,content_type FROM claim_evidence_review_citations "
                f"WHERE review_id IN ({cit_placeholders}) ORDER BY created_at,id",
                chunk,
            ):
                citation_dict = dict(citation)
                rev_id = str(citation_dict["review_id"])
                citations_by_review.setdefault(rev_id, []).append(citation_dict)
                ev_id = rev_to_ev.get(rev_id)
                if ev_id and ev_id not in ev_ids_with_citations_seen:
                    ev_ids_with_citations_seen.add(ev_id)
                    ev_ids_with_citations.append(ev_id)

    freshness_by_ev_cit: dict[tuple[str, Any], dict[str, Any]] = {}
    if ev_ids_with_citations:
        f_placeholders = ",".join("?" for _ in ev_ids_with_citations)
        seen_per_ev: dict[str, int] = {}
        for freshness_row in store.connection.execute(
            "SELECT entity_id,payload_json,created_at FROM knowledge_events "
            f"WHERE entity_type='task' AND entity_id IN ({f_placeholders}) "
            "AND event_type='citation_freshness_checked' ORDER BY sequence DESC",
            ev_ids_with_citations,
        ):
            ev_id = str(freshness_row["entity_id"])
            cnt = seen_per_ev.get(ev_id, 0)
            if cnt >= 100:
                continue
            seen_per_ev[ev_id] = cnt + 1
            freshness = json.loads(freshness_row["payload_json"])
            cit_id = freshness.get("citation_id")
            if cit_id is not None and (ev_id, cit_id) not in freshness_by_ev_cit:
                freshness_by_ev_cit[(ev_id, cit_id)] = {
                    **freshness, "recorded_at": freshness_row["created_at"],
                }

    src_placeholders = ",".join("?" for _ in source_node_ids)
    rel_out_by_src: dict[str, list[dict[str, Any]]] = {}
    for relation in store.connection.execute(
        "SELECT r.*,n.external_ref AS related_source_ref,n.title AS related_source_title "
        "FROM source_relationships r JOIN knowledge_nodes n "
        f"ON n.id=r.related_source_node_id WHERE r.source_node_id IN ({src_placeholders})",
        source_node_ids,
    ):
        rel_dict = dict(relation)
        rel_out_by_src.setdefault(str(rel_dict["source_node_id"]), []).append(rel_dict)
    rel_in_by_src: dict[str, list[dict[str, Any]]] = {}
    for relation in store.connection.execute(
        "SELECT r.*,n.external_ref AS related_source_ref,n.title AS related_source_title "
        "FROM source_relationships r JOIN knowledge_nodes n "
        f"ON n.id=r.source_node_id WHERE r.related_source_node_id IN ({src_placeholders})",
        source_node_ids,
    ):
        rel_dict = dict(relation)
        rel_in_by_src.setdefault(str(rel_dict["related_source_node_id"]), []).append(rel_dict)

    result = []
    for item in items:
        raw_sm = item.pop("source_metadata_json")
        item["source_metadata"] = {} if raw_sm == "{}" else json.loads(raw_sm)
        ev_id = str(item["id"])
        reviews = reviews_by_ev.get(ev_id, [])
        for review in reviews:
            citations = citations_by_review.get(str(review["id"]), [])
            for citation in citations:
                citation["freshness"] = freshness_by_ev_cit.get((ev_id, citation["id"]))
            review["citations"] = citations
        item["reviews"] = reviews
        latest_review = reviews[-1] if reviews else None
        item["latest_review"] = latest_review
        item["latest_verdict"] = latest_review["verdict"] if latest_review else None
        item["effective_quality"] = latest_review["quality"] if latest_review else item["quality"]
        item["effective_independence"] = latest_review["independence"] if latest_review else item["independence"]
        sid = str(item["source_node_id"])
        item["source_relationships"] = rel_out_by_src.get(sid, []) + rel_in_by_src.get(sid, [])
        result.append(item)
    return result


def claim_evidence_coverage(store: Any, claim_id: str, *, source_limit: int = 32) -> dict[str, Any]:
    """Summarize evidence coverage and integrity signals without assigning credibility scores."""
    claim_id = store._text(claim_id, "claim_id", 128)
    if isinstance(source_limit, bool) or not isinstance(source_limit, int) or not 1 <= source_limit <= 32:
        raise ValueError("source_limit must be between 1 and 32")
    claim = store.get_node(claim_id)
    if claim is None or claim["node_type"] != "claim":
        raise ValueError("claim_id must identify an active claim node")
    rows = store.connection.execute(
        "SELECT e.id,e.direction,e.evidence_type,e.quality,e.independence,e.source_node_id,"
        "s.external_ref,s.metadata_json,"
        "(SELECT r.verdict FROM claim_evidence_reviews r WHERE r.claim_evidence_id=e.id "
        "ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1) AS reviewed_verdict,"
        "(SELECT r.quality FROM claim_evidence_reviews r WHERE r.claim_evidence_id=e.id "
        "ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1) AS reviewed_quality,"
        "(SELECT r.independence FROM claim_evidence_reviews r WHERE r.claim_evidence_id=e.id "
        "ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1) AS reviewed_independence,"
        "(SELECT r.reviewer_id FROM claim_evidence_reviews r WHERE r.claim_evidence_id=e.id "
        "ORDER BY r.reviewed_at DESC,r.id DESC LIMIT 1) AS reviewer_id,"
        "(SELECT count(DISTINCT r.verdict) FROM claim_evidence_reviews r WHERE r.claim_evidence_id=e.id) AS verdict_variants "
        "FROM claim_evidence e JOIN knowledge_nodes s ON s.id=e.source_node_id "
        "WHERE e.claim_id=? AND s.deleted_at IS NULL ORDER BY e.created_at,e.id",
        (claim_id,),
    ).fetchall()
    direction_counts = {item: 0 for item in CLAIM_EVIDENCE_DIRECTIONS}
    quality_counts = {item: 0 for item in EVIDENCE_QUALITY_LEVELS}
    independence_counts = {item: 0 for item in SOURCE_INDEPENDENCE_LEVELS}
    verdict_counts = {item: 0 for item in EVIDENCE_REVIEW_VERDICTS}
    reviewer_ids: set[str] = set()
    reviewed_count = 0
    review_conflict_count = 0
    reviewed_support_sources: set[str] = set()
    reviewed_refute_sources: set[str] = set()
    source_rows: dict[str, dict[str, Any]] = {}
    for row in rows:
        direction_counts[row["direction"]] = direction_counts.get(row["direction"], 0) + 1
        quality = row["reviewed_quality"] or row["quality"] or "unassessed"
        independence = row["reviewed_independence"] or row["independence"] or "unassessed"
        quality_counts[quality] = quality_counts.get(quality, 0) + 1
        independence_counts[independence] = independence_counts.get(independence, 0) + 1
        if row["reviewed_verdict"]:
            reviewed_count += 1
            verdict_counts[row["reviewed_verdict"]] = verdict_counts.get(row["reviewed_verdict"], 0) + 1
            if row["reviewed_verdict"] == "supports":
                reviewed_support_sources.add(row["source_node_id"])
            elif row["reviewed_verdict"] == "refutes":
                reviewed_refute_sources.add(row["source_node_id"])
        if row["reviewer_id"]:
            reviewer_ids.add(row["reviewer_id"])
        if int(row["verdict_variants"] or 0) > 1:
            review_conflict_count += 1
        if row["source_node_id"] not in source_rows:
            source_rows[row["source_node_id"]] = {
                "source_ref": row["external_ref"] or row["source_node_id"],
                "metadata": json.loads(row["metadata_json"] or "{}"),
            }

    integrity = {
        "content_hash_present_count": 0,
        "nontrivial_content_count": 0,
        "https_count": 0,
        "publication_date_parsed_count": 0,
        "publication_date_missing_count": 0,
        "publication_date_unparseable_count": 0,
        "publication_date_future_count": 0,
        "publication_date_unknown_count": 0,
    }
    hosts: set[str] = set()
    registrable_domains: set[str] = set()
    for source in source_rows.values():
        metadata = source["metadata"]
        identity = metadata.get("source_identity") if isinstance(metadata.get("source_identity"), dict) else {}
        signals = metadata.get("source_signals") if isinstance(metadata.get("source_signals"), dict) else {}
        content_hash = metadata.get("content_hash") or metadata.get("sha256")
        if isinstance(content_hash, str) and re.fullmatch(r"[0-9a-fA-F]{64}", content_hash):
            integrity["content_hash_present_count"] += 1
        chars = metadata.get("chars")
        if isinstance(chars, int) and not isinstance(chars, bool) and chars >= 200:
            integrity["nontrivial_content_count"] += 1
        elif signals.get("content_nontrivial") is True:
            integrity["nontrivial_content_count"] += 1
        if signals.get("https") is True or str(source["source_ref"]).casefold().startswith("https://"):
            integrity["https_count"] += 1
        publication = signals.get("publication_date") if isinstance(signals.get("publication_date"), dict) else {}
        publication_status = publication.get("status")
        if publication_status not in {"parsed", "missing", "unparseable", "future"}:
            publication_status = "unknown"
        integrity[f"publication_date_{publication_status}_count"] += 1
        hostname = identity.get("hostname")
        if isinstance(hostname, str) and hostname.strip():
            hosts.add(hostname.casefold().rstrip("."))
        registrable = identity.get("registrable_domain")
        if isinstance(registrable, str) and registrable.strip():
            registrable_domains.add(registrable.casefold().rstrip("."))

    source_refs = [item["source_ref"] for item in list(source_rows.values())[:source_limit]]
    lineage = store.source_lineage_snapshot(source_refs) if source_refs else store.source_lineage_snapshot(())
    if reviewed_support_sources and reviewed_refute_sources:
        evidence_conflict_state = "contested"
    elif reviewed_support_sources:
        evidence_conflict_state = "support_only"
    elif reviewed_refute_sources:
        evidence_conflict_state = "refute_only"
    else:
        evidence_conflict_state = "no_directional_reviews"
    explicit_independent_pairs = {
        tuple(sorted((item["source_node_id"], item["related_source_node_id"])))
        for item in lineage.get("reviewed_relationships", [])
        if item["relationship"] == "independent_of"
    }
    independent_cross_verdict_pair_count = sum(
        1 for support_id in reviewed_support_sources
        for refute_id in reviewed_refute_sources
        if tuple(sorted((support_id, refute_id))) in explicit_independent_pairs
    )
    evidence_count = len(rows)
    support_count = direction_counts.get("support_search_candidate", 0)
    counter_count = direction_counts.get("counter_search_candidate", 0)
    if evidence_count == 0:
        coverage_state = "no_evidence"
    elif support_count and counter_count:
        coverage_state = "both_search_directions_present"
    elif support_count:
        coverage_state = "counter_search_missing"
    elif counter_count:
        coverage_state = "support_search_missing"
    else:
        coverage_state = "both_search_directions_missing"
    unassessed_quality = quality_counts.get("unassessed", 0)
    quality_state = (
        "unassessed" if evidence_count == 0 or unassessed_quality == evidence_count
        else "partially_assessed" if unassessed_quality else "assessed"
    )
    review_state = (
        "unassessed" if evidence_count == 0 or reviewed_count == 0
        else "reviewed" if reviewed_count == evidence_count else "partially_reviewed"
    )
    return {
        "evidence_count": evidence_count,
        "source_count": len(source_rows),
        "direction_counts": direction_counts,
        "both_support_and_counter_present": bool(support_count and counter_count),
        "coverage_state": coverage_state,
        "reviewed_evidence_count": reviewed_count,
        "unreviewed_evidence_count": evidence_count - reviewed_count,
        "review_verdict_counts": verdict_counts,
        "reviewer_count": len(reviewer_ids),
        "review_conflict_count": review_conflict_count,
        "evidence_conflict_state": evidence_conflict_state,
        "reviewed_support_source_count": len(reviewed_support_sources),
        "reviewed_refute_source_count": len(reviewed_refute_sources),
        "explicit_independent_cross_verdict_pair_count": independent_cross_verdict_pair_count,
        "conflict_requires_human_resolution": evidence_conflict_state == "contested",
        "review_coverage_state": review_state,
        "quality_counts": quality_counts,
        "quality_assessment_state": quality_state,
        "independence_counts": independence_counts,
        "independence_assessment": lineage.get("independence_assessment", "unassessed"),
        "source_integrity_signals": integrity,
        "distinct_host_count": len(hosts),
        "heuristic_registrable_domain_count": len(registrable_domains),
        "domain_grouping_is_ownership_proof": False,
        "source_lineage": lineage,
        "source_lineage_truncated": len(source_rows) > source_limit,
        "overall_quality": "not_automatically_scored",
        "retrieval_direction_is_not_evidence_verdict": True,
        "interpretation": (
            "这些计数用于发现证据覆盖与资料完整性缺口，不构成来源信誉或主张置信度评分；"
            "域名分组不是所有权证明，未发现依赖关系不等于已证明来源独立。"
        ),
    }


def claim_dossier(store: Any, claim_id: str, *, evidence_limit: int = 12) -> dict[str, Any]:
    """Return the original claim, traceable evidence candidates and review history."""
    claim_id = store._text(claim_id, "claim_id", 128)
    if isinstance(evidence_limit, bool) or not isinstance(evidence_limit, int) or not 1 <= evidence_limit <= 100:
        raise ValueError("evidence_limit must be between 1 and 100")
    claim = store.get_node(claim_id)
    if claim is None or claim["node_type"] != "claim":
        raise ValueError("claim_id must identify an active claim node")
    metadata = claim["metadata"]
    evidence = store.list_claim_evidence(claim_id, limit=evidence_limit)
    counts = {direction: 0 for direction in CLAIM_EVIDENCE_DIRECTIONS}
    for row in store.connection.execute(
        "SELECT direction,count(*) AS total FROM claim_evidence "
        "WHERE claim_id=? GROUP BY direction", (claim_id,),
    ):
        counts[row["direction"]] = row["total"]

    history = []
    for event in reversed(store.list_events(entity_id=claim_id, limit=500)):
        if event["event_type"] != "claim_review_recorded":
            continue
        payload = event["payload"]
        history.append({
            "sequence": event["sequence"],
            "created_at": event["created_at"],
            "reviewer_id": payload.get("reviewer_id", ""),
            "verdict": payload.get("verdict", "insufficient"),
            "rationale": payload.get("rationale", ""),
            "confidence_level": payload.get("confidence_level", "unassessed"),
            "confidence_basis": payload.get(
                "confidence_basis", "legacy_or_unspecified_reviewer_assessment"
            ),
            "evidence_refs": payload.get("evidence_refs", []),
        })
    latest = history[-1] if history else {}
    original_source = metadata.get("original_claim_source")
    if not isinstance(original_source, str) or not original_source.strip():
        original_source = None
    return {
        "claim_id": claim_id,
        "title": claim["title"],
        "original_claim": metadata.get("original_claim") or claim["summary"],
        "original_source": original_source,
        "related_source_refs": claim["provenance"],
        "claim_status": claim["status"],
        "epistemic_status": metadata.get("epistemic_status", "unspecified"),
        "evidence": evidence,
        "evidence_counts": counts,
        "evidence_coverage": store.claim_evidence_coverage(claim_id),
        "confidence": {
            "level": latest.get("confidence_level", "unassessed"),
            "reviewer_id": latest.get("reviewer_id"),
            "basis": latest.get("confidence_basis", "not_assessed"),
            "automatic_scoring": False,
        },
        "confidence_history": history,
        "retrieval_direction_is_not_evidence_verdict": True,
    }


def search_context(store: Any, query: str, *, limit: int = 8) -> list[dict[str, Any]]:
    """Retrieve lexical matches plus a bounded one-hop graph neighborhood."""
    query = store._text(query, "query", 2000)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    findall = _SEARCH_TOKEN_RE.findall
    tokens = set(findall(query.casefold()))
    if not tokens:
        return []
    token_tuple = tuple(tokens)
    inv_len = 1.0 / len(tokens)

    rows = store.connection.execute(
        "SELECT id, node_type, title, summary, external_ref, status, "
        "metadata_json, provenance_json, created_at, updated_at "
        "FROM knowledge_nodes WHERE deleted_at IS NULL "
        "ORDER BY updated_at DESC, id ASC LIMIT 500"
    ).fetchall()

    ranked: list[tuple[float, str, Any, dict[str, Any]]] = []
    rows_by_id: dict[str, Any] = {}
    for row in rows:
        rows_by_id[row["id"]] = row
        meta_json = row["metadata_json"]
        if "\\u" not in meta_json:
            raw_blob = f"{row['title']} {row['summary']} {meta_json}".casefold()
            if not any(tok in raw_blob for tok in token_tuple):
                continue
        metadata = json.loads(meta_json)
        searchable = " ".join((
            row["title"],
            row["summary"],
            metadata.get("original_claim", ""),
            metadata.get("signature", ""),
            metadata.get("reason_to_avoid", ""),
        )).casefold()
        if not any(tok in searchable for tok in token_tuple):
            continue
        candidate = set(findall(searchable))
        hits = len(tokens & candidate)
        if hits > 0:
            ranked.append((hits * inv_len, row["updated_at"], row, metadata))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    lexical_budget = max(1, limit // 2) if ranked else 0

    def _hydrate(row: Any, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "id": row["id"],
            "node_type": row["node_type"],
            "title": row["title"],
            "summary": row["summary"],
            "external_ref": row["external_ref"],
            "status": row["status"],
            "metadata": metadata if metadata is not None else json.loads(row["metadata_json"]),
            "provenance": json.loads(row["provenance_json"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    selected = [
        {**_hydrate(row, meta), "match_score": round(score, 3), "context_origin": "lexical_match"}
        for score, _, row, meta in ranked[:lexical_budget]
    ]
    selected_ids = {item["id"] for item in selected}
    for anchor in list(selected):
        if len(selected) >= limit:
            break
        for edge in store.list_edges(node_id=anchor["id"], limit=24):
            neighbor_id = edge["target_id"] if edge["source_id"] == anchor["id"] else edge["source_id"]
            if neighbor_id in selected_ids:
                continue
            cached_row = rows_by_id.get(neighbor_id)
            neighbor = _hydrate(cached_row) if cached_row is not None else store.get_node(neighbor_id)
            if neighbor is None:
                continue
            selected.append({
                **neighbor, "match_score": 0.0, "context_origin": "graph_neighbor",
                "related_via": {"node_id": anchor["id"], "edge_id": edge["id"],
                                "edge_type": edge["edge_type"],
                                "direction": "outgoing" if edge["source_id"] == anchor["id"] else "incoming"},
            })
            selected_ids.add(neighbor_id)
            if len(selected) >= limit:
                break
    if len(selected) < limit:
        for score, _, row, meta in ranked[lexical_budget:]:
            if row["id"] in selected_ids:
                continue
            selected.append({**_hydrate(row, meta), "match_score": round(score, 3), "context_origin": "lexical_match"})
            selected_ids.add(row["id"])
            if len(selected) >= limit:
                break
    return selected


def source_lineage_snapshot(
    store: Any, source_refs: Iterable[str], *, candidate_limit: int = 500
) -> dict[str, Any]:
    """Return the reviewed lineage and unresolved identity hints for one research report.

    Only explicit reviewed dependency/independence relations contribute to counts.
    Unreviewed candidates and unlinked sources remain unknown, never independent by default.
    """
    refs = list(
        dict.fromkeys(
            store._text(ref, "source_ref", 4096)
            for ref in source_refs
            if isinstance(ref, str) and ref.strip()
        )
    )
    if len(refs) > 32:
        raise ValueError("source lineage snapshots support at most 32 report sources")
    if isinstance(candidate_limit, bool) or not isinstance(candidate_limit, int) or not 1 <= candidate_limit <= 500:
        raise ValueError("candidate_limit must be between 1 and 500")
    if not refs:
        return {
            "source_count": 0, "sources": [], "reviewed_relationships": [],
            "identity_candidates": [], "dependency_clusters": [],
            "dependency_relation_count": 0, "dependency_linked_source_count": 0,
            "explicit_independence_pair_count": 0, "explicitly_independent_source_count": 0,
            "unassessed_source_count": 0,
            "independence_assessment": "unassessed",
        }

    placeholders = ",".join("?" for _ in refs)
    rows = store.connection.execute(
        "SELECT * FROM knowledge_nodes WHERE deleted_at IS NULL AND node_type='source' "
        f"AND (external_ref IN ({placeholders}) OR id IN ({placeholders})) "
        "ORDER BY updated_at DESC",
        (*refs, *refs),
    ).fetchall()
    nodes = [store._decode_node(row) for row in rows]
    source_ids = {item["id"] for item in nodes}
    if not source_ids:
        return {
            "source_count": 0, "sources": [], "reviewed_relationships": [],
            "identity_candidates": [], "dependency_clusters": [],
            "dependency_relation_count": 0, "dependency_linked_source_count": 0,
            "explicit_independence_pair_count": 0, "explicitly_independent_source_count": 0,
            "unassessed_source_count": 0,
            "independence_assessment": "unassessed",
        }

    id_placeholders = ",".join("?" for _ in source_ids)
    relationship_rows = store.connection.execute(
        "SELECT x.*,a.title AS source_title,a.external_ref AS source_ref,"
        "b.title AS related_source_title,b.external_ref AS related_source_ref "
        "FROM source_relationships x "
        "JOIN knowledge_nodes a ON a.id=x.source_node_id "
        "JOIN knowledge_nodes b ON b.id=x.related_source_node_id "
        f"WHERE x.source_node_id IN ({id_placeholders}) "
        f"OR x.related_source_node_id IN ({id_placeholders}) "
        "ORDER BY x.created_at,x.id",
        (*source_ids, *source_ids),
    ).fetchall()
    relationships = [dict(row) for row in relationship_rows]
    candidates = [
        item for item in store.list_source_identity_candidates(status="all", limit=candidate_limit)
        if item["source_node_id"] in source_ids or item["related_source_node_id"] in source_ids
    ]

    parent = {source_id: source_id for source_id in source_ids}

    def find(source_id: str) -> str:
        while parent[source_id] != source_id:
            parent[source_id] = parent[parent[source_id]]
            source_id = parent[source_id]
        return source_id

    def union(left_id: str, right_id: str) -> None:
        if left_id not in parent or right_id not in parent:
            return
        left_root, right_root = find(left_id), find(right_id)
        if left_root != right_root:
            first, second = sorted((left_root, right_root))
            parent[second] = first

    dependency_edges: set[tuple[str, str, str]] = set()
    independent_pairs: set[tuple[str, str]] = set()
    for item in relationships:
        relation = item["relationship"]
        left_id, right_id = item["source_node_id"], item["related_source_node_id"]
        if relation in {"syndicated_from", "derived_from"}:
            dependency_edges.add((left_id, right_id, relation))
            union(left_id, right_id)
        elif relation == "independent_of" and left_id in source_ids and right_id in source_ids:
            independent_pairs.add(tuple(sorted((left_id, right_id))))

    for item in candidates:
        if item["status"] == "accepted" and item["candidate_type"] == "canonical_equivalent":
            left_id, right_id = item["source_node_id"], item["related_source_node_id"]
            dependency_edges.add((left_id, right_id, "canonical_equivalent"))
            union(left_id, right_id)

    clusters: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        root_id = find(node["id"])
        clusters.setdefault(root_id, []).append({
            "source_node_id": node["id"],
            "title": node["title"],
            "url": node.get("external_ref"),
        })
    dependency_clusters = [
        {"members": sorted(members, key=lambda item: item["url"] or item["source_node_id"])}
        for members in clusters.values() if len(members) > 1
    ]
    dependency_source_ids = {
        source_id for edge in dependency_edges
        for source_id in edge[:2] if source_id in source_ids
    }
    independence_source_ids = {
        source_id for pair in independent_pairs for source_id in pair
    }
    unassessed_source_count = len(source_ids - dependency_source_ids - independence_source_ids)
    independence_assessment = (
        "partially_assessed" if dependency_edges or independent_pairs else "unassessed"
    )
    source_summaries = []
    for node in nodes:
        metadata = node.get("metadata") or {}
        identity = metadata.get("source_identity") if isinstance(metadata.get("source_identity"), dict) else {}
        source_summaries.append({
            "source_node_id": node["id"],
            "title": node["title"],
            "url": node.get("external_ref"),
            "hostname": identity.get("hostname"),
            "canonical_url": identity.get("canonical_url"),
            "publisher": identity.get("publisher"),
            "authors": identity.get("authors", []),
            "registrable_domain": identity.get("registrable_domain"),
            "domain_grouping": identity.get("domain_grouping", "unavailable"),
            "source_independence": identity.get("source_independence", "unassessed"),
            "source_credibility": identity.get("source_credibility", "unassessed"),
            "grouping_is_ownership_proof": identity.get("grouping_is_ownership_proof", False),
            "metadata_extraction": identity.get("metadata_extraction", {}),
        })

    return {
        "source_count": len(nodes),
        "sources": source_summaries,
        "reviewed_relationships": relationships,
        "identity_candidates": candidates,
        "dependency_clusters": dependency_clusters,
        "dependency_relation_count": len(dependency_edges),
        "dependency_linked_source_count": len(dependency_source_ids),
        "explicit_independence_pair_count": len(independent_pairs),
        "explicitly_independent_source_count": len(independence_source_ids),
        "unassessed_source_count": unassessed_source_count,
        "independence_assessment": independence_assessment,
        "interpretation": (
            "只把明确审查的 canonical 等价、转载/衍生依赖纳入依赖聚类；"
            "同出版方、同作者或引用关系不自动等于同一出处。"
            "没有发现依赖关系不等于已证明来源独立。"
        ),
    }
