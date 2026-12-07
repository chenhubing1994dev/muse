"""Video production templates, per-shot provenance classification, and visual/prompt continuity analysis.

Ensures every shot in the Muse video factory carries verifiable provenance
(AI_GENERATED, USER_SUPPLIED, DETERMINISTIC_RENDER, SYNTHESIZED, UNKNOWN_SOURCE)
so deterministic renders are never mislabeled as AI video generation, provides
reproducible shot-to-shot consistency evaluation, and defines 7 executable
production templates wired into ``muse.one_click_video``.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

PROVENANCE_CATEGORIES: tuple[str, ...] = (
    "AI_GENERATED",
    "USER_SUPPLIED",
    "DETERMINISTIC_RENDER",
    "SYNTHESIZED",
    "UNKNOWN_SOURCE",
)

_SOURCE_TO_PROVENANCE: dict[str, tuple[str, str]] = {
    "comfyui": ("AI_GENERATED", "comfyui_wan21"),
    "wan21": ("AI_GENERATED", "comfyui_wan21"),
    "ai_video": ("AI_GENERATED", "external_ai_video"),
    "ai_image": ("AI_GENERATED", "external_ai_image"),
    "user_supplied": ("USER_SUPPLIED", "user_media_asset"),
    "user_asset": ("USER_SUPPLIED", "user_media_asset"),
    "pil": ("DETERMINISTIC_RENDER", "muse_pil_plate_renderer"),
    "pil_fallback": ("DETERMINISTIC_RENDER", "muse_pil_plate_renderer"),
    "deterministic": ("DETERMINISTIC_RENDER", "muse_deterministic_renderer"),
    "image_to_video": ("SYNTHESIZED", "ffmpeg_ken_burns_synthesizer"),
    "synthesized": ("SYNTHESIZED", "muse_media_synthesizer"),
    "remotion": ("SYNTHESIZED", "remotion_compositor"),
}

VIDEO_PRODUCTION_TEMPLATES: dict[str, dict[str, Any]] = {
    "finance_analysis": {
        "template_id": "finance_analysis",
        "label": "财经分析",
        "platform_default": "bilibili",
        "aspect_ratio": "16:9",
        "width": 1920,
        "height": 1080,
        "target_duration_seconds": 45,
        "fps": 24,
        "subtitle_style": "clean_lower_third_gold",
        "voice_style": "cantonese_lively_factual_no_exaggeration",
        "bgm_strategy": "subtle_corporate_pulse_ducked",
        "shot_pacing": "measured_data_beats",
        "qa_gate": {"lufs_range": (-20.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#D4A359", "#3FA88C", "#5E8BFF"],
        "fact_integrity_rule": "never_exaggerate_facts_or_numbers",
    },
    "product_intro": {
        "template_id": "product_intro",
        "label": "产品介绍",
        "platform_default": "douyin",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "target_duration_seconds": 30,
        "fps": 30,
        "subtitle_style": "bold_center_highlight",
        "voice_style": "cantonese_mature_steady_clear",
        "bgm_strategy": "modern_minimal_ducked",
        "shot_pacing": "crisp_feature_reveals",
        "qa_gate": {"lufs_range": (-19.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#E0A96D", "#4DA6FF", "#3FA88C"],
    },
    "knowledge_explainer": {
        "template_id": "knowledge_explainer",
        "label": "知识科普",
        "platform_default": "bilibili",
        "aspect_ratio": "16:9",
        "width": 1920,
        "height": 1080,
        "target_duration_seconds": 60,
        "fps": 24,
        "subtitle_style": "editorial_serif_caption",
        "voice_style": "cantonese_mature_steady_slightly_mysterious_slower",
        "bgm_strategy": "ambient_curiosity_ducked",
        "shot_pacing": "structured_concept_progression",
        "qa_gate": {"lufs_range": (-22.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#D4A359", "#6C8EBF", "#3FA88C"],
    },
    "storytelling": {
        "template_id": "storytelling",
        "label": "故事叙述",
        "platform_default": "douyin",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "target_duration_seconds": 45,
        "fps": 24,
        "subtitle_style": "cinematic_warm_caption",
        "voice_style": "cantonese_mature_steady_slightly_mysterious_slower",
        "bgm_strategy": "atmospheric_narrative_ducked",
        "shot_pacing": "cinematic_arc",
        "qa_gate": {"lufs_range": (-22.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.70},
        "accent_palette": ["#C9975B", "#8E6F9E", "#5E8BFF"],
    },
    "news_brief": {
        "template_id": "news_brief",
        "label": "新闻解读",
        "platform_default": "bilibili",
        "aspect_ratio": "16:9",
        "width": 1920,
        "height": 1080,
        "target_duration_seconds": 35,
        "fps": 24,
        "subtitle_style": "news_ticker_lower_third",
        "voice_style": "cantonese_clear_objective_steady",
        "bgm_strategy": "clean_news_bed_ducked",
        "shot_pacing": "headline_context_impact",
        "qa_gate": {"lufs_range": (-20.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#E06D53", "#D4A359", "#5E8BFF"],
    },
    "tutorial": {
        "template_id": "tutorial",
        "label": "教程",
        "platform_default": "bilibili",
        "aspect_ratio": "16:9",
        "width": 1920,
        "height": 1080,
        "target_duration_seconds": 60,
        "fps": 24,
        "subtitle_style": "step_badge_lower_third",
        "voice_style": "cantonese_mature_steady_clear",
        "bgm_strategy": "soft_focus_bed_ducked",
        "shot_pacing": "step_by_step_walkthrough",
        "qa_gate": {"lufs_range": (-22.0, -14.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#3FA88C", "#5E8BFF", "#D4A359"],
    },
    "ad_creative": {
        "template_id": "ad_creative",
        "label": "广告素材",
        "platform_default": "douyin",
        "aspect_ratio": "9:16",
        "width": 1080,
        "height": 1920,
        "target_duration_seconds": 20,
        "fps": 30,
        "subtitle_style": "high_contrast_hook_caption",
        "voice_style": "cantonese_crisp_confident_clear",
        "bgm_strategy": "energetic_ducked_bed",
        "shot_pacing": "fast_hook_value_cta",
        "qa_gate": {"lufs_range": (-18.0, -13.0), "max_true_peak_dbfs": -1.0, "min_consistency_score": 0.65},
        "accent_palette": ["#E69F45", "#3FA88C", "#5E8BFF"],
    },
}


def list_video_production_templates() -> list[dict[str, Any]]:
    """Return all registered reusable video production templates."""
    return [dict(v) for v in VIDEO_PRODUCTION_TEMPLATES.values()]


def get_video_production_template(template_id: str) -> dict[str, Any]:
    """Look up a production template by ID, raising ValueError if unknown."""
    key = str(template_id or "").strip().lower()
    if key not in VIDEO_PRODUCTION_TEMPLATES:
        raise ValueError(
            f"unknown video production template {template_id!r}; expected one of {sorted(VIDEO_PRODUCTION_TEMPLATES)}"
        )
    return dict(VIDEO_PRODUCTION_TEMPLATES[key])


def build_template_scenes(
    template_id: str,
    topic: str,
    *,
    language: str = "zh-HK",
) -> list[dict[str, Any]]:
    """Generate structured scenes with consistent visual/lighting/style anchors for a template."""
    tpl = get_video_production_template(template_id)
    clean_topic = str(topic or "").strip()[:120]
    palette = tpl["accent_palette"]
    style_anchor = f"consistent obsidian editorial studio lighting, warm gold key light, {tpl['label']} composition"
    if language == "zh-HK":
        templates_hk: dict[str, list[tuple[str, str, str]]] = {
            "finance_analysis": [
                ("scene_hook", "數據切入", f"今日同大家理性拆解：{clean_topic}。所有數字以可核實來源為準，唔誇大、唔估計。"),
                ("scene_core", "結構分析", "先睇核心成本同現金流結構，再對比風險邊界同回報節奏，每一步都有清晰依據。"),
                ("scene_close", "紀律結論", "數據講真話，決策守紀律。完整核對報告同校驗紀錄已經整理好，方便隨時複查。"),
            ],
            "product_intro": [
                ("scene_hook", "痛點聚焦", f"點解要重新設計 {clean_topic}？關鍵係把複雜流程變成穩定可靠嘅日常工具。"),
                ("scene_core", "核心能力", "由統一指揮官調度，本地語音配音、分鏡管理同自動質檢一條龍完成，過程完全透明。"),
                ("scene_close", "實際交付", "每一個版本都可以對比同回溯，真正做到本地可控、交付有據。"),
            ],
            "knowledge_explainer": [
                ("scene_hook", "提出問題", f"今日我哋慢少少，同大家由底層原理睇清楚：{clean_topic}。"),
                ("scene_core", "原理拆解", "將成個機制拆成三個關鍵環節，睇清楚每一步點樣互相牽動，自然就會明白全貌。"),
                ("scene_close", "延伸思考", "記住呢個底層框架，下次再遇到同類現象，你一眼就可以分辨真偽。"),
            ],
            "storytelling": [
                ("scene_hook", "序幕氛圍", f"故事要由一個細節講起：{clean_topic}，表面平靜，背後其實暗藏轉折。"),
                ("scene_core", "轉折推進", "當所有線索慢慢拼合，原本以為係偶然嘅片段，逐一露出真正脈絡。"),
                ("scene_close", "餘韻收束", "行到最後先發覺，最重要嘅答案，其實一直藏喺最初嘅選擇入面。"),
            ],
            "news_brief": [
                ("scene_hook", "焦點速覽", f"今日重點關注：{clean_topic}。我哋先用三十秒掌握已經核實嘅核心事實。"),
                ("scene_core", "脈絡背景", "結合前後時間線同多方公開資料，睇清楚今次變化對行業同用家嘅實際影響。"),
                ("scene_close", "後續觀察", "目前仍有待確認嘅細節我哋會持續跟進，有新進展第一時間更新。"),
            ],
            "tutorial": [
                ("scene_hook", "實戰目標", f"呢條教學帶你一步步完成：{clean_topic}，跟住做就可以直接複現。"),
                ("scene_core", "步驟示範", "第一步先做好備份同環境核對，第二步執行核心流程，第三步做自動驗證同日誌檢查。"),
                ("scene_close", "驗收清單", "全部測試通過並保留校驗碼之後，先算正式完成。建議收藏方便隨時翻睇。"),
            ],
            "ad_creative": [
                ("scene_hook", "三秒吸睛", f"仲喺度手動處理 {clean_topic}？睇下本地自動化工作流可以慳返幾多時間。"),
                ("scene_core", "價值呈現", "統一調度、逐鏡返工、自動質檢一次到位，原片安全保留，效率清晰可見。"),
                ("scene_close", "明確行動", "即刻了解完整本地流程，將重複勞動交畀系統，把專注留畀真正創作。"),
            ],
        }
        rows = templates_hk[tpl["template_id"]]
    else:
        rows = [
            ("scene_hook", f"{tpl['label']}·开篇", f"今天带你系统拆解：{clean_topic}。所有内容均以可核查事实为基础。"),
            ("scene_core", f"{tpl['label']}·核心", "通过统一指挥官规划分镜、本地配音与自动质检，确保每一帧清晰可控。"),
            ("scene_close", f"{tpl['label']}·收束", "完整成片经过解码与哈希校验后交付，并沉淀可复用经验。"),
        ]
    return [
        {
            "id": sid,
            "title": title,
            "narration": narration,
            "visual_prompt": f"{style_anchor}; {title} for {clean_topic}; unified subject framing and color grading",
            "accent_hex": palette[idx % len(palette)],
            "template_id": tpl["template_id"],
            "consistency_anchors": {
                "lighting": "warm_gold_key_obsidian_studio",
                "color_style": "obsidian_gold_editorial",
                "camera_motion": "subtle_slow_zoom_in",
                "subject_scale": "medium_centered",
            },
        }
        for idx, (sid, title, narration) in enumerate(rows)
    ]


def _sha256_file_optional(path: str | Path | None) -> str | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def classify_shot_provenance(
    *,
    scene_id: str,
    actual_source: str,
    requested_source: str = "pil",
    generator_name: str | None = None,
    generator_version: str = "1.0",
    model_name: str | None = None,
    prompt: str = "",
    source_asset_path: str | Path | None = None,
    shot_clip_path: str | Path | None = None,
    shot_sha256: str | None = None,
    task_id: str | None = None,
    generated_at: str | None = None,
    video_version: int = 0,
    audio_version: int = 0,
    qa_gate_status: str = "pending",
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    """Classify a single shot's true generation provenance without mislabeling deterministic renders as AI."""
    src_key = str(actual_source or "").strip().lower()
    category, default_gen = _SOURCE_TO_PROVENANCE.get(src_key, ("UNKNOWN_SOURCE", "unknown_generator"))
    return {
        "scene_id": str(scene_id),
        "provenance_category": category,
        "requested_source": str(requested_source or "unknown"),
        "actual_source": src_key or "unknown",
        "generator_name": generator_name or default_gen,
        "generator_version": str(generator_version),
        "model_name": model_name or ("wan2.1_t2v_1.3B" if category == "AI_GENERATED" else None),
        "prompt": str(prompt or "")[:500],
        "source_asset_sha256": _sha256_file_optional(source_asset_path),
        "shot_sha256": shot_sha256 or _sha256_file_optional(shot_clip_path),
        "task_id": task_id,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "video_version": int(video_version),
        "audio_version": int(audio_version),
        "qa_gate_status": str(qa_gate_status),
        "fallback_reason": fallback_reason,
    }


