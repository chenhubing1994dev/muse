"""Scene-matched visual themes & human-first HTML utilities for Muse suites.

Replaces uniform dark/black-gold styling with 4 authentic palettes grounded in
Stripe/Cal.com/Notion (trust_light), Headspace/paper (calm_warm), social share
cards (social_pop), and soft low-glare dark mode (night_soft).
Zero third-party dependencies.
"""
from __future__ import annotations

from typing import Any

VALID_THEMES = ("trust_light", "calm_warm", "social_pop", "night_soft")

THEME_LABELS: dict[str, str] = {
    "trust_light": "清透白昼",
    "calm_warm": "温暖纸感",
    "social_pop": "鲜活社交",
    "night_soft": "护眼深色",
}

THEME_CSS: dict[str, str] = {
    "trust_light": """
:root{--bg:#f6f8fb;--card:#ffffff;--panel:#f0f3f8;--hair:#e2e8f0;--accent:#2563eb;--accent-hi:#1d4ed8;--accent-soft:#eff6ff;--ink:#0f172a;--ivory:#0f172a;--muted:#526071;--gold:#2563eb;--gold-hi:#1e40af;--ok:#059669;--shadow:0 8px 28px rgba(15,23,42,.06)}
""",
    "calm_warm": """
:root{--bg:#f7f2e8;--card:#fffdf8;--panel:#efe7d8;--hair:#e2d7c3;--accent:#c26a3d;--accent-hi:#9f5129;--accent-soft:#f8ebe2;--ink:#342a21;--ivory:#342a21;--muted:#6e6052;--gold:#b45e33;--gold-hi:#8f441f;--ok:#2f855a;--shadow:0 8px 26px rgba(52,42,33,.07)}
""",
    "social_pop": """
:root{--bg:#fff4ec;--card:#ffffff;--panel:#ffe9df;--hair:#f7cfc0;--accent:#ef5b47;--accent-hi:#d6412d;--accent-soft:#fff0eb;--ink:#1f1b2e;--ivory:#1f1b2e;--muted:#615a72;--gold:#ef5b47;--gold-hi:#c83420;--ok:#10b981;--shadow:0 12px 32px rgba(239,91,71,.12)}
""",
    "night_soft": """
:root{--bg:#121722;--card:#1a2130;--panel:#151b28;--hair:#2a3447;--accent:#6aa9ff;--accent-hi:#93c1ff;--accent-soft:rgba(106,169,255,.14);--ink:#e6edf5;--ivory:#e6edf5;--muted:#9aa7b8;--gold:#6aa9ff;--gold-hi:#93c1ff;--ok:#4ec992;--shadow:0 14px 36px rgba(0,0,0,.32)}
""",
}

