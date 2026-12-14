"""Offline studio publish kit builder, Wan 2.1 shot blueprint exporter, and full-stack readiness doctor.

Produces:
- `publish_kit/publish_calendar.csv` (UTF-8-SIG for clean Windows Excel opening)
- `publish_kit/<platform>.txt` ready-to-paste copy cards with title length guardrails
- `publish_kit/wan21_shots_queue.json` (12GB-VRAM-safe ComfyUI Wan 2.1 shot blueprint)
- `studio_preview.html` (100% offline, zero-CDN interactive preview board with one-click copy buttons)
"""
from __future__ import annotations

import csv
import html
import importlib.util
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_PLATFORM_SLOTS: dict[str, tuple[str, str]] = {
    "douyin": ("18:30", "cover_9x16.jpg"),
    "xiaohongshu": ("19:30", "cover_9x16.jpg"),
    "bilibili": ("20:00", "cover_16x9.jpg"),
    "youtube_shorts": ("21:00", "cover_9x16.jpg"),
}

_DEFAULT_WAN21_NEGATIVE = (
    "blurry, lowres, watermark, distorted text, garbled subtitles, flickering, oversaturated, deformed hands"
)


def _load_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_publish_studio._load_json_if_exists", exc)
        return None


def _rel_posix(base: Path, target: Path | None) -> str:
    if target is None or not target.exists():
        return ""
    try:
        return target.relative_to(base).as_posix()
    except ValueError:
        return target.name


def _extract_wan21_shots(pack: dict[str, Any], *, item_id: str) -> list[dict[str, Any]]:
    raw_shots = pack.get("visual_storyboard")
    shots: list[dict[str, Any]] = []
    if isinstance(raw_shots, list) and raw_shots:
        for idx, shot in enumerate(raw_shots, start=1):
            if not isinstance(shot, dict):
                continue
            shots.append({
                "item_id": item_id,
                "shot_index": idx,
                "beat": str(shot.get("beat") or f"shot_{idx}"),
                "duration_sec": float(shot.get("duration_sec") or 6.0),
                "camera_motion": str(shot.get("camera_motion") or "slow_push_in"),
                "positive_prompt": str(shot.get("wan21_prompt") or shot.get("visual_cue") or pack.get("topic") or ""),
                "negative_prompt": _DEFAULT_WAN21_NEGATIVE,
                "vram_12gb_profile": {
                    "landscape": {"width": 832, "height": 480, "fps": 24, "steps": 24, "shift": 5.0},
                    "portrait": {"width": 480, "height": 832, "fps": 24, "steps": 24, "shift": 5.0},
                },
            })
        return shots

    # Fallback synthesis when older creative_pack.json predates visual_storyboard
    key_points = [str(x).strip() for x in (pack.get("key_points") or []) if str(x).strip()]
    beats = [("hook", str(pack.get("title_card") or pack.get("topic") or "Opening hook"))] + [
        (f"point_{i}", kp) for i, kp in enumerate(key_points[:3], start=1)
    ]
    motions = ("slow_push_in", "macro_detail", "orbital_pan", "calm_pull_back")
    for idx, (beat, cue) in enumerate(beats, start=1):
        shots.append({
            "item_id": item_id,
            "shot_index": idx,
            "beat": beat,
            "duration_sec": 6.0,
            "camera_motion": motions[(idx - 1) % len(motions)],
            "positive_prompt": f"Cinematic 35mm film shot, warm editorial lighting, {cue}, crisp focus, realistic texture",
            "negative_prompt": _DEFAULT_WAN21_NEGATIVE,
            "vram_12gb_profile": {
                "landscape": {"width": 832, "height": 480, "fps": 24, "steps": 24, "shift": 5.0},
                "portrait": {"width": 480, "height": 832, "fps": 24, "steps": 24, "shift": 5.0},
            },
        })
    return shots


