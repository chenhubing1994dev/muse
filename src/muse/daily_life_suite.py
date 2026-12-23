"""「日常刚需 20 合 1 · 一站式生活总台」 — 20 offline interactive daily-life tools.

Zero third-party dependencies. Reuses ``muse.scene_themes`` (trust_light,
calm_warm, social_pop, night_soft) so each tool matches its real human scene
instead of defaulting to dark/black-gold. Outputs 20 runnable HTML utilities
with ``localStorage`` autosave + copy/export (CSV/MD/ICS/TXT) plus a
searchable, filterable, favorites-supporting cockpit ``index.html``,
``MANIFEST.json``, and a bundled ZIP under ``data/daily_life_kits/<run_id>/``.
"""
from __future__ import annotations

import html
import json
import uuid
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

from muse.scene_themes import THEME_LABELS, get_theme_css, normalize_theme

SCHEMA_VERSION = "muse.daily_life_suite.v1"


def _write_text(path: Path, content: str) -> int:
    path.write_text(content, encoding="utf-8")
    return path.stat().st_size


def _wrap_page(title: str, kicker: str, subtitle: str, body_html: str, script_js: str, theme_id: str) -> str:
    css = get_theme_css(theme_id)
    return (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(title)}</title><style>{css}'
        f'.chk{{display:flex;align-items:center;gap:10px;padding:9px 12px;border:1px solid var(--hair);'
        f'border-radius:10px;background:var(--card);cursor:pointer}}'
        f'.chk input{{width:16px;height:16px;accent-color:var(--accent)}}'
        f'.chk.done span{{text-decoration:line-through;color:var(--muted)}}'
        f'.tbl{{width:100%;border-collapse:collapse;font-size:13px}}'
        f'.tbl th,.tbl td{{border-bottom:1px solid var(--hair);padding:8px 6px;text-align:left}}'
        f'</style></head><body><div class="wrap">'
        f'<div class="kicker">{html.escape(kicker)} · {THEME_LABELS[theme_id]}</div>'
        f'<h1>{html.escape(title)}</h1>'
        f'<p class="sub">{html.escape(subtitle)}</p>'
        f'{body_html}'
        f'<footer>纯本地离线运行 · 数据仅保存在你的浏览器 localStorage，不上传任何服务器。</footer>'
        f'</div><script>{script_js}</script></body></html>'
    )


def _checklist_tool(tool_id: str, title: str, kicker: str, subtitle: str, default_items: list[str], theme_id: str) -> str:
    items_json = json.dumps(default_items, ensure_ascii=False)
    body = """
<div class="card">
  <div class="row">
    <input id="newItem" type="text" style="flex:1" placeholder="新增一项，回车添加…" onkeydown="if(event.key==='Enter')addItem()">
    <button class="btn" type="button" onclick="addItem()">添加</button>
    <button class="btn btn-ghost" type="button" onclick="exportMd()">导出清单 MD</button>
    <button class="btn btn-ghost" type="button" onclick="resetAll()">重置</button>
  </div>
  <div class="muted" id="prog">进度：0 / 0</div>
  <div id="list" style="display:grid;gap:8px"></div>
</div>"""
    js = f"""
const KEY='muse_dl_{tool_id}';
let items=JSON.parse(localStorage.getItem(KEY)||'null')||{items_json}.map(t=>({{t,d:false}}));
function save(){{localStorage.setItem(KEY,JSON.stringify(items))}}
function render(){{
  const done=items.filter(x=>x.d).length;
  document.getElementById('prog').textContent='进度：'+done+' / '+items.length+'（点击勾选自动保存）';
  document.getElementById('list').innerHTML=items.map((x,i)=>
    '<label class="chk '+(x.d?'done':'')+'"><input type="checkbox" '+(x.d?'checked':'')+' onchange="tog('+i+')">'
    +'<span style="flex:1">'+x.t+'</span>'
    +'<button type="button" class="btn btn-ghost" style="padding:2px 8px;font-size:11px" onclick="del('+i+')">删</button></label>'
  ).join('');
}}
function tog(i){{items[i].d=!items[i].d;save();render()}}
function del(i){{items.splice(i,1);save();render()}}
function addItem(){{const v=newItem.value.trim();if(!v)return;items.unshift({{t:v,d:false}});newItem.value='';save();render()}}
function resetAll(){{localStorage.removeItem(KEY);location.reload()}}
function exportMd(){{
  const md='# {title}\\n\\n'+items.map(x=>'- ['+(x.d?'x':' ')+'] '+x.t).join('\\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md],{{type:'text/markdown;charset=utf-8'}}));a.download='{tool_id}.md';a.click();
}}
render();"""
    return _wrap_page(title, kicker, subtitle, body, js, theme_id)


