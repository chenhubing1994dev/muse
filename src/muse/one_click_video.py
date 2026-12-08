"""Commander-governed One-Click Video Production pipeline (Muse P0 flagship).

Runs the full local-first video creation loop strictly through MuseCommander
and TaskQueue (no second scheduler):

    plan_script -> synthesize_narration -> compose_video -> quality_gate
    -> package_product -> record_experience

Every artifact is verified by FFprobe + full FFmpeg decode + EBU R128 audio QA
(`muse.video_qa.inspect_video_file`), packaged into a `VideoProductBuilder`
verified `video_creator` product (`video.mp4` + `product.zip` + `manifest.json`
+ `qa-report.json` + `subtitles.srt` + `storyboard.json` + `README.md`) ready
for Dashboard playback/download, and written back to Agent Track experience.
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.cantonese_tts import (
    MODEL_LICENSE,
    MODEL_REPO,
    MODEL_REVISION,
    preflight_cantonese_tts_runtime,
    synthesize_cantonese_segment_payload_with_runtime,
)
from muse.dual_track_memory import DualTrackMemory
from muse.media import discover_media_tools
from muse.muse_commander import MuseCommander
from muse.process_utils import no_console_window_kwargs
from muse.research_wiki import ResearchWiki
from muse.video_product_builder import VideoProductBuilder
from muse.video_qa import inspect_video_file
from muse.video_workflow import validate_storyboard

PLATFORM_PROFILES: dict[str, dict[str, Any]] = {
    "douyin": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "抖音 / 竖屏短视频"},
    "xiaohongshu": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "小红书 / 竖屏短视频"},
    "youtube_shorts": {"aspect_ratio": "9:16", "width": 1080, "height": 1920, "fps": 24, "label": "YouTube Shorts"},
    "bilibili": {"aspect_ratio": "16:9", "width": 1920, "height": 1080, "fps": 24, "label": "Bilibili / 横屏视频"},
    "youtube": {"aspect_ratio": "16:9", "width": 1920, "height": 1080, "fps": 24, "label": "YouTube / 横屏视频"},
}

STEPS = (
    "plan_script",
    "synthesize_narration",
    "compose_video",
    "quality_gate",
    "package_product",
    "record_experience",
)

HUMAN_REVIEW_CONFIRMATION_PHRASE = "APPROVE-HUMAN-REVIEW"
HUMAN_REVIEW_DECISIONS = ("approved", "rejected", "changes_requested")
HUMAN_REVIEW_HEADER_NAME = "X-Muse-Human-Review"
HUMAN_REVIEW_PASSPHRASE_MIN_LEN = 12
HUMAN_REVIEW_SCRYPT_N = 131072  # 2^17 (~0.3s, 128 MiB working memory)
HUMAN_REVIEW_SCRYPT_MIN_N = 131072
HUMAN_REVIEW_SCRYPT_R = 8
HUMAN_REVIEW_SCRYPT_P = 1
HUMAN_REVIEW_SCRYPT_DKLEN = 32
HUMAN_REVIEW_SCRYPT_MAXMEM = 256 * 1024 * 1024
HUMAN_REVIEW_HMAC_ALGORITHM = "hmac-sha256-scrypt"
HUMAN_REVIEW_HMAC_DOMAIN = b"|muse-human-review-hmac-v1"
HUMAN_REVIEW_FINGERPRINT_ENV = "MUSE_REVIEW_PASSPHRASE_FINGERPRINT"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HUMAN_REVIEW_CHECKLIST_ITEMS: tuple[dict[str, str], ...] = (
    {"id": "visual_composition_and_aesthetics", "label": "画面构图、清晰度与分镜节奏人工复核"},
    {"id": "cantonese_pronunciation_naturalness", "label": "配音发音自然度、停顿与语义准确度人工复核"},
    {"id": "subtitle_timing_and_accuracy", "label": "字幕断句、错别字与音画时间轴对齐复核"},
    {"id": "audio_mix_and_loudness", "label": "人声与背景音比例、听感舒适度复核"},
    {"id": "editorial_accuracy_and_platform_compliance", "label": "事实准确性、版权合规与平台发布规范复核"},
)
SHOT_SOURCES = ("pil", "comfyui", "wan21", "auto")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_state(run_dir: Path, step: str, data: dict[str, Any]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / f"{step}.json"
    tmp = run_dir / f".{step}.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


def _read_state(run_dir: Path, step: str) -> dict[str, Any]:
    path = run_dir / f"{step}.json"
    if not path.is_file():
        raise FileNotFoundError(f"upstream step state missing: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def build_srt_from_segments(segments: Sequence[dict[str, Any]]) -> str:
    """Build deterministic SRT subtitles strictly from measured audio segment timings."""
    lines: list[str] = []
    for index, seg in enumerate(segments, start=1):
        start_s = float(seg["start_seconds"])
        end_s = float(seg["end_seconds"])
        text = str(seg["text"]).strip()
        lines.append(str(index))
        lines.append(f"{_format_srt_timestamp(start_s)} --> {_format_srt_timestamp(end_s)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def enrich_cantonese_narration_segments(
    scenes: Sequence[dict[str, Any]],
    timed_segments: Sequence[dict[str, Any]],
    *,
    boundary_window_seconds: float = 0.6,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate optional Cantonese Jyutping annotations and snap cuts to human-confirmed prosodic boundaries.

    Preserves conservative linguistics contracts:
    - Never guesses Jyutping from characters; only validates explicit `jyutping_hint` via `muse.jyutping.parse_jyutping`
      and fails closed (`ValueError`) on malformed Jyutping.
    - Never auto-detects acoustic boundaries; delegates cut snapping to `muse.prosodic_boundary.snap_cut_to_verified_boundary`
      (requiring `semantic_boundary_confirmed=True`, non-pitch cue, and `continuity_risk != 'high'`).
    """
    from muse.jyutping import JyutpingError, parse_jyutping
    from muse.prosodic_boundary import snap_cut_to_verified_boundary

    adjusted = [dict(seg) for seg in timed_segments]
    jyutping_reports: list[dict[str, Any]] = []
    boundary_snaps: list[dict[str, Any]] = []

    for idx, (sc, seg) in enumerate(zip(scenes, adjusted)):
        hint = sc.get("jyutping_hint")
        if hint is not None and str(hint).strip():
            try:
                syllables = parse_jyutping(str(hint))
            except JyutpingError as exc:
                raise ValueError(f"invalid jyutping_hint for scene {sc.get('id', idx)}: {exc}") from exc
            meta = {
                "scene_id": str(sc.get("id", idx)),
                "syllable_count": len(syllables),
                "checked_tone_count": sum(1 for s in syllables if s.checked),
                "tones": [s.tone for s in syllables],
            }
            seg["jyutping"] = meta
            jyutping_reports.append(meta)

    for idx in range(min(len(scenes), len(adjusted)) - 1):
        sc = scenes[idx]
        candidates = sc.get("boundary_candidates")
        if not candidates:
            continue
        left = adjusted[idx]
        right = adjusted[idx + 1]
        planned_cut = float(left["end_seconds"])
        snap_res = snap_cut_to_verified_boundary(
            planned_cut,
            candidates,
            window_seconds=boundary_window_seconds,
        )
        applied = False
        if snap_res.get("snapped") is True:
            new_cut = float(snap_res["cut_seconds"])
            left_start = float(left["start_seconds"])
            right_end = float(right["end_seconds"])
            if left_start + 0.4 <= new_cut <= right_end - 0.4:
                left["end_seconds"] = round(new_cut, 3)
                left["duration_seconds"] = round(new_cut - left_start, 3)
                right["start_seconds"] = round(new_cut, 3)
                right["duration_seconds"] = round(right_end - new_cut, 3)
                applied = True
        boundary_snaps.append({
            "after_scene_id": str(sc.get("id", idx)),
            "snapped": bool(snap_res.get("snapped")),
            "applied": applied,
            "original_cut_seconds": snap_res.get("original_cut_seconds"),
            "cut_seconds": left["end_seconds"],
            "reason": snap_res.get("reason"),
        })

    provenance = {
        "jyutping_validated_scenes": len(jyutping_reports),
        "jyutping_reports": jyutping_reports,
        "boundary_checks": len(boundary_snaps),
        "boundaries_snapped": sum(1 for b in boundary_snaps if b["applied"]),
        "boundary_snaps": boundary_snaps,
    }
    return adjusted, provenance


