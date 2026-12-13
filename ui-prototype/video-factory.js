import { $, call, el, guarded, pre, readFile, table, toast } from "./omega-common.js";
import {
  COMFYUI_START_CONFIRMATION_TOKEN,
  HUMAN_REVIEW_CONFIRMATION_TOKEN,
  PACKAGE_BUILD_CONFIRMATION_TOKEN,
  PRODUCE_CONFIRMATION_TOKEN,
  REWORK_CONFIRMATION_TOKEN,
  VRAM_COORDINATE_CONFIRMATION_TOKEN,
  formatQaReviewPanel,
  formatShotRows,
  formatTelemetryCards,
  formatTierRows,
  formatVersionComparison,
  formatVramCoordinationPanel,
  normalizeTemplateOptions,
  selectVideoRun,
  validateComfyuiStartInput,
  validateHumanReviewInput,
  validateOneClickProduceInput,
  validateReworkInput,
  validateVramCoordinateInput,
} from "./video-factory-logic.js";

let latestTelemetry = null;
let selectedPlanId = "";

$("vf-run").addEventListener("click", () => guarded($("vf-run"), async () => {
  const topic = $("vf-topic").value.trim();
  if (!topic) throw new Error("请先填写视频主题");
  const data = await call("/omega/film/plan", { body: { topic } });
  const manifest = data.manifest || {};
  const dag = $("vf-dag");
  dag.replaceChildren();
  for (const name of manifest.dag || []) {
    const node = (manifest.nodes || {})[name] || {};
    dag.append(el("span", name + " · " + (node.status || "?"), node.status || ""));
  }
  const nodes = manifest.nodes || {};
  table($("vf-hooks"), ((nodes.hook_matrix || {}).output || {}).top || [], [["hook_id", "编号"], ["line_yue", "粤语钩子"], ["visual_interrupt", "视觉打断"], ["score", "评分"]]);
  table($("vf-shots"), (nodes.shot_director || {}).output || [], [["shot_id", "镜头"], ["size", "景别"], ["focal_length_mm", "焦段"], ["camera_move", "运镜"], ["lighting", "布光"]]);
  const submitted = await call("/studio/render", { body: {
    topic: topic.slice(0, 160),
    style: "hk-retro",
    narration_style: "yujie_canto",
    aspect_ratio: $("vf-aspect").value,
    duration_seconds: Number($("vf-duration").value),
    research_text: "",
    inspiration: "港式霓虹、克制懸念、自然粵語旁白；所有事實需經核對。",
  }});
  const job = submitted.job || {};
  const result = job.result || {};
  pre($("vf-submission"), {
    job_id: job.id,
    status: job.status,
    stage: job.stage,
    approval_task_id: result.approval_task_id,
    attempt_id: result.attempt_id,
    dispatch_authority: result.dispatch_authority,
    gpu_execution: result.gpu_execution,
    artifact_paths: result.artifact_paths,
    next_step: "到主控台「任务中心 → Video Admission」批准这一次生成；批准前不会启动 GPU。",
  });
  toast(job.status === "waiting_approval" ? "制作包已提交 Commander 待审批队列" : "制作请求状态：" + (job.status || "unknown"), job.status === "waiting_approval" ? "ok" : "info");
}));

$("vf-retention").addEventListener("click", () => guarded($("vf-retention"), async () => {
  const file = await readFile($("vf-retention-file"));
  const data = await call("/omega/film/retention", { body: { csv_text: file.text(), hook_id: $("vf-hook-id").value.trim(), video_id: $("vf-video-id").value.trim() } });
  pre($("vf-retention-result"), data);
}));

function renderCards(container, cards) {
  container.replaceChildren();
  for (const card of cards) {
    const box = el("div", "", "vf-stat");
    box.append(el("small", card.label), el("b", card.value, card.tone || ""));
    container.append(box);
  }
}

function updateTargetSummary() {
  const plan = $("vf-rw-plan").value.trim() || "未选择";
  const scene = $("vf-rw-scene").value.trim() || "未选择";
  const operator = $("vf-rw-approver").value.trim() || "未填写";
  $("vf-rw-target-summary").textContent = `当前返工目标：视频 ${plan} · 镜头 ${scene} · 操作者 ${operator}（将生成新版本，不覆盖原片）`;
}

