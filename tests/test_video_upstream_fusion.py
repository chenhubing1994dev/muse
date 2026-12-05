from __future__ import annotations

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO

from muse.video_upstream_fusion import (
    UPSTREAM_CATALOG,
    build_video_upstream_fusion_plan,
    get_video_upstream,
    list_video_upstreams,
    main,
)


class VideoUpstreamFusionTests(unittest.TestCase):
    def test_catalog_has_eight_pinned_and_attributed_sources(self):
        items = list_video_upstreams()
        self.assertEqual(len(items), 8)
        self.assertEqual(len({item["upstream_id"] for item in items}), 8)
        self.assertTrue(all(len(item["reviewed_commit"]) == 40 for item in items))
        self.assertTrue(all(item["repository_url"].startswith("https://github.com/") for item in items))
        self.assertTrue(all(item["execution"] == "not_started" for item in items))
        self.assertEqual(len(UPSTREAM_CATALOG), 8)

    def test_existing_ffmpeg_skill_is_marked_as_already_adapted(self):
        item = get_video_upstream("ffmpeg-skill")
        self.assertEqual(item["integration_status"], "adapted_in_muse")
        self.assertEqual(item["muse_adapter"], "muse.ffmpeg_skill")
        self.assertEqual(item["license"], "MIT")

    def test_noncommercial_explainer_is_blocked_for_commercial_plans(self):
        item = get_video_upstream("anything2explainer")
        self.assertFalse(item["commercial_use_allowed_without_permission"])
        plan = build_video_upstream_fusion_plan("animated_explainer", commercial=True)
        row = next(value for value in plan["sources"] if value["upstream_id"] == "anything2explainer")
        self.assertEqual(row["decision"], "blocked_license")
        self.assertFalse(plan["execution_eligible"])
        self.assertEqual(plan["execution"], "not_started")

    def test_agpl_projects_are_external_only_not_vendored(self):
        for upstream_id in ("openmontage", "openchatcut"):
            item = get_video_upstream(upstream_id)
            self.assertEqual(item["license"], "AGPL-3.0")
            self.assertEqual(item["integration_mode"], "external_process_only")
            self.assertFalse(item["vendoring_allowed_by_default"])

    def test_profile_mapping_selects_relevant_sources_without_granting_execution(self):
        plan = build_video_upstream_fusion_plan("talking_head", commercial=True)
        selected = {item["upstream_id"] for item in plan["sources"] if item["selected"]}
        self.assertIn("chengfeng-videocut", selected)
        self.assertIn("herk-edit-kit", selected)
        self.assertIn("ffmpeg-skill", selected)
        self.assertFalse(plan["execution_eligible"])
        self.assertEqual(plan["commander_is_scheduler"], True)

    def test_unknown_profile_and_unknown_source_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "unknown video pipeline"):
            build_video_upstream_fusion_plan("not-a-real-pipeline")
        with self.assertRaisesRegex(ValueError, "unknown video upstream"):
            get_video_upstream("not-a-real-source")

    def test_catalog_cli_emits_json_and_never_executes(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["catalog"]), 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "catalog_ready")
        self.assertEqual(payload["source_count"], 8)
        self.assertEqual(payload["execution"], "not_started")

    def test_plan_cli_is_preview_only(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["plan", "--pipeline", "cinematic_trailer", "--commercial"]), 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "preview_only")
        self.assertEqual(payload["execution"], "not_started")
        self.assertFalse(payload["execution_eligible"])


if __name__ == "__main__":
    unittest.main()
