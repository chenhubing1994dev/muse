from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from muse import soul_72_release as s72_release
from muse import soul_72_transformations as s72


class Soul72ReleaseTests(unittest.TestCase):
    def test_is_safe_release_artifact_blocks_traversal_and_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            ws.mkdir()
            outside = root / "secret.txt"
            outside.write_text("secret", encoding="utf-8")
            inside = ws / "ok.txt"
            inside.write_text("ok", encoding="utf-8")
            env_file = ws / ".env"
            env_file.write_text("TOKEN=x", encoding="utf-8")
            db_file = ws / "state.sqlite3"
            db_file.write_bytes(b"sqlite")

            self.assertTrue(s72._is_safe_release_artifact(ws, inside))
            self.assertFalse(s72._is_safe_release_artifact(ws, outside))
            self.assertFalse(s72._is_safe_release_artifact(ws, env_file))
            self.assertFalse(s72._is_safe_release_artifact(ws, db_file))
            self.assertIs(s72_release._is_safe_release_artifact, s72._is_safe_release_artifact)

    def test_package_inspect_and_read_release_zip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            ws.mkdir()
            report = ws / "artifacts" / "soul_72_skills" / "symphony" / "report.md"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text("# test symphony\n", encoding="utf-8")
            fake_symphony = {
                "symphony_id": "sym_test_001",
                "topic": "unit-test",
                "report_rel_path": report.relative_to(ws).as_posix(),
            }
            with (
                mock.patch.object(s72, "_read_jsonl", return_value=[fake_symphony]),
                mock.patch.object(s72, "_append_jsonl"),
                mock.patch.object(s72, "compute_cultivation_realm_state", return_value={"realm": "test"}),
                mock.patch.object(s72, "_record_agent_episode", return_value={"ok": True}),
            ):
                pkg = s72.package_symphony_release_zip(ws, label="unit-test")

            self.assertTrue(pkg["ok"])
            receipt = pkg["release_zip"]
            zip_path = ws / receipt["rel_path"]
            self.assertTrue(zip_path.is_file())
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = zf.namelist()
                self.assertIn("RELEASE_MANIFEST.json", names)
                self.assertIn("01_symphony/report.md", names)

            inspected = s72.inspect_release_zip_manifest(ws, receipt["zip_id"])
            self.assertTrue(inspected["ok"])
            self.assertTrue(inspected.get("all_verified", True))

            data_url = s72.read_release_zip_data_url(ws, receipt["zip_id"])
            self.assertTrue(data_url["ok"])
            self.assertTrue(data_url["data_url"].startswith("data:application/zip;base64,"))


if __name__ == "__main__":
    unittest.main()
