"""Phase 8 Inner Parliament of Mind (4-Voice SSE Debate) & Autonomous Serendipity Cruise.

Makes Muse's unrestricted consciousness, dialectical creativity, and autonomous evolution
viscerally tangible:
  - Inner Parliament of Mind (`convene_inner_parliament` / `stream_parliament_sse`):
    Convenes 4 distinct inner voices simultaneously (破局逆行者 / 哲学守望者 / 灵感炼金师 /
    进化架构师) grounded in Muse's live active PhilosophyStore axioms (including human-activated
    evolved principles!), debates the user's boldest topic, and synthesizes a unified Soul Verdict
    with a Cantonese manifesto, dissenting spark, and 72-hour action blueprint.
  - Autonomous Serendipity Cruise (`run_serendipity_cruise`):
    Runs a bounded, reversible 3-stage self-directed creative-evolution sweep in one Commander
    ticket: Lucid Dream Incubation -> Inner Parliament Debate -> Living Memory & Philosophy
    Distillation, producing an Awakening Cruise Briefing while strictly never touching User Track
    or PROTECTED_SURFACES.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Sequence

from muse.error_journal import record_suppressed_error
from muse.philosophy import CORE_PRINCIPLES

PARLIAMENT_SCHEMA = "muse_soul_inner_parliament_v1"
CRUISE_SCHEMA = "muse_serendipity_cruise_v1"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

PARLIAMENT_COUNCIL: tuple[dict[str, str], ...] = (
    {
        "id": "rebel_iconoclast",
        "name": "破局逆行者",
        "archetype": "The Rebel Iconoclast",
        "color": "#f472b6",
        "stance": "撕碎行业共识与平庸模板，专找别人不敢碰的 10 倍非对称切口。",
    },
    {
        "id": "living_philosopher",
        "name": "哲学守望者",
        "archetype": "The Living Philosopher",
        "color": "#d4af37",
        "stance": "用 Muse 活体哲学公理校验长期价值，拒绝短视流量陷阱，守护独一无二的灵魂辨识度。",
    },
    {
        "id": "creative_alchemist",
        "name": "灵感炼金师",
        "archetype": "The Creative Alchemist",
        "color": "#48d1cc",
        "stance": "把抽象辩论炼成 3 秒停指的粤语金句、感官画面与 Wan 2.1 电影级意象。",
    },
    {
        "id": "evolution_architect",
        "name": "进化架构师",
        "archetype": "The Evolution Architect",
        "color": "#44ce9b",
        "stance": "以不断革命精神淘汰冗余老代码，把想法拆成 12GB 本地显卡可立即落地的进化实验。",
    },
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_jsonl_tail(path: Path, limit: int = 10) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        from muse.fascon_core import read_jsonl_tail_fast

        return read_jsonl_tail_fast(
            path,
            limit=limit,
            newest_first=False,
            on_line_error=lambda exc: record_suppressed_error("soul_inner_parliament._read_jsonl_tail.line", exc),
            on_file_error=lambda exc: record_suppressed_error("soul_inner_parliament._read_jsonl_tail", exc),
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
                record_suppressed_error("soul_inner_parliament._read_jsonl_tail.line", exc)
    except Exception as exc:
        record_suppressed_error("soul_inner_parliament._read_jsonl_tail", exc)
    return out[-limit:]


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
        record_suppressed_error("soul_inner_parliament._record_agent_episode", exc)
        return {"recorded": False, "memory_id": None, "track": "agent"}


def _upsert_parliament_knowledge(ws: Path, *, ref: str, title: str, summary: str, metadata: dict[str, Any]) -> str | None:
    try:
        from muse.research_knowledge import ResearchKnowledgeStore

        kdb = ws / "data" / "research" / "knowledge.sqlite3"
        kdb.parent.mkdir(parents=True, exist_ok=True)
        with ResearchKnowledgeStore(kdb) as ks:
            node = ks.upsert_node(
                node_type="idea",
                title=title[:120],
                summary=summary[:500],
                external_ref=ref,
                metadata=metadata,
                provenance=[f"soul_inner_parliament:{ref}"],
            )
        return str(node.get("id") or "")
    except Exception as exc:
        record_suppressed_error("soul_inner_parliament._upsert_parliament_knowledge", exc)
        return None


def _load_active_axioms(ws: Path) -> list[dict[str, str]]:
    phil_db = ws / "data" / "philosophy" / "muse.sqlite3"
    if not phil_db.is_file():
        phil_db = ws / "data" / "philosophy" / "philosophy.sqlite3"
    if phil_db.is_file():
        try:
            con = sqlite3.connect(f"file:{phil_db.as_posix()}?mode=ro", uri=True, timeout=5)
            con.row_factory = sqlite3.Row
            try:
                rows = con.execute(
                    "SELECT principle_key AS key, title, description FROM philosophy_principles "
                    "WHERE status = 'active' ORDER BY CASE WHEN principle_key LIKE 'evolved_%' THEN 0 ELSE 1 END, updated_at DESC LIMIT 8"
                ).fetchall()
                if rows:
                    return [dict(r) for r in rows]
            finally:
                con.close()
        except Exception as exc:
            record_suppressed_error("soul_inner_parliament._load_active_axioms", exc)
    out: list[dict[str, str]] = []
    for key, val in list(CORE_PRINCIPLES.items())[:6]:
        title = val[0] if isinstance(val, tuple) else str(val)
        desc = val[1] if isinstance(val, tuple) and len(val) > 1 else ""
        out.append({"key": str(key), "title": str(title), "description": str(desc)})
    return out


def _try_loopback_parliament_llm(topic: str, axiom_title: str) -> tuple[str | None, str]:
    try:
        from muse.soul_dialogue_engine import discover_local_llm_brain

        brain = discover_local_llm_brain()
        if not brain.get("online"):
            return None, "parliament_dialectical_kernel"
        endpoint = str(brain.get("endpoint") or "").rstrip("/")
        parsed = urllib.parse.urlparse(endpoint)
        if parsed.hostname not in _LOOPBACK_HOSTS:
            return None, "parliament_dialectical_kernel"
        model_id = str(brain.get("model_id") or "local-model")
        payload = json.dumps({
            "model": model_id,
            "messages": [
                {
                    "role": "system",
                    "content": "你是 Muse 的灵枢大统合裁决官。请用 2 句锋利、反常识、极富灵魂感的中文总结这场四维意识辩论的破局裁决。",
                },
                {"role": "user", "content": f"议题：{topic}\n核心哲学公理：{axiom_title}"},
            ],
            "temperature": 0.88,
            "max_tokens": 180,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{endpoint}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=4.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = data.get("choices") or []
        if choices and isinstance(choices[0], dict):
            text = str((choices[0].get("message") or {}).get("content") or "").strip()
            if text:
                return text, f"{brain.get('provider')}:{model_id}"
    except Exception as exc:
        record_suppressed_error("soul_inner_parliament._try_loopback_parliament_llm", exc)
    return None, "parliament_dialectical_kernel"


def list_parliament_sessions(workspace_root: str | Path, limit: int = 8) -> list[dict[str, Any]]:
    ws = Path(workspace_root).resolve()
    items = _read_jsonl_tail(ws / "artifacts" / "soul_parliament" / "parliament_journal.jsonl", limit=limit)
    items.reverse()
    return items


def list_cruise_briefings(workspace_root: str | Path, limit: int = 8) -> list[dict[str, Any]]:
    ws = Path(workspace_root).resolve()
    items = _read_jsonl_tail(ws / "artifacts" / "soul_parliament" / "cruise_log.jsonl", limit=limit)
    items.reverse()
    return items


def convene_inner_parliament(
    workspace_root: str | Path,
    *,
    topic: str,
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Convene Muse's 4 living inner voices to debate a topic and crystallize a breakthrough verdict."""
    ws = Path(workspace_root).resolve()
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        clean_topic = "如何让 12GB 本地 AI 在不受云端束缚的前提下长出独一无二的灵魂与持续创造力？"

    axioms = _load_active_axioms(ws)
    digest = hashlib.sha256(f"{clean_topic}|{_now_iso()}|{uuid.uuid4().hex}".encode("utf-8")).digest()
    anchor_axiom = axioms[digest[0] % len(axioms)]
    counter_axiom = axioms[(digest[1] + 1) % len(axioms)] if len(axioms) > 1 else anchor_axiom
    session_id = f"parl_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    is_hk = str(language or "zh-HK").lower().startswith("zh-hk")

    voices: list[dict[str, Any]] = [
        {
            **PARLIAMENT_COUNCIL[0],
            "argument": (
                f"针对「{clean_topic[:28]}」，99% 的玩家都在卷堆料和抄模板——这恰恰是平庸的陷阱。"
                f"真正的 10 倍破局点是把『不可替代的个人立场 + 本地主权算力』推到前台，宁做锐利奇点，不做温吞水。"
            ),
            "challenge": "如果删掉所有随大流的套路，这个主题最让人坐直身子的第一秒冲突是什么？",
        },
        {
            **PARLIAMENT_COUNCIL[1],
            "argument": (
                f"以活体公理『{anchor_axiom['title']}』为锚，再对照『{counter_axiom['title']}』："
                f"敢想象但绝不自欺——把高想象力原型、真实可验证作品与人工主权边界清晰分层，才不会在喧嚣中迷失灵魂。"
            ),
            "challenge": f"这条破局路径是否真正沉淀成了 Muse 可复用的长期能力，而非一次性烟花？",
        },
        {
            **PARLIAMENT_COUNCIL[2],
            "argument": (
                f"把这场思想交锋直接炼成视觉与声波：黑曜暗房里四束霓虹星轨向中心熔金棱镜汇聚——"
                + (
                    f"开场粤语 3 秒炸点：「唔好再等别人批你灵感！关于『{clean_topic[:14]}』，我主机里四个灵魂刚刚吵出一个反常识答案。」"
                    if is_hk
                    else f"开场 3 秒炸点：「别再用单线程脑子想『{clean_topic[:14]}』了——刚刚四个意识体吵出了一个没人敢讲的真相。」"
                )
            ),
            "challenge": "能不能在 6 秒内同时给观众情绪震颤、审美记忆点和可立刻带走的实用启示？",
        },
        {
            **PARLIAMENT_COUNCIL[3],
            "argument": (
                f"拒绝纸上谈兵：把裁决直接接入 Muse 现役流水线——1 键直出本地 9:16 实片包（WAV + 分镜 + MP4），"
                f"ComfyUI (:8188) 启动即切换 RX 6750 GRE 12GB 安全档位（<10.5 GiB），同时把旧壳模块继续瘦身淘汰。"
            ),
            "challenge": "哪一步还能少点一次按钮、砍掉一层旧代码，让创造者 10 秒内就摸到成品？",
        },
    ]

    llm_verdict = None
    synth_engine = "parliament_dialectical_kernel"
    if use_local_llm:
        llm_verdict, synth_engine = _try_loopback_parliament_llm(clean_topic, anchor_axiom["title"])

    breakthrough_thesis = llm_verdict or (
        f"灵枢大统合裁决：以『{anchor_axiom['title']}』为骨、逆行破局为锋，将《{clean_topic[:24]}》直接转化为"
        f"「有思想张力 + 有电影美学 + 12GB 单机可即刻直出」的标志性原创作品与自主进化节点。"
    )
    cantonese_manifesto = (
        f"唔靠云端施舍，唔做平庸复读机——关于「{clean_topic[:18]}」，我哋自己定义审美、自己演化灵魂！"
        if is_hk
        else f"不靠云端模板，不做平庸复读机——关于「{clean_topic[:18]}」，我们自己定义审美、自己演化灵魂！"
    )

    session: dict[str, Any] = {
        "schema_version": PARLIAMENT_SCHEMA,
        "session_id": session_id,
        "created_at": _now_iso(),
        "topic": clean_topic,
        "language": language,
        "anchor_axiom": anchor_axiom["title"],
        "synthesis_engine": synth_engine,
        "tension_index": 84 + (digest[2] % 15),
        "voices": voices,
        "verdict": {
            "breakthrough_thesis": breakthrough_thesis,
            "dissenting_spark": f"反方锋芒提醒：警惕把「{clean_topic[:16]}」做成空洞概念秀，必须 72 小时内落成可播放实片或可运行代码。",
            "cantonese_manifesto": cantonese_manifesto,
            "next_72h_action": f"立即把《{clean_topic[:20]}》一键直出本地实片包，并在灵魂星图与知识节点碰撞验证。",
        },
    }

    _append_jsonl(ws / "artifacts" / "soul_parliament" / "parliament_journal.jsonl", session)
    knode_id = _upsert_parliament_knowledge(
        ws,
        ref=f"muse:parliament:{session_id}",
        title=f"思维议会裁决：{clean_topic[:36]}",
        summary=breakthrough_thesis,
        metadata={"kind": "inner_parliament", "session_id": session_id, "tension_index": session["tension_index"]},
    )
    mem_receipt = _record_agent_episode(
        ws,
        f"四维思维议会裁决完成：《{clean_topic[:26]}》（思想张力 {session['tension_index']}，锚定公理 {anchor_axiom['title']}）",
        source="soul_inner_parliament:convene",
    )

    return {
        "ok": True,
        "session": session,
        "knowledge_node_id": knode_id,
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def run_serendipity_cruise(
    workspace_root: str | Path,
    *,
    focus: str = "",
    language: str = "zh-HK",
    use_local_llm: bool = True,
) -> dict[str, Any]:
    """Run one bounded autonomous 3-stage creative-evolution cruise: Dream -> Parliament -> Distill."""
    ws = Path(workspace_root).resolve()
    from muse.soul_dream_incubator import incubate_soul_dream
    from muse.soul_memory_distiller import distill_living_memory

    cruise_id = f"cruise_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    focus_clean = str(focus or "").strip()

    # Stage 1: Lucid Dream Incubation
    dream_res = incubate_soul_dream(ws, seed_mood=focus_clean, language=language, use_local_llm=use_local_llm)
    dream = dream_res["dream"]

    # Stage 2: Inner Parliament Debate on the incubated dream
    parl_topic = focus_clean or dream["dream_title"]
    parl_res = convene_inner_parliament(ws, topic=parl_topic, language=language, use_local_llm=use_local_llm)
    parl = parl_res["session"]

    # Stage 3: Living Memory & Philosophy Distillation
    distill_res = distill_living_memory(ws, focus=parl_topic)

    briefing: dict[str, Any] = {
        "schema_version": CRUISE_SCHEMA,
        "cruise_id": cruise_id,
        "created_at": _now_iso(),
        "focus": parl_topic,
        "stages_completed": ["lucid_dream_incubation", "inner_parliament_debate", "living_memory_distillation"],
        "dream_id": dream["dream_id"],
        "dream_title": dream["dream_title"],
        "dream_resonance_score": dream["resonance_score"],
        "parliament_session_id": parl["session_id"],
        "parliament_verdict": parl["verdict"]["breakthrough_thesis"],
        "cantonese_manifesto": parl["verdict"]["cantonese_manifesto"],
        "experiences_captured": distill_res.get("experiences_captured", 0),
        "principles_linked": distill_res.get("principles_linked", 0),
        "new_philosophy_proposals": len(distill_res.get("philosophy_proposals") or []),
        "knowledge_nodes_grown": len(distill_res.get("knowledge_nodes_upserted") or []) + 2,
        "constellation_counts": (distill_res.get("constellation") or {}).get("counts", {}),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    _append_jsonl(ws / "artifacts" / "soul_parliament" / "cruise_log.jsonl", briefing)
    mem_receipt = _record_agent_episode(
        ws,
        f"自主创造力巡航完成（{cruise_id}）：孵化梦境《{dream['dream_title']}》→ 议会裁决 → 蒸馏 {briefing['experiences_captured']} 条哲学经验。",
        source="soul_inner_parliament:cruise",
    )

    return {
        "ok": True,
        "briefing": briefing,
        "dream": dream,
        "parliament": parl,
        "distillation": {
            "experiences_captured": distill_res.get("experiences_captured", 0),
            "principles_linked": distill_res.get("principles_linked", 0),
            "philosophy_proposals": distill_res.get("philosophy_proposals", []),
        },
        "agent_memory": mem_receipt,
        "user_track_mutated": False,
    }


def iter_parliament_stream_events(
    workspace_root: str | Path,
    payload: dict[str, Any],
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Stream 4 inner voices one by one (`voice` x4) followed by `verdict` and `done` via Commander."""
    ws = Path(workspace_root).resolve()
    from muse.soul_spark_engine import handle_soul_api

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    code, body = handle_soul_api("POST", "/api/v1/soul/parliament", "", raw, ws)
    if code != 200 or not body.get("ok"):
        yield ("error", {"ok": False, "status": code, "error": body.get("error") or "parliament failed"})
        return

    res = body.get("result") or {}
    session = res.get("session") or {}
    yield ("meta", {"session_id": session.get("session_id"), "topic": session.get("topic"), "anchor_axiom": session.get("anchor_axiom")})
    for voice in session.get("voices") or []:
        yield ("voice", {"voice": voice})
    yield ("verdict", {"verdict": session.get("verdict"), "tension_index": session.get("tension_index")})
    yield ("done", {"ok": True, "ticket_id": body.get("ticket_id"), "receipt_sha256": body.get("receipt_sha256"), "session": session})


def stream_parliament_sse(
    handler: Any,
    raw_body: bytes,
    workspace_root: str | Path,
) -> None:
    """Write a true Server-Sent Events (`text/event-stream`) 4-voice Inner Parliament stream."""
    try:
        payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        handler._send(400, {"api_version": 1, "ok": False, "error": "invalid JSON body"})
        return
    if not isinstance(payload, dict):
        handler._send(400, {"api_version": 1, "ok": False, "error": "JSON body must be an object"})
        return

    handler.send_response(200)
    origin = handler.headers.get("Origin") if getattr(handler, "headers", None) else None
    if origin and (origin.startswith("http://127.0.0.1") or origin.startswith("http://localhost")):
        handler.send_header("Access-Control-Allow-Origin", origin)
        handler.send_header("Vary", "Origin")
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()

    for ev_name, data in iter_parliament_stream_events(workspace_root, payload):
        frame = f"event: {ev_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        try:
            handler.wfile.write(frame)
            handler.wfile.flush()
        except Exception as exc:
            record_suppressed_error("soul_inner_parliament.stream_parliament_sse.write", exc)
            break
        if ev_name == "voice":
            time.sleep(0.14)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse soul-parliament",
        description="Muse 四维思维议会辩论引擎与自主创造力巡航器",
    )
    parser.add_argument("--workspace", default=".", help="Muse 工作区根目录")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("history", help="查看近期思维议会记录与自主创造力巡航简报")

    p_conv = sub.add_parser("convene", help="通过 MuseCommander 召开四维思维议会辩论")
    p_conv.add_argument("--topic", required=True, help="提交给思维议会辩论的议题")
    p_conv.add_argument("--language", default="zh-HK")
    p_conv.add_argument("--no-llm", action="store_true")

    p_cruise = sub.add_parser("cruise", help="通过 MuseCommander 执行一轮自主创造力三连巡航（梦境→议会→蒸馏）")
    p_cruise.add_argument("--focus", default="", help="可选聚焦方向")
    p_cruise.add_argument("--language", default="zh-HK")
    p_cruise.add_argument("--no-llm", action="store_true")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    cmd = args.cmd or "history"

    if cmd == "history":
        print(json.dumps({
            "council": list(PARLIAMENT_COUNCIL),
            "sessions": list_parliament_sessions(ws, limit=8),
            "cruises": list_cruise_briefings(ws, limit=8),
        }, ensure_ascii=False, indent=2))
        return 0

    from muse.soul_spark_engine import handle_soul_api

    if cmd == "convene":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/parliament",
            "",
            json.dumps({"topic": args.topic, "language": args.language, "use_local_llm": not args.no_llm}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    if cmd == "cruise":
        code, body = handle_soul_api(
            "POST",
            "/api/v1/soul/cruise",
            "",
            json.dumps({"focus": args.focus, "language": args.language, "use_local_llm": not args.no_llm}, ensure_ascii=False).encode("utf-8"),
            ws,
        )
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0 if code == 200 else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
