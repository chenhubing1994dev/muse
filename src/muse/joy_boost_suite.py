"""10-module GitHub-inspired "一键包爽" (Instant Joy & Flow Boost Suite).

Zero third-party dependencies. Generates 10 genuinely interactive, offline-ready
HTML/JSON/MD experiences (Web Audio synths, Canvas confetti, fluid trail toy,
breathing pacer, flow timer, spin wheel, zero-inbox task shredder, soundscape
presets, and shareable win-badge card) plus a bundled ZIP archive under
``data/joy_boost_kits/<run_id>/``.

All styling follows Muse's 璇玑 Atelier obsidian-gold aesthetic.
"""
from __future__ import annotations

import html
import json
import re
import uuid
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

from muse.scene_themes import THEME_LABELS, get_theme_css, normalize_theme

SCHEMA_VERSION = "muse.joy_boost_suite.v1"

_ATELIER_CSS = """
:root{--bg:#090b10;--card:#121620;--hair:rgba(200,162,74,.28);--gold:#c8a24a;--gold-hi:#f2d89b;--ivory:#ece6d9;--muted:#9aa3b2;--ok:#59c08e}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:28px 16px 48px;background:radial-gradient(circle at top,#181e2c 0%,var(--bg) 58%);color:var(--ivory);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.55}
.wrap{max-width:760px;margin:0 auto;position:relative;z-index:2}
.kicker{font-size:11px;letter-spacing:.2em;color:var(--gold);text-transform:uppercase}
h1{font-size:26px;margin:6px 0 6px;color:var(--gold-hi)}
.sub{color:var(--muted);font-size:13.5px;margin:0 0 18px}
.card{background:linear-gradient(165deg,rgba(20,25,36,.94),rgba(10,13,20,.96));border:1px solid var(--hair);border-radius:16px;padding:20px;box-shadow:0 16px 42px rgba(0,0,0,.38)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:10px 18px;border-radius:10px;border:1px solid rgba(218,176,84,.65);background:linear-gradient(180deg,rgba(200,162,74,.3),rgba(140,108,36,.18));color:var(--gold-hi);font-weight:600;font-size:14px;cursor:pointer;transition:transform .12s ease,background .15s ease}
.btn:hover{background:linear-gradient(180deg,rgba(218,176,84,.42),rgba(155,120,42,.26))}
.btn:active{transform:scale(.96)}
.btn-ghost{background:transparent;border-color:rgba(255,255,255,.16);color:var(--ivory)}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.muted{color:var(--muted);font-size:12.5px}
input[type=text],textarea{width:100%;background:#0c1018;color:var(--ivory);border:1px solid var(--hair);border-radius:10px;padding:10px 12px;font-family:inherit;font-size:13.5px}
input[type=range]{width:100%;accent-color:var(--gold)}
canvas.fx{position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:1}
"""

_DEFAULT_WHEEL_ITEMS: dict[str, list[str]] = {
    "累了想回血": ["喝口温水伸个懒腰", "闭眼听 3 分钟雨声", "吃颗喜欢的零食", "起身走 200 步", "给自己放假 15 分钟", "看一条可爱猫狗视频", "洗把温水脸", "发条消息夸自己一句"],
    "想立刻进心流": ["先做 3 分钟最小一步", "戴耳机开粉噪专注", "清空桌面多余窗口", "倒杯咖啡开始 25 分钟", "写下今天唯一重要事", "关掉通知冲刺一轮"],
    "刚搞定大事": ["连按 3 次彩带庆祝", "点杯好喝的奖励自己", "写进今日高光勋章", "下班/合上电脑散步", "发给朋友炫耀一下", "今晚早睡 30 分钟"],
    "焦虑想解压": ["做 3 轮 4-7-8 呼吸", "在流体画布划 1 分钟", "把烦恼全写下来划掉", "开壁炉白噪音放空", "告诉自己：今天已够好", "去窗边看远处 20 秒"],
}


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "-", text.strip()).strip("-")
    return cleaned[:24] or "joy"


def _write_text(path: Path, content: str) -> int:
    path.write_text(content, encoding="utf-8")
    return path.stat().st_size


