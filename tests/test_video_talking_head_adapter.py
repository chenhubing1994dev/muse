import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from muse.task_queue import TaskQueue
from muse.video_adapters.rendering import VideoRenderError
from muse.task_queue import TaskQueue
from muse.video_adapters.chengfeng_videocut import (
    ChengfengVideoCutAdapter,
    VideoAdapterError,
    decide_talking_head_job,
    prepare_talking_head_job,
    render_approved_talking_head_job,
)


class TalkingHeadAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = shutil.which("ffmpeg")
        cls.ffprobe = shutil.which("ffprobe")
        if not cls.ffmpeg or not cls.ffprobe:
            raise unittest.SkipTest("local FFmpeg and ffprobe are required")
        filters = subprocess.run(
            [cls.ffmpeg, "-filters"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if " subtitles " not in (filters.stdout or ""):
            raise unittest.SkipTest("FFmpeg was built without the subtitles/libass filter")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "data").mkdir()
        self.database = self.root / "data" / "tasks.sqlite3"
        self.source = self.root / "generated-input.mp4"
        subprocess.run([
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:r=25:d=3",
            "-f", "lavfi", "-i",
            r"aevalsrc=0.2*sin(2*PI*440*t)*(lt(t\,1)+gt(t\,1.8)):s=48000:d=3",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.source),
        ], check=True, capture_output=True)
        self.adapter = ChengfengVideoCutAdapter(
            self.root, ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
        )
        self.available_patch = patch.object(self.adapter, "detect_available", return_value={
            "missing_required": [], "status": "available",
            "components": {"chengfeng_upstream_process": {"available": False}},
        })
        self.asr_patch = patch.object(self.adapter, "_transcribe_audio", return_value={
            "engine": "test-local-asr", "model_repo": "test-fixture", "model_revision": "fixture",
            "transcript": "你好世界", "audio_sha256": "0" * 64,
            "segments": [
                {"start": 0.15, "end": 0.75, "text": "你好"},
                {"start": 1.95, "end": 2.65, "text": "世界"},
            ],
        })
        self.available_patch.start()
        self.asr_patch.start()

    def tearDown(self):
        self.available_patch.stop()
        self.asr_patch.stop()
        self.temporary.cleanup()

    def prepare(self):
        return prepare_talking_head_job(self.root, self.database, self.source, adapter=self.adapter)

    def test_generated_video_review_approval_render_and_product_download(self):
        prepared = self.prepare()
        self.assertEqual(prepared["status"], "waiting_approval")
        self.assertTrue(any(x["reason"] == "long_pause" for x in prepared["cut_suggestions"]))
        task_id = prepared["task"]["id"]
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "waiting_approval")
        decide_talking_head_job(self.database, task_id, decision="approved", actor="user:test-reviewer")
        rendered = render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)
        self.assertEqual(rendered["status"], "completed")
        from muse.status_api import _verified_product_files, build_products
        product_dir, manifest, files = _verified_product_files(
            self.root / "data" / "products",
            rendered["product"]["initiative_id"], rendered["product"]["version_id"],
        )
        self.assertEqual(manifest["product_kind"], "video_talking_head")
        self.assertIsNone(files["video.mp4"][1])
        qa = json.loads((product_dir / "qa-report.json").read_text(encoding="utf-8"))
        self.assertEqual(qa["full_decode"], "passed")
        self.assertLessEqual(qa["audio_video_duration_delta_seconds"], 0.25)
        self.assertEqual(qa["subtitle_out_of_bounds_count"], 0)
        self.assertGreater(qa["subtitle_cue_count"], 0)
        print("VIDEO_QA_METRICS=" + json.dumps({
            "input_duration_seconds": qa["ffprobe"]["input_duration_seconds"],
            "output_duration_seconds": qa["ffprobe"]["output_duration_seconds"],
            "audio_video_duration_delta_seconds": qa["audio_video_duration_delta_seconds"],
            "subtitle_cue_count": qa["subtitle_cue_count"],
            "subtitle_out_of_bounds_count": qa["subtitle_out_of_bounds_count"],
            "full_decode": qa["full_decode"],
        }))
        self.assertTrue(any(x["kind"] == "video_talking_head" for x in build_products(
            self.root / "data" / "products",
        )))

    def test_rejection_never_renders(self):
        prepared = self.prepare()
        task_id = prepared["task"]["id"]
        decide_talking_head_job(self.database, task_id, decision="rejected",
                                actor="user:test-reviewer", reason="transcript needs correction")
        with self.assertRaises(PermissionError):
            render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)

    def test_interrupted_after_mp4_render_recovers_idempotently(self):
        prepared = self.prepare()
        task_id = prepared["task"]["id"]
        review_path = Path(prepared["review_path"])
        plan = json.loads(review_path.read_text(encoding="utf-8"))
        plan["human_approved"] = True
        plan["review_status"] = "approved"
        review_path.write_text(json.dumps(plan), encoding="utf-8")
        output = Path(plan["source_path"]).parent / "rendered.mp4"
        self.adapter.execute(plan, output_video=str(output), approval={"decision": "approved"})
        decide_talking_head_job(self.database, task_id, decision="approved", actor="user:test-reviewer")
        recovered = render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)
        self.assertEqual(recovered["status"], "completed")

    def test_dashboard_approval_is_bound_to_the_review_package_hash(self):
        prepared = self.prepare()
        task_id = prepared["task"]["id"]
        with TaskQueue(self.database) as queue:
            queue.approve(task_id, approved_by="local-dashboard-user")
        review_path = Path(prepared["review_path"])
        review = json.loads(review_path.read_text(encoding="utf-8"))
        review["cut_suggestions"][0]["selected"] = not review["cut_suggestions"][0]["selected"]
        review_path.write_text(json.dumps(review), encoding="utf-8")
        with self.assertRaisesRegex(PermissionError, "changed after human approval"):
            render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)
        with TaskQueue(self.database) as queue:
            self.assertEqual(queue.get(task_id)["status"], "queued")

    def test_expired_worker_lease_recovers_through_task_queue(self):
        prepared = self.prepare()
        task_id = prepared["task"]["id"]
        decide_talking_head_job(self.database, task_id, decision="approved", actor="user:test-reviewer")
        with TaskQueue(self.database) as queue:
            first_claim = queue.claim_next(worker_id=ChengfengVideoCutAdapter.WORKER_ID, task_id=task_id)
            self.assertEqual(first_claim["status"], "running")
            queue._connection.execute(
                "UPDATE tasks SET lease_expires_at=? WHERE id=?",
                ("2000-01-01T00:00:00+00:00", task_id),
            )
            queue._connection.commit()
            self.assertEqual(queue.recover_expired(), 1)
            self.assertEqual(queue.get(task_id)["status"], "queued")
        recovered = render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)
        self.assertEqual(recovered["status"], "completed")

    def test_render_rejects_symlinked_products_parent_before_claiming_task(self):
        prepared = self.prepare()
        task_id = prepared["task"]["id"]
        decide_talking_head_job(self.database, task_id, decision="approved", actor="user:symlink-test")
        products = self.root / "data" / "products"
        outside = self.root.parent / (self.root.name + "-outside-talking-head-products")
        outside.mkdir()
        products.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaises(VideoRenderError):
                render_approved_talking_head_job(self.root, self.database, task_id, adapter=self.adapter)
            self.assertEqual(list(outside.iterdir()), [])
            self.assertFalse((Path(prepared["task"]["payload"]["job_dir"]) / "rendered.mp4").exists())
            with TaskQueue(self.database) as queue:
                self.assertEqual(queue.get(task_id)["status"], "queued")
        finally:
            products.unlink(missing_ok=True)
            shutil.rmtree(outside, ignore_errors=True)

    def test_damaged_input_is_rejected_before_asr(self):
        damaged = self.root / "damaged.mp4"
        damaged.write_bytes(b"not an mp4")
        with self.assertRaises(VideoAdapterError):
            self.adapter.plan(str(damaged), job_dir=str(self.root / "bad-job"))

    def test_missing_ffmpeg_is_reported_as_degraded(self):
        with patch("muse.video_adapters.chengfeng_videocut.shutil.which", return_value=None):
            unavailable = ChengfengVideoCutAdapter(self.root)
        report = unavailable.detect_available()
        self.assertEqual(report["status"], "degraded")
        self.assertIn("ffmpeg", report["missing_required"])


if __name__ == "__main__":
    unittest.main()
