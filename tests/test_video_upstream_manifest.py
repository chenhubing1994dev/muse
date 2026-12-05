from __future__ import annotations

import unittest

from muse.video_upstream_fusion import load_video_upstream_manifest
from muse.video_isolated_executor import IsolatedVideoCapabilityAdapter


class VideoUpstreamManifestTests(unittest.TestCase):
    def test_manifest_contains_all_eight_pinned_projects_and_required_decisions(self):
        manifest = load_video_upstream_manifest()
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(len(manifest["sources"]), 8)
        for row in manifest["sources"]:
            with self.subTest(upstream=row["upstream_id"]):
                self.assertRegex(row["commit_sha"], r"^[0-9a-f]{40}$")
                self.assertTrue(row["main_license"])
                self.assertIn("component_licenses", row)
                self.assertIn("commercial_use", row)
                self.assertIn("dependencies", row)
                self.assertIn("muse_fusion", row)
                self.assertIn("disabled_conditions", row)
        by_id = {row["upstream_id"]: row for row in manifest["sources"]}
        self.assertEqual(by_id["openmontage"]["integration_mode"], "external_process_only")
        self.assertEqual(by_id["openchatcut"]["integration_mode"], "external_process_only")
        self.assertEqual(by_id["anything2explainer"]["commercial_use"]["default"], "blocked")

    def test_executor_requires_manifest_third_party_asset_review_for_commercial_work(self):
        import tempfile
        from pathlib import Path
        from muse.task_queue import TaskQueue

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "staging").mkdir()
            db = root / "tasks.sqlite3"
            with TaskQueue(db):
                pass
            adapter = IsolatedVideoCapabilityAdapter(
                workspace_root=root, task_database=db, work_root=root / "staging",
                adapter_id="manifest-test", version="test", executable="python",
            )
            plan = {
                "schema_version": 1, "adapter_id": "manifest-test",
                "upstream_id": "ffmpeg-skill",
                "reviewed_commit": "2d5abe18aa211786783a1688da26e36931cd08f0",
                "license": "MIT", "commercial": True,
                "integration_mode": "external_process_only",
                "execution_mode": "external_process",
                "executable": "python", "argv": [],
                "inputs": {}, "output_allowlist": [], "timeout_seconds": 5,
            }
            result = adapter._license_gate(plan)
            self.assertEqual(result["status"], "blocked_license")
            plan["third_party_assets_reviewed"] = True
            plan["third_party_assets"] = []
            self.assertIsNone(adapter._license_gate(plan))

    def test_manifest_component_asset_policy_blocks_unapproved_commercial_asset(self):
        import tempfile
        from pathlib import Path
        from muse.task_queue import TaskQueue

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "staging").mkdir()
            db = root / "tasks.sqlite3"
            with TaskQueue(db):
                pass
            adapter = IsolatedVideoCapabilityAdapter(
                workspace_root=root, task_database=db, work_root=root / "staging",
                adapter_id="manifest-test", version="test", executable="python",
            )
            plan = {
                "upstream_id": "chengfeng-videocut", "commercial": True,
                "third_party_assets_reviewed": True,
                "third_party_assets": [{
                    "asset_id": "gsap-motion-path", "license": "GSAP Standard License",
                    "commercial_use_allowed": False, "evidence_url": "https://example.invalid/license",
                    "reviewed_by": "human:reviewer",
                }],
            }
            result = adapter._license_gate(plan)
            self.assertEqual(result["status"], "blocked_license")
            self.assertIn("third-party", result["reason"])
            plan["third_party_assets"][0]["commercial_use_allowed"] = True
            self.assertIsNone(adapter._license_gate(plan))


if __name__ == "__main__":
    unittest.main()
