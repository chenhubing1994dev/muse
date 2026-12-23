"""Zero-dependency sellable standard product kit generator (璇玑 Atelier).

Builds a ready-to-list digital product pack directly from a Muse multi-perspective
``brief`` and ``color_grade``:
  - ``sop-checklist.md`` & ``sop-checklist.csv`` (Excel / Notion / Feishu ready)
  - ``roi-calculator.html`` (zero-CDN interactive time-saving & ROI estimator)
  - ``offer-stack.json`` (3-tier ladder with explicit placeholder price/URLs)
  - ``launch-readiness-gate.json`` (honest pre-launch readiness audit)
  - ``sales-page.html`` (zero-CDN single-page Atelier sales page)
"""
from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "muse.sellable_product_kit.v1"

_PALETTES: dict[str, dict[str, str]] = {
    "obsidian_gold": {
        "bg": "#0b0e14",
        "surface": "#121722",
        "surface_alt": "#171d2b",
        "border": "rgba(232, 200, 122, 0.22)",
        "accent": "#e8c87a",
        "accent_soft": "rgba(232, 200, 122, 0.12)",
        "text": "#f4efe3",
        "muted": "#9aa3b2",
        "warn": "#f0a96b",
    },
    "ink_vermilion": {
        "bg": "#111012",
        "surface": "#19171b",
        "surface_alt": "#221e24",
        "border": "rgba(219, 106, 86, 0.28)",
        "accent": "#e07a62",
        "accent_soft": "rgba(224, 122, 98, 0.14)",
        "text": "#f5efe6",
        "muted": "#a79f9a",
        "warn": "#f0b96b",
    },
    "celadon_jade": {
        "bg": "#0c1312",
        "surface": "#121d1b",
        "surface_alt": "#182724",
        "border": "rgba(130, 198, 178, 0.26)",
        "accent": "#82c6b2",
        "accent_soft": "rgba(130, 198, 178, 0.13)",
        "text": "#eef5f2",
        "muted": "#96aba5",
        "warn": "#e8c17a",
    },
    "moonlight_silver": {
        "bg": "#0e1017",
        "surface": "#151924",
        "surface_alt": "#1d2230",
        "border": "rgba(196, 209, 232, 0.24)",
        "accent": "#c4d1e8",
        "accent_soft": "rgba(196, 209, 232, 0.12)",
        "text": "#f2f5fa",
        "muted": "#9aa5b8",
        "warn": "#e8c17a",
    },
}


def _resolve_palette(color_grade: str) -> dict[str, str]:
    key = str(color_grade or "obsidian_gold").strip().lower()
    return _PALETTES.get(key, _PALETTES["obsidian_gold"])


