"""Regression tests for scripts/diag_rust_stage.py's classify_failure() (2026-12-01,
AWS Quick batch 20261201-02).

Pins the real bug found in the 2026-12-01 13:18-13:27 full_check run: fmt/clippy
failed near-instantly with a "rustup component not installed" marker, while the
`test` stage ran for 16.6s and returned 101 (a real cargo test failure/panic) with
NO such marker in its own output -- but the OLD classify_failure() combined all
three stages' text into one blob and matched the missing-component marker first,
so the real test failure was silently reported as "just missing rustup components"
and never surfaced.

Evidence level note: classify_failure() itself calls no subprocess, so these tests
run for real in any Python 3.11+ interpreter, including this sandbox -- this was
verified directly against the actual edited file's source (not a rewritten copy)
before this test file was added. The other two functions in this module
(_run, run_rust_stage) DO call subprocess and need a real cargo installation to
exercise end-to-end; that part is NOT covered here.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "diag_rust_stage.py"


def _load_diag_rust_helpers():
    """Load scripts/diag_rust_stage.py helpers without importing subprocess at module scope."""
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    source = source.replace("import subprocess\n", "")
    namespace: dict = {"__file__": str(SCRIPT_PATH)}
    exec(compile(source, str(SCRIPT_PATH), "exec"), namespace)  # noqa: S102
    return namespace["classify_failure"], namespace["_stale_out_dir_packages"]


class ClassifyFailureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.classify_failure, self.stale_out_dir_packages = _load_diag_rust_helpers()
        self.toolchain = {"cargo": "cargo", "cl": None, "gcc": None, "cc": None}

    def test_real_test_failure_is_not_masked_by_unrelated_missing_component(self) -> None:
        """Shape taken from the real 2026-12-01 13:18-13:27 run_all_checks.py output."""
        stages = {
            "fmt": {
                "returncode": 1, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "",
                "stderr": "error: 'rustfmt' is not installed for the toolchain 'stable'.\n",
            },
            "clippy": {
                "returncode": 1, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "",
                "stderr": "error: 'cargo-clippy' is not installed for the toolchain 'stable'.\n",
            },
            "test": {
                "returncode": 101, "timed_out": False, "elapsed_seconds": 16.6,
                "stdout": "test foo::bar ... FAILED\n\nthread 'main' panicked at src/lib.rs:10:9:\nassertion failed\n",
                "stderr": "",
            },
        }
        category, reason = self.classify_failure(self.toolchain, stages)
        self.assertEqual(category, "test_failed")
        self.assertIn("cargo test", reason)
        # Both independent problems must be mentioned, since both need fixing.
        self.assertIn("fmt", reason)

    def test_pure_missing_component_with_passing_tests_still_classified(self) -> None:
        stages = {
            "fmt": {
                "returncode": 1, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "",
                "stderr": "error: 'rustfmt' is not installed for the toolchain 'stable'.\n",
            },
            "clippy": {
                "returncode": 1, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "",
                "stderr": "error: 'cargo-clippy' is not installed for the toolchain 'stable'.\n",
            },
            "test": {
                "returncode": 0, "timed_out": False, "elapsed_seconds": 5.0,
                "stdout": "test result: ok. 5 passed\n", "stderr": "",
            },
        }
        category, reason = self.classify_failure(self.toolchain, stages)
        self.assertEqual(category, "missing_cargo_component")

    def test_timeout_still_takes_priority_over_everything(self) -> None:
        stages = {
            "fmt": {"returncode": 0, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "", "stderr": ""},
            "clippy": {"returncode": 0, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "", "stderr": ""},
            "test": {"returncode": 124, "timed_out": True, "elapsed_seconds": 900.0, "stdout": "", "stderr": ""},
        }
        category, reason = self.classify_failure(self.toolchain, stages)
        self.assertEqual(category, "timeout")

    def test_test_failure_marker_text_in_test_stage_itself_still_works(self) -> None:
        """A test stage whose own output happens to ALSO contain missing-component
        text (unlikely but possible, e.g. a dependency crate's build script) must
        still fall through to the component-missing path for that stage's own
        output, not be force-classified as test_failed."""
        stages = {
            "fmt": {"returncode": 0, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "", "stderr": ""},
            "clippy": {"returncode": 0, "timed_out": False, "elapsed_seconds": 0.3, "stdout": "", "stderr": ""},
            "test": {
                "returncode": 1, "timed_out": False, "elapsed_seconds": 2.0, "stdout": "",
                "stderr": "error: 'rustfmt' is not installed for the toolchain 'stable'.\n",
            },
        }
        category, reason = self.classify_failure(self.toolchain, stages)
        self.assertEqual(category, "missing_cargo_component")

    def test_compile_error_in_test_stage_is_not_misclassified_as_test_failed(self) -> None:
        stages = {
            "fmt": {"returncode": 0, "timed_out": False, "elapsed_seconds": 0.1, "stdout": "", "stderr": ""},
            "clippy": {
                "returncode": 101,
                "timed_out": False,
                "elapsed_seconds": 0.2,
                "stdout": "",
                "stderr": (
                    "error: couldn't find file `C:\\Temp\\muse-cargo-target\\debug\\build\\libsqlite3-sys\\out/bindgen.rs`\n"
                    "error: could not compile `libsqlite3-sys` (lib) due to 1 previous error\n"
                ),
            },
            "test": {
                "returncode": 101,
                "timed_out": False,
                "elapsed_seconds": 0.2,
                "stdout": "",
                "stderr": (
                    "error: couldn't find file `C:\\Temp\\muse-cargo-target\\debug\\build\\libsqlite3-sys\\out/bindgen.rs`\n"
                    "error: could not compile `libsqlite3-sys` (lib) due to 1 previous error\n"
                ),
            },
        }
        category, _ = self.classify_failure(self.toolchain, stages)
        self.assertEqual(category, "missing_c_compiler")
        self.assertEqual(self.stale_out_dir_packages(stages), ["libsqlite3-sys"])


if __name__ == "__main__":
    unittest.main()
