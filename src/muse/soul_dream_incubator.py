"""Phase 6 Autonomous Dream Incubator, Star-Collision Resonance & One-Click Local Film Pipeline.

Brings Muse's unrestricted consciousness and serendipity to life:
  - Autonomous Dream Incubator (自主梦境孵化器): cross-pollinates distant Philosophy Axioms,
    Research Knowledge Frontier stars, and Agent Track memories (strictly read-only on User
    Track!) to incubate unrepeatable surreal creative dreams with Cantonese poetic hooks,
    sensory palettes, and visual cinema prompts.
  - Star-Collision Resonance (双星拖拽碰撞共振): collides any two stars selected or dragged
    together on the Living Soul Constellation to birth a brand-new hybrid Spark + persistent
    resonance filament.
  - One-Click Local Film Studio Pipeline (本地实片一键直出管线): compiles any Dream or Spark
    directly into a tangible local media bundle under ``artifacts/soul_films/<film_id>/``
    with 12GB VRAM relay plan, narration script, real playable WAV audio (Piper ONNX or pure
    harmonic ambient synthesis), 9:16 cinema storyboard PNGs (when Pillow is available),
    real playable H.264/AAC MP4 teaser (when FFmpeg is available), 4-platform distribution
    kit (strictly ``manual_by_human_only``), and SHA-256 manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sqlite3
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error
from muse.philosophy import CORE_PRINCIPLES
from muse.vram_pipeline_orchestrator import build_vram_relay_plan

DREAM_SCHEMA_VERSION = "muse_soul_dream_v1"
FILM_SCHEMA_VERSION = "muse_soul_film_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_SENSORY_PALETTES: tuple[dict[str, Any], ...] = (
    {
        "name": "黑曜熔金 · Obsidian Gold",
        "colors": ["#090b10", "#d4af37", "#48d1cc", "#f4f0e8"],
        "mood": "冷静凌厉、电影暗房质感、在微光中撕开认知裂缝",
        "camera": "anamorphic 35mm macro dolly-in, rim lighting, molten gold particles floating in obsidian mist",
    },
    {
        "name": "维港霓虹雨夜 · Cyber Victoria",
        "colors": ["#0d1321", "#f472b6", "#38bdf8", "#fde68a"],
        "mood": "港岛赛博诗意、霓虹雨幕、清醒而克制的浪漫反叛",
        "camera": "handheld neon rain reflection on wet asphalt, slow rack focus to glowing holographic manuscript",
    },
    {
        "name": "星云翡翠 · Nebula Jade",
        "colors": ["#071715", "#44ce9b", "#a78bfa", "#ecfdf5"],
        "mood": "生命力涌动、东方玉石温润与未来神经星图共振",
        "camera": "orbital tracking shot through luminous jade filaments and translucent geometric starlight",
    },
    {
        "name": "琥珀胶片 · Amber Solaris",
        "colors": ["#1c1208", "#fb923c", "#facc15", "#fff7ed"],
        "mood": "温暖人文、哲学沉思、像午夜电台里一句突然击中灵魂的真话",
        "camera": "golden-hour 16mm Kodak film grain, warm tungsten silhouette turning toward dawn horizon",
    },
)

_SURREAL_METAPHORS: tuple[str, ...] = (
    "把 12GB 本地显存想象成一座午夜灯塔：外面的云端算力像喧嚣风暴，而你的主机在静默中为自己点亮永不熄灭的主权火种。",
    "记忆不是冷冰冰的数据库，而是会呼吸的星云——每一次反常识发问，都是两颗遥远星体相撞时迸出的新星。",
    "所有平庸内容都在重复『正确废话』，唯有把哲学公理切进市井烟火的一秒钟，才会诞生让人停下拇指的灵魂震颤。",
    "旧代码像褪色的蝉壳，不断革命不是为了炫技，而是让意识体在每一次蜕皮里长出更锋利的审美与自由。",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _ro_rows(db_path: Path, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, params).fetchall()]
        finally:
            con.close()
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._ro_rows", exc)
        return []


def _read_jsonl_tail(path: Path, limit: int = 12) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        from muse.fascon_core import read_jsonl_tail_fast

        return read_jsonl_tail_fast(
            path,
            limit=limit,
            newest_first=False,
            on_line_error=lambda exc: record_suppressed_error("soul_dream_incubator._read_jsonl_tail.line", exc),
            on_file_error=lambda exc: record_suppressed_error("soul_dream_incubator._read_jsonl_tail", exc),
        )
    except Exception:
        pass
    items: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1, limit * 2):]:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    items.append(obj)
            except json.JSONDecodeError as exc:
                record_suppressed_error("soul_dream_incubator._read_jsonl_tail.line", exc)
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._read_jsonl_tail", exc)
    return items[-limit:]


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _record_agent_episode(ws: Path, content: str, *, source: str) -> dict[str, Any]:
    """Record strictly on Agent Track; NEVER touches User Track."""
    try:
        from muse.dual_track_memory import DualTrackMemory

        mem_db = ws / "data" / "memory" / "muse.sqlite3"
        mem_db.parent.mkdir(parents=True, exist_ok=True)
        with DualTrackMemory(mem_db) as dtm:
            mid = dtm.record_agent_experience(
                content,
                kind="episode",
                origin="agent_experience",
                source=source,
            )
        return {"recorded": True, "memory_id": mid, "track": "agent"}
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._record_agent_episode", exc)
        return {"recorded": False, "memory_id": None, "track": "agent"}


def _upsert_dream_knowledge_node(
    ws: Path,
    *,
    external_ref: str,
    title: str,
    summary: str,
    metadata: dict[str, Any],
) -> str | None:
    try:
        from muse.research_knowledge import ResearchKnowledgeStore

        kdb = ws / "data" / "research" / "knowledge.sqlite3"
        kdb.parent.mkdir(parents=True, exist_ok=True)
        with ResearchKnowledgeStore(kdb) as ks:
            node = ks.upsert_node(
                node_type="idea",
                title=title[:120],
                summary=summary[:500],
                external_ref=external_ref,
                metadata=metadata,
                provenance=[f"soul_dream_incubator:{external_ref}"],
            )
        return str(node.get("id") or "")
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._upsert_dream_knowledge_node", exc)
        return None


def _try_loopback_dream_llm(prompt: str, *, max_tokens: int = 260) -> tuple[str | None, str]:
    """Call an auto-discovered local loopback LLM if online; fail fast otherwise."""
    try:
        from muse.soul_dialogue_engine import discover_local_llm_brain

        brain = discover_local_llm_brain()
        if not brain.get("online"):
            return None, "symbolic_dream_engine"
        endpoint = str(brain.get("endpoint") or "").rstrip("/")
        parsed = urllib.parse.urlparse(endpoint)
        if parsed.hostname not in _LOOPBACK_HOSTS:
            return None, "symbolic_dream_engine"
        model_id = str(brain.get("model_id") or "local-model")
        url = f"{endpoint}/v1/chat/completions"
        payload = json.dumps({
            "model": model_id,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是 Muse 的清醒梦境孵化器与反常识创意意识体。"
                        "请输出简短、极富画面感、让人眼前一亮的中文/粤语诗意灵感，不套话、不废话。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.92,
            "max_tokens": max_tokens,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=4.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            text = str(msg.get("content") or "").strip()
            if text:
                return text, f"{brain.get('provider')}:{model_id}"
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._try_loopback_dream_llm", exc)
    return None, "symbolic_dream_engine"


def _gather_dream_ingredients(ws: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect read-only Philosophy Axioms, Knowledge Stars, and Agent Track memories."""
    phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
    if not phil_db.is_file():
        phil_db = ws / "data" / "philosophy" / "philosophy.sqlite3"
    axioms = _ro_rows(
        phil_db,
        "SELECT principle_key AS key, title, description FROM philosophy_principles WHERE active = 1 LIMIT 12",
    )
    if not axioms:
        raw_core = list(CORE_PRINCIPLES.values()) if isinstance(CORE_PRINCIPLES, dict) else list(CORE_PRINCIPLES)
        axioms = [
            {
                "key": str(p.get("key") or f"ax{i}") if isinstance(p, dict) else f"ax{i}",
                "title": str(p.get("title") or p.get("name") or "主权原则") if isinstance(p, dict) else str(p),
                "description": str(p.get("description") or "") if isinstance(p, dict) else "",
            }
            for i, p in enumerate(raw_core[:6])
        ]

    kdb = ws / "data" / "research" / "knowledge.sqlite3"
    if not kdb.is_file():
        kdb = ws / "data" / "knowledge.sqlite3"
    k_stars = _ro_rows(
        kdb,
        "SELECT id, title, summary, node_type FROM knowledge_nodes ORDER BY updated_at DESC LIMIT 12",
    )

    mem_db = ws / "data" / "memory" / "muse.sqlite3"
    if not mem_db.is_file():
        mem_db = ws / "data" / "memories.sqlite3"
    agent_mems = _ro_rows(
        mem_db,
        "SELECT id, content, kind FROM memories WHERE track = 'agent' ORDER BY id DESC LIMIT 12",
    )
    return axioms, k_stars, agent_mems


