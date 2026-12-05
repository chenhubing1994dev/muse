from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

from muse.task_queue import TaskQueue

try:
    from muse.video_isolated_executor import IsolatedVideoCapabilityAdapter
except ImportError:
    IsolatedVideoCapabilityAdapter = None


def _plan_hash(plan: dict) -> str:
    payload = json.dumps(
        plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _pid_is_running(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        exit_code = wintypes.DWORD()
        try:
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return True
            return exit_code.value == 259
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class TaskQueueApprovalRevocationTests(unittest.TestCase):
    def test_rejected_latest_human_decision_revokes_an_issued_dispatch_credential(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "tasks.sqlite3"
            with TaskQueue(database) as queue:
                ticket = queue.enqueue(
                    "isolated video execution",
                    {"video_execution_plan": {"schema_version": 1}},
                    require_approval=True,
                    recovery_policy="manual",
                )
                credential = queue.issue_approval_credential(
                    ticket["id"],
                    issuer="human:reviewer",
                    source="video-executor-test",
                    confirmation="APPROVE",
                    payload_hash="a" * 64,
                )
                queue.record_human_decision(
                    ticket["id"],
                    decision="rejected",
                    actor="human:reviewer",
                    confirmation="REJECT",
                    source="approval-revoked",
                    payload_hash="a" * 64,
                )
                with self.assertRaisesRegex(PermissionError, "revoked|approved"):
                    queue.consume_approval_credential(ticket["id"], credential)

    def test_credential_consumer_exposes_exact_payload_hash_binding(self):
        import inspect

        parameters = inspect.signature(TaskQueue.consume_approval_credential).parameters
        self.assertIn("expected_payload_hash", parameters)

    def test_credential_consumer_rejects_a_different_approved_payload_hash(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "tasks.sqlite3"
            with TaskQueue(database) as queue:
                ticket = queue.enqueue(
                    "isolated video execution", {"video_execution_plan": {"value": "approved"}},
                    require_approval=True, recovery_policy="manual",
                )
                credential = queue.issue_approval_credential(
                    ticket["id"], issuer="human:reviewer", source="video-executor-test",
                    confirmation="APPROVE", payload_hash="a" * 64,
                )
                with self.assertRaisesRegex(PermissionError, "payload hash"):
                    queue.consume_approval_credential(
                        ticket["id"], credential, expected_payload_hash="b" * 64,
                    )


class IsolatedVideoExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.work_root = self.root / "staging"
        self.work_root.mkdir()
        self.task_database = self.root / "tasks.sqlite3"
        self.queue = TaskQueue(self.task_database)

    def tearDown(self):
        self.queue.close()
        self.temporary.cleanup()

    def _require_adapter(self):
        self.assertIsNotNone(
            IsolatedVideoCapabilityAdapter,
            "the isolated external-process video capability adapter must exist",
        )
        return IsolatedVideoCapabilityAdapter(
            workspace_root=self.root,
            task_database=self.task_database,
            work_root=self.work_root,
            adapter_id="stub-adapter",
            version="test",
            executable=sys.executable,
        )

    def test_work_root_outside_workspace_is_rejected_without_creating_directories(self):
        outside = self.root.parent / (self.root.name + "-outside-work-root-direct")
        target = outside / "must-not-be-created"
        try:
            with self.assertRaisesRegex(ValueError, "work_root|inside"):
                IsolatedVideoCapabilityAdapter(
                    workspace_root=self.root,
                    task_database=self.task_database,
                    work_root=target,
                    adapter_id="stub-adapter",
                    version="test",
                    executable=sys.executable,
                )
            self.assertFalse(outside.exists(), "constructor created a directory outside the workspace before rejecting it")
        finally:
            if target.exists():
                target.rmdir()
            if outside.exists():
                outside.rmdir()

    def test_work_root_symlink_ancestor_is_rejected_before_external_directory_creation(self):
        outside = self.root.parent / (self.root.name + "-outside-work-root")
        outside.mkdir()
        link = self.root / "linked-work-root"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            outside.rmdir()
            self.skipTest(f"Windows directory symlink creation unavailable: {type(exc).__name__}: {exc}")
        target = outside / "must-not-be-created"
        try:
            with self.assertRaisesRegex(ValueError, "work_root|reparse|inside"):
                IsolatedVideoCapabilityAdapter(
                    workspace_root=self.root,
                    task_database=self.task_database,
                    work_root=link / target.name,
                    adapter_id="stub-adapter",
                    version="test",
                    executable=sys.executable,
                )
            self.assertFalse(target.exists(), "constructor created work_root outside the workspace before rejecting it")
        finally:
            if target.exists():
                target.rmdir()
            link.unlink(missing_ok=True)
            outside.rmdir()

    def _write_script(self, name: str, source: str) -> Path:
        path = self.root / name
        path.write_text(source, encoding="utf-8")
        return path

    def _plan(
        self,
        script_name: str,
        *,
        outputs: tuple[str, ...] = (),
        timeout: int = 5,
        **overrides,
    ) -> dict:
        plan = {
            "schema_version": 1,
            "adapter_id": "stub-adapter",
            "upstream_id": "ffmpeg-skill",
            "reviewed_commit": "2d5abe18aa211786783a1688da26e36931cd08f0",
            "license": "MIT",
            "commercial": False,
            "integration_mode": "external_process_only",
            "execution_mode": "external_process",
            "executable": sys.executable,
            "argv": [f"{{input_dir}}/{script_name}", "{output_dir}"],
            "inputs": {script_name: script_name},
            "output_allowlist": list(outputs),
            "timeout_seconds": timeout,
            "max_stdout_bytes": 1024,
            "max_stderr_bytes": 1024,
            "max_file_bytes": 1024 * 1024,
            "max_total_output_bytes": 2 * 1024 * 1024,
            "allow_degradation": False,
        }
        plan.update(overrides)
        return plan

    def _approval(self, plan: dict, *, ttl: int = 300, payload_hash: str | None = None) -> dict:
        ticket = self.queue.enqueue(
            "isolated video execution",
            {"video_execution_plan": plan},
            require_approval=True,
            recovery_policy="manual",
        )
        credential = self.queue.issue_approval_credential(
            ticket["id"],
            issuer="human:video-reviewer",
            source="commander-video-executor",
            confirmation="APPROVE",
            ttl_seconds=ttl,
            payload_hash=payload_hash if payload_hash is not None else _plan_hash(plan),
        )
        return {"task_id": ticket["id"], "credential": credential}

    def _started_marker_exists(self) -> bool:
        return any(self.work_root.rglob("started.marker"))

    def test_normal_run_collects_only_allowlisted_artifacts_and_sha256(self):
        self._write_script(
            "render.py",
            "from pathlib import Path\nimport sys\nout=Path(sys.argv[1])\n"
            "(out/'result.txt').write_bytes(b'hello')\n"
            "(out/'unlisted.txt').write_bytes(b'ignore me')\n",
        )
        plan = self._plan("render.py", outputs=("result.txt",))
        adapter = self._require_adapter()
        result = adapter.run(plan, approval=self._approval(plan))

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["artifacts"], [{
            "path": "result.txt",
            "bytes": 5,
            "sha256": hashlib.sha256(b"hello").hexdigest(),
        }])
        self.assertTrue(Path(result["run_dir"]).is_dir())
        self.assertTrue(self.queue.verify_event_chain(result["task_id"])["valid"])
        event_types = [event["event_type"] for event in self.queue.events(result["task_id"], limit=50)]
        self.assertIn("video.external_execution_started", event_types)
        self.assertIn("video.external_execution_completed", event_types)

        adapter.cleanup(result["run_id"])
        self.assertFalse(Path(result["run_dir"]).exists())

    def test_no_approval_does_not_start_the_external_process(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py")
        result = self._require_adapter().run(plan, approval={})
        self.assertEqual(result["status"], "blocked_approval")
        self.assertFalse(self._started_marker_exists())

    def test_expired_approval_does_not_start_the_external_process(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py")
        approval = self._approval(plan, ttl=1)
        time.sleep(1.1)
        result = self._require_adapter().run(plan, approval=approval)
        self.assertEqual(result["status"], "blocked_approval")
        self.assertFalse(self._started_marker_exists())

    def test_revoked_approval_does_not_start_the_external_process(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py")
        approval = self._approval(plan)
        self.queue.record_human_decision(
            approval["task_id"], decision="rejected", actor="human:video-reviewer",
            confirmation="REJECT", source="revoked-before-run", payload_hash=_plan_hash(plan),
        )
        result = self._require_adapter().run(plan, approval=approval)
        self.assertEqual(result["status"], "blocked_approval")
        self.assertFalse(self._started_marker_exists())

    def test_payload_hash_mismatch_does_not_start_the_external_process(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py")
        approval = self._approval(plan, payload_hash="f" * 64)
        result = self._require_adapter().run(plan, approval=approval)
        self.assertEqual(result["status"], "blocked_approval")
        self.assertFalse(self._started_marker_exists())

    def test_commander_cancellation_completes_process_and_staging_cleanup(self):
        import threading

        self._write_script("cancel.py", "import time\ntime.sleep(30)\n")
        plan = self._plan("cancel.py", timeout=20)
        cancel_event = threading.Event()
        timer = threading.Timer(1.0, cancel_event.set)
        timer.start()
        try:
            result = self._require_adapter().run(
                plan, approval=self._approval(plan), cancel_event=cancel_event,
            )
        finally:
            timer.join()
        self.assertEqual(result["status"], "cancelled", result)
        self.assertTrue(result["tree_cleanup_verified"], result)
        self.assertEqual(list(self.work_root.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows-specific recycled parent PID regression")
    def test_commander_cancellation_ignores_older_orphan_with_recycled_parent_pid(self):
        import ctypes
        import threading
        from unittest import mock
        import muse.video_isolated_executor as executor_mod

        real_windll = ctypes.WinDLL
        orphan_pid = os.getpid()
        spawned_child_pids: list[int] = []

        from muse import windows_appcontainer as appc_mod
        real_launch = appc_mod.launch_appcontainer_process

        def tracking_launch(*args, **kwargs):
            proc, job, appc, tool_dir = real_launch(*args, **kwargs)
            spawned_child_pids.append(proc.pid)
            return proc, job, appc, tool_dir

        class Kernel32Proxy:
            def __init__(self, inner):
                self._inner = inner
                self._next = inner.Process32NextW

                def patched_next(snapshot, entry_ptr):
                    ok = self._next(snapshot, entry_ptr)
                    if ok and spawned_child_pids:
                        entry = getattr(entry_ptr, "_obj", None) or entry_ptr.contents
                        if int(entry.th32ProcessID) == orphan_pid:
                            entry.th32ParentProcessID = spawned_child_pids[-1]
                    return ok

                self._patched_next = patched_next

            def __getattr__(self, name):
                if name == "Process32NextW":
                    return self._patched_next
                return getattr(self._inner, name)

        def patched_windll(name, *args, **kwargs):
            dll = real_windll(name, *args, **kwargs)
            if str(name).lower() == "kernel32":
                return Kernel32Proxy(dll)
            return dll

        self._write_script("cancel_pid_reuse.py", "import time\ntime.sleep(30)\n")
        plan = self._plan("cancel_pid_reuse.py", timeout=20)
        cancel_event = threading.Event()
        timer = threading.Timer(0.8, cancel_event.set)
        timer.start()
        try:
            with (
                mock.patch.object(appc_mod, "launch_appcontainer_process", side_effect=tracking_launch),
                mock.patch.object(executor_mod.ctypes, "WinDLL", side_effect=patched_windll),
            ):
                result = self._require_adapter().run(
                    plan, approval=self._approval(plan), cancel_event=cancel_event,
                )
        finally:
            timer.join()
        self.assertEqual(result["status"], "cancelled", result)
        self.assertTrue(result["tree_cleanup_verified"], result)
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_wait_windows_pids_exited_handles_transient_teardown_and_fails_closed(self):
        from unittest import mock
        import muse.video_isolated_executor as executor_mod

        wait_fn = getattr(executor_mod, "_wait_windows_pids_exited", None)
        self.assertIsNotNone(wait_fn, "_wait_windows_pids_exited helper must exist")
        states = iter([True, True, False])
        with mock.patch.object(executor_mod, "_windows_pid_is_running", side_effect=lambda _pid: next(states)):
            self.assertTrue(wait_fn([4242], timeout_seconds=0.5, poll_interval=0.01))
        with mock.patch.object(executor_mod, "_windows_pid_is_running", return_value=True):
            self.assertFalse(wait_fn([4242], timeout_seconds=0.05, poll_interval=0.01))

    def test_timeout_kills_child_and_grandchild_processes(self):
        child_source = (
            "import subprocess,sys,time\n"
            "grandchild='import os,time; print(\\\"GRANDCHILD_PID=\\\"+str(os.getpid()),flush=True); time.sleep(30)'\n"
            "p=subprocess.Popen([sys.executable,'-c',grandchild])\n"
            "print('GRANDCHILD_PID='+str(p.pid),flush=True)\n"
            "time.sleep(30)\n"
        )
        source = (
            "import subprocess,sys,time\n"
            f"child={child_source!r}\n"
            "p=subprocess.Popen([sys.executable,'-c',child],stdout=sys.stdout,stderr=sys.stderr)\n"
            "print('CHILD_PID='+str(p.pid),flush=True)\n"
            "time.sleep(30)\n"
        )
        self._write_script("tree.py", source)
        plan = self._plan("tree.py", timeout=2)
        result = self._require_adapter().run(plan, approval=self._approval(plan))

        self.assertEqual(result["status"], "timed_out")
        self.assertTrue(result["tree_cleanup_verified"])
        pids = [int(value) for value in re.findall(r"(?:CHILD|GRANDCHILD)_PID=(\d+)", result["stdout"])]
        self.assertGreaterEqual(len(set(pids)), 2, result["stdout"])
        time.sleep(0.2)
        self.assertFalse(any(_pid_is_running(pid) for pid in set(pids)))

    def test_stdout_and_stderr_are_bounded_and_report_truncation(self):
        self._write_script(
            "chatty.py",
            "import sys\nsys.stdout.write('O'*4096); sys.stderr.write('E'*4096)\n",
        )
        plan = self._plan("chatty.py", max_stdout_bytes=64, max_stderr_bytes=64, outputs=())
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "completed")
        self.assertLessEqual(len(result["stdout"].encode("utf-8")), 64)
        self.assertLessEqual(len(result["stderr"].encode("utf-8")), 64)
        self.assertTrue(result["stdout_truncated"])
        self.assertTrue(result["stderr_truncated"])

    def test_oversized_output_is_rejected_and_staging_is_removed(self):
        self._write_script(
            "large.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'large.bin').write_bytes(b'x'*32)\n",
        )
        plan = self._plan("large.py", outputs=("large.bin",), max_file_bytes=8)
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "output_limit_exceeded")
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_path_traversal_is_rejected_before_process_start(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py")
        plan["inputs"] = {"../outside.py": "marker.py"}
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "blocked_plan")
        self.assertFalse(self._started_marker_exists())

    def test_symlink_input_escape_is_rejected_or_explicitly_skipped(self):
        outside = self.root.parent / (self.root.name + "-outside.py")
        outside.write_text("print('outside')", encoding="utf-8")
        link = self.root / "linked.py"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError) as exc:
            outside.unlink(missing_ok=True)
            self.skipTest(f"Windows symlink creation unavailable: {type(exc).__name__}: {exc}")
        try:
            plan = self._plan("linked.py")
            result = self._require_adapter().run(plan, approval=self._approval(plan))
            self.assertEqual(result["status"], "blocked_plan")
            self.assertFalse(self._started_marker_exists())
        finally:
            outside.unlink(missing_ok=True)

    def test_total_output_size_limit_is_enforced_across_allowlisted_files(self):
        self._write_script(
            "total.py",
            "from pathlib import Path\nimport sys\n"
            "out=Path(sys.argv[1])\n(out/'a.bin').write_bytes(b'a'*6)\n(out/'b.bin').write_bytes(b'b'*6)\n",
        )
        plan = self._plan(
            "total.py", outputs=("a.bin", "b.bin"),
            max_file_bytes=8, max_total_output_bytes=10,
        )
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "output_limit_exceeded", result)
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_streaming_output_growth_is_stopped_at_total_output_limit(self):
        self._write_script(
            "streaming.py",
            "from pathlib import Path\nimport sys,time\n"
            "p=Path(sys.argv[1])/'stream.bin'\n"
            "with p.open('wb') as f:\n"
            "    for _ in range(100):\n"
            "        f.write(b'x'*65536); f.flush(); time.sleep(0.02)\n",
        )
        plan = self._plan(
            "streaming.py", outputs=("stream.bin",), timeout=10,
            max_file_bytes=1024 * 1024, max_total_output_bytes=128 * 1024,
        )
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "output_limit_exceeded", result)
        self.assertTrue(result["tree_cleanup_verified"])
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_output_symlink_escape_is_rejected_or_explicitly_skipped(self):
        outside = self.root / "outside.txt"
        outside.write_text("do not alter", encoding="utf-8")
        probe = self.root / "probe-link.txt"
        try:
            probe.symlink_to(outside)
            probe.unlink()
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Windows symlink creation unavailable: {type(exc).__name__}: {exc}")
        self._write_script(
            "symlink_output.py",
            "from pathlib import Path\nimport sys\n"
            "Path(sys.argv[1], 'escape.txt').symlink_to(Path(sys.argv[2]))\n",
        )
        plan = self._plan("symlink_output.py", outputs=("escape.txt",))
        plan["argv"].append(str(outside))
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        if os.name == "nt" and result["status"] == "failed" and "WinError 1314" in result.get("stderr", ""):
            # AppContainer correctly denies the child symlink privilege; no link was created.
            self.assertTrue(result["tree_cleanup_verified"], result)
            self.assertEqual(result["artifacts"], [])
            self.assertEqual(outside.read_text(encoding="utf-8"), "do not alter")
            self.assertEqual(list(self.work_root.iterdir()), [])
            return
        self.assertEqual(result["status"], "validation_failed", result)
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(outside.read_text(encoding="utf-8"), "do not alter")
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_child_environment_excludes_parent_secrets_and_tokens(self):
        self._write_script(
            "environment.py",
            "from pathlib import Path\nimport json,os,sys\n"
            "(Path(sys.argv[1])/'env.json').write_text(json.dumps(sorted(os.environ)))\n",
        )
        names = ("OPENAI_API_KEY", "GOOGLE_API_KEY", "AWS_SECRET_ACCESS_KEY", "MUSE_TEST_SECRET")
        previous = {name: os.environ.get(name) for name in names}
        try:
            for name in names:
                os.environ[name] = "test-only-not-a-real-secret"
            plan = self._plan("environment.py", outputs=("env.json",))
            result = self._require_adapter().run(plan, approval=self._approval(plan))
            self.assertEqual(result["status"], "completed")
            env_keys = json.loads((Path(result["run_dir"]) / "output" / "env.json").read_text())
            self.assertTrue(set(names).isdisjoint(env_keys))
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_nonzero_exit_and_crash_never_leave_partial_artifacts(self):
        for name, ending in (("nonzero.py", "sys.exit(7)"), ("crash.py", "os._exit(9)")):
            with self.subTest(name=name):
                self._write_script(
                    name,
                    "from pathlib import Path\nimport os,sys\n"
                    "(Path(sys.argv[1])/'partial.mp4').write_bytes(b'partial')\n"
                    + ending + "\n",
                )
                plan = self._plan(name, outputs=("partial.mp4",))
                result = self._require_adapter().run(plan, approval=self._approval(plan))
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["artifacts"], [])
                self.assertEqual(list(self.work_root.iterdir()), [])

    def test_agpl_adapter_is_never_allowed_in_process(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan("marker.py", upstream_id="openmontage", reviewed_commit="2e003e65fa99a0f329478a2c1cdcf26bc481933a", license="AGPL-3.0", integration_mode="in_process")
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertIn(result["status"], {"blocked_plan", "blocked_license"})
        self.assertFalse(self._started_marker_exists())

    def test_commercial_anything2explainer_without_signed_authorization_is_blocked(self):
        self._write_script(
            "marker.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'started.marker').write_text('started')\n",
        )
        plan = self._plan(
            "marker.py", upstream_id="anything2explainer",
            reviewed_commit="e0b41732ec387a886de88acee491e67f1d0e3a10",
            license="PolyForm Noncommercial 1.0.0", commercial=True,
        )
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "blocked_license")
        self.assertFalse(self._started_marker_exists())

    def test_fallback_is_not_run_when_plan_does_not_authorize_degradation(self):
        self._write_script("primary.py", "import sys\nsys.exit(7)\n")
        self._write_script(
            "fallback.py",
            "from pathlib import Path\nimport sys\n"
            "print('FALLBACK_STARTED',flush=True)\n"
            "(Path(sys.argv[1])/'fallback.txt').write_text('fallback')\n",
        )
        plan = self._plan("primary.py", outputs=())
        plan["inputs"]["fallback.py"] = "fallback.py"
        plan["fallback"] = {
            "adapter_id": "muse-ffmpeg",
            "executable": sys.executable,
            "argv": ["{input_dir}/fallback.py", "{output_dir}"],
            "output_allowlist": ["fallback.txt"],
            "timeout_seconds": 5,
        }
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("FALLBACK_STARTED", result["stdout"])
        self.assertEqual(list(self.work_root.iterdir()), [])

    def test_approved_degradation_runs_only_the_nested_ffmpeg_fallback(self):
        self._write_script("primary.py", "import sys\nsys.exit(7)\n")
        self._write_script(
            "fallback.py",
            "from pathlib import Path\nimport sys\n"
            "(Path(sys.argv[1])/'fallback.txt').write_text('fallback')\n",
        )
        plan = self._plan("primary.py", outputs=())
        plan["inputs"]["fallback.py"] = "fallback.py"
        plan["allow_degradation"] = True
        plan["fallback"] = {
            "adapter_id": "muse-ffmpeg",
            "executable": sys.executable,
            "argv": ["{input_dir}/fallback.py", "{output_dir}"],
            "output_allowlist": ["fallback.txt"],
            "timeout_seconds": 5,
        }
        result = self._require_adapter().run(plan, approval=self._approval(plan))
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["degraded_from"], "failed")
        self.assertEqual(result["artifacts"][0]["path"], "fallback.txt")
        self.assertEqual(result["artifacts"][0]["sha256"], hashlib.sha256(b"fallback").hexdigest())


class VideoIsolatedExecutorPresenceTests(unittest.TestCase):
    def test_registry_accepts_the_isolated_executor_contract(self):
        from muse.video_capability_registry import VideoCapabilityRegistry

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "staging").mkdir()
            database = root / "tasks.sqlite3"
            with TaskQueue(database):
                pass
            adapter = IsolatedVideoCapabilityAdapter(
                workspace_root=root, task_database=database, work_root=root / "staging",
                adapter_id="registry-isolated", version="1.0.0", executable=sys.executable,
            )
            registry = VideoCapabilityRegistry()
            descriptor = registry.register(adapter)
            self.assertEqual(descriptor.adapter_id, "registry-isolated")
            self.assertEqual(descriptor.isolation, "external_process")
            self.assertEqual(registry.health()["registry-isolated"]["status"], "healthy")

    def test_pinned_upstream_commit_mismatch_is_blocked_before_launch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "staging").mkdir()
            database = root / "tasks.sqlite3"
            with TaskQueue(database):
                pass
            marker = root / "started.marker"
            script = root / "marker.py"
            script.write_text(
                "from pathlib import Path\\nimport sys\\nPath(sys.argv[1]).write_text('started')\\n",
                encoding="utf-8",
            )
            adapter = IsolatedVideoCapabilityAdapter(
                workspace_root=root, task_database=database, work_root=root / "staging",
                adapter_id="stub-adapter", version="test", executable=sys.executable,
            )
            plan = {
                "schema_version": 1, "adapter_id": "stub-adapter", "upstream_id": "ffmpeg-skill",
                "reviewed_commit": "0" * 40, "license": "MIT", "commercial": False,
                "integration_mode": "external_process_only", "execution_mode": "external_process",
                "executable": sys.executable, "argv": ["{input_dir}/marker.py", "{output_dir}", str(marker)],
                "inputs": {"marker.py": "marker.py"}, "output_allowlist": [], "timeout_seconds": 5,
            }
            result = adapter.run(plan, approval={})
            self.assertEqual(result["status"], "blocked_plan")
            self.assertFalse(marker.exists())

    def test_isolated_executor_module_is_available(self):
        self.assertIsNotNone(
            IsolatedVideoCapabilityAdapter,
            "the isolated external-process video capability adapter must exist",
        )


if __name__ == "__main__":
    unittest.main()