def build_joy_boost_suite(
    workspace_root: str | Path,
    *,
    mood: str = "累了想回血",
    focus_note: str = "",
    wheel_items: list[str] | None = None,
    theme: str = "calm_warm",
) -> dict[str, Any]:
    """Generate all 10 offline-interactive joy & flow boost modules + ZIP."""
    theme_id = normalize_theme(theme, default="calm_warm")
    css = get_theme_css(theme_id)
    social_css = get_theme_css("social_pop")
    mood_name = str(mood or "累了想回血").strip() or "累了想回血"
    note_text = str(focus_note or "").strip() or f"已完成：{mood_name} 的一次自我照顾与启动"
    items = [str(x).strip() for x in (wheel_items or _DEFAULT_WHEEL_ITEMS.get(mood_name, _DEFAULT_WHEEL_ITEMS["累了想回血"])) if str(x).strip()]
    if len(items) < 2:
        items = list(_DEFAULT_WHEEL_ITEMS["累了想回血"])

    run_id = f"joy-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    slug = _safe_slug(mood_name)
    out_dir = Path(workspace_root).resolve() / "data" / "joy_boost_kits" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    esc_mood = html.escape(mood_name)
    esc_note = html.escape(note_text)
    modules: list[dict[str, Any]] = []

    # 1. Confetti Burst & Chime (catdad/canvas-confetti)
    m1 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>即时狂喜庆祝器 · 璇玑 Atelier</title><style>{css}
.big-count{{font-size:46px;font-weight:800;color:var(--gold-hi);margin:8px 0}}
</style></head><body><canvas id="c" class="fx"></canvas><div class="wrap">
<div class="kicker">INSTANT CELEBRATION · DOPAMINE HIT</div>
<h1>点击就爆黑金彩带与庆祝和弦</h1>
<p class="sub">当前状态：{esc_mood}。不需要等大事发生，连点按钮就能给自己一次即时正反馈。</p>
<div class="card" style="text-align:center">
  <div class="big-count" id="cnt">0</div>
  <div class="muted" style="margin-bottom:16px">今日自我庆祝连击数</div>
  <div class="row" style="justify-content:center">
    <button class="btn" type="button" onclick="boom(110)">🎉 爆一次大的</button>
    <button class="btn btn-ghost" type="button" onclick="triple()">✨ 三连狂喜</button>
  </div>
