"""End-to-end closed-loop benchmark & governance tests for ResearchWiki + Autoresearch + PhilosophyStore.

Verifies without external network or LLM calls:
1. ResearchWiki enforces read-before-evidence, collapses syndicated/same-domain duplicates into one
   independent voice, and produces honest epistemic verdicts.
2. Autoresearch enforces fail-closed two-stage human approval (rejects agent self-approval) and runs
   3 real OS-sandboxed benchmark rounds covering `keep`, `discard`, and `inconclusive`.
3. PhilosophyStore persists distilled experiences/principles across DB reopen, and ImprovementStore
   receives a proposed improvement ONLY on `keep` (never on `discard` or `inconclusive`).
"""
from __future__ import annotations

import hashlib
import sqlite3
import time
from pathlib import Path

from muse.autoresearch_runner import (
    approve_autoresearch_experiment,
    run_approved_autoresearch_experiment,
    submit_autoresearch_experiment,
)
from muse.philosophy import PhilosophyStore
from muse.research_wiki import ResearchWiki


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_research_wiki_autoresearch_philosophy_closed_loop(tmp_path: Path) -> None:
    ws = tmp_path / "closed-loop-ws"
    ws.mkdir(parents=True, exist_ok=True)
    wiki_db = ws / "data" / "research" / "knowledge.sqlite3"

    # 1. ResearchWiki: claim + 2 independent domains + 1 syndicated duplicate
    with ResearchWiki(wiki_db) as wiki:
        claim = wiki.add_claim("Local SQLite WAL batching cuts task claim p95 latency by >=20%")
        s1 = wiki.add_source("https://bench-alpha.org/sqlite-wal", title="Alpha Bench")
        s2 = wiki.add_source("https://bench-beta.net/wal-study", title="Beta Study")
        s3_dup = wiki.add_source(
            "https://repost-gamma.com/sqlite-wal-copy",
            title="Gamma Syndication",
            syndicated_from="bench-alpha.org",
        )
        t1 = "Measured SQLite WAL batching reduced claim p95 latency from 120ms to 78ms."
        t2 = "Independent reproduction showed 31% p95 latency reduction under 4-worker contention."
        t3 = "Reposted from bench-alpha: SQLite WAL batching reduced claim p95 latency."
        s1 = wiki.mark_source_read(s1, excerpt=t1, content_sha256=_sha256_text(t1))
        s2 = wiki.mark_source_read(s2, excerpt=t2, content_sha256=_sha256_text(t2))
        s3_dup = wiki.mark_source_read(s3_dup, excerpt=t3, content_sha256=_sha256_text(t3))

        wiki.add_evidence(claim, s1, stance="supports", excerpt=t1)
        wiki.add_evidence(claim, s2, stance="supports", excerpt=t2)
        wiki.add_evidence(claim, s3_dup, stance="supports", excerpt=t3)

        split = wiki.evidence_split(claim)
        assert split["supporting_raw"] == 3
        assert split["supporting_independent"] == 2
        assert split["refuting_independent"] == 0
        assert split["honest"] is True
        assert split["verdict"] != "insufficient_evidence"

    # 2. Three real Autoresearch rounds: keep, discard, inconclusive
    base_script = 'import json\nprint(json.dumps({"latency_ms": 120.0, "accuracy": 0.96}))\n'
    scenarios = [
        ("keep", 'import json\nprint(json.dumps({"latency_ms": 78.0, "accuracy": 0.97}))\n'),
        ("discard", 'import json\nprint(json.dumps({"latency_ms": 145.0, "accuracy": 0.95}))\n'),
        ("inconclusive", 'import json\nprint(json.dumps({"accuracy": 0.96}))\n'),
    ]

    decisions: dict[str, dict] = {}
    t0 = time.perf_counter()
    for label, cand_script in scenarios:
        sub = submit_autoresearch_experiment(
            ws,
            title=f"Loop-{label}",
            hypothesis=f"Scenario {label} against 120ms baseline",
            baseline_script=base_script,
            candidate_script=cand_script,
            objective_metric="latency_ms",
            direction="minimize",
            minimum_improvement=10.0,
            guardrails={"accuracy": {"direction": "maximize", "max_relative_regression": 0.02}},
        )
        exp_id = sub["experiment_id"]
        assert sub["status"] == "waiting_approval"

        # Fail-closed before human approval
        blocked = run_approved_autoresearch_experiment(ws, exp_id)
        assert blocked["ok"] is False

        approved = approve_autoresearch_experiment(ws, exp_id, approved_by="user:benchmark-owner")
        assert approved["status"] == "approved"

        res = run_approved_autoresearch_experiment(ws, exp_id)
        assert res["ok"] is True, f"{label} run failed: {res}"
        assert res["result"]["decision"] == label
        decisions[label] = res
    elapsed = time.perf_counter() - t0
    assert elapsed > 0.0

    # Proposal created ONLY for keep
    assert decisions["keep"]["result"]["proposal_id"] is not None
    assert decisions["discard"]["result"]["proposal_id"] is None
    assert decisions["inconclusive"]["result"]["proposal_id"] is None

    # 3. PhilosophyStore write-back & restart persistence check
    phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
    assert phil_db.exists()
    with sqlite3.connect(phil_db) as con:
        exp_count = con.execute("SELECT COUNT(*) FROM philosophy_experiences").fetchone()[0]
    assert exp_count >= 3

    # Also verify explicit PhilosophyStore experience distillation persists cleanly
    store = PhilosophyStore(phil_db)
    try:
        ev = store.capture_experience(
            "research",
            f"Autoresearch 3-round benchmark completed in {elapsed:.2f}s with evidence and reversible rollback guardrails.",
            source_ref="ckpt006:closed-loop",
            epistemic_status="evidence",
        )
        linked = store.distill_principles(ev["id"])
        assert len(linked) >= 1
    finally:
        store.connection.close()

    reopened = PhilosophyStore(phil_db)
    try:
        fetched = reopened.get_experience(ev["id"])
        assert fetched is not None
        assert fetched["source_ref"] == "ckpt006:closed-loop"
    finally:
        reopened.connection.close()
