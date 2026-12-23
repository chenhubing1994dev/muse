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
