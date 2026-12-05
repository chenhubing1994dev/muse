from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "muse_e2e.py"


def _load_muse_e2e():
    spec = importlib.util.spec_from_file_location("muse_e2e_under_test", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MuseE2ETests(unittest.TestCase):
    def test_resolve_sidecar_python_unwraps_windows_venv_launcher(self) -> None:
        mod = _load_muse_e2e()
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp) / "base_py"
            base_dir.mkdir()
            base_exe = base_dir / "python.exe"
            base_exe.write_bytes(b"")

            venv_dir = Path(tmp) / "venv"
            scripts_dir = venv_dir / "Scripts"
            scripts_dir.mkdir(parents=True)
            site_packages = venv_dir / "Lib" / "site-packages"
            site_packages.mkdir(parents=True)
            venv_exe = scripts_dir / "python.exe"
            venv_exe.write_bytes(b"")
            (venv_dir / "pyvenv.cfg").write_text(
                f"home = {base_dir}\ninclude-system-site-packages = false\n",
                encoding="utf-8",
            )

            resolved_exe, resolved_site = mod._resolve_sidecar_python(str(venv_exe))
            if os.name == "nt":
                self.assertEqual(Path(resolved_exe).resolve(), base_exe.resolve())
                self.assertEqual(resolved_site.resolve(), site_packages.resolve())
            else:
                self.assertEqual(Path(resolved_exe), venv_exe)

    def test_unrelated_pid_is_rejected_by_pid_check(self) -> None:
        mod = _load_muse_e2e()
        self.assertTrue(mod._ready_pid_matches({"event": "ready", "pid": 12345}, 12345))
        self.assertFalse(mod._ready_pid_matches({"event": "ready", "pid": 99999}, 12345))
        self.assertFalse(mod._ready_pid_matches({"event": "ready", "pid": "12345"}, 12345))
        self.assertFalse(mod._ready_pid_matches({"event": "ready"}, 12345))
        self.assertFalse(mod._ready_pid_matches(None, 12345))

    def test_stage_serve_lifecycle_reports_exact_pid_under_current_interpreter(self) -> None:
        mod = _load_muse_e2e()
        report = mod.stage_serve_lifecycle()
        pid_checks = [c for c in report["checks"] if c["name"] == "ready_reports_own_pid"]
        self.assertEqual(len(pid_checks), 1)
        self.assertTrue(pid_checks[0]["ok"], f"pid check failed: {pid_checks[0]}")
        self.assertTrue(report["passed"], f"E2 stage failed: {report['checks']}")


if __name__ == "__main__":
    unittest.main()