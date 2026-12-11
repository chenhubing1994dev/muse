"""Live public market candidate discovery and commercial feedback ingestion for commercial_autonomy."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from muse.error_journal import record_suppressed_error
from muse.philosophy import PhilosophyStore
from muse.revenue_ledger import RevenueLedger


def fetch_live_market_candidates(
    *,
    queries: Sequence[dict[str, str]] | None = None,
    fallback_queries: Sequence[dict[str, str]] | None = None,
    adapter: Any | None = None,
    limit_per_query: int = 4,
    min_candidates: int = 10,
    round_number: int = 1,
) -> dict[str, Any]:
    """Zero-seed live public web discovery via BingRSSSearchAdapter (treats all results as untrusted data)."""
    from muse.commercial_autonomy import (
        BingRSSSearchAdapter,
        LIVE_DISCOVERY_FALLBACK_QUERIES,
        LIVE_DISCOVERY_QUERIES,
        WORKFLOW_CANTONESE_VIDEO,
        WORKFLOW_DIGITAL_PRODUCT,
        _clean_live_topic_title,
        _dedupe_key,
        _is_noisy_live_candidate,
        _sanitize_untrusted_text,
        _utc_now,
    )

    searcher = adapter or BingRSSSearchAdapter(timeout=12.0)
    q_specs = list(queries or LIVE_DISCOVERY_QUERIES)
    fb_specs = (
        list(fallback_queries)
        if fallback_queries is not None
        else (list(LIVE_DISCOVERY_FALLBACK_QUERIES) if queries is None else [])
    )
    sources: list[dict[str, Any]] = []
    seeds: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_topics: set[str] = set()
    query_log: list[dict[str, Any]] = []
    filtered_noise_count = 0
    fallback_queries_used = 0

    def _run_query_spec(qspec: dict[str, str], *, is_fallback: bool = False) -> None:
        nonlocal filtered_noise_count, fallback_queries_used
        q_text = str(qspec.get("query") or "").strip()
        if not q_text:
            return
        cat = str(qspec.get("category") or "ai_tech").strip()
        def_wf = str(qspec.get("default_workflow") or WORKFLOW_CANTONESE_VIDEO).strip()
        if is_fallback:
            fallback_queries_used += 1
        try:
            rows = searcher.search(q_text, limit=max(1, min(10, int(limit_per_query))))
            query_log.append({"query": q_text, "ok": True, "result_count": len(rows), "fallback": is_fallback})
        except Exception as exc:
            record_suppressed_error("commercial_autonomy.fetch_live_market_candidates", exc, context={"query": q_text[:80]})
            query_log.append({"query": q_text, "ok": False, "error": f"{type(exc).__name__}: {exc}", "fallback": is_fallback})
            return

        for row in rows:
            if not isinstance(row, dict):
                continue
            url = _sanitize_untrusted_text(row.get("url"), limit=2048)
            raw_title = _sanitize_untrusted_text(row.get("title"), limit=140)
            snippet = _sanitize_untrusted_text(row.get("snippet"), limit=500)
            if not url.startswith(("https://", "http://")) or not raw_title or url in seen_urls:
                continue
            noisy, _noise_reason = _is_noisy_live_candidate(url, raw_title, snippet)
            if noisy:
                filtered_noise_count += 1
                continue
            title = _clean_live_topic_title(raw_title) or raw_title
            dkey = _dedupe_key(title)
            if not dkey or dkey in seen_topics:
                continue
            seen_urls.add(url)
            seen_topics.add(dkey)

            idx = len(sources) + 1
            sid = f"live-src-{idx:02d}"
            is_first_party = any(dom in url.lower() for dom in ("github.com", "huggingface.co", "docs.", "ollama.com", "lmstudio.ai"))
            sources.append(
                {
                    "source_id": sid,
                    "source_name": title,
                    "url": url,
                    "captured_at": _utc_now(),
                    "supported_claim": snippet or f"Public listing: {title}",
                    "reliability": "high" if is_first_party else "medium",
                    "is_first_party": is_first_party,
                    "possible_counter_evidence": "公开搜索结果仅代表主题存在讨论，不代表真实付费转化或自然播放量。",
                    "unverified_assumptions": ["真实搜索量、竞品销量与转化率均为 unknown"],
                }
            )

            lowered = f"{title} {snippet}".lower()
            if any(k in lowered for k in ("template", "checklist", "kit", "pricing", "guide", "notion", "obsidian", "mcp")):
                wf = WORKFLOW_DIGITAL_PRODUCT
            elif any(k in lowered for k in ("video", "ffmpeg", "tts", "shorts", "subtitle", "ollama", "lm studio", "comfyui", "wan2")):
                wf = WORKFLOW_CANTONESE_VIDEO
            else:
                wf = def_wf

            actionable_hits = sum(
                1 for kw in ("workflow", "automation", "template", "mcp", "comfyui", "ollama", "subtitle", "tts", "agent", "benchmark", "guide")
                if kw in lowered
            )
            base_demand = min(92, (84 if is_first_party else 77) + min(6, actionable_hits * 2))
            base_pain = min(90, (82 if len(snippet) >= 80 else 75) + min(6, actionable_hits * 2))
            topic_label = (
                f"实测拆解：{title[:46]}（粤语本地实战）"
                if wf == WORKFLOW_CANTONESE_VIDEO
                else f"本地实战模板套件：{title[:46]}"
            )
            seeds.append(
                {
                    "opportunity_id": f"opp-live-r{round_number}-{idx:02d}",
                    "topic": topic_label,
                    "category": cat,
                    "target_audience": "独立开发者、内容创作者与本地 AI 效率用户",
                    "pain_point": f"围绕「{title[:60]}」的落地配置门槛、隐私边界与可复现工作流需求。",
                    "demand_evidence": f"实时公开搜索 ({q_text}) 命中来源：{title} ({url})",
                    "competition": "公开资料分散，缺少结合本地 QA 质检、人工审批与 SHA-256 交付闭环的现成方案。",
                    "differentiation": "本地优先、零云端绑定、附带可运行校验与诚实来源标注。",
                    "content_potential": "紧贴当日实时检索主题，适合做实测拆解。",
                    "digital_product_potential": "可沉淀为可编辑模板与校验脚本包。",
                    "estimated_cost_minor": 110,
                    "estimated_minutes": 2.0,
                    "price_hypothesis": "19" if wf == WORKFLOW_DIGITAL_PRODUCT else "15",
                    "source_ids": [sid],
                    "counter_evidence": ["实时检索结果未证明付费意愿，实际转化率与播放量均标为 unknown。"],
                    "recommended_workflow": wf,
                    "language": "zh-HK",
                    "product_type": "automation_workflow_template",
                    "scores": {
                        "demand_evidence": base_demand,
                        "pain_intensity": base_pain,
                        "content_potential": 86 if wf == WORKFLOW_CANTONESE_VIDEO else 76,
                        "digital_product_potential": 88 if wf == WORKFLOW_DIGITAL_PRODUCT else 75,
                        "differentiation": 84,
                        "cost_feasibility": 92,
                        "timeliness": 90,
                    },
                }
            )

    for qspec in q_specs:
        _run_query_spec(qspec, is_fallback=False)

    target_min = max(0, int(min_candidates))
    for fb_spec in fb_specs:
        if len(seeds) >= target_min:
            break
        _run_query_spec(fb_spec, is_fallback=True)

    return {
        "captured_at": _utc_now(),
        "query_log": query_log,
        "source_count": len(sources),
        "candidate_count": len(seeds),
        "filtered_noise_count": filtered_noise_count,
        "fallback_queries_used": fallback_queries_used,
        "research_sources": sources,
        "candidate_seeds": seeds,
    }


def record_commercial_feedback(
    workspace: str | Path,
    run_id: str,
    *,
    views: int = 0,
    likes: int = 0,
    leads: int = 0,
    inquiries: int = 0,
    tester_notes: str = "",
    conversion_blockers: str = "",
    actor: str = "user:operator",
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Ingest real attention/funnel feedback signals (NEVER counted as settled revenue) into RevenueLedger + PhilosophyStore."""
    from muse.commercial_autonomy import (
        _SAFE_ID,
        _lineage_path,
        _sanitize_untrusted_text,
        _save_lineage,
        _sha256_json,
        _utc_now,
        load_run_manifest,
    )

    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    if data_origin not in {"production", "sandbox", "test"}:
        raise ValueError(f"invalid data_origin: {data_origin!r}")
    if not str(actor or "").strip().startswith(("user:", "human:")):
        raise PermissionError("commercial feedback ingestion requires a human identity (user: or human:)")

    signals_input = {
        "view": max(0, int(views)),
        "like": max(0, int(likes)),
        "lead": max(0, int(leads)),
        "inquiry": max(0, int(inquiries)),
    }
    clean_notes = _sanitize_untrusted_text(tester_notes, limit=800)
    clean_blockers = _sanitize_untrusted_text(conversion_blockers, limit=800)
    fb_digest = _sha256_json({"run_id": run_id, "signals": signals_input, "notes": clean_notes, "blockers": clean_blockers})[:12]

    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    recorded_signals: list[dict[str, Any]] = []
    with RevenueLedger(ledger_db) as ledger:
        for kind, qty in signals_input.items():
            if qty > 0:
                rec = ledger.record_signal(
                    kind,
                    source=f"commercial_feedback_{data_origin}",
                    external_id=f"{run_id}:fb:{kind}:{fb_digest}",
                    quantity=qty,
                    product_ref=run_id,
                )
                recorded_signals.append({"kind": kind, "quantity": qty, "duplicate": bool(rec.get("duplicate")), "row_hash": rec.get("row_hash")})
        ledger_summary = ledger.summary(currency="USD")

    phil_db = ws / "data" / "philosophy" / "philosophy.sqlite3"
    with PhilosophyStore(phil_db) as phil:
        exp = phil.capture_experience(
            "feedback",
            (
                f"商业运行 {run_id} ({manifest['workflow_id']}) 收到人工/市场反馈（{data_origin}）："
                f"views={signals_input['view']}, likes={signals_input['like']}, leads={signals_input['lead']}, inquiries={signals_input['inquiry']}。"
                f"观察：{clean_notes or '无'}；转化阻力：{clean_blockers or '无'}。"
                f"（仅信号记录，RevenueLedger 已结算收入仍为 {ledger_summary['settled_revenue_display']}）"
            ),
            source_ref=f"commercial_feedback:{run_id}:{fb_digest}",
            epistemic_status="experience",
            metadata={"run_id": run_id, "data_origin": data_origin, "signals": signals_input},
        )

    from muse.research_wiki import ResearchWiki

    wiki_db = ws / "data" / "research" / "knowledge.sqlite3"
    with ResearchWiki(wiki_db) as wiki:
        wiki_node = wiki.knowledge.upsert_node(
            "experiment",
            f"商业反馈观察：{run_id} ({manifest['workflow_id']})",
            summary=(
                f"[{data_origin}] views={signals_input['view']}, likes={signals_input['like']}, "
                f"leads={signals_input['lead']}, inquiries={signals_input['inquiry']} | "
                f"观察：{clean_notes or '无'} | 阻力：{clean_blockers or '无'}"
            ),
            external_ref=f"commercial-feedback:{run_id}:{fb_digest}",
            status="observed_signal_not_settled_revenue",
            metadata={
                "run_id": run_id,
                "workflow_id": manifest["workflow_id"],
                "data_origin": data_origin,
                "signals": signals_input,
                "counts_as_revenue": False,
                "settled_revenue_display": ledger_summary["settled_revenue_display"],
            },
        )

    fb_entry = {
        "feedback_id": f"fb-{fb_digest}",
        "run_id": run_id,
        "actor": actor.strip(),
        "data_origin": data_origin,
        "signals": signals_input,
        "tester_notes": clean_notes,
        "conversion_blockers": clean_blockers,
        "recorded_ledger_signals": recorded_signals,
        "philosophy_experience_id": exp["id"],
        "wiki_node_id": wiki_node["id"],
        "settled_revenue_display": ledger_summary["settled_revenue_display"],
        "honesty_boundary": "attention_and_funnel_signals_never_count_as_settled_revenue",
        "recorded_at": _utc_now(),
    }
    history = list(manifest.get("feedback_history") or [])
    if not any(x.get("feedback_id") == fb_entry["feedback_id"] for x in history):
        history.append(fb_entry)
    manifest["feedback_history"] = history
    from muse.commercial_workflows import save_run_manifest
    save_run_manifest(ws, manifest)

    # Update lineage if present
    opp_id = (manifest.get("user_input", {}).get("brief") or {}).get("opportunity_id")
    if opp_id and _SAFE_ID.fullmatch(str(opp_id)):
        lp = _lineage_path(ws, str(opp_id))
        if lp.is_file():
            lin = json.loads(lp.read_text(encoding="utf-8"))
            lin["feedback_history"] = history
            lin["revenue_ledger"] = ledger_summary
            _save_lineage(ws, lin)

    return fb_entry
