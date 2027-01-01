<script lang="ts">
  import { onDestroy } from "svelte";
  import { resolveProductAttempt } from "./video-trace.js";
  import { scoreIdea, toInspirationBrief } from "../../value-studio.js";
  import CreativeStudio from "./CreativeStudio.svelte";
  import OneButtonVideoLine from "./OneButtonVideoLine.svelte";
  import InitiativePerformancePanel from "./InitiativePerformancePanel.svelte";
  import VideoReleaseReview from "./VideoReleaseReview.svelte";
  import VideoVisualReview from "./VideoVisualReview.svelte";
  import {
    cameraMoveLabel,
    initiativeEventDetail,
    initiativeEventLabel,
    qualityWarningLabel,
    relativeTime,
    subtitleCueTime,
    timelineInitiativeId,
  } from "./appFormatters";
  import type {
    ApiClient,
    GpuResourceStatus,
    InitiativeTimeline,
    KnowledgeNodeRecord,
    ProductRecord,
    SubtitleReviewDocument,
    VideoAttemptSummary,
    VideoEngineStatus,
    VideoProduceProductionResult,
    VideoProduceProgressEvent,
    VideoProduceSubscriptionHandle,
    VideoRecipeTrace,
    VideoVisualQualityReport,
    VisualReviewPayload,
    VisualReviewRecord,
    VisualRevisionBrief,
  } from "./api";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let videoEngineStatus: VideoEngineStatus | null = null;
  export let gpuResourceStatus: GpuResourceStatus | null = null;
  export let videoAttemptSummary: VideoAttemptSummary | null = null;
  export let videoApprovalRequests: Array<{
    id: string;
    title: string;
    status: string;
    can_approve: boolean;
    attempt_id?: string | null;
    execution_ticket_id?: string | null;
    execution_status?: string | null;
    approved_by?: string | null;
  }> = [];
  export let quickLaunchRequest: {
    id: number;
    goal: string;
    mode: "full_loop" | "video_only" | "research_only";
  } | null = null;
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};
  let showProStudio = false;

  // ── 影像工坊 · 5 秒 16:9 直出预告片影院（零等待 .webm 音画直出） ──
  let studioTrailerBusy = false;
  let studioTrailerUrl = "";
  let studioTrailerHint = "";

  function closeStudioTrailer(): void {
    if (studioTrailerUrl) {
      URL.revokeObjectURL(studioTrailerUrl);
      studioTrailerUrl = "";
    }
    studioTrailerHint = "";
  }

  async function recordStudioTrailer(): Promise<void> {
    if (studioTrailerBusy) return;
    if (typeof window === "undefined" || typeof MediaRecorder === "undefined") {
      studioTrailerHint = "当前浏览器暂不支持画布音画直出";
      return;
    }
    studioTrailerBusy = true;
    studioTrailerHint = "正在合成 5 秒 16:9 音画预告片…";
    if (studioTrailerUrl) {
      URL.revokeObjectURL(studioTrailerUrl);
      studioTrailerUrl = "";
    }
    try {
      const W = 960;
      const H = 540;
      const canvas = document.createElement("canvas");
      canvas.width = W;
      canvas.height = H;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("画布初始化失败");

      const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = "/assets/xuanji_studio_cinema.jpg";
      });

      const videoStream = canvas.captureStream(30);
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      let audioCtx: AudioContext | null = null;
      const tracks: MediaStreamTrack[] = [...videoStream.getVideoTracks()];

      if (AudioCtx) {
        try {
          audioCtx = new AudioCtx();
          const dest = audioCtx.createMediaStreamDestination();
          const master = audioCtx.createGain();
          master.gain.value = 0.22;
          master.connect(dest);
          const now = audioCtx.currentTime;
          // Deep cinematic celadon-drum pulse + pentatonic chime motif
          const notes = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 392.0, 523.25];
          notes.forEach((freq, idx) => {
            if (!audioCtx) return;
            const osc = audioCtx.createOscillator();
            const g = audioCtx.createGain();
            osc.type = idx % 2 === 0 ? "triangle" : "sine";
            osc.frequency.setValueAtTime(freq, now + idx * 0.56);
            g.gain.setValueAtTime(0.0001, now + idx * 0.56);
            g.gain.exponentialRampToValueAtTime(0.32, now + idx * 0.56 + 0.05);
            g.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.56 + 0.72);
            osc.connect(g);
            g.connect(master);
            osc.start(now + idx * 0.56);
            osc.stop(now + idx * 0.56 + 0.76);
          });
          [0, 1.6, 3.2].forEach((offset) => {
            if (!audioCtx) return;
            const drum = audioCtx.createOscillator();
            const dg = audioCtx.createGain();
            drum.type = "sine";
            drum.frequency.setValueAtTime(118, now + offset);
            drum.frequency.exponentialRampToValueAtTime(46, now + offset + 0.35);
            dg.gain.setValueAtTime(0.42, now + offset);
            dg.gain.exponentialRampToValueAtTime(0.0001, now + offset + 0.42);
            drum.connect(dg);
            dg.connect(master);
            drum.start(now + offset);
            drum.stop(now + offset + 0.45);
          });
          tracks.push(...dest.stream.getAudioTracks());
        } catch {
          audioCtx = null;
        }
      }

      const mixed = new MediaStream(tracks);
      const mimeCandidates = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
      const mimeType = mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const recorder = mimeType ? new MediaRecorder(mixed, { mimeType, videoBitsPerSecond: 2_200_000 }) : new MediaRecorder(mixed);
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const titleText = (oneClickTopic.trim() || studioIdea.trim() || videoTitle.trim() || products[0]?.name || "璇玑 · 东方青绿影像预告").slice(0, 26);
      const subText = `${products.length} 件成片在库 · 16:9 宽银幕音画直出`;
      const durationMs = 5000;

      const done = new Promise<Blob>((resolve, reject) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType || "video/webm" }));
        recorder.onerror = () => reject(new Error("预告片录制中断"));
      });

      recorder.start();
      const t0 = performance.now();
      await new Promise<void>((resolve) => {
        const frame = (nowMs: number) => {
          const p = Math.min(1, (nowMs - t0) / durationMs);
          ctx.fillStyle = "#162420";
          ctx.fillRect(0, 0, W, H);
          if (bgImg) {
            const scale = 1.02 + p * 0.08;
            const dw = W * scale;
            const dh = H * scale;
            const dx = (W - dw) * 0.5;
            const dy = (H - dh) * 0.5;
            ctx.drawImage(bgImg, dx, dy, dw, dh);
          }
          const veil = ctx.createLinearGradient(0, 0, 0, H);
          veil.addColorStop(0, "rgba(18, 30, 26, 0.42)");
          veil.addColorStop(0.5, "rgba(18, 30, 26, 0.24)");
          veil.addColorStop(1, "rgba(16, 26, 23, 0.72)");
          ctx.fillStyle = veil;
          ctx.fillRect(0, 0, W, H);

          // Cinema letterbox bars
          ctx.fillStyle = "rgba(12, 20, 18, 0.86)";
          ctx.fillRect(0, 0, W, 38);
          ctx.fillRect(0, H - 38, W, 38);

          // Gilded diagonal light sweep
          const sweepX = -180 + p * (W + 360);
          const sweep = ctx.createLinearGradient(sweepX - 110, 0, sweepX + 110, H);
          sweep.addColorStop(0, "rgba(201, 169, 106, 0)");
          sweep.addColorStop(0.5, "rgba(201, 169, 106, 0.22)");
          sweep.addColorStop(1, "rgba(201, 169, 106, 0)");
          ctx.fillStyle = sweep;
          ctx.fillRect(0, 38, W, H - 76);

          // Inner brass hairline frame
          ctx.strokeStyle = "rgba(201, 169, 106, 0.42)";
          ctx.lineWidth = 1.2;
          ctx.strokeRect(28, 54, W - 56, H - 108);

          // Kicker & title
          ctx.textAlign = "center";
          ctx.fillStyle = "#e6cfa2";
          ctx.font = "600 15px 'Noto Serif SC', Georgia, serif";
          ctx.fillText("XUANJI CINEMA ATELIER · 璇 玑 影 像 工 坊", W / 2, 198);

          ctx.fillStyle = "#f8f3e9";
          ctx.font = "700 38px 'Noto Serif SC', 'PingFang SC', serif";
          ctx.fillText(titleText, W / 2, 266);

          // Brass divider
          const divW = 80 + Math.sin(p * Math.PI) * 140;
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect((W - divW) / 2, 294, divW, 2);

          ctx.fillStyle = "rgba(246, 241, 231, 0.86)";
          ctx.font = "400 18px 'PingFang SC', sans-serif";
          ctx.fillText(subText, W / 2, 336);

          // Pulsing vermilion seal
          const sealAlpha = 0.78 + 0.22 * Math.sin(p * Math.PI * 4);
          ctx.save();
          ctx.globalAlpha = sealAlpha;
          ctx.fillStyle = "#b64234";
          ctx.fillRect(W - 92, H - 104, 42, 42);
          ctx.strokeStyle = "#f6f1e7";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(W - 88, H - 100, 34, 34);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 14px 'Noto Serif SC', serif";
          ctx.fillText("璇玑", W - 71, H - 78);
          ctx.restore();

          // Bottom progress thread
          ctx.fillStyle = "rgba(201, 169, 106, 0.28)";
          ctx.fillRect(28, H - 46, W - 56, 3);
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect(28, H - 46, (W - 56) * p, 3);

          if (p < 1) {
            requestAnimationFrame(frame);
          } else {
            resolve();
          }
        };
        requestAnimationFrame(frame);
      });

      recorder.stop();
      const blob = await done;
      if (audioCtx) {
        try { await audioCtx.close(); } catch {}
      }
      studioTrailerUrl = URL.createObjectURL(blob);
      studioTrailerHint = "5 秒 16:9 有声预告片已直出，可直接播映或保存";
    } catch (err) {
      studioTrailerHint = err instanceof Error ? err.message : "预告片直出失败";
    } finally {
      studioTrailerBusy = false;
    }
  }

  // ── 价值创作台：灵感 → 评分 → 研究 → 视频 → 审片反馈闭环 ──
  let studioIdea = "";
  let studioAudience = "";
  let studioGoal = "";
  let studioResult: ReturnType<typeof scoreIdea> | null = null;
  let studioScoredSource = "";
  let studioBusy = false;
  let studioMessage = "";
  let studioStage = 0; // 0=灵感 1=评分 2=研究 3=视频 4=回流

  // ── 视频创作与审批表单 ──
  let videoMode: "auto" | "local_assets" | "prompt_to_video" = "auto";
  let resolvedVideoMode: "local_assets" | "prompt_to_video" = "local_assets";
  let videoSourceKey = "muse-prometheus-teaser-v1";
  let videoTitle = "";
  let videoPrompt = "";
  let videoNegativePrompt = "";
  let videoNarrationScript = "";
  let videoDuration = "2";
  let videoMotionProfile: "none" | "brand_intro_outro" | "brand_scene_transitions" = "brand_intro_outro";
  let videoAspectRatio: "16:9" | "9:16" = "16:9";
  let videoAudioName = "";
  let videoAudioMode: "music" | "narration" = "music";
  let videoBusy = false;
  let videoMessage = "";
  let productDownloadMessage = "";

  // ── 极速出片（Commander 端到端闭环） ──
  let oneClickTopic = "";
  let oneClickPlatform: "douyin" | "xiaohongshu" | "bilibili" | "youtube" = "douyin";
  let oneClickLanguage: "zh-HK" | "zh-CN" = "zh-HK";
  let oneClickShotSource: "auto" | "pil" | "comfyui" | "wan21" | "hybrid_hook" = "auto";
  let oneClickColorGrade: "obsidian_gold" | "cinema_teal_orange" | "hk_neon_cinema" | "vermilion_ink" | "shanhai_kunlun" | "wuxia_ink_blade" | "xianxia_jade_sword" | "clean_editorial" | "cyber_emerald" | "none" = "obsidian_gold";
  let oneClickTemplateId = "";
  let oneClickCameraEasing: "ease_in_out_cubic" | "ease_out_expo" | "linear" = "ease_in_out_cubic";
  let oneClickTransitionSeconds = 0.35;
  let oneClickBurnAss = false;
  let oneClickBusy = false;
  let oneClickMessage = "";
  let oneClickElapsedSec = 0;
  let oneClickProgressPercent = 0;
  let oneClickProgressStage = "";
  let oneClickProgressMessage = "";
  let oneClickCacheHit = false;
  let oneClickCacheHitCount = 0;
  let oneClickStreamMode: "sse" | "polling" | "sync" | "" = "";
  let oneClickTaskId = "";
  let oneClickSubscription: VideoProduceSubscriptionHandle | null = null;
  let oneClickElapsedTimer: ReturnType<typeof setInterval> | null = null;
  const ONE_CLICK_STAGES = [
    { key: "plan_script", label: "分镜规划", pct: 10 },
    { key: "synthesize_tts", label: "配音字幕", pct: 25 },
    { key: "render_scenes", label: "分镜渲染", pct: 55 },
    { key: "compose_and_mix", label: "合成混音", pct: 80 },
    { key: "package_product", label: "打包校验", pct: 92 },
    { key: "verify_and_done", label: "完成入库", pct: 100 },
  ] as const;
  let oneClickResult: VideoProduceProductionResult | null = null;
  let oneClickVideoUrl = "";

  // ── 字幕审校、时间线、知识节点、配方追溯、视觉审片 ──
  let selectedSubtitleReviewProductId: string | null = null;
  let subtitleReviewDocument: SubtitleReviewDocument | null = null;
  let subtitleReviewReviewedIndexes: number[] = [];
  let subtitleReviewCorrections: Record<number, string> = {};
  let subtitleReviewReviewer = "";
  let subtitleReviewReviewerId = "";
  let subtitleReviewReviewerRole = "subtitle_editor";
  let subtitleReviewRationale = "";
  let subtitleReviewEvidenceRefs = "";
  let subtitleReviewConfirmation = "";
  let subtitleReviewBusy = false;
  let subtitleReviewSubmitting = false;
  let subtitleReviewMessage = "";

  let selectedTimelineId: string | null = null;
  let initiativeTimeline: InitiativeTimeline | null = null;
  let timelineBusy = false;
  let timelineMessage = "";

  let productReviewText = "";
  let productReviewDecision: "accept" | "revise" | "reject" = "revise";
  let productReviewBusy = false;
  let productReviewMessage = "";

  let selectedKnowledgeNode: KnowledgeNodeRecord | null = null;
  let knowledgeNodeBusy = false;
  let knowledgeNodeMessage = "";

  let selectedRecipeTraceAttemptId: string | null = null;
  let recipeTrace: VideoRecipeTrace | null = null;
  let recipeTraceBusy = false;
  let recipeTraceMessage = "";
  let contactSheetUrl = "";
  let contactSheetMessage = "";

  let selectedVisualReviewProductId: string | null = null;
  let visualReviewSheetUrl = "";
  let visualReviewMessage = "";
  let visualReviewBusy = false;
  let visualReviewSubmitting = false;
  let visualReviewRecords: VisualReviewRecord[] = [];
  let visualRevisionBrief: VisualRevisionBrief | null = null;
  let visualQualityReport: VideoVisualQualityReport | null = null;

  onDestroy(() => {
    if (studioTrailerUrl) URL.revokeObjectURL(studioTrailerUrl);
    if (oneClickSubscription) {
      oneClickSubscription.close();
      oneClickSubscription = null;
    }
    if (oneClickElapsedTimer !== null) {
      clearInterval(oneClickElapsedTimer);
      oneClickElapsedTimer = null;
    }
    if (visualReviewSheetUrl) URL.revokeObjectURL(visualReviewSheetUrl);
    if (contactSheetUrl) URL.revokeObjectURL(contactSheetUrl);
    if (oneClickVideoUrl) URL.revokeObjectURL(oneClickVideoUrl);
  });

  $: resolvedVideoMode = videoMode === "auto"
    ? (videoEngineStatus?.comfyui.status === "ready"
      && videoEngineStatus?.commander_planner?.status === "ready"
      && gpuResourceStatus?.status === "idle" ? "prompt_to_video" : "local_assets")
    : videoMode;

  $: videoEngineSummary = videoEngineStatus
    ? `FFmpeg ${videoEngineStatus.ffmpeg_available ? "就绪" : "缺失"} · ${videoEngineStatus.hardware_encoders.includes("h264_amf") ? "AMD AMF 可用" : "硬件编码器未检测到"} · Commander 模型 ${videoEngineStatus.commander_planner?.status === "ready" ? "就绪" : "未就绪"} · ComfyUI ${videoEngineStatus.comfyui.status === "ready" ? "已连接" : "未连接"} · GPU ${gpuResourceStatus?.status ?? "unknown"} · Velorn ${videoEngineStatus.velorn.status === "ready" ? "已连接" : "未连接"}`
    : "正在检测本地视频引擎…";

  $: studioDirty = studioResult === null || studioScoredSource !== studioCompose();

  function studioCompose(): string {
    return [
      studioIdea.trim(),
      studioAudience.trim() ? `受众：${studioAudience.trim()}` : "",
      studioGoal.trim() ? `目标：${studioGoal.trim()}` : "",
    ].filter(Boolean).join("\n");
  }

  function evaluateStudioIdea(): void {
    studioMessage = "";
    const text = studioCompose();
    if (!text.trim()) {
      studioResult = null;
      studioMessage = "先写下你想创作的题目，璇玑 才会做启发式评估。";
      return;
    }
    studioResult = scoreIdea(text);
    studioScoredSource = text;
    studioStage = Math.max(studioStage, 1);
    studioMessage = studioResult.empty
      ? "题目为空。"
      : `评估完成：${studioResult.tier} 级 / ${studioResult.total} 分。评分只是排序启发，不预测收益。`;
  }

  function useStudioAsVideo(): void {
    if (!studioResult || !studioCompose().trim()) return;
    const shortTitle = studioIdea.trim().slice(0, 80) || studioAudience.trim().slice(0, 80) || "璇玑 创作短片";
    oneClickTopic = shortTitle;
    videoMode = "prompt_to_video";
    videoTitle = shortTitle;
    videoPrompt = studioCompose().slice(0, 2000);
    studioStage = Math.max(studioStage, 3);
    studioMessage = "已带入下方极速出片与视频创作表单，点击「直出成片」即可生成 MP4。";
    document.getElementById("products")?.scrollIntoView({ behavior: document.documentElement.classList.contains("xj-sw-webkit") ? "auto" : "smooth", block: "start" });
  }

  function stopOneClickTracking(): void {
    if (oneClickSubscription) {
      oneClickSubscription.close();
      oneClickSubscription = null;
    }
    if (oneClickElapsedTimer !== null) {
      clearInterval(oneClickElapsedTimer);
      oneClickElapsedTimer = null;
    }
  }

  function applyOneClickProgressEvent(ev: VideoProduceProgressEvent): void {
    if (typeof ev.percent === "number" && Number.isFinite(ev.percent)) {
      oneClickProgressPercent = Math.max(oneClickProgressPercent, Math.min(100, Math.round(ev.percent)));
    }
    if (ev.stage) oneClickProgressStage = ev.stage;
    if (ev.message) oneClickProgressMessage = ev.message;
    if (typeof ev.elapsed_seconds === "number" && Number.isFinite(ev.elapsed_seconds)) {
      oneClickElapsedSec = Math.max(oneClickElapsedSec, Number(ev.elapsed_seconds.toFixed(1)));
    }
    oneClickCacheHit = Boolean(ev.cache_hit);
    if (ev.cache_hit) oneClickCacheHitCount += 1;
  }

  async function runOneClickVideo(): Promise<void> {
    if (!client || !connected || oneClickBusy) return;
    const topicText = oneClickTopic.trim();
    if (!topicText) {
      oneClickMessage = "请先输入一句话视频选题。";
      return;
    }
    stopOneClickTracking();
    oneClickBusy = true;
    oneClickResult = null;
    oneClickProgressPercent = 2;
    oneClickProgressStage = "plan_script";
    oneClickProgressMessage = "已提交至璇玑统帅任务队列，正在启动流水线…";
    oneClickCacheHit = false;
    oneClickCacheHitCount = 0;
    oneClickStreamMode = "";
    oneClickTaskId = "";
    if (oneClickVideoUrl) {
      URL.revokeObjectURL(oneClickVideoUrl);
      oneClickVideoUrl = "";
    }
    const startedAt = Date.now();
    oneClickElapsedSec = 0;
    oneClickElapsedTimer = setInterval(() => {
      oneClickElapsedSec = Number(((Date.now() - startedAt) / 1000).toFixed(1));
    }, 200);
    oneClickMessage = "璇玑统帅正在依次执行：规划分镜 → 本地配音 → 运镜合成 → 全帧 QA 质检 → 打包成片…";
    try {
      const response = await client.commanderVideoProduce({
        topic: topicText,
        platform: oneClickPlatform,
        language: oneClickLanguage,
        shot_source: oneClickShotSource,
        template_id: oneClickTemplateId || undefined,
        color_grade: oneClickColorGrade,
        camera_easing: oneClickCameraEasing,
        transition_seconds: oneClickTransitionSeconds,
        burn_ass_subtitles: oneClickBurnAss,
        allow_studio_guide_fallback: true,
        approved_by: "user:studio-operator",
        async: true,
      });

      let prod: VideoProduceProductionResult | undefined = response.production;
      if (response.accepted && response.task_id) {
        const taskId = response.task_id;
        oneClickTaskId = taskId;
        prod = await new Promise<VideoProduceProductionResult>((resolve, reject) => {
          oneClickSubscription = client!.subscribeVideoProduceEvents(taskId, {
            onModeChange: (mode) => {
              oneClickStreamMode = mode;
            },
            onProgress: (ev) => {
              applyOneClickProgressEvent(ev);
            },
            onDone: (ev) => {
              applyOneClickProgressEvent({ ...ev, percent: 100, stage: ev.stage || "verify_and_done" });
              if (ev.production) {
                resolve(ev.production);
              } else {
                reject(new Error("成片任务已完成但未返回成品信息"));
              }
            },
            onError: (err) => {
              reject(err);
            },
          });
        });
      } else {
        oneClickStreamMode = "sync";
        if (prod?.ok) {
          oneClickProgressPercent = 100;
          oneClickProgressStage = "verify_and_done";
          oneClickProgressMessage = "同步成片完成并通过校验";
        }
      }

      stopOneClickTracking();
      oneClickElapsedSec = Number(((Date.now() - startedAt) / 1000).toFixed(1));
      if (!prod || !prod.ok) {
        const failedList = (prod?.failed_steps ?? []).join(", ");
        const firstError = Object.values(prod?.errors ?? {})[0] || "";
        oneClickMessage = `极速出片未完成（失败步骤：${failedList || "unknown"}）${firstError ? `：${firstError}` : ""}`;
        return;
      }
      oneClickResult = prod;
      try {
        const blob = prod.initiative_id && prod.version_id
          ? await client.previewProduct(prod.initiative_id, prod.version_id)
          : await client.commanderVideoMediaBlob(prod.plan_id, { version: 0 });
        oneClickVideoUrl = URL.createObjectURL(blob);
      } catch (mediaErr) {
        oneClickMessage = `成片已通过 QA 并入库（耗时 ${oneClickElapsedSec}s），但内联预览加载失败：${mediaErr instanceof Error ? mediaErr.message : "未知错误"}`;
      }
      if (!oneClickMessage || oneClickMessage.startsWith("璇玑统帅")) {
        oneClickMessage = `一次成片成功！耗时 ${oneClickElapsedSec}s · QA 通过 · 已自动入库到成果库（仍需人工审片后发布）。`;
      }
      await onRefresh();
    } catch (error) {
      stopOneClickTracking();
      oneClickElapsedSec = Number(((Date.now() - startedAt) / 1000).toFixed(1));
      oneClickMessage = error instanceof Error ? error.message : "极速出片请求失败";
    } finally {
      stopOneClickTracking();
      oneClickBusy = false;
    }
  }

  async function downloadOneClickFile(kind: "mp4" | "zip"): Promise<void> {
    if (!client || !oneClickResult) return;
    productDownloadMessage = "";
    try {
      const blob = oneClickResult.initiative_id && oneClickResult.version_id
        ? (kind === "mp4"
          ? await client.downloadVideo(oneClickResult.initiative_id, oneClickResult.version_id)
          : await client.downloadProduct(oneClickResult.initiative_id, oneClickResult.version_id))
        : await client.commanderVideoMediaBlob(
          oneClickResult.plan_id,
          kind === "mp4" ? { version: 0, download: true } : { artifact: "package", download: true },
        );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      const base = (oneClickResult.initiative_id || oneClickResult.plan_id).slice(0, 12);
      anchor.download = kind === "mp4" ? `muse-oneclick-${base}.mp4` : `muse-oneclick-${base}.zip`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      productDownloadMessage = error instanceof Error ? error.message : `成片 ${kind.toUpperCase()} 下载失败`;
    }
  }

  async function sendStudioToInbox(): Promise<void> {
    if (!studioResult || !client || studioBusy) return;
    const text = studioCompose();
    if (!text.trim()) return;
    studioBusy = true;
    studioMessage = "";
    try {
      const brief = toInspirationBrief(studioResult, text);
      const tags = [
        ...studioResult.potentialTags,
        ...studioResult.scores.filter((item) => item.matched.length).map((item) => item.label),
      ].slice(0, 12);
      await client.submitInspiration({
        content: brief.slice(0, 2000),
        allow_external_research: false,
        tags,
        research_domains: studioResult.suggestedPlatforms.slice(0, 6),
        source: "muse_local_dashboard",
      });
      studioStage = Math.max(studioStage, 2);
      studioMessage = "已写入灵感工坊候选池（默认仅本地，不联网）。研究后可再用「生成视频」提交。";
      await onRefresh();
    } catch (error) {
      studioMessage = error instanceof Error ? error.message : "写入灵感候选池失败";
    } finally {
      studioBusy = false;
    }
  }

  async function openKnowledgeNode(nodeId: string): Promise<void> {
    if (!client || !/^[0-9a-f]{32}$/.test(nodeId) || knowledgeNodeBusy) return;
    selectedKnowledgeNode = null;
    knowledgeNodeMessage = "";
    knowledgeNodeBusy = true;
    try {
      const response = await client.knowledgeNode(nodeId);
      selectedKnowledgeNode = response.node;
    } catch (error) {
      knowledgeNodeMessage = error instanceof Error ? error.message : "知识节点读取失败";
    } finally {
      knowledgeNodeBusy = false;
    }
  }

  async function toggleVideoRecipeTrace(attemptId: string): Promise<void> {
    if (!client || recipeTraceBusy) return;
    if (selectedRecipeTraceAttemptId === attemptId) {
      selectedRecipeTraceAttemptId = null;
      recipeTrace = null;
      recipeTraceMessage = "";
      contactSheetMessage = "";
      if (contactSheetUrl) URL.revokeObjectURL(contactSheetUrl);
      contactSheetUrl = "";
      return;
    }
    selectedRecipeTraceAttemptId = attemptId;
    recipeTrace = null;
    recipeTraceMessage = "";
    contactSheetMessage = "";
    if (contactSheetUrl) URL.revokeObjectURL(contactSheetUrl);
    contactSheetUrl = "";
    recipeTraceBusy = true;
    try {
      const response = await client.videoRecipeTrace(attemptId);
      recipeTrace = response.trace;
      const contact = response.trace.release_review.checks?.visual_anomaly_review?.contact_sheet;
      const initiativeId = response.trace.product.product_id;
      const versionId = response.trace.product.version_id;
      if (contact?.status === "available" && initiativeId && versionId) {
        try {
          const blob = await client.videoContactSheet(initiativeId, versionId);
          const objectUrl = URL.createObjectURL(blob);
          if (selectedRecipeTraceAttemptId === attemptId) contactSheetUrl = objectUrl;
          else URL.revokeObjectURL(objectUrl);
        } catch (error) {
          contactSheetMessage = error instanceof Error ? error.message : "联系表读取失败";
        }
      } else {
        contactSheetMessage = contact?.status === "not_provided"
          ? "此版本尚未生成联系表。"
          : "没有可核验的联系表证据。";
      }
    } catch (error) {
      recipeTraceMessage = error instanceof Error ? error.message : "配方追溯读取失败";
    } finally {
      recipeTraceBusy = false;
    }
  }

  async function toggleInitiativeTimeline(product: ProductRecord): Promise<void> {
    if (!client || timelineBusy) return;
    const initiativeId = timelineInitiativeId(product);
    if (selectedTimelineId === initiativeId) {
      selectedTimelineId = null;
      initiativeTimeline = null;
      selectedKnowledgeNode = null;
      knowledgeNodeMessage = "";
      timelineMessage = "";
      return;
    }
    selectedTimelineId = initiativeId;
    initiativeTimeline = null;
    selectedKnowledgeNode = null;
    knowledgeNodeMessage = "";
    timelineMessage = "";
    timelineBusy = true;
    try {
      initiativeTimeline = await client.initiativeTimeline(initiativeId, 100);
    } catch (error) {
      timelineMessage = error instanceof Error ? error.message : "创作时间线读取失败";
    } finally {
      timelineBusy = false;
    }
  }

  async function downloadProduct(product: ProductRecord): Promise<void> {
    if (!client) return;
    productDownloadMessage = "";
    try {
      const blob = await client.downloadProduct(product.initiative_id, product.version_id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "muse-product-" + product.initiative_id.slice(0, 8) + ".zip";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      productDownloadMessage = error instanceof Error ? error.message : "产品工程 ZIP 下载失败";
    }
  }

  async function previewProduct(product: ProductRecord, startSeconds?: number): Promise<void> {
    if (!client) return;
    productDownloadMessage = "";
    const previewWindow = window.open("about:blank", "_blank");
    if (!previewWindow) {
      productDownloadMessage = "浏览器阻止了预览窗口，请允许本地控制台打开新窗口后重试。";
      return;
    }
    previewWindow.opener = null;
    try {
      const blob = await client.previewProduct(product.initiative_id, product.version_id);
      const url = URL.createObjectURL(blob);
      previewWindow.location.replace(
        url + (Number.isFinite(startSeconds) && Number(startSeconds) >= 0 ? "#t=" + Number(startSeconds).toFixed(3) : ""),
      );
      window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (error) {
      previewWindow.close();
      productDownloadMessage = error instanceof Error ? error.message : "产品预览失败";
    }
  }

  async function downloadVideo(product: ProductRecord): Promise<void> {
    if (!client || !product.video_path) return;
    productDownloadMessage = "";
    try {
      const blob = await client.downloadVideo(product.initiative_id, product.version_id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "muse-video-" + product.initiative_id.slice(0, 8) + ".mp4";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      productDownloadMessage = error instanceof Error ? error.message : "MP4 下载失败";
    }
  }

  async function toggleProductVisualReview(product: ProductRecord): Promise<void> {
    if (!client || product.kind !== "video_creator" || visualReviewBusy || visualReviewSubmitting) return;
    if (selectedVisualReviewProductId === product.id) {
      selectedVisualReviewProductId = null;
      if (visualReviewSheetUrl) URL.revokeObjectURL(visualReviewSheetUrl);
      visualReviewSheetUrl = "";
      visualReviewMessage = "";
      visualReviewRecords = [];
      visualRevisionBrief = null;
      visualQualityReport = null;
      return;
    }
    selectedVisualReviewProductId = product.id;
    if (visualReviewSheetUrl) URL.revokeObjectURL(visualReviewSheetUrl);
    visualReviewSheetUrl = "";
    visualReviewMessage = "";
    visualReviewRecords = [];
    visualRevisionBrief = null;
    visualQualityReport = null;
    visualReviewBusy = true;
    try {
      const blob = await client.videoContactSheet(product.initiative_id, product.version_id);
      if (selectedVisualReviewProductId !== product.id) return;
      visualReviewSheetUrl = URL.createObjectURL(blob);
      const [history, revision] = await Promise.all([
        client.visualReviews(product.initiative_id, product.version_id),
        client.visualRevisionBrief(product.initiative_id, product.version_id),
      ]);
      if (selectedVisualReviewProductId !== product.id) return;
      visualReviewRecords = history.reviews;
      visualRevisionBrief = revision.brief;
      visualQualityReport = history.visual_quality ?? null;
    } catch (error) {
      visualReviewMessage = error instanceof Error
        ? error.message
        : "没有可核验的联系表；请先为该版本生成并打包联系表。";
    } finally {
      visualReviewBusy = false;
    }
  }

  async function submitProductVisualReview(
    product: ProductRecord,
    payload: VisualReviewPayload,
  ): Promise<void> {
    if (!client || product.kind !== "video_creator" || visualReviewSubmitting || !visualReviewSheetUrl) return;
    visualReviewSubmitting = true;
    visualReviewMessage = "";
    try {
      const saved = await client.submitVisualReview(product.initiative_id, product.version_id, payload);
      if (selectedVisualReviewProductId !== product.id) return;
      try {
        const [history, revision] = await Promise.all([
          client.visualReviews(product.initiative_id, product.version_id),
          client.visualRevisionBrief(product.initiative_id, product.version_id),
        ]);
        if (selectedVisualReviewProductId !== product.id) return;
        visualReviewRecords = history.reviews;
        visualRevisionBrief = revision.brief;
        visualQualityReport = history.visual_quality ?? null;
        visualReviewMessage = "审核记录已追加并绑定当前视频及联系表哈希；身份为本机自报，发布权限没有改变。";
      } catch {
        visualReviewRecords = [...visualReviewRecords, saved.record];
        visualReviewMessage = "审核记录已写入；历史列表暂时无法刷新。记录已绑定当前素材哈希，发布权限没有改变。";
      }
    } catch (error) {
      visualReviewMessage = error instanceof Error ? error.message : "视觉审核记录提交失败";
    } finally {
      visualReviewSubmitting = false;
    }
  }

  function markSubtitleCueReviewed(index: number, checked: boolean): void {
    subtitleReviewReviewedIndexes = checked
      ? [...new Set([...subtitleReviewReviewedIndexes, index])].sort((a, b) => a - b)
      : subtitleReviewReviewedIndexes.filter((value) => value !== index);
  }

  async function toggleSubtitleReview(product: ProductRecord): Promise<void> {
    if (!client || subtitleReviewBusy || subtitleReviewSubmitting) return;
    if (selectedSubtitleReviewProductId === product.id) {
      selectedSubtitleReviewProductId = null;
      subtitleReviewDocument = null;
      subtitleReviewMessage = "";
      return;
    }
    selectedSubtitleReviewProductId = product.id;
    subtitleReviewDocument = null;
    subtitleReviewReviewedIndexes = [];
    subtitleReviewCorrections = {};
    subtitleReviewConfirmation = "";
    subtitleReviewReviewer = "";
    subtitleReviewReviewerId = "";
    subtitleReviewReviewerRole = "subtitle_editor";
    subtitleReviewRationale = "";
    subtitleReviewEvidenceRefs = "";
    subtitleReviewMessage = "";
    subtitleReviewBusy = true;
    try {
      const response = await client.subtitleReview(product.initiative_id, product.version_id);
      subtitleReviewDocument = response.review;
      subtitleReviewCorrections = Object.fromEntries(
        response.review.segments.map((segment) => [segment.index, segment.asr_text]),
      );
    } catch (error) {
      subtitleReviewMessage = error instanceof Error ? error.message : "字幕审核资料读取失败";
    } finally {
      subtitleReviewBusy = false;
    }
  }

  async function approveSubtitleReview(product: ProductRecord): Promise<void> {
    if (!client || !subtitleReviewDocument || subtitleReviewSubmitting) return;
    if (subtitleReviewReviewedIndexes.length !== subtitleReviewDocument.segments.length) {
      subtitleReviewMessage = "请先逐条听审并勾选全部字幕。";
      return;
    }
    if (subtitleReviewConfirmation !== "APPROVE-HUMAN-REVIEW") {
      subtitleReviewMessage = "请明确输入批准口令，避免误触发布审核。";
      return;
    }
    if (!subtitleReviewReviewer.trim() || !subtitleReviewReviewerId.trim() || !subtitleReviewReviewerRole.trim()
        || !subtitleReviewRationale.trim() || !subtitleReviewEvidenceRefs.trim()) {
      subtitleReviewMessage = "请填写审核者身份、角色、审批理由和证据引用。";
      return;
    }
    const corrections = subtitleReviewDocument.segments.flatMap((segment) => {
      const value = (subtitleReviewCorrections[segment.index] ?? segment.asr_text).trim();
      return value && value !== segment.asr_text
        ? [{ segment_index: segment.index, corrected_text: value }]
        : [];
    });
    subtitleReviewSubmitting = true;
    subtitleReviewMessage = "正在验证人工审核记录并生成独立字幕版本…";
    try {
      const result = await client.approveSubtitleReview(product.initiative_id, product.version_id, {
        reviewed_segment_indexes: subtitleReviewReviewedIndexes,
        corrections,
        reviewer: subtitleReviewReviewer.trim(),
        reviewer_id: subtitleReviewReviewerId.trim(),
        reviewer_role: subtitleReviewReviewerRole.trim(),
        rationale: subtitleReviewRationale.trim(),
        evidence_refs: subtitleReviewEvidenceRefs.split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        confirmation: subtitleReviewConfirmation,
      });
      subtitleReviewMessage = result.product.validated
        ? "已生成新版本 " + result.product.version_id + "；原版本保持不变，作品仍处于 " + result.product.status + "，不会自动发布。"
        : "字幕修订已提交，但新版本尚未通过完整验证。";
      selectedSubtitleReviewProductId = null;
      subtitleReviewDocument = null;
      await onRefresh();
    } catch (error) {
      subtitleReviewMessage = error instanceof Error ? error.message : "字幕审核封装失败";
    } finally {
      subtitleReviewSubmitting = false;
    }
  }

  async function waitForVideoJob(jobId: string, aiMode: boolean): Promise<void> {
    if (!client) throw new Error("璇玑 API 尚未连接");
    for (let attempt = 0; attempt < 1800; attempt += 1) {
      await new Promise<void>((resolve) => window.setTimeout(resolve, 2000));
      const response = await client.videoJob(jobId);
      if (response.job.worker_available === false && (response.job.status === "queued" || response.job.status === "running")) {
        videoMessage = response.job.worker_mode === "commander_background"
          ? "Commander 执行票已持久化，但后台 Worker 当前不可用；任务记录保留，未伪报生成中。"
          : "任务账本中没有可恢复的执行 Worker；记录已保留，请检查运行时状态。";
        await onRefresh();
        return;
      }
      if (response.job.status === "succeeded") {
        videoMessage = aiMode
          ? "Wan 镜头、粤语配音、Remotion 动效包装及 MP4 技术 QA 已完成；成品已保存到产品库，仍需人工审片后发布。"
          : "本地 CantoTTS 粤语配音、Whisper ASR 字幕校验、Remotion 动效与 FFmpeg MP4 QA 已完成；成品已保存到产品库。";
        videoTitle = "";
        if (aiMode) {
          videoPrompt = "";
          videoNarrationScript = "";
        }
        await onRefresh();
        return;
      }
      if (response.job.status === "failed" || response.job.status === "cancelled") {
        throw new Error(response.job.error || (response.job.status === "cancelled" ? "视频任务已取消" : "视频制作失败"));
      }
      videoMessage = response.job.status === "queued"
        ? "执行 Ticket 已排队，等待 Commander 视频 Worker 与 GPU 租约…"
        : response.job.status.includes("review")
          ? "视频生成已进入独立审查阶段；等待签署与复核，不会自动标记为可发布。"
          : aiMode
            ? "Wan 2.1 正在本机生成镜头，随后执行粤语 TTS、Remotion 动效包装与 QA…"
            : "FFmpeg 正在剪辑，随后自动进行 Remotion 动效合成与 QA…";
    }
    throw new Error("视频任务超过 60 分钟仍未完成；请检查 Commander、GPU 租约和本地运行日志。");
  }

  async function createVideoProduct(): Promise<void> {
    const aiMode = resolvedVideoMode === "prompt_to_video";
    if (!client || videoBusy || !videoTitle.trim()) return;
    if (aiMode ? !videoPrompt.trim() : !videoSourceKey.trim()) return;
    videoBusy = true;
    videoMessage = aiMode
      ? "正在生成严格 Commander 规划并创建一次性审批票；批准前不会启动 Wan 或占用 GPU…"
      : "正在提交本地素材剪辑 + Remotion 动效合成任务…";
    try {
      if (aiMode) {
        const created = await client.createVideoApprovalRequest({
          request_id: crypto.randomUUID().replace(/-/g, ""),
          title: videoTitle.trim(),
          prompt: videoPrompt.trim(),
          negative_prompt: videoNegativePrompt.trim(),
          aspect_ratio: videoAspectRatio,
          duration_seconds: Number(videoDuration),
          steps: 20,
          narration_script: videoNarrationScript.trim(),
        });
        videoMessage = `Commander 一次性审批票已创建：${created.approval.task_id.slice(0, 8)}。当前状态：${created.approval.status}。批准前不会启动 Wan / GPU。`;
        await onRefresh();
        return;
      }
      const created = await client.createVideoProduct({
        mode: "local_assets" as const,
        source: videoSourceKey.trim(),
        title: videoTitle.trim(),
        audio_mode: videoNarrationScript.trim() ? ("music" as const) : videoAudioMode,
        narration_script: videoNarrationScript.trim(),
        motion_profile: videoMotionProfile,
        ...(videoAudioName.trim() ? { audio: videoAudioName.trim() } : {}),
      });
      await waitForVideoJob(created.job.id, false);
    } catch (error) {
      videoMessage = error instanceof Error ? error.message : "视频制作失败";
    } finally {
      videoBusy = false;
    }
  }

  async function approveVideoApprovalRequest(taskId: string): Promise<void> {
    if (!client || videoBusy || !/^[0-9a-f]{32}$/.test(taskId)) return;
    const confirmed = window.confirm(
      "你正在批准这一个指定视频尝试。批准后 Commander 可在 GPU 租约与 Admission 通过时启动 Wan 镜头生成。继续？",
    );
    if (!confirmed) return;
    videoBusy = true;
    videoMessage = "正在持久化这一次人工审批，并创建唯一 video_pipeline 执行 Ticket…";
    try {
      const approved = await client.approveVideoApprovalRequest(taskId);
      videoMessage = `人工审批已持久化；执行 Ticket ${approved.execution_ticket_id.slice(0, 8)} 已排队。GPU 尚未启动，需等待 Commander Admission 与租约。`;
      await onRefresh();
      if (approved.attempt_id) await waitForVideoJob(approved.attempt_id, true);
    } catch (error) {
      videoMessage = error instanceof Error ? error.message : "视频审批或派发失败";
      await onRefresh();
    } finally {
      videoBusy = false;
    }
  }

  async function submitProductReview(product: ProductRecord): Promise<void> {
    if (!client || productReviewBusy) return;
    const initiativeId = product.creator_initiative_id;
    if (!product.creator_feedback_enabled || !initiativeId || !/^[0-9a-f]{32}$/.test(initiativeId)) {
      productReviewMessage = "此作品尚未关联 Creator Initiative，暂不能提交创作审片反馈。";
      return;
    }
    if (!productReviewText.trim()) {
      productReviewMessage = "请先写下具体的审片意见。";
      return;
    }
    productReviewBusy = true;
    productReviewMessage = "";
    try {
      const result = await client.submitInitiativeFeedback(initiativeId, {
        feedback: productReviewText.trim(),
        decision: productReviewDecision,
      });
      productReviewText = "";
      productReviewMessage = result.feedback.decision === "accept"
        ? "验收意见已写入创作账本；下一轮自主研究会同步至知识库。"
        : "审片意见已写入创作账本；下一轮自主研究会将其转成待核验知识与改进候选，仍需独立研究和人工审核。";
      if (selectedTimelineId === timelineInitiativeId(product)) {
        initiativeTimeline = await client.initiativeTimeline(initiativeId, 100);
      }
      await onRefresh();
    } catch (error) {
      productReviewMessage = error instanceof Error ? error.message : "审片反馈提交失败";
    } finally {
      productReviewBusy = false;
    }
  }
</script>

<header class="studio-hero">
  <div class="studio-hero-copy">
    <span class="studio-kicker">XUANJI CINEMA ATELIER · 第 2 线</span>
    <h1>影像<em>工坊</em></h1>
    <p>写一句灵感即刻成片：自动分镜、配音、字幕与直出有声预告片，所见即所得。</p>
    <div class="studio-hero-actions">
      <button type="button" class="sh-btn sh-primary" onclick={recordStudioTrailer} disabled={studioTrailerBusy}>
        {studioTrailerBusy ? "合成中…" : "直出预告片"}
      </button>
      <button type="button" class="sh-btn" onclick={() => (showProStudio = !showProStudio)}>
        {showProStudio ? "收起剪辑台" : "高级剪辑台"}
      </button>
      <button type="button" class="sh-btn sh-ghost" onclick={onRefresh}>
        刷新片单
      </button>
    </div>
    {#if studioTrailerHint}
      <p class="sh-hint" role="status">{studioTrailerHint}</p>
    {/if}
  </div>
</header>

{#if studioTrailerUrl}
  <section class="studio-trailer-stage" aria-label="预告片音画影院">
    <div class="sts-head">
      <span><strong>直出预告片</strong> · 16:9 有声成片</span>
      <div class="sts-actions">
        <a class="sh-btn sh-primary" href={studioTrailerUrl} download="xuanji-studio-trailer.webm">保存 .webm</a>
        <button type="button" class="sh-btn sh-ghost" onclick={closeStudioTrailer}>收起</button>
      </div>
    </div>
    <video class="sts-video" controls autoplay playsinline src={studioTrailerUrl}>
      <track kind="captions" />
    </video>
  </section>
{/if}

<OneButtonVideoLine
  {client}
  {baseUrl}
  {token}
  {connected}
  {products}
  {quickLaunchRequest}
  {onLaunchOneClick}
  {onRefresh}
/>

{#if showProStudio}
<CreativeStudio {client} {connected} />

<!-- ───────────────── 价值创作台 ───────────────── -->
<section class="value-studio" id="value-studio" aria-label="价值创作台">
  <div class="vs-head">
    <div class="vs-title">
      <span class="vs-glyph" aria-hidden="true">✦</span>
      <div>
        <div class="vs-kicker">IDEA → RESEARCH → FILM → FEEDBACK</div>
        <h2>价值创作台</h2>
        <p>把一闪而过的念头，变成可验证、可制作、可复盘的创作路径。</p>
      </div>
    </div>
    <div class="vs-engine" title="纯本地启发式评分，不联网、不预测收益">
      <span class="vs-engine-dot"></span>
      LOCAL HEURISTIC · V1
    </div>
  </div>

  <ol class="vs-flow" aria-label="创作闭环阶段">
    <li class:done={studioStage >= 1}><b>01</b><span>注入灵感</span></li>
    <li class:done={studioStage >= 2}><b>02</b><span>价值评估</span></li>
    <li class:done={studioStage >= 3}><b>03</b><span>研究入池</span></li>
    <li class:done={studioStage >= 4}><b>04</b><span>生成影片</span></li>
    <li class:done={studioStage >= 5}><b>05</b><span>审片回流</span></li>
  </ol>

  <div class="vs-grid">
    <div class="vs-input-card">
      <label for="studio-idea">创作题目 / 灵感</label>
      <textarea id="studio-idea" bind:value={studioIdea} rows="4" maxlength="2000"
        placeholder="例如：用 3 分钟数据动画拆解「新手做短视频最常见的 5 个误区」，附实测对比…"></textarea>
      <div class="vs-two-col">
        <label for="studio-audience">目标受众
          <input id="studio-audience" type="text" bind:value={studioAudience} maxlength="120" placeholder="例如：想做自媒体的新手" />
        </label>
        <label for="studio-goal">看完后能做什么
          <input id="studio-goal" type="text" bind:value={studioGoal} maxlength="120" placeholder="例如：避开 5 个坑并做出第一条片子" />
        </label>
      </div>
      <div class="vs-actions">
        <button type="button" class="vs-btn primary" onclick={evaluateStudioIdea}>
          {studioDirty && studioResult ? "重新评估" : "评估选题价值"}
        </button>
        <button type="button" class="vs-btn" onclick={sendStudioToInbox}
          disabled={!studioResult || studioDirty || studioBusy || !connected}>{studioBusy ? "写入中…" : "存入灵感池"}</button>
        <button type="button" class="vs-btn" onclick={useStudioAsVideo} disabled={!studioResult}>生成视频</button>
      </div>
      {#if studioMessage}<p class="vs-message" role="status">{studioMessage}</p>{/if}
      <p class="vs-disclaimer">评分维度来自项目宪章：需求 25% · 证据 20% · 原创 20% · 可视化 15% · 长尾 10% · 成本 10%。这是排序启发，不是流量或收益预测。</p>
    </div>

    <div class="vs-result-card">
      {#if studioResult && !studioDirty}
        <div class="vs-score-top">
          <div class="vs-tier tier-{studioResult.tier.toLowerCase()}">
            <strong>{studioResult.tier}</strong>
            <small>选题级别</small>
          </div>
          <div class="vs-score-num">
            <strong>{studioResult.total}</strong><span>/ 100</span>
            <small>启发式价值分 · {studioResult.label}</small>
          </div>
        </div>
        <div class="vs-bars" aria-label="维度评分">
          {#each studioResult.scores as dim}
            <div class="vs-bar-row" title={dim.hint}>
              <span class="vs-bar-label">{dim.label}<small>{Math.round(dim.weight * 100)}%</small></span>
              <span class="vs-bar-track">
                <svg class="svg-bar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">
                  <rect class="svg-bar-fill" x="0" y="0" width={Math.max(0, Math.min(100, (dim.score / 5) * 100))} height="6" />
                </svg>
              </span>
              <b>{dim.score}</b>
            </div>
          {/each}
        </div>
        {#if studioResult.riskFlags.length}
          <div class="vs-risks">
            待核实：{#each studioResult.riskFlags as flag}<span>{flag.label}</span>{/each}
          </div>
        {/if}
        <div class="vs-reco">
          <div><small>建议制作路径</small><b>{studioResult.suggestedPath}</b></div>
          <div><small>候选标签</small><b>{studioResult.potentialTags.join(" · ")}</b></div>
          <div><small>适配平台假设</small><b>{studioResult.suggestedPlatforms.join(" · ")}</b></div>
          <p>{studioResult.monetizationNote}</p>
        </div>
      {:else}
        <div class="vs-empty">
          <span>◇</span>
          <b>等待你的第一个题目</b>
          <p>写下选题，璇玑 会从六个维度给出结构化评估与制作建议。所有评分只在本机计算。</p>
        </div>
      {/if}
    </div>
  </div>
</section>

<!-- ───────────────── 影像工坊 · 成果库 ───────────────── -->
<section class="card product-library" id="products">
  <div class="card-h">
    <div><h2>影像<em>工坊</em> · 成果库</h2><p>本地素材剪辑 + Wan 2.1 文生视频，成片需人工审片后才能发布。</p></div>
    <span class="chip is-quiet">{products.length} 件</span>
  </div>
  <p class="artifact-note">{videoEngineSummary}</p>

  <section class="inspiration-form" id="one-click-video-panel" aria-label="极速出片">
    <b>⚡ 极速出片（Commander 零故障底座）</b>
    <small>输入一句话选题即可直接由璇玑统帅全自动完成分镜、本地配音（粤语/国语）、缓动运镜调色、全帧 QA 质检与高清 MP4 直出；ComfyUI 未就绪时自动无感降级为高清图板，绝不阻断出片。</small>
    <label for="oneclick-topic">一句话选题</label>
    <input id="oneclick-topic" type="text" bind:value={oneClickTopic} maxlength="160" placeholder="例如：三个被忽略的效率原则，让你每天多出两小时深度工作" />
    <div class="vs-two-col">
      <label for="oneclick-platform">目标平台与画幅
        <select id="oneclick-platform" bind:value={oneClickPlatform}>
          <option value="douyin">抖音 · 竖屏 9:16 (1080×1920)</option>
          <option value="xiaohongshu">小红书 · 竖屏 9:16 (1080×1920)</option>
          <option value="bilibili">B站 · 横屏 16:9 (1920×1080)</option>
          <option value="youtube">YouTube · 横屏 16:9 (1920×1080)</option>
        </select>
      </label>
      <label for="oneclick-language">本地配音语言
        <select id="oneclick-language" bind:value={oneClickLanguage}>
          <option value="zh-HK">粤语（本地 CantoTTS）</option>
          <option value="zh-CN">国语（本地 Piper TTS）</option>
        </select>
      </label>
    </div>
    <div class="vs-two-col">
      <label for="oneclick-shot-source">镜头来源（未就绪自动降级）
        <select id="oneclick-shot-source" bind:value={oneClickShotSource}>
          <option value="auto">智能自动（ComfyUI 在线用 AI，离线降级高清图板）</option>
          <option value="hybrid_hook">黄金 3 秒混合路由（首幕 AI 动态 + 干货极速图板）</option>
          <option value="pil">纯 CPU 极速图板（15 秒级稳定成片）</option>
          <option value="comfyui">ComfyUI 图像生成（离线自动降级）</option>
          <option value="wan21">Wan 2.1 动态 AI 镜头（离线自动降级）</option>
        </select>
      </label>
      <label for="oneclick-color-grade">电影调色预设
        <select id="oneclick-color-grade" bind:value={oneClickColorGrade}>
          <option value="obsidian_gold">黑金编辑风 (obsidian_gold)</option>
          <option value="hk_neon_cinema">港风霓虹电影感 (hk_neon_cinema)</option>
          <option value="vermilion_ink">朱砂东方暗调 (vermilion_ink)</option>
          <option value="shanhai_kunlun">山海昆仑青绿 (shanhai_kunlun)</option>
          <option value="wuxia_ink_blade">侠影水墨功夫 (wuxia_ink_blade)</option>
          <option value="xianxia_jade_sword">太虚御剑仙术 (xianxia_jade_sword)</option>
          <option value="cinema_teal_orange">青橙电影感 (cinema_teal_orange)</option>
          <option value="clean_editorial">清爽编辑风 (clean_editorial)</option>
          <option value="cyber_emerald">赛博翡翠 (cyber_emerald)</option>
          <option value="none">原始色彩 (none)</option>
        </select>
      </label>
    </div>
    <label class="subtitle-cue-confirm">
      <input type="checkbox" bind:checked={oneClickBurnAss} />
      <span>烧录 ASS 卡拉 OK 逐字字幕到画面（自动切换底部留空海报布局，失败时降级外挂 SRT）</span>
    </label>
    <details class="oneclick-advanced" style="margin:6px 0 8px;">
      <summary style="cursor:pointer;font-size:0.9rem;opacity:0.9;">高级导演参数（脚本模板 / 缓动曲线 / 转场时长）</summary>
      <div class="vs-two-col" style="margin-top:8px;">
        <label for="oneclick-template-id">生产脚本模板
          <select id="oneclick-template-id" bind:value={oneClickTemplateId}>
            <option value="">默认通用（自动适配平台）</option>
            <option value="knowledge_explainer">知识科普 (knowledge_explainer)</option>
            <option value="product_intro">产品介绍 (product_intro)</option>
            <option value="storytelling">故事叙述 (storytelling)</option>
            <option value="finance_analysis">财经分析 (finance_analysis)</option>
            <option value="news_brief">新闻解读 (news_brief)</option>
            <option value="tutorial">实操教程 (tutorial)</option>
            <option value="ad_creative">高转化广告 (ad_creative)</option>
          </select>
        </label>
        <label for="oneclick-camera-easing">镜头缓动物理曲线
          <select id="oneclick-camera-easing" bind:value={oneClickCameraEasing}>
            <option value="ease_in_out_cubic">电影平滑阻尼 (ease_in_out_cubic)</option>
            <option value="ease_out_expo">快切戏剧急停 (ease_out_expo)</option>
            <option value="linear">匀速推拉 (linear)</option>
          </select>
        </label>
      </div>
      <label for="oneclick-transition-seconds" style="display:block;margin-top:8px;">
        转场时长：{oneClickTransitionSeconds.toFixed(2)}s
        <input id="oneclick-transition-seconds" type="range" min="0.2" max="0.8" step="0.05" bind:value={oneClickTransitionSeconds} style="width:100%;" />
      </label>
    </details>
    <div class="inspiration-actions">
      <small>{oneClickBusy ? "正在执行 Commander 6 步 DAG 流水线，请稍候…" : "全程本地运行，无需外部付费 API；成片自动通过全帧解码、响度与 SHA-256 校验。"}</small>
      <button type="button" class="feedback-submit" onclick={runOneClickVideo} disabled={!connected || oneClickBusy || !oneClickTopic.trim()}>
        {oneClickBusy ? "正在出片…" : "直出成片"}
      </button>
    </div>
    {#if oneClickBusy || oneClickProgressPercent > 0}
      <div class="oneclick-progress-panel" role="region" aria-label="出片实时进度">
        <div class="oneclick-progress-head">
          <div class="oneclick-progress-title">
            <strong>{oneClickProgressPercent}%</strong>
            <span>{oneClickProgressMessage || "等待璇玑统帅调度…"}</span>
          </div>
          <div class="oneclick-progress-badges">
            {#if oneClickCacheHit || oneClickCacheHitCount > 0}
              <span class="oneclick-badge is-cache" title="本轮复用本地内容哈希缓存">
                ⚡ 缓存命中{oneClickCacheHitCount > 1 ? ` ×${oneClickCacheHitCount}` : ""}
              </span>
            {/if}
            {#if oneClickStreamMode === "sse"}
              <span class="oneclick-badge is-sse">SSE 实时推送</span>
            {:else if oneClickStreamMode === "polling"}
              <span class="oneclick-badge is-poll">轮询降级</span>
            {:else if oneClickStreamMode === "sync"}
              <span class="oneclick-badge">同步模式</span>
            {/if}
            <span class="oneclick-badge is-time">{oneClickElapsedSec.toFixed(1)}s</span>
          </div>
        </div>
        <div
          class="oneclick-progress-track"
          role="progressbar"
          aria-valuenow={oneClickProgressPercent}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div class="oneclick-progress-fill" style="width: {oneClickProgressPercent}%;"></div>
        </div>
        <ol class="oneclick-stage-steps" aria-label="出片阶段进度">
          {#each ONE_CLICK_STAGES as step}
            <li
              class:is-done={oneClickProgressPercent >= step.pct}
              class:is-active={oneClickBusy && oneClickProgressStage === step.key && oneClickProgressPercent < 100}
            >
              <span>{step.label}</span>
              <small>{step.pct}%</small>
            </li>
          {/each}
        </ol>
      </div>
    {/if}
    {#if oneClickMessage}<p class="feedback-message" role="status">{oneClickMessage}</p>{/if}
    {#if oneClickResult}
      <div class="video-attempt-summary" aria-label="成片预览与保存">
        <b>成片已就绪 · {oneClickResult.plan_id}</b>
        <small>
          {oneClickResult.width ?? "?"}×{oneClickResult.height ?? "?"} · {oneClickResult.fps ?? "?"} FPS
          · {Number(oneClickResult.duration_seconds ?? 0).toFixed(2)}s
          {#if typeof oneClickResult.audio_lufs === "number"} · 响度 {oneClickResult.audio_lufs.toFixed(1)} LUFS{/if}
          · MP4 {(Number(oneClickResult.video_bytes ?? 0) / 1024 / 1024).toFixed(2)} MB
          {#if oneClickResult.video_sha256} · SHA {oneClickResult.video_sha256.slice(0, 12)}{/if}
        </small>
        {#if oneClickVideoUrl}
          <video controls playsinline preload="metadata" src={oneClickVideoUrl} style="width:100%;max-height:420px;border-radius:10px;background:#090d18;margin-top:8px;">
            <track kind="captions" />
          </video>
        {/if}
        <div class="product-actions" style="margin-top:8px;">
          <button type="button" class="radar-scan" onclick={() => downloadOneClickFile("mp4")}>下载 MP4</button>
          <button type="button" class="radar-scan" onclick={recordStudioTrailer}>直出预告片</button>
        </div>
      </div>
    {/if}
  </section>

  <p class="panel-intro">智能自动模式仅在本地 Commander 模型、ComfyUI / Wan 与 GPU 资源都就绪时选择 AI 镜头路径；否则切换到不依赖 llama.cpp / Wan 的本地素材动效路径（CantoTTS 粤语配音 + Whisper ASR + Remotion + FFmpeg）。本地路径需要素材文件夹和旁白稿；AI 镜头当前为 480p 预览级，所有成片仍需人工审片。</p>
  <div class="inspiration-form">
    <label for="video-mode">制作方式</label>
    <select id="video-mode" bind:value={videoMode}>
      <option value="auto">智能自动（AI / GPU 全就绪走 Commander；否则走本地动效）</option>
      <option value="prompt_to_video">AI 镜头生成（Wan 2.1 · Commander 审批）</option>
      <option value="local_assets">纯本地素材动效 + 粤语配音（Remotion / FFmpeg）</option>
    </select>
    <label for="video-title">影片名称</label>
    <input id="video-title" bind:value={videoTitle} maxlength="160" placeholder="给这部影片起个名字" />
    <small>自动模式当前选择：{resolvedVideoMode === "prompt_to_video" ? "AI 镜头路径（Commander 模型 + ComfyUI + GPU 空闲）" : "本地素材动效路径（CantoTTS + Whisper ASR + Remotion + FFmpeg）"}</small>
    {#if resolvedVideoMode === "prompt_to_video"}
      <label for="video-prompt">影片灵感 / 画面描述</label>
      <textarea id="video-prompt" bind:value={videoPrompt} rows="4" maxlength="2000" placeholder="例如：一只红狐狸穿过晨雾中的竹林，镜头缓慢推进，电影级自然光…"></textarea>
      <label for="video-negative-prompt">不希望出现的内容（可选）</label>
      <textarea id="video-negative-prompt" bind:value={videoNegativePrompt} rows="2" maxlength="1000" placeholder="例如：模糊、闪烁、畸形、字幕、水印"></textarea>
      <label for="video-narration-script">粤语旁白稿（可选，留空由本地生成）</label>
      <textarea id="video-narration-script" bind:value={videoNarrationScript} rows="3" maxlength="12000" placeholder="可粘贴旁白稿；系统会按粤语配音并进行 ASR 字幕校验。"></textarea>
      <label for="video-aspect-ratio">视频画幅</label>
      <select id="video-aspect-ratio" bind:value={videoAspectRatio}>
        <option value="16:9">横屏 16:9</option>
        <option value="9:16">竖屏 9:16</option>
      </select>
      <label for="video-duration">预览时长（秒）</label>
      <select id="video-duration" bind:value={videoDuration}>
        <option value="2">约 2 秒</option>
        <option value="3">约 3 秒</option>
        <option value="4">约 4 秒</option>
        <option value="5">约 5 秒</option>
      </select>
      <small>Wan 1.3B 当前为 480p / 12 FPS 预览镜头；严格 Commander 审批后才会申请 GPU，完成后还要经过 Remotion、真实粤语 TTS / ASR 与技术 QA。</small>
    {:else}
      <label for="video-source-key">素材文件夹名</label>
      <input id="video-source-key" bind:value={videoSourceKey} maxlength="64" placeholder="例如 demo" />
      <label for="video-narration-script-local">粤语旁白稿（必填）</label>
      <textarea id="video-narration-script-local" bind:value={videoNarrationScript} rows="4" maxlength="12000" placeholder="写下这条视频的粤语旁白内容；璇玑 会用本地 CantoTTS 合成，并用粤语 ASR 校验字幕。"></textarea>
      <label for="video-audio-name">背景音乐文件名（可选）</label>
      <input id="video-audio-name" bind:value={videoAudioName} maxlength="180" placeholder="例如 music.mp3" />
      <small>支持 PNG/JPG/WebP 与 MP4/MOV/MKV/WebM；最多 100 个镜头素材。素材放在 data/video_sources/素材文件夹名。留空旁白稿不会启动本地配音路径；同时添加音频文件时请将用途设为背景音乐。</small>
    {/if}
    <label for="video-motion-profile">Remotion 动效包装</label>
    <select id="video-motion-profile" bind:value={videoMotionProfile}>
      <option value="brand_intro_outro">动态片头 + 正片 + 动态片尾</option>
      {#if resolvedVideoMode !== "prompt_to_video"}
        <option value="brand_scene_transitions">逐镜头交叉淡化 / 擦除 + 动态片头片尾（推荐）</option>
      {/if}
      <option value="none">不添加动效</option>
    </select>
    <small>逐镜头模式会先按统一画幅/FPS规范化每段素材，再由 Remotion TransitionSeries 交替渲染淡化与擦除转场；原音轨按新时间轴保留。AI 单镜头模式使用片头片尾包装。</small>
    <div class="inspiration-actions">
      <small>{resolvedVideoMode === "prompt_to_video" ? "AI 路径先生成严格 Commander 审批票；批准前不会启动 Wan / GPU。手动选择 AI 时，服务未就绪会明确报错或保持执行票排队。" : "本地路径使用 CantoTTS 粤语配音、Whisper 粤语 ASR 字幕校验、Remotion 动效与 FFmpeg；不调用 ComfyUI / Wan。需要本地素材文件夹与旁白稿。"}</small>
      <button type="button" class="feedback-submit" onclick={createVideoProduct} disabled={!connected || videoBusy || !videoTitle.trim() || (resolvedVideoMode === "prompt_to_video" ? !videoPrompt.trim() : (!videoSourceKey.trim() || !videoNarrationScript.trim()))}>{videoBusy ? "正在处理…" : resolvedVideoMode === "prompt_to_video" ? "提交 Commander 审批" : "制作本地粤语配音 MP4"}</button>
    </div>
  </div>
  {#if videoMessage}<p class="feedback-message" role="status">{videoMessage}</p>{/if}
  {#if productDownloadMessage}<p class="feedback-message" role="alert">下载 / 预览未完成：{productDownloadMessage}</p>{/if}
  {#if videoApprovalRequests.length}
    <section class="video-attempt-summary" aria-label="Commander 视频审批">
      <b>Commander 视频审批 · 一次性授权</b>
      <small>只有你明确批准指定 Ticket 后，系统才会创建 video_pipeline 执行任务；GPU 仍需通过 Admission 与租约检查。</small>
      <div class="video-attempt-list">
        {#each videoApprovalRequests.slice(0, 8) as approval (approval.id)}
          <div class="video-attempt-row">
            <span>{approval.title || "AI 视频创作"} · {approval.status === "waiting_approval" ? "待人工批准" : approval.status === "queued" ? "已批准" : approval.status}</span>
            <small>审批票 {approval.id.slice(0, 8)}{#if approval.approved_by} · 批准者 {approval.approved_by}{/if}{#if approval.attempt_id} · Attempt {approval.attempt_id.slice(0, 8)}{/if}</small>
            {#if approval.can_approve}
              <button type="button" class="feedback-submit" onclick={() => approveVideoApprovalRequest(approval.id)} disabled={!connected || videoBusy}>批准这一次 AI 镜头生成</button>
            {:else if approval.execution_ticket_id}
              <small>执行 Ticket {approval.execution_ticket_id.slice(0, 8)} · {approval.execution_status || "等待 Commander 调度"} · GPU 尚未启动</small>
            {:else}
              <small>审批状态已保存；尚未创建执行 Ticket。</small>
            {/if}
          </div>
        {/each}
      </div>
    </section>
  {/if}
  {#if videoAttemptSummary}
    <section class="video-attempt-summary" aria-label="视频创作产能">
      <b>视频创作产能 · 持久化任务账本</b>
      <div class="video-attempt-stats">
        <span><strong>{videoAttemptSummary.metrics.succeeded}</strong> 已验证交付</span>
        <span><strong>{videoAttemptSummary.metrics.failed}</strong> 失败待复盘</span>
        <span><strong>{videoAttemptSummary.metrics.pending}</strong> 排队 / 运行中</span>
        <span><strong>{videoAttemptSummary.metrics.terminal}</strong> 已结束样本</span>
        <span><strong>{videoAttemptSummary.metrics.success_rate === null ? "—" : Math.round(videoAttemptSummary.metrics.success_rate * 100) + "%"}</strong> 终态成功率</span>
      </div>
      <small>成功率 = {videoAttemptSummary.metrics.success_rate_numerator} 次成功 / {videoAttemptSummary.metrics.success_rate_denominator} 次已结束任务；未完成任务不计入分母。</small>
      {#if videoAttemptSummary.attempts.length}
        <div class="video-attempt-list" aria-label="最近视频任务">
          {#each videoAttemptSummary.attempts.slice(0, 8) as attempt (attempt.attempt_id)}
            <div class="video-attempt-row">
              <span>{attempt.status === "succeeded" ? "已交付" : attempt.status === "failed" ? "失败" : attempt.status === "running" ? "运行中" : "排队"} · {attempt.mode === "prompt_to_video" ? "AI 生成" : "素材合成"} · {attempt.attempt_id.slice(0, 8)}</span>
              <small>{#if attempt.initiative_id}项目 {attempt.initiative_id.slice(0, 8)}{/if}{#if attempt.evolution_cycle_id} · 周期 {attempt.evolution_cycle_id.slice(0, 14)}{/if}{#if attempt.product_id} · 产品 {attempt.product_id.slice(0, 8)}{/if}{#if attempt.failure_code} · {attempt.failure_code}{/if}</small>
              <button type="button" class="radar-scan" onclick={() => toggleVideoRecipeTrace(attempt.attempt_id)} disabled={recipeTraceBusy} aria-expanded={selectedRecipeTraceAttemptId === attempt.attempt_id}>{selectedRecipeTraceAttemptId === attempt.attempt_id ? "收起配方追溯" : "查看配方追溯"}</button>
              {#if selectedRecipeTraceAttemptId === attempt.attempt_id}
                <section class="video-recipe-trace" aria-label="视频配方来源追溯">
                  {#if recipeTraceBusy}
                    <small>正在读取候选、审批、Attempt 与产品指纹…</small>
                  {:else if recipeTraceMessage}
                    <small role="status">{recipeTraceMessage}</small>
                  {:else if recipeTrace}
                    <div class="video-recipe-trace-grid">
                      <span><b>候选配方</b><small>{recipeTrace.candidate.candidate_id ?? "未关联"}</small></span>
                      <span><b>配方 SHA-256</b><small>{recipeTrace.candidate.recipe_sha256?.slice(0, 20) ?? "未记录"}</small></span>
                      <span><b>人工审批</b><small>{recipeTrace.approval.human_decision_verified ? "已核验" : "未核验"}{#if recipeTrace.approval.decision_actor} · {recipeTrace.approval.decision_actor}{/if}</small></span>
                      <span><b>审批任务绑定</b><small>{recipeTrace.approval.attempt_matches_ticket === true ? "当前 Attempt 一致" : recipeTrace.approval.attempt_matches_ticket === false ? "Attempt 不匹配" : "旧记录未提供"}</small></span>
                      <span><b>产品 Manifest</b><small>{recipeTrace.product.status}{#if recipeTrace.product.manifest_sha256} · {recipeTrace.product.manifest_sha256.slice(0, 20)}{/if}</small></span>
                      <span><b>整链一致性</b><small>{recipeTrace.chain_consistent ? "通过" : "待核验 / 不一致"}</small></span>
                      <span><b>发布权限</b><small>未授权 · {recipeTrace.release_review.status}</small></span>
                    </div>
                    <VideoReleaseReview review={recipeTrace.release_review} contactSheetUrl={contactSheetUrl} contactSheetMessage={contactSheetMessage} />
                    <small>只读追溯：不启动生成、不修改账本、不触发发布。发布仍须独立人工审核。</small>
                  {/if}
                </section>
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    </section>
  {/if}
  {#if products.length}
    <div class="feedback-list">
      {#each products as product (product.id)}
        {@const recipeTraceLink = resolveProductAttempt(product, videoAttemptSummary?.attempts ?? [])}
        <div class="artifact-row">
          <span>
            <b>{product.kind === "video_creator" ? "🎬 " : "◇ "}{product.name}</b>
            <small>{product.kind === "video_creator" ? "视频成片" : "离线原型"} · {product.version} · {product.status} · {(product.size_bytes / 1024).toFixed(1)} KB · {relativeTime(product.modified_at)}</small>
            {#if product.kind === "video_creator"}
              <small class="video-delivery-metrics">MP4 完整性校验通过 · MP4 {(Number(product.video_bytes ?? 0) / 1024 / 1024).toFixed(2)} MB
                {#if product.video_metrics}
                  · {product.video_metrics.width ?? "?"}×{product.video_metrics.height ?? "?"} · {product.video_metrics.fps ?? "?"} FPS · {Number(product.video_metrics.duration_seconds ?? 0).toFixed(2)} 秒
                {/if}
                {#if product.video_metrics?.model} · {product.video_metrics.model}{/if}
                {#if product.video_mp4_sha256 && product.video_package_sha256}
                  <span class="video-hashes">· MP4 SHA {product.video_mp4_sha256.slice(0, 12)} · ZIP SHA {product.video_package_sha256.slice(0, 12)}</span>
                {/if}
              </small>
              {#if product.narration}
                <small class="video-delivery-metrics">
                  旁白引擎 {product.narration.engine} · License {product.narration.license}
                  {#if product.narration.model_revision} · 模型 {product.narration.model_revision.slice(0, 12)}{/if}
                  {#if product.narration.non_commercial} · 非商业权重（发布需书面授权）{/if}
                  {#if typeof product.narration.reference_source_count === "number"} · 参考音频来源 {product.narration.reference_source_count} 项{/if}
                  <span class="video-hashes">· WAV SHA {product.narration.audio_sha256.slice(0, 12)}</span>
                </small>
              {/if}
            {/if}
            {#if product.motion?.renderer === "remotion"}
              <small class="video-delivery-metrics">
                Remotion {product.motion.remotion_version ?? ""} · {product.motion.transition ?? "motion"} ·
                {#if product.motion.scene_count}
                  {product.motion.scene_count} 个镜头 / 场景转场 {Number(product.motion.scene_transition_seconds ?? 0).toFixed(2)}s ·
                {/if}
                {product.motion.audio_mode === "music" ? "背景音乐" : product.motion.audio_mode === "narration" ? "旁白" : "音轨"} ·
                片头 {Number(product.motion.intro_seconds ?? 0).toFixed(1)}s / 片尾 {Number(product.motion.outro_seconds ?? 0).toFixed(1)}s
              </small>
            {/if}
            {#if product.scene_timeline?.length}
              <div class="quality-scene-matches" aria-label="分镜运镜与时间轴">
                {#each product.scene_timeline as scene (scene.scene_id)}
                  <div class="quality-scene-match">
                    <span>
                      <b>{scene.scene_id} · {cameraMoveLabel(scene.camera_move)}</b>
                      <small>{scene.source_asset}{#if typeof scene.timeline_start_seconds === "number" && typeof scene.timeline_end_seconds === "number"} · {subtitleCueTime(scene.timeline_start_seconds)}–{subtitleCueTime(scene.timeline_end_seconds)} · {Number(scene.duration_seconds ?? (scene.timeline_end_seconds - scene.timeline_start_seconds)).toFixed(2)}s{/if}{#if typeof scene.transition_in_seconds === "number" && scene.transition_in_seconds > 0} · 入场转场 {scene.transition_in_seconds.toFixed(2)}s{/if}{#if typeof scene.transition_out_seconds === "number" && scene.transition_out_seconds > 0} · 出场转场 {scene.transition_out_seconds.toFixed(2)}s{/if}</small>
                    </span>
                    {#if typeof scene.timeline_start_seconds === "number"}
                      <button type="button" class="radar-scan" onclick={() => previewProduct(product, scene.timeline_start_seconds)}>预览此镜头</button>
                    {/if}
                  </div>
                {/each}
              </div>
            {/if}
            {#if product.quality_gate}
              <small class="quality-gate-line">
                技术 QA：{product.quality_gate.status === "passed" ? "通过" : product.quality_gate.status === "failed" ? "未通过" : product.quality_gate.status === "blocked" ? "受阻" : "未知"}
                · 发布准备：{product.quality_gate.ready_to_publish === true ? "可发布" : "未就绪（技术 QA 通过不代表发布批准）"}
                {#if product.quality_gate.warning_review_required}
                  · <strong>{product.quality_gate.review_warning_count} 项待人工复核</strong>
                {:else}
                  · 未发现启发式复核告警
                {/if}
              </small>
            {/if}
            {#if product.human_review}
              <small class="quality-gate-line">
                人工复核（只读）：{product.human_review.approved ? `已批准（${product.human_review.reviewer ?? "user"}）` : `未批准（${product.human_review.status}）`}
                · HMAC：{product.human_review.hmac_present ? "已签发" : "缺失"}
                · 指纹：{product.human_review.passphrase_fingerprint_valid ? "一致" : "未核验/已变动"}
                {#if product.human_review.cli_approve_command}
                  · 交互终端命令：<code>{product.human_review.cli_approve_command}</code>
                {/if}
              </small>
            {/if}
            {#if product.noise_floor}
              <small class="quality-gate-line">
                噪声底：
                {#if product.noise_floor.status === "measured" && typeof product.noise_floor.value_dbfs === "number"}
                  {product.noise_floor.value_dbfs.toFixed(1)} dBFS
                {:else}
                  {product.noise_floor.detail ?? "未取得测量值"}
                {/if}
              </small>
            {/if}
            {#if product.quality_warnings?.length}
              <div class="quality-warning-list" aria-label="视频质量复核告警">
                {#each product.quality_warnings as warning}
                  <div class="quality-warning-row">
                    <span><b>{qualityWarningLabel(warning.code)}</b><small>{#if typeof warning.start_seconds === "number" && typeof warning.duration_seconds === "number"}{warning.start_seconds.toFixed(2)}s 起 · 持续 {warning.duration_seconds.toFixed(2)}s{:else}{warning.message || "整段指标需要复核"}{#if typeof warning.value === "number"} · {warning.value.toFixed(1)} {warning.unit ?? ""}{/if}{/if}</small></span>
                    <button type="button" class="radar-scan" onclick={() => previewProduct(product, warning.start_seconds)}>定位复核</button>
                  </div>
                  {#if warning.storyboard_matches?.length}
                    <div class="quality-scene-matches" aria-label="关联分镜与源素材">
                      {#each warning.storyboard_matches as match (match.scene_id)}
                        <div class="quality-scene-match">
                          <span>
                            <b>{match.scene_id}</b>
                            <small>{match.source_file} · 镜头 {subtitleCueTime(match.scene_start_seconds)}–{subtitleCueTime(match.scene_end_seconds)} · 告警重叠 {match.overlap_seconds.toFixed(2)}s</small>
                          </span>
                          <button type="button" class="radar-scan" onclick={() => previewProduct(product, match.overlap_start_seconds)}>定位此镜头</button>
                        </div>
                      {/each}
                    </div>
                  {:else if warning.mapping_status === "outside_storyboard"}
                    <small class="quality-mapping-note">此告警时间不在已记录的分镜区间内，保留原片时间定位。</small>
                  {/if}
                {/each}
                <small>这些是黑帧、静帧或静音的启发式提示；有意的暗场、定格与留白不自动判为缺陷，也不会单独阻断技术 QA。</small>
              </div>
            {/if}
          </span>
          <div class="product-actions">
            <button type="button" class="radar-scan" onclick={() => toggleInitiativeTimeline(product)} disabled={timelineBusy} aria-expanded={selectedTimelineId === timelineInitiativeId(product)}>{selectedTimelineId === timelineInitiativeId(product) ? "收起时间线" : "创作时间线"}</button>
            {#if product.kind === "video_creator" && recipeTraceLink.status === "matched" && recipeTraceLink.attemptId}
              <button type="button" class="radar-scan" onclick={() => toggleVideoRecipeTrace(recipeTraceLink.attemptId!)} disabled={recipeTraceBusy} aria-expanded={selectedRecipeTraceAttemptId === recipeTraceLink.attemptId}>{selectedRecipeTraceAttemptId === recipeTraceLink.attemptId ? "收起配方追溯" : "配方追溯"}</button>
            {:else if product.kind === "video_creator"}
              <small class="quality-gate-line">{recipeTraceLink.status === "ambiguous" ? "存在多条匹配任务，已停止关联；需核对 Attempt 账本" : videoAttemptSummary?.attempts_truncated ? "最近 200 条账本中未找到匹配；更早记录尚未核验" : videoAttemptSummary ? "未找到对应的唯一视频任务；不猜测关联" : "视频任务账本暂不可用，配方追溯入口未启用"}</small>
            {/if}
            <button type="button" class="radar-scan" onclick={() => previewProduct(product)}>预览</button>
            {#if product.kind === "video_creator"}
              <button type="button" class="radar-scan" onclick={() => toggleProductVisualReview(product)} disabled={visualReviewBusy || visualReviewSubmitting} aria-expanded={selectedVisualReviewProductId === product.id}>
                {selectedVisualReviewProductId === product.id ? "收起视觉审片" : "人工视觉审片"}
              </button>
            {/if}
            {#if product.kind === "video_creator" && product.subtitle_review?.status === "pending_human_review"}
              <button type="button" class="radar-scan" onclick={() => toggleSubtitleReview(product)} aria-expanded={selectedSubtitleReviewProductId === product.id}>逐条字幕审校</button>
            {:else if product.kind === "video_creator" && product.subtitle_review?.status === "unavailable"}
              <small class="quality-gate-line">字幕审校资料未能与此作品版本匹配，暂不可审校</small>
            {:else if product.kind === "video_creator" && product.subtitle_review?.status === "ambiguous"}
              <small class="quality-gate-line">字幕审校来源不唯一，需先核对来源记录</small>
            {/if}
            {#if product.kind === "video_creator" && product.video_path}
              <button type="button" class="radar-scan" onclick={() => downloadVideo(product)}>下载 MP4</button>
            {/if}
            <button type="button" class="radar-scan" onclick={recordStudioTrailer}>直出预告片</button>
          </div>
        </div>
        {#if product.kind === "video_creator" && selectedVisualReviewProductId === product.id}
          <VideoVisualReview imageUrl={visualReviewSheetUrl} message={visualReviewMessage || (visualReviewBusy ? "正在读取联系表…" : "")} busy={visualReviewSubmitting} reviews={visualReviewRecords} revisionBrief={visualRevisionBrief} visualQuality={visualQualityReport} on:submit={(event) => submitProductVisualReview(product, event.detail)} />
          <div class="product-actions">
            <button type="button" class="radar-scan" onclick={() => previewProduct(product)}>打开完整原片复核</button>
            <button type="button" class="radar-scan" onclick={() => { if (selectedTimelineId !== timelineInitiativeId(product)) toggleInitiativeTimeline(product); }}>打开审片反馈</button>
          </div>
        {/if}
        {#if client}
          <InitiativePerformancePanel client={client} initiativeId={timelineInitiativeId(product)} />
        {/if}
        {#if product.kind === "video_creator" && recipeTraceLink.status === "matched" && recipeTraceLink.attemptId && selectedRecipeTraceAttemptId === recipeTraceLink.attemptId}
          <section class="video-recipe-trace" aria-label="产品配方来源追溯">
            {#if recipeTraceBusy}
              <small>正在读取候选、审批、Attempt 与产品指纹…</small>
            {:else if recipeTraceMessage}
              <small role="status">{recipeTraceMessage}</small>
            {:else if recipeTrace}
              <div class="video-recipe-trace-grid">
                <span><b>候选配方</b><small>{recipeTrace.candidate.candidate_id ?? "未关联"}</small></span>
                <span><b>配方 SHA-256</b><small>{recipeTrace.candidate.recipe_sha256?.slice(0, 20) ?? "未记录"}</small></span>
                <span><b>人工审批</b><small>{recipeTrace.approval.human_decision_verified ? "已核验" : "未核验"}{#if recipeTrace.approval.decision_actor} · {recipeTrace.approval.decision_actor}{/if}</small></span>
                <span><b>审批任务绑定</b><small>{recipeTrace.approval.attempt_matches_ticket === true ? "当前 Attempt 一致" : recipeTrace.approval.attempt_matches_ticket === false ? "Attempt 不匹配" : "旧记录未提供"}</small></span>
                <span><b>产品 Manifest</b><small>{recipeTrace.product.status}{#if recipeTrace.product.manifest_sha256} · {recipeTrace.product.manifest_sha256.slice(0, 20)}{/if}</small></span>
                <span><b>整链一致性</b><small>{recipeTrace.chain_consistent ? "通过" : "待核验 / 不一致"}</small></span>
                <span><b>发布权限</b><small>未授权 · {recipeTrace.release_review.status}</small></span>
              </div>
              <VideoReleaseReview review={recipeTrace.release_review} contactSheetUrl={contactSheetUrl} contactSheetMessage={contactSheetMessage} />
              <small>只读追溯：不启动生成、不修改账本、不触发发布。can_publish=false，发布仍须独立人工审核。</small>
            {/if}
          </section>
        {/if}
        {#if selectedSubtitleReviewProductId === product.id}
          <section class="product-review-form subtitle-review-workbench" aria-label="粤语字幕逐条人工审校">
            <b>粤语旁白 · 逐条字幕审校</b>
            <div class="product-actions">
              <button type="button" class="radar-scan" onclick={() => previewProduct(product)}>打开原片听审</button>
              <span>{subtitleReviewReviewedIndexes.length} / {subtitleReviewDocument?.segments.length ?? 0} 条已确认</span>
            </div>
            {#if subtitleReviewBusy}
              <small>正在读取与本产品音频哈希绑定的字幕审核资料…</small>
            {:else if subtitleReviewDocument}
              {#each subtitleReviewDocument.segments as segment (segment.index)}
                <div class="quality-warning-row subtitle-cue-row">
                  <label class="subtitle-cue-confirm">
                    <input
                      type="checkbox"
                      checked={subtitleReviewReviewedIndexes.includes(segment.index)}
                      onchange={(event) => markSubtitleCueReviewed(segment.index, (event.currentTarget as HTMLInputElement).checked)}
                    />
                    <span>已听审 #{segment.index} · {subtitleCueTime(segment.start_seconds)}–{subtitleCueTime(segment.end_seconds)}</span>
                  </label>
                  <small>ASR 原文：{segment.asr_text}</small>
                  <label>最终字幕（修改会另存为人工修订）
                    <textarea rows="2" maxlength="500" bind:value={subtitleReviewCorrections[segment.index]}></textarea>
                  </label>
                </div>
              {/each}
              <label>审核人
                <input maxlength="120" placeholder="填写实际审核人" bind:value={subtitleReviewReviewer} />
              </label>
              <label>审核者 ID（本地自报身份，未经过账号认证）
                <input maxlength="120" placeholder="例如 local-editor-1" bind:value={subtitleReviewReviewerId} />
              </label>
              <label>审核角色
                <input maxlength="80" placeholder="例如 subtitle_editor" bind:value={subtitleReviewReviewerRole} />
              </label>
              <label>审批理由
                <textarea rows="2" maxlength="2000" placeholder="说明已如何核对全部字幕、旁白和修订" bind:value={subtitleReviewRationale}></textarea>
              </label>
              <label>证据引用（每行一条，填写本次实际核对过的材料）
                <textarea rows="2" maxlength="2000" placeholder="例如 subtitle-review.json#segments" bind:value={subtitleReviewEvidenceRefs}></textarea>
              </label>
              <label>明确批准口令
                <input maxlength="40" placeholder="输入 APPROVE-HUMAN-REVIEW" bind:value={subtitleReviewConfirmation} />
              </label>
              <button type="button" class="feedback-submit" onclick={() => approveSubtitleReview(product)}
                disabled={subtitleReviewSubmitting || subtitleReviewReviewedIndexes.length !== subtitleReviewDocument.segments.length || subtitleReviewConfirmation !== "APPROVE-HUMAN-REVIEW" || !subtitleReviewReviewer.trim() || !subtitleReviewReviewerId.trim() || !subtitleReviewReviewerRole.trim() || !subtitleReviewRationale.trim() || !subtitleReviewEvidenceRefs.trim()}>
                {subtitleReviewSubmitting ? "正在生成新版本…" : "确认人工审校并生成新版本"}
              </button>
            {:else if subtitleReviewMessage}
              <small role="status">{subtitleReviewMessage}</small>
            {/if}
          </section>
        {/if}
        {#if selectedTimelineId === timelineInitiativeId(product)}
          <div class="initiative-timeline">
            {#if timelineBusy}
              <small>正在读取创作记录…</small>
            {:else if timelineMessage}
              <small>{timelineMessage}</small>
            {:else if initiativeTimeline}
              {#if product.kind === "video_creator" && product.creator_feedback_enabled && product.creator_initiative_id}
                <section class="product-review-form" aria-label="创作审片反馈">
                  <b>成片审片 · 回流到 璇玑 知识与进化系统</b>
                  <label>审片意见
                    <textarea bind:value={productReviewText} rows="3" maxlength="8000" placeholder="例如：第二个镜头切换突兀；主体运动不连贯；旁白与画面不同步…"></textarea>
                  </label>
                  <label>验收决定
                    <select bind:value={productReviewDecision}>
                      <option value="revise">需要修改</option>
                      <option value="reject">拒绝本版</option>
                      <option value="accept">验收通过</option>
                    </select>
                  </label>
                  <div class="product-actions">
                    <button type="button" class="feedback-submit" onclick={() => submitProductReview(product)} disabled={productReviewBusy || !productReviewText.trim()}>
                      {productReviewBusy ? "正在写入创作账本…" : "提交审片意见"}
                    </button>
                  </div>
                  {#if productReviewMessage}<small role="status">{productReviewMessage}</small>{/if}
                  <small>反馈先进入 Creator Initiative；下一轮自主研究会幂等同步到 Research Wiki 和 Capability Radar。用户意见是待核验信号，不会自动批准代码修改或发布成品。</small>
                </section>
              {:else if product.kind === "video_creator"}
                <small>该作品尚未绑定 Creator Initiative，因此暂不显示审片反馈入口。</small>
              {/if}
              <b>{initiativeTimeline.initiative.title} · 创作履历</b>
              {#if !initiativeTimeline.history_complete}
                <small>该项目在启用时间线之前已有历史；旧记录不会伪造补齐。</small>
              {/if}
              {#each initiativeTimeline.events as event (event.id)}
                <article class="timeline-event">
                  <b>{initiativeEventLabel(event)}</b>
                  <small>{initiativeEventDetail(event)} · {relativeTime(event.created_at)}</small>
                  {#if event.event_type === "knowledge_linked"}
                    <button type="button" class="radar-scan" onclick={() => openKnowledgeNode(String(event.details.knowledge_node_id ?? ""))} disabled={knowledgeNodeBusy}>查看知识节点</button>
                  {/if}
                </article>
              {/each}
              {#if knowledgeNodeBusy}
                <small>正在读取知识节点…</small>
              {:else if knowledgeNodeMessage}
                <small>{knowledgeNodeMessage}</small>
              {:else if selectedKnowledgeNode}
                <article class="timeline-event knowledge-node-detail">
                  <b>{selectedKnowledgeNode.title}</b>
                  <small>{selectedKnowledgeNode.node_type} · {selectedKnowledgeNode.status} · {String(selectedKnowledgeNode.metadata.epistemic_status ?? "")}</small>
                  <p>{selectedKnowledgeNode.summary}</p>
                </article>
              {/if}
              {#if !initiativeTimeline.events.length}
                <small>尚无可追溯事件。</small>
              {/if}
            {/if}
          </div>
        {/if}
      {/each}
    </div>
  {:else}
    <div class="empty-state compact">尚无自主创作产品。自主研究生成产品原型或完成视频制作后，会出现在这里。</div>
  {/if}
  <small class="artifact-note">产品原件保存在 data/products；视频素材放在 data/video_sources。视频工程 ZIP 包含 MP4、素材顺序清单和说明。所有产品初始为 testing，须人工验收后才能发布。</small>
</section>
{/if}

<style>
  .feedback-message {
    font-size: 11px;
    color: var(--jade);
    margin: 8px 0;
  }

  .oneclick-progress-panel {
    margin: 10px 0 8px;
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid rgba(212, 163, 89, 0.25);
    background: rgba(11, 16, 32, 0.55);
  }

  .oneclick-progress-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }

  .oneclick-progress-title {
    display: flex;
    align-items: baseline;
    gap: 8px;
    font-size: 12px;
  }

  .oneclick-progress-title strong {
    font-size: 15px;
    color: var(--gold, #d4a359);
    font-variant-numeric: tabular-nums;
  }

  .oneclick-progress-badges {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .oneclick-badge {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    color: inherit;
    font-variant-numeric: tabular-nums;
  }

  .oneclick-badge.is-cache {
    background: rgba(68, 212, 152, 0.16);
    color: var(--jade, #44d498);
    border: 1px solid rgba(68, 212, 152, 0.35);
  }

  .oneclick-badge.is-sse {
    background: rgba(92, 168, 255, 0.16);
    color: #8bc2ff;
  }

  .oneclick-badge.is-poll {
    background: rgba(212, 163, 89, 0.18);
    color: var(--gold, #d4a359);
  }

  .oneclick-progress-track {
    width: 100%;
    height: 7px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.09);
    overflow: hidden;
  }

  .oneclick-progress-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #d4a359 0%, #44d498 100%);
    transition: width 240ms ease;
  }

  .oneclick-stage-steps {
    list-style: none;
    margin: 8px 0 0;
    padding: 0;
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 4px;
  }

  .oneclick-stage-steps li {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 4px 2px;
    border-radius: 6px;
    font-size: 10px;
    opacity: 0.45;
    background: rgba(255, 255, 255, 0.03);
    transition: opacity 180ms ease, background 180ms ease;
  }

  .oneclick-stage-steps li.is-done {
    opacity: 0.95;
    background: rgba(68, 212, 152, 0.12);
    color: var(--jade, #44d498);
  }

  .oneclick-stage-steps li.is-active {
    opacity: 1;
    background: rgba(212, 163, 89, 0.18);
    color: var(--gold, #d4a359);
    outline: 1px solid rgba(212, 163, 89, 0.45);
  }

  @media (max-width: 720px) {
    .oneclick-stage-steps {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }

  .studio-hero {
    position: relative;
    border-radius: 18px;
    padding: 26px 28px;
    margin-bottom: 18px;
    border: 1px solid rgba(63, 102, 89, 0.22);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.88) 54%, rgba(246, 241, 231, 0.28) 100%),
      url("/assets/xuanji_studio_hero.jpg") right center / cover no-repeat;
    box-shadow: 0 10px 28px rgba(42, 54, 49, 0.08);
    color: #24332d;
  }

  .studio-hero-copy {
    max-width: 560px;
  }

  .studio-kicker {
    display: inline-block;
    font-size: 11px;
    letter-spacing: 0.14em;
    color: #3f6659;
    font-weight: 600;
    margin-bottom: 6px;
  }

  .studio-hero h1 {
    margin: 0 0 8px;
    font-size: 28px;
    line-height: 1.2;
    color: #1f2e28;
    font-weight: 700;
  }

  .studio-hero h1 em {
    font-style: normal;
    color: #3f6659;
  }

  .studio-hero p {
    margin: 0 0 16px;
    font-size: 13.5px;
    line-height: 1.6;
    color: #46574f;
  }

  .studio-hero-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }

  .sh-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 8px 16px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: rgba(255, 252, 245, 0.9);
    color: #24332d;
    transition: transform 150ms ease, background 150ms ease, border-color 150ms ease;
  }

  .sh-btn:hover:not(:disabled) {
    transform: translateY(-1px);
    border-color: #3f6659;
    background: #fffdf8;
  }

  .sh-btn:disabled {
    opacity: 0.6;
    cursor: wait;
  }

  .sh-btn.sh-primary {
    background: linear-gradient(135deg, #3f6659 0%, #2f5146 100%);
    color: #f8f3e9;
    border-color: #2f5146;
  }

  .sh-btn.sh-primary:hover:not(:disabled) {
    background: linear-gradient(135deg, #497667 0%, #375f52 100%);
  }

  .sh-btn.sh-ghost {
    background: rgba(246, 241, 231, 0.65);
    border-color: rgba(201, 169, 106, 0.45);
    color: #4a5a52;
  }

  .sh-hint {
    margin: 10px 0 0 !important;
    font-size: 12px !important;
    color: #3f6659 !important;
    font-weight: 500;
  }

  .studio-trailer-stage {
    margin-bottom: 18px;
    padding: 14px 16px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.36);
    background: linear-gradient(180deg, #f9f5ec 0%, #f2ebe0 100%);
    box-shadow: 0 8px 24px rgba(34, 48, 43, 0.08);
  }

  .sts-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
    font-size: 13px;
    color: #2c3e37;
  }

  .sts-actions {
    display: flex;
    gap: 8px;
  }

  .sts-video {
    width: 100%;
    max-height: 360px;
    border-radius: 12px;
    background: #14221e;
    display: block;
  }
</style>
