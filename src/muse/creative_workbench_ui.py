"""Standalone offline HTML/CSS/JS shell for Muse Local Studio Workbench (zero external CDN)."""
from __future__ import annotations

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
    <button class="sec" onclick="openTelemetry()">硬件吞吐遥测看板</button>
    <button class="sec" onclick="openPodcastRss()">生成播客 RSS 频道</button>
    <button class="sec" onclick="openAuditAll()">全库放行矩阵体检</button>
    <button class="sec" onclick="openStudioRoi()">跨期内容 ROI 复盘</button>
    <button class="sec" onclick="openBlueprint()">下期选题蓝图</button>
    <button class="sec" onclick="openRevenue()">营收与回款台账</button>
    <button class="sec" onclick="runStudioBackup()">工作室记忆冷备</button>
    <button class="sec" onclick="runStudioWatch()">巡检告警快照</button>
    <button class="sec" onclick="openClientCrm()">客户 CRM 档案</button>
    <button class="sec" onclick="runRetentionAudit()">归档瘦身演练</button>
    <button class="sec" onclick="openRatecard()">媒体刊例报价单</button>
    <button class="sec" onclick="openExecBrief()">管理层经营简报</button>
    <button class="sec" onclick="createProposal()">生成商单提案</button>
    <button class="sec" onclick="openSchedule()">排期甘特看板</button>
    <button class="sec" onclick="openReceivables()">应收回款台账</button>
    <button class="sec" onclick="openProjectPnl()">单项目净利润</button>
    <button class="sec" onclick="openTaxPack()">季度财税备查包</button>
    <button onclick="openCockpit()">工作室总控驾驶舱</button>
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
        ${item.kind==='single' ? `<button class="sec" onclick="callOp('/api/glossary-check', '${item.rel_dir}')">术语词典质检</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/brand-video', '${item.rel_dir}')">频道品牌包装</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/bumper', '${item.rel_dir}')">片头片尾封装</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/bgm-mix', '${item.rel_dir}')">智能闪避配乐</button>` : ''}
        ${item.has_video ? `<button onclick="callOp('/api/produce', '${item.rel_dir}')">按频道一键精制</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/matrix', '${item.rel_dir}')">多频道矩阵派生</button>` : ''}
        ${item.has_video ? `<button class="sec" onclick="callOp('/api/review-pack', '${item.rel_dir}')">离线审片批注包</button>` : ''}
        <button class="sec" onclick="callOp('/api/gate', '${item.rel_dir}')">发布前总闸门</button>
        <button class="sec" onclick="callOp('/api/sign-issue', '${item.rel_dir}')">防篡改验收证书</button>
        <button class="sec" onclick="recordReceipt('${item.rel_dir}')">登记发布回执</button>
        <button class="sec" onclick="settleSponsor('${item.rel_dir}')">商单结算单</button>
        <button class="sec" onclick="callOp('/api/rights-audit', '${item.rel_dir}')">版权合规清单</button>
        <button onclick="callOp('/api/client-portal', '${item.rel_dir}')">客户交付门户</button>
        <button onclick="callOp('/api/closeout', '${item.rel_dir}')">一键商业收官</button>
        <button class="sec" onclick="diffDelivery('${item.rel_dir}')">改稿版本对比</button>
        <button class="sec" onclick="saveTemplate('${item.rel_dir}')">存为复用模板</button>
        ${item.has_video ? `<button onclick="callOp('/api/omni', '${item.rel_dir}')">一键全渠道大满贯</button>` : ''}
        ${item.kind==='campaign' ? `<button class="sec" onclick="callOp('/api/render-campaign', '${item.rel_dir}')">一键批量出片+合集</button>` : ''}
        <button class="sec" onclick="callOp('/api/wan-queue', '${item.rel_dir}')">导出Wan2.1队列</button>
        <button class="sec" onclick="callOp('/api/verify', '${item.rel_dir}')">SHA256合规校验</button>
        <button class="sec" onclick="callOp('/api/archive-export', '${item.rel_dir}')">可验证归档包</button>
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
async function openTelemetry() {
  const r = await fetch('/api/telemetry', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.telemetry_url ? `<p><a href="${data.telemetry_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开硬件吞吐遥测看板 STUDIO_TELEMETRY.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openPodcastRss() {
  const r = await fetch('/api/rss', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.hub_url ? `<p><a href="${data.hub_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开播客试听与 RSS 中心 PODCAST_HUB.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openAuditAll() {
  const r = await fetch('/api/audit-all', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.matrix_url ? `<p><a href="${data.matrix_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开全库发布就绪矩阵 STUDIO_READINESS_MATRIX.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openStudioRoi() {
  const r = await fetch('/api/roi', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.roi_url ? `<p><a href="${data.roi_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开跨期内容 ROI 复盘报告 STUDIO_ROI_REPORT.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function recordReceipt(relDir) {
  const platform = prompt('发布平台 (douyin / xiaohongshu / bilibili / youtube / wechat_channels / podcast):', 'douyin');
  if (!platform) return;
  const post_url = prompt('已发布链接 URL:', 'https://example.com/post/' + encodeURIComponent(relDir));
  if (!post_url) return;
  const views = parseInt(prompt('当前播放量 (可选):', '1200') || '0', 10);
  const likes = parseInt(prompt('当前点赞数 (可选):', '95') || '0', 10);
  const r = await fetch('/api/receipt-record', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ rel_dir: relDir, platform, post_url, views, likes })
  });
  const data = await r.json();
  const link = data.ledger_url ? `<p><a href="${data.ledger_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开发布回执账本 PUBLISH_RECEIPT_LEDGER.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openBlueprint() {
  const niche = document.getElementById('radarNiche')?.value?.trim() || '本地 AI 内容工作室提效实战';
  const r = await fetch('/api/blueprint', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ niche, episodes: 4 }) });
  const data = await r.json();
  const link = data.blueprint_url ? `<p><a href="${data.blueprint_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开下期选题蓝图 SPRINT_BLUEPRINT.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function settleSponsor(relDir) {
  const sponsor_name = prompt('品牌 / 客户名称:', 'Brand Partner Ltd.');
  if (!sponsor_name) return;
  const base_fee = parseFloat(prompt('基础制作费 (CNY):', '8000') || '0');
  const cpm_rate = parseFloat(prompt('CPM 绩效激励 (每千次播放, 可填 0):', '20') || '0');
  const r = await fetch('/api/sponsor-settle', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ rel_dir: relDir, sponsor_name, base_fee, cpm_rate })
  });
  const data = await r.json();
  const link = data.settlement_url ? `<p><a href="${data.settlement_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开商单验收结算单 SPONSOR_SETTLEMENT.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openRevenue() {
  const r = await fetch('/api/revenue', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.revenue_url ? `<p><a href="${data.revenue_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开营收与商单回款台账 STUDIO_REVENUE_LEDGER.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openCockpit() {
  const r = await fetch('/api/cockpit', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.cockpit_url ? `<p><a href="${data.cockpit_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开工作室高管总控驾驶舱 STUDIO_COCKPIT.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function runStudioBackup() {
  const r = await fetch('/api/studio-backup-export', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.backup_url ? `<p><a href="${data.backup_url}" target="_blank" style="color:#d4a359;font-weight:700;">下载工作室冷备包 ${esc(data.backup_file)}</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function runStudioWatch() {
  const r = await fetch('/api/studio-watch', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.watch_url ? `<p><a href="${data.watch_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开巡检告警快照 STUDIO_WATCH_REPORT.html (${esc(data.watch_status)})</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openClientCrm() {
  const r = await fetch('/api/client-crm', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.crm_url ? `<p><a href="${data.crm_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开客户与赞助商 CRM 档案库 CLIENT_CRM_HUB.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function runRetentionAudit() {
  const r = await fetch('/api/retention', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ apply: false }) });
  const data = await r.json();
  const link = data.retention_url ? `<p><a href="${data.retention_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开分层归档与瘦身审计 RETENTION_AUDIT.html (Dry-Run)</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openRatecard() {
  const r = await fetch('/api/ratecard', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.ratecard_url ? `<p><a href="${data.ratecard_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开对外媒体刊例与报价单 MEDIA_RATECARD.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openExecBrief() {
  const r = await fetch('/api/exec-brief', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ period: 'all' }) });
  const data = await r.json();
  const link = data.brief_url ? `<p><a href="${data.brief_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开管理层经营简报 EXECUTIVE_BRIEF.html (评级 ${esc(data.scorecard && data.scorecard.health_grade)})</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function createProposal() {
  const client_name = prompt('目标客户 / 赞助商名称:', 'Brand Partner Ltd.');
  if (!client_name) return;
  const campaign_title = prompt('合作主题:', '年度深度评测商业合作') || '定制商业内容合作项目';
  const tier = prompt('套餐档位 (tier1 / tier2 / tier3 / tier4):', 'tier3') || 'tier3';
  const episodes = parseInt(prompt('合作期数:', '2') || '1', 10);
  const r = await fetch('/api/proposal', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ client_name, campaign_title, tier, episodes })
  });
  const data = await r.json();
  const link = data.proposal_url ? `<p><a href="${data.proposal_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开客户定制商单提案 SPONSOR_PROPOSAL.html (${esc(data.proposal_code)})</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openSchedule() {
  const r = await fetch('/api/schedule', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ max_concurrent: 2 }) });
  const data = await r.json();
  const link = data.schedule_url ? `<p><a href="${data.schedule_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开商单排期甘特看板 PRODUCTION_SCHEDULE.html (${esc(data.summary && data.summary.schedule_health)})</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openReceivables() {
  const r = await fetch('/api/receivables', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.receivables_url ? `<p><a href="${data.receivables_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开应收账款回款台账 RECEIVABLES_LEDGER.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openProjectPnl() {
  const r = await fetch('/api/pnl', { method:'POST', headers:{'Content-Type':'application/json'}, body:'{}' });
  const data = await r.json();
  const link = data.pnl_url ? `<p><a href="${data.pnl_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开单项目成本与净利润台账 PROJECT_PNL_REPORT.html</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function openTaxPack() {
  const quarter = prompt('输入财税季度 (如 2026-Q4，留空则汇总全周期):', 'all') || 'all';
  const r = await fetch('/api/tax-pack', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ quarter }) });
  const data = await r.json();
  const link = data.tax_pack_url ? `<p><a href="${data.tax_pack_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开季度财税与发票备查包 QUARTERLY_TAX_PACK.html (${esc(data.quarter)})</a></p>` : '';
  document.getElementById('genResult').innerHTML = link + '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function saveTemplate(relDir) {
  const template_name = prompt('输入复用模板 ID（字母/数字/下划线）:', relDir.replace(/[^a-zA-Z0-9_-]/g, '_'));
  if (!template_name) return;
  const r = await fetch('/api/template-save', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ rel_dir: relDir, template_name })
  });
  const data = await r.json();
  document.getElementById('genResult').innerHTML = '<pre>' + esc(JSON.stringify(data, null, 2)) + '</pre>';
}
async function diffDelivery(revisedRelDir) {
  const base_dir = prompt('请输入基准版本目录（相对 artifacts/ 路径，例如 v1_dir）:', revisedRelDir);
  if (!base_dir) return;
  const r = await fetch('/api/diff-delivery', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({ base_dir, revised_dir: revisedRelDir })
  });
  const data = await r.json();
  const link = data.diff_url ? `<p><a href="${data.diff_url}" target="_blank" style="color:#d4a359;font-weight:700;">打开改稿验收对比单 REVISION_DIFF.html (${esc(data.revision_verdict)})</a></p>` : '';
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
