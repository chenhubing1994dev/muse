"""Pure synthesis, JSON validation, citation matrix, and Mermaid lineage helpers.

Extracted from autonomous_research.py behind staticmethod aliases on
AutonomousResearchEngine to keep the orchestration engine focused and modular.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from muse.research_knowledge import ResearchKnowledgeStore


def decode_model_json_object(raw: Any, required_keys: set[str], *, exact_keys: bool = False) -> dict[str, Any]:
    """Recover one bounded JSON object from common local-model wrappers.

    Accepts a plain object, a fenced object, or a single object surrounded by
    preamble/trailing text. It never merges objects or repairs field values.
    """
    if isinstance(raw, dict):
        candidate = raw
    elif isinstance(raw, str):
        content = raw.strip()
        if len(content) > 64 * 1024:
            raise ValueError("local model JSON response exceeds 64 KiB")
        fence = chr(96) * 3
        if content.startswith(fence):
            lines = content.splitlines()
            if lines and lines[0].startswith(fence):
                lines = lines[1:]
            if lines and lines[-1].strip() == fence:
                lines = lines[:-1]
            content = chr(10).join(lines).strip()
        decoder = json.JSONDecoder()
        candidate = None
        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                candidate = parsed
        except json.JSONDecodeError:
            pass
        if candidate is None:
            for position, character in enumerate(content):
                if character != "{":
                    continue
                try:
                    parsed, _ = decoder.raw_decode(content, position)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict) and required_keys.issubset(parsed):
                    candidate = parsed
                    break
        if candidate is None:
            raise ValueError("local model did not return a complete JSON object")
    else:
        raise ValueError("local model response is not a JSON object")
    if not isinstance(candidate, dict):
        raise ValueError("local model response is not a JSON object")
    invalid_schema = (set(candidate) != required_keys) if exact_keys else (not required_keys.issubset(candidate))
    if invalid_schema:
        raise ValueError("local model JSON object has an invalid schema")
    return candidate


def validate_synthesis(raw: Any, source_count: int) -> dict[str, Any]:
    required = {
        "executive_summary", "cross_source_agreements", "differences",
        "counter_evidence", "design_implications_for_muse",
        "testable_experiments", "uncertainties",
    }
    raw = decode_model_json_object(raw, required)
    if source_count < 2:
        raw["cross_source_agreements"] = []
        raw["differences"] = []
    if not isinstance(raw.get("cross_source_agreements"), list) or not isinstance(raw.get("differences"), list):
        raise ValueError("cross-source synthesis fields must be lists")
    # Optional for compatibility with older injected synthesizers/models.
    raw.setdefault("creator_inspired_hypotheses", [])
    summary = raw.get("executive_summary")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 1200:
        raise ValueError("local synthesis summary is invalid")
    valid_numbers = set(range(1, source_count + 1))
    summary_refs = {int(number) for number in re.findall(r"\[S(\d+)\]", summary)}
    if source_count == 0:
        if summary_refs:
            raise ValueError("source-free synthesis must not cite source IDs")
    elif not summary_refs or not summary_refs.issubset(valid_numbers):
        raise ValueError("local synthesis summary is missing valid source references")
    result: dict[str, Any] = {"executive_summary": summary.strip()}
    cited_lists = {            "cross_source_agreements", "differences", "counter_evidence",
        "design_implications_for_muse", "testable_experiments",
    }
    # Creator-inspired items are hypotheses, not factual findings; novel proposals
    # may be uncited, while any cited source premise is still validated below.
    for key in sorted((required | {"creator_inspired_hypotheses"}) - {"executive_summary"}):
        values = raw.get(key)
        if not isinstance(values, list) or len(values) > 5:
            raise ValueError("local synthesis list is invalid: " + key)
        cleaned = []
        for value in values:
            if isinstance(value, dict):
                value = "; ".join(
                    f"{name}: {detail}" for name, detail in value.items()
                    if isinstance(name, str) and isinstance(detail, (str, int, float, bool))
                )
            max_item_length = 1200 if key == "creator_inspired_hypotheses" else 500
            if not isinstance(value, str) or not value.strip() or len(value) > max_item_length:
                raise ValueError("local synthesis item is invalid: " + key)
            refs = {int(number) for number in re.findall(r"\[S(\d+)\]", value)}
            if key in cited_lists and not refs:
                raise ValueError("local synthesis item is missing source references: " + key)
            if key in {"cross_source_agreements", "differences"} and len(refs) < 2:
                raise ValueError("cross-source claim requires at least two source references")
            if not refs.issubset(valid_numbers):
                raise ValueError("local synthesis cites an unknown source: " + key)
            if key == "creator_inspired_hypotheses":
                has_test_plan = bool(re.search(
                    r"(?i)(?:\b(?:test|experiment|validation)\s*[:：]|\bto test\b|\bmeasure\b|\bcompare\b|通过.{0,60}(?:实验|测试|测量|比较|验证)|(?:实验|测试|测量|比较|验证).{0,80}(?:假设|结果|指标|变量|差异|重复率))",
                    value,
                ))
                has_falsifier = bool(re.search(
                    r"(?i)(?:\b(?:falsifier|falsification condition)\s*[:：]|证伪条件\s*[:：]|反驳条件\s*[:：])",
                    value,
                ))
                if not has_test_plan or not has_falsifier:
                    raise ValueError("creator-inspired hypothesis requires explicit Test and Falsifier clauses")
            cleaned.append(value.strip())
        result[key] = cleaned
    return result


def fallback_creator_synthesis(topic: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Create topic- and symbolic-lens-specific hypotheses without inventing evidence."""
    source_count = min(len(sources), 4)
    refs = "".join(f"[S{index}]" for index in range(1, source_count + 1))
    title = str(topic.get("title") or "Muse 自主研究")[:100]
    question = str(topic.get("question") or title)[:180]
    if source_count:
        summary = (
            f"本轮围绕「{title}」读取了 {source_count} 个公开来源 {refs}。"
            f"来源可提供背景线索，但尚未直接证明象征视角转化为软件能力的效果 {refs}。"
        )
    else:
        summary = (
            f"本轮围绕「{title}」没有获取到可读取的公开来源；"
            "以下仅依据研究问题与象征视角提出创意假设，不包含外部事实结论。"
        )

    lens = str(topic.get("symbolic_lens") or "iching").casefold()
    frameworks = {
        "tarot": [
            ("角色视角矩阵", "针对当前研究目标，把创造者、执行 Agent、反方审查者和维护者的目标/风险/盲点显式列出，可能发现单一视角遗漏的需求。",
             "对同一批研究任务比较单视角与四角色分析产生的可执行方案数、遗漏缺陷数和复核时间。",
             "四角色分析没有增加可执行方案，且缺陷发现率不升或复核成本明显恶化。"),
            ("情境分支树", "把关键选择拆成至少两个替代路径，并为每条路径预先写明触发条件、预期结果和退出条件，可能减少过早锁定单一方案。",
             "在一组历史任务上回放单路径与分支路径决策，比较返工率、恢复时间和错误扩散范围。",
             "分支方案未降低返工率或恢复时间，反而增加无法维护的状态分支。"),
            ("盲点复盘卡", "在执行前强制写出最可能忽略的一个反例、一个依赖和一个失败后果，可能减少确认偏误。",
             "对照启用与未启用复盘卡的任务，统计上线前发现的问题和上线后回滚次数。",
             "预先复盘没有增加有效问题发现，且上线后故障率无改善。"),
        ],
        "vedic_astrology": [
            ("多时间尺度路线图", "针对当前研究目标，把短期修复、中期能力建设和长期目标分层规划，可能减少即时任务挤占基础建设。",
             "连续十个开发周期记录三类工作占比、交付周期和重复故障率，并与现行排程比较。",
             "分层排程没有改善长期任务完成率，或显著拖慢关键短期修复。"),
            ("阶段里程碑与复盘窗", "把长期目标拆成可观测里程碑，并为每个阶段设置固定复盘窗口，可能更早识别方向偏差。",
             "比较采用阶段复盘前后的偏差发现时间、无效投入时长和里程碑达成率。",
             "偏差发现没有提前，且无效投入时长与里程碑达成率无改善。"),
            ("参数与流派假设登记", "把时间尺度、计算口径、版本和前提条件显式记录，可能降低不同研究传统或配置混用造成的错误。",
             "对同一研究任务重跑不同参数配置，检查结果是否可追溯、可复现且差异可解释。",
             "记录参数后仍无法复现结果，或关键差异无法追溯到具体配置。"),
        ],
        "qimen": [
            ("资源位置图", "针对当前研究目标，把任务所需 Agent、工具、权限、资料和算力映射成资源依赖图，可能更快定位执行阻塞点。",
             "在历史失败任务中比较资源图与纯文本排障，测量根因定位时间和重复失败率。",
             "资源图没有缩短定位时间，或资源关系维护成本高于收益。"),
            ("行动窗口调度", "根据资源可用性、任务紧急度和依赖就绪状态选择可执行窗口，可能减少空转与冲突。",
             "在模拟负载中比较固定轮询与窗口感知调度的空闲时间、任务完成时间和失败率。",
             "窗口感知调度未降低空闲时间或失败率，且延迟更高。"),
            ("阻碍分层与替代路径", "把阻碍分为信息、权限、资源、时间和执行路径五类，并为每类维护可逆替代方案，可能提高恢复成功率。",
             "对照分类诊断前后的首次恢复成功率、重试次数和人工介入次数。",
             "首次恢复成功率没有提升，或分类导致错误绕行增加。"),
        ],
        "ziwei": [
            ("领域—角色能力图", "针对当前研究目标，把研究、规划、执行、审查和维护等角色与能力/负载分层建模，可能减少职责重叠。",
             "在相同任务集上比较能力匹配调度与当前调度的任务成功率、交接次数和返工率。",
             "能力匹配没有提高成功率，或交接与返工成本反而增加。"),
            ("长期能力成长轨迹", "把每次任务结果映射回能力短板与成长记录，可能让调度依据真实表现而不是静态标签。",
             "跟踪多个周期的能力评分变化，比较基于历史表现的分工是否提升交付质量。",
             "历史表现无法预测后续质量，或能力轨迹没有带来更好的分工。"),
            ("领域冲突与资源平衡", "显式记录不同工作线争用的时间、算力和注意力，可能减少某条开发线长期挤占其他目标。",
             "比较资源平衡策略前后的等待时间、任务积压和各工作线完成率。",
             "资源平衡未降低积压，或整体吞吐量明显下降。"),
        ],
        "tui_bei_tu": [
            ("预先登记模式定义", "针对当前研究目标，先写清模式的可观察定义、适用范围和失效条件，可能降低事后套合。",
             "用未参与定义的历史样本盲测模式识别，记录命中、误报和漏报。",
             "盲测表现不优于基准率，或结果依赖事后修改定义。"),
            ("多解释竞争池", "对每个模糊模式同时保存多个互斥解释，并要求各自提出不同可观察预测，可能减少单一叙事垄断。",
             "比较单解释与多解释研究的预测区分度、反例发现数和复核者一致性。",
             "多解释并未产生可区分预测，或一致性与预测表现没有改善。"),
            ("基准率与反例优先", "在解释历史模式前先建立基准率和反例集，可能减少只记住吻合案例的选择偏差。",
             "对照加入基准率/反例步骤前后的误报率和校准表现。",
             "误报率没有下降，或校准表现没有改善。"),
        ],
        "iching": [
            ("稳定条件—变化事件—未解矛盾三层知识", "针对当前研究目标，把稳定约束、近期变化和未解决矛盾分层保存，可能让选题器更快发现真正的新问题。",
             "连续十轮比较分层知识与现有知识组织的重复选题率、矛盾发现数和可执行提案数。",
             "重复率没有下降，且矛盾发现或可执行提案数没有提升。"),
            ("状态转换与时位快照", "把任务阶段、时间窗、资源状态、依赖和可行动作保存为可恢复快照，可能改善中断后的续跑能力。",
             "对同一组模拟崩溃任务比较快照恢复与现有恢复流程的耗时、丢失状态数和错误率。",
             "恢复耗时、状态丢失和错误率均无改善。"),
            ("最简可逆行动", "每次发现变化时先选择最小、可回滚且能区分假设的行动，可能降低试错成本。",
             "比较最小可逆实验与一次性大改的验证周期、回滚成本和有效结论数。",
             "最小实验没有降低回滚成本，或得出有效结论所需时间更长。"),
        ],
    }
    selected = frameworks.get(lens, frameworks["iching"])
    source_anchors = []
    for item in sources[:2]:
        if not isinstance(item, dict):
            continue
        source_title = str(item.get("title", "")).strip()[:80]
        source_excerpt = re.sub(r"\s+", " ", str(item.get("text", ""))).strip()[:96]
        if source_title or source_excerpt:
            anchor = f"「{source_title}」" if source_title else "来源片段"
            if source_excerpt:
                anchor += f"原文片段「{source_excerpt}」"
            source_anchors.append(anchor)
    source_context = (
        "；公开来源题名/原文片段（只作启发，未核验其中主张）："
        + "；".join(source_anchors)
        if source_anchors else ""
    )
    hypotheses = [
        f"Hypothesis: {name}——围绕研究主题「{title}」及问题「{question}」，{idea}{source_context} "
        f"Test: {test} Falsifier: {falsifier}"
        for name, idea, test, falsifier in selected
    ]
    return validate_synthesis({
        "executive_summary": summary,
        "cross_source_agreements": [],
        "differences": [],
        "counter_evidence": [],
        "design_implications_for_muse": [],
        "creator_inspired_hypotheses": hypotheses,
        "testable_experiments": [],
        "uncertainties": [
            "本轮假设由主题与象征视角组合生成，不代表象征体系具有预测效力；必须由 Muse 的真实运行数据和对照实验检验。"
        ],
    }, source_count)


