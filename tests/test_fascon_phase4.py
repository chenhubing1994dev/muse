"""Phase 4 Extreme Optimization Tests: Fascon v1.0.0 ABI v10005 (19 native pillars).

Compatible with both `python -m unittest` and `python -m pytest`.
"""
from __future__ import annotations

import math
import statistics
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from muse.fascon_core import (
    fascon_core_info,
    hero_frame_metrics_rgb_fascon,
    resample_pan_pcm16_fascon,
    score_audio_windows_fascon,
    simhash_query_dual_fascon,
    stabilize_face_keyframes_fascon,
    synth_ambient_bed_pcm16_fascon,
    synth_harmonic_ambient_pcm16_fascon,
    synth_movement_pcm16_fascon,
    synth_soundscape_pcm16_fascon,
)
from muse.video_face_framing import stabilize_face_keyframes
from muse.video_highlights import score_audio_windows
from muse.video_workflow import _scene_execution_waves


def _py_score_audio_windows(
    levels: list[float],
    shouts: list[float] | None,
    bands: list[float] | None,
    baseline_seconds: int,
) -> list[dict[str, float]]:
    out: list[dict[str, float]] = []
    for index, level in enumerate(levels):
        baseline = levels[max(0, index - baseline_seconds):index]
        if len(baseline) < 3:
            loudness, transition = 0.0, 0.0
        else:
            med = statistics.median(baseline)
            mad = statistics.median(abs(x - med) for x in baseline)
            scale = max(1.4826 * mad, 1.0)
            loudness = max(0.0, min(1.0, (level - med) / (4.0 * scale)))
            transition = max(0.0, min(1.0, (level - levels[index - 1] - 2.0) / 12.0))
        if bands is None:
            band_prom = 0.0
        else:
            bb = bands[max(0, index - baseline_seconds):index]
            if len(bb) < 3:
                band_prom = 0.0
            else:
                bmed = statistics.median(bb)
                bmad = statistics.median(abs(x - bmed) for x in bb)
                bscale = max(1.4826 * bmad, 1.0)
                band_prom = max(0.0, min(1.0, (bands[index] - bmed) / (4.0 * bscale)))
        if shouts is None:
            base = 0.75 * loudness + 0.25 * transition
        else:
            base = 0.60 * loudness + 0.20 * transition + 0.20 * shouts[index]
        score = base if bands is None else 0.85 * base + 0.15 * band_prom
        out.append({"loudness": loudness, "transition": transition, "band_prom": band_prom, "score": score})
    return out