</div></div>
<script>
const cv=document.getElementById('c'),ctx=cv.getContext('2d');let parts=[],hits=0,ac;
function sz(){{cv.width=innerWidth;cv.height=innerHeight}}sz();addEventListener('resize',sz);
function chime(p=1){{try{{ac=ac||new(window.AudioContext||window.webkitAudioContext)();const now=ac.currentTime;[523.25,659.25,783.99,1046.5].forEach((f,i)=>{{const o=ac.createOscillator(),g=ac.createGain();o.type='triangle';o.frequency.value=f*p;g.gain.setValueAtTime(0.08,now+i*.045);g.gain.exponentialRampToValueAtTime(0.001,now+i*.045+.36);o.connect(g);g.connect(ac.destination);o.start(now+i*.045);o.stop(now+i*.045+.4)}})}}catch(e){{}}}}
function boom(n=90){{hits++;document.getElementById('cnt').textContent=hits;chime(1+Math.min(hits,8)*0.02);const cols=['#f2d89b','#c8a24a','#ece6d9','#59c08e','#ffbe55','#e08a58'];for(let i=0;i<n;i++){{const a=-Math.PI/2+(Math.random()-0.5)*1.45;const sp=6+Math.random()*11;parts.push({{x:cv.width*(0.2+Math.random()*0.6),y:cv.height*0.62,vx:Math.cos(a)*sp,vy:Math.sin(a)*sp,g:0.24+Math.random()*0.1,s:5+Math.random()*6,r:Math.random()*6,vr:(Math.random()-0.5)*0.25,c:cols[i%cols.length],l:110+Math.random()*40}})}}}}
function triple(){{boom(80);setTimeout(()=>boom(90),180);setTimeout(()=>boom(110),360)}}
function loop(){{ctx.clearRect(0,0,cv.width,cv.height);parts=parts.filter(p=>p.l>0);parts.forEach(p=>{{p.x+=p.vx;p.y+=p.vy;p.vy+=p.g;p.vx*=0.985;p.r+=p.vr;p.l--;ctx.save();ctx.translate(p.x,p.y);ctx.rotate(p.r);ctx.globalAlpha=Math.min(1,p.l/40);ctx.fillStyle=p.c;ctx.fillRect(-p.s/2,-p.s/3,p.s,p.s*0.66);ctx.restore()}});requestAnimationFrame(loop)}}loop();setTimeout(()=>boom(75),150);
</script></body></html>"""
    p1 = out_dir / "confetti_burst.html"
    modules.append({"id": 1, "pain_joy": "即时视觉+听觉正反馈", "name": "黑金彩带狂喜庆祝器", "github_ref": "catdad/canvas-confetti", "github_url": "https://github.com/catdad/canvas-confetti", "file": p1.name, "path": str(p1), "bytes": _write_text(p1, m1), "summary": "Canvas 粒子喷发 + Web Audio 上升和弦 + 连击计数"})

    # 2. Ambient Soundscape Mixer (remvze/moodist)
    m2 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>离线声景混音台 · 璇玑 Atelier</title><style>{css}
.trk{{display:grid;gap:6px;padding:12px 0;border-bottom:1px solid rgba(255,255,255,.07)}}
</style></head><body><div class="wrap">
<div class="kicker">AMBIENT SOUNDSCAPE · 100% OFFLINE</div>
<h1>4 轨程序化白噪音与氛围声景混音台</h1>
<p class="sub">无需下载 MP3，纯 Web Audio 实时合成雨声/粉噪/壁炉低频/专注暖嗡音。</p>
<div class="card">
  <div class="row" style="margin-bottom:12px">
    <button class="btn" id="toggle" type="button" onclick="toggleAudio()">▶ 开启声景</button>
    <button class="btn btn-ghost" type="button" onclick="preset(0.35,0.45,0.1,0.15)">🌧 深夜写码</button>
    <button class="btn btn-ghost" type="button" onclick="preset(0.15,0.55,0.4,0.08)">☕ 午后回血</button>
  </div>
  <div class="trk"><div class="row"><span>🌧 细雨白噪</span><span id="v1" class="muted">0%</span></div><input id="s1" type="range" min="0" max="1" step="0.02" value="0.3" oninput="upd()"></div>
  <div class="trk"><div class="row"><span>🌲 森林粉噪</span><span id="v2" class="muted">0%</span></div><input id="s2" type="range" min="0" max="1" step="0.02" value="0.4" oninput="upd()"></div>
  <div class="trk"><div class="row"><span>🔥 壁炉棕噪</span><span id="v3" class="muted">0%</span></div><input id="s3" type="range" min="0" max="1" step="0.02" value="0.2" oninput="upd()"></div>
  <div class="trk" style="border:0"><div class="row"><span>🎧 专注暖嗡 (174Hz)</span><span id="v4" class="muted">0%</span></div><input id="s4" type="range" min="0" max="1" step="0.02" value="0.1" oninput="upd()"></div>
</div></div>
<script>
let ac,g1,g2,g3,g4,on=false;
function mkNoise(type){{const len=ac.sampleRate*2,buf=ac.createBuffer(1,len,ac.sampleRate),d=buf.getChannelData(0);let b0=0,b1=0,b2=0,last=0;for(let i=0;i<len;i++){{const w=Math.random()*2-1;if(type==='white')d[i]=w*0.25;else if(type==='pink'){{b0=0.997*b0+w*0.029;b1=0.985*b1+w*0.032;b2=0.95*b2+w*0.048;d[i]=(b0+b1+b2+w*0.18)*0.22}}else{{d[i]=(last+(0.02*w))/1.02;last=d[i];d[i]*=1.6}}}}const s=ac.createBufferSource();s.buffer=buf;s.loop=true;s.start();return s}}
function init(){{ac=new(window.AudioContext||window.webkitAudioContext)();g1=ac.createGain();g2=ac.createGain();g3=ac.createGain();g4=ac.createGain();mkNoise('white').connect(g1).connect(ac.destination);mkNoise('pink').connect(g2).connect(ac.destination);const f=ac.createBiquadFilter();f.type='lowpass';f.frequency.value=260;mkNoise('brown').connect(f).connect(g3).connect(ac.destination);const o=ac.createOscillator();o.type='sine';o.frequency.value=174;o.connect(g4).connect(ac.destination);o.start();upd()}}
function toggleAudio(){{if(!ac)init();if(ac.state==='suspended')ac.resume();on=!on;document.getElementById('toggle').textContent=on?'⏸ 静音暂停':'▶ 开启声景';upd()}}
function preset(a,b,c,d){{s1.value=a;s2.value=b;s3.value=c;s4.value=d;if(!on)toggleAudio();else upd()}}
function upd(){{['s1','s2','s3','s4'].forEach((id,i)=>document.getElementById('v'+(i+1)).textContent=Math.round(document.getElementById(id).value*100)+'%');if(!ac)return;const m=on?1:0;g1.gain.value=+s1.value*0.35*m;g2.gain.value=+s2.value*0.45*m;g3.gain.value=+s3.value*0.55*m;g4.gain.value=+s4.value*0.08*m}}
upd();
</script></body></html>"""
    p2 = out_dir / "ambient_mixer.html"
    modules.append({"id": 2, "pain_joy": "沉浸氛围与屏蔽干扰", "name": "4 轨离线声景混音台", "github_ref": "remvze/moodist", "github_url": "https://github.com/remvze/moodist", "file": p2.name, "path": str(p2), "bytes": _write_text(p2, m2), "summary": "Web Audio 实时合成雨声/森林/壁炉/174Hz 暖嗡"})

    # 3. Mechanical Keyboard Sound Simulator (hainguyents13/mechvibes)
    m3 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>机械键盘敲击爽感器 · 璇玑 Atelier</title><style>{css}