def compute_storyboard_timing_with_rust(
    timed_segments: Sequence[dict[str, Any]],
    *,
    fps: int = 24,
    min_shot_ms: int = 500,
    cli_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compute deterministic shot timing & frame counts via Rust `skill.storyboard.timing`."""
    from muse.rust_skill_bridge import rust_run_skill

    scenes_payload = [
        {
            "scene_id": str(seg["scene_id"]),
            "audio_duration_ms": max(1, int(round(float(seg["duration_seconds"]) * 1000))),
        }
        for seg in timed_segments
    ]
    res = rust_run_skill(
        "skill.storyboard.timing",
        {"scenes": scenes_payload, "fps": int(fps), "min_shot_ms": int(min_shot_ms)},
        cli_path=cli_path,
    )
    if res.get("available") and res.get("ok") and isinstance(res.get("output"), dict):
        out = res["output"]
        return {
            "backend": "rust_muse_skill_core",
            "skill_id": "skill.storyboard.timing",
            "skill_version": str(res.get("version", "")),
            "shots": list(out.get("shots", [])),
            "total_duration_ms": int(out.get("total_duration_ms", 0)),
            "total_frames": int(out.get("total_frames", 0)),
            "fps": int(out.get("fps", fps)),
        }
    cursor_ms = 0
    total_frames = 0
    shots = []
    for idx, item in enumerate(scenes_payload):
        dur_ms = max(item["audio_duration_ms"], int(min_shot_ms))
        frames = max(1, int(math.ceil((dur_ms / 1000.0) * int(fps))))
        shots.append({
            "scene_id": item["scene_id"],
            "index": idx,
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + dur_ms,
            "duration_ms": dur_ms,
            "frame_count": frames,
        })
        cursor_ms += dur_ms
        total_frames += frames
    return {
        "backend": "python_fallback",
        "fallback_reason": str(res.get("error", "rust_cli_unavailable")),
        "skill_id": "skill.storyboard.timing",
        "shots": shots,
        "total_duration_ms": cursor_ms,
        "total_frames": total_frames,
        "fps": int(fps),
    }


def build_srt_with_rust(
    timed_segments: Sequence[dict[str, Any]],
    *,
    max_chars: int = 24,
    max_duration_ms: int = 4000,
    cli_path: str | Path | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build deterministic non-overlapping SRT via Rust `skill.subtitle.timeline` with fallback."""
    from muse.rust_skill_bridge import rust_run_skill

    words: list[dict[str, Any]] = []
    prev_start = 0
    for seg in timed_segments:
        text = str(seg["text"]).strip()
        if not text:
            continue
        start_ms = max(prev_start, int(round(float(seg["start_seconds"]) * 1000)))
        end_ms = max(start_ms + 1, int(round(float(seg["end_seconds"]) * 1000)))
        words.append({"text": text, "start_ms": start_ms, "end_ms": end_ms})
        prev_start = start_ms
    res = rust_run_skill(
        "skill.subtitle.timeline",
        {"words": words, "max_chars": int(max_chars), "max_duration_ms": int(max_duration_ms)},
        cli_path=cli_path,
    )
    if res.get("available") and res.get("ok") and isinstance(res.get("output"), dict):
        entries = res["output"].get("entries") or []
        lines: list[str] = []
        for cue in entries:
            lines.append(str(cue["index"]))
            lines.append(
                f"{_format_srt_timestamp(int(cue['start_ms']) / 1000.0)} --> "
                f"{_format_srt_timestamp(int(cue['end_ms']) / 1000.0)}"
            )
            lines.append(str(cue["text"]))
            lines.append("")
        return "\n".join(lines), {
            "backend": "rust_muse_skill_core",
            "skill_id": "skill.subtitle.timeline",
            "skill_version": str(res.get("version", "")),
            "cue_count": len(entries),
            "total_duration_ms": int(res["output"].get("total_duration_ms", 0)),
        }
    return build_srt_from_segments(timed_segments), {
        "backend": "python_fallback",
        "fallback_reason": str(res.get("error", "rust_cli_unavailable")),
        "skill_id": "skill.subtitle.timeline",
        "cue_count": len(timed_segments),
    }


def build_default_scenes(
    topic: str,
    *,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
) -> list[dict[str, Any]]:
    """Build a deterministic 3-scene Cantonese or Mandarin short-video script (optionally from a production template)."""
    if template_id:
        from muse.video_production_templates import build_template_scenes
        return build_template_scenes(template_id, topic, language=language)
    clean_topic = topic.strip()[:120]
    if language == "zh-HK":
        return [
            {
                "id": "scene_hook",
                "title": "開篇提問",
                "narration": f"今日同大家拆解一個關鍵主題：{clean_topic}。點解愈來愈多創作者開始重視本地自主流程？",
                "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
                "accent_hex": "#D4A359",
            },
            {
                "id": "scene_core",
                "title": "核心方法",
                "narration": "第一步先由統一指揮官規劃分鏡同腳本，第二步用本地粵語引擎配音，再由自動質檢逐幀驗證。",
                "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
                "accent_hex": "#3FA88C",
            },
            {
                "id": "scene_close",
                "title": "驗證交付",
                "narration": "每一條成片都有完整解碼、響度核對同校驗碼，確認合格先至交付，將經驗沉澱返知識庫。",
                "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
                "accent_hex": "#5E8BFF",
            },
        ]
    return [
        {
            "id": "scene_hook",
            "title": "开篇提问",
            "narration": f"今天带你拆解一个关键主题：{clean_topic}。为什么越来越多创作者开始重视本地自主工作流？",
            "visual_prompt": f"Obsidian and warm gold editorial title card introducing {clean_topic}",
            "accent_hex": "#D4A359",
        },
        {
            "id": "scene_core",
            "title": "核心方法",
            "narration": "第一步由统一指挥官规划分镜与脚本，第二步本地语音合成配音，再通过自动质检逐帧验证。",
            "visual_prompt": "Clean architectural flow diagram showing Commander, local TTS, FFmpeg and QA gate",
            "accent_hex": "#3FA88C",
        },
        {
            "id": "scene_close",
            "title": "验证交付",
            "narration": "每条成片都经过完整解码、响度核对与哈希校验，合格后才交付，并将经验回流知识库。",
            "visual_prompt": "Verified delivery badge with checksum, audio loudness meter and knowledge feedback loop",
            "accent_hex": "#5E8BFF",
        },
    ]


def _pick_cjk_font(size: int) -> Any:
    from PIL import ImageFont

    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\mingliub.ttc",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text.strip():
        current += ch
        if len(current) >= max_chars or ch in "。！？!?；;":
            lines.append(current.strip())
            current = ""
    if current.strip():
        lines.append(current.strip())
    return [line for line in lines if line]


def _render_scene_plate(
    output_png: Path,
    *,
    width: int,
    height: int,
    scene_index: int,
    total_scenes: int,
    topic: str,
    scene_title: str,
    narration: str,
    accent_hex: str,
) -> Path:
    """Render a crisp, editorial dark-obsidian + copper-gold scene plate using PIL."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), (14, 17, 24))
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient bands for visual depth
    accent_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    for y in range(0, height, 6):
        ratio = y / max(1, height)
        r = int(14 + ratio * 16 + (accent_rgb[0] * 0.06 * (1 - abs(ratio - 0.35))))
        g = int(17 + ratio * 18 + (accent_rgb[1] * 0.06 * (1 - abs(ratio - 0.35))))
        b = int(24 + ratio * 24 + (accent_rgb[2] * 0.06 * (1 - abs(ratio - 0.35))))
        draw.rectangle([(0, y), (width, min(height, y + 6))], fill=(min(255, r), min(255, g), min(255, b)))

    margin = int(width * 0.08)
    # Top brand header
    font_brand = _pick_cjk_font(max(24, int(width * 0.032)))
    font_title = _pick_cjk_font(max(42, int(width * 0.062)))
    font_body = _pick_cjk_font(max(30, int(width * 0.042)))
    font_small = _pick_cjk_font(max(22, int(width * 0.028)))

    draw.rectangle([(margin, int(height * 0.07)), (width - margin, int(height * 0.07) + 4)], fill=accent_rgb)
    draw.text((margin, int(height * 0.09)), f"MUSE STUDIO  ·  SCENE {scene_index}/{total_scenes}", fill=accent_rgb, font=font_brand)

    # Topic pill
    topic_y = int(height * 0.16)
    for idx, line in enumerate(_wrap_text(topic, 16 if width < height else 28)[:2]):
        draw.text((margin, topic_y + idx * int(width * 0.055)), line, fill=(215, 222, 235), font=font_small)

    # Scene title
    title_y = int(height * 0.30)
    draw.text((margin, title_y), scene_title, fill=(248, 250, 252), font=font_title)
    draw.rectangle([(margin, title_y + int(width * 0.09)), (margin + int(width * 0.28), title_y + int(width * 0.09) + 6)], fill=accent_rgb)

    # Narration card (acts as crisp burned-in Chinese subtitle card, immune to Windows fontconfig issues)
    card_top = int(height * 0.56)
    card_bottom = int(height * 0.84)
    draw.rounded_rectangle(
        [(margin - 16, card_top), (width - margin + 16, card_bottom)],
        radius=24,
        fill=(22, 27, 38),
        outline=accent_rgb,
        width=3,
    )
    wrapped = _wrap_text(narration, 14 if width < height else 26)
    line_step = int(width * 0.062)
    text_y = card_top + 42
    for line in wrapped[:5]:
        draw.text((margin + 14, text_y), line, fill=(240, 244, 248), font=font_body)
        text_y += line_step

    # Progress bar at bottom
    bar_y = int(height * 0.90)
    bar_w = width - 2 * margin
    draw.rounded_rectangle([(margin, bar_y), (margin + bar_w, bar_y + 12)], radius=6, fill=(40, 48, 64))
    prog_w = int(bar_w * (scene_index / max(1, total_scenes)))
    draw.rounded_rectangle([(margin, bar_y), (margin + prog_w, bar_y + 12)], radius=6, fill=accent_rgb)
    draw.text((margin, bar_y + 24), "LOCAL-FIRST  ·  COMMANDER VERIFIED  ·  CANTO-TTS + FFMPEG QA", fill=(148, 163, 184), font=font_small)

    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_png, format="PNG")
    return output_png


def probe_comfyui_shot_source(endpoint: str = "http://127.0.0.1:8188", *, timeout_seconds: float = 2.0) -> dict[str, Any]:
    """Read-only loopback probe for local ComfyUI (:8188) availability and installed checkpoints."""
    import urllib.error
    import urllib.parse
    import urllib.request

    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("ComfyUI endpoint must be loopback http://127.0.0.1 or http://localhost")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = endpoint.rstrip("/")
    probed_at = datetime.now(timezone.utc).isoformat()
    try:
        with opener.open(f"{base}/system_stats", timeout=timeout_seconds) as resp:
            stats = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        return {
            "online": False,
            "api_health": "offline",
            "probed_at": probed_at,
            "version": None,
            "checkpoints": [],
            "model_status": "offline",
            "active_queue_running": 0,
            "active_queue_pending": 0,
            "gpu_device": None,
            "vram_total_bytes": None,
            "vram_used_bytes": None,
            "vram_free_bytes": None,
            "ready_for_diffusion": False,
            "blocker_code": "comfyui_offline",
            "actionable_hint": f"Start local ComfyUI service on {base} or use shot_source='pil'.",
            "error": f"{type(exc).__name__}: {exc}",
        }

    version = None
    sys_info = stats.get("system") if isinstance(stats, dict) else None
    if isinstance(sys_info, dict) and isinstance(sys_info.get("comfyui_version"), str):
        version = sys_info["comfyui_version"]

    gpu_device = None
    vram_free_bytes = None
    vram_total_bytes = None
    vram_used_bytes = None
    devices = stats.get("devices") if isinstance(stats, dict) else None
    if isinstance(devices, list) and devices and isinstance(devices[0], dict):
        gpu_device = str(devices[0].get("name") or "") or None
        raw_free = devices[0].get("vram_free")
        raw_total = devices[0].get("vram_total")
        if isinstance(raw_free, int) and raw_free >= 0:
            vram_free_bytes = raw_free
        if isinstance(raw_total, int) and raw_total >= 0:
            vram_total_bytes = raw_total
        if vram_total_bytes is not None and vram_free_bytes is not None:
            vram_used_bytes = max(0, vram_total_bytes - vram_free_bytes)

    active_queue_running = 0
    active_queue_pending = 0
    try:
        with opener.open(f"{base}/queue", timeout=timeout_seconds) as resp:
            qdata = json.loads(resp.read(128 * 1024).decode("utf-8", errors="replace"))
        if isinstance(qdata, dict):
            active_queue_running = len(qdata.get("queue_running") or [])
            active_queue_pending = len(qdata.get("queue_pending") or [])
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    def _probe_loader_list(node_name: str, field_name: str) -> list[str]:
        try:
            with opener.open(f"{base}/object_info/{node_name}", timeout=timeout_seconds) as resp:
                info = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
            raw = (
                info.get(node_name, {})
                .get("input", {})
                .get("required", {})
                .get(field_name, [[]])
            )
            if isinstance(raw, list) and raw and isinstance(raw[0], list):
                return [str(c) for c in raw[0] if isinstance(c, str) and c.strip()]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
            pass
        return []

    checkpoints = _probe_loader_list("CheckpointLoaderSimple", "ckpt_name")
    diffusion_models = _probe_loader_list("UNETLoader", "unet_name")
    text_encoders = _probe_loader_list("CLIPLoader", "clip_name")
    vaes = [v for v in _probe_loader_list("VAELoader", "vae_name") if v.endswith((".safetensors", ".pt", ".pth", ".ckpt"))]

    wan21_ready = bool(diffusion_models and text_encoders and vaes)
    ready = bool(checkpoints) or wan21_ready
    pipeline_mode = "checkpoint" if checkpoints else ("wan21_split" if wan21_ready else None)
    model_status = (
        "checkpoint_ready" if checkpoints else ("wan21_split_ready" if wan21_ready else "no_models_installed")
    )
    return {
        "online": True,
        "api_health": "healthy" if ready else "degraded",
        "probed_at": probed_at,
        "version": version,
        "checkpoints": checkpoints,
        "diffusion_models": diffusion_models,
        "text_encoders": text_encoders,
        "vaes": vaes,
        "pipeline_mode": pipeline_mode,
        "model_status": model_status,
        "active_queue_running": active_queue_running,
        "active_queue_pending": active_queue_pending,
        "gpu_device": gpu_device,
        "vram_total_bytes": vram_total_bytes,
        "vram_used_bytes": vram_used_bytes,
        "vram_free_bytes": vram_free_bytes,
        "ready_for_diffusion": ready,
        "blocker_code": None if ready else "no_checkpoints_installed",
        "actionable_hint": (
            None
            if ready
            else "ComfyUI is online but checkpoints/ and split diffusion_models/text_encoders/vae are empty; place a ROCm-compatible .safetensors model into ComfyUI/models/checkpoints (or diffusion_models+text_encoders+vae) and refresh."
        ),
        "error": None,
    }


def build_wan21_workflow(
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    num_frames: int,
    diffusion_model: str,
    text_encoder: str,
    vae: str,
    steps: int = 8,
    cfg: float = 5.0,
    tile_size: int = 256,
    overlap: int = 64,
    temporal_size: int = 8,
    temporal_overlap: int = 4,
    clip_device: str = "default",
) -> tuple[dict[str, Any], set[str]]:
    """Construct a split-weight Wan 2.1 ComfyUI workflow with mandatory VAEDecodeTiled for num_frames > 1."""
    aspect_landscape = width >= height
    gen_w, gen_h = (480, 320) if aspect_landscape else (320, 480)
    frames = max(1, int(num_frames))
    use_tiled_vae = frames > 1
    vae_node: dict[str, Any] = (
        {
            "class_type": "VAEDecodeTiled",
            "inputs": {
                "samples": ["8", 0],
                "vae": ["4", 0],
                "tile_size": int(tile_size),
                "overlap": int(overlap),
                "temporal_size": int(temporal_size),
                "temporal_overlap": int(temporal_overlap),
            },
        }
        if use_tiled_vae
        else {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["4", 0]}}
    )
    workflow: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": diffusion_model, "weight_dtype": "default"}},
        "2": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": text_encoder, "type": "wan", "device": clip_device}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt[:400], "clip": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt[:300], "clip": ["3", 0]}},
        "7": {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": gen_w, "height": gen_h, "length": frames, "batch_size": 1}},
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "seed": abs(hash(prompt)) % (2**31 - 1),
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "uni_pc",
                "scheduler": "simple",
                "denoise": 1.0,
                "model": ["2", 0],
                "positive": ["5", 0],
                "negative": ["6", 0],
                "latent_image": ["7", 0],
            },
        },
        "9": vae_node,
        "10": {"class_type": "SaveImage", "inputs": {"filename_prefix": "muse_wan21_shot", "images": ["9", 0]}},
    }
    allowlist = {
        "UNETLoader", "ModelSamplingSD3", "CLIPLoader", "VAELoader",
        "CLIPTextEncode", "EmptyHunyuanLatentVideo", "KSampler",
        "VAEDecode", "VAEDecodeTiled", "SaveImage",
    }
    return workflow, allowlist


def validate_wan21_workflow(
    workflow: dict[str, Any],
    *,
    target_frames: int,
    allowed_nodes: set[str] | None = None,
) -> dict[str, Any]:
    """Validate Wan 2.1 workflow structure, node allowlist, frame count, and mandatory VAEDecodeTiled policy."""
    errors: list[str] = []
    if not isinstance(workflow, dict) or not workflow:
        return {"valid": False, "vae_node": None, "errors": ["workflow must be a non-empty dict"]}

    class_types: dict[str, str] = {}
    for nid, node in workflow.items():
        if not isinstance(node, dict) or not node.get("class_type"):
            errors.append(f"node {nid} missing class_type")
            continue
        ct = str(node["class_type"])
        class_types[str(nid)] = ct
        if allowed_nodes is not None and ct not in allowed_nodes:
            errors.append(f"node {nid} uses disallowed class_type {ct!r}")

    present_types = set(class_types.values())
    for req in ("UNETLoader", "CLIPLoader", "VAELoader", "EmptyHunyuanLatentVideo", "KSampler", "SaveImage"):
        if req not in present_types:
            errors.append(f"missing required node class_type: {req}")

    latent_nodes = [n for n in workflow.values() if isinstance(n, dict) and n.get("class_type") == "EmptyHunyuanLatentVideo"]
    if latent_nodes:
        length = int((latent_nodes[0].get("inputs") or {}).get("length") or 0)
        if length != int(target_frames):
            errors.append(f"EmptyHunyuanLatentVideo length ({length}) != target_frames ({target_frames})")

    expected_vae = "VAEDecodeTiled" if int(target_frames) > 1 else "VAEDecode"
    vae_nodes = [n for n in workflow.values() if isinstance(n, dict) and n.get("class_type") in {"VAEDecode", "VAEDecodeTiled"}]
    actual_vae = str(vae_nodes[0]["class_type"]) if vae_nodes else None
    if int(target_frames) > 1 and actual_vae != "VAEDecodeTiled":
        errors.append(f"multi-frame generation (target_frames={target_frames}) requires VAEDecodeTiled, got {actual_vae!r}")
    elif not vae_nodes:
        errors.append("missing VAE decode node")

    if actual_vae == "VAEDecodeTiled" and vae_nodes:
        inp = vae_nodes[0].get("inputs") or {}
        ts = int(inp.get("tile_size") or 0)
        ov = int(inp.get("overlap") or 0)
        tm = int(inp.get("temporal_size") or 0)
        tov = int(inp.get("temporal_overlap") or 0)
        if ts < 64:
            errors.append(f"VAEDecodeTiled tile_size too small: {ts}")
        if ov < 0 or ov >= ts:
            errors.append(f"VAEDecodeTiled overlap ({ov}) must be in [0, tile_size={ts})")
        if tm < 4:
            errors.append(f"VAEDecodeTiled temporal_size too small: {tm}")
        if tov < 0 or tov >= tm:
            errors.append(f"VAEDecodeTiled temporal_overlap ({tov}) must be in [0, temporal_size={tm})")

    return {
        "valid": len(errors) == 0,
        "target_frames": int(target_frames),
        "expected_vae_node": expected_vae,
        "vae_node": actual_vae,
        "node_count": len(workflow),
        "errors": errors,
    }


def verify_wan21_execution_record(
    history_entry: dict[str, Any],
    *,
    expected_vae_node: str = "VAEDecodeTiled",
    expected_prompt_id: str | None = None,
    expected_workflow_sha256: str | None = None,
    expected_models: dict[str, str] | None = None,
    expected_frames: int | None = None,
    actual_frames: int | None = None,
    output_path: str | Path | None = None,
    expected_output_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify from a ComfyUI history record that execution succeeded and the expected VAE node actually ran."""
    if not isinstance(history_entry, dict):
        return {
            "verified": False,
            "vae_node_executed": False,
            "error_message": "history entry is not a dict",
            "rejection_reasons": ["history_not_dict"],
            "runtime_verified_eligible": False,
        }

    rejection_reasons: list[str] = []
    status = history_entry.get("status") if isinstance(history_entry.get("status"), dict) else {}
    status_str = str(status.get("status_str") or "").lower()
    completed = bool(status.get("completed", False))
    messages = status.get("messages") if isinstance(status.get("messages"), list) else []

    error_message: str | None = None
    for msg in messages:
        if isinstance(msg, (list, tuple)) and len(msg) >= 2 and msg[0] == "execution_error":
            detail = msg[1] if isinstance(msg[1], dict) else {"raw": str(msg[1])}
            error_message = str(detail.get("exception_message") or detail.get("message") or detail)
            rejection_reasons.append(f"execution_error:{error_message}")
            break

    prompt_tuple = history_entry.get("prompt")
    prompt_id = ""
    if isinstance(prompt_tuple, (list, tuple)) and len(prompt_tuple) >= 2 and isinstance(prompt_tuple[1], str):
        prompt_id = prompt_tuple[1].strip()
    elif isinstance(history_entry.get("prompt_id"), str):
        prompt_id = str(history_entry.get("prompt_id")).strip()

    if expected_prompt_id is not None:
        exp_pid = str(expected_prompt_id).strip()
        if not exp_pid or prompt_id != exp_pid:
            rejection_reasons.append(f"prompt_id_mismatch:{prompt_id!r}!={exp_pid!r}")
    if prompt_id and any(prompt_id.lower().startswith(p) for p in ("fake", "mock", "dummy", "forged")):
        rejection_reasons.append(f"forged_prompt_id:{prompt_id}")

    wf_graph = prompt_tuple[2] if isinstance(prompt_tuple, (list, tuple)) and len(prompt_tuple) >= 3 and isinstance(prompt_tuple[2], dict) else {}
    workflow_sha256 = hashlib.sha256(
        json.dumps(wf_graph, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest() if wf_graph else None

    if expected_workflow_sha256 is not None and workflow_sha256 != str(expected_workflow_sha256).strip().lower():
        rejection_reasons.append("workflow_sha256_mismatch")

    vae_in_graph = any(
        isinstance(n, dict) and n.get("class_type") == expected_vae_node
        for n in wf_graph.values()
    )
    if not vae_in_graph:
        rejection_reasons.append(f"missing_expected_vae:{expected_vae_node}")

    if expected_models:
        model_map = {
            "diffusion_model": ("UNETLoader", "unet_name"),
            "text_encoder": ("CLIPLoader", "clip_name"),
            "vae": ("VAELoader", "vae_name"),
        }
        for key, exp_val in expected_models.items():
            spec = model_map.get(key)
            if not spec:
                continue
            ct, field = spec
            matched_node = next(
                (n for n in wf_graph.values() if isinstance(n, dict) and n.get("class_type") == ct),
                None,
            )
            actual_val = str((matched_node.get("inputs") or {}).get(field) or "") if matched_node else ""
            if actual_val != str(exp_val):
                rejection_reasons.append(f"model_mismatch:{key}:{actual_val!r}!={exp_val!r}")

    if expected_frames is not None:
        latent_node = next(
            (n for n in wf_graph.values() if isinstance(n, dict) and n.get("class_type") == "EmptyHunyuanLatentVideo"),
            None,
        )
        wf_frames = int((latent_node.get("inputs") or {}).get("length") or 0) if latent_node else 0
        if wf_frames != int(expected_frames):
            rejection_reasons.append(f"workflow_frames_mismatch:{wf_frames}!={expected_frames}")
        if actual_frames is not None and int(actual_frames) != int(expected_frames):
            rejection_reasons.append(f"actual_frames_mismatch:{actual_frames}!={expected_frames}")

    actual_output_sha256: str | None = None
    output_verified = False
    if output_path is not None:
        op = Path(output_path)
        if not op.is_file() or op.stat().st_size == 0:
            rejection_reasons.append("output_file_missing_or_empty")
        else:
            h = hashlib.sha256()
            with op.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            actual_output_sha256 = h.hexdigest()
            if expected_output_sha256 is not None and actual_output_sha256 != str(expected_output_sha256).strip().lower():
                rejection_reasons.append("output_sha256_mismatch")
            else:
                output_verified = True
    elif expected_output_sha256 is not None:
        rejection_reasons.append("output_path_required_for_sha256_check")

    outputs = history_entry.get("outputs") if isinstance(history_entry.get("outputs"), dict) else {}
    has_media_output = any(
        isinstance(node_out, dict) and (bool(node_out.get("images")) or bool(node_out.get("gifs")) or bool(node_out.get("videos")))
        for node_out in outputs.values()
    )
    if status_str != "success":
        rejection_reasons.append(f"status_not_success:{status_str or 'unknown'}")
    if not completed:
        rejection_reasons.append("not_completed")
    if not has_media_output:
        rejection_reasons.append("no_media_output")

    succeeded = (status_str == "success") and completed and (error_message is None) and has_media_output
    vae_executed = succeeded and vae_in_graph and (len(rejection_reasons) == 0)
    return {
        "verified": vae_executed,
        "status_str": status_str or "unknown",
        "completed": completed,
        "has_media_output": has_media_output,
        "vae_in_workflow_graph": vae_in_graph,
        "vae_node_executed": vae_executed,
        "expected_vae_node": expected_vae_node,
        "prompt_id": prompt_id or None,
        "workflow_sha256": workflow_sha256,
        "output_sha256": actual_output_sha256,
        "runtime_verified_eligible": bool(vae_executed and output_verified and bool(prompt_id)),
        "rejection_reasons": rejection_reasons,
        "error_message": error_message,
    }


def _render_scene_via_comfyui(
    output_png: Path,
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    timeout_seconds: float = 60.0,
    wan21_num_frames: int = 1,
    cancel_check: Callable[[], bool] | None = None,
) -> Path:
    """Attempt to render one scene plate via local ComfyUI (:8188); raises on any failure for clean fallback."""
    if comfyui_shot_renderer is not None:
        produced = Path(
            comfyui_shot_renderer(
                output_png=output_png,
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                endpoint=endpoint,
            )
        )
        if not produced.is_file() or produced.stat().st_size == 0:
            raise RuntimeError("comfyui_shot_renderer did not produce a valid image file")
        return produced

    probe = probe_comfyui_shot_source(endpoint, timeout_seconds=min(3.0, timeout_seconds))
    if not probe.get("online"):
        raise RuntimeError(f"ComfyUI offline at {endpoint}: {probe.get('error')}")
    checkpoints = probe.get("checkpoints") or []
    diffusion_models = probe.get("diffusion_models") or []
    text_encoders = probe.get("text_encoders") or []
    vaes = probe.get("vaes") or []
    pipeline_mode = probe.get("pipeline_mode")
    if not checkpoints and not (diffusion_models and text_encoders and vaes):
        hint = probe.get("actionable_hint") or "install a checkpoint in ComfyUI/models/checkpoints"
        raise RuntimeError(f"ComfyUI online ({probe.get('version')}) but no checkpoints installed in CheckpointLoaderSimple: {hint}")

    import time
    import urllib.parse
    import urllib.request
    from PIL import Image

    from muse.video_engines import ComfyUIClient

    if checkpoints:
        gen_w = max(512, min(1024, (width // 64) * 64))
        gen_h = max(512, min(1024, (height // 64) * 64))
        workflow = {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoints[0]}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt[:400], "clip": ["1", 1]}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative_prompt[:300], "clip": ["1", 1]}},
            "4": {"class_type": "EmptyLatentImage", "inputs": {"width": gen_w, "height": gen_h, "batch_size": 1}},
            "5": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": abs(hash(prompt)) % (2**31 - 1),
                    "steps": 12,
                    "cfg": 6.5,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "latent_image": ["4", 0],
                },
            },
            "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "muse_shot", "images": ["6", 0]}},
        }
        allowlist = {"CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage"}
    else:
        # Split-weight Wan 2.1 (UNETLoader + CLIPLoader(type="wan") + VAELoader)
        num_frames = max(1, int(wan21_num_frames))
        workflow, allowlist = build_wan21_workflow(
            prompt=prompt,
            negative_prompt=negative_prompt,
            width=width,
            height=height,
            num_frames=num_frames,
            diffusion_model=diffusion_models[0],
            text_encoder=text_encoders[0],
            vae=vaes[0],
        )
        wf_check = validate_wan21_workflow(workflow, target_frames=num_frames, allowed_nodes=allowlist)
        if not wf_check["valid"]:
            raise RuntimeError(f"Wan 2.1 workflow validation failed: {wf_check['errors']}")
        timeout_seconds = max(float(timeout_seconds), 120.0 if num_frames == 1 else 360.0)
    client = ComfyUIClient(endpoint=endpoint, timeout_seconds=min(15.0, timeout_seconds))
    queued = client.submit_workflow(workflow, node_allowlist=allowlist, approved=True)
    prompt_id = queued["prompt_id"]
    deadline = time.monotonic() + timeout_seconds
    image_meta: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        if cancel_check is not None and cancel_check():
            try:
                opener_int = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                req_int = urllib.request.Request(f"{endpoint.rstrip('/')}/interrupt", data=b"{}", method="POST")
                opener_int.open(req_int, timeout=2)
            except Exception as exc:
                from muse.error_journal import record_suppressed_error

                record_suppressed_error(
                    "one_click_video._render_scene_via_comfyui.interrupt",
                    exc,
                    context={"prompt_id": prompt_id},
                )
            raise InterruptedError(f"ComfyUI prompt {prompt_id} cancelled by caller")
        hist = client.history(prompt_id)
        entry = hist.get(prompt_id) if isinstance(hist, dict) else None
        if isinstance(entry, dict):
            status_obj = entry.get("status") if isinstance(entry.get("status"), dict) else {}
            if str(status_obj.get("status_str") or "").lower() == "error":
                err_msg = "ComfyUI execution_error"
                for msg in (status_obj.get("messages") or []):
                    if isinstance(msg, (list, tuple)) and len(msg) >= 2 and msg[0] == "execution_error":
                        detail = msg[1] if isinstance(msg[1], dict) else {"raw": str(msg[1])}
                        err_msg = str(detail.get("exception_message") or detail.get("message") or detail)
                        break
                raise RuntimeError(f"ComfyUI prompt {prompt_id} failed: {err_msg}")
            outputs = entry.get("outputs")
            if isinstance(outputs, dict):
                for node_out in outputs.values():
                    images = node_out.get("images") if isinstance(node_out, dict) else None
                    if isinstance(images, list) and images and isinstance(images[0], dict):
                        image_meta = images[0]
                        break
        if image_meta is not None:
            break
        time.sleep(0.5)
    if image_meta is None:
        raise TimeoutError(f"ComfyUI prompt {prompt_id} did not finish within {timeout_seconds}s")

    query = urllib.parse.urlencode({
        "filename": image_meta["filename"],
        "subfolder": image_meta.get("subfolder", ""),
        "type": image_meta.get("type", "output"),
    })
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"{endpoint.rstrip('/')}/view?{query}", timeout=15) as resp:
        raw_bytes = resp.read(25 * 1024 * 1024)
    if not raw_bytes:
        raise RuntimeError(f"ComfyUI prompt {prompt_id} returned empty image payload")
    output_png.parent.mkdir(parents=True, exist_ok=True)
    raw_tmp = output_png.with_suffix(".raw.png")
    raw_tmp.write_bytes(raw_bytes)
    with Image.open(raw_tmp) as img:
        img.convert("RGB").resize((width, height)).save(output_png, format="PNG")
    raw_tmp.unlink(missing_ok=True)
    return output_png


def build_human_review_package(
    product_dir: Path,
    *,
    initiative_id: str,
    version_id: str,
    topic: str,
    platform: str,
    language: str,
    video_path: Path,
    subtitles_path: Path,
    voiceover_bytes: bytes,
    qa_report: dict[str, Any],
) -> dict[str, Any]:
    """Generate a self-contained human review package (video/subtitles/voiceover/checklist) without approving publish."""
    review_dir = product_dir / "review_package"
    review_dir.mkdir(parents=True, exist_ok=True)

    voiceover_dst = review_dir / "voiceover.wav"
    voiceover_dst.write_bytes(voiceover_bytes)

    video_sha = _sha256_file(video_path)
    subtitles_sha = _sha256_file(subtitles_path)
    voiceover_sha = _sha256_file(voiceover_dst)
    now = datetime.now(timezone.utc).isoformat()

    audio_q = qa_report.get("audio_quality", {}) if isinstance(qa_report, dict) else {}
    checklist = [
        {"id": item["id"], "label": item["label"], "status": "pending"}
        for item in HUMAN_REVIEW_CHECKLIST_ITEMS
    ]
    package_doc: dict[str, Any] = {
        "schema_version": 1,
        "initiative_id": initiative_id,
        "version_id": version_id,
        "topic": topic,
        "platform": platform,
        "language": language,
        "created_at": now,
        "artifacts": {
            "video": {"relative_path": "video.mp4", "bytes": video_path.stat().st_size, "sha256": video_sha},
            "subtitles": {"relative_path": "subtitles.srt", "bytes": subtitles_path.stat().st_size, "sha256": subtitles_sha},
            "voiceover": {"relative_path": "review_package/voiceover.wav", "bytes": voiceover_dst.stat().st_size, "sha256": voiceover_sha},
            "checklist": {"relative_path": "review_package/REVIEW_CHECKLIST.md"},
        },
        "technical_qa": {
            "status": qa_report.get("status", "unknown") if isinstance(qa_report, dict) else "unknown",
            "integrated_lufs": audio_q.get("integrated_lufs"),
            "true_peak_dbfs": audio_q.get("true_peak_dbfs"),
            "warnings_count": len(qa_report.get("warnings", [])) if isinstance(qa_report, dict) and isinstance(qa_report.get("warnings"), list) else 0,
            "note": "自动技术质检不代替人工复核；必须由人工批准后才可将 ready_to_publish 置为 true。",
        },
        "checklist": checklist,
        "human_review": {
            "status": "pending",
            "approved": False,
            "decision": "pending",
            "reviewer": None,
            "reviewed_at": None,
            "notes": "",
            "bound_video_sha256": video_sha,
            "bound_subtitles_sha256": subtitles_sha,
            "bound_voiceover_sha256": voiceover_sha,
        },
    }

    checklist_md = review_dir / "REVIEW_CHECKLIST.md"
    checklist_lines = [
        f"# 人工复核检查清单 — {topic}",
        "",
        f"- 产品标识：`{initiative_id}/{version_id}`",
        f"- 平台 / 语言：`{platform}` / `{language}`",
        f"- 成片 `video.mp4` SHA-256：`{video_sha}`（{video_path.stat().st_size} bytes）",
        f"- 字幕 `subtitles.srt` SHA-256：`{subtitles_sha}`（{subtitles_path.stat().st_size} bytes）",
        f"- 配音 `review_package/voiceover.wav` SHA-256：`{voiceover_sha}`（{voiceover_dst.stat().st_size} bytes）",
        f"- 自动技术质检：`{package_doc['technical_qa']['status']}`（LUFS={audio_q.get('integrated_lufs')}, TP={audio_q.get('true_peak_dbfs')} dBFS）",
        "",
        "## 复核项（全部人工确认后方可执行「人工批准」）",
        *[f"- [ ] `{item['id']}`：{item['label']}" for item in HUMAN_REVIEW_CHECKLIST_ITEMS],
        "",
        "## 批准规则",
        f"- 复核人必须为人类身份（`user:<name>` 或 `human:<name>`），拒绝 `agent:` 自动批准。",
        f"- 批准需明确提交确认短语 `{HUMAN_REVIEW_CONFIRMATION_PHRASE}`。",
        "- 批准仅将 `ready_to_publish` 置为 `true`；对外发布仍受发布闸门控制。",
        "",
    ]
    checklist_md.write_text("\n".join(checklist_lines), encoding="utf-8")

    pkg_json_path = review_dir / "review-package.json"
    pkg_tmp = review_dir / ".review-package.json.tmp"
    pkg_tmp.write_text(json.dumps(package_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    pkg_tmp.replace(pkg_json_path)

    return {
        "review_package_dir": str(review_dir),
        "review_package_json": str(pkg_json_path),
        "checklist_md": str(checklist_md),
        "voiceover_wav": str(voiceover_dst),
        "review_package_sha256": _sha256_file(pkg_json_path),
        "bound_video_sha256": video_sha,
        "bound_subtitles_sha256": subtitles_sha,
        "bound_voiceover_sha256": voiceover_sha,
    }


def build_human_review_cli_command(
    initiative_id: str,
    version_id: str,
    *,
    action: str = "approve-review",
) -> str:
    """Return the canonical human-facing interactive CLI command for a video product."""
    return (
        f"python -m muse.one_click_video {action} "
        f"--initiative-id {initiative_id} --version-id {version_id}"
    )


def default_human_review_passphrase_path(products_root: str | Path) -> Path:
    """Default local salted scrypt hash file path for human review passphrase verification."""
    return Path(products_root).resolve().parent / "security" / "human_review_passphrase.json"


def _validate_scrypt_params(n: int, r: int, p: int, dklen: int) -> int:
    if (
        isinstance(n, bool) or isinstance(r, bool) or isinstance(p, bool) or isinstance(dklen, bool)
        or n < HUMAN_REVIEW_SCRYPT_MIN_N or (n & (n - 1)) != 0
        or r < 1 or p < 1 or dklen < 16
    ):
        raise ValueError(
            f"invalid scrypt parameters (require power-of-2 n >= {HUMAN_REVIEW_SCRYPT_MIN_N}, r >= 1, p >= 1, dklen >= 16)"
        )
    return max(HUMAN_REVIEW_SCRYPT_MAXMEM, 256 * r * n)


def hash_human_review_passphrase(
    passphrase: str,
    *,
    salt: bytes | None = None,
    hmac_salt: bytes | None = None,
    n: int | None = None,
    r: int | None = None,
    p: int | None = None,
    dklen: int | None = None,
) -> dict[str, Any]:
    """Derive a salted hashlib.scrypt record (n >= 2^17) for a human-owned review passphrase (never stores plaintext)."""
    if not isinstance(passphrase, str) or len(passphrase) < HUMAN_REVIEW_PASSPHRASE_MIN_LEN:
        raise ValueError(f"human review passphrase must be at least {HUMAN_REVIEW_PASSPHRASE_MIN_LEN} characters")
    scrypt_n = HUMAN_REVIEW_SCRYPT_N if n is None else int(n)
    scrypt_r = HUMAN_REVIEW_SCRYPT_R if r is None else int(r)
    scrypt_p = HUMAN_REVIEW_SCRYPT_P if p is None else int(p)
    scrypt_dklen = HUMAN_REVIEW_SCRYPT_DKLEN if dklen is None else int(dklen)
    maxmem = _validate_scrypt_params(scrypt_n, scrypt_r, scrypt_p, scrypt_dklen)
    raw_salt = salt if salt is not None else secrets.token_bytes(16)
    raw_hmac_salt = hmac_salt if hmac_salt is not None else secrets.token_bytes(16)
    if len(raw_salt) < 16 or len(raw_hmac_salt) < 16:
        raise ValueError("salt and hmac_salt must be at least 16 bytes")
    derived = hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=raw_salt,
        n=scrypt_n,
        r=scrypt_r,
        p=scrypt_p,
        maxmem=maxmem,
        dklen=scrypt_dklen,
    )
    return {
        "schema_version": 2,
        "algorithm": "scrypt",
        "n": scrypt_n,
        "r": scrypt_r,
        "p": scrypt_p,
        "dklen": scrypt_dklen,
        "maxmem": maxmem,
        "salt_hex": raw_salt.hex(),
        "hmac_salt_hex": raw_hmac_salt.hex(),
        "hash_hex": derived.hex(),
        "set_at": datetime.now(timezone.utc).isoformat(),
    }


def get_passphrase_file_fingerprint(store_path: str | Path) -> str:
    """Compute the live SHA-256 fingerprint of the local passphrase hash file (fail-closed)."""
    target = Path(store_path).resolve()
    if not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"passphrase file missing or symlink: {target}")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("algorithm") != "scrypt":
        raise ValueError("invalid passphrase store record")
    return _sha256_file(target)


def _load_passphrase_record(store_path: str | Path) -> tuple[Path, dict[str, Any], str]:
    target = Path(store_path).resolve()
    if not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"passphrase file missing or symlink: {target}")
    record = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("algorithm") != "scrypt":
        raise ValueError("invalid passphrase store record")
    return target, record, _sha256_file(target)


def _derive_human_review_hmac_key(passphrase: str, record: dict[str, Any]) -> bytes:
    hmac_salt_hex = record.get("hmac_salt_hex")
    if not isinstance(hmac_salt_hex, str) or len(hmac_salt_hex) < 32:
        raise ValueError("passphrase record missing hmac_salt_hex")
    hmac_salt = bytes.fromhex(hmac_salt_hex)
    if len(hmac_salt) < 16:
        raise ValueError("hmac_salt must be at least 16 bytes")
    n = int(record["n"])
    r = int(record["r"])
    p = int(record["p"])
    dklen = int(record["dklen"])
    maxmem = max(_validate_scrypt_params(n, r, p, dklen), int(record.get("maxmem", HUMAN_REVIEW_SCRYPT_MAXMEM)))
    return hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=hmac_salt + HUMAN_REVIEW_HMAC_DOMAIN,
        n=n,
        r=r,
        p=p,
        maxmem=maxmem,
        dklen=32,
    )


