"""ROI-Driven Next-Sprint Content Blueprint & Batch Production Queue (`muse blueprint`).

Closes the studio feedback loop by turning V24 cross-campaign ROI attribution (`muse roi`) and
historical delivery records into an actionable next-sprint editorial calendar & batch queue:
  - Locks in the winning style, persona, and priority platforms from verified publish receipts
  - Allocates a balanced portfolio (core ROI winners + controlled challenger experiments)
  - Avoids duplicating already-produced topics in `artifacts_root`
  - Exports:
      - `SPRINT_BLUEPRINT.html` (zero-CDN sprint planning board with copyable CLI commands)
      - `SPRINT_BLUEPRINT.md`
      - `sprint_batch_queue.csv` (UTF-8-SIG, directly compatible with `muse batch` / Excel / Notion)
      - `sprint_blueprint.json`
      - `SHA256SUMS.txt`
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.creative_studio_roi import build_studio_roi_report
from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_STYLE_ANGLES: dict[str, list[tuple[str, str, str]]] = {
    "editorial": [
        ("深度拆解", "从 0 到 1 复盘：{niche} 背后真正拉高效率的 3 个关键环节", "obsidian_gold"),
        ("趋势研判", "{niche} 2026 实战观察：为什么专业团队都在转向离线优先工作流", "ivory_minimal"),
        ("案例精讲", "一条成片拆出 6 种形态：{niche} 全渠道复用完整SOP", "obsidian_gold"),
    ],
    "contrarian": [
        ("反常识避坑", "90% 创作者做 {niche} 都踩过的 3 个隐形效率黑洞", "cinema_crimson"),
        ("成本真相", "别再盲目堆硬件：{niche} 真正决定出片速度的 1 个瓶颈", "cinema_crimson"),
        ("质量底线", "为什么你发的 {niche} 完播率低？先查这 3 项发布前门禁", "obsidian_gold"),
    ],
    "tutorial": [
        ("步骤实操", "10 分钟跑通 {niche}：从脚本到双画幅成片的一键工作流", "emerald_tech"),
        ("参数清单", "抄作业版 {niche} 响度/字幕/封面标准化验收模板", "emerald_tech"),
        ("效率进阶", "把 {niche} 复盘数据反哺下一期：3 步搭建自动化选题闭环", "obsidian_gold"),
    ],
    "story": [
        ("一线纪实", "连续 7 天实测 {niche}：工作室真实吞吐与踩坑全记录", "cinema_crimson"),
        ("幕后对话", "从单打独斗到矩阵交付：{niche} 如何重塑个人工作室节奏", "ivory_minimal"),
    ],
}

_ALL_STYLES = ("editorial", "contrarian", "tutorial", "story")


def _collect_existing_topics(root: Path) -> set[str]:
    topics: set[str] = set()
    for cp in root.rglob("creative_pack.json"):
        try:
            data = json.loads(cp.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            record_suppressed_error("creative_sprint_blueprint._collect_existing_topics", exc)
            continue
        if isinstance(data, dict):
            t = str(data.get("topic") or "").strip()
            if t:
                topics.add(t.lower())
    return topics


def _choose_challenger_style(primary_style: str, by_style: list[dict[str, Any]]) -> str:
    if len(by_style) >= 2:
        for row in by_style[1:]:
            st = str(row.get("style") or "")
            if st and st != primary_style and st in _STYLE_ANGLES:
                return st
    for st in _ALL_STYLES:
        if st != primary_style:
            return st
    return "tutorial"


def _render_blueprint_html(bp: dict[str, Any]) -> str:
    attr = bp["attribution"]
    cards = []
    for ep in bp["episodes"]:
        role_cls = "ok" if ep["slot_role"] == "core_winner" else "warn"
        role_lbl = "主力变现位" if ep["slot_role"] == "core_winner" else "A/B 探索实验位"
        plats = ", ".join(ep["target_platforms"])
        cards.append(
            "<div class='ep'>"
            f"<div class='ep-head'><span class='pill {role_cls}'>EP{ep['episode_no']:02d} · {role_lbl}</span>"
            f"<span class='sub'>排期：{html.escape(ep['scheduled_date'])} · 风格 <code>{html.escape(ep['style'])}</code> · 主题 <code>{html.escape(ep['cover_theme'])}</code></span></div>"
            f"<h3>{html.escape(ep['working_title'])}</h3>"
            f"<div class='sub'>人设：<code>{html.escape(ep['persona'])}</code> ｜ 优先平台：{html.escape(plats)} ｜ 预期切角：{html.escape(ep['angle_label'])}</div>"
            f"<div class='sub'>核心要点：{html.escape(' / '.join(ep['key_points']))}</div>"
            f"<pre>{html.escape(ep['cli_command'])}</pre>"
            "</div>"
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 下期选题蓝图与批量生产队列 - {html.escape(bp['niche'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1120px; margin:0 auto; }}
header {{ border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:18px; }}
h1 {{ margin:0; font-size:24px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:12px; margin-bottom:18px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; }}
.kpi .lbl {{ font-size:12px; color:var(--muted); }}
.kpi .val {{ font-size:22px; font-weight:800; color:var(--gold); margin-top:4px; }}
.ep {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; margin-bottom:14px; }}
.ep-head {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; }}
.ep h3 {{ margin:8px 0 6px; font-size:17px; color:var(--text); }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
pre {{ background:#0a0d14; border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12px; overflow:auto; color:#cbd5e1; margin:10px 0 0; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>Muse 下期选题蓝图：{html.escape(bp['niche'])}</h1>
  <div class="sub">归因模式：{'V24 实测 ROI 驱动' if attr['data_driven'] else '冷启动默认配比'} · 起止日期：{html.escape(bp['start_date'])} 起每 {bp['cadence_days']} 天一更 · 生成时间 (UTC)：{html.escape(bp['generated_at'])}</div>
</header>
<div class="kpis">
  <div class="kpi"><div class="lbl">规划期数</div><div class="val">{bp['episodes_count']} 期</div></div>
  <div class="kpi"><div class="lbl">锁定主力风格</div><div class="val">{html.escape(attr['primary_style'])}</div><div class="sub">实验风格：{html.escape(attr['challenger_style'])}</div></div>
  <div class="kpi"><div class="lbl">锁定主力人设</div><div class="val">{html.escape(attr['primary_persona'])}</div></div>
  <div class="kpi"><div class="lbl">优先分发平台</div><div class="val">{html.escape(', '.join(attr['priority_platforms'][:2]))}</div><div class="sub">参考回执 {attr['source_receipts_count']} 条 · 均分 {attr['source_avg_roi_score']}</div></div>
</div>
{''.join(cards)}
</div>
</body>
</html>
"""


