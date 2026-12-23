"""GPT-Researcher / STORM-inspired offline multi-perspective brief engine.

Builds a structured 4-perspective research brief (creator / buyer / skeptic / execution)
plus a lightweight BM25-ranked evidence picker when local docs are supplied.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Mapping, Sequence

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(str(text or "")) if t.strip()]


def bm25_rank_snippets(
    query: str,
    documents: Sequence[str],
    *,
    top_k: int = 3,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict[str, Any]]:
    """Rank local document snippets against ``query`` using lightweight BM25."""
    docs = [str(d or "").strip() for d in documents if str(d or "").strip()]
    if not docs or not str(query or "").strip():
        return []
    q_tokens = _tokenize(query)
    doc_tokens = [_tokenize(d) for d in docs]
    n_docs = len(docs)
    avg_dl = sum(len(dt) for dt in doc_tokens) / max(1, n_docs)

    df: Counter[str] = Counter()
    for dt in doc_tokens:
        for tok in set(dt):
            df[tok] += 1

    scored: list[dict[str, Any]] = []
    for idx, (doc, dt) in enumerate(zip(docs, doc_tokens)):
        tf = Counter(dt)
        dl = len(dt)
        score = 0.0
        for qt in q_tokens:
            f = tf.get(qt, 0)
            if f == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            denom = f + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * (f * (k1 + 1.0)) / max(1e-9, denom)
        if score > 0:
            scored.append({"index": idx, "score": round(score, 4), "snippet": doc[:220]})
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[: max(1, int(top_k))]


def build_multi_perspective_brief(
    topic: str,
    *,
    idea_source: str = "user_input",
    hook_angle: str = "",
    local_documents: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Generate a STORM-style 4-perspective brief ready for video, podcast, carousel & report."""
    clean_topic = str(topic or "").strip() or "高效行动与内容变现方法"
    angle = str(hook_angle or "").strip() or "反常识切入 + 可立即执行的 3 步闭环"
    evidence = bm25_rank_snippets(clean_topic, local_documents or (), top_k=3)

    metrics = list(dict.fromkeys(re.findall(r"\d+(?:\.\d+)?(?:%|倍|万|亿|分钟|小时|天|步|个|条|元)?", clean_topic)))[:3]
    emphasis_tokens = metrics or ["3步闭环", "最小启动", "立即执行"]

    perspectives = [
        {
            "role": "creator",
            "label": "创作者视角",
            "question": f"怎样在 3 秒内讲清「{clean_topic}」的反常识切入点？",
            "takeaway": f"以「{angle}」开场，先抛出痛点对比，再用具体数字或动作收束。",
        },
        {
            "role": "buyer",
            "label": "付费买家视角",
            "question": f"普通人看完「{clean_topic}」后，立刻能省下什么时间或成本？",
            "takeaway": "把抽象概念翻译成「拿来就能用」的清单、模板或对照表，明确预期收益。",
        },
        {
            "role": "skeptic",
            "label": "反对者视角",
            "question": f"为什么很多人尝试「{clean_topic}」却半途而废？",
            "takeaway": "最大卡点是目标过重、步骤太多、缺乏即时反馈，必须砍掉多余动作。",
        },
        {
            "role": "execution",
            "label": "落地执行视角",
            "question": "今天只花 10 分钟，第一步具体怎么跑起来？",
            "takeaway": "① 明确单一目标；② 用最小版本完成首次闭环；③ 记录结果并复用模板。",
        },
    ]

    scenes = [
        {
            "id": "scene_01",
            "title": clean_topic[:24],
            "narration": f"别再靠硬撑了，关于「{clean_topic}」，真正有效的做法其实只有这 3 步。",
            "archetype": "hero_monolith",
            "duration_seconds": 4.0,
        },
        {
            "id": "scene_02",
            "title": "为什么大多数人会卡住",
            "narration": perspectives[2]["takeaway"],
            "archetype": "versus_split",
            "duration_seconds": 4.5,
        },
        {
            "id": "scene_03",
            "title": "立刻落地的 3 个动作",
            "narration": perspectives[3]["takeaway"],
            "archetype": "process_blueprint",
            "duration_seconds": 5.0,
        },
        {
            "id": "scene_04",
            "title": "复利收尾与行动号召",
            "narration": "先收藏对照跑顺一遍，把一次成功的动作沉淀成长期可复用的模板。",
            "archetype": "manifesto_seal",
            "duration_seconds": 3.5,
        },
    ]

    fact_check_checklist = [
        "核对标题与正文中的数字、时长、比例是否存在夸大或无依据承诺",
        "避免绝对化保证词汇（如稳赚、100% 有效、零风险）",
        "明确区分本地已验证实操经验与行业参考区间",
    ]

    return {
        "schema": "muse.autonomous_brief.v1",
        "topic": clean_topic,
        "idea_source": idea_source,
        "hook_angle": angle,
        "emphasis_tokens": emphasis_tokens,
        "perspectives": perspectives,
        "evidence_snippets": evidence,
        "scenes": scenes,
        "fact_check_checklist": fact_check_checklist,
    }


def render_brief_markdown(brief: Mapping[str, Any]) -> str:
    """Render a concise multi-perspective Markdown report from a brief."""
    lines = [
        f"# {brief.get('topic', '创作简报')}",
        "",
        f"- 灵感来源：`{brief.get('idea_source', 'user_input')}`",
        f"- 钩子切角：{brief.get('hook_angle', '')}",
        f"- 重点词：{', '.join(brief.get('emphasis_tokens') or [])}",
        "",
        "## 多视角调研拆解",
        "",
    ]
    for p in brief.get("perspectives") or []:
        lines.append(f"### {p.get('label', p.get('role', ''))}")
        lines.append(f"- 核心问题：{p.get('question', '')}")
        lines.append(f"- 关键结论：{p.get('takeaway', '')}")
        lines.append("")
    if brief.get("evidence_snippets"):
        lines.append("## 本地文档 BM25 精选片段")
        lines.append("")
        for ev in brief["evidence_snippets"]:
            lines.append(f"- [得分 {ev.get('score')}] {ev.get('snippet', '')}")
        lines.append("")
    lines.append("## 事实核查清单")
    lines.append("")
    for item in brief.get("fact_check_checklist") or []:
        lines.append(f"- [ ] {item}")
    return "\n".join(lines) + "\n"
