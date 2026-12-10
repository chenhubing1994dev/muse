"""Permanent performance, oracle-parity, and architecture regression guard for Muse Genesis X."""
from __future__ import annotations

import ast
import math
import time
import wave
from pathlib import Path

import numpy as np

from muse.evolution_guard import PROTECTED_SURFACES
from muse.genesis_advanced_capabilities import MetaArchitectScanner
from muse.research_knowledge import ResearchKnowledgeStore
from muse.memory import MemoryStore
from muse.task_queue import TaskQueue
from muse.video_hyperfusion_engine import (
    build_cinematic_ass_subtitles,
    compute_energy_keep_windows,
    detect_adaptive_scene_cuts,
    split_cjk_balanced_lines,
)


def test_subtitle_and_scene_cut_determinism_and_speed_guard() -> None:
    segments = [
        {"start_seconds": i * 2.5, "end_seconds": i * 2.5 + 2.3, "text": txt}
        for i, txt in enumerate(
            [
                "当你把AI Agent放到真实的生产流水线里，第一件事不是堆模型，而是把延迟压到毫秒级。",
                "Muse Genesis Evolution X: 100% deterministic CJK + English karaoke subtitle rendering!",
            ] * 30
        )
    ]
    t0 = time.perf_counter()
    ass1 = build_cinematic_ass_subtitles(segments, karaoke=True)
    ass2 = build_cinematic_ass_subtitles(segments, karaoke=True)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert ass1 == ass2
    assert len(ass1) > 10_000
    assert elapsed_ms < 500.0, f"ASS subtitle pipeline regressed: {elapsed_ms:.1f}ms"

    scores = [45.0 if i % 25 == 0 else abs(math.sin(i * 0.13) * 6.0) for i in range(6000)]
    t1 = time.perf_counter()
    cuts = detect_adaptive_scene_cuts(scores, fps=24.0)
    cuts_ms = (time.perf_counter() - t1) * 1000.0
    assert len(cuts) > 100
    assert cuts_ms < 100.0, f"Adaptive scene-cut detector regressed: {cuts_ms:.1f}ms"

    lines = split_cjk_balanced_lines("《人工智能时代》的核心竞争力在于工程纪律与可回滚机制。", max_units_per_line=13.5, max_lines=2)
    assert len(lines) == 2


def test_wav_energy_vectorized_silence_trimmer_guard(tmp_path: Path) -> None:
    wav_file = tmp_path / "guard_10s.wav"
    rate = 44100
    t = np.arange(rate * 10, dtype=np.float64) / rate
    env = ((t >= 0.5) & (t <= 2.5)) | ((t >= 5.0) & (t <= 8.0))
    sig = np.where(env, np.sin(2.0 * np.pi * 220.0 * t) * 12000.0, np.sin(2.0 * np.pi * 60.0 * t) * 15.0)
    with wave.open(str(wav_file), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(sig.astype("<i2").tobytes())

    t0 = time.perf_counter()
    out = compute_energy_keep_windows(wav_file)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert len(out["windows"]) == 2
    assert out["saved_seconds"] > 3.0
    assert elapsed_ms < 150.0, f"WAV energy trimmer regressed (vectorization lost?): {elapsed_ms:.1f}ms"


def test_research_knowledge_search_context_unicode_and_speed_guard(tmp_path: Path) -> None:
    db = tmp_path / "rk_guard.sqlite3"
    with ResearchKnowledgeStore(db) as store:
        n1 = store.upsert_node("claim", "中文语义检索节点", summary="测试 Unicode 匹配与一跳邻域", external_ref="muse://g/1")
        n2 = store.upsert_node("experiment", "Neighbor node", summary="Linked experiment", external_ref="muse://g/2")
        store.add_edge(n1["id"], n2["id"], "supports")
        for i in range(150):
            store.upsert_node("idea", f"Filler topic {i}", summary="Unrelated background note", external_ref=f"muse://g/f/{i}")

        t0 = time.perf_counter()
        hits = store.search_context("中文 检索", limit=6)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        ids = [h["id"] for h in hits]
        assert n1["id"] in ids
        assert n2["id"] in ids
        assert elapsed_ms < 250.0, f"search_context regressed: {elapsed_ms:.1f}ms"


def test_meta_architect_cache_and_sha256_dedup_invariant(tmp_path: Path) -> None:
    pkg = Path(__file__).resolve().parents[1] / "src" / "muse"
    cache_file = tmp_path / "ma_guard_cache.json"
    s1 = MetaArchitectScanner(pkg, cache_path=cache_file, use_cache=True).scan()
    t0 = time.perf_counter()
    s2 = MetaArchitectScanner(pkg, cache_path=cache_file, use_cache=True).scan()
    warm_ms = (time.perf_counter() - t0) * 1000.0
    assert s1["module_count"] == s2["module_count"]
    assert s1["finding_count"] == s2["finding_count"]
    assert warm_ms < 80.0, f"MetaArchitectScanner incremental scan regressed: {warm_ms:.1f}ms"

    # Non-protected modules must not re-introduce duplicate `def sha256_file` definitions
    protected_patterns = []
    for entry in PROTECTED_SURFACES:
        if isinstance(entry, tuple) and len(entry) >= 2 and isinstance(entry[1], (tuple, list)):
            protected_patterns.extend(str(p).lower() for p in entry[1])
    dup_files = []
    for py_file in pkg.glob("*.py"):
        if py_file.name == "hashing.py":
            continue
        rel = f"src/muse/{py_file.name}".lower()
        if any(rel.endswith(pat) for pat in protected_patterns):
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="ignore"))
        if any(isinstance(n, ast.FunctionDef) and n.name == "sha256_file" for n in tree.body):
            dup_files.append(py_file.name)
    assert dup_files == [], f"Duplicate sha256_file reintroduced in: {dup_files}"
