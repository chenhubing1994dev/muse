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
    from muse.creative_studio_ops import package_delivery_zip

    parser = argparse.ArgumentParser(
        prog="muse publish",
        description="Build offline studio_preview.html, Excel-safe CSV schedule, FCPXML timeline, chapters, Wan 2.1 queue & optional ZIP.",
    )
    parser.add_argument("target_dir", help="Single delivery directory or batch output directory")
    parser.add_argument("--start-date", default=None, help="Schedule start date (YYYY-MM-DD, default: today)")
    parser.add_argument("--interval-days", type=int, default=1, help="Days between batch items (default: 1)")
    parser.add_argument("--zip", action="store_true", dest="make_zip", help="Also package a SHA-256 verified portable delivery .zip")
    parser.add_argument("--zip-output", default=None, help="Optional custom output .zip path")
    parser.add_argument("--include-intermediates", action="store_true", help="Include raw WAV/SRT/ASS intermediates in --zip")
    args = parser.parse_args(list(argv))
    summary = build_publish_kit(args.target_dir, start_date=args.start_date, interval_days=args.interval_days)
    if args.make_zip:
        summary["portable_zip"] = package_delivery_zip(
            args.target_dir,
            output_zip=args.zip_output,
            include_intermediates=bool(args.include_intermediates),
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _run_shots(argv: Sequence[str]) -> int:
    from muse.creative_studio_ops import scan_shot_library, select_shots_for_topic

    parser = argparse.ArgumentParser(
        prog="muse shots",
        description="Read-only local MP4 footage library scanner and topic-aware shot selector.",
    )
    parser.add_argument("--scan", action="append", required=True, help="Directory (or MP4) to scan (repeatable)")
    parser.add_argument("--topic", default=None, help="Optional topic for ranked shot selection")
    parser.add_argument("--pick", type=int, default=3, help="Number of top shots to pick when --topic is set (default: 3)")
    parser.add_argument("--aspect", choices=("any", "landscape", "portrait", "square"), default="any", help="Preferred aspect ratio")
    parser.add_argument("--min-duration", type=float, default=1.5, help="Minimum clip duration in seconds (default: 1.5)")
    parser.add_argument("--no-recursive", action="store_true", help="Scan only top-level directory")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv))
    catalog = scan_shot_library(args.scan, recursive=not args.no_recursive, min_duration=args.min_duration)
    selected = select_shots_for_topic(catalog, args.topic, count=args.pick, prefer_aspect=args.aspect, min_duration=args.min_duration) if args.topic else []
    payload = {**catalog, "selected": selected} if args.topic else catalog
    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"Shot Library: {catalog['total_clips']} unique clips (skipped/duplicate: {catalog['skipped_or_duplicate']})")
    rows = selected if args.topic else catalog["clips"][:10]
    for c in rows:
        extra = f" | match={c['match_score']}" if "match_score" in c else ""
        print(f"  - {c['name']} ({c['width']}x{c['height']} {c['aspect']}, {c['duration']}s, Q={c['quality_score']}{extra}) -> {c['path']}")
    return 0


