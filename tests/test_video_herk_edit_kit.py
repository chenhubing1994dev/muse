from __future__ import annotations

import json
import io
from contextlib import redirect_stdout
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from muse.task_queue import TaskQueue
from muse.video_adapters.herk_edit_kit import (
    HerkEditKitAdapter,
    HerkEditKitError,
    _task_approval,
    decide_herk_edit_job,
    main,
    prepare_herk_edit_job,
    render_approved_herk_job,
)
from muse.video_adapters.rendering import (
    VideoRenderError,
    keep_intervals,
    verify_product_package,
)
from muse.video_adapters.herk_edit_kit import sha256_file


class HerkEditKitAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = shutil.which("ffmpeg")
        cls.ffprobe = shutil.which("ffprobe")
        if not cls.ffmpeg or not cls.ffprobe:
            raise unittest.SkipTest("local ffmpeg/ffprobe are required for lavfi integration tests")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="muse-herk-adapter-test-")
        self.root = Path(self.temporary.name)
        (self.root / "data").mkdir()
        self.source = self.root / "source.mp4"
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=320x240:r=25:d=4",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4",
            "-af", "volume=0:enable='between(t,1,1.8)'",
            "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", str(self.source),
        ]
        completed = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr[-1000:])
        self.assertGreater(self.source.stat().st_size, 1024)
        self.database = self.root / "data" / "task-queue.sqlite3"
        self.adapter = HerkEditKitAdapter(
            self.root, asr_transcriber=self._fixture_transcriber,
        )

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def _fixture_segments():
        words = [
            {"start": 0.20, "end": 0.40, "text": "我講錯"},
            {"start": 0.55, "end": 0.75, "text": "我哋"},
            {"start": 0.75, "end": 0.95, "text": "今日"},
            {"start": 1.85, "end": 2.05, "text": "我哋"},
            {"start": 2.05, "end": 2.25, "text": "今日"},
            {"start": 2.35, "end": 2.50, "text": "呃"},
            {"start": 2.60, "end": 2.85, "text": "數據"},
            {"start": 2.90, "end": 3.20, "text": "展示"},
            {"start": 3.30, "end": 3.55, "text": "流程"},
        ]
        return [{
            "start": 0.20, "end": 3.55,
            "text": "我講錯我哋今日我哋今日呃數據展示流程",
            "words": words,
        }]

    def _fixture_transcriber(self, audio_path: Path, language: str) -> dict:
        self.assertTrue(Path(audio_path).is_file())
        self.assertEqual(language, "cantonese")
        return {
            "engine": "human-labelled-word-timestamp-fixture",
            "model_repo": "fixture-only",
            "model_revision": "fixture-v1",
            "transcript": "我講錯我哋今日我哋今日呃數據展示流程",
            "segments": self._fixture_segments(),
        }

    def _prepare(self, database: Path | None = None) -> dict:
        return prepare_herk_edit_job(
            self.root, database or self.database, self.source, adapter=self.adapter,
        )

    @staticmethod
    def _find(plan: dict, kind: str) -> dict:
        matches = [item for item in plan["suggestions"] if item["type"] == kind]
        if not matches:
            raise AssertionError(f"missing {kind} suggestion: {plan['suggestions']}")
        return matches[0]

    def test_plan_metrics_and_non_destructive_review_package(self):
        before = sha256_file(self.source)
        plan = self.adapter.plan(
            str(self.source), job_dir=str(self.root / "review-only"),
            language="cantonese",
        )
        after = sha256_file(self.source)
        self.assertEqual(before, after)
        self.assertIn("上游未安装", plan["upstream_notice"])
        self.assertTrue((self.root / "review-only" / "review.json").is_file())
        self.assertFalse((self.root / "review-only" / "rendered.mp4").exists())
        self.assertEqual(
            {item["type"] for item in plan["suggestions"]},
            {"pause", "repeat", "mistake", "filler"},
        )
        self.assertTrue(all(item["default_action"] == "suggest_cut" for item in plan["suggestions"]))
        self.assertTrue(all(item["approved"] is False for item in plan["suggestions"]))
        self.assertTrue(plan["b_roll_suggestions"])
        self.assertTrue(plan["subtitle_adjustments"])

        truth = {"pause": 1, "repeat": 1, "mistake": 1, "filler": 1}
        metrics = {}
        for kind, expected in truth.items():
            predicted = sum(item["type"] == kind for item in plan["suggestions"])
            true_positive = min(expected, predicted)
            precision = true_positive / predicted if predicted else 0.0
            recall = true_positive / expected
            metrics[kind] = {"precision": precision, "recall": recall, "predicted": predicted}
            self.assertEqual(precision, 1.0, metrics)
            self.assertEqual(recall, 1.0, metrics)

        pause = self._find(plan, "pause")
        self.assertLessEqual(abs(pause["start"] - 1.0) * 1000, 100)
        self.assertLessEqual(abs(pause["end"] - 1.8) * 1000, 100)
        words = [word for segment in plan["segments"] for word in segment["words"]]
        self.assertFalse(any(word["start"] < pause["end"] and word["end"] > pause["start"] for word in words))
        metrics["pause_boundary_error_ms"] = max(
            abs(pause["start"] - 1.0) * 1000,
            abs(pause["end"] - 1.8) * 1000,
        )
        print("HERK_DETECTION_METRICS=" + json.dumps(metrics, ensure_ascii=False, sort_keys=True))

    def test_render_rejects_symlinked_products_parent_before_claiming_task(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        decide_herk_edit_job(
            self.database, task_id, decision="approved", actor="user:symlink-test",
            approved_decision_ids=[],
        )
        products = self.root / "data" / "products"
        outside = self.root.parent / (self.root.name + "-outside-herk-products")
        outside.mkdir()
        products.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaises(VideoRenderError):
                render_approved_herk_job(self.root, self.database, task_id, adapter=self.adapter)
            self.assertEqual(list(outside.iterdir()), [])
            self.assertFalse((Path(prepared["task"]["payload"]["job_dir"]) / "rendered.mp4").exists())
            with TaskQueue(self.database) as queue:
                self.assertEqual(queue.get(task_id)["status"], "queued")
        finally:
            products.unlink(missing_ok=True)
            shutil.rmtree(outside, ignore_errors=True)

    def test_rejected_task_never_renders(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        decide_herk_edit_job(
            self.database, task_id, decision="rejected",
            actor="user:test-reviewer", reason="reject test",
        )
        with self.assertRaises(PermissionError):
            render_approved_herk_job(self.root, self.database, task_id, adapter=self.adapter)
        self.assertFalse((Path(prepared["task"]["payload"]["job_dir"]) / "rendered.mp4").exists())
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "cancelled")

    def test_partial_approval_render_qa_and_product_zip(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))
        pause = self._find(plan, "pause")
        decision = decide_herk_edit_job(
            self.database, task_id, decision="approved",
            actor="user:test-reviewer", approved_decision_ids=[pause["id"]],
        )
        self.assertEqual(decision["approved_decision_ids"], [pause["id"]])
        completed = render_approved_herk_job(
            self.root, self.database, task_id, adapter=self.adapter,
        )
        self.assertEqual(completed["status"], "completed")
        state = json.loads((Path(prepared["task"]["payload"]["job_dir"]) / "render-intent.json").read_text(encoding="utf-8"))
        self.assertEqual(state["approved_decision_ids"], [pause["id"]])
        self.assertEqual(state["cut_intervals"], [[pause["start"], pause["end"]]])
        self.assertEqual(completed["status"], "completed")
        qa = completed["product"]["video_metadata"]
        qa_report = json.loads((Path(prepared["task"]["payload"]["job_dir"]) / "qa-report.json").read_text(encoding="utf-8"))
        frame_tolerance = 1.0 / qa_report["ffprobe"]["frame_rate"]
        self.assertAlmostEqual(qa_report["duration_tolerance_seconds"], frame_tolerance, places=6)
        self.assertLessEqual(qa_report["duration_error_seconds"], frame_tolerance)
        self.assertAlmostEqual(qa_report["audio_video_tolerance_seconds"], frame_tolerance, places=6)
        self.assertLessEqual(qa_report["audio_video_duration_delta_seconds"], frame_tolerance)
        self.assertTrue(qa_report["subtitle_file_verified"])
        self.assertEqual(qa_report["full_decode"], "passed")
        self.assertTrue(qa_report["ffprobe"]["video_codec"])
        self.assertTrue(qa_report["ffprobe"]["audio_codec"])

        version_id = completed["product"]["version_id"]
        product_dir = self.root / "data" / "products" / completed["product"]["initiative_id"] / version_id
        manifest, files = verify_product_package(product_dir)
        from muse.status_api import _verified_product_files, build_products
        api_dir, api_manifest, api_files = _verified_product_files(
            self.root / "data" / "products",
            completed["product"]["initiative_id"], version_id,
        )
        self.assertEqual(api_dir.resolve(), product_dir.resolve())
        self.assertEqual(api_manifest["product_kind"], "video_talking_head")
        self.assertIsNone(api_files["video.mp4"][1])
        self.assertTrue(any(item["kind"] == "video_talking_head" for item in build_products(
            self.root / "data" / "products",
        )))

        self.assertEqual(manifest["product_kind"], "video_talking_head")
        self.assertEqual(files["product.zip"], manifest["files"]["product.zip"])
        with zipfile.ZipFile(product_dir / "product.zip") as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()), set(manifest["files"]) - {"product.zip"})
        self.assertEqual(len(completed["product"]["files"]), len(files))
        self.assertEqual(qa_report["subtitle_cue_count"], 2)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main([
                "--workspace", str(self.root), "--database", str(self.database),
                "verify", "--task-id", task_id,
            ]), 0)

        print("HERK_RENDER_QA=" + json.dumps({
            "duration_error_seconds": qa_report["duration_error_seconds"],
            "duration_tolerance_seconds": qa_report["duration_tolerance_seconds"],
            "audio_video_duration_delta_seconds": qa_report["audio_video_duration_delta_seconds"],
            "subtitle_cue_count": qa_report["subtitle_cue_count"],
            "subtitle_out_of_bounds_count": qa_report["subtitle_out_of_bounds_count"],
            "full_decode": qa_report["full_decode"],
            "product_zip_sha256": files["product.zip"],
            "zip_crc": "passed",
        }, ensure_ascii=False, sort_keys=True))

    def test_dashboard_generic_approval_uses_original_package_hash_and_no_unapproved_cuts(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        with TaskQueue(self.database) as queue:
            approved = queue.approve(task_id, approved_by="user:dashboard-reviewer")
            self.assertEqual(approved["status"], "queued")
        completed = render_approved_herk_job(
            self.root, self.database, task_id, adapter=self.adapter,
        )
        self.assertEqual(completed["status"], "completed")
        state = json.loads((Path(prepared["task"]["payload"]["job_dir"]) / "render-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["approved_decision_ids"], [])
        self.assertEqual(state["cut_intervals"], [])
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "succeeded")

    def test_review_sha_tampering_after_approval_fails_closed(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))
        pause = self._find(plan, "pause")
        decide_herk_edit_job(
            self.database, task_id, decision="approved",
            actor="user:test-reviewer", approved_decision_ids=[pause["id"]],
        )
        path = Path(prepared["review_path"])
        package = json.loads(path.read_text(encoding="utf-8"))
        package["transcript"] += "被篡改"
        path.write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(PermissionError):
            render_approved_herk_job(self.root, self.database, task_id, adapter=self.adapter)
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "queued")

    def test_out_of_range_approved_cut_is_rejected(self):
        database = self.root / "data" / "out-of-range.sqlite3"
        prepared = self._prepare(database)
        task_id = prepared["task"]["id"]
        path = Path(prepared["review_path"])
        package = json.loads(path.read_text(encoding="utf-8"))
        pause = self._find(package, "pause")
        pause["start"], pause["end"] = 3.90, 4.20
        path.write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")

        decide_herk_edit_job(
            database, task_id, decision="approved",
            actor="user:test-reviewer", approved_decision_ids=[pause["id"]],
        )
        with self.assertRaises(VideoRenderError):
            render_approved_herk_job(self.root, database, task_id, adapter=self.adapter)

    def test_overlapping_approved_cuts_are_rejected(self):
        database = self.root / "data" / "overlap.sqlite3"
        prepared = self._prepare(database)
        task_id = prepared["task"]["id"]
        path = Path(prepared["review_path"])
        package = json.loads(path.read_text(encoding="utf-8"))
        pause = self._find(package, "pause")
        filler = self._find(package, "filler")
        filler["start"], filler["end"] = 1.50, 1.70
        path.write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")

        decide_herk_edit_job(
            database, task_id, decision="approved",
            actor="user:test-reviewer",
            approved_decision_ids=[pause["id"], filler["id"]],
        )
        with self.assertRaises(VideoRenderError):
            render_approved_herk_job(self.root, database, task_id, adapter=self.adapter)

    def test_subtitle_sidecar_tampering_fails_word_timestamp_verification(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))
        pause = self._find(plan, "pause")
        decide_herk_edit_job(
            self.database, task_id, decision="approved",
            actor="user:test-reviewer", approved_decision_ids=[pause["id"]],
        )
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))
        render_approved_herk_job(
            self.root, self.database, task_id, adapter=self.adapter,
        )
        job_dir = Path(prepared["task"]["payload"]["job_dir"])
        subtitle = job_dir / "subtitles.srt"
        content = subtitle.read_text(encoding="utf-8-sig").replace("我講錯", "篡改", 1)
        subtitle.write_text(content, encoding="utf-8-sig")
        with self.assertRaises(HerkEditKitError):
            self.adapter.verify(str(self.source), str(job_dir / "rendered.mp4"), plan=plan)

    def test_damaged_input_is_rejected_before_asr(self):
        damaged = self.root / "damaged.mp4"
        damaged.write_bytes(b"not a valid MP4")
        with self.assertRaises(HerkEditKitError):
            self.adapter.plan(str(damaged), job_dir=str(self.root / "damaged-review"))

    def test_missing_ffmpeg_degrades_and_blocks_plan(self):
        from unittest.mock import patch
        with patch("muse.video_adapters.herk_edit_kit.shutil.which", return_value=None):
            adapter = HerkEditKitAdapter(self.root, asr_transcriber=self._fixture_transcriber)
        available = adapter.detect_available()
        self.assertEqual(available["status"], "degraded")
        self.assertIn("ffmpeg", available["missing_required"])
        with self.assertRaises(HerkEditKitError):
            adapter.plan(str(self.source), job_dir=str(self.root / "missing-ffmpeg"))

    def test_expired_lease_after_mp4_render_recovers_without_duplicate_product(self):
        prepared = self._prepare()
        task_id = prepared["task"]["id"]
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))
        pause = self._find(plan, "pause")
        decide_herk_edit_job(
            self.database, task_id, decision="approved",
            actor="user:test-reviewer", approved_decision_ids=[pause["id"]],
        )
        plan = json.loads(Path(prepared["review_path"]).read_text(encoding="utf-8"))

        job_dir = Path(prepared["task"]["payload"]["job_dir"])
        output = job_dir / "rendered.mp4"
        with TaskQueue(self.database) as queue:
            pending = queue.get(task_id)
            approval = _task_approval(queue, pending)
            claimed = queue.claim_next(worker_id=self.adapter.WORKER_ID, task_id=task_id)
            self.assertEqual(claimed["status"], "running")
            approval = _task_approval(queue, claimed)
            cuts = [(pause["start"], pause["end"])]
            keep = keep_intervals(plan["source_duration_seconds"], cuts)
            intent = {
                "review_sha256": approval["review_sha256"],
                "source_sha256": prepared["task"]["payload"]["input_sha256"],
                "approved_decision_ids": [pause["id"]],
                "cut_intervals": [[a, b] for a, b in cuts],
                "keep_intervals": [[a, b] for a, b in keep],
            }
            (job_dir / "render-intent.json").write_text(json.dumps(intent), encoding="utf-8")
            rendered = self.adapter.execute(plan, output_video=str(output), approval=approval)
            self.assertTrue(output.is_file())
            self.assertFalse((job_dir / "render-state.json").exists())
            queue._connection.execute(
                "UPDATE tasks SET lease_expires_at=? WHERE id=?",
                ("2000-01-01T00:00:00+00:00", task_id),
            )
            queue._connection.commit()
            self.assertEqual(queue.recover_expired(), 1)
            self.assertEqual(queue.get(task_id)["status"], "queued")
        recovered = render_approved_herk_job(
            self.root, self.database, task_id, adapter=self.adapter,
        )
        self.assertEqual(recovered["status"], "completed")
        self.assertTrue((job_dir / "render-state.json").is_file())
        second = render_approved_herk_job(
            self.root, self.database, task_id, adapter=self.adapter,
        )
        self.assertEqual(second["status"], "completed")
        self.assertEqual(
            second["result"]["version_id"],
            recovered["product"]["version_id"],
        )
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
