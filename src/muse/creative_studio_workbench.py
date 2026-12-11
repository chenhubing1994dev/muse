"""Loopback-only local Muse Web Studio Workbench (stdlib ThreadingHTTPServer, zero external CDN/deps).

NEVER auto-started. Launch explicitly via `python -m muse.main studio` (strictly binds to 127.0.0.1/localhost).
All file reads and generation outputs are strictly jailed inside `<workspace_root>/artifacts`.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import urllib.parse
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_MAX_BODY_BYTES = 256 * 1024
_SLUG_CLEAN_RE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff_-]+")


def _safe_slug(text: str) -> str:
    cleaned = _SLUG_CLEAN_RE.sub("_", str(text or "run").strip()).strip("_")
    return (cleaned[:24] or "run").lower()


def _files_url(rel_dir: str, filename: str) -> str:
    encoded = urllib.parse.quote(f"{rel_dir}/{filename}", safe="/")
    return f"/files/{encoded}"


def _resolve_jailed_path(artifacts_root: Path, rel_path: str) -> Path:
    """Resolve a relative path strictly inside artifacts_root; raises ValueError on any traversal."""
    raw = urllib.parse.unquote(str(rel_path or "")).lstrip("/\\")
    if not raw or ".." in Path(raw).parts:
        raise ValueError("Invalid relative path")
    root_resolved = artifacts_root.resolve()
    candidate = (root_resolved / raw).resolve()
    if not candidate.is_relative_to(root_resolved):
        raise ValueError("Path escapes artifacts root")
    return candidate


def list_studio_runs(artifacts_root: Path, *, limit: int = 30) -> list[dict[str, Any]]:
    """Discover existing single deliveries and batch runs inside artifacts_root, newest first."""
    root = artifacts_root.resolve()
    if not root.is_dir():
        return []
    seen_dirs: set[Path] = set()
    runs: list[dict[str, Any]] = []

    # 0. Multi-episode campaign directories first
    for cm in root.rglob("campaign_plan.json"):
        d = cm.parent.resolve()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            data = json.loads(cm.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        ep_count = int(data.get("episodes_count") or len(data.get("episodes") or []))
        runs.append({
            "kind": "campaign",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": f"系列企划：{data.get('series_theme') or d.name} ({ep_count} 集 · 每{data.get('cadence_days', 2)}天)",
            "updated_ts": cm.stat().st_mtime,
            "quality_passed": True,
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "calendar_url": _files_url(rel_dir, "CAMPAIGN_CALENDAR.md") if (d / "CAMPAIGN_CALENDAR.md").is_file() else None,
            "cover_url": None,
        })

    # 1. Batch directories next
    for bm in root.rglob("batch_manifest.json"):
        d = bm.parent.resolve()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            data = json.loads(bm.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        runs.append({
            "kind": "batch",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": f"批量任务 ({data.get('total_items', 0)} 条)",
            "updated_ts": bm.stat().st_mtime,
            "quality_passed": data.get("all_quality_passed"),
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "cover_url": None,
        })

    # 2. Single deliveries (skip direct children of already-listed batch directories)
    for cp in root.rglob("creative_pack.json"):
        d = cp.parent.resolve()
        if d in seen_dirs or d.parent in seen_dirs:
            continue
        seen_dirs.add(d)
        try:
            pack = json.loads(cp.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        rel_dir = d.relative_to(root).as_posix()
        audit = pack.get("quality_audit") or {}
        c16 = d / "cover_16x9.jpg"
        runs.append({
            "kind": "single",
            "rel_dir": rel_dir,
            "name": d.name,
            "title": str(pack.get("topic") or d.name),
            "brand_tag": pack.get("brand_tag"),
            "updated_ts": cp.stat().st_mtime,
            "quality_score": audit.get("score"),
            "quality_passed": audit.get("passed"),
            "has_preview": (d / "studio_preview.html").is_file(),
            "preview_url": _files_url(rel_dir, "studio_preview.html") if (d / "studio_preview.html").is_file() else None,
            "cover_url": _files_url(rel_dir, "cover_16x9.jpg") if c16.is_file() else None,
            "has_video": (d / "delivery_manifest.json").is_file(),
        })

    runs.sort(key=lambda r: float(r.get("updated_ts") or 0.0), reverse=True)
    return runs[: max(1, int(limit))]


_WORKBENCH_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse Local Studio Workbench</title>
<style>
:root { --bg:#0c0f15; --card:#141924; --line:#252d3f; --text:#f3efe6; --muted:#97a3b7; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; }
* { box-sizing:border-box; }
body { margin:0; padding:24px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }
.wrap { max-width:1280px; margin:0 auto; }
header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:20px; }
header h1 { margin:0; font-size:22px; color:var(--gold); }
.pill { display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; margin-right:6px; border:1px solid var(--line); background:#10141e; }
.pill.ok { color:var(--ok); border-color:rgba(52,211,153,.4); }
.pill.off { color:var(--warn); border-color:rgba(245,158,11,.4); }
.grid { display:grid; grid-template-columns:1.05fr 1fr; gap:20px; }
@media (max-width:960px) { .grid { grid-template-columns:1fr; } }
.card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; }
.card h2 { margin:0 0 14px; font-size:16px; color:var(--gold); }
label { display:block; font-size:12px; color:var(--muted); margin:10px 0 4px; }
input, select, textarea { width:100%; background:#0d111a; color:var(--text); border:1px solid var(--line); border-radius:8px; padding:9px 11px; font-size:13px; }
.row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
.checks { display:flex; gap:16px; flex-wrap:wrap; margin:12px 0; font-size:13px; }
.checks label { display:flex; align-items:center; gap:6px; margin:0; color:var(--text); cursor:pointer; }
.checks input { width:auto; }
button { background:var(--gold); color:#11141c; border:0; border-radius:8px; padding:9px 14px; font-weight:700; cursor:pointer; font-size:13px; }
button.sec { background:#1d2434; color:var(--text); border:1px solid var(--line); }
button:disabled { opacity:.55; cursor:wait; }
.run-item { background:#0f131c; border:1px solid var(--line); border-radius:10px; padding:12px; margin-bottom:10px; }
.run-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.run-actions { display:flex; gap:8px; flex-wrap:wrap; margin-top:8px; }
.run-actions a, .run-actions button { font-size:12px; padding:5px 10px; text-decoration:none; border-radius:6px; }
.run-actions a { background:var(--gold); color:#11141c; font-weight:700; }
.thumb { width:100%; max-height:140px; object-fit:cover; border-radius:8px; margin-top:8px; border:1px solid var(--line); }
pre { background:#0b0e14; border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12px; overflow:auto; max-height:240px; color:#cbd5e1; }
</style>
</head>
<body>
<div class="wrap">
<header>
  <div>
    <h1>Muse Local Studio Workbench</h1>
    <div id="statusBar" style="margin-top:6px;">加载本机环境状态中...</div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;">
    <button class="sec" onclick="loadDoctor()">刷新体检</button>
    <button class="sec" onclick="loadRuns()">刷新任务列表</button>
    <button class="sec" onclick="loadFeedback()">刷新复盘洞察</button>
    <button class="sec" onclick="loadStorageAudit()">存储空间体检</button>
    <button class="sec" onclick="openCalendar()">生成发布排期日历</button>
    <button class="sec" onclick="openChecklist()">全库发布勾选清单</button>
    <button onclick="openDigest()">生成运营周报仪表盘</button>
  </div>
</header>
<div class="grid">
  <section class="card">
    <h2>一键自主创作与交付生成</h2>
    <label>核心主题（粤语 / 普通话均可）</label>
    <input id="topic" placeholder="例如：本地工作流點樣幫創作者雙倍提速" value="本地工作流點樣幫創作者雙倍提速">
    <label>核心要点（每行一条，可选）</label>
    <textarea id="points" rows="3" placeholder="Qwen4 自動寫稿&#10;橫豎雙畫幅成片&#10;離線響度同字幕覆核"></textarea>
    <div class="row2">
      <div><label>模式</label><select id="mode"><option value="single">单条精创（脚本+4平台+封面+看板）</option><option value="batch">多切角批量工厂（1-4视角）</option><option value="campaign">系列周更策划并生成（1-5集）</option></select></div>
      <div><label>创作者人设预设</label><select id="persona"><option value="">默认 Muse Studio</option></select></div>
    </div>
    <div class="row2">
      <div><label>语言</label><select id="lang"><option value="zh-HK">粤语 (zh-HK)</option><option value="zh-CN">普通话 (zh-CN)</option></select></div>
      <div><label>风格 / 视角数</label><select id="style"><option value="editorial">editorial（杂志拆解）</option><option value="contrarian">contrarian（反常识避坑）</option><option value="tutorial">tutorial（步骤实操）</option><option value="story">story（城市叙事）</option></select></div>
    </div>
    <div class="row2">
      <div><label>封面视觉主题</label><select id="theme"><option value="obsidian_gold">暗金杂志 Obsidian Gold</option><option value="cinema_crimson">港风影院 Cinema Crimson</option><option value="emerald_tech">极客翡翠 Emerald Tech</option><option value="ivory_minimal">冷白专栏 Ivory Minimal</option></select></div>
      <div><label>批量切角数（仅批量模式）</label><input id="angles" type="number" min="1" max="4" value="3"></div>
    </div>
    <div class="checks">
      <label><input id="covers" type="checkbox" checked> 生成双画幅封面</label>
      <label><input id="coverAb" type="checkbox" checked> 生成 A/B 对比卡</label>
      <label><input id="useFeedback" type="checkbox"> 自动套用复盘胜出风格</label>
    </div>
    <button id="genBtn" onclick="runGenerate()">立即生成交付包</button>
    <div id="genResult" style="margin-top:12px;"></div>
    <h2 style="margin-top:20px;">选题机会雷达 & 标题结构诊断</h2>
    <label>赛道/细分方向</label>
    <input id="radarNiche" placeholder="例如：本地AI剪片工作流" value="本地AI剪片工作流">
    <label>竞品/备选参考标题（每行一条，自动拆解钩子分与风险词）</label>
    <textarea id="radarRefs" rows="2" placeholder="90%新手剪片都踩過嘅3個坑&#10;3步搞掂本地雙畫幅成片"></textarea>
    <button class="sec" style="margin-top:8px;" onclick="runRadar()">生成选题雷达并诊断标题</button>
    <div id="radarBox" style="margin-top:10px;font-size:12px;"></div>
  </section>
  <section class="card">
    <h2>历史交付包与一键操作（artifacts/）</h2>
    <div id="runsList">加载中...</div>
    <h2 style="margin-top:18px;">分镜与口播直编器（点击任务“编辑分镜/文案”载入）</h2>
    <div id="editorBox" style="font-size:12px;color:#97a3b7;">未载入交付包。可从上方任务列表点击“编辑分镜/文案”直接修改口播稿、分镜提示词并查看实景镜头替换进度。</div>
    <h2 style="margin-top:18px;">后台视频渲染任务队列</h2>
    <div id="jobsBox" style="font-size:12px;color:#97a3b7;">暂无后台渲染任务。</div>
    <h2 style="margin-top:18px;">发布复盘与 A/B 学习洞察</h2>
    <div id="feedbackBox" style="font-size:12px;color:#cbd5e1;">加载复盘数据中...</div>
    <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--line);">
      <div class="row2">
        <input id="fbTopic" placeholder="复盘主题（必填）">
        <select id="fbPlat"><option value="douyin">抖音</option><option value="xiaohongshu">小红书</option><option value="bilibili">B站</option><option value="youtube_shorts">YouTube Shorts</option></select>
      </div>
      <div class="row2" style="margin-top:6px;">
        <input id="fbViews" type="number" min="0" value="5000" placeholder="播放量">
        <input id="fbLikes" type="number" min="0" value="320" placeholder="点赞数">
      </div>
      <div class="row2" style="margin-top:6px;">
        <select id="fbStyle"><option value="editorial">editorial</option><option value="contrarian">contrarian</option><option value="tutorial">tutorial</option><option value="story">story</option></select>
        <select id="fbCover"><option value="A">封面 A 版</option><option value="B">封面 B 版</option></select>
      </div>
      <button class="sec" style="margin-top:8px;" onclick="submitFeedback()">录入发布数据并刷新洞察</button>
    </div>
  </section>
</div>
</div>
<script>
async function loadDoctor() {
  const r = await fetch('/api/doctor');
  const d = await r.json();
  const c = d.checks || {};
  const llm = d.active_llm ? (d.active_llm.service + ': ' + d.active_llm.model_id) : 'LLM离线(离线引擎就绪)';
  document.getElementById('statusBar').innerHTML =
    `<span class="pill ${c.ffmpeg_ready?'ok':'off'}">FFmpeg: ${c.ffmpeg_ready?'READY':'MISSING'}</span>` +
    `<span class="pill ${c.cantonese_tts_ready?'ok':'off'}">粤语TTS/ASR: ${c.cantonese_tts_ready&&c.cantonese_asr_ready?'READY':'CHECK'}</span>` +
    `<span class="pill ${c.live_llm_online?'ok':'off'}">${llm}</span>` +
    `<span class="pill ${c.comfyui_online?'ok':'off'}">ComfyUI: ${c.comfyui_online?'ONLINE':'OFFLINE'}</span>` +
    `<span class="pill ok">剩余磁盘 ${d.workspace.free_gb} GB</span>`;
}
async function loadPersonas() {
  const r = await fetch('/api/personas');
  const list = await r.json();
  const sel = document.getElementById('persona');
  list.forEach(p => {
    const opt = document.createElement('option');
    opt.value = p.preset_id;
    opt.textContent = p.display_name + ' (' + p.language + ')';
    sel.appendChild(opt);
  });
}
async function loadRuns() {
  const r = await fetch('/api/runs');
  const list = await r.json();
  const el = document.getElementById('runsList');
  if (!list.length) { el.innerHTML = '<div style="color:#97a3b7;">暂无交付目录，点击左侧立即生成第一条。</div>'; return; }
  el.innerHTML = list.map(item => `
    <div class="run-item">
      <div class="run-head">
        <strong>${item.title}</strong>
        <span class="pill ${item.quality_passed===false?'off':'ok'}">${item.kind}${item.quality_score!=null?' · '+item.quality_score+'/100':''}</span>
      </div>
      <div style="font-size:12px;color:#97a3b7;margin-top:3px;">${item.rel_dir}</div>
      ${item.cover_url ? `<img class="thumb" src="${item.cover_url}" alt="cover">` : ''}
      <div class="run-actions">
        ${item.preview_url ? `<a href="${item.preview_url}" target="_blank">打开离线看板</a>` : ''}
        ${item.calendar_url ? `<a href="${item.calendar_url}" target="_blank">查看系列排期</a>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="openEditor('${item.rel_dir}')">编辑分镜/文案</button>` : ''}
        <button class="sec" onclick="callOp('/api/publish', '${item.rel_dir}')">刷新看板/FCPXML</button>
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/render-video', '${item.rel_dir}')">动效直出双画幅视频</button>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/backfill', '${item.rel_dir}')">检测实景镜头回填</button>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/localize', '${item.rel_dir}')">多语言衍生(普/英)</button>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/carousel', '${item.rel_dir}')">小红书图文滑卡</button>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/article', '${item.rel_dir}')">公众号/知乎长文</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/slice', '${item.rel_dir}')">高光切竖屏切片</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/audio-master', '${item.rel_dir}')">音频母带+播客</button>` : ''}
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/checklist', '${item.rel_dir}')">发布勾选清单</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/brand-video', '${item.rel_dir}')">频道品牌包装</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/bgm-mix', '${item.rel_dir}')">智能闪避配乐</button>` : ''}
        ${item.has_video ? `<button onclick="callOp('/api/omni', '${item.rel_dir}')">一键全渠道大满贯</button>` : ''}
        ${item.kind==='campaign' ? `<button class="sec" onclick="callOp('/api/render-campaign', '${item.rel_dir}')">一键批量出片+合集</button>` : ''}
        <button class="sec" onclick="callOp('/api/wan-queue', '${item.rel_dir}')">导出Wan2.1队列</button>
        <button class="sec" onclick="callOp('/api/verify', '${item.rel_dir}')">SHA256合规校验</button>
        <button class="sec" onclick="callOp('/api/zip', '${item.rel_dir}')">打包ZIP</button>
      </div>
    </div>
  `).join('');
}
async function runGenerate() {
  const btn = document.getElementById('genBtn');
  btn.disabled = true; btn.textContent = '生成中...';
  try {
    const payload = {
      topic: document.getElementById('topic').value.trim(),
      key_points: document.getElementById('points').value.split(/\\r?\\n/).map(s=>s.trim()).filter(Boolean),
      mode: document.getElementById('mode').value,
      persona: document.getElementById('persona').value || null,
      language: document.getElementById('lang').value,
      style: document.getElementById('style').value,
      cover_theme: document.getElementById('theme').value,
      angles: parseInt(document.getElementById('angles').value || '3', 10),
      generate_covers: document.getElementById('covers').checked,
      cover_ab: document.getElementById('coverAb').checked,
      use_feedback: document.getElementById('useFeedback').checked,
    };
    const r = await fetch('/api/generate', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
    const data = await r.json();
    const link = data.preview_url ? `<p><a href="${data.preview_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开生成的 studio_preview.html</a></p>` : '';
    document.getElementById('genResult').innerHTML = link + '<pre>' + JSON.stringify(data, null, 2) + '</pre>';
    await loadRuns();
  } finally {
    btn.disabled = false; btn.textContent = '立即生成交付包';
  }
}
function esc(s) {
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
let activeEditRelDir = null;
async function openEditor(relDir) {
  activeEditRelDir = relDir;
  const r = await fetch('/api/inspect?rel_dir=' + encodeURIComponent(relDir));
  const data = await r.json();
  if (!data.creative_pack) {
    document.getElementById('editorBox').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
    return;
  }
  const p = data.creative_pack;
  const bf = data.shot_backfill || {};
  const sb = p.visual_storyboard || [];
  const rows = sb.map((s, i) => `
    <div style="border:1px solid var(--line);border-radius:8px;padding:8px;margin-top:8px;background:#0d111a;">
      <div class="row2">
        <input class="sb-beat" data-idx="${i}" value="${esc(s.beat || '')}" placeholder="镜头节拍">
        <input class="sb-dur" data-idx="${i}" type="number" step="0.5" min="2" max="30" value="${esc(s.duration_sec || 6)}" placeholder="时长(秒)">
      </div>
      <input class="sb-text" data-idx="${i}" style="margin-top:6px;" value="${esc(s.on_screen_text || s.visual_cue || '')}" placeholder="屏幕金句/字幕">
      <textarea class="sb-prompt" data-idx="${i}" rows="2" style="margin-top:6px;" placeholder="Wan 2.1 画面描述">${esc(s.wan21_prompt || s.visual_prompt || s.visual_cue || '')}</textarea>
    </div>
  `).join('');
  document.getElementById('editorBox').innerHTML = `
    <div style="margin-bottom:8px;">
      <span class="pill ok">目录：${esc(relDir)}</span>
      <span class="pill ${bf.real_slots>0?'ok':'off'}">实景镜头：${bf.real_slots||0}/${bf.total_slots||0} (${bf.real_coverage_pct||0}%)</span>
    </div>
    <label>标题卡</label><input id="edTitle" value="${esc(p.title_card || '')}">
    <label>尾屏收束</label><input id="edOutro" value="${esc(p.outro_card || '')}">
    <label>口播脚本</label><textarea id="edScript" rows="4">${esc(p.narration_script || '')}</textarea>
    <label>逐镜分镜（${sb.length} 镜）</label>${rows}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
      <button onclick="savePackEdits(false)">保存并同步队列/看板</button>
      <button class="sec" onclick="savePackEdits(true)">保存并重绘双画幅封面</button>
      <button class="sec" onclick="runBackfillRecompose()">用实景镜头重绘成片</button>
    </div>
  `;
}
async function savePackEdits(refreshCovers) {
  if (!activeEditRelDir) return;
  const beats = Array.from(document.querySelectorAll('.sb-beat'));
  const storyboard = beats.map((el, i) => ({
    beat: el.value.trim(),
    duration_sec: parseFloat(document.querySelectorAll('.sb-dur')[i]?.value || '6'),
    on_screen_text: (document.querySelectorAll('.sb-text')[i]?.value || '').trim(),
    wan21_prompt: (document.querySelectorAll('.sb-prompt')[i]?.value || '').trim(),
    visual_prompt: (document.querySelectorAll('.sb-prompt')[i]?.value || '').trim(),
  }));
  const payload = {
    rel_dir: activeEditRelDir,
    refresh_covers: !!refreshCovers,
    patch: {
      title_card: document.getElementById('edTitle').value.trim(),
      outro_card: document.getElementById('edOutro').value.trim(),
      narration_script: document.getElementById('edScript').value.trim(),
      visual_storyboard: storyboard,
    },
  };
  const r = await fetch('/api/save-pack', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
  await loadRuns();
}
async function runBackfillRecompose() {
  if (!activeEditRelDir) return;
  const r = await fetch('/api/backfill', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({rel_dir: activeEditRelDir, recompose: true}) });
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
  await loadJobs();
}
async function loadJobs() {
  const r = await fetch('/api/jobs');
  const jobs = await r.json();
  const box = document.getElementById('jobsBox');
  if (!jobs.length) { box.innerHTML = '暂无后台渲染任务。'; return; }
  box.innerHTML = jobs.slice(-6).reverse().map(j =>
    `<div style="margin-bottom:4px;"><span class="pill ${j.status==='completed'?'ok':'off'}">${esc(j.status)}</span> <code>${esc(j.job_id)}</code> · ${esc(j.kind||'render')} · ${esc(j.rel_dir)} ${j.error?'('+esc(j.error)+')':''}</div>`
  ).join('');
}
async function submitFeedback() {
  const payload = {
    topic: document.getElementById('fbTopic').value.trim(),
    platform: document.getElementById('fbPlat').value,
    views: parseInt(document.getElementById('fbViews').value || '0', 10),
    likes: parseInt(document.getElementById('fbLikes').value || '0', 10),
    style: document.getElementById('fbStyle').value,
    cover_variant: document.getElementById('fbCover').value,
  };
  const r = await fetch('/api/feedback', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
  await loadFeedback();
}
async function callOp(endpoint, relDir) {
  const r = await fetch(endpoint, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({rel_dir: relDir}) });
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
  await loadRuns();
  await loadJobs();
}
function applyRadarTopic(topicText, styleName) {
  document.getElementById('topic').value = topicText;
  if (styleName) document.getElementById('style').value = styleName;
  window.scrollTo({top: 0, behavior: 'smooth'});
}
async function runRadar() {
  const payload = {
    niche: document.getElementById('radarNiche').value.trim(),
    reference_titles: document.getElementById('radarRefs').value.split(/\\r?\\n/).map(s=>s.trim()).filter(Boolean),
    language: document.getElementById('lang').value,
    persona: document.getElementById('persona').value || null,
    use_feedback: document.getElementById('useFeedback').checked,
  };
  const r = await fetch('/api/radar', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
  const data = await r.json();
  const rows = (data.proposals || []).map(p => `
    <div style="border:1px solid var(--line);border-radius:8px;padding:8px;margin-top:6px;background:#0d111a;display:flex;justify-content:space-between;align-items:center;gap:8px;">
      <div>
        <span class="pill ok">${p.opportunity_score}分</span> <strong>${esc(p.recommended_title)}</strong>
        <div style="color:var(--muted);margin-top:2px;">${esc(p.angle_type)} · <code>${esc(p.style)}</code> · ${esc(p.hook_formula)}</div>
      </div>
      <button class="sec" onclick="applyRadarTopic('${esc(p.recommended_title).replace(/'/g, '&#39;')}', '${esc(p.style)}')">一键选用</button>
    </div>
  `).join('');
  const diag = (data.title_diagnostics || []).map(d =>
    `<li><b>${esc(d.title)}</b> — 钩子分 <code>${d.hook_score}</code> · ${d.compliant?'合规':'<span style="color:#f59e0b">含风险词</span>'} · ${esc(d.formula)}</li>`
  ).join('');
  document.getElementById('radarBox').innerHTML = (diag ? '<ul style="margin:0 0 8px;padding-left:18px;">' + diag + '</ul>' : '') + rows;
}
async function openDigest() {
  const r = await fetch('/api/digest', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.digest_url ? `<p><a href="${data.digest_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开离线运营周报 STUDIO_WEEKLY_DIGEST.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data.kpis || data, null, 2)) + '</pre>';
}
async function openCalendar() {
  const r = await fetch('/api/calendar', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.calendar_url ? `<p><a href="${data.calendar_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开发布排期日历 STUDIO_RELEASE_CALENDAR.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openChecklist() {
  const r = await fetch('/api/checklist', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.checklist_url ? `<p><a href="${data.checklist_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开多平台发布勾选清单 PUBLISH_CHECKLIST.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function loadStorageAudit() {
  const r = await fetch('/api/storage');
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function loadFeedback() {
  const r = await fetch('/api/feedback');
  const data = await r.json();
  const hints = (data.playbook_hints || []).map(h => '<li>' + esc(h) + '</li>').join('');
  document.getElementById('feedbackBox').innerHTML =
    `<div>已记录发布复盘：<b>${data.total_records || 0}</b> 条 · 推荐风格：<code>${esc(data.recommended_style)}</code> · 推荐封面：<code>${esc(data.recommended_cover_variant)}</code></div><ul style="margin:6px 0 0;padding-left:18px;">${hints}</ul>`;
}
loadDoctor(); loadPersonas(); loadRuns(); loadFeedback(); loadJobs();
</script>
</body>
</html>
"""


