"""Next-topic selection and gap/bookmark/symbolic prioritization (extracted from autonomous_research)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
import sqlite3
from typing import Any

from muse.improvement import ImprovementStore
from muse.inspiration import SYMBOLIC_LENSES
from muse.research_knowledge import ResearchKnowledgeStore


def select_next_research_topic(self: Any, *, preferred_key: str | None = None) -> dict[str, Any]:
    from muse.autonomous_research import DYNAMIC_RESEARCH_GAPS, RESEARCH_TOPICS, load_creator_bookmarks
    with ResearchKnowledgeStore(self.knowledge_db) as knowledge:
        known = knowledge.list_nodes(node_type="idea", limit=500)
        claims = knowledge.list_nodes(node_type="claim", limit=500)
        rejected_review_decisions = knowledge.list_nodes(
            node_type="decision", status="rejected", limit=100,
        )
        symbolic_candidates = [
            node for node in claims
            if node.get("metadata", {}).get("epistemic_status") == "symbolic_hypothesis_only"
            and node.get("metadata", {}).get("review_state") == "not_researched"
        ]
        creator_candidates = [
            node for node in claims
            if node.get("metadata", {}).get("epistemic_status") == "creator_inspired_hypothesis_only"
            and node.get("metadata", {}).get("review_state") == "not_researched"
            and node.get("metadata", {}).get("allow_external_research") is True
        ]
        signals = knowledge.aggregate_improvement_signals(
            since=datetime.now(timezone.utc) - timedelta(days=30)
        )
        recent_research_runs = [
            node for node in knowledge.list_nodes(node_type="experiment", limit=500)
            if node.get("external_ref", "").startswith("research-run:")
            and node.get("metadata", {}).get("status") in {"failed", "partial"}
        ]
    dynamic_topics = []
    for decision in rejected_review_decisions:
        metadata = decision.get("metadata", {})
        if (metadata.get("decision_kind") not in {
                    "improvement_validation_review", "independent_engineering_experiment_review",
                }
                or metadata.get("approved") is not False
                or not metadata.get("improvement_proposal_id")):
            continue
        # Rejection findings and private feedback remain in the local ledger.
        # Only this generic research intent is allowed to leave for public search.
        dynamic_topics.append({
            "key": "rejected-review:" + decision["id"],
            "title": "独立审查拒绝经验的根因与修复验证",
            "question": "哪些可复现的工程缺陷会导致独立代码审查拒绝候选改进？如何设计针对性修复、回归测试和防止重复失败的验证方法？",
            "support_query": "independent engineering code review rejection root cause analysis remediation reproducible regression testing methods",
            "counter_query": "counterexamples limitations false positive code review findings alternative explanations regression risk",
            "symbolic_lens": "iching",
            "hypothesis": "被拒绝的工程候选可能暴露流程或测试覆盖缺口；拒绝记录只是工程信号，必须通过独立证据与可复现实验验证改进方向。",
            "topic_origin": "rejected_review_followup",
            "trigger_count": 1,
            "rejected_review_node_id": decision["id"],
            "improvement_proposal_id": metadata["improvement_proposal_id"],
            "epistemic_status": "engineering_review_rejected_not_external_evidence",
        })
    researched_feedback_proposals = {
        node.get("metadata", {}).get("improvement_proposal_id")
        for node in known
        if node.get("metadata", {}).get("improvement_proposal_id")
        and node.get("metadata", {}).get("feedback_research_state") == "ready_for_review"
    }
    if self.improvement_db is not None:
        try:
            with ImprovementStore(self.improvement_db) as improvements:
                feedback_proposals = (
                    improvements.list_proposals(status="proposed")[:50]
                    + improvements.list_proposals(status="researching")[:50]
                )
            for proposal in feedback_proposals:
                metadata = proposal.get("metadata", {})
                if (metadata.get("origin") != "initiative_review_feedback"
                        or proposal["id"] in researched_feedback_proposals):
                    continue
                # Never copy proposal.problem, feedback_text, reviewer, or initiative IDs
                # into a public query. Only generic research methods leave this boundary.
                dynamic_topics.append({
                    "key": "improvement-proposal:" + proposal["id"],
                    "title": "评审反馈驱动的原型与流程改进验证",
                    "question": "如何通过独立资料、支持与反面证据及可复现实验，核验一条尚未证实的原型或流程改进信号？",
                    "support_query": "software prototype workflow improvement independent evaluation reproducible testing reliability validation methods",
                    "counter_query": "counterexamples limitations failure modes regression risks alternative explanations for software workflow improvements",
                    "symbolic_lens": "iching",
                    "hypothesis": "评审反馈可能揭示值得研究的改进机会；它只是未验证信号，必须由独立证据、反例和实验结果决定是否采纳。",
                    "topic_origin": "feedback_driven_improvement",
                    "trigger_count": 1,
                    "improvement_proposal_id": proposal["id"],
                    "source_feedback_id": metadata.get("source_feedback_id"),
                    "proposal_status": proposal["status"],
                    "epistemic_status": "unverified_user_feedback_signal",
                })
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, RuntimeError):
            # A proposal-store issue must not block the normal research cycle.
            pass
    bookmark_sources = load_creator_bookmarks(limit=12)
    if bookmark_sources:
        bookmark_domains = list(dict.fromkeys(item["host"] for item in bookmark_sources))
        domain_hint = " ".join("site:" + host for host in bookmark_domains[:4])
        dynamic_topics.append({
            "key": "creator-bookmark:metaphysics-systems-thinking-v3",
            "title": "从创造者收藏的易经、奇门与紫微资料提炼可验证的系统演化方法",                "question": "如何把易经的变化/不易/简易、奇门的时空状态表达、紫微的多层周期与流派口径，转化为 Muse 可测试的状态建模、变化检测、上下文决策和自我改进机制？哪些结构只是文化象征，哪些可以转译为有效的软件工程方法？",
            "support_query": "易经 变易 不易 简易 奇门遁甲 九宫 八门 九星 紫微斗数 多层周期 状态建模 系统演化 " + domain_hint,
            "counter_query": "critical review falsifiability divination astrology cognitive bias confirmation bias evidence base rate alternative explanations software system modeling",
            "symbolic_lens": "iching",
            "hypothesis": "象数体系可能提供一种多层状态与变化的启发式表达：先描述系统所处情境、结构关系与阶段变化，再生成多个行动假设；但只有能转成可测指标、经对照实验胜出的部分才进入 Muse 的工程原则。",
            "topic_origin": "creator_chrome_bookmarks",
            "trigger_count": len(bookmark_sources),
            "bookmark_sources": bookmark_sources,
            "research_bookmarks": [item for item in bookmark_sources if item["host"] in {"github.com", "qimen.live", "yijing.5000yan.com"}],
            "support_sources": [
                {"title": "Event Sourcing — Martin Fowler", "url": "https://www.martinfowler.com/eaaDev/EventSourcing.html", "snippet": "Capture all changes to application state as a sequence of events; use the event log to reconstruct past states.", "source_kind": "engineering_reference", "engine": "curated_method_reference"}
            ],
            "counter_sources": [
                {"title": "A double-blind test of astrology — Nature", "url": "https://www.nature.com/articles/318419a0", "snippet": "Critical empirical test; double-blind research; astrology; falsifiability; evidence; alternative explanations; natal chart prediction and personality accuracy.", "source_kind": "peer_reviewed_research_article", "engine": "curated_counter_reference"},
                {"title": "The Effect of Analytic Cognitive Style on Credulity", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7593255/", "snippet": "Critical research on cognitive bias, confirmation bias, credulity, supernatural causation, false personality profiles, evidence and alternative explanations.", "source_kind": "peer_reviewed_research_article", "engine": "curated_counter_reference"},
                {"title": "Appraisal of Shawn Carlson’s Renowned Astrology Tests", "url": "https://journalofscientificexploration.org/index.php/jse/article/view/99", "snippet": "Critical appraisal of the empirical astrology test, statistical analysis, falsifiability, limitations, competing interpretations and alternative explanations.", "source_kind": "research_article_critical_appraisal", "engine": "curated_counter_reference"}                ],
        })
    for candidate in creator_candidates:
        hypothesis = candidate.get("summary", "")[:2000]
        metadata = candidate.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        raw_framework_id = metadata.get("symbolic_framework_id")
        framework_id = raw_framework_id if isinstance(raw_framework_id, str) and raw_framework_id in SYMBOLIC_LENSES else None
        framework_source_value = raw_framework_id.strip()[:64] if isinstance(raw_framework_id, str) and raw_framework_id.strip() else None
        framework_attribution = "source_metadata" if framework_id else ("unrecognized_source_metadata" if framework_source_value else "default_lens_only")
        symbolic_lens = framework_id or "iching"
        is_inbox = metadata.get("origin") == "creator_inspiration_inbox"
        question_match = re.search(
            r"(?:明确问题|研究问题|research question)\s*[:：]\s*(.+?)(?=(?:可测试假设|验证方法|反证条件|证伪条件|潜在价值|研究领域|分类标签|支持证据搜索方向|反证搜索方向|可执行实验|明确证伪条件|test|falsifier)\s*[:：]|$)",
            hypothesis, flags=re.IGNORECASE | re.DOTALL,
        )
        explicit_question = metadata.get("research_question")
        question_seed = (
            explicit_question if isinstance(explicit_question, str) and explicit_question.strip()
            else question_match.group(1) if question_match else candidate.get("title", "")
        )
        question_seed = " ".join(str(question_seed).split())[:150]
        phrase_terms = [
            translated for source_phrase, translated in (
                ("YouTube", "YouTube title A/B testing"),
                ("标题框架", "title framing"),
                ("观看时长份额", "watch-time share"),
                ("并发测试", "concurrent randomized experiments"),
                ("微型作品", "interactive learning artifact"),
                ("关键概念", "concept comprehension"),
                ("延迟记忆", "delayed retention"),
                ("任务完成率", "task completion"),
                ("文字摘要", "text summary"),
                ("自我改进", "self-improving agent"),
                ("反证", "counterevidence verification"),
                ("视频", "video creation automation"),
            ) if source_phrase in question_seed or source_phrase in hypothesis
        ]
        raw_domains = metadata.get("research_domains", [])
        domain_map = {
            "多模态创作": ("multimedia learning", "interactive video"),
            "学习科学": ("learning science", "cognitive load"),
            "知识图谱": ("knowledge graph", "evidence provenance"),
            "自主研究": ("autonomous research",),
            "创意 AI": ("generative AI workflow", "verification"),
            "视频生成": ("video storytelling", "audience retention"),
            "数字内容实验设计": ("digital content experimentation", "creative A/B testing"),
            "因果推断": ("causal inference", "randomized experiments"),
            "在线平台A/B测试": ("online platform A/B testing", "YouTube title experiments"),
            "创作者分析": ("creator analytics", "audience retention"),
            "贝叶斯决策与统计功效": ("Bayesian decision theory", "statistical power"),
            "粤语语音学与韵律": ("Cantonese prosody", "Cantonese phonetics", "lexical tone"),
            "停顿与话语分段": ("pause duration", "discourse segmentation"),
            "证据不确定性传播": ("epistemic uncertainty", "uncertainty qualifiers"),
            "听觉记忆与多媒体理解": ("auditory memory", "multimedia comprehension"),
            "文本转语音声学控制": ("text-to-speech pause control", "speech synthesis prosody"),
            "人机信任校准": ("trust calibration", "perceived speaker confidence"),
        }
        domain_terms = []
        if isinstance(raw_domains, list):
            for domain in domain_map:
                if domain in raw_domains:
                    domain_terms.extend(domain_map[domain])
            domain_terms.extend(
                item.strip()[:40] for item in raw_domains
                if isinstance(item, str) and item.isascii() and item.strip()
            )
        query_terms = list(dict.fromkeys([*phrase_terms[:3], *domain_terms]))
        query_seed = " ".join(query_terms[:5]).strip()[:110] or question_seed[:110]
        domain_set = {
            item for item in raw_domains if isinstance(item, str)
        } if isinstance(raw_domains, list) else set()
        if {
            "粤语语音学与韵律", "停顿与话语分段", "证据不确定性传播",
        }.issubset(domain_set):
            support_query = (
                "Cantonese prosody pause duration epistemic qualifiers "
                "speech perception delayed recall TTS"
            )
            counter_query = (
                "speech pause duration disfluency fluency naturalness "
                "cognitive load listener comprehension counterexamples null effects"
            )
        elif {"数字内容实验设计", "在线平台A/B测试"}.issubset(domain_set):
            support_query = (
                "YouTube title A/B testing watch-time share randomized experiments "
                "digital content experimentation"
            )
            counter_query = (
                "YouTube title A/B testing counterevidence low statistical power "
                "audience selection bias CTR watch-time divergence"
            )
        elif {"多模态创作", "学习科学"}.issubset(domain_set):
            # Short English domain queries are more reliable with scholarly metadata APIs.
            support_query = "interactive video lecture learning comprehension retention"
            counter_query = "multimedia learning cognitive load limitations"
        else:
            support_query = f"independent evidence experiment {query_seed}"
            counter_query = f"counterevidence limitations alternative explanations cognitive load {query_seed}"
        entry = {
            "key": "creator-hypothesis-review:" + candidate["id"],
            "title": candidate["title"][:120],
            "question": hypothesis or candidate["title"],
            "support_query": support_query,
            "counter_query": counter_query,
            "symbolic_lens": symbolic_lens,
            "symbolic_framework_id": framework_id,
            "symbolic_framework_source_value": framework_source_value,
            "symbolic_framework_attribution": framework_attribution,
            "hypothesis": hypothesis,
            "topic_origin": "creator_inspired_hypothesis_backlog",
            "is_creator_inbox": is_inbox,
            "trigger_count": 1,
            "creator_inspired_hypothesis_node_id": candidate["id"],
        }
        if is_inbox:
            entry["creator_inspiration_node_id"] = candidate["id"]
            entry["creator_tags"] = list(metadata.get("tags", []))[:12]
            entry["creator_research_domains"] = list(raw_domains)[:12] if isinstance(raw_domains, list) else []
            entry["creator_hypothesis_summary"] = str(candidate.get("summary") or "")[:3000]
            entry["creator_epistemic_status"] = metadata.get("epistemic_status") or "creator_inspired_hypothesis_only"
            entry["creator_review_state"] = metadata.get("review_state") or "not_researched"
            entry["creator_research_report_path"] = str(metadata.get("research_report_path") or "")[:500]


        dynamic_topics.append(entry)
    for candidate in symbolic_candidates:
        metadata = candidate.get("metadata", {})
        if not isinstance(metadata, dict):
            metadata = {}
        raw_framework_id = metadata.get("symbolic_framework_id")
        framework_id = raw_framework_id if isinstance(raw_framework_id, str) and raw_framework_id in SYMBOLIC_LENSES else None
        framework_source_value = raw_framework_id.strip()[:64] if isinstance(raw_framework_id, str) and raw_framework_id.strip() else None
        framework_attribution = "source_metadata" if framework_id else ("unrecognized_source_metadata" if framework_source_value else "default_lens_only")
        symbolic_lens = framework_id or "tarot"
        lens = SYMBOLIC_LENSES[symbolic_lens]
        hypothesis = candidate.get("summary", "")[:500]
        question = metadata.get("application_question") or hypothesis
        parent_bookmarks = metadata.get("parent_bookmark_sources")
        if not isinstance(parent_bookmarks, list) or not parent_bookmarks:
            parent_bookmarks = bookmark_sources
        query_seed = f"{candidate.get('title', '')} {question} {hypothesis[:120]}"[:300]
        dynamic_topics.append({
            "key": "symbolic-hypothesis-review:" + candidate["id"],
            "title": candidate["title"][:120],
            "question": question[:500],
            "support_query": f"falsifiable evidence research methods testable hypothesis {query_seed}",
            "counter_query": f"counterexamples limitations confirmation bias alternative explanations {query_seed}",
            "bookmark_sources": parent_bookmarks,
            "research_bookmarks": parent_bookmarks,
            "symbolic_lens": symbolic_lens,
            "symbolic_framework_id": framework_id,
            "symbolic_framework_source_value": framework_source_value,
            "symbolic_framework_attribution": framework_attribution,
            "hypothesis": hypothesis,
            "topic_origin": "symbolic_hypothesis_backlog",
            "trigger_count": 1,
            "symbolic_hypothesis_node_id": candidate["id"],
        })
    with ResearchKnowledgeStore(self.knowledge_db) as evidence_knowledge:
        for claim in claims:
            coverage = evidence_knowledge.claim_evidence_coverage(claim["id"])
            gap_state = coverage.get("coverage_state")
            conflict_state = coverage.get("evidence_conflict_state")
            claim_metadata = claim.get("metadata", {})
            if not isinstance(claim_metadata, dict):
                claim_metadata = {}
            raw_claim_domains = claim_metadata.get("research_domains", [])
            claim_domains = (
                [item for item in raw_claim_domains if isinstance(item, str)]
                if isinstance(raw_claim_domains, list) else []
            )
            claim_domain_set = set(claim_domains)
            if gap_state == "no_evidence" and claim_metadata.get("origin") != "creator_inspiration_inbox":
                continue
            if conflict_state == "contested":
                gap_kind = "contested-claim"
                title = "争议主张的独立证据与分歧根因复核"
                question = "哪些原始数据、定义差异、样本边界或方法学因素能够解释该主张的支持与反驳证据冲突？"
                support_query = "independent replication original data methods " + claim["title"][:100]
                counter_query = "contradictory findings limitations alternative explanations " + claim["title"][:100]
            elif gap_state in {"no_evidence", "counter_search_missing", "both_search_directions_missing"}:
                if gap_state in {"no_evidence", "both_search_directions_missing"}:
                    gap_kind = "missing-support-and-counter-evidence"
                    title = "为待验证主张补齐支持证据、反面证据与替代解释"
                    question = "当前尚无完整的支持与反面来源覆盖；哪些独立证据、反例、失败条件、零结果或替代解释尚未被检索和审查？"
                else:
                    gap_kind = "missing-counter-evidence"
                    title = "为待验证主张补齐反面证据与替代解释"
                    question = "针对该待验证主张，哪些反例、失败条件、零结果或替代解释尚未被检索和审查？"
                if {
                    "粤语语音学与韵律", "停顿与话语分段", "证据不确定性传播",
                }.issubset(claim_domain_set):
                    support_query = (
                        "Cantonese prosody pause duration epistemic qualifiers "
                        "speech perception delayed recall TTS"
                    )
                    counter_query = (
                        "speech pause duration disfluency fluency naturalness "
                        "cognitive load listener comprehension counterexamples null effects"
                    )
                else:
                    support_query = "independent evidence replication " + claim["title"][:100]
                    counter_query = "counterexamples null results limitations falsification alternative explanations " + claim["title"][:100]
            else:
                continue
            evidence_rows = evidence_knowledge.list_claim_evidence(claim["id"], limit=32)
            source_ids = list(dict.fromkeys(item["source_node_id"] for item in evidence_rows))
            topic_entry = {
                "key": "research-gap:" + gap_kind + ":" + claim["id"],
                "title": title,
                "question": question,
                "support_query": support_query[:500],
                "counter_query": counter_query[:500],
                "symbolic_lens": "iching",
                "hypothesis": "证据覆盖缺口值得进一步研究；缺口状态本身不支持或反驳主张。",
                "topic_origin": "research_wiki_evidence_gap",
                "trigger_count": len(source_ids) or 1,
                "source_claim_id": claim["id"],
                "source_node_ids": source_ids,
                "evidence_gap_kind": gap_kind,
                "evidence_coverage_state": gap_state,
                "evidence_conflict_state": conflict_state,
                "reviewed_support_source_count": coverage.get("reviewed_support_source_count", 0),
                "reviewed_refute_source_count": coverage.get("reviewed_refute_source_count", 0),
                "conflict_requires_human_resolution": bool(coverage.get("conflict_requires_human_resolution")),
                "candidate_only": True,
                "claim_status_unchanged": True,
            }
            if claim_metadata.get("origin") == "creator_inspiration_inbox":
                topic_entry.update({
                    "creator_inspiration_node_id": claim["id"],
                    "creator_tags": [item for item in claim_metadata.get("tags", []) if isinstance(item, str)][:12]
                    if isinstance(claim_metadata.get("tags", []), list) else [],
                    "creator_research_domains": claim_domains[:12],
                    "creator_epistemic_status": claim_metadata.get("epistemic_status") or "creator_inspired_hypothesis_only",
                    "creator_review_state": claim_metadata.get("review_state") or "researched_needs_independent_review",
                    "creator_hypothesis_summary": str(claim.get("summary") or "")[:3000],
                    "creator_research_report_path": str(claim_metadata.get("research_report_path") or "")[:500],

                })
            dynamic_topics.append(topic_entry)
    # Failed or partial public-research retrieval runs return to the topic queue.
    # Their query text and failure details stay local; only stable IDs/status are used.
    for experiment in recent_research_runs:
        metadata = experiment.get("metadata", {})
        run_id = str(experiment.get("external_ref", "")).removeprefix("research-run:")
        run_status = metadata.get("status")
        dynamic_topics.append({
            "key": "research-run-followup:" + run_id,
            "title": "补齐未完成研究检索并寻找可核验来源",
            "question": "此前研究检索未完整成功；哪些公开来源、独立复现与反面证据仍需补齐？",
            "support_query": "independent research sources replication primary evidence retrieval methodology",
            "counter_query": "research retrieval limitations missing evidence null results counterexamples alternative explanations",
            "symbolic_lens": "iching",
            "hypothesis": "检索失败或部分完成仅说明资料收集不完整，不支持任何事实主张。",
            "topic_origin": "research_run_followup",
            "trigger_count": 1,
            "source_experiment_id": experiment["id"],
            "source_run_id": run_id,
            "research_run_status": run_status,
            "source_count": metadata.get("source_count", 0),
            "candidate_only": True,
            "research_record_unchanged": True,
        })
    # Reuse completed philosophy experiments as research signals. Read-only: do not
    # initialize the store, alter outcomes, or update principle confidence here.
    if self.philosophy_db.is_file():
        uri = self.philosophy_db.resolve().as_uri() + "?mode=ro"
        experiment_connection = sqlite3.connect(uri, uri=True, timeout=5)
        try:
            experiment_connection.row_factory = sqlite3.Row
            experiment_rows = experiment_connection.execute(
                "SELECT e.id,e.hypothesis,e.metric,e.result,e.outcome,p.principle_key,p.title AS principle_title "
                "FROM philosophy_experiments e JOIN philosophy_principles p ON p.id=e.principle_id "
                "WHERE e.outcome IN ('refuted','inconclusive') "
                "ORDER BY COALESCE(e.completed_at,e.created_at) DESC,e.id LIMIT 50"
            ).fetchall()
        finally:
            experiment_connection.close()
        for experiment in experiment_rows:
            item = dict(experiment)
            dynamic_topics.append({
                "key": "philosophy-experiment-followup:" + item["id"],
                "title": "复核失败或未决实验并寻找替代路径",
                "question": "实验“" + item["hypothesis"][:220] + "”得到“" + item["outcome"] + "”结果；哪些边界条件、测量误差、替代解释或新实验设计值得进一步检验？",
                "support_query": "replication methodology measurement validity alternative experimental design " + item["principle_key"],
                "counter_query": "failed replication null results limitations confounders alternative explanations " + item["principle_key"],
                "symbolic_lens": "iching",
                "hypothesis": "一次 refuted 或 inconclusive 实验提供后续研究线索，不代表原则已被普遍证伪或证实。",
                "topic_origin": "philosophy_experiment_followup",
                "trigger_count": 1,
                "source_experiment_id": item["id"],
                "source_principle_key": item["principle_key"],
                "experiment_outcome": item["outcome"],
                "experiment_metric": item["metric"],
                "experiment_result_summary": item["result"][:500],
                "candidate_only": True,
                "experiment_record_unchanged": True,
            })
    for template in DYNAMIC_RESEARCH_GAPS:
        if template["key"] == "research-gap:symbolic-hypothesis-validation" and (symbolic_candidates or creator_candidates):
            continue
        count = signals.get(template["signal"], 0)
        if count >= template["threshold"]:
            dynamic_topics.append({
                **{key: value for key, value in template.items() if key not in {"signal", "threshold"}},
                "topic_origin": "knowledge_gap_signal",
                "trigger_count": count,
            })
    topics = [
        {**topic, "topic_origin": "curated_seed", "trigger_count": 0}
        for topic in RESEARCH_TOPICS
    ] + dynamic_topics
    last_researched = {topic["key"]: "" for topic in topics}
    researched_query_pairs: set[tuple[str, str]] = set()
    for node in known:
        prior_queries = node.get("metadata", {}).get("research_queries", [])
        if isinstance(prior_queries, list) and len(prior_queries) == 2 and all(isinstance(item, str) for item in prior_queries):
            pair = tuple(" ".join(item.casefold().split()) for item in prior_queries)
            researched_query_pairs.add(pair)
    for topic in topics:
        pair = tuple(" ".join(str(topic.get(field, "")).casefold().split()) for field in ("support_query", "counter_query"))
        topic["research_query_pair_seen"] = pair in researched_query_pairs
    for node in known:
        metadata = node.get("metadata", {})
        key = metadata.get("autonomous_topic_key")
        stamp = metadata.get("last_researched_at", "")
        if key in last_researched and isinstance(stamp, str) and stamp > last_researched[key]:
            last_researched[key] = stamp
    # Symbolic candidates are researched one by one; generic knowledge-gap topics
    # remain available as bounded fallbacks. No private memory is sent to search.
    if isinstance(preferred_key, str) and preferred_key:
        resumed_topic = next((item for item in topics if item["key"] == preferred_key), None)
        if resumed_topic is not None:
            return resumed_topic
    return min(
        topics,
        key=lambda item: (
            0 if item["topic_origin"] == "rejected_review_followup" and not item.get("research_query_pair_seen") else
            1 if item["topic_origin"] == "feedback_driven_improvement" and item.get("proposal_status") == "researching" else
            2 if item["topic_origin"] == "feedback_driven_improvement" else
            3 if item.get("is_creator_inbox") else
            4 if item["topic_origin"] != "curated_seed" else 5,
            last_researched[item["key"]],
            0 if not item.get("research_query_pair_seen") else 1,
            0 if item["topic_origin"] in {"feedback_driven_improvement", "creator_inspired_hypothesis_backlog"} else 1,
        ),
    )
