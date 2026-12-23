"""Forgiving habit streak & 14/30-day self-experiment engine for Muse.

Zero third-party dependencies. Inspired by forgiving streak trackers (freeze
buffer days so missing one day never ruins momentum), lightweight N-of-1 lagged
correlation checks, and obsidian-gold SVG heatmaps for reports/cards.
"""
from __future__ import annotations

import csv
import html
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "muse.habit_experiment.v1"

# 璇玑 Atelier (obsidian gold) palette
_BG = "#0c0b0f"
_CARD = "#17151d"
_BORDER = "#2a2533"
_TEXT = "#efe9dc"
_MUTED = "#9f9788"
_LEVEL_COLORS = (
    "#231f2a",  # 0: unlogged / pending
    "#5c4926",  # 1: minimum viable done
    "#b48b3e",  # 2: standard done
    "#f0cf78",  # 3: full energy / standout
)
_FREEZE_FILL = "#1e202b"
_FREEZE_STROKE = "#8f7a4f"


def _parse_start_date(start_date: str | date | datetime | None) -> date:
    if isinstance(start_date, datetime):
        return start_date.date()
    if isinstance(start_date, date):
        return start_date
    if isinstance(start_date, str) and start_date.strip():
        return date.fromisoformat(start_date.strip()[:10])
    return date.today()


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def compute_lagged_correlation(
    cause_series: Sequence[float | int | None] | Mapping[str, float | int | None],
    effect_series: Sequence[float | int | None] | Mapping[str, float | int | None],
    *,
    lag: int = 1,
) -> dict[str, Any]:
    """Compute Pearson correlation between ``cause[t]`` and ``effect[t + lag]``.

    Supports both ordered sequences and ISO-date-keyed mappings so missing days
    are skipped safely without shifting time alignment.
    """
    lag_days = max(0, int(lag))
    pairs: list[tuple[float, float]] = []

    if isinstance(cause_series, Mapping) and isinstance(effect_series, Mapping):
        for raw_d, raw_x in sorted(cause_series.items()):
            x = _to_float(raw_x)
            if x is None:
                continue
            try:
                d = date.fromisoformat(str(raw_d)[:10])
            except ValueError:
                continue
            target_iso = (d + timedelta(days=lag_days)).isoformat()
            y = _to_float(effect_series.get(target_iso))
            if y is not None:
                pairs.append((x, y))
    else:
        xs = list(cause_series)  # type: ignore[arg-type]
        ys = list(effect_series)  # type: ignore[arg-type]
        for idx, raw_x in enumerate(xs):
            tgt = idx + lag_days
            if tgt >= len(ys):
                break
            x = _to_float(raw_x)
            y = _to_float(ys[tgt])
            if x is not None and y is not None:
                pairs.append((x, y))

    n = len(pairs)
    if n < 3:
        return {
            "schema": f"{SCHEMA_VERSION}.lagged_correlation",
            "lag_days": lag_days,
            "n_pairs": n,
            "pearson_r": None,
            "direction": "insufficient_data",
            "caveat": "相关≠因果；有效配对少于 3 组，暂不作方向判断。",
        }

    mean_x = sum(p[0] for p in pairs) / n
    mean_y = sum(p[1] for p in pairs) / n
    cov = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    var_x = sum((x - mean_x) ** 2 for x, _ in pairs)
    var_y = sum((y - mean_y) ** 2 for _, y in pairs)
    denom = math.sqrt(var_x * var_y)
    if denom == 0.0:
        return {
            "schema": f"{SCHEMA_VERSION}.lagged_correlation",
            "lag_days": lag_days,
            "n_pairs": n,
            "pearson_r": 0.0,
            "direction": "neutral",
            "caveat": "相关≠因果；某一指标在样本期内无波动，无法区分关联。",
        }

    r = round(cov / denom, 4)
    if r >= 0.3:
        direction = "positive"
    elif r <= -0.3:
        direction = "negative"
    else:
        direction = "neutral"

    return {
        "schema": f"{SCHEMA_VERSION}.lagged_correlation",
        "lag_days": lag_days,
        "n_pairs": n,
        "pearson_r": r,
        "direction": direction,
        "caveat": "相关≠因果；滞后相关性仅作个人实验复盘线索，不构成医学或收益承诺。",
    }


