"""Instant zero-wait single-tool renderer & recent kit history for Muse.

Serves the 6 high-frequency everyday tools straight from memory (no disk write,
no ZIP packing wait), matched to scenario-appropriate themes from scene_themes.py.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from muse.scene_themes import THEME_LABELS, get_theme_css, normalize_theme

QUICK_TOOL_META: dict[str, dict[str, str]] = {
    "unworry": {
        "title": "一键解忧",
        "kicker": "神奇的按钮",
        "subtitle": "把此刻压在心里的那件事写下来，先松一口气，再拿到一个 2 分钟就能动起来的小办法。",
        "default_theme": "calm_warm",
        "copy_text": "我现在先停下来松一口气，把最烦的那件事拆成一个 2 分钟能完成的小步，其他先放一放。",
    },
    "super_joy": {
        "title": "一键暴爽",
        "kicker": "神奇的按钮",
        "subtitle": "点一下，礼花炸开、和弦响起，再顺手领一个立刻能开心起来的小奖励。",
        "default_theme": "social_pop",
        "copy_text": "刚刚按下「一键暴爽」，今天稳稳又赢了一局，心情瞬间回满！",
    },
    "liftoff": {
        "title": "一键起飞",
        "kicker": "神奇的按钮",
        "subtitle": "写下一个想启动的目标，立刻拿到 5 分钟起步动作、今日里程碑和内置倒计时。",
        "default_theme": "trust_light",
        "copy_text": "今日起飞计划：先花 5 分钟完成最简单的一步，动起来就已经赢了大半！",
    },
    "spark": {
        "title": "一键灵光",
        "kicker": "神奇的按钮",
        "subtitle": "灵感卡壳、越想越死胡同时点一下，借一张侧向思考卡把思路打开。",
        "default_theme": "social_pop",
        "copy_text": "刚刚抽到一张灵光卡：把眼前的问题倒过来想——如果非要 10 分钟做完，最该砍掉哪一半？",
    },
    "rush": {
        "title": "一键开冲",
        "kicker": "神奇的按钮",
        "subtitle": "犯困、磨蹭、没状态时点一下，15 秒反应力点燃大脑，冲完直接干大事。",
        "default_theme": "night_soft",
        "copy_text": "刚完成「一键开冲」热身，状态已经拉满，准备直接拿下今天最难的那件事！",
    },
    "today_meal": {
        "title": "今天吃啥",
        "kicker": "生活小帮手",
        "subtitle": "不用纠结，点一下直接决定这顿吃什么，顺手复制买菜清单。",
        "default_theme": "social_pop",
        "copy_text": "今天吃番茄滑蛋拌饭，备料：鸡蛋 2 个、番茄 2 个、葱花、生抽少许、米饭 1 碗。",
    },
    "eq_reply": {
        "title": "高情商回消息",
        "kicker": "社交省心",
        "subtitle": "拒绝、催进度、接话、婉拒借钱，选一个语气点一下直接复制发微信。",
        "default_theme": "social_pop",
        "copy_text": "谢谢想到我呀，不过这周安排得比较满，怕接了做不好耽误你。下次有合适的时间我一定优先找你！",
    },
    "value_check": {
        "title": "算这东西值不值",
        "kicker": "理性消费",
        "subtitle": "花钱前算算它值你几个小时的命，少踩一次冲动消费坑。",
        "default_theme": "trust_light",
        "copy_text": "月薪 12000 / 月工时 176 小时，时薪约 ¥68.2。买前先问自己：未来 3 个月会用超过 10 次吗？",
    },
    "breath_relax": {
        "title": "我要解压一下",
        "kicker": "情绪回血",
        "subtitle": "跟着光圈慢下来，4 秒吸气、4 秒屏息、4 秒呼气，3 轮就轻松很多。",
        "default_theme": "calm_warm",
        "copy_text": "刚刚停下来做了 3 轮深呼吸，整个人松下来不少，继续稳稳推进下一件事。",
    },
    "moments_copy": {
        "title": "发朋友圈文案",
        "kicker": "表达有面子",
        "subtitle": "不尬聊、不硬广，挑一条顺眼的微调两字直接发出去。",
        "default_theme": "social_pop",
        "copy_text": "最近把一件拖了好久的小事悄悄理顺了，突然觉得生活没那么紧绷。如果你也有卡住的事，先拆成 5 分钟能做完的一小步试试。",
    },
    "daily_review": {
        "title": "今日复盘战报",
        "kicker": "晚间收尾",
        "subtitle": "记下 3 句话就够，不内耗、不焦虑，一键复制发备忘录或朋友圈。",
        "default_theme": "calm_warm",
        "copy_text": "今日 3 句复盘：\n1. 做得不错的小事：稳稳推进了手头最要紧的事\n2. 今天的小收获：先开始比想完美更重要\n3. 明天唯一优先：把最核心的一件事先完成",
    },
}

_BODY_MAP: dict[str, tuple[str, str]] = {
    "unworry": (
        """<div class="card">
  <label class="muted" for="worry">写一句你此刻最烦的事（不上传，只在本机帮你理顺）：</label>
  <textarea id="worry" rows="3" placeholder="比如：怕钱不够花 / 不知道怎么拒绝同事 / 一直拖延不想动 / 心里堵得慌…" style="width:100%;margin:8px 0 10px"></textarea>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px">
    <button class="btn" onclick="solve()">一键解忧</button>
    <button class="btn btn-ghost" onclick="pick('没钱花很焦虑')">钱不够焦虑</button>
    <button class="btn btn-ghost" onclick="pick('不知道怎么拒绝别人')">不好意思拒绝</button>
    <button class="btn btn-ghost" onclick="pick('事情太多不想动')">太累拖延</button>
    <button class="btn btn-ghost" onclick="pick('心里莫名堵得慌')">心里堵</button>
  </div>
  <div id="ans" style="display:none;border-top:1px solid var(--hair);padding-top:14px">
    <span class="badge" id="cat"></span>
    <p id="comfort" style="font-size:15px;font-weight:600;margin:10px 0 6px;line-height:1.6"></p>
    <p id="step" class="muted" style="margin:0 0 10px;line-height:1.65"></p>
    <div id="replyBox" class="card" style="background:var(--panel);box-shadow:none;padding:12px;margin:8px 0 12px">
      <div class="muted" style="font-size:12px;margin-bottom:4px">可直接拿去用的一句话：</div>
      <div id="reply" style="line-height:1.6"></div>
    </div>
    <div class="row" style="justify-content:flex-start">
      <button class="btn" id="cpBtn" onclick="cp()">一键复制这句话</button>
      <button class="btn btn-ghost" onclick="shredWorry()">撕碎这件烦恼</button>
      <a class="btn btn-ghost" id="nextTool" href="#">打开配套小工具</a>
    </div>
  </div>