def _build_sop_rows(brief: Mapping[str, Any]) -> list[dict[str, str]]:
    topic = str(brief.get("topic") or "标准化交付方案").strip()
    emphasis = [str(t).strip() for t in (brief.get("emphasis_tokens") or []) if str(t).strip()]
    emphasis_label = " / ".join(emphasis[:3]) if emphasis else "最小闭环"
    tempo = str(brief.get("pacing_tempo") or "steady").strip()
    perspectives = list(brief.get("perspectives") or [])
    scenes = list(brief.get("scenes") or [])
    fact_checks = [str(c).strip() for c in (brief.get("fact_check_checklist") or []) if str(c).strip()]

    rows: list[dict[str, str]] = [
        {
            "step": "01",
            "phase": "阶段一 · 定位与受众校准",
            "action": f"锁定「{topic}」单一目标人群与最痛场景，写清不适合的人群边界",
            "estimated_minutes": "15",
            "deliverable": "受众画像卡（1 页）",
            "status": "待开始",
        },
        {
            "step": "02",
            "phase": "阶段一 · 定位与受众校准",
            "action": f"提炼核心钩子与重点词（{emphasis_label}），设定交付节奏基调为 {tempo}",
            "estimated_minutes": "15",
            "deliverable": "核心卖点与口号清单",
            "status": "待开始",
        },
    ]

    step_idx = 3
    for p in perspectives[:4]:
        p_label = str(p.get("label") or p.get("role") or "视角").strip()
        p_q = str(p.get("question") or "").strip()
        p_take = str(p.get("takeaway") or "").strip()
        action_text = f"按「{p_label}」补齐内容：{p_q or p_take}"
        if p_take and p_q:
            action_text = f"按「{p_label}」回应「{p_q}」，落地结论：{p_take}"
        rows.append(
            {
                "step": f"{step_idx:02d}",
                "phase": "阶段二 · 多视角内容拆解",
                "action": action_text,
                "estimated_minutes": "20",
                "deliverable": f"{p_label}模块草稿",
                "status": "待开始",
            }
        )
        step_idx += 1

    for i, sc in enumerate(scenes[:4], start=1):
        s_title = str(sc.get("title") or f"分镜 {i}").strip()
        s_arch = str(sc.get("archetype") or "blueprint").strip()
        rows.append(
            {
                "step": f"{step_idx:02d}",
                "phase": "阶段三 · 分镜与工具化封装",
                "action": f"将分镜 {i}「{s_title}」（{s_arch}）转化为可照做的操作指令与核对项",
                "estimated_minutes": "15",
                "deliverable": f"模块 {i} 操作卡",
                "status": "待开始",
            }
        )
        step_idx += 1

    rows.extend(
        [
            {
                "step": f"{step_idx:02d}",
                "phase": "阶段四 · 上架前核验与收款配置",
                "action": "填入真实 L2/L3 定价、小报童/Gumroad/知识星球收款链接，并替换所有占位符",
                "estimated_minutes": "20",
                "deliverable": "已校验 offer-stack.json 与销售页",
                "status": "待开始",
            },
            {
                "step": f"{step_idx + 1:02d}",
                "phase": "阶段四 · 上架前核验与收款配置",
                "action": (
                    "执行事实核查：" + "；".join(fact_checks[:2])
                    if fact_checks
                    else "核对全部数字、案例与边界声明，剔除绝对化承诺用语"
                ),
                "estimated_minutes": "15",
                "deliverable": "上架自检通过记录",
                "status": "待开始",
            },
        ]
    )
    return rows


def _render_sop_markdown(topic: str, rows: list[dict[str, str]]) -> str:
    total_mins = sum(int(r["estimated_minutes"]) for r in rows if r["estimated_minutes"].isdigit())
    lines = [
        f"# {topic} · 可执行 SOP 清单",
        "",
        f"- 总步骤数：{len(rows)} 步",
        f"- 预估总耗时：约 {total_mins} 分钟（可按阶段分批完成）",
        "- 导入提示：同目录 `sop-checklist.csv` 可直接导入 Excel / Notion / 飞书多维表格。",
        "",
        "| 步骤序号 | 阶段 | 动作 | 预估耗时（分钟） | 产出物 | 完成状态 |",
        "| :--- | :--- | :--- | :---: | :--- | :---: |",
    ]
    for r in rows:
        lines.append(
            f"| {r['step']} | {r['phase']} | {r['action']} | {r['estimated_minutes']} | {r['deliverable']} | {r['status']} |"
        )
    lines.append("")
    return "\n".join(lines)


def _write_sop_csv(rows: list[dict[str, str]], csv_path: Path) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["步骤序号", "阶段", "动作", "预估耗时", "产出物", "完成状态"])
        for r in rows:
            writer.writerow(
                [
                    r["step"],
                    r["phase"],
                    r["action"],
                    f"{r['estimated_minutes']}分钟",
                    r["deliverable"],
                    r["status"],
                ]
            )


