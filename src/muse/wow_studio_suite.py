"""「一念造界 · 交互宝藏舱」 — One-Word Universe Forge.

Zero third-party dependencies. Takes ANY single topic/word/idea and forges a
complete, interconnected 9-artifact offline interactive universe wrapped in a
cinematic obsidian-gold launch cockpit (``index.html``) plus ``MANIFEST.json``
and a downloadable ZIP archive under ``data/wow_universes/<run_id>/``.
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

SCHEMA_VERSION = "muse.wow_studio_suite.v1"

_ATELIER_CSS = """
:root{--bg:#07090e;--panel:#10141f;--hair:rgba(212,175,55,.28);--gold:#c8a24a;--gold-hi:#f4dc9e;--ivory:#f0eae0;--muted:#939dad;--ok:#59c08e}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:radial-gradient(circle at 20% 0%,#182033 0%,var(--bg) 55%);color:var(--ivory);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.55}
.wrap{max-width:960px;margin:0 auto;padding:24px 20px 44px}
.kicker{font-size:11px;letter-spacing:.22em;color:var(--gold);text-transform:uppercase}
h1{font-size:28px;margin:6px 0;color:var(--gold-hi)}
.sub{color:var(--muted);font-size:13.5px;margin:0 0 18px}
.card{background:linear-gradient(165deg,rgba(18,23,35,.94),rgba(9,12,19,.96));border:1px solid var(--hair);border-radius:16px;padding:18px;box-shadow:0 16px 44px rgba(0,0,0,.42)}
.btn{display:inline-flex;align-items:center;gap:6px;padding:8px 15px;border-radius:9px;border:1px solid rgba(218,176,84,.65);background:linear-gradient(180deg,rgba(200,162,74,.28),rgba(140,108,36,.16));color:var(--gold-hi);font-weight:600;font-size:13px;cursor:pointer;text-decoration:none}
.btn:hover{background:linear-gradient(180deg,rgba(218,176,84,.4),rgba(155,120,42,.24))}
.btn-ghost{background:transparent;border-color:rgba(255,255,255,.16);color:var(--ivory)}
.muted{color:var(--muted);font-size:12.5px}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
"""


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "-", text.strip()).strip("-")
    return cleaned[:24] or "universe"


def _write_text(path: Path, content: str) -> int:
    path.write_text(content, encoding="utf-8")
    return path.stat().st_size


def build_wow_universe(
    workspace_root: str | Path,
    *,
    topic: str = "AI Agent",
    goal: str = "从零构建震撼级认知与作品",
    theme: str = "trust_light",
) -> dict[str, Any]:
    """Forge a 9-module interactive universe + cockpit ``index.html`` + ZIP."""
    theme_id = normalize_theme(theme, default="trust_light")
    css = get_theme_css(theme_id)
    t_raw = str(topic or "AI Agent").strip() or "AI Agent"
    g_raw = str(goal or "从零构建震撼级认知与作品").strip() or "从零构建震撼级认知与作品"
    esc_t = html.escape(t_raw)
    esc_g = html.escape(g_raw)
    js_t = json.dumps(t_raw, ensure_ascii=False)

    run_id = f"wow-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    slug = _safe_slug(t_raw)
    out_dir = Path(workspace_root).resolve() / "data" / "wow_universes" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    modules: list[dict[str, Any]] = []

    # 1. 3D Galaxy Force Knowledge Graph (vasturiano/3d-force-graph & mrdoob/three.js)
    nodes = [
        {"id": 0, "name": t_raw, "group": "核心引擎", "desc": f"整个宇宙的引力中心：{t_raw}。所有概念、案例与行动都围绕它运转。"},
        {"id": 1, "name": "第一性原理", "group": "底层认知", "desc": f"剥离表象，直击「{t_raw}」最不可再拆的核心规律。"},
        {"id": 2, "name": "高频痛点", "group": "需求锚点", "desc": f"找到人们围绕「{t_raw}」最焦急、愿意立刻行动的问题。"},
        {"id": 3, "name": "最小原型", "group": "实操验证", "desc": f"用 24 小时做出一个能点、能看、能验证的「{t_raw}」最小作品。"},
        {"id": 4, "name": "爆款叙事", "group": "传播势能", "desc": f"把「{t_raw}」翻译成普通人 3 秒就能懂的反常识钩子。"},
        {"id": 5, "name": "自动化流水线", "group": "杠杆放大", "desc": f"把重复动作交给脚本与 Agent，让「{t_raw}」持续产出复利。"},
        {"id": 6, "name": "商业闭环", "group": "价值变现", "desc": f"设计从免费钩子到标准工具包再到高客单服务的阶梯。"},
        {"id": 7, "name": "数据复盘", "group": "进化飞轮", "desc": f"追踪真实反馈信号，每周迭代一次「{t_raw}」策略。"},
    ]
    nodes_json = json.dumps(nodes, ensure_ascii=False)
    m1 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 3D 星系知识力场</title><style>{css}
body{{overflow:hidden}}
canvas#g{{position:fixed;inset:0;width:100vw;height:100vh;cursor:grab}}
.hud{{position:fixed;left:18px;top:16px;pointer-events:none}}
.inspector{{position:fixed;right:18px;bottom:18px;width:min(320px,90vw);padding:14px 16px;border-radius:14px;border:1px solid var(--hair);background:rgba(10,13,20,.88);backdrop-filter:blur(10px)}}
</style></head><body><canvas id="g"></canvas>
<div class="hud"><div class="kicker">3D KNOWLEDGE GALAXY</div><h1 style="font-size:20px;margin:2px 0">{esc_t}</h1><div class="muted">拖拽旋转星系 · 点击任意星球查看核心洞察</div></div>
<div class="inspector" id="insp"><div class="kicker">核心引擎</div><strong style="color:var(--gold-hi);font-size:16px">{esc_t}</strong><p class="muted" style="margin:6px 0 0">点击画面中任意发光星球，切换查看它与「{esc_t}」的引力关联。</p></div>
<script>
const data={nodes_json},cv=document.getElementById('g'),ctx=cv.getContext('2d');
let ry=0.3,rx=0.2,drag=false,lx=0,ly=0,proj=[];
function sz(){{cv.width=innerWidth;cv.height=innerHeight}}sz();addEventListener('resize',sz);
const pos=data.map((n,i)=>i===0?{{x:0,y:0,z:0}}:{{x:Math.cos(i*Math.PI*2/7)*210,y:Math.sin(i*1.9)*110,z:Math.sin(i*Math.PI*2/7)*210}});
const stars=Array.from({{length:120}},()=>({{x:Math.random()*2-1,y:Math.random()*2-1,s:Math.random()*1.6+0.4}}));
cv.onpointerdown=e=>{{drag=true;lx=e.clientX;ly=e.clientY}};
addEventListener('pointerup',()=>drag=false);
addEventListener('pointermove',e=>{{if(!drag)return;ry+=(e.clientX-lx)*0.008;rx+=(e.clientY-ly)*0.006;lx=e.clientX;ly=e.clientY}});
cv.onclick=e=>{{const hit=proj.find(p=>Math.hypot(p.sx-e.clientX,p.sy-e.clientY)<p.r+10);if(hit){{document.getElementById('insp').innerHTML='<div class="kicker">'+hit.n.group+'</div><strong style="color:var(--gold-hi);font-size:16px">'+hit.n.name+'</strong><p class="muted" style="margin:6px 0 0">'+hit.n.desc+'</p>'}}}};
function draw(){{if(!drag)ry+=0.0028;ctx.fillStyle='#07090e';ctx.fillRect(0,0,cv.width,cv.height);
stars.forEach(st=>{{ctx.fillStyle='rgba(244,220,158,0.22)';ctx.fillRect((st.x*0.5+0.5)*cv.width,(st.y*0.5+0.5)*cv.height,st.s,st.s)}});
const cx=cv.width/2,cy=cv.height/2;
proj=data.map((n,i)=>{{let{{x,y,z}}=pos[i];const cz=Math.cos(ry)*z-Math.sin(ry)*x,cx1=Math.sin(ry)*z+Math.cos(ry)*x;const cy1=Math.cos(rx)*y-Math.sin(rx)*cz,cz1=Math.sin(rx)*y+Math.cos(rx)*cz;const k=540/(540+cz1);return{{n,i,sx:cx+cx1*k,sy:cy+cy1*k,r:(i===0?28:15)*k,z:cz1}}}});
ctx.strokeStyle='rgba(200,162,74,0.26)';proj.forEach(p=>{{if(p.i===0)return;ctx.beginPath();ctx.moveTo(proj[0].sx,proj[0].sy);ctx.lineTo(p.sx,p.sy);ctx.stroke()}});
proj.sort((a,b)=>b.z-a.z).forEach(p=>{{const gr=ctx.createRadialGradient(p.sx,p.sy,2,p.sx,p.sy,p.r*1.8);gr.addColorStop(0,p.i===0?'#f4dc9e':'#c8a24a');gr.addColorStop(1,'rgba(200,162,74,0)');ctx.fillStyle=gr;ctx.beginPath();ctx.arc(p.sx,p.sy,p.r*1.8,0,Math.PI*2);ctx.fill();ctx.fillStyle='#0c1018';ctx.strokeStyle='#f4dc9e';ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(p.sx,p.sy,p.r*0.65,0,Math.PI*2);ctx.fill();ctx.stroke();ctx.fillStyle='#f0eae0';ctx.font='600 12px sans-serif';ctx.textAlign='center';ctx.fillText(p.n.name,p.sx,p.sy+p.r+12)}});
requestAnimationFrame(draw)}}draw();
</script></body></html>"""
    p1 = out_dir / "galaxy_3d.html"
    modules.append({"id": 1, "name": "3D 星系知识力场图", "github_ref": "vasturiano/3d-force-graph & mrdoob/three.js", "github_url": "https://github.com/vasturiano/3d-force-graph", "file": p1.name, "path": str(p1), "bytes": _write_text(p1, m1), "summary": "可拖拽旋转的 3D 透视轨道星系，点击星球查看洞察"})

    # 2. Cinematic Presentation Deck (hakimel/reveal.js & slidevjs/slidev)
    slides = [
        ("PROLOGUE", t_raw, f"目标：{g_raw} · 一念造界生成"),
        ("01 / 洞察", "为什么这件事值得重做？", f"大多数人对「{t_raw}」停留在信息收集，真正拉开差距的是结构化原型与持续反馈。"),
        ("02 / 核心引擎", "拆解成 3 层杠杆", "底层规律（看透本质） × 交互原型（快速验证） × 自动化流水线（规模放大）。"),
        ("03 / 破局路径", "24 小时极速启动", "选定 1 个高频痛点 → 做出可点演示版 → 拿到前 5 条真实反馈 → 立刻迭代。"),
        ("04 / 商业与势能", "把作品变成复利资产", "用免费体验建立信任，用标准化工具包承接转化，用深度服务验证高价值。"),
        ("FINALE", "现在就开始第一步", f"打开总控台任意模块，把「{t_raw}」从想法变成真实世界里的产物。"),
    ]
    slides_json = json.dumps(slides, ensure_ascii=False)
    m2 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 电影级演讲 Deck</title><style>{css}
body{{display:grid;place-items:center;padding:20px}}
.stage{{width:min(880px,96vw);min-height:460px;padding:48px 44px;border-radius:20px;border:1px solid var(--hair);background:linear-gradient(155deg,rgba(20,26,40,.96),rgba(8,11,18,.98));display:flex;flex-direction:column;justify-content:center;gap:14px;position:relative;overflow:hidden}}
.bar{{position:absolute;left:0;bottom:0;height:4px;background:linear-gradient(90deg,var(--gold),var(--gold-hi));transition:width .3s ease}}
</style></head><body><div class="stage">
<div class="kicker" id="sk"></div><h1 id="st" style="font-size:38px;margin:0"></h1><p id="sb" style="font-size:18px;color:var(--ivory);max-width:660px;line-height:1.7"></p>
<div class="row" style="margin-top:24px"><button class="btn btn-ghost" onclick="go(-1)">← 上一页</button><button class="btn" onclick="go(1)">下一页 →</button><span class="muted" id="pg"></span></div>
<div class="bar" id="bar"></div></div>
<script>
const S={slides_json};let i=0;
function r(){{const[k,t,b]=S[i];sk.textContent=k;st.textContent=t;sb.textContent=b;pg.textContent=(i+1)+' / '+S.length;bar.style.width=((i+1)/S.length*100)+'%'}}
function go(d){{i=Math.max(0,Math.min(S.length-1,i+d));r()}}
addEventListener('keydown',e=>{{if(e.key==='ArrowRight'||e.key===' ')go(1);if(e.key==='ArrowLeft')go(-1)}});r();
</script></body></html>"""
    p2 = out_dir / "pitch_deck.html"
    modules.append({"id": 2, "name": "电影级交互演讲 Deck", "github_ref": "hakimel/reveal.js & slidevjs/slidev", "github_url": "https://github.com/hakimel/reveal.js/", "file": p2.name, "path": str(p2), "bytes": _write_text(p2, m2), "summary": "6 页暗金剧场幻灯片，键盘 ←/→/Space 翻页"})

    # 3. Collapsible Mindmap (markmap/markmap)
    m3 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 交互式思维导图</title><style>{css}
ul{{list-style:none;padding-left:22px;border-left:1px solid var(--hair);margin:6px 0}}
li{{margin:8px 0}}
details>summary{{cursor:pointer;padding:6px 12px;border-radius:8px;border:1px solid var(--hair);background:rgba(16,20,31,.86);color:var(--gold-hi);font-weight:600;display:inline-block}}
.leaf{{padding:5px 11px;border-radius:7px;background:rgba(255,255,255,.04);color:var(--ivory);display:inline-block;font-size:13px}}
</style></head><body><div class="wrap">
<div class="kicker">INTERACTIVE MINDMAP · MARKMAP PATTERN</div>
<h1>{esc_t} · 可折叠全景思维导图</h1>
<div class="row" style="margin-bottom:14px"><button class="btn" onclick="document.querySelectorAll('details').forEach(d=>d.open=true)">全部展开</button><button class="btn btn-ghost" onclick="document.querySelectorAll('details').forEach(d=>d.open=false)">全部折叠</button></div>
<div class="card"><details open><summary>🌌 {esc_t}</summary><ul>
  <li><details open><summary>1. 认知底座</summary><ul><li><span class="leaf">第一性原理与核心边界</span></li><li><span class="leaf">常见误区与反直觉真相</span></li></ul></details></li>
  <li><details open><summary>2. 关键行动</summary><ul><li><span class="leaf">24h 最小可验证原型</span></li><li><span class="leaf">收集 5 条真实外部反馈</span></li></ul></details></li>
  <li><details open><summary>3. 放大与杠杆</summary><ul><li><span class="leaf">模板化与 SOP 沉淀</span></li><li><span class="leaf">脚本 / Agent 自动化流水线</span></li></ul></details></li>
  <li><details><summary>4. 价值闭环</summary><ul><li><span class="leaf">L1 免费体验钩子</span></li><li><span class="leaf">L2 标准数字产品</span></li><li><span class="leaf">L3 高价值定制服务</span></li></ul></details></li>
</ul></details></div></div></body></html>"""
    p3 = out_dir / "mindmap.html"
    modules.append({"id": 3, "name": "可折叠交互思维导图", "github_ref": "markmap/markmap", "github_url": "https://github.com/markmap/markmap", "file": p3.name, "path": str(p3), "bytes": _write_text(p3, m3), "summary": "支持一键全部展开/折叠的四维主题导图"})

    # 4. Sketch Whiteboard Canvas (excalidraw/excalidraw)
    m4 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 黑金灵感白板</title><style>{css}
#wb{{display:block;width:100%;height:420px;border-radius:14px;border:1px solid var(--hair);background:#0c1018;cursor:crosshair}}
</style></head><body><div class="wrap">
<div class="kicker">WHITEBOARD CANVAS · EXCALIDRAW PATTERN</div>
<h1>{esc_t} · 自由草图灵感白板</h1>
<div class="row" style="margin-bottom:10px">
  <button class="btn" onclick="col='#f4dc9e';w=3">金笔</button>
  <button class="btn btn-ghost" onclick="col='#ece6d9';w=3">白笔</button>
  <button class="btn btn-ghost" onclick="col='#59c08e';w=3">翠绿</button>
  <button class="btn btn-ghost" onclick="ctx.clearRect(0,0,wb.width,wb.height)">清空</button>
  <button class="btn" onclick="dl()">导出 PNG</button>
</div>
<canvas id="wb" width="920" height="420"></canvas></div>
<script>
const wb=document.getElementById('wb'),ctx=wb.getContext('2d');let down=false,col='#f4dc9e',w=3;
function pt(e){{const r=wb.getBoundingClientRect();return[(e.clientX-r.left)*(wb.width/r.width),(e.clientY-r.top)*(wb.height/r.height)]}}
wb.onpointerdown=e=>{{down=true;const[x,y]=pt(e);ctx.beginPath();ctx.moveTo(x,y)}};
addEventListener('pointerup',()=>down=false);
wb.onpointermove=e=>{{if(!down)return;const[x,y]=pt(e);ctx.strokeStyle=col;ctx.lineWidth=w;ctx.lineCap='round';ctx.lineTo(x,y);ctx.stroke()}};
function dl(){{const a=document.createElement('a');a.download='sketch.png';a.href=wb.toDataURL();a.click()}}
</script></body></html>"""
    p4 = out_dir / "whiteboard.html"
    modules.append({"id": 4, "name": "黑金手绘灵感白板", "github_ref": "excalidraw/excalidraw", "github_url": "https://github.com/excalidraw/excalidraw", "file": p4.name, "path": str(p4), "bytes": _write_text(p4, m4), "summary": "多色画笔自由草图 + 一键导出 PNG"})

    # 5. Interactive Timeline (NUKnightLab/TimelineJS3)
    steps = [
        ("PHASE 01", "点燃灵感", f"锁定「{t_raw}」最核心的 1 个真实需求切口。"),
        ("PHASE 02", "快速成稿", "把导图与演讲 Deck 串成可展示的 1 页方案。"),
        ("PHASE 03", "原型验证", "做出能交互的演示版本，拿到首批真实反馈。"),
        ("PHASE 04", "杠杆放大", "接入自动化蓝图，减少 80% 重复体力活。"),
        ("PHASE 05", "复利沉淀", "归档为可复用资产包，进入长期迭代飞轮。"),
    ]
    steps_json = json.dumps(steps, ensure_ascii=False)
    m5 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 故事时间轴</title><style>{css}
.tl{{display:flex;gap:10px;overflow-x:auto;padding-bottom:10px}}
.nd{{min-width:150px;padding:12px;border-radius:12px;border:1px solid var(--hair);background:var(--panel);cursor:pointer;text-align:left;color:var(--ivory)}}
.nd.act{{border-color:var(--gold-hi);background:rgba(200,162,74,.18)}}
</style></head><body><div class="wrap">
<div class="kicker">STORY TIMELINE · TIMELINEJS PATTERN</div>
<h1>{esc_t} · 五阶段演进时间轴</h1>
<div class="tl" id="tl"></div>
<div class="card" id="det" style="margin-top:14px"></div></div>
<script>
const S={steps_json};let act=0;
function r(){{tl.innerHTML=S.map((s,i)=>'<button class="nd '+(i===act?'act':'')+'" onclick="act='+i+';r()"><div class="kicker">'+s[0]+'</div><strong>'+s[1]+'</strong></button>').join('');det.innerHTML='<div class="kicker">'+S[act][0]+'</div><h2 style="margin:6px 0;color:var(--gold-hi)">'+S[act][1]+'</h2><p style="margin:0">'+S[act][2]+'</p>'}}r();
</script></body></html>"""
    p5 = out_dir / "timeline.html"
    modules.append({"id": 5, "name": "五阶段交互故事时间轴", "github_ref": "NUKnightLab/TimelineJS3", "github_url": "https://github.com/NUKnightLab/TImelineJS3", "file": p5.name, "path": str(p5), "bytes": _write_text(p5, m5), "summary": "横向演进节点切换，点击即展开阶段任务说明"})

    # 6. Dynamic Radar Dashboard (apache/echarts & d3/d3)
    m6 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 六维潜力雷达仪表盘</title><style>{css}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;align-items:center}}