</div>""",
        r"""const RULES=[
  {keys:["钱","穷","花","工资","账单","亏","贵","债务","房租"],cat:"钱与安全感",comfort:"手头紧时人最容易把“眼前难”想成“永远完蛋”，其实先看清数字就能拿回一半掌控感。",step:"马上做 2 分钟小动作：只列出下个月必须付的 3 笔钱，把非刚需的 1 个自动续费先停掉。",reply:"这笔先放进冷静清单 7 天，只把最要紧的刚需安排妥当，其他慢慢来。",tool:"value_check",toolName:"去算这东西值不值"},
  {keys:["拒绝","借","同事","领导","朋友","催","尴尬","吵","关系","对象","伴侣","家人","回消息"],cat:"人际与边界",comfort:"你不是冷漠，只是精力有限。温和地守住边界，反而比勉强答应后互相埋怨更长久。",step:"马上做 2 分钟小动作：不要长篇解释原因，直接挑下面那句短话复制发出去。",reply:"谢谢想到我呀，不过这周安排得比较满，怕接了做不好耽误你。下次有空我一定优先找你！",tool:"eq_reply",toolName:"去看更多高情商回复"},
  {keys:["累","困","烦","焦虑","慌","堵","崩溃","哭","难受","压力","睡"],cat:"情绪与电量",comfort:"情绪发烫时强行想道理只会越想越乱，先让身体慢下来 90 秒，脑子自然会清醒。",step:"马上做 2 分钟小动作：喝半杯温水，跟着呼吸光圈慢做 3 轮 4-4-4 深呼吸，别的先不管。",reply:"今天先允许自己慢一点，我只需要把身体照顾好，明天再继续。",tool:"breath_relax",toolName:"打开呼吸解压光圈"},
  {keys:["拖","不想动","选择","纠结","迷茫","方向","工作","任务","做不完","考试"],cat:"行动与卡点",comfort:"真正拖住你的往往不是事难，而是第一口太大。把目标缩到“只做 5 分钟草稿”，阻力就会塌掉。",step:"马上做 2 分钟小动作：打开空白页只写 3 个最糙的关键词，写完就算今天赢了。",reply:"我现在不求一次做到满分，只用 5 分钟把第一小步落到纸上。",tool:"daily_review",toolName:"打开今日 3 句复盘"},
  {keys:["吃","饿","外卖","做饭"],cat:"日常照顾",comfort:"纠结吃什么最容易耗掉最后一点力气，随便选一道热乎的先垫饱肚子再说。",step:"马上做 2 分钟小动作：点开「今天吃啥」随机转一道，照着点外卖或买 3 样菜。",reply:"今天先吃点热乎顺口的，好好喂饱自己比什么都强。",tool:"today_meal",toolName:"打开今天吃啥"}
];
const DEF={cat:"先松一口气",comfort:"你此刻已经很努力在扛了。不用一口气解决所有问题，先从最小、最稳的一小步开始。",step:"马上做 2 分钟小动作：写下“此刻唯一能马上完成的一件小事”，做完就给自己一个小奖励。",reply:"我不需要一次想明白全部，先把眼前这一小步稳稳做好。",tool:"moments_copy",toolName:"写一句给自己打气的话"};
let cur=DEF;
function pick(t){document.getElementById("worry").value=t;solve();}
function solve(){
  const w=(document.getElementById("worry").value||"").trim();
  cur=RULES.find(r=>r.keys.some(k=>w.includes(k)))||DEF;
  document.getElementById("cat").textContent=cur.cat;
  document.getElementById("comfort").textContent=cur.comfort;
  document.getElementById("step").textContent=cur.step;
  document.getElementById("reply").textContent=cur.reply;
  const a=document.getElementById("nextTool");
  a.textContent=cur.toolName+" →";
  a.href="/api/v1/money-center/quick-tool/"+cur.tool;
  document.getElementById("ans").style.display="block";
  const K="muse_unworry_last_v1";try{localStorage.setItem(K,w);}catch{}
}
function shredWorry(){const ta=document.getElementById("worry");ta.value="";try{localStorage.removeItem("muse_unworry_last_v1");}catch{}document.getElementById("comfort").textContent="已把这件烦恼撕碎放下了，深呼吸一口，今天轻装上阵。";document.getElementById("step").textContent="不用再反复琢磨它了，去做点让自己舒服的小事吧。";}
function cp(){
  navigator.clipboard?.writeText(cur.reply);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制这句话",1600);
}
try{const prev=localStorage.getItem("muse_unworry_last_v1");if(prev){document.getElementById("worry").value=prev;}}catch{}
""",
    ),
    "super_joy": (
        """<canvas id="fx" style="position:fixed;inset:0;pointer-events:none;z-index:20"></canvas>