@unittest.skipUnless(
    fascon_core_info().get("available", False),
    "muse_fascon_core native shared library not built on this host",
)
class TestFasconPhase4Pillars(unittest.TestCase):
    def test_abi_v10005_all_nineteen_pillars_ready(self) -> None:
        info = fascon_core_info()
        self.assertTrue(info["available"])
        self.assertGreaterEqual(info["abi_version"], 10005)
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
        }
        self.assertTrue(expected.issubset(pillars.keys()))
        for key in expected:
            self.assertTrue(pillars[key], f"pillar {key} should be active")

    def test_pillar14_dual_simhash_query_and_corroborator(self) -> None:
        rng = np.random.default_rng(14)
        n = 1500
        title_fps = rng.integers(0, np.uint64(1 << 63), size=n, dtype=np.uint64)
        body_fps = rng.integers(0, np.uint64(1 << 63), size=n, dtype=np.uint64)
        q_title = int(title_fps[17]) ^ 0b101101  # hamming 4
        q_body = int(body_fps[999]) ^ 0b1110101  # hamming 5

        hits = simhash_query_dual_fascon(
            q_title, q_body, title_fps, body_fps, max_title_hamming=9, max_body_hamming=8
        )
        self.assertIsNotNone(hits)
        hit_map = {idx: (td, bd) for idx, td, bd in hits}
        expected = {
            i
            for i in range(n)
            if (int(title_fps[i]) ^ q_title).bit_count() <= 9
            or (int(body_fps[i]) ^ q_body).bit_count() <= 8
        }
        self.assertEqual(set(hit_map.keys()), expected)
        self.assertIn(17, hit_map)
        self.assertEqual(hit_map[17][0], 4)
        self.assertIn(999, hit_map)
        self.assertEqual(hit_map[999][1], 5)

        # End-to-end CorroborationStore merge test
        from muse.opportunity_radar.dedup_corroborator import CorroborationStore
        from muse.opportunity_radar.models import (
            AccessTier,
            EvidenceRecord,
            OpportunityCandidate,
            OpportunityLane,
            VerificationStatus,
        )

        with tempfile.TemporaryDirectory() as td:
            store = CorroborationStore(Path(td) / "radar.db")
            try:
                base_ev = EvidenceRecord(
                    source_id="src-a",
                    source_type="rss",
                    url="https://example.org/posts/fascon-launch",
                    title="Fascon v1.0.0 Native Core Launches Globally",
                    observed_at="2026-12-14T00:00:00+00:00",
                    content_sha256="a" * 64,
                )
                c1 = OpportunityCandidate(
                    candidate_id="cand-1",
                    title="Fascon v1.0.0 Native Core Launches Globally",
                    summary="Zero-dependency compiled C11 engine accelerates audio and video pipelines.",
                    url="https://example.org/posts/fascon-launch",
                    lane=OpportunityLane.TECH_FUSION,
                    access_tier=AccessTier.TRULY_FREE,
                    verification_status=VerificationStatus.UNVERIFIED,
                    expires_at=None,
                    value=0.8,
                    credibility=0.7,
                    muse_fit=0.9,
                    friction_penalty=0.1,
                    evidence_chain=(base_ev,),
                )
                r1 = store.merge(c1)
                self.assertTrue(r1.created)

                # Different URL, nearly identical title/summary -> should deduplicate via Fascon pre-filter
                c2 = OpportunityCandidate(
                    candidate_id="cand-2",
                    title="Fascon v1.0.0 Native Core Launches Globally!",
                    summary="Zero-dependency compiled C11 engine accelerates audio and video pipelines.",
                    url="https://mirror.news.net/articles/fascon-v1-launch",
                    lane=OpportunityLane.TECH_FUSION,
                    access_tier=AccessTier.TRULY_FREE,
                    verification_status=VerificationStatus.UNVERIFIED,
                    expires_at=None,
                    value=0.8,
                    credibility=0.7,
                    muse_fit=0.9,
                    friction_penalty=0.1,
                    evidence_chain=(
                        EvidenceRecord(
                            source_id="src-b",
                            source_type="rss",
                            url="https://mirror.news.net/articles/fascon-v1-launch",
                            title="Fascon v1.0.0 Native Core Launches Globally!",
                            observed_at="2026-12-14T01:00:00+00:00",
                            content_sha256="b" * 64,
                        ),
                    ),
                )
                r2 = store.merge(c2)
                self.assertFalse(r2.created)
                self.assertEqual(r2.candidate.candidate_id, "cand-1")
                self.assertEqual(r2.distinct_source_count, 2)

                # Unrelated candidate -> should insert cleanly with zero false-positive merge
                c3 = OpportunityCandidate(
                    candidate_id="cand-3",
                    title="Quantum Cryptography Research Grant Open for Proposals",
                    summary="International consortium announces post-quantum lattice standardization funding.",
                    url="https://grants.example.edu/pqc-2026",
                    lane=OpportunityLane.TECH_FUSION,
                    access_tier=AccessTier.TRULY_FREE,
                    verification_status=VerificationStatus.UNVERIFIED,
                    expires_at=None,
                    value=0.8,
                    credibility=0.7,
                    muse_fit=0.9,
                    friction_penalty=0.1,
                    evidence_chain=(
                        EvidenceRecord(
                            source_id="src-c",
                            source_type="rss",
                            url="https://grants.example.edu/pqc-2026",
                            title="Quantum Cryptography Research Grant Open for Proposals",
                            observed_at="2026-12-14T02:00:00+00:00",
                            content_sha256="c" * 64,
                        ),
                    ),
                )
                r3 = store.merge(c3)
                self.assertTrue(r3.created)
            finally:
                store.close()

    def test_pillar15_audio_highlights_sliding_median_mad_parity(self) -> None:
        rng = np.random.default_rng(15)
        for baseline in (10, 15, 60):
            n = 240
            rms = (rng.normal(-22.0, 5.5, size=n)).tolist()
            rms[50] = -4.0
            rms[130] = -2.5
            shouts = np.clip(rng.uniform(0.0, 1.0, size=n), 0.0, 1.0).tolist()
            bands = (rng.normal(-26.0, 4.0, size=n)).tolist()

            # Mode A: rms only
            res_a = score_audio_windows(rms, baseline_seconds=baseline)
            ref_a = _py_score_audio_windows(rms, None, None, baseline)
            for i in range(n):
                self.assertAlmostEqual(res_a[i]["loudness_jump"], ref_a[i]["loudness"], places=12)
                self.assertAlmostEqual(res_a[i]["quiet_to_loud"], ref_a[i]["transition"], places=12)
                self.assertAlmostEqual(res_a[i]["score"], ref_a[i]["score"], places=12)

            # Mode B: rms + shouts + band_energy_db
            res_b = score_audio_windows(
                rms, shout_scores=shouts, band_energy_db=bands, baseline_seconds=baseline
            )
            ref_b = _py_score_audio_windows(rms, shouts, bands, baseline)
            for i in range(n):
                self.assertAlmostEqual(res_b[i]["loudness_jump"], ref_b[i]["loudness"], places=12)
                self.assertAlmostEqual(res_b[i]["quiet_to_loud"], ref_b[i]["transition"], places=12)
                self.assertAlmostEqual(res_b[i]["band_prominence_2_4khz"], ref_b[i]["band_prom"], places=12)
                self.assertAlmostEqual(res_b[i]["score"], ref_b[i]["score"], places=12)

        self.assertIsNotNone(score_audio_windows_fascon([-20.0] * 25, baseline_seconds=10))

    def test_pillar16_four_fused_audio_synthesizers_parity(self) -> None:
        # 16a: Harmonic Ambient Mono
        sr = 24000
        dur = 2.5
        n = int(sr * dur)
        freqs4 = (220.0, 261.63, 329.63, 440.0)
        pcm_a = synth_harmonic_ambient_pcm16_fascon(n, sr, dur, freqs4)
        self.assertIsNotNone(pcm_a)
        arr_a = np.frombuffer(pcm_a, dtype="<i2")
        t = np.arange(n, dtype=np.float64) / float(sr)
        env = np.ones(n, dtype=np.float64)
        env[t < 0.8] = t[t < 0.8] / 0.8
        env[t > dur - 1.0] = np.maximum(0.0, (dur - t[t > dur - 1.0]) / 1.0)
        twopi = 2.0 * math.pi
        val = (
            0.34 * np.sin(twopi * freqs4[0] * t)
            + 0.26 * np.sin(twopi * freqs4[1] * t + 0.4)
            + 0.22 * np.sin(twopi * freqs4[2] * t + 0.9)
            + 0.14 * np.sin(twopi * freqs4[3] * t) * (0.5 + 0.5 * np.sin(twopi * 0.5 * t))
        )
        ref_a = (np.clip(val * env * (0.72 + 0.28 * np.sin(twopi * 0.25 * t)) * 0.55, -1.0, 1.0) * 32767.0).astype("<i2")
        self.assertLessEqual(int(np.max(np.abs(arr_a.astype(np.int32) - ref_a.astype(np.int32)))), 1)

        # 16b: Stereo Ambient Bed
        sr_b = 44100
        n_b = 44100
        fade_b = 4410
        freqs_b = (196.0, 246.94, 293.66, 392.0)
        pcm_b = synth_ambient_bed_pcm16_fascon(n_b, sr_b, freqs_b, fade_b)
        self.assertIsNotNone(pcm_b)
        arr_b = np.frombuffer(pcm_b, dtype="<i2").reshape(n_b, 2)
        self.assertEqual(arr_b.shape, (n_b, 2))
        self.assertEqual(int(arr_b[0, 0]), 0)
        self.assertGreater(int(np.max(np.abs(arr_b))), 5000)

        # 16c: Movement Synth + RMS/Peak/32-Bin Envelope
        ratios = (1.0, 1.125, 1.25, 1.5, 1.6667)
        mv = synth_movement_pcm16_fascon(22050, 22050, 432.0, ratios, 2, 3087)
        self.assertIsNotNone(mv)
        stereo_mv, rms_db, peak_v, env_bins = mv
        self.assertEqual(stereo_mv.shape, (22050, 2))
        self.assertEqual(len(env_bins), 32)
        self.assertGreater(peak_v, 0.3)
        self.assertLess(rms_db, 0.0)
        self.assertGreater(rms_db, -30.0)

        # 16d: Soundscape Synth
        pcm_d = synth_soundscape_pcm16_fascon(22050, 22050, [261.63, 329.63, 392.0], 3)
        self.assertIsNotNone(pcm_d)
        arr_d = np.frombuffer(pcm_d, dtype="<i2").reshape(22050, 2)
        self.assertEqual(arr_d.shape, (22050, 2))
        self.assertGreater(int(np.max(np.abs(arr_d))), 5000)

    def test_pillar17_face_keyframe_stabilize_exact_parity(self) -> None:
        keyframes = [
            {"time_seconds": 0.0, "center_x": 0.50},
            {"time_seconds": 0.25, "center_x": 0.95},
            {"time_seconds": 0.50, "center_x": 0.10},
            {"time_seconds": 1.00, "center_x": 0.60},
            {"time_seconds": 1.50, "center_x": 0.58},
            {"time_seconds": 2.00, "center_x": 0.05},
        ]
        stab, meta = stabilize_face_keyframes(keyframes, max_speed_per_second=0.9, smoothing_alpha=0.75)

        # Reference pure Python
        prev_t = keyframes[0]["time_seconds"]
        prev_raw = keyframes[0]["center_x"]
        prev_c = prev_raw
        ref_centers = [prev_c]
        clamped = 0
        max_raw = 0.0
        max_out = 0.0
        for item in keyframes[1:]:
            t = item["time_seconds"]
            rc = item["center_x"]
            dt = t - prev_t
            max_raw = max(max_raw, abs(rc - prev_raw) / dt)
            delta = rc - prev_c
            max_step = 0.9 * dt
            if abs(delta) > max_step:
                target = prev_c + math.copysign(max_step, delta)
                clamped += 1
            else:
                target = rc
            c = min(1.0, max(0.0, prev_c + 0.75 * (target - prev_c)))
            max_out = max(max_out, abs(c - prev_c) / dt)
            ref_centers.append(round(c, 6))
            prev_t, prev_raw, prev_c = t, rc, c

        self.assertEqual([k["center_x"] for k in stab], ref_centers)
        self.assertEqual(meta["clamped_keyframes"], clamped)
        self.assertEqual(meta["max_raw_speed_per_second"], round(max_raw, 6))
        self.assertEqual(meta["max_output_speed_per_second"], round(max_out, 6))
        self.assertIsNotNone(stabilize_face_keyframes_fascon([0.0, 1.0], [0.2, 0.8]))

    def test_pillar18_hero_frame_rgb_exact_pillow_parity_and_dag(self) -> None:
        rng = np.random.default_rng(18)
        rgb = rng.integers(0, 256, size=(180, 320, 3), dtype=np.uint8)
        m = hero_frame_metrics_rgb_fascon(rgb)
        self.assertIsNotNone(m)
        try:
            from PIL import Image, ImageFilter, ImageStat

            im = Image.fromarray(rgb, mode="RGB")
            gray = im.convert("L")
            edges = gray.filter(ImageFilter.FIND_EDGES)
            hsv = im.convert("HSV")
            self.assertAlmostEqual(m["sharpness"], ImageStat.Stat(edges).stddev[0], places=6)
            self.assertAlmostEqual(m["luma_mean"], ImageStat.Stat(gray).mean[0], places=6)
            self.assertAlmostEqual(m["contrast"], ImageStat.Stat(gray).stddev[0], places=6)
            self.assertAlmostEqual(m["saturation"], ImageStat.Stat(hsv).mean[1], places=6)
        except ImportError:
            self.assertGreater(m["sharpness"], 0.0)

        # Also test non-320 width fallback branch
        rgb_wide = rng.integers(0, 256, size=(40, 400, 3), dtype=np.uint8)
        mw = hero_frame_metrics_rgb_fascon(rgb_wide)
        self.assertIsNotNone(mw)
        self.assertGreater(mw["sharpness"], 0.0)

        # video_workflow DAG cycle & waves check
        waves = _scene_execution_waves([
            {"id": "s1", "depends_on": []},
            {"id": "s2", "depends_on": ["s1"]},
            {"id": "s3", "depends_on": ["s1"]},
            {"id": "s4", "depends_on": ["s2", "s3"]},
        ])
        self.assertEqual(waves, [["s1"], ["s2", "s3"], ["s4"]])
        with self.assertRaises(ValueError):
            _scene_execution_waves([
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ])

    def test_pillar19_voice_resample_pan_exact_parity(self) -> None:
        rng = np.random.default_rng(19)
        for ch in (1, 2):
            n_frames = 8000
            pcm = rng.integers(-28000, 28000, size=n_frames * ch, dtype="<i2")
            step = 24000.0 / 22050.0
            pan_l, pan_r = 0.88, 0.45
            out = resample_pan_pcm16_fascon(pcm, ch, step, pan_l, pan_r)
            self.assertIsNotNone(out)

            mono = pcm[::ch] if ch > 1 else pcm
            out_n = int(math.ceil(n_frames / step))
            idx = np.minimum(n_frames - 1, (np.arange(out_n, dtype=np.float64) * step).astype(np.int64))
            res = mono[idx].astype(np.float64)
            ref = np.empty((out_n, 2), dtype="<i2")
            ref[:, 0] = np.clip((res * pan_l).astype(np.int64), -32767, 32767).astype("<i2")
            ref[:, 1] = np.clip((res * pan_r).astype(np.int64), -32767, 32767).astype("<i2")
            self.assertTrue(np.array_equal(out, ref), f"Mismatch for ch={ch}")

        # End-to-end mix_voice_stems_to_stereo_wav check
        from muse.soul_dna_director import mix_voice_stems_to_stereo_wav

        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "a.wav"
            p2 = Path(td) / "b.wav"
            out_wav = Path(td) / "mix.wav"
            tone = (0.3 * np.sin(2.0 * np.pi * 440.0 * np.arange(16000) / 24000.0) * 32767.0).astype("<i2").tobytes()
            for p in (p1, p2):
                with wave.open(str(p), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(24000)
                    wf.writeframes(tone)
            meta = mix_voice_stems_to_stereo_wav([(p1, "A"), (p2, "B")], out_wav, target_sr=22050)
            self.assertIsNotNone(meta)
            self.assertEqual(meta["channels"], 2)
            self.assertEqual(meta["sample_rate"], 22050)
            self.assertTrue(out_wav.is_file())


if __name__ == "__main__":
    unittest.main()
