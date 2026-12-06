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
        self.assertEqual(classify_qa_failure({"passed": True, "warnings": []})["failure_stage"], "none")
        self.assertEqual(
            classify_qa_failure({"passed": False, "warnings": ["subtitle timing overflow"]})["failure_stage"],
            "subtitle_timing",
        )
        self.assertEqual(
            classify_qa_failure({"passed": False, "warnings": ["audio loudness -28 LUFS"]})["failure_stage"],
            "audio_loudness",
        )
        self.assertEqual(
            classify_qa_failure({"passed": False, "warnings": ["black frame detected in scene_2"], "affected_scene_ids": ["scene_2"]}),
            {"failure_stage": "visual_shot", "affected_scene_ids": ["scene_2"], "reasons": ["black frame detected in scene_2"]},
        )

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
                self.assertGreaterEqual(len(payload["reused_upstream_artifacts"]), 1)
                return {"rebuilt_srt": True}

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


if __name__ == "__main__":
    unittest.main()
