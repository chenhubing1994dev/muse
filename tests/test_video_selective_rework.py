"""Tests for Video QA selective stage rework (Scenario B) and R4->Workflow C bundle bridge (P1-3)."""
from __future__ import annotations

import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from muse.media import discover_media_tools
from muse.one_click_video import (
    HUMAN_REVIEW_CONFIRMATION_PHRASE,
    bundle_verified_product_for_workflow_c,
    classify_qa_failure,
    default_human_review_passphrase_path,
    enrich_cantonese_narration_segments,
    get_passphrase_file_fingerprint,
    rework_video_stage_via_commander,
    run_one_click_video_via_commander,
    save_human_review_passphrase_hash,
    submit_human_review,
)


def _write_wav(path: Path, *, duration_seconds: float = 4.5, sample_rate: int = 48_000) -> Path:
    n_frames = int(sample_rate * duration_seconds)
    samples = bytearray()
    for i in range(n_frames):
        t = i / sample_rate
        env = 0.55 * (0.65 + 0.35 * math.sin(2.0 * math.pi * 3.0 * t))
        val = env * (0.6 * math.sin(2.0 * math.pi * 240.0 * t) + 0.4 * math.sin(2.0 * math.pi * 480.0 * t))
        pcm = max(-32767, min(32767, int(val * 24000)))
        samples.extend(struct.pack("<h", pcm))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(samples))
    return path


