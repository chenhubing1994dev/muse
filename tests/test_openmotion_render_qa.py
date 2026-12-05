from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from muse.media import discover_media_tools
from muse.openmotion_render_qa import inspect_openmotion_render

class OpenMotionRenderQATests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.initiative = "a" * 32
        self.version = "b" * 20
        self.products_root = self.root / "products"
        self.product_dir = self.products_root / self.initiative / self.version
        self.product_dir.mkdir(parents=True)
        self.source_mp4 = self.product_dir / "video.mp4"
        self.source_mp4.write_bytes(b"verified-source-product-video")
        self.scene1 = b"verified-scene-one"
        self.scene2 = b"verified-scene-two"
        self.scene_assets = [
            {"order": 1, "name": "scene-01.mp4", "bytes": len(self.scene1), "sha256": hashlib.sha256(self.scene1).hexdigest()},
            {"order": 2, "name": "scene-02.mp4", "bytes": len(self.scene2), "sha256": hashlib.sha256(self.scene2).hexdigest()},
        ]
        self.storyboard = {
            "title": "QA Fixture",
            "scenes": [
                {"source_file": "scene-01.mp4", "duration_seconds": 2.5},
                {"source_file": "scene-02.mp4", "duration_seconds": 2.5},
            ],
            "scene_assets": self.scene_assets,
        }
        self.storyboard_path = self.product_dir / "storyboard.json"
        self.storyboard_path.write_text(json.dumps(self.storyboard), encoding="utf-8")
        self.source_mp4_sha = hashlib.sha256(self.source_mp4.read_bytes()).hexdigest()
        self.storyboard_sha = hashlib.sha256(self.storyboard_path.read_bytes()).hexdigest()
        self.product_manifest = {
            "product_kind": "video_creator",
            "initiative_id": self.initiative,
            "version_id": self.version,
            "title": "QA Fixture",
            "video_metadata": {"duration_seconds": 5.0, "width": 640, "height": 360, "fps": 24, "has_audio": True},
            "files": {"video.mp4": self.source_mp4_sha, "storyboard.json": self.storyboard_sha},
            "scene_assets": self.scene_assets,
        }
        self.product_manifest_path = self.product_dir / "manifest.json"
        self.product_manifest_path.write_text(json.dumps(self.product_manifest), encoding="utf-8")
        self.source_manifest_sha = hashlib.sha256(self.product_manifest_path.read_bytes()).hexdigest()
        self.verified = {
            "validated": True,
            "manifest_sha256": self.source_manifest_sha,
            "mp4_sha256": self.source_mp4_sha,
            "storyboard_sha256": self.storyboard_sha,
        }

        self.project = self.root / "openmotion-project"
        (self.project / "assets").mkdir(parents=True)
        (self.project / "assets" / "scene-01.mp4").write_bytes(self.scene1)
        (self.project / "assets" / "scene-02.mp4").write_bytes(self.scene2)
        (self.project / "assets" / "program.mp4").write_bytes(self.source_mp4.read_bytes())
        (self.project / "index.html").write_text("<!doctype html><title>test</title>", encoding="utf-8")
        (self.project / "hyperframes.json").write_text("{}", encoding="utf-8")
        self.manifest = self.project / "muse-openmotion-manifest.json"
        self.editor_manifest = {
            "schema_version": 1,
            "engine": "openmotion",
            "format": "hyperframes-html",
            "target_hyperframes_version": "0.9.7",
            "width": 640,
            "height": 360,
            "fps": 24,
            "duration_seconds": 5.0,
            "assets": [
                {"role": "footage", "id": "shot-001", "asset": "assets/scene-01.mp4", "sha256": self.scene_assets[0]["sha256"]},
                {"role": "footage", "id": "shot-002", "asset": "assets/scene-02.mp4", "sha256": self.scene_assets[1]["sha256"]},
                {"role": "program", "id": "audio-001", "asset": "assets/program.mp4", "sha256": self.source_mp4_sha},
            ],
            "source_product": {
                "initiative_id": self.initiative,
                "version_id": self.version,
                "manifest_sha256": self.source_manifest_sha,
                "mp4_sha256": self.source_mp4_sha,
                "scene_assets": self.scene_assets,
            },
            "shot_mapping": {
                "status": "restored",
                "scene_count": 2,
                "shots": [
                    {"id": "shot-001", "timeline_start_seconds": 0.0, "timeline_end_seconds": 3.0, "duration_seconds": 3.0},
                    {"id": "shot-002", "timeline_start_seconds": 2.5, "timeline_end_seconds": 5.0, "duration_seconds": 2.5},
                ],
            },
            "transition_visuals_applied": False,
            "transition_visuals_status": "studio_edit_pending",
        }
        self.manifest.write_text(json.dumps(self.editor_manifest), encoding="utf-8")
        self.render = self.root / "studio-render.mp4"
        self.render.write_bytes(b"not-a-real-mp4-fixture")
        self.output = self.root / "qa-output" / "report.json"
        self.output.parent.mkdir(parents=True)
        self.verify_patcher = patch(
            "muse.openmotion_render_qa.VideoProductBuilder.verify_path",
            return_value=self.verified,
        )
        self.verify_patcher.start()

    def tearDown(self):
        self.verify_patcher.stop()
        self.temp.cleanup()

    def _inspect_pass(self, path, **kwargs):
        return {
            "status": "passed",
            "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            "checks": {"probe": {"passed": True}, "full_decode": {"passed": True}},
            "metadata": {"duration_seconds": 5.0, "width": 640, "height": 360, "fps": 30.0},
            "quality_signals": {"status": "observed"},
            "audio_quality": {"status": "observed"},
            "warnings": [{"code": "frozen_frames", "start_seconds": 2.8, "duration_seconds": 0.4}],
        }

    def _run(self, **overrides):
        args = {
            "rendered_mp4": self.render,
            "project_manifest": self.manifest,
            "products_root": self.products_root,
            "initiative_id": self.initiative,
            "version_id": self.version,
            "ffprobe_path": "ffprobe",
            "ffmpeg_path": "ffmpeg",
            "output_report": None,
        }
        args.update(overrides)
        return inspect_openmotion_render(**args)

    def test_passed_render_is_bound_to_verified_product_project_and_render_hash(self):
        expected_render = hashlib.sha256(self.render.read_bytes()).hexdigest()
        expected_project = hashlib.sha256(self.manifest.read_bytes()).hexdigest()
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass) as inspect:
            report = self._run(
                expected_render_sha256=expected_render,
                expected_project_manifest_sha256=expected_project,
            )
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["render_verified"])
        self.assertTrue(report["source_product"]["verified"])
        self.assertFalse(report["publication_approved"])
        self.assertEqual(report["source_product"]["initiative_id"], self.initiative)
        self.assertEqual(report["source_product"]["version_id"], self.version)
        self.assertEqual(report["source_product"]["manifest_sha256"], self.source_manifest_sha)
        self.assertEqual(report["project_manifest_sha256"], expected_project)
        self.assertEqual(report["project_version_id"], f"sha256:{report['project_tree_sha256']}")
        self.assertEqual(report["warning_mapping"][0]["mapping_status"], "mapped")
        self.assertEqual(
            [item["scene_id"] for item in report["warning_mapping"][0]["storyboard_matches"]],
            ["shot-001", "shot-002"],
        )
        self.assertEqual(
            [item["source_file"] for item in report["warning_mapping"][0]["storyboard_matches"]],
            ["scene-01.mp4", "scene-02.mp4"],
        )
        self.assertIn("render_fps_differs_from_project", {x["code"] for x in report["technical_qa"]["warnings"]} | {x["code"] for x in report["warning_mapping"]})
        inspect.assert_called_once()

    def test_missing_render_is_failed_and_never_verified(self):
        report = self._run(rendered_mp4=self.root / "missing.mp4")
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIsNone(report["render_sha256"])
        self.assertIn("render_file", report["failure_codes"])

    def test_render_hash_mismatch_stops_before_ffprobe_or_decode(self):
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass) as inspect:
            report = self._run(expected_render_sha256="0" * 64)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("render_hash_mismatch", report["failure_codes"])
        inspect.assert_not_called()

    def test_decode_failure_is_reflected_in_report_and_not_verified(self):
        def failed_decode(path, **kwargs):
            result = self._inspect_pass(path, **kwargs)
            result["status"] = "failed"
            result["checks"]["full_decode"] = {"passed": False, "detail": "corrupt packet"}
            return result

        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=failed_decode):
            report = self._run()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("technical_qa_failed", report["failure_codes"])
        self.assertFalse(report["technical_qa"]["checks"]["full_decode"]["passed"])

    def test_oversized_render_is_rejected_before_inspection(self):
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass) as inspect:
            report = self._run(max_render_bytes=4)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("render_too_large", report["failure_codes"])
        inspect.assert_not_called()

    def test_source_product_manifest_mismatch_fails_closed(self):
        self.product_manifest["title"] = "Tampered after export"
        self.product_manifest_path.write_text(json.dumps(self.product_manifest), encoding="utf-8")
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass) as inspect:
            report = self._run()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("source_product_binding_failed", report["failure_codes"])
        inspect.assert_not_called()

    def test_project_asset_hash_mismatch_fails_closed(self):
        (self.project / "assets" / "scene-01.mp4").write_bytes(b"tampered-scene")
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass) as inspect:
            report = self._run()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("project_asset_integrity_failed", report["failure_codes"])
        inspect.assert_not_called()

    def test_missing_shot_map_fails_closed_for_scene_level_claims(self):
        self.editor_manifest["shot_mapping"] = {"status": "not_applicable", "scene_count": 0, "shots": []}
        self.manifest.write_text(json.dumps(self.editor_manifest), encoding="utf-8")
        report = self._run()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertIn("shot_mapping_unavailable", report["failure_codes"])

    def test_writes_hash_bound_qa_sidecar_without_publication_approval(self):
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass):
            report = self._run(output_report=self.output)
        stored = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(stored["render_sha256"], report["render_sha256"])
        self.assertEqual(stored["project_tree_sha256"], report["project_tree_sha256"])
        self.assertTrue(stored["render_verified"])
        self.assertTrue(stored["source_product"]["verified"])
        self.assertFalse(stored["publication_approved"])
        with self.assertRaises(FileExistsError):
            with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass):
                self._run(output_report=self.output)

    def _enable_transition_manifest(self):
        self.editor_manifest["transitions"] = [{
            "from_shot_id": "shot-001",
            "to_shot_id": "shot-002",
            "type": "crossfade",
            "implementation": "gsap_opacity",
            "start_seconds": 2.0,
            "duration_seconds": 0.5,
            "overlap_seconds": 0.5,
        }]
        self.editor_manifest["transition_visuals_applied"] = True
        self.editor_manifest["transition_visuals_status"] = "gsap_timeline_generated_pending_studio_render"
        self.manifest.write_text(json.dumps(self.editor_manifest), encoding="utf-8")
        return hashlib.sha256(self.manifest.read_bytes()).hexdigest()

    def _write_transition_evidence(self, path, *, project_sha=None, render_sha=None):
        evidence = {
            "schema": "muse-openmotion-crossfade-pixel-evidence@1",
            "studio_project_id": "studio-project-test-001",
            "render_job_id": "studio-render-test-001",
            "project_manifest_sha256": project_sha or hashlib.sha256(self.manifest.read_bytes()).hexdigest(),
            "render_sha256": render_sha or hashlib.sha256(self.render.read_bytes()).hexdigest(),
            "transitions": [{
                "type": "crossfade",
                "implementation": "gsap_opacity",
                "start_seconds": 2.0,
                "duration_seconds": 0.5,
                "overlap_seconds": 0.5,
                "mae_output_to_source1": 10.0,
                "mae_output_to_source2": 12.0,
                "mae_output_to_50_50_midpoint": 2.0,
                "mae_after_to_source2_expected": 1.0,
                "pixel_test_passed": True,
            }],
        }
        path.write_text(json.dumps(evidence), encoding="utf-8")
        return evidence

    def test_transition_evidence_is_bound_to_render_and_project_hashes(self):
        self._enable_transition_manifest()
        evidence_path = self.root / "transition-evidence.json"
        self._write_transition_evidence(evidence_path)
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass):
            report = self._run(transition_evidence_path=evidence_path)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["render_verified"])
        self.assertTrue(report["transition_visuals_verified"])
        self.assertEqual(report["transition_visuals_status"], "studio_render_verified")
        self.assertEqual(
            report["transition_visuals_evidence"]["sha256"],
            hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        )
        self.assertFalse(report["publication_approved"])

    def test_declared_transition_without_render_evidence_is_not_verified(self):
        self._enable_transition_manifest()
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass):
            report = self._run()
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertFalse(report["transition_visuals_verified"])
        self.assertIn("transition_visual_evidence_missing", report["failure_codes"])

    def test_transition_evidence_hash_mismatch_fails_closed(self):
        self._enable_transition_manifest()
        evidence_path = self.root / "transition-evidence-mismatch.json"
        self._write_transition_evidence(evidence_path, render_sha="0" * 64)
        with patch("muse.openmotion_render_qa.inspect_video_file", side_effect=self._inspect_pass):
            report = self._run(transition_evidence_path=evidence_path)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["render_verified"])
        self.assertFalse(report["transition_visuals_verified"])
        self.assertIn("transition_visual_evidence_invalid", report["failure_codes"])

    def test_real_ffmpeg_generated_mp4_is_probed_and_fully_decoded(self):
        inventory = discover_media_tools()
        tools = {item.tool_id: item.executable for item in inventory.tools}
        ffmpeg, ffprobe = tools.get("ffmpeg"), tools.get("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("real FFmpeg/FFprobe executables are not available through Muse media discovery")
        real_render = self.root / "real-colour-test.mp4"
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=640x360:r=24:d=0.5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.5",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(real_render),
        ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True)
        report = self._run(rendered_mp4=real_render, ffprobe_path=ffprobe, ffmpeg_path=ffmpeg)
        self.assertEqual(report["technical_qa"]["status"], "passed")
        self.assertTrue(report["technical_qa"]["checks"]["full_decode"]["passed"])
        self.assertTrue(report["render_verified"])
        self.assertEqual(report["render_sha256"], hashlib.sha256(real_render.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
