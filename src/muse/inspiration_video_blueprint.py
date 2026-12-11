"""Viral video blueprint compilation helpers extracted from muse.inspiration_evolution."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _short_clean(text: Any, limit: int = 80) -> str:
    cleaned = re.sub(r"\[S\d+\]", "", " ".join(str(text or "").split())).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 1)].rstrip() + "…"

def _extract_source_citations(report: dict[str, Any]) -> list[dict[str, Any]]:
    raw_sources = report.get("sources") if isinstance(report.get("sources"), list) else []
    counter_query = str(report.get("counter_query") or "")
    citations: list[dict[str, Any]] = []
    for index, src in enumerate(raw_sources[:6], 1):
        if not isinstance(src, dict) or not isinstance(src.get("url"), str):
            continue
        role = "counter_evidence" if counter_query and src.get("query") == counter_query else "supporting"
        citations.append({
            "citation_id": str(src.get("citation_id") or f"S{index}"),
            "title": str(src.get("title") or f"Source {index}")[:200],
            "url": src["url"],
            "source_kind": str(src.get("source_kind") or "web_source"),
            "role": role,
            "sha256": src.get("sha256"),
            "chars": int(src.get("chars") or 0),
            "snippet": _short_clean(src.get("search_snippet") or src.get("snippet") or "", 200),
        })
    return citations

def compile_viral_video_blueprint(
    *,
    workspace: Path,
    blueprints_dir: Path,
    inspiration: dict[str, Any],
    report: dict[str, Any] | None,
    dossiers: list[dict[str, Any]],
    evolution_cycle_id: str | None = None,
    symbolic_inspiration: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], Path]:
    """Compile researched findings + counter-evidence into a high-retention 6-act video blueprint."""
    blueprints_dir.mkdir(parents=True, exist_ok=True)
    raw_title = _short_clean(inspiration.get("title") or "AI 灵感反证进化闭环", 44)
    if re.search(r"(?:\d+(?:\.\d+)?\s*[%％]|百分之[零一二三四五六七八九十百千万两0-9]+|[一二三四五六七八九十]+成)", raw_title):
        # Preserve the original claim in the research record, but never promote an
        # unsupported percentage into public-facing copy.
        raw_title = "主动找反证，让AI研究更可靠"
    citations = _extract_source_citations(report or {})
    support_cites = [c for c in citations if c["role"] == "supporting"] or citations[:2]
    counter_cites = [c for c in citations if c["role"] == "counter_evidence"] or citations[-1:]
    coverage_score = int((report or {}).get("evidence_coverage_score") or 0)
    domain_count = int((report or {}).get("domain_count") or 0)
    source_count = len(citations)
    source_label = f"{source_count} 条可追溯来源" if source_count else "来源候选待补齐"
    domain_label = f"独立域名 {domain_count} 组" if domain_count else "独立域名数量待核验"
    synthesis = (report or {}).get("synthesis") if isinstance((report or {}).get("synthesis"), dict) else {}

    s1_title = _short_clean(support_cites[0]["title"], 46) if support_cites else "支持来源待核验"
    c1_title = _short_clean(counter_cites[0]["title"], 46) if counter_cites else "反证来源待核验"
    implication_text = "将正反双路检索与可复现测试绑定到灵感→改进提案→可审阅创作包流程"
    counter_text = _short_clean(
        (synthesis.get("counter_evidence") or ["缺乏原始出处与反例检验的流畅结论，极易把相关性误当成因果事实"])[0],
        84,
    )
    hook_headline = raw_title[:24]

    acts = [
        {
            "id": "act-01",
            "chapter": "01 / 3-SEC HOOK",
            "headline": hook_headline,
            "subheadline": "差别不在提示词长短，而在是否核验来源与反例",
            "stat_value": "证据优先",
            "stat_label": "来源核验 · 反证检索 · 适用边界",
            "citation_badge": "研究方法 · 来源需核验",
            "visual_mode": "hook_radar",
            "accent": "#00f0ff",
            "narration_zh": "为什么有些 AI 内容看起来很流畅，却不能直接当成事实？关键不在提示词有多长，而在是否回到原始来源、主动寻找反例，并说明适用边界。",
            "narration_yue": "點解有啲 AI 內容講得好流暢，都唔可以即刻當真？重點唔係提示詞有幾長，而係有冇返去核對原始來源、主動搵反例，同埋講清楚適用邊界。",
            "caption": "AI内容讲得顺，不等于有证据：先核验来源，再找反例",
        },
        {
            "id": "act-02",
            "chapter": "02 / COGNITIVE TRAP",
            "headline": "流畅表达 ≠ 真实证据",
            "subheadline": "流畅表达可能掩盖不确定性",
            "stat_value": "3大盲区",
            "stat_label": "只搜正向例证 · 把摘要当原文 · 无视受众认知负荷",
            "citation_badge": "来源与反证必须回到原文核验",
            "visual_mode": "pain_split",
            "accent": "#ff4d6d",
            "narration_zh": "生成式 AI 可能把错误内容说得很流畅。遇到关键事实、数字或引用，应检查原始出处、发布时间、研究方法和反面证据。",
            "narration_yue": "生成式 AI 有時會將錯嘅內容講到好流暢。遇到重要事實、數字或者引文，要返去睇原始出處、日期、研究方法同反面證據。",
            "caption": "流畅表达不等于事实：越自信的模型，越容易放大单一视角盲区",
        },
        {
            "id": "act-03",
            "chapter": "03 / DUAL RESEARCH",
            "headline": "支持与反证双路检索",
            "subheadline": s1_title,
            "stat_value": source_label,
            "stat_label": domain_label,
            "citation_badge": "支持来源候选 [S1] + 原文快照" if support_cites else "支持来源待补齐",
            "visual_mode": "evidence_bars",
            "accent": "#38ef7d",
            "narration_zh": "先列出支持候选，再独立搜索反证；每条来源记录链接、原文位置、时间和审查状态。没有来源就标记待补齐，不用估算数字填空。",
            "narration_yue": "先整理支持候選，再獨立搵反證；每條來源都記低連結、原文位置、時間同審查狀態。未有來源就標記待補，唔用估出嚟嘅數字扮完整。",
            "caption": "真正的深研：支持与反证分开查，来源缺失就明确标记",
        },
        {
            "id": "act-04",
            "chapter": "04 / COUNTER-EVIDENCE",
            "headline": "主动找反证，结论反而更值钱",
            "subheadline": c1_title,
            "stat_value": "正反对抗",
            "stat_label": "记录支持证据、反例与适用边界；缺失项明确标记待补齐",
            "citation_badge": "反证来源候选 [S2] · 证据边界" if counter_cites else "反证来源待补齐",
            "visual_mode": "counter_balance",
            "accent": "#d8b46a",
            "narration_zh": "呈现观点时，把反面证据、适用条件和失效边界一起讲清楚，避免把单一案例包装成普遍规律。",
            "narration_yue": "講一個觀點時，要連反面證據、適用條件同失效邊界一齊交代，唔好將單一例子包裝成普遍規律。",
            "caption": "把反面证据与适用边界讲清楚，避免单一案例被误当成普遍规律",
        },
        {
            "id": "act-05",
            "chapter": "05 / SELF-EVOLUTION",
            "headline": "每条灵感都可以形成待审核提案",
            "subheadline": implication_text[:54],
            "stat_value": f"{len(dossiers)} 份提案",
            "stat_label": "研究结果 → 待审核提案 → 独立复核与回归测试",
            "citation_badge": "Muse Commander · 人工审批门禁",
            "visual_mode": "evolution_loop",
            "accent": "#9d7cff",
            "narration_zh": "研究结果可以沉淀成改进提案；只有经过独立审查、回归测试和明确批准，才进入能力升级。视频生成和发布也必须通过任务审批、素材授权和成品检查。",
            "narration_yue": "研究結果可以整理成改進提案；要經過獨立審查、回歸測試同明確批准，先可以升級能力。影片生成同發布亦要先過任務審批、素材授權同成品檢查。",
            "caption": "研究结果先变成待审提案：审查、测试、批准之后再升级",
        },
        {
            "id": "act-06",
            "chapter": "06 / ACTION CHECKLIST",
            "headline": "今天就能落地的三步进化法",
            "subheadline": "①记录灵感 · ②寻找反证 · ③整理创作包并审核",
            "stat_value": "三步执行",
            "stat_label": "研究问题 · 证据边界 · 发布前检查",
            "citation_badge": "MUSE · PROMETHEUS STUDIO",
            "visual_mode": "action_seal",
            "accent": "#00f0ff",
            "narration_zh": "把它落地成三步：第一，记录问题和假设；第二，主动找支持与反证；第三，整理文案、分镜、旁白和素材授权清单，完成审片后再决定是否发布。",
            "narration_yue": "落地就係三步：第一，記低問題同假設；第二，主動搵支持同反證；第三，整理文案、分鏡、旁白同素材授權清單，審片之後先決定發唔發布。",
            "caption": "三步把灵感变成可审阅创作包：记录 → 找反证 → 审核",
        },
    ]

    full_title = f"{raw_title}｜AI反证进化三步法"
    hook_text = acts[0]["caption"]
    citations_summary = "\n".join(
        f"- [{c['citation_id']}] ({c['role']}) {c['title']} — {c['url']}"
        for c in citations[:6]
    ) or "- [Local] Muse Knowledge & Philosophy Stores（本机离线知识图谱）"

    douyin_desc = (
        f"{hook_text}\n\n"
        "为什么有些 AI 内容看起来流畅，却不一定可靠？拆解「记录问题 → 核验来源 → 搜索反证 → 整理创作包」的可审阅流程：\n"
        "1️⃣ 00:00 为什么AI内容需要来源核验\n"
        "2️⃣ 00:09 流畅表达 ≠ 事实（引用边界拆解）\n"
        "3️⃣ 00:18 正反双路深研与来源快照\n"
        "4️⃣ 00:34 研究结果整理为待审核提案\n"
        "5️⃣ 00:43 三步执行与发布前检查\n\n"
        "#人工智能 #AI工具 #认知升级 #内容创作 #自我进化 #效率神器\n"
        "⚠️ 内容说明：画面由程序化动态图形生成，观点含来源边界，实操效果因场景而异。"
    )
    wechat_desc = (
        f"{hook_text}\n\n"
        "看懂「从一条灵感走到可审阅创作包」的流程。欢迎转发给同样在做 AI 与内容创作的朋友，你平时查证 AI 信息最怕踩哪个坑？评论区聊聊。\n\n"
        "#AI进化 #知识管理 #个人成长 #自媒体干货 #深度学习"
    )
    youtube_desc = (
        f"{full_title}\n\n"
        f"{hook_text}\n\n"
        "In this breakdown, we show how to record a hypothesis, inspect original sources, search for counter-evidence, "
        "and prepare a reviewable creator brief. Video rendering and publishing remain gated by workflow admission, asset rights and human approval.\n\n"
        "Chapters:\n"
        "00:00 Hook — Why Fluent AI Output Still Needs Verification\n"
        "00:09 Fluent Text Is Not Verified Evidence\n"
        "00:18 Dual-Channel Support & Counter-Evidence Research\n"
        "00:27 Explaining Counter-Evidence and Its Limits\n"
        "00:36 Self-Improvement Proposals (Human-Gated Evolution)\n"
        "00:44 3-Step Action Checklist\n\n"
        f"Verified Source References:\n{citations_summary}\n\n"
        "Disclosure: This is a draft creator brief; no video render, synthesized voiceover or publication has been performed. Source references remain subject to review."
    )

    blueprint = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inspiration_id": inspiration["id"],
        "topic_key": (report or {}).get("topic_key") or f"creator-hypothesis-review:{inspiration['id']}",
        "evolution_cycle_id": evolution_cycle_id or "",
        "title": full_title,
        "subtitle": "MUSE · AUTONOMOUS RESEARCH → SELF-EVOLUTION → STUDIO",
        "hook_3s": hook_headline,
        "hook_caption": hook_text,
        "evidence_coverage_score": coverage_score,
        "symbolic_inspiration": list(symbolic_inspiration or []),
        "acts": acts,
        "source_notes": {
            "title": citations[0]["title"] if citations else "来源待核验",
            "publisher": citations[0].get("source_kind", "来源记录") if citations else "本地研究记录",
            "published_at": citations[0].get("published_at", "") if citations else "",
            "doi": citations[0].get("doi", "") if citations else "",
            "pdf": citations[1]["url"] if len(citations) > 1 else (citations[0]["url"] if citations else ""),
            "relevant_sections": {
                "Hook": "来源核验与反证边界",
                "Support": s1_title,
                "Counter": c1_title,
                "SelfImprovement": f"生成 {len(dossiers)} 份待审核升级提案",
            },
            "citations": citations,
            "editorial_boundary": "视频中的数据展示、研究线索均带来源边界；任何自动化提案须经人工审校批准；不构成播放量或商业收益保证。",
        },
        "platform_copy": {
            "douyin": {
                "title_variants": [
                    "别只让AI顺着你说：用来源核验和反证检索把灵感变成可审阅成果",
                    "别只让AI顺着你编故事：3步把灵感整理成可验证研究计划",
                    "深度科普｜为什么AI越说越顺，你却越用越焦虑？看懂这4步闭环",
                ],
                "caption": hook_text,
                "description": douyin_desc,
                "hashtags": ["#人工智能", "#AI进化", "#认知升级", "#内容创作", "#思维模型"],
                "tags": ["人工智能", "AI工具", "自我进化", "内容创作", "思维升级"],
                "pinned_comment": "把「先找反证，再下结论」贴在工位上。关键事实回到原始出处核验；未核实的内容就明确标成待验证。",
            },
            "wechat_channels": {
                "title_variants": [
                    "为什么AI用得多却未必积累成果？从反证检索开始",
                    "一条灵感如何经过研究、反证与人工审核，变成可审阅创作包？",
                    "AI 时代最稀缺的能力：不是提问，而是主动找反证的思维闭环",
                ],
                "caption": hook_text,
                "description": wechat_desc,
                "hashtags": ["#AI进化", "#知识管理", "#认知升级", "#自媒体干货", "#生产力"],
                "tags": ["AI工具", "知识管理", "自我提升", "视频创作"],
                "pinned_comment": "转发给身边正在用 AI 写稿/做视频的朋友：别只让 AI 当夸夸群，给它加上「反证闭环」，质量立刻拉开差距。",
            },
            "youtube": {
                "title_variants": [
                    "Why AI Workflows Need a Counter-Evidence Loop",
                    "How Research and Counter-Evidence Turn Ideas Into Reviewable Creator Briefs",
                    "Stop Blindly Trusting AI: Build a Reviewable Research-to-Creator Workflow",
                ],
                "caption": hook_text,
                "description": youtube_desc,
                "hashtags": ["#AIWorkflow", "#AutonomousAgents", "#FactChecking", "#Productivity", "#SystemDesign"],
                "tags": ["AI workflow", "autonomous research", "counter evidence", "self improving agent", "content pipeline"],
                "pinned_comment": "Every claim in this breakdown cites its verification boundary and counter-evidence search path. Which step in your AI workflow fails most often?",
            },
            "youtube_shorts": {
                "title_variants": [
                    "Stop Blindly Trusting AI — Add a Counter-Evidence Loop #AI #Productivity",
                    "Why Fluent AI Lies & How To Turn Ideas Into Assets in 50 Seconds",
                ],
                "caption": hook_text,
                "description": youtube_desc,
                "hashtags": ["#Shorts", "#AIWorkflow", "#FactChecking", "#TechExplained"],
                "tags": ["Shorts", "AI workflow", "counter evidence", "automation"],
                "pinned_comment": "Save these 3 steps: 1) Log the hypothesis, 2) Search counter-evidence before trusting, 3) Compile & review before publishing.",
            },
            "bilibili": {
                "title_variants": [
                    "【硬核科普】别让AI一本正经胡说八道：正反双路深研与证据边界",
                    "告别AI一本正经胡说八道：正反双路深研与人工审核流程",
                ],
                "caption": hook_text,
                "description": youtube_desc,
                "hashtags": [],
                "tags": ["人工智能", "AI", "知识图谱", "自动化", "科普", "生产力"],
                "pinned_comment": "视频全程附带本地研究账本与核验边界声明，任何自我修改代码提案均严格经过独立审查与人工审批门禁。",
            },
            "tiktok": {
                "title_variants": [
                    "Why Fluent AI Output Still Needs Verification",
                ],
                "caption": hook_text,
                "description": youtube_desc,
                "hashtags": ["#AITips", "#AIWorkflow", "#FactCheck", "#TechTok"],
                "tags": ["AI tips", "workflow", "fact checking", "automation"],
                "pinned_comment": "Don't just prompt for confirmation—force your workflow to search counter-evidence first.",
            },
        },
        "dossiers": dossiers,
    }
    target = blueprints_dir / f"{inspiration['id']}.json"
    encoded = json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n"
    target.write_text(encoded, encoding="utf-8")
    (blueprints_dir / "latest-blueprint.json").write_text(encoded, encoding="utf-8")
    return blueprint, target
