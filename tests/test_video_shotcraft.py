from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from muse.video_adapters.rendering import VideoRenderError, verify_product_package
from muse.task_queue import TaskQueue
from muse.video_adapters.shotcraft import (
    ShotRecipe,
    ShotcraftError,
    ShotcraftReviewAdapter,
    approve_shotcraft_review,
    normalize_recipe,
    prepare_shotcraft_review,
    reject_shotcraft_review,
    verify_shotcraft_review,
)


class ShotcraftReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = shutil.which("ffmpeg")
        cls.ffprobe = shutil.which("ffprobe")
        if not cls.ffmpeg or not cls.ffprobe:
            raise RuntimeError("P3 tests require the already-installed local ffmpeg and ffprobe")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "data" / "task-queue.sqlite3"
        self.source = self.root / "freeze-scene.mp4"
        self._make_freeze_source(self.source)
        self.adapter = ShotcraftReviewAdapter(
            self.root, ffmpeg=self.ffmpeg, ffprobe=self.ffprobe,
        )
        self.recipe = {
            "shot_id": "shot01",
            "camera_motion": "static",
            "subject_position": [0.5, 0.5],
            "shot_size": "MS",
            "safe_area": [0.05, 0.05, 0.95, 0.95],
            "duration_seconds": 4.0,
            "source_time_anchor_seconds": 0.0,
            "subject_bounds": [0.85, 0.2, 0.98, 0.8],
        }

    def tearDown(self):
        self.temp.cleanup()

    def _make_freeze_source(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=1",
            "-f", "lavfi", "-i", "color=c=black:size=320x240:rate=25:duration=1",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
            "-map", "[v]", "-map", "3:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "96k", str(path),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
        if result.returncode:
            raise RuntimeError(result.stderr)

    def _prepare(self, *, source: Path | None = None, recipe: dict | None = None):
        return prepare_shotcraft_review(
            self.root, self.database, source or self.source,
            recipes=[recipe or self.recipe], adapter=self.adapter,
        )

    def test_plan_detects_known_freeze_scene_brightness_and_safe_area(self):
        prepared = self._prepare()
        self.assertEqual(prepared["status"], "waiting_approval")
        shot = prepared["qa_report"]["shots"][0]
        self.assertFalse(shot["composition"]["within_safe_area"])
        self.assertIn("subject_outside_safe_area", {item["code"] for item in shot["findings"]})
        self.assertEqual(len(shot["freeze_intervals"]), 1)
        self.assertAlmostEqual(shot["freeze_intervals"][0]["start_seconds"], 1.0, delta=0.08)
        self.assertAlmostEqual(shot["freeze_intervals"][0]["end_seconds"], 2.0, delta=0.08)
        self.assertGreaterEqual(len(shot["scene_changes"]), 2)
        self.assertTrue(shot["brightness"]["out_of_range"])
        self.assertEqual(shot["brightness"]["out_of_range"][0]["yavg"], 16.0)
        self.assertEqual(len(shot["keyframes"]), 4)
        job_dir = Path(prepared["review_path"]).parent
        self.assertFalse((job_dir / "rendered.mp4").exists())
        self.assertFalse((self.root / "data" / "products").exists())
        with TaskQueue(self.database) as queue:
            task = queue.get(prepared["task"]["id"])
        self.assertEqual(task["status"], "waiting_approval")
        self.assertFalse(prepared["rendered_video_created"])

    def test_blurdetect_flags_known_box_blurred_source(self):
        blurred = self.root / "blurred.mp4"
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
            "-vf", "boxblur=10", "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", str(blurred),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        recipe = {**self.recipe, "subject_bounds": [0.3, 0.2, 0.7, 0.8]}
        prepared = self._prepare(source=blurred, recipe=recipe)
        shot = prepared["qa_report"]["shots"][0]
        self.assertIsNotNone(shot["blur"]["mean"])
        self.assertGreater(shot["blur"]["mean"], 15.0)
        self.assertIn("blur_risk", {item["code"] for item in shot["findings"]})

    def test_approval_binds_review_hash_and_records_review_only_product(self):
        prepared = self._prepare()
        result = approve_shotcraft_review(
            self.root, self.database, prepared["task"]["id"], actor="user:shotcraft-reviewer",
        )
        self.assertEqual(result["status"], "completed")
        self.assertFalse(result["rendered_video_created"])
        self.assertEqual(result["review_sha256"], prepared["review_sha256"])
        product_dir = self.root / result["product_path"]
        manifest, files = verify_product_package(product_dir)
        self.assertEqual(manifest["product_kind"], "video_shotcraft_review")
        self.assertFalse(manifest["rendered_video_created"])
        self.assertIn("product.zip", files)
        with zipfile.ZipFile(product_dir / "product.zip") as archive:
            self.assertIsNone(archive.testzip())
            self.assertNotIn("video.mp4", archive.namelist())
        with TaskQueue(self.database) as queue:
            task = queue.get(prepared["task"]["id"])
            events = queue.events(prepared["task"]["id"], limit=100)
        self.assertEqual(task["status"], "succeeded")
        approval = [
            event for event in events
            if event.get("event_type") == "human.decision"
            and event.get("payload", {}).get("decision") == "approved"
        ][-1]
        self.assertEqual(approval["payload"]["payload_hash"], prepared["review_sha256"])
        initiative_db = self.root / "data" / "initiatives" / "muse.sqlite3"
        connection = sqlite3.connect(initiative_db)
        try:
            rows = connection.execute(
                "SELECT event_type, details_json FROM initiative_events WHERE initiative_id=?",
                (prepared["initiative_id"],),
            ).fetchall()
        finally:
            connection.close()
        product_events = [json.loads(details) for kind, details in rows if kind == "product_built"]
        self.assertEqual(len(product_events), 1)
        self.assertEqual(product_events[0]["package_sha256"], result["product_zip_sha256"])
        self.assertFalse(product_events[0]["artifact_metadata"]["rendered_video_created"])

    def test_approval_rejects_symlinked_products_parent_before_writing_outside_workspace(self):
        prepared = self._prepare()
        products = self.root / "data" / "products"
        outside = self.root.parent / (self.root.name + "-outside-products")
        outside.mkdir()
        products.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaises(VideoRenderError):
                approve_shotcraft_review(
                    self.root, self.database, prepared["task"]["id"], actor="user:symlink-test",
                )
            self.assertEqual(list(outside.iterdir()), [])
            with TaskQueue(self.database) as queue:
                task = queue.get(prepared["task"]["id"])
            self.assertEqual(task["status"], "waiting_approval")
        finally:
            products.unlink(missing_ok=True)
            if outside.exists():
                shutil.rmtree(outside)

    def test_review_payload_tampering_fails_before_task_approval(self):
        prepared = self._prepare()
        path = Path(prepared["review_path"])
        review = json.loads(path.read_text(encoding="utf-8"))
        review["qa_report"]["rendered_video_created"] = True
        path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(PermissionError):
            approve_shotcraft_review(
                self.root, self.database, prepared["task"]["id"], actor="user:tamper-test",
            )
        with TaskQueue(self.database) as queue:
            task = queue.get(prepared["task"]["id"])
        self.assertEqual(task["status"], "waiting_approval")
        self.assertFalse((self.root / "data" / "products").exists())

    def test_separate_qa_report_tampering_is_rejected_before_approval(self):
        prepared = self._prepare()
        qa_path = Path(prepared["review_path"]).parent / "qa-report.json"
        report = json.loads(qa_path.read_text(encoding="utf-8"))
        report["shots"][0]["findings"].append({"code": "forged", "severity": "critical"})
        qa_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(PermissionError):
            approve_shotcraft_review(
                self.root, self.database, prepared["task"]["id"], actor="user:qa-tamper-test",
            )
        with TaskQueue(self.database) as queue:
            task = queue.get(prepared["task"]["id"])
        self.assertEqual(task["status"], "waiting_approval")
        self.assertFalse((self.root / "data" / "products").exists())

    def test_keyframe_tampering_is_rejected(self):
        prepared = self._prepare()
        review = verify_shotcraft_review(prepared["review_path"])
        frame = Path(prepared["review_path"]).parent / review["qa_report"]["shots"][0]["keyframes"][0]["path"]
        frame.write_bytes(frame.read_bytes() + b"tamper")
        with self.assertRaises(PermissionError):
            verify_shotcraft_review(prepared["review_path"])

    def test_rejection_does_not_create_product_artifact(self):
        prepared = self._prepare()
        result = reject_shotcraft_review(
            self.database, prepared["task"]["id"], actor="user:reviewer", reason="reject fixture",
        )
        self.assertEqual(result["status"], "cancelled")
        self.assertFalse((self.root / "data" / "products").exists())

    def test_duplicate_prepare_and_approval_are_idempotent(self):
        first = self._prepare()
        second = self._prepare()
        self.assertEqual(second["status"], "existing")
        self.assertEqual(second["task"]["id"], first["task"]["id"])
        one = approve_shotcraft_review(
            self.root, self.database, first["task"]["id"], actor="user:idempotent",
        )
        two = approve_shotcraft_review(
            self.root, self.database, first["task"]["id"], actor="user:idempotent",
        )
        self.assertEqual(one["product_zip_sha256"], two["product_zip_sha256"])
        self.assertEqual(one["product_path"], two["product_path"])

    def test_corrupt_input_fails_closed(self):
        corrupt = self.root / "corrupt.mp4"
        corrupt.write_text("not a media file", encoding="utf-8")
        with self.assertRaises((ShotcraftError, VideoRenderError)):
            self.adapter.plan(
                corrupt, job_dir=self.root / "data" / "corrupt-job", recipes=[self.recipe],
            )

    def test_missing_ffmpeg_blocks_plan(self):
        adapter = ShotcraftReviewAdapter(self.root, ffmpeg="", ffprobe=self.ffprobe)
        with self.assertRaises(ShotcraftError):
            adapter.plan(
                self.source, job_dir=self.root / "data" / "missing-ffmpeg", recipes=[self.recipe],
            )
    def test_render_entrypoint_is_disabled_even_after_planning(self):
        prepared = self._prepare()
        with self.assertRaises(PermissionError):
            self.adapter.execute(
                prepared["qa_report"], output_video=str(self.root / "must-not-exist.mp4"),
                approval={"decision": "approved"},
            )
        self.assertFalse((self.root / "must-not-exist.mp4").exists())

    def test_invalid_shot_recipe_is_rejected(self):
        invalid = {**self.recipe, "camera_motion": "teleport"}
        with self.assertRaises(ShotcraftError):
            normalize_recipe(invalid)


if __name__ == "__main__":
    unittest.main()
