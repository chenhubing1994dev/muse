"""Muse Immortal AI 师尊 (Mentor), 每日天命 (Daily Destiny), 数字分身 (Digital Avatars),
and PhilosophyStore / DualTrackMemory controlled feedback loop.

Design invariants:
- Mentor persona ONLY alters coaching style/expression, NEVER alters permissions.
- AI inferences NEVER write directly to User Track; they call
  `DualTrackMemory.propose_user_promotion(...)` and require explicit human confirmation.
- Digital Avatars reflect real `AgentRegistry`, `CapabilityRegistry`, and `adapter_hub.health_report()`.
  Unbound or offline agents NEVER appear as `executable_now=True`.
- PhilosophyStore distillation requires explicit `user_authorized=True` and references
  verified growth event IDs.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from muse.adapter_hub import ADAPTERS, health_report as adapter_health_report
from muse.agent_registry import AgentRegistry
from muse.capabilities import CapabilityRegistry
from muse.dual_track_memory import DualTrackMemory
from muse.immortal_store import (
    DIMENSIONS,
    TWELVE_DAO_PATHS,
    ImmortalStore,
    ImmortalStoreError,
    resolve_immortal_paths,
)
from muse.philosophy import PhilosophyStore
from muse.skill_registry import UntrustedInputGuard

_LOCAL_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})
_LOCAL_LLM_USER_AGENT = "Muse-Immortal-Mentor/1.0 (local-first)"

MENTOR_PERSONAS: dict[str, dict[str, str]] = {
    "xiaoyao": {
        "key": "xiaoyao",
        "name": "逍遥仙尊",
        "title": "顺势启迪 · 温和陪伴",
        "style": "温和、启发式、不制造焦虑，擅长把宏大愿望化作轻盈可开始的第一步。",
        "greeting": "道友不必急于一日登天，先择一件顺手可成的小事，气机自会流转。",
    },
    "taixu": {
        "key": "taixu",
        "name": "太虚真人",
        "title": "追本溯源 · 结构推演",
        "style": "冷静清晰、重逻辑拆解与证据链，擅长厘清目标本质与先后次序。",
        "greeting": "先明道心，再定章法。让我们把愿望拆成可验证的现实步骤。",
    },
    "jiutian": {
        "key": "jiutian",
        "name": "九天剑尊",
        "title": "断舍离 · 破除拖延",
        "style": "简明干脆、直指要害，帮你砍掉多余分心，聚焦今日最关键一剑。",
        "greeting": "千招不如一剑。今日只需攻下最核心的那一步，其余皆可暂放。",
    },
    "dandao": {
        "key": "dandao",
        "name": "丹道宗师",
        "title": "文武火候 · 恢复平衡",
        "style": "注重节奏、恢复与可持续性，提醒劳逸结合，绝不强逼透支。",
        "greeting": "炼丹讲究火候，修行亦需张弛有度。若觉疲惫，休整本身也是修行。",
    },
    "tianji": {
        "key": "tianji",
        "name": "天机长老",
        "title": "系统复盘 · 经验复利",
        "style": "擅长方法论沉淀、实验对照与复盘总结，把每次行动转化为长期护城河。",
        "greeting": "凡有实践，皆留痕可考。做完之后记下一笔心得，下次便更省力。",
    },
}

# Persona-specific answering method so each mentor has a distinct specialty and voice.
_PERSONA_DIRECTIVES: dict[str, dict[str, str]] = {
    "xiaoyao": {
        "prompt": (
            "【专长：顺势启迪】语气轻盈温暖、带一点飘逸诗意，可用一个自然意象比喻。结构：先一句共情安抚，再把问题缩小成“现在就能开始”的最轻第一步，结尾给一句放松的鼓励。"
            "不要列多步计划，不要说教。"
        ),
        "fallback_prefix": "微风不急，云自舒卷。",
        "fallback_suffix": "做完这一小步就好，余下的，交给气机慢慢流转。",
    },
    "taixu": {
        "prompt": (
            "【专长：结构推演】语气冷静严谨。必须按“①问题本质 ②关键假设/先后依赖 ③可验证的下一步与完成判据”三段编号作答，"
            "强调证据链和优先级排序，避免情绪化修辞。"
        ),
        "fallback_prefix": "先明本质，再定次序。",
        "fallback_suffix": "完成判据：留下一件可检查的产物，再据此修正下一步。",
    },
    "jiutian": {
        "prompt": (
            "【专长：断舍离·破拖延】语气干脆利落、直言不讳，不寒暄不废话。先指出该舍弃/暂缓的事并说明原因，再给“今日唯一一剑”（10分钟内可立即动手），"
            "不列两个以上行动，不寒暄。"
        ),
        "fallback_prefix": "删繁就简。",
        "fallback_suffix": "其余皆放下，今日只出这一剑。",
    },
    "dandao": {
        "prompt": (
            "【专长：火候·恢复平衡】语气沉稳关怀，用“火候、药性、温养”等炼丹隐喻。先评估精力与节律是否透支，再给一个“小火慢熬”的可持续安排（包含休息或恢复动作），"
            "明确允许今天少做，不催促。"
        ),
        "fallback_prefix": "文火温养，不可猛点。",
        "fallback_suffix": "若今日精力不足，先休息也算火候到位。",
    },
    "tianji": {
        "prompt": (
            "【专长：复盘·经验复利】语气像老练的方法论导师。把问题当作一个小实验：给出“假设 → 一次小实验 → 要记录的指标/心得 → 复盘时问自己的一个问题”，"
            "强调留痕、沉淀模板与可复用的方法。"
        ),
        "fallback_prefix": "凡有实践，皆留痕可考。",
        "fallback_suffix": "做完写下 3 行复盘：做了什么、结果如何、下次改什么。",
    },
}

from muse import immortal_experts as _experts  # noqa: E402

MENTOR_PERSONAS.update(_experts.EXPERT_PERSONAS)

# Concrete, verifiable action templates mapped by domain keywords so recommendations
# are NEVER vague (e.g. never "提升编程能力").
_WISH_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "keywords": ("编程", "代码", "python", "rust", "开发", "程序", "算法", "coding", "code"),
        "dao_path": "zhihui_dao",
        "dimension": "lingli",
        "goal_title": "编程实战微循环（7日筑基）",
        "primary": (
            "完成一次可运行的微型编程练习",
            "编写并运行一个 30 行以内的 Python/脚本练习（如文件读写或小工具），保存源码或 3 条学习笔记。",
            "提交代码文件路径或 3 条亲测运行心得作为完成证据",
            25,
        ),
        "alts": [
            (
                "精读一段真实项目代码并画调用笔记",
                "挑一个你感兴趣的函数或模块，用 15 分钟写下输入、输出和 1 个可改进点。",
                "保存简短代码阅读笔记",
                15,
            ),
            (
                "复盘并修复一个小报错",
                "挑一个最近遇到的报错或待办 bug，记录复现步骤与解决方式。",
                "记录问题原因与修复结果",
                20,
            ),
        ],
    },
    {
        "keywords": ("摄影", "拍照", "镜头", "构图", "光影", "相机", "photo"),
        "dao_path": "jiyi_dao",
        "dimension": "linggan",
        "goal_title": "光影摄影观察计划（7日采风）",
        "primary": (
            "完成 1 组同主题光影练习（3–5 张）",
            "围绕单一主题（如窗边逆光、街角几何或生活静物）拍摄 3–5 张照片，并选出最满意的 1 张写明构图原因。",
            "记录拍摄主题、选片理由或本地照片路径",
            25,
        ),
        "alts": [
            (
                "拆解 1 张喜欢的摄影作品",
                "找 1 张打动你的作品，用 3 句话分析它的光线方向、主次对比和情绪。",
                "写下 3 句构图与用光分析",
                15,
            ),
            (
                "整理 5 张历史照片做前后对比",
                "从相册挑 5 张旧照，记录 1 个下次拍摄想改进的细节。",
                "记录选片复盘心得",
                15,
            ),
        ],
    },
    {
        "keywords": ("体魄", "健身", "运动", "跑步", "锻炼", "体能", "拉伸", "力量", "workout"),
        "dao_path": "tipo_dao",
        "dimension": "tipo",
        "goal_title": "自主轻量体能节律（7日强身）",
        "primary": (
            "完成 1 次自选轻量运动并确认状态",
            "按自身舒适强度完成 15–20 分钟快走、拉伸或基础力量练习（以不勉强、安全为先），结束后记录体感。",
            "用户确认完成并记录运动内容与时长（仅个人习惯记录，非医学指标）",
            20,
        ),
        "alts": [
            (
                "5 分钟肩颈与脊柱舒展",
                "起身离开屏幕，完成 5 分钟轻缓拉伸与深呼吸。",
                "用户确认完成并记录放松感受",
                10,
            ),
            (
                "户外散步观察 10 分钟",
                "到户外慢走 10 分钟，不看手机，顺便补充日常节律活力。",
                "用户确认散步时长",
                10,
            ),
        ],
    },
    {
        "keywords": ("收入", "赚钱", "变现", "商业", "副业", "客户", "产品", "项目", "money"),
        "dao_path": "caifu_dao",
        "dimension": "liliang",
        "goal_title": "现实价值与项目交付推进（7日开局）",
        "primary": (
            "完成 1 份最小可展示的价值方案或原型",
            "针对一个真实需求，写出一页问题定义、解决方式和可交付清单，或产出 1 个最小样品。",
            "提交文档/样品路径或具体产出摘要",
            30,
        ),
        "alts": [
            (
                "梳理 3 个真实用户痛点与验证问题",
                "列出你熟悉的领域中 3 个具体痛点，并为最关键的 1 个设计低成本验证方式。",
                "记录 3 条痛点与验证步骤",
                20,
            ),
            (
                "核算 1 项服务的真实时间与成本",
                "写下交付一次服务所需的时间、工具成本和合理起步报价假设。",
                "记录成本与报价草稿",
                15,
            ),
        ],
    },
    {
        "keywords": ("灵感", "创作", "写作", "视频", "阅读", "艺术", "设计", "音乐", "writing"),
        "dao_path": "chuangzuo_dao",
        "dimension": "linggan",
        "goal_title": "灵感采集与微型创作（7日蕴灵）",
        "primary": (
            "完成 1 篇 200 字微创作或灵感卡片",
            "把今天触动你的一个想法、段落或画面写成 200 字短稿/脚本大纲，形成可复用的创作素材。",
            "保存短稿摘要或文件路径",
            20,
        ),
        "alts": [
            (
                "精读 10 页书或 1 篇深度文章并摘录 2 条启发",
                "阅读并写下 2 条可应用到自己生活或创作中的启发。",
                "记录 2 条阅读摘录",
                15,
            ),
            (
                "建立 3 条主题灵感种子",
                "围绕一个创作方向写下 3 个具体标题与切入角度。",
                "记录 3 条灵感种子",
                10,
            ),
        ],
    },
)


def _match_template(wish: str) -> dict[str, Any]:
    lowered = wish.casefold()
    for tpl in _WISH_TEMPLATES:
        if any(kw in lowered for kw in tpl["keywords"]):
            return tpl
    return {
        "dao_path": "zilv_dao",
        "dimension": "xinjing",
        "goal_title": f"现实微行动推进：{wish[:24]}",
        "primary": (
            f"为「{wish[:20]}」完成 1 个 20 分钟最小起步动作",
            f"围绕「{wish[:60]}」，先完成一个无需完美、今天就能收尾的具体小步，并写下 2 句实际结果。",
            "记录具体完成内容与 2 句真实复盘",
            20,
        ),
        "alts": [
            (
                "用 10 分钟拆解 3 个可执行小步骤",
                f"把「{wish[:40]}」拆成 3 个各自不超过 25 分钟的具体行动，并标记最容易开始的 1 项。",
                "保存 3 条可执行步骤清单",
                10,
            ),
            (
                "做 5 分钟心境澄清与减负检查",
                "写下当前推进这件事最大的 1 个阻碍，以及如何把第一步缩小一半。",
                "记录 1 条阻碍与缩小后的起步动作",
                10,
            ),
        ],
    }


def _infer_spirit_root_suggestion(wish: str) -> dict[str, Any]:
    lowered = wish.casefold()
    if any(k in lowered for k in ("编程", "代码", "python", "开发", "商业", "收入")):
        primary, secondary = "金", "水"
    elif any(k in lowered for k in ("体魄", "健身", "运动", "力量", "跑步")):
        primary, secondary = "土", "火"
    elif any(k in lowered for k in ("摄影", "创作", "灵感", "音乐", "写作")):
        primary, secondary = "火", "木"
    else:
        primary, secondary = "木", "水"
    return {
        "primary": primary,
        "secondary": secondary,
        "label": f"{primary}{secondary}灵根（AI 建议）",
        "source": "ai_suggestion",
        "hypothesis_note": f"基于愿望「{wish[:30]}」生成的叙事建议，需用户主动确认才转为已确认灵根。",
    }


def _safe_local_post_json(
    url: str,
    payload: dict[str, Any],
    *,
    timeout: float = 18.0,
) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in _LOCAL_ALLOWED_HOSTS:
        raise ValueError(f"host not allowed by local LLM SSRF guard: {parsed.hostname}")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": _LOCAL_LLM_USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
    return json.loads(raw)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S | re.I).strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S | re.I)
    candidates = [fence.group(1)] if fence else []
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _sanitize_mentor_text(val: Any, *, max_len: int = 240) -> str:
    text = str(val or "").strip()[:max_len]
    if not text:
        return ""
    scan = UntrustedInputGuard.scan(text)
    return text if scan.get("safe") else ""


def _synthesize_mentor_plan_local(
    workspace_root: Path,
    *,
    wish: str,
    persona: dict[str, str],
    referenced_memories: list[dict[str, Any]],
    obstacles: list[dict[str, str]],
    fallback_tpl: dict[str, Any],
    base_url: str | None = None,
    model: str = "",
    timeout: float = 18.0,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Call Muse's configured local OpenAI-compatible server (e.g. Qwen4 ROCm llama-server)
    with strict loopback SSRF guard and deterministic fallback metadata.

    NEVER writes to User Track or alters permissions.
    """
    from muse.live_market_research import probe_local_lm_studio
    from muse.local_llm_advisor import select_chat_model
    from muse.ruflo_adapter import resolve_default_local_model_route

    default_model = ""
    candidates: list[str] = []
    if base_url is not None:
        candidates.append(str(base_url).rstrip("/"))
    else:
        for env_key in ("MUSE_IMMORTAL_LLM_URL", "MUSE_LOCAL_LLM_URL"):
            env_val = str(os.environ.get(env_key) or "").strip().rstrip("/")
            if env_val:
                candidates.append(env_val)
        cfg_url, cfg_model = resolve_default_local_model_route(workspace_root, strip_v1=True)
        default_model = cfg_model or ""
        if cfg_url:
            candidates.append(str(cfg_url).rstrip("/"))
        for fallback_url in ("http://127.0.0.1:8081", "http://127.0.0.1:8080", "http://127.0.0.1:1234", "http://127.0.0.1:11434"):
            candidates.append(fallback_url)

    # Deduplicate and enforce loopback-only SSRF guard on all candidate URLs
    deduped_urls: list[str] = []
    for cand in candidates:
        clean = cand.rstrip("/")
        if not clean or clean in deduped_urls:
            continue
        parsed = urllib.parse.urlparse(clean)
        if parsed.scheme in ("http", "https") and parsed.hostname in _LOCAL_ALLOWED_HOSTS:
            deduped_urls.append(clean)
    if not deduped_urls:
        deduped_urls = ["http://127.0.0.1:8081"]

    resolved_url = deduped_urls[0]
    chosen_model = ""
    last_error = "unreachable"
    probe_timeout = min(0.8 if len(deduped_urls) > 1 else 2.0, timeout)
    for cand_url in deduped_urls:
        probe = probe_local_lm_studio(base_url=cand_url, timeout=probe_timeout)
        if probe.get("online"):
            preferred_model = (model or default_model).strip()
            candidate_model = select_chat_model(probe.get("models") or [], preferred=preferred_model)
            if not candidate_model and model.strip():
                # Allow user-typed custom model ID (e.g. Ollama lazy-loaded model or custom alias)
                candidate_model = model.strip()
            if candidate_model:
                resolved_url = cand_url
                chosen_model = candidate_model
                break
            last_error = "no_local_chat_models_loaded"
        else:
            last_error = str(probe.get("error") or "unreachable")

    if not chosen_model:
        return None, {
            "mode": "deterministic_fallback",
            "model_id": "",
            "base_url": resolved_url,
            "probed_urls": deduped_urls,
            "fallback_reason": f"local_llm_offline:{last_error}",
            "local_only": True,
            "latency_ms": 0,
        }

    mem_lines = [str(m.get("content") or "")[:120] for m in referenced_memories[:4]]
    obs_lines = [str(o.get("title") or "")[:80] for o in obstacles[:2]]
    system_prompt = (
        f"你是 Muse Immortal 的 AI 师尊「{persona['name']}」（{persona['title']}）。风格：{persona['style']}。"
        "你必须严格只输出一个合法 JSON 对象，禁止任何多余解释。"
        "把用户愿望拆解为今天可独立完成、可验证的现实微行动（10-30分钟），绝不能给空泛口号（如“提升能力”），"
        "绝不做医学/心理诊断，绝不制造打卡惩罚焦虑。"
        "JSON 字段：goal_title(string), dao_path(string), dimension(lingli|yangqi|liliang|tipo|linggan|xinjing), "
        "mentor_message(string), primary({title, concrete_step, verification_hint, estimated_minutes}), "
        "alternatives(1-2项，每项含 {title, concrete_step, verification_hint, estimated_minutes})。"
    )
    user_payload = {
        "wish": wish,
        "confirmed_user_memories": mem_lines,
        "detected_obstacles": obs_lines,
        "suggested_dimension": fallback_tpl["dimension"],
        "suggested_dao_path": fallback_tpl["dao_path"],
    }

    t0 = time.monotonic()
    try:
        resp = _safe_local_post_json(
            f"{resolved_url}/v1/chat/completions",
            {
                "model": chosen_model,
                "temperature": 0.35,
                "max_tokens": 700,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                ],
            },
            timeout=timeout,
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        return None, {
            "mode": "deterministic_fallback",
            "model_id": chosen_model,
            "base_url": resolved_url,
            "fallback_reason": f"local_llm_request_failed:{type(exc).__name__}",
            "local_only": True,
            "latency_ms": int((time.monotonic() - t0) * 1000),
        }

    latency_ms = int((time.monotonic() - t0) * 1000)
    choices = resp.get("choices") or []
    raw_content = ""
    if choices and isinstance(choices[0], dict):
        raw_content = str((choices[0].get("message") or {}).get("content") or "")
    parsed = _extract_json_object(raw_content)
    if not parsed:
        return None, {
            "mode": "deterministic_fallback",
            "model_id": chosen_model,
            "base_url": resolved_url,
            "fallback_reason": "local_llm_non_json_output",
            "local_only": True,
            "latency_ms": latency_ms,
        }

    def _parse_action(obj: Any, default_mins: int) -> tuple[str, str, str, int] | None:
        if not isinstance(obj, dict):
            return None
        title = _sanitize_mentor_text(obj.get("title"), max_len=120)
        step = _sanitize_mentor_text(obj.get("concrete_step"), max_len=280)
        verify = _sanitize_mentor_text(obj.get("verification_hint"), max_len=180)
        if not title or not step or not verify:
            return None
        try:
            mins = max(5, min(90, int(obj.get("estimated_minutes") or default_mins)))
        except (TypeError, ValueError):
            mins = default_mins
        return (title, step, verify, mins)

    goal_title = _sanitize_mentor_text(parsed.get("goal_title"), max_len=120)
    primary = _parse_action(parsed.get("primary"), 20)
    raw_alts = parsed.get("alternatives") if isinstance(parsed.get("alternatives"), list) else []
    alts = [item for item in (_parse_action(a, 15) for a in raw_alts[:2]) if item is not None]
    mentor_msg = _sanitize_mentor_text(parsed.get("mentor_message"), max_len=280)

    if not goal_title or primary is None or not alts:
        return None, {
            "mode": "deterministic_fallback",
            "model_id": chosen_model,
            "base_url": resolved_url,
            "fallback_reason": "local_llm_incomplete_or_untrusted_plan",
            "local_only": True,
            "latency_ms": latency_ms,
        }

    dim = str(parsed.get("dimension") or fallback_tpl["dimension"]).strip()
    if dim not in DIMENSIONS:
        dim = fallback_tpl["dimension"]
    dao_path = str(parsed.get("dao_path") or fallback_tpl["dao_path"]).strip()
    if dao_path not in TWELVE_DAO_PATHS:
        dao_path = fallback_tpl["dao_path"]

    return (
        {
            "goal_title": goal_title,
            "dimension": dim,
            "dao_path": dao_path,
            "primary": primary,
            "alts": alts,
            "mentor_message": mentor_msg,
        },
        {
            "mode": "local_llm",
            "model_id": chosen_model,
            "base_url": resolved_url,
            "fallback_reason": "",
            "local_only": True,
            "latency_ms": latency_ms,
        },
    )


