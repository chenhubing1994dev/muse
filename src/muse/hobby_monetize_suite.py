"""10-module GitHub-inspired Hobby Monetization Suite (one-click generator).

Zero third-party dependencies. Reuses ``muse.life_demand_scenarios`` presets and
generates 10 real, runnable, offline-ready HTML/CSV/ICS/JSON/MD deliverables
plus a bundled ZIP archive under ``data/hobby_monetize_kits/<run_id>/``.

All generated assets stay honest and review-only: no auto-sending, no fake
reviews, and transparent fee/pricing math.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
import uuid
import zipfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from muse.life_demand_scenarios import _build_hobby_monetize_scenario
from muse.scene_themes import EDITABLE_TOOLBAR_HTML, THEME_LABELS, build_promo_copy_pack, get_theme_css, normalize_theme

SCHEMA_VERSION = "muse.hobby_monetize_suite.v1"

# Standard public platform fee formulas (USD equivalent rates, updated 2026).
_PAYMENT_PLATFORMS: tuple[dict[str, Any], ...] = (
    {
        "id": "gumroad",
        "name": "Gumroad",
        "type": "MoR（平台代缴税）",
        "pct_fee": 0.10,
        "fixed_fee": 0.50,
        "monthly_fee": 0.0,
        "tax_handled": True,
        "note": "门槛最低、自带发现页，但抽成最高",
    },
    {
        "id": "lemon_squeezy",
        "name": "Lemon Squeezy",
        "type": "MoR（平台代缴税）",
        "pct_fee": 0.05,
        "fixed_fee": 0.50,
        "monthly_fee": 0.0,
        "tax_handled": True,
        "note": "适合数字产品/订阅制全球收款，省心报税",
    },
    {
        "id": "polar",
        "name": "Polar",
        "type": "MoR（支持私库交付）",
        "pct_fee": 0.05,
        "fixed_fee": 0.50,
        "monthly_fee": 0.0,
        "tax_handled": True,
        "note": "内置 GitHub 私库自动授权与退款回收",
    },
    {
        "id": "stripe_direct",
        "name": "Stripe 直连 / HonorBox",
        "type": "直连收款（自理税务）",
        "pct_fee": 0.029,
        "fixed_fee": 0.30,
        "monthly_fee": 0.0,
        "tax_handled": False,
        "note": "0% 平台费，资金直达账户；适合有量或自理税务",
    },
)

_UTM_CHANNELS: tuple[tuple[str, str], ...] = (
    ("xhs", "小红书"),
    ("douyin", "抖音"),
    ("bilibili", "B站"),
    ("wechat", "微信私域"),
    ("feishu", "飞书文档"),
    ("zhihu", "知乎"),
    ("newsletter", "邮件列表"),
    ("bio", "Link-in-Bio 主页"),
)

_ATELIER_CSS = """
:root{--bg:#0b0d12;--card:#131722;--hair:rgba(200,162,74,.26);--gold:#c8a24a;--gold-hi:#f0d79b;--ivory:#ece6d9;--muted:#9aa3b2;--ok:#59c08e}
*{box-sizing:border-box}
body{margin:0;padding:32px 18px 56px;background:radial-gradient(circle at top,#171c28 0%,var(--bg) 55%);color:var(--ivory);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6}
.wrap{max-width:860px;margin:0 auto}
.kicker{font-size:11px;letter-spacing:.18em;color:var(--gold);text-transform:uppercase}
h1{font-size:28px;margin:6px 0 8px;color:var(--gold-hi)}
h2{font-size:18px;margin:24px 0 10px;color:var(--gold-hi)}
.sub{color:var(--muted);margin:0 0 22px;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px}
.card{background:linear-gradient(165deg,rgba(22,27,38,.96),rgba(12,15,22,.96));border:1px solid var(--hair);border-radius:14px;padding:18px;display:flex;flex-direction:column;gap:8px}
.badge{display:inline-block;width:fit-content;padding:2px 9px;border-radius:999px;font-size:11px;border:1px solid var(--hair);color:var(--gold-hi);background:rgba(200,162,74,.12)}
.price{font-size:22px;font-weight:700;color:var(--gold-hi)}
.muted{color:var(--muted);font-size:12.5px}
.btn{display:inline-block;margin-top:auto;padding:9px 14px;border-radius:9px;border:1px solid rgba(218,176,84,.58);background:rgba(200,162,74,.18);color:var(--gold-hi);text-decoration:none;text-align:center;font-weight:600;cursor:pointer}
.btn:hover{background:rgba(200,162,74,.3)}
.row{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
input[type=range]{width:100%;accent-color:var(--gold)}
input,select,textarea{background:#0e121a;color:var(--ivory);border:1px solid var(--hair);border-radius:8px;padding:8px 10px;font-family:inherit;font-size:13px}
footer{margin-top:28px;color:var(--muted);font-size:12px;border-top:1px solid rgba(255,255,255,.07);padding-top:12px}
"""


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+", "-", text.strip()).strip("-")
    return cleaned[:28] or "hobby"


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> int:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    data = buf.getvalue()
    path.write_text(data, encoding="utf-8-sig")
    return path.stat().st_size


def _write_text(path: Path, content: str) -> int:
    path.write_text(content, encoding="utf-8")
    return path.stat().st_size


def _calc_payment_matrix(unit_price: float, monthly_sales: int) -> list[dict[str, Any]]:
    price = max(1.0, float(unit_price))
    sales = max(1, int(monthly_sales))
    gross = price * sales
    rows: list[dict[str, Any]] = []
    for p in _PAYMENT_PLATFORMS:
        fee_per_order = round(price * p["pct_fee"] + p["fixed_fee"], 2)
        net_per_order = round(price - fee_per_order, 2)
        monthly_fees = round(fee_per_order * sales + p["monthly_fee"], 2)
        monthly_net = round(gross - monthly_fees, 2)
        effective_pct = round((monthly_fees / gross) * 100, 2) if gross > 0 else 0.0
        rows.append(
            {
                "platform": p["name"],
                "type": p["type"],
                "unit_price": round(price, 2),
                "monthly_sales": sales,
                "fee_per_order": fee_per_order,
                "net_per_order": net_per_order,
                "monthly_gross": round(gross, 2),
                "monthly_fees": monthly_fees,
                "monthly_net": monthly_net,
                "effective_fee_pct": effective_pct,
                "tax_handled": "是" if p["tax_handled"] else "否（自理）",
                "note": p["note"],
            }
        )
    rows.sort(key=lambda r: r["monthly_net"], reverse=True)
    return rows


def build_hobby_monetize_suite(
    workspace_root: str | Path,
    *,
    hobby: str = "咖啡",
    unit_price: float = 29.0,
    monthly_sales: int = 30,
    domain: str = "https://your-domain.example",
    currency: str = "USD",
    theme: str = "trust_light",
) -> dict[str, Any]:
    """Generate all 10 GitHub-inspired hobby monetization assets in one click."""
    theme_id = normalize_theme(theme, default="trust_light")
    css = get_theme_css(theme_id)
    hobby_name = str(hobby or "咖啡").strip() or "咖啡"
    price = max(1.0, round(float(unit_price or 29.0), 2))
    sales = max(1, int(monthly_sales or 30))
    base_domain = str(domain or "https://your-domain.example").strip().rstrip("/")
    curr = str(currency or "USD").strip().upper() or "USD"
    curr_sym = "¥" if curr == "CNY" else "$"

    scenario = _build_hobby_monetize_scenario({"hobby": hobby_name})
    sp = scenario["scenario_payload"]
    ladder = sp["monetization_ladder"]
    topics = sp["growth_7d_topics"]
    pitfalls = sp["beginner_pitfalls"]

    run_id = f"hms-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    slug = _safe_slug(hobby_name)
    out_dir = Path(workspace_root).resolve() / "data" / "hobby_monetize_kits" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    esc_hobby = html.escape(hobby_name)
    esc_domain = html.escape(base_domain)
    esc_audience = html.escape(sp["target_audience"])

    l1_name = ladder[0]["product"]
    l2_name = ladder[1]["product"]
    l3_name = ladder[2]["product"]
    l2_price = price
    l3_price = round(price * 5, 2)

    modules: list[dict[str, Any]] = []

    # 1. Storefront HTML (Honorboxx/honorbox)
    ld_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"{hobby_name} 数字产品橱窗",
            "itemListElement": [
                {"@type": "Product", "position": 1, "name": l1_name, "offers": {"@type": "Offer", "price": "0", "priceCurrency": curr}},
                {"@type": "Product", "position": 2, "name": l2_name, "offers": {"@type": "Offer", "price": str(l2_price), "priceCurrency": curr}},
                {"@type": "Product", "position": 3, "name": l3_name, "offers": {"@type": "Offer", "price": str(l3_price), "priceCurrency": curr}},
            ],
        },
        ensure_ascii=False,
    )
    store_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 零抽成静态橱窗</title>
<script type="application/ld+json">{ld_json}</script>
<style>{css}</style></head><body><div class="wrap">
{EDITABLE_TOOLBAR_HTML}
<div class="kicker">ZERO-FEE STOREFRONT · {THEME_LABELS[theme_id]}</div>
<h1>{esc_hobby} 爱好者专属数字产品橱窗</h1>
<p class="sub">面向：{esc_audience}。零平台抽成、无数据库依赖，直接托管于 GitHub Pages / Cloudflare Pages，把按钮链接替换为你的收款链接即可上线。</p>
<div class="grid">
  <div class="card"><span class="badge">L1 · 免费引流</span><strong>{html.escape(l1_name)}</strong><div class="price">{curr_sym}0</div><p class="muted">先建立信任、沉淀私域或邮件列表。</p><a class="btn" href="{esc_domain}/lead?utm_source=storefront&amp;utm_medium=l1">免费领取（替换链接）</a></div>
  <div class="card"><span class="badge">L2 · 核心标准品</span><strong>{html.escape(l2_name)}</strong><div class="price">{curr_sym}{l2_price:.0f}</div><p class="muted">一次性买断，可无限复用交付的清单与对比卡。</p><a class="btn" href="{esc_domain}/checkout/l2?utm_source=storefront&amp;utm_medium=l2">立即获取（替换支付链）</a></div>
  <div class="card"><span class="badge">L3 · 高客单陪跑</span><strong>{html.escape(l3_name)}</strong><div class="price">{curr_sym}{l3_price:.0f}</div><p class="muted">1v1 选型诊断与起步答疑，验证高客单需求。</p><a class="btn" href="./booking_card.html">预约诊断时段</a></div>
</div>
<h2>新手最常踩的 3 个坑（直接写进详情页首屏）</h2>
<div class="card">{"".join(f'<div>• {html.escape(p)}</div>' for p in pitfalls)}</div>
<footer>说明：所有链接与价格均为模板默认值，上线前请替换为你的真实收款页与交付地址。</footer>
</div></body></html>"""
    p1 = out_dir / "storefront.html"
    modules.append({
        "id": 1, "name": "静默零抽成橱窗页", "github_ref": "Honorboxx/honorbox",
        "github_url": "https://github.com/Honorboxx/honorbox",
        "file": p1.name, "path": str(p1), "bytes": _write_text(p1, store_html),
        "summary": "含 L1/L2/L3 产品卡 + Schema.org Product JSON-LD",
    })

    # 2. Link-in-Bio Page (HugoBlox/hugo-theme-link-in-bio)
    bio_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 自有 Link-in-Bio 主页</title>
<style>{css}
.bio-wrap{{max-width:480px;margin:0 auto;text-align:center}}
.avatar{{width:76px;height:76px;border-radius:999px;border:2px solid var(--gold);margin:0 auto 12px;display:grid;place-items:center;font-size:28px;background:var(--accent-soft)}}
.bio-link{{display:block;padding:13px 16px;margin:10px 0;border-radius:12px;border:1px solid var(--hair);background:var(--card);color:var(--ivory);text-decoration:none;font-weight:600}}
.bio-link.primary{{border-color:rgba(218,176,84,.68);background:var(--accent-soft);color:var(--accent-hi)}}
</style></head><body><div class="bio-wrap">
{EDITABLE_TOOLBAR_HTML}
<div class="avatar">✦</div>
<div class="kicker">OWNED LINK-IN-BIO</div>
<h1 style="font-size:24px">{esc_hobby} 实操笔记</h1>
<p class="sub">{esc_audience}</p>
<a class="bio-link primary" href="./lead_quiz.html">🎁 1 分钟自测：你现在该从哪一步开始？</a>
<a class="bio-link" href="./storefront.html">📦 查看全部清单与工具包（L1/L2/L3）</a>
<a class="bio-link" href="./pricing_calculator.html">🧮 算一算你的变现与投入 ROI</a>
<a class="bio-link" href="./booking_card.html">📅 预约 1v1 {esc_hobby} 选型诊断</a>
<a class="bio-link" href="{esc_domain}/newsletter?utm_source=bio">✉️ 订阅每周避坑周报</a>
<footer>自有静态页 · 零第三方追踪脚本</footer>
</div></body></html>"""
    p2 = out_dir / "link_in_bio.html"
    modules.append({
        "id": 2, "name": "自有 Link-in-Bio 聚合主页", "github_ref": "HugoBlox/hugo-theme-link-in-bio",
        "github_url": "https://github.com/HugoBlox/hugo-theme-link-in-bio",
        "file": p2.name, "path": str(p2), "bytes": _write_text(p2, bio_html),
        "summary": "移动端置顶引流钩子 + 橱窗/自测/预约一站聚合",
    })

    # 3. Interactive Pricing & ROI Calculator (rampstackco/claude-skills calculator-design)
    calc_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 透明分层定价与 ROI 测算器</title>
<style>{css}</style></head><body><div class="wrap">
<div class="kicker">TRANSPARENT PRICING CALCULATOR</div>
<h1>{esc_hobby} 产品定价与月收益测算器</h1>
<p class="sub">透明公式：月净收入 = (月访客 × 转化率 × 客单价) × (1 − 平台费率) − 固定月费。</p>
<div class="grid">
  <div class="card">
    <label>月访客数：<strong id="v-vis">1500</strong></label>
    <input id="vis" type="range" min="100" max="20000" step="100" value="1500">
    <label>转化率：<strong id="v-cvr">2.0%</strong></label>
    <input id="cvr" type="range" min="0.5" max="10" step="0.5" value="2">
    <label>L2 客单价（{curr_sym}）：<strong id="v-price">{l2_price:.0f}</strong></label>
    <input id="price" type="range" min="9" max="299" step="1" value="{int(l2_price)}">
    <label>收款通道</label>
    <select id="fee">
      <option value="0.029|0.30">Stripe 直连 (2.9% + 0.30)</option>
      <option value="0.05|0.50" selected>Lemon Squeezy / Polar (5% + 0.50)</option>
      <option value="0.10|0.50">Gumroad (10% + 0.50)</option>
    </select>
  </div>
  <div class="card">
    <span class="badge">实时测算结果</span>
    <div class="muted">预计月订单数</div><div class="price" id="o-orders">30 单</div>
    <div class="muted">预计月毛收入</div><div style="font-size:18px;font-weight:700" id="o-gross">—</div>
    <div class="muted">预计平台/通道费</div><div style="font-size:16px;color:#e0a870" id="o-fees">—</div>
    <div class="muted">预计月净到手</div><div class="price" style="color:var(--ok)" id="o-net">—</div>
  </div>
</div>
<footer>仅供定价与渠道测算参考，不构成任何收益承诺。</footer>
</div>
<script>
const sym = {json.dumps(curr_sym)};
const els = {{vis:document.getElementById('vis'),cvr:document.getElementById('cvr'),price:document.getElementById('price'),fee:document.getElementById('fee')}};
function upd(){{
  const vis=+els.vis.value, cvr=+els.cvr.value, price=+els.price.value;
  const [pct,fix]=els.fee.value.split('|').map(Number);
  const orders=Math.max(0,Math.round(vis*(cvr/100)));
  const gross=orders*price;
  const fees=orders*(price*pct+fix);
  const net=Math.max(0,gross-fees);
  document.getElementById('v-vis').textContent=vis;
  document.getElementById('v-cvr').textContent=cvr.toFixed(1)+'%';
  document.getElementById('v-price').textContent=price;
  document.getElementById('o-orders').textContent=orders+' 单';
  document.getElementById('o-gross').textContent=sym+gross.toFixed(2);
  document.getElementById('o-fees').textContent='-'+sym+fees.toFixed(2);
  document.getElementById('o-net').textContent=sym+net.toFixed(2);
}}
Object.values(els).forEach(e=>e.addEventListener('input',upd));upd();
</script></body></html>"""
    p3 = out_dir / "pricing_calculator.html"
    modules.append({
        "id": 3, "name": "透明定价与 ROI 测算器", "github_ref": "rampstackco/claude-skills (calculator-design)",
        "github_url": "https://github.com/rampstackco/claude-skills/blob/main/dist/pi/.agents/skills/calculator-design/SKILL.md",
        "file": p3.name, "path": str(p3), "bytes": _write_text(p3, calc_html),
        "summary": "滑块实时计算访客/转化/客单/通道费后的月净收入",
    })

    # 4. Interactive Quiz Funnel (formbricks/formbricks)
    quiz_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 需求自测与产品匹配问卷</title>
<style>{css}</style></head><body><div class="wrap">
<div class="kicker">QUIZ FUNNEL · LEAD QUALIFIER</div>
<h1>1 分钟自测：你现在适合哪一档「{esc_hobby}」方案？</h1>
<p class="sub">无代码交互问卷，根据 4 个选择自动推荐 L1/L2/L3 入口并支持导出本地 CSV 记录。</p>
<div class="card">
  <label>1. 你目前对「{esc_hobby}」的熟悉程度？</label>
  <select id="q1"><option value="0">纯新手，还没买装备/入门</option><option value="1">入门踩过坑，想系统化</option><option value="2">有基础，想快速拿到一对一诊断</option></select>
  <label>2. 你最头疼的问题是？</label>
  <select id="q2"><option value="0">不知道第一步怎么省钱避坑</option><option value="1">缺一份可照做的清单/对比表</option><option value="2">想有人帮我直接看方案并答疑</option></select>
  <label>3. 你愿意投入的时间？</label>
  <select id="q3"><option value="0">先花 5 分钟看看避坑卡</option><option value="1">花 1 个周末按清单实操</option><option value="2">每周固定推进并复盘</option></select>
  <label>4. 你的预算倾向？</label>
  <select id="q4"><option value="0">先看免费入门资料</option><option value="1">愿意为省时间的小工具包付费</option><option value="2">愿意为 1v1 陪跑加速付费</option></select>
  <button class="btn" type="button" onclick="calcQuiz()">查看推荐方案</button>
  <div id="res" class="muted" style="margin-top:8px"></div>
</div>
<footer>结果仅在浏览器本地计算，不会上传任何个人数据。</footer>
</div>
<script>
function calcQuiz(){{
  const s=+q1.value+ +q2.value+ +q3.value+ +q4.value;
  let tier='L1 · 免费入门指南', desc='建议先从避坑速查卡开始，验证兴趣与核心需求。', href='./storefront.html';
  if(s>=6){{tier='L3 · 1v1 选型诊断陪跑';desc='你的目标明确，直接预约诊断可最快避开弯路。';href='./booking_card.html';}}
  else if(s>=3){{tier='L2 · 系统避坑清单与对比卡';desc='最适合拿标准化工具包按顺序落地执行。';href='./storefront.html';}}
  document.getElementById('res').innerHTML='<strong style="color:#f0d79b">推荐：'+tier+'（总分 '+s+'/8）</strong><br>'+desc+' <a style="color:#f0d79b" href="'+href+'">前往对应入口 →</a>';
}}
</script></body></html>"""
    p4 = out_dir / "lead_quiz.html"
    modules.append({
        "id": 4, "name": "需求自测问卷漏斗页", "github_ref": "formbricks/formbricks",
        "github_url": "https://github.com/formbricks/formbricks",
        "file": p4.name, "path": str(p4), "bytes": _write_text(p4, quiz_html),
        "summary": "4 题本地评分自动匹配 L1/L2/L3 推荐入口",
    })

    # 5. UTM Attribution Matrix (dubinc/dub.link)
    utm_rows: list[dict[str, Any]] = []
    for ch_code, ch_name in _UTM_CHANNELS:
        for tier_idx, tier_label in enumerate(("l1", "l2", "l3"), start=1):
            short_code = f"{slug[:6]}-{ch_code}-{tier_label}"
            target_url = (
                f"{base_domain}/storefront.html"
                f"?utm_source={ch_code}&utm_medium=social&utm_campaign={slug}_launch&utm_content={tier_label}"
            )
            utm_rows.append({
                "short_code": short_code,
                "channel_code": ch_code,
                "channel_name": ch_name,
                "tier": tier_label.upper(),
                "target_url": target_url,
                "click_count": 0,
                "conversion_count": 0,
                "note": f"用于{ch_name}引流至 {tier_label.upper()} 入口",
            })
    p5_csv = out_dir / "utm_matrix.csv"
    p5_json = out_dir / "utm_matrix.json"
    b5 = _write_csv(
        p5_csv,
        ["short_code", "channel_code", "channel_name", "tier", "target_url", "click_count", "conversion_count", "note"],
        utm_rows,
    )
    b5 += _write_text(p5_json, json.dumps({"schema": f"{SCHEMA_VERSION}.utm", "count": len(utm_rows), "links": utm_rows}, ensure_ascii=False, indent=2))
    modules.append({
        "id": 5, "name": "UTM 归因短链矩阵", "github_ref": "dubinc/dub.link",
        "github_url": "https://github.com/dubinc/dub.link",
        "file": p5_csv.name, "path": str(p5_csv), "bytes": b5,
        "summary": f"{len(utm_rows)} 条全渠道归因链接（8 渠道 × 3 产品层级）",
    })

    # 6. Affiliate / Partner Commission Ledger (Refferq/Refferq)
    aff_rules = {
        "schema": f"{SCHEMA_VERSION}.affiliate_rules",
        "hobby": hobby_name,
        "cookie_window_days": 30,
        "default_commission_rate": 0.25,
        "tier_rates": {"L1": 0.0, "L2": 0.25, "L3": 0.15},
        "payout_threshold": 50.0,
        "currency": curr,
        "status_machine": ["pending_review", "approved", "paid", "reversed"],
        "anti_fraud_note": "自购不计佣；退款订单自动标记 reversed。",
    }
    aff_rows = [
        {"partner_id": "P001", "partner_name": "示例推荐官（待替换）", "tier": "L2", "order_amount": f"{l2_price:.2f}", "commission_rate": "0.25", "commission_amount": f"{round(l2_price * 0.25, 2):.2f}", "status": "pending_review", "payout_note": "满额月结"},
        {"partner_id": "P002", "partner_name": "示例社群主理人（待替换）", "tier": "L3", "order_amount": f"{l3_price:.2f}", "commission_rate": "0.15", "commission_amount": f"{round(l3_price * 0.15, 2):.2f}", "status": "pending_review", "payout_note": "确认交付后结算"},
    ]
    p6_csv = out_dir / "affiliate_ledger.csv"
    p6_json = out_dir / "affiliate_program_rules.json"
    b6 = _write_csv(p6_csv, ["partner_id", "partner_name", "tier", "order_amount", "commission_rate", "commission_amount", "status", "payout_note"], aff_rows)
    b6 += _write_text(p6_json, json.dumps(aff_rules, ensure_ascii=False, indent=2))
    modules.append({
        "id": 6, "name": "分销合伙人佣金台账", "github_ref": "Refferq/Refferq",
        "github_url": "https://github.com/Refferq",
        "file": p6_csv.name, "path": str(p6_csv), "bytes": b6,
        "summary": "L2 25% / L3 15% 分销规则 + 30 天归因与结算状态机",
    })

    # 7. 14-Day Cross-Platform Content Calendar + ICS (gitroomhq/postiz-app & inovector/mixpost)
    start_dt = date.today() + timedelta(days=1)
    cal_rows: list[dict[str, Any]] = []
    ics_lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Muse//HobbyMonetizeSuite//CN"]
    for i in range(14):
        d = start_dt + timedelta(days=i)
        t = topics[i % len(topics)]
        wave = "首轮验证" if i < 7 else "复盘放大/二轮变体"
        ch_code, ch_name = _UTM_CHANNELS[i % 4]
        utm_code = f"{slug[:6]}-{ch_code}-{'l1' if i % 3 == 0 else 'l2'}"
        title = f"[{wave}] {t['topic']}"
        cal_rows.append({
            "date": d.isoformat(),
            "day": f"D{i + 1}",
            "channel": ch_name,
            "angle": t["angle"],
            "title": title,
            "utm_code": utm_code,
            "status": "draft",
        })
        ds = d.strftime("%Y%m%d")
        de = (d + timedelta(days=1)).strftime("%Y%m%d")
        ics_lines.extend([
            "BEGIN:VEVENT",
            f"UID:{run_id}-d{i + 1}@muse.local",
            f"DTSTART;VALUE=DATE:{ds}",
            f"DTEND;VALUE=DATE:{de}",
            f"SUMMARY:{title}",
            f"DESCRIPTION:渠道={ch_name} | 角度={t['angle']} | UTM={utm_code}",
            "END:VEVENT",
        ])
    ics_lines.append("END:VCALENDAR")
    p7_csv = out_dir / "content_calendar_14d.csv"
    p7_ics = out_dir / "content_calendar.ics"
    b7 = _write_csv(p7_csv, ["date", "day", "channel", "angle", "title", "utm_code", "status"], cal_rows)
    b7 += _write_text(p7_ics, "\r\n".join(ics_lines) + "\r\n")
    modules.append({
        "id": 7, "name": "14 天多平台分发排期", "github_ref": "gitroomhq/postiz-app & inovector/mixpost",
        "github_url": "https://github.com/gitroomhq/postiz-app",
        "file": p7_ics.name, "path": str(p7_ics), "bytes": b7,
        "summary": "含 CSV 排期表 + 可直接导入手机/电脑日历的 .ics 文件",
    })

    # 8. Listmonk Newsletter Import & Welcome Series (knadh/listmonk)
    p8_csv = out_dir / "listmonk_import_template.csv"
    p8_json = out_dir / "welcome_series.json"
    b8 = _write_csv(
        p8_csv,
        ["email", "name", "attributes"],
        [{"email": "subscriber@example.com", "name": "示例订阅者（导入前删除）", "attributes": json.dumps({"source": "lead_quiz", "hobby": hobby_name}, ensure_ascii=False)}],
    )
    welcome_series = {
        "schema": f"{SCHEMA_VERSION}.listmonk_welcome",
        "hobby": hobby_name,
        "auto_sent": False,
        "emails": [
            {"seq": 1, "delay_days": 0, "subject": f"这是你的《{hobby_name}新手避坑速查卡》", "goal": "兑现 L1 承诺，引导回复一个最卡的问题"},
            {"seq": 2, "delay_days": 2, "subject": f"刚玩{hobby_name}时最容易白花钱的 3 个坑", "goal": "输出高价值避坑干货，建立专业信任"},
            {"seq": 3, "delay_days": 5, "subject": f"如果你不想自己拼碎片教程：{hobby_name}完整清单已整理好", "goal": "自然引出 L2 工具包或 L3 诊断预约"},
        ],
    }
    b8 += _write_text(p8_json, json.dumps(welcome_series, ensure_ascii=False, indent=2))
    modules.append({
        "id": 8, "name": "邮件订阅与 3 封欢迎序列", "github_ref": "knadh/listmonk",
        "github_url": "https://github.com/knadh/listmonk",
        "file": p8_json.name, "path": str(p8_json), "bytes": b8,
        "summary": "兼容 Listmonk 字段的导入 CSV + 3 封低打扰欢迎转化邮件",
    })

    # 9. 1v1 Diagnostic Booking Card & Intake (calcom/cal.com)
    booking_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 1v1 选型诊断预约卡</title>
<style>{css}</style></head><body><div class="wrap">
{EDITABLE_TOOLBAR_HTML}
<div class="kicker">DIAGNOSTIC BOOKING · CAL.COM PATTERN</div>
<h1>{esc_hobby} 1v1 选型诊断（30 分钟）</h1>
<p class="sub">避免无准备空聊：先填写下方 3 项背景，再点击预约日历链接锁定时间。</p>
<div class="card">
  <div><strong>交付内容：</strong>① 现状避坑诊断 ② 按预算精简装备/学习清单 ③ 未来 7 天执行顺序</div>
  <div><strong>参考定价：</strong>{curr_sym}{l3_price:.0f}（占位，按你实际工时调整）</div>
  <a class="btn" href="{esc_domain}/booking/30min?utm_source=booking_card">打开预约日历（替换为 Cal.com 链接）</a>
</div>
<h2>课前收集清单（直接发给预约者）</h2>
<div class="card">
  <div>1. 你目前的预算区间与使用场景是什么？</div>
  <div>2. 已经买过或试过哪些方案，哪里最不满意？</div>
  <div>3. 这次 30 分钟你最想解决的 1 个决定是什么？</div>
</div>
<footer>模板文件，不含真实日历账号或自动扣费。</footer>
</div></body></html>"""
    intake_md = f"# {hobby_name} 1v1 诊断课前收集表\n\n1. 当前阶段与使用场景：\n2. 已投入/计划预算区间：\n3. 遇到最卡的 1 个问题：\n4. 期望 30 分钟内拿到的决策结论：\n"
    p9_html = out_dir / "booking_card.html"
    p9_md = out_dir / "diagnostic_intake.md"
    b9 = _write_text(p9_html, booking_html) + _write_text(p9_md, intake_md)
    modules.append({
        "id": 9, "name": "1v1 诊断预约卡与课前表", "github_ref": "calcom/cal.com",
        "github_url": "https://github.com/calcom/cal.com",
        "file": p9_html.name, "path": str(p9_html), "bytes": b9,
        "summary": "L3 高客单预约卡 HTML + 课前收集 Markdown 表",
    })

    # 10. Global Payment Fee Comparison Matrix (600me/awesome-indie-global-payments-matrix)
    fee_rows = _calc_payment_matrix(price, sales)
    p10_csv = out_dir / "payment_fee_matrix.csv"
    p10_json = out_dir / "payment_fee_matrix.json"
    b10 = _write_csv(
        p10_csv,
        ["platform", "type", "unit_price", "monthly_sales", "fee_per_order", "net_per_order", "monthly_gross", "monthly_fees", "monthly_net", "effective_fee_pct", "tax_handled", "note"],
        fee_rows,
    )
    b10 += _write_text(p10_json, json.dumps({"schema": f"{SCHEMA_VERSION}.payment_fees", "currency": curr, "rows": fee_rows}, ensure_ascii=False, indent=2))
    best_row = fee_rows[0]
    modules.append({
        "id": 10, "name": "收款费率对比矩阵", "github_ref": "600me/awesome-indie-global-payments-matrix",
        "github_url": "https://github.com/600me/awesome-indie-global-payments-matrix",
        "file": p10_csv.name, "path": str(p10_csv), "bytes": b10,
        "summary": f"按 {curr_sym}{price:.0f}×{sales}单/月测算：净到手最高为 {best_row['platform']}（{curr_sym}{best_row['monthly_net']:.2f}）",
    })

    promo_copies = build_promo_copy_pack(hobby_name, l2_price, sp["target_audience"], curr_sym)
    promo_html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc_hobby} · 人话推广文案包</title><style>{css}</style></head><body><div class="wrap">
<div class="kicker">HUMAN PROMO COPY · {THEME_LABELS[theme_id]}</div>
<h1>{esc_hobby} · 3 版人话推广文案（不尴尬、直接复制发）</h1>
<div class="grid">{"".join(f'<div class="card"><span class="badge">{html.escape(c["channel"])}</span><p style="white-space:pre-line;margin:4px 0">{html.escape(c["text"])}</p><button class="btn" type="button" onclick="navigator.clipboard?.writeText(this.previousElementSibling.textContent);this.textContent=\'✓ 已复制\'">复制文案</button></div>' for c in promo_copies)}</div>
</div></body></html>"""
    p_promo = out_dir / "promo_copy_pack.html"
    _write_text(p_promo, promo_html)

    manifest = {
        "schema": SCHEMA_VERSION,
        "run_id": run_id,
        "hobby": hobby_name,
        "theme": theme_id,
        "theme_label": THEME_LABELS[theme_id],
        "promo_copy_path": str(p_promo),
        "promo_copies": promo_copies,
        "currency": curr,
        "unit_price": price,
        "monthly_sales": sales,
        "domain": base_domain,
        "output_dir": str(out_dir),
        "module_count": len(modules),
        "total_bytes": sum(m["bytes"] for m in modules),
        "best_payment_platform": best_row,
        "payment_matrix": fee_rows,
        "modules": modules,
        "honesty_note": "全部 10 个模块均为本地真实生成的可运行文件；收款链接、定价与订阅者信息需由你自行替换为真实值。",
    }
    manifest_path = out_dir / "MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    zip_path = out_dir / f"hobby_monetize_suite_{slug}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_p in sorted(out_dir.iterdir()):
            if file_p.is_file() and file_p.suffix != ".zip":
                zf.write(file_p, arcname=file_p.name)

    manifest["manifest_path"] = str(manifest_path)
    manifest["zip_path"] = str(zip_path)
    manifest["zip_bytes"] = zip_path.stat().st_size
    return manifest