def _canonical_human_review_mac_payload(
    *,
    initiative_id: str,
    version_id: str,
    review_record: dict[str, Any],
) -> bytes:
    payload = {
        "schema_version": 2,
        "initiative_id": str(initiative_id),
        "version_id": str(version_id),
        "decision": review_record.get("decision"),
        "approved": bool(review_record.get("approved")),
        "real_human_approved": bool(review_record.get("real_human_approved")),
        "test_fixture": bool(review_record.get("test_fixture")),
        "passphrase_verified": bool(review_record.get("passphrase_verified")),
        "reviewer": review_record.get("reviewer"),
        "reviewed_at": review_record.get("reviewed_at"),
        "notes": review_record.get("notes", ""),
        "checklist_checked": list(review_record.get("checklist_checked") or []),
        "bound_video_sha256": review_record.get("bound_video_sha256"),
        "bound_subtitles_sha256": review_record.get("bound_subtitles_sha256"),
        "bound_voiceover_sha256": review_record.get("bound_voiceover_sha256"),
        "passphrase_file_fingerprint": review_record.get("passphrase_file_fingerprint"),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_human_review_hmac(
    passphrase: str,
    store_path: str | Path,
    *,
    initiative_id: str,
    version_id: str,
    review_record: dict[str, Any],
) -> str:
    """Compute HMAC-SHA256 authentication tag over a human_review record using a scrypt-derived key."""
    if not verify_human_review_passphrase(passphrase, store_path):
        raise PermissionError("invalid human review passphrase")
    _, record, _ = _load_passphrase_record(store_path)
    hmac_key = _derive_human_review_hmac_key(passphrase, record)
    canonical = _canonical_human_review_mac_payload(
        initiative_id=initiative_id,
        version_id=version_id,
        review_record=review_record,
    )
    return hmac.new(hmac_key, canonical, hashlib.sha256).hexdigest()


def save_human_review_passphrase_hash(
    store_path: str | Path,
    passphrase: str,
    *,
    old_passphrase: str | None = None,
) -> Path:
    """Persist only the salted scrypt hash record to local storage (atomic write).

    Changing an existing passphrase file requires verifying `old_passphrase` first (fail-closed).
    """
    target = Path(store_path).resolve()
    if target.exists() or target.is_symlink():
        if not verify_human_review_passphrase(old_passphrase, target):
            raise PermissionError("existing passphrase file requires valid old_passphrase to change")
    target.parent.mkdir(parents=True, exist_ok=True)
    record = hash_human_review_passphrase(passphrase)
    tmp = target.parent / f".{target.name}.tmp"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
    return target


def verify_human_review_passphrase(
    passphrase: str | None,
    store_path: str | Path,
    *,
    expected_fingerprint: str | None = None,
) -> bool:
    """Verify a human review passphrase against the local salted scrypt hash and optional fingerprint (fail-closed)."""
    if not isinstance(passphrase, str) or not passphrase:
        return False
    try:
        _, record, live_fp = _load_passphrase_record(store_path)
        if expected_fingerprint is not None:
            clean_exp = expected_fingerprint.strip().lower()
            if not _HEX64_RE.fullmatch(clean_exp) or not hmac.compare_digest(live_fp, clean_exp):
                return False
        salt = bytes.fromhex(str(record["salt_hex"]))
        expected = bytes.fromhex(str(record["hash_hex"]))
        n = int(record["n"])
        r = int(record["r"])
        p = int(record["p"])
        dklen = int(record["dklen"])
        maxmem = max(_validate_scrypt_params(n, r, p, dklen), int(record.get("maxmem", HUMAN_REVIEW_SCRYPT_MAXMEM)))
        if len(salt) < 16 or len(expected) < 16:
            return False
        actual = hashlib.scrypt(
            passphrase.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=maxmem,
            dklen=dklen,
        )
        return hmac.compare_digest(actual, expected)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, FileNotFoundError):
        return False