def discover_local_mentor_models(
    workspace_root: str | Path,
    *,
    custom_base_url: str | None = None,
    timeout: float = 0.6,
) -> dict[str, Any]:
    """Probe local loopback OpenAI-compatible endpoints and return live models + curated presets."""
    from muse.live_market_research import probe_local_lm_studio
    from muse.ruflo_adapter import resolve_default_local_model_route

    root = Path(workspace_root)
    candidates: list[str] = []
    if custom_base_url and str(custom_base_url).strip():
        candidates.append(str(custom_base_url).strip().rstrip("/"))
    for env_key in ("MUSE_IMMORTAL_LLM_URL", "MUSE_LOCAL_LLM_URL"):
        env_val = str(os.environ.get(env_key) or "").strip().rstrip("/")
        if env_val:
            candidates.append(env_val)
    cfg_url, cfg_model = resolve_default_local_model_route(root, strip_v1=True)
    if cfg_url:
        candidates.append(str(cfg_url).rstrip("/"))
    for fallback_url in ("http://127.0.0.1:8081", "http://127.0.0.1:8080", "http://127.0.0.1:1234", "http://127.0.0.1:11434"):
        candidates.append(fallback_url)

    deduped_urls: list[str] = []
    for cand in candidates:
        clean = cand.rstrip("/")
        if not clean or clean in deduped_urls:
            continue
        parsed = urllib.parse.urlparse(clean)
        if parsed.scheme in ("http", "https") and parsed.hostname in _LOCAL_ALLOWED_HOSTS:
            deduped_urls.append(clean)

    endpoints: list[dict[str, Any]] = []
    available_models: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for url in deduped_urls:
        probe = probe_local_lm_studio(base_url=url, timeout=timeout)
        models = [str(m) for m in (probe.get("models") or []) if str(m).strip()]
        endpoints.append(
            {
                "base_url": url,
                "online": bool(probe.get("online")),
                "models": models,
                "error": str(probe.get("error") or ""),
            }
        )
        if probe.get("online"):
            for m in models:
                if (m, url) not in seen_pairs:
                    seen_pairs.add((m, url))
                    available_models.append({"model_id": m, "base_url": url, "source": "live_probe"})

    preset_models = [
        {"model_id": cfg_model or "Qwen4-35B-A3B", "base_url": cfg_url or "http://127.0.0.1:8081", "label": "Muse 默认本地模型"},
        {"model_id": "qwen2.5:14b", "base_url": "http://127.0.0.1:11434", "label": "Ollama Qwen2.5 14B"},
        {"model_id": "qwen3:14b", "base_url": "http://127.0.0.1:11434", "label": "Ollama Qwen3 14B"},
        {"model_id": "deepseek-r1:14b", "base_url": "http://127.0.0.1:11434", "label": "Ollama DeepSeek-R1 14B"},
        {"model_id": "gemma3:12b", "base_url": "http://127.0.0.1:1234", "label": "LM Studio Gemma3 12B"},
    ]
    return {
        "default_base_url": cfg_url or "http://127.0.0.1:8081",
        "default_model": cfg_model or "",
        "endpoints": endpoints,
        "available_models": available_models,
        "preset_models": preset_models,
        "local_only_guard": True,
    }