def build_sprint_blueprint(
    artifacts_root: str | Path,
    *,
    niche: str = "本地 AI 内容工作室提效实战",
    episodes: int = 4,
    start_date: str | None = None,
    cadence_days: int = 2,
    language: str = "zh-HK",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build a read-only ROI-driven next-sprint content blueprint and CSV batch production queue."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts root not found: {root}")

    ep_count = max(1, min(12, int(episodes)))
    cadence = max(1, int(cadence_days))
    base_date = date.fromisoformat(start_date) if start_date else (date.today() + timedelta(days=1))
    clean_niche = str(niche or "本地 AI 内容工作室提效实战").strip()

    roi = build_studio_roi_report(root, output_dir=None)
    roi_summary = roi["summary"]
    data_driven = int(roi_summary.get("receipts_count") or 0) > 0

    raw_top_style = str(roi_summary.get("top_style") or "editorial")
    primary_style = raw_top_style if raw_top_style in _STYLE_ANGLES else "editorial"
    challenger_style = _choose_challenger_style(primary_style, roi.get("by_style") or [])
    primary_persona = str(roi_summary.get("top_persona") or "default")
    priority_platforms = [str(p["platform"]) for p in (roi.get("by_platform") or []) if p.get("platform")]
    if not priority_platforms:
        priority_platforms = ["bilibili", "douyin", "xiaohongshu"]

    existing_topics = _collect_existing_topics(root)
    style_counters: dict[str, int] = {}
    planned_episodes: list[dict[str, Any]] = []

    for idx in range(ep_count):
        # 2/3 core winners, every 3rd slot is a controlled A/B challenger experiment
        is_challenger = (idx % 3 == 2) or (ep_count == 2 and idx == 1)
        slot_role = "ab_challenger" if is_challenger else "core_winner"
        st = challenger_style if is_challenger else primary_style
        templates = _STYLE_ANGLES.get(st, _STYLE_ANGLES["editorial"])
        t_idx = style_counters.get(st, 0)
        style_counters[st] = t_idx + 1
        angle_label, title_tmpl, cover_theme = templates[t_idx % len(templates)]

        working_title = title_tmpl.format(niche=clean_niche)
        if working_title.lower() in existing_topics:
            working_title = f"{working_title}（升级复盘篇 #{idx + 1}）"
        existing_topics.add(working_title.lower())

        sched_date = (base_date + timedelta(days=idx * cadence)).isoformat()
        key_points = [
            f"围绕「{clean_niche}」切入 {angle_label} 视角",
            f"优先适配 {priority_platforms[0]} 前 3 秒钩子与完播节奏",
            "交付前走完 Release Gate 6 项门禁与 V23 防篡改签发",
        ]
        cli_cmd = (
            f'python -m muse.main copy "{working_title}" '
            f"--style {st} --language {language} --cover-theme {cover_theme} --use-feedback"
        )
        planned_episodes.append(
            {
                "episode_no": idx + 1,
                "scheduled_date": sched_date,
                "slot_role": slot_role,
                "style": st,
                "angle_label": angle_label,
                "persona": primary_persona,
                "language": language,
                "cover_theme": cover_theme,
                "target_platforms": priority_platforms[:3],
                "working_title": working_title,
                "key_points": key_points,
                "cli_command": cli_cmd,
            }
        )

    blueprint: dict[str, Any] = {
        "schema": "muse_sprint_blueprint_v25",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "niche": clean_niche,
        "start_date": base_date.isoformat(),
        "cadence_days": cadence,
        "language": language,
        "episodes_count": len(planned_episodes),
        "attribution": {
            "data_driven": data_driven,
            "source_receipts_count": int(roi_summary.get("receipts_count") or 0),
            "source_avg_roi_score": float(roi_summary.get("avg_roi_score") or 0.0),
            "primary_style": primary_style,
            "challenger_style": challenger_style,
            "primary_persona": primary_persona,
            "priority_platforms": priority_platforms,
        },
        "episodes": planned_episodes,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        html_path = out / "SPRINT_BLUEPRINT.html"
        html_path.write_text(_render_blueprint_html(blueprint), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        csv_buf = io.StringIO()
        writer = csv.writer(csv_buf)
        writer.writerow(
            [
                "episode_no",
                "scheduled_date",
                "slot_role",
                "topic",
                "style",
                "persona",
                "language",
                "cover_theme",
                "target_platforms",
                "key_points",
            ]
        )
        for ep in planned_episodes:
            writer.writerow(
                [
                    ep["episode_no"],
                    ep["scheduled_date"],
                    ep["slot_role"],
                    ep["working_title"],
                    ep["style"],
                    ep["persona"],
                    ep["language"],
                    ep["cover_theme"],
                    "|".join(ep["target_platforms"]),
                    " ; ".join(ep["key_points"]),
                ]
            )
        csv_path = out / "sprint_batch_queue.csv"
        csv_path.write_text(csv_buf.getvalue(), encoding="utf-8-sig")
        checksum_lines.append(f"{_sha256_file(csv_path)}  {csv_path.name}")

        md_lines = [
            f"# 下期选题蓝图：{clean_niche}",
            "",
            f"- **归因模式**：{'V24 实测 ROI 驱动' if data_driven else '冷启动默认配比'}（参考回执 {roi_summary.get('receipts_count', 0)} 条，均分 {roi_summary.get('avg_roi_score', 0.0)}/100）",
            f"- **主力风格**：`{primary_style}`｜**实验风格**：`{challenger_style}`｜**主力人设**：`{primary_persona}`｜**优先平台**：`{', '.join(priority_platforms[:3])}`",
            "",
            "| 期次 | 排期 | 定位 | 风格 | 拟定标题 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for ep in planned_episodes:
            md_lines.append(
                f"| EP{ep['episode_no']:02d} | {ep['scheduled_date']} | {ep['slot_role']} | `{ep['style']}` | {ep['working_title']} |"
            )
        md_path = out / "SPRINT_BLUEPRINT.md"
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

        blueprint["output_dir"] = str(out)
        blueprint["artifacts"] = {
            "html": html_path.name,
            "markdown": md_path.name,
            "csv": csv_path.name,
            "json": "sprint_blueprint.json",
            "sha256sums": "SHA256SUMS.txt",
        }
        json_path = out / "sprint_blueprint.json"
        json_path.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return blueprint


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse blueprint",
        description="Generate an ROI-driven next-sprint content blueprint & CSV batch production queue.",
    )
    parser.add_argument("artifacts_root", nargs="?", default="artifacts", help="Studio artifacts root directory")
    parser.add_argument("--niche", default="本地 AI 内容工作室提效实战", help="Target niche or series focus")
    parser.add_argument("--episodes", type=int, default=4, help="Number of episodes to plan (1-12)")
    parser.add_argument("--start-date", default=None, help="Start date YYYY-MM-DD (default tomorrow)")
    parser.add_argument("--cadence-days", type=int, default=2, help="Days between scheduled releases")
    parser.add_argument("--language", default="zh-HK", help="Primary script language (zh-HK / zh-CN / en-US)")
    parser.add_argument("--output-dir", default=None, help="Output directory (default <artifacts_root>/sprint_blueprint)")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = Path(args.output_dir) if args.output_dir else (Path(args.artifacts_root) / "sprint_blueprint")
    res = build_sprint_blueprint(
        args.artifacts_root,
        niche=args.niche,
        episodes=args.episodes,
        start_date=args.start_date,
        cadence_days=args.cadence_days,
        language=args.language,
        output_dir=out_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
