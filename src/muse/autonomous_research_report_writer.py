"""Markdown report persistence for AutonomousResearcher."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from muse.autonomous_research_synthesis import source_lineage_mermaid


def persist_autonomous_research_report(
    report_dir: Path,
    topic_key: str,
    report: dict[str, Any],
    generated_at: str,
    *,
    lineage_mermaid_fn: Callable[[dict[str, Any]], str] = source_lineage_mermaid,
) -> str:
    """Persist an autonomous research report atomically as UTF-8 Markdown."""
    report_dir.mkdir(parents=True, exist_ok=True)
    safe_key = "".join(
        character if character.isalnum() or character in "-_" else "-"
        for character in topic_key
    ).strip("-")[:80] or "research"
    stamp = generated_at.replace("-", "").replace(":", "").replace(".", "").replace("+", "_")
    path = report_dir / f"autonomous-research-{safe_key}-{stamp}.md"
    lines = [
        "# Muse 自主研究技术灵感报告",
        "",
        f"- 生成时间（UTC）：{generated_at}",
        f"- 研究主题：{report.get('topic', topic_key)}",
        f"- 研究问题：{report.get('question', '')}",
        f"- 主题来源：{report.get('topic_origin', 'unknown')}",
        f"- 认识状态：{report.get('epistemic_status', 'hypothesis_only_not_fact')}",
        "",
        "## 证据覆盖",
        "",
        f"- 检索覆盖启发式指数：{report.get('evidence_coverage_score', 0)}（不等于事实可信度、来源独立性或同行评审状态）",
        f"- 优先复核提醒门槛：{'通过' if report.get('high_value') else '未通过'}（仅表示覆盖条件触发提醒，不表示结论已证实）",
        f"- 已读取来源：{len(report.get('sources', []))}",
        f"- 域名数量：{report.get('domain_count', 0)}；启发式发布者域分组：{report.get('publisher_group_count', 0)}（均不等于来源独立性或可信度）",
        "",
        "### 必要门槛",
    ]
    for gate, passed in report.get("high_value_gates", {}).items():
        lines.append(f"- {gate}: {'通过' if passed else '未通过'}")
    lines.extend([
        "", "## 支持性与反证检索", "",
        f"- 支持性查询：{report.get('support_query', '')}",
        f"- 反证查询：{report.get('counter_query', '')}",
        "", "## 已读取来源", "",
    ])
    for index, source in enumerate(report.get("sources", []), 1):
        title = str(source.get("title", "Untitled")).replace("\n", " ").replace("|", "\\|")
        snippet = str(source.get("search_snippet", "")).replace("\n", " ").replace("|", "\\|")
        publication_date = source.get("publication_date", {})
        identity = source.get("source_identity", {})
        lines.extend([
            f"### {index}. {title}",
            f"- URL：{source.get('url', '')}",
            f"- 来源类型：{source.get('source_kind', 'web_source_unspecified')}",
            f"- 来源快照 ID：{source.get('citation_id') or 'unavailable'}",
            f"- 检索方向：{source.get('query', '')}",
            f"- 搜索相关度分数：{source.get('relevance_score', 0)}（不是可信度）",
            f"- 发布者域分组（启发式）：{identity.get('registrable_domain') or identity.get('hostname', 'unknown')}；独立性/可信度：未评估；精确重复正文数：{identity.get('exact_content_duplicate_count', 0)}",
            f"- 页面自报规范出处：{identity.get('canonical_url') or '未声明'}",
            f"- 页面自报出版方：{identity.get('publisher') or identity.get('site_name') or '未声明'}",
            f"- 页面自报作者：{', '.join(identity.get('authors', [])[:5]) if isinstance(identity.get('authors', []), list) else '未声明'}",
            f"- 日期类型：{source.get('date_type', 'publisher_or_search_provider_date')}",
            f"- 日期状态：{publication_date.get('status', 'unavailable')}",
            f"- 发布日期：{publication_date.get('published_date') or '未知'}；距抓取日：{publication_date.get('age_days') if publication_date.get('age_days') is not None else '未知'} 天",
            f"- 已读取字符数：{source.get('chars', 0)}",
            f"- SHA-256：{source.get('sha256', '')}",
            f"- 抓取时间：{source.get('fetched_at', '')}",
        ])
        if snippet:
            lines.append(f"- 搜索摘要（未经独立核实）：{snippet[:400]}")
        lines.append("")
    lines.extend(["## 来源谱系与独立出处核对", ""])
    lineage = report.get("source_lineage")
    if isinstance(lineage, dict) and lineage.get("status") != "unavailable":
        lines.extend([
            f"- 纳入报告来源：{lineage.get('source_count', 0)}",
            f"- 已审查依赖/等价关系：{lineage.get('dependency_relation_count', 0)}",
            f"- 明确审查为独立的来源对：{lineage.get('explicit_independence_pair_count', 0)}",
            f"- 明确审查为独立的来源数：{lineage.get('explicitly_independent_source_count', 0)}（仅统计已有 independent_of 审查关系的来源）",
            f"- 尚未评估独立性的来源：{lineage.get('unassessed_source_count', 0)}",
            f"- 独立性评估状态：{lineage.get('independence_assessment', 'unassessed')}",
            f"- 待审关系候选：{sum(1 for item in lineage.get('identity_candidates', []) if item.get('status') == 'pending')}",
            "",
        ])
        clusters = lineage.get("dependency_clusters", [])
        lines.append("### 来源关系图（实线=已审关系；虚线=待审候选）")
        diagram = lineage_mermaid_fn(lineage)
        lines.extend(["", "```mermaid", diagram, "```", ""])
        lines.append("### 已审查的共同出处/依赖簇")
        if clusters:
            for cluster_index, cluster in enumerate(clusters, 1):
                lines.append(f"- 依赖簇 {cluster_index}（仅按已审查的等价/转载/衍生关系合并）：")
                for member in cluster.get("members", []):
                    lines.append(
                        f"  - {member.get('title', '')} | {member.get('url', '')}"
                    )
        else:
            lines.append("- 暂无已审查的共同出处/依赖簇。此结果不表示来源已经证明独立。")
        lines.append("")
        lines.append("### 已审查来源关系")
        relationships = lineage.get("reviewed_relationships", [])
        if relationships:
            for relation in relationships[:40]:
                lines.append(
                    f"- {relation.get('relationship', 'related')}："
                    f"{relation.get('source_title', '')} ({relation.get('source_ref', '')}) → "
                    f"{relation.get('related_source_title', '')} ({relation.get('related_source_ref', '')})"
                    f" | 置信：{relation.get('confidence', 'unassessed')}"
                    f" | 审查者：{relation.get('reviewer_id', '')}"
                    f" | 依据：{str(relation.get('basis', ''))[:240]}"
                )
        else:
            lines.append("- 暂无已登记的审查者来源关系。")
        lines.append("")
        lines.append("### 来源身份候选（不等于事实）")
        identity_candidates = lineage.get("identity_candidates", [])
        if identity_candidates:
            for candidate in identity_candidates[:40]:
                evidence = candidate.get("evidence", {})
                lines.append(
                    f"- [{candidate.get('status', 'pending')}] {candidate.get('candidate_type', 'unknown')}："
                    f"{candidate.get('source_title', '')} ({candidate.get('source_ref', '')}) ↔ "
                    f"{candidate.get('related_source_title', '')} ({candidate.get('related_source_ref', '')})"
                    f" | 启发式匹配分：{candidate.get('confidence', 0)}"
                    f" | 线索：{evidence.get('rule', 'unspecified')}"
                )
        else:
            lines.append("- 本轮来源与已保存历史来源之间没有命中的身份候选。")
        lines.extend([
            "",
            "- 统计规则：只有明确审查的 canonical 等价、syndicated_from、derived_from 才参与依赖聚类；同出版方、同作者和引用关系不会自动合并为同一出处。",
            "- 没有观察到依赖关系不等于已证明来源独立；覆盖指数、域名、作者、出版方线索和启发式匹配分都不是事实可信度评分。",
            "",
        ])
    else:
        lines.extend([
            "- 来源谱系快照不可用：" + str((lineage or {}).get("error", "not_recorded")),
            "- 独立性状态保持未知，不从域名数量推断来源独立。",
            "",
        ])
    lines.extend(["## 创造者经验与知识背景（只作灵感，不是证据）", ""])
    inspiration_context = report.get("inspiration_context")
    if isinstance(inspiration_context, dict):
        counts = report.get("inspiration_context_counts", {})
        lines.append(f"- User Track 记忆：{counts.get('creator_memories', 0)}（读取方式：{inspiration_context.get('memory_retrieval_mode', 'unknown')}）")
        lines.append(f"- 历史对话记录：{counts.get('dialogue_records', 0)}")
        lines.append(f"- 研究知识记录：{counts.get('research_records', 0)}")
        lines.append("- 读取状态：" + str(report.get("inspiration_context_status", "unknown")))
        for item in inspiration_context.get("multi_source_context", [])[:20]:
            lines.append(
                f"- {item.get('source_type', 'context')}：{item.get('title') or item.get('id', '')} "
                f"| 来源：{item.get('source', '')} "
                f"| 状态：{item.get('epistemic_status', 'unclassified')}"
            )
        lines.append("- 个人经验、对话和象征视角只用于产生问题，不可作为外部事实证据。")
    else:
        lines.append("- 本轮没有可用的本地创造者记忆/对话上下文。")
    lines.append("")
    dossier = report.get("claim_dossier")
    lines.extend(["## 主张证据档案", ""])
    if isinstance(dossier, dict):
        confidence = dossier.get("confidence", {})
        lines.extend([
            "- 原始主张：" + str(dossier.get("original_claim", ""))[:1200],
            "- 原始来源：" + str(dossier.get("original_source") or "尚未登记")[:500],
            "- 当前状态：" + str(dossier.get("claim_status", "proposed")),
            "- 当前可信度：" + str(confidence.get("level", "unassessed"))
            + "（" + str(confidence.get("basis", "not_assessed")) + "；不自动评分）",
        ])
        for item in dossier.get("evidence", [])[:16]:
            lines.append(
                "- [" + str(item.get("direction", "context_candidate")) + "] "
                + str(item.get("source_title", ""))[:180]
                + " | " + str(item.get("source_ref", ""))[:500]
                + " | 类型：" + str(item.get("evidence_type", "unspecified"))
                + " | 最新判断：" + str(item.get("latest_verdict") or "pending")
                + " | 质量：" + str(item.get("effective_quality", item.get("quality", "unassessed")))
                + " | 独立性：" + str(item.get("effective_independence", item.get("independence", "unassessed")))
            )
        for review_item in dossier.get("confidence_history", [])[-8:]:
            lines.append(
                "- 审查历史：" + str(review_item.get("created_at", ""))
                + " | " + str(review_item.get("reviewer_id", ""))
                + " | " + str(review_item.get("verdict", "insufficient"))
                + " | 可信度：" + str(review_item.get("confidence_level", "unassessed"))
            )
        coverage = dossier.get("evidence_coverage", {})
        directions = coverage.get("direction_counts", {})
        quality_counts = coverage.get("quality_counts", {})
        independence_counts = coverage.get("independence_counts", {})
        verdict_counts = coverage.get("review_verdict_counts", {})
        integrity = coverage.get("source_integrity_signals", {})
        lines.extend([
            "### 证据覆盖与资料完整性",
            f"- 证据条目：{coverage.get('evidence_count', 0)}；不同来源：{coverage.get('source_count', 0)}；覆盖状态：{coverage.get('coverage_state', 'unassessed')}",
            f"- 支持/反证/上下文：{directions.get('support_search_candidate', 0)}/{directions.get('counter_search_candidate', 0)}/{directions.get('context_candidate', 0)}",
            f"- 已审查/未审查证据：{coverage.get('reviewed_evidence_count', 0)}/{coverage.get('unreviewed_evidence_count', 0)}；最新审查结论：{verdict_counts}",
            f"- 质量等级计数：{quality_counts}；独立性等级计数：{independence_counts}",
            f"- 完整性信号：SHA-256 {integrity.get('content_hash_present_count', 0)}；正文≥200字符 {integrity.get('nontrivial_content_count', 0)}；HTTPS {integrity.get('https_count', 0)}",
            f"- 发布日期状态：parsed={integrity.get('publication_date_parsed_count', 0)} / missing={integrity.get('publication_date_missing_count', 0)} / unparseable={integrity.get('publication_date_unparseable_count', 0)} / future={integrity.get('publication_date_future_count', 0)}",
            f"- 来源信誉总分：{coverage.get('overall_quality', 'not_automatically_scored')}（不自动评分）",
        ])
        lines.append("- 注意：检索方向不是证据判断；资料数量、流行程度与新颖程度均不会自动提高可信度。")
    else:
        lines.append("- 本轮尚未生成可读取的主张证据档案。")
    lines.append("")
    lines.extend(["## 本机模型证据综合", ""])
    lines.append("- 本机模型综合状态：" + str(report.get("synthesis_status", "unknown")))
    failure_detail = report.get("synthesis_failure_detail")
    if isinstance(failure_detail, str) and failure_detail.strip():
        lines.append("- 模型输出校验失败详情：" + failure_detail[:240])
    synthesis = report.get("synthesis")
    if isinstance(synthesis, dict):
        lines.extend(["### 综合摘要", synthesis["executive_summary"], ""])
        for key, heading in (("cross_source_agreements", "跨来源一致点"), ("differences", "来源差异"), ("counter_evidence", "反证与限制"), ("design_implications_for_muse", "对 Muse 的设计启发"), ("creator_inspired_hypotheses", "结合创造者经验的跨领域新假设（待验证）"), ("testable_experiments", "建议实验"), ("uncertainties", "仍未确定")):
            lines.append("### " + heading)
            lines.extend(["- " + item for item in synthesis[key]] or ["- 暂无"])
            lines.append("")
    else:
        lines.extend(["本轮未能生成通过来源编号校验的模型综合。", "状态：" + str(report.get("synthesis_status", "unknown")), ""])
    lines.extend(["## 来源快照完整性", ""])
    snapshot_integrity = report.get("source_snapshot_integrity", {})
    lines.append(
        "- 校验状态：" + str(snapshot_integrity.get("status", "unknown"))
        + f"；已核验 {snapshot_integrity.get('verified_count', 0)}/"
        + str(snapshot_integrity.get("source_count", 0))
    )
    for item in snapshot_integrity.get("items", [])[:8]:
        lines.append(
            "- [" + str(item.get("source_id", "")) + "] "
            + str(item.get("status", "unknown")) + " | " + str(item.get("url", ""))[:300]
        )
    lines.extend(["", "## 跨来源差异候选（未裁定，不是事实结论）", ""])
    discrepancy_candidates = report.get("cross_source_discrepancy_candidates", [])
    if discrepancy_candidates:
        for item in discrepancy_candidates[:8]:
            lines.append("- " + str(item.get("statement", "")))
            lines.append(
                "  - 状态：" + str(item.get("review_state", "pending"))
                + "；确认矛盾：" + str(bool(item.get("contradiction_confirmed", False)))
                + "；来源：" + ", ".join(item.get("source_ids", []))
            )
            lines.append("  - 可能原因：" + " / ".join(item.get("possible_explanations", [])))
    else:
        lines.append("- 本轮没有满足双来源引用条件的差异候选。")
    lines.append("")
    lines.extend(["", "## 反证候选（待人工核对，不是 refutation verdict）", ""])
    counter_candidates = report.get("counter_evidence_candidates", [])
    if counter_candidates:
        for item in counter_candidates[:8]:
            lines.append("- " + str(item.get("statement", "")))
            lines.append(
                "  - 状态：" + str(item.get("review_state", "pending_human_review"))
                + "；确认反驳：" + str(bool(item.get("refutation_confirmed", False)))
                + "；来源：" + ", ".join(item.get("source_ids", []))
            )
    else:
        lines.append("- 本轮没有满足引用要求的反证候选。")
    failure_ids = report.get("research_failure_ids", [])
    lines.extend(["", "## 研究失败与恢复记录", ""])
    lines.append("- 已保留失败节点：" + (", ".join(failure_ids[:16]) if failure_ids else "本轮没有记录失败节点"))
    lines.append("- 失败记录用于改进检索与恢复策略，不会被当作反证或事实结论。")
    lines.append("")
    lines.extend(["## 事实级引用索引（模型引用映射，仍需人工核对原文）", ""])
    citation_rows = report.get("fact_citation_matrix", [])
    if citation_rows:
        for row in citation_rows[:40]:
            statement = str(row.get("statement", "")).replace("\\n", " ").replace("|", "\\|")
            lines.append(f"- [{row.get('section', 'finding')}] {statement}")
            for citation in row.get("citations", [])[:4]:
                title = str(citation.get("title", "")).replace("\\n", " ").replace("|", "\\|")
                lines.append(
                    f"  - [{citation.get('source_id', '')}] {title} | {citation.get('url', '')}"
                    f" | citation_id={citation.get('citation_id') or 'unavailable'}"
                    f" | SHA-256={citation.get('sha256') or 'unavailable'}"
                )
    else:
        lines.append("- 本轮没有可生成的事实级引用映射；不得从无引用的灵感假设推导事实。")
    lines.extend([
        "- 该索引只说明模型把陈述映射到哪些来源快照，不代表原文已被人工逐句核验，也不代表来源彼此独立。",
        "",
    ])
    lines.extend([
        "## 第二阶段主张审查",
        "",
        "- 审查状态：" + str(report.get("claim_review_status", "not_run")),
    ])
    review = report.get("claim_review")
    if isinstance(review, dict):
        lines.extend([
            "- 审查判断：" + review["verdict"],
            "- 审查理由：" + review["rationale"],
            "- 引用来源：" + ", ".join(review["source_refs"]),
            "- 知识库状态：" + str(report.get("claim_review_state", "unknown")),
            "- 主张当前生命周期：" + str(report.get("claim_status_after_review", "proposed")),
            "- 审查者边界：" + str(report.get("claim_reviewer_independence", "unknown")),
            "- 注意：本阶段模型审查只形成审计记录，不能自动把主张升级为事实。",
            "",
        ])
    else:
        lines.extend(["- 本轮未取得有效第二阶段审查；主张保持待验证。", ""])
    lines.extend([
        "## 技术灵感（待验证，不是结论）",
        "",
        str(report.get("symbolic_hypothesis", "")),
        "",
        "### 多体系象征灵感（只生成问题，不作为证据）",
        "",
    ])
    for lens in report.get("symbolic_inspiration_pack", []):
        lines.append(f"#### {lens.get('name', lens.get('id', 'symbolic'))} · {lens.get('tradition', '')}")
        lines.extend(["- " + question for question in lens.get("questions", [])])
        if lens.get("hypothesis_seed"):
            lines.append("- " + str(lens["hypothesis_seed"]))
            lines.append("- 证伪条件：" + str(lens.get("falsification_rule", "")))
            lines.append("- 验证方法：" + str(lens.get("validation_plan", "")))
        lines.append("- 状态：symbolic_inspiration_only；不是事实、预测或证据。")
        lines.append("")
    cross_system = report.get("symbolic_cross_system")
    if isinstance(cross_system, dict):
        lines.extend(["### 四大核心体系交叉视角（未形成共识）", ""])
        lines.append("- 体系状态：" + str(cross_system.get("agreement_status", "unknown")))
        lines.append("- 规则来源：" + str(cross_system.get("source_status", "unknown")))
        lines.append("- 排盘/起局计算：" + str(cross_system.get("calculation_status", "unknown")))
        for axis in cross_system.get("comparison_axes", []):
            if isinstance(axis, dict):
                lines.append("- " + str(axis.get("label", axis.get("axis_id", "比较维度"))) + "：")
                for framework_id, perspective in axis.get("perspectives", {}).items():
                    lines.append("  - " + str(framework_id) + "：" + str(perspective))
        for candidate in cross_system.get("synthesis_candidates", []):
            if isinstance(candidate, dict):
                lines.extend(["- 候选假设：" + str(candidate.get("hypothesis", "")),
                              "  - 检验问题：" + str(candidate.get("test_question", "")),
                              "  - 证伪条件：" + str(candidate.get("falsification_rule", ""))])
        lines.append("- 注意：交叉维度是研究提问框架，不代表四个传统体系达成共识，也不是现实证据或预测。")
        lines.append("")
    lines.extend([
        "## 证据边界",
        "",
        "本报告只记录公开来源检索、读取和可追溯性信息。搜索摘要不等于原文结论；域名多样性不等于来源独立；玄学象征只用于启发提问，不参与证据评分；未经过逐条主张核验的内容不得升级为事实。",
        "",
        f"- 关联知识想法 ID：{report.get('idea_id', '')}",
        f"- 关联待审主张 ID：{report.get('claim_id', '')}",
        f"- 建议下一步：{report.get('next_step', '')}",
        "",
        "## 检索／读取失败",
        "",
    ])
    failures = report.get("failures", [])
    if failures:
        for failure in failures:
            lines.append(f"- {failure.get('stage', 'unknown')} | {failure.get('url', '')} | {failure.get('error', '')}")
    else:
        lines.append("- 无")
    content = "\n".join(lines).rstrip() + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)
    return str(path)
