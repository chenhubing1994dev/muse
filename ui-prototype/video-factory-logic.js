// Pure logic & validation helpers for Muse Video Factory Dashboard (zero DOM globals, unit-testable in Node).

export const REWORK_CONFIRMATION_TOKEN = "REWORK-VIDEO-SHOT";
export const HUMAN_REVIEW_CONFIRMATION_TOKEN = "RECORD-VIDEO-HUMAN-REVIEW";
export const PACKAGE_BUILD_CONFIRMATION_TOKEN = "BUILD-VIDEO-PACKAGE";
export const PRODUCE_CONFIRMATION_TOKEN = "PRODUCE-ONE-CLICK-VIDEO";
export const COMFYUI_START_CONFIRMATION_TOKEN = "START-LOCAL-COMFYUI";
export const VRAM_COORDINATE_CONFIRMATION_TOKEN = "COORDINATE-SHARED-VRAM";

export const VRAM_COORDINATION_STATE_META = {
  ready_for_video: { label: "12GB 显存协同就绪（可直接 Wan 2.1）", tone: "ok" },
  contention_lmstudio_loaded: { label: "LM Studio 已载入模型（建议先释放显存）", tone: "warn" },
  contention_comfyui_resident: { label: "ComfyUI 显存常驻（可释放回给 LM Studio）", tone: "warn" },
  comfyui_generating: { label: "ComfyUI 正在执行扩散任务", tone: "warn" },
  lease_active: { label: "GPU 独占租约占用中", tone: "warn" },
  insufficient_vram: { label: "剩余显存低于 7.7 GiB / 70% 安全线", tone: "bad" },
  vram_unknown: { label: "显存遥测不可用（fail-closed）", tone: "bad" },
};

export function formatVramCoordinationPanel(telemetry) {
  const t = telemetry && typeof telemetry === "object" ? telemetry : {};
  const vc = t.vram_coordination && typeof t.vram_coordination === "object" ? t.vram_coordination : {};
  const lms = vc.lmstudio && typeof vc.lmstudio === "object" ? vc.lmstudio : {};
  const stateKey = String(vc.coordination_state || "vram_unknown");
  const meta = VRAM_COORDINATION_STATE_META[stateKey] || { label: stateKey, tone: "muted" };
  const lmsCount = Number(lms.loaded_model_count || 0);
  const lmsText = !lms.online
    ? "离线 (:1234)"
    : (lmsCount > 0 ? `已载入 ${lmsCount} 个模型` : "在线空闲（0 模型驻留）");
  const lmsTone = !lms.online ? "muted" : (lmsCount > 0 ? "warn" : "ok");
  const lmsRel = vc.lmstudio_memory_release && typeof vc.lmstudio_memory_release === "object"
    ? vc.lmstudio_memory_release : {};
  const comfyRel = vc.comfyui_memory_release && typeof vc.comfyui_memory_release === "object"
    ? vc.comfyui_memory_release : {};

  return {
    state: stateKey,
    label: meta.label,
    tone: meta.tone,
    summary_zh: vc.summary_zh || meta.label,
    can_yield_to_comfyui: Boolean(vc.can_yield_to_comfyui),
    can_yield_to_lmstudio: Boolean(vc.can_yield_to_lmstudio),
    cards: [
      { label: "显存协同状态", value: meta.label, tone: meta.tone },
      { label: "LM Studio (:1234)", value: lmsText, tone: lmsTone },
      { label: "lms CLI 卸载能力", value: lms.lms_cli_available ? "可用 (lms unload --all)" : "未检测到 lms", tone: lms.lms_cli_available ? "ok" : "warn" },
      { label: "GPU 独占租约", value: vc.lease_status === "reserved" ? `占用中 (${(vc.gpu_lease || {}).owner_kind || "active"})` : "空闲 (idle)", tone: vc.lease_status === "reserved" ? "warn" : "ok" },
      { label: "最近 LM Studio 释放", value: lmsRel.status || "not_observed", tone: lmsRel.status === "unloaded" || lmsRel.status === "already_idle" ? "ok" : "muted" },
      { label: "最近 ComfyUI 释放", value: comfyRel.status || "not_observed", tone: comfyRel.status === "released" ? "ok" : "muted" },
    ],
  };
}