<div class="card" style="text-align:center;padding:30px 20px;position:relative;z-index:2">
  <div id="boomText" class="price" style="margin:6px 0 8px">准备好开心一下了吗？</div>
  <div id="reward" class="muted" style="font-size:15px;margin-bottom:16px;min-height:24px">点下面按钮直接释放好心情</div>
  <div id="cnt" class="badge" style="margin:0 auto 18px">连爽次数：0</div>
  <div id="bubbles" style="display:grid;grid-template-columns:repeat(6,1fr);gap:8px;max-width:300px;margin:0 auto 18px"></div>
  <div class="row" style="justify-content:center">
    <button class="btn" style="padding:12px 26px;font-size:16px" onclick="blast();resetBubbles()">再来一次暴爽</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">一键复制战报</button>
  </div>
</div>""",
        r"""const LINES=[
  "太棒了，这一刻你就是主角！","又稳稳拿下一局，真带劲！","能量拉满，烦心事靠边站！",
  "别管明天多远，现在先爽一把！","你比自己以为的更能打！","好心情已到账，请查收！"
];
const REWARDS=[
  "小奖励：站起来伸个大懒腰，喝口温水或冰可乐","小奖励：放一首你最爱的歌，闭眼跟着晃 1 分钟",
  "小奖励：发一句消息给最信任的朋友，分享一件小开心","小奖励：去窗边看看天或绿植，让眼睛彻底歇 2 分钟",
  "小奖励：今天下班/收工后，允许自己心安理得吃顿好的","小奖励：截图夸自己一句，明天继续稳稳起飞"
];
const cv=document.getElementById("fx"),ctx=cv.getContext("2d");
let ps=[],combo=0,lastCopy="刚刚按下「一键暴爽」，今天心情瞬间回满！",ac=null;
function sz(){cv.width=innerWidth;cv.height=innerHeight;}sz();addEventListener("resize",sz);
function chime(){
  try{
    ac=ac||new (AudioContext||webkitAudioContext)();
    const notes=[523.25,659.25,783.99,1046.5];
    notes.forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain();
      o.type="triangle";o.frequency.value=f;
      const t=ac.currentTime+i*0.055;
      g.gain.setValueAtTime(0.0001,t);g.gain.exponentialRampToValueAtTime(0.11,t+0.02);g.gain.exponentialRampToValueAtTime(0.0001,t+0.36);
      o.connect(g).connect(ac.destination);o.start(t);o.stop(t+0.38);
    });
  }catch{}
}
function spawn(){
  const cols=["#ef5b47","#f59e0b","#2563eb","#10b981","#ec4899","#facc15"];
  const cx=innerWidth*0.5,cy=innerHeight*0.38;
  for(let i=0;i<75;i++){
    const a=Math.random()*Math.PI*2,sp=4+Math.random()*9;
    ps.push({x:cx,y:cy,vx:Math.cos(a)*sp,vy:Math.sin(a)*sp-3,r:4+Math.random()*5,c:cols[i%cols.length],life:1});
  }
}
function tick(){
  ctx.clearRect(0,0,cv.width,cv.height);
  ps=ps.filter(p=>p.life>0.02);
  ps.forEach(p=>{p.x+=p.vx;p.y+=p.vy;p.vy+=0.22;p.life*=0.975;ctx.globalAlpha=p.life;ctx.fillStyle=p.c;ctx.fillRect(p.x,p.y,p.r,p.r*0.7);});
  ctx.globalAlpha=1;
  requestAnimationFrame(tick);
}
tick();
function blast(){
  combo++;
  const l=LINES[Math.floor(Math.random()*LINES.length)];
  const r=REWARDS[Math.floor(Math.random()*REWARDS.length)];
  document.getElementById("boomText").textContent=l;
  document.getElementById("reward").textContent=r;
  document.getElementById("cnt").textContent=`连爽次数：${combo}`;
  lastCopy=`${l} ${r}（连爽 ${combo} 次）`;
  spawn();chime();
}
function cp(){
  navigator.clipboard?.writeText(lastCopy);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制战报",1600);
}
function popSound(){try{ac=ac||new (AudioContext||webkitAudioContext)();const o=ac.createOscillator(),g=ac.createGain();o.type="sine";o.frequency.setValueAtTime(520+Math.random()*220,ac.currentTime);o.frequency.exponentialRampToValueAtTime(140,ac.currentTime+0.07);g.gain.setValueAtTime(0.14,ac.currentTime);g.gain.exponentialRampToValueAtTime(0.0001,ac.currentTime+0.08);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+0.09);}catch{}}
function resetBubbles(){const box=document.getElementById("bubbles");if(!box)return;box.innerHTML="";for(let i=0;i<18;i++){const b=document.createElement("button");b.type="button";b.textContent="○";b.style.cssText="height:40px;border-radius:999px;border:1px solid var(--hair);background:var(--accent-soft);color:var(--accent);font-size:16px;cursor:pointer;transition:transform .1s";b.onclick=()=>{if(b.disabled)return;b.disabled=true;b.textContent="·";b.style.opacity="0.35";b.style.transform="scale(0.84)";popSound();combo++;document.getElementById("cnt").textContent=`连爽次数：${combo}`;};box.appendChild(b);}}
resetBubbles();
setTimeout(blast,120);
""",
    ),
    "liftoff": (
        """<div class="card">
  <label class="muted" for="goal">你此刻最想「起飞」的一个目标：</label>
  <input id="goal" type="text" placeholder="比如：副业赚第一笔钱 / 开始跑步 / 写完方案…" style="width:100%;margin:8px 0 10px">
  <div class="row" style="justify-content:flex-start;margin-bottom:14px">
    <button class="btn" onclick="launch()">一键起飞</button>
    <button class="btn btn-ghost" onclick="pick('副业赚到第一笔钱')">副业搞钱</button>
    <button class="btn btn-ghost" onclick="pick('把身体练轻盈')">健康减脂</button>
    <button class="btn btn-ghost" onclick="pick('把手头方案推进完')">搞定项目</button>
    <button class="btn btn-ghost" onclick="pick('学会一个新技能')">学新技能</button>
  </div>
  <div id="plan" style="display:none;border-top:1px solid var(--hair);padding-top:14px">
    <div class="grid" style="margin-bottom:14px">
      <div class="card" style="background:var(--panel);box-shadow:none;padding:12px"><span class="badge">第 1 步 · 现在 5 分钟</span><div id="s1" style="margin-top:6px;line-height:1.55"></div></div>
      <div class="card" style="background:var(--panel);box-shadow:none;padding:12px"><span class="badge">第 2 步 · 今天赢一局</span><div id="s2" style="margin-top:6px;line-height:1.55"></div></div>
      <div class="card" style="background:var(--panel);box-shadow:none;padding:12px"><span class="badge">第 3 步 · 7 天滚雪球</span><div id="s3" style="margin-top:6px;line-height:1.55"></div></div>
    </div>
    <div class="row" style="justify-content:space-between;flex-wrap:wrap">
      <div class="price" id="tm" style="font-size:24px">05:00</div>
      <div class="row">
        <button class="btn" id="tBtn" onclick="toggleT()">开始 5 分钟起步</button>
        <button class="btn btn-ghost" id="cpBtn" onclick="cp()">一键复制起飞计划</button>
      </div>
    </div>
  </div>