def _discover_delivery_items(root: Path) -> tuple[str, list[dict[str, Any]]]:
    """Return ('batch' | 'single', items[]) discovered inside root."""
    batch_manifest = _load_json_if_exists(root / "batch_manifest.json")
    if batch_manifest and isinstance(batch_manifest.get("items"), list):
        items: list[dict[str, Any]] = []
        for row in batch_manifest["items"]:
            if not isinstance(row, dict) or not row.get("directory"):
                continue
            sub_dir = root / str(row["directory"])
            pack = _load_json_if_exists(sub_dir / "creative_pack.json") or {}
            dman = _load_json_if_exists(sub_dir / "delivery_manifest.json") or {}
            items.append({
                "id": str(row["directory"]),
                "dir": sub_dir,
                "pack": pack,
                "delivery_manifest": dman,
            })
        if items:
            return "batch", items

    pack = _load_json_if_exists(root / "creative_pack.json") or {}
    dman = _load_json_if_exists(root / "delivery_manifest.json") or {}
    if not pack and not dman:
        raise FileNotFoundError(f"No creative_pack.json, delivery_manifest.json, or batch_manifest.json found in {root}")
    return "single", [{"id": root.name, "dir": root, "pack": pack, "delivery_manifest": dman}]


def _find_media_assets(root: Path, item_dir: Path, dman: dict[str, Any]) -> dict[str, str]:
    assets: dict[str, str] = {}
    variants = dman.get("variants") if isinstance(dman.get("variants"), dict) else {}
    for pname, info in variants.items():
        if not isinstance(info, dict):
            continue
        mp4_rel = info.get("mp4_file")
        if mp4_rel and (item_dir / mp4_rel).is_file():
            key = "video_9x16" if "portrait" in pname else "video_16x9"
            assets.setdefault(key, _rel_posix(root, item_dir / mp4_rel))
        cs_rel = info.get("contact_sheet")
        if cs_rel and (item_dir / cs_rel).is_file():
            cs_key = "contact_9x16" if "portrait" in pname else "contact_16x9"
            assets.setdefault(cs_key, _rel_posix(root, item_dir / cs_rel))
    for cname in ("cover_16x9.jpg", "cover_9x16.jpg", "cover_16x9_b.jpg", "cover_9x16_b.jpg", "cover_ab_sheet.jpg"):
        p = item_dir / cname
        if p.is_file():
            assets[cname.removesuffix(".jpg")] = _rel_posix(root, p)
    return assets