</style></head><body><div class="wrap">
<div class="kicker">DYNAMIC RADAR DASHBOARD · ECHARTS / D3 PATTERN</div>
<h1>{esc_t} · 实时六维潜力雷达图</h1>
<div class="card grid">
  <canvas id="rc" width="340" height="340" style="max-width:100%;margin:auto"></canvas>
  <div id="sl"></div>
</div></div>
<script>
const dims=['需求刚性','上手速度','差异化','传播势能','自动化度','变现天花板'],vals=[78,84,72,80,86,74];
const cv=document.getElementById('rc'),ctx=cv.getContext('2d');
sl.innerHTML=dims.map((d,i)=>'<div style="margin:8px 0"><div class="row" style="justify-content:space-between"><span>'+d+'</span><strong id="v'+i+'">'+vals[i]+'</strong></div><input type="range" min="10" max="100" value="'+vals[i]+'" style="width:100%;accent-color:#c8a24a" oninput="vals['+i+']=+this.value;v'+i+'.textContent=this.value;draw()"></div>').join('');
function draw(){{ctx.clearRect(0,0,340,340);const cx=170,cy=170,R=120,n=dims.length;
[0.33,0.66,1].forEach(k=>{{ctx.beginPath();for(let i=0;i<n;i++){{const a=-Math.PI/2+i*Math.PI*2/n,x=cx+Math.cos(a)*R*k,y=cy+Math.sin(a)*R*k;i?ctx.lineTo(x,y):ctx.moveTo(x,y)}}ctx.closePath();ctx.strokeStyle='rgba(200,162,74,0.22)';ctx.stroke()}});
ctx.beginPath();for(let i=0;i<n;i++){{const a=-Math.PI/2+i*Math.PI*2/n,r=R*(vals[i]/100),x=cx+Math.cos(a)*r,y=cy+Math.sin(a)*r;i?ctx.lineTo(x,y):ctx.moveTo(x,y)}}ctx.closePath();ctx.fillStyle='rgba(200,162,74,0.28)';ctx.fill();ctx.strokeStyle='#f4dc9e';ctx.lineWidth=2;ctx.stroke();
ctx.fillStyle='#f0eae0';ctx.font='12px sans-serif';ctx.textAlign='center';for(let i=0;i<n;i++){{const a=-Math.PI/2+i*Math.PI*2/n;ctx.fillText(dims[i],cx+Math.cos(a)*(R+24),cy+Math.sin(a)*(R+24)+4)}}}}
draw();
</script></body></html>"""
    p6 = out_dir / "radar_dashboard.html"
    modules.append({"id": 6, "name": "六维潜力雷达仪表盘", "github_ref": "apache/echarts & d3/d3", "github_url": "https://github.com/apache/echarts", "file": p6.name, "path": str(p6), "bytes": _write_text(p6, m6), "summary": "拖动 6 维评分滑块，实时重绘黑金雷达图"})

    # 7. Automation Pipeline Blueprint (mermaid-js/mermaid & n8n-io/n8n)
    mmd = f"""flowchart LR
  A["输入主题: {t_raw}"] --> B["痛点拆解 & 选题"]
  B --> C["生成原型 / 内容包"]
  C --> D["多渠道分发引流"]
  D --> E["真实反馈 & 复盘飞轮"]
  E --> B
