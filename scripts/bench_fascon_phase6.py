#!/usr/bin/env python3
"""Standalone Phase 6 Benchmark Suite for Muse's Unified Fascon v1.0.0 Native Core (ABI v10007).

Benchmarks all 4 Phase 6 optimizations and writes reproducible JSON telemetry to:
  `artifacts/hyper_accel_bench/fascon_phase6_results.json`

1. Pillar 22a/26: PIL Scrim Blend Zero-Copy Output (`Image.frombuffer('RGBX') + setmode('RGB')`)
   vs Phase 5 `Image.frombytes` vs pure Pillow `Image.alpha_composite`.
2. Pillar 21/27: AVX2 Channelized Single-Pass RGB Visual Signature (`RGB24` & zero-copy `PIL RGBX32`)
   vs multi-pass Pillow `ImageStat` (`RGB` + `L` + `HSV` + `histogram()`).
3. Pillar 23d: Standalone CSR Inverted-Index Build Benchmark across 2,000 / 10,000 / 50,000 CJK+ASCII docs
   (isolating `pack_utf8_ms`, `native_csr_build_only_ms`, `python_inverted_build_ms`, throughput, & query amortization).
4. Pillar 20d/28: 50,000 / 200,000 / 500,000 Vector Scale Native Fascon IVF Spherical K-Means + Counting-Sort
   Partitioning vs Python/NumPy K-Means + `mergesort` (`_build_ivf_buckets` fallback).
"""
from __future__ import annotations

import datetime
import json
import math
from pathlib import Path
import statistics
import sys
import time
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np  # noqa: E402
from PIL import Image, ImageStat  # noqa: E402

from muse.fascon_core import (  # noqa: E402
    FasconQuantizedVectorIndex,
    benchmark_bm25_csr_build_fascon,
    fascon_core_info,
    ivf_train_and_partition_fascon,
    quantize_vectors_i8_fascon,
    rgb_visual_signature_fascon,
    scrim_blend_rgb_fascon,
)
import muse.fascon_phase5 as fp5  # noqa: E402