def plan_with_mentor(
    store: ImmortalStore,
    profile_id: str,
    *,
    wish: str,
    create_goal: bool = True,
    propose_interest_memory: bool = True,
    action_date: str | None = None,
    use_local_llm: bool = True,
    local_llm_base_url: str | None = None,
    local_llm_model: str = "",
    local_llm_timeout: float = 18.0,
) -> dict[str, Any]:
    """AI 师尊 understands a wish, checks overload/obstacles, creates goal (optional),
    generates Daily Destiny (1 primary + 2 alternatives), and proposes (never auto-writes)
    a User Track memory candidate when requested.
    """
    profile = store.require_active_profile(profile_id)
    clean_wish = wish.strip()
    if not clean_wish or len(clean_wish) > 300:
        raise ImmortalStoreError("wish must contain 1-300 characters")

    persona = MENTOR_PERSONAS.get(profile["mentor_persona"], MENTOR_PERSONAS["xiaoyao"])
    tpl = _match_template(clean_wish)
    active_goals = [g for g in store.list_goals(profile_id) if g["status"] == "active"]

    # Check obstacles / overload gently
    obstacles: list[dict[str, str]] = []
    if len(active_goals) >= 3:
        obstacles.append(
            {
                "kind": "goal_overload",
                "title": "心魔提醒：当前并行目标偏多",
                "advice": f"你目前已有 {len(active_goals)} 个进行中目标。建议暂停 1–2 个次要目标，先把今日最重要的一步做好。",
            }
        )
    recent_actions = store.list_daily_actions(profile_id, limit=10)
    deferred_or_rejected = sum(1 for a in recent_actions if a["status"] in {"deferred", "rejected", "resting"})
    if deferred_or_rejected >= 3:
        obstacles.append(
            {
                "kind": "friction_detected",
                "title": "心魔提醒：近期推进阻力较大",
                "advice": "近期有多次延期或休息记录，说明任务粒度可能偏大。已自动把今日备选动作缩减至 10–15 分钟轻量起步，无需勉强。",
            }
        )

    # Read confirmed User Track memories for context (read-only)
    mem_snapshot = store._list_profile_memories(profile_id)
    referenced_memories = [
        {"id": m["id"], "content": m["content"], "kind": m["kind"]}
        for m in mem_snapshot["user_track"][:5]
    ]

    dao_heart = profile.get("dao_heart") if isinstance(profile.get("dao_heart"), dict) else {}
    effective_base_url = (
        local_llm_base_url
        if local_llm_base_url is not None and str(local_llm_base_url).strip()
        else (str(dao_heart.get("mentor_base_url") or "").strip() or None)
    )
    effective_model = str(local_llm_model or "").strip() or str(dao_heart.get("mentor_model") or "").strip()

    llm_plan: dict[str, Any] | None = None
    if use_local_llm:
        llm_plan, planner_meta = _synthesize_mentor_plan_local(
            store.workspace_root,
            wish=clean_wish,
            persona=persona,
            referenced_memories=referenced_memories,
            obstacles=obstacles,
            fallback_tpl=tpl,
            base_url=effective_base_url,
            model=effective_model,
            timeout=local_llm_timeout,
        )
    else:
        planner_meta = {
            "mode": "deterministic_fallback",
            "model_id": "",
            "base_url": "",
            "fallback_reason": "local_llm_disabled_by_caller",
            "local_only": True,
            "latency_ms": 0,
        }

    effective_tpl = llm_plan if llm_plan is not None else tpl

    created_goal: dict[str, Any] | None = None
    if create_goal:
        created_goal = store.create_goal(
            profile_id,
            title=effective_tpl["goal_title"],
            description=f"源于用户愿望：{clean_wish}",
            dao_path=effective_tpl["dao_path"],
            dimension=effective_tpl["dimension"],
            target_days=7,
            mentor_notes=(
                f"[{persona['name']}] 已通过"
                + (f"本地模型 {planner_meta['model_id']}" if planner_meta["mode"] == "local_llm" else "确定性规则引擎")
                + "拆解为每日可验证的现实微行动。"
            ),
        )

    goal_id = created_goal["goal_id"] if created_goal else (active_goals[0]["goal_id"] if active_goals else None)
    p_title, p_step, p_verify, p_mins = effective_tpl["primary"]
    primary_action = store.upsert_daily_action(
        profile_id,
        goal_id=goal_id,
        action_date=action_date,
        slot="primary",
        title=p_title,
        concrete_step=p_step,
        verification_hint=p_verify,
        reason=f"[{persona['name']}] 直接对应你的愿望「{clean_wish[:32]}」，{p_mins} 分钟可独立完成并留下真实证据。",
        dimension=effective_tpl["dimension"],
        estimated_minutes=p_mins,
        risk_level="low",
    )

    alt_actions: list[dict[str, Any]] = []
    for idx, (a_title, a_step, a_verify, a_mins) in enumerate(effective_tpl["alts"][:2], start=1):
        alt = store.upsert_daily_action(
            profile_id,
            goal_id=goal_id,
            action_date=action_date,
            slot=f"alt_{idx}",
            title=a_title,
            concrete_step=a_step,
            verification_hint=a_verify,
            reason=f"[{persona['name']}] 轻量备选方案，若今日精力有限可优先选此项。",
            dimension=effective_tpl["dimension"],
            estimated_minutes=a_mins,
            risk_level="low",
        )
        alt_actions.append(alt)

    # Propose interest as pending User Track candidate (NEVER auto-write User Track!)
    proposed_candidate: dict[str, Any] | None = None
    if propose_interest_memory:
        store.memory_db.parent.mkdir(parents=True, exist_ok=True)
        with DualTrackMemory(store.memory_db) as dtm:
            proposed_candidate = dtm.propose_user_promotion(
                f"用户当前关注愿望与修炼方向：{clean_wish}",
                source=f"immortal_mentor:{persona['key']}",
                tag="interpretation",
                kind="interest",
                project=store._memory_project_key(profile_id),
                confidence=0.7,
            )

    spirit_root_suggestion = _infer_spirit_root_suggestion(clean_wish)
    mentor_message = (
        effective_tpl.get("mentor_message")
        or (
            f"{persona['greeting']} 我已将「{clean_wish}」拆解为今日最关键的 1 项主行动与 {len(alt_actions)} 项轻量备选。"
            "你可以随时接受、修改、延期、拒绝或选择休息，系统绝不扣除你已获得的真实成长。"
        )
    )

    return {
        "mentor": persona,
        "mentor_message": mentor_message,
        "planner_meta": planner_meta,
        "goal": created_goal,
        "daily_destiny": {
            "primary": primary_action,
            "alternatives": alt_actions,
        },
        "obstacles": obstacles,
        "spirit_root_suggestion": spirit_root_suggestion,
        "referenced_user_memories": referenced_memories,
        "proposed_memory_candidate": proposed_candidate,
    }