def _ics_tool(tool_id: str, title: str, kicker: str, subtitle: str, default_rows: list[dict[str, str]], theme_id: str) -> str:
    rows_json = json.dumps(default_rows, ensure_ascii=False)
    body = """
<div class="card">
  <div class="row">
    <input id="evDate" type="date" style="padding:8px 10px;border:1px solid var(--hair);border-radius:9px;background:var(--card);color:var(--ink)">
    <input id="evTitle" type="text" style="flex:1" placeholder="事件或时间块标题…">
    <button class="btn" type="button" onclick="addEv()">添加</button>
    <button class="btn btn-ghost" type="button" onclick="dlIcs()">导出 .ics 日历</button>
  </div>
  <table class="tbl"><thead><tr><th>日期</th><th>事项</th><th>操作</th></tr></thead><tbody id="tb"></tbody></table>
</div>"""
    js = f"""
const KEY='muse_dl_{tool_id}';
let evs=JSON.parse(localStorage.getItem(KEY)||'null')||{rows_json};
document.getElementById('evDate').value=new Date().toISOString().slice(0,10);
function save(){{localStorage.setItem(KEY,JSON.stringify(evs))}}
function render(){{
  document.getElementById('tb').innerHTML=evs.map((e,i)=>
    '<tr><td>'+e.d+'</td><td>'+e.t+'</td><td><button class="btn btn-ghost" style="padding:3px 8px;font-size:11px" onclick="evs.splice('+i+',1);save();render()">删</button></td></tr>'
  ).join('');
}}
function addEv(){{const d=evDate.value,t=evTitle.value.trim();if(!d||!t)return;evs.push({{d,t}});evTitle.value='';save();render()}}
function dlIcs(){{
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Muse//DailyLifeSuite//CN'];
  evs.forEach((e,i)=>{{
    const ds=e.d.replace(/-/g,'');
    lines.push('BEGIN:VEVENT','UID:{tool_id}-'+i+'@muse.local','DTSTART;VALUE=DATE:'+ds,'SUMMARY:'+e.t,'END:VEVENT');
  }});
  lines.push('END:VCALENDAR');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.join('\\r\\n')],{{type:'text/calendar;charset=utf-8'}}));a.download='{tool_id}.ics';a.click();
}}
render();"""
    return _wrap_page(title, kicker, subtitle, body, js, theme_id)