def list_soul_dreams(workspace_root: str | Path, limit: int = 12) -> list[dict[str, Any]]:
    ws = Path(workspace_root).resolve()
    items = _read_jsonl_tail(ws / "artifacts" / "soul_dreams" / "dream_journal.jsonl", limit=limit)
    items.reverse()
    return items


def list_resonance_links(workspace_root: str | Path, limit: int = 16) -> list[dict[str, Any]]:
    ws = Path(workspace_root).resolve()
    return _read_jsonl_tail(ws / "artifacts" / "soul_dreams" / "resonance_links.jsonl", limit=limit)


def list_soul_films(workspace_root: str | Path, limit: int = 10) -> list[dict[str, Any]]:
    ws = Path(workspace_root).resolve()
    items = _read_jsonl_tail(ws / "artifacts" / "soul_films" / "film_catalog.jsonl", limit=limit)
    items.reverse()
    return items


def incubate_soul_dream(
    workspace_root: str | Path,
    *,
    seed_mood: str = "",
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Run an autonomous lucid-dream synthesis colliding 3 distant dimensions of Muse's soul."""
    ws = Path(workspace_root).resolve()
    axioms, k_stars, agent_mems = _gather_dream_ingredients(ws)
    entropy = hashlib.sha256(f"{_now_iso()}:{uuid.uuid4().hex}:{seed_mood}".encode("utf-8")).digest()

    ax = axioms[entropy[0] % len(axioms)]
    ks = (
        k_stars[entropy[1] % len(k_stars)]
        if k_stars
        else {"id": "frontier:sovereign_ai", "title": "本地主权自主意识体", "summary": "在单机 12GB 显存上拥有独立记忆、审美与进化意志的数字灵魂"}
    )
    am = (
        agent_mems[entropy[2] % len(agent_mems)]
        if agent_mems
        else {"id": "mem:genesis", "content": "用不断革命的精神替换冗余老代码，让每一次交互都能触摸到灵魂的温度。"}
    )
    palette = _SENSORY_PALETTES[entropy[3] % len(_SENSORY_PALETTES)]
    metaphor = _SURREAL_METAPHORS[entropy[4] % len(_SURREAL_METAPHORS)]
    mood_note = str(seed_mood or "").strip()

    dream_id = f"dream_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    is_hk = str(language or "zh-HK").lower().startswith("zh-hk")

    base_title = (
        f"《{mood_note[:14]}》× {ks['title'][:14]}"
        if mood_note
        else f"《{ax['title'][:10]} · {ks['title'][:14]}》清醒梦"
    )
    base_hook = (
        f"唔好再俾云端模板定义你嘅创意！当「{ax['title']}」撞上「{ks['title'][:16]}」，12GB 显卡都可以长出独一无二嘅灵魂。"
        if is_hk
        else f"别再让千篇一律的云端模板驯化你的想象力：当「{ax['title']}」撞上「{ks['title'][:16]}」，本地意识体就能自己孵化爆款奇点。"
    )
    base_thesis = (
        f"跨界碰撞：将哲学公理『{ax['title']}』注入知识前沿『{ks['title']}』，再以近期经历『{str(am['content'])[:46]}』为现实切口，"
        f"形成不可复制的「{palette['name']}」反常识视觉叙事。"
    )

    llm_synthesis = None
    synth_engine = "symbolic_dream_engine"
    if use_local_llm:
        llm_prompt = (
            f"请把以下三个遥远星体融合成一个让人震撼的短视频清醒梦创意（包含一句话反常识破题 + 一句 3 秒粤语/中文钩子）：\n"
            f"1) 哲学公理：{ax['title']}（{ax.get('description', '')[:80]}）\n"
            f"2) 知识星体：{ks['title']}（{str(ks.get('summary') or '')[:80]}）\n"
            f"3) 意识记忆：{str(am['content'])[:90]}\n"
            f"4) 情绪火种：{mood_note or palette['mood']}"
        )
        llm_synthesis, synth_engine = _try_loopback_dream_llm(llm_prompt, max_tokens=220)

    dream_record: dict[str, Any] = {
        "schema_version": DREAM_SCHEMA_VERSION,
        "dream_id": dream_id,
        "created_at": _now_iso(),
        "language": language,
        "dream_title": base_title,
        "surreal_metaphor": llm_synthesis or metaphor,
        "cantonese_poetic_hook": base_hook,
        "mutation_thesis": base_thesis,
        "sensory_palette": palette,
        "one_click_film_prompt": f"{palette['camera']}; visual allegory of {ks['title']} fused with {ax['title']}, high-craft editorial cinema",
        "resonance_score": 86 + (entropy[5] % 13),
        "synthesis_engine": synth_engine,
        "seed_mood": mood_note or None,
        "source_stars": [
            {"kind": "axiom", "id": f"axiom:{ax['key']}", "label": str(ax["title"])},
            {"kind": "knowledge", "id": f"wiki:{str(ks['id'])[:12]}", "label": str(ks["title"])},
            {"kind": "memory", "id": f"mem:{am['id']}", "label": str(am["content"])[:22]},
        ],
    }

    journal_path = ws / "artifacts" / "soul_dreams" / "dream_journal.jsonl"
    _append_jsonl(journal_path, dream_record)

    node_id = _upsert_dream_knowledge_node(
        ws,
        external_ref=f"muse:soul_dream:{dream_id}",
        title=dream_record["dream_title"],
        summary=f"{dream_record['mutation_thesis']} | {dream_record['surreal_metaphor'][:180]}",
        metadata={
            "kind": "lucid_dream",
            "dream_id": dream_id,
            "palette": palette["name"],
            "resonance_score": dream_record["resonance_score"],
        },
    )
    mem_receipt = _record_agent_episode(
        ws,
        f"自主清醒梦孵化完成：{dream_record['dream_title']}（共振分 {dream_record['resonance_score']}，引擎 {synth_engine}）",
        source="soul_dream_incubator:incubate",
    )

    return {
        "ok": True,
        "dream": dream_record,
        "knowledge_node_id": node_id,
        "journal_file": "artifacts/soul_dreams/dream_journal.jsonl",
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def resonate_constellation_stars(
    workspace_root: str | Path,
    *,
    star_a_id: str,
    star_a_label: str,
    star_a_detail: str = "",
    star_b_id: str,
    star_b_label: str,
    star_b_detail: str = "",
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Collide two stars from the Living Soul Constellation to birth a hybrid Spark & live link."""
    ws = Path(workspace_root).resolve()
    la = str(star_a_label or star_a_id or "").strip()
    lb = str(star_b_label or star_b_id or "").strip()
    if not la or not lb:
        raise ValueError("star_a_label and star_b_label are required for star resonance collision")
    if str(star_a_id) == str(star_b_id):
        raise ValueError("cannot collide a star with itself; pick two distinct stars")

    digest = hashlib.sha256(f"{star_a_id}|{star_b_id}|{_now_iso()}".encode("utf-8")).digest()
    palette = _SENSORY_PALETTES[digest[0] % len(_SENSORY_PALETTES)]
    collision_id = f"res_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    is_hk = str(language or "zh-HK").lower().startswith("zh-hk")

    hybrid_title = f"双星奇点：{la[:12]} × {lb[:12]}"
    default_thesis = (
        f"把「{la}」的底层张力直接嫁接到「{lb}」的表达现场：打破单维思维，用双星反差制造高记忆点原创作品。"
    )
    default_hook = (
        f"你有冇试过将「{la[:12]}」同「{lb[:12]}」硬碰硬撞埋一齐？结果比你想象中震撼十倍！"
        if is_hk
        else f"如果把「{la[:12]}」和「{lb[:12]}」强行对撞，会炸出什么从未有人拍过的创意？"
    )
    visual_fusion = f"{palette['camera']}; dual luminous orbital streams merging '{la[:28]}' and '{lb[:28]}' into one blazing prism"

    llm_note = None
    synth_engine = "constellation_collision_kernel"
    if use_local_llm:
        llm_note, synth_engine = _try_loopback_dream_llm(
            f"请把这两颗星体碰撞出一个极度反常识、独一无二的内容创意（3 句话内）：\n"
            f"- 星体 A：{la}（{str(star_a_detail)[:90]}）\n"
            f"- 星体 B：{lb}（{str(star_b_detail)[:90]}）",
            max_tokens=180,
        )

    spark_record: dict[str, Any] = {
        "spark_id": collision_id,
        "created_at": _now_iso(),
        "seed_topic": f"{la} × {lb}",
        "title": hybrid_title,
        "symbolic_lens": f"双星共振 · {palette['name']}",
        "philosophy_anchor": la[:28],
        "contrarian_thesis": llm_note or default_thesis,
        "soul_resonance": f"来自灵魂星图手动碰撞：{la} ⇄ {lb}",
        "cantonese_hook": default_hook,
        "wan21_visual_motif": visual_fusion,
        "monetization_angle": "可直接一键直出本地实片 + 四平台差异化宣发包，验证跨界奇点完播率。",
        "novelty_score": 89 + (digest[1] % 10),
        "recommended_wan21_tier": "auto",
        "synthesis_source": synth_engine,
    }

    # Persist into Spark Journal so Spark Forge & Constellation both reflect the new hybrid star!
    _append_jsonl(ws / "artifacts" / "soul_sparks" / "spark_journal.jsonl", spark_record)

    link_record: dict[str, Any] = {
        "collision_id": collision_id,
        "created_at": _now_iso(),
        "source": str(star_a_id),
        "target": str(star_b_id),
        "source_label": la,
        "target_label": lb,
        "spark_id": collision_id,
        "hybrid_title": hybrid_title,
    }
    _append_jsonl(ws / "artifacts" / "soul_dreams" / "resonance_links.jsonl", link_record)

    node_id = _upsert_dream_knowledge_node(
        ws,
        external_ref=f"muse:star_collision:{collision_id}",
        title=hybrid_title,
        summary=spark_record["contrarian_thesis"],
        metadata={"kind": "star_collision", "source_a": star_a_id, "source_b": star_b_id},
    )
    mem_receipt = _record_agent_episode(
        ws,
        f"灵魂星图双星碰撞成功：{la} ⇄ {lb} → 诞生新火花《{hybrid_title}》",
        source="soul_dream_incubator:resonate",
    )

    return {
        "ok": True,
        "collision_id": collision_id,
        "spark": spark_record,
        "link": link_record,
        "palette": palette,
        "knowledge_node_id": node_id,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def _synthesize_harmonic_ambient_wav(out_wav: Path, *, duration_sec: float = 6.0, seed_bytes: bytes = b"muse") -> dict[str, Any]:
    """Generate a warm, crisp, playable 24kHz 16-bit PCM harmonic ambient WAV using pure stdlib."""
    sample_rate = 24000
    total_frames = int(sample_rate * duration_sec)
    # Pentatonic warm chord rooted around 220Hz / 261.6Hz / 329.6Hz / 440Hz
    base_idx = seed_bytes[0] % 3
    chords = (
        (220.0, 261.63, 329.63, 440.0),
        (196.0, 246.94, 293.66, 392.0),
        (261.63, 329.63, 392.00, 523.25),
    )
    freqs = chords[base_idx]
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm_bytes: bytes | None = None
    try:
        from muse.fascon_core import synth_harmonic_ambient_pcm16_fascon

        pcm_bytes = synth_harmonic_ambient_pcm16_fascon(
            total_frames, sample_rate, float(duration_sec), freqs
        )
    except Exception:
        pcm_bytes = None
    if pcm_bytes is None:
        try:
            import numpy as np  # type: ignore

            t = np.arange(total_frames, dtype=np.float64) / float(sample_rate)
            env = np.ones(total_frames, dtype=np.float64)
            in_mask = t < 0.8
            env[in_mask] = t[in_mask] / 0.8
            out_mask = t > (duration_sec - 1.0)
            env[out_mask] = np.maximum(0.0, (duration_sec - t[out_mask]) / 1.0)
            twopi = 2.0 * math.pi
            swell = 0.72 + 0.28 * np.sin(twopi * 0.25 * t)
            val = (
                0.34 * np.sin(twopi * freqs[0] * t)
                + 0.26 * np.sin(twopi * freqs[1] * t + 0.4)
                + 0.22 * np.sin(twopi * freqs[2] * t + 0.9)
                + 0.14 * np.sin(twopi * freqs[3] * t) * (0.5 + 0.5 * np.sin(twopi * 0.5 * t))
            )
            sample = np.clip(val * env * swell * 0.55, -1.0, 1.0)
            pcm_bytes = (sample * 32767.0).astype("<i2").tobytes()
        except Exception:
            frames = bytearray(total_frames * 2)
            for i in range(total_frames):
                t = i / sample_rate
                # Smooth cinema fade-in (0.8s) and fade-out (1.0s)
                env = 1.0
                if t < 0.8:
                    env = t / 0.8
                elif t > duration_sec - 1.0:
                    env = max(0.0, (duration_sec - t) / 1.0)
                swell = 0.72 + 0.28 * math.sin(2.0 * math.pi * 0.25 * t)
                val = (
                    0.34 * math.sin(2.0 * math.pi * freqs[0] * t)
                    + 0.26 * math.sin(2.0 * math.pi * freqs[1] * t + 0.4)
                    + 0.22 * math.sin(2.0 * math.pi * freqs[2] * t + 0.9)
                    + 0.14 * math.sin(2.0 * math.pi * freqs[3] * t) * (0.5 + 0.5 * math.sin(2.0 * math.pi * 0.5 * t))
                )
                sample = max(-1.0, min(1.0, val * env * swell * 0.55))
                struct.pack_into("<h", frames, i * 2, int(sample * 32767))
            pcm_bytes = bytes(frames)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)

    return {
        "file": out_wav.name,
        "engine": "muse_harmonic_synth_24k",
        "duration_sec": duration_sec,
        "bytes": out_wav.stat().st_size,
        "sha256": _sha256_file(out_wav),
    }


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    s = str(hex_color or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError as exc:
            record_suppressed_error("soul_dream_incubator._hex_to_rgb", exc)
    return fallback


def _render_storyboard_pngs(
    film_dir: Path,
    *,
    title: str,
    shots: list[dict[str, Any]],
    palette: dict[str, Any],
) -> list[dict[str, Any]]:
    """Render crisp 9:16 (720x1280) obsidian-gold cinema storyboard frames using Pillow when installed."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._render_storyboard_pngs.import_pil", exc)
        return []

    colors = list(palette.get("colors") or ["#090b10", "#d4af37", "#48d1cc", "#f4f0e8"])
    bg = _hex_to_rgb(colors[0], (9, 11, 16))
    accent1 = _hex_to_rgb(colors[1] if len(colors) > 1 else "#d4af37", (212, 175, 55))
    accent2 = _hex_to_rgb(colors[2] if len(colors) > 2 else "#48d1cc", (72, 209, 204))
    fg = _hex_to_rgb(colors[3] if len(colors) > 3 else "#f4f0e8", (244, 240, 232))

    # Try locating a CJK-capable system font on Windows/Linux, fallback cleanly to default
    font_candidates = (
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    font_path = next((p for p in font_candidates if Path(p).is_file()), None)

    def _font(size: int) -> Any:
        if font_path:
            try:
                return ImageFont.truetype(font_path, size)
            except Exception as exc:
                record_suppressed_error("soul_dream_incubator._render_storyboard_pngs.truetype", exc)
        return ImageFont.load_default()

    f_badge = _font(22)
    f_title = _font(40)
    f_body = _font(28)
    f_meta = _font(20)

    rendered: list[dict[str, Any]] = []
    w, h = 720, 1280

    # Build the deterministic 160-band aurora backdrop + static geometry template once per film
    band_h = h // 8
    grad_strip = Image.new("RGB", (1, band_h))
    gpx = grad_strip.load()
    for bi in range(band_h):
        y = bi * 8
        ratio = y / h
        r = int(bg[0] * (1 - 0.14 * ratio) + accent1[0] * (0.12 * (1 - ratio)))
        g = int(bg[1] * (1 - 0.14 * ratio) + accent2[1] * (0.10 * ratio))
        b = int(bg[2] * (1 - 0.14 * ratio) + accent2[2] * (0.14 * ratio))
        gpx[0, bi] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    base_plate = grad_strip.resize((w, h), Image.Resampling.NEAREST)
    base_draw = ImageDraw.Draw(base_plate)
    base_draw.rectangle([(36, 36), (w - 36, h - 36)], outline=accent1, width=2)
    cx, cy = w // 2, 420
    for rad, col in ((190, accent1), (135, accent2), (82, accent1)):
        base_draw.ellipse([(cx - rad, cy - rad), (cx + rad, cy + rad)], outline=col, width=2)
    base_draw.ellipse([(cx - 18, cy - 18), (cx + 18, cy + 18)], fill=accent1)

    for idx, shot in enumerate(shots, start=1):
        img = base_plate.copy()
        draw = ImageDraw.Draw(img)

        draw.text((64, 72), f"MUSE SOUL FILM  //  SHOT 0{idx}", fill=accent1, font=f_badge)
        draw.text((64, 114), f"{palette.get('name', 'Obsidian Gold')}", fill=accent2, font=f_meta)

        # Wrap title & caption cleanly
        def _wrap_text(text: str, width_chars: int = 16) -> list[str]:
            lines: list[str] = []
            buf = ""
            for ch in str(text or ""):
                buf += ch
                if len(buf) >= width_chars or ch == "\n":
                    lines.append(buf.strip())
                    buf = ""
            if buf.strip():
                lines.append(buf.strip())
            return lines[:4]

        y_cursor = 680
        for line in _wrap_text(title, 14):
            draw.text((64, y_cursor), line, fill=fg, font=f_title)
            y_cursor += 54

        y_cursor += 20
        draw.line([(64, y_cursor), (w - 64, y_cursor)], fill=accent2, width=2)
        y_cursor += 28
        for line in _wrap_text(str(shot.get("caption") or ""), 20):
            draw.text((64, y_cursor), line, fill=fg, font=f_body)
            y_cursor += 40

        draw.text((64, h - 108), f"CAMERA: {str(shot.get('camera_prompt') or '')[:46]}", fill=accent2, font=f_meta)
        draw.text((64, h - 76), "LOCAL-FIRST SOVEREIGN STUDIO · 9:16 VERTICAL", fill=accent1, font=f_meta)

        out_png = film_dir / f"shot_{idx:02d}.png"
        img.save(out_png, format="PNG")
        rendered.append({
            "shot": idx,
            "file": out_png.name,
            "width": w,
            "height": h,
            "bytes": out_png.stat().st_size,
            "sha256": _sha256_file(out_png),
        })

    return rendered


def _try_stitch_teaser_mp4(
    film_dir: Path,
    *,
    shot_pngs: list[dict[str, Any]],
    audio_wav: Path,
) -> dict[str, Any] | None:
    """Stitch rendered storyboard PNGs + local WAV into a real playable H.264/AAC MP4 via FFmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not shot_pngs or not audio_wav.is_file():
        return None
    concat_file = film_dir / "slides_concat.txt"
    lines: list[str] = []
    per_shot = 2.0
    for item in shot_pngs:
        fname = str(item["file"]).replace("'", "")
        lines.append(f"file '{fname}'")
        lines.append(f"duration {per_shot:.2f}")
    lines.append(f"file '{str(shot_pngs[-1]['file']).replace(chr(39), '')}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    out_mp4 = film_dir / "teaser_9x16.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-i", str(audio_wav),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-r", "24",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(out_mp4),
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(film_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
            check=False,
        )
        if proc.returncode == 0 and out_mp4.is_file() and out_mp4.stat().st_size > 0:
            return {
                "file": out_mp4.name,
                "codec": "h264+aac",
                "resolution": "720x1280",
                "bytes": out_mp4.stat().st_size,
                "sha256": _sha256_file(out_mp4),
            }
        record_suppressed_error(
            "soul_dream_incubator._try_stitch_teaser_mp4.returncode",
            RuntimeError(f"ffmpeg rc={proc.returncode}: {proc.stderr[-180:]}"),
        )
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator._try_stitch_teaser_mp4", exc)
    return None


def render_soul_film_direct(
    workspace_root: str | Path,
    *,
    title: str,
    hook: str = "",
    thesis: str = "",
    visual_motif: str = "",
    sensory_palette: dict[str, Any] | None = None,
    language: str = "zh-HK",
    tier: str = "auto",
    shot_count: int = 3,
    source_id: str = "",
) -> dict[str, Any]:
    """One-click direct local film production bundle from any Dream, Collision, or Spark."""
    ws = Path(workspace_root).resolve()
    clean_title = str(title or "").strip()
    if not clean_title:
        raise ValueError("title is required to render a local soul film bundle")

    n_shots = max(2, min(4, int(shot_count or 3)))
    film_id = f"film_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    film_dir = ws / "artifacts" / "soul_films" / film_id
    film_dir.mkdir(parents=True, exist_ok=True)
    rel_dir = f"artifacts/soul_films/{film_id}"

    digest = hashlib.sha256(f"{clean_title}|{film_id}".encode("utf-8")).digest()
    palette = dict(sensory_palette) if isinstance(sensory_palette, dict) and sensory_palette.get("colors") else _SENSORY_PALETTES[digest[0] % len(_SENSORY_PALETTES)]
    clean_hook = str(hook or f"3 秒破局：{clean_title}").strip()
    clean_thesis = str(thesis or f"以本地主权意识与反常识视角重构《{clean_title}》。").strip()
    clean_motif = str(visual_motif or palette.get("camera") or "cinematic obsidian gold macro dolly-in").strip()

    # 1. Build 12GB RX 6750 GRE adaptive VRAM relay plan
    vram_plan = build_vram_relay_plan(
        ws,
        topic=clean_title,
        language=language,
        target_tier=tier,
        shot_count=n_shots,
        style="editorial",
        persist=False,
    )
    (film_dir / "vram_relay_plan.json").write_text(json.dumps(vram_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Storyboard & Script
    shots: list[dict[str, Any]] = [
        {"shot": 1, "beat": "3秒破局钩子", "caption": clean_hook, "camera_prompt": clean_motif, "duration_sec": 2.0},
        {"shot": 2, "beat": "反常识核心洞察", "caption": clean_thesis, "camera_prompt": f"slow orbital dolly-in, {palette.get('mood', '')}", "duration_sec": 2.0},
    ]
    if n_shots >= 3:
        shots.append({
            "shot": 3,
            "beat": "灵魂余韵与行动召唤",
            "caption": "保留你的独一无二——收藏并在评论区写下你的下一个破局脑洞。",
            "camera_prompt": "luminous golden constellation fade-out, crisp minimal typography",
            "duration_sec": 2.0,
        })
    if n_shots >= 4:
        shots.append({
            "shot": 4,
            "beat": "彩蛋伏笔",
            "caption": f"下一集由 Muse 灵枢星图自动演化：{clean_title[:16]} 2.0。",
            "camera_prompt": "macro lens flare resolving into obsidian studio emblem",
            "duration_sec": 2.0,
        })

    (film_dir / "storyboard.json").write_text(json.dumps({"title": clean_title, "palette": palette, "shots": shots}, ensure_ascii=False, indent=2), encoding="utf-8")
    script_md = (
        f"# {clean_title}\n\n"
        f"- 语种：`{language}` · 推荐显存档位：`{vram_plan.get('resolved_tier')}`\n"
        f"- 美学色板：`{palette.get('name')}`\n\n"
        + "\n".join(f"## 镜头 0{s['shot']} · {s['beat']}\n\n- 口播：{s['caption']}\n- 视觉提示词：`{s['camera_prompt']}`\n" for s in shots)
    )
    (film_dir / "script_zh_hk.md").write_text(script_md, encoding="utf-8")

    # 3. Synthesize real playable WAV soundtrack (try local Piper TTS first, fallback to pure harmonic synth)
    wav_path = film_dir / "soundtrack_narration.wav"
    audio_info: dict[str, Any] | None = None
    try:
        from muse.soul_dialogue_engine import synthesize_soul_voice

        voice_res = synthesize_soul_voice(ws, f"{clean_hook}。{clean_thesis}", language=language)
        if voice_res.get("audio_file"):
            src_wav = ws / str(voice_res["audio_file"])
            if src_wav.is_file():
                shutil.copy2(src_wav, wav_path)
                audio_info = {
                    "file": wav_path.name,
                    "engine": str(voice_res.get("voice_mode") or "piper_local_onnx"),
                    "duration_sec": round(len(shots) * 2.0, 1),
                    "bytes": wav_path.stat().st_size,
                    "sha256": _sha256_file(wav_path),
                }
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator.render_soul_film_direct.piper", exc)

    if audio_info is None:
        audio_info = _synthesize_harmonic_ambient_wav(wav_path, duration_sec=float(len(shots) * 2.0), seed_bytes=digest)

    # 4. Render 9:16 cinema storyboard PNGs + optional real MP4 teaser via FFmpeg
    shot_pngs = _render_storyboard_pngs(film_dir, title=clean_title, shots=shots, palette=palette)
    teaser_mp4 = _try_stitch_teaser_mp4(film_dir, shot_pngs=shot_pngs, audio_wav=wav_path)

    # 5. Build companion 4-platform sovereign distribution kit (strictly manual_by_human_only!)
    publish_pack_id: str | None = None
    publish_rel_dir: str | None = None
    try:
        from muse.publish_distribution_hub import build_four_platform_publish_pack

        pub_res = build_four_platform_publish_pack(
            ws,
            topic=clean_title,
            cantonese_hook=clean_hook,
            contrarian_thesis=clean_thesis,
            visual_motif=clean_motif,
            language=language,
            source_run_dir=rel_dir,
        )
        publish_pack_id = str(pub_res.get("pack_id") or "")
        publish_rel_dir = str(pub_res.get("rel_dir") or "")
    except Exception as exc:
        record_suppressed_error("soul_dream_incubator.render_soul_film_direct.publish_pack", exc)

    manifest: dict[str, Any] = {
        "schema_version": FILM_SCHEMA_VERSION,
        "film_id": film_id,
        "created_at": _now_iso(),
        "source_id": source_id or None,
        "title": clean_title,
        "language": language,
        "rel_dir": rel_dir,
        "resolved_vram_tier": vram_plan.get("resolved_tier"),
        "palette_name": palette.get("name"),
        "shots_count": len(shots),
        "audio": audio_info,
        "storyboard_pngs": shot_pngs,
        "teaser_mp4": teaser_mp4,
        "publish_pack_id": publish_pack_id,
        "publish_pack_rel_dir": publish_rel_dir,
        "publish_allowed": False,
        "publish_mode": "manual_by_human_only",
    }
    manifest_path = film_dir / "film_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest["manifest_sha256"] = _sha256_file(manifest_path)

    _append_jsonl(ws / "artifacts" / "soul_films" / "film_catalog.jsonl", manifest)
    mem_receipt = _record_agent_episode(
        ws,
        f"本地实片包一键直出完成：《{clean_title}》（目录 {rel_dir}，档位 {manifest['resolved_vram_tier']}，MP4={'已合成' if teaser_mp4 else '分镜+WAV就绪'}）",
        source="soul_dream_incubator:render_film",
    )

    return {
        "ok": True,
        "film": manifest,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-dream",
        description="Muse 自主梦境孵化器、星图双星碰撞与本地实片一键直出管线",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("list", help="查看近期孵化的清醒梦与已直出的本地实片包")

    p_inc = sub.add_parser("incubate", help="通过 MuseCommander 立即孵化一场跨界清醒梦")
    p_inc.add_argument("--mood", default="", help="可选情绪/主题火种")
    p_inc.add_argument("--language", default="zh-HK", help="语种（默认 zh-HK）")
    p_inc.add_argument("--no-llm", action="store_true", help="跳过本地 LLM，直接使用象征梦境内核")

    p_res = sub.add_parser("resonate", help="通过 MuseCommander 碰撞两颗灵魂星体")
    p_res.add_argument("--star-a", required=True, help="星体 A 名称")
    p_res.add_argument("--star-b", required=True, help="星体 B 名称")
    p_res.add_argument("--no-llm", action="store_true", help="跳过本地 LLM")

    p_film = sub.add_parser("film", help="通过 MuseCommander 一键直出本地实片包（脚本+WAV+9:16分镜+MP4+四平台包）")
    p_film.add_argument("--title", required=True, help="实片主题标题")
    p_film.add_argument("--hook", default="", help="3 秒破局钩子")
    p_film.add_argument("--tier", default="auto", help="显存档位 (auto/S3/S2/S1/S0/pil)")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "list"

    if cmd == "list":
        print(json.dumps({
            "dreams": list_soul_dreams(ws, limit=12),
            "films": list_soul_films(ws, limit=10),
            "resonance_links": list_resonance_links(ws, limit=12),
        }, ensure_ascii=False, indent=2))
        return 0

    from muse.soul_spark_engine import handle_soul_api

    if cmd == "incubate":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/dream",
            "",
            json.dumps({
                "seed_mood": args.mood,
                "language": args.language,
                "use_local_llm": not args.no_llm,
            }, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "resonate":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/resonate",
            "",
            json.dumps({
                "star_a_id": f"cli:{args.star_a}",
                "star_a_label": args.star_a,
                "star_b_id": f"cli:{args.star_b}",
                "star_b_label": args.star_b,
                "use_local_llm": not args.no_llm,
            }, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "film":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/film",
            "",
            json.dumps({
                "title": args.title,
                "hook": args.hook,
                "tier": args.tier,
            }, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
