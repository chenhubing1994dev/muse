"""Podcastfy-inspired dual-speaker (Host / Guest) podcast script & TTS job planner."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


def build_dual_speaker_podcast_script(
    brief: Mapping[str, Any],
    *,
    mode: str = "short",
    host_voice: str = "zh_host_warm",
    guest_voice: str = "zh_guest_calm",
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a natural Host/Guest conversation script & local TTS synthesis queue."""
    topic = str(brief.get("topic") or "实用效率方法").strip()
    perspectives = list(brief.get("perspectives") or [])
    p_map = {str(p.get("role")): p for p in perspectives if isinstance(p, Mapping)}
    is_deep = str(mode or "short").strip().lower() in ("long", "deep")

    turns = [
        {"speaker": "Host", "voice": host_voice, "pause_ms": 320, "chapter": "开场破冰", "text": f"欢迎回来！今天我们聊一个非常现实的话题：{topic}。"},
        {"speaker": "Guest", "voice": guest_voice, "pause_ms": 360, "chapter": "开场破冰", "text": f"对，很多人一上来就想做到完美，其实切入点很简单：{brief.get('hook_angle', '先把最小闭环跑起来')}。"},
        {"speaker": "Host", "voice": host_voice, "pause_ms": 280, "chapter": "误区拆解", "text": p_map.get("skeptic", {}).get("question", "为什么大部分人会半途而废？")},
        {"speaker": "Guest", "voice": guest_voice, "pause_ms": 420, "chapter": "误区拆解", "text": p_map.get("skeptic", {}).get("takeaway", "最大卡点是目标过重、步骤太多、缺乏即时反馈。")},
        {"speaker": "Host", "voice": host_voice, "pause_ms": 300, "chapter": "实战动作", "text": p_map.get("execution", {}).get("question", "如果今天只花 10 分钟，第一步怎么做？")},
        {"speaker": "Guest", "voice": guest_voice, "pause_ms": 450, "chapter": "实战动作", "text": p_map.get("execution", {}).get("takeaway", "先定单一目标，用最小版本跑完一次，再把过程沉淀成模板。")},
    ]
    if is_deep:
        turns.extend([
            {"speaker": "Host", "voice": host_voice, "pause_ms": 320, "chapter": "价值延伸", "text": p_map.get("buyer", {}).get("question", "这件事最直接的收益是什么？")},
            {"speaker": "Guest", "voice": guest_voice, "pause_ms": 400, "chapter": "价值延伸", "text": p_map.get("buyer", {}).get("takeaway", "核心是把重复劳动变成可复用的清单与模板。")},
        ])
    turns.append({"speaker": "Host", "voice": host_voice, "pause_ms": 500, "chapter": "收尾", "text": f"好了，这一期关于「{topic}」的拆解就到这里，建议收藏清单照着跑一遍。我们下期见。"})

    cursor = 0.0
    timeline_turns: list[dict[str, Any]] = []
    tts_jobs: list[dict[str, Any]] = []
    for idx, turn in enumerate(turns, start=1):
        est_dur = max(1.8, round(len(turn["text"]) / 4.2, 2))
        entry = {
            "turn_index": idx,
            "start_seconds": round(cursor, 2),
            "estimated_duration_seconds": est_dur,
            **turn,
        }
        timeline_turns.append(entry)
        tts_jobs.append({
            "job_id": f"pod_{idx:02d}",
            "speaker": turn["speaker"],
            "voice_preset": turn["voice"],
            "text": turn["text"],
            "pause_after_ms": turn["pause_ms"],
            "engine_hint": "cosyvoice3_or_local_tts",
            "status": "script_ready_no_tts_invoked",
        })
        cursor += est_dur + (turn["pause_ms"] / 1000.0)

    result = {
        "schema": "muse.podcast_script.v1",
        "topic": topic,
        "mode": "deep" if is_deep else "short",
        "estimated_total_seconds": round(cursor, 2),
        "turns": timeline_turns,
        "tts_jobs": tts_jobs,
    }
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
