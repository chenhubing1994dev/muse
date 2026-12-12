"""Channel-Profile-Driven Full-Stack Producer (`muse produce`).

Resolves a saved or built-in channel profile (`creative_channel_profiles`) and orchestrates
idempotent, checkpoint-resumable post-production stages over a delivery folder:
  1. glossary_guard  -> brand/tech terminology audit (optional safe --fix)
  2. bgm_mix         -> sidechain-ducked local BGM mix matching `bgm_mood` & `target_lufs` (-c:v copy)
  3. bumper_package  -> CJK Intro/Outro bumpers matching `intro_sec`, `outro_sec`, `theme`, `brand_tag` + SRT cue shift
  4. brand_video     -> corner brand pill, timed lower-third & CTA banner matching `brand_tag`, `corner`, `theme` (-c:a copy)
  5. publish_checklist -> offline 6-platform release checklist
  6. verified_archive -> optional self-verifying ZIP archive with embedded SHA-256 manifest

Automatically records per-stage wall time, encoder, media speed multiplier, and output bytes to
`creative_studio_telemetry` and writes `PRODUCTION_RECEIPT.md`, `production_manifest.json`, and `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_channel_profiles import resolve_active_channel_profile
from muse.creative_studio_telemetry import record_telemetry_event
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        record_suppressed_error("creative_channel_producer._safe_json", exc)
        return {}


def _find_source_video(delivery_dir: Path) -> Path:
    candidates = [
        delivery_dir / "audio_master" / "master_16x9.mp4",
        delivery_dir / "landscape_720p" / "cantonese_master.mp4",
        delivery_dir / "landscape_1080p" / "cantonese_master.mp4",
        delivery_dir / "portrait_720p" / "cantonese_master.mp4",
    ]
    for c in candidates:
        if c.is_file() and c.stat().st_size > 4096:
            return c
    for mp4 in sorted(delivery_dir.rglob("*.mp4")):
        rel_parts = set(mp4.relative_to(delivery_dir).parts)
        if any(p.startswith("channel_production_") for p in rel_parts):
            continue
        if mp4.stat().st_size > 4096:
            return mp4
    raise FileNotFoundError(f"No playable source MP4 found under delivery directory: {delivery_dir}")


def _find_source_srt(delivery_dir: Path) -> Path | None:
    for cand in (
        delivery_dir / "landscape_720p" / "subtitles.srt",
        delivery_dir / "landscape_1080p" / "subtitles.srt",
        delivery_dir / "portrait_720p" / "subtitles.srt",
        delivery_dir / "subtitles.srt",
    ):
        if cand.is_file() and cand.stat().st_size > 10:
            return cand
    return None


def _file_size(path: Path | None) -> int:
    if path is not None and path.is_file():
        return int(path.stat().st_size)
    return 0


def run_channel_production(
    delivery_dir: str | Path,
    *,
    profile_id: str | None = None,
    profiles_registry_path: str | Path | None = None,
    glossary_path: str | Path | None = None,
    bgm_library_dir: str | Path = "artifacts/bgm_library",
    telemetry_ledger_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    fix_glossary: bool = False,
    skip_bgm: bool = False,
    skip_bumper: bool = False,
    skip_branding: bool = False,
    skip_checklist: bool = False,
    with_archive: bool = False,
    resume: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run channel-profile-driven post-production chain with idempotent checkpoints & telemetry."""
    src_dir = Path(delivery_dir).resolve()
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src_dir}")

    profile = resolve_active_channel_profile(profile_id, registry_path=profiles_registry_path)
    pid = str(profile["profile_id"])
    pack = _safe_json(src_dir / "creative_pack.json")
    src_video = _find_source_video(src_dir)
    src_srt = _find_source_srt(src_dir)

    out_root = Path(output_dir).resolve() if output_dir is not None else (src_dir / f"channel_production_{pid}")
    t_all = time.perf_counter()

    stage_plan = [
        ("glossary_guard", True, out_root / "glossary_audit" / "glossary_audit.json"),
        ("bgm_mix", not skip_bgm, out_root / "bgm_mixed" / "bgm_mix_manifest.json"),
        ("bumper_package", not skip_bumper, out_root / "bumper_packaged" / "bumper_manifest.json"),
        ("brand_video", not skip_branding, out_root / "branded_video" / "branding_manifest.json"),
        ("publish_checklist", not skip_checklist, out_root / "publish_checklist" / "publish_checklist.json"),
        ("verified_archive", bool(with_archive), out_root / "verified_archive" / "archive_manifest.json"),
    ]

    if dry_run:
        plan_rows = []
        for name, enabled, ckpt in stage_plan:
            status = "disabled" if not enabled else ("would_resume" if (resume and ckpt.is_file()) else "would_run")
            plan_rows.append({"stage": name, "enabled": enabled, "status": status, "checkpoint": str(ckpt)})
        return {
            "dry_run": True,
            "delivery_dir": str(src_dir),
            "output_dir": str(out_root),
            "source_video": str(src_video),
            "profile": profile,
            "stages": plan_rows,
        }

    out_root.mkdir(parents=True, exist_ok=True)
    stages_out: list[dict[str, Any]] = []
    current_video = src_video
    final_srt_rel: str | None = None
    checklist_rel: str | None = None
    archive_rel: str | None = None

    def _record_stage(
        stage_name: str,
        *,
        status: str,
        elapsed: float,
        encoder: str,
        media_dur: float | None = None,
        in_bytes: int = 0,
        out_bytes: int = 0,
        detail: dict[str, Any] | None = None,
    ) -> None:
        row: dict[str, Any] = {
            "stage": stage_name,
            "status": status,
            "elapsed_sec": round(elapsed, 3),
            "encoder": encoder,
            "output_bytes": out_bytes,
        }
        if media_dur is not None:
            row["media_duration_sec"] = round(float(media_dur), 2)
        if detail:
            row["detail"] = detail
        stages_out.append(row)
        if status == "executed":
            record_telemetry_event(
                stage_name,
                duration_sec=elapsed,
                status="ok",
                encoder=encoder,
                media_duration_sec=media_dur,
                input_bytes=in_bytes,
                output_bytes=out_bytes,
                profile_id=pid,
                target=src_dir.name,
                ledger_path=telemetry_ledger_path,
            )

    # 1. Glossary Guard
    t0 = time.perf_counter()
    gl_dir = out_root / "glossary_audit"
    gl_man = gl_dir / "glossary_audit.json"
    if resume and gl_man.is_file():
        gl_data = _safe_json(gl_man)
        _record_stage(
            "glossary_guard",
            status="resumed",
            elapsed=time.perf_counter() - t0,
            encoder="cpu_non_video",
            out_bytes=_file_size(gl_man),
            detail={"passed": gl_data.get("passed"), "files_scanned": gl_data.get("files_scanned")},
        )
    else:
        from muse.creative_glossary_guard import audit_and_fix_glossary

        gl_data = audit_and_fix_glossary(
            src_dir,
            glossary_path=glossary_path,
            apply_fixes=bool(fix_glossary),
            output_dir=gl_dir,
        )
        _record_stage(
            "glossary_guard",
            status="executed",
            elapsed=time.perf_counter() - t0,
            encoder="cpu_non_video",
            out_bytes=_file_size(gl_man),
            detail={
                "passed": gl_data.get("passed"),
                "files_scanned": gl_data.get("files_scanned"),
                "findings_count": gl_data.get("findings_count"),
            },
        )

    # 2. BGM Mix (-c:v copy + sidechain ducking)
    if not skip_bgm:
        t0 = time.perf_counter()
        bgm_dir = out_root / "bgm_mixed"
        bgm_man = bgm_dir / "bgm_mix_manifest.json"
        bgm_data = _safe_json(bgm_man) if (resume and bgm_man.is_file()) else {}
        bgm_out_mp4 = (bgm_dir / str(bgm_data.get("output_video") or "")) if bgm_data.get("output_video") else None
        if resume and bgm_out_mp4 and bgm_out_mp4.is_file() and bgm_out_mp4.stat().st_size > 4096:
            current_video = bgm_out_mp4
            _record_stage(
                "bgm_mix",
                status="resumed",
                elapsed=time.perf_counter() - t0,
                encoder="copy",
                media_dur=bgm_data.get("duration_sec"),
                out_bytes=_file_size(bgm_out_mp4),
                detail={"output_video": bgm_out_mp4.name, "measured_lufs": bgm_data.get("measured_lufs")},
            )
        else:
            from muse.creative_bgm_library import mix_bgm_onto_video

            in_b = _file_size(current_video)
            bgm_data = mix_bgm_onto_video(
                current_video,
                library_dir=bgm_library_dir,
                mood=str(profile.get("bgm_mood") or "editorial"),
                target_lufs=float(profile.get("target_lufs") or -14.0),
                output_dir=bgm_dir,
            )
            current_video = bgm_dir / str(bgm_data["output_video"])
            _record_stage(
                "bgm_mix",
                status="executed",
                elapsed=time.perf_counter() - t0,
                encoder="copy",
                media_dur=bgm_data.get("duration_sec"),
                in_bytes=in_b,
                out_bytes=_file_size(current_video),
                detail={
                    "output_video": current_video.name,
                    "bgm_track": bgm_data.get("bgm_track"),
                    "measured_lufs": bgm_data.get("measured_lufs"),
                },
            )
    else:
        stages_out.append({"stage": "bgm_mix", "status": "skipped", "elapsed_sec": 0.0, "encoder": "none", "output_bytes": 0})

    # 3. Intro/Outro Bumper Package + SRT cue shift
    if not skip_bumper:
        t0 = time.perf_counter()
        bmp_dir = out_root / "bumper_packaged"
        bmp_man = bmp_dir / "bumper_manifest.json"
        bmp_data = _safe_json(bmp_man) if (resume and bmp_man.is_file()) else {}
        bmp_out_mp4 = (bmp_dir / str(bmp_data.get("output_video") or "")) if bmp_data.get("output_video") else None
        if resume and bmp_out_mp4 and bmp_out_mp4.is_file() and bmp_out_mp4.stat().st_size > 4096:
            current_video = bmp_out_mp4
            if (bmp_dir / "subtitles_shifted.srt").is_file():
                final_srt_rel = "bumper_packaged/subtitles_shifted.srt"
            _record_stage(
                "bumper_package",
                status="resumed",
                elapsed=time.perf_counter() - t0,
                encoder=str(bmp_data.get("used_encoder") or "h264_amf"),
                media_dur=bmp_data.get("total_duration_sec"),
                out_bytes=_file_size(bmp_out_mp4),
                detail={"output_video": bmp_out_mp4.name, "shifted_srt": final_srt_rel},
            )
        else:
            from muse.creative_intro_outro import package_video_with_bumpers, shift_srt_timestamps

            in_b = _file_size(current_video)
            intro_s = float(profile.get("intro_sec") or 2.5)
            outro_s = float(profile.get("outro_sec") or 3.0)
            bmp_data = package_video_with_bumpers(
                current_video,
                intro_sec=intro_s,
                outro_sec=outro_s,
                theme=str(profile.get("theme") or "obsidian_gold"),
                brand_tag=str(profile.get("brand_tag") or "MUSE STUDIO"),
                intro_title=pack.get("title_card") or pack.get("topic"),
                intro_subtitle=pack.get("audience"),
                outro_cta=pack.get("outro_card"),
                output_dir=bmp_dir,
            )
            current_video = bmp_dir / str(bmp_data["output_video"])
            shifted_srt = bmp_dir / "subtitles_shifted.srt"
            if not shifted_srt.is_file() and src_srt is not None:
                shifted_srt.write_text(
                    shift_srt_timestamps(src_srt.read_text(encoding="utf-8-sig"), intro_s),
                    encoding="utf-8",
                )
            if shifted_srt.is_file():
                final_srt_rel = "bumper_packaged/subtitles_shifted.srt"
            _record_stage(
                "bumper_package",
                status="executed",
                elapsed=time.perf_counter() - t0,
                encoder=str(bmp_data.get("used_encoder") or "h264_amf"),
                media_dur=bmp_data.get("total_duration_sec"),
                in_bytes=in_b,
                out_bytes=_file_size(current_video),
                detail={
                    "output_video": current_video.name,
                    "used_encoder": bmp_data.get("used_encoder"),
                    "shifted_srt": final_srt_rel,
                },
            )
    else:
        stages_out.append({"stage": "bumper_package", "status": "skipped", "elapsed_sec": 0.0, "encoder": "none", "output_bytes": 0})

    # 4. Channel Video Branding (-c:a copy)
    if not skip_branding:
        t0 = time.perf_counter()
        brd_dir = out_root / "branded_video"
        brd_man = brd_dir / "branding_manifest.json"
        brd_data = _safe_json(brd_man) if (resume and brd_man.is_file()) else {}
        brd_out_mp4 = (brd_dir / str(brd_data.get("output_video") or "")) if brd_data.get("output_video") else None
        if resume and brd_out_mp4 and brd_out_mp4.is_file() and brd_out_mp4.stat().st_size > 4096:
            current_video = brd_out_mp4
            _record_stage(
                "brand_video",
                status="resumed",
                elapsed=time.perf_counter() - t0,
                encoder=str(brd_data.get("used_encoder") or "h264_amf"),
                media_dur=brd_data.get("duration_sec"),
                out_bytes=_file_size(brd_out_mp4),
                detail={"output_video": brd_out_mp4.name, "brand_tag": profile.get("brand_tag")},
            )
        else:
            from muse.creative_video_branding import apply_video_branding

            in_b = _file_size(current_video)
            brd_data = apply_video_branding(
                current_video,
                output_dir=brd_dir,
                brand_tag=str(profile.get("brand_tag") or "MUSE STUDIO"),
                lower_third_title=pack.get("title_card") or pack.get("topic"),
                lower_third_subtitle=pack.get("audience"),
                cta_text=pack.get("outro_card"),
                theme=str(profile.get("theme") or "obsidian_gold"),
                corner=str(profile.get("corner") or "top_right"),
            )
            current_video = brd_dir / str(brd_data["output_video"])
            _record_stage(
                "brand_video",
                status="executed",
                elapsed=time.perf_counter() - t0,
                encoder=str(brd_data.get("used_encoder") or "h264_amf"),
                media_dur=brd_data.get("duration_sec"),
                in_bytes=in_b,
                out_bytes=_file_size(current_video),
                detail={
                    "output_video": current_video.name,
                    "used_encoder": brd_data.get("used_encoder"),
                    "audio_stream_copied": brd_data.get("audio_stream_copied"),
                },
            )
    else:
        stages_out.append({"stage": "brand_video", "status": "skipped", "elapsed_sec": 0.0, "encoder": "none", "output_bytes": 0})

    # 5. Publish Checklist
    if not skip_checklist:
        t0 = time.perf_counter()
        chk_dir = out_root / "publish_checklist"
        chk_man = chk_dir / "publish_checklist.json"
        if resume and chk_man.is_file():
            chk_data = _safe_json(chk_man)
            checklist_rel = "publish_checklist/PUBLISH_CHECKLIST.html"
            _record_stage(
                "publish_checklist",
                status="resumed",
                elapsed=time.perf_counter() - t0,
                encoder="cpu_non_video",
                out_bytes=_file_size(chk_man),
                detail={"tasks_count": chk_data.get("tasks_count"), "ready_count": chk_data.get("ready_count")},
            )
        else:
            from muse.creative_publish_checklist import build_publish_checklist

            chk_data = build_publish_checklist(src_dir, output_dir=chk_dir)
            checklist_rel = "publish_checklist/PUBLISH_CHECKLIST.html"
            _record_stage(
                "publish_checklist",
                status="executed",
                elapsed=time.perf_counter() - t0,
                encoder="cpu_non_video",
                out_bytes=_file_size(chk_man),
                detail={"tasks_count": chk_data.get("tasks_count"), "ready_count": chk_data.get("ready_count")},
            )
    else:
        stages_out.append({"stage": "publish_checklist", "status": "skipped", "elapsed_sec": 0.0, "encoder": "none", "output_bytes": 0})

    # 6. Optional Verified Archive
    if with_archive:
        t0 = time.perf_counter()
        arc_dir = out_root / "verified_archive"
        arc_man = arc_dir / "archive_manifest.json"
        if resume and arc_man.is_file():
            arc_data = _safe_json(arc_man)
            archive_rel = f"verified_archive/{arc_data.get('bundle_file', '')}"
            _record_stage(
                "verified_archive",
                status="resumed",
                elapsed=time.perf_counter() - t0,
                encoder="cpu_non_video",
                out_bytes=int(arc_data.get("bundle_bytes") or 0),
                detail={"bundle_file": arc_data.get("bundle_file"), "files_count": arc_data.get("files_count")},
            )
        else:
            from muse.creative_archive_bundle import export_verified_archive

            arc_data = export_verified_archive(out_root, output_dir=arc_dir)
            archive_rel = f"verified_archive/{arc_data['bundle_file']}"
            _record_stage(
                "verified_archive",
                status="executed",
                elapsed=time.perf_counter() - t0,
                encoder="cpu_non_video",
                out_bytes=int(arc_data.get("bundle_bytes") or 0),
                detail={"bundle_file": arc_data.get("bundle_file"), "files_count": arc_data.get("files_count")},
            )

    total_elapsed = round(time.perf_counter() - t_all, 3)
    final_video_rel = (
        current_video.relative_to(out_root).as_posix()
        if str(current_video).startswith(str(out_root))
        else str(current_video)
    )

    checksum_lines: list[str] = []
    if current_video.is_file() and str(current_video).startswith(str(out_root)):
        checksum_lines.append(f"{_sha256_file(current_video)}  {final_video_rel}")

    md_lines = [
        f"# 频道精制成品交付单：{profile['display_name']} (`{pid}`)",
        "",
        f"- **源交付目录**：`{src_dir.name}`｜**品牌标**：`{profile['brand_tag']}`｜**视觉主题**：`{profile['theme']}`",
        f"- **音频规格**：BGM 情绪 `{profile['bgm_mood']}` · 目标响度 `{profile['target_lufs']} LUFS`｜**片头/片尾**：`{profile['intro_sec']}s / {profile['outro_sec']}s`",
        f"- **最终主视频**：`{final_video_rel}`（{round(_file_size(current_video)/(1024*1024), 2)} MB）｜**总耗时**：`{total_elapsed}s`",
        "",
        "| 阶段 | 状态 | 耗时 (s) | 编码器 | 产出 (MB) |",
        "| --- | --- | ---: | --- | ---: |",
    ]
    for st in stages_out:
        md_lines.append(
            f"| `{st['stage']}` | `{st['status']}` | {st['elapsed_sec']} | `{st['encoder']}` | {round(int(st['output_bytes'])/(1024*1024), 2)} |"
        )
    md_lines.append("")
    receipt_md = out_root / "PRODUCTION_RECEIPT.md"
    receipt_md.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(receipt_md)}  {receipt_md.name}")

    manifest: dict[str, Any] = {
        "schema": "muse_channel_production_v20",
        "produced_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src_dir),
        "output_dir": str(out_root),
        "profile_id": pid,
        "profile": profile,
        "source_video": str(src_video),
        "final_video": final_video_rel,
        "final_video_bytes": _file_size(current_video),
        "shifted_srt": final_srt_rel,
        "checklist_html": checklist_rel,
        "archive_bundle": archive_rel,
        "total_elapsed_sec": total_elapsed,
        "executed_stages": sum(1 for s in stages_out if s["status"] == "executed"),
        "resumed_stages": sum(1 for s in stages_out if s["status"] == "resumed"),
        "stages": stages_out,
        "artifacts": {
            "receipt_md": receipt_md.name,
            "manifest_json": "production_manifest.json",
            "sha256sums": "SHA256SUMS.txt",
        },
    }
    man_path = out_root / "production_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse produce",
        description="Channel-Profile-Driven Full-Stack Producer (Glossary + BGM Ducking + Intro/Outro + Branding + Checklist + Telemetry).",
    )
    parser.add_argument("delivery_dir", help="Target delivery directory containing source MP4 & creative_pack.json")
    parser.add_argument("--profile", default=None, help="Channel profile_id (defaults to active studio channel profile)")
    parser.add_argument("--profiles-registry", default=None, help="Optional custom channel_profiles.json path")
    parser.add_argument("--glossary", default=None, help="Optional custom brand_glossary.json path")
    parser.add_argument("--bgm-library", default="artifacts/bgm_library", help="Local BGM library directory")
    parser.add_argument("--telemetry-ledger", default=None, help="Optional custom telemetry_ledger.json path")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <delivery_dir>/channel_production_<profile>)")
    parser.add_argument("--fix-glossary", action="store_true", help="Auto-fix brand/tech glossary aliases in-place")
    parser.add_argument("--skip-bgm", action="store_true", help="Skip BGM sidechain-ducking stage")
    parser.add_argument("--skip-bumper", action="store_true", help="Skip Intro/Outro bumper stage")
    parser.add_argument("--skip-branding", action="store_true", help="Skip channel watermark/lower-third branding stage")
    parser.add_argument("--skip-checklist", action="store_true", help="Skip multi-platform publish checklist stage")
    parser.add_argument("--with-archive", action="store_true", help="Also package final channel production into a verified ZIP bundle")
    parser.add_argument("--force", action="store_true", help="Re-run all stages instead of resuming completed checkpoints")
    parser.add_argument("--dry-run", action="store_true", help="Preview channel profile plan & checkpoint status without rendering")
    args = parser.parse_args(list(argv) if argv is not None else None)

    res = run_channel_production(
        args.delivery_dir,
        profile_id=args.profile,
        profiles_registry_path=args.profiles_registry,
        glossary_path=args.glossary,
        bgm_library_dir=args.bgm_library,
        telemetry_ledger_path=args.telemetry_ledger,
        output_dir=args.output_dir,
        fix_glossary=bool(args.fix_glossary),
        skip_bgm=bool(args.skip_bgm),
        skip_bumper=bool(args.skip_bumper),
        skip_branding=bool(args.skip_branding),
        skip_checklist=bool(args.skip_checklist),
        with_archive=bool(args.with_archive),
        resume=not bool(args.force),
        dry_run=bool(args.dry_run),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
