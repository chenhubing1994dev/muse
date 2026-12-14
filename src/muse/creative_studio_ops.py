"""Studio operational toolkit — [DEPRECATED LEGACY OPS SHELL].

DEPRECATED (Phase 11 Convergence): Replaced by Muse's 12GB VRAM Pipeline Orchestrator
(`vram_pipeline_orchestrator.py`), 6-Act Autonomous Soul Grand Theater (`soul_autonomous_theater.py`),
and Dual-Persona Roundtable Podcast WAV Studio (`soul_aesthetic_podcast.py`). Retained solely for
backward-compatible helper imports.
"""
from __future__ import annotations

DEPRECATED_LEGACY_OPS_NOTICE = (
    "creative_studio_ops.py is deprecated as of Phase 11; use soul_autonomous_theater.py "
    "and soul_aesthetic_podcast.py instead."
)

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.hashing import sha256_file as _sha256_file

_TOKEN_SPLIT_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
_ALLOWED_DELIVERY_NAMES = {
    "DELIVERY_README.md",
    "studio_preview.html",
    "BATCH_INDEX.md",
    "COPY_KIT.md",
    "CAMPAIGN_CALENDAR.md",
    "topics_campaign.csv",
    "campaign_plan.json",
    "shot_backfill_plan.json",
    "SERIES_CHAPTERS.txt",
    "series_render_manifest.json",
    "TOPIC_RADAR_REPORT.md",
    "topics_radar.csv",
    "topic_radar.json",
    "SLICE_SUMMARY.md",
    "slices_manifest.json",
    "STUDIO_WEEKLY_DIGEST.html",
    "STUDIO_WEEKLY_DIGEST.md",
    "studio_ops_digest.json",
    "CAROUSEL_POST.md",
    "carousel_manifest.json",
    "CAROUSEL_CONTACT_SHEET.jpg",
    "AUDIO_MASTER_REPORT.md",
    "audio_master_report.json",
    "podcast_master.mp3",
    "OMNI_HUB.html",
    "OMNI_SUMMARY.md",
    "omni_manifest.json",
    "STORAGE_AUDIT_REPORT.md",
    "storage_audit.json",
    "ARTICLE_WECHAT.html",
    "ARTICLE_MARKDOWN.md",
    "article_manifest.json",
    "AB_COMPARE_REPORT.html",
    "AB_COMPARE_REPORT.md",
    "ab_compare.json",
    "BRANDING_REPORT.md",
    "branding_manifest.json",
    "STUDIO_RELEASE_CALENDAR.ics",
    "STUDIO_RELEASE_CALENDAR.csv",
    "STUDIO_RELEASE_CALENDAR.html",
    "release_calendar.json",
    "PUBLISH_CHECKLIST.html",
    "PUBLISH_CHECKLIST.md",
    "publish_checklist.json",
    "BGM_LIBRARY_CATALOG.md",
    "bgm_library_index.json",
    "BGM_MIX_REPORT.md",
    "bgm_mix_manifest.json",
    "GLOSSARY_AUDIT_REPORT.md",
    "glossary_audit.json",
    "BUMPER_PACKAGE_REPORT.md",
    "bumper_manifest.json",
    "subtitles_shifted.srt",
    "CHANNEL_PROFILES_MATRIX.md",
    "channel_profiles_snapshot.json",
    "ARCHIVE_REPORT.md",
    "archive_manifest.json",
    "PRODUCTION_RECEIPT.md",
    "production_manifest.json",
    "STUDIO_TELEMETRY.html",
    "STUDIO_TELEMETRY.md",
    "studio_telemetry.json",
    "CHANNEL_MATRIX_HUB.html",
    "CHANNEL_MATRIX_SUMMARY.md",
    "channel_matrix_manifest.json",
    "REVIEW_PLAYER.html",
    "REVIEW_GUIDE.md",
    "review_pack_manifest.json",
    "REVIEW_ACTION_LIST.md",
    "review_markers.edl",
    "review_markers.csv",
    "review_import_manifest.json",
    "podcast_feed.xml",
    "PODCAST_HUB.html",
    "PODCAST_FEED_SUMMARY.md",
    "podcast_rss_manifest.json",
    "RELEASE_GATE_REPORT.html",
    "RELEASE_GATE_REPORT.md",
    "release_gate.json",
    "STUDIO_READINESS_MATRIX.html",
    "STUDIO_READINESS_MATRIX.md",
    "studio_readiness_matrix.json",
    "DELIVERY_CERTIFICATE.html",
    "DELIVERY_CERTIFICATE.md",
    "delivery_certificate.json",
    "PUBLISH_RECEIPT_LEDGER.html",
    "PUBLISH_RECEIPT_LEDGER.md",
    "publish_receipts.json",
    "STUDIO_ROI_REPORT.html",
    "STUDIO_ROI_REPORT.md",
    "studio_roi_report.json",
    "SPRINT_BLUEPRINT.html",
    "SPRINT_BLUEPRINT.md",
    "sprint_batch_queue.csv",
    "sprint_blueprint.json",
    "SPONSOR_SETTLEMENT.html",
    "SPONSOR_SETTLEMENT.md",
    "sponsor_settlement.json",
    "STUDIO_REVENUE_LEDGER.html",
    "STUDIO_REVENUE_LEDGER.md",
    "studio_revenue_ledger.csv",
    "studio_revenue_ledger.json",
    "RIGHTS_CLEARANCE_PACK.html",
    "RIGHTS_CLEARANCE_PACK.md",
    "rights_clearance.json",
    "CLIENT_HANDOVER_PORTAL.html",
    "CLIENT_HANDOVER_PORTAL.md",
    "client_portal_manifest.json",
    "STUDIO_COCKPIT.html",
    "STUDIO_COCKPIT.md",
    "studio_cockpit.json",
    "CLOSEOUT_SUMMARY.html",
    "CLOSEOUT_SUMMARY.md",
    "closeout_manifest.json",
    "studio_backup_manifest.json",
    "REVISION_DIFF.html",
    "REVISION_DIFF.md",
    "delivery_diff.json",
    "STUDIO_WATCH_REPORT.html",
    "STUDIO_WATCH_REPORT.md",
    "studio_watch_latest.json",
    "studio_watch_history.json",
    "CLIENT_CRM_HUB.html",
    "CLIENT_CRM_HUB.md",
    "client_crm.json",
    "client_crm.csv",
    "RETENTION_AUDIT.html",
    "RETENTION_AUDIT.md",
    "retention_plan.json",
    "MEDIA_RATECARD.html",
    "MEDIA_RATECARD.md",
    "media_ratecard.json",
    "EXECUTIVE_BRIEF.html",
    "EXECUTIVE_BRIEF.md",
    "executive_brief.json",
    "SPONSOR_PROPOSAL.html",
    "SPONSOR_PROPOSAL.md",
    "sponsor_proposal.json",
    "template_manifest.json",
    "TEMPLATE_CARD.md",
    "TEMPLATE_ORIGIN.json",
    "PRODUCTION_SCHEDULE.html",
    "PRODUCTION_SCHEDULE.md",
    "production_schedule.json",
    "production_schedule.csv",
    "RECEIVABLES_LEDGER.html",
    "RECEIVABLES_LEDGER.md",
    "receivables_ledger.json",
    "receivables_ledger.csv",
    "PROJECT_PNL_REPORT.html",
    "PROJECT_PNL_REPORT.md",
    "project_pnl_report.json",
    "project_pnl_report.csv",
    "QUARTERLY_TAX_PACK.html",
    "QUARTERLY_TAX_PACK.md",
    "quarterly_tax_pack.json",
    "quarterly_tax_pack.csv",
    "delivery_manifest.json",
    "batch_manifest.json",
    "creative_pack.json",
    "SHA256SUMS.txt",
    "contact_sheet.jpg",
}