</div>""",
        r"""let lastTxt="",sec=300,running=false,timer=null;
function pick(t){document.getElementById("goal").value=t;launch();}
function launch(){
  const g=(document.getElementById("goal").value||"眼前最重要的那件事").trim();
  const s1=`打开空白页或工具，花 5 分钟为「${g}」写出最糙的第一步（不追求完美）。`;
  const s2=`今天只交付 1 个看得见的结果：能给别人看、能存下来、能打钩的那种。`;
  const s3=`未来 7 天每天只保底投入 15 分钟，允许休息 1 天，稳稳不断线。`;
  document.getElementById("s1").textContent=s1;
  document.getElementById("s2").textContent=s2;
  document.getElementById("s3").textContent=s3;
  lastTxt=`起飞目标：${g}\n1. 现在5分钟：${s1}\n2. 今日赢一局：${s2}\n3. 7天滚雪球：${s3}`;
  document.getElementById("plan").style.display="block";
  try{localStorage.setItem("muse_liftoff_goal_v1",g);}catch{}
}
function fmt(n){return `${String(Math.floor(n/60)).padStart(2,"0")}:${String(n%60).padStart(2,"0")}`;}
function toggleT(){
  running=!running;
  document.getElementById("tBtn").textContent=running?"暂停倒计时":"继续 5 分钟";
  if(running){
    timer=setInterval(()=>{sec=Math.max(0,sec-1);document.getElementById("tm").textContent=fmt(sec);if(sec===0){clearInterval(timer);running=false;document.getElementById("tBtn").textContent="✓ 起飞成功！";}},1000);
  }else{clearInterval(timer);}
}
function cp(){
  navigator.clipboard?.writeText(lastTxt);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制起飞计划",1600);
}
try{const prev=localStorage.getItem("muse_liftoff_goal_v1");if(prev){document.getElementById("goal").value=prev;launch();}}catch{}
""",
    ),
    "spark": (
        """<div class="card" style="text-align:center;padding:28px 20px">
  <span class="badge" id="sk">侧向思考</span>
  <h2 id="stxt" style="font-size:22px;margin:16px 0 10px;line-height:1.45"></h2>
  <p id="sact" class="muted" style="max-width:520px;margin:0 auto 18px;line-height:1.65"></p>
  <input id="ctx" type="text" placeholder="可选：写下你正卡住的事，自动套进去…" style="width:min(460px,100%);margin:0 auto 14px;display:block">
  <div class="row" style="justify-content:center">
    <button class="btn" onclick="draw()">再抽一张灵光卡</button>
    <button class="btn btn-ghost" id="scp" onclick="cp()">一键复制这条灵感</button>
  </div>