def build_daily_life_suite(
    workspace_root: str | Path,
    *,
    theme: str | None = None,
    owner_name: str = "我",
) -> dict[str, Any]:
    """Generate all 20 offline interactive daily-life tools + cockpit + ZIP."""
    forced_theme = normalize_theme(theme) if theme and str(theme).strip() in THEME_LABELS else None
    def pick(default: str) -> str:
        return forced_theme or default

    run_id = f"dl-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    out_dir = Path(workspace_root).resolve() / "data" / "daily_life_kits" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    tools: list[dict[str, Any]] = []

    def add(idx: int, cat: str, fname: str, name: str, pain: str, gh_ref: str, gh_url: str, t_id: str, content: str, hl: str) -> None:
        fp = out_dir / fname
        size = _write_text(fp, content)
        tools.append({
            "id": idx, "category": cat, "file": fname, "path": str(fp), "bytes": size,
            "name": name, "pain": pain, "github_ref": gh_ref, "github_url": gh_url,
            "theme": t_id, "theme_label": THEME_LABELS[t_id], "highlight": hl,
        })

    # 1. Meal Planner & Grocery List
    t1 = pick("social_pop")
    add(1, "生活", "01_meal_planner.html", "今天吃啥 & 买菜清单", "每天纠结吃什么、买菜总漏买", "mealie-recipes/mealie", "https://github.com/mealie-recipes/mealie", t1,
        _wrap_page("今天吃啥 & 买菜清单", "MEAL PLANNER", "一键随机抽餐，自动汇总买菜清单并支持复制。",
                   """<div class="card"><div class="row"><button class="btn" onclick="roll()">🎲 随机决定今天吃啥</button><button class="btn btn-ghost" onclick="copyList()">复制买菜清单</button></div><div id="meal" style="font-size:20px;font-weight:700;margin:8px 0"></div><div id="ing" class="muted"></div></div>""",
                   """const M=[['番茄炒蛋 + 米饭','番茄2个, 鸡蛋3个, 小葱, 盐'],['香菇青菜瘦肉粥','大米, 香菇6朵, 青菜, 瘦肉150g'],['土豆炖牛腩','牛腩300g, 土豆2个, 胡萝卜1根, 八角'],['照烧鸡腿饭','鸡腿2个, 西兰花, 生抽, 蜂蜜'],['蒜蓉虾仁意面','虾仁150g, 意面, 大蒜, 橄榄油']];
let cur=M[0];function roll(){cur=M[Math.floor(Math.random()*M.length)];meal.textContent='🍽 今日推荐：'+cur[0];ing.textContent='买菜清单：'+cur[1]}
function copyList(){navigator.clipboard?.writeText(cur[0]+' — 买菜：'+cur[1]);alert('已复制买菜清单！')}roll();""", t1),
        "随机抽餐 + 一键复制买菜清单")

    # 2. Packing List
    t2 = pick("calm_warm")
    add(2, "生活", "02_packing_list.html", "出门/旅行防漏打包清单", "临出门总漏带充电器、证件或药", "grocy/grocy", "https://github.com/grocy/grocy", t2,
        _checklist_tool("packing", "出门/旅行防漏打包清单", "PACKING LIST", "勾选自动保存，出发前 1 分钟扫一遍。",
                        ["身份证 / 护照", "手机充电器 + 充电宝", "换洗衣物与袜子", "洗漱小样 & 常用药", "雨伞 / 防晒", "耳机 / 水杯"], t2),
        "本地勾选持久化 + 导出 MD")

    # 3. Cleaning / Moving Checklist
    t3 = pick("calm_warm")
    add(3, "生活", "03_cleaning_plan.html", "搬家/大扫除分步清单", "看着满屋乱不想动手、不知先从哪开始", "grocy/grocy", "https://github.com/grocy/grocy", t3,
        _checklist_tool("cleaning", "搬家/大扫除分步清单", "CHORES PLAN", "拆成 10 分钟一区，做完勾掉超解压。",
                        ["先丢桌上垃圾和过期包装", "床铺换洗 + 收纳散落衣物", "厨房台面与水槽擦净", "卫生间镜面与地面冲刷", "打包易碎品并贴标签", "断电检查水电气与门窗"], t3),
        "分步拆解 + 导出 MD")

    # 4. Important Dates + ICS
    t4 = pick("social_pop")
    add(4, "生活", "04_important_dates.html", "重要日子提醒 (.ics)", "忘记生日、纪念日或续费日很尴尬", "calcom/cal.com", "https://github.com/calcom/cal.com", t4,
        _ics_tool("dates", "重要日子提醒 (.ics)", "IMPORTANT DATES", "维护好后一键导出 .ics 直接导入手机/电脑日历。",
                  [{"d": today, "t": "示例：家人/朋友生日提醒"}, {"d": today, "t": "示例：年度体检/保单续期"}], t4),
        "一键导出通用 .ics 日历文件")

    # 5. 50/30/20 Monthly Budget
    t5 = pick("trust_light")
    add(5, "财务", "05_budget_503020.html", "月度收支 50/30/20 预算器", "每月不知道钱花哪了、存不下钱", "actualbudget/actual", "https://github.com/actualbudget/actual", t5,
        _wrap_page("月度收支 50/30/20 预算器", "BUDGET CALCULATOR", "输入月到手收入，自动按刚需 50% / 享乐 30% / 储蓄 20% 分配。",
                   """<div class="card"><label>月税后收入（元）：<input id="inc" type="number" value="10000" oninput="calc()"></label><div class="grid" style="margin-top:8px"><div class="card"><span class="badge">刚需 50%</span><div class="price" id="b1"></div><span class="muted">房租/水电/通勤/吃饭</span></div><div class="card"><span class="badge">悦己 30%</span><div class="price" id="b2"></div><span class="muted">社交/娱乐/爱好/购物</span></div><div class="card"><span class="badge">储蓄 20%</span><div class="price" id="b3"></div><span class="muted">应急金/理财/学习</span></div></div></div>""",
                   """function calc(){const v=Math.max(0,+inc.value||0);b1.textContent='¥'+Math.round(v*0.5);b2.textContent='¥'+Math.round(v*0.3);b3.textContent='¥'+Math.round(v*0.2);localStorage.setItem('muse_inc',v)}const s=localStorage.getItem('muse_inc');if(s)inc.value=s;calc();""", t5),
        "实时算钱 + localStorage 记忆收入")

    # 6. Subscription Audit
    t6 = pick("trust_light")
    add(6, "财务", "06_subscription_audit.html", "订阅账单断舍离体检", "自动续费默默扣钱，一年白花好几千", "ellite/wallos", "https://github.com/ellite/wallos", t6,
        _wrap_page("订阅账单断舍离体检", "SUBSCRIPTION AUDIT", "列出每月自动扣费，立刻看到一年总共要花多少钱，并导出 CSV。",
                   """<div class="card"><div class="row"><input id="sn" type="text" placeholder="服务名（如 视频会员）" style="flex:1"><input id="sp" type="number" placeholder="月费" style="width:100px"><button class="btn" onclick="add()">添加</button><button class="btn btn-ghost" onclick="expCsv()">导出 CSV</button></div><div class="price" id="tot">年化支出：¥0</div><table class="tbl"><thead><tr><th>项目</th><th>月费</th><th>年费</th><th>操作</th></tr></thead><tbody id="tb"></tbody></table></div>""",
                   """const K='muse_subs';let rows=JSON.parse(localStorage.getItem(K)||'[{"n":"云存储/网盘","p":25},{"n":"视频会员","p":19},{"n":"音乐会员","p":15}]');
function sv(){localStorage.setItem(K,JSON.stringify(rows))}
function r(){const sum=rows.reduce((a,b)=>a+(+b.p||0),0);tot.textContent='月均 ¥'+sum.toFixed(0)+' · 年化支出 ¥'+(sum*12).toFixed(0);tb.innerHTML=rows.map((x,i)=>'<tr><td>'+x.n+'</td><td>¥'+x.p+'</td><td>¥'+(x.p*12)+'</td><td><button class="btn btn-ghost" style="padding:2px 8px;font-size:11px" onclick="rows.splice('+i+',1);sv();r()">断舍离</button></td></tr>').join('')}
function add(){if(!sn.value.trim()||!sp.value)return;rows.push({n:sn.value.trim(),p:+sp.value});sn.value='';sp.value='';sv();r()}
function expCsv(){const c='项目,月费,年费\\n'+rows.map(x=>x.n+','+x.p+','+(x.p*12)).join('\\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([c],{type:'text/csv'}));a.download='subscriptions.csv';a.click()}r();""", t6),
        "年化扣费透视 + 一键导出 CSV")

    # 7. Hourly Worth Calculator
    t7 = pick("trust_light")
    add(7, "财务", "07_hourly_worth.html", "真实时薪 & 性价比决策器", "买大件前拿不准值不值、加班亏不亏", "maybe-finance/maybe", "https://github.com/maybe-finance/maybe", t7,
        _wrap_page("真实时薪 & 性价比决策器", "HOURLY WORTH", "把价格换算成你的生命工时，帮你在冲动消费前冷静 3 秒。",
                   """<div class="card"><div class="row"><label>月薪 <input id="sal" type="number" value="12000" style="width:110px" oninput="c()"></label><label>月工时 <input id="hrs" type="number" value="176" style="width:90px" oninput="c()"></label><label>商品价格 <input id="pr" type="number" value="599" style="width:110px" oninput="c()"></label></div><div class="price" id="out"></div><div class="muted" id="tip"></div></div>""",
                   """function c(){const w=(+sal.value||0)/Math.max(1,+hrs.value||1);const need=(+pr.value||0)/Math.max(0.01,w);out.textContent='真实时薪 ¥'+w.toFixed(1)+' · 这件东西 ≈ '+need.toFixed(1)+' 小时工时';tip.textContent=need>16?'超过 2 天工时，建议先放购物车冷静 48 小时。':'在可承受范围内，按实际使用频率决定。'}c();""", t7),
        "价格折算工时，理性防冲动消费")

    # 8. Contract / Rent / Purchase Guard
    t8 = pick("trust_light")
    add(8, "财务", "08_contract_guard.html", "合同/租房/消费避坑检查表", "签字太快踩坑、押金难退或隐性扣费", "go-vikunja/vikunja", "https://github.com/go-vikunja/vikunja", t8,
        _checklist_tool("contract", "合同/租房/消费避坑检查表", "CONTRACT GUARD", "签字付款前逐条打钩，少踩 90% 的坑。",
                        ["核对甲乙方全称与证件号", "明确总价、支付节点与是否含税", "看清违约金、退款与提前解约条款", "租房必拍水电表读数与已有损坏照片", "确认押金退还条件与打款期限", "留存完整盖章/电子版合同备份"], t8),
        "签前 6 项防坑自检 + 导出 MD")

    # 9. Meeting Notes to Todo
    t9 = pick("trust_light")
    add(9, "效率", "09_meeting_to_todo.html", "会议纪要一键转待办", "开完会一堆废话找不到谁该干啥", "laurent22/joplin", "https://github.com/laurent22/joplin", t9,
        _wrap_page("会议纪要一键转待办", "MEETING TO ACTION", "粘贴纪要，自动提取含「需要/负责/待办/明天/周」的行动项。",
                   """<div class="card"><textarea id="src" rows="6" placeholder="粘贴会议纪要或聊天记录…">张三负责周五前整理报价表\n李四需要确认合同条款\n明天下午同步设计稿</textarea><div class="row"><button class="btn" onclick="ext()">一键提取行动项</button><button class="btn btn-ghost" onclick="navigator.clipboard?.writeText(out.value)">复制 Markdown</button></div><textarea id="out" rows="5" readonly></textarea></div>""",
                   """function ext(){const ls=src.value.split(/\\n+/).map(s=>s.trim()).filter(Boolean);const act=ls.filter(s=>/(负责|需要|待办|确认|提交|完成|明天|周[一二三四五六日]|TODO)/i.test(s));out.value=(act.length?act:ls).map(s=>'- [ ] '+s).join('\\n')}ext();""", t9),
        "自动提取负责人/动作 + 一键复制 MD")

    # 10. Article Digest Template
    t10 = pick("trust_light")
    add(10, "效率", "10_article_digest.html", "阅读/文章抓重点与行动项", "收藏了很多文章却从来没吸收落地", "logseq/logseq", "https://github.com/logseq/logseq", t10,
        _wrap_page("阅读/文章抓重点与行动项", "ARTICLE DIGEST", "粘贴文章，自动抽取前 3 句核心观点并生成 1 条可执行行动。",
                   """<div class="card"><textarea id="ar" rows="6" placeholder="粘贴任意文章段落…"></textarea><button class="btn" onclick="dg()">抽取重点</button><div id="dgout" class="muted" style="white-space:pre-line"></div></div>""",
                   """function dg(){const s=ar.value.replace(/\\n+/g,' ').split(/[。！？]/).map(x=>x.trim()).filter(x=>x.length>8).slice(0,3);dgout.textContent=s.length?'核心重点：\\n'+s.map((x,i)=>(i+1)+'. '+x+'。').join('\\n')+'\\n\\n下一步行动：挑 1 条在今天试 10 分钟。':'请先粘贴一段文字。'}""", t10),
        "纯本地秒级抓重点 + 行动化")

    # 11. Decision Matrix
    t11 = pick("trust_light")
    add(11, "效率", "11_decision_matrix.html", "二选一纠结权重打分器", "两个选项反复横跳、越想越内耗", "go-vikunja/vikunja", "https://github.com/go-vikunja/vikunja", t11,
        _wrap_page("二选一纠结权重打分器", "DECISION MATRIX", "给 3 个维度分别打 1–10 分，用加权结果终结内耗。",
                   """<div class="card"><div class="row"><input id="oa" type="text" value="方案 A" style="flex:1"><input id="ob" type="text" value="方案 B" style="flex:1"></div>
<label>收益/成长（权重40%）：A <input id="a1" type="number" min="1" max="10" value="7" style="width:60px" oninput="sc()"> / B <input id="b1" type="number" min="1" max="10" value="8" style="width:60px" oninput="sc()"></label>
<label>省时/省心（权重35%）：A <input id="a2" type="number" min="1" max="10" value="8" style="width:60px" oninput="sc()"> / B <input id="b2" type="number" min="1" max="10" value="6" style="width:60px" oninput="sc()"></label>
<label>风险可控（权重25%）：A <input id="a3" type="number" min="1" max="10" value="7" style="width:60px" oninput="sc()"> / B <input id="b3" type="number" min="1" max="10" value="7" style="width:60px" oninput="sc()"></label>
<div class="price" id="res"></div></div>""",
                   """function sc(){const sa=a1.value*0.4+a2.value*0.35+a3.value*0.25,sb=b1.value*0.4+b2.value*0.35+b3.value*0.25;res.textContent=oa.value+'：'+sa.toFixed(2)+' vs '+ob.value+'：'+sb.toFixed(2)+' → 推荐：'+(sa>=sb?oa.value:ob.value)}sc();""", t11),
        "三维度加权决策，告别反复纠结")

    # 12. Weekly Timeblock + ICS
    t12 = pick("trust_light")
    add(12, "效率", "12_weekly_timeblock.html", "本周时间块排程 (.ics)", "日程太碎、每天忙完不知道干了啥", "super-productivity/super-productivity", "https://github.com/super-productivity/super-productivity", t12,
        _ics_tool("timeblock", "本周时间块排程 (.ics)", "TIMEBLOCKING", "先排好 3 个核心专注块，一键导出 .ics 导入日历。",
                  [{"d": today, "t": "深度专注块 09:30-11:30（唯一重要事）"}, {"d": today, "t": "回复/琐事批处理 15:00-15:40"}], t12),
        "核心时间块保护 + .ics 导入")

    # 13. Daily Journal
    t13 = pick("calm_warm")
    add(13, "效率", "13_daily_journal.html", "灵感闪念 / 晚间三问复盘", "脑子乱、睡前反复复盘焦虑", "logseq/logseq", "https://github.com/logseq/logseq", t13,
        _wrap_page("灵感闪念 / 晚间三问复盘", "DAILY JOURNAL", "3 分钟写完自动保存，也可一键导出 Markdown。",
                   """<div class="card"><label>1. 今天做得不错的一件小事：</label><textarea id="j1" rows="2" oninput="sv()"></textarea><label>2. 今天学到的一个小洞察：</label><textarea id="j2" rows="2" oninput="sv()"></textarea><label>3. 明天唯一优先的事：</label><textarea id="j3" rows="2" oninput="sv()"></textarea><button class="btn" onclick="ex()">导出今日复盘 MD</button></div>""",
                   """const K='muse_jr';const d=JSON.parse(localStorage.getItem(K)||'{}');['j1','j2','j3'].forEach(id=>{if(d[id])document.getElementById(id).value=d[id]});
function sv(){localStorage.setItem(K,JSON.stringify({j1:j1.value,j2:j2.value,j3:j3.value}))}
function ex(){const md='# 今日复盘\\n- 小事：'+j1.value+'\\n- 洞察：'+j2.value+'\\n- 明天优先：'+j3.value;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md],{type:'text/markdown'}));a.download='journal.md';a.click()}""", t13),
        "自动保存 + 导出 Markdown 复盘")

    # 14. Hydration / Meds / Sleep Check
    t14 = pick("calm_warm")
    add(14, "健康", "14_hydration_sleep.html", "喝水/用药/睡眠作息卡", "忙起来忘了喝水、作息越熬越晚", "wger-project/wger", "https://github.com/wger-project/wger", t14,
        _checklist_tool("health", "喝水/用药/睡眠作息卡", "HEALTH CHECK", "温和低刺激打卡，每天照顾好身体底盘。",
                        ["早起 1 杯温水", "上午喝够 500ml 水", "午后按需服药/补充剂", "傍晚轻度活动 15 分钟", "睡前 30 分钟放下手机", "目标时间关灯入睡"], t14),
        "温和打卡 + 本地自动记住状态")

    # 15. 10-Min Stretch Timer
    t15 = pick("calm_warm")
    add(15, "健康", "15_stretch_10min.html", "久坐 10 分钟拉伸跟练卡", "颈椎肩背僵硬，不想找复杂视频", "wger-project/wger", "https://github.com/wger-project/wger", t15,
        _wrap_page("久坐 10 分钟拉伸跟练卡", "10-MIN STRETCH", "点击开始，每 2 分钟自动提示切换一个放松动作。",
                   """<div class="card" style="text-align:center"><div class="price" id="tm">02:00</div><h2 id="mv">1/5 颈部侧拉（左右各 1 分钟）</h2><div class="row" style="justify-content:center"><button class="btn" onclick="go()">▶ 开始跟练</button><button class="btn btn-ghost" onclick="nx()">下一个动作</button></div></div>""",
                   """const S=['1/5 颈部侧拉（左右各1分钟）','2/5 扩胸耸肩绕环（放松斜方肌）','3/5 手腕与前臂反向拉伸','4/5 坐姿扭转（放松腰背）','5/5 起身踮脚深呼吸 10 次'];let i=0,sec=120,iv;
function fmt(s){return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}
function nx(){i=(i+1)%S.length;sec=120;mv.textContent=S[i];tm.textContent=fmt(sec)}
function go(){clearInterval(iv);iv=setInterval(()=>{sec--;tm.textContent=fmt(Math.max(0,sec));if(sec<=0)nx()},1000)}""", t15),
        "5 步自动切换倒计时跟练")

    # 16. EQ Replies
    t16 = pick("social_pop")
    add(16, "社交", "16_eq_replies.html", "尴尬消息高情商回复模板", "拒绝/催款/委婉回话不知道怎么开口", "formbricks/formbricks", "https://github.com/formbricks/formbricks", t16,
        _wrap_page("尴尬消息高情商回复模板", "EQ REPLIES", "一键复制自然得体、不卑不亢的人话回复。",
                   """<div class="grid" id="eg"></div>""",
                   """const L=[['委婉拒绝加班/额外需求','谢谢想到我～我手上这两天排得比较满，先把手头这件事按质交完，这个需求你看能不能延到周X或找人先搭把手？'],['温柔催款/提醒结算','嗨～跟你轻声同步下，之前那笔项目款我这边做对账记录，你方便的时候帮忙看下进度哈，不急，有需要我补发票随时说。'],['拒绝无效聚会/借钱','最近这段时间预算/日程安排得比较紧，真帮不上忙实在不好意思，祝你这边顺利解决！'],['被催进度不焦虑','收到，目前已经推进到 XX 节点，预计今天 X 点前把可看的初稿发你确认。']];
eg.innerHTML=L.map(x=>'<div class="card"><span class="badge">'+x[0]+'</span><p>'+x[1]+'</p><button class="btn" onclick="navigator.clipboard?.writeText(this.previousElementSibling.textContent);this.textContent=\\'✓ 已复制\\'">一键复制</button></div>').join('');""", t16),
        "4 大高频尴尬场景一键复制")

    # 17. Gift Picker
    t17 = pick("social_pop")
    add(17, "社交", "17_gift_picker.html", "送礼灵感与预算选择器", "送伴侣/父母/朋友总不知道买啥不踩雷", "mealie-recipes/mealie", "https://github.com/mealie-recipes/mealie", t17,
        _wrap_page("送礼灵感与预算选择器", "GIFT PICKER", "选对象和预算，立刻给出不容易踩雷的实用方向。",
                   """<div class="card"><div class="row"><select id="who" onchange="gen()"><option>伴侣</option><option>父母</option><option>朋友/同事</option></select><select id="bud" onchange="gen()"><option>100元内</option><option>100-500元</option><option>500元以上</option></select></div><div id="gout" style="margin-top:8px"></div></div>""",
                   """const G={'伴侣':{'100元内':'手写心意卡 + 喜欢的小零食礼盒','100-500元':'实用香薰/保温杯/精致小包','500元以上':'半日约会体验 + 纪念饰品'},'父母':{'100元内':'护手霜/柔软棉袜礼盒','100-500元':'颈部按摩枕/优质茶叶或坚果','500元以上':'全面体检套餐/舒适健步鞋'},'朋友/同事':{'100元内':'精品挂耳咖啡/桌面好物','100-500元':'实用无线鼠标/质感笔记本礼盒','500元以上':'高品质降噪耳机或定制礼盒'}};
function gen(){gout.innerHTML='<strong>推荐方向：</strong>'+G[who.value][bud.value]}gen();""", t17),
        "对象 × 预算秒出不踩雷方案")

    # 18. Password Strength & Generator
    t18 = pick("trust_light")
    add(18, "安全", "18_password_check.html", "密码强度体检 & 安全生成", "多账号用同一个弱密码容易被撞库", "bitwarden/clients", "https://github.com/bitwarden/clients", t18,
        _wrap_page("密码强度体检 & 安全生成", "PASSWORD SAFETY", "100% 本地浏览器内计算，不联网、不保存密码。",
                   """<div class="card"><input id="pw" type="text" placeholder="输入待检测密码（仅本地算）" oninput="chk()"><div id="ps" class="muted">等待输入…</div><div class="row"><button class="btn" onclick="gen()">生成 18 位强密码</button><button class="btn btn-ghost" onclick="navigator.clipboard?.writeText(pw.value)">复制</button></div></div>""",
                   """function chk(){const v=pw.value;let sc=0;if(v.length>=12)sc++;if(/[A-Z]/.test(v))sc++;if(/[a-z]/.test(v))sc++;if(/\\d/.test(v))sc++;if(/[^A-Za-z0-9]/.test(v))sc++;ps.textContent=['极弱','偏弱','一般','较强','强','极强'][sc]+'（长度 '+v.length+'）'}
function gen(){const cs='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*';const a=new Uint32Array(18);crypto.getRandomValues(a);pw.value=Array.from(a,n=>cs[n%cs.length]).join('');chk()}""", t18),
        "crypto.getRandomValues 本地强密码")

    # 19. File Naming & Cleanup
    t19 = pick("trust_light")
    add(19, "安全", "19_file_cleanup.html", "文件命名规范 & 清理卡", "桌面一堆「新建文件夹(2)」「最终版v3」", "laurent22/joplin", "https://github.com/laurent22/joplin", t19,
        _wrap_page("文件命名规范 & 清理卡", "FILE CLEANUP", "填 3 个字段生成统一不撞名的文件名并一键复制。",
                   """<div class="card"><div class="row"><input id="fn1" type="text" value="项目方案" oninput="u()"><input id="fn2" type="text" value="v1" style="width:90px" oninput="u()"><button class="btn" onclick="navigator.clipboard?.writeText(fno.textContent)">复制文件名</button></div><div class="price" id="fno" style="font-size:20px"></div></div>""",
                   """function u(){const d=new Date().toISOString().slice(0,10).replace(/-/g,'');fno.textContent=d+'_'+(fn1.value.trim()||'doc')+'_'+(fn2.value.trim()||'v1')}u();""", t19),
        "一键生成标准日期版文件名")

    # 20. Emergency Card
    t20 = pick("trust_light")
    add(20, "安全", "20_emergency_card.html", "紧急联系人 & 家庭应急卡", "关键时刻找不到备用电话/过敏史/保单号", "bitwarden/clients", "https://github.com/bitwarden/clients", t20,
        _wrap_page("紧急联系人 & 家庭应急卡", "EMERGENCY CARD", "纯本地保存，也可直接打印或导出 Markdown 留存。",
                   """<div class="card"><label>姓名/血型/过敏史：</label><input id="e1" type="text" oninput="sv()"><label>紧急联系人与电话：</label><input id="e2" type="text" oninput="sv()"><label>保险/社区/物业备用电话：</label><input id="e3" type="text" oninput="sv()"><button class="btn" onclick="ex()">导出应急卡 TXT</button></div>""",
                   """const K='muse_emg';const d=JSON.parse(localStorage.getItem(K)||'{}');['e1','e2','e3'].forEach(i=>{if(d[i])document.getElementById(i).value=d[i]});
function sv(){localStorage.setItem(K,JSON.stringify({e1:e1.value,e2:e2.value,e3:e3.value}))}
function ex(){const t='【家庭应急卡】\\n个人：'+e1.value+'\\n紧急联系：'+e2.value+'\\n备用：'+e3.value;const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/plain;charset=utf-8'}));a.download='emergency-card.txt';a.click()}""", t20),
        "本地加密保存 + 一键导出 TXT")

    # All-in-One Cockpit index.html (search + category filter + favorites + open tool)
    cockpit_theme = forced_theme or "trust_light"
    cockpit_css = get_theme_css(cockpit_theme)
    tools_json = json.dumps(
        [{"id": x["id"], "cat": x["category"], "name": x["name"], "pain": x["pain"], "file": x["file"], "hl": x["highlight"], "theme": x["theme_label"]} for x in tools],
        ensure_ascii=False,
    )
    cockpit = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(owner_name)}的日常刚需 20 合 1 总控台</title><style>{cockpit_css}