def _format_chapter_ts(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    mins, rem = divmod(sec, 60)
    return f"{mins:02d}:{rem:02d}"


def _write_chapters_and_fcpxml(
    root: Path,
    kit_dir: Path,
    enriched_items: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Export YouTube/Bilibili chapter markers (`chapters.txt`) and DaVinci/FCP/Premiere `timeline_edit.fcpxml`."""
    chapter_lines: list[str] = []
    xml_resources: list[str] = ['    <format id="r1" name="FFVideoFormat720p24" frameDuration="100/2400s" width="1280" height="720"/>']
    xml_spine: list[str] = []
    esc = html.escape
    res_idx = 2
    cursor_sec = 0.0

    for item in enriched_items:
        pack = item["pack"]
        assets = item["assets"]
        topic = str(pack.get("topic") or item["id"])
        shots = item["wan_shots"] or []
        if len(enriched_items) > 1:
            chapter_lines.append(f"=== {item['id']} · {topic} ===")

        item_cursor = 0.0
        beat_markers: list[tuple[float, str]] = []
        for s_idx, shot in enumerate(shots, start=1):
            beat_name = str(shot.get("beat") or f"段落{s_idx}")
            dur = max(2.0, float(shot.get("duration_sec") or 6.0))
            chapter_lines.append(f"{_format_chapter_ts(item_cursor)} {beat_name}")
            beat_markers.append((item_cursor, beat_name))
            item_cursor += dur
        if len(enriched_items) > 1:
            chapter_lines.append("")

        total_dur = max(6.0, item_cursor)
        total_frames = int(round(total_dur * 24))
        offset_frames = int(round(cursor_sec * 24))
        media_rel = assets.get("video_16x9") or assets.get("video_9x16") or f"{item['id']}.mp4"
        media_abs = (root / media_rel).resolve().as_uri()
        rid = f"r{res_idx}"
        res_idx += 1
        xml_resources.append(
            f'    <asset id="{rid}" name="{esc(topic)}" start="0s" duration="{total_frames * 100}/2400s" hasVideo="1" hasAudio="1">'
            f'<media-rep kind="original-media" src="{esc(media_abs)}"/></asset>'
        )
        markers_xml = "".join(
            f'\n        <chapter-marker start="{int(round(m_sec * 24)) * 100}/2400s" duration="100/2400s" value="{esc(m_lbl)}"/>'
            for m_sec, m_lbl in beat_markers
        )
        xml_spine.append(
            f'      <asset-clip name="{esc(topic)}" ref="{rid}" offset="{offset_frames * 100}/2400s" '
            f'duration="{total_frames * 100}/2400s" start="0s">{markers_xml}\n      </asset-clip>'
        )
        cursor_sec += total_dur

    chapters_path = kit_dir / "chapters.txt"
    chapters_path.write_text("\n".join(chapter_lines).rstrip() + "\n", encoding="utf-8")

    fcpxml_path = kit_dir / "timeline_edit.fcpxml"
    total_seq_frames = max(24, int(round(cursor_sec * 24)))
    fcpxml_text = "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE fcpxml>',
        '<fcpxml version="1.10">',
        '  <resources>',
        *xml_resources,
        '  </resources>',
        '  <library>',
        f'    <event name="{esc(root.name)}">',
        f'      <project name="Muse_{esc(root.name)}">',
        f'        <sequence format="r1" duration="{total_seq_frames * 100}/2400s" tcStart="0s" tcFormat="NDF">',
        '          <spine>',
        *xml_spine,
        '          </spine>',
        '        </sequence>',
        '      </project>',
        '    </event>',
        '  </library>',
        '</fcpxml>',
        '',
    ])
    fcpxml_path.write_text(fcpxml_text, encoding="utf-8")
    return (
        {"file": "publish_kit/chapters.txt", "sha256": _sha256_file(chapters_path)},
        {"file": "publish_kit/timeline_edit.fcpxml", "sha256": _sha256_file(fcpxml_path)},
    )


def _render_studio_preview_html(
    *,
    mode: str,
    root: Path,
    enriched_items: list[dict[str, Any]],
    calendar_rel: str,
    wan_rel: str,
    chapters_rel: str = "publish_kit/chapters.txt",
    fcpxml_rel: str = "publish_kit/timeline_edit.fcpxml",
) -> str:
    esc = html.escape
    page_title = f"Muse Studio 交付预览看板 · {root.name}"
    blocks: list[str] = []

    for idx, item in enumerate(enriched_items):
        pack = item["pack"]
        assets = item["assets"]
        audit = pack.get("quality_audit") or {}
        score = audit.get("score")
        score_badge = f"质检 {score}/100" if score is not None else "已生成"
        passed_cls = "badge-ok" if audit.get("passed", True) else "badge-warn"
        topic = str(pack.get("topic") or item["id"])
        title_card = str(pack.get("title_card") or topic)
        brand = str(pack.get("brand_tag") or "MUSE STUDIO")
        narration = str(pack.get("narration_script") or "")

        media_html_parts: list[str] = []
        if assets.get("video_16x9"):
            media_html_parts.append(
                f'<div class="media-card"><div class="label">16:9 横屏成片</div>'
                f'<video controls preload="metadata" src="{esc(assets["video_16x9"])}"></video></div>'
            )
        if assets.get("video_9x16"):
            media_html_parts.append(
                f'<div class="media-card portrait"><div class="label">9:16 竖屏成片</div>'
                f'<video controls preload="metadata" src="{esc(assets["video_9x16"])}"></video></div>'
            )
        for key, lbl in (
            ("cover_16x9", "16:9 封面"),
            ("cover_9x16", "9:16 封面"),
            ("cover_ab_sheet", "A/B 封面对比"),
            ("contact_16x9", "16:9 质检联系表"),
        ):
            if assets.get(key):
                media_html_parts.append(
                    f'<div class="media-card"><div class="label">{lbl}</div>'
                    f'<a href="{esc(assets[key])}" target="_blank"><img src="{esc(assets[key])}" alt="{lbl}"></a></div>'
                )
        media_grid = f'<div class="media-grid">{"".join(media_html_parts)}</div>' if media_html_parts else ""

        plat_cards: list[str] = []
        platforms = pack.get("platforms") if isinstance(pack.get("platforms"), dict) else {}
        for pkey, pdata in platforms.items():
            if not isinstance(pdata, dict):
                continue
            disp = str(pdata.get("display_name") or pkey)
            aspect = str(pdata.get("recommended_aspect") or "")
            sel_title = str(pdata.get("selected_title") or "")
            limit = int(pdata.get("title_max_chars") or 100)
            desc = str(pdata.get("description") or "")
            tags = " ".join(pdata.get("hashtags") or [])
            pinned = str(pdata.get("pinned_comment") or "")
            full_bundle = f"{sel_title}\n\n{desc}\n\n置顶评论：{pinned}"
            cid = f"copy_{idx}_{pkey}"
            plat_cards.append(
                f'<div class="plat-card">'
                f'<div class="plat-head"><strong>{esc(disp)}</strong><span>{esc(aspect)} · 标题 {len(sel_title)}/{limit}字</span></div>'
                f'<div class="field-label">推荐标题</div><div class="copy-box">{esc(sel_title)}</div>'
                f'<div class="field-label">标签</div><div class="copy-box small">{esc(tags)}</div>'
                f'<div class="field-label">置顶评论</div><div class="copy-box small">{esc(pinned)}</div>'
                f'<textarea id="{esc(cid)}" class="sr-copy" readonly>{esc(full_bundle)}</textarea>'
                f'<button type="button" class="copy-btn" onclick="copyField(\'{esc(cid)}\', this)">一键复制该平台全套文案</button>'
                f'</div>'
            )

        shot_rows = "".join(
            f'<li><span class="shot-beat">{esc(s["beat"])} ({s["duration_sec"]}s · {esc(s["camera_motion"])})</span>'
            f'<div class="shot-prompt">{esc(s["positive_prompt"])}</div></li>'
            for s in item["wan_shots"]
        )
        blocks.append(
            f'<section class="item-card">'
            f'<div class="item-head">'
            f'<div><span class="eyebrow">{esc(brand)}</span><h2>{esc(topic)}</h2>'
            f'<div class="subline">片头标题卡：{esc(title_card)}</div></div>'
            f'<span class="badge {passed_cls}">{esc(score_badge)}</span>'
            f'</div>'
            f'{media_grid}'
            f'<details class="script-box" {"open" if idx == 0 else ""}><summary>口播脚本与 Wan 2.1 分镜（{len(item["wan_shots"])} 镜）</summary>'
            f'<p class="narration">{esc(narration)}</p><ul class="shot-list">{shot_rows}</ul></details>'
            f'<div class="plat-grid">{"".join(plat_cards)}</div>'
            f'</section>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(page_title)}</title>
<style>
:root {{ --bg:#0d1016; --card:#151923; --line:#262d3d; --text:#f3efe6; --muted:#9aa5b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:28px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; line-height:1.55; }}
.wrap {{ max-width:1280px; margin:0 auto; }}
header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; border-bottom:1px solid var(--line); padding-bottom:18px; margin-bottom:24px; }}
header h1 {{ margin:0; font-size:24px; letter-spacing:0.4px; }}
.quick-links {{ display:flex; gap:10px; flex-wrap:wrap; }}
.quick-links a {{ color:var(--bg); background:var(--gold); text-decoration:none; padding:7px 13px; border-radius:8px; font-weight:700; font-size:13px; }}
.item-card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:22px; margin-bottom:24px; }}
.item-head {{ display:flex; justify-content:space-between; align-items:flex-start; gap:16px; margin-bottom:16px; }}
.item-head h2 {{ margin:6px 0 4px; font-size:20px; }}
.eyebrow {{ display:inline-block; background:rgba(212,163,89,.16); color:var(--gold); border:1px solid rgba(212,163,89,.4); padding:2px 9px; border-radius:999px; font-size:12px; font-weight:700; }}
.subline {{ color:var(--muted); font-size:13px; }}
.badge {{ padding:5px 11px; border-radius:999px; font-size:12px; font-weight:700; white-space:nowrap; }}
.badge-ok {{ background:rgba(52,211,153,.15); color:var(--ok); border:1px solid rgba(52,211,153,.4); }}
.badge-warn {{ background:rgba(245,158,11,.15); color:var(--warn); border:1px solid rgba(245,158,11,.4); }}
.media-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:14px; margin-bottom:16px; }}
.media-card {{ background:#0f131b; border:1px solid var(--line); border-radius:10px; padding:10px; }}
.media-card .label {{ font-size:12px; color:var(--gold); margin-bottom:6px; font-weight:700; }}
.media-card img, .media-card video {{ width:100%; max-height:320px; object-fit:contain; border-radius:6px; background:#000; }}
.script-box {{ background:#0f131b; border:1px solid var(--line); border-radius:10px; padding:12px 14px; margin-bottom:16px; }}
.script-box summary {{ cursor:pointer; font-weight:700; color:var(--gold); }}
.narration {{ margin:10px 0; color:#e7e2d8; white-space:pre-wrap; }}
.shot-list {{ margin:8px 0 0; padding-left:18px; color:var(--muted); font-size:13px; }}
.shot-beat {{ color:var(--text); font-weight:700; }}
.shot-prompt {{ margin:2px 0 8px; font-family:Consolas,monospace; font-size:12px; color:#b8c3d6; }}
.plat-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:14px; }}
.plat-card {{ background:#0f131b; border:1px solid var(--line); border-radius:10px; padding:14px; display:flex; flex-direction:column; gap:8px; }}
.plat-head {{ display:flex; justify-content:space-between; align-items:center; font-size:13px; color:var(--gold); }}
.field-label {{ font-size:11px; color:var(--muted); text-transform:uppercase; }}
.copy-box {{ background:#161c27; border-radius:6px; padding:8px 10px; font-size:13px; word-break:break-word; }}
.copy-box.small {{ font-size:12px; color:#cfd7e6; }}
.sr-copy {{ position:absolute; left:-9999px; width:1px; height:1px; }}
.copy-btn {{ margin-top:auto; background:var(--gold); color:#11141b; border:0; border-radius:8px; padding:8px 12px; font-weight:700; cursor:pointer; font-size:13px; }}
.copy-btn:hover {{ filter:brightness(1.08); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Studio 离线交付预览看板</h1>
    <div class="subline">模式：{esc(mode)} · 共 {len(enriched_items)} 条内容 · 全离线运行（零外网依赖）</div>
  </div>
  <div class="quick-links">
    <a href="{esc(calendar_rel)}">排期表 CSV (Excel)</a>
    <a href="{esc(wan_rel)}">Wan 2.1 分镜队列 JSON</a>
    <a href="{esc(chapters_rel)}">章节时间戳 TXT</a>
    <a href="{esc(fcpxml_rel)}">剪辑工程 FCPXML</a>
  </div>
</header>
{"".join(blocks)}
</div>
<script>
function copyField(id, btn) {{
  var el = document.getElementById(id);
  if (!el) return;
  var text = el.value;
  var done = function() {{
    var orig = btn.textContent;
    btn.textContent = '已复制到剪贴板';
    setTimeout(function() {{ btn.textContent = orig; }}, 1400);
  }};
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(text).then(done).catch(function() {{
      el.select(); document.execCommand('copy'); done();
    }});
  }} else {{
    el.select(); document.execCommand('copy'); done();
  }}
}}
</script>
</body>
</html>
"""


def build_publish_kit(
    target_dir: str | Path,
    *,
    start_date: str | None = None,
    interval_days: int = 1,
) -> dict[str, Any]:
    """Generate publish_kit/ (Excel-safe CSV, platform copy cards, Wan 2.1 queue) and offline studio_preview.html."""
    root = Path(target_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {root}")
    mode, raw_items = _discover_delivery_items(root)

    if start_date:
        base_day = date.fromisoformat(str(start_date).strip())
    else:
        base_day = datetime.now().date()
    step_days = max(0, int(interval_days))

    kit_dir = root / "publish_kit"
    kit_dir.mkdir(parents=True, exist_ok=True)

    csv_rows: list[dict[str, Any]] = []
    all_wan_shots: list[dict[str, Any]] = []
    copy_cards: list[dict[str, Any]] = []
    enriched_items: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_items):
        pack = item["pack"]
        dman = item["delivery_manifest"]
        assets = _find_media_assets(root, item["dir"], dman)
        wan_shots = _extract_wan21_shots(pack, item_id=item["id"])
        all_wan_shots.extend(wan_shots)
        enriched_items.append({"id": item["id"], "pack": pack, "assets": assets, "wan_shots": wan_shots})

        slot_day = (base_day + timedelta(days=idx * step_days)).isoformat()
        audit = pack.get("quality_audit") or {}
        q_score = audit.get("score", "")
        risk_terms = [str(r.get("term")) for r in (audit.get("risk_words_found") or []) if isinstance(r, dict) and r.get("term")]
        risk_flag = "PASS" if not risk_terms else f"CHECK:{','.join(risk_terms)}"

        platforms = pack.get("platforms") if isinstance(pack.get("platforms"), dict) else {}
        for pkey, pdata in platforms.items():
            if not isinstance(pdata, dict):
                continue
            slot_time, default_cover = _PLATFORM_SLOTS.get(pkey, ("20:00", "cover_9x16.jpg"))
            title = str(pdata.get("selected_title") or "")
            limit = int(pdata.get("title_max_chars") or 100)
            desc = str(pdata.get("description") or "")
            tags = " ".join(pdata.get("hashtags") or [])
            pinned = str(pdata.get("pinned_comment") or "")
            cover_key = "cover_16x9" if default_cover == "cover_16x9.jpg" else "cover_9x16"
            video_key = "video_16x9" if pkey == "bilibili" else "video_9x16"

            csv_rows.append({
                "slot_date": slot_day,
                "slot_time": slot_time,
                "item_id": item["id"],
                "platform": pdata.get("display_name") or pkey,
                "aspect": pdata.get("recommended_aspect") or "",
                "title": title,
                "title_chars": f"{len(title)}/{limit}",
                "description": desc,
                "hashtags": tags,
                "pinned_comment": pinned,
                "cover_file": assets.get(cover_key, ""),
                "video_file": assets.get(video_key, assets.get("video_16x9", "")),
                "quality_score": q_score,
                "risk_status": risk_flag,
            })

            card_name = f"{pkey}.txt" if mode == "single" else f"{item['id']}_{pkey}.txt"
            card_path = kit_dir / card_name
            card_text = "\n".join([
                f"=== {pdata.get('display_name') or pkey} ({pdata.get('recommended_aspect') or ''}) ===",
                f"建议发布时间：{slot_day} {slot_time}",
                f"标题字数核查：{len(title)}/{limit} ({'OK' if len(title) <= limit else 'OVER'})",
                "",
                "[主标题]",
                title,
                "",
                "[正文/简介]",
                desc,
                "",
                "[话题标签]",
                tags,
                "",
                "[首条置顶评论]",
                pinned,
            ]) + "\n"
            card_path.write_text(card_text, encoding="utf-8")
            copy_cards.append({"file": f"publish_kit/{card_name}", "sha256": _sha256_file(card_path)})

    csv_path = kit_dir / "publish_calendar.csv"
    fieldnames = [
        "slot_date", "slot_time", "item_id", "platform", "aspect", "title", "title_chars",
        "description", "hashtags", "pinned_comment", "cover_file", "video_file", "quality_score", "risk_status",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    wan_path = kit_dir / "wan21_shots_queue.json"
    wan_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "total_shots": len(all_wan_shots),
        "vram_budget_gb": 12,
        "shots": all_wan_shots,
    }
    wan_path.write_text(json.dumps(wan_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    chapters_info, fcpxml_info = _write_chapters_and_fcpxml(root, kit_dir, enriched_items)

    preview_path = root / "studio_preview.html"
    preview_html = _render_studio_preview_html(
        mode=mode,
        root=root,
        enriched_items=enriched_items,
        calendar_rel="publish_kit/publish_calendar.csv",
        wan_rel="publish_kit/wan21_shots_queue.json",
        chapters_rel=chapters_info["file"],
        fcpxml_rel=fcpxml_info["file"],
    )
    preview_path.write_text(preview_html, encoding="utf-8")

    return {
        "mode": mode,
        "items_count": len(enriched_items),
        "calendar_rows": len(csv_rows),
        "wan21_shots_count": len(all_wan_shots),
        "studio_preview_html": {"file": preview_path.name, "sha256": _sha256_file(preview_path)},
        "publish_calendar_csv": {"file": "publish_kit/publish_calendar.csv", "sha256": _sha256_file(csv_path)},
        "wan21_shots_queue_json": {"file": "publish_kit/wan21_shots_queue.json", "sha256": _sha256_file(wan_path)},
        "chapters_txt": chapters_info,
        "timeline_edit_fcpxml": fcpxml_info,
        "copy_cards_count": len(copy_cards),
    }


def _check_ffmpeg_encoders(ffmpeg_exe: str | None) -> list[str]:
    if not ffmpeg_exe:
        return []
    res = subprocess.run(
        [ffmpeg_exe, "-hide_banner", "-encoders"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
        check=False,
    )
    if res.returncode != 0:
        return []
    out = res.stdout or ""
    return [enc for enc in ("h264_amf", "hevc_amf", "h264_nvenc", "libx264") if enc in out]


def run_studio_doctor(*, probe_timeout: float = 0.45, workspace_root: str | Path = ".") -> dict[str, Any]:
    """Read-only full-stack Muse creative/video readiness diagnostic (never starts background services)."""
    from muse.cantonese_copy_director import probe_local_chat_model

    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
            if os.path.isfile(cand):
                ffmpeg_exe = cand
                break
    encoders = _check_ffmpeg_encoders(ffmpeg_exe)

    pillow_ver = None
    try:
        import PIL

        pillow_ver = getattr(PIL, "__version__", "installed")
    except Exception as exc:
        record_suppressed_error("creative_publish_studio.run_studio_doctor", exc)
        pillow_ver = None

    cjk_fonts = [
        p
        for p in (
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\NotoSansSC-VF.ttf",
            r"C:\Windows\Fonts\simhei.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        )
        if os.path.isfile(p)
    ]

    llm_targets = [
        ("Qwen4_ROCm_极限版", "http://127.0.0.1:8080/v1", 8080),
        ("LM_Studio", "http://127.0.0.1:1234/v1", 1234),
        ("Muse_LlamaFallback", "http://127.0.0.1:1235/v1", 1235),
        ("Ollama", "http://127.0.0.1:11434/v1", 11434),
    ]
    llm_rows: list[dict[str, Any]] = []
    active_llm: dict[str, Any] | None = None
    for name, ep, port in llm_targets:
        model_id, reason = probe_local_chat_model(ep, probe_timeout=probe_timeout)
        row = {"service": name, "endpoint": ep, "port": port, "online": bool(model_id), "model_id": model_id, "status": reason}
        llm_rows.append(row)
        if model_id and active_llm is None:
            active_llm = row

    comfy_online = False
    sock = socket.socket()
    sock.settimeout(min(0.4, probe_timeout))
    try:
        if sock.connect_ex(("127.0.0.1", 8188)) == 0:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open("http://127.0.0.1:8188/system_stats", timeout=0.6) as resp:
                comfy_online = resp.status == 200
    except Exception as exc:
        record_suppressed_error("creative_publish_studio.run_studio_doctor", exc)
        comfy_online = False
    finally:
        sock.close()

    root_path = Path(workspace_root).resolve()
    disk = shutil.disk_usage(root_path)
    free_gb = round(disk.free / (1024**3), 2)

    tts_model_dir = root_path / "data" / "models" / "canto-tts-nano"
    asr_model_dir = root_path / "data" / "models" / "whisper-small-cantonese"
    tts_pkg_dir = root_path / ".muse-canto-tts-py314"

    deps = {
        "pillow": pillow_ver,
        "canto_tts_model_ready": tts_model_dir.is_dir(),
        "canto_tts_runtime_ready": tts_pkg_dir.is_dir(),
        "whisper_cantonese_model_ready": asr_model_dir.is_dir(),
        "faster_whisper_in_venv": importlib.util.find_spec("faster_whisper") is not None,
        "pytest": importlib.util.find_spec("pytest") is not None,
    }

    checks = {
        "ffmpeg_ready": bool(ffmpeg_exe),
        "hw_encoder_ready": any(e in encoders for e in ("h264_amf", "h264_nvenc")),
        "cover_studio_ready": bool(pillow_ver and cjk_fonts),
        "cantonese_tts_ready": bool(deps["canto_tts_model_ready"]),
        "cantonese_asr_ready": bool(deps["whisper_cantonese_model_ready"]),
        "offline_creative_engine_ready": True,
        "live_llm_online": active_llm is not None,
        "comfyui_online": comfy_online,
        "disk_headroom_ok": free_gb >= 5.0,
    }
    hints: list[str] = []
    if not active_llm:
        hints.append("本机 LLM 均离线（默认自动走离线创作引擎）；如需 Qwen4-35B-A3B 真机创作，手动启动 Qwen4_AD-IQ3_S_ROCm_极限版_一键启动.bat (:8080)。")
    if not comfy_online:
        hints.append("ComfyUI (:8188) 离线；可用 `muse publish` 先导出 publish_kit/wan21_shots_queue.json，待启动 ComfyUI 后送入渲染。")
    if not checks["ffmpeg_ready"]:
        hints.append("未检测到 FFmpeg，视频合成与封面抽帧需要安装 FFmpeg。")

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "workspace": {"root": str(root_path), "free_gb": free_gb},
        "ffmpeg": {"path": ffmpeg_exe, "encoders": encoders},
        "fonts": {"cjk_available_count": len(cjk_fonts), "primary": cjk_fonts[0] if cjk_fonts else None},
        "dependencies": deps,
        "active_llm": active_llm,
        "llm_endpoints": llm_rows,
        "comfyui": {"endpoint": "http://127.0.0.1:8188", "online": comfy_online},
        "checks": checks,
        "hints": hints,
    }