</div>""",
        r"""const CARDS=[
  ["做减法","如果必须砍掉一半，你会先留下哪一件？","把剩下的全部先放一边，只把留下来的这一件做到顺眼。"],
  ["倒过来想","如果专门想把这件事搞砸，你会怎么做？","避开这 3 个蠢办法，你就已经赢了大多数人。"],
  ["借外行眼光","如果是一个 10 岁小孩或跨行朋友来做，他会从哪下手？","把专业词全换成大白话，往往会冒出最惊艳的点子。"],
  ["10 分钟草稿","假设 10 分钟后就得交差，现在能拿出的最简版本是什么？","先做出 60 分能看的版本，比在脑子里打磨 100 分强十倍。"],
  ["反差组合","把你手头的事和一个完全无关的日常小事拼在一起看看。","比如：像发朋友圈一样写方案，像聊天一样做介绍。"],
  ["把缺点变卖点","当前最让你头疼的那个限制，能不能变成你的特色？","没预算就主打极简快做，没经验就记录真实新手踩坑。"],
  ["换个受益人","这件事做完后，第一个觉得“真省心”的人是谁？","直接去问那个人最嫌哪一步麻烦，答案就在他嘴里。"]
];
let cur=CARDS[0];
function draw(){
  let n=Math.floor(Math.random()*CARDS.length);
  if(CARDS[n]===cur&&CARDS.length>1)n=(n+1)%CARDS.length;
  cur=CARDS[n];render();
}
function render(){
  const c=(document.getElementById("ctx").value||"").trim();
  document.getElementById("sk").textContent=cur[0];
  document.getElementById("stxt").textContent=c?`关于「${c}」：${cur[1]}`:cur[1];
  document.getElementById("sact").textContent="马上去试："+cur[2];
}
document.getElementById("ctx").addEventListener("input",render);
function cp(){
  const tx=`${document.getElementById("stxt").textContent}\n${document.getElementById("sact").textContent}`;
  navigator.clipboard?.writeText(tx);
  const b=document.getElementById("scp");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制这条灵感",1600);
}
draw();
""",
    ),
    "rush": (
        """<div class="card" id="arena" style="text-align:center;padding:24px 18px;transition:transform .08s ease">
  <div class="row" style="justify-content:center;gap:16px;margin-bottom:12px">
    <span class="badge" id="st">准备点火</span>
    <span class="badge" id="sc">命中：0</span>
    <span class="badge" id="rt">反应：-- ms</span>
    <span class="badge" id="tm">15.0s</span>
  </div>
  <div id="stage" style="position:relative;height:260px;border-radius:14px;background:var(--panel);border:1px solid var(--hair);overflow:hidden;margin:0 auto 14px;display:grid;place-items:center;user-select:none">
    <div id="msg" style="font-size:20px;font-weight:700;padding:0 16px">点下方「点火开冲」，15 秒内疯狂击中能量靶</div>
    <button id="tgt" type="button" onclick="hit(event)" style="display:none;position:absolute;width:62px;height:62px;border-radius:999px;border:3px solid #fff;background:#ef5b47;color:#fff;font-weight:800;font-size:15px;cursor:pointer;box-shadow:0 0 24px rgba(239,91,71,.7);transform:translate(-50%,-50%)">冲!</button>
  </div>
  <div class="row" style="justify-content:center">
    <button class="btn" id="go" style="padding:12px 26px;font-size:16px" onclick="startRush()">点火开冲</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">一键复制战绩</button>
  </div>
</div>""",
        r"""const arena=document.getElementById("arena"),stage=document.getElementById("stage"),tgt=document.getElementById("tgt"),msg=document.getElementById("msg");
