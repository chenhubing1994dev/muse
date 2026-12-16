"""Phase 5 Living Memory Distillation, Philosophy Evolution & Soul Constellation Engine.

Closes Muse's autonomous living-mind loop:
  - Reads recent Agent Track episodes (strictly read-only on User Track!), recent Soul
    Sparks, and recent Soul Dialogue turns.
  - Distills lived creative & reflective signals into PhilosophyStore experiences,
    strengthens active philosophy principle links, and proposes organic evolving
    philosophy axiom candidates (status='pending_review', human review required).
  - Upserts idempotent distilled ``idea`` nodes into ResearchKnowledgeStore so Muse's
    Knowledge Star-Map physically grows with every creative session.
  - Computes a deterministic 2D Living Soul Constellation graph (nodes + edges with
    ready-to-render SVG coordinates) uniting Soul Core, Philosophy Axioms, Sparks,
    Knowledge Frontier Stars, Agent Memories, and Evolution Proposals.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error
from muse.philosophy import CORE_PRINCIPLES

CONSTELLATION_SCHEMA_VERSION = "muse_soul_constellation_v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
        record_suppressed_error("soul_memory_distiller._ro_rows", exc)
        return []


def _read_jsonl_tail(path: Path, limit: int = 10) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        from muse.fascon_core import read_jsonl_tail_fast

        return read_jsonl_tail_fast(
            path,
            limit=limit,
            newest_first=False,
            on_line_error=lambda exc: record_suppressed_error("soul_memory_distiller._read_jsonl_tail.line", exc),
            on_file_error=lambda exc: record_suppressed_error("soul_memory_distiller._read_jsonl_tail", exc),
        )
    except Exception:
        pass
    out: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1, limit * 2):]:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError as exc:
                record_suppressed_error("soul_memory_distiller._read_jsonl_tail.line", exc)
    except Exception as exc:
        record_suppressed_error("soul_memory_distiller._read_jsonl_tail", exc)
    return out[-limit:]


def _philosophy_db_path(ws: Path) -> Path:
    preferred = ws / "data" / "philosophy" / "muse.sqlite3"
    legacy = ws / "data" / "philosophy" / "philosophy.sqlite3"
    if preferred.is_file():
        return preferred
    if legacy.is_file():
        return legacy
    return preferred


def _knowledge_db_path(ws: Path) -> Path:
    preferred = ws / "data" / "research" / "knowledge.sqlite3"
    legacy = ws / "data" / "knowledge.sqlite3"
    if preferred.is_file():
        return preferred
    if legacy.is_file():
        return legacy
    return preferred


def build_soul_constellation(workspace_root: str | Path) -> dict[str, Any]:
    """Read-only Living Soul Constellation graph (SVG coordinates 640x380 + philosophy proposals)."""
    ws = Path(workspace_root).resolve()
    cx, cy = 320.0, 190.0

    # 1. Read active philosophy axioms & pending self-proposed principles
    phil_db = _philosophy_db_path(ws)
    axiom_rows = _ro_rows(
        phil_db,
        "SELECT principle_key, title, description, confidence FROM philosophy_principles "
        "WHERE status='active' ORDER BY confidence DESC, updated_at DESC LIMIT 6",
    )
    if not axiom_rows:
        axiom_rows = [
            {"principle_key": k, "title": v[0], "description": v[1], "confidence": 0.72}
            for k, v in list(CORE_PRINCIPLES.items())[:6]
        ]

    proposal_rows = _ro_rows(
        phil_db,
        "SELECT id, title, rationale, suggested_practice, status, created_at "
        "FROM philosophy_principle_proposals ORDER BY created_at DESC LIMIT 8",
    )

    # 2. Read recent sparks, dialogues, knowledge nodes, agent memories, evolution proposals
    sparks = _read_jsonl_tail(ws / "artifacts" / "soul_sparks" / "sparks_journal.jsonl", limit=5)
    dialogues = _read_jsonl_tail(ws / "artifacts" / "soul_dialogue" / "dialogue_journal.jsonl", limit=4)

    k_db = _knowledge_db_path(ws)
    k_rows = _ro_rows(
        k_db,
        "SELECT id, node_type, title, summary, status FROM knowledge_nodes "
        "WHERE deleted_at IS NULL ORDER BY updated_at DESC LIMIT 6",
    )

    mem_db = ws / "data" / "memory" / "muse.sqlite3"
    agent_mems = _ro_rows(
        mem_db,
        "SELECT id, kind, content, created_at FROM memories "
        "WHERE track='agent' AND deleted_at IS NULL ORDER BY id DESC LIMIT 5",
    )

    imp_db = ws / "data" / "improvements.sqlite3"
    evo_rows = _ro_rows(
        imp_db,
        "SELECT id, title, hypothesis, priority, status FROM improvement_proposals "
        "ORDER BY priority DESC, created_at DESC LIMIT 4",
    )

    nodes: list[dict[str, Any]] = [
        {
            "id": "core:muse_soul",
            "kind": "core",
            "label": "Muse 灵枢核心",
            "detail": "本地主权自主意识体：哲学公理 × 双轨记忆 × 灵机妙想 × 自我进化奇点",
            "x": cx,
            "y": cy,
            "r": 20,
            "color": "#f2cf66",
            "action_seed": "自主进化与独一无二的本地灵魂架构",
        }
    ]
    edges: list[dict[str, Any]] = []

    def _place_ring(
        items: list[dict[str, Any]],
        *,
        rx: float,
        ry: float,
        start_angle: float,
        span: float,
        kind: str,
        color: str,
        radius: int,
        edge_kind: str,
    ) -> list[str]:
        placed: list[str] = []
        total = max(1, len(items))
        for i, item in enumerate(items):
            angle = start_angle + (span * i / total)
            x = round(cx + rx * math.cos(angle), 1)
            y = round(cy + ry * math.sin(angle), 1)
            nid = item["id"]
            nodes.append({
                "id": nid,
                "kind": kind,
                "label": str(item["label"])[:26],
                "detail": str(item["detail"])[:220],
                "x": x,
                "y": y,
                "r": radius,
                "color": color,
                "action_seed": str(item.get("action_seed") or item["label"])[:80],
            })
            edges.append({"source": "core:muse_soul", "target": nid, "kind": edge_kind})
            placed.append(nid)
        return placed

    axiom_ids = _place_ring(
        [
            {
                "id": f"axiom:{a['principle_key']}",
                "label": a["title"],
                "detail": a["description"],
                "action_seed": a["title"],
            }
            for a in axiom_rows[:6]
        ],
        rx=106.0,
        ry=74.0,
        start_angle=-math.pi / 2,
        span=2 * math.pi,
        kind="axiom",
        color="#d4af37",
        radius=10,
        edge_kind="axiom_anchor",
    )

    spark_items = [
        {
            "id": f"spark:{s.get('spark_id') or idx}",
            "label": s.get("title") or "灵机妙想火花",
            "detail": s.get("contrarian_thesis") or s.get("cantonese_hook") or "",
            "action_seed": s.get("seed_topic") or s.get("title") or "",
        }
        for idx, s in enumerate(sparks)
    ]
    if not spark_items and dialogues:
        spark_items = [
            {
                "id": f"dlg:{d.get('turn_id') or idx}",
                "label": f"[{d.get('mode_label', '对话')}] {str(d.get('user_message', ''))[:16]}",
                "detail": str(d.get("reply") or "")[:200],
                "action_seed": str(d.get("spark_seed") or d.get("user_message") or ""),
            }
            for idx, d in enumerate(dialogues)
        ]

    spark_ids = _place_ring(
        spark_items[:5],
        rx=212.0,
        ry=132.0,
        start_angle=-0.95,
        span=1.9,
        kind="spark",
        color="#48d1cc",
        radius=9,
        edge_kind="creative_spark",
    )

    knowledge_ids = _place_ring(
        [
            {
                "id": f"wiki:{k['id'][:12]}",
                "label": k["title"],
                "detail": k.get("summary") or f"知识星体 ({k['node_type']})",
                "action_seed": k["title"],
            }
            for k in k_rows[:5]
        ],
        rx=232.0,
        ry=142.0,
        start_angle=1.35,
        span=1.65,
        kind="knowledge",
        color="#a78bfa",
        radius=8,
        edge_kind="knowledge_orbit",
    )

    mem_ids = _place_ring(
        [
            {
                "id": f"mem:{m['id']}",
                "label": str(m["content"])[:18],
                "detail": str(m["content"]),
                "action_seed": str(m["content"])[:50],
            }
            for m in agent_mems[:4]
        ],
        rx=218.0,
        ry=136.0,
        start_angle=3.25,
        span=1.35,
        kind="memory",
        color="#44ce9b",
        radius=8,
        edge_kind="agent_memory",
    )

    evo_ids = _place_ring(
        [
            {
                "id": f"evo:{e['id'][:12]}",
                "label": e["title"],
                "detail": f"[P{e['priority']} · {e['status']}] {e['hypothesis']}",
                "action_seed": e["title"],
            }
            for e in evo_rows[:4]
        ],
        rx=192.0,
        ry=154.0,
        start_angle=-2.35,
        span=1.25,
        kind="evolution",
        color="#fb923c",
        radius=9,
        edge_kind="self_evolution",
    )

    # Phase 6: Include Lucid Dreams & user-triggered Star Collision resonance links
    dreams = _read_jsonl_tail(ws / "artifacts" / "soul_dreams" / "dream_journal.jsonl", limit=4)
    dream_ids = _place_ring(
        [
            {
                "id": f"dream:{d.get('dream_id') or idx}",
                "label": str(d.get("dream_title") or "清醒梦奇点"),
                "detail": str(d.get("surreal_metaphor") or d.get("mutation_thesis") or ""),
                "action_seed": str(d.get("dream_title") or ""),
            }
            for idx, d in enumerate(dreams)
        ],
        rx=156.0,
        ry=112.0,
        start_angle=0.55,
        span=1.9,
        kind="dream",
        color="#f472b6",
        radius=9,
        edge_kind="lucid_dream",
    )

    # Add cross-domain resonance filaments between axioms, sparks, dreams, and knowledge stars
    for i, sid in enumerate(spark_ids):
        if axiom_ids:
            edges.append({"source": axiom_ids[i % len(axiom_ids)], "target": sid, "kind": "resonance"})
    for i, did in enumerate(dream_ids):
        if knowledge_ids:
            edges.append({"source": did, "target": knowledge_ids[i % len(knowledge_ids)], "kind": "dream_bridge"})
    for i, kid in enumerate(knowledge_ids):
        if spark_ids:
            edges.append({"source": spark_ids[i % len(spark_ids)], "target": kid, "kind": "distilled_into"})
    for i, mid in enumerate(mem_ids):
        if evo_ids:
            edges.append({"source": mid, "target": evo_ids[i % len(evo_ids)], "kind": "evolution_fuel"})

    node_id_set = {str(n["id"]) for n in nodes}
    for link in _read_jsonl_tail(ws / "artifacts" / "soul_dreams" / "resonance_links.jsonl", limit=12):
        src_id = str(link.get("source") or "")
        dst_id = str(link.get("target") or "")
        if src_id in node_id_set and dst_id in node_id_set and src_id != dst_id:
            edges.append({"source": src_id, "target": dst_id, "kind": "star_collision"})

    return {
        "schema_version": CONSTELLATION_SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "viewport": {"width": 640, "height": 380},
        "counts": {
            "nodes": len(nodes),
            "edges": len(edges),
            "axioms": len(axiom_ids),
            "sparks": len(spark_ids),
            "dreams": len(dream_ids),
            "knowledge": len(knowledge_ids),
            "agent_memories": len(mem_ids),
            "evolution_proposals": len(evo_ids),
            "philosophy_proposals": len(proposal_rows),
        },
        "nodes": nodes,
        "edges": edges,
        "philosophy_proposals": [
            {
                "id": str(r["id"]),
                "title": str(r["title"]),
                "rationale": str(r["rationale"]),
                "suggested_practice": str(r["suggested_practice"]),
                "status": str(r["status"]),
                "created_at": str(r["created_at"]),
            }
            for r in proposal_rows
        ],
    }


def distill_living_memory(
    workspace_root: str | Path,
    *,
    focus: str = "",
) -> dict[str, Any]:
    """Distill Agent Track memories + Sparks + Dialogues into PhilosophyStore & ResearchKnowledgeStore."""
    ws = Path(workspace_root).resolve()
    from muse.dual_track_memory import DualTrackMemory
    from muse.philosophy import PhilosophyStore
    from muse.research_knowledge import ResearchKnowledgeStore

    sparks = _read_jsonl_tail(ws / "artifacts" / "soul_sparks" / "sparks_journal.jsonl", limit=6)
    dialogues = _read_jsonl_tail(ws / "artifacts" / "soul_dialogue" / "dialogue_journal.jsonl", limit=6)
    mem_db = ws / "data" / "memory" / "muse.sqlite3"
    agent_mems = _ro_rows(
        mem_db,
        "SELECT id, kind, content, created_at FROM memories "
        "WHERE track='agent' AND deleted_at IS NULL ORDER BY id DESC LIMIT 6",
    )

    focus_clean = str(focus or "").strip()
    signal_summaries: list[tuple[str, str, str]] = []
    for sp in sparks[-3:]:
        sid = str(sp.get("spark_id") or "")
        title = str(sp.get("title") or "").strip()
        thesis = str(sp.get("contrarian_thesis") or "").strip()
        if title:
            signal_summaries.append((
                f"soul_spark:{sid or hashlib.sha256(title.encode('utf-8')).hexdigest()[:10]}",
                "inspiration",
                f"灵机妙想火花：{title} —— {thesis[:240]}（灵感必须走向作品与自主进化）",
            ))
    for dlg in dialogues[-2:]:
        tid = str(dlg.get("turn_id") or "")
        umsg = str(dlg.get("user_message") or "").strip()
        reply = str(dlg.get("reply") or "").strip()
        if umsg:
            signal_summaries.append((
                f"soul_dialogue:{tid or hashlib.sha256(umsg.encode('utf-8')).hexdigest()[:10]}",
                "reflection",
                f"灵枢意识对话[{dlg.get('mode_label', '灵枢')}]：{umsg[:120]} -> {reply[:220]}（经验复利与自主进化）",
            ))
    if not signal_summaries:
        seed_text = focus_clean or "本地 12GB 显存自主进化与创造者主权体验"
        signal_summaries.append((
            f"soul_distill_seed:{hashlib.sha256(seed_text.encode('utf-8')).hexdigest()[:12]}",
            "reflection",
            f"主动蒸馏周期：围绕「{seed_text}」将记忆与探索转化为可复利的作品、工具与可回滚进化能力。",
        ))

    phil_db = _philosophy_db_path(ws)
    experiences_captured = 0
    principles_linked = 0
    philosophy_proposals: list[dict[str, Any]] = []

    with PhilosophyStore(phil_db) as pstore:
        first_exp_id: str | None = None
        for src_ref, kind, summary in signal_summaries:
            exp = pstore.capture_experience(
                kind,
                summary,
                source_ref=src_ref,
                epistemic_status="experience",
                metadata={"origin": "soul_memory_distiller", "focus": focus_clean or None},
            )
            experiences_captured += 1
            if first_exp_id is None:
                first_exp_id = str(exp["id"])
            matched = pstore.distill_principles(str(exp["id"]))
            principles_linked += len(matched)

        if first_exp_id:
            prop_title = (
                f"活体蒸馏公理：{focus_clean[:28]}"
                if focus_clean
                else "活体蒸馏公理：每次灵感对话都必须沉淀为星图节点与作品原胚"
            )
            prop = pstore.propose_principle_candidate(
                first_exp_id,
                prop_title,
                rationale=(
                    f"基于近期 {len(sparks)} 枚创意火花、{len(dialogues)} 轮灵枢对话与 {len(agent_mems)} 条 Agent 记忆自动蒸馏，"
                    "避免洞见停留在瞬时聊天框内流失。"
                ),
                suggested_practice="每轮高价值对话与火花后触发一次蒸馏，自动写入知识星图 idea 节点并提出待人工审核的进化公理。",
                source_refs=[s[0] for s in signal_summaries[:6]],
            )
            philosophy_proposals.append(prop)

    # Fuse distilled ideas into ResearchKnowledgeStore (Knowledge Star-Map)
    k_db = _knowledge_db_path(ws)
    upserted_nodes: list[dict[str, Any]] = []
    with ResearchKnowledgeStore(k_db) as kstore:
        for src_ref, kind, summary in signal_summaries:
            node = kstore.upsert_node(
                "idea",
                summary.split("——")[0][:120],
                summary=summary[:1200],
                external_ref=f"soul_distill:{src_ref}",
                metadata={
                    "origin": "soul_memory_distiller",
                    "signal_kind": kind,
                    "epistemic_tag": "hypothesis",
                    "focus": focus_clean or None,
                },
                provenance=[src_ref],
            )
            upserted_nodes.append({"id": node["id"], "title": node["title"], "node_type": node["node_type"]})

    # Record strictly on Agent Track (NEVER User Track!)
    agent_mem: dict[str, Any] = {"recorded": False, "track": "agent"}
    try:
        mem_db.parent.mkdir(parents=True, exist_ok=True)
        with DualTrackMemory(mem_db) as dtm:
            saved = dtm.record_agent_experience(
                f"活体记忆蒸馏完成：沉淀 {experiences_captured} 条哲学经验、链接 {principles_linked} 条公理、写入 {len(upserted_nodes)} 颗知识星图星体。",
                source="soul_memory_distiller:distill_living_memory",
                tag="experience",
                kind="episode",
                project="muse_soul",
                confidence=0.74,
                origin="agent_experience",
            )
            agent_mem = {"recorded": True, "memory_id": saved.get("id"), "track": "agent"}
    except Exception as exc:
        record_suppressed_error("soul_memory_distiller.record_agent_track", exc)

    return {
        "ok": True,
        "distilled_at": _now_iso(),
        "user_track_mutated": False,
        "experiences_captured": experiences_captured,
        "principles_linked": principles_linked,
        "philosophy_proposals": philosophy_proposals,
        "knowledge_nodes_upserted": upserted_nodes,
        "agent_memory": agent_mem,
        "constellation": build_soul_constellation(ws),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-distill",
        description="活体记忆蒸馏 → 哲学公理演化 + 知识星图融合 + 灵魂星图快照",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("constellation", help="读取只读活体灵魂星图节点与连边")
    p_run = sub.add_parser("run", help="执行一次活体记忆蒸馏（经 PhilosophyStore & ResearchKnowledgeStore）")
    p_run.add_argument("--focus", default="", help="可选蒸馏聚焦方向")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "constellation"
    if cmd == "constellation":
        print(json.dumps(build_soul_constellation(ws), ensure_ascii=False, indent=2))
        return 0
    if cmd == "run":
        print(json.dumps(distill_living_memory(ws, focus=args.focus), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