def _bench_scrim_pil_zerocopy(width: int = 1080, height: int = 1920, repeats: int = 15) -> dict[str, Any]:
    rng = np.random.default_rng(20260601)
    arr = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    pil_src = Image.fromarray(arr, mode="RGB")
    alphas = [min(230, int(45 + 180 * abs(y / float(height - 1) - 0.35))) for y in range(height)]
    scrim_col = (12, 14, 20)

    # Pre-create a zero-copy Fascon PIL image to also measure chained zero-copy PIL-to-PIL latency
    zc_src = scrim_blend_rgb_fascon(pil_src, scrim_col, [0] * height)

    # 1. Pure Pillow Image.alpha_composite baseline
    pil_times: list[float] = []
    for _ in range(max(3, repeats // 3)):
        t0 = time.perf_counter()
        scrim_strip = Image.new("RGBA", (1, height))
        spx = scrim_strip.load()
        for y, a_val in enumerate(alphas):
            spx[0, y] = (*scrim_col, a_val)
        overlay = scrim_strip.resize((width, height), Image.Resampling.NEAREST)
        _ = Image.alpha_composite(pil_src.convert("RGBA"), overlay).convert("RGB")
        pil_times.append((time.perf_counter() - t0) * 1000.0)

    # 2. Legacy RGB24 + Image.frombytes path (simulated by hiding `muse_fascon_scrim_blend_rgb_to_rgbx_u8`)
    lib = fp5.load_fascon_core_lib()
    saved_fn = getattr(lib, "muse_fascon_scrim_blend_rgb_to_rgbx_u8", None)
    frombytes_times: list[float] = []
    try:
        if lib is not None and saved_fn is not None:
            delattr(lib, "muse_fascon_scrim_blend_rgb_to_rgbx_u8")
        for _ in range(repeats):
            t0 = time.perf_counter()
            _ = scrim_blend_rgb_fascon(pil_src, scrim_col, alphas)
            frombytes_times.append((time.perf_counter() - t0) * 1000.0)
    finally:
        if lib is not None and saved_fn is not None:
            setattr(lib, "muse_fascon_scrim_blend_rgb_to_rgbx_u8", saved_fn)

    # 3. Phase 6 PIL->PIL zero-copy output (standard PIL input -> zero-copy PIL output)
    zc_out_times: list[float] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        _ = scrim_blend_rgb_fascon(pil_src, scrim_col, alphas)
        zc_out_times.append((time.perf_counter() - t0) * 1000.0)

    # 4. Phase 6 chained zero-copy PIL->PIL (zero-copy input + AVX2 RGBX + zero-copy output)
    zc_chain_times: list[float] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        _ = scrim_blend_rgb_fascon(zc_src, scrim_col, alphas)
        zc_chain_times.append((time.perf_counter() - t0) * 1000.0)

    m_pil = float(statistics.median(pil_times))
    m_fb = float(statistics.median(frombytes_times))
    m_zc = float(statistics.median(zc_out_times))
    m_chain = float(statistics.median(zc_chain_times))
    return {
        "resolution": f"{width}x{height}",
        "pillow_alpha_composite_ms": round(m_pil, 3),
        "phase5_frombytes_pil_ms": round(m_fb, 3),
        "phase6_zerocopy_out_pil_ms": round(m_zc, 3),
        "phase6_chained_zerocopy_pil_ms": round(m_chain, 3),
        "speedup_vs_pillow": round(m_pil / max(1e-6, m_zc), 2),
        "chained_speedup_vs_pillow": round(m_pil / max(1e-6, m_chain), 2),
        "speedup_vs_phase5_frombytes": round(m_fb / max(1e-6, m_zc), 2),
        "chained_speedup_vs_phase5_frombytes": round(m_fb / max(1e-6, m_chain), 2),
    }


def _bench_rgb_signature_avx2(width: int = 1920, height: int = 1080, repeats: int = 15) -> dict[str, Any]:
    rng = np.random.default_rng(20260602)
    arr = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    pil_img = Image.fromarray(arr, mode="RGB")
    zc_pil = scrim_blend_rgb_fascon(pil_img, (0, 0, 0), [0] * height)

    # 1. Pillow multi-pass baseline (RGB Stat + L Stat + HSV Stat + 48-bin histogram)
    pil_times: list[float] = []
    for _ in range(max(3, repeats // 3)):
        t0 = time.perf_counter()
        _ = ImageStat.Stat(pil_img).mean
        _ = ImageStat.Stat(pil_img.convert("L")).stddev
        _ = ImageStat.Stat(pil_img.convert("HSV")).mean
        h = pil_img.histogram()
        _ = [sum(h[c * 256 + b * 16 : c * 256 + (b + 1) * 16]) for c in range(3) for b in range(16)]
        pil_times.append((time.perf_counter() - t0) * 1000.0)

    # 2. Phase 6 AVX2 channelized RGB24 ndarray path
    np_times: list[float] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        _ = rgb_visual_signature_fascon(arr)
        np_times.append((time.perf_counter() - t0) * 1000.0)

    # 3. Phase 6 AVX2 channelized PIL RGBX32 path (standard PIL & zero-copy PIL)
    pil_fast_times: list[float] = []
    zc_fast_times: list[float] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        _ = rgb_visual_signature_fascon(pil_img)
        pil_fast_times.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        _ = rgb_visual_signature_fascon(zc_pil)
        zc_fast_times.append((time.perf_counter() - t1) * 1000.0)

    m_pil = float(statistics.median(pil_times))
    m_np = float(statistics.median(np_times))
    m_pfast = float(statistics.median(pil_fast_times))
    m_zc = float(statistics.median(zc_fast_times))
    mpix_per_s = ((width * height) / 1e6) / max(1e-9, m_np / 1000.0)
    return {
        "resolution": f"{width}x{height}",
        "pixels": width * height,
        "pillow_multipass_ms": round(m_pil, 3),
        "fascon_avx2_rgb24_ndarray_ms": round(m_np, 3),
        "fascon_avx2_pil_rgbx32_ms": round(m_pfast, 3),
        "fascon_avx2_zerocopy_pil_rgbx32_ms": round(m_zc, 3),
        "throughput_mpix_per_sec": round(mpix_per_s, 1),
        "speedup_ndarray_vs_pillow": round(m_pil / max(1e-6, m_np), 2),
        "speedup_pil_vs_pillow": round(m_pil / max(1e-6, m_pfast), 2),
        "speedup_zerocopy_pil_vs_pillow": round(m_pil / max(1e-6, m_zc), 2),
    }


def _bench_csr_build_scales() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for n_docs, reps in ((2000, 5), (10000, 5), (50000, 3)):
        corpus = [
            f"Muse 灵境长期记忆与知识图谱检索文档 #{i}: Fascon v1.0.0 原生 CSR 倒排索引 + AVX2 向量量化引擎 topic_{i % 251} tag_{i % 1021}"
            for i in range(n_docs)
        ]
        res = benchmark_bm25_csr_build_fascon(
            corpus,
            query="Fascon 倒排索引 向量量化 topic_42 tag_500",
            warmup=1,
            repeats=reps,
        )
        results.append(res)
    return results


def _py_ivf_cluster_only(mat: np.ndarray, q_i8: np.ndarray, norms: np.ndarray, ids: np.ndarray, n_buckets: int, iters: int = 4) -> None:
    """Exact Phase 5 Python/NumPy `_build_ivf_buckets` baseline for isolated clustering comparison."""
    n_rows = mat.shape[0]
    step_seed = max(1, n_rows // n_buckets)
    seed_idx = (np.arange(n_buckets, dtype=np.int64) * step_seed) % n_rows
    safe_norms = np.where(norms > 1e-12, norms, 1.0)
    centroids = (mat[seed_idx] / safe_norms[seed_idx, None]).astype(np.float32)

    sample_cap = min(n_rows, max(n_buckets * 32, 2048))
    sample_stride = max(1, n_rows // sample_cap)
    unit_sample = (mat[::sample_stride] / safe_norms[::sample_stride, None]).astype(np.float32)
    for _ in range(iters):
        assign = np.argmax(unit_sample @ centroids.T, axis=1)
        for b in range(n_buckets):
            mask = assign == b
            if np.any(mask):
                c = unit_sample[mask].mean(axis=0)
                cn = float(np.linalg.norm(c))
                if cn > 1e-12:
                    centroids[b] = c / cn

    full_assign = np.empty(n_rows, dtype=np.int32)
    centroids_t = np.ascontiguousarray(centroids.T)
    for start in range(0, n_rows, 16384):
        end = min(n_rows, start + 16384)
        full_assign[start:end] = np.argmax(mat[start:end] @ centroids_t, axis=1)

    order = np.argsort(full_assign, kind="mergesort")
    _ = np.ascontiguousarray(mat[order])
    _ = np.ascontiguousarray(q_i8[order])
    _ = np.ascontiguousarray(norms[order])
    _ = np.ascontiguousarray(ids[order])


def _bench_ivf_clustering_scales() -> list[dict[str, Any]]:
    rng = np.random.default_rng(20260604)
    results: list[dict[str, Any]] = []
    for n_rows, dim, n_buckets, reps in (
        (50000, 64, 64, 3),
        (200000, 64, 96, 3),
        (500000, 64, 128, 2),
    ):
        centers = rng.standard_normal((n_buckets, dim), dtype=np.float32)
        assign = rng.integers(0, n_buckets, size=n_rows)
        mat = (centers[assign] + 0.32 * rng.standard_normal((n_rows, dim), dtype=np.float32)).astype(np.float32)
        ids = np.arange(n_rows, dtype=np.int64)
        q_res = quantize_vectors_i8_fascon(mat)
        assert q_res is not None
        q_i8, norms = q_res

        # Warmup native
        _ = ivf_train_and_partition_fascon(
            mat, ids, q_matrix_i8=q_i8, row_norms_f32=norms, n_buckets=n_buckets, kmeans_iters=4
        )

        native_times: list[float] = []
        for _ in range(reps):
            t0 = time.perf_counter()
            _ = ivf_train_and_partition_fascon(
                mat, ids, q_matrix_i8=q_i8, row_norms_f32=norms, n_buckets=n_buckets, kmeans_iters=4
            )
            native_times.append((time.perf_counter() - t0) * 1000.0)

        py_times: list[float] = []
        for _ in range(reps):
            t0 = time.perf_counter()
            _py_ivf_cluster_only(mat, q_i8, norms, ids, n_buckets=n_buckets, iters=4)
            py_times.append((time.perf_counter() - t0) * 1000.0)

        # Verify end-to-end search latency + recall on 50k..500k index
        idx = FasconQuantizedVectorIndex(mat, ids, n_buckets=n_buckets, kmeans_iters=4)
        probe_q = (mat[n_rows // 2] + 0.02 * rng.standard_normal(dim, dtype=np.float32)).astype(np.float32)
        q_times: list[float] = []
        hits = []
        for _ in range(7):
            t0 = time.perf_counter()
            hits = idx.search(probe_q, top_k=10, n_probes=8, rerank_m=64)
            q_times.append((time.perf_counter() - t0) * 1000.0)

        m_nat = float(statistics.median(native_times))
        m_py = float(statistics.median(py_times))
        m_q = float(statistics.median(q_times))
        results.append({
            "n_rows": n_rows,
            "dim": dim,
            "n_buckets": n_buckets,
            "python_numpy_kmeans_partition_ms": round(m_py, 3),
            "fascon_native_kmeans_partition_ms": round(m_nat, 3),
            "cluster_speedup_vs_python": round(m_py / max(1e-6, m_nat), 2),
            "cluster_throughput_rows_per_sec": round(n_rows / max(1e-9, m_nat / 1000.0), 1),
            "ivf_search_top10_ms": round(m_q, 4),
            "top1_hit_exact": bool(hits and hits[0][0] == (n_rows // 2)),
        })
    return results


def main() -> int:
    info = fascon_core_info()
    if not info.get("available"):
        raise SystemExit("muse_fascon_core native shared library not available; build it first.")

    print(f"=== Fascon Phase 6 Benchmark Suite (ABI v{info['abi_version']}, {len(info['pillars'])} Pillars) ===", flush=True)
    scrim = _bench_scrim_pil_zerocopy()
    print(f"[1/4] 22a PIL Zero-Copy Scrim ({scrim['resolution']}): {scrim['phase6_zerocopy_out_pil_ms']} ms "
          f"(chained {scrim['phase6_chained_zerocopy_pil_ms']} ms vs Phase5 {scrim['phase5_frombytes_pil_ms']} ms, "
          f"Pillow {scrim['pillow_alpha_composite_ms']} ms -> {scrim['chained_speedup_vs_pillow']}x)", flush=True)

    rgb_sig = _bench_rgb_signature_avx2()
    print(f"[2/4] 21 AVX2 Channelized RGB Signature ({rgb_sig['resolution']}): ndarray={rgb_sig['fascon_avx2_rgb24_ndarray_ms']} ms "
          f"({rgb_sig['throughput_mpix_per_sec']} MPix/s), zero-copy PIL={rgb_sig['fascon_avx2_zerocopy_pil_rgbx32_ms']} ms "
          f"vs Pillow {rgb_sig['pillow_multipass_ms']} ms -> {rgb_sig['speedup_ndarray_vs_pillow']}x", flush=True)

    csr_scales = _bench_csr_build_scales()
    for row in csr_scales:
        print(f"[3/4] 23d CSR Build ({row['n_docs']} docs, {row['utf8_bytes'] // 1024} KiB): "
              f"csr_build_only={row['native_csr_build_only_ms']} ms ({row['csr_throughput_docs_per_sec']} docs/s, "
              f"{row['csr_throughput_mb_per_sec']} MB/s) vs Python={row['python_inverted_build_ms']} ms "
              f"({row['build_speedup_vs_python']}x) | query={row['native_csr_query_ms']} ms", flush=True)

    ivf_scales = _bench_ivf_clustering_scales()
    for row in ivf_scales:
        print(f"[4/4] 20d Native IVF Clustering ({row['n_rows']}x{row['dim']}, {row['n_buckets']} buckets): "
              f"fascon={row['fascon_native_kmeans_partition_ms']} ms vs Python/NumPy={row['python_numpy_kmeans_partition_ms']} ms "
              f"({row['cluster_speedup_vs_python']}x) | search={row['ivf_search_top10_ms']} ms (top1_ok={row['top1_hit_exact']})", flush=True)

    out_path = REPO_ROOT / "artifacts" / "hyper_accel_bench" / "fascon_phase6_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "benchmark": "fascon_phase6_deepening",
        "abi_version": info["abi_version"],
        "pillars_active": sum(1 for v in info["pillars"].values() if v),
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "scrim_22a_pil_zerocopy": scrim,
        "rgb_signature_21_avx2_channelized": rgb_sig,
        "bm25_csr_23d_standalone_build": csr_scales,
        "ivf_20d_native_clustering_50k_to_500k": ivf_scales,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE: {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