def _build_offer_stack(brief: Mapping[str, Any]) -> dict[str, Any]:
    topic = str(brief.get("topic") or "标准化交付方案").strip()
    emphasis = [str(t).strip() for t in (brief.get("emphasis_tokens") or []) if str(t).strip()]
    tagline = " · ".join(emphasis[:3]) if emphasis else "可复用 · 可落地 · 零空话"
    tiers = [
        {
            "tier": "L1",
            "name": f"免费引流钩子 · {topic[:16]}速查清单",
            "positioning": "低门槛信任建立，帮助潜在用户 5 分钟看懂卡点与最小启动动作",
            "deliverables": [
                "1 页核心避坑与自检卡（Markdown / PDF 导出版）",
                "交互式省时测算器体验链接",
                "3 个最常见半途而废原因对照",
            ],
            "placeholder_price_note": "免费引流（待确认是否需留资或关注领取）",
            "placeholder_checkout_url": "https://example.com/replace-with-l1-lead-magnet-url",
            "is_placeholder": True,
        },
        {
            "tier": "L2",
            "name": f"核心标准工具包 · {topic[:16]}实战套件",
            "positioning": "主打「拿到就能用」，适合个人创作者、自由职业者与小团队独立落地",
            "deliverables": [
                "分阶段可执行 SOP 清单（Markdown + CSV，可导 Excel/Notion/飞书）",
                "离线交互式省时 / ROI 测算器（roi-calculator.html）",
                "单页销售页与结构化报价阶梯模板（可直接二改上架）",
                "上架前自检闸门（launch-readiness-gate.json）",
            ],
            "placeholder_price_note": "占位价格区间：待填写真实定价（如小报童 / Gumroad / 知识星球单次买断价）",
            "placeholder_checkout_url": "https://example.com/replace-with-l2-product-checkout-url",
            "is_placeholder": True,
        },
        {
            "tier": "L3",
            "name": f"高客单代做 / 陪跑咨询 · {topic[:16]}定制交付",
            "positioning": "针对希望快速上线与拿到定制模板的团队或主理人，提供 1v1 诊断与代配置",
            "deliverables": [
                "包含 L2 全部标准资产",
                "1v1 业务场景诊断与专属流程裁剪",
                "上线前全套素材、报价页与收款链路联合复核",
            ],
            "placeholder_price_note": "占位价格：待根据交付工时与名额上限填写定制报价",
            "placeholder_checkout_url": "https://example.com/replace-with-l3-booking-or-consult-url",
            "is_placeholder": True,
        },
    ]
    return {
        "schema": "muse.offer_stack.v1",
        "topic": topic,
        "tagline": tagline,
        "tier_count": len(tiers),
        "all_placeholders": True,
        "tiers": tiers,
        "honesty_note": "本文件不含真实售价、成交额或虚构收款链接；上架前必须逐项替换为可核验的真实定价与购买入口。",
    }


