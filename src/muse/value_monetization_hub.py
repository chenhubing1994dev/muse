"""Muse Value & Wealth Flywheel Hub (创富与普惠价值飞轮引擎).

Helps creators, solo founders, and small teams turn real audience problems into
public utility and sustainable monetization under strict MuseCommander governance:

1. High-WTP Pain-Point & Niche Arbitrage Miner (`mine_high_wtp_pain_points`):
   - Deduplicates local research/opportunity signals via compiled Rust `SimHash64 + POPCNT`.
   - Ranks niches by `Pain Acuteness × Willingness-to-Pay × AI Delivery Leverage × Viral Demoability × Public Value`.
2. Good-Better-Best Offer Architect & Rust 25,000-Trial Monte Carlo Lab (`analyze_offer_and_monte_carlo`):
   - Designs a 4-rung Value Ladder (Free Public Utility -> Starter Asset -> Pro System -> B2B Retainer).
   - Quantifies Local-vs-SaaS annual cost savings for end users and runs 25,000 Monte Carlo trials
     via `muse.native_dsp.monte_carlo_profit_sweep_fast` (labeled `SIMULATION_NOT_FORECAST`).
3. Standalone Zero-CDN Interactive HTML Lead-Magnet Synthesizer (`forge_interactive_lead_magnet`):
   - Generates a sleek, self-contained HTML5 diagnostic calculator & personalized action checklist
     that genuinely helps users for free while converting high-intent leads without spam.
4. Omnichannel "1-Source-to-5-Assets" Viral Launch Packager (`forge_omnichannel_launch_pack`):
   - Produces human-reviewed drafts for Douyin/Shorts, Xiaohongshu 5-slide carousels, Bilibili deep-dives,
     public-value newsletters, and warm value-first B2B outreach.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import html
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Sequence


_CURATED_HIGH_VALUE_SIGNALS: tuple[dict[str, Any], ...] = (
    {
        "niche": "跨境电商与中小品牌多语种短视频降本",
        "pain_statement": "中小卖家每条产品视频外包需 ¥300–¥1500、排期 3 天，且缺乏粤语/多平台本地化钩子导致投流 ROI 低。",
        "target_buyer": "跨境/抖店/小红书商家与代运营小团队",
        "saas_monthly_equivalent_usd": 290.0,
        "pain_acuteness": 92,
        "willingness_to_pay": 90,
        "ai_delivery_leverage": 94,
        "viral_demoability": 91,
        "public_value": 88,
        "recommended_lead_magnet": "短视频完播率与单条获客成本（CAC）30秒自检计算器",
    },
    {
        "niche": "B2B 供应商复杂报价单审计与利润漏损拦截",
        "pain_statement": "采购与工程负责人面对几十页 PDF/Excel 报价单难以快速识别隐性加价与阶梯陷阱，单次误判损失数千元。",
        "target_buyer": "制造业采购、装修/工程工作室、独立咨询顾问",
        "saas_monthly_equivalent_usd": 350.0,
        "pain_acuteness": 94,
        "willingness_to_pay": 93,
        "ai_delivery_leverage": 89,
        "viral_demoability": 82,
        "public_value": 92,
        "recommended_lead_magnet": "采购报价水分与保本毛利安全线交互测算器",
    },
    {
        "niche": "专业创作者/知识博主「一源多用」全域内容资产化",
        "pain_statement": "医生、律师、技术专家有深厚干货但没时间剪片排版，长文无法自动变成高完播短片、小红书图卡与播客。",
        "target_buyer": "高客单价知识IP、独立顾问、垂类培训机构",
        "saas_monthly_equivalent_usd": 199.0,
        "pain_acuteness": 87,
        "willingness_to_pay": 88,
        "ai_delivery_leverage": 95,
        "viral_demoability": 93,
        "public_value": 90,
        "recommended_lead_magnet": "个人IP内容复利与私域转化率诊断仪",
    },
    {
        "niche": "隐私敏感团队本地化 AI 知识库与研究周报管家",
        "pain_statement": "律所、投研与研发小团队不敢把内部文档传上公有云，又急需带原文哈希溯源的竞品/文献深研简报。",
        "target_buyer": "精品投研机构、独立软件工作室、法务/合规顾问",
        "saas_monthly_equivalent_usd": 420.0,
        "pain_acuteness": 89,
        "willingness_to_pay": 92,
        "ai_delivery_leverage": 88,
        "viral_demoability": 84,
        "public_value": 91,
        "recommended_lead_magnet": "本地私有AI部署成本 vs 云端SaaS三年节省测算器",
    },
)


def _slugify(text: str) -> str:
    ascii_part = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    digest = hashlib.sha256(str(text or "muse").encode("utf-8")).hexdigest()[:8]
    return f"{ascii_part[:28]}-{digest}" if ascii_part else f"magnet-{digest}"


def _collect_local_workspace_signals(workspace_root: Path) -> list[dict[str, Any]]:
    """Harvest real local research & improvement problem statements without touching private User Track."""
    harvested: list[dict[str, Any]] = []
    imp_db = workspace_root / "data" / "improvements" / "muse.sqlite3"
    if imp_db.is_file():
        try:
            with sqlite3.connect(imp_db, timeout=3) as conn:
                rows = conn.execute(
                    "SELECT title, problem, priority FROM improvement_proposals ORDER BY updated_at DESC LIMIT 8"
                ).fetchall()
            for title, problem, prio in rows:
                t_s = str(title or "").strip()
                p_s = str(problem or "").strip()
                if len(t_s) >= 4:
                    base_score = max(68, min(92, int(prio or 70) + 18))
                    harvested.append({
                        "niche": t_s[:64],
                        "pain_statement": p_s[:220] or f"围绕「{t_s[:40]}」存在效率与可验证性缺口。",
                        "target_buyer": "技术团队与高效率创作者",
                        "saas_monthly_equivalent_usd": 180.0,
                        "pain_acuteness": base_score,
                        "willingness_to_pay": max(65, base_score - 4),
                        "ai_delivery_leverage": 90,
                        "viral_demoability": 83,
                        "public_value": 88,
                        "recommended_lead_magnet": f"「{t_s[:20]}」效率瓶颈自检与ROI测算小工具",
                        "origin": "local_improvement_store",
                    })
        except Exception:
            pass
    return harvested


def mine_high_wtp_pain_points(
    workspace_root: str | Path,
    *,
    focus_domain: str = "",
    custom_signals: Sequence[str] = (),
    limit: int = 6,
) -> dict[str, Any]:
    """Mine, SimHash-deduplicate, and rank high-WTP monetization & public-value opportunities."""
    from muse.native_dsp import cluster_texts_simhash_fast

    ws = Path(workspace_root).resolve()
    focus = " ".join(str(focus_domain or "").split()).strip()
    raw_pool: list[dict[str, Any]] = []

    if focus:
        raw_pool.append({
            "niche": f"{focus[:42]} · 自动化降本与高转化交付包",
            "pain_statement": f"在「{focus[:42]}」场景下，从业者普遍面临重复手工操作耗时长、获客信任成本高、缺乏标准化交付工具三大痛点。",
            "target_buyer": f"{focus[:24]}从业者、独立工作室与中小客户",
            "saas_monthly_equivalent_usd": 240.0,
            "pain_acuteness": 93,
            "willingness_to_pay": 91,
            "ai_delivery_leverage": 94,
            "viral_demoability": 90,
            "public_value": 92,
            "recommended_lead_magnet": f"{focus[:20]}投入产出比（ROI）与避坑自检仪",
            "origin": "operator_focus_synthesis",
        })

    for sig in custom_signals[:12]:
        s_clean = " ".join(str(sig or "").split()).strip()
        if len(s_clean) >= 4:
            raw_pool.append({
                "niche": s_clean[:56],
                "pain_statement": s_clean[:240],
                "target_buyer": "有明确效率与增长诉求的垂直受众",
                "saas_monthly_equivalent_usd": 210.0,
                "pain_acuteness": 88,
                "willingness_to_pay": 86,
                "ai_delivery_leverage": 91,
                "viral_demoability": 86,
                "public_value": 89,
                "recommended_lead_magnet": f"「{s_clean[:18]}」30秒诊断与定制方案生成器",
                "origin": "operator_signal",
            })

    raw_pool.extend(_collect_local_workspace_signals(ws))
    for item in _CURATED_HIGH_VALUE_SIGNALS:
        raw_pool.append({**item, "origin": "curated_market_archetype"})

    texts = [f"{r['niche']} {r['pain_statement']}" for r in raw_pool]
    cluster_ids, hashes, cluster_backend = cluster_texts_simhash_fast(texts, max_hamming_distance=12)

    seen_clusters: set[int] = set()
    ranked: list[dict[str, Any]] = []
    focus_tokens = {tok.lower() for tok in re.findall(r"[a-zA-Z0-9]{2,}|[\u4e00-\u9fff]{2,}", focus)}

    for row, cid, sh in zip(raw_pool, cluster_ids, hashes):
        if cid in seen_clusters:
            continue
        seen_clusters.add(cid)
        composite = round(
            0.26 * float(row["pain_acuteness"])
            + 0.26 * float(row["willingness_to_pay"])
            + 0.20 * float(row["ai_delivery_leverage"])
            + 0.14 * float(row["viral_demoability"])
            + 0.14 * float(row["public_value"]),
            1,
        )
        if focus_tokens:
            blob = f"{row['niche']} {row['pain_statement']}".lower()
            if any(tok in blob for tok in focus_tokens):
                composite = round(min(99.0, composite + 4.5), 1)
        annual_saas_saved = round(float(row["saas_monthly_equivalent_usd"]) * 12.0, 2)
        ranked.append({
            **row,
            "simhash64": f"{sh:016x}",
            "cluster_id": int(cid),
            "wealth_value_score": composite,
            "annual_client_saas_savings_usd": annual_saas_saved,
            "validation_48h_step": (
                f"发布 1 条 35 秒痛点对比短片 + 免费开放「{row['recommended_lead_magnet']}」，"
                "观察前 50 次工具互动中是否有 ≥3 位用户主动咨询定制或购买模板包。"
            ),
        })

    ranked.sort(key=lambda x: -float(x["wealth_value_score"]))
    top = ranked[: max(1, min(12, int(limit)))]
    return {
        "schema": "muse-pain-point-radar-v1",
        "epistemic_status": "ESTIMATED_OPPORTUNITY_RANKING",
        "dedup_backend": cluster_backend,
        "raw_signal_count": len(raw_pool),
        "unique_cluster_count": len(seen_clusters),
        "opportunities": top,
    }


def analyze_offer_and_monte_carlo(
    *,
    offer_title: str,
    target_buyer: str = "中小团队与独立创作者",
    starter_price_usd: float = 49.0,
    pro_price_usd: float = 249.0,
    retainer_price_usd: float = 1200.0,
    unit_delivery_cost_usd: float = 3.5,
    fixed_setup_cost_usd: float = 80.0,
    monthly_qualified_visitors: float = 1800.0,
    hours_per_month: float = 16.0,
    saas_monthly_replaced_usd: float = 260.0,
    trials: int = 25_000,
) -> dict[str, Any]:
    """Build a 4-rung Value Ladder + SaaS Arbitrage math + Rust 25k-trial Monte Carlo yield simulation."""
    from muse.native_dsp import monte_carlo_profit_sweep_fast

    clean_title = " ".join(str(offer_title or "Muse 高价值自动化交付包").split()).strip()[:100]
    p_starter = max(9.0, float(starter_price_usd))
    p_pro = max(p_starter * 2.0, float(pro_price_usd))
    p_retainer = max(p_pro * 2.5, float(retainer_price_usd))
    vis = max(50.0, float(monthly_qualified_visitors))
    hrs = max(2.0, float(hours_per_month))

    mc_starter = monte_carlo_profit_sweep_fast(
        trials=trials,
        seed=20261201,
        price=p_starter,
        unit_cost=unit_delivery_cost_usd,
        fixed_cost=fixed_setup_cost_usd,
        base_traffic=vis,
        conv_mean=0.028,
        conv_std=0.009,
        refund_rate=0.04,
        cac_per_visitor=0.0,
        hours_invested=hrs * 0.5,
        target_profit=1000.0,
    )
    mc_pro = monte_carlo_profit_sweep_fast(
        trials=trials,
        seed=20261202,
        price=p_pro,
        unit_cost=unit_delivery_cost_usd * 3.0,
        fixed_cost=fixed_setup_cost_usd,
        base_traffic=vis * 0.35,
        conv_mean=0.018,
        conv_std=0.006,
        refund_rate=0.03,
        cac_per_visitor=0.0,
        hours_invested=hrs,
        target_profit=2000.0,
    )
    mc_blended_p50 = round(mc_starter["p50_net_profit"] + mc_pro["p50_net_profit"], 2)
    mc_blended_p10 = round(mc_starter["p10_net_profit"] + mc_pro["p10_net_profit"], 2)
    mc_blended_p90 = round(mc_starter["p90_net_profit"] + mc_pro["p90_net_profit"], 2)
    blended_hourly = round((mc_starter["mean_net_profit"] + mc_pro["mean_net_profit"]) / hrs, 2)

    annual_saas = round(max(20.0, float(saas_monthly_replaced_usd)) * 12.0, 2)
    client_first_year_roi_multiple = round(annual_saas / max(1.0, p_pro), 1)

    value_ladder = [
        {
            "rung": "Tier 0 · 普惠引流层（免费为大众创造价值）",
            "price_usd": 0.0,
            "deliverable": f"《{clean_title}》零门槛交互式自检计算器 + 避坑清单",
            "user_value": "30 秒帮用户算清当前时间/资金漏损并给出 3 步立即可用改进建议",
            "creator_goal": "零广告费建立专业信任、沉淀精准高意向线索",
        },
        {
            "rung": "Tier 1 · 自助工具包（睡后边际复利）",
            "price_usd": round(p_starter, 2),
            "deliverable": "开箱即用工作流模板包 + 自动化脚本 + 实战手册（一次制作无限分发）",
            "user_value": f"省去 20+ 小时摸索试错，立即可在本地复现完整流程",
            "creator_goal": f"P50 模拟月净利 ${mc_starter['p50_net_profit']}（盈利概率 {mc_starter['prob_profitable']*100:.1f}%）",
        },
        {
            "rung": "Tier 2 · 旗舰系统版（核心利润锚点）",
            "price_usd": round(p_pro, 2),
            "deliverable": "垂直场景深度配置 + 全平台内容/视频母本套件 + 30天答疑更新",
            "user_value": f"首年即可替代约 ${annual_saas} 公有云 SaaS 订阅（客户约 {client_first_year_roi_multiple}x 节省回报）",
            "creator_goal": f"P50 模拟月净利 ${mc_pro['p50_net_profit']}（高确定性现金流主力）",
        },
        {
            "rung": "Tier 3 · 企业定制陪跑（高客单价灯塔）",
            "price_usd": round(p_retainer, 2),
            "deliverable": f"面向{target_buyer}的私有化部署、团队内训与按月代建顾问",
            "user_value": "零数据外泄风险，直接交付可验收业务结果",
            "creator_goal": "每月仅需服务 1–2 家灯塔客户即可拉升整体天花板并反哺标准版迭代",
        },
    ]

    return {
        "schema": "muse-offer-monte-carlo-v1",
        "epistemic_status": "SIMULATION_NOT_FORECAST",
        "offer_title": clean_title,
        "target_buyer": target_buyer,
        "value_ladder": value_ladder,
        "client_arbitrage": {
            "replaced_saas_annual_usd": annual_saas,
            "pro_tier_price_usd": round(p_pro, 2),
            "client_net_first_year_savings_usd": round(annual_saas - p_pro, 2),
            "client_roi_multiple": client_first_year_roi_multiple,
        },
        "monte_carlo_summary": {
            "trials_per_tier": int(mc_starter["trials"]),
            "backend": mc_starter["backend"],
            "starter_tier": mc_starter,
            "pro_tier": mc_pro,
            "combined_p10_usd": mc_blended_p10,
            "combined_p50_usd": mc_blended_p50,
            "combined_p90_usd": mc_blended_p90,
            "blended_effective_hourly_yield_usd": blended_hourly,
        },
        "kill_and_pivot_rules": [
            "若免费诊断工具前 100 次真实访问的完测率 < 25%，立即重写首屏痛点提问而非盲目投流。",
            "若 Tier 1 首周 30 位深度互动用户中付费转化 = 0，直接访谈前 5 位用户定位价格或信任异议。",
        ],
    }


def forge_interactive_lead_magnet_html(
    title: str,
    *,
    target_users: str = "创作者与中小团队",
    cta_offer_name: str = "完整自动化实战套件",
    cta_price_label: str = "$49 自助包 / $249 旗舰版",
) -> str:
    """Synthesize a crisp, zero-CDN, standalone interactive HTML5 ROI & bottleneck diagnostic micro-app."""
    esc_title = html.escape(str(title or "高价值工作流效率与ROI诊断仪")[:80])
    esc_users = html.escape(str(target_users or "创作者与中小团队")[:60])
    esc_offer = html.escape(str(cta_offer_name or "完整自动化实战套件")[:60])
    esc_price = html.escape(str(cta_price_label or "$49 自助包 / $249 旗舰版")[:48])

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{esc_title} · 免费交互诊断工具</title>
<style>
  :root {{
    --bg: #07090f;
    --surface: #101521;
    --surface-2: #161d2d;
    --border: #242e44;
    --text: #eef1f7;
    --muted: #98a3b8;
    --accent: #d8a94e;
    --jade: #42b896;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: radial-gradient(circle at 85% 12%, rgba(216,169,78,0.14), transparent 45%), var(--bg);
    color: var(--text);
    font: 16px/1.6 system-ui, -apple-system, "Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    padding: 32px 18px 64px;
  }}
  .wrap {{ max-width: 840px; margin: 0 auto; }}
  h1 {{ font-size: clamp(1.75rem, 4vw, 2.5rem); line-height: 1.15; letter-spacing: -0.02em; margin: 0 0 12px; }}
  .sub {{ color: var(--muted); max-width: 62ch; margin: 0 0 28px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }}
  .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 22px;
  }}
  label {{ display: flex; justify-content: space-between; font-weight: 600; margin-bottom: 6px; }}
  .val {{ color: var(--accent); font-variant-numeric: tabular-nums; }}
  input[type="range"] {{ width: 100%; accent-color: var(--accent); margin-bottom: 18px; cursor: pointer; }}
  .kpi-big {{
    font-size: 2.4rem;
    font-weight: 800;
    color: var(--jade);
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
    margin: 6px 0 14px;
  }}
  .row {{ display: flex; justify-content: space-between; padding: 8px 0; border-top: 1px solid var(--border); font-variant-numeric: tabular-nums; }}
  .steps {{ margin: 16px 0 0; padding-left: 20px; color: var(--text); }}
  .steps li {{ margin-bottom: 8px; }}
  .cta {{
    margin-top: 22px;
    background: var(--surface-2);
    border: 1px solid rgba(216,169,78,0.45);
    border-radius: 12px;
    padding: 18px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
  }}
  button {{
    background: var(--accent);
    color: #0b0e16;
    border: 0;
    border-radius: 8px;
    padding: 11px 18px;
    font: inherit;
    font-weight: 700;
    cursor: pointer;
    transition: transform 160ms cubic-bezier(0.22, 1, 0.36, 1), opacity 160ms cubic-bezier(0.22, 1, 0.36, 1);
  }}
  button:hover {{ transform: translateY(-1px); opacity: 0.94; }}
  .note {{ font-size: 0.875rem; color: var(--muted); margin-top: 18px; }}
</style>
</head>
<body>
  <main class="wrap">
    <h1>{esc_title}</h1>
    <p class="sub">专为 {esc_users} 打造的免费本地测算工具。拖动滑块即可实时评估您当前的隐性工时漏损、自动化可释放产值与优先破局步骤（纯本地浏览器计算，零隐私上传）。</p>
    <div class="grid">
      <section class="panel" aria-label="输入参数">
        <label for="hours">每周重复执行工时 <span class="val" id="hoursOut">14 小时</span></label>
        <input id="hours" type="range" min="2" max="60" value="14" />

        <label for="rate">您的目标有效时薪 ($) <span class="val" id="rateOut">$45 / 小时</span></label>
        <input id="rate" type="range" min="15" max="250" step="5" value="45" />

        <label for="outsource">每月外部工具或外包支出 ($) <span class="val" id="outsourceOut">$260 / 月</span></label>
        <input id="outsource" type="range" min="0" max="3000" step="20" value="260" />

        <label for="autoPct">标准化流程可接管比例 <span class="val" id="autoPctOut">75%</span></label>
        <input id="autoPct" type="range" min="30" max="90" step="5" value="75" />
      </section>

      <section class="panel" aria-label="诊断结果">
        <div>预计每年可释放净价值（估算）</div>
        <div class="kpi-big" id="annualSaved">$27,762</div>
        <div class="row"><span>每月可省下核心工时</span><strong id="savedHours">45.5 小时</strong></div>
        <div class="row"><span>隐性人力机会成本 / 月</span><strong id="laborLeak">$2,730</strong></div>
        <div class="row"><span>当前瓶颈评级</span><strong id="tierLabel">高潜杠杆区 · 建议立即模板化</strong></div>
        <ol class="steps" id="actionList">
          <li>将最耗时的前 2 个手工环节固化为标准输入模板。</li>
          <li>用本地一键质检脚本替代人工逐项核对，消除返工。</li>
          <li>把省出的核心精力集中投入高客单客户沟通与产品迭代。</li>
        </ol>
      </section>
    </div>

    <section class="cta">
      <div>
        <strong>想要直接复用验证过的 {esc_offer}？</strong>
        <div style="color:var(--muted)">包含完整模板、自动化脚本与实操指南（参考方案：{esc_price}）</div>
      </div>
      <button type="button" id="copyReportBtn">复制我的诊断报告</button>
    </section>
    <p class="note">注：本工具测算结果基于您输入的工时与成本参数生成（启发式估算，非收益承诺）。</p>
  </main>
  <script>
    const ids = ["hours", "rate", "outsource", "autoPct"];
    function recalc() {{
      const h = Number(document.getElementById("hours").value);
      const r = Number(document.getElementById("rate").value);
      const o = Number(document.getElementById("outsource").value);
      const p = Number(document.getElementById("autoPct").value) / 100;
      document.getElementById("hoursOut").textContent = h + " 小时";
      document.getElementById("rateOut").textContent = "$" + r + " / 小时";
      document.getElementById("outsourceOut").textContent = "$" + o + " / 月";
      document.getElementById("autoPctOut").textContent = Math.round(p * 100) + "%";
      const monthlyHours = h * 4.33;
      const savedH = monthlyHours * p;
      const monthlyLeak = monthlyHours * r;
      const annual = Math.round((savedH * r + o * 0.8) * 12);
      document.getElementById("savedHours").textContent = savedH.toFixed(1) + " 小时";
      document.getElementById("laborLeak").textContent = "$" + Math.round(monthlyLeak).toLocaleString();
      document.getElementById("annualSaved").textContent = "$" + annual.toLocaleString();
      document.getElementById("tierLabel").textContent = annual >= 20000
        ? "高潜复利区 · 强烈建议标准化改造"
        : (annual >= 8000 ? "稳健提效区 · 适合部署自助工具包" : "轻量起步区 · 先固化高频清单");
    }}
    ids.forEach((id) => document.getElementById(id).addEventListener("input", recalc));
    document.getElementById("copyReportBtn").addEventListener("click", async () => {{
      const txt = "【{esc_title}】预计每年可释放净价值：" + document.getElementById("annualSaved").textContent
        + "，每月节省工时：" + document.getElementById("savedHours").textContent;
      try {{
        await navigator.clipboard.writeText(txt);
        document.getElementById("copyReportBtn").textContent = "已复制诊断摘要 ✓";
      }} catch (_e) {{
        document.getElementById("copyReportBtn").textContent = txt;
      }}
    }});
    recalc();
  </script>
</body>
</html>
"""


