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

_VALID_CAMERA_MOVES = frozenset({"zoom_in", "zoom_out", "pan_left", "pan_right", "drift_up", "dolly_push"})
_VALID_ARCHETYPES = frozenset({"hero_monolith", "data_telemetry", "versus_split", "process_blueprint", "manifesto_seal"})
_DEFAULT_ACCENTS = ("#D4A359", "#3FA88C", "#5E8BFF", "#E07A5F", "#9B7EDE", "#38BDF8")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_CANTONESE_MARKERS = ("嘅", "喺", "唔", "咗", "點解", "睇", "講", "我哋", "大家", "其實", "真係", "好")


def _validate_loopback_endpoint(endpoint: str) -> str:
    parsed = urllib.parse.urlparse(str(endpoint or "").strip())
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise ValueError("LLM script director endpoint must be loopback http://127.0.0.1 or http://localhost")
    return str(endpoint).strip().rstrip("/")


def probe_loaded_local_chat_model(
    endpoint: str = "http://127.0.0.1:8080/v1",
    *,
    probe_timeout: float = 0.5,
) -> tuple[str | None, str]:
    """Read-only 0.5s loopback probe for an already-loaded local LLM (Qwen4 ROCm :8080 / LM Studio :1234)."""
    from muse.cantonese_copy_director import probe_local_chat_model

    return probe_local_chat_model(endpoint, probe_timeout=probe_timeout)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", str(raw_text or ""), flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<think>.*", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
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


_MOVE_ROTATION: tuple[str, ...] = ("dolly_push", "pan_right", "zoom_in", "drift_up", "pan_left", "zoom_out")
_WEAK_OPENER_RE = re.compile(
    r"^(?:(?:大家好|哈喽大家好|嗨大家好|欢迎来到[^，。！？,!?.]{0,16}|"
    r"在这个(?:快节奏|瞬息万变|充满变化|AI|人工智能)的时代|"
    r"随着(?:科技|时代|人工智能|AI)的(?:不断)?发展|"
    r"今天(?:我们|我)(?:就)?(?:来|一起)?(?:聊聊|讲讲|分享)|"
    r"话不多说)[，,、。！!：:；;\s]*)+"
)


def _strip_weak_opener(text: str) -> str:
    cleaned = _WEAK_OPENER_RE.sub("", text.strip()).strip()
    return cleaned if len(cleaned) >= 6 else text.strip()


