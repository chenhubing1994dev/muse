"""Research Wiki — seven first-class research objects over ResearchKnowledgeStore.

Objects: Claim · Source · Evidence · Experiment · Decision · Failure · Alternative.

The storage of record remains :class:`muse.research_knowledge.ResearchKnowledgeStore`
(nodes + typed edges + append-only events). This facade adds the epistemic rules:

* a Source registered from a URL is ``pending_fetch`` — a URL to read is **not** evidence;
* Evidence can only be attached from a Source marked ``read`` with a non-empty excerpt;
* supporting and refuting evidence are stored side by side, never merged;
* syndicated copies / same registrable domain collapse into one independent voice;
* with no independent evidence the verdict is honestly ``insufficient_evidence``;
* every object carries an epistemic stamp (see :mod:`muse.epistemics`).
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from muse.epistemics import (
    INSUFFICIENT_EVIDENCE, EpistemicTagError, normalize_tag, research_verdict, stamp,
)
from muse.research_knowledge import ResearchKnowledgeStore

WIKI_OBJECTS = ("claim", "source", "evidence", "experiment", "decision", "failure", "alternative")
_NODE_TYPE = {"claim": "claim", "source": "source", "evidence": "idea", "experiment": "experiment",
              "decision": "decision", "failure": "failure", "alternative": "idea"}


def _node_id(node: dict[str, Any]) -> str:
    for key in ("id", "node_id"):
        if node.get(key):
            return str(node[key])
    raise KeyError("knowledge node has no id field")


def _domain(url: str) -> str:
    try:
        from muse.research_closed_loop import registrable_domain
        value = registrable_domain(url)
        if value:
            return str(value)
    except (ImportError, ValueError, TypeError) as exc:  # fall back to a conservative host split
        from muse.error_journal import record_suppressed_error
        record_suppressed_error("research_wiki._domain", exc, url=url[:200])
    host = (urlsplit(url).hostname or "").casefold()
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


class ResearchWiki:
    def __init__(self, database: str | Path) -> None:
        self.knowledge = ResearchKnowledgeStore(Path(database).resolve())

    def close(self) -> None:
        self.knowledge.close()

    def __enter__(self) -> "ResearchWiki":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _create(self, obj: str, title: str, *, summary: str = "", external_ref: str | None = None,
                tag: str, source: str, confidence: float, extra: dict[str, Any] | None = None,
                provenance: tuple[str, ...] = ()) -> dict[str, Any]:
        metadata = {"wiki_object": obj, **stamp(tag, source=source, confidence=confidence,
                                                  origin="web_research" if obj in ("source", "evidence") else "agent_inference").as_dict()}
        metadata.update(extra or {})
        node = self.knowledge.upsert_node(_NODE_TYPE[obj], title, summary=summary, external_ref=external_ref,
                                          metadata=metadata, provenance=provenance)
        return node

    # ---- objects ----------------------------------------------------------------------
    def add_claim(self, statement: str, *, tag: str = "hypothesis", source: str = "muse:research", confidence: float = 0.3) -> dict[str, Any]:
        digest = hashlib.sha256(statement.strip().encode("utf-8")).hexdigest()[:24]
        return self._create("claim", statement, external_ref=f"wiki-claim:{digest}", tag=tag, source=source, confidence=confidence)

    def add_source(self, url: str, *, title: str = "", syndicated_from: str = "") -> dict[str, Any]:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https", "file") or not (parts.netloc or parts.scheme == "file"):
            raise ValueError("source must be an http(s) or file URL")
        return self._create("source", title or url, external_ref=url, tag="observation", source=url, confidence=0.5,
                            extra={"fetch_status": "pending_fetch", "registrable_domain": _domain(url),
                                   "syndicated_from": syndicated_from})

    def mark_source_read(self, source_node: dict[str, Any], *, excerpt: str, content_sha256: str) -> dict[str, Any]:
        if not excerpt.strip() or len(content_sha256) != 64:
            raise ValueError("a read source needs an excerpt and the sha256 of the fetched content")
        meta = dict(source_node.get("metadata") or {})
        meta.update({"fetch_status": "read", "excerpt": excerpt[:1500], "content_sha256": content_sha256})
        return self.knowledge.upsert_node("source", source_node["title"], summary=excerpt[:2000],
                                          external_ref=source_node.get("external_ref"), metadata=meta)

    def add_evidence(self, claim: dict[str, Any], source_node: dict[str, Any], *, stance: str, excerpt: str) -> dict[str, Any]:
        if stance not in ("supports", "refutes"):
            raise ValueError("stance must be supports or refutes")
        current = self.knowledge.get_node(_node_id(source_node)) or source_node
        meta = current.get("metadata") or {}
        if meta.get("fetch_status") != "read":
            raise EpistemicTagError("a pending URL is not evidence: read the source first")
        if not excerpt.strip():
            raise EpistemicTagError("evidence needs a verbatim excerpt")
        claim_id, source_id = _node_id(claim), _node_id(current)
        self.knowledge.record_claim_evidence(
            claim_id, str(current.get("external_ref") or source_id),
            direction="support_search_candidate" if stance == "supports" else "counter_search_candidate",
            evidence_type="excerpt", notes=excerpt[:1000])
        ev = self._create("evidence", f"[{stance}] {excerpt[:200]}", summary=excerpt[:2000],
                          external_ref=f"wiki-evidence:{claim_id}:{source_id}:{stance}", tag="observation",
                          source=str(current.get("external_ref") or source_id), confidence=0.6,
                          extra={"stance": stance, "claim_id": claim_id, "source_id": source_id,
                                 "registrable_domain": meta.get("registrable_domain", ""),
                                 "syndicated_from": meta.get("syndicated_from", "")})
        self.knowledge.add_edge(_node_id(ev), claim_id, stance, metadata={"source_id": source_id})
        return ev

    def add_experiment(self, claim: dict[str, Any], design: str, *, success_signal: str) -> dict[str, Any]:
        exp = self._create("experiment", design, summary=f"成功信号：{success_signal}", tag="hypothesis",
                           source="muse:experiment_design", confidence=0.3, extra={"success_signal": success_signal, "outcome": "not_run"})
        self.knowledge.add_edge(_node_id(claim), _node_id(exp), "tested_by")
        return exp

    def add_decision(self, claim: dict[str, Any], decision: str, *, rationale: str) -> dict[str, Any]:
        node = self._create("decision", decision, summary=rationale, tag="interpretation",
                            source="muse:decision", confidence=0.5)
        self.knowledge.add_edge(_node_id(node), _node_id(claim), "relates")
        return node

    def add_failure(self, claim: dict[str, Any], what_failed: str, *, lesson: str) -> dict[str, Any]:
        node = self._create("failure", what_failed, summary=lesson, tag="experience", source="muse:failure", confidence=0.7)
        self.knowledge.add_edge(_node_id(node), _node_id(claim), "refutes" if "falsif" in lesson.casefold() else "relates")
        return node

    def add_alternative(self, claim: dict[str, Any], explanation: str) -> dict[str, Any]:
        node = self._create("alternative", explanation, tag="hypothesis", source="muse:counter_research", confidence=0.3)
        self.knowledge.add_edge(_node_id(claim), _node_id(node), "alternative")
        return node

    # ---- verdict ----------------------------------------------------------------------
    def _valid_evidence_voice(self, ev: dict[str, Any], claim_id: str, stance: str) -> str | None:
        """K-3 (D-032): an edge counts only if it comes from this claim's own evidence object made by
        add_evidence — stance and claim match, its natural key matches, the source was actually read and the
        claim-evidence candidate row exists. Any other node with a supports/refutes edge is ignored."""
        meta = ev.get("metadata") or {}
        source_id = str(meta.get("source_id") or "")
        if (meta.get("wiki_object") != "evidence" or meta.get("stance") != stance or meta.get("claim_id") != claim_id
                or ev.get("external_ref") != f"wiki-evidence:{claim_id}:{source_id}:{stance}"):
            return None
        source = self.knowledge.get_node(source_id) if source_id else None
        smeta = (source or {}).get("metadata") or {}
        if (not source or source.get("node_type") != "source" or smeta.get("fetch_status") != "read"
                or len(str(smeta.get("content_sha256") or "")) != 64):
            return None
        direction = "support_search_candidate" if stance == "supports" else "counter_search_candidate"
        row = self.knowledge.connection.execute(
            "SELECT 1 FROM claim_evidence WHERE claim_id=? AND source_node_id=? AND direction=? LIMIT 1",
            (claim_id, source_id, direction)).fetchone()
        if row is None:
            return None
        return str(meta.get("syndicated_from") or meta.get("registrable_domain") or source_id)

    def evidence_split(self, claim: dict[str, Any]) -> dict[str, Any]:
        claim_id = _node_id(claim)
        split: dict[str, set[str]] = {"supports": set(), "refutes": set()}
        raw: dict[str, int] = {"supports": 0, "refutes": 0}
        ignored = 0
        for stance in ("supports", "refutes"):
            for edge in self.knowledge.list_edges(node_id=claim_id, edge_type=stance, limit=500):
                target = str(edge.get("target_id") or edge.get("target") or "")
                if target != claim_id:
                    continue
                ev = self.knowledge.get_node(str(edge.get("source_id") or edge.get("source") or ""))
                if not ev:
                    continue
                voice = self._valid_evidence_voice(ev, claim_id, stance)
                if voice is None and stance == "refutes" and ev.get("node_type") == "failure":
                    voice = "muse:own-failure"      # conservative: own failures may block "supported", never create it
                if voice is None:
                    ignored += 1
                    continue
                raw[stance] += 1
                split[stance].add(voice)
        verdict = research_verdict(len(split["supports"]), len(split["refutes"]))
        return {"claim_id": claim_id, "supporting_raw": raw["supports"], "refuting_raw": raw["refutes"],
                "supporting_independent": len(split["supports"]), "refuting_independent": len(split["refutes"]),
                "ignored_edges": ignored, "verdict": verdict,
                "honest": verdict != "supported" or len(split["supports"]) >= 2}

    def object_census(self) -> dict[str, int]:
        """Count wiki objects with SQL (list_nodes is paged to 500 by design)."""
        counts = {obj: 0 for obj in WIKI_OBJECTS}
        rows = self.knowledge.connection.execute(
            "SELECT json_extract(metadata_json, '$.wiki_object') AS obj, count(*) AS n FROM knowledge_nodes "
            "WHERE deleted_at IS NULL AND json_extract(metadata_json, '$.wiki_object') IS NOT NULL "
            "GROUP BY obj").fetchall()
        for row in rows:
            obj, n = row[0], row[1]
            if obj in counts:
                counts[obj] = int(n)
        return counts

    def refresh_claim_citations(
        self,
        claim_id: str,
        *,
        reader: Any = None,
        max_checks: int = 24,
    ) -> dict[str, int]:
        """Re-fetch reviewed citation anchors for one claim via `muse.source_freshness` (fail-closed)."""
        from muse.source_freshness import refresh_dossier_citations

        dossier = self.knowledge.claim_dossier(claim_id)
        return refresh_dossier_citations(
            self.knowledge,
            dossier,
            reader=reader,
            max_checks=max_checks,
        )

    def _batch_claim_gap_signals(
        self,
        claim_ids: list[str],
    ) -> tuple[dict[str, dict[str, Any]], set[str], set[str]]:
        """Batch-compute evidence_split, alternative-edge, and experiment-edge presence for claims."""
        if not claim_ids:
            return {}, set(), set()

        conn = self.knowledge.connection
        claim_id_set = set(claim_ids)
        ev_edges_by_claim: dict[tuple[str, str], list[str]] = {}
        has_alt: set[str] = set()
        has_exp: set[str] = set()
        ev_node_ids: set[str] = set()

        for start in range(0, len(claim_ids), 450):
            chunk = claim_ids[start:start + 450]
            ph = ",".join("?" for _ in chunk)
            rows = conn.execute(
                "SELECT e.source_id, e.target_id, e.edge_type "
                "FROM knowledge_edges e "
                "JOIN knowledge_nodes s ON s.id = e.source_id AND s.deleted_at IS NULL "
                "JOIN knowledge_nodes t ON t.id = e.target_id AND t.deleted_at IS NULL "
                "WHERE e.edge_type IN ('supports', 'refutes', 'alternative', 'tested_by') "
                f"AND (e.source_id IN ({ph}) OR e.target_id IN ({ph})) "
                "ORDER BY e.created_at DESC, e.id",
                chunk + chunk,
            ).fetchall()
            for src_id, tgt_id, etype in rows:
                s_id, t_id = str(src_id), str(tgt_id)
                if etype == "alternative":
                    if s_id in claim_id_set:
                        has_alt.add(s_id)
                    if t_id in claim_id_set:
                        has_alt.add(t_id)
                elif etype == "tested_by":
                    if s_id in claim_id_set:
                        has_exp.add(s_id)
                    if t_id in claim_id_set:
                        has_exp.add(t_id)
                elif etype in ("supports", "refutes") and t_id in claim_id_set:
                    bucket = ev_edges_by_claim.setdefault((t_id, etype), [])
                    if len(bucket) < 500:
                        bucket.append(s_id)
                        ev_node_ids.add(s_id)

        ev_nodes: dict[str, dict[str, Any]] = {}
        ev_id_list = list(ev_node_ids)
        source_node_ids: set[str] = set()
        for start in range(0, len(ev_id_list), 450):
            chunk = ev_id_list[start:start + 450]
            ph = ",".join("?" for _ in chunk)
            for row in conn.execute(
                f"SELECT * FROM knowledge_nodes WHERE id IN ({ph}) AND deleted_at IS NULL",
                chunk,
            ).fetchall():
                decoded = self.knowledge._decode_node(row)
                if decoded is not None:
                    ev_nodes[decoded["id"]] = decoded
                    sid = str((decoded.get("metadata") or {}).get("source_id") or "")
                    if sid:
                        source_node_ids.add(sid)

        source_nodes: dict[str, dict[str, Any]] = {}
        src_id_list = list(source_node_ids)
        for start in range(0, len(src_id_list), 450):
            chunk = src_id_list[start:start + 450]
            ph = ",".join("?" for _ in chunk)
            for row in conn.execute(
                f"SELECT * FROM knowledge_nodes WHERE id IN ({ph}) AND deleted_at IS NULL",
                chunk,
            ).fetchall():
                decoded = self.knowledge._decode_node(row)
                if decoded is not None:
                    source_nodes[decoded["id"]] = decoded

        claim_ev_pairs: set[tuple[str, str, str]] = set()
        for start in range(0, len(claim_ids), 450):
            chunk = claim_ids[start:start + 450]
            ph = ",".join("?" for _ in chunk)
            for r in conn.execute(
                f"SELECT DISTINCT claim_id, source_node_id, direction FROM claim_evidence WHERE claim_id IN ({ph})",
                chunk,
            ).fetchall():
                claim_ev_pairs.add((str(r[0]), str(r[1]), str(r[2])))

        splits: dict[str, dict[str, Any]] = {}
        for cid in claim_ids:
            split: dict[str, set[str]] = {"supports": set(), "refutes": set()}
            raw: dict[str, int] = {"supports": 0, "refutes": 0}
            ignored = 0
            for stance in ("supports", "refutes"):
                direction = "support_search_candidate" if stance == "supports" else "counter_search_candidate"
                for ev_id in ev_edges_by_claim.get((cid, stance), ()):
                    ev = ev_nodes.get(ev_id)
                    if not ev:
                        continue
                    voice: str | None = None
                    meta = ev.get("metadata") or {}
                    source_id = str(meta.get("source_id") or "")
                    if (
                        meta.get("wiki_object") == "evidence"
                        and meta.get("stance") == stance
                        and meta.get("claim_id") == cid
                        and ev.get("external_ref") == f"wiki-evidence:{cid}:{source_id}:{stance}"
                        and source_id
                    ):
                        source = source_nodes.get(source_id)
                        smeta = (source or {}).get("metadata") or {}
                        if (
                            source
                            and source.get("node_type") == "source"
                            and smeta.get("fetch_status") == "read"
                            and len(str(smeta.get("content_sha256") or "")) == 64
                            and (cid, source_id, direction) in claim_ev_pairs
                        ):
                            voice = str(meta.get("syndicated_from") or meta.get("registrable_domain") or source_id)
                    if voice is None and stance == "refutes" and ev.get("node_type") == "failure":
                        voice = "muse:own-failure"
                    if voice is None:
                        ignored += 1
                        continue
                    raw[stance] += 1
                    split[stance].add(voice)
            verdict = research_verdict(len(split["supports"]), len(split["refutes"]))
            splits[cid] = {
                "claim_id": cid,
                "supporting_raw": raw["supports"],
                "refuting_raw": raw["refutes"],
                "supporting_independent": len(split["supports"]),
                "refuting_independent": len(split["refutes"]),
                "ignored_edges": ignored,
                "verdict": verdict,
                "honest": verdict != "supported" or len(split["supports"]) >= 2,
            }
        return splits, has_alt, has_exp

    def detect_knowledge_gaps(self, *, limit: int = 50) -> dict[str, Any]:
        """Identify actionable research gaps across Claims, Sources, Experiments, and Failures.

        Distinguishes epistemic categories strictly:
        - `insufficient_evidence_claims`: claims with <2 independent supporting domains and 0 refuting domains
        - `missing_counter_search_claims`: supported claims that have 0 counter-evidence/alternative explanations
        - `contested_claims`: claims with both independent support and independent refutation needing decisive experiment
        - `unread_sources`: registered URLs still in `pending_fetch`
        - `unaddressed_failures`: failure nodes not yet linked to a remedial experiment or decision
        """
        cap = max(1, min(int(limit), 200))
        claims = self.knowledge.list_nodes(node_type="claim", limit=cap * 2)
        insufficient: list[dict[str, Any]] = []
        missing_counter: list[dict[str, Any]] = []
        contested: list[dict[str, Any]] = []

        claim_ids = [_node_id(claim) for claim in claims]
        splits_by_claim, claims_with_alt, claims_with_exp = self._batch_claim_gap_signals(claim_ids)

        for claim in claims:
            cid = _node_id(claim)
            split = splits_by_claim[cid]
            verdict = split["verdict"]
            has_alt = cid in claims_with_alt
            has_exp = cid in claims_with_exp
            summary_row = {
                "claim_id": cid,
                "title": str(claim.get("title") or "")[:160],
                "epistemic_tag": str((claim.get("metadata") or {}).get("epistemic_tag") or "hypothesis"),
                "verdict": verdict,
                "supporting_independent": split["supporting_independent"],
                "refuting_independent": split["refuting_independent"],
                "has_alternative": has_alt,
                "has_experiment": has_exp,
            }
            if verdict == INSUFFICIENT_EVIDENCE and len(insufficient) < cap:
                insufficient.append(summary_row)
            elif verdict == "supported" and split["refuting_independent"] == 0 and not has_alt and len(missing_counter) < cap:
                missing_counter.append(summary_row)
            elif verdict == "contested" and len(contested) < cap:
                contested.append(summary_row)

        unread_rows = self.knowledge.connection.execute(
            "SELECT id, title, external_ref FROM knowledge_nodes "
            "WHERE deleted_at IS NULL AND node_type='source' "
            "AND json_extract(metadata_json, '$.fetch_status') = 'pending_fetch' "
            "ORDER BY created_at DESC LIMIT ?",
            (cap,),
        ).fetchall()
        unread_sources = [
            {"source_id": str(r[0]), "title": str(r[1] or "")[:160], "url": str(r[2] or "")[:300]}
            for r in unread_rows
        ]

        failure_nodes = self.knowledge.list_nodes(node_type="failure", limit=cap)
        addressed_failures: set[str] = set()
        if failure_nodes:
            fids = [_node_id(fn) for fn in failure_nodes]
            for start in range(0, len(fids), 450):
                chunk = fids[start:start + 450]
                ph = ",".join("?" for _ in chunk)
                for row in self.knowledge.connection.execute(
                    "SELECT e.source_id, e.target_id FROM knowledge_edges e "
                    "JOIN knowledge_nodes s ON s.id = e.source_id AND s.deleted_at IS NULL "
                    "JOIN knowledge_nodes t ON t.id = e.target_id AND t.deleted_at IS NULL "
                    f"WHERE e.edge_type='addresses_gap' AND (e.source_id IN ({ph}) OR e.target_id IN ({ph}))",
                    chunk + chunk,
                ).fetchall():
                    addressed_failures.add(str(row[0]))
                    addressed_failures.add(str(row[1]))
        unaddressed_failures: list[dict[str, Any]] = []
        for fn in failure_nodes:
            fid = _node_id(fn)
            if fid not in addressed_failures:
                unaddressed_failures.append({
                    "failure_id": fid,
                    "title": str(fn.get("title") or "")[:160],
                    "lesson": str(fn.get("summary") or "")[:240],
                })

        # Inspect append-only citation_freshness_checked events to detect stale reviewed citations
        stale_citations: list[dict[str, Any]] = []
        try:
            import json as _json

            ev_rows = self.knowledge.connection.execute(
                "SELECT ce.id, ce.claim_id, n.title FROM claim_evidence ce "
                "JOIN knowledge_nodes n ON n.id = ce.claim_id "
                "WHERE n.deleted_at IS NULL LIMIT ?",
                (cap * 4,),
            ).fetchall()
            fresh_by_ev: dict[str, list[tuple[str, str]]] = {}
            if ev_rows:
                ev_ids = [str(r[0]) for r in ev_rows]
                for start in range(0, len(ev_ids), 450):
                    chunk = ev_ids[start:start + 450]
                    ph = ",".join("?" for _ in chunk)
                    for e_id, payload_json, created_at in self.knowledge.connection.execute(
                        "SELECT entity_id, payload_json, created_at FROM knowledge_events "
                        "WHERE entity_type='task' AND event_type='citation_freshness_checked' "
                        f"AND entity_id IN ({ph}) ORDER BY sequence DESC",
                        chunk,
                    ).fetchall():
                        bucket = fresh_by_ev.setdefault(str(e_id), [])
                        if len(bucket) < 50:
                            bucket.append((str(payload_json), str(created_at)))
            seen_citation_ids: set[str] = set()
            for ev_id, c_id, c_title in ev_rows:
                latest_by_cit: dict[str, tuple[dict[str, Any], str]] = {}
                for payload_json, created_at in fresh_by_ev.get(str(ev_id), ()):
                    payload = _json.loads(payload_json)
                    cit_id = str(payload.get("citation_id") or "")
                    if cit_id and cit_id not in latest_by_cit:
                        latest_by_cit[cit_id] = (payload, created_at)
                for cit_id, (payload, rec_at) in latest_by_cit.items():
                    if payload.get("source_current") is False and cit_id not in seen_citation_ids:
                        seen_citation_ids.add(cit_id)
                        stale_citations.append({
                            "claim_id": str(c_id),
                            "claim_title": str(c_title or "")[:160],
                            "evidence_id": str(ev_id),
                            "citation_id": cit_id,
                            "outcome": str(payload.get("outcome") or "stale"),
                            "recorded_at": rec_at,
                        })
                        if len(stale_citations) >= cap:
                            break
                if len(stale_citations) >= cap:
                    break
        except Exception as exc:
            from muse.error_journal import record_suppressed_error
            record_suppressed_error("research_wiki.stale_citations", exc)
            stale_citations = []

        prioritized_topics: list[dict[str, Any]] = []
        for item in stale_citations[:5]:
            prioritized_topics.append({
                "gap_kind": "stale_citation_reverification",
                "target_id": item["claim_id"],
                "priority": 85,
                "proposed_question": f"重新核验已漂移来源引用（{item['outcome']}）：{item['claim_title']}",
                "epistemic_basis": "observed_source_drift",
            })
        for item in contested[:5]:
            prioritized_topics.append({
                "gap_kind": "contested_claim_experiment",
                "target_id": item["claim_id"],
                "priority": 80,
                "proposed_question": f"设计可证伪实验裁决争议主张：{item['title']}",
                "epistemic_basis": "contested_evidence",
            })
        for item in unaddressed_failures[:5]:
            prioritized_topics.append({
                "gap_kind": "failure_remediation_research",
                "target_id": item["failure_id"],
                "priority": 75,
                "proposed_question": f"针对历史失败复盘研究恢复机制：{item['title']}",
                "epistemic_basis": "observed_failure",
            })
        for item in missing_counter[:5]:
            prioritized_topics.append({
                "gap_kind": "counter_evidence_audit",
                "target_id": item["claim_id"],
                "priority": 70,
                "proposed_question": f"补充反面证据与替代解释审查：{item['title']}",
                "epistemic_basis": "confirmation_bias_guard",
            })
        for item in insufficient[:5]:
            prioritized_topics.append({
                "gap_kind": "independent_source_collection",
                "target_id": item["claim_id"],
                "priority": 60,
                "proposed_question": f"检索至少两个独立域名来源核验假设：{item['title']}",
                "epistemic_basis": "insufficient_evidence",
            })

        return {
            "counts": {
                "insufficient_evidence_claims": len(insufficient),
                "missing_counter_search_claims": len(missing_counter),
                "contested_claims": len(contested),
                "unread_sources": len(unread_sources),
                "unaddressed_failures": len(unaddressed_failures),
                "stale_citations": len(stale_citations),
                "prioritized_next_topics": len(prioritized_topics),
            },
            "insufficient_evidence_claims": insufficient,
            "missing_counter_search_claims": missing_counter,
            "contested_claims": contested,
            "unread_sources": unread_sources,
            "unaddressed_failures": unaddressed_failures,
            "stale_citations": stale_citations,
            "prioritized_next_topics": prioritized_topics,
        }


__all__ = ["ResearchWiki", "WIKI_OBJECTS", "INSUFFICIENT_EVIDENCE", "normalize_tag"]
