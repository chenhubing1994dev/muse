"""Four offline interactive festival, relationship & dopamine artifact studios for 神奇的按钮.

Zero dry spreadsheets or watermarks. Every button produces a real, shareable,
interactive product (Canvas scratch-off, spinning wheel, 1080x1440 PNG poster,
interactive confetti envelope, 3D flip cards, SVG radar portrait).
"""
from __future__ import annotations

WORKBENCH_META: dict[str, dict[str, str]] = {
    "gift_card_studio": {
        "title": "送礼神卡",
        "kicker": "节日 · 关系 · 惊喜",
        "subtitle": "过节、纪念日、生日、道歉或感谢：直接做好高清贺卡图片、可拆信封小网页和防踩雷送礼转盘。",
        "default_theme": "social_pop",
        "copy_text": "给你准备了一张专属惊喜卡，点开就能拆信封看隐藏彩蛋。",
    },
    "date_night_wheel": {
        "title": "约会神策",
        "kicker": "男女 · 破冰 · 升温",
        "subtitle": "不知道今晚去哪、聊什么？转一下定去哪玩，翻牌聊真心话，存好路线卡直接发给 TA。",
        "default_theme": "social_pop",
        "copy_text": "今晚安排好了，别再纠结吃啥去哪，直接按这张路线卡走！",
    },
    "fest_redpacket_game": {
        "title": "节日炸场",
        "kicker": "过节 · 聚会 · 爽感",
        "subtitle": "冷场终结者：真实手刮涂层红包刮刮乐 + 丝滑物理聚会转盘，支持自定义奖池并导出发给 TA 或群里直接玩。",
        "default_theme": "social_pop",
        "copy_text": "来刮一张节日幸运卡，看看今晚谁手气最旺！",
    },
    "destiny_soul_card": {
        "title": "人格高光卡",
        "kicker": "自我探索 · 炫耀海报",
        "subtitle": "5 道直觉小测试生成你的专属雷达图和朋友圈海报，还能顺手摇一支今日好签。",
        "default_theme": "calm_warm",
        "copy_text": "刚测出我的灵魂高光卡，五维雷达图和签诗太准了。",
    },
}

# ── 1. 送礼神卡 ──────────────────────────────────────────────────────────
_GIFT_CARD_HTML = r"""
<style>
.gc-tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.gc-tab{padding:7px 13px;border-radius:999px;border:1px solid var(--hair);background:var(--card);color:var(--ink);font-size:12.5px;font-weight:700;cursor:pointer}
.gc-tab.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.gc-grid{display:grid;grid-template-columns:minmax(250px,1fr) minmax(280px,1.15fr);gap:14px}
@media(max-width:740px){.gc-grid{grid-template-columns:1fr}}
.gc-cv{width:100%;max-width:390px;border-radius:16px;border:1px solid var(--hair);box-shadow:var(--shadow);display:block;margin:0 auto}
.gc-sw{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}
.gc-dot{width:24px;height:24px;border-radius:999px;border:2px solid #fff;cursor:pointer;box-shadow:0 0 0 1px var(--hair)}
.gc-dot.on{box-shadow:0 0 0 2px var(--ink)}
.gc-gift-box{background:var(--panel);border:1px solid var(--hair);border-radius:14px;padding:14px;margin-top:12px}
.gc-pick{font-size:18px;font-weight:800;color:var(--accent-hi);margin:6px 0}
</style>

<div class="gc-tabs" id="gcScenes">
  <button type="button" class="gc-tab on" data-s="love">男女心动/纪念日</button>
  <button type="button" class="gc-tab" data-s="fest">节日祝福（春节/圣诞）</button>
  <button type="button" class="gc-tab" data-s="bday">生日惊喜</button>
  <button type="button" class="gc-tab" data-s="sorry">哄人/道歉求和</button>
  <button type="button" class="gc-tab" data-s="thanks">感谢贵人/长辈</button>
</div>

<div class="gc-grid">
  <div class="card">
    <strong style="font-size:15px">定制专属贺卡 &amp; 互动信封</strong>
    <label class="muted">送给谁</label>
    <input type="text" id="gcTo" value="亲爱的你">
    <label class="muted">卡片大标题</label>
    <input type="text" id="gcHead" value="和你在一起的每一天都算数">
    <label class="muted">隐藏彩蛋（对方拆信封才看得到）</label>
    <textarea id="gcBody" rows="3">今晚别做饭了，我订好了你最爱的那家店，顺便把欠你很久的小愿望一起兑现。</textarea>
    <div class="row">
      <div style="flex:1"><label class="muted">落款</label><input type="text" id="gcFrom" value="一直站在你这边的人" style="width:100%"></div>
      <div style="flex:1"><label class="muted">日期</label><input type="text" id="gcDate" value="2026-12-23" style="width:100%"></div>
    </div>
    <div class="gc-sw">
      <span class="muted">卡面氛围：</span>
      <button type="button" class="gc-dot on" data-st="rose" style="background:linear-gradient(135deg,#fb7185,#be123c)" title="樱粉晚霞"></button>
      <button type="button" class="gc-dot" data-st="redgold" style="background:linear-gradient(135deg,#dc2626,#b45309)" title="朱砂红金"></button>
      <button type="button" class="gc-dot" data-st="champagne" style="background:linear-gradient(135deg,#f5efe6,#b08968)" title="清透香槟"></button>
      <button type="button" class="gc-dot" data-st="night" style="background:linear-gradient(135deg,#1e293b,#4f46e5)" title="微醺夜色"></button>
    </div>
    <div class="row" style="margin-top:6px;flex-wrap:wrap">
      <button type="button" class="btn" id="gcVidBtn">录 4 秒火漆礼卡片</button>
      <button type="button" class="btn btn-ghost" id="gcDlPng">保存贺卡</button>
      <button type="button" class="btn btn-ghost" id="gcDlHtml">存信封页</button>
    </div>
    <div id="gcVidBox" style="margin-top:8px"></div>

    <div class="gc-gift-box">
      <strong style="font-size:14px">防踩雷送礼转盘</strong>
      <div class="row" style="margin-top:8px">
        <select id="gcWho">
          <option value="gf">女友/老婆</option>
          <option value="bf">男友/老公</option>
          <option value="parents">爸妈/长辈</option>
          <option value="friend">死党/同事</option>
        </select>
        <select id="gcBud">
          <option value="low">¥150 以内</option>
          <option value="mid" selected>¥150 - ¥500</option>
          <option value="high">¥500 以上</option>
        </select>
        <button type="button" class="btn" style="padding:7px 14px;font-size:12.5px" id="gcSpin">帮我抽一个</button>
      </div>
      <div class="gc-pick" id="gcPick">点「帮我抽一个」秒出不踩雷方案</div>
      <div class="muted" id="gcPickWhy"></div>
    </div>
  </div>

  <div class="card" style="justify-content:center">
    <strong style="font-size:14px;margin-bottom:8px">高清竖版预览（1080 × 1440 可直发朋友圈）</strong>
    <canvas id="gcCv" class="gc-cv" width="1080" height="1440"></canvas>
  </div>
</div>
"""

