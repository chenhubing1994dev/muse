"""Offline Client Review Player & Timecode Annotation Importer (`muse review`).

1. `build_review_pack`: Generates a zero-CDN, single-page offline HTML5 review player
   (`REVIEW_PLAYER.html`) with live SMPTE timecode display, clickable SRT transcript rail,
   timecode-anchored reviewer annotations (`localStorage` persisted), and one-click JSON export.
2. `import_review_notes`: Parses exported reviewer JSON annotations into a prioritized Markdown
   editing action checklist (`REVIEW_ACTION_LIST.md`), DaVinci Resolve / Premiere Pro compatible
   CMX 3600 marker EDL (`review_markers.edl`), CSV marker sheet (`review_markers.csv`), and
   `SHA256SUMS.txt`.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_SRT_BLOCK_RE = re.compile(
    r"(\d+)\s*\r?\n"
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*\r?\n"
    r"([\s\S]*?)(?=\r?\n\r?\n|\Z)"
)

_SEVERITY_EDL_COLOR = {
    "blocker": "ResolveColorRed",
    "必改": "ResolveColorRed",
    "high": "ResolveColorRed",
    "suggestion": "ResolveColorYellow",
    "建议": "ResolveColorYellow",
    "approved": "ResolveColorGreen",
    "通过": "ResolveColorGreen",
}


def _resolve_ffprobe() -> str | None:
    found = shutil.which("ffprobe")
    if found:
        return found
    for cand in (r"D:\ffmpeg\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe"):
        if os.path.isfile(cand):
            return cand
    return None


def _probe_video_info(mp4: Path) -> dict[str, Any]:
    ffprobe = _resolve_ffprobe()
    info = {"width": 1280, "height": 720, "fps": 24.0, "duration_sec": 0.0}
    if not ffprobe or not mp4.is_file():
        return info
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,r_frame_rate:format=duration",
                "-of",
                "json",
                str(mp4),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        if streams:
            st = streams[0]
            info["width"] = int(st.get("width") or 1280)
            info["height"] = int(st.get("height") or 720)
            rate = str(st.get("r_frame_rate") or "24/1")
            if "/" in rate:
                num, den = rate.split("/", 1)
                if float(den) > 0:
                    info["fps"] = round(float(num) / float(den), 3)
            else:
                info["fps"] = round(float(rate), 3)
        dur = (data.get("format") or {}).get("duration")
        if dur is not None:
            info["duration_sec"] = round(float(dur), 2)
    except Exception as exc:
        record_suppressed_error("creative_review_pack._probe_video_info", exc)
    return info


def seconds_to_smpte(seconds: float, fps: float = 24.0) -> str:
    """Convert non-negative seconds into SMPTE HH:MM:SS:FF timecode."""
    safe_fps = max(1, int(round(fps or 24.0)))
    total_frames = max(0, int(round(max(0.0, float(seconds)) * safe_fps)))
    frames = total_frames % safe_fps
    total_secs = total_frames // safe_fps
    secs = total_secs % 60
    total_mins = total_secs // 60
    mins = total_mins % 60
    hrs = total_mins // 60
    return f"{hrs:02d}:{mins:02d}:{secs:02d}:{frames:02d}"


def parse_srt_cues(srt_text: str) -> list[dict[str, Any]]:
    """Parse SRT subtitle text into timestamped cue dictionaries."""
    cues: list[dict[str, Any]] = []
    for m in _SRT_BLOCK_RE.finditer(srt_text):
        idx = int(m.group(1))
        h1, m1, s1, ms1 = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
        h2, m2, s2, ms2 = int(m.group(6)), int(m.group(7)), int(m.group(8)), int(m.group(9))
        start_s = round(h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0, 3)
        end_s = round(h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0, 3)
        text = " ".join(line.strip() for line in m.group(10).splitlines() if line.strip())
        if text:
            cues.append({"index": idx, "start_sec": start_s, "end_sec": end_s, "text": text})
    return cues


def _find_best_video(delivery_dir: Path, explicit_video: str | Path | None = None) -> Path:
    if explicit_video is not None:
        vp = Path(explicit_video)
        if not vp.is_absolute():
            vp = (delivery_dir / vp).resolve()
        if vp.is_file():
            return vp
        raise FileNotFoundError(f"Video file not found: {vp}")
    for rel in (
        "branded_video",
        "bumper_packaged",
        "audio_master",
        "landscape_720p",
        "landscape_1080p",
        "portrait_720p",
    ):
        sub = delivery_dir / rel
        if sub.is_dir():
            mp4s = sorted(p for p in sub.glob("*.mp4") if p.stat().st_size > 4096)
            if mp4s:
                return mp4s[0]
    mp4s = sorted(p for p in delivery_dir.rglob("*.mp4") if p.stat().st_size > 4096)
    if mp4s:
        return mp4s[0]
    raise FileNotFoundError(f"No playable MP4 video found under: {delivery_dir}")


def _find_best_srt(delivery_dir: Path) -> Path | None:
    for cand in (
        delivery_dir / "bumper_packaged" / "subtitles_shifted.srt",
        delivery_dir / "landscape_720p" / "subtitles.srt",
        delivery_dir / "landscape_1080p" / "subtitles.srt",
        delivery_dir / "portrait_720p" / "subtitles.srt",
        delivery_dir / "subtitles.srt",
    ):
        if cand.is_file() and cand.stat().st_size > 5:
            return cand
    return None


def _render_review_player_html(
    *,
    project_name: str,
    title: str,
    reviewer: str,
    video_rel: str,
    video_sha256: str,
    fps: float,
    duration_sec: float,
    cues: list[dict[str, Any]],
) -> str:
    cues_json = json.dumps(cues, ensure_ascii=False)
    meta_json = json.dumps(
        {
            "project_name": project_name,
            "title": title,
            "reviewer": reviewer,
            "video_file": video_rel,
            "video_sha256": video_sha256,
            "fps": fps,
            "duration_sec": duration_sec,
        },
        ensure_ascii=False,
    )
    storage_key = f"muse_review_{project_name}_{video_sha256[:12]}"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 离线审片与时间码批注台 - {html.escape(title)}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --err:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:22px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1300px; margin:0 auto; }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:12px; margin-bottom:18px; }}
h1 {{ margin:0; font-size:22px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:4px; }}
.grid {{ display:grid; grid-template-columns:1.45fr 1fr; gap:18px; align-items:start; }}
@media (max-width: 960px) {{ .grid {{ grid-template-columns:1fr; }} }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; margin-bottom:16px; }}
.card h2 {{ margin:0 0 10px; font-size:15px; color:var(--gold); }}
video {{ width:100%; border-radius:10px; background:#000; border:1px solid var(--line); max-height:460px; }}
.tc-bar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-top:10px; padding:10px 12px; background:#0e131e; border-radius:10px; border:1px solid var(--line); }}
.tc {{ font-family:Consolas,monospace; font-size:18px; font-weight:700; color:var(--gold); }}
input, select, textarea {{ width:100%; background:#0c1018; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:8px 10px; font-size:13px; margin-top:6px; }}
.row2 {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
button {{ background:var(--gold); color:#0b0e15; border:none; border-radius:8px; padding:8px 14px; font-weight:700; cursor:pointer; font-size:13px; }}
button.sec {{ background:#1f293d; color:var(--text); border:1px solid var(--line); }}
.rail {{ max-height:240px; overflow-y:auto; display:flex; flex-direction:column; gap:6px; }}
.cue, .note {{ padding:8px 10px; border:1px solid var(--line); border-radius:8px; background:#0e131e; cursor:pointer; font-size:13px; }}
.cue:hover, .note:hover {{ border-color:var(--gold); }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; margin-right:6px; }}
.pill.必改 {{ background:rgba(248,113,113,.18); color:var(--err); }}
.pill.建议 {{ background:rgba(245,158,11,.18); color:var(--warn); }}
.pill.通过 {{ background:rgba(52,211,153,.18); color:var(--ok); }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse 离线审片与时间码批注台 · {html.escape(title)}</h1>
    <div class="sub">文件 SHA-256：<code>{html.escape(video_sha256[:16])}...</code> · 帧率：{fps} fps · 时长：{duration_sec}s</div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;">
    <button onclick="exportJson()">导出审片批注 JSON</button>
    <button class="sec" onclick="clearNotes()">清空本地批注</button>
  </div>
</header>
<div class="grid">
  <div>
    <div class="card">
      <video id="vid" controls preload="metadata" src="{html.escape(video_rel)}"></video>
      <div class="tc-bar">
        <div>当前时间码：<span class="tc" id="tcDisplay">00:00:00:00</span> <span class="sub" id="secDisplay">(0.00s)</span></div>
        <div style="display:flex;gap:6px;">
          <button class="sec" onclick="stepSec(-1)">-1s</button>
          <button class="sec" onclick="stepSec(1)">+1s</button>
          <button onclick="captureAndFocus()">在当前帧打点</button>
        </div>
      </div>
    </div>
    <div class="card">
      <h2>同步字幕轨（点击跳转到对应时间点 · 共 {len(cues)} 条）</h2>
      <div class="rail" id="cueRail"></div>
    </div>
  </div>
  <div>
    <div class="card">
      <h2>新增时间码批注</h2>
      <div class="row2">
        <input id="reviewer" value="{html.escape(reviewer)}" placeholder="审片人">
        <input id="pinSec" type="number" step="0.05" min="0" value="0" placeholder="秒数">
      </div>
      <div class="row2">
        <select id="category"><option value="画面">画面</option><option value="字幕">字幕</option><option value="配音">配音</option><option value="节奏">节奏</option><option value="合规">合规</option></select>
        <select id="severity"><option value="必改">必改</option><option value="建议">建议</option><option value="通过">通过</option></select>
      </div>
      <textarea id="noteText" rows="3" placeholder="输入具体修改意见（自动绑定当前时间码）"></textarea>
      <button style="margin-top:8px;width:100%;" onclick="addNote()">保存此时间码批注</button>
    </div>
    <div class="card">
      <h2>已记录批注（<span id="noteCount">0</span> 条 · 点击定位）</h2>
      <div class="rail" id="noteList" style="max-height:360px;"></div>
    </div>
  </div>
</div>
</div>
<script>
const META = {meta_json};
const CUES = {cues_json};
const STORE_KEY = {json.dumps(storage_key)};
const vid = document.getElementById('vid');
function fmtTc(sec) {{
  const fps = Math.max(1, Math.round(META.fps || 24));
  const tf = Math.max(0, Math.round(Math.max(0, sec) * fps));
  const f = tf % fps, ts = Math.floor(tf / fps);
  const s = ts % 60, tm = Math.floor(ts / 60), m = tm % 60, h = Math.floor(tm / 60);
  return [h, m, s, f].map(x => String(x).padStart(2, '0')).join(':');
}}
function esc(s) {{ return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}
vid.addEventListener('timeupdate', () => {{
  document.getElementById('tcDisplay').textContent = fmtTc(vid.currentTime);
  document.getElementById('secDisplay').textContent = '(' + vid.currentTime.toFixed(2) + 's)';
}});
function seekTo(sec) {{ vid.currentTime = Math.max(0, Number(sec) || 0); vid.pause(); }}
function stepSec(d) {{ seekTo((vid.currentTime || 0) + d); }}
function captureAndFocus() {{
  vid.pause();
  document.getElementById('pinSec').value = (vid.currentTime || 0).toFixed(2);
  document.getElementById('noteText').focus();
}}
function loadNotes() {{
  try {{ return JSON.parse(localStorage.getItem(STORE_KEY) || '[]'); }} catch {{ return []; }}
}}
function saveNotes(arr) {{ localStorage.setItem(STORE_KEY, JSON.stringify(arr)); renderNotes(); }}
function addNote() {{
  const text = document.getElementById('noteText').value.trim();
  if (!text) return;
  const sec = Number(document.getElementById('pinSec').value || vid.currentTime || 0);
  const arr = loadNotes();
  arr.push({{
    time_sec: Number(sec.toFixed(2)),
    timecode: fmtTc(sec),
    category: document.getElementById('category').value,
    severity: document.getElementById('severity').value,
    reviewer: document.getElementById('reviewer').value.trim() || 'Reviewer',
    comment: text,
    created_at: new Date().toISOString(),
  }});
  arr.sort((a, b) => a.time_sec - b.time_sec);
  document.getElementById('noteText').value = '';
  saveNotes(arr);
}}
function clearNotes() {{ saveNotes([]); }}
function renderNotes() {{
  const arr = loadNotes();
  document.getElementById('noteCount').textContent = arr.length;
  document.getElementById('noteList').innerHTML = arr.length ? arr.map((n, i) => `
    <div class="note" onclick="seekTo(${{n.time_sec}})">
      <div><span class="pill ${{esc(n.severity)}}">${{esc(n.severity)}}</span><code>${{esc(n.timecode)}}</code> · <b>${{esc(n.category)}}</b> · ${{esc(n.reviewer)}}</div>
      <div style="margin-top:4px;">${{esc(n.comment)}}</div>
    </div>
  `).join('') : '<div class="sub">暂无批注。播放并在关键帧点击“在当前帧打点”。</div>';
}}
function exportJson() {{
  const payload = {{
    schema: 'muse_review_notes_v21',
    exported_at: new Date().toISOString(),
    ...META,
    comments: loadNotes(),
  }};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = META.project_name + '_review_notes.json';
  a.click();
}}
document.getElementById('cueRail').innerHTML = CUES.length ? CUES.map(c => `
  <div class="cue" onclick="seekTo(${{c.start_sec}})"><code>${{fmtTc(c.start_sec)}}</code> ${{esc(c.text)}}</div>
`).join('') : '<div class="sub">未检测到配套 SRT 字幕文件。</div>';
renderNotes();
</script>
</body>
</html>
"""