def forge_interactive_lead_magnet(
    workspace_root: str | Path,
    *,
    title: str,
    target_users: str = "独立创作者与中小团队",
    cta_offer_name: str = "完整自动化交付套件",
    cta_price_label: str = "$49 自助包 / $249 旗舰版",
) -> dict[str, Any]:
    """Generate and persist a verified standalone HTML5 lead-magnet micro-app on local disk."""
    ws = Path(workspace_root).resolve()
    slug = _slugify(title)
    out_dir = ws / "data" / "commerce" / "lead_magnets" / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    html_text = forge_interactive_lead_magnet_html(
        title,
        target_users=target_users,
        cta_offer_name=cta_offer_name,
        cta_price_label=cta_price_label,
    )
    index_path = out_dir / "index.html"
    index_path.write_text(html_text, encoding="utf-8")
    sha256_hex = hashlib.sha256(index_path.read_bytes()).hexdigest()

    manifest = {
        "schema": "muse-lead-magnet-v1",
        "slug": slug,
        "title": str(title)[:100],
        "target_users": str(target_users)[:80],
        "html_path": str(index_path),
        "bytes": index_path.stat().st_size,
        "sha256": sha256_hex,
        "zero_cdn_offline_ready": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def forge_omnichannel_launch_pack(
    topic: str,
    *,
    lead_magnet_title: str,
    target_buyer: str = "中小团队与创作者",
    pro_price_usd: float = 249.0,
    annual_savings_usd: float = 3120.0,
) -> dict[str, Any]:
    """Build a 5-channel draft-only viral distribution & value-first outreach pack."""
    clean_t = " ".join(str(topic or "AI 自动化高价值工作流").split()).strip()[:80]
    lm_t = " ".join(str(lead_magnet_title or "免费ROI诊断小工具").split()).strip()[:60]
    return {
        "schema": "muse-omnichannel-launch-v1",
        "publish_policy": "draft_only_requires_human_review",
        "channels": {
            "douyin_shorts": {
                "label": "抖音 / YouTube Shorts（9:16 黄金3秒短片）",
                "hook_3s": f"同样做「{clean_t}」，为什么有人还在熬夜堆人力，有人已经把边际成本压到接近零？",
                "body_beats": [
                    "第1步：砍掉80%重复搬运，把核心诊断逻辑做成零门槛交互工具免费送给大家。",
                    f"第2步：用真实测算帮客户一年省下约 ${annual_savings_usd:.0f} 外部订阅与返工费。",
                    f"置顶评论区已放好免费的《{lm_t}》，30秒算清你的提效空间！",
                ],
            },
            "xiaohongshu_carousel": {
                "label": "小红书（3:4 高收藏 5 图干货卡）",
                "slides": [
                    f"P1 封面：别再盲目内卷了！「{clean_t}」高复利闭环拆解",
                    "P2 误区对比：卖廉价时间（越忙越穷） vs 做标准化工具资产（一次构建多次复用）",
                    f"P3 算账时刻：本地自动化工作流 vs 每年 ${annual_savings_usd:.0f} 公有云订阅账单",
                    "P4 实操清单：痛点验证 -> 免费诊断器获客 -> 三档阶梯交付",
                    f"P5 福利自取：整理好了《{lm_t}》离线版，直接拿去测算避坑",
                ],
            },
            "bilibili_youtube_deep": {
                "label": "Bilibili / YouTube（16:9 深度实测长视频）",
                "chapters": [
                    f"00:00 反常识开场：「{clean_t}」最大的利润漏损点在哪？",
                    "01:30 第一性原理拆解与真实架构演示",
                    "04:45 现场用 25,000 次蒙特卡洛压力测试算清保本线与真实时薪",
                    f"07:20 免费开源/公开《{lm_t}》使用演示与完整工程包说明",
                ],
            },
            "public_value_newsletter": {
                "label": "公众号 / 社群公开课（普惠价值长文）",
                "headline": f"实测拆解：如何围绕「{clean_t}」构建既帮大家省钱、又能持续正现金流的最小闭环",
                "core_gift": f"文末附零门槛《{lm_t}》，无需注册即可本地自测。",
            },
            "warm_b2b_outreach": {
                "label": "B2B 顾问式破冰私信（价值先行·零骚扰）",
                "dm_template": (
                    f"您好！最近在深入研究{target_buyer}在「{clean_t}」上的降本路径，"
                    f"顺手做了一个纯本地免费的《{lm_t}》。刚用贵司常见场景跑了一组基线，"
                    f"发现每年大约有 ${annual_savings_usd:.0f} 的工具/工时压缩空间。"
                    f"工具文件直接发您免费自测；如果后续需要现成的标准化套件（${pro_price_usd:.0f} 买断制），随时交流！"
                ),
            },
        },
    }


def run_wealth_flywheel_blueprint(
    workspace_root: str | Path,
    *,
    topic: str,
    target_buyer: str = "独立创作者与中小团队",
    starter_price_usd: float = 49.0,
    pro_price_usd: float = 249.0,
    monthly_visitors: float = 1800.0,
    hours_per_month: float = 16.0,
    language: str = "zh-CN",
) -> dict[str, Any]:
    """Execute the full Muse Wealth & Public-Value Flywheel in one Commander-governed run."""
    from muse.deep_cognition import run_dialectical_tribunal
    from muse.video_visual_archetypes import craft_domain_retention_scenes

    ws = Path(workspace_root).resolve()
    clean_topic = " ".join(str(topic or "").split()).strip()[:120] or "AI 视频与自动化数字资产变现"

    pain_radar = mine_high_wtp_pain_points(ws, focus_domain=clean_topic, limit=4)
    top_opp = pain_radar["opportunities"][0]
    tribunal = run_dialectical_tribunal(
        f"{clean_topic}：如何同时为用户创造真实可衡量价值并实现高时薪复利变现",
        context=top_opp["pain_statement"],
        use_local_llm=True,
        workspace=ws,
    )
    economics = analyze_offer_and_monte_carlo(
        offer_title=clean_topic,
        target_buyer=target_buyer or top_opp["target_buyer"],
        starter_price_usd=starter_price_usd,
        pro_price_usd=pro_price_usd,
        monthly_qualified_visitors=monthly_visitors,
        hours_per_month=hours_per_month,
        saas_monthly_replaced_usd=float(top_opp.get("saas_monthly_equivalent_usd", 260.0)),
    )
    lead_magnet_title = str(top_opp.get("recommended_lead_magnet") or f"{clean_topic[:20]}ROI与效率诊断仪")
    lead_magnet = forge_interactive_lead_magnet(
        ws,
        title=lead_magnet_title,
        target_users=target_buyer,
        cta_offer_name=f"{clean_topic[:24]}实战套件",
        cta_price_label=f"${starter_price_usd:.0f} 自助包 / ${pro_price_usd:.0f} 旗舰版",
    )
    launch_pack = forge_omnichannel_launch_pack(
        clean_topic,
        lead_magnet_title=lead_magnet_title,
        target_buyer=target_buyer,
        pro_price_usd=pro_price_usd,
        annual_savings_usd=float(economics["client_arbitrage"]["replaced_saas_annual_usd"]),
    )
    video_storyboard = craft_domain_retention_scenes(clean_topic, platform="douyin", language=language)

    run_id = f"wf-{uuid.uuid4().hex[:12]}"
    record = {
        "schema": "muse-wealth-flywheel-run-v1",
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "topic": clean_topic,
        "target_buyer": target_buyer,
        "language": language,
        "epistemic_status": "SIMULATION_AND_DRAFT_ASSETS",
        "pain_radar": pain_radar,
        "deep_cognition": tribunal,
        "offer_and_monte_carlo": economics,
        "lead_magnet": lead_magnet,
        "omnichannel_launch_pack": launch_pack,
        "ready_video_storyboard": video_storyboard,
    }

    flywheel_dir = ws / "data" / "commerce" / "wealth_flywheel"
    flywheel_dir.mkdir(parents=True, exist_ok=True)
    (flywheel_dir / f"{run_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    with (flywheel_dir / "runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "run_id": run_id,
            "created_at": record["created_at"],
            "topic": clean_topic,
            "target_buyer": target_buyer,
            "blended_p50_usd": economics["monte_carlo_summary"]["combined_p50_usd"],
            "hourly_yield_usd": economics["monte_carlo_summary"]["blended_effective_hourly_yield_usd"],
            "lead_magnet_slug": lead_magnet["slug"],
            "lead_magnet_html_path": lead_magnet["html_path"],
        }, ensure_ascii=False) + "\n")

    return record


def get_wealth_flywheel_overview(workspace_root: str | Path, *, focus_domain: str = "") -> dict[str, Any]:
    """Read-only snapshot of recent Wealth Flywheel runs and live Pain-Point Radar."""
    ws = Path(workspace_root).resolve()
    flywheel_dir = ws / "data" / "commerce" / "wealth_flywheel"
    recent_runs: list[dict[str, Any]] = []
    runs_jsonl = flywheel_dir / "runs.jsonl"
    if runs_jsonl.is_file():
        lines = [ln.strip() for ln in runs_jsonl.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        for ln in reversed(lines[-15:]):
            try:
                recent_runs.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
    latest_detail = None
    if recent_runs:
        detail_p = flywheel_dir / f"{recent_runs[0]['run_id']}.json"
        if detail_p.is_file():
            try:
                latest_detail = json.loads(detail_p.read_text(encoding="utf-8"))
            except Exception:
                latest_detail = None

    radar = mine_high_wtp_pain_points(ws, focus_domain=focus_domain, limit=6)
    return {
        "schema": "muse-wealth-flywheel-overview-v1",
        "recent_runs": recent_runs,
        "latest_run_detail": latest_detail,
        "live_pain_radar": radar,
    }