_GIFT_CARD_JS = r"""
(function(){
  const SCENES={
    love:{to:"亲爱的你",head:"和你在一起的每一天都算数",body:"今晚别做饭了，我订好了你最爱的那家店，顺便把欠你很久的小愿望一起兑现。",from:"一直站在你这边的人",st:"rose"},
    fest:{to:"最珍视的家人与朋友",head:"岁末平安喜乐，万事皆可期",body:"愿你新的一年吃得香、睡得稳、钱包鼓鼓，所有奔赴都有回响，所有心愿都顺遂。",from:"真心祝福你的我",st:"redgold"},
    bday:{to:"今天的寿星",head:"生日快乐，愿你自由且热烈",body:"又长大一岁，不用事事周全，只管先把自己宠开心。你想要的，都会慢慢来到你身边。",from:"准备了小惊喜的人",st:"champagne"},
    sorry:{to:"还在生气的你",head:"这次确实是我做得不够好",body:"我认真复盘了刚才的事，没有借口。给你准备了道歉小礼物，等你消气了随时来找我兑现。",from:"诚恳认错的我",st:"night"},
    thanks:{to:"值得敬佩的您",head:"谢谢这一路上的提点与关照",body:"很多关键时刻多亏有您托底指路，这份心意不重，只愿您健康顺心、万事舒展。",from:"心怀感激的晚辈",st:"champagne"}
  };
  const STYLES={
    rose:{bg1:"#fff1f2",bg2:"#fecdd3",ink:"#4c0519",acc:"#e11d48",card:"#ffffff",sub:"#881337"},
    redgold:{bg1:"#991b1b",bg2:"#450a0a",ink:"#fef3c7",acc:"#f59e0b",card:"rgba(255,251,235,0.10)",sub:"#fde68a"},
    champagne:{bg1:"#faf6f0",bg2:"#e7d8c5",ink:"#2d241c",acc:"#b45309",card:"#fffdf9",sub:"#6b5846"},
    night:{bg1:"#0f172a",bg2:"#312e81",ink:"#f8fafc",acc:"#fbbf24",card:"rgba(255,255,255,0.08)",sub:"#cbd5e1"}
  };
  const GIFTS={
    gf:{low:["定制姓名香薰蜡烛","高颜值保温吸管杯","手写心意券（洗碗+按摩+看电影）"],mid:["小众香水礼盒","珍珠/细链日常首饰","双人私房菜+拍立得相片"],high:["吹风机/美容仪","周末短途温泉民宿","轻奢包袋/真丝睡衣"]},
    bf:{low:["质感磁吸卡包","精品挂耳咖啡礼盒","金属桌面解压陀螺"],mid:["机械键盘/无线鼠标","运动降噪耳机","简约双肩包"],high:["智能手表","品质露营/球鞋","双人自驾短途旅行"]},
    parents:{low:["软糯纯棉居家袜礼盒","养生花茶/陈皮礼盒","大字清晰体检备忘本"],mid:["颈椎/腰部热敷按摩仪","智能足浴桶","体检加项卡"],high:["舒适软底健步鞋+羽绒背心","高端体检套餐","带爸妈去周边舒心住两晚"]},
    friend:{low:["有梗盲盒/解压摆件","网红烘焙伴手礼","精品茶叶/咖啡"],mid:["复古蓝牙音箱","露营折叠椅","双人餐饮/密室兑票"],high:["微醺威士忌/礼酒","高品质床上四件套","机票/酒店心意基金"]}
  };
  const $=id=>document.getElementById(id);
  let curSt="rose";
  const cv=$("gcCv"), ctx=cv.getContext("2d");
  function wrap(text, x, y, maxW, lh){
    let line="", yy=y;
    for(const ch of text){
      const test=line+ch;
      if(ctx.measureText(test).width>maxW && line){ ctx.fillText(line,x,yy); line=ch; yy+=lh; }
      else line=test;
    }
    if(line) ctx.fillText(line,x,yy);
    return yy+lh;
  }
  function draw(){
    const s=STYLES[curSt]||STYLES.rose;
    const g=ctx.createLinearGradient(0,0,1080,1440);
    g.addColorStop(0,s.bg1); g.addColorStop(1,s.bg2);
    ctx.fillStyle=g; ctx.fillRect(0,0,1080,1440);
    ctx.save(); ctx.strokeStyle=s.acc; ctx.globalAlpha=0.22; ctx.lineWidth=4;
    ctx.beginPath(); ctx.arc(920,160,220,0,Math.PI*2); ctx.stroke();
    ctx.beginPath(); ctx.arc(140,1280,180,0,Math.PI*2); ctx.stroke();
    ctx.restore();
    ctx.fillStyle=s.card; ctx.strokeStyle=s.acc; ctx.lineWidth=3;
    ctx.beginPath(); ctx.roundRect(76,96,928,1248,40); ctx.fill(); ctx.stroke();
    ctx.fillStyle=s.acc; ctx.font="700 30px -apple-system,'PingFang SC',sans-serif";
    ctx.fillText("FOR · "+($("gcTo").value||"你"), 148, 224);
    ctx.fillStyle=s.ink; ctx.font="800 66px -apple-system,'PingFang SC',sans-serif";
    let ny=wrap($("gcHead").value||"愿你一切顺遂", 148, 360, 780, 92);
    ctx.fillStyle=s.acc; ctx.fillRect(148, ny+20, 140, 8);
    ctx.fillStyle=s.sub; ctx.font="500 40px -apple-system,'PingFang SC',sans-serif";
    wrap($("gcBody").value||"", 148, ny+110, 780, 68);
    ctx.fillStyle=s.ink; ctx.font="700 34px -apple-system,'PingFang SC',sans-serif";
    ctx.fillText("— "+($("gcFrom").value||""), 148, 1180);
    ctx.fillStyle=s.sub; ctx.font="500 28px -apple-system,'PingFang SC',sans-serif";
    ctx.fillText($("gcDate").value||"", 148, 1236);
  }
  function setSt(st){
    curSt=st;
    document.querySelectorAll(".gc-dot").forEach(d=>d.classList.toggle("on",d.dataset.st===st));
    draw();
  }
  document.querySelectorAll("#gcScenes .gc-tab").forEach(b=>b.onclick=()=>{
    document.querySelectorAll("#gcScenes .gc-tab").forEach(x=>x.classList.remove("on"));
    b.classList.add("on");
    const sc=SCENES[b.dataset.s]; if(!sc) return;
    $("gcTo").value=sc.to; $("gcHead").value=sc.head; $("gcBody").value=sc.body; $("gcFrom").value=sc.from;
    setSt(sc.st);
  });
  document.querySelectorAll(".gc-dot").forEach(d=>d.onclick=()=>setSt(d.dataset.st));
  ["gcTo","gcHead","gcBody","gcFrom","gcDate"].forEach(id=>$(id).oninput=draw);
  $("gcDlPng").onclick=()=>{
    const a=document.createElement("a"); a.href=cv.toDataURL("image/png"); a.download="surprise-card.png"; a.click();
  };
  $("gcVidBtn").onclick=async ()=>{
    const btn=$("gcVidBtn"), box=$("gcVidBox");
    if(typeof MediaRecorder==="undefined"){ $("gcDlPng").click(); return; }
    btn.disabled=true; btn.textContent="录制中 4s…";
    const s=STYLES[curSt]||STYLES.rose;
    const to=$("gcTo").value||"你", head=$("gcHead").value||"愿你一切顺遂", body=$("gcBody").value||"", fr=$("gcFrom").value||"";
    const vc=document.createElement("canvas"); vc.width=1280; vc.height=720; const x=vc.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
    if(ac&&dest){
      const now=ac.currentTime;
      [523.25,659.25,783.99,1046.5].forEach((f,i)=>{
        const t0=now+0.25+i*0.72;
        const o=ac.createOscillator(), g=ac.createGain();
        o.type="sine"; o.frequency.setValueAtTime(f,t0);
        g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.085,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.58);
        o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.62);
      });
    }
    const stream=vc.captureStream(30);
    if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
    const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
    const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
    rec.onstop=()=>{
      const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
      box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:320px;border-radius:12px;border:1px solid rgba(201,169,106,0.45)"></video>`+
        `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-gift-card-clip.webm" style="text-decoration:none">下载火漆礼卡短片 WebM</a></div>`;
      btn.disabled=false; btn.textContent="录 4 秒火漆礼卡片";
      if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
    };
    rec.start();
    const dur=4000, tStart=performance.now();
    function frame(now){
      const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,3);
      x.fillStyle="#f6f1e7"; x.fillRect(0,0,1280,720);
      x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
      x.fillStyle="#fffdf9"; x.fillRect(108,86,1064,548);
      x.strokeStyle="#3f6659"; x.lineWidth=2; x.strokeRect(108,86,1064,548);
      x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("TO · "+to,164,158);
      x.save(); x.globalAlpha=Math.min(1,p*2.4);
      x.fillStyle="#24211c"; x.font="700 48px 'Noto Serif SC',serif"; x.fillText(head.slice(0,20),164,244+(1-ease)*24);
      x.restore();
      x.fillStyle="#c9a96a"; x.fillRect(164,274,160*ease,5);
      const bp=Math.max(0,Math.min(1,(p-0.25)/0.35));
      if(bp>0){
        x.save(); x.globalAlpha=bp; x.fillStyle="#524a3f"; x.font="500 28px 'Noto Sans SC',sans-serif";
        x.fillText(body.slice(0,30),164,344); x.fillText(body.slice(30,60),164,394);
        x.fillStyle="#3f6659"; x.font="700 24px 'Noto Sans SC',sans-serif"; x.fillText("— "+fr,164,562);
        x.restore();
      }
      if(p>0.68){
        const sp=Math.min(1,(p-0.68)/0.18);
        x.save(); x.translate(1042,516); x.scale(1.35-0.35*sp,1.35-0.35*sp); x.globalAlpha=sp;
        x.beginPath(); x.arc(0,0,54,0,Math.PI*2); x.fillStyle="#a63a2b"; x.fill();
        x.strokeStyle="#f4e6d2"; x.lineWidth=3; x.beginPath(); x.arc(0,0,44,0,Math.PI*2); x.stroke();
        x.fillStyle="#f6f1e7"; x.font="700 26px serif"; x.textAlign="center"; x.fillText("心意",0,10);
        x.restore();
      }
      if(p<1) requestAnimationFrame(frame); else rec.stop();
    }
    requestAnimationFrame(frame);
  };
  $("gcDlHtml").onclick=()=>{
    const s=STYLES[curSt]||STYLES.rose;
    const to=$("gcTo").value, head=$("gcHead").value, body=$("gcBody").value, fr=$("gcFrom").value, dt=$("gcDate").value;
    const out=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>给 ${to} 的惊喜信封</title><style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;background:linear-gradient(135deg,${s.bg1},${s.bg2});font-family:-apple-system,"PingFang SC",sans-serif;color:${s.ink}}.env{max-width:460px;width:100%;background:${curSt==='redgold'||curSt==='night'?'rgba(15,23,42,.55)':'#fff'};border:2px solid ${s.acc};border-radius:24px;padding:34px 28px;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.15)}.btn{background:${s.acc};color:#fff;border:0;border-radius:999px;padding:12px 26px;font-size:16px;font-weight:700;cursor:pointer;margin-top:16px}#msg{display:none;margin-top:20px;line-height:1.7;text-align:left;border-top:1px dashed ${s.acc};padding-top:18px}</style></head><body><div class="env"><div style="font-size:13px;letter-spacing:.12em;color:${s.acc};font-weight:700">TO · ${to}</div><h1 style="margin:12px 0">${head}</h1><button class="btn" id="openBtn">点我拆开信封</button><div id="msg"><p>${body}</p><p style="text-align:right;font-weight:700">— ${fr}<br><span style="font-size:12px;opacity:.7">${dt}</span></p></div></div><script>document.getElementById("openBtn").onclick=function(){this.style.display="none";document.getElementById("msg").style.display="block";for(let i=0;i<28;i++){const d=document.createElement("div");d.style.cssText="position:fixed;top:-10px;left:"+Math.random()*100+"vw;width:10px;height:10px;border-radius:2px;background:"+["#f43f5e","#f59e0b","#10b981","#3b82f6"][i%4]+";transition:transform 2.2s ease,opacity 2.2s ease;z-index:99";document.body.appendChild(d);setTimeout(()=>{d.style.transform="translateY(105vh) rotate("+(Math.random()*720)+"deg)";d.style.opacity="0"},20);setTimeout(()=>d.remove(),2300);}};<\/script></body></html>`;
    const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([out],{type:"text/html;charset=utf-8"})); a.download="surprise-envelope.html"; a.click();
  };
  $("gcSpin").onclick=()=>{
    const list=(GIFTS[$("gcWho").value]||{})[$("gcBud").value]||["心意礼盒"];
    const pick=list[Math.floor(Math.random()*list.length)];
    $("gcPick").textContent="推荐："+pick;
    $("gcPickWhy").textContent="点上面的「保存贺卡」即可导出，仪式感直接拉满。";
  };
  draw();
})();
"""

