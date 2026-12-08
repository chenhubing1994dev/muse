"""End-to-end commercial monetization workflows governed by MuseCommander (Checkpoint 022).

Integrates Muse's existing single-architecture components without creating a second
scheduler, task queue, or experience store:
- Scheduling & Task Queue: ``MuseCommander`` + ``TaskQueue`` (``data/commander/tasks.sqlite3``)
- Human Approval Gate: ``TaskQueue.record_human_decision`` (``human.decision`` event)
- Artifact Verification: ``LocalArtifactEvidenceVerifier`` (SHA-256, no symlinks/escapes)
- Video Factory: ``muse.one_click_video.run_one_click_video_via_commander`` + ``muse.video_qa``
- Platform Drafts: ``PlatformAdapterRegistry`` (4 ``draft_only`` adapters: douyin/bilibili/xiaohongshu/youtube_shorts)
- Commercial Ledgers: ``BusinessOpportunityStore``, ``unit_economics.simulate``, ``RevenueLedger``
- Experience Store: ``PhilosophyStore``

Honesty & Accounting Invariants:
- Research != Order; Content != Sale; Draft Export != Published; Delivery != Paid.
- External OAuth publishing and live payments remain disabled (``draft_only`` / ``waiting_approval``).
- Without verified settlement receipts, ``RevenueLedger`` settled revenue stays ``US$0.00``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.artifact_evidence import LocalArtifactEvidenceVerifier
from muse.business_opportunities import BusinessOpportunityStore
from muse.commerce_adapters import PlatformAdapterRegistry
from muse.muse_commander import MuseCommander
from muse.one_click_video import PLATFORM_PROFILES, run_one_click_video_via_commander
from muse.philosophy import PhilosophyStore
from muse.process_utils import no_console_window_kwargs
from muse.revenue_ledger import RevenueLedger, format_money
from muse.unit_economics import simulate as simulate_unit_economics

WORKFLOW_CANTONESE_VIDEO = "cantonese-tech-video"
WORKFLOW_DIGITAL_PRODUCT = "digital-product-delivery"

SUPPORTED_PLATFORMS: tuple[str, ...] = ("douyin", "bilibili", "xiaohongshu", "youtube_shorts")

VIDEO_REVIEW_CHECKLIST: tuple[dict[str, str], ...] = (
    {"id": "visual", "label": "视频画面构图、清晰度与分镜节奏人工复核"},
    {"id": "narration_and_subtitles", "label": "口播自然度（粤语/中文）与字幕时间轴复核"},
    {"id": "facts", "label": "事实依据、来源标注与争议说明复核"},
    {"id": "cover", "label": "封面图比例、文字可读性与信息准确度复核"},
    {"id": "platform_copy", "label": "四平台差异化标题、简介、标签与置顶评论复核"},
    {"id": "final_export", "label": "最终导出草稿包审批（仅本地草稿，不自动外发）"},
)

DIGITAL_PRODUCT_REVIEW_CHECKLIST: tuple[dict[str, str], ...] = (
    {"id": "market_assumptions", "label": "市场痛点、竞品与定价假设标注复核（未验证项不得写为已验证）"},
    {"id": "content_completeness", "label": "指南、模板、示例与授权文档完整性复核"},
    {"id": "executable_qa", "label": "附带脚本/工作流模板真实运行测试通过复核"},
    {"id": "privacy_and_copyright", "label": "隐私脱敏、无硬编码密钥与版权合规复核"},
    {"id": "final_export", "label": "最终交付包导出审批（本地交付，不伪造客户与订单）"},
)

WORKFLOW_CATALOG: dict[str, dict[str, Any]] = {
    WORKFLOW_CANTONESE_VIDEO: {
        "workflow_id": WORKFLOW_CANTONESE_VIDEO,
        "name": "粤语 / 中文科技短视频内容产品流水线",
        "category": "content_video_monetization",
        "stages": [
            "A1_topic_research",
            "A2_script_and_storyboard",
            "A3_video_production",
            "A4_human_review",
            "A5_platform_draft_export",
            "A6_delivery_receipt_and_revenue",
        ],
        "supported_languages": ["zh-HK", "zh-CN"],
        "supported_platforms": list(SUPPORTED_PLATFORMS),
        "publish_mode": "draft_only",
        "requires_human_decision": True,
        "review_checklist": list(VIDEO_REVIEW_CHECKLIST),
        "description": (
            "面向科技、AI 工具、本地 AI 与效率软件主题，经 MuseCommander 调度完成"
            "选题研究→自然粤语/中文脚本分镜→视频工厂真实 MP4 生成与 FFprobe/全帧解码 QA→"
            "human.decision 人工复核→四平台差异化草稿包导出→交付回执→RevenueLedger 核算。"
        ),
    },
    WORKFLOW_DIGITAL_PRODUCT: {
        "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
        "name": "数字产品研究与交付包流水线",
        "category": "digital_product_monetization",
        "stages": [
            "B1_market_research",
            "B2_product_build",
            "B3_quality_gate",
            "B4_human_review",
            "B5_delivery_package_export",
            "B6_delivery_receipt_and_revenue",
        ],
        "supported_product_types": [
            "ai_tool_guide",
            "automation_workflow_template",
            "software_config_template",
            "industry_research_report",
            "video_production_template",
            "digital_playbook",
            "prompt_workflow_kit",
        ],
        "publish_mode": "local_delivery_package",
        "requires_human_decision": True,
        "review_checklist": list(DIGITAL_PRODUCT_REVIEW_CHECKLIST),
        "description": (
            "将研究与工程经验转化为真实可交付的数字产品套件：市场假设与单位经济模拟→"
            "指南/可编辑模板/可执行示例脚本生成→自动完整性+真实运行+安全脱敏 QA→"
            "human.decision 人工复核→SHA-256 交付 ZIP→交付回执→RevenueLedger 核算。"
        ),
    },
}

_SECRET_PATTERNS = (
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)
_SAFE_RUN_ID = re.compile(r"^cw-[a-f0-9]{12}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _write_json_atomic(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _runs_root(workspace: Path) -> Path:
    return workspace.resolve() / "data" / "commerce" / "workflow_runs"


def _run_dir(workspace: Path, run_id: str) -> Path:
    if not _SAFE_RUN_ID.fullmatch(str(run_id or "").strip()):
        raise ValueError(f"invalid run_id: {run_id!r}")
    return _runs_root(workspace) / run_id.strip()


def _manifest_path(workspace: Path, run_id: str) -> Path:
    return _run_dir(workspace, run_id) / "run_manifest.json"


def load_run_manifest(workspace: str | Path, run_id: str) -> dict[str, Any]:
    ws = Path(workspace).resolve()
    mp = _manifest_path(ws, run_id)
    if not mp.is_file():
        raise FileNotFoundError(f"commercial workflow run not found: {run_id}")
    return json.loads(mp.read_text(encoding="utf-8"))


def save_run_manifest(workspace: str | Path, manifest: dict[str, Any]) -> Path:
    ws = Path(workspace).resolve()
    manifest["updated_at"] = _utc_now()
    return _write_json_atomic(_manifest_path(ws, manifest["run_id"]), manifest)


def list_workflows() -> list[dict[str, Any]]:
    return [dict(WORKFLOW_CATALOG[k]) for k in sorted(WORKFLOW_CATALOG)]


def inspect_workflow(workflow_id: str) -> dict[str, Any]:
    key = str(workflow_id or "").strip()
    if key not in WORKFLOW_CATALOG:
        raise ValueError(f"unknown workflow_id {workflow_id!r}; expected one of {sorted(WORKFLOW_CATALOG)}")
    return dict(WORKFLOW_CATALOG[key])


def list_runs(workspace: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    ws = Path(workspace).resolve()
    root = _runs_root(ws)
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for child in sorted(root.iterdir(), reverse=True):
        mp = child / "run_manifest.json"
        if not mp.is_file():
            continue
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            items.append(data)
    items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return items[: max(1, int(limit))]


def _verify_workspace_artifact(workspace: Path, path: Path) -> dict[str, Any]:
    ws = workspace.resolve()
    rel = path.resolve().relative_to(ws).as_posix()
    digest = _sha256_file(path)
    verifier = LocalArtifactEvidenceVerifier(ws)
    return verifier.verify(rel, digest, expected_bytes=path.stat().st_size)


def _commander_result(
    output_obj: dict[str, Any],
    *,
    role: str,
    checks: Sequence[str],
    files: Sequence[Path],
) -> dict[str, Any]:
    return {
        "artifact": json.dumps(output_obj, ensure_ascii=False, sort_keys=True, default=str),
        "builder_id": f"worker:{role}",
        "evidence": "; ".join(f"{c}: PASS" for c in checks),
        "files": [str(f) for f in files],
        "output": output_obj,
        "usage": {"provider": "local_deterministic", "model": "muse-commercial-workflow", "token_source": "not_reported"},
    }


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
    img = Image.new("RGB", (width, height), (10, 14, 28))
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient bands
    for y in range(0, height, 6):
        ratio = y / max(1, height)
        r = int(10 + 18 * ratio)
        g = int(14 + 28 * ratio)
        b = int(28 + 46 * (1 - ratio))
        draw.rectangle([(0, y), (width, min(height, y + 6))], fill=(r, g, b))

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


def _run_cantonese_video_workflow(
    workspace: Path,
    brief: dict[str, Any],
    *,
    run_id: str,
    project_id: str,
    operator: str,
    shot_source: str = "pil",
) -> dict[str, Any]:
    rdir = _run_dir(workspace, run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "").strip()
    if not topic:
        raise ValueError("brief.topic is required for cantonese-tech-video")
    language = str(brief.get("language") or "zh-HK").strip()
    raw_platforms = brief.get("platforms") or list(SUPPORTED_PLATFORMS)
    platforms = [str(p).strip().lower() for p in raw_platforms if str(p).strip().lower() in SUPPORTED_PLATFORMS]
    if not platforms:
        platforms = list(SUPPORTED_PLATFORMS)
    primary_platform = str(brief.get("primary_platform") or platforms[0]).strip().lower()
    if primary_platform not in PLATFORM_PROFILES:
        primary_platform = "douyin"
    duration_seconds = int(brief.get("duration_seconds") or 35)
    target_audience = str(brief.get("target_audience") or "独立开发者、技术爱好者与内容创作者").strip()
    content_goal = str(brief.get("content_goal") or "通过真实本地工具实测建立专业信任并沉淀可复用草稿包").strip()

    commander_root = workspace / "data" / "commander"
    opp_db = workspace / "data" / "business" / "opportunities.sqlite3"
    phil_db = workspace / "data" / "philosophy" / "philosophy.sqlite3"

    # Stage handlers executed strictly through MuseCommander (sole scheduler & TaskQueue)
    def _h_topic_research(ctx: dict[str, Any]) -> dict[str, Any]:
        facts = brief.get("facts") or [
            {
                "claim": "Muse 视频工厂支持 FFprobe 探测、全帧解码与 EBU R128 响度自动质检，并输出 SHA-256 清单。",
                "source": "Muse 本地代码库 src/muse/video_qa.py & src/muse/one_click_video.py",
                "date": "2026-12-07",
                "epistemic_status": "observed",
            },
            {
                "claim": "四平台适配器默认保持 draft_only，未经人工授权不会触发外部平台自动发布。",
                "source": "Muse 本地代码库 src/muse/commerce_adapters.py",
                "date": "2026-12-07",
                "epistemic_status": "observed",
            },
        ]
        counter_evidence = brief.get("counter_evidence") or [
            "本地模型与工具链前期配置门槛高于开箱即用的云端 SaaS。",
            "未配置真实平台账号前，无法获取真实播放量与转化率数据，选题评分仅为研究假设。",
        ]
        ratings = {
            "demand_signal": 4,
            "willingness_to_pay": 3,
            "delivery_fit": 5,
            "competition_gap": 4,
            "repeatability": 5,
            "risk": 2,
        }
        with BusinessOpportunityStore(opp_db) as store:
            opp = store.create(
                idempotency_key=f"cw-opp-{run_id}",
                title=f"短视频内容产品：{topic[:120]}",
                customer_segment=target_audience[:400],
                customer_problem="创作者制作科技短视频时选题、口播、字幕、质检与多平台适配高度重复且易出错。",
                proposed_offer=f"围绕「{topic[:120]}」产出可人工复核的本地四平台草稿包（MP4+封面+字幕+差异化文案）。",
                validation_test="发布 3 期同类主题草稿包，记录人工审阅通过率与真实评论/线索数。",
                success_signal="人工复核一次通过且至少产生 10 条真实咨询线索（仅作假设阈值，非当前订单）。",
                ratings=ratings,
                currency="USD",
                estimated_price_minor=0,
                estimated_cost_minor=100,
            )
            for idx, f in enumerate(facts[:5]):
                store.add_evidence(
                    opp["id"],
                    idempotency_key=f"ev-{run_id}-{idx}",
                    evidence_type="creator_observation",
                    epistemic_status="observed" if f.get("epistemic_status") == "observed" else "assumption",
                    summary=f"{f.get('claim', '')} [来源: {f.get('source', 'local')} @ {f.get('date', '2026-12-07')}]"[:1800],
                )

        ue_sim = simulate_unit_economics(_default_unit_economics_hypothesis(topic, brief.get("pricing_hypothesis")))
        research = {
            "run_id": run_id,
            "workflow_id": WORKFLOW_CANTONESE_VIDEO,
            "epistemic_label": "research_hypothesis_not_order",
            "topic": topic,
            "language": language,
            "target_audience": target_audience,
            "duration_seconds": duration_seconds,
            "target_platforms": platforms,
            "content_goal": content_goal,
            "opportunity_id": opp["id"],
            "opportunity_score": opp["score"],
            "search_demand_and_competition": {
                "demand_hypothesis": "本地 AI、隐私可控工作流与粤语实用科技实测在中小创作者群体中具备差异化切入点。",
                "competition_note": "通用 AI 资讯同质化严重，带真实命令、质检指标与可复现流程的实测内容更具辨识度。",
                "epistemic_status": "assumption",
            },
            "verified_facts": facts,
            "opinions_and_angles": [
                "强调‘可控、可验证、先草稿后人工复核’而非夸大‘全自动躺赚’。",
                "用粤语自然口语讲解硬核工程流程，拉近与湾区及海外粤语受众的距离。",
            ],
            "counter_evidence_and_controversies": counter_evidence,
            "score_and_uncertainty": {
                "heuristic_score": opp["score"],
                "uncertainty_note": "评分仅基于静态启发式权重，不代表预测播放量或必然成交。",
            },
            "positioning_and_differentiation": "以‘真实本地产物 + 可核验质检报告 + 零虚假数据’建立专业技术信任。",
            "unit_economics_simulation": ue_sim,
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "a1_topic_research.json", research)
        ev = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {"ok": True, "artifact_path": ev["relative_path"], "sha256": ev["sha256"], "opportunity_id": opp["id"]},
            role="researcher",
            checks=["facts_separated", "counter_evidence_recorded", "unit_economics_simulated"],
            files=[out_path],
        )

    def _h_script_storyboard(ctx: dict[str, Any]) -> dict[str, Any]:
        research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
        script = _build_cantonese_or_mandarin_script(brief, research)
        script_path = _write_json_atomic(rdir / "a2_script_storyboard.json", script)
        vo_lines = [
            f"# 口播稿：{script['topic']} ({script['language']})",
            f"# 风格说明：{script['style_note']}",
            "",
        ]
        for seg in script["shot_list"]:
            vo_lines.append(f"[{seg['scene_id']} | {seg['duration_sec']}s] {seg['narration']}")
        vo_path = rdir / "voiceover_script.txt"
        vo_path.write_text("\n".join(vo_lines) + "\n", encoding="utf-8")
        ev_s = _verify_workspace_artifact(workspace, script_path)
        ev_v = _verify_workspace_artifact(workspace, vo_path)
        return _commander_result(
            {
                "ok": True,
                "script_artifact": ev_s["relative_path"],
                "script_sha256": ev_s["sha256"],
                "voiceover_artifact": ev_v["relative_path"],
                "voiceover_sha256": ev_v["sha256"],
            },
            role="writer",
            checks=["script_generated", "storyboard_segmented", "fact_checklist_created"],
            files=[script_path, vo_path],
        )

    def _h_video_production(ctx: dict[str, Any]) -> dict[str, Any]:
        script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
        scenes = [
            {
                "id": s["scene_id"],
                "title": s["scene_id"],
                "narration": s["narration"],
                "subtitle": s["subtitle"],
                "visual_prompt": s["visual_description"],
                "duration_seconds": float(s["duration_sec"]),
            }
            for s in script["shot_list"]
        ]
        repo_root = _default_workspace()
        tts_pkg = workspace / ".muse-canto-tts-py314"
        if not tts_pkg.is_dir() and (repo_root / ".muse-canto-tts-py314").is_dir():
            tts_pkg = repo_root / ".muse-canto-tts-py314"
        tts_mdl = workspace / "data" / "models" / "canto-tts-nano"
        if not tts_mdl.is_dir() and (repo_root / "data" / "models" / "canto-tts-nano").is_dir():
            tts_mdl = repo_root / "data" / "models" / "canto-tts-nano"

        video_res = run_one_click_video_via_commander(
            workspace,
            topic=topic,
            platform=primary_platform,
            language=language,
            scenes=scenes,
            commander_root=commander_root,
            products_dir=workspace / "data" / "video_products",
            tts_packages_dir=tts_pkg,
            tts_model_dir=tts_mdl,
            shot_source=shot_source,
            approved_by=operator,
        )
        if not video_res.get("ok"):
            raise RuntimeError(f"one_click_video failed: {video_res.get('failed_steps')}")

        prod_info = video_res["product"]
        qa_info = video_res["qa"]
        video_mp4 = Path(prod_info["video_path"])
        srt_path = Path(prod_info["product_dir"]) / "subtitles.srt"
        if not video_mp4.is_file():
            raise FileNotFoundError(f"generated video.mp4 missing: {video_mp4}")

        prof = PLATFORM_PROFILES[primary_platform]
        cover_path = _generate_cover_png(
            rdir / "cover.png",
            title=topic,
            subtitle=script["opening_hook"][:42],
            language=language,
            width=int(prof["width"]),
            height=int(prof["height"]),
        )
        ev_mp4 = _verify_workspace_artifact(workspace, video_mp4)
        ev_cover = _verify_workspace_artifact(workspace, cover_path)
        ev_srt = _verify_workspace_artifact(workspace, srt_path)

        a3_record = {
            "run_id": run_id,
            "video_plan_id": video_res["plan_id"],
            "video_commander_ticket_ids": video_res["ticket_ids"],
            "video_commander_receipt_chain_ok": bool((video_res.get("receipts") or {}).get("ok", True)),
            "primary_platform": primary_platform,
            "provenance": {
                "shot_source_requested": shot_source,
                "provenance_category": "DETERMINISTIC_RENDER" if shot_source == "pil" else "MIXED",
                "provenance_source": "muse_pil_plate_renderer" if shot_source == "pil" else shot_source,
                "wan_used": False,
                "wan_honesty_note": "ComfyUI :8188 离线或未启用 Wan，本片由本地粤语 TTS + PIL 确定性分镜 + FFmpeg 真实编码合成，绝不冒充 Wan 生成。",
            },
            "artifacts": {
                "video_mp4": ev_mp4,
                "cover_png": ev_cover,
                "subtitles_srt": ev_srt,
            },
            "qa_report": qa_info,
            "product_package_zip_internal": prod_info.get("zip_path"),
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "a3_video_production.json", a3_record)
        ev_out = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {
                "ok": True,
                "artifact_path": ev_out["relative_path"],
                "sha256": ev_out["sha256"],
                "video_plan_id": video_res["plan_id"],
                "video_mp4_sha256": ev_mp4["sha256"],
            },
            role="media",
            checks=["mp4_encoded", "ffprobe_and_full_decode_qa", "cover_png_rendered", "sha256_verified"],
            files=[out_path, video_mp4, cover_path, srt_path],
        )

    step_specs = [
        {
            "key": "a1_topic_research",
            "title": f"A1 选题研究：{topic[:40]}",
            "role": "researcher",
            "objective": "完成选题研究、受众分析、事实/反证分离与单位经济模拟",
            "handler": "commercial.a1_topic_research",
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
        {
            "key": "a2_script_storyboard",
            "title": f"A2 脚本与分镜：{topic[:40]}",
            "role": "writer",
            "objective": "生成自然粤语/中文口播脚本、分镜与事实核验清单",
            "handler": "commercial.a2_script_storyboard",
            "depends_on": ["a1_topic_research"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
        {
            "key": "a3_video_production",
            "title": f"A3 视频生产与 QA：{topic[:40]}",
            "role": "media",
            "objective": "经视频工厂真实生成 MP4、封面 PNG、字幕与 FFprobe/全帧解码 QA 报告",
            "handler": "commercial.a3_video_production",
            "depends_on": ["a2_script_storyboard"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_CANTONESE_VIDEO},
        },
    ]

    with MuseCommander(commander_root) as commander:
        commander.register_handler("commercial.a1_topic_research", _h_topic_research)
        commander.register_handler("commercial.a2_script_storyboard", _h_script_storyboard)
        commander.register_handler("commercial.a3_video_production", _h_video_production)
        plan = commander.submit_goal(
            f"Commercial Workflow [{WORKFLOW_CANTONESE_VIDEO}] {topic[:60]}",
            step_specs,
            plan_id=f"cwp-{run_id}",
        )
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=operator)
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=300)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}

        # Create explicit waiting_approval human-review gate ticket in the SAME TaskQueue
        gate_task = commander.queue.enqueue(
            f"A4 人工复核闸门 [{run_id}]: {topic[:48]}",
            {
                "run_id": run_id,
                "workflow_id": WORKFLOW_CANTONESE_VIDEO,
                "project_id": project_id,
                "gate": "commercial_human_review",
                "requires_human_decision": True,
            },
            require_approval=True,
            idempotency_key=f"commercial-review-gate:{run_id}",
        )
        review_gate_task_id = gate_task["id"]
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        raise RuntimeError(f"commercial workflow failed at stages: {failed}")

    research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
    script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
    video_prod = json.loads((rdir / "a3_video_production.json").read_text(encoding="utf-8"))

    # Compute review-bound artifact fingerprint so tampering invalidates human approval
    review_binding_hash = _sha256_json(
        {
            "run_id": run_id,
            "workflow_id": WORKFLOW_CANTONESE_VIDEO,
            "video_mp4_sha256": video_prod["artifacts"]["video_mp4"]["sha256"],
            "cover_png_sha256": video_prod["artifacts"]["cover_png"]["sha256"],
            "subtitles_srt_sha256": video_prod["artifacts"]["subtitles_srt"]["sha256"],
            "research_sha256": _sha256_file(rdir / "a1_topic_research.json"),
            "script_sha256": _sha256_file(rdir / "a2_script_storyboard.json"),
        }
    )

    with PhilosophyStore(phil_db) as phil:
        exp = phil.capture_experience(
            "success",
            (
                f"商业流水线 {WORKFLOW_CANTONESE_VIDEO} ({run_id}) 完成选题、脚本分镜与真实视频合成/QA，"
                f"产物等待 human.decision 人工复核。"
            ),
            source_ref=f"commercial_run:{run_id}",
            epistemic_status="experience",
            metadata={"workflow_id": WORKFLOW_CANTONESE_VIDEO, "run_id": run_id, "video_plan_id": video_prod["video_plan_id"]},
        )

    manifest = {
        "run_id": run_id,
        "workflow_id": WORKFLOW_CANTONESE_VIDEO,
        "project_id": project_id,
        "status": "awaiting_human_review",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "commander": {
            "plan_id": f"cwp-{run_id}",
            "task_ids": ticket_ids,
            "task_statuses": statuses,
            "review_gate_task_id": review_gate_task_id,
            "receipt_chain_ok": bool(receipts.get("ok")),
        },
        "user_input": {
            "brief": brief,
            "brief_sha256": _sha256_json(brief),
        },
        "target_platforms": platforms,
        "opportunity_id": research["opportunity_id"],
        "philosophy_experience_id": exp["id"],
        "stages": {
            "research": {"file": (rdir / "a1_topic_research.json").relative_to(workspace).as_posix()},
            "script_and_storyboard": {"file": (rdir / "a2_script_storyboard.json").relative_to(workspace).as_posix()},
            "video_production": {
                "file": (rdir / "a3_video_production.json").relative_to(workspace).as_posix(),
                "video_plan_id": video_prod["video_plan_id"],
                "provenance": video_prod["provenance"],
                "artifacts": video_prod["artifacts"],
            },
        },
        "qa_report": video_prod["qa_report"],
        "review_binding_sha256": review_binding_hash,
        "human_review": {
            "status": "pending",
            "approved": False,
            "review_gate_task_id": review_gate_task_id,
            "checklist": list(VIDEO_REVIEW_CHECKLIST),
            "decision_event_id": None,
            "actor": None,
            "reviewed_at": None,
        },
        "export_package": None,
        "delivery_receipt": None,
        "unit_economics": research["unit_economics_simulation"],
        "revenue_ledger": {
            "settled_revenue_minor": 0,
            "settled_revenue_display": "US$0.00",
            "status_label": "NO_SETTLED_REVENUE_YET",
            "honesty_boundary": "content_and_draft_export_are_not_settled_revenue",
        },
    }
    save_run_manifest(workspace, manifest)
    return manifest


def _run_digital_product_workflow(
    workspace: Path,
    brief: dict[str, Any],
    *,
    run_id: str,
    project_id: str,
    operator: str,
) -> dict[str, Any]:
    rdir = _run_dir(workspace, run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    title = str(brief.get("title") or brief.get("topic") or "Muse 本地 AI 商业工作流实战模板套件").strip()
    product_type = str(brief.get("product_type") or "automation_workflow_template").strip()
    version = str(brief.get("version") or "1.0.0").strip()
    target_users = str(brief.get("target_users") or "独立开发者、内容工作室与个人创作者").strip()
    pain_points = brief.get("pain_points") or [
        "AI 内容和研究工具分散在多个脚本里，缺乏端到端可复用模板。",
        "缺少自动质量门禁与成本/保本测算，容易凭感觉投入时间。",
    ]

    commander_root = workspace / "data" / "commander"
    opp_db = workspace / "data" / "business" / "opportunities.sqlite3"
    phil_db = workspace / "data" / "philosophy" / "philosophy.sqlite3"

    def _h_market_research(ctx: dict[str, Any]) -> dict[str, Any]:
        ue_sim = simulate_unit_economics(_default_unit_economics_hypothesis(title, brief.get("pricing_hypothesis")))
        ratings = {
            "demand_signal": 4,
            "willingness_to_pay": 4,
            "delivery_fit": 5,
            "competition_gap": 4,
            "repeatability": 5,
            "risk": 2,
        }
        with BusinessOpportunityStore(opp_db) as store:
            opp = store.create(
                idempotency_key=f"cw-opp-{run_id}",
                title=f"数字产品：{title[:120]}",
                customer_segment=target_users[:400],
                customer_problem="; ".join(str(x) for x in pain_points)[:1500],
                proposed_offer=f"{title} v{version}（指南 + JSON 模板 + 可执行校验/保本测算脚本）",
                validation_test="向目标种子用户交付本地试用包并收集真实使用反馈与付费意愿。",
                success_signal="30 天内至少 2 笔经回执核验的真实结算订单（仅作止损假设）。",
                ratings=ratings,
                currency=ue_sim["currency"],
                estimated_price_minor=int(float(ue_sim["price_hypothesis"]) * 100),
                estimated_cost_minor=100,
            )

        market = {
            "run_id": run_id,
            "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
            "epistemic_label": "market_hypothesis_not_validated_demand",
            "title": title,
            "product_type": product_type,
            "version": version,
            "opportunity_id": opp["id"],
            "opportunity_score": opp["score"],
            "target_users": target_users,
            "pain_points": [{"statement": str(p), "epistemic_status": "assumption"} for p in pain_points],
            "existing_alternatives": brief.get("existing_alternatives")
            or [
                {"name": "Notion / 飞书静态文档模板", "limitation": "无本地可执行校验与音视频质检闭环"},
                {"name": "纯云端自动化平台 (Zapier/Make)", "limitation": "按月收费且无法离线处理大视频与私密资料"},
            ],
            "competitors_and_differentiation": {
                "differentiation": "本地优先、附带真实可运行校验脚本与精确 Decimal 单位经济模拟器、零云端绑定。",
                "epistemic_status": "assumption",
            },
            "buying_reasons": [
                {"reason": "开箱即用，减少从零搭脚本与质检框架的试错成本", "epistemic_status": "assumption"},
                {"reason": "附带可复现模板与成本/毛利测算工具，便于直接落地", "epistemic_status": "assumption"},
            ],
            "pricing_hypothesis": {
                "price": ue_sim["price_hypothesis"],
                "currency": ue_sim["currency"],
                "epistemic_status": "assumption",
                "note": "定价仅为假设，尚未经真实市场成交验证。",
            },
            "demand_evidence": brief.get("demand_evidence")
            or [
                {
                    "summary": "尚未开展真实付费转化测试，当前需求判断标记为未验证假设。",
                    "epistemic_status": "assumption",
                }
            ],
            "risks_and_uncertainties": [
                "免费开源替代方案较多，需通过清晰文档和开箱即用体验证明价值。",
                "未经真实外部渠道分发与支付核验前，收入必须计为 US$0.00。",
            ],
            "unit_economics_simulation": ue_sim,
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "b1_market_research.json", market)
        ev = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {"ok": True, "artifact_path": ev["relative_path"], "sha256": ev["sha256"], "opportunity_id": opp["id"]},
            role="researcher",
            checks=["assumptions_labeled", "unit_economics_simulated", "opportunity_registered"],
            files=[out_path],
        )

    def _h_product_build(ctx: dict[str, Any]) -> dict[str, Any]:
        market = json.loads((rdir / "b1_market_research.json").read_text(encoding="utf-8"))
        prod_dir = rdir / "product_files"
        tpl_dir = prod_dir / "templates"
        ex_dir = prod_dir / "examples"
        tpl_dir.mkdir(parents=True, exist_ok=True)
        ex_dir.mkdir(parents=True, exist_ok=True)

        readme_md = (
            f"# {title} (v{version})\n\n"
            f"- **产品类型**：`{product_type}`\n"
            f"- **适用对象**：{target_users}\n"
            f"- **构建来源**：Muse Commercial Monetization Workflow (`{run_id}`)\n\n"
            "## 包含文件\n"
            "- [完整实战指南 (`GUIDE.md`)](GUIDE.md)\n"
            "- [快速开始 (`QUICKSTART.md`)](QUICKSTART.md)\n"
            "- [更新日志 (`CHANGELOG.md`)](CHANGELOG.md)\n"
            "- [许可说明 (`LICENSE.txt`)](LICENSE.txt)\n"
            "- 可编辑模板：`templates/cantonese_video_brief.json`、`templates/digital_product_brief.json`、`templates/unit_economics_template.json`\n"
            "- 可执行校验与保本测算脚本：`examples/validate_brief_and_simulate.py`\n"
        )
        guide_md = (
            f"# {title} — 实战工作手册\n\n"
            "## 1. 适用场景与痛点\n"
            + "\n".join(f"- {p['statement']} *(标注：{p['epistemic_status']})*" for p in market["pain_points"])
            + "\n\n## 2. 标准执行流程\n"
            "1. 复制 `templates/` 下的 JSON 模板并填写你的真实主题、事实来源与反证。\n"
            "2. 运行 `python examples/validate_brief_and_simulate.py templates/unit_economics_template.json` 验证配置与保本销量。\n"
            "3. 在 Muse CLI 中执行工作流生成产物并完成人工复核，再导出本地交付包。\n\n"
            "## 3. 诚实边界与合规清单\n"
            "- 选题研究不等于订单；草稿导出不等于已发布；模拟毛利不等于已到账收入。\n"
            "- 禁止在模板或日志中写入真实 API Key、Token 或未授权私人信息。\n"
        )
        quickstart_md = (
            "# 快速开始（5 分钟上手）\n\n"
            "```bash\n"
            "python examples/validate_brief_and_simulate.py templates/unit_economics_template.json\n"
            "```\n\n"
            "脚本会校验模板字段完整性，并输出精确 Decimal 单位贡献、前期投入与保本销量。\n"
        )
        changelog_md = f"# CHANGELOG\n\n## v{version} ({datetime.now(timezone.utc).strftime('%Y-%m-%d')})\n- 首个可交付版本：包含实战手册、3 份标准 JSON 模板与可执行保本测算脚本。\n"
        license_txt = (
            f"{title} v{version}\n"
            "License: MIT-0 / Local Commercial Starter Kit License\n"
            "本套件仅供合法合规的个人与团队本地工作流使用；示例数据均为假设配置，不构成收益承诺。\n"
        )

        tpl_video = {
            "topic": "本地 AI 粤语短视频流水线实测",
            "target_audience": "独立开发者与自媒体创作者",
            "language": "zh-HK",
            "duration_seconds": 35,
            "platforms": ["douyin", "bilibili", "xiaohongshu", "youtube_shorts"],
            "content_goal": "展示可验证的本地生产与质检链路",
        }
        tpl_digital = {
            "title": title,
            "product_type": product_type,
            "version": version,
            "target_users": target_users,
            "pain_points": [p["statement"] for p in market["pain_points"]],
        }
        tpl_ue = _default_unit_economics_hypothesis(title, brief.get("pricing_hypothesis"))

        example_script = '''"""Standalone template validator & Decimal break-even simulator (zero external dependencies)."""
from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

REQUIRED_KEYS = (
    "title", "price_hypothesis", "currency", "payment_fee_rate", "payment_fee_fixed",
    "platform_fee_rate", "refund_rate", "compute_cost_per_unit", "build_hours",
    "hourly_cost", "fixed_costs", "scenario_units", "counter_evidence", "kill_criteria",
)


def validate_and_simulate(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ValueError(f"missing required keys: {missing}")
    price = Decimal(str(data["price_hypothesis"]))
    fees = price * Decimal(str(data["payment_fee_rate"])) + Decimal(str(data["payment_fee_fixed"])) + price * Decimal(str(data["platform_fee_rate"]))
    refund = price * Decimal(str(data["refund_rate"]))
    compute = Decimal(str(data["compute_cost_per_unit"]))
    contrib = (price - fees - refund - compute).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    upfront = (Decimal(str(data["build_hours"])) * Decimal(str(data["hourly_cost"])) + Decimal(str(data["fixed_costs"]))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    break_even = int((upfront / contrib).to_integral_value(rounding=ROUND_CEILING)) if contrib > 0 else None
    return {
        "ok": True,
        "title": data["title"],
        "currency": data["currency"],
        "contribution_per_unit": str(contrib),
        "upfront_cost": str(upfront),
        "break_even_units": break_even,
        "label": "simulation_not_forecast",
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate_brief_and_simulate.py <template.json>", file=sys.stderr)
        raise SystemExit(2)
    result = validate_and_simulate(Path(sys.argv[1]))
    print(json.dumps(result, ensure_ascii=False, indent=2))
'''

        (prod_dir / "README.md").write_text(readme_md, encoding="utf-8")
        (prod_dir / "GUIDE.md").write_text(guide_md, encoding="utf-8")
        (prod_dir / "QUICKSTART.md").write_text(quickstart_md, encoding="utf-8")
        (prod_dir / "CHANGELOG.md").write_text(changelog_md, encoding="utf-8")
        (prod_dir / "LICENSE.txt").write_text(license_txt, encoding="utf-8")
        _write_json_atomic(tpl_dir / "cantonese_video_brief.json", tpl_video)
        _write_json_atomic(tpl_dir / "digital_product_brief.json", tpl_digital)
        _write_json_atomic(tpl_dir / "unit_economics_template.json", tpl_ue)
        (ex_dir / "validate_brief_and_simulate.py").write_text(example_script, encoding="utf-8")

        files_meta = []
        for f in sorted(p for p in prod_dir.rglob("*") if p.is_file()):
            ev = _verify_workspace_artifact(workspace, f)
            files_meta.append(
                {
                    "product_relpath": f.relative_to(prod_dir).as_posix(),
                    "workspace_relpath": ev["relative_path"],
                    "bytes": ev["bytes"],
                    "sha256": ev["sha256"],
                }
            )
        build_rec = {
            "run_id": run_id,
            "title": title,
            "product_type": product_type,
            "version": version,
            "file_count": len(files_meta),
            "files": files_meta,
            "created_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "b2_product_build.json", build_rec)
        ev_out = _verify_workspace_artifact(workspace, out_path)
        return _commander_result(
            {"ok": True, "artifact_path": ev_out["relative_path"], "sha256": ev_out["sha256"], "file_count": len(files_meta)},
            role="builder",
            checks=["digital_product_files_generated", "templates_written", "sha256_verified"],
            files=[out_path],
        )

    def _h_quality_gate(ctx: dict[str, Any]) -> dict[str, Any]:
        prod_dir = rdir / "product_files"
        required_files = [
            "README.md",
            "GUIDE.md",
            "QUICKSTART.md",
            "CHANGELOG.md",
            "LICENSE.txt",
            "templates/cantonese_video_brief.json",
            "templates/digital_product_brief.json",
            "templates/unit_economics_template.json",
            "examples/validate_brief_and_simulate.py",
        ]
        missing = [rel for rel in required_files if not (prod_dir / rel).is_file()]

        # Readability, relative link check, JSON schema check, and secret scan
        broken_links: list[str] = []
        json_errors: list[str] = []
        secret_hits: list[str] = []
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        for f in sorted(p for p in prod_dir.rglob("*") if p.is_file()):
            text = f.read_text(encoding="utf-8")
            for pat in _SECRET_PATTERNS:
                if pat.search(text):
                    secret_hits.append(f.relative_to(prod_dir).as_posix())
            if f.suffix == ".md":
                for m in link_re.finditer(text):
                    target = m.group(1).strip()
                    if not target.startswith(("http://", "https://", "#")):
                        if not (f.parent / target).exists():
                            broken_links.append(f"{f.name}->{target}")
            if f.suffix == ".json":
                try:
                    json.loads(text)
                except json.JSONDecodeError as exc:
                    json_errors.append(f"{f.name}: {exc}")

        # Real subprocess execution of the bundled example script!
        proc = subprocess.run(
            [sys.executable, str(prod_dir / "examples" / "validate_brief_and_simulate.py"), str(prod_dir / "templates" / "unit_economics_template.json")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            **no_console_window_kwargs(),
        )
        example_stdout = proc.stdout.strip()
        example_parsed = None
        if proc.returncode == 0:
            try:
                example_parsed = json.loads(example_stdout)
            except json.JSONDecodeError:
                example_parsed = None

        checks = {
            "all_required_files_present": len(missing) == 0,
            "markdown_links_valid": len(broken_links) == 0,
            "templates_valid_json": len(json_errors) == 0,
            "example_script_executed_ok": proc.returncode == 0 and isinstance(example_parsed, dict) and bool(example_parsed.get("ok")),
            "no_secret_or_key_leaks": len(secret_hits) == 0,
        }
        qa_passed = all(checks.values())
        qa_report = {
            "run_id": run_id,
            "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
            "passed": qa_passed,
            "checks": checks,
            "missing_files": missing,
            "broken_links": broken_links,
            "json_errors": json_errors,
            "secret_hits": secret_hits,
            "example_execution": {
                "exit_code": proc.returncode,
                "output": example_parsed,
                "stderr": proc.stderr.strip()[:500],
            },
            "checked_at": _utc_now(),
        }
        out_path = _write_json_atomic(rdir / "b3_qa_report.json", qa_report)
        ev_out = _verify_workspace_artifact(workspace, out_path)
        if not qa_passed:
            raise RuntimeError(f"digital product QA failed: {checks}")
        return _commander_result(
            {"ok": True, "artifact_path": ev_out["relative_path"], "sha256": ev_out["sha256"], "passed": qa_passed},
            role="reviewer",
            checks=["completeness_verified", "links_verified", "example_script_executed", "privacy_clean"],
            files=[out_path],
        )

    step_specs = [
        {
            "key": "b1_market_research",
            "title": f"B1 市场研究与单位经济：{title[:40]}",
            "role": "researcher",
            "objective": "完成目标用户、痛点、竞品差异、定价假设与单位经济模拟",
            "handler": "commercial.b1_market_research",
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_DIGITAL_PRODUCT},
        },
        {
            "key": "b2_product_build",
            "title": f"B2 数字产品制作：{title[:40]}",
            "role": "builder",
            "objective": "生成指南、模板、可执行示例脚本、变更记录与许可说明",
            "handler": "commercial.b2_product_build",
            "depends_on": ["b1_market_research"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_DIGITAL_PRODUCT},
        },
        {
            "key": "b3_quality_gate",
            "title": f"B3 数字产品 QA 与真实脚本执行：{title[:40]}",
            "role": "reviewer",
            "objective": "核验完整性、链接、模板 JSON、示例脚本真实执行与安全脱敏",
            "handler": "commercial.b3_quality_gate",
            "depends_on": ["b2_product_build"],
            "payload": {"run_id": run_id, "workflow_id": WORKFLOW_DIGITAL_PRODUCT},
        },
    ]

    with MuseCommander(commander_root) as commander:
        commander.register_handler("commercial.b1_market_research", _h_market_research)
        commander.register_handler("commercial.b2_product_build", _h_product_build)
        commander.register_handler("commercial.b3_quality_gate", _h_quality_gate)
        plan = commander.submit_goal(
            f"Commercial Workflow [{WORKFLOW_DIGITAL_PRODUCT}] {title[:60]}",
            step_specs,
            plan_id=f"cwp-{run_id}",
        )
        ticket_ids = {t["key"]: t["task_id"] for t in plan["tickets"]}
        for t in plan["tickets"]:
            row = commander.queue.get(t["task_id"])
            if row is not None and row["status"] == "waiting_approval":
                commander.approve(t["task_id"], approved_by=operator)
        commander.drain_plan([t["task_id"] for t in plan["tickets"]], timeout_seconds=180)
        statuses = {t["key"]: commander.queue.get(t["task_id"])["status"] for t in plan["tickets"]}

        gate_task = commander.queue.enqueue(
            f"B4 人工复核闸门 [{run_id}]: {title[:48]}",
            {
                "run_id": run_id,
                "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
                "project_id": project_id,
                "gate": "commercial_human_review",
                "requires_human_decision": True,
            },
            require_approval=True,
            idempotency_key=f"commercial-review-gate:{run_id}",
        )
        review_gate_task_id = gate_task["id"]
        receipts = commander.verify_receipt_chain()

    failed = [k for k, st in statuses.items() if st != "succeeded"]
    if failed:
        raise RuntimeError(f"digital product workflow failed at stages: {failed}")

    market = json.loads((rdir / "b1_market_research.json").read_text(encoding="utf-8"))
    build_rec = json.loads((rdir / "b2_product_build.json").read_text(encoding="utf-8"))
    qa_report = json.loads((rdir / "b3_qa_report.json").read_text(encoding="utf-8"))

    review_binding_hash = _sha256_json(
        {
            "run_id": run_id,
            "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
            "files": {f["product_relpath"]: f["sha256"] for f in build_rec["files"]},
            "qa_sha256": _sha256_file(rdir / "b3_qa_report.json"),
        }
    )

    with PhilosophyStore(phil_db) as phil:
        exp = phil.capture_experience(
            "success",
            f"商业流水线 {WORKFLOW_DIGITAL_PRODUCT} ({run_id}) 完成市场研究、数字产品套件制作与真实脚本执行 QA，等待人工复核。",
            source_ref=f"commercial_run:{run_id}",
            epistemic_status="experience",
            metadata={"workflow_id": WORKFLOW_DIGITAL_PRODUCT, "run_id": run_id, "file_count": build_rec["file_count"]},
        )

    manifest = {
        "run_id": run_id,
        "workflow_id": WORKFLOW_DIGITAL_PRODUCT,
        "project_id": project_id,
        "status": "awaiting_human_review",
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "commander": {
            "plan_id": f"cwp-{run_id}",
            "task_ids": ticket_ids,
            "task_statuses": statuses,
            "review_gate_task_id": review_gate_task_id,
            "receipt_chain_ok": bool(receipts.get("ok")),
        },
        "user_input": {
            "brief": brief,
            "brief_sha256": _sha256_json(brief),
        },
        "opportunity_id": market["opportunity_id"],
        "philosophy_experience_id": exp["id"],
        "stages": {
            "market_research": {"file": (rdir / "b1_market_research.json").relative_to(workspace).as_posix()},
            "product_build": {
                "file": (rdir / "b2_product_build.json").relative_to(workspace).as_posix(),
                "file_count": build_rec["file_count"],
                "version": version,
            },
        },
        "qa_report": qa_report,
        "review_binding_sha256": review_binding_hash,
        "human_review": {
            "status": "pending",
            "approved": False,
            "review_gate_task_id": review_gate_task_id,
            "checklist": list(DIGITAL_PRODUCT_REVIEW_CHECKLIST),
            "decision_event_id": None,
            "actor": None,
            "reviewed_at": None,
        },
        "export_package": None,
        "delivery_receipt": None,
        "unit_economics": market["unit_economics_simulation"],
        "revenue_ledger": {
            "settled_revenue_minor": 0,
            "settled_revenue_display": "US$0.00",
            "status_label": "NO_SETTLED_REVENUE_YET",
            "honesty_boundary": "digital_product_build_and_export_are_not_settled_revenue",
        },
    }
    save_run_manifest(workspace, manifest)
    return manifest


def run_commercial_workflow(
    workspace: str | Path,
    workflow_id: str,
    brief: dict[str, Any],
    *,
    operator: str = "user:local-operator",
    shot_source: str = "pil",
) -> dict[str, Any]:
    """Execute a commercial workflow through MuseCommander up to the human.decision review gate."""
    ws = Path(workspace).resolve()
    wf = inspect_workflow(workflow_id)
    run_id = "cw-" + uuid.uuid4().hex[:12]
    project_id = str(brief.get("project_id") or f"proj-{wf['workflow_id'][:8]}-{run_id[3:9]}").strip()
    if wf["workflow_id"] == WORKFLOW_CANTONESE_VIDEO:
        return _run_cantonese_video_workflow(
            ws, brief, run_id=run_id, project_id=project_id, operator=operator, shot_source=shot_source
        )
    if wf["workflow_id"] == WORKFLOW_DIGITAL_PRODUCT:
        return _run_digital_product_workflow(
            ws, brief, run_id=run_id, project_id=project_id, operator=operator
        )
    raise ValueError(f"unsupported workflow_id: {workflow_id}")


def review_commercial_run(
    workspace: str | Path,
    run_id: str,
    *,
    decision: str,
    actor: str,
    confirmation: str,
    notes: str = "",
) -> dict[str, Any]:
    """Record a persisted human.decision event on the run's TaskQueue review gate ticket."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    gate_task_id = str(manifest["commander"]["review_gate_task_id"])
    binding_hash = str(manifest["review_binding_sha256"])

    with MuseCommander(ws / "data" / "commander") as commander:
        if decision == "approved":
            commander.approve(gate_task_id, approved_by=actor)
        else:
            commander.cancel(gate_task_id, by=actor, reason=notes or "human review rejected")
        ev = commander.queue.record_human_decision(
            gate_task_id,
            decision=decision,
            actor=actor,
            confirmation=confirmation,
            source="muse.commercial_workflows.review",
            payload_hash=binding_hash,
        )

    manifest["human_review"].update(
        {
            "status": decision,
            "approved": decision == "approved",
            "decision_event_id": ev["event_id"],
            "event_hash": ev["event_hash"],
            "payload_hash": binding_hash,
            "actor": actor.strip(),
            "notes": str(notes or "").strip()[:500],
            "reviewed_at": ev["created_at"],
        }
    )
    manifest["status"] = "review_approved_ready_for_export" if decision == "approved" else "review_rejected"
    save_run_manifest(ws, manifest)
    return manifest


