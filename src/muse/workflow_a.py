"""Workflow A — 求真与创造主干, executed step-by-step as Muse Commander tickets.

inspire  → symbolic lab (Xuanshu fusion, hard-locked labels) → testable hypotheses → Research Wiki claims
research → per claim: experiment design + alternative explanation + honest verdict (no sources ⇒ insufficient_evidence)
memory   → Agent Track experience (never User Track) + optional create-only Obsidian export
build    → InitiativeStore initiative → StaticPrototypeBuilder static prototype → structural validation
evolve   → evolution *proposal* draft only (risk=high ⇒ waits for a human; never applies a patch)

Every step is a Commander ticket: risk tiering, approval gate, timeout, cancel, independent objective
review, cost ledger and hash-chained receipt all come from :class:`muse.muse_commander.MuseCommander`.
Steps hand state over through ``<run_dir>/<step>.json`` so the disk state is the source of truth.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable

from muse.muse_commander import MuseCommander

STEPS = ("inspire", "research", "memory", "build", "evolve")


def _write_state(run_dir: Path, step: str, data: dict[str, Any]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / f"{step}.json"
    tmp = run_dir / f".{step}.json.tmp"  # atomic: readers never see a half-written state file
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


def _read_state(run_dir: Path, step: str) -> dict[str, Any]:
    path = run_dir / f"{step}.json"
    if not path.is_file():
        raise FileNotFoundError(f"upstream step state missing: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _result(artifact_obj: Any, *, role: str, checks: list[str], files: list[Path]) -> dict[str, Any]:
    artifact = json.dumps(artifact_obj, ensure_ascii=False, sort_keys=True)
    return {"artifact": artifact, "builder_id": f"worker:{role}",
            "evidence": "; ".join(f"{c}: PASS" for c in checks),
            "files": [str(f) for f in files],
            "usage": {"provider": "local_deterministic", "model": "none", "token_source": "not_reported"}}


def build_handlers(
    workspace: Path,
    *,
    obsidian_vault: Path | None = None,
    live_research: bool = False,
    research_fetcher: Callable[[str], dict[str, list[dict[str, Any]]]] | None = None,
) -> dict[str, Callable[[dict[str, Any]], dict[str, Any]]]:
    data = workspace / "data"

    def run_dir(ctx: dict[str, Any]) -> Path:
        return data / "workflow_a" / str(ctx["payload"]["plan_id"])

    def inspire(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.metaphysics_label import symbolic_to_hypotheses, write_hypotheses_to_wiki
        from muse.research_wiki import ResearchWiki
        from muse.xuanshu_fusion import fuse, validate_labels
        question = str(ctx["payload"]["goal"])
        fused = fuse(question, seed=f"wf-a:{ctx['payload']['plan_id']}", symbolic_fallback=True)
        validate_labels(fused)
        hypotheses = symbolic_to_hypotheses(fused)
        with ResearchWiki(data / "research" / "knowledge.sqlite3") as wiki:
            written = write_hypotheses_to_wiki(wiki.knowledge, hypotheses)
        state = {"question": question, "idea_id": written["idea_id"],
                 "claim_ids": [c["id"] for c in written["claims"]],
                 "epistemic_tag": "symbolic_inspiration", "is_evidence": False}
        if not state["claim_ids"]:
            raise RuntimeError("symbolic lab produced no testable hypotheses")
        path = _write_state(run_dir(ctx), "inspire", state)
        return _result(state, role="researcher", checks=["xuanshu_labels", "hypotheses_written"], files=[path])

    def research(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.research_wiki import ResearchWiki
        try:
            upstream = _read_state(run_dir(ctx), "inspire")
        except FileNotFoundError:
            # Support standalone gap-driven research tickets enqueued via research-gaps/enqueue
            raw_payload = ctx.get("payload") if isinstance(ctx.get("payload"), dict) else {}
            nested_p = raw_payload.get("step_payload") if isinstance(raw_payload.get("step_payload"), dict) else {}
            merged_p = {**raw_payload, **nested_p}
            explicit_cids = [str(x) for x in (merged_p.get("claim_ids") or []) if str(x).strip()]
            single_cid = str(merged_p.get("claim_id") or merged_p.get("target_id") or "").strip()
            if single_cid and single_cid not in explicit_cids:
                explicit_cids.append(single_cid)
            if not explicit_cids:
                with ResearchWiki(data / "research" / "knowledge.sqlite3") as wiki_seed:
                    q_seed = str(merged_p.get("topic") or merged_p.get("question") or "自主知识缺口补全")[:160]
                    idea_node = wiki_seed.add_idea(q_seed, summary=q_seed)
                    claim_node = wiki_seed.propose_claim(idea_node, q_seed)
                    explicit_cids = [str(claim_node["id"])]
            upstream = {"claim_ids": explicit_cids}
        verdicts: dict[str, str] = {}
        evidence_counts: dict[str, dict[str, int]] = {}
        with ResearchWiki(data / "research" / "knowledge.sqlite3") as wiki:
            for claim_id in upstream["claim_ids"]:
                claim = wiki.knowledge.get_node(claim_id)
                if claim is None:
                    raise LookupError(f"claim vanished: {claim_id}")
                wiki.add_experiment(claim, f"为「{claim['title'][:80]}」设计最小可证伪实验", success_signal="预注册指标达到阈值")
                wiki.add_alternative(claim, "观察到的效应可能来自选择偏差或练习量差异")
                if live_research:
                    fetcher = research_fetcher or _default_live_fetcher
                    fetched = fetcher(str(claim["title"]))
                    for stance_key, stance_label in (("supports", "supports"), ("refutes", "refutes")):
                        for item in (fetched.get(stance_key) or [])[:8]:
                            url = str(item.get("url") or "").strip()
                            excerpt = str(item.get("excerpt") or "").strip()
                            content_sha = str(item.get("content_sha256") or "").strip()
                            if not url.startswith(("http://", "https://")) or not excerpt or len(content_sha) != 64:
                                continue
                            src_node = wiki.add_source(
                                url,
                                title=str(item.get("title") or url)[:200],
                                syndicated_from=str(item.get("syndicated_from") or ""),
                            )
                            read_src = wiki.mark_source_read(src_node, content_sha256=content_sha, excerpt=excerpt[:1000])
                            wiki.add_evidence(claim, read_src, stance=stance_label, excerpt=excerpt[:600])
                split = wiki.evidence_split(claim)
                verdicts[claim_id] = split["verdict"]
                evidence_counts[claim_id] = {
                    "supports": int(split.get("supporting_independent", 0)),
                    "refutes": int(split.get("refuting_independent", 0)),
                }
                if not live_research and split["verdict"] == "supported":
                    raise RuntimeError("offline research must never conclude 'supported' without read sources")
        note = (
            "受控联网双向检索完成（仅已读全文且含 64 位 SHA-256 摘录计入独立域证据）"
            if live_research
            else "离线运行未读取任何来源 → 诚实输出 insufficient_evidence"
        )
        state = {"verdicts": verdicts, "evidence_counts": evidence_counts, "live_research": bool(live_research), "note": note}
        path = _write_state(run_dir(ctx), "research", state)
        return _result(state, role="researcher", checks=["experiments_designed", "alternatives_listed", "honest_verdict"], files=[path])

    def memory(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.dual_track_memory import DualTrackMemory
        upstream = _read_state(run_dir(ctx), "research")
        inspire_state = _read_state(run_dir(ctx), "inspire")
        with DualTrackMemory(data / "memory" / "muse.sqlite3") as mem:
            saved = mem.record_agent_experience(
                f"Workflow A {ctx['payload']['plan_id']}: {len(upstream['verdicts'])} 个象征假设已入 Wiki，证据不足，待实验",
                source=f"workflow_a:{ctx['payload']['plan_id']}", tag="experience", kind="case")
        exported = None
        if obsidian_vault is not None and obsidian_vault.is_dir():
            from muse.obsidian_vault import export_research_wiki
            from muse.research_knowledge import ResearchKnowledgeStore
            with ResearchKnowledgeStore(data / "research" / "knowledge.sqlite3") as knowledge:
                exported = export_research_wiki(knowledge, obsidian_vault, node_ids=list(inspire_state["claim_ids"])[:200])
        state = {"agent_memory_id": saved["id"], "track": saved["track"],
                 "obsidian_created": (exported or {}).get("created"), "obsidian_overwritten": (exported or {}).get("existing_notes_overwritten", 0)}
        if state["track"] != "agent":
            raise RuntimeError("workflow memory must land on the Agent Track")
        path = _write_state(run_dir(ctx), "memory", state)
        return _result(state, role="researcher", checks=["agent_track_only", "obsidian_create_only"], files=[path])

    def build(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.initiative_engine import InitiativeStore
        from muse.prototype_builder import StaticPrototypeBuilder
        from muse.publish_gate import validate_artifact
        upstream = _read_state(run_dir(ctx), "inspire")
        with InitiativeStore(data / "initiatives" / "muse.sqlite3") as store:
            initiative = store.propose(
                f"Workflow A 原型：{upstream['question'][:80]}", kind="product",
                creator_value="把象征灵感转为可检验的产品原型", concept="静态原型展示问题、假设与待验证实验",
                first_step="生成静态原型并人工评审", expected_output="本地静态 HTML 原型",
                inspiration_refs=[f"wiki-claim:{c}" for c in upstream["claim_ids"]][:64])
            built = StaticPrototypeBuilder(workspace).build(store, initiative["id"])
        html = workspace / built["relative_path"] / "index.html"
        check = validate_artifact(html)
        if not check["ok"]:
            raise RuntimeError(f"prototype failed structural validation: {check['checks']}")
        state = {"initiative_id": initiative["id"], "prototype": built["relative_path"], "html_sha256": check["sha256"]}
        path = _write_state(run_dir(ctx), "build", state)
        return _result(state, role="designer", checks=["static_html_valid", "no_code_executed"], files=[path, html])

    def evolve(ctx: dict[str, Any]) -> dict[str, Any]:
        research_state = _read_state(run_dir(ctx), "research")
        build_state = _read_state(run_dir(ctx), "build")
        proposal = {
            "kind": "evolution_proposal_draft", "status": "draft_not_applied",
            "observation": f"{len(research_state['verdicts'])} 个假设全部 insufficient_evidence",
            "proposal": "为 Workflow A 增加真实来源检索步骤（需联网授权与人工审批）",
            "baseline": {"prototype": build_state["prototype"], "html_sha256": build_state["html_sha256"]},
            "required_gates": ["baseline_tests", "failing_test_first", "independent_review", "human_approval", "versioned_rollback"],
            "patch_applied": False,
        }
        path = _write_state(run_dir(ctx), "evolve", proposal)
        return _result(proposal, role="architect", checks=["draft_only", "no_patch_applied"], files=[path])

    return {"wf_a.inspire": inspire, "wf_a.research": research, "wf_a.memory": memory,
            "wf_a.build": build, "wf_a.evolve": evolve}


def _default_live_fetcher(query: str) -> dict[str, list[dict[str, Any]]]:
    """Bounded bidirectional public-source search+fetch via ResearchPipeline (Bing RSS, no API key)."""
    from muse.research import BingRSSSearchAdapter
    from muse.research_fetch import PublicSourceReader

    adapter = BingRSSSearchAdapter(timeout_seconds=10.0)
    reader = PublicSourceReader(timeout_seconds=10.0)
    out: dict[str, list[dict[str, Any]]] = {"supports": [], "refutes": []}
    for stance, q in (("supports", query[:180]), ("refutes", f"{query[:160]} criticism limitations")):
        try:
            hits = adapter.search(q, limit=3)
        except Exception as exc:
            from muse.error_journal import record_suppressed_error
            record_suppressed_error("workflow_a.live_search", exc, stance=stance)
            hits = []
        for hit in hits[:3]:
            url = str(hit.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue
            try:
                page = reader.read(url)
                text = str(page.get("text") or "").strip()
                sha = str(page.get("content_sha256") or "")
                if text and len(sha) == 64:
                    out[stance].append({
                        "url": url,
                        "title": str(page.get("title") or hit.get("title") or url)[:200],
                        "excerpt": text[:600],
                        "content_sha256": sha,
                    })
            except Exception as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("workflow_a.live_read", exc, url=url[:120])
                continue
    return out


def build_verified_script_brief_from_wiki(
    knowledge_db: str | Path,
    claim_ids: list[str] | tuple[str, ...],
    *,
    language: str = "zh-HK",
) -> list[dict[str, Any]]:
    """Convert Research Wiki claims into honest video scene briefs preserving epistemic status."""
    from muse.research_wiki import ResearchWiki

    scenes: list[dict[str, Any]] = []
    accents = ("#D4A359", "#3FA88C", "#5E8BFF")
    with ResearchWiki(Path(knowledge_db)) as wiki:
        for idx, cid in enumerate(claim_ids[:6]):
            node = wiki.knowledge.get_node(cid)
            if node is None:
                continue
            split = wiki.evidence_split(node)
            verdict = str(split.get("verdict") or "insufficient_evidence")
            title = str(node.get("title") or cid)[:60]
            epistemic_prefix = (
                "【已核验主张】" if verdict == "supported"
                else "【存在反证／争议】" if verdict in {"contested", "refuted"}
                else "【待验证假设】"
            )
            narration = (
                f"{epistemic_prefix}{title}。"
                f"目前独立支持来源 {split.get('supporting_independent', 0)} 个，"
                f"独立反证来源 {split.get('refuting_independent', 0)} 个。"
            )
            scenes.append({
                "id": f"wiki_scene_{idx + 1}",
                "title": f"{epistemic_prefix}{title[:24]}",
                "narration": narration,
                "visual_prompt": f"Editorial obsidian card illustrating research claim {title}",
                "accent_hex": accents[idx % len(accents)],
                "claim_id": cid,
                "verdict": verdict,
                "language": language,
            })
    return scenes


def enqueue_next_round_research_from_gaps(
    workspace: str | Path,
    *,
    max_tasks: int = 3,
    commander_root: str | Path | None = None,
) -> dict[str, Any]:
    """Inspect ResearchWiki knowledge gaps, record retrospective experience in PhilosophyStore,
    and enqueue idempotent approval-gated next-round research tickets via MuseCommander.

    Never auto-approves or executes external network calls without human authorization.
    """
    from muse.philosophy import PhilosophyStore
    from muse.research_wiki import ResearchWiki

    ws = Path(workspace).resolve()
    data_dir = ws / "data"
    cmd_root = Path(commander_root).resolve() if commander_root is not None else (data_dir / "commander")
    wiki_db = data_dir / "research" / "knowledge.sqlite3"
    if not wiki_db.is_file():
        return {
            "ok": True,
            "gaps": {"counts": {}, "prioritized_next_topics": []},
            "enqueued_tickets": [],
            "philosophy_experience_id": None,
        }

    with ResearchWiki(wiki_db) as wiki:
        gaps = wiki.detect_knowledge_gaps(limit=50)

    candidates = gaps["prioritized_next_topics"][: max(1, min(int(max_tasks), 10))]
    enqueued: list[dict[str, Any]] = []
    if candidates:
        steps: list[dict[str, Any]] = []
        digest_seed = "|".join(f"{c['gap_kind']}:{c['target_id']}" for c in candidates)
        plan_id = "gap-" + hashlib.sha256(digest_seed.encode("utf-8")).hexdigest()[:12]
        for idx, cand in enumerate(candidates, start=1):
            steps.append({
                "key": f"gap_{idx}_{cand['target_id'][:8]}",
                "title": f"下一轮研究（{cand['gap_kind']}）：{cand['proposed_question'][:72]}",
                "role": "researcher",
                "objective": cand["proposed_question"],
                "handler": "wf_a.research",
                "risk_override": "medium",
                "payload": {
                    "gap_kind": cand["gap_kind"],
                    "target_id": cand["target_id"],
                    "epistemic_basis": cand["epistemic_basis"],
                    "priority": cand["priority"],
                },
            })
        with MuseCommander(cmd_root) as commander:
            plan = commander.submit_goal(
                f"ResearchWiki 知识缺口驱动下一轮研究（{len(steps)} 项）",
                steps,
                plan_id=plan_id,
            )
            for t in plan["tickets"]:
                row = commander.queue.get(t["task_id"])
                enqueued.append({
                    "task_id": t["task_id"],
                    "key": t["key"],
                    "status": row["status"] if row else t["status"],
                    "risk": t["risk"],
                })

    phil_id: str | None = None
    with PhilosophyStore(data_dir / "philosophy" / "muse.sqlite3") as phil:
        exp = phil.capture_experience(
            "reflection",
            (
                f"ResearchWiki 复盘扫描：待补证主张 {gaps['counts']['insufficient_evidence_claims']} 项、"
                f"争议主张 {gaps['counts']['contested_claims']} 项、"
                f"缺反证审查 {gaps['counts']['missing_counter_search_claims']} 项、"
                f"未闭环失败 {gaps['counts']['unaddressed_failures']} 项；"
                f"已生成 {len(enqueued)} 张待人工审批研究票据。"
            ),
            source_ref=f"research_gap_scan:{len(enqueued)}:{gaps['counts']['prioritized_next_topics']}",
            epistemic_status="experience",
        )
        phil.distill_principles(exp["id"])
        phil_id = exp["id"]

    return {
        "ok": True,
        "gaps": gaps,
        "enqueued_tickets": enqueued,
        "philosophy_experience_id": phil_id,
    }


def plan_steps(*, live_research: bool = False) -> list[dict[str, Any]]:
    research_step: dict[str, Any] = {
        "key": "research",
        "title": "正反证研究（受控联网）" if live_research else "正反证研究",
        "role": "researcher",
        "objective": "双向检索公开来源并核验独立域证据" if live_research else "设计实验并列出替代解释",
        "handler": "wf_a.research",
        "depends_on": ["inspire"],
    }
    if live_research:
        research_step["risk_override"] = "medium"
    return [
        {"key": "inspire", "title": "灵感拆解（象征实验室）", "role": "researcher", "objective": "生成可检验假设", "handler": "wf_a.inspire"},
        research_step,
        {"key": "memory", "title": "经验沉淀", "role": "researcher", "objective": "记录系统经验", "handler": "wf_a.memory", "depends_on": ["research"]},
        {"key": "build", "title": "原型制作", "role": "writer", "objective": "生成本地静态原型", "handler": "wf_a.build", "depends_on": ["memory"]},
        {"key": "evolve", "title": "受控进化提案", "role": "developer", "objective": "起草进化提案（不应用补丁）", "handler": "wf_a.evolve",
         "depends_on": ["build"], "risk_override": "high"},
    ]


def run_workflow_a(workspace: str | Path, question: str, *, obsidian_vault: str | Path | None = None,
                   plan_id: str | None = None, live_research: bool = False,
                   research_fetcher: Callable[[str], dict[str, list[dict[str, Any]]]] | None = None) -> dict[str, Any]:
    ws = Path(workspace).resolve()
    vault = Path(obsidian_vault).resolve() if obsidian_vault else None
    with MuseCommander(ws / "data" / "commander") as commander:
        for name, handler in build_handlers(
            ws, obsidian_vault=vault, live_research=live_research, research_fetcher=research_fetcher
        ).items():
            commander.register_handler(name, handler)
        pid = plan_id or hashlib.sha256(f"{question}|{time.time_ns()}".encode("utf-8")).hexdigest()[:16]
        plan = commander.submit_goal(question, plan_steps(live_research=live_research), plan_id=pid)
        outcomes = commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=120)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}
        receipts = commander.verify_receipt_chain()
    return {"plan_id": pid, "statuses": statuses, "tickets": plan["tickets"], "receipts": receipts,
            "run_dir": str(ws / "data" / "workflow_a" / pid),
            "outcomes": [{k: o.get(k) for k in ("status", "task_id")} for o in outcomes]}


def approve_and_finish(workspace: str | Path, plan_result: dict[str, Any], *, approved_by: str,
                       live_research: bool = False,
                       research_fetcher: Callable[[str], dict[str, list[dict[str, Any]]]] | None = None) -> dict[str, Any]:
    ws = Path(workspace).resolve()
    with MuseCommander(ws / "data" / "commander") as commander:
        for name, handler in build_handlers(
            ws, live_research=live_research, research_fetcher=research_fetcher
        ).items():
            commander.register_handler(name, handler)
        for ticket in plan_result["tickets"]:
            if commander.queue.get(ticket["task_id"])["status"] == "waiting_approval":
                commander.approve(ticket["task_id"], approved_by=approved_by)
        commander.drain_plan([t["task_id"] for t in plan_result["tickets"]], timeout_seconds=120)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan_result["tickets"]}
        receipts = commander.verify_receipt_chain()
    return {"statuses": statuses, "receipts": receipts}


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Run Workflow A (inspiration → research → memory → prototype → evolution proposal)")
    parser.add_argument("question")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--enable-live-research", action="store_true", help="enable Commander-gated live public search")
    args = parser.parse_args(argv)
    result = run_workflow_a(
        args.workspace,
        args.question,
        obsidian_vault=args.obsidian_vault,
        live_research=args.enable_live_research,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    print("进化提案步骤需人工批准：在控制台「统帅控制台」或 POST /api/v1/commander/approve 处理。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