function renderSelectedRun(run) {
  const emptyNode = $("vf-empty-state");
  if (!run) {
    emptyNode.classList.remove("hidden");
    table($("vf-shot-table"), [], [["scene_id", "镜头 ID"], ["scene_name", "镜头名称"], ["shot_source", "来源"]]);
    table($("vf-versions-table"), [], [["version_label", "版本"], ["scene_id", "修改镜头"], ["revision_reason", "原因"]]);
    $("vf-compare-wrap").classList.add("hidden");
    pre($("vf-compare-meta"), "暂无视频版本可对比");
    updateTargetSummary();
    return;
  }
  emptyNode.classList.add("hidden");
  selectedPlanId = run.plan_id;
  $("vf-rw-plan").value = run.plan_id;

  const shotRows = formatShotRows(run);
  const shotTable = $("vf-shot-table");
  table(shotTable, shotRows, [
    ["video_id", "视频 ID"],
    ["version_count", "版本数"],
    ["scene_id", "镜头 ID"],
    ["scene_name", "镜头名称"],
    ["shot_source", "生成来源"],
    ["prompt", "提示词"],
    ["actual_frames", "帧数"],
    ["resolution", "分辨率"],
    ["generation_time_seconds", "耗时"],
    ["vram_peak_gib", "显存峰值"],
    ["qa_text", "质检"],
  ]);
  const tbody = shotTable.querySelector("tbody");
  if (tbody) {
    Array.from(tbody.querySelectorAll("tr")).forEach((tr, idx) => {
      const row = shotRows[idx];
      if (!row) return;
      tr.addEventListener("click", () => {
        $("vf-rw-scene").value = row.scene_id;
        updateTargetSummary();
        toast(`已选中返工镜头：${row.scene_id}`, "info");
      });
    });
  }
  if (shotRows.length && !shotRows.some((s) => s.scene_id === $("vf-rw-scene").value.trim())) {
    $("vf-rw-scene").value = shotRows[0].scene_id;
  }

  const cmp = formatVersionComparison(run);
  table($("vf-versions-table"), cmp.rows, [
    ["version_label", "版本"],
    ["created_at", "生成时间"],
    ["scene_id", "修改镜头"],
    ["revision_reason", "修改原因"],
    ["original_scene_sha256", "原镜头哈希"],
    ["new_scene_sha256", "新镜头/成片哈希"],
    ["untouched_text", "未改镜头一致性"],
    ["ffprobe_text", "FFprobe"],
    ["decode_text", "完整解码"],
  ]);

  const compareWrap = $("vf-compare-wrap");
  if (cmp.original && cmp.original.preview_url) {
    compareWrap.classList.remove("hidden");
    $("vf-compare-orig").src = cmp.original.preview_url;
    $("vf-download-orig").href = cmp.original.download_url || cmp.original.preview_url;
    const zipEl = $("vf-download-zip");
    const qaPanel = formatQaReviewPanel(run);
    if (zipEl) {
      if (run.package_download_url && !qaPanel.qa_blocked) {
        zipEl.href = run.package_download_url;
        zipEl.textContent = qaPanel.final_qualified_product
          ? "下载最终合格产品 ZIP (FINAL_QUALIFIED)"
          : `下载待审核产品 ZIP (${qaPanel.overall_status})`;
        zipEl.classList.remove("hidden");
      } else {
        zipEl.removeAttribute("href");
        zipEl.classList.add("hidden");
      }
    }
    if (cmp.latestRework && cmp.latestRework.preview_url) {
      $("vf-compare-new").src = cmp.latestRework.preview_url;
      $("vf-download-new").href = cmp.latestRework.download_url || cmp.latestRework.preview_url;
    } else {
      $("vf-compare-new").removeAttribute("src");
      $("vf-download-new").removeAttribute("href");
    }
  } else {
    compareWrap.classList.add("hidden");
  }
  const qaPanel = formatQaReviewPanel(run);
  const badgeEl = $("vf-qa-status-badge");
  if (badgeEl) badgeEl.textContent = qaPanel.overall_status;
  const bannerEl = $("vf-qa-banner");
  if (bannerEl) {
    bannerEl.textContent = qaPanel.qa_blocked
      ? `阻断交付 [${qaPanel.overall_status}]：${qaPanel.overall_label}`
      : (qaPanel.final_qualified_product
        ? `已达标 [FINAL_QUALIFIED]：技术门禁与人工视听审核全部通过，可下载最终合格产品。`
        : `待人工审核 [${qaPanel.overall_status}]：${qaPanel.overall_label}（缺少：${qaPanel.required_human_items.join(" / ") || "人工审核确认"}）`);
  }
  if ($("vf-qa-cards")) renderCards($("vf-qa-cards"), qaPanel.cards);
  if ($("vf-qa-blockers-table")) {
    table($("vf-qa-blockers-table"), qaPanel.blocker_rows, [
      ["category", "阻断类别"],
      ["code", "错误码"],
      ["scene_id", "对应镜头"],
      ["message", "阻断说明"],
    ]);
  }
  const buildBtn = $("vf-pkg-build");
  if (buildBtn) {
    buildBtn.disabled = !qaPanel.can_build_final_package;
  }

  pre($("vf-compare-meta"), {
    plan_id: run.plan_id,
    overall_status: qaPanel.overall_status,
    final_qualified_product: qaPanel.final_qualified_product,
    original_final_sha256: run.final_mp4_sha256,
    product_package_ready: Boolean(run.product_package_ready),
    product_package_sha256: run.product_package_sha256 || null,
    rework_count: (run.rework_versions || []).length,
    latest_rework: cmp.latestRework,
  });
  updateTargetSummary();
}