# ── 2. 约会神策 ──────────────────────────────────────────────────────────
_DATE_WHEEL_HTML = r"""
<style>
.dw-grid{display:grid;grid-template-columns:minmax(260px,1fr) minmax(280px,1.15fr);gap:14px}
@media(max-width:740px){.dw-grid{grid-template-columns:1fr}}
.dw-wheel-wrap{position:relative;width:270px;height:270px;margin:10px auto}
.dw-ptr{position:absolute;top:-10px;left:50%;transform:translateX(-50%);width:0;height:0;border-left:12px solid transparent;border-right:12px solid transparent;border-top:20px solid var(--accent);z-index:5}
#dwWheel{width:270px;height:270px;transition:transform 3.2s cubic-bezier(.15,.85,.2,1)}
.dw-flip-card{perspective:900px;height:170px;cursor:pointer;margin-top:10px}
.dw-flip-inner{position:relative;width:100%;height:100%;transition:transform .55s;transform-style:preserve-3d}
.dw-flip-card.flipped .dw-flip-inner{transform:rotateY(180deg)}
.dw-face{position:absolute;inset:0;backface-visibility:hidden;border-radius:16px;padding:18px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;border:1px solid var(--hair);box-shadow:var(--shadow)}
.dw-front{background:linear-gradient(135deg,var(--accent),var(--accent-hi));color:#fff;font-weight:800;font-size:18px}
.dw-back{background:var(--card);color:var(--ink);transform:rotateY(180deg);font-size:16px;font-weight:700;line-height:1.55}
.dw-plan{background:var(--panel);border:1px solid var(--hair);border-radius:14px;padding:14px;margin-top:10px;font-size:13.5px;line-height:1.7}
</style>

<div class="dw-grid">
  <div class="card">
    <strong style="font-size:15px">约会命运转盘（点一下真转）</strong>
    <div class="row" style="margin-top:6px">
      <select id="dwStage">
        <option value="crush">刚认识 / 暧昧升温</option>
        <option value="love">热恋期 / 纪念日</option>
        <option value="old">老夫老妻 / 找回火花</option>
        <option value="bro">闺蜜 / 死党聚会</option>
      </select>
      <button type="button" class="btn" id="dwSpinBtn">转一下</button>
    </div>
    <div class="dw-wheel-wrap">
      <div class="dw-ptr"></div>
      <canvas id="dwWheel" width="320" height="320"></canvas>
    </div>
    <div class="dw-plan" id="dwResult">点「转一下」，帮你拍板今晚怎么玩，还能导出路线卡发给 TA。</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
      <button type="button" class="btn btn-ghost" id="dwExportPng">存路线卡</button>
      <button type="button" class="btn btn-ghost" id="dwVidBtn">录 4 秒约会路线片</button>
    </div>
    <div id="dwVidBox" style="margin-top:10px"></div>
  </div>

  <div class="card">
    <strong style="font-size:15px">双人破冰 · 3D 翻牌真心话</strong>
    <span class="muted">氛围冷场时点一下翻牌，挑一档直接开玩</span>
    <div class="row" style="margin-top:6px">
      <select id="dwDeck">
        <option value="sweet">微甜暧昧</option>
        <option value="deep">走心升温</option>
        <option value="fun">爆笑整活</option>
      </select>
      <button type="button" class="btn" id="dwNextCard">换一张新牌</button>
    </div>
    <div class="dw-flip-card" id="dwFlip">
      <div class="dw-flip-inner">
        <div class="dw-face dw-front">点我翻开今晚的悄悄话</div>
        <div class="dw-face dw-back" id="dwCardText">第一眼看到我时，你心里真实在想什么？</div>
      </div>
    </div>
    <div class="dw-plan" style="margin-top:14px">
      <strong>不冷场万能节奏</strong><br>
      1. 开场前 15 分钟：先聊环境/美食，别查户口。<br>
      2. 中场高潮：掏出上面的翻牌卡互问 3 轮。<br>
      3. 结尾钩子：分别前顺口埋下“下次带你去那家店”的伏笔。
    </div>
    <canvas id="dwPoster" width="760" height="520" style="display:none"></canvas>
  </div>
</div>
"""