def set_human_review_passphrase_interactive(store_path: str | Path) -> dict[str, Any]:
    """Interactive terminal-only passphrase setup/rotation for the human owner (rejects non-TTY stdin)."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required; agents must not set the owner passphrase")
    target = Path(store_path).resolve()
    old_pass: str | None = None
    if target.exists() or target.is_symlink():
        old_pass = getpass.getpass("检测到已有口令文件，请先输入旧口令（不回显）: ")
        if not verify_human_review_passphrase(old_pass, target):
            raise PermissionError("old passphrase verification failed; refusing to overwrite passphrase file")
    first = getpass.getpass(f"设置 Muse 人工批准口令（至少 {HUMAN_REVIEW_PASSPHRASE_MIN_LEN} 位，不回显）: ")
    second = getpass.getpass("再次输入以确认口令: ")
    if first != second:
        raise ValueError("passphrases do not match")
    saved = save_human_review_passphrase_hash(target, first, old_passphrase=old_pass)
    fingerprint = get_passphrase_file_fingerprint(saved)
    return {
        "path": str(saved),
        "fingerprint_sha256": fingerprint,
        "scrypt": {
            "n": HUMAN_REVIEW_SCRYPT_N,
            "r": HUMAN_REVIEW_SCRYPT_R,
            "p": HUMAN_REVIEW_SCRYPT_P,
            "dklen": HUMAN_REVIEW_SCRYPT_DKLEN,
            "maxmem": HUMAN_REVIEW_SCRYPT_MAXMEM,
        },
    }


def verify_human_review_binding(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    allow_test_fixture: bool = False,
    passphrase: str | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    require_hmac: bool = False,
) -> dict[str, Any]:
    """Re-verify human approval + passphrase file fingerprint + live 3-file SHA-256 + scrypt HMAC tag (fail-closed)."""
    root = Path(products_root).resolve()
    product_dir = root / initiative_id / version_id
    manifest_path = product_dir / "manifest.json"
    if not manifest_path.is_file():
        return {"valid": False, "reason": "manifest_missing", "is_test_fixture": False, "hmac_verified": False, "mismatches": ["manifest.json"]}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"valid": False, "reason": "manifest_unreadable", "is_test_fixture": False, "hmac_verified": False, "mismatches": ["manifest.json"]}

    hr = manifest.get("human_review")
    if not isinstance(hr, dict):
        return {"valid": False, "reason": "human_review_missing", "is_test_fixture": False, "hmac_verified": False, "mismatches": []}

    is_fixture = hr.get("test_fixture") is True
    reviewer = hr.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.startswith(("user:", "human:")):
        return {"valid": False, "reason": "invalid_human_reviewer", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if hr.get("decision") != "approved":
        return {"valid": False, "reason": f"human_review_not_approved:{hr.get('decision')}", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if hr.get("passphrase_verified") is not True:
        return {"valid": False, "reason": "passphrase_not_verified", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if is_fixture and not allow_test_fixture:
        return {"valid": False, "reason": "test_fixture_not_real_approval", "is_test_fixture": True, "hmac_verified": False, "mismatches": []}
    if not is_fixture and hr.get("approved") is not True:
        return {"valid": False, "reason": "human_review_not_approved", "is_test_fixture": False, "hmac_verified": False, "mismatches": []}

    hmac_algo = hr.get("hmac_algorithm")
    bound_tag = hr.get("hmac_tag")
    bound_fp = hr.get("passphrase_file_fingerprint")
    if hmac_algo != HUMAN_REVIEW_HMAC_ALGORITHM or not isinstance(bound_tag, str) or not _HEX64_RE.fullmatch(bound_tag):
        return {"valid": False, "reason": "hmac_tag_missing_or_invalid", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if not isinstance(bound_fp, str) or not _HEX64_RE.fullmatch(bound_fp):
        return {"valid": False, "reason": "passphrase_fingerprint_missing", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}

    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    try:
        live_fp = get_passphrase_file_fingerprint(store_path)
    except (OSError, ValueError, FileNotFoundError, json.JSONDecodeError):
        return {"valid": False, "reason": "passphrase_store_missing", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}

    if not hmac.compare_digest(live_fp, bound_fp):
        return {
            "valid": False,
            "reason": "passphrase_fingerprint_mismatch",
            "is_test_fixture": is_fixture,
            "hmac_verified": False,
            "mismatches": ["passphrase_file_fingerprint"],
            "live_passphrase_fingerprint": live_fp,
            "bound_passphrase_fingerprint": bound_fp,
        }

    exp_fp = (
        expected_passphrase_fingerprint.strip().lower()
        if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
        else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
    )
    if exp_fp is not None:
        if not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp):
            return {
                "valid": False,
                "reason": "expected_passphrase_fingerprint_mismatch",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["expected_passphrase_fingerprint"],
                "live_passphrase_fingerprint": live_fp,
                "bound_passphrase_fingerprint": bound_fp,
            }

    artifact_paths = {
        "video": product_dir / "video.mp4",
        "subtitles": product_dir / "subtitles.srt",
        "voiceover": product_dir / "review_package" / "voiceover.wav",
    }
    bound_keys = {
        "video": "bound_video_sha256",
        "subtitles": "bound_subtitles_sha256",
        "voiceover": "bound_voiceover_sha256",
    }
    live_hashes: dict[str, str | None] = {}
    bound_hashes: dict[str, Any] = {}
    mismatches: list[str] = []
    for name, path in artifact_paths.items():
        bound = hr.get(bound_keys[name])
        bound_hashes[name] = bound
        if not path.is_file() or path.is_symlink():
            live_hashes[name] = None
            mismatches.append(f"{name}:missing")
            continue
        live = _sha256_file(path)
        live_hashes[name] = live
        if not isinstance(bound, str) or not hmac.compare_digest(live, bound):
            mismatches.append(f"{name}:sha256_mismatch")

    if mismatches:
        return {
            "valid": False,
            "reason": "artifact_hash_mismatch",
            "is_test_fixture": is_fixture,
            "hmac_verified": False,
            "mismatches": mismatches,
            "live_hashes": live_hashes,
            "bound_hashes": bound_hashes,
            "passphrase_file_fingerprint": live_fp,
        }

    hmac_verified = False
    if require_hmac or passphrase is not None:
        if not isinstance(passphrase, str) or not passphrase:
            return {
                "valid": False,
                "reason": "passphrase_required_for_hmac_verification",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        if not verify_human_review_passphrase(passphrase, store_path, expected_fingerprint=exp_fp):
            return {
                "valid": False,
                "reason": "invalid_passphrase",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["passphrase"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        try:
            expected_tag = compute_human_review_hmac(
                passphrase,
                store_path,
                initiative_id=initiative_id,
                version_id=version_id,
                review_record=hr,
            )
        except (OSError, ValueError, PermissionError, FileNotFoundError):
            return {
                "valid": False,
                "reason": "hmac_computation_failed",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        if not hmac.compare_digest(expected_tag, bound_tag):
            return {
                "valid": False,
                "reason": "hmac_tag_mismatch",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        hmac_verified = True

    return {
        "valid": True,
        "reason": None,
        "is_test_fixture": is_fixture,
        "hmac_verified": hmac_verified,
        "mismatches": [],
        "live_hashes": live_hashes,
        "bound_hashes": bound_hashes,
        "passphrase_file_fingerprint": live_fp,
    }


def submit_human_review(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    reviewer: str,
    decision: str,
    notes: str = "",
    confirmation: str = "",
    passphrase: str | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    test_fixture: bool = False,
    checklist_checked: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Record an explicit human review decision and unlock ready_to_publish ONLY when approved by a real human.

    Fail-closed rules:
    1. Product must pass VideoProductBuilder.verify_path before and after update.
    2. Reviewer must be a human actor ('user:<name>' or 'human:<name>'); agent actors are rejected.
    3. decision='approved' requires confirmation == 'APPROVE-HUMAN-REVIEW', passed technical QA,
       passphrase file fingerprint check, and a valid human-owned passphrase verified against the local scrypt file.
    4. Approval binds live disk SHA-256 digests of video.mp4, subtitles.srt, and voiceover.wav,
       plus an HMAC-SHA256 tag derived from the passphrase via scrypt and the passphrase file fingerprint.
    5. test_fixture=True marks the record as a test fixture and NEVER unlocks real ready_to_publish.
    """
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise PermissionError("reviewer must be a non-empty human identity (user:<name> or human:<name>)")
    clean_reviewer = reviewer.strip()
    if not (clean_reviewer.startswith("user:") or clean_reviewer.startswith("human:")) or len(clean_reviewer) > 120:
        raise PermissionError("only human reviewers (user:<name> or human:<name>) may submit human review decisions")
    if decision not in HUMAN_REVIEW_DECISIONS:
        raise ValueError(f"decision must be one of {HUMAN_REVIEW_DECISIONS}")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise ValueError("notes must be a string up to 1000 characters")
    if not isinstance(test_fixture, bool):
        raise ValueError("test_fixture must be a boolean")

    root = Path(products_root).resolve()
    store_path: Path | None = None
    live_fp: str | None = None
    exp_fp: str | None = None
    if decision == "approved":
        if confirmation != HUMAN_REVIEW_CONFIRMATION_PHRASE:
            raise ValueError(f"explicit confirmation '{HUMAN_REVIEW_CONFIRMATION_PHRASE}' is required to approve")
        store_path = (
            Path(passphrase_store_path).resolve()
            if passphrase_store_path is not None
            else default_human_review_passphrase_path(root)
        )
        if not store_path.is_file() or store_path.is_symlink():
            raise PermissionError(
                "local human review passphrase is not configured; owner must set it in an interactive terminal"
            )
        live_fp = get_passphrase_file_fingerprint(store_path)
        exp_fp = (
            expected_passphrase_fingerprint.strip().lower()
            if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
            else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
        )
        if exp_fp is not None and (not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp)):
            raise PermissionError(
                "passphrase file fingerprint mismatch; possible passphrase file replacement (fail-closed)"
            )
        if not verify_human_review_passphrase(passphrase, store_path, expected_fingerprint=exp_fp):
            raise PermissionError("invalid or missing human review passphrase")

    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    product_dir = root / initiative_id / version_id
    manifest_path = product_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    quality_gate = dict(manifest.get("quality_gate") or {})
    passphrase_verified = False
    if decision == "approved":
        if quality_gate.get("status") != "passed":
            raise ValueError("cannot approve product whose technical quality_gate has not passed")
        passphrase_verified = True

    video_path = product_dir / "video.mp4"
    subtitles_path = product_dir / "subtitles.srt"
    voiceover_path = product_dir / "review_package" / "voiceover.wav"
    if decision == "approved":
        for req_name, req_path in (
            ("video.mp4", video_path),
            ("subtitles.srt", subtitles_path),
            ("review_package/voiceover.wav", voiceover_path),
        ):
            if not req_path.is_file() or req_path.is_symlink():
                raise ValueError(f"cannot bind human approval: required artifact missing ({req_name})")
    video_sha = _sha256_file(video_path) if video_path.is_file() else (manifest.get("files") or {}).get("video.mp4")
    subtitles_sha = _sha256_file(subtitles_path) if subtitles_path.is_file() else (manifest.get("files") or {}).get("subtitles.srt")
    voiceover_sha = _sha256_file(voiceover_path) if voiceover_path.is_file() else (manifest.get("audio_asset") or {}).get("sha256")
    reviewed_at = datetime.now(timezone.utc).isoformat()
    real_approved = decision == "approved" and not test_fixture
    fixture_approved = decision == "approved" and test_fixture
    checked_ids = [str(item) for item in (checklist_checked or []) if isinstance(item, str)][:20]

    quality_gate["ready_to_publish"] = real_approved
    if real_approved:
        quality_gate["publication_status"] = "ready"
        quality_gate["publication_blocking_reason"] = None
    elif fixture_approved:
        quality_gate["publication_status"] = "test_fixture_only"
        quality_gate["publication_blocking_reason"] = "test_fixture_not_real_human_review"
    else:
        quality_gate["publication_status"] = "not_ready"
        quality_gate["publication_blocking_reason"] = f"human_review_{decision}"
    manifest["quality_gate"] = quality_gate

    review_pkg_path = product_dir / "review_package" / "review-package.json"
    review_record: dict[str, Any] = {
        "status": "approved_test_fixture" if fixture_approved else decision,
        "approved": real_approved,
        "real_human_approved": real_approved,
        "test_fixture": test_fixture,
        "fixture_approved": fixture_approved,
        "passphrase_verified": passphrase_verified,
        "decision": decision,
        "reviewer": clean_reviewer,
        "reviewed_at": reviewed_at,
        "notes": notes.strip()[:300],
        "checklist_checked": checked_ids,
        "review_package_ready": review_pkg_path.is_file(),
        "bound_video_sha256": video_sha,
        "bound_subtitles_sha256": subtitles_sha,
        "bound_voiceover_sha256": voiceover_sha,
        "passphrase_file_fingerprint": live_fp,
        "hmac_algorithm": HUMAN_REVIEW_HMAC_ALGORITHM if passphrase_verified else None,
        "hmac_tag": None,
    }
    if passphrase_verified and store_path is not None and isinstance(passphrase, str):
        review_record["hmac_tag"] = compute_human_review_hmac(
            passphrase,
            store_path,
            initiative_id=initiative_id,
            version_id=version_id,
            review_record=review_record,
        )
    manifest["human_review"] = review_record
    if real_approved:
        manifest["status"] = "reviewed_ready"
    else:
        manifest["status"] = "testing"

    tmp_manifest = product_dir / ".manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    if review_pkg_path.is_file():
        pkg_doc = json.loads(review_pkg_path.read_text(encoding="utf-8"))
        pkg_doc["human_review"] = review_record
        if isinstance(pkg_doc.get("checklist"), list) and checked_ids:
            checked_set = set(checked_ids)
            for item in pkg_doc["checklist"]:
                if isinstance(item, dict) and item.get("id") in checked_set:
                    item["status"] = "checked"
        tmp_pkg = review_pkg_path.parent / ".review-package.json.tmp"
        tmp_pkg.write_text(json.dumps(pkg_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_pkg.replace(review_pkg_path)

        audit_log = review_pkg_path.parent / "review-audit.jsonl"
        with audit_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(review_record, ensure_ascii=False) + "\n")

    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    return {
        "initiative_id": initiative_id,
        "version_id": version_id,
        "human_review": review_record,
        "quality_gate": quality_gate,
        "ready_to_publish": real_approved,
        "test_fixture": test_fixture,
    }


def approve_human_review_interactive(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    reviewer: str,
    expected_passphrase_fingerprint: str | None = None,
    passphrase_store_path: str | Path | None = None,
) -> dict[str, Any]:
    """Interactive TTY-only human approval workflow: shows 3 hashes + checklist, requires confirmation phrase + passphrase."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required for human review approval")
    root = Path(products_root).resolve()
    product_dir = root / initiative_id / version_id
    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    live_fp = get_passphrase_file_fingerprint(store_path)
    exp_fp = (
        expected_passphrase_fingerprint.strip().lower()
        if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
        else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
    )
    if exp_fp is not None and (not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp)):
        raise PermissionError("passphrase file fingerprint mismatch; aborting interactive approval (fail-closed)")

    video_sha = _sha256_file(product_dir / "video.mp4")
    srt_sha = _sha256_file(product_dir / "subtitles.srt")
    wav_sha = _sha256_file(product_dir / "review_package" / "voiceover.wav")

    print("=== Muse 人工复核批准（仅限真实人类交互终端）===")
    print(f"产物 ID: {initiative_id}/{version_id}")
    print(f"复核人: {reviewer}")
    print(f"口令文件指纹 (SHA-256): {live_fp}")
    print("三项核心工件实时 SHA-256:")
    print(f"  1. video.mp4                 : {video_sha}")
    print(f"  2. subtitles.srt             : {srt_sha}")
    print(f"  3. review_package/voiceover.wav: {wav_sha}")
    print("人工复核检查清单:")
    for idx, item in enumerate(HUMAN_REVIEW_CHECKLIST_ITEMS, start=1):
        print(f"  [{idx}] {item['id']} — {item['label']}")

    typed_confirm = input(f"如已亲自试看并确认通过全部检查项，请键入确认短语 '{HUMAN_REVIEW_CONFIRMATION_PHRASE}': ").strip()
    if typed_confirm != HUMAN_REVIEW_CONFIRMATION_PHRASE:
        raise ValueError(f"confirmation phrase mismatch; expected '{HUMAN_REVIEW_CONFIRMATION_PHRASE}'")
    notes = input("复核备注（可选，直接回车跳过）: ").strip()
    passphrase = getpass.getpass("请输入您的人工批准口令（不回显）: ")
    return submit_human_review(
        root,
        initiative_id,
        version_id,
        reviewer=reviewer,
        decision="approved",
        notes=notes,
        confirmation=typed_confirm,
        passphrase=passphrase,
        passphrase_store_path=store_path,
        expected_passphrase_fingerprint=exp_fp or live_fp,
        test_fixture=False,
        checklist_checked=[item["id"] for item in HUMAN_REVIEW_CHECKLIST_ITEMS],
    )


def verify_publish_authorization_interactive(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    expected_passphrase_fingerprint: str | None = None,
    passphrase_store_path: str | Path | None = None,
) -> dict[str, Any]:
    """Interactive TTY-only publish authorization re-verification: re-prompts passphrase and verifies HMAC + fingerprint."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required for publish authorization re-verification")
    root = Path(products_root).resolve()
    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    live_fp = get_passphrase_file_fingerprint(store_path)
    print("=== Muse 发布授权口令与 HMAC 复验（仅限真实人类交互终端）===")
    print(f"产物 ID: {initiative_id}/{version_id}")
    print(f"当前口令文件指纹 (SHA-256): {live_fp}")
    passphrase = getpass.getpass("请再次输入您的人工批准口令以复验 HMAC 标签（不回显）: ")
    return verify_human_review_binding(
        root,
        initiative_id,
        version_id,
        allow_test_fixture=False,
        passphrase=passphrase,
        passphrase_store_path=store_path,
        expected_passphrase_fingerprint=expected_passphrase_fingerprint,
        require_hmac=True,
    )


def _measure_wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    if rate <= 0 or frames <= 0:
        raise ValueError(f"invalid wav duration for {wav_path}")
    return round(frames / float(rate), 6)


def _run_ffmpeg(cmd: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        **no_console_window_kwargs(),
    )


def _result(artifact_obj: Any, *, role: str, checks: list[str], files: list[Path]) -> dict[str, Any]:
    artifact = json.dumps(artifact_obj, ensure_ascii=False, sort_keys=True, default=str)
    return {
        "artifact": artifact,
        "builder_id": f"worker:{role}",
        "evidence": "; ".join(f"{c}: PASS" for c in checks),
        "files": [str(f) for f in files],
        "output": artifact_obj,
        "usage": {"provider": "local_deterministic", "model": "canto-tts-nano+ffmpeg", "token_source": "not_reported"},
    }


def _resolve_cantonese_tts_paths(
    workspace: Path,
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
) -> tuple[Path, Path]:
    """Resolve local Cantonese TTS runtime paths with explicit -> env -> workspace -> repo-root fallback."""
    ws = Path(workspace).resolve()
    repo_root = Path(__file__).resolve().parents[2]

    if tts_packages_dir is not None:
        pkg_dir = Path(tts_packages_dir).resolve()
    else:
        env_pkg = os.environ.get("MUSE_CANTO_TTS_PACKAGES_DIR", "").strip()
        if env_pkg:
            pkg_dir = Path(env_pkg).expanduser().resolve()
        elif (ws / ".muse-canto-tts-py314").is_dir():
            pkg_dir = ws / ".muse-canto-tts-py314"
        elif (repo_root / ".muse-canto-tts-py314").is_dir():
            pkg_dir = repo_root / ".muse-canto-tts-py314"
        else:
            pkg_dir = ws / ".muse-canto-tts-py314"

    if tts_model_dir is not None:
        mdl_dir = Path(tts_model_dir).resolve()
    else:
        env_mdl = os.environ.get("MUSE_CANTO_TTS_MODEL_DIR", "").strip()
        if env_mdl:
            mdl_dir = Path(env_mdl).expanduser().resolve()
        elif (ws / "data" / "models" / "canto-tts-nano").is_dir():
            mdl_dir = ws / "data" / "models" / "canto-tts-nano"
        elif (repo_root / "data" / "models" / "canto-tts-nano").is_dir():
            mdl_dir = repo_root / "data" / "models" / "canto-tts-nano"
        else:
            mdl_dir = ws / "data" / "models" / "canto-tts-nano"

    return pkg_dir, mdl_dir


def _resolve_mandarin_piper_paths(
    workspace: Path,
    piper_executable: str | Path | None = None,
    piper_model: str | Path | None = None,
) -> tuple[Path | None, Path | None]:
    """Resolve local Mandarin Piper CLI executable and Chinese .onnx voice model."""
    ws = Path(workspace).resolve()
    repo_root = Path(__file__).resolve().parents[2]
    inv = discover_media_tools()
    tools_by_id = {t.tool_id: t for t in inv.tools}

    exe_path: Path | None = None
    if piper_executable is not None:
        cand = Path(piper_executable).expanduser().resolve()
        if cand.is_file():
            exe_path = cand
    else:
        env_exe = os.environ.get("MUSE_PIPER_EXECUTABLE", "").strip()
        if env_exe:
            cand = Path(env_exe).expanduser().resolve()
            if cand.is_file():
                exe_path = cand
        if exe_path is None and "piper_tts" in tools_by_id:
            cand = Path(tools_by_id["piper_tts"].executable).expanduser()
            if cand.is_file():
                exe_path = cand.resolve()

    model_path: Path | None = None
    model_candidates: list[Path] = []
    if piper_model is not None:
        model_candidates.append(Path(piper_model).expanduser())
    env_mdl = os.environ.get("MUSE_PIPER_MODEL", "").strip()
    if env_mdl:
        model_candidates.append(Path(env_mdl).expanduser())
    search_dirs: list[Path] = [
        ws / "data" / "models" / "piper",
        repo_root / "data" / "models" / "piper",
    ]
    if exe_path is not None and len(exe_path.parents) >= 3:
        search_dirs.append(exe_path.parents[2] / "models")
    for sdir in search_dirs:
        if sdir.is_dir():
            preferred = sdir / "zh_CN-huayan-medium.onnx"
            if preferred.is_file():
                model_candidates.append(preferred)
            for onnx in sorted(sdir.glob("zh_CN*.onnx")):
                if onnx not in model_candidates:
                    model_candidates.append(onnx)
            for onnx in sorted(sdir.glob("*.onnx")):
                if onnx not in model_candidates:
                    model_candidates.append(onnx)

    for cand in model_candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved.is_file() and Path(f"{resolved}.json").is_file():
            model_path = resolved
            break

    return exe_path, model_path


def _synthesize_mandarin_segments_with_piper(
    segment_payload: Sequence[dict[str, Any]],
    output_wav: Path,
    *,
    executable: Path,
    model_path: Path,
) -> dict[str, Any]:
    """Synthesize ordered Mandarin narration segments with local Piper CLI and stitch into one WAV."""
    from muse.piper_tts import synthesize_with_cli

    output_wav = Path(output_wav).resolve()
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm_chunks: list[bytes] = []
    timed_segments: list[dict[str, Any]] = []
    sample_rate: int | None = None
    channels = 1
    sample_width = 2
    cursor = 0.0

    with tempfile.TemporaryDirectory(prefix="muse_piper_segs_") as seg_tmp:
        tmp_dir = Path(seg_tmp)
        for idx, item in enumerate(segment_payload, start=1):
            text = str(item.get("text") or "").strip()
            pause_ms = max(0, int(item.get("pause_after_ms", 240)))
            if not text:
                continue
            seg_wav = tmp_dir / f"seg_{idx:03d}.wav"
            synthesize_with_cli(
                text,
                model_path,
                seg_wav,
                executable=executable,
            )
            with wave.open(str(seg_wav), "rb") as wf:
                sr = wf.getframerate()
                ch = wf.getnchannels()
                sw = wf.getsampwidth()
                raw = wf.readframes(wf.getnframes())
            if sample_rate is None:
                sample_rate, channels, sample_width = sr, ch, sw
            elif sr != sample_rate or ch != channels or sw != sample_width:
                raise RuntimeError(f"Piper segment {idx} format mismatch: {sr}Hz/{ch}ch/{sw}B vs {sample_rate}Hz")
            speech_dur = len(raw) / float(sample_rate * channels * sample_width)
            pause_frames = int(round(sample_rate * (pause_ms / 1000.0)))
            silence = b"\x00" * (pause_frames * channels * sample_width)
            pcm_chunks.append(raw)
            if silence:
                pcm_chunks.append(silence)
            seg_dur = speech_dur + (pause_frames / float(sample_rate))
            timed_segments.append({
                "start_seconds": round(cursor, 3),
                "end_seconds": round(cursor + seg_dur, 3),
                "duration_seconds": round(seg_dur, 3),
            })
            cursor += seg_dur

    if not pcm_chunks or sample_rate is None:
        raise RuntimeError("Piper Mandarin synthesis produced no audio segments")

    with wave.open(str(output_wav), "wb") as out_wf:
        out_wf.setnchannels(channels)
        out_wf.setsampwidth(sample_width)
        out_wf.setframerate(sample_rate)
        for chunk in pcm_chunks:
            out_wf.writeframes(chunk)

    return {
        "engine": "piper_mandarin_cli",
        "model": str(model_path),
        "executable": str(executable),
        "sample_rate": sample_rate,
        "segments": timed_segments,
    }


