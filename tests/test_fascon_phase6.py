"""Phase 6 Deepening Optimization Tests: Fascon v1.0.0 ABI v10007 (28 native pillars).

Covers the 4 targeted Phase 6 Fascon optimizations:
  1. Pillar 22a PIL Zero-Copy Output (`scrim_pil_zerocopy_rgbx_u8`):
     - `muse_fascon_scrim_blend_rgb_to_rgbx_u8` writes 4-byte `RGBX` directly into backing buffer
     - `Image.frombuffer('RGBX', ...) + setmode('RGB')` eliminates `Image.frombytes` unpack copy
     - Chained zero-copy PIL-to-PIL input read + in-place `ImageDraw` mutation + 0 LSB Pillow parity
  2. Pillar 21 AVX2 Channelized Single-Pass RGB Visual Signature (`rgb_signature_avx2_channel_u8`):
     - `muse_fascon_rgb_visual_signature_strided_u8` supports both `RGB24` (stride 3) and `RGBX32` (stride 4)
     - AVX2 planar channel de-interleave + exact Q16 reciprocal HSV saturation + 4-way 48-bin histogram
     - Exact parity across odd/tail dimensions, solid colors, and all `mx in 1..255` saturation ratios
  3. Pillar 23d Standalone CSR Inverted-Index Build Benchmark:
     - `benchmark_bm25_csr_build_fascon` & `POST /api/v1/fascon/memory/bm25-csr-bench`
     - Isolates `pack_utf8_ms`, `native_csr_build_only_ms`, `python_inverted_build_ms`, throughput, and query amortization
  4. Pillar 20d 50k-500k Scale Native Fascon IVF Clustering (`vector_ivf_kmeans_partition_f32`):
     - `muse_fascon_ivf_train_and_partition_f32` native spherical K-Means + SIMD multi-centroid assignment +
       O(N) counting-sort bucket permutation (`native_ivf_clustered == True`) + graceful fallback
"""
from __future__ import annotations

import json
import os
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageStat

from muse.fascon_api import handle_fascon_post
import muse.fascon_core as fc
from muse.fascon_core import (
    FasconQuantizedVectorIndex,
    benchmark_bm25_csr_build_fascon,
    fascon_core_info,
    ivf_train_and_partition_fascon,
    rgb_visual_signature_fascon,
    scrim_blend_rgb_fascon,
)