_DATE_WHEEL_JS = r"""
(function(){
  const PLANS={
    crush:["日落江边散步","小众书店盲挑","猫咖/狗咖互动","夜市边走边吃","手作香薰/陶艺","微醺清吧拼桌"],
    love:["私房菜+天台吹风","双人沉浸展","复刻初遇路线","居家烛光电影","凌晨开车看日出","双人SPA放松"],
    old:["关手机约会2小时","换新城市短途住","一起逛菜场做大餐","重新拍一组情侣照","KTV老歌回忆杀","公园野餐躺平"],
    bro:["剧本杀/密室冲刺","街头大排档撸串","电玩城抓娃娃","通宵桌游/麻将","深夜便利店干杯","城市骑行夜游"]
  };
  const COLORS=["#ef5b47","#f59e0b","#10b981","#3b82f6","#8b5cf6","#ec4899"];
  const CARDS={
    sweet:[
      "第一眼看到我时，你心里真实在想什么？",
      "如果现在给你一个不用解释的拥抱机会，你会怎么用？",
      "说说你觉得我今天最顺眼的一个细节。",
      "你最想和我一起完成的 3 件小事是什么？",
      "上次你偷偷心动，是因为哪一个瞬间？"
    ],
    deep:[
      "这几年里，哪一件事彻底改变了你看世界的方式？",
      "你最怕在亲密关系里遇到什么情况？",
      "如果你现在有绝对的安全感，你最想辞掉/改变什么？",
      "最近一次让你觉得“活着挺值”的时刻是什么？",
      "理想中的五年后，你希望身边过着怎样的日常？"
    ],
    fun:[
      "用 3 个表情或动作模仿你生气时的样子。",
      "讲一件你这辈子干过最社死、现在想起来还脚趾抠地的事。",
      "如果突然中了 500 万，你今晚第一笔钱怎么花？",
      "给对面的人起一个只能你们俩懂的专属外号。",
      "打开手机相册倒数第 10 张，敢不敢讲它背后的故事？"
    ]
  };
  const $=id=>document.getElementById(id);
  const wcv=$("dwWheel"), wctx=wcv.getContext("2d");
  let rot=0, curPick="日落江边散步";

  function drawWheel(){
    const list=PLANS[$("dwStage").value]||PLANS.crush;
    const n=list.length, r=154, cx=160, cy=160;
    wctx.clearRect(0,0,320,320);
    for(let i=0;i<n;i++){
      const a0=(i*2*Math.PI/n)-Math.PI/2, a1=((i+1)*2*Math.PI/n)-Math.PI/2;
      wctx.beginPath(); wctx.moveTo(cx,cy); wctx.arc(cx,cy,r,a0,a1); wctx.closePath();
      wctx.fillStyle=COLORS[i%COLORS.length]; wctx.fill();
      wctx.strokeStyle="#fff"; wctx.lineWidth=3; wctx.stroke();
      wctx.save(); wctx.translate(cx,cy); wctx.rotate((a0+a1)/2);
      wctx.fillStyle="#fff"; wctx.font="700 15px -apple-system,'PingFang SC',sans-serif";
      wctx.textAlign="right"; wctx.fillText(list[i], r-16, 6); wctx.restore();
    }
    wctx.beginPath(); wctx.arc(cx,cy,22,0,Math.PI*2); wctx.fillStyle="#fff"; wctx.fill();
  }
  $("dwStage").onchange=drawWheel;
  $("dwSpinBtn").onclick=()=>{
    const list=PLANS[$("dwStage").value]||PLANS.crush;
    const idx=Math.floor(Math.random()*list.length);
    const slice=360/list.length;
    const target=360*5 + (360 - idx*slice - slice/2);
    rot = rot + (target - (rot%360)) + 360*4;
    wcv.style.transform=`rotate(${rot}deg)`;
    curPick=list[idx];
    setTimeout(()=>{
      $("dwResult").innerHTML=`<strong>今晚就定这个：${curPick}</strong><br>节奏建议：18:30 碰面 → 轻松吃点 → ${curPick} → 21:00 翻 3 张真心话牌收尾。`;
    }, 3250);
  };
  $("dwFlip").onclick=()=>$("dwFlip").classList.toggle("flipped");
  $("dwNextCard").onclick=()=>{
    const list=CARDS[$("dwDeck").value]||CARDS.sweet;
    const txt=list[Math.floor(Math.random()*list.length)];
    $("dwFlip").classList.remove("flipped");
    setTimeout(()=>{ $("dwCardText").textContent=txt; $("dwFlip").classList.add("flipped"); }, 180);
  };
  $("dwExportPng").onclick=()=>{
    const cv=$("dwPoster"), ctx=cv.getContext("2d");
    const g=ctx.createLinearGradient(0,0,760,520); g.addColorStop(0,"#fff1f2"); g.addColorStop(1,"#ffedd5");
    ctx.fillStyle=g; ctx.fillRect(0,0,760,520);
    ctx.fillStyle="#ffffff"; ctx.strokeStyle="#ef5b47"; ctx.lineWidth=3;
    ctx.beginPath(); ctx.roundRect(36,36,688,448,26); ctx.fill(); ctx.stroke();
    ctx.fillStyle="#ef5b47"; ctx.font="700 22px sans-serif"; ctx.fillText("TONIGHT PLAN · 今晚约会拍板卡", 76, 102);
    ctx.fillStyle="#1f1b2e"; ctx.font="800 44px sans-serif"; ctx.fillText(curPick, 76, 182);
    ctx.fillStyle="#475569"; ctx.font="500 24px sans-serif";
    ctx.fillText("18:30 碰面开聊  →  轻松吃饭蓄能量", 76, 260);
    ctx.fillText("19:45 核心体验  →  "+curPick, 76, 310);
    ctx.fillText("21:00 彩蛋环节  →  翻 3 张真心话牌", 76, 360);
    ctx.fillStyle="#ef5b47"; ctx.font="600 20px sans-serif"; ctx.fillText("别纠结了，今晚就按这张卡走！", 76, 434);
    const a=document.createElement("a"); a.href=cv.toDataURL("image/png"); a.download="date-night-plan.png"; a.click();
  };
  $("dwVidBtn").onclick=async ()=>{
    const btn=$("dwVidBtn"),box=$("dwVidBox");
    if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
    btn.disabled=true;btn.textContent="录制中 4s...";
    const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
    const stream=cv.captureStream(30);
    let ac=null;
    try{
      ac=new (window.AudioContext||window.webkitAudioContext)();
      const dst=ac.createMediaStreamDestination();
      [261.63,329.63,392.0,493.88,587.33,783.99].forEach((f,i)=>{
        const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.15+i*0.52;
        o.type="triangle";o.frequency.value=f;
        g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.065,t+0.05);g.gain.exponentialRampToValueAtTime(0.001,t+1.0);
        o.connect(g);g.connect(dst);o.start(t);o.stop(t+1.05);
      });
      dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
    }catch{}
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2600000});
    const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const lines=["18:30 碰面开聊  →  轻松吃饭蓄能量","19:45 核心体验  →  "+curPick,"21:00 彩蛋环节  →  翻 3 张真心话牌"];
    const t0=performance.now();
    await new Promise(resolve=>{
      function frame(now){
        const el=(now-t0)/1000,p=Math.min(1,el/4.0);
        const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#f7f1e8");bg.addColorStop(1,"#efe2d2");
        ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="#c9a96a";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
        ctx.save();ctx.translate(230,360);
        ctx.strokeStyle="rgba(63,102,89,0.22)";ctx.lineWidth=10;ctx.beginPath();ctx.arc(0,0,132,0,Math.PI*2);ctx.stroke();
        ctx.strokeStyle="#c9a96a";ctx.lineWidth=6;ctx.beginPath();ctx.arc(0,0,132,-Math.PI/2,-Math.PI/2+Math.PI*2*p);ctx.stroke();
        ctx.rotate(el*1.1);
        ctx.strokeStyle="#3f6659";ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(0,-95);ctx.lineTo(0,95);ctx.stroke();
        ctx.fillStyle="#b64234";ctx.beginPath();ctx.arc(0,-95,9,0,Math.PI*2);ctx.fill();
        ctx.restore();
        ctx.fillStyle="#3f6659";ctx.font="700 22px serif";ctx.fillText("璇玑 · 今晚约会拍板路线",420,126);
        ctx.fillStyle="#2a221b";ctx.font="800 46px serif";ctx.fillText(curPick.slice(0,18),420,196);
        ctx.fillStyle="#c9a96a";ctx.fillRect(420,218,Math.min(720,el*620),3);
        lines.forEach((ln,i)=>{
          const st=0.6+i*0.65;
          if(el>st){
            ctx.globalAlpha=Math.min(1,(el-st)/0.4);
            ctx.fillStyle="rgba(63,102,89,0.08)";ctx.beginPath();ctx.roundRect(420,264+i*104,740,78,14);ctx.fill();
            ctx.fillStyle="#2c261f";ctx.font="600 26px sans-serif";ctx.fillText(ln.slice(0,32),448,312+i*104);
          }
        });
        ctx.globalAlpha=1;
        ctx.fillStyle="#8a7452";ctx.font="500 20px sans-serif";ctx.fillText("别纠结了，今晚就按这条路线出发！",420,618);
        if(el>2.85){
          const sp=Math.min(1,(el-2.85)/0.25);
          ctx.save();ctx.translate(1108,582);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.12);
          ctx.strokeStyle="#b64234";ctx.lineWidth=4;ctx.strokeRect(-42,-42,84,84);
          ctx.fillStyle="#b64234";ctx.font="800 32px serif";ctx.textAlign="center";ctx.fillText("赴约",0,12);
          ctx.restore();ctx.textAlign="left";
        }
        if(p<1)requestAnimationFrame(frame);else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop();await done;if(ac)try{ac.close();}catch{}
    const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(169,135,76,0.4)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-date-plan-clip.webm">下载 4 秒约会片</a></div>`;
    btn.disabled=false;btn.textContent="录 4 秒约会路线片";
  };
  drawWheel();
})();
"""