def _resolve_ffprobe() -> str | None:
    found = shutil.which("ffprobe")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _probe_mp4_metadata(path: Path, ffprobe: str | None) -> dict[str, Any] | None:
    if not path.is_file() or path.stat().st_size < 1024:
        return None
    if not ffprobe:
        return {
            "width": 0,
            "height": 0,
            "duration": 0.0,
            "fps": 0.0,
            "codec": "unknown",
            "aspect": "unknown",
            "probed": False,
        }
    res = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,codec_name,r_frame_rate:format=duration",
            "-of",
            "json",
            str(path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return None
    try:
        payload = json.loads(res.stdout or "{}")
    except json.JSONDecodeError:
        return None
    streams = payload.get("streams") or []
    if not streams or not isinstance(streams[0], dict):
        return None
    st = streams[0]
    w = int(st.get("width") or 0)
    h = int(st.get("height") or 0)
    if w <= 0 or h <= 0:
        return None
    dur_raw = (payload.get("format") or {}).get("duration")
    try:
        dur = float(dur_raw) if dur_raw is not None else 0.0
    except ValueError:
        dur = 0.0
    fps = 0.0
    rfr = str(st.get("r_frame_rate") or "")
    if "/" in rfr:
        num, den = rfr.split("/", 1)
        try:
            fps = round(float(num) / max(1.0, float(den)), 2)
        except ValueError:
            fps = 0.0
    elif rfr:
        try:
            fps = round(float(rfr), 2)
        except ValueError:
            fps = 0.0
    ratio = w / max(1, h)
    aspect = "landscape" if ratio >= 1.15 else ("portrait" if ratio <= 0.87 else "square")
    return {
        "width": w,
        "height": h,
        "duration": round(dur, 2),
        "fps": fps,
        "codec": str(st.get("codec_name") or "unknown"),
        "aspect": aspect,
        "probed": True,
    }


def _tokenize_search_text(text: str) -> set[str]:
    tokens: set[str] = set()
    for part in _TOKEN_SPLIT_RE.split(str(text or "").lower()):
        part = part.strip()
        if not part:
            continue
        if len(part) >= 2:
            tokens.add(part)
        # Add 2-char CJK bigrams for fuzzy Chinese/Cantonese topic matching
        cjk = "".join(ch for ch in part if "\u4e00" <= ch <= "\u9fff")
        for i in range(len(cjk) - 1):
            tokens.add(cjk[i : i + 2])
    return tokens


def scan_shot_library(
    directories: Sequence[str | Path],
    *,
    recursive: bool = True,
    min_duration: float = 1.5,
    max_files: int = 200,
) -> dict[str, Any]:
    """Read-only scan of local directories to catalog valid, deduplicated MP4 footage clips."""
    ffprobe = _resolve_ffprobe()
    seen_sha: set[str] = set()
    clips: list[dict[str, Any]] = []
    skipped = 0

    candidates: list[Path] = []
    for raw_dir in directories:
        base = Path(raw_dir)
        if base.is_file() and base.suffix.lower() == ".mp4":
            candidates.append(base)
        elif base.is_dir():
            it = base.rglob("*.mp4") if recursive else base.glob("*.mp4")
            for p in sorted(it):
                if p.name.startswith("._") or p.name.startswith("."):
                    continue
                candidates.append(p)
                if len(candidates) >= max_files:
                    break

    for mp4 in candidates:
        meta = _probe_mp4_metadata(mp4, ffprobe)
        if not meta:
            skipped += 1
            continue
        if meta["probed"] and meta["duration"] < float(min_duration):
            skipped += 1
            continue
        digest = _sha256_file(mp4)
        if digest in seen_sha:
            skipped += 1
            continue
        seen_sha.add(digest)
        min_dim = min(meta["width"], meta["height"])
        q_score = 40.0
        if min_dim >= 720:
            q_score += 30.0
        elif min_dim >= 480:
            q_score += 18.0
        if meta["fps"] >= 23.0:
            q_score += 15.0
        elif meta["fps"] >= 15.0:
            q_score += 8.0
        if 3.0 <= meta["duration"] <= 60.0:
            q_score += 15.0
        elif meta["duration"] >= 1.5:
            q_score += 8.0

        clips.append({
            "path": str(mp4.resolve()),
            "name": mp4.name,
            "parent": mp4.parent.name,
            "bytes": mp4.stat().st_size,
            "sha256": digest,
            **meta,
            "quality_score": round(q_score, 1),
        })

    clips.sort(key=lambda c: (-float(c["quality_score"]), -float(c["duration"]), c["name"]))
    return {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "directories": [str(Path(d)) for d in directories],
        "ffprobe_available": bool(ffprobe),
        "total_clips": len(clips),
        "skipped_or_duplicate": skipped,
        "clips": clips,
    }


def select_shots_for_topic(
    catalog: dict[str, Any],
    topic: str,
    *,
    count: int = 3,
    prefer_aspect: str = "any",
    min_duration: float = 1.5,
) -> list[dict[str, Any]]:
    """Rank and pick diverse, high-quality local clips matching a topic and preferred aspect."""
    topic_tokens = _tokenize_search_text(topic)
    pref = str(prefer_aspect or "any").strip().lower()
    scored: list[tuple[float, dict[str, Any]]] = []
    for clip in catalog.get("clips") or []:
        if clip.get("probed") and float(clip.get("duration") or 0.0) < float(min_duration):
            continue
        clip_tokens = _tokenize_search_text(f"{clip.get('parent', '')} {clip.get('name', '')}")
        overlap = len(topic_tokens & clip_tokens)
        score = float(clip.get("quality_score") or 40.0) + overlap * 18.0
        if pref in {"landscape", "portrait", "square"} and clip.get("aspect") == pref:
            score += 14.0
        scored.append((round(score, 2), {**clip, "match_score": round(score, 2), "token_hits": overlap}))
    scored.sort(key=lambda item: (-item[0], item[1]["name"]))
    return [row for _, row in scored[: max(1, int(count))]]


def _snap_wan21_frames(duration_sec: float, fps: int = 16, max_frames: int = 81) -> int:
    """Clamp frame count to Wan 2.1 valid `4n + 1` form within 12GB VRAM ceiling (<= 81 frames)."""
    raw = max(17, min(int(max_frames), int(round(max(1.5, float(duration_sec)) * max(8, int(fps))))))
    k = max(4, (raw - 1) // 4)
    return min(int(max_frames), k * 4 + 1)


def _build_comfy_wan21_workflow(
    *,
    positive_prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    frames: int,
    steps: int,
    shift: float,
    seed: int,
    filename_prefix: str,
) -> dict[str, Any]:
    """Build a clean, 12GB-VRAM-safe ComfyUI Wan 2.1 T2V API workflow payload."""
    return {
        "meta": {
            "generator": "muse_creative_studio_ops",
            "vram_budget_gb": 12,
            "width": width,
            "height": height,
            "frames": frames,
            "steps": steps,
            "shift": shift,
            "seed": seed,
        },
        "prompt": {
            "1": {"class_type": "CLIPTextEncode", "inputs": {"text": positive_prompt}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt}},
            "3": {
                "class_type": "EmptyHunyuanLatentVideo",
                "inputs": {"width": width, "height": height, "length": frames, "batch_size": 1},
            },
            "4": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": steps,
                    "cfg": 6.0,
                    "sampler_name": "uni_pc",
                    "scheduler": "simple",
                    "denoise": 1.0,
                    "positive": ["1", 0],
                    "negative": ["2", 0],
                    "latent_image": ["3", 0],
                },
            },
            "5": {
                "class_type": "SaveVideo",
                "inputs": {"filename_prefix": filename_prefix, "fps": 16, "samples": ["4", 0]},
            },
        },
    }


