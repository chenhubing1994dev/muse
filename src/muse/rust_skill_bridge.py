"""Bounded local subprocess bridge from Python MuseCommander to Rust `muse_skill_cli`.

Never executes arbitrary commands or network calls. Uses literal argv, UTF-8 encoding,
`no_console_window_kwargs()`, bounded JSON stdin/stdout, and explicit provenance reporting
when the Rust binary is not built.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from muse.process_utils import no_console_window_kwargs

MAX_OUTPUT_BYTES = 1024 * 1024
_SKILL_LIB_CACHE: ctypes.CDLL | None = None
_SKILL_LIB_PROBED: bool = False
_SKILL_LIB_PATH: Path | None = None


def resolve_rust_skill_lib(*, explicit_path: str | Path | None = None) -> Path | None:
    """Locate a compiled `muse_skill_core` shared library for zero-subprocess FFI calls."""
    lib_name = (
        "muse_skill_core.dll"
        if os.name == "nt"
        else ("libmuse_skill_core.dylib" if os.uname().sysname == "Darwin" else "libmuse_skill_core.so")
    )
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    env_override = os.environ.get("MUSE_RUST_SKILL_LIB", "").strip()
    if env_override:
        candidates.append(Path(env_override))
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if target_dir:
        candidates.append(Path(target_dir) / "release" / lib_name)
        candidates.append(Path(target_dir) / "debug" / lib_name)
    temp_target = Path(tempfile.gettempdir()) / "muse-cargo-target"
    candidates.append(temp_target / "release" / lib_name)
    candidates.append(temp_target / "debug" / lib_name)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "crates" / "muse-skill-core" / "target" / "release" / lib_name)
    candidates.append(project_root / "crates" / "muse-skill-core" / "target" / "debug" / lib_name)

    for candidate in candidates:
        try:
            if candidate.is_file() and not candidate.is_symlink():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _load_rust_skill_lib() -> ctypes.CDLL | None:
    global _SKILL_LIB_CACHE, _SKILL_LIB_PROBED, _SKILL_LIB_PATH
    if _SKILL_LIB_PROBED:
        return _SKILL_LIB_CACHE
    _SKILL_LIB_PROBED = True
    if os.environ.get("MUSE_DISABLE_RUST_SKILL_DLL", "").strip().lower() in ("1", "true", "yes"):
        return None
    path = resolve_rust_skill_lib()
    if path is None:
        return None
    try:
        lib = ctypes.CDLL(str(path))
        lib.muse_skill_core_invoke_json.argtypes = [
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_size_t),
        ]
        lib.muse_skill_core_invoke_json.restype = ctypes.c_int
        lib.muse_skill_core_free_string.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        lib.muse_skill_core_free_string.restype = None
        _SKILL_LIB_CACHE = lib
        _SKILL_LIB_PATH = path
        return lib
    except (OSError, AttributeError):
        return None


def _invoke_dll(
    args: list[str],
    *,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    lib = _load_rust_skill_lib()
    if lib is None or not args:
        return None
    cmd_b = str(args[0]).encode("utf-8")
    arg_b = str(args[1]).encode("utf-8") if len(args) > 1 else b""
    payload_b = (
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else b""
    )
    out_ptr = ctypes.c_void_p(0)
    out_len = ctypes.c_size_t(0)
    rc = int(
        lib.muse_skill_core_invoke_json(
            cmd_b,
            len(cmd_b),
            arg_b,
            len(arg_b),
            payload_b,
            len(payload_b),
            ctypes.byref(out_ptr),
            ctypes.byref(out_len),
        )
    )
    raw_bytes = b""
    try:
        if out_ptr.value and out_len.value:
            raw_bytes = ctypes.string_at(out_ptr.value, out_len.value)
    finally:
        if out_ptr.value:
            lib.muse_skill_core_free_string(out_ptr, out_len)

    raw_text = raw_bytes.decode("utf-8", errors="replace").strip()
    if rc != 0:
        return {
            "ok": False,
            "available": True,
            "backend": "rust_muse_skill_core",
            "exit_code": rc,
            "error": raw_text[:500],
        }
    if len(raw_bytes) > MAX_OUTPUT_BYTES:
        return {
            "ok": False,
            "available": True,
            "backend": "rust_muse_skill_core",
            "error": "Rust skill CLI output exceeded 1 MiB limit",
        }
    data = json.loads(raw_text)
    if isinstance(data, dict):
        return {"available": True, "backend": "rust_muse_skill_core", **data}
    return {"ok": True, "available": True, "backend": "rust_muse_skill_core", "data": data}


def resolve_rust_skill_cli(*, explicit_path: str | Path | None = None) -> Path | None:
    """Locate a compiled `muse_skill_cli` binary without launching cargo."""
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path))
    env_override = os.environ.get("MUSE_RUST_SKILL_CLI", "").strip()
    if env_override:
        candidates.append(Path(env_override))
    exe_name = "muse_skill_cli.exe" if os.name == "nt" else "muse_skill_cli"
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if target_dir:
        candidates.append(Path(target_dir) / "release" / exe_name)
        candidates.append(Path(target_dir) / "debug" / exe_name)
    temp_target = Path(tempfile.gettempdir()) / "muse-cargo-target"
    candidates.append(temp_target / "release" / exe_name)
    candidates.append(temp_target / "debug" / exe_name)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "crates" / "muse-skill-core" / "target" / "release" / exe_name)
    candidates.append(project_root / "crates" / "muse-skill-core" / "target" / "debug" / exe_name)

    for candidate in candidates:
        try:
            if candidate.is_file() and not candidate.is_symlink():
                return candidate.resolve()
        except OSError:
            continue
    return None


def _invoke_cli(
    args: list[str],
    *,
    payload: dict[str, Any] | None = None,
    cli_path: str | Path | None = None,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    if cli_path is None and not os.environ.get("MUSE_RUST_SKILL_CLI", "").strip():
        dll_res = _invoke_dll(args, payload=payload)
        if dll_res is not None:
            return dll_res
    binary = resolve_rust_skill_cli(explicit_path=cli_path)
    if binary is None:
        return {
            "ok": False,
            "available": False,
            "backend": "unavailable",
            "error": "muse_skill_cli binary is not built or not found",
        }
    stdin_text = json.dumps(payload, ensure_ascii=False) if payload is not None else None
    proc = subprocess.run(
        [str(binary), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(1.0, float(timeout_seconds)),
        check=False,
        **no_console_window_kwargs(),
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "available": True,
            "backend": "rust_muse_skill_core",
            "exit_code": proc.returncode,
            "error": (proc.stderr or proc.stdout).strip()[:500],
        }
    raw = (proc.stdout or "").strip()
    if len(raw.encode("utf-8")) > MAX_OUTPUT_BYTES:
        return {
            "ok": False,
            "available": True,
            "backend": "rust_muse_skill_core",
            "error": "Rust skill CLI output exceeded 1 MiB limit",
        }
    data = json.loads(raw)
    if isinstance(data, dict):
        return {"available": True, "backend": "rust_muse_skill_core", **data}
    return {"ok": True, "available": True, "backend": "rust_muse_skill_core", "data": data}


def rust_health_report(*, cli_path: str | Path | None = None) -> dict[str, Any]:
    res = _invoke_cli(["health-report"], cli_path=cli_path)
    if not res.get("available"):
        return res
    entries = res.get("entries")
    if isinstance(entries, list):
        sorted_entries = sorted(
            (e for e in entries if isinstance(e, dict)),
            key=lambda e: str(e.get("id", "")),
        )
        skills = []
        for entry in sorted_entries:
            sid = str(entry.get("id", ""))
            blocked = bool(entry.get("blocked", False))
            health = entry.get("health")
            health_label = health if isinstance(health, str) else ("blocked" if blocked else "healthy")
            skills.append({
                "id": sid,
                "version": "0.1.0",
                "status": "blocked" if blocked else str(health_label).lower(),
                "resource_class": "cpu",
                "blocked_reason": entry.get("reason"),
            })
        return {
            "ok": not any(bool(e.get("blocked")) for e in sorted_entries),
            **res,
            "entries": sorted_entries,
            "skills": skills,
        }
    return {"ok": bool(res.get("ok", True)), **res}


def rust_validate_plan(plan: dict[str, Any], *, cli_path: str | Path | None = None) -> dict[str, Any]:
    return _invoke_cli(["validate-plan"], payload=plan, cli_path=cli_path)


def rust_next_batch(
    ready: list[dict[str, Any]],
    *,
    cpu_slots_free: int,
    gpu_state: str = "unknown",
    hard_cap: int = 32,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    return _invoke_cli(
        ["next-batch"],
        payload={
            "ready": ready,
            "resources": {"cpu_slots_free": int(cpu_slots_free), "gpu": str(gpu_state)},
            "hard_cap": int(hard_cap),
        },
        cli_path=cli_path,
    )


def rust_run_skill(
    skill_id: str,
    skill_input: dict[str, Any],
    *,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    return _invoke_cli(["run-skill", skill_id], payload=skill_input, cli_path=cli_path)


def rust_classify_video_qa(
    qa_input: dict[str, Any],
    *,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run deterministic Rust `skill.video.qa_classify` via `muse_skill_cli`."""
    return rust_run_skill("skill.video.qa_classify", qa_input, cli_path=cli_path)
