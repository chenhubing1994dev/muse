"""OpenShorts / OpenClipper-style offline viral 9:16 clip window planner.

Scores timestamped transcript segments using hook cues, numeric/metric density,
and the Rust-accelerated ``find_energy_peak_windows_fast()`` audio envelope kernel.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

_HOOK_CUES: tuple[str, ...] = (
    "其实", "核心", "关键", "秘诀", "最容易", "别再", "只要", "对比", "复利", "破局", "坑", "步骤", "法则",
)
_METRIC_RE = re.compile(r"\d+(?:\.\d+)?(?:%|倍|万|亿|分钟|小时|天|步|个|条|元|秒)?")


def plan_viral_clips(
    segments: Sequence[Mapping[str, Any]],
    *,
    rms_dbfs: Sequence[float] | None = None,
    window_seconds: float = 0.1,
    target_min_sec: float = 12.0,
    target_max_sec: float = 45.0,
    top_k: int = 5,
) -> dict[str, Any]:
    """Select top-K non-overlapping short-video highlight windows offline."""
    if not segments:
        return {"schema": "muse.viral_clips.v1", "clips": [], "energy_backend": "none"}

    energy_backend = "none"
    peak_ranges: list[tuple[float, float, float]] = []
    if rms_dbfs:
        from muse.native_dsp import find_energy_peak_windows_fast

        win_len = max(1, int(round(max(3.0, target_min_sec) / max(0.01, float(window_seconds)))))
        win_len = min(win_len, len(rms_dbfs))
        res = find_energy_peak_windows_fast(list(rms_dbfs), win_len, top_k=max(3, top_k * 2))
        energy_backend = str(res.get("backend") or "python")
        for w in res.get("windows") or []:
            s_t = float(w["start_idx"]) * window_seconds
            e_t = float(w["end_idx"]) * window_seconds
            peak_ranges.append((s_t, e_t, float(w["score"])))

    candidates: list[dict[str, Any]] = []
    n = len(segments)
    for i in range(n):
        start = float(segments[i].get("start") or 0.0)
        end = start
        texts: list[str] = []
        j = i
        while j < n:
            seg_end = float(segments[j].get("end") or start + 3.0)
            if texts and (seg_end - start) > target_max_sec:
                break
            end = seg_end
            texts.append(str(segments[j].get("text") or "").strip())
            j += 1
            if (end - start) >= target_min_sec:
                break
        dur = max(0.5, round(end - start, 3))
        if dur < min(target_min_sec, 4.0) and n > 1:
            continue

        joined = " ".join(t for t in texts if t)
        hook_hits = [cue for cue in _HOOK_CUES if cue in joined]
        metrics = list(dict.fromkeys(_METRIC_RE.findall(joined)))[:3]
        text_score = min(45.0, len(hook_hits) * 10.0 + len(metrics) * 8.0)

        audio_score = 0.0
        for p_s, p_e, p_sc in peak_ranges:
            overlap = min(end, p_e) - max(start, p_s)
            if overlap > 0:
                audio_score = max(audio_score, p_sc * 0.55)

        total_score = round(min(100.0, 20.0 + text_score + audio_score), 2)
        reasons = []
        if hook_hits:
            reasons.append(f"钩子词:{'/'.join(hook_hits[:2])}")
        if metrics:
            reasons.append(f"数字锚点:{'/'.join(metrics[:2])}")
        if audio_score > 0:
            reasons.append("音频能量峰值")

        candidates.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": dur,
            "score": total_score,
            "hook_reason": " · ".join(reasons) if reasons else "完整语义段落",
            "emphasis_tokens": metrics,
            "text_preview": joined[:80],
        })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in candidates:
        if len(selected) >= top_k:
            break
        if any(min(cand["end"], s["end"]) - max(cand["start"], s["start"]) > 0.5 for s in selected):
            continue
        selected.append(cand)
    selected.sort(key=lambda c: c["start"])
    return {
        "schema": "muse.viral_clips.v1",
        "clips": selected,
        "energy_backend": energy_backend,
    }
