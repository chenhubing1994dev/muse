"""Phase 3 Full Optimization Tests: Fascon v1.0.0 ABI v10004 (13 native pillars)."""
from __future__ import annotations

import hashlib
import json
import math
import wave
from pathlib import Path

import numpy as np
import pytest

from muse.fascon_api import handle_fascon_post
from muse.fascon_core import (
    audio_loudness_stats_fascon,
    fascon_core_info,
    frame_diff_diagnostics_fascon,
    kg_bfs_distances_fascon,
    laplacian_sharpness_var_fascon,
    rrf_hybrid_rerank_fascon,
    simhash64_text,
    simhash_find_near_dups_fascon,
)
from muse.fascon_provenance import (
    build_tamper_evident_chain,
    hash_files_sha3_256_fascon,
    verify_tamper_evident_chain,
)
from muse.memory import MemoryStore
from muse.video_audio_mix import master_voice_bgm_wav_fascon

pytestmark = pytest.mark.skipif(
    not fascon_core_info().get("available", False),
    reason="muse_fascon_core native shared library not built on this host",
)


def test_fascon_abi_v10004_all_thirteen_pillars_ready() -> None:
    info = fascon_core_info()
    assert info["available"] is True
    assert info["abi_version"] >= 10004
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
        "audio_loudness_stats_f64",
        "visual_laplacian_diff_u8",
        "memory_rrf_hybrid_rerank_f32",
        "memory_simhash_dedup_u64",
    }
    assert expected.issubset(pillars.keys())
    for key in expected:
        assert pillars[key] is True, f"pillar {key} should be active"


def test_zero_copy_kg_bfs_matches_tuple_mode() -> None:
    edges = [(0, 1), (1, 2), (2, 3), (0, 4), (4, 5)]
    from_u32 = np.array([u for u, _ in edges], dtype=np.uint32)
    to_u32 = np.array([v for _, v in edges], dtype=np.uint32)

    r_tuple = kg_bfs_distances_fascon(7, 0, edges)
    r_zcopy = kg_bfs_distances_fascon(7, 0, edge_from_u32=from_u32, edge_to_u32=to_u32)
    assert r_tuple is not None and r_zcopy is not None
    assert r_tuple == r_zcopy
    assert r_zcopy["distances"] == [0, 1, 2, 3, 1, 2, -1]