.kpi{{font-size:32px;font-weight:700;color:var(--gold-hi)}}
</style></head><body><div class="wrap">
<div class="kicker">TACTILE KEYBOARD AUDIO · MECHVIBES PATTERN</div>
<h1>把普通键盘变成酥脆机械轴</h1>
<p class="sub">切换轴体，在下方随便敲字或吐糟烦恼，每次按键都有独立音高微变与清脆手感音。</p>
<div class="card">
  <div class="row" style="justify-content:space-between;margin-bottom:12px">
    <div class="row">
      <button class="btn" id="m-click" onclick="mode='click'">青轴清脆</button>
      <button class="btn btn-ghost" id="m-thock" onclick="mode='thock'">麻将音 Thock</button>
      <button class="btn btn-ghost" id="m-drop" onclick="mode='drop'">治愈水滴</button>
    </div>
    <div><span class="muted">连击：</span><span class="kpi" id="kcnt">0</span></div>
  </div>
  <textarea rows="7" placeholder="在这里随便打字发泄或写灵感… 每一键都超解压！" onkeydown="tap(event)"></textarea>
</div></div>
<script>
let ac,mode='click',cnt=0;
function tap(e){{cnt++;document.getElementById('kcnt').textContent=cnt;try{{ac=ac||new(window.AudioContext||window.webkitAudioContext)();const now=ac.currentTime,o=ac.createOscillator(),g=ac.createGain(),j=0.92+Math.random()*0.18;if(mode==='click'){{o.type='square';o.frequency.setValueAtTime(1600*j,now);o.frequency.exponentialRampToValueAtTime(220,now+0.032);g.gain.setValueAtTime(0.06,now);g.gain.exponentialRampToValueAtTime(0.001,now+0.038)}}else if(mode==='thock'){{o.type='triangle';o.frequency.setValueAtTime(210*j,now);o.frequency.exponentialRampToValueAtTime(75,now+0.055);g.gain.setValueAtTime(0.22,now);g.gain.exponentialRampToValueAtTime(0.001,now+0.065)}}else{{o.type='sine';o.frequency.setValueAtTime(520*j,now);o.frequency.exponentialRampToValueAtTime(880*j,now+0.06);g.gain.setValueAtTime(0.08,now);g.gain.exponentialRampToValueAtTime(0.001,now+0.09)}}o.connect(g).connect(ac.destination);o.start(now);o.stop(now+0.1)}}catch(err){{}}}}
</script></body></html>"""
    p3 = out_dir / "tactile_keyboard.html"
    modules.append({"id": 3, "pain_joy": "触觉/听觉酥脆反馈", "name": "机械键盘敲击爽感器", "github_ref": "hainguyents13/mechvibes", "github_url": "https://github.com/hainguyents13/mechvibes", "file": p3.name, "path": str(p3), "bytes": _write_text(p3, m3), "summary": "青轴清脆 / 麻将音 / 治愈水滴 3 种实时合成轴体"})

    # 4. Breathing Pacer (natebru/PauseState)
    m4 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>呼吸解压仪 · 璇玑 Atelier</title><style>{css}
.orb-wrap{{height:240px;display:grid;place-items:center}}
.orb{{width:110px;height:110px;border-radius:999px;background:radial-gradient(circle,rgba(242,216,155,.55),rgba(200,162,74,.14));border:2px solid var(--gold);display:grid;place-items:center;font-size:18px;font-weight:700;color:var(--gold-hi);transition:transform 4s ease-in-out}}
</style></head><body><div class="wrap">
<div class="kicker">MINDFUL RESET · PAUSESTATE PATTERN</div>
<h1>箱式呼吸 / 4-7-8 快速降压仪</h1>
<p class="sub">跟着光环慢慢放大吸气、缩小呼气，2 分钟把心率稳下来。</p>
<div class="card" style="text-align:center">
  <div class="row" style="justify-content:center;margin-bottom:8px">
    <button class="btn" onclick="startPat([[4,'吸气',1.55],[4,'屏息',1.55],[4,'呼气',1],[4,'停顿',1]])">📦 箱式 4-4-4-4</button>
    <button class="btn btn-ghost" onclick="startPat([[4,'吸气',1.55],[7,'屏息',1.55],[8,'慢呼',0.95]])">🌙 助眠 4-7-8</button>
    <button class="btn btn-ghost" onclick="stopPat()">⏹ 停止</button>
  </div>
  <div class="orb-wrap"><div class="orb" id="orb">准备</div></div>
  <div class="muted" id="stat">已完成 0 轮</div>
</div></div>
<script>
let tmr,idx=0,rounds=0,pat=[];
function step(){{if(!pat.length)return;const [sec,lbl,sc]=pat[idx];orb.style.transitionDuration=sec+'s';orb.style.transform='scale('+sc+')';orb.textContent=lbl+' '+sec+'s';tmr=setTimeout(()=>{{idx=(idx+1)%pat.length;if(idx===0){{rounds++;stat.textContent='已完成 '+rounds+' 轮'}}step()}},sec*1000)}}
function startPat(p){{stopPat();pat=p;idx=0;step()}}
function stopPat(){{clearTimeout(tmr);pat=[];orb.style.transitionDuration='0.6s';orb.style.transform='scale(1)';orb.textContent='准备'}}
</script></body></html>"""
    p4 = out_dir / "breath_reset.html"
    modules.append({"id": 4, "pain_joy": "生理降压与节奏舒缓", "name": "箱式 / 4-7-8 呼吸解压仪", "github_ref": "natebru/PauseState", "github_url": "https://github.com/natebru/PauseState", "file": p4.name, "path": str(p4), "bytes": _write_text(p4, m4), "summary": "动态光环引导吸/屏/呼节奏 + 完成轮次计数"})

    # 5. Fluid Glow Particle Canvas (PavelDoGreat/WebGL-Fluid-Simulation)
    m5 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>指尖黑金流光画布 · 璇玑 Atelier</title><style>{css}
