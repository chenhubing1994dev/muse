"""Local creator publish-metrics ledger and data-driven creative playbook learner.

Stores published post metrics strictly inside a local JSON ledger (default:
`artifacts/studio_memory/performance_ledger.json`) and computes actionable A/B cover win rates,
top-performing styles/platforms, and next-run creative weighting recommendations.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

DEFAULT_LEDGER_PATH = Path("artifacts/studio_memory/performance_ledger.json")
_WORD_RE = re.compile(r"[0-9A-Za-z]{2,}|[\u4e00-\u9fff]{2,6}")


def load_performance_ledger(ledger_path: str | Path = DEFAULT_LEDGER_PATH) -> dict[str, Any]:
    fp = Path(ledger_path)
    if not fp.is_file():
        return {"schema_version": 1, "updated_at": None, "entries": []}
    try:
        data = json.loads(fp.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return data
    except Exception as exc:
        record_suppressed_error("creative_performance_loop.load_performance_ledger", exc)
    return {"schema_version": 1, "updated_at": None, "entries": []}


def _engagement_score(entry: dict[str, Any]) -> float:
    views = max(1, int(entry.get("views") or 0))
    likes = max(0, int(entry.get("likes") or 0))
    saves = max(0, int(entry.get("saves") or 0))
    comments = max(0, int(entry.get("comments") or 0))
    watch_pct = max(0.0, min(100.0, float(entry.get("avg_watch_pct") or 0.0)))
    # Weighted creator quality score: saves & comments signal high value; watch_pct signals hook/retention
    er = (likes + saves * 2.5 + comments * 3.0) * 100.0 / views
    return round(er * 0.65 + watch_pct * 0.35, 2)


def record_publish_metrics(
    *,
    topic: str,
    platform: str,
    views: int,
    likes: int = 0,
    saves: int = 0,
    comments: int = 0,
    avg_watch_pct: float = 0.0,
    style: str = "editorial",
    language: str = "zh-HK",
    cover_variant: str = "A",
    persona: str | None = None,
    title_used: str | None = None,
    rel_dir: str | None = None,
    ledger_path: str | Path = DEFAULT_LEDGER_PATH,
) -> dict[str, Any]:
    """Append one real published post performance entry to the local ledger and return updated insights."""
    fp = Path(ledger_path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    ledger = load_performance_ledger(fp)

    entry = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "topic": str(topic).strip(),
        "platform": str(platform).strip().lower(),
        "style": str(style or "editorial").strip().lower(),
        "language": str(language or "zh-HK").strip(),
        "cover_variant": str(cover_variant or "A").strip().upper()[:2],
        "persona": str(persona).strip() if persona else None,
        "title_used": str(title_used).strip() if title_used else None,
        "rel_dir": str(rel_dir).strip() if rel_dir else None,
        "views": max(0, int(views)),
        "likes": max(0, int(likes)),
        "saves": max(0, int(saves)),
        "comments": max(0, int(comments)),
        "avg_watch_pct": round(max(0.0, min(100.0, float(avg_watch_pct))), 2),
    }
    entry["engagement_score"] = _engagement_score(entry)
    ledger["entries"].append(entry)
    ledger["updated_at"] = entry["recorded_at"]
    fp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "recorded_entry": entry,
        "ledger_file": str(fp),
        "ledger_sha256": _sha256_file(fp),
        "insights": summarize_creative_insights(ledger),
    }


def summarize_creative_insights(ledger: dict[str, Any]) -> dict[str, Any]:
    """Compute winning styles, A/B cover lift, platform averages, and next-run creative recommendations."""
    entries = [e for e in (ledger.get("entries") or []) if isinstance(e, dict)]
    if not entries:
        return {
            "total_records": 0,
            "recommended_style": "editorial",
            "recommended_cover_variant": "A",
            "cover_ab_comparison": {},
            "by_style": {},
            "by_platform": {},
            "top_performing_topics": [],
            "playbook_hints": ["尚无已发布复盘数据；发布后使用 `python -m muse.main feedback --add ...` 记录播放与完播数据即可开启自适应复盘。"],
        }

    def _agg(group_key: str) -> dict[str, dict[str, Any]]:
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in entries:
            buckets[str(e.get(group_key) or "unknown")].append(e)
        out: dict[str, dict[str, Any]] = {}
        for k, rows in buckets.items():
            scores = [float(r.get("engagement_score") or _engagement_score(r)) for r in rows]
            views = [int(r.get("views") or 0) for r in rows]
            watches = [float(r.get("avg_watch_pct") or 0.0) for r in rows]
            out[k] = {
                "count": len(rows),
                "avg_score": round(sum(scores) / len(scores), 2),
                "avg_views": round(sum(views) / len(views), 1),
                "avg_watch_pct": round(sum(watches) / len(watches), 1),
            }
        return dict(sorted(out.items(), key=lambda kv: -kv[1]["avg_score"]))

    by_style = _agg("style")
    by_platform = _agg("platform")
    by_cover = _agg("cover_variant")

    rec_style = next(iter(by_style.keys()), "editorial")
    rec_cover = next(iter(by_cover.keys()), "A")

    ranked = sorted(entries, key=lambda e: -float(e.get("engagement_score") or _engagement_score(e)))
    top_topics = [
        {
            "topic": r.get("topic"),
            "platform": r.get("platform"),
            "style": r.get("style"),
            "cover_variant": r.get("cover_variant"),
            "views": r.get("views"),
            "avg_watch_pct": r.get("avg_watch_pct"),
            "engagement_score": r.get("engagement_score"),
        }
        for r in ranked[:5]
    ]

    hints: list[str] = [
        f"当前综合表现最佳内容风格为 `{rec_style}`（均分 {by_style[rec_style]['avg_score']}，平均播放 {by_style[rec_style]['avg_views']}）。",
        f"封面 A/B 复盘中 `{rec_cover}` 版领先（均分 {by_cover[rec_cover]['avg_score']}），下次可优先将 `{rec_cover}` 风格设为主封面。",
    ]
    if by_platform:
        best_plat = next(iter(by_platform.keys()))
        hints.append(f"主力出爆平台：`{best_plat}`（均分 {by_platform[best_plat]['avg_score']}，均完播 {by_platform[best_plat]['avg_watch_pct']}%）。")

    return {
        "total_records": len(entries),
        "recommended_style": rec_style,
        "recommended_cover_variant": rec_cover,
        "cover_ab_comparison": by_cover,
        "by_style": by_style,
        "by_platform": by_platform,
        "top_performing_topics": top_topics,
        "playbook_hints": hints,
    }


def resolve_feedback_defaults(ledger_path: str | Path = DEFAULT_LEDGER_PATH) -> dict[str, Any]:
    """Return learned winning defaults (style, cover_variant, has_history) from the local feedback ledger."""
    insights = summarize_creative_insights(load_performance_ledger(ledger_path))
    has_history = int(insights.get("total_records") or 0) > 0
    return {
        "has_history": has_history,
        "total_records": int(insights.get("total_records") or 0),
        "recommended_style": str(insights.get("recommended_style") or "editorial"),
        "recommended_cover_variant": str(insights.get("recommended_cover_variant") or "A"),
        "recommended_theme": "cinema_crimson" if insights.get("recommended_cover_variant") == "B" else "obsidian_gold",
    }
