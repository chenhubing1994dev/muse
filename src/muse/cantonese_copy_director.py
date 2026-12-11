"""Autonomous Cantonese/Mandarin script, title-card, and multi-platform copy director.

Supports two execution modes with strict loopback-only safety and zero remote API calls:
1. Local LLM Director: probes an already-loaded loopback OpenAI-compatible server
   (LM Studio `/api/v0/models` or `/v1/models`, 0.5s timeout, never triggers cold loads)
   and generates a validated JSON creative pack (narration script, title/outro cards,
   3 A/B hooks, and 4 platform-tailored copy kits).
2. Topic-Aware Offline Creative Engine: deterministic, zero-boilerplate fallback that
   adapts voiceover cadence, Cantonese colloquial phrasing, title/outro cards, and
   platform-compliant copy directly to the topic, audience, style, and key points.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file

DEFAULT_PLATFORMS: tuple[str, ...] = ("douyin", "xiaohongshu", "bilibili", "youtube_shorts")
CREATIVE_STYLES: tuple[str, ...] = ("editorial", "contrarian", "tutorial", "story")

PLATFORM_LIMITS: dict[str, dict[str, Any]] = {
    "douyin": {"display_name": "抖音", "title_max_chars": 55, "desc_max_chars": 300, "aspect": "9:16"},
    "xiaohongshu": {"display_name": "小红书", "title_max_chars": 20, "desc_max_chars": 600, "aspect": "9:16 / 3:4"},
    "bilibili": {"display_name": "B站", "title_max_chars": 80, "desc_max_chars": 1000, "aspect": "16:9 / 9:16"},
    "youtube_shorts": {"display_name": "YouTube Shorts", "title_max_chars": 100, "desc_max_chars": 800, "aspect": "9:16"},
}

_CANTONESE_MARKERS = ("嘅", "喺", "唔", "咗", "點樣", "點解", "睇", "講", "我哋", "大家", "其實", "真係", "即刻", "同埋")
_EMOJI_OR_MD_RE = re.compile(r"[#*`~_\[\]<>🔥✨🚀✅📌🔎💬🎬💡⚡]+")
_WHITESPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,6}")


def _validate_loopback_endpoint(endpoint: str) -> str:
    parsed = urllib.parse.urlparse(str(endpoint or "").strip())
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("LLM endpoint must be loopback http://127.0.0.1 or http://localhost")
    return str(endpoint).strip().rstrip("/")


def probe_local_chat_model(
    endpoint: str = "http://127.0.0.1:1234/v1",
    *,
    probe_timeout: float = 0.5,
) -> tuple[str | None, str]:
    """Read-only loopback probe checking LM Studio `/api/v0/models` then `/v1/models`."""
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
            for item in models:
                if not isinstance(item, dict):
                    continue
                if str(item.get("state") or "").lower() != "loaded":
                    continue
                if str(item.get("type") or "llm").lower() not in {"llm", "vlm", ""}:
                    continue
                model_id = str(item.get("id") or "").strip()
                if model_id:
                    return model_id, "loaded_v0"
            return None, "no_loaded_chat_model"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    # 2. Fallback to OpenAI-compatible /v1/models (Ollama, llama.cpp, vLLM, etc.)
    try:
        with opener.open(f"{base_v1}/models", timeout=probe_timeout) as resp:
            payload = json.loads(resp.read(256 * 1024).decode("utf-8", errors="replace"))
        models = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(models, list):
            for item in models:
                if isinstance(item, dict):
                    model_id = str(item.get("id") or "").strip()
                    if model_id and "embed" not in model_id.lower():
                        return model_id, "listed_v1"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    return None, "local_llm_offline"


def _clean_tts_text(text: str) -> str:
    cleaned = _EMOJI_OR_MD_RE.sub("", str(text or ""))
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


_TAG_SPLIT_RE = re.compile(
    r"(?:點樣用|点样用|點樣|点样|如何用|如何|怎麼用|怎么用|怎麼|怎么|同埋|以及|並且|并且|做到|自動|自动|全程|[用同嘅的與和及靠做喺在，。！？：；、\s]+)"
)
_TITLE_PREFIX_RE = re.compile(r"^[^，。！？：；、\s]{0,4}(?:點樣用|点样用|如何用|怎麼用|怎么用|怎樣用|怎样用)")


def _extract_topic_tags(topic: str, key_points: Sequence[str]) -> list[str]:
    seed_items = [str(topic or ""), *[str(kp or "") for kp in key_points]]
    stopwords = {"攻略", "分享", "一個", "一套", "今日", "大家", "其實", "真的", "可以", "方法", "步驟", "做法", "重點", "寫", "輸出"}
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
        seen.append(re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(topic or ""))[:10] or "原創分享")
    return seen


def _compact_title_card(topic: str, *, max_chars: int = 14) -> str:
    clean = re.sub(r"[，。！？：；、,.!?:;]+", " ", str(topic or "")).strip()
    joined = "".join(clean.split())
    if len(joined) <= max_chars:
        return joined or "MUSE 專題實測"
    trimmed = _TITLE_PREFIX_RE.sub("", joined).strip()
    if 4 <= len(trimmed) <= max_chars:
        return trimmed
    return joined[:max_chars].strip() or "MUSE 專題實測"


def _build_offline_creative_pack(
    *,
    topic: str,
    audience: str,
    style: str,
    language: str,
    platforms: Sequence[str],
    key_points: Sequence[str],
    brand_tag: str,
) -> dict[str, Any]:
    clean_topic = str(topic or "").strip() or "本地高效創作方法"
    short_topic = clean_topic[:18]
    clean_audience = str(audience or "").strip() or "創作者同埋自媒體人"
    clean_points = [_clean_tts_text(kp) for kp in key_points if _clean_tts_text(kp)]
    tags = _extract_topic_tags(clean_topic, clean_points)
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}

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
            body = (
                f"第一步先定好核心目標，重點係{clean_points[0]}。"
                f"第二步再落實執行細節，做到{clean_points[1]}。"
            )
            if len(clean_points) >= 3:
                body += f"最後一步靠{clean_points[2]}做覆核，穩陣又省時。"
            else:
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
        closing = "記得先收藏低呢套做法，想睇更多實戰拆解，留言話我知你最想試邊一步。"
        narration = _clean_tts_text(f"{opening}{body}{closing}")
        title_card = _compact_title_card(clean_topic)
        outro_card = f"{brand_tag[:12]} · 收藏即用實戰版"
    else:
        hooks = {
            "pain_point": f"总觉得「{short_topic}」太耗时间又难落地？其实抓住三个核心环节就够了。",
            "contrarian": f"说起「{short_topic}」，很多人第一步就走偏了，今天直接拆解真正高效的做法。",
            "result_first": f"三步跑通「{short_topic}」，今天给{clean_audience}分享一套拿来就能用的实战思路。",
        }
        opening = hooks.get("contrarian" if style == "contrarian" else "result_first", hooks["result_first"])
        if clean_points:
            body = "；".join(clean_points[:3]) + "。把流程拆成可复用的标准动作，效率和质感都会立刻提升。"
        else:
            body = f"围绕「{short_topic}」，先用具体场景切入痛点，再拆解清晰步骤与检查清单，减少反复返工。"
        closing = "建议先收藏这份拆解，欢迎在评论区告诉我你最想先落地哪一步。"
        narration = _clean_tts_text(f"{opening}{body}{closing}")
        title_card = _compact_title_card(clean_topic)
        outro_card = f"{brand_tag[:12]} · 收藏即用实战版"

    point_bullets = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(clean_points[:3], 1)) if clean_points else (
        f"1. 用真實場景切入「{short_topic}」核心痛點\n2. 拆成可落地的標準步驟與檢查清單\n3. 雙畫幅成片與人工複核後再發布"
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
            raw_titles = [
                f"{short_topic[:14]}實戰拆解",
                f"3步搞掂{short_topic[:12]}",
                f"{short_topic[:12]}避坑清單",
            ]
            desc = f"{opening}\n\n核心步驟：\n{point_bullets}\n\n{closing}\n\n{tag_hash}"
            pinned = f"整理好「{short_topic[:14]}」重點步驟，有問題直接留言交流～"
        elif plat == "bilibili":
            raw_titles = [
                f"【實戰拆解】{clean_topic[:50]}：從思路到落地全流程",
                f"唔走彎路！{clean_topic[:48]} 三步高效做法",
                f"{clean_topic[:52]}｜給{clean_audience[:14]}的完整指南",
            ]
            desc = f"【本期主題】{clean_topic}\n【核心看點】{opening}\n【要點整理】\n{point_bullets}\n【互動】{closing}"
            pinned = f"本期整理了「{short_topic}」的實戰步驟，歡迎在評論區分享你的做法！"
        elif plat == "youtube_shorts":
            raw_titles = [
                f"{clean_topic[:76]} #Shorts",
                f"3 Steps: {clean_topic[:70]} #Shorts",
                f"{clean_topic[:66]} | Practical Breakdown #Shorts",
            ]
            desc = f"{opening}\n\nKey Takeaways:\n{point_bullets}\n\n{closing}\n\n#Shorts {tag_hash}"
            pinned = f"Which step of {short_topic} would you try first? Let us know below!"
        else:  # douyin
            raw_titles = [
                f"{clean_topic[:36]}｜三步直接搞掂",
                f"講真！{clean_topic[:34]} 捉住呢幾點就夠",
                f"30秒睇明：{clean_topic[:36]}",
            ]
            desc = f"{opening}\n{point_bullets}\n{closing}\n{tag_hash}"
            pinned = f"「{short_topic}」重點都放喺片尾同簡介，需要細拆邊一步評論區講！"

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

    return {
        "topic": clean_topic,
        "audience": clean_audience,
        "style": style,
        "language": language,
        "narration_script": narration,
        "title_card": title_card,
        "brand_tag": brand_tag,
        "outro_card": outro_card,
        "hook_variants": hooks,
        "key_points": clean_points,
        "platforms": plat_payload,
    }


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = str(raw_text or "").strip()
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
) -> dict[str, Any]:
    base_v1 = _validate_loopback_endpoint(endpoint)
    is_canto = str(language or "zh-HK").strip().lower() in {"zh-hk", "yue", "cantonese"}
    lang_rule = (
        "口播脚本必须使用自然地道香港粤语口语（包含如 嘅、喺、唔、咗、點樣、大家、即刻 等口语词），"
        "总字数控制在 75–150 字，短句自然断句、绝不夹杂 emoji 或 Markdown 符号，适合直接送入粤语 TTS 朗读。"
        if is_canto
        else "口播脚本使用自然中文短视频口语，总字数 75–150 字，短句利落、无 emoji 或 Markdown。"
    )
    kp_line = f"必须涵盖要点：{'；'.join(key_points)}\n" if key_points else ""
    plat_list = ", ".join(platforms)
    system_prompt = (
        "你是资深短视频总编剧与增长运营文案总监。严格只输出一个 JSON 对象，不要输出额外解释。"
        '结构：{"narration_script":"...","title_card":"<=12字开场主标题","outro_card":"<=18字片尾落版",'
        '"hook_variants":{"pain_point":"...","contrarian":"...","result_first":"..."},'
        '"platforms":{"douyin":{"title_candidates":["...","...","..."],"description":"...","tags":["..."],"pinned_comment":"..."},'
        '"xiaohongshu":{...},"bilibili":{...},"youtube_shorts":{...}}}。'
        "小红书每个标题必须 <=20 字；抖音 <=55 字；B站 <=80 字；YouTube Shorts <=100 字。"
    )
    user_prompt = (
        f"主题：{topic}\n目标受众：{audience}\n风格：{style}\n品牌角标：{brand_tag}\n"
        f"目标平台：{plat_list}\n{kp_line}{lang_rule}\n请严格输出 JSON。"
    )
    body = json.dumps({
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.65,
        "max_tokens": 1600,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_v1}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout_seconds) as resp:
        raw = json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))
    choices = raw.get("choices") if isinstance(raw, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ValueError("LLM returned empty choices")
    content = str(((choices[0] or {}).get("message") or {}).get("content") or "")
    return _extract_json_object(content)


def validate_creative_pack(
    raw: dict[str, Any],
    *,
    fallback: dict[str, Any],
    language: str,
    platforms: Sequence[str],
) -> dict[str, Any]:
    """Validate and normalize an LLM creative pack, enforcing TTS & platform constraints."""
    narration = _clean_tts_text(str(raw.get("narration_script") or ""))
    if not (30 <= len(narration) <= 320):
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

    return {
        **fallback,
        "narration_script": narration,
        "title_card": title_card,
        "outro_card": outro_card,
        "hook_variants": hooks,
        "platforms": norm_plats,
    }


def compose_autonomous_creative_pack(
    topic: str,
    *,
    audience: str = "創作者同埋自媒體人",
    style: str = "editorial",
    language: str = "zh-HK",
    platforms: Sequence[str] = DEFAULT_PLATFORMS,
    key_points: Sequence[str] = (),
    brand_tag: str = "MUSE STUDIO",
    llm_endpoint: str = "http://127.0.0.1:1234/v1",
    llm_timeout_seconds: float = 35.0,
) -> dict[str, Any]:
    """Autonomously generate narration script, video title/outro cards, hooks, and 4-platform copy."""
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        raise ValueError("topic must not be empty")
    eff_style = style if style in CREATIVE_STYLES else "editorial"
    eff_platforms = [p for p in platforms if p in PLATFORM_LIMITS] or list(DEFAULT_PLATFORMS)

    fallback = _build_offline_creative_pack(
        topic=clean_topic,
        audience=audience,
        style=eff_style,
        language=language,
        platforms=eff_platforms,
        key_points=key_points,
        brand_tag=brand_tag,
    )

    model_id, probe_reason = probe_local_chat_model(llm_endpoint, probe_timeout=0.5)
    if not model_id:
        return {
            **fallback,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "offline_topic_engine",
                "reason": probe_reason,
                "endpoint": llm_endpoint,
                "model_id": None,
            },
        }

    try:
        raw = _request_llm_creative_pack(
            endpoint=llm_endpoint,
            model_id=model_id,
            topic=clean_topic,
            audience=audience,
            style=eff_style,
            language=language,
            platforms=eff_platforms,
            key_points=key_points,
            brand_tag=brand_tag,
            timeout_seconds=max(1.0, float(llm_timeout_seconds)),
        )
        validated = validate_creative_pack(
            raw,
            fallback=fallback,
            language=language,
            platforms=eff_platforms,
        )
        return {
            **validated,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "local_llm",
                "reason": "ok",
                "endpoint": llm_endpoint,
                "model_id": model_id,
            },
        }
    except Exception as exc:
        return {
            **fallback,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generation": {
                "source": "offline_topic_engine",
                "reason": f"llm_fallback:{type(exc).__name__}:{str(exc)[:140]}",
                "endpoint": llm_endpoint,
                "model_id": model_id,
            },
        }


def render_copy_kit_markdown(pack: dict[str, Any]) -> str:
    """Render a ready-to-copy Markdown brief for human review and manual platform posting."""
    gen = pack.get("generation") or {}
    lines = [
        f"# 自主创作脚本与多平台文案包：{pack.get('topic', '')}",
        "",
        f"- **生成来源**：`{gen.get('source', 'unknown')}`（模型：`{gen.get('model_id') or '离线引擎'}` / 说明：`{gen.get('reason', '')}`）",
        f"- **语言 / 风格 / 受众**：`{pack.get('language')}` / `{pack.get('style')}` / {pack.get('audience')}",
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
        help="Topic for autonomous Cantonese script, title/outro cards, and 4-platform copy generation",
    )
    parser.add_argument("--audience", default="創作者同埋自媒體人", help="Target audience when using --topic")
    parser.add_argument(
        "--creative-style",
        choices=("editorial", "contrarian", "tutorial", "story"),
        default="editorial",
        help="Autonomous script style when using --topic",
    )
    parser.add_argument("--key-point", action="append", default=[], help="Key point to weave into autonomous script (repeatable)")
    parser.add_argument("--llm-endpoint", default="http://127.0.0.1:1234/v1", help="Loopback local LLM endpoint for autonomous copy generation")
    parser.add_argument("--copy-only", action="store_true", help="With --topic, generate creative_pack.json and COPY_KIT.md without rendering video")


def resolve_cli_creative_inputs(args: Any) -> tuple[str, str | None, str | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve narration text, title/outro cards, and optional creative pack from parsed CLI args."""
    if getattr(args, "topic", None):
        pack = compose_autonomous_creative_pack(
            args.topic,
            audience=args.audience,
            style=args.creative_style,
            key_points=args.key_point,
            brand_tag=args.brand_tag,
            llm_endpoint=args.llm_endpoint,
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