def _build_launch_readiness_gate(
    brief: Mapping[str, Any],
    sop_rows: list[dict[str, str]],
    offer_stack: Mapping[str, Any],
) -> dict[str, Any]:
    topic = str(brief.get("topic") or "").strip()
    evidence = list(brief.get("evidence_snippets") or [])
    perspectives = list(brief.get("perspectives") or [])
    tiers = list(offer_stack.get("tiers") or [])

    audience_ok = len(topic) >= 6 and any(p.get("role") == "buyer" for p in perspectives)
    audience_score = 22 if audience_ok else 12

    tooling_ok = len(sop_rows) >= 8
    tooling_score = 25 if tooling_ok else 15

    evidence_ok = len(evidence) >= 1
    evidence_score = 20 if evidence_ok else 6

    all_placeholders = any(bool(t.get("is_placeholder")) for t in tiers)
    pricing_score = 5 if all_placeholders else 30

    overall_score = audience_score + tooling_score + evidence_score + pricing_score

    missing: list[str] = []
    if not evidence_ok:
        missing.append("补充至少 1 条真实案例、实操前后对比或可核验本地证据片段（evidence_snippets 为空）")
    if all_placeholders:
        missing.append("替换 offer-stack.json 与 sales-page.html 中的全部 placeholder_price_note 为真实定价")
        missing.append("替换全部 placeholder_checkout_url 为小报童 / Gumroad / 知识星球的真实收款或预约链接")
    if not audience_ok:
        missing.append("进一步收窄目标受众与具体使用场景，避免主题过于宽泛")
    missing.append("在销售页补齐售后说明、交付方式（网盘/在线文档/邮件）与更新频率承诺")

    checks = [
        {
            "key": "audience_specificity",
            "label": "受众具体度",
            "score": audience_score,
            "max_score": 25,
            "status": "pass" if audience_ok else "needs_work",
            "note": "已覆盖付费买家视角与明确主题" if audience_ok else "主题或买家痛点描述偏宽泛",
        },
        {
            "key": "actionable_tooling_completeness",
            "label": "可执行工具完整度",
            "score": tooling_score,
            "max_score": 25,
            "status": "pass" if tooling_ok else "needs_work",
            "note": f"已生成 {len(sop_rows)} 步 SOP（MD+CSV）、离线 ROI 测算器与单页销售页",
        },
        {
            "key": "case_evidence_slots",
            "label": "案例 / 证据槽位",
            "score": evidence_score,
            "max_score": 25,
            "status": "pass" if evidence_ok else "missing",
            "note": (
                f"已关联 {len(evidence)} 条本地文档 BM25 证据片段，仍建议补充真实用户反馈"
                if evidence_ok
                else "当前无本地证据片段，需补充真实实操结果或客户案例（禁止虚构）"
            ),
        },
        {
            "key": "pricing_and_checkout_readiness",
            "label": "真实定价与收款链接就绪度",
            "score": pricing_score,
            "max_score": 25,
            "status": "blocked_placeholder" if all_placeholders else "pass",
            "note": (
                "三级报价均处于 placeholder 占位状态，未接入真实收款链接"
                if all_placeholders
                else "已替换为真实定价与购买链接"
            ),
        },
    ]

    ready_to_list = (not all_placeholders) and evidence_ok and audience_ok and tooling_ok
    return {
        "schema": "muse.launch_readiness_gate.v1",
        "topic": topic,
        "overall_score": overall_score,
        "max_score": 100,
        "ready_to_list": ready_to_list,
        "checks": checks,
        "missing_before_launch": missing,
        "honesty_note": "自检闸门仅基于已落盘结构与真实配置判定，不虚构转化率或收益预期。",
    }


def _render_roi_calculator_html(topic: str, color_grade: str, palette: dict[str, str]) -> str:
    esc_topic = html.escape(topic)
    esc_grade = html.escape(color_grade)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · 省时与 ROI 测算器（璇玑 Atelier）</title>