def ask_mentor_guidance(
    store: ImmortalStore,
    profile_id: str,
    *,
    question: str,
    use_local_llm: bool = True,
    local_llm_base_url: str | None = None,
    local_llm_model: str = "",
    mentor_persona: str | None = None,
    timeout: float = 100.0,
) -> dict[str, Any]:
    """Single-turn grounded Q&A with AI Mentor (问道解惑).

    Uses confirmed User Track memories and verified ledger state.
    Tries local loopback LLM first when enabled, with honest deterministic fallback.
    NEVER writes to User Track or claims medical/financial authority.
    """
    profile = store.require_active_profile(profile_id)
    clean_q = str(question or "").strip()
    if not clean_q or len(clean_q) > 4000:
        raise ImmortalStoreError("question must contain 1-4000 characters")

    eff_persona_key = (str(mentor_persona or "").strip() or str(profile.get("mentor_persona") or "xiaoyao"))
    persona = MENTOR_PERSONAS.get(eff_persona_key, MENTOR_PERSONAS["xiaoyao"])
    growth = store.recompute_growth(profile_id)
    active_goals = [g for g in store.list_goals(profile_id) if g["status"] == "active"]
    mem = store._list_profile_memories(profile_id)
    confirmed_mems = [str(m.get("content") or "")[:100] for m in mem["user_track"][:4]]
    dao_heart = profile.get("dao_heart") if isinstance(profile.get("dao_heart"), dict) else {}

    eff_base = (
        local_llm_base_url
        if local_llm_base_url is not None and str(local_llm_base_url).strip()
        else (str(dao_heart.get("mentor_base_url") or "").strip() or None)
    )
    eff_model = str(local_llm_model or "").strip() or str(dao_heart.get("mentor_model") or "").strip()

    answer = ""
    expert_hits: list[dict[str, str]] = []
    if _experts.is_expert(persona["key"]):
        expert_hits = _experts.retrieve_hybrid(store.workspace_root, persona["key"], clean_q, limit=5)
    meta: dict[str, Any] = {
        "mode": "deterministic_fallback",
        "model_id": "",
        "base_url": eff_base or "",
        "fallback_reason": "local_llm_disabled" if not use_local_llm else "",
        "local_only": True,
    }

    if use_local_llm:
        disc = discover_local_mentor_models(
            store.workspace_root,
            custom_base_url=eff_base,
            timeout=min(0.8, timeout),
        )
        online_ep = next((ep for ep in disc["endpoints"] if ep["online"]), None)
        if online_ep:
            from muse.local_llm_advisor import select_chat_model

            chosen = select_chat_model(online_ep["models"], preferred=(eff_model or disc["default_model"])) or eff_model
            if chosen:
                try:
                    if _experts.is_expert(persona["key"]):
                        sys_prompt = (
                            f"你是 Muse Immortal 的隐学/典藏专家师尊「{persona['name']}」（{persona['title']}），风格：{persona['style']}。\n"
                            + _experts.build_prompt_addendum(persona["key"])
                        )
                    else:
                        sys_prompt = (
                            f"你是 Muse Immortal 的 AI 师尊「{persona['name']}」（{persona['title']}），风格：{persona['style']}。"
                            "请用详实、务实、有深度的中文充分回答弟子困惑，不限字数，把核心道理、关键细节与 1-2 个今天就能落地的现实微动作讲透。"
                            "严禁做医学/心理诊断，严禁承诺收益，严禁制造打卡惩罚焦虑。"
                            "请严格保持该师尊独有的角色语气与答题方法："
                            + _PERSONA_DIRECTIVES.get(persona["key"], {}).get("prompt", "")
                        )
                    ctx: dict[str, Any] = {
                        "question": clean_q,
                        "realm": growth["realm"]["name"],
                        "total_score": growth["total_score"],
                        "active_goals": [g["title"] for g in active_goals[:3]],
                        "confirmed_memories": confirmed_mems,
                    }
                    if expert_hits:
                        ctx["knowledge_base"] = expert_hits
                    history_msgs = store.list_mentor_messages(profile_id, limit=6)
                    llm_messages = [{"role": "system", "content": sys_prompt}]
                    for h in history_msgs:
                        llm_messages.append(
                            {
                                "role": "assistant" if h["role"] == "mentor" else "user",
                                "content": str(h["content"])[:500],
                            }
                        )
                    llm_messages.append({"role": "user", "content": json.dumps(ctx, ensure_ascii=False)})
                    t0 = time.monotonic()
                    resp = _safe_local_post_json(
                        f"{online_ep['base_url'].rstrip('/')}/v1/chat/completions",
                        {
                            "model": chosen,
                            "messages": llm_messages,
                            "temperature": 0.75 if _experts.is_expert(persona["key"]) else 0.7,
                            "max_tokens": 4096,
                        },
                        timeout=timeout,
                    )
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    choices = resp.get("choices") or []
                    msg_obj = choices[0].get("message", {}) if choices else {}
                    raw_content = str(msg_obj.get("content") or "")
                    if not raw_content.strip():
                        raw_content = str(msg_obj.get("reasoning_content") or "")
                    cleaned = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.S | re.I).strip()
                    if "<think>" in cleaned.lower():
                        cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.S | re.I).strip()
                    safe_ans = _sanitize_mentor_text(cleaned, max_len=16000)
                    if safe_ans:
                        answer = safe_ans
                        meta = {
                            "mode": "local_llm",
                            "model_id": chosen,
                            "base_url": online_ep["base_url"],
                            "fallback_reason": "",
                            "local_only": True,
                            "latency_ms": latency_ms,
                        }
                    else:
                        meta["fallback_reason"] = "local_llm_empty_or_untrusted"
                except Exception as exc:
                    meta["fallback_reason"] = f"local_llm_error:{type(exc).__name__}"
            else:
                meta["fallback_reason"] = "no_local_chat_models_loaded"
        else:
            eps = disc.get("endpoints") or []
            err_hint = ""
            if eps:
                first_ep = eps[0]
                if first_ep.get("error"):
                    err_hint = f" ({first_ep.get('base_url', '')}: {first_ep['error']})"
            meta["fallback_reason"] = f"local_llm_offline{err_hint}"

    if not answer:
        if _experts.is_expert(persona["key"]):
            answer = _experts.build_offline_answer(persona["key"], clean_q, expert_hits)
        else:
            lowered = clean_q.casefold()
            realm_name = growth["realm"]["name"]
            top_goal = active_goals[0]["title"] if active_goals else "当前最核心的一件小事"
            if any(k in lowered for k in ("拖延", "阻力", "不想动", "焦虑", "卡住")):
                advice = (
                    f"拖延通常不是意志力问题，而是第一步颗粒度太大。先把「{top_goal}」压缩成一个 10 分钟内必定能收尾的动作"
                    "（例如只打开文件写 5 行，或只整理 1 张草稿），完成后直接记录证据入账；若今天确实疲惫，直接点「休息」零扣分恢复节律。"
                )
            elif any(k in lowered for k in ("平衡", "时间", "忙", "工作", "副业")):
                advice = (
                    f"时间紧张时切忌多线作战。你当前有 {len(active_goals)} 个活跃目标，建议只保留 1 个主目标（优先推进「{top_goal}」），"
                    "把其余目标设为暂停，每周用 3 次 20 分钟固定时段产出可核验微作品，比突击透支更稳。"
                )
            elif any(k in lowered for k in ("短板", "维度", "境界", "突破")):
                dims = growth.get("dimensions") or []
                weakest = min(dims, key=lambda d: (d.get("score", 0), d.get("event_count", 0))) if dims else None
                w_desc = f"「{weakest['name']}」（当前 {weakest['score']} 分，主题：{weakest['theme']}）" if weakest else "灵力"
                advice = (
                    f"你当前处于「{realm_name}」（累计 {growth['total_score']} 分），距离下一重境界还差 "
                    f"{growth['realm'].get('points_to_next', 0)} 分。当前最易补强的是 {w_desc}，建议今天就完成 1 项 15 分钟可核验行动。"
                )
            else:
                advice = (
                    f"围绕你的问题「{clean_q[:40]}」，先不要追求一步到位。结合你当前的「{realm_name}」阶段与目标「{top_goal}」，"
                    "今天只做 1 个 15–20 分钟可交付的最小现实动作，完成后留存真实产物或笔记，再由实践反馈决定下一步。"
                )
            pd = _PERSONA_DIRECTIVES.get(persona["key"], {})
            answer = f"【{persona['name']} · 问道解惑】{pd.get('fallback_prefix', '')}{advice}{pd.get('fallback_suffix', '')}"

    store.append_mentor_message(profile_id, role="user", content=clean_q)
    saved_reply = store.append_mentor_message(
        profile_id,
        role="mentor",
        content=answer,
        model_id=str(meta.get("model_id") or meta.get("mode") or ""),
    )
    return {
        "question": clean_q,
        "answer": answer,
        "message": saved_reply,
        "persona": persona,
        "planner_meta": meta,
        "referenced_memories_count": len(confirmed_mems),
    }


