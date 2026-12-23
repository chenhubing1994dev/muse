"""TrendRadar / newsnow-inspired dual-mode idea & monetization trend radar.

Supports:
1. Deterministic offline commercial pain-point seed bank (always succeeds, zero network).
2. Optional lightweight HTTP RSS/Atom fetch with strict timeout and graceful fallback.
"""
from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence

_OFFLINE_SEED_IDEAS: tuple[dict[str, Any], ...] = (
    {
        "topic": "普通人用 AI 工作流把下班副业从 3 小时压到 30 分钟",
        "source": "offline_seed:efficiency",
        "heat_score": 92.0,
        "monetization_fit": 94.0,
        "hook_angle": "时间压缩对比 + 可直接抄作业的 3 步清单",
        "recommended_formats": ["video_9_16", "xhs_carousel", "podcast", "deep_report"],
        "keywords": ["AI", "副业", "效率", "工作流"],
    },
    {
        "topic": "同城实体小店零广告费稳定获取精准顾客的 4 个动作",
        "source": "offline_seed:local_biz",
        "heat_score": 88.0,
        "monetization_fit": 96.0,
        "hook_angle": "低成本获客 + 老板最关心的 ROI 算账",
        "recommended_formats": ["video_9_16", "xhs_carousel", "deep_report"],
        "keywords": ["同城", "实体店", "获客", "ROI"],
    },
    {
        "topic": "每天 15 分钟告别拖延内耗的最小启动法则",
        "source": "offline_seed:habit",
        "heat_score": 90.0,
        "monetization_fit": 84.0,
        "hook_angle": "反常识切入 + 立刻能试的小动作",
        "recommended_formats": ["video_9_16", "podcast", "xhs_carousel"],
        "keywords": ["拖延", "习惯", "自律", "行动"],
    },
    {
        "topic": "把零散知识整理成可售卖数字模板的闭环拆解",
        "source": "offline_seed:digital_product",
        "heat_score": 85.0,
        "monetization_fit": 95.0,
        "hook_angle": "一稿多产 + 从笔记到交付包的真实路径",
        "recommended_formats": ["xhs_carousel", "deep_report", "video_9_16", "podcast"],
        "keywords": ["知识付费", "模板", "变现", "复利"],
    },
    {
        "topic": "一人公司如何搭建本地优先的自动化内容工厂",
        "source": "offline_seed:solo_founder",
        "heat_score": 87.0,
        "monetization_fit": 92.0,
        "hook_angle": "低硬件成本 + 高复用率的架构拆解",
        "recommended_formats": ["podcast", "deep_report", "video_9_16"],
        "keywords": ["一人公司", "自动化", "内容工厂", "本地优先"],
    },
)

_HIGH_MONETIZATION_CUES: tuple[str, ...] = (
    "变现", "赚钱", "获客", "副业", "ROI", "成交", "模板", "效率", "自动化", "省时", "清单", "复盘",
)


def _score_topic(topic: str, *, base_heat: float = 75.0) -> tuple[float, float]:
    hits = sum(1 for cue in _HIGH_MONETIZATION_CUES if cue.lower() in topic.lower())
    has_num = 1 if re.search(r"\d+", topic) else 0
    heat = min(99.0, round(base_heat + hits * 2.5 + has_num * 3.0, 1))
    fit = min(99.0, round(68.0 + hits * 6.5 + has_num * 4.0, 1))
    return heat, fit


def _fetch_rss_titles(url: str, *, timeout_sec: float = 4.0, max_items: int = 8) -> list[str]:
    req = urllib.request.Request(url, headers={"User-Agent": "MuseTrendRadar/1.0"})
    with urllib.request.urlopen(req, timeout=max(1.0, float(timeout_sec))) as resp:
        data = resp.read(256 * 1024)
    root = ET.fromstring(data)
    titles: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "title" and elem.text:
            text = elem.text.strip()
            if text and len(text) >= 6:
                titles.append(text[:80])
                if len(titles) >= max_items:
                    break
    return titles


