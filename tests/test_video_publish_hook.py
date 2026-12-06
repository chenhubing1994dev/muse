"""Regression tests for automatic video-completion → Workflow C → publish_gate hook (T4 / P1-06)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from muse.initiative_engine import InitiativeStore
from muse.video_task_worker import trigger_publish_bundle_after_video
from muse.workflow_c import resolve_video_package_dir


def _create_valid_video_package(product_dir: Path) -> str:
    pkg = product_dir / "publish-package-v1"
    pkg.mkdir(parents=True, exist_ok=True)
    # Minimal valid-header artifacts recognized by publish_gate.validate_artifact
    mp4 = pkg / "video.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64)
    srt = pkg / "subtitles.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nHello Muse.\n", encoding="utf-8")
    jpg = pkg / "cover.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 32 + b"\xff\xd9")
    manifest = {
        "schema": "muse-video-publish-package-v1",
        "files": ["video.mp4", "subtitles.srt", "cover.jpg"],
    }
    (pkg / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return hashlib.sha256(mp4.read_bytes()).hexdigest()


class VideoPublishHookTests(unittest.TestCase):
    def test_hook_triggers_publish_gate_bundle_with_custom_initiative_db_and_keeps_gate_closed(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            custom_db = ws / "custom_stores" / "initiatives.sqlite3"
            custom_db.parent.mkdir(parents=True, exist_ok=True)
            rel_path = "data/products/vid-demo-001"
            pkg_sha = _create_valid_video_package(ws / rel_path)

            with InitiativeStore(custom_db) as store:
                init = store.propose(
                    "Demo Video Product",
                    kind="product",
                    creator_value="Test automatic publish bundle hook",
                    concept="Short demo clip",
                    first_step="Render and bundle",
                    expected_output="Local publish-ready bundle",
                )
                initiative_id = init["id"]
                con = sqlite3.connect(custom_db)
                try:
                    con.execute(
                        "INSERT INTO initiative_events(id, initiative_id, event_type, actor, source, details_json, created_at) "
                        "VALUES ('evt-001', ?, 'product_built', 'video_worker', 'video_task_worker', ?, '2026-12-06T00:00:00Z')",
                        (
                            initiative_id,
                            json.dumps({"package_sha256": pkg_sha, "relative_path": rel_path}),
                        ),
                    )
                    con.commit()
                finally:
                    con.close()

            outcome = trigger_publish_bundle_after_video(
                ws,
                initiative_id=initiative_id,
                package_sha256=pkg_sha,
                initiative_db=custom_db,
            )
            self.assertEqual(outcome["statuses"]["bundle"], "succeeded", outcome)
            self.assertEqual(outcome["statuses"]["revenue"], "succeeded", outcome)
            self.assertEqual(outcome["statuses"]["publish"], "waiting_approval", outcome)

            bundle_state = json.loads((Path(outcome["run_dir"]) / "bundle.json").read_text(encoding="utf-8"))
            self.assertFalse(bundle_state["publish_allowed"])
            self.assertTrue(Path(bundle_state["manifest"]).is_file())

            # Idempotent replay on the same package_sha256 reuses the same plan_id
            second = trigger_publish_bundle_after_video(
                ws,
                initiative_id=initiative_id,
                package_sha256=pkg_sha,
                initiative_db=custom_db,
            )
            self.assertEqual(second["plan_id"], outcome["plan_id"])
            self.assertEqual(second["statuses"]["publish"], "waiting_approval")

    def test_hook_fails_safely_without_raising_when_package_incomplete(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            rel_path = "data/products/vid-incomplete"
            (ws / rel_path / "publish-package-v1").mkdir(parents=True, exist_ok=True)
            # Missing video.mp4, subtitles.srt, cover.jpg
            outcome = trigger_publish_bundle_after_video(
                ws,
                initiative_id="init-incomplete",
                package_sha256="b" * 64,
                relative_path=rel_path,
            )
            self.assertEqual(outcome["statuses"]["bundle"], "failed")
            self.assertNotEqual(outcome["statuses"]["publish"], "succeeded")

    def test_resolve_video_package_dir_rejects_path_escape(self) -> None:
        with TemporaryDirectory() as tmp:
            ws = Path(tmp)
            with self.assertRaises(PermissionError):
                resolve_video_package_dir(
                    ws,
                    initiative_id="init-escape",
                    package_sha256="c" * 64,
                    relative_path="../outside",
                )


if __name__ == "__main__":
    unittest.main()