async function loadFilmStatus() {
  const data = await call("/commander/video-telemetry");
  const telemetry = data.telemetry || {};
  latestTelemetry = telemetry;
  pre($("vf-telemetry"), telemetry);

  const { comfyCards, gpuCards } = formatTelemetryCards(telemetry);
  renderCards($("vf-comfyui-cards"), comfyCards);
  renderCards($("vf-gpu-cards"), gpuCards);

  const vramPanel = formatVramCoordinationPanel(telemetry);
  if ($("vf-vram-coord-summary")) {
    $("vf-vram-coord-summary").textContent = vramPanel.summary_zh;
  }
  if ($("vf-vram-coord-cards")) {
    renderCards($("vf-vram-coord-cards"), vramPanel.cards);
  }
  if ($("vf-vram-yield-comfyui")) {
    $("vf-vram-yield-comfyui").disabled = !vramPanel.can_yield_to_comfyui;
  }
  if ($("vf-vram-yield-lmstudio")) {
    $("vf-vram-yield-lmstudio").disabled = !vramPanel.can_yield_to_lmstudio;
  }

  const tplSelect = $("vf-ocv-template");
  if (tplSelect) {
    const prev = tplSelect.value;
    const opts = normalizeTemplateOptions(telemetry.available_templates);
    tplSelect.replaceChildren();
    const blank = el("option", "默认分镜（不指定模板）");
    blank.value = "";
    tplSelect.append(blank);
    for (const item of opts) {
      const opt = el("option", item.label);
      opt.value = item.template_id;
      tplSelect.append(opt);
    }
    if (prev && opts.some((o) => o.template_id === prev)) {
      tplSelect.value = prev;
    } else if (opts.some((o) => o.template_id === "knowledge_explainer")) {
      tplSelect.value = "knowledge_explainer";
    }
  }

  const comfyStartBtn = $("vf-comfyui-start");
  if (comfyStartBtn) {
    const isOnline = Boolean((telemetry.comfyui || {}).online);
    comfyStartBtn.disabled = isOnline;
    comfyStartBtn.textContent = isOnline
      ? "ComfyUI 已在线 (:8188)"
      : "一键启动本机 ComfyUI (:8188 · ROCm 安全模式)";
  }

  const tierRows = formatTierRows(telemetry.wan21_tiers);
  table($("vf-tier-table"), tierRows, [
    ["tier", "档位"],
    ["target_frames", "目标帧数"],
    ["label", "说明"],
    ["vae_node", "解码路径"],
    ["estimated_vram_gib", "显存门槛"],
    ["admitted_text", "显存准入"],
    ["hardware_verified_text", "当前主机实测"],
    ["verification_label", "状态分级"],
  ]);

  const runs = telemetry.video_runs || [];
  const select = $("vf-video-select");
  select.replaceChildren();
  for (const r of runs) {
    const opt = el("option", `${r.plan_id} · ${r.topic || r.platform || "视频工程"} (v0..v${(r.rework_versions || []).length})`);
    opt.value = r.plan_id;
    select.append(opt);
  }
  table($("vf-plans"), runs, [
    ["plan_id", "工程编号"],
    ["topic", "主题"],
    ["platform", "平台"],
    ["scene_count", "镜头数"],
    ["version_count", "版本数"],
    [(r) => (r.qa_review_summary ? r.qa_review_summary.overall_status : (r.qa_passed === true ? "PENDING_HUMAN_REVIEW" : "QA_FAILED")), "交付状态"],
  ]);

  const activeRun = selectVideoRun(runs, selectedPlanId);
  if (activeRun) select.value = activeRun.plan_id;
  renderSelectedRun(activeRun);
}

