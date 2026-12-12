"""Interactive Multi-Platform Publish Checklist & Release Tracker (offline HTML, Markdown & JSON).

Maps every ready or pending deliverable (16:9 branded/mastered video, 9:16 Shorts, 3:4/1:1 carousel,
illustrated WeChat/Zhihu article, broadcast podcast MP3, and localized editions) into an actionable
per-platform publishing runbook with one-click copy buttons, localStorage checkbox persistence,
missing-asset CLI hints, and prefilled `muse feedback` commands.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from datetime import datetime, timezone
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
        record_suppressed_error("creative_publish_checklist._safe_json", exc)
        return None


def _pick_first(base: Path, candidates: list[Path]) -> str | None:
    for cand in candidates:
        if cand.is_file() and cand.stat().st_size > 0:
            return cand.relative_to(base).as_posix()
    return None


def _extract_copy(pack: dict[str, Any], key: str, fallback_title: str) -> tuple[str, str, str]:
    plat = (pack.get("platforms") or {}).get(key) or {}
    title = str(plat.get("selected_title") or plat.get("title") or fallback_title).strip()
    body = str(
        plat.get("caption")
        or plat.get("description")
        or plat.get("body")
        or pack.get("summary")
        or pack.get("narration_script")
        or ""
    ).strip()
    raw_tags = plat.get("hashtags") or plat.get("tags") or []
    if isinstance(raw_tags, list):
        tags = " ".join(str(t).strip() if str(t).strip().startswith("#") else f"#{str(t).strip()}" for t in raw_tags if str(t).strip())
    else:
        tags = str(raw_tags or "").strip()
    return title, body, tags


def _build_project_tasks(proj_dir: Path, rel_dir: str, pack: dict[str, Any]) -> list[dict[str, Any]]:
    topic = str(pack.get("topic") or proj_dir.name).strip()
    style = str(pack.get("style") or "editorial").strip()
    tasks: list[dict[str, Any]] = []

    def _add_task(
        platform_key: str,
        feedback_platform: str,
        channel: str,
        title: str,
        copy_text: str,
        hashtags: str,
        asset_files: list[str],
        cover_file: str | None,
        missing_hint: str,
    ) -> None:
        ready = len(asset_files) > 0
        tid = hashlib.sha256(f"{rel_dir}|{platform_key}".encode("utf-8")).hexdigest()[:12]
        safe_topic = topic.replace('"', "'")
        fb_cmd = (
            f'python -m muse.main feedback record --topic "{safe_topic}" '
            f'--platform {feedback_platform} --views 0 --likes 0 --style {style} --cover-variant A'
        )
        tasks.append(
            {
                "task_id": tid,
                "rel_dir": rel_dir,
                "topic": topic,
                "platform_key": platform_key,
                "channel": channel,
                "title": title,
                "copy_text": copy_text[:500],
                "hashtags": hashtags,
                "asset_files": asset_files,
                "cover_file": cover_file,
                "readiness": "READY" if ready else "MISSING",
                "missing_hint": "" if ready else missing_hint,
                "feedback_cmd": fb_cmd,
            }
        )

    # 1. Bilibili / YouTube 16:9 Master Video
    bili_t, bili_body, bili_tags = _extract_copy(pack, "bilibili", topic)
    master_16x9 = _pick_first(
        proj_dir,
        [
            *(sorted((proj_dir / "branded_video").glob("*_branded.mp4")) if (proj_dir / "branded_video").is_dir() else []),
            *(sorted((proj_dir / "bgm_mixed").glob("*_bgm.mp4")) if (proj_dir / "bgm_mixed").is_dir() else []),
            *(sorted((proj_dir / "audio_master").glob("*_mastered.mp4")) if (proj_dir / "audio_master").is_dir() else []),
            *(sorted((proj_dir / "landscape_720p").glob("*.mp4")) if (proj_dir / "landscape_720p").is_dir() else []),
        ],
    )
    cover_16x9 = _pick_first(
        proj_dir,
        [
            *(sorted((proj_dir / "covers").glob("*16x9*.png")) if (proj_dir / "covers").is_dir() else []),
            *(sorted((proj_dir / "covers").glob("*landscape*.png")) if (proj_dir / "covers").is_dir() else []),
        ],
    )
    chapters = _pick_first(proj_dir, [proj_dir / "SERIES_CHAPTERS.txt", proj_dir / "publish_kit" / "chapters.txt"])
    bili_assets = [f for f in (master_16x9, chapters) if f]
    _add_task(
        "bilibili_youtube",
        "bilibili",
        "B站 / YouTube (16:9 横屏主视频)",
        bili_t,
        bili_body,
        bili_tags,
        bili_assets,
        cover_16x9,
        f'python -m muse.main video "{rel_dir}" --auto-kinetic-shots',
    )

    # 2. Douyin / Channels / Shorts 9:16
    dy_t, dy_body, dy_tags = _extract_copy(pack, "douyin", topic)
    sl_man = _safe_json(proj_dir / "highlight_slices" / "slices_manifest.json")
    dy_assets: list[str] = []
    if sl_man and (sl_man.get("clips") or []):
        for clip in sl_man["clips"][:3]:
            if isinstance(clip, dict) and clip.get("file"):
                dy_assets.append(f"highlight_slices/{clip['file']}")
    else:
        p_vid = _pick_first(
            proj_dir,
            [
                *(sorted((proj_dir / "portrait_1080x1920").glob("*.mp4")) if (proj_dir / "portrait_1080x1920").is_dir() else []),
                *(sorted((proj_dir / "portrait_720p").glob("*.mp4")) if (proj_dir / "portrait_720p").is_dir() else []),
            ],
        )
        if p_vid:
            dy_assets.append(p_vid)
    cover_9x16 = _pick_first(
        proj_dir,
        [
            *(sorted((proj_dir / "covers").glob("*9x16*.png")) if (proj_dir / "covers").is_dir() else []),
            *(sorted((proj_dir / "covers").glob("*portrait*.png")) if (proj_dir / "covers").is_dir() else []),
        ],
    )
    _add_task(
        "douyin_shorts",
        "douyin",
        "抖音 / 视频号 / Shorts (9:16 竖屏)",
        dy_t,
        dy_body,
        dy_tags,
        dy_assets,
        cover_9x16,
        f'python -m muse.main slice "{rel_dir}"',
    )

    # 3. Xiaohongshu Carousel
    xhs_t, xhs_body, xhs_tags = _extract_copy(pack, "xiaohongshu", topic)
    car_man = _safe_json(proj_dir / "carousel_kit" / "carousel_manifest.json")
    xhs_assets: list[str] = []
    if car_man:
        for cand in ("carousel_kit/CAROUSEL_CONTACT_SHEET.jpg", "carousel_kit/CAROUSEL_POST.md"):
            if (proj_dir / cand).is_file():
                xhs_assets.append(cand)
        if not xhs_assets:
            xhs_assets.append("carousel_kit/carousel_manifest.json")
    _add_task(
        "xiaohongshu_carousel",
        "xiaohongshu",
        "小红书图文滑卡 (3:4 / 1:1)",
        xhs_t,
        xhs_body,
        xhs_tags,
        xhs_assets,
        "carousel_kit/CAROUSEL_CONTACT_SHEET.jpg" if (proj_dir / "carousel_kit" / "CAROUSEL_CONTACT_SHEET.jpg").is_file() else cover_9x16,
        f'python -m muse.main carousel "{rel_dir}"',
    )

    # 4. WeChat MP / Zhihu Illustrated Article
    art_assets = [
        rel
        for rel in ("article_kit/ARTICLE_WECHAT.html", "article_kit/ARTICLE_MARKDOWN.md")
        if (proj_dir / rel).is_file()
    ]
    _add_task(
        "wechat_zhihu_article",
        "bilibili",
        "微信公众号 / 知乎专栏 (实景配图长文)",
        bili_t,
        bili_body,
        bili_tags,
        art_assets,
        cover_16x9,
        f'python -m muse.main article "{rel_dir}"',
    )

    # 5. Podcast MP3
    pod_assets = ["audio_master/podcast_master.mp3"] if (proj_dir / "audio_master" / "podcast_master.mp3").is_file() else []
    _add_task(
        "podcast_audio",
        "youtube_shorts",
        "小宇宙 / Apple Podcasts (广播级音频)",
        topic,
        bili_body,
        bili_tags,
        pod_assets,
        cover_16x9,
        f'python -m muse.main audio-master "{rel_dir}"',
    )

    # 6. Localized Multi-Language Editions
    loc_man = _safe_json(proj_dir / "localized" / "localization_manifest.json")
    loc_assets: list[str] = []
    locs_label = "zh-CN, en-US"
    if loc_man and (loc_man.get("locales_generated") or []):
        locs_label = ", ".join(loc_man["locales_generated"])
        loc_assets.append("localized/localization_manifest.json")
    _add_task(
        "localized_editions",
        "youtube_shorts",
        f"跨区 / 海外多语言版 ({locs_label})",
        topic,
        bili_body,
        bili_tags,
        loc_assets,
        cover_16x9,
        f'python -m muse.main localize "{rel_dir}" --locales zh-CN,en-US',
    )
    return tasks


def _render_checklist_html(payload: dict[str, Any]) -> str:
    esc = html.escape
    cards = []
    for t in payload["tasks"]:
        is_ready = t["readiness"] == "READY"
        assets_html = (
            "".join(f"<code>{esc(a)}</code> " for a in t["asset_files"])
            if t["asset_files"]
            else f"<span class='warn-txt'>待生成：<code>{esc(t['missing_hint'])}</code></span>"
        )
        copy_blob = (t["copy_text"] + ("\n\n" + t["hashtags"] if t["hashtags"] else "")).strip()
        cards.append(
            f"<div class='task' data-ready='{'1' if is_ready else '0'}' data-tid='{esc(t['task_id'])}'>"
            "<div class='task-head'>"
            f"<label class='chk'><input type='checkbox' data-tid='{esc(t['task_id'])}' onchange='toggleTask(this)'> "
            f"<strong>{esc(t['channel'])}</strong></label>"
            f"<span class='pill {'ok' if is_ready else 'warn'}'>{esc(t['readiness'])}</span>"
            "</div>"
            f"<div class='sub'>项目：<code>{esc(t['rel_dir'])}</code> · 封面：<code>{esc(t['cover_file'] or '无')}</code></div>"
            f"<div class='title-line'>标题：<b>{esc(t['title'])}</b></div>"
            f"<div class='assets'>交付文件：{assets_html}</div>"
            "<div class='actions'>"
            f"<button onclick='copyText(this)' data-copy='{esc(t['title'])}'>复制标题</button>"
            f"<button class='sec' onclick='copyText(this)' data-copy='{esc(copy_blob)}'>复制正文与标签</button>"
            f"<button class='sec' onclick='copyText(this)' data-copy='{esc(t['feedback_cmd'])}'>复制复盘回写命令</button>"
            "</div></div>"
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 多平台发布勾选清单</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:24px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1120px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:18px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.bar {{ height:8px; background:#1c2436; border-radius:99px; overflow:hidden; margin:10px 0 16px; }}
.bar > i {{ display:block; height:100%; background:linear-gradient(90deg,#d4a359,#34d399); width:0%; transition:width .2s; }}
.filters {{ display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px; align-items:center; }}
.task {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; margin-bottom:12px; }}
.task.done {{ opacity:.62; border-color:#26493d; }}
.task-head {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
.chk {{ display:flex; align-items:center; gap:8px; cursor:pointer; font-size:14px; }}
.title-line {{ margin-top:8px; font-size:14px; }}
.assets {{ margin-top:6px; font-size:12px; color:#cbd5e1; line-height:1.7; }}
.warn-txt {{ color:var(--warn); }}
.actions {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; }}
button {{ background:var(--gold); color:#11141c; border:0; border-radius:7px; padding:6px 11px; font-size:12px; font-weight:700; cursor:pointer; }}
button.sec {{ background:#1d2434; color:var(--text); border:1px solid var(--line); }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
code {{ background:#0d111a; padding:2px 6px; border-radius:5px; font-size:12px; }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 多平台发布执行清单</h1>
    <div class="sub">扫描源：{esc(payload['source_path'])} · 项目 {payload['projects_count']} 个 · 就绪 {payload['ready_tasks']}/{payload['total_tasks']} ({payload['readiness_pct']}%)</div>
  </div>
  <div class="sub" id="doneStat">已勾选发布：0 / {payload['total_tasks']}</div>
</header>
<div class="bar"><i id="doneBar"></i></div>
<div class="filters">
  <button onclick="filterMode('all')">全部 ({payload['total_tasks']})</button>
  <button class="sec" onclick="filterMode('ready')">仅已就绪 ({payload['ready_tasks']})</button>
  <button class="sec" onclick="filterMode('missing')">仅待补齐 ({payload['pending_tasks']})</button>
  <button class="sec" onclick="resetChecks()">清空本地勾选</button>
</div>
{"".join(cards) or "<div class='task'>暂无可发布交付包</div>"}
</div>
<script>
const KEY = 'muse_publish_checklist_v17';
function loadState() {{ try {{ return JSON.parse(localStorage.getItem(KEY) || '{{}}'); }} catch(e) {{ return {{}}; }} }}
function saveState(st) {{ try {{ localStorage.setItem(KEY, JSON.stringify(st)); }} catch(e) {{}} }}
function refreshStats() {{
  const boxes = Array.from(document.querySelectorAll('input[type=checkbox][data-tid]'));
  const done = boxes.filter(b => b.checked).length;
  document.getElementById('doneStat').textContent = '已勾选发布：' + done + ' / ' + boxes.length;
  document.getElementById('doneBar').style.width = (boxes.length ? Math.round(done * 100 / boxes.length) : 0) + '%';
}}
function toggleTask(el) {{
  const st = loadState();
  st[el.dataset.tid] = !!el.checked;
  saveState(st);
  el.closest('.task').classList.toggle('done', !!el.checked);
  refreshStats();
}}
function resetChecks() {{
  saveState({{}});
  document.querySelectorAll('input[type=checkbox][data-tid]').forEach(b => {{ b.checked = false; b.closest('.task').classList.remove('done'); }});
  refreshStats();
}}
function filterMode(mode) {{
  document.querySelectorAll('.task[data-tid]').forEach(el => {{
    const r = el.dataset.ready === '1';
    el.style.display = (mode === 'all' || (mode === 'ready' && r) || (mode === 'missing' && !r)) ? '' : 'none';
  }});
}}
async function copyText(btn) {{
  const txt = btn.dataset.copy || '';
  try {{ await navigator.clipboard.writeText(txt); }} catch(e) {{
    const ta = document.createElement('textarea'); ta.value = txt; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove();
  }}
  const orig = btn.textContent; btn.textContent = '已复制'; setTimeout(() => btn.textContent = orig, 1200);
}}
(function init() {{
  const st = loadState();
  document.querySelectorAll('input[type=checkbox][data-tid]').forEach(b => {{
    if (st[b.dataset.tid]) {{ b.checked = true; b.closest('.task').classList.add('done'); }}
  }});
  refreshStats();
}})();
</script>
</body>
</html>
"""