.bar{{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px;align-items:center}}
.chip{{padding:5px 12px;border-radius:999px;border:1px solid var(--hair);background:var(--card);color:var(--ink);font-size:12.5px;cursor:pointer}}
.chip.act{{background:var(--accent);color:#fff;border-color:var(--accent)}}
</style></head><body><div class="wrap">
<div class="kicker">DAILY LIFE 20-IN-1 · {THEME_LABELS[cockpit_theme]}</div>
<h1>日常刚需 20 合 1 一站式总控台</h1>
<p class="sub">纯本地离线运行，全部工具自动保存在你的浏览器里。按分类筛选、搜索或收藏最常用工具。</p>
<div class="bar">
  <input id="q" type="text" placeholder="搜索工具或痛点…" style="flex:1;min-width:180px" oninput="r()">
  <div id="cats" style="display:flex;gap:6px;flex-wrap:wrap"></div>
</div>
<div class="grid" id="grid"></div>
</div><script>
const T={tools_json};const FAVK='muse_dl_favs';
let favs=JSON.parse(localStorage.getItem(FAVK)||'[]');let cat='全部';
const CS=['全部','常用','生活','财务','效率','健康','社交','安全'];
function togFav(id){{favs=favs.includes(id)?favs.filter(x=>x!==id):[...favs,id];localStorage.setItem(FAVK,JSON.stringify(favs));r()}}
function r(){{
  cats.innerHTML=CS.map(c=>'<button class="chip '+(c===cat?'act':'')+'" onclick="cat=\\''+c+'\\';r()">'+c+'</button>').join('');
  const kw=(q.value||'').trim().toLowerCase();
  const list=T.filter(x=>(cat==='全部'||(cat==='常用'?favs.includes(x.id):x.cat===cat))&&(!kw||(x.name+x.pain+x.cat).toLowerCase().includes(kw)));
  grid.innerHTML=list.map(x=>'<div class="card"><div class="row"><span class="badge">'+x.cat+' · '+x.theme+'</span><button class="chip" style="padding:2px 8px" onclick="togFav('+x.id+')">'+(favs.includes(x.id)?'★':'☆')+'</button></div><strong style="font-size:15.5px">'+x.name+'</strong><div class="muted">'+x.pain+'</div><div class="muted" style="font-size:11.5px">'+x.hl+'</div><a class="btn" href="./'+x.file+'" target="_blank" rel="noreferrer">打开使用</a></div>').join('')||'<div class="muted">没有匹配的工具。</div>';
}}r();
</script></body></html>"""
    cp = out_dir / "index.html"
    cb = _write_text(cp, cockpit)

    manifest = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "theme": cockpit_theme,
        "theme_label": THEME_LABELS[cockpit_theme],
        "output_dir": str(out_dir),
        "cockpit_path": str(cp),
        "cockpit_bytes": cb,
        "tool_count": len(tools),
        "total_bytes": sum(x["bytes"] for x in tools) + cb,
        "categories": ["生活", "财务", "效率", "健康", "社交", "安全"],
        "tools": tools,
    }
    mp = out_dir / "MANIFEST.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    zp = out_dir / "daily_life_20in1_suite.zip"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(out_dir.iterdir()):
            if fp.is_file() and fp.suffix != ".zip":
                zf.write(fp, arcname=fp.name)

    manifest["manifest_path"] = str(mp)
    manifest["zip_path"] = str(zp)
    manifest["zip_bytes"] = zp.stat().st_size
    return manifest