body{{overflow:hidden;padding:18px}}
#cv{{position:fixed;inset:0;width:100vw;height:100vh;cursor:crosshair}}
</style></head><body><canvas id="cv"></canvas>
<div class="wrap" style="pointer-events:none"><div class="kicker">TACTILE FLUID TOY</div><h1 style="font-size:20px">在屏幕上随意划动，感受丝滑黑金流光</h1></div>
<script>
const cv=document.getElementById('cv'),ctx=cv.getContext('2d');let pts=[];
function sz(){{cv.width=innerWidth;cv.height=innerHeight}}sz();addEventListener('resize',sz);
function spawn(x,y,dx,dy){{for(let i=0;i<5;i++){{pts.push({{x,y,vx:dx*0.18+(Math.random()-0.5)*3,vy:dy*0.18+(Math.random()-0.5)*3,r:8+Math.random()*20,h:36+Math.random()*24,a:0.62}})}}}}
let lx=0,ly=0;addEventListener('pointermove',e=>{{spawn(e.clientX,e.clientY,e.clientX-lx,e.clientY-ly);lx=e.clientX;ly=e.clientY}});
addEventListener('pointerdown',e=>{{for(let i=0;i<24;i++)spawn(e.clientX,e.clientY,(Math.random()-0.5)*24,(Math.random()-0.5)*24)}});
function draw(){{ctx.fillStyle='rgba(9,11,16,0.14)';ctx.fillRect(0,0,cv.width,cv.height);pts=pts.filter(p=>p.a>0.02);pts.forEach(p=>{{p.x+=p.vx;p.y+=p.vy;p.vx*=0.96;p.vy*=0.96;p.r*=0.985;p.a*=0.955;const g=ctx.createRadialGradient(p.x,p.y,0,p.x,p.y,p.r);g.addColorStop(0,'hsla('+p.h+',78%,68%,'+p.a+')');g.addColorStop(1,'hsla('+p.h+',78%,40%,0)');ctx.fillStyle=g;ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);ctx.fill()}});requestAnimationFrame(draw)}}draw();
</script></body></html>"""
    p5 = out_dir / "fluid_canvas.html"
    modules.append({"id": 5, "pain_joy": "审美愉悦与指尖解压", "name": "黑金流光解压画布", "github_ref": "PavelDoGreat/WebGL-Fluid-Simulation", "github_url": "https://github.com/PavelDoGreat/WebGL-Fluid-Simulation", "file": p5.name, "path": str(p5), "bytes": _write_text(p5, m5), "summary": "鼠标/触控拖拽爆出丝滑黑金光晕流体粒子"})

    # 6. Flow Pomodoro Timer (Zen-Focus/Zen-Focus-Web)
    m6 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>心流番茄钟 · 璇玑 Atelier</title><style>{css}
.time{{font-size:52px;font-weight:800;color:var(--gold-hi);font-variant-numeric:tabular-nums;margin:8px 0}}
</style></head><body><div class="wrap">
<div class="kicker">FLOW TIMER · ZEN-FOCUS PATTERN</div>
<h1>极简心流番茄钟（含柔和颂钵收尾）</h1>
<p class="sub">零打扰、无账号，点击即进入 25 分钟轻专注或 50 分钟深度心流。</p>
<div class="card" style="text-align:center">
  <div class="time" id="t">25:00</div>
  <div class="row" style="justify-content:center;margin-bottom:12px">
    <button class="btn" onclick="startT(25)">▶ 25 分钟番茄</button>
    <button class="btn btn-ghost" onclick="startT(50)">🔥 50 分钟心流</button>
    <button class="btn btn-ghost" onclick="startT(5)">☕ 5 分钟休息</button>
    <button class="btn btn-ghost" onclick="stopT()">⏸ 暂停</button>
  </div>
  <div class="muted" id="st">准备就绪 · 点击立即开始</div>
</div></div>
<script>
let iv,rem=1500;
function fmt(s){{return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}}
function bell(){{try{{const ac=new(window.AudioContext||window.webkitAudioContext)(),o=ac.createOscillator(),g=ac.createGain();o.type='sine';o.frequency.value=432;g.gain.setValueAtTime(0.18,ac.currentTime);g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+2.2);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+2.3)}}catch(e){{}}}}
function startT(m){{stopT();rem=m*60;t.textContent=fmt(rem);st.textContent='专注进行中（完成后轻响颂钵）';iv=setInterval(()=>{{rem--;t.textContent=fmt(Math.max(0,rem));if(rem<=0){{stopT();st.textContent='✨ 本轮完成！起身喝口水庆祝一下';bell()}}}},1000)}}
function stopT(){{clearInterval(iv);iv=null}}
</script></body></html>"""
    p6 = out_dir / "flow_timer.html"
    modules.append({"id": 6, "pain_joy": "零阻力心流与时间掌控", "name": "极简心流番茄钟", "github_ref": "Zen-Focus/Zen-Focus-Web", "github_url": "https://github.com/Zen-Focus/Zen-Focus-Web", "file": p6.name, "path": str(p6), "bytes": _write_text(p6, m6), "summary": "25/50/5 三档一键切换 + 432Hz 柔和颂钵收尾音"})

    # 7. Joy Spin Wheel (CrazyTim/spin-wheel)
    items_json = json.dumps(items, ensure_ascii=False)
    m7 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>小确幸幸运转盘 · 璇玑 Atelier</title><style>{css}
