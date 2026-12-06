"""Tests for Python <-> Rust `muse-skill-core` bridge (P1-1)."""
from __future__ import annotations

import unittest

from muse.rust_skill_bridge import (
    resolve_rust_skill_cli,
    rust_classify_video_qa,
    rust_health_report,
    rust_next_batch,
    rust_run_skill,
    rust_validate_plan,
)


class RustSkillBridgeTests(unittest.TestCase):
    def test_missing_binary_fails_closed_honestly(self) -> None:
        res = rust_health_report(cli_path="Z:/nonexistent/muse_skill_cli.exe")
        if resolve_rust_skill_cli() is None:
            self.assertFalse(res["ok"])
            self.assertEqual(res["backend"], "unavailable")

    def test_live_rust_cli_health_planner_scheduler_and_skills(self) -> None:
        binary = resolve_rust_skill_cli()
        if binary is None:
            self.skipTest("muse_skill_cli binary not built yet")

        health = rust_health_report(cli_path=binary)
        self.assertTrue(health["available"])
        skill_ids = {entry["id"] for entry in health["entries"]}
        self.assertIn("skill.subtitle.timeline", skill_ids)
        self.assertIn("skill.storyboard.timing", skill_ids)
        self.assertIn("skill.video.qa_classify", skill_ids)

        # Valid DAG -> deterministic waves
        plan_ok = rust_validate_plan(
            {
                "plan_id": "p-bridge-1",
                "steps": [
                    {"key": "timing", "skill": "skill.storyboard.timing", "depends_on": ["subs"]},
                    {"key": "subs", "skill": "skill.subtitle.timeline", "depends_on": []},
                ],
            },
            cli_path=binary,
        )
        self.assertTrue(plan_ok["ok"])
        self.assertEqual(plan_ok["waves"], [["subs"], ["timing"]])

        # Cyclic DAG -> rejected
        plan_cycle = rust_validate_plan(
            {
                "plan_id": "p-cycle",
                "steps": [
                    {"key": "a", "skill": "skill.subtitle.timeline", "depends_on": ["b"]},
                    {"key": "b", "skill": "skill.storyboard.timing", "depends_on": ["a"]},
                ],
            },
            cli_path=binary,
        )
        self.assertFalse(plan_cycle["ok"])
        self.assertIn("cycle", plan_cycle["error"].lower())

        # Scheduler respects cpu_slots_free and hard_cap
        batch = rust_next_batch(
            [
                {"key": "b", "skill": "skill.storyboard.timing", "depends_on": []},
                {"key": "a", "skill": "skill.subtitle.timeline", "depends_on": []},
            ],
            cpu_slots_free=4,
            gpu_state="unknown",
            hard_cap=1,
            cli_path=binary,
        )
        self.assertTrue(batch["ok"])
        self.assertEqual(batch["selected"], ["a"])

        # Execute SubtitleTimelineSkill & StoryboardTimingSkill through Rust
        sub_res = rust_run_skill(
            "skill.subtitle.timeline",
            {
                "words": [
                    {"text": "本地", "start_ms": 0, "end_ms": 400},
                    {"text": "自治", "start_ms": 400, "end_ms": 900},
                ],
                "max_chars": 12,
                "max_duration_ms": 3000,
            },
            cli_path=binary,
        )
        self.assertTrue(sub_res["ok"])
        self.assertEqual(sub_res["output"]["entries"][0]["text"], "本地自治")

        sb_res = rust_run_skill(
            "skill.storyboard.timing",
            {
                "scenes": [
                    {"scene_id": "s1", "audio_duration_ms": 1500},
                    {"scene_id": "s2", "audio_duration_ms": 2000},
                ],
                "fps": 24,
            },
            cli_path=binary,
        )
        self.assertTrue(sb_res["ok"])
        self.assertEqual(sb_res["output"]["total_frames"], 84)

        qa_res = rust_classify_video_qa(
            {
                "passed": False,
                "integrated_lufs": -9.5,
                "true_peak_dbfs": -0.2,
                "affected_scene_ids": ["scene_02"],
            },
            cli_path=binary,
        )
        self.assertTrue(qa_res["ok"])
        self.assertEqual(qa_res["output"]["failure_stage"], "audio_loudness")
        self.assertTrue(qa_res["output"]["rework_required"])
        self.assertEqual(qa_res["output"]["recommended_handler"], "video_p0.compose_video")
        self.assertEqual(qa_res["output"]["affected_scene_ids"], ["scene_02"])


if __name__ == "__main__":
    unittest.main()
