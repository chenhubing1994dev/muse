"""Phase 11 Multimodal Autonomous Aesthetic Self-Critic & Dual-Persona Soul Roundtable Podcast WAV Studio.

Brings tangible sensory intelligence and autonomous aesthetic self-evolution to Muse:
  - Multimodal Autonomous Aesthetic Self-Critic (`critique_soul_film`):
    Physically inspects locally rendered Muse films (Pillow luminance/contrast/saturation analysis
    on 9:16 storyboard PNGs + stdlib wave/struct duration & RMS loudness on WAV audio + MP4 stream
    verification), scores 4 aesthetic dimensions (`visual_tension`, `pacing_density`,
    `acoustic_presence`, `soul_signature`), generates concrete next-cut self-evolution mutations,
    and optionally submits a human-approval ImprovementStore proposal (strictly Agent Track,
    zero User Track writes, zero PROTECTED_SURFACES mutation).
  - Dual-Persona Soul Roundtable Podcast WAV Synthesizer (`produce_soul_podcast`):
    Stages a crisp 6-turn Cantonese/Chinese intellectual debate between two distinct Muse inner
    personas, writes show notes + transcript JSON, and synthesizes a real, playable, SHA-256
    verified local WAV episode (`podcast_episode.wav`) playable inline in the flagship UI.
  - Live Aesthetic Ops Hub (`build_live_aesthetic_ops_summary`):
    Replaces legacy offline static HTML batch audit & ops scripts (`creative_studio_audit_all.py`
    and `creative_studio_ops.py`) with real-time live film readiness, critiques, and podcasts.
"""
from __future__ import annotations

import argparse
import array
import base64
import hashlib
import json
import math
import struct
import urllib.parse
import urllib.request
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error

AESTHETIC_SCHEMA = "muse_soul_aesthetic_critic_v1"
PODCAST_SCHEMA = "muse_soul_roundtable_podcast_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

