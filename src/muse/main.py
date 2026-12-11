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


def _run_doctor(argv: Sequence[str]) -> int:
    from muse.creative_publish_studio import run_studio_doctor

    parser = argparse.ArgumentParser(prog="muse doctor", description="Read-only full-stack studio readiness diagnostic.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv))
    report = run_studio_doctor()
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    checks = report["checks"]
    print(f"Muse Studio Doctor | Python {report['python']['version']} | Free Disk: {report['workspace']['free_gb']} GB")
    print(f"  - FFmpeg:       {'READY' if checks['ffmpeg_ready'] else 'MISSING'} (encoders: {', '.join(report['ffmpeg']['encoders']) or 'none'})")
    print(f"  - Cover Studio: {'READY' if checks['cover_studio_ready'] else 'MISSING'} (Pillow {report['dependencies']['pillow']}, {report['fonts']['cjk_available_count']} CJK fonts)")
    print(f"  - Local Voice:  canto-tts-nano={'READY' if checks['cantonese_tts_ready'] else 'MISSING'}, whisper-small-cantonese={'READY' if checks['cantonese_asr_ready'] else 'MISSING'}")
    active = report.get("active_llm")
    print(f"  - Local LLM:    {active['service'] + ' -> ' + str(active['model_id']) if active else 'OFFLINE (offline creative engine ready)'}")
    print(f"  - ComfyUI:      {'ONLINE' if checks['comfyui_online'] else 'OFFLINE'} ({report['comfyui']['endpoint']})")
    for hint in report.get("hints") or []:
        print(f"  * {hint}")
    return 0


def _run_persona(argv: Sequence[str]) -> int:
    from muse.creative_cover_studio import list_persona_presets, resolve_persona_profile, scaffold_persona_file

    parser = argparse.ArgumentParser(prog="muse persona", description="Inspect or scaffold built-in creator persona presets.")
    parser.add_argument("--list", action="store_true", dest="do_list", help="List built-in persona presets")
    parser.add_argument("--show", default=None, help="Show details of a built-in preset or JSON file")
    parser.add_argument("--init", dest="init_preset", default=None, help="Scaffold a customizable JSON file from a built-in preset")
    parser.add_argument("--output", default=None, help="Destination JSON path for --init")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv))

    if args.init_preset:
        out_path = args.output or f"persona_{args.init_preset}.json"
        written = scaffold_persona_file(args.init_preset, out_path)
        payload = {"preset": args.init_preset, "written": str(written)}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else f"Scaffolded persona preset '{args.init_preset}' -> {written}")
        return 0
    if args.show:
        prof = resolve_persona_profile(args.show)
        print(json.dumps(prof, ensure_ascii=False, indent=2))
        return 0
    presets = list_persona_presets()
    if args.as_json:
        print(json.dumps(presets, ensure_ascii=False, indent=2))
        return 0
    for p in presets:
        print(f"  - {p['preset_id']:22s} {p['display_name']} | {p['language']} | theme={p['theme']} | brand={p['brand_tag']}")
    return 0


def _run_publish(argv: Sequence[str]) -> int:
    from muse.creative_publish_studio import build_publish_kit

    parser = argparse.ArgumentParser(
        prog="muse publish",
        description="Build offline studio_preview.html, Excel-safe publish_calendar.csv, copy cards, and Wan 2.1 shot queue.",
    )
    parser.add_argument("target_dir", help="Single delivery directory or batch output directory")
    parser.add_argument("--start-date", default=None, help="Schedule start date (YYYY-MM-DD, default: today)")
    parser.add_argument("--interval-days", type=int, default=1, help="Days between batch items (default: 1)")
    args = parser.parse_args(list(argv))
    summary = build_publish_kit(args.target_dir, start_date=args.start_date, interval_days=args.interval_days)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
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
        if cmd == "doctor":
            return _run_doctor(rest)
        if cmd == "persona":
            return _run_persona(rest)
        if cmd == "publish":
            return _run_publish(rest)

    parser = argparse.ArgumentParser(
        prog="muse",
        description="Muse personal AI companion (subcommands: doctor, llm-status, persona, copy, batch, video, publish)",
    )
    parser.add_argument("--check", action="store_true", help="validate local configuration and paths")
    parser.add_argument("--config", default="config/muse.toml", help="configuration TOML path")
    args = parser.parse_args(raw_argv)

    if not args.check:
        parser.print_help()
        print("\nCreative & Video Subcommands:")
        print("  python -m muse.main doctor      Read-only full-stack readiness diagnostic (FFmpeg, fonts, LLM, ComfyUI)")
        print("  python -m muse.main llm-status  Check Qwen4 ROCm (:8080), LM Studio (:1234), Ollama & ComfyUI")
        print("  python -m muse.main persona     List or scaffold built-in creator persona presets (--list / --init)")
        print("  python -m muse.main copy ...    Generate autonomous script, 4-platform copy & Wan 2.1 storyboard")
        print("  python -m muse.main batch ...   Multi-angle expansion / CSV batch copy, A/B covers & dual-aspect video factory")
        print("  python -m muse.main video ...   End-to-end Cantonese dual-aspect HD video + covers + contact sheets")
        print("  python -m muse.main publish ... Build offline studio_preview.html, Excel CSV schedule & Wan 2.1 shot queue")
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
