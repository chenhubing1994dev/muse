"""Production integration tests for Commander unification and Rust Skill Core wiring."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from muse.commander_api import handle_commander
from muse.commander_planner import schedule_next_batch_with_rust, validate_skill_plan_with_rust
from muse.muse_commander import MuseCommander
from muse.one_click_video import build_srt_with_rust, compute_storyboard_timing_with_rust
from muse.rust_skill_bridge import resolve_rust_skill_cli
from muse.task_queue import TaskQueue
from muse.unified_runtime import main as unified_runtime_main


class WanxiangProductionIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_commander_api_exposes_rust_skill_core_health(self) -> None:
        code, body = handle_commander("GET", "/api/v1/commander/status", b"", self.ws)
        self.assertEqual(code, 200)
        self.assertIn("rust_skill_core", body["status"])
        self.assertIn("unified_queue", body["status"])

        code2, body2 = handle_commander("GET", "/api/v1/commander/rust-skills", b"", self.ws)
        self.assertEqual(code2, 200)
        self.assertIn("rust_skill_core", body2)
        if resolve_rust_skill_cli() is not None:
            self.assertTrue(body2["rust_skill_core"]["available"])
            self.assertEqual(body2["rust_skill_core"]["backend"], "rust_muse_skill_core")

    def test_commander_planner_rust_validation_and_fallback_parity(self) -> None:
        valid_plan = {
            "plan_id": "plan-parity-1",
            "steps": [
                {"key": "timing", "skill": "skill.storyboard.timing", "depends_on": []},
                {"key": "subs", "skill": "skill.subtitle.timeline", "depends_on": ["timing"]},
            ],
        }
        cycle_plan = {
            "plan_id": "plan-cycle-1",
            "steps": [
                {"key": "a", "skill": "skill.storyboard.timing", "depends_on": ["b"]},
                {"key": "b", "skill": "skill.subtitle.timeline", "depends_on": ["a"]},
            ],
        }

        with mock.patch("muse.rust_skill_bridge.resolve_rust_skill_cli", return_value=None):
            fb_valid = validate_skill_plan_with_rust(valid_plan)
            self.assertTrue(fb_valid["ok"])
            self.assertEqual(fb_valid["backend"], "python_fallback")
            self.assertEqual(fb_valid["waves"], [["timing"], ["subs"]])

            fb_cycle = validate_skill_plan_with_rust(cycle_plan)
            self.assertFalse(fb_cycle["ok"])
            self.assertEqual(fb_cycle["backend"], "python_fallback")

        if resolve_rust_skill_cli() is not None:
            rust_valid = validate_skill_plan_with_rust(valid_plan)
            self.assertTrue(rust_valid["ok"])
            self.assertEqual(rust_valid["backend"], "rust_muse_skill_core")
            self.assertEqual(rust_valid["waves"], fb_valid["waves"])

            rust_cycle = validate_skill_plan_with_rust(cycle_plan)
            self.assertFalse(rust_cycle["ok"])
            self.assertEqual(rust_cycle["backend"], "rust_muse_skill_core")

        ready = [
            {"key": "timing", "skill": "skill.storyboard.timing", "depends_on": []},
            {"key": "subs", "skill": "skill.subtitle.timeline", "depends_on": []},
        ]
        with mock.patch("muse.rust_skill_bridge.resolve_rust_skill_cli", return_value=None):
            fb_batch = schedule_next_batch_with_rust(ready, cpu_slots_free=1)
            self.assertEqual(fb_batch["backend"], "python_fallback")
            self.assertEqual(len(fb_batch["selected"]), 1)

        if resolve_rust_skill_cli() is not None:
            rust_batch = schedule_next_batch_with_rust(ready, cpu_slots_free=2)
            self.assertEqual(rust_batch["backend"], "rust_muse_skill_core")
            self.assertEqual(len(rust_batch["selected"]), 2)

    def test_video_timing_and_subtitle_skills_rust_and_fallback_parity(self) -> None:
        segments = [
            {"scene_id": "s1", "text": "第一句粵語測試", "start_seconds": 0.0, "end_seconds": 2.5, "duration_seconds": 2.5},
            {"scene_id": "s2", "text": "第二句粵語測試", "start_seconds": 2.5, "end_seconds": 5.0, "duration_seconds": 2.5},
        ]
        with mock.patch("muse.rust_skill_bridge.resolve_rust_skill_cli", return_value=None):
            fb_timing = compute_storyboard_timing_with_rust(segments, fps=24)
            self.assertEqual(fb_timing["backend"], "python_fallback")
            self.assertEqual(fb_timing["total_frames"], 120)

            fb_srt, fb_meta = build_srt_with_rust(segments)
            self.assertEqual(fb_meta["backend"], "python_fallback")
            self.assertIn("第一句粵語測試", fb_srt)

        if resolve_rust_skill_cli() is not None:
            rust_timing = compute_storyboard_timing_with_rust(segments, fps=24)
            self.assertEqual(rust_timing["backend"], "rust_muse_skill_core")
            self.assertEqual(rust_timing["total_duration_ms"], fb_timing["total_duration_ms"])
            self.assertEqual(rust_timing["total_frames"], fb_timing["total_frames"])

            rust_srt, rust_meta = build_srt_with_rust(segments)
            self.assertEqual(rust_meta["backend"], "rust_muse_skill_core")
            self.assertIn("00:00:00,000 --> 00:00:02,500", rust_srt)
            self.assertIn("00:00:02,500 --> 00:00:05,000", rust_srt)
            self.assertIn("第一句粵語測試", rust_srt)
            self.assertIn("第二句粵語測試", rust_srt)

    def test_unified_runtime_cli_commander_once_enforces_commander_kill_switch(self) -> None:
        db_path = self.ws / "data" / "tasks" / "muse.sqlite3"
        cmd_root = self.ws / "data" / "commander"
        with TaskQueue(db_path) as queue:
            tid = queue.enqueue("CLI kill gate test", {"kind": "generic"}, require_approval=True)["id"]
        with MuseCommander(cmd_root) as commander:
            commander.kill(actor="user:owner", reason="verify cli gate")

        captured: list[str] = []
        with mock.patch("builtins.print", side_effect=lambda s: captured.append(str(s))):
            rc = unified_runtime_main([
                "--database", str(db_path),
                "--workspace", str(self.ws),
                "commander-once",
                "--task-id", tid,
                "--approve",
            ])
        self.assertEqual(rc, 0)
        payload = json.loads("\n".join(captured))
        self.assertEqual(payload["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
