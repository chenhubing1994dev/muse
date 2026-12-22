"""CLI entrypoint for Muse one-click video factory.

Extracted from one_click_video.py; resolves runtime callables via `api_mod`
to preserve 100% compatibility with monkeypatches on `muse.one_click_video`.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def run_one_click_video_cli(argv: Sequence[str] | None = None, *, api_mod: Any) -> int:
    """Muse One-Click Video CLI: environment doctor, one-click production, and human review security."""
    import argparse

    default_ws = str(Path(api_mod.__file__).resolve().parents[2])
    parser = argparse.ArgumentParser(description="Muse One-Click Video production & human review CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doctor = sub.add_parser(
        "doctor",
        help="Check FFmpeg, local Cantonese TTS, and ComfyUI/Wan 2.1 readiness",
    )
    p_doctor.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_doctor.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_doctor.add_argument("--tts-packages-dir", default=None, help="Optional Cantonese TTS packages directory")
    p_doctor.add_argument("--tts-model-dir", default=None, help="Optional Cantonese TTS model directory")
    p_doctor.add_argument("--json", action="store_true", help="Print JSON output")

    p_produce = sub.add_parser(
        "produce",
        help="Run the end-to-end One-Click Video pipeline (script -> narration -> compose -> QA -> MP4/ZIP)",
    )
    p_produce.add_argument("--topic", required=True, help="Video topic or title")
    p_produce.add_argument(
        "--platform",
        default="douyin",
        choices=sorted(api_mod.PLATFORM_PROFILES.keys()),
        help="Target platform aspect/FPS profile (default: douyin)",
    )
    p_produce.add_argument("--language", default="zh-HK", help="Narration language (default: zh-HK)")
    p_produce.add_argument("--template", default=None, help="Optional production template ID (e.g. knowledge_explainer)")
    p_produce.add_argument(
        "--shot-source",
        default="auto",
        choices=list(api_mod.SHOT_SOURCES),
        help="Shot visual source: auto (ComfyUI with PIL fallback), wan21 (multi-frame dynamic MP4), pil, or comfyui",
    )
    p_produce.add_argument("--wan21-duration", type=float, default=1.5, help="Per-shot Wan 2.1 clip duration (1.0-5.0s)")
    p_produce.add_argument("--wan21-steps", type=int, default=10, help="Per-shot Wan 2.1 sampling steps (8-30)")
    p_produce.add_argument(
        "--wan21-tier",
        default=None,
        choices=sorted(api_mod.WAN21_QUALITY_TIERS.keys()),
        help="Optional hardware-verified Wan 2.1 quality tier preset (S0/S1/S2/S3)",
    )
    p_produce.add_argument(
        "--burn-subtitles",
        "--burn-ass-subtitles",
        dest="burn_ass_subtitles",
        action="store_true",
        help="Burn ASS/SRT hard subtitles directly into the composed MP4",
    )
    p_produce.add_argument(
        "--subtitle-style",
        default="auto",
        choices=["auto", "karaoke", "editorial"],
        help="ASS subtitle style: auto (paired with color-grade), karaoke, or editorial",
    )
    p_produce.add_argument(
        "--transition-style",
        default="auto",
        choices=["auto", "cinema"],
        help="Scene transition style: auto or cinema (smooth dissolve/fade)",
    )
    p_produce.add_argument(
        "--color-grade",
        default="obsidian_gold",
        help="Filmic color grade preset (e.g. obsidian_gold, cinema_teal_orange, clean_editorial, none)",
    )
    p_produce.add_argument(
        "--bgm-style",
        default="auto",
        choices=["auto", "classic", "cinema_warm"],
        help="Built-in ambient BGM pad style: auto (paired with color-grade), classic, or cinema_warm",
    )
    p_produce.add_argument(
        "--video-encoder",
        default="auto",
        choices=["auto", "libx264", "h264_vaapi", "h264_amf"],
        help="Preferred video encoder (default: auto)",
    )
    p_produce.add_argument("--title-card", default=None, help="Optional opening title overlay card")
    p_produce.add_argument("--outro-card", default=None, help="Optional closing CTA overlay card")
    p_produce.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_produce.add_argument("--products-dir", default=None, help="Optional output products directory")
    p_produce.add_argument("--commander-root", default=None, help="Optional Commander SQLite state directory")
    p_produce.add_argument("--tts-packages-dir", default=None, help="Optional Cantonese TTS packages directory")
    p_produce.add_argument("--tts-model-dir", default=None, help="Optional Cantonese TTS model directory")
    p_produce.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_produce.add_argument("--approved-by", default="user:local-operator", help="Human operator identity")
    p_produce.add_argument("--json", action="store_true", help="Print JSON output")

    p_comfy = sub.add_parser(
        "comfyui-start",
        help="Start local ComfyUI portable with ROCm-safe flags (--disable-async-offload --disable-pinned-memory)",
    )
    p_comfy.add_argument("--comfyui-root", default=None, help="Optional ComfyUI portable directory")
    p_comfy.add_argument("--port", type=int, default=8188, help="Loopback port (default: 8188)")
    p_comfy.add_argument("--wait-seconds", type=float, default=90.0, help="Max startup wait seconds")
    p_comfy.add_argument("--cpu-vae", action="store_true", help="Force VAE onto CPU (slower, for low VRAM)")
    p_comfy.add_argument("--json", action="store_true", help="Print JSON output")

    p_wan = sub.add_parser(
        "wan21-generate",
        help="Generate a real multi-frame Wan 2.1 1.3B MP4 clip via local ComfyUI and run video_qa",
    )
    p_wan.add_argument("--prompt", required=True, help="Visual prompt for Wan 2.1 text-to-video")
    p_wan.add_argument("--output", required=True, help="Target .mp4 output path (must not already exist)")
    p_wan.add_argument("--negative-prompt", default="blurry, distorted, static, watermark, text, low quality")
    p_wan.add_argument("--aspect-ratio", default="16:9", choices=["16:9", "9:16", "1:1"])
    p_wan.add_argument("--duration", type=float, default=1.1, help="Duration seconds (1.0 - 5.0)")
    p_wan.add_argument("--steps", type=int, default=12, help="Sampling steps (8 - 30)")
    p_wan.add_argument("--seed", type=int, default=20261208, help="Deterministic seed")
    p_wan.add_argument("--clip-device", default="default", choices=["default", "cpu"], help="CLIPLoader device (default: default/GPU)")
    p_wan.add_argument("--comfyui-endpoint", default="http://127.0.0.1:8188", help="Local ComfyUI endpoint")
    p_wan.add_argument("--timeout", type=int, default=600, help="Generation timeout seconds")
    p_wan.add_argument("--json", action="store_true", help="Print JSON output")

    p_set = sub.add_parser(
        "set-review-passphrase",
        help="Interactively set or change the local salted scrypt passphrase (n=2^17, min 12 chars, TTY only)",
    )
    p_set.add_argument(
        "--workspace",
        default=default_ws,
        help="Muse workspace root (writes data/security/human_review_passphrase.json)",
    )
    p_set.add_argument("--store", default=None, help="Optional explicit passphrase store path")

    p_approve = sub.add_parser(
        "approve-review",
        help="Interactively inspect 3 artifact hashes + checklist and record HMAC-authenticated human approval (TTY only)",
    )
    p_approve.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_approve.add_argument("--products-dir", default=None, help="Optional explicit products root directory")
    p_approve.add_argument("--store", default=None, help="Optional explicit passphrase store path")
    p_approve.add_argument("--initiative-id", required=True, help="32-hex initiative ID")
    p_approve.add_argument("--version-id", required=True, help="20-hex version ID")
    p_approve.add_argument("--reviewer", default="user:owner", help="Human identity (user:<name> or human:<name>)")
    p_approve.add_argument(
        "--expected-fingerprint",
        default=None,
        help="Expected SHA-256 fingerprint of human_review_passphrase.json (fail-closed on mismatch)",
    )

    p_verify = sub.add_parser(
        "verify-publish-auth",
        help="Re-enter passphrase before publish to verify HMAC tag, passphrase file fingerprint, and 3 artifact hashes",
    )
    p_verify.add_argument("--workspace", default=default_ws, help="Muse workspace root")
    p_verify.add_argument("--products-dir", default=None, help="Optional explicit products root directory")
    p_verify.add_argument("--store", default=None, help="Optional explicit passphrase store path")
    p_verify.add_argument("--initiative-id", required=True, help="32-hex initiative ID")
    p_verify.add_argument("--version-id", required=True, help="20-hex version ID")
    p_verify.add_argument(
        "--expected-fingerprint",
        default=None,
        help="Expected SHA-256 fingerprint of human_review_passphrase.json (fail-closed on mismatch)",
    )

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "doctor":
        report = api_mod.diagnose_video_environment(
            args.workspace,
            comfyui_endpoint=args.comfyui_endpoint,
            tts_packages_dir=args.tts_packages_dir,
            tts_model_dir=args.tts_model_dir,
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            m_tts = report.get("mandarin_piper_tts") or {}
            print(f"核心出片链路 (FFmpeg + 本地 TTS): {'READY' if report['core_ready'] else 'BLOCKED'}")
            print(f"AI 视频引擎 (ComfyUI / Wan 2.1):  {'READY' if report['ai_video_ready'] else 'OFFLINE/NOT_READY'}")
            print(f"  - FFmpeg: {report['ffmpeg']['ffmpeg']} ({report['ffmpeg']['version']})")
            print(f"  - Cantonese TTS (zh-HK): {report['cantonese_tts']['preflight'].get('status')} ({report['cantonese_tts']['model_dir']})")
            print(f"  - Mandarin Piper (zh-CN): {'ready' if m_tts.get('ready') else 'missing'} ({m_tts.get('model')})")
            print(f"  - ComfyUI: {report['comfyui'].get('api_health')} / model_status={report['comfyui'].get('model_status')}")
            for hint in report.get("hints") or []:
                print(f"  [提示] {hint}")
        return 0 if report["core_ready"] else 2
    if args.command == "produce":
        from muse.video_compose_quality import resolve_cinema_style_bundle

        resolved_color_grade = (
            None if str(args.color_grade).strip().lower() in {"none", "off", "raw"} else args.color_grade
        )
        style_bundle = resolve_cinema_style_bundle(resolved_color_grade)
        resolved_subtitle_style = (
            style_bundle["subtitle_style"] if args.subtitle_style == "auto" else args.subtitle_style
        )
        resolved_transition_style = (
            style_bundle["transition_style"] if args.transition_style == "auto" else args.transition_style
        )
        resolved_bgm_style = (
            style_bundle["bgm_style"] if args.bgm_style == "auto" else args.bgm_style
        )
        outcome = api_mod.run_one_click_video_via_commander(
            args.workspace,
            topic=args.topic,
            platform=args.platform,
            language=args.language,
            template_id=args.template,
            commander_root=args.commander_root,
            products_dir=args.products_dir,
            tts_packages_dir=args.tts_packages_dir,
            tts_model_dir=args.tts_model_dir,
            shot_source=args.shot_source,
            comfyui_endpoint=args.comfyui_endpoint,
            wan21_duration_seconds=args.wan21_duration,
            wan21_steps=args.wan21_steps,
            wan21_tier=args.wan21_tier,
            color_grade=resolved_color_grade,
            burn_ass_subtitles=bool(args.burn_ass_subtitles),
            video_encoder=args.video_encoder,
            subtitle_style=resolved_subtitle_style,
            transition_style=resolved_transition_style,
            bgm_style=resolved_bgm_style,
            title_card=args.title_card,
            outro_card=args.outro_card,
            approved_by=args.approved_by,
        )
        if args.json:
            print(json.dumps(outcome, ensure_ascii=False, indent=2, default=str))
        elif outcome.get("ok"):
            prod = outcome.get("product") or {}
            qa = outcome.get("qa") or {}
            print(f"一键出片成功: plan_id={outcome.get('plan_id')}")
            print(f"  MP4:  {prod.get('video_path')}")
            print(f"  ZIP:  {prod.get('zip_path')}")
            print(f"  QA:   passed={qa.get('passed')} duration={qa.get('duration_seconds')}s")
        else:
            print(
                f"一键出片失败: plan_id={outcome.get('plan_id')} failed_steps={outcome.get('failed_steps')}",
                file=sys.stderr,
            )
        return 0 if outcome.get("ok") else 2
    if args.command == "comfyui-start":
        res = api_mod.start_local_comfyui(
            args.comfyui_root,
            port=args.port,
            wait_seconds=args.wait_seconds,
            cpu_vae=bool(args.cpu_vae),
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2, default=str))
        elif res.get("ok"):
            status = "已在运行" if res.get("already_running") else f"已启动 (PID={res.get('pid')})"
            probe = res.get("probe") or {}
            print(f"ComfyUI {status}: {res.get('endpoint')} | model_status={probe.get('model_status')} | gpu={probe.get('gpu_device')}")
        else:
            print(f"ComfyUI 启动失败: {res.get('error')}", file=sys.stderr)
        return 0 if res.get("ok") else 2
    if args.command == "wan21-generate":
        from muse.wan_video import generate_wan21_t2v

        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        gen = generate_wan21_t2v(
            args.prompt,
            out_path,
            negative_prompt=args.negative_prompt,
            aspect_ratio=args.aspect_ratio,
            duration_seconds=args.duration,
            steps=args.steps,
            seed=args.seed,
            timeout_seconds=args.timeout,
            max_attempts=1,
            endpoint=args.comfyui_endpoint,
            clip_device=args.clip_device,
        )
        inv = api_mod.discover_media_tools()
        tools_by_id = {t.tool_id: t for t in inv.tools}
        ffprobe_exe = tools_by_id["ffprobe"].executable if "ffprobe" in tools_by_id else None
        ffmpeg_exe = tools_by_id["ffmpeg"].executable if "ffmpeg" in tools_by_id else None
        qa = api_mod.inspect_video_file(
            out_path,
            ffprobe_path=ffprobe_exe,
            ffmpeg_path=ffmpeg_exe,
            require_audio=False,
        )
        qa_passed = qa.get("status") == "passed"
        payload = {"generation": gen, "video_qa": qa, "qa_passed": qa_passed, "output_path": str(out_path)}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            dur_detail = ((qa.get("checks") or {}).get("duration") or {}).get("detail", "")
            print(f"Wan 2.1 成片完成: {out_path}")
            print(f"  规格: {gen.get('width')}x{gen.get('height')} @ {gen.get('fps')}fps ({gen.get('frames')} frames)")
            print(f"  QA:   status={qa.get('status')} ({dur_detail})")
        return 0 if qa_passed else 2
    if args.command == "set-review-passphrase":
        store = Path(args.store).resolve() if args.store else Path(args.workspace).resolve() / "data" / "security" / "human_review_passphrase.json"
        info = api_mod.set_human_review_passphrase_interactive(store)
        print(f"已保存加盐 scrypt 口令哈希至: {info['path']}")
        print(f"scrypt 参数: n={info['scrypt']['n']} (2^17), r={info['scrypt']['r']}, p={info['scrypt']['p']}, dklen={info['scrypt']['dklen']}")
        print(f"口令文件防替换指纹 (SHA-256): {info['fingerprint_sha256']}")
        print("请妥善记录以上指纹；后续批准与发布授权复验时若指纹变化将自动 fail-closed 拒绝。")
        return 0
    if args.command == "approve-review":
        products_root = Path(args.products_dir).resolve() if args.products_dir else Path(args.workspace).resolve() / "data" / "products"
        outcome = api_mod.approve_human_review_interactive(
            products_root,
            args.initiative_id,
            args.version_id,
            reviewer=args.reviewer,
            expected_passphrase_fingerprint=args.expected_fingerprint,
            passphrase_store_path=args.store,
        )
        hr = outcome["human_review"]
        print(f"批准记录已写入: ready_to_publish={outcome['ready_to_publish']}")
        print(f"HMAC 标签 (前16位): {str(hr.get('hmac_tag') or '')[:16]}...")
        print(f"绑定口令文件指纹: {hr.get('passphrase_file_fingerprint')}")
        return 0
    if args.command == "verify-publish-auth":
        products_root = Path(args.products_dir).resolve() if args.products_dir else Path(args.workspace).resolve() / "data" / "products"
        result = api_mod.verify_publish_authorization_interactive(
            products_root,
            args.initiative_id,
            args.version_id,
            expected_passphrase_fingerprint=args.expected_fingerprint,
            passphrase_store_path=args.store,
        )
        if result.get("valid") and result.get("hmac_verified"):
            print("发布授权复验通过: HMAC 标签、口令文件指纹与三项工件哈希全部一致。")
            return 0
        print(f"发布授权复验拒绝 (fail-closed): reason={result.get('reason')} mismatches={result.get('mismatches')}")
        return 2
    return 1