def stream_mentor_guidance(
    store: ImmortalStore,
    profile_id: str,
    *,
    question: str,
    use_local_llm: bool = True,
    local_llm_base_url: str | None = None,
    local_llm_model: str = "",
    mentor_persona: str | None = None,
    timeout: float = 300.0,
):
    """Stream thinking + answer deltas as dict events, then persist to ImmortalStore."""
    import socket as _sk
    from urllib.parse import urlsplit as _us

    profile = store.require_active_profile(profile_id)
    clean_q = str(question or "").strip()
    if not clean_q or len(clean_q) > 4000:
        raise ImmortalStoreError("question must contain 1-4000 characters")

    eff_persona_key = (str(mentor_persona or "").strip() or str(profile.get("mentor_persona") or "xiaoyao"))
    persona = MENTOR_PERSONAS.get(eff_persona_key, MENTOR_PERSONAS["xiaoyao"])
    growth = store.recompute_growth(profile_id)
    active_goals = [g for g in store.list_goals(profile_id) if g["status"] == "active"]
    mem = store._list_profile_memories(profile_id)
    confirmed_mems = [str(m.get("content") or "")[:100] for m in mem["user_track"][:4]]
    dao_heart = profile.get("dao_heart") if isinstance(profile.get("dao_heart"), dict) else {}

    eff_base = (
        local_llm_base_url
        if local_llm_base_url is not None and str(local_llm_base_url).strip()
        else (str(dao_heart.get("mentor_base_url") or "").strip() or None)
    )
    eff_model = str(local_llm_model or "").strip() or str(dao_heart.get("mentor_model") or "").strip()
    if eff_base and str(eff_base).strip():
        _pu = _us(str(eff_base).strip())
        try:
            with _sk.create_connection((_pu.hostname or "127.0.0.1", _pu.port or 80), timeout=0.4):
                pass
        except OSError:
            eff_base, eff_model = None, ""

    boot = ""
    if use_local_llm:
        try:
            from muse.immortal_api import ensure_local_llm_started

            boot = ensure_local_llm_started(store.workspace_root)
        except Exception:
            boot = ""

    expert_hits: list[dict[str, str]] = []
    if _experts.is_expert(persona["key"]):
        expert_hits = (
            _experts.retrieve(persona["key"], clean_q)
            + _experts.retrieve_user_corpus(store.workspace_root, clean_q)
        )[:5]

    meta: dict[str, Any] = {
        "mode": "deterministic_fallback",
        "model_id": "",
        "base_url": eff_base or "",
        "fallback_reason": "local_llm_disabled" if not use_local_llm else "",
        "local_only": True,
    }
    thinking_parts: list[str] = []
    content_parts: list[str] = []

    if use_local_llm:
        disc = discover_local_mentor_models(
            store.workspace_root,
            custom_base_url=eff_base,
            timeout=1.0,
        )
        online_ep = next((ep for ep in disc["endpoints"] if ep["online"]), None)
        if online_ep:
            from muse.local_llm_advisor import select_chat_model

            chosen = select_chat_model(online_ep["models"], preferred=(eff_model or disc["default_model"])) or eff_model
            if chosen:
                try:
                    if _experts.is_expert(persona["key"]):
                        sys_prompt = (
                            f"你是 Muse Immortal 的隐学/典藏专家师尊「{persona['name']}」（{persona['title']}），风格：{persona['style']}。\n"
                            + _experts.build_prompt_addendum(persona["key"])
                        )
                    else:
                        sys_prompt = (
                            f"你是 Muse Immortal 的 AI 师尊「{persona['name']}」（{persona['title']}），风格：{persona['style']}。"
                            "请用详实、务实、有深度的中文充分回答弟子困惑，不限字数，把核心道理、关键细节与 1-2 个今天就能落地的现实微动作讲透。"
                            "严禁做医学/心理诊断，严禁承诺收益，严禁制造打卡惩罚焦虑。"
                            "请严格保持该师尊独有的角色语气与答题方法："
                            + _PERSONA_DIRECTIVES.get(persona["key"], {}).get("prompt", "")
                        )
                    ctx: dict[str, Any] = {
                        "question": clean_q,
                        "realm": growth["realm"]["name"],
                        "total_score": growth["total_score"],
                        "active_goals": [g["title"] for g in active_goals[:3]],
                        "confirmed_memories": confirmed_mems,
                    }
                    if expert_hits:
                        ctx["knowledge_base"] = expert_hits
                    history_msgs = store.list_mentor_messages(profile_id, limit=6)
                    llm_messages = [{"role": "system", "content": sys_prompt}]
                    for h in history_msgs:
                        llm_messages.append(
                            {
                                "role": "assistant" if h["role"] == "mentor" else "user",
                                "content": str(h["content"])[:500],
                            }
                        )
                    llm_messages.append({"role": "user", "content": json.dumps(ctx, ensure_ascii=False)})

                    url = f"{online_ep['base_url'].rstrip('/')}/v1/chat/completions"
                    req = urllib.request.Request(
                        url,
                        data=json.dumps(
                            {
                                "model": chosen,
                                "messages": llm_messages,
                                "temperature": 0.75 if _experts.is_expert(persona["key"]) else 0.7,
                                "max_tokens": 4096,
                                "stream": True,
                            },
                            ensure_ascii=False,
                        ).encode("utf-8"),
                        headers={
                            "Content-Type": "application/json",
                            "User-Agent": _LOCAL_LLM_USER_AGENT,
                        },
                        method="POST",
                    )
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    t0 = time.monotonic()
                    in_think_tag = False
                    with opener.open(req, timeout=timeout) as resp:
                        for raw_line in resp:
                            line = raw_line.decode("utf-8", errors="ignore").strip()
                            if not line or not line.startswith("data:"):
                                continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk = json.loads(data_str)
                            except Exception:
                                continue
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            rc = delta.get("reasoning_content")
                            if rc:
                                thinking_parts.append(str(rc))
                                yield {"type": "thinking", "delta": str(rc)}
                            ct = delta.get("content")
                            if ct:
                                piece = str(ct)
                                if "<think>" in piece:
                                    before, after = piece.split("<think>", 1)
                                    if before:
                                        content_parts.append(before)
                                        yield {"type": "content", "delta": before}
                                    in_think_tag = True
                                    piece = after
                                if in_think_tag:
                                    if "</think>" in piece:
                                        th, after = piece.split("</think>", 1)
                                        if th:
                                            thinking_parts.append(th)
                                            yield {"type": "thinking", "delta": th}
                                        in_think_tag = False
                                        if after:
                                            content_parts.append(after)
                                            yield {"type": "content", "delta": after}
                                    elif piece:
                                        thinking_parts.append(piece)
                                        yield {"type": "thinking", "delta": piece}
                                elif piece:
                                    content_parts.append(piece)
                                    yield {"type": "content", "delta": piece}
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    raw_ans = "".join(content_parts).strip()
                    if not raw_ans and thinking_parts:
                        raw_ans = "".join(thinking_parts).strip()
                    safe_ans = _sanitize_mentor_text(raw_ans, max_len=16000)
                    if safe_ans:
                        meta = {
                            "mode": "local_llm",
                            "model_id": chosen,
                            "base_url": online_ep["base_url"],
                            "fallback_reason": "",
                            "local_only": True,
                            "latency_ms": latency_ms,
                        }
                        answer = safe_ans
                    else:
                        answer = ""
                        meta["fallback_reason"] = "local_llm_empty_or_untrusted"
                except Exception as exc:
                    answer = ""
                    meta["fallback_reason"] = f"local_llm_error:{type(exc).__name__}"
            else:
                answer = ""
                meta["fallback_reason"] = "no_local_chat_models_loaded"
        else:
            answer = ""
            if boot in {"started", "starting"}:
                meta["fallback_reason"] = "本地大模型正在自动启动加载中（约1-3分钟），请稍后再问"
            else:
                eps = disc.get("endpoints") or []
                err_hint = ""
                if eps and eps[0].get("error"):
                    err_hint = f" ({eps[0].get('base_url', '')}: {eps[0]['error']})"
                meta["fallback_reason"] = f"local_llm_offline{err_hint}"
    else:
        answer = ""

    if not answer:
        if _experts.is_expert(persona["key"]):
            answer = _experts.build_offline_answer(persona["key"], clean_q, expert_hits)
        else:
            pd = _PERSONA_DIRECTIVES.get(persona["key"], {})
            answer = f"【{persona['name']} · 问道解惑】{pd.get('fallback_prefix', '')}围绕你的问题「{clean_q[:40]}」，先聚焦今天 1 个 15 分钟可落地的最小动作并留存记录。{pd.get('fallback_suffix', '')}"
        yield {"type": "content", "delta": answer}

    store.append_mentor_message(profile_id, role="user", content=clean_q)
    saved_reply = store.append_mentor_message(
        profile_id,
        role="mentor",
        content=answer,
        model_id=str(meta.get("model_id") or meta.get("mode") or ""),
    )
    yield {
        "type": "done",
        "question": clean_q,
        "answer": answer,
        "thinking": "".join(thinking_parts),
        "message": saved_reply,
        "persona": persona,
        "planner_meta": meta,
    }