def render_experiment_heatmap_svg(
    entries: Sequence[Mapping[str, Any]],
    *,
    title: str = "30 天微习惯实验热力图",
    subtitle: str = "宽容连胜：含冻结缓冲日（断一天不清零） · 璇玑 Atelier",
    days: int = 30,
    output_path: str | Path | None = None,
) -> str:
    """Render a zero-dependency obsidian-gold SVG habit heatmap."""
    total_cells = max(7, min(35, int(days)))
    cols = 10
    rows = math.ceil(total_cells / cols)
    cell = 28
    gap = 6
    pad_x = 24
    header_h = 62
    legend_h = 34
    grid_w = cols * cell + (cols - 1) * gap
    grid_h = rows * cell + (rows - 1) * gap
    width = grid_w + pad_x * 2
    height = header_h + grid_h + legend_h + 16

    rects: list[str] = []
    for i in range(total_cells):
        r = i // cols
        c = i % cols
        x = pad_x + c * (cell + gap)
        y = header_h + r * (cell + gap)
        item = entries[i] if i < len(entries) else {}
        is_freeze = bool(item.get("is_freeze_day"))
        raw_level = item.get("level", 0)
        try:
            level = max(0, min(3, int(raw_level)))
        except (TypeError, ValueError):
            level = 0
        day_label = html.escape(str(item.get("day_label") or f"D{i + 1}"))
        d_str = html.escape(str(item.get("date") or ""))

        if is_freeze and level == 0:
            fill = _FREEZE_FILL
            stroke = _FREEZE_STROKE
            dash = ' stroke-dasharray="3,2"'
            tip = f"{day_label} {d_str}（冻结缓冲日）"
        else:
            fill = _LEVEL_COLORS[level]
            stroke = _BORDER if level == 0 else "#d8b25c"
            dash = ""
            tip = f"{day_label} {d_str} · 强度 {level}"

        rects.append(
            f'<g><rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="6" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1"{dash}/>'
            f'<text x="{x + cell / 2:.1f}" y="{y + cell / 2 + 3.5:.1f}" '
            f'text-anchor="middle" font-size="9" fill="{"#0c0b0f" if level >= 2 else _MUTED}">'
            f'{html.escape(str(i + 1))}</text>'
            f'<title>{html.escape(tip)}</title></g>'
        )

    ly = header_h + grid_h + 18
    legend_parts = [
        f'<text x="{pad_x}" y="{ly + 10}" font-size="10" fill="{_MUTED}">少</text>'
    ]
    lx = pad_x + 18
    for lv_idx, lv_col in enumerate(_LEVEL_COLORS):
        legend_parts.append(
            f'<rect x="{lx + lv_idx * 16}" y="{ly}" width="12" height="12" rx="3" '
            f'fill="{lv_col}" stroke="{_BORDER}" stroke-width="0.8"/>'
        )
    legend_parts.append(
        f'<text x="{lx + 4 * 16 + 4}" y="{ly + 10}" font-size="10" fill="{_MUTED}">多</text>'
    )
    fx = lx + 4 * 16 + 34
    legend_parts.append(
        f'<rect x="{fx}" y="{ly}" width="12" height="12" rx="3" '
        f'fill="{_FREEZE_FILL}" stroke="{_FREEZE_STROKE}" stroke-width="1" stroke-dasharray="2,2"/>'
        f'<text x="{fx + 18}" y="{ly + 10}" font-size="10" fill="{_MUTED}">冻结缓冲日</text>'
    )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">'
        f'<rect width="{width}" height="{height}" rx="12" fill="{_BG}" stroke="{_BORDER}" stroke-width="1"/>'
        f'<rect x="{pad_x}" y="14" width="3" height="32" rx="1.5" fill="#d8b25c"/>'
        f'<text x="{pad_x + 12}" y="29" font-family="system-ui, -apple-system, sans-serif" '
        f'font-size="14" font-weight="600" fill="{_TEXT}">{html.escape(title)}</text>'
        f'<text x="{pad_x + 12}" y="46" font-family="system-ui, -apple-system, sans-serif" '
        f'font-size="10.5" fill="{_MUTED}">{html.escape(subtitle)}</text>'
        + "".join(rects)
        + "".join(legend_parts)
        + "</svg>"
    )
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(svg, encoding="utf-8")
    return svg


