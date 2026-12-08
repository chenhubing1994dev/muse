"""Constrained local FFmpeg/FFprobe runner for Muse-native media operations.

Uses argv lists only, an AppContainer-restricted per-run staging tree, protocol
allowlists, Job Object resource limits, bounded logs, probe verification and cleanup.
Windows children start suspended and enter their configured Job Object before resume.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Sequence


_LOG_LIMIT = 1024 * 1024
_MIN_MEMORY = 64 * 1024 * 1024


def _safe_relative(value: str, label: str) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError(f"{label} must be a non-empty relative path")
    if "\\" in value:
        raise ValueError(f"{label} must use platform-neutral path separators")
    path = Path(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError(f"{label} must be a safe relative path")
    if any(":" in part or part.endswith((" ", ".")) for part in path.parts):
        raise ValueError(f"{label} contains an unsafe path component")
    return path


def _is_reparse(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
        return bool(attributes & 0x400)
    except FileNotFoundError:
        return False


def _reject_links(path: Path, stop: Path) -> None:
    current = path
    while current != stop and current != current.parent:
        if _is_reparse(current):
            raise ValueError("symlink/reparse paths are not allowed")
        current = current.parent


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _resolve_tool(value: str | None, name: str) -> str:
    candidate = shutil.which(value or name)
    if not candidate:
        raise FileNotFoundError(f"{name} executable is unavailable")
    resolved = Path(candidate).resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"{name} executable is not a regular local file")
    return str(resolved)


def _redact(text: str, roots: Sequence[Path]) -> str:
    value = text
    for root in roots:
        value = value.replace(str(root), "<SANDBOX>")
        value = value.replace(str(root).replace("\\", "/"), "<SANDBOX>")
    value = re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[=:]\s*)[^\s,;]+", r"\1\2<REDACTED>", value)
    value = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~-]+", "Bearer <REDACTED>", value)
    return value[-12000:]



def _posix_limits(timeout_seconds: int, memory_limit_bytes: int):
    def apply():
        import resource
        cpu_seconds = max(1, int(math.ceil(timeout_seconds)))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
        # 64-bit Linux FFmpeg/libx264 reserves substantial virtual address space for shared
        # libraries and pthread stacks; clamp a generous RLIMIT_AS ceiling so pthread_create succeeds.
        as_limit = max(int(memory_limit_bytes) * 4, 4 * 1024 * 1024 * 1024)
        _, hard_as = resource.getrlimit(resource.RLIMIT_AS)
        if hard_as != resource.RLIM_INFINITY and as_limit > hard_as:
            as_limit = hard_as
        resource.setrlimit(resource.RLIMIT_AS, (as_limit, as_limit))
        resource.setrlimit(resource.RLIMIT_FSIZE, (512 * 1024 * 1024, 512 * 1024 * 1024))
        os.umask(0o077)
    return apply


def _run_bounded(
    argv: list[str], *, cwd: Path, sandbox: Path, timeout_seconds: int,
    cpu_rate_percent: int, memory_limit_bytes: int, roots: Sequence[Path],
    label: str, capture_stdout: bool = False,
    monitored_output: Path | None = None, max_output_bytes: int = 512 * 1024 * 1024,
    windows_isolation: bool = True, active_process_limit: int = 1,
) -> tuple[int, str, str, dict[str, Any]]:
    if not isinstance(argv, list) or not argv or any(not isinstance(x, str) or "\\x00" in x for x in argv):
        raise ValueError("command must be a non-empty argv array")
    stderr_path = sandbox / f"{label}.stderr.log"
    stdout_path = sandbox / f"{label}.stdout.json"
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    with stderr_path.open("wb") as stderr_file:
        stdout_file = stdout_path.open("wb") if capture_stdout else subprocess.DEVNULL
        process = None
        job = None
        appcontainer = None
        resources: dict[str, Any] = {
            "windows_job_object": False,
            "job_object_config_verified": False,
            "windows_appcontainer": False,
            "filesystem_isolated": False,
            "network_isolated": False,
            "suspended_start": False,
            "resume_previous_suspend_count": None,
            "active_process_limit": None,
            "job_object_closed": False,
            "appcontainer_profile_deleted": False,
            "sandbox_acl_removed": False,
            "cpu_rate_percent": cpu_rate_percent if os.name == "nt" else None,
            "posix_cpu_seconds": timeout_seconds if os.name != "nt" else None,
            "memory_limit_bytes": memory_limit_bytes,
        }
        kwargs: dict[str, Any] = {
            "cwd": str(cwd), "stdin": subprocess.DEVNULL, "stdout": stdout_file,
            "stderr": stderr_file, "shell": False, "env": {
                "PATH": os.pathsep.join(filter(None, (
                    str(Path(argv[0]).resolve().parent),
                    str(Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32"),
                ))),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "WINDIR": os.environ.get("WINDIR", ""),
                "TEMP": str(sandbox), "TMP": str(sandbox),
                "LANG": "C", "LC_ALL": "C",
            }, "creationflags": flags,
        }
        try:
            if os.name == "nt":
                from muse.windows_appcontainer import (
                    _resolve_python_runtime_source, _stage_executable, launch_appcontainer_process,
                )

                if windows_isolation:
                    staged_argv, tool_dir = _stage_executable(argv, sandbox)
                else:
                    staged_argv = list(argv)
                    first_exe = Path(argv[0]).resolve()
                    if first_exe.name.casefold() in {"python.exe", "pythonw.exe"}:
                        base_exe, _ = _resolve_python_runtime_source(first_exe)
                        staged_argv[0] = str(base_exe)
                        tool_dir = base_exe.parent
                    else:
                        tool_dir = first_exe.parent
                kwargs["env"]["PATH"] = os.pathsep.join((str(tool_dir), str(Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32")))
                process, job, appcontainer, _ = launch_appcontainer_process(
                    staged_argv, cwd=cwd, sandbox=sandbox, stdout_file=stdout_file,
                    stderr_file=stderr_file, env=kwargs["env"], cpu_rate_percent=cpu_rate_percent,
                    memory_limit_bytes=memory_limit_bytes, active_process_limit=active_process_limit,
                    appcontainer_enabled=windows_isolation,
                )
                resources.update({
                    "windows_job_object": True,
                    "job_object_config_verified": bool(job.config_verified),
                    "windows_appcontainer": windows_isolation,
                    "filesystem_isolated": windows_isolation,
                    "network_isolated": windows_isolation,
                    "suspended_start": True,
                    "resume_previous_suspend_count": process.resume_previous_suspend_count,
                    "active_process_limit": job.active_process_limit,
                })
            else:
                kwargs["start_new_session"] = True
                kwargs["preexec_fn"] = _posix_limits(timeout_seconds, memory_limit_bytes)
                process = subprocess.Popen(argv, **kwargs)
            deadline = time.monotonic() + timeout_seconds
            while process.poll() is None:
                if stderr_path.stat().st_size > _LOG_LIMIT or (capture_stdout and stdout_path.stat().st_size > _LOG_LIMIT):
                    raise RuntimeError("FFmpeg process exceeded the bounded log/output capture limit")
                if monitored_output is not None and monitored_output.exists() and monitored_output.stat().st_size > max_output_bytes:
                    raise RuntimeError("FFmpeg output exceeded the configured file-size limit")
                if time.monotonic() >= deadline:
                    if job is not None:
                        job.terminate()
                    elif os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                       capture_output=True, timeout=10, check=False)
                    else:
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
                    raise TimeoutError(f"{label} timed out")
                time.sleep(0.05)
            returncode = int(process.returncode or 0)
        except Exception:
            if process is not None and process.poll() is None:
                try:
                    if job is not None:
                        job.terminate()
                    elif os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                       capture_output=True, timeout=10, check=False)
                    else:
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                except Exception as cleanup_exc:
                    from muse.error_journal import record_suppressed_error
                    record_suppressed_error("ffmpeg_skill_sandbox.cleanup", cleanup_exc)
            raise
        finally:
            try:
                if job is not None:
                    job.close()
                    resources["job_object_closed"] = True
            finally:
                try:
                    if appcontainer is not None:
                        appcontainer.close()
                        resources["appcontainer_profile_deleted"] = True
                        resources["sandbox_acl_removed"] = appcontainer.acl_removed
                finally:
                    try:
                        if os.name == "nt" and process is not None and hasattr(process, "close"):
                            process.close()
                    finally:
                        if capture_stdout and hasattr(stdout_file, "close"):
                            stdout_file.close()
    stderr = stderr_path.read_text(encoding="utf-8", errors="replace") if stderr_path.exists() else ""
    stdout = stdout_path.read_text(encoding="utf-8", errors="replace") if capture_stdout and stdout_path.exists() else ""
    if stderr_path.stat().st_size > _LOG_LIMIT or (capture_stdout and stdout_path.stat().st_size > _LOG_LIMIT):
        raise RuntimeError("bounded process output limit exceeded")
    return returncode, _redact(stdout, roots), _redact(stderr, roots), resources


def execute_ffmpeg_sandboxed(
    *, workspace_root: str | Path, allowed_input_roots: Sequence[str | Path],
    output_root: str | Path, input_path: str | Path, output_name: str,
    operation: str = "transcode", start_seconds: float | None = None,
    end_seconds: float | None = None, subtitle_path: str | Path | None = None,
    ffmpeg_path: str | None = None, ffprobe_path: str | None = None,
    timeout_seconds: int = 300, cpu_rate_percent: int = 50,
    memory_limit_bytes: int = 1024 * 1024 * 1024, max_output_bytes: int = 512 * 1024 * 1024,
    realtime_input: bool = False,
) -> dict[str, Any]:
    """Transcode/cut one allowlisted local input; publish only after ffprobe + loudness QA."""
    if operation not in {"cut", "transcode"}:
        raise ValueError("operation must be cut or transcode")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 3600:
        raise ValueError("timeout_seconds must be between 1 and 3600")
    if isinstance(cpu_rate_percent, bool) or not isinstance(cpu_rate_percent, int) or not 1 <= cpu_rate_percent <= 100:
        raise ValueError("cpu_rate_percent must be between 1 and 100")
    if isinstance(memory_limit_bytes, bool) or not isinstance(memory_limit_bytes, int) or memory_limit_bytes < _MIN_MEMORY:
        raise ValueError("memory_limit_bytes must be at least 64 MiB")
    output_relative = _safe_relative(output_name, "output_name")
    if output_relative.suffix.casefold() != ".mp4":
        raise ValueError("output_name must end in .mp4")
    if isinstance(max_output_bytes, bool) or not isinstance(max_output_bytes, int) or max_output_bytes < 1024:
        raise ValueError("max_output_bytes must be at least 1024")
    if not isinstance(realtime_input, bool):
        raise ValueError("realtime_input must be boolean")
    root = Path(workspace_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("workspace_root must be a directory")
    out_root = Path(output_root)
    if not out_root.is_absolute():
        out_root = root / out_root
    # Normalize and validate the destination before mkdir: mkdir(parents=True) follows
    # existing symlink/reparse ancestors and could otherwise create directories outside
    # the workspace before the later containment check rejects the path.
    out_root = Path(os.path.abspath(out_root))
    _reject_links(out_root, root)
    resolved_out_root = out_root.resolve(strict=False)
    if not _inside(resolved_out_root, root):
        raise ValueError("output_root must be inside workspace_root")
    out_root = resolved_out_root
    out_root.mkdir(parents=True, exist_ok=True)
    _reject_links(out_root, root)
    out_root = out_root.resolve(strict=True)
    if not _inside(out_root, root):
        raise ValueError("output_root must be inside workspace_root")
    target = out_root / output_relative
    if not _inside(target.resolve(strict=False), out_root):
        raise ValueError("output path escapes output allowlist")
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    roots: list[Path] = []
    for item in allowed_input_roots:
        candidate = Path(item)
        if not candidate.is_absolute():
            candidate = root / candidate
        _reject_links(candidate, root)
        resolved = candidate.resolve(strict=True)
        if not resolved.is_dir() or not _inside(resolved, root):
            raise ValueError("input allowlist roots must be directories inside workspace_root")
        roots.append(resolved)
    source = Path(input_path)
    if not source.is_absolute():
        source = root / source
    _reject_links(source, root)
    source = source.resolve(strict=True)
    if not source.is_file() or not any(_inside(source, allowed) for allowed in roots):
        raise ValueError("input path is outside configured allowlist or not a regular file")
    subtitle = None
    if subtitle_path is not None:
        subtitle_candidate = Path(subtitle_path)
        if not subtitle_candidate.is_absolute():
            subtitle_candidate = root / subtitle_candidate
        _reject_links(subtitle_candidate, root)
        subtitle = subtitle_candidate.resolve(strict=True)
        if not subtitle.is_file() or not any(_inside(subtitle, allowed) for allowed in roots):
            raise ValueError("subtitle path is outside configured allowlist")
        if subtitle.suffix.casefold() != ".srt":
            raise ValueError("subtitle_path must be an allowlisted .srt file")
    if operation == "cut":
        if (isinstance(start_seconds, bool) or isinstance(end_seconds, bool)
                or not isinstance(start_seconds, (int, float)) or not isinstance(end_seconds, (int, float))
                or not math.isfinite(float(start_seconds)) or not math.isfinite(float(end_seconds))
                or start_seconds < 0 or end_seconds <= start_seconds):
            raise ValueError("cut requires finite increasing start_seconds/end_seconds")
    ffmpeg = _resolve_tool(ffmpeg_path, "ffmpeg")
    ffprobe = _resolve_tool(ffprobe_path, "ffprobe")
    jobs_root = out_root / ".muse-ffmpeg-jobs"
    _reject_links(jobs_root, out_root)
    if not _inside(jobs_root.resolve(strict=False), out_root):
        raise ValueError("temporary job root escapes output_root")
    jobs_root.mkdir(exist_ok=True)
    _reject_links(jobs_root, out_root)
    jobs_root = jobs_root.resolve(strict=True)
    if not _inside(jobs_root, out_root):
        raise ValueError("temporary job root escapes output_root")
    result: dict[str, Any]
    with tempfile.TemporaryDirectory(prefix="job-", dir=str(jobs_root)) as temp_name:
        sandbox = Path(temp_name).resolve(strict=True)
        input_dir = sandbox / "input"
        output_dir = sandbox / "output"
        input_dir.mkdir()
        output_dir.mkdir()
        staged_source = input_dir / ("source" + source.suffix)
        shutil.copyfile(source, staged_source)
        staged_subtitle = None
        if subtitle is not None:
            staged_subtitle = input_dir / "captions.srt"
            shutil.copyfile(subtitle, staged_subtitle)
        staged_output = output_dir / "verified.mp4"
        argv = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", "-filter_threads", "1", "-y"]
        if realtime_input:
            argv.append("-re")
        argv.extend(["-protocol_whitelist", "file", "-i", str(staged_source)])
        if staged_subtitle is not None:
            argv.extend(["-protocol_whitelist", "file", "-i", str(staged_subtitle)])
        if operation == "cut":
            argv.extend(["-ss", f"{float(start_seconds):.6f}", "-t", f"{float(end_seconds) - float(start_seconds):.6f}"])
        argv.extend(["-map", "0:v:0", "-map", "0:a:0?", "-dn"])
        if staged_subtitle is not None:
            argv.extend(["-map", "1:s:0", "-c:s", "mov_text"])
        else:
            argv.append("-sn")
        argv.extend([
            "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            "-f", "mp4", str(staged_output),
        ])
        resources: dict[str, Any] = {}
        try:
            code, _, stderr, resources = _run_bounded(
                argv, cwd=sandbox, sandbox=sandbox, timeout_seconds=timeout_seconds,
                cpu_rate_percent=cpu_rate_percent, memory_limit_bytes=memory_limit_bytes,
                roots=(root, sandbox), label="ffmpeg",
                monitored_output=staged_output, max_output_bytes=max_output_bytes,
            )
        except TimeoutError as exc:
            raise RuntimeError("FFmpeg timed out; temporary output discarded") from exc
        if code != 0 or not staged_output.is_file() or staged_output.stat().st_size <= 0:
            raise RuntimeError("FFmpeg failed: " + stderr[-1200:])
        if staged_output.stat().st_size > max_output_bytes:
            raise RuntimeError("FFmpeg output exceeded the configured file-size limit")
        probe_argv = [
            ffprobe, "-protocol_whitelist", "file", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
            "-of", "json", str(staged_output),
        ]
        code, probe_stdout, probe_stderr, probe_resources = _run_bounded(
            probe_argv, cwd=sandbox, sandbox=sandbox, timeout_seconds=min(timeout_seconds, 60),
            cpu_rate_percent=cpu_rate_percent, memory_limit_bytes=memory_limit_bytes,
            roots=(root, sandbox), label="ffprobe", capture_stdout=True,
        )
        if code != 0:
            raise RuntimeError("FFprobe failed: " + probe_stderr[-1200:])
        try:
            doc = json.loads(probe_stdout)
            streams = doc["streams"]
            fmt = doc.get("format", {})
            video = next(row for row in streams if row.get("codec_type") == "video")
            audio = [row for row in streams if row.get("codec_type") == "audio"]
            subtitles = [row for row in streams if row.get("codec_type") == "subtitle"]
            duration = float(fmt["duration"])
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("invalid duration")
        except (ValueError, KeyError, TypeError, StopIteration) as exc:
            raise RuntimeError("FFprobe returned incomplete media facts") from exc
        if video.get("codec_name") != "h264" or video.get("width") is None or video.get("height") is None:
            raise RuntimeError("FFprobe output codec/resolution verification failed")
        if staged_subtitle is not None and not subtitles:
            raise RuntimeError("FFprobe subtitle stream verification failed")
        if operation == "cut":
            expected = float(end_seconds) - float(start_seconds)
            if abs(duration - expected) > max(0.25, expected * 0.05):
                raise RuntimeError("FFprobe duration differs from requested cut range")
        loudness = None
        loudness_resources: dict[str, Any] | None = None
        if audio:
            loudness_argv = [
                ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "info",
                "-protocol_whitelist", "file,pipe", "-i", str(staged_output),
                "-map", "0:a:0", "-af", "ebur128=framelog=verbose", "-f", "null", "-",
            ]
            code, _, loudness_log, loudness_resources = _run_bounded(
                loudness_argv, cwd=sandbox, sandbox=sandbox, timeout_seconds=min(timeout_seconds, 60),
                cpu_rate_percent=cpu_rate_percent, memory_limit_bytes=memory_limit_bytes,
                roots=(root, sandbox), label="loudness",
            )
            match = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", loudness_log)
            if code != 0 or match is None:
                raise RuntimeError("FFmpeg EBU R128 integrated loudness measurement failed")
            loudness = float(match.group(1))
        target_parent = target.parent
        _reject_links(target_parent, out_root)
        if not _inside(target_parent.resolve(strict=False), out_root):
            raise ValueError("output parent escaped configured output root")
        target_parent.mkdir(parents=True, exist_ok=True)
        _reject_links(target_parent, out_root)
        target_parent = target_parent.resolve(strict=True)
        if not _inside(target_parent, out_root):
            raise ValueError("output parent escaped configured output root")
        target = target_parent / target.name
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        # Copy into the output directory first so the published file inherits its normal ACL,
        # not the temporary AppContainer SID grant. Hard-link publication remains atomic/no-overwrite.
        publish_temp = target.parent / f".{target.name}.{uuid.uuid4().hex}.publish"
        try:
            with staged_output.open("rb") as source_stream, publish_temp.open("xb") as target_stream:
                shutil.copyfileobj(source_stream, target_stream)
            os.link(publish_temp, target)
        finally:
            publish_temp.unlink(missing_ok=True)
        staged_output.unlink()
        result = {
            "status": "completed", "output": str(target), "bytes": target.stat().st_size,
            "probe": {
                "duration_seconds": duration,
                "video": {"codec": video.get("codec_name"), "width": video.get("width"), "height": video.get("height")},
                "audio": [{"codec": row.get("codec_name")} for row in audio],
                "subtitle_stream_count": len(subtitles),
            },
            "audio_loudness_lufs": loudness,
            "command_preview": [_redact(argument, (root, sandbox)) for argument in argv],
            "protocol_whitelist": ["file"],
            "resources": {
                "ffmpeg": resources,
                "ffprobe": probe_resources,
                "loudness": loudness_resources,
                "windows_job_object": all(
                    item is None or item.get("windows_job_object") is True
                    for item in (resources, probe_resources, loudness_resources)
                ),
                "cpu_rate_percent": cpu_rate_percent if os.name == "nt" else None,
                "memory_limit_bytes": memory_limit_bytes,
                "windows_appcontainer": all(item is None or item.get("windows_appcontainer") is True for item in (resources, probe_resources, loudness_resources)),
                "filesystem_isolated": all(item is None or item.get("filesystem_isolated") is True for item in (resources, probe_resources, loudness_resources)),
                "network_isolated": all(item is None or item.get("network_isolated") is True for item in (resources, probe_resources, loudness_resources)),
                "suspended_start": all(item is None or item.get("suspended_start") is True for item in (resources, probe_resources, loudness_resources)),
                "resume_previous_suspend_count": 1 if os.name == "nt" else None,
                "active_process_limit": 1 if os.name == "nt" else None,
                "job_object_closed": all(item is None or item.get("job_object_closed") is True for item in (resources, probe_resources, loudness_resources)),
                "appcontainer_profile_deleted": all(item is None or item.get("appcontainer_profile_deleted") is True for item in (resources, probe_resources, loudness_resources)),
                "sandbox_acl_removed": all(item is None or item.get("sandbox_acl_removed") is True for item in (resources, probe_resources, loudness_resources)),
            },
        }
    result["temporary_files_cleaned"] = not sandbox.exists() and not any(jobs_root.iterdir())
    return result


__all__ = ["execute_ffmpeg_sandboxed"]