def diagnose_video_environment(
    workspace: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run a read-only readiness check for the local Muse one-click video pipeline."""
    ws = Path(workspace).resolve()
    inv = discover_media_tools()
    tools_by_id = {t.tool_id: t for t in inv.tools}
    ffmpeg_tool = tools_by_id.get("ffmpeg")
    ffprobe_tool = tools_by_id.get("ffprobe")
    pkg_dir, mdl_dir = _resolve_cantonese_tts_paths(ws, tts_packages_dir, tts_model_dir)
    try:
        tts_preflight = preflight_cantonese_tts_runtime(pkg_dir, mdl_dir)
    except Exception as exc:
        tts_preflight = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    piper_exe, piper_model = _resolve_mandarin_piper_paths(ws)
    mandarin_ready = piper_exe is not None and piper_model is not None
    comfy = probe_comfyui_shot_source(comfyui_endpoint, timeout_seconds=2.0)

    ffmpeg_ready = ffmpeg_tool is not None and ffprobe_tool is not None
    tts_ready = tts_preflight.get("status") == "ready"
    comfy_ready = bool(comfy.get("online")) and bool(comfy.get("ready_for_diffusion"))
    core_ready = ffmpeg_ready and (tts_ready or mandarin_ready)
    hints: list[str] = []
    if not ffmpeg_ready:
        hints.append("Install FFmpeg/FFprobe and ensure they are on PATH or configured in muse.media.")
    if not tts_ready:
        hints.append(
            f"Cantonese TTS runtime not ready (packages={pkg_dir}, model={mdl_dir}); "
            "set MUSE_CANTO_TTS_PACKAGES_DIR / MUSE_CANTO_TTS_MODEL_DIR or install canto-tts-nano."
        )
    if not mandarin_ready:
        hints.append(
            "Mandarin Piper TTS not ready; place zh_CN-huayan-medium.onnx (+ .onnx.json) in Piper models dir "
            "or set MUSE_PIPER_EXECUTABLE / MUSE_PIPER_MODEL."
        )
    if not comfy_ready:
        hints.append(
            str(comfy.get("actionable_hint") or f"Start local ComfyUI on {comfyui_endpoint} for Wan 2.1 AI shots; shot_source='auto' will fall back to PIL.")
        )
    return {
        "core_ready": core_ready,
        "ai_video_ready": comfy_ready,
        "ffmpeg": {
            "ready": ffmpeg_ready,
            "ffmpeg": ffmpeg_tool.executable if ffmpeg_tool else None,
            "ffprobe": ffprobe_tool.executable if ffprobe_tool else None,
            "version": inv.ffmpeg_version,
            "hardware_encoders": list(inv.hardware_encoders),
        },
        "cantonese_tts": {
            "ready": tts_ready,
            "packages_dir": str(pkg_dir),
            "model_dir": str(mdl_dir),
            "preflight": tts_preflight,
        },
        "mandarin_piper_tts": {
            "ready": mandarin_ready,
            "executable": str(piper_exe) if piper_exe else None,
            "model": str(piper_model) if piper_model else None,
        },
        "comfyui": comfy,
        "hints": hints,
    }


DEFAULT_COMFYUI_ROCM_SAFE_FLAGS: tuple[str, ...] = (
    "--windows-standalone-build",
    "--listen",
    "127.0.0.1",
    "--port",
    "8188",
    "--cpu-vae",
    "--disable-async-offload",
    "--disable-pinned-memory",
)


def resolve_comfyui_portable_launch_spec(
    comfyui_root: str | Path | None = None,
    *,
    port: int = 8188,
    cpu_vae: bool = False,
) -> dict[str, Any]:
    """Locate local ComfyUI portable installation and build safe Windows/ROCm launch arguments."""
    candidates: list[Path] = []
    if comfyui_root is not None:
        candidates.append(Path(comfyui_root).expanduser())
    env_root = os.environ.get("MUSE_COMFYUI_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root).expanduser())
    candidates.extend([
        Path(r"D:\AI\ComfyUI-Rinsei\portable\ComfyUI_windows_portable"),
        Path(r"D:\ComfyUI\ComfyUI_windows_portable"),
        Path(r"C:\ComfyUI\ComfyUI_windows_portable"),
    ])
    for root in candidates:
        py_exe = root / "python_embeded" / "python.exe"
        main_py = root / "ComfyUI" / "main.py"
        if py_exe.is_file() and main_py.is_file():
            args = [
                str(py_exe),
                "-s",
                str(main_py),
                "--windows-standalone-build",
                "--listen",
                "127.0.0.1",
                "--port",
                str(int(port)),
                "--disable-async-offload",
                "--disable-pinned-memory",
            ]
            if cpu_vae:
                args.append("--cpu-vae")
            return {
                "found": True,
                "root": str(root),
                "python_executable": str(py_exe),
                "main_py": str(main_py),
                "command": args,
                "endpoint": f"http://127.0.0.1:{int(port)}",
            }
    return {
        "found": False,
        "searched": [str(c) for c in candidates],
        "endpoint": f"http://127.0.0.1:{int(port)}",
    }


def start_local_comfyui(
    comfyui_root: str | Path | None = None,
    *,
    port: int = 8188,
    wait_seconds: float = 90.0,
    cpu_vae: bool = False,
) -> dict[str, Any]:
    """Start local ComfyUI portable in detached mode with ROCm-safe flags if not already online."""
    import time

    endpoint = f"http://127.0.0.1:{int(port)}"
    probe = probe_comfyui_shot_source(endpoint, timeout_seconds=2.0)
    if probe.get("online"):
        return {"ok": True, "already_running": True, "endpoint": endpoint, "probe": probe}

    spec = resolve_comfyui_portable_launch_spec(comfyui_root, port=port, cpu_vae=cpu_vae)
    if not spec.get("found"):
        return {"ok": False, "error": "comfyui_portable_not_found", **spec}

    log_dir = Path(tempfile.gettempdir())
    out_log = log_dir / f"muse_comfyui_{int(port)}_stdout.log"
    err_log = log_dir / f"muse_comfyui_{int(port)}_stderr.log"
    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    with out_log.open("wb") as out_fh, err_log.open("wb") as err_fh:
        proc = subprocess.Popen(
            spec["command"],
            cwd=spec["root"],
            stdout=out_fh,
            stderr=err_fh,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
        )

    deadline = time.monotonic() + max(5.0, float(wait_seconds))
    while time.monotonic() < deadline:
        time.sleep(2.0)
        probe = probe_comfyui_shot_source(endpoint, timeout_seconds=2.0)
        if probe.get("online"):
            return {
                "ok": True,
                "already_running": False,
                "pid": proc.pid,
                "endpoint": endpoint,
                "stdout_log": str(out_log),
                "stderr_log": str(err_log),
                "probe": probe,
            }
    return {
        "ok": False,
        "error": "comfyui_startup_timeout",
        "pid": proc.pid,
        "endpoint": endpoint,
        "stdout_log": str(out_log),
        "stderr_log": str(err_log),
    }


def build_one_click_video_handlers(
    workspace: Path,
    *,
    products_dir: Path | None = None,
    tts_packages_dir: Path | None = None,
    tts_model_dir: Path | None = None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None = None,
    wan21_duration_seconds: float = 1.5,
    wan21_steps: int = 10,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    """Build MuseCommander step handlers for the One-Click Video pipeline."""
    if shot_source not in SHOT_SOURCES:
        raise ValueError(f"unsupported shot_source: {shot_source!r} (expected one of {SHOT_SOURCES})")
    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    out_products = Path(products_dir).resolve() if products_dir is not None else (data_dir / "products")
    pkg_dir, mdl_dir = _resolve_cantonese_tts_paths(ws, tts_packages_dir, tts_model_dir)
    synth_fn = narration_synthesizer or synthesize_cantonese_segment_payload_with_runtime

    def run_dir(ctx: dict[str, Any]) -> Path:
        return data_dir / "one_click_video" / str(ctx["payload"]["plan_id"])

    def plan_script(ctx: dict[str, Any]) -> dict[str, Any]:
        raw_payload = ctx["payload"]
        nested = (
            raw_payload.get("step_payload")
            if isinstance(raw_payload.get("step_payload"), dict)
            else (raw_payload.get("payload") if isinstance(raw_payload.get("payload"), dict) else {})
        )
        payload = {**raw_payload, **nested}
        topic = str(payload.get("topic") or payload.get("goal") or "").strip()
        template_id = str(payload.get("template_id") or "").strip().lower() or None
        platform = str(payload.get("platform", "douyin")).strip().lower()
        language = str(payload.get("language", "zh-HK")).strip()
        template_spec = None
        if template_id:
            from muse.video_production_templates import get_video_production_template
            template_spec = get_video_production_template(template_id)
            if not payload.get("platform"):
                platform = str(template_spec.get("platform_default") or platform)
        profile = dict(PLATFORM_PROFILES.get(platform, PLATFORM_PROFILES["douyin"]))
        if template_spec is not None:
            profile["width"] = int(template_spec["width"])
            profile["height"] = int(template_spec["height"])
            profile["fps"] = int(template_spec["fps"])
            profile["aspect_ratio"] = str(template_spec["aspect_ratio"])
        scenes = payload.get("scenes") or build_default_scenes(
            topic, platform=platform, language=language, template_id=template_id
        )

        storyboard_raw = {
            "schema_version": 1,
            "title": topic[:160],
            "aspect_ratio": profile["aspect_ratio"],
            "fps": profile["fps"],
            "style": f"Muse editorial {profile['label']} ({language})",
            "negative_prompt": "blurry, corrupted frames, clipped audio, watermark",
            "scenes": [
                {
                    "id": sc["id"],
                    "prompt": sc["visual_prompt"],
                    "duration_seconds": 5.0,
                    "camera": "subtle slow zoom-in",
                    "depends_on": [],
                }
                for sc in scenes
            ],
        }
        validated = validate_storyboard(storyboard_raw)
        state = {
            "topic": topic,
            "template_id": template_id,
            "template_spec": template_spec,
            "platform": platform,
            "profile": profile,
            "language": language,
            "scenes": scenes,
            "storyboard": validated,
        }
        path = _write_state(run_dir(ctx), "plan_script", state)
        return _result(state, role="researcher", checks=["storyboard_validated", "script_segmented"], files=[path])

    def synthesize_narration(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        scenes = plan_state["scenes"]
        audio_dir = run_dir(ctx) / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        narration_wav = audio_dir / "narration.wav"
        segment_payload = [
            {"text": str(sc["narration"]).strip(), "pause_after_ms": 240}
            for sc in scenes
        ]
        texts = [item["text"] for item in segment_payload]
        lang_key = str(plan_state.get("language") or "zh-HK").strip().lower()
        use_mandarin_piper = narration_synthesizer is None and lang_key.startswith(("zh-cn", "zh_cn", "cmn", "mandarin"))

        if use_mandarin_piper:
            piper_exe, piper_model = _resolve_mandarin_piper_paths(ws)
            if piper_exe is None or piper_model is None:
                raise RuntimeError(
                    f"local Mandarin Piper TTS is not ready (executable={piper_exe}, model={piper_model})"
                )
            synth_result = _synthesize_mandarin_segments_with_piper(
                segment_payload,
                narration_wav,
                executable=piper_exe,
                model_path=piper_model,
            )
        else:
            if narration_synthesizer is None:
                preflight = preflight_cantonese_tts_runtime(pkg_dir, mdl_dir)
                if preflight.get("status") != "ready":
                    raise RuntimeError(f"local Cantonese TTS runtime is not ready: {preflight}")

            synth_result = synth_fn(
                segment_payload,
                narration_wav,
                model_dir=mdl_dir,
                packages_dir=pkg_dir,
                quality="duration_filter",
            )
        if not narration_wav.is_file() or narration_wav.stat().st_size < 44:
            raise RuntimeError("narration WAV was not generated")

        total_duration = _measure_wav_duration(narration_wav)
        raw_segments = synth_result.get("segments") if isinstance(synth_result, dict) else None
        timed_segments: list[dict[str, Any]] = []
        cursor = 0.0
        if isinstance(raw_segments, list) and len(raw_segments) == len(scenes):
            for idx, (sc, seg) in enumerate(zip(scenes, raw_segments)):
                dur = float(seg.get("duration_seconds") or (total_duration / len(scenes)))
                start_s = float(seg.get("start_seconds", cursor))
                end_s = float(seg.get("end_seconds", start_s + dur))
                if end_s <= start_s:
                    end_s = start_s + max(1.0, dur)
                timed_segments.append({
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": sc["narration"],
                    "start_seconds": round(start_s, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(end_s - start_s, 3),
                })
                cursor = end_s
        else:
            # Proportional fallback based on actual character count and measured total WAV duration
            char_counts = [max(1, len(t)) for t in texts]
            total_chars = sum(char_counts)
            for sc, count in zip(scenes, char_counts):
                dur = total_duration * (count / total_chars)
                end_s = min(total_duration, cursor + dur)
                timed_segments.append({
                    "scene_id": sc["id"],
                    "title": sc["title"],
                    "text": sc["narration"],
                    "start_seconds": round(cursor, 3),
                    "end_seconds": round(end_s, 3),
                    "duration_seconds": round(max(0.5, end_s - cursor), 3),
                })
                cursor = end_s

        timed_segments, cantonese_prosody_meta = enrich_cantonese_narration_segments(
            scenes,
            timed_segments,
        )
        profile_fps = int((plan_state.get("profile") or {}).get("fps", 24))
        rust_timing = compute_storyboard_timing_with_rust(timed_segments, fps=profile_fps)
        shots_by_id = {str(s["scene_id"]): s for s in rust_timing.get("shots", [])}
        for seg in timed_segments:
            shot = shots_by_id.get(str(seg["scene_id"]))
            if shot:
                seg["frame_count"] = int(shot["frame_count"])
                seg["start_ms"] = int(shot["start_ms"])
                seg["end_ms"] = int(shot["end_ms"])

        srt_text, rust_srt_meta = build_srt_with_rust(timed_segments)
        srt_path = run_dir(ctx) / "subtitles.srt"
        srt_path.write_text(srt_text, encoding="utf-8")

        audio_sha = _sha256_file(narration_wav)
        state = {
            "narration_wav": str(narration_wav),
            "subtitles_srt": str(srt_path),
            "total_duration_seconds": round(total_duration, 3),
            "total_frames": int(rust_timing.get("total_frames", 0)),
            "segments": timed_segments,
            "rust_skill_provenance": {
                "storyboard_timing": {
                    "backend": rust_timing["backend"],
                    "skill_id": rust_timing["skill_id"],
                    "skill_version": rust_timing.get("skill_version", ""),
                    "total_frames": rust_timing.get("total_frames", 0),
                },
                "subtitle_timeline": rust_srt_meta,
            },
            "cantonese_prosody_provenance": cantonese_prosody_meta,
            "synthesis": {
                "engine": str(synth_result.get("engine", "canto-tts-onnx-segmented")),
                "model_repo": str(synth_result.get("model_repo", MODEL_REPO)),
                "model_revision": str(synth_result.get("model_revision", MODEL_REVISION)),
                "license": str(synth_result.get("license", MODEL_LICENSE)),
                "language": plan_state["language"],
                "non_commercial": False,
                "audio_sha256": audio_sha,
            },
        }
        path = _write_state(run_dir(ctx), "synthesize_narration", state)
        return _result(state, role="media", checks=["local_tts_synthesized", "wav_verified", "srt_time_aligned"], files=[path, narration_wav, srt_path])

    def compose_video(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        narration_state = _read_state(run_dir(ctx), "synthesize_narration")
        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        profile = plan_state["profile"]
        width, height, fps = int(profile["width"]), int(profile["height"]), int(profile["fps"])
        scenes = plan_state["scenes"]
        segments = narration_state["segments"]
        narration_wav = Path(narration_state["narration_wav"])
        total_duration = float(narration_state["total_duration_seconds"])

        render_dir = run_dir(ctx) / "render"
        render_dir.mkdir(parents=True, exist_ok=True)
        scene_clips: list[Path] = []
        scene_sources: list[dict[str, Any]] = []
        negative_prompt = str(plan_state["storyboard"].get("negative_prompt", "blurry, corrupted frames"))

        aspect_ratio = str(profile.get("aspect_ratio") or ("16:9" if width >= height else "9:16"))
        if aspect_ratio not in {"16:9", "9:16", "1:1"}:
            aspect_ratio = "16:9" if width >= height else "9:16"

        for idx, (sc, seg) in enumerate(zip(scenes, segments), start=1):
            plate_png = render_dir / f"plate_{idx:02d}.png"
            raw_wan_mp4 = render_dir / f"wan21_raw_{idx:02d}.mp4"
            scene_req = str(sc.get("shot_source") or shot_source).strip().lower()
            if scene_req not in SHOT_SOURCES:
                scene_req = shot_source
            used_source = "pil"
            fallback_reason: str | None = None
            wan_meta: dict[str, Any] = {}
            dur = max(1.0, float(seg["duration_seconds"]))
            frames = max(fps, int(math.ceil(dur * fps)))
            clip_mp4 = render_dir / f"scene_{idx:02d}.mp4"

            if scene_req == "wan21":
                try:
                    wan_dur = max(1.0, min(5.0, float(sc.get("wan21_duration_seconds") or wan21_duration_seconds)))
                    wan_st = max(8, min(30, int(sc.get("wan21_steps") or wan21_steps)))
                    wan_seed = abs(hash(f"{plan_state['topic']}:{sc['id']}:{idx}")) % (2**31 - 1)
                    if wan21_video_renderer is not None:
                        res = wan21_video_renderer(
                            output_mp4=raw_wan_mp4,
                            prompt=str(sc.get("visual_prompt") or sc["title"]),
                            negative_prompt=negative_prompt,
                            aspect_ratio=aspect_ratio,
                            duration_seconds=wan_dur,
                            steps=wan_st,
                            seed=wan_seed,
                            endpoint=comfyui_endpoint,
                        )
                        if isinstance(res, dict):
                            wan_meta = dict(res)
                            produced_mp4 = Path(str(res.get("output_path") or raw_wan_mp4))
                        else:
                            produced_mp4 = Path(res)
                    else:
                        from muse.wan_video import generate_wan21_t2v

                        gen = generate_wan21_t2v(
                            str(sc.get("visual_prompt") or sc["title"]),
                            raw_wan_mp4,
                            negative_prompt=negative_prompt,
                            aspect_ratio=aspect_ratio,
                            duration_seconds=wan_dur,
                            steps=wan_st,
                            seed=wan_seed,
                            timeout_seconds=480,
                            max_attempts=1,
                            endpoint=comfyui_endpoint,
                            clip_device="default",
                            resource_db=data_dir / "gpu-resources.sqlite3",
                            workspace=ws,
                            auto_unload_lmstudio=True,
                        )
                        wan_meta = dict(gen)
                        produced_mp4 = raw_wan_mp4
                    if not produced_mp4.is_file() or produced_mp4.stat().st_size == 0:
                        raise RuntimeError("wan21_video_renderer did not produce a valid MP4 file")
                    raw_wan_mp4 = produced_mp4
                    used_source = "wan21"
                except Exception as exc:
                    used_source = "pil_fallback"
                    fallback_reason = f"{type(exc).__name__}: {exc}"
            elif scene_req in {"comfyui", "auto"}:
                try:
                    _render_scene_via_comfyui(
                        plate_png,
                        prompt=str(sc.get("visual_prompt") or sc["title"]),
                        negative_prompt=negative_prompt,
                        width=width,
                        height=height,
                        endpoint=comfyui_endpoint,
                        comfyui_shot_renderer=comfyui_shot_renderer,
                    )
                    used_source = "comfyui"
                except Exception as exc:
                    used_source = "pil_fallback"
                    fallback_reason = f"{type(exc).__name__}: {exc}"

            if used_source == "wan21":
                vf = (
                    f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
                    f"crop={width}:{height},fps={fps},format=yuv420p"
                )
                cmd = [
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-stream_loop", "-1", "-i", str(raw_wan_mp4),
                    "-t", f"{dur:.3f}",
                    "-vf", vf,
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(clip_mp4),
                ]
            else:
                if used_source != "comfyui":
                    _render_scene_plate(
                        plate_png,
                        width=width,
                        height=height,
                        scene_index=idx,
                        total_scenes=len(scenes),
                        topic=plan_state["topic"],
                        scene_title=sc["title"],
                        narration=sc["narration"],
                        accent_hex=sc.get("accent_hex", "#D4A359"),
                    )
                # Subtle Ken Burns zoompan prevents static-frame freeze warnings and adds clean motion
                vf = (
                    f"scale={width}:{height}:flags=lanczos,"
                    f"zoompan=z='1.0+0.0005*on':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps},"
                    f"format=yuv420p"
                )
                cmd = [
                    ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-i", str(plate_png),
                    "-vf", vf,
                    "-t", f"{dur:.3f}",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(clip_mp4),
                ]
            src_record: dict[str, Any] = {
                "scene_id": sc["id"],
                "requested_source": scene_req,
                "actual_source": used_source,
                "fallback_reason": fallback_reason,
            }
            if used_source == "wan21":
                src_record["wan21_num_frames"] = wan_meta.get("frames")
                src_record["prompt_id"] = wan_meta.get("prompt_id")
                src_record["raw_mp4_sha256"] = _sha256_file(raw_wan_mp4)
            scene_sources.append(src_record)
            proc = _run_ffmpeg(cmd, timeout=300)
            if proc.returncode != 0 or not clip_mp4.is_file() or clip_mp4.stat().st_size == 0:
                raise RuntimeError(f"scene {idx} render failed: {proc.stderr[-800:]}")
            scene_clips.append(clip_mp4)

        concat_txt = render_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{c.resolve().as_posix()}'" for c in scene_clips) + "\n",
            encoding="utf-8",
        )
        video_only = render_dir / "video_only.mp4"
        concat_proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-movflags", "+faststart", str(video_only),
        ])
        if concat_proc.returncode != 0 or not video_only.is_file():
            raise RuntimeError(f"scene concat failed: {concat_proc.stderr[-800:]}")

        # Synthesize gentle original ambient harmonic bed with subtitle-timed ducking + sidechain clarity under speech, and EBU R128 loudness normalize
        mixed_audio = render_dir / "mixed_audio.m4a"
        bgm_duration = max(total_duration + 0.5, 2.0)
        srt_file = Path(narration_state.get("subtitles_srt", ""))
        bgm_ducking_mode = "constant_bed"
        bgm_vol_expr = "0.055"
        try:
            from muse.video_audio_mix import build_bgm_envelope_expression, parse_srt_speech_windows
            speech_windows: list[tuple[float, float]] = []
            if srt_file.is_file():
                speech_windows = parse_srt_speech_windows(srt_file.read_text(encoding="utf-8"), bgm_duration)
            if not speech_windows:
                raw_wins = [
                    (max(0.0, float(seg["start_seconds"])), min(bgm_duration, float(seg["end_seconds"])))
                    for seg in segments
                    if float(seg.get("end_seconds", 0.0)) > float(seg.get("start_seconds", 0.0))
                ]
                speech_windows = raw_wins
            if speech_windows:
                bgm_vol_expr = build_bgm_envelope_expression(
                    speech_windows,
                    bgm_duration,
                    base_gain=0.075,
                    duck_gain=0.028,
                    attack_ms=80,
                    release_ms=420,
                    fade_out_seconds=min(0.8, bgm_duration * 0.25),
                )
                bgm_ducking_mode = "subtitle_envelope+amix_loudnorm"
        except Exception:
            bgm_vol_expr = "0.045"
            bgm_ducking_mode = "constant_bed_fallback"

        audio_filter = (
            "[0:a]aresample=48000,highpass=f=75,afftdn=nf=-25,loudnorm=I=-16:TP=-2.0:LRA=11[vox];"
            f"[1:a]aresample=48000,volume='{bgm_vol_expr}':eval=frame,afade=t=in:st=0:d=0.5[bgm];"
            "[vox][bgm]amix=inputs=2:duration=first:dropout_transition=1:normalize=0,"
            "loudnorm=I=-16:TP=-1.5:LRA=11[out]"
        )
        audio_proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(narration_wav),
            "-f", "lavfi", "-i", f"aevalsrc=0.35*sin(2*PI*220*t)+0.25*sin(2*PI*277.18*t)+0.2*sin(2*PI*329.63*t):s=48000:d={bgm_duration:.2f}",
            "-filter_complex", audio_filter,
            "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(mixed_audio),
        ])
        if audio_proc.returncode != 0 or not mixed_audio.is_file():
            raise RuntimeError(f"audio mix/loudnorm failed: {audio_proc.stderr[-800:]}")

        final_mp4 = run_dir(ctx) / "final.mp4"
        mux_proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(video_only),
            "-i", str(mixed_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy",
            "-shortest", "-movflags", "+faststart",
            str(final_mp4),
        ])
        if mux_proc.returncode != 0 or not final_mp4.is_file() or final_mp4.stat().st_size == 0:
            raise RuntimeError(f"final MP4 mux failed: {mux_proc.stderr[-800:]}")

        from muse.video_production_templates import (
            classify_shot_provenance,
            evaluate_shot_consistency,
            summarize_video_provenance,
        )
        shot_provenance_records: list[dict[str, Any]] = []
        consistency_inputs: list[dict[str, Any]] = []
        for idx, (sc, src_info) in enumerate(zip(scenes, scene_sources), start=1):
            plate_p = render_dir / f"plate_{idx:02d}.png"
            clip_p = render_dir / f"scene_{idx:02d}.mp4"
            prov = classify_shot_provenance(
                scene_id=sc["id"],
                actual_source=str(src_info.get("actual_source") or "unknown"),
                requested_source=str(src_info.get("requested_source") or shot_source),
                prompt=str(sc.get("visual_prompt") or sc.get("title") or ""),
                source_asset_path=plate_p if plate_p.is_file() else None,
                shot_clip_path=clip_p if clip_p.is_file() else None,
                task_id=str(ctx.get("task_id") or "") or None,
                video_version=0,
                audio_version=0,
                qa_gate_status="pending",
                fallback_reason=src_info.get("fallback_reason"),
            )
            src_info["provenance_category"] = prov["provenance_category"]
            src_info["generator_name"] = prov["generator_name"]
            shot_provenance_records.append(prov)
            consistency_inputs.append({
                "scene_id": sc["id"],
                "image_path": str(plate_p) if plate_p.is_file() else None,
                "prompt": str(sc.get("visual_prompt") or sc.get("title") or ""),
                "consistency_anchors": sc.get("consistency_anchors") or {},
            })
        provenance_summary = summarize_video_provenance(shot_provenance_records)
        shot_consistency = evaluate_shot_consistency(consistency_inputs)

        state = {
            "final_mp4": str(final_mp4),
            "final_mp4_bytes": final_mp4.stat().st_size,
            "final_mp4_sha256": _sha256_file(final_mp4),
            "scene_count": len(scene_clips),
            "width": width,
            "height": height,
            "fps": fps,
            "shot_source_requested": shot_source,
            "scene_sources": scene_sources,
            "provenance_summary": provenance_summary,
            "shot_consistency": shot_consistency,
            "audio_mix_mode": bgm_ducking_mode,
        }
        path = _write_state(run_dir(ctx), "compose_video", state)
        return _result(state, role="media", checks=["scenes_rendered", "audio_mixed_loudnorm", "mp4_muxed"], files=[path, final_mp4])

    def quality_gate(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        compose_state = _read_state(run_dir(ctx), "compose_video")
        final_mp4 = Path(compose_state["final_mp4"])
        profile = plan_state["profile"]

        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        qa_report = inspect_video_file(
            final_mp4,
            ffprobe_path=ffprobe_tool.executable,
            ffmpeg_path=ffmpeg_tool.executable,
            expected_width=int(profile["width"]),
            expected_height=int(profile["height"]),
            min_duration_seconds=1.0,
            require_audio=True,
        )
        # Honest boundary: automated technical QA does not fake subjective human aesthetic review
        qa_report["subjective_review_required"] = True
        qa_report["human_review_items"] = [
            "visual_composition_and_aesthetics",
            "cantonese_pronunciation_naturalness",
            "editorial_accuracy_and_platform_compliance",
        ]
        qa_path = run_dir(ctx) / "qa-report.json"
        qa_path.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2), encoding="utf-8")

        qa_passed = qa_report.get("status") == "passed"
        if not qa_passed:
            raise RuntimeError(f"video QA gate failed: {json.dumps(qa_report.get('checks'), ensure_ascii=False)}")

        state = {
            "qa_report_path": str(qa_path),
            "passed": True,
            "checks": qa_report.get("checks", {}),
            "audio_quality": qa_report.get("audio_quality", {}),
            "warnings": qa_report.get("warnings", []),
            "subjective_review_required": True,
        }
        path = _write_state(run_dir(ctx), "quality_gate", state)
        return _result(state, role="reviewer", checks=["ffprobe_passed", "full_decode_passed", "audio_qa_passed"], files=[path, qa_path])

    def package_product(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        narration_state = _read_state(run_dir(ctx), "synthesize_narration")
        compose_state = _read_state(run_dir(ctx), "compose_video")
        qa_state = _read_state(run_dir(ctx), "quality_gate")
        if not qa_state.get("passed"):
            raise RuntimeError("refusing to package a video that did not pass QA")

        initiative_id = uuid.uuid4().hex
        version_id = uuid.uuid4().hex[:20]
        product_dir = out_products / initiative_id / version_id
        product_dir.mkdir(parents=True, exist_ok=True)

        # Copy verified artifacts into product_dir
        video_dst = product_dir / "video.mp4"
        video_dst.write_bytes(Path(compose_state["final_mp4"]).read_bytes())

        srt_dst = product_dir / "subtitles.srt"
        srt_dst.write_bytes(Path(narration_state["subtitles_srt"]).read_bytes())

        qa_payload = json.loads(Path(qa_state["qa_report_path"]).read_text(encoding="utf-8"))
        qa_payload["schema_version"] = 1
        qa_payload["path"] = "video.mp4"
        qa_payload["artifact_sha256"] = _sha256_file(video_dst)
        qa_dst = product_dir / "qa-report.json"
        qa_dst.write_text(json.dumps(qa_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        storyboard_doc = dict(plan_state["storyboard"])
        storyboard_doc["platform"] = plan_state["platform"]
        storyboard_doc["shot_source_requested"] = compose_state.get("shot_source_requested", "pil")
        storyboard_doc["scene_sources"] = compose_state.get("scene_sources", [])
        storyboard_doc["narration"] = {
            "language": plan_state["language"],
            "segments": narration_state["segments"],
            "synthesis": narration_state["synthesis"],
        }
        storyboard_dst = product_dir / "storyboard.json"
        storyboard_dst.write_text(json.dumps(storyboard_doc, ensure_ascii=False, indent=2), encoding="utf-8")

        readme_dst = product_dir / "README.md"
        readme_dst.write_text(
            f"# {plan_state['topic']}\n\n"
            f"- Platform: `{plan_state['platform']}` ({plan_state['profile']['aspect_ratio']})\n"
            f"- Language: `{plan_state['language']}`\n"
            f"- Narration Engine: `{narration_state['synthesis']['engine']}` ({narration_state['synthesis']['model_repo']})\n"
            f"- Technical QA: `PASS` (Subjective visual/pronunciation review remains required)\n"
            f"- Generated at: `{datetime.now(timezone.utc).isoformat()}`\n",
            encoding="utf-8",
        )

        narration_wav_src = Path(narration_state["narration_wav"])
        narration_wav_bytes = narration_wav_src.read_bytes()
        narration_wav_sha = hashlib.sha256(narration_wav_bytes).hexdigest()
        full_script = "\n".join(str(seg["text"]).strip() for seg in narration_state["segments"])

        zip_members = ("README.md", "storyboard.json", "video.mp4", "qa-report.json", "subtitles.srt")
        zip_dst = product_dir / "product.zip"
        with zipfile.ZipFile(zip_dst, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in zip_members:
                archive.write(product_dir / name, arcname=name)
            archive.writestr("narration/voiceover.wav", narration_wav_bytes)
            archive.writestr("narration/script.txt", full_script.encode("utf-8"))

        # Verify ZIP integrity immediately
        with zipfile.ZipFile(zip_dst, "r") as archive:
            bad = archive.testzip()
            if bad is not None:
                raise RuntimeError(f"product.zip CRC check failed on member: {bad}")

        review_pkg = build_human_review_package(
            product_dir,
            initiative_id=initiative_id,
            version_id=version_id,
            topic=plan_state["topic"],
            platform=plan_state["platform"],
            language=plan_state["language"],
            video_path=video_dst,
            subtitles_path=srt_dst,
            voiceover_bytes=narration_wav_bytes,
            qa_report=qa_payload,
        )

        file_hashes = {name: _sha256_file(product_dir / name) for name in (*zip_members, "product.zip")}
        manifest = {
            "schema_version": 1,
            "builder_version": 1,
            "product_kind": "video_creator",
            "initiative_id": initiative_id,
            "version_id": version_id,
            "title": plan_state["topic"][:160],
            "status": "testing",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": file_hashes,
            "quality_gate": {
                "status": "passed",
                "passed": True,
                "ready_to_publish": False,
                "publication_status": "pending_human_review",
                "publication_blocking_reason": "human_review_required",
                "report": "qa-report.json",
            },
            "human_review": {
                "status": "pending",
                "approved": False,
                "decision": "pending",
                "reviewer": None,
                "reviewed_at": None,
                "notes": "",
                "review_package_ready": True,
                "review_package_sha256": review_pkg["review_package_sha256"],
                "bound_video_sha256": review_pkg["bound_video_sha256"],
                "bound_subtitles_sha256": review_pkg["bound_subtitles_sha256"],
                "bound_voiceover_sha256": review_pkg["bound_voiceover_sha256"],
            },
            "narration": {
                "audio_file": "narration/voiceover.wav",
                "subtitles_file": "subtitles.srt",
                "background_music_file": None,
                "script": full_script,
            },
            "audio_asset": {
                "name": "voiceover.wav",
                "bytes": len(narration_wav_bytes),
                "sha256": narration_wav_sha,
            },
            "subtitles": {
                "name": "subtitles.srt",
                "bytes": srt_dst.stat().st_size,
                "sha256": file_hashes["subtitles.srt"],
            },
            "scene_assets": [],
        }
        manifest_dst = product_dir / "manifest.json"
        manifest_dst.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        # Authoritative verification using VideoProductBuilder.verify_path
        VideoProductBuilder.verify_path(out_products, initiative_id, version_id)

        state = {
            "initiative_id": initiative_id,
            "version_id": version_id,
            "product_dir": str(product_dir),
            "video_path": str(video_dst),
            "zip_path": str(zip_dst),
            "manifest_path": str(manifest_dst),
            "review_package": review_pkg,
            "files_sha256": file_hashes,
            "video_bytes": video_dst.stat().st_size,
            "zip_bytes": zip_dst.stat().st_size,
            "shot_source_requested": compose_state.get("shot_source_requested", "pil"),
            "scene_sources": compose_state.get("scene_sources", []),
            "dashboard_routes": {
                "list": "/api/v1/products",
                "video": f"/api/v1/products/{initiative_id}/{version_id}/video",
                "download": f"/api/v1/products/{initiative_id}/{version_id}/download",
                "preview": f"/api/v1/products/{initiative_id}/{version_id}/preview",
                "human_review": f"/api/v1/products/{initiative_id}/{version_id}/human-review",
                "human_review_approve": f"/api/v1/products/{initiative_id}/{version_id}/human-review/approve",
            },
        }
        path = _write_state(run_dir(ctx), "package_product", state)
        return _result(state, role="operator", checks=["zip_crc_ok", "manifest_verified", "video_product_builder_verified"], files=[path, video_dst, zip_dst, manifest_dst])

    def record_experience(ctx: dict[str, Any]) -> dict[str, Any]:
        plan_state = _read_state(run_dir(ctx), "plan_script")
        qa_state = _read_state(run_dir(ctx), "quality_gate")
        pkg_state = _read_state(run_dir(ctx), "package_product")
        plan_id = str(ctx["payload"]["plan_id"])

        audio_lufs = qa_state.get("audio_quality", {}).get("integrated_lufs")
        summary_text = (
            f"One-click video completed (plan={plan_id}): topic='{plan_state['topic'][:60]}', "
            f"platform={plan_state['platform']}, video_sha256={pkg_state['files_sha256']['video.mp4'][:12]}, "
            f"audio_lufs={audio_lufs}, qa=PASS (human review pending)."
        )
        with DualTrackMemory(data_dir / "memory" / "muse.sqlite3") as mem:
            saved = mem.record_agent_experience(
                summary_text,
                source=f"one_click_video:{plan_id}",
                tag="experience",
                kind="case",
            )
        with ResearchWiki(data_dir / "research" / "knowledge.sqlite3") as wiki:
            node = wiki.knowledge.upsert_node(
                "experiment",
                f"视频成片验收：{plan_state['topic'][:80]}",
                summary=summary_text,
                external_ref=f"one-click-video:{pkg_state['initiative_id']}:{pkg_state['version_id']}",
                status="qa_passed_pending_human_review",
                metadata={
                    "plan_id": plan_id,
                    "platform": plan_state["platform"],
                    "video_sha256": pkg_state["files_sha256"]["video.mp4"],
                    "zip_sha256": pkg_state["files_sha256"]["product.zip"],
                    "audio_lufs": audio_lufs,
                },
            )
        state = {
            "agent_memory_id": saved["id"],
            "memory_track": saved["track"],
            "wiki_node_id": node["id"],
        }
        path = _write_state(run_dir(ctx), "record_experience", state)
        return _result(state, role="researcher", checks=["agent_experience_saved", "wiki_node_recorded"], files=[path])

    return {
        "video_p0.plan_script": plan_script,
        "video_p0.synthesize_narration": synthesize_narration,
        "video_p0.compose_video": compose_video,
        "video_p0.quality_gate": quality_gate,
        "video_p0.package_product": package_product,
        "video_p0.record_experience": record_experience,
    }


def run_one_click_video_via_commander(
    workspace: str | Path,
    *,
    topic: str,
    platform: str = "douyin",
    language: str = "zh-HK",
    template_id: str | None = None,
    scenes: Sequence[dict[str, Any]] | None = None,
    commander_root: str | Path | None = None,
    products_dir: str | Path | None = None,
    tts_packages_dir: str | Path | None = None,
    tts_model_dir: str | Path | None = None,
    narration_synthesizer: Callable[..., dict[str, Any]] | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_video_renderer: Callable[..., Path | str | dict[str, Any]] | None = None,
    wan21_duration_seconds: float = 1.5,
    wan21_steps: int = 10,
    approved_by: str = "user:local-operator",
) -> dict[str, Any]:
    """Execute the complete One-Click Video DAG through MuseCommander."""
    ws = Path(workspace).resolve()
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")
    plan_id = "vid-" + uuid.uuid4().hex[:12]

    handlers = build_one_click_video_handlers(
        ws,
        products_dir=Path(products_dir) if products_dir is not None else None,
        tts_packages_dir=Path(tts_packages_dir) if tts_packages_dir is not None else None,
        tts_model_dir=Path(tts_model_dir) if tts_model_dir is not None else None,
        narration_synthesizer=narration_synthesizer,
        shot_source=shot_source,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_shot_renderer=comfyui_shot_renderer,
        wan21_video_renderer=wan21_video_renderer,
        wan21_duration_seconds=wan21_duration_seconds,
        wan21_steps=wan21_steps,
    )

    step_specs = [
        {
            "key": "plan_script",
            "title": "规划选题与分镜",
            "role": "researcher",
            "objective": f"规划选题与分镜：{topic[:60]}",
            "handler": "video_p0.plan_script",
            "payload": {
                "topic": topic,
                "platform": platform,
                "language": language,
                **({"template_id": template_id} if template_id else {}),
                **({"scenes": [dict(s) for s in scenes]} if scenes is not None else {}),
            },
        },
        {
            "key": "synthesize_narration",
            "title": "本地粤语配音与时间轴字幕",
            "role": "media",
            "objective": "本地粤语/语音配音与时间轴字幕生成",
            "handler": "video_p0.synthesize_narration",
            "depends_on": ["plan_script"],
        },
        {
            "key": "compose_video",
            "title": "分镜渲染、混音均衡与合成",
            "role": "media",
            "objective": "渲染分镜素材、混音均衡与 FFmpeg 合成",
            "handler": "video_p0.compose_video",
            "depends_on": ["synthesize_narration"],
        },
        {
            "key": "quality_gate",
            "title": "自动技术质检",
            "role": "reviewer",
            "objective": "自动技术质检（ffprobe、全片解码、响度与黑帧检测）",
            "handler": "video_p0.quality_gate",
            "depends_on": ["compose_video"],
        },
        {
            "key": "package_product",
            "title": "打包 MP4 + ZIP + SHA-256 清单",
            "role": "operator",
            "objective": "生成 MP4 + 工程 ZIP + SHA-256 清单并通过校验",
            "handler": "video_p0.package_product",
            "depends_on": ["quality_gate"],
        },
        {
            "key": "record_experience",
            "title": "经验回流知识库",
            "role": "researcher",
            "objective": "将运行指标与经验回流知识库",
            "handler": "video_p0.record_experience",
            "depends_on": ["package_product"],
        },
    ]

    with MuseCommander(cmd_root) as commander:
        for name, fn in handlers.items():
            commander.register_handler(name, fn)

        plan = commander.submit_goal(topic, step_specs, plan_id=plan_id)
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=approved_by)
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=300)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        return {
            "ok": False,
            "plan_id": plan_id,
            "failed_steps": failed,
            "ticket_ids": ticket_ids,
            "statuses": statuses,
            "receipts": receipts,
        }

    run_dir = ws / "data" / "one_click_video" / plan_id
    return {
        "ok": True,
        "plan_id": plan_id,
        "ticket_ids": ticket_ids,
        "statuses": statuses,
        "receipts": receipts,
        "qa": _read_state(run_dir, "quality_gate"),
        "product": _read_state(run_dir, "package_product"),
        "experience": _read_state(run_dir, "record_experience"),
    }


def classify_qa_failure(qa_report: dict[str, Any]) -> dict[str, Any]:
    """Classify a failed video QA report into a targeted rework stage (Roadmap Scenario B).

    Prefers deterministic Rust `skill.video.qa_classify` when `muse_skill_cli` is built,
    and falls back to pure-Python classification when unavailable.
    """
    audio_q = qa_report.get("audio_quality") if isinstance(qa_report.get("audio_quality"), dict) else {}
    checks = qa_report.get("checks") if isinstance(qa_report.get("checks"), dict) else {}
    passed = bool(qa_report.get("passed") is True or qa_report.get("status") == "passed")
    decode_ok: bool | None = None
    if isinstance(qa_report.get("decode_ok"), bool):
        decode_ok = qa_report["decode_ok"]
    elif isinstance(checks.get("full_decode_passed"), bool):
        decode_ok = checks["full_decode_passed"]

    def _opt_float(val: Any) -> float | None:
        if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
            return float(val)
        return None

    rust_payload = {
        "passed": passed,
        "decode_ok": decode_ok,
        "integrated_lufs": _opt_float(qa_report.get("integrated_lufs", audio_q.get("integrated_lufs"))),
        "true_peak_dbfs": _opt_float(qa_report.get("true_peak_dbfs", audio_q.get("true_peak_dbfs"))),
        "black_frame_ratio": _opt_float(qa_report.get("black_frame_ratio")),
        "subtitle_cue_count": (
            int(qa_report["subtitle_cue_count"])
            if isinstance(qa_report.get("subtitle_cue_count"), int) and not isinstance(qa_report.get("subtitle_cue_count"), bool)
            else None
        ),
        "errors": [str(x) for x in (qa_report.get("errors") or [])] if isinstance(qa_report.get("errors"), list) else [],
        "warnings": [str(x) for x in (qa_report.get("warnings") or [])] if isinstance(qa_report.get("warnings"), list) else [],
        "issues": [str(x) for x in (qa_report.get("issues") or [])] if isinstance(qa_report.get("issues"), list) else [],
        "reason": str(qa_report["reason"]) if qa_report.get("reason") else None,
        "affected_scene_ids": [
            str(s)
            for s in (qa_report.get("affected_scene_ids") or [])
            if isinstance(s, str) and s.strip()
        ],
    }
    try:
        from muse.rust_skill_bridge import rust_classify_video_qa

        rust_res = rust_classify_video_qa(rust_payload)
        if rust_res.get("ok") is True and isinstance(rust_res.get("output"), dict):
            out = rust_res["output"]
            return {
                "failure_stage": str(out.get("failure_stage", "container_decode")),
                "rework_required": bool(out.get("rework_required", False)),
                "recommended_handler": out.get("recommended_handler"),
                "quality_score": float(out.get("quality_score", 0.0)),
                "affected_scene_ids": list(out.get("affected_scene_ids") or []),
                "reasons": list(out.get("reasons") or []),
                "backend": "rust_muse_skill_core",
                "skill_id": "skill.video.qa_classify",
                "skill_version": str(rust_res.get("version", "0.1.0")),
            }
    except Exception as exc:
        from muse.error_journal import record_suppressed_error
        record_suppressed_error("one_click_video.rust_classify_qa_fallback", exc)

    messages: list[str] = [
        *rust_payload["errors"],
        *rust_payload["warnings"],
        *rust_payload["issues"],
    ]
    if rust_payload["reason"]:
        messages.append(rust_payload["reason"])
    metric_fault: str | None = None
    if rust_payload["decode_ok"] is False:
        metric_fault = "container_decode"
        messages.append("full_decode_failed")
    elif rust_payload["subtitle_cue_count"] == 0:
        metric_fault = "subtitle_timing"
        messages.append("subtitle_cue_count_zero")
    elif (
        rust_payload["integrated_lufs"] is not None
        and (rust_payload["integrated_lufs"] < -24.0 or rust_payload["integrated_lufs"] > -14.0)
    ) or (
        rust_payload["true_peak_dbfs"] is not None and rust_payload["true_peak_dbfs"] > -1.0
    ):
        metric_fault = "audio_loudness"
        messages.append("loudness_out_of_bounds")
    elif rust_payload["black_frame_ratio"] is not None and rust_payload["black_frame_ratio"] > 0.15:
        metric_fault = "visual_shot"
        messages.append("black_frame_ratio_exceeded")

    if passed and not messages and metric_fault is None:
        return {
            "failure_stage": "none",
            "rework_required": False,
            "recommended_handler": None,
            "quality_score": 1.0,
            "affected_scene_ids": [],
            "reasons": [],
            "backend": "python_fallback",
            "skill_id": "skill.video.qa_classify",
        }
    joined = " ".join(messages).casefold()
    affected = rust_payload["affected_scene_ids"]
    if any(k in joined for k in ("subtitle", "srt", "caption", "字幕")):
        stage = "subtitle_timing"
    elif any(k in joined for k in ("loudness", "lufs", "true_peak", "audio", "silence", "clipping", "响度", "音频", "削波")):
        stage = "audio_loudness"
    elif any(k in joined for k in ("black", "freeze", "blur", "shot", "frame", "scene", "画面", "黑帧", "冻结")):
        stage = "visual_shot"
    elif metric_fault is not None:
        stage = metric_fault
    else:
        stage = "container_decode"
    rec_handler = (
        "video_p0.synthesize_narration"
        if stage == "subtitle_timing"
        else "video_p0.compose_video"
    )
    return {
        "failure_stage": stage,
        "rework_required": True,
        "recommended_handler": rec_handler,
        "quality_score": 0.7,
        "affected_scene_ids": affected,
        "reasons": messages[:10],
        "backend": "python_fallback",
        "skill_id": "skill.video.qa_classify",
    }


def rework_video_stage_via_commander(
    workspace: str | Path,
    plan_id: str,
    *,
    failure_stage: str,
    scene_ids: Sequence[str] | None = None,
    rework_handler: Callable[[dict[str, Any]], dict[str, Any]],
    max_rework_attempts: int = 1,
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Re-run ONLY the failed video stage through MuseCommander while reusing verified upstream artifacts."""
    allowed_stages = {"subtitle_timing", "audio_loudness", "visual_shot", "container_decode"}
    if failure_stage not in allowed_stages:
        raise ValueError(f"unsupported failure_stage: {failure_stage!r}")
    ws = Path(workspace).resolve()
    run_dir = ws / "data" / "one_click_video" / plan_id
    narration_state = _read_state(run_dir, "synthesize_narration")
    script_state = _read_state(run_dir, "plan_script")

    history_path = run_dir / "rework_history.json"
    history: list[dict[str, Any]] = (
        json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file() else []
    )
    if len(history) >= max(1, int(max_rework_attempts)):
        return {
            "ok": False,
            "status": "rework_budget_exhausted",
            "plan_id": plan_id,
            "attempts": len(history),
            "reused_upstream_artifacts": [],
        }

    # Verify upstream audio & subtitle artifact digests are intact before reusing them
    reused: list[dict[str, str]] = []
    audio_path_str = (
        narration_state.get("narration_wav")
        or narration_state.get("audio_path")
        or narration_state.get("wav_path")
    )
    if isinstance(audio_path_str, str) and Path(audio_path_str).is_file():
        live_audio_sha = _sha256_file(Path(audio_path_str))
        recorded_audio_sha = ((narration_state.get("synthesis") or {}).get("audio_sha256"))
        if isinstance(recorded_audio_sha, str) and len(recorded_audio_sha) == 64 and live_audio_sha != recorded_audio_sha:
            raise PermissionError("upstream narration WAV SHA-256 changed since synthesis; refusing unsafe rework reuse")
        reused.append({
            "stage": "synthesize_narration",
            "artifact": Path(audio_path_str).name,
            "sha256": live_audio_sha,
        })
    srt_path_str = narration_state.get("subtitles_srt")
    if failure_stage != "subtitle_timing" and isinstance(srt_path_str, str) and Path(srt_path_str).is_file():
        reused.append({
            "stage": "synthesize_narration",
            "artifact": Path(srt_path_str).name,
            "sha256": _sha256_file(Path(srt_path_str)),
        })
    reused.append({
        "stage": "plan_script",
        "artifact": "plan_script.json",
        "sha256": _sha256_file(run_dir / "plan_script.json"),
    })

    attempt_num = len(history) + 1
    rework_plan_id = f"{plan_id[:10]}-rw{attempt_num}"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")

    def _wrapped_rework(ctx: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "plan_id": plan_id,
            "run_dir": str(run_dir),
            "failure_stage": failure_stage,
            "scene_ids": list(scene_ids or []),
            "script_state": script_state,
            "narration_state": narration_state,
            "reused_upstream_artifacts": reused,
        }
        out = rework_handler(payload)
        record = {
            "attempt": attempt_num,
            "failure_stage": failure_stage,
            "scene_ids": list(scene_ids or []),
            "reused_upstream_artifacts": reused,
            "rework_output": out,
        }
        history.append(record)
        history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return {
            "artifact": json.dumps(record, ensure_ascii=False, sort_keys=True, default=str),
            "builder_id": "worker:video_rework",
            "evidence": f"selective_rework_{failure_stage}: PASS",
            "files": [str(history_path)],
            "output": record,
            "usage": {"provider": "local_deterministic", "model": "none", "token_source": "not_reported"},
        }

    with MuseCommander(cmd_root) as commander:
        commander.register_handler("video.selective_rework", _wrapped_rework)
        plan = commander.submit_goal(
            f"Selective video rework ({failure_stage}) for {plan_id}",
            [{
                "key": f"rework_{failure_stage}",
                "title": f"局部返工：{failure_stage}",
                "role": "researcher",
                "objective": f"仅重跑 {failure_stage} 并复用上游已验证产物",
                "handler": "video.selective_rework",
            }],
            plan_id=rework_plan_id,
        )
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=120)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}
        receipts = commander.verify_receipt_chain()

    return {
        "ok": all(st == "succeeded" for st in statuses.values()),
        "status": "reworked" if all(st == "succeeded" for st in statuses.values()) else "failed",
        "plan_id": plan_id,
        "rework_plan_id": rework_plan_id,
        "failure_stage": failure_stage,
        "attempt": attempt_num,
        "reused_upstream_artifacts": reused,
        "statuses": statuses,
        "receipts": receipts,
    }


