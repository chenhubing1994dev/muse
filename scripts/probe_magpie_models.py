"""Probe Magpie local gateway models and sync verified fallback models for Muse."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import ipaddress
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = "http://127.0.0.1:3425/v1"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "config" / "magpie-fallback.json"
DEFAULT_OPENCODE_PATH = PROJECT_ROOT / "config" / "opencode.local.jsonc"


def _validate_loopback_base_url(base_url: str) -> str:
    parsed = urllib.parse.urlsplit(base_url.strip())
    host = parsed.hostname or ""
    if parsed.scheme != "http" or not host or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"Only credential-free loopback http URLs are allowed, got: {base_url!r}")
    is_loopback = host.casefold() == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError(f"Non-loopback host rejected: {host!r}")
    return base_url.strip().rstrip("/")


def _build_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _headers(api_key: str | None = None, *, has_body: bool = False) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if has_body:
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def fetch_models(base_url: str, *, timeout: float = 5.0, api_key: str | None = None) -> list[dict[str, Any]]:
    opener = _build_opener()
    req = urllib.request.Request(f"{base_url}/models", headers=_headers(api_key), method="GET")
    with opener.open(req, timeout=timeout) as resp:
        payload = json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))
    items = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    models: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
            models.append({
                "id": item["id"].strip(),
                "owned_by": str(item.get("owned_by") or ""),
            })
    return models


def _extract_error_reason(raw: str, status_code: int) -> str:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                msg = err.get("message") or err.get("code") or err.get("type")
                if msg:
                    return f"HTTP {status_code}: {str(msg).strip()[:140]}"
            elif isinstance(err, str) and err.strip():
                return f"HTTP {status_code}: {err.strip()[:140]}"
            msg = data.get("message")
            if isinstance(msg, str) and msg.strip():
                return f"HTTP {status_code}: {msg.strip()[:140]}"
    except Exception:
        pass
    snippet = " ".join(raw.split())[:140]
    return f"HTTP {status_code}: {snippet}" if snippet else f"HTTP {status_code}"


def probe_single_model(
    base_url: str,
    model_info: dict[str, Any],
    *,
    timeout: float = 15.0,
    api_key: str | None = None,
) -> dict[str, Any]:
    model_id = model_info["id"]
    owned_by = model_info.get("owned_by", "")
    opener = _build_opener()
    body = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "temperature": 0,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers=_headers(api_key, has_body=True),
        method="POST",
    )
    started = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
            latency_ms = int((time.monotonic() - started) * 1000)
            if resp.status != 200:
                return {
                    "id": model_id,
                    "owned_by": owned_by,
                    "ok": False,
                    "latency_ms": latency_ms,
                    "reason": _extract_error_reason(raw, resp.status),
                }
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                # Some gateways return SSE frames even for non-stream requests.
                if "data:" in raw and '"choices"' in raw:
                    return {
                        "id": model_id,
                        "owned_by": owned_by,
                        "ok": True,
                        "latency_ms": latency_ms,
                        "preview": "(stream)",
                    }
                return {
                    "id": model_id,
                    "owned_by": owned_by,
                    "ok": False,
                    "latency_ms": latency_ms,
                    "reason": "Invalid JSON response",
                }
            if isinstance(data, dict) and data.get("error"):
                return {
                    "id": model_id,
                    "owned_by": owned_by,
                    "ok": False,
                    "latency_ms": latency_ms,
                    "reason": _extract_error_reason(raw, 200),
                }
            choices = data.get("choices") if isinstance(data, dict) else None
            if not isinstance(choices, list) or not choices:
                return {
                    "id": model_id,
                    "owned_by": owned_by,
                    "ok": False,
                    "latency_ms": latency_ms,
                    "reason": "Empty choices in response",
                }
            msg = choices[0].get("message") if isinstance(choices[0], dict) else None
            content = ""
            if isinstance(msg, dict):
                content = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
            return {
                "id": model_id,
                "owned_by": owned_by,
                "ok": True,
                "latency_ms": latency_ms,
                "preview": " ".join(content.split())[:60],
            }
    except urllib.error.HTTPError as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        raw = ""
        try:
            raw = exc.read(65536).decode("utf-8", errors="replace")
        except Exception:
            pass
        return {
            "id": model_id,
            "owned_by": owned_by,
            "ok": False,
            "latency_ms": latency_ms,
            "reason": _extract_error_reason(raw, exc.code),
        }
    except Exception as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        return {
            "id": model_id,
            "owned_by": owned_by,
            "ok": False,
            "latency_ms": latency_ms,
            "reason": f"{type(exc).__name__}: {str(exc)[:120]}",
        }


def sync_opencode_fallbacks(
    opencode_path: Path,
    base_url: str,
    available_models: list[dict[str, Any]],
) -> None:
    if not opencode_path.is_file():
        return
    data = json.loads(opencode_path.read_text(encoding="utf-8"))
    providers = data.setdefault("provider", {})
    if available_models:
        model_entries: dict[str, Any] = {}
        for item in available_models:
            mid = item["id"]
            model_entries[mid] = {
                "name": f"{mid} (Magpie fallback)",
                "tool_call": True,
            }
        providers["magpie-fallback"] = {
            "name": "Magpie Verified Fallback Models",
            "npm": "@ai-sdk/openai-compatible",
            "options": {
                "baseURL": base_url,
            },
            "models": model_entries,
        }
    else:
        providers.pop("magpie-fallback", None)
    opencode_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe Magpie models and write verified fallback list for Muse.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Magpie loopback OpenAI base URL")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-model request timeout in seconds")
    parser.add_argument("--workers", type=int, default=10, help="Concurrent probe workers (1-20)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH, help="Output JSON path")
    parser.add_argument("--sync-opencode", action="store_true", help="Also sync verified models into config/opencode.local.jsonc")
    parser.add_argument("--opencode-path", type=Path, default=DEFAULT_OPENCODE_PATH, help="OpenCode local config path")
    parser.add_argument("--api-key-env", default="", help="Optional env var name holding a Magpie caller key")
    args = parser.parse_args(argv)

    base_url = _validate_loopback_base_url(args.base_url)
    workers = max(1, min(int(args.workers), 20))
    api_key = os.environ.get(args.api_key_env, "").strip() if args.api_key_env else None

    print(f"[Magpie Probe] Fetching model list from {base_url}/models ...")
    try:
        models = fetch_models(base_url, timeout=5.0, api_key=api_key)
    except Exception as exc:
        print(f"[Magpie Probe] Failed to reach Magpie gateway at {base_url}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print(f"[Magpie Probe] Found {len(models)} models. Probing with {workers} workers (timeout={args.timeout}s)...")
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(probe_single_model, base_url, m, timeout=args.timeout, api_key=api_key)
            for m in models
        ]
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            results.append(res)
            tag = "OK  " if res["ok"] else "FAIL"
            detail = f"{res['latency_ms']}ms | {res.get('preview', '')}" if res["ok"] else f"{res['latency_ms']}ms | {res.get('reason', '')}"
            print(f"  [{tag}] {res['id']} ({detail})")

    available = sorted(
        [
            {
                "id": r["id"],
                "owned_by": r["owned_by"],
                "latency_ms": r["latency_ms"],
                "preview": r.get("preview", ""),
            }
            for r in results
            if r["ok"]
        ],
        key=lambda x: x["latency_ms"],
    )
    failed = sorted(
        [
            {
                "id": r["id"],
                "owned_by": r["owned_by"],
                "latency_ms": r["latency_ms"],
                "reason": r.get("reason", ""),
            }
            for r in results
            if not r["ok"]
        ],
        key=lambda x: x["id"],
    )

    report = {
        "base_url": base_url,
        "probed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_models": len(models),
        "available_count": len(available),
        "available_models": available,
        "failed_models": failed,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n[Magpie Probe] Summary: {len(available)}/{len(models)} models available.")
    print(f"[Magpie Probe] Saved fallback list to {args.output}")

    if args.sync_opencode:
        sync_opencode_fallbacks(args.opencode_path, base_url, available)
        print(f"[Magpie Probe] Synced {len(available)} fallback models to {args.opencode_path} (provider: magpie-fallback)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
