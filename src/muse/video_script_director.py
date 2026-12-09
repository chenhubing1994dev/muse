"""Local LLM Dynamic Script Director with strict JSON validation and deterministic fallback.

Probes local LM Studio (loopback-only, 0.5s timeout) strictly for an already-loaded
chat model so it never blocks on cold model loading. When ready, generates a
high-retention 3..6 scene short-video storyboard (Golden 3s Hook -> structured
breakdowns with highlight keywords -> closing CTA). On any offline, timeout, or
schema validation failure, degrades seamlessly to deterministic templates.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

_VALID_CAMERA_MOVES = frozenset({"zoom_in", "zoom_out", "pan_left", "pan_right", "drift_up"})
_DEFAULT_ACCENTS = ("#D4A359", "#3FA88C", "#5E8BFF", "#E07A5F", "#9B7EDE", "#38BDF8")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_CANTONESE_MARKERS = ("嘅", "喺", "唔", "咗", "點解", "睇", "講", "我哋", "大家", "其實", "真係", "好")


def _validate_loopback_endpoint(endpoint: str) -> str:
    parsed = urllib.parse.urlparse(str(endpoint or "").strip())
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("LLM script director endpoint must be loopback http://127.0.0.1 or http://localhost")
    return str(endpoint).strip().rstrip("/")


def probe_loaded_local_chat_model(
    endpoint: str = "http://127.0.0.1:1234/v1",
    *,
    probe_timeout: float = 0.5,
) -> tuple[str | None, str]:
    """Read-only 0.5s loopback probe for an already-loaded LM Studio chat model.

    Never triggers model loading. Returns ``(model_id, status_reason)``.
    """
    try:
        base_v1 = _validate_loopback_endpoint(endpoint)
    except ValueError as exc:
        return None, str(exc)

    parsed = urllib.parse.urlparse(base_v1)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # Prefer LM Studio /api/v0/models because it explicitly reports state=="loaded"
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
                mtype = str(item.get("type") or "llm").lower()
                if mtype not in {"llm", "vlm", ""}:
                    continue
                model_id = str(item.get("id") or "").strip()
                if model_id:
                    return model_id, "loaded_v0"
            return None, "no_loaded_chat_model"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        pass

    return None, "lm_studio_offline_or_unloaded"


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


def _validate_director_scenes(
    payload: dict[str, Any],
    *,
    topic: str,
    language: str,
    min_scenes: int = 3,
    max_scenes: int = 6,
) -> list[dict[str, Any]]:
    raw_scenes = payload.get("scenes")
    if not isinstance(raw_scenes, list) or not (min_scenes <= len(raw_scenes) <= max_scenes):
        raise ValueError(f"director scenes must be a list of {min_scenes}..{max_scenes} items")

    validated: list[dict[str, Any]] = []
    lang_norm = str(language or "zh-HK").strip().lower()
    all_narration = ""

    for idx, item in enumerate(raw_scenes, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"scene {idx} must be an object")
        title = str(item.get("title") or "").strip()
        narration = str(item.get("narration") or "").strip()
        visual_prompt = str(item.get("visual_prompt") or "").strip()
        if not (2 <= len(title) <= 48):
            raise ValueError(f"scene {idx} title length out of bounds")
        if not (6 <= len(narration) <= 180):
            raise ValueError(f"scene {idx} narration length out of bounds")
        if len(visual_prompt) < 8:
            visual_prompt = f"Cinematic obsidian gold editorial studio scene about {topic[:60]}, scene {idx}, ultra clean lighting"

        raw_move = str(item.get("camera_move") or "").strip().lower()
        camera_move = raw_move if raw_move in _VALID_CAMERA_MOVES else ("zoom_in" if idx == 1 else "pan_right")

        raw_accent = str(item.get("accent_hex") or "").strip()
        accent_hex = raw_accent if _HEX_COLOR_RE.match(raw_accent) else _DEFAULT_ACCENTS[(idx - 1) % len(_DEFAULT_ACCENTS)]

        raw_kws = item.get("highlight_keywords")
        keywords: list[str] = []
        if isinstance(raw_kws, list):
            for kw in raw_kws[:4]:
                kw_s = str(kw or "").strip()
                if 1 <= len(kw_s) <= 18:
                    keywords.append(kw_s)

        if idx == 1:
            scene_role = "黄金开篇"
        elif idx == len(raw_scenes):
            scene_role = "价值收束"
        else:
            scene_role = f"核心拆解 {idx - 1}"

        all_narration += narration
        validated.append({
            "id": f"scene_{idx:02d}",
            "title": title,
            "narration": narration,
            "visual_prompt": visual_prompt[:400],
            "camera_move": camera_move,
            "accent_hex": accent_hex,
            "highlight_keywords": keywords,
            "scene_role": scene_role,
        })

    if lang_norm.startswith("zh-hk"):
        # Require at least one natural Cantonese marker across the script so Mandarin leakage is caught
        if not any(marker in all_narration for marker in _CANTONESE_MARKERS):
            raise ValueError("zh-HK script failed Cantonese colloquial check")

    return validated


def _request_llm_script(
    *,
    endpoint: str,
    model_id: str,
    topic: str,
    platform: str,
    language: str,
    template_id: str | None,
    scene_count: int,
    timeout_seconds: float,
) -> dict[str, Any]:
    base_v1 = _validate_loopback_endpoint(endpoint)
    lang_instruction = (
        "必须使用地道香港粤语口语（如：嘅、喺、唔、咗、點解、我哋、其實），自然上口、节奏紧凑。"
        if str(language).strip().lower().startswith("zh-hk")
        else "必须使用现代简体中文短视频口语，自然有节奏、拒绝书面官话。"
    )
    tpl_hint = f"风格模板：{template_id}。" if template_id else ""
    system_prompt = (
        "你是顶级短视频编剧与分镜导演。请严格只输出一个 JSON 对象，不要输出任何额外解释或 Markdown。"
        'JSON 结构：{"scenes":[{"title":"<=14字标题","narration":"20-55字旁白","visual_prompt":"concise English visual prompt",'
        '"camera_move":"zoom_in|zoom_out|pan_left|pan_right|drift_up","accent_hex":"#D4A359","highlight_keywords":["关键词1","关键词2"]}]}。'
        "要求：第1幕必须是反常识或痛点黄金前3秒Hook；中间幕做结构化干货拆解并提炼2-3个简短高亮关键词；最后一幕做金句收束与行动召唤。"
    )
    user_prompt = (
        f"选题：{topic}\n"
        f"平台：{platform}\n"
        f"分镜数量：{scene_count} 幕\n"
        f"{tpl_hint}\n"
        f"{lang_instruction}\n"
        "请直接输出严格符合要求的 JSON。"
    )
    body = json.dumps({
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 1400,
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
        raise ValueError("LLM chat completion returned empty choices")
    content = str(((choices[0] or {}).get("message") or {}).get("content") or "")
    return _extract_json_object(content)


def plan_dynamic_scenes(
    topic: str,
    *,
    platform: str,
    language: str,
    template_id: str | None = None,
    scene_count: int = 4,
    endpoint: str = "http://127.0.0.1:1234/v1",
    timeout_seconds: float = 30.0,
    fallback_builder: Callable[..., list[dict[str, Any]]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Plan structured video scenes via local LLM with guaranteed deterministic fallback."""
    clamped_count = max(3, min(6, int(scene_count or 4)))

    def _fallback(reason: str, model_id: str | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if fallback_builder is not None:
            scenes = fallback_builder(topic, platform=platform, language=language, template_id=template_id)
        else:
            from muse.one_click_video import build_default_scenes

            scenes = build_default_scenes(topic, platform=platform, language=language, template_id=template_id)
        return scenes, {
            "source": "deterministic_template_fallback",
            "reason": reason,
            "endpoint": endpoint,
            "model_id": model_id,
            "scene_count": len(scenes),
        }

    model_id, probe_reason = probe_loaded_local_chat_model(endpoint, probe_timeout=0.5)
    if not model_id:
        return _fallback(probe_reason)

    try:
        parsed = _request_llm_script(
            endpoint=endpoint,
            model_id=model_id,
            topic=topic,
            platform=platform,
            language=language,
            template_id=template_id,
            scene_count=clamped_count,
            timeout_seconds=max(1.0, float(timeout_seconds)),
        )
        scenes = _validate_director_scenes(parsed, topic=topic, language=language)
        return scenes, {
            "source": "local_llm",
            "reason": "ok",
            "endpoint": endpoint,
            "model_id": model_id,
            "scene_count": len(scenes),
        }
    except Exception as exc:
        return _fallback(f"llm_director_error:{type(exc).__name__}:{str(exc)[:160]}", model_id=model_id)