def build_habit_experiment_plan(
    goal: str,
    *,
    days: int = 14,
    freeze_days: int = 2,
    start_date: str | date | datetime | None = None,
    output_dir: str | Path | None = None,
    completed_map: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Build a forgiving 14/30-day self-experiment plan with CSV & SVG heatmap."""
    cleaned_goal = str(goal or "每天 20 分钟最小行动").strip()
    total_days = max(7, min(30, int(days)))
    buf_days = max(0, min(total_days // 3, int(freeze_days)))
    start = _parse_start_date(start_date)

    # Space freeze buffer days evenly across the cycle (e.g. rest/recovery slots)
    freeze_indices: set[int] = set()
    if buf_days > 0:
        step = total_days / (buf_days + 1)
        for k in range(1, buf_days + 1):
            idx = min(total_days - 1, max(0, int(round(k * step)) - 1))
            freeze_indices.add(idx)

    rows: list[dict[str, Any]] = []
    for i in range(total_days):
        d = start + timedelta(days=i)
        d_iso = d.isoformat()
        is_freeze = i in freeze_indices
        level = int(completed_map.get(d_iso, 0)) if completed_map else 0
        rows.append(
            {
                "day_label": f"D{i + 1}",
                "date": d_iso,
                "goal": cleaned_goal,
                "min_action": "3 分钟启动档（低电量兜底）" if not is_freeze else "冻结缓冲日（休整/补账，不断连）",
                "is_freeze_day": is_freeze,
                "level": level,
                "action_score": "",
                "next_day_mood_1_5": "",
                "notes": "",
            }
        )

    csv_path: str | None = None
    svg_path: str | None = None
    heatmap_days = 30 if total_days >= 15 else total_days
    svg_content = render_experiment_heatmap_svg(
        rows,
        title=f"{total_days} 天微习惯实验：{cleaned_goal[:18]}",
        subtitle=f"含 {len(freeze_indices)} 个冻结缓冲日（断一天不毁心态） · 相关≠因果",
        days=heatmap_days,
    )

    if output_dir is not None:
        target = Path(output_dir)
        target.mkdir(parents=True, exist_ok=True)
        cp = target / "habit-experiment.csv"
        fieldnames = [
            "day_label",
            "date",
            "goal",
            "min_action",
            "is_freeze_day",
            "level",
            "action_score",
            "next_day_mood_1_5",
            "notes",
        ]
        with cp.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        csv_path = str(cp)

        sp = target / "experiment-heatmap.svg"
        sp.write_text(svg_content, encoding="utf-8")
        svg_path = str(sp)

    return {
        "schema": SCHEMA_VERSION,
        "goal": cleaned_goal,
        "days": total_days,
        "freeze_days": len(freeze_indices),
        "start_date": start.isoformat(),
        "metrics": {
            "primary_input": "action_score（0=未做, 1=最低启动, 2=常规完成, 3=超预期）",
            "primary_outcome": "next_day_mood_1_5（次日状态/阻力 1–5 分，可留空）",
            "lag_options": [1, 2],
            "correlation_note": "相关≠因果；请只把滞后相关性当成下一轮微调实验的线索。",
        },
        "csv_path": csv_path,
        "svg_path": svg_path,
        "rows": rows,
        "forgiving_rule": "漏做 1 天自动消耗冻结缓冲日，连胜不清零；连续漏做 2 天再缩减任务难度到 3 分钟。",
    }