BASE_CSS = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;padding:28px 18px 56px;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;line-height:1.6}
.wrap{max-width:880px;margin:0 auto}
.kicker{font-size:11px;letter-spacing:.14em;color:var(--accent);font-weight:700;text-transform:uppercase}
h1{font-size:28px;margin:6px 0 8px;color:var(--ink);line-height:1.25}
h2{font-size:18px;margin:22px 0 10px;color:var(--ink)}
.sub{color:var(--muted);margin:0 0 20px;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--hair);border-radius:14px;padding:18px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:8px}
.badge{display:inline-block;width:fit-content;padding:3px 10px;border-radius:999px;font-size:11.5px;font-weight:600;border:1px solid var(--hair);color:var(--accent-hi);background:var(--accent-soft)}
.price{font-size:26px;font-weight:800;color:var(--ink)}
.muted{color:var(--muted);font-size:13px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:9px 15px;border-radius:10px;border:1px solid var(--accent);background:var(--accent);color:#fff;text-decoration:none;text-align:center;font-weight:600;font-size:13.5px;cursor:pointer;transition:opacity .15s ease,transform .12s ease}
.btn:hover{opacity:.92}
.btn:active{transform:scale(.97)}
.btn-ghost{background:var(--card);color:var(--ink);border:1px solid var(--hair)}
.btn-ghost:hover{background:var(--panel)}
.row{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}
input[type=range]{width:100%;accent-color:var(--accent)}
input[type=text],input[type=number],select,textarea{background:var(--card);color:var(--ink);border:1px solid var(--hair);border-radius:9px;padding:9px 11px;font-family:inherit;font-size:13.5px}
footer{margin-top:26px;color:var(--muted);font-size:12px;border-top:1px solid var(--hair);padding-top:12px}
"""

EDITABLE_TOOLBAR_HTML = r"""
<div id="muse-edit-bar" style="position:sticky;top:10px;z-index:20;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;padding:8px 12px;margin-bottom:16px;border-radius:12px;border:1px solid var(--hair);background:var(--card);box-shadow:var(--shadow);font-size:12px">
  <span style="color:var(--muted)">💡 <strong>直接点击页面文字即可改</strong>，改动自动存在浏览器本地</span>
  <span style="display:flex;gap:6px;flex-wrap:wrap">
    <button type="button" class="btn btn-ghost" style="padding:5px 10px;font-size:12px" onclick="museToggleEdit(this)">✏️ 开启编辑</button>
    <button type="button" class="btn" style="padding:5px 10px;font-size:12px" onclick="museExportHtml()">⬇ 导出保存的 HTML</button>
    <button type="button" class="btn btn-ghost" style="padding:5px 10px;font-size:12px" onclick="museResetEdits()">重置</button>
  </span>
</div>
<script>
(function(){
  const KEY='muse_edit_'+location.pathname;
  const targets=()=>document.querySelectorAll('h1,h2,p.sub,strong,.price,.muted,a.btn');
  function save(){const map=[];targets().forEach(el=>map.push(el.innerHTML));localStorage.setItem(KEY,JSON.stringify(map))}
  function restore(){try{const raw=localStorage.getItem(KEY);if(!raw)return;const map=JSON.parse(raw);targets().forEach((el,i)=>{if(typeof map[i]==='string')el.innerHTML=map[i]})}catch(e){}}
  window.museToggleEdit=function(btn){
    const on=btn.dataset.on==='1';
    targets().forEach(el=>{el.contentEditable=on?'false':'true';el.style.outline=on?'':'1px dashed var(--accent)';if(!on)el.addEventListener('input',save)});
    btn.dataset.on=on?'0':'1';btn.textContent=on?'✏️ 开启编辑':'✅ 结束编辑';
  };
  window.museExportHtml=function(){
    targets().forEach(el=>{el.contentEditable='false';el.style.outline=''});
    const bar=document.getElementById('muse-edit-bar');if(bar)bar.style.display='none';
    const blob=new Blob(['<!doctype html>\n'+document.documentElement.outerHTML],{type:'text/html;charset=utf-8'});
    if(bar)bar.style.display='flex';
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=(document.title||'muse-page').replace(/[^\w\u4e00-\u9fff-]+/g,'-')+'.html';a.click();
  };
  window.museResetEdits=function(){localStorage.removeItem(KEY);location.reload()};
  restore();
})();
</script>
"""


def normalize_theme(theme: str | None, default: str = "trust_light") -> str:
    val = str(theme or "").strip().lower()
    if val in THEME_CSS:
        return val
    return default if default in THEME_CSS else "trust_light"


def get_theme_css(theme: str | None, default: str = "trust_light") -> str:
    t = normalize_theme(theme, default=default)
    return THEME_CSS[t] + BASE_CSS


def build_promo_copy_pack(hobby: str, l2_price: float, audience: str, curr_sym: str = "$") -> list[dict[str, str]]:
    """Generate 3 natural, human-sounding promo copies (WeChat DM / Moments / Xiaohongshu)."""
    return [
        {
            "channel": "微信私聊（不尬聊版）",
            "text": (
                f"嗨～看你最近也在折腾「{hobby}」，我刚好把自己踩过的坑整理成了一套避坑清单和对比卡，"
                f"省得你花冤枉钱走弯路。需要的话我先把免费入门那页发你看看，合适再聊后面的完整版（{curr_sym}{l2_price:.0f}），不急。"
            ),
        },
        {
            "channel": "朋友圈（真诚分享版）",
            "text": (
                f"把这阵子研究「{hobby}」的心得全梳理了一遍：最怕刚入门就盲目买装备、看一堆碎片教程。\n"
                f"整理了一份面向{audience}的 1 页速查卡 + 完整工具包。\n"
                f"想要的评论「{hobby}」或私信我，先发你免费避坑那页，用得上再说～"
            ),
        },
        {
            "channel": "小红书（干货钩子版）",
            "text": (
                f"如果重来一次，玩「{hobby}」我绝对不会乱花的第一笔钱！\n"
                f"踩了那么多坑终于总结出新手能直接抄作业的避坑清单：\n"
                f"1️⃣ 先验证兴趣再上高价装备\n"
                f"2️⃣ 按顺序点检别东拼西凑\n"
                f"3️⃣ 有对比卡直接省掉一半试错时间\n"
                f"完整版工具包（{curr_sym}{l2_price:.0f}）和免费入门页我都放主页了，需要的自取✨"
            ),
        },
    ]
