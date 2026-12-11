"""Windows process-tree inspection and termination helpers extracted from muse.video_isolated_executor."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from typing import Any, Sequence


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
    executor_mod = sys.modules.get("muse.video_isolated_executor")
    pid_is_running = getattr(executor_mod, "_windows_pid_is_running", _windows_pid_is_running)
    if not any(pid_is_running(pid) for pid in pids):
        return True
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    while time.monotonic() < deadline:
        time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
        if not any(pid_is_running(pid) for pid in pids):
            return True
    return not any(pid_is_running(pid) for pid in pids)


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

