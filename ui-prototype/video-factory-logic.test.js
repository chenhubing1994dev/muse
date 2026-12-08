import test from "node:test";
import assert from "node:assert/strict";
import {
  COMFYUI_START_CONFIRMATION_TOKEN,
  HUMAN_REVIEW_CONFIRMATION_TOKEN,
  PRODUCE_CONFIRMATION_TOKEN,
  REWORK_CONFIRMATION_TOKEN,
  VRAM_COORDINATE_CONFIRMATION_TOKEN,
  VIDEO_DELIVERY_STATUS_META,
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

test("Telemetry cards accurately represent ComfyUI offline vs online and GPU honesty", () => {
  const offline = formatTelemetryCards({
    probed_at: "2026-12-07T02:00:00Z",
    comfyui: { online: false, api_health: "offline", model_status: "offline", blocker_code: "comfyui_offline" },
    gpu: {
      gpu_model: "AMD Radeon RX 6750 GRE",
      vram_total_gib: 12.0,
      vram_used_gib: 0.4,
      vram_free_gib: 11.6,
      current_tier: "S4",
      recommended_tier: "S4",
      recommended_tier_hardware_verified: true,
    },
  });
  assert.equal(offline.comfyCards[0].value, "离线");
  assert.equal(offline.gpuCards[0].value, "AMD Radeon RX 6750 GRE");
  assert.equal(offline.gpuCards[3].value, "11.60 GiB");

  const online = formatTelemetryCards({
    comfyui: { online: true, api_health: "healthy", model_status: "wan21_split_ready", active_queue_running: 1, active_queue_pending: 2 },
    gpu: {
      gpu_model: "AMD Radeon RX 6750 GRE",
      vram_total_gib: 12.0,
      vram_used_gib: 1.0,
      vram_free_gib: 11.0,
      current_tier: "S0",
      recommended_tier: "S2",
      recommended_tier_hardware_verified: false,
    },
  });
  assert.equal(online.comfyCards[0].value, "在线 (:8188)");
  assert.equal(online.comfyCards[4].value, "运行中 1 · 排队 2");
  assert.match(online.gpuCards[6].value, /尚未在当前主机硬件实测/);
});

test("Wan 2.1 S0-S4 tier matrix preserves strict verification status separation", () => {
  const rows = formatTierRows({
    S0: { tier: "S0", target_frames: 1, label: "单帧基线", vae_node: "VAEDecode", estimated_vram_gib: 8.5, hardware_verified_on_host: true, verification_status: "HARDWARE_VERIFIED", admitted: true },
    S1: { tier: "S1", target_frames: 5, label: "短动态镜头", vae_node: "VAEDecodeTiled", estimated_vram_gib: 9.5, hardware_verified_on_host: false, verification_status: "RECOMMENDED_RUNNABLE", admitted: true },
    S2: { tier: "S2", target_frames: 9, label: "标准动态镜头", vae_node: "VAEDecodeTiled", estimated_vram_gib: 10.5, hardware_verified_on_host: false, verification_status: "HARDWARE_BLOCKED", admitted: true },
    S3: { tier: "S3", target_frames: 17, label: "扩展动态镜头", vae_node: "VAEDecodeTiled", estimated_vram_gib: 11.5, hardware_verified_on_host: false, verification_status: "UNAVAILABLE", admitted: false },
    S4: { tier: "S4", target_frames: 0, label: "安全降级", vae_node: "PIL/FFmpeg fallback", estimated_vram_gib: 0.0, hardware_verified_on_host: true, verification_status: "HARDWARE_VERIFIED", admitted: true },
  });
  assert.deepEqual(rows.map((r) => r.tier), ["S0", "S1", "S2", "S3", "S4"]);
  assert.equal(rows[0].hardware_verified_text, "已实测");
  assert.equal(rows[1].hardware_verified_text, "未实测");
  assert.equal(rows[1].verification_label, "推荐可运行（待硬件实测）");
  assert.equal(rows[2].verification_label, "硬件阻塞");
  assert.equal(rows[3].verification_label, "当前不可用");
  assert.equal(rows[4].target_frames, "fallback");
});

test("Video selection, empty state, shot rows, and version comparison work on real data shape", () => {
  assert.equal(selectVideoRun([], ""), null);
  const run = {
    video_id: "vid-123456789abc",
    plan_id: "vid-123456789abc",
    width: 1920,
    height: 1080,
    fps: 24,
    qa_passed: true,
    final_mp4_sha256: "a".repeat(64),
    preview_url: "/api/v1/commander/video-media?plan_id=vid-123456789abc&version=0",
    download_url: "/api/v1/commander/video-media?plan_id=vid-123456789abc&version=0&download=1",
    shots: [
      { scene_id: "scene_hook", scene_name: "开场", shot_source: "pil", prompt: "neon street", actual_frames: 1, resolution: "1920x1080", qa_passed: true },
      { scene_id: "scene_core", scene_name: "核心", shot_source: "pil", prompt: "rain alley", actual_frames: 1, resolution: "1920x1080", qa_passed: true },
    ],
    rework_versions: [
      {
        version: 1,
        scene_id: "scene_core",
        revision_reason: "增强霓虹对比度",
        original_scene_sha256: "b".repeat(64),
        new_scene_sha256: "c".repeat(64),
        untouched_scenes_preserved: true,
        untouched_scene_count: 2,
        ffprobe_summary: { width: 1920, height: 1080, codec_name: "h264", duration_seconds: 9.0, stream_count: 2 },
        full_decode_rc: 0,
        created_at: "2026-12-07T02:10:00Z",
        preview_url: "/api/v1/commander/video-media?plan_id=vid-123456789abc&version=1",
        download_url: "/api/v1/commander/video-media?plan_id=vid-123456789abc&version=1&download=1",
      },
    ],
  };
  assert.equal(selectVideoRun([run], "vid-123456789abc").plan_id, "vid-123456789abc");
  const shots = formatShotRows(run);
  assert.equal(shots.length, 2);
  assert.equal(shots[1].scene_id, "scene_core");
  assert.equal(shots[1].qa_text, "通过");

  const cmp = formatVersionComparison(run);
  assert.equal(cmp.rows.length, 2);
  assert.equal(cmp.original.version, 0);
  assert.equal(cmp.latestRework.version, 1);
  assert.match(cmp.latestRework.untouched_text, /一致/);
  assert.match(cmp.latestRework.decode_text, /rc=0/);
});

test("Single-shot rework input validation enforces human identity, confirmation token, and bounds", () => {
  const valid = validateReworkInput({
    plan_id: "vid-123456789abc",
    scene_id: "scene_core",
    revision_reason: "提升核心镜头明暗对比",
    revision_prompt: "cinematic emerald night",
    shot_source: "pil",
    wan21_num_frames: 1,
    approved_by: "user:owner",
    confirmation: REWORK_CONFIRMATION_TOKEN,
  });
  assert.equal(valid.confirmation, "REWORK-VIDEO-SHOT");
  assert.equal(valid.approved_by, "user:owner");

  // Reject anonymous, agent, invalid token, empty reason, bad plan_id, bad frames
  assert.throws(() => validateReworkInput({ ...valid, approved_by: "" }), /人工操作者/);
  assert.throws(() => validateReworkInput({ ...valid, approved_by: "agent:bot" }), /人工操作者/);
  assert.throws(() => validateReworkInput({ ...valid, confirmation: "WRONG-TOKEN" }), /确认令牌/);
  assert.throws(() => validateReworkInput({ ...valid, revision_reason: "   " }), /修改意见/);
  assert.throws(() => validateReworkInput({ ...valid, revision_reason: "x".repeat(501) }), /修改意见/);
  assert.throws(() => validateReworkInput({ ...valid, plan_id: "../etc" }), /视频编号/);
  assert.throws(() => validateReworkInput({ ...valid, wan21_num_frames: 99 }), /帧数/);
});

test("QA blocking & human review panel separates all 7 unified delivery states", () => {
  for (const key of [
    "QA_PASSED", "QA_FAILED", "PENDING_HUMAN_REVIEW",
    "HUMAN_REVIEW_REJECTED", "HUMAN_REVIEW_APPROVED", "FINAL_QUALIFIED", "BLOCKED",
  ]) {
    assert.ok(VIDEO_DELIVERY_STATUS_META[key], `missing status meta for ${key}`);
  }

  const qaFailed = formatQaReviewPanel({
    plan_id: "vid-fail001",
    qa_review_summary: {
      overall_status: "QA_FAILED",
      qa_status: "QA_FAILED",
      video_qa_passed: false,
      audio_qa_passed: true,
      has_blockers: true,
      blocking_reasons: [{ category: "video_qa", code: "black_frame_ratio_exceeded", scene_id: "scene_hook", message: "视频黑帧超标" }],
      visual_review_status: "VISUAL_REVIEW_PENDING",
      listening_review_status: "LISTENING_REVIEW_PENDING",
      human_review_completed: false,
      can_build_final_package: false,
      can_download_final_product: false,
      final_qualified_product: false,
    },
  });
  assert.equal(qaFailed.overall_status, "QA_FAILED");
  assert.equal(qaFailed.qa_blocked, true);
  assert.equal(qaFailed.can_build_final_package, false);
  assert.equal(qaFailed.can_download_final_product, false);
  assert.equal(qaFailed.blocker_rows[0].scene_id, "scene_hook");

  const pendingHuman = formatQaReviewPanel({
    plan_id: "vid-pend001",
    qa_review_summary: {
      overall_status: "PENDING_HUMAN_REVIEW",
      qa_status: "QA_PASSED",
      video_qa_passed: true,
      audio_qa_passed: true,
      has_blockers: false,
      blocking_reasons: [],
      visual_review_status: "VISUAL_REVIEW_PENDING",
      listening_review_status: "LISTENING_REVIEW_PENDING",
      human_review_completed: false,
      human_review_required_items: ["VISUAL_REVIEW_PENDING", "LISTENING_REVIEW_PENDING"],
      can_build_final_package: false,
      can_download_final_product: false,
      final_qualified_product: false,
    },
  });
  assert.equal(pendingHuman.overall_status, "PENDING_HUMAN_REVIEW");
  assert.equal(pendingHuman.final_qualified_product, false);
  assert.equal(pendingHuman.can_download_final_product, false);

  const finalQualified = formatQaReviewPanel({
    plan_id: "vid-ok0001",
    qa_review_summary: {
      overall_status: "FINAL_QUALIFIED",
      qa_status: "QA_PASSED",
      video_qa_passed: true,
      audio_qa_passed: true,
      has_blockers: false,
      blocking_reasons: [],
      visual_review_status: "HUMAN_REVIEW_APPROVED",
      listening_review_status: "HUMAN_REVIEW_APPROVED",
      human_review_completed: true,
      can_build_final_package: true,
      can_download_final_product: true,
      final_qualified_product: true,
    },
  });
  assert.equal(finalQualified.overall_status, "FINAL_QUALIFIED");
  assert.equal(finalQualified.final_qualified_product, true);
  assert.equal(finalQualified.can_download_final_product, true);

  const hr = validateHumanReviewInput({
    plan_id: "vid-ok0001",
    reviewed_by: "user:owner",
    visual_decision: "approved",
    listening_decision: "approved",
    notes: "视听均合格",
    confirmation: HUMAN_REVIEW_CONFIRMATION_TOKEN,
  });
  assert.equal(hr.reviewed_by, "user:owner");
  assert.throws(() => validateHumanReviewInput({ ...hr, reviewed_by: "agent:bot" }), /合法人工身份/);
  assert.throws(() => validateHumanReviewInput({ ...hr, confirmation: "WRONG" }), /确认令牌/);
});

test("One-click produce & ComfyUI start validators enforce template, language, shot_source & human identity", () => {
  const opts = normalizeTemplateOptions([
    { template_id: "finance_analysis", label: "财经分析", aspect_ratio: "16:9", target_duration_seconds: 45, platform_default: "bilibili" },
  ]);
  assert.equal(opts.length, 1);
  assert.equal(opts[0].template_id, "finance_analysis");
  assert.match(opts[0].label, /财经分析.*16:9.*45s/);

  const fallbackOpts = normalizeTemplateOptions([]);
  assert.ok(fallbackOpts.length >= 3);

  const prod = validateOneClickProduceInput({
    topic: "本地 AI 视频工厂",
    platform: "douyin",
    template_id: "knowledge_explainer",
    language: "zh-CN",
    shot_source: "wan21",
    approved_by: "user:owner",
    confirmation: PRODUCE_CONFIRMATION_TOKEN,
  });
  assert.equal(prod.language, "zh-CN");
  assert.equal(prod.shot_source, "wan21");
  assert.equal(prod.template_id, "knowledge_explainer");

  assert.throws(() => validateOneClickProduceInput({ ...prod, language: "en-US" }), /粤语|普通话/);
  assert.throws(() => validateOneClickProduceInput({ ...prod, shot_source: "invalid" }), /镜头源/);
  assert.throws(() => validateOneClickProduceInput({ ...prod, approved_by: "agent:bot" }), /人工操作者/);
  assert.throws(() => validateOneClickProduceInput({ ...prod, confirmation: "BAD" }), /确认令牌/);

  const start = validateComfyuiStartInput({
    approved_by: "user:owner",
    confirmation: COMFYUI_START_CONFIRMATION_TOKEN,
    cpu_vae: false,
  });
  assert.equal(start.cpu_vae, false);
  assert.throws(() => validateComfyuiStartInput({ ...start, approved_by: "agent:auto" }), /合法人工身份/);
  assert.throws(() => validateComfyuiStartInput({ ...start, confirmation: "NOPE" }), /确认令牌/);
});

test("Shared 12GB VRAM coordination panel & validator handle LM Studio / ComfyUI states", () => {
  const panel = formatVramCoordinationPanel({
    vram_coordination: {
      coordination_state: "contention_lmstudio_loaded",
      summary_zh: "LM Studio 已加载 1 个模型，建议先释放显存。",
      can_yield_to_comfyui: true,
      can_yield_to_lmstudio: false,
      lease_status: "idle",
      lmstudio: { online: true, loaded_model_count: 1, lms_cli_available: true },
      lmstudio_memory_release: { status: "not_observed" },
      comfyui_memory_release: { status: "released" },
    },
  });
  assert.equal(panel.state, "contention_lmstudio_loaded");
  assert.equal(panel.can_yield_to_comfyui, true);
  assert.equal(panel.can_yield_to_lmstudio, false);
  assert.equal(panel.cards.length, 6);
  assert.match(panel.cards[1].value, /已载入 1 个模型/);

  const valid = validateVramCoordinateInput({
    action: "yield_to_comfyui",
    approved_by: "user:owner",
    confirmation: VRAM_COORDINATE_CONFIRMATION_TOKEN,
  });
  assert.equal(valid.action, "yield_to_comfyui");
  assert.throws(() => validateVramCoordinateInput({ ...valid, action: "kill_all" }), /无效的显存协同动作/);
  assert.throws(() => validateVramCoordinateInput({ ...valid, approved_by: "agent:bot" }), /合法人工身份/);
  assert.throws(() => validateVramCoordinateInput({ ...valid, confirmation: "BAD" }), /确认令牌/);
});
