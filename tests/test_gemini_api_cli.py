from __future__ import annotations

import tempfile
import io
import json
import subprocess
import sys
import time
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from muse.adapters import create_adapter
from muse.autonomous_runtime import _pid_alive
from muse.capabilities import CapabilityRegistry
from muse.gemini_api_cli import GeminiApiCliAdapter, GeminiApiCliDisabled, sync_gemini_api_cli_capability
from muse.task_queue import TaskQueue

# Launch real helper children with a direct interpreter: on Windows a venv ``python.exe``
# is often a redirector/launcher, so ``Popen.pid`` would be the launcher, not the process
# that runs the code, which breaks the PID-based liveness check in the cancel test.
_PYTHON = getattr(sys, "_base_executable", sys.executable)


class FakeProcess:
    def __init__(self, argv, **kwargs):
        self.argv = argv
        self.kwargs = kwargs
        self.returncode = None
        self.stdout = "Gemini response test-secret-key"
        self.stderr = ""
        self.kwargs["stdout"].write(self.stdout.encode("utf-8"))
        self.kwargs["stderr"].write(self.stderr.encode("utf-8"))
        self.terminated = False
        output = _output_from_argv(argv)
        if output:
            Path(output).write_bytes(b"verified-media")

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self):
        self.returncode = -9


def _output_from_argv(argv):
    if "--out" not in argv:
        return None
    return argv[argv.index("--out") + 1]


class NonZeroFakeProcess(FakeProcess):
    def __init__(self, argv, **kwargs):
        super().__init__(argv, **kwargs)
        self.returncode = 17

    def wait(self, timeout=None):
        return self.returncode


class NoArtifactFakeProcess(FakeProcess):
    def __init__(self, argv, **kwargs):
        super().__init__(argv, **kwargs)
        output = _output_from_argv(argv)
        if output:
            Path(output).unlink(missing_ok=True)

    def wait(self, timeout=None):
        self.returncode = 0
        return self.returncode


class GeminiApiCliAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.input_file = self.root / "source.png"
        self.input_file.write_bytes(b"source")
        self.output_file = self.root / "generated.png"
        self.task_db = self.root / "tasks.sqlite3"
        self.calls = []

        def popen(argv, **kwargs):
            self.calls.append((argv, kwargs))
            return FakeProcess(argv, **kwargs)

        self.popen = popen

    def tearDown(self):
        self.temp.cleanup()

    def _enabled_env(self):
        return {
            "MUSE_GEMINI_API_ENABLED": "1",
            "MUSE_GEMINI_API_ALLOW_PAID": "1",
            "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1",
            "GEMINI_API_KEY": "test-secret-key",
        }

    def _execute(self, adapter, request):
        with TaskQueue(self.task_db) as queue:
            task = queue.enqueue("Gemini adapter test", {"goal": "Gemini adapter test"}, require_approval=True)
            credential = queue.issue_approval_credential(
                task["id"], issuer="human:adapter-test", source="unit-test", confirmation="APPROVE",
            )
        return adapter.execute(
            request, approval_credential=credential,
            task_id=task["id"], task_queue_path=self.task_db,
        )

    def test_preview_is_offline_and_builds_literal_argv(self):
        adapter = GeminiApiCliAdapter(executable="gemini-api.exe", environ={}, popen=self.popen)
        result = adapter.preview({"command": "analyze", "prompt": "describe image", "inputs": [str(self.input_file)]})
        self.assertEqual(result["status"], "planned")
        self.assertFalse(result["execution_started"])
        self.assertEqual(result["argv"], ["gemini-api.exe", "analyze", "-i", str(self.input_file.resolve()), "describe image"])
        self.assertEqual(self.calls, [])

    def test_execution_requires_enable_paid_opt_in_binary_verification_and_credentials(self):
        candidates = (
            {},
            {"MUSE_GEMINI_API_ENABLED": "1"},
            {"MUSE_GEMINI_API_ENABLED": "1", "MUSE_GEMINI_API_ALLOW_PAID": "1"},
            {"MUSE_GEMINI_API_ENABLED": "1", "MUSE_GEMINI_API_ALLOW_PAID": "1", "GEMINI_API_KEY": "test-secret-key"},
            {"MUSE_GEMINI_API_ENABLED": "1", "MUSE_GEMINI_API_ALLOW_PAID": "1", "MUSE_GEMINI_API_CLI_BINARY_VERIFIED": "1"},
        )
        for env in candidates:
            adapter = GeminiApiCliAdapter(environ=env, popen=self.popen)
            with self.assertRaises(GeminiApiCliDisabled):
                self._execute(adapter, {"command": "generate", "prompt": "hello"})
        self.assertEqual(self.calls, [])

    def test_execution_requires_single_use_approval_credential(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        with self.assertRaises(PermissionError):
            adapter.execute({"command": "generate", "prompt": "hello"})
        self.assertEqual(self.calls, [])

    def test_approved_execution_uses_no_shell_and_redacts_secrets(self):
        adapter = GeminiApiCliAdapter(executable="gemini-api.exe", environ=self._enabled_env(), popen=self.popen)
        started = self._execute(adapter, {"command": "generate", "prompt": "hello"})
        self.assertEqual(started["status"], "running")
        argv, kwargs = self.calls[0]
        self.assertEqual(argv, ["gemini-api.exe", "generate", "hello"])
        self.assertFalse(kwargs["shell"])
        self.assertNotIn("test-secret-key", str(argv))
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["stdout"], "Gemini response [REDACTED]")

    def test_approval_credential_is_one_time_and_ticket_bound(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        with TaskQueue(self.task_db) as queue:
            task = queue.enqueue("Gemini replay", {"goal": "Gemini replay"}, require_approval=True)
            credential = queue.issue_approval_credential(
                task["id"], issuer="human:adapter-test", source="unit-test", confirmation="APPROVE",
            )
        request = {"command": "generate", "prompt": "hello"}
        started = adapter.execute(
            request, approval_credential=credential, task_id=task["id"], task_queue_path=self.task_db,
        )
        adapter.verify(started["job_id"], timeout=5)
        with self.assertRaises(PermissionError):
            adapter.execute(
                request, approval_credential=credential, task_id=task["id"], task_queue_path=self.task_db,
            )
        self.assertEqual(len(self.calls), 1)

    def test_cancel_terminates_process_and_closes_captured_output_files(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        started = self._execute(adapter, {"command": "generate", "prompt": "hello"})
        job = adapter._jobs[started["job_id"]]
        result = adapter.cancel(started["job_id"])
        self.assertEqual(result["status"], "cancelled")
        self.assertTrue(job["process"].terminated)
        self.assertTrue(job["stdout_file"].closed)
        self.assertTrue(job["stderr_file"].closed)

    def test_cancel_kills_process_tree_and_leaves_no_child_process(self):
        child_pid_file = self.root / "child.pid"
        # The interpreter for the grandchild is passed explicitly (argv[2]) so the whole process
        # chain stays on the same direct interpreter and ``Popen.pid`` names the real process.
        script = (
            "import pathlib,subprocess,sys,time; "
            "p=subprocess.Popen([sys.argv[2],'-c','import time; time.sleep(60)']); "
            "pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(60)"
        )

        def real_fake_cli(_argv, **kwargs):
            forwarded = {key: value for key, value in kwargs.items() if key in {
                "stdin", "stdout", "stderr", "shell", "env", "start_new_session", "creationflags",
            }}
            return subprocess.Popen([_PYTHON, "-c", script, str(child_pid_file), _PYTHON], **forwarded)

        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=real_fake_cli)
        started = self._execute(adapter, {"command": "generate", "prompt": "spawn child"})
        deadline = time.time() + 8
        while not child_pid_file.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(child_pid_file.exists(), "fake CLI did not start its child")
        child_pid = int(child_pid_file.read_text(encoding="utf-8"))
        # ``os.kill(pid, 0)`` is not a passive liveness probe on Windows: it maps to
        # ``TerminateProcess`` and both kills the target and can raise ``SystemError`` (which is
        # not an ``OSError``), so it cannot be used here. Use the project's Windows-aware probe.
        self.assertTrue(_pid_alive(child_pid), "child process was not running before cancel")
        cancelled = adapter.cancel(started["job_id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertTrue(cancelled["tree_terminated"])
        deadline = time.time() + 8
        while _pid_alive(child_pid) and time.time() < deadline:
            time.sleep(0.1)
        self.assertFalse(_pid_alive(child_pid), "child process survived cancel")

    def test_text_command_stdout_is_persisted_as_verified_artifact_and_secrets_are_redacted(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        started = self._execute(
            adapter, {"command": "generate", "prompt": "write a short poem", "output": str(self.output_file)},
        )
        argv, _ = self.calls[-1]
        self.assertNotIn("--out", argv)
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["artifacts"], [str(self.output_file.resolve())])
        self.assertEqual(self.output_file.read_text(encoding="utf-8"), "Gemini response [REDACTED]")

    def test_media_output_is_verified_before_completion_and_published_exclusively(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        started = self._execute(adapter, {"command": "image", "prompt": "robot", "output": str(self.output_file)})
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["artifacts"], [str(self.output_file.resolve())])
        self.assertEqual(self.output_file.read_bytes(), b"verified-media")

    def test_existing_output_created_during_execution_is_not_overwritten(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        started = self._execute(adapter, {"command": "image", "prompt": "robot", "output": str(self.output_file)})
        self.output_file.write_bytes(b"do-not-overwrite")
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.output_file.read_bytes(), b"do-not-overwrite")

    def test_nonzero_exit_code_never_reports_success(self):
        adapter = GeminiApiCliAdapter(
            environ=self._enabled_env(),
            popen=lambda argv, **kwargs: NonZeroFakeProcess(argv, **kwargs),
        )
        started = self._execute(
            adapter, {"command": "image", "prompt": "robot", "output": str(self.output_file)},
        )
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["exit_code"], 17)
        self.assertFalse(self.output_file.exists())

    def test_exit_zero_without_verified_artifact_never_reports_success(self):
        adapter = GeminiApiCliAdapter(
            environ=self._enabled_env(),
            popen=lambda argv, **kwargs: NoArtifactFakeProcess(argv, **kwargs),
        )
        started = self._execute(
            adapter, {"command": "image", "prompt": "robot", "output": str(self.output_file)},
        )
        result = adapter.verify(started["job_id"], timeout=5)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["artifacts"], [])
        self.assertFalse(self.output_file.exists())

    def test_rejects_unlisted_command_and_untrusted_extra_arguments(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        with self.assertRaises(ValueError):
            adapter.validate({"command": "configure", "args": ["--api-key", "leak"]})
        with self.assertRaises(ValueError):
            adapter.validate({"command": "generate", "prompt": "hello", "args": ["--body", "{}"]})

    def test_rejects_missing_input_and_existing_output(self):
        adapter = GeminiApiCliAdapter(environ=self._enabled_env(), popen=self.popen)
        with self.assertRaises(ValueError):
            adapter.validate({"command": "analyze", "prompt": "inspect", "inputs": [str(self.root / "missing.pdf")]})
        self.output_file.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            adapter.validate({"command": "image", "prompt": "robot", "output": str(self.output_file)})


class GeminiApiCliCapabilityTests(unittest.TestCase):
    def test_sync_registers_cli_as_needs_approval_without_running_it(self):
        with tempfile.TemporaryDirectory() as directory:
            with CapabilityRegistry(Path(directory) / "caps.sqlite3") as registry:
                with patch("muse.gemini_api_cli.shutil.which", return_value="D:/tools/gemini-api.exe"):
                    result = sync_gemini_api_cli_capability(registry)
                self.assertEqual(result["status"], "needs_approval")
                item = registry.get("provider.gemini_api_cli")
                self.assertEqual(item["executable"], "D:/tools/gemini-api.exe")
                self.assertEqual(item["license"], "Apache-2.0")
                self.assertEqual(item["trust"], "path_discovered_unverified")
                self.assertFalse(item["metadata"]["binary_identity_verified"])

    def test_sync_reports_missing_without_fabricating_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            with CapabilityRegistry(Path(directory) / "caps.sqlite3") as registry:
                with patch("muse.gemini_api_cli.shutil.which", return_value=None):
                    result = sync_gemini_api_cli_capability(registry)
                self.assertEqual(result["status"], "missing")
                self.assertEqual(registry.get("provider.gemini_api_cli")["status"], "missing")

    def test_adapter_factory_accepts_approval_gated_discovery_only_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            with CapabilityRegistry(Path(directory) / "caps.sqlite3") as registry:
                sync_gemini_api_cli_capability(registry, executable="D:/tools/gemini-api.exe")
                adapter = create_adapter(registry, "provider.gemini_api_cli")
                preview = adapter.preview({"command": "generate", "prompt": "hello"})
                self.assertEqual(preview["status"], "planned")
                self.assertFalse(preview["network_access"])

    def test_capability_cli_syncs_gemini_discovery_into_existing_registry(self):
        from muse.capability_cli import main
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            with patch("muse.capability_cli.discover_media_tools", return_value=SimpleNamespace(tools=(), ffmpeg_version=None, hardware_encoders=())):
                with patch("muse.gemini_api_cli.shutil.which", return_value=None):
                    with redirect_stdout(output):
                        code = main(["--db", str(Path(directory) / "caps.sqlite3"), "--domain", "ai"])
            payload = json.loads(output.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(payload["gemini_api_cli_sync"]["status"], "missing")
            self.assertEqual(payload["count"], 1)


if __name__ == "__main__":
    unittest.main()