def scan_trend_ideas(
    *,
    keyword_filter: str = "",
    rss_urls: Sequence[str] | None = None,
    enable_network: bool = False,
    timeout_sec: float = 4.0,
    top_k: int = 5,
    extra_local_topics: Sequence[Mapping[str, Any]] | None = None,
    include_holidays: bool = True,
) -> dict[str, Any]:
    """Return ranked structured idea candidates from local seeds and optional RSS feeds."""
    pool: list[dict[str, Any]] = [dict(item) for item in _OFFLINE_SEED_IDEAS]
    if include_holidays:
        try:
            from muse.life_demand_scenarios import list_upcoming_holidays

            for h in list_upcoming_holidays(limit=2):
                h_topic = f"{h['name']}（{h['countdown_label']}）节点营销与实用清单"
                pool.append({
                    "topic": h_topic,
                    "source": f"holiday_calendar:{h['date']}",
                    "heat_score": 89.0 if h["days_until"] <= 14 else 82.0,
                    "monetization_fit": 91.0,
                    "hook_angle": str(h.get("angle") or "倒计时 7 天预热 + 刚需清单"),
                    "recommended_formats": ["carousel", "chat_delivery", "product_kit", "video_assets"],
                    "keywords": [h["name"], "节日", "倒计时", "清单"],
                })
        except Exception:
            pass
    if extra_local_topics:
        for item in extra_local_topics:
            topic = str(item.get("topic") or "").strip()
            if not topic:
                continue
            h, f = _score_topic(topic, base_heat=float(item.get("heat_score") or 78.0))
            pool.append({
                "topic": topic,
                "source": str(item.get("source") or "local_custom"),
                "heat_score": h,
                "monetization_fit": float(item.get("monetization_fit") or f),
                "hook_angle": str(item.get("hook_angle") or "实战拆解 + 可直接复用框架"),
                "recommended_formats": list(item.get("recommended_formats") or ["video_9_16", "xhs_carousel", "podcast"]),
                "keywords": list(item.get("keywords") or []),
            })

    mode = "offline_seed"
    network_errors: list[str] = []
    if enable_network and rss_urls:
        fetched = 0
        for url in rss_urls:
            try:
                for title in _fetch_rss_titles(url, timeout_sec=timeout_sec):
                    h, f = _score_topic(title, base_heat=80.0)
                    pool.append({
                        "topic": title,
                        "source": f"rss:{url}",
                        "heat_score": h,
                        "monetization_fit": f,
                        "hook_angle": "热点切入 + 实操拆解",
                        "recommended_formats": ["video_9_16", "xhs_carousel", "deep_report"],
                        "keywords": [],
                    })
                    fetched += 1
            except Exception as exc:
                network_errors.append(f"{url}: {type(exc).__name__}")
        if fetched > 0:
            mode = "hybrid_live_and_seed"

    kw = str(keyword_filter or "").strip().lower()
    if kw:
        filtered = [
            item for item in pool
            if kw in item["topic"].lower()
            or kw in item.get("hook_angle", "").lower()
            or any(kw in str(k).lower() for k in item.get("keywords", ()))
        ]
        if filtered:
            pool = filtered

    # Deduplicate by topic and rank by weighted commercial + heat score
    seen: set[str] = set()
    ranked: list[dict[str, Any]] = []
    for item in pool:
        key = item["topic"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        composite = round(item["monetization_fit"] * 0.6 + item["heat_score"] * 0.4, 2)
        ranked.append({**item, "composite_score": composite})

    ranked.sort(key=lambda x: x["composite_score"], reverse=True)
    return {
        "schema": "muse.trend_idea_radar.v1",
        "mode": mode,
        "network_errors": network_errors,
        "ideas": ranked[: max(1, int(top_k))],
    }
