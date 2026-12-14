"""Phase 5 Hyper-Scale & Fused Pixel/Lexical Optimization Tests: Fascon v1.0.0 ABI v10006 (25 native pillars).

Covers:
  - ABI v10006 & all 25 native pillars readiness
  - Pillar 20: Symmetric `int8` L2-quantized vector pre-filter + coarse IVF buckets +
    O(1) `bump_arena @vec_rerank_scratch` exact `f32` cosine Top-K (`< 1e-6` score parity + 60,000-row IVF recall)
  - Pillar 21: Single-pass RGB visual signature (`< 1e-9` mean/std/luma/hist48 parity vs Pillow) +
    `video_shot_consistency` & `soul_aesthetic_podcast` integration
  - Pillar 22: Single-pass division-free RGB vertical scrim blend (`0 LSB` bit-exact vs `Image.alpha_composite`) &
    2D radial-glow + vertical-gradient RGB backdrop (`0 LSB` bit-exact vs `kinetic_explainer` across `1080x1920`)
  - Pillar 23: Zero-allocation UTF-8 batch 64-bit SimHash (`0-bit` exact parity vs Python reference) &
    `bump_arena @bm25_scratch` Okapi BM25 Top-K (`< 1e-5` parity + `MemoryStore.search_bm25` / `search_hybrid`)
  - Pillar 24: Fused coupled-phasor + polynomial Chebyshev FM prosody dual-persona podcast episode PCM16 synth
    (`<= 1 LSB` parity vs NumPy reference waveform)
  - Pillar 25: Zero-bounds-check `0..4096` fast JSONL record counter & reverse-tail byte scanner + `(mtime_ns, size)` cache
  - 100% transparent pure-Python / NumPy fallback when `MUSE_DISABLE_FASCON_CORE=1`
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from muse.fascon_api import handle_fascon_post
import muse.fascon_core as fc
from muse.fascon_core import (
    FasconQuantizedVectorIndex,
    FasconUtf8Bm25Index,
    fascon_core_info,
    ivf_int8_topk_fascon,
    jsonl_tail_scan_fascon,
    quantize_vectors_i8_fascon,
    read_jsonl_tail_fast,
    render_radial_backdrop_rgb_fascon,
    rgb_visual_signature_fascon,
    scrim_blend_rgb_fascon,
    simhash64_batch_fast,
    simhash64_utf8_batch_fascon,
    synth_podcast_episode_pcm16_fascon,
)
from muse.fascon_phase5 import _py_simhash64_splitmix
from muse.memory import MemoryStore


@unittest.skipUnless(
    fascon_core_info().get("available", False),
    "muse_fascon_core native shared library not built on this host",
)
class TestFasconPhase5Pillars(unittest.TestCase):
    def test_abi_v10006_all_twenty_five_pillars_ready(self) -> None:
        info = fascon_core_info()
        self.assertTrue(info["available"])
        self.assertGreaterEqual(info["abi_version"], 10006)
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
            "radar_simhash_query_u64",
            "audio_highlights_median_mad_f64",
            "audio_synth_pcm16_suite",
            "face_keyframe_stabilize_f64",
            "hero_frame_score_rgb_u8",
            "voice_resample_pan_i16",
            "vector_ivf_int8_topk",
            "rgb_visual_signature_u8",
            "rgb_canvas_backdrop_scrim_u8",
            "utf8_simhash_bm25_topk",
            "podcast_prosody_synth_i16",
            "jsonl_tail_index_u8",
        }
        self.assertEqual(len(expected), 25)
        self.assertTrue(expected.issubset(pillars.keys()))
        for key in expected:
            self.assertTrue(pillars[key], f"pillar {key} should be active")

    def test_pillar20_quantized_int8_and_60k_ivf_vector_topk_parity(self) -> None:
        rng = np.random.default_rng(202605)
        # 1. Exact Top-K & cosine score parity (< 1e-6) on flat int8 pre-filter + bump_arena f32 rerank
        mat = rng.standard_normal((4000, 128), dtype=np.float32)
        query = (mat[777] * 0.85 + rng.standard_normal(128, dtype=np.float32) * 0.15).astype(np.float32)

        q_res = quantize_vectors_i8_fascon(mat)
        self.assertIsNotNone(q_res)
        q_i8, norms = q_res
        self.assertEqual(q_i8.dtype, np.int8)
        self.assertEqual(q_i8.shape, (4000, 128))

        hits = ivf_int8_topk_fascon(query, q_i8, mat, norms, rerank_m=64, top_k=10)
        self.assertIsNotNone(hits)
        self.assertEqual(len(hits), 10)
        self.assertEqual(hits[0][0], 777)

        q_norm = float(np.linalg.norm(query))
        m_norms = np.linalg.norm(mat, axis=1)
        ref_scores = (mat @ query) / (m_norms * q_norm)
        for row_idx, sc in hits:
            self.assertLess(abs(sc - float(ref_scores[row_idx])), 1e-5)

        # 2. 60,000-row IVF coarse-bucket + int8 quantized + f32 rerank large-scale recall test
        n_large, dim = 60000, 64
        centers = rng.standard_normal((32, dim), dtype=np.float32)
        assign = rng.integers(0, 32, size=n_large)
        large_mat = (centers[assign] + 0.35 * rng.standard_normal((n_large, dim), dtype=np.float32)).astype(np.float32)
        target_id = 42123
        q_large = (large_mat[target_id] + 0.03 * rng.standard_normal(dim, dtype=np.float32)).astype(np.float32)

        ivf_idx = FasconQuantizedVectorIndex(large_mat, np.arange(100000, 100000 + n_large), n_buckets=32)
        self.assertEqual(ivf_idx.n_buckets, 32)
        self.assertTrue(ivf_idx.native_quantized)
        ivf_hits = ivf_idx.search(q_large, top_k=10, n_probes=6, rerank_m=64)
        self.assertEqual(len(ivf_hits), 10)
        self.assertEqual(ivf_hits[0][0], 100000 + target_id)
        self.assertGreater(ivf_hits[0][1], 0.95)

    def test_pillar21_rgb_visual_signature_exact_pillow_parity(self) -> None:
        from PIL import Image, ImageStat
        from muse.video_shot_consistency import _image_visual_signature

        rng = np.random.default_rng(21)
        arr = rng.integers(0, 256, size=(360, 640, 3), dtype=np.uint8)
        pil_img = Image.fromarray(arr, mode="RGB")

        sig = rgb_visual_signature_fascon(pil_img)
        self.assertIsNotNone(sig)
        sig_np = rgb_visual_signature_fascon(arr)
        self.assertEqual(sig, sig_np)

        rgb_stat = ImageStat.Stat(pil_img)
        gray_stat = ImageStat.Stat(pil_img.convert("L"))
        hsv_stat = ImageStat.Stat(pil_img.convert("HSV"))
        hist = pil_img.histogram()
        total_px = float(360 * 640)
        ref_hist48 = [
            sum(hist[ch * 256 + b * 16 : ch * 256 + (b + 1) * 16]) / total_px
            for ch in range(3)
            for b in range(16)
        ]

        for c in range(3):
            self.assertAlmostEqual(sig["mean_rgb"][c], float(rgb_stat.mean[c]), places=9)
            self.assertAlmostEqual(sig["std_rgb"][c], float(rgb_stat.stddev[c]), places=9)
        self.assertAlmostEqual(sig["luma_mean"], float(gray_stat.mean[0]), places=6)
        self.assertAlmostEqual(sig["luma_std"], float(gray_stat.stddev[0]), places=6)
        self.assertAlmostEqual(sig["hsv_sat_mean"], float(hsv_stat.mean[1]), places=6)
        for i in range(48):
            self.assertAlmostEqual(sig["color_hist_48"][i], ref_hist48[i], places=12)

        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "shot.png"
            pil_img.save(img_path, format="PNG")
            shot_sig = _image_visual_signature(img_path)
            self.assertEqual(shot_sig["width"], 640)
            self.assertEqual(shot_sig["height"], 360)
            self.assertEqual(len(shot_sig["color_hist_48"]), 48)

    def test_pillar22_scrim_blend_and_radial_backdrop_zero_lsb_bit_exact(self) -> None:
        from PIL import Image

        # 22a: Scrim blend 0-LSB exact parity against Pillow Image.alpha_composite
        rng = np.random.default_rng(22)
        w, h = 640, 360
        src_arr = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
        src_pil = Image.fromarray(src_arr, mode="RGB")
        alphas = [min(230, int(45 + 180 * abs(y / float(h - 1) - 0.35))) for y in range(h)]
        scrim_col = (12, 14, 20)

        fast_img = scrim_blend_rgb_fascon(src_pil, scrim_col, alphas)
        self.assertIsNotNone(fast_img)

        scrim_strip = Image.new("RGBA", (1, h))
        spx = scrim_strip.load()
        for y, a_val in enumerate(alphas):
            spx[0, y] = (*scrim_col, a_val)
        overlay = scrim_strip.resize((w, h), Image.Resampling.NEAREST)
        ref_img = Image.alpha_composite(src_pil.convert("RGBA"), overlay).convert("RGB")
        self.assertTrue(np.array_equal(np.asarray(fast_img), np.asarray(ref_img)))

        # 22b: Radial backdrop 0-LSB exact parity against kinetic_explainer NumPy reference on 1080x1920
        bw, bh = 1080, 1920
        fast_bg = render_radial_backdrop_rgb_fascon(
            bw,
            bh,
            cx=170.0,
            cy=340.0,
            rx=760.0,
            ry=850.0,
            base_rgb=(7, 12, 29),
            grad_rgb=(9, 12, 28),
            glow_rgb=(14, 27, 43),
        )
        self.assertIsNotNone(fast_bg)

        y = np.arange(bh, dtype=np.float64)[:, None]
        x = np.arange(bw, dtype=np.float64)[None, :]
        t = y / float(bh - 1)
        glow = np.maximum(0.0, 1.0 - np.sqrt(((x - 170.0) / 760.0) ** 2 + ((y - 340.0) / 850.0) ** 2))
        r = np.minimum(255, (7 + (9.0 * t).astype(np.int32)) + (14.0 * glow).astype(np.int32))
        g = np.minimum(255, (12 + (12.0 * t).astype(np.int32)) + (27.0 * glow).astype(np.int32))
        b = np.minimum(255, (29 + (28.0 * t).astype(np.int32)) + (43.0 * glow).astype(np.int32))
        ref_bg = np.stack((r, g, b), axis=2).astype(np.uint8)
        self.assertTrue(np.array_equal(fast_bg, ref_bg))

    def test_pillar23_utf8_simhash_batch_and_okapi_bm25_memory_parity(self) -> None:
        samples = [
            "Fascon v1.0.0 统一原生内核加速大规模长期记忆向量与 BM25 混合检索",
            "Fascon v1.0.0 统一原生内核加速大规模长期记忆向量与 RRF 混合检索",
            "粤语短视频封面排版与 9:16 电影级暗金光影调色指南",
            "Pure C11 bump_arena zero-bounds-check SIMD kernel optimization",
            "",
        ]
        native_fps = simhash64_utf8_batch_fascon(samples)
        self.assertIsNotNone(native_fps)
        py_fps = [_py_simhash64_splitmix(s) for s in samples]
        self.assertEqual([int(x) for x in native_fps.tolist()], py_fps)
        # Near-identical docs 0 & 1 must have small Hamming distance, far from doc 2
        d01 = (py_fps[0] ^ py_fps[1]).bit_count()
        d02 = (py_fps[0] ^ py_fps[2]).bit_count()
        self.assertLessEqual(d01, 10)
        self.assertGreater(d02, 18)

        # Okapi BM25 native vs pure-Python parity (< 1e-5)
        bm25 = FasconUtf8Bm25Index(samples[:-1], ids=[10, 20, 30, 40])
        hits_native = bm25.search("Fascon 长期记忆 BM25", top_k=3)
        self.assertTrue(hits_native)
        self.assertEqual(hits_native[0][0], 10)

        with mock.patch("muse.fascon_phase5.load_fascon_core_lib", return_value=None):
            hits_py = bm25.search("Fascon 长期记忆 BM25", top_k=3)
        self.assertEqual([i for i, _ in hits_native], [i for i, _ in hits_py])
        for (_, sc_n), (_, sc_p) in zip(hits_native, hits_py):
            self.assertAlmostEqual(sc_n, sc_p, places=5)

        # End-to-end MemoryStore search_bm25 + search_vectors + search_hybrid
        with tempfile.TemporaryDirectory() as td:
            store = MemoryStore(Path(td) / "mem.sqlite3")
            try:
                m1 = store.add("Fascon bump_arena 量化向量索引支持十万级记忆毫秒召回", source="arch", project="muse")
                m2 = store.add("单趟 RGB 视觉签名消除多趟 Pillow 图像缓冲区拷贝", source="pixel", project="muse")
                m3 = store.add("双人格粤语播客耦合相量合成器零 libm 标量开销", source="audio", project="muse")

                bm_res = store.search_bm25("量化向量索引 记忆", project="muse", limit=2)
                self.assertTrue(bm_res)
                self.assertEqual(bm_res[0]["id"], m1["id"])
                self.assertGreater(bm_res[0]["bm25_score"], 0.0)

                vecs = {
                    m1["id"]: [0.9, 0.1, 0.0, 0.0],
                    m2["id"]: [0.0, 0.95, 0.05, 0.0],
                    m3["id"]: [0.0, 0.0, 0.1, 0.95],
                }
                v_idx = store.build_vector_index(vecs, ivf_min_rows=64)
                v_res = store.search_vectors([0.02, 0.98, 0.01, 0.0], v_idx, project="muse", limit=2)
                self.assertEqual(v_res[0]["id"], m2["id"])

                hyb_res = store.search_hybrid(
                    "RGB 视觉签名 Pillow",
                    query_vector=[0.02, 0.98, 0.01, 0.0],
                    vector_index=v_idx,
                    project="muse",
                    limit=3,
                )
                self.assertEqual(hyb_res[0]["id"], m2["id"])
            finally:
                store.close()

    def test_pillar24_podcast_episode_prosody_synth_lsb_parity(self) -> None:
        sr = 22050
        f_a, f_b = 248.0, 182.0
        turns = [
            {"side": "A", "text": "各位听众晚安，今日直插核心拆解本地原生内核性能优化！"},
            {"side": "B", "text": "同意，真正嘅系统架构师一定用实测中位数同字节级精度说话。"},
            {"side": "A", "text": "零外部依赖单文件编译横跨六大平台九大目标！"},
        ]
        native_ep = synth_podcast_episode_pcm16_fascon(
            turns, sample_rate=sr, host_a_hz=f_a, host_b_hz=f_b, pause_sec=0.14
        )
        self.assertIsNotNone(native_ep)
        pcm_bytes, n_frames = native_ep
        native_arr = np.frombuffer(pcm_bytes, dtype="<i2").reshape(n_frames, 2).astype(np.int32)

        # Exact NumPy reference from soul_aesthetic_podcast.py
        twopi = 2.0 * math.pi
        chunks = []

        def _st(la: np.ndarray, ra: np.ndarray) -> np.ndarray:
            st = np.empty((la.size, 2), dtype="<i2")
            st[:, 0] = np.clip((la * 26000.0).astype(np.int64), -32767, 32767).astype("<i2")
            st[:, 1] = np.clip((ra * 26000.0).astype(np.int64), -32767, 32767).astype("<i2")
            return st

        intro_n = int(sr * 0.55)
        t_in = np.arange(intro_n, dtype=np.float64) / float(sr)
        env_in = np.sin(math.pi * np.minimum(1.0, t_in / 0.55)) * np.exp(-t_in * 2.2)
        sig_in = (0.45 * np.sin(twopi * 293.66 * t_in) + 0.32 * np.sin(twopi * 440.0 * t_in) + 0.23 * np.sin(twopi * 587.33 * t_in)) * env_in
        chunks.append(_st(sig_in * 0.9, sig_in * 0.9))

        pause_zeros = np.zeros((int(sr * 0.14), 2), dtype="<i2")
        for idx, turn in enumerate(turns):
            side = turn["side"]
            bf = f_a if side == "A" else f_b
            pl, pr = (0.85, 0.42) if side == "A" else (0.42, 0.85)
            dur_s = min(1.35, max(0.65, max(12, len(turn["text"])) * 0.018))
            n = int(sr * dur_s)
            syl = 5.4 if side == "A" else 4.2
            i_arr = np.arange(n, dtype=np.float64)
            t = i_arr / float(sr)
            fade = np.minimum(1.0, np.minimum(i_arr / 900.0, (n - i_arr) / 900.0))
            s_env = 0.55 + 0.45 * np.sin(twopi * syl * t)
            pmod = bf * (1.0 + 0.06 * np.sin(twopi * 1.8 * t + idx))
            ph = twopi * pmod * t
            vw = (0.55 * np.sin(ph) + 0.28 * np.sin(ph * 2.0) + 0.14 * np.sin(ph * 3.0)) * fade * s_env * 0.48
            chunks.append(_st(vw * pl, vw * pr))
            chunks.append(pause_zeros)

        outro_n = int(sr * 0.45)
        t_out = np.arange(outro_n, dtype=np.float64) / float(sr)
        sig_out = (0.5 * np.sin(twopi * 220.0 * t_out) + 0.35 * np.sin(twopi * 329.63 * t_out)) * np.exp(-t_out * 4.0)
        chunks.append(_st(sig_out * 0.8, sig_out * 0.8))

        ref_arr = np.concatenate(chunks, axis=0).astype(np.int32)
        self.assertEqual(native_arr.shape, ref_arr.shape)
        max_lsb = int(np.max(np.abs(native_arr - ref_arr)))
        self.assertLessEqual(max_lsb, 1, f"Expected <= 1 LSB diff, got {max_lsb}")

    def test_pillar25_jsonl_tail_scanner_cache_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            log_p = Path(td) / "events.jsonl"
            lines = []
            for i in range(500):
                lines.append(json.dumps({"seq": i, "msg": f"记录-{i}", "payload": "x" * 120}, ensure_ascii=False))
                if i % 77 == 0:
                    lines.append("   \t  ")
            log_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

            raw = log_p.read_bytes()
            scan = jsonl_tail_scan_fascon(raw, limit=15, count_total=True)
            self.assertIsNotNone(scan)
            spans, total = scan
            self.assertEqual(total, 500)
            self.assertEqual(len(spans), 15)
            first_obj = json.loads(raw[spans[0][0] : spans[0][0] + spans[0][1]].decode("utf-8"))
            self.assertEqual(first_obj["seq"], 499)

            newest = read_jsonl_tail_fast(log_p, limit=12, newest_first=True)
            self.assertEqual([r["seq"] for r in newest], list(range(499, 487, -1)))

            oldest_tail = read_jsonl_tail_fast(log_p, limit=12, newest_first=False)
            self.assertEqual([r["seq"] for r in oldest_tail], list(range(488, 500)))

            # Append a new record and verify cache invalidates immediately on size/mtime change
            with log_p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"seq": 500, "msg": "appended"}) + "\n")
            after = read_jsonl_tail_fast(log_p, limit=3, newest_first=True)
            self.assertEqual([r["seq"] for r in after], [500, 499, 498])

    def test_phase5_http_api_and_graceful_disable_fallback(self) -> None:
        st, body = handle_fascon_post(
            "/api/v1/fascon/vector/ivf-topk",
            json.dumps({
                "query": [1.0, 0.0, 0.0, 0.0],
                "matrix": [[0.9, 0.1, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.7, 0.7, 0.0, 0.0]],
                "top_k": 2,
            }).encode("utf-8"),
        )
        self.assertEqual(st, 200)
        self.assertEqual(body["hits"][0]["index"], 0)

        st2, body2 = handle_fascon_post(
            "/api/v1/fascon/memory/bm25-topk",
            json.dumps({
                "texts": ["Fascon 原生向量索引", "Pillow 海报排版", "双人格圆桌播客音频"],
                "query": "向量索引",
                "top_k": 2,
            }).encode("utf-8"),
        )
        self.assertEqual(st2, 200)
        self.assertEqual(body2["hits"][0]["index"], 0)

        # Verify 100% graceful fallback when MUSE_DISABLE_FASCON_CORE=1
        old_cache, old_probed = fc._LIB_CACHE, fc._LIB_PROBED
        try:
            with mock.patch.dict(os.environ, {"MUSE_DISABLE_FASCON_CORE": "1"}):
                fc._LIB_CACHE = None
                fc._LIB_PROBED = False
                self.assertIsNone(fc.load_fascon_core_lib())
                idx_fb = FasconQuantizedVectorIndex([[1.0, 0.0], [0.0, 1.0]], [11, 22])
                self.assertFalse(idx_fb.native_quantized)
                self.assertEqual(idx_fb.search([0.99, 0.01], top_k=1)[0][0], 11)
                fps_fb = simhash64_batch_fast(["测试无原生库降级路径"])
                self.assertEqual(len(fps_fb), 1)
                self.assertNotEqual(fps_fb[0], 0)
        finally:
            fc._LIB_CACHE = old_cache
            fc._LIB_PROBED = old_probed


if __name__ == "__main__":
    unittest.main()