"""
    m7 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 自动化流水线蓝图</title><style>{css}
.pipe{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:14px 0}}
.box{{padding:10px 14px;border-radius:10px;border:1px solid var(--gold);background:rgba(200,162,74,.12);font-weight:600}}
pre{{background:#0b0e16;border:1px solid var(--hair);border-radius:10px;padding:12px;overflow-x:auto;color:var(--gold-hi)}}
</style></head><body><div class="wrap">
<div class="kicker">AUTOMATION BLUEPRINT · MERMAID &amp; N8N PATTERN</div>
<h1>{esc_t} · 端到端自动化闭环蓝图</h1>
<div class="card">
  <div class="pipe"><span class="box">① 输入：{esc_t}</span><span>→</span><span class="box">② 痛点拆解</span><span>→</span><span class="box">③ 原型生成</span><span>→</span><span class="box">④ 多渠道分发</span><span>→</span><span class="box">⑤ 数据复盘飞轮</span></div>
  <pre id="code">{html.escape(mmd)}</pre>
  <button class="btn" onclick="navigator.clipboard?.writeText(code.textContent);this.textContent='✓ 已复制 Mermaid'">复制 Mermaid 源码</button>
</div></div></body></html>"""
    p7_html = out_dir / "automation_blueprint.html"
    p7_mmd = out_dir / "workflow.mmd"
    b7 = _write_text(p7_html, m7) + _write_text(p7_mmd, mmd)
    modules.append({"id": 7, "name": "自动化流水线蓝图", "github_ref": "mermaid-js/mermaid & n8n-io/n8n", "github_url": "https://github.com/n8n-io/n8n", "file": p7_html.name, "path": str(p7_html), "bytes": b7, "summary": "可视化 5 步飞轮节点 + 一键复制 Mermaid 源码"})

    # 8. Interactive Quiz Arena
    m8 = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 互动闯关测验沙盒</title><style>{css}</style></head><body><div class="wrap">