def _resolve_queue_json_path(source_path: str | Path) -> tuple[Path, Path]:
    src = Path(source_path)
    if src.is_file():
        delivery_root = src.parent.parent if src.parent.name == "publish_kit" else src.parent
        return src, delivery_root
    cand = src / "publish_kit" / "wan21_shots_queue.json"
    if cand.is_file():
        return cand, src
    direct = src / "wan21_shots_queue.json"
    if direct.is_file():
        return direct, src
    raise FileNotFoundError(f"wan21_shots_queue.json not found under {src} (run `muse publish` first)")


def plan_wan21_queue(
    source_path: str | Path,
    *,
    aspect: str = "16:9",
    output_dir: str | Path | None = None,
    resume: bool = True,
    base_seed: int = 42001,
) -> dict[str, Any]:
    """Validate a Wan 2.1 shot queue against 12GB VRAM limits and export ComfyUI workflow JSONs."""
    queue_path, delivery_root = _resolve_queue_json_path(source_path)
    raw = json.loads(queue_path.read_text(encoding="utf-8-sig"))
    shots_in = raw.get("shots") if isinstance(raw, dict) else None
    if not isinstance(shots_in, list) or not shots_in:
        raise ValueError(f"No shots found in {queue_path}")

    out_root = Path(output_dir) if output_dir else delivery_root
    workflows_dir = out_root / "wan21_workflows"
    shots_dir = out_root / "wan21_shots"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    shots_dir.mkdir(parents=True, exist_ok=True)

    is_portrait = str(aspect).strip() in {"9:16", "portrait", "vertical"}
    width, height = (480, 832) if is_portrait else (832, 480)

    planned: list[dict[str, Any]] = []
    for idx, shot in enumerate(shots_in, start=1):
        if not isinstance(shot, dict):
            continue
        beat = re.sub(r"[^0-9A-Za-z_-]+", "_", str(shot.get("beat") or f"shot_{idx}")).strip("_") or f"shot_{idx}"
        dur = float(shot.get("duration_sec") or 5.0)
        frames = _snap_wan21_frames(dur, fps=16, max_frames=81)
        seed = int(base_seed) + idx * 101
        pos = str(shot.get("positive_prompt") or "").strip()
        neg = str(shot.get("negative_prompt") or "blurry, lowres, watermark").strip()
        target_mp4 = shots_dir / f"shot_{idx:02d}_{beat}.mp4"
        already_done = bool(resume and target_mp4.is_file() and target_mp4.stat().st_size > 1024)

        wf_payload = _build_comfy_wan21_workflow(
            positive_prompt=pos,
            negative_prompt=neg,
            width=width,
            height=height,
            frames=frames,
            steps=24,
            shift=5.0,
            seed=seed,
            filename_prefix=f"muse_{idx:02d}_{beat}",
        )
        wf_path = workflows_dir / f"shot_{idx:02d}_{beat}.json"
        wf_path.write_text(json.dumps(wf_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        planned.append({
            "shot_index": idx,
            "beat": beat,
            "aspect": "9:16" if is_portrait else "16:9",
            "width": width,
            "height": height,
            "frames": frames,
            "seed": seed,
            "vram_safe_12gb": (width % 16 == 0 and height % 16 == 0 and frames <= 81 and (frames - 1) % 4 == 0),
            "workflow_file": str(wf_path.relative_to(out_root).as_posix()),
            "workflow_sha256": _sha256_file(wf_path),
            "target_mp4": str(target_mp4.relative_to(out_root).as_posix()),
            "skip_existing": already_done,
        })

    plan = {
        "planned_at": datetime.now(timezone.utc).isoformat(),
        "queue_source": str(queue_path),
        "output_root": str(out_root),
        "aspect": "9:16" if is_portrait else "16:9",
        "vram_budget_gb": 12,
        "total_shots": len(planned),
        "pending_shots": sum(1 for s in planned if not s["skip_existing"]),
        "skipped_existing": sum(1 for s in planned if s["skip_existing"]),
        "all_vram_safe": all(bool(s["vram_safe_12gb"]) for s in planned),
        "shots": planned,
    }
    plan_path = out_root / "wan21_execution_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    plan["plan_file"] = {"file": plan_path.name, "sha256": _sha256_file(plan_path)}
    return plan


def _default_comfy_submit(endpoint: str, workflow_json: Path, target_mp4: Path) -> Path:
    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("ComfyUI endpoint must be loopback http://127.0.0.1 or http://localhost")
    payload = json.loads(workflow_json.read_text(encoding="utf-8"))
    body = json.dumps({"prompt": payload.get("prompt") or payload}).encode("utf-8")
    req = urllib.request.Request(
        f"{endpoint.rstrip('/')}/prompt",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=15.0) as resp:
        res_data = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
    prompt_id = res_data.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI /prompt did not return prompt_id: {res_data}")
    # Record submitted prompt receipt alongside target path for operator inspection
    receipt = target_mp4.with_suffix(".submitted.json")
    receipt.write_text(json.dumps({"prompt_id": prompt_id, "endpoint": endpoint}, indent=2) + "\n", encoding="utf-8")
    return receipt


def execute_wan21_queue(
    source_path: str | Path,
    *,
    aspect: str = "16:9",
    output_dir: str | Path | None = None,
    comfy_endpoint: str = "http://127.0.0.1:8188",
    resume: bool = True,
    execute: bool = False,
    auto_compose: bool = False,
    submit_fn: Callable[[str, Path, Path], Path] | None = None,
    bundle_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Plan and optionally submit a 12GB-VRAM-safe Wan 2.1 shot queue to local ComfyUI (:8188)."""
    plan = plan_wan21_queue(source_path, aspect=aspect, output_dir=output_dir, resume=resume)
    out_root = Path(plan["output_root"])

    if not execute:
        return {"status": "planned_dry_run", "comfy_online": None, "plan": plan, "rendered_shots": []}

    if submit_fn is None:
        from muse.video_comfy_wan_bridge import probe_comfyui_shot_source

        probe = probe_comfyui_shot_source(comfy_endpoint, timeout_seconds=1.2)
        if not probe.get("online"):
            return {
                "status": "comfyui_offline",
                "comfy_online": False,
                "hint": f"ComfyUI ({comfy_endpoint}) 当前离线；已生成 12GB 显存安全工作流计划 {plan['plan_file']['file']}，启动 ComfyUI 后加 --execute 即可一键渲染。",
                "plan": plan,
                "rendered_shots": [],
            }

    runner = submit_fn or _default_comfy_submit
    rendered_paths: list[str] = []
    submitted_count = 0
    for shot in plan["shots"]:
        target_mp4 = out_root / shot["target_mp4"]
        if shot["skip_existing"]:
            rendered_paths.append(str(target_mp4))
            continue
        wf_path = out_root / shot["workflow_file"]
        out_file = runner(comfy_endpoint, wf_path, target_mp4)
        submitted_count += 1
        if out_file.is_file():
            rendered_paths.append(str(out_file))

    compose_res: dict[str, Any] | None = None
    mp4_ready = [Path(p) for p in rendered_paths if p.lower().endswith(".mp4") and Path(p).is_file()]
    if auto_compose and mp4_ready and (out_root / "creative_pack.json").is_file():
        pack = json.loads((out_root / "creative_pack.json").read_text(encoding="utf-8-sig"))
        composer = bundle_fn
        if composer is None:
            from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle

            composer = compose_cantonese_dual_aspect_bundle
        compose_res = composer(
            narration_text=str(pack.get("narration_script") or ""),
            shot_paths=mp4_ready,
            output_dir=out_root,
            title_card=pack.get("title_card"),
            brand_tag=pack.get("brand_tag") or "MUSE STUDIO",
            outro_card=pack.get("outro_card"),
            creative_pack=pack,
            generate_covers=True,
        )

    return {
        "status": "executed",
        "comfy_online": True,
        "submitted_shots": submitted_count,
        "rendered_shots": rendered_paths,
        "auto_composed": compose_res is not None,
        "compose_result": compose_res,
        "plan": plan,
    }


def _should_include_in_zip(rel: Path, *, include_intermediates: bool) -> bool:
    name = rel.name
    if name.startswith("._") or name.startswith(".") or name.lower().endswith(".zip") or name.lower().endswith(".sha256"):
        return False
    if "publish_kit" in rel.parts or "wan21_workflows" in rel.parts or "localized" in rel.parts:
        return True
    if name in _ALLOWED_DELIVERY_NAMES:
        return True
    if name.startswith("cover_") and name.lower().endswith(".jpg"):
        return True
    if name.lower().endswith(".mp4"):
        return True
    if include_intermediates and name.lower().endswith((".wav", ".srt", ".ass", ".json")):
        return True
    return False


def package_delivery_zip(
    target_dir: str | Path,
    *,
    output_zip: str | Path | None = None,
    include_intermediates: bool = False,
) -> dict[str, Any]:
    """Package a delivery or batch directory into a clean, SHA-256 verified portable ZIP archive."""
    root = Path(target_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")
    zip_path = Path(output_zip).resolve() if output_zip else root.parent / f"{root.name}_delivery_pack.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    included: list[str] = []
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(root.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.resolve() == zip_path:
                continue
            rel = file_path.relative_to(root)
            if not _should_include_in_zip(rel, include_intermediates=include_intermediates):
                continue
            arcname = f"{root.name}/{rel.as_posix()}"
            zf.write(file_path, arcname=arcname)
            included.append(rel.as_posix())

    zip_sha = _sha256_file(zip_path)
    sha_receipt = zip_path.with_name(zip_path.name + ".sha256")
    sha_receipt.write_text(f"{zip_sha}  {zip_path.name}\n", encoding="utf-8")
    return {
        "zip_file": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_sha256": zip_sha,
        "sha256_receipt": str(sha_receipt),
        "included_files_count": len(included),
        "included_files": included,
    }