def extractive_source_synthesis(topic: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a strict citation-grounded synthesis when local LLM synthesis is offline."""
    bounded = sources[:4]
    source_count = len(bounded)
    if source_count < 2:
        return fallback_creator_synthesis(topic, bounded)
    title = str(topic.get("title") or "Muse 灵感深研")[:90]
    question = str(topic.get("question") or title)[:160]
    counter_q = str(topic.get("counter_query") or "")
    support_indices = [
        idx for idx, src in enumerate(bounded, 1)
        if not counter_q or src.get("query") != counter_q
    ] or [1]
    counter_indices = [
        idx for idx, src in enumerate(bounded, 1)
        if counter_q and src.get("query") == counter_q
    ] or [source_count]
    s_primary = support_indices[0]
    s_counter = counter_indices[0] if counter_indices[0] != s_primary else (2 if s_primary == 1 else 1)

    def clean_title(idx: int) -> str:
        raw = str(bounded[idx - 1].get("title") or f"来源 {idx}")
        return " ".join(raw.split())[:68]

    def clean_snippet(idx: int) -> str:
        raw = str(bounded[idx - 1].get("text") or bounded[idx - 1].get("snippet") or "")
        cleaned = re.sub(r"\[S\d+\]", "", " ".join(raw.split())).strip()
        return cleaned[:100]

    all_refs = "".join(f"[S{idx}]" for idx in range(1, source_count + 1))
    summary = (
        f"围绕「{title}」已提取并校验 {source_count} 份公开来源（含正向检索「{clean_title(s_primary)}」[S{s_primary}]"
        f"与反面/边界检索「{clean_title(s_counter)}」[S{s_counter}]）。"
        f"上述摘要仅整理来源可核验片段，未调用外部云端推理，关键结论仍需逐条核对原文 {all_refs}。"
    )[:1180]
    agreements = [
        (
            f"两条独立检索通道分别命中「{clean_title(s_primary)}」与「{clean_title(s_counter)}」，"
            f"说明围绕「{title[:36]}」存在跨角度公开讨论，且必须同时追踪收益边界 [S{s_primary}][S{s_counter}]。"
        )[:480]
    ]
    differences = [
        (
            f"正向来源侧重机制与效果线索（摘录：{clean_snippet(s_primary) or clean_title(s_primary)}）[S{s_primary}]；"
            f"反面检索提示局限、认知负荷或替代解释（摘录：{clean_snippet(s_counter) or clean_title(s_counter)}）[S{s_counter}]。"
        )[:480]
    ]
    counter_items = [
        (
            f"反面检索「{clean_title(idx)}」提示不可将单一正面文献外推为普遍结论，需排除认知负荷与样本偏差 [S{idx}]。"
        )[:480]
        for idx in counter_indices[:2]
    ]
    implications = [
        (
            f"为 Muse 增加「双检索反证校验」自我升级能力：基于「{clean_title(s_primary)}」与反证约束「{clean_title(s_counter)}」，"
            f"在灵感转化与视频脚本生成前强制绑定正反来源哈希与边界声明 [S{s_primary}][S{s_counter}]。"
        )[:480],
        (
            f"改进 Muse 灵感→作品闭环渲染流水线：将来源可信度、认知负荷控制与关键结构卡转译为高清晰度动态视觉分镜，"
            f"并用隔离回归测试对比改进前后产出质量 {all_refs}。"
        )[:480],
    ]
    experiments = [
        (
            f"对照组 vs 候选组（基线单视角脚本 vs 本提案双检索反证+视觉结构卡脚本），测量来源可追溯率与核心观点复述准确度 [S{s_primary}][S{s_counter}]。"
        )[:480]
    ]
    fallback_hyp = fallback_creator_synthesis(topic, bounded)["creator_inspired_hypotheses"]
    uncertainties = [
        "当前综合由确定性来源摘录通道生成（本机 LLM 服务未运行）；跨来源比较与设计启发需经人工原文复核。",
        f"研究问题「{question[:120]}」尚无随机对照实验数据前，不构成一般性因果定论。",
    ]
    return validate_synthesis(
        {
            "executive_summary": summary,
            "cross_source_agreements": agreements,
            "differences": differences,
            "counter_evidence": counter_items,
            "design_implications_for_muse": implications,
            "creator_inspired_hypotheses": fallback_hyp,
            "testable_experiments": experiments,
            "uncertainties": uncertainties,
        },
        source_count,
    )


def build_fact_citation_matrix(
    synthesis: dict[str, Any] | None, sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Map validated factual synthesis statements to immutable source snapshots.

    This is a navigation/audit index, not an independent verification of the
    model's interpretation. Creator-inspired hypotheses are intentionally excluded.
    """
    if not isinstance(synthesis, dict):
        return []
    source_index = {
        f"S{index}": {
            "source_id": f"S{index}",
            "title": str(source.get("title", ""))[:300],
            "url": str(source.get("url", ""))[:1200],
            "citation_id": source.get("citation_id"),
            "sha256": source.get("sha256"),
        }
        for index, source in enumerate(sources[:4], 1)
    }
    rows: list[dict[str, Any]] = []

    def add(section: str, statement: Any) -> None:
        if not isinstance(statement, str) or not statement.strip():
            return
        refs = list(dict.fromkeys(re.findall(r"\[S(\d+)\]", statement)))
        citations = [source_index[f"S{ref}"] for ref in refs if f"S{ref}" in source_index]
        if citations:
            rows.append({
                "section": section,
                "statement": statement.strip()[:1200],
                "source_ids": [item["source_id"] for item in citations],
                "citations": citations,
                "epistemic_status": "model_synthesized_factual_statement_needs_human_verification",
            })

    add("executive_summary", synthesis.get("executive_summary"))
    for key in (
        "cross_source_agreements", "differences", "counter_evidence",
        "design_implications_for_muse", "testable_experiments",
    ):
        values = synthesis.get(key, [])
        if isinstance(values, list):
            for value in values:
                add(key, value)
    return rows


def verify_source_snapshots(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify in-memory source text against its stored SHA-256 before synthesis/review."""
    if not isinstance(sources, list) or not sources:
        return {"status": "no_sources", "source_count": 0, "verified_count": 0,
                "failed_count": 0, "items": []}
    items = []
    for index, source in enumerate(sources[:8], 1):
        url = source.get("url") if isinstance(source, dict) else None
        text = source.get("text") if isinstance(source, dict) else None
        stored_hash = source.get("sha256") if isinstance(source, dict) else None
        if not isinstance(url, str) or not url or not isinstance(text, str) or not text:
            status, actual_hash = "missing_snapshot", None
        elif not isinstance(stored_hash, str) or not re.fullmatch(r"[a-f0-9]{64}", stored_hash):
            status, actual_hash = "invalid_hash", hashlib.sha256(text.encode("utf-8")).hexdigest()
        else:
            actual_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if actual_hash != stored_hash:
                status = "hash_mismatch"
            else:
                citation_id = source.get("citation_id")
                expected_citation = hashlib.sha256((url + "\n" + stored_hash).encode("utf-8")).hexdigest()[:20]
                status = "citation_id_mismatch" if citation_id and citation_id != expected_citation else "verified"
        items.append({
            "source_id": f"S{index}", "url": str(url or "")[:1200],
            "status": status, "stored_sha256": stored_hash if isinstance(stored_hash, str) else None,
            "actual_sha256": actual_hash,
        })
    failed = sum(item["status"] != "verified" for item in items)
    return {
        "status": "verified" if failed == 0 else "failed",
        "source_count": len(items), "verified_count": len(items) - failed,
        "failed_count": failed, "items": items,
        "factual_synthesis_allowed": failed == 0,
    }


def source_lineage_mermaid(lineage: dict[str, Any]) -> str:
    """Render bounded provenance edges: solid means reviewed, dashed means pending."""
    nodes: dict[str, str] = {}
    labels: dict[str, str] = {}
    edges: list[str] = []
    seen_edges: set[tuple[str, str, str, str]] = set()

    def clean_label(value: Any) -> str:
        text = " ".join(str(value or "").split())[:100]
        for old, new in (('"', "'"), ("|", "/"), ("[", "("), ("]", ")"),
                         ("{", "("), ("}", ")"), ("<", ""), (">", "")):
            text = text.replace(old, new)
        return text or "Untitled source"

    def register(node_id: str, title: str, url: str) -> str | None:
        if not node_id:
            return None
        if node_id in nodes:
            return nodes[node_id]
        if len(nodes) >= 64:
            return None
        diagram_id = f"N{len(nodes) + 1:02d}"
        nodes[node_id] = diagram_id
        labels[diagram_id] = clean_label(f"{title} — {url}")
        return diagram_id

    for source in lineage.get("sources", [])[:32]:
        register(
            str(source.get("source_node_id", "")),
            str(source.get("title", "")),
            str(source.get("url", "")),
        )

    for relation in lineage.get("reviewed_relationships", [])[:80]:
        left_id = str(relation.get("source_node_id", ""))
        right_id = str(relation.get("related_source_node_id", ""))
        left = register(left_id, relation.get("source_title", ""), relation.get("source_ref", ""))
        right = register(right_id, relation.get("related_source_title", ""), relation.get("related_source_ref", ""))
        if not left or not right or left == right:
            continue
        kind = str(relation.get("relationship", "related"))
        key = (left_id, right_id, kind, "reviewed")
        if key in seen_edges:
            continue
        seen_edges.add(key)
        connector = "---" if kind == "independent_of" else "-->"
        edges.append(f'{left} {connector}|已审 {clean_label(kind)}| {right}')

    for candidate in lineage.get("identity_candidates", [])[:80]:
        status = str(candidate.get("status", "pending"))
        if status == "rejected":
            continue
        left_id = str(candidate.get("source_node_id", ""))
        right_id = str(candidate.get("related_source_node_id", ""))
        left = register(left_id, candidate.get("source_title", ""), candidate.get("source_ref", ""))
        right = register(right_id, candidate.get("related_source_title", ""), candidate.get("related_source_ref", ""))
        if not left or not right or left == right:
            continue
        kind = str(candidate.get("candidate_type", "related"))
        key = (left_id, right_id, kind, "reviewed" if status == "accepted" else "pending")
        if key in seen_edges:
            continue
        seen_edges.add(key)
        label = ("待审 " if status == "pending" else "已审 ") + clean_label(kind)
        connector = "-.->" if status == "pending" else ("---" if kind == "canonical_equivalent" else "-->")
        edges.append(f'{left} {connector}|{label}| {right}')

    lines = ["flowchart LR"]
    for diagram_id, label in labels.items():
        lines.append(f'{diagram_id}["{label}"]')
    lines.extend(edges)
    if not edges:
        lines.append("%% 本轮没有已审或待审的来源关系边")
    return "\n".join(lines)


def build_cross_source_discrepancy_candidates(
    synthesis: dict[str, Any] | None, sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Preserve model-reported differences as unresolved review candidates, never verdicts."""
    if not isinstance(synthesis, dict):
        return []
    source_index = {
        f"S{index}": {
            "source_id": f"S{index}", "title": str(source.get("title", ""))[:300],
            "url": str(source.get("url", ""))[:1200],
            "citation_id": source.get("citation_id"), "sha256": source.get("sha256"),
        }
        for index, source in enumerate(sources[:4], 1)
    }
    candidates = []
    for statement in synthesis.get("differences", [])[:8]:
        if not isinstance(statement, str) or not statement.strip():
            continue
        refs = list(dict.fromkeys(re.findall(r"\[S(\d+)\]", statement)))
        citations = [source_index[f"S{ref}"] for ref in refs if f"S{ref}" in source_index]
        if len({item["source_id"] for item in citations}) < 2:
            continue
        candidate_id = hashlib.sha256(
            (statement.strip() + "\n" + "\n".join(item["url"] for item in citations)).encode("utf-8")
        ).hexdigest()[:24]
        candidates.append({
            "candidate_id": candidate_id,
            "statement": statement.strip()[:1200],
            "candidate_kind": "reported_cross_source_discrepancy",
            "source_ids": [item["source_id"] for item in citations],
            "citations": citations,
            "review_state": "pending_human_review",
            "epistemic_status": "unverified_candidate_not_a_finding",
            "possible_explanations": [
                "actual_factual_contradiction",
                "different_time_scope_population_or_method",
                "incomplete_or_ambiguous_source_reporting",
            ],
            "contradiction_confirmed": False,
            "claim_status_changed": False,
        })
    return candidates


def build_counter_evidence_candidates(
    synthesis: dict[str, Any] | None, sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Turn cited counter-evidence statements into pending candidates, not refutation verdicts."""
    if not isinstance(synthesis, dict):
        return []
    source_index = {
        f"S{index}": {
            "source_id": f"S{index}", "title": str(source.get("title", ""))[:300],
            "url": str(source.get("url", ""))[:1200],
            "citation_id": source.get("citation_id"), "sha256": source.get("sha256"),
        }
        for index, source in enumerate(sources[:4], 1)
    }
    candidates = []
    for statement in synthesis.get("counter_evidence", [])[:8]:
        if not isinstance(statement, str) or not statement.strip():
            continue
        refs = list(dict.fromkeys(re.findall(r"\[S(\d+)\]", statement)))
        citations = [source_index[f"S{ref}"] for ref in refs if f"S{ref}" in source_index]
        if not citations:
            continue
        candidate_id = hashlib.sha256(
            (statement.strip() + "\n" + "\n".join(item["url"] for item in citations)).encode("utf-8")
        ).hexdigest()[:24]
        candidates.append({
            "candidate_id": candidate_id, "statement": statement.strip()[:1200],
            "candidate_kind": "counter_evidence_candidate",
            "source_ids": [item["source_id"] for item in citations],
            "citations": citations, "review_state": "pending_human_review",
            "epistemic_status": "unreviewed_counter_evidence_candidate",
            "refutation_confirmed": False, "claim_status_changed": False,
        })
    return candidates


def validate_claim_review(raw: Any, source_count: int) -> dict[str, Any]:
    required = {"verdict", "rationale", "source_refs"}
    raw = decode_model_json_object(raw, required, exact_keys=True)
    if raw["verdict"] not in {"supported", "refuted", "contested", "insufficient"}:
        raise ValueError("claim reviewer verdict is invalid")
    rationale, refs = raw["rationale"], raw["source_refs"]
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 1200:
        raise ValueError("claim reviewer rationale is invalid")
    if not isinstance(refs, list) or not refs or len(refs) > source_count:
        raise ValueError("claim reviewer source references are invalid")
    valid = {f"S{i}" for i in range(1, source_count + 1)}
    if any(not isinstance(ref, str) or ref not in valid for ref in refs):
        raise ValueError("claim reviewer cited an unknown source")
    rationale = rationale.strip()
    verdict = raw["verdict"]
    partial_support_markers = (
        r"(?i)(?:do not directly address|do not contradict|not directly support|"
        r"does not establish|does not demonstrate|no direct evidence|general methodological stance|"
        r"not evidence of|not shown by the source|未直接支持|未能证明|尚未证明|"
        r"没有直接证据|不等于得到支持|未建立因果|没有证明软件收益)"
    )
    if verdict == "supported" and re.search(partial_support_markers, rationale):
        verdict = "insufficient"
        note = "；审查理由承认关键部分未获来源直接支持；未被反驳不等于得到支持。"
        rationale = rationale[:1200 - len(note)] + note
    return {"verdict": verdict, "rationale": rationale,
            "source_refs": list(dict.fromkeys(refs))}


def persist_creator_inspired_hypotheses(
    self,
    topic: dict[str, Any],
    report: dict[str, Any],
    *,
    idea_id: str,
    report_path: str | None,
) -> list[dict[str, Any]]:
    """Persist cited, falsifiable creator-inspired hypotheses without promoting them."""
    synthesis = report.get("synthesis")
    sources = report.get("sources", [])
    hypotheses = synthesis.get("creator_inspired_hypotheses", []) if isinstance(synthesis, dict) else []
    if not isinstance(hypotheses, list) or not hypotheses or not isinstance(sources, list):
        report["creator_inspired_hypothesis_nodes"] = []
        return []

    source_by_number = {
        index: item for index, item in enumerate(sources, start=1)
        if isinstance(item, dict) and isinstance(item.get("url"), str)
    }
    context = report.get("inspiration_context", {})
    context_types = sorted({
        str(item.get("source_type", "unknown"))
        for item in context.get("multi_source_context", [])
        if isinstance(item, dict)
    }) if isinstance(context, dict) else []
    if isinstance(context, dict) and context.get("memory_context"):
        context_types.append("creator_history")

    records: list[dict[str, Any]] = []
    with ResearchKnowledgeStore(self.knowledge_db) as knowledge:
        existing_claims = knowledge.list_nodes(node_type="claim", limit=500)
        for index, hypothesis in enumerate(hypotheses[:3], start=1):
            if not isinstance(hypothesis, str) or not hypothesis.strip():
                continue
            refs = sorted({int(value) for value in re.findall(r"\[S(\d+)\]", hypothesis)})
            if not refs or any(ref not in source_by_number for ref in refs):
                continue
            if not re.search(
                r"(?i)(test|experiment|measure|compare|falsif|validation|reproducib|验证|检验|证伪|实验|测试|观察|评估)",
                hypothesis,
            ):
                continue
            cited_sources = [source_by_number[ref] for ref in refs]
            source_urls = list(dict.fromkeys(item["url"] for item in cited_sources))
            normalized = " ".join(re.sub(r"\[s\d+\]", "", hypothesis.casefold()).split())
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            exact = next(
                (item for item in existing_claims
                 if item.get("metadata", {}).get("hypothesis_digest") == digest),
                None,
            )
            token_set = set(re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]{2}", normalized))
            potential_duplicates = []
            if exact is None and token_set:
                for candidate in knowledge.search_context(hypothesis, limit=8):
                    if candidate.get("node_type") != "claim":
                        continue
                    candidate_tokens = set(re.findall(
                        r"[a-z0-9_]+|[\u3400-\u9fff]{2}",
                        (candidate.get("summary", "") + " " + candidate.get("title", "")).casefold(),
                    ))
                    union = token_set | candidate_tokens
                    overlap = len(token_set & candidate_tokens) / len(union) if union else 0.0
                    if overlap >= 0.45:
                        potential_duplicates.append(candidate["id"])
            if exact is not None:
                node = exact
                if node.get("status") in {"proposed", "unverified"}:
                    node = knowledge.upsert_node(
                        "claim", node["title"], summary=node["summary"],
                        external_ref=node["external_ref"],
                        metadata={
                            **node.get("metadata", {}),
                            "related_topic_keys": list(dict.fromkeys([
                                *node.get("metadata", {}).get("related_topic_keys", []), topic["key"]
                            ])),
                            "source_refs": list(dict.fromkeys([
                                *node.get("metadata", {}).get("source_refs", []),
                                *[f"S{ref}" for ref in refs],
                            ])),
                            "source_urls": list(dict.fromkeys([
                                *node.get("metadata", {}).get("source_urls", []), *source_urls,
                            ])),
                        },
                        provenance=tuple(source_urls), status=node["status"],
                    )
                novelty_status = "exact_duplicate_reused"
            else:
                novelty_status = (
                    "potential_overlap_requires_review" if potential_duplicates
                    else "no_exact_duplicate_found_not_a_novelty_claim"
                )
                node = knowledge.upsert_node(
                    "claim",
                    "创造者启发假设：" + hypothesis[:180],
                    summary=hypothesis[:2000],
                    external_ref="creator-inspired-hypothesis:" + digest,
                    metadata={
                        "author_id": "muse-creator-inspired-research",
                        "hypothesis_digest": digest,
                        "research_topic_key": topic["key"],
                        "related_topic_keys": [topic["key"]],
                        "epistemic_status": "creator_inspired_hypothesis_only",
                        "review_state": "not_researched",
                        "novelty_status": novelty_status,
                        "potential_duplicate_node_ids": potential_duplicates,
                        "source_refs": [f"S{ref}" for ref in refs],
                        "source_urls": source_urls,
                        "creator_context_source_types": context_types,
                        "creator_context_used": bool(context_types),
                        "creator_context_is_evidence": False,
                        "is_evidence": False,
                        "is_prediction": False,
                        "testability_marker_present": True,
                        "requires_support_and_counter_evidence": True,
                        "requires_independent_review": True,
                        "requires_human_confirmation_before_fact_promotion": True,
                        "research_report_path": report_path or "",
                    },
                    provenance=tuple(source_urls), status="proposed",
                )
                existing_claims.append(node)

            knowledge.add_edge(
                idea_id, node["id"], "inspired_by",
                metadata={
                    "origin": "creator_memory_dialogue_research_fusion",
                    "relation_is_not_support_or_refutation": True,
                    "epistemic_status": "creator_inspired_hypothesis_only",
                },
            )
            for ref, source in zip(refs, cited_sources):
                source_node = next(
                    (item for item in knowledge.list_nodes(node_type="source", limit=500)
                     if item.get("external_ref") == source["url"]),
                    None,
                )
                if source_node:
                    knowledge.add_edge(
                        source_node["id"], node["id"], "relates",
                        metadata={
                            "citation_ref": f"S{ref}",
                            "review_state": "unreviewed",
                            "relation_is_not_support_or_refutation": True,
                        },
                    )
            records.append({
                "id": node["id"], "hypothesis_digest": digest,
                "novelty_status": novelty_status,
                "potential_duplicate_node_ids": potential_duplicates,
            })

        idea = knowledge.get_node(idea_id)
        if idea is not None and records:
            knowledge.upsert_node(
                "idea", idea["title"], summary=idea["summary"],
                external_ref=idea["external_ref"],
                metadata={
                    **idea["metadata"],
                    "creator_inspired_hypothesis_node_ids": list(dict.fromkeys([
                        *idea["metadata"].get("creator_inspired_hypothesis_node_ids", []),
                        *[item["id"] for item in records],
                    ])),
                },
                provenance=tuple(idea["provenance"]), status=idea["status"],
            )
    report["creator_inspired_hypothesis_nodes"] = records
    report["creator_inspired_hypothesis_node_ids"] = [item["id"] for item in records]
    return records