<div class="kicker">INTERACTIVE QUIZ ARENA</div>
<h1>{esc_t} · 三关快速校准挑战</h1>
<div class="card" id="qbox"></div></div>
<script>
const T={js_t};
const Q=[
  {{q:'启动「'+T+'」最稳的第一步是？',opts:['花一个月完美规划','24 小时做最小可验证原型','直接砸大钱投放'],a:1}},
  {{q:'判断「'+T+'」值不值得放大，最看重？',opts:['自己觉得很酷','真实外部反馈与复购/收藏信号','别人都在做'],a:1}},
  {{q:'想把「'+T+'」变成长期复利，关键动作是？',opts:['每次从头手搓','沉淀 SOP、模板与自动化脚本','只发一次看运气'],a:1}}
];
let i=0,sc=0;
function r(){{if(i>=Q.length){{qbox.innerHTML='<h2 style="color:var(--gold-hi)">🏆 通关完成！得分 '+sc+' / '+Q.length+'</h2><p class="muted">认知已校准，回到星舰指挥舱即可开干。</p>';return}}
const cur=Q[i];qbox.innerHTML='<div class="kicker">STAGE '+(i+1)+' / '+Q.length+'</div><h2 style="margin:8px 0 14px">'+cur.q+'</h2><div style="display:grid;gap:8px">'+cur.opts.map((o,idx)=>'<button class="btn btn-ghost" style="justify-content:flex-start" onclick="ans('+idx+')">'+o+'</button>').join('')+'</div>'}}
function ans(idx){{if(idx===Q[i].a)sc++;i++;r()}}r();
</script></body></html>"""
    p8 = out_dir / "quiz_arena.html"
    modules.append({"id": 8, "name": "互动闯关测验沙盒", "github_ref": "muse/interactive-quiz", "github_url": "https://github.com/hakimel/reveal.js/", "file": p8.name, "path": str(p8), "bytes": _write_text(p8, m8), "summary": "3 关认知校准挑战，实时评分通关"})

    # 9. Collectible Obsidian-Gold SVG Poster
    svg_poster = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1000" width="800" height="1000">
<defs><radialGradient id="bg" cx="50%" cy="22%" r="75%"><stop offset="0%" stop-color="#1b2338"/><stop offset="100%" stop-color="#07090e"/></radialGradient></defs>
<rect width="800" height="1000" fill="url(#bg)"/>
<circle cx="400" cy="360" r="210" fill="none" stroke="#c8a24a" stroke-opacity="0.35" stroke-width="1.5"/>
<circle cx="400" cy="360" r="145" fill="none" stroke="#f4dc9e" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="6 8"/>
<circle cx="400" cy="360" r="14" fill="#f4dc9e"/>
<text x="400" y="96" fill="#c8a24a" font-family="sans-serif" font-size="16" letter-spacing="6" text-anchor="middle">ONE-WORD UNIVERSE · 璇玑 ATELIER</text>
<text x="400" y="690" fill="#f4dc9e" font-family="sans-serif" font-size="52" font-weight="700" text-anchor="middle">{esc_t[:14]}</text>
<text x="400" y="742" fill="#939dad" font-family="sans-serif" font-size="20" text-anchor="middle">{esc_g[:26]}</text>
<line x1="220" y1="800" x2="580" y2="800" stroke="#c8a24a" stroke-opacity="0.45"/>
<text x="400" y="852" fill="#c8a24a" font-family="monospace" font-size="14" text-anchor="middle">9 INTERACTIVE ARTIFACTS · {date.today().isoformat()}</text>
</svg>"""
    p9 = out_dir / "poster.svg"
    modules.append({"id": 9, "name": "典藏黑金矢量海报 SVG", "github_ref": "d3/d3", "github_url": "https://github.com/d3/d3", "file": p9.name, "path": str(p9), "bytes": _write_text(p9, svg_poster), "summary": "800×1000 几何黑金主题海报，可无限无损缩放"})

    # 0. Starship Launch Cockpit index.html connecting ALL 9 artifacts
    nav_json = json.dumps([{"id": m["id"], "name": m["name"], "file": m["file"]} for m in modules], ensure_ascii=False)
    cockpit = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_t} · 一念造界总控星舰舱</title><style>
