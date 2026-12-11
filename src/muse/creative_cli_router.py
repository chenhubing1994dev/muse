"""Extended Creative Studio CLI Router (keeps `muse.main` concise and modular)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence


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

    res = build_studio_ops_digest(args.artifacts_dir, ledger_path=args.feedback_ledger, output_dir=args.output_dir)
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

    res = generate_longform_article(args.source_path, output_dir=args.output_dir, include_video_stills=not bool(args.no_video_stills))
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


def dispatch_extended_cli(cmd: str, rest: list[str]) -> int | None:
    """Dispatch extended Creator Studio subcommands; returns None if unrecognized."""
    direct = {
        "backfill": _run_backfill,
        "radar": _run_radar,
        "slice": _run_slice,
        "carousel": _run_carousel,
        "audio-master": _run_audio_master,
        "omni": _run_omni,
        "article": _run_article,
        "compare": _run_compare,
        "storage": _run_storage,
        "digest": _run_digest,
    }
    if cmd in direct:
        return direct[cmd](rest)
    if cmd == "brand-video":
        from muse.creative_video_branding import main as fn
        return fn(rest)
    if cmd == "calendar":
        from muse.creative_release_calendar import main as fn
        return fn(rest)
    if cmd == "checklist":
        from muse.creative_publish_checklist import main as fn
        return fn(rest)
    if cmd == "bgm":
        from muse.creative_bgm_library import main as fn
        return fn(rest)
    if cmd == "glossary":
        from muse.creative_glossary_guard import main as fn
        return fn(rest)
    if cmd == "bumper":
        from muse.creative_intro_outro import main as fn
        return fn(rest)
    if cmd == "profile":
        from muse.creative_channel_profiles import main as fn
        return fn(rest)
    if cmd == "archive":
        from muse.creative_archive_bundle import main as fn
        return fn(rest)
    if cmd == "produce":
        from muse.creative_channel_producer import main as fn
        return fn(rest)
    if cmd == "telemetry":
        from muse.creative_studio_telemetry import main as fn
        return fn(rest)
    if cmd == "matrix":
        from muse.creative_channel_matrix import main as fn
        return fn(rest)
    if cmd == "review":
        from muse.creative_review_pack import main as fn
        return fn(rest)
    if cmd == "rss":
        from muse.creative_podcast_rss import main as fn
        return fn(rest)
    if cmd == "gate":
        from muse.creative_release_gate import main as fn
        return fn(rest)
    if cmd == "audit-all":
        from muse.creative_studio_audit_all import main as fn
        return fn(rest)
    if cmd == "sign":
        from muse.creative_delivery_signer import main as fn
        return fn(rest)
    if cmd == "receipt":
        from muse.creative_publish_receipt import main as fn
        return fn(rest)
    if cmd == "roi":
        from muse.creative_studio_roi import main as fn
        return fn(rest)
    if cmd == "blueprint":
        from muse.creative_sprint_blueprint import main as fn
        return fn(rest)
    if cmd == "sponsor":
        from muse.creative_sponsor_settlement import main as fn
        return fn(rest)
    if cmd == "revenue":
        from muse.creative_revenue_ledger import main as fn
        return fn(rest)
    if cmd == "rights":
        from muse.creative_rights_clearance import main as fn
        return fn(rest)
    if cmd == "client-portal":
        from muse.creative_client_portal import main as fn
        return fn(rest)
    if cmd == "cockpit":
        from muse.creative_studio_cockpit import main as fn
        return fn(rest)
    if cmd == "closeout":
        from muse.creative_delivery_closeout import main as fn
        return fn(rest)
    if cmd == "studio-backup":
        from muse.creative_studio_backup import main as fn
        return fn(rest)
    if cmd == "diff-delivery":
        from muse.creative_delivery_diff import main as fn
        return fn(rest)
    if cmd == "studio-watch":
        from muse.creative_studio_watch import main as fn
        return fn(rest)
    if cmd == "client-crm":
        from muse.creative_client_crm import main as fn
        return fn(rest)
    if cmd == "retention":
        from muse.creative_retention_policy import main as fn
        return fn(rest)
    if cmd == "ratecard":
        from muse.creative_media_ratecard import main as fn
        return fn(rest)
    if cmd == "exec-brief":
        from muse.creative_exec_brief import main as fn
        return fn(rest)
    if cmd == "proposal":
        from muse.creative_sponsor_proposal import main as fn
        return fn(rest)
    if cmd == "template":
        from muse.creative_project_template import main as fn
        return fn(rest)
    if cmd == "schedule":
        from muse.creative_production_schedule import main as fn
        return fn(rest)
    if cmd == "receivables":
        from muse.creative_receivables_ledger import main as fn
        return fn(rest)
    if cmd == "pnl":
        from muse.creative_project_pnl import main as fn
        return fn(rest)
    if cmd == "tax-pack":
        from muse.creative_tax_pack import main as fn
        return fn(rest)
    return None
