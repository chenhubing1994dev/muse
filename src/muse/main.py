"""Command-line entry point for Muse (backward-compatible `--check` plus creative/video subcommands)."""

from __future__ import annotations

import argparse
import json
import socket
import sys
import urllib.request
from pathlib import Path
from typing import Any, Sequence

from muse.config import load_config


def _probe_local_services_status() -> dict[str, Any]:
    """Read-only 0.45s loopback status check for Qwen4 ROCm (:8080), LM Studio (:1234), Ollama, and ComfyUI."""
    from muse.cantonese_copy_director import probe_local_chat_model

    llm_targets = [
        ("Qwen4_ROCm_极限版", "http://127.0.0.1:8080/v1", 8080),
        ("LM_Studio", "http://127.0.0.1:1234/v1", 1234),
        ("Muse_LlamaFallback", "http://127.0.0.1:1235/v1", 1235),
        ("Ollama", "http://127.0.0.1:11434/v1", 11434),
    ]
    llm_rows: list[dict[str, Any]] = []
    active_llm: dict[str, Any] | None = None
    for name, ep, port in llm_targets:
        model_id, reason = probe_local_chat_model(ep, probe_timeout=0.45)
        row = {
            "service": name,
            "endpoint": ep,
            "port": port,
            "online": bool(model_id),
            "model_id": model_id,
            "status": reason,
        }
        llm_rows.append(row)
        if model_id and active_llm is None:
            active_llm = row

    comfy_online = False
    comfy_status = "offline"
    sock = socket.socket()
    sock.settimeout(0.35)
    try:
        if sock.connect_ex(("127.0.0.1", 8188)) == 0:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open("http://127.0.0.1:8188/system_stats", timeout=0.6) as resp:
                comfy_online = resp.status == 200
                comfy_status = "ready" if comfy_online else f"http_{resp.status}"
    except Exception:
        comfy_status = "offline"
    finally:
        sock.close()

    return {
        "active_llm": active_llm,
        "llm_endpoints": llm_rows,
        "comfyui": {"endpoint": "http://127.0.0.1:8188", "online": comfy_online, "status": comfy_status},
    }


def _run_llm_status(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="muse llm-status", description="Read-only probe of local loopback LLM & ComfyUI endpoints.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv))
    status = _probe_local_services_status()
    if args.as_json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    active = status.get("active_llm")
    if active:
        print(f"Active LLM: {active['service']} -> {active['model_id']} ({active['endpoint']})")
    else:
        print("Active LLM: none online (will automatically use zero-boilerplate offline creative engine)")
    for row in status["llm_endpoints"]:
        state = f"ONLINE ({row['model_id']})" if row["online"] else f"OFFLINE ({row['status']})"
        print(f"  - {row['service']:20s} {row['endpoint']:26s} {state}")
    comfy = status["comfyui"]
    print(f"  - {'ComfyUI':20s} {comfy['endpoint']:26s} {'ONLINE' if comfy['online'] else 'OFFLINE'} ({comfy['status']})")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv:
        cmd = raw_argv[0]
        rest = raw_argv[1:]
        if cmd == "copy":
            from muse.cantonese_copy_director import main as copy_main

            return copy_main(rest)
        if cmd == "batch":
            from muse.creative_batch_factory import main as batch_main

            return batch_main(rest)
        if cmd == "video":
            from muse.cantonese_wan21_composer import main as video_main

            return video_main(rest)
        if cmd == "llm-status":
            return _run_llm_status(rest)

    parser = argparse.ArgumentParser(
        prog="muse",
        description="Muse personal AI companion (subcommands: copy, batch, video, llm-status)",
    )
    parser.add_argument("--check", action="store_true", help="validate local configuration and paths")
    parser.add_argument("--config", default="config/muse.toml", help="configuration TOML path")
    args = parser.parse_args(raw_argv)

    if not args.check:
        parser.print_help()
        print("\nCreative & Video Subcommands:")
        print("  python -m muse.main llm-status  Check Qwen4 ROCm (:8080), LM Studio (:1234), Ollama & ComfyUI")
        print("  python -m muse.main copy ...    Generate autonomous script, 4-platform copy & Wan 2.1 storyboard")
        print("  python -m muse.main batch ...   Multi-angle expansion / CSV batch copy, covers & dual-aspect video factory")
        print("  python -m muse.main video ...   End-to-end Cantonese dual-aspect HD video + covers + contact sheets")
        return 0

    config_path = Path(args.config)
    if not config_path.exists():
        example = Path("config/muse.example.toml")
        print(f"No local config at {config_path}. Copy {example} to config/muse.toml to begin.")
        return 0

    try:
        config = load_config(config_path)
    except (OSError, ValueError) as exc:
        print(f"Configuration check failed: {exc}", file=sys.stderr)
        return 2

    print(f"Muse {config['app']['name']} configuration is valid.")
    print("Scheduler: disabled" if not config["scheduler"]["enabled"] else "Scheduler: configured (no worker started)")
    print("No background service was started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
