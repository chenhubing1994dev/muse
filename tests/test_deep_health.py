"""Unit tests for muse.deep_health's handling of the Rust crate verification field.

Focused regression for 2026-11-30: ``diag_auto.py``'s own "ok" computation treats a missing
cargo toolchain (``rust_stage.overall == "SKIPPED_ENV"``) the same as PASS for the probe-matrix
exit code, but that must never read back as "ok" here. ``_last_diagnostic`` (used by
``build_deep_health``, in turn exposed over ``GET /api/v1/health/deep``) now reads the report's
``rust_verified`` field and downgrades to "warn" whenever it is explicitly ``False``.

This file is a plain, isolated regression suite for that one behaviour; the broader read-only
contract of ``build_deep_health`` (audit chain, tickets, disk, kill switch, pending human, HTTP
wiring) is already exercised end-to-end by the ``L6.9`` probe in ``scripts/muse_diag.py``
(AC-103) and is not duplicated here.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from muse.deep_health import build_deep_health


class _FixedDisk:
    def __init__(self, free: int) -> None:
        self.free = free


def _plenty_disk(_path: str) -> _FixedDisk:
    return _FixedDisk(100 * 1024 ** 3)


class DeepHealthRustVerifiedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.commander = self.root / "commander"
        self.commander.mkdir(parents=True, exist_ok=True)
        (self.root / "reports").mkdir(parents=True, exist_ok=True)
        (self.root / "docs").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_diag(self, payload: dict) -> None:
        (self.root / "reports" / "diag_latest.json").write_text(
            json.dumps(payload), encoding="utf-8",
        )

    def _run(self) -> dict:
        return build_deep_health(
            self.root, commander_root=self.commander, disk_usage=_plenty_disk,
        )

    def test_baseline_report_without_rust_field_stays_ok(self) -> None:
        """A diag_latest.json written before this field existed must not regress to warn."""
        self._write_diag({"overall": "PASS", "exit_code": 0, "probe_summary": {"PASS": 1}})
        result = self._run()
        check = result["checks"]["last_diagnostic"]
        self.assertEqual(check["status"], "ok")
        self.assertIsNone(check["rust_verified"])
        self.assertNotIn("rust_verification_note", check)
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("last_diagnostic", result["warnings"])

    def test_rust_verified_true_stays_ok(self) -> None:
        self._write_diag({
            "overall": "PASS", "exit_code": 0, "probe_summary": {"PASS": 1}, "rust_verified": True,
        })
        result = self._run()
        check = result["checks"]["last_diagnostic"]
        self.assertEqual(check["status"], "ok")
        self.assertTrue(check["rust_verified"])

    def test_rust_verified_false_degrades_to_warn_not_ok(self) -> None:
        """The exact regression this test exists for: SKIPPED_ENV cargo must never read as ok."""
        self._write_diag({
            "overall": "PASS", "exit_code": 0, "probe_summary": {"PASS": 1}, "rust_verified": False,
            "rust_stage": {"overall": "SKIPPED_ENV", "verified": False, "reason": "cargo not found on PATH"},
        })
        result = self._run()
        check = result["checks"]["last_diagnostic"]
        self.assertEqual(check["status"], "warn")
        self.assertFalse(check["rust_verified"])
        self.assertIn("rust_verification_note", check)
        self.assertTrue(check["rust_verification_note"])  # non-empty human-readable reason
        self.assertEqual(result["status"], "degraded")
        self.assertIn("last_diagnostic", result["warnings"])
        self.assertNotIn("last_diagnostic", result["failing"])

    def test_rust_verified_false_does_not_mask_a_real_failure(self) -> None:
        """overall != PASS must still win over the rust_verified downgrade (fail, not warn)."""
        self._write_diag({
            "overall": "FAIL", "exit_code": 1, "probe_summary": {"FAIL": 1}, "rust_verified": False,
        })
        result = self._run()
        check = result["checks"]["last_diagnostic"]
        self.assertEqual(check["status"], "fail")
        self.assertEqual(result["status"], "unhealthy")
        self.assertIn("last_diagnostic", result["failing"])

    def test_missing_report_still_warns_without_a_rust_field(self) -> None:
        """No diag_latest.json at all: unchanged pre-existing behaviour (warn, present=False)."""
        result = self._run()
        check = result["checks"]["last_diagnostic"]
        self.assertEqual(check["status"], "warn")
        self.assertFalse(check["present"])
        self.assertNotIn("rust_verified", check)


if __name__ == "__main__":
    unittest.main()
