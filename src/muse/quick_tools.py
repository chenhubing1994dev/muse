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
from muse.value_workbenches import WORKBENCH_BODY_MAP, WORKBENCH_META

QUICK_TOOL_META: dict[str, dict[str, str]] = {
    "unworry": {
        "title": "解忧",
        "kicker": "神奇的按钮",
        "subtitle": "把此刻压在心里的那件事写下来，先松一口气，再拿到一个 2 分钟就能动起来的小办法。",
        "default_theme": "calm_warm",
        "copy_text": "我现在先停下来松一口气，把最烦的那件事拆成一个 2 分钟能完成的小步，其他先放一放。",
    },
    "super_joy": {
        "title": "暴爽",
        "kicker": "神奇的按钮",
        "subtitle": "点一下，礼花炸开、和弦响起，再顺手领一个立刻能开心起来的小奖励。",
        "default_theme": "social_pop",
        "copy_text": "刚刚按下「暴爽」，今天稳稳又赢了一局，心情瞬间回满！",
    },
    "liftoff": {
        "title": "起飞",
        "kicker": "神奇的按钮",
        "subtitle": "写下一个想启动的目标，立刻拿到 5 分钟起步动作、今日里程碑和内置倒计时。",
        "default_theme": "trust_light",
        "copy_text": "今日起飞计划：先花 5 分钟完成最简单的一步，动起来就已经赢了大半！",
    },
    "spark": {
        "title": "灵光",
        "kicker": "神奇的按钮",
        "subtitle": "灵感卡壳、越想越死胡同时点一下，借一张侧向思考卡把思路打开。",
        "default_theme": "social_pop",
        "copy_text": "刚刚抽到一张灵光卡：把眼前的问题倒过来想——如果非要 10 分钟做完，最该砍掉哪一半？",
    },
    "rush": {
        "title": "开冲",
        "kicker": "神奇的按钮",
        "subtitle": "犯困、磨蹭、没状态时点一下，15 秒反应力点燃大脑，冲完直接干大事。",
        "default_theme": "night_soft",
        "copy_text": "刚完成「开冲」热身，状态已经拉满，准备直接拿下今天最难的那件事！",
    },
    "quote_deal": {
        "title": "报价成交",
        "kicker": "直接赚钱",
        "subtitle": "填你做什么和预算，立刻出 3 档体面报价方案、可打印报价页和微信成交话术。",
        "default_theme": "trust_light",
        "copy_text": "你好，我整理了 3 档方案（基础版/推荐版/全包版），你可以按这次最在乎的结果来选，确定后我今天就能排期开工。",
    },
    "resume_star": {
        "title": "简历重写",
        "kicker": "求职加薪",
        "subtitle": "贴一段大白话经历，立刻改成招聘方爱看的结果导向亮点、60 秒自我介绍和面试追问应答。",
        "default_theme": "trust_light",
        "copy_text": "我过去最核心的价值不是做了多少杂事，而是把关键流程理顺、用可验证的结果降低了返工和等待成本。",
    },
    "viral_script": {
        "title": "爆款脚本",
        "kicker": "内容获客",
        "subtitle": "填一个主题和人群，直接出前 3 秒钩子、60 秒口播稿、5 个标题和评论区引导话术。",
        "default_theme": "social_pop",
        "copy_text": "别再硬憋文案了，先把前 3 秒痛点讲透，再给 1 个马上能照做的动作，最后引导评论区领模板。",
    },
    "risk_check": {
        "title": "合同避坑",
        "kicker": "守住钱包",
        "subtitle": "粘贴租房、外包、合作或采购条款，本地秒扫高频坑点，直接给你礼貌追问话术。",
        "default_theme": "calm_warm",
        "copy_text": "整体方案没问题，为了双方后面省心，我想再书面确认 3 个细节：交付验收标准、修改次数上限、以及付款与退款节点。",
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
        "subtitle": "记下 3 句话就够，不内耗、不焦虑，复制发备忘录或朋友圈。",
        "default_theme": "calm_warm",
        "copy_text": "今日 3 句复盘：\n1. 做得不错的小事：稳稳推进了手头最要紧的事\n2. 今天的小收获：先开始比想完美更重要\n3. 明天唯一优先：把最核心的一件事先完成",
    },
    "profit_lab": {
        "title": "利润定价器",
        "kicker": "算清再报价",
        "subtitle": "输入成本、平台抽成和售价，一眼看出实际到手净利润和回本单量。",
        "default_theme": "trust_light",
        "copy_text": "算清再报价：输入成本、人工、平台抽成和售价，马上算出单件净利、净利率和回本单量。",
    },
    "client_followup": {
        "title": "客户跟进板",
        "kicker": "单子不漏掉",
        "subtitle": "记下意向客户、报价和跟进日期，到期提醒配对应阶段话术，复制即发微信。",
        "default_theme": "trust_light",
        "copy_text": "你好，前几天聊的需求我这边帮你留着档期，这两天有空的话我们可以把细节定下来。",
    },
    "payment_receipt": {
        "title": "收款确认单",
        "kicker": "账目清清楚楚",
        "subtitle": "填好总额和本次收款，自动算出待收尾款，直接复制微信确认话术或转成高清凭证图。",
        "default_theme": "trust_light",
        "copy_text": "已收到你的款项，金额与交付节点已记录确认，感谢信任，后续按约定推进。",
    },
    "delivery_check": {
        "title": "交付验收单",
        "kicker": "听声核验单",
        "subtitle": "按场景选清单，逐项勾选带轻柔提示音，全部通过直接发客户验收或转成交卡。",
        "default_theme": "calm_warm",
        "copy_text": "本次交付已逐项核对通过，请确认查收；后续如需微调随时告诉我。",
    },
    "voice_prompter": {
        "title": "口播提词台",
        "kicker": "提词录回听",
        "subtitle": "写好台词调好语速，倒计时听声开滚，边看边录并当场回听。",
        "default_theme": "calm_warm",
        "copy_text": "大家好，今天用 30 秒讲清楚这件事：先看痛点、再看做法、最后直接看结果。",
    },
    "inspiration_draw": {
        "title": "灵感抽签台",
        "kicker": "极客灵感签",
        "subtitle": "围绕极客黑科技、开源白嫖、粤语影视与 ASMR 声景，摇出高爽感选题，直出日签图并顺流送去口播或切磋。",
        "default_theme": "calm_warm",
        "copy_text": "今天抽到一张极客灵感签：把别人花钱订阅的工具，用开源本地版跑出双倍速度，录 45 秒前后对比。",
    },
    "soundscape_mix": {
        "title": "声景白噪台",
        "kicker": "ASMR调音台",
        "subtitle": "纯本地实时合成细雨、壁炉、颂钵、木鱼与 Alpha 脑波，拖滑块调出专属心流声场，点开即听。",
        "default_theme": "calm_warm",
        "copy_text": "正在用璇玑 ASMR 声景台调一杯深夜写码背景音：细雨 45% + 壁炉 25% + 颂钵微鸣。",
    },
    "idea_spar": {
        "title": "观点切磋台",
        "kicker": "极客切磋台",
        "subtitle": "写下你的技术折腾、开源玩法或粤语影评观点，切换对手视角过两招，直出可发群探讨的观点卡 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "真正的护城河不是堆功能，而是把你最上头的热爱做成别人拿起来就爽的小工具。",
    },
    "canto_cinema": {
        "title": "粤影台词馆",
        "kicker": "港片台词卡",
        "subtitle": "挑一句经典粤语对白或自填台词，切换四种港片胶片调色，听声试读并直出 2.39:1 电影宽银幕剧照 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "「唔好问值唔值得，问下自己爽唔爽。」—— 璇玑粤影台词馆",
    },
    "oss_radar": {
        "title": "开源平替库",
        "kicker": "白嫖开源库",
        "subtitle": "勾掉每月烧钱的付费订阅，换上本地开源神器，实时算出年度白嫖省钱额，直出省钱战报 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "今年把常用付费订阅换成本地开源平替，一年直接省下 ¥5,000+，算力全握在自己手里。",
    },
    "audio_alchemy": {
        "title": "声纹唱片台",
        "kicker": "声波唱片机",
        "subtitle": "旋转黑胶同步金绿径向声谱，支持内置合成与麦克风实录，随时定格专属黑胶声纹封面 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "把此刻的声音压成一张黑胶声纹唱片，看得见波形，也留得住氛围。",
    },
    "color_lut": {
        "title": "胶片调色台",
        "kicker": "电影级调色",
        "subtitle": "上传本地照片或切换暗房样片，五套像素级胶片滤镜实时对比，直出 2.39:1 宽银幕静帧 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "本地像素级电影胶片调色，不上传云端，暗房质感直出 2.39:1 宽银幕剧照。",
    },
    "gpu_bench": {
        "title": "算力罗盘",
        "kicker": "显存算力算",
        "subtitle": "选好显卡、模型体量、量化精度与上下文，秒算显存余量与预估生成速度，直出 llama-server 启动命令与配置卡 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "本地大模型部署先算清显存与 KV Cache，再直接复制最优 llama-server 启动命令。",
    },
    "prompt_forge": {
        "title": "提示词炉",
        "kicker": "极客提示炉",
        "subtitle": "为本地 MoE 与开源模型锻造高信噪比 System + User 提示词，支持思维链与防幻觉开关，直出规格卡 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "好提示词不是堆长文，而是把角色边界、输出契约与防幻觉约束一次写透。",
    },
    "beat_canvas": {
        "title": "音画节拍",
        "kicker": "声光节拍器",
        "subtitle": "纯本地 Web Audio 鼓机与青黛鎏金声谱画布实时共振，所听即所见，直出有声 WebM 短视频或封面 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "点格即响、实时声光共振，直接录出带原声的音画短视频，零云端零压缩包。",
    },
    "kinetic_card": {
        "title": "动态金句",
        "kicker": "影院动效卡",
        "subtitle": "60fps 逐字入画与胶片流光引擎，配五声音阶和弦原声，直出 5 秒有声动效视频或电影剧照 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "写一句好话，配宣纸墨韵或港风胶片光影，直出可发朋友圈与小红书的有声动效卡。",
    },
    "zen_pulse": {
        "title": "声光呼吸",
        "kicker": "视听减压仪",
        "subtitle": "青黛琥珀光环随吸呼伸缩，同步 6Hz 双耳节拍、颂钵泛音与潮汐白噪，直出静心印记卡 PNG。",
        "default_theme": "calm_warm",
        "copy_text": "跟着光环吸气四秒、屏息、缓呼，用实时声光共振把心率稳下来。",
    },
}

_BODY_MAP: dict[str, tuple[str, str]] = {
    "unworry": (
        """<div class="card">
  <label class="muted" for="worry">写一句你此刻最烦的事（不上传，只在本机帮你理顺）：</label>
  <textarea id="worry" rows="3" placeholder="比如：怕钱不够花 / 不知道怎么拒绝同事 / 一直拖延不想动 / 心里堵得慌…" style="width:100%;margin:8px 0 10px"></textarea>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px">
    <button class="btn" onclick="solve()">解忧</button>
    <button class="btn btn-ghost" onclick="pick('没钱花很焦虑')">钱不够焦虑</button>
    <button class="btn btn-ghost" onclick="pick('不知道怎么拒绝别人')">难开口拒绝</button>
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
      <button class="btn" id="cpBtn" onclick="cp()">复制这句话</button>
      <button class="btn btn-ghost" id="uwVidBtn" onclick="uwRecVideo()">录 4 秒解忧安神片</button>
      <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
      <button class="btn btn-ghost" onclick="shredWorry()">撕碎烦恼</button>
      <a class="btn btn-ghost" id="nextTool" href="#">打开配套小工具</a>
    </div>
    <div id="uwVidBox" style="margin-top:10px"></div>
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
  a.href="#";
  a.onclick=(e)=>{e.preventDefault();window.parent?.postMessage({type:"muse-open-quick-tool",slug:cur.tool},"*");};
  document.getElementById("ans").style.display="block";
  const K="muse_unworry_last_v1";try{localStorage.setItem(K,w);}catch{}
}
function shredWorry(){const ta=document.getElementById("worry");ta.value="";try{localStorage.removeItem("muse_unworry_last_v1");}catch{}document.getElementById("comfort").textContent="已把这件烦恼撕碎放下了，深呼吸一口，今天轻装上阵。";document.getElementById("step").textContent="不用再反复琢磨它了，去做点让自己舒服的小事吧。";}
function cp(){
  __museCopy(cur.reply);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制这句话",1600);
}
function toDeal(){if(!cur)return;__museToDealCard({sourceTitle:"解忧锦囊",badge:"今日解忧",seal:"宽心",title:cur.cat,subtitle:cur.comfort,points:`${cur.step}\n${cur.reply}`,price:""});}
async function uwRecVideo(){
  const btn=document.getElementById("uwVidBtn"),box=document.getElementById("uwVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [220.0,329.63,440.0].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain();
      o.type="sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,ac.currentTime+i*0.35);g.gain.exponentialRampToValueAtTime(0.06,ac.currentTime+i*0.35+0.2);g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+3.9);
      o.connect(g);g.connect(dst);o.start(ac.currentTime+i*0.35);o.stop(ac.currentTime+4.0);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#e8efe9");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · 解忧锦囊",96,116);
      ctx.fillStyle="#1f2924";ctx.font="800 44px serif";ctx.fillText(cur.cat,96,180);
      ctx.fillStyle="#c9a96a";ctx.fillRect(96,204,Math.min(1088,el*920),3);
      if(el>0.35){
        ctx.globalAlpha=Math.min(1,(el-0.35)/0.45);
        ctx.fillStyle="#2c261f";ctx.font="600 28px sans-serif";
        ctx.fillText(cur.comfort.slice(0,30),96,282);
        if(cur.comfort.length>30)ctx.fillText(cur.comfort.slice(30,60),96,328);
      }
      if(el>1.2){
        ctx.globalAlpha=Math.min(1,(el-1.2)/0.45);
        ctx.fillStyle="rgba(63,102,89,0.1)";ctx.beginPath();ctx.roundRect(96,384,1088,128,16);ctx.fill();
        ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("此刻送你的一句话",126,426);
        ctx.fillStyle="#1f2924";ctx.font="600 26px sans-serif";ctx.fillText(cur.reply.slice(0,34),126,474);
      }
      ctx.globalAlpha=1;
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1112,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("宽心",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-unworry-clip.webm">下载 4 秒解忧片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒解忧安神片";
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
    <button class="btn" style="padding:12px 26px;font-size:16px" onclick="blast();resetBubbles()">再爽一次</button>
    <button class="btn btn-ghost" id="sjVidBtn" onclick="sjRecVideo()">录 4 秒暴爽战报片</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制战报</button>
  </div>
  <div id="sjVidBox" style="margin-top:12px"></div>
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
let ps=[],combo=0,lastCopy="刚刚按下「暴爽」，今天心情瞬间回满！",ac=null;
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
  __museCopy(lastCopy);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制战报",1600);
}
function toDeal(){const l=document.getElementById("boomText").textContent;const r=document.getElementById("reward").textContent;__museToDealCard({sourceTitle:"暴爽战报",badge:"元气满格",seal:"开心",title:l,subtitle:`连爽次数：${combo}`,points:`${r}\n好心情已到账，今天继续稳稳发光`,price:""});}
function popSound(){try{ac=ac||new (AudioContext||webkitAudioContext)();const o=ac.createOscillator(),g=ac.createGain();o.type="sine";o.frequency.setValueAtTime(520+Math.random()*220,ac.currentTime);o.frequency.exponentialRampToValueAtTime(140,ac.currentTime+0.07);g.gain.setValueAtTime(0.14,ac.currentTime);g.gain.exponentialRampToValueAtTime(0.0001,ac.currentTime+0.08);o.connect(g).connect(ac.destination);o.start();o.stop(ac.currentTime+0.09);}catch{}}
function resetBubbles(){const box=document.getElementById("bubbles");if(!box)return;box.innerHTML="";for(let i=0;i<18;i++){const b=document.createElement("button");b.type="button";b.textContent="○";b.style.cssText="height:40px;border-radius:999px;border:1px solid var(--hair);background:var(--accent-soft);color:var(--accent);font-size:16px;cursor:pointer;transition:transform .1s";b.onclick=()=>{if(b.disabled)return;b.disabled=true;b.textContent="·";b.style.opacity="0.35";b.style.transform="scale(0.84)";popSound();combo++;document.getElementById("cnt").textContent=`连爽次数：${combo}`;};box.appendChild(b);}}
resetBubbles();
async function sjRecVideo(){
  const btn=document.getElementById("sjVidBtn"),box=document.getElementById("sjVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const l=document.getElementById("boomText").textContent||"好心情已到账！";
  const r=document.getElementById("reward").textContent||"今天继续稳稳发光";
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac2=null;
  try{
    ac2=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac2.createMediaStreamDestination();
    [523.25,659.25,783.99,987.77,1046.5].forEach((f,i)=>{
      const o=ac2.createOscillator(),g=ac2.createGain(),t=ac2.currentTime+0.12+i*0.35;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.08,t+0.03);g.gain.exponentialRampToValueAtTime(0.001,t+0.9);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.95);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2700000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(res=>{rec.onstop=res;});
  rec.start();
  const bits=Array.from({length:36},(_,i)=>({x:(i*173)%1280,y:(i*97)%720,vx:((i%5)-2)*22,vy:40+(i%4)*25,c:["#c9a96a","#3f6659","#b64234","#e0c07c"][i%4]}));
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f7f1e6");bg.addColorStop(1,"#efe2cd");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      bits.forEach(b=>{
        const xx=(b.x+el*b.vx+1280)%1280,yy=(b.y+el*b.vy)%720;
        ctx.fillStyle=b.c;ctx.globalAlpha=0.55;ctx.fillRect(xx,yy,10,6);
      });
      ctx.globalAlpha=1;
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(44,44,1192,632);
      ctx.fillStyle="#3f6659";ctx.font="700 24px serif";ctx.textAlign="center";
      ctx.fillText("璇玑 · 元气满格战报  ·  连爽 "+combo+" 次",640,156);
      ctx.fillStyle="#1f2924";ctx.font="800 50px serif";ctx.fillText(l.slice(0,20),640,320);
      ctx.fillStyle="#6c5e4e";ctx.font="600 28px sans-serif";ctx.fillText(r.slice(0,32),640,420);
      if(el>2.75){
        const sp=Math.min(1,(el-2.75)/0.25);
        ctx.save();ctx.translate(1090,566);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.12);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.fillText("暴爽",0,12);
        ctx.restore();
      }
      ctx.textAlign="left";
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac2)try{ac2.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-super-joy-clip.webm">下载 4 秒战报片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒暴爽战报片";
}
setTimeout(blast,120);
""",
    ),
    "liftoff": (
        """<div class="card">
  <label class="muted" for="goal">你此刻最想「起飞」的一个目标：</label>
  <input id="goal" type="text" placeholder="比如：副业赚第一笔钱 / 开始跑步 / 写完方案…" style="width:100%;margin:8px 0 10px">
  <div class="row" style="justify-content:flex-start;margin-bottom:14px">
    <button class="btn" onclick="launch()">起飞</button>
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
        <button class="btn" id="tBtn" onclick="toggleT()">开始5分钟</button>
        <button class="btn btn-ghost" id="lfVidBtn" onclick="lfRecVideo()">录 4 秒起飞宣言片</button>
        <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
        <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制计划</button>
      </div>
    </div>
    <div id="lfVidBox" style="margin-top:10px"></div>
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
  __museCopy(lastTxt);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制计划",1600);
}
function toDeal(){const g=(document.getElementById("goal").value||"今天先起飞一步").trim();__museToDealCard({sourceTitle:"起飞计划",badge:"行动清单",seal:"起飞",title:g,subtitle:"三步破局 · 先赢下今天 5 分钟",points:`1. ${document.getElementById("s1").textContent}\n2. ${document.getElementById("s2").textContent}\n3. ${document.getElementById("s3").textContent}`,price:""});}
async function lfRecVideo(){
  const btn=document.getElementById("lfVidBtn"),box=document.getElementById("lfVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const g=(document.getElementById("goal").value||"眼前最重要的那件事").trim();
  const ss=[document.getElementById("s1").textContent,document.getElementById("s2").textContent,document.getElementById("s3").textContent];
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [261.63,329.63,392.0,523.25,659.25].forEach((f,i)=>{
      const o=ac.createOscillator(),g2=ac.createGain(),t=ac.currentTime+0.15+i*0.5;
      o.type="triangle";o.frequency.value=f;
      g2.gain.setValueAtTime(0.001,t);g2.gain.exponentialRampToValueAtTime(0.07,t+0.04);g2.gain.exponentialRampToValueAtTime(0.001,t+1.0);
      o.connect(g2);g2.connect(dst);o.start(t);o.stop(t+1.05);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2700000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const labs=["第 1 步 · 现在 5 分钟","第 2 步 · 今天赢一局","第 3 步 · 7 天滚雪球"];
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#14221d");bg.addColorStop(1,"#223830");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.strokeStyle="rgba(201,169,106,0.35)";ctx.lineWidth=4;
      ctx.beginPath();ctx.moveTo(92,620);ctx.quadraticCurveTo(540,580-p*320,1180,140);ctx.stroke();
      ctx.fillStyle="#c9a96a";ctx.font="700 22px serif";ctx.fillText("璇玑 · 三步起飞宣言",92,112);
      ctx.fillStyle="#f6f1e7";ctx.font="800 44px serif";ctx.fillText("目标："+g.slice(0,20),92,174);
      ss.forEach((txt,i)=>{
        const st=0.45+i*0.72;
        if(el>st){
          const a=Math.min(1,(el-st)/0.35),y=228+i*124;
          ctx.globalAlpha=a;
          ctx.fillStyle="rgba(246,241,231,0.1)";ctx.strokeStyle="#c9a96a";ctx.lineWidth=1.5;
          ctx.beginPath();ctx.roundRect(92,y,1096,98,14);ctx.fill();ctx.stroke();
          ctx.fillStyle="#e6c88a";ctx.font="700 20px serif";ctx.fillText(labs[i],120,y+36);
          ctx.fillStyle="#f6f1e7";ctx.font="500 24px sans-serif";ctx.fillText(txt.slice(0,38),120,y+76);
        }
      });
      ctx.globalAlpha=1;
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1112,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#d15b47";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#d15b47";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("起飞",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(201,169,106,0.45)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-liftoff-clip.webm">下载 4 秒起飞片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒起飞宣言片";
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
    <button class="btn" onclick="draw()">再抽灵光</button>
    <button class="btn btn-ghost" id="spVidBtn" onclick="spRecVideo()">录 4 秒灵光锦囊片</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="scp" onclick="cp()">复制灵感</button>
  </div>
  <div id="spVidBox" style="margin-top:12px"></div>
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
  __museCopy(tx);
  const b=document.getElementById("scp");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制灵感",1600);
}
function toDeal(){__museToDealCard({sourceTitle:"灵光卡",badge:cur[0],seal:"灵光",title:document.getElementById("stxt").textContent,subtitle:"换个角度，思路瞬间打开",points:document.getElementById("sact").textContent,price:""});}
async function spRecVideo(){
  const btn=document.getElementById("spVidBtn"),box=document.getElementById("spVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const title=document.getElementById("stxt").textContent||cur[1];
  const act=document.getElementById("sact").textContent||cur[2];
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [392.0,493.88,587.33,783.99].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.18+i*0.6;
      o.type="sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.065,t+0.03);g.gain.exponentialRampToValueAtTime(0.001,t+1.0);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+1.05);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#ece3d2");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.save();ctx.translate(640,360);
      for(let i=0;i<12;i++){
        ctx.rotate(Math.PI/6+el*0.03);
        ctx.strokeStyle="rgba(201,169,106,0.16)";ctx.lineWidth=2;
        ctx.beginPath();ctx.moveTo(120,0);ctx.lineTo(420,0);ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(44,44,1192,632);
      ctx.fillStyle="#3f6659";ctx.font="700 24px serif";ctx.textAlign="center";
      ctx.fillText("璇玑灵光 · "+cur[0],640,148);
      ctx.fillStyle="#1f2924";ctx.font="800 40px serif";
      ctx.fillText(title.slice(0,22),640,290);
      if(title.length>22)ctx.fillText(title.slice(22,44),640,350);
      if(el>0.9){
        ctx.globalAlpha=Math.min(1,(el-0.9)/0.45);
        ctx.fillStyle="#6c5e4e";ctx.font="600 26px sans-serif";
        ctx.fillText(act.slice(0,34),640,458);
      }
      ctx.globalAlpha=1;
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1096,574);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.fillText("灵光",0,12);
        ctx.restore();
      }
      ctx.textAlign="left";
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-spark-clip.webm">下载 4 秒灵光片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒灵光锦囊片";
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
    <button class="btn btn-ghost" id="rhVidBtn" onclick="rhRecVideo()">录 4 秒战绩点火片</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制战绩</button>
  </div>
  <div id="rhVidBox" style="margin-top:12px"></div>
</div>""",
        r"""const arena=document.getElementById("arena"),stage=document.getElementById("stage"),tgt=document.getElementById("tgt"),msg=document.getElementById("msg");
const st=document.getElementById("st"),sc=document.getElementById("sc"),rt=document.getElementById("rt"),tm=document.getElementById("tm"),go=document.getElementById("go");
let hits=0,bestMs=9999,lastMs=0,spawnAt=0,left=150,tickId=null,playing=false,lastReport="刚完成「开冲」热身，状态拉满！",ac=null;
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
          lastReport=`刚在「璇玑 · 开冲」15 秒打出 ${hits} 连击，最快反应 ${bestMs===9999?"--":bestMs} ms（${grade}），大脑已点燃！`;
          beep(523,0.18,"triangle",0.12);setTimeout(()=>beep(784,0.28,"triangle",0.14),120);
        }
      },100);
    },320);
  };
  step();
}
function cp(){
  __museCopy(lastReport);
  const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制战绩",1600);
}
function toDeal(){const grade=document.getElementById("st").textContent;__museToDealCard({sourceTitle:"开冲战绩",badge:"状态点火",seal:"开冲",title:`${grade}\n15 秒 ${hits} 连击`,subtitle:`最快反应 ${bestMs===9999?"--":bestMs} ms`,points:lastReport,price:""});}
async function rhRecVideo(){
  const btn=document.getElementById("rhVidBtn"),box=document.getElementById("rhVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const grade=document.getElementById("st").textContent||"状态拉满";
  const bms=bestMs===9999?"--":bestMs+" ms";
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac2=null;
  try{
    ac2=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac2.createMediaStreamDestination();
    [329.63,440.0,523.25,659.25,880.0].forEach((f,i)=>{
      const o=ac2.createOscillator(),g=ac2.createGain(),t=ac2.currentTime+0.15+i*0.42;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.08,t+0.02);g.gain.exponentialRampToValueAtTime(0.001,t+0.55);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.6);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2700000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#151d1b");bg.addColorStop(1,"#22302b");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#c9a96a";ctx.font="700 24px serif";ctx.textAlign="center";
      ctx.fillText("璇玑 · 15 秒状态点火战绩",640,128);
      ctx.fillStyle="#f6f1e7";ctx.font="800 58px serif";ctx.fillText(grade,640,224);
      const shownHits=Math.round(hits*Math.min(1,el/1.6));
      ctx.fillStyle="rgba(246,241,231,0.08)";ctx.strokeStyle="#c9a96a";ctx.lineWidth=2;
      ctx.beginPath();ctx.roundRect(180,290,420,190,18);ctx.fill();ctx.stroke();
      ctx.beginPath();ctx.roundRect(680,290,420,190,18);ctx.fill();ctx.stroke();
      ctx.fillStyle="#c9a96a";ctx.font="600 22px sans-serif";ctx.fillText("15 秒连击命中",390,348);ctx.fillText("最快反应速度",890,348);
      ctx.fillStyle="#f6f1e7";ctx.font="800 56px sans-serif";ctx.fillText(shownHits+" 次",390,432);ctx.fillText(bms,890,432);
      ctx.fillStyle="rgba(246,241,231,0.78)";ctx.font="500 22px sans-serif";ctx.fillText("大脑已点火 · 顺势投入当下最重要的一件事",640,564);
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1108,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#d15b47";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#d15b47";ctx.font="800 32px serif";ctx.fillText("开冲",0,12);
        ctx.restore();
      }
      ctx.textAlign="left";
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac2)try{ac2.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(201,169,106,0.45)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-rush-clip.webm">下载 4 秒战绩片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒战绩点火片";
}
""",
    ),
    "quote_deal": (
        """<div class="card">
  <div class="grid" style="margin-bottom:10px">
    <label class="muted">你提供的服务/产品<input id="svc" type="text" value="短视频剪辑与脚本包装" style="width:100%;margin-top:4px" oninput="gen()"></label>
    <label class="muted">目标客户/场景<input id="cli" type="text" value="本地餐饮小店" style="width:100%;margin-top:4px" oninput="gen()"></label>
    <label class="muted">心里基准价（元）<input id="base" type="number" value="1800" min="1" style="width:100%;margin-top:4px" oninput="gen()"></label>
    <label class="muted">预计交付周期<input id="days" type="text" value="5 天内交付" style="width:100%;margin-top:4px" oninput="gen()"></label>
  </div>
  <div class="grid" id="tiers" style="margin:12px 0"></div>
  <div class="card" style="background:var(--panel);box-shadow:none;padding:12px;margin-bottom:12px">
    <div class="muted" style="font-size:12px;margin-bottom:4px">直接发微信的成交话术：</div>
    <div id="wx" style="line-height:1.65;white-space:pre-line"></div>
  </div>
  <div class="row" style="justify-content:flex-start;flex-wrap:wrap">
    <button class="btn" id="cpBtn" onclick="cp()">复制报价</button>
    <button class="btn" onclick="toDeal()">转成交卡</button>
    <button class="btn" onclick="export3TierQuote()">直出三档报价单 PNG</button>
    <button class="btn" id="qdVidBtn" onclick="qdRecVideo()">录 3.5 秒报价短片</button>
    <button class="btn btn-ghost" onclick="dl()">保存报价单</button>
  </div>
  <div id="qdVidBox" style="margin-top:10px"></div>
</div>""",
        r"""let fullCopy="",quoteHtml="",lastDeal={};
function gen(){
  const svc=(document.getElementById("svc").value||"定制服务").trim();
  const cli=(document.getElementById("cli").value||"客户").trim();
  const b=Math.max(100,+document.getElementById("base").value||1000);
  const days=(document.getElementById("days").value||"5 天内").trim();
  const t1=Math.round(b*0.7/10)*10,t2=Math.round(b/10)*10,t3=Math.round(b*1.6/10)*10;
  const arr=[
    ["基础启动版",t1,"解决眼前急需：核心交付物 + 1 轮细节调整"],
    ["推荐成交版",t2,"最稳性价比：完整交付 + 2 轮调整 + 落地使用说明"],
    ["省心全包版",t3,"一步到位：优先加急 + 3 轮调整 + 30 天内复盘优化"]
  ];
  const box=document.getElementById("tiers");box.innerHTML="";
  arr.forEach(([n,p,d],i)=>{
    const el=document.createElement("div");el.className="card";
    if(i===1)el.style.borderColor="var(--accent)";
    el.innerHTML=`<span class="badge">${i===1?"主推 · ":""}${n}</span><div class="price" style="font-size:24px;margin:6px 0">¥${p}</div><div class="muted" style="line-height:1.55">${d}</div>`;
    box.appendChild(el);
  });
  const wx=`${cli}你好，关于「${svc}」，我按不同投入程度整理了 3 档方案（${days}）：\n1）基础启动版 ¥${t1}：先把核心结果跑通\n2）推荐成交版 ¥${t2}：完整交付+2轮调整，绝大多数客户选这档\n3）省心全包版 ¥${t3}：优先加急+后续复盘\n\n你看看这次更看重哪一档？确认后我先发简洁确认单，马上帮你排期。`;
  document.getElementById("wx").textContent=wx;
  fullCopy=wx;
  lastDeal={sourceTitle:"报价单",badge:"定制报价",seal:"报价",title:svc,subtitle:`${cli} · ${days}`,points:arr.map(([n,p,d])=>`${n} ¥${p}：${d.replace(/：/g," ")}`).join("\n"),price:`¥${t2}`};
  quoteHtml=`<!doctype html><html lang='zh-CN'><meta charset='utf-8'><title>${svc} 报价方案</title><body style='font-family:sans-serif;max-width:720px;margin:40px auto;padding:0 18px;color:#0f172a'><h1>${svc} · 报价方案</h1><p style='color:#475569'>适用对象：${cli} · 交付周期：${days}</p><hr>${arr.map(([n,p,d])=>`<div style='border:1px solid #cbd5e1;border-radius:10px;padding:16px;margin:12px 0'><h3>${n} — ¥${p}</h3><p>${d}</p></div>`).join("")}<p style='color:#64748b;font-size:13px'>付款建议：确认方案付 50% 启动金，验收满意付 50% 尾款。</p></body></html>`;
}
function cp(){__museCopy(fullCopy);const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制报价",1600);}
let qdAC=null;
function qdSealPress(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    if(!qdAC) qdAC=new AC(); if(qdAC.state==="suspended") qdAC.resume();
    const now=qdAC.currentTime;
    const o=qdAC.createOscillator(), g=qdAC.createGain();
    o.type="sine"; o.frequency.setValueAtTime(125,now); o.frequency.exponentialRampToValueAtTime(42,now+0.11);
    g.gain.setValueAtTime(0.28,now); g.gain.exponentialRampToValueAtTime(0.001,now+0.14);
    o.connect(g); g.connect(qdAC.destination); o.start(now); o.stop(now+0.15);
    const buf=qdAC.createBuffer(1,Math.floor(qdAC.sampleRate*0.045),qdAC.sampleRate);
    const ch=buf.getChannelData(0); for(let i=0;i<ch.length;i++) ch[i]=(Math.random()*2-1)*Math.exp(-i/(ch.length*0.35));
    const ns=qdAC.createBufferSource(); ns.buffer=buf;
    const flt=qdAC.createBiquadFilter(); flt.type="bandpass"; flt.frequency.value=1800; flt.Q.value=1.4;
    const ng=qdAC.createGain(); ng.gain.setValueAtTime(0.16,now); ng.gain.exponentialRampToValueAtTime(0.001,now+0.045);
    ns.connect(flt); flt.connect(ng); ng.connect(qdAC.destination); ns.start(now);
    const c=qdAC.createOscillator(), cg=qdAC.createGain();
    c.type="triangle"; c.frequency.setValueAtTime(659.25,now+0.07);
    cg.gain.setValueAtTime(0.001,now+0.07); cg.gain.linearRampToValueAtTime(0.075,now+0.09); cg.gain.exponentialRampToValueAtTime(0.0008,now+0.42);
    c.connect(cg); cg.connect(qdAC.destination); c.start(now+0.07); c.stop(now+0.44);
  }catch(_e){}
}
function toDeal(){qdSealPress();__museToDealCard(lastDeal);}
function dl(){const url=URL.createObjectURL(new Blob([quoteHtml],{type:"text/html;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="报价方案.html";document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);}
async function qdRecVideo(){
  const btn=document.getElementById("qdVidBtn"), box=document.getElementById("qdVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 3.5s 报价短片...";
  try{
    const d=lastDeal||{};
    const title=(d.title||d.project||d.item||document.querySelector('input[type="text"]')?.value||"定制方案报价").slice(0,26);
    const client=(d.client||d.customer||"尊敬的客户").slice(0,20);
    const rawNum=Number(d.price||d.amount||d.total||d.mid||d.base||0);
    const mid=rawNum>0?Math.round(rawNum):12800;
    const low=Math.round(mid*0.78), high=Math.round(mid*1.38);
    const fmt=n=>"¥"+Math.round(n).toLocaleString("zh-CN");
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    const thud=ac.createOscillator(), thudG=ac.createGain();
    thud.type="sine"; thud.frequency.setValueAtTime(135,now+1.55); thud.frequency.exponentialRampToValueAtTime(42,now+1.78);
    thudG.gain.setValueAtTime(0.0001,now+1.55); thudG.gain.linearRampToValueAtTime(0.32,now+1.57); thudG.gain.exponentialRampToValueAtTime(0.0001,now+1.82);
    thud.connect(thudG); thudG.connect(dest); thudG.connect(ac.destination); thud.start(now+1.55); thud.stop(now+1.85);
    [523.25,659.25,783.99,1046.5].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="triangle"; o.frequency.setValueAtTime(f,now+1.62+i*0.09);
      g.gain.setValueAtTime(0.0001,now+1.62+i*0.09); g.gain.linearRampToValueAtTime(0.11,now+1.65+i*0.09); g.gain.exponentialRampToValueAtTime(0.0001,now+3.2);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now+1.62+i*0.09); o.stop(now+3.25);
    });
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=3500;
    const tiers=[
      {name:"基础版",price:low,desc:"核心交付 · 标准周期",dark:false,x:96},
      {name:"推荐版",price:mid,desc:"全案打磨 · 优先排期",dark:true,x:462},
      {name:"旗舰版",price:high,desc:"深度定制 · 专属护航",dark:false,x:828}
    ];
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        ctx.fillStyle="#f6f1e7"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="#3f6659"; ctx.lineWidth=3; ctx.strokeRect(32,32,1216,656);
        ctx.strokeStyle="#c9a96a"; ctx.lineWidth=1.5; ctx.strokeRect(44,44,1192,632);
        ctx.fillStyle="#3f6659"; ctx.font="600 18px sans-serif"; ctx.fillText("璇玑 · 三档方案报价单",86,98);
        ctx.fillStyle="#1f2a24"; ctx.font="700 38px serif"; ctx.fillText(title,86,154);
        ctx.fillStyle="#6c756d"; ctx.font="400 20px sans-serif"; ctx.fillText("致："+client+"  ·  "+new Date().toLocaleDateString("zh-CN"),86,192);
        ctx.strokeStyle="rgba(201,169,106,0.65)"; ctx.beginPath(); ctx.moveTo(86,216); ctx.lineTo(1194,216); ctx.stroke();
        tiers.forEach((t,idx)=>{
          const tp=Math.max(0,Math.min(1,(el-180*idx)/520));
          const ease=1-Math.pow(1-tp,3);
          ctx.save(); ctx.globalAlpha=ease; ctx.translate(0,(1-ease)*28);
          ctx.fillStyle=t.dark?"#264238":"#fbf8f2";
          ctx.strokeStyle=t.dark?"#c9a96a":"rgba(63,102,89,0.28)"; ctx.lineWidth=t.dark?2.5:1.5;
          ctx.fillRect(t.x,252,336,348); ctx.strokeRect(t.x,252,336,348);
          ctx.fillStyle=t.dark?"#e8d5a8":"#3f6659"; ctx.font="600 22px sans-serif"; ctx.fillText(t.name,t.x+28,308);
          const curVal=Math.round(t.price*Math.min(1,Math.max(0,(el-220*idx)/1100)));
          ctx.fillStyle=t.dark?"#f6f1e7":"#1f2a24"; ctx.font="700 42px serif"; ctx.fillText(fmt(curVal),t.x+28,392);
          ctx.fillStyle=t.dark?"rgba(246,241,231,0.78)":"#5f6b63"; ctx.font="400 18px sans-serif"; ctx.fillText(t.desc,t.x+28,448);
          ctx.fillStyle=t.dark?"#c9a96a":"#3f6659"; ctx.fillRect(t.x+28,486,96,3);
          ctx.fillStyle=t.dark?"rgba(232,213,168,0.85)":"#6c756d"; ctx.font="400 16px sans-serif";
          ctx.fillText(t.dark?"最受客户青睐 · 性价比之选":"明码标价 · 零隐形增项",t.x+28,536);
          ctx.restore();
        });
        if(el>1520){
          const sp=Math.min(1,(el-1520)/220);
          const sc=1.9-0.9*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1090,148); ctx.rotate(-0.18); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.4);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4; ctx.strokeRect(-48,-48,96,96);
          ctx.strokeStyle="rgba(184,59,42,0.55)"; ctx.lineWidth=1.5; ctx.strokeRect(-40,-40,80,80);
          ctx.fillStyle="#b83b2a"; ctx.font="700 32px serif"; ctx.textAlign="center"; ctx.fillText("报价",0,-4);
          ctx.font="600 18px serif"; ctx.fillText("璇玑印",0,28);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif"; ctx.fillText("本地即时生成 · 音频与画面一体直出",86,646);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await done; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML='<video controls playsinline autoplay loop style="width:100%;max-width:560px;border-radius:12px;border:1px solid rgba(63,102,89,0.25);display:block;margin-bottom:8px" src="'+url+'"></video><a class="btn" href="'+url+'" download="xuanji-quote-clip.webm">下载 .webm 报价短片</a>';
  }catch(err){box.innerHTML='<div class="muted">录制失败：'+(err&&err.message||err)+'</div>';}
  finally{btn.disabled=false; btn.textContent="录 3.5 秒报价短片";}
}
gen();
""",
    ),
    "resume_star": (
        """<div class="card">
  <label class="muted">目标岗位<input id="role" type="text" value="运营专员 / 项目统筹" style="width:100%;margin:6px 0 10px" oninput="gen()"></label>
  <label class="muted">贴一段你原来写的大白话经历：</label>
  <textarea id="raw" rows="3" style="width:100%;margin:6px 0 10px">负责跟进客户需求、整理报表和协调团队进度，把事情按时做完。</textarea>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px">
    <button class="btn" onclick="gen()">重写亮点</button>
    <button class="btn" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="rsVidBtn" onclick="rsRecVideo()">录 4 秒高光履历片</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制亮点</button>
  </div>
  <div id="out" class="grid"></div>
  <div id="rsVidBox" style="margin-top:10px"></div>
</div>""",
        r"""let last="";
function gen(){
  const role=(document.getElementById("role").value||"目标岗位").trim();
  const raw=(document.getElementById("raw").value||"负责核心业务推进").trim().replace(/\s+/g," ");
  const core=raw.slice(0,36);
  const cards=[
    ["结果导向版（推荐放第一条）",`围绕「${role}」核心目标，重构「${core}」流程，将原本分散的口头沟通沉淀为标准化清单，返工率下降 [填%]、平均交付周期缩短 [填] 天。`],
    ["数字提效版（适合复试细聊）",`独立承接 ${core} 全链路协同，对接 [填] 个关键角色并建立节点预警机制，确保关键任务按期达成率稳定在 [填95%] 以上。`],
    ["60 秒面试自我介绍",`面试官您好，我申请的是${role}。过去我主要负责「${core}」这类需要把混乱变清晰的工作，擅长先拆节点、用数据和结果推进落地。今天来最想听听团队目前最急需解决哪一块。`],
    ["高频追问：你最大的优势是什么？",`面对多方拉扯、需求模糊的任务时，我不会等所有条件完美才动，而是先定验收标准、列清风险点，确保事情能稳稳落地不掉链子。`]
  ];
  const box=document.getElementById("out");box.innerHTML="";
  last=cards.map(([k,v])=>`【${k}】\n${v}`).join("\n\n");
  cards.forEach(([k,v])=>{
    const d=document.createElement("div");d.className="card";d.style.background="var(--panel)";d.style.boxShadow="none";
    d.innerHTML=`<span class="badge">${k}</span><p style="margin:8px 0 10px;line-height:1.65">${v}</p><button class="btn btn-ghost">复制这一条</button>`;
    d.querySelector("button").onclick=()=>{__museCopy(v);const b=d.querySelector("button");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制这一条",1400);};
    box.appendChild(d);
  });
}
function toDeal(){const role=(document.getElementById("role").value||"核心岗位").trim();const raw=(document.getElementById("raw").value||"").trim().replace(/\s+/g," ").slice(0,48);__museToDealCard({sourceTitle:"简历亮点",badge:"个人名片",seal:"精选",title:`${role}\n能力亮点`,subtitle:raw||"结果导向 · 稳步交付",points:last.split("\n").filter(Boolean).slice(0,3).join("\n").slice(0,120),price:""});}
function cp(){__museCopy(last);const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制亮点",1600);}
async function rsRecVideo(){
  const btn=document.getElementById("rsVidBtn"),box=document.getElementById("rsVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const role=(document.getElementById("role").value||"核心岗位").trim();
  const raw=(document.getElementById("raw").value||"全链路推进关键项目落地").trim().replace(/\s+/g," ");
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [261.63,329.63,392.0,523.25,659.25].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.15+i*0.58;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.065,t+0.04);g.gain.exponentialRampToValueAtTime(0.001,t+1.0);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+1.05);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2700000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const star=[
    ["S · 场景定位","围绕「"+role+"」重构核心流程"],
    ["T · 关键攻坚",raw.slice(0,26)],
    ["A · 标准提效","沉淀 SOP 清单与节点预警机制"],
    ["R · 量化成果","返工率下降 · 关键交付率 ≥95%"]
  ];
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#e8decb");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · STAR 简历高光名片",92,112);
      ctx.fillStyle="#1f2924";ctx.font="800 44px serif";ctx.fillText(role.slice(0,22),92,174);
      ctx.fillStyle="#c9a96a";ctx.fillRect(92,194,Math.min(1096,el*960),3);
      star.forEach((it,i)=>{
        const st=0.35+i*0.58;
        if(el>st){
          const a=Math.min(1,(el-st)/0.35),col=i%2,row=Math.floor(i/2);
          const x=92+col*556,y=236+row*184;
          ctx.globalAlpha=a;
          ctx.fillStyle="#ffffff";ctx.strokeStyle="rgba(63,102,89,0.35)";ctx.lineWidth=2;
          ctx.beginPath();ctx.roundRect(x,y,532,154,16);ctx.fill();ctx.stroke();
          ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText(it[0],x+24,y+52);
          ctx.fillStyle="#2c261f";ctx.font="600 24px sans-serif";ctx.fillText(it[1].slice(0,20),x+24,y+106);
        }
      });
      ctx.globalAlpha=1;
      if(el>2.9){
        const sp=Math.min(1,(el-2.9)/0.25);
        ctx.save();ctx.translate(1118,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("录用",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-resume-star-clip.webm">下载 4 秒履历片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒高光履历片";
}
gen();
""",
    ),
    "viral_script": (
        """<div class="card">
  <div class="grid" style="margin-bottom:10px">
    <label class="muted">视频/图文主题<input id="tp" type="text" value="普通人下班后多赚一份钱" style="width:100%;margin-top:4px" oninput="gen()"></label>
    <label class="muted">给谁看<input id="aud" type="text" value="想改变现状的上班族" style="width:100%;margin-top:4px" oninput="gen()"></label>
  </div>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px">
    <button class="btn" onclick="gen()">生成脚本</button>
    <button class="btn" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="vsVidBtn" onclick="vsRecVideo()">录 4 秒口播钩子片</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制脚本</button>
  </div>
  <div id="out" class="card" style="background:var(--panel);box-shadow:none;white-space:pre-line;line-height:1.75"></div>
  <div id="vsVidBox" style="margin-top:10px"></div>
</div>""",
        r"""let last="";
function gen(){
  const tp=(document.getElementById("tp").value||"这个痛点").trim();
  const aud=(document.getElementById("aud").value||"普通人").trim();
  last=`【5 个高点击标题备选】
1. 别再瞎折腾了！关于「${tp}」，90% 的${aud}都踩过这 1 个坑
2. 如果早点知道「${tp}」的正确顺序，我至少少走 1 年弯路
3. 为什么越努力越没结果？讲透「${tp}」最狠的一招
4. 花 60 秒看完，${aud}也能立刻上手「${tp}」
5. 亲测有效的极简办法：把「${tp}」拆成 3 步就能启动

【60 秒口播正文】
[0-3 秒钩子] 你是不是也卡在「${tp}」里，越想越焦虑？先别划走，错不在你，是方法太重了。
[4-18 秒痛点共鸣] 绝大多数${aud}一上来就想做到满分，结果准备三天、放弃在第一步。
[19-45 秒核心干货] 其实只做 3 件小事：第一，砍掉 80% 没必要的准备；第二，今天先交出 1 个能给别人看的小结果；第三，用反馈代替空想。
[46-60 秒行动引导] 你现在卡在哪一步？打在评论区，我按你的情况直接回你第一步怎么动。

【置顶评论】
想直接抄作业的，评论「开始」我把自查清单发你。`;
  document.getElementById("out").textContent=last;
}
function toDeal(){const tp=(document.getElementById("tp").value||"干货分享").trim();const aud=(document.getElementById("aud").value||"目标读者").trim();__museToDealCard({sourceTitle:"爆款脚本",badge:"精选内容",seal:"爆款",title:tp,subtitle:`专为${aud}整理`,points:`砍掉无效准备，先跑通最小结果\n用真实反馈代替空想与焦虑\n评论「开始」领完整自查清单`,price:""});}
function cp(){__museCopy(last);const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制脚本",1600);}
async function vsRecVideo(){
  const btn=document.getElementById("vsVidBtn"),box=document.getElementById("vsVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const tp=(document.getElementById("tp").value||"这个痛点").trim();
  const aud=(document.getElementById("aud").value||"普通人").trim();
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [261.63,329.63,392.0,523.25].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain();
      o.type=i%2===0?"triangle":"sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,ac.currentTime+i*0.18);
      g.gain.exponentialRampToValueAtTime(0.06,ac.currentTime+i*0.18+0.08);
      g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+3.9);
      o.connect(g);g.connect(dst);o.start(ac.currentTime+i*0.18);o.stop(ac.currentTime+4.0);
    });
    [0.3,1.3,2.3,3.15].forEach(t=>{
      const o=ac.createOscillator(),g=ac.createGain();
      o.type="sine";o.frequency.setValueAtTime(880,ac.currentTime+t);o.frequency.exponentialRampToValueAtTime(420,ac.currentTime+t+0.07);
      g.gain.setValueAtTime(0.001,ac.currentTime+t);g.gain.linearRampToValueAtTime(0.09,ac.currentTime+t+0.01);g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+t+0.09);
      o.connect(g);g.connect(dst);o.start(ac.currentTime+t);o.stop(ac.currentTime+t+0.1);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2800000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const steps=["01 砍掉 80% 无效准备","02 今天交出 1 个可见结果","03 用真实反馈代替空想"];
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#14201c");bg.addColorStop(1,"#20332c");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.fillStyle="#f6f1e7";ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;
      ctx.beginPath();ctx.roundRect(56,52,1168,616,24);ctx.fill();ctx.stroke();
      ctx.fillStyle="#3f6659";ctx.fillRect(56,52,1168,10);
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · 60 秒爆款口播提词分镜",96,118);
      ctx.fillStyle="#8a7452";ctx.font="600 20px sans-serif";ctx.fillText("受众："+aud,96,154);
      const ringP=Math.min(1,el/3.0);
      ctx.strokeStyle="rgba(63,102,89,0.18)";ctx.lineWidth=8;ctx.beginPath();ctx.arc(1110,124,38,0,Math.PI*2);ctx.stroke();
      ctx.strokeStyle="#c9a96a";ctx.beginPath();ctx.arc(1110,124,38,-Math.PI/2,-Math.PI/2+Math.PI*2*ringP);ctx.stroke();
      ctx.fillStyle="#2c261f";ctx.font="700 22px sans-serif";ctx.textAlign="center";
      ctx.fillText(Math.max(1,Math.ceil(3-el))+"s",1110,132);ctx.textAlign="left";
      ctx.globalAlpha=Math.min(1,el/0.6);
      ctx.fillStyle="#1f2924";ctx.font="800 44px serif";
      ctx.fillText(("「"+tp+"」黄金 3 秒钩子").slice(0,22),96,244);
      ctx.fillStyle="#c9a96a";ctx.fillRect(96,262,Math.min(540,el*420),4);
      if(el>0.7){
        ctx.globalAlpha=Math.min(1,(el-0.7)/0.5);
        ctx.fillStyle="#3a4540";ctx.font="600 28px sans-serif";
        ctx.fillText("你是不是也卡在「"+tp.slice(0,14)+"」里，越想越焦虑？",96,332);
        ctx.fillText("先别划走，错不在你，是方法太重了。",96,378);
      }
      steps.forEach((s,idx)=>{
        const st=1.45+idx*0.42;
        if(el>st){
          const a=Math.min(1,(el-st)/0.35);
          ctx.globalAlpha=a;
          const x=96+idx*366;
          ctx.fillStyle="#eef3f0";ctx.strokeStyle="#3f6659";ctx.lineWidth=1.5;
          ctx.beginPath();ctx.roundRect(x,438,342,116,14);ctx.fill();ctx.stroke();
          ctx.fillStyle="#264037";ctx.font="700 22px sans-serif";ctx.fillText(s,x+22,504);
        }
      });
      ctx.globalAlpha=1;
      ctx.fillStyle="#7b6d5b";ctx.font="500 20px sans-serif";ctx.fillText("置顶引导：评论「开始」领完整自查清单",96,620);
      if(el>2.9){
        const sp=Math.min(1,(el-2.9)/0.25);
        ctx.save();ctx.translate(1090,575);ctx.scale(1.4-0.4*sp,1.4-0.4*sp);ctx.rotate(-0.12);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("开拍",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-viral-hook-clip.webm">下载 4 秒口播片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒口播钩子片";
}
gen();
""",
    ),
    "risk_check": (
        """<div class="card">
  <label class="muted">粘贴租房/外包/合作/采购条款或聊天承诺（纯本地扫描，不上传）：</label>
  <textarea id="txt" rows="5" style="width:100%;margin:8px 0 10px">乙方需先全额垫付，甲方不满意可无限次修改，且所有版权无偿归甲方；合同自动续费，提前退租不退押金，违约金按合同总额 50% 计算。</textarea>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px">
    <button class="btn" onclick="scan()">扫坑</button>
    <button class="btn" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="rkVidBtn" onclick="rkRecVideo()">录 4 秒避坑预警片</button>
    <button class="btn btn-ghost" id="cpBtn" onclick="cp()">复制话术</button>
  </div>
  <div id="res"></div>
  <div id="rkVidBox" style="margin-top:10px"></div>
</div>""",
        r"""const RISKS=[
  {k:["无限次修改","修改至满意","不限次数"],lv:"高风险",why:"容易陷入无底洞返工，时间成本失控。",ask:"我们把免费修改明确为 2 轮以内，超出部分按工作量另计可以吗？"},
  {k:["全额预付","先全额","垫付"],lv:"高风险",why:"资金单边暴露，对方拖延或反悔很难追回。",ask:"能否改成阶段付款：启动 50%，验收满意付 50%？"},
  {k:["不退押金","押金不退","概不退还"],lv:"高风险",why:"退出成本极高，一旦有变动直接损失本金。",ask:"正常履约或提前 30 天通知退出的情况下，押金退还条件麻烦写清楚。"},
  {k:["自动续费","默认续期"],lv:"中风险",why:"到期容易被默默扣款，维权费劲。",ask:"可以改成到期双方确认再续费，或者续费前 7 天邮件/微信提醒吗？"},
  {k:["违约金","50%","100%","双倍"],lv:"高风险",why:"违约比例过高，容易被单方拿捏。",ask:"违约金比例建议对等并控制在合同金额 10%-20% 以内，您看方便调整吗？"},
  {k:["版权","著作权","无偿归","全部归甲方"],lv:"中风险",why:"尾款未付或废稿都被拿走，失去谈判筹码。",ask:"能否约定“结清全部款项后，对应成品的使用权/著作权转移给甲方”？"},
  {k:["口头","到时候再说","大概","尽快"],lv:"中风险",why:"措辞太虚，真出纠纷没有判断标准。",ask:"这几个时间点和验收标准，咱们补一句具体日期和量化说明吧？"}
];
let askTxt="整体没问题，咱们把交付标准、修改次数和付款退款节点书面确认一下就可以推进啦。";
function scan(){
  const s=(document.getElementById("txt").value||"").trim();
  const hits=RISKS.filter(r=>r.k.some(kw=>s.includes(kw)));
  const box=document.getElementById("res");
  if(!hits.length){
    box.innerHTML=`<div class="card" style="background:var(--panel);box-shadow:none">未扫到常见高频坑词，但签字前仍建议逐条核对：付款节点、交付日期、违约责任是否对等。</div>`;
    askTxt="整体条款看下来挺清晰，我们再核对一遍付款日期和验收标准就可以定下来。";
    return;
  }
  askTxt="整体合作很期待，为了让双方后面都省心，签字前我想再书面确认这几点：\n"+hits.map((h,i)=>`${i+1}. ${h.ask}`).join("\n");
  box.innerHTML=`<div class="badge" style="margin-bottom:10px">共扫出 ${hits.length} 处需确认风险</div>`+hits.map(h=>`<div class="card" style="background:var(--panel);box-shadow:none;margin-bottom:8px;padding:12px"><strong>[${h.lv}] ${h.k[0]}类条款</strong><div class="muted" style="margin:4px 0">${h.why}</div><div style="font-size:13.5px">建议追问：${h.ask}</div></div>`).join("")+`<div class="muted" style="margin-top:8px;font-size:12px">提示：本工具为常见条款关键字辅助自查，不构成正式法律意见。</div>`;
}
function toDeal(){const s=(document.getElementById("txt").value||"").trim();const hits=RISKS.filter(r=>r.k.some(kw=>s.includes(kw)));__museToDealCard({sourceTitle:"避坑自查",badge:"合作清单",seal:"自查",title:`合作前必看\n${hits.length?hits.length+" 条避坑确认":"条款安全核对"}`,subtitle:"签字前书面确认 · 少踩返工大坑",points:hits.length?hits.slice(0,3).map(h=>h.ask).join("\n"):"明确交付标准与时间节点\n确认修改轮次与超额费用\n约定阶段付款与验收规则",price:""});}
function cp(){__museCopy(askTxt);const b=document.getElementById("cpBtn");b.textContent="✓ 已复制追问话术";setTimeout(()=>b.textContent="复制话术",1600);}
async function rkRecVideo(){
  const btn=document.getElementById("rkVidBtn"),box=document.getElementById("rkVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const s=(document.getElementById("txt").value||"").trim();
  const hits=RISKS.filter(r=>r.k.some(kw=>s.includes(kw)));
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [392.0,329.63,293.66,440.0].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.2+i*0.72;
      o.type="sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.075,t+0.02);g.gain.exponentialRampToValueAtTime(0.001,t+0.45);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.5);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2700000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const top3=(hits.length?hits:[{lv:"安全",k:["常规核对"],ask:"明确付款节点、交付日期与验收标准"}]).slice(0,3);
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#161c1a");bg.addColorStop(1,"#232d29");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#c9a96a";ctx.font="700 22px serif";ctx.fillText("璇玑 · 合同条款本地避坑预警",92,112);
      ctx.fillStyle="#f6f1e7";ctx.font="800 44px serif";ctx.fillText(hits.length?"检出 "+hits.length+" 处需书面确认风险":"未命中高频坑词 · 仍建议核对节点",92,176);
      top3.forEach((h,i)=>{
        const st=0.45+i*0.72;
        if(el>st){
          const a=Math.min(1,(el-st)/0.35),y=228+i*126;
          ctx.globalAlpha=a;
          ctx.fillStyle="rgba(246,241,231,0.08)";ctx.strokeStyle=h.lv==="高风险"?"#d15b47":"#c9a96a";ctx.lineWidth=2;
          ctx.beginPath();ctx.roundRect(92,y,1096,104,14);ctx.fill();ctx.stroke();
          ctx.fillStyle=h.lv==="高风险"?"#f08c7a":"#e4c88c";ctx.font="700 22px sans-serif";ctx.fillText("["+h.lv+"] "+h.k[0]+"类条款",120,y+40);
          ctx.fillStyle="#f6f1e7";ctx.font="500 24px sans-serif";ctx.fillText("建议追问："+h.ask.slice(0,38),120,y+80);
        }
      });
      ctx.globalAlpha=1;
      if(el>2.9){
        const sp=Math.min(1,(el-2.9)/0.25);
        ctx.save();ctx.translate(1118,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#d15b47";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#d15b47";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("避坑",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(201,169,106,0.45)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-risk-check-clip.webm">下载 4 秒预警片</a></div>`;
  btn.disabled=false;btn.textContent="录 4 秒避坑预警片";
}
scan();
""",
    ),
    "today_meal": (
        """<div class="card">
  <div class="row" style="margin-bottom:10px;justify-content:flex-start">
    <button class="btn" onclick="roll()">换一道菜</button>
    <button class="btn btn-ghost" onclick="copyList()">复制清单</button>
    <button class="btn btn-ghost" id="tmVidBtn" onclick="tmRecVideo()">录 4 秒今日开饭片</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
  </div>
  <div id="meal" class="price" style="margin:6px 0"></div>
  <div id="ing" class="muted" style="line-height:1.7"></div>
  <div id="tip" class="muted" style="margin-top:8px;font-size:13px"></div>
  <div id="tmVidBox" style="margin-top:10px"></div>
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
function copyList(){const [n,ing]=M[cur];const tx=`今天吃：${n}\n买菜清单：${ing}`;__museCopy(tx);document.getElementById("tip").textContent="✓ 已复制，直接去微信粘贴就行";}
function toDeal(){const [n,ing,t]=M[cur];__museToDealCard({sourceTitle:"今天吃啥",badge:"今日食谱",seal:"开饭",title:n,subtitle:t,points:`备料：${ing}\n${t}`,price:""});}
document.addEventListener("keydown",e=>{if((e.key==="r"||e.key==="R")&&e.target.tagName!=="INPUT")roll();});
async function tmRecVideo(){
  const btn=document.getElementById("tmVidBtn"),box=document.getElementById("tmVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const [dish,ing,tip]=M[cur];
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [392.0,440.0,523.25,659.25,783.99].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.2+i*0.48;
      o.type="sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.07,t+0.02);g.gain.exponentialRampToValueAtTime(0.001,t+0.6);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.65);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f7f1e6");bg.addColorStop(1,"#ece0cc");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.save();ctx.translate(250,360);
      ctx.fillStyle="#ffffff";ctx.strokeStyle="#c9a96a";ctx.lineWidth=5;ctx.beginPath();ctx.arc(0,0,136,0,Math.PI*2);ctx.fill();ctx.stroke();
      ctx.strokeStyle="#3f6659";ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,112,-Math.PI/2,-Math.PI/2+Math.PI*2*p);ctx.stroke();
      ctx.fillStyle="#3f6659";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("今日",0,-10);ctx.fillText("拍板",0,34);
      ctx.restore();ctx.textAlign="left";
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑食单 · 告别选择困难",440,148);
      ctx.fillStyle="#2a221b";ctx.font="800 54px serif";ctx.fillText(dish,440,236);
      ctx.fillStyle="#c9a96a";ctx.fillRect(440,262,Math.min(720,el*640),3);
      if(el>0.6){
        ctx.globalAlpha=Math.min(1,(el-0.6)/0.4);
        ctx.fillStyle="rgba(63,102,89,0.08)";ctx.beginPath();ctx.roundRect(440,308,730,108,16);ctx.fill();
        ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("买菜备料",468,348);
        ctx.fillStyle="#2c261f";ctx.font="600 26px sans-serif";ctx.fillText(ing.slice(0,28),468,392);
      }
      if(el>1.4){
        ctx.globalAlpha=Math.min(1,(el-1.4)/0.4);
        ctx.fillStyle="#6c5e4e";ctx.font="600 28px sans-serif";ctx.fillText("亮点："+tip,440,486);
      }
      ctx.globalAlpha=1;
      if(el>2.8){
        const sp=Math.min(1,(el-2.8)/0.25);
        ctx.save();ctx.translate(1112,578);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.12);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("开饭",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML="<video controls autoplay loop playsinline src='"+url+"' style='width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)'></video><div style='margin-top:6px'><a class='btn btn-ghost' href='"+url+"' download='xuanji-today-meal-clip.webm'>下载 4 秒开饭片</a></div>";
  btn.disabled=false;btn.textContent="录 4 秒今日开饭片";
}
show(Math.floor(Math.random()*M.length));""",
    ),
    "eq_reply": (
        """<div id="eqVidBox" style="margin-bottom:10px"></div><div class="grid" id="eg"></div>""",
        """const ITEMS=[
  ["礼貌拒绝帮忙","谢谢想到我呀，不过这周手头事情排得比较满，怕接了做不好耽误你。下次有空我一定优先帮你！"],
  ["温柔催进度","哈喽～跟进一下咱们之前聊的那件事，目前进展到哪一步啦？需要我配合随时跟我说。"],
  ["婉拒借钱","不好意思啊，最近我自己资金也在周转期，手头实在腾不出来，真的帮不上这个忙。"],
  ["被催婚/问工资","谢谢关心呀，现在挺满意自己的节奏，有好消息一定第一个告诉你。"],
  ["朋友吐槽安慰","听完觉得你真的挺不容易的，换我肯定也烦。你想先歇会儿，还是我陪你一起吐槽/想办法？"],
  ["客户嫌贵","完全理解你的预算考虑！这个价格包含完整交付和后续调整，如果你愿意简化部分范围，我们也可以做个更轻量的方案。"]
];
async function eqRecVideo(title,body,btn){
  const box=document.getElementById("eqVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [329.63,392.0,493.88,587.33].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.2+i*0.65;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.06,t+0.04);g.gain.exponentialRampToValueAtTime(0.001,t+1.0);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+1.05);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const l1=body.slice(0,22),l2=body.slice(22,44),l3=body.slice(44,66);
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#e6dfd1");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · 高情商体面话术卡",92,116);
      ctx.fillStyle="#1f2924";ctx.font="800 44px serif";ctx.fillText("场景："+title,92,182);
      if(el>0.4){
        ctx.globalAlpha=Math.min(1,(el-0.4)/0.45);
        ctx.fillStyle="#3f6659";ctx.beginPath();ctx.roundRect(92,232,1096,296,22);ctx.fill();
        ctx.fillStyle="#f6f1e7";ctx.font="600 32px sans-serif";
        ctx.fillText(l1,134,316);
        if(l2)ctx.fillText(l2,134,380);
        if(l3)ctx.fillText(l3,134,444);
      }
      ctx.globalAlpha=1;
      ctx.fillStyle="#7c6d58";ctx.font="500 22px sans-serif";ctx.fillText("温和守边界 · 不内耗不伤和气",92,602);
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1112,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("稳妥",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML="<div class='card' style='margin-bottom:10px'><video controls autoplay loop playsinline src='"+url+"' style='width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)'></video><div style='margin-top:6px'><a class='btn btn-ghost' href='"+url+"' download='xuanji-eq-reply-clip.webm'>下载 4 秒话术片</a></div></div>";
  btn.disabled=false;btn.textContent="录 4 秒话术片";
}
const eg=document.getElementById("eg");
ITEMS.forEach(([k,v],idx)=>{
  const c=document.createElement("div");c.className="card";
  c.innerHTML=`<span class="badge">${k}</span><p style="margin:10px 0 12px;line-height:1.65">${v}</p><div class="row" style="justify-content:flex-start"><button class="btn" id="cp-${idx}">复制发微信</button><button class="btn btn-ghost">录 4 秒话术片</button><button class="btn btn-ghost">转成交卡</button></div>`;
  const btns=c.querySelectorAll("button");
  btns[0].onclick=()=>{__museCopy(v);btns[0].textContent="✓ 已复制";setTimeout(()=>btns[0].textContent="复制发微信",1600);};
  btns[1].onclick=()=>eqRecVideo(k,v,btns[1]);
  btns[2].onclick=()=>{__museToDealCard({sourceTitle:"高情商回复",badge:"沟通话术",seal:"体面",title:k,subtitle:"温和守边界 · 直接照着用",points:v,price:""});};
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
  <div class="row" style="margin-top:12px;justify-content:flex-start"><button class="btn" id="cpBtn" onclick="cp()">复制结论</button><button class="btn btn-ghost" id="vcVidBtn" onclick="vcRecVideo()">录 4 秒理性账本片</button><button class="btn btn-ghost" onclick="toDeal()">转成交卡</button></div>
  <div id="vcVidBox" style="margin-top:10px"></div>
</div>""",
        """let last="",lastDeal={};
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
  lastDeal={sourceTitle:"值不值测算",badge:"理性消费",seal:"算账",title:`值不值\n工作 ${needH.toFixed(1)} 小时`,subtitle:`时薪 ¥${wage.toFixed(1)} · ${verdict}`,points:`商品价格 ¥${pr}\n预计使用 ${us} 次（每次 ¥${perUse.toFixed(1)}）\n结论：${verdict}`,price:`¥${pr}`};
}
function cp(){__museCopy(last);const b=document.getElementById("cpBtn");b.textContent="✓ 已复制";setTimeout(()=>b.textContent="复制结论",1500);}
function toDeal(){__museToDealCard(lastDeal);}
async function vcRecVideo(){
  const btn=document.getElementById("vcVidBtn"),box=document.getElementById("vcVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const outTxt=document.getElementById("out").textContent||"";
  const tipTxt=document.getElementById("tip").textContent||"";
  const pr=Math.max(0,+document.getElementById("pr").value||0);
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [329.63,392.0,523.25,659.25].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.18+i*0.55;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.065,t+0.03);g.gain.exponentialRampToValueAtTime(0.001,t+0.8);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.85);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#e9dfd0");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
      ctx.fillStyle="#3f6659";ctx.font="700 24px serif";ctx.fillText("璇玑 · 理性消费算账卡",96,118);
      ctx.fillStyle="#8a7452";ctx.font="600 22px sans-serif";ctx.fillText("标的标价：¥"+pr,96,158);
      ctx.fillStyle="#c9a96a";ctx.fillRect(96,182,Math.min(1088,el*920),3);
      ctx.fillStyle="#1f2924";ctx.font="800 44px serif";ctx.fillText(outTxt.slice(0,26),96,296);
      if(el>0.7){
        ctx.globalAlpha=Math.min(1,(el-0.7)/0.45);
        ctx.fillStyle="rgba(63,102,89,0.09)";ctx.beginPath();ctx.roundRect(96,356,1088,128,16);ctx.fill();
        ctx.fillStyle="#3f6659";ctx.font="600 28px sans-serif";ctx.fillText(tipTxt.slice(0,36),126,432);
      }
      ctx.globalAlpha=1;
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1112,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("明算",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML="<video controls autoplay loop playsinline src='"+url+"' style='width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)'></video><div style='margin-top:6px'><a class='btn btn-ghost' href='"+url+"' download='xuanji-value-check-clip.webm'>下载 4 秒算账片</a></div>";
  btn.disabled=false;btn.textContent="录 4 秒理性账本片";
}
c();""",
    ),
    "breath_relax": (
        """<div class="card" style="text-align:center;padding:34px 20px">
  <div id="orb" style="width:150px;height:150px;margin:8px auto 22px;border-radius:999px;background:radial-gradient(circle,var(--accent-soft),var(--card));border:2px solid var(--accent);display:grid;place-items:center;font-size:20px;font-weight:700;transition:transform 3.8s ease-in-out">准备</div>
  <div id="cnt" class="muted" style="margin-bottom:14px">已完成 0 轮 · 建议做 3 轮</div>
  <div class="row" style="justify-content:center;gap:8px;flex-wrap:wrap">
    <button class="btn" id="tg" onclick="toggle()">开始呼吸</button>
    <button class="btn btn-ghost" id="brVidBtn" onclick="brRecVideo()">录 4.5 秒呼吸引导片</button>
    <button class="btn btn-ghost" onclick="resetB()">重置</button>
  </div>
  <div id="brVidBox" style="margin-top:12px"></div>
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
document.addEventListener("keydown",e=>{if(e.code==="Space"&&e.target.tagName!=="INPUT"&&e.target.tagName!=="TEXTAREA"){e.preventDefault();toggle();}});
async function brRecVideo(){
  const btn=document.getElementById("brVidBtn"), box=document.getElementById("brVidBox");
  if(typeof MediaRecorder==="undefined"){ cnt.textContent="当前浏览器不支持录制短片"; return; }
  btn.disabled=true; btn.textContent="录制中 4.5s…"; cnt.textContent="正在合成 4-4-4 呼吸引导声画短片…";
  const cv=document.createElement("canvas"); cv.width=1280; cv.height=720; const x=cv.getContext("2d");
  const AC=window.AudioContext||window.webkitAudioContext;
  const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
  if(ac&&dest){
    const now=ac.currentTime;
    [220.0,329.63,440.0].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f,now);
      g.gain.setValueAtTime(0.001,now); g.gain.linearRampToValueAtTime(0.055/(i+1),now+1.4);
      g.gain.linearRampToValueAtTime(0.04/(i+1),now+3.0); g.gain.exponentialRampToValueAtTime(0.0006,now+4.45);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now); o.stop(now+4.5);
    });
  }
  const stream=cv.captureStream(30);
  if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
  const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:340px;border-radius:12px;border:1px solid rgba(63,102,89,0.35);background:#18201d"></video>`+
      `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-breath-clip.webm" style="text-decoration:none">下载呼吸引导短片 WebM</a></div>`;
    cnt.textContent="✓ 4.5 秒呼吸引导声画短片已直出，页内可循环跟练";
    btn.disabled=false; btn.textContent="录 4.5 秒呼吸引导片";
    if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
  };
  rec.start();
  const dur=4500, tStart=performance.now();
  function draw(now){
    const p=Math.min(1,(now-tStart)/dur);
    const phase=p<0.42?"吸气 · 慢入":(p<0.62?"屏息 · 沉静":"呼气 · 松开");
    const breath=p<0.42?(p/0.42):(p<0.62?1:1-(p-0.62)/0.38);
    x.fillStyle="#18201d"; x.fillRect(0,0,1280,720);
    x.strokeStyle="rgba(201,169,106,0.45)"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
    x.fillStyle="#c9a96a"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.textAlign="center";
    x.fillText("璇玑 · 静心呼吸引导",640,86);
    for(let k=3;k>=1;k--){
      const r=96+breath*118+k*32;
      x.beginPath(); x.arc(640,368,r,0,Math.PI*2);
      x.fillStyle=`rgba(63,102,89,${(0.11+0.06*(4-k)).toFixed(2)})`; x.fill();
      x.strokeStyle=`rgba(201,169,106,${(0.28+0.12*(4-k)).toFixed(2)})`; x.lineWidth=2; x.stroke();
    }
    x.fillStyle="#f6f1e7"; x.font="700 42px 'Noto Serif SC',serif"; x.fillText(phase,640,382);
    x.fillStyle="#a8c2b7"; x.font="500 20px 'Noto Sans SC',sans-serif";
    x.fillText("4 秒吸气 · 4 秒屏息 · 4 秒呼气",640,636);
    x.textAlign="left";
    if(p<1) requestAnimationFrame(draw); else rec.stop();
  }
  requestAnimationFrame(draw);
}""",
    ),
    "moments_copy": (
        """<div class="card">
  <label class="muted">写一件你刚完成的小事或想法：</label>
  <input id="topic" type="text" value="理顺了一件拖了好久的小事" style="width:100%;margin:8px 0 12px" oninput="gen()">
  <div id="mcVidBox" style="margin-bottom:10px"></div>
  <div class="grid" id="out"></div>
</div>""",
        """async function mcRecVideo(tag,body,btn){
  const box=document.getElementById("mcVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const tp=(document.getElementById("topic").value||"今天的小进展").trim();
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [220.0,277.18,329.63,440.0].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.15+i*0.45;
      o.type="sine";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.06,t+0.08);g.gain.exponentialRampToValueAtTime(0.001,t+2.2);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+2.3);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const l1=body.slice(0,22),l2=body.slice(22,44),l3=body.slice(44,66);
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#1c2a25");bg.addColorStop(1,"#2f473e");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.fillStyle="#f6f1e7";ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;
      ctx.beginPath();ctx.roundRect(120,64,1040,592,22);ctx.fill();ctx.stroke();
      ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · "+tag,172,138);
      ctx.fillStyle="#8a7452";ctx.font="600 20px sans-serif";ctx.fillText("主题："+tp.slice(0,26),172,174);
      ctx.fillStyle="#c9a96a";ctx.fillRect(172,196,Math.min(936,el*820),2);
      if(el>0.35){
        ctx.globalAlpha=Math.min(1,(el-0.35)/0.5);
        ctx.fillStyle="#24201b";ctx.font="700 36px serif";
        ctx.fillText(l1,172,292);
        if(l2)ctx.fillText(l2,172,362);
        if(l3)ctx.fillText(l3,172,432);
      }
      ctx.globalAlpha=1;
      ctx.fillStyle="#7b6d5b";ctx.font="500 20px sans-serif";ctx.fillText(new Date().toLocaleDateString()+"  ·  今日轻记",172,586);
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1056,556);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("定格",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML="<video controls autoplay loop playsinline src='"+url+"' style='width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)'></video><div style='margin-top:6px'><a class='btn btn-ghost' href='"+url+"' download='xuanji-moments-clip.webm'>下载 4 秒氛围片</a></div>";
  btn.disabled=false;btn.textContent="录 4 秒氛围片";
}
function gen(){
  const t=(document.getElementById("topic").value||"今天的小进展").trim();
  const list=[
    ["真诚分享版（朋友圈）",`今天把「${t}」稳稳搞定了。原来很多让人焦虑的事，真坐下来做 10 分钟就顺了一半。`],
    ["轻干货版（小红书）",`别再内耗了！我刚用最笨但最稳的方法把「${t}」理顺了，核心只有一句：先做出 60 分的草稿再改。`],
    ["低调凡尔赛版（私聊/群）",`小小汇报一下，今天总算把「${t}」拿下了，晚上终于可以安心放松啦。`]
  ];
  const box=document.getElementById("out");box.innerHTML="";
  list.forEach(([k,v])=>{
    const d=document.createElement("div");d.className="card";
    d.innerHTML=`<span class="badge">${k}</span><p style="margin:10px 0 12px;line-height:1.65">${v}</p><div class="row" style="justify-content:flex-start"><button class="btn">复制</button><button class="btn btn-ghost">录 4 秒氛围片</button><button class="btn btn-ghost">转成交卡</button></div>`;
    const btns=d.querySelectorAll("button");
    btns[0].onclick=()=>{__museCopy(v);btns[0].textContent="✓ 已复制";setTimeout(()=>btns[0].textContent="复制",1500);};
    btns[1].onclick=()=>mcRecVideo(k,v,btns[1]);
    btns[2].onclick=()=>{__museToDealCard({sourceTitle:"朋友圈文案",badge:"今日动态",seal:"日签",title:t,subtitle:k,points:v,price:""});};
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
  <div class="row" style="margin-top:12px;justify-content:flex-start">
    <button class="btn" onclick="cp()">复制复盘</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" id="drVidBtn" onclick="drRecVideo()">录 4 秒日签复盘片</button>
    <button class="btn btn-ghost" onclick="dl()">保存文本</button>
  </div>
  <div id="st" class="muted" style="margin-top:8px;font-size:13px">内容自动保存在本地</div>
  <div id="drVidBox" style="margin-top:10px"></div>
</div>""",
        """const K="muse_quick_review_v1";
let d={};try{d=JSON.parse(localStorage.getItem(K)||"{}");}catch{d={};}
["j1","j2","j3"].forEach(id=>{if(d[id])document.getElementById(id).value=d[id];});
function txt(){return `今日 3 句复盘（${new Date().toLocaleDateString()}）\n1. 做得不错：${document.getElementById("j1").value||"-"}\n2. 小洞察：${document.getElementById("j2").value||"-"}\n3. 明天唯一优先：${document.getElementById("j3").value||"-"}`;}
function sv(){const o={};["j1","j2","j3"].forEach(id=>o[id]=document.getElementById(id).value);try{localStorage.setItem(K,JSON.stringify(o));}catch{}const n=new Date();document.getElementById("st").textContent=`✓ 已保存 · ${String(n.getHours()).padStart(2,"0")}:${String(n.getMinutes()).padStart(2,"0")}`;}
function cp(){__museCopy(txt());document.getElementById("st").textContent="✓ 已复制，可直接粘贴到备忘录或微信";}
function toDeal(){const j1=(document.getElementById("j1").value||"稳稳推进手头最要紧的事").trim();const j2=(document.getElementById("j2").value||"先开始比想完美更重要").trim();const j3=(document.getElementById("j3").value||"把最核心的一件事先完成").trim();__museToDealCard({sourceTitle:"今日复盘",badge:"今日日签",seal:"复盘",title:`今日 3 句复盘\n${new Date().toLocaleDateString()}`,subtitle:"不内耗 · 轻装迎接明天",points:`1. 做得不错：${j1}\n2. 小洞察：${j2}\n3. 明天优先：${j3}`,price:""});}
function dl(){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([txt()],{type:"text/plain;charset=utf-8"}));a.download="今日复盘.txt";a.click();}
async function drRecVideo(){
  const btn=document.getElementById("drVidBtn"),box=document.getElementById("drVidBox");
  if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
  const j1=(document.getElementById("j1").value||"稳稳推进手头最要紧的一件小事").trim();
  const j2=(document.getElementById("j2").value||"先动手完成比反复空想更轻盈").trim();
  const j3=(document.getElementById("j3").value||"明早先做完最核心的一件事").trim();
  const dt=new Date().toLocaleDateString();
  btn.disabled=true;btn.textContent="录制中 4s...";
  const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
  const stream=cv.captureStream(30);
  let ac=null;
  try{
    ac=new (window.AudioContext||window.webkitAudioContext)();
    const dst=ac.createMediaStreamDestination();
    [293.66,329.63,392.0,440.0,587.33].forEach((f,i)=>{
      const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.25+i*0.65;
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.07,t+0.04);g.gain.exponentialRampToValueAtTime(0.001,t+1.1);
      o.connect(g);g.connect(dst);o.start(t);o.stop(t+1.15);
    });
    dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
  }catch{}
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
  const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
  const done=new Promise(r=>{rec.onstop=r;});
  rec.start();
  const rows=[["壹 · 今日小胜",j1],["贰 · 今日洞察",j2],["叁 · 明日唯一优先",j3]];
  const t0=performance.now();
  await new Promise(resolve=>{
    function frame(now){
      const el=(now-t0)/1000,p=Math.min(1,el/4.0);
      const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f6f1e7");bg.addColorStop(1,"#ebe2d0");
      ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
      ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(44,44,1192,632);
      ctx.strokeStyle="rgba(63,102,89,0.35)";ctx.lineWidth=1.5;ctx.strokeRect(56,56,1168,608);
      ctx.fillStyle="#3f6659";ctx.font="700 24px serif";ctx.fillText("璇玑日签 · 三句轻复盘",96,118);
      ctx.fillStyle="#8a7452";ctx.font="600 20px sans-serif";ctx.fillText(dt+"  ·  不内耗，轻装迎明天",96,154);
      ctx.fillStyle="#c9a96a";ctx.fillRect(96,176,Math.min(1088,el*900),2);
      rows.forEach((rw,i)=>{
        const st=0.45+i*0.78;
        if(el>st){
          const a=Math.min(1,(el-st)/0.45),y=230+i*132;
          ctx.globalAlpha=a;
          ctx.fillStyle="rgba(63,102,89,0.08)";ctx.beginPath();ctx.roundRect(96,y-36,1088,104,14);ctx.fill();
          ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText(rw[0],124,y);
          ctx.fillStyle="#2c261f";ctx.font="600 28px sans-serif";ctx.fillText(rw[1].slice(0,34),124,y+44);
        }
      });
      ctx.globalAlpha=1;
      if(el>2.85){
        const sp=Math.min(1,(el-2.85)/0.25);
        ctx.save();ctx.translate(1100,572);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
        ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
        ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("日新",0,12);
        ctx.restore();ctx.textAlign="left";
      }
      if(p<1)requestAnimationFrame(frame);else resolve();
    }
    requestAnimationFrame(frame);
  });
  rec.stop();await done;if(ac)try{ac.close();}catch{}
  const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
  box.innerHTML="<video controls autoplay loop playsinline src='"+url+"' style='width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)'></video><div style='margin-top:6px'><a class='btn btn-ghost' href='"+url+"' download='xuanji-daily-review-clip.webm'>下载 4 秒日签片</a></div>";
  btn.disabled=false;btn.textContent="录 4 秒日签复盘片";
}""",
    ),
    "profit_lab": (
        """<div class="card">
  <div class="grid" style="margin-bottom:10px">
    <label class="muted">商品/服务名<input id="pName" type="text" value="手工烘焙礼盒" style="width:100%;margin-top:4px" oninput="calc()"></label>
    <label class="muted">单件成本（元）<input id="pCost" type="number" value="38" min="0" step="0.1" style="width:100%;margin-top:4px" oninput="calc()"></label>
    <label class="muted">人工/包装（元）<input id="pLabor" type="number" value="12" min="0" step="0.1" style="width:100%;margin-top:4px" oninput="calc()"></label>
    <label class="muted">平台抽成（%）<input id="pFee" type="number" value="8" min="0" max="90" step="0.5" style="width:100%;margin-top:4px" oninput="calc()"></label>
    <label class="muted">固定投入/月租（元）<input id="pFixed" type="number" value="3000" min="0" step="10" style="width:100%;margin-top:4px" oninput="calc()"></label>
    <label class="muted">售价（元）<input id="pPrice" type="number" value="128" min="0" step="1" style="width:100%;margin-top:4px" oninput="syncSlider()"></label>
  </div>
  <div style="margin:6px 0 14px">
    <div class="row muted" style="justify-content:space-between;font-size:12px">
      <span class="muted">调价模拟滑块</span>
      <span id="pSliderLabel" style="font-weight:700;color:var(--accent)">¥128</span>
    </div>
    <input id="pSlider" type="range" min="1" max="500" step="1" value="128" style="width:100%;margin-top:6px" oninput="syncPrice()">
  </div>
  <div class="grid" id="pKpis" style="margin:12px 0"></div>
  <div class="card" style="background:var(--panel);box-shadow:none;padding:12px;margin-bottom:12px">
    <div class="muted" style="font-size:12px;margin-bottom:4px">定价结论：</div>
    <div id="pAdvice" style="line-height:1.65;white-space:pre-line"></div>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" id="plVidBtn" onclick="plRecVideo()">录 4 秒利润推演片</button>
    <button class="btn btn-ghost" id="pCpBtn" onclick="cp()">复制结论</button>
    <button class="btn btn-ghost" onclick="toDeal()">转成交卡</button>
    <button class="btn btn-ghost" onclick="resetAll()">恢复默认</button>
  </div>
  <div id="plVidBox" style="margin-top:10px"></div>
  <div id="pSt" class="muted" style="margin-top:8px;font-size:13px">数值自动保存在本地</div>
</div>""",
        r"""const PK="muse_profit_lab_v1";
const DEF={pName:"手工烘焙礼盒",pCost:38,pLabor:12,pFee:8,pFixed:3000,pPrice:128};
let lastText="",lastDeal={};
function export3TierQuote(){
  const nm=(document.getElementById("pName")?.value||"定制服务").trim();
  const p=Math.max(1, +(document.getElementById("pPrice")?.value||128));
  const t1=Math.round(p*0.85), t2=Math.round(p), t3=Math.round(p*1.45);
  const c=document.createElement("canvas"); c.width=1120; c.height=630;
  const x=c.getContext("2d");
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,1120,630);
  x.strokeStyle="#d6cbb8"; x.lineWidth=3; x.strokeRect(24,24,1072,582);
  x.fillStyle="#3f6659"; x.font="700 18px sans-serif"; x.fillText("璇玑工坊 · 定制服务三档报价单",56,74);
  x.fillStyle="#24211c"; x.font="700 34px 'Noto Sans SC',sans-serif"; x.fillText(nm+" · 透明报价方案",56,126);
  const tiers=[
    {name:"基础标准版",price:t1,bg:"#ffffff",bd:"#dfd6c5",tag:"核心达标",pts:["完整标准交付","1 次细节微调","快速排期完工"]},
    {name:"主推旗舰版",price:t2,bg:"#1d2924",bd:"#d9bc7a",dark:true,tag:"性价比首选",pts:["全套精修成品","3 次免费打磨","含源文件与售后"]},
    {name:"尊享私定版",price:t3,bg:"#ffffff",bd:"#dfd6c5",tag:"加急 1v1 护航",pts:["优先极速排期","不限次细调","长期维护迭代"]},
  ];
  tiers.forEach((t,i)=>{
    const bx=56+i*346, by=166, bw=322, bh=346;
    x.fillStyle=t.bg; x.fillRect(bx,by,bw,bh);
    x.strokeStyle=t.bd; x.lineWidth=t.dark?3:2; x.strokeRect(bx,by,bw,bh);
    x.fillStyle=t.dark?"#d9bc7a":"#3f6659"; x.font="700 15px sans-serif"; x.fillText(t.tag,bx+24,by+40);
    x.fillStyle=t.dark?"#faf5ea":"#24211c"; x.font="700 24px 'Noto Sans SC',sans-serif"; x.fillText(t.name,bx+24,by+78);
    x.fillStyle=t.dark?"#f3d58d":"#a9874c"; x.font="700 40px sans-serif"; x.fillText("¥"+t.price,bx+24,by+136);
    x.fillStyle=t.dark?"#dce4df":"#554e45"; x.font="500 17px 'Noto Sans SC',sans-serif";
    t.pts.forEach((pt,pi)=>{ x.fillText("✓ "+pt,bx+24,by+192+pi*38); });
  });
  x.fillStyle="#7b7265"; x.font="500 15px sans-serif";
  x.fillText("报价有效期 7 日 · "+new Date().toLocaleDateString("zh-CN"),56,568);
  x.fillStyle="#a33329"; x.fillRect(994,508,68,68);
  x.strokeStyle="#f4e6d2"; x.lineWidth=2; x.strokeRect(999,513,58,58);
  x.fillStyle="#faf3e6"; x.font="700 22px serif"; x.fillText("璇",1006,539); x.fillText("玑",1030,564);
  const a=document.createElement("a"); a.download="xuanji-3tier-quote.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("pSt").textContent="✓ 已直出「三档对外报价单」PNG（已隐藏内部成本）";
}
async function plRecVideo(){
  const btn=document.getElementById("plVidBtn"), box=document.getElementById("plVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 4s 利润推演片...";
  try{
    const name=(document.getElementById("pName")?.value||"主力服务/商品").trim();
    const cost=Math.max(0,Number(document.getElementById("pCost")?.value)||0);
    const labor=Math.max(0,Number(document.getElementById("pLabor")?.value)||0);
    const feePct=Math.max(0,Math.min(50,Number(document.getElementById("pFee")?.value)||0));
    const fixed=Math.max(0,Number(document.getElementById("pFixed")?.value)||0);
    const price=Math.max(1,Number(document.getElementById("pPrice")?.value)||0);
    const fee=price*(feePct/100);
    const profit=price-cost-labor-fee;
    const margin=(profit/price)*100;
    const beUnits=profit>0?Math.ceil(fixed/profit):0;
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    [392.0,440.0,523.25,659.25].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="triangle"; o.frequency.setValueAtTime(f,now+0.35+i*0.42);
      g.gain.setValueAtTime(0.0001,now+0.35+i*0.42);
      g.gain.linearRampToValueAtTime(0.09,now+0.38+i*0.42);
      g.gain.exponentialRampToValueAtTime(0.0001,now+0.95+i*0.42);
      o.connect(g); g.connect(dest); g.connect(ac.destination);
      o.start(now+0.35+i*0.42); o.stop(now+1.0+i*0.42);
    });
    const thud=ac.createOscillator(), thudG=ac.createGain();
    thud.type="sine"; thud.frequency.setValueAtTime(128,now+2.2); thud.frequency.exponentialRampToValueAtTime(42,now+2.45);
    thudG.gain.setValueAtTime(0.0001,now+2.2); thudG.gain.linearRampToValueAtTime(0.32,now+2.22); thudG.gain.exponentialRampToValueAtTime(0.0001,now+2.48);
    thud.connect(thudG); thudG.connect(dest); thudG.connect(ac.destination); thud.start(now+2.2); thud.stop(now+2.52);
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=4000;
    const rows=[
      {lbl:"物料/硬成本",val:cost,color:"#7b7265"},
      {lbl:"人工与耗时",val:labor,color:"#9c8560"},
      {lbl:"平台/渠道抽成",val:fee,color:"#c9a96a"},
      {lbl:"单笔净利润",val:Math.max(0,profit),color:"#3f6659"}
    ];
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        const ep=1-Math.pow(1-Math.min(1,el/1900),3);
        ctx.fillStyle="#f7f2e8"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="rgba(63,102,89,0.28)"; ctx.lineWidth=2; ctx.strokeRect(36,36,1208,648);
        ctx.strokeStyle="rgba(201,169,106,0.45)"; ctx.lineWidth=1; ctx.strokeRect(48,48,1184,624);
        ctx.fillStyle="#3f6659"; ctx.font="600 18px sans-serif";
        ctx.fillText("璇玑 · 利润推演动态简报  XUANJI PROFIT LAB",84,104);
        ctx.fillStyle="#24211c"; ctx.font="700 40px 'Noto Sans SC',serif";
        ctx.fillText(name.slice(0,18)+"  ·  定价 ¥"+Math.round(price).toLocaleString("zh-CN"),84,162);
        rows.forEach((r,i)=>{
          const y=224+i*88, ratio=Math.max(0,Math.min(1,r.val/price));
          const w=Math.max(8,560*ratio*ep);
          ctx.fillStyle="#575046"; ctx.font="600 20px 'Noto Sans SC',sans-serif";
          ctx.fillText(r.lbl,84,y+24);
          ctx.fillStyle="#ebe3d5"; ctx.fillRect(256,y,560,34);
          ctx.fillStyle=r.color; ctx.fillRect(256,y,w,34);
          ctx.fillStyle="#24211c"; ctx.font="700 22px sans-serif";
          ctx.fillText("¥"+Math.round(r.val*ep).toLocaleString("zh-CN"),834,y+25);
        });
        const cx=1052, cy=340, rad=108;
        ctx.strokeStyle="#e5dccb"; ctx.lineWidth=16;
        ctx.beginPath(); ctx.arc(cx,cy,rad,0,Math.PI*2); ctx.stroke();
        const mRatio=Math.max(0,Math.min(1,margin/100))*ep;
        ctx.strokeStyle=profit>=0?"#3f6659":"#b83b2a"; ctx.lineWidth=16;
        ctx.beginPath(); ctx.arc(cx,cy,rad,-Math.PI/2,-Math.PI/2+Math.PI*2*mRatio); ctx.stroke();
        ctx.fillStyle="#24211c"; ctx.font="700 42px serif"; ctx.textAlign="center";
        ctx.fillText((margin*ep).toFixed(1)+"%",cx,cy+8);
        ctx.fillStyle="#6c756d"; ctx.font="500 16px sans-serif";
        ctx.fillText("净利率",cx,cy+38);
        ctx.textAlign="left";
        ctx.fillStyle="#5f6b63"; ctx.font="500 20px 'Noto Sans SC',sans-serif";
        ctx.fillText(profit>0?("月固定成本 ¥"+Math.round(fixed).toLocaleString("zh-CN")+"  ·  回本需成交 "+beUnits+" 单"):"当前单笔未盈利，建议调高定价或压缩成本",84,606);
        if(el>2160){
          const sp=Math.min(1,(el-2160)/220), sc=1.9-0.9*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1052,554); ctx.rotate(-0.14); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.5);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4.5;
          ctx.beginPath(); ctx.arc(0,0,58,0,Math.PI*2); ctx.stroke();
          ctx.fillStyle="#b83b2a"; ctx.font="700 32px serif"; ctx.textAlign="center";
          ctx.fillText(profit>0?"盈余":"保本",0,10);
          ctx.font="600 13px sans-serif"; ctx.fillText("XUANJI SEAL",0,32);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif";
        ctx.fillText("纯本地直出音画推演 · 成本与利润不上传云端",84,648);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await done; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:560px;border-radius:12px;border:1px solid var(--hair);display:block;margin-bottom:8px"></video><a class="btn" href="${url}" download="xuanji-profit-clip.webm">下载 4 秒利润推演片 (.webm)</a>`;
    document.getElementById("pSt").textContent="✓ 已直出 4 秒有声「利润推演片」WebM，可直接播放与下载";
  }catch(e){
    box.innerHTML='<div class="muted">录制失败：'+(e?.message||e)+'</div>';
  }finally{
    btn.disabled=false; btn.textContent="录 4 秒利润推演片";
  }
}
function loadSaved(){
  let d={};try{d=JSON.parse(localStorage.getItem(PK)||"{}");}catch{d={};}
  Object.keys(DEF).forEach(k=>{
    const el=document.getElementById(k);
    if(el)el.value=(d[k]!==undefined&&d[k]!=="")?d[k]:DEF[k];
  });
  adjustSliderRange(+document.getElementById("pPrice").value||DEF.pPrice);
  document.getElementById("pSlider").value=Math.max(1,+document.getElementById("pPrice").value||1);
}
function saveState(){
  const o={};Object.keys(DEF).forEach(k=>{o[k]=document.getElementById(k).value;});
  try{localStorage.setItem(PK,JSON.stringify(o));}catch{}
}
function adjustSliderRange(p){
  const sl=document.getElementById("pSlider");
  const base=Math.max(100,Math.ceil(p*2.2/10)*10);
  if(p> +sl.max || +sl.max<base){sl.max=String(base);}
}
function syncSlider(){
  const p=Math.max(0,+document.getElementById("pPrice").value||0);
  adjustSliderRange(p);
  document.getElementById("pSlider").value=Math.max(1,Math.round(p));
  calc();
}
function syncPrice(){
  const v=document.getElementById("pSlider").value;
  document.getElementById("pPrice").value=v;
  calc();
}
function fmtMoney(n){return (n<0?"-":"")+"¥"+Math.abs(n).toFixed(2);}
function calc(){
  const name=(document.getElementById("pName").value||"商品/服务").trim();
  const cost=Math.max(0,+document.getElementById("pCost").value||0);
  const labor=Math.max(0,+document.getElementById("pLabor").value||0);
  const feePct=Math.min(90,Math.max(0,+document.getElementById("pFee").value||0));
  const fixed=Math.max(0,+document.getElementById("pFixed").value||0);
  const price=Math.max(0,+document.getElementById("pPrice").value||0);
  const unitCost=cost+labor;
  const feeAmt=price*(feePct/100);
  const net=price-feeAmt-unitCost;
  const marginPct=price>0?(net/price)*100:0;
  const grossPct=price>0?((price-cost)/price)*100:0;
  const minPrice=(1-feePct/100)>0?unitCost/(1-feePct/100):unitCost;
  const beUnits=net>0?Math.ceil(fixed/net):null;
  document.getElementById("pSliderLabel").textContent="¥"+price.toFixed(price%1===0?0:2);
  const netColor=net>0?"var(--accent)":"#dc2626";
  const kpis=[
    ["单件到手净利",fmtMoney(net),`扣平台抽成 ¥${feeAmt.toFixed(2)} 与成本人工 ¥${unitCost.toFixed(2)}`,netColor],
    ["净利率 / 毛利率",`${marginPct.toFixed(1)}% / ${grossPct.toFixed(1)}%`,marginPct>=30?"利润空间较健康":marginPct>0?"利润偏薄，注意控本":"当前处于亏损",netColor],
    ["回本需卖单量",beUnits!==null?`${beUnits} 单`:"无法回本",fixed>0?`覆盖固定投入 ¥${fixed.toFixed(0)}`:"无固定投入，卖即赚","inherit"],
    ["保本最低售价",fmtMoney(minPrice),`低于此价每单必亏`,"inherit"],
  ];
  const box=document.getElementById("pKpis");box.innerHTML="";
  kpis.forEach(([t,v,s,c])=>{
    const el=document.createElement("div");el.className="card";el.style.padding="12px";
    el.innerHTML=`<div class="muted" style="font-size:12px">${t}</div><div class="price" style="font-size:21px;margin:4px 0;color:${c}">${v}</div><div class="muted" style="font-size:12px;line-height:1.45">${s}</div>`;
    box.appendChild(el);
  });
  let tip=net<=0?`⚠️ 当前定价亏钱，建议至少提高到 ¥${Math.ceil(minPrice)} 以上再卖。`:marginPct<20?`利润偏薄（${marginPct.toFixed(1)}%），建议把售价拉到 ¥${Math.ceil(unitCost/(1-feePct/100)/0.7)} 左右留出推广与售后空间。`:marginPct<40?`定价稳健（净利率 ${marginPct.toFixed(1)}%），适合作为主推款成交。`:`毛利充裕（净利率 ${marginPct.toFixed(1)}%），可配满减或赠品拉高转化。`;
  const text=`【${name} · 利润定价】
售价：¥${price.toFixed(2)} | 成本+人工：¥${unitCost.toFixed(2)} | 平台抽成：${feePct}%
单件到手净利：${fmtMoney(net)}（净利率 ${marginPct.toFixed(1)}%）
保本最低价：${fmtMoney(minPrice)} | ${beUnits!==null?`回本需卖 ${beUnits} 单`:"当前无法回本"}
建议：${tip}`;
  document.getElementById("pAdvice").textContent=text;
  lastText=text;
  lastDeal={sourceTitle:"利润定价",badge:"定价测算",seal:"利润",title:name,subtitle:`单件净利 ${fmtMoney(net)} · 净利率 ${marginPct.toFixed(1)}%`,points:`售价 ¥${price.toFixed(2)}（平台抽成 ${feePct}%）
成本+人工 ¥${unitCost.toFixed(2)}
保本最低价 ${fmtMoney(minPrice)} · ${beUnits!==null?`回本 ${beUnits} 单`:"需调高售价"}`,price:`¥${price.toFixed(price%1===0?0:2)}`};
  saveState();
}
function cp(){__museCopy(lastText);const b=document.getElementById("pCpBtn");b.textContent="✓ 已复制";document.getElementById("pSt").textContent="✓ 已复制定价结论";setTimeout(()=>b.textContent="复制结论",1600);}
function toDeal(){__museToDealCard(lastDeal);}
function resetAll(){
  Object.keys(DEF).forEach(k=>{document.getElementById(k).value=DEF[k];});
  document.getElementById("pSlider").max="500";
  document.getElementById("pSlider").value=String(DEF.pPrice);
  try{localStorage.removeItem(PK);}catch{}
  calc();
  document.getElementById("pSt").textContent="✓ 已恢复默认测算参数";
}
loadSaved();
calc();
""",
    ),
    "client_followup": (
        """<div class="card">
  <div class="grid" id="cfStats" style="margin-bottom:12px"></div>
  <div class="grid" style="margin-bottom:8px">
    <label class="muted">客户称呼<input id="cfName" type="text" placeholder="如：王姐烘焙 / 李总" style="width:100%;margin-top:4px"></label>
    <label class="muted">需求/项目<input id="cfNeed" type="text" placeholder="如：开业短视频 5 条" style="width:100%;margin-top:4px"></label>
    <label class="muted">预估金额（元）<input id="cfAmt" type="number" min="0" step="10" placeholder="1800" style="width:100%;margin-top:4px"></label>
    <label class="muted">跟进阶段<select id="cfStage" style="width:100%;margin-top:4px">
      <option value="待沟通">待沟通</option>
      <option value="已报价">已报价</option>
      <option value="待回款">待回款</option>
      <option value="已成交">已成交</option>
    </select></label>
    <label class="muted">下次跟进日<input id="cfDate" type="date" style="width:100%;margin-top:4px"></label>
    <label class="muted">一句话备注<input id="cfNote" type="text" placeholder="如：怕贵，可先推基础版" style="width:100%;margin-top:4px"></label>
  </div>
  <div class="row" style="justify-content:flex-start;margin-bottom:12px;gap:8px;flex-wrap:wrap">
    <button class="btn" id="cfAddBtn" onclick="addLead()">添加客户</button>
    <button class="btn" id="cfVidBtn" onclick="cfRecVideo()">录 3.5 秒跟进简报</button>
    <button class="btn btn-ghost" onclick="copyReport()">复制清单</button>
    <button class="btn btn-ghost" onclick="filterMode('all')" id="fAll">全部</button>
    <button class="btn btn-ghost" onclick="filterMode('due')" id="fDue">今日待办</button>
    <button class="btn btn-ghost" onclick="filterMode('open')" id="fOpen">进行中</button>
  </div>
  <div id="cfVidBox" style="margin-bottom:10px"></div>
  <div id="cfList" style="display:flex;flex-direction:column;gap:10px"></div>
  <div id="cfSt" class="muted" style="margin-top:10px;font-size:13px">记录自动保存在本地，不上传任何客户信息</div>
</div>""",
        r"""const CFK="muse_client_followup_v1";
let cfFilter="all";
function todayStr(){const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;}
function addDays(n){const d=new Date();d.setDate(d.getDate()+n);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;}
const SEED=[
  {id:"s1",name:"城东咖啡小店",need:"开业宣传片 3 条",amt:2400,stage:"已报价",date:todayStr(),note:"对方关注出片速度"},
  {id:"s2",name:"林小姐工作室",need:"月度朋友圈文案与配图",amt:1500,stage:"待沟通",date:addDays(2),note:"朋友转介绍，先问预算"},
  {id:"s3",name:"老陈汽修",need:"本地团购套餐策划",amt:3200,stage:"待回款",date:todayStr(),note:"方案已确认，等付尾款"}
];
function loadLeads(){
  try{
    const raw=localStorage.getItem(CFK);
    if(raw){const arr=JSON.parse(raw);if(Array.isArray(arr))return arr;}
  }catch{}
  return SEED.map(x=>({...x}));
}
let leads=loadLeads();
function saveLeads(){try{localStorage.setItem(CFK,JSON.stringify(leads));}catch{}}
function esc(s){return String(s||"").replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));}
function scriptFor(l){
  const nm=l.name||"你好";
  const nd=l.need||"之前聊的项目";
  const am=l.amt?`（¥${l.amt}）`:"";
  if(l.stage==="待沟通")return `${nm}你好，之前提到想做「${nd}」，我整理了个简单思路，方便的话今天发你看看，不合适也没关系。`;
  if(l.stage==="已报价")return `${nm}你好，关于「${nd}」${am}，我这边把这周档期先帮你留着。你看看哪块还有顾虑，我可以直接帮你微调方案。`;
  if(l.stage==="待回款")return `${nm}你好，「${nd}」这边已按确认内容准备收尾，方便的时候安排一下款项${am}，收到后我马上把最终版发你。`;
  return `${nm}你好，上次的「${nd}」用着还顺手吗？如果后续有新需求或需要微调，随时找我，老客户优先排期。`;
}
function nextStage(s){
  const order=["待沟通","已报价","待回款","已成交"];
  const i=order.indexOf(s);
  return order[(i+1)%order.length];
}
function renderStats(){
  const td=todayStr();
  const open=leads.filter(l=>l.stage!=="已成交");
  const due=open.filter(l=>l.date&&l.date<=td);
  const done=leads.filter(l=>l.stage==="已成交");
  const pipeAmt=open.reduce((a,l)=>a+(+l.amt||0),0);
  const doneAmt=done.reduce((a,l)=>a+(+l.amt||0),0);
  const stats=[
    ["待跟进客户",`${open.length} 位`,`今日到期或逾期 ${due.length} 位`,due.length>0?"#d97706":"inherit"],
    ["跟进中金额",`¥${pipeAmt.toLocaleString()}`,"待沟通/已报价/待回款合计","var(--accent)"],
    ["已成交金额",`¥${doneAmt.toLocaleString()}`,`共成交 ${done.length} 单`,"inherit"]
  ];
  const box=document.getElementById("cfStats");box.innerHTML="";
  stats.forEach(([t,v,s,c])=>{
    const el=document.createElement("div");el.className="card";el.style.padding="12px";
    el.innerHTML=`<div class="muted" style="font-size:12px">${t}</div><div class="price" style="font-size:21px;margin:4px 0;color:${c}">${v}</div><div class="muted" style="font-size:12px">${s}</div>`;
    box.appendChild(el);
  });
}
function renderList(){
  renderStats();
  const td=todayStr();
  let arr=leads.slice();
  if(cfFilter==="due")arr=arr.filter(l=>l.stage!=="已成交"&&l.date&&l.date<=td);
  if(cfFilter==="open")arr=arr.filter(l=>l.stage!=="已成交");
  arr.sort((a,b)=>(a.stage==="已成交"?1:0)-(b.stage==="已成交"?1:0)||String(a.date||"9999").localeCompare(String(b.date||"9999")));
  ["fAll","fDue","fOpen"].forEach(id=>{
    const btn=document.getElementById(id);
    const active=(id==="fAll"&&cfFilter==="all")||(id==="fDue"&&cfFilter==="due")||(id==="fOpen"&&cfFilter==="open");
    btn.style.borderColor=active?"var(--accent)":"";
    btn.style.color=active?"var(--accent)":"";
  });
  const box=document.getElementById("cfList");box.innerHTML="";
  if(!arr.length){
    box.innerHTML=`<div class="card muted" style="text-align:center;padding:20px;box-shadow:none">当前筛选下没有客户，换个筛选或先在上方添加一条。</div>`;
    return;
  }
  arr.forEach(l=>{
    const isOver=l.stage!=="已成交"&&l.date&&l.date<td;
    const isToday=l.stage!=="已成交"&&l.date&&l.date===td;
    const badgeColor=isOver?"#dc2626":isToday?"#d97706":"var(--accent)";
    const dueTxt=l.stage==="已成交"?"已完成":isOver?`已逾期 · ${l.date}`:isToday?"今天跟进":(l.date?`跟进日 ${l.date}`:"未设日期");
    const el=document.createElement("div");el.className="card";el.style.padding="12px";
    el.innerHTML=`<div class="row" style="justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
      <div>
        <div style="font-weight:700;font-size:15px">${esc(l.name)} <span class="badge" style="margin-left:6px">${esc(l.stage)}</span></div>
        <div class="muted" style="font-size:13px;margin-top:4px">${esc(l.need)}${l.amt?` · <strong>¥${l.amt}</strong>`:""}${l.note?` · ${esc(l.note)}`:""}</div>
      </div>
      <div style="font-size:12px;font-weight:600;color:${badgeColor}">${esc(dueTxt)}</div>
    </div>
    <div class="row" style="justify-content:flex-start;gap:6px;margin-top:10px;flex-wrap:wrap">
      <button class="btn" style="padding:6px 12px;font-size:13px" onclick="copyScript('${l.id}')">复制话术</button>
      <button class="btn btn-ghost" style="padding:6px 12px;font-size:13px" onclick="stepStage('${l.id}')">下一阶段</button>
      <button class="btn btn-ghost" style="padding:6px 12px;font-size:13px" onclick="toDeal('${l.id}')">转成交卡</button>
      <button class="btn btn-ghost" style="padding:6px 12px;font-size:13px" onclick="delLead('${l.id}')">删除</button>
    </div>`;
    box.appendChild(el);
  });
}
function filterMode(m){cfFilter=m;renderList();}
function addLead(){
  const name=document.getElementById("cfName").value.trim();
  const need=document.getElementById("cfNeed").value.trim();
  const amt=Math.max(0,+document.getElementById("cfAmt").value||0);
  const stage=document.getElementById("cfStage").value;
  const date=document.getElementById("cfDate").value||todayStr();
  const note=document.getElementById("cfNote").value.trim();
  if(!name||!need){document.getElementById("cfSt").textContent="请先填写客户称呼和需求";return;}
  leads.unshift({id:"l_"+Date.now()+"_"+Math.random().toString(36).slice(2,6),name,need,amt,stage,date,note});
  saveLeads();
  ["cfName","cfNeed","cfAmt","cfNote"].forEach(id=>document.getElementById(id).value="");
  document.getElementById("cfDate").value=todayStr();
  renderList();
  document.getElementById("cfSt").textContent=`✓ 已添加「${name}」`;
}
function stepStage(id){
  const l=leads.find(x=>x.id===id);if(!l)return;
  l.stage=nextStage(l.stage);
  if(l.stage!=="已成交")l.date=addDays(2);
  saveLeads();renderList();
  document.getElementById("cfSt").textContent=`✓ 「${l.name}」已切到「${l.stage}」`;
}
async function cfRecVideo(){
  const btn=document.getElementById("cfVidBtn"), box=document.getElementById("cfVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 3.5s 跟进简报...";
  try{
    const td=todayStr();
    const open=leads.filter(l=>l.stage!=="已成交");
    const done=leads.filter(l=>l.stage==="已成交");
    const pipeAmt=open.reduce((a,l)=>a+(+l.amt||0),0);
    const doneAmt=done.reduce((a,l)=>a+(+l.amt||0),0);
    const top3=open.slice().sort((a,b)=>String(a.date||"9999").localeCompare(String(b.date||"9999"))).slice(0,3);
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    [523.25,587.33,659.25,783.99].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f,now+0.3+i*0.36);
      g.gain.setValueAtTime(0.0001,now+0.3+i*0.36);
      g.gain.linearRampToValueAtTime(0.09,now+0.33+i*0.36);
      g.gain.exponentialRampToValueAtTime(0.0001,now+0.88+i*0.36);
      o.connect(g); g.connect(dest); g.connect(ac.destination);
      o.start(now+0.3+i*0.36); o.stop(now+0.92+i*0.36);
    });
    const thud=ac.createOscillator(), thudG=ac.createGain();
    thud.type="sine"; thud.frequency.setValueAtTime(122,now+1.9); thud.frequency.exponentialRampToValueAtTime(42,now+2.14);
    thudG.gain.setValueAtTime(0.0001,now+1.9); thudG.gain.linearRampToValueAtTime(0.3,now+1.92); thudG.gain.exponentialRampToValueAtTime(0.0001,now+2.18);
    thud.connect(thudG); thudG.connect(dest); thudG.connect(ac.destination); thud.start(now+1.9); thud.stop(now+2.22);
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const recDone=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=3500;
    const cards=[
      {lbl:"待跟进客户",val:open.length+" 位",sub:"推进中项目",col:"#24211c"},
      {lbl:"管道预计金额",val:"¥"+Math.round(pipeAmt).toLocaleString("zh-CN"),sub:"待沟通 / 已报价 / 待回款",col:"#3f6659"},
      {lbl:"已成交金额",val:"¥"+Math.round(doneAmt).toLocaleString("zh-CN"),sub:"共成交 "+done.length+" 单",col:"#9c6b30"}
    ];
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        const ep=1-Math.pow(1-Math.min(1,el/1200),3);
        ctx.fillStyle="#f7f2e8"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="rgba(63,102,89,0.28)"; ctx.lineWidth=2; ctx.strokeRect(36,36,1208,648);
        ctx.fillStyle="#3f6659"; ctx.font="600 18px sans-serif";
        ctx.fillText("璇玑 · 客户推进战报  XUANJI PIPELINE  ·  "+td,84,102);
        ctx.fillStyle="#24211c"; ctx.font="700 36px 'Noto Sans SC',serif";
        ctx.fillText("今日商机与跟进优先级",84,154);
        cards.forEach((k,i)=>{
          const bx=84+i*378, by=186;
          ctx.fillStyle="#fbf8f2"; ctx.fillRect(bx,by,352,134);
          ctx.strokeStyle="rgba(201,169,106,0.5)"; ctx.lineWidth=1.5; ctx.strokeRect(bx,by,352,134);
          ctx.fillStyle="#7b7265"; ctx.font="600 17px sans-serif"; ctx.fillText(k.lbl,bx+24,by+38);
          ctx.fillStyle=k.col; ctx.font="700 36px serif"; ctx.fillText(k.val,bx+24,by+90);
          ctx.fillStyle="#c9a96a"; ctx.fillRect(bx+24,by+108,Math.max(14,190*ep),3);
        });
        ctx.fillStyle="#575046"; ctx.font="600 18px sans-serif";
        ctx.fillText("优先推进清单",84,368);
        top3.forEach((l,i)=>{
          const rowP=Math.max(0,Math.min(1,(el-420-i*260)/360));
          if(rowP<=0) return;
          const ry=390+i*76;
          ctx.save(); ctx.globalAlpha=rowP;
          ctx.fillStyle="#ffffff"; ctx.fillRect(84,ry,930,62);
          ctx.strokeStyle="rgba(63,102,89,0.2)"; ctx.strokeRect(84,ry,930,62);
          ctx.fillStyle="#3f6659"; ctx.fillRect(84,ry,6,62);
          ctx.fillStyle="#24211c"; ctx.font="700 22px 'Noto Sans SC',sans-serif";
          ctx.fillText((l.name||"").slice(0,12)+" · "+(l.need||"").slice(0,18),110,ry+39);
          ctx.fillStyle="#9c6b30"; ctx.font="700 21px sans-serif";
          ctx.fillText("¥"+(Number(l.amt)||0).toLocaleString("zh-CN")+"  ["+l.stage+"]",720,ry+39);
          ctx.restore();
        });
        if(el>1880){
          const sp=Math.min(1,(el-1880)/220), sc=1.9-0.9*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1118,524); ctx.rotate(-0.14); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.5);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4.5;
          ctx.beginPath(); ctx.arc(0,0,58,0,Math.PI*2); ctx.stroke();
          ctx.fillStyle="#b83b2a"; ctx.font="700 32px serif"; ctx.textAlign="center";
          ctx.fillText("推进",0,10);
          ctx.font="600 13px sans-serif"; ctx.fillText("XUANJI SEAL",0,32);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif";
        ctx.fillText("纯本地直出跟进战报 · 客户资料不上传云端",84,650);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await recDone; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:560px;border-radius:12px;border:1px solid var(--hair);display:block;margin-bottom:8px"></video><a class="btn" href="${url}" download="xuanji-followup-clip.webm">下载 3.5 秒跟进简报 (.webm)</a>`;
    document.getElementById("cfSt").textContent="✓ 已直出 3.5 秒有声「客户跟进简报」WebM";
  }catch(e){
    box.innerHTML='<div class="muted">录制失败：'+(e?.message||e)+'</div>';
  }finally{
    btn.disabled=false; btn.textContent="录 3.5 秒跟进简报";
  }
}
function copyScript(id){
  const l=leads.find(x=>x.id===id);if(!l)return;
  __museCopy(scriptFor(l));
  document.getElementById("cfSt").textContent=`✓ 已复制给「${l.name}」的跟进话术`;
}
function toDeal(id){
  const l=leads.find(x=>x.id===id);if(!l)return;
  __museToDealCard({sourceTitle:"客户跟进",badge:l.stage,seal:"成交",title:l.need,subtitle:`客户：${l.name}`,points:`当前阶段：${l.stage}\n跟进日期：${l.date||"待定"}\n备注：${l.note||"按约定推进交付"}`,price:l.amt?`¥${l.amt}`:""});
}
function delLead(id){
  leads=leads.filter(x=>x.id!==id);
  saveLeads();renderList();
  document.getElementById("cfSt").textContent="✓ 已删除该条记录";
}
function copyReport(){
  const lines=leads.map((l,i)=>`${i+1}. [${l.stage}] ${l.name}｜${l.need}${l.amt?` ¥${l.amt}`:""}${l.date?`｜跟进:${l.date}`:""}${l.note?`｜${l.note}`:""}`);
  const txt=`客户跟进清单（${todayStr()}）\n`+(lines.length?lines.join("\n"):"暂无记录");
  __museCopy(txt);
  document.getElementById("cfSt").textContent="✓ 已复制全部跟进清单";
}
document.getElementById("cfDate").value=todayStr();
renderList();
""",
    ),
    "payment_receipt": (
        """<div class="card">
  <div class="grid" style="margin-bottom:8px">
    <label class="muted">单据类型<select id="prType" style="width:100%;margin-top:4px" onchange="updateReceipt()">
      <option value="定金确认">定金确认</option>
      <option value="进度款确认">进度款确认</option>
      <option value="尾款确认">尾款确认</option>
      <option value="全款收讫">全款收讫</option>
    </select></label>
    <label class="muted">收款方式<select id="prMethod" style="width:100%;margin-top:4px" onchange="updateReceipt()">
      <option value="微信转账">微信转账</option>
      <option value="支付宝">支付宝</option>
      <option value="对公转账">对公转账</option>
      <option value="现金">现金</option>
    </select></label>
    <label class="muted">客户称呼<input id="prClient" type="text" placeholder="如：王姐烘焙" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
    <label class="muted">项目/服务<input id="prProject" type="text" placeholder="如：开业短视频 3 条" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
    <label class="muted">合同总额（元）<input id="prTotal" type="number" min="0" step="10" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
    <label class="muted">本次已收（元）<input id="prPaid" type="number" min="0" step="10" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
    <label class="muted">收款日期<input id="prDate" type="date" style="width:100%;margin-top:4px" onchange="updateReceipt()"></label>
    <label class="muted">收款方署名<input id="prSeller" type="text" placeholder="如：林记影像工作室" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
  </div>
  <label class="muted" style="display:block;margin-bottom:10px">交付说明/备注<input id="prNote" type="text" placeholder="如：收到定金后安排脚本，3 个工作日出初稿" style="width:100%;margin-top:4px" oninput="updateReceipt()"></label>
  <div class="card" id="prPreview" style="background:rgba(255,255,255,0.72);box-shadow:none;margin-bottom:12px;border:1.5px solid var(--accent)"></div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:8px">
    <button class="btn" onclick="copyReceiptMsg()">复制话术</button>
    <button class="btn" onclick="receiptToDeal()">转成交卡</button>
    <button class="btn" onclick="exportReceiptPng()">直出回执 PNG</button>
    <button class="btn" id="prVidBtn" onclick="prRecVideo()">录 3.5 秒落印回执</button>
    <button class="btn btn-ghost" onclick="saveReceipt()">保存单据</button>
    <button class="btn btn-ghost" onclick="window.print()">打印存图</button>
    <button class="btn btn-ghost" onclick="resetReceipt()">恢复默认</button>
  </div>
  <div id="prSt" class="muted" style="font-size:13px">单据仅保存在本机浏览器，不上传任何账目信息</div>
  <div id="prVidBox" style="margin-top:10px"></div>
</div>
<div class="card" style="margin-top:12px">
  <div class="row" style="justify-content:space-between;margin-bottom:8px">
    <strong>已保存单据</strong>
    <span id="prCount" class="muted" style="font-size:13px">0 张</span>
  </div>
  <div id="prHist" style="display:flex;flex-direction:column;gap:8px"></div>
</div>""",
        r"""const PRK="muse_payment_receipt_v1";
const PRHK="muse_payment_receipt_hist_v1";
function exportReceiptPng(){
  const tp=document.getElementById("prType")?.value||"定金确认";
  const mt=document.getElementById("prMethod")?.value||"微信转账";
  const cl=(document.getElementById("prClient")?.value||"客户").trim();
  const pj=(document.getElementById("prProject")?.value||"定制服务").trim();
  const tot=Math.max(0, Number(document.getElementById("prTotal")?.value)||0);
  const paid=Math.max(0, Number(document.getElementById("prPaid")?.value)||0);
  const rem=Math.max(0, tot-paid);
  const dt=document.getElementById("prDate")?.value||prToday();
  const sl=(document.getElementById("prSeller")?.value||"璇玑工坊").trim();
  const nt=(document.getElementById("prNote")?.value||"").trim();
  const c=document.createElement("canvas"); c.width=1120; c.height=630;
  const x=c.getContext("2d");
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,1120,630);
  x.strokeStyle="#d6cbb8"; x.lineWidth=3; x.strokeRect(24,24,1072,582);
  x.fillStyle="#3f6659"; x.font="700 18px sans-serif"; x.fillText(sl+" · 正式收款确认回执（"+tp+"）",56,74);
  x.fillStyle="#24211c"; x.font="700 34px 'Noto Sans SC',sans-serif"; x.fillText(cl+" · "+pj.slice(0,20),56,126);
  const cols=[
    {lbl:"合同总额",val:prFmt(tot),bg:"#ffffff",fg:"#24211c"},
    {lbl:"本次已收（"+mt+"）",val:prFmt(paid),bg:"#1d2924",fg:"#f3d58d",dark:true},
    {lbl:"待收尾款",val:prFmt(rem),bg:"#ffffff",fg:rem===0?"#3f6659":"#a9874c"},
  ];
  cols.forEach((col,i)=>{
    const bx=56+i*346, by=170, bw=322, bh=208;
    x.fillStyle=col.bg; x.fillRect(bx,by,bw,bh);
    x.strokeStyle=col.dark?"#d9bc7a":"#dfd6c5"; x.lineWidth=col.dark?3:2; x.strokeRect(bx,by,bw,bh);
    x.fillStyle=col.dark?"#c9d6cf":"#7b7265"; x.font="600 17px 'Noto Sans SC',sans-serif"; x.fillText(col.lbl,bx+26,by+58);
    x.fillStyle=col.fg; x.font="700 44px sans-serif"; x.fillText(col.val,bx+26,by+140);
  });
  x.fillStyle="#575046"; x.font="500 18px 'Noto Sans SC',sans-serif";
  if(nt) x.fillText("备注："+nt.slice(0,48),56,436);
  x.fillStyle="#7b7265"; x.font="500 16px sans-serif";
  x.fillText("收款日期："+dt+"   ·   收款方："+sl,56,482);
  x.fillStyle="#a33329"; x.fillRect(994,506,68,68);
  x.strokeStyle="#f4e6d2"; x.lineWidth=2; x.strokeRect(999,511,58,58);
  x.fillStyle="#faf3e6"; x.font="700 22px serif"; x.fillText("璇",1006,537); x.fillText("玑",1030,562);
  const a=document.createElement("a"); a.download="xuanji-payment-receipt.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("prSt").textContent="✓ 已盖印直出高清「收款确认回执」PNG";
}
async function prRecVideo(){
  const btn=document.getElementById("prVidBtn"), box=document.getElementById("prVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 3.5s 落印回执...";
  try{
    const d=typeof prGet==="function"?prGet():{};
    const fmt=typeof prFmt==="function"?prFmt:(n=>"¥"+Math.round(Number(n)||0).toLocaleString("zh-CN"));
    const total=Number(d.total)||0, paid=Number(d.paid)||0, bal=Math.max(0,total-paid);
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    const thud=ac.createOscillator(), thudG=ac.createGain();
    thud.type="sine"; thud.frequency.setValueAtTime(125,now+1.58); thud.frequency.exponentialRampToValueAtTime(40,now+1.82);
    thudG.gain.setValueAtTime(0.0001,now+1.58); thudG.gain.linearRampToValueAtTime(0.34,now+1.6); thudG.gain.exponentialRampToValueAtTime(0.0001,now+1.86);
    thud.connect(thudG); thudG.connect(dest); thudG.connect(ac.destination); thud.start(now+1.58); thud.stop(now+1.9);
    [523.25,587.33,659.25,783.99,880].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f,now+1.66+i*0.07);
      g.gain.setValueAtTime(0.0001,now+1.66+i*0.07); g.gain.linearRampToValueAtTime(0.1,now+1.69+i*0.07); g.gain.exponentialRampToValueAtTime(0.0001,now+3.25);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now+1.66+i*0.07); o.stop(now+3.3);
    });
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=3500;
    const cols=[
      {label:"项目总额",val:total,color:"#1f2a24",x:96},
      {label:"本次实收",val:paid,color:"#2c5e4f",x:462},
      {label:"尾款余额",val:bal,color:"#9c6b30",x:828}
    ];
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        ctx.fillStyle="#f7f2e8"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="#3f6659"; ctx.lineWidth=3; ctx.strokeRect(34,34,1212,652);
        ctx.strokeStyle="#c9a96a"; ctx.lineWidth=1.5; ctx.strokeRect(48,48,1184,624);
        ctx.fillStyle="#3f6659"; ctx.font="600 18px sans-serif"; ctx.fillText("璇玑 · 收款确认回执",88,100);
        ctx.fillStyle="#1f2a24"; ctx.font="700 40px serif"; ctx.fillText((d.project||"项目款项收讫凭证").slice(0,26),88,158);
        ctx.fillStyle="#6c756d"; ctx.font="400 19px sans-serif";
        ctx.fillText("付款方："+(d.payer||"客户")+"  ·  收款方："+(d.payee||"收款方")+"  ·  单号："+(d.no||"XJ-REC"),88,198);
        ctx.strokeStyle="rgba(201,169,106,0.7)"; ctx.beginPath(); ctx.moveTo(88,224); ctx.lineTo(1192,224); ctx.stroke();
        const countP=1-Math.pow(1-Math.min(1,el/1450),3);
        cols.forEach(col=>{
          ctx.fillStyle="#fbf8f2"; ctx.strokeStyle="rgba(63,102,89,0.22)"; ctx.lineWidth=1.5;
          ctx.fillRect(col.x,264,336,210); ctx.strokeRect(col.x,264,336,210);
          ctx.fillStyle="#6c756d"; ctx.font="500 20px sans-serif"; ctx.fillText(col.label,col.x+28,318);
          ctx.fillStyle=col.color; ctx.font="700 44px serif"; ctx.fillText(fmt(col.val*countP),col.x+28,396);
          ctx.fillStyle="#c9a96a"; ctx.fillRect(col.x+28,426,Math.max(12,180*countP),3);
        });
        ctx.fillStyle="#5f6b63"; ctx.font="400 18px sans-serif";
        ctx.fillText("收款方式："+(d.method||"银行转账 / 微信 / 支付宝")+"  ·  日期："+(d.date||new Date().toLocaleDateString("zh-CN")),96,544);
        ctx.fillStyle="#8a928a"; ctx.font="400 16px sans-serif";
        ctx.fillText("备注："+(d.note||"款项已核实入账，感谢信任与合作").slice(0,48),96,584);
        if(el>1540){
          const sp=Math.min(1,(el-1540)/220);
          const sc=1.95-0.95*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1078,548); ctx.rotate(-0.16); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.5);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4.5;
          ctx.beginPath(); ctx.arc(0,0,62,0,Math.PI*2); ctx.stroke();
          ctx.lineWidth=1.5; ctx.beginPath(); ctx.arc(0,0,52,0,Math.PI*2); ctx.stroke();
          ctx.fillStyle="#b83b2a"; ctx.font="700 34px serif"; ctx.textAlign="center"; ctx.fillText("收讫",0,10);
          ctx.font="600 14px sans-serif"; ctx.fillText("XUANJI SEAL",0,34);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif"; ctx.fillText("本地直出音画回执 · 不上传任何账目数据",96,646);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await done; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML='<video controls playsinline autoplay loop style="width:100%;max-width:560px;border-radius:12px;border:1px solid rgba(63,102,89,0.25);display:block;margin-bottom:8px" src="'+url+'"></video><a class="btn" href="'+url+'" download="xuanji-receipt-clip.webm">下载 .webm 落印回执</a>';
    document.getElementById("prSt").textContent="✓ 已录制 3.5 秒朱砂落印回执短片";
  }catch(err){box.innerHTML='<div class="muted">录制失败：'+(err&&err.message||err)+'</div>';}
  finally{btn.disabled=false; btn.textContent="录 3.5 秒落印回执";}
}
function prToday(){const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;}
function prCode(dateStr,idx){const d=String(dateStr||prToday()).replace(/-/g,"");return `XJ-${d}-${String((idx||0)+1).padStart(2,"0")}`;}
function prFmt(n){return `¥${(Number(n)||0).toLocaleString("zh-CN",{minimumFractionDigits:0,maximumFractionDigits:2})}`;}
function prEsc(s){return String(s||"").replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));}
const PR_DEF={
  type:"定金确认",
  method:"微信转账",
  client:"城东咖啡小店",
  project:"开业宣传片 3 条",
  total:2400,
  paid:1000,
  date:prToday(),
  seller:"个人工作室",
  note:"收到定金后锁定档期，3 个工作日内提交初稿"
};
let prHist=[];
function prLoadHist(){
  try{const raw=localStorage.getItem(PRHK);if(raw){const a=JSON.parse(raw);if(Array.isArray(a))return a;}}catch{}
  return [];
}
function prSaveHist(){try{localStorage.setItem(PRHK,JSON.stringify(prHist.slice(0,20)));}catch{}}
function prGet(){
  return {
    type:document.getElementById("prType").value,
    method:document.getElementById("prMethod").value,
    client:document.getElementById("prClient").value.trim()||"客户",
    project:document.getElementById("prProject").value.trim()||"约定服务",
    total:Math.max(0,+document.getElementById("prTotal").value||0),
    paid:Math.max(0,+document.getElementById("prPaid").value||0),
    date:document.getElementById("prDate").value||prToday(),
    seller:document.getElementById("prSeller").value.trim()||"收款方",
    note:document.getElementById("prNote").value.trim()
  };
}
function prFill(d){
  document.getElementById("prType").value=d.type||PR_DEF.type;
  document.getElementById("prMethod").value=d.method||PR_DEF.method;
  document.getElementById("prClient").value=d.client||"";
  document.getElementById("prProject").value=d.project||"";
  document.getElementById("prTotal").value=d.total??PR_DEF.total;
  document.getElementById("prPaid").value=d.paid??PR_DEF.paid;
  document.getElementById("prDate").value=d.date||prToday();
  document.getElementById("prSeller").value=d.seller||"";
  document.getElementById("prNote").value=d.note||"";
}
function prMsg(d){
  const remain=Math.max(0,d.total-d.paid);
  const tail=remain<=0?"本单款项已全部结清，感谢信任！":`待收尾款：${prFmt(remain)}（交付确认后结算）`;
  const noteLine=d.note?`\n交付说明：${d.note}`:"";
  return `【${d.type}】\n${d.client}你好，已收到你通过${d.method}支付的款项：\n项目：${d.project}\n合同总额：${prFmt(d.total)}\n本次已收：${prFmt(d.paid)}\n${tail}${noteLine}\n日期：${d.date}\n署名：${d.seller}`;
}
function updateReceipt(){
  const d=prGet();
  try{localStorage.setItem(PRK,JSON.stringify(d));}catch{}
  const remain=Math.max(0,d.total-d.paid);
  const code=prCode(d.date,prHist.length);
  const statusTxt=remain<=0?"已结清":`待收尾款 ${prFmt(remain)}`;
  const statusColor=remain<=0?"#15803d":"#b45309";
  document.getElementById("prPreview").innerHTML=`
    <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:10px">
      <div>
        <span class="badge">${prEsc(d.type)}</span>
        <strong style="margin-left:8px;font-size:17px">${prEsc(d.project)}</strong>
      </div>
      <span class="muted" style="font-size:12px">编号 ${prEsc(code)}</span>
    </div>
    <div class="grid" style="margin-bottom:10px">
      <div class="card" style="padding:10px;box-shadow:none"><div class="muted" style="font-size:12px">合同总额</div><div class="price" style="font-size:19px;margin-top:2px">${prFmt(d.total)}</div></div>
      <div class="card" style="padding:10px;box-shadow:none"><div class="muted" style="font-size:12px">本次已收（${prEsc(d.method)}）</div><div class="price" style="font-size:19px;margin-top:2px;color:var(--accent)">${prFmt(d.paid)}</div></div>
      <div class="card" style="padding:10px;box-shadow:none"><div class="muted" style="font-size:12px">结算状态</div><div style="font-size:17px;font-weight:700;margin-top:4px;color:${statusColor}">${prEsc(statusTxt)}</div></div>
    </div>
    <div class="muted" style="font-size:13px;line-height:1.6">
      客户：<strong>${prEsc(d.client)}</strong> · 日期：${prEsc(d.date)} · 收款方：${prEsc(d.seller)}
      ${d.note?`<br>备注：${prEsc(d.note)}`:""}
    </div>`;
}
function prRenderHist(){
  const box=document.getElementById("prHist");
  document.getElementById("prCount").textContent=`${prHist.length} 张`;
  if(!prHist.length){
    box.innerHTML=`<div class="muted" style="font-size:13px;padding:8px 0">暂无保存记录，点上方「保存单据」即可留档。</div>`;
    return;
  }
  box.innerHTML=prHist.map(h=>`
    <div class="card" style="padding:10px;box-shadow:none">
      <div class="row" style="justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
        <div>
          <strong>${prEsc(h.client)}</strong> <span class="badge" style="margin-left:4px">${prEsc(h.type)}</span>
          <div class="muted" style="font-size:12px;margin-top:4px">${prEsc(h.project)} · 已收 ${prFmt(h.paid)} / 总额 ${prFmt(h.total)} · ${prEsc(h.date)}</div>
        </div>
        <div class="row" style="gap:6px">
          <button class="btn btn-ghost" style="padding:4px 10px;font-size:12px" onclick="prLoadItem('${h.id}')">载入</button>
          <button class="btn btn-ghost" style="padding:4px 10px;font-size:12px" onclick="prCopyItem('${h.id}')">复制</button>
          <button class="btn btn-ghost" style="padding:4px 10px;font-size:12px" onclick="prDelItem('${h.id}')">删除</button>
        </div>
      </div>
    </div>`).join("");
}
function copyReceiptMsg(){
  const d=prGet();
  __museCopy(prMsg(d));
  document.getElementById("prSt").textContent=`✓ 已复制「${d.client}」的${d.type}话术`;
}
function receiptToDeal(){
  const d=prGet();
  const remain=Math.max(0,d.total-d.paid);
  const seal=remain<=0?"已清":"收款";
  const statusLine=remain<=0?"款项已全部结清":`待收尾款：${prFmt(remain)}`;
  __museToDealCard({
    sourceTitle:"收款确认单",
    badge:d.type,
    seal,
    title:d.project,
    subtitle:`客户：${d.client} · ${d.date}`,
    points:`合同总额：${prFmt(d.total)}\n本次已收：${prFmt(d.paid)}（${d.method}）\n${statusLine}\n${d.note||"按约定推进交付"}`,
    price:prFmt(d.paid)
  });
}
function saveReceipt(){
  const d=prGet();
  const item={...d,id:"pr_"+Date.now()+"_"+Math.random().toString(36).slice(2,6),code:prCode(d.date,prHist.length)};
  prHist.unshift(item);
  prSaveHist();
  prRenderHist();
  updateReceipt();
  document.getElementById("prSt").textContent=`✓ 已保存单据 ${item.code}`;
}
function prLoadItem(id){
  const h=prHist.find(x=>x.id===id);if(!h)return;
  prFill(h);updateReceipt();
  document.getElementById("prSt").textContent=`✓ 已载入「${h.client}」的单据`;
}
function prCopyItem(id){
  const h=prHist.find(x=>x.id===id);if(!h)return;
  __museCopy(prMsg(h));
  document.getElementById("prSt").textContent=`✓ 已复制「${h.client}」的确认话术`;
}
function prDelItem(id){
  prHist=prHist.filter(x=>x.id!==id);
  prSaveHist();prRenderHist();updateReceipt();
  document.getElementById("prSt").textContent="✓ 已删除该单据";
}
function resetReceipt(){
  prFill({...PR_DEF,date:prToday()});
  updateReceipt();
  document.getElementById("prSt").textContent="✓ 已恢复默认示例";
}
prHist=prLoadHist();
try{
  const saved=localStorage.getItem(PRK);
  if(saved)prFill({...PR_DEF,...JSON.parse(saved)});
  else prFill(PR_DEF);
}catch{prFill(PR_DEF);}
updateReceipt();
prRenderHist();
""",
    ),
    "delivery_check": (
        """<div class="card">
  <div class="row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <div class="row" style="gap:6px;flex-wrap:wrap">
      <button class="btn btn-ghost" id="dcScVideo" onclick="dcSetScene('video')">短视频</button>
      <button class="btn btn-ghost" id="dcScDesign" onclick="dcSetScene('design')">设计图</button>
      <button class="btn btn-ghost" id="dcScCopy" onclick="dcSetScene('copy')">文案策划</button>
      <button class="btn btn-ghost" id="dcScWeb" onclick="dcSetScene('web')">网站工具</button>
    </div>
    <button class="btn btn-ghost" id="dcSoundBtn" onclick="dcToggleSound()">声音：开</button>
  </div>
  <div class="grid" style="margin-bottom:10px">
    <label class="muted">客户称呼<input id="dcClient" type="text" placeholder="如：王姐烘焙" style="width:100%;margin-top:4px" oninput="dcSaveMeta()"></label>
    <label class="muted">项目名称<input id="dcProj" type="text" placeholder="如：开业宣传片 3 条" style="width:100%;margin-top:4px" oninput="dcSaveMeta()"></label>
  </div>
  <div style="margin-bottom:12px">
    <div class="row" style="justify-content:space-between;margin-bottom:6px;font-size:13px">
      <span id="dcProgTxt" style="font-weight:600">已完成 0 / 0 项</span>
      <span id="dcPctTxt" style="font-weight:700;color:var(--accent)">0%</span>
    </div>
    <div style="height:10px;border-radius:999px;background:rgba(0,0,0,0.08);overflow:hidden">
      <div id="dcBar" style="height:100%;width:0%;border-radius:999px;background:var(--accent);transition:width 0.25s ease"></div>
    </div>
  </div>
  <div id="dcList" style="display:flex;flex-direction:column;gap:8px;margin-bottom:12px"></div>
  <div class="row" style="gap:8px;margin-bottom:12px;flex-wrap:wrap">
    <input id="dcNew" type="text" placeholder="添加自定义验收项…" style="flex:1;min-width:180px" onkeydown="if(event.key==='Enter')dcAdd()">
    <button class="btn btn-ghost" onclick="dcAdd()">添加项</button>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:8px">
    <button class="btn" onclick="dcCopy()">复制验收</button>
    <button class="btn" onclick="dcToDeal()">转成交卡</button>
    <button class="btn" id="dcVidBtn" onclick="dcRecVideo()">录 4 秒验收短片</button>
    <button class="btn btn-ghost" onclick="window.print()">打印存图</button>
    <button class="btn btn-ghost" onclick="dcReset()">恢复默认</button>
  </div>
  <div id="dcSt" class="muted" style="font-size:13px">勾选时播放轻柔五声音阶，全部完成有和弦提示；数据仅存本机</div>
  <div id="dcVidBox" style="margin-top:10px"></div>
</div>""",
        r"""const DCK="muse_delivery_check_v1";
const DC_SCENES={
  video:["画质清晰、无黑边与明显噪点","前 3 秒钩子到位、节奏不拖沓","字幕无错别字、对齐口型","背景音不盖人声、响度舒适","成片格式与时长符合约定"],
  design:["主视觉配色和谐、不刺眼","文字层级清晰、手机端看得清","尺寸比例与导出清晰度正确","无错字、无版权风险素材","源文件与预览图已归档"],
  copy:["核心卖点一句话就能看懂","标题自然不夸张、无违禁词","段落呼吸感好、适合直接转发","价格与交付范围表述准确","结尾有清晰的下一步引导"],
  web:["打开速度顺畅、无报错白屏","手机与电脑端排版均正常","核心按钮字数精简、点按有反馈","本地数据保存正常、刷新不丢","导出或复制结果立即可用"]
};
const DC_LABELS={video:"短视频",design:"设计图",copy:"文案策划",web:"网站工具"};
let dcState={scene:"video",sound:true,client:"城东咖啡小店",proj:"开业宣传片 3 条",items:[]};
let dcAudioCtx=null;
function dcChime(idx,isDone){
  if(!dcState.sound)return;
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    if(!AC)return;
    if(!dcAudioCtx)dcAudioCtx=new AC();
    const now=dcAudioCtx.currentTime;
    const notes=[523.25,587.33,659.25,783.99,880.0,1046.5];
    if(isDone){
      [523.25,659.25,783.99,1046.5].forEach((freq,i)=>{
        const o=dcAudioCtx.createOscillator(),g=dcAudioCtx.createGain();
        o.type="sine";o.frequency.value=freq;
        g.gain.setValueAtTime(0.001,now+i*0.07);
        g.gain.exponentialRampToValueAtTime(0.08,now+i*0.07+0.02);
        g.gain.exponentialRampToValueAtTime(0.0001,now+i*0.07+0.55);
        o.connect(g);g.connect(dcAudioCtx.destination);
        o.start(now+i*0.07);o.stop(now+i*0.07+0.6);
      });
    }else{
      const o=dcAudioCtx.createOscillator(),g=dcAudioCtx.createGain();
      o.type="triangle";o.frequency.value=notes[idx%notes.length];
      g.gain.setValueAtTime(0.001,now);
      g.gain.exponentialRampToValueAtTime(0.07,now+0.015);
      g.gain.exponentialRampToValueAtTime(0.0001,now+0.24);
      o.connect(g);g.connect(dcAudioCtx.destination);
      o.start(now);o.stop(now+0.26);
    }
  }catch{}
}
function dcEsc(s){return String(s||"").replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));}
function dcSave(){try{localStorage.setItem(DCK,JSON.stringify(dcState));}catch{}}
function dcSaveMeta(){
  dcState.client=document.getElementById("dcClient").value.trim();
  dcState.proj=document.getElementById("dcProj").value.trim();
  dcSave();
}
function dcSetScene(sc){
  dcState.scene=sc;
  dcState.items=(DC_SCENES[sc]||DC_SCENES.video).map((t,i)=>({id:"d_"+Date.now()+"_"+i,text:t,done:false}));
  dcSave();dcRender();
  document.getElementById("dcSt").textContent=`✓ 已切换「${DC_LABELS[sc]}」验收清单`;
}
function dcToggleSound(){
  dcState.sound=!dcState.sound;
  dcSave();dcRender();
  if(dcState.sound)dcChime(2,false);
}
function dcToggle(id){
  const it=dcState.items.find(x=>x.id===id);if(!it)return;
  it.done=!it.done;
  const doneCnt=dcState.items.filter(x=>x.done).length;
  dcSave();dcRender();
  if(it.done){
    dcChime(doneCnt-1,doneCnt===dcState.items.length&&dcState.items.length>0);
    if(doneCnt===dcState.items.length&&dcState.items.length>0){
      document.getElementById("dcSt").textContent="🎉 全部通过，可放心发送客户确认验收！";
    }
  }
}
function dcAdd(){
  const inp=document.getElementById("dcNew");
  const txt=inp.value.trim();if(!txt)return;
  dcState.items.push({id:"d_"+Date.now()+"_"+Math.random().toString(36).slice(2,5),text:txt,done:false});
  inp.value="";dcSave();dcRender();
  document.getElementById("dcSt").textContent="✓ 已添加自定义验收项";
}
function dcDel(id){
  dcState.items=dcState.items.filter(x=>x.id!==id);
  dcSave();dcRender();
}
async function dcRecVideo(){
  const btn=document.getElementById("dcVidBtn"), box=document.getElementById("dcVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 4s 验收短片...";
  try{
    const items=(dcState&&Array.isArray(dcState.items)?dcState.items:[]).slice(0,6);
    const total=Math.max(1,(dcState&&dcState.items?dcState.items.length:0));
    const doneCnt=(dcState&&dcState.items?dcState.items.filter(x=>x.done).length:0);
    const pct=Math.round((doneCnt/total)*100);
    const proj=((dcState&&(dcState.project||dcState.title))||document.getElementById("dcProj")?.value||"项目交付验收清单").slice(0,26);
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    const scale=[523.25,587.33,659.25,783.99,880,1046.5];
    items.forEach((it,i)=>{
      const t=now+0.35+i*0.28;
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=it.done?"triangle":"sine"; o.frequency.setValueAtTime(scale[i%scale.length],t);
      g.gain.setValueAtTime(0.0001,t); g.gain.linearRampToValueAtTime(it.done?0.13:0.05,t+0.02); g.gain.exponentialRampToValueAtTime(0.0001,t+0.55);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t); o.stop(t+0.6);
    });
    const thud=ac.createOscillator(), thudG=ac.createGain();
    thud.type="sine"; thud.frequency.setValueAtTime(130,now+2.35); thud.frequency.exponentialRampToValueAtTime(42,now+2.6);
    thudG.gain.setValueAtTime(0.0001,now+2.35); thudG.gain.linearRampToValueAtTime(0.32,now+2.37); thudG.gain.exponentialRampToValueAtTime(0.0001,now+2.65);
    thud.connect(thudG); thudG.connect(dest); thudG.connect(ac.destination); thud.start(now+2.35); thud.stop(now+2.7);
    [523.25,659.25,783.99,1046.5].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f,now+2.42+i*0.06);
      g.gain.setValueAtTime(0.0001,now+2.42+i*0.06); g.gain.linearRampToValueAtTime(0.09,now+2.45+i*0.06); g.gain.exponentialRampToValueAtTime(0.0001,now+3.8);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now+2.42+i*0.06); o.stop(now+3.85);
    });
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=4000;
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        ctx.fillStyle="#f6f1e7"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="#3f6659"; ctx.lineWidth=3; ctx.strokeRect(32,32,1216,656);
        ctx.strokeStyle="#c9a96a"; ctx.lineWidth=1.5; ctx.strokeRect(44,44,1192,632);
        ctx.fillStyle="#264238"; ctx.fillRect(44,44,1192,126);
        ctx.fillStyle="#e8d5a8"; ctx.font="600 17px sans-serif"; ctx.fillText("璇玑 · 交付验收实录",88,92);
        ctx.fillStyle="#f6f1e7"; ctx.font="700 34px serif"; ctx.fillText(proj,88,140);
        const curPct=Math.round(pct*Math.min(1,el/2100));
        ctx.fillStyle="#e8d5a8"; ctx.font="700 42px serif"; ctx.textAlign="right"; ctx.fillText(curPct+"%",1188,136);
        ctx.textAlign="left";
        ctx.fillStyle="rgba(63,102,89,0.16)"; ctx.fillRect(88,198,1104,14);
        ctx.fillStyle="#3f6659"; ctx.fillRect(88,198,1104*(curPct/100),14);
        items.forEach((it,idx)=>{
          const ip=Math.max(0,Math.min(1,(el-320-idx*280)/360));
          const ease=1-Math.pow(1-ip,3);
          const y=250+idx*62;
          ctx.save(); ctx.globalAlpha=ease; ctx.translate((1-ease)*24,0);
          ctx.fillStyle=it.done?"#eef4f0":"#fbf8f2";
          ctx.strokeStyle=it.done?"rgba(63,102,89,0.35)":"rgba(108,117,109,0.22)"; ctx.lineWidth=1.5;
          ctx.fillRect(88,y,880,48); ctx.strokeRect(88,y,880,48);
          ctx.fillStyle=it.done?"#3f6659":"#b8b2a6";
          ctx.beginPath(); ctx.arc(118,y+24,12,0,Math.PI*2); ctx.fill();
          ctx.fillStyle="#ffffff"; ctx.font="700 16px sans-serif"; ctx.textAlign="center";
          ctx.fillText(it.done?"✓":"·",118,y+30); ctx.textAlign="left";
          ctx.fillStyle=it.done?"#1f2a24":"#6c756d"; ctx.font="500 20px sans-serif";
          ctx.fillText(String(it.text||it.name||"验收项").slice(0,36),146,y+31);
          ctx.restore();
        });
        if(el>2320){
          const sp=Math.min(1,(el-2320)/220);
          const sc=1.9-0.9*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1092,456); ctx.rotate(-0.15); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.4);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4; ctx.strokeRect(-54,-54,108,108);
          ctx.strokeStyle="rgba(184,59,42,0.55)"; ctx.lineWidth=1.5; ctx.strokeRect(-45,-45,90,90);
          ctx.fillStyle="#b83b2a"; ctx.font="700 34px serif"; ctx.textAlign="center"; ctx.fillText("验收",0,-2);
          ctx.font="600 18px serif"; ctx.fillText(doneCnt+"/"+total+" 项",0,30);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif"; ctx.fillText("五声音阶逐项核验 · 本地直出 .webm 短片",88,650);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await done; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML='<video controls playsinline autoplay loop style="width:100%;max-width:560px;border-radius:12px;border:1px solid rgba(63,102,89,0.25);display:block;margin-bottom:8px" src="'+url+'"></video><a class="btn" href="'+url+'" download="xuanji-delivery-clip.webm">下载 .webm 验收短片</a>';
    document.getElementById("dcSt").textContent="✓ 已录制 4 秒交付验收实录短片";
  }catch(err){box.innerHTML='<div class="muted">录制失败：'+(err&&err.message||err)+'</div>';}
  finally{btn.disabled=false; btn.textContent="录 4 秒验收短片";}
}
function dcRender(){
  document.getElementById("dcClient").value=dcState.client||"";
  document.getElementById("dcProj").value=dcState.proj||"";
  document.getElementById("dcSoundBtn").textContent=dcState.sound?"声音：开":"声音：关";
  const map={video:"dcScVideo",design:"dcScDesign",copy:"dcScCopy",web:"dcScWeb"};
  Object.keys(map).forEach(k=>{
    const b=document.getElementById(map[k]);
    b.style.borderColor=dcState.scene===k?"var(--accent)":"";
    b.style.color=dcState.scene===k?"var(--accent)":"";
  });
  const total=dcState.items.length,done=dcState.items.filter(x=>x.done).length;
  const pct=total?Math.round(done/total*100):0;
  document.getElementById("dcProgTxt").textContent=`已完成 ${done} / ${total} 项`;
  document.getElementById("dcPctTxt").textContent=`${pct}%`;
  document.getElementById("dcBar").style.width=`${pct}%`;
  const box=document.getElementById("dcList");box.innerHTML="";
  dcState.items.forEach((it,i)=>{
    const row=document.createElement("div");row.className="card";
    row.style.cssText=`padding:10px 12px;box-shadow:none;display:flex;align-items:center;justify-content:space-between;gap:10px;border-color:${it.done?"var(--accent)":""};opacity:${it.done?"0.88":"1"}`;
    row.innerHTML=`<label style="display:flex;align-items:center;gap:10px;flex:1;cursor:pointer;font-size:14px">
      <input type="checkbox" ${it.done?"checked":""} onchange="dcToggle('${it.id}')" style="width:18px;height:18px;accent-color:var(--accent)">
      <span style="${it.done?"text-decoration:line-through;opacity:0.75":""}">${i+1}. ${dcEsc(it.text)}</span>
    </label>
    <button class="btn btn-ghost" style="padding:4px 9px;font-size:12px" onclick="dcDel('${it.id}')">删</button>`;
    box.appendChild(row);
  });
}
function dcCopy(){
  const c=dcState.client||"客户",p=dcState.proj||"本次项目";
  const done=dcState.items.filter(x=>x.done).length,total=dcState.items.length;
  const lines=dcState.items.map((x,i)=>`${x.done?"✓":"○"} ${i+1}. ${x.text}`).join("\n");
  const txt=`【交付验收 · ${p}】\n${c}你好，以下交付项已核对（${done}/${total}）：\n${lines}\n请确认查收；如需微调请直接告诉我。`;
  __museCopy(txt);
  document.getElementById("dcSt").textContent="✓ 已复制验收确认话术";
}
function dcToDeal(){
  const c=dcState.client||"客户",p=dcState.proj||"本次项目";
  const done=dcState.items.filter(x=>x.done).length,total=dcState.items.length;
  const status=total&&done===total?"全部通过":"待收尾确认";
  const pts=dcState.items.slice(0,5).map(x=>`${x.done?"✓":"○"} ${x.text}`).join("\n");
  __museToDealCard({sourceTitle:"交付验收单",badge:DC_LABELS[dcState.scene]||"交付",seal:status==="全部通过"?"通过":"验收",title:p,subtitle:`客户：${c} · ${done}/${total} 项`,points:pts,price:status});
}
function dcReset(){
  dcState.client="城东咖啡小店";
  dcState.proj="开业宣传片 3 条";
  dcSetScene(dcState.scene||"video");
}
try{
  const raw=localStorage.getItem(DCK);
  if(raw){const s=JSON.parse(raw);if(s&&Array.isArray(s.items))dcState={...dcState,...s};}
}catch{}
if(!dcState.items.length){
  dcState.items=DC_SCENES.video.map((t,i)=>({id:"d_"+i,text:t,done:i<2}));
}
dcRender();
""",
    ),
    "voice_prompter": (
        """<div class="card">
  <div class="row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <div class="row" style="gap:6px;flex-wrap:wrap">
      <button class="btn" id="vpPlayBtn" onclick="vpTogglePlay()">开滚提词</button>
      <button class="btn btn-ghost" id="vpRecBtn" onclick="vpToggleRec()">开始录音</button>
      <button class="btn btn-ghost" id="vpMirrorBtn" onclick="vpToggleMirror()">镜像：关</button>
      <button class="btn btn-ghost" id="vpSoundBtn" onclick="vpToggleSound()">倒计音：开</button>
    </div>
    <span id="vpMeta" class="muted" style="font-size:13px">0 字 · 约 0 秒</span>
  </div>
  <div class="grid" style="margin-bottom:10px">
    <label class="muted">滚动速度：<strong id="vpSpdVal">36</strong>
      <input id="vpSpeed" type="range" min="14" max="90" value="36" style="width:100%;margin-top:4px" oninput="vpSyncCtrl()">
    </label>
    <label class="muted">提词字号：<strong id="vpSzVal">28</strong>px
      <input id="vpSize" type="range" min="20" max="44" value="28" style="width:100%;margin-top:4px" oninput="vpSyncCtrl()">
    </label>
  </div>
  <div id="vpStage" style="position:relative;height:210px;overflow-y:auto;border-radius:14px;background:#1b2320;color:#f7f2e8;padding:24px 20px;margin-bottom:10px;border:1px solid rgba(169,135,76,0.45);scroll-behavior:auto">
    <div style="position:sticky;top:36%;left:0;right:0;height:2px;background:rgba(169,135,76,0.55);pointer-events:none;margin-bottom:-2px"></div>
    <div id="vpText" style="font-size:28px;line-height:1.75;white-space:pre-wrap;padding:56px 0 110px;letter-spacing:0.02em"></div>
  </div>
  <label class="muted" style="display:block;margin-bottom:10px">编辑台词（自动保存）
    <textarea id="vpInput" rows="4" style="width:100%;margin-top:4px" oninput="vpOnInput()"></textarea>
  </label>
  <div id="vpAudioWrap" style="display:none;margin-bottom:10px">
    <div class="muted" style="font-size:12px;margin-bottom:4px">刚录好的声音（仅存本机，可当场回听）：</div>
    <audio id="vpAudio" controls style="width:100%"></audio>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:8px">
    <button class="btn" id="vpVidBtn" onclick="vpRecVideo()">录 4.5 秒播音提词片</button>
    <button class="btn" onclick="vpCopy()">复制台词</button>
    <button class="btn" onclick="vpExportCard()">直出脚本卡 PNG</button>
    <button class="btn btn-ghost" id="vpMetroBtn" onclick="vpToggleMetro()">节拍器：关</button>
    <button class="btn" onclick="vpToDeal()">转成交卡</button>
    <button class="btn btn-ghost" onclick="vpResetPos()">回到开头</button>
    <button class="btn btn-ghost" onclick="vpResetDef()">恢复示例</button>
  </div>
  <div id="vpSt" class="muted" style="font-size:13px">点击「开滚提词」会先响 3 声轻柔倒计时再匀速滚动</div>
  <div id="vpVidBox" style="margin-top:10px"></div>
</div>""",
        r"""const VPK="muse_voice_prompter_v1";
const VP_DEF="大家好，今天用 30 秒讲清楚一个接单小习惯。\n\n以前给客户报价，总是发一大段干巴巴的文字，客户看两眼就没下文了。\n\n现在我只做三步：先算清自己的到手净利，再把方案做成一张清清楚楚的确认卡，最后按清单勾项交付。\n\n不花哨、不绕弯，客户觉得省心，成交自然顺得多。";
let vpPlaying=false,vpRaf=0,vpLastTs=0,vpMirror=false,vpSound=true,vpCounting=false;
let vpRec=null,vpChunks=[],vpAudioUrl="",vpActx=null;
let vpMetroOn=false, vpMetroId=0;
function vpToggleMetro(){
  vpMetroOn=!vpMetroOn;
  document.getElementById("vpMetroBtn").textContent=vpMetroOn?"节拍器：开":"节拍器：关";
  clearInterval(vpMetroId);
  if(vpMetroOn){
    vpBeep(520,0.04);
    vpMetroId=setInterval(()=>{ if(vpMetroOn) vpBeep(520,0.035); }, 1000);
    document.getElementById("vpSt").textContent="♪ 60 BPM 播音节拍器已开启，稳住口播停顿节奏";
  } else {
    document.getElementById("vpSt").textContent="已关闭播音节拍器";
  }
}
function vpExportCard(){
  const txt=(document.getElementById("vpInput")?.value||"").trim()||VP_DEF;
  const meta=document.getElementById("vpMeta")?.textContent||"";
  const c=document.createElement("canvas"); c.width=1120; c.height=630;
  const x=c.getContext("2d");
  x.fillStyle="#181d1a"; x.fillRect(0,0,1120,630);
  x.strokeStyle="#d9bc7a"; x.lineWidth=3; x.strokeRect(24,24,1072,582);
  x.fillStyle="#d9bc7a"; x.font="700 18px sans-serif"; x.fillText("璇玑 · 播音级口播脚本卡   "+meta,56,74);
  x.fillStyle="#faf5ea"; x.font="600 24px 'Noto Sans SC',sans-serif";
  const chars=Array.from(txt); let line="", y=138, lines=0;
  for(const ch of chars){
    if(ch==="\n" || line.length>=36){
      x.fillText(line,56,y); y+=42; line=ch==="\n"?"":ch; lines++;
      if(lines>=9){ if(line) x.fillText(line+"…",56,y); line=""; break; }
    } else line+=ch;
  }
  if(line && lines<9) x.fillText(line,56,y);
  x.fillStyle="#c9c0b0"; x.font="500 15px sans-serif";
  x.fillText("XUANJI BROADCAST STUDIO · "+new Date().toLocaleDateString("zh-CN"),56,568);
  x.fillStyle="#a33329"; x.fillRect(988,504,72,72);
  x.strokeStyle="#f4e6d2"; x.lineWidth=2; x.strokeRect(993,509,62,62);
  x.fillStyle="#faf3e6"; x.font="700 24px serif"; x.fillText("璇",1000,536); x.fillText("玑",1025,562);
  vpBeep(880,0.09);
  const a=document.createElement("a"); a.download="xuanji-prompter-script.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("vpSt").textContent="✓ 已直出「播音级口播脚本卡」PNG";
}
async function vpRecVideo(){
  const btn=document.getElementById("vpVidBtn"), st=document.getElementById("vpSt"), box=document.getElementById("vpVidBox");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录制，已改出高清 PNG"; vpExportCard(); return; }
  btn.disabled=true; btn.textContent="录制中 4.5s…"; st.textContent="正在合成播音提词声画短片…";
  const txt=(document.getElementById("vpInput")?.value||"").trim()||VP_DEF;
  const meta=document.getElementById("vpMeta")?.textContent||"";
  const rawLines=[]; let cur="";
  for(const ch of Array.from(txt)){
    if(ch==="\n"||cur.length>=26){ if(cur) rawLines.push(cur); cur=ch==="\n"?"":ch; } else cur+=ch;
  }
  if(cur) rawLines.push(cur);
  const cv=document.createElement("canvas"); cv.width=1280; cv.height=720; const x=cv.getContext("2d");
  const AC=window.AudioContext||window.webkitAudioContext;
  const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
  if(ac&&dest){
    const now=ac.currentTime;
    [523.25,523.25,659.25,783.99,1046.5].forEach((f,i)=>{
      const t0=now+(i<3?i*0.42:(i===3?2.4:3.65));
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=i<3?"sine":"triangle"; o.frequency.setValueAtTime(f,t0);
      g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.09,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.42);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.45);
    });
  }
  const stream=cv.captureStream(30);
  if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
  const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:360px;border-radius:12px;border:1px solid rgba(201,169,106,0.45);background:#181d1a"></video>`+
      `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-prompter-clip.webm" style="text-decoration:none">下载播音提词短片 WebM</a></div>`;
    st.textContent="✓ 4.5 秒播音提词声画短片已直出，页内可播可存";
    btn.disabled=false; btn.textContent="录 4.5 秒播音提词片";
    if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
  };
  rec.start();
  const dur=4500, tStart=performance.now();
  function draw(now){
    const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,2);
    x.fillStyle="#181d1a"; x.fillRect(0,0,1280,720);
    x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
    x.fillStyle="#d9bc7a"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("璇玑 · 播音提词台",64,82);
    x.fillStyle="#9fb8ae"; x.font="500 18px 'Noto Sans SC',sans-serif"; x.fillText(meta+" · 匀速视听提词",280,82);
    x.save(); x.beginPath(); x.rect(64,116,1152,448); x.clip();
    x.fillStyle="rgba(201,169,106,0.12)"; x.fillRect(64,296,1152,64);
    x.strokeStyle="rgba(201,169,106,0.65)"; x.lineWidth=2; x.beginPath(); x.moveTo(64,296); x.lineTo(1216,296); x.moveTo(64,360); x.lineTo(1216,360); x.stroke();
    const totalH=Math.max(220,rawLines.length*62);
    const yOff=340-ease*Math.max(0,totalH-160);
    rawLines.forEach((ln,i)=>{
      const ly=yOff+i*62;
      const dist=Math.abs(ly-336);
      const alpha=Math.max(0.22,1-dist/240);
      x.fillStyle=`rgba(250,245,234,${alpha.toFixed(2)})`;
      x.font=(dist<42?"700 36px":"500 30px")+" 'Noto Sans SC',sans-serif";
      x.fillText(ln,88,ly);
    });
    x.restore();
    for(let i=0;i<36;i++){
      const h=12+Math.abs(Math.sin(p*18+i*0.55))*36*(0.5+0.5*Math.cos(i*0.3));
      x.fillStyle=i%3===0?"#c9a96a":"#3f6659";
      x.fillRect(64+i*28,648-h,14,h);
    }
    if(p>0.76){
      const sp=Math.min(1,(p-0.76)/0.16);
      x.save(); x.translate(1156,608); x.scale(1.3-0.3*sp,1.3-0.3*sp); x.rotate(-0.08); x.globalAlpha=sp;
      x.strokeStyle="#c04232"; x.lineWidth=4; x.strokeRect(-44,-44,88,88);
      x.fillStyle="rgba(192,66,50,0.16)"; x.fillRect(-44,-44,88,88);
      x.fillStyle="#f4e6d2"; x.font="700 28px serif"; x.textAlign="center"; x.fillText("开播",0,10);
      x.restore();
    }
    if(p<1) requestAnimationFrame(draw); else rec.stop();
  }
  requestAnimationFrame(draw);
}
function vpBeep(freq,dur){
  if(!vpSound)return;
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    if(!AC)return;
    if(!vpActx)vpActx=new AC();
    const now=vpActx.currentTime;
    const o=vpActx.createOscillator(),g=vpActx.createGain();
    o.type="sine";o.frequency.value=freq;
    g.gain.setValueAtTime(0.001,now);
    g.gain.exponentialRampToValueAtTime(0.08,now+0.015);
    g.gain.exponentialRampToValueAtTime(0.0001,now+dur);
    o.connect(g);g.connect(vpActx.destination);
    o.start(now);o.stop(now+dur+0.02);
  }catch{}
}
function vpSave(){
  try{
    localStorage.setItem(VPK,JSON.stringify({
      text:document.getElementById("vpInput").value,
      speed:+document.getElementById("vpSpeed").value,
      size:+document.getElementById("vpSize").value,
      sound:vpSound
    }));
  }catch{}
}
function vpSyncCtrl(){
  const spd=+document.getElementById("vpSpeed").value;
  const sz=+document.getElementById("vpSize").value;
  document.getElementById("vpSpdVal").textContent=spd;
  document.getElementById("vpSzVal").textContent=sz;
  const txtEl=document.getElementById("vpText");
  txtEl.style.fontSize=sz+"px";
  txtEl.style.transform=vpMirror?"scaleX(-1)":"none";
  const raw=document.getElementById("vpInput").value;
  const chars=raw.replace(/\s+/g,"").length;
  const cps=Math.max(2.2,spd/10);
  const secs=Math.round(chars/cps);
  document.getElementById("vpMeta").textContent=`${chars} 字 · 约 ${secs} 秒`;
  vpSave();
}
function vpOnInput(){
  document.getElementById("vpText").textContent=document.getElementById("vpInput").value||"请先在下方输入口播台词…";
  vpSyncCtrl();
}
function vpLoop(ts){
  if(!vpPlaying)return;
  if(!vpLastTs)vpLastTs=ts;
  const dt=(ts-vpLastTs)/1000;
  vpLastTs=ts;
  const st=document.getElementById("vpStage");
  const spd=+document.getElementById("vpSpeed").value;
  st.scrollTop+=spd*dt;
  if(st.scrollTop+st.clientHeight>=st.scrollHeight-2){
    vpStopPlay();
    vpBeep(880,0.35);
    document.getElementById("vpSt").textContent="✓ 提词已滚到底部";
    return;
  }
  vpRaf=requestAnimationFrame(vpLoop);
}
function vpStopPlay(){
  vpPlaying=false;vpCounting=false;vpLastTs=0;
  if(vpRaf)cancelAnimationFrame(vpRaf);
  document.getElementById("vpPlayBtn").textContent="开滚提词";
}
function vpTogglePlay(){
  if(vpPlaying||vpCounting){vpStopPlay();document.getElementById("vpSt").textContent="已暂停滚动";return;}
  vpCounting=true;
  const btn=document.getElementById("vpPlayBtn");
  const st=document.getElementById("vpSt");
  let n=3;
  btn.textContent="倒计时 3";
  st.textContent="准备开讲… 3";
  vpBeep(523.25,0.16);
  const iv=setInterval(()=>{
    if(!vpCounting){clearInterval(iv);return;}
    n--;
    if(n>0){
      btn.textContent="倒计时 "+n;
      st.textContent="准备开讲… "+n;
      vpBeep(523.25,0.16);
    }else{
      clearInterval(iv);
      vpCounting=false;vpPlaying=true;vpLastTs=0;
      btn.textContent="暂停滚动";
      st.textContent="正在匀速提词…";
      vpBeep(783.99,0.26);
      vpRaf=requestAnimationFrame(vpLoop);
    }
  },700);
}
async function vpToggleRec(){
  const btn=document.getElementById("vpRecBtn");
  const st=document.getElementById("vpSt");
  if(vpRec&&vpRec.state==="recording"){
    vpRec.stop();
    btn.textContent="开始录音";
    st.textContent="✓ 录音已停止，下方可直接回听";
    return;
  }
  if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia||typeof MediaRecorder==="undefined"){
    st.textContent="当前窗口不支持麦克风录音，可继续使用提词滚动";
    return;
  }
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    vpChunks=[];
    vpRec=new MediaRecorder(stream);
    vpRec.ondataavailable=e=>{if(e.data&&e.data.size>0)vpChunks.push(e.data);};
    vpRec.onstop=()=>{
      stream.getTracks().forEach(t=>t.stop());
      if(vpAudioUrl)URL.revokeObjectURL(vpAudioUrl);
      const blob=new Blob(vpChunks,{type:"audio/webm"});
      vpAudioUrl=URL.createObjectURL(blob);
      const au=document.getElementById("vpAudio");
      au.src=vpAudioUrl;
      document.getElementById("vpAudioWrap").style.display="block";
    };
    vpRec.start();
    btn.textContent="停止录音";
    st.textContent="● 正在录音，讲完点「停止录音」即可回听";
  }catch{
    st.textContent="未获得麦克风权限，可继续使用提词滚动";
  }
}
function vpToggleMirror(){
  vpMirror=!vpMirror;
  document.getElementById("vpMirrorBtn").textContent=vpMirror?"镜像：开":"镜像：关";
  vpSyncCtrl();
}
function vpToggleSound(){
  vpSound=!vpSound;
  document.getElementById("vpSoundBtn").textContent=vpSound?"倒计音：开":"倒计音：关";
  if(vpSound)vpBeep(659.25,0.16);
  vpSave();
}
function vpResetPos(){
  document.getElementById("vpStage").scrollTop=0;
  document.getElementById("vpSt").textContent="已回到台词开头";
}
function vpResetDef(){
  vpStopPlay();
  document.getElementById("vpInput").value=VP_DEF;
  document.getElementById("vpStage").scrollTop=0;
  vpOnInput();
  document.getElementById("vpSt").textContent="✓ 已恢复默认口播示例";
}
function vpCopy(){
  __museCopy(document.getElementById("vpInput").value.trim()||VP_DEF);
  document.getElementById("vpSt").textContent="✓ 已复制口播台词";
}
function vpToDeal(){
  const raw=document.getElementById("vpInput").value.trim()||VP_DEF;
  const lines=raw.split(/\n+/).filter(Boolean);
  __museToDealCard({sourceTitle:"口播提词台",badge:"口播稿",seal:"开讲",title:lines[0]?.slice(0,22)||"口播脚本",subtitle:document.getElementById("vpMeta").textContent,points:lines.slice(1,4).join("\n")||raw.slice(0,80),price:"即刻开拍"});
}
try{
  const bus=JSON.parse(localStorage.getItem("muse_flow_bus_v1")||"null");
  const s=JSON.parse(localStorage.getItem(VPK)||"null");
  if(bus&&bus.to==="voice_prompter"&&bus.text){
    document.getElementById("vpInput").value=bus.text;
    localStorage.removeItem("muse_flow_bus_v1");
    document.getElementById("vpSt").textContent="✓ 已承接上一境送来的口播脚本";
  }else if(s){
    document.getElementById("vpInput").value=s.text||VP_DEF;
    if(s.speed)document.getElementById("vpSpeed").value=s.speed;
    if(s.size)document.getElementById("vpSize").value=s.size;
    if(typeof s.sound==="boolean")vpSound=s.sound;
    document.getElementById("vpSoundBtn").textContent=vpSound?"倒计音：开":"倒计音：关";
  }else{
    document.getElementById("vpInput").value=VP_DEF;
  }
}catch{document.getElementById("vpInput").value=VP_DEF;}
vpOnInput();
""",
    ),
    "inspiration_draw": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:6px;flex-wrap:wrap;margin-bottom:12px" id="idCats">
    <button class="btn" data-cat="all" onclick="idSetCat('all',this)">全部灵感</button>
    <button class="btn btn-ghost" data-cat="geek" onclick="idSetCat('geek',this)">极客黑科技</button>
    <button class="btn btn-ghost" data-cat="oss" onclick="idSetCat('oss',this)">开源白嫖</button>
    <button class="btn btn-ghost" data-cat="canto" onclick="idSetCat('canto',this)">粤语影视</button>
    <button class="btn btn-ghost" data-cat="asmr" onclick="idSetCat('asmr',this)">ASMR声景</button>
  </div>
  <div id="idStage" style="border-radius:14px;background:linear-gradient(145deg,#202925,#2b251c);color:#f6f1e6;padding:22px;border:1px solid rgba(169,135,76,0.48);margin-bottom:12px">
    <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#d6bc84;letter-spacing:0.08em">
      <span id="idTag">极客黑科技</span>
      <span id="idNo">签号 #01</span>
    </div>
    <h2 id="idTitle" style="margin:10px 0 8px;font-size:21px;line-height:1.4;color:#faf5ea"></h2>
    <p id="idHook" style="margin:0 0 10px;font-size:14px;line-height:1.65;color:rgba(246,241,230,0.88)"></p>
    <div id="idAction" style="font-size:12.5px;color:#c9dfcf;border-top:1px solid rgba(255,255,255,0.12);padding-top:10px"></div>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:8px">
    <button class="btn" onclick="idRoll()" onmousedown="idBambooRattle()">摇一签</button>
    <button class="btn" id="idRecBtn" onclick="idRecVideo()">录 4 秒抽签短片</button>
    <button class="btn btn-ghost" onclick="idExportPng()">直出日签图</button>
    <button class="btn btn-ghost" onclick="idToPrompter()">送去口播</button>
    <button class="btn btn-ghost" onclick="idToSpar()">送去切磋</button>
    <button class="btn btn-ghost" onclick="idToDeal()">转成交卡</button>
  </div>
  <canvas id="idCanvas" width="900" height="540" style="display:none"></canvas>
  <div id="idSt" class="muted" style="font-size:13px">摇到上头的灵感，可录 4 秒带声抽签短片或顺流送去下一境</div>
  <div id="idVidBox" style="margin-top:8px"></div>
</div>""",
        r"""const ID_POOL=[
  {c:"geek",tag:"极客黑科技",t:"旧显卡榨干 50 tok/s：不花一分钱把 35B 大模型塞进 12G 显存",h:"别再被高价云 API 割韭菜，用开源量化 + MoE 缓存直出，实测桌面丝滑还不卡浏览器。",a:"玩法：录一段 20 秒终端跑分 + 显存占用对比，配 3 句反常识开场白。"},
  {c:"geek",tag:"极客黑科技",t:"把枯燥命令行装进一枚美到窒息的按钮里",h:"真正牛的技术不是炫黑框代码，而是让不懂技术的人点一下就听见声音、看见成品。",a:"玩法：展示点前点后 5 秒对比，评论区最容易问「这软件叫什么」。"},
  {c:"oss",tag:"开源白嫖",t:"每月省下 300 块订阅费：我用 3 个开源平替搭了私人工作台",h:"白嫖不是贪便宜，是把数据、速度和自由权全部拿回自己本地硬盘里。",a:"玩法：列出 3 个免费开源工具 + 实测耗时，末尾丢出讨论题。"},
  {c:"oss",tag:"开源白嫖",t:"零云端零抽成：本地直出 PNG 卡片，断网也能接单收款",h:"把高颜值的报价、收款、验收全都做成离线直出，既保护隐私又快到离谱。",a:"玩法：现场演示断网导出高清图，发群里最容易被追问怎么装。"},
  {c:"canto",tag:"粤语影视",t:"为什么老港片 3 秒就能把人拉进戏里？拆解极致镜头与粤语节奏",h:"不是滤镜贵，是台词短、留白狠、环境音干净——这套节奏直接能套进短视频口播。",a:"玩法：挑一段 10 秒经典粤语对白，配字幕拆解重音与停顿点。"},
  {c:"canto",tag:"粤语影视",t:"用开源压制与调色参数，把老粤语片修复出胶片级通透感",h:"极致优化的爽点在于肉眼可见的质变：颗粒、暗部、人声齿音一次理顺。",a:"玩法：做左右分屏对比图，配一句「这才是老片该有的样子」。"},
  {c:"asmr",tag:"ASMR声景",t:"深夜写码防焦虑配方：细雨 45% + 轻壁炉 25% + 颂钵微鸣",h:"人专注不下来往往不是懒，是环境太干太吵。调一杯贴耳声景，30 秒沉进心流。",a:"玩法：直接切到声景白噪台调好参数，录 15 秒贴耳采样配暖金封面。"},
  {c:"asmr",tag:"ASMR声景",t:"给软件交互加上五声音阶与纸张触感，点按钮本身就会上瘾",h:"美和声音是第一生产力：每勾选一项响起玉磬清音，干活都会变成享受。",a:"玩法：录一段无解说纯交互声效，发出来天然带极客审美滤镜。"}
];
let idCat="all",idCur=ID_POOL[0],idActx=null;
function idBambooRattle(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    const ctx=new AC(), now=ctx.currentTime;
    [0,0.06,0.13,0.21,0.30].forEach(dt=>{
      const o=ctx.createOscillator(), g=ctx.createGain();
      o.type="triangle"; o.frequency.setValueAtTime(680+Math.random()*360, now+dt);
      o.frequency.exponentialRampToValueAtTime(220, now+dt+0.032);
      g.gain.setValueAtTime(0.085, now+dt); g.gain.exponentialRampToValueAtTime(0.0008, now+dt+0.038);
      o.connect(g); g.connect(ctx.destination); o.start(now+dt); o.stop(now+dt+0.042);
    });
    const b=ctx.createOscillator(), bg=ctx.createGain();
    b.type="sine"; b.frequency.setValueAtTime(880, now+0.36);
    bg.gain.setValueAtTime(0.07, now+0.36); bg.gain.exponentialRampToValueAtTime(0.0008, now+0.88);
    b.connect(bg); bg.connect(ctx.destination); b.start(now+0.36); b.stop(now+0.90);
  }catch{}
}
function idChime(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    if(!AC)return;
    if(!idActx)idActx=new AC();
    const now=idActx.currentTime;
    [523.25,659.25,783.99].forEach((f,i)=>{
      const o=idActx.createOscillator(),g=idActx.createGain();
      o.type="triangle";o.frequency.value=f;
      g.gain.setValueAtTime(0.001,now+i*0.05);
      g.gain.exponentialRampToValueAtTime(0.06,now+i*0.05+0.015);
      g.gain.exponentialRampToValueAtTime(0.0001,now+i*0.05+0.26);
      o.connect(g);g.connect(idActx.destination);
      o.start(now+i*0.05);o.stop(now+i*0.05+0.28);
    });
  }catch{}
}
function idSetCat(cat,btn){
  idCat=cat;
  document.querySelectorAll("#idCats button").forEach(b=>b.className=b===btn?"btn":"btn btn-ghost");
  idRoll();
}
function idRender(item,idx){
  idCur=item;
  document.getElementById("idTag").textContent=item.tag;
  document.getElementById("idNo").textContent="签号 #"+String(idx+1).padStart(2,"0");
  document.getElementById("idTitle").textContent=item.t;
  document.getElementById("idHook").textContent=item.h;
  document.getElementById("idAction").textContent=item.a;
}
function idRoll(){
  const list=idCat==="all"?ID_POOL:ID_POOL.filter(x=>x.c===idCat);
  let pick=list[Math.floor(Math.random()*list.length)];
  if(list.length>1&&pick===idCur)pick=list[(list.indexOf(idCur)+1)%list.length];
  idRender(pick,ID_POOL.indexOf(pick));
  idChime();
  document.getElementById("idSt").textContent="✓ 已摇出新签，可直出日签图或顺流送去下一境";
}
function idDrawFrame(cv, prog){
  const ctx=cv.getContext("2d"), w=cv.width, h=cv.height;
  const bg=ctx.createLinearGradient(0,0,w,h);
  bg.addColorStop(0,"#f7f3ea"); bg.addColorStop(1,"#ece4d4");
  ctx.fillStyle=bg; ctx.fillRect(0,0,w,h);
  ctx.strokeStyle="#a9874c"; ctx.lineWidth=3; ctx.strokeRect(26,26,w-52,h-52);
  ctx.strokeStyle="rgba(63,102,89,0.25)"; ctx.lineWidth=1; ctx.strokeRect(36,36,w-72,h-72);
  const ease=1-Math.pow(1-Math.min(1,prog*2.2),3);
  ctx.save(); ctx.globalAlpha=Math.min(1,prog*2.6);
  ctx.fillStyle="#3f6659"; ctx.fillRect(58,64,126,34);
  ctx.fillStyle="#f6f3ed"; ctx.font="600 16px sans-serif"; ctx.fillText(idCur.tag,74,87);
  ctx.fillStyle="#a9874c"; ctx.font="600 15px sans-serif"; ctx.fillText("璇玑 · 灵感抽签",708,87);
  const slideY=(1-ease)*26;
  ctx.fillStyle="#24211c"; ctx.font="700 32px 'Noto Serif SC',sans-serif";
  const wrap=(t,x,y,mw,lh)=>{let line="",cy=y;for(const ch of t){if(ctx.measureText(line+ch).width>mw){ctx.fillText(line,x,cy);line=ch;cy+=lh;}else line+=ch;}if(line)ctx.fillText(line,x,cy);return cy+lh;};
  let y=wrap(idCur.t,58,156+slideY,784,46);
  ctx.globalAlpha=Math.max(0,Math.min(1,(prog-0.18)*2.5));
  ctx.fillStyle="#4e493f"; ctx.font="400 22px 'Noto Sans SC',sans-serif";
  y=wrap(idCur.h,58,y+16,784,34);
  ctx.strokeStyle="rgba(169,135,76,0.42)"; ctx.beginPath(); ctx.moveTo(58,412); ctx.lineTo(58+784*ease,412); ctx.stroke();
  ctx.globalAlpha=Math.max(0,Math.min(1,(prog-0.36)*2.6));
  ctx.fillStyle="#3f6659"; ctx.font="600 19px 'Noto Sans SC',sans-serif";
  wrap(idCur.a,58,448,720,28);
  ctx.strokeStyle="#a63429"; ctx.lineWidth=2.4; ctx.strokeRect(790,428,54,54);
  ctx.fillStyle="#a63429"; ctx.font="700 18px 'Noto Serif SC',serif"; ctx.fillText("灵感",799,462);
  ctx.restore();
}
function idExportPng(){
  const cv=document.getElementById("idCanvas");
  idDrawFrame(cv, 1);
  const a=document.createElement("a");a.download=`xuanji-inspire-${Date.now()}.png`;a.href=cv.toDataURL("image/png");a.click();
  document.getElementById("idSt").textContent="✓ 已直出高清日签 PNG";
}
function idRecVideo(){
  const btn=document.getElementById("idRecBtn"), st=document.getElementById("idSt"), box=document.getElementById("idVidBox");
  const cv=document.getElementById("idCanvas");
  if(!cv.captureStream || typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录屏，请使用直出日签图"; return; }
  btn.disabled=true; btn.textContent="录制中 4s..."; st.textContent="正在合成竹签摇响 + 玉磬落签短片...";
  let ac=null, dest=null;
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    ac=new AC(); dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    [0,0.07,0.15,0.24,0.34,0.45].forEach(dt=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="triangle"; o.frequency.setValueAtTime(660+Math.random()*380, now+dt);
      o.frequency.exponentialRampToValueAtTime(210, now+dt+0.036);
      g.gain.setValueAtTime(0.09, now+dt); g.gain.exponentialRampToValueAtTime(0.0008, now+dt+0.042);
      o.connect(g); g.connect(ac.destination); g.connect(dest); o.start(now+dt); o.stop(now+dt+0.048);
    });
    [523.25,659.25,783.99,1046.5].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f, now+0.65+i*0.12);
      g.gain.setValueAtTime(0.06, now+0.65+i*0.12); g.gain.exponentialRampToValueAtTime(0.0006, now+2.6+i*0.2);
      o.connect(g); g.connect(ac.destination); g.connect(dest); o.start(now+0.65+i*0.12); o.stop(now+2.9+i*0.2);
    });
  }catch{}
  const tracks=[...cv.captureStream(30).getVideoTracks(), ...(dest?dest.stream.getAudioTracks():[])];
  const stream=new MediaStream(tracks);
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
  rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}), url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:12px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-inspire-clip.webm">下载 4 秒抽签短片 (.webm)</a></div>`;
    btn.disabled=false; btn.textContent="录 4 秒抽签短片"; st.textContent="✓ 抽签短片已就绪，可直接回看或下载";
    if(ac) try{ac.close();}catch{}
  };
  rec.start();
  const t0=performance.now();
  (function step(){
    const el=performance.now()-t0;
    idDrawFrame(cv, Math.min(1, el/3800));
    if(el<4000) requestAnimationFrame(step); else rec.stop();
  })();
}
function idToPrompter(){
  const script=`${idCur.t}\n\n${idCur.h}\n\n${idCur.a}`;
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"voice_prompter",text:script}));}catch{}
  __museOpenTool("voice_prompter");
}
function idToSpar(){
  const idea=`${idCur.t}\n${idCur.h}`;
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"idea_spar",text:idea,tag:idCur.tag}));}catch{}
  __museOpenTool("idea_spar");
}
function idToDeal(){
  __museToDealCard({sourceTitle:"灵感抽签台",badge:idCur.tag,seal:"趣玩",title:idCur.t.slice(0,22),subtitle:idCur.h.slice(0,30),points:idCur.h+"\n"+idCur.a,price:""});
}
idRender(ID_POOL[0],0);
""",
    ),
    "soundscape_mix": (
        """<div class="card">
  <div class="row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
    <div class="row" style="gap:6px;flex-wrap:wrap">
      <button class="btn" id="ssPlayBtn" onclick="ssToggle()">开启声场</button>
      <button class="btn btn-ghost" onclick="ssPreset('code')">深夜写码</button>
      <button class="btn btn-ghost" onclick="ssPreset('canto')">粤影配音</button>
      <button class="btn btn-ghost" onclick="ssPreset('zen')">极速放空</button>
    </div>
    <span id="ssBadge" class="badge">静音待命</span>
  </div>
  <canvas id="ssWave" width="760" height="84" style="width:100%;height:84px;border-radius:12px;background:#1b2320;border:1px solid rgba(169,135,76,0.4);margin-bottom:12px;display:block"></canvas>
  <div class="grid" style="margin-bottom:12px">
    <label class="muted">细雨窗声：<strong id="ssV0">45</strong>%<input id="ssS0" type="range" min="0" max="100" value="45" style="width:100%;margin-top:4px" oninput="ssSync()"></label>
    <label class="muted">壁炉微火：<strong id="ssV1">25</strong>%<input id="ssS1" type="range" min="0" max="100" value="25" style="width:100%;margin-top:4px" oninput="ssSync()"></label>
    <label class="muted">颂钵泛音：<strong id="ssV2">20</strong>%<input id="ssS2" type="range" min="0" max="100" value="20" style="width:100%;margin-top:4px" oninput="ssSync()"></label>
    <label class="muted">Alpha脑波：<strong id="ssV3">15</strong>%<input id="ssS3" type="range" min="0" max="100" value="15" style="width:100%;margin-top:4px" oninput="ssSync()"></label>
    <label class="muted">机械键盘：<strong id="ssV4">35</strong>%<input id="ssS4" type="range" min="0" max="100" value="35" style="width:100%;margin-top:4px" oninput="ssSyncKey()"></label>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:6px">
    <button class="btn btn-ghost" onclick="ssStrike('bowl')">轻敲颂钵</button>
    <button class="btn btn-ghost" onclick="ssStrike('wood')">清敲木鱼</button>
    <button class="btn btn-ghost" onclick="ssStrikeKey()">敲机械键</button>
    <button class="btn" id="ssRecBtn" onclick="ssRecVideo()">录 6 秒声景短片</button>
    <button class="btn btn-ghost" onclick="ssExportCard()">直出氛围卡 PNG</button>
    <button class="btn btn-ghost" onclick="__museOpenTool('voice_prompter')">顺流去口播</button>
  </div>
  <div id="ssSt" class="muted" style="font-size:13px">纯 Web Audio 实时物理合成，零外链、零卡顿，可直出 6 秒带声声景短片</div>
  <div id="ssVidBox" style="margin-top:8px"></div>
</div>""",
        r"""let ssCtx=null,ssDest=null,ssOn=false,ssNodes=null,ssRaf=0,ssPhase=0;
let ssKeyTimer=0;
function ssStrikeKey(){
  if(!ssEnsure()) return;
  if(ssCtx.state==="suspended") ssCtx.resume();
  const now=ssCtx.currentTime;
  const o1=ssCtx.createOscillator(), g1=ssCtx.createGain();
  o1.type="triangle"; o1.frequency.setValueAtTime(1850+Math.random()*520, now);
  o1.frequency.exponentialRampToValueAtTime(310, now+0.022);
  g1.gain.setValueAtTime(0.085, now); g1.gain.exponentialRampToValueAtTime(0.0008, now+0.028);
  o1.connect(g1); g1.connect(ssCtx.destination); if(ssDest) g1.connect(ssDest); o1.start(now); o1.stop(now+0.03);
  const o2=ssCtx.createOscillator(), g2=ssCtx.createGain();
  o2.type="sine"; o2.frequency.setValueAtTime(210+Math.random()*45, now+0.006);
  o2.frequency.exponentialRampToValueAtTime(78, now+0.055);
  g2.gain.setValueAtTime(0.11, now+0.006); g2.gain.exponentialRampToValueAtTime(0.0008, now+0.06);
  o2.connect(g2); g2.connect(ssCtx.destination); if(ssDest) g2.connect(ssDest); o2.start(now+0.006); o2.stop(now+0.065);
}
function ssScheduleKeyLoop(){
  clearTimeout(ssKeyTimer);
  const v=+(document.getElementById("ssS4")?.value||0);
  if(!ssOn || v<=0) return;
  ssStrikeKey();
  const baseMs=Math.max(115, 760 - v*6.2);
  ssKeyTimer=setTimeout(ssScheduleKeyLoop, baseMs + Math.random()*baseMs*0.65);
}
function ssSyncKey(){
  const v=+(document.getElementById("ssS4")?.value||0);
  const el=document.getElementById("ssV4"); if(el) el.textContent=String(v);
  if(ssOn && v>0) ssScheduleKeyLoop(); else clearTimeout(ssKeyTimer);
}
function ssExportCard(){
  const c=document.createElement("canvas"); c.width=1080; c.height=600;
  const x=c.getContext("2d");
  x.fillStyle="#141816"; x.fillRect(0,0,1080,600);
  x.strokeStyle="#a9874c"; x.lineWidth=3; x.strokeRect(24,24,1032,552);
  x.fillStyle="#d9bc7a"; x.font="700 18px sans-serif"; x.fillText("璇玑 · 今晚专注声景氛围卡",56,74);
  x.fillStyle="#faf5ea"; x.font="700 36px 'Noto Sans SC',sans-serif"; x.fillText("深夜极客书桌 · 五轨 ASMR 配方",56,130);
  const tracks=[
    ["细雨窗声",+(document.getElementById("ssS0")?.value||0)],
    ["壁炉微火",+(document.getElementById("ssS1")?.value||0)],
    ["颂钵泛音",+(document.getElementById("ssS2")?.value||0)],
    ["Alpha脑波",+(document.getElementById("ssS3")?.value||0)],
    ["机械键盘",+(document.getElementById("ssS4")?.value||0)],
  ];
  let y=200;
  tracks.forEach(([nm,val])=>{
    x.fillStyle="#e6dfd0"; x.font="600 19px 'Noto Sans SC',sans-serif"; x.fillText(nm,56,y);
    x.fillStyle="rgba(255,255,255,0.14)"; x.fillRect(170,y-15,380,14);
    x.fillStyle=val>45?"#d9bc7a":"#3f6659"; x.fillRect(170,y-15,Math.round(3.8*val),14);
    x.fillStyle="#d9bc7a"; x.font="600 17px monospace"; x.fillText(val+"%",568,y);
    y+=50;
  });
  x.fillStyle="#c9c0b0"; x.font="500 15px sans-serif";
  x.fillText("LOCAL-FIRST WEB AUDIO · " + new Date().toLocaleString("zh-CN"),56,542);
  x.fillStyle="#a33329"; x.fillRect(948,476,72,72);
  x.strokeStyle="#f4e6d2"; x.lineWidth=2; x.strokeRect(953,481,62,62);
  x.fillStyle="#faf3e6"; x.font="700 24px serif"; x.fillText("璇",960,508); x.fillText("玑",985,534);
  const a=document.createElement("a"); a.download="xuanji-asmr-mood.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("ssSt").textContent="✓ 已直出「今晚专注氛围卡」PNG";
}
function ssEnsure(){
  if(ssCtx)return true;
  const AC=window.AudioContext||window.webkitAudioContext;
  if(!AC)return false;
  ssCtx=new AC();
  ssDest=ssCtx.createMediaStreamDestination();
  const sr=ssCtx.sampleRate,len=sr*2;
  const bRain=ssCtx.createBuffer(1,len,sr),dRain=bRain.getChannelData(0);
  let last=0;
  for(let i=0;i<len;i++){const w=Math.random()*2-1;last=(last+0.08*w)/1.08;dRain[i]=last*2.2;}
  const rain=ssCtx.createBufferSource();rain.buffer=bRain;rain.loop=true;
  const fRain=ssCtx.createBiquadFilter();fRain.type="bandpass";fRain.frequency.value=900;fRain.Q.value=0.7;
  const gRain=ssCtx.createGain();gRain.gain.value=0;
  rain.connect(fRain);fRain.connect(gRain);gRain.connect(ssCtx.destination);gRain.connect(ssDest);rain.start();

  const bFire=ssCtx.createBuffer(1,len,sr),dFire=bFire.getChannelData(0);
  let lf=0;
  for(let i=0;i<len;i++){const w=Math.random()*2-1;lf=(lf+0.02*w)/1.02;dFire[i]=lf*3.2+(Math.random()>0.9992?(Math.random()*2-1)*0.9:0);}
  const fire=ssCtx.createBufferSource();fire.buffer=bFire;fire.loop=true;
  const fFire=ssCtx.createBiquadFilter();fFire.type="lowpass";fFire.frequency.value=320;
  const gFire=ssCtx.createGain();gFire.gain.value=0;
  fire.connect(fFire);fFire.connect(gFire);gFire.connect(ssCtx.destination);gFire.connect(ssDest);fire.start();

  const bowl=ssCtx.createOscillator();bowl.type="sine";bowl.frequency.value=174;
  const bowl2=ssCtx.createOscillator();bowl2.type="sine";bowl2.frequency.value=348.6;
  const gBowl=ssCtx.createGain();gBowl.gain.value=0;
  bowl.connect(gBowl);bowl2.connect(gBowl);gBowl.connect(ssCtx.destination);gBowl.connect(ssDest);bowl.start();bowl2.start();

  const aL=ssCtx.createOscillator();aL.type="sine";aL.frequency.value=200;
  const aR=ssCtx.createOscillator();aR.type="sine";aR.frequency.value=210;
  const gAlpha=ssCtx.createGain();gAlpha.gain.value=0;
  aL.connect(gAlpha);aR.connect(gAlpha);gAlpha.connect(ssCtx.destination);gAlpha.connect(ssDest);aL.start();aR.start();

  ssNodes={gRain,gFire,gBowl,gAlpha};
  return true;
}
function ssVals(){return [0,1,2,3].map(i=>+document.getElementById("ssS"+i).value);}
function ssSync(){
  const v=ssVals();
  v.forEach((n,i)=>document.getElementById("ssV"+i).textContent=n);
  if(!ssNodes||!ssCtx)return;
  const t=ssCtx.currentTime,m=ssOn?1:0;
  ssNodes.gRain.gain.setTargetAtTime(m*(v[0]/100)*0.22,t,0.08);
  ssNodes.gFire.gain.setTargetAtTime(m*(v[1]/100)*0.28,t,0.08);
  ssNodes.gBowl.gain.setTargetAtTime(m*(v[2]/100)*0.045,t,0.08);
  ssNodes.gAlpha.gain.setTargetAtTime(m*(v[3]/100)*0.035,t,0.08);
}
function ssDraw(){
  const cv=document.getElementById("ssWave"),ctx=cv.getContext("2d");
  const w=cv.width,h=cv.height;
  ctx.fillStyle="#1b2320";ctx.fillRect(0,0,w,h);
  const v=ssVals(),amp=ssOn?((v[0]+v[1]+v[2]+v[3])/400):0.04;
  ctx.strokeStyle=ssOn?"#c9a96a":"rgba(201,169,106,0.35)";ctx.lineWidth=2;ctx.beginPath();
  for(let x=0;x<w;x+=4){
    const y=h/2+Math.sin(x*0.025+ssPhase)*18*amp+Math.sin(x*0.06-ssPhase*1.4)*9*amp;
    if(x===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
  }
  ctx.stroke();
  ssPhase+=ssOn?0.09:0.015;
  ssRaf=requestAnimationFrame(ssDraw);
}
function ssToggle(){
  if(!ssEnsure()){document.getElementById("ssSt").textContent="当前环境不支持 Web Audio";return;}
  if(ssCtx.state==="suspended")ssCtx.resume();
  ssOn=!ssOn;
  document.getElementById("ssPlayBtn").textContent=ssOn?"暂停声场":"开启声场"; if(ssOn) ssScheduleKeyLoop(); else clearTimeout(ssKeyTimer);
  document.getElementById("ssBadge").textContent=ssOn?"声场运行中":"静音待命";
  ssSync();
  document.getElementById("ssSt").textContent=ssOn?"✓ 已开启实时合成声场，可拖动滑块微调配方":"已暂停声场";
}
function ssPreset(k){
  const map={code:[45,25,15,20],canto:[20,40,10,0],zen:[55,10,45,30]};
  const arr=map[k]||[45,25,20,15];
  arr.forEach((n,i)=>document.getElementById("ssS"+i).value=n);
  if(!ssOn)ssToggle();else ssSync();
  document.getElementById("ssSt").textContent="✓ 已切换预设配方，实时生效";
}
function ssStrike(kind){
  if(!ssEnsure())return;
  if(ssCtx.state==="suspended")ssCtx.resume();
  const now=ssCtx.currentTime,o=ssCtx.createOscillator(),g=ssCtx.createGain();
  if(kind==="bowl"){
    o.type="sine";o.frequency.setValueAtTime(396,now);
    g.gain.setValueAtTime(0.001,now);g.gain.exponentialRampToValueAtTime(0.14,now+0.02);g.gain.exponentialRampToValueAtTime(0.0001,now+2.4);
    o.connect(g);g.connect(ssCtx.destination);if(ssDest)g.connect(ssDest);o.start(now);o.stop(now+2.45);
  }else{
    o.type="triangle";o.frequency.setValueAtTime(720,now);o.frequency.exponentialRampToValueAtTime(420,now+0.08);
    g.gain.setValueAtTime(0.001,now);g.gain.exponentialRampToValueAtTime(0.18,now+0.008);g.gain.exponentialRampToValueAtTime(0.0001,now+0.14);
    o.connect(g);g.connect(ssCtx.destination);if(ssDest)g.connect(ssDest);o.start(now);o.stop(now+0.16);
  }
}
function ssRecVideo(){
  const btn=document.getElementById("ssRecBtn"), st=document.getElementById("ssSt"), box=document.getElementById("ssVidBox");
  if(!ssEnsure()){ st.textContent="当前环境不支持 Web Audio"; return; }
  if(!ssOn) ssToggle();
  const rc=document.createElement("canvas"); rc.width=840; rc.height=472;
  if(!rc.captureStream || typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录屏，请使用氛围卡 PNG"; return; }
  btn.disabled=true; btn.textContent="录制中 6s..."; st.textContent="正在录制 6 秒五轨 ASMR 声景短片...";
  ssStrike("bowl");
  const tracks=[...rc.captureStream(30).getVideoTracks(), ...(ssDest?ssDest.stream.getAudioTracks():[])];
  const stream=new MediaStream(tracks);
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
  rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}), url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:12px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-soundscape.webm">下载 6 秒声景短片 (.webm)</a></div>`;
    btn.disabled=false; btn.textContent="录 6 秒声景短片"; st.textContent="✓ 6 秒声景短片已就绪，可直接试听或下载";
  };
  rec.start();
  const rx=rc.getContext("2d"), t0=performance.now();
  (function frame(){
    const el=(performance.now()-t0)/1000, v=ssVals(), kv=+(document.getElementById("ssS4")?.value||0);
    rx.fillStyle="#141b18"; rx.fillRect(0,0,840,472);
    rx.strokeStyle="rgba(201,169,106,0.45)"; rx.lineWidth=2; rx.strokeRect(20,20,800,432);
    for(let k=0;k<4;k++){
      const r=((el*42+k*52)%185)+18, a=Math.max(0,0.28*(1-r/205));
      rx.beginPath(); rx.arc(620,236,r,0,Math.PI*2); rx.strokeStyle=`rgba(88,166,142,${a})`; rx.lineWidth=1.6; rx.stroke();
    }
    rx.fillStyle="#d9bc7a"; rx.font="600 15px sans-serif"; rx.fillText("璇玑 · 五轨 ASMR 实录声景",46,62);
    rx.fillStyle="#faf5ea"; rx.font="700 28px 'Noto Serif SC',sans-serif"; rx.fillText("雨声 · 微火 · 颂钵 · 专注心流",46,104);
    const items=[["细雨窗声",v[0]],["壁炉微火",v[1]],["颂钵泛音",v[2]],["Alpha脑波",v[3]],["机械键盘",kv]];
    items.forEach(([nm,val],idx)=>{
      const y=166+idx*42;
      rx.fillStyle="#e2dacb"; rx.font="500 16px sans-serif"; rx.fillText(nm,46,y);
      rx.fillStyle="rgba(255,255,255,0.12)"; rx.fillRect(142,y-13,220,10);
      rx.fillStyle=val>40?"#c9a96a":"#3f6659"; rx.fillRect(142,y-13,Math.round(2.2*val),10);
      rx.fillStyle="#c9a96a"; rx.font="600 14px monospace"; rx.fillText(val+"%",374,y);
    });
    rx.strokeStyle="#c9a96a"; rx.lineWidth=2.2; rx.beginPath();
    for(let px=46;px<794;px+=6){
      const py=404+Math.sin(px*0.03+el*4.2)*14+Math.sin(px*0.07-el*2.8)*6;
      if(px===46)rx.moveTo(px,py);else rx.lineTo(px,py);
    }
    rx.stroke();
    if(el<6.0) requestAnimationFrame(frame); else rec.stop();
  })();
}
ssDraw();
""",
    ),
    "idea_spar": (
        """<div class="card">
  <label class="muted" style="display:block;margin-bottom:8px">写下你的想法、折腾心得或待讨论观点：
    <textarea id="spInput" rows="3" style="width:100%;margin-top:4px" placeholder="例如：用本地 ROCm 跑 35B 开源模型，比花钱买云 API 爽在哪？"></textarea>
  </label>
  <div class="row" style="justify-content:flex-start;gap:6px;flex-wrap:wrap;margin-bottom:12px" id="spRoles">
    <button class="btn" data-role="geek" onclick="spRole('geek',this)">挑刺极客</button>
    <button class="btn btn-ghost" data-role="arch" onclick="spRole('arch',this)">开源架构师</button>
    <button class="btn btn-ghost" data-role="client" onclick="spRole('client',this)">挑剔客户</button>
    <button class="btn btn-ghost" id="spLlmBtn" onclick="spAskLocal()">调用本地模型深化</button>
  </div>
  <div id="spOut" style="border-radius:14px;background:var(--panel);padding:16px;border:1px solid var(--hair);margin-bottom:12px">
    <div id="spBadge" class="badge" style="margin-bottom:8px">挑刺极客视角</div>
    <div id="spHook" style="font-size:17px;font-weight:700;margin-bottom:8px;line-height:1.5"></div>
    <div id="spBody" style="font-size:14px;line-height:1.7;white-space:pre-wrap;margin-bottom:10px"></div>
    <div id="spQ" class="muted" style="font-size:13.5px;border-top:1px dashed var(--hair);padding-top:8px"></div>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:8px">
    <button class="btn" id="spVidBtn" onclick="isRecVideo()">录 4 秒切磋对弈片</button>
    <button class="btn btn-ghost" onclick="spExportPng()">直出观点卡 PNG</button>
    <button class="btn btn-ghost" onclick="spToPrompter()">送去口播</button>
    <button class="btn btn-ghost" onclick="spToDeal()">转成交卡</button>
    <button class="btn btn-ghost" onclick="spCopy()">复制讨论稿</button>
  </div>
  <div id="spVidBox" style="margin-bottom:8px"></div>
  <canvas id="spCanvas" width="900" height="580" style="display:none"></canvas>
  <div id="spSt" class="muted" style="font-size:13px">离线秒出结构化切磋结论；若本机 ROCm (:8081/:8080) 已启动，可点「调用本地模型深化」</div>
</div>""",
        r"""let spMode="geek",spLast={hook:"",body:"",q:"",badge:"挑刺极客视角"};
const SP_DEF="把开源黑科技、粤语影视审美和 ASMR 声效融进一个极简桌面按钮里，让用户先因为好玩爱上，再自然过渡到接单变现。";
function spStoneClack(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    const ctx=new AC(), now=ctx.currentTime;
    const o1=ctx.createOscillator(), g1=ctx.createGain();
    o1.type="triangle"; o1.frequency.setValueAtTime(2400, now); o1.frequency.exponentialRampToValueAtTime(420, now+0.025);
    g1.gain.setValueAtTime(0.13, now); g1.gain.exponentialRampToValueAtTime(0.0008, now+0.032);
    o1.connect(g1); g1.connect(ctx.destination); o1.start(now); o1.stop(now+0.036);
    const o2=ctx.createOscillator(), g2=ctx.createGain();
    o2.type="sine"; o2.frequency.setValueAtTime(165, now+0.004); o2.frequency.exponentialRampToValueAtTime(68, now+0.09);
    g2.gain.setValueAtTime(0.14, now+0.004); g2.gain.exponentialRampToValueAtTime(0.0008, now+0.11);
    o2.connect(g2); g2.connect(ctx.destination); o2.start(now+0.004); o2.stop(now+0.12);
  }catch{}
}
function spRole(r,btn){ spStoneClack();
  spMode=r;
  document.querySelectorAll("#spRoles button[data-role]").forEach(b=>b.className=b===btn?"btn":"btn btn-ghost");
  spBuildLocal();
}
function spBuildLocal(){
  const raw=(document.getElementById("spInput").value||"").trim()||SP_DEF;
  const short=raw.slice(0,26)+(raw.length>26?"…":"");
  const cfg={
    geek:{
      badge:"挑刺极客视角",
      hook:`反常识钩子：别再拼功能数量了——「${short}」真正让人上头的是 3 秒内肉眼可见的质变。`,
      body:`1. 先拿掉所有空泛术语，只展示一个硬核对比：传统做法要折腾半小时，这里点开直接看图听声。\n2. 挑刺追问：如果断网、没显卡、或者第一次打开的小白，前 10 秒能立刻获得什么爽感？\n3. 升级建议：把你最拿手的极客参数藏在底层，前台只露 1 个最顺手的开关。`,
      q:`群聊讨论题：你平时用工具，最受不了「功能太少」还是「按钮太多看着头大」？`
    },
    arch:{
      badge:"开源架构师视角",
      hook:`开源飞轮：用「${short}」做免费高爽感入口，用可复用的本地工作流沉淀信任。`,
      body:`1. 零门槛引流层：完全本地离线可玩、可导出高清成品图，天然带传播欲。\n2. 技能沉淀层：用户用你的工具做出好看的作品，自然会回头讨论怎么调参数、怎么学方法。\n3. 商业承接层：当别人懒得自己折腾时，直接找你做定制或买成套方案。`,
      q:`同行切磋题：开源/免费小工具要做到什么程度，才会让你忍不住主动推荐给朋友？`
    },
    client:{
      badge:"挑剔客户视角",
      hook:`客户大实话：我不在乎底层多牛，我只看「${short}」能不能帮我省时间、有面子。`,
      body:`1. 第一眼信任感：配色克制、排版像杂志一样高级，发给我的客户显得我很专业。\n2. 零学习成本：别让我看说明书，按钮说明超过 5 个字我就不想点。\n3. 即刻拿走用：不要打包给我一堆看不懂的文件，直接给我能发微信的成品图或音频。`,
      q:`实战追问：如果明天就要拿这个发朋友圈，你最想先展示哪一张成品图？`
    }
  }[spMode];
  spLast=cfg;
  document.getElementById("spBadge").textContent=cfg.badge;
  document.getElementById("spHook").textContent=cfg.hook;
  document.getElementById("spBody").textContent=cfg.body;
  document.getElementById("spQ").textContent=cfg.q;
}
async function spAskLocal(){
  const raw=(document.getElementById("spInput").value||"").trim()||SP_DEF;
  const btn=document.getElementById("spLlmBtn"),st=document.getElementById("spSt");
  btn.disabled=true;btn.textContent="正在连接本机 ROCm…";
  const prompt=`你是「${spLast.badge}」。请针对以下观点给出极精炼的中文切磋反馈，严格分三段输出：\n钩子：一句 25 字以内的反常识金句\n论据：3 条硬核要点（每条不超过 28 字）\n讨论题：一句能引发微信群/评论区热议的问题\n\n观点：${raw}`;
  const urls=["http://127.0.0.1:8081/v1/chat/completions","http://127.0.0.1:8080/v1/chat/completions"];
  let ok=false;
  for(const u of urls){
    try{
      const r=await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({model:"Qwen4-35B-A3B",messages:[{role:"user",content:prompt}],temperature:0.7,max_tokens:360})});
      if(!r.ok)continue;
      const d=await r.json();
      const txt=(d?.choices?.[0]?.message?.content||"").trim();
      if(txt){
        const lines=txt.split(/\n+/).filter(Boolean);
        spLast={badge:spLast.badge+" · 本地 Qwen4",hook:lines[0]||spLast.hook,body:lines.slice(1,-1).join("\n")||txt,q:lines[lines.length-1]||spLast.q};
        document.getElementById("spBadge").textContent=spLast.badge;
        document.getElementById("spHook").textContent=spLast.hook;
        document.getElementById("spBody").textContent=spLast.body;
        document.getElementById("spQ").textContent=spLast.q;
        st.textContent="✓ 已由本机 Linux ROCm 模型完成深化";
        ok=true;break;
      }
    }catch{}
  }
  if(!ok){st.textContent="本机 :8081/:8080 暂未启动，已保持离线切磋结论（启动 ROCm 脚本后点此即可深化）";}
  btn.disabled=false;btn.textContent="调用本地模型深化";
}
function spExportPng(){
  const cv=document.getElementById("spCanvas"),ctx=cv.getContext("2d");
  ctx.fillStyle="#f6f3ed";ctx.fillRect(0,0,900,580);
  ctx.strokeStyle="#3f6659";ctx.lineWidth=3;ctx.strokeRect(28,28,844,524);
  ctx.fillStyle="#3f6659";ctx.fillRect(58,60,180,34);
  ctx.fillStyle="#f6f3ed";ctx.font="600 16px sans-serif";ctx.fillText(spLast.badge.slice(0,10),72,83);
  ctx.fillStyle="#a9874c";ctx.font="600 15px sans-serif";ctx.fillText("璇玑 · 精进观点卡",700,83);
  const wrap=(t,x,y,mw,lh)=>{let line="",cy=y;for(const ch of t){if(ch==="\n"){ctx.fillText(line,x,cy);line="";cy+=lh;continue;}if(ctx.measureText(line+ch).width>mw){ctx.fillText(line,x,cy);line=ch;cy+=lh;}else line+=ch;}if(line)ctx.fillText(line,x,cy);return cy+lh;};
  ctx.fillStyle="#24211c";ctx.font="700 26px sans-serif";
  let y=wrap(spLast.hook,58,142,784,38);
  ctx.fillStyle="#454038";ctx.font="400 20px sans-serif";
  y=wrap(spLast.body,58,y+14,784,32);
  ctx.strokeStyle="rgba(169,135,76,0.45)";ctx.beginPath();ctx.moveTo(58,455);ctx.lineTo(842,455);ctx.stroke();
  ctx.fillStyle="#3f6659";ctx.font="600 19px sans-serif";
  wrap(spLast.q,58,492,784,28);
  const a=document.createElement("a");a.download=`xuanji-spar-${Date.now()}.png`;a.href=cv.toDataURL("image/png");a.click();
  document.getElementById("spSt").textContent="✓ 已直出观点交流卡 PNG，可直接发群讨论";
}
async function isRecVideo(){
  const btn=document.getElementById("spVidBtn"), box=document.getElementById("spVidBox");
  if(!btn||!box||btn.disabled) return;
  if(typeof MediaRecorder==="undefined"){box.innerHTML='<div class="muted">当前浏览器不支持本地录屏</div>';return;}
  btn.disabled=true; btn.textContent="正在录制 4s 切磋对弈片...";
  try{
    const c=document.createElement("canvas"); c.width=1280; c.height=720;
    const ctx=c.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); const dest=ac.createMediaStreamDestination();
    const now=ac.currentTime;
    [0.25,1.05,1.85].forEach(dt=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="triangle"; o.frequency.setValueAtTime(2200,now+dt); o.frequency.exponentialRampToValueAtTime(380,now+dt+0.03);
      g.gain.setValueAtTime(0.14,now+dt); g.gain.exponentialRampToValueAtTime(0.0008,now+dt+0.04);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now+dt); o.stop(now+dt+0.045);
    });
    [523.25,659.25,783.99].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.setValueAtTime(f,now+2.4+i*0.1);
      g.gain.setValueAtTime(0.0001,now+2.4+i*0.1); g.gain.linearRampToValueAtTime(0.09,now+2.43+i*0.1); g.gain.exponentialRampToValueAtTime(0.0001,now+3.6);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(now+2.4+i*0.1); o.stop(now+3.65);
    });
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const t0=performance.now(), dur=4000;
    const badge=spLast.badge||"切磋视角";
    const hook=(spLast.hook||"以子落盘，过招见真章").slice(0,36);
    const bodyLines=String(spLast.body||"").split("\n").map(s=>s.trim()).filter(Boolean).slice(0,3);
    const q=(spLast.q||"如果明天就上线，你会先砍掉哪一步？").slice(0,44);
    await new Promise(resolve=>{
      function frame(ts){
        const el=ts-t0, p=Math.min(1,el/dur);
        ctx.fillStyle="#f6f1e7"; ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="rgba(63,102,89,0.12)"; ctx.lineWidth=1;
        for(let gx=920;gx<=1200;gx+=40){ctx.beginPath();ctx.moveTo(gx,80);ctx.lineTo(gx,360);ctx.stroke();}
        for(let gy=80;gy<=360;gy+=40){ctx.beginPath();ctx.moveTo(920,gy);ctx.lineTo(1200,gy);ctx.stroke();}
        if(el>250){ctx.fillStyle="#1f2421";ctx.beginPath();ctx.arc(1000,160,15,0,Math.PI*2);ctx.fill();}
        if(el>1050){ctx.fillStyle="#ffffff";ctx.strokeStyle="#c9a96a";ctx.lineWidth=2;ctx.beginPath();ctx.arc(1080,200,15,0,Math.PI*2);ctx.fill();ctx.stroke();}
        if(el>1850){ctx.fillStyle="#3f6659";ctx.beginPath();ctx.arc(1040,280,15,0,Math.PI*2);ctx.fill();}
        ctx.strokeStyle="rgba(63,102,89,0.32)"; ctx.lineWidth=2; ctx.strokeRect(36,36,1208,648);
        ctx.fillStyle="#3f6659"; ctx.font="600 18px sans-serif";
        ctx.fillText("璇玑 · 观点切磋对弈片  ·  "+badge,84,104);
        ctx.fillStyle="#24211c"; ctx.font="700 34px 'Noto Sans SC',serif";
        ctx.fillText(hook,84,168);
        bodyLines.forEach((ln,i)=>{
          const lp=Math.max(0,Math.min(1,(el-320-i*420)/380));
          if(lp<=0) return;
          ctx.save(); ctx.globalAlpha=lp;
          ctx.fillStyle="#fbf8f2"; ctx.fillRect(84,212+i*88,800,68);
          ctx.fillStyle="#c9a96a"; ctx.fillRect(84,212+i*88,5,68);
          ctx.fillStyle="#3d3830"; ctx.font="500 20px 'Noto Sans SC',sans-serif";
          ctx.fillText(ln.slice(0,38),108,254+i*88);
          ctx.restore();
        });
        if(el>1750){
          const qp=Math.min(1,(el-1750)/420);
          ctx.save(); ctx.globalAlpha=qp;
          ctx.fillStyle="#2c4f44"; ctx.font="600 22px 'Noto Sans SC',sans-serif";
          ctx.fillText("追问："+q,84,544);
          ctx.restore();
        }
        if(el>2350){
          const sp=Math.min(1,(el-2350)/220), sc=1.9-0.9*(1-Math.pow(1-sp,3));
          ctx.save(); ctx.translate(1088,536); ctx.rotate(-0.14); ctx.scale(sc,sc); ctx.globalAlpha=Math.min(1,sp*1.5);
          ctx.strokeStyle="#b83b2a"; ctx.lineWidth=4.5;
          ctx.beginPath(); ctx.arc(0,0,58,0,Math.PI*2); ctx.stroke();
          ctx.fillStyle="#b83b2a"; ctx.font="700 32px serif"; ctx.textAlign="center";
          ctx.fillText("精进",0,10);
          ctx.font="600 13px sans-serif"; ctx.fillText("XUANJI SEAL",0,32);
          ctx.restore();
        }
        ctx.fillStyle="#8a928a"; ctx.font="400 15px sans-serif";
        ctx.fillText("落子有声 · 纯本地直出对弈观点短视频",84,648);
        if(p<1) requestAnimationFrame(frame); else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop(); await done; ac.close();
    const blob=new Blob(chunks,{type:mime}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:560px;border-radius:12px;border:1px solid var(--hair);display:block;margin-bottom:8px"></video><a class="btn" href="${url}" download="xuanji-spar-clip.webm">下载 4 秒切磋对弈片 (.webm)</a>`;
    document.getElementById("spSt").textContent="✓ 已直出 4 秒有声「切磋对弈片」WebM，可直接发群讨论";
  }catch(e){
    box.innerHTML='<div class="muted">录制失败：'+(e?.message||e)+'</div>';
  }finally{
    btn.disabled=false; btn.textContent="录 4 秒切磋对弈片";
  }
}
function spToPrompter(){
  const script=`${spLast.hook}\n\n${spLast.body}\n\n${spLast.q}`;
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"voice_prompter",text:script}));}catch{}
  __museOpenTool("voice_prompter");
}
function spToDeal(){
  __museToDealCard({sourceTitle:"观点切磋台",badge:spLast.badge,seal:"精进",title:spLast.hook.slice(0,22),subtitle:spLast.q.slice(0,30),points:spLast.body,price:""});
}
function spCopy(){
  __museCopy(`${spLast.hook}\n\n${spLast.body}\n\n${spLast.q}`);
  document.getElementById("spSt").textContent="✓ 已复制观点讨论稿";
}
try{
  const bus=JSON.parse(localStorage.getItem("muse_flow_bus_v1")||"null");
  if(bus&&bus.to==="idea_spar"&&bus.text){
    document.getElementById("spInput").value=bus.text;
    localStorage.removeItem("muse_flow_bus_v1");
    document.getElementById("spSt").textContent="✓ 已承接「趣玩灵感签」送来的选题";
  }else{
    document.getElementById("spInput").value=SP_DEF;
  }
}catch{document.getElementById("spInput").value=SP_DEF;}
spBuildLocal();
""",
    ),
    "canto_cinema": (
        """<style>
.cc-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}
@media(max-width:640px){.cc-grid{grid-template-columns:1fr}}
.cc-pills{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}
.cc-pill{border:1px solid var(--hair);background:var(--panel);color:var(--ink);border-radius:999px;padding:6px 12px;font-size:12px;cursor:pointer;transition:.16s}
.cc-pill.on{background:#3f6659;color:#faf5ea;border-color:#3f6659}
.cc-stage{width:100%;border-radius:12px;overflow:hidden;border:1px solid var(--hair);background:#121513;margin:10px 0;box-shadow:0 8px 24px rgba(0,0,0,.16)}
.cc-stage canvas{width:100%;height:auto;display:block}
.cc-input{width:100%;padding:9px 11px;border-radius:9px;border:1px solid var(--hair);background:var(--bg);color:var(--ink);font-size:13px;box-sizing:border-box}
.cc-meta{font-size:12px;color:var(--muted);margin-top:4px;line-height:1.5}
</style>
<div class="card">
  <div class="row" style="justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
    <span class="muted" style="font-size:12px">胶片调色：</span>
    <div class="cc-pills" id="ccGrades" style="margin:0">
      <button type="button" class="cc-pill on" data-g="wkw">王家卫暗绿</button>
      <button type="button" class="cc-pill" data-g="amber">霓虹暖琥珀</button>
      <button type="button" class="cc-pill" data-g="ivory">暖象牙胶片</button>
      <button type="button" class="cc-pill" data-g="harbor">深夜港岛蓝</button>
    </div>
  </div>
  <div class="cc-stage"><canvas id="ccCvs" width="960" height="402"></canvas></div>
  <div class="cc-grid">
    <div>
      <label class="muted" style="font-size:12px">粤语台词</label>
      <input id="ccYue" class="cc-input" type="text" oninput="ccRender()">
    </div>
    <div>
      <label class="muted" style="font-size:12px">普通话字幕 / 英文副标</label>
      <input id="ccSub" class="cc-input" type="text" oninput="ccRender()">
    </div>
    <div>
      <label class="muted" style="font-size:12px">出处 / 片名</label>
      <input id="ccFilm" class="cc-input" type="text" oninput="ccRender()">
    </div>
    <div>
      <label class="muted" style="font-size:12px">粤拼注音（可选）</label>
      <input id="ccJyut" class="cc-input" type="text" oninput="ccRender()">
    </div>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-top:10px">
    <button type="button" class="btn" onclick="ccNext()">换一句经典</button>
    <button type="button" class="btn btn-ghost" onclick="ccSpeak()">听粤语试读</button>
    <button type="button" class="btn" id="ccRecBtn" style="background:#3f6659;border-color:#3f6659;color:#faf5ea" onclick="ccRecVideo()">录 5 秒港片短片</button>
    <button type="button" class="btn" style="background:#a9874c;border-color:#a9874c;color:#fff" onclick="ccExport()">导出剧照 PNG</button>
    <button type="button" class="btn btn-ghost" onclick="ccToPrompter()">送去口播提词</button>
    <button type="button" class="btn btn-ghost" onclick="ccToDeal()">转成交海报</button>
  </div>
  <div id="ccVidBox" style="margin-top:10px;display:none"></div>
  <div id="ccSt" class="cc-meta">点「换一句经典」听胶片快门声，调色后直接录 5 秒带声港片短片或存 2.39:1 剧照。</div>
</div>""",
        """const CC_LINES=[
  {yue:"做人如果冇梦想，同条咸鱼有咩分别呀？",sub:"做人如果没有梦想，跟咸鱼有什么区别？",film:"少林足球 · 2001",jyut:"zou6 jan4 jyu4 gwo2 mou5 mung6 soeng2, tung4 tiu4 haam4 jyu2 jau5 me1 fan1 bit6 aa3?"},
  {yue:"其实了解一个人并唔代表啲咩，人是会变嘅。",sub:"其实了解一个人并不代表什么，人是会变的。",film:"重庆森林 · 1994",jyut:"kei4 sat6 liu5 gaai2 jat1 go3 jan4 bing6 m4 doi6 biu2 di1 me1"},
  {yue:"对唔住，我系差人。",sub:"对不起，我是警察。",film:"无间道 · 2002",jyut:"deoi3 m4 zyu6, ngo5 hai6 caai1 jan4"},
  {yue:"只要用心，人人都可以系食神。",sub:"只要用心，人人都可以是食神。",film:"食神 · 1996",jyut:"zi2 jiu3 jung6 sam1, jan4 jan4 dou1 ho2 ji5 hai6 sik6 san4"},
  {yue:"如果我有多一张船飞，你会唔会同我一齐走？",sub:"如果我多一张船票，你会不会跟我一起走？",film:"花样年华 · 2000",jyut:"jyu4 gwo2 ngo5 jau5 do1 jat1 zoeng1 syun4 fei1, nei5 wui5 m4 wui5 tung4 ngo5 jat1 cai4 zau2?"},
  {yue:"能力越大，责任越大；但系技术越强，白嫖越爽。",sub:"极客定制版 · 本地算力自由",film:"璇玑夜场 · 2026",jyut:"gei6 seot6 jyut6 koeng4, bun2 dei6 syun3 lik6 zi6 jau4"}
];
const CC_GRADES={
  wkw:{bg1:"#0d1e19",bg2:"#1c382e",glow:"rgba(182,148,76,.26)",accent:"#e6c97a",text:"#f6eed8",sub:"#c6d5cb",bar:"#070b09",tag:"35MM · KODAK 500T"},
  amber:{bg1:"#1d130b",bg2:"#3b2413",glow:"rgba(232,162,72,.30)",accent:"#f4c977",text:"#fff4de",sub:"#dfc29a",bar:"#0b0704",tag:"HK NEON · AMBER 800"},
  ivory:{bg1:"#29241e",bg2:"#463e34",glow:"rgba(235,221,196,.22)",accent:"#e5cfa3",text:"#faf4e6",sub:"#d6cbb8",bar:"#14110e",tag:"ATELIER · WARM IVORY"},
  harbor:{bg1:"#0c1522",bg2:"#1a2c44",glow:"rgba(116,170,214,.26)",accent:"#c9ddf2",text:"#f3f7fc",sub:"#a9bfd6",bar:"#060a10",tag:"VICTORIA · MIDNIGHT"}
};
let ccIdx=0,ccGrade="wkw",ccAc=null;
function ccClickSfx(){
  try{
    ccAc=ccAc||new(window.AudioContext||window.webkitAudioContext)();
    const t=ccAc.currentTime;
    const o=ccAc.createOscillator(),g=ccAc.createGain();
    o.type="triangle";o.frequency.setValueAtTime(190,t);o.frequency.exponentialRampToValueAtTime(58,t+0.055);
    g.gain.setValueAtTime(0.14,t);g.gain.exponentialRampToValueAtTime(0.001,t+0.065);
    o.connect(g);g.connect(ccAc.destination);o.start(t);o.stop(t+0.07);
  }catch{}
}
function ccLoad(i){
  const item=CC_LINES[i%CC_LINES.length];
  document.getElementById("ccYue").value=item.yue;
  document.getElementById("ccSub").value=item.sub;
  document.getElementById("ccFilm").value=item.film;
  document.getElementById("ccJyut").value=item.jyut;
  ccRender();
}
function ccRender(animT){
  const c=document.getElementById("ccCvs"),x=c.getContext("2d");
  const W=c.width,H=c.height,g=CC_GRADES[ccGrade]||CC_GRADES.wkw;
  const p=(typeof animT==="number")?Math.max(0,Math.min(1,animT)):1;
  const grd=x.createLinearGradient(0,0,W,H);
  grd.addColorStop(0,g.bg1);grd.addColorStop(0.55,g.bg2);grd.addColorStop(1,g.bg1);
  x.fillStyle=grd;x.fillRect(0,0,W,H);
  const gx=W*(0.66+0.12*Math.sin(p*Math.PI)), gy=H*(0.32+0.06*Math.cos(p*Math.PI*2));
  const rg=x.createRadialGradient(gx,gy,18,gx,gy,360);
  rg.addColorStop(0,g.glow);rg.addColorStop(1,"rgba(0,0,0,0)");
  x.fillStyle=rg;x.fillRect(0,0,W,H);
  // Subtle anamorphic streak & live film grain
  x.fillStyle=g.glow;x.fillRect(0,H*(0.43+0.015*Math.sin(p*6.28)),W,2);
  x.fillStyle="rgba(255,255,255,0.038)";
  const seed=Math.floor(p*120);
  for(let i=0;i<160;i++){
    const rx=((i*73+seed*29)%W),ry=((i*137+seed*19)%H);
    x.fillRect(rx,ry,2,2);
  }
  // Cinema letterbox bars
  x.fillStyle=g.bar;x.fillRect(0,0,W,46);x.fillRect(0,H-46,W,46);
  // Top film metadata
  x.fillStyle=g.accent;x.font="600 13px 'Noto Sans SC',sans-serif";x.textAlign="left";
  x.fillText(g.tag,32,29);
  const film=(document.getElementById("ccFilm").value||"港片夜场").trim();
  x.textAlign="right";x.fillStyle="rgba(255,255,255,.72)";
  x.fillText("璇玑粤影 · "+film,W-32,29);
  // Main Cantonese subtitle with staggered fade-in when recording
  const yue=(document.getElementById("ccYue").value||"").trim();
  const sub=(document.getElementById("ccSub").value||"").trim();
  const jyut=(document.getElementById("ccJyut").value||"").trim();
  x.textAlign="center";
  const aJyut=Math.min(1,Math.max(0,(p-0.08)/0.22));
  const aYue=Math.min(1,Math.max(0,(p-0.18)/0.28));
  const aSub=Math.min(1,Math.max(0,(p-0.38)/0.28));
  if(jyut){
    x.save();x.globalAlpha=aJyut;
    x.fillStyle="rgba(255,255,255,.48)";x.font="400 14px monospace";
    x.fillText(jyut.slice(0,72),W/2,H-148+(1-aJyut)*6);
    x.restore();
  }
  x.save();x.globalAlpha=aYue;
  x.shadowColor="rgba(0,0,0,.65)";x.shadowBlur=12;
  x.fillStyle=g.text;x.font="700 32px 'Noto Serif SC','Songti SC',serif";
  x.fillText(yue.slice(0,30),W/2,H-102+(1-aYue)*8);
  x.restore();
  x.save();x.globalAlpha=aSub;
  x.fillStyle=g.sub;x.font="500 17px 'Noto Sans SC',sans-serif";
  x.fillText(sub.slice(0,44),W/2,H-66+(1-aSub)*6);
  x.restore();
  // Bottom timecode
  x.fillStyle="rgba(255,255,255,.48)";x.font="500 12px monospace";x.textAlign="left";
  x.fillText("2.39:1 ANAMORPHIC · 24FPS",32,H-18);
  const fNum=String(Math.floor(p*120)%24).padStart(2,"0");
  const sNum=String(18+Math.floor(p*5)).padStart(2,"0");
  x.textAlign="right";x.fillText(`REC 00:42:${sNum}:${fNum}`,W-32,H-18);
}
let ccRecording=false;
async function ccRecVideo(){
  if(ccRecording) return;
  const c=document.getElementById("ccCvs"), btn=document.getElementById("ccRecBtn"), st=document.getElementById("ccSt"), box=document.getElementById("ccVidBox");
  if(!c||typeof MediaRecorder==="undefined"||!c.captureStream){ st.textContent="当前浏览器不支持直出视频，请点「导出剧照 PNG」。"; return; }
  ccRecording=true; btn.disabled=true; btn.textContent="正在录制 5 秒…"; box.style.display="none"; box.innerHTML="";
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); if(ac.state==="suspended") await ac.resume();
    const dest=ac.createMediaStreamDestination();
    const master=ac.createGain(); master.gain.setValueAtTime(0.001,ac.currentTime);
    master.gain.linearRampToValueAtTime(0.18,ac.currentTime+0.5);
    master.gain.setValueAtTime(0.18,ac.currentTime+4.2);
    master.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+5.0);
    master.connect(dest); master.connect(ac.destination);
    // Warm Hong Kong midnight electric-piano chord + rain wash
    [196,246.94,293.66,369.99,440].forEach((freq,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=i%2?"triangle":"sine"; o.frequency.value=freq;
      g.gain.setValueAtTime(0.001,ac.currentTime+i*0.18);
      g.gain.linearRampToValueAtTime(0.22/(i+1),ac.currentTime+i*0.18+0.12);
      g.gain.exponentialRampToValueAtTime(0.02,ac.currentTime+4.9);
      o.connect(g); g.connect(master); o.start(ac.currentTime+i*0.18); o.stop(ac.currentTime+5.1);
    });
    const rLen=Math.floor(ac.sampleRate*5.1), rBuf=ac.createBuffer(1,rLen,ac.sampleRate), rd=rBuf.getChannelData(0);
    for(let i=0;i<rLen;i++) rd[i]=(Math.random()*2-1)*0.12;
    const rs=ac.createBufferSource(); rs.buffer=rBuf;
    const lp=ac.createBiquadFilter(); lp.type="lowpass"; lp.frequency.value=920;
    const rg=ac.createGain(); rg.gain.value=0.14;
    rs.connect(lp); lp.connect(rg); rg.connect(master); rs.start(ac.currentTime);
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    rec.onstop=()=>{
      const blob=new Blob(chunks,{type:mime}), url=URL.createObjectURL(blob);
      box.style.display="block";
      box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:10px;border:1px solid var(--hair);background:#000"></video><div class="row" style="margin-top:6px;justify-content:flex-start"><a class="btn" href="${url}" download="xuanji-canto-cinema.webm">下载 5 秒港片短片 (.webm)</a></div>`;
      st.textContent="✓ 5 秒带声港片短片已直出，可直接回看或下载。";
      btn.disabled=false; btn.textContent="录 5 秒港片短片"; ccRecording=false; ccRender();
      try{ac.close();}catch{}
    };
    rec.start();
    const t0=performance.now(), dur=5000;
    const step=(now)=>{
      const p=Math.min(1,(now-t0)/dur);
      ccRender(p);
      if(p<1) requestAnimationFrame(step); else rec.stop();
    };
    requestAnimationFrame(step);
  }catch(_e){
    st.textContent="录制启动失败，可改用「导出剧照 PNG」。";
    btn.disabled=false; btn.textContent="录 5 秒港片短片"; ccRecording=false; ccRender();
  }
}
let ccShutterAC=null;
function ccReelShutter(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    if(!ccShutterAC) ccShutterAC=new AC(); if(ccShutterAC.state==="suspended") ccShutterAC.resume();
    const now=ccShutterAC.currentTime;
    [0,0.048].forEach((dt,idx)=>{
      const len=Math.floor(ccShutterAC.sampleRate*0.024);
      const buf=ccShutterAC.createBuffer(1,len,ccShutterAC.sampleRate), d=buf.getChannelData(0);
      for(let i=0;i<len;i++) d[i]=(Math.random()*2-1)*Math.exp(-i/(len*0.28));
      const ns=ccShutterAC.createBufferSource(); ns.buffer=buf;
      const bp=ccShutterAC.createBiquadFilter(); bp.type="bandpass"; bp.frequency.value=idx===0?2200:1550; bp.Q.value=2.0;
      const g=ccShutterAC.createGain(); g.gain.setValueAtTime(idx===0?0.24:0.17,now+dt);
      ns.connect(bp); bp.connect(g); g.connect(ccShutterAC.destination); ns.start(now+dt);
    });
  }catch(_e){}
}
function ccNext(){
  ccReelShutter();
  ccIdx=(ccIdx+1)%CC_LINES.length;
  ccLoad(ccIdx);
  document.getElementById("ccSt").textContent="✓ 已切换经典粤语台词";
}
function ccSpeak(){
  const yue=(document.getElementById("ccYue").value||"").trim();
  if(!yue)return;
  ccClickSfx();
  try{
    if(window.speechSynthesis){
      window.speechSynthesis.cancel();
      const u=new SpeechSynthesisUtterance(yue);
      u.lang="zh-HK";u.rate=0.95;
      window.speechSynthesis.speak(u);
      document.getElementById("ccSt").textContent="♪ 正在以粤语朗读台词（若系统未装粤语语音包将按默认语音朗读）";
      return;
    }
  }catch{}
  document.getElementById("ccSt").textContent="当前环境无系统语音引擎，已触发快门节拍提示音。";
}
function ccExport(){
  ccRender();ccReelShutter();
  const a=document.createElement("a");
  a.download="xuanji-canto-cinema.png";
  a.href=document.getElementById("ccCvs").toDataURL("image/png");
  a.click();
  document.getElementById("ccSt").textContent="✓ 已导出 2.39:1 港片宽银幕剧照 PNG";
}
function ccToPrompter(){
  const yue=document.getElementById("ccYue").value.trim();
  const sub=document.getElementById("ccSub").value.trim();
  const film=document.getElementById("ccFilm").value.trim();
  const txt=`【${film}】\\n${yue}\\n（${sub}）\\n\\n今天借这句老港片台词，聊一个很真实的感受：`;
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"voice_prompter",text:txt}));}catch{}
  __museOpenTool("voice_prompter");
}
function ccToDeal(){
  const yue=document.getElementById("ccYue").value.trim();
  const film=document.getElementById("ccFilm").value.trim();
  __museToDealCard({sourceTitle:"粤影台词馆",badge:"港片剧照",seal:"粤影",title:yue.slice(0,22),subtitle:film,points:document.getElementById("ccSub").value.trim(),price:""});
}
document.querySelectorAll("#ccGrades .cc-pill").forEach(b=>b.addEventListener("click",()=>{
  document.querySelectorAll("#ccGrades .cc-pill").forEach(x=>x.classList.remove("on"));
  b.classList.add("on");ccGrade=b.dataset.g;ccClickSfx();ccRender();
}));
ccLoad(0);
""",
    ),
    "oss_radar": (
        """<style>
.os-hero{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:12px}
@media(max-width:600px){.os-hero{grid-template-columns:1fr}}
.os-kpi{padding:12px 14px;border-radius:12px;border:1px solid var(--hair);background:var(--panel)}
.os-kpi b{display:block;font-size:22px;color:#3f6659;margin-top:2px}
.os-kpi span{font-size:12px;color:var(--muted)}
.os-list{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}
@media(max-width:640px){.os-list{grid-template-columns:1fr}}
.os-item{text-align:left;padding:11px 13px;border-radius:11px;border:1px solid var(--hair);background:var(--bg);cursor:pointer;transition:.16s;display:flex;flex-direction:column;gap:4px}
.os-item.on{border-color:#3f6659;background:rgba(63,102,89,.08);box-shadow:0 3px 12px rgba(63,102,89,.10)}
.os-top{display:flex;justify-content:space-between;align-items:center;gap:6px}
.os-paid{font-weight:700;font-size:14px;color:var(--ink)}
.os-item.on .os-paid{text-decoration:line-through;opacity:.65}
.os-price{font-size:12px;font-weight:700;color:#a9874c}
.os-free{font-size:12px;color:#3f6659;font-weight:600}
.os-add{display:grid;grid-template-columns:1.2fr .7fr 1.3fr auto;gap:6px;margin-top:10px}
@media(max-width:640px){.os-add{grid-template-columns:1fr}}
.os-in{padding:8px 10px;border-radius:8px;border:1px solid var(--hair);background:var(--bg);color:var(--ink);font-size:13px}
</style>
<div class="card">
  <div class="os-hero">
    <div class="os-kpi"><span>每月立省</span><b id="osMon">¥0</b></div>
    <div class="os-kpi"><span>每年白嫖省下</span><b id="osYr" style="color:#a9874c">¥0</b></div>
    <div class="os-kpi"><span>已平替神器</span><b id="osCnt">0 项</b></div>
  </div>
  <div id="osMile" class="muted" style="font-size:12px;margin-bottom:8px">点选下方付费订阅，换成本地开源平替，听声粉碎月费账单。</div>
  <div class="os-list" id="osList"></div>
  <div class="os-add">
    <input id="osNewPaid" class="os-in" placeholder="自填付费软件（如 Figma）">
    <input id="osNewFee" class="os-in" type="number" min="1" placeholder="月费 ¥">
    <input id="osNewFree" class="os-in" placeholder="开源平替（如 Penpot）">
    <button type="button" class="btn btn-ghost" onclick="osAdd()">加入平替</button>
  </div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-top:12px">
    <button type="button" class="btn" style="background:#3f6659;border-color:#3f6659;color:#faf5ea" id="osVidBtn" onclick="osRecVideo()">录 4 秒省钱战报片</button>
    <button type="button" class="btn btn-ghost" onclick="osExport()">导出省钱战报 PNG</button>
    <button type="button" class="btn btn-ghost" onclick="osToSpar()">去切磋台发帖</button>
    <button type="button" class="btn btn-ghost" onclick="osToPrompter()">送去口播提词</button>
    <button type="button" class="btn btn-ghost" onclick="osCopy()">复制平替清单</button>
  </div>
  <canvas id="osCvs" width="900" height="1060" style="display:none"></canvas>
  <div id="osSt" class="muted" style="font-size:12px;margin-top:8px">所有平替均优先本地运行，数据与算力完全握在自己手里。</div>
  <div id="osVidBox" style="margin-top:10px"></div>
</div>""",
        """const OS_ITEMS=[
  {paid:"ChatGPT Plus / Claude Pro",fee:145,free:"llama.cpp ROCm + Qwen4 本地直跑",on:true},
  {paid:"Adobe Premiere + AE",fee:248,free:"FFmpeg + DaVinci / Remotion 自动化",on:true},
  {paid:"Notion Plus + AI",fee:128,free:"Obsidian + 本地 Markdown 知识库",on:true},
  {paid:"Midjourney Pro",fee:215,free:"ComfyUI + FLUX 本地生图",on:false},
  {paid:"Microsoft 365 / Office",fee:49,free:"LibreOffice + 璇玑本地文档工坊",on:false},
  {paid:"网盘超级会员",fee:25,free:"Syncthing + 本地 NVMe 多端同步",on:true},
  {paid:"剪映 / 提词器 VIP",fee:38,free:"璇玑口播提词台（离线录制回听）",on:true},
  {paid:"白噪音 / 冥想订阅 App",fee:30,free:"璇玑 ASMR 声景台（实时合成）",on:true}
];
let osAc=null;
function osChime(up){
  try{
    osAc=osAc||new(window.AudioContext||window.webkitAudioContext)();
    const t=osAc.currentTime;
    const freqs=up?[523.25,659.25,783.99]:[392,329.63];
    freqs.forEach((f,idx)=>{
      const o=osAc.createOscillator(),g=osAc.createGain();
      o.type="sine";o.frequency.setValueAtTime(f,t+idx*0.05);
      g.gain.setValueAtTime(0.08,t+idx*0.05);
      g.gain.exponentialRampToValueAtTime(0.001,t+idx*0.05+0.18);
      o.connect(g);g.connect(osAc.destination);o.start(t+idx*0.05);o.stop(t+idx*0.05+0.2);
    });
  }catch{}
}
function osStats(){
  const sel=OS_ITEMS.filter(x=>x.on);
  const mon=sel.reduce((s,x)=>s+Number(x.fee||0),0);
  const yr=mon*12;
  return {sel,mon,yr};
}
function osRender(){
  const box=document.getElementById("osList");
  box.innerHTML="";
  OS_ITEMS.forEach((it,idx)=>{
    const btn=document.createElement("button");
    btn.type="button";
    btn.className="os-item"+(it.on?" on":"");
    btn.innerHTML=`<div class="os-top"><span class="os-paid">${it.paid}</span><span class="os-price">¥${it.fee}/月</span></div><div class="os-free">→ ${it.free}</div>`;
    btn.onclick=()=>{it.on=!it.on;osChime(it.on);osRender();};
    box.appendChild(btn);
  });
  const {sel,mon,yr}=osStats();
  document.getElementById("osMon").textContent="¥"+mon.toLocaleString();
  document.getElementById("osYr").textContent="¥"+yr.toLocaleString();
  document.getElementById("osCnt").textContent=sel.length+" 项";
  const eq=yr>=6000?"≈ 一年白赚一张中高端显卡 + 4TB NVMe":yr>=2500?"≈ 一年省出一张 RX 6750 GRE 显卡":yr>=1000?"≈ 一年省出一块 2TB 固态硬盘":"多勾几项，算算能省出什么硬核装备";
  document.getElementById("osMile").textContent="硬件换算："+eq;
}
function osAdd(){
  const paid=document.getElementById("osNewPaid").value.trim();
  const fee=Math.max(1,Number(document.getElementById("osNewFee").value||0));
  const free=document.getElementById("osNewFree").value.trim()||"开源本地替代方案";
  if(!paid){document.getElementById("osSt").textContent="先填一个想干掉的付费软件名";return;}
  OS_ITEMS.unshift({paid,fee,free,on:true});
  document.getElementById("osNewPaid").value="";
  document.getElementById("osNewFee").value="";
  document.getElementById("osNewFree").value="";
  osChime(true);osRender();
  document.getElementById("osSt").textContent="✓ 已加入开源平替清单并计入年度省钱";
}
function osSummaryText(){
  const {sel,mon,yr}=osStats();
  const lines=sel.map((x,i)=>`${i+1}. 干掉 ${x.paid}（¥${x.fee}/月）→ 换用 ${x.free}`);
  return `【年度开源平替省钱战报】\\n每月立省 ¥${mon}，一年狂省 ¥${yr}！\\n\\n`+lines.join("\\n");
}
function osExport(){
  const {sel,mon,yr}=osStats();
  const c=document.getElementById("osCvs"),x=c.getContext("2d");
  const W=c.width,H=c.height;
  x.fillStyle="#f6f3ed";x.fillRect(0,0,W,H);
  x.strokeStyle="#d6ccb9";x.lineWidth=2;x.strokeRect(36,36,W-72,H-72);
  x.fillStyle="#3f6659";x.font="700 18px 'Noto Sans SC',sans-serif";x.fillText("璇玑 · 开源平替库",74,102);
  x.fillStyle="#24211c";x.font="700 44px 'Noto Serif SC',serif";x.fillText("年度白嫖省钱战报",74,164);
  x.fillStyle="#a9874c";x.font="700 66px 'Noto Sans SC',sans-serif";x.fillText("¥"+yr.toLocaleString()+" / 年",74,252);
  x.fillStyle="#665f54";x.font="500 20px 'Noto Sans SC',sans-serif";
  x.fillText(`已用开源本地方案平替 ${sel.length} 项付费订阅 · 每月立省 ¥${mon}`,74,296);
  x.strokeStyle="#e0d6c5";x.beginPath();x.moveTo(74,328);x.lineTo(W-74,328);x.stroke();
  let y=378;
  sel.slice(0,9).forEach((it,idx)=>{
    x.fillStyle="#ffffff";x.fillRect(74,y-30,W-148,58);
    x.strokeStyle="#e4dccd";x.strokeRect(74,y-30,W-148,58);
    x.fillStyle="#8a8173";x.font="500 17px 'Noto Sans SC',sans-serif";
    x.fillText(`${idx+1}. ${it.paid}（¥${it.fee}/月）`,94,y-4);
    x.fillStyle="#3f6659";x.font="700 18px 'Noto Sans SC',sans-serif";
    x.fillText("→ "+it.free,94,y+19);
    y+=70;
  });
  x.fillStyle="#8a8173";x.font="500 15px 'Noto Sans SC',sans-serif";
  x.fillText("LOCAL-FIRST · OPEN SOURCE · 算力与数据全归自己",74,H-64);
  osChime(true);
  const a=document.createElement("a");
  a.download="xuanji-oss-savings.png";
  a.href=c.toDataURL("image/png");
  a.click();
  document.getElementById("osSt").textContent="✓ 已直出「年度白嫖省钱战报」PNG";
}
function osToSpar(){
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"idea_spar",text:osSummaryText()}));}catch{}
  __museOpenTool("idea_spar");
}
function osToPrompter(){
  try{localStorage.setItem("muse_flow_bus_v1",JSON.stringify({to:"voice_prompter",text:osSummaryText()}));}catch{}
  __museOpenTool("voice_prompter");
}
function osCopy(){
  __museCopy(osSummaryText());
  document.getElementById("osSt").textContent="✓ 已复制开源平替清单";
}
async function osRecVideo(){
  const btn=document.getElementById("osVidBtn"), st=document.getElementById("osSt"), box=document.getElementById("osVidBox");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录制，已改出高清 PNG"; osExport(); return; }
  btn.disabled=true; btn.textContent="录制中 4s…"; st.textContent="正在合成年度开源平替声画短片…";
  const {sel,mon,yr}=osStats();
  const top=sel.slice(0,5);
  const cv=document.createElement("canvas"); cv.width=1280; cv.height=720; const x=cv.getContext("2d");
  const AC=window.AudioContext||window.webkitAudioContext;
  const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
  if(ac&&dest){
    const now=ac.currentTime;
    [523.25,587.33,659.25,783.99,1046.5].forEach((f,i)=>{
      const t0=now+0.25+i*0.62;
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=i===4?"triangle":"sine"; o.frequency.setValueAtTime(f,t0);
      g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.09,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.48);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.52);
    });
  }
  const stream=cv.captureStream(30);
  if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
  const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:360px;border-radius:12px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7"></video>`+
      `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-oss-savings-clip.webm" style="text-decoration:none">下载省钱战报短片 WebM</a></div>`;
    st.textContent="✓ 4 秒开源平替省钱声画短片已直出，页内可播可存";
    btn.disabled=false; btn.textContent="录 4 秒省钱战报片";
    if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
  };
  rec.start();
  const dur=4000, tStart=performance.now();
  function draw(now){
    const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,3);
    x.fillStyle="#f6f1e7"; x.fillRect(0,0,1280,720);
    x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
    x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("璇玑 · 开源平替省钱战报",66,86);
    x.fillStyle="#24211c"; x.font="700 38px 'Noto Serif SC',serif"; x.fillText("本地自主 · 年度实省",66,142);
    const curYr=Math.round(yr*ease), curMon=Math.round(mon*ease);
    x.fillStyle="#a9874c"; x.font="700 72px 'Noto Sans SC',sans-serif"; x.fillText("¥"+curYr.toLocaleString()+" / 年",66,232);
    x.fillStyle="#5f584c"; x.font="500 22px 'Noto Sans SC',sans-serif";
    x.fillText(`已平替 ${sel.length} 项付费订阅 · 每月立省 ¥${curMon.toLocaleString()}`,66,276);
    top.forEach((it,i)=>{
      const lp=Math.max(0,Math.min(1,(p-0.12-i*0.12)/0.2));
      if(lp<=0) return;
      const y=314+i*70, ox=(1-lp)*36;
      x.save(); x.globalAlpha=lp;
      x.fillStyle="#ffffff"; x.fillRect(66+ox,y,940,56);
      x.strokeStyle="#dfd6c5"; x.lineWidth=1.5; x.strokeRect(66+ox,y,940,56);
      x.fillStyle="#8a8173"; x.font="500 18px 'Noto Sans SC',sans-serif";
      x.fillText(`${it.paid}（¥${it.fee}/月）`,88+ox,y+24);
      x.fillStyle="#3f6659"; x.font="700 19px 'Noto Sans SC',sans-serif";
      x.fillText("→ "+it.free,88+ox,y+47);
      x.restore();
    });
    if(p>0.74){
      const sp=Math.min(1,(p-0.74)/0.16);
      x.save(); x.translate(1142,168); x.scale(1.3-0.3*sp,1.3-0.3*sp); x.rotate(-0.08); x.globalAlpha=sp;
      x.strokeStyle="#a63a2b"; x.lineWidth=4; x.strokeRect(-48,-48,96,96);
      x.fillStyle="rgba(166,58,43,0.12)"; x.fillRect(-48,-48,96,96);
      x.fillStyle="#a63a2b"; x.font="700 30px serif"; x.textAlign="center"; x.fillText("自主",0,11);
      x.restore();
    }
    if(p<1) requestAnimationFrame(draw); else rec.stop();
  }
  requestAnimationFrame(draw);
}
osRender();
""",
    ),
    "audio_alchemy": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <button class="btn" id="vnPlayBtn" onclick="vnToggleSynth()">播合成声波</button>
    <button class="btn btn-ghost" id="vnMicBtn" onclick="vnToggleMic()">接麦克风</button>
    <button class="btn btn-ghost" onclick="vnNextChord()">换和弦</button>
    <button class="btn" id="vnRecBtn" style="background:#a9874c;border-color:#a9874c;color:#fff" onclick="vnRecVideo()">录 6 秒黑胶短片</button>
    <button class="btn btn-ghost" onclick="vnExport()">直出唱片 PNG</button>
    <button class="btn btn-ghost" onclick="vnToLut()">送去调色</button>
  </div>
  <input id="vnTitle" value="深夜极客黑胶 · 璇玑声纹" style="width:100%;margin-bottom:10px" oninput="vnRedrawStatic()"/>
  <canvas id="vnCvs" width="760" height="460" style="width:100%;border-radius:14px;border:1px solid var(--hair);display:block;background:#f6f3ed"></canvas>
  <div id="vnVidBox" style="margin-top:10px;display:none"></div>
  <p id="vnSt" class="muted" style="margin:8px 0 0;font-size:13px">点击「播合成声波」或「录 6 秒黑胶短片」，旋转黑胶与径向声谱即刻共振直出。</p>
</div>""",
        r"""let vnCtx=null,vnAn=null,vnDest=null,vnOscs=[],vnStream=null,vnRaf=0,vnAngle=0,vnMode="idle",vnChordIdx=0,vnRecording=false;
const VN_CHORDS=[[196,246.94,293.66,369.99],[174.61,220,261.63,329.63],[164.81,196,246.94,329.63],[146.83,220,261.63,329.63]];
function vnStopAll(){
  if(vnRaf){cancelAnimationFrame(vnRaf);vnRaf=0;}
  vnOscs.forEach(o=>{try{o.stop();}catch{}}); vnOscs=[];
  if(vnStream){vnStream.getTracks().forEach(t=>t.stop());vnStream=null;}
  vnMode="idle";
  document.getElementById("vnPlayBtn").textContent="播合成声波";
  document.getElementById("vnMicBtn").textContent="接麦克风";
}
function vnDraw(wave){
  const c=document.getElementById("vnCvs"); if(!c) return;
  const x=c.getContext("2d"), W=c.width, H=c.height, cx=W/2, cy=H/2-12;
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,W,H);
  x.strokeStyle="#ddd4c2"; x.lineWidth=2; x.strokeRect(18,18,W-36,H-36);
  const bars=wave.length, baseR=136;
  x.save(); x.translate(cx,cy);
  for(let i=0;i<bars;i++){
    const a=(i/bars)*Math.PI*2+vnAngle*0.3;
    const amp=Math.max(6,(wave[i]/255)*58);
    x.strokeStyle=i%2===0?"#a9874c":"#3f6659"; x.lineWidth=3.5; x.lineCap="round";
    x.beginPath(); x.moveTo(Math.cos(a)*baseR,Math.sin(a)*baseR); x.lineTo(Math.cos(a)*(baseR+amp),Math.sin(a)*(baseR+amp)); x.stroke();
  }
  x.rotate(vnAngle);
  x.fillStyle="#1f2321"; x.beginPath(); x.arc(0,0,126,0,Math.PI*2); x.fill();
  for(let r=58;r<120;r+=10){x.strokeStyle="rgba(255,255,255,0.07)";x.lineWidth=1.2;x.beginPath();x.arc(0,0,r,0,Math.PI*2);x.stroke();}
  x.fillStyle="#3f6659"; x.beginPath(); x.arc(0,0,48,0,Math.PI*2); x.fill();
  x.strokeStyle="#d9bc7a"; x.lineWidth=2; x.beginPath(); x.arc(0,0,42,0,Math.PI*2); x.stroke();
  x.fillStyle="#f6f3ed"; x.beginPath(); x.arc(0,0,8,0,Math.PI*2); x.fill();
  x.restore();
  // Brushed-brass turntable tonearm
  x.save(); x.translate(cx+188, cy-116);
  const armRot = vnMode==="idle" ? -0.18 : 0.12 + Math.sin(vnAngle*2)*0.015;
  x.rotate(armRot);
  x.fillStyle="#c9a96a"; x.beginPath(); x.arc(0,0,14,0,Math.PI*2); x.fill();
  x.strokeStyle="#8f723c"; x.lineWidth=4; x.lineCap="round";
  x.beginPath(); x.moveTo(0,0); x.lineTo(-18,124); x.lineTo(-44,158); x.stroke();
  x.fillStyle="#24211c"; x.fillRect(-52,150,14,20);
  x.restore();
  x.fillStyle="#24211c"; x.font="700 18px 'Noto Sans SC',sans-serif"; x.textAlign="center";
  x.fillText(document.getElementById("vnTitle").value||"璇玑声纹唱片",cx,H-28);
}
function vnRedrawStatic(){
  const w=new Uint8Array(48); for(let i=0;i<48;i++) w[i]=64+Math.round(Math.sin(i*0.55)*44+44);
  vnDraw(w);
}
function vnLoop(){
  const buf=new Uint8Array(48);
  if(vnAn){const raw=new Uint8Array(vnAn.frequencyBinCount); vnAn.getByteFrequencyData(raw); for(let i=0;i<48;i++) buf[i]=raw[i%raw.length];}
  vnAngle+=0.015; vnDraw(buf); vnRaf=requestAnimationFrame(vnLoop);
}
function vnNeedleDrop(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    vnCtx=vnCtx||new AC(); if(vnCtx.state==="suspended") vnCtx.resume();
    const now=vnCtx.currentTime;
    const th=vnCtx.createOscillator(), tg=vnCtx.createGain();
    th.type="sine"; th.frequency.setValueAtTime(115,now); th.frequency.exponentialRampToValueAtTime(38,now+0.09);
    tg.gain.setValueAtTime(0.22,now); tg.gain.exponentialRampToValueAtTime(0.001,now+0.11);
    th.connect(tg); tg.connect(vnCtx.destination); th.start(now); th.stop(now+0.12);
    const len=Math.floor(vnCtx.sampleRate*0.32);
    const buf=vnCtx.createBuffer(1,len,vnCtx.sampleRate), d=buf.getChannelData(0);
    for(let i=0;i<len;i++){ const env=Math.exp(-i/(len*0.55)); const pop=(Math.random()<0.0035)?(Math.random()*2-1)*0.85:0; d[i]=((Math.random()*2-1)*0.07+pop)*env; }
    const ns=vnCtx.createBufferSource(); ns.buffer=buf;
    const hp=vnCtx.createBiquadFilter(); hp.type="highpass"; hp.frequency.value=1400;
    const ng=vnCtx.createGain(); ng.gain.value=0.22;
    ns.connect(hp); hp.connect(ng); ng.connect(vnCtx.destination); ns.start(now+0.02);
  }catch(_e){}
}
function vnToggleSynth(){
  if(vnMode==="synth"){vnStopAll();document.getElementById("vnSt").textContent="已暂停黑胶声波。";return;}
  vnNeedleDrop();
  vnStopAll();
  vnCtx=vnCtx||new (window.AudioContext||window.webkitAudioContext)();
  if(vnCtx.state==="suspended") vnCtx.resume();
  vnAn=vnCtx.createAnalyser(); vnAn.fftSize=128;
  vnDest=vnCtx.createMediaStreamDestination();
  const master=vnCtx.createGain(); master.gain.value=0.08; master.connect(vnAn); vnAn.connect(vnCtx.destination); vnAn.connect(vnDest);
  VN_CHORDS[vnChordIdx].forEach((f,i)=>{
    const o=vnCtx.createOscillator(); o.type=i%2?"triangle":"sine"; o.frequency.value=f;
    o.connect(master); o.start(); vnOscs.push(o);
  });
  vnMode="synth"; document.getElementById("vnPlayBtn").textContent="停止声波";
  document.getElementById("vnSt").textContent="♪ 正在实时合成泛音黑胶声纹…";
  vnLoop();
}
function vnNextChord(){ vnChordIdx=(vnChordIdx+1)%VN_CHORDS.length; if(vnMode==="synth"){vnToggleSynth();vnToggleSynth();} else vnRedrawStatic(); }
async function vnToggleMic(){
  if(vnMode==="mic"){vnStopAll();document.getElementById("vnSt").textContent="已关闭麦克风拾音。";return;}
  vnStopAll();
  try{
    vnStream=await navigator.mediaDevices.getUserMedia({audio:true});
    vnCtx=vnCtx||new (window.AudioContext||window.webkitAudioContext)();
    vnAn=vnCtx.createAnalyser(); vnAn.fftSize=128;
    vnCtx.createMediaStreamSource(vnStream).connect(vnAn);
    vnMode="mic"; document.getElementById("vnMicBtn").textContent="停麦克风";
    document.getElementById("vnSt").textContent="● 麦克风实时拾音中，声音驱动径向声纹。";
    vnLoop();
  }catch{ document.getElementById("vnSt").textContent="未获麦克风权限，可先用「播合成声波」体验。"; }
}
function vnExport(){
  vnNeedleDrop();
  const c=document.getElementById("vnCvs"), x=c.getContext("2d");
  x.save(); x.translate(c.width-76, c.height-76); x.rotate(-0.06);
  x.strokeStyle="#a63a2b"; x.lineWidth=2.5; x.strokeRect(-28,-28,56,56);
  x.fillStyle="rgba(166,58,43,0.10)"; x.fillRect(-28,-28,56,56);
  x.fillStyle="#a63a2b"; x.font="700 16px serif"; x.textAlign="center";
  x.fillText("璇玑",0,-4); x.fillText("声纹",0,17); x.restore();
  const a=document.createElement("a"); a.download="xuanji-vinyl-wave.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("vnSt").textContent="✓ 已落印直出黑胶声纹唱片 PNG";
}
function vnToLut(){ __museOpenTool("color_lut"); }
function vnRecVideo(){
  if(vnRecording) return;
  const c=document.getElementById("vnCvs"), btn=document.getElementById("vnRecBtn"), st=document.getElementById("vnSt"), box=document.getElementById("vnVidBox");
  if(!c||typeof MediaRecorder==="undefined"||!c.captureStream){ st.textContent="当前浏览器不支持录制视频，请用「直出唱片 PNG」。"; return; }
  if(vnMode==="idle") vnToggleSynth();
  vnRecording=true; btn.disabled=true; btn.textContent="录制 6 秒中…"; box.style.display="none"; box.innerHTML="";
  try{
    const tracks=[...c.captureStream(30).getVideoTracks()];
    if(vnDest&&vnDest.stream) tracks.push(...vnDest.stream.getAudioTracks());
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(new MediaStream(tracks),{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    rec.onstop=()=>{
      const blob=new Blob(chunks,{type:mime}), url=URL.createObjectURL(blob);
      box.style.display="block";
      box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:10px;border:1px solid var(--hair);background:#121513"></video><div class="row" style="margin-top:6px;justify-content:flex-start"><a class="btn" href="${url}" download="xuanji-vinyl-wave.webm">下载 6 秒黑胶短片 (.webm)</a></div>`;
      st.textContent="✓ 6 秒带声黑胶唱片短片已直出，可直接播放或保存。";
      btn.disabled=false; btn.textContent="录 6 秒黑胶短片"; vnRecording=false;
    };
    rec.start();
    setTimeout(()=>{ try{if(rec.state==="recording")rec.stop();}catch{} }, 6000);
  }catch(_e){
    st.textContent="视频录制未能启动，请改用「直出唱片 PNG」。";
    btn.disabled=false; btn.textContent="录 6 秒黑胶短片"; vnRecording=false;
  }
}
vnRedrawStatic();
""",
    ),
    "color_lut": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <label class="btn" style="cursor:pointer">传本地照片<input type="file" accept="image/*" style="display:none" onchange="ltUpload(event)"/></label>
    <button class="btn btn-ghost" onclick="ltSet('wkw',this)">王家卫青橙</button>
    <button class="btn btn-ghost" onclick="ltSet('fuji',this)">富士胶片</button>
    <button class="btn btn-ghost" onclick="ltSet('kodak',this)">柯达暖金</button>
    <button class="btn btn-ghost" onclick="ltSet('mono',this)">银盐黑白</button>
    <button class="btn btn-ghost" onclick="ltSet('cyber',this)">赛博霓虹</button>
  </div>
  <div class="row" style="justify-content:flex-start;gap:14px;flex-wrap:wrap;margin-bottom:10px;font-size:13px">
    <label>对比拉杆 <input id="ltSplit" type="range" min="0" max="100" value="100" oninput="ltRender()"/></label>
    <label>颗粒感 <input id="ltGrain" type="range" min="0" max="40" value="14" oninput="ltRender()"/></label>
    <label>暗角 <input id="ltVig" type="range" min="0" max="80" value="38" oninput="ltRender()"/></label>
    <label><input id="ltBars" type="checkbox" checked onchange="ltRender()"/> 2.39:1 宽银幕黑边</label>
  </div>
  <canvas id="ltCvs" width="840" height="472" style="width:100%;border-radius:14px;border:1px solid var(--hair);display:block;background:#161a18"></canvas>
  <div class="row" style="justify-content:flex-start;gap:8px;margin-top:10px;flex-wrap:wrap">
    <button class="btn" id="ltRecBtn" style="background:#3f6659;border-color:#3f6659;color:#faf5ea" onclick="ltRecVideo()">录 4 秒对比短片</button>
    <button class="btn" onclick="ltExport()">直出剧照 PNG</button>
    <button class="btn btn-ghost" onmousedown="ltRaw=true;ltRender()" onmouseup="ltRaw=false;ltRender()" onmouseleave="ltRaw=false;ltRender()">按住看原图</button>
    <button class="btn btn-ghost" onclick="ltToCanto()">配粤语台词</button>
  </div>
  <div id="ltVidBox" style="margin-top:10px;display:none"></div>
  <p id="ltSt" class="muted" style="margin:8px 0 0;font-size:13px">拖动「对比拉杆」左右扫过原图与胶片调色，或直接录出 4 秒扫幕对比短片。</p>
</div>""",
        r"""const LT_LUTS={
  wkw:{name:"王家卫青橙",r:1.08,g:1.04,b:0.86,sh:[0,18,14],hi:[20,8,-14]},
  fuji:{name:"富士胶片",r:0.96,g:1.08,b:1.02,sh:[4,14,10],hi:[8,4,-4]},
  kodak:{name:"柯达暖金",r:1.14,g:1.03,b:0.84,sh:[12,6,-6],hi:[22,12,-10]},
  mono:{name:"银盐黑白",mono:true,con:1.22},
  cyber:{name:"赛博霓虹",r:1.12,g:0.94,b:1.18,sh:[14,0,26],hi:[18,-4,20]},
};
let ltKey="wkw", ltRaw=false, ltImg=null;
function ltDrawFallback(x,W,H){
  const g=x.createLinearGradient(0,0,W,H);
  g.addColorStop(0,"#1c2e28"); g.addColorStop(0.5,"#4a3b26"); g.addColorStop(1,"#141816");
  x.fillStyle=g; x.fillRect(0,0,W,H);
  const r=x.createRadialGradient(W*0.68,H*0.35,16,W*0.68,H*0.35,280);
  r.addColorStop(0,"rgba(240,186,96,0.75)"); r.addColorStop(1,"rgba(0,0,0,0)");
  x.fillStyle=r; x.fillRect(0,0,W,H);
  x.fillStyle="rgba(63,102,89,0.55)"; x.fillRect(40,H*0.66,W-80,H*0.24);
}
function ltRender(overrideSplit){
  const c=document.getElementById("ltCvs"); if(!c) return;
  const x=c.getContext("2d"), W=c.width, H=c.height;
  if(ltImg){
    const sc=Math.max(W/ltImg.width,H/ltImg.height), dw=ltImg.width*sc, dh=ltImg.height*sc;
    x.drawImage(ltImg,(W-dw)/2,(H-dh)/2,dw,dh);
  } else { ltDrawFallback(x,W,H); }
  const splitPct=(typeof overrideSplit==="number")?overrideSplit:(+document.getElementById("ltSplit").value);
  const splitX=Math.round(W*(splitPct/100));
  if(!ltRaw && splitX>0){
    const lut=LT_LUTS[ltKey]||LT_LUTS.wkw;
    const id=x.getImageData(0,0,splitX,H), d=id.data, grain=+document.getElementById("ltGrain").value;
    for(let i=0;i<d.length;i+=4){
      let r=d[i],g=d[i+1],b=d[i+2];
      if(lut.mono){
        let l=0.299*r+0.587*g+0.114*b; l=(l-128)*(lut.con||1.15)+128; r=g=b=l;
      }else{
        const lum=(r+g+b)/765;
        r=r*lut.r + lut.sh[0]*(1-lum) + lut.hi[0]*lum;
        g=g*lut.g + lut.sh[1]*(1-lum) + lut.hi[1]*lum;
        b=b*lut.b + lut.sh[2]*(1-lum) + lut.hi[2]*lum;
      }
      if(grain>0){const n=(Math.random()-0.5)*grain*1.8; r+=n; g+=n; b+=n;}
      d[i]=Math.max(0,Math.min(255,r)); d[i+1]=Math.max(0,Math.min(255,g)); d[i+2]=Math.max(0,Math.min(255,b));
    }
    x.putImageData(id,0,0);
    const vig=+document.getElementById("ltVig").value/100;
    if(vig>0){
      x.save(); x.beginPath(); x.rect(0,0,splitX,H); x.clip();
      const vg=x.createRadialGradient(W/2,H/2,W*0.24,W/2,H/2,W*0.62);
      vg.addColorStop(0,"rgba(0,0,0,0)"); vg.addColorStop(1,`rgba(0,0,0,${vig*0.78})`);
      x.fillStyle=vg; x.fillRect(0,0,splitX,H);
      x.restore();
    }
  }
  if(!ltRaw && splitPct>2 && splitPct<98){
    x.strokeStyle="#d9bc7a"; x.lineWidth=2.5;
    x.beginPath(); x.moveTo(splitX,0); x.lineTo(splitX,H); x.stroke();
    x.fillStyle="rgba(16,20,18,0.72)";
    x.fillRect(Math.max(12,splitX-64),H/2-14,54,28);
    x.fillRect(Math.min(W-66,splitX+10),H/2-14,54,28);
    x.fillStyle="#f3ead8"; x.font="600 12px sans-serif"; x.textAlign="center";
    x.fillText("调色",Math.max(39,splitX-37),H/2+4);
    x.fillText("原图",Math.min(W-39,splitX+37),H/2+4);
    x.textAlign="left";
  }
  if(document.getElementById("ltBars").checked){
    x.fillStyle="#0b0d0c"; x.fillRect(0,0,W,44); x.fillRect(0,H-44,W,44);
    x.fillStyle="#d9bc7a"; x.font="600 13px sans-serif";
    x.fillText(`XUANJI 35MM · ${(LT_LUTS[ltKey]||LT_LUTS.wkw).name}${ltRaw?" (原图)":""}`,22,27);
  }
}
let ltRecording=false;
async function ltRecVideo(){
  if(ltRecording) return;
  const c=document.getElementById("ltCvs"), btn=document.getElementById("ltRecBtn"), st=document.getElementById("ltSt"), box=document.getElementById("ltVidBox");
  if(!c||typeof MediaRecorder==="undefined"||!c.captureStream){ st.textContent="当前浏览器不支持录制视频，请用「直出剧照 PNG」。"; return; }
  ltRecording=true; btn.disabled=true; btn.textContent="录制 4 秒中…"; box.style.display="none"; box.innerHTML="";
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=new AC(); if(ac.state==="suspended") await ac.resume();
    const dest=ac.createMediaStreamDestination();
    const master=ac.createGain(); master.gain.value=0.16; master.connect(dest); master.connect(ac.destination);
    // Warm camera shutter click + resonant ambient swell
    const sl=Math.floor(ac.sampleRate*0.03), sb=ac.createBuffer(1,sl,ac.sampleRate), sd=sb.getChannelData(0);
    for(let i=0;i<sl;i++) sd[i]=(Math.random()*2-1)*Math.exp(-i/(sl*0.25));
    const ss=ac.createBufferSource(); ss.buffer=sb; ss.connect(master); ss.start(ac.currentTime+0.05);
    [220,277.18,329.63,440].forEach((f,i)=>{
      const o=ac.createOscillator(), g=ac.createGain();
      o.type="sine"; o.frequency.value=f;
      g.gain.setValueAtTime(0.001,ac.currentTime+0.1);
      g.gain.linearRampToValueAtTime(0.18/(i+1),ac.currentTime+1.4);
      g.gain.exponentialRampToValueAtTime(0.001,ac.currentTime+4.0);
      o.connect(g); g.connect(master); o.start(ac.currentTime+0.1); o.stop(ac.currentTime+4.05);
    });
    const stream=new MediaStream([...c.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
    rec.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
    rec.onstop=()=>{
      const blob=new Blob(chunks,{type:mime}), url=URL.createObjectURL(blob);
      box.style.display="block";
      box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:10px;border:1px solid var(--hair);background:#000"></video><div class="row" style="margin-top:6px;justify-content:flex-start"><a class="btn" href="${url}" download="xuanji-lut-reveal.webm">下载 4 秒调色对比短片 (.webm)</a></div>`;
      st.textContent="✓ 4 秒胶片调色扫幕对比短片已直出。";
      btn.disabled=false; btn.textContent="录 4 秒对比短片"; ltRecording=false; ltRender();
      try{ac.close();}catch{}
    };
    rec.start();
    const t0=performance.now(), dur=4000;
    const step=(now)=>{
      const p=Math.min(1,(now-t0)/dur);
      const pct = p<0.55 ? 8 + (p/0.55)*92 : (p<0.78 ? 100 - ((p-0.55)/0.23)*52 : 48 + ((p-0.78)/0.22)*52);
      ltRender(pct);
      if(p<1) requestAnimationFrame(step); else rec.stop();
    };
    requestAnimationFrame(step);
  }catch(_e){
    st.textContent="视频录制未能启动，请改用「直出剧照 PNG」。";
    btn.disabled=false; btn.textContent="录 4 秒对比短片"; ltRecording=false; ltRender();
  }
}
function ltSet(k){ ltKey=k; ltRender(); document.getElementById("ltSt").textContent="✓ 已切换滤镜："+LT_LUTS[k].name; }
function ltUpload(ev){
  const f=ev.target.files?.[0]; if(!f) return;
  const r=new FileReader(); r.onload=e=>{const im=new Image(); im.onload=()=>{ltImg=im; ltRender(); document.getElementById("ltSt").textContent="✓ 已载入本地照片并完成离线调色";}; im.src=e.target.result;}; r.readAsDataURL(f);
}
function ltExport(){
  const a=document.createElement("a"); a.download=`xuanji-lut-${ltKey}.png`; a.href=document.getElementById("ltCvs").toDataURL("image/png"); a.click();
  document.getElementById("ltSt").textContent="✓ 已直出 2.39:1 胶片剧照 PNG";
}
function ltToCanto(){ __museOpenTool("canto_cinema"); }
ltRender();
""",
    ),
    "gpu_bench": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:10px;flex-wrap:wrap;margin-bottom:12px">
    <label>显卡
      <select id="gbGpu" onchange="gbCalc(true)">
        <option value="12,384,RX 6750 GRE 12GB">RX 6750 GRE 12GB</option>
        <option value="16,448,RTX 4060 Ti 16GB">RTX 4060 Ti 16GB</option>
        <option value="24,1008,RTX 4090 24GB">RTX 4090 24GB</option>
        <option value="24,960,RX 7900 XTX 24GB">RX 7900 XTX 24GB</option>
        <option value="8,272,RTX 4060 8GB">RTX 4060 8GB</option>
      </select>
    </label>
    <label>模型体量
      <select id="gbMod" onchange="gbCalc(true)">
        <option value="7,7,Qwen3-8B / 7B">7B~8B 稠密</option>
        <option value="14,14,Qwen3-14B">14B 稠密</option>
        <option value="30,3.3,Qwen3-30B-A3B MoE" selected>30B-A3B MoE</option>
        <option value="35,3.0,Qwen3.5-35B-A3B MoE">35B-A3B MoE</option>
        <option value="72,72,72B 旗舰">72B 稠密</option>
      </select>
    </label>
    <label>量化
      <select id="gbQ" onchange="gbCalc(true)">
        <option value="0.56,Q4_K_M" selected>Q4_K_M</option>
        <option value="0.48,IQ4_XS">IQ4_XS</option>
        <option value="0.72,Q5_K_M">Q5_K_M</option>
        <option value="1.05,Q8_0">Q8_0</option>
      </select>
    </label>
    <label>上下文
      <select id="gbCtx" onchange="gbCalc(true)">
        <option value="8192">8K</option>
        <option value="32768" selected>32K</option>
        <option value="65536">64K</option>
        <option value="131072">128K</option>
      </select>
    </label>
  </div>
  <div id="gbSummary" style="padding:14px;border-radius:12px;background:var(--panel);border:1px solid var(--hair);margin-bottom:10px"></div>
  <pre id="gbCmd" style="padding:12px;border-radius:10px;background:#1c211e;color:#e9e2d2;overflow:auto;font-size:12px;line-height:1.55;margin:0 0 10px"></pre>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" id="gbVidBtn" onclick="gbRecVideo()">录 4 秒算力罗盘片</button>
    <button class="btn btn-ghost" onclick="gbCopy()">复制启动命令</button>
    <button class="btn btn-ghost" onclick="gbExport()">直出算力卡 PNG</button>
    <button class="btn btn-ghost" onclick="gbToForge()">去锻造提示词</button>
  </div>
  <p id="gbSt" class="muted" style="margin:8px 0 0;font-size:13px"></p>
  <div id="gbVidBox" style="margin-top:10px"></div>
</div>""",
        r"""let gbLast={};
let gbAC=null;
function gbRadarPing(tier){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    if(!gbAC) gbAC=new AC(); if(gbAC.state==="suspended") gbAC.resume();
    const now=gbAC.currentTime;
    const c=gbAC.createOscillator(), cg=gbAC.createGain();
    c.type="triangle"; c.frequency.setValueAtTime(1650,now); c.frequency.exponentialRampToValueAtTime(240,now+0.028);
    cg.gain.setValueAtTime(0.14,now); cg.gain.exponentialRampToValueAtTime(0.0008,now+0.032);
    c.connect(cg); cg.connect(gbAC.destination); c.start(now); c.stop(now+0.035);
    const notes=tier===0?[587.33,880.0]:(tier===1?[392.0,523.25]:[196.0,146.83]);
    notes.forEach((hz,i)=>{
      const o=gbAC.createOscillator(), g=gbAC.createGain();
      o.type=tier===2?"sawtooth":"sine";
      const t0=now+0.035+i*0.075;
      o.frequency.setValueAtTime(hz,t0);
      g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(tier===2?0.055:0.085,t0+0.015);
      g.gain.exponentialRampToValueAtTime(0.0008,t0+0.36);
      o.connect(g); g.connect(gbAC.destination); o.start(t0); o.stop(t0+0.38);
    });
  }catch(_e){}
}
function gbCalc(playSound){
  const [vram,bw,gpuName]=document.getElementById("gbGpu").value.split(",");
  const [totB,actB,modName]=document.getElementById("gbMod").value.split(",");
  const [bpw,qName]=document.getElementById("gbQ").value.split(",");
  const ctx=+document.getElementById("gbCtx").value;
  const weightGB=(+totB)*(+bpw), kvGB=(ctx/8192)*0.45, totalGB=weightGB+kvGB+0.8;
  const vramN=+vram, bwN=+bw, actGB=(+actB)*(+bpw);
  const fit=totalGB<=vramN;
  const tps=fit ? Math.round((bwN*0.62)/Math.max(1.2,actGB)) : Math.round(((bwN*0.62)/Math.max(1.2,actGB))*0.34);
  const moeFlag=(+totB > +actB && !fit) ? " -ot '.ffn_.*_exps.=CPU'" : "";
  const cmd=`llama-server -m ${modName.replace(/\s+/g,'-')}-${qName}.gguf -ngl 99 -c ${ctx} -fa on --cache-type-k q8_0 --cache-type-v q8_0${moeFlag} --host 127.0.0.1 --port 8080`;
  gbLast={gpuName,modName,qName,ctx,totalGB:totalGB.toFixed(1),vramN,fit,tps,cmd};
  const pct=Math.min(100,Math.round((totalGB/vramN)*100));
  document.getElementById("gbSummary").innerHTML=
    `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap">`+
    `<strong>${gpuName} × ${modName} (${qName})</strong>`+
    `<span class="badge">${fit?"全显存直跑":"建议 MoE 专家卸载 CPU"} · 约 ${tps} tok/s</span></div>`+
    `<div style="height:10px;border-radius:999px;background:#e5ddd0;overflow:hidden;margin:10px 0 6px">`+
    `<div style="height:100%;width:${pct}%;background:${fit?"#3f6659":"#a9874c"}"></div></div>`+
    `<div class="muted" style="font-size:13px">预估显存占用 <b>${totalGB.toFixed(1)} GB</b> / ${vramN} GB（权重 ${weightGB.toFixed(1)} GB + KV ${kvGB.toFixed(1)} GB）</div>`;
  document.getElementById("gbCmd").textContent=cmd;
  if(playSound){ const r=totalGB/vramN; gbRadarPing(r<=1.0?0:(r<=1.95?1:2)); }
}
function gbCopy(){ __museCopy(gbLast.cmd||""); document.getElementById("gbSt").textContent="✓ 已复制 llama-server 启动命令"; }
function gbExport(){
  const c=document.createElement("canvas"); c.width=960; c.height=540; const x=c.getContext("2d");
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,960,540); x.strokeStyle="#d6cbb8"; x.lineWidth=3; x.strokeRect(24,24,912,492);
  x.fillStyle="#3f6659"; x.font="700 20px sans-serif"; x.fillText("璇玑 · 算力罗盘配置单",56,78);
  x.fillStyle="#24211c"; x.font="700 32px sans-serif"; x.fillText(`${gbLast.gpuName} × ${gbLast.modName}`,56,136);
  x.fillStyle="#a9874c"; x.font="700 44px sans-serif"; x.fillText(`~${gbLast.tps} tok/s`,56,214);
  x.fillStyle="#575046"; x.font="500 20px sans-serif";
  x.fillText(`量化：${gbLast.qName}  ·  上下文：${gbLast.ctx/1024}K  ·  预估占用：${gbLast.totalGB} GB / ${gbLast.vramN} GB`,56,266);
  x.fillStyle="#1f2321"; x.fillRect(56,304,848,150);
  x.fillStyle="#e9e2d2"; x.font="500 15px monospace";
  const line=gbLast.cmd||""; x.fillText(line.slice(0,78),74,352); x.fillText(line.slice(78,156),74,386);
  x.save(); x.translate(856,120); x.rotate(-0.06);
  x.strokeStyle="#a63a2b"; x.lineWidth=2.5; x.strokeRect(-32,-32,64,64);
  x.fillStyle="rgba(166,58,43,0.10)"; x.fillRect(-32,-32,64,64);
  x.fillStyle="#a63a2b"; x.font="700 18px serif"; x.textAlign="center";
  x.fillText("璇玑",0,-5); x.fillText("算力",0,19); x.restore();
  gbRadarPing(gbLast.fit?0:1);
  const a=document.createElement("a"); a.download="xuanji-gpu-compass.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("gbSt").textContent="✓ 已落印直出算力罗盘配置卡 PNG";
}
function gbToForge(){ __museOpenTool("prompt_forge"); }
async function gbRecVideo(){
  const btn=document.getElementById("gbVidBtn"), st=document.getElementById("gbSt"), box=document.getElementById("gbVidBox");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录制，已改出高清 PNG"; gbExport(); return; }
  btn.disabled=true; btn.textContent="录制中 4s…"; st.textContent="正在合成算力罗盘声画短片…";
  const cv=document.createElement("canvas"); cv.width=1280; cv.height=720; const x=cv.getContext("2d");
  const AC=window.AudioContext||window.webkitAudioContext;
  const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
  if(ac&&dest){
    const now=ac.currentTime;
    const notes=gbLast.fit?[392.0,523.25,659.25,880.0]:[329.63,392.0,493.88,587.33];
    notes.forEach((f,i)=>{
      const t0=now+0.2+i*0.78;
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=i===3?"triangle":"sine"; o.frequency.setValueAtTime(f,t0);
      g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.09,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.55);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.6);
    });
  }
  const stream=cv.captureStream(30);
  if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
  const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:360px;border-radius:12px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7"></video>`+
      `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-gpu-compass-clip.webm" style="text-decoration:none">下载算力罗盘短片 WebM</a></div>`;
    st.textContent="✓ 4 秒算力罗盘声画短片已直出，页内可播可存";
    btn.disabled=false; btn.textContent="录 4 秒算力罗盘片";
    if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
  };
  rec.start();
  const dur=4000, tStart=performance.now();
  const ratio=Math.min(1,Number(gbLast.totalGB||0)/Math.max(1,Number(gbLast.vramN||12)));
  function draw(now){
    const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,3);
    x.fillStyle="#f6f1e7"; x.fillRect(0,0,1280,720);
    x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
    x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("璇玑 · 本地算力罗盘",64,86);
    x.fillStyle="#24211c"; x.font="700 38px 'Noto Sans SC',sans-serif"; x.fillText(`${gbLast.gpuName} × ${gbLast.modName}`,64,146);
    x.fillStyle="#5f584c"; x.font="500 22px 'Noto Sans SC',sans-serif";
    x.fillText(`量化 ${gbLast.qName} · 上下文 ${(gbLast.ctx||32768)/1024}K · ${gbLast.fit?"全显存直跑":"MoE 专家卸载 CPU"}`,64,194);
    x.fillStyle="#a9874c"; x.font="700 68px 'Noto Sans SC',sans-serif";
    x.fillText(`~${Math.round((gbLast.tps||0)*ease)} tok/s`,64,292);
    x.fillStyle="#e6ded0"; x.fillRect(64,332,740,24);
    x.fillStyle=gbLast.fit?"#3f6659":"#a9874c"; x.fillRect(64,332,740*ratio*ease,24);
    x.fillStyle="#5f584c"; x.font="600 18px 'Noto Sans SC',sans-serif";
    x.fillText(`预估显存：${(Number(gbLast.totalGB||0)*ease).toFixed(1)} GB / ${gbLast.vramN} GB`,64,386);
    const cx=1056, cy=258, r=122;
    x.strokeStyle="#dfd6c5"; x.lineWidth=18; x.beginPath(); x.arc(cx,cy,r,0,Math.PI*2); x.stroke();
    x.strokeStyle=gbLast.fit?"#3f6659":"#a9874c"; x.lineWidth=18;
    x.beginPath(); x.arc(cx,cy,r,-Math.PI/2,-Math.PI/2+Math.PI*2*ratio*ease); x.stroke();
    x.fillStyle="#24211c"; x.font="700 32px 'Noto Sans SC',sans-serif"; x.textAlign="center";
    x.fillText(`${Math.round(ratio*100*ease)}%`,cx,cy+8);
    x.fillStyle="#6b6356"; x.font="500 16px 'Noto Sans SC',sans-serif"; x.fillText("VRAM 负载",cx,cy+36);
    x.textAlign="left";
    const cmdP=Math.max(0,Math.min(1,(p-0.35)/0.3));
    if(cmdP>0){
      x.save(); x.globalAlpha=cmdP;
      x.fillStyle="#1c211e"; x.fillRect(64,436,1152,188);
      x.strokeStyle="#c9a96a"; x.lineWidth=2; x.strokeRect(64,436,1152,188);
      x.fillStyle="#c9a96a"; x.font="700 17px monospace"; x.fillText("LLAMA-SERVER LAUNCH COMMAND",88,476);
      x.fillStyle="#f3ece0"; x.font="500 18px monospace";
      const cmd=gbLast.cmd||""; x.fillText(cmd.slice(0,78),88,522); x.fillText(cmd.slice(78,156),88,558);
      x.restore();
    }
    if(p>0.75){
      const sp=Math.min(1,(p-0.75)/0.16);
      x.save(); x.translate(1152,542); x.scale(1.3-0.3*sp,1.3-0.3*sp); x.rotate(-0.08); x.globalAlpha=sp;
      x.strokeStyle="#a63a2b"; x.lineWidth=4; x.strokeRect(-44,-44,88,88);
      x.fillStyle="rgba(166,58,43,0.16)"; x.fillRect(-44,-44,88,88);
      x.fillStyle="#f6f1e7"; x.font="700 28px serif"; x.textAlign="center"; x.fillText(gbLast.fit?"稳跑":"卸载",0,10);
      x.restore();
    }
    if(p<1) requestAnimationFrame(draw); else rec.stop();
  }
  requestAnimationFrame(draw);
}
gbCalc();
""",
    ),
    "prompt_forge": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <button class="btn" onclick="pfPreset('code')">极客写代码</button>
    <button class="btn btn-ghost" onclick="pfPreset('canto')">粤语影评</button>
    <button class="btn btn-ghost" onclick="pfPreset('audit')">严审防幻觉</button>
  </div>
  <input id="pfRole" value="资深 Linux 与本地大模型系统工程师" style="width:100%;margin-bottom:8px" oninput="pfBuild()"/>
  <textarea id="pfGoal" rows="3" style="width:100%;margin-bottom:10px" oninput="pfBuild()">帮我分析当前配置瓶颈，给出可直接复制执行的最小改动命令与验证方式。</textarea>
  <div class="row" style="justify-content:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:10px;font-size:13px">
    <label><input id="pfNoFluff" type="checkbox" checked onchange="pfBuild()"/> 零废话直给结论</label>
    <label><input id="pfCite" type="checkbox" checked onchange="pfBuild()"/> 未知直接说明不编造</label>
    <label><input id="pfStep" type="checkbox" checked onchange="pfBuild()"/> 附验收命令</label>
  </div>
  <pre id="pfOut" style="padding:12px;border-radius:10px;background:var(--panel);border:1px solid var(--hair);white-space:pre-wrap;font-size:13px;line-height:1.6;margin:0 0 10px"></pre>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" id="pfVidBtn" onclick="pfRecVideo()">录 4 秒提示词锻造片</button>
    <button class="btn btn-ghost" onclick="pfCopy()">复制提示词</button>
    <button class="btn btn-ghost" onclick="pfExport()">直出规格卡 PNG</button>
    <button class="btn btn-ghost" onclick="pfToSpar()">去切磋观点</button>
  </div>
  <p id="pfSt" class="muted" style="margin:8px 0 0;font-size:13px"></p>
  <div id="pfVidBox" style="margin-top:10px"></div>
</div>""",
        r"""function pfAnvilChime(){
  try{
    const AC=window.AudioContext||window.webkitAudioContext; if(!AC) return;
    const ctx=new AC(), now=ctx.currentTime;
    [880,1318.5,2217.4].forEach((f,i)=>{
      const o=ctx.createOscillator(), g=ctx.createGain();
      o.type=i===0?"triangle":"sine"; o.frequency.setValueAtTime(f, now);
      g.gain.setValueAtTime(0.075/(i+1), now); g.gain.exponentialRampToValueAtTime(0.0006, now+0.65/(i*0.5+1));
      o.connect(g); g.connect(ctx.destination); o.start(now); o.stop(now+0.7);
    });
  }catch{}
}
function pfPreset(k){ pfAnvilChime();
  if(k==="code"){document.getElementById("pfRole").value="资深 Linux 与本地大模型系统工程师";document.getElementById("pfGoal").value="帮我分析当前配置瓶颈，给出可直接复制执行的最小改动命令与验证方式。";}
  if(k==="canto"){document.getElementById("pfRole").value="地道香港影评人兼粤语台词顾问";document.getElementById("pfGoal").value="用自然传神的粤语写一段 60 秒电影解说开场白，带港片节奏感与金句收尾。";}
  if(k==="audit"){document.getElementById("pfRole").value="冷静犀利的技术架构审计官";document.getElementById("pfGoal").value="逐条挑出这份方案里最容易踩坑的 3 个隐蔽风险，并给出一句可落地的止损方案。";}
  pfBuild();
}
function pfBuild(){
  const role=document.getElementById("pfRole").value.trim()||"专业助手";
  const goal=document.getElementById("pfGoal").value.trim()||"完成任务";
  const rules=[];
  if(document.getElementById("pfNoFluff").checked) rules.push("1. 结论先行，严禁寒暄与空话。");
  if(document.getElementById("pfCite").checked) rules.push("2. 严格基于已知事实，不确定处直接标注，绝不编造参数或命令。");
  if(document.getElementById("pfStep").checked) rules.push("3. 所有操作步骤必须附带可执行的验证命令与预期输出。");
  const txt=`[SYSTEM]\n你是一名${role}。\n${rules.join("\n")}\n\n[USER]\n${goal}`;
  document.getElementById("pfOut").textContent=txt;
  document.getElementById("pfSt").textContent=`估算 Token：约 ${Math.round(txt.length*0.75)} tokens · 结构完整度 98%`;
}
function pfCopy(){ __museCopy(document.getElementById("pfOut").textContent); document.getElementById("pfSt").textContent="✓ 已复制结构化提示词"; }
function pfExport(){
  const txt=document.getElementById("pfOut").textContent;
  const c=document.createElement("canvas"); c.width=920; c.height=560; const x=c.getContext("2d");
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,920,560); x.strokeStyle="#d6cbb8"; x.lineWidth=3; x.strokeRect(24,24,872,512);
  x.fillStyle="#3f6659"; x.font="700 20px sans-serif"; x.fillText("璇玑 · 极客提示词规格卡",54,74);
  x.fillStyle="#24211c"; x.font="500 18px 'Noto Sans SC',sans-serif";
  let y=124; txt.split("\n").forEach(line=>{ x.fillText(line.slice(0,46),54,y); y+=34; });
  const a=document.createElement("a"); a.download="xuanji-prompt-card.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("pfSt").textContent="✓ 已直出提示词规格卡 PNG";
}
function pfToSpar(){ __museOpenTool("idea_spar"); }
async function pfRecVideo(){
  const btn=document.getElementById("pfVidBtn"), st=document.getElementById("pfSt"), box=document.getElementById("pfVidBox");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录制，已改出高清 PNG"; pfExport(); return; }
  btn.disabled=true; btn.textContent="录制中 4s…"; st.textContent="正在合成提示词锻造声画短片…";
  const role=document.getElementById("pfRole").value.trim()||"专业助手";
  const lines=(document.getElementById("pfOut").textContent||"").split("\n").filter(Boolean);
  const cv=document.createElement("canvas"); cv.width=1280; cv.height=720; const x=cv.getContext("2d");
  const AC=window.AudioContext||window.webkitAudioContext;
  const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
  if(ac&&dest){
    const now=ac.currentTime;
    [659.25,880.0,1174.66,1318.5].forEach((f,i)=>{
      const t0=now+0.25+i*0.75;
      const o=ac.createOscillator(), g=ac.createGain();
      o.type=i===3?"triangle":"sine"; o.frequency.setValueAtTime(f,t0);
      g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.085,t0+0.018); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.52);
      o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.55);
    });
  }
  const stream=cv.captureStream(30);
  if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
  const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:360px;border-radius:12px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7"></video>`+
      `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-prompt-forge-clip.webm" style="text-decoration:none">下载提示词锻造短片 WebM</a></div>`;
    st.textContent="✓ 4 秒提示词锻造声画短片已直出，页内可播可存";
    btn.disabled=false; btn.textContent="录 4 秒提示词锻造片";
    if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
  };
  rec.start();
  const dur=4000, tStart=performance.now();
  function draw(now){
    const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,3);
    x.fillStyle="#f6f1e7"; x.fillRect(0,0,1280,720);
    x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
    x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("璇玑 · 极客提示词锻造炉",64,86);
    x.fillStyle="#24211c"; x.font="700 36px 'Noto Serif SC',serif"; x.fillText(role.slice(0,26),64,144);
    x.fillStyle="#e4dccb"; x.fillRect(64,172,1152,8);
    x.fillStyle="#c9a96a"; x.fillRect(64,172,1152*ease,8);
    lines.slice(0,8).forEach((ln,i)=>{
      const lp=Math.max(0,Math.min(1,(p-0.1-i*0.09)/0.18));
      if(lp<=0) return;
      const y=224+i*54, ox=(1-lp)*28;
      x.save(); x.globalAlpha=lp;
      const isTag=ln.startsWith("[");
      x.fillStyle=isTag?"#3f6659":"#2c2924";
      x.font=(isTag?"700 22px":"500 22px")+" 'Noto Sans SC',sans-serif";
      x.fillText(ln.slice(0,50),68+ox,y);
      x.restore();
    });
    if(p>0.75){
      const sp=Math.min(1,(p-0.75)/0.16);
      x.save(); x.translate(1148,596); x.scale(1.3-0.3*sp,1.3-0.3*sp); x.rotate(-0.08); x.globalAlpha=sp;
      x.strokeStyle="#a63a2b"; x.lineWidth=4; x.strokeRect(-44,-44,88,88);
      x.fillStyle="rgba(166,58,43,0.12)"; x.fillRect(-44,-44,88,88);
      x.fillStyle="#a63a2b"; x.font="700 28px serif"; x.textAlign="center"; x.fillText("铸成",0,10);
      x.restore();
    }
    if(p<1) requestAnimationFrame(draw); else rec.stop();
  }
  requestAnimationFrame(draw);
}
pfBuild();
""",
    ),
    "beat_canvas": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <button class="btn" id="bcPlayBtn" onclick="bcToggle()">▶ 播放声光</button>
    <button class="btn btn-ghost" onclick="bcPreset('lofi')">雨夜Lo-Fi</button>
    <button class="btn btn-ghost" onclick="bcPreset('cyber')">赛博霓虹</button>
    <button class="btn btn-ghost" onclick="bcPreset('zen')">古刹木鱼</button>
    <button class="btn btn-ghost" onclick="bcPreset('deep')">深海冥想</button>
    <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;margin-left:auto">
      <span>BPM</span>
      <input id="bcBpm" type="range" min="68" max="136" value="94" oninput="bcSetBpm(this.value)" style="width:96px"/>
      <strong id="bcBpmVal">94</strong>
    </label>
  </div>
  <canvas id="bcCv" width="840" height="360" style="width:100%;height:auto;border-radius:14px;display:block;border:1px solid rgba(201,169,106,0.34);background:#141816;margin-bottom:12px"></canvas>
  <div id="bcGrid" style="display:grid;gap:6px;margin-bottom:12px"></div>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" id="bcRecBtn" onclick="bcRecordVideo()">● 直出 6 秒有声视频</button>
    <button class="btn btn-ghost" onclick="bcExportPng()">直出封面 PNG</button>
    <button class="btn btn-ghost" onclick="bcToKinetic()">送去动态金句</button>
  </div>
  <p id="bcSt" class="muted" style="margin:8px 0 0;font-size:13px">点下方节拍格随时编曲，点击「播放声光」即听即看。</p>
  <div id="bcVidWrap" style="display:none;margin-top:12px">
    <video id="bcVid" controls loop playsinline style="width:100%;border-radius:12px;border:1px solid rgba(201,169,106,0.4)"></video>
    <div class="row" style="justify-content:flex-start;gap:8px;margin-top:8px">
      <a id="bcDl" class="btn" download="xuanji-beat-canvas.webm" style="text-decoration:none">下载有声视频 WebM</a>
    </div>
  </div>
</div>""",
        r"""const bcTracks = [
  { name:"底鼓", color:"#c9a96a", steps:[1,0,0,0,1,0,0,0] },
  { name:"军鼓", color:"#58a68e", steps:[0,0,1,0,0,0,1,0] },
  { name:"铜铃", color:"#e6d4a8", steps:[1,1,0,1,1,0,1,1] },
  { name:"颂钵", color:"#86b8a8", steps:[1,0,0,0,0,0,1,0] }
];
const bcPresets = {
  lofi:  { bpm:86,  name:"雨夜Lo-Fi", m:[[1,0,0,1,0,0,1,0],[0,0,1,0,0,0,1,0],[1,1,1,0,1,1,0,1],[1,0,0,0,0,1,0,0]] },
  cyber: { bpm:122, name:"赛博霓虹",  m:[[1,0,1,0,1,0,1,0],[0,0,1,0,0,1,1,0],[1,1,1,1,1,1,1,1],[0,1,0,0,1,0,0,1]] },
  zen:   { bpm:74,  name:"古刹木鱼",  m:[[1,0,0,0,1,0,0,0],[0,0,0,1,0,0,0,0],[0,1,0,0,0,1,0,1],[1,0,0,0,0,0,1,0]] },
  deep:  { bpm:80,  name:"深海冥想",  m:[[1,0,0,0,0,0,1,0],[0,0,0,0,1,0,0,0],[0,0,1,0,0,0,1,0],[1,0,1,0,0,1,0,0]] }
};
let bcCtx=null, bcAnalyser=null, bcDest=null, bcTimer=null, bcPlaying=false, bcStep=-1, bcBpm=86, bcModeName="雨夜Lo-Fi", bcPulse=0, bcRecObj=null, bcUrl=null;
function bcEnsureAudio(){
  if(bcCtx){ if(bcCtx.state==="suspended") bcCtx.resume(); return; }
  const AC=window.AudioContext||window.webkitAudioContext;
  bcCtx=new AC();
  bcAnalyser=bcCtx.createAnalyser(); bcAnalyser.fftSize=128;
  bcDest=bcCtx.createMediaStreamDestination();
  const master=bcCtx.createGain(); master.gain.value=0.78;
  master.connect(bcAnalyser);
  bcAnalyser.connect(bcCtx.destination);
  bcAnalyser.connect(bcDest);
  bcCtx._master=master;
}
function bcTrigger(ti, now){
  const m=bcCtx._master;
  if(ti===0){
    const o=bcCtx.createOscillator(), g=bcCtx.createGain();
    o.type="sine"; o.frequency.setValueAtTime(142, now); o.frequency.exponentialRampToValueAtTime(42, now+0.16);
    g.gain.setValueAtTime(0.62, now); g.gain.exponentialRampToValueAtTime(0.001, now+0.24);
    o.connect(g); g.connect(m); o.start(now); o.stop(now+0.25);
  }else if(ti===1){
    const len=Math.floor(bcCtx.sampleRate*0.14), buf=bcCtx.createBuffer(1,len,bcCtx.sampleRate), d=buf.getChannelData(0);
    for(let i=0;i<len;i++) d[i]=(Math.random()*2-1)*Math.exp(-i/(len*0.32));
    const src=bcCtx.createBufferSource(), f=bcCtx.createBiquadFilter(), g=bcCtx.createGain();
    src.buffer=buf; f.type="bandpass"; f.frequency.value=1650; g.gain.setValueAtTime(0.38, now); g.gain.exponentialRampToValueAtTime(0.001, now+0.14);
    src.connect(f); f.connect(g); g.connect(m); src.start(now);
  }else if(ti===2){
    const o=bcCtx.createOscillator(), g=bcCtx.createGain();
    o.type="triangle"; o.frequency.setValueAtTime(4600, now); o.frequency.exponentialRampToValueAtTime(2200, now+0.05);
    g.gain.setValueAtTime(0.14, now); g.gain.exponentialRampToValueAtTime(0.001, now+0.06);
    o.connect(g); g.connect(m); o.start(now); o.stop(now+0.07);
  }else{
    const freqs=[261.6, 392.0, 523.25], f=freqs[bcStep%freqs.length];
    const o=bcCtx.createOscillator(), g=bcCtx.createGain();
    o.type="sine"; o.frequency.setValueAtTime(f, now);
    g.gain.setValueAtTime(0.22, now); g.gain.exponentialRampToValueAtTime(0.001, now+0.78);
    o.connect(g); g.connect(m); o.start(now); o.stop(now+0.8);
  }
}
function bcRenderGrid(){
  const root=document.getElementById("bcGrid"); root.innerHTML="";
  bcTracks.forEach((tr, ti)=>{
    const row=document.createElement("div");
    row.style.cssText="display:grid;grid-template-columns:46px repeat(8,1fr);gap:6px;align-items:center";
    const lbl=document.createElement("span"); lbl.textContent=tr.name; lbl.style.cssText="font-size:12px;font-weight:700;opacity:0.85";
    row.appendChild(lbl);
    tr.steps.forEach((on, si)=>{
      const b=document.createElement("button");
      b.type="button"; b.dataset.ti=ti; b.dataset.si=si;
      const cur=(bcPlaying && bcStep===si);
      b.style.cssText=`height:30px;border-radius:8px;cursor:pointer;transition:transform .1s,background .12s;border:1px solid ${cur?"#f0d79b":"rgba(63,102,89,0.34)"};background:${on?tr.color:"rgba(63,102,89,0.09)"};opacity:${on?0.95:0.65};transform:${cur?"scale(1.06)":"scale(1)"}`;
      b.onclick=()=>{ tr.steps[si]=tr.steps[si]?0:1; bcRenderGrid(); };
      row.appendChild(b);
    });
    root.appendChild(row);
  });
}
function bcTick(){
  bcStep=(bcStep+1)%8;
  bcEnsureAudio();
  const now=bcCtx.currentTime;
  let hits=0;
  bcTracks.forEach((tr, ti)=>{ if(tr.steps[bcStep]){ bcTrigger(ti, now); hits++; } });
  if(hits>0) bcPulse=Math.min(1, bcPulse+0.35*hits);
  bcRenderGrid();
}
function bcToggle(){
  if(bcPlaying){
    bcPlaying=false; clearInterval(bcTimer); bcTimer=null; bcStep=-1;
    document.getElementById("bcPlayBtn").textContent="▶ 播放声光";
    bcRenderGrid(); return;
  }
  bcEnsureAudio(); bcPlaying=true;
  document.getElementById("bcPlayBtn").textContent="❚❚ 暂停";
  bcTick();
  bcTimer=setInterval(bcTick, Math.round((60000/bcBpm)/2));
}
function bcSetBpm(v){
  bcBpm=Number(v)||90; document.getElementById("bcBpmVal").textContent=String(bcBpm);
  if(bcPlaying){ clearInterval(bcTimer); bcTimer=setInterval(bcTick, Math.round((60000/bcBpm)/2)); }
}
function bcPreset(k){
  const p=bcPresets[k]; if(!p) return;
  bcModeName=p.name; bcBpm=p.bpm;
  document.getElementById("bcBpm").value=String(p.bpm); document.getElementById("bcBpmVal").textContent=String(p.bpm);
  bcTracks.forEach((tr, i)=>{ tr.steps=[...p.m[i]]; });
  bcRenderGrid();
  document.getElementById("bcSt").textContent=`已切至「${p.name}」(${p.bpm} BPM)，随时可播放或直出有声视频。`;
  if(bcPlaying){ clearInterval(bcTimer); bcTimer=setInterval(bcTick, Math.round((60000/bcBpm)/2)); }
}
function bcDraw(){
  const cv=document.getElementById("bcCv"); if(!cv) return;
  const x=cv.getContext("2d"), w=cv.width, h=cv.height, cx=w/2, cy=h/2, t=performance.now()*0.001;
  bcPulse*=0.91;
  const bg=x.createRadialGradient(cx,cy,20,cx,cy,w*0.58);
  bg.addColorStop(0,"#1f2d27"); bg.addColorStop(0.55,"#151c19"); bg.addColorStop(1,"#0d110f");
  x.fillStyle=bg; x.fillRect(0,0,w,h);
  // Subtle astrolabe rings
  x.strokeStyle="rgba(201,169,106,0.18)"; x.lineWidth=1.2;
  [68,108,144].forEach((r, idx)=>{
    x.beginPath(); x.arc(cx,cy,r+bcPulse*(idx===1?12:5),0,Math.PI*2); x.stroke();
  });
  // Frequency spectrum rays
  const bins=new Uint8Array(48);
  if(bcAnalyser && bcPlaying) bcAnalyser.getByteFrequencyData(bins);
  else for(let i=0;i<48;i++) bins[i]=24+Math.round(18*Math.sin(t*2.4+i*0.42));
  for(let i=0;i<48;i++){
    const ang=(i/48)*Math.PI*2 + t*0.25;
    const amp=(bins[i]/255)*72 + bcPulse*16;
    const r0=72, r1=r0+12+amp;
    x.strokeStyle=i%3===0?"rgba(217,188,122,0.88)":"rgba(88,166,142,0.78)";
    x.lineWidth=3.2; x.lineCap="round";
    x.beginPath(); x.moveTo(cx+Math.cos(ang)*r0, cy+Math.sin(ang)*r0); x.lineTo(cx+Math.cos(ang)*r1, cy+Math.sin(ang)*r1); x.stroke();
  }
  // 8-step orbit dots
  for(let s=0;s<8;s++){
    const ang=(s/8)*Math.PI*2 - Math.PI/2;
    const active=(s===bcStep);
    x.beginPath(); x.arc(cx+Math.cos(ang)*144, cy+Math.sin(ang)*144, active?8:4.5, 0, Math.PI*2);
    x.fillStyle=active?"#f4dfa6":"rgba(201,169,106,0.42)"; x.fill();
  }
  // Center jade core
  const core=x.createRadialGradient(cx,cy,4,cx,cy,46+bcPulse*10);
  core.addColorStop(0,"rgba(240,215,155,0.92)"); core.addColorStop(0.55,"rgba(63,102,89,0.85)"); core.addColorStop(1,"rgba(20,24,22,0)");
  x.fillStyle=core; x.beginPath(); x.arc(cx,cy,46+bcPulse*10,0,Math.PI*2); x.fill();
  x.fillStyle="#f6efe2"; x.font="700 18px 'Noto Serif SC',serif"; x.textAlign="center";
  x.fillText("璇玑音画", cx, cy+6);
  x.textAlign="left"; x.fillStyle="rgba(244,236,220,0.76)"; x.font="600 13px sans-serif";
  x.fillText(`${bcModeName} · ${bcBpm} BPM`, 22, 30);
  x.textAlign="right"; x.fillStyle="rgba(217,188,122,0.84)";
  x.fillText(bcPlaying?"LIVE SYNTH":"READY", w-22, 30);
  requestAnimationFrame(bcDraw);
}
function bcRecordVideo(){
  const st=document.getElementById("bcSt"), btn=document.getElementById("bcRecBtn");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前环境不支持录制视频，已为您切换为直出封面 PNG。"; bcExportPng(); return; }
  bcEnsureAudio();
  if(!bcPlaying) bcToggle();
  const cv=document.getElementById("bcCv");
  const vStream=cv.captureStream(30);
  const mixed=new MediaStream([...vStream.getVideoTracks(), ...bcDest.stream.getAudioTracks()]);
  const chunks=[];
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  try{ bcRecObj=new MediaRecorder(mixed, { mimeType:mime }); }catch{ bcRecObj=new MediaRecorder(mixed); }
  bcRecObj.ondataavailable=(e)=>{ if(e.data && e.data.size>0) chunks.push(e.data); };
  bcRecObj.onstop=()=>{
    const blob=new Blob(chunks, { type:"video/webm" });
    if(bcUrl) URL.revokeObjectURL(bcUrl);
    bcUrl=URL.createObjectURL(blob);
    const vid=document.getElementById("bcVid"), dl=document.getElementById("bcDl");
    vid.src=bcUrl; dl.href=bcUrl;
    document.getElementById("bcVidWrap").style.display="block";
    btn.disabled=false; btn.textContent="● 再录 6 秒有声视频";
    st.textContent=`✓ 已直出 ${(blob.size/1024).toFixed(0)} KB 有声短视频，下方可直接回放或保存！`;
  };
  btn.disabled=true; btn.textContent="● 录制中 (6秒)…";
  st.textContent="正在同步录制 60fps 青黛声谱与实时原声…";
  bcRecObj.start();
  setTimeout(()=>{ if(bcRecObj && bcRecObj.state==="recording") bcRecObj.stop(); }, 6000);
}
function bcExportPng(){
  const cv=document.getElementById("bcCv"), a=document.createElement("a");
  a.download="xuanji-beat-cover.png"; a.href=cv.toDataURL("image/png"); a.click();
  document.getElementById("bcSt").textContent="✓ 已直出音画节拍封面 PNG";
}
function bcToKinetic(){ __museOpenTool("kinetic_card"); }
bcPreset("lofi");
requestAnimationFrame(bcDraw);
""",
    ),
    "kinetic_card": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:6px;flex-wrap:wrap;margin-bottom:10px">
    <button class="btn btn-ghost" onclick="kcPick(0)">少即是多</button>
    <button class="btn btn-ghost" onclick="kcPick(1)">深夜破局</button>
    <button class="btn btn-ghost" onclick="kcPick(2)">港片余韵</button>
    <button class="btn btn-ghost" onclick="kcPick(3)">极客信条</button>
    <button class="btn btn-ghost" onclick="kcPick(4)">静水流深</button>
  </div>
  <textarea id="kcText" rows="2" style="width:100%;margin-bottom:8px" oninput="kcReplay()">真正的好工具，从不让人思考说明书，一按就见光。</textarea>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <input id="kcSub" value="璇玑 · 器物手记" style="flex:1;min-width:140px" oninput="kcReplay()"/>
    <select id="kcSkin" onchange="kcReplay()" style="padding:8px 10px;border-radius:10px">
      <option value="paper">宣纸墨韵</option>
      <option value="celadon" selected>宋瓷青黛</option>
      <option value="hk">港风胶片</option>
      <option value="gold">墨玉鎏金</option>
    </select>
    <select id="kcRatio" onchange="kcSetRatio()" style="padding:8px 10px;border-radius:10px">
      <option value="16:9" selected>16:9 影院横屏</option>
      <option value="3:4">3:4 竖屏海报</option>
    </select>
  </div>
  <canvas id="kcCv" width="840" height="472" style="width:100%;max-height:460px;object-fit:contain;border-radius:14px;display:block;border:1px solid rgba(201,169,106,0.34);margin-bottom:12px"></canvas>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" onclick="kcReplay(true)">▶ 重演并听声</button>
    <button class="btn" id="kcRecBtn" onclick="kcRecord()">● 直出 5 秒有声视频</button>
    <button class="btn btn-ghost" onclick="kcExportPng()">直出剧照 PNG</button>
    <button class="btn btn-ghost" onclick="kcToDeal()">送去成交海报</button>
  </div>
  <p id="kcSt" class="muted" style="margin:8px 0 0;font-size:13px">实时 60fps 影院逐字动效，支持直出有声 WebM 视频发圈或做封面。</p>
  <div id="kcVidWrap" style="display:none;margin-top:12px">
    <video id="kcVid" controls loop playsinline style="width:100%;max-height:360px;border-radius:12px;border:1px solid rgba(201,169,106,0.4)"></video>
    <div class="row" style="justify-content:flex-start;gap:8px;margin-top:8px">
      <a id="kcDl" class="btn" download="xuanji-kinetic-quote.webm" style="text-decoration:none">下载有声动效视频 WebM</a>
    </div>
  </div>
</div>""",
        r"""const kcQuotes=[
  ["真正的好工具，从不让人思考说明书，一按就见光。","璇玑 · 器物手记"],
  ["把复杂留给代码，把呼吸感与从容留给屏幕前的人。","凌晨三点 · 破局录"],
  ["做人最紧要系有团火，慢唔紧要，唔好熄。","九龙胶片 · 2.39:1"],
  ["本地算力握在自己手里，才是数字时代真正的自由。","极客工坊 · 本地优先"],
  ["静水流深，不争喧哗，作品会替你开口。","宋瓷青黛 · 器物志"]
];
const kcSkins={
  paper:   { bg1:"#f7f3eb", bg2:"#ebe2d0", ink:"#231f1a", accent:"#9e3b2e", gold:"#a9874c", bar:"rgba(35,31,26,0.12)" },
  celadon: { bg1:"#1b2924", bg2:"#111916", ink:"#f6efe2", accent:"#c9a96a", gold:"#76b5a0", bar:"rgba(201,169,106,0.22)" },
  hk:      { bg1:"#142420", bg2:"#0b1210", ink:"#f7e7b8", accent:"#d46b44", gold:"#e5b968", bar:"rgba(229,185,104,0.22)" },
  gold:    { bg1:"#171614", bg2:"#0d0c0b", ink:"#f8ebd0", accent:"#c9a96a", gold:"#e4c788", bar:"rgba(228,199,136,0.22)" }
};
let kcStart=performance.now(), kcCtx=null, kcDest=null, kcUrl=null;
function kcAudio(withChime){
  if(!withChime) return;
  try{
    const AC=window.AudioContext||window.webkitAudioContext;
    if(!kcCtx){ kcCtx=new AC(); kcDest=kcCtx.createMediaStreamDestination(); }
    if(kcCtx.state==="suspended") kcCtx.resume();
    const now=kcCtx.currentTime;
    [261.63, 329.63, 392.0, 523.25].forEach((f,i)=>{
      const o=kcCtx.createOscillator(), g=kcCtx.createGain();
      o.type=i%2===0?"sine":"triangle"; o.frequency.setValueAtTime(f, now+i*0.18);
      g.gain.setValueAtTime(0.0001, now+i*0.18);
      g.gain.linearRampToValueAtTime(0.11/(i*0.3+1), now+i*0.18+0.25);
      g.gain.exponentialRampToValueAtTime(0.0008, now+4.4);
      o.connect(g); g.connect(kcCtx.destination); g.connect(kcDest);
      o.start(now+i*0.18); o.stop(now+4.6);
    });
  }catch{}
}
function kcPick(i){
  const q=kcQuotes[i]; if(!q) return;
  document.getElementById("kcText").value=q[0];
  document.getElementById("kcSub").value=q[1];
  kcReplay(true);
}
function kcSetRatio(){
  const cv=document.getElementById("kcCv"), r=document.getElementById("kcRatio").value;
  if(r==="3:4"){ cv.width=630; cv.height=840; } else { cv.width=840; cv.height=472; }
  kcReplay(false);
}
function kcReplay(sound){ kcStart=performance.now(); if(sound) kcAudio(true); }
function kcWrap(ctx, text, maxW){
  const lines=[]; let cur="";
  for(const ch of text){
    if(ch==="\n"){ lines.push(cur); cur=""; continue; }
    if(ctx.measureText(cur+ch).width>maxW && cur){ lines.push(cur); cur=ch; }
    else cur+=ch;
  }
  if(cur) lines.push(cur);
  return lines;
}
function kcDraw(){
  const cv=document.getElementById("kcCv"); if(!cv) return;
  const x=cv.getContext("2d"), w=cv.width, h=cv.height;
  const skin=kcSkins[document.getElementById("kcSkin").value]||kcSkins.celadon;
  const elapsed=(performance.now()-kcStart)/1000;
  const g=x.createLinearGradient(0,0,w,h);
  g.addColorStop(0,skin.bg1); g.addColorStop(1,skin.bg2);
  x.fillStyle=g; x.fillRect(0,0,w,h);
  // Floating ambient light dust
  for(let i=0;i<18;i++){
    const px=((i*97 + elapsed*16*(i%3+1))%w), py=((i*71 + Math.sin(elapsed+i)*22 + h)%h);
    x.fillStyle=skin.gold; x.globalAlpha=0.14 + 0.1*Math.sin(elapsed*1.8+i);
    x.beginPath(); x.arc(px,py,(i%3)+1.2,0,Math.PI*2); x.fill();
  }
  x.globalAlpha=1;
  // Cinema frame border & sweep sheen
  const pad=28;
  x.strokeStyle=skin.bar; x.lineWidth=1.5; x.strokeRect(pad,pad,w-pad*2,h-pad*2);
  const sweep=((elapsed*0.28)%1.4 - 0.2)*w;
  const sg=x.createLinearGradient(sweep-120,0,sweep+120,h);
  sg.addColorStop(0,"rgba(255,255,255,0)"); sg.addColorStop(0.5,"rgba(217,188,122,0.09)"); sg.addColorStop(1,"rgba(255,255,255,0)");
  x.fillStyle=sg; x.fillRect(pad,pad,w-pad*2,h-pad*2);
  // Staggered kinetic typography
  const raw=(document.getElementById("kcText").value||"").trim()||"一按见光。";
  const sub=(document.getElementById("kcSub").value||"").trim()||"璇玑";
  const fontSize=w<700?34:36;
  x.font=`600 ${fontSize}px 'Noto Serif SC','Songti SC',serif`;
  const lines=kcWrap(x, raw, w-pad*4.6);
  const lineH=fontSize*1.58, startY=(h - lines.length*lineH)/2 + fontSize*0.75;
  let charIdx=0;
  lines.forEach((line, li)=>{
    const lineW=x.measureText(line).width;
    let cx=(w-lineW)/2;
    for(const ch of line){
      const cw=x.measureText(ch).width;
      const p=Math.max(0, Math.min(1, (elapsed - charIdx*0.075)/0.45));
      const ease=1-Math.pow(1-p, 3);
      x.save();
      x.globalAlpha=ease;
      x.fillStyle=skin.ink;
      x.fillText(ch, cx, startY + li*lineH + (1-ease)*18);
      x.restore();
      cx+=cw; charIdx++;
    }
  });
  // Subtitle & crimson seal drop-in
  const subAlpha=Math.max(0, Math.min(1, (elapsed-1.6)/0.7));
  x.save(); x.globalAlpha=subAlpha*0.82;
  x.fillStyle=skin.accent; x.font="600 15px sans-serif"; x.textAlign="center";
  x.fillText("—  "+sub+"  —", w/2, h-pad-34);
  if(elapsed>2.2){
    const sp=Math.min(1,(elapsed-2.2)/0.35), sc=1.4-0.4*sp;
    x.translate(w-pad-46, h-pad-46); x.scale(sc,sc); x.globalAlpha=sp*0.92;
    x.strokeStyle="#a63429"; x.lineWidth=2.4; x.strokeRect(-18,-18,36,36);
    x.fillStyle="#a63429"; x.font="700 13px 'Noto Serif SC',serif"; x.fillText("璇玑",0,5);
  }
  x.restore();
  requestAnimationFrame(kcDraw);
}
function kcRecord(){
  const st=document.getElementById("kcSt"), btn=document.getElementById("kcRecBtn");
  if(typeof MediaRecorder==="undefined"){ st.textContent="当前环境不支持录制视频，已直出剧照 PNG。"; kcExportPng(); return; }
  kcReplay(true);
  const cv=document.getElementById("kcCv");
  const tracks=[...cv.captureStream(30).getVideoTracks()];
  if(kcDest) tracks.push(...kcDest.stream.getAudioTracks());
  const chunks=[];
  let rec;
  try{ rec=new MediaRecorder(new MediaStream(tracks), { mimeType:"video/webm;codecs=vp9,opus" }); }
  catch{ rec=new MediaRecorder(new MediaStream(tracks)); }
  rec.ondataavailable=(e)=>{ if(e.data && e.data.size>0) chunks.push(e.data); };
  rec.onstop=()=>{
    const blob=new Blob(chunks, { type:"video/webm" });
    if(kcUrl) URL.revokeObjectURL(kcUrl);
    kcUrl=URL.createObjectURL(blob);
    document.getElementById("kcVid").src=kcUrl;
    document.getElementById("kcDl").href=kcUrl;
    document.getElementById("kcVidWrap").style.display="block";
    btn.disabled=false; btn.textContent="● 再录 5 秒有声视频";
    st.textContent=`✓ 已直出 ${(blob.size/1024).toFixed(0)} KB 有声影院动效视频，可直接播放保存！`;
  };
  btn.disabled=true; btn.textContent="● 录制中 (5秒)…";
  st.textContent="正在录制逐字入画动效与五声音阶和弦原声…";
  rec.start();
  setTimeout(()=>{ if(rec.state==="recording") rec.stop(); }, 5000);
}
function kcExportPng(){
  const cv=document.getElementById("kcCv"), a=document.createElement("a");
  a.download="xuanji-kinetic-card.png"; a.href=cv.toDataURL("image/png"); a.click();
  document.getElementById("kcSt").textContent="✓ 已直出影院剧照 PNG";
}
function kcToDeal(){
  __museToDealCard({ title: document.getElementById("kcSub").value||"璇玑金句", offer: document.getElementById("kcText").value||"" });
  document.getElementById("kcSt").textContent="✓ 已顺流送入成交海报";
}
requestAnimationFrame(kcDraw);
""",
    ),
    "zen_pulse": (
        """<div class="card">
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-bottom:10px">
    <button class="btn" id="zpBtn" onclick="zpToggle()">▶ 开始声光共振</button>
    <button class="btn btn-ghost" onclick="zpMode('sleep')">4-7-8 助眠</button>
    <button class="btn btn-ghost" onclick="zpMode('box')">4-4-4-4 专注</button>
    <button class="btn btn-ghost" onclick="zpMode('calm')">5-5 静心</button>
    <span id="zpMeta" class="muted" style="margin-left:auto;font-size:13px">已完成 0 轮呼吸</span>
  </div>
  <canvas id="zpCv" width="840" height="380" style="width:100%;height:auto;border-radius:14px;display:block;border:1px solid rgba(201,169,106,0.34);background:#121916;margin-bottom:12px"></canvas>
  <div class="row" style="justify-content:flex-start;gap:8px;flex-wrap:wrap">
    <button class="btn" id="zpRecBtn" onclick="zpRecVideo()">录 8 秒呼吸引导</button>
    <button class="btn btn-ghost" onclick="zpExportCard()">落印静心卡 PNG</button>
    <button class="btn btn-ghost" onclick="zpToSound()">切去声景台</button>
  </div>
  <p id="zpSt" class="muted" style="margin:8px 0 0;font-size:13px">戴上耳机效果更佳：吸气时潮汐升起、转段时颂钵轻鸣，可直出 8 秒引导短片。</p>
  <div id="zpVidBox" style="margin-top:8px"></div>
</div>""",
        r"""const zpModes={
  sleep:{ name:"4-7-8 助眠", seq:[["深吸气",4,1],["静屏息",7,1],["缓呼气",8,0]] },
  box:  { name:"4-4-4-4 专注", seq:[["吸气",4,1],["屏息",4,1],["呼气",4,0],["止息",4,0]] },
  calm: { name:"5-5 静心", seq:[["慢吸气",5,1],["长呼气",5,0]] }
};
let zpCur="sleep", zpOn=false, zpPhase=0, zpT0=performance.now(), zpCycles=0;
let zpCtx=null, zpDest=null, zpFilter=null, zpNoiseGain=null, zpDroneGain=null;
function zpAudioStart(){
  const AC=window.AudioContext||window.webkitAudioContext;
  if(!zpCtx){
    zpCtx=new AC();
    zpDest=zpCtx.createMediaStreamDestination();
    // 6Hz binaural theta drone (174Hz L / 180Hz R)
    const oL=zpCtx.createOscillator(), oR=zpCtx.createOscillator();
    const pL=zpCtx.createStereoPanner?zpCtx.createStereoPanner():null, pR=zpCtx.createStereoPanner?zpCtx.createStereoPanner():null;
    zpDroneGain=zpCtx.createGain(); zpDroneGain.gain.value=0.055;
    oL.type="sine"; oR.type="sine"; oL.frequency.value=174; oR.frequency.value=180;
    if(pL&&pR){ pL.pan.value=-0.7; pR.pan.value=0.7; oL.connect(pL); pL.connect(zpDroneGain); oR.connect(pR); pR.connect(zpDroneGain); }
    else { oL.connect(zpDroneGain); oR.connect(zpDroneGain); }
    zpDroneGain.connect(zpCtx.destination); zpDroneGain.connect(zpDest); oL.start(); oR.start();
    // Tidal pink-ish noise
    const len=zpCtx.sampleRate*3, buf=zpCtx.createBuffer(1,len,zpCtx.sampleRate), d=buf.getChannelData(0);
    let b0=0,b1=0,b2=0;
    for(let i=0;i<len;i++){ const w=Math.random()*2-1; b0=0.997*b0+w*0.029; b1=0.985*b1+w*0.032; b2=0.95*b2+w*0.048; d[i]=(b0+b1+b2)*0.45; }
    const src=zpCtx.createBufferSource(); src.buffer=buf; src.loop=true;
    zpFilter=zpCtx.createBiquadFilter(); zpFilter.type="lowpass"; zpFilter.frequency.value=320;
    zpNoiseGain=zpCtx.createGain(); zpNoiseGain.gain.value=0.06;
    src.connect(zpFilter); zpFilter.connect(zpNoiseGain); zpNoiseGain.connect(zpCtx.destination); zpNoiseGain.connect(zpDest); src.start();
  }
  if(zpCtx.state==="suspended") zpCtx.resume();
  zpBowl();
}
function zpBowl(){
  if(!zpCtx) return;
  const now=zpCtx.currentTime;
  [288, 576, 864].forEach((f,i)=>{
    const o=zpCtx.createOscillator(), g=zpCtx.createGain();
    o.type="sine"; o.frequency.setValueAtTime(f, now);
    g.gain.setValueAtTime(0.06/(i+1), now); g.gain.exponentialRampToValueAtTime(0.0005, now+2.2/(i*0.4+1));
    o.connect(g); g.connect(zpCtx.destination); if(zpDest) g.connect(zpDest); o.start(now); o.stop(now+2.3);
  });
}
function zpMode(k){
  zpCur=k; zpPhase=0; zpT0=performance.now();
  document.getElementById("zpSt").textContent=`已切至「${zpModes[k].name}」，点击开始同步声光呼吸。`;
  if(zpOn) zpBowl();
}
function zpToggle(){
  zpOn=!zpOn;
  document.getElementById("zpBtn").textContent=zpOn?"❚❚ 暂停共振":"▶ 开始声光共振";
  if(zpOn){ zpT0=performance.now(); zpAudioStart(); }
  else if(zpCtx){ zpCtx.suspend(); }
}
function zpDraw(){
  const cv=document.getElementById("zpCv"); if(!cv) return;
  const x=cv.getContext("2d"), w=cv.width, h=cv.height, cx=w/2, cy=h/2, now=performance.now();
  const mode=zpModes[zpCur], seg=mode.seq[zpPhase];
  const dur=seg[1];
  let prog=0;
  if(zpOn){
    const dt=(now-zpT0)/1000;
    if(dt>=dur){
      zpPhase=(zpPhase+1)%mode.seq.length; zpT0=now;
      if(zpPhase===0){ zpCycles++; document.getElementById("zpMeta").textContent=`已完成 ${zpCycles} 轮呼吸`; }
      zpBowl();
    }
    prog=Math.min(1, ((now-zpT0)/1000)/mode.seq[zpPhase][1]);
  }
  const curSeg=mode.seq[zpPhase];
  const label=curSeg[0], target=curSeg[2];
  const prevTarget=mode.seq[(zpPhase+mode.seq.length-1)%mode.seq.length][2];
  const breath=zpOn ? (prevTarget===target ? target : prevTarget+(target-prevTarget)*(0.5-0.5*Math.cos(prog*Math.PI))) : (0.5+0.25*Math.sin(now*0.0012));
  if(zpOn && zpFilter && zpNoiseGain){
    zpFilter.frequency.setTargetAtTime(220+breath*620, zpCtx.currentTime, 0.08);
    zpNoiseGain.gain.setTargetAtTime(0.04+breath*0.09, zpCtx.currentTime, 0.08);
  }
  const bg=x.createRadialGradient(cx,cy,18,cx,cy,w*0.56);
  bg.addColorStop(0,"#1f3029"); bg.addColorStop(0.55,"#131b18"); bg.addColorStop(1,"#0c100e");
  x.fillStyle=bg; x.fillRect(0,0,w,h);
  // Concentric jade & amber breathing ripples
  for(let r=4;r>=1;r--){
    const rad=44 + r*24 + breath*44;
    x.beginPath(); x.arc(cx,cy,rad,0,Math.PI*2);
    x.strokeStyle=r%2===0?`rgba(201,169,106,${0.12+breath*0.26})`:`rgba(88,166,142,${0.16+breath*0.32})`;
    x.lineWidth=r===1?2.6:1.4; x.stroke();
  }
  const coreR=48+breath*42;
  const cg=x.createRadialGradient(cx,cy,6,cx,cy,coreR);
  cg.addColorStop(0,"rgba(244,223,166,0.92)"); cg.addColorStop(0.52,"rgba(63,102,89,0.78)"); cg.addColorStop(1,"rgba(18,25,22,0)");
  x.fillStyle=cg; x.beginPath(); x.arc(cx,cy,coreR,0,Math.PI*2); x.fill();
  x.textAlign="center"; x.fillStyle="#faf5ea"; x.font="700 24px 'Noto Serif SC',serif";
  x.fillText(zpOn?label:"准备静心", cx, cy-4);
  const rem=zpOn?Math.max(1, Math.ceil(curSeg[1]-((now-zpT0)/1000))):curSeg[1];
  x.fillStyle="rgba(244,223,166,0.88)"; x.font="600 15px sans-serif";
  x.fillText(zpOn?`${rem}s · ${mode.name}`:`${mode.name} · 点上方开始`, cx, cy+26);
  requestAnimationFrame(zpDraw);
}
function zpExportCard(){
  const c=document.createElement("canvas"); c.width=840; c.height=520; const x=c.getContext("2d");
  x.fillStyle="#f6f3ed"; x.fillRect(0,0,840,520);
  x.strokeStyle="#d6cbb8"; x.lineWidth=3; x.strokeRect(26,26,788,468);
  x.fillStyle="#3f6659"; x.font="700 20px sans-serif"; x.fillText("璇玑 · 声光静心印记卡", 56, 78);
  x.fillStyle="#24211c"; x.font="600 34px 'Noto Serif SC',serif";
  x.fillText(`已完成 ${zpCycles} 轮「${zpModes[zpCur].name}」`, 56, 178);
  x.fillStyle="#6b6052"; x.font="500 20px 'Noto Serif SC',serif";
  x.fillText("吸气如潮起，呼气如云散，心稳则事成。", 56, 242);
  x.fillStyle="#a9874c"; x.font="600 15px sans-serif";
  x.fillText(new Date().toLocaleString("zh-CN"), 56, 444);
  x.strokeStyle="#a63429"; x.lineWidth=2.6; x.strokeRect(710,398,58,58);
  x.fillStyle="#a63429"; x.font="700 18px 'Noto Serif SC',serif"; x.fillText("静心", 721, 434);
  const a=document.createElement("a"); a.download="xuanji-zen-pulse-card.png"; a.href=c.toDataURL("image/png"); a.click();
  document.getElementById("zpSt").textContent="✓ 已落印直出静心印记卡 PNG";
}
function zpRecVideo(){
  const btn=document.getElementById("zpRecBtn"), st=document.getElementById("zpSt"), box=document.getElementById("zpVidBox");
  const cv=document.getElementById("zpCv");
  if(!cv.captureStream || typeof MediaRecorder==="undefined"){ st.textContent="当前浏览器不支持录屏，请使用落印静心卡"; return; }
  if(!zpOn) zpToggle(); else zpBowl();
  btn.disabled=true; btn.textContent="录制中 8s..."; st.textContent="正在录制 8 秒双耳声光呼吸引导短片...";
  const tracks=[...cv.captureStream(30).getVideoTracks(), ...(zpDest?zpDest.stream.getAudioTracks():[])];
  const stream=new MediaStream(tracks);
  const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
  const rec=new MediaRecorder(stream,{mimeType:mime}); const chunks=[];
  rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
  rec.onstop=()=>{
    const blob=new Blob(chunks,{type:"video/webm"}), url=URL.createObjectURL(blob);
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;border-radius:12px;border:1px solid rgba(201,169,106,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-zen-pulse.webm">下载 8 秒呼吸引导 (.webm)</a></div>`;
    btn.disabled=false; btn.textContent="录 8 秒呼吸引导"; st.textContent="✓ 8 秒呼吸引导短片已就绪，可直接回看或下载";
  };
  rec.start();
  setTimeout(()=>{ if(rec.state==="recording") rec.stop(); }, 8000);
}
function zpToSound(){ __museOpenTool("soundscape_mix"); }
requestAnimationFrame(zpDraw);
""",
    ),
}


QUICK_TOOL_META.update(WORKBENCH_META)
_BODY_MAP.update(WORKBENCH_BODY_MAP)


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
        f"{body_html}</div><script>" + """function __museCopyFallback(t){try{const ta=document.createElement("textarea");ta.value=t;ta.style.position="fixed";ta.style.opacity="0";document.body.appendChild(ta);ta.select();const ok=document.execCommand("copy");ta.remove();return ok;}catch{return false;}}function __museCopy(text){const t=String(text??"");if(!t)return Promise.resolve(false);try{if(navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(t).then(()=>true).catch(()=>__museCopyFallback(t));}catch{}return Promise.resolve(__museCopyFallback(t));}function __museToDealCard(p){try{window.parent?.postMessage({type:"muse-send-to-deal-card",payload:p||{}},"*");}catch{}}function __museOpenTool(slug){try{window.parent?.postMessage({type:"muse-open-quick-tool",slug:String(slug||"")},"*");}catch{}}""" + f"{script_js}</script></body></html>"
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
