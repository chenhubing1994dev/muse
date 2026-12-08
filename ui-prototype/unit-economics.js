import { $, call, el, guarded, pre, readFile, table, toast } from "./omega-common.js";

$("ue-run").addEventListener("click", () => guarded($("ue-run"), async () => {
  let hypothesis;
  try { hypothesis = JSON.parse($("ue-input").value); } catch { throw new Error("JSON 格式错误"); }
  const data = await call("/omega/unit-economics/simulate", { body: { hypothesis } });
  const sim = data.simulation || {};
  const rows = Array.isArray(sim.scenarios) ? sim.scenarios : [];
  table($("ue-table"), rows, [["units", "销量"], ["net_contribution", "净贡献（" + (sim.currency || "") + "）"], [() => sim.verdict, "结论"], [() => sim.break_even_units, "保本销量"]]);
  pre($("ue-raw"), sim);
  $("ue-raw").classList.remove("hidden");
  toast("模拟完成（仅为假设模拟）", "ok");
}));

$("quote-run").addEventListener("click", () => guarded($("quote-run"), async () => {
  const file = await readFile($("quote-file"));
  const data = await call("/omega/quotes/extract", { body: { filename: file.name, content_base64: file.base64 } });
  const items = (data.extraction && data.extraction.line_items) || [];
  table($("quote-table"), items, [["description", "项目"], ["quantity", "数量"], ["unit", "单位"], ["unit_price", "单价"], ["confidence", "可信度"], ["source", "出处"]]);
  pre($("quote-raw"), data.extraction);
}));

function renderCommerceCards(container, cards) {
  container.replaceChildren();
  for (const c of cards) {
    const box = el("div", "", "vf-stat");
    box.append(el("small", c.label), el("b", c.value, c.tone || ""));
    container.append(box);
  }
}