def build_publish_checklist(
    target_path: str | Path = "artifacts",
    *,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build an offline multi-platform publish checklist for a single delivery folder or entire artifacts root."""
    root = Path(target_path).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Target directory not found: {root}")

    single_pack = _safe_json(root / "creative_pack.json")
    tasks: list[dict[str, Any]] = []
    projects_count = 0

    if single_pack is not None:
        tasks.extend(_build_project_tasks(root, root.name, single_pack))
        projects_count = 1
    else:
        for cp in sorted(root.rglob("creative_pack.json")):
            if "localized" in cp.relative_to(root).parts:
                continue
            pack = _safe_json(cp)
            if not pack:
                continue
            rel = cp.parent.relative_to(root).as_posix()
            tasks.extend(_build_project_tasks(cp.parent, rel, pack))
            projects_count += 1

    ready_tasks = sum(1 for t in tasks if t["readiness"] == "READY")
    pending_tasks = len(tasks) - ready_tasks
    readiness_pct = round((ready_tasks / max(1, len(tasks))) * 100.0, 1) if tasks else 0.0

    payload: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_path": str(root),
        "projects_count": projects_count,
        "total_tasks": len(tasks),
        "ready_tasks": ready_tasks,
        "pending_tasks": pending_tasks,
        "readiness_pct": readiness_pct,
        "tasks": tasks,
    }

    out = Path(output_dir).resolve() if output_dir is not None else (root / "publish_checklist")
    out.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    html_path = out / "PUBLISH_CHECKLIST.html"
    html_path.write_text(_render_checklist_html(payload), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        "# Muse 多平台发布勾选清单",
        "",
        f"- **扫描源**：`{root}`",
        f"- **项目数**：{projects_count}｜**就绪发布项**：{ready_tasks}/{len(tasks)}（{readiness_pct}%）",
        "",
    ]
    for t in tasks:
        mark = "READY" if t["readiness"] == "READY" else "MISSING"
        files_s = ", ".join(f"`{a}`" for a in t["asset_files"]) if t["asset_files"] else f"待补齐：`{t['missing_hint']}`"
        md_lines.extend(
            [
                f"- [ ] **[{mark}] {t['channel']}** — `{t['rel_dir']}`",
                f"  - 标题：{t['title']}",
                f"  - 资产：{files_s}" + (f"｜封面：`{t['cover_file']}`" if t["cover_file"] else ""),
                f"  - 标签：{t['hashtags'] or '无'}",
                f"  - 发布后复盘：`{t['feedback_cmd']}`",
            ]
        )
    md_lines.append("")
    md_path = out / "PUBLISH_CHECKLIST.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    json_path = out / "publish_checklist.json"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    payload["output_dir"] = str(out)
    payload["artifacts"] = {
        "html": {"file": html_path.name, "sha256": _sha256_file(html_path)},
        "markdown": {"file": md_path.name, "sha256": _sha256_file(md_path)},
        "json": {"file": json_path.name, "sha256": _sha256_file(json_path)},
        "sha256sums": sums_path.name,
    }
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse checklist",
        description="Build interactive offline Multi-Platform Publish Checklist & Release Tracker (HTML, Markdown & JSON).",
    )
    parser.add_argument("target_path", nargs="?", default="artifacts", help="Single delivery dir or workspace artifacts root")
    parser.add_argument("--output-dir", default=None, help="Output directory (default: <target_path>/publish_checklist)")
    args = parser.parse_args(argv)
    res = build_publish_checklist(args.target_path, output_dir=args.output_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0