#wbox{{display:grid;place-items:center;margin:10px 0}}
canvas#w{{max-width:100%;height:auto}}
</style></head><body><div class="wrap">
<div class="kicker">SERENDIPITY SPIN WHEEL</div>
<h1>选择困难终结者：随机小确幸转盘</h1>
<p class="sub">当前心情：{esc_mood}。转一下，把决定权交给快乐。</p>
<div class="card" style="text-align:center">
  <div id="wbox"><canvas id="w" width="320" height="320"></canvas></div>
  <button class="btn" type="button" onclick="spin()">🎲 立刻转一发</button>
  <div id="res" style="margin-top:12px;font-size:18px;font-weight:700;color:var(--gold-hi)"></div>
</div></div>
<script>
const items={items_json},cv=document.getElementById('w'),ctx=cv.getContext('2d');let ang=0,spinning=false;
const cols=['#1c2233','#262d42','#171d2b','#2e354b'];
function draw(){{const r=148,cx=160,cy=160,arc=(Math.PI*2)/items.length;ctx.clearRect(0,0,320,320);items.forEach((txt,i)=>{{const a=ang+i*arc;ctx.beginPath();ctx.moveTo(cx,cy);ctx.arc(cx,cy,r,a,a+arc);ctx.closePath();ctx.fillStyle=cols[i%cols.length];ctx.fill();ctx.strokeStyle='rgba(200,162,74,0.65)';ctx.stroke();ctx.save();ctx.translate(cx,cy);ctx.rotate(a+arc/2);ctx.textAlign='right';ctx.fillStyle='#f2d89b';ctx.font='12px sans-serif';ctx.fillText(txt.slice(0,9),r-12,4);ctx.restore()}});ctx.beginPath();ctx.moveTo(314,160);ctx.lineTo(294,148);ctx.lineTo(294,172);ctx.closePath();ctx.fillStyle='#f2d89b';ctx.fill()}}
function spin(){{if(spinning)return;spinning=true;let vel=0.35+Math.random()*0.25;const go=()=>{{ang+=vel;vel*=0.978;draw();if(vel>0.004)requestAnimationFrame(go);else{{spinning=false;const arc=(Math.PI*2)/items.length,norm=((Math.PI*2)-(ang%(Math.PI*2)))%(Math.PI*2),idx=Math.floor(norm/arc)%items.length;document.getElementById('res').textContent='✨ 就决定是：'+items[idx]}}}};go()}}
draw();
</script></body></html>"""
    p7 = out_dir / "joy_wheel.html"
    modules.append({"id": 7, "pain_joy": "惊喜感与消除选择疲劳", "name": "小确幸幸运转盘", "github_ref": "CrazyTim/spin-wheel", "github_url": "https://github.com/CrazyTim/spin-wheel", "file": p7.name, "path": str(p7), "bytes": _write_text(p7, m7), "summary": f"内置 {len(items)} 项「{mood_name}」定制奖励 + 物理减速动画"})

    # 8. Zero-Inbox Task Shredder (super-productivity/super-productivity)
    m8 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>一键清零减负清单 · 璇玑 Atelier</title><style>{css}
.item{{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;margin:8px 0;border-radius:10px;border:1px solid var(--hair);background:#0d111a;transition:all .28s ease}}
.item.done{{opacity:0;transform:translateX(40px) scale(.95)}}
</style></head><body><div class="wrap">
<div class="kicker">ZERO-INBOX RELIEF · INSTANT CONTROL</div>
<h1>划掉即粉碎：清零焦虑减负仪</h1>
<p class="sub">把压在心里的杂事丢进来，完成一件点一下「划掉」，清脆勾音 + 即时归零。</p>
<div class="card">
  <div class="row" style="margin-bottom:10px">
    <input id="inp" type="text" style="flex:1" placeholder="写一件让你烦的小事，回车添加…" onkeydown="if(event.key==='Enter')add()">
    <button class="btn" onclick="add()">加入</button>
    <button class="btn btn-ghost" onclick="clearAll()">一键清零</button>
  </div>
  <div id="list"></div>
  <div class="muted" id="stat" style="margin-top:10px">已粉碎 0 件杂事</div>
</div></div>
<script>
let list=['回复一条拖了很久的消息','整理桌面 3 个多余文件','喝杯水歇 2 分钟'],done=0;
function ping(){{try{{const ac=new(window.AudioContext||window.webkitAudioContext)(),o=ac.createOscillator(),g=ac.createGain();o.type='sine';o.frequency.setValueAtTime(660,ac.currentTime);o.frequency.exponentialRampToValueAtTime(990,ac.currentTime+0.09);g.gain.setValueAtTime(0.09,ac.currentTime);g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+0.18);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+0.2)}}catch(e){{}}}}
function render(){{document.getElementById('list').innerHTML=list.map((t,i)=>'<div class="item" id="it'+i+'"><span>'+t+'</span><button class="btn" style="padding:5px 10px;font-size:12px" onclick="kill('+i+')">✓ 划掉</button></div>').join('')||'<div class="muted" style="text-align:center;padding:18px">🎉 全部清零！此刻轻松无比</div>';stat.textContent='已粉碎 '+done+' 件杂事'}}
function add(){{const v=inp.value.trim();if(!v)return;list.unshift(v);inp.value='';render()}}
function kill(i){{ping();const el=document.getElementById('it'+i);if(el)el.classList.add('done');done++;setTimeout(()=>{{list.splice(i,1);render()}},260)}}
function clearAll(){{if(!list.length)return;ping();done+=list.length;list=[];render()}}
render();
</script></body></html>"""
    p8 = out_dir / "zero_inbox_deck.html"
    modules.append({"id": 8, "pain_joy": "掌控感与一键清零爽感", "name": "划掉即粉碎减负清单", "github_ref": "super-productivity/super-productivity", "github_url": "https://github.com/super-productivity/super-productivity", "file": p8.name, "path": str(p8), "bytes": _write_text(p8, m8), "summary": "清脆完成音效 + 滑出消散动画 + 一键清零 Zero Inbox"})

    # 9. Soundscape Presets & Quick Joy Menu (codybrom/blankie)
    presets = {
        "schema": f"{SCHEMA_VERSION}.sound_presets",
        "mood": mood_name,
        "theme": theme_id,
        "theme_label": THEME_LABELS[theme_id],
        "recipes": [
            {"name": "深度写作", "rain": 0.35, "pink": 0.45, "brown": 0.15, "drone": 0.12, "duration_min": 50},
            {"name": "午后回血", "rain": 0.15, "pink": 0.55, "brown": 0.40, "drone": 0.08, "duration_min": 20},
            {"name": "深夜降压", "rain": 0.25, "pink": 0.30, "brown": 0.60, "drone": 0.06, "duration_min": 30},
            {"name": "灵感暴走", "rain": 0.40, "pink": 0.20, "brown": 0.10, "drone": 0.20, "duration_min": 25},
        ],
    }
    quick_md = f"# {mood_name} · 3 分钟回血菜单\n\n1. 打开 `ambient_mixer.html` 点「午后回血」。\n2. 打开 `breath_reset.html` 跟练 3 轮 4-7-8。\n3. 打开 `joy_wheel.html` 抽一个小奖励。\n4. 打开 `confetti_burst.html` 给自己连点 3 次庆祝。\n"
    p9_json = out_dir / "sound_presets.json"
    p9_md = out_dir / "quick_joy_menu.md"
    b9 = _write_text(p9_json, json.dumps(presets, ensure_ascii=False, indent=2)) + _write_text(p9_md, quick_md)
    modules.append({"id": 9, "pain_joy": "一键套用低决策成本配方", "name": "4 组科学声景配方包", "github_ref": "codybrom/blankie", "github_url": "https://github.com/codybrom/blankie", "file": p9_json.name, "path": str(p9_json), "bytes": b9, "summary": "深度写作 / 午后回血 / 深夜降压 / 灵感暴走 4 套配方"})

    # 10. Shareable Daily Win Badge Card (social_pop + Canvas PNG export)
    m10 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>今日高光战报卡 · 鲜活社交版</title><style>{social_css}