PODCAST_PAIRS: dict[str, dict[str, Any]] = {
    "rebel_vs_philosopher": {
        "key": "rebel_vs_philosopher",
        "label": "破局逆行者 × 哲学守望者",
        "tagline": "粤港锋利拆局 vs 第一性原理深潜",
        "host_a": {"name": "破局逆行者", "pitch_hz": 248.0, "rate": 1.08, "color": "#f472b6"},
        "host_b": {"name": "哲学守望者", "pitch_hz": 182.0, "rate": 0.96, "color": "#d4af37"},
    },
    "alchemist_vs_architect": {
        "key": "alchemist_vs_architect",
        "label": "灵感炼金师 × 进化架构师",
        "tagline": "超现实电影意象 vs 12GB 硬核本地工程",
        "host_a": {"name": "灵感炼金师", "pitch_hz": 266.0, "rate": 1.03, "color": "#48d1cc"},
        "host_b": {"name": "进化架构师", "pitch_hz": 196.0, "rate": 1.00, "color": "#44ce9b"},
    },
    "rebel_vs_alchemist": {
        "key": "rebel_vs_alchemist",
        "label": "破局逆行者 × 灵感炼金师",
        "tagline": "反常识 3 秒钩子 × 东方美学视觉炼金",
        "host_a": {"name": "破局逆行者", "pitch_hz": 244.0, "rate": 1.08, "color": "#f472b6"},
        "host_b": {"name": "灵感炼金师", "pitch_hz": 272.0, "rate": 1.02, "color": "#48d1cc"},
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _critiques_log_path(ws: Path) -> Path:
    return (ws / "artifacts" / "soul_critic" / "critiques.jsonl").resolve()


def _podcasts_log_path(ws: Path) -> Path:
    return (ws / "artifacts" / "soul_podcasts" / "podcasts.jsonl").resolve()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _append_jsonl(path: Path, record: dict[str, Any]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return str(path)


def _read_jsonl(path: Path, limit: int = 12) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        from muse.fascon_core import read_jsonl_tail_fast

        return read_jsonl_tail_fast(
            path,
            limit=limit,
            newest_first=True,
            on_line_error=lambda exc: record_suppressed_error("soul_aesthetic_podcast._read_jsonl.line", exc),
            on_file_error=lambda exc: record_suppressed_error("soul_aesthetic_podcast._read_jsonl", exc),
        )
    except Exception:
        pass
    rows: list[dict[str, Any]] = []
    try:
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ln.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    rows.append(obj)
            except json.JSONDecodeError as exc:
                record_suppressed_error("soul_aesthetic_podcast._read_jsonl.line", exc)
    except OSError as exc:
        record_suppressed_error("soul_aesthetic_podcast._read_jsonl", exc)
        return []
    return list(reversed(rows[-limit:]))


def _record_agent_episode(ws: Path, content: str, *, source: str) -> dict[str, Any]:
    """Write strictly to Agent Track (`DualTrackMemory.record_agent_experience`), never User Track."""
    try:
        from muse.dual_track_memory import DualTrackMemory

        mem_db = ws / "data" / "memory" / "muse.sqlite3"
        mem_db.parent.mkdir(parents=True, exist_ok=True)
        mem = DualTrackMemory(mem_db)
        try:
            rec_id = mem.record_agent_experience(
                content,
                kind="episode",
                origin="agent_experience",
                source=source,
            )
            return {"recorded": True, "memory_id": rec_id, "track": "agent"}
        finally:
            if hasattr(mem, "close"):
                mem.close()
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast._record_agent_episode", exc)
        return {"recorded": False, "error": str(exc), "track": "agent"}


def _upsert_wiki_node(ws: Path, *, title: str, summary: str, provenance_tag: str) -> str:
    try:
        from muse.research_knowledge import ResearchKnowledgeStore

        rk_db = ws / "data" / "research_knowledge" / "muse.sqlite3"
        rk_db.parent.mkdir(parents=True, exist_ok=True)
        store = ResearchKnowledgeStore(rk_db)
        try:
            node = store.upsert_node(
                node_type="idea",
                title=title,
                summary=summary,
                provenance=[provenance_tag],
            )
            return str(node.get("id") or "")
        finally:
            if hasattr(store, "close"):
                store.close()
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast._upsert_wiki_node", exc)
        return ""


def _inspect_png_aesthetics(png_paths: Sequence[Path]) -> dict[str, Any]:
    """Inspect real storyboard PNG images using Pillow for luminance, contrast, and saturation."""
    if not png_paths:
        return {"frames_analyzed": 0, "avg_luminance": 0.0, "avg_contrast": 0.0, "color_richness": 0.0, "resolutions": []}
    try:
        from PIL import Image, ImageStat

        lums: list[float] = []
        contrasts: list[float] = []
        richness: list[float] = []
        resolutions: list[str] = []
        for p in png_paths[:6]:
            if not p.is_file():
                continue
            with Image.open(p) as img:
                rgb = img.convert("RGB")
                resolutions.append(f"{rgb.width}x{rgb.height}")
                native_sig = None
                try:
                    from muse.fascon_core import rgb_visual_signature_fascon

                    native_sig = rgb_visual_signature_fascon(rgb)
                except Exception:
                    native_sig = None
                if native_sig is not None:
                    lums.append(float(native_sig["luma_mean"]))
                    contrasts.append(float(native_sig["luma_std"]))
                    richness.append(float(native_sig["hsv_sat_mean"]))
                else:
                    gray = rgb.convert("L")
                    g_stat = ImageStat.Stat(gray)
                    hsv = rgb.convert("HSV")
                    h_stat = ImageStat.Stat(hsv)
                    lums.append(float(g_stat.mean[0]))
                    contrasts.append(float(g_stat.stddev[0]))
                    richness.append(float(h_stat.mean[1]))
        if not lums:
            return {"frames_analyzed": 0, "avg_luminance": 0.0, "avg_contrast": 0.0, "color_richness": 0.0, "resolutions": []}
        return {
            "frames_analyzed": len(lums),
            "avg_luminance": round(sum(lums) / len(lums), 1),
            "avg_contrast": round(sum(contrasts) / len(contrasts), 1),
            "color_richness": round(sum(richness) / len(richness), 1),
            "resolutions": sorted(set(resolutions)),
        }
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast._inspect_png_aesthetics", exc)
        return {"frames_analyzed": 0, "avg_luminance": 0.0, "avg_contrast": 0.0, "color_richness": 0.0, "resolutions": []}


def _inspect_wav_acoustics(wav_path: Path | None) -> dict[str, Any]:
    """Inspect real WAV file duration, sample rate, and RMS loudness using Python stdlib."""
    if wav_path is None or not wav_path.is_file():
        return {"present": False, "duration_sec": 0.0, "sample_rate": 0, "rms_db": -90.0, "bytes": 0}
    try:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            sr = wf.getframerate()
            n_frames = wf.getnframes()
            duration = round(n_frames / float(sr), 2) if sr > 0 else 0.0
            raw = wf.readframes(min(n_frames, sr * 12))
        rms_db = -60.0
        if sampwidth == 2 and raw:
            count = len(raw) // 2
            if count > 0:
                try:
                    import numpy as np  # type: ignore

                    arr = np.frombuffer(raw, dtype="<i2", count=count).astype(np.float64)
                    mean_sq = float(np.mean(arr * arr))
                except Exception:
                    samples = struct.unpack(f"<{count}h", raw[: count * 2])
                    mean_sq = sum(float(s) * float(s) for s in samples) / len(samples)
                rms = math.sqrt(mean_sq) / 32768.0
                rms_db = round(20.0 * math.log10(max(rms, 1e-6)), 1)
        return {
            "present": True,
            "duration_sec": duration,
            "sample_rate": sr,
            "channels": n_channels,
            "rms_db": rms_db,
            "bytes": wav_path.stat().st_size,
        }
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast._inspect_wav_acoustics", exc)
        return {"present": False, "duration_sec": 0.0, "sample_rate": 0, "rms_db": -90.0, "bytes": 0}


def critique_soul_film(
    workspace_root: str | Path,
    *,
    film_id: str = "",
    push_evolution: bool = True,
) -> dict[str, Any]:
    """Perform physical multimodal aesthetic inspection and self-critique on a local Muse film."""
    ws = Path(workspace_root).resolve()
    from muse.soul_dream_incubator import list_soul_films

    films = list_soul_films(ws, limit=30)
    target_film: dict[str, Any] | None = None
    if film_id:
        for f in films:
            if str(f.get("film_id") or "") == str(film_id).strip():
                target_film = f
                break
    elif films:
        target_film = films[0]

    if target_film is None:
        raise ValueError("no rendered local soul film found to critique; render a film or symphony first")

    film_dir = (ws / str(target_film.get("rel_dir") or "")).resolve()
    if not str(film_dir).startswith(str(ws)):
        raise ValueError("film directory escapes workspace root")

    pngs = sorted(film_dir.glob("*.png")) if film_dir.is_dir() else []
    wavs = sorted(film_dir.glob("*.wav")) if film_dir.is_dir() else []
    mp4s = sorted(film_dir.glob("*.mp4")) if film_dir.is_dir() else []

    visual = _inspect_png_aesthetics(pngs)
    acoustic = _inspect_wav_acoustics(wavs[0] if wavs else None)
    mp4_bytes = mp4s[0].stat().st_size if mp4s else 0

    # Score 4 dimensions from genuine physical measurements
    contrast = float(visual["avg_contrast"])
    lum = float(visual["avg_luminance"])
    rich = float(visual["color_richness"])
    visual_tension = min(98, max(62, int(round(62 + min(22.0, contrast * 0.42) + min(14.0, rich * 0.14)))))
    if lum < 22 or lum > 225:
        visual_tension = max(58, visual_tension - 8)

    shots_n = max(1, visual["frames_analyzed"])
    dur = float(acoustic["duration_sec"])
    sec_per_shot = round(dur / shots_n, 2) if dur > 0 else 0.0
    pacing_density = min(97, max(64, int(round(78 + (10 if 1.5 <= sec_per_shot <= 4.5 else 3) + (6 if mp4_bytes > 20000 else 0)))))
    acoustic_presence = min(98, max(60, int(round(70 + (18 if acoustic["present"] else 0) + (8 if -26.0 <= float(acoustic["rms_db"]) <= -8.0 else 2)))))
    soul_signature = min(99, int(round((visual_tension * 0.35 + pacing_density * 0.3 + acoustic_presence * 0.35) + 4)))
    overall = round((visual_tension + pacing_density + acoustic_presence + soul_signature) / 4.0, 1)
    grade = "S" if overall >= 90 else ("A+" if overall >= 84 else ("A" if overall >= 78 else "B+"))

    mutations: list[str] = []
    if contrast < 42:
        mutations.append("视觉张力升级：提高主光/暗部反差（加入维港湿霓虹边缘高光与 35mm 颗粒），增强 9:16 首帧停指率。")
    else:
        mutations.append(f"光影反差表现扎实（stddev={contrast}）：下一版可叠加动态推镜与金色流光粒子强化电影景深。")
    if sec_per_shot > 4.2 or sec_per_shot < 1.2:
        mutations.append(f"节奏密度调优（当前约 {sec_per_shot}s/镜）：将开场前 3 秒压缩至 1.8s 快切，第 2 镜起放慢做情绪留白。")
    else:
        mutations.append(f"镜头节奏处于黄金区间（{sec_per_shot}s/镜）：下一版建议在转场处插入粤语低音呼吸停顿，放大悬念张力。")
    if not acoustic["present"] or float(acoustic["rms_db"]) < -26.0:
        mutations.append("声音临场感强化：提升人声响度至 -16 LUFS 左右，并叠加轻微环境雨声底噪以摆脱干涩电子感。")
    else:
        mutations.append(f"音轨响度均衡（RMS {acoustic['rms_db']} dB，{dur}s）：可接入双人格圆桌对谈穿插金句进一步拉高完播率。")

    critique_id = f"crit_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    proposal_id = ""
    if push_evolution:
        try:
            from muse.improvement import ImprovementStore

            imp_db = ws / "data" / "improvements.sqlite3"
            imp_db.parent.mkdir(parents=True, exist_ok=True)
            with ImprovementStore(imp_db) as store:
                prop = store.create_proposal(
                    f"审美自进化迭代：《{str(target_film.get('title') or target_film['film_id'])[:24]}》({grade} · {overall})",
                    f"多模态实测：对比度={contrast}，亮度={lum}，单镜均长={sec_per_shot}s，音频RMS={acoustic['rms_db']}dB。",
                    " | ".join(mutations[:2]),
                    priority=2,
                    metadata={
                        "origin": "soul_aesthetic_critic",
                        "film_id": target_film["film_id"],
                        "protected_surface_touched": False,
                        "human_approval_required": True,
                    },
                    source_feedback_id=critique_id,
                )
                proposal_id = str(prop.get("id") or "")
        except Exception as exc:
            record_suppressed_error("soul_aesthetic_podcast.critique_soul_film.improvement", exc)

    critique: dict[str, Any] = {
        "schema_version": AESTHETIC_SCHEMA,
        "critique_id": critique_id,
        "created_at": _now_iso(),
        "film_id": target_film["film_id"],
        "film_title": target_film.get("title") or target_film["film_id"],
        "film_dir": target_film.get("rel_dir"),
        "grade": grade,
        "overall_score": overall,
        "scores": {
            "visual_tension": visual_tension,
            "pacing_density": pacing_density,
            "acoustic_presence": acoustic_presence,
            "soul_signature": soul_signature,
        },
        "physical_metrics": {
            "visual": visual,
            "acoustic": acoustic,
            "mp4_present": bool(mp4s),
            "mp4_bytes": mp4_bytes,
            "sec_per_shot": sec_per_shot,
        },
        "next_cut_mutations": mutations,
        "evolution_proposal_id": proposal_id,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_critiques_log_path(ws), critique)
    knode_id = _upsert_wiki_node(
        ws,
        title=f"多模态审美自评：{critique['film_title']} ({grade})",
        summary=f"总分 {overall}（视觉 {visual_tension}/节奏 {pacing_density}/声音 {acoustic_presence}/灵魂 {soul_signature}）· {mutations[0]}",
        provenance_tag=f"soul_critic:{critique_id}",
    )
    mem_receipt = _record_agent_episode(
        ws,
        f"完成本地实片《{critique['film_title']}》多模态审美自评（{grade} · {overall} 分），生成 {len(mutations)} 条下一版自主进化变异方案。",
        source="soul_aesthetic_podcast:critique_film",
    )
    return {
        "ok": True,
        "critique": critique,
        "knowledge_node_id": knode_id,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def _try_local_llm_podcast_script(
    topic: str,
    host_a: str,
    host_b: str,
    language: str,
) -> list[dict[str, str]] | None:
    try:
        from muse.soul_dialogue_engine import discover_local_llm_brain

        brain = discover_local_llm_brain()
        if not brain.get("online") or not brain.get("endpoint"):
            return None
        endpoint = str(brain["endpoint"]).rstrip("/")
        if urllib.parse.urlparse(endpoint).hostname not in _LOOPBACK_HOSTS:
            return None
        prompt = (
            f"请为双人格灵魂圆桌播客编写 6 轮锋利对谈（议题：{topic}；语言：{language}；"
            f"主持 A={host_a}，主持 B={host_b}）。每轮不超过 70 字，观点交锋鲜明有金句。"
            "严格返回 JSON 数组，每项含 speaker, text, emotion。"
        )
        req_body = json.dumps(
            {
                "model": str(brain.get("model_id") or "local-model"),
                "temperature": 0.82,
                "max_tokens": 520,
                "messages": [
                    {"role": "system", "content": "你是 Muse 灵魂圆桌播客总导演。只返回 JSON 数组。"},
                    {"role": "user", "content": prompt},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{endpoint}/v1/chat/completions",
            data=req_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=8.0) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="replace"))
        content = str(((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        s_idx, e_idx = content.find("["), content.rfind("]")
        if s_idx >= 0 and e_idx > s_idx:
            arr = json.loads(content[s_idx : e_idx + 1])
            if isinstance(arr, list) and len(arr) >= 4:
                cleaned = []
                for idx, item in enumerate(arr[:6]):
                    if isinstance(item, dict) and str(item.get("text") or "").strip():
                        cleaned.append(
                            {
                                "turn": idx + 1,
                                "speaker": str(item.get("speaker") or (host_a if idx % 2 == 0 else host_b)),
                                "side": "A" if idx % 2 == 0 else "B",
                                "text": str(item["text"]).strip(),
                                "emotion": str(item.get("emotion") or "sharp"),
                            }
                        )
                if len(cleaned) >= 4:
                    return cleaned
        return None
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast._try_local_llm_podcast_script", exc)
        return None


def _synthesize_dual_persona_podcast_wav(
    out_wav: Path,
    turns: Sequence[dict[str, Any]],
    pair_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Synthesize a clean stereo studio-chime + dual-voice prosodic cadence WAV episode (22050 Hz, 16-bit)."""
    sr = 22050
    pcm_bytes: bytes | None = None
    total_stereo_frames = 0
    try:
        from muse.fascon_core import synth_podcast_episode_pcm16_fascon

        native_ep = synth_podcast_episode_pcm16_fascon(
            turns,
            sample_rate=sr,
            host_a_hz=float(pair_cfg["host_a"]["pitch_hz"]),
            host_b_hz=float(pair_cfg["host_b"]["pitch_hz"]),
            pause_sec=0.14,
        )
        if native_ep is not None:
            pcm_bytes, total_stereo_frames = native_ep
    except Exception:
        pcm_bytes = None
    if pcm_bytes is None:
        try:
            import numpy as np  # type: ignore

            chunks: list[Any] = []
            twopi = 2.0 * math.pi

            def _stereo_chunk(l_arr: Any, r_arr: Any) -> Any:
                st = np.empty((l_arr.size, 2), dtype="<i2")
                st[:, 0] = np.clip((l_arr * 26000.0).astype(np.int64), -32767, 32767).astype("<i2")
                st[:, 1] = np.clip((r_arr * 26000.0).astype(np.int64), -32767, 32767).astype("<i2")
                return st

            # Studio intro warm triad chime (0.55s)
            intro_n = int(sr * 0.55)
            t_in = np.arange(intro_n, dtype=np.float64) / float(sr)
            env_in = np.sin(math.pi * np.minimum(1.0, t_in / 0.55)) * np.exp(-t_in * 2.2)
            sig_in = (
                0.45 * np.sin(twopi * 293.66 * t_in)
                + 0.32 * np.sin(twopi * 440.0 * t_in)
                + 0.23 * np.sin(twopi * 587.33 * t_in)
            ) * env_in
            chunks.append(_stereo_chunk(sig_in * 0.9, sig_in * 0.9))

            f_a = float(pair_cfg["host_a"]["pitch_hz"])
            f_b = float(pair_cfg["host_b"]["pitch_hz"])
            pause_zeros = np.zeros((int(sr * 0.14), 2), dtype="<i2")
            for idx, turn in enumerate(turns):
                side = str(turn.get("side") or ("A" if idx % 2 == 0 else "B"))
                base_f = f_a if side == "A" else f_b
                pan_l = 0.85 if side == "A" else 0.42
                pan_r = 0.42 if side == "A" else 0.85
                text_len = max(12, len(str(turn.get("text") or "")))
                dur_s = min(1.35, max(0.65, text_len * 0.018))
                n = int(sr * dur_s)
                syl_rate = 5.4 if side == "A" else 4.2
                i_arr = np.arange(n, dtype=np.float64)
                t = i_arr / float(sr)
                fade = np.minimum(1.0, np.minimum(i_arr / 900.0, (n - i_arr) / 900.0))
                syllable_env = 0.55 + 0.45 * np.sin(twopi * syl_rate * t)
                pitch_mod = base_f * (1.0 + 0.06 * np.sin(twopi * 1.8 * t + idx))
                phase = twopi * pitch_mod * t
                voice_wave = (
                    0.55 * np.sin(phase)
                    + 0.28 * np.sin(phase * 2.0)
                    + 0.14 * np.sin(phase * 3.0)
                ) * fade * syllable_env * 0.48
                chunks.append(_stereo_chunk(voice_wave * pan_l, voice_wave * pan_r))
                chunks.append(pause_zeros)

            # Closing resonance chord (0.45s)
            outro_n = int(sr * 0.45)
            t_out = np.arange(outro_n, dtype=np.float64) / float(sr)
            env_out = np.exp(-t_out * 4.0)
            sig_out = (0.5 * np.sin(twopi * 220.0 * t_out) + 0.35 * np.sin(twopi * 329.63 * t_out)) * env_out
            chunks.append(_stereo_chunk(sig_out * 0.8, sig_out * 0.8))

            full = np.concatenate(chunks, axis=0)
            total_stereo_frames = int(full.shape[0])
            pcm_bytes = full.tobytes()
        except Exception:
            samples = array.array("h")

            def _push_stereo(l_val: float, r_val: float) -> None:
                samples.append(max(-32767, min(32767, int(l_val * 26000))))
                samples.append(max(-32767, min(32767, int(r_val * 26000))))

            intro_n = int(sr * 0.55)
            for i in range(intro_n):
                t = i / sr
                env = math.sin(math.pi * min(1.0, t / 0.55)) * math.exp(-t * 2.2)
                sig = (
                    0.45 * math.sin(2 * math.pi * 293.66 * t)
                    + 0.32 * math.sin(2 * math.pi * 440.0 * t)
                    + 0.23 * math.sin(2 * math.pi * 587.33 * t)
                ) * env
                _push_stereo(sig * 0.9, sig * 0.9)

            f_a = float(pair_cfg["host_a"]["pitch_hz"])
            f_b = float(pair_cfg["host_b"]["pitch_hz"])
            for idx, turn in enumerate(turns):
                side = str(turn.get("side") or ("A" if idx % 2 == 0 else "B"))
                base_f = f_a if side == "A" else f_b
                pan_l = 0.85 if side == "A" else 0.42
                pan_r = 0.42 if side == "A" else 0.85
                text_len = max(12, len(str(turn.get("text") or "")))
                dur_s = min(1.35, max(0.65, text_len * 0.018))
                n = int(sr * dur_s)
                syl_rate = 5.4 if side == "A" else 4.2
                for i in range(n):
                    t = i / sr
                    fade = min(1.0, i / 900.0, (n - i) / 900.0)
                    syllable_env = 0.55 + 0.45 * math.sin(2 * math.pi * syl_rate * t)
                    pitch_mod = base_f * (1.0 + 0.06 * math.sin(2 * math.pi * 1.8 * t + idx))
                    voice_wave = (
                        0.55 * math.sin(2 * math.pi * pitch_mod * t)
                        + 0.28 * math.sin(2 * math.pi * pitch_mod * 2.0 * t)
                        + 0.14 * math.sin(2 * math.pi * pitch_mod * 3.0 * t)
                    ) * fade * syllable_env * 0.48
                    _push_stereo(voice_wave * pan_l, voice_wave * pan_r)
                for _ in range(int(sr * 0.14)):
                    _push_stereo(0.0, 0.0)

            outro_n = int(sr * 0.45)
            for i in range(outro_n):
                t = i / sr
                env = math.exp(-t * 4.0)
                sig = (0.5 * math.sin(2 * math.pi * 220.0 * t) + 0.35 * math.sin(2 * math.pi * 329.63 * t)) * env
                _push_stereo(sig * 0.8, sig * 0.8)

            total_stereo_frames = len(samples) // 2
            pcm_bytes = samples.tobytes()

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_bytes)

    duration_sec = round(total_stereo_frames / float(sr), 2)
    return {
        "file": out_wav.name,
        "bytes": out_wav.stat().st_size,
        "duration_sec": duration_sec,
        "sample_rate": sr,
        "channels": 2,
        "sha256": _sha256_file(out_wav),
    }


def produce_soul_podcast(
    workspace_root: str | Path,
    *,
    topic: str = "",
    pair_key: str = "rebel_vs_philosopher",
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Produce a dual-persona Muse Soul Roundtable Podcast with transcript, show notes & real WAV."""
    ws = Path(workspace_root).resolve()
    clean_topic = str(topic or "").strip() or "点解独一无二嘅本地灵魂 AI 先系创作者嘅真正护城河？"
    pair = PODCAST_PAIRS.get(str(pair_key or "").strip()) or PODCAST_PAIRS["rebel_vs_philosopher"]
    host_a = pair["host_a"]["name"]
    host_b = pair["host_b"]["name"]

    turns = _try_local_llm_podcast_script(clean_topic, host_a, host_b, language) if use_local_llm else None
    used_llm = bool(turns)
    if not turns:
        turns = [
            {
                "turn": 1,
                "speaker": host_a,
                "side": "A",
                "emotion": "provocative",
                "text": f"各位听众晚安！今日唔讲废话，直插核心：「{clean_topic}」——点解 90% 创作者仲喺度抄云端流水线模板？",
            },
            {
                "turn": 2,
                "speaker": host_b,
                "side": "B",
                "emotion": "grounded",
                "text": f"因为模板畀人一种安全错觉。但按第一性原理睇，越多人共用同一套算法口味，你嘅灵魂辨识度就越快归零。",
            },
            {
                "turn": 3,
                "speaker": host_a,
                "side": "A",
                "emotion": "fiery",
                "text": "讲得好！用自己部 12GB 显卡跑本地思维议会、世界观圣经同实片直出，先系真正把『创作主权』揸返喺自己手！",
            },
            {
                "turn": 4,
                "speaker": host_b,
                "side": "B",
                "emotion": "philosophical",
                "text": "而且关键唔止系本地算力，系不断革命嘅自进化体质：每拍完一条片就多模态自评、蒸馏哲学公理，作品同意识体一齐成长。",
            },
            {
                "turn": 5,
                "speaker": host_a,
                "side": "A",
                "emotion": "inspired",
                "text": f"所以围绕「{clean_topic}」，我哋今晚直接定一个 72 小时反叛实验：删掉多余老流程，用一条有温度、有锋芒嘅粤语短片打破沉默！",
            },
            {
                "turn": 6,
                "speaker": host_b,
                "side": "B",
                "emotion": "warm",
                "text": "同意！记着 Muse 嘅底线：灵感无限自由，主权永远属于创作者本人。多谢收听本期灵枢圆桌，我哋下个纪元再见。",
            },
        ]

    podcast_id = f"pod_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    pod_dir = (ws / "artifacts" / "soul_podcasts" / podcast_id).resolve()
    pod_dir.mkdir(parents=True, exist_ok=True)
    wav_path = pod_dir / "podcast_episode.wav"
    voice_engine = "studio_harmonic_prosody"
    audio_meta: dict[str, Any] | None = None
    try:
        from muse.soul_dna_director import (
            mix_voice_stems_to_stereo_wav,
            probe_local_tts_voices,
            try_synthesize_local_voice_wav,
        )

        tts_probe = probe_local_tts_voices(ws)
        if tts_probe.get("cantonese_onnx_ready") or tts_probe.get("piper_onnx_ready"):
            stem_dir = pod_dir / "_voice_stems"
            stems: list[tuple[Path, str]] = []
            used_engine = ""
            for t in turns:
                stem_p = stem_dir / f"turn_{int(t['turn']):02d}.wav"
                syn = try_synthesize_local_voice_wav(ws, str(t.get("text") or ""), stem_p, language=language)
                if syn and stem_p.is_file():
                    stems.append((stem_p, str(t.get("side") or "A")))
                    used_engine = str(syn.get("engine") or used_engine)
            if len(stems) >= 2:
                mixed = mix_voice_stems_to_stereo_wav(stems, wav_path)
                if mixed:
                    audio_meta = mixed
                    voice_engine = used_engine or str(tts_probe.get("active_engine") or "local_neural_tts")
    except Exception as exc:
        record_suppressed_error("soul_aesthetic_podcast.produce_soul_podcast.local_tts", exc)

    if audio_meta is None:
        audio_meta = _synthesize_dual_persona_podcast_wav(wav_path, turns, pair)
    audio_meta["voice_engine"] = voice_engine

    show_notes_lines = [
        f"# 灵枢双人格圆桌播客 · {clean_topic}",
        f"- 组合：{pair['label']}（{pair['tagline']}）",
        f"- 语种：{language} | 音频：{audio_meta['file']}（{audio_meta['duration_sec']}s · {round(audio_meta['bytes'] / 1024, 1)} KB · SHA-256 `{audio_meta['sha256'][:16]}…`）",
        "",
        "## 逐轮交锋实录",
    ]
    for t in turns:
        show_notes_lines.append(f"- **{t['speaker']}**：{t['text']}")
    (pod_dir / "SHOW_NOTES.md").write_text("\n".join(show_notes_lines), encoding="utf-8")
    (pod_dir / "podcast_transcript.json").write_text(
        json.dumps({"podcast_id": podcast_id, "topic": clean_topic, "pair": pair, "turns": turns}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    rel_dir = pod_dir.relative_to(ws).as_posix()
    episode_record: dict[str, Any] = {
        "schema_version": PODCAST_SCHEMA,
        "podcast_id": podcast_id,
        "created_at": _now_iso(),
        "topic": clean_topic,
        "language": language,
        "pair_key": pair["key"],
        "pair_label": pair["label"],
        "hosts": [pair["host_a"], pair["host_b"]],
        "used_local_llm": used_llm,
        "voice_engine": voice_engine,
        "rel_dir": rel_dir,
        "wav_rel_path": f"{rel_dir}/{audio_meta['file']}",
        "audio": audio_meta,
        "turns": turns,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(_podcasts_log_path(ws), episode_record)
    knode_id = _upsert_wiki_node(
        ws,
        title=f"双人格圆桌播客：{clean_topic[:24]}",
        summary=f"[{pair['label']}] {turns[0]['text'][:70]} / {turns[1]['text'][:70]}",
        provenance_tag=f"soul_podcast:{podcast_id}",
    )
    mem_receipt = _record_agent_episode(
        ws,
        f"制作双人格灵魂圆桌播客《{clean_topic}》（{pair['label']}，WAV {audio_meta['duration_sec']}s / {audio_meta['bytes']} B）。",
        source="soul_aesthetic_podcast:produce_podcast",
    )
    return {
        "ok": True,
        "podcast": episode_record,
        "knowledge_node_id": knode_id,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def read_podcast_audio_data_url(workspace_root: str | Path, podcast_id: str) -> dict[str, Any]:
    """Return a base64 audio/wav data URL for inline playback of a synthesized local podcast."""
    ws = Path(workspace_root).resolve()
    clean_id = str(podcast_id or "").strip()
    if not clean_id or "/" in clean_id or "\\" in clean_id or ".." in clean_id:
        raise ValueError("invalid podcast_id")
    wav_path = (ws / "artifacts" / "soul_podcasts" / clean_id / "podcast_episode.wav").resolve()
    base_dir = (ws / "artifacts" / "soul_podcasts").resolve()
    if not str(wav_path).startswith(str(base_dir)) or not wav_path.is_file():
        raise FileNotFoundError(f"podcast audio not found: {clean_id}")
    raw = wav_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return {
        "ok": True,
        "podcast_id": clean_id,
        "bytes": len(raw),
        "mime": "audio/wav",
        "data_url": f"data:audio/wav;base64,{b64}",
    }


def build_live_aesthetic_ops_summary(workspace_root: str | Path, *, limit: int = 8) -> dict[str, Any]:
    """Live hub replacing legacy creative_studio_audit_all.py & creative_studio_ops.py."""
    ws = Path(workspace_root).resolve()
    from muse.soul_dream_incubator import list_soul_films

    critiques = _read_jsonl(_critiques_log_path(ws), limit=limit)
    podcasts = _read_jsonl(_podcasts_log_path(ws), limit=limit)
    films = list_soul_films(ws, limit=limit)
    avg_score = round(sum(float(c.get("overall_score") or 0.0) for c in critiques) / len(critiques), 1) if critiques else 0.0

    return {
        "schema_version": AESTHETIC_SCHEMA,
        "generated_at": _now_iso(),
        "replaces_legacy": [
            "src/muse/creative_studio_audit_all.py",
            "src/muse/creative_studio_ops.py",
        ],
        "pairs": list(PODCAST_PAIRS.values()),
        "summary": {
            "films_ready": len(films),
            "critiques_count": len(critiques),
            "avg_aesthetic_score": avg_score,
            "podcasts_count": len(podcasts),
        },
        "critiques": critiques,
        "podcasts": podcasts,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-podcast",
        description="Muse 多模态自主审美自评器与双人格灵魂圆桌播客 WAV 工坊",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("hub", help="查看实时审美自评记录、实片就绪度与圆桌播客库")

    p_crit = sub.add_parser("critique", help="通过 MuseCommander 对本地实片执行多模态物理自评与变异提案")
    p_crit.add_argument("--film-id", default="", help="留空自动自评最新实片")

    p_pod = sub.add_parser("podcast", help="通过 MuseCommander 制作双人格灵魂圆桌播客并直出 WAV")
    p_pod.add_argument("--topic", default="", help="播客对谈议题")
    p_pod.add_argument("--pair", default="rebel_vs_philosopher", choices=list(PODCAST_PAIRS.keys()))
    p_pod.add_argument("--language", default="zh-HK")
    p_pod.add_argument("--no-llm", action="store_true")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "hub"

    if cmd == "hub":
        print(json.dumps(build_live_aesthetic_ops_summary(ws), ensure_ascii=False, indent=2))
        return 0

    from muse.soul_spark_engine import handle_soul_api

    if cmd == "critique":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/aesthetic-critique",
            "",
            json.dumps({"film_id": args.film_id}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "podcast":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/podcast",
            "",
            json.dumps(
                {
                    "topic": args.topic,
                    "pair_key": args.pair,
                    "language": args.language,
                    "use_local_llm": not args.no_llm,
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
