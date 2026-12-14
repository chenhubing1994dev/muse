"""Phase 2 Deepening Tests: Fascon v1.0.0 ABI v10003 native kernels wired into Muse hot paths."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from muse.cyber_cosmos_knowledge import build_knowledge_graph
from muse.fascon_api import handle_fascon_get, handle_fascon_post
from muse.fascon_core import (
    FasconPipelineScheduler,
    fascon_core_info,
    frame_luma_diagnostics_fascon,
    kg_bfs_distances_fascon,
    search_vectors_cosine_topk_fascon,
    sidechain_duck_mix_fascon,
)
from muse.fascon_provenance import FasconProvenanceSigner, FasconSecretVault
from muse.fascon_queue_bridge import bridge_stats, validate_task_dependency_dag
from muse.task_queue import TaskQueue

pytestmark = pytest.mark.skipif(
    not fascon_core_info().get("available", False),
    reason="muse_fascon_core native shared library not built on this host",
)


def test_fascon_abi_v10003_all_nine_pillars_ready() -> None:
    info = fascon_core_info()
    assert info["available"] is True
    assert info["abi_version"] >= 10003
    pillars = info["pillars"]
    expected = {
        "dsp_7_kernels",
        "true_soa_telemetry_65536",
        "seq_pipeline_scheduler_4096",
        "bump_arena_dag_validator_256",
        "pqc_crypto_sha3_chacha_mldsa65",
        "sidechain_duck_mix_f64",
        "frame_luma_diagnostics_u8",
        "vector_cosine_topk_f32",
        "kg_bfs_bump_arena_256",
    }
    assert expected.issubset(pillars.keys())
    for key in expected:
        assert pillars[key] is True, f"pillar {key} should be active"


def test_track1_task_queue_live_bridge_and_dag_validation(tmp_path: Path) -> None:
    FasconPipelineScheduler.clear()
    db_path = tmp_path / "tasks.db"
    queue = TaskQueue(db_path)

    t1 = queue.enqueue("Step A: Gather script", {"kind": "demo", "step": 1}, priority=80)
    t2 = queue.enqueue("Step B: Render TTS", {"kind": "demo", "step": 2}, priority=60, depends_on=(t1["id"],))

    stats = bridge_stats()
    assert stats["tracked_tasks"] >= 2
    sched = FasconPipelineScheduler.summary()
    assert sched["live_jobs"] >= 2

    claimed = queue.claim_next(worker_id="worker-phase2")
    assert claimed is not None and claimed["id"] == t1["id"]
    queue.finish(t1["id"], status="succeeded", result={"ok": True}, worker_id="worker-phase2")

    claimed2 = queue.claim_next(worker_id="worker-phase2")
    assert claimed2 is not None and claimed2["id"] == t2["id"]
    queue.finish(t2["id"], status="succeeded", result={"ok": True}, worker_id="worker-phase2")

    sched_after = FasconPipelineScheduler.summary()
    assert sched_after["done"] >= 2

    # Verify DAG validator detects an induced cycle cleanly
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute(
            "UPDATE tasks SET depends_on_json = ? WHERE id = ?",
            (json.dumps([t2["id"]]), t1["id"]),
        )
        conn.commit()
        dag_check = validate_task_dependency_dag(conn, "synthetic-cycle-node", [t1["id"]])
        assert dag_check is not None
        assert dag_check["valid"] is False
        assert dag_check["reason"] == "cycle_detected"


def test_track2_frame_luma_diagnostics_exact_parity_with_numpy() -> None:
    rng = np.random.default_rng(42)
    gray = rng.integers(0, 256, size=(360, 640), dtype=np.uint8)
    native = frame_luma_diagnostics_fascon(gray)
    assert native is not None

    ref_mean = float(gray.mean())
    ref_std = float(gray.std())
    ref_p05, ref_p50, ref_p95 = [float(x) for x in np.percentile(gray, [5, 50, 95])]
    ref_shadow = float((gray < 16).mean())
    ref_hi = float((gray > 245).mean())

    assert abs(native["mean_luma"] - ref_mean) < 1e-6
    assert abs(native["contrast_stddev"] - ref_std) < 1e-6
    assert abs(native["p05_luma"] - ref_p05) <= 1.0
    assert abs(native["median_luma"] - ref_p50) <= 1.0
    assert abs(native["p95_luma"] - ref_p95) <= 1.0
    assert abs(native["shadow_fraction"] - ref_shadow) < 1e-9
    assert abs(native["highlight_fraction"] - ref_hi) < 1e-9


def test_track2_sidechain_duck_mix_attenuates_bgm_during_speech_and_limits_peaks() -> None:
    sr = 24000
    n = 12000
    t = np.arange(n, dtype=np.float64) / sr
    voice = np.zeros(n, dtype=np.float64)
    # Speech burst in middle third
    voice[4000:8000] = 0.65 * np.sin(2.0 * np.pi * 220.0 * t[4000:8000])
    bgm = 0.50 * np.sin(2.0 * np.pi * 440.0 * t)

    mixed = sidechain_duck_mix_fascon(
        voice,
        bgm,
        sample_rate=sr,
        voice_gain=1.0,
        base_gain=0.40,
        duck_gain=0.05,
        threshold=0.05,
        ceiling=0.90,
    )
    assert mixed is not None
    assert len(mixed) == n
    assert float(np.max(np.abs(mixed))) <= 0.90 + 1e-6

    # Verify BGM component during speech is ducked below its silent-region amplitude
    bgm_only_residual = mixed - voice
    silent_rms = float(np.sqrt(np.mean(bgm_only_residual[1000:3000] ** 2)))
    speech_rms = float(np.sqrt(np.mean(bgm_only_residual[5500:7500] ** 2)))
    assert speech_rms < silent_rms * 0.45


def test_track3_vector_cosine_topk_matches_numpy_reference() -> None:
    rng = np.random.default_rng(7)
    matrix = rng.standard_normal((512, 128), dtype=np.float32)
    query = rng.standard_normal(128, dtype=np.float32)

    hits = search_vectors_cosine_topk_fascon(query, matrix, top_k=8)
    assert hits is not None
    assert len(hits) == 8

    # NumPy exact reference
    q_norm = np.linalg.norm(query)
    m_norms = np.linalg.norm(matrix, axis=1)
    ref_scores = (matrix @ query) / (m_norms * q_norm)
    ref_order = np.argsort(-ref_scores)[:8]

    assert [idx for idx, _ in hits] == [int(i) for i in ref_order]
    for (idx, sc), ref_i in zip(hits, ref_order):
        assert abs(sc - float(ref_scores[ref_i])) < 1e-4


def test_track3_kg_bfs_and_cyber_cosmos_knowledge_topology(tmp_path: Path) -> None:
    # Direct native BFS parity check including an unreachable island
    bfs = kg_bfs_distances_fascon(6, 0, [(0, 1), (1, 2), (0, 3), (3, 4)])
    assert bfs is not None
    assert bfs["distances"] == [0, 1, 2, 1, 2, -1]
    assert bfs["reachable_count"] == 5
    assert bfs["max_hops"] == 2

    # End-to-end SQLite knowledge DB -> build_knowledge_graph
    kg_db = tmp_path / "knowledge.db"
    with sqlite3.connect(kg_db) as conn:
        conn.executescript(
            """
            CREATE TABLE knowledge_nodes (
                id TEXT PRIMARY KEY,
                node_type TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT NOT NULL,
                metadata_json TEXT,
                updated_at TEXT,
                deleted_at TEXT
            );
            CREATE TABLE knowledge_edges (
                id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                edge_type TEXT NOT NULL,
                created_at TEXT
            );
            CREATE TABLE claim_evidence (id TEXT PRIMARY KEY);
            """
        )
        nodes = [
            ("n-hub", "topic", "Fascon Core", "Hub node", "active", "{}", "2026-12-13T10:05:00Z", None),
            ("n-dsp", "concept", "Fast Math DSP", "Audio kernel", "active", "{}", "2026-12-13T10:01:00Z", None),
            ("n-pqc", "concept", "ML-DSA-65", "PQC signing", "active", "{}", "2026-12-13T10:02:00Z", None),
            ("n-leaf", "note", "Manifest Sig", "Leaf node", "active", "{}", "2026-12-13T10:03:00Z", None),
        ]
        conn.executemany("INSERT INTO knowledge_nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?)", nodes)
        edges = [
            ("e1", "n-hub", "n-dsp", "uses", "2026-12-13T10:00:00Z"),
            ("e2", "n-hub", "n-pqc", "uses", "2026-12-13T10:01:00Z"),
            ("e3", "n-pqc", "n-leaf", "produces", "2026-12-13T10:02:00Z"),
        ]
        conn.executemany("INSERT INTO knowledge_edges VALUES (?, ?, ?, ?, ?)", edges)
        conn.commit()

    graph = build_knowledge_graph(kg_db, limit=16)
    topo = graph["fascon_topology"]
    assert topo is not None
    assert topo["engine"] == "fascon-bump-arena-bfs"
    assert topo["hub_node_id"] == "n-hub"
    assert topo["reachable_count"] == 4
    assert topo["max_hops"] == 2
    by_id = {n["id"]: n["hop_distance"] for n in graph["nodes"]}
    assert by_id == {"n-hub": 0, "n-dsp": 1, "n-pqc": 1, "n-leaf": 2}


def test_track4_secret_vault_and_pqc_manifest_provenance(tmp_path: Path) -> None:
    secret_payload = {"token_label": "fixture-demo-1234", "scope": ["local", "pqc"]}
    env = FasconSecretVault.seal_json(secret_payload, passphrase="muse-phase2-vault-pass")
    assert env["algorithm"] == "ChaCha20-Poly1305"
    opened = FasconSecretVault.open_json(env, passphrase="muse-phase2-vault-pass")
    assert opened == secret_payload

    with pytest.raises(ValueError):
        FasconSecretVault.open_json(env, passphrase="wrong-passphrase")

    # Vaulted persistent ML-DSA-65 keypair round-trip
    key_file = tmp_path / "vault" / "mldsa65.vault.json"
    pk1, sk1 = FasconProvenanceSigner.load_or_create_vaulted_keypair(key_file, passphrase="vault-secret")
    pk2, sk2 = FasconProvenanceSigner.load_or_create_vaulted_keypair(key_file, passphrase="vault-secret")
    assert pk1 == pk2 and sk1 == sk2

    manifest = {
        "schema_version": 1,
        "pack_id": "pack-demo-001",
        "files": {"final.mp4": {"sha256": "a" * 64}},
    }
    prov = FasconProvenanceSigner.sign_manifest_dict(manifest, keypair=(pk1, sk1))
    assert prov is not None
    assert prov["algorithm"] == "ML-DSA-65+SHA3-256"
    signed_manifest = {**manifest, "pqc_provenance": prov}
    assert FasconProvenanceSigner.verify_manifest_dict(signed_manifest, expected_public_key=pk1) is True

    # Tamper detection
    tampered = {**signed_manifest, "pack_id": "pack-tampered-999"}
    assert FasconProvenanceSigner.verify_manifest_dict(tampered, expected_public_key=pk1) is False


def test_phase2_http_api_routes_round_trip() -> None:
    code, status_body = handle_fascon_get("/api/v1/fascon/status")
    assert code == 200
    assert status_body["abi_version"] >= 10003
    assert "queue_bridge" in status_body

    code, vec_body = handle_fascon_post(
        "/api/v1/fascon/vector/topk",
        json.dumps({"query": [1.0, 0.0, 0.0], "matrix": [[0.0, 1.0, 0.0], [0.98, 0.02, 0.0], [-1.0, 0.0, 0.0]], "top_k": 2}).encode(),
    )
    assert code == 200
    assert vec_body["hits"][0]["index"] == 1
    assert vec_body["hits"][0]["score"] > 0.99

    code, bfs_body = handle_fascon_post(
        "/api/v1/fascon/kg/bfs",
        json.dumps({"node_count": 4, "source_idx": 0, "edges": [[0, 1], [1, 2], [2, 3]]}).encode(),
    )
    assert code == 200
    assert bfs_body["bfs"]["distances"] == [0, 1, 2, 3]

    code, duck_body = handle_fascon_post(
        "/api/v1/fascon/audio/duck-mix",
        json.dumps({"voice": [0.0, 0.4, 0.5, 0.0], "bgm": [0.3, 0.3, 0.3, 0.3], "sample_rate": 24000}).encode(),
    )
    assert code == 200
    assert duck_body["samples"] == 4
    assert duck_body["peak_abs"] <= 0.95

    code, luma_body = handle_fascon_post(
        "/api/v1/fascon/visual/luma-stats",
        json.dumps({"pixels": [10, 20, 128, 240, 250]}).encode(),
    )
    assert code == 200
    assert abs(luma_body["luma"]["mean_luma"] - 129.6) < 1e-6