const st=document.getElementById("st"),sc=document.getElementById("sc"),rt=document.getElementById("rt"),tm=document.getElementById("tm"),go=document.getElementById("go");
let hits=0,bestMs=9999,lastMs=0,spawnAt=0,left=150,tickId=null,playing=false,lastReport="刚完成「一键开冲」热身，状态拉满！",ac=null;
function beep(f,d=0.09,type="sawtooth",vol=0.07){
  try{ac=ac||new (AudioContext||webkitAudioContext)();const o=ac.createOscillator(),g=ac.createGain();o.type=type;o.frequency.value=f;g.gain.setValueAtTime(vol,ac.currentTime);g.gain.exponentialRampToValueAtTime(0.0001,ac.currentTime+d);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+d+0.02);}catch{}
}
function place(){
  const pad=42,w=stage.clientWidth-pad*2,h=stage.clientHeight-pad*2;
  const x=pad+Math.random()*Math.max(40,w),y=pad+Math.random()*Math.max(40,h);
  tgt.style.left=x+"px";tgt.style.top=y+"px";tgt.style.display="block";
  const hue=(hits*38)%360;
  tgt.style.background=`hsl(${hue},85%,56%)`;
  tgt.style.boxShadow=`0 0 28px hsla(${hue},90%,60%,0.85)`;
  spawnAt=performance.now();
}
function hit(e){
  if(!playing)return;
  e.stopPropagation();
  const d=Math.round(performance.now()-spawnAt);
  lastMs=d;if(d<bestMs)bestMs=d;
  hits++;
  sc.textContent=`命中：${hits}`;
  rt.textContent=`反应：${d} ms`;
  st.textContent=d<360?"封神手速！":d<520?"超燃连击！":"稳步加速！";
  beep(320+Math.min(hits*35,680),0.08,"triangle",0.12);
  arena.style.transform=`scale(1.015) translate(${(Math.random()-0.5)*6}px,${(Math.random()-0.5)*4}px)`;
  setTimeout(()=>arena.style.transform="",70);
  place();
}
function startRush(){
  if(tickId)clearInterval(tickId);
  hits=0;bestMs=9999;lastMs=0;left=150;playing=false;
  sc.textContent="命中：0";rt.textContent="反应：-- ms";tm.textContent="15.0s";
  tgt.style.display="none";go.disabled=true;
  const cd=["3","2","1","冲！"];
  let ci=0;
  const step=()=>{
    msg.style.display="block";msg.style.fontSize="48px";msg.textContent=cd[ci];
    beep(ci<3?260+ci*90:780,ci<3?0.12:0.22,"sawtooth",0.08);
    ci++;
    if(ci<cd.length)return setTimeout(step,460);
    setTimeout(()=>{
      msg.style.display="none";playing=true;place();
      tickId=setInterval(()=>{
        left--;tm.textContent=(left/10).toFixed(1)+"s";
        if(left<=0){
          clearInterval(tickId);tickId=null;playing=false;tgt.style.display="none";go.disabled=false;go.textContent="再冲一局";
          const grade=hits>=28?"SSS 战神":hits>=20?"S 级火力":hits>=13?"A 级状态":"B 级热身";
          msg.style.display="block";msg.style.fontSize="22px";
          msg.textContent=`结束！命中 ${hits} 次 · 最快 ${bestMs===9999?"--":bestMs} ms · ${grade}`;
          st.textContent=grade;
          lastReport=`刚在「神奇的按钮 · 一键开冲」15 秒打出 ${hits} 连击，最快反应 ${bestMs===9999?"--":bestMs} ms（${grade}），大脑已点燃！`;
          beep(523,0.18,"triangle",0.12);setTimeout(()=>beep(784,0.28,"triangle",0.14),120);
        }
      },100);
    },320);
  };
  step();
}
function cp(){
  navigator.clipboard?.writeText(lastReport);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制战绩";setTimeout(()=>b.textContent="一键复制战绩",1600);
}
""",
    ),
    "today_meal": (
        """<div class="card">
  <div class="row" style="margin-bottom:10px">
    <button class="btn" onclick="roll()">🎲 换一道菜</button>
    <button class="btn btn-ghost" onclick="copyList()">📋 一键复制买菜清单</button>
  </div>
  <div id="meal" class="price" style="margin:6px 0"></div>
  <div id="ing" class="muted" style="line-height:1.7"></div>
  <div id="tip" class="muted" style="margin-top:8px;font-size:13px"></div>