export function validateVramCoordinateInput(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("显存协同参数必须是对象");
  }
  const action = String(input.action || "").trim().toLowerCase();
  const approved_by = String(input.approved_by || "").trim();
  const confirmation = String(input.confirmation || "").trim();
  if (!["yield_to_comfyui", "yield_to_lmstudio"].includes(action)) {
    throw new Error("无效的显存协同动作（仅支持 yield_to_comfyui / yield_to_lmstudio）");
  }
  if (!/^(user|human):[\w.@-]{1,64}$/.test(approved_by)) {
    throw new Error("显存协同操作需要合法人工身份（user: 或 human: 前缀）");
  }
  if (confirmation !== VRAM_COORDINATE_CONFIRMATION_TOKEN) {
    throw new Error(`确认令牌无效，必须为 ${VRAM_COORDINATE_CONFIRMATION_TOKEN}`);
  }
  return { action, approved_by, confirmation };
}

export const SUPPORTED_VIDEO_LANGUAGES = [
  { id: "zh-HK", label: "粤语旁白 (zh-HK · canto-tts-nano)" },
  { id: "zh-CN", label: "普通话旁白 (zh-CN · Piper)" },
];

export const SUPPORTED_SHOT_SOURCES = [
  { id: "auto", label: "auto · 自动探测（ComfyUI 优先，离线自动降级 PIL）" },
  { id: "wan21", label: "wan21 · Wan 2.1 多帧动态 MP4（需 ComfyUI 在线）" },
  { id: "comfyui", label: "comfyui · ComfyUI 扩散分镜" },
  { id: "pil", label: "pil · 本地 PIL 确定性版式" },
];

export const DEFAULT_VIDEO_TEMPLATES = [
  { template_id: "knowledge_explainer", label: "知识科普", aspect_ratio: "16:9", target_duration_seconds: 45, platform_default: "bilibili" },
  { template_id: "product_intro", label: "产品介绍", aspect_ratio: "9:16", target_duration_seconds: 30, platform_default: "douyin" },
  { template_id: "finance_analysis", label: "财经分析", aspect_ratio: "16:9", target_duration_seconds: 45, platform_default: "bilibili" },
];

export function normalizeTemplateOptions(availableTemplates) {
  const list = Array.isArray(availableTemplates) && availableTemplates.length
    ? availableTemplates
    : DEFAULT_VIDEO_TEMPLATES;
  return list
    .filter((t) => t && typeof t === "object" && t.template_id)
    .map((t) => ({
      template_id: String(t.template_id),
      label: `${t.label || t.template_id} (${t.aspect_ratio || "9:16"} · ${t.target_duration_seconds ?? 30}s)`,
      platform_default: String(t.platform_default || "douyin"),
    }));
}