# ── 3. 节日炸场 ──────────────────────────────────────────────────────────
_FEST_GAME_HTML = r"""
<style>
.fg-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0}
.fg-slot{position:relative;height:112px;border-radius:14px;overflow:hidden;border:2px solid #f59e0b;background:linear-gradient(135deg,#991b1b,#7f1d1d);box-shadow:var(--shadow);user-select:none}
.fg-prize{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#fef3c7;font-weight:800;font-size:17px;padding:10px;text-align:center}
.fg-prize small{font-size:11.5px;font-weight:500;opacity:.85;margin-top:4px}
.fg-mask{position:absolute;inset:0;width:100%;height:100%;cursor:crosshair;touch-action:none}
</style>

<div class="card">
  <div class="row">
    <div>
      <strong style="font-size:16px">手刮涂层 · 节日幸运刮刮乐红包墙</strong>
      <div class="muted">真的能用鼠标/手指刮开银色涂层！改下面奖池再点「重置」，或导出独立网页发给 TA / 群里玩。</div>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      <button type="button" class="btn btn-ghost" id="fgRevealAll">全部刮开</button>
      <button type="button" class="btn" id="fgReset">重新洗牌</button>
      <button type="button" class="btn btn-ghost" id="frVidBtn">录 4 秒开奖红金片</button>
      <button type="button" class="btn btn-ghost" id="fgExport">存互动页</button>
    </div>
  </div>
  <div class="fg-grid" id="fgWall"></div>
  <div id="frVidBox" style="margin-top:10px"></div>
</div>

<div class="card" style="margin-top:14px">
  <strong style="font-size:15px">自定义你的奖池（每行一个，想放浪漫券/免洗碗券/现金红包都行）</strong>
  <textarea id="fgPrizes" rows="4" style="width:100%">现金红包 ¥88.88
免洗碗/做饭特权 1 次
请你喝大杯想喝的奶茶
无条件答应一个小愿望
今晚电影+夜宵全包
隐藏大奖：神秘惊喜一份</textarea>
  <div class="row" style="margin-top:6px">
    <span class="muted">预设主题：</span>
    <div style="display:flex;gap:6px;flex-wrap:wrap">
      <button type="button" class="btn btn-ghost" style="padding:5px 10px;font-size:12px" data-fgp="love">情侣甜蜜券</button>
      <button type="button" class="btn btn-ghost" style="padding:5px 10px;font-size:12px" data-fgp="fest">过年/节日红包</button>
      <button type="button" class="btn btn-ghost" style="padding:5px 10px;font-size:12px" data-fgp="party">聚会整活惩奖</button>
    </div>
  </div>
</div>
"""

