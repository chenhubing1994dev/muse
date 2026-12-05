from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path


def _load_conftest():
    conftest_path = Path(__file__).resolve().parent / "conftest.py"
    spec = importlib.util.spec_from_file_location("muse_tests_conftest", conftest_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LoopbackNoProxyConftestTests(unittest.TestCase):
    def test_populates_loopback_hosts_when_unset(self) -> None:
        conftest = _load_conftest()
        env: dict[str, str] = {"HTTP_PROXY": "http://127.0.0.1:7890"}
        applied = conftest.ensure_loopback_no_proxy(env)
        self.assertEqual(applied["NO_PROXY"], "127.0.0.1,localhost,::1")
        self.assertEqual(applied["no_proxy"], "127.0.0.1,localhost,::1")
        self.assertEqual(env["NO_PROXY"], "127.0.0.1,localhost,::1")
        self.assertEqual(env["no_proxy"], "127.0.0.1,localhost,::1")

    def test_preserves_existing_entries_without_duplicating_loopback_hosts(self) -> None:
        conftest = _load_conftest()
        env: dict[str, str] = {
            "NO_PROXY": "corp.internal, LOCALHOST , [::1]",
            "no_proxy": "127.0.0.1,example.local",
        }
        conftest.ensure_loopback_no_proxy(env)
        self.assertEqual(env["NO_PROXY"], "corp.internal,LOCALHOST,[::1],127.0.0.1")
        self.assertEqual(env["no_proxy"], "127.0.0.1,example.local,localhost,::1")

    def test_preserves_wildcard_no_proxy(self) -> None:
        conftest = _load_conftest()
        env: dict[str, str] = {"NO_PROXY": "*", "no_proxy": " * "}
        conftest.ensure_loopback_no_proxy(env)
        self.assertEqual(env["NO_PROXY"], "*")
        self.assertEqual(env["no_proxy"], "*")

    def test_bare_pytest_without_no_proxy_bypasses_host_proxy_for_loopback_security_test(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        env = {k: v for k, v in os.environ.items() if k.casefold() != "no_proxy"}
        env["PYTHONPATH"] = str(repo_root / "src")
        env["PYTHONUTF8"] = "1"
        env.setdefault("HTTP_PROXY", "http://127.0.0.1:7890")
        env.setdefault("HTTPS_PROXY", "http://127.0.0.1:7890")
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/test_gemini_sidecar_api.py",
                "-k",
                "test_wrong_origin_host_and_missing_csrf_are_rejected",
                "-q",
            ],
            cwd=repo_root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"stdout={completed.stdout}\nstderr={completed.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