export function validateOneClickProduceInput(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("一键出片参数必须是对象");
  }
  const topic = String(input.topic || "").trim();
  const platform = String(input.platform || "douyin").trim().toLowerCase();
  const template_id = String(input.template_id || "").trim().toLowerCase() || undefined;
  const language = String(input.language || "zh-HK").trim();
  const shot_source = String(input.shot_source || "auto").trim().toLowerCase();
  const approved_by = String(input.approved_by || "").trim();
  const confirmation = String(input.confirmation || "").trim();
  const wan21_duration_seconds = Number(input.wan21_duration_seconds ?? 1.5);
  const wan21_steps = Number(input.wan21_steps ?? 10);

  if (!topic || topic.length > 160) {
    throw new Error("请填写视频主题（1–160 字）");
  }
  if (!["douyin", "xiaohongshu", "youtube_shorts", "bilibili", "youtube"].includes(platform)) {
    throw new Error("不支持的目标平台");
  }
  if (!["zh-HK", "zh-CN"].includes(language)) {
    throw new Error("仅支持粤语 (zh-HK) 或普通话 (zh-CN)");
  }
  if (!["auto", "wan21", "comfyui", "pil"].includes(shot_source)) {
    throw new Error("无效的镜头源（仅支持 auto / wan21 / comfyui / pil）");
  }
  if (!/^(user|human):[\w.@-]{1,64}$/.test(approved_by)) {
    throw new Error("必须使用合法的人工操作者身份（user: 或 human: 前缀）");
  }
  if (confirmation !== PRODUCE_CONFIRMATION_TOKEN) {
    throw new Error(`确认令牌无效，必须为 ${PRODUCE_CONFIRMATION_TOKEN}`);
  }
  if (!Number.isFinite(wan21_duration_seconds) || wan21_duration_seconds < 1.0 || wan21_duration_seconds > 5.0) {
    throw new Error("Wan 2.1 单镜头时长必须在 1.0–5.0 秒之间");
  }
  if (!Number.isInteger(wan21_steps) || wan21_steps < 8 || wan21_steps > 30) {
    throw new Error("Wan 2.1 采样步数必须在 8–30 之间");
  }
  return {
    topic,
    platform,
    template_id,
    language,
    shot_source,
    wan21_duration_seconds,
    wan21_steps,
    approved_by,
    confirmation,
  };
}

export function validateComfyuiStartInput(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("启动 ComfyUI 参数必须是对象");
  }
  const approved_by = String(input.approved_by || "").trim();
  const confirmation = String(input.confirmation || "").trim();
  const cpu_vae = Boolean(input.cpu_vae);
  if (!/^(user|human):[\w.@-]{1,64}$/.test(approved_by)) {
    throw new Error("启动本机 ComfyUI 需要合法人工身份（user: 或 human: 前缀）");
  }
  if (confirmation !== COMFYUI_START_CONFIRMATION_TOKEN) {
    throw new Error(`确认令牌无效，必须为 ${COMFYUI_START_CONFIRMATION_TOKEN}`);
  }
  return { approved_by, confirmation, cpu_vae };
}

export const VIDEO_DELIVERY_STATUS_META = {
  QA_PASSED: { label: "自动技术质量检测通过", tone: "ok" },
  QA_FAILED: { label: "自动质量检测失败，禁止交付", tone: "bad" },
  PENDING_HUMAN_REVIEW: { label: "等待人工听审或视觉审核", tone: "warn" },
  HUMAN_REVIEW_REJECTED: { label: "人工审核未通过", tone: "bad" },
  HUMAN_REVIEW_APPROVED: { label: "人工审核已通过", tone: "ok" },
  FINAL_QUALIFIED: { label: "技术门禁与必要人工审核全部通过", tone: "ok" },
  BLOCKED: { label: "任务被阻断，请查看具体原因", tone: "bad" },
};

export const HUMAN_REVIEW_SUBSTATUS_META = {
  LISTENING_REVIEW_PENDING: { label: "待人工听审 (LISTENING_REVIEW_PENDING)", tone: "warn" },
  VISUAL_REVIEW_PENDING: { label: "待视觉审核 (VISUAL_REVIEW_PENDING)", tone: "warn" },
  HUMAN_REVIEW_APPROVED: { label: "人工审核通过", tone: "ok" },
  HUMAN_REVIEW_REJECTED: { label: "人工审核拒绝", tone: "bad" },
};

export function videoDeliveryStatusMeta(status) {
  return VIDEO_DELIVERY_STATUS_META[status] || { label: String(status || "未知状态"), tone: "muted" };
}

export function humanReviewSubstatusMeta(status) {
  return HUMAN_REVIEW_SUBSTATUS_META[status] || { label: String(status || "待审核"), tone: "warn" };
}