_FEST_GAME_JS = r"""
(function(){
  const PRESETS={
    love:"无条件亲亲抱抱 1 分钟\n今晚电影我选片我请客\n周末双人约会大餐\n免做家务金牌券 1 张\n随时召唤专属按摩 20 分钟\n隐藏大奖：清空你一个购物车",
    fest:"开门红红包 ¥66.66\n大吉大利 ¥88.88\n暴富幸运金 ¥18.88\n新年第一杯奶茶我包了\n压岁小彩蛋 ¥52.00\n头奖：新年锦鲤大红包 ¥168",
    party:"真挚夸奖右边的人30秒\n清唱副歌最拿手的一句\n在群里发个拼手气红包\n讲一个今年最爽的高光时刻\n免喝/免罚金牌一次\n全场一起为你鼓掌欢呼"
  };
  const $=id=>document.getElementById(id);
  function burst(){
    for(let i=0;i<22;i++){
      const d=document.createElement("div");
      d.style.cssText=`position:fixed;top:-10px;left:${Math.random()*100}vw;width:9px;height:9px;border-radius:2px;background:${["#f43f5e","#f59e0b","#10b981","#3b82f6"][i%4]};transition:transform 1.8s ease,opacity 1.8s ease;z-index:999`;
      document.body.appendChild(d);
      setTimeout(()=>{d.style.transform=`translateY(105vh) rotate(${Math.random()*720}deg)`;d.style.opacity="0"},20);
      setTimeout(()=>d.remove(),1900);
    }
  }
  function buildWall(){
    const lines=($("fgPrizes").value||"").split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
    const pool=[];
    for(let i=0;i<6;i++) pool.push(lines[i%lines.length]||"好运加倍");
    pool.sort(()=>Math.random()-0.5);
    const wall=$("fgWall");
    wall.innerHTML="";
    pool.forEach((txt,idx)=>{
      const slot=document.createElement("div");
      slot.className="fg-slot";
      slot.innerHTML=`<div class="fg-prize">${txt}<small>第 ${idx+1} 号幸运格</small></div><canvas class="fg-mask" width="260" height="120"></canvas>`;
      wall.appendChild(slot);
      const cv=slot.querySelector("canvas"), ctx=cv.getContext("2d");
      const g=ctx.createLinearGradient(0,0,260,120); g.addColorStop(0,"#cbd5e1"); g.addColorStop(0.5,"#e2e8f0"); g.addColorStop(1,"#94a3b8");
      ctx.fillStyle=g; ctx.fillRect(0,0,260,120);
      ctx.fillStyle="#475569"; ctx.font="700 18px sans-serif"; ctx.textAlign="center";
      ctx.fillText("按住这里刮开好运", 130, 66);
      let down=false, done=false;
      const scratch=e=>{
        if(!down||done) return;
        const rect=cv.getBoundingClientRect();
        const cx=(e.touches?e.touches[0].clientX:e.clientX)-rect.left;
        const cy=(e.touches?e.touches[0].clientY:e.clientY)-rect.top;
        const x=cx*(cv.width/rect.width), y=cy*(cv.height/rect.height);
        ctx.globalCompositeOperation="destination-out";
        ctx.beginPath(); ctx.arc(x,y,24,0,Math.PI*2); ctx.fill();
        if(!done && Math.random()<0.08){
          const px=ctx.getImageData(0,0,260,120).data; let clear=0;
          for(let i=3;i<px.length;i+=16) if(px[i]===0) clear++;
          if(clear/(px.length/16)>0.42){ done=true; cv.style.opacity="0"; burst(); }
        }
      };
      cv.addEventListener("pointerdown",e=>{down=true;scratch(e);});
      window.addEventListener("pointerup",()=>down=false);
      cv.addEventListener("pointermove",scratch);
      cv.addEventListener("touchstart",e=>{down=true;scratch(e);},{passive:true});
      cv.addEventListener("touchmove",scratch,{passive:true});
      cv.addEventListener("touchend",()=>down=false);
    });
  }
  $("fgReset").onclick=buildWall;
  $("fgRevealAll").onclick=()=>{
    document.querySelectorAll(".fg-mask").forEach(c=>{c.style.transition="opacity .35s";c.style.opacity="0";});
    burst();
  };
  document.querySelectorAll("[data-fgp]").forEach(b=>b.onclick=()=>{
    $("fgPrizes").value=PRESETS[b.dataset.fgp]; buildWall();
  });
  $("fgExport").onclick=()=>{
    const list=JSON.stringify(($("fgPrizes").value||"").split(/\r?\n/).map(s=>s.trim()).filter(Boolean).slice(0,6));
    const out=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>节日幸运刮刮乐</title><style>body{margin:0;padding:24px 16px;background:#fff4ec;font-family:-apple-system,"PingFang SC",sans-serif;text-align:center}.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;max-width:640px;margin:20px auto}.s{position:relative;height:110px;border-radius:14px;overflow:hidden;border:2px solid #f59e0b;background:linear-gradient(135deg,#991b1b,#7f1d1d)}.p{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#fef3c7;font-weight:800;font-size:16px;padding:8px}canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none}</style></head><body><h1>送你一墙节日幸运刮刮乐</h1><p>用手指或鼠标刮开银色涂层</p><div class="g" id="g"></div><script>const pool=${list}.sort(()=>Math.random()-.5);pool.forEach(t=>{const s=document.createElement("div");s.className="s";s.innerHTML='<div class="p">'+t+'</div><canvas width="260" height="120"></canvas>';document.getElementById("g").appendChild(s);const c=s.querySelector("canvas"),x=c.getContext("2d");x.fillStyle="#cbd5e1";x.fillRect(0,0,260,120);x.fillStyle="#475569";x.font="700 18px sans-serif";x.textAlign="center";x.fillText("刮开好运",130,66);let d=false;const m=e=>{if(!d)return;const r=c.getBoundingClientRect(),p=e.touches?e.touches[0]:e;x.globalCompositeOperation="destination-out";x.beginPath();x.arc((p.clientX-r.left)*(260/r.width),(p.clientY-r.top)*(120/r.height),24,0,7);x.fill();};c.onpointerdown=e=>{d=true;m(e)};window.onpointerup=()=>d=false;c.onpointermove=m;c.ontouchstart=e=>{d=true;m(e)};c.ontouchmove=m;c.ontouchend=()=>d=false;});<\/script></body></html>`;
    const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([out],{type:"text/html;charset=utf-8"})); a.download="holiday-scratch-cards.html"; a.click();
  };
  $("frVidBtn").onclick=async ()=>{
    const btn=$("frVidBtn"),box=$("frVidBox");
    if(typeof MediaRecorder==="undefined"){box.innerHTML="<span class='muted'>当前浏览器不支持本地视频录制</span>";return;}
    const pool=($("fgPrizes").value||"").split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
    while(pool.length<6)pool.push("好运加倍");
    const items=pool.slice(0,6);
    btn.disabled=true;btn.textContent="录制中 4s...";
    const cv=document.createElement("canvas");cv.width=1280;cv.height=720;const ctx=cv.getContext("2d");
    const stream=cv.captureStream(30);
    let ac=null;
    try{
      ac=new (window.AudioContext||window.webkitAudioContext)();
      const dst=ac.createMediaStreamDestination();
      [261.63,329.63,392.0,523.25,659.25].forEach((f,i)=>{
        const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+0.2+i*0.55;
        o.type=i===4?"sine":"triangle";o.frequency.value=f;
        g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.08,t+0.03);g.gain.exponentialRampToValueAtTime(0.001,t+0.9);
        o.connect(g);g.connect(dst);o.start(t);o.stop(t+0.95);
      });
      dst.stream.getAudioTracks().forEach(t=>stream.addTrack(t));
    }catch{}
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":"video/webm";
    const rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:2800000});
    const chunks=[];rec.ondataavailable=e=>{if(e.data&&e.data.size>0)chunks.push(e.data);};
    const done=new Promise(r=>{rec.onstop=r;});
    rec.start();
    const sparks=Array.from({length:28},(_,i)=>({x:(i*197)%1280,y:(i*131)%720,r:2+(i%4),s:18+(i%24)}));
    const t0=performance.now();
    await new Promise(resolve=>{
      function frame(now){
        const el=(now-t0)/1000,p=Math.min(1,el/4.0);
        const bg=ctx.createLinearGradient(0,0,1280,720);bg.addColorStop(0,"#5c1a17");bg.addColorStop(1,"#340e0c");
        ctx.fillStyle=bg;ctx.fillRect(0,0,1280,720);
        ctx.strokeStyle="#d6b26e";ctx.lineWidth=3;ctx.strokeRect(42,42,1196,636);
        sparks.forEach(sp=>{
          const yy=(sp.y-el*sp.s+720)%720;
          ctx.fillStyle="rgba(214,178,110,0.45)";ctx.beginPath();ctx.arc(sp.x,yy,sp.r,0,Math.PI*2);ctx.fill();
        });
        ctx.fillStyle="#f3dfb6";ctx.font="800 38px serif";ctx.textAlign="center";
        ctx.fillText("璇玑 · 节日红金开奖墙",640,118);
        ctx.fillStyle="rgba(243,223,182,0.78)";ctx.font="500 20px sans-serif";
        ctx.fillText("依次揭晓 6 份好运彩蛋 · 直接发给 TA 或群里炸场",640,156);
        items.forEach((txt,idx)=>{
          const col=idx%3,row=Math.floor(idx/3);
          const x=92+col*372,y=204+row*186,openAt=0.35+idx*0.42;
          const opened=el>=openAt;
          ctx.fillStyle=opened?"#f6f1e7":"rgba(214,178,110,0.16)";
          ctx.strokeStyle="#d6b26e";ctx.lineWidth=2.5;
          ctx.beginPath();ctx.roundRect(x,y,352,158,18);ctx.fill();ctx.stroke();
          ctx.fillStyle=opened?"#7f1d1d":"#f3dfb6";
          ctx.font=opened?"800 24px serif":"700 22px serif";
          ctx.fillText(opened?txt.slice(0,13):"✦ 待揭晓 ✦",x+176,y+88);
        });
        if(el>2.95){
          const sp=Math.min(1,(el-2.95)/0.25);
          ctx.save();ctx.translate(1126,600);ctx.scale(1.35-0.35*sp,1.35-0.35*sp);ctx.rotate(-0.1);
          ctx.fillStyle="#d6b26e";ctx.beginPath();ctx.roundRect(-44,-44,88,88,12);ctx.fill();
          ctx.fillStyle="#5c1a17";ctx.font="800 34px serif";ctx.fillText("大吉",0,12);
          ctx.restore();
        }
        ctx.textAlign="left";
        if(p<1)requestAnimationFrame(frame);else resolve();
      }
      requestAnimationFrame(frame);
    });
    rec.stop();await done;if(ac)try{ac.close();}catch{}
    const url=URL.createObjectURL(new Blob(chunks,{type:mime}));
    box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-width:640px;border-radius:14px;border:1px solid rgba(214,178,110,0.55)"></video><div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-festival-prize-clip.webm">下载 4 秒开奖片</a></div>`;
    btn.disabled=false;btn.textContent="录 4 秒开奖红金片";
  };
  buildWall();
})();
"""