def test_task_queue_list_tasks_index_and_speed_guard(tmp_path: Path) -> None:
    db = tmp_path / "tq_guard.sqlite3"
    kinds = ("research", "coding", "media", "writing", "operations")
    with TaskQueue(db) as q:
        for i in range(300):
            q.enqueue(
                title=f"Guard task {i}",
                payload={"kind": kinds[i % 5], "idx": i},
                priority=i % 5,
            )
        plan_all = " ".join(
            str(r["detail"])
            for r in q._connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM tasks ORDER BY created_at DESC, id DESC LIMIT 100"
            ).fetchall()
        )
        plan_kind = " ".join(
            str(r["detail"])
            for r in q._connection.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM tasks WHERE json_extract(payload_json, '$.kind') = 'research' ORDER BY created_at DESC, id DESC LIMIT 100"
            ).fetchall()
        )
        assert "idx_tasks_created_at_id" in plan_all, f"Missing index on list_tasks(): {plan_all}"
        assert "idx_tasks_kind_created_at" in plan_kind, f"Missing expression index on list_tasks(kind=...): {plan_kind}"

        t0 = time.perf_counter()
        for _ in range(30):
            all_rows = q.list_tasks(limit=100)
            res_rows = q.list_tasks(kind="research", limit=100)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert len(all_rows) == 100
        assert len(res_rows) == 60
        assert all(r["depends_on"] == [] for r in res_rows)
        assert elapsed_ms < 250.0, f"TaskQueue.list_tasks regressed: {elapsed_ms:.1f}ms"
def test_zero_modules_over_3000_lines_architecture_guard() -> None:
    pkg = Path(__file__).resolve().parents[1] / "src" / "muse"
    oversized = []
    for py_file in sorted(pkg.glob("*.py")):
        line_count = len(py_file.read_text(encoding="utf-8", errors="ignore").splitlines())
        if line_count >= 3000:
            oversized.append((py_file.name, line_count))
    assert oversized == [], f"Modules exceeded 3,000-line ceiling: {oversized}"


def test_memory_store_search_speed_and_parity_guard(tmp_path: Path) -> None:
    db = tmp_path / "mem_guard.sqlite3"
    with MemoryStore(db) as mem:
        for i in range(400):
            mem.add(
                content=f"Muse architecture note {i}: deterministic video pipeline & 中文知识图谱优化策略 {i % 17}",
                project="muse" if i % 2 == 0 else "video",
                source="confirmed",
                kind="fact" if i % 3 else "preference",
                track="user" if i % 2 == 0 else "agent",
            )
        t0 = time.perf_counter()
        for _ in range(30):
            cjk_hits = mem.search("中文 知识图谱 优化", limit=10)
            proj_hits = mem.search("deterministic video pipeline", project="video", limit=10)
            miss_hits = mem.search("不存在的关键词 xyz999", limit=10)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert len(cjk_hits) == 10
        assert len(proj_hits) == 10
        assert all(item["project"] == "video" for item in proj_hits)
        assert miss_hits == []
        assert elapsed_ms < 250.0, f"MemoryStore.search regressed: {elapsed_ms:.1f}ms"