def test_audio_loudness_stats_and_native_wav_mastering(tmp_path: Path) -> None:
    sr = 24000
    t = np.arange(sr, dtype=np.float64) / sr
    sig = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    stats = audio_loudness_stats_fascon(sig, target_rms_dbfs=-16.0, ceiling=0.90)
    assert stats is not None
    expected_rms_db = 20.0 * math.log10(float(np.sqrt(np.mean(sig ** 2))))
    assert abs(stats["all_rms_dbfs"] - expected_rms_db) < 1e-6
    assert abs(stats["peak_abs"] - float(np.max(np.abs(sig)))) < 1e-9
    assert stats["clip_count"] == 0
    assert 0.1 < stats["recommended_gain"] < 4.0

    # End-to-end native WAV voice + BGM mastering
    voice_wav = tmp_path / "voice.wav"
    bgm_wav = tmp_path / "bgm.wav"
    out_wav = tmp_path / "mastered.wav"
    for p, wave_arr in [
        (voice_wav, sig),
        (bgm_wav, 0.40 * np.sin(2.0 * np.pi * 110.0 * t)),
    ]:
        pcm = np.clip(np.round(wave_arr * 32767.0), -32768, 32767).astype("<i2").tobytes()
        with wave.open(str(p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm)

    receipt = master_voice_bgm_wav_fascon(voice_wav, bgm_wav, out_wav)
    assert receipt["engine"] == "fascon-native-audio-master-v1"
    assert out_wav.is_file() and out_wav.stat().st_size > sr
    assert receipt["mix_post_stats"]["peak_abs"] <= 0.90 + 1e-4


def test_visual_laplacian_and_frame_diff_exact_opencv_parity() -> None:
    cv2 = pytest.importorskip("cv2")
    rng = np.random.default_rng(12345)
    frame_a = rng.integers(0, 256, size=(360, 640), dtype=np.uint8)
    frame_b = rng.integers(0, 256, size=(360, 640), dtype=np.uint8)

    native_lap = laplacian_sharpness_var_fascon(frame_a)
    cv_lap = float(cv2.Laplacian(frame_a, cv2.CV_64F).var())
    assert native_lap is not None
    assert abs(native_lap - cv_lap) < 1e-6

    native_diff = frame_diff_diagnostics_fascon(frame_a, frame_b, change_thresh=24)
    assert native_diff is not None
    ref_mad = float(cv2.absdiff(frame_a, frame_b).mean())
    ref_delta = abs(float(frame_a.astype(np.float64).mean()) - float(frame_b.astype(np.float64).mean()))
    ref_chg = float((np.abs(frame_a.astype(np.int16) - frame_b.astype(np.int16)) >= 24).mean())

    assert abs(native_diff["mean_abs_diff"] - ref_mad) < 1e-6
    assert abs(native_diff["mean_luma_delta"] - ref_delta) < 1e-6
    assert abs(native_diff["changed_fraction"] - ref_chg) < 1e-9


def test_memory_hybrid_rerank_and_simhash_dedup(tmp_path: Path) -> None:
    rng = np.random.default_rng(99)
    n = 512
    vec = rng.random(n, dtype=np.float32)
    lex = rng.random(n, dtype=np.float32)
    rec = rng.random(n, dtype=np.float32)
    ranks = np.arange(1, n + 1, dtype=np.uint32)

    hits = rrf_hybrid_rerank_fascon(vec, lex, rec, ranks, top_k=10)
    assert hits is not None and len(hits) == 10
    ref = 0.55 * vec + 0.30 * lex + 0.15 * rec + 1.0 / (60.0 + ranks.astype(np.float32))
    ref_top = np.argsort(-ref)[:10]
    assert [idx for idx, _ in hits] == [int(i) for i in ref_top]

    # Exact SimHash Hamming parity
    fps = [0x0000000000000000, 0x0000000000000003, 0xFFFFFFFFFFFFFFFF, 0x0000000000000001]
    pairs = simhash_find_near_dups_fascon(fps, max_hamming=2)
    assert pairs == [(0, 1, 2), (0, 3, 1), (1, 3, 1)]

    # End-to-end MemoryStore hybrid recall & near-duplicate detection
    store = MemoryStore(tmp_path / "memory.db")
    try:
        m1 = store.add("Fascon 原生核心加速 Muse 视频剪辑与音频混音流程", source="bench", project="muse")
        m2 = store.add("Fascon 原生核心加速 Muse 视频剪辑与音频混音任务", source="bench", project="muse")
        m3 = store.add("完全不同的天文望远镜光学镜片抛光参数记录", source="notes", project="muse")

        results = store.search_hybrid(
            "Fascon 音频混音",
            vector_scores_by_id={m1["id"]: 0.92, m2["id"]: 0.85, m3["id"]: 0.05},
            project="muse",
            limit=3,
        )
        assert results and results[0]["id"] == m1["id"]
        assert results[0]["hybrid_score"] > results[-1]["hybrid_score"]

        dups = store.find_near_duplicates(project="muse", max_hamming=20)
        assert any(d["left_id"] == m1["id"] and d["right_id"] == m2["id"] for d in dups)
    finally:
        store.close()


def test_sha3_batch_file_hashing_and_tamper_evident_chain(tmp_path: Path) -> None:
    f1 = tmp_path / "a.bin"
    f2 = tmp_path / "b.txt"
    f1.write_bytes(b"muse-fascon-native-sha3-payload" * 1024)
    f2.write_text("hello pqc world", encoding="utf-8")

    digests = hash_files_sha3_256_fascon([f1, f2])
    assert digests["a.bin"] == hashlib.sha3_256(f1.read_bytes()).hexdigest()
    assert digests["b.txt"] == hashlib.sha3_256(f2.read_bytes()).hexdigest()

    chain = build_tamper_evident_chain([{"event": "pack_built"}, {"event": "qa_passed"}])
    assert verify_tamper_evident_chain(chain) is True
    chain[0]["record"]["event"] = "tampered"
    assert verify_tamper_evident_chain(chain) is False


def test_phase3_http_api_routes() -> None:
    st, body = handle_fascon_post(
        "/api/v1/fascon/audio/loudness",
        json.dumps({"samples": [0.1, -0.3, 0.25, -0.2], "target_rms_dbfs": -16.0}).encode(),
    )
    assert st == 200 and body["loudness"]["samples"] == 4

    frame_a = [[10, 10, 10, 10], [10, 200, 200, 10], [10, 200, 200, 10], [10, 10, 10, 10]]
    frame_b = [[20, 20, 20, 20], [20, 180, 180, 20], [20, 180, 180, 20], [20, 20, 20, 20]]
    st, body = handle_fascon_post(
        "/api/v1/fascon/visual/sharpness-diff",
        json.dumps({"frame_a": frame_a, "frame_b": frame_b}).encode(),
    )
    assert st == 200 and body["sharpness_laplacian_variance"] > 100.0
    assert body["diff"]["mean_abs_diff"] > 0.0

    st, body = handle_fascon_post(
        "/api/v1/fascon/memory/hybrid-rerank",
        json.dumps({"vec_scores": [0.1, 0.9], "lex_scores": [0.2, 0.8], "recency_scores": [0.5, 0.5], "top_k": 1}).encode(),
    )
    assert st == 200 and body["hits"][0]["index"] == 1

    st, body = handle_fascon_post(
        "/api/v1/fascon/memory/simhash-dedup",
        json.dumps({"fingerprints": [0, 1, 255], "max_hamming": 2}).encode(),
    )
    assert st == 200 and body["pairs"] == [{"left": 0, "right": 1, "hamming": 1}]