export const TIER_STATUS_META = {
  HARDWARE_VERIFIED: { label: "已在当前硬件真实运行", tone: "ok" },
  RECOMMENDED_RUNNABLE: { label: "推荐可运行（待硬件实测）", tone: "warn" },
  UNIT_TESTED: { label: "已单元测试", tone: "muted" },
  HARDWARE_BLOCKED: { label: "硬件阻塞", tone: "bad" },
  UNAVAILABLE: { label: "当前不可用", tone: "bad" },
};

export function tierStatusMeta(status) {
  return TIER_STATUS_META[status] || { label: String(status || "未知"), tone: "muted" };
}

export function shortHash(sha) {
  if (!sha || typeof sha !== "string") return "—";
  return sha.length > 14 ? sha.slice(0, 14) + "…" : sha;
}

export function formatGib(val) {
  if (typeof val !== "number" || !Number.isFinite(val)) return "不可用";
  return val.toFixed(2) + " GiB";
}

export function formatTelemetryCards(telemetry) {
  const t = telemetry && typeof telemetry === "object" ? telemetry : {};
  const c = t.comfyui && typeof t.comfyui === "object" ? t.comfyui : {};
  const g = t.gpu && typeof t.gpu === "object" ? t.gpu : {};

  const comfyCards = [
    { label: "ComfyUI 服务", value: c.online ? "在线 (:8188)" : "离线", tone: c.online ? "ok" : "bad" },
    { label: "API 健康状态", value: c.api_health || (c.online ? "healthy" : "offline"), tone: c.api_health === "healthy" ? "ok" : "warn" },
    { label: "最近探测时间", value: c.probed_at || t.probed_at || "—", tone: "muted" },
    { label: "当前模型状态", value: c.model_status || (c.ready_for_diffusion ? "ready" : "offline"), tone: c.ready_for_diffusion ? "ok" : "warn" },
    { label: "当前生成任务", value: c.online ? `运行中 ${c.active_queue_running ?? 0} · 排队 ${c.active_queue_pending ?? 0}` : "离线无任务", tone: "muted" },
    { label: "最近错误 / 阻塞", value: c.error || c.blocker_code || "无", tone: (c.error || c.blocker_code) ? "bad" : "ok" },
  ];

  const recTier = g.recommended_tier || "S4";
  const recVerified = Boolean(g.recommended_tier_hardware_verified);
  const gpuCards = [
    { label: "GPU 型号", value: g.gpu_model || c.gpu_device || "未探测到", tone: "muted" },
    { label: "总显存", value: formatGib(g.vram_total_gib), tone: "muted" },
    { label: "已用显存", value: formatGib(g.vram_used_gib), tone: "muted" },
    { label: "可用显存", value: formatGib(g.vram_free_gib), tone: typeof g.vram_free_gib === "number" ? "ok" : "warn" },
    { label: "当前生成档位", value: g.current_tier || "S4", tone: "muted" },
    { label: "推荐生成档位", value: recTier, tone: recTier === "S4" ? "warn" : "ok" },
    {
      label: "推荐档位主机实测",
      value: recVerified ? "已在当前主机硬件实测" : "尚未在当前主机硬件实测（仅建议）",
      tone: recVerified ? "ok" : "warn",
    },
  ];

  return { comfyCards, gpuCards };
}

export function formatTierRows(wan21Tiers) {
  const tiers = wan21Tiers && typeof wan21Tiers === "object" ? wan21Tiers : {};
  const order = ["S0", "S1", "S2", "S3", "S4"];
  const rows = [];
  for (const key of order) {
    const item = tiers[key];
    if (!item) continue;
    const meta = tierStatusMeta(item.verification_status);
    rows.push({
      tier: item.tier || key,
      target_frames: item.target_frames === 0 ? "fallback" : String(item.target_frames),
      label: item.label || "—",
      vae_node: item.vae_node || "—",
      estimated_vram_gib: typeof item.estimated_vram_gib === "number" ? item.estimated_vram_gib.toFixed(1) + " GiB" : "—",
      hardware_verified_text: item.hardware_verified_on_host ? "已实测" : "未实测",
      verification_status: item.verification_status || "UNAVAILABLE",
      verification_label: meta.label,
      verification_tone: meta.tone,
      admitted_text: item.admitted ? "显存准入" : "显存不足",
      reason: item.reason || "—",
    });
  }
  return rows;
}