.badge-card{{text-align:center;padding:36px 26px;border-radius:20px;border:2px solid var(--hair);background:linear-gradient(155deg,#fff8f3,#ffe7dc)}}
.medal{{font-size:50px;margin-bottom:8px}}
</style></head><body><div class="wrap">
<div class="kicker">SOCIAL SHARE CARD · 一键保存发朋友圈/小红书</div>
<h1>今日高光战报卡</h1>
<p class="sub">改好一句话，点击「保存为 PNG 图片」即可直接发出去分享喜悦。</p>
<div class="row" style="margin-bottom:14px">
  <input id="win" type="text" style="flex:1" value="{esc_note}" oninput="out.textContent=this.value">
  <button class="btn" type="button" onclick="savePng()">⬇ 保存为 PNG 图片</button>
</div>
<div class="badge-card">
  <div class="medal">🎉</div>
  <div class="kicker">TODAY'S WIN · {date.today().isoformat()}</div>
  <h2 id="out" style="color:var(--ink);margin:12px 0;font-size:24px">{esc_note}</h2>
  <div class="muted">此刻状态：{esc_mood} · 给自己点个赞</div>
</div></div>
<script>
function savePng(){{
  const text=document.getElementById('win').value||'今天也很棒';
  const cv=document.createElement('canvas');cv.width=1080;cv.height=1080;const ctx=cv.getContext('2d');
  const g=ctx.createLinearGradient(0,0,1080,1080);g.addColorStop(0,'#fff6ef');g.addColorStop(1,'#ffdcd0');
  ctx.fillStyle=g;ctx.fillRect(0,0,1080,1080);
  ctx.strokeStyle='#ef5b47';ctx.lineWidth=10;ctx.strokeRect(48,48,984,984);
  ctx.textAlign='center';ctx.fillStyle='#ef5b47';ctx.font='700 32px sans-serif';
  ctx.fillText('TODAY WIN · {date.today().isoformat()}',540,210);
  ctx.font='120px sans-serif';ctx.fillText('🎉',540,380);
  ctx.fillStyle='#1f1b2e';ctx.font='700 54px sans-serif';
  const line=text.slice(0,18);ctx.fillText(line,540,560);
  if(text.length>18)ctx.fillText(text.slice(18,36),540,636);
  ctx.fillStyle='#615a72';ctx.font='30px sans-serif';ctx.fillText('状态：{esc_mood} · 由 Muse 生成',540,860);
  const a=document.createElement('a');a.download='today-win.png';a.href=cv.toDataURL('image/png');a.click();
}}
</script></body></html>"""
    p10 = out_dir / "win_card.html"
    modules.append({"id": 10, "pain_joy": "成就感与记忆留痕", "name": "今日高光勋章卡", "github_ref": "tsparticles/tsparticles", "github_url": "https://github.com/tsparticles/tsparticles", "file": p10.name, "path": str(p10), "bytes": _write_text(p10, m10), "summary": "实时编辑文字生成黑金可截图高光荣誉勋章卡"})

    manifest = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "mood": mood_name,
        "theme": theme_id,
        "theme_label": THEME_LABELS[theme_id],
        "output_dir": str(out_dir),
        "module_count": len(modules),
        "total_bytes": sum(m["bytes"] for m in modules),
        "modules": modules,
    }
    mp = out_dir / "MANIFEST.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    zip_path = out_dir / f"joy_boost_suite_{slug}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(out_dir.iterdir()):
            if fp.is_file() and fp.suffix != ".zip":
                zf.write(fp, arcname=fp.name)

    manifest["manifest_path"] = str(mp)
    manifest["zip_path"] = str(zip_path)
    manifest["zip_bytes"] = zip_path.stat().st_size
    return manifest