</div>""",
        """const M=[
  ["番茄滑蛋拌饭","鸡蛋2个、番茄2个、葱花、生抽、白米饭","10分钟搞定，酸甜开胃"],
  ["葱油拌面加煎蛋","挂面、小葱、生抽、老抽、糖、鸡蛋","香气拉满，深夜治愈"],
  ["照烧鸡腿饭","鸡腿肉、西兰花、胡萝卜、照烧汁","高蛋白耐饿，明天带饭也香"],
  ["青椒肉丝盖饭","猪里脊、青椒、蒜末、生抽、淀粉","经典下饭，百吃不腻"],
  ["牛肉滑蛋河粉","牛肉片、鸡蛋、河粉、豆芽、葱","口感顺滑，一锅出餐"],
  ["酸辣土豆丝配米饭","土豆2个、干辣椒、白醋、蒜末","省钱快手，爽脆解腻"],
  ["虾仁芦笋意面","虾仁、芦笋、意面、蒜片、黑胡椒","清爽高级感，约会也行"],
  ["菌菇豆腐汤配馒头","嫩豆腐、金针菇、香菇、青菜","胃里暖暖的，晚上没负担"]
];
let cur=0;
function show(i){cur=i;const [n,ing,t]=M[i];document.getElementById("meal").textContent=n;document.getElementById("ing").textContent="备料："+ing;document.getElementById("tip").textContent="亮点："+t;}
function roll(){let n=Math.floor(Math.random()*M.length);if(n===cur&&M.length>1)n=(n+1)%M.length;show(n);}
function copyList(){const [n,ing]=M[cur];const tx=`今天吃：${n}\n买菜清单：${ing}`;navigator.clipboard?.writeText(tx);document.getElementById("tip").textContent="✓ 已复制，直接去微信粘贴就行";}
document.addEventListener("keydown",e=>{if((e.key==="r"||e.key==="R")&&e.target.tagName!=="INPUT")roll();});
show(Math.floor(Math.random()*M.length));""",
    ),
    "eq_reply": (
        """<div class="grid" id="eg"></div>""",
        """const ITEMS=[
  ["礼貌拒绝帮忙","谢谢想到我呀，不过这周手头事情排得比较满，怕接了做不好耽误你。下次有空我一定优先帮你！"],
  ["温柔催进度","哈喽～跟进一下咱们之前聊的那件事，目前进展到哪一步啦？需要我配合随时跟我说。"],
  ["婉拒借钱","不好意思啊，最近我自己资金也在周转期，手头实在腾不出来，真的帮不上这个忙。"],
  ["被催婚/问工资","谢谢关心呀，现在挺满意自己的节奏，有好消息一定第一个告诉你。"],
  ["朋友吐槽安慰","听完觉得你真的挺不容易的，换我肯定也烦。你想先歇会儿，还是我陪你一起吐槽/想办法？"],
  ["客户嫌贵","完全理解你的预算考虑！这个价格包含完整交付和后续调整，如果你愿意简化部分范围，我们也可以做个更轻量的方案。"]
];
const eg=document.getElementById("eg");
ITEMS.forEach(([k,v],idx)=>{
  const c=document.createElement("div");c.className="card";
  c.innerHTML=`<span class="badge">${k}</span><p style="margin:10px 0 12px;line-height:1.65">${v}</p><button class="btn" id="cp-${idx}">一键复制发微信</button>`;
  c.querySelector("button").onclick=()=>{navigator.clipboard?.writeText(v);const b=c.querySelector("button");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制发微信",1600);};
  eg.appendChild(c);
});""",
    ),
    "value_check": (
        """<div class="card">
  <div class="row">
    <label>月薪（元）<input id="sal" type="number" value="12000" style="width:110px" oninput="c()"></label>
    <label>月工时<input id="hrs" type="number" value="176" style="width:90px" oninput="c()"></label>
    <label>商品价格（元）<input id="pr" type="number" value="599" style="width:110px" oninput="c()"></label>
    <label>预计用几次<input id="us" type="number" value="20" style="width:85px" oninput="c()"></label>
  </div>
  <div class="price" id="out" style="margin:12px 0 6px"></div>
  <div id="tip" class="muted" style="line-height:1.7"></div>
  <div class="row" style="margin-top:12px"><button class="btn" onclick="cp()">📋 一键复制买不买结论</button></div>
</div>""",
        """let last="";
function c(){
  const sal=Math.max(1,+document.getElementById("sal").value||1);
  const hrs=Math.max(1,+document.getElementById("hrs").value||1);
  const pr=Math.max(0,+document.getElementById("pr").value||0);
  const us=Math.max(1,+document.getElementById("us").value||1);
  const wage=sal/hrs;
  const needH=pr/wage;
  const perUse=pr/us;
  const verdict=needH<=4?"轻松买，不心疼":needH<=16?"想一夜再下单，刚需才买":"先放购物车冷静 7 天！";
  document.getElementById("out").textContent=`要工作 ${needH.toFixed(1)} 小时（单次成本 ¥${perUse.toFixed(1)}）`;
  document.getElementById("tip").textContent=`时薪约 ¥${wage.toFixed(1)} · 建议：${verdict}`;
  last=`商品 ¥${pr}，按时薪 ¥${wage.toFixed(1)} 算要干 ${needH.toFixed(1)} 小时，预计用 ${us} 次（每次 ¥${perUse.toFixed(1)}）。结论：${verdict}`;
}
function cp(){navigator.clipboard?.writeText(last);document.getElementById("tip").textContent+=" · ✓ 已复制";}
c();""",
    ),
    "breath_relax": (
        """<div class="card" style="text-align:center;padding:34px 20px">
  <div id="orb" style="width:150px;height:150px;margin:8px auto 22px;border-radius:999px;background:radial-gradient(circle,var(--accent-soft),var(--card));border:2px solid var(--accent);display:grid;place-items:center;font-size:20px;font-weight:700;transition:transform 3.8s ease-in-out">准备</div>
  <div id="cnt" class="muted" style="margin-bottom:14px">已完成 0 轮 · 建议做 3 轮</div>
  <div class="row" style="justify-content:center">
    <button class="btn" id="tg" onclick="toggle()">开始呼吸</button>
    <button class="btn btn-ghost" onclick="resetB()">重置</button>
  </div>
</div>""",
        """const STEPS=[["吸气 4s",1.28,4000],["屏息 4s",1.28,4000],["呼气 4s",0.92,4000],["停顿 2s",0.92,2000]];
let run=false,t=null,si=0,rounds=0;
const orb=document.getElementById("orb"),cnt=document.getElementById("cnt"),tg=document.getElementById("tg");
function step(){
  if(!run)return;
  const [label,scale,ms]=STEPS[si];
  orb.textContent=label;orb.style.transform=`scale(${scale})`;
  si++;if(si>=STEPS.length){si=0;rounds++;cnt.textContent=`已完成 ${rounds} 轮 · 继续保持松弛`;}
  t=setTimeout(step,ms);
}
function toggle(){run=!run;tg.textContent=run?"暂停":"继续呼吸";if(run)step();else{clearTimeout(t);orb.textContent="已暂停";orb.style.transform="scale(1)";}}
function resetB(){run=false;clearTimeout(t);si=0;rounds=0;tg.textContent="开始呼吸";orb.textContent="准备";orb.style.transform="scale(1)";cnt.textContent="已完成 0 轮 · 建议做 3 轮";}
document.addEventListener("keydown",e=>{if(e.code==="Space"&&e.target.tagName!=="INPUT"&&e.target.tagName!=="TEXTAREA"){e.preventDefault();toggle();}});""",
    ),
    "moments_copy": (
        """<div class="card">
  <label class="muted">写一件你刚完成的小事或想法：</label>
  <input id="topic" type="text" value="理顺了一件拖了好久的小事" style="width:100%;margin:8px 0 12px" oninput="gen()">
  <div class="grid" id="out"></div>
</div>""",
        """function gen(){
  const t=(document.getElementById("topic").value||"今天的小进展").trim();
  const list=[
    ["真诚分享版（朋友圈）",`今天把「${t}」稳稳搞定了。原来很多让人焦虑的事，真坐下来做 10 分钟就顺了一半。`],
    ["轻干货版（小红书）",`别再内耗了！我刚用最笨但最稳的方法把「${t}」理顺了，核心只有一句：先做出 60 分的草稿再改。`],
    ["低调凡尔赛版（私聊/群）",`小小汇报一下，今天总算把「${t}」拿下了，晚上终于可以安心放松啦。`]
  ];
  const box=document.getElementById("out");box.innerHTML="";
  list.forEach(([k,v])=>{
    const d=document.createElement("div");d.className="card";
    d.innerHTML=`<span class="badge">${k}</span><p style="margin:10px 0 12px;line-height:1.65">${v}</p><button class="btn">一键复制</button>`;
    d.querySelector("button").onclick=()=>{navigator.clipboard?.writeText(v);const b=d.querySelector("button");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="一键复制",1500);};
    box.appendChild(d);
  });
}
gen();""",
    ),
    "daily_review": (
        """<div class="card">
  <label>1. 今天做得不错的一件小事：</label><textarea id="j1" rows="2" oninput="sv()"></textarea>
  <label>2. 今天学到的一个小洞察：</label><textarea id="j2" rows="2" oninput="sv()"></textarea>
  <label>3. 明天唯一优先的事：</label><textarea id="j3" rows="2" oninput="sv()"></textarea>
  <div class="row" style="margin-top:12px">
    <button class="btn" onclick="cp()">📋 一键复制发备忘录/微信</button>
    <button class="btn btn-ghost" onclick="dl()">保存文本</button>
  </div>
  <div id="st" class="muted" style="margin-top:8px;font-size:13px">内容自动保存在本地</div>
