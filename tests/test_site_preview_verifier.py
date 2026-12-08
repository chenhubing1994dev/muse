from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.verify_site_preview import verify_site_preview

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "outputs" / "site_launch_preview_20261125_v2"


class SitePreviewVerifierTests(unittest.TestCase):
    def _copy_complete_preview_fixture(self) -> Path:
        temp = tempfile.TemporaryDirectory(dir=ROOT / "outputs")
        self.addCleanup(temp.cleanup)
        copy = Path(temp.name) / "preview"
        shutil.copytree(SOURCE, copy)

        manifest_path = copy / "site-manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for relative in manifest["assets"]:
            asset = copy / relative
            if asset.exists():
                continue
            # Generated internal-review video and ZIP are deliberately ignored
            # by Git. Use opaque bytes only when that local-only MP4 is absent;
            # this test verifies manifest/ZIP integrity, not media decoding.
            if asset.suffix.casefold() != ".mp4":
                raise AssertionError(f"required tracked site asset is missing: {relative}")
            asset.parent.mkdir(parents=True, exist_ok=True)
            asset.write_bytes(b"MUSE-CI-PRIVATE-MEDIA-FIXTURE")

            manifest["assets"][relative] = hashlib.sha256(asset.read_bytes()).hexdigest()

        manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        manifest_path.write_bytes(manifest_bytes)
        archive_path = copy / "site-preview.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for relative in sorted(manifest["assets"]):
                archive.write(copy / relative, arcname=relative)
            archive.writestr("site-manifest.json", manifest_bytes)
        return copy

    def test_current_preview_passes_manifest_zip_and_release_gate_checks(self):
        result = verify_site_preview(self._copy_complete_preview_fixture())
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["assets_verified"], 12)
        self.assertFalse(result["public_deployment_allowed"])
        self.assertFalse(result["payments_enabled"])

    def test_rejects_tampered_site_asset(self):
        copy = self._copy_complete_preview_fixture()
        (copy / "products.html").write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
            verify_site_preview(copy)

    def test_rejects_open_public_deployment_gate(self):
        copy = self._copy_complete_preview_fixture()
        manifest_path = copy / "site-manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["public_deployment_allowed"] = True
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "public_deployment_allowed"):
            verify_site_preview(copy)

    def test_rejects_site_root_outside_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "inside outputs"):
                verify_site_preview(Path(temp))


if __name__ == "__main__":
    unittest.main()
