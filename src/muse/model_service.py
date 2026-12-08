"""Safe health probing for Muse's configured local model service."""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from muse.model_client import LMStudioClient, ModelError
from muse.process_utils import no_console_window_kwargs
from muse.ruflo_adapter import load_muse_model_config


def _is_loopback_model_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        _ = parsed.port
        if (parsed.scheme != "http" or not host or parsed.username or parsed.password
                or parsed.query or parsed.fragment or not parsed.path.rstrip("/").endswith("/v1")):
            return False
        return host.casefold() == "localhost" or ipaddress.ip_address(host).is_loopback
    except (TypeError, ValueError):
        return False


def probe_model_service(base_url: str, expected_model: str = "", *, timeout: float = 3.0) -> dict[str, Any]:
    """Probe only an explicit credential-free HTTP loopback OpenAI-compatible endpoint.

    The result intentionally omits endpoint host/port and raw exception text so it can
    safely be included in watchdog reports and reminder summaries.
    """
    if not isinstance(base_url, str) or not _is_loopback_model_url(base_url):
        return {"status": "endpoint_rejected", "provider": "local_openai_compatible",
                "model_configured": bool(expected_model), "model_available": False,
                "model_count": 0, "latency_ms": None}
    if not isinstance(expected_model, str):
        return {"status": "configuration_error", "provider": "local_openai_compatible",
                "model_configured": False, "model_available": False,
                "model_count": 0, "latency_ms": None}
    started = time.monotonic()
    try:
        models = LMStudioClient(base_url, timeout=max(0.1, min(float(timeout), 10.0))).list_models()
    except (ModelError, TypeError, ValueError):
        return {"status": "unavailable", "provider": "local_openai_compatible",
                "model_configured": bool(expected_model.strip()), "model_available": False,
                "model_count": 0, "latency_ms": round((time.monotonic() - started) * 1000, 2)}
    model_ids = [item.get("id") for item in models if isinstance(item, dict)
                 and isinstance(item.get("id"), str) and item.get("id")]
    available = not expected_model.strip() or expected_model in model_ids
    status = "healthy" if model_ids and available else "model_mismatch" if model_ids else "no_models"
    return {"status": status, "provider": "local_openai_compatible",
            "model_configured": bool(expected_model.strip()), "model_available": bool(model_ids) and available,
            "model_count": len(model_ids), "latency_ms": round((time.monotonic() - started) * 1000, 2)}


def _fetch_lmstudio_v0_model_states(base_url: str, *, timeout: float = 1.5) -> dict[str, str]:
    """Query LM Studio's loopback `/api/v0/models` to distinguish `loaded` vs `not-loaded` models."""
    if not isinstance(base_url, str) or not _is_loopback_model_url(base_url):
        return {}
    parsed = urlsplit(base_url)
    host = parsed.hostname
    if not host:
        return {}
    port = parsed.port or 80
    conn = http.client.HTTPConnection(host, port, timeout=max(0.2, min(float(timeout), 5.0)))
    try:
        conn.request("GET", "/api/v0/models")
        resp = conn.getresponse()
        if resp.status != 200:
            return {}
        raw = resp.read(256 * 1024)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except (OSError, http.client.HTTPException, ValueError):
        return {}
    finally:
        conn.close()
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return {}
    states: dict[str, str] = {}
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("state"), str):
            states[item["id"]] = item["state"].strip().lower()
    return states


def probe_configured_model_service(workspace: str) -> dict[str, Any]:
    """Load Muse's non-secret model route and probe it without starting/stopping processes."""
    try:
        config = load_muse_model_config(workspace)
    except (OSError, ValueError):
        return {"status": "configuration_error", "provider": "unknown",
                "model_configured": False, "model_available": False,
                "model_count": 0, "latency_ms": None}
    provider = config.get("provider", "")
    if provider not in {"llama_cpp", "lmstudio"}:
        return {"status": "not_managed", "provider": provider or "unspecified",
                "model_configured": bool(config.get("model")), "model_available": None,
                "model_count": 0, "latency_ms": None}
    base_url = config.get("base_url", "")
    result = probe_model_service(base_url, config.get("model", ""))
    result["provider"] = provider
    if provider == "lmstudio" and result.get("status") in {"healthy", "model_mismatch"}:
        v0_states = _fetch_lmstudio_v0_model_states(base_url, timeout=1.5)
        if v0_states and not any(st == "loaded" for st in v0_states.values()):
            result["status"] = "no_models"
            result["model_available"] = False
            result["model_count"] = 0
    return result


