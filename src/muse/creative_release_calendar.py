"""Studio-wide multi-project Release Calendar & Staggered Wave Scheduler (.ics, Notion/Excel CSV & offline HTML).

Scans all ready deliverables under `artifacts_root` (master videos, highlight Shorts, Xiaohongshu
carousels, broadcast podcasts, long-form articles, and localized editions), builds a conflict-free
staggered multi-platform wave release schedule, and exports RFC 5545 `STUDIO_RELEASE_CALENDAR.ics`,
UTF-8 BOM `STUDIO_RELEASE_CALENDAR.csv`, zero-CDN `STUDIO_RELEASE_CALENDAR.html`, JSON & `SHA256SUMS.txt`.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error


def _safe_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_release_calendar._safe_json", exc)
        return None


def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _build_ics(events: list[dict[str, Any]]) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Muse Creator Studio//Release Calendar V16//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for ev in events:
        dt_start = datetime.strptime(f"{ev['publish_date']} {ev['publish_time']}", "%Y-%m-%d %H:%M")
        dt_end = dt_start + timedelta(minutes=30)
        uid_seed = f"{ev['rel_dir']}|{ev['channel']}|{ev['publish_date']}|{ev['publish_time']}"
        uid = hashlib.sha256(uid_seed.encode("utf-8")).hexdigest()[:20] + "@muse.local"
        summary = f"[{ev['channel']}] {ev['title']}"
        desc = (
            f"格式：{ev['asset_type']}\n"
            f"目录：{ev['rel_dir']}\n"
            f"交付文件：{ev['asset_file']}\n"
            f"状态：{ev['readiness']}"
        )
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _render_calendar_html(payload: dict[str, Any]) -> str:
    esc = html.escape
    rows = "".join(
        "<tr>"
        f"<td><strong>{esc(e['publish_date'])}</strong> <span class='sub'>{esc(e['publish_time'])}</span></td>"
        f"<td><span class='pill'>{esc(e['channel'])}</span></td>"
        f"<td>{esc(e['asset_type'])}</td>"
        f"<td><strong>{esc(e['title'])}</strong><div class='sub'>{esc(e['rel_dir'])} · <code>{esc(e['asset_file'])}</code></div></td>"
        f"<td><span class='pill ok'>{esc(e['readiness'])}</span></td>"
        "</tr>"
        for e in payload["events"]
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Studio 多平台发布排期日历</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1200px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; background:rgba(212,163,89,.16); color:var(--gold); }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Creator Studio 多平台错峰发布排期表</h1>
    <div class="sub">起始日期：{esc(payload['start_date'])} · 覆盖交付目录：{payload['projects_scheduled']} 个 · 总排期事件：{payload['events_count']} 条 · 零外链离线看板</div>
  </div>
  <div class="sub">支持导入 Apple/Google 日历（<code>STUDIO_RELEASE_CALENDAR.ics</code>）及 Excel/Notion（<code>STUDIO_RELEASE_CALENDAR.csv</code>）</div>
</header>
<div class="card">
  <table>
    <thead><tr><th>发布时间</th><th>目标渠道</th><th>内容形态</th><th>标题与交付资产</th><th>就绪状态</th></tr></thead>
    <tbody>{rows or "<tr><td colspan='5'>暂无可排期交付包</td></tr>"}</tbody>
  </table>
</div>
</div>
</body>
</html>
"""


