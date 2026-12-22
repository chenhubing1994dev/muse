"""Expressive Voice Director v2: prosody, emotion arc, rhythm, and vocal energy engine.

Transforms plain scene narration scripts into multi-beat vocal acting scores for
Fun-CosyVoice3-0.5B (and clean plain text for Piper / canto-tts-nano / SRT / ASS):
1. Splits scenes into natural dramatic beats (setup -> turn -> punchline).
2. Classifies each beat's dramatic intent (rhetorical hook, intimate sink, energetic
   drive, climax punch, inspiring close, warm story).
3. Injects verified CosyVoice3 native paralinguistic control tokens
   (``[breath]``, ``[quick_breath]``, ``<strong>...</strong>``) so the voice
   breathes, builds tension, and lands emphasis with real human presence.
4. Assigns per-beat tempo (``speed``), RMS-anchored crescendo (``gain_db``),
   dramatic pause cadence (``pause_after_ms``), and vivid vocal-acting ``instruct``
   prompts so the delivery has genuine 抑扬顿挫 and transmits energy to viewers.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

# Verified against CosyVoice3Tokenizer (tts-engines/CosyVoice/cosyvoice/tokenizer/tokenizer.py)
COSYVOICE3_CONTROL_TOKEN_RE = re.compile(
    r"(\[(?:breath|quick_breath|laughter|sigh|cough|clucking|accent|lipsmack|mn|hissing|noise)\]|"
    r"</?(?:strong|laughter)>)"
)

VOICE_ENERGY_PROFILES: dict[str, dict[str, Any]] = {
    "passionate_storyteller": {
        "label": "高能燃感讲述（默认）",
        "default_persona": "energetic_host",
        "speed_offset": 0.01,
        "speed_contrast": 1.20,
        "gain_offset_db": 0.2,
        "contrast_scale": 1.25,
        "pause_scale": 1.0,
        "base_style_zh": "富有感染力、真挚炙热、胸腔共鸣饱满、抑扬顿挫鲜明的顶级真人讲述者",
        "base_style_hk": "有血有肉、充满感染力、语调起伏鲜明、眼神带光的地道香港真人讲述者",
    },
    "electric_hook": {
        "label": "爆款强节奏脆亮高燃",
        "default_persona": "zh_yujie_electric",
        "speed_offset": 0.055,
        "speed_contrast": 1.45,
        "gain_offset_db": 0.45,
        "contrast_scale": 1.45,
        "pause_scale": 0.78,
        "base_style_zh": "脆亮高燃、眼神发亮、咬字清脆利落、可御可甜且语速跨度与爆发反差极强的普通话王牌御姐主播",
        "base_style_hk": "声线脆亮高燃、节奏爽快有电火花、娇俏同霸气瞬间切换、爆发反差拉满嘅地道香港王牌主持",
    },
    "midnight_soul": {
        "label": "深夜磁性低沉走心（大反差情绪弧）",
        "default_persona": "zh_yujie_midnight",
        "speed_offset": -0.045,
        "speed_contrast": 1.35,
        "gain_offset_db": -0.25,
        "contrast_scale": 1.38,
        "pause_scale": 1.24,
        "base_style_zh": "声音磁性低沉、贴近耳畔、带慵懒丝绒气声，知性冷艳与温柔破防层层反转、轻声铺垫后爆发力十足的深夜电台御姐讲述者",
        "base_style_hk": "声线磁性低沉又带丝绒质感、深夜贴耳倾诉、知性冷感同温柔破防层层反转、轻重反差极具张力嘅地道香港电台御姐",
    },
    "zh_yujie_contrast": {
        "label": "普通话百变御姐大反差（可御可甜 · 磁感破防）",
        "default_persona": "zh_yujie",
        "speed_offset": -0.01,
        "speed_contrast": 1.42,
        "gain_offset_db": 0.1,
        "contrast_scale": 1.45,
        "pause_scale": 1.05,
        "base_style_zh": "普通话成熟性感御姐，声线有磁性又带温热丝绒感，能夹能嗲可御可甜，外人面前知性冷艳清醒，对心爱的人会撒娇会开车，容易感动落泪却内心极度坚韧",
        "base_style_hk": "地道香港成熟性感御姐，声线有磁性又带慵懒丝绒感，能夹能嗲可御可甜，平时知性冷艳清醒，对心爱嘅人识撒娇识撩人，容易感动眼湿湿但骨子里极度坚韧",
    },
    "hk_yujie_contrast": {
        "label": "粤语百变御姐大反差（可御可甜 · 磁感破防）",
        "default_persona": "hk_yujie",
        "speed_offset": -0.01,
        "speed_contrast": 1.42,
        "gain_offset_db": 0.1,
        "contrast_scale": 1.45,
        "pause_scale": 1.05,
        "base_style_zh": "成熟性感、可御可甜、知性冷艳又有磁性温暖、容易共情却内心坚韧的大女主真人演播者",
        "base_style_hk": "地道香港成熟性感御姐，声线有磁性又带慵懒丝绒感，能夹能嗲可御可甜，平时知性冷艳清醒，对心爱嘅人识撒娇识撩人，容易感动眼湿湿但骨子里极度坚韧",
    },
    "cantonese_cinematic": {
        "label": "港片质感高感染力粤语",
        "default_persona": "hk_yujie",
        "speed_offset": 0.0,
        "speed_contrast": 1.28,
        "gain_offset_db": 0.15,
        "contrast_scale": 1.30,
        "pause_scale": 1.02,
        "base_style_zh": "充满电影感与人间烟火气、语气抑扬顿挫、真挚动人的真人旁白",
        "base_style_hk": "极具港片电影感、地道自然、句尾语气助词鲜活、情绪反差同呼吸感拉满嘅香港真人演播",
    },
    "podcast_banter": {
        "label": "双人播客高能对谈",
        "default_persona": "energetic_host",
        "speed_offset": 0.025,
        "speed_contrast": 1.32,
        "gain_offset_db": 0.2,
        "contrast_scale": 1.32,
        "pause_scale": 0.80,
        "base_style_zh": "正在录音棚面对面录双人热门播客的金牌真人主播，松弛鲜活、眼神带光、有笑意有呼吸感、语速与轻重反差极具感染力",
        "base_style_hk": "喺录音棚面对面录双人热门播客嘅地道香港王牌主播，自然风趣、语气鲜活带笑意、接梗犀利流畅、情绪反差极具现场张力",
    },
}

_INTENT_SPECS: dict[str, dict[str, Any]] = {
    "velvet_tease": {
        "speed": 0.96,
        "gain_db": -0.55,
        "pause_ms": 185,
        "acting_zh": "声线转软带丝绒气声，尾音微微上挑能夹能嗲、可御可甜，带点宠溺坏笑和微微开车撩人的亲密挑逗，像是只对心爱的人偷偷撒娇",
        "acting_hk": "声线转甜转软、尾音轻轻上挑带少少气声同宠溺坏笑，能夹能嗲可御可甜，只对心爱嘅人先会流露嘅撒娇撩人语气",
    },
    "cool_intellect": {
        "speed": 0.91,
        "gain_db": -1.05,
        "pause_ms": 270,
        "acting_zh": "声线低沉磁性、知性冷艳、不疾不徐、克制清醒，字句带着看透一切的从容与高级掌控感",
        "acting_hk": "声线压低带磁性、知性冷艳又清醒克制，不疾不徐一针见血，散发出成熟御姐嘅从容掌控感",
    },
    "tender_choke": {
        "speed": 0.87,
        "gain_db": -2.05,
        "pause_ms": 370,
        "acting_zh": "明显放慢语速贴近麦克风轻声倾诉，带着真实叹息与微微哽咽的脆弱感，眼眶发热却藏着骨子里的温暖与坚韧",
        "acting_hk": "明显收慢语速贴近咪高峰轻声讲，带真实轻叹同少少眼湿湿嘅微哑哽咽感，温柔易碎但底色依然坚韧温暖",
    },
    "resilient_surge": {
        "speed": 1.07,
        "gain_db": 2.25,
        "pause_ms": 340,
        "acting_zh": "从隐忍温柔瞬间抬升胸腔共鸣与气势，语速陡然推进、关键词字字铿锵砸落，把骨子里的坚韧底气与爆发力直接传递给观众",
        "acting_hk": "由柔转刚瞬间抬高胸腔共鸣同气场，语速利落爆发、重点字句铿锵有力，将内心坚韧同压倒性能量直接砸入观众心里",
    },
    "street_banter_rogue": {
        "speed": 1.11,
        "gain_db": 1.75,
        "pause_ms": 115,
        "acting_zh": "痞里痞气的古惑仔街头腔，带点懒散嚣张与坏笑，街头常用口头禅脱口而出、吐槽直爽节奏飞快又突然拔高爆发，江湖味与反差感拉满且极讲义气",
        "acting_hk": "港产片古惑仔式街头痞气，懒洋洋带点嚣张坏笑，地道街头口头禅脱口而出、吐槽直爽语速急促又突然拔高爆发，江湖味同反差感拉满",
    },
    "banter_react": {
        "speed": 1.10,
        "gain_db": 1.15,
        "pause_ms": 120,
        "acting_zh": "像是被搭档的话瞬间戳中笑点或共鸣点，自然接梗、语速轻快、嘴角带着真挚笑意，把鲜活的对话火花直接传递给听众",
        "acting_hk": "好似被拍档一句话即刻戳中笑点或共鸣点，快嘴接梗带真挚笑意、语调鲜活跳脱，将现场对话火花直接传俾观众",
    },
    "rhetorical_hook": {
        "speed": 1.07,
        "gain_db": 1.25,
        "pause_ms": 270,
        "acting_zh": "开头立刻抓住注意力，语气带着强烈好奇与挑逗悬念，关键问句微微上扬，眼神锁定观众，传递扑面而来的现场能量",
        "acting_hk": "一开声就抓实观众注意力，语气带强烈好奇同悬念，问句尾音自然上扬，好似当面抛出最勾人嘅话题",
    },
    "intimate_sink": {
        "speed": 0.89,
        "gain_db": -1.75,
        "pause_ms": 310,
        "acting_zh": "明显放慢语速、压低音量靠近麦克风，带真实呼吸气声与共情温度，像在耳边说一个只告诉你的秘密，为后续爆发蓄力",
        "acting_hk": "刻意收慢语速、压低声线贴近耳边轻声细语，带真实呼吸感同温热磁感，为下一句情绪反转蓄足张力",
    },
    "energetic_drive": {
        "speed": 1.08,
        "gain_db": 0.95,
        "pause_ms": 155,
        "acting_zh": "语气坚定明快、节拍向前加速推进，重音干脆利落、胸腔有支撑力，把清晰的力量感和掌控感直接传递给观众",
        "acting_hk": "语气爽快笃定、节奏明快加速推进，重音清晰有力、声音透亮饱满，带住观众一路燃起来",
    },
    "climax_punch": {
        "speed": 1.01,
        "gain_db": 2.05,
        "pause_ms": 350,
        "acting_zh": "情绪彻底打开并推向高潮，关键转折字字掷地有声、先蓄力后爆发释放，饱满热烈有穿透力，让观众听完心头一震",
        "acting_hk": "情绪完全放开推向高潮，关键词句字字铿锵、先停顿蓄力再轰然爆发，声音饱满有穿透力，令观众听完瞬间起鸡皮疙瘩",
    },
    "inspiring_close": {
        "speed": 0.93,
        "gain_db": 1.35,
        "pause_ms": 380,
        "acting_zh": "声音温暖昂扬、嘴角带真挚笑意，尾音饱满上扬且有余韵，像给观众一个有力量的拥抱，留下振奋与回味",
        "acting_hk": "声线温暖有余韵、带住真诚笑意同底气收尾，尾音饱满勾人，将满满能量同温度直接送到观众心坎里",
    },
    "warm_story": {
        "speed": 0.99,
        "gain_db": 0.0,
        "pause_ms": 215,
        "acting_zh": "像挚友面对面真情分享一样自然生动，句间有呼吸起伏和轻重缓急，绝不平铺直叙或机械念稿",
        "acting_hk": "好似老友深夜面对面真情分享一样自然生动，句与句之间有呼吸起伏同轻重缓急，绝不死板读稿",
    },
}

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?；;…])")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[，,、——])")
_QUOTED_PHRASE_RE = re.compile(r"[「“\"]([^」”\"]{2,10})[」”\"]")

_BANTER_MARKERS: tuple[str, ...] = (
    "哈哈", "太真实", "讲中", "没错", "对啊", "天呐", "等一下", "等等", "等阵", "说白了", "你猜", "笑死", "真的假的", "讲得好",
    "笑死我", "冇讲错", "系啰", "唔系啩",
)
_ROGUE_STREET_MARKERS: tuple[str, ...] = (
    "大佬", "黐线", "痴线", "咪玩啦", "有冇搞错", "醒目啲", "讲真吖", "扑街", "收皮", "唔好扮", "抵你威", "老友", "乜料",
    "卧槽", "我靠", "靠", "得了吧", "别装了", "少来这套", "你丫", "老子", "哥们", "真服了", "扯淡", "啥玩意", "别逗了", "行了行了", "拉倒吧", "装什么", "大姐头", "我擦", "妈呀",
)
_VELVET_TEASE_MARKERS: tuple[str, ...] = (
    "撒娇", "心爱", "乖啦", "锡晒你", "嗲", "唔准", "坏蛋", "偷偷", "偏偏", "得你一个", "净系对你", "傻瓜", "哄我", "抱一下", "揽住",
    "只对你", "偏偏对你", "乖", "别乱", "系好安全带", "车速", "开快车", "上车", "撩", "耳朵红", "嘴硬", "今晚归你", "要你哄", "偏要", "讨厌",
)
_TENDER_CHOKE_MARKERS: tuple[str, ...] = (
    "眼湿", "落泪", "眼泪", "哽咽", "喊出嚟", "顶唔顺", "委屈", "好攰", "撑得好辛苦", "心软", "感动", "红咗眼",
    "红了眼", "眼眶", "撑得好累", "咬着牙", "鼻子一酸", "偷偷哭", "差点哭",
)
_RESILIENT_SURGE_MARKERS: tuple[str, ...] = (
    "坚韧", "底气", "撑起", "绝不", "唔会输", "顶硬上", "顶天立地", "硬净", "自己嘅天", "唔会低头", "我撑你",
    "擦干眼泪", "绝不低头", "照样", "自己的天", "压不垮", "站起来", "绝不认输", "撑下去",
)
_COOL_INTELLECT_MARKERS: tuple[str, ...] = (
    "清醒", "法则", "逻辑", "讲白啲", "冷静", "底线", "边界", "体面", "睇通", "唔需要",
    "说白了", "看透", "不伺候", "分寸", "搞清楚",
)
_CLIMAX_MARKERS: tuple[str, ...] = (
    "真正", "其实", "但", "可", "然而", "别再", "不要再", "记住", "关键", "核心",
    "那一刻", "这一刻", "瞬间", "彻底", "答案", "真相", "不是", "而是", "永远", "一定",
    "点解", "唔系", "而系", "最紧要", "原来", "绝不", "永远唔会", "顶天立地", "撑起",
)
_INTIMATE_MARKERS: tuple[str, ...] = (
    "深夜", "凌晨", "静下来", "安静", "低谷", "迷茫", "疲惫", "失眠", "有没有发现",
    "你是不是也", "也许你", "很多时候", "其实我们", "轻轻", "慢慢", "静静", "细声",
    "夜深", "静静地", "得返自己",
)
_EMPHASIS_WORDS: tuple[str, ...] = (
    "真正的", "最关键", "这一刻", "那一刻", "别再", "不要", "记住", "答案",
    "能量", "力量", "破局", "重启", "反转", "核心", "真相", "奇迹", "清醒",
    "最紧要", "唔系", "而系", "原来", "一定", "彻底", "自己", "底气", "偏爱", "坚韧", "醒目",
)


def is_cantonese_language(language: str | None) -> bool:
    lang_norm = str(language or "zh-CN").strip().lower()
    return lang_norm.startswith(("zh-hk", "zh_hk", "yue", "cantonese"))


def strip_expressive_markup(text: str) -> str:
    """Remove CosyVoice3 paralinguistic markup tags cleanly for subtitles or non-CosyVoice engines."""
    cleaned = COSYVOICE3_CONTROL_TOKEN_RE.sub("", str(text or ""))
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def has_cosyvoice_control_tokens(text: str) -> bool:
    """Return True when ``text`` contains any native CosyVoice3 control token."""
    return bool(COSYVOICE3_CONTROL_TOKEN_RE.search(str(text or "")))


def resolve_energy_profile(
    energy_profile: str | None = None,
    *,
    language: str = "zh-CN",
) -> str:
    """Resolve a valid energy profile name, choosing an expressive default per language."""
    if energy_profile is not None and str(energy_profile).strip():
        key = str(energy_profile).strip().lower()
        if key in VOICE_ENERGY_PROFILES:
            return key
    return "cantonese_cinematic" if is_cantonese_language(language) else "passionate_storyteller"


def resolve_default_persona_for_profile(
    energy_profile: str | None = None,
    *,
    language: str = "zh-CN",
) -> str:
    """Return the recommended CosyVoice3 voice persona for the given energy profile."""
    profile_key = resolve_energy_profile(energy_profile, language=language)
    return str(VOICE_ENERGY_PROFILES[profile_key]["default_persona"])


def _visible_char_len(text: str) -> int:
    clean = strip_expressive_markup(text)
    return len(re.sub(r"[\s，,。！？!?；;：:、…—\-「」“”\"'()（）]", "", clean))


def split_into_expressive_beats(text: str, *, max_beats: int = 3) -> list[str]:
    """Split a scene narration into 1..max_beats dramatic phrasing beats without tiny stubs."""
    raw = str(text or "").strip()
    if not raw:
        return []
    cap = max(1, int(max_beats))
    if cap == 1:
        return [raw]

    raw_sentences = [seg.strip() for seg in _SENTENCE_SPLIT_RE.split(raw) if seg.strip()]
    merged: list[str] = []
    for seg in raw_sentences:
        if merged and _visible_char_len(seg) < 7:
            merged[-1] = f"{merged[-1]}{seg}"
        elif merged and _visible_char_len(merged[-1]) < 7:
            merged[-1] = f"{merged[-1]}{seg}"
        else:
            merged.append(seg)

    # If still one long sentence with multiple clauses, split once near the dramatic midpoint
    if len(merged) == 1 and _visible_char_len(merged[0]) >= 26:
        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(merged[0]) if c.strip()]
        if len(clauses) >= 2:
            total_vis = sum(_visible_char_len(c) for c in clauses)
            acc = 0
            split_idx = 0
            for i, cl in enumerate(clauses[:-1], start=1):
                acc += _visible_char_len(cl)
                if acc >= total_vis * 0.42:
                    split_idx = i
                    break
            if split_idx > 0:
                left = "".join(clauses[:split_idx]).strip()
                right = "".join(clauses[split_idx:]).strip()
                if _visible_char_len(left) >= 8 and _visible_char_len(right) >= 8:
                    merged = [left, right]

    while len(merged) > cap:
        # Merge the two shortest adjacent beats to keep phrasing natural
        best_i = min(
            range(len(merged) - 1),
            key=lambda i: _visible_char_len(merged[i]) + _visible_char_len(merged[i + 1]),
        )
        merged[best_i : best_i + 2] = [f"{merged[best_i]}{merged[best_i + 1]}"]

    return merged


def classify_beat_intent(
    beat_text: str,
    *,
    role: str | None = None,
    beat_index: int = 0,
    beat_count: int = 1,
    scene_index: int = 1,
    total_scenes: int = 1,
    speaker_gender: str | None = None,
    voice_persona: str | None = None,
    explicit_intent: str | None = None,
) -> str:
    """Classify the dramatic vocal intent of a beat from cues, persona, punctuation, and arc."""
    if explicit_intent is not None:
        exp_key = str(explicit_intent).strip().lower()
        if exp_key in _INTENT_SPECS:
            return exp_key
    clean = strip_expressive_markup(beat_text)
    role_key = str(role or "").strip().lower()
    persona_key = str(voice_persona or "").strip().lower()
    gender_key = str(speaker_gender or "").strip().lower()
    is_last_scene = total_scenes >= 2 and scene_index >= total_scenes
    is_last_beat = beat_index >= max(0, beat_count - 1)

    if any(tok in clean for tok in _ROGUE_STREET_MARKERS) and (
        gender_key == "male" or "rogue" in persona_key or "guhuozai" in persona_key
    ):
        return "street_banter_rogue"
    if any(tok in clean for tok in _RESILIENT_SURGE_MARKERS):
        return "resilient_surge"
    if any(tok in clean for tok in _TENDER_CHOKE_MARKERS):
        return "tender_choke"
    if any(tok in clean for tok in _VELVET_TEASE_MARKERS):
        return "velvet_tease"
    if any(tok in clean for tok in _COOL_INTELLECT_MARKERS) and beat_index == 0:
        return "cool_intellect"
    if any(tok in clean for tok in _BANTER_MARKERS) and beat_index == 0:
        return "banter_react"
    if any(mark in clean for mark in ("？", "?")):
        return "rhetorical_hook"
    if role_key == "cta" or (is_last_scene and is_last_beat):
        return "inspiring_close"
    if any(mark in clean for mark in ("！", "!")) or (
        beat_index > 0 and any(tok in clean for tok in _CLIMAX_MARKERS)
    ):
        return "climax_punch"
    if role_key == "hook" and beat_index == 0:
        return "rhetorical_hook"
    if any(tok in clean for tok in _INTIMATE_MARKERS):
        return "intimate_sink"
    if role_key == "context" and beat_index == 0 and beat_count >= 2:
        return "intimate_sink"
    if role_key in {"insight", "proof"}:
        if is_last_beat and beat_count >= 2:
            return "climax_punch"
        return "energetic_drive"
    if role_key == "hook" and is_last_beat:
        return "climax_punch"
    if is_last_beat and any(tok in clean for tok in _CLIMAX_MARKERS):
        return "climax_punch"
    return "warm_story"


def _wrap_one_emphasis_span(text: str) -> str:
    """Wrap at most one high-value phrase in ``<strong>...</strong>`` without breaking punctuation."""
    if "<strong>" in text or "</strong>" in text:
        return text
    quoted = _QUOTED_PHRASE_RE.search(text)
    if quoted:
        inner = quoted.group(1)
        if 2 <= len(inner) <= 8:
            start, end = quoted.span(1)
            return f"{text[:start]}<strong>{inner}</strong>{text[end:]}"
    for kw in _EMPHASIS_WORDS:
        pos = text.find(kw)
        if pos >= 0:
            end = pos + len(kw)
            return f"{text[:pos]}<strong>{kw}</strong>{text[end:]}"
    return text


def inject_cosyvoice_prosody_tokens(
    beat_text: str,
    *,
    intent: str,
    beat_index: int = 0,
    beat_count: int = 1,
    enable_tokens: bool = True,
) -> str:
    """Inject natural CosyVoice3 control tokens while preserving any user-authored markup."""
    raw = str(beat_text or "").strip()
    if not raw or not enable_tokens:
        return raw
    if has_cosyvoice_control_tokens(raw):
        return raw

    styled = raw
    if intent == "velvet_tease":
        styled = _wrap_one_emphasis_span(styled)
        if any(w in raw for w in ("哈哈", "嘻", "笑", "傻")) and "[laughter]" not in styled:
            styled = f"[laughter]{styled}"
        else:
            styled = f"[quick_breath]{styled}"
    elif intent == "tender_choke":
        styled = f"[sigh]{styled}" if beat_index == 0 else f"[breath]{styled}"
    elif intent == "cool_intellect":
        styled = _wrap_one_emphasis_span(styled)
        if beat_index == 0:
            styled = f"[breath]{styled}"
    elif intent == "resilient_surge":
        styled = _wrap_one_emphasis_span(styled)
        styled = f"[quick_breath]{styled}"
    elif intent == "street_banter_rogue":
        styled = _wrap_one_emphasis_span(styled)
        if any(w in raw for w in ("哈哈", "笑", "抵", "咪玩", "别逗", "扯淡", "得了吧")):
            styled = f"[laughter]{styled}"
        else:
            styled = f"[quick_breath]{styled}"
    elif intent == "banter_react":
        styled = _wrap_one_emphasis_span(styled)
        if any(w in raw for w in ("哈哈", "笑")) and "[laughter]" not in styled:
            styled = f"[laughter]{styled}"
        elif beat_index > 0:
            styled = f"[quick_breath]{styled}"
    elif intent == "climax_punch":
        styled = _wrap_one_emphasis_span(styled)
        if beat_index > 0:
            styled = f"[quick_breath]{styled}"
    elif intent == "rhetorical_hook":
        styled = _wrap_one_emphasis_span(styled)
        if beat_index > 0:
            styled = f"[quick_breath]{styled}"
    elif intent == "intimate_sink":
        styled = f"[breath]{styled}"
    elif intent == "inspiring_close":
        styled = _wrap_one_emphasis_span(styled)
        if beat_index > 0 or beat_count == 1:
            styled = f"[breath]{styled}"
    elif intent == "energetic_drive" and beat_index > 0:
        styled = f"[quick_breath]{styled}"

    return styled


_PERSONA_ACTING_HINTS_ZH: dict[str, str] = {
    "zh_yujie": "成熟性感、磁性带丝绒气声的标准中文普通话御姐声线，能夹能嗲可御可甜，知性冷艳又温暖易动情、内心极度坚韧",
    "zh_yujie_midnight": "深夜磁性低沉知性御姐的标准中文普通话声线，带贴耳温热丝绒气声，平时冷静克制，对心爱的人会撒娇会开车，动情时容易眼眶发热却骨子里极度坚韧",
    "zh_yujie_electric": "脆亮高燃、自带电火花的标准中文普通话魅力御姐声线，可御可甜、能夹能嗲，娇俏调侃与金句爆发反差极强",
    "zh_yujie_sweet": "甜润撩人、能夹能嗲的标准中文普通话御姐甜感声线，尾音带宠溺笑意与亲密气声",
    "zh_rogue_male": "痞里痞气、带港片古惑仔江湖气的标准中文普通话男声（绝不带外语口音），声音粗粝带磁性坏笑，街头口头禅脱口而出、吐槽够狠又讲义气",
    "guhuozai_zh": "痞里痞气的古惑仔风格标准中文普通话男声（绝不带外语口音），街头口头禅自然带冲劲",
}

_PERSONA_ACTING_HINTS_HK: dict[str, str] = {
    "hk_yujie": "地道香港成熟性感御姐声线，磁性带丝绒气声，能夹能嗲可御可甜，知性冷艳又温暖易动情、内心极度坚韧",
    "hk_yujie_midnight": "深夜磁性低沉知性御姐粤语声线，带贴耳丝绒气声，平时冷静克制，动情时温柔微哑、爆发时底气十足",
    "hk_yujie_electric": "脆亮高燃、娇俏带电火花嘅港风御姐女声，语速爽脆、可甜可飒、爆发反差极强",
    "hk_rogue_male": "港产片古惑仔风格地道粤语男声，痞里痞气带江湖义气与街头口头禅，语气鲜活嚣张有烟火气",
}


def build_beat_instruct(
    *,
    language: str = "zh-CN",
    intent: str = "warm_story",
    energy_profile: str | None = None,
    speaker_gender: str | None = None,
    voice_persona: str | None = None,
    persona_style_hint: str | None = None,
    custom_instruct: str | None = None,
) -> str:
    """Construct a vivid CosyVoice3 vocal-acting instruct ending with ``<|endofprompt|>``."""
    if custom_instruct is not None and str(custom_instruct).strip():
        raw = str(custom_instruct).strip()
        if not raw.endswith("<|endofprompt|>"):
            raw = f"{raw}<|endofprompt|>"
        return raw
    profile_key = resolve_energy_profile(energy_profile, language=language)
    profile = VOICE_ENERGY_PROFILES[profile_key]
    spec = _INTENT_SPECS.get(intent, _INTENT_SPECS["warm_story"])
    gender_norm = str(speaker_gender or "").strip().lower()
    persona_norm = str(voice_persona or "").strip().lower()
    style_hint = str(persona_style_hint or "").strip()
    if is_cantonese_language(language):
        base = profile["base_style_hk"]
        acting = spec["acting_hk"]
        persona_cue = style_hint or _PERSONA_ACTING_HINTS_HK.get(persona_norm, "")
        if persona_cue:
            voice_desc = persona_cue
        elif gender_norm == "male":
            voice_desc = "磁性自然、有力量感嘅地道香港男声"
        elif gender_norm == "female":
            voice_desc = "有磁性又明快灵动、可御可甜嘅地道香港女声"
        else:
            voice_desc = base
        return (
            f"You are a helpful assistant. 请用广东话表达，以{voice_desc}的口吻（风格：{base}）：{acting}。<|endofprompt|>"
        )
    base = profile["base_style_zh"]
    acting = spec["acting_zh"]
    persona_cue_zh = style_hint or _PERSONA_ACTING_HINTS_ZH.get(persona_norm, "")
    if persona_cue_zh:
        gender_hint = f"以{persona_cue_zh}的声线"
    elif gender_norm == "male":
        gender_hint = "以磁性浑厚、胸腔共鸣饱满的标准中文普通话男声（绝不带外语口音）"
    elif gender_norm == "female":
        gender_hint = "以明快通透、真挚带光的标准中文普通话女声"
    else:
        gender_hint = ""
    return (
        f"You are a helpful assistant. 请{gender_hint}用{base}的口吻讲述：{acting}。<|endofprompt|>"
    )


def direct_scene_beats(
    text: str,
    *,
    language: str = "zh-CN",
    role: str | None = None,
    scene_index: int = 1,
    total_scenes: int = 1,
    scene_pause_after_ms: int = 240,
    energy_profile: str | None = None,
    speaker: str | None = None,
    speaker_name: str | None = None,
    speaker_gender: str | None = None,
    voice_persona: str | None = None,
    persona_style_hint: str | None = None,
    explicit_intent: str | None = None,
    stereo_pan: float = 0.0,
    custom_instruct: str | None = None,
    enable_control_tokens: bool = True,
    max_beats: int = 3,
) -> list[dict[str, Any]]:
    """Expand one scene narration into expressive CosyVoice3 vocal beats."""
    profile_key = resolve_energy_profile(energy_profile, language=language)
    profile = VOICE_ENERGY_PROFILES[profile_key]
    beats_raw = split_into_expressive_beats(text, max_beats=max_beats)
    if not beats_raw:
        return []

    speed_contrast = float(profile.get("speed_contrast", 1.25))
    contrast_scale = float(profile.get("contrast_scale", 1.25))
    directed: list[dict[str, Any]] = []
    beat_count = len(beats_raw)
    prev_intent: str | None = None
    same_intent_streak = 0
    for b_idx, beat_raw in enumerate(beats_raw):
        intent = classify_beat_intent(
            beat_raw,
            role=role,
            beat_index=b_idx,
            beat_count=beat_count,
            scene_index=scene_index,
            total_scenes=total_scenes,
            speaker_gender=speaker_gender,
            voice_persona=voice_persona,
            explicit_intent=explicit_intent if (b_idx == 0 or beat_count == 1) else None,
        )
        spec = _INTENT_SPECS[intent]
        spoken_text = inject_cosyvoice_prosody_tokens(
            beat_raw,
            intent=intent,
            beat_index=b_idx,
            beat_count=beat_count,
            enable_tokens=enable_control_tokens,
        )
        instruct = build_beat_instruct(
            language=language,
            intent=intent,
            energy_profile=profile_key,
            speaker_gender=speaker_gender,
            voice_persona=voice_persona,
            persona_style_hint=persona_style_hint,
            custom_instruct=custom_instruct,
        )
        if intent == prev_intent:
            same_intent_streak += 1
        else:
            same_intent_streak = 0
            prev_intent = intent
        # Subtle anti-monotony crescendo/tempo nudge so adjacent same-intent beats never sound flat
        streak_speed_nudge = (0.018 if same_intent_streak % 2 == 1 else -0.012) if same_intent_streak > 0 else 0.0
        streak_gain_nudge = (0.35 if same_intent_streak % 2 == 1 else -0.25) if same_intent_streak > 0 else 0.0
        raw_speed = 1.0 + (float(spec["speed"]) - 1.0) * speed_contrast + float(profile["speed_offset"]) + streak_speed_nudge
        speed = round(max(0.84, min(1.18, raw_speed)), 3)
        raw_gain = float(spec["gain_db"]) * contrast_scale + float(profile["gain_offset_db"]) + streak_gain_nudge
        gain_db = round(max(-2.8, min(3.2, raw_gain)), 2)
        if b_idx < beat_count - 1:
            base_pause = int(round(float(spec["pause_ms"]) * float(profile["pause_scale"])))
            pause_ms = max(85, min(420, base_pause))
        else:
            intent_scene_pause = int(round(float(spec["pause_ms"]) * float(profile["pause_scale"])))
            pause_ms = max(0, int(round(0.55 * int(scene_pause_after_ms) + 0.45 * intent_scene_pause)))
        directed.append({
            "scene_index": int(scene_index),
            "beat_index": int(b_idx),
            "beat_count": int(beat_count),
            "role": str(role or ""),
            "speaker": str(speaker or ""),
            "speaker_name": str(speaker_name or ""),
            "speaker_gender": str(speaker_gender or ""),
            "voice_persona": str(voice_persona or ""),
            "stereo_pan": round(max(-0.85, min(0.85, float(stereo_pan))), 3),
            "intent": intent,
            "raw_text": beat_raw,
            "clean_text": strip_expressive_markup(beat_raw),
            "spoken_text": spoken_text,
            "has_control_tokens": has_cosyvoice_control_tokens(spoken_text),
            "instruct": instruct,
            "speed": speed,
            "gain_db": gain_db,
            "pause_after_ms": pause_ms,
        })
    return directed


def direct_narration_script(
    segment_payload: Sequence[Mapping[str, Any]],
    *,
    language: str = "zh-CN",
    energy_profile: str | None = None,
    enable_control_tokens: bool = True,
    max_beats_per_scene: int = 3,
) -> dict[str, Any]:
    """Direct an entire multi-scene narration script into a beat-level expressive performance plan."""
    profile_key = resolve_energy_profile(energy_profile, language=language)
    active_scenes = [
        item for item in segment_payload if str(item.get("text") or "").strip()
    ]
    total_scenes = len(active_scenes)
    all_beats: list[dict[str, Any]] = []
    scenes_meta: list[dict[str, Any]] = []

    for s_idx, item in enumerate(active_scenes, start=1):
        scene_beats = direct_scene_beats(
            str(item.get("text") or "").strip(),
            language=language,
            role=item.get("role"),
            scene_index=s_idx,
            total_scenes=total_scenes,
            scene_pause_after_ms=max(0, int(item.get("pause_after_ms", 240))),
            energy_profile=item.get("energy_profile") or profile_key,
            speaker=item.get("speaker"),
            speaker_name=item.get("speaker_name"),
            speaker_gender=item.get("speaker_gender"),
            voice_persona=item.get("voice_persona"),
            persona_style_hint=item.get("persona_style_hint"),
            explicit_intent=item.get("beat_intent") or item.get("intent"),
            stereo_pan=float(item.get("stereo_pan", 0.0) or 0.0),
            custom_instruct=item.get("tts_instruct"),
            enable_control_tokens=enable_control_tokens,
            max_beats=max_beats_per_scene,
        )
        start_b = len(all_beats)
        all_beats.extend(scene_beats)
        scenes_meta.append({
            "scene_index": s_idx,
            "role": str(item.get("role") or ""),
            "clean_text": strip_expressive_markup(str(item.get("text") or "").strip()),
            "beat_start": start_b,
            "beat_end": len(all_beats),
            "intents": [b["intent"] for b in scene_beats],
        })

    speeds = [b["speed"] for b in all_beats] or [1.0]
    gains = [b["gain_db"] for b in all_beats] or [0.0]
    return {
        "energy_profile": profile_key,
        "recommended_persona": resolve_default_persona_for_profile(profile_key, language=language),
        "scene_count": total_scenes,
        "beat_count": len(all_beats),
        "intent_sequence": [b["intent"] for b in all_beats],
        "speed_range": [min(speeds), max(speeds)],
        "gain_db_range": [min(gains), max(gains)],
        "control_token_beats": sum(1 for b in all_beats if b["has_control_tokens"]),
        "scenes": scenes_meta,
        "beats": all_beats,
    }
