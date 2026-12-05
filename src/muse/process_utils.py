"""Small cross-platform helpers for quiet, explicitly managed child processes."""

from __future__ import annotations

import os
import subprocess


def no_console_window_kwargs() -> dict[str, int]:
    """Hide a Windows console child without changing its pipes or process lifecycle.

    GUI-launched Muse components can call console CLIs while still capturing
    stdin/stdout/stderr synchronously. CREATE_NO_WINDOW avoids a transient
    desktop console; on POSIX the helper adds no platform-specific arguments.
    """
    if os.name != "nt":
        return {}
    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"creationflags": flag} if flag else {}


def get_windows_oem_encoding() -> str | None:
    """Return the active Windows OEM code page (e.g. 'cp936') via GetOEMCP()."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return None
        code_page = int(windll.kernel32.GetOEMCP())
        return f"cp{code_page}" if code_page > 0 else None
    except (OSError, AttributeError, TypeError, ValueError):
        return None


def decode_subprocess_bytes(raw: bytes | bytearray | str | None, *, oem_encoding: str | None = None) -> str:
    """Decode subprocess output: strict UTF-8 -> Windows GetOEMCP() -> errors='replace'."""
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    data = bytes(raw)
    if not data:
        return ""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    oem = oem_encoding if oem_encoding is not None else get_windows_oem_encoding()
    if oem:
        try:
            return data.decode(oem)
        except (UnicodeDecodeError, LookupError):
            pass
        try:
            return data.decode(oem, errors="replace")
        except LookupError:
            pass
    return data.decode("utf-8", errors="replace")
