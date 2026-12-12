"""Autonomous Cantonese/Mandarin script, storyboard, title-card, and multi-platform copy director.

Supports two execution modes with strict loopback-only safety and zero remote API calls:
1. Local LLM Director (Qwen4-35B-A3B ROCm first): auto-probes already-running loopback
   OpenAI-compatible endpoints in priority order (env override -> 127.0.0.1:8080/v1 for
   Qwen4_AD-IQ3_S_ROCm -> 127.0.0.1:1234/v1 for LM Studio -> 127.0.0.1:1235/v1 ->
   127.0.0.1:11434/v1, 0.45s read-only timeout, never triggers cold loads or starts servers).
   Handles Qwen4 thinking-mode (`enable_thinking` toggle + `<think>` block stripping),
   strict JSON validation, quality auditing, and 1-round targeted Critic-Rewrite.
2. Topic-Aware Offline Creative Engine: deterministic, zero-boilerplate fallback that
   adapts voiceover cadence, Cantonese/Mandarin phrasing, target duration, storyboard
   Wan 2.1 visual prompts, title/outro cards, and 4-platform copy directly to the topic.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_PLATFORMS: tuple[str, ...] = ("douyin", "xiaohongshu", "bilibili", "youtube_shorts")
CREATIVE_STYLES: tuple[str, ...] = ("editorial", "contrarian", "tutorial", "story")
DEFAULT_LOCAL_LLM_ENDPOINTS: tuple[str, ...] = (
    "http://127.0.0.1:8080/v1",   # Qwen4_AD-IQ3_S_ROCm_极限版 (llama-server)
    "http://127.0.0.1:1234/v1",   # LM Studio
    "http://127.0.0.1:1235/v1",   # Muse fallback llama-server
    "http://127.0.0.1:11434/v1",  # Ollama OpenAI-compatible loopback
)

PLATFORM_LIMITS: dict[str, dict[str, Any]] = {
    "douyin": {"display_name": "抖音", "title_max_chars": 55, "desc_max_chars": 300, "aspect": "9:16"},
    "xiaohongshu": {"display_name": "小红书", "title_max_chars": 20, "desc_max_chars": 600, "aspect": "9:16 / 3:4"},
    "bilibili": {"display_name": "B站", "title_max_chars": 80, "desc_max_chars": 1000, "aspect": "16:9 / 9:16"},
    "youtube_shorts": {"display_name": "YouTube Shorts", "title_max_chars": 100, "desc_max_chars": 800, "aspect": "9:16"},
}

_CANTONESE_MARKERS = ("嘅", "喺", "唔", "咗", "點樣", "點解", "睇", "講", "我哋", "大家", "其實", "真係", "即刻", "同埋", "搞掂", "穩陣")
_RISK_WORDS: tuple[tuple[str, str], ...] = (
    ("全网第一", "改成具体对比场景或实测数据"),
    ("全網第一", "改成具體對比場景或實測數據"),
    ("100%有效", "改成「实测显著提升」或具体样本表现"),
    ("绝对有效", "改成「多数场景下更稳」"),
    ("絕對有效", "改成「多數場景下更穩」"),
    ("史上最强", "改成「目前同价位/同配置高性价比方案」"),
    ("史上最強", "改成「目前同配置高性價比方案」"),
    ("国家级", "删除权威背书类禁用词"),
    ("國家級", "刪除權威背書類禁用詞"),
    ("必爆", "改成「更容易提高完播率」"),
    ("稳赚", "改成「降低试错成本」"),
    ("穩賺", "改成「降低試錯成本」"),
    ("包治", "删除医疗绝对承诺用语"),
    ("秒杀全网", "改成「效率明显优于常规做法」"),
    ("秒殺全網", "改成「效率明顯優於常規做法」"),
    ("永久有效", "改成「长期可复用」"),
    ("最牛", "改成「非常实用/效率极高」"),
)

_EMOJI_OR_MD_RE = re.compile(r"[#*`~_\[\]<>🔥✨🚀✅📌🔎💬🎬💡⚡]+")
_WHITESPACE_RE = re.compile(r"\s+")
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.IGNORECASE | re.DOTALL)
_UNCLOSED_THINK_RE = re.compile(r"<think>.*", flags=re.IGNORECASE | re.DOTALL)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;])")
_TAG_SPLIT_RE = re.compile(
    r"(?:點樣用|点样用|點樣|点样|如何用|如何|怎麼用|怎么用|怎麼|怎么|同埋|以及|並且|并且|做到|自動|自动|全程|[用同嘅的與和及靠做喺在，。！？：；、\s]+)"
)
_TITLE_PREFIX_RE = re.compile(r"^[^，。！？：；、\s]{0,4}(?:點樣用|点样用|如何用|怎麼用|怎么用|怎樣用|怎样用)")
_VALID_CAMERA_MOTIONS = ("slow_push_in", "orbital_pan", "macro_detail", "split_compare", "calm_pull_back")


def _validate_loopback_endpoint(endpoint: str) -> str:
    parsed = urllib.parse.urlparse(str(endpoint or "").strip())
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("LLM endpoint must be loopback http://127.0.0.1 or http://localhost")
    return str(endpoint).strip().rstrip("/")


def _pick_preferred_model(models: Sequence[dict[str, Any]]) -> str | None:
    """Choose the best chat model from an OpenAI `/v1/models` list, preferring Qwen4."""
    candidates: list[str] = []
    for item in models:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id or "embed" in model_id.lower():
            continue
        candidates.append(model_id)
    if not candidates:
        return None
    for preferred in ("qwen4", "qwen-4", "qwen3.6", "qwen3.5", "qwen"):
        for cid in candidates:
            if preferred in cid.lower():
                return cid
    return candidates[0]


def probe_local_chat_model(
    endpoint: str = "http://127.0.0.1:8080/v1",
    *,
    probe_timeout: float = 0.45,
) -> tuple[str | None, str]:
    """Read-only loopback probe checking LM Studio `/api/v0/models` then OpenAI `/v1/models`."""
    try:
        base_v1 = _validate_loopback_endpoint(endpoint)
    except ValueError as exc:
        return None, str(exc)

    parsed = urllib.parse.urlparse(base_v1)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # 1. Prefer LM Studio /api/v0/models so we only use an already-loaded model
    try:
        with opener.open(f"{origin}/api/v0/models", timeout=probe_timeout) as resp:
            payload = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
        models = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(models, list):
            loaded = [
                item
                for item in models
                if isinstance(item, dict)
                and str(item.get("state") or "").lower() == "loaded"
                and str(item.get("type") or "llm").lower() in {"llm", "vlm", ""}
            ]
            chosen = _pick_preferred_model(loaded)
            if chosen:
                return chosen, "loaded_v0"
            return None, "no_loaded_chat_model"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    # 2. Fallback to OpenAI-compatible /v1/models (llama-server Qwen4 ROCm, Ollama, vLLM)
    try:
        with opener.open(f"{base_v1}/models", timeout=probe_timeout) as resp:
            payload = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
        models = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(models, list):
            chosen = _pick_preferred_model(models)
            if chosen:
                return chosen, "listed_v1"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    return None, "local_llm_offline"


def _resolve_candidate_endpoints(endpoint: str) -> list[str]:
    raw = str(endpoint or "").strip()
    if raw and raw.lower() != "auto":
        return [_validate_loopback_endpoint(raw)]
    candidates: list[str] = []
    for env_key in ("MUSE_LLM_URL", "MUSE_LLAMA_CPP_URL", "MUSE_LMSTUDIO_URL"):
        env_val = str(os.environ.get(env_key) or "").strip()
        if not env_val:
            continue
        try:
            norm = _validate_loopback_endpoint(env_val)
            if not norm.endswith("/v1"):
                norm = f"{norm}/v1"
            if norm not in candidates:
                candidates.append(norm)
        except ValueError:
            continue
    for ep in DEFAULT_LOCAL_LLM_ENDPOINTS:
        if ep not in candidates:
            candidates.append(ep)
    return candidates


def discover_local_chat_model(
    endpoint: str = "auto",
    *,
    probe_timeout: float = 0.45,
) -> tuple[str, str | None, str, list[dict[str, str]]]:
    """Auto-discover an active loopback LLM, prioritizing Qwen4 ROCm (:8080) before LM Studio (:1234)."""
    try:
        candidates = _resolve_candidate_endpoints(endpoint)
    except ValueError as exc:
        return str(endpoint), None, str(exc), [{"endpoint": str(endpoint), "status": str(exc)}]

    probed: list[dict[str, str]] = []
    for ep in candidates:
        model_id, reason = probe_local_chat_model(ep, probe_timeout=probe_timeout)
        probed.append({"endpoint": ep, "status": reason, "model_id": model_id or ""})
        if model_id:
            return ep, model_id, reason, probed
    primary = candidates[0] if candidates else "http://127.0.0.1:8080/v1"
    return primary, None, "local_llm_offline", probed


def _infer_backend_kind(endpoint: str, model_id: str | None, reason: str) -> str:
    if not model_id:
        return "offline_topic_engine"
    low_m = model_id.lower()
    if "qwen4" in low_m or ":8080" in endpoint:
        return "llama_cpp_qwen4_rocm"
    if reason == "loaded_v0" or ":1234" in endpoint:
        return "lmstudio_local"
    if ":11434" in endpoint:
        return "ollama_local"
    return "local_openai_compatible"


def _clean_tts_text(text: str) -> str:
    cleaned = _EMOJI_OR_MD_RE.sub("", str(text or ""))
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def _strip_thinking_blocks(raw_text: str) -> str:
    text = _THINK_BLOCK_RE.sub("", str(raw_text or ""))
    text = _UNCLOSED_THINK_RE.sub("", text)
    return text.strip()


def _extract_topic_tags(topic: str, key_points: Sequence[str], *, is_canto: bool = True) -> list[str]:
    seed_items = [str(topic or ""), *[str(kp or "") for kp in key_points]]
    stopwords = {"攻略", "分享", "一個", "一套", "今日", "大家", "其實", "真的", "可以", "方法", "步驟", "做法", "重點", "寫", "輸出", "一个", "今天", "其实", "步骤", "重点", "输出"}
    seen: list[str] = []
    for item in seed_items:
        for seg in _TAG_SPLIT_RE.split(item):
            t = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", seg).strip()
            if len(t) < 2 or t in stopwords:
                continue
            if len(t) > 10:
                t = t[:10]
            if t not in seen:
                seen.append(t)
            if len(seen) >= 5:
                return seen
    if not seen:
        seen.append(re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(topic or ""))[:10] or ("原創分享" if is_canto else "原创分享"))
    return seen


def _smart_truncate(text: str, max_chars: int) -> str:
    """Truncate text to at most max_chars without slicing inside an ASCII word/model token."""
    raw = str(text or "").strip()
    if len(raw) <= max_chars:
        return raw
    cut = raw[:max_chars]
    # If the cut landed inside an ASCII alphanumeric token (e.g. 'Qwen4' -> 'Qw'), back up cleanly
    if raw[max_chars - 1].isascii() and raw[max_chars - 1].isalnum() and raw[max_chars].isascii() and raw[max_chars].isalnum():
        trimmed = re.sub(r"[A-Za-z0-9._-]+$", "", cut).rstrip(" -_·")
        if len(trimmed) >= max(4, max_chars // 2):
            return trimmed
    return cut.rstrip(" -_·")


def _compact_title_card(topic: str, *, max_chars: int = 14) -> str:
    primary = re.split(r"[：:]", str(topic or ""), maxsplit=1)[0].strip() or str(topic or "")
    clean = re.sub(r"[，。！？：；、,.!?:;]+", " ", primary).strip()
    joined = re.sub(r"\s+", " ", clean).strip()
    if len(joined) <= max_chars:
        return joined or "MUSE 專題實測"
    trimmed = _TITLE_PREFIX_RE.sub("", joined.replace(" ", "")).strip()
    if 4 <= len(trimmed) <= max_chars:
        return trimmed
    return _smart_truncate(joined, max_chars) or "MUSE 專題實測"


def estimate_narration_seconds(narration: str, *, language: str = "zh-HK") -> float:
    """Estimate spoken duration (seconds) including punctuation breath pauses."""
    text = _clean_tts_text(narration)
    if not text:
        return 0.0
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    chars_per_sec = 3.9 if is_canto else 4.2
    spoken_chars = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", text))
    major_pauses = len(re.findall(r"[。！？!?]", text))
    minor_pauses = len(re.findall(r"[，,、；;：:]", text))
    est = (spoken_chars / chars_per_sec) + (major_pauses * 0.32) + (minor_pauses * 0.16)
    return round(max(1.0, est), 1)


def build_visual_storyboard(
    *,
    topic: str,
    narration_script: str,
    key_points: Sequence[str],
    language: str = "zh-HK",
    target_seconds: int = 35,
) -> list[dict[str, Any]]:
    """Generate a beat-aligned 3..5 scene visual storyboard with Wan 2.1 English prompts."""
    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(narration_script) if s.strip()]
    if not raw_sentences:
        raw_sentences = [narration_script.strip()] if narration_script.strip() else [topic]

    # Merge into 3..5 cohesive beats; if <3, split the longest sentence on commas
    while len(raw_sentences) > 5:
        raw_sentences[-2] = f"{raw_sentences[-2]}{raw_sentences[-1]}"
        raw_sentences.pop()
    while len(raw_sentences) < 3:
        longest_idx = max(range(len(raw_sentences)), key=lambda i: len(raw_sentences[i]))
        clauses = [c.strip() for c in re.split(r"[，,]", raw_sentences[longest_idx]) if c.strip()]
        if len(clauses) < 2:
            break
        mid = max(1, len(clauses) // 2)
        left = "，".join(clauses[:mid])
        right = "，".join(clauses[mid:])
        raw_sentences[longest_idx : longest_idx + 1] = [left, right]

    total_est = max(float(target_seconds) * 0.6, estimate_narration_seconds(narration_script, language=language))
    weights = [max(4, len(s)) for s in raw_sentences]
    w_sum = float(sum(weights)) or 1.0

    beat_styles = [
        ("hook", "slow_push_in", "Dramatic obsidian-and-gold editorial studio opening shot, crisp shallow depth of field, high-contrast rim light, kinetic attention hook framing"),
        ("point_1", "macro_detail", "Clean modern creator desk close-up, warm key light and subtle gold accents, tactile hands-on workflow demonstration, smooth focus pull"),
        ("point_2", "split_compare", "Dynamic before-and-after editorial studio composition, balanced architectural framing, rich filmic contrast, smooth horizontal slider motion"),
        ("point_3", "orbital_pan", "Sleek precision quality-check visualization in a dark minimalist studio, crisp metallic highlights, subtle atmospheric haze, steady gimbal arc"),
        ("cta", "calm_pull_back", "Warm cinematic hero wide shot slowly pulling back to clean negative space for closing title card, refined golden backlight, 24fps filmic texture"),
    ]

    storyboard: list[dict[str, Any]] = []
    cursor = 0.0
    n_scenes = len(raw_sentences)
    topic_en_hint = re.sub(r"\s+", " ", topic)[:48]
    for idx, line in enumerate(raw_sentences):
        dur = round(total_est * (weights[idx] / w_sum), 1)
        start_sec = round(cursor, 1)
        end_sec = round(total_est if idx == n_scenes - 1 else cursor + dur, 1)
        cursor = end_sec
        style_idx = 0 if idx == 0 else (len(beat_styles) - 1 if idx == n_scenes - 1 else min(idx, len(beat_styles) - 2))
        beat, motion, visual_tpl = beat_styles[style_idx]
        if idx > 0 and idx - 1 < len(key_points) and idx < n_scenes - 1:
            overlay = _compact_title_card(key_points[idx - 1], max_chars=12)
        elif idx == 0:
            overlay = _compact_title_card(topic, max_chars=12)
        elif idx == n_scenes - 1:
            overlay = "收藏即用 · 評論區交流" if str(language).lower().startswith("zh-hk") else "收藏备用 · 评论区交流"
        else:
            overlay = _compact_title_card(line, max_chars=12)

        storyboard.append({
            "scene_id": f"scene_{idx + 1:02d}",
            "beat": beat,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "narration_line": line,
            "on_screen_overlay": overlay,
            "camera_motion": motion,
            "wan21_prompt_en": f"{visual_tpl}, visual theme inspired by '{topic_en_hint}', no text artifacts, cinematic 16:9 composition, 24fps",
        })
    return storyboard


def audit_creative_pack(
    pack: dict[str, Any],
    *,
    target_seconds: int = 35,
) -> dict[str, Any]:
    """Audit TTS cadence, duration fit, Cantonese authenticity, platform caps, and risk words."""
    narration = str(pack.get("narration_script") or "")
    language = str(pack.get("language") or "zh-HK")
    is_canto = language.strip().lower() in {"zh-hk", "yue", "cantonese"}
    est_sec = estimate_narration_seconds(narration, language=language)
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(narration) if s.strip()]
    max_sent_chars = max((len(s) for s in sentences), default=0)
    canto_hits = sum(1 for m in _CANTONESE_MARKERS if m in narration)

    # Scan narration + platform titles for restricted/exaggerated risk terms
    scan_corpus = [narration, str(pack.get("title_card") or "")]
    for pdata in (pack.get("platforms") or {}).values():
        scan_corpus.extend(pdata.get("title_candidates") or [])
    joined_corpus = "\n".join(scan_corpus)
    risk_found: list[dict[str, str]] = []
    for word, advice in _RISK_WORDS:
        if word in joined_corpus:
            risk_found.append({"term": word, "suggestion": advice})

    score = 100
    issues: list[str] = []
    suggestions: list[str] = []

    low_bound = max(12.0, float(target_seconds) * 0.62)
    high_bound = max(25.0, float(target_seconds) * 1.42)
    if est_sec < low_bound or est_sec > high_bound:
        score -= 15
        issues.append(f"预估口播时长 {est_sec}s 偏离目标 {target_seconds}s（建议区间 {low_bound:.0f}-{high_bound:.0f}s）")
        suggestions.append(f"将口播正文调整至约 {int(target_seconds * (3.6 if is_canto else 3.9))} 字左右。")

    if max_sent_chars > 38:
        score -= 10
        issues.append(f"存在过长单句（{max_sent_chars} 字），易导致 TTS 换气生硬或字幕拥挤")
        suggestions.append("将超过 28 字的长句用逗号或句号拆为短句。")

    if is_canto and canto_hits < 2:
        score -= 18
        issues.append(f"粤语口语标记偏少（仅命中 {canto_hits} 个），容易听起来像书面语")
        suggestions.append("补充自然粤语口语词（如 嘅、喺、唔、咗、點樣、即刻、同埋）。")

    if risk_found:
        score -= min(30, 15 * len(risk_found))
        terms = "、".join(r["term"] for r in risk_found)
        issues.append(f"命中平台限流/绝对化风险词：{terms}")
        suggestions.extend(r["suggestion"] for r in risk_found[:3])

    platform_violations: list[str] = []
    for pname, pdata in (pack.get("platforms") or {}).items():
        limit = int((PLATFORM_LIMITS.get(pname) or {}).get("title_max_chars", 80))
        titles = [str(t) for t in (pdata.get("title_candidates") or [])]
        for t in titles:
            if len(t) > limit:
                platform_violations.append(f"{pname} 标题超长({len(t)}/{limit})")
        if len(titles) >= 2 and len(set(titles)) < len(titles):
            platform_violations.append(f"{pname} 存在重复候选标题")
        if pname == "youtube_shorts" and "#Shorts" not in (pdata.get("hashtags") or []):
            platform_violations.append("youtube_shorts 缺少 #Shorts 标签")

    if platform_violations:
        score -= min(25, 10 * len(platform_violations))
        issues.extend(platform_violations)

    score = max(0, min(100, score))
    passed = score >= 80 and not risk_found and not platform_violations
    return {
        "score": score,
        "passed": passed,
        "target_seconds": int(target_seconds),
        "estimated_duration_seconds": est_sec,
        "narration_chars": len(narration),
        "sentence_max_chars": max_sent_chars,
        "cantonese_marker_count": canto_hits,
        "risk_words_found": risk_found,
        "issues": issues,
        "suggestions": suggestions,
    }


def _build_offline_creative_pack(
    *,
    topic: str,
    audience: str,
    style: str,
    language: str,
    platforms: Sequence[str],
    key_points: Sequence[str],
    brand_tag: str,
    target_seconds: int = 35,
) -> dict[str, Any]:
    clean_topic = str(topic or "").strip() or "本地高效創作方法"
    base_topic = re.split(r"[：:]", clean_topic, maxsplit=1)[0].strip() or clean_topic
    short_topic = _smart_truncate(base_topic, 26)
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    default_aud = "創作者同埋自媒體人" if is_canto else "创作者和自媒体人"
    clean_audience = str(audience or "").strip() or default_aud
    if not is_canto and clean_audience == "創作者同埋自媒體人":
        clean_audience = "创作者和自媒体人"
    clean_points = [_clean_tts_text(kp) for kp in key_points if _clean_tts_text(kp)]
    tags = _extract_topic_tags(clean_topic, clean_points, is_canto=is_canto)
    is_short = int(target_seconds) <= 25
    is_long = int(target_seconds) >= 50

    if is_canto:
        hooks = {
            "pain_point": f"成日覺得「{short_topic}」太花時間又難上手？其實捉住三個關鍵位就夠。",
            "contrarian": f"講起「{short_topic}」，好多人都行錯咗第一步，今日直接拆解真正有效嘅做法。",
            "result_first": f"三步搞掂「{short_topic}」，今日同{clean_audience}分享一套即刻用得著嘅實戰思路。",
        }
        hook_map = {
            "editorial": hooks["result_first"],
            "contrarian": hooks["contrarian"],
            "tutorial": hooks["pain_point"],
            "story": f"各位好！最近實測「{short_topic}」，發現只要轉一轉流程，成個效果即刻唔同晒。",
        }
        opening = hook_map.get(style, hooks["result_first"])
        if len(clean_points) >= 2:
            if style == "contrarian":
                body = (
                    f"好多人忽略咗最核心一環，其實要先搞掂{clean_points[0]}。"
                    f"跟住唔好靠人手死捱，直接落實{clean_points[1]}。"
                )
            elif style == "story":
                body = (
                    f"我之前都試過兜大圈，直到將第一步改做{clean_points[0]}，節奏即刻順晒。"
                    f"之後再配合{clean_points[1]}，成個產出明顯穩陣好多。"
                )
            else:
                body = (
                    f"第一步先定好核心目標，重點係{clean_points[0]}。"
                    f"第二步再落實執行細節，做到{clean_points[1]}。"
                )
            if len(clean_points) >= 3 and not is_short:
                body += f"最後一步靠{clean_points[2]}做覆核，穩陣又省時。"
            elif not is_short:
                body += "最後做好質檢同覆盤，每次輸出都保持穩定水準。"
        elif len(clean_points) == 1:
            body = (
                f"最關鍵嘅一步，就係圍繞{clean_points[0]}拆出清晰節奏。"
                f"由開頭抓重點、中段講證據，到結尾留行動提示，成條片自然順暢唔拖泥帶水。"
            )
        else:
            body = (
                f"圍繞「{short_topic}」，第一步先用真實場景點出問題，唔好講空泛大道理。"
                f"第二步將方法拆成兩三個具體步驟，等觀眾一睇就跟到。"
            )
        if is_long:
            body += f"再補充一個實戰細節，每次出片前都留三十秒檢查節奏同字幕斷句，完播率會穩定提升。"
        closing = "先收藏低呢套做法，留言話我知你最想試邊一步。" if is_short else "記得先收藏低呢套做法，想睇更多實戰拆解，留言話我知你最想試邊一步。"
        narration = _clean_tts_text(f"{opening}{body}{closing}")
        title_card = _compact_title_card(clean_topic)
        outro_card = f"{brand_tag[:12]} · 收藏即用實戰版"
        point_bullets = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(clean_points[:3], 1)) if clean_points else (
            f"1. 用真實場景切入「{short_topic}」核心痛點\n2. 拆成可落地的標準步驟與檢查清單\n3. 雙畫幅成片與人工複核後再發布"
        )
    else:
        hooks = {
            "pain_point": f"总觉得「{short_topic}」太耗时间又难落地？其实抓住三个核心环节就够了。",
            "contrarian": f"说起「{short_topic}」，很多人第一步就走偏了，今天直接拆解真正高效的做法。",
            "result_first": f"三步跑通「{short_topic}」，今天给{clean_audience}分享一套拿来就能用的实战思路。",
        }
        hook_map = {
            "editorial": hooks["result_first"],
            "contrarian": hooks["contrarian"],
            "tutorial": hooks["pain_point"],
            "story": f"大家好！最近实测「{short_topic}」，只要调整一下流程顺序，效率和质感立刻拉开差距。",
        }
        opening = hook_map.get(style, hooks["result_first"])
        if len(clean_points) >= 2:
            if style == "contrarian":
                body = f"常见误区是上来就堆细节，其实应先锁定{clean_points[0]}。接着别靠手动硬扛，直接落地{clean_points[1]}。"
            elif style == "story":
                body = f"以前我也反复返工，直到把起点改成{clean_points[0]}，整条链路一下子顺了。再配合{clean_points[1]}，成片稳定度肉眼可见。"
            else:
                body = f"第一步先明确目标，核心是{clean_points[0]}。第二步落细执行动作，做到{clean_points[1]}。"
            if len(clean_points) >= 3 and not is_short:
                body += f"最后用{clean_points[2]}兜底复核，省心又稳。"
        elif len(clean_points) == 1:
            body = f"最关键的一步，是围绕{clean_points[0]}拆出清晰节奏。开场抓痛点、中段给方法、结尾留互动，整条内容紧凑不拖沓。"
        else:
            body = f"围绕「{short_topic}」，先用具体场景切入痛点，再拆解清晰步骤与检查清单，减少反复返工。"
        if is_long:
            body += "最后再加一条实战建议，发布前花三十秒核对标题长度、字幕断句与音频响度，整体表现会稳很多。"
        closing = "先收藏这套方法，评论区告诉我你最想先试哪一步。" if is_short else "建议先收藏这份拆解，欢迎在评论区告诉我你最想先落地哪一步。"
        narration = _clean_tts_text(f"{opening}{body}{closing}")
        title_card = _compact_title_card(clean_topic)
        outro_card = f"{brand_tag[:12]} · 收藏即用实战版"
        point_bullets = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(clean_points[:3], 1)) if clean_points else (
            f"1. 用真实场景切入「{short_topic}」核心痛点\n2. 拆成可落地的标准步骤与检查清单\n3. 双画幅成片与人工复核后再发布"
        )

    tag_hash = " ".join(f"#{t}" for t in tags[:4])
    plat_payload: dict[str, dict[str, Any]] = {}
    for plat in platforms:
        if plat not in PLATFORM_LIMITS:
            continue
        spec = PLATFORM_LIMITS[plat]
        max_t = int(spec["title_max_chars"])
        max_d = int(spec["desc_max_chars"])
        if plat == "xiaohongshu":
            raw_titles = (
                [f"{short_topic[:14]}實戰拆解", f"3步搞掂{short_topic[:12]}", f"{short_topic[:12]}避坑清單"]
                if is_canto
                else [f"{short_topic[:14]}实战拆解", f"3步搞定{short_topic[:12]}", f"{short_topic[:12]}避坑清单"]
            )
            step_hdr = "核心步驟" if is_canto else "核心步骤"
            desc = f"{opening}\n\n{step_hdr}：\n{point_bullets}\n\n{closing}\n\n{tag_hash}"
            pinned = (
                f"整理好「{short_topic[:14]}」重點步驟，有問題直接留言交流～"
                if is_canto
                else f"整理好「{short_topic[:14]}」重点步骤，有问题直接留言交流～"
            )
        elif plat == "bilibili":
            raw_titles = (
                [
                    f"【實戰拆解】{clean_topic[:50]}：從思路到落地全流程",
                    f"唔走彎路！{clean_topic[:48]} 三步高效做法",
                    f"{clean_topic[:52]}｜給{clean_audience[:14]}的完整指南",
                ]
                if is_canto
                else [
                    f"【实战拆解】{clean_topic[:50]}：从思路到落地全流程",
                    f"少走弯路！{clean_topic[:48]} 三步高效做法",
                    f"{clean_topic[:52]}｜给{clean_audience[:14]}的完整指南",
                ]
            )
            desc = (
                f"【本期主題】{clean_topic}\n【核心看點】{opening}\n【要點整理】\n{point_bullets}\n【互動】{closing}"
                if is_canto
                else f"【本期主题】{clean_topic}\n【核心看点】{opening}\n【要点整理】\n{point_bullets}\n【互动】{closing}"
            )
            pinned = (
                f"本期整理了「{short_topic}」的實戰步驟，歡迎在評論區分享你的做法！"
                if is_canto
                else f"本期整理了「{short_topic}」的实战步骤，欢迎在评论区分享你的做法！"
            )
        elif plat == "youtube_shorts":
            raw_titles = [
                f"{clean_topic[:76]} #Shorts",
                f"3 Steps: {clean_topic[:70]} #Shorts",
                f"{clean_topic[:66]} | Practical Breakdown #Shorts",
            ]
            desc = f"{opening}\n\nKey Takeaways:\n{point_bullets}\n\n{closing}\n\n#Shorts {tag_hash}"
            pinned = f"Which step of {short_topic} would you try first? Let us know below!"
        else:  # douyin
            raw_titles = (
                [
                    f"{clean_topic[:36]}｜三步直接搞掂",
                    f"講真！{clean_topic[:34]} 捉住呢幾點就夠",
                    f"30秒睇明：{clean_topic[:36]}",
                ]
                if is_canto
                else [
                    f"{clean_topic[:36]}｜三步直接跑通",
                    f"说真的！{clean_topic[:34]} 抓住这几点就够",
                    f"30秒看懂：{clean_topic[:36]}",
                ]
            )
            desc = f"{opening}\n{point_bullets}\n{closing}\n{tag_hash}"
            pinned = (
                f"「{short_topic}」重點都放喺片尾同簡介，需要細拆邊一步評論區講！"
                if is_canto
                else f"「{short_topic}」重点都放在片尾和简介，想细拆哪一步评论区说！"
            )

        titles = [t[:max_t].strip() for t in raw_titles]
        plat_payload[plat] = {
            "platform": plat,
            "display_name": spec["display_name"],
            "recommended_aspect": spec["aspect"],
            "title_max_chars": max_t,
            "title_candidates": titles,
            "selected_title": titles[0],
            "description": desc[:max_d],
            "tags": list(tags),
            "hashtags": [f"#{t}" for t in tags[:4]] + (["#Shorts"] if plat == "youtube_shorts" else []),
            "pinned_comment": pinned[:180],
        }

    storyboard = build_visual_storyboard(
        topic=clean_topic,
        narration_script=narration,
        key_points=clean_points,
        language=language,
        target_seconds=target_seconds,
    )
    pack = {
        "topic": clean_topic,
        "audience": clean_audience,
        "style": style,
        "language": language,
        "target_seconds": int(target_seconds),
        "narration_script": narration,
        "title_card": title_card,
        "brand_tag": brand_tag,
        "outro_card": outro_card,
        "hook_variants": hooks,
        "key_points": clean_points,
        "visual_storyboard": storyboard,
        "platforms": plat_payload,
    }
    pack["quality_audit"] = audit_creative_pack(pack, target_seconds=target_seconds)
    return pack


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = _strip_thinking_blocks(raw_text)
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM response did not contain a JSON object")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM JSON root must be an object")
    return data


def _post_chat_completion(
    *,
    base_v1: str,
    payload: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{base_v1}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout_seconds) as resp:
        return json.loads(resp.read(1024 * 1024).decode("utf-8", errors="replace"))


def _request_llm_creative_pack(
    *,
    endpoint: str,
    model_id: str,
    topic: str,
    audience: str,
    style: str,
    language: str,
    platforms: Sequence[str],
    key_points: Sequence[str],
    brand_tag: str,
    timeout_seconds: float,
    target_seconds: int = 35,
    thinking_mode: str = "off",
    critic_feedback: Sequence[str] = (),
) -> dict[str, Any]:
    base_v1 = _validate_loopback_endpoint(endpoint)
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    target_chars = max(55, min(320, int(target_seconds * (3.7 if is_canto else 4.0))))
    lang_rule = (
        f"口播脚本必须使用自然地道香港粤语口语（包含如 嘅、喺、唔、咗、點樣、大家、即刻 等口语词），"
        f"总字数严格控制在 {max(45, target_chars - 25)}–{min(340, target_chars + 25)} 字（匹配约 {target_seconds} 秒视频），"
        "每句短小利落（单句不超过 24 字）、绝不夹杂 emoji、Markdown 或绝对化违禁词。"
        if is_canto
        else f"口播脚本使用自然简体中文短视频口语，总字数控制在 {max(45, target_chars - 25)}–{min(340, target_chars + 25)} 字（匹配约 {target_seconds} 秒），"
        "单句不超过 24 字、绝不夹杂繁体字、emoji、Markdown 或绝对化违禁词。"
    )
    kp_line = f"必须涵盖要点：{'；'.join(key_points)}\n" if key_points else ""
    critic_line = f"上一版质检未通过，请务必逐条修正：{'；'.join(critic_feedback)}\n" if critic_feedback else ""
    plat_list = ", ".join(platforms)
    system_prompt = (
        "你是资深短视频总编剧、分镜导演与增长运营文案总监。严格只输出一个 JSON 对象，不要输出额外解释。"
        '结构：{"narration_script":"...","title_card":"<=12字开场主标题","outro_card":"<=18字片尾落版",'
        '"hook_variants":{"pain_point":"...","contrarian":"...","result_first":"..."},'
        '"visual_storyboard":[{"beat":"hook|point_1|point_2|cta","narration_line":"...","on_screen_overlay":"<=12字叠字","camera_motion":"slow_push_in|macro_detail|split_compare|orbital_pan|calm_pull_back","wan21_prompt_en":"concise cinematic English prompt"}],'
        '"platforms":{"douyin":{"title_candidates":["...","...","..."],"description":"...","tags":["..."],"pinned_comment":"..."},'
        '"xiaohongshu":{...},"bilibili":{...},"youtube_shorts":{...}}}。'
        "小红书每个标题必须 <=20 字；抖音 <=55 字；B站 <=80 字；YouTube Shorts <=100 字且带 #Shorts；严禁使用全网第一/100%有效/最牛/必爆/稳赚等限流绝对词。"
    )
    user_prompt = (
        f"主题：{topic}\n目标受众：{audience}\n风格：{style}\n品牌角标：{brand_tag}\n"
        f"目标时长：{target_seconds} 秒\n目标平台：{plat_list}\n{kp_line}{critic_line}{lang_rule}\n请严格输出 JSON。"
    )
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.65 if not critic_feedback else 0.45,
        "max_tokens": 2400,
    }
    if thinking_mode == "off":
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    elif thinking_mode == "on":
        payload["chat_template_kwargs"] = {"enable_thinking": True}

    try:
        raw = _post_chat_completion(base_v1=base_v1, payload=payload, timeout_seconds=timeout_seconds)
    except urllib.error.HTTPError as exc:
        if "chat_template_kwargs" in payload and exc.code in {400, 422}:
            payload.pop("chat_template_kwargs", None)
            raw = _post_chat_completion(base_v1=base_v1, payload=payload, timeout_seconds=timeout_seconds)
        else:
            raise
    choices = raw.get("choices") if isinstance(raw, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ValueError("LLM returned empty choices")
    msg = (choices[0] or {}).get("message") or {}
    content = str(msg.get("content") or "")
    return _extract_json_object(content)


def _normalize_storyboard(
    raw_sb: Any,
    *,
    fallback_sb: list[dict[str, Any]],
    narration: str,
    language: str,
    target_seconds: int,
) -> list[dict[str, Any]]:
    if not isinstance(raw_sb, list) or not (3 <= len(raw_sb) <= 6):
        return fallback_sb
    total_est = max(float(target_seconds) * 0.6, estimate_narration_seconds(narration, language=language))
    step = round(total_est / len(raw_sb), 1)
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_sb):
        if not isinstance(item, dict):
            return fallback_sb
        line = _clean_tts_text(str(item.get("narration_line") or ""))
        prompt_en = str(item.get("wan21_prompt_en") or "").strip()
        if not line or len(prompt_en) < 8:
            return fallback_sb
        motion = str(item.get("camera_motion") or "").strip()
        if motion not in _VALID_CAMERA_MOTIONS:
            motion = _VALID_CAMERA_MOTIONS[idx % len(_VALID_CAMERA_MOTIONS)]
        start_sec = round(idx * step, 1)
        end_sec = round(total_est if idx == len(raw_sb) - 1 else (idx + 1) * step, 1)
        normalized.append({
            "scene_id": f"scene_{idx + 1:02d}",
            "beat": str(item.get("beat") or f"scene_{idx + 1}").strip()[:24],
            "start_sec": start_sec,
            "end_sec": end_sec,
            "narration_line": line,
            "on_screen_overlay": _clean_tts_text(str(item.get("on_screen_overlay") or ""))[:14] or _compact_title_card(line, max_chars=12),
            "camera_motion": motion,
            "wan21_prompt_en": prompt_en[:360],
        })
    return normalized


def validate_creative_pack(
    raw: dict[str, Any],
    *,
    fallback: dict[str, Any],
    language: str,
    platforms: Sequence[str],
    target_seconds: int = 35,
) -> dict[str, Any]:
    """Validate and normalize an LLM creative pack, enforcing TTS & platform constraints."""
    narration = _clean_tts_text(str(raw.get("narration_script") or ""))
    if not (30 <= len(narration) <= 460):
        raise ValueError(f"narration_script length out of bounds: {len(narration)}")
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    if is_canto and not any(m in narration for m in _CANTONESE_MARKERS):
        raise ValueError("zh-HK narration_script failed Cantonese colloquial check")

    title_card = _clean_tts_text(str(raw.get("title_card") or ""))[:16] or fallback["title_card"]
    outro_card = _clean_tts_text(str(raw.get("outro_card") or ""))[:24] or fallback["outro_card"]
    hooks_raw = raw.get("hook_variants") if isinstance(raw.get("hook_variants"), dict) else {}
    hooks = {
        k: (_clean_tts_text(str(hooks_raw.get(k) or ""))[:90] or fallback["hook_variants"][k])
        for k in ("pain_point", "contrarian", "result_first")
    }

    raw_plats = raw.get("platforms") if isinstance(raw.get("platforms"), dict) else {}
    norm_plats: dict[str, dict[str, Any]] = {}
    for plat in platforms:
        if plat not in PLATFORM_LIMITS:
            continue
        spec = PLATFORM_LIMITS[plat]
        max_t = int(spec["title_max_chars"])
        max_d = int(spec["desc_max_chars"])
        fb = fallback["platforms"][plat]
        item = raw_plats.get(plat) if isinstance(raw_plats.get(plat), dict) else {}
        cand_raw = item.get("title_candidates") if isinstance(item.get("title_candidates"), list) else []
        titles = [str(t).strip()[:max_t] for t in cand_raw if str(t or "").strip()][:3]
        if not titles:
            titles = list(fb["title_candidates"])
        desc = str(item.get("description") or "").strip()[:max_d] or fb["description"]
        tags_raw = item.get("tags") if isinstance(item.get("tags"), list) else []
        tags = [str(t).strip().lstrip("#")[:16] for t in tags_raw if str(t or "").strip()][:6] or list(fb["tags"])
        hashtags = [f"#{t}" for t in tags[:4]]
        if plat == "youtube_shorts" and "#Shorts" not in hashtags:
            hashtags.insert(0, "#Shorts")
        pinned = str(item.get("pinned_comment") or "").strip()[:180] or fb["pinned_comment"]
        norm_plats[plat] = {
            "platform": plat,
            "display_name": spec["display_name"],
            "recommended_aspect": spec["aspect"],
            "title_max_chars": max_t,
            "title_candidates": titles,
            "selected_title": titles[0],
            "description": desc,
            "tags": tags,
            "hashtags": hashtags,
            "pinned_comment": pinned,
        }

    fallback_sb = build_visual_storyboard(
        topic=str(fallback.get("topic") or ""),
        narration_script=narration,
        key_points=fallback.get("key_points") or (),
        language=language,
        target_seconds=target_seconds,
    )
    storyboard = _normalize_storyboard(
        raw.get("visual_storyboard"),
        fallback_sb=fallback_sb,
        narration=narration,
        language=language,
        target_seconds=target_seconds,
    )
    result = {
        **fallback,
        "target_seconds": int(target_seconds),
        "narration_script": narration,
        "title_card": title_card,
        "outro_card": outro_card,
        "hook_variants": hooks,
        "visual_storyboard": storyboard,
        "platforms": norm_plats,
    }
    result["quality_audit"] = audit_creative_pack(result, target_seconds=target_seconds)
    return result


def compose_autonomous_creative_pack(
    topic: str,
    *,
    audience: str = "創作者同埋自媒體人",
    style: str = "editorial",
    language: str = "zh-HK",
    platforms: Sequence[str] = DEFAULT_PLATFORMS,
    key_points: Sequence[str] = (),
    brand_tag: str = "MUSE STUDIO",
    target_seconds: int = 35,
    llm_endpoint: str = "auto",
    thinking_mode: str = "off",
    llm_timeout_seconds: float = 60.0,
    enable_critic_rewrite: bool = True,
) -> dict[str, Any]:
    """Autonomously generate narration script, storyboard, title/outro cards, hooks, and 4-platform copy."""
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        raise ValueError("topic must not be empty")
    eff_style = style if style in CREATIVE_STYLES else "editorial"
    eff_platforms = [p for p in platforms if p in PLATFORM_LIMITS] or list(DEFAULT_PLATFORMS)
    eff_seconds = max(15, min(120, int(target_seconds or 35)))

    fallback = _build_offline_creative_pack(
        topic=clean_topic,
        audience=audience,
        style=eff_style,
        language=language,
        platforms=eff_platforms,
        key_points=key_points,
        brand_tag=brand_tag,
        target_seconds=eff_seconds,
    )

    resolved_ep, model_id, probe_reason, probed_endpoints = discover_local_chat_model(
        llm_endpoint,
        probe_timeout=0.45,
    )
    if not model_id:
        return {
            **fallback,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "offline_topic_engine",
                "backend_kind": "offline_topic_engine",
                "reason": probe_reason,
                "endpoint": resolved_ep,
                "model_id": None,
                "thinking_mode": thinking_mode,
                "probed_endpoints": probed_endpoints,
                "critic_rewrite_attempted": False,
                "critic_rewrite_improved": False,
            },
        }

    backend_kind = _infer_backend_kind(resolved_ep, model_id, probe_reason)
    try:
        raw = _request_llm_creative_pack(
            endpoint=resolved_ep,
            model_id=model_id,
            topic=clean_topic,
            audience=audience,
            style=eff_style,
            language=language,
            platforms=eff_platforms,
            key_points=key_points,
            brand_tag=brand_tag,
            timeout_seconds=max(1.0, float(llm_timeout_seconds)),
            target_seconds=eff_seconds,
            thinking_mode=thinking_mode,
        )
        validated = validate_creative_pack(
            raw,
            fallback=fallback,
            language=language,
            platforms=eff_platforms,
            target_seconds=eff_seconds,
        )
        rewrite_attempted = False
        rewrite_improved = False
        audit = validated.get("quality_audit") or {}
        if enable_critic_rewrite and not audit.get("passed", True) and audit.get("issues"):
            rewrite_attempted = True
            try:
                raw_v2 = _request_llm_creative_pack(
                    endpoint=resolved_ep,
                    model_id=model_id,
                    topic=clean_topic,
                    audience=audience,
                    style=eff_style,
                    language=language,
                    platforms=eff_platforms,
                    key_points=key_points,
                    brand_tag=brand_tag,
                    timeout_seconds=max(1.0, float(llm_timeout_seconds)),
                    target_seconds=eff_seconds,
                    thinking_mode=thinking_mode,
                    critic_feedback=audit["issues"],
                )
                validated_v2 = validate_creative_pack(
                    raw_v2,
                    fallback=fallback,
                    language=language,
                    platforms=eff_platforms,
                    target_seconds=eff_seconds,
                )
                if (validated_v2.get("quality_audit") or {}).get("score", 0) >= audit.get("score", 0):
                    validated = validated_v2
                    rewrite_improved = True
            except Exception as exc:
                record_suppressed_error("cantonese_copy_director.compose_autonomous_creative_pack", exc)

        return {
            **validated,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "local_llm",
                "backend_kind": backend_kind,
                "reason": "ok",
                "endpoint": resolved_ep,
                "model_id": model_id,
                "thinking_mode": thinking_mode,
                "probed_endpoints": probed_endpoints,
                "critic_rewrite_attempted": rewrite_attempted,
                "critic_rewrite_improved": rewrite_improved,
            },
        }
    except Exception as exc:
        return {
            **fallback,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "offline_topic_engine",
                "backend_kind": "offline_topic_engine",
                "reason": f"llm_fallback:{type(exc).__name__}:{str(exc)[:140]}",
                "endpoint": resolved_ep,
                "model_id": model_id,
                "thinking_mode": thinking_mode,
                "probed_endpoints": probed_endpoints,
                "critic_rewrite_attempted": False,
                "critic_rewrite_improved": False,
            },
        }


def render_copy_kit_markdown(pack: dict[str, Any]) -> str:
    """Render a ready-to-copy Markdown brief with quality audit, copy kits, and Wan 2.1 storyboard."""
    gen = pack.get("generation") or {}
    audit = pack.get("quality_audit") or {}
    risk_list = audit.get("risk_words_found") or []
    risk_text = "未发现限流绝对词" if not risk_list else "、".join(r.get("term", "") for r in risk_list)
    lines = [
        f"# 自主创作脚本与多平台文案包：{pack.get('topic', '')}",
        "",
        f"- **生成来源**：`{gen.get('source', 'unknown')}`（后端：`{gen.get('backend_kind', '')}` / 模型：`{gen.get('model_id') or '离线引擎'}` / 端点：`{gen.get('endpoint', '')}` / 说明：`{gen.get('reason', '')}`）",
        f"- **语言 / 风格 / 受众**：`{pack.get('language')}` / `{pack.get('style')}` / {pack.get('audience')}",
        f"- **质量门禁自检**：`{audit.get('score', '-')}/100`（{'通过' if audit.get('passed') else '待人工微调'}）｜预估口播 `{audit.get('estimated_duration_seconds', '-')}s`（目标 `{audit.get('target_seconds', 35)}s`）｜违禁词检查：{risk_text}",
        f"- **片头主标题卡**：`{pack.get('title_card')}`（角标：`{pack.get('brand_tag')}`）",
        f"- **片尾落版卡**：`{pack.get('outro_card')}`",
        "",
        "## 一、口播成稿（可直接送入 48 kHz 粤语 TTS）",
        "",
        str(pack.get("narration_script") or ""),
        "",
        "## 二、黄金前 3 秒开场 Hook 备选",
        "",
    ]
    for label, key in [("痛点切入", "pain_point"), ("反常识切入", "contrarian"), ("结果前置", "result_first")]:
        val = (pack.get("hook_variants") or {}).get(key)
        if val:
            lines.append(f"- **{label}**：{val}")
    lines.extend(["", "## 三、多平台发布标题与文案（草稿，需人工复核发布）", ""])
    for plat_data in (pack.get("platforms") or {}).values():
        lines.append(f"### {plat_data.get('display_name')}（建议画幅 {plat_data.get('recommended_aspect')}，标题上限 {plat_data.get('title_max_chars')} 字）")
        lines.append("")
        lines.append("- **候选标题**：")
        for idx, t in enumerate(plat_data.get("title_candidates") or [], 1):
            lines.append(f"  {idx}. {t}")
        lines.append(f"- **简介正文**：\n\n{plat_data.get('description', '')}\n")
        lines.append(f"- **推荐标签**：{' '.join(plat_data.get('hashtags') or [])}")
        lines.append(f"- **置顶评论**：{plat_data.get('pinned_comment', '')}")
        lines.append("")
    storyboard = pack.get("visual_storyboard") or []
    if storyboard:
        lines.extend([
            "## 四、时间轴分镜与 Wan 2.1 视觉提示词",
            "",
            "| 镜号 | 时间轴 | 画面叠字 | 运镜 | 口播对应句 | Wan 2.1 画面提示词 (EN) |",
            "|---|---|---|---|---|---|",
        ])
        for sc in storyboard:
            lines.append(
                f"| `{sc.get('scene_id')}` | {sc.get('start_sec')}s–{sc.get('end_sec')}s | {sc.get('on_screen_overlay')} | `{sc.get('camera_motion')}` | {sc.get('narration_line')} | {sc.get('wan21_prompt_en')} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_creative_pack_artifacts(pack: dict[str, Any], output_dir: str | Path) -> dict[str, Any]:
    """Persist `creative_pack.json` and `COPY_KIT.md` into `output_dir` with SHA-256 hashes."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "creative_pack.json"
    md_path = out / "COPY_KIT.md"
    json_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_copy_kit_markdown(pack), encoding="utf-8")
    return {
        "creative_pack_json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        "copy_kit_md": {"file": md_path.name, "sha256": _sha256_file(md_path)},
    }


