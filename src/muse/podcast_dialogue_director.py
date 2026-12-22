"""Dual-Host Male-Female Expressive Podcast Dialogue Director for Muse Video.

Turns any topic or user-supplied dialogue turns into a lively, emotionally dynamic
male-female podcast conversation ready for Muse One-Click Video + Fun-CosyVoice3:
- Distinct host casts (``spark_duo``, ``midnight_duo``, ``cantonese_duo``) pairing a
  warm magnetic male host (``male_host``, slight left stereo pan ``-0.18``) with a
  radiant expressive female host (``energetic_host``, slight right stereo pan ``+0.18``).
- Snappy conversational turn-taking pauses (``120–170ms`` for banter bounce-back,
  ``250ms`` for emotional climax beats) so dialogue feels genuinely alive.
- Signature per-speaker visual accent colors & ASS subtitle identity tags so viewers
  instantly feel a real two-host studio video podcast.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

PODCAST_HOST_CASTS: dict[str, dict[str, Any]] = {
    "spark_duo": {
        "label": "高能燃感男女双主持（陈屿 × 林晚）",
        "energy_profile": "podcast_banter",
        "male": {
            "speaker": "male",
            "speaker_name": "陈屿",
            "speaker_gender": "male",
            "voice_persona": "male_host",
            "stereo_pan": -0.18,
            "color_hex": "#F5B95F",
            "style_desc": "磁性沉稳、视野通透、带燃感与松弛幽默的男播客主理人",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "林晚",
            "speaker_gender": "female",
            "voice_persona": "energetic_host",
            "stereo_pan": 0.18,
            "color_hex": "#FF8DA1",
            "style_desc": "明快灵动、共情力极强、声音带光与笑意的女播客搭档",
        },
    },
    "midnight_duo": {
        "label": "深夜走心电台男女对谈（陆沉 × 苏晴）",
        "energy_profile": "midnight_soul",
        "male": {
            "speaker": "male",
            "speaker_name": "陆沉",
            "speaker_gender": "male",
            "voice_persona": "male_host",
            "stereo_pan": -0.16,
            "color_hex": "#E8B86D",
            "style_desc": "声线低沉温暖、贴耳克制、娓娓道来的深夜电台男主播",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "苏晴",
            "speaker_gender": "female",
            "voice_persona": "midnight_soul",
            "stereo_pan": 0.16,
            "color_hex": "#67E8F9",
            "style_desc": "细腻通透、温暖治愈、层次感丰富的深夜电台女搭档",
        },
    },
    "cantonese_duo": {
        "label": "港味烟火气男女播客（阿轩 × 嘉欣）",
        "energy_profile": "cantonese_cinematic",
        "male": {
            "speaker": "male",
            "speaker_name": "阿轩",
            "speaker_gender": "male",
            "voice_persona": "hk_rogue_male",
            "stereo_pan": -0.18,
            "color_hex": "#F5B95F",
            "style_desc": "港片古惑仔式街头痞气男声，地道粤语带江湖口头禅与坏笑，吐槽直爽讲义气",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "嘉欣",
            "speaker_gender": "female",
            "voice_persona": "hk_yujie",
            "stereo_pan": 0.18,
            "color_hex": "#FF8DA1",
            "style_desc": "地道香港成熟性感御姐声线，能夹能嗲可御可甜，知性有磁性又温暖坚韧",
        },
    },
    "zh_velvet_rogue": {
        "label": "深夜磁性普通话御姐 × 古惑仔痞帅男声（沈知微 × 阿坤 · midnight_soul）",
        "energy_profile": "midnight_soul",
        "male": {
            "speaker": "male",
            "speaker_name": "阿坤",
            "speaker_gender": "male",
            "voice_persona": "zh_rogue_male",
            "stereo_pan": -0.20,
            "color_hex": "#F5B95F",
            "style_desc": "痞里痞气的古惑仔风格标准中文普通话男声（绝不带外语口音），街头常用口头禅脱口而出，吐槽够狠带坏笑但骨子里极讲义气",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "沈知微",
            "speaker_gender": "female",
            "voice_persona": "zh_yujie_midnight",
            "stereo_pan": 0.20,
            "color_hex": "#FF7EB6",
            "style_desc": "标准中文普通话成熟性感御姐，磁性低沉带丝绒气声，外人面前知性冷艳清醒，对心爱的人能夹能嗲、会撒娇会开车，容易感动落泪却内心极其坚韧",
        },
    },
    "zh_electric_rogue": {
        "label": "脆亮高燃普通话御姐 × 古惑仔痞帅男声（沈知微 × 阿坤 · electric_hook）",
        "energy_profile": "electric_hook",
        "male": {
            "speaker": "male",
            "speaker_name": "阿坤",
            "speaker_gender": "male",
            "voice_persona": "zh_rogue_male",
            "stereo_pan": -0.20,
            "color_hex": "#F5B95F",
            "style_desc": "痞里痞气的古惑仔风格标准中文普通话男声（绝不带外语口音），节奏飞快带街头口头禅与坏笑，接梗犀利极具爆发力",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "沈知微",
            "speaker_gender": "female",
            "voice_persona": "zh_yujie_electric",
            "stereo_pan": 0.20,
            "color_hex": "#FF6EC7",
            "style_desc": "脆亮高燃的标准中文普通话成熟魅力御姐，可御可甜能夹能嗲，会撒娇会开车，知性冷感与爆发反差拉满张力",
        },
    },
    "hk_velvet_rogue": {
        "label": "深夜港风百变御姐 × 古惑仔男声（沈知微 × 阿坤 · midnight_soul）",
        "energy_profile": "midnight_soul",
        "male": {
            "speaker": "male",
            "speaker_name": "阿坤",
            "speaker_gender": "male",
            "voice_persona": "hk_rogue_male",
            "stereo_pan": -0.20,
            "color_hex": "#F5B95F",
            "style_desc": "港产片古惑仔风格地道粤语男声，痞里痞气带街头口头禅，吐槽够狠但骨子里极讲义气",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "沈知微",
            "speaker_gender": "female",
            "voice_persona": "hk_yujie_midnight",
            "stereo_pan": 0.20,
            "color_hex": "#FF7EB6",
            "style_desc": "地道香港成熟性感御姐，磁性低沉带丝绒气声，平时知性冷艳清醒，对心爱嘅人能夹能嗲会撒娇撩人，容易感动眼湿湿但内心极其坚韧",
        },
    },
    "hk_electric_duo": {
        "label": "高燃脆亮粤语御姐 × 古惑仔接梗（沈知微 × 阿坤 · electric_hook）",
        "energy_profile": "electric_hook",
        "male": {
            "speaker": "male",
            "speaker_name": "阿坤",
            "speaker_gender": "male",
            "voice_persona": "hk_rogue_male",
            "stereo_pan": -0.20,
            "color_hex": "#F5B95F",
            "style_desc": "港产片古惑仔风格地道粤语男声，节奏飞快带街头痞气与坏笑，接梗犀利极具爆发力",
        },
        "female": {
            "speaker": "female",
            "speaker_name": "沈知微",
            "speaker_gender": "female",
            "voice_persona": "hk_yujie_electric",
            "stereo_pan": 0.20,
            "color_hex": "#FF6EC7",
            "style_desc": "脆亮高燃嘅地道香港御姐女声，可御可甜带电火花，娇嗲反差同金句爆发拉满张力",
        },
    },
}

_MALE_ALIASES = frozenset({"male", "m", "man", "boy", "男", "男主", "host_m", "host_male", "a"})
_FEMALE_ALIASES = frozenset({"female", "f", "woman", "girl", "女", "女主", "host_f", "host_female", "b"})


def resolve_podcast_cast(
    cast_id: str | None = None,
    *,
    language: str = "zh-CN",
) -> tuple[str, dict[str, Any]]:
    """Resolve a podcast dual-host cast profile by id or language default."""
    if cast_id is not None and str(cast_id).strip():
        key = str(cast_id).strip().lower()
        if key in PODCAST_HOST_CASTS:
            return key, PODCAST_HOST_CASTS[key]
    lang_norm = str(language or "zh-CN").strip().lower()
    if lang_norm.startswith(("zh-hk", "zh_hk", "yue", "cantonese")):
        return "cantonese_duo", PODCAST_HOST_CASTS["cantonese_duo"]
    return "spark_duo", PODCAST_HOST_CASTS["spark_duo"]


def normalize_speaker_slot(raw_speaker: Any, *, fallback_index: int = 0) -> str:
    """Normalize speaker aliases into canonical ``'male'`` or ``'female'`` slots."""
    tok = str(raw_speaker or "").strip().lower()
    if tok in _MALE_ALIASES:
        return "male"
    if tok in _FEMALE_ALIASES:
        return "female"
    return "male" if (fallback_index % 2 == 0) else "female"


def has_podcast_dialogue_scenes(scenes: Sequence[Mapping[str, Any]]) -> bool:
    """Return True when a scene list declares multi-speaker podcast dialogue turns."""
    return any(
        bool(str(sc.get("speaker") or sc.get("speaker_gender") or sc.get("speaker_name") or "").strip())
        for sc in scenes
    )


def normalize_dialogue_scenes(
    scenes: Sequence[Mapping[str, Any]],
    *,
    cast_id: str | None = None,
    language: str = "zh-CN",
    energy_profile: str | None = None,
) -> list[dict[str, Any]]:
    """Enrich dialogue scenes with male/female personas, stereo pan, speaker badges, and snappy pauses."""
    resolved_cast_id, cast = resolve_podcast_cast(cast_id, language=language)
    default_profile = str(energy_profile or cast.get("energy_profile") or "podcast_banter")
    total = len(scenes)
    enriched: list[dict[str, Any]] = []

    for idx, raw_sc in enumerate(scenes):
        sc = dict(raw_sc)
        slot = normalize_speaker_slot(sc.get("speaker") or sc.get("speaker_gender"), fallback_index=idx)
        host = cast[slot]
        speaker_name = str(sc.get("speaker_name") or host["speaker_name"]).strip()
        color_hex = str(sc.get("speaker_color_hex") or sc.get("accent_hex") or host["color_hex"]).strip()
        role_key = str(sc.get("role") or ("hook" if idx == 0 else ("cta" if idx == total - 1 else "insight"))).strip()

        # Turn-taking & punctuation-aware conversational cadence between hosts
        if "pause_after_ms" not in sc or sc["pause_after_ms"] is None:
            narration_tail = str(sc.get("narration") or sc.get("text") or "").rstrip()
            next_slot = (
                normalize_speaker_slot(
                    scenes[idx + 1].get("speaker") or scenes[idx + 1].get("speaker_gender"),
                    fallback_index=idx + 1,
                )
                if idx + 1 < total
                else None
            )
            is_handoff = next_slot is not None and next_slot != slot
            if idx == total - 1:
                pause_ms = 280
            elif narration_tail.endswith(("……", "...", "—")):
                pause_ms = 240
            elif narration_tail.endswith(("？", "?")):
                pause_ms = 110 if is_handoff else 160
            elif narration_tail.endswith(("！", "!")):
                pause_ms = 195 if role_key in {"insight", "proof", "climax"} else 150
            elif role_key in {"insight", "proof"}:
                pause_ms = 185 if is_handoff else 160
            else:
                pause_ms = 125 if is_handoff else 155
        else:
            pause_ms = max(0, int(sc["pause_after_ms"]))

        sc["id"] = str(sc.get("id") or f"scene_{idx + 1:02d}")
        sc["role"] = role_key
        sc["speaker"] = slot
        sc["speaker_name"] = speaker_name
        sc["speaker_gender"] = host["speaker_gender"]
        sc["speaker_color_hex"] = color_hex
        sc["accent_hex"] = color_hex
        sc["voice_persona"] = str(sc.get("voice_persona") or host["voice_persona"]).strip().lower()
        sc["persona_style_hint"] = str(sc.get("persona_style_hint") or host.get("style_desc") or "").strip()
        sc["stereo_pan"] = float(sc.get("stereo_pan", host["stereo_pan"]))
        sc["energy_profile"] = str(sc.get("energy_profile") or default_profile).strip().lower()
        sc["pause_after_ms"] = pause_ms
        sc["podcast_cast"] = resolved_cast_id
        if not sc.get("scene_role"):
            gender_badge = "男主" if slot == "male" else "女主"
            sc["scene_role"] = f"双人播客 · {speaker_name}（{gender_badge}）"
        if not sc.get("title"):
            sc["title"] = f"{speaker_name}开麦"
        if not sc.get("visual_prompt"):
            sc["visual_prompt"] = (
                f"Atmospheric dual-host video podcast studio lighting, warm {color_hex} rim light, "
                "cinematic microphone bokeh, deep obsidian shadows"
            )
        enriched.append(sc)

    return enriched


def build_podcast_dialogue_scenes(
    topic: str,
    *,
    turns: Sequence[Mapping[str, Any]] | None = None,
    cast_id: str | None = None,
    language: str = "zh-CN",
    energy_profile: str | None = None,
) -> list[dict[str, Any]]:
    """Build a complete male-female podcast scene list from explicit turns or a topic template."""
    clean_topic = str(topic or "").strip() or "如何找回内在能量"
    if turns:
        raw_scenes: list[dict[str, Any]] = []
        for idx, turn in enumerate(turns, start=1):
            text = str(turn.get("narration") or turn.get("text") or "").strip()
            if not text:
                continue
            item = dict(turn)
            item["narration"] = text
            item.setdefault("id", f"scene_{idx:02d}")
            raw_scenes.append(item)
        return normalize_dialogue_scenes(
            raw_scenes,
            cast_id=cast_id,
            language=language,
            energy_profile=energy_profile,
        )

    is_canto = str(language or "zh-CN").strip().lower().startswith(("zh-hk", "zh_hk", "yue", "cantonese"))
    if is_canto:
        template_turns = [
            {
                "speaker": "male",
                "role": "hook",
                "title": "今集开麦直击",
                "narration": f"[quick_breath]喂，等阵！讲起「{clean_topic}」，你平时第一反应系咪都系先忍一忍？",
                "highlight_keywords": [clean_topic[:8], "第一反应"],
            },
            {
                "speaker": "female",
                "role": "context",
                "title": "太真实嘅共鸣",
                "narration": "[laughter]哈哈，俾你讲中咗！好多人日日好努力，但总觉得越做越冇电。",
                "highlight_keywords": ["越做越冇电", "真共鸣"],
            },
            {
                "speaker": "male",
                "role": "insight",
                "title": "真正嘅破局点",
                "narration": "[breath]其实最紧要唔系硬撑，而系喺呢一刻，把真正嘅<strong>主动权</strong>拎返自己手上！",
                "highlight_keywords": ["唔系硬撑", "主动权"],
            },
            {
                "speaker": "female",
                "role": "cta",
                "title": "一齐行出第一步",
                "narration": "[quick_breath]讲得好！今日唔好等完美，由最小一步开始，能量自然会返嚟！",
                "highlight_keywords": ["最小一步", "能量返嚟"],
            },
        ]
    else:
        template_turns = [
            {
                "speaker": "male",
                "role": "hook",
                "title": "先抛一个扎心问题",
                "narration": f"[quick_breath]诶，聊到「{clean_topic}」，你有没有发现越想做到完美，反而越容易卡在原地？",
                "highlight_keywords": [clean_topic[:8], "卡在原地"],
            },
            {
                "speaker": "female",
                "role": "context",
                "title": "笑着说出大实话",
                "narration": "[laughter]哈哈太真实了！深夜静下来的时候，总觉得浑身没电，好像怎么努力都不够。",
                "highlight_keywords": ["太真实了", "深夜没电"],
            },
            {
                "speaker": "male",
                "role": "insight",
                "title": "能量真正的开关",
                "narration": "[breath]其实消耗你的从来不是事情本身，而是反复犹豫！真正能<strong>点燃状态</strong>的，永远是先动起来那一秒！",
                "highlight_keywords": ["不是事情本身", "点燃状态"],
            },
            {
                "speaker": "female",
                "role": "cta",
                "title": "把光带回今天",
                "narration": "[quick_breath]没错！别再等状态满格了，今天先迈出最小的一步，光会一路跟着你走！",
                "highlight_keywords": ["最小一步", "光跟着你走"],
            },
        ]

    return normalize_dialogue_scenes(
        template_turns,
        cast_id=cast_id,
        language=language,
        energy_profile=energy_profile,
    )