def find_lmstudio_cli(explicit_path: str | Path | None = None) -> Path | None:
    """Locate the local LM Studio `lms` CLI executable without invoking it."""
    candidates: list[Path] = []
    if explicit_path is not None:
        candidates.append(Path(explicit_path).expanduser())
    env_override = os.environ.get("MUSE_LMSTUDIO_CLI", "").strip()
    if env_override:
        candidates.append(Path(env_override).expanduser())
    found = shutil.which("lms")
    if found:
        candidates.append(Path(found))
    home = Path.home()
    candidates.extend([
        home / ".lmstudio" / "bin" / ("lms.exe" if os.name == "nt" else "lms"),
        home / ".cache" / "lm-studio" / "bin" / ("lms.exe" if os.name == "nt" else "lms"),
    ])
    for cand in candidates:
        try:
            if cand.is_file() and not cand.is_symlink():
                return cand.resolve()
        except OSError:
            continue
    return None


def probe_lmstudio_runtime(
    base_url: str = "http://127.0.0.1:1234/v1",
    *,
    timeout: float = 1.5,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    """Read-only probe of loopback LM Studio server state and loaded models.

    Never starts or stops LM Studio, and omits host/port/CLI paths from the
    returned payload so it is safe to expose via Dashboard telemetry.
    """
    lms_cli = find_lmstudio_cli(cli_path)
    if not isinstance(base_url, str) or not _is_loopback_model_url(base_url):
        return {
            "online": False,
            "status": "endpoint_rejected",
            "loaded_model_count": 0,
            "loaded_models": [],
            "lms_cli_available": lms_cli is not None,
            "latency_ms": None,
        }
    started = time.monotonic()
    try:
        models = LMStudioClient(base_url, timeout=max(0.1, min(float(timeout), 10.0))).list_models()
    except (ModelError, TypeError, ValueError):
        return {
            "online": False,
            "status": "offline",
            "loaded_model_count": 0,
            "loaded_models": [],
            "lms_cli_available": lms_cli is not None,
            "latency_ms": round((time.monotonic() - started) * 1000, 2),
        }
    raw_ids = [
        str(item.get("id"))[:120]
        for item in models
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("id").strip()
    ]
    v0_states = _fetch_lmstudio_v0_model_states(base_url, timeout=timeout) if raw_ids else {}
    model_ids = [
        mid for mid in raw_ids
        if (mid not in v0_states) or (v0_states[mid] == "loaded")
    ]
    status = "models_loaded" if model_ids else "idle_no_models"
    return {
        "online": True,
        "status": status,
        "loaded_model_count": len(model_ids),
        "installed_model_count": len(raw_ids),
        "loaded_models": model_ids[:8],
        "lms_cli_available": lms_cli is not None,
        "latency_ms": round((time.monotonic() - started) * 1000, 2),
    }


def unload_lmstudio_models(
    base_url: str = "http://127.0.0.1:1234/v1",
    *,
    timeout_seconds: float = 20.0,
    runner=subprocess.run,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    """Gracefully unload resident LM Studio models via `lms unload --all` to free VRAM.

    Never terminates the LM Studio application or server process; verifies model
    unloading by re-probing the loopback `/v1/models` endpoint.
    """
    before = probe_lmstudio_runtime(base_url, timeout=1.5, cli_path=cli_path)
    if before["status"] == "endpoint_rejected":
        return {"status": "endpoint_rejected", "unloaded": False, "before": before, "after": before}
    if not before["online"] or before["loaded_model_count"] == 0:
        return {"status": "already_idle", "unloaded": True, "before": before, "after": before}

    lms_cli = find_lmstudio_cli(cli_path)
    if lms_cli is None:
        return {
            "status": "cli_missing",
            "unloaded": False,
            "reason": "lms CLI not found; unload models manually in LM Studio to free VRAM",
            "before": before,
            "after": before,
        }

    bounded_timeout = max(5.0, min(float(timeout_seconds), 60.0))
    try:
        completed = runner(
            [str(lms_cli), "unload", "--all"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=bounded_timeout,
            check=False,
            stdin=subprocess.DEVNULL,
            **no_console_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "status": "failed",
            "unloaded": False,
            "reason": f"lms unload failed ({type(exc).__name__})",
            "before": before,
            "after": probe_lmstudio_runtime(base_url, timeout=1.5, cli_path=cli_path),
        }

    if completed.returncode != 0:
        return {
            "status": "failed",
            "unloaded": False,
            "reason": f"lms unload exited with code {completed.returncode}",
            "before": before,
            "after": probe_lmstudio_runtime(base_url, timeout=1.5, cli_path=cli_path),
        }

    deadline = time.monotonic() + min(10.0, bounded_timeout)
    after = probe_lmstudio_runtime(base_url, timeout=1.5, cli_path=cli_path)
    while after["online"] and after["loaded_model_count"] > 0 and time.monotonic() < deadline:
        time.sleep(0.5)
        after = probe_lmstudio_runtime(base_url, timeout=1.5, cli_path=cli_path)

    if not after["online"] or after["loaded_model_count"] == 0:
        return {"status": "unloaded", "unloaded": True, "before": before, "after": after}
    return {
        "status": "unconfirmed",
        "unloaded": False,
        "reason": "LM Studio still reports loaded models after lms unload --all",
        "before": before,
        "after": after,
    }