def register_creative_cli_args(parser: Any, text_group: Any) -> None:
    """Register autonomous topic/copy CLI arguments on a composer ArgumentParser."""
    text_group.add_argument(
        "--topic",
        help="Topic for autonomous script, storyboard, title/outro cards, and 4-platform copy generation",
    )
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Target audience when using --topic")
    parser.add_argument(
        "--creative-style",
        choices=CREATIVE_STYLES,
        default="editorial",
        help="Autonomous script style when using --topic",
    )
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Creative script language (default: zh-HK)")
    parser.add_argument("--target-seconds", type=int, default=35, help="Target voiceover duration in seconds (default: 35)")
    parser.add_argument("--key-point", action="append", default=[], help="Key point to weave into autonomous script (repeatable)")
    parser.add_argument(
        "--llm-endpoint",
        default="auto",
        help="Loopback local LLM endpoint or 'auto' (prioritizes Qwen4 ROCm 127.0.0.1:8080/v1 -> LM Studio :1234 -> :1235 -> :11434)",
    )
    parser.add_argument("--thinking", choices=("off", "on", "auto"), default="off", help="Qwen4 thinking mode toggle for structured JSON (default: off)")
    parser.add_argument("--copy-only", action="store_true", help="With --topic, generate creative_pack.json and COPY_KIT.md without rendering video")