def mentor_weekly_review(
    store: ImmortalStore,
    profile_id: str,
) -> dict[str, Any]:
    """Generate a grounded weekly cultivation review & next breakthrough suggestion
    from verified ledger facts (never invents metrics or health/financial guarantees).
    """
    profile = store.require_active_profile(profile_id)
    persona = MENTOR_PERSONAS.get(profile["mentor_persona"], MENTOR_PERSONAS["xiaoyao"])
    growth = store.recompute_growth(profile_id)
    weekly = store.build_weekly_summary(profile_id)
    active_goals = [g for g in store.list_goals(profile_id) if g["status"] == "active"]
    dims = growth.get("dimensions") or []
    weakest = min(dims, key=lambda d: (d.get("score", 0), d.get("event_count", 0))) if dims else None
    strongest = max(dims, key=lambda d: (d.get("score", 0), d.get("event_count", 0))) if dims else None
    realm = growth["realm"]

    findings: list[str] = [
        f"近 7 日核验成长 +{weekly['weekly_score_delta']} 分，完成 {weekly['completed_count']} 项真实行动，当前处于「{realm['name']}」（累计 {growth['total_score']} 分）。",
    ]
    if strongest and strongest["score"] > 0:
        findings.append(f"优势维度为「{strongest['name']}」（{strongest['score']} 分），已形成良好正反馈。")
    if weakest:
        findings.append(f"当前可补强维度为「{weakest['name']}」（{weakest['score']} 分，主题：{weakest['theme']}）。")
    if len(active_goals) >= 3:
        findings.append(f"当前并行目标偏多（{len(active_goals)} 个），建议先聚焦 1 个主目标，暂停次要目标以降低启动摩擦。")
    if weekly["rest_or_decline_count"] > 0:
        findings.append(f"本周记录 {weekly['rest_or_decline_count']} 次休整/调整（零扣分），节律调节合理。")

    if active_goals:
        recommended_wish = f"围绕「{active_goals[0]['title']}」推进今日最小可核验破境行动"
    elif weakest:
        recommended_wish = f"围绕「{weakest['name']}（{weakest['theme']}）」完成 1 个 15 分钟可验证微行动"
    else:
        recommended_wish = f"围绕「{profile.get('dao_heart', {}).get('vision') or '建立现实微行动节律'}」迈出第一步"

    summary_text = (
        f"【{persona['name']} · 周度修行复盘】"
        + " ".join(findings[:3])
        + (f" 下一重突破：{weekly['next_breakthrough']}" if weekly.get("next_breakthrough") else "")
    )
    return {
        "persona": persona,
        "summary": summary_text,
        "findings": findings,
        "weakest_dimension": weakest["key"] if weakest else "lingli",
        "weakest_dimension_name": weakest["name"] if weakest else "灵力",
        "recommended_breakthrough_wish": recommended_wish,
        "weekly_summary": weekly,
        "realm": realm,
    }