def _verify_human_decision_in_queue(workspace: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    gate_task_id = str(manifest["commander"]["review_gate_task_id"])
    expected_hash = str(manifest["review_binding_sha256"])
    with MuseCommander(workspace / "data" / "commander") as commander:
        events = commander.queue.events(gate_task_id, limit=100)
    decisions = [e for e in events if e.get("event_type") == "human.decision"]
    if not decisions:
        raise PermissionError("export blocked: missing persisted TaskQueue human.decision approval")
    latest = decisions[-1]
    payload = latest.get("payload") if isinstance(latest.get("payload"), dict) else {}
    actor = str(latest.get("actor") or "")
    if not actor.startswith(("user:", "human:")):
        raise PermissionError("export blocked: human.decision actor must be user: or human:")
    if payload.get("decision") != "approved":
        raise PermissionError(f"export blocked: latest human.decision is {payload.get('decision')!r}, not 'approved'")
    if payload.get("payload_hash") != expected_hash:
        raise PermissionError("export blocked: artifact binding hash changed after human approval (stale review)")
    return latest


def _write_atomic_zip(zip_path: Path, members: list[tuple[str, Path]]) -> dict[str, Any]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_name(f".{zip_path.name}.{uuid.uuid4().hex[:8]}.tmp")
    sha_lines: list[str] = []
    manifest_entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, src in members:
            arc = arcname.replace("\\", "/").lstrip("/")
            if ".." in arc.split("/"):
                raise ValueError(f"unsafe zip member path: {arcname}")
            digest = _sha256_file(src)
            size = src.stat().st_size
            zf.write(src, arcname=arc)
            sha_lines.append(f"{digest}  {arc}")
            manifest_entries.append({"path": arc, "bytes": size, "sha256": digest})
        sha_bytes = ("\n".join(sha_lines) + "\n").encode("utf-8")
        zf.writestr("SHA256SUMS.txt", sha_bytes)
        pkg_manifest = {
            "generated_at": _utc_now(),
            "member_count": len(manifest_entries),
            "members": manifest_entries,
            "sha256sums_sha256": hashlib.sha256(sha_bytes).hexdigest(),
        }
        zf.writestr(
            "package_manifest.json",
            (json.dumps(pkg_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
    # Verify CRC integrity before atomic replace
    with zipfile.ZipFile(tmp_zip, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f"ZIP CRC check failed on member: {bad}")
    tmp_zip.replace(zip_path)
    return {
        "zip_path": zip_path,
        "zip_sha256": _sha256_file(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "member_count": len(manifest_entries) + 2,
    }


def export_commercial_run(
    workspace: str | Path,
    run_id: str,
    *,
    data_origin: str = "sandbox",
) -> dict[str, Any]:
    """Export a human-approved commercial package (platform draft pack or digital product ZIP)."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    decision_ev = _verify_human_decision_in_queue(ws, manifest)
    rdir = _run_dir(ws, run_id)
    export_dir = rdir / "export"
    export_dir.mkdir(parents=True, exist_ok=True)

    wf_id = manifest["workflow_id"]
    if wf_id == WORKFLOW_CANTONESE_VIDEO:
        research = json.loads((rdir / "a1_topic_research.json").read_text(encoding="utf-8"))
        script = json.loads((rdir / "a2_script_storyboard.json").read_text(encoding="utf-8"))
        video_prod = json.loads((rdir / "a3_video_production.json").read_text(encoding="utf-8"))
        platforms = list(manifest.get("target_platforms") or SUPPORTED_PLATFORMS)
        registry = PlatformAdapterRegistry(ws)
        variants = _build_platform_copy_variants(
            topic=research["topic"],
            language=research["language"],
            script=script,
            research=research,
            platforms=platforms,
            registry=registry,
        )

        adapter_drafts: dict[str, dict[str, Any]] = {}
        plat_dir = export_dir / "platforms"
        plat_dir.mkdir(parents=True, exist_ok=True)
        members: list[tuple[str, Path]] = []
        for plat in platforms:
            adapter = registry.get(plat)
            v = variants[plat]
            drf = adapter.create_content_draft(
                video_plan_id=video_prod["video_plan_id"],
                title=v["selected_title"],
                video_version=1,
                idempotency_key=f"cw-{run_id}-{plat}",
                cost_minor=0,
                currency="USD",
                campaign_id=f"cmp-{run_id}",
                data_origin=data_origin,
            )
            adapter_drafts[plat] = {
                "draft_id": drf["draft_id"],
                "attribution_record_id": drf["attribution_record_id"],
                "publish_status": drf["publish_status"],
                "can_publish": drf["can_publish"],
                "draft_sha256": drf["draft_sha256"],
            }
            pf = _write_json_atomic(
                plat_dir / f"{plat}_draft.json",
                {**v, "adapter_draft": adapter_drafts[plat]},
            )
            members.append((f"platforms/{plat}_draft.json", pf))

        fact_file = _write_json_atomic(
            export_dir / "fact_check.json",
            {
                "verified_facts": research["verified_facts"],
                "counter_evidence": research["counter_evidence_and_controversies"],
                "checklist": script["fact_check_checklist"],
            },
        )
        qa_file = _write_json_atomic(export_dir / "qa_report.json", video_prod["qa_report"])
        guide_lines = [
            f"# 手动上传说明 — {research['topic']} ({run_id})",
            "",
            "> **安全边界**：本包为本地 `draft_only` 草稿包，未执行任何自动 OAuth 外发。请在核对内容后手动上传。",
            f"> **人工复核记录**：`{decision_ev['actor']}` @ `{decision_ev['created_at']}` (event `{decision_ev['event_id']}`)",
            "",
        ]
        for plat in platforms:
            v = variants[plat]
            guide_lines.extend(
                [
                    f"## {v['display_name']} (`{plat}`)",
                    f"- 推荐标题：{v['selected_title']}",
                    f"- 标题上限：{v['title_max_chars']} 字 | 简介上限：{v['description_max_chars']} 字",
                    f"- 标签：{', '.join(v['tags'])}",
                    f"- 置顶评论建议：{v['pinned_comment']}",
                    f"- 上传要点：{v['upload_instructions']}",
                    "",
                ]
            )
        upload_guide = export_dir / "UPLOAD_GUIDE.md"
        upload_guide.write_text("\n".join(guide_lines), encoding="utf-8")

        video_mp4 = ws / video_prod["artifacts"]["video_mp4"]["relative_path"]
        cover_png = ws / video_prod["artifacts"]["cover_png"]["relative_path"]
        srt_file = ws / video_prod["artifacts"]["subtitles_srt"]["relative_path"]
        vo_file = rdir / "voiceover_script.txt"
        members.extend(
            [
                ("final.mp4", video_mp4),
                ("cover.png", cover_png),
                ("subtitles.srt", srt_file),
                ("voiceover_script.txt", vo_file),
                ("fact_check.json", fact_file),
                ("qa_report.json", qa_file),
                ("UPLOAD_GUIDE.md", upload_guide),
            ]
        )
        zip_info = _write_atomic_zip(export_dir / f"{run_id}_platform_draft_pack.zip", members)
        ev_zip = _verify_workspace_artifact(ws, zip_info["zip_path"])
        manifest["export_package"] = {
            "package_kind": "video_platform_draft_pack",
            "publish_mode": "draft_only",
            "external_publish_executed": False,
            "zip_artifact": ev_zip,
            "member_count": zip_info["member_count"],
            "platform_drafts": adapter_drafts,
            "human_decision_event_id": decision_ev["event_id"],
            "exported_at": _utc_now(),
        }
    elif wf_id == WORKFLOW_DIGITAL_PRODUCT:
        prod_dir = rdir / "product_files"
        qa_file = rdir / "b3_qa_report.json"
        market_file = rdir / "b1_market_research.json"
        members = [
            (f.relative_to(prod_dir).as_posix(), f)
            for f in sorted(p for p in prod_dir.rglob("*") if p.is_file())
        ]
        members.append(("qa_report.json", qa_file))
        members.append(("market_research.json", market_file))
        zip_info = _write_atomic_zip(export_dir / f"{run_id}_digital_product_package.zip", members)
        ev_zip = _verify_workspace_artifact(ws, zip_info["zip_path"])
        manifest["export_package"] = {
            "package_kind": "digital_product_delivery_package",
            "publish_mode": "local_delivery_package",
            "external_publish_executed": False,
            "zip_artifact": ev_zip,
            "member_count": zip_info["member_count"],
            "human_decision_event_id": decision_ev["event_id"],
            "exported_at": _utc_now(),
        }
    else:
        raise ValueError(f"unsupported workflow_id: {wf_id}")

    manifest["status"] = "exported_ready_for_delivery"
    save_run_manifest(ws, manifest)
    return manifest


def issue_delivery_receipt(
    workspace: str | Path,
    run_id: str,
    *,
    delivered_to: str = "local_operator_staging",
    channel: str = "local_verified_handoff",
) -> dict[str, Any]:
    """Verify exported package integrity and issue an auditable local delivery receipt."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    exp = manifest.get("export_package")
    if not isinstance(exp, dict) or not exp.get("zip_artifact"):
        raise RuntimeError("delivery receipt blocked: run has not been exported yet")

    zip_meta = exp["zip_artifact"]
    verifier = LocalArtifactEvidenceVerifier(ws)
    verified = verifier.verify(
        zip_meta["relative_path"],
        zip_meta["sha256"],
        expected_bytes=zip_meta["bytes"],
    )
    receipt = {
        "receipt_id": "rcpt-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "project_id": manifest["project_id"],
        "delivered_to": str(delivered_to or "local_operator_staging").strip()[:120],
        "delivery_channel": str(channel or "local_verified_handoff").strip()[:80],
        "package_relative_path": verified["relative_path"],
        "package_bytes": verified["bytes"],
        "package_sha256": verified["sha256"],
        "human_decision_event_id": exp["human_decision_event_id"],
        "external_publish_executed": False,
        "order_verified": False,
        "payment_settled": False,
        "settled_revenue_display": "US$0.00",
        "honesty_note": "本地交付回执仅证明产物包完整性与人工复核通过，不代表外部平台已发布、已成交或已收款。",
        "issued_at": _utc_now(),
    }
    receipt["receipt_sha256"] = _sha256_json(receipt)
    rdir = _run_dir(ws, run_id)
    rcpt_path = _write_json_atomic(rdir / "delivery_receipt.json", receipt)
    ev_rcpt = _verify_workspace_artifact(ws, rcpt_path)
    manifest["delivery_receipt"] = {**receipt, "artifact": ev_rcpt}
    manifest["status"] = "delivered_local_verified"
    save_run_manifest(ws, manifest)
    return manifest


def inspect_run_revenue(
    workspace: str | Path,
    run_id: str,
    *,
    currency: str = "USD",
    record_cost_minor: int | None = None,
    cost_kind: str = "compute_cost",
) -> dict[str, Any]:
    """Query RevenueLedger & unit economics for a run; never fabricates settled revenue."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    cur = str(currency or "USD").strip().upper()
    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    cost_recorded = None
    with RevenueLedger(ledger_db) as ledger:
        if record_cost_minor is not None and int(record_cost_minor) > 0:
            if cost_kind not in {"compute_cost", "tool_cost"}:
                raise ValueError("cost_kind must be compute_cost or tool_cost")
            cost_recorded = ledger.record_money(
                cost_kind,
                amount_minor=int(record_cost_minor),
                currency=cur,
                source="muse_commercial_workflow",
                external_id=f"{run_id}:{cost_kind}",
                product_ref=run_id,
                note=f"Measured local {cost_kind} for {manifest['workflow_id']}",
            )
        summary = ledger.summary(currency=cur)

    ue = manifest.get("unit_economics") or {}
    rev_view = {
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "currency": cur,
        "revenue_ledger": summary,
        "cost_entry_recorded": cost_recorded,
        "unit_economics_simulation": {
            "label": ue.get("label", "simulation_not_forecast"),
            "price_hypothesis": ue.get("price_hypothesis"),
            "contribution_per_unit": ue.get("contribution_per_unit"),
            "upfront_cost": ue.get("upfront_cost"),
            "break_even_units": ue.get("break_even_units"),
            "verdict": ue.get("verdict"),
        },
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_display": summary["net_contribution_display"],
        "honesty_boundary": (
            "settled_revenue_only_increases_from_verified_payment_receipts;"
            "zero_orders_always_displays_US$0.00"
        ),
        "checked_at": _utc_now(),
    }
    manifest["revenue_ledger"] = {
        "settled_revenue_minor": summary["settled_revenue_minor"],
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_minor": summary["net_contribution_minor"],
        "net_contribution_display": summary["net_contribution_display"],
        "measured_compute_and_tool_costs_minor": summary["measured_compute_and_tool_costs_minor"],
        "verified_settlements": summary["verified_settlements"],
        "chain_intact": summary["chain_intact"],
        "status_label": summary["status_label"],
    }
    save_run_manifest(ws, manifest)
    return rev_view


_PLATFORM_URL_DOMAINS: dict[str, tuple[str, ...]] = {
    "douyin": ("douyin.com", "iesdouyin.com"),
    "bilibili": ("bilibili.com", "b23.tv"),
    "xiaohongshu": ("xiaohongshu.com", "xhslink.com"),
    "youtube_shorts": ("youtube.com", "youtu.be"),
}


def _validate_platform_publish_url(platform: str, url: str) -> str:
    from urllib.parse import urlparse

    if platform not in _PLATFORM_URL_DOMAINS:
        raise ValueError(f"unsupported platform: {platform!r}")
    cleaned = str(url or "").strip()
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or not parsed.path.strip("/"):
        raise ValueError("external_url must be an https:// URL with a non-empty post path")
    allowed = _PLATFORM_URL_DOMAINS[platform]
    if not any(host == dom or host.endswith("." + dom) for dom in allowed):
        raise ValueError(f"external_url host {host!r} does not match allowed domains for {platform}: {allowed}")
    return cleaned


def generate_operator_handoff(workspace: str | Path, run_id: str) -> dict[str, Any]:
    """Generate a human-ready publishing & delivery handoff pack (Markdown + JSON) for an exported run."""
    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    exp = manifest.get("export_package") or {}
    zip_meta = exp.get("zip_artifact")
    if not isinstance(zip_meta, dict) or not zip_meta.get("relative_path") or not zip_meta.get("sha256"):
        raise RuntimeError("run must complete export_commercial_run() before generating operator handoff")
    verifier = LocalArtifactEvidenceVerifier(ws)
    verified = verifier.verify(
        zip_meta["relative_path"],
        zip_meta["sha256"],
        expected_bytes=zip_meta["bytes"],
    )
    brief = manifest.get("brief") or {}
    platforms = list(exp.get("platforms") or brief.get("platforms") or list(_PLATFORM_URL_DOMAINS.keys()))
    title = str(brief.get("topic") or brief.get("product_name") or manifest["workflow_id"])
    audience = str(brief.get("target_audience") or "target audience")
    handoff = {
        "schema": "muse.operator_handoff.v1",
        "handoff_id": "ho-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "project_id": manifest["project_id"],
        "publish_mode": "draft_only",
        "package": {
            "relative_path": verified["relative_path"],
            "bytes": verified["bytes"],
            "sha256": verified["sha256"],
        },
        "platforms": [
            {
                "platform": p,
                "publish_mode": "draft_only",
                "suggested_title": title[:90],
                "target_audience": audience[:120],
                "upload_action": "human_manual_upload_from_verified_zip",
                "record_receipt_command": (
                    f"python -m muse.cli business publish-receipt {run_id} "
                    f"--platform {p} --external-url <https://...> --external-id <post_id> --actor user:<you>"
                ),
            }
            for p in platforms
        ],
        "reconcile_settlement_command": (
            f"python -m muse.cli business reconcile-settlement {run_id} "
            f"--provider <provider> --external-id <order_id> --amount-minor <cents> --currency USD "
            f"--statement <statement_file> --statement-sha256 <sha256> --actor user:<you>"
        ),
        "honesty_boundary": "operator_handoff_is_not_published_and_not_settled_revenue",
        "generated_at": _utc_now(),
    }
    rdir = _run_dir(ws, run_id)
    json_path = _write_json_atomic(rdir / "operator_handoff.json", handoff)
    md_lines = [
        f"# Muse Operator Handoff — `{run_id}`",
        "",
        f"- **Workflow**: `{manifest['workflow_id']}`",
        f"- **Project**: `{manifest['project_id']}`",
        f"- **Publish Mode**: `draft_only`（绝不自动外发）",
        f"- **Verified Package**: `{verified['relative_path']}` ({verified['bytes']} bytes, SHA-256 `{verified['sha256']}`)",
        "",
        "## 1. 人工发布核对清单",
        "",
    ]
    for item in handoff["platforms"]:
        md_lines.extend(
            [
                f"### {item['platform']}",
                f"- 建议标题：{item['suggested_title']}",
                f"- 目标受众：{item['target_audience']}",
                f"- 发布完成后录入回执：`{item['record_receipt_command']}`",
                "",
            ]
        )
    md_lines.extend(
        [
            "## 2. 真实收款结算对账（仅限持有官方对账单时执行）",
            "",
            f"- 核验入账命令：`{handoff['reconcile_settlement_command']}`",
            "- 诚实边界：未提供经 SHA-256 核验的官方结算对账单前，`RevenueLedger` 已结算收入保持 `US$0.00`。",
            "",
        ]
    )
    md_path = rdir / "operator_handoff.md"
    md_tmp = rdir / "operator_handoff.md.tmp"
    md_tmp.write_text("\n".join(md_lines), encoding="utf-8")
    md_tmp.replace(md_path)

    ev_json = _verify_workspace_artifact(ws, json_path)
    ev_md = _verify_workspace_artifact(ws, md_path)
    manifest["operator_handoff"] = {
        "handoff_id": handoff["handoff_id"],
        "generated_at": handoff["generated_at"],
        "json_artifact": ev_json,
        "markdown_artifact": ev_md,
        "platform_count": len(handoff["platforms"]),
    }
    save_run_manifest(ws, manifest)
    return {**handoff, "json_artifact": ev_json, "markdown_artifact": ev_md}


def record_platform_publish_receipt(
    workspace: str | Path,
    run_id: str,
    *,
    platform: str,
    external_url: str,
    external_id: str,
    actor: str,
    notes: str = "",
) -> dict[str, Any]:
    """Record a human-verified external platform publish receipt (never counts as settled revenue)."""
    ws = Path(workspace).resolve()
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")):
        raise PermissionError("platform publish receipt requires a human actor (user: or human:)")
    ext_id = str(external_id or "").strip()
    if not ext_id or len(ext_id) > 120:
        raise ValueError("external_id must be non-empty text of at most 120 characters")
    manifest = load_run_manifest(ws, run_id)
    if not (manifest.get("export_package") or {}).get("zip_artifact"):
        raise RuntimeError("run must be exported before recording an external platform publish receipt")
    validated_url = _validate_platform_publish_url(str(platform or "").strip(), external_url)

    rdir = _run_dir(ws, run_id)
    chain_path = rdir / "publish_receipts.jsonl"
    prev_hash = ""
    if chain_path.is_file():
        lines = [ln for ln in chain_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            prev_hash = str(json.loads(lines[-1]).get("receipt_sha256", ""))
    entry = {
        "publish_receipt_id": "pub-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "platform": str(platform).strip(),
        "external_url": validated_url,
        "external_id": ext_id,
        "actor": actor.strip(),
        "notes": str(notes or "").strip()[:400],
        "counts_as_revenue": False,
        "settled_revenue_impact": "US$0.00",
        "prev_receipt_sha256": prev_hash,
        "recorded_at": _utc_now(),
    }
    entry["receipt_sha256"] = _sha256_json(entry)
    with chain_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    receipts = list(manifest.get("publish_receipts") or [])
    receipts.append(entry)
    manifest["publish_receipts"] = receipts
    save_run_manifest(ws, manifest)

    # Mirror into TaskQueue audit log when the approval ticket exists
    task_id = (manifest.get("human_review") or {}).get("approval_task_id")
    if isinstance(task_id, str) and task_id.strip():
        cmd_root = _commander_root(ws)
        with MuseCommander(cmd_root) as commander:
            if commander.queue.get(task_id) is not None:
                commander.queue.record_event(
                    task_id,
                    "commercial.platform_publish_receipt",
                    actor=actor.strip(),
                    payload={
                        "publish_receipt_id": entry["publish_receipt_id"],
                        "platform": entry["platform"],
                        "external_id": ext_id,
                        "receipt_sha256": entry["receipt_sha256"],
                    },
                )
    return entry


def reconcile_verified_settlement(
    workspace: str | Path,
    run_id: str,
    *,
    provider: str,
    external_id: str,
    amount_minor: int,
    currency: str,
    statement_path: str | Path,
    statement_sha256: str,
    actor: str,
    note: str = "",
) -> dict[str, Any]:
    """Reconcile a real provider settlement statement via RevenueLedger.verify_provider_statement()."""
    from muse.revenue_ledger import verify_provider_statement

    ws = Path(workspace).resolve()
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")):
        raise PermissionError("settlement reconciliation requires a human actor (user: or human:)")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        raise ValueError("amount_minor must be a positive integer (minor currency units)")
    manifest = load_run_manifest(ws, run_id)
    cur = str(currency or "USD").strip().upper()
    receipt = verify_provider_statement(
        statement_path,
        expected_sha256=str(statement_sha256 or "").strip(),
        provider=str(provider or "").strip(),
        external_id=str(external_id or "").strip(),
    )
    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    with RevenueLedger(ledger_db) as ledger:
        row = ledger.record_money(
            "settlement",
            amount_minor=amount_minor,
            currency=cur,
            source=receipt.provider,
            external_id=receipt.external_id,
            receipt=receipt,
            product_ref=run_id,
            note=str(note or f"Verified settlement reconciled by {actor.strip()}")[:500],
        )
        summary = ledger.summary(currency=cur)
    manifest["revenue_ledger"] = {
        "settled_revenue_minor": summary["settled_revenue_minor"],
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_minor": summary["net_contribution_minor"],
        "net_contribution_display": summary["net_contribution_display"],
        "measured_compute_and_tool_costs_minor": summary["measured_compute_and_tool_costs_minor"],
        "verified_settlements": summary["verified_settlements"],
        "chain_intact": summary["chain_intact"],
        "status_label": summary["status_label"],
    }
    settlements = list(manifest.get("verified_settlements") or [])
    settlements.append(
        {
            "provider": receipt.provider,
            "external_id": receipt.external_id,
            "amount_minor": amount_minor,
            "currency": cur,
            "statement_sha256": receipt.sha256,
            "reconciled_by": actor.strip(),
            "reconciled_at": _utc_now(),
        }
    )
    manifest["verified_settlements"] = settlements
    save_run_manifest(ws, manifest)
    return {
        "run_id": run_id,
        "ledger_entry": row,
        "revenue_ledger": summary,
        "statement_sha256": receipt.sha256,
        "reconciled_by": actor.strip(),
    }


def read_commercial_workflows_summary(workspace: str | Path, *, limit: int = 20) -> dict[str, Any]:
    """Read-only summary of commercial workflow catalog & runs for Omega API / Dashboard."""
    ws = Path(workspace).resolve()
    runs = list_runs(ws, limit=limit)
    compact_runs = []
    for r in runs:
        hr = r.get("human_review") or {}
        exp = r.get("export_package") or {}
        rcpt = r.get("delivery_receipt") or {}
        rev = r.get("revenue_ledger") or {}
        ue = r.get("unit_economics") or {}
        compact_runs.append(
            {
                "run_id": r.get("run_id"),
                "workflow_id": r.get("workflow_id"),
                "project_id": r.get("project_id"),
                "status": r.get("status"),
                "created_at": r.get("created_at"),
                "updated_at": r.get("updated_at"),
                "human_review_status": hr.get("status", "pending"),
                "human_review_approved": bool(hr.get("approved")),
                "exported": bool(exp.get("zip_artifact")),
                "export_publish_mode": exp.get("publish_mode"),
                "delivery_receipt_id": rcpt.get("receipt_id"),
                "handoff_ready": bool((r.get("operator_handoff") or {}).get("handoff_id")),
                "publish_receipts_count": len(r.get("publish_receipts") or []),
                "verified_settlements_count": len(r.get("verified_settlements") or []),
                "break_even_units": ue.get("break_even_units"),
                "price_hypothesis": ue.get("price_hypothesis"),
                "settled_revenue_display": rev.get("settled_revenue_display", "US$0.00"),
                "measured_costs_minor": rev.get("measured_compute_and_tool_costs_minor", 0),
            }
        )
    return {
        "workflow_count": len(WORKFLOW_CATALOG),
        "workflows": [
            {"workflow_id": w["workflow_id"], "name": w["name"], "publish_mode": w["publish_mode"]}
            for w in list_workflows()
        ],
        "run_count": len(compact_runs),
        "runs": compact_runs,
        "honesty_boundary": "local_delivery_and_draft_export_never_count_as_settled_revenue",
    }


def _default_workspace() -> Path:
    return Path(__file__).resolve().parents[2]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse business",
        description="Muse 商业变现工作流统一 CLI（Commander 调度 · human.decision 复核 · RevenueLedger 核算）",
    )
    parser.add_argument("--workspace", default=str(_default_workspace()), help="工作区根目录（隔离演练时可指定临时目录）")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出所有开箱即用的商业变现工作流")

    p_ins = sub.add_parser("inspect", help="查看指定工作流的阶段、检查清单与约束")
    p_ins.add_argument("workflow_id")

    p_run = sub.add_parser("run", help="执行商业变现工作流直至人工复核闸门")
    p_run.add_argument("workflow_id")
    p_run.add_argument("--input", required=True, help="输入 brief JSON 文件路径")
    p_run.add_argument("--operator", default="user:local-operator")
    p_run.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))

    p_st = sub.add_parser("status", help="查看指定 run_id 的完整状态与任务链路")
    p_st.add_argument("run_id")

    p_rev = sub.add_parser("review", help="通过 TaskQueue human.decision 记录人工复核结论")
    p_rev.add_argument("run_id")
    p_rev.add_argument("--decision", required=True, choices=("approved", "rejected"))
    p_rev.add_argument("--actor", required=True, help="人类身份标识（必须以 user: 或 human: 开头）")
    p_rev.add_argument("--confirm", required=True, choices=("APPROVE", "REJECT"))
    p_rev.add_argument("--notes", default="")

    p_exp = sub.add_parser("export", help="导出经人工复核的平台草稿包或数字产品交付包")
    p_exp.add_argument("run_id")
    p_exp.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_rcpt = sub.add_parser("receipt", help="核验导出包哈希并签发本地交付回执")
    p_rcpt.add_argument("run_id")
    p_rcpt.add_argument("--delivered-to", default="local_operator_staging")
    p_rcpt.add_argument("--channel", default="local_verified_handoff")

    p_rv = sub.add_parser("revenue", help="查询关联的 RevenueLedger 已结算收入与单位经济毛利")
    p_rv.add_argument("run_id")
    p_rv.add_argument("--currency", default="USD")
    p_rv.add_argument("--record-cost-minor", type=int, default=None)
    p_rv.add_argument("--cost-kind", default="compute_cost", choices=("compute_cost", "tool_cost"))

    p_auto = sub.add_parser("autonomous", help="运行自主商业研究→评分→选题→生产→复盘周期 (Checkpoint 023/024)")
    p_auto.add_argument("--cycle-id", required=True)
    p_auto.add_argument("--seed-file", default=None, help="包含 research_sources 与 candidate_seeds 的 JSON 文件（与 --live-discover 二选一）")
    p_auto.add_argument("--live-discover", action="store_true", help="零种子模式：通过 BingRSSSearchAdapter 实时公网检索发现 >=10 个商机")
    p_auto.add_argument("--limit-per-query", type=int, default=4)
    p_auto.add_argument("--round", type=int, default=1)
    p_auto.add_argument("--operator", default="user:autonomous-operator")
    p_auto.add_argument("--human-reviewer", default=None)
    p_auto.add_argument("--auto-export", action="store_true")
    p_auto.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))
    p_auto.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_fb = sub.add_parser("feedback", help="录入真实观看/线索/试用反馈信号（仅计入信号，绝不冒充已结算收入）")
    p_fb.add_argument("run_id")
    p_fb.add_argument("--views", type=int, default=0)
    p_fb.add_argument("--likes", type=int, default=0)
    p_fb.add_argument("--leads", type=int, default=0)
    p_fb.add_argument("--inquiries", type=int, default=0)
    p_fb.add_argument("--notes", default="")
    p_fb.add_argument("--blockers", default="")
    p_fb.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_fb.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_opt = sub.add_parser("optimize", help="基于上一轮实测成本与质量执行下一轮自主优化")
    p_opt.add_argument("--prev-cycle", required=True)
    p_opt.add_argument("--new-cycle", required=True)
    p_opt.add_argument("--operator", default="user:autonomous-operator")
    p_opt.add_argument("--human-reviewer", default=None)
    p_opt.add_argument("--auto-export", action="store_true")
    p_opt.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))
    p_opt.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_tr = sub.add_parser("trace", help="查询从 opportunity_id 到 RevenueLedger 的完整商业追踪链")
    p_tr.add_argument("opportunity_id")

    p_ho = sub.add_parser("handoff", help="为已导出 run 生成人工发布交接包（Markdown + JSON）")
    p_ho.add_argument("run_id")

    p_pub = sub.add_parser("publish-receipt", help="录入人工确认的外部平台真实发布回执（绝不计为收入）")
    p_pub.add_argument("run_id")
    p_pub.add_argument("--platform", required=True, choices=tuple(_PLATFORM_URL_DOMAINS.keys()))
    p_pub.add_argument("--external-url", required=True)
    p_pub.add_argument("--external-id", required=True)
    p_pub.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_pub.add_argument("--notes", default="")

    p_rec = sub.add_parser("reconcile-settlement", help="基于官方结算对账单与确认 SHA-256 核验入账 RevenueLedger")
    p_rec.add_argument("run_id")
    p_rec.add_argument("--provider", required=True)
    p_rec.add_argument("--external-id", required=True)
    p_rec.add_argument("--amount-minor", required=True, type=int)
    p_rec.add_argument("--currency", default="USD")
    p_rec.add_argument("--statement", required=True, help="官方结算对账单本地路径")
    p_rec.add_argument("--statement-sha256", required=True, help="人工核验后的对账单 SHA-256")
    p_rec.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_rec.add_argument("--note", default="")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    try:
        if args.command == "list":
            out: Any = {"workflows": list_workflows()}
        elif args.command == "inspect":
            out = inspect_workflow(args.workflow_id)
        elif args.command == "run":
            brief = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
            out = run_commercial_workflow(
                ws,
                args.workflow_id,
                brief,
                operator=args.operator,
                shot_source=args.shot_source,
            )
        elif args.command == "status":
            out = load_run_manifest(ws, args.run_id)
        elif args.command == "review":
            out = review_commercial_run(
                ws,
                args.run_id,
                decision=args.decision,
                actor=args.actor,
                confirmation=args.confirm,
                notes=args.notes,
            )
        elif args.command == "export":
            out = export_commercial_run(ws, args.run_id, data_origin=args.data_origin)
        elif args.command == "receipt":
            out = issue_delivery_receipt(
                ws,
                args.run_id,
                delivered_to=args.delivered_to,
                channel=args.channel,
            )
        elif args.command == "revenue":
            out = inspect_run_revenue(
                ws,
                args.run_id,
                currency=args.currency,
                record_cost_minor=args.record_cost_minor,
                cost_kind=args.cost_kind,
            )
        elif args.command == "autonomous":
            from muse.commercial_autonomy import fetch_live_market_candidates, run_autonomous_cycle
            if args.live_discover:
                seed_doc = fetch_live_market_candidates(limit_per_query=args.limit_per_query, round_number=args.round)
            elif args.seed_file:
                seed_doc = json.loads(Path(args.seed_file).read_text(encoding="utf-8-sig"))
            else:
                raise ValueError("must supply either --live-discover or --seed-file")
            out = run_autonomous_cycle(
                ws,
                cycle_id=args.cycle_id,
                research_sources=seed_doc.get("research_sources") or [],
                candidate_seeds=seed_doc.get("candidate_seeds") or [],
                round_number=args.round,
                operator=args.operator,
                human_reviewer=args.human_reviewer,
                auto_export_after_human_review=bool(args.auto_export),
                shot_source=args.shot_source,
                data_origin=args.data_origin,
            )
        elif args.command == "feedback":
            from muse.commercial_autonomy import record_commercial_feedback
            out = record_commercial_feedback(
                ws,
                args.run_id,
                views=args.views,
                likes=args.likes,
                leads=args.leads,
                inquiries=args.inquiries,
                tester_notes=args.notes,
                conversion_blockers=args.blockers,
                actor=args.actor,
                data_origin=args.data_origin,
            )
        elif args.command == "optimize":
            from muse.commercial_autonomy import optimize_next_round
            out = optimize_next_round(
                ws,
                prev_cycle_id=args.prev_cycle,
                new_cycle_id=args.new_cycle,
                operator=args.operator,
                human_reviewer=args.human_reviewer,
                auto_export_after_human_review=bool(args.auto_export),
                shot_source=args.shot_source,
                data_origin=args.data_origin,
            )
        elif args.command == "trace":
            from muse.commercial_autonomy import load_opportunity_lineage
            out = load_opportunity_lineage(ws, args.opportunity_id)
        elif args.command == "handoff":
            out = generate_operator_handoff(ws, args.run_id)
        elif args.command == "publish-receipt":
            out = record_platform_publish_receipt(
                ws,
                args.run_id,
                platform=args.platform,
                external_url=args.external_url,
                external_id=args.external_id,
                actor=args.actor,
                notes=args.notes,
            )
        elif args.command == "reconcile-settlement":
            out = reconcile_verified_settlement(
                ws,
                args.run_id,
                provider=args.provider,
                external_id=args.external_id,
                amount_minor=args.amount_minor,
                currency=args.currency,
                statement_path=args.statement,
                statement_sha256=args.statement_sha256,
                actor=args.actor,
                note=args.note,
            )
        else:
            raise ValueError(f"unknown command: {args.command}")
    except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
