"""Conservative host-resource probing and bounded worker concurrency decisions.

GPU memory is probed via native OS telemetry without guessing or inferring from
CPU/RAM, and never trusts 32-bit WMI AdapterRAM (4 GiB cap). When hardware VRAM
telemetry is unavailable, gpu_available_memory_bytes remains None and
gpu_memory_source is explicitly marked "unknown".
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
from dataclasses import dataclass
from typing import Any

from muse.process_utils import no_console_window_kwargs


@dataclass(frozen=True)
class HostResourceSnapshot:
    logical_cpu_count: int | None = None
    available_memory_bytes: int | None = None
    total_memory_bytes: int | None = None
    gpu_available_memory_bytes: int | None = None
    gpu_total_memory_bytes: int | None = None
    gpu_memory_source: str = "unknown"
    gpu_adapter_name: str | None = None
    gpu_memory_reason: str | None = None

    def __post_init__(self) -> None:
        for name in ("logical_cpu_count", "total_memory_bytes", "gpu_total_memory_bytes"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 1
            ):
                raise ValueError(f"{name} must be a positive integer or None")
        for name in ("available_memory_bytes", "gpu_available_memory_bytes"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ValueError(f"{name} must be a non-negative integer or None")
        if (self.available_memory_bytes is not None and self.total_memory_bytes is not None
                and self.available_memory_bytes > self.total_memory_bytes):
            raise ValueError("available memory cannot exceed total memory")


@dataclass(frozen=True)
class ResourceDecision:
    recommended_workers: int
    maximum_workers: int
    cpu_cap: int
    memory_cap: int
    status: str
    logical_cpu_count: int | None
    available_memory_bytes: int | None
    gpu_available_memory_bytes: int | None
    reasons: tuple[str, ...]
    gpu_total_memory_bytes: int | None = None
    gpu_memory_source: str = "unknown"
    gpu_adapter_name: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "recommended_workers": self.recommended_workers,
            "maximum_workers": self.maximum_workers,
            "cpu_cap": self.cpu_cap,
            "memory_cap": self.memory_cap,
            "status": self.status,
            "logical_cpu_count": self.logical_cpu_count,
            "available_memory_bytes": self.available_memory_bytes,
            "gpu_available_memory_bytes": self.gpu_available_memory_bytes,
            "gpu_total_memory_bytes": self.gpu_total_memory_bytes,
            "gpu_memory_source": self.gpu_memory_source,
            "gpu_adapter_name": self.gpu_adapter_name,
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True)
class ResourcePolicy:
    """A conservative concurrency ceiling; it never promises full machine saturation."""

    maximum_workers: int = 32
    reserve_cpu_cores: int = 1
    reserve_memory_bytes: int = 2 * 1024**3
    estimated_memory_per_worker_bytes: int = 512 * 1024**2

    def __post_init__(self) -> None:
        if (isinstance(self.maximum_workers, bool) or not isinstance(self.maximum_workers, int)
                or not 1 <= self.maximum_workers <= 32):
            raise ValueError("maximum_workers must be between 1 and 32")
        if (isinstance(self.reserve_cpu_cores, bool) or not isinstance(self.reserve_cpu_cores, int)
                or not 0 <= self.reserve_cpu_cores <= 32):
            raise ValueError("reserve_cpu_cores must be between 0 and 32")
        if (isinstance(self.reserve_memory_bytes, bool) or not isinstance(self.reserve_memory_bytes, int)
                or self.reserve_memory_bytes < 0):
            raise ValueError("reserve_memory_bytes must be a non-negative integer")
        if (isinstance(self.estimated_memory_per_worker_bytes, bool)
                or not isinstance(self.estimated_memory_per_worker_bytes, int)
                or self.estimated_memory_per_worker_bytes < 1):
            raise ValueError("estimated_memory_per_worker_bytes must be positive")

    def decide(self, snapshot: HostResourceSnapshot) -> ResourceDecision:
        if not isinstance(snapshot, HostResourceSnapshot):
            raise TypeError("snapshot must be a HostResourceSnapshot")

        reasons: list[str] = []
        if snapshot.logical_cpu_count is None:
            cpu_cap = 1
            reasons.append("cpu_unknown_conservative")
        else:
            cpu_cap = max(0, snapshot.logical_cpu_count - self.reserve_cpu_cores)
            if cpu_cap == 0:
                reasons.append("cpu_reserve_protected")

        if snapshot.available_memory_bytes is None:
            memory_cap = 1
            reasons.append("memory_unknown_conservative")
        else:
            usable_memory = snapshot.available_memory_bytes - self.reserve_memory_bytes
            memory_cap = max(0, usable_memory // self.estimated_memory_per_worker_bytes)
            if memory_cap == 0:
                reasons.append("memory_reserve_protected")

        recommended = min(self.maximum_workers, cpu_cap, memory_cap)
        status = ("cpu_pressure" if cpu_cap == 0 else "memory_pressure") if recommended == 0 else "ready"
        if snapshot.gpu_available_memory_bytes is None:
            reasons.append("gpu_memory_unverified")

        return ResourceDecision(
            recommended_workers=recommended,
            maximum_workers=self.maximum_workers,
            cpu_cap=cpu_cap,
            memory_cap=memory_cap,
            status=status,
            logical_cpu_count=snapshot.logical_cpu_count,
            available_memory_bytes=snapshot.available_memory_bytes,
            gpu_available_memory_bytes=snapshot.gpu_available_memory_bytes,
            gpu_total_memory_bytes=snapshot.gpu_total_memory_bytes,
            gpu_memory_source=snapshot.gpu_memory_source,
            gpu_adapter_name=snapshot.gpu_adapter_name,
            reasons=tuple(reasons),
        )


def _probe_memory() -> tuple[int | None, int | None]:
    """Return available/total physical memory without third-party packages."""
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        try:
            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            function = kernel32.GlobalMemoryStatusEx
            function.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
            function.restype = ctypes.c_int
            if function(ctypes.byref(status)):
                return int(status.ullAvailPhys), int(status.ullTotalPhys)
        except (AttributeError, OSError, TypeError, ValueError):
            return None, None
        return None, None

    try:
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        available_pages = int(os.sysconf("SC_AVPHYS_PAGES"))
        total_pages = int(os.sysconf("SC_PHYS_PAGES"))
        if page_size > 0 and available_pages >= 0 and total_pages > 0:
            return available_pages * page_size, total_pages * page_size
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    return None, None


def _probe_gpu_memory_dxgi() -> dict[str, Any] | None:
    """Query primary hardware GPU VRAM via Windows DXGI IDXGIAdapter3::QueryVideoMemoryInfo.

    Uses pure ctypes against system dxgi.dll (zero third-party packages, no WMI 4 GiB cap).
    Skips software adapters (DXGI_ADAPTER_FLAG_SOFTWARE = 0x2) and zero-VRAM virtual adapters.

    Telemetry definition (`available_bytes`):
    - Computed on `DXGI_MEMORY_SEGMENT_GROUP_LOCAL` (`MemorySegmentGroup=0`, `NodeIndex=0`) as:
        `available_bytes = max(0, info.Budget - info.CurrentUsage)`
    - `Budget` is the OS-assigned local VRAM budget for the current process (dynamically adjusted
      by WDDM based on system-wide pressure, typically slightly lower than physical
      `DedicatedVideoMemory`). `CurrentUsage` is the current process's local VRAM usage.
    - Therefore DXGI `available_bytes` represents the headroom this process can allocate in local
      VRAM before WDDM demotes allocations to shared memory — NOT raw machine-wide free VRAM.
    - Compare with `_probe_gpu_memory_registry_and_counter()` which computes
      `max(0, HardwareInformation.qwMemorySize - max(\\GPU Adapter Memory(*)\\Dedicated Usage))`
      (static physical VRAM minus system-wide dedicated usage across all processes). The two paths
      can legitimately differ by ~1-2 GiB on the same GPU.
    """
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        class LUID(ctypes.Structure):
            _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

        class DXGI_ADAPTER_DESC1(ctypes.Structure):
            _fields_ = [
                ("Description", ctypes.c_wchar * 128),
                ("VendorId", wintypes.UINT),
                ("DeviceId", wintypes.UINT),
                ("SubSysId", wintypes.UINT),
                ("Revision", wintypes.UINT),
                ("DedicatedVideoMemory", ctypes.c_size_t),
                ("DedicatedSystemMemory", ctypes.c_size_t),
                ("SharedSystemMemory", ctypes.c_size_t),
                ("AdapterLuid", LUID),
                ("Flags", wintypes.UINT),
            ]

        class DXGI_QUERY_VIDEO_MEMORY_INFO(ctypes.Structure):
            _fields_ = [
                ("Budget", ctypes.c_uint64),
                ("CurrentUsage", ctypes.c_uint64),
                ("AvailableForReservation", ctypes.c_uint64),
                ("CurrentReservation", ctypes.c_uint64),
            ]

        def _vtable_fn(ptr: int, index: int, restype: Any, *argtypes: Any) -> Any:
            vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable[index])

        iid_factory1 = GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
        iid_adapter3 = GUID(0x645967A4, 0x1392, 0x4310, (ctypes.c_ubyte * 8)(0xA7, 0x98, 0x80, 0x53, 0xCE, 0x3E, 0x93, 0xFD))

        dxgi = ctypes.WinDLL("dxgi")
        factory = ctypes.c_void_p()
        hr = dxgi.CreateDXGIFactory1(ctypes.byref(iid_factory1), ctypes.byref(factory))
        if hr != 0 or not factory.value:
            return None

        best: dict[str, Any] | None = None
        try:
            enum_adapters1 = _vtable_fn(factory.value, 12, ctypes.c_long, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))
            idx = 0
            while idx < 32:
                adapter = ctypes.c_void_p()
                ahr = enum_adapters1(factory.value, idx, ctypes.byref(adapter))
                if ahr != 0 or not adapter.value:
                    break
                try:
                    get_desc1 = _vtable_fn(adapter.value, 10, ctypes.c_long, ctypes.POINTER(DXGI_ADAPTER_DESC1))
                    desc = DXGI_ADAPTER_DESC1()
                    if get_desc1(adapter.value, ctypes.byref(desc)) == 0:
                        is_software = bool(desc.Flags & 0x2)
                        ded_total = int(desc.DedicatedVideoMemory)
                        if not is_software and ded_total > 0:
                            qi = _vtable_fn(adapter.value, 0, ctypes.c_long, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
                            adapter3 = ctypes.c_void_p()
                            if qi(adapter.value, ctypes.byref(iid_adapter3), ctypes.byref(adapter3)) == 0 and adapter3.value:
                                try:
                                    qvmi = _vtable_fn(
                                        adapter3.value, 14, ctypes.c_long,
                                        wintypes.UINT, wintypes.UINT, ctypes.POINTER(DXGI_QUERY_VIDEO_MEMORY_INFO),
                                    )
                                    info = DXGI_QUERY_VIDEO_MEMORY_INFO()
                                    # NodeIndex=0, MemorySegmentGroup=0 (DXGI_MEMORY_SEGMENT_GROUP_LOCAL)
                                    if qvmi(adapter3.value, 0, 0, ctypes.byref(info)) == 0 and int(info.Budget) > 0:
                                        avail = max(0, int(info.Budget) - int(info.CurrentUsage))
                                        candidate = {
                                            "available_bytes": avail,
                                            "total_bytes": ded_total,
                                            "source": "dxgi:IDXGIAdapter3.QueryVideoMemoryInfo",
                                            "adapter_name": str(desc.Description).strip() or None,
                                            "reason": None,
                                        }
                                        if best is None or candidate["total_bytes"] > best["total_bytes"]:
                                            best = candidate
                                finally:
                                    _vtable_fn(adapter3.value, 2, wintypes.ULONG)(adapter3.value)
                finally:
                    _vtable_fn(adapter.value, 2, wintypes.ULONG)(adapter.value)
                idx += 1
        finally:
            _vtable_fn(factory.value, 2, wintypes.ULONG)(factory.value)
        return best
    except Exception as exc:
        from muse.error_journal import record_suppressed_error
        record_suppressed_error("resource_governor.dxgi_probe", exc)
        return None


def _probe_gpu_memory_registry_and_counter() -> dict[str, Any] | None:
    """Fallback Windows VRAM probe: 64-bit Registry qwMemorySize + GPU Adapter Memory perf counter.

    Explicitly avoids 32-bit WMI AdapterRAM (4 GiB cap). If dedicated usage cannot be read,
    keeps available_bytes as None (unknown) rather than fabricating free VRAM from total VRAM.

    Telemetry definition (`available_bytes`) vs DXGI primary path:
    - Fallback formula: `max(0, HardwareInformation.qwMemorySize - max(\\GPU Adapter Memory(*)\\Dedicated Usage))`.
    - `qwMemorySize` is static 64-bit physical dedicated VRAM; `Dedicated Usage` is system-wide
      dedicated VRAM across all processes. By contrast, DXGI primary uses per-process WDDM
      `Budget - CurrentUsage` (OS-managed headroom). Fail-closed behavior is unchanged: if either
      total or usage cannot be read, returns `available_bytes=None` and `source="unknown"`.
    """
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None

    best_total: int | None = None
    best_name: str | None = None
    base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root:
            idx = 0
            while idx < 64:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as adapter_key:
                        qw, _ = winreg.QueryValueEx(adapter_key, "HardwareInformation.qwMemorySize")
                        if isinstance(qw, int) and not isinstance(qw, bool) and qw > 0:
                            try:
                                desc, _ = winreg.QueryValueEx(adapter_key, "DriverDesc")
                                desc_str = str(desc).strip() or None
                            except OSError:
                                desc_str = None
                            if best_total is None or qw > best_total:
                                best_total = qw
                                best_name = desc_str
                except OSError:
                    continue
    except OSError:
        return None

    if best_total is None:
        return None

    used_bytes: int | None = None
    try:
        proc = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue)"
                ".CounterSamples | Select-Object Path, CookedValue | ConvertTo-Json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            **no_console_window_kwargs(),
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = json.loads(proc.stdout)
            samples = parsed if isinstance(parsed, list) else ([parsed] if isinstance(parsed, dict) else [])
            vals = [
                int(s["CookedValue"])
                for s in samples
                if isinstance(s, dict) and isinstance(s.get("CookedValue"), (int, float)) and s["CookedValue"] >= 0
            ]
            if vals:
                used_bytes = max(vals)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError, TypeError):
        used_bytes = None

    if used_bytes is None:
        return {
            "available_bytes": None,
            "total_bytes": best_total,
            "source": "unknown",
            "adapter_name": best_name,
            "reason": "registry_qwMemorySize_found_but_dedicated_usage_counter_unavailable",
        }
    return {
        "available_bytes": max(0, best_total - used_bytes),
        "total_bytes": best_total,
        "source": "windows_registry_qwMemorySize+gpu_adapter_memory_counter",
        "adapter_name": best_name,
        "reason": None,
    }


def _probe_gpu_memory() -> dict[str, Any]:
    """Probe local GPU VRAM with explicit source attribution; fail-closed to unknown."""
    if os.name == "nt":
        dxgi_result = _probe_gpu_memory_dxgi()
        if dxgi_result is not None and dxgi_result.get("available_bytes") is not None:
            return dxgi_result
        fallback = _probe_gpu_memory_registry_and_counter()
        if fallback is not None:
            return fallback
        return {
            "available_bytes": None,
            "total_bytes": None,
            "source": "unknown",
            "adapter_name": None,
            "reason": "windows_dxgi_and_registry_probes_unavailable",
        }
    return {
        "available_bytes": None,
        "total_bytes": None,
        "source": "unknown",
        "adapter_name": None,
        "reason": "non_windows_gpu_probe_not_configured",
    }


def probe_host_resources() -> HostResourceSnapshot:
    """Take one best-effort local snapshot including attributed Windows/AMD GPU VRAM telemetry."""
    cpu_count = os.cpu_count()
    if isinstance(cpu_count, bool) or not isinstance(cpu_count, int) or cpu_count < 1:
        cpu_count = None
    available, total = _probe_memory()
    gpu = _probe_gpu_memory()
    return HostResourceSnapshot(
        logical_cpu_count=cpu_count,
        available_memory_bytes=available,
        total_memory_bytes=total,
        gpu_available_memory_bytes=gpu.get("available_bytes"),
        gpu_total_memory_bytes=gpu.get("total_bytes"),
        gpu_memory_source=str(gpu.get("source") or "unknown"),
        gpu_adapter_name=gpu.get("adapter_name"),
        gpu_memory_reason=gpu.get("reason"),
    )