def create_workbench_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_root: str | Path = ".",
) -> ThreadingHTTPServer:
    """Create (without blocking) a loopback-only Muse Studio Workbench HTTP server."""
    clean_host = str(host or "127.0.0.1").strip().lower()
    if clean_host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Muse Studio Workbench must bind strictly to loopback 127.0.0.1 or localhost")

    ws_root = Path(workspace_root).resolve()
    artifacts_root = ws_root / "artifacts"
    artifacts_root.mkdir(parents=True, exist_ok=True)
    ledger_path = artifacts_root / "studio_memory" / "performance_ledger.json"
    render_jobs: dict[str, dict[str, Any]] = {}
    jobs_lock = threading.Lock()

    class _StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length < 0 or length > _MAX_BODY_BYTES:
                raise ValueError("Request body exceeds 256 KiB safety cap")
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            if path in {"/", "/index.html"}:
                body = _WORKBENCH_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/doctor":
                from muse.creative_publish_studio import run_studio_doctor

                self._send_json(run_studio_doctor(workspace_root=ws_root))
                return
            if path == "/api/personas":
                from muse.creative_cover_studio import list_persona_presets

                self._send_json(list_persona_presets())
                return
            if path == "/api/runs":
                self._send_json(list_studio_runs(artifacts_root))
                return
            if path == "/api/feedback":
                from muse.creative_performance_loop import load_performance_ledger, summarize_creative_insights

                self._send_json(summarize_creative_insights(load_performance_ledger(ledger_path)))
                return
            if path == "/api/jobs":
                with jobs_lock:
                    self._send_json(list(render_jobs.values()))
                return
            if path == "/api/digest":
                from muse.creative_ops_digest import build_studio_ops_digest

                self._send_json(build_studio_ops_digest(artifacts_root, ledger_path=ledger_path))
                return
            if path == "/api/storage":
                from muse.creative_storage_gc import audit_studio_storage
                self._send_json(audit_studio_storage(artifacts_root, apply_temp_cleanup=False))
                return
            if path == "/api/calendar":
                from muse.creative_release_calendar import build_studio_release_calendar
                self._send_json(build_studio_release_calendar(artifacts_root))
                return
            if path == "/api/bgm":
                from muse.creative_bgm_library import scan_bgm_library
                self._send_json(scan_bgm_library(artifacts_root / "bgm_library", init_starters=True))
                return
            if path == "/api/inspect":
                qs = urllib.parse.parse_qs(parsed.query)
                rel = (qs.get("rel_dir") or [""])[0]
                try:
                    target = _resolve_jailed_path(artifacts_root, rel)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_studio_editor import inspect_delivery_pack

                self._send_json(inspect_delivery_pack(target))
                return
            if path.startswith("/files/"):
                rel = path[len("/files/") :]
                try:
                    target = _resolve_jailed_path(artifacts_root, rel)
                except ValueError:
                    self._send_json({"error": "forbidden_path"}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_file():
                    self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                data = target.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/generate":
                topic = str(body.get("topic") or "").strip()
                if not topic:
                    self._send_json({"error": "topic is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                run_dir = artifacts_root / "studio_runs" / f"{stamp}_{_safe_slug(topic)}"
                persona = None
                if body.get("persona"):
                    from muse.creative_cover_studio import resolve_persona_profile

                    persona = resolve_persona_profile(str(body["persona"]))
                mode = str(body.get("mode") or "single").strip().lower()
                llm_ep = str(body.get("llm_endpoint") or "auto").strip()
                kps = [str(x).strip() for x in (body.get("key_points") or []) if str(x).strip()]
                lang = str(body.get("language") or (persona or {}).get("language") or "zh-HK")
                eff_style = str(body.get("style") or "editorial")
                theme = str(body.get("cover_theme") or (persona or {}).get("theme") or "obsidian_gold")
                if body.get("use_feedback"):
                    from muse.creative_performance_loop import resolve_feedback_defaults

                    fb = resolve_feedback_defaults(ledger_path)
                    if fb["has_history"]:
                        eff_style = fb["recommended_style"]
                        if not body.get("cover_theme"):
                            theme = fb["recommended_theme"]

                if mode == "campaign":
                    from muse.creative_campaign_planner import plan_content_campaign

                    res = plan_content_campaign(
                        topic,
                        output_dir=run_dir,
                        episodes=int(body.get("angles") or 3),
                        language=lang,
                        persona=persona,
                        preferred_style=eff_style if body.get("use_feedback") else None,
                        key_points=kps,
                        execute=True,
                        generate_covers=bool(body.get("generate_covers", True)),
                        cover_ab=bool(body.get("cover_ab", False)),
                        cover_theme=theme,
                        llm_endpoint=llm_ep,
                    )
                elif mode == "batch":
                    from muse.creative_batch_factory import expand_topic_angles, run_batch_creative_factory

                    items = expand_topic_angles(topic, count=int(body.get("angles") or 3), language=lang, key_points=kps)
                    res = run_batch_creative_factory(
                        items,
                        run_dir,
                        llm_endpoint=llm_ep,
                        generate_covers=bool(body.get("generate_covers", True)),
                        cover_theme=theme,
                        generate_cover_ab=bool(body.get("cover_ab", False)),
                        persona=persona,
                    )
                else:
                    from muse.cantonese_copy_director import compose_autonomous_creative_pack, write_creative_pack_artifacts
                    from muse.creative_cover_studio import (
                        apply_persona_post_audit,
                        generate_dual_aspect_covers,
                        write_delivery_handoff_readme,
                    )
                    from muse.creative_publish_studio import build_publish_kit

                    pack = compose_autonomous_creative_pack(
                        topic,
                        audience=str((persona or {}).get("audience") or "創作者同埋自媒體人"),
                        style=eff_style,
                        language=lang,
                        key_points=kps,
                        brand_tag=str((persona or {}).get("brand_tag") or "MUSE STUDIO"),
                        llm_endpoint=llm_ep,
                    )
                    pack = apply_persona_post_audit(pack, persona)
                    arts = write_creative_pack_artifacts(pack, run_dir)
                    covers = None
                    if body.get("generate_covers", True) or body.get("cover_ab", False):
                        covers = generate_dual_aspect_covers(
                            title=str(pack.get("title_card") or topic),
                            output_dir=run_dir,
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                            subtitle=str(pack.get("outro_card") or ""),
                            badge=(persona or {}).get("badge") or "實戰拆解",
                            accent_hex=(persona or {}).get("accent_hex"),
                            theme=theme,
                            generate_ab_sheet=bool(body.get("cover_ab", False)),
                        )
                        write_delivery_handoff_readme(output_dir=run_dir, creative_pack=pack, covers=covers)
                    pub = build_publish_kit(run_dir)
                    res = {"creative_pack": pack, "artifacts": arts, "covers": covers, "publish_kit": pub}

                rel_dir = run_dir.relative_to(artifacts_root).as_posix()
                self._send_json({
                    "status": "ok",
                    "rel_dir": rel_dir,
                    "preview_url": _files_url(rel_dir, "studio_preview.html"),
                    "result": res,
                })
                return

            if path == "/api/feedback":
                from muse.creative_performance_loop import record_publish_metrics

                topic = str(body.get("topic") or "").strip()
                platform = str(body.get("platform") or "").strip()
                if not topic or not platform:
                    self._send_json({"error": "topic and platform are required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                res = record_publish_metrics(
                    topic=topic,
                    platform=platform,
                    views=int(body.get("views") or 0),
                    likes=int(body.get("likes") or 0),
                    saves=int(body.get("saves") or 0),
                    comments=int(body.get("comments") or 0),
                    avg_watch_pct=float(body.get("avg_watch_pct") or 0.0),
                    style=str(body.get("style") or "editorial"),
                    language=str(body.get("language") or "zh-HK"),
                    cover_variant=str(body.get("cover_variant") or "A"),
                    persona=body.get("persona"),
                    title_used=body.get("title_used"),
                    rel_dir=body.get("rel_dir"),
                    ledger_path=ledger_path,
                )
                self._send_json(res)
                return

            if path == "/api/render-video":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                pack_path = target / "creative_pack.json"
                if not pack_path.is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.cantonese_studio_bundle import compose_cantonese_dual_aspect_bundle
                        from muse.creative_motion_shots import synthesize_kinetic_motion_shots

                        pack = json.loads(pack_path.read_text(encoding="utf-8-sig"))
                        k_res = synthesize_kinetic_motion_shots(
                            topic=str(pack.get("topic") or target.name),
                            output_dir=target / "kinetic_shots",
                            key_points=pack.get("key_points") or (),
                            visual_storyboard=pack.get("visual_storyboard") or (),
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                        )
                        bundle = compose_cantonese_dual_aspect_bundle(
                            narration_text=str(pack.get("narration_script") or ""),
                            shot_paths=[Path(p) for p in k_res["shot_paths"]],
                            output_dir=target,
                            title_card=pack.get("title_card"),
                            brand_tag=str(pack.get("brand_tag") or "MUSE STUDIO"),
                            outro_card=pack.get("outro_card"),
                            creative_pack=pack,
                            generate_covers=True,
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["all_qa_passed"] = bundle.get("all_qa_passed")
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path == "/api/save-pack":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not (target / "creative_pack.json").is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                patch = body.get("patch")
                if not isinstance(patch, dict):
                    self._send_json({"error": "patch must be a JSON object"}, status=HTTPStatus.BAD_REQUEST)
                    return
                from muse.creative_studio_editor import update_delivery_pack

                res = update_delivery_pack(
                    target,
                    patch,
                    refresh_covers=bool(body.get("refresh_covers", False)),
                    cover_theme=body.get("cover_theme"),
                    cover_ab=bool(body.get("cover_ab", False)),
                )
                self._send_json(res)
                return

            if path == "/api/backfill":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                    real_dir = (
                        _resolve_jailed_path(artifacts_root, str(body["real_shots_dir"]))
                        if body.get("real_shots_dir")
                        else None
                    )
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if not body.get("recompose"):
                    from muse.creative_shot_backfill import execute_shot_backfill

                    self._send_json(execute_shot_backfill(target, real_shots_dir=real_dir, recompose=False))
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "kind": "backfill_recompose",
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _backfill_worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.creative_shot_backfill import execute_shot_backfill

                        res = execute_shot_backfill(
                            target,
                            real_shots_dir=real_dir,
                            recompose=True,
                            reuse_existing_wav=bool(body.get("reuse_existing_wav", True)),
                            cover_theme=body.get("cover_theme"),
                            cover_ab=bool(body.get("cover_ab", False)),
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["real_coverage_pct"] = res["plan"]["real_coverage_pct"]
                            render_jobs[job_id]["wav_reused"] = res["wav_reused"]
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_backfill_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path == "/api/localize":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not (target / "creative_pack.json").is_file():
                    self._send_json({"error": "creative_pack.json not found in rel_dir"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_localization import localize_delivery_directory

                raw_locales = body.get("locales") or ["zh-CN", "en-US"]
                if isinstance(raw_locales, str):
                    locales = [x.strip() for x in raw_locales.split(",") if x.strip()]
                else:
                    locales = [str(x).strip() for x in raw_locales if str(x).strip()]
                res = localize_delivery_directory(
                    target,
                    locales=locales,
                    generate_covers=bool(body.get("generate_covers", False)),
                    cover_theme=str(body.get("cover_theme") or "obsidian_gold"),
                    burn_video=bool(body.get("burn_video", False)),
                    subtitle_layout=str(body.get("subtitle_layout") or "bilingual"),
                )
                self._send_json(res)
                return

            if path == "/api/radar":
                from muse.creative_topic_radar import generate_topic_radar

                niche = str(body.get("niche") or "").strip()
                if not niche:
                    self._send_json({"error": "niche is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                persona = None
                if body.get("persona"):
                    from muse.creative_cover_studio import resolve_persona_profile

                    persona = resolve_persona_profile(str(body["persona"]))
                fb_defaults = None
                if body.get("use_feedback"):
                    from muse.creative_performance_loop import resolve_feedback_defaults

                    fb_defaults = resolve_feedback_defaults(ledger_path)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                radar_dir = artifacts_root / "studio_runs" / f"{stamp}_radar_{_safe_slug(niche)}"
                res = generate_topic_radar(
                    niche,
                    output_dir=radar_dir,
                    reference_titles=body.get("reference_titles") or (),
                    count=int(body.get("count") or 6),
                    language=str(body.get("language") or "zh-HK"),
                    persona=persona,
                    feedback_defaults=fb_defaults,
                )
                self._send_json(res)
                return

            if path == "/api/digest":
                from muse.creative_ops_digest import build_studio_ops_digest

                out_dir = artifacts_root / "studio_digest"
                res = build_studio_ops_digest(artifacts_root, ledger_path=ledger_path, output_dir=out_dir)
                res["digest_url"] = _files_url("studio_digest", "STUDIO_WEEKLY_DIGEST.html")
                self._send_json(res)
                return

            if path == "/api/slice":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                # Resolve source MP4 from either a direct MP4 path or a delivery/campaign directory
                if target.is_file() and target.suffix.lower() == ".mp4":
                    src_mp4 = target
                    out_dir = target.parent / "highlight_slices"
                    srt_cand = target.parent / "subtitles.srt"
                    chap_cand = target.parent / "SERIES_CHAPTERS.txt"
                else:
                    src_mp4 = None
                    for cand in (
                        target / "series_compilation_16x9.mp4",
                        *(sorted((target / "landscape_720p").glob("*.mp4")) if (target / "landscape_720p").is_dir() else []),
                        *sorted(target.glob("*.mp4")),
                    ):
                        if cand.is_file() and cand.stat().st_size > 4096:
                            src_mp4 = cand
                            break
                    if src_mp4 is None:
                        self._send_json({"error": "no_video_mp4_found"}, status=HTTPStatus.NOT_FOUND)
                        return
                    out_dir = target / "highlight_slices"
                    srt_cand = target / "landscape_720p" / "subtitles.srt"
                    chap_cand = target / "SERIES_CHAPTERS.txt"
                from muse.creative_clip_slicer import slice_video_into_shorts

                res = slice_video_into_shorts(
                    src_mp4,
                    out_dir,
                    srt_path=srt_cand if srt_cand.is_file() else None,
                    chapters_path=chap_cand if chap_cand.is_file() else None,
                    count=int(body.get("count") or 3),
                    aspect=str(body.get("aspect") or "9:16"),
                    generate_covers=bool(body.get("generate_covers", True)),
                    cover_theme=str(body.get("cover_theme") or "obsidian_gold"),
                )
                self._send_json(res)
                return

            if path in {"/api/carousel", "/api/audio-master", "/api/omni", "/api/article"}:
                rel_dir = str(body.get("rel_dir") or "")
                try:
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if path == "/api/omni" and not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if path == "/api/carousel":
                    from muse.creative_carousel_studio import generate_social_carousel
                    self._send_json(generate_social_carousel(target, aspect=str(body.get("aspect") or "3:4"), theme=str(body.get("theme") or "obsidian_gold"), max_slides=int(body.get("max_slides") or 7), include_video_frames=bool(body.get("include_video_frames", True))))
                    return
                if path == "/api/audio-master":
                    from muse.creative_audio_master import master_delivery_audio
                    self._send_json(master_delivery_audio(target, preset=str(body.get("preset") or "video_social"), ambient_bed=body.get("ambient_bed"), voice_clarity=bool(body.get("voice_clarity", True)), export_podcast_mp3=bool(body.get("export_podcast_mp3", True))))
                    return
                if path == "/api/omni":
                    from muse.creative_omni_pipeline import run_omnichannel_pipeline
                    res = run_omnichannel_pipeline(target, preset=str(body.get("preset") or "video_social"), ambient_bed=body.get("ambient_bed", "warm_studio"), slice_count=int(body.get("slice_count") or 2), carousel_aspect=str(body.get("carousel_aspect") or "3:4"), theme=str(body.get("theme") or "obsidian_gold"), burn_localized_video=bool(body.get("burn_localized_video", False)), resume=bool(body.get("resume", True)))
                    res["hub_url"] = _files_url(rel_dir, "OMNI_HUB.html")
                    self._send_json(res)
                    return
                from muse.creative_article_studio import generate_longform_article
                res = generate_longform_article(target, include_video_stills=bool(body.get("include_video_stills", True)))
                res["wechat_url"] = _files_url(rel_dir, "article_kit/ARTICLE_WECHAT.html")
                self._send_json(res)
                return

            if path == "/api/compare":
                try:
                    rel_a = str(body.get("rel_dir_a") or "")
                    rel_b = str(body.get("rel_dir_b") or "")
                    target_a = _resolve_jailed_path(artifacts_root, rel_a)
                    target_b = _resolve_jailed_path(artifacts_root, rel_b)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target_a.is_dir() or not target_b.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_ab_compare import compare_delivery_directories

                cmp_out = artifacts_root / "ab_compare"
                res = compare_delivery_directories(target_a, target_b, output_dir=cmp_out)
                res["compare_url"] = _files_url("ab_compare", "AB_COMPARE_REPORT.html")
                self._send_json(res)
                return
            if path == "/api/calendar":
                from muse.creative_release_calendar import build_studio_release_calendar
                res = build_studio_release_calendar(artifacts_root, start_date=body.get("start_date"), cadence_days=int(body.get("cadence_days") or 2), output_dir=artifacts_root / "release_calendar")
                res["calendar_url"] = _files_url("release_calendar", "STUDIO_RELEASE_CALENDAR.html")
                self._send_json(res)
                return
            if path == "/api/brand-video":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_video_branding import apply_video_branding
                res = apply_video_branding(target, brand_tag=body.get("brand_tag"), theme=str(body.get("theme") or "obsidian_gold"), corner=str(body.get("corner") or "top_right"))
                base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
                res["branded_url"] = _files_url(base_rel, f"branded_video/{res['output_video']}")
                self._send_json(res)
                return
            if path == "/api/checklist":
                rel_dir = str(body.get("rel_dir") or "").strip()
                try:
                    target = _resolve_jailed_path(artifacts_root, rel_dir) if rel_dir else artifacts_root
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_publish_checklist import build_publish_checklist
                res = build_publish_checklist(target)
                res["checklist_url"] = _files_url(rel_dir, "publish_checklist/PUBLISH_CHECKLIST.html") if rel_dir else _files_url("publish_checklist", "PUBLISH_CHECKLIST.html")
                self._send_json(res)
                return
            if path == "/api/bgm-mix":
                try:
                    rel_dir = str(body.get("rel_dir") or "")
                    target = _resolve_jailed_path(artifacts_root, rel_dir)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.exists():
                    self._send_json({"error": "target_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                from muse.creative_bgm_library import mix_bgm_onto_video
                res = mix_bgm_onto_video(target, library_dir=artifacts_root / "bgm_library", mood=body.get("mood"), bgm_gain_db=float(body.get("bgm_gain_db") or -18.0))
                base_rel = rel_dir if target.is_dir() else str(Path(rel_dir).parent.as_posix()).lstrip(".")
                res["mixed_url"] = _files_url(base_rel, f"bgm_mixed/{res['output_video']}")
                self._send_json(res)
                return

            if path == "/api/render-campaign":
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                job_id = uuid.uuid4().hex[:10]
                with jobs_lock:
                    render_jobs[job_id] = {
                        "job_id": job_id,
                        "kind": "campaign_render",
                        "rel_dir": str(body.get("rel_dir")),
                        "status": "queued",
                        "started_at": datetime.now(timezone.utc).isoformat(),
                    }

                def _camp_worker() -> None:
                    with jobs_lock:
                        render_jobs[job_id]["status"] = "running"
                    try:
                        from muse.creative_campaign_planner import render_campaign_series

                        res = render_campaign_series(
                            target,
                            auto_kinetic=True,
                            resume=bool(body.get("resume", True)),
                            cover_ab=bool(body.get("cover_ab", False)),
                            cover_theme=body.get("cover_theme"),
                            build_compilation=bool(body.get("build_compilation", True)),
                        )
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "completed"
                            render_jobs[job_id]["total_episodes"] = res.get("total_episodes")
                            render_jobs[job_id]["all_episodes_passed"] = res.get("all_episodes_passed")
                    except Exception as exc:
                        with jobs_lock:
                            render_jobs[job_id]["status"] = "failed"
                            render_jobs[job_id]["error"] = str(exc)

                threading.Thread(target=_camp_worker, daemon=True).start()
                self._send_json({"status": "accepted", "job_id": job_id, "poll_url": "/api/jobs"}, status=HTTPStatus.ACCEPTED)
                return

            if path in {"/api/publish", "/api/zip", "/api/wan-queue", "/api/verify"}:
                try:
                    target = _resolve_jailed_path(artifacts_root, str(body.get("rel_dir") or ""))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.FORBIDDEN)
                    return
                if not target.is_dir():
                    self._send_json({"error": "directory_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                if path == "/api/publish":
                    from muse.creative_publish_studio import build_publish_kit
                    self._send_json(build_publish_kit(target))
                    return
                if path == "/api/zip":
                    from muse.creative_studio_ops import package_delivery_zip
                    self._send_json(package_delivery_zip(target))
                    return
                if path == "/api/wan-queue":
                    from muse.creative_studio_ops import execute_wan21_queue
                    self._send_json(execute_wan21_queue(target, execute=False))
                    return
                if path == "/api/verify":
                    from muse.creative_llm_bench import verify_delivery_directory
                    self._send_json(verify_delivery_directory(target))
                    return

            self._send_json({"error": "not_found"}, status=HTTPStatus.NOT_FOUND)

    return ThreadingHTTPServer((clean_host, int(port)), _StudioHandler)
