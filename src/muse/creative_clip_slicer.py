"""Long-form video & series compilation highlight slicer into vertical 9:16 Shorts/Reels/Douyin clips.

Supports three highlight boundary strategies:
1. Chapter timestamps (`SERIES_CHAPTERS.txt` / `chapters.txt`)
2. Subtitle hook-density windows (`subtitles.srt` — never splits mid-cue, rebases clip SRT to 00:00:00,000)
3. Evenly spaced energetic windows across video duration

Renders crisp cinema-blur 720x1280 (9:16) or 1280x720 (16:9) MP4 slices with h264_amf hardware-first
encoding (libx264 fallback), hero-frame covers, full decode verification, and SHA256SUMS.txt.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file

_CHAPTER_LINE_RE = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\s+(.+?)\s*$")
_SRT_CUE_RE = re.compile(
    r"(\d+)\s*\r?\n(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*\r?\n(.*?)(?=\r?\n\r?\n|\Z)",
    re.DOTALL,
)
_HOOK_HINT_RE = re.compile(r"(?:\d+|坑|誤區|误区|提速|實測|实测|點樣|点样|怎麼|怎么|秘密|關鍵|关键|搞掂|搞定|雙倍|双倍|？|\?)")


def _resolve_bin(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for base in (r"D:\ffmpeg\bin", r"C:\ffmpeg\bin"):
        cand = os.path.join(base, f"{name}.exe")
        if os.path.isfile(cand):
            return cand
    return None


def _probe_video(mp4_path: Path, ffprobe: str | None) -> dict[str, Any]:
    if not mp4_path.is_file():
        raise FileNotFoundError(f"Video file not found: {mp4_path}")
    if not ffprobe:
        return {"duration": 60.0, "width": 1280, "height": 720}
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height:format=duration",
            "-of", "json",
            str(mp4_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return {"duration": 60.0, "width": 1280, "height": 720}
    payload = json.loads(res.stdout or "{}")
    st = (payload.get("streams") or [{}])[0]
    dur = float((payload.get("format") or {}).get("duration") or 60.0)
    return {
        "duration": max(1.0, round(dur, 2)),
        "width": int(st.get("width") or 1280),
        "height": int(st.get("height") or 720),
    }


def _parse_chapters(chapters_path: Path | None, total_duration: float) -> list[dict[str, Any]]:
    if chapters_path is None or not chapters_path.is_file():
        return []
    raw_marks: list[tuple[float, str]] = []
    for line in chapters_path.read_text(encoding="utf-8-sig").splitlines():
        m = _CHAPTER_LINE_RE.match(line)
        if not m:
            continue
        hh = int(m.group(1) or 0)
        mm = int(m.group(2))
        ss = int(m.group(3))
        ts = float(hh * 3600 + mm * 60 + ss)
        if ts < total_duration - 1.0:
            raw_marks.append((ts, m.group(4).strip()))
    raw_marks.sort(key=lambda item: item[0])
    chapters: list[dict[str, Any]] = []
    for idx, (start_t, title) in enumerate(raw_marks):
        end_t = raw_marks[idx + 1][0] if idx + 1 < len(raw_marks) else total_duration
        if end_t - start_t >= 2.0:
            chapters.append({"start": start_t, "end": end_t, "title": title})
    return chapters


def _parse_srt(srt_path: Path | None) -> list[dict[str, Any]]:
    if srt_path is None or not srt_path.is_file():
        return []
    cues: list[dict[str, Any]] = []
    for m in _SRT_CUE_RE.finditer(srt_path.read_text(encoding="utf-8-sig").strip()):
        start = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4)) + int(m.group(5)) / 1000.0
        end = int(m.group(6)) * 3600 + int(m.group(7)) * 60 + int(m.group(8)) + int(m.group(9)) / 1000.0
        txt = m.group(10).strip()
        if end > start and txt:
            cues.append({"start": round(start, 3), "end": round(end, 3), "text": txt})
    return cues


def _fmt_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    hrs, rem = divmod(ms_total, 3600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _write_shifted_srt(cues: list[dict[str, Any]], start_sec: float, end_sec: float, out_path: Path) -> int:
    blocks: list[str] = []
    idx = 0
    for c in cues:
        if c["end"] <= start_sec + 0.05 or c["start"] >= end_sec - 0.05:
            continue
        ns = max(0.0, c["start"] - start_sec)
        ne = min(end_sec - start_sec, c["end"] - start_sec)
        if ne <= ns + 0.05:
            continue
        idx += 1
        blocks.append(f"{idx}\n{_fmt_srt_ts(ns)} --> {_fmt_srt_ts(ne)}\n{c['text']}")
    if blocks:
        out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return idx


def plan_highlight_slices(
    video_path: str | Path,
    *,
    srt_path: str | Path | None = None,
    chapters_path: str | Path | None = None,
    count: int = 3,
    min_sec: float = 8.0,
    max_sec: float = 30.0,
) -> dict[str, Any]:
    """Plan non-overlapping highlight slice windows from chapters, SRT hook density, or duration spacing."""
    vid = Path(video_path).resolve()
    ffprobe = _resolve_bin("ffprobe")
    meta = _probe_video(vid, ffprobe)
    total_dur = float(meta["duration"])
    target_n = max(1, min(10, int(count)))
    eff_min = max(2.0, min(float(min_sec), total_dur))
    eff_max = max(eff_min, min(float(max_sec), total_dur))

    chap_p = Path(chapters_path) if chapters_path else None
    srt_p = Path(srt_path) if srt_path else None
    chapters = _parse_chapters(chap_p, total_dur)
    cues = _parse_srt(srt_p)

    slices: list[dict[str, Any]] = []
    strategy = "duration_windows"

    if chapters:
        strategy = "chapter_aligned"
        for idx, ch in enumerate(chapters[:target_n], start=1):
            st = round(ch["start"], 2)
            en = round(min(ch["end"], st + eff_max), 2)
            if en - st < 2.0:
                continue
            slices.append({
                "clip_index": idx,
                "start_sec": st,
                "end_sec": en,
                "duration_sec": round(en - st, 2),
                "title": ch["title"],
                "hook_score": 88,
            })
    elif cues:
        strategy = "srt_hook_windows"
        candidates: list[tuple[float, float, float, str]] = []
        for i in range(len(cues)):
            st = cues[i]["start"]
            texts: list[str] = []
            en = cues[i]["end"]
            for j in range(i, len(cues)):
                if cues[j]["end"] - st > eff_max:
                    break
                en = cues[j]["end"]
                texts.append(cues[j]["text"])
                if en - st >= eff_min:
                    joined = " ".join(texts)
                    hits = len(_HOOK_HINT_RE.findall(joined))
                    score = 60.0 + hits * 12.0 + min(15.0, len(joined) / 10.0)
                    candidates.append((round(score, 1), st, en, cues[i]["text"][:28]))
                    break
        candidates.sort(key=lambda item: (-item[0], item[1]))
        chosen: list[tuple[float, float, float, str]] = []
        for cand in candidates:
            _, st, en, _ = cand
            if all(en <= c[1] + 0.5 or st >= c[2] - 0.5 for c in chosen):
                chosen.append(cand)
            if len(chosen) >= target_n:
                break
        chosen.sort(key=lambda item: item[1])
        for idx, (score, st, en, title) in enumerate(chosen, start=1):
            slices.append({
                "clip_index": idx,
                "start_sec": round(st, 2),
                "end_sec": round(en, 2),
                "duration_sec": round(en - st, 2),
                "title": title or f"高光切片 #{idx}",
                "hook_score": min(100, int(round(score))),
            })

    if not slices:
        strategy = "duration_windows"
        seg_len = min(eff_max, max(2.0, total_dur / target_n))
        stride = max(seg_len, (total_dur - seg_len) / max(1, target_n - 1)) if target_n > 1 else 0.0
        for idx in range(1, target_n + 1):
            st = round(min(max(0.0, (idx - 1) * stride), max(0.0, total_dur - seg_len)), 2)
            en = round(min(total_dur, st + seg_len), 2)
            if en - st < 1.5:
                continue
            slices.append({
                "clip_index": idx,
                "start_sec": st,
                "end_sec": en,
                "duration_sec": round(en - st, 2),
                "title": f"{vid.stem} 高光切片 #{idx}",
                "hook_score": 80,
            })

    return {
        "source_video": str(vid),
        "source_duration_sec": total_dur,
        "source_resolution": f"{meta['width']}x{meta['height']}",
        "strategy": strategy,
        "clips_planned": len(slices),
        "clips": slices,
    }


def slice_video_into_shorts(
    video_path: str | Path,
    output_dir: str | Path,
    *,
    srt_path: str | Path | None = None,
    chapters_path: str | Path | None = None,
    count: int = 3,
    aspect: str = "9:16",
    min_sec: float = 8.0,
    max_sec: float = 30.0,
    generate_covers: bool = True,
    cover_theme: str = "obsidian_gold",
    brand_tag: str = "MUSE STUDIO",
) -> dict[str, Any]:
    """Slice a long-form video into ready-to-post vertical 9:16 or horizontal 16:9 clips with covers & SHA256SUMS."""
    vid = Path(video_path).resolve()
    out_root = Path(output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    ffmpeg = _resolve_bin("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for video slicing")

    plan = plan_highlight_slices(
        vid,
        srt_path=srt_path,
        chapters_path=chapters_path,
        count=count,
        min_sec=min_sec,
        max_sec=max_sec,
    )
    cues = _parse_srt(Path(srt_path)) if srt_path else []
    is_portrait = str(aspect or "9:16").strip() in {"9:16", "portrait", "vertical"}
    out_w, out_h = (720, 1280) if is_portrait else (1280, 720)

    rendered_clips: list[dict[str, Any]] = []
    checksum_lines: list[str] = []

    for clip in plan["clips"]:
        idx = int(clip["clip_index"])
        st = float(clip["start_sec"])
        dur = float(clip["duration_sec"])
        out_mp4 = out_root / f"clip_{idx:02d}.mp4"

        if is_portrait:
            # Cinema-blur vertical framing preserves full 16:9 content inside 9:16 canvas with zero awkward cropping
            fc = (
                f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},gblur=sigma=18,eq=brightness=-0.12[bg];"
                f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps=24,format=yuv420p[vout]"
            )
        else:
            fc = (
                f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,"
                f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:color=0x0c0f16,fps=24,format=yuv420p[vout]"
            )

        used_encoder = "h264_amf"
        amf_cmd = [
            ffmpeg, "-y", "-ss", f"{st:.2f}", "-t", f"{dur:.2f}", "-i", str(vid),
            "-filter_complex", fc, "-map", "[vout]", "-map", "0:a?",
            "-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "22", "-qp_p", "24",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
        ]
        res = subprocess.run(amf_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
            used_encoder = "libx264"
            x264_cmd = [
                ffmpeg, "-y", "-ss", f"{st:.2f}", "-t", f"{dur:.2f}", "-i", str(vid),
                "-filter_complex", fc, "-map", "[vout]", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_mp4),
            ]
            subprocess.run(x264_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        dec = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(out_mp4), "-f", "null", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        full_decode_ok = dec.returncode == 0 and not dec.stderr.strip()
        mp4_sha = _sha256_file(out_mp4)
        checksum_lines.append(f"{mp4_sha}  {out_mp4.name}")

        clip_srt_name: str | None = None
        clip_srt_cues = 0
        if cues:
            srt_out = out_root / f"clip_{idx:02d}.srt"
            clip_srt_cues = _write_shifted_srt(cues, st, float(clip["end_sec"]), srt_out)
            if clip_srt_cues > 0 and srt_out.is_file():
                clip_srt_name = srt_out.name
                checksum_lines.append(f"{_sha256_file(srt_out)}  {srt_out.name}")

        cover_name: str | None = None
        if generate_covers:
            from muse.creative_cover_studio import render_editorial_cover, select_best_hero_frame

            hero_tmp = out_root / f"._hero_clip_{idx:02d}.jpg"
            try:
                hero, _ = select_best_hero_frame(out_mp4, hero_tmp, ffmpeg_path=ffmpeg)
                cov_path = out_root / f"clip_{idx:02d}_cover.jpg"
                render_editorial_cover(
                    title=str(clip["title"]),
                    output_path=cov_path,
                    aspect="9:16" if is_portrait else "16:9",
                    brand_tag=brand_tag,
                    badge=f"高光 #{idx:02d}",
                    background_image=hero,
                    theme=cover_theme,
                )
                cover_name = cov_path.name
                checksum_lines.append(f"{_sha256_file(cov_path)}  {cov_path.name}")
            finally:
                hero_tmp.unlink(missing_ok=True)

        rendered_clips.append({
            **clip,
            "file": out_mp4.name,
            "aspect": "9:16" if is_portrait else "16:9",
            "width": out_w,
            "height": out_h,
            "bytes": out_mp4.stat().st_size,
            "sha256": mp4_sha,
            "used_encoder": used_encoder,
            "full_decode_ok": full_decode_ok,
            "srt_file": clip_srt_name,
            "srt_cues": clip_srt_cues,
            "cover_file": cover_name,
        })

    md_lines = [
        f"# 高光自动切片交付报告：{vid.name}",
        "",
        f"- **切片策略**：`{plan['strategy']}`｜**目标画幅**：`{'9:16' if is_portrait else '16:9'}`（{out_w}x{out_h}）｜**总片数**：{len(rendered_clips)}",
        "",
        "| 切片 | 时间段 | 时长 | 标题 | 编码器 | 解码自检 | 封面 |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in rendered_clips:
        md_lines.append(
            f"| `{c['file']}` | `{c['start_sec']:.1f}s - {c['end_sec']:.1f}s` | {c['duration_sec']:.1f}s | {c['title']} | `{c['used_encoder']}` | {'PASS' if c['full_decode_ok'] else 'CHECK'} | `{c['cover_file'] or '-'}` |"
        )
    summary_md = out_root / "SLICE_SUMMARY.md"
    summary_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(summary_md)}  {summary_md.name}")

    manifest = {
        "sliced_at": datetime.now(timezone.utc).isoformat(),
        "source_video": str(vid),
        "strategy": plan["strategy"],
        "aspect": "9:16" if is_portrait else "16:9",
        "clips_count": len(rendered_clips),
        "all_decode_ok": all(bool(c["full_decode_ok"]) for c in rendered_clips),
        "summary_md": summary_md.name,
        "clips": rendered_clips,
    }
    man_path = out_root / "slices_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    manifest["sha256sums_file"] = sums_path.name
    return manifest