</div>""",
        """const K="muse_quick_review_v1";
const d=JSON.parse(localStorage.getItem(K)||"{}");
["j1","j2","j3"].forEach(id=>{if(d[id])document.getElementById(id).value=d[id];});
function txt(){return `今日 3 句复盘（${new Date().toLocaleDateString()}）\n1. 做得不错：${document.getElementById("j1").value||"-"}\n2. 小洞察：${document.getElementById("j2").value||"-"}\n3. 明天唯一优先：${document.getElementById("j3").value||"-"}`;}
function sv(){const o={};["j1","j2","j3"].forEach(id=>o[id]=document.getElementById(id).value);localStorage.setItem(K,JSON.stringify(o));const n=new Date();document.getElementById("st").textContent=`✓ 已自动保存 · ${String(n.getHours()).padStart(2,"0")}:${String(n.getMinutes()).padStart(2,"0")}`;}
function cp(){navigator.clipboard?.writeText(txt());document.getElementById("st").textContent="✓ 已复制，可直接粘贴到备忘录或微信";}
function dl(){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([txt()],{type:"text/plain;charset=utf-8"}));a.download="今日复盘.txt";a.click();}""",
    ),
}


def render_quick_tool(slug: str, theme_id: str | None = None) -> dict[str, Any] | None:
    meta = QUICK_TOOL_META.get(slug)
    body_pair = _BODY_MAP.get(slug)
    if not meta or not body_pair:
        return None
    eff_id = normalize_theme(theme_id or meta["default_theme"], default=meta["default_theme"])
    eff_theme = {"id": eff_id, "label": THEME_LABELS.get(eff_id, eff_id)}
    body_html, script_js = body_pair
    css = get_theme_css(eff_id)
    html = (
        f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(meta['title'])}</title><style>{css}</style></head><body>"
        f"<div class='wrap'><span class='badge'>{escape(meta['kicker'])}</span>"
        f"<h1 style='margin:10px 0 6px'>{escape(meta['title'])}</h1>"
        f"<p class='muted' style='margin:0 0 18px'>{escape(meta['subtitle'])}</p>"
        f"{body_html}</div><script>{script_js}</script></body></html>"
    )
    return {
        "slug": slug,
        "title": meta["title"],
        "theme": eff_theme["id"],
        "theme_label": eff_theme["label"],
        "copy_text": meta["copy_text"],
        "html": html,
    }


_KIT_DIRS: tuple[tuple[str, str, str, str], ...] = (
    ("hobby", "data/hobby_monetize_kits", "storefront.html", "爱好变现"),
    ("joy", "data/joy_boost_kits", "confetti_burst.html", "解压爽感"),
    ("wow", "data/wow_universes", "index.html", "一念造界"),
    ("daily", "data/daily_life_kits", "index.html", "日常刚需"),
)


def list_recent_kits(workspace_root: Path | str, limit: int = 12) -> list[dict[str, Any]]:
    root = Path(workspace_root).resolve()
    items: list[dict[str, Any]] = []
    for kit_type, rel_dir, entry_file, label in _KIT_DIRS:
        base = root / rel_dir
        if not base.is_dir():
            continue
        for d in base.iterdir():
            if not d.is_dir():
                continue
            if not re.fullmatch(r"[A-Za-z0-9._-]+", d.name):
                continue
            entry = d / entry_file
            if not entry.is_file():
                continue
            title = label
            manifest_path = d / "MANIFEST.json"
            if manifest_path.is_file():
                try:
                    m = json.loads(manifest_path.read_text(encoding="utf-8"))
                    t = str(m.get("topic") or m.get("hobby") or m.get("mood") or m.get("title") or "").strip()
                    if t:
                        title = f"{label} · {t}"
                except Exception:
                    pass
            mtime = d.stat().st_mtime
            items.append({
                "kit_type": kit_type,
                "run_id": d.name,
                "title": title,
                "label": label,
                "updated_at": datetime.fromtimestamp(mtime).strftime("%m-%d %H:%M"),
                "_mtime": mtime,
                "preview_url": f"/api/v1/money-center/kit-preview/{kit_type}/{d.name}/{entry_file}",
            })
    items.sort(key=lambda x: x["_mtime"], reverse=True)
    out = items[: max(1, min(30, limit))]
    for item in out:
        item.pop("_mtime", None)
    return out
