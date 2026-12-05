from __future__ import annotations

import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from muse.ffmpeg_skill import execute_sandboxed_media_job
from muse.ffmpeg_skill_sandbox import _redact, _run_bounded, execute_ffmpeg_sandboxed


class FFmpegSkillSandboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = shutil.which("ffmpeg")
        cls.ffprobe = shutil.which("ffprobe")
        if not cls.ffmpeg or not cls.ffprobe:
            raise unittest.SkipTest("local FFmpeg/FFprobe binaries are required for real MP4 E2E")

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.inputs = self.root / "inputs"
        self.outputs = self.root / "outputs"
        self.inputs.mkdir()
        self.outputs.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def _make_fixture(self, *, duration="3"):
        source = self.inputs / "source.mp4"
        command = [
            self.ffmpeg, "-hide_banner", "-nostdin", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", duration, "-c:v", "libx264", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
            "-shortest", str(source),
        ]
        subprocess.run(command, capture_output=True, timeout=30, check=True)
        (self.inputs / "captions.srt").write_text(
            "1\n00:00:00,000 --> 00:00:02,000\nMuse sandbox test subtitle\n",
            encoding="utf-8",
        )
        return source

    def test_real_mp4_cut_transcode_subtitle_and_ffprobe_audio_loudness(self):
        source = self._make_fixture()
        result = execute_sandboxed_media_job(
            workspace_root=self.root,
            allowed_input_roots=[self.inputs],
            output_root=self.outputs,
            input_path=source,
            output_name="deliverable.mp4",
            operation="cut",
            start_seconds=0.25,
            end_seconds=2.25,
            subtitle_path=self.inputs / "captions.srt",
            ffmpeg_path=self.ffmpeg,
            ffprobe_path=self.ffprobe,
            timeout_seconds=30,
            cpu_rate_percent=50,
            memory_limit_bytes=1024 * 1024 * 1024,
        )
        output = self.outputs / "deliverable.mp4"
        self.assertEqual(result["status"], "completed", result)
        self.assertTrue(output.is_file())
        self.assertEqual(result["probe"]["video"]["codec"], "h264")
        self.assertEqual((result["probe"]["video"]["width"], result["probe"]["video"]["height"]), (320, 240))
        self.assertIn("aac", [row["codec"] for row in result["probe"]["audio"]])
        self.assertGreaterEqual(result["probe"]["duration_seconds"], 1.9)
        self.assertLessEqual(result["probe"]["duration_seconds"], 2.1)
        self.assertGreaterEqual(result["probe"]["subtitle_stream_count"], 1)
        self.assertIsInstance(result["audio_loudness_lufs"], float)
        self.assertIn("-protocol_whitelist", result["command_preview"])
        self.assertEqual(result["protocol_whitelist"], ["file"])
        self.assertTrue({"http", "https", "tcp", "udp", "rtmp"}.isdisjoint(result["protocol_whitelist"]))
        self.assertEqual(result["resources"]["memory_limit_bytes"], 1024 * 1024 * 1024)
        if os.name == "nt":
            self.assertTrue(result["resources"]["windows_job_object"])
            self.assertTrue(result["resources"]["ffmpeg"]["windows_job_object"])
            self.assertTrue(result["resources"]["ffprobe"]["windows_job_object"])
            self.assertTrue(result["resources"]["loudness"]["windows_job_object"])
            self.assertTrue(result["resources"]["ffmpeg"]["job_object_config_verified"])
            self.assertTrue(result["resources"]["ffprobe"]["job_object_config_verified"])
            self.assertTrue(result["resources"]["loudness"]["job_object_config_verified"])
            self.assertEqual(result["resources"]["cpu_rate_percent"], 50)
            self.assertTrue(result["resources"]["windows_appcontainer"])
            self.assertTrue(result["resources"]["filesystem_isolated"])
            self.assertTrue(result["resources"]["network_isolated"])
            self.assertTrue(result["resources"]["suspended_start"])
            self.assertEqual(result["resources"]["resume_previous_suspend_count"], 1)
            self.assertEqual(result["resources"]["active_process_limit"], 1)
            self.assertTrue(result["resources"]["job_object_closed"])
            self.assertTrue(result["resources"]["appcontainer_profile_deleted"])
        self.assertTrue(result["temporary_files_cleaned"])
        self.assertFalse(any((self.outputs / ".muse-ffmpeg-jobs").iterdir()))

    def test_log_redaction_removes_workspace_paths_and_secret_values(self):
        sample = f"input={self.root}\\\\ api_key=not-a-real-secret Bearer abc.def.ghi"
        cleaned = _redact(sample, (self.root,))
        self.assertNotIn(str(self.root), cleaned)
        self.assertNotIn("not-a-real-secret", cleaned)
        self.assertNotIn("abc.def.ghi", cleaned)
        self.assertIn("<REDACTED>", cleaned)

    def test_input_path_outside_whitelist_is_rejected(self):
        outside = self.root / "outside.mp4"
        outside.write_bytes(b"not media")
        with self.assertRaisesRegex(ValueError, "allowlist"):
            execute_ffmpeg_sandboxed(
                workspace_root=self.root, allowed_input_roots=[self.inputs],
                output_root=self.outputs, input_path=outside, output_name="x.mp4",
                ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
            )

    def test_output_file_size_limit_prevents_publication(self):
        source = self._make_fixture(duration="2")
        with self.assertRaisesRegex(RuntimeError, "file-size limit"):
            execute_ffmpeg_sandboxed(
                workspace_root=self.root, allowed_input_roots=[self.inputs],
                output_root=self.outputs, input_path=source, output_name="oversized.mp4",
                ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
                max_output_bytes=1024, timeout_seconds=30,
            )
        self.assertFalse((self.outputs / "oversized.mp4").exists())
        jobs = self.outputs / ".muse-ffmpeg-jobs"
        self.assertFalse(jobs.exists() and any(jobs.iterdir()))

    def test_output_traversal_and_invalid_operation_are_rejected(self):
        source = self._make_fixture(duration="1")
        with self.assertRaisesRegex(ValueError, "relative|output"):
            execute_ffmpeg_sandboxed(
                workspace_root=self.root, allowed_input_roots=[self.inputs],
                output_root=self.outputs, input_path=source, output_name="../escape.mp4",
                ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
            )
        with self.assertRaisesRegex(ValueError, "operation"):
            execute_ffmpeg_sandboxed(
                workspace_root=self.root, allowed_input_roots=[self.inputs],
                output_root=self.outputs, input_path=source, output_name="x.mp4",
                operation="shell", ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
            )

    def test_realtime_input_times_out_and_removes_staging(self):
        source = self._make_fixture(duration="4")
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            execute_ffmpeg_sandboxed(
                workspace_root=self.root, allowed_input_roots=[self.inputs],
                output_root=self.outputs, input_path=source, output_name="timeout.mp4",
                operation="transcode", realtime_input=True,
                ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
                timeout_seconds=1,
            )
        self.assertFalse((self.outputs / "timeout.mp4").exists())
        jobs = self.outputs / ".muse-ffmpeg-jobs"
        self.assertFalse(jobs.exists() and any(jobs.iterdir()))


    @unittest.skipUnless(os.name == "nt", "Windows AppContainer enforcement requires Windows")
    def test_windows_appcontainer_filesystem_isolation_and_disabled_control(self):
        source = self._make_fixture()
        sandbox = self.outputs / "appcontainer-filesystem-probe"
        sandbox.mkdir()
        staged = sandbox / "staged.mp4"
        shutil.copyfile(source, staged)
        common = {
            "cwd": sandbox,
            "sandbox": sandbox,
            "timeout_seconds": 15,
            "cpu_rate_percent": 50,
            "memory_limit_bytes": 512 * 1024 * 1024,
            "roots": (self.root, sandbox),
            "capture_stdout": True,
        }
        staged_code, _, _, isolated = _run_bounded(
            [self.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(staged)],
            label="appcontainer_staged_probe", windows_isolation=True, **common,
        )
        self.assertEqual(staged_code, 0, "AppContainer must read explicitly staged input")
        self.assertTrue(isolated["windows_appcontainer"])
        self.assertTrue(isolated["filesystem_isolated"])
        external_code, _, external_error, _ = _run_bounded(
            [self.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(source)],
            label="appcontainer_external_probe", windows_isolation=True, **common,
        )
        self.assertNotEqual(external_code, 0, "AppContainer unexpectedly read a workspace file outside its staging root")
        self.assertRegex(external_error.lower(), r"denied|access|permission|error opening")
        control_code, _, _, control = _run_bounded(
            [self.ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(source)],
            label="appcontainer_disabled_control", windows_isolation=False, **common,
        )
        self.assertEqual(control_code, 0, "disabled-isolation control must read the same workspace file")
        self.assertFalse(control["windows_appcontainer"])

    @unittest.skipUnless(os.name == "nt", "Windows AppContainer enforcement requires Windows")
    def test_windows_appcontainer_blocks_loopback_network_with_disabled_control(self):
        source = self._make_fixture()
        handler = lambda *args, **kwargs: http.server.SimpleHTTPRequestHandler(
            *args, directory=str(self.inputs), **kwargs
        )
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        sandbox = self.outputs / "appcontainer-network-probe"
        sandbox.mkdir()
        common = {
            "cwd": sandbox,
            "sandbox": sandbox,
            "timeout_seconds": 10,
            "cpu_rate_percent": 50,
            "memory_limit_bytes": 512 * 1024 * 1024,
            "roots": (self.root, sandbox),
        }
        url = f"http://127.0.0.1:{server.server_port}/source.mp4"
        argv = [self.ffprobe, "-protocol_whitelist", "file,http,tcp", "-v", "error", "-show_entries", "format=duration", "-of", "json", url]
        try:
            isolated_code, _, _, isolated = _run_bounded(
                argv, label="appcontainer_network_probe", windows_isolation=True, **common,
            )
            self.assertNotEqual(isolated_code, 0, "AppContainer unexpectedly connected to a loopback HTTP server")
            self.assertTrue(isolated["network_isolated"])
            control_code, _, _, control = _run_bounded(
                argv, label="appcontainer_network_disabled_control", windows_isolation=False, **common,
            )
            self.assertEqual(control_code, 0, "disabled-isolation control must reach the loopback server")
            self.assertFalse(control["network_isolated"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    @unittest.skipUnless(os.name == "nt", "Windows Job Object enforcement requires Windows")
    def test_windows_job_object_active_process_limit_blocks_child_creation(self):
        sandbox = self.outputs / "job-process-limit-probe"
        sandbox.mkdir()
        child = sandbox / "child.cmd"
        child.write_text('@echo off\necho child>"%~dp0child.marker"\nexit /b 0\n', encoding="utf-8")
        parent = sandbox / "parent.cmd"
        parent.write_text(
            '@echo off\nstart /wait "" "%SystemRoot%\\System32\\cmd.exe" /d /c call "%~dp0child.cmd"\nexit /b 0\n',
            encoding="utf-8",
        )
        common = {
            "cwd": sandbox,
            "sandbox": sandbox,
            "timeout_seconds": 15,
            "cpu_rate_percent": 50,
            "memory_limit_bytes": 512 * 1024 * 1024,
            "roots": (self.root, sandbox),
        }
        cmd = str(Path(os.environ.get("SystemRoot", r"C:\\Windows")) / "System32" / "cmd.exe")
        limited_code, _, _, limited = _run_bounded(
            [cmd, "/d", "/c", str(parent)], label="job_process_limit_one",
            windows_isolation=False, active_process_limit=1, **common,
        )
        self.assertEqual(limited["active_process_limit"], 1)
        self.assertFalse((sandbox / "child.marker").exists(), "Job Object active-process limit did not block a second process")
        control_code, _, control_error, control = _run_bounded(
            [cmd, "/d", "/c", str(parent)], label="job_process_limit_two_control",
            windows_isolation=False, active_process_limit=2, **common,
        )
        self.assertEqual(control["active_process_limit"], 2)
        self.assertEqual(control_code, 0, control_error)
        self.assertTrue((sandbox / "child.marker").is_file(), "two-process control failed to create its child")

    @unittest.skipUnless(os.name == "nt", "Windows Job Object enforcement requires Windows")
    def test_windows_job_object_memory_limit_blocks_allocation_with_control(self):
        sandbox = self.outputs / "job-memory-limit-probe"
        sandbox.mkdir()
        script = sandbox / "allocate.py"
        script.write_text(
            """import pathlib, sys
size = int(sys.argv[2])
buffer = bytearray(size)
for offset in range(0, size, 4096):
    buffer[offset] = 1
pathlib.Path(sys.argv[1]).write_text("allocated")
""",
            encoding="utf-8",
        )
        common = {
            "cwd": sandbox,
            "sandbox": sandbox,
            "timeout_seconds": 20,
            "cpu_rate_percent": 100,
            "roots": (self.root, sandbox),
        }
        limited_marker = sandbox / "limited.marker"
        limited_code, _, _, limited = _run_bounded(
            [sys.executable, str(script), str(limited_marker), str(128 * 1024 * 1024)],
            label="job_memory_limited", memory_limit_bytes=64 * 1024 * 1024,
            windows_isolation=False, **common,
        )
        self.assertTrue(limited["job_object_config_verified"])
        self.assertNotEqual(limited_code, 0, "64 MiB Job Object limit did not stop a 128 MiB allocation")
        self.assertFalse(limited_marker.exists())
        control_marker = sandbox / "control.marker"
        control_code, _, control_error, control = _run_bounded(
            [sys.executable, str(script), str(control_marker), str(128 * 1024 * 1024)],
            label="job_memory_control", memory_limit_bytes=512 * 1024 * 1024,
            windows_isolation=False, **common,
        )
        self.assertTrue(control["job_object_config_verified"])
        self.assertEqual(control_code, 0, control_error)
        self.assertTrue(control_marker.is_file())

    @unittest.skipUnless(os.name == "nt", "Windows Job Object enforcement requires Windows")
    def test_windows_job_object_cpu_hard_cap_throttles_cpu_pressure_with_control(self):
        sandbox = self.outputs / "job-cpu-limit-probe"
        sandbox.mkdir()
        script = sandbox / "cpu_probe.py"
        script.write_text(
            """import concurrent.futures, hashlib, os, pathlib, sys, threading, time
workers = max(2, min(16, os.cpu_count() or 2))
data = b"x" * (2 * 1024 * 1024)
stop = threading.Event()
def work():
    while not stop.is_set():
        hashlib.sha256(data).digest()
cpu_start = time.process_time()
wall_start = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
    futures = [pool.submit(work) for _ in range(workers)]
    time.sleep(3)
    stop.set()
    [future.result() for future in futures]
ratio = (time.process_time() - cpu_start) / (time.perf_counter() - wall_start)
pathlib.Path(sys.argv[1]).write_text(str(ratio))
""",
            encoding="utf-8",
        )
        common = {
            "cwd": sandbox,
            "sandbox": sandbox,
            "timeout_seconds": 20,
            "memory_limit_bytes": 512 * 1024 * 1024,
            "roots": (self.root, sandbox),
            "windows_isolation": False,
        }
        limited_path = sandbox / "limited-ratio.txt"
        limited_code, _, _, limited = _run_bounded(
            [sys.executable, str(script), str(limited_path)], label="job_cpu_limited",
            cpu_rate_percent=1, **common,
        )
        self.assertEqual(limited_code, 0)
        self.assertEqual(limited["cpu_rate_percent"], 1)
        control_path = sandbox / "control-ratio.txt"
        control_code, _, control_error, control = _run_bounded(
            [sys.executable, str(script), str(control_path)], label="job_cpu_control",
            cpu_rate_percent=100, **common,
        )
        self.assertEqual(control_code, 0, control_error)
        limited_ratio = float(limited_path.read_text(encoding="utf-8"))
        control_ratio = float(control_path.read_text(encoding="utf-8"))
        self.assertGreater(control_ratio, 0.1)
        self.assertLess(limited_ratio, control_ratio * 0.8)


    def test_output_root_outside_workspace_is_rejected_without_creating_it(self):
        source = self.inputs / "placeholder.mp4"
        source.write_bytes(b"not media; validation must reject the output root first")
        with tempfile.TemporaryDirectory() as outside:
            escaped = Path(outside) / "must-not-be-created"
            with self.assertRaisesRegex(ValueError, "inside workspace_root"):
                execute_ffmpeg_sandboxed(
                    workspace_root=self.root, allowed_input_roots=[self.inputs],
                    output_root=escaped, input_path=source, output_name="x.mp4",
                    ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
                )
            self.assertFalse(escaped.exists(), "rejected output_root was created outside workspace_root")

    def test_output_root_symlink_ancestor_is_rejected_without_creating_outside(self):
        source = self.inputs / "placeholder.mp4"
        source.write_bytes(b"not media; validation must reject the output root first")
        with tempfile.TemporaryDirectory() as outside:
            link = self.root / "output-link"
            try:
                link.symlink_to(Path(outside), target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"directory symlink creation is unavailable: {exc}")
            escaped = link / "must-not-be-created"
            with self.assertRaisesRegex(ValueError, "symlink|inside workspace_root"):
                execute_ffmpeg_sandboxed(
                    workspace_root=self.root, allowed_input_roots=[self.inputs],
                    output_root=escaped, input_path=source, output_name="x.mp4",
                    ffmpeg_path=self.ffmpeg, ffprobe_path=self.ffprobe,
                )
            self.assertFalse(
                (Path(outside) / "must-not-be-created").exists(),
                "rejected symlink output_root created a directory outside workspace_root",
            )

    def test_stage_python_runtime_resolves_venv_launcher_and_invalid_pyvenv_fails_closed(self):
        from muse.windows_appcontainer import stage_python_runtime

        fake_base = self.root / "fake-base-python"
        (fake_base / "Lib").mkdir(parents=True)
        (fake_base / "Lib" / "os.py").write_text("X = 1\n", encoding="utf-8")
        (fake_base / "python.exe").write_bytes(b"MZ-base-python")
        (fake_base / "python311.dll").write_bytes(b"MZ-dll")

        fake_venv = self.root / "fake-venv"
        (fake_venv / "Scripts").mkdir(parents=True)
        (fake_venv / "Scripts" / "python.exe").write_bytes(b"MZ-venv-launcher")
        (fake_venv / "Lib" / "site-packages").mkdir(parents=True)
        (fake_venv / "Lib" / "site-packages" / "demo_pkg.py").write_text("Y = 2\n", encoding="utf-8")
        (fake_venv / "pyvenv.cfg").write_text(f"home = {fake_base}\nversion = 3.11.9\n", encoding="utf-8")

        sandbox_no_site = self.root / "sandbox-no-site"
        sandbox_no_site.mkdir()
        staged_exe, runtime_dir = stage_python_runtime(
            fake_venv / "Scripts" / "python.exe", sandbox_no_site, include_site_packages=False,
        )
        self.assertEqual(staged_exe.read_bytes(), b"MZ-base-python")
        self.assertTrue((runtime_dir / "python311.dll").is_file())
        self.assertTrue((runtime_dir / "Lib" / "os.py").is_file())
        self.assertFalse((runtime_dir / "Lib" / "site-packages").exists())

        sandbox_with_site = self.root / "sandbox-with-site"
        sandbox_with_site.mkdir()
        _, runtime_with_site = stage_python_runtime(
            fake_venv / "Scripts" / "python.exe", sandbox_with_site, include_site_packages=True,
        )
        self.assertTrue((runtime_with_site / "Lib" / "site-packages" / "demo_pkg.py").is_file())

        broken_venv = self.root / "broken-venv"
        (broken_venv / "Scripts").mkdir(parents=True)
        (broken_venv / "Scripts" / "python.exe").write_bytes(b"MZ-broken")
        (broken_venv / "pyvenv.cfg").write_text(f"home = {self.root / 'missing-home'}\n", encoding="utf-8")
        sandbox_broken = self.root / "sandbox-broken"
        sandbox_broken.mkdir()
        with self.assertRaises(RuntimeError):
            stage_python_runtime(broken_venv / "Scripts" / "python.exe", sandbox_broken)


if __name__ == "__main__":
    unittest.main()