def resolve_cli_creative_inputs(args: Any) -> tuple[str, str | None, str | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve narration text, title/outro cards, and optional creative pack from parsed CLI args."""
    if getattr(args, "topic", None):
        pack = compose_autonomous_creative_pack(
            args.topic,
            audience=args.audience,
            style=args.creative_style,
            language=getattr(args, "language", "zh-HK"),
            key_points=args.key_point,
            brand_tag=args.brand_tag,
            target_seconds=getattr(args, "target_seconds", 35),
            llm_endpoint=args.llm_endpoint,
            thinking_mode=getattr(args, "thinking", "off"),
        )
        artifacts = write_creative_pack_artifacts(pack, args.output_dir)
        narration = str(pack["narration_script"]).strip()
        title_card = args.title_card or pack.get("title_card")
        outro_card = args.outro_card or pack.get("outro_card")
        return narration, title_card, outro_card, pack, artifacts
    if getattr(args, "text_file", None):
        narration = Path(args.text_file).read_text(encoding="utf-8").strip()
    else:
        narration = str(args.text).strip()
    return narration, args.title_card, args.outro_card, None, None


def main(argv: Sequence[str] | None = None) -> int:
    """Standalone CLI for single-topic autonomous creative generation (for batch/--angles use muse.creative_batch_factory)."""
    parser = argparse.ArgumentParser(
        prog="muse copy-director",
        description="Autonomous Cantonese/Mandarin script, Wan 2.1 storyboard, and 4-platform copy generator (Qwen4 ROCm :8080 auto-discovery).",
    )
    parser.add_argument("--topic", required=True, help="Topic to generate")
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Target audience")
    parser.add_argument("--creative-style", choices=CREATIVE_STYLES, default="editorial", help="Creative style")
    parser.add_argument("--language", choices=("zh-HK", "zh-CN"), default="zh-HK", help="Output language (default: zh-HK)")
    parser.add_argument("--target-seconds", type=int, default=35, help="Target voiceover duration in seconds (default: 35)")
    parser.add_argument("--key-point", action="append", default=[], help="Key point (repeatable)")
    parser.add_argument("--brand-tag", default="MUSE STUDIO", help="Brand tag on title/outro cards")
    parser.add_argument("--llm-endpoint", default="auto", help="Loopback endpoint or 'auto' (default: auto, Qwen4 :8080 first)")
    parser.add_argument("--thinking", choices=("off", "on", "auto"), default="off", help="Qwen4 thinking mode toggle (default: off)")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    args = parser.parse_args(list(argv) if argv is not None else None)
    pack = compose_autonomous_creative_pack(
        args.topic,
        audience=args.audience,
        style=args.creative_style,
        language=args.language,
        key_points=args.key_point,
        brand_tag=args.brand_tag,
        target_seconds=args.target_seconds,
        llm_endpoint=args.llm_endpoint,
        thinking_mode=args.thinking,
    )
    artifacts = write_creative_pack_artifacts(pack, args.output_dir)
    print(json.dumps({"creative_pack": pack, "artifacts": artifacts}, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