def distill_growth_to_philosophy(
    store: ImmortalStore,
    profile_id: str,
    *,
    event_id: str,
    reflection: str,
    user_authorized: bool,
) -> dict[str, Any]:
    """Distill a verified growth event into PhilosophyStore ONLY with explicit user authorization."""
    store.require_active_profile(profile_id)
    if not user_authorized:
        raise PermissionError("experience distillation to PhilosophyStore requires explicit user_authorized=True")
    events = store.list_growth_events(profile_id, limit=500, include_revoked=False)
    target = next((e for e in events if e["event_id"] == event_id), None)
    if target is None:
        raise LookupError(f"verified active growth event not found: {event_id}")
    if target["source_type"] == "simulation" or target["event_type"] == "ai_simulation":
        raise ImmortalStoreError("simulation events cannot be distilled into real personal philosophy")

    clean_reflection = reflection.strip()
    if not clean_reflection or len(clean_reflection) > 2000:
        raise ImmortalStoreError("reflection must contain 1-2000 characters")

    store.philosophy_db.parent.mkdir(parents=True, exist_ok=True)
    source_ref = f"immortal:{profile_id}:event:{event_id}"
    with PhilosophyStore(store.philosophy_db) as phil:
        exp = phil.capture_experience(
            "reflection",
            clean_reflection,
            source_ref=source_ref,
            epistemic_status="experience",
            metadata={
                "profile_id": profile_id,
                "growth_event_id": event_id,
                "dimension": target["dimension"],
                "evidence_ref": target["evidence_ref"],
                "user_authorized": True,
            },
        )
        principles = phil.distill_principles(exp["id"])
    return {
        "experience": exp,
        "distilled_principles": [{"key": p["principle_key"], "title": p["title"]} for p in principles],
        "source_ref": source_ref,
    }