def summarize_video_provenance(shot_records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-shot provenance truthfully without collapsing mixed videos into one misleading label."""
    breakdown: dict[str, int] = {cat: 0 for cat in PROVENANCE_CATEGORIES}
    for rec in shot_records:
        cat = str(rec.get("provenance_category") or "UNKNOWN_SOURCE")
        if cat not in breakdown:
            cat = "UNKNOWN_SOURCE"
        breakdown[cat] += 1
    active_categories = sorted(k for k, v in breakdown.items() if v > 0)
    return {
        "total_shots": len(shot_records),
        "provenance_breakdown": breakdown,
        "active_categories": active_categories,
        "is_mixed_source": len(active_categories) > 1,
        "contains_real_ai_shots": breakdown["AI_GENERATED"] > 0,
        "all_ai_generated": len(shot_records) > 0 and breakdown["AI_GENERATED"] == len(shot_records),
        "shots": [dict(r) for r in shot_records],
    }


def _image_visual_signature(image_path: Path) -> dict[str, Any]:
    from PIL import Image, ImageStat

    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        stat = ImageStat.Stat(rgb)
        mean_r, mean_g, mean_b = [round(float(x), 3) for x in stat.mean]
        std_r, std_g, std_b = [round(float(x), 3) for x in stat.stddev]
        luma = 0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b
        contrast = (std_r + std_g + std_b) / 3.0
        # Coarse 16-bin per-channel normalized color histogram for style similarity
        hist = rgb.histogram()
        binned: list[float] = []
        total_px = float(max(1, w * h))
        for ch in range(3):
            ch_hist = hist[ch * 256 : (ch + 1) * 256]
            for b in range(16):
                binned.append(sum(ch_hist[b * 16 : (b + 1) * 16]) / total_px)
        return {
            "width": w,
            "height": h,
            "aspect_ratio": round(w / max(1, h), 4),
            "mean_rgb": [mean_r, mean_g, mean_b],
            "mean_luma": round(luma, 3),
            "contrast_std": round(contrast, 3),
            "color_hist_48": binned,
            "sha256": _sha256_file_optional(image_path),
        }


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _prompt_tokens(prompt: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9_\u4e00-\u9fff]{2,}", (prompt or "").lower())}


def evaluate_shot_consistency(shot_items: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate reproducible visual, lighting, framing, and prompt-anchor continuity across shots.

    Each item in ``shot_items`` should provide ``scene_id`` and either ``image_path`` (PNG/JPG plate or frame)
    and optional ``prompt`` / ``consistency_anchors``.
    """
    signatures: list[dict[str, Any]] = []
    for item in shot_items:
        sid = str(item.get("scene_id") or "")
        img_raw = item.get("image_path")
        sig: dict[str, Any] = {
            "scene_id": sid,
            "prompt": str(item.get("prompt") or ""),
            "anchors": dict(item.get("consistency_anchors") or {}),
            "image_analyzed": False,
        }
        if img_raw and Path(img_raw).is_file():
            sig.update(_image_visual_signature(Path(img_raw)))
            sig["image_analyzed"] = True
        signatures.append(sig)

    if len(signatures) < 2:
        return {
            "shot_count": len(signatures),
            "overall_score": 1.0 if signatures else 0.0,
            "dimensions": {
                "color_style_score": 1.0 if signatures else 0.0,
                "lighting_score": 1.0 if signatures else 0.0,
                "framing_resolution_score": 1.0 if signatures else 0.0,
                "prompt_anchor_score": 1.0 if signatures else 0.0,
            },
            "adjacent_pairs": [],
            "issues": [] if signatures else ["no_shots_provided"],
        }

    pairs: list[dict[str, Any]] = []
    color_scores: list[float] = []
    lighting_scores: list[float] = []
    framing_scores: list[float] = []
    anchor_scores: list[float] = []
    issues: list[str] = []

    for a, b in zip(signatures, signatures[1:]):
        if a["image_analyzed"] and b["image_analyzed"]:
            color_sim = round(_cosine_similarity(a["color_hist_48"], b["color_hist_48"]), 4)
            luma_delta = abs(a["mean_luma"] - b["mean_luma"])
            light_sim = round(max(0.0, 1.0 - (luma_delta / 128.0)), 4)
            same_res = (a["width"] == b["width"] and a["height"] == b["height"])
            ar_delta = abs(a["aspect_ratio"] - b["aspect_ratio"])
            frame_sim = 1.0 if same_res else round(max(0.0, 1.0 - ar_delta), 4)
        else:
            color_sim, light_sim, frame_sim = 0.0, 0.0, 0.0
            luma_delta = None
            issues.append(f"missing_visual_frame:{a['scene_id']}->{b['scene_id']}")

        # Anchor / prompt continuity
        if a["anchors"] and b["anchors"]:
            shared_keys = set(a["anchors"]) | set(b["anchors"])
            matched = sum(1 for k in shared_keys if a["anchors"].get(k) == b["anchors"].get(k))
            anchor_sim = round(matched / max(1, len(shared_keys)), 4)
        else:
            ta, tb = _prompt_tokens(a["prompt"]), _prompt_tokens(b["prompt"])
            anchor_sim = round(len(ta & tb) / max(1, len(ta | tb)), 4) if (ta or tb) else 0.5

        color_scores.append(color_sim)
        lighting_scores.append(light_sim)
        framing_scores.append(frame_sim)
        anchor_scores.append(anchor_sim)
        if color_sim < 0.55:
            issues.append(f"color_style_drift:{a['scene_id']}->{b['scene_id']}")
        if light_sim < 0.60:
            issues.append(f"lighting_jump:{a['scene_id']}->{b['scene_id']}")
        if frame_sim < 1.0:
            issues.append(f"resolution_mismatch:{a['scene_id']}->{b['scene_id']}")

        pairs.append({
            "from_scene": a["scene_id"],
            "to_scene": b["scene_id"],
            "color_style_similarity": color_sim,
            "lighting_consistency": light_sim,
            "luma_delta": round(luma_delta, 3) if luma_delta is not None else None,
            "framing_resolution_score": frame_sim,
            "prompt_anchor_score": anchor_sim,
        })

    avg = lambda vals: round(sum(vals) / max(1, len(vals)), 4)
    dims = {
        "color_style_score": avg(color_scores),
        "lighting_score": avg(lighting_scores),
        "framing_resolution_score": avg(framing_scores),
        "prompt_anchor_score": avg(anchor_scores),
    }
    overall = round(
        0.35 * dims["color_style_score"]
        + 0.30 * dims["lighting_score"]
        + 0.20 * dims["framing_resolution_score"]
        + 0.15 * dims["prompt_anchor_score"],
        4,
    )
    return {
        "shot_count": len(signatures),
        "overall_score": overall,
        "dimensions": dims,
        "adjacent_pairs": pairs,
        "issues": issues,
        "per_shot_metrics": [
            {
                "scene_id": s["scene_id"],
                "image_analyzed": s["image_analyzed"],
                "width": s.get("width"),
                "height": s.get("height"),
                "mean_luma": s.get("mean_luma"),
                "contrast_std": s.get("contrast_std"),
                "sha256": s.get("sha256"),
            }
            for s in signatures
        ],
    }


def compare_shot_rework_consistency(
    before_shots: Sequence[dict[str, Any]],
    after_shots: Sequence[dict[str, Any]],
    *,
    reworked_scene_id: str,
) -> dict[str, Any]:
    """Compare shot continuity and SHA-256 invariance before and after single-shot rework."""
    before_eval = evaluate_shot_consistency(before_shots)
    after_eval = evaluate_shot_consistency(after_shots)
    before_sha = {
        str(s.get("scene_id")): s.get("shot_sha256") or _sha256_file_optional(s.get("image_path"))
        for s in before_shots
    }
    after_sha = {
        str(s.get("scene_id")): s.get("shot_sha256") or _sha256_file_optional(s.get("image_path"))
        for s in after_shots
    }
    untouched_preserved: dict[str, bool] = {}
    for sid, old_h in before_sha.items():
        if sid == reworked_scene_id:
            continue
        untouched_preserved[sid] = (old_h is not None and old_h == after_sha.get(sid))
    return {
        "reworked_scene_id": reworked_scene_id,
        "before_overall_score": before_eval["overall_score"],
        "after_overall_score": after_eval["overall_score"],
        "score_delta": round(after_eval["overall_score"] - before_eval["overall_score"], 4),
        "reworked_scene_changed": before_sha.get(reworked_scene_id) != after_sha.get(reworked_scene_id),
        "untouched_shots_sha256_preserved": untouched_preserved,
        "all_untouched_preserved": all(untouched_preserved.values()) if untouched_preserved else True,
        "before": before_eval,
        "after": after_eval,
    }


def evaluate_video_quality_gate(
    mp4_path: str | Path,
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    srt_text: str = "",
    shot_consistency: dict[str, Any] | None = None,
    max_av_sync_delta_seconds: float = 0.5,
    max_black_ratio: float = 0.25,
    max_freeze_ratio: float = 0.85,
) -> dict[str, Any]:
    """Run real FFprobe + FFmpeg full-decode, blackframe, freezedetect, A/V sync, and subtitle checks."""
    import json as _json
    import subprocess as _subprocess
    from muse.process_utils import no_console_window_kwargs

    src = Path(mp4_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"video file not found: {src}")

    probe_proc = _subprocess.run(
        [ffprobe_path, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(src)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    if probe_proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {src.name}: {probe_proc.stderr[-300:]}")
    pdata = _json.loads(probe_proc.stdout or "{}")
    streams = pdata.get("streams") or []
    vstreams = [s for s in streams if s.get("codec_type") == "video"]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    v0 = vstreams[0] if vstreams else {}
    a0 = astreams[0] if astreams else {}
    fmt_dur = float((pdata.get("format") or {}).get("duration") or v0.get("duration") or 0.0)
    v_dur = float(v0.get("duration") or fmt_dur or 0.0)
    a_dur = float(a0.get("duration") or 0.0) if a0 else None
    av_sync_delta = round(abs(v_dur - a_dur), 3) if a_dur is not None else None
    width = int(v0.get("width") or 0)
    height = int(v0.get("height") or 0)
    codec = str(v0.get("codec_name") or "unknown")
    fps_raw = str(v0.get("r_frame_rate") or v0.get("avg_frame_rate") or "0/1")
    fps_parts = fps_raw.split("/")
    if len(fps_parts) == 2 and fps_parts[0].replace(".", "", 1).isdigit() and fps_parts[1].replace(".", "", 1).isdigit():
        fps = round(float(fps_parts[0]) / max(1.0, float(fps_parts[1])), 3)
    elif fps_raw.replace(".", "", 1).isdigit():
        fps = round(float(fps_raw), 3)
    else:
        fps = 0.0

    dec_proc = _subprocess.run(
        [
            ffmpeg_path, "-hide_banner", "-nostdin", "-i", str(src),
            "-vf", "blackdetect=d=0.3:pix_th=0.10,freezedetect=n=0.003:d=1.5",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        **no_console_window_kwargs(),
    )
    dec_err = dec_proc.stderr or ""
    black_durs = [float(x) for x in re.findall(r"black_duration:(\d+(?:\.\d+)?)", dec_err)]
    freeze_durs = [float(x) for x in re.findall(r"freeze_duration:\s*(\d+(?:\.\d+)?)", dec_err)]
    black_total = round(sum(black_durs), 3)
    freeze_total = round(sum(freeze_durs), 3)
    black_ratio = round(min(1.0, black_total / fmt_dur), 4) if fmt_dur > 0 else 0.0
    freeze_ratio = round(min(1.0, freeze_total / fmt_dur), 4) if fmt_dur > 0 else 0.0

    subtitle_lines = [ln.strip() for ln in (srt_text or "").splitlines() if ln.strip() and "-->" not in ln and not ln.strip().isdigit()]
    overflow_lines = [ln for ln in subtitle_lines if len(ln) > 48]
    subtitle_ok = len(overflow_lines) == 0

    checks = {
        "video_stream_present": bool(vstreams),
        "valid_dimensions": width >= 320 and height >= 240,
        "valid_fps": fps >= 1.0,
        "valid_duration": fmt_dur > 0.2,
        "full_decode_ok": dec_proc.returncode == 0,
        "black_frame_ratio_ok": black_ratio <= max_black_ratio,
        "freeze_frame_ratio_ok": freeze_ratio <= max_freeze_ratio,
        "av_sync_ok": (True if av_sync_delta is None else av_sync_delta <= max_av_sync_delta_seconds),
        "subtitle_bounds_ok": subtitle_ok,
    }
    if isinstance(shot_consistency, dict) and shot_consistency.get("overall_score") is not None:
        checks["shot_consistency_ok"] = float(shot_consistency["overall_score"]) >= 0.55

    failed_checks = [k for k, v in checks.items() if not v]
    passed = len(failed_checks) == 0
    return {
        "schema": "muse.video_quality_gate.v1",
        "passed": passed,
        "delivery_blocked": not passed,
        "file_name": src.name,
        "sha256": _sha256_file_optional(src),
        "visual_review_status": "VISUAL_REVIEW_PENDING",
        "human_review_separation": {
            "technical_metrics_measured": True,
            "automated_checks_completed": True,
            "human_visual_review": "VISUAL_REVIEW_PENDING",
            "human_listening_review": "LISTENING_REVIEW_PENDING",
        },
        "metrics": {
            "width": width,
            "height": height,
            "fps": fps,
            "duration_seconds": round(fmt_dur, 3),
            "codec": codec,
            "has_audio_stream": bool(astreams),
            "av_sync_delta_seconds": av_sync_delta,
            "full_decode_rc": dec_proc.returncode,
            "black_duration_seconds": black_total,
            "black_ratio": black_ratio,
            "freeze_duration_seconds": freeze_total,
            "freeze_ratio": freeze_ratio,
            "subtitle_line_count": len(subtitle_lines),
            "subtitle_overflow_count": len(overflow_lines),
            "shot_consistency_score": shot_consistency.get("overall_score") if isinstance(shot_consistency, dict) else None,
        },
        "checks": checks,
        "failed_checks": failed_checks,
        "ffprobe_raw": pdata,
    }


VIDEO_DELIVERY_STATUSES: tuple[str, ...] = (
    "QA_PASSED",
    "QA_FAILED",
    "PENDING_HUMAN_REVIEW",
    "HUMAN_REVIEW_REJECTED",
    "HUMAN_REVIEW_APPROVED",
    "FINAL_QUALIFIED",
    "BLOCKED",
)

_HUMAN_REVIEW_ACTOR_RE = re.compile(r"^(user|human):[\w.@-]{1,64}$")


def _read_json_optional(path: Path) -> dict[str, Any]:
    import json as _json

    if not path.is_file():
        return {}
    try:
        data = _json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        from muse.error_journal import record_suppressed_error

        record_suppressed_error(
            "video_production_templates._read_json_optional",
            exc,
            context={"path": path.name},
        )
        return {}


def _compute_qa_reports_sha256(rdir: Path) -> str:
    """Deterministic SHA-256 over all QA report files for a video run."""
    import hashlib as _hashlib

    h = _hashlib.sha256()
    rel_paths = [
        "quality_gate.json",
        "qa_report.json",
        "package_reports/video_quality_report.json",
        "package_reports/audio_quality_report.json",
    ]
    for rel in rel_paths:
        p = rdir / rel
        h.update(rel.encode("utf-8"))
        h.update(b"\x00")
        if p.is_file():
            h.update(p.read_bytes())
        h.update(b"\x00")
    return h.hexdigest()


def _read_video_generation_provenance(run_dir: Path) -> dict[str, Any]:
    """Read optional Wan 2.1 / generation provenance metadata from a video run directory."""
    import json as _json

    out: dict[str, Any] = {
        "prompt_id": None,
        "comfyui_task_id": None,
        "workflow_sha256": None,
        "model_identity": None,
    }
    sources = [
        _read_json_optional(run_dir / "wan21_execution.json"),
        _read_json_optional(run_dir / "generation_provenance.json"),
    ]
    plan_script = _read_json_optional(run_dir / "plan_script.json")
    if isinstance(plan_script.get("wan21_provenance"), dict):
        sources.append(plan_script["wan21_provenance"])
    for src in sources:
        if not isinstance(src, dict) or not src:
            continue
        if out["prompt_id"] is None and src.get("prompt_id"):
            out["prompt_id"] = str(src["prompt_id"]).strip() or None
        if out["comfyui_task_id"] is None and (src.get("comfyui_task_id") or src.get("task_id")):
            out["comfyui_task_id"] = str(src.get("comfyui_task_id") or src.get("task_id")).strip() or None
        if out["workflow_sha256"] is None and src.get("workflow_sha256"):
            out["workflow_sha256"] = str(src["workflow_sha256"]).strip().lower() or None
        if out["model_identity"] is None and (src.get("model_identity") or src.get("models")):
            raw_m = src.get("model_identity") if src.get("model_identity") is not None else src.get("models")
            if isinstance(raw_m, dict):
                out["model_identity"] = _json.dumps(raw_m, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            else:
                out["model_identity"] = str(raw_m).strip() or None
    return out


def compute_video_delivery_status(
    run_dir: str | Path,
    *,
    video_qa: dict[str, Any] | None = None,
    audio_qa: dict[str, Any] | None = None,
    human_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute unified QA + human review + delivery readiness status for a video run."""
    import json as _json
    import zipfile as _zipfile

    rdir = Path(run_dir).resolve()
    final_mp4 = rdir / "final.mp4"
    quality_gate = _read_json_optional(rdir / "quality_gate.json")
    qa_report = _read_json_optional(rdir / "qa_report.json")
    reports_dir = rdir / "package_reports"
    v_qa = video_qa if isinstance(video_qa, dict) else _read_json_optional(reports_dir / "video_quality_report.json")
    a_qa = audio_qa if isinstance(audio_qa, dict) else _read_json_optional(reports_dir / "audio_quality_report.json")
    h_rev = human_review if isinstance(human_review, dict) else _read_json_optional(rdir / "human_review.json")

    blocking_reasons: list[dict[str, Any]] = []
    if not final_mp4.is_file():
        blocking_reasons.append({
            "code": "missing_final_mp4",
            "category": "artifact",
            "message": "缺少最终成片 final.mp4，无法打包或交付",
            "scene_id": None,
        })

    # Video QA status
    v_failed_checks: list[str] = list(v_qa.get("failed_checks") or []) if v_qa else []
    v_affected_scenes: list[str] = list(v_qa.get("affected_scenes") or []) if v_qa else []
    if v_qa:
        video_qa_passed: bool | None = (
            False
            if (v_qa.get("passed") is False or v_qa.get("delivery_blocked") is True or bool(v_failed_checks))
            else bool(v_qa.get("passed", True))
        )
    elif qa_report and ("passed" in qa_report or "status" in qa_report):
        video_qa_passed = not (
            str(qa_report.get("status") or "").lower() == "failed"
            or qa_report.get("passed") is False
            or qa_report.get("delivery_blocked") is True
        )
    elif "passed" in quality_gate:
        video_qa_passed = bool(quality_gate.get("passed"))
    else:
        video_qa_passed = None

    if video_qa_passed is False:
        if v_failed_checks:
            for idx, chk in enumerate(v_failed_checks):
                sid = v_affected_scenes[idx] if idx < len(v_affected_scenes) else (v_affected_scenes[0] if v_affected_scenes else None)
                blocking_reasons.append({
                    "code": str(chk),
                    "category": "video_qa",
                    "message": f"视频自动质检未通过：{chk}",
                    "scene_id": sid,
                })
        else:
            blocking_reasons.append({
                "code": "video_qa_failed",
                "category": "video_qa",
                "message": "视频自动质量门禁未通过，禁止交付",
                "scene_id": v_affected_scenes[0] if v_affected_scenes else None,
            })

    # Audio QA status
    a_failed_checks: list[str] = list(a_qa.get("failed_checks") or []) if a_qa else []
    a_affected_scenes: list[str] = list(a_qa.get("affected_scenes") or []) if a_qa else []
    if a_qa:
        audio_qa_passed: bool | None = (
            False
            if (a_qa.get("passed") is False or a_qa.get("delivery_blocked") is True or bool(a_failed_checks))
            else bool(a_qa.get("passed", True))
        )
    elif video_qa_passed is True and not a_qa:
        audio_qa_passed = bool(quality_gate.get("passed", True)) if quality_gate else True
    else:
        audio_qa_passed = None

    if audio_qa_passed is False:
        if a_failed_checks:
            for idx, chk in enumerate(a_failed_checks):
                sid = a_affected_scenes[idx] if idx < len(a_affected_scenes) else (a_affected_scenes[0] if a_affected_scenes else None)
                blocking_reasons.append({
                    "code": str(chk),
                    "category": "audio_qa",
                    "message": f"音频自动质检未通过：{chk}",
                    "scene_id": sid,
                })
        else:
            blocking_reasons.append({
                "code": "audio_qa_failed",
                "category": "audio_qa",
                "message": "音频自动质量门禁未通过，禁止交付",
                "scene_id": a_affected_scenes[0] if a_affected_scenes else None,
            })

    # QA aggregate status
    if video_qa_passed is False or audio_qa_passed is False:
        qa_status = "QA_FAILED"
    elif video_qa_passed is True and audio_qa_passed is True:
        qa_status = "QA_PASSED"
    else:
        qa_status = "BLOCKED"
        if not any(b["code"] == "missing_final_mp4" for b in blocking_reasons):
            blocking_reasons.append({
                "code": "qa_report_missing",
                "category": "qa",
                "message": "缺少自动质量检测结果，尚未通过技术门禁",
                "scene_id": None,
            })

    # Human review state (strictly separated from automated measurement + bound to plan/project/provenance/artifact/QA SHA-256)
    current_artifact_sha256 = _sha256_file_optional(final_mp4) if final_mp4.is_file() else None
    current_qa_report_sha256 = _compute_qa_reports_sha256(rdir)
    current_provenance = _read_video_generation_provenance(rdir)
    plan_script = _read_json_optional(rdir / "plan_script.json")
    expected_project_id = str(plan_script.get("project_id") or "").strip() or None
    stale_human_review = False
    human_review_stale_reason: str | None = None
    if h_rev:
        bound_plan = str(h_rev.get("plan_id") or "").strip()
        bound_project = str(h_rev.get("project_id") or "").strip()
        bound_artifact = h_rev.get("artifact_sha256")
        bound_qa = h_rev.get("qa_report_sha256")
        bound_prompt_id = str(h_rev.get("prompt_id") or "").strip() or None
        bound_comfy_task_id = str(h_rev.get("comfyui_task_id") or "").strip() or None
        bound_workflow_sha = str(h_rev.get("workflow_sha256") or "").strip().lower() or None
        bound_model_id = str(h_rev.get("model_identity") or "").strip() or None
        if bound_plan and bound_plan != rdir.name:
            stale_human_review = True
            human_review_stale_reason = "plan_id_mismatch"
        elif expected_project_id and bound_project and bound_project != expected_project_id:
            stale_human_review = True
            human_review_stale_reason = "project_id_mismatch"
        elif bound_artifact and current_artifact_sha256 and bound_artifact != current_artifact_sha256:
            stale_human_review = True
            human_review_stale_reason = "artifact_sha256_mismatch"
        elif bound_qa and bound_qa != current_qa_report_sha256:
            stale_human_review = True
            human_review_stale_reason = "qa_report_sha256_mismatch"
        elif bound_prompt_id and current_provenance["prompt_id"] != bound_prompt_id:
            stale_human_review = True
            human_review_stale_reason = "prompt_id_mismatch"
        elif bound_comfy_task_id and current_provenance["comfyui_task_id"] != bound_comfy_task_id:
            stale_human_review = True
            human_review_stale_reason = "comfyui_task_id_mismatch"
        elif bound_workflow_sha and current_provenance["workflow_sha256"] != bound_workflow_sha:
            stale_human_review = True
            human_review_stale_reason = "workflow_sha256_mismatch"
        elif bound_model_id and current_provenance["model_identity"] != bound_model_id:
            stale_human_review = True
            human_review_stale_reason = "model_identity_mismatch"

    if stale_human_review:
        raw_visual = "pending"
        raw_listening = "pending"
    else:
        raw_visual = str(h_rev.get("visual_decision") or "pending").strip().lower()
        raw_listening = str(h_rev.get("listening_decision") or "pending").strip().lower()
    visual_map = {
        "approved": "HUMAN_REVIEW_APPROVED",
        "rejected": "HUMAN_REVIEW_REJECTED",
        "pending": "VISUAL_REVIEW_PENDING",
    }
    listening_map = {
        "approved": "HUMAN_REVIEW_APPROVED",
        "rejected": "HUMAN_REVIEW_REJECTED",
        "pending": "LISTENING_REVIEW_PENDING",
    }
    visual_review_status = visual_map.get(raw_visual, "VISUAL_REVIEW_PENDING")
    listening_review_status = listening_map.get(raw_listening, "LISTENING_REVIEW_PENDING")

    required_human_items: list[str] = []
    if visual_review_status == "VISUAL_REVIEW_PENDING":
        required_human_items.append("VISUAL_REVIEW_PENDING")
    if listening_review_status == "LISTENING_REVIEW_PENDING":
        required_human_items.append("LISTENING_REVIEW_PENDING")

    if visual_review_status == "HUMAN_REVIEW_REJECTED" or listening_review_status == "HUMAN_REVIEW_REJECTED":
        human_review_status = "HUMAN_REVIEW_REJECTED"
        human_review_completed = True
        blocking_reasons.append({
            "code": "human_review_rejected",
            "category": "human_review",
            "message": f"人工审核未通过（视觉：{visual_review_status}，听审：{listening_review_status}）",
            "scene_id": None,
        })
    elif visual_review_status == "HUMAN_REVIEW_APPROVED" and listening_review_status == "HUMAN_REVIEW_APPROVED":
        human_review_status = "HUMAN_REVIEW_APPROVED"
        human_review_completed = True
    else:
        human_review_status = "PENDING_HUMAN_REVIEW"
        human_review_completed = False

    # Inspect product package ZIP manifest (if present)
    pkg_zip = rdir / "product_package.zip"
    pkg_manifest: dict[str, Any] = {}
    if pkg_zip.is_file():
        try:
            with _zipfile.ZipFile(pkg_zip, "r") as zf:
                if "package_manifest.json" in zf.namelist():
                    pkg_manifest = _json.loads(zf.read("package_manifest.json").decode("utf-8"))
        except Exception as exc:
            from muse.error_journal import record_suppressed_error

            record_suppressed_error(
                "video_production_templates.compute_video_delivery_status.read_zip",
                exc,
                context={"path": pkg_zip.name},
            )
            pkg_manifest = {}

    pkg_artifact_sha = pkg_manifest.get("artifact_sha256")
    if not pkg_artifact_sha and isinstance(pkg_manifest.get("files"), list):
        for frec in pkg_manifest["files"]:
            if isinstance(frec, dict) and frec.get("arcname") == "media/final.mp4":
                pkg_artifact_sha = frec.get("sha256")
                break
    pkg_qa_sha = pkg_manifest.get("qa_report_sha256")
    pkg_plan_id = str(pkg_manifest.get("plan_id") or "").strip()
    pkg_project_id = str(pkg_manifest.get("project_id") or "").strip()
    pkg_prompt_id = str(pkg_manifest.get("prompt_id") or "").strip() or None
    pkg_comfy_task_id = str(pkg_manifest.get("comfyui_task_id") or "").strip() or None
    pkg_workflow_sha = str(pkg_manifest.get("workflow_sha256") or "").strip().lower() or None
    pkg_model_id = str(pkg_manifest.get("model_identity") or "").strip() or None
    stale_package_zip = bool(
        pkg_zip.is_file()
        and (
            (current_artifact_sha256 and pkg_artifact_sha and pkg_artifact_sha != current_artifact_sha256)
            or (pkg_qa_sha and pkg_qa_sha != current_qa_report_sha256)
            or (pkg_plan_id and pkg_plan_id != rdir.name)
            or (expected_project_id and pkg_project_id and pkg_project_id != expected_project_id)
            or (pkg_prompt_id and current_provenance["prompt_id"] != pkg_prompt_id)
            or (pkg_comfy_task_id and current_provenance["comfyui_task_id"] != pkg_comfy_task_id)
            or (pkg_workflow_sha and current_provenance["workflow_sha256"] != pkg_workflow_sha)
            or (pkg_model_id and current_provenance["model_identity"] != pkg_model_id)
        )
    )
    pkg_marked_final = bool(
        pkg_zip.is_file()
        and not stale_package_zip
        and not stale_human_review
        and pkg_manifest.get("final_qualified_product") is True
        and pkg_manifest.get("review_status") == "FINAL_QUALIFIED"
    )

    # Overall unified delivery status
    if not final_mp4.is_file():
        overall_status = "BLOCKED"
    elif qa_status == "QA_FAILED":
        overall_status = "QA_FAILED"
    elif qa_status != "QA_PASSED":
        overall_status = "BLOCKED"
    elif human_review_status == "HUMAN_REVIEW_REJECTED":
        overall_status = "HUMAN_REVIEW_REJECTED"
    elif human_review_status == "HUMAN_REVIEW_APPROVED":
        overall_status = "FINAL_QUALIFIED" if pkg_marked_final else "HUMAN_REVIEW_APPROVED"
    else:
        overall_status = "PENDING_HUMAN_REVIEW"

    can_build_final_package = bool(
        final_mp4.is_file()
        and qa_status == "QA_PASSED"
        and human_review_status == "HUMAN_REVIEW_APPROVED"
    )
    final_qualified_product = bool(overall_status == "FINAL_QUALIFIED" and pkg_marked_final)
    can_download_final_product = final_qualified_product

    checked_at = (
        v_qa.get("checked_at")
        or a_qa.get("checked_at")
        or quality_gate.get("checked_at")
        or qa_report.get("checked_at")
    )

    return {
        "overall_status": overall_status,
        "qa_status": qa_status,
        "video_qa_passed": video_qa_passed,
        "video_qa_checked_at": v_qa.get("checked_at") or quality_gate.get("checked_at"),
        "video_qa_failed_checks": v_failed_checks,
        "audio_qa_passed": audio_qa_passed,
        "audio_qa_checked_at": a_qa.get("checked_at") or quality_gate.get("checked_at"),
        "audio_qa_failed_checks": a_failed_checks,
        "auto_checked_at": checked_at,
        "has_blockers": bool(blocking_reasons),
        "blocking_reasons": blocking_reasons,
        "visual_review_status": visual_review_status,
        "listening_review_status": listening_review_status,
        "human_review_status": human_review_status,
        "human_review_completed": human_review_completed,
        "human_review_required_items": required_human_items,
        "human_review_record": {
            "project_id": h_rev.get("project_id") or rdir.name,
            "plan_id": h_rev.get("plan_id") or rdir.name,
            "reviewer": h_rev.get("reviewer"),
            "reviewed_at": h_rev.get("reviewed_at"),
            "artifact_sha256": h_rev.get("artifact_sha256"),
            "qa_report_sha256": h_rev.get("qa_report_sha256"),
            "notes": h_rev.get("notes") or "",
        } if h_rev else None,
        "current_artifact_sha256": current_artifact_sha256,
        "current_qa_report_sha256": current_qa_report_sha256,
        "stale_human_review": stale_human_review,
        "human_review_stale_reason": human_review_stale_reason,
        "stale_package_zip": stale_package_zip,
        "can_build_final_package": can_build_final_package,
        "can_download_final_product": can_download_final_product,
        "final_qualified_product": final_qualified_product,
    }


def record_video_human_review(
    run_dir: str | Path,
    *,
    reviewer: str,
    visual_decision: str,
    listening_decision: str,
    notes: str = "",
    project_id: str | None = None,
    prompt_id: str | None = None,
    comfyui_task_id: str | None = None,
    workflow_sha256: str | None = None,
    model_identity: str | None = None,
) -> dict[str, Any]:
    """Persist an explicit human visual/listening review decision bound to artifact, provenance & QA SHA-256."""
    import json as _json

    rdir = Path(run_dir).resolve()
    if not rdir.is_dir():
        raise FileNotFoundError(f"video run directory not found: {rdir}")

    actor = str(reviewer or "").strip()
    if not _HUMAN_REVIEW_ACTOR_RE.fullmatch(actor):
        raise PermissionError("human review requires a valid human identity (user: or human: prefix)")

    v_dec = str(visual_decision or "pending").strip().lower()
    l_dec = str(listening_decision or "pending").strip().lower()
    valid_decisions = {"approved", "rejected", "pending"}
    if v_dec not in valid_decisions or l_dec not in valid_decisions:
        raise ValueError("visual_decision and listening_decision must be approved, rejected, or pending")

    pre_status = compute_video_delivery_status(rdir)
    if pre_status["qa_status"] == "QA_FAILED" and (v_dec == "approved" or l_dec == "approved"):
        raise ValueError("QA_FAILED: cannot approve human review to bypass failed automated QA gates")

    final_mp4 = rdir / "final.mp4"
    artifact_sha = _sha256_file_optional(final_mp4) if final_mp4.is_file() else None
    qa_sha = _compute_qa_reports_sha256(rdir)
    prov = _read_video_generation_provenance(rdir)
    plan_script_obj = _read_json_optional(rdir / "plan_script.json")
    resolved_project_id = str(project_id or plan_script_obj.get("project_id") or rdir.name).strip()[:64]
    record = {
        "schema": "muse.video_human_review.v1",
        "project_id": resolved_project_id,
        "plan_id": rdir.name,
        "prompt_id": (str(prompt_id).strip() if prompt_id else None) or prov["prompt_id"],
        "comfyui_task_id": (str(comfyui_task_id).strip() if comfyui_task_id else None) or prov["comfyui_task_id"],
        "workflow_sha256": (str(workflow_sha256).strip().lower() if workflow_sha256 else None) or prov["workflow_sha256"],
        "model_identity": (str(model_identity).strip() if model_identity else None) or prov["model_identity"],
        "artifact_sha256": artifact_sha,
        "qa_report_sha256": qa_sha,
        "reviewer": actor,
        "visual_decision": v_dec,
        "listening_decision": l_dec,
        "notes": str(notes or "").strip()[:500],
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
    }
    (rdir / "human_review.json").write_text(
        _json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    summary = compute_video_delivery_status(rdir, human_review=record)
    return {
        "ok": True,
        "plan_id": rdir.name,
        "human_review": record,
        "qa_review_summary": summary,
    }


def build_video_product_package(
    run_dir: str | Path,
    *,
    ffmpeg_path: str | None = None,
    ffprobe_path: str | None = None,
    extra_reports: dict[str, dict[str, Any]] | None = None,
    require_human_approval: bool = False,
    _before_commit_hook: Any = None,
) -> dict[str, Any]:
    """Bundle a completed video factory run into a verifiable product ZIP with SHA-256 manifest."""
    import json as _json
    import zipfile as _zipfile

    rdir = Path(run_dir).resolve()
    if not rdir.is_dir():
        raise FileNotFoundError(f"video run directory not found: {rdir}")

    final_mp4 = rdir / "final.mp4"
    if not final_mp4.is_file():
        raise FileNotFoundError(f"final.mp4 not found in {rdir}")

    # Hard-block final product packaging whenever any QA gate failed
    for rname, rpayload in (extra_reports or {}).items():
        if isinstance(rpayload, dict):
            if rpayload.get("passed") is False or rpayload.get("delivery_blocked") is True:
                raise ValueError(
                    f"QA gate failed ({rname}): final product delivery is hard-blocked "
                    f"(failed_checks={rpayload.get('failed_checks')})"
                )
    disk_qa = rdir / "qa_report.json"
    if disk_qa.is_file():
        try:
            qa_obj = _json.loads(disk_qa.read_text(encoding="utf-8"))
        except Exception as exc:
            from muse.error_journal import record_suppressed_error

            record_suppressed_error(
                "video_production_templates.build_video_product_package.read_qa_report",
                exc,
                context={"path": str(disk_qa.name)},
            )
            qa_obj = {}
        if isinstance(qa_obj, dict) and (
            str(qa_obj.get("status") or "").lower() == "failed"
            or qa_obj.get("passed") is False
            or qa_obj.get("delivery_blocked") is True
        ):
            raise ValueError("QA gate failed (qa_report.json): final product delivery is hard-blocked")

    # Check persisted human_review.json & disk QA gates before packaging
    pre_status = compute_video_delivery_status(
        rdir,
        video_qa=(extra_reports or {}).get("video_quality_report"),
        audio_qa=(extra_reports or {}).get("audio_quality_report"),
    )
    if pre_status["qa_status"] == "QA_FAILED":
        raise ValueError(
            f"QA_FAILED: final product delivery is hard-blocked (blocking_reasons={pre_status['blocking_reasons']})"
        )
    if pre_status["human_review_status"] == "HUMAN_REVIEW_REJECTED":
        raise ValueError(
            "HUMAN_REVIEW_REJECTED: final product delivery is hard-blocked until reworked and re-approved"
        )
    if require_human_approval and pre_status["human_review_status"] != "HUMAN_REVIEW_APPROVED":
        raise ValueError(
            f"PENDING_HUMAN_REVIEW: final qualified product requires both visual and listening human approval "
            f"(missing={pre_status['human_review_required_items']})"
        )

    is_human_approved = pre_status["human_review_status"] == "HUMAN_REVIEW_APPROVED"
    review_status_val = "FINAL_QUALIFIED" if is_human_approved else "PENDING_HUMAN_REVIEW"

    reports_dir = rdir / "package_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    for rname, rpayload in (extra_reports or {}).items():
        safe = re.sub(r"[^a-zA-Z0-9._-]", "_", str(rname)).lstrip(".") or "report"
        if not safe.endswith(".json"):
            safe += ".json"
        (reports_dir / safe).write_text(_json.dumps(rpayload, ensure_ascii=False, indent=2), encoding="utf-8")

    candidates: list[tuple[str, Path]] = []
    direct_files = [
        ("script/plan_script.json", rdir / "plan_script.json"),
        ("storyboard/compose_video.json", rdir / "compose_video.json"),
        ("storyboard/compose_manifest.json", rdir / "compose_manifest.json"),
        ("qa/qa_report.json", rdir / "qa_report.json"),
        ("media/final.mp4", final_mp4),
        ("subtitles/subtitles.srt", rdir / "subtitles.srt"),
        ("subtitles/narration.srt", rdir / "narration.srt"),
        ("audio/voiceover_source.wav", rdir / "narration.wav"),
        ("audio/narration_source.wav", rdir / "audio" / "narration.wav"),
        ("audio/bgm_source.wav", rdir / "bgm.wav"),
        ("audio/bgm_source.mp3", rdir / "bgm.mp3"),
    ]
    seen_arcs: set[str] = set()
    for arc, p in direct_files:
        if p.is_file() and arc not in seen_arcs:
            candidates.append((arc, p))
            seen_arcs.add(arc)

    render_dir = rdir / "render"
    if render_dir.is_dir():
        for f in sorted(render_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in {".mp4", ".png", ".jpg", ".json", ".wav", ".srt"}:
                arc = f"shots/{f.name}"
                if arc not in seen_arcs:
                    candidates.append((arc, f))
                    seen_arcs.add(arc)

    for f in sorted(reports_dir.iterdir()):
        if f.is_file():
            arc = f"reports/{f.name}"
            if arc not in seen_arcs:
                candidates.append((arc, f))
                seen_arcs.add(arc)

    file_records: list[dict[str, Any]] = []
    sha_lines: list[str] = []
    for arc, src in candidates:
        h = _sha256_file_optional(src) or ""
        sz = src.stat().st_size
        file_records.append({"arcname": arc, "size_bytes": sz, "sha256": h})
        sha_lines.append(f"{h}  {arc}")

    expected_artifact_sha = _sha256_file_optional(final_mp4) or ""
    expected_qa_sha = _compute_qa_reports_sha256(rdir)
    expected_prov = _read_video_generation_provenance(rdir)
    plan_script_obj = _read_json_optional(rdir / "plan_script.json")
    manifest_project_id = str(plan_script_obj.get("project_id") or "").strip() or None
    manifest_obj = {
        "schema": "muse.video_product_package.v1",
        "plan_id": rdir.name,
        "project_id": manifest_project_id,
        "prompt_id": expected_prov["prompt_id"],
        "comfyui_task_id": expected_prov["comfyui_task_id"],
        "workflow_sha256": expected_prov["workflow_sha256"],
        "model_identity": expected_prov["model_identity"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "artifact_sha256": expected_artifact_sha,
        "qa_report_sha256": expected_qa_sha,
        "review_status": review_status_val,
        "visual_review_status": pre_status["visual_review_status"],
        "listening_review_status": pre_status["listening_review_status"],
        "human_review_completed": is_human_approved,
        "final_qualified_product": is_human_approved,
        "file_count": len(file_records),
        "files": file_records,
    }
    manifest_bytes = _json.dumps(manifest_obj, ensure_ascii=False, indent=2).encode("utf-8")
    sha_bytes = ("\n".join(sha_lines) + "\n").encode("utf-8")

    import os as _os
    import threading as _threading
    import time as _time
    import uuid as _uuid

    zip_path = rdir / "product_package.zip"
    tmp_zip = rdir / f"product_package.{_os.getpid()}.{_threading.get_ident()}.{_uuid.uuid4().hex[:8]}.tmp.zip"
    try:
        with _zipfile.ZipFile(tmp_zip, "w", compression=_zipfile.ZIP_DEFLATED) as zf:
            for arc, src in candidates:
                zf.write(src, arcname=arc)
            zf.writestr("package_manifest.json", manifest_bytes)
            zf.writestr("SHA256SUMS.txt", sha_bytes)
        if callable(_before_commit_hook):
            _before_commit_hook()
        # TOCTOU re-verification right before atomic commit
        after_artifact_sha = _sha256_file_optional(final_mp4) or ""
        after_qa_sha = _compute_qa_reports_sha256(rdir)
        after_prov = _read_video_generation_provenance(rdir)
        if (
            after_artifact_sha != expected_artifact_sha
            or after_qa_sha != expected_qa_sha
            or after_prov != expected_prov
        ):
            raise ValueError(
                "TOCTOU_DETECTED: artifact, provenance, or QA report changed during packaging; re-approval required"
            )
        for attempt in range(5):
            try:
                _os.replace(tmp_zip, zip_path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                _time.sleep(0.05)
    finally:
        if tmp_zip.exists():
            try:
                tmp_zip.unlink()
            except OSError as exc:
                from muse.error_journal import record_suppressed_error
                record_suppressed_error("video_production_templates.build_video_product_package.cleanup_tmp", exc)

    zip_sha = _sha256_file_optional(zip_path) or ""
    return {
        "ok": True,
        "plan_id": rdir.name,
        "zip_path": str(zip_path),
        "zip_size_bytes": zip_path.stat().st_size,
        "zip_sha256": zip_sha,
        "file_count": len(file_records) + 2,
        "included_files": [r["arcname"] for r in file_records] + ["package_manifest.json", "SHA256SUMS.txt"],
        "manifest": manifest_obj,
    }


def verify_video_product_package(
    zip_path: str | Path,
    *,
    extract_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Verify ZIP CRC, required files, extraction, and SHA-256 parity with SHA256SUMS.txt."""
    import json as _json
    import tempfile as _tempfile
    import zipfile as _zipfile

    zp = Path(zip_path).resolve()
    if not zp.is_file():
        raise FileNotFoundError(f"product package zip not found: {zp}")

    with _zipfile.ZipFile(zp, "r") as zf:
        bad_member = zf.testzip()
        names = zf.namelist()
        # Security audit: detect duplicate ZIP members (internal overwrite) and path traversal
        seen_names: set[str] = set()
        duplicate_members: list[str] = []
        unsafe_members: list[str] = []
        for member in names:
            norm_m = member.replace("\\", "/")
            if norm_m in seen_names:
                duplicate_members.append(member)
            seen_names.add(norm_m)
            parts = [p for p in norm_m.split("/") if p]
            if (
                norm_m.startswith("/")
                or norm_m.startswith("\\")
                or ":" in norm_m
                or ".." in parts
            ):
                unsafe_members.append(member)

        if unsafe_members or duplicate_members or bad_member is not None:
            return {
                "ok": False,
                "zip_name": zp.name,
                "zip_size_bytes": zp.stat().st_size,
                "zip_sha256": _sha256_file_optional(zp),
                "crc_ok": bad_member is None,
                "bad_member": bad_member,
                "path_traversal_detected": bool(unsafe_members),
                "unsafe_members": unsafe_members,
                "duplicate_members": duplicate_members,
                "has_final_mp4": "media/final.mp4" in names,
                "has_manifest": "package_manifest.json" in names,
                "has_sha256sums": "SHA256SUMS.txt" in names,
                "checked_files": 0,
                "matched_files": 0,
                "mismatched_files": [],
                "extracted_any_file": False,
                "review_status": "BLOCKED",
                "human_review_completed": False,
                "final_qualified_product": False,
            }

        has_mp4 = "media/final.mp4" in names
        has_manifest = "package_manifest.json" in names
        has_sums = "SHA256SUMS.txt" in names
        if not (has_mp4 and has_manifest and has_sums):
            return {
                "ok": False,
                "zip_name": zp.name,
                "zip_size_bytes": zp.stat().st_size,
                "zip_sha256": _sha256_file_optional(zp),
                "crc_ok": True,
                "bad_member": None,
                "path_traversal_detected": False,
                "unsafe_members": [],
                "duplicate_members": [],
                "has_final_mp4": has_mp4,
                "has_manifest": has_manifest,
                "has_sha256sums": has_sums,
                "checked_files": 0,
                "matched_files": 0,
                "mismatched_files": [],
                "extracted_any_file": False,
                "review_status": "BLOCKED",
                "human_review_completed": False,
                "final_qualified_product": False,
            }
        sums_text = zf.read("SHA256SUMS.txt").decode("utf-8") if has_sums else ""
        manifest_data = _json.loads(zf.read("package_manifest.json").decode("utf-8")) if has_manifest else {}

        tmp_ctx = None
        if extract_dir is None:
            tmp_ctx = _tempfile.TemporaryDirectory(prefix="muse_pkg_verify_")
            target_dir = Path(tmp_ctx.name)
        else:
            target_dir = Path(extract_dir).resolve()
            target_dir.mkdir(parents=True, exist_ok=True)

        try:
            target_resolved = target_dir.resolve()
            for info in zf.infolist():
                dest = (target_resolved / info.filename).resolve()
                if target_resolved not in dest.parents and dest != target_resolved:
                    raise ValueError(f"ZIP path traversal blocked: {info.filename}")
                zf.extract(info, target_resolved)
            checked = 0
            matched = 0
            mismatched: list[str] = []
            for line in sums_text.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split(None, 1)
                if len(parts) != 2:
                    continue
                expected_h, arc = parts[0].lower(), parts[1].strip()
                extracted = (target_resolved / arc).resolve()
                checked += 1
                actual_h = _sha256_file_optional(extracted) if extracted.is_file() else None
                if actual_h == expected_h:
                    matched += 1
                else:
                    mismatched.append(arc)
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()

    ok = (bad_member is None) and has_mp4 and has_manifest and has_sums and checked > 0 and matched == checked
    return {
        "ok": ok,
        "zip_name": zp.name,
        "zip_size_bytes": zp.stat().st_size,
        "zip_sha256": _sha256_file_optional(zp),
        "crc_ok": bad_member is None,
        "bad_member": bad_member,
        "entry_count": len(names),
        "has_final_mp4": has_mp4,
        "has_manifest": has_manifest,
        "has_sha256sums": has_sums,
        "extracted_files_checked": checked,
        "extracted_files_matched": matched,
        "mismatched_files": mismatched,
        "plan_id": manifest_data.get("plan_id"),
        "review_status": manifest_data.get("review_status", "PENDING_HUMAN_REVIEW"),
        "human_review_completed": bool(manifest_data.get("human_review_completed", False)),
        "final_qualified_product": bool(manifest_data.get("final_qualified_product", False)),
    }