async function refreshCommerceAndBridge() {
  const params = new URLSearchParams({ currency: "USD" });
  const plat = $("commerce-filter-platform").value.trim();
  const origin = $("commerce-filter-origin").value.trim();
  const vid = $("commerce-filter-video").value.trim();
  if (plat) params.set("platform", plat);
  if (origin) params.set("data_origin", origin);
  if (vid) params.set("video_plan_id", vid);

  const [comm, ext] = await Promise.all([
    call("/omega/commerce/summary?" + params.toString()),
    call("/omega/external-ai/status"),
  ]);
  const c = comm.commerce || {};
  const attr = c.video_attribution || {};
  const rec = c.ledger_reconciliation || {};
  const rev = attr.revenue_by_state_minor || {};
  $("commerce-updated-at").textContent = `数据更新时间：${attr.updated_at || "—"} · 来源分布：${JSON.stringify(attr.data_origin_breakdown || {})} · 对账：${rec.reconciliation_ok === false ? "存在差异" : "一致"}`;

  renderCommerceCards($("commerce-kpis"), [
    { label: "已归因视频", value: String(attr.attributed_video_count ?? 0), tone: "muted" },
    { label: "草稿 / 待人工发布", value: `${attr.draft_only_count ?? 0} 草稿 · ${attr.approved_for_manual_publish_count ?? 0} 已审`, tone: "muted" },
    { label: "线索 / 转化", value: `${attr.attributed_leads_count ?? 0} 线索 · ${attr.attributed_conversions_count ?? 0} 转化`, tone: "muted" },
    { label: "预估 / 未核实 (minor)", value: `${rev.estimated ?? 0} / ${rev.unverified ?? 0}`, tone: "warn" },
    { label: "已到账净收入 (USD)", value: `$${Number(attr.settled_net_major || 0).toFixed(2)} (退款 $${Number(attr.refunded_major || 0).toFixed(2)})`, tone: "ok" },
    { label: "成本 / ROI", value: `$${Number(attr.total_cost_major || 0).toFixed(2)} · ROI ${attr.settled_roi_ratio ?? "—"}`, tone: "muted" },
  ]);

  const auto = c.commercial_autonomy || {};
  const oppRanks = Array.isArray(auto.latest_ranked_opportunities) ? auto.latest_ranked_opportunities : [];
  const oppTable = $("commerce-opportunities-table");
  if (oppTable) {
    table(oppTable, oppRanks, [
      ["opportunity_id", "机会 ID"],
      ["topic", "候选主题"],
      ["recommended_workflow", "推荐流水线"],
      ["weighted_score", "综合评分"],
      ["evidence_source_count", "来源数"],
      [(r) => (r.vetoed ? `已否决(${(r.veto_reasons || []).join(",")})` : (r.already_produced_in_prior_round ? "已生产" : "可用")), "状态"],
    ]);
  }

  const ops = auto.operations_metrics || {};
  const opsContainer = $("commerce-autonomy-ops");
  if (opsContainer) {
    renderCommerceCards(opsContainer, [
      { label: "自主研究周期数", value: String(auto.cycle_count ?? 0), tone: "muted" },
      { label: "估算成本 (ESTIMATED)", value: `$${(Number(ops.total_estimated_cost_minor || 0) / 100).toFixed(2)}`, tone: "warn" },
      { label: "实测本地耗时 (OBSERVED)", value: `视频 ${ops.total_observed_video_seconds ?? 0}s · 产品 ${ops.total_observed_digital_seconds ?? 0}s`, tone: "muted" },
      { label: "云端账单 (INVOICED)", value: `$${(Number(ops.cloud_api_invoiced_minor || 0) / 100).toFixed(2)}`, tone: "muted" },
      { label: "已结算收入 (SETTLED)", value: (c.revenue_ledger && c.revenue_ledger.settled_revenue_display) || "US$0.00", tone: "ok" },
    ]);
  }

  const wfRuns = (c.commercial_workflows && Array.isArray(c.commercial_workflows.runs))
    ? c.commercial_workflows.runs
    : [];
  const wfTable = $("commerce-workflows-table");
  if (wfTable) {
    table(wfTable, wfRuns, [
      ["run_id", "Run ID"],
      ["workflow_id", "工作流"],
      ["status", "当前阶段"],
      ["human_review_status", "人工复核"],
      [(r) => (r.exported ? (r.export_publish_mode || "exported") : "未导出"), "导出包"],
      [(r) => r.delivery_receipt_id || "—", "交付回执"],
      [(r) => (r.break_even_units != null ? `${r.break_even_units} 单` : "—"), "保本假设"],
      ["settled_revenue_display", "已结算收入"],
    ]);
  }

  const rows = Array.isArray(attr.records) ? attr.records : [];
  if (!rows.length) {
    $("commerce-empty-state").classList.remove("hidden");
  } else {
    $("commerce-empty-state").classList.add("hidden");
  }
  table($("commerce-attribution-table"), rows, [
    ["video_plan_id", "视频 ID"],
    ["video_version", "版本"],
    ["platform", "平台"],
    ["data_origin", "数据来源"],
    ["publish_status", "发布审批状态"],
    ["campaign_id", "Campaign"],
    [(r) => (r.lead_ids || []).length, "线索数"],
    [(r) => (r.revenue_by_state_minor || {}).settled ?? 0, "已到账(minor)"],
    [(r) => (r.revenue_by_state_minor || {}).refunded ?? 0, "退款(minor)"],
  ]);

  const adapters = (c.platform_adapters && Array.isArray(c.platform_adapters.adapters))
    ? c.platform_adapters.adapters
    : [];
  table($("commerce-adapters-table"), adapters, [
    ["display_name", "平台"],
    ["account_status", "账号状态"],
    ["default_mode", "默认模式"],
    [(r) => (r.external_publish_authorized ? "已授权" : "未授权（仅草稿）"), "外部发布授权"],
    ["local_draft_count", "本地草稿数"],
  ]);

  pre($("commerce-ledger"), c);
  pre($("external-ai-status"), ext.external_ai || ext);
}

$("commerce-filter-platform").addEventListener("change", () => guarded($("commerce-refresh"), refreshCommerceAndBridge));
$("commerce-filter-origin").addEventListener("change", () => guarded($("commerce-refresh"), refreshCommerceAndBridge));
$("commerce-refresh").addEventListener("click", () => guarded($("commerce-refresh"), refreshCommerceAndBridge));
refreshCommerceAndBridge().catch((error) => toast("商业与桥接状态读取失败：" + error.message, "warn"));