def test_dashboard_file_inventory_prunes_node_modules_and_speed_guard(tmp_path: Path) -> None:
    """Guard R18: _dashboard_file_inventory must prune excluded subtrees (e.g. node_modules) and stay fast."""
    import muse.status_dashboard as sd

    # Valid files
    (tmp_path / "README.md").write_text("# Muse\n", encoding="utf-8")
    (tmp_path / "src" / "muse").mkdir(parents=True)
    (tmp_path / "src" / "muse" / "sample.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "ui-prototype" / "src").mkdir(parents=True)
    (tmp_path / "ui-prototype" / "src" / "App.tsx").write_text("export default 1;\n", encoding="utf-8")

    # Sensitive / excluded files that must never appear
    (tmp_path / "src" / "muse" / "my_secret_token.txt").write_text("nope", encoding="utf-8")
    (tmp_path / "src" / "muse" / "local.env").write_text("K=V", encoding="utf-8")
    nm = tmp_path / "ui-prototype" / "node_modules"
    for pkg in range(20):
        pkg_dir = nm / f"pkg_{pkg:02d}"
        pkg_dir.mkdir(parents=True)
        for fidx in range(40):
            (pkg_dir / f"file_{fidx:02d}.js").write_text("// dummy", encoding="utf-8")

    sd._DASHBOARD_FILE_CACHE.clear()
    t0 = time.perf_counter()
    res = sd._dashboard_file_inventory(tmp_path, limit=160)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    paths = [item["path"] for item in res["items"]]
    assert paths == ["README.md", "src/muse/sample.py", "ui-prototype/src/App.tsx"]
    assert res["count"] == 3
    assert res["truncated"] is False
    assert elapsed_ms < 250.0, f"_dashboard_file_inventory regression: {elapsed_ms:.2f} ms"


def test_zero_modules_over_2500_lines_architecture_guard() -> None:
    """Guard R20 milestone: every module under src/muse/ must stay strictly under 2,500 lines."""
    muse_dir = Path(__file__).resolve().parents[1] / "src" / "muse"
    oversized = [
        (p.name, len(p.read_text(encoding="utf-8").splitlines()))
        for p in sorted(muse_dir.glob("*.py"))
        if len(p.read_text(encoding="utf-8").splitlines()) >= 2500
    ]
    assert oversized == [], f"Modules >= 2,500 lines detected: {oversized}"


def test_progress_and_capability_registry_speed_and_parity_guard(tmp_path: Path) -> None:
    """Guard R21: ProgressEventStore indexes + CapabilityRegistry.find_by_capability pre-filter & parity."""
    from datetime import datetime, timedelta, timezone
    from muse.progress import ProgressEventStore
    from muse.capabilities import CapabilityRegistry

    # 1. ProgressEventStore indexes & query budget
    p_db = tmp_path / "progress.sqlite3"
    with ProgressEventStore(p_db) as store:
        idx_names = {row["name"] for row in store._connection.execute("PRAGMA index_list(progress_events)").fetchall()}
        assert "idx_progress_events_subj_created_id" in idx_names
        assert "idx_progress_events_created_cat_ev" in idx_names
        assert "idx_progress_events_fail_created" in idx_names

        base_ts = datetime.now(timezone.utc) - timedelta(hours=12)
        rows = [
            (
                f"ev{i:05d}",
                "task" if i % 2 == 0 else "research",
                f"subj-{i % 50}",
                "failed" if i % 5 == 0 else "succeeded",
                f"summary {i}",
                (base_ts + timedelta(seconds=i * 30)).isoformat(),
                f"err_{i % 5}" if i % 5 == 0 else None,
            )
            for i in range(600)
        ]
        store._connection.executemany(
            "INSERT INTO progress_events (id, category, subject_id, event, summary, created_at, error_code) VALUES (?,?,?,?,?,?,?)",
            rows,
        )
        store._connection.commit()

        since = datetime.now(timezone.utc) - timedelta(hours=8)
        t0 = time.perf_counter()
        for _ in range(25):
            ev_subj = store.list_events(subject_id="subj-3", limit=20)
            counts = store.aggregate_event_counts(since=since)
            fails = store.aggregate_failure_codes(since=since)
        p_ms = (time.perf_counter() - t0) * 1000.0
        assert len(ev_subj) == 12
        assert sum(counts.values()) > 0
        assert sum(fails.values()) > 0
        assert p_ms < 250.0, f"ProgressEventStore regression: {p_ms:.2f} ms"

    # 2. CapabilityRegistry.find_by_capability ASCII + CJK parity & speed
    c_db = tmp_path / "caps.sqlite3"
    with CapabilityRegistry(c_db) as reg:
        for i in range(200):
            reg.register(
                capability_id=f"cap-{i:03d}",
                name=f"Cap {i}",
                domain=f"domain_{i % 4}",
                description=f"desc {i}",
                capabilities=[f"skill_{i % 20}", f"能力_{i % 20}"],
                status="ready" if i % 2 == 0 else "disabled",
            )
        t0 = time.perf_counter()
        for _ in range(50):
            ascii_hits = reg.find_by_capability("skill_4", status="ready")
            cjk_hits = reg.find_by_capability("能力_4", status="ready")
        c_ms = (time.perf_counter() - t0) * 1000.0
        expected_ids = [f"cap-{i:03d}" for i in range(200) if i % 2 == 0 and i % 20 == 4]
        assert sorted(x["capability_id"] for x in ascii_hits) == expected_ids
        assert sorted(x["capability_id"] for x in cjk_hits) == expected_ids
        assert c_ms < 250.0, f"CapabilityRegistry.find_by_capability regression: {c_ms:.2f} ms"


def test_improvement_store_list_proposals_batched_speed_and_parity_guard(tmp_path: Path) -> None:
    """Guard R22: ImprovementStore.list_proposals must use batched O(1) queries with exact get() parity."""
    from muse.improvement import ImprovementStore

    db_path = tmp_path / "improvement.sqlite3"
    with ImprovementStore(db_path) as store:
        idx_names = {
            row["name"]
            for table in ("improvement_proposals", "improvement_sources", "improvement_events", "improvement_validations")
            for row in store.connection.execute(f"PRAGMA index_list({table})").fetchall()
        }
        assert "idx_improvement_proposals_status_prio" in idx_names
        assert "idx_improvement_sources_proposal" in idx_names
        assert "idx_improvement_events_proposal" in idx_names
        assert "idx_improvement_validations_proposal" in idx_names

        for i in range(100):
            p = store.create_proposal(
                f"Proposal {i}",
                f"Problem {i}",
                f"Hypothesis {i}",
                priority=(i % 5) * 10 + 10,
                source_feedback_id=f"fb-{i}",
            )
            store.add_source(p["id"], title=f"Src {i}", url=f"https://example.com/{i}")

        t0 = time.perf_counter()
        for _ in range(10):
            all_items = store.list_proposals()
            proposed_items = store.list_proposals(status="proposed")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        assert len(all_items) == 100
        assert all_items == proposed_items
        for sample in (all_items[0], all_items[50], all_items[-1]):
            assert sample == store.get(sample["id"])
        assert elapsed_ms < 250.0, f"ImprovementStore.list_proposals regression: {elapsed_ms:.2f} ms"


def test_research_knowledge_claim_evidence_and_candidates_batched_guard(tmp_path: Path) -> None:
    """Guard R23: list_claim_evidence & list_source_identity_candidates must run O(1) batched SQL queries."""
    import json
    from muse.research_knowledge import ResearchKnowledgeStore

    db_path = tmp_path / "research_knowledge.sqlite3"
    store = ResearchKnowledgeStore(db_path)
    try:
        conn = store.connection
        now = "2026-12-10T10:00:00Z"
        with conn:
            conn.execute(
                "INSERT INTO knowledge_nodes(id,node_type,natural_key,title,summary,status,external_ref,metadata_json,provenance_json,created_at,updated_at,deleted_at) "
                "VALUES('claim_1','claim','claim:c1','Claim 1','Summary','active','claim://c1','{}','{}',?,?,NULL)",
                (now, now),
            )
            for i in range(60):
                sid = f"src_{i:03d}"
                eid = f"ev_{i:03d}"
                meta = json.dumps({"rank": i}) if i % 2 == 0 else "{}"
                conn.execute(
                    "INSERT INTO knowledge_nodes(id,node_type,natural_key,title,summary,status,external_ref,metadata_json,provenance_json,created_at,updated_at,deleted_at) "
                    "VALUES(?,'source',?,?,'Summary','active',?,?,'{}',?,?,NULL)",
                    (sid, f"source:{i}", f"Source {i}", f"https://example.com/{i}", meta, now, now),
                )
                conn.execute(
                    "INSERT INTO claim_evidence(id,claim_id,source_node_id,direction,evidence_type,quality,independence,search_query,notes,created_at) "
                    "VALUES(?,'claim_1',?,'support_search_candidate','primary_source','high','independent','q','n',?)",
                    (eid, sid, now),
                )
                for r in range(2):
                    rid = f"rev_{i:03d}_{r}"
                    conn.execute(
                        "INSERT INTO claim_evidence_reviews(id,claim_evidence_id,reviewer_id,verdict,quality,independence,rationale,reviewed_at) "
                        "VALUES(?,?,'rev_0','supports','high','independent','rationale',?)",
                        (rid, eid, now),
                    )
                    for c in range(2):
                        cid = f"cit_{i:03d}_{r}_{c}"
                        conn.execute(
                            "INSERT INTO claim_evidence_review_citations(id,review_id,source_url,source_sha256,excerpt,start_char,end_char,excerpt_sha256,fetched_at,content_type,created_at) "
                            "VALUES(?,?,?,?,'quote',0,5,?,?,'text/plain',?)",
                            (cid, rid, f"https://cite.example.com/{i}/{r}/{c}", "a" * 64, "b" * 64, now, now),
                        )
                        conn.execute(
                            "INSERT INTO knowledge_events(event_id,entity_type,entity_id,event_type,payload_json,created_at) "
                            "VALUES(?,'task',?,'citation_freshness_checked',?,?)",
                            (f"ke_{i:03d}_{r}_{c}", eid, json.dumps({"citation_id": cid, "status": "fresh", "http_status": 200}), now),
                        )
            for i in range(60):
                conn.execute(
                    "INSERT INTO source_relationships(id,source_node_id,related_source_node_id,relationship,confidence,basis,reviewer_id,created_at) "
                    "VALUES(?,?,?,'same_publisher','high','Same org','rev_0',?)",
                    (f"rel_{i:03d}", f"src_{i:03d}", f"src_{(i + 1) % 60:03d}", now),
                )
                cid = f"cand_{i:03d}"
                conn.execute(
                    "INSERT INTO source_identity_candidates(id,source_node_id,related_source_node_id,candidate_type,confidence,evidence_json,created_at) "
                    "VALUES(?,?,?,'same_publisher',0.9,?,?)",
                    (cid, f"src_{i:03d}", f"src_{(i + 1) % 60:03d}", json.dumps({"signal": "domain"}), now),
                )
                conn.execute(
                    "INSERT INTO source_identity_candidate_reviews(id,candidate_id,reviewer_id,decision,rationale,reviewed_at) "
                    "VALUES(?,?,'rev_0','accepted','ok',?)",
                    (f"crev_{i:03d}", cid, now),
                )

        ev_queries = [0]
        conn.set_trace_callback(lambda _sql: ev_queries.__setitem__(0, ev_queries[0] + 1))
        t0 = time.perf_counter()
        ev_items = store.list_claim_evidence("claim_1", limit=100)
        ev_ms = (time.perf_counter() - t0) * 1000.0
        conn.set_trace_callback(None)

        assert len(ev_items) == 60
        assert ev_queries[0] <= 6, f"list_claim_evidence N+1 regression: {ev_queries[0]} SQL queries"
        assert ev_ms < 100.0, f"list_claim_evidence latency regression: {ev_ms:.2f} ms"
        sample = ev_items[0]
        assert len(sample["reviews"]) == 2
        assert len(sample["reviews"][0]["citations"]) == 2
        assert sample["reviews"][0]["citations"][0]["freshness"]["status"] == "fresh"
        assert len(sample["source_relationships"]) == 2

        cand_queries = [0]
        conn.set_trace_callback(lambda _sql: cand_queries.__setitem__(0, cand_queries[0] + 1))
        t0 = time.perf_counter()
        cands = store.list_source_identity_candidates(status="all", limit=100)
        cand_ms = (time.perf_counter() - t0) * 1000.0
        conn.set_trace_callback(None)

        assert len(cands) == 60
        assert cand_queries[0] <= 2, f"list_source_identity_candidates N+1 regression: {cand_queries[0]} SQL queries"
        assert cand_ms < 50.0, f"list_source_identity_candidates latency regression: {cand_ms:.2f} ms"
        assert len(cands[0]["reviews"]) == 1
        assert cands[0]["status"] == "accepted"
    finally:
        store.close()


def test_autonomy_refresh_and_memory_causal_timeline_batched_guard(tmp_path: Path) -> None:
    """Guard R24: AutonomyPlanStore.refresh_execution_status & MemoryLifecycle.causal_timeline must batch SQL queries."""
    import sqlite3
    from muse.autonomy import AutonomyPlanStore
    from muse.memory import MemoryStore
    from muse.memory_lifecycle import MemoryLifecycle

    tq_path = tmp_path / "tasks.sqlite3"
    ap_path = tmp_path / "autonomy.sqlite3"
    tconn = sqlite3.connect(tq_path)
    with tconn:
        tconn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, status TEXT NOT NULL)")
        for i in range(150):
            tconn.execute("INSERT INTO tasks(id, status) VALUES(?, 'succeeded')", (f"task_{i:03d}",))
    tconn.close()

    with AutonomyPlanStore(ap_path) as ap:
        now = "2026-12-10T10:00:00Z"
        with ap.connection:
            for i in range(150):
                ap.connection.execute(
                    "INSERT INTO autonomy_plans(id, fingerprint, title, plan_json, status, created_at, task_id, execution_status) "
                    "VALUES(?, ?, ?, '{}', 'approved', ?, ?, 'pending')",
                    (f"plan_{i:03d}", f"fp_{i:03d}", f"Plan {i}", now, f"task_{i:03d}"),
                )
        t0 = time.perf_counter()
        receipts = ap.refresh_execution_status(tq_path, limit=200)
        write_ms = (time.perf_counter() - t0) * 1000.0
        assert len(receipts) == 150
        assert all(r["execution_status"] == "succeeded" for r in receipts)
        assert write_ms < 100.0, f"refresh_execution_status write regression: {write_ms:.2f} ms"

        # Steady-state must issue 0 UPDATE statements
        ap_sqls: list[str] = []
        ap.connection.set_trace_callback(ap_sqls.append)
        receipts2 = ap.refresh_execution_status(tq_path, limit=200)
        ap.connection.set_trace_callback(None)
        assert receipts2 == receipts
        assert not any("UPDATE" in s.upper() for s in ap_sqls), f"Unexpected steady-state UPDATEs: {ap_sqls}"

    mem_path = tmp_path / "memory.sqlite3"
    mstore = MemoryStore(mem_path)
    try:
        engine = MemoryLifecycle(mstore)
        mids = [
            mstore.add(f"Memory {i}", source="guard", project=f"p{i % 4}")["id"]
            for i in range(80)
        ]
        for i in range(1, 80):
            engine.link(mids[(i - 1) // 3], mids[i], relation="caused", note="e", created_by="guard")

        q_count = [0]
        engine.db.set_trace_callback(lambda _s: q_count.__setitem__(0, q_count[0] + 1))
        t0 = time.perf_counter()
        tl = engine.causal_timeline(mids[0], depth=4)
        tl_ms = (time.perf_counter() - t0) * 1000.0
        engine.db.set_trace_callback(None)

        assert len(tl["events"]) == 80
        assert len(tl["edges"]) == 79
        assert q_count[0] <= 12, f"causal_timeline N+1 regression: {q_count[0]} SQL queries"
        assert tl_ms < 50.0, f"causal_timeline latency regression: {tl_ms:.2f} ms"
    finally:
        mstore.close()


def test_memory_anchors_and_mirror_batched_guard(tmp_path: Path) -> None:
    """Guard R25: MemoryLifecycle.find_by_anchor (1 SQL) & mirror_to_obsidian (2 SQL steady-state) must not regress to N+1."""
    from muse.memory import MemoryStore
    from muse.memory_lifecycle import MemoryLifecycle

    mstore = MemoryStore(tmp_path / "memory.sqlite3")
    vault = tmp_path / "vault"
    vault.mkdir()
    try:
        engine = MemoryLifecycle(mstore)
        mids = []
        for i in range(100):
            m = mstore.add(f"Anchor memory {i}", source="guard", project="p1")
            mids.append(m["id"])
            engine.add_anchor(m["id"], modality="image", uri=f"file:///img/{i}.png")
        for i in range(10):
            mstore.delete(mids[i])

        q_anchor = [0]
        engine.db.set_trace_callback(lambda _s: q_anchor.__setitem__(0, q_anchor[0] + 1))
        t0 = time.perf_counter()
        anchors = engine.find_by_anchor(modality="image")
        a_ms = (time.perf_counter() - t0) * 1000.0
        engine.db.set_trace_callback(None)
        assert len(anchors) == 90
        assert q_anchor[0] == 1, f"find_by_anchor N+1 regression: {q_anchor[0]} SQL queries"
        assert a_ms < 25.0, f"find_by_anchor latency regression: {a_ms:.2f} ms"

        engine.mirror_to_obsidian(vault)
        q_mirror = [0]
        engine.db.set_trace_callback(lambda _s: q_mirror.__setitem__(0, q_mirror[0] + 1))
        res = engine.mirror_to_obsidian(vault)
        engine.db.set_trace_callback(None)
        assert len(res["unchanged"]) == 90
        assert q_mirror[0] <= 2, f"mirror_to_obsidian N+1 regression: {q_mirror[0]} SQL queries"
    finally:
        mstore.close()


def test_research_wiki_gaps_and_memory_expiry_batched_guard(tmp_path: Path) -> None:
    """Guard R26: ResearchWiki.detect_knowledge_gaps & MemoryLifecycle due_reminders/sweep_expired must stay batched."""
    import hashlib
    from datetime import datetime, timedelta, timezone
    from muse.memory import MemoryStore
    from muse.memory_lifecycle import MemoryLifecycle
    from muse.research_wiki import ResearchWiki

    with ResearchWiki(tmp_path / "wiki.sqlite3") as wiki:
        sources = []
        for i in range(4):
            url = "https" + f"://domain{i}.local.test/doc"
            s = wiki.add_source(url, title=f"Doc {i}")
            s = wiki.mark_source_read(
                s,
                excerpt=f"Excerpt {i}",
                content_sha256=hashlib.sha256(f"src-{i}".encode()).hexdigest(),
            )
            sources.append(s)
        claims = []
        for i in range(30):
            c = wiki.add_claim(f"Guard claim {i}")
            claims.append(c)
            wiki.add_evidence(c, sources[0], stance="supports", excerpt=f"Sup {i}")
            if i % 2 == 0:
                wiki.add_evidence(c, sources[1], stance="refutes", excerpt=f"Ref {i}")
            if i % 3 == 0:
                wiki.add_alternative(c, f"Alt {i}")
        for i in range(15):
            wiki.add_failure(claims[i], f"Failure {i}", lesson=f"Lesson {i}")
        ev_ids = [r[0] for r in wiki.knowledge.connection.execute("SELECT id FROM claim_evidence LIMIT 20").fetchall()]
        with wiki.knowledge.connection:
            for idx, ev_id in enumerate(ev_ids):
                wiki.knowledge._event(
                    "task",
                    ev_id,
                    "citation_freshness_checked",
                    {"citation_id": f"cit_{idx}", "source_current": False, "outcome": "drifted"},
                )

        q_wiki = [0]
        wiki.knowledge.connection.set_trace_callback(lambda _s: q_wiki.__setitem__(0, q_wiki[0] + 1))
        t0 = time.perf_counter()
        gaps = wiki.detect_knowledge_gaps(limit=50)
        wiki_ms = (time.perf_counter() - t0) * 1000.0
        wiki.knowledge.connection.set_trace_callback(None)

        assert gaps["counts"]["contested_claims"] == 15
        assert gaps["counts"]["unaddressed_failures"] == 15
        assert gaps["counts"]["stale_citations"] == 20
        assert q_wiki[0] <= 12, f"detect_knowledge_gaps N+1 regression: {q_wiki[0]} SQL queries"
        assert wiki_ms < 50.0, f"detect_knowledge_gaps latency regression: {wiki_ms:.2f} ms"

    base_now = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
    mstore = MemoryStore(tmp_path / "memory.sqlite3")
    try:
        lc = MemoryLifecycle(mstore, clock=lambda: base_now)
        mids = []
        for i in range(80):
            m = mstore.add(f"Expiry memory {i}", source="guard", project="p1")
            mids.append(m["id"])
            lc.set_expiry(m["id"], expires_at=base_now - timedelta(hours=1), remind_before=timedelta(days=1))
        for i in range(10):
            mstore.delete(mids[i])

        q_rem = [0]
        lc.db.set_trace_callback(lambda _s: q_rem.__setitem__(0, q_rem[0] + 1))
        due = lc.due_reminders(mark=True)
        lc.db.set_trace_callback(None)
        assert len(due) == 70
        assert q_rem[0] <= 6, f"due_reminders N+1 regression: {q_rem[0]} SQL queries"

        q_sweep = [0]
        lc.db.set_trace_callback(lambda _s: q_sweep.__setitem__(0, q_sweep[0] + 1))
        t1 = time.perf_counter()
        swept = lc.sweep_expired()
        sweep_ms = (time.perf_counter() - t1) * 1000.0
        lc.db.set_trace_callback(None)
        assert len(swept) == 80
        assert q_sweep[0] <= 6, f"sweep_expired N+1 regression: {q_sweep[0]} SQL queries"
        assert sweep_ms < 50.0, f"sweep_expired latency regression: {sweep_ms:.2f} ms"
    finally:
        mstore.close()


def test_candidate_enqueuer_and_feedback_research_batched_guard(tmp_path: Path) -> None:
    """Guard R27: CandidateEnqueuer.build_plan & _complete_feedback_proposal_research must stay batched."""
    import hashlib
    import sqlite3
    from muse.autonomous_research import AutonomousResearchEngine
    from muse.candidate_enqueuer import CandidateEnqueuer, _task_key
    from muse.improvement import ImprovementStore
    from muse.research_knowledge import ResearchKnowledgeStore
    from muse.task_queue import TaskQueue

    kdb = tmp_path / "knowledge.sqlite3"
    tdb = tmp_path / "tasks.sqlite3"
    with ResearchKnowledgeStore(kdb) as ks:
        for i in range(60):
            sha = hashlib.sha256(f"guard-claim-{i}".encode()).hexdigest()
            ks.upsert_node(
                "claim",
                f"Guard hyp {i}",
                summary="s",
                external_ref=f"guard:hyp:{i}",
                status="proposed",
                metadata={
                    "epistemic_status": "creator_inspired_hypothesis_only",
                    "review_state": "not_researched",
                    "allow_external_research": True,
                    "research_status": "not_researched",
                    "content_sha256": sha,
                    "support_search_direction": f"sup {i}",
                    "counter_search_direction": f"cnt {i}",
                    "research_round": 1,
                },
            )
    with TaskQueue(tdb) as tq:
        for i in range(30):
            sha = hashlib.sha256(f"guard-claim-{i}".encode()).hexdigest()
            tq.enqueue(
                title=f"Existing {i}",
                payload={"kind": "research"},
                idempotency_key=_task_key(sha, "evidence_search", 1),
            )

    enq = CandidateEnqueuer(
        knowledge_db=kdb,
        task_db=tdb,
        handoff_dir=tmp_path / "handoff",
        topic_resolver=lambda nid: {"support_query": f"sq {nid}", "counter_query": f"cq {nid}"},
    )
    orig_connect = sqlite3.connect
    q_enq = [0]

    def traced_connect(*args, **kwargs):
        conn = orig_connect(*args, **kwargs)
        conn.set_trace_callback(lambda _s: q_enq.__setitem__(0, q_enq[0] + 1))
        return conn

    sqlite3.connect = traced_connect
    try:
        t0 = time.perf_counter()
        plan = enq.build_plan(max_candidates=60)
        enq_ms = (time.perf_counter() - t0) * 1000.0
    finally:
        sqlite3.connect = orig_connect

    assert len(plan.candidates) == 60
    assert q_enq[0] <= 12, f"CandidateEnqueuer.build_plan N+1 regression: {q_enq[0]} SQL queries"
    assert enq_ms < 50.0, f"CandidateEnqueuer.build_plan latency regression: {enq_ms:.2f} ms"

    idb = tmp_path / "improvement.sqlite3"
    with ImprovementStore(idb) as imp:
        prop = imp.create_proposal(title="Guard proposal", problem="p", hypothesis="h")
        pid = prop["id"]
        imp.transition(pid, "researching", actor="guard", note="start")
        for i in range(4):
            imp.add_source(
                pid,
                title=f"Prior {i}",
                url="https" + f"://s{i}.local.test/p",
                license_status="unknown",
                security_status="needs_review",
                notes="{}",
            )
    with ResearchKnowledgeStore(kdb) as ks:
        ks.upsert_node("idea", "Target idea", summary="t", external_ref="guard:target:idea", metadata={"improvement_proposal_id": pid})

    class NoBrowser:
        def probe_runtime(self):
            return {"runtime_ready": False, "available": False}

    agent = AutonomousResearchEngine(
        evidence_db=tmp_path / "ev.sqlite3",
        knowledge_db=kdb,
        progress_db=tmp_path / "prog.sqlite3",
        reminder_db=tmp_path / "rem.sqlite3",
        search=object(),
        reader=object(),
        ego_browser=NoBrowser(),
        workspace=tmp_path,
        improvement_db=idb,
        philosophy_db=tmp_path / "phil.sqlite3",
    )
    sources = [
        {
            "url": "https" + f"://s{i}.local.test/p",
            "title": f"Src {i}",
            "query": "sq" if i % 2 == 0 else "cq",
            "sha256": hashlib.sha256(f"x{i}".encode()).hexdigest(),
            "chars": 500,
        }
        for i in range(8)
    ]
    res = agent._complete_feedback_proposal_research(
        {"improvement_proposal_id": pid, "support_query": "sq", "counter_query": "cq"},
        {"read_source_count": 8, "sources": sources},
    )
    assert res["status"] == "ready_for_review"
    assert res["sources_added"] == 4
    assert res["sources_existing"] == 4


def test_r28_research_knowledge_experiment_bridge_philosophy_batched_guard(tmp_path: Path) -> None:
    """Guard R28: batch_resolve_nodes_by_ref, PhilosophyStore.distill_principles & AST SQL scanner."""
    import hashlib
    import sys
    from muse.philosophy import PhilosophyStore
    from muse.research_knowledge import ResearchKnowledgeStore

    kdb = tmp_path / "knowledge_r28.sqlite3"
    with ResearchKnowledgeStore(kdb) as ks:
        claim = ks.upsert_node("claim", "R28 batched claim", summary="claim summary", external_ref="r28:claim:1")
        source_refs = []
        for i in range(30):
            ref = f"r28:src:{i}"
            ks.upsert_node("source", f"Source {i}", summary="s", external_ref=ref)
            source_refs.append(ref)

        # 1. record_claim_review: 30 sources must resolve in 1 batch SELECT, not 30+ N+1 queries
        q_review = [0]
        ks.connection.set_trace_callback(lambda _s: q_review.__setitem__(0, q_review[0] + 1))
        t0 = time.perf_counter()
        reviewed = ks.record_claim_review(
            claim["id"],
            reviewer_id="reviewer:r28",
            assessment={"verdict": "supported", "rationale": "all 30 sources verified"},
            evidence_refs=source_refs,
            confidence_level="high",
        )
        review_ms = (time.perf_counter() - t0) * 1000.0
        ks.connection.set_trace_callback(None)
        assert reviewed["metadata"]["research_claim_review_verdict"] == "supported"
        assert q_review[0] <= 10, f"record_claim_review N+1 regression: {q_review[0]} SQL queries"
        assert review_ms < 50.0, f"record_claim_review latency regression: {review_ms:.2f} ms"

        # 2. transition_claim with 20 experiment runs: eliminates 3N queries (SELECT + get_node + SELECT node_type)
        exp_refs = []
        raw_hash = hashlib.sha256(b"r28-raw-output").hexdigest()
        for i in range(20):
            eref = f"r28:exp:{i}"
            ks.upsert_node(
                "experiment",
                f"Exp {i}",
                summary="ok",
                external_ref=eref,
                metadata={"status": "succeeded", "raw_evidence_sha256": raw_hash},
            )
            exp_refs.append(eref)

        select_count = [0]

        def count_node_selects(sql: str) -> None:
            if "SELECT" in sql.upper() and "knowledge_nodes" in sql:
                select_count[0] += 1

        ks.connection.set_trace_callback(count_node_selects)
        t1 = time.perf_counter()
        updated = ks.transition_claim(
            claim["id"],
            "supported",
            reviewer_id="reviewer:r28",
            evidence_refs=exp_refs,
        )
        trans_ms = (time.perf_counter() - t1) * 1000.0
        ks.connection.set_trace_callback(None)
        assert updated["status"] == "supported"
        # 1 get_node(claim) + 1 batch_resolve_nodes_by_ref + 20 _insert_edge endpoint checks + 1 final get_node
        assert select_count[0] <= 25, f"transition_claim 3N regression: {select_count[0]} knowledge_nodes SELECTs"
        assert trans_ms < 80.0, f"transition_claim latency regression: {trans_ms:.2f} ms"

        # 3. record_research_run: 30 sources resolved in 1 batch SELECT
        run_selects = [0]

        def count_source_selects(sql: str) -> None:
            if "SELECT" in sql.upper() and "knowledge_nodes" in sql and "source" in sql:
                run_selects[0] += 1

        ks.connection.set_trace_callback(count_source_selects)
        run_res = ks.record_research_run(
            run_id="r28-run-1",
            query="batched source linking",
            status="succeeded",
            source_refs=source_refs,
        )
        ks.connection.set_trace_callback(None)
        assert run_res["linked_source_count"] == 30
        assert run_selects[0] <= 2, f"record_research_run source N+1 regression: {run_selects[0]} source SELECTs"

    # 4. PhilosophyStore.distill_principles: batched SELECT + executemany
    pdb = tmp_path / "philosophy_r28.sqlite3"
    with PhilosophyStore(pdb) as ps:
        exp = ps.capture_experience(
            "reflection",
            "evidence test verify failure rollback experiment honest audit scope safety",
            source_ref="r28:phil:1",
        )
        q_phil = [0]
        ps.connection.set_trace_callback(lambda _s: q_phil.__setitem__(0, q_phil[0] + 1))
        matched = ps.distill_principles(exp["id"])
        ps.connection.set_trace_callback(None)
        assert len(matched) >= 2
        assert q_phil[0] <= 8, f"PhilosophyStore.distill_principles N+1 regression: {q_phil[0]} SQL queries"

    # 5. AST SQL scanner enhancement: filters constant small-literal loops & clears R28 targets
    scripts_dir = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import muse_self_improve

    scan = muse_self_improve.scan_sql_n_plus_one_hotspots(Path(__file__).resolve().parents[1] / "src" / "muse", max_findings=50)
    assert scan["filtered_constant_loops"] >= 1
    flagged = {(h["module"], h["function"]) for h in scan["top_hotspots"]}
    for cleared in (
        ("research_knowledge", "transition_claim"),
        ("research_knowledge", "record_claim_review"),
        ("research_knowledge", "record_research_run"),
        ("research_knowledge", "record_classified_failure_experiment"),
        ("experiment_bridge", "review_claim"),
        ("philosophy", "distill_principles"),
    ):
        assert cleared not in flagged, f"R28 hotspot still flagged: {cleared}"


def test_r29_governance_migration_commerce_reconcile_and_sql_scanner_guard(tmp_path: Path) -> None:
    """Guard R29: batched task migration (616->20 SQL), single-scan ledger reconcile & AST iter-query precision."""
    import sqlite3
    import sys
    from muse.commerce_attribution import reconcile_attribution_with_ledger
    from muse.task_queue import TaskQueue
    from muse.task_store_governance import migrate_tasks_to_authoritative_db

    # 1. migrate_tasks_to_authoritative_db: 100 tasks + 100 events must run in batched SQL (<=25 calls)
    src = tmp_path / "src_tasks_r29.sqlite3"
    dst = tmp_path / "dst_tasks_r29.sqlite3"
    with TaskQueue(src) as sq, TaskQueue(dst) as _dq:
        for i in range(100):
            sq.enqueue(f"R29 Task {i}", {"kind": "r29_guard", "idx": i})

    real_connect = sqlite3.connect
    q_count = [0]

    class _CountingConn(sqlite3.Connection):
        def execute(self, sql, *args, **kwargs):
            q_count[0] += 1
            return super().execute(sql, *args, **kwargs)

        def executemany(self, sql, *args, **kwargs):
            q_count[0] += 1
            return super().executemany(sql, *args, **kwargs)

    def _patched_connect(*args, **kwargs):
        kwargs.setdefault("factory", _CountingConn)
        return real_connect(*args, **kwargs)

    sqlite3.connect = _patched_connect
    try:
        res = migrate_tasks_to_authoritative_db(src, dst, backup_dir=tmp_path / "bak", dry_run=False)
        mig_queries = q_count[0]

        # 2. reconcile_attribution_with_ledger: single SELECT per table across id/event_id/external_id
        ws = tmp_path / "ws_r29"
        (ws / "data" / "commerce").mkdir(parents=True)
        ldb = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
        lc = real_connect(str(ldb))
        for tbl in ("ledger_entries", "settlements", "payouts"):
            lc.execute(f"CREATE TABLE {tbl} (id TEXT, event_id TEXT, external_id TEXT, amount INTEGER)")
            lc.executemany(
                f"INSERT INTO {tbl} VALUES (?, ?, ?, ?)",
                [(f"{tbl}-id-{i}", f"{tbl}-ev-{i}", f"{tbl}-ext-{i}", i) for i in range(200)],
            )
        lc.commit()
        lc.close()

        q_count[0] = 0
        rec = reconcile_attribution_with_ledger(ws)
        rec_queries = q_count[0]
    finally:
        sqlite3.connect = real_connect

    assert res["ok"] is True
    assert res["migrated_tasks"] == 100
    assert res["migrated_events"] == 100
    assert mig_queries <= 25, f"migrate_tasks_to_authoritative_db N+1 regression: {mig_queries} SQL queries"
    assert rec["reconciliation_ok"] is True
    assert rec_queries <= 8, f"reconcile_attribution_with_ledger multi-scan regression: {rec_queries} SQL queries"

    # 3. AST SQL scanner precision: iter-only queries are filtered, body N+1 queries are caught, R29 targets cleared
    scripts_dir = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import muse_self_improve

    scan = muse_self_improve.scan_sql_n_plus_one_hotspots(Path(__file__).resolve().parents[1] / "src" / "muse", max_findings=50)
    assert scan["filtered_iter_queries"] >= 10
    flagged = {(h["module"], h["function"]) for h in scan["top_hotspots"]}
    for cleared in (
        ("task_store_governance", "migrate_tasks_to_authoritative_db"),
        ("inspiration_evolution", "_build_inspiration_context"),
        ("research_knowledge", "claim_dossier"),
    ):
        assert cleared not in flagged, f"R29 hotspot/false-positive still flagged: {cleared}"