$("vf-video-select").addEventListener("change", () => {
  selectedPlanId = $("vf-video-select").value;
  const runs = (latestTelemetry && latestTelemetry.video_runs) || [];
  renderSelectedRun(selectVideoRun(runs, selectedPlanId));
});

$("vf-rw-plan").addEventListener("input", updateTargetSummary);
$("vf-rw-scene").addEventListener("input", updateTargetSummary);
$("vf-rw-approver").addEventListener("input", updateTargetSummary);

$("vf-rw-gen-token").addEventListener("click", () => {
  $("vf-rw-confirm").value = REWORK_CONFIRMATION_TOKEN;
  toast("已填入标准确认令牌 REWORK-VIDEO-SHOT", "info");
});

$("vf-refresh-status").addEventListener("click", () => guarded($("vf-refresh-status"), loadFilmStatus));

if ($("vf-ocv-produce")) {
  $("vf-ocv-produce").addEventListener("click", () => guarded($("vf-ocv-produce"), async () => {
    const body = validateOneClickProduceInput({
      topic: $("vf-ocv-topic").value,
      platform: $("vf-ocv-platform").value,
      template_id: $("vf-ocv-template").value,
      language: $("vf-ocv-language").value,
      shot_source: $("vf-ocv-shot-source").value,
      approved_by: $("vf-ocv-approver").value,
      confirmation: PRODUCE_CONFIRMATION_TOKEN,
    });
    const out = await call("/commander/video-produce", { body, timeoutMs: 600000 });
    const prod = out.production || out;
    pre($("vf-ocv-result"), prod);
    toast(
      prod.ok ? `一键出片完成：${prod.plan_id} (${prod.language} / ${prod.shot_source})` : "一键出片失败，请查看详情",
      prod.ok ? "ok" : "bad",
    );
    if (prod.plan_id) selectedPlanId = prod.plan_id;
    await loadFilmStatus();
  }));
}

if ($("vf-comfyui-start")) {
  $("vf-comfyui-start").addEventListener("click", () => guarded($("vf-comfyui-start"), async () => {
    const body = validateComfyuiStartInput({
      approved_by: ($("vf-ocv-approver") && $("vf-ocv-approver").value) || ($("vf-rw-approver") && $("vf-rw-approver").value) || "user:owner",
      confirmation: COMFYUI_START_CONFIRMATION_TOKEN,
      cpu_vae: Boolean($("vf-comfyui-cpu-vae") && $("vf-comfyui-cpu-vae").checked),
    });
    const out = await call("/commander/comfyui-start", { body, timeoutMs: 120000 });
    const info = out.comfyui_start || out;
    pre($("vf-comfyui-start-result"), info);
    toast(
      info.ok
        ? (info.already_running ? "ComfyUI 已在线 (:8188)" : `ComfyUI 已启动 (PID=${info.pid})`)
        : `ComfyUI 启动失败：${info.error || "unknown"}`,
      info.ok ? "ok" : "bad",
    );
    await loadFilmStatus();
  }));
}

async function runVramCoordinate(action) {
  const body = validateVramCoordinateInput({
    action,
    approved_by: ($("vf-ocv-approver") && $("vf-ocv-approver").value) || ($("vf-rw-approver") && $("vf-rw-approver").value) || "user:owner",
    confirmation: VRAM_COORDINATE_CONFIRMATION_TOKEN,
  });
  const out = await call("/commander/vram-coordinate", { body, timeoutMs: 45000 });
  const coord = out.coordination || out;
  if ($("vf-vram-coord-result")) pre($("vf-vram-coord-result"), coord);
  toast(
    coord.ok
      ? (action === "yield_to_comfyui" ? "已释放 LM Studio 显存给 ComfyUI" : "已释放 ComfyUI 显存给 LM Studio")
      : `显存协同未完全确认：${((coord.operation || {}).status) || "unknown"}`,
    coord.ok ? "ok" : "warn",
  );
  await loadFilmStatus();
}