def bundle_verified_product_for_workflow_c(
    workspace: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    passphrase: str,
    products_root: str | Path | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Fail-closed bridge from an R4 HMAC-verified video product into a Workflow C local publish bundle."""
    ws = Path(workspace).resolve()
    prod_root = Path(products_root).resolve() if products_root is not None else (ws / "data" / "products")
    binding = verify_human_review_binding(
        prod_root,
        initiative_id,
        version_id,
        passphrase=passphrase,
        passphrase_store_path=passphrase_store_path,
        expected_passphrase_fingerprint=expected_passphrase_fingerprint,
        require_hmac=True,
    )
    if not binding.get("valid") or not binding.get("hmac_verified") or binding.get("is_test_fixture"):
        raise PermissionError(
            f"cannot bundle product for Workflow C: human review binding rejected "
            f"(reason={binding.get('reason')}, fixture={binding.get('is_test_fixture')})"
        )

    from muse.publish_gate import build_publish_bundle

    product_dir = prod_root / initiative_id / version_id
    artifacts = [
        product_dir / "video.mp4",
        product_dir / "subtitles.srt",
        product_dir / "manifest.json",
    ]
    bundle_dir = ws / "data" / "workflow_c" / f"video-{initiative_id[:8]}-{version_id[:8]}" / "bundle"
    manifest = build_publish_bundle(
        bundle_dir,
        artifacts,
        title=(title or f"Video Product {initiative_id[:8]}/{version_id[:8]}")[:120],
        channel="manual_upload",
    )
    return {
        "ok": bool(manifest.get("all_artifacts_valid")) and manifest.get("publish_allowed") is False,
        "bundle_dir": str(bundle_dir),
        "manifest_path": manifest.get("manifest_path"),
        "publish_allowed": manifest.get("publish_allowed"),
        "human_review_binding": binding,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Muse One-Click Video CLI: environment doctor, one-click production, and human review security."""
    import argparse

    default_ws = str(Path(__file__).resolve().parents[2])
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
        choices=sorted(PLATFORM_PROFILES.keys()),
        help="Target platform aspect/FPS profile (default: douyin)",
    )
    p_produce.add_argument("--language", default="zh-HK", help="Narration language (default: zh-HK)")
    p_produce.add_argument("--template", default=None, help="Optional production template ID (e.g. knowledge_explainer)")
    p_produce.add_argument(
        "--shot-source",
        default="auto",
        choices=list(SHOT_SOURCES),
        help="Shot visual source: auto (ComfyUI with PIL fallback), wan21 (multi-frame dynamic MP4), pil, or comfyui",
    )
    p_produce.add_argument("--wan21-duration", type=float, default=1.5, help="Per-shot Wan 2.1 clip duration (1.0-5.0s)")
    p_produce.add_argument("--wan21-steps", type=int, default=10, help="Per-shot Wan 2.1 sampling steps (8-30)")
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
        report = diagnose_video_environment(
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
        outcome = run_one_click_video_via_commander(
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
        res = start_local_comfyui(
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
        inv = discover_media_tools()
        tools_by_id = {t.tool_id: t for t in inv.tools}
        ffprobe_exe = tools_by_id["ffprobe"].executable if "ffprobe" in tools_by_id else None
        ffmpeg_exe = tools_by_id["ffmpeg"].executable if "ffmpeg" in tools_by_id else None
        qa = inspect_video_file(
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
        info = set_human_review_passphrase_interactive(store)
        print(f"已保存加盐 scrypt 口令哈希至: {info['path']}")
        print(f"scrypt 参数: n={info['scrypt']['n']} (2^17), r={info['scrypt']['r']}, p={info['scrypt']['p']}, dklen={info['scrypt']['dklen']}")
        print(f"口令文件防替换指纹 (SHA-256): {info['fingerprint_sha256']}")
        print("请妥善记录以上指纹；后续批准与发布授权复验时若指纹变化将自动 fail-closed 拒绝。")
        return 0
    if args.command == "approve-review":
        products_root = Path(args.products_dir).resolve() if args.products_dir else Path(args.workspace).resolve() / "data" / "products"
        outcome = approve_human_review_interactive(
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
        result = verify_publish_authorization_interactive(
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


def rework_single_shot_via_commander(
    workspace: str | Path,
    plan_id: str,
    *,
    scene_id: str,
    revision_reason: str,
    revision_prompt: str | None = None,
    shot_source: str = "pil",
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    comfyui_shot_renderer: Callable[..., Path | str] | None = None,
    wan21_num_frames: int = 1,
    approved_by: str = "user:local-operator",
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Non-destructive single-shot selective rework scheduled strictly through MuseCommander.

    Regenerates ONLY `scene_id` into a new versioned directory (`rework_v<N>/`), preserves all
    original scene clips and original `final.mp4` untouched, verifies untouched clip SHA-256s,
    re-composes `final_v<N>.mp4` with existing verified audio, and validates full FFmpeg decode.
    """
    if not revision_reason or not revision_reason.strip():
        raise ValueError("revision_reason must be non-empty")
    ws = Path(workspace).resolve()
    run_dir = ws / "data" / "one_click_video" / plan_id
    plan_state = _read_state(run_dir, "plan_script")
    narration_state = _read_state(run_dir, "synthesize_narration")
    render_dir = run_dir / "render"
    orig_final = run_dir / "final.mp4"
    mixed_audio = render_dir / "mixed_audio.m4a"
    if not orig_final.is_file():
        raise FileNotFoundError(f"original final.mp4 not found: {orig_final}")
    if not mixed_audio.is_file():
        raise FileNotFoundError(f"original mixed_audio.m4a not found: {mixed_audio}")

    scenes = list(plan_state.get("scenes") or [])
    segments = list(narration_state.get("segments") or [])
    target_idx = next((i for i, sc in enumerate(scenes, start=1) if str(sc.get("id")) == scene_id), None)
    if target_idx is None:
        raise ValueError(f"scene_id {scene_id!r} not found in plan {plan_id!r}")

    # Verify original untouched clips & original final.mp4 exist and capture pre-rework SHA-256s
    orig_final_sha = _sha256_file(orig_final)
    orig_target_clip_sha: str | None = None
    untouched_clips: dict[str, tuple[Path, str]] = {}
    for idx, sc in enumerate(scenes, start=1):
        clip = render_dir / f"scene_{idx:02d}.mp4"
        if not clip.is_file():
            raise FileNotFoundError(f"missing original scene clip: {clip}")
        if idx == target_idx:
            orig_target_clip_sha = _sha256_file(clip)
        else:
            untouched_clips[str(sc["id"])] = (clip, _sha256_file(clip))

    history_path = run_dir / "single_shot_rework_history.json"
    history: list[dict[str, Any]] = (
        json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file() else []
    )
    version = len(history) + 1
    rework_dir = run_dir / f"rework_v{version}"
    rework_dir.mkdir(parents=True, exist_ok=True)
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (ws / "data" / "commander")

    def _execute_rework(_ctx: dict[str, Any]) -> dict[str, Any]:
        inventory = discover_media_tools()
        ffmpeg_tool = next((t for t in inventory.tools if t.tool_id == "ffmpeg"), None)
        ffprobe_tool = next((t for t in inventory.tools if t.tool_id == "ffprobe"), None)
        if ffmpeg_tool is None or ffprobe_tool is None:
            raise RuntimeError("ffmpeg/ffprobe not discovered on host")

        profile = plan_state["profile"]
        width, height, fps = int(profile["width"]), int(profile["height"]), int(profile["fps"])
        sc = scenes[target_idx - 1]
        seg = segments[target_idx - 1]
        prompt_used = str(revision_prompt or sc.get("visual_prompt") or sc["title"])
        negative_prompt = str((plan_state.get("storyboard") or {}).get("negative_prompt", "blurry, corrupted frames"))

        new_plate = rework_dir / f"plate_{scene_id}.png"
        used_source = "pil"
        if shot_source in {"comfyui", "auto"}:
            _render_scene_via_comfyui(
                new_plate,
                prompt=prompt_used,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                endpoint=comfyui_endpoint,
                comfyui_shot_renderer=comfyui_shot_renderer,
                wan21_num_frames=wan21_num_frames,
            )
            used_source = "comfyui"
        else:
            _render_scene_plate(
                new_plate,
                width=width,
                height=height,
                scene_index=target_idx,
                total_scenes=len(scenes),
                topic=plan_state["topic"],
                scene_title=f"{sc['title']} (v{version})",
                narration=revision_prompt or sc["narration"],
                accent_hex=sc.get("accent_hex", "#D4A359"),
            )

        dur = max(1.0, float(seg["duration_seconds"]))
        frames = max(fps, int(math.ceil(dur * fps)))
        new_clip = rework_dir / f"scene_{scene_id}.mp4"
        vf = (
            f"scale={width}:{height}:flags=lanczos,"
            f"zoompan=z='1.0+0.0005*on':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps},"
            "format=yuv420p"
        )
        proc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(new_plate), "-vf", vf, "-t", f"{dur:.3f}",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(new_clip),
        ], timeout=300)
        if proc.returncode != 0 or not new_clip.is_file() or new_clip.stat().st_size == 0:
            raise RuntimeError(f"target scene {scene_id} clip render failed: {proc.stderr[-600:]}")

        # Build concat list reusing untouched original clips + new target clip
        ordered_clips: list[Path] = []
        for idx, item in enumerate(scenes, start=1):
            ordered_clips.append(new_clip if idx == target_idx else (render_dir / f"scene_{idx:02d}.mp4"))
        concat_txt = rework_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{c.resolve().as_posix()}'" for c in ordered_clips) + "\n",
            encoding="utf-8",
        )
        video_only = rework_dir / "video_only.mp4"
        cproc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-movflags", "+faststart", str(video_only),
        ])
        if cproc.returncode != 0 or not video_only.is_file():
            raise RuntimeError(f"rework concat failed: {cproc.stderr[-600:]}")

        new_final = rework_dir / f"final_v{version}.mp4"
        mproc = _run_ffmpeg([
            ffmpeg_tool.executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(video_only), "-i", str(mixed_audio),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            str(new_final),
        ])
        if mproc.returncode != 0 or not new_final.is_file():
            raise RuntimeError(f"rework mux failed: {mproc.stderr[-600:]}")

        # Full decode verification + ffprobe
        dec = _run_ffmpeg([ffmpeg_tool.executable, "-v", "error", "-i", str(new_final), "-f", "null", "-"])
        if dec.returncode != 0:
            raise RuntimeError(f"rework full decode failed: {dec.stderr[-600:]}")
        probe_proc = subprocess.run(
            [ffprobe_tool.executable, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(new_final)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
            **no_console_window_kwargs(),
        )
        probe_data = json.loads(probe_proc.stdout)

        # Verify untouched clips and original final.mp4 are 100% unmodified
        if _sha256_file(orig_final) != orig_final_sha:
            raise RuntimeError("original final.mp4 was unexpectedly modified")
        untouched_hashes: dict[str, str] = {}
        for sid, (clip_p, expected_sha) in untouched_clips.items():
            actual_sha = _sha256_file(clip_p)
            if actual_sha != expected_sha:
                raise RuntimeError(f"untouched scene clip {sid} was unexpectedly modified")
            untouched_hashes[sid] = actual_sha

        vstreams = [s for s in (probe_data.get("streams") or []) if s.get("codec_type") == "video"]
        v0 = vstreams[0] if vstreams else {}
        ffprobe_summary = {
            "width": v0.get("width"),
            "height": v0.get("height"),
            "codec_name": v0.get("codec_name"),
            "duration_seconds": float((probe_data.get("format") or {}).get("duration") or 0.0),
            "stream_count": len(probe_data.get("streams") or []),
        }
        new_clip_sha = _sha256_file(new_clip)
        record = {
            "version": version,
            "plan_id": plan_id,
            "scene_id": scene_id,
            "revision_reason": revision_reason.strip(),
            "revision_prompt": prompt_used,
            "shot_source_used": used_source,
            "wan21_num_frames": int(wan21_num_frames),
            "approved_by": approved_by,
            "approval_status": "approved",
            "regenerated_scenes": [scene_id],
            "original_scene_sha256": orig_target_clip_sha,
            "new_scene_sha256": new_clip_sha,
            "untouched_scenes_preserved": True,
            "untouched_scene_sha256": untouched_hashes,
            "regenerated_plate_sha256": _sha256_file(new_plate),
            "regenerated_clip_sha256": new_clip_sha,
            "original_final_mp4": str(orig_final),
            "original_final_sha256": orig_final_sha,
            "new_final_mp4": str(new_final),
            "new_final_sha256": _sha256_file(new_final),
            "ffprobe_summary": ffprobe_summary,
            "full_decode_rc": dec.returncode,
            "duration_seconds": ffprobe_summary["duration_seconds"],
            "stream_count": ffprobe_summary["stream_count"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        rec_path = rework_dir / "rework_record.json"
        rec_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        history.append(record)
        history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "artifact": json.dumps(record, ensure_ascii=False, sort_keys=True),
            "builder_id": "worker:single_shot_rework",
            "evidence": f"single_shot_rework_{scene_id}_v{version}: PASS",
            "files": [str(new_final), str(rec_path), str(history_path)],
            "output": record,
            "usage": {"provider": used_source, "model": "wan21_split" if used_source == "comfyui" else "pil", "token_source": "not_reported"},
        }

    rework_plan_id = f"{plan_id[:10]}-ss{version}-{uuid.uuid4().hex[:4]}"
    with MuseCommander(cmd_root) as commander:
        commander.register_handler("video.single_shot_rework", _execute_rework)
        submitted = commander.submit_goal(
            f"Single-shot rework {scene_id} v{version}",
            [{
                "key": f"rework_{scene_id}",
                "title": f"Rework single shot {scene_id} (v{version})",
                "role": "media",
                "objective": revision_reason.strip(),
                "handler": "video.single_shot_rework",
                "needs_approval": True,
                "risk": "medium",
            }],
            plan_id=rework_plan_id,
        )
        t_info = submitted["tickets"][0]
        tid = t_info["task_id"]
        if (commander.queue.get(tid) or {}).get("status") == "waiting_approval":
            commander.approve(tid, approved_by=approved_by)
        commander.drain_plan([tid], timeout_seconds=300)
        final_status = (commander.queue.get(tid) or {}).get("status")
        receipts = commander.verify_receipt_chain()

    if final_status != "succeeded":
        return {
            "ok": False,
            "plan_id": plan_id,
            "rework_plan_id": rework_plan_id,
            "commander_task_id": tid,
            "approval_status": "approved",
            "execution_status": final_status,
            "scene_id": scene_id,
            "version": version,
            "status": final_status,
            "original_final_preserved": (_sha256_file(orig_final) == orig_final_sha),
            "receipts": receipts,
        }

    latest_rec = json.loads((rework_dir / "rework_record.json").read_text(encoding="utf-8"))
    latest_rec["commander_task_id"] = tid
    latest_rec["execution_status"] = final_status
    (rework_dir / "rework_record.json").write_text(
        json.dumps(latest_rec, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if history_path.is_file():
        persisted_hist = json.loads(history_path.read_text(encoding="utf-8"))
        if isinstance(persisted_hist, list) and persisted_hist:
            persisted_hist[-1]["commander_task_id"] = tid
            persisted_hist[-1]["execution_status"] = final_status
            history_path.write_text(json.dumps(persisted_hist, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": True,
        "plan_id": plan_id,
        "rework_plan_id": rework_plan_id,
        "commander_task_id": tid,
        "approval_status": "approved",
        "execution_status": final_status,
        "record": latest_rec,
        "receipts": receipts,
    }


def evaluate_wan21_generation_tier(
    vram_free_bytes: int | None,
    *,
    target_frames: int = 1,
    width: int = 480,
    height: int = 320,
    steps: int = 8,
    comfyui_online: bool = True,
) -> dict[str, Any]:
    """Evaluate Wan 2.1 generation tier (S0..S4) against observed free VRAM without inventing hardware metrics."""
    raw_frames = int(target_frames)
    vram_free_gib = (
        round(vram_free_bytes / (1024**3), 2)
        if isinstance(vram_free_bytes, int) and vram_free_bytes >= 0
        else None
    )
    if raw_frames <= 0:
        return {
            "tier": "S4",
            "label": "安全降级",
            "target_frames": 0,
            "width": int(width),
            "height": int(height),
            "steps": 0,
            "vae_node": "PIL/FFmpeg fallback",
            "tiled_vae_params": None,
            "estimated_vram_gib": 0.0,
            "observed_vram_free_gib": vram_free_gib,
            "hardware_verified_on_host": True,
            "verification_status": "HARDWARE_VERIFIED",
            "admitted": True,
            "reason": "safe CPU/PIL fallback when GPU or ComfyUI is unavailable",
        }

    frames = max(1, raw_frames)
    if frames == 1:
        tier, label, est_gib, verified = "S0", "单帧基线", 8.5, True
    elif frames <= 5:
        tier, label, est_gib, verified = "S1", "短动态镜头", 9.5, False
    elif frames <= 9:
        tier, label, est_gib, verified = "S2", "标准动态镜头", 10.5, False
    elif frames <= 17:
        tier, label, est_gib, verified = "S3", "扩展动态镜头", 11.5, False
    else:
        tier, label, est_gib, verified = "S4", "安全降级", 13.5, False

    use_tiled = frames > 1
    admitted = True if vram_free_gib is None else (vram_free_gib >= est_gib)
    if verified:
        verification_status = "HARDWARE_VERIFIED" if comfyui_online else "UNAVAILABLE"
    elif not comfyui_online:
        verification_status = "HARDWARE_BLOCKED" if tier == "S2" else "UNAVAILABLE"
    elif not admitted:
        verification_status = "UNAVAILABLE"
    else:
        verification_status = "RECOMMENDED_RUNNABLE"

    return {
        "tier": tier,
        "label": label,
        "target_frames": frames,
        "width": int(width),
        "height": int(height),
        "steps": int(steps),
        "vae_node": "VAEDecodeTiled" if use_tiled else "VAEDecode",
        "tiled_vae_params": (
            {"tile_size": 256, "overlap": 64, "temporal_size": 8, "temporal_overlap": 4}
            if use_tiled
            else None
        ),
        "estimated_vram_gib": est_gib,
        "observed_vram_free_gib": vram_free_gib,
        "hardware_verified_on_host": verified,
        "verification_status": verification_status,
        "admitted": admitted,
        "reason": None if admitted else f"observed free VRAM ({vram_free_gib} GiB) below {tier} floor ({est_gib} GiB)",
    }


def _bytes_to_gib(value: int | None) -> float | None:
    if isinstance(value, int) and value >= 0:
        return round(value / (1024**3), 2)
    return None


def read_video_generation_telemetry(
    workspace_root: str | Path,
    *,
    comfyui_endpoint: str = "http://127.0.0.1:8188",
    limit: int = 20,
) -> dict[str, Any]:
    """Read-only, path-redacted telemetry combining live ComfyUI GPU/VRAM probe with persisted video runs."""
    ws = Path(workspace_root).resolve()
    probe = probe_comfyui_shot_source(comfyui_endpoint, timeout_seconds=1.5)
    comfyui_online = bool(probe.get("online"))

    gpu_model = probe.get("gpu_device")
    vram_total = probe.get("vram_total_bytes")
    vram_free = probe.get("vram_free_bytes")
    vram_used = probe.get("vram_used_bytes")
    vram_source = "comfyui" if comfyui_online and vram_free is not None else "unavailable"

    if vram_free is None or gpu_model is None:
        try:
            from muse.resource_governor import probe_host_resources

            host = probe_host_resources()
            if gpu_model is None and host.gpu_adapter_name:
                gpu_model = host.gpu_adapter_name
            if vram_total is None and host.gpu_total_memory_bytes is not None:
                vram_total = host.gpu_total_memory_bytes
            if vram_free is None and host.gpu_available_memory_bytes is not None:
                vram_free = host.gpu_available_memory_bytes
                vram_source = str(host.gpu_memory_source or "dxgi")
            if vram_used is None and isinstance(vram_total, int) and isinstance(vram_free, int):
                vram_used = max(0, vram_total - vram_free)
        except Exception as exc:
            from muse.error_journal import record_suppressed_error

            record_suppressed_error(
                "one_click_video.read_video_generation_telemetry.gpu_probe",
                exc,
                context={"endpoint": comfyui_endpoint},
            )

    tier_matrix = {
        t: evaluate_wan21_generation_tier(vram_free, target_frames=f, comfyui_online=comfyui_online)
        for t, f in (("S0", 1), ("S1", 5), ("S2", 9), ("S3", 17), ("S4", 0))
    }

    recommended_tier = "S4"
    if comfyui_online and probe.get("ready_for_diffusion"):
        for candidate in ("S2", "S1", "S0"):
            if tier_matrix[candidate]["admitted"]:
                recommended_tier = candidate
                break
    current_tier = "S0" if (comfyui_online and probe.get("ready_for_diffusion")) else "S4"
    gpu_summary = {
        "gpu_model": gpu_model,
        "vram_total_bytes": vram_total,
        "vram_total_gib": _bytes_to_gib(vram_total),
        "vram_used_bytes": vram_used,
        "vram_used_gib": _bytes_to_gib(vram_used),
        "vram_free_bytes": vram_free,
        "vram_free_gib": _bytes_to_gib(vram_free),
        "vram_source": vram_source,
        "current_tier": current_tier,
        "recommended_tier": recommended_tier,
        "recommended_tier_hardware_verified": bool(tier_matrix[recommended_tier]["hardware_verified_on_host"]),
    }

    runs_root = ws / "data" / "one_click_video"
    runs: list[dict[str, Any]] = []
    if runs_root.is_dir():
        plan_dirs = sorted(
            (p for p in runs_root.iterdir() if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[: max(1, min(50, int(limit)))]
        for pdir in plan_dirs:
            plan_path = pdir / "plan_script.json"
            compose_path = pdir / "compose_video.json"
            qa_path = pdir / "quality_gate.json"
            rework_path = pdir / "single_shot_rework_history.json"
            plan_data = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
            compose = json.loads(compose_path.read_text(encoding="utf-8")) if compose_path.is_file() else {}
            qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.is_file() else {}
            reworks_raw = json.loads(rework_path.read_text(encoding="utf-8")) if rework_path.is_file() else []

            scene_sources = compose.get("scene_sources") or []
            src_by_id = {
                str(item.get("scene_id")): item
                for item in scene_sources
                if isinstance(item, dict) and item.get("scene_id")
            }
            width = compose.get("width")
            height = compose.get("height")
            fps = compose.get("fps")
            resolution = f"{width}x{height}" if width and height else None

            shots: list[dict[str, Any]] = []
            for idx, sc in enumerate(plan_data.get("scenes") or [], start=1):
                if not isinstance(sc, dict):
                    continue
                sid = str(sc.get("id") or f"scene_{idx:02d}")
                sinfo = src_by_id.get(sid) or {}
                clip_p = pdir / "render" / f"scene_{idx:02d}.mp4"
                clip_exists = clip_p.is_file()
                shots.append({
                    "scene_id": sid,
                    "scene_name": str(sc.get("title") or sid),
                    "shot_source": sinfo.get("actual_source") or compose.get("shot_source_requested") or "unknown",
                    "provenance_category": sinfo.get("provenance_category") or "UNKNOWN_SOURCE",
                    "generator_name": sinfo.get("generator_name"),
                    "prompt": str(sc.get("visual_prompt") or sc.get("title") or ""),
                    "actual_frames": sinfo.get("actual_frames") or sinfo.get("wan21_num_frames") or 1,
                    "resolution": resolution,
                    "generation_time_seconds": sinfo.get("generation_time_seconds"),
                    "vram_peak_gib": sinfo.get("vram_peak_gib"),
                    "qa_passed": qa.get("passed"),
                    "clip_sha256": _sha256_file(clip_p) if clip_exists else None,
                    "preview_url": (
                        f"/api/v1/commander/video-media?plan_id={pdir.name}&scene_id={sid}"
                        if clip_exists
                        else None
                    ),
                })

            reworks = []
            for r in (reworks_raw if isinstance(reworks_raw, list) else []):
                if not isinstance(r, dict):
                    continue
                ver = r.get("version")
                untouched_map = r.get("untouched_scene_sha256")
                reworks.append({
                    "version": ver,
                    "scene_id": r.get("scene_id"),
                    "revision_reason": r.get("revision_reason"),
                    "revision_prompt": r.get("revision_prompt"),
                    "shot_source_used": r.get("shot_source_used"),
                    "wan21_num_frames": r.get("wan21_num_frames", 1),
                    "commander_task_id": r.get("commander_task_id"),
                    "approval_status": r.get("approval_status", "approved"),
                    "approved_by": r.get("approved_by"),
                    "original_scene_sha256": r.get("original_scene_sha256"),
                    "new_scene_sha256": r.get("new_scene_sha256") or r.get("regenerated_clip_sha256"),
                    "untouched_scenes_preserved": r.get("untouched_scenes_preserved", True),
                    "untouched_scene_count": len(untouched_map) if isinstance(untouched_map, dict) else 0,
                    "original_final_sha256": r.get("original_final_sha256"),
                    "new_final_sha256": r.get("new_final_sha256"),
                    "ffprobe_summary": r.get("ffprobe_summary") or {
                        "duration_seconds": r.get("duration_seconds"),
                        "stream_count": r.get("stream_count"),
                    },
                    "full_decode_rc": r.get("full_decode_rc"),
                    "created_at": r.get("created_at"),
                    "preview_url": f"/api/v1/commander/video-media?plan_id={pdir.name}&version={ver}" if ver else None,
                    "download_url": (
                        f"/api/v1/commander/video-media?plan_id={pdir.name}&version={ver}&download=1" if ver else None
                    ),
                })

            orig_exists = (pdir / "final.mp4").is_file()
            pkg_path = pdir / "product_package.zip"
            pkg_exists = pkg_path.is_file()
            pkg_sha = _sha256_file(pkg_path) if pkg_exists else None
            from muse.video_production_templates import compute_video_delivery_status

            qa_review_summary = compute_video_delivery_status(pdir)
            pkg_download_allowed = pkg_exists and qa_review_summary["overall_status"] not in {
                "QA_FAILED",
                "HUMAN_REVIEW_REJECTED",
            }
            runs.append({
                "video_id": pdir.name,
                "plan_id": pdir.name,
                "topic": plan_data.get("topic"),
                "platform": plan_data.get("platform"),
                "created_at": plan_data.get("created_at") or datetime.fromtimestamp(
                    pdir.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
                "version_count": 1 + len(reworks),
                "duration_seconds": compose.get("duration_seconds") or qa.get("duration_seconds"),
                "scene_count": compose.get("scene_count") or len(shots),
                "width": width,
                "height": height,
                "fps": fps,
                "shot_source_requested": compose.get("shot_source_requested"),
                "template_id": plan_data.get("template_id"),
                "provenance_summary": compose.get("provenance_summary"),
                "shot_consistency": compose.get("shot_consistency"),
                "scene_sources": scene_sources,
                "shots": shots,
                "final_mp4_sha256": compose.get("final_mp4_sha256"),
                "product_package_ready": pkg_download_allowed,
                "product_package_sha256": pkg_sha if pkg_download_allowed else None,
                "package_download_url": (
                    f"/api/v1/commander/video-media?plan_id={pdir.name}&artifact=package&download=1"
                    if pkg_download_allowed
                    else None
                ),
                "qa_passed": qa_review_summary["qa_status"] == "QA_PASSED",
                "qa_warnings": qa.get("warnings") or [],
                "qa_review_summary": qa_review_summary,
                "preview_url": f"/api/v1/commander/video-media?plan_id={pdir.name}&version=0" if orig_exists else None,
                "download_url": (
                    f"/api/v1/commander/video-media?plan_id={pdir.name}&version=0&download=1" if orig_exists else None
                ),
                "rework_versions": reworks,
            })

    from muse.gpu_resources import inspect_shared_vram_state
    from muse.video_production_templates import list_video_production_templates

    vram_coordination = inspect_shared_vram_state(
        ws,
        comfyui_endpoint=comfyui_endpoint,
        comfyui_probe=probe,
        vram_total_bytes=vram_total if isinstance(vram_total, int) else None,
        vram_free_bytes=vram_free if isinstance(vram_free, int) else None,
    )

    return {
        "probed_at": probe.get("probed_at") or datetime.now(timezone.utc).isoformat(),
        "comfyui": probe,
        "gpu": gpu_summary,
        "vram_coordination": vram_coordination,
        "wan21_tiers": tier_matrix,
        "available_templates": list_video_production_templates(),
        "video_runs": runs,
    }


if __name__ == "__main__":
    raise SystemExit(main())
