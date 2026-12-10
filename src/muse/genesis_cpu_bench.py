"""Module entry point for Muse's sanitized pure-CPU benchmark workload.

Allows `python -m muse.genesis_cpu_bench` to run from `src/` so `fast-anything`
can import `muse.*` directly from the app's folder without touching `scripts/`.
"""
from __future__ import annotations

import json
import math
import time
from typing import Any

from muse.video_hyperfusion_engine import (
    build_cinematic_ass_subtitles,
    detect_adaptive_scene_cuts,
    split_cjk_balanced_lines,
)

_SYNTHETIC_LINES = (
    "这是一段用于性能剖析的脱敏合成字幕文本，包含中文标点、English tokens 与数字 2026！",
    "在九比十六竖屏场景下，算法需要平衡双行视觉宽度并避免孤立标点悬挂。",
    "Fast deterministic scene-cut detection prevents false triggers during smooth pans.",
    "《合成测试》：保持纯数据输入、无磁盘写入、可重复验证的基线基准负载。",
)


def _build_synthetic_segments(count: int) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    t = 0.0
    for i in range(count):
        dur = 1.6 + (i % 5) * 0.25
        segments.append({
            "start": round(t, 3),
            "end": round(t + dur, 3),
            "text": _SYNTHETIC_LINES[i % len(_SYNTHETIC_LINES)],
        })
        t += dur + 0.08
    return segments


def _build_synthetic_frame_scores(frames: int) -> list[float]:
    scores: list[float] = []
    for i in range(frames):
        base = 2.5 + 1.8 * math.sin(i * 0.07) + 0.9 * math.cos(i * 0.19)
        if i > 0 and i % 180 == 0:
            base += 28.5
        scores.append(round(max(0.0, base), 4))
    return scores


def run_bench(*, subtitle_iters: int = 80, frames: int = 72000) -> dict[str, Any]:
    segments = _build_synthetic_segments(120)
    scores = _build_synthetic_frame_scores(frames)

    t0 = time.perf_counter()
    split_total = 0
    for _ in range(subtitle_iters):
        for seg in segments:
            split_total += len(split_cjk_balanced_lines(seg["text"], max_units_per_line=13.5))
    t1 = time.perf_counter()

    ass_chars = 0
    for _ in range(max(1, subtitle_iters // 4)):
        ass_chars += len(build_cinematic_ass_subtitles(segments, width=1080, height=1920))
    t2 = time.perf_counter()

    cuts = detect_adaptive_scene_cuts(scores, fps=24.0, window_width=5)
    t3 = time.perf_counter()

    return {
        "split_cjk_ms": round((t1 - t0) * 1000.0, 2),
        "build_ass_ms": round((t2 - t1) * 1000.0, 2),
        "scene_cuts_ms": round((t3 - t2) * 1000.0, 2),
        "total_ms": round((t3 - t0) * 1000.0, 2),
        "split_lines_count": split_total,
        "ass_chars": ass_chars,
        "cuts_detected": len(cuts),
    }


if __name__ == "__main__":
    print(json.dumps(run_bench(), ensure_ascii=False))
