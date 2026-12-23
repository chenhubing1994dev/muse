"""Multi-platform dual-cover generator & honest session/publish manifest orchestrator.

Inspired by social-auto-upload / self-media-uper patterns:
- Produces real 3:4 portrait and 4:3 landscape covers via Pillow (center safe-crop + Atelier title bar).
- Evaluates local cookie/session freshness honestly: ``ready`` | ``needs_qr_login`` | ``cookie_expired``.
- Never fabricates published success; emits ``publish-manifest.json`` for controlled upload.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

DEFAULT_PLATFORMS: tuple[str, ...] = (
    "douyin",
    "shipinhao",
    "bilibili",
    "xiaohongshu",
    "kuaishou",
    "youtube_shorts",
)

_COOKIE_FILENAME_MAP: dict[str, tuple[str, ...]] = {
    "douyin": ("douyin.json", "douyin_cookies.json", "cookies_douyin.json"),
    "shipinhao": ("shipinhao.json", "wechat_channels.json", "channels.json"),
    "bilibili": ("bilibili.json", "bili_cookies.json", "cookies_bilibili.json"),
    "xiaohongshu": ("xiaohongshu.json", "xhs.json", "cookies_xhs.json"),
    "kuaishou": ("kuaishou.json", "ks.json", "cookies_kuaishou.json"),
    "youtube_shorts": ("youtube.json", "youtube_shorts.json", "google_cookies.json"),
}


def _center_crop_resize(img: Any, target_w: int, target_h: int) -> Any:
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / max(1, src_h)
    if src_ratio > target_ratio:
        new_w = int(round(src_h * target_ratio))
        left = max(0, (src_w - new_w) // 2)
        box = (left, 0, left + new_w, src_h)
    else:
        new_h = int(round(src_w / target_ratio))
        top = max(0, (src_h - new_h) // 2)
        box = (0, top, src_w, top + new_h)
    from PIL import Image
    return img.crop(box).resize((target_w, target_h), Image.Resampling.LANCZOS)


def generate_dual_covers(
    source_path: str | Path,
    out_dir: str | Path,
    *,
    title: str = "",
    subtitle: str = "",
    color_grade: str = "obsidian_gold",
    ffmpeg_path: str = "ffmpeg",
) -> dict[str, Any]:
    """Generate real 3:4 (1080x1440) and 4:3 (1440x1080) cover images from an image or MP4."""
    src = Path(source_path)
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    if not src.is_file():
        return {"status": "missing_source", "covers": {}, "spec_only": True}

    extracted_tmp: Path | None = None
    img_path = src
    if src.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}:
        extracted_tmp = target / ".cover_src_frame.png"
        proc = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.5", "-i", str(src), "-frames:v", "1", str(extracted_tmp)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or not extracted_tmp.is_file():
            return {"status": "extract_failed", "covers": {}, "spec_only": True}
        img_path = extracted_tmp

    try:
        from PIL import Image, ImageDraw
    except Exception:
        return {
            "status": "pillow_unavailable",
            "spec_only": True,
            "covers": {
                "vertical_3x4": {"width": 1080, "height": 1440, "path": None},
                "horizontal_4x3": {"width": 1440, "height": 1080, "path": None},
            },
        }

    accent = (232, 200, 122) if color_grade == "obsidian_gold" else (183, 201, 222)
    covers: dict[str, Any] = {}
    try:
        with Image.open(img_path) as raw:
            base = raw.convert("RGB")
            for key, (tw, th, fname) in (
                ("vertical_3x4", (1080, 1440, "cover_3x4.jpg")),
                ("horizontal_4x3", (1440, 1080, "cover_4x3.jpg")),
            ):
                canvas = _center_crop_resize(base, tw, th)
                draw = ImageDraw.Draw(canvas, "RGBA")
                bar_h = int(th * 0.22)
                draw.rectangle([(0, th - bar_h), (tw, th)], fill=(8, 10, 16, 178))
                draw.rectangle([(0, th - bar_h), (tw, th - bar_h + 4)], fill=(*accent, 220))
                if title:
                    draw.text((48, th - bar_h + 36), title[:24], fill=(244, 239, 227, 255))
                if subtitle:
                    draw.text((48, th - bar_h + 88), subtitle[:32], fill=(*accent, 235))
                out_file = target / fname
                canvas.save(out_file, format="JPEG", quality=92)
                covers[key] = {
                    "width": tw,
                    "height": th,
                    "path": str(out_file),
                    "bytes": out_file.stat().st_size,
                }
        return {"status": "generated", "spec_only": False, "covers": covers}
    finally:
        if extracted_tmp is not None and extracted_tmp.is_file():
            try:
                extracted_tmp.unlink()
            except OSError:
                pass


def evaluate_platform_session_state(
    cookies_dir: str | Path,
    *,
    platforms: Sequence[str] | None = None,
    max_age_days: float = 14.0,
    now_ts: float | None = None,
) -> dict[str, dict[str, Any]]:
    """Inspect local cookie files and return honest readiness states per platform."""
    root = Path(cookies_dir)
    now = float(now_ts) if now_ts is not None else time.time()
    max_age_sec = max(1.0, float(max_age_days)) * 86400.0
    result: dict[str, dict[str, Any]] = {}

    for plat in (platforms or DEFAULT_PLATFORMS):
        key = str(plat).strip().lower()
        found: Path | None = None
        for cand_name in _COOKIE_FILENAME_MAP.get(key, (f"{key}.json",)):
            p = root / cand_name
            if p.is_file() and p.stat().st_size > 2:
                found = p
                break
        if found is None:
            result[key] = {"status": "needs_qr_login", "cookie_file": None, "age_days": None}
            continue
        age_sec = max(0.0, now - found.stat().st_mtime)
        age_days = round(age_sec / 86400.0, 2)
        if age_sec > max_age_sec:
            result[key] = {"status": "cookie_expired", "cookie_file": str(found), "age_days": age_days}
        else:
            result[key] = {"status": "ready", "cookie_file": str(found), "age_days": age_days}
    return result


def build_publish_manifest(
    distribution_pack: Mapping[str, Any],
    *,
    video_path: str | Path,
    covers: Mapping[str, Any] | None = None,
    session_states: Mapping[str, Mapping[str, Any]] | None = None,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Assemble ``publish-manifest.json`` without claiming any platform upload succeeded."""
    channels = list(distribution_pack.get("channels") or []) if isinstance(distribution_pack, Mapping) else []
    states = dict(session_states or {})
    tasks: list[dict[str, Any]] = []
    for ch in channels:
        if not isinstance(ch, Mapping):
            continue
        cid = str(ch.get("id") or "")
        sess_key = "shipinhao" if cid == "wechat_channels" else cid
        st = dict(states.get(sess_key) or {"status": "needs_qr_login", "cookie_file": None})
        tasks.append({
            "platform_id": sess_key,
            "platform": ch.get("platform", sess_key),
            "title": ch.get("title", ""),
            "tags": list(ch.get("tags") or []),
            "pinned_comment": ch.get("pinned_comment", ""),
            "cta": ch.get("cta", ""),
            "session_status": st.get("status", "needs_qr_login"),
            "publish_status": "queued" if st.get("status") == "ready" else "blocked_login_required",
        })

    manifest = {
        "schema": "muse.publish_manifest.v1",
        "video_path": str(video_path),
        "covers": dict(covers or {}),
        "ready_count": sum(1 for t in tasks if t["session_status"] == "ready"),
        "blocked_count": sum(1 for t in tasks if t["session_status"] != "ready"),
        "tasks": tasks,
    }
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