@unittest.skipUnless(
    fascon_core_info().get("available", False),
    "muse_fascon_core native shared library not built on this host",
)
class TestFasconPhase6Optimizations(unittest.TestCase):
    def test_abi_v10007_phase6_twenty_eight_pillars_ready(self) -> None:
        info = fascon_core_info()
        self.assertTrue(info["available"])
        self.assertGreaterEqual(info["abi_version"], 10007)
        pillars = info["pillars"]
        phase6_keys = {
            "scrim_pil_zerocopy_rgbx_u8",
            "rgb_signature_avx2_channel_u8",
            "vector_ivf_kmeans_partition_f32",
        }
        self.assertTrue(phase6_keys.issubset(pillars.keys()))
        self.assertGreaterEqual(len(pillars), 28)
        for key in phase6_keys:
            self.assertTrue(pillars[key], f"Phase 6 pillar {key} should be active")

    def test_pillar22a_pil_scrim_blend_zero_copy_output_and_zero_lsb_parity(self) -> None:
        rng = np.random.default_rng(20260622)
        w, h = 517, 263  # Deliberately non-multiple-of-8 width to exercise AVX2 main loop + scalar tail
        src_arr = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
        src_pil = Image.fromarray(src_arr, mode="RGB")
        alphas = [
            0 if y < 12 else (255 if y > h - 10 else min(232, int(40 + 185 * (y / float(h - 1)))))
            for y in range(h)
        ]
        scrim_col = (14, 18, 26)

        # Must NOT call Image.frombytes on the PIL output path
        with mock.patch.object(Image, "frombytes", side_effect=AssertionError("Image.frombytes copy forbidden")):
            fast_img = scrim_blend_rgb_fascon(src_pil, scrim_col, alphas)

        self.assertIsNotNone(fast_img)
        self.assertIsInstance(fast_img, Image.Image)
        self.assertEqual(fast_img.mode, "RGB")
        self.assertEqual(fast_img.size, (w, h))

        # 0-LSB bit-exact parity vs Pillow Image.alpha_composite
        scrim_strip = Image.new("RGBA", (1, h))
        spx = scrim_strip.load()
        for y, a_val in enumerate(alphas):
            spx[0, y] = (*scrim_col, a_val)
        overlay = scrim_strip.resize((w, h), Image.Resampling.NEAREST)
        ref_img = Image.alpha_composite(src_pil.convert("RGBA"), overlay).convert("RGB")
        self.assertTrue(np.array_equal(np.asarray(fast_img), np.asarray(ref_img)))

        # Prove true zero-copy shared memory between `_fascon_rgbx_buf` and `fast_img`
        backing = getattr(fast_img, "_fascon_rgbx_buf", None)
        self.assertIsNotNone(backing)
        self.assertEqual(backing.shape, (h, w, 4))
        backing[10, 25, :3] = [211, 144, 89]
        self.assertEqual(fast_img.getpixel((25, 10)), (211, 144, 89))

        # Prove in-place ImageDraw mutates backing buffer directly and chained blend skips `.tobytes()`
        ImageDraw.Draw(fast_img).point((5, 5), fill=(9, 87, 250))
        self.assertEqual(backing[5, 5, :3].tolist(), [9, 87, 250])
        with mock.patch.object(fast_img, "tobytes", side_effect=AssertionError("chained PIL tobytes forbidden")):
            chained = scrim_blend_rgb_fascon(fast_img, (20, 20, 20), [64] * h)
        self.assertIsNotNone(chained)
        self.assertEqual(chained.size, (w, h))

    def test_pillar21_avx2_channelized_rgb_visual_signature_all_shapes_and_strides(self) -> None:
        rng = np.random.default_rng(20260621)
        # 1. Odd dimensions (317x193) + solid blocks + full mx=0..255 gradient strip
        arr = rng.integers(0, 256, size=(193, 317, 3), dtype=np.uint8)
        arr[0:16, 0:64] = [180, 90, 45]  # Solid non-gray block (tests 4-way histogram store forwarding)
        arr[16:32, 0:64] = [77, 77, 77]  # Solid grayscale block (tests mx == mn fast skip)
        # Embed all mx in 1..255 with varying mn to exhaustively verify exact Q16 reciprocal HSV saturation
        for mx in range(1, 256):
            arr[32 + (mx // 32), mx % 256] = [mx, mx // 3, (mx * 2) // 5]

        pil_img = Image.fromarray(arr, mode="RGB")
        sig_np = rgb_visual_signature_fascon(arr)
        sig_pil = rgb_visual_signature_fascon(pil_img)
        self.assertIsNotNone(sig_np)
        self.assertEqual(sig_np, sig_pil)

        # Also verify zero-copy RGBX32 PIL image from scrim_blend_rgb_fascon skips tobytes() in signature
        zc_pil = scrim_blend_rgb_fascon(pil_img, (0, 0, 0), [0] * 193)
        with mock.patch.object(zc_pil, "tobytes", side_effect=AssertionError("zero-copy RGBX signature should not call tobytes")):
            sig_zc = rgb_visual_signature_fascon(zc_pil)
        self.assertEqual(sig_np, sig_zc)

        rgb_stat = ImageStat.Stat(pil_img)
        gray_stat = ImageStat.Stat(pil_img.convert("L"))
        hsv_stat = ImageStat.Stat(pil_img.convert("HSV"))
        hist = pil_img.histogram()
        total_px = float(193 * 317)
        ref_hist48 = [
            sum(hist[ch * 256 + b * 16 : ch * 256 + (b + 1) * 16]) / total_px
            for ch in range(3)
            for b in range(16)
        ]

        for c in range(3):
            self.assertAlmostEqual(sig_np["mean_rgb"][c], float(rgb_stat.mean[c]), places=9)
            self.assertAlmostEqual(sig_np["std_rgb"][c], float(rgb_stat.stddev[c]), places=9)
        self.assertAlmostEqual(sig_np["luma_mean"], float(gray_stat.mean[0]), places=6)
        self.assertAlmostEqual(sig_np["luma_std"], float(gray_stat.stddev[0]), places=6)
        self.assertAlmostEqual(sig_np["hsv_sat_mean"], float(hsv_stat.mean[1]), places=6)
        for i in range(48):
            self.assertAlmostEqual(sig_np["color_hist_48"][i], ref_hist48[i], places=12)

        # Tiny < 16-pixel tail-only image
        tiny = rng.integers(0, 256, size=(3, 5, 3), dtype=np.uint8)
        sig_tiny = rgb_visual_signature_fascon(tiny)
        self.assertIsNotNone(sig_tiny)
        self.assertAlmostEqual(sum(sig_tiny["color_hist_48"]), 3.0, places=12)

    def test_pillar23d_csr_inverted_index_build_standalone_benchmark_and_api(self) -> None:
        docs = [
            f"Fascon v1.0.0 原生 CSR 倒排索引基准文档 #{i}: 支持十万级粤语短视频脚本与长期记忆毫秒级 Okapi BM25 检索 word_{i % 97}"
            for i in range(1200)
        ]
        bench = benchmark_bm25_csr_build_fascon(
            docs,
            query="Fascon 倒排索引 Okapi BM25 word_42",
            warmup=1,
            repeats=3,
        )
        self.assertTrue(bench["native_available"])
        self.assertEqual(bench["n_docs"], 1200)
        self.assertGreater(bench["utf8_bytes"], 50000)
        self.assertGreater(bench["csr_blob_bytes"], 1024)
        self.assertGreater(bench["pack_utf8_ms"], 0.0)
        self.assertGreater(bench["native_csr_build_only_ms"], 0.0)
        self.assertGreater(bench["python_inverted_build_ms"], bench["native_csr_build_only_ms"])
        self.assertGreater(bench["build_speedup_vs_python"], 1.5)
        self.assertGreater(bench["csr_throughput_docs_per_sec"], 1000.0)
        self.assertGreater(bench["csr_throughput_mb_per_sec"], 1.0)
        self.assertGreater(bench["native_csr_query_ms"], 0.0)
        self.assertGreaterEqual(bench["amortize_queries"], 0.0)

        st, body = handle_fascon_post(
            "/api/v1/fascon/memory/bm25-csr-bench",
            json.dumps({
                "texts": docs[:200],
                "query": "倒排索引 BM25",
                "repeats": 2,
            }).encode("utf-8"),
        )
        self.assertEqual(st, 200)
        self.assertIn("native_csr_build_only_ms", body["benchmark"])
        self.assertGreater(body["benchmark"]["build_speedup_vs_python"], 1.0)

    def test_pillar20d_native_fascon_ivf_clustering_60k_scale_and_fallback(self) -> None:
        rng = np.random.default_rng(20260620)
        n_rows, dim, n_buckets = 60000, 64, 64
        centers = rng.standard_normal((n_buckets, dim), dtype=np.float32)
        assign = rng.integers(0, n_buckets, size=n_rows)
        mat = (centers[assign] + 0.30 * rng.standard_normal((n_rows, dim), dtype=np.float32)).astype(np.float32)
        ext_ids = np.arange(500000, 500000 + n_rows, dtype=np.int64)

        target_row = 51327
        query = (mat[target_row] + 0.02 * rng.standard_normal(dim, dtype=np.float32)).astype(np.float32)

        # Direct native partition kernel test
        direct = ivf_train_and_partition_fascon(mat, ext_ids, n_buckets=n_buckets, kmeans_iters=4)
        self.assertIsNotNone(direct)

        # End-to-end FasconQuantizedVectorIndex must use native Fascon IVF clustering (zero Python K-Means)
        ivf_idx = FasconQuantizedVectorIndex(mat, ext_ids, n_buckets=n_buckets, kmeans_iters=4)
        self.assertTrue(ivf_idx.native_quantized)
        self.assertTrue(ivf_idx.native_ivf_clustered)
        self.assertEqual(ivf_idx.n_buckets, n_buckets)
        self.assertEqual(int(ivf_idx.bucket_offsets_u32[0]), 0)
        self.assertEqual(int(ivf_idx.bucket_offsets_u32[n_buckets]), n_rows)
        self.assertTrue(np.array_equal(np.sort(ivf_idx.ids), ext_ids))

        # Centroids must be valid unit vectors (or zero if an empty bucket ever occurred)
        c_norms = np.linalg.norm(ivf_idx.centroids_f32, axis=1)
        self.assertTrue(np.all((np.abs(c_norms - 1.0) < 1e-4) | (c_norms == 0.0)))

        hits = ivf_idx.search(query, top_k=10, n_probes=8, rerank_m=64)
        self.assertEqual(len(hits), 10)
        self.assertEqual(hits[0][0], 500000 + target_row)
        self.assertGreater(hits[0][1], 0.96)

        # Verify pure-Python/NumPy fallback when native Fascon core is disabled
        old_cache, old_probed = fc._LIB_CACHE, fc._LIB_PROBED
        try:
            with mock.patch.dict(os.environ, {"MUSE_DISABLE_FASCON_CORE": "1"}):
                fc._LIB_CACHE = None
                fc._LIB_PROBED = False
                fb_idx = FasconQuantizedVectorIndex(mat[:512], ext_ids[:512], n_buckets=8, ivf_min_rows=64, kmeans_iters=2)
                self.assertFalse(fb_idx.native_ivf_clustered)
                fb_hits = fb_idx.search(mat[17], top_k=3, n_probes=4)
                self.assertEqual(fb_hits[0][0], int(ext_ids[17]))
        finally:
            fc._LIB_CACHE = old_cache
            fc._LIB_PROBED = old_probed


if __name__ == "__main__":
    unittest.main()
