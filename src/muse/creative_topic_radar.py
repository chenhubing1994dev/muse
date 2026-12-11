"""Local-first Topic Opportunity Radar & Viral Title/Hook Structure Analyzer.

Scores reference or competitor titles across concrete creator retention signals (quantification,
contrarian pain hooks, outcome clarity, curiosity gap, platform length fit, risk-word compliance),
combines optional historical feedback ledger weights, and exports ranked topic proposals plus an
Excel-safe UTF-8-SIG `topics_radar.csv` directly compatible with `muse batch --topics-file`.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file

_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?(?:%|倍|步|個|个|天|小時|小时|分鐘|分钟|招|條|条|萬|万|k|K)?")
_CONTRARIAN_TERMS = ("坑", "誤區", "误区", "別再", "别再", "真相", "反常識", "反常识", "勸退", "劝退", "失敗", "失败", "浪費", "浪费", "唔好", "不要")
_OUTCOME_TERMS = ("提速", "翻倍", "搞掂", "搞定", "實測", "实测", "落地", "直出", "變現", "变现", "日更", "高效", "省時", "省时", "零門檻", "零门槛", "開箱即用", "开箱即用")
_CURIOSITY_TERMS = ("點樣", "点样", "點解", "点解", "怎麼", "怎么", "如何", "為什麼", "为什么", "秘訣", "秘诀", "背後", "背后", "？", "?")

_RADAR_BLUEPRINTS: tuple[dict[str, Any], ...] = (
    {
        "angle_id": "radar_contrarian_pitfall",
        "angle_type": "反常识避坑",
        "style": "contrarian",
        "hook_formula": "[痛点比例] + [高频误区] + [止损动作]",
        "title_hk": "90%人做{niche}都踩錯嘅3個坑，第2個最耗時間",
        "title_cn": "90%人做{niche}都踩错的3个坑，第2个最耗时间",
        "platforms": ["douyin", "xiaohongshu", "youtube_shorts"],
        "key_points_hk": ["點解越勤力越低效", "3個最易忽略嘅瓶頸", "即刻見效嘅止損步驟"],
        "key_points_cn": ["为什么越努力越低效", "3个最容易忽略的瓶颈", "立刻见效的止损步骤"],
        "base_score": 92,
    },
    {
        "angle_id": "radar_speedrun_tutorial",
        "angle_type": "极简实操教学",
        "style": "tutorial",
        "hook_formula": "[极短步骤] + [核心任务] + [开箱结果]",
        "title_hk": "3步搞掂{niche}：新手今晚就能直接上手",
        "title_cn": "3步搞定{niche}：新手今晚就能直接上手",
        "platforms": ["bilibili", "xiaohongshu", "douyin"],
        "key_points_hk": ["準備清單同核心參數", "三步標準化實操", "避免返工嘅自查標準"],
        "key_points_cn": ["准备清单与核心参数", "三步标准化实操", "避免返工的自查标准"],
        "base_score": 90,
    },
    {
        "angle_id": "radar_benchmark_compare",
        "angle_type": "实测数据对比",
        "style": "editorial",
        "hook_formula": "[实测周期/指标] + [方案对比] + [明确结论]",
        "title_hk": "實測7日{niche}：舊做法同新工作流效率差2倍？",
        "title_cn": "实测7天{niche}：旧做法和新工作流效率差2倍？",
        "platforms": ["bilibili", "youtube_shorts", "douyin"],
        "key_points_hk": ["改造前真實耗時統計", "新工作流關鍵提速點", "唔同配置創作者點揀"],
        "key_points_cn": ["改造前真实耗时统计", "新工作流关键提速点", "不同配置创作者怎么选"],
        "base_score": 89,
    },
    {
        "angle_id": "radar_behind_scenes_story",
        "angle_type": "真实复盘故事",
        "style": "story",
        "hook_formula": "[真实场景] + [转折变化] + [可复用经验]",
        "title_hk": "由熬夜返工到穩定日更：我點樣重做{niche}",
        "title_cn": "从熬夜返工到稳定日更：我怎么重做{niche}",
        "platforms": ["xiaohongshu", "douyin", "bilibili"],
        "key_points_hk": ["最崩潰嘅卡點回顧", "拆解成固定流程嘅轉折", "普通人最易複製嘅一步"],
        "key_points_cn": ["最崩溃的卡点回顾", "拆解成固定流程的转折", "普通人最易复制的一步"],
        "base_score": 87,
    },
    {
        "angle_id": "radar_zero_budget_stack",
        "angle_type": "低成本工具栈",
        "style": "tutorial",
        "hook_formula": "[零成本/本地约束] + [全套方案] + [落地成果]",
        "title_hk": "唔使買貴訂閱！一套本地{niche}清單直接抄作業",
        "title_cn": "不用买贵订阅！一套本地{niche}清单直接抄作业",
        "platforms": ["xiaohongshu", "bilibili", "youtube_shorts"],
        "key_points_hk": ["免費/本地核心工具組合", "點樣避開硬件瓶頸", "由靈感到交付完整路徑"],
        "key_points_cn": ["免费/本地核心工具组合", "怎么避开硬件瓶颈", "从灵感到交付完整路径"],
        "base_score": 88,
    },
    {
        "angle_id": "radar_deep_trend_editorial",
        "angle_type": "趋势深度拆解",
        "style": "editorial",
        "hook_formula": "[趋势判断] + [底层逻辑] + [行动路线]",
        "title_hk": "點解越嚟越多創作者轉做{niche}？3個底層信號",
        "title_cn": "为什么越来越多创作者转向{niche}？3个底层信号",
        "platforms": ["bilibili", "youtube_shorts"],
        "key_points_hk": ["行業效率門檻嘅變化", "單兵工作流嘅核心優勢", "接下來最值得押注嘅方向"],
        "key_points_cn": ["行业效率门槛的变化", "单兵工作流的核心优势", "接下来最值得押注的方向"],
        "base_score": 85,
    },
)


def analyze_title_structure(
    title: str,
    *,
    extra_risk_words: Sequence[str] = (),
) -> dict[str, Any]:
    """Score a single title across retention hook mechanics, platform length fit, and risk-word compliance."""
    from muse.cantonese_copy_director import PLATFORM_LIMITS, _RISK_WORDS

    clean = str(title or "").strip()
    length = len(clean)
    has_number = bool(_NUMBER_RE.search(clean))
    has_contrarian = any(t in clean for t in _CONTRARIAN_TERMS)
    has_outcome = any(t in clean for t in _OUTCOME_TERMS)
    has_curiosity = any(t in clean for t in _CURIOSITY_TERMS)

    risk_hits: list[dict[str, str]] = []
    for term, fix in _RISK_WORDS:
        if term in clean:
            risk_hits.append({"term": term, "suggestion": fix})
    for custom in extra_risk_words:
        c = str(custom or "").strip()
        if c and c in clean and not any(r["term"] == c for r in risk_hits):
            risk_hits.append({"term": c, "suggestion": "移除人设禁用词并改成客观描述"})

    # Score out of 100
    score = 45
    if has_number:
        score += 15
    if has_contrarian:
        score += 14
    if has_outcome:
        score += 14
    if has_curiosity:
        score += 10
    if 10 <= length <= 28:
        score += 8
    elif length < 6 or length > 55:
        score -= 10
    score -= len(risk_hits) * 18
    score = max(0, min(100, score))

    formula_parts: list[str] = []
    if has_number:
        formula_parts.append("数字锚点")
    if has_contrarian:
        formula_parts.append("痛点/反常识")
    if has_curiosity:
        formula_parts.append("疑问钩子")
    if has_outcome:
        formula_parts.append("明确结果")
    formula = " + ".join(formula_parts) if formula_parts else "平铺直叙（建议补强数字或痛点钩子）"

    platform_fit = {
        pkey: (length <= int(cfg["title_max_chars"]))
        for pkey, cfg in PLATFORM_LIMITS.items()
    }

    suggestions: list[str] = []
    if not has_number:
        suggestions.append("加入具体数字锚点（如“3步”“2倍”“7天实测”）提升点击率")
    if not has_contrarian and not has_curiosity:
        suggestions.append("补充痛点反差或疑问句（如“为什么…？”“避开这3个坑”）增强前3秒停留")
    if not has_outcome:
        suggestions.append("明确观众看完能拿走的具体结果（如“直接上手”“提速50%”）")
    if length > 20:
        suggestions.append(f"当前 {length} 字超过小红书 20 字上限，发布小红书需准备精简版标题")
    for hit in risk_hits:
        suggestions.append(f"命中风险词「{hit['term']}」：{hit['suggestion']}")

    return {
        "title": clean,
        "char_count": length,
        "hook_score": score,
        "formula": formula,
        "signals": {
            "has_number": has_number,
            "has_contrarian": has_contrarian,
            "has_outcome": has_outcome,
            "has_curiosity": has_curiosity,
        },
        "platform_fit": platform_fit,
        "risk_words": risk_hits,
        "compliant": len(risk_hits) == 0,
        "suggestions": suggestions,
    }


def generate_topic_radar(
    niche: str,
    *,
    output_dir: str | Path | None = None,
    reference_titles: Sequence[str] = (),
    count: int = 6,
    language: str = "zh-HK",
    audience: str = "創作者同埋自媒體人",
    persona: dict[str, Any] | None = None,
    feedback_defaults: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a scored topic opportunity matrix + title diagnostics, optionally exporting CSV & Markdown reports."""
    clean_niche = str(niche or "").strip()
    if not clean_niche:
        raise ValueError("niche must not be empty")

    eff_lang = str((persona or {}).get("language") or language or "zh-HK").strip()
    eff_aud = str((persona or {}).get("audience") or audience or "創作者同埋自媒體人").strip()
    extra_risk = list((persona or {}).get("extra_risk_words") or ())
    is_hk = eff_lang == "zh-HK"

    title_analyses = [
        analyze_title_structure(t, extra_risk_words=extra_risk)
        for t in reference_titles
        if str(t or "").strip()
    ]

    # Detect dominant winning signals from reference titles + feedback ledger
    fb_style = (feedback_defaults or {}).get("recommended_style") if (feedback_defaults or {}).get("has_history") else None
    ref_contrarian_ratio = (
        sum(1 for a in title_analyses if a["signals"]["has_contrarian"]) / max(1, len(title_analyses))
        if title_analyses
        else 0.0
    )

    proposals: list[dict[str, Any]] = []
    for bp in _RADAR_BLUEPRINTS:
        score = int(bp["base_score"])
        boost_reasons: list[str] = []
        if fb_style and bp["style"] == fb_style:
            score += 6
            boost_reasons.append(f"命中历史复盘胜出风格 {fb_style}")
        if ref_contrarian_ratio >= 0.5 and bp["style"] == "contrarian":
            score += 3
            boost_reasons.append("对标参考标题反常识密度高")

        t_hk = bp["title_hk"].format(niche=clean_niche)
        t_cn = bp["title_cn"].format(niche=clean_niche)
        primary_title = t_hk if is_hk else t_cn
        kps = list(bp["key_points_hk"] if is_hk else bp["key_points_cn"])
        t_check = analyze_title_structure(primary_title, extra_risk_words=extra_risk)

        proposals.append({
            "angle_id": bp["angle_id"],
            "angle_type": bp["angle_type"],
            "opportunity_score": min(100, score),
            "style": bp["style"],
            "language": eff_lang,
            "audience": eff_aud,
            "hook_formula": bp["hook_formula"],
            "recommended_title": primary_title,
            "title_zh_hk": t_hk,
            "title_zh_cn": t_cn,
            "hook_score": t_check["hook_score"],
            "compliant": t_check["compliant"],
            "recommended_platforms": list(bp["platforms"]),
            "key_points": kps,
            "boost_reasons": boost_reasons,
        })

    proposals.sort(key=lambda item: (-item["opportunity_score"], -item["hook_score"], item["angle_id"]))
    selected = proposals[: max(1, min(len(proposals), int(count)))]

    result: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "niche": clean_niche,
        "language": eff_lang,
        "audience": eff_aud,
        "feedback_style_boost": fb_style,
        "reference_titles_analyzed": len(title_analyses),
        "title_diagnostics": title_analyses,
        "proposals_count": len(selected),
        "proposals": selected,
    }

    if output_dir is not None:
        out_root = Path(output_dir).resolve()
        out_root.mkdir(parents=True, exist_ok=True)

        # 1. Excel-safe UTF-8-SIG topics_radar.csv compatible with `muse batch --topics-file`
        csv_path = out_root / "topics_radar.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=["topic", "style", "language", "audience", "target_seconds", "key_points"])
            writer.writeheader()
            for item in selected:
                writer.writerow({
                    "topic": item["recommended_title"],
                    "style": item["style"],
                    "language": item["language"],
                    "audience": item["audience"],
                    "target_seconds": 35,
                    "key_points": "; ".join(item["key_points"]),
                })

        # 2. Markdown executive radar report
        md_lines = [
            f"# 选题机会雷达与标题结构报告：{clean_niche}",
            "",
            f"- **生成时间 (UTC)**：{result['generated_at']}",
            f"- **语言 / 受众**：`{eff_lang}` / {eff_aud}",
            f"- **历史复盘加权风格**：`{fb_style or '未启用'}`",
            f"- **批量导入清单**：`topics_radar.csv`（可直接用于 `python -m muse.main batch --topics-file`）",
            "",
            "## 1. 推荐选题机会榜",
            "",
            "| 排名 | 机会分 | 切角类型 | 风格 | 推荐主标题 | 钩子公式 |",
            "|---|---|---|---|---|---|",
        ]
        for idx, item in enumerate(selected, start=1):
            md_lines.append(
                f"| #{idx} | **{item['opportunity_score']}** | {item['angle_type']} | `{item['style']}` | {item['recommended_title']} | {item['hook_formula']} |"
            )

        if title_analyses:
            md_lines.extend([
                "",
                "## 2. 参考/竞品标题结构诊断",
                "",
                "| 标题 | 钩子分 | 字数 | 合规 | 结构拆解 | 优化建议 |",
                "|---|---|---|---|---|---|",
            ])
            for a in title_analyses:
                comp = "通过" if a["compliant"] else "需修改"
                sugg = "；".join(a["suggestions"][:2]) or "结构均衡，可直接测试"
                md_lines.append(
                    f"| {a['title']} | **{a['hook_score']}** | {a['char_count']} | {comp} | {a['formula']} | {sugg} |"
                )

        md_path = out_root / "TOPIC_RADAR_REPORT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

        json_path = out_root / "topic_radar.json"
        json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["artifacts"] = {
            "topics_radar_csv": {"file": csv_path.name, "sha256": _sha256_file(csv_path)},
            "topic_radar_report_md": {"file": md_path.name, "sha256": _sha256_file(md_path)},
            "topic_radar_json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        }

    return result
