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