class VideoSelectiveReworkAndBundleTests(unittest.TestCase):
    def test_classify_qa_failure_maps_stages(self) -> None:
        clean = classify_qa_failure({"passed": True, "warnings": []})
        self.assertEqual(clean["failure_stage"], "none")
        self.assertFalse(clean["rework_required"])
        self.assertEqual(
            classify_qa_failure({"passed": False, "warnings": ["subtitle timing overflow"]})["failure_stage"],
            "subtitle_timing",
        )
        self.assertEqual(
            classify_qa_failure({"passed": False, "warnings": ["audio loudness -28 LUFS"]})["failure_stage"],
            "audio_loudness",
        )
        vis = classify_qa_failure(
            {"passed": False, "warnings": ["black frame detected in scene_2"], "affected_scene_ids": ["scene_2"]}
        )
        self.assertEqual(vis["failure_stage"], "visual_shot")
        self.assertEqual(vis["affected_scene_ids"], ["scene_2"])
        self.assertEqual(vis["reasons"], ["black frame detected in scene_2"])
        self.assertTrue(vis["rework_required"])
        self.assertEqual(vis["recommended_handler"], "video_p0.compose_video")
        self.assertEqual(vis["skill_id"], "skill.video.qa_classify")

        # Numeric loudness bounds should also trigger audio_loudness classification
        loud_num = classify_qa_failure({"passed": False, "audio_quality": {"integrated_lufs": -8.2, "true_peak_dbfs": -0.1}})
        self.assertEqual(loud_num["failure_stage"], "audio_loudness")
        self.assertTrue(loud_num["rework_required"])

    def test_selective_rework_reuses_upstream_and_workflow_c_bundle_enforces_hmac(self) -> None:
        inv = discover_media_tools()
        if not any(t.tool_id == "ffmpeg" for t in inv.tools):
            self.skipTest("ffmpeg not installed in this environment")

        synth_calls = 0

        def fake_synth(segments, output_path, **kwargs):
            nonlocal synth_calls
            synth_calls += 1
            _write_wav(Path(output_path), duration_seconds=4.5)
            return {
                "status": "completed",
                "engine": "test-synthetic-pcm",
                "model_repo": "muse/test-fixture",
                "model_revision": "0" * 40,
                "license": "Apache-2.0",
                "segments": [
                    {"start_seconds": 0.0, "end_seconds": 1.5, "duration_seconds": 1.5},
                    {"start_seconds": 1.5, "end_seconds": 3.0, "duration_seconds": 1.5},
                    {"start_seconds": 3.0, "end_seconds": 4.5, "duration_seconds": 1.5},
                ],
            }

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            res = run_one_click_video_via_commander(
                ws,
                topic="Selective Rework Verification",
                platform="douyin",
                language="zh-HK",
                narration_synthesizer=fake_synth,
            )
            self.assertTrue(res["ok"], f"Initial run failed: {res}")
            self.assertEqual(synth_calls, 1)
            plan_id = res["plan_id"]

            # Selective rework of subtitle_timing MUST reuse upstream audio without re-running synth_calls
            rework_calls = 0

            def subtitle_rework_handler(payload):
                nonlocal rework_calls
                rework_calls += 1
                self.assertEqual(payload["failure_stage"], "subtitle_timing")
                artifacts = {item["artifact"]: item for item in payload["reused_upstream_artifacts"]}
                self.assertIn("narration.wav", artifacts)
                self.assertIn("plan_script.json", artifacts)
                self.assertEqual(len(artifacts["narration.wav"]["sha256"]), 64)
                return {"rebuilt_srt": True}

            compose_meta = json.loads(
                (ws / "data" / "one_click_video" / plan_id / "compose_video.json").read_text(encoding="utf-8")
            )
            self.assertEqual(compose_meta.get("audio_mix_mode"), "subtitle_envelope+amix_loudnorm")

            rw = rework_video_stage_via_commander(
                ws,
                plan_id,
                failure_stage="subtitle_timing",
                rework_handler=subtitle_rework_handler,
                max_rework_attempts=1,
            )
            self.assertTrue(rw["ok"], f"Rework failed: {rw}")
            self.assertEqual(rework_calls, 1)
            self.assertEqual(synth_calls, 1)  # Upstream TTS was NEVER re-executed

            # Second rework exceeds max_rework_attempts=1 and fails closed
            rw2 = rework_video_stage_via_commander(
                ws,
                plan_id,
                failure_stage="subtitle_timing",
                rework_handler=subtitle_rework_handler,
                max_rework_attempts=1,
            )
            self.assertFalse(rw2["ok"])
            self.assertEqual(rw2["status"], "rework_budget_exhausted")

            # Tampering with upstream narration.wav must fail-closed on subsequent rework
            wav_file = ws / "data" / "one_click_video" / plan_id / "audio" / "narration.wav"
            orig_bytes = wav_file.read_bytes()
            try:
                wav_file.write_bytes(orig_bytes + b"\x00\x00")
                with self.assertRaises(PermissionError):
                    rework_video_stage_via_commander(
                        ws,
                        plan_id,
                        failure_stage="visual_shot",
                        rework_handler=subtitle_rework_handler,
                        max_rework_attempts=5,
                    )
            finally:
                wav_file.write_bytes(orig_bytes)

            # Workflow C publish bundle bridge: must reject unapproved product, accept real HMAC approval
            products_root = ws / "data" / "products"
            init_id = res["product"]["initiative_id"]
            ver_id = res["product"]["version_id"]
            passphrase = "owner-strong-passphrase-2026"
            store_path = default_human_review_passphrase_path(products_root)
            save_human_review_passphrase_hash(store_path, passphrase)
            fp = get_passphrase_file_fingerprint(store_path)

            with self.assertRaises(PermissionError):
                bundle_verified_product_for_workflow_c(
                    ws, init_id, ver_id, passphrase=passphrase, expected_passphrase_fingerprint=fp
                )

            submit_human_review(
                products_root,
                init_id,
                ver_id,
                reviewer="user:owner",
                decision="approved",
                confirmation=HUMAN_REVIEW_CONFIRMATION_PHRASE,
                passphrase=passphrase,
                passphrase_store_path=store_path,
                expected_passphrase_fingerprint=fp,
                test_fixture=False,
            )

            bundled = bundle_verified_product_for_workflow_c(
                ws,
                init_id,
                ver_id,
                passphrase=passphrase,
                passphrase_store_path=store_path,
                expected_passphrase_fingerprint=fp,
            )
            self.assertTrue(bundled["ok"])
            self.assertFalse(bundled["publish_allowed"])
            self.assertTrue(Path(bundled["manifest_path"]).is_file())

    def test_cantonese_jyutping_and_prosodic_boundary_enrichment(self) -> None:
        scenes = [
            {
                "id": "sc_1",
                "title": "开场",
                "narration": "你好香港",
                "jyutping_hint": "nei5 hou2 hoeng1 gong2",
                "boundary_candidates": [
                    {
                        "time_seconds": 2.18,
                        "semantic_boundary_confirmed": True,
                        "acoustic_cues": ["pause", "preboundary_lengthening"],
                        "continuity_risk": "low",
                    }
                ],
            },
            {
                "id": "sc_2",
                "title": "核心",
                "narration": "今日讲下入声字",
                "jyutping_hint": "gam1 jat6 gong2 haa5 jap6 sing1 zi6",
                "boundary_candidates": [
                    {
                        # Pitch reset alone must be rejected for Cantonese
                        "time_seconds": 4.10,
                        "semantic_boundary_confirmed": True,
                        "acoustic_cues": ["pitch_reset"],
                        "continuity_risk": "low",
                    }
                ],
            },
            {
                "id": "sc_3",
                "title": "收尾",
                "narration": "多谢收睇",
            },
        ]
        segments = [
            {"scene_id": "sc_1", "start_seconds": 0.0, "end_seconds": 2.0, "duration_seconds": 2.0},
            {"scene_id": "sc_2", "start_seconds": 2.0, "end_seconds": 4.0, "duration_seconds": 2.0},
            {"scene_id": "sc_3", "start_seconds": 4.0, "end_seconds": 6.0, "duration_seconds": 2.0},
        ]
        adjusted, meta = enrich_cantonese_narration_segments(scenes, segments)
        self.assertEqual(meta["jyutping_validated_scenes"], 2)
        self.assertEqual(meta["boundaries_snapped"], 1)
        self.assertAlmostEqual(adjusted[0]["end_seconds"], 2.18)
        self.assertAlmostEqual(adjusted[1]["start_seconds"], 2.18)
        self.assertAlmostEqual(adjusted[1]["end_seconds"], 4.0)  # pitch_reset alone rejected
        self.assertEqual(adjusted[1]["jyutping"]["checked_tone_count"], 2)  # jat6, jap6

        # Invalid Jyutping must fail closed rather than silently stripping
        bad_scenes = [{"id": "sc_bad", "jyutping_hint": "not_jyutping_99"}]
        with self.assertRaises(ValueError):
            enrich_cantonese_narration_segments(bad_scenes, segments[:1])


if __name__ == "__main__":
    unittest.main()
