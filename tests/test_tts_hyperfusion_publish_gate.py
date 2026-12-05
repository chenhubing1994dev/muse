from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from muse.publish_gate import approve_bundle_for_manual_publish, build_publish_bundle, bundle_from_video_package
from muse.tts_hyperfusion import INDEX_MODEL_REVISION


class TtsHyperfusionPublishGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.artifact = self.root / "video.md"
        self.artifact.write_text("# Video product\n", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def test_index_noncommercial_voice_blocks_manual_publish_without_written_authorization(self):
        bundle = build_publish_bundle(
            self.root / "bundle", [self.artifact], title="Index voice", channel="manual",
            narration_synthesis={
                "status": "completed", "engine": "index_mlx",
                "model_revision": INDEX_MODEL_REVISION,
                "license": "index-model-license", "non_commercial": True,
            },
        )
        self.assertFalse(bundle["tts_publication"]["publish_eligible"])
        self.assertTrue(bundle["tts_publication"]["blockers"])
        with self.assertRaises(PermissionError):
            approve_bundle_for_manual_publish(self.root / "bundle", approver="user:human")

    def test_soulx_apache_voice_allows_normal_human_gate_without_auto_publish(self):
        bundle = build_publish_bundle(
            self.root / "soulx-bundle", [self.artifact], title="SoulX voice", channel="manual",
            narration_synthesis={
                "status": "completed", "engine": "soulx_podcast",
                "model_revision": "7d381e3aa4f2ac9e23201b57957fd0499f8f2fd1",
                "license": "Apache-2.0",
            },
        )
        self.assertTrue(bundle["tts_publication"]["publish_eligible"])
        approved = approve_bundle_for_manual_publish(self.root / "soulx-bundle", approver="user:human")
        self.assertEqual(approved["status"], "approved_for_manual_publish")
        self.assertFalse(approved["publish_allowed"])

    def test_video_package_publish_bridge_reads_legacy_nested_index_license_and_blocks(self):
        package = self.root / "legacy-product"
        package.mkdir()
        (package / "video.mp4").write_bytes(bytes.fromhex("000000186674797069736f6d66697874757265"))
        (package / "subtitles.srt").write_text(
            "1\n00:00:00,000 --> 00:00:01,000\nfixture subtitle\n", encoding="utf-8"
        )
        (package / "manifest.json").write_text(json.dumps({
            "narration": {"synthesis": {
                "status": "completed", "engine": "index_mlx",
                "model_revision": INDEX_MODEL_REVISION,
                "license": "index-model-license", "non_commercial": True,
            }}
        }), encoding="utf-8")

        bundle = bundle_from_video_package(
            package, self.root / "legacy-publish", title="Legacy Index product"
        )

        self.assertEqual(bundle["narration_synthesis"]["engine"], "index_mlx")
        self.assertTrue(bundle["all_artifacts_valid"])
        self.assertFalse(bundle["tts_publication"]["publish_eligible"])
        with self.assertRaises(PermissionError):
            approve_bundle_for_manual_publish(self.root / "legacy-publish", approver="user:human")

    def test_video_package_publish_bridge_fails_closed_when_voice_has_no_license_record(self):
        package = self.root / "voice-without-license"
        (package / "narration").mkdir(parents=True)
        (package / "video.mp4").write_bytes(bytes.fromhex("000000186674797069736f6d66697874757265"))
        (package / "subtitles.srt").write_text(
            "1\n00:00:00,000 --> 00:00:01,000\nfixture subtitle\n", encoding="utf-8"
        )
        (package / "narration" / "voiceover.wav").write_bytes(b"RIFF-fixture")
        (package / "manifest.json").write_text(json.dumps({
            "narration": {"script": "legacy voice"}, "audio_asset": {"name": "voiceover.wav"},
        }), encoding="utf-8")

        bundle = bundle_from_video_package(
            package, self.root / "voice-without-license-publish", title="Legacy voice"
        )

        self.assertFalse(bundle["tts_publication"]["publish_eligible"])
        with self.assertRaises(PermissionError):
            approve_bundle_for_manual_publish(self.root / "voice-without-license-publish", approver="user:human")


    def test_unknown_tts_license_fails_closed_at_publish_gate(self):
        bundle = build_publish_bundle(
            self.root / "unknown-bundle", [self.artifact], title="Unknown voice", channel="manual",
            narration_synthesis={"status": "completed", "engine": "unknown_engine", "license": None},
        )
        self.assertFalse(bundle["tts_publication"]["publish_eligible"])
        with self.assertRaises(PermissionError):
            approve_bundle_for_manual_publish(self.root / "unknown-bundle", approver="human:reviewer")


if __name__ == "__main__":
    unittest.main()