def score_script_hook(scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministically score the golden 3-second opening hook quality (0-100)."""
    if not scenes:
        return {"score": 0, "grade": "C", "has_cliche_opener": False, "has_question_or_contrast": False, "has_number": False, "opening_chars": 0}
    opening = str(scenes[0].get("narration") or "").strip()
    has_cliche = bool(_WEAK_OPENER_RE.search(opening))
    has_q_or_contrast = any(tok in opening for tok in ("？", "?", "但", "却", "反", "别再", "其实", "竟然", "居然", "其实", "唔系", "点解"))
    has_number = bool(re.search(r"\d+(?:\.\d+)?(?:%|秒|倍|万|亿|个|步|元|年|天)?", opening))
    opening_len = len(opening)
    score = 62
    if 12 <= opening_len <= 38:
        score += 12
    elif opening_len > 55:
        score -= 8
    if has_q_or_contrast:
        score += 14
    if has_number:
        score += 12
    if has_cliche:
        score -= 22
    score = max(0, min(100, score))
    grade = "S" if score >= 88 else ("A" if score >= 74 else ("B" if score >= 58 else "C"))
    return {
        "score": score,
        "grade": grade,
        "has_cliche_opener": has_cliche,
        "has_question_or_contrast": has_q_or_contrast,
        "has_number": has_number,
        "opening_chars": opening_len,
    }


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
        if idx == 1:
            narration = _strip_weak_opener(narration)
        visual_prompt = str(item.get("visual_prompt") or "").strip()
        if not (2 <= len(title) <= 48):
            raise ValueError(f"scene {idx} title length out of bounds")
        if not (6 <= len(narration) <= 180):
            raise ValueError(f"scene {idx} narration length out of bounds")
        if len(visual_prompt) < 8:
            visual_prompt = f"Cinematic obsidian gold editorial studio scene about {topic[:60]}, scene {idx}, ultra clean lighting"

        raw_move = str(item.get("camera_move") or "").strip().lower()
        camera_move = raw_move if raw_move in _VALID_CAMERA_MOVES else _MOVE_ROTATION[(idx - 1) % len(_MOVE_ROTATION)]
        if validated and validated[-1]["camera_move"] == camera_move:
            camera_move = next(
                (m for m in _MOVE_ROTATION if m != validated[-1]["camera_move"]),
                "pan_right",
            )
        default_dur = 3.6 if idx == 1 else (4.5 if idx == len(raw_scenes) else 5.0)
        try:
            raw_dur = float(item.get("duration_seconds", default_dur))
        except (TypeError, ValueError):
            raw_dur = default_dur
        duration_seconds = round(max(2.0, min(12.0, raw_dur)), 2)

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

        raw_arch = str(item.get("visual_archetype") or "").strip().lower()
        visual_archetype = raw_arch if raw_arch in _VALID_ARCHETYPES else None

        all_narration += narration
        validated.append({
            "id": f"scene_{idx:02d}",
            "title": title,
            "narration": narration,
            "visual_prompt": visual_prompt[:400],
            "camera_move": camera_move,
            "duration_seconds": duration_seconds,
            "accent_hex": accent_hex,
            "highlight_keywords": keywords,
            "scene_role": scene_role,
            **({"visual_archetype": visual_archetype} if visual_archetype else {}),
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
        'JSON 结构：{"scenes":[{"title":"<=14字标题","narration":"20-55字旁白","duration_seconds":4.5,'
        '"visual_prompt":"concrete English cinematic visual prompt (subject, lighting, lens, mood, no text)",'
        '"camera_move":"zoom_in|zoom_out|pan_left|pan_right|drift_up|dolly_push",'
        '"visual_archetype":"hero_monolith|data_telemetry|versus_split|process_blueprint|manifesto_seal",'
        '"accent_hex":"#D4A359","highlight_keywords":["关键词1","关键词2"]}]}。'
        "叙事铁律："
        "1) 严禁使用「大家好」「今天我们来聊聊」「在当今时代」「总而言之」「希望对你有帮助」等AI废话开场或结尾；"
        "2) 第1幕（3.2-4.0s）必须是反常识冲突、具体数字或直击痛点的黄金前3秒Hook（visual_archetype=hero_monolith）；"
        "3) 中间幕（4.5-6.5s）交替使用对比（versus_split）、量化（data_telemetry）与步骤蓝图（process_blueprint），每句口语短促有力，提炼2-3个高亮关键词；"
        "4) 相邻两幕的 camera_move 禁止重复，visual_prompt 必须写出具体主体、光影氛围与景别，禁止出现画面文字；"
        "5) 最后一幕（4.0-5.5s）用一句可记住的金句收束并给出明确行动闭环（manifesto_seal）。"
    )
    user_prompt = (
        f"选题：{topic}\n"
        f"平台：{platform}\n"
        f"分镜数量：{scene_count} 幕\n"
        f"{tpl_hint}\n"
        f"{lang_instruction}\n"
        "请直接输出严格符合要求的 JSON。"
    )
    payload: dict[str, Any] = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 1800,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _post_chat(body: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{base_v1}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=timeout_seconds) as resp:
            return json.loads(resp.read(512 * 1024).decode("utf-8", errors="replace"))

    try:
        raw = _post_chat(payload)
    except urllib.error.HTTPError as exc:
        if exc.code in {400, 422}:
            payload.pop("chat_template_kwargs", None)
            raw = _post_chat(payload)
        else:
            raise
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
    endpoint: str = "auto",
    timeout_seconds: float = 45.0,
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

    from muse.cantonese_copy_director import _resolve_candidate_endpoints

    resolved_endpoint = endpoint
    try:
        candidates = _resolve_candidate_endpoints(endpoint)
    except ValueError as exc:
        return _fallback(str(exc))

    model_id: str | None = None
    probe_reason = "local_llm_offline"
    for cand in candidates:
        resolved_endpoint = cand
        model_id, probe_reason = probe_loaded_local_chat_model(cand, probe_timeout=0.5)
        if model_id:
            break
    if not model_id:
        return _fallback(probe_reason)

    try:
        parsed = _request_llm_script(
            endpoint=resolved_endpoint,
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
            "endpoint": resolved_endpoint,
            "model_id": model_id,
            "scene_count": len(scenes),
            "hook_score": score_script_hook(scenes),
        }
    except Exception as exc:
        return _fallback(f"llm_director_error:{type(exc).__name__}:{str(exc)[:160]}", model_id=model_id)