def build_review_pack(
    delivery_dir: str | Path,
    *,
    video_path: str | Path | None = None,
    reviewer: str = "Client Reviewer",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build an offline HTML5 client review & timecode annotation package for a delivery directory."""
    src_dir = Path(delivery_dir).resolve()
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src_dir}")

    mp4 = _find_best_video(src_dir, video_path)
    out_root = Path(output_dir).resolve() if output_dir is not None else (src_dir / "review_pack")
    out_root.mkdir(parents=True, exist_ok=True)

    pack: dict[str, Any] = {}
    pack_p = src_dir / "creative_pack.json"
    if pack_p.is_file():
        try:
            pack = json.loads(pack_p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            record_suppressed_error("creative_review_pack.build_review_pack", exc)
            pack = {}

    title = str(pack.get("title_card") or pack.get("topic") or src_dir.name).strip()
    meta = _probe_video_info(mp4)
    video_sha = _sha256_file(mp4)
    try:
        video_rel = os.path.relpath(mp4, out_root).replace("\\", "/")
    except ValueError:
        video_rel = mp4.as_uri()

    srt_path = _find_best_srt(src_dir)
    cues = parse_srt_cues(srt_path.read_text(encoding="utf-8-sig")) if srt_path else []

    checksum_lines: list[str] = []
    player_path = out_root / "REVIEW_PLAYER.html"
    player_path.write_text(
        _render_review_player_html(
            project_name=src_dir.name,
            title=title,
            reviewer=reviewer,
            video_rel=video_rel,
            video_sha256=video_sha,
            fps=meta["fps"],
            duration_sec=meta["duration_sec"],
            cues=cues,
        ),
        encoding="utf-8",
    )
    checksum_lines.append(f"{_sha256_file(player_path)}  {player_path.name}")

    guide_lines = [
        f"# 离线审片与批注回流指南：{title}",
        "",
        f"- **待审成片**：`{mp4.name}`（{meta['width']}x{meta['height']} @ {meta['fps']}fps，{meta['duration_sec']}s）",
        f"- **成片 SHA-256 指纹**：`{video_sha}`",
        f"- **同步字幕条数**：{len(cues)} 条",
        "",
        "## 审片与回流步骤",
        "",
        "1. 用任意浏览器离线打开 `REVIEW_PLAYER.html`，播放并在关键帧点击「在当前帧打点」录入修改意见。",
        "2. 点击右上角「导出审片批注 JSON」保存 `*_review_notes.json`。",
        "3. 在剪辑机执行以下命令，自动生成 Markdown 整改清单与 DaVinci Resolve / Premiere Pro CMX 3600 标记 EDL：",
        "",
        f'```powershell\npython -m muse.main review import "<path_to_review_notes.json>" --output-dir "{out_root}"\n```',
        "",
    ]
    guide_path = out_root / "REVIEW_GUIDE.md"
    guide_path.write_text("\n".join(guide_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(guide_path)}  {guide_path.name}")

    manifest: dict[str, Any] = {
        "schema": "muse_review_pack_v21",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src_dir),
        "output_dir": str(out_root),
        "title": title,
        "reviewer": reviewer,
        "video_file": mp4.name,
        "video_rel": video_rel,
        "video_sha256": video_sha,
        "fps": meta["fps"],
        "duration_sec": meta["duration_sec"],
        "srt_cues_count": len(cues),
        "artifacts": {
            "player_html": player_path.name,
            "guide_md": guide_path.name,
            "manifest_json": "review_pack_manifest.json",
            "sha256sums": "SHA256SUMS.txt",
        },
    }
    man_path = out_root / "review_pack_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def import_review_notes(
    notes_source: str | Path | dict[str, Any],
    *,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Convert exported review notes JSON into Markdown action list, CMX 3600 EDL markers & CSV."""
    if isinstance(notes_source, dict):
        data = dict(notes_source)
    else:
        np = Path(notes_source).resolve()
        if not np.is_file():
            raise FileNotFoundError(f"Review notes file not found: {np}")
        data = json.loads(np.read_text(encoding="utf-8-sig"))

    fps = float(data.get("fps") or 24.0)
    title = str(data.get("title") or data.get("project_name") or "MUSE_REVIEW").strip()
    raw_comments = [c for c in (data.get("comments") or []) if isinstance(c, dict)]
    comments = sorted(raw_comments, key=lambda c: float(c.get("time_sec") or 0.0))

    out_root = Path(output_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    blockers = 0
    suggestions = 0
    approved = 0
    edl_lines = [f"TITLE: {re.sub(r'[^A-Za-z0-9_ -]+', '_', title)[:48] or 'MUSE_REVIEW'}", "FCM: NON-DROP FRAME", ""]
    md_lines = [
        f"# 审片时间码整改清单：{title}",
        "",
        f"- **批注总数**：{len(comments)} 条｜**帧率基准**：{fps} fps",
        "",
        "| # | 时间码 | 秒数 | 严重度 | 类别 | 审片人 | 修改意见 |",
        "| ---: | --- | ---: | --- | --- | --- | --- |",
    ]
    csv_rows: list[list[Any]] = [["Index", "Timecode", "TimeSec", "Severity", "Category", "Reviewer", "Comment"]]

    for idx, c in enumerate(comments, start=1):
        t_sec = max(0.0, float(c.get("time_sec") or 0.0))
        tc_in = str(c.get("timecode") or seconds_to_smpte(t_sec, fps))
        tc_out = seconds_to_smpte(t_sec + (1.0 / max(1.0, fps)), fps)
        sev = str(c.get("severity") or "建议").strip()
        cat = str(c.get("category") or "画面").strip()
        rev = str(c.get("reviewer") or "Reviewer").strip()
        txt = str(c.get("comment") or "").strip()

        if sev.lower() in {"blocker", "high"} or sev == "必改":
            blockers += 1
        elif sev.lower() == "approved" or sev == "通过":
            approved += 1
        else:
            suggestions += 1

        color = _SEVERITY_EDL_COLOR.get(sev.lower(), _SEVERITY_EDL_COLOR.get(sev, "ResolveColorYellow"))
        edl_lines.append(f"{idx:03d}  001      V     C        {tc_in} {tc_out} {tc_in} {tc_out}")
        edl_lines.append(f" |C:{color} |M:[{sev}/{cat}] {txt} |D:1")
        edl_lines.append("")

        md_lines.append(f"| {idx} | `{tc_in}` | {t_sec:.2f} | **{sev}** | {cat} | {rev} | {txt} |")
        csv_rows.append([idx, tc_in, f"{t_sec:.2f}", sev, cat, rev, txt])

    md_lines.append("")
    md_path = out_root / "REVIEW_ACTION_LIST.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    edl_path = out_root / "review_markers.edl"
    edl_path.write_text("\n".join(edl_lines), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(edl_path)}  {edl_path.name}")

    csv_path = out_root / "review_markers.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh).writerows(csv_rows)
    checksum_lines.append(f"{_sha256_file(csv_path)}  {csv_path.name}")

    manifest: dict[str, Any] = {
        "schema": "muse_review_import_v21",
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "title": title,
        "fps": fps,
        "total_comments": len(comments),
        "blockers_count": blockers,
        "suggestions_count": suggestions,
        "approved_count": approved,
        "release_blocked": blockers > 0,
        "output_dir": str(out_root),
        "artifacts": {
            "action_list_md": md_path.name,
            "markers_edl": edl_path.name,
            "markers_csv": csv_path.name,
            "manifest_json": "review_import_manifest.json",
            "sha256sums": "SHA256SUMS.txt",
        },
    }
    man_path = out_root / "review_import_manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(man_path)}  {man_path.name}")

    # Preserve existing REVIEW_PLAYER.html / REVIEW_GUIDE.md hashes if importing into same review_pack dir
    for extra in ("REVIEW_PLAYER.html", "REVIEW_GUIDE.md", "review_pack_manifest.json"):
        ep = out_root / extra
        if ep.is_file():
            checksum_lines.append(f"{_sha256_file(ep)}  {ep.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse review",
        description="Offline Client Review Player & Timecode Annotation Importer (build / import).",
    )
    sub = parser.add_subparsers(dest="action")

    p_b = sub.add_parser("build", help="Generate offline REVIEW_PLAYER.html & REVIEW_GUIDE.md")
    p_b.add_argument("delivery_dir", help="Target delivery directory containing rendered MP4")
    p_b.add_argument("--video", default=None, help="Optional explicit MP4 path")
    p_b.add_argument("--reviewer", default="Client Reviewer", help="Default reviewer display name")
    p_b.add_argument("--output-dir", default=None, help="Output directory (default: <delivery_dir>/review_pack)")

    p_i = sub.add_parser("import", help="Import exported review_notes.json -> Action List + CMX 3600 EDL + CSV")
    p_i.add_argument("notes_json", help="Path to exported *_review_notes.json")
    p_i.add_argument("--output-dir", required=True, help="Output directory for REVIEW_ACTION_LIST.md & review_markers.edl")

    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.action == "import":
        res = import_review_notes(args.notes_json, output_dir=args.output_dir)
    elif args.action == "build":
        res = build_review_pack(
            args.delivery_dir,
            video_path=args.video,
            reviewer=args.reviewer,
            output_dir=args.output_dir,
        )
    else:
        parser.print_help()
        return 0
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