# ── 4. 人格高光卡 ────────────────────────────────────────────────────────
_SOUL_CARD_HTML = r"""
<style>
.sc-grid{display:grid;grid-template-columns:minmax(260px,1fr) minmax(290px,1.15fr);gap:14px}
@media(max-width:740px){.sc-grid{grid-template-columns:1fr}}
.sc-q{border-bottom:1px dashed var(--hair);padding:10px 0}
.sc-q strong{display:block;font-size:13.5px;margin-bottom:6px}
.sc-opt{display:flex;gap:8px;flex-wrap:wrap}
.sc-btn{padding:6px 12px;border-radius:999px;border:1px solid var(--hair);background:var(--panel);color:var(--ink);font-size:12.5px;cursor:pointer;font-weight:600}
.sc-btn.on{background:var(--accent);color:#fff;border-color:var(--accent)}
.sc-cv{width:100%;max-width:390px;border-radius:16px;border:1px solid var(--hair);box-shadow:var(--shadow);display:block;margin:0 auto}
.sc-lot{background:var(--panel);border:1px solid var(--hair);border-radius:12px;padding:12px;margin-top:12px;text-align:center}
</style>

<div class="sc-grid">
  <div class="card">
    <strong style="font-size:15px">5 秒直觉测出你的高光灵魂原型</strong>
    <label class="muted">海报昵称</label>
    <input type="text" id="scName" value="我">
    <div id="scQs"></div>
    <div class="row" style="margin-top:12px;flex-wrap:wrap">
      <button type="button" class="btn" id="scVidBtn">录 4 秒人格高光片</button>
      <button type="button" class="btn btn-ghost" id="scDl">保存海报</button>
    </div>
    <div id="scVidBox" style="margin-top:8px"></div>

    <div class="sc-lot">
      <strong style="font-size:14px">今日好运摇签筒</strong>
      <div id="scLotTxt" style="margin:8px 0;font-weight:700;color:var(--accent-hi)">点下面摇一摇，抽今日上上签</div>
      <button type="button" class="btn btn-ghost" style="padding:6px 14px;font-size:12.5px" id="scShake">摇一支签</button>
    </div>
  </div>

  <div class="card" style="justify-content:center">
    <strong style="font-size:14px;margin-bottom:8px">专属五维雷达海报（1080 × 1440）</strong>
    <canvas id="scCv" class="sc-cv" width="1080" height="1440"></canvas>
  </div>
</div>
"""