export function selectVideoRun(videoRuns, selectedPlanId) {
  const list = Array.isArray(videoRuns) ? videoRuns : [];
  if (!list.length) return null;
  if (selectedPlanId) {
    const found = list.find((r) => r && r.plan_id === selectedPlanId);
    if (found) return found;
  }
  return list[0];
}

export function formatShotRows(run) {
  if (!run || typeof run !== "object") return [];
  const shots = Array.isArray(run.shots) ? run.shots : [];
  return shots.map((s) => ({
    video_id: run.video_id || run.plan_id || "—",
    version_count: run.version_count ?? (1 + (Array.isArray(run.rework_versions) ? run.rework_versions.length : 0)),
    scene_id: s.scene_id || "—",
    scene_name: s.scene_name || s.scene_id || "—",
    shot_source: s.shot_source || "unknown",
    prompt: s.prompt || "—",
    actual_frames: s.actual_frames ?? 1,
    resolution: s.resolution || (run.width && run.height ? `${run.width}x${run.height}` : "—"),
    generation_time_seconds: typeof s.generation_time_seconds === "number" ? `${s.generation_time_seconds.toFixed(2)}s` : "—",
    vram_peak_gib: typeof s.vram_peak_gib === "number" ? `${s.vram_peak_gib.toFixed(2)} GiB` : "—",
    qa_text: s.qa_passed === true ? "通过" : (s.qa_passed === false ? "未通过" : "待检"),
    clip_sha256: s.clip_sha256 || null,
    preview_url: s.preview_url || null,
  }));
}

export function validateReworkInput(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("返工参数必须是对象");
  }
  const plan_id = String(input.plan_id || "").trim();
  const scene_id = String(input.scene_id || "").trim();
  const revision_reason = String(input.revision_reason || "").trim();
  const revision_prompt = String(input.revision_prompt || "").trim();
  const approved_by = String(input.approved_by || "").trim();
  const confirmation = String(input.confirmation || "").trim();
  const shot_source = String(input.shot_source || "pil").trim();
  const wan21_num_frames = Number(input.wan21_num_frames || 1);

  if (!/^[a-zA-Z0-9_-]{4,64}$/.test(plan_id)) {
    throw new Error("请先选择有效的视频编号（plan_id）");
  }
  if (!/^[a-zA-Z0-9_-]{2,64}$/.test(scene_id)) {
    throw new Error("请先选择有效的目标镜头编号（scene_id）");
  }
  if (!revision_reason || revision_reason.length > 500) {
    throw new Error("自然语言修改意见必填，且长度需在 1-500 字以内");
  }
  if (revision_prompt.length > 500) {
    throw new Error("自定义视觉提示词不能超过 500 字");
  }
  if (!/^(user|human):[\w.@-]{1,64}$/.test(approved_by)) {
    throw new Error("必须使用合法的人工操作者身份（user: 或 human: 前缀，禁止匿名或代理伪造）");
  }
  if (confirmation !== REWORK_CONFIRMATION_TOKEN) {
    throw new Error(`确认令牌无效，必须为 ${REWORK_CONFIRMATION_TOKEN}`);
  }
  if (!["pil", "comfyui", "wan21", "auto"].includes(shot_source)) {
    throw new Error("无效的镜头渲染源（仅支持 pil / comfyui / wan21 / auto）");
  }
  if (!Number.isInteger(wan21_num_frames) || wan21_num_frames < 1 || wan21_num_frames > 17) {
    throw new Error("Wan 2.1 帧数必须在 1-17 之间");
  }

  return {
    plan_id,
    scene_id,
    revision_reason,
    revision_prompt: revision_prompt || undefined,
    shot_source,
    wan21_num_frames,
    approved_by,
    confirmation,
  };
}

