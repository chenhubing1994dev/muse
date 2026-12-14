"""Pure cover-image, unit-economics, script, and platform-copy builders extracted from commercial_workflows."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from muse.commerce_adapters import PlatformAdapterRegistry


def _generate_cover_png(
    output_path: Path,
    *,
    title: str,
    subtitle: str,
    language: str,
    width: int = 1080,
    height: int = 1920,
    badge: str = "MUSE 科技实测",
) -> Path:
    """Render a crisp, high-contrast PNG cover image using Pillow (no external network assets)."""
    from PIL import Image, ImageDraw, ImageFont

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Subtle vertical gradient bands
    strip_h = max(1, (height + 5) // 6)
    grad_strip = Image.new("RGB", (1, strip_h))
    gpx = grad_strip.load()
    denom_h = max(1, height)
    for idx_y in range(strip_h):
        ratio = (idx_y * 6) / denom_h
        gpx[0, idx_y] = (int(10 + 18 * ratio), int(14 + 28 * ratio), int(28 + 46 * (1 - ratio)))
    img = grad_strip.resize((width, height), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(img)

    # Accent frame and geometric header
    margin = max(48, int(min(width, height) * 0.06))
    draw.rectangle(
        [(margin, margin), (width - margin, height - margin)],
        outline=(212, 163, 89),
        width=4,
    )
    draw.rectangle(
        [(margin + 24, margin + 24), (margin + 360, margin + 88)],
        fill=(212, 163, 89),
    )

    def _load_font(size: int) -> Any:
        for cand in (
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ):
            if Path(cand).is_file():
                try:
                    return ImageFont.truetype(cand, size=size)
                except OSError:
                    continue
        return ImageFont.load_default()

    font_badge = _load_font(30)
    font_title = _load_font(68 if width >= 1080 else 44)
    font_sub = _load_font(36 if width >= 1080 else 26)
    font_meta = _load_font(26)

    draw.text((margin + 42, margin + 38), badge[:18], fill=(12, 16, 28), font=font_badge)

    # Wrap title into balanced lines
    clean_title = str(title or "").strip()
    max_chars_line = 12 if width <= 1080 else 18
    lines: list[str] = []
    buf = ""
    for ch in clean_title:
        buf += ch
        if len(buf) >= max_chars_line:
            lines.append(buf)
            buf = ""
    if buf:
        lines.append(buf)
    lines = lines[:4]

    y_cursor = int(height * 0.30)
    for ln in lines:
        draw.text((margin + 36, y_cursor), ln, fill=(244, 247, 255), font=font_title)
        y_cursor += 92

    y_cursor += 32
    sub_text = str(subtitle or "").strip()
    sub_lines = [sub_text[i : i + 20] for i in range(0, min(len(sub_text), 80), 20)]
    for ln in sub_lines:
        draw.text((margin + 36, y_cursor), ln, fill=(176, 204, 240), font=font_sub)
        y_cursor += 54

    footer = f"LANG: {language} | DETERMINISTIC COVER | DRAFT ONLY"
    draw.text((margin + 36, height - margin - 72), footer, fill=(140, 162, 196), font=font_meta)
    img.save(output_path, format="PNG")
    return output_path


def _default_unit_economics_hypothesis(title: str, pricing_hypothesis: dict[str, Any] | None = None) -> dict[str, Any]:
    ph = dict(pricing_hypothesis or {})
    return {
        "title": str(ph.get("title") or title)[:180],
        "price_hypothesis": str(ph.get("price_hypothesis") or "29"),
        "currency": str(ph.get("currency") or "USD").upper(),
        "payment_fee_rate": str(ph.get("payment_fee_rate") or "0.034"),
        "payment_fee_fixed": str(ph.get("payment_fee_fixed") or "0.30"),
        "platform_fee_rate": str(ph.get("platform_fee_rate") or "0.05"),
        "refund_rate": str(ph.get("refund_rate") or "0.05"),
        "compute_cost_per_unit": str(ph.get("compute_cost_per_unit") or "0.20"),
        "build_hours": str(ph.get("build_hours") or "6"),
        "hourly_cost": str(ph.get("hourly_cost") or "25"),
        "fixed_costs": str(ph.get("fixed_costs") or "20"),
        "scenario_units": list(ph.get("scenario_units") or [5, 20, 100]),
        "counter_evidence": dict(
            ph.get("counter_evidence")
            or {
                "free_alternatives": "同类开源指南与免费短视频教程丰富，用户可能优先使用免费资料。",
                "switching_friction": "创作者已有固定剪辑与脚本工作流，迁移需要明确省时收益。",
                "distribution_difficulty": "当前外部平台均为 draft_only，尚未验证自然流量转化率。",
                "compliance_risk": "需人工逐项核实事实引用、字体与素材授权边界。",
            }
        ),
        "kill_criteria": list(
            ph.get("kill_criteria")
            or [
                {"metric": "leads", "operator": "<", "threshold": "10", "by_day": 14},
                {"metric": "settled_orders", "operator": "<", "threshold": "2", "by_day": 30},
            ]
        ),
    }


def _build_cantonese_or_mandarin_script(brief: dict[str, Any], research: dict[str, Any]) -> dict[str, Any]:
    topic = str(brief.get("topic") or "本地 AI 工作流实测").strip()
    language = str(brief.get("language") or "zh-HK").strip()
    duration_seconds = int(brief.get("duration_seconds") or 35)
    target_audience = str(brief.get("target_audience") or "独立开发者与内容创作者").strip()
    facts = research.get("verified_facts") or []
    fact_summary = facts[0]["claim"] if facts else "本地优先工作流可以离线完成剪辑、字幕与质量门禁校验。"

    if language.lower() in {"zh-hk", "yue", "cantonese"}:
        hook = f"仲俾钱买一堆唔啱用嘅云端 AI 订阅？今日实测点样用本地工作流直接搞掂「{topic[:24]}」！"
        segments = [
            {
                "scene_id": "s1_hook",
                "role": "hook",
                "duration_sec": 7,
                "narration": hook,
                "subtitle": hook,
                "visual_description": "深蓝赛博星图开场，大字高亮痛点对比：云端订阅 vs 本地可控流水线",
                "camera_motion": "slow_push_in",
                "bgm_sfx": "科技脉冲低音 + 轻脆提示音（-24 LUFS 避让）",
            },
            {
                "scene_id": "s2_fact",
                "role": "evidence",
                "duration_sec": 10,
                "narration": f"先讲事实，唔吹水：{fact_summary} 全部步骤都有日志同哈希对账，出错会直接截停。",
                "subtitle": f"先讲事实：{fact_summary[:34]}，全程可追溯。",
                "visual_description": "分屏展示命令行任务队列、FFprobe 质检指标与 SHA-256 校验清单",
                "camera_motion": "steady_data_pan",
                "bgm_sfx": "极简电子节拍持续铺底",
            },
            {
                "scene_id": "s3_workflow",
                "role": "solution",
                "duration_sec": 11,
                "narration": f"针对{target_audience}，一条命令就可以由选题、分镜、配音合成做到四平台草稿包，悭返大把重复手工。",
                "subtitle": f"一条命令打通选题、配音合成到四平台草稿包，悭返重复手工。",
                "visual_description": "四步流程图动效：选题研究 → 粤语配音合成 → 人工复核 → 四平台草稿包",
                "camera_motion": "smooth_horizontal_glide",
                "bgm_sfx": "节拍微升 + 转场轻扫音",
            },
            {
                "scene_id": "s4_cta",
                "role": "cta",
                "duration_sec": 7,
                "narration": "重点系默认只出本地草稿，人工睇过先算过关，绝唔会乱自动发布。想试呢套模板，评论区留言「工作流」。",
                "subtitle": "默认只出本地草稿，人工复核先放行。想要模板留言「工作流」。",
                "visual_description": "高对比度结尾卡片：人工复核徽章 + 留言指引 + 事实来源角标",
                "camera_motion": "gentle_settle",
                "bgm_sfx": "干净收尾和弦",
            },
        ]
        cta = "评论区留言「工作流」，获取本地可运行的开源清单与实测配置。"
        style_note = "自然港式/广府粤语口语（唔使/点解/实测/悭返/睇过），短句停顿适合真人或本地粤语 TTS 朗读。"
    else:
        hook = f"还在为重复剪辑和昂贵的云端订阅买单？今天实测如何用本地工作流跑通「{topic[:24]}」。"
        segments = [
            {
                "scene_id": "s1_hook",
                "role": "hook",
                "duration_sec": 7,
                "narration": hook,
                "subtitle": hook,
                "visual_description": "深蓝科技开场，醒目大字呈现痛点对比：零散手工 vs 本地流水线",
                "camera_motion": "slow_push_in",
                "bgm_sfx": "科技脉冲低音 + 清脆开场音效",
            },
            {
                "scene_id": "s2_fact",
                "role": "evidence",
                "duration_sec": 10,
                "narration": f"先看实测事实：{fact_summary} 每一步都有任务编号与哈希校验，异常自动拦截。",
                "subtitle": f"先看实测事实：{fact_summary[:34]}，全程可追溯。",
                "visual_description": "展示 CLI 任务状态、FFprobe 音视频质检报告与 SHA-256 校验结果",
                "camera_motion": "steady_data_pan",
                "bgm_sfx": "极简电子节拍铺底",
            },
            {
                "scene_id": "s3_workflow",
                "role": "solution",
                "duration_sec": 11,
                "narration": f"面向{target_audience}，一条命令串联选题、脚本分镜、合成质检和四平台草稿包，显著压缩重复劳动。",
                "subtitle": "一条命令串联选题、分镜、质检与四平台草稿包。",
                "visual_description": "四阶段流程图：选题研究 → 合成质检 → 人工复核 → 平台草稿包",
                "camera_motion": "smooth_horizontal_glide",
                "bgm_sfx": "轻快转场音效",
            },
            {
                "scene_id": "s4_cta",
                "role": "cta",
                "duration_sec": 7,
                "narration": "全程默认本地草稿模式，必须人工复核通过才导出，绝不私自发布。需要同款模板可在评论区留言「工作流」。",
                "subtitle": "默认本地草稿，人工复核才放行。需要模板请留言「工作流」。",
                "visual_description": "收尾行动卡片：人工复核标识 + 评论区互动提示 + 来源标注",
                "camera_motion": "gentle_settle",
                "bgm_sfx": "柔和收尾和弦",
            },
        ]
        cta = "评论区留言「工作流」，获取可复现的本地配置文件与质检清单。"
        style_note = "简洁自然的中文口播稿，每句 15–28 字，避免书面长难句。"

    fact_checklist = [
        {
            "item_id": f"fc-{idx + 1}",
            "claim": f.get("claim", ""),
            "source": f.get("source", ""),
            "captured_date": f.get("date", ""),
            "verified_before_publish": False,
        }
        for idx, f in enumerate(facts)
    ]

    return {
        "topic": topic,
        "language": language,
        "target_duration_seconds": duration_seconds,
        "style_note": style_note,
        "opening_hook": hook,
        "narration_segments": [
            {"scene_id": s["scene_id"], "text": s["narration"], "duration_sec": s["duration_sec"]}
            for s in segments
        ],
        "shot_list": segments,
        "pacing_and_emotion": {
            "arc": "痛点破冰(0-7s) → 实测证据建立信任(7-17s) → 清晰方案展示(17-28s) → 克制可信 CTA(28-35s)",
            "tone": "务实、克制、重证据，不夸大效果、不承诺躺赚",
        },
        "ending_cta": cta,
        "fact_check_checklist": fact_checklist,
    }


def _build_platform_copy_variants(
    *,
    topic: str,
    language: str,
    script: dict[str, Any],
    research: dict[str, Any],
    platforms: Sequence[str],
    registry: PlatformAdapterRegistry,
) -> dict[str, dict[str, Any]]:
    """Generate platform-differentiated copy strictly respecting each adapter's limits."""
    variants: dict[str, dict[str, Any]] = {}
    cta = script["ending_cta"]
    hook = script["opening_hook"]
    facts = research.get("verified_facts") or []
    source_line = f"事实来源：{facts[0].get('source', '本地实测记录')}（{facts[0].get('date', '2026-12-07')}）" if facts else "事实来源：本地实测记录"

    platform_templates: dict[str, dict[str, Any]] = {
        "douyin": {
            "titles": [
                f"{topic[:28]}｜本地 AI 一条龙实测",
                f"唔使盲买订阅！{topic[:24]} 本地工作流",
                f"35秒看懂：{topic[:28]} 实测全链路",
            ],
            "tags": ["AI工具", "本地AI", "效率工作流", "科技实测", "内容创作"],
            "hashtags": ["#本地AI", "#AI工作流", "#效率工具", "#科技实测"],
            "pinned_comment": f"实测清单已整理好，默认本地草稿不自动发。{cta}",
            "upload_notes": "竖屏 9:16（1080×1920），建议在抖音创作者中心手动核对封面与字幕后再发布。",
        },
        "bilibili": {
            "titles": [
                f"【实测】{topic[:45]}：从选题、粤语配音到四平台草稿包的本地闭环",
                f"本地优先 AI 工作流拆解：{topic[:40]}（附 QA 质检与哈希校验）",
                f"拒绝黑盒自动发布！{topic[:40]} 工程化实测记录",
            ],
            "tags": ["人工智能", "本地AI", "开源工具", "工作流", "视频制作", "效率提升", "科技科普"],
            "hashtags": [],
            "pinned_comment": f"本期为本地实测记录（非商业推广）。{source_line}。欢迎在评论区讨论你的本地工具链！",
            "upload_notes": "B站支持 16:9 横屏与 9:16 竖屏，建议补充清晰分P/简介来源说明并人工上传封面。",
        },
        "xiaohongshu": {
            "titles": [
                f"{topic[:14]}实测🔥",
                f"本地AI省时工作流✨",
                f"一条命令搞定内容草稿包",
            ],
            "tags": ["AI效率工具", "本地AI", "自媒体工作流", "独立开发", "干货分享"],
            "hashtags": ["#AI工具", "#效率神器", "#自媒体干货", "#本地AI", "#工作流"],
            "pinned_comment": "笔记里的工具链全在本地跑，默认只出草稿包不自动发～需要清单踢我！",
            "upload_notes": "小红书标题严格 ≤20 字，封面建议 3:4 或 9:16 清晰大字，正文分段加 emoji 提升可读性。",
        },
        "youtube_shorts": {
            "titles": [
                f"{topic[:62]} | Local-First AI Workflow Demo #Shorts",
                f"How to Automate Content Drafts Locally: {topic[:50]} #Shorts",
                f"Verified Local AI Video Pipeline: {topic[:54]} #Shorts",
            ],
            "tags": ["Local AI", "AI Workflow", "Creator Tools", "Tech Demo", "FFmpeg", "Automation"],
            "hashtags": ["#Shorts", "#LocalAI", "#AIWorkflow", "#TechDemo"],
            "pinned_comment": f"All steps run locally with human review before export. {source_line}",
            "upload_notes": "YouTube Shorts requires <= 180s vertical 9:16 (or square). Upload manually via YouTube Studio after human review.",
        },
    }

    for plat in platforms:
        adapter = registry.get(plat)
        spec = adapter.get_platform_spec()
        tpl = platform_templates[plat]
        max_t = int(spec["title_max_chars"])
        max_d = int(spec["description_max_chars"])
        titles = [t[:max_t] for t in tpl["titles"]]
        hash_str = " ".join(tpl["hashtags"])
        if plat == "bilibili":
            desc = (
                f"【内容定位】{topic}\n"
                f"【核心看点】{hook}\n"
                f"【事实与边界】{source_line}。本视频由本地工具链生成并经人工复核，不构成投资或收益承诺。\n"
                f"【互动】{cta}"
            )[:max_d]
        elif plat == "xiaohongshu":
            desc = (
                f"📌 {hook}\n\n"
                f"✅ 实测亮点：\n1. 本地运行，数据可控\n2. 自动 FFprobe/响度质检\n3. 人工复核通过才导出草稿包\n\n"
                f"🔎 {source_line}\n"
                f"💬 {cta}\n\n{hash_str}"
            )[:max_d]
        elif plat == "youtube_shorts":
            desc = (
                f"{hook}\n\n"
                f"Local-first workflow with FFprobe QA, SHA-256 manifest, and human-in-the-loop review.\n"
                f"{source_line}\n"
                f"{hash_str}"
            )[:max_d]
        else:
            desc = f"{hook}\n{source_line}\n{cta}\n{hash_str}"[:max_d]

        variants[plat] = {
            "platform": plat,
            "display_name": spec["display_name"],
            "publish_mode": "draft_only",
            "external_publish_authorized": False,
            "language": language,
            "title_max_chars": max_t,
            "description_max_chars": max_d,
            "title_candidates": titles,
            "selected_title": titles[0],
            "description": desc,
            "tags": list(tpl["tags"]),
            "hashtags": list(tpl["hashtags"]),
            "pinned_comment": tpl["pinned_comment"],
            "video_spec": {
                "supported_aspect_ratios": spec["supported_aspect_ratios"],
                "max_duration_seconds": spec["max_duration_seconds"],
                "cover_requirements": spec["cover_requirements"],
            },
            "upload_instructions": tpl["upload_notes"],
        }
    return variants