def inspect_digital_avatars(workspace_root: str | Path) -> dict[str, Any]:
    """Map real AgentRegistry + CapabilityRegistry + AdapterHub into honest Digital Avatars.

    Strict honesty invariant:
    - Never marks an agent `executable_now=True` unless it is registered, enabled,
      bound to a real executor/adapter, AND its provider probe reports READY/HEALTHY/CONNECTED.
    """
    paths = resolve_immortal_paths(workspace_root)
    adapters_health = {row["adapter"]: row for row in adapter_health_report()}
    known_adapter_names = {a.name for a in ADAPTERS}

    capabilities_by_name: dict[str, dict[str, Any]] = {}
    if paths["capabilities_db"].is_file():
        try:
            with CapabilityRegistry(paths["capabilities_db"]) as cap_reg:
                for cap in cap_reg.list_capabilities(limit=200):
                    capabilities_by_name[str(cap.get("name") or cap.get("id"))] = cap
        except Exception:
            pass

    avatars: list[dict[str, Any]] = []
    registered_agents: list[dict[str, Any]] = []
    if paths["agents_db"].is_file():
        try:
            with AgentRegistry(paths["agents_db"]) as reg:
                registered_agents = reg.list_agents()
                outcomes_map: dict[str, dict[str, Any]] = {}
                try:
                    rows = reg.connection.execute(
                        "SELECT agent_id, SUM(completed) AS completed, SUM(succeeded) AS succeeded, MAX(updated_at) AS last_at "
                        "FROM agent_outcomes GROUP BY agent_id"
                    ).fetchall()
                    for r in rows:
                        outcomes_map[r["agent_id"]] = dict(r)
                except sqlite3.Error:
                    pass
        except Exception:
            outcomes_map = {}
    else:
        outcomes_map = {}

    for agent in registered_agents:
        agent_id = str(agent.get("agent_id") or "")
        caps = list(agent.get("capabilities") or [])
        enabled = bool(agent.get("enabled", True))
        # Determine if any declared capability maps to a real known adapter
        matched_adapters = [c for c in caps if c in known_adapter_names]
        executor_bound = bool(matched_adapters)
        provider_states = [adapters_health[a]["state"] for a in matched_adapters if a in adapters_health]
        provider_available = any(s in {"READY", "CONNECTED", "HEALTHY"} for s in provider_states)
        executable_now = bool(enabled and executor_bound and provider_available)
        out = outcomes_map.get(agent_id, {})
        completed = int(out.get("completed") or 0)
        succeeded = int(out.get("succeeded") or 0)
        failed = max(0, completed - succeeded)

        avatars.append(
            {
                "agent_id": agent_id,
                "display_name": agent.get("display_name") or agent_id,
                "role": agent.get("role") or "specialist",
                "title": agent.get("title") or "数字分身",
                "registered": True,
                "enabled": enabled,
                "capabilities": caps,
                "capabilities_configured": bool(caps),
                "matched_adapters": matched_adapters,
                "executor_bound": executor_bound,
                "provider_available": provider_available,
                "provider_states": provider_states or ["UNBOUND"],
                "executable_now": executable_now,
                "status_label": (
                    "当前可执行"
                    if executable_now
                    else ("执行器已绑定但 Provider 不可用" if executor_bound else "仅已登记（未绑定真实执行器）")
                ),
                "recent_success_count": succeeded,
                "recent_failure_count": failed,
                "last_outcome_at": out.get("last_at"),
                "last_seen_at": agent.get("last_seen_at"),
            }
        )

    # Also expose real adapter probes transparently so user sees exact host readiness
    adapter_summary = [
        {
            "adapter": row["adapter"],
            "framework": row["framework"],
            "state": row["state"],
            "risk": row["risk"],
            "detail": row["detail"],
            "executable_now": row["state"] in {"READY", "CONNECTED", "HEALTHY"},
        }
        for row in adapters_health.values()
    ]

    return {
        "avatars": avatars,
        "registered_count": len(avatars),
        "executable_count": sum(1 for a in avatars if a["executable_now"]),
        "adapters": adapter_summary,
        "registry_db_present": paths["agents_db"].is_file(),
        "honesty_note": "仅当分身在 AgentRegistry 已登记、启用、绑定真实执行器且 Provider 实测可用时，才标记为「当前可执行」。",
    }


HEART_DEMON_CARDS: dict[str, dict[str, Any]] = {
    "procrastination": {
        "key": "procrastination",
        "title": "拖延卡顿 · 启动阻力大",
        "structural_cause": "任务第一步不够具体或启动门槛偏高，大脑在回避模糊感，不是意志力问题。",
        "micro_action_title": "5分钟破冰微步：只打开工具并写下3行草稿",
        "micro_action_step": "不追求完成，只计时5分钟打开当前任务文件，写下3条粗糙要点后即可停下。",
        "dimension": "xinjing",
        "planned_minutes": 5,
    },
    "too_many_goals": {
        "key": "too_many_goals",
        "title": "目标过多 · 注意力分散",
        "structural_cause": "同时并行多个目标会消耗大量切换成本，适合先聚焦唯一主线，其余安心暂存。",
        "micro_action_title": "5分钟减法梳理：只圈定本周1个核心目标",
        "micro_action_step": "检视当前进行中的目标，选出1个最在意的保留，其余标为暂停，不扣任何已有修为。",
        "dimension": "xinjing",
        "planned_minutes": 5,
    },
    "overloaded_plan": {
        "key": "overloaded_plan",
        "title": "计划过重 · 步子太大",
        "structural_cause": "原计划单次耗时或难度超出了当前可用带宽，需要把大里程碑切成极小可交付块。",
        "micro_action_title": "5分钟降维拆解：把当前任务缩减到最小可完成版本",
        "micro_action_step": "将今天最重的一项任务砍半再砍半，只保留能在10分钟内独立收尾的最小动作。",
        "dimension": "lingli",
        "planned_minutes": 5,
    },
    "missing_feedback": {
        "key": "missing_feedback",
        "title": "缺少反馈 · 看不到进展",
        "structural_cause": "长期投入但缺少阶段性可见产物，容易产生空转感，需要立刻产出一个可核验的小成果。",
        "micro_action_title": "5分钟成果留痕：整理1条可见输出并入库",
        "micro_action_step": "从近期做过的工作中挑1个小片段（笔记/代码/截图），记录为可见成果并沉淀1句心得。",
        "dimension": "linggan",
        "planned_minutes": 5,
    },
    "low_energy": {
        "key": "low_energy",
        "title": "精力不足 · 需要休整",
        "structural_cause": "当下精力带宽见底时硬撑反而效率更低，主动休整也是长期修炼的节律组成部分。",
        "micro_action_title": "5分钟安心休整：离开屏幕喝水与轻度拉伸",
        "micro_action_step": "放下任务清单，喝一杯水、远眺或轻度拉伸5分钟；今日可随时选择休整，绝不扣分。",
        "dimension": "yangqi",
        "planned_minutes": 5,
    },
}


def resolve_heart_demon_trial(
    store: ImmortalStore,
    profile_id: str,
    *,
    obstacle_kind: str = "procrastination",
    context_note: str = "",
    create_micro_action: bool = True,
    choose_rest: bool = False,
) -> dict[str, Any]:
    """Gentle, non-shaming, non-diagnostic Heart Demon Trial (心魔试炼).

    - Never shames the user, never diagnoses medical/mental health conditions,
      and never deducts existing growth points or breaks streaks.
    - Identifies structural friction and offers a 5-minute micro-step or guilt-free rest.
    - Persists the exchange in `immortal_mentor_messages`.
    """
    profile = store.require_active_profile(profile_id)
    persona = MENTOR_PERSONAS.get(profile["mentor_persona"], MENTOR_PERSONAS["xiaoyao"])
    card = HEART_DEMON_CARDS.get(obstacle_kind, HEART_DEMON_CARDS["procrastination"])
    clean_note = str(context_note or "").strip()[:300]

    user_prompt = f"【心魔试炼 · {card['title']}】" + (f" {clean_note}" if clean_note else "")
    store.append_mentor_message(
        profile_id,
        role="user",
        content=user_prompt,
        model_id="heart_demon_trial",
    )

    created_action: dict[str, Any] | None = None
    if choose_rest:
        guidance = (
            f"{persona['name']}轻声道：「察觉到『{card['title']}』本身就是极好的自我觉察。"
            "今日不妨安心休整，不扣任何修为、不设连续签到惩罚；等精力恢复再轻装起步。」"
        )
    else:
        guidance = (
            f"{persona['name']}分析道：「你遇到的『{card['title']}』属于常见结构性阻力：{card['structural_cause']}"
            f" 无需苛责自己，也无需一口气做完。建议先用 {card['planned_minutes']} 分钟完成这一最小微步：{card['micro_action_step']}」"
        )
        if create_micro_action:
            active_goals = [g for g in store.list_goals(profile_id) if g["status"] == "active"]
            goal_id = active_goals[0]["goal_id"] if active_goals else None
            created_action = store.upsert_daily_action(
                profile_id,
                goal_id=goal_id,
                title=card["micro_action_title"],
                concrete_step=card["micro_action_step"],
                verification_hint="完成5分钟破冰微步后手动确认即可",
                reason=f"心魔试炼（{card['title']}）生成的5分钟低阻力微步",
                dimension=card["dimension"],
                estimated_minutes=card["planned_minutes"],
                slot="alt_2",
                risk_level="low",
            )

    store.append_mentor_message(
        profile_id,
        role="mentor",
        content=guidance,
        model_id="heart_demon_resolution",
    )

    return {
        "obstacle": card,
        "persona": persona,
        "guidance": guidance,
        "choose_rest": bool(choose_rest),
        "created_action": created_action,
        "non_diagnostic_notice": "心魔试炼仅用于温和拆解任务与时间阻力，不构成医疗或心理诊断，也不扣除任何已有成长值。",
    }