export function formatVersionComparison(run) {
  if (!run || typeof run !== "object") {
    return { rows: [], original: null, latestRework: null };
  }
  const original = {
    version: 0,
    version_label: "v0（原视频）",
    created_at: run.created_at || "—",
    scene_id: "全部镜头",
    revision_reason: "初始成片基线（始终保留）",
    original_scene_sha256: "—",
    new_scene_sha256: shortHash(run.final_mp4_sha256),
    untouched_text: "原始基线",
    ffprobe_text: run.width && run.height ? `${run.width}x${run.height} · ${run.fps ?? "—"}fps` : "—",
    decode_text: run.qa_passed === true ? "PASS" : "—",
    preview_url: run.preview_url || null,
    download_url: run.download_url || null,
    commander_task_id: "—",
    approval_status: "approved",
  };
  const reworks = Array.isArray(run.rework_versions) ? run.rework_versions : [];
  const reworkRows = reworks.map((r) => {
    const fp = r.ffprobe_summary && typeof r.ffprobe_summary === "object" ? r.ffprobe_summary : {};
    const fpText = fp.width && fp.height
      ? `${fp.width}x${fp.height} · ${fp.codec_name || "h264"} · ${Number(fp.duration_seconds || 0).toFixed(2)}s`
      : `${Number(fp.duration_seconds || 0).toFixed(2)}s · ${fp.stream_count ?? "—"} streams`;
    return {
      version: r.version,
      version_label: `v${r.version}（返工版本）`,
      created_at: r.created_at || "—",
      scene_id: r.scene_id || "—",
      revision_reason: r.revision_reason || "—",
      original_scene_sha256: shortHash(r.original_scene_sha256),
      new_scene_sha256: shortHash(r.new_scene_sha256),
      untouched_text: r.untouched_scenes_preserved === false
        ? "异常：检测到变更"
        : `一致（${r.untouched_scene_count ?? "其余"} 镜未变）`,
      ffprobe_text: fpText,
      decode_text: r.full_decode_rc === 0 ? "rc=0（完整解码通过）" : `rc=${r.full_decode_rc ?? "?"}`,
      preview_url: r.preview_url || null,
      download_url: r.download_url || null,
      commander_task_id: r.commander_task_id || "—",
      approval_status: r.approval_status || "approved",
      original_final_sha256: r.original_final_sha256 || null,
      new_final_sha256: r.new_final_sha256 || null,
    };
  });
  const latestRework = reworkRows.length ? reworkRows[reworkRows.length - 1] : null;
  return { rows: [original, ...reworkRows], original, latestRework };
}

