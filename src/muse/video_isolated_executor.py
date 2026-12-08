"""Approval-gated, process-isolated execution for Muse video capabilities.

This adapter never imports upstream project code. It stages inputs, launches a
literal argv subprocess, bounds captured output, validates allowlisted artifacts,
and records lifecycle events on the existing Commander TaskQueue.
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Mapping, Sequence


_SAFE_ENVIRONMENT = (
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT",
)
_MAX_CAPTURE_BYTES = 1024 * 1024
_MAX_FILE_BYTES = 512 * 1024 * 1024
_MAX_TOTAL_OUTPUT_BYTES = 1024 * 1024 * 1024
_RUN_ID_RE = re.compile(r"[0-9a-f]{32}")


class VideoExecutionBlocked(PermissionError):
    """A Commander approval, plan, or license gate denied process execution."""


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("video execution plan must be canonical JSON data") from exc


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _is_reparse_point(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise ValueError(f"path cannot be inspected: {path.name}") from exc
    attributes = getattr(info, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return path.is_symlink() or bool(attributes & reparse_flag)


def _safe_relative_path(value: Any, *, label: str) -> Path:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError(f"{label} must be a non-empty relative path")
    windows = PureWindowsPath(value)
    normalized = value.replace("\\", "/")
    posix = PurePosixPath(normalized)
    parts = normalized.split("/")
    if (
        windows.drive or windows.root or windows.is_absolute() or posix.is_absolute()
        or any(part in {"", ".", ".."} for part in parts)
        or any(":" in part or any(char in '<>:"|?*' for char in part) for part in parts)
        or any(part.endswith((" ", ".")) for part in parts)
    ):
        raise ValueError(f"{label} must not be absolute, traversing, or contain unsafe path components")
    return Path(*parts)


def _assert_no_reparse_components(path: Path, *, stop_at: Path) -> None:
    root = stop_at.resolve(strict=True)
    cursor = path
    while True:
        if _is_reparse_point(cursor):
            raise ValueError("symlink or junction path components are not allowed")
        try:
            resolved_cursor = cursor.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise ValueError("path cannot be resolved safely") from exc
        if resolved_cursor == root:
            return
        if not resolved_cursor.is_relative_to(root):
            raise ValueError("path escaped its controlled root")
        parent = cursor.parent
        if parent == cursor:
            raise ValueError("path escaped its controlled root")
        cursor = parent


def _resolve_executable(value: Any) -> Path:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise ValueError("external executable path is required")
    raw = Path(value)
    if raw.is_absolute() or raw.parent != Path("."):
        candidate = raw
    else:
        found = shutil.which(value)
        if not found:
            raise FileNotFoundError(f"external executable is unavailable: {value}")
        candidate = Path(found)
    resolved = candidate.resolve(strict=True)
    if _is_reparse_point(candidate):
        # Linux toolchains commonly expose Python through a same-directory symlink
        # (for example bin/python -> bin/python3.11). Permit only that canonical
        # launcher case; do not follow links or junctions that redirect elsewhere.
        same_directory_launcher = candidate.is_symlink() and resolved.parent == candidate.parent.resolve(strict=True)
        if not same_directory_launcher:
            raise ValueError("external executable may not use a symlink or junction outside its own directory")
    if not resolved.is_file() or _is_reparse_point(resolved):
        raise ValueError("external executable must be an existing regular file")
    return resolved


def _capture_pipe(pipe, maximum: int, result: dict[str, Any], key: str) -> None:
    captured = bytearray()
    truncated = False
    try:
        while True:
            chunk = pipe.read(8192)
            if not chunk:
                break
            remaining = maximum - len(captured)
            if remaining > 0:
                captured.extend(chunk[:remaining])
            if len(chunk) > remaining:
                truncated = True
    except (OSError, ValueError):
        truncated = True
    finally:
        try:
            pipe.close()
        except OSError:
            pass
    result[key] = bytes(captured).decode("utf-8", errors="replace")
    result[f"{key}_truncated"] = truncated


def _inspect_output_limits(output_dir: Path, *, max_file_bytes: int, max_total_bytes: int) -> str | None:
    """Poll all output files, including unlisted files, without following reparse points."""
    total = 0
    try:
        for current, directories, files in os.walk(output_dir, topdown=True, followlinks=False):
            current_path = Path(current)
            for name in tuple(directories):
                candidate = current_path / name
                if _is_reparse_point(candidate):
                    return "validation_failed: output contains a symlink or junction"
            for name in files:
                candidate = current_path / name
                if _is_reparse_point(candidate):
                    return "validation_failed: output contains a symlink or junction"
                info = candidate.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    return "validation_failed: output contains a non-regular file"
                if info.st_size > max_file_bytes:
                    return "output_limit_exceeded: single file size limit"
                total += info.st_size
                if total > max_total_bytes:
                    return "output_limit_exceeded: total output size limit"
    except OSError as exc:
        return f"validation_failed: output tree cannot be inspected ({type(exc).__name__})"
    return None



def _windows_handle_creation_time(handle: int) -> int | None:
    if os.name != "nt" or not handle:
        return None
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    creation = wintypes.FILETIME()
    exit_time = wintypes.FILETIME()
    kernel_time = wintypes.FILETIME()
    user_time = wintypes.FILETIME()
    if not kernel32.GetProcessTimes(
        wintypes.HANDLE(handle),
        ctypes.byref(creation),
        ctypes.byref(exit_time),
        ctypes.byref(kernel_time),
        ctypes.byref(user_time),
    ):
        return None
    return (int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)


def _windows_process_creation_time(pid: int) -> int | None:
    if os.name != "nt":
        return None
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        return _windows_handle_creation_time(int(handle))
    finally:
        kernel32.CloseHandle(handle)


def _windows_is_process_in_job(pid: int, job_handle: int) -> bool | None:
    if os.name != "nt" or not job_handle:
        return None
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    kernel32.IsProcessInJob.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    in_job = wintypes.BOOL()
    try:
        if not kernel32.IsProcessInJob(handle, wintypes.HANDLE(job_handle), ctypes.byref(in_job)):
            return None
        return bool(in_job.value)
    finally:
        kernel32.CloseHandle(handle)


def _windows_process_tree(
    root_pid: int,
    *,
    job_handle: int | None = None,
    root_process_handle: int | None = None,
) -> list[int] | None:
    if os.name != "nt":
        return None
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    snapshot = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        return None
    parents: dict[int, int] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return None
        while True:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snapshot)

    root_ctime = (
        _windows_handle_creation_time(root_process_handle)
        if root_process_handle
        else None
    )
    if root_ctime is None:
        root_ctime = _windows_process_creation_time(root_pid)
    creation_times: dict[int, int | None] = {root_pid: root_ctime}

    descendants = {root_pid}
    rejected: set[int] = set()
    changed = True
    while changed:
        changed = False
        for pid, parent_pid in parents.items():
            if pid in descendants or pid in rejected or parent_pid not in descendants:
                continue
            if job_handle is not None:
                in_job = _windows_is_process_in_job(pid, job_handle)
                if in_job is not True:
                    rejected.add(pid)
                    continue
            parent_ctime = creation_times.get(parent_pid)
            child_ctime = _windows_process_creation_time(pid)
            if parent_ctime is not None and (child_ctime is None or child_ctime < parent_ctime):
                rejected.add(pid)
                continue
            creation_times[pid] = child_ctime
            descendants.add(pid)
            changed = True
    return sorted(descendants)


def _wait_windows_pids_exited(
    pids: Sequence[int],
    *,
    timeout_seconds: float = 5.0,
    poll_interval: float = 0.02,
) -> bool:
    if not any(_windows_pid_is_running(pid) for pid in pids):
        return True
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    while time.monotonic() < deadline:
        time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
        if not any(_windows_pid_is_running(pid) for pid in pids):
            return True
    return not any(_windows_pid_is_running(pid) for pid in pids)


def _windows_pid_is_running(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    exit_code = wintypes.DWORD()
    try:
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return True
        return exit_code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _terminate_process_tree(process: subprocess.Popen) -> bool:
    """Kill the process tree and verify every observed descendant exited."""
    if os.name != "nt":
        import signal
        pgid = process.pid
        pgid_gone = False
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pgid_gone = True
        except OSError:
            try:
                process.kill()
            except OSError:
                return False
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            return False
        if pgid_gone:
            return True
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return True
            except PermissionError:
                return False
            time.sleep(0.05)
        try:
            os.killpg(pgid, 0)
            return False
        except ProcessLookupError:
            return True
        except OSError:
            return False

    pids = _windows_process_tree(process.pid)
    if pids is None:
        return False
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    taskkill = system_root / "System32" / "taskkill.exe"
    if not taskkill.is_file():
        found = shutil.which("taskkill.exe")
        if not found:
            return False
        taskkill = Path(found)
    try:
        subprocess.run(
            [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=15, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
            process.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return False

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if not any(_windows_pid_is_running(pid) for pid in pids):
            return True
        time.sleep(0.05)
    return not any(_windows_pid_is_running(pid) for pid in pids)


class IsolatedVideoCapabilityAdapter:
    """Run one approved video capability in a fresh, bounded subprocess workspace."""

    adapter_id = "muse-isolated-process"
    version = "1.0.0"
    capabilities = ("external_process_execution",)

    def __init__(
        self,
        *,
        workspace_root: str | Path,
        task_database: str | Path,
        work_root: str | Path,
        adapter_id: str = "muse-isolated-process",
        version: str = "1.0.0",
        executable: str | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve(strict=True)
        if not self.workspace_root.is_dir() or _is_reparse_point(self.workspace_root):
            raise ValueError("workspace_root must be an existing regular directory")
        self.task_database = Path(task_database)
        if not self.task_database.is_absolute():
            self.task_database = self.workspace_root / self.task_database
        work_root_candidate = Path(work_root)
        if not work_root_candidate.is_absolute():
            work_root_candidate = self.workspace_root / work_root_candidate
        work_root_candidate = Path(os.path.abspath(work_root_candidate))
        try:
            resolved_candidate = work_root_candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise ValueError("work_root cannot be resolved safely") from exc
        if not resolved_candidate.is_relative_to(self.workspace_root):
            raise ValueError("work_root must resolve inside the workspace")
        _assert_no_reparse_components(work_root_candidate, stop_at=self.workspace_root)
        work_root_candidate.mkdir(parents=True, exist_ok=True)
        _assert_no_reparse_components(work_root_candidate, stop_at=self.workspace_root)
        self.work_root = work_root_candidate.resolve(strict=True)
        if not self.work_root.is_relative_to(self.workspace_root) or _is_reparse_point(work_root_candidate):
            raise ValueError("work_root must be a non-reparse directory inside the workspace")
        if not isinstance(adapter_id, str) or not adapter_id.strip():
            raise ValueError("adapter_id is required")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("adapter version is required")
        self.adapter_id = adapter_id
        self.version = version
        self.executable = executable
        self._runs: dict[str, Path] = {}

    def detect(self) -> dict[str, Any]:
        if self.executable is None:
            return {"available": False, "reason": "no external executable configured", "isolation": "external_process"}
        try:
            executable = _resolve_executable(self.executable)
        except (OSError, ValueError) as exc:
            return {"available": False, "reason": str(exc)[:240], "isolation": "external_process"}
        return {
            "available": True,
            "executable": executable.name,
            "isolation": "external_process",
            "task_queue": "existing",
            "registry_persistence": "in_memory",
        }

    def plan(self, request: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(request, dict):
            raise ValueError("video capability request must be an object")
        planned = dict(request)
        planned.setdefault("schema_version", 1)
        planned.setdefault("adapter_id", self.adapter_id)
        planned.setdefault("execution_mode", "external_process")
        self._validate_plan(planned)
        return planned

    def _validate_plan(self, plan: Any) -> dict[str, Any]:
        if not isinstance(plan, dict) or plan.get("schema_version") != 1:
            raise ValueError("video execution plan schema_version must be 1")
        if plan.get("adapter_id") != self.adapter_id:
            raise ValueError("video execution plan adapter_id does not match this adapter")
        if plan.get("execution_mode") != "external_process":
            raise ValueError("video execution must use external_process mode")
        integration_mode = plan.get("integration_mode")
        if integration_mode not in {"external_process", "external_process_only"}:
            raise ValueError("upstream integration must be external-process-only")
        license_name = plan.get("license")
        upstream_id = plan.get("upstream_id")
        reviewed_commit = plan.get("reviewed_commit")
        if not isinstance(license_name, str) or not license_name.strip():
            raise ValueError("upstream license is required")
        if not isinstance(upstream_id, str) or not upstream_id.strip():
            raise ValueError("upstream_id is required")
        from muse.video_upstream_fusion import get_video_upstream_manifest_entry
        manifest_entry = get_video_upstream_manifest_entry(upstream_id)
        if license_name != manifest_entry["main_license"] or reviewed_commit != manifest_entry["commit_sha"]:
            raise ValueError("upstream license or reviewed commit does not match the checked-in fusion manifest")
        if (manifest_entry["integration_mode"] == "external_process_only"
                and integration_mode != "external_process_only"):
            raise ValueError("manifest requires external_process_only integration")
        if upstream_id in {"openmontage", "openchatcut"} and integration_mode != "external_process_only":
            raise ValueError("AGPL upstreams must remain external_process_only")
        if not isinstance(plan.get("commercial", False), bool):
            raise ValueError("commercial must be a boolean")
        if not isinstance(plan.get("executable"), str) or not plan["executable"].strip():
            raise ValueError("external executable is required")
        argv = plan.get("argv")
        if not isinstance(argv, list) or len(argv) > 128 or any(
            not isinstance(item, str) or len(item) > 8192 or "\x00" in item for item in argv
        ):
            raise ValueError("argv must be a bounded list of literal strings")
        include_site_packages = plan.get("include_python_site_packages", False)
        if not isinstance(include_site_packages, bool):
            raise ValueError("include_python_site_packages must be a boolean")
        inputs = plan.get("inputs", {})
        if not isinstance(inputs, Mapping) or len(inputs) > 256:
            raise ValueError("inputs must be a bounded source-to-destination mapping")
        for source, destination in inputs.items():
            source_relative = _safe_relative_path(source, label="input source")
            _safe_relative_path(destination, label="input destination")
            source_path = self.workspace_root / source_relative
            _assert_no_reparse_components(source_path, stop_at=self.workspace_root)
            try:
                resolved_source = source_path.resolve(strict=True)
            except FileNotFoundError as exc:
                raise ValueError("input source does not exist in the workspace") from exc
            if not resolved_source.is_relative_to(self.workspace_root) or not resolved_source.is_file():
                raise ValueError("input source must be a regular file inside the workspace")
        outputs = plan.get("output_allowlist")
        if not isinstance(outputs, list) or len(outputs) > 256:
            raise ValueError("output_allowlist must be a bounded list")
        normalized_outputs = [_safe_relative_path(item, label="output path") for item in outputs]
        if len({item.as_posix() for item in normalized_outputs}) != len(normalized_outputs):
            raise ValueError("output_allowlist contains duplicate paths")
        timeout = plan.get("timeout_seconds", 300)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 3600:
            raise ValueError("timeout_seconds must be between 1 and 3600")
        for name, default, maximum in (
            ("max_stdout_bytes", 65536, _MAX_CAPTURE_BYTES),
            ("max_stderr_bytes", 65536, _MAX_CAPTURE_BYTES),
            ("max_file_bytes", 64 * 1024 * 1024, _MAX_FILE_BYTES),
            ("max_total_output_bytes", 128 * 1024 * 1024, _MAX_TOTAL_OUTPUT_BYTES),
        ):
            value = plan.get(name, default)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
                raise ValueError(f"{name} must be between 1 and {maximum}")
        allow_degradation = plan.get("allow_degradation", False)
        if not isinstance(allow_degradation, bool):
            raise ValueError("allow_degradation must be a boolean")
        fallback = plan.get("fallback")
        if fallback is not None:
            if not isinstance(fallback, Mapping) or fallback.get("adapter_id") != "muse-ffmpeg":
                raise ValueError("fallback must explicitly name the muse-ffmpeg adapter")
            if (
                not isinstance(fallback.get("executable"), str)
                or not isinstance(fallback.get("argv"), list)
                or any(not isinstance(item, str) or len(item) > 8192 for item in fallback["argv"])
                or not isinstance(fallback.get("output_allowlist"), list)
            ):
                raise ValueError("fallback process plan is malformed")
            for item in fallback["output_allowlist"]:
                _safe_relative_path(item, label="fallback output path")
            fallback_timeout = fallback.get("timeout_seconds", timeout)
            if isinstance(fallback_timeout, bool) or not isinstance(fallback_timeout, int) or not 1 <= fallback_timeout <= 3600:
                raise ValueError("fallback timeout_seconds must be between 1 and 3600")
        elif allow_degradation:
            raise ValueError("degradation is allowed only when an explicit fallback plan is included")
        return plan

    def _license_gate(self, plan: Mapping[str, Any]) -> dict[str, Any] | None:
        from muse.video_upstream_fusion import get_video_upstream_manifest_entry
        try:
            manifest_entry = get_video_upstream_manifest_entry(str(plan.get("upstream_id", "")))
        except Exception as exc:
            return {"status": "blocked_license", "reason": f"fusion manifest lookup failed ({type(exc).__name__})"}
        if plan.get("commercial") is True:
            asset_rows = plan.get("third_party_assets")
            if plan.get("third_party_assets_reviewed") is not True or not isinstance(asset_rows, list):
                return {"status": "blocked_license", "reason": "commercial task requires an explicit third-party asset authorization review"}
            for asset in asset_rows:
                if (not isinstance(asset, Mapping)
                        or not isinstance(asset.get("asset_id"), str) or not asset["asset_id"].strip()
                        or not isinstance(asset.get("license"), str) or not asset["license"].strip()
                        or asset.get("commercial_use_allowed") is not True
                        or not isinstance(asset.get("reviewed_by"), str) or not asset["reviewed_by"].strip()
                        or not isinstance(asset.get("evidence_url"), str)
                        or not asset["evidence_url"].startswith(("https://", "file://"))):
                    return {"status": "blocked_license", "reason": "third-party asset authorization is missing or not commercially cleared"}
            policy = manifest_entry.get("commercial_use", {})
            if isinstance(policy, Mapping) and policy.get("default") == "blocked":
                if plan.get("upstream_id") != "anything2explainer":
                    return {"status": "blocked_license", "reason": "manifest marks this upstream commercial use blocked"}
                try:
                    from muse.video_upstream_fusion import verify_anything2explainer_authorization
                    authorization = verify_anything2explainer_authorization(self.workspace_root)
                except Exception as exc:
                    return {"status": "blocked_license", "reason": f"commercial authorization check failed ({type(exc).__name__})"}
                if authorization.get("valid") is not True:
                    return {
                        "status": "blocked_license",
                        "reason": str(authorization.get("reason") or authorization.get("detail") or "signed commercial authorization is missing")[:240],
                    }
        return None

    def _copy_inputs(self, plan: Mapping[str, Any], input_dir: Path) -> None:
        for source_name, destination_name in plan.get("inputs", {}).items():
            source_relative = _safe_relative_path(source_name, label="input source")
            destination_relative = _safe_relative_path(destination_name, label="input destination")
            source = self.workspace_root / source_relative
            _assert_no_reparse_components(source, stop_at=self.workspace_root)
            resolved_source = source.resolve(strict=True)
            if not resolved_source.is_relative_to(self.workspace_root) or not resolved_source.is_file():
                raise ValueError("input source must be a regular file inside the workspace")
            destination = input_dir / destination_relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            _assert_no_reparse_components(destination.parent, stop_at=input_dir)
            shutil.copyfile(resolved_source, destination)

    @staticmethod
    def _child_environment(input_dir: Path, output_dir: Path) -> dict[str, str]:
        environment = {name: os.environ[name] for name in _SAFE_ENVIRONMENT if name in os.environ}
        environment.update({
            "PYTHONNOUSERSITE": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "MUSE_VIDEO_INPUT_DIR": str(input_dir),
            "MUSE_VIDEO_OUTPUT_DIR": str(output_dir),
        })
        return environment

    def _run_process(
        self, process_plan: Mapping[str, Any], input_dir: Path, output_dir: Path,
        *, parent_plan: Mapping[str, Any], cancel_event: Any = None,
    ) -> dict[str, Any]:
        try:
            executable = _resolve_executable(process_plan.get("executable"))
        except FileNotFoundError as exc:
            return {"status": "unavailable", "reason": str(exc), "exit_code": None}
        except (OSError, ValueError) as exc:
            return {"status": "blocked_plan", "reason": str(exc)[:240], "exit_code": None}

        argv_values = process_plan.get("argv")
        if not isinstance(argv_values, list):
            return {"status": "blocked_plan", "reason": "argv must be a list", "exit_code": None}
        replacements = {
            "{input_dir}": str(input_dir),
            "{output_dir}": str(output_dir),
            "{work_dir}": str(output_dir.parent),
        }
        resolved_args = []
        for value in argv_values:
            if not isinstance(value, str) or "\x00" in value:
                return {"status": "blocked_plan", "reason": "argv contains an invalid argument", "exit_code": None}
            argument = value
            for marker, replacement in replacements.items():
                argument = argument.replace(marker, replacement)
            resolved_args.append(argument)

        maximum_stdout = int(parent_plan.get("max_stdout_bytes", 65536))
        maximum_stderr = int(parent_plan.get("max_stderr_bytes", 65536))
        timeout = int(process_plan.get("timeout_seconds", parent_plan.get("timeout_seconds", 300)))
        environment = self._child_environment(input_dir, output_dir)
        staging_started = time.monotonic()
        started = 0.0
        process = None
        job = None
        appcontainer = None
        resources: dict[str, Any] = {
            "windows_appcontainer": False,
            "filesystem_isolated": False,
            "network_isolated": False,
            "windows_job_object": False,
            "job_object_config_verified": False,
            "cpu_rate_percent": None,
            "memory_limit_bytes": None,
            "active_process_limit": None,
            "suspended_start": False,
            "resume_previous_suspend_count": None,
            "job_object_closed": False,
            "appcontainer_profile_deleted": False,
            "sandbox_acl_removed": False,
            "staging_duration_seconds": None,
        }
        try:
            if os.name == "nt":
                from muse.windows_appcontainer import (
                    _stage_executable, launch_appcontainer_process, stage_python_runtime,
                )

                run_root = output_dir.parent
                is_python = executable.name.casefold() in {"python.exe", "pythonw.exe"}
                if is_python:
                    include_site_packages = parent_plan.get("include_python_site_packages", False)
                    staged_executable, runtime_dir = stage_python_runtime(
                        executable, run_root, include_site_packages=include_site_packages,
                    )
                    environment["PYTHONHOME"] = str(runtime_dir)
                else:
                    staged_argv, runtime_dir = _stage_executable([str(executable)], run_root)
                    staged_executable = Path(staged_argv[0])
                system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
                system32 = system_root / "System32"
                dependency_archives = [
                    str(path) for path in input_dir.iterdir()
                    if path.is_file() and path.suffix.casefold() in {".zip", ".whl"}
                ]
                environment.update({
                    "PYTHONPATH": os.pathsep.join((str(input_dir), *dependency_archives)),
                    "PATH": os.pathsep.join((str(runtime_dir), str(system32))),
                    "SYSTEMROOT": str(system_root),
                    "WINDIR": str(system_root),
                    "COMSPEC": str(system32 / "cmd.exe"),
                    "TEMP": str(output_dir),
                    "TMP": str(output_dir),
                    "PATHEXT": environment.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
                })
                process, job, appcontainer, _ = launch_appcontainer_process(
                    [str(staged_executable), *resolved_args],
                    cwd=output_dir,
                    sandbox=run_root,
                    stdout_file=subprocess.PIPE,
                    stderr_file=subprocess.PIPE,
                    env=environment,
                    cpu_rate_percent=50,
                    memory_limit_bytes=4 * 1024 * 1024 * 1024,
                    active_process_limit=8,
                    appcontainer_enabled=True,
                    read_only_roots=(input_dir, runtime_dir),
                    write_roots=(output_dir,),
                )
                resources.update({
                    "staging_duration_seconds": round(time.monotonic() - staging_started, 3),
                    "windows_appcontainer": True,
                    "filesystem_isolated": True,
                    "network_isolated": True,
                    "windows_job_object": True,
                    "job_object_config_verified": bool(job.config_verified),
                    "cpu_rate_percent": 50,
                    "memory_limit_bytes": 4 * 1024 * 1024 * 1024,
                    "active_process_limit": job.active_process_limit,
                    "suspended_start": True,
                    "resume_previous_suspend_count": process.resume_previous_suspend_count,
                })
            else:
                process = subprocess.Popen(
                    [str(executable), *resolved_args],
                    cwd=str(output_dir),
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    shell=False,
                    close_fds=True,
                    start_new_session=True,
                )
        except FileNotFoundError as exc:
            return {"status": "unavailable", "reason": str(exc)[:240], "exit_code": None}
        except (OSError, ValueError, RuntimeError) as exc:
            return {
                "status": "failed",
                "reason": f"process start failed ({type(exc).__name__})",
                "exit_code": None,
                "resources": resources,
            }

        if not resources["staging_duration_seconds"]:
            resources["staging_duration_seconds"] = round(time.monotonic() - staging_started, 3)
        started = time.monotonic()
        captured: dict[str, Any] = {}
        stdout_thread = threading.Thread(
            target=_capture_pipe, args=(process.stdout, maximum_stdout, captured, "stdout"), daemon=True,
        )
        stderr_thread = threading.Thread(
            target=_capture_pipe, args=(process.stderr, maximum_stderr, captured, "stderr"), daemon=True,
        )
        stdout_thread.start()
        stderr_thread.start()
        timed_out = False
        cancelled = False
        output_violation: str | None = None
        tree_cleanup_verified: bool | None = None
        termination_requested = False
        deadline = started + timeout
        while process.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                termination_requested = True
                break
            output_violation = _inspect_output_limits(
                output_dir,
                max_file_bytes=int(parent_plan.get("max_file_bytes", 64 * 1024 * 1024)),
                max_total_bytes=int(parent_plan.get("max_total_output_bytes", 128 * 1024 * 1024)),
            )
            if output_violation is not None:
                termination_requested = True
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                termination_requested = True
                break
            try:
                process.wait(timeout=min(0.05, remaining))
            except subprocess.TimeoutExpired:
                continue

        if os.name == "nt":
            job_handle_val = int(job.handle) if job is not None and getattr(job, "handle", None) else None
            proc_handle_val = int(getattr(process, "_handle", 0) or 0) or None
            try:
                observed_pids = _windows_process_tree(
                    process.pid,
                    job_handle=job_handle_val,
                    root_process_handle=proc_handle_val,
                )
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_isolated_executor.process_tree", exc)
                observed_pids = None
            cleanup_ok = observed_pids is not None
            if termination_requested and job is not None:
                try:
                    job.terminate()
                except Exception as exc:
                    # Closing a KILL_ON_JOB_CLOSE handle below is the second enforcement path.
                    from muse.error_journal import record_suppressed_error
                    record_suppressed_error("video_isolated_executor.job_terminate", exc)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cleanup_ok = False
            try:
                if job is not None:
                    job.close()
                    resources["job_object_closed"] = True
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_isolated_executor.job_close", exc)
                cleanup_ok = False
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cleanup_ok = False
            try:
                if appcontainer is not None:
                    appcontainer.close()
                    resources["appcontainer_profile_deleted"] = True
                    resources["sandbox_acl_removed"] = appcontainer.acl_removed
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_isolated_executor.appcontainer_close", exc)
                cleanup_ok = False
        else:
            if termination_requested:
                tree_cleanup_verified = _terminate_process_tree(process)

        stdout_thread.join(timeout=5)
        stderr_thread.join(timeout=5)
        if stdout_thread.is_alive() or stderr_thread.is_alive():
            if os.name == "nt":
                cleanup_ok = False
            elif termination_requested:
                tree_cleanup_verified = False
        if os.name == "nt":
            try:
                process.close()
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_isolated_executor.process_close", exc)
                cleanup_ok = False
            tree_cleanup_verified = bool(
                cleanup_ok
                and resources["job_object_closed"]
                and resources["appcontainer_profile_deleted"]
                and resources["sandbox_acl_removed"]
                and observed_pids is not None
                and _wait_windows_pids_exited(observed_pids)
                and not stdout_thread.is_alive()
                and not stderr_thread.is_alive()
            )
        duration = round(time.monotonic() - started, 3)
        common_result = {
            "exit_code": process.returncode,
            "duration_seconds": duration,
            "tree_cleanup_verified": tree_cleanup_verified,
            "stdout": captured.get("stdout", ""),
            "stderr": captured.get("stderr", ""),
            "stdout_truncated": captured.get("stdout_truncated", False),
            "stderr_truncated": captured.get("stderr_truncated", False),
            "resources": resources,
        }
        if cancelled:
            return {
                **common_result,
                "status": "cancelled" if tree_cleanup_verified is True else "cleanup_incomplete",
                "reason": "Commander cancellation signal received",
            }
        if output_violation is not None:
            status = (
                "output_limit_exceeded"
                if output_violation.startswith("output_limit_exceeded") and tree_cleanup_verified is True
                else ("validation_failed" if tree_cleanup_verified is True else "cleanup_incomplete")
            )
            return {**common_result, "status": status, "reason": output_violation}
        if timed_out:
            return {
                **common_result,
                "status": "timed_out" if tree_cleanup_verified is True else "cleanup_incomplete",
            }
        if os.name == "nt" and tree_cleanup_verified is not True:
            return {**common_result, "status": "cleanup_incomplete", "reason": "Windows Job Object or AppContainer cleanup could not be verified"}
        return {
            **common_result,
            "status": "completed" if process.returncode == 0 else "failed",
        }


    def _collect_artifacts(
        self, output_dir: Path, allowlist: list[str], *,
        max_file_bytes: int, max_total_output_bytes: int,
    ) -> tuple[list[dict[str, Any]], str | None]:
        artifacts: list[dict[str, Any]] = []
        total = 0
        for relative_name in allowlist:
            relative = _safe_relative_path(relative_name, label="output path")
            path = output_dir / relative
            try:
                _assert_no_reparse_components(path, stop_at=output_dir)
                resolved = path.resolve(strict=True)
            except FileNotFoundError:
                return [], f"allowlisted output is missing: {relative.as_posix()}"
            except (OSError, ValueError) as exc:
                return [], f"validation_failed: unsafe output path ({type(exc).__name__})"
            if not resolved.is_relative_to(output_dir) or not resolved.is_file():
                return [], "allowlisted output is not a regular file inside output directory"
            size = resolved.stat().st_size
            if size > max_file_bytes:
                return [], "output_limit_exceeded: single file size limit"
            total += size
            if total > max_total_output_bytes:
                return [], "output_limit_exceeded: total output size limit"
            digest = hashlib.sha256()
            with resolved.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            artifacts.append({
                "path": relative.as_posix(),
                "bytes": size,
                "sha256": digest.hexdigest(),
            })
        return artifacts, None

    def _record_event(self, task_id: str, event_type: str, payload: Mapping[str, Any]) -> None:
        from muse.task_queue import TaskQueue

        with TaskQueue(self.task_database) as queue:
            queue.record_event(task_id, event_type, actor=self.adapter_id, payload=dict(payload))

    def _remove_run_directory(self, run_dir: Path) -> None:
        if not run_dir.exists():
            return
        if _is_reparse_point(run_dir) or not run_dir.resolve(strict=True).is_relative_to(self.work_root):
            raise ValueError("run directory is not inside the controlled work root")
        shutil.rmtree(run_dir)

    def run(self, plan: dict[str, Any], *, approval: dict[str, Any], cancel_event: Any = None) -> dict[str, Any]:
        run_id = uuid.uuid4().hex
        try:
            self._validate_plan(plan)
            plan_sha256 = _sha256_json(plan)
        except (TypeError, ValueError) as exc:
            return {"status": "blocked_plan", "reason": str(exc)[:240], "run_id": run_id, "artifacts": []}

        license_result = self._license_gate(plan)
        if license_result is not None:
            return {**license_result, "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}

        if not isinstance(approval, Mapping):
            return {"status": "blocked_approval", "reason": "Commander approval is required", "run_id": run_id, "artifacts": []}
        task_id = approval.get("task_id")
        credential = approval.get("credential")
        if not isinstance(task_id, str) or not task_id.strip() or not isinstance(credential, str) or not credential:
            return {"status": "blocked_approval", "reason": "task_id and signed approval credential are required", "run_id": run_id, "artifacts": []}
        if _is_reparse_point(self.task_database) or not self.task_database.is_file():
            return {"status": "blocked_approval", "reason": "existing Commander TaskQueue database is unavailable", "run_id": run_id, "artifacts": []}

        if cancel_event is not None and cancel_event.is_set():
            return {"status": "cancelled", "reason": "Commander cancellation signal received before approval consumption", "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}

        run_dir = self.work_root / run_id
        input_dir = run_dir / "input"
        output_dir = run_dir / "output"
        try:
            with __import__("muse.task_queue", fromlist=["TaskQueue"]).TaskQueue(self.task_database) as queue:
                ticket = queue.get(task_id)
                if (
                    not isinstance(ticket, dict)
                    or ticket.get("status") not in {"queued", "running"}
                    or not isinstance(ticket.get("payload"), dict)
                    or (
                        ticket["payload"].get("video_execution_plan") != plan
                        and ticket["payload"].get("route_args") != plan
                    )
                ):
                    return {"status": "blocked_approval", "reason": "Commander Ticket does not bind this exact plan", "run_id": run_id, "artifacts": []}
                try:
                    queue.consume_approval_credential(
                        task_id, credential, expected_payload_hash=plan_sha256,
                    )
                except (PermissionError, ValueError) as exc:
                    return {"status": "blocked_approval", "reason": str(exc)[:240], "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}
                run_dir.mkdir(parents=True, exist_ok=False)
                input_dir.mkdir()
                output_dir.mkdir()
                self._copy_inputs(plan, input_dir)
                queue.record_event(
                    task_id, "video.external_execution_started", actor=self.adapter_id,
                    payload={"run_id": run_id, "adapter_id": self.adapter_id, "upstream_id": plan["upstream_id"], "plan_sha256": plan_sha256},
                )
        except (OSError, ValueError, RuntimeError) as exc:
            try:
                self._remove_run_directory(run_dir)
            except OSError:
                pass
            return {"status": "failed", "reason": f"pre-execution setup failed ({type(exc).__name__})", "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}
        except Exception as exc:
            try:
                self._remove_run_directory(run_dir)
            except OSError:
                pass
            return {"status": "failed", "reason": f"Commander approval lookup failed ({type(exc).__name__})", "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}

        primary = self._run_process(plan, input_dir, output_dir, parent_plan=plan, cancel_event=cancel_event)
        final_process = primary
        artifact_directory = output_dir
        artifacts: list[dict[str, Any]] = []
        output_error: str | None = None
        if primary["status"] == "completed":
            artifacts, output_error = self._collect_artifacts(
                output_dir, plan["output_allowlist"],
                max_file_bytes=plan.get("max_file_bytes", 64 * 1024 * 1024),
                max_total_output_bytes=plan.get("max_total_output_bytes", 128 * 1024 * 1024),
            )
            if output_error:
                final_process = {**primary, "status": "output_limit_exceeded" if output_error.startswith("output_limit_exceeded") else "validation_failed", "reason": output_error}

        degraded_from: str | None = None
        if (
            final_process["status"] not in {"completed", "cleanup_incomplete", "cancelled"}
            and not (cancel_event is not None and cancel_event.is_set())
            and plan.get("allow_degradation") is True
            and isinstance(plan.get("fallback"), Mapping)
        ):
            degraded_from = final_process["status"]
            fallback_output = run_dir / "fallback-output"
            fallback_output.mkdir()
            fallback = self._run_process(plan["fallback"], input_dir, fallback_output, parent_plan=plan, cancel_event=cancel_event)
            final_process = fallback
            artifact_directory = fallback_output
            if fallback["status"] == "completed":
                artifacts, output_error = self._collect_artifacts(
                    fallback_output, plan["fallback"]["output_allowlist"],
                    max_file_bytes=plan.get("max_file_bytes", 64 * 1024 * 1024),
                    max_total_output_bytes=plan.get("max_total_output_bytes", 128 * 1024 * 1024),
                )
                if output_error:
                    final_process = {**fallback, "status": "output_limit_exceeded" if output_error.startswith("output_limit_exceeded") else "validation_failed", "reason": output_error}

        if final_process["status"] == "completed" and degraded_from is None:
            status = "completed"
        elif final_process["status"] == "completed" and degraded_from is not None:
            status = "degraded"
        else:
            status = final_process["status"]

        if status in {"completed", "degraded"}:
            self._runs[run_id] = run_dir
            event_type = "video.external_execution_degraded" if status == "degraded" else "video.external_execution_completed"
            event_payload = {
                "run_id": run_id, "adapter_id": self.adapter_id, "upstream_id": plan["upstream_id"],
                "plan_sha256": plan_sha256, "status": status, "artifacts": artifacts,
                "degraded_from": degraded_from,
            }
            try:
                self._record_event(task_id, event_type, event_payload)
            except Exception as exc:
                try:
                    self._remove_run_directory(run_dir)
                except OSError:
                    pass
                return {"status": "failed", "reason": f"TaskQueue completion event could not be persisted ({type(exc).__name__})", "run_id": run_id, "plan_sha256": plan_sha256, "artifacts": []}
        else:
            try:
                self._record_event(task_id, "video.external_execution_failed", {
                    "run_id": run_id, "adapter_id": self.adapter_id, "upstream_id": plan["upstream_id"],
                    "plan_sha256": plan_sha256, "status": status,
                    "reason": str(final_process.get("reason", ""))[:240],
                    "exit_code": final_process.get("exit_code"),
                })
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_isolated_executor.record_failed_event", exc, task_id=task_id)
            if status != "cleanup_incomplete":
                try:
                    self._remove_run_directory(run_dir)
                except OSError:
                    status = "cleanup_incomplete"

        return {
            "status": status,
            "run_id": run_id,
            "run_dir": str(run_dir) if status in {"completed", "degraded", "cleanup_incomplete"} else None,
            "artifact_directory": str(artifact_directory) if status in {"completed", "degraded"} else None,
            "task_id": task_id,
            "plan_sha256": plan_sha256,
            "exit_code": final_process.get("exit_code"),
            "duration_seconds": final_process.get("duration_seconds"),
            "stdout": final_process.get("stdout", primary.get("stdout", "")),
            "stderr": final_process.get("stderr", primary.get("stderr", "")),
            "stdout_truncated": final_process.get("stdout_truncated", primary.get("stdout_truncated", False)),
            "stderr_truncated": final_process.get("stderr_truncated", primary.get("stderr_truncated", False)),
            "tree_cleanup_verified": final_process.get("tree_cleanup_verified"),
            "resources": final_process.get("resources", {}),
            "degraded_from": degraded_from,
            "reason": final_process.get("reason") or output_error,
            "artifacts": artifacts if status in {"completed", "degraded"} else [],
        }

    def validate(self, result: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(result, Mapping) or result.get("status") not in {"completed", "degraded"}:
            return {"valid": False, "reason": "execution did not complete successfully"}
        artifacts = result.get("artifacts")
        if not isinstance(artifacts, list):
            return {"valid": False, "reason": "artifact list is missing"}
        artifact_directory = result.get("artifact_directory")
        if not isinstance(artifact_directory, str) or not artifact_directory.strip():
            return {"valid": False, "reason": "artifact directory is missing"}
        root = Path(artifact_directory)
        try:
            resolved_root = root.resolve(strict=True)
            if _is_reparse_point(root) or not resolved_root.is_relative_to(self.work_root):
                return {"valid": False, "reason": "artifact directory escaped the controlled work root"}
        except (OSError, ValueError):
            return {"valid": False, "reason": "artifact directory cannot be verified"}
        for item in artifacts:
            if (
                not isinstance(item, Mapping)
                or not isinstance(item.get("path"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", str(item.get("sha256", "")))
                or isinstance(item.get("bytes"), bool)
                or not isinstance(item.get("bytes"), int)
                or item["bytes"] < 0
            ):
                return {"valid": False, "reason": "artifact evidence is malformed"}
            try:
                relative = _safe_relative_path(item["path"], label="artifact path")
                path = resolved_root / relative
                _assert_no_reparse_components(path, stop_at=resolved_root)
                resolved = path.resolve(strict=True)
                if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
                    return {"valid": False, "reason": "artifact is not a regular file inside output"}
                if resolved.stat().st_size != item["bytes"]:
                    return {"valid": False, "reason": "artifact size changed after collection"}
                digest = hashlib.sha256()
                with resolved.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                if not hmac.compare_digest(digest.hexdigest(), item["sha256"]):
                    return {"valid": False, "reason": "artifact SHA-256 changed after collection"}
            except (OSError, ValueError):
                return {"valid": False, "reason": "artifact path cannot be verified"}
        return {"valid": True, "artifact_count": len(artifacts)}

    def cleanup(self, run_id: str) -> None:
        if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
            raise ValueError("run_id must be a 32-character lowercase hex identifier")
        run_dir = self._runs.pop(run_id, None)
        if run_dir is None:
            return
        self._remove_run_directory(run_dir)


__all__ = ["IsolatedVideoCapabilityAdapter", "VideoExecutionBlocked"]