_SOUL_CARD_JS = r"""
(function(){
  const QS=[
    {t:"1. 突然多出一天完全自由的假期：",a:"在家拉窗帘躺平充电",b:"临时起意出门瞎逛探店",k:0},
    {t:"2. 朋友半夜吐槽遇到烂事：",a:"先陪TA情绪共鸣骂完",b:"帮TA迅速理出3条反击方案",k:1},
    {t:"3. 恋爱里最让你上头的一刻：",a:"被细腻记住随口提过的小事",b:"两个势均力敌的灵魂并肩冲锋",k:2},
    {t:"4. 面对不确定但很心动的机会：",a:"先算清退路稳步试水",b:"直觉说冲就先干了再说",k:3},
    {t:"5. 你更像哪一种夜间状态：",a:"温柔松弛的微醺独处家",b:"越夜越清醒的灵感制造机",k:4}
  ];
  const TYPES=[
    {name:"温柔破局者",tag:"外柔内刚 · 情绪稳如锚",quote:"看起来随和好说话，关键时刻永远是全场最靠得住的那张底牌。",match:"清醒浪漫派",s:[84,88,76,72,92]},
    {name:"直觉冒险家",tag:"越难越燃 · 天生主角感",quote:"你从不等万事俱备才出发，你的魅力就在那股敢把想法变成现实的劲儿。",match:"温柔破局者",s:[68,80,94,85,84]},
    {name:"清醒浪漫派",tag:"嘴硬心软 · 极致反差萌",quote:"你看得穿所有套路，却依然愿意为真正值得的人保留一份热烈和真诚。",match:"松弛享乐家",s:[88,92,70,95,86]},
    {name:"松弛享乐家",tag:"人间清醒 · 自带治愈场",quote:"你从不内耗没意义的关系，靠近你的人都会不自觉把呼吸放慢。",match:"直觉冒险家",s:[95,78,66,86,90]}
  ];
  const LOTS=[
    "【上上签】你担心的那件事，接下来会有比预期更温柔的转机。",
    "【大吉签】今天适合主动迈出半步，那个你在等的人也在等你开口。",
    "【好运签】把纠结放下 2 小时，好灵感和好消息会在放松时撞上门。",
    "【财气签】近期偏爱踏实有眼光的人，一笔意料之外的省钱/收益在路上。",
    "【心动签】记得多抬头看一眼，这周会收到一句让你嘴角上扬很久的话。"
  ];
  const DIMS=["松弛感","洞察力","行动力","浪漫值","反差萌"];
  const ans=[0,0,0,0,0];
  const $=id=>document.getElementById(id);
  const cv=$("scCv"), ctx=cv.getContext("2d");

  function renderQs(){
    $("scQs").innerHTML = QS.map((q,i)=>`
      <div class="sc-q"><strong>${q.t}</strong>
        <div class="sc-opt">
          <button type="button" class="sc-btn ${ans[i]===0?'on':''}" data-i="${i}" data-v="0">${q.a}</button>
          <button type="button" class="sc-btn ${ans[i]===1?'on':''}" data-i="${i}" data-v="1">${q.b}</button>
        </div>
      </div>`).join("");
    $("scQs").querySelectorAll(".sc-btn").forEach(b=>b.onclick=()=>{
      ans[+b.dataset.i]=+b.dataset.v; renderQs(); draw();
    });
  }
  function pickType(){
    const sum = ans[0]*1 + ans[1]*2 + ans[3]*1 + ans[4]*1;
    if(ans[2]===0 && ans[0]===0) return TYPES[0];
    if(ans[3]===1 && ans[1]===1) return TYPES[1];
    if(ans[2]===0 && ans[4]===1) return TYPES[2];
    return TYPES[sum % TYPES.length];
  }
  function wrap(text,x,y,maxW,lh){
    let line="",yy=y;
    for(const ch of text){ if(ctx.measureText(line+ch).width>maxW&&line){ctx.fillText(line,x,yy);line=ch;yy+=lh;} else line+=ch; }
    if(line) ctx.fillText(line,x,yy);
  }
  function draw(){
    const tp=pickType();
    const g=ctx.createLinearGradient(0,0,1080,1440);
    g.addColorStop(0,"#f7f2e8"); g.addColorStop(1,"#eadbc8");
    ctx.fillStyle=g; ctx.fillRect(0,0,1080,1440);
    ctx.fillStyle="#fffdf8"; ctx.strokeStyle="#c26a3d"; ctx.lineWidth=3;
    ctx.beginPath(); ctx.roundRect(72,88,936,1264,38); ctx.fill(); ctx.stroke();

    ctx.fillStyle="#c26a3d"; ctx.font="700 28px sans-serif";
    ctx.fillText("SOUL PORTRAIT · "+($("scName").value||"我")+"的灵魂高光卡", 136, 186);
    ctx.fillStyle="#342a21"; ctx.font="800 76px sans-serif";
    ctx.fillText(tp.name, 136, 290);
    ctx.fillStyle="#9f5129"; ctx.font="700 32px sans-serif";
    ctx.fillText(tp.tag, 136, 352);

    // 5D Radar
    const cx=540, cy=690, R=240;
    for(let ring=1;ring<=4;ring++){
      ctx.beginPath();
      for(let i=0;i<5;i++){
        const a=i*2*Math.PI/5 - Math.PI/2, rr=R*ring/4;
        const px=cx+Math.cos(a)*rr, py=cy+Math.sin(a)*rr;
        if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py);
      }
      ctx.closePath(); ctx.strokeStyle="rgba(194,106,61,.22)"; ctx.lineWidth=2; ctx.stroke();
    }
    ctx.beginPath();
    tp.s.forEach((v,i)=>{
      const a=i*2*Math.PI/5 - Math.PI/2, rr=R*(v/100);
      const px=cx+Math.cos(a)*rr, py=cy+Math.sin(a)*rr;
      if(i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py);
    });
    ctx.closePath(); ctx.fillStyle="rgba(194,106,61,.28)"; ctx.fill(); ctx.strokeStyle="#c26a3d"; ctx.lineWidth=4; ctx.stroke();
    ctx.fillStyle="#342a21"; ctx.font="700 28px sans-serif"; ctx.textAlign="center";
    DIMS.forEach((d,i)=>{
      const a=i*2*Math.PI/5 - Math.PI/2;
      ctx.fillText(d+" "+tp.s[i], cx+Math.cos(a)*(R+56), cy+Math.sin(a)*(R+56)+10);
    });
    ctx.textAlign="left";
    ctx.fillStyle="#342a21"; ctx.font="600 34px sans-serif";
    wrap("“"+tp.quote+"”", 136, 1080, 808, 56);
    ctx.fillStyle="#6e6052"; ctx.font="700 28px sans-serif";
    ctx.fillText("最佳灵魂搭档："+tp.match, 136, 1264);
  }
  $("scName").oninput=draw;
  $("scShake").onclick=()=>{
    $("scLotTxt").textContent=LOTS[Math.floor(Math.random()*LOTS.length)];
  };
  $("scDl").onclick=()=>{
    const a=document.createElement("a"); a.href=cv.toDataURL("image/png"); a.download="soul-portrait.png"; a.click();
  };
  $("scVidBtn").onclick=async ()=>{
    const btn=$("scVidBtn"), box=$("scVidBox");
    if(typeof MediaRecorder==="undefined"){ $("scDl").click(); return; }
    btn.disabled=true; btn.textContent="录制中 4s…";
    const tp=pickType(), who=$("scName").value||"我";
    const vc=document.createElement("canvas"); vc.width=1280; vc.height=720; const x=vc.getContext("2d");
    const AC=window.AudioContext||window.webkitAudioContext;
    const ac=AC?new AC():null; const dest=ac?ac.createMediaStreamDestination():null;
    if(ac&&dest){
      const now=ac.currentTime;
      [440.0,554.37,659.25,880.0].forEach((f,i)=>{
        const t0=now+0.2+i*0.72;
        const o=ac.createOscillator(), g=ac.createGain();
        o.type=i===3?"triangle":"sine"; o.frequency.setValueAtTime(f,t0);
        g.gain.setValueAtTime(0.001,t0); g.gain.linearRampToValueAtTime(0.085,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0008,t0+0.54);
        o.connect(g); g.connect(dest); g.connect(ac.destination); o.start(t0); o.stop(t0+0.58);
      });
    }
    const stream=vc.captureStream(30);
    if(dest) dest.stream.getAudioTracks().forEach(tr=>stream.addTrack(tr));
    const mime=MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")?"video/webm;codecs=vp9,opus":(MediaRecorder.isTypeSupported("video/webm")?"video/webm":"");
    const rec=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
    const chunks=[]; rec.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
    rec.onstop=()=>{
      const blob=new Blob(chunks,{type:"video/webm"}); const url=URL.createObjectURL(blob);
      box.innerHTML=`<video controls autoplay loop playsinline src="${url}" style="width:100%;max-height:320px;border-radius:12px;border:1px solid rgba(63,102,89,0.35)"></video>`+
        `<div style="margin-top:6px"><a class="btn btn-ghost" href="${url}" download="xuanji-soul-card-clip.webm" style="text-decoration:none">下载人格高光短片 WebM</a></div>`;
      btn.disabled=false; btn.textContent="录 4 秒人格高光片";
      if(ac) setTimeout(()=>{ try{ac.close();}catch{} },300);
    };
    rec.start();
    const dur=4000, tStart=performance.now();
    function frame(now){
      const p=Math.min(1,(now-tStart)/dur), ease=1-Math.pow(1-p,3);
      x.fillStyle="#f6f1e7"; x.fillRect(0,0,1280,720);
      x.strokeStyle="#c9a96a"; x.lineWidth=3; x.strokeRect(28,28,1224,664);
      x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("璇玑 · 灵魂高光图谱 · "+who,68,88);
      x.fillStyle="#24211c"; x.font="700 54px 'Noto Serif SC',serif"; x.fillText(tp.name,68,164);
      x.fillStyle="#a9874c"; x.font="700 24px 'Noto Sans SC',sans-serif"; x.fillText(tp.tag,68,214);
      x.fillStyle="#4a4339"; x.font="500 24px 'Noto Sans SC',sans-serif";
      x.fillText("“"+tp.quote.slice(0,22),68,304); x.fillText(tp.quote.slice(22)+"”",68,348);
      x.fillStyle="#3f6659"; x.font="700 22px 'Noto Sans SC',sans-serif"; x.fillText("最佳灵魂搭档："+tp.match,68,434);
      const rcx=930, rcy=366, R=185;
      for(let ring=1;ring<=4;ring++){
        x.beginPath();
        for(let i=0;i<5;i++){
          const a=i*2*Math.PI/5-Math.PI/2, rr=R*ring/4;
          const px=rcx+Math.cos(a)*rr, py=rcy+Math.sin(a)*rr;
          if(i===0) x.moveTo(px,py); else x.lineTo(px,py);
        }
        x.closePath(); x.strokeStyle="rgba(63,102,89,0.22)"; x.lineWidth=2; x.stroke();
      }
      x.beginPath();
      tp.s.forEach((v,i)=>{
        const a=i*2*Math.PI/5-Math.PI/2, rr=R*(v/100)*ease;
        const px=rcx+Math.cos(a)*rr, py=rcy+Math.sin(a)*rr;
        if(i===0) x.moveTo(px,py); else x.lineTo(px,py);
      });
      x.closePath(); x.fillStyle="rgba(63,102,89,0.26)"; x.fill(); x.strokeStyle="#3f6659"; x.lineWidth=3.5; x.stroke();
      x.fillStyle="#24211c"; x.font="700 20px 'Noto Sans SC',sans-serif"; x.textAlign="center";
      DIMS.forEach((d,i)=>{
        const a=i*2*Math.PI/5-Math.PI/2;
        x.fillText(d+" "+Math.round(tp.s[i]*ease),rcx+Math.cos(a)*(R+44),rcy+Math.sin(a)*(R+44)+7);
      });
      x.textAlign="left";
      if(p>0.74){
        const sp=Math.min(1,(p-0.74)/0.16);
        x.save(); x.translate(154,578); x.scale(1.3-0.3*sp,1.3-0.3*sp); x.rotate(-0.08); x.globalAlpha=sp;
        x.strokeStyle="#a63a2b"; x.lineWidth=4; x.strokeRect(-44,-44,88,88);
        x.fillStyle="rgba(166,58,43,0.12)"; x.fillRect(-44,-44,88,88);
        x.fillStyle="#a63a2b"; x.font="700 28px serif"; x.textAlign="center"; x.fillText("高光",0,10);
        x.restore();
      }
      if(p<1) requestAnimationFrame(frame); else rec.stop();
    }
    requestAnimationFrame(frame);
  };
  renderQs(); draw();
})();
"""

WORKBENCH_BODY_MAP: dict[str, tuple[str, str]] = {
    "gift_card_studio": (_GIFT_CARD_HTML, _GIFT_CARD_JS),
    "date_night_wheel": (_DATE_WHEEL_HTML, _DATE_WHEEL_JS),
    "fest_redpacket_game": (_FEST_GAME_HTML, _FEST_GAME_JS),
    "destiny_soul_card": (_SOUL_CARD_HTML, _SOUL_CARD_JS),
}