export function formatQaReviewPanel(run) {
  const s = (run && run.qa_review_summary && typeof run.qa_review_summary === "object")
    ? run.qa_review_summary
    : {};
  const overall = s.overall_status || (run && run.qa_passed === false ? "QA_FAILED" : "PENDING_HUMAN_REVIEW");
  const meta = videoDeliveryStatusMeta(overall);
  const vMeta = humanReviewSubstatusMeta(s.visual_review_status || "VISUAL_REVIEW_PENDING");
  const lMeta = humanReviewSubstatusMeta(s.listening_review_status || "LISTENING_REVIEW_PENDING");
  const blockers = Array.isArray(s.blocking_reasons) ? s.blocking_reasons : [];
  const requiredItems = Array.isArray(s.human_review_required_items) ? s.human_review_required_items : [];
  const canBuild = Boolean(s.can_build_final_package);
  const canDownloadFinal = Boolean(s.can_download_final_product);
  const finalQualified = Boolean(s.final_qualified_product);
  const qaBlocked = overall === "QA_FAILED" || overall === "HUMAN_REVIEW_REJECTED" || overall === "BLOCKED";

  const cards = [
    { label: "交付总状态", value: `${overall} · ${meta.label}`, tone: meta.tone },
    {
      label: "视频自动 QA",
      value: s.video_qa_passed === true ? "通过 (QA_PASSED)" : (s.video_qa_passed === false ? "失败 (QA_FAILED)" : "待检"),
      tone: s.video_qa_passed === true ? "ok" : (s.video_qa_passed === false ? "bad" : "warn"),
    },
    {
      label: "音频自动 QA",
      value: s.audio_qa_passed === true ? "通过 (QA_PASSED)" : (s.audio_qa_passed === false ? "失败 (QA_FAILED)" : "待检"),
      tone: s.audio_qa_passed === true ? "ok" : (s.audio_qa_passed === false ? "bad" : "warn"),
    },
    {
      label: "是否存在阻断项",
      value: blockers.length ? `是（${blockers.length} 项阻断）` : "无阻断",
      tone: blockers.length ? "bad" : "ok",
    },
    { label: "视觉人工审核", value: vMeta.label, tone: vMeta.tone },
    { label: "听审人工审核", value: lMeta.label, tone: lMeta.tone },
    { label: "自动检测时间", value: s.auto_checked_at || "—", tone: "muted" },
    {
      label: "人工审核完成",
      value: s.human_review_completed ? "已完成" : "未完成 (PENDING_HUMAN_REVIEW)",
      tone: s.human_review_completed && overall !== "HUMAN_REVIEW_REJECTED" ? "ok" : (overall === "HUMAN_REVIEW_REJECTED" ? "bad" : "warn"),
    },
    {
      label: "允许生成最终产品包",
      value: canBuild ? "允许" : "禁止（需通过 QA 与人工审核）",
      tone: canBuild ? "ok" : "bad",
    },
    {
      label: "允许下载最终合格产品",
      value: canDownloadFinal ? "允许 (FINAL_QUALIFIED)" : "禁止（尚未最终合格）",
      tone: canDownloadFinal ? "ok" : "warn",
    },
  ];

  const blockerRows = blockers.map((b) => ({
    category: b.category || "qa",
    code: b.code || "blocked",
    scene_id: b.scene_id || "全片/未指定",
    message: b.message || "任务被阻断",
  }));

  return {
    overall_status: overall,
    overall_label: meta.label,
    overall_tone: meta.tone,
    qa_status: s.qa_status || "BLOCKED",
    cards,
    blocker_rows: blockerRows,
    required_human_items: requiredItems,
    can_build_final_package: canBuild,
    can_download_final_product: canDownloadFinal,
    final_qualified_product: finalQualified,
    qa_blocked: qaBlocked,
  };
}

export function validateHumanReviewInput(input) {
  if (!input || typeof input !== "object" || Array.isArray(input)) {
    throw new Error("人工审核参数必须是对象");
  }
  const plan_id = String(input.plan_id || "").trim();
  const reviewed_by = String(input.reviewed_by || "").trim();
  const visual_decision = String(input.visual_decision || "pending").trim().toLowerCase();
  const listening_decision = String(input.listening_decision || "pending").trim().toLowerCase();
  const notes = String(input.notes || "").trim();
  const confirmation = String(input.confirmation || "").trim();

  if (!/^[a-zA-Z0-9_-]{4,64}$/.test(plan_id)) {
    throw new Error("请先选择有效的视频编号（plan_id）");
  }
  if (!/^(user|human):[\w.@-]{1,64}$/.test(reviewed_by)) {
    throw new Error("人工审核必须使用合法人工身份（user: 或 human: 前缀）");
  }
  if (!["approved", "rejected", "pending"].includes(visual_decision)) {
    throw new Error("视觉审核结论无效（仅支持 approved / rejected / pending）");
  }
  if (!["approved", "rejected", "pending"].includes(listening_decision)) {
    throw new Error("听审审核结论无效（仅支持 approved / rejected / pending）");
  }
  if (notes.length > 500) {
    throw new Error("审核备注不能超过 500 字");
  }
  if (confirmation !== HUMAN_REVIEW_CONFIRMATION_TOKEN) {
    throw new Error(`确认令牌无效，必须为 ${HUMAN_REVIEW_CONFIRMATION_TOKEN}`);
  }
  return { plan_id, reviewed_by, visual_decision, listening_decision, notes, confirmation };
}
