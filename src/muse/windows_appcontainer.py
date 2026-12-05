"""Windows AppContainer + Job Object process launcher for Muse media jobs.

Each child is created suspended with an AppContainer security capability attribute,
assigned to a preconfigured Job Object, and only then resumed. The AppContainer
receives no network capabilities and explicit access only to its per-run staging tree.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from ctypes import wintypes


CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100
PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_CPU_RATE_CONTROL_ENABLE = 0x00000001
JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP = 0x00000004
WAIT_TIMEOUT = 258
WAIT_FAILED = 0xFFFFFFFF


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_ubyte)),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _StartupInfoEx(ctypes.Structure):
    _fields_ = [("StartupInfo", _StartupInfo), ("lpAttributeList", ctypes.c_void_p)]


class _ProcessInformation(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
    ]


class _SecurityCapabilities(ctypes.Structure):
    _fields_ = [
        ("AppContainerSid", ctypes.c_void_p),
        ("Capabilities", ctypes.c_void_p),
        ("CapabilityCount", wintypes.DWORD),
        ("Reserved", wintypes.DWORD),
    ]


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


class _IOCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
    )]


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IOCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _CpuRateControlInformation(ctypes.Structure):
    _fields_ = [("ControlFlags", wintypes.DWORD), ("CpuRate", wintypes.DWORD)]


class WindowsProcess:
    def __init__(self, handle: int, pid: int, command: list[str]):
        self._handle = handle
        self.pid = pid
        self.args = command
        self.returncode: int | None = None
        self.resume_previous_suspend_count: int | None = None
        self.stdout: Any = None
        self.stderr: Any = None

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        result = kernel32.WaitForSingleObject(wintypes.HANDLE(self._handle), 0)
        if result == WAIT_TIMEOUT:
            return None
        if result == WAIT_FAILED:
            raise ctypes.WinError(ctypes.get_last_error())
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(wintypes.HANDLE(self._handle), ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.returncode = int(code.value)
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        milliseconds = 0xFFFFFFFF if timeout is None else max(0, min(0xFFFFFFFE, int(timeout * 1000)))
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        result = kernel32.WaitForSingleObject(wintypes.HANDLE(self._handle), milliseconds)
        if result == WAIT_TIMEOUT:
            raise subprocess.TimeoutExpired(self.args, timeout)
        if result == WAIT_FAILED:
            raise ctypes.WinError(ctypes.get_last_error())
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(wintypes.HANDLE(self._handle), ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.returncode = int(code.value)
        return self.returncode

    def close(self) -> None:
        if self._handle:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            if not kernel32.CloseHandle(wintypes.HANDLE(self._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
            self._handle = 0
        for stream in (self.stdout, self.stderr):
            if stream is not None and not stream.closed:
                stream.close()


class WindowsJob:
    """Hard CPU, memory and single-process limits, configured before child resume."""

    def __init__(self, cpu_rate_percent: int, memory_limit_bytes: int, active_process_limit: int = 1):
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        self.kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, wintypes.INT, ctypes.c_void_p, wintypes.DWORD]
        self.kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel32.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, wintypes.INT, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.handle = self.kernel32.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.config_verified = False
        self.active_process_limit = active_process_limit
        try:
            info = _ExtendedLimitInformation()
            info.BasicLimitInformation.LimitFlags = (
                JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_JOB_MEMORY
                | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            )
            info.BasicLimitInformation.ActiveProcessLimit = active_process_limit
            info.ProcessMemoryLimit = memory_limit_bytes
            info.JobMemoryLimit = memory_limit_bytes
            if not self.kernel32.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                raise ctypes.WinError(ctypes.get_last_error())
            cpu = _CpuRateControlInformation(
                JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP,
                cpu_rate_percent * 100,
            )
            if not self.kernel32.SetInformationJobObject(self.handle, 15, ctypes.byref(cpu), ctypes.sizeof(cpu)):
                raise ctypes.WinError(ctypes.get_last_error())
            returned = wintypes.DWORD()
            cpu_check = _CpuRateControlInformation()
            if not self.kernel32.QueryInformationJobObject(self.handle, 15, ctypes.byref(cpu_check), ctypes.sizeof(cpu_check), ctypes.byref(returned)):
                raise ctypes.WinError(ctypes.get_last_error())
            memory_check = _ExtendedLimitInformation()
            if not self.kernel32.QueryInformationJobObject(self.handle, 9, ctypes.byref(memory_check), ctypes.sizeof(memory_check), ctypes.byref(returned)):
                raise ctypes.WinError(ctypes.get_last_error())
            basic = memory_check.BasicLimitInformation
            if (
                (cpu_check.ControlFlags & (JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP))
                != (JOB_OBJECT_CPU_RATE_CONTROL_ENABLE | JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP)
                or cpu_check.CpuRate != cpu_rate_percent * 100
                or memory_check.ProcessMemoryLimit != memory_limit_bytes
                or memory_check.JobMemoryLimit != memory_limit_bytes
                or not (basic.LimitFlags & JOB_OBJECT_LIMIT_ACTIVE_PROCESS)
                or basic.ActiveProcessLimit != active_process_limit
                or not (basic.LimitFlags & JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
            ):
                raise RuntimeError("Windows Job Object limit read-back mismatch")
            self.config_verified = True
        except Exception:
            self.close()
            raise

    def assign(self, process_handle: int) -> None:
        if not self.kernel32.AssignProcessToJobObject(self.handle, wintypes.HANDLE(process_handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self) -> None:
        if self.handle and not self.kernel32.TerminateJobObject(self.handle, 124):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self) -> None:
        if self.handle:
            if not self.kernel32.CloseHandle(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None


class AppContainerProfile:
    """Ephemeral no-capability AppContainer with a per-run read/write ACL boundary."""

    def __init__(
        self, sandbox: Path, *, read_only_roots: tuple[Path, ...] = (),
        write_roots: tuple[Path, ...] | None = None,
    ):
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        self.sandbox = Path(sandbox).resolve(strict=True)
        self.profile_name = "Muse.FFmpeg." + uuid.uuid4().hex
        self.sid = ctypes.c_void_p()
        self.sid_text = ""
        self.acl_removed = False
        self.acl_applied = False
        self.userenv = ctypes.WinDLL("userenv", use_last_error=True)
        create = self.userenv.CreateAppContainerProfile
        create.argtypes = [
            wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
            ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
        ]
        create.restype = ctypes.c_long
        self.userenv.DeleteAppContainerProfile.argtypes = [wintypes.LPCWSTR]
        self.userenv.DeleteAppContainerProfile.restype = ctypes.c_long
        self.userenv.GetAppContainerFolderPath.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.LPWSTR)]
        self.userenv.GetAppContainerFolderPath.restype = ctypes.c_long
        self.ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        self.ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        self.ole32.CoTaskMemFree.restype = None
        self.advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
        self.advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
        self.advapi32.FreeSid.argtypes = [ctypes.c_void_p]
        self.advapi32.FreeSid.restype = ctypes.c_void_p
        self.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        self.kernel32.LocalFree.restype = ctypes.c_void_p
        hr = create(self.profile_name, self.profile_name, "Temporary Muse media job", None, 0, ctypes.byref(self.sid))
        if hr != 0 or not self.sid:
            raise OSError(f"CreateAppContainerProfile HRESULT=0x{hr & 0xFFFFFFFF:08X}")
        try:
            string_sid = wintypes.LPWSTR()
            if not self.advapi32.ConvertSidToStringSidW(self.sid, ctypes.byref(string_sid)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                self.sid_text = string_sid.value
            finally:
                self.kernel32.LocalFree(ctypes.cast(string_sid, ctypes.c_void_p))
            folder_pointer = wintypes.LPWSTR()
            folder_hr = self.userenv.GetAppContainerFolderPath(self.sid_text, ctypes.byref(folder_pointer))
            if folder_hr != 0 or not folder_pointer:
                raise OSError(f"GetAppContainerFolderPath HRESULT=0x{folder_hr & 0xFFFFFFFF:08X}")
            try:
                self.local_app_data = Path(folder_pointer.value)
            finally:
                self.ole32.CoTaskMemFree(ctypes.cast(folder_pointer, ctypes.c_void_p))
            self.local_app_data.mkdir(parents=True, exist_ok=True)
            icacls = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "icacls.exe"
            self.acl_roots: list[tuple[Path, bool]] = []
            acl_rules: list[tuple[Path, str, str, bool, bool]] = []
            if write_roots is None:
                acl_rules.append((self.sandbox, "F", "staging", True, True))
            else:
                effective_write_roots = tuple(Path(path).resolve(strict=True) for path in write_roots)
                effective_read_roots = tuple(Path(path).resolve(strict=True) for path in read_only_roots)
                for path in (*effective_write_roots, *effective_read_roots):
                    if not path.is_relative_to(self.sandbox) or not path.is_dir():
                        raise ValueError("AppContainer ACL roots must be existing directories inside the run sandbox")
                acl_rules.append((self.sandbox, "RX", "sandbox", False, True))
                acl_rules.extend((path, "RX", "read-only", True, True) for path in effective_read_roots)
                acl_rules.extend((path, "F", "writable", True, True) for path in effective_write_roots)
            acl_rules.append((self.local_app_data, "F", "profile", False, False))
            for allowed_root, rights, label, recursive, is_sandbox in acl_rules:
                grant = f"*{self.sid_text}:(OI)(CI){rights}"
                command = [str(icacls), str(allowed_root), "/grant", grant]
                if recursive:
                    command.append("/T")
                command.append("/C")
                result = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
                )
                if result.returncode != 0:
                    raise RuntimeError(f"AppContainer {label} ACL grant failed (exit={result.returncode})")
                if is_sandbox:
                    self.acl_applied = True
                    self.acl_roots.append((allowed_root, recursive))
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        if not self.profile_name:
            return
        if self.acl_applied and self.sid_text:
            icacls = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "icacls.exe"
            for allowed_root, recursive in reversed(self.acl_roots):
                command = [str(icacls), str(allowed_root), "/remove", f"*{self.sid_text}"]
                if recursive:
                    command.append("/T")
                command.append("/C")
                remove = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
                )
                if remove.returncode != 0:
                    raise RuntimeError(f"AppContainer staging ACL cleanup failed (exit={remove.returncode})")
        self.acl_removed = True
        hr = self.userenv.DeleteAppContainerProfile(self.profile_name)
        if hr != 0:
            raise RuntimeError(f"DeleteAppContainerProfile HRESULT=0x{hr & 0xFFFFFFFF:08X}")
        if self.sid:
            self.advapi32.FreeSid(self.sid)
            self.sid = ctypes.c_void_p()
        self.profile_name = ""


def _duplicate_inheritable_handle(handle: int) -> int:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.DuplicateHandle.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.DuplicateHandle.restype = wintypes.BOOL
    duplicate = wintypes.HANDLE()
    current = kernel32.GetCurrentProcess()
    if not kernel32.DuplicateHandle(current, wintypes.HANDLE(handle), current, ctypes.byref(duplicate), 0, True, 2):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(duplicate.value)


def _stage_executable(argv: list[str], sandbox: Path) -> tuple[list[str], Path]:
    source = Path(argv[0]).resolve(strict=True)
    tool_dir = sandbox / "tools"
    tool_dir.mkdir(exist_ok=True)
    target = tool_dir / source.name
    if not target.is_file() or target.stat().st_size != source.stat().st_size:
        shutil.copy2(source, target)
    for library in source.parent.glob("*.dll"):
        destination = tool_dir / library.name
        if not destination.is_file() or destination.stat().st_size != library.stat().st_size:
            shutil.copy2(library, destination)
    rewritten = list(argv)
    rewritten[0] = str(target)
    return rewritten, tool_dir


def _resolve_python_runtime_source(source: Path) -> tuple[Path, Path | None]:
    """Resolve a Windows venv python.exe/pythonw.exe launcher via pyvenv.cfg to its base interpreter."""
    if source.name.casefold() not in {"python.exe", "pythonw.exe"}:
        return source, None
    candidates = [source.parent / "pyvenv.cfg"]
    if source.parent.name.casefold() in {"scripts", "bin"}:
        candidates.append(source.parent.parent / "pyvenv.cfg")
    cfg_path = next((item for item in candidates if item.is_file() and not item.is_symlink()), None)
    if cfg_path is None:
        return source, None
    home_raw: str | None = None
    for line in cfg_path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip().casefold() == "home":
            home_raw = value.strip()
            break
    if not home_raw:
        raise RuntimeError("Python venv pyvenv.cfg is missing a valid home entry")
    base_candidate = Path(home_raw) / source.name
    if base_candidate.is_symlink():
        raise RuntimeError("Python venv base interpreter must not be a symlink")
    try:
        base_exe = base_candidate.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError("Python venv base interpreter does not exist") from exc
    if not base_exe.is_file():
        raise RuntimeError("Python venv base interpreter is not a regular file")
    return base_exe, cfg_path.parent.resolve(strict=True)


def stage_python_runtime(
    executable: str | Path, sandbox: Path, *, include_site_packages: bool = False,
) -> tuple[Path, Path]:
    """Stage a compact Python runtime; site-packages are opt-in and approval-bound."""
    raw_source = Path(executable).resolve(strict=True)
    source, venv_root = _resolve_python_runtime_source(raw_source)
    runtime_root = sandbox / "runtime"
    runtime_root.mkdir(exist_ok=True)
    shutil.copy2(source, runtime_root / source.name)
    zip_archives = list(source.parent.glob("python*.zip"))
    for pattern in ("python*.dll", "python*.zip", "python*._pth", "vcruntime*.dll"):
        for item in source.parent.glob(pattern):
            if item.is_file():
                shutil.copy2(item, runtime_root / item.name)
    dll_source = source.parent / "DLLs"
    if dll_source.is_dir():
        shutil.copytree(
            dll_source, runtime_root / "DLLs", dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    lib_source = source.parent / "Lib"
    site_packages = lib_source / "site-packages"
    if zip_archives:
        if include_site_packages and site_packages.is_dir():
            shutil.copytree(
                site_packages, runtime_root / "Lib" / "site-packages", dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
    elif lib_source.is_dir():
        ignored = ["__pycache__", "*.pyc", "test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip"]
        if not include_site_packages:
            ignored.append("site-packages")
        shutil.copytree(
            lib_source, runtime_root / "Lib", dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(*ignored),
        )
    if include_site_packages and venv_root is not None:
        venv_site = venv_root / "Lib" / "site-packages"
        if venv_site.is_dir():
            shutil.copytree(
                venv_site, runtime_root / "Lib" / "site-packages", dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
    if not zip_archives and not (runtime_root / "Lib").is_dir():
        raise RuntimeError("Python runtime staging failed: standard library archive and directory are missing")
    return runtime_root / source.name, runtime_root




def launch_appcontainer_process(
    argv: list[str], *, cwd: Path, sandbox: Path, stdout_file: Any,
    stderr_file: Any, env: dict[str, str], cpu_rate_percent: int,
    memory_limit_bytes: int, active_process_limit: int = 1,
    appcontainer_enabled: bool = True, read_only_roots: tuple[Path, ...] = (),
    write_roots: tuple[Path, ...] | None = None,
) -> tuple[WindowsProcess, WindowsJob, AppContainerProfile | None, Path]:
    """Create suspended, assign to a configured job, then resume the child."""
    appcontainer = AppContainerProfile(
        sandbox, read_only_roots=read_only_roots, write_roots=write_roots,
    ) if appcontainer_enabled else None
    try:
        job = WindowsJob(cpu_rate_percent, memory_limit_bytes, active_process_limit)
    except Exception:
        if appcontainer is not None:
            appcontainer.close()
        raise
    process: WindowsProcess | None = None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    kernel32.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    kernel32.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
    kernel32.UpdateProcThreadAttribute.restype = wintypes.BOOL
    kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInformation)]
    kernel32.CreateProcessW.restype = wintypes.BOOL
    kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    kernel32.ResumeThread.restype = wintypes.DWORD
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.TerminateProcess.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    inherited: list[int] = []
    pipe_reads: dict[str, int | None] = {"stdout": None, "stderr": None}
    process: WindowsProcess | None = None
    null_handle = kernel32.CreateFileW(
        "NUL", 0x80000000, 0x3, None, 3, 0x80, None,
    )
    if null_handle == wintypes.HANDLE(-1).value:
        job.close()
        if appcontainer is not None:
            appcontainer.close()
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        kernel32.CreatePipe.argtypes = [
            ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.HANDLE),
            ctypes.POINTER(_SecurityAttributes), wintypes.DWORD,
        ]
        kernel32.CreatePipe.restype = wintypes.BOOL
        kernel32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
        kernel32.SetHandleInformation.restype = wintypes.BOOL
        import msvcrt

        def child_stream_handle(stream: Any, label: str) -> int:
            if stream == subprocess.PIPE:
                read_handle = wintypes.HANDLE()
                write_handle = wintypes.HANDLE()
                security_attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), None, True)
                if not kernel32.CreatePipe(
                    ctypes.byref(read_handle), ctypes.byref(write_handle),
                    ctypes.byref(security_attributes), 0,
                ):
                    raise ctypes.WinError(ctypes.get_last_error())
                if not kernel32.SetHandleInformation(read_handle, 0x1, 0):
                    kernel32.CloseHandle(read_handle)
                    kernel32.CloseHandle(write_handle)
                    raise ctypes.WinError(ctypes.get_last_error())
                pipe_reads[label] = int(read_handle.value)
                inherited.append(int(write_handle.value))
                return int(write_handle.value)
            if stream is None or stream == subprocess.DEVNULL:
                source_handle = int(null_handle)
            else:
                source_handle = int(msvcrt.get_osfhandle(stream.fileno()))
            duplicate = _duplicate_inheritable_handle(source_handle)
            inherited.append(duplicate)
            return duplicate

        stdout_handle = child_stream_handle(stdout_file, "stdout")
        stderr_handle = child_stream_handle(stderr_file, "stderr")
        stdin_handle = _duplicate_inheritable_handle(int(null_handle))
        inherited.append(stdin_handle)
        startup = _StartupInfoEx()
        startup.StartupInfo.cb = ctypes.sizeof(_StartupInfoEx)
        startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        startup.StartupInfo.hStdOutput = wintypes.HANDLE(stdout_handle)
        startup.StartupInfo.hStdError = wintypes.HANDLE(stderr_handle)
        startup.StartupInfo.hStdInput = wintypes.HANDLE(stdin_handle)
        size = ctypes.c_size_t()
        attribute_count = 2 if appcontainer is not None else 1
        kernel32.InitializeProcThreadAttributeList(None, attribute_count, 0, ctypes.byref(size))
        attribute_buffer = ctypes.create_string_buffer(size.value)
        attribute_pointer = ctypes.cast(attribute_buffer, ctypes.c_void_p)
        if not kernel32.InitializeProcThreadAttributeList(attribute_pointer, attribute_count, 0, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if appcontainer is not None:
                security = _SecurityCapabilities(appcontainer.sid, None, 0, 0)
                if not kernel32.UpdateProcThreadAttribute(
                    attribute_pointer, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                    ctypes.byref(security), ctypes.sizeof(security), None, None,
                ):
                    raise ctypes.WinError(ctypes.get_last_error())
            handle_array = (wintypes.HANDLE * len(inherited))(*(wintypes.HANDLE(x) for x in inherited))
            if not kernel32.UpdateProcThreadAttribute(
                attribute_pointer, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                ctypes.byref(handle_array), ctypes.sizeof(handle_array), None, None,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            startup.lpAttributeList = attribute_pointer
            command_line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
            child_env = dict(env)
            if appcontainer is not None:
                child_env["LOCALAPPDATA"] = str(appcontainer.local_app_data)
            environment_text = "\0".join(f"{key}={value}" for key, value in sorted(child_env.items(), key=lambda item: item[0].upper())) + "\0\0"
            environment = ctypes.create_unicode_buffer(environment_text)
            info = _ProcessInformation()
            flags = CREATE_SUSPENDED | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT | EXTENDED_STARTUPINFO_PRESENT
            if not kernel32.CreateProcessW(
                argv[0], command_line, None, None, True, flags,
                ctypes.cast(environment, ctypes.c_void_p), str(cwd),
                ctypes.cast(ctypes.byref(startup), ctypes.POINTER(_StartupInfo)), ctypes.byref(info),
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            process = WindowsProcess(int(info.hProcess), int(info.dwProcessId), argv)
            assigned = False
            try:
                job.assign(int(info.hProcess))
                assigned = True
                previous_suspend_count = kernel32.ResumeThread(info.hThread)
                if previous_suspend_count == 0xFFFFFFFF:
                    raise ctypes.WinError(ctypes.get_last_error())
                if previous_suspend_count != 1:
                    raise RuntimeError("primary thread was not suspended exactly once before Job Object assignment")
                process.resume_previous_suspend_count = int(previous_suspend_count)
            except Exception:
                if assigned:
                    job.terminate()
                else:
                    kernel32.TerminateProcess(info.hProcess, 125)
                kernel32.WaitForSingleObject(info.hProcess, 5000)
                raise
            finally:
                kernel32.CloseHandle(info.hThread)
        finally:
            kernel32.DeleteProcThreadAttributeList(attribute_pointer)
        for label, handle in pipe_reads.items():
            if handle is not None:
                fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
                setattr(process, label, os.fdopen(fd, "rb", buffering=0))
                pipe_reads[label] = None
    except Exception:
        if process is not None:
            process.close()
        job.close()
        if appcontainer is not None:
            appcontainer.close()
        raise
    finally:
        for handle in inherited:
            kernel32.CloseHandle(wintypes.HANDLE(handle))
        for handle in pipe_reads.values():
            if handle is not None:
                kernel32.CloseHandle(wintypes.HANDLE(handle))
        kernel32.CloseHandle(wintypes.HANDLE(null_handle))
    assert process is not None
    return process, job, appcontainer, Path(argv[0]).parent