def build_studio_release_calendar(
    artifacts_root: str | Path = "artifacts",
    *,
    start_date: str | None = None,
    cadence_days: int = 2,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Scan artifacts_root for ready creative deliverables and build a staggered wave release schedule."""
    root = Path(artifacts_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Artifacts directory not found: {root}")

    if start_date:
        base_day = date.fromisoformat(str(start_date).strip())
    else:
        base_day = datetime.now(timezone.utc).date() + timedelta(days=1)
    step_days = max(1, min(14, int(cadence_days)))

    packs = sorted(root.rglob("creative_pack.json"))
    events: list[dict[str, Any]] = []
    projects_scheduled = 0

    for cp in packs:
        rel_parts = cp.relative_to(root).parts
        if "localized" in rel_parts:
            continue
        pack = _safe_json(cp)
        if not pack:
            continue
        d = cp.parent
        rel_dir = d.relative_to(root).as_posix()
        topic = str(pack.get("topic") or d.name).strip()
        platforms = pack.get("platforms") or {}
        bili_t = str((platforms.get("bilibili") or {}).get("selected_title") or topic).strip()
        xhs_t = str((platforms.get("xiaohongshu") or {}).get("selected_title") or topic).strip()
        dy_t = str((platforms.get("douyin") or {}).get("selected_title") or topic).strip()

        day0 = base_day + timedelta(days=projects_scheduled * step_days)
        proj_events = 0

        # Wave 0 (Day D 18:00): Master Video (prefer branded -> mastered -> landscape_720p)
        master_file = None
        for cand in (
            *(sorted((d / "branded_video").glob("*_branded.mp4")) if (d / "branded_video").is_dir() else []),
            *(sorted((d / "audio_master").glob("*_mastered.mp4")) if (d / "audio_master").is_dir() else []),
            *(sorted((d / "landscape_720p").glob("*.mp4")) if (d / "landscape_720p").is_dir() else []),
        ):
            if cand.is_file() and cand.stat().st_size > 4096:
                master_file = cand.relative_to(d).as_posix()
                break
        if master_file:
            events.append({
                "publish_date": day0.isoformat(),
                "publish_time": "18:00",
                "channel": "B站 / YouTube 主视频",
                "asset_type": "16:9 主成片",
                "title": bili_t,
                "rel_dir": rel_dir,
                "asset_file": master_file,
                "readiness": "READY",
            })
            proj_events += 1

        # Wave 1 (Day D+1 12:30): Social Carousel
        car = _safe_json(d / "carousel_kit" / "carousel_manifest.json")
        if car:
            events.append({
                "publish_date": (day0 + timedelta(days=1)).isoformat(),
                "publish_time": "12:30",
                "channel": "小红书 / 公众号图文",
                "asset_type": f"多页图文滑卡 ({car.get('slides_count', 0)}页)",
                "title": xhs_t,
                "rel_dir": rel_dir,
                "asset_file": "carousel_kit/CAROUSEL_CONTACT_SHEET.jpg",
                "readiness": "READY",
            })
            proj_events += 1

        # Wave 2 (Day D+1 20:00): Highlight Shorts
        sl = _safe_json(d / "highlight_slices" / "slices_manifest.json")
        if sl and (sl.get("clips") or []):
            events.append({
                "publish_date": (day0 + timedelta(days=1)).isoformat(),
                "publish_time": "20:00",
                "channel": "抖音 / 视频号 / Shorts",
                "asset_type": f"9:16 高光切片 ({len(sl['clips'])}条)",
                "title": dy_t,
                "rel_dir": rel_dir,
                "asset_file": f"highlight_slices/{sl['clips'][0]['file']}",
                "readiness": "READY",
            })
            proj_events += 1

        # Wave 3 (Day D+2 08:30): Podcast MP3 & Long-form Article
        if (d / "audio_master" / "podcast_master.mp3").is_file():
            events.append({
                "publish_date": (day0 + timedelta(days=2)).isoformat(),
                "publish_time": "08:30",
                "channel": "小宇宙 / Apple Podcasts",
                "asset_type": "广播级播客音频 (MP3)",
                "title": topic,
                "rel_dir": rel_dir,
                "asset_file": "audio_master/podcast_master.mp3",
                "readiness": "READY",
            })
            proj_events += 1

        if (d / "article_kit" / "ARTICLE_WECHAT.html").is_file():
            events.append({
                "publish_date": (day0 + timedelta(days=2)).isoformat(),
                "publish_time": "12:00",
                "channel": "微信公众号 / 知乎专栏",
                "asset_type": "实景配图长文",
                "title": bili_t,
                "rel_dir": rel_dir,
                "asset_file": "article_kit/ARTICLE_WECHAT.html",
                "readiness": "READY",
            })
            proj_events += 1

        # Wave 4 (Day D+3 19:00): Localized secondary channel push
        loc = _safe_json(d / "localized" / "localization_manifest.json")
        if loc and (loc.get("locales_generated") or []):
            locs_str = ", ".join(loc["locales_generated"])
            events.append({
                "publish_date": (day0 + timedelta(days=3)).isoformat(),
                "publish_time": "19:00",
                "channel": f"跨区/海外频道 ({locs_str})",
                "asset_type": "多语言衍生版",
                "title": topic,
                "rel_dir": rel_dir,
                "asset_file": "localized/localization_manifest.json",
                "readiness": "READY",
            })
            proj_events += 1

        # Pack-only fallback so planned scripts still appear in the editorial calendar
        if proj_events == 0:
            events.append({
                "publish_date": day0.isoformat(),
                "publish_time": "18:00",
                "channel": "待渲染选题排期",
                "asset_type": "文案/分镜交付包",
                "title": bili_t,
                "rel_dir": rel_dir,
                "asset_file": "creative_pack.json",
                "readiness": "NEEDS_RENDER",
            })
        projects_scheduled += 1

    events.sort(key=lambda e: (e["publish_date"], e["publish_time"], e["rel_dir"]))
    by_channel: dict[str, int] = {}
    for ev in events:
        by_channel[ev["channel"]] = by_channel.get(ev["channel"], 0) + 1

    payload: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(root),
        "start_date": base_day.isoformat(),
        "cadence_days": step_days,
        "projects_scheduled": projects_scheduled,
        "events_count": len(events),
        "by_channel": by_channel,
        "events": events,
    }

    if output_dir is not None:
        out = Path(output_dir).resolve()
        out.mkdir(parents=True, exist_ok=True)
        checksum_lines: list[str] = []

        ics_path = out / "STUDIO_RELEASE_CALENDAR.ics"
        ics_path.write_text(_build_ics(events), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(ics_path)}  {ics_path.name}")

        csv_buf = io.StringIO()
        writer = csv.DictWriter(
            csv_buf,
            fieldnames=["publish_date", "publish_time", "channel", "asset_type", "title", "rel_dir", "asset_file", "readiness"],
        )
        writer.writeheader()
        writer.writerows(events)
        csv_path = out / "STUDIO_RELEASE_CALENDAR.csv"
        csv_path.write_text("\ufeff" + csv_buf.getvalue(), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(csv_path)}  {csv_path.name}")

        html_path = out / "STUDIO_RELEASE_CALENDAR.html"
        html_path.write_text(_render_calendar_html(payload), encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

        json_path = out / "release_calendar.json"
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

        sums_path = out / "SHA256SUMS.txt"
        sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
        payload["artifacts"] = {
            "ics": {"file": ics_path.name, "sha256": _sha256_file(ics_path)},
            "csv": {"file": csv_path.name, "sha256": _sha256_file(csv_path)},
            "html": {"file": html_path.name, "sha256": _sha256_file(html_path)},
            "json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
            "sha256sums": sums_path.name,
        }

    return payload


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="muse calendar",
        description="Build staggered multi-platform Studio Release Calendar (.ics, Notion/Excel CSV & offline HTML).",
    )
    parser.add_argument("--artifacts-dir", default="artifacts", help="Root artifacts directory to scan (default: artifacts)")
    parser.add_argument("--start-date", default=None, help="Schedule start date YYYY-MM-DD (default: tomorrow UTC)")
    parser.add_argument("--cadence-days", type=int, default=2, help="Days between project release waves (default: 2)")
    parser.add_argument("--output-dir", default=None, help="Optional output directory to export .ics/.csv/.html/JSON")
    args = parser.parse_args(argv)
    res = build_studio_release_calendar(
        args.artifacts_dir,
        start_date=args.start_date,
        cadence_days=args.cadence_days,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