<style>
  :root {{
    --bg: {palette["bg"]};
    --surface: {palette["surface"]};
    --surface-alt: {palette["surface_alt"]};
    --border: {palette["border"]};
    --accent: {palette["accent"]};
    --accent-soft: {palette["accent_soft"]};
    --text: {palette["text"]};
    --muted: {palette["muted"]};
    --warn: {palette["warn"]};
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 36px 18px 64px;
    background: radial-gradient(circle at 18% 0%, var(--accent-soft), transparent 48%), var(--bg);
    color: var(--text);
    font-family: "Noto Sans SC", "PingFang SC", system-ui, -apple-system, sans-serif;
    line-height: 1.6;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; }}
  .eyebrow {{
    display: inline-block; padding: 4px 12px; border-radius: 999px;
    border: 1px solid var(--border); background: var(--accent-soft);
    color: var(--accent); font-size: 12px; letter-spacing: 0.12em;
  }}
  h1 {{ font-size: 28px; margin: 14px 0 8px; letter-spacing: 0.01em; }}
  .subtitle {{ color: var(--muted); font-size: 14px; margin: 0 0 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 18px; }}
  .panel {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 22px;
  }}
  .field {{ margin-bottom: 18px; }}
  .field:last-child {{ margin-bottom: 0; }}
  .field-head {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 13.5px; margin-bottom: 6px; }}
  .field-head strong {{ color: var(--accent); font-variant-numeric: tabular-nums; font-size: 15px; }}
  input[type="range"] {{ width: 100%; accent-color: var(--accent); cursor: pointer; }}
  input[type="number"] {{
    width: 100%; padding: 9px 12px; border-radius: 10px;
    border: 1px solid var(--border); background: var(--surface-alt);
    color: var(--text); font-size: 14px;
  }}
  .kpis {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }}
  .kpi {{
    background: var(--surface-alt); border: 1px solid rgba(255,255,255,0.06);
    border-radius: 12px; padding: 14px;
  }}
  .kpi .label {{ color: var(--muted); font-size: 12px; }}
  .kpi .value {{ color: var(--accent); font-size: 24px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .kpi .unit {{ font-size: 12px; color: var(--muted); margin-left: 4px; font-weight: 400; }}
  .disclaimer {{
    margin-top: 20px; padding: 12px 16px; border-radius: 12px;
    border: 1px solid var(--border); background: rgba(240, 169, 107, 0.08);
    color: var(--warn); font-size: 12.5px;
  }}
  footer {{ margin-top: 22px; color: var(--muted); font-size: 12px; text-align: center; }}
</style>
</head>
<body>
<main class="wrap">
  <span class="eyebrow">璇玑 Atelier · 离线交互测算器 · {esc_grade}</span>
  <h1>{esc_topic} · 省时 / ROI 测算器</h1>
  <p class="subtitle">拖动滑块调整你的实际流程参数，离线浏览器即时计算每月与每年可释放的时间与对应估值。</p>

  <section class="grid">
    <div class="panel">
      <div class="field">
        <div class="field-head"><label for="minsPerRun">单次任务当前耗时（分钟）</label><strong id="minsVal">90 分钟</strong></div>
        <input id="minsPerRun" type="range" min="10" max="480" step="5" value="90"/>
      </div>
      <div class="field">
        <div class="field-head"><label for="saveRatio">预计流程节省比例</label><strong id="ratioVal">45%</strong></div>
        <input id="saveRatio" type="range" min="5" max="85" step="5" value="45"/>
      </div>
      <div class="field">
        <div class="field-head"><label for="monthlyFreq">每月执行频次（次 / 月）</label><strong id="freqVal">12 次</strong></div>
        <input id="monthlyFreq" type="range" min="1" max="120" step="1" value="12"/>
      </div>
      <div class="field">
        <div class="field-head"><label for="hourlyRate">时薪 / 等效人力单价（元 / 小时）</label></div>
        <input id="hourlyRate" type="number" min="0" max="100000" step="10" value="150"/>
      </div>
    </div>

    <div class="panel">
      <div class="kpis">
        <div class="kpi">
          <div class="label">每月节省小时数</div>
          <div class="value"><span id="monthHours">8.1</span><span class="unit">小时</span></div>
        </div>
        <div class="kpi">
          <div class="label">每年节省小时数</div>
          <div class="value"><span id="yearHours">97.2</span><span class="unit">小时</span></div>
        </div>
        <div class="kpi">
          <div class="label">每月对应价值估算</div>
          <div class="value">¥<span id="monthValue">1,215</span></div>
        </div>
        <div class="kpi">
          <div class="label">每年对应价值估算</div>
          <div class="value">¥<span id="yearValue">14,580</span></div>
        </div>
      </div>
      <div class="disclaimer">
        ⚠️ <strong>仅供参考估算，非收益承诺</strong>：实际节省幅度取决于团队熟练度、原始素材完整度与执行频率；时间价值不等同于直接现金收入。
      </div>
    </div>
  </section>

  <footer>零 CDN · 纯本地离线计算 · 数据不会上传至任何服务器</footer>
</main>
<script>
(function () {{
  const elMins = document.getElementById("minsPerRun");
  const elRatio = document.getElementById("saveRatio");
  const elFreq = document.getElementById("monthlyFreq");
  const elRate = document.getElementById("hourlyRate");

  function fmt(n, digits) {{
    return Number(n).toLocaleString("zh-CN", {{
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }});
  }}

  function recalc() {{
    const mins = Math.max(0, Number(elMins.value) || 0);
    const ratio = Math.min(95, Math.max(0, Number(elRatio.value) || 0));
    const freq = Math.max(0, Number(elFreq.value) || 0);
    const rate = Math.max(0, Number(elRate.value) || 0);

    document.getElementById("minsVal").textContent = mins + " 分钟";
    document.getElementById("ratioVal").textContent = ratio + "%";
    document.getElementById("freqVal").textContent = freq + " 次";

    const monthHours = (mins * (ratio / 100) * freq) / 60;
    const yearHours = monthHours * 12;
    const monthValue = monthHours * rate;
    const yearValue = yearHours * rate;

    document.getElementById("monthHours").textContent = fmt(monthHours, 1);
    document.getElementById("yearHours").textContent = fmt(yearHours, 1);
    document.getElementById("monthValue").textContent = fmt(Math.round(monthValue), 0);
    document.getElementById("yearValue").textContent = fmt(Math.round(yearValue), 0);
  }}

  [elMins, elRatio, elFreq, elRate].forEach(function (el) {{
    el.addEventListener("input", recalc);
    el.addEventListener("change", recalc);
  }});
  recalc();
}})();
</script>
</body>
</html>
"""


def _render_sales_page_html(
    brief: Mapping[str, Any],
    sop_rows: list[dict[str, str]],
    offer_stack: Mapping[str, Any],
    gate: Mapping[str, Any],
    color_grade: str,
    palette: dict[str, str],
) -> str:
    topic = str(brief.get("topic") or "标准化交付方案").strip()
    hook = str(brief.get("hook_angle") or "反常识切入 + 可立即执行的 3 步闭环").strip()
    emphasis = [str(t).strip() for t in (brief.get("emphasis_tokens") or []) if str(t).strip()]
    perspectives = list(brief.get("perspectives") or [])
    skeptic_note = next(
        (str(p.get("takeaway") or "") for p in perspectives if p.get("role") == "skeptic"),
        "步骤过重、缺乏即时反馈与可复用模板，是绝大多数尝试半途而废的根源。",
    )
    exec_note = next(
        (str(p.get("takeaway") or "") for p in perspectives if p.get("role") == "execution"),
        "先明确单一目标，用最小版本跑通首次闭环，再沉淀为长期复用模板。",
    )

    badges_html = "".join(
        f'<span class="badge">{html.escape(tok)}</span>' for tok in (emphasis[:4] or ["可执行 SOP", "离线测算器", "三级报价"])
    )
    tier_cards_html = ""
    for t in offer_stack.get("tiers") or []:
        items = "".join(f"<li>{html.escape(str(d))}</li>" for d in (t.get("deliverables") or []))
        tier_cards_html += f"""
        <article class="tier-card">
          <div class="tier-tag">{html.escape(str(t.get("tier", "")))}</div>
          <h3>{html.escape(str(t.get("name", "")))}</h3>
          <p class="tier-pos">{html.escape(str(t.get("positioning", "")))}</p>
          <p class="tier-price">{html.escape(str(t.get("placeholder_price_note", "")))}</p>
          <ul>{items}</ul>
          <a class="cta-btn" href="{html.escape(str(t.get("placeholder_checkout_url", "#")))}">查看 / 购买（占位链接，待替换）</a>
        </article>"""

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html.escape(topic)} · 璇玑 Atelier 产品页</title>
<style>
  :root {{
    --bg: {palette["bg"]};
    --surface: {palette["surface"]};
    --surface-alt: {palette["surface_alt"]};
    --border: {palette["border"]};
    --accent: {palette["accent"]};
    --accent-soft: {palette["accent_soft"]};
    --text: {palette["text"]};
    --muted: {palette["muted"]};
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0;
    background: radial-gradient(circle at 80% 0%, var(--accent-soft), transparent 44%), var(--bg);
    color: var(--text);
    font-family: "Noto Sans SC", "PingFang SC", system-ui, -apple-system, sans-serif;
    line-height: 1.7;
  }}
  .wrap {{ max-width: 1000px; margin: 0 auto; padding: 48px 20px 72px; }}
  .hero {{ padding: 40px 30px; background: var(--surface); border: 1px solid var(--border); border-radius: 20px; }}
  .eyebrow {{ font-size: 12px; letter-spacing: 0.14em; color: var(--accent); text-transform: uppercase; }}
  h1 {{ font-size: 32px; line-height: 1.3; margin: 12px 0; }}
  .lead {{ color: var(--muted); font-size: 15.5px; max-width: 720px; margin: 0 0 18px; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 22px; }}
  .badge {{
    padding: 4px 12px; border-radius: 999px; font-size: 12px;
    border: 1px solid var(--border); background: var(--accent-soft); color: var(--accent);
  }}
  .cta-btn {{
    display: inline-block; padding: 11px 20px; border-radius: 999px;
    background: var(--accent); color: #121212; font-weight: 700;
    text-decoration: none; font-size: 13.5px;
  }}
  section {{ margin-top: 32px; }}
  h2 {{ font-size: 21px; margin: 0 0 14px; color: var(--accent); }}
  .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 20px;
  }}
  .checklist {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }}
  .checklist li {{
    padding: 12px 14px; background: var(--surface-alt); border-radius: 12px;
    border: 1px solid rgba(255,255,255,0.06); font-size: 14px;
  }}
  .tiers {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }}
  .tier-card {{
    display: flex; flex-direction: column;
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 22px;
  }}
  .tier-tag {{ font-size: 12px; color: var(--accent); letter-spacing: 0.12em; font-weight: 700; }}
  .tier-card h3 {{ margin: 6px 0 8px; font-size: 17px; }}
  .tier-pos {{ color: var(--muted); font-size: 13px; margin: 0 0 10px; }}
  .tier-price {{
    padding: 8px 10px; border-radius: 8px; background: var(--accent-soft);
    color: var(--accent); font-size: 12.5px; margin: 0 0 12px;
  }}
  .tier-card ul {{ padding-left: 18px; margin: 0 0 18px; font-size: 13px; flex: 1; }}
  .faq details {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;
  }}
  .faq summary {{ cursor: pointer; font-weight: 600; font-size: 14.5px; }}
  .faq p {{ color: var(--muted); font-size: 13.5px; margin: 8px 0 0; }}
  .notice {{
    margin-top: 28px; padding: 14px 18px; border-radius: 12px;
    border: 1px dashed var(--border); color: var(--muted); font-size: 12.5px;
  }}
</style>
</head>
<body>
<main class="wrap">
  <header class="hero">
    <div class="eyebrow">璇玑 Atelier · 标准高价值交付包 · {html.escape(color_grade)}</div>
    <h1>{html.escape(topic)}</h1>
    <p class="lead">{html.escape(hook)}</p>
    <div class="badges">{badges_html}</div>
    <a class="cta-btn" href="#offers">查看三级报价方案（占位入口）</a>
  </header>

  <section class="two-col">
    <div class="card">
      <h2>常见痛点</h2>
      <p>{html.escape(skeptic_note)}</p>
    </div>
    <div class="card">
      <h2>解决方案</h2>
      <p>{html.escape(exec_note)}</p>
    </div>
  </section>

  <section>
    <h2>产品包包含清单</h2>
    <ul class="checklist">
      <li><strong>可执行 SOP 清单（{len(sop_rows)} 步）</strong>：含 `sop-checklist.md` 与 `sop-checklist.csv`，可直接导入 Excel / Notion / 飞书逐项打勾。</li>
      <li><strong>离线省时 / ROI 测算器</strong>：`roi-calculator.html` 零 CDN 本地打开即可测算每月/每年节省工时（仅供参考估算，非收益承诺）。</li>
      <li><strong>三级 Offer Stack 报价模板</strong>：`offer-stack.json` 覆盖 L1 引流钩子 → L2 核心工具包 → L3 代做/陪跑咨询。</li>
      <li><strong>诚实上架自检闸门</strong>：当前自检分 {gate["overall_score"]}/100，待补齐 {len(gate["missing_before_launch"])} 项后正式挂网。</li>
    </ul>
  </section>

  <section id="offers">
    <h2>三级报价阶梯（Offer Stack）</h2>
    <div class="tiers">{tier_cards_html}</div>
  </section>

  <section class="faq">
    <h2>常见问题 FAQ</h2>
    <details open>
      <summary>买回去真的不用额外装环境吗？</summary>
      <p>是的。SOP 支持直接用 Excel / Notion / 飞书打开，ROI 测算器与销售页均为零 CDN 单文件 HTML，双击浏览器即可离线运行。</p>
    </details>
    <details>
      <summary>测算器里的金额是保证能赚到的吗？</summary>
      <p>不是。测算器仅根据你填入的耗时、频次与等效时薪做时间价值估算，明确标记为「仅供参考估算，非收益承诺」。</p>
    </details>
    <details>
      <summary>为什么页面上的价格和按钮显示「占位」？</summary>
      <p>为避免虚构价格与死链，生成包默认采用显式占位符；上架前只需在 `offer-stack.json` 与本页替换为你真实的小报童 / Gumroad / 知识星球链接。</p>
    </details>
  </section>

  <p class="notice">声明：本页面为零 CDN 离线模板，不包含任何真实成交额、虚假评价或真实支付跳转。发布前请结合 `launch-readiness-gate.json` 完成核验。</p>
</main>
</body>
</html>
"""


def generate_sellable_product_kit(
    brief: Mapping[str, Any],
    out_dir: str | Path,
    *,
    color_grade: str = "obsidian_gold",
) -> dict[str, Any]:
    """Generate the complete 6-file sellable standard product kit in ``out_dir``."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "标准化交付方案").strip()
    palette = _resolve_palette(color_grade)

    sop_rows = _build_sop_rows(brief)
    sop_md_path = target / "sop-checklist.md"
    sop_csv_path = target / "sop-checklist.csv"
    sop_md_path.write_text(_render_sop_markdown(topic, sop_rows), encoding="utf-8")
    _write_sop_csv(sop_rows, sop_csv_path)

    roi_path = target / "roi-calculator.html"
    roi_path.write_text(_render_roi_calculator_html(topic, color_grade, palette), encoding="utf-8")

    offer_stack = _build_offer_stack(brief)
    offer_stack_path = target / "offer-stack.json"
    offer_stack_path.write_text(json.dumps(offer_stack, ensure_ascii=False, indent=2), encoding="utf-8")

    gate = _build_launch_readiness_gate(brief, sop_rows, offer_stack)
    gate_path = target / "launch-readiness-gate.json"
    gate_path.write_text(json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8")

    sales_page_path = target / "sales-page.html"
    sales_page_path.write_text(
        _render_sales_page_html(brief, sop_rows, offer_stack, gate, color_grade, palette),
        encoding="utf-8",
    )

    return {
        "schema": SCHEMA_VERSION,
        "topic": topic,
        "color_grade": color_grade,
        "output_dir": str(target),
        "sop_step_count": len(sop_rows),
        "sop_md_path": str(sop_md_path),
        "sop_csv_path": str(sop_csv_path),
        "roi_calculator_path": str(roi_path),
        "offer_stack_path": str(offer_stack_path),
        "offer_tier_count": offer_stack["tier_count"],
        "launch_gate_path": str(gate_path),
        "sales_page_path": str(sales_page_path),
        "readiness_score": gate["overall_score"],
        "ready_to_list": gate["ready_to_list"],
        "missing_before_launch_count": len(gate["missing_before_launch"]),
    }