*{{box-sizing:border-box}}body{{margin:0;height:100vh;display:grid;grid-template-columns:250px 1fr;background:#07090e;color:#f0eae0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}}
aside{{background:#0c101a;border-right:1px solid rgba(212,175,55,.26);padding:16px 12px;display:flex;flex-direction:column;gap:8px;overflow-y:auto}}
.kicker{{font-size:10px;letter-spacing:.2em;color:#c8a24a}}
h1{{font-size:18px;margin:2px 0 6px;color:#f4dc9e}}
.nb{{display:flex;gap:8px;align-items:center;padding:9px 10px;border-radius:9px;border:1px solid rgba(255,255,255,.07);background:rgba(255,255,255,.02);color:#e5ded2;cursor:pointer;text-align:left;font-size:12.5px}}
.nb:hover{{border-color:rgba(212,175,55,.45)}}
.nb.act{{border-color:#f4dc9e;background:rgba(200,162,74,.2);color:#f4dc9e;font-weight:600}}
main{{display:grid;grid-template-rows:44px 1fr;height:100vh}}
header{{display:flex;align-items:center;justify-content:space-between;padding:0 16px;border-bottom:1px solid rgba(212,175,55,.2);background:#0a0d15}}
iframe{{width:100%;height:100%;border:0;background:#07090e}}
a.open{{color:#f4dc9e;text-decoration:none;font-size:12px;border:1px solid rgba(212,175,55,.45);padding:4px 10px;border-radius:6px}}
</style></head><body>
<aside><div class="kicker">ONE-WORD UNIVERSE</div><h1>{esc_t}</h1><div style="font-size:11px;color:#939dad;margin-bottom:6px">快捷键 1–9 直达 · ←/→ 切换</div><div id="nav" style="display:grid;gap:6px"></div></aside>
<main><header><span id="ttl" style="font-size:13px;font-weight:600;color:#f4dc9e"></span><a id="ext" class="open" target="_blank" rel="noreferrer">单独新窗口打开 ↗</a></header><iframe id="fr"></iframe></main>
<script>
const M={nav_json};let cur=0;
function pick(i){{cur=Math.max(0,Math.min(M.length-1,i));fr.src='./'+M[cur].file;ttl.textContent='#'+String(M[cur].id).padStart(2,'0')+' '+M[cur].name;ext.href='./'+M[cur].file;nav.innerHTML=M.map((m,k)=>'<button class="nb '+(k===cur?'act':'')+'" onclick="pick('+k+')"><span>'+String(m.id).padStart(2,'0')+'</span><span>'+m.name+'</span></button>').join('')}}
addEventListener('keydown',e=>{{if(e.key>='1'&&e.key<='9')pick(+e.key-1);if(e.key==='ArrowRight')pick(cur+1);if(e.key==='ArrowLeft')pick(cur-1)}});
pick(0);
</script></body></html>"""
    cockpit_path = out_dir / "index.html"
    cockpit_bytes = _write_text(cockpit_path, cockpit)

    manifest = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "topic": t_raw,
        "goal": g_raw,
        "theme": theme_id,
        "theme_label": THEME_LABELS[theme_id],
        "output_dir": str(out_dir),
        "cockpit_path": str(cockpit_path),
        "cockpit_bytes": cockpit_bytes,
        "module_count": len(modules),
        "total_bytes": sum(m["bytes"] for m in modules) + cockpit_bytes,
        "modules": modules,
    }
    mp = out_dir / "MANIFEST.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    zip_path = out_dir / f"wow_universe_{slug}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(out_dir.iterdir()):
            if fp.is_file() and fp.suffix != ".zip":
                zf.write(fp, arcname=fp.name)

    manifest["manifest_path"] = str(mp)
    manifest["zip_path"] = str(zip_path)
    manifest["zip_bytes"] = zip_path.stat().st_size
    return manifest