if ($("vf-vram-yield-comfyui")) {
  $("vf-vram-yield-comfyui").addEventListener("click", () =>
    guarded($("vf-vram-yield-comfyui"), () => runVramCoordinate("yield_to_comfyui")),
  );
}

if ($("vf-vram-yield-lmstudio")) {
  $("vf-vram-yield-lmstudio").addEventListener("click", () =>
    guarded($("vf-vram-yield-lmstudio"), () => runVramCoordinate("yield_to_lmstudio")),
  );
}

if ($("vf-hr-submit")) {
  $("vf-hr-submit").addEventListener("click", () => guarded($("vf-hr-submit"), async () => {
    const body = validateHumanReviewInput({
      plan_id: selectedPlanId || $("vf-rw-plan").value,
      reviewed_by: $("vf-hr-reviewer").value,
      visual_decision: $("vf-hr-visual").value,
      listening_decision: $("vf-hr-listening").value,
      notes: $("vf-hr-notes").value,
      confirmation: $("vf-hr-confirm").value || HUMAN_REVIEW_CONFIRMATION_TOKEN,
    });
    const out = await call("/commander/video-human-review", { body });
    pre($("vf-hr-result"), out);
    toast(`人工审核已记录：${(out.qa_review_summary || {}).overall_status || "已更新"}`, "ok");
    await loadFilmStatus();
  }));
}

if ($("vf-pkg-build")) {
  $("vf-pkg-build").addEventListener("click", () => guarded($("vf-pkg-build"), async () => {
    const planId = selectedPlanId || $("vf-rw-plan").value.trim();
    if (!planId) throw new Error("请先选择视频工程");
    const out = await call("/commander/video-package", {
      body: {
        plan_id: planId,
        require_human_approval: true,
        confirmation: PACKAGE_BUILD_CONFIRMATION_TOKEN,
      },
    });
    pre($("vf-hr-result"), out);
    toast(`最终合格产品包已生成：${(out.qa_review_summary || {}).overall_status || "FINAL_QUALIFIED"}`, "ok");
    await loadFilmStatus();
  }));
}

$("vf-rw-submit").addEventListener("click", () => guarded($("vf-rw-submit"), async () => {
  const body = validateReworkInput({
    plan_id: $("vf-rw-plan").value,
    scene_id: $("vf-rw-scene").value,
    shot_source: $("vf-rw-source").value,
    wan21_num_frames: Number($("vf-rw-frames").value),
    revision_reason: $("vf-rw-reason").value,
    revision_prompt: $("vf-rw-prompt").value,
    approved_by: $("vf-rw-approver").value,
    confirmation: $("vf-rw-confirm").value,
  });
  const out = await call("/commander/video-rework", { body, timeoutMs: 180000 });
  const rw = out.rework || out;
  renderCards($("vf-rw-status"), [
    { label: "Commander 任务 ID", value: rw.commander_task_id || rw.rework_plan_id || "—", tone: "ok" },
    { label: "审批状态", value: rw.approval_status || "approved", tone: "ok" },
    { label: "执行状态", value: rw.execution_status || (rw.ok ? "succeeded" : "failed"), tone: rw.ok ? "ok" : "bad" },
    { label: "版本结果", value: rw.record ? `v${rw.record.version} · ${rw.record.new_final_mp4 || ""}` : "—", tone: rw.ok ? "ok" : "bad" },
  ]);
  pre($("vf-rw-result"), rw);
  toast(rw.ok ? "单镜头返工已完成，原视频 v0 已完整保留" : "单镜头返工未通过（原视频未受影响）", rw.ok ? "ok" : "bad");
  selectedPlanId = body.plan_id;
  await loadFilmStatus();
}));

(function applyImmortalDeepLink() {
  try {
    const params = new URLSearchParams(window.location.search || "");
    const topic = (params.get("immortal_topic") || "").trim();
    const storyboard = (params.get("immortal_storyboard") || "").trim();
    if (topic) {
      const topicInput = $("vf-topic");
      if (topicInput) topicInput.value = topic;
      const ocTopicInput = document.getElementById("vf-oc-topic");
      if (ocTopicInput) ocTopicInput.value = topic;
      toast(
        storyboard
          ? `已从万道纪元自动载入渡劫主题（分镜：${storyboard}）`
          : "已从万道纪元自动载入渡劫纪录片主题",
        "ok",
      );
    }
  } catch {
    // ignore URL parsing errors
  }
})();

loadFilmStatus().catch(() => {});
