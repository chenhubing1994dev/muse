"""Regression tests for scripts/diag_watcher.py's two fixed flag -> fixed command mapping.

Added 2026-12-01 (AWS Quick) alongside the FULL_CHECK_FLAG addition. Mocks
subprocess.run so no real diag_auto.py / run_all_checks.py process is ever started by
this test; only the watcher's own dispatch logic is checked.

Evidence level note: this file has NOT been run yet (this sandbox has no subprocess/
shell execution). Run locally with:
    D:\\venvs\\muse_dev\\Scripts\\python.exe -m pytest tests\\test_diag_watcher.py -v
from the project root, with PYTHONPATH=scripts (see conftest-less import below).
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "diag_watcher.py"


def _load_diag_watcher():
    """Import scripts/diag_watcher.py by file path (scripts/ is not a package)."""
    spec = importlib.util.spec_from_file_location("diag_watcher", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class DiagWatcherFlagDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = _load_diag_watcher()

    def test_flags_are_distinct_and_under_reports(self) -> None:
        self.assertNotEqual(self.module.FLAG, self.module.FULL_CHECK_FLAG)
        self.assertEqual(self.module.FLAG.name, "diag_request.flag")
        self.assertEqual(self.module.FULL_CHECK_FLAG.name, "full_check_request.flag")
        self.assertEqual(self.module.FLAG.parent.name, "reports")
        self.assertEqual(self.module.FULL_CHECK_FLAG.parent.name, "reports")

    def test_diag_request_flag_runs_diag_auto_only(self) -> None:
        completed = MagicMock(returncode=0)
        with patch.object(self.module.subprocess, "run", return_value=completed) as mock_run:
            self.module._run_diag_auto()
        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        cmd = args[0]
        self.assertIn("diag_auto.py", str(cmd[-1]))
        self.assertNotIn("run_all_checks.py", str(cmd[-1]))
        self.assertEqual(kwargs.get("timeout"), 1500)
        self.assertEqual(kwargs["env"].get("PYTHONPATH"), str(ROOT / "src"))

    def test_full_check_flag_runs_run_all_checks_only(self) -> None:
        completed = MagicMock(returncode=0)
        with patch.object(self.module.subprocess, "run", return_value=completed) as mock_run:
            self.module._run_all_checks()
        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        cmd = args[0]
        self.assertIn("run_all_checks.py", str(cmd[-1]))
        self.assertNotIn("diag_auto.py", str(cmd[-1]))
        self.assertEqual(kwargs.get("timeout"), 3000)

    def test_main_loop_dispatches_on_each_flag_independently(self) -> None:
        """Both flags present in the same poll tick must trigger both commands, once each."""
        call_log: list[str] = []

        def fake_diag_auto() -> None:
            call_log.append("diag_auto")

        def fake_all_checks() -> None:
            call_log.append("all_checks")

        flag_exists = {"diag": True, "full": True}

        class _FakeFlag:
            def __init__(self, key: str) -> None:
                self._key = key

            def exists(self) -> bool:
                return flag_exists[self._key]

            def unlink(self) -> None:
                flag_exists[self._key] = False

        with patch.object(self.module, "FLAG", _FakeFlag("diag")), \
             patch.object(self.module, "FULL_CHECK_FLAG", _FakeFlag("full")), \
             patch.object(self.module, "_run_diag_auto", fake_diag_auto), \
             patch.object(self.module, "_run_all_checks", fake_all_checks), \
             patch.object(self.module.time, "sleep", side_effect=KeyboardInterrupt), \
             patch.object(self.module.os, "open"), patch.object(self.module.os, "write"), \
             patch.object(self.module.os, "close"), patch.object(self.module, "log"), \
             patch.object(self.module.Path, "mkdir"), patch.object(self.module.Path, "unlink"):
            rc = self.module.main()
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(call_log), ["all_checks", "diag_auto"])


if __name__ == "__main__":
    unittest.main()