def _run_wan_queue(argv: Sequence[str]) -> int:
    from muse.creative_studio_ops import execute_wan21_queue

    parser = argparse.ArgumentParser(
        prog="muse wan-queue",
        description="Validate 12GB-VRAM Wan 2.1 shot queues, export ComfyUI workflows, and optionally submit to local ComfyUI (:8188).",
    )
    parser.add_argument("source", help="Delivery directory or path to publish_kit/wan21_shots_queue.json")
    parser.add_argument("--aspect", choices=("16:9", "9:16"), default="16:9", help="Target generation aspect (default: 16:9)")
    parser.add_argument("--output-dir", default=None, help="Optional output directory for workflows and rendered shots")
    parser.add_argument("--comfy-endpoint", default="http://127.0.0.1:8188", help="Loopback ComfyUI endpoint")
    parser.add_argument("--execute", action="store_true", help="Submit pending shots to already-running ComfyUI (:8188)")
    parser.add_argument("--no-resume", action="store_true", help="Do not skip already-rendered shots")
    parser.add_argument("--auto-compose", action="store_true", help="Auto-compose dual-aspect Cantonese video after shots render")
    args = parser.parse_args(list(argv))
    res = execute_wan21_queue(
        args.source,
        aspect=args.aspect,
        output_dir=args.output_dir,
        comfy_endpoint=args.comfy_endpoint,
        resume=not args.no_resume,
        execute=bool(args.execute),
        auto_compose=bool(args.auto_compose),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _peel_studio_flags(argv: Sequence[str]) -> tuple[dict[str, Any], list[str]]:
    """Extract optional V5 studio flags (--persona, --cover-theme, --cover-ab, --generate-covers, --publish-kit, --auto-shots-dir)."""
    studio: dict[str, Any] = {
        "persona_spec": None,
        "cover_theme": None,
        "cover_ab": False,
        "generate_covers": False,
        "publish_kit": False,
        "auto_shots_dir": None,
        "auto_shots_count": 3,
        "auto_kinetic_shots": False,
        "use_feedback": False,
        "feedback_ledger": None,
    }
    rest: list[str] = []
    i = 0
    raw = list(argv)
    while i < len(raw):
        tok = raw[i]
        if tok in {"--persona", "--persona-file"} and i + 1 < len(raw):
            studio["persona_spec"] = raw[i + 1]
            i += 2
        elif tok == "--cover-theme" and i + 1 < len(raw):
            studio["cover_theme"] = raw[i + 1]
            i += 2
        elif tok == "--auto-shots-dir" and i + 1 < len(raw):
            studio["auto_shots_dir"] = raw[i + 1]
            i += 2
        elif tok == "--auto-shots-count" and i + 1 < len(raw):
            studio["auto_shots_count"] = int(raw[i + 1])
            i += 2
        elif tok == "--cover-ab":
            studio["cover_ab"] = True
            studio["generate_covers"] = True
            i += 1
        elif tok == "--generate-covers":
            studio["generate_covers"] = True
            i += 1
        elif tok == "--publish-kit":
            studio["publish_kit"] = True
            i += 1
        elif tok == "--auto-kinetic-shots":
            studio["auto_kinetic_shots"] = True
            i += 1
        elif tok == "--use-feedback":
            studio["use_feedback"] = True
            i += 1
        elif tok == "--feedback-ledger" and i + 1 < len(raw):
            studio["feedback_ledger"] = raw[i + 1]
            studio["use_feedback"] = True
            i += 2
        else:
            rest.append(tok)
            i += 1
    return studio, rest


def _extract_flag_value(argv: Sequence[str], flag: str) -> str | None:
    for idx, tok in enumerate(argv):
        if tok == flag and idx + 1 < len(argv):
            return argv[idx + 1]
        if tok.startswith(flag + "="):
            return tok.split("=", 1)[1]
    return None


def _run_copy_studio(argv: Sequence[str]) -> int:
    from muse.cantonese_copy_director import main as copy_main

    studio, forwarded = _peel_studio_flags(argv)
    persona = None
    if studio["persona_spec"]:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(studio["persona_spec"])
        if persona.get("brand_tag") and not _extract_flag_value(forwarded, "--brand-tag"):
            forwarded.extend(["--brand-tag", str(persona["brand_tag"])])
        if persona.get("audience") and not _extract_flag_value(forwarded, "--audience"):
            forwarded.extend(["--audience", str(persona["audience"])])
        if persona.get("language") and not _extract_flag_value(forwarded, "--language"):
            forwarded.extend(["--language", str(persona["language"])])

    if studio["use_feedback"]:
        from muse.creative_performance_loop import DEFAULT_LEDGER_PATH, resolve_feedback_defaults

        fb = resolve_feedback_defaults(studio["feedback_ledger"] or DEFAULT_LEDGER_PATH)
        if fb["has_history"]:
            if not _extract_flag_value(forwarded, "--creative-style"):
                forwarded.extend(["--creative-style", fb["recommended_style"]])
            if not studio["cover_theme"]:
                studio["cover_theme"] = fb["recommended_theme"]

    rc = copy_main(forwarded)
    if rc != 0:
        return rc
    out_dir_str = _extract_flag_value(forwarded, "--output-dir")
    if not out_dir_str or not any([persona, studio["generate_covers"], studio["cover_ab"], studio["publish_kit"], studio["cover_theme"]]):
        return 0
    out_dir = Path(out_dir_str)
    pack_path = out_dir / "creative_pack.json"
    if not pack_path.is_file():
        return 0
    pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
    if persona:
        from muse.creative_cover_studio import apply_persona_post_audit

        pack = apply_persona_post_audit(pack, persona)
        pack_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    covers = None
    if studio["generate_covers"] or studio["cover_ab"] or studio["cover_theme"]:
        from muse.creative_cover_studio import generate_dual_aspect_covers, write_delivery_handoff_readme

        eff_theme = str(studio["cover_theme"] or (persona or {}).get("theme") or "obsidian_gold")
        bili_cands = ((pack.get("platforms") or {}).get("bilibili") or {}).get("title_candidates") or []
        alt_title = str(bili_cands[1])[:18] if len(bili_cands) >= 2 else None
        covers = generate_dual_aspect_covers(
            title=str(pack.get("title_card") or pack.get("topic") or "Muse 專題"),
            output_dir=out_dir,
            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
            subtitle=str(pack.get("outro_card") or ""),
            badge=(persona or {}).get("badge") or f"{pack.get('target_seconds', 35)}s 實戰",
            accent_hex=(persona or {}).get("accent_hex"),
            theme=eff_theme,
            alt_title=alt_title,
            generate_ab_sheet=bool(studio["cover_ab"]),
        )
        write_delivery_handoff_readme(output_dir=out_dir, creative_pack=pack, covers=covers)
    if studio["publish_kit"] or covers is not None:
        from muse.creative_publish_studio import build_publish_kit

        build_publish_kit(out_dir)
    return 0


def _run_video_studio(argv: Sequence[str]) -> int:
    from muse.cantonese_wan21_composer import main as video_main

    studio, forwarded = _peel_studio_flags(argv)
    persona = None
    if studio["persona_spec"]:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(studio["persona_spec"])
        if persona.get("brand_tag") and not _extract_flag_value(forwarded, "--brand-tag"):
            forwarded.extend(["--brand-tag", str(persona["brand_tag"])])
        if persona.get("audience") and not _extract_flag_value(forwarded, "--audience"):
            forwarded.extend(["--audience", str(persona["audience"])])
        if persona.get("language") and not _extract_flag_value(forwarded, "--language"):
            forwarded.extend(["--language", str(persona["language"])])

    if studio["auto_shots_dir"] and not _extract_flag_value(forwarded, "--shot") and not _extract_flag_value(forwarded, "--shots-dir"):
        from muse.creative_studio_ops import scan_shot_library, select_shots_for_topic

        topic = _extract_flag_value(forwarded, "--topic") or ""
        catalog = scan_shot_library([studio["auto_shots_dir"]])
        picks = select_shots_for_topic(catalog, topic, count=int(studio["auto_shots_count"]))
        for clip in picks:
            forwarded.extend(["--shot", clip["path"]])
    elif studio["auto_kinetic_shots"] and not _extract_flag_value(forwarded, "--shot") and not _extract_flag_value(forwarded, "--shots-dir"):
        from muse.creative_motion_shots import synthesize_kinetic_motion_shots

        out_dir_str = _extract_flag_value(forwarded, "--output-dir") or "artifacts/kinetic_video"
        out_root = Path(out_dir_str)
        topic = _extract_flag_value(forwarded, "--topic")
        kps = [forwarded[i + 1] for i, t in enumerate(forwarded[:-1]) if t == "--key-point"]
        eff_theme = str(studio["cover_theme"] or (persona or {}).get("theme") or "obsidian_gold")
        eff_brand = str(_extract_flag_value(forwarded, "--brand-tag") or (persona or {}).get("brand_tag") or "MUSE STUDIO")
        storyboard: list[dict[str, Any]] = []

        # Pre-generate creative_pack once when --topic is used so kinetic shots match actual storyboard beats
        if topic:
            from muse.cantonese_copy_director import compose_autonomous_creative_pack, write_creative_pack_artifacts
            from muse.creative_cover_studio import apply_persona_post_audit

            eff_style = _extract_flag_value(forwarded, "--creative-style") or "editorial"
            if studio["use_feedback"] and not _extract_flag_value(forwarded, "--creative-style"):
                from muse.creative_performance_loop import DEFAULT_LEDGER_PATH, resolve_feedback_defaults

                fb = resolve_feedback_defaults(studio["feedback_ledger"] or DEFAULT_LEDGER_PATH)
                if fb["has_history"]:
                    eff_style = fb["recommended_style"]

            pack = compose_autonomous_creative_pack(
                topic,
                audience=str(_extract_flag_value(forwarded, "--audience") or (persona or {}).get("audience") or "創作者同埋自媒體人"),
                style=eff_style,
                language=str(_extract_flag_value(forwarded, "--language") or (persona or {}).get("language") or "zh-HK"),
                key_points=kps,
                brand_tag=eff_brand,
                target_seconds=int(_extract_flag_value(forwarded, "--target-seconds") or 35),
                llm_endpoint=_extract_flag_value(forwarded, "--llm-endpoint") or "auto",
                thinking_mode=_extract_flag_value(forwarded, "--thinking") or "off",
            )
            pack = apply_persona_post_audit(pack, persona)
            write_creative_pack_artifacts(pack, out_root)
            kps = list(pack.get("key_points") or kps)
            storyboard = list(pack.get("visual_storyboard") or [])
            narr_path = out_root / "narration_script.txt"
            narr_path.write_text(str(pack.get("narration_script") or "").strip() + "\n", encoding="utf-8")
            # Replace --topic (and creative-only flags) with --text-file so composer doesn't re-run LLM
            rebuilt: list[str] = []
            idx = 0
            while idx < len(forwarded):
                t = forwarded[idx]
                if t == "--topic":
                    idx += 2
                    continue
                if t.startswith("--topic="):
                    idx += 1
                    continue
                rebuilt.append(t)
                idx += 1
            rebuilt.extend(["--text-file", str(narr_path)])
            if pack.get("title_card") and not _extract_flag_value(rebuilt, "--title-card"):
                rebuilt.extend(["--title-card", str(pack["title_card"])])
            if pack.get("outro_card") and not _extract_flag_value(rebuilt, "--outro-card"):
                rebuilt.extend(["--outro-card", str(pack["outro_card"])])
            forwarded = rebuilt

        k_res = synthesize_kinetic_motion_shots(
            topic=topic or "Muse 專題實戰",
            output_dir=out_root / "kinetic_shots",
            key_points=kps,
            visual_storyboard=storyboard,
            brand_tag=eff_brand,
            theme=eff_theme,
            accent_hex=(persona or {}).get("accent_hex"),
        )
        for sp in k_res["shot_paths"]:
            forwarded.extend(["--shot", sp])

    rc = video_main(forwarded)
    if rc != 0:
        return rc
    out_dir_str = _extract_flag_value(forwarded, "--output-dir")
    if out_dir_str and (studio["cover_ab"] or studio["cover_theme"] or persona):
        out_dir = Path(out_dir_str)
        pack_path = out_dir / "creative_pack.json"
        pack = json.loads(pack_path.read_text(encoding="utf-8-sig")) if pack_path.is_file() else {}
        if persona and pack:
            from muse.creative_cover_studio import apply_persona_post_audit

            pack = apply_persona_post_audit(pack, persona)
            pack_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if studio["cover_ab"] or studio["cover_theme"]:
            from muse.creative_cover_studio import generate_dual_aspect_covers
            from muse.creative_publish_studio import build_publish_kit

            dman_path = out_dir / "delivery_manifest.json"
            dman = json.loads(dman_path.read_text(encoding="utf-8-sig")) if dman_path.is_file() else {}
            land_mp4 = next((out_dir / v["mp4_file"] for k, v in (dman.get("variants") or {}).items() if "portrait" not in k and v.get("mp4_file")), None)
            port_mp4 = next((out_dir / v["mp4_file"] for k, v in (dman.get("variants") or {}).items() if "portrait" in k and v.get("mp4_file")), None)
            new_covers = generate_dual_aspect_covers(
                title=str(pack.get("title_card") or pack.get("topic") or out_dir.name),
                output_dir=out_dir,
                brand_tag=str(pack.get("brand_tag") or (persona or {}).get("brand_tag") or "MUSE STUDIO"),
                subtitle=str(pack.get("outro_card") or ""),
                landscape_video=land_mp4,
                portrait_video=port_mp4,
                theme=str(studio["cover_theme"] or (persona or {}).get("theme") or "obsidian_gold"),
                accent_hex=(persona or {}).get("accent_hex"),
                generate_ab_sheet=bool(studio["cover_ab"]),
            )
            new_pub = build_publish_kit(out_dir) if (pack or dman) else None
            if dman_path.is_file() and isinstance(dman, dict):
                dman["covers"] = new_covers
                if new_pub is not None:
                    dman["publish_kit"] = new_pub
                dman_path.write_text(json.dumps(dman, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            new_covers = {}

        sums_path = out_dir / "SHA256SUMS.txt"
        if sums_path.is_file():
            import hashlib

            ordered_rels: list[str] = []
            seen_rels: set[str] = set()
            for raw_line in sums_path.read_text(encoding="utf-8-sig").splitlines():
                parts = raw_line.strip().split(None, 1)
                if len(parts) == 2 and parts[1].strip() not in seen_rels:
                    rel = parts[1].strip()
                    ordered_rels.append(rel)
                    seen_rels.add(rel)
            for cov_info in (new_covers or {}).values():
                if isinstance(cov_info, dict) and cov_info.get("file"):
                    rel = str(cov_info["file"]).strip()
                    if rel and rel not in seen_rels:
                        ordered_rels.append(rel)
                        seen_rels.add(rel)
            refreshed_lines: list[str] = []
            for rel in ordered_rels:
                fp = out_dir / rel
                if fp.is_file():
                    h = hashlib.sha256()
                    with fp.open("rb") as fh:
                        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                            h.update(chunk)
                    refreshed_lines.append(f"{h.hexdigest()}  {rel}")
            if refreshed_lines:
                sums_path.write_text("\n".join(refreshed_lines) + "\n", encoding="utf-8")
    return 0


def _run_bench(argv: Sequence[str]) -> int:
    from muse.creative_llm_bench import run_creative_benchmark

    parser = argparse.ArgumentParser(
        prog="muse bench",
        description="Benchmark Qwen4 (:8080) / local LLM vs offline creative engine on Cantonese & Mandarin topics.",
    )
    parser.add_argument("--topic", action="append", default=[], help="Custom benchmark topic (repeatable; default uses 3 built-in topics)")
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Language for custom --topic")
    parser.add_argument("--persona", default=None, help="Optional persona preset name or JSON file")
    parser.add_argument("--llm-endpoint", default="auto", help="Loopback endpoint or 'auto' (Qwen4 :8080 first)")
    parser.add_argument("--thinking-modes", default="off", help="Comma-separated thinking modes to compare (e.g. off,on)")
    parser.add_argument("--output-dir", default=None, help="Optional directory to write BENCHMARK_REPORT.md & JSON")
    args = parser.parse_args(list(argv))

    persona = None
    if args.persona:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(args.persona)
    custom_topics = [{"topic": t, "language": args.language} for t in args.topic] if args.topic else None
    modes = [m.strip() for m in str(args.thinking_modes).split(",") if m.strip()] or ["off"]
    res = run_creative_benchmark(
        custom_topics,
        llm_endpoint=args.llm_endpoint,
        thinking_modes=modes,
        persona=persona,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_verify(argv: Sequence[str]) -> int:
    from muse.creative_llm_bench import verify_delivery_directory

    parser = argparse.ArgumentParser(
        prog="muse verify",
        description="Verify SHA-256 integrity, handoff assets, and 4-platform title/risk compliance of a delivery folder.",
    )
    parser.add_argument("target_dir", help="Single delivery or batch output directory to verify")
    args = parser.parse_args(list(argv))
    res = verify_delivery_directory(args.target_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


def _run_studio(argv: Sequence[str]) -> int:
    from muse.creative_studio_workbench import create_workbench_server

    parser = argparse.ArgumentParser(
        prog="muse studio",
        description="Start the loopback-only (127.0.0.1) interactive Muse Local Studio Workbench in your browser.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Loopback bind host (127.0.0.1 or localhost)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    parser.add_argument("--workspace-root", default=".", help="Workspace root containing artifacts/")
    args = parser.parse_args(list(argv))
    server = create_workbench_server(host=args.host, port=args.port, workspace_root=args.workspace_root)
    bound_host, bound_port = server.server_address[:2]
    print(f"Muse Local Studio Workbench listening at http://{bound_host}:{bound_port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _run_feedback(argv: Sequence[str]) -> int:
    from muse.creative_performance_loop import (
        DEFAULT_LEDGER_PATH,
        load_performance_ledger,
        record_publish_metrics,
        summarize_creative_insights,
    )

    parser = argparse.ArgumentParser(
        prog="muse feedback",
        description="Record real published video metrics and generate A/B cover & creative style insights.",
    )
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER_PATH), help="Path to local performance ledger JSON")
    parser.add_argument("--add", action="store_true", help="Record a published post metric entry")
    parser.add_argument("--topic", default=None, help="Topic name (required with --add)")
    parser.add_argument("--platform", default=None, help="Platform key, e.g. douyin, xiaohongshu, bilibili, youtube_shorts")
    parser.add_argument("--views", type=int, default=0, help="Total views")
    parser.add_argument("--likes", type=int, default=0, help="Total likes")
    parser.add_argument("--saves", type=int, default=0, help="Total saves/bookmarks")
    parser.add_argument("--comments", type=int, default=0, help="Total comments")
    parser.add_argument("--watch-pct", type=float, default=0.0, help="Average completion percentage (0..100)")
    parser.add_argument("--style", default="editorial", help="Creative style used")
    parser.add_argument("--language", default="zh-HK", help="Language used")
    parser.add_argument("--cover-variant", default="A", help="Cover variant tested (A or B)")
    parser.add_argument("--persona", default=None, help="Persona preset used")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv))

    if args.add:
        if not args.topic or not args.platform:
            parser.error("--add requires --topic and --platform")
        res = record_publish_metrics(
            topic=args.topic,
            platform=args.platform,
            views=args.views,
            likes=args.likes,
            saves=args.saves,
            comments=args.comments,
            avg_watch_pct=args.watch_pct,
            style=args.style,
            language=args.language,
            cover_variant=args.cover_variant,
            persona=args.persona,
            ledger_path=args.ledger,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    insights = summarize_creative_insights(load_performance_ledger(args.ledger))
    if args.as_json:
        print(json.dumps(insights, ensure_ascii=False, indent=2))
        return 0
    print(f"Muse Creative Feedback Ledger ({insights['total_records']} records)")
    print(f"  - Recommended style: {insights['recommended_style']} | Recommended cover: {insights['recommended_cover_variant']}")
    for hint in insights.get("playbook_hints") or []:
        print(f"  * {hint}")
    return 0


def _run_campaign(argv: Sequence[str]) -> int:
    from muse.creative_campaign_planner import plan_content_campaign

    parser = argparse.ArgumentParser(
        prog="muse campaign",
        description="Plan a cohesive multi-episode content series (calendar, Excel-safe CSV, continuity & optional batch execution).",
    )
    parser.add_argument("--series", required=True, help="Overarching series theme")
    parser.add_argument("--episodes", type=int, default=4, help="Number of episodes (1..5, default: 4)")
    parser.add_argument("--start-date", default=None, help="Series premiere date (YYYY-MM-DD, default: today)")
    parser.add_argument("--cadence-days", type=int, default=2, help="Days between episodes (default: 2)")
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Series language (default: zh-HK)")
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Target audience")
    parser.add_argument("--target-seconds", type=int, default=35, help="Target voiceover seconds per episode (default: 35)")
    parser.add_argument("--key-point", action="append", default=[], help="Optional recurring series key point (repeatable)")
    parser.add_argument("--persona", default=None, help="Built-in persona preset name or persona JSON path")
    parser.add_argument("--use-feedback", action="store_true", help="Apply learned winning style/theme from feedback ledger")
    parser.add_argument("--feedback-ledger", default=None, help="Optional custom feedback ledger path")
    parser.add_argument("--execute", action="store_true", help="Immediately batch-generate all episode scripts, covers & publish kit")
    parser.add_argument("--render-videos", action="store_true", help="Resumably render dual-aspect HD videos for all episodes & stitch compilation")
    parser.add_argument("--shot-pool", default=None, help="Optional local shot-pool directory for automatic per-episode video rendering")
    parser.add_argument("--no-compilation", action="store_true", help="Skip stitching full-season series_compilation_16x9.mp4")
    parser.add_argument("--no-resume", action="store_true", help="Force re-rendering already completed campaign episodes")
    parser.add_argument("--cover-ab", action="store_true", help="Generate A/B covers when --execute is set")
    parser.add_argument("--cover-theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default=None, help="Cover theme preset")
    parser.add_argument("--llm-endpoint", default="auto", help="Loopback endpoint or 'auto' (Qwen4 :8080 first)")
    parser.add_argument("--thinking", choices=("off", "on", "auto"), default="off", help="Qwen4 thinking mode toggle")
    parser.add_argument("--output-dir", required=True, help="Output directory for campaign calendar, CSV & optional episodes")
    args = parser.parse_args(list(argv))

    persona = None
    if args.persona:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(args.persona)
    pref_style = None
    eff_theme = args.cover_theme
    if args.use_feedback or args.feedback_ledger:
        from muse.creative_performance_loop import DEFAULT_LEDGER_PATH, resolve_feedback_defaults

        fb = resolve_feedback_defaults(args.feedback_ledger or DEFAULT_LEDGER_PATH)
        if fb["has_history"]:
            pref_style = fb["recommended_style"]
            if not eff_theme:
                eff_theme = fb["recommended_theme"]

    res = plan_content_campaign(
        args.series,
        output_dir=args.output_dir,
        episodes=args.episodes,
        start_date=args.start_date,
        cadence_days=args.cadence_days,
        language=args.language,
        audience=args.audience,
        target_seconds=args.target_seconds,
        persona=persona,
        preferred_style=pref_style,
        key_points=args.key_point,
        execute=bool(args.execute or args.render_videos),
        cover_ab=bool(args.cover_ab),
        cover_theme=eff_theme,
        llm_endpoint=args.llm_endpoint,
        thinking_mode=args.thinking,
    )
    if args.render_videos:
        from muse.creative_campaign_planner import render_campaign_series

        res["series_render"] = render_campaign_series(
            args.output_dir,
            auto_kinetic=True,
            shot_pool_dir=args.shot_pool,
            resume=not bool(args.no_resume),
            cover_ab=bool(args.cover_ab),
            cover_theme=eff_theme,
            build_compilation=not bool(args.no_compilation),
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_localize(argv: Sequence[str]) -> int:
    from muse.creative_localization import localize_delivery_directory

    parser = argparse.ArgumentParser(
        prog="muse localize",
        description="Derive Simplified Mandarin (zh-CN) & English overseas (en-US) copy packs, bilingual SRTs & covers from a master delivery.",
    )
    parser.add_argument("delivery_dir", help="Master delivery directory containing creative_pack.json")
    parser.add_argument("--locales", default="zh-CN,en-US", help="Comma-separated target locales (zh-CN,en-US)")
    parser.add_argument("--generate-covers", action="store_true", help="Also generate localized dual-aspect covers")
    parser.add_argument("--cover-theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold", help="Cover visual theme")
    parser.add_argument("--burn-video", action="store_true", help="Burn styled localized hard subtitles onto master 16:9 / 9:16 MP4s")
    parser.add_argument("--subtitle-layout", choices=("bilingual", "mono"), default="bilingual", help="Hard-subtitle layout on burned videos (default: bilingual)")
    args = parser.parse_args(list(argv))

    locales = [x.strip() for x in str(args.locales).split(",") if x.strip()]
    res = localize_delivery_directory(
        args.delivery_dir,
        locales=locales,
        generate_covers=bool(args.generate_covers),
        cover_theme=args.cover_theme,
        burn_video=bool(args.burn_video),
        subtitle_layout=args.subtitle_layout,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_radar(argv: Sequence[str]) -> int:
    from muse.creative_topic_radar import generate_topic_radar

    parser = argparse.ArgumentParser(
        prog="muse radar",
        description="Local Topic Opportunity Radar & Viral Title Structure Analyzer (exports TOPIC_RADAR_REPORT.md & batch-ready CSV).",
    )
    parser.add_argument("--niche", required=True, help="Core content niche or topic domain")
    parser.add_argument("--ref-title", action="append", default=[], help="Reference or competitor title to diagnose (repeatable)")
    parser.add_argument("--titles-file", default=None, help="Optional UTF-8 text file of reference titles (one per line)")
    parser.add_argument("--count", type=int, default=6, help="Number of ranked topic proposals (default: 6)")
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Target language (default: zh-HK)")
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Target audience")
    parser.add_argument("--persona", default=None, help="Built-in persona preset name or persona JSON path")
    parser.add_argument("--use-feedback", action="store_true", help="Boost topic styles matching historical winning feedback ledger")
    parser.add_argument("--feedback-ledger", default=None, help="Optional custom feedback ledger path")
    parser.add_argument("--output-dir", default=None, help="Optional output directory for TOPIC_RADAR_REPORT.md & topics_radar.csv")
    args = parser.parse_args(list(argv))

    refs = list(args.ref_title or [])
    if args.titles_file:
        tf = Path(args.titles_file)
        if tf.is_file():
            refs.extend([ln.strip() for ln in tf.read_text(encoding="utf-8-sig").splitlines() if ln.strip()])

    persona = None
    if args.persona:
        from muse.creative_cover_studio import resolve_persona_profile

        persona = resolve_persona_profile(args.persona)
    fb_defaults = None
    if args.use_feedback or args.feedback_ledger:
        from muse.creative_performance_loop import DEFAULT_LEDGER_PATH, resolve_feedback_defaults

        fb_defaults = resolve_feedback_defaults(args.feedback_ledger or DEFAULT_LEDGER_PATH)

    res = generate_topic_radar(
        args.niche,
        output_dir=args.output_dir,
        reference_titles=refs,
        count=args.count,
        language=args.language,
        audience=args.audience,
        persona=persona,
        feedback_defaults=fb_defaults,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_slice(argv: Sequence[str]) -> int:
    from muse.creative_clip_slicer import slice_video_into_shorts

    parser = argparse.ArgumentParser(
        prog="muse slice",
        description="Auto-slice a long-form video or series compilation into vertical 9:16 Shorts/Reels clips with covers & SHA256SUMS.",
    )
    parser.add_argument("video_path", help="Source MP4 video file to slice")
    parser.add_argument("--output-dir", required=True, help="Output directory for sliced clips, SRTs, covers & manifest")
    parser.add_argument("--srt-file", default=None, help="Optional master SRT file for hook-density window selection & shifted clip SRTs")
    parser.add_argument("--chapters-file", default=None, help="Optional chapters file (e.g. SERIES_CHAPTERS.txt) for chapter-aligned slicing")
    parser.add_argument("--count", type=int, default=3, help="Number of highlight clips to slice (1..10, default: 3)")
    parser.add_argument("--aspect", choices=("9:16", "16:9"), default="9:16", help="Target slice aspect ratio (default: 9:16)")
    parser.add_argument("--min-sec", type=float, default=8.0, help="Minimum clip duration in seconds (default: 8.0)")
    parser.add_argument("--max-sec", type=float, default=30.0, help="Maximum clip duration in seconds (default: 30.0)")
    parser.add_argument("--generate-covers", action="store_true", help="Render hero-frame editorial cover per slice")
    parser.add_argument("--cover-theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold", help="Cover visual theme")
    parser.add_argument("--brand-tag", default="MUSE STUDIO", help="Brand eyebrow tag on slice covers")
    args = parser.parse_args(list(argv))

    res = slice_video_into_shorts(
        args.video_path,
        args.output_dir,
        srt_path=args.srt_file,
        chapters_path=args.chapters_file,
        count=args.count,
        aspect=args.aspect,
        min_sec=args.min_sec,
        max_sec=args.max_sec,
        generate_covers=bool(args.generate_covers),
        cover_theme=args.cover_theme,
        brand_tag=args.brand_tag,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_digest(argv: Sequence[str]) -> int:
    from muse.creative_ops_digest import build_studio_ops_digest

    parser = argparse.ArgumentParser(
        prog="muse digest",
        description="Build an offline Creator Studio Operations Weekly KPI Digest (HTML dashboard, Markdown & JSON).",
    )
    parser.add_argument("--artifacts-dir", default="artifacts", help="Root artifacts directory to aggregate (default: artifacts)")
    parser.add_argument("--feedback-ledger", default=None, help="Optional custom feedback ledger path")
    parser.add_argument("--output-dir", default="artifacts/studio_digest", help="Output directory for STUDIO_WEEKLY_DIGEST.html & reports")
    args = parser.parse_args(list(argv))

    res = build_studio_ops_digest(
        args.artifacts_dir,
        ledger_path=args.feedback_ledger,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_carousel(argv: Sequence[str]) -> int:
    from muse.creative_carousel_studio import generate_social_carousel

    parser = argparse.ArgumentParser(
        prog="muse carousel",
        description="Generate multi-slide 3:4 / 1:1 Xiaohongshu / WeChat / Bilibili editorial graphic carousel + contact sheet.",
    )
    parser.add_argument("source_path", help="Delivery directory containing creative_pack.json, or direct path to creative_pack.json")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <source_dir>/carousel_kit)")
    parser.add_argument("--aspect", choices=("3:4", "1:1"), default="3:4", help="Carousel card aspect ratio (default: 3:4 1080x1440)")
    parser.add_argument("--theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold", help="Visual theme")
    parser.add_argument("--max-slides", type=int, default=7, help="Maximum slides in deck (3..10, default: 7)")
    parser.add_argument("--no-video-frames", action="store_true", help="Render pure editorial typography cards without video frame insets")
    args = parser.parse_args(list(argv))

    res = generate_social_carousel(
        args.source_path,
        output_dir=args.output_dir,
        aspect=args.aspect,
        theme=args.theme,
        max_slides=args.max_slides,
        include_video_frames=not bool(args.no_video_frames),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_audio_master(argv: Sequence[str]) -> int:
    from muse.creative_audio_master import master_delivery_audio

    parser = argparse.ArgumentParser(
        prog="muse audio-master",
        description="Two-pass EBU R128 loudness mastering, voice clarity, optional auto-ducked ambient bed, lossless video remux & podcast MP3 export.",
    )
    parser.add_argument("target_path", help="Source MP4/WAV file or delivery directory")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <target_dir>/audio_master)")
    parser.add_argument("--preset", choices=("video_social", "podcast", "broadcast_cn"), default="video_social", help="Target LUFS preset (default: video_social -14 LUFS)")
    parser.add_argument("--ambient-bed", choices=("none", "warm_studio", "lo_fi_pulse", "minimal_tech"), default="none", help="Optional copyright-free procedural ambient pad with speech auto-ducking")
    parser.add_argument("--bed-volume-db", type=float, default=-22.0, help="Ambient bed level in dB before ducking (default: -22.0)")
    parser.add_argument("--no-voice-clarity", action="store_true", help="Bypass vocal highpass/presence EQ/compression chain")
    parser.add_argument("--no-podcast-mp3", action="store_true", help="Skip standalone 192kbps podcast_master.mp3 export")
    args = parser.parse_args(list(argv))

    res = master_delivery_audio(
        args.target_path,
        output_dir=args.output_dir,
        preset=args.preset,
        ambient_bed=None if args.ambient_bed == "none" else args.ambient_bed,
        bed_volume_db=args.bed_volume_db,
        voice_clarity=not bool(args.no_voice_clarity),
        export_podcast_mp3=not bool(args.no_podcast_mp3),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_omni(argv: Sequence[str]) -> int:
    from muse.creative_omni_pipeline import run_omnichannel_pipeline

    parser = argparse.ArgumentParser(
        prog="muse omni",
        description="One-command Omnichannel Pipeline (Audio Master + Podcast MP3 + 9:16 Shorts + 3:4 Carousel + Localization + OMNI_HUB.html + Full Verify).",
    )
    parser.add_argument("delivery_dir", help="Target delivery directory")
    parser.add_argument("--preset", choices=("video_social", "podcast", "broadcast_cn"), default="video_social", help="Audio loudness preset (default: video_social)")
    parser.add_argument("--ambient-bed", choices=("none", "warm_studio", "lo_fi_pulse", "minimal_tech"), default="warm_studio", help="Procedural ambient music bed (default: warm_studio)")
    parser.add_argument("--slice-count", type=int, default=2, help="Number of 9:16 highlight Shorts to slice (default: 2)")
    parser.add_argument("--slice-max-sec", type=float, default=20.0, help="Max duration per Short slice in seconds (default: 20.0)")
    parser.add_argument("--carousel-aspect", choices=("3:4", "1:1"), default="3:4", help="Carousel card aspect ratio (default: 3:4)")
    parser.add_argument("--theme", choices=("obsidian_gold", "cinema_crimson", "emerald_tech", "ivory_minimal"), default="obsidian_gold", help="Unified cover & carousel visual theme")
    parser.add_argument("--locales", default="zh-CN,en-US", help="Comma-separated localization targets (default: zh-CN,en-US)")
    parser.add_argument("--burn-localized-video", action="store_true", help="Also burn bilingual hard-subtitled localized videos")
    parser.add_argument("--force", action="store_true", help="Force re-run all stages instead of resuming completed checkpoints")
    parser.add_argument("--dry-run", action="store_true", help="Inspect stage plan & checkpoint status without modifying files")
    args = parser.parse_args(list(argv))

    locs = [x.strip() for x in str(args.locales or "").split(",") if x.strip()]
    res = run_omnichannel_pipeline(
        args.delivery_dir,
        preset=args.preset,
        ambient_bed=None if args.ambient_bed == "none" else args.ambient_bed,
        slice_count=args.slice_count,
        slice_max_sec=args.slice_max_sec,
        carousel_aspect=args.carousel_aspect,
        theme=args.theme,
        locales=locs,
        burn_localized_video=bool(args.burn_localized_video),
        resume=not bool(args.force),
        dry_run=bool(args.dry_run),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_storage(argv: Sequence[str]) -> int:
    from muse.creative_storage_gc import audit_studio_storage

    parser = argparse.ArgumentParser(
        prog="muse storage",
        description="Read-only Studio Storage Auditor, SHA-256 Duplicate Finder & Safe Orphaned Temp Cleanup.",
    )
    parser.add_argument("--artifacts-dir", default="artifacts", help="Root artifacts directory to audit (default: artifacts)")
    parser.add_argument("--min-dup-mb", type=float, default=1.0, help="Minimum file size in MB for SHA-256 duplicate scan (default: 1.0)")
    parser.add_argument("--older-than-days", type=int, default=14, help="Flag top-level runs older than N days as archival candidates (default: 14)")
    parser.add_argument("--apply-temp-cleanup", action="store_true", help="Safely delete ONLY non-protected orphaned temp files (._*, *.tmp, *.part)")
    parser.add_argument("--output-dir", default=None, help="Optional directory to export STORAGE_AUDIT_REPORT.md & storage_audit.json")
    args = parser.parse_args(list(argv))

    res = audit_studio_storage(
        args.artifacts_dir,
        min_dup_bytes=max(1024, int(float(args.min_dup_mb) * 1024 * 1024)),
        older_than_days=args.older_than_days,
        apply_temp_cleanup=bool(args.apply_temp_cleanup),
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_article(argv: Sequence[str]) -> int:
    from muse.creative_article_studio import generate_longform_article

    parser = argparse.ArgumentParser(
        prog="muse article",
        description="Generate illustrated WeChat MP HTML & Zhihu/Substack Markdown long-form article with video scene stills.",
    )
    parser.add_argument("source_path", help="Delivery directory or path to creative_pack.json")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <source_dir>/article_kit)")
    parser.add_argument("--no-video-stills", action="store_true", help="Skip extracting 16:9 scene stills from companion video")
    args = parser.parse_args(list(argv))

    res = generate_longform_article(
        args.source_path,
        output_dir=args.output_dir,
        include_video_stills=not bool(args.no_video_stills),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_compare(argv: Sequence[str]) -> int:
    from muse.creative_ab_compare import compare_delivery_directories

    parser = argparse.ArgumentParser(
        prog="muse compare",
        description="Side-by-side quantitative A/B Delivery Comparator & Release Gate (HTML, Markdown & JSON).",
    )
    parser.add_argument("dir_a", help="Baseline delivery directory (Candidate A)")
    parser.add_argument("dir_b", help="Challenger delivery directory (Candidate B)")
    parser.add_argument("--output-dir", default=None, help="Optional output directory for AB_COMPARE_REPORT.html & reports")
    args = parser.parse_args(list(argv))

    res = compare_delivery_directories(args.dir_a, args.dir_b, output_dir=args.output_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def _run_backfill(argv: Sequence[str]) -> int:
    from muse.creative_shot_backfill import execute_shot_backfill

    parser = argparse.ArgumentParser(
        prog="muse backfill",
        description="Inspect or progressively upgrade zero-footage kinetic placeholders with real Wan 2.1 or local MP4 shots.",
    )
    parser.add_argument("delivery_dir", help="Target delivery folder containing creative_pack.json")
    parser.add_argument("--real-shots-dir", default=None, help="Optional extra folder of real B-roll MP4 clips")
    parser.add_argument("--shot-pool", default=None, help="Optional local shot-pool directory for automatic topic matching")
    parser.add_argument("--recompose", action="store_true", help="Re-render dual-aspect MP4s, covers, FCPXML & SHA256SUMS using upgraded shots")
    parser.add_argument("--no-reuse-wav", action="store_true", help="Force fresh Cantonese TTS synthesis instead of reusing existing 48k WAV")
    parser.add_argument("--cover-theme", default=None, help="Optional cover visual theme on recomposition")
    parser.add_argument("--cover-ab", action="store_true", help="Generate A/B comparison covers on recomposition")
    args = parser.parse_args(list(argv))

    res = execute_shot_backfill(
        args.delivery_dir,
        real_shots_dir=args.real_shots_dir,
        shot_pool_dir=args.shot_pool,
        recompose=bool(args.recompose),
        reuse_existing_wav=not bool(args.no_reuse_wav),
        cover_theme=args.cover_theme,
        cover_ab=bool(args.cover_ab),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv:
        cmd = raw_argv[0]
        rest = raw_argv[1:]
        if cmd == "copy":
            return _run_copy_studio(rest)
        if cmd == "batch":
            from muse.creative_batch_factory import main as batch_main

            return batch_main(rest)
        if cmd == "video":
            return _run_video_studio(rest)
        if cmd == "llm-status":
            return _run_llm_status(rest)
        if cmd == "doctor":
            return _run_doctor(rest)
        if cmd == "persona":
            return _run_persona(rest)
        if cmd == "publish":
            return _run_publish(rest)
        if cmd == "shots":
            return _run_shots(rest)
        if cmd == "wan-queue":
            return _run_wan_queue(rest)
        if cmd == "bench":
            return _run_bench(rest)
        if cmd == "verify":
            return _run_verify(rest)
        if cmd == "studio":
            return _run_studio(rest)
        if cmd == "feedback":
            return _run_feedback(rest)
        if cmd == "campaign":
            return _run_campaign(rest)
        if cmd == "backfill":
            return _run_backfill(rest)
        if cmd == "localize":
            return _run_localize(rest)
        if cmd == "radar":
            return _run_radar(rest)
        if cmd == "slice":
            return _run_slice(rest)
        if cmd == "carousel":
            return _run_carousel(rest)
        if cmd == "audio-master":
            return _run_audio_master(rest)
        if cmd == "omni":
            return _run_omni(rest)
        if cmd == "article":
            return _run_article(rest)
        if cmd == "compare":
            return _run_compare(rest)
        if cmd == "storage":
            return _run_storage(rest)
        if cmd == "brand-video":
            from muse.creative_video_branding import main as brand_video_main
            return brand_video_main(rest)
        if cmd == "calendar":
            from muse.creative_release_calendar import main as calendar_main
            return calendar_main(rest)
        if cmd == "checklist":
            from muse.creative_publish_checklist import main as checklist_main
            return checklist_main(rest)
        if cmd == "bgm":
            from muse.creative_bgm_library import main as bgm_main
            return bgm_main(rest)
        if cmd == "glossary":
            from muse.creative_glossary_guard import main as glossary_main
            return glossary_main(rest)
        if cmd == "bumper":
            from muse.creative_intro_outro import main as bumper_main
            return bumper_main(rest)
        if cmd == "digest":
            return _run_digest(rest)

    parser = argparse.ArgumentParser(
        prog="muse",
        description="Muse personal AI companion (subcommands: studio, doctor, llm-status, persona, radar, shots, copy, batch, campaign, wan-queue, video, backfill, localize, slice, carousel, article, audio-master, brand-video, bgm, bumper, glossary, omni, compare, calendar, checklist, publish, verify, digest, storage, bench, feedback)",
    )
    parser.add_argument("--check", action="store_true", help="validate local configuration and paths")
    parser.add_argument("--config", default="config/muse.toml", help="configuration TOML path")
    args = parser.parse_args(raw_argv)

    if not args.check:
        parser.print_help()
        print("\nCreative & Video Subcommands:")
        print("  python -m muse.main studio       Start loopback-only (127.0.0.1:8765) interactive Web Studio Workbench")
        print("  python -m muse.main doctor       Read-only full-stack readiness diagnostic (FFmpeg, voice models, LLM, ComfyUI)")
        print("  python -m muse.main llm-status   Check Qwen4 ROCm (:8080), LM Studio (:1234), Ollama & ComfyUI")
        print("  python -m muse.main persona      List or scaffold built-in creator persona presets (--list / --init)")
        print("  python -m muse.main radar ...    Topic opportunity radar & viral title/hook structure analyzer (+ batch CSV)")
        print("  python -m muse.main shots ...    Scan local MP4 footage pool & auto-match clips by topic")
        print("  python -m muse.main copy ...     Generate script, 4-platform copy, Wan 2.1 storyboard (+ --persona / --use-feedback)")
        print("  python -m muse.main batch ...    Multi-angle / CSV batch copy, A/B covers & dual-aspect video factory")
        print("  python -m muse.main campaign ... Multi-episode series calendar, continuity CSV & optional full batch execution")
        print("  python -m muse.main wan-queue    12GB-VRAM Wan 2.1 ComfyUI workflow planner & live queue runner")
        print("  python -m muse.main video ...    End-to-end Cantonese dual-aspect HD video (+ --auto-shots-dir / --auto-kinetic-shots)")
        print("  python -m muse.main backfill ... Replace kinetic placeholders with real Wan 2.1 / local shots & fast WAV-reused recompose")
        print("  python -m muse.main localize ... Derive zh-CN Mandarin & en-US overseas copy packs, bilingual SRTs & covers")
        print("  python -m muse.main slice ...    Auto-slice long-form video or compilation into 9:16 highlight Shorts + covers")
        print("  python -m muse.main carousel ... Generate multi-slide 3:4 / 1:1 Xiaohongshu / WeChat graphic carousel + contact sheet")
        print("  python -m muse.main article ...  Generate illustrated WeChat MP HTML & Zhihu/Substack Markdown long-form article")
        print("  python -m muse.main audio-master Broadcast EBU R128 loudness mastering, auto-ducked ambient bed & podcast MP3 export")
        print("  python -m muse.main brand-video  Non-destructive CJK corner watermark, lower-third & CTA banner (audio copied)")
        print("  python -m muse.main bgm ...      Local BGM asset library scanner & sidechain-ducked video BGM mixer (video copied)")
        print("  python -m muse.main bumper ...   Synthesize Intro/Outro bumpers, concat `[intro][main][outro]` & shift SRT cues")
        print("  python -m muse.main glossary ... Brand Glossary & Subtitle Terminology Guard (audit & safe in-place --fix)")
        print("  python -m muse.main omni ...     One-command Omnichannel Pipeline (6 formats + OMNI_HUB + Full Verify)")
        print("  python -m muse.main compare ...  Side-by-side quantitative A/B Delivery Comparator & Release Gate")
        print("  python -m muse.main calendar ... Staggered multi-platform Release Calendar (.ics, Notion/Excel CSV & offline HTML)")
        print("  python -m muse.main checklist    Interactive offline Multi-Platform Publish Checklist & Release Tracker")
        print("  python -m muse.main publish ...  Offline studio_preview.html, Excel CSV, FCPXML, chapters & portable --zip")
        print("  python -m muse.main verify ...   Verify SHA-256 checksums, handoff completeness & 4-platform compliance")
        print("  python -m muse.main digest ...   Offline Creator Studio Weekly KPI Dashboard (HTML, Markdown & JSON)")
        print("  python -m muse.main storage ...  Safe Storage Auditor, SHA-256 duplicate finder & orphaned temp cleanup")
        print("  python -m muse.main bench ...    Benchmark Qwen4 (:8080) vs offline creative quality & latency")
        print("  python -m muse.main feedback ... Record published post metrics & compute A/B cover / style winning playbook")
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
