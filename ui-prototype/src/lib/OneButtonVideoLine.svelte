<script lang="ts">
  import { onDestroy } from "svelte";
  import {
    runSynergyOmniflow,
    type ApiClient,
    type ProductRecord,
  } from "./api";
  import {
    resolveGradeStyleBundle,
    type VideoBgmStyle,
    type VideoSubtitleStyle,
    type VideoTransitionStyle,
  } from "./videoStylePresets";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let quickLaunchRequest: {
    id: number;
    goal: string;
    mode: "full_loop" | "video_only" | "research_only";
  } | null = null;
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  const HOT_VIDEO_TOPICS = [
    "普通人用 AI 提升 5 倍效率的三个真实方法",
    "新手下班做副业最容易踩的 3 个大坑",
    "同城实体小店零广告费吸引精准顾客的秘诀",
    "每天只需 15 分钟告别拖延内耗的行动法则",
  ] as const;

  const COLOR_GRADES = [
    { id: "obsidian_gold", label: "黑金 Atelier", swatch: "#c8a24a" },
    { id: "midnight_slate", label: "午夜石板", swatch: "#5d728a" },
    { id: "cinema_teal_orange", label: "青橙电影", swatch: "#3d949b" },
    { id: "clean_editorial", label: "清透纪实", swatch: "#b8c0cc" },
    { id: "hk_neon_cinema", label: "港风霓虹", swatch: "#d4736c" },
  ] as const;

  let topic = "";
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let subtitleStyle: VideoSubtitleStyle = "editorial";
  let colorGrade: string = "obsidian_gold";
  let transitionStyle: VideoTransitionStyle = "cinema";
  let bgmStyle: VideoBgmStyle = "cinema_warm";
  type DirectorMode = "launch" | "explainer" | "talking_head" | "drama";
  let directorMode: DirectorMode = "launch";
  const DIRECTOR_MODES: Array<{ id: DirectorMode; label: string; hint: string }> = [
    { id: "launch", label: "产品发布片", hint: "节奏音乐 · 视觉冲击 · 产品卖点" },
    { id: "explainer", label: "知识讲解", hint: "数据叙事 · 图形动效 · 章节推进" },
    { id: "talking_head", label: "口播精剪", hint: "语音对齐 · 去冗剪辑 · 重点字幕" },
    { id: "drama", label: "剧情短片", hint: "角色连续性 · 场景调度 · 情绪节拍" },
  ];

  function buildDirectorBrief(subject: string): string {
    const briefs: Record<DirectorMode, string> = {
      launch: "制作商业级产品发布短片：前三秒强钩子，先展示真实使用场景，再逐项呈现核心卖点，最后给出明确行动号召。用节奏表驱动镜头、音乐落点与音效，避免静态图片轮播。",
      explainer: "制作有信息密度的知识讲解片：先提出问题，再用逐步展开的图表、标注、示意动画和章节卡解释结论；每个数字必须有来源或标注为示例，不得编造数据。",
      talking_head: "制作口播精剪片：以语音内容为主时间轴，按语义切分，保留自然停顿，去除明显口误和冗余；关键词字幕与画面重点逐词/逐句对齐，B-roll 必须服务当前语义。",
      drama: "制作剧情短片：先建立角色/场景/道具连续性表，再生成有景别变化的镜头；每个镜头明确人物动作、情绪、机位与转场，跨镜头保持角色外观和道具一致。",
    };
    return `${subject}\n\n【导演模式：${DIRECTOR_MODES.find((item) => item.id === directorMode)?.label ?? "产品发布片"}】\n${briefs[directorMode]}\n\n【统一制作要求】\n1. 先输出可执行分镜：镜头编号、画面主体、景别、机位/运镜、时长、旁白、字幕、音效/音乐落点。\n2. 采用可编辑的多轨思路组织画面、旁白、音乐、字幕和动效；镜头不是一张图配一段字幕的机械轮播。\n3. 动效优先采用可确定时间轴的 HTML/GSAP 或现有 Remotion 场景能力；最终由现有本地渲染链路输出 MP4。\n4. 角色/产品/视觉风格跨镜头保持一致；镜头节奏跟随旁白和音乐节拍。\n5. 输出可直接渲染的内容，不要只交付 ZIP、计划或空壳工程.`;
  }

  function selectColorGrade(id: string) {
    colorGrade = id;
    const bundle = resolveGradeStyleBundle(id);
    subtitleStyle = bundle.subtitleStyle;
    transitionStyle = bundle.transitionStyle;
    bgmStyle = bundle.bgmStyle;
  }

  let busy = false;
  let stepIdx = 0;
  let stepTimer: ReturnType<typeof setInterval> | null = null;
  let errorMsg = "";
  let noticeMsg = "";

  let activeTitle = "";
  let activeCaption = "";
  let activeVideoUrl = "";
  let handledQuickId = 0;
  let showPresets = false;
  let showSafeZone = true;
  let previewAspect: "9:16" | "16:9" = "9:16";
  let cacheTelemetry: { hitRatePct: number; bytesSavedKb: number } | null = null;

  type VideoShot = { scene_id: string; scene_name: string; shot_source?: string; provenance_category?: string; prompt?: string; actual_frames?: number; resolution?: string | null; generation_time_seconds?: number | null; vram_peak_gib?: number | null; qa_passed?: boolean | null; clip_sha256?: string | null; preview_url?: string | null; start_seconds?: number; end_seconds?: number; duration_seconds?: number; narration_text?: string; subtitle_text?: string };
  type VideoReworkRecord = { version: number; scene_id: string; revision_type?: string; edited_scene_count?: number; revision_reason?: string; revision_prompt?: string; preview_url?: string | null; download_url?: string | null; untouched_scenes_preserved?: boolean; untouched_scene_count?: number; full_decode_rc?: number | null; ffprobe_summary?: { width?: number; height?: number; duration_seconds?: number; codec_name?: string }; created_at?: string };
  type VideoTimelineResponse = { api_version: number; timeline?: { ok: boolean; status?: string; commander_task_id?: string; execution_status?: string; approval_status?: string; record?: VideoReworkRecord } };
  type VideoRun = { plan_id: string; topic?: string; platform?: string; created_at?: string; version_count?: number; scene_count?: number; duration_seconds?: number; width?: number; height?: number; fps?: number; preview_url?: string | null; download_url?: string | null; shots: VideoShot[]; rework_versions?: VideoReworkRecord[] };
  type VideoTelemetryResponse = { api_version: number; telemetry?: { video_runs?: VideoRun[] } };
  type VideoReworkResponse = { api_version: number; rework?: { ok: boolean; status?: string; commander_task_id?: string; execution_status?: string; approval_status?: string; record?: VideoReworkRecord } };

  let videoRuns: VideoRun[] = [];
  let videoRunsLoaded = false;
  let videoRunsLoading = false;
  let videoRunsError = "";
  let selectedPlanId = "";
  let selectedSceneId = "";
  let selectedVersion = -1;
  let selectedRun: VideoRun | null = null;
  let selectedShot: VideoShot | null = null;
  let selectedVersionRecord: VideoReworkRecord | null = null;
  let activeVersionPreviewPath = "";
  let activeVersionDownloadPath = "";
  let shotPreviewUrl = "";
  let shotPreviewPath = "";
  let shotPreviewLoading = false;
  let shotPreviewError = "";
  let shotPreviewRequest = 0;
  let versionPreviewUrl = "";
  let versionPreviewPath = "";
  let versionPreviewLoading = false;
  let versionPreviewError = "";
  let versionPreviewRequest = 0;
  let versionDownloadBusy = false;
  let versionDownloadError = "";
  let shotRevisionInstruction = "";
  let shotCameraMove = "slow_push_in";
  let shotFraming = "medium";
  let shotLighting = "soft_backlight";
  let shotComposition = "preserve_subject";
  let shotSource: "auto" | "comfyui" | "pil" = "auto";
  let wan21Frames = 9;
  let operatorIdentity = "user:local-operator";
  let shotReworkBusy = false;
  let shotReworkError = "";
  let shotReworkNotice = "";
  let timelineDrafts: Record<string, string> = {};
  let timelineSaveBusy = false;
  let timelineSaveError = "";
  let timelineSaveNotice = "";

  const GRADE_PREVIEW_STYLES: Record<string, { bg: string; accent: string; filter: string; subGlow: string }> = {
    obsidian_gold: {
      bg: "radial-gradient(circle at 28% 24%, rgba(200,162,74,0.28), rgba(11,14,22,0.96) 66%)",
      accent: "#e8c87a",
      filter: "contrast(1.06) saturate(0.95)",
      subGlow: "rgba(200,162,74,0.22)",
    },
    midnight_slate: {
      bg: "radial-gradient(circle at 30% 22%, rgba(93,114,138,0.34), rgba(9,13,20,0.96) 68%)",
      accent: "#b7c9de",
      filter: "contrast(1.04) saturate(0.88)",
      subGlow: "rgba(93,114,138,0.24)",
    },
    cinema_teal_orange: {
      bg: "radial-gradient(circle at 75% 24%, rgba(224,142,84,0.28), transparent 52%), radial-gradient(circle at 22% 70%, rgba(61,148,155,0.32), rgba(7,12,18,0.96) 70%)",
      accent: "#f0b07a",
      filter: "contrast(1.1) saturate(1.12)",
      subGlow: "rgba(61,148,155,0.25)",
    },
    clean_editorial: {
      bg: "radial-gradient(circle at 30% 25%, rgba(184,192,204,0.24), rgba(16,19,26,0.94) 68%)",
      accent: "#e6ebf2",
      filter: "contrast(1.02) brightness(1.04)",
      subGlow: "rgba(184,192,204,0.2)",
    },
    hk_neon_cinema: {
      bg: "radial-gradient(circle at 78% 22%, rgba(212,115,108,0.32), transparent 52%), radial-gradient(circle at 22% 78%, rgba(84,174,168,0.26), rgba(9,10,16,0.96) 70%)",
      accent: "#f29d94",
      filter: "contrast(1.12) saturate(1.16)",
      subGlow: "rgba(212,115,108,0.24)",
    },
  };

  $: previewTone = GRADE_PREVIEW_STYLES[colorGrade] ?? GRADE_PREVIEW_STYLES.obsidian_gold;
  $: previewHeadline = topic.trim() ? topic.trim().slice(0, 14) : "每日 15 分钟行动法则";

  $: videoProducts = products.filter((p) => Boolean(p.video_path));
  $: activeGrade = COLOR_GRADES.find((g) => g.id === colorGrade) ?? COLOR_GRADES[0];

  function clearVideoBlob(): void {
    if (activeVideoUrl) {
      URL.revokeObjectURL(activeVideoUrl);
      activeVideoUrl = "";
    }
  }

  async function loadAndPlayProductVideo(
    initId: string,
    verId: string,
    titleText: string,
    captionText?: string,
  ): Promise<void> {
    if (!client) return;
    clearVideoBlob();
    const blob = await client.downloadVideo(initId, verId);
    activeVideoUrl = URL.createObjectURL(blob);
    activeTitle = titleText;
    activeCaption =
      captionText ||
      `${titleText}\n建议先收藏慢看，按步骤直接落地。\n#实用干货 #效率提升 #认知破局 #实战分享`;
  }

  function commanderMediaUrl(path?: string | null): string {
    if (!path) return "";
    if (/^https?:\/\//i.test(path)) return path;
    const root = baseUrl.replace(/\/+$/, "");
    return root + (path.startsWith("/") ? path : "/" + path);
  }

  async function commanderRequest<T>(route: string, payload?: Record<string, unknown>): Promise<T> {
    const root = baseUrl.replace(/\/+$/, "");
    const response = await fetch(root + "/api/v1/commander/" + route, {
      method: payload ? "POST" : "GET",
      headers: {
        ...(payload ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: "Bearer " + token } : {}),
      },
      body: payload ? JSON.stringify(payload) : undefined,
      cache: "no-store",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = data && typeof data === "object" ? (data.error || data.detail) : null;
      throw new Error(typeof detail === "string" ? detail : "Commander 请求失败：HTTP " + response.status);
    }
    return data as T;
  }

  async function fetchCommanderMediaBlob(path: string): Promise<Blob> {
    if (!path.startsWith("/api/v1/commander/video-media?")) {
      throw new Error("拒绝读取非本机 Commander 视频媒体地址");
    }
    const response = await fetch(commanderMediaUrl(path), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      cache: "no-store",
    });
    if (!response.ok) {
      const body = await response.text().catch(() => "");
      throw new Error(body.slice(0, 220) || `媒体读取失败：HTTP ${response.status}`);
    }
    const blob = await response.blob();
    if (!blob.size) throw new Error("媒体文件为空，无法预览");
    return blob;
  }

  async function loadShotPreview(path: string): Promise<void> {
    if (path === shotPreviewPath && (shotPreviewUrl || shotPreviewLoading)) return;
    shotPreviewPath = path;
    const request = ++shotPreviewRequest;
    if (shotPreviewUrl) URL.revokeObjectURL(shotPreviewUrl);
    shotPreviewUrl = "";
    shotPreviewError = "";
    shotPreviewLoading = Boolean(path);
    if (!path) return;
    try {
      const blob = await fetchCommanderMediaBlob(path);
      const nextUrl = URL.createObjectURL(blob);
      if (request !== shotPreviewRequest) {
        URL.revokeObjectURL(nextUrl);
        return;
      }
      shotPreviewUrl = nextUrl;
    } catch (err) {
      if (request === shotPreviewRequest) shotPreviewError = err instanceof Error ? err.message : "镜头预览读取失败";
    } finally {
      if (request === shotPreviewRequest) shotPreviewLoading = false;
    }
  }

  async function loadVersionPreview(path: string): Promise<void> {
    if (path === versionPreviewPath && (versionPreviewUrl || versionPreviewLoading)) return;
    versionPreviewPath = path;
    const request = ++versionPreviewRequest;
    if (versionPreviewUrl) URL.revokeObjectURL(versionPreviewUrl);
    versionPreviewUrl = "";
    versionPreviewError = "";
    versionPreviewLoading = Boolean(path);
    if (!path) return;
    try {
      const blob = await fetchCommanderMediaBlob(path);
      const nextUrl = URL.createObjectURL(blob);
      if (request !== versionPreviewRequest) {
        URL.revokeObjectURL(nextUrl);
        return;
      }
      versionPreviewUrl = nextUrl;
    } catch (err) {
      if (request === versionPreviewRequest) versionPreviewError = err instanceof Error ? err.message : "成片预览读取失败";
    } finally {
      if (request === versionPreviewRequest) versionPreviewLoading = false;
    }
  }

  async function downloadSelectedVersion(): Promise<void> {
    const path = activeVersionDownloadPath;
    if (!path || versionDownloadBusy) return;
    versionDownloadBusy = true;
    versionDownloadError = "";
    const downloadName = `${(selectedRun?.topic || selectedRun?.plan_id || "video").slice(0, 32)}_v${selectedVersion}.mp4`;
    try {
      const blob = await fetchCommanderMediaBlob(path);
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = downloadName;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 15000);
    } catch (err) {
      versionDownloadError = err instanceof Error ? err.message : "成片下载失败";
    } finally {
      versionDownloadBusy = false;
    }
  }

  function selectVideoPlan(planId: string): void {
    const run = videoRuns.find((item) => item.plan_id === planId);
    selectedPlanId = planId;
    selectedSceneId = run?.shots?.[0]?.scene_id ?? "";
    selectedVersion = Math.max(0, ...(run?.rework_versions ?? []).map((record) => record.version));
    resetTimelineDrafts(run ?? null);
    shotRevisionInstruction = "";
    shotReworkError = "";
    shotReworkNotice = "";
  }

  type TtsEngineMode = "fusion" | "voxcpm2" | "moss_vd";
  interface TtsPreviewPayload {
    ok: boolean;
    filename: string;
    url: string;
    download_url: string;
    engine: string;
    engines_used: string[];
    fusion_mode: string;
    language: string;
    sample_rate: number;
    duration_seconds: number;
    elapsed_ms: number;
    rtf: number;
    cache_hits: number;
    cache_misses: number;
    precision?: Record<string, string> | string | null;
    device?: Record<string, string> | string | null;
  }
  let ttsEngine: TtsEngineMode = "fusion";
  let ttsVoiceDesc = "";
  let ttsText = "大家好，今日用璇玑试下本地粤语配音效果，唔使联网，直出高清音质！";
  let ttsBusy = false;
  let ttsError = "";
  let ttsResult: TtsPreviewPayload | null = null;
  let ttsAudioUrl = "";
  let ttsDownloadUrl = "";

  function formatTtsEngineLabel(id?: string): string {
    if (id === "voxcpm2") return "VoxCPM 2";
    if (id === "moss_voice_generator" || id === "moss_vd") return "MOSS-VG";
    if (id === "tts_fusion") return "双引擎超融合";
    return id || "本地引擎";
  }

  interface ShowcaseOutputItem {
    name: string;
    label?: string;
    kind: "video" | "audio" | "image";
    size_bytes: number;
    mtime_iso: string;
    url: string;
    poster_url?: string;
    download_url: string;
  }
  let showcaseOutputs: ShowcaseOutputItem[] = [];
  let showcaseLoading = false;
  let showcaseLoadedOnce = false;
  let showcaseError = "";

  function formatBytesCompact(bytes: number): string {
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }

  async function loadShowcaseOutputs(): Promise<void> {
    if (!connected || !baseUrl || showcaseLoading) return;
    showcaseLoading = true;
    showcaseError = "";
    try {
      const res = await commanderRequest<{ api_version: number; outputs: ShowcaseOutputItem[] }>("showcase-outputs");
      showcaseOutputs = Array.isArray(res.outputs) ? res.outputs : [];
      showcaseLoadedOnce = true;
    } catch (err) {
      showcaseError = err instanceof Error ? err.message : "作品暂时无法读取，请稍后重试。";
    } finally {
      showcaseLoading = false;
    }
  }

  $: if (connected && baseUrl && !showcaseLoadedOnce && !showcaseLoading) {
    void loadShowcaseOutputs();
  }

  type PosterRatioId = "3:4" | "9:16" | "16:9";
  const POSTER_RATIOS: ReadonlyArray<{ id: PosterRatioId; label: string; width: number; height: number }> = [
    { id: "3:4", label: "3:4 小红书/朋友圈", width: 900, height: 1200 },
    { id: "9:16", label: "9:16 抖音/视频号", width: 1080, height: 1920 },
    { id: "16:9", label: "16:9 横屏海报", width: 1280, height: 720 },
  ];
  const POSTER_BACKGROUNDS: ReadonlyArray<{ id: string; label: string; src: string }> = [
    { id: "astrolabe", label: "浑天仪", src: "/assets/xuanji_hero_astrolabe.jpg" },
    { id: "wave", label: "声波流", src: "/assets/xuanji_voice_wave.jpg" },
    { id: "gift", label: "火漆礼卡", src: "/assets/xuanji_gift_card.jpg" },
    { id: "wheel", label: "星盘罗盘", src: "/assets/xuanji_destiny_wheel.jpg" },
    { id: "poster34", label: "星环竖版", src: "/assets/xuanji_poster_3x4.jpg" },
    { id: "festival", label: "红金节日", src: "/assets/xuanji_festival_redpacket.jpg" },
  ];
  let posterRatio: PosterRatioId = "3:4";
  let posterBgId = "astrolabe";
  let posterCustomBgUrl = "";
  let posterCustomBgName = "";
  type PosterThemeId = "gold" | "crimson" | "jade" | "mono";
  const POSTER_THEMES: Array<{
    id: PosterThemeId;
    label: string;
    accent: string;
    border: string;
    tint: string;
    badgeBg: string;
    footer: string;
  }> = [
    {
      id: "gold",
      label: "黑金经典",
      accent: "#f2cf7e",
      border: "rgba(230, 190, 108, 0.55)",
      tint: "rgba(11, 16, 25, 0.58)",
      badgeBg: "rgba(230, 190, 108, 0.16)",
      footer: "rgba(230, 190, 108, 0.88)",
    },
    {
      id: "crimson",
      label: "红金贺岁",
      accent: "#ffd28a",
      border: "rgba(220, 72, 68, 0.62)",
      tint: "rgba(42, 10, 14, 0.55)",
      badgeBg: "rgba(196, 46, 48, 0.34)",
      footer: "rgba(255, 210, 138, 0.90)",
    },
    {
      id: "jade",
      label: "翡翠清冷",
      accent: "#7ce6c4",
      border: "rgba(79, 209, 165, 0.55)",
      tint: "rgba(8, 28, 28, 0.55)",
      badgeBg: "rgba(79, 209, 165, 0.18)",
      footer: "rgba(124, 230, 196, 0.90)",
    },
    {
      id: "mono",
      label: "极简曜石",
      accent: "#f4f6fa",
      border: "rgba(226, 232, 240, 0.42)",
      tint: "rgba(8, 10, 14, 0.66)",
      badgeBg: "rgba(255, 255, 255, 0.12)",
      footer: "rgba(226, 232, 240, 0.82)",
    },
  ];
  let posterThemeId: PosterThemeId = "gold";
  let posterBadge = "粤语直出";
  let posterTitle = "本地粤语超融合配音台，唔使联网直出高清音质";
  let posterSubtitle = "VoxCPM 2 · RX 6750 GRE 48kHz 母带级直出";
  let posterContact = "";
  let gridShowIndex = true;
  let gridTiles: Array<{ index: number; label: string; url: string }> = [];
  let posterCanvas: HTMLCanvasElement | null = null;
  let posterDataUrl = "";
  let posterCopiedName = "";
  const posterImgCache = new Map<string, HTMLImageElement>();

  function getPosterRatioSpec() {
    return POSTER_RATIOS.find((r) => r.id === posterRatio) ?? POSTER_RATIOS[0];
  }

  function getPosterBgSrc() {
    if (posterBgId === "custom" && posterCustomBgUrl) return posterCustomBgUrl;
    return (POSTER_BACKGROUNDS.find((b) => b.id === posterBgId) ?? POSTER_BACKGROUNDS[0]).src;
  }

  function getPosterTheme() {
    return POSTER_THEMES.find((t) => t.id === posterThemeId) ?? POSTER_THEMES[0];
  }

  function handleCustomBgUpload(ev: Event): void {
    const input = ev.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    if (posterCustomBgUrl) {
      try { URL.revokeObjectURL(posterCustomBgUrl); } catch {}
    }
    posterCustomBgUrl = URL.createObjectURL(file);
    posterCustomBgName = file.name.length > 14 ? file.name.slice(0, 12) + "…" : file.name;
    posterBgId = "custom";
    renderPosterCanvas();
  }

  function wrapCanvasLines(
    ctx: CanvasRenderingContext2D,
    text: string,
    maxWidth: number,
    maxLines: number
  ): string[] {
    const clean = text.trim();
    if (!clean) return [];
    const lines: string[] = [];
    let current = "";
    for (const ch of clean) {
      if (ch === "\n") {
        if (current) lines.push(current);
        current = "";
        if (lines.length >= maxLines) break;
        continue;
      }
      const next = current + ch;
      if (ctx.measureText(next).width > maxWidth && current) {
        lines.push(current);
        current = ch;
        if (lines.length >= maxLines) {
          lines[maxLines - 1] = lines[maxLines - 1].slice(0, -1) + "…";
          return lines;
        }
      } else {
        current = next;
      }
    }
    if (current && lines.length < maxLines) lines.push(current);
    return lines;
  }

  function drawCoverImage(
    ctx: CanvasRenderingContext2D,
    img: HTMLImageElement,
    W: number,
    H: number
  ): void {
    const iw = img.naturalWidth || img.width;
    const ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    const scale = Math.max(W / iw, H / ih);
    const dw = iw * scale;
    const dh = ih * scale;
    ctx.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
  }

  function renderPosterCanvas(): void {
    if (!posterCanvas) return;
    const spec = getPosterRatioSpec();
    const theme = getPosterTheme();
    const W = spec.width;
    const H = spec.height;
    posterCanvas.width = W;
    posterCanvas.height = H;
    const ctx = posterCanvas.getContext("2d");
    if (!ctx) return;

    // 1. Base obsidian gradient
    const bgGrad = ctx.createLinearGradient(0, 0, W, H);
    bgGrad.addColorStop(0, "#0b1019");
    bgGrad.addColorStop(1, "#141a26");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    // 2. Background artwork if loaded
    const src = getPosterBgSrc();
    const cached = posterImgCache.get(src);
    if (cached && cached.complete && cached.naturalWidth > 0) {
      drawCoverImage(ctx, cached, W, H);
    } else if (!cached && typeof Image !== "undefined") {
      const im = new Image();
      im.onload = () => renderPosterCanvas();
      im.src = src;
      posterImgCache.set(src, im);
    }

    // 3. Dark obsidian scrim for guaranteed readability
    const scrim = ctx.createLinearGradient(0, 0, 0, H);
    scrim.addColorStop(0, "rgba(8, 11, 18, 0.56)");
    scrim.addColorStop(0.5, "rgba(8, 11, 18, 0.68)");
    scrim.addColorStop(1, "rgba(8, 11, 18, 0.92)");
    ctx.fillStyle = scrim;
    ctx.fillRect(0, 0, W, H);

    // 4. Champagne gold Atelier frame
    const pad = Math.round(Math.min(W, H) * 0.055);
    ctx.strokeStyle = "rgba(230, 190, 108, 0.55)";
    ctx.lineWidth = Math.max(2, Math.round(W * 0.0028));
    ctx.strokeRect(pad, pad, W - pad * 2, H - pad * 2);

    const innerX = pad + Math.round(W * 0.055);
    const maxTextW = W - innerX * 2;
    const isWide = posterRatio === "16:9";

    // 5. Badge pill
    const badgeText = posterBadge.trim();
    const badgeY = pad + Math.round(H * (isWide ? 0.08 : 0.065));
    if (badgeText) {
      const badgeSize = Math.round(Math.min(W, H) * 0.036);
      ctx.font = `600 ${badgeSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
      const tw = ctx.measureText(badgeText).width;
      const bw = Math.min(maxTextW, tw + badgeSize * 1.4);
      const bh = badgeSize * 1.85;
      ctx.fillStyle = theme.badgeBg;
      ctx.strokeStyle = "rgba(230, 190, 108, 0.72)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(innerX, badgeY, bw, bh, bh / 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#f4d78e";
      ctx.textBaseline = "middle";
      ctx.fillText(badgeText, innerX + badgeSize * 0.7, badgeY + bh / 2 + 1);
    }

    // 6. Auto-wrapped main title (strict pixel-width guard)
    const titleSize = Math.round(
      isWide ? H * 0.095 : posterRatio === "9:16" ? W * 0.082 : W * 0.086
    );
    ctx.font = `700 ${titleSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
    const titleLines = wrapCanvasLines(ctx, posterTitle, maxTextW, isWide ? 3 : 4);
    const lineH = titleSize * 1.32;
    const subSize = Math.round(Math.min(W, H) * (isWide ? 0.044 : 0.036));
    const subLines = posterSubtitle.trim()
      ? (() => {
          ctx.font = `400 ${subSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
          return wrapCanvasLines(ctx, posterSubtitle, maxTextW, 2);
        })()
      : [];

    const totalBlockH =
      titleLines.length * lineH + (subLines.length ? subSize * 1.4 * subLines.length + 28 : 0);
    let curY = Math.round((H - totalBlockH) / 2 + (isWide ? 14 : 24));

    ctx.font = `700 ${titleSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
    ctx.textBaseline = "top";
    ctx.shadowColor = "rgba(0, 0, 0, 0.65)";
    ctx.shadowBlur = 16;
    titleLines.forEach((line, idx) => {
      ctx.fillStyle = idx === titleLines.length - 1 && titleLines.length > 1 ? theme.accent : "#f7f3eb";
      ctx.fillText(line, innerX, curY);
      curY += lineH;
    });

    // 7. Subtitle
    if (subLines.length) {
      curY += 20;
      ctx.shadowBlur = 8;
      ctx.font = `400 ${subSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
      ctx.fillStyle = "rgba(232, 236, 244, 0.86)";
      subLines.forEach((line) => {
        ctx.fillText(line, innerX, curY);
        curY += subSize * 1.42;
      });
    }
    ctx.shadowBlur = 0;

    // 7b. Optional merchant contact / lead-gen pill badge
    const contactText = posterContact.trim();
    if (contactText) {
      const cSize = Math.round(Math.min(W, H) * 0.025);
      ctx.font = `600 ${cSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
      const maxCW = W - pad * 2 - innerX * 1.1;
      const shown =
        ctx.measureText(contactText).width <= maxCW
          ? contactText
          : contactText.slice(0, 26) + "…";
      const cw = ctx.measureText(shown).width + 32;
      const ch = Math.round(cSize * 1.9);
      const cx = W - innerX - cw;
      const cy = H - pad - Math.round(H * 0.04) - ch - Math.round(cSize * 1.85);
      const r = Math.round(ch / 2);
      ctx.beginPath();
      ctx.roundRect(cx, cy, cw, ch, r);
      ctx.fillStyle = "rgba(18, 22, 32, 0.82)";
      ctx.fill();
      ctx.strokeStyle = "rgba(230, 190, 108, 0.65)";
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.fillStyle = "#f2cf7e";
      ctx.textBaseline = "middle";
      ctx.fillText(shown, cx + 16, cy + ch / 2 + 1);
    }

    // 8. Brand watermark footer
    const footSize = Math.round(Math.min(W, H) * 0.028);
    ctx.font = `500 ${footSize}px "Noto Sans CJK SC", "PingFang SC", system-ui, sans-serif`;
    ctx.fillStyle = theme.footer;
    ctx.textBaseline = "bottom";
    const footY = H - pad - Math.round(H * 0.04);
    ctx.fillText("璇玑工坊", innerX, footY);
    const meta = `${spec.id} · ${spec.width}×${spec.height}`;
    ctx.fillStyle = "rgba(220, 224, 232, 0.58)";
    const mw = ctx.measureText(meta).width;
    ctx.fillText(meta, W - innerX - mw, footY);

    try {
      posterDataUrl = posterCanvas.toDataURL("image/png");
    } catch {
      posterDataUrl = "";
    }
  }

  function syncPosterFromActiveCopy(): void {
    const srcTitle = topic.trim() || activeTitle.trim() || ttsText.trim();
    if (srcTitle) posterTitle = srcTitle;
    if (ttsVoiceDesc.trim()) posterSubtitle = ttsVoiceDesc.trim();
    posterBadge = language === "zh-HK" ? "粤语直出" : "高清母带";
  }

  function generateNineGrid(): void {
    if (!posterCanvas) return;
    const sw = posterCanvas.width;
    const sh = posterCanvas.height;
    if (!sw || !sh) return;
    const side = Math.min(sw, sh);
    const sx0 = Math.round((sw - side) / 2);
    const sy0 = Math.round((sh - side) / 2);
    const cellSrc = side / 3;
    const tilePx = 360;
    const out: Array<{ index: number; label: string; url: string }> = [];
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 3; c++) {
        const idx = r * 3 + c + 1;
        const label = `${String(idx).padStart(2, "0")}/09`;
        const tile = document.createElement("canvas");
        tile.width = tilePx;
        tile.height = tilePx;
        const tctx = tile.getContext("2d");
        if (!tctx) continue;
        tctx.drawImage(
          posterCanvas,
          sx0 + c * cellSrc,
          sy0 + r * cellSrc,
          cellSrc,
          cellSrc,
          0,
          0,
          tilePx,
          tilePx
        );
        if (gridShowIndex) {
          tctx.strokeStyle = "rgba(230, 190, 108, 0.35)";
          tctx.lineWidth = 2;
          tctx.strokeRect(1, 1, tilePx - 2, tilePx - 2);
          tctx.font = '600 18px "Noto Sans CJK SC", system-ui, sans-serif';
          const tw = tctx.measureText(label).width + 18;
          const th = 28;
          tctx.beginPath();
          tctx.roundRect(tilePx - tw - 12, 12, tw, th, 6);
          tctx.fillStyle = "rgba(11, 16, 25, 0.78)";
          tctx.fill();
          tctx.strokeStyle = "rgba(230, 190, 108, 0.65)";
          tctx.lineWidth = 1;
          tctx.stroke();
          tctx.fillStyle = "#f2cf7e";
          tctx.textBaseline = "middle";
          tctx.fillText(label, tilePx - tw - 3, 12 + th / 2 + 0.5);
        }
        try {
          out.push({ index: idx, label, url: tile.toDataURL("image/png") });
        } catch {
          // ignore export failure
        }
      }
    }
    gridTiles = out;
  }

  async function copyShowcaseScript(itemName: string): Promise<void> {
    const textToCopy = (ttsText.trim() || activeCaption.trim() || activeTitle.trim() || topic.trim());
    if (!textToCopy) return;
    try {
      await navigator.clipboard.writeText(textToCopy);
      posterCopiedName = itemName;
      setTimeout(() => {
        if (posterCopiedName === itemName) posterCopiedName = "";
      }, 2000);
    } catch {
      // Fallback ignored if clipboard blocked
    }
  }

  type CopyPlatformId = "xhs" | "douyin" | "moments";
  const COPY_PLATFORMS: ReadonlyArray<{ id: CopyPlatformId; label: string }> = [
    { id: "xhs", label: "小红书" },
    { id: "douyin", label: "抖音/视频号" },
    { id: "moments", label: "朋友圈私域" },
  ];
  let copyPlatform: CopyPlatformId = "xhs";
  let platformCopyCopied = false;

  function buildPlatformCopy(
    platform: CopyPlatformId,
    title: string,
    subtitle: string,
    badge: string,
    script: string,
    lang: "zh-CN" | "zh-HK",
  ): string {
    const t = title.trim() || "本地超融合直出，零等待出成品";
    const s = subtitle.trim() || "高清母带画质 · 离线直出";
    const b = badge.trim() || (lang === "zh-HK" ? "粤语直出" : "高清直出");
    const body = script.trim() || t;
    const isCantonese = lang === "zh-HK";

    if (platform === "xhs") {
      const hook = isCantonese ? `【${b}】唔使再等！${t}` : `【${b}】真的绝了！${t}`;
      const cta = isCantonese
        ? "想要原片同款模板？评论区留【666】或直接私信我发你。"
        : "想拿同款封面与配音模板？评论区留【666】或直接私信我。";
      const tags = isCantonese
        ? "#粤语配音 #本地AI #效率神器 #自媒体工具 #高清直出"
        : "#自媒体工具 #高效创作 #配音神器 #爆款封面 #本地直出";
      return `${hook}

这波直接把门槛打下来：
• ${s}
• 封面/文案/配音一站直出，不用来回倒腾
• 口播参考：「${body}」

${cta}

${tags}`;
    }

    if (platform === "douyin") {
      const hook3s = isCantonese
        ? `前3秒钩子：仲喺度逐个剪封面同配音？睇下我呢套${b}！`
        : `前3秒钩子：还在花半天做封面和配音？看我这套${b}！`;
      const endCta = isCantonese
        ? "结尾引导：觉得顺耳顺眼就点个赞，想要同款直接喺评论区打【想要】！"
        : "结尾引导：觉得质感在线就点个赞，想要同款评论区扣【想要】！";
      return `${hook3s}

口播正文：
${body}

画面卖点：${t} ｜ ${s}

${endCta}`;
    }

    const offerLine = isCantonese ? `今日先开放【${b}】名额，先到先得。` : `今天开放【${b}】体验名额，先到先得。`;
    const dmLine = isCantonese
      ? "直接私信我「配音」或「封面」，马上发你实测成品。"
      : "直接私信我「配音」或「封面」，马上把实测成品发你。";
    return `${t}

${s}

实测口播：「${body}」
${offerLine}

${dmLine}`;
  }

  $: generatedPlatformCopy = buildPlatformCopy(
    copyPlatform,
    posterTitle,
    posterSubtitle,
    posterBadge,
    ttsText,
    language,
  );

  async function copyCurrentPlatformText(): Promise<void> {
    if (!generatedPlatformCopy.trim()) return;
    try {
      await navigator.clipboard.writeText(generatedPlatformCopy);
      platformCopyCopied = true;
      setTimeout(() => {
        platformCopyCopied = false;
      }, 2000);
    } catch {
      // Fallback ignored if clipboard blocked
    }
  }

  $: if (posterCanvas) {
    void posterRatio;
    void posterBgId;
    void posterBadge;
    void posterTitle;
    void posterSubtitle;
    void posterContact;
    void posterThemeId;
    void posterCustomBgUrl;
    renderPosterCanvas();
  }

  async function runTtsPreview(): Promise<void> {
    const cleanText = ttsText.trim();
    if (!cleanText || ttsBusy || !connected || !baseUrl) return;
    ttsBusy = true;
    ttsError = "";
    try {
      const res = await commanderRequest<{ api_version: number; tts_preview: TtsPreviewPayload }>(
        "tts-preview",
        {
          text: cleanText,
          language,
          engine: ttsEngine,
          voice_desc: ttsVoiceDesc.trim(),
        }
      );
      const data = res.tts_preview;
      if (!data?.ok || !data.url) {
        throw new Error("配音合成未返回有效音频");
      }
      ttsResult = data;
      const bust = `?t=${Date.now()}`;
      ttsAudioUrl = commanderMediaUrl(data.url) + bust;
      ttsDownloadUrl = commanderMediaUrl(data.download_url);
      void loadShowcaseOutputs();
    } catch (err) {
      ttsError = err instanceof Error ? err.message : "配音试听失败";
    } finally {
      ttsBusy = false;
    }
  }

  async function loadVideoRuns(preferredPlanId = ""): Promise<void> {
    if (!connected || !baseUrl || videoRunsLoading) return;
    videoRunsLoading = true;
    videoRunsError = "";
    try {
      const response = await commanderRequest<VideoTelemetryResponse>("video-telemetry");
      const rows = Array.isArray(response.telemetry?.video_runs) ? response.telemetry.video_runs : [];
      videoRuns = rows;
      const previousPlanId = selectedPlanId;
      const preferred = preferredPlanId || selectedPlanId;
      selectedPlanId = rows.some((run) => run.plan_id === preferred)
        ? preferred
        : (rows[0]?.plan_id ?? "");
      const run = rows.find((item) => item.plan_id === selectedPlanId);
      const latestVersion = Math.max(0, ...(run?.rework_versions ?? []).map((record) => record.version));
      if (selectedPlanId !== previousPlanId) {
        selectedSceneId = run?.shots?.[0]?.scene_id ?? "";
        selectedVersion = latestVersion;
        resetTimelineDrafts(run ?? null);
      } else {
        if (!run?.shots?.some((shot) => shot.scene_id === selectedSceneId)) {
          selectedSceneId = run?.shots?.[0]?.scene_id ?? "";
        }
        const availableVersions = [0, ...(run?.rework_versions ?? []).map((record) => record.version)];
        if (!availableVersions.includes(selectedVersion)) selectedVersion = latestVersion;
      }
      videoRunsLoaded = true;
    } catch (err) {
      videoRunsError = err instanceof Error ? err.message : "镜头档案读取失败";
      videoRunsLoaded = true;
    } finally {
      videoRunsLoading = false;
    }
  }

  async function reworkSelectedShot(): Promise<void> {
    const targetRun = selectedRun;
    const targetShot = selectedShot;
    if (!targetRun || !targetShot || shotReworkBusy || videoRunsLoading) return;
    const instruction = shotRevisionInstruction.trim();
    if (!instruction || instruction.length > 500) {
      shotReworkError = "写下这一个镜头要怎样改变（1–500 字）。";
      return;
    }
    if (!/^(user|human):[\w.@-]{1,64}$/.test(operatorIdentity.trim())) {
      shotReworkError = "请使用有效的人工操作身份（user: 或 human: 前缀）。";
      return;
    }
    shotReworkBusy = true;
    shotReworkError = "";
    shotReworkNotice = "";
    try {
      const response = await commanderRequest<VideoReworkResponse>("video-rework", {
        plan_id: targetRun.plan_id,
        scene_id: targetShot.scene_id,
        revision_reason: instruction,
        revision_prompt: instruction,
        shot_source: shotSource,
        wan21_num_frames: wan21Frames,
        approved_by: operatorIdentity.trim(),
        confirmation: "REWORK-VIDEO-SHOT",
      });
      const result = response.rework;
      if (!result?.ok || !result.record) {
        throw new Error(result?.status || "单镜头返工未成功；原视频保持不变。请检查生成环境和 Commander 返回状态。");
      }
      shotReworkNotice = "镜头 " + targetShot.scene_id + " 已生成 v" + result.record.version + "；原始 v0 与其他镜头保留。";
      shotRevisionInstruction = "";
      selectedSceneId = targetShot.scene_id;
      selectedVersion = result.record.version;
      await loadVideoRuns(targetRun.plan_id);
    } catch (err) {
      shotReworkError = err instanceof Error ? err.message : "单镜头返工失败";
    } finally {
      shotReworkBusy = false;
    }
  }


  function formatVideoTime(seconds?: number): string {
    const safe = Number.isFinite(seconds) ? Math.max(0, Number(seconds)) : 0;
    const minutes = Math.floor(safe / 60);
    const rest = (safe - minutes * 60).toFixed(1).padStart(4, "0");
    return String(minutes).padStart(2, "0") + ":" + rest;
  }

  function resetTimelineDrafts(run: VideoRun | null): void {
    timelineDrafts = Object.fromEntries(
      (run?.shots ?? []).map((shot) => [
        shot.scene_id,
        shot.subtitle_text ?? shot.narration_text ?? "",
      ]),
    );
    timelineSaveError = "";
    timelineSaveNotice = "";
  }

  async function renderEditedTimeline(): Promise<void> {
    const targetRun = selectedRun;
    if (!targetRun || timelineSaveBusy || shotReworkBusy || !connected || videoRunsLoading) return;
    if (!/^(user|human):[\w.@-]{1,64}$/.test(operatorIdentity.trim())) {
      timelineSaveError = "请先填写有效的人工操作身份（user: 或 human: 前缀）。";
      return;
    }
    const subtitles = targetRun.shots.map((shot) => ({
      scene_id: shot.scene_id,
      subtitle_text: timelineDrafts[shot.scene_id] ?? shot.subtitle_text ?? shot.narration_text ?? "",
    }));
    const changed = subtitles.filter((item) =>
      item.subtitle_text !== (targetRun.shots.find((shot) => shot.scene_id === item.scene_id)?.subtitle_text
        ?? targetRun.shots.find((shot) => shot.scene_id === item.scene_id)?.narration_text
        ?? ""),
    ).length;
    if (!changed) {
      timelineSaveNotice = "字幕没有变化，无需重新渲染。";
      timelineSaveError = "";
      return;
    }
    if (subtitles.some((item) => item.subtitle_text.length > 180)) {
      timelineSaveError = "单镜头屏幕字幕最多 180 个字符。";
      return;
    }
    timelineSaveBusy = true;
    timelineSaveError = "";
    timelineSaveNotice = "";
    try {
      const response = await commanderRequest<VideoTimelineResponse>("video-timeline", {
        plan_id: targetRun.plan_id,
        subtitles,
        approved_by: operatorIdentity.trim(),
        confirmation: "RENDER-VIDEO-TIMELINE",
      });
      const result = response.timeline;
      if (!result?.ok || !result.record) {
        throw new Error(result?.execution_status || "字幕时间轴渲染失败；原片保持不变。");
      }
      await loadVideoRuns(targetRun.plan_id);
      const refreshed = videoRuns.find((run) => run.plan_id === targetRun.plan_id);
      if (refreshed) resetTimelineDrafts(refreshed);
      selectedVersion = result.record.version;
      timelineSaveNotice = "字幕时间轴已完成 v" + result.record.version + "，已生成可播放 MP4。";
    } catch (err) {
      timelineSaveError = err instanceof Error ? err.message : "字幕时间轴渲染失败";
    } finally {
      timelineSaveBusy = false;
    }
  }

    function appendShotDirection(): void {
    const directions = [
      `运镜：${({ fixed: "固定机位", slow_push_in: "缓慢推进", pull_out: "缓慢拉远", lateral: "平稳横移", orbit: "围绕主体轻微环绕" } as Record<string, string>)[shotCameraMove]}`,
      `景别：${({ close: "特写", medium_close: "中近景", medium: "中景", wide: "全景" } as Record<string, string>)[shotFraming]}`,
      `光线：${({ natural: "自然柔光", soft_backlight: "柔和逆光并保留面部细节", dramatic: "明暗反差明显的电影光", warm: "温暖侧光" } as Record<string, string>)[shotLighting]}`,
      `主体与构图：${({ preserve_subject: "保持人物/产品身份、服装与场景连续，主体位置稳定", left_space: "保持主体一致并在左侧留出字幕安全空间", right_space: "保持主体一致并在右侧留出字幕安全空间", clean_frame: "保持主体一致，减少背景干扰并突出视觉焦点" } as Record<string, string>)[shotComposition]}`,
    ].join("；");
    shotRevisionInstruction = [shotRevisionInstruction.trim(), directions].filter(Boolean).join("\n");
    shotReworkError = "";
  }

  async function generateOneButtonVideo(overrideTopic?: string): Promise<void> {
    if (busy || !connected || !baseUrl) return;
    if (overrideTopic !== undefined) topic = overrideTopic;
    busy = true;
    stepIdx = 1;
    errorMsg = "";
    noticeMsg = "";
    if (stepTimer) clearInterval(stepTimer);
    stepTimer = setInterval(() => {
      if (stepIdx < 3) stepIdx += 1;
    }, 2800);

    try {
      const chosenTopic =
        topic.trim() ||
        HOT_VIDEO_TOPICS[Math.floor(Math.random() * HOT_VIDEO_TOPICS.length)];
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: buildDirectorBrief(chosenTopic),
        mode: "video_only",
        language,
        color_grade: colorGrade,
        subtitle_style: subtitleStyle,
        transition_style: transitionStyle,
        bgm_style: bgmStyle,
        render_video: true,
      });
      stepIdx = 3;
      await onRefresh();
      const st = res.result?.stages?.studio;
      const studioPlanId = typeof st?.plan_id === "string" ? st.plan_id : "";
      await loadVideoRuns(studioPlanId);
      const rawCache = (st as Record<string, any> | undefined)?.cache_stats;
      if (rawCache && typeof rawCache === "object") {
        const rate = typeof rawCache.scene_hit_rate === "number"
          ? rawCache.scene_hit_rate
          : typeof rawCache.store?.hit_rate === "number"
            ? rawCache.store.hit_rate
            : null;
        const savedBytes = typeof rawCache.store?.bytes_saved === "number" ? rawCache.store.bytes_saved : 0;
        if (rate !== null) {
          cacheTelemetry = {
            hitRatePct: Math.round(rate * 100),
            bytesSavedKb: Math.round(savedBytes / 1024),
          };
        }
      }
      if (st?.produced && st?.initiative_id && st?.version_id && client) {
        await loadAndPlayProductVideo(
          st.initiative_id,
          st.version_id,
          chosenTopic,
          st.viral_caption || undefined,
        );
        // The finished render is now available; refresh the direct-output wall
        // so any exported MP4, poster, or voice asset appears without manual reload.
        await loadShowcaseOutputs();
        noticeMsg = "1080×1920 母带成片已就绪，可直接预览、下载 MP4 或复制配套文案。";
      } else {
        errorMsg = "视频合成未返回有效文件，请确认本机已安装 ffmpeg。";
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "视频生成失败";
    } finally {
      if (stepTimer) {
        clearInterval(stepTimer);
        stepTimer = null;
      }
      busy = false;
    }
  }

  function downloadActiveMp4(): void {
    if (!activeVideoUrl) return;
    const a = document.createElement("a");
    a.href = activeVideoUrl;
    a.download = `${(activeTitle || "xuanji_video").slice(0, 24)}.mp4`;
    a.click();
  }

  async function copyActiveCaption(): Promise<void> {
    if (!activeCaption) return;
    try {
      await navigator.clipboard?.writeText(activeCaption);
      noticeMsg = "已复制配套发布文案与标签，可直接粘贴至抖音、视频号或小红书。";
    } catch {
      noticeMsg = "当前环境未开启剪贴板权限，请手动选中复制。";
    }
  }

  $: if (
    connected &&
    baseUrl &&
    quickLaunchRequest &&
    quickLaunchRequest.mode === "video_only" &&
    quickLaunchRequest.id !== handledQuickId
  ) {
    handledQuickId = quickLaunchRequest.id;
    void generateOneButtonVideo(quickLaunchRequest.goal);
  }

  $: selectedRun = videoRuns.find((run) => run.plan_id === selectedPlanId) ?? null;
  $: if (selectedRun && !selectedRun.shots.some((shot) => shot.scene_id === selectedSceneId)) {
    selectedSceneId = selectedRun.shots[0]?.scene_id ?? "";
  }
  $: selectedShot = selectedRun?.shots.find((shot) => shot.scene_id === selectedSceneId) ?? selectedRun?.shots[0] ?? null;
  $: selectedVersionRecord = selectedRun?.rework_versions?.find((record) => record.version === selectedVersion) ?? null;
  $: activeVersionPreviewPath = selectedVersion === 0
    ? (selectedRun?.preview_url ?? "")
    : (selectedVersionRecord?.preview_url ?? "");
  $: activeVersionDownloadPath = selectedVersion === 0
    ? (selectedRun?.download_url ?? "")
    : (selectedVersionRecord?.download_url ?? "");
  $: if (connected && baseUrl) {
    if (selectedShot?.preview_url) void loadShotPreview(selectedShot.preview_url);
    else if (shotPreviewPath) void loadShotPreview("");
    if (activeVersionPreviewPath) void loadVersionPreview(activeVersionPreviewPath);
    else if (versionPreviewPath) void loadVersionPreview("");
  }
  $: if (!connected || !baseUrl) {
    if (shotPreviewPath) void loadShotPreview("");
    if (versionPreviewPath) void loadVersionPreview("");
    videoRunsLoaded = false;
  }
  $: if (connected && baseUrl && !videoRunsLoaded && !videoRunsLoading) void loadVideoRuns();

  onDestroy(() => {
    if (stepTimer) clearInterval(stepTimer);
    shotPreviewRequest += 1;
    versionPreviewRequest += 1;
    clearVideoBlob();
    if (shotPreviewUrl) URL.revokeObjectURL(shotPreviewUrl);
    if (versionPreviewUrl) URL.revokeObjectURL(versionPreviewUrl);
  });
</script>

<section class="video-line">
  <form
    class="v-composer"
    onsubmit={(e) => {
      e.preventDefault();
      void generateOneButtonVideo();
    }}
  >
    <header class="v-head">
      <div class="v-kicker-wrap">
        <span class="v-kicker">STUDIO · 02</span>
        <span class="v-dot" aria-hidden="true"></span>
        <span class="v-spec">1080×1920 · BT.709 · AAC 256k</span>
      </div>
      <button
        type="button"
        class="v-preset-toggle"
        class:open={showPresets}
        aria-expanded={showPresets}
        onclick={() => (showPresets = !showPresets)}
      >
        <span class="swatch" style="background: {activeGrade.swatch};"></span>
        <span>{activeGrade.label}</span>
        <span class="sep">·</span>
        <span>{subtitleStyle === "editorial" ? "纪实精排" : "动态卡拉OK"}</span>
        <span class="chev" aria-hidden="true">{showPresets ? "收起" : "风格"}</span>
      </button>
    </header>

    <div class="director-console" aria-label="AI 导演模式">
      <div class="director-console-head">
        <div>
          <span class="director-kicker">创作工坊</span>
          <strong>先选成片类型，导演自动安排镜头语言</strong>
        </div>
        <span class="director-live">本地制作</span>
      </div>
      <div class="director-reference">
        <img src="/inspiration/ai-video-open-source-hotlist.webp" alt="本项目采用的七个 AI 视频开源项目参考清单" loading="lazy" />
        <div><strong>开源灵感已进入项目</strong><span>参考原图 · 七条能力路线映射到导演工作流与逐镜编辑</span></div>
      </div>
      <div class="director-mode-grid">
        {#each DIRECTOR_MODES as mode (mode.id)}
          <button
            type="button"
            class="director-mode"
            class:active={directorMode === mode.id}
            disabled={busy}
            aria-pressed={directorMode === mode.id}
            onclick={() => (directorMode = mode.id)}
          >
            <span class="director-mode-title">{mode.label}</span>
            <span class="director-mode-hint">{mode.hint}</span>
          </button>
        {/each}
      </div>
      <div class="director-capabilities" aria-label="开源项目能力方向参考">
        <span>花叔 Motion：节奏配乐与逐帧修改</span>
        <span>OpenMontage：Agent 制片流程</span>
        <span>OpenChatCut：多轨可编辑</span>
        <span>HyperFrames：HTML 动效</span>
        <span>Shotcraft：镜头配方与节拍</span>
        <span>ArcReel：角色连续性</span>
        <span>Talkcraft：口播语音对齐</span>
      </div>
    </div>

    <div class="v-row">
      <input
        type="text"
        class="v-input"
        bind:value={topic}
        disabled={busy}
        placeholder="输入你想拍摄的主题；留空则自动挑选高潜选题开拍"
      />
      <select class="v-lang" bind:value={language} disabled={busy} aria-label="配音语言">
        <option value="zh-CN">普通话</option>
        <option value="zh-HK">粤语</option>
      </select>
      <button type="submit" class="v-cta" disabled={busy || !connected}>
        {#if busy}
          <span class="spinner" aria-hidden="true"></span>
          <span>合成成片中</span>
        {:else if !topic.trim()}
          <span>随机成片</span>
        {:else}
          <span>生成成片</span>
        {/if}
      </button>
    </div>

    {#if showPresets}
      <div class="v-presets" role="group" aria-label="成片质感预设">
        <div class="vp-group">
          <span class="vp-label">调色方案</span>
          <div class="vp-pills">
            {#each COLOR_GRADES as g (g.id)}
              <button
                type="button"
                class="vp-pill"
                class:active={colorGrade === g.id}
                disabled={busy}
                onclick={() => selectColorGrade(g.id)}
              >
                <span class="swatch sm" style="background: {g.swatch};"></span>
                <span>{g.label}</span>
              </button>
            {/each}
          </div>
        </div>

        <div class="vp-split">
          <div class="vp-group">
            <span class="vp-label">字幕排版</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={subtitleStyle === "editorial"}
                disabled={busy}
                onclick={() => (subtitleStyle = "editorial")}
              >
                纪实精排
              </button>
              <button
                type="button"
                class:active={subtitleStyle === "karaoke"}
                disabled={busy}
                onclick={() => (subtitleStyle = "karaoke")}
              >
                动态卡拉OK
              </button>
            </div>
          </div>

          <div class="vp-group">
            <span class="vp-label">镜头转场</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={transitionStyle === "cinema"}
                disabled={busy}
                onclick={() => (transitionStyle = "cinema")}
              >
                电影叠化
              </button>
              <button
                type="button"
                class:active={transitionStyle === "auto"}
                disabled={busy}
                onclick={() => (transitionStyle = "auto")}
              >
                自动节奏
              </button>
            </div>
          </div>

          <div class="vp-group">
            <span class="vp-label">氛围配乐</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={bgmStyle === "cinema_warm"}
                disabled={busy}
                onclick={() => (bgmStyle = "cinema_warm")}
              >
                暖调氛围
              </button>
              <button
                type="button"
                class:active={bgmStyle === "classic"}
                disabled={busy}
                onclick={() => (bgmStyle = "classic")}
              >
                经典铺底
              </button>
            </div>
          </div>
        </div>

        <div class="vp-preview-row" aria-label="即时风格预览">
          <div
            class="vp-preview-stage"
            class:is-portrait={previewAspect === "9:16"}
            style="background: {previewTone.bg}; filter: {previewTone.filter};"
          >
            <div class="vp-preview-grain"></div>
            {#if showSafeZone}
              <div class="vp-safe-top" aria-hidden="true"><span>顶栏安全区</span></div>
              <div class="vp-safe-bottom" aria-hidden="true"><span>交互安全区</span></div>
            {/if}
            <div class="vp-preview-kicker" style="color: {previewTone.accent};">
              {transitionStyle === "cinema" ? "电影叠化" : "自动节奏"} · {bgmStyle === "cinema_warm" ? "暖调氛围" : "经典铺底"}
            </div>
            <div
              class="vp-preview-sub"
              class:is-karaoke={subtitleStyle === "karaoke"}
              style="--accent: {previewTone.accent}; --sub-glow: {previewTone.subGlow};"
            >
              {#if subtitleStyle === "karaoke"}
                <span>{previewHeadline.slice(0, 4)}</span><mark>{previewHeadline.slice(4, 9) || "核心节奏"}</mark><span>{previewHeadline.slice(9)}</span>
              {:else}
                {previewHeadline}
              {/if}
            </div>
          </div>

          <div class="vp-preview-meta">
            <div class="vp-preview-title">即时风格预览</div>
            <p class="vp-preview-desc">
              无需等待 FFmpeg 渲染，切换调色、字幕排版与安全区即刻核对构图比例。
            </p>
            <div class="vp-preview-actions">
              <button
                type="button"
                class="vp-pill"
                class:active={previewAspect === "9:16"}
                onclick={() => (previewAspect = "9:16")}
              >
                <span>9:16</span>
              </button>
              <button
                type="button"
                class="vp-pill"
                class:active={previewAspect === "16:9"}
                onclick={() => (previewAspect = "16:9")}
              >
                <span>16:9</span>
              </button>
              <button
                type="button"
                class="vp-pill"
                class:active={showSafeZone}
                onclick={() => (showSafeZone = !showSafeZone)}
              >
                <span>{showSafeZone ? "隐藏安全区" : "显示安全区"}</span>
              </button>
              {#if cacheTelemetry}
                <span class="vp-cache-pill">
                  缓存命中 {cacheTelemetry.hitRatePct}%{#if cacheTelemetry.bytesSavedKb > 0} · 省 {cacheTelemetry.bytesSavedKb} KB{/if}
                </span>
              {/if}
            </div>
          </div>
        </div>
      </div>
    {/if}

    <div class="v-chips">
      <span class="v-chips-label">灵感选题</span>
      {#each HOT_VIDEO_TOPICS as item (item)}
        <button type="button" class="v-chip" disabled={busy} onclick={() => generateOneButtonVideo(item)}>
          {item}
        </button>
      {/each}
    </div>
  </form>

  {#if busy}
    <div class="v-steps" role="status" aria-live="polite">
      <div class="vs" class:on={stepIdx >= 1} class:cur={stepIdx === 1}>
        <span class="vs-num">01</span>
        <span class="vs-text">黄金开场与结构化口播脚本</span>
      </div>
      <div class="vs" class:on={stepIdx >= 2} class:cur={stepIdx === 2}>
        <span class="vs-num">02</span>
        <span class="vs-text">语音合成与五原型分镜渲染</span>
      </div>
      <div class="vs" class:on={stepIdx >= 3} class:cur={stepIdx === 3}>
        <span class="vs-num">03</span>
        <span class="vs-text">精排字幕压制与 BT.709 母带封装</span>
      </div>
    </div>
  {/if}

  {#if errorMsg}
    <div class="v-err" role="alert">{errorMsg}</div>
  {/if}
  {#if noticeMsg}
    <div class="v-ok" role="status">{noticeMsg}</div>
  {/if}

  {#if activeVideoUrl}
    <div class="player-showcase">
      <div class="player-box">
        <!-- svelte-ignore a11y_media_has_caption -->
        <video controls autoplay playsinline src={activeVideoUrl}></video>
      </div>
      <div class="player-meta">
        <div class="meta-top">
          <span class="done-badge">成片已生成</span>
          <span class="meta-tag">{activeGrade.label}</span>
        </div>
        <h2>{activeTitle}</h2>
        <p class="cap-label">配套发行文案（抖音 / 视频号 / 小红书）</p>
        <pre class="cap-box">{activeCaption}</pre>
        <div class="p-btns">
          <button type="button" class="v-cta" onclick={downloadActiveMp4}>
            下载 MP4
          </button>
          <button type="button" class="p-sec-btn" onclick={copyActiveCaption}>
            复制文案
          </button>
          <button
            type="button"
            class="p-sec-btn accent"
            onclick={() => onLaunchOneClick(activeTitle, "full_loop")}
          >
            产品交付
          </button>
        </div>
      </div>
    </div>
  {/if}

  <section class="shot-workbench" aria-label="逐镜头导演工作台">
    <header class="shot-workbench-head">
      <div>
        <span class="director-kicker">SCENE DIRECTOR · COMMANDER REWORK</span>
        <h3>逐镜头导演台</h3>
        <p>预览本地视频工程中的真实镜头。修改只作用于选中的镜头，生成独立新版本，不覆盖原片和其他镜头。</p>
      </div>
      <div class="shot-workbench-tools">
        <select aria-label="选择视频工程" value={selectedPlanId} onchange={(event) => selectVideoPlan(event.currentTarget.value)} disabled={videoRunsLoading || shotReworkBusy || timelineSaveBusy || videoRuns.length === 0}>
          {#if videoRuns.length === 0}
            <option value="">暂无可返工的视频工程</option>
          {:else}
            {#each videoRuns as run (run.plan_id)}
              <option value={run.plan_id}>{run.topic || run.plan_id} · {run.plan_id.slice(0, 12)}</option>
            {/each}
          {/if}
        </select>
        <select class="shot-version-select" aria-label="选择成片版本" bind:value={selectedVersion} disabled={!selectedRun || shotReworkBusy || timelineSaveBusy}>
          <option value={0}>v0 · 原片</option>
          {#each selectedRun?.rework_versions ?? [] as version (version.version)}
            <option value={version.version}>v{version.version} · {version.revision_type === "subtitle_timeline" ? "字幕时间轴" : version.scene_id}</option>
          {/each}
        </select>
        <button type="button" class="shot-refresh" onclick={() => loadVideoRuns(selectedPlanId)} disabled={!connected || videoRunsLoading || shotReworkBusy || timelineSaveBusy}>
          {videoRunsLoading ? "读取中…" : "刷新镜头"}
        </button>
      </div>
    </header>

    {#if videoRunsError}
      <p class="shot-inline-error" role="alert">{videoRunsError}</p>
    {:else if !videoRunsLoading && videoRuns.length === 0}
      <div class="shot-empty-state">
        <strong>还没有可编辑的 Commander 视频工程</strong>
        <span>视频完成后，这里会出现真实镜头预览与局部返工入口。不会拿展示图冒充生成素材。</span>
      </div>
    {:else if selectedRun}
      <div class="shot-run-meta">
        <span>{selectedRun.scene_count ?? selectedRun.shots.length} 个镜头</span>
        <span>{selectedRun.width && selectedRun.height ? selectedRun.width + "×" + selectedRun.height : "分辨率待记录"}</span>
        <span>{selectedRun.fps ? selectedRun.fps + " FPS" : "帧率待记录"}</span>
        <span>{selectedRun.version_count ?? 1} 个版本</span>
        <span>原配音与音乐保持同步</span>
      </div>

      <section class="shot-timeline-panel" aria-label="屏幕字幕时间轴">
        <div class="shot-timeline-head">
          <div>
            <strong>真实剪辑时间轴</strong>
            <span>宽度按原片镜头时长比例 · 点击片段定位字幕</span>
          </div>
          <b>{formatVideoTime(selectedRun.duration_seconds)}</b>
        </div>
        <div class="shot-timeline-track">
          {#each selectedRun.shots as shot, index (shot.scene_id)}
            <button
              type="button"
              class="shot-timeline-clip"
              class:active={selectedShot?.scene_id === shot.scene_id}
              style={"flex-grow:" + Math.max(1, Number(shot.duration_seconds) || 4)}
              onclick={() => (selectedSceneId = shot.scene_id)}
              disabled={shotReworkBusy || timelineSaveBusy}
              aria-label={"定位镜头 " + (index + 1) + " " + shot.scene_name}
            >
              <b>{String(index + 1).padStart(2, "0")} · {shot.scene_name}</b>
              <small>{formatVideoTime(shot.start_seconds)} — {formatVideoTime(shot.end_seconds)}</small>
              <span>{(timelineDrafts[shot.scene_id] ?? shot.subtitle_text ?? shot.narration_text ?? "").slice(0, 26) || "无屏幕字幕"}</span>
            </button>
          {/each}
        </div>
        {#if selectedShot}
          <div class="shot-timeline-caption">
            <div class="shot-timeline-caption-title">
              <label for="timeline-caption-edit">镜头 {selectedShot.scene_id} · 屏幕字幕</label>
              <small>{(timelineDrafts[selectedShot.scene_id] ?? "").length}/180</small>
            </div>
            <textarea
              id="timeline-caption-edit"
              maxlength="180"
              rows="2"
              value={timelineDrafts[selectedShot.scene_id] ?? selectedShot.subtitle_text ?? selectedShot.narration_text ?? ""}
              oninput={(event) => (timelineDrafts = { ...timelineDrafts, [selectedShot.scene_id]: event.currentTarget.value })}
              disabled={timelineSaveBusy || shotReworkBusy}
              placeholder="输入这段画面要显示的字幕；留空则不显示字幕。"
            ></textarea>
            <p>此处编辑的是画面字幕，不会伪装成重新配音。原旁白、BGM、镜头顺序与时码全部保持不变。</p>
          </div>
        {/if}
        <div class="shot-timeline-actions">
          <span>只重渲染字幕与转场母带；原始镜头、配音和音乐均保留。</span>
          <button type="button" class="shot-timeline-render" onclick={renderEditedTimeline} disabled={!connected || !selectedRun || timelineSaveBusy || shotReworkBusy || !/^(user|human):[\w.@-]{1,64}$/.test(operatorIdentity.trim())}>
            {#if timelineSaveBusy}<span class="spinner" aria-hidden="true"></span> Commander 正在输出 MP4…{:else}生成新版MP4{/if}
          </button>
        </div>
        {#if timelineSaveError}<p class="shot-inline-error" role="alert">{timelineSaveError}</p>{/if}
        {#if timelineSaveNotice}<p class="shot-inline-success" role="status">{timelineSaveNotice}</p>{/if}
      </section>

      <div class="shot-strip" aria-label="选择要编辑的镜头">
        {#each selectedRun.shots as shot, index (shot.scene_id)}
          <button
            type="button"
            class="shot-thumb"
            class:active={selectedShot?.scene_id === shot.scene_id}
            aria-pressed={selectedShot?.scene_id === shot.scene_id}
            disabled={shotReworkBusy || timelineSaveBusy}
            onclick={() => (selectedSceneId = shot.scene_id)}
          >
            <div class="shot-thumb-empty" aria-hidden="true">
              <strong>{String(index + 1).padStart(2, "0")}</strong>
              <span>{shot.preview_url ? "有真实片段" : "暂无片段"}</span>
            </div>
            <span>{String(index + 1).padStart(2, "0")} · {shot.scene_name}</span>
            <small>{shot.shot_source || "本地素材"} · {shot.qa_passed === true ? "质检通过" : shot.qa_passed === false ? "需检查" : "待检查"}</small>
          </button>
        {/each}
      </div>

      {#if selectedShot}
        <div class="shot-editor-grid">
          <div class="shot-preview-card">
            <div class="shot-preview-title">
              <strong>{selectedShot.scene_name}</strong>
              <span>{selectedShot.scene_id}</span>
            </div>
            {#if shotPreviewLoading}
              <div class="shot-main-empty">正在安全读取真实镜头…</div>
            {:else if shotPreviewError}
              <div class="shot-main-empty shot-media-error">{shotPreviewError}</div>
            {:else if shotPreviewUrl}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="shot-main-preview" controls playsinline preload="metadata" src={shotPreviewUrl}></video>
            {:else}
              <div class="shot-main-empty">此镜头暂无独立预览文件</div>
            {/if}
            <div class="shot-facts">
              <span>来源：{selectedShot.shot_source || "未知"}</span>
              <span>帧数：{selectedShot.actual_frames ?? "—"}</span>
              <span>显存峰值：{typeof selectedShot.vram_peak_gib === "number" ? selectedShot.vram_peak_gib.toFixed(2) + " GiB" : "未记录"}</span>
            </div>
          </div>

          <div class="shot-edit-card">
            <div class="shot-edit-title">
              <strong>给这个镜头下新指令</strong>
              <span>只重做当前镜头</span>
            </div>
            <label class="shot-field-label" for="shot-revision-instruction">修改要求</label>
            <textarea id="shot-revision-instruction" bind:value={shotRevisionInstruction} maxlength="500" rows="4" placeholder="例如：保留人物和场景，把镜头改为低机位缓慢推进，增加逆光轮廓，主体放在画面右侧。"></textarea>
            <div class="shot-direction-builder" aria-label="镜头导演快捷设置">
              <label><span>运镜</span><select bind:value={shotCameraMove}><option value="fixed">固定机位</option><option value="slow_push_in">缓慢推进</option><option value="pull_out">缓慢拉远</option><option value="lateral">平稳横移</option><option value="orbit">轻微环绕</option></select></label>
              <label><span>景别</span><select bind:value={shotFraming}><option value="close">特写</option><option value="medium_close">中近景</option><option value="medium">中景</option><option value="wide">全景</option></select></label>
              <label><span>光线</span><select bind:value={shotLighting}><option value="natural">自然柔光</option><option value="soft_backlight">柔和逆光</option><option value="dramatic">电影明暗光</option><option value="warm">温暖侧光</option></select></label>
              <label><span>构图与连续性</span><select bind:value={shotComposition}><option value="preserve_subject">保持主体与场景连续</option><option value="left_space">左侧留字幕空间</option><option value="right_space">右侧留字幕空间</option><option value="clean_frame">简化背景突出主体</option></select></label>
              <button type="button" class="shot-direction-apply" onclick={appendShotDirection} disabled={shotReworkBusy}>把导演设置加入返工指令</button>
            </div>
            <div class="shot-edit-options">
              <label>
                <span>渲染来源</span>
                <select bind:value={shotSource}>
                  <option value="auto">自动选择（优先可用引擎）</option>
                  <option value="comfyui">ComfyUI 扩散镜头</option>
                  <option value="pil">本地确定性镜头</option>
                </select>
              </label>
              {#if shotSource === "comfyui" || shotSource === "auto"}
                <label>
                  <span>扩散视频帧数</span>
                  <select bind:value={wan21Frames}>
                    <option value={1}>1 帧 · 静态</option>
                    <option value={5}>5 帧 · 轻动态</option>
                    <option value={9}>9 帧 · 动态</option>
                    <option value={17}>17 帧 · 高动态</option>
                  </select>
                </label>
              {/if}
            </div>
            <label class="shot-field-label" for="shot-operator">人工操作身份</label>
            <input id="shot-operator" class="shot-operator-input" bind:value={operatorIdentity} maxlength="72" placeholder="user:你的操作标识" />
            <p class="shot-approval-note">点击返工会向 Commander 提交一次明确的人工确认。系统保留原始 v0，并只重做这个镜头。</p>
            <button type="button" class="shot-rework-cta" onclick={reworkSelectedShot} disabled={!connected || videoRunsLoading || !selectedRun || !selectedShot || !shotRevisionInstruction.trim() || !/^(user|human):[\w.@-]{1,64}$/.test(operatorIdentity.trim()) || shotReworkBusy || timelineSaveBusy}>
              {#if shotReworkBusy}<span class="spinner" aria-hidden="true"></span> Commander 正在重做镜头…{:else}只重做这个镜头 · 保留原片{/if}
            </button>
            {#if shotReworkError}<p class="shot-inline-error" role="alert">{shotReworkError}</p>{/if}
            {#if shotReworkNotice}<p class="shot-inline-success" role="status">{shotReworkNotice}</p>{/if}
          </div>
        </div>

        {#if activeVersionPreviewPath}
          <div class="shot-version-compare">
            <div class="shot-version-head">
              <strong>直接预览成片</strong>
              <span>{selectedVersion === 0 ? "原始版本 v0" : "返工版本 v" + selectedVersion}</span>
            </div>
            {#if versionPreviewLoading}
              <div class="shot-main-empty">正在读取成片并校验本地会话权限…</div>
            {:else if versionPreviewError}
              <div class="shot-main-empty shot-media-error">{versionPreviewError}</div>
            {:else if versionPreviewUrl}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="shot-master-preview" controls playsinline preload="metadata" src={versionPreviewUrl}></video>
            {:else}
              <div class="shot-main-empty">当前版本暂无可播放的 MP4</div>
            {/if}
            {#if selectedVersionRecord}
              <div class="shot-version-facts">
                <span>修改镜头：{selectedVersionRecord.scene_id}</span>
                <span>{selectedVersionRecord.revision_type === "subtitle_timeline" ? "时间轴：字幕更新，原配音/音乐与镜头保留" : "未改镜头：" + (selectedVersionRecord.untouched_scenes_preserved ? "SHA-256 保持一致（" + (selectedVersionRecord.untouched_scene_count ?? "其余") + " 个）" : "需要检查")}</span>
                <span>完整解码：{selectedVersionRecord.full_decode_rc === 0 ? "通过" : "待验证"}</span>
              </div>
            {:else}
              <p class="shot-approval-note">这是最初成片，所有后续返工版本都单独保留，可在上方版本选择器切换。</p>
            {/if}
            <button type="button" class="shot-download-cta" onclick={downloadSelectedVersion} disabled={!activeVersionDownloadPath || versionDownloadBusy}>
              {versionDownloadBusy ? "准备下载…" : "下载当前版本 MP4"}
            </button>
            {#if versionDownloadError}<p class="shot-inline-error" role="alert">{versionDownloadError}</p>{/if}
          </div>
        {/if}
      {/if}
    {/if}
  </section>

  {#if videoProducts.length > 0}
    <div class="history-box">
      <header class="history-head">
        <h3>成片档案馆</h3>
        <span class="history-count">{videoProducts.length} 部作品</span>
      </header>
      <div class="history-grid">
        {#each videoProducts.slice(0, 9) as prod (prod.id)}
          <article class="h-card">
            <b title={prod.name}>{prod.name}</b>
            <small>{prod.modified_at?.slice(0, 16).replace("T", " ") ?? ""}</small>
            <div class="h-btns">
              <button
                type="button"
                class="h-btn gold"
                onclick={() => loadAndPlayProductVideo(prod.initiative_id, prod.version_id, prod.name)}
              >
                预览
              </button>
              <button
                type="button"
                class="h-btn"
                onclick={async () => {
                  if (!client) return;
                  const b = await client.downloadVideo(prod.initiative_id, prod.version_id);
                  const u = URL.createObjectURL(b);
                  const a = document.createElement("a");
                  a.href = u;
                  a.download = `${prod.name.slice(0, 20)}.mp4`;
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(u), 3000);
                }}
              >
                下载
              </button>
            </div>
          </article>
        {/each}
      </div>
    </div>
  {/if}
  <div class="tts-studio" aria-label="粤语与超融合配音台">
    <div class="tts-head">
      <div class="tts-title-wrap">
        <span class="tts-title">本地配音</span>
        <span class="tts-chip">{language === "zh-HK" ? "粤语 · 48kHz" : "普通话 · 48kHz"}</span>
      </div>
      <div class="tts-modes" role="group" aria-label="配音引擎模式">
        <button
          type="button"
          class:active={ttsEngine === "fusion"}
          disabled={ttsBusy}
          onclick={() => (ttsEngine = "fusion")}
        >
          双引擎
        </button>
        <button
          type="button"
          class:active={ttsEngine === "voxcpm2"}
          disabled={ttsBusy}
          onclick={() => (ttsEngine = "voxcpm2")}
        >
          粤语音色
        </button>
        <button
          type="button"
          class:active={ttsEngine === "moss_vd"}
          disabled={ttsBusy}
          onclick={() => (ttsEngine = "moss_vd")}
        >
          定制音色
        </button>
      </div>
    </div>

    <div class="tts-grid">
      <input
        type="text"
        class="v-input"
        bind:value={ttsVoiceDesc}
        disabled={ttsBusy}
        placeholder="音色描述（可选，如：温柔知性港风女声、沉稳纪录片男声）"
      />
      <div class="tts-action-row">
        <input
          type="text"
          class="v-input tts-text-input"
          bind:value={ttsText}
          disabled={ttsBusy}
          placeholder="写下一句，生成本地配音"
        />
        <button
          type="button"
          class="v-cta tts-btn"
          disabled={ttsBusy || !connected || !ttsText.trim()}
          onclick={runTtsPreview}
        >
          {#if ttsBusy}
            <span class="spinner" aria-hidden="true"></span>
            <span>合成中</span>
          {:else}
            <span>试听配音</span>
          {/if}
        </button>
      </div>
    </div>

    {#if ttsError}
      <div class="v-err" role="alert">{ttsError}</div>
    {/if}

    {#if ttsResult && ttsAudioUrl}
      <div class="tts-output">
        <div class="tts-player-row">
          <audio controls preload="metadata" src={ttsAudioUrl}></audio>
          <a
            class="p-sec-btn tts-dl"
            href={ttsDownloadUrl}
            download={ttsResult.filename}
          >
            保存音频
          </a>
        </div>
        <details class="tts-details">
          <summary>声音信息</summary>
          <div class="tts-stats">
            <span>引擎：{formatTtsEngineLabel(ttsResult.engine)}</span>
            <span>耗时：{ttsResult.cache_hits > 0 && ttsResult.cache_misses === 0 ? `缓存秒出 ${Math.round(ttsResult.elapsed_ms)} ms` : `${Math.round(ttsResult.elapsed_ms)} ms`}</span>
            <span>RTF：{Number(ttsResult.rtf || 0).toFixed(2)}</span>
            <span>时长：{Number(ttsResult.duration_seconds || 0).toFixed(2)}s</span>
            <span>缓存：{ttsResult.cache_hits} 命中 / {ttsResult.cache_misses} 未中</span>
          </div>
        </details>
      </div>
    {/if}
  </div>

  <div class="direct-wall" aria-label="直出成果预览墙">
      <div class="dw-head">
        <div class="tts-title-wrap">
          <span class="tts-title">直出成果预览墙</span>
          <span class="tts-chip">图片 · 视频 · 音频</span>
        </div>
        <button
          type="button"
          class="p-sec-btn dw-refresh"
          disabled={showcaseLoading || !connected}
          onclick={loadShowcaseOutputs}
        >
          {showcaseLoading ? "刷新中…" : "刷新"}
        </button>
      </div>
      {#if showcaseError}
        <p class="dw-state dw-error" role="status">{showcaseOutputs.length ? "暂时无法更新，仍显示上次作品。" : showcaseError}</p>
      {/if}
      {#if showcaseLoading && showcaseOutputs.length === 0}
        <p class="dw-state">正在整理最近的作品…</p>
      {:else if showcaseOutputs.length === 0}
        <div class="dw-empty">
          <span class="dw-empty-mark" aria-hidden="true">✦</span>
          <strong>{connected ? "你的作品会出现在这里" : "连接本地创作台"}</strong>
          <p>{connected ? "图片直接看，视频直接播，声音直接听。生成后自动收录，不必先下载 ZIP。" : "连接后自动展示图片、视频和声音作品。"}</p>
        </div>
      {:else}
      <div class="dw-grid">
        {#each showcaseOutputs as item (item.name)}
          <article class="dw-card">
            <div class="dw-card-top">
              <span class="dw-name" title={item.label || item.name}>{item.label || item.name}</span>
              <span class="dw-size">{formatBytesCompact(item.size_bytes)}</span>
            </div>
            {#if item.kind === "video"}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="dw-video" controls preload="metadata" poster={item.poster_url ? commanderMediaUrl(item.poster_url) : undefined} src={commanderMediaUrl(item.url)}></video>
            {:else if item.kind === "audio"}
              <audio class="dw-audio" controls preload="metadata" src={commanderMediaUrl(item.url)}></audio>
            {:else}
              <img class="dw-img" src={commanderMediaUrl(item.url)} alt={item.name} loading="lazy" />
            {/if}
            <div class="dw-foot">
              <span>{item.mtime_iso.slice(0, 10)}</span>
              <a class="p-sec-btn dw-save" href={commanderMediaUrl(item.download_url)} download={item.name}>
                {item.kind === "video" ? "保存视频" : item.kind === "audio" ? "保存音频" : "保存图片"}
              </a>
            </div>
          </article>
        {/each}
      </div>
      {/if}
    </div>

  <div class="poster-studio" aria-label="爆款封面直出工坊">
    <div class="dw-head">
      <div class="tts-title-wrap">
        <span class="tts-title">爆款封面直出工坊</span>
        <span class="tts-chip">纯前端 Canvas · 零等待直出 PNG</span>
      </div>
      <button type="button" class="p-sec-btn dw-refresh" onclick={syncPosterFromActiveCopy}>
        带入台词
      </button>
    </div>

    <div class="poster-layout">
      <div class="poster-controls">
        <div class="poster-row-group">
          <span class="poster-label">尺寸比例</span>
          <div class="tts-modes" role="group" aria-label="封面尺寸比例">
            {#each POSTER_RATIOS as r (r.id)}
              <button
                type="button"
                class:active={posterRatio === r.id}
                onclick={() => (posterRatio = r.id)}
              >
                {r.label}
              </button>
            {/each}
          </div>
        </div>

        <div class="poster-row-group">
          <span class="poster-label">黑金底图</span>
          <div class="tts-modes" role="group" aria-label="封面黑金底图">
            {#each POSTER_BACKGROUNDS as bg (bg.id)}
              <button
                type="button"
                class:active={posterBgId === bg.id}
                onclick={() => (posterBgId = bg.id)}
              >
                {bg.label}
              </button>
            {/each}
          </div>
        </div>

        <div class="poster-theme-row" role="tablist" aria-label="海报氛围预设">
          {#each POSTER_THEMES as th (th.id)}
            <button
              type="button"
              role="tab"
              aria-selected={posterThemeId === th.id}
              class="theme-pill"
              class:active={posterThemeId === th.id}
              onclick={() => {
                posterThemeId = th.id;
              }}
            >
              <span class="theme-dot" style={`background:${th.accent}`}></span>
              <span>{th.label}</span>
            </button>
          {/each}
          <label class="theme-pill upload-pill">
            <input type="file" accept="image/*" hidden onchange={handleCustomBgUpload} />
            <span>{posterCustomBgName ? `已选: ${posterCustomBgName}` : "上传底图"}</span>
          </label>
        </div>

        <input
          type="text"
          class="v-input"
          bind:value={posterBadge}
          placeholder="角标标签（如：粤语直出 / 限时 ¥39）"
        />
        <input
          type="text"
          class="v-input"
          bind:value={posterTitle}
          placeholder="主标题（自动像素换行防溢框）"
        />
        <input
          type="text"
          class="v-input"
          bind:value={posterSubtitle}
          placeholder="副标题 / 核心卖点"
        />
        <input
          type="text"
          class="v-input"
          bind:value={posterContact}
          placeholder="底部联系/引流口令（可选，如：加V: xuanji888 · 到店立减 ¥10）"
        />

        {#if posterDataUrl}
          <a
            class="v-cta poster-dl"
            href={posterDataUrl}
            download={`xuanji_cover_${posterRatio.replace(":", "x")}.png`}
          >
            另存封面
          </a>
        {/if}
      </div>

      <div class="poster-preview-wrap">
        <canvas
          bind:this={posterCanvas}
          class="poster-canvas"
          aria-label="封面实时预览画布（可右键另存图片）"
        ></canvas>
      </div>
    </div>
  </div>

  <div class="grid-studio" aria-label="朋友圈九宫格切图">
    <div class="dw-head">
      <div class="tts-title-wrap">
        <span class="tts-title">九宫格切图</span>
        <span class="tts-chip">当前封面直切 9 张正方形 PNG · 零 ZIP</span>
      </div>
      <div class="grid-actions">
        <label class="grid-toggle">
          <input
            type="checkbox"
            bind:checked={gridShowIndex}
            onchange={() => {
              if (gridTiles.length) generateNineGrid();
            }}
          />
          <span>金边序号角标</span>
        </label>
        <button type="button" class="v-cta copy-action-btn" onclick={generateNineGrid}>
          {gridTiles.length ? "重新切图" : "切九宫格"}
        </button>
      </div>
    </div>

    {#if gridTiles.length}
      <div class="nine-grid-wrap">
        {#each gridTiles as tile (tile.index)}
          <div class="nine-grid-cell">
            <img src={tile.url} alt={`九宫格第 ${tile.index} 张`} class="nine-grid-img" />
            <a
              class="nine-grid-dl"
              href={tile.url}
              download={`xuanji_grid_${tile.index}.png`}
            >
              另存第 {tile.index} 张
            </a>
          </div>
        {/each}
      </div>
    {/if}
  </div>

  <div class="copy-studio" aria-label="三平台文案直出">
    <div class="dw-head">
      <div class="tts-title-wrap">
        <span class="tts-title">三平台文案直出</span>
        <span class="tts-chip">实时联动封面与台词 · 0 ms 切换</span>
      </div>
      <button type="button" class="v-cta copy-action-btn" onclick={copyCurrentPlatformText}>
        {platformCopyCopied ? "已复制" : "复制文案"}
      </button>
    </div>

    <div class="tts-modes" role="tablist" aria-label="文案发布平台">
      {#each COPY_PLATFORMS as p (p.id)}
        <button
          type="button"
          role="tab"
          aria-selected={copyPlatform === p.id}
          class:active={copyPlatform === p.id}
          onclick={() => {
            copyPlatform = p.id;
            platformCopyCopied = false;
          }}
        >
          {p.label}
        </button>
      {/each}
    </div>

    <pre class="copy-preview">{generatedPlatformCopy}</pre>
  </div>

</section>

<style>
  .video-line {
    display: grid;
    gap: 18px;
    margin-bottom: 22px;
    color: var(--ivory, #efebe0);
  }

  .v-composer {
    padding: 22px 24px 20px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid rgba(200, 162, 74, 0.34);
    background:
      radial-gradient(120% 90% at 100% 0%, rgba(200, 162, 74, 0.08), transparent 55%),
      linear-gradient(180deg, rgba(20, 24, 36, 0.92), rgba(10, 13, 20, 0.96));
    box-shadow:
      var(--shadow-1, 0 10px 30px rgba(0, 0, 0, 0.45)),
      inset 0 1px 0 rgba(240, 215, 155, 0.14);
    backdrop-filter: blur(18px);
    display: grid;
    gap: 14px;
  }

  .v-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .v-kicker-wrap {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.14em;
    color: var(--muted, #8d95a3);
  }

  .v-kicker {
    color: var(--gold, #c8a24a);
    font-weight: 600;
  }

  .v-dot {
    width: 3px;
    height: 3px;
    border-radius: 999px;
    background: rgba(200, 162, 74, 0.55);
  }

  .v-preset-toggle {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 12px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.85);
    color: var(--ivory-2, #cfc9bc);
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
  }

  .v-preset-toggle:hover,
  .v-preset-toggle.open {
    border-color: rgba(200, 162, 74, 0.48);
    color: var(--ivory, #efebe0);
    background: rgba(24, 29, 42, 0.95);
  }

  .v-preset-toggle .sep {
    color: var(--hair, #212734);
  }

  .v-preset-toggle .chev {
    color: var(--gold, #c8a24a);
    font-weight: 600;
    margin-left: 2px;
  }

  .swatch {
    width: 8px;
    height: 8px;
    border-radius: 999px;
    box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.24);
  }

  .swatch.sm {
    width: 7px;
    height: 7px;
  }

  .director-console {
    display: grid;
    gap: 10px;
    padding: 14px 16px;
    border: 1px solid rgba(143, 215, 176, 0.22);
    border-radius: 11px;
    background: linear-gradient(115deg, rgba(39, 72, 57, 0.24), rgba(9, 14, 25, 0.58));
  }
  .director-console-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  .director-console-head > div { display: grid; gap: 4px; }
  .director-kicker { color: #a8d4b7; font: 10px/1 var(--font-data, ui-monospace, monospace); letter-spacing: .08em; }
  .director-console-head strong { color: var(--ivory, #efebe0); font-size: 12px; }
  .director-live { color: #91c9b1; font: 10px/1.3 var(--font-data, ui-monospace, monospace); }
  .director-reference { display:flex; align-items:center; gap:10px; padding:8px 10px; border:1px solid rgba(255,255,255,.08); border-radius:9px; background:rgba(5,8,15,.42); }
  .director-reference img { width:48px; height:62px; object-fit:cover; object-position:top; border-radius:5px; border:1px solid rgba(255,255,255,.14); }
  .director-reference div { display:grid; gap:4px; }
  .director-reference strong { color:#dce9e0; font-size:11px; }
  .director-reference span { color:var(--muted,#8d95a3); font-size:10px; line-height:1.5; }

  .director-mode-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
  .director-mode { display: grid; gap: 5px; min-width: 0; padding: 10px 11px; text-align: left; border: 1px solid var(--hair, #212734); border-radius: 8px; background: rgba(7, 10, 18, .76); color: var(--ivory-2, #cfc9bc); cursor: pointer; transition: .16s ease; }
  .director-mode:hover:not(:disabled), .director-mode.active { border-color: rgba(143, 215, 176, .58); background: rgba(75, 111, 91, .2); color: #e0f0e5; }
  .director-mode-title { font-size: 12px; font-weight: 700; }
  .director-mode-hint { color: var(--muted, #8d95a3); font-size: 10px; line-height: 1.4; }
  .director-capabilities { display: flex; flex-wrap: wrap; gap: 5px; }
  .director-capabilities span { padding: 3px 7px; border: 1px solid rgba(255,255,255,.08); border-radius: 999px; color: #aab5cb; font-size: 9px; }

  .v-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 108px auto;
    gap: 10px;
  }

  .v-input {
    min-height: 48px;
    padding: 0 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.92);
    color: var(--ivory, #efebe0);
    font-size: 14px;
    box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.42);
    transition: border-color 0.18s ease, box-shadow 0.18s ease;
  }

  .v-input::placeholder {
    color: rgba(141, 149, 163, 0.72);
  }

  .v-input:focus-visible,
  .v-lang:focus-visible {
    outline: none;
    border-color: rgba(143, 215, 176, 0.62);
    box-shadow: 0 0 0 3px rgba(143, 215, 176, 0.12), inset 0 1px 3px rgba(0, 0, 0, 0.42);
  }

  .v-lang {
    min-height: 48px;
    padding: 0 12px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    color: var(--ivory-2, #cfc9bc);
    font-size: 13px;
    cursor: pointer;
  }

  .v-cta {
    min-height: 48px;
    padding: 0 22px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(169, 211, 184, 0.72);
    background: linear-gradient(135deg, #c8dfcf 0%, #91bba0 58%, #6f9e81 100%);
    color: #14231a;
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: 0.03em;
    cursor: pointer;
    white-space: nowrap;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    box-shadow: 0 6px 18px rgba(73, 116, 89, 0.18), inset 0 1px 0 rgba(255, 255, 255, 0.48);
    transition: transform 0.14s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.18s ease, filter 0.18s ease;
  }

  .v-cta:hover:not(:disabled) {
    filter: brightness(1.06);
    transform: translateY(-1px);
    box-shadow: 0 10px 24px rgba(73, 116, 89, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.56);
  }

  .v-cta:active:not(:disabled) {
    transform: translateY(0) scale(0.985);
  }

  .v-cta:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }

  .spinner {
    width: 13px;
    height: 13px;
    border-radius: 999px;
    border: 2px solid rgba(18, 13, 5, 0.26);
    border-top-color: #120d05;
    animation: muse-spin 0.8s linear infinite;
  }

  @keyframes muse-spin {
    to {
      transform: rotate(360deg);
    }
  }

  .v-presets {
    padding: 14px 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(8, 10, 16, 0.72);
    display: grid;
    gap: 12px;
  }

  .vp-split {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .vp-group {
    display: grid;
    gap: 7px;
  }

  .vp-label {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.12em;
    color: var(--muted, #8d95a3);
  }

  .vp-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .vp-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .vp-pill.active,
  .vp-pill:hover:not(:disabled) {
    border-color: rgba(143, 215, 176, 0.52);
    color: #bde4ca;
    background: rgba(75, 111, 91, 0.14);
  }


  .vp-preview-row {
    display: grid;
    grid-template-columns: 196px minmax(0, 1fr);
    gap: 14px;
    align-items: center;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
  }

  .vp-preview-stage {
    position: relative;
    aspect-ratio: 16 / 9;
    border-radius: 9px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    overflow: hidden;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 14px 12px 22px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
    transition: background 0.25s ease, filter 0.25s ease;
  }

  .vp-preview-grain {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background: linear-gradient(180deg, rgba(0, 0, 0, 0.18), transparent 36%, rgba(0, 0, 0, 0.44));
  }

  .vp-safe-top,
  .vp-safe-bottom {
    position: absolute;
    left: 6px;
    right: 6px;
    border: 1px dashed rgba(240, 215, 155, 0.34);
    pointer-events: none;
    display: flex;
    justify-content: flex-end;
    padding: 1px 4px;
  }

  .vp-safe-top {
    top: 4px;
    height: 15%;
    border-bottom-style: dashed;
    align-items: flex-start;
  }

  .vp-safe-bottom {
    bottom: 4px;
    height: 20%;
    align-items: flex-end;
  }

  .vp-safe-top span,
  .vp-safe-bottom span {
    font: 9px/1 var(--font-data, ui-monospace, monospace);
    color: rgba(240, 215, 155, 0.72);
    letter-spacing: 0.04em;
  }

  .vp-preview-kicker {
    position: relative;
    z-index: 1;
    font: 9px/1.2 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.08em;
    opacity: 0.88;
    margin-bottom: 5px;
  }

  .vp-preview-sub {
    position: relative;
    z-index: 1;
    max-width: 92%;
    text-align: center;
    font-size: 12px;
    line-height: 1.3;
    letter-spacing: 0.04em;
    color: #f4efe3;
    padding: 3px 8px;
    border-radius: 5px;
    background: rgba(8, 10, 16, 0.56);
    border: 1px solid rgba(255, 255, 255, 0.12);
    box-shadow: 0 2px 10px var(--sub-glow, rgba(0, 0, 0, 0.35));
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .vp-preview-sub.is-karaoke {
    font-weight: 600;
    letter-spacing: 0.02em;
    background: rgba(6, 8, 14, 0.68);
  }

  .vp-preview-stage.is-portrait {
    aspect-ratio: 9 / 16;
    max-width: 118px;
    justify-self: center;
    padding: 18px 8px 28px;
  }

  .vp-preview-sub mark {
    background: transparent;
    color: var(--accent, #f0d79b);
    text-shadow: 0 0 10px var(--sub-glow, rgba(200, 162, 74, 0.35));
    animation: atelierBeat 2.4s ease-in-out infinite;
  }

  @keyframes atelierBeat {
    0%, 100% { opacity: 0.92; filter: brightness(1); }
    50% { opacity: 1; filter: brightness(1.18); }
  }

  .vp-cache-pill {
    display: inline-flex;
    align-items: center;
    padding: 4px 9px;
    border-radius: 999px;
    font: 10px/1.2 var(--font-data, ui-monospace, monospace);
    border: 1px solid rgba(200, 162, 74, 0.36);
    background: rgba(200, 162, 74, 0.08);
    color: var(--gold-hi, #f0d79b);
  }

  .vp-preview-meta {
    display: grid;
    gap: 6px;
  }

  .vp-preview-title {
    font-size: 12px;
    font-weight: 600;
    color: var(--ivory, #ece6d9);
    letter-spacing: 0.03em;
  }

  .vp-preview-desc {
    margin: 0;
    font-size: 11px;
    line-height: 1.5;
    color: var(--muted, #8d95a3);
  }

  .vp-preview-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 7px;
    margin-top: 2px;
  }

  .vp-seg {
    display: grid;
    grid-template-columns: 1fr 1fr;
    padding: 3px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.85);
    gap: 2px;
  }

  .vp-seg button {
    padding: 5px 8px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: var(--muted, #8d95a3);
    font-size: 12px;
    cursor: pointer;
    transition: background 0.16s ease, color 0.16s ease;
  }

  .vp-seg button.active {
    background: rgba(200, 162, 74, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-weight: 600;
  }

  .v-chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 7px;
  }

  .v-chips-label {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.12em;
    color: var(--muted, #8d95a3);
    margin-right: 4px;
  }

  .v-chip {
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.65);
    color: var(--ivory-2, #cfc9bc);
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .v-chip:hover:not(:disabled) {
    border-color: rgba(200, 162, 74, 0.48);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.06);
  }

  .v-steps {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
  }

  .vs {
    padding: 13px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 15, 22, 0.88);
    color: var(--muted, #8d95a3);
    font-size: 12.5px;
    display: flex;
    align-items: center;
    gap: 10px;
    transition: border-color 0.25s ease, color 0.25s ease, background 0.25s ease;
  }

  .vs-num {
    font: 600 11px/1 var(--font-data, ui-monospace, monospace);
    padding: 5px 7px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .vs.on {
    border-color: rgba(200, 162, 74, 0.34);
    color: var(--ivory, #efebe0);
  }

  .vs.on .vs-num {
    background: rgba(200, 162, 74, 0.16);
    color: var(--gold-hi, #f0d79b);
  }

  .vs.cur {
    border-color: rgba(200, 162, 74, 0.68);
    background: rgba(200, 162, 74, 0.06);
  }

  .v-err {
    padding: 11px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(196, 84, 74, 0.45);
    background: rgba(196, 84, 74, 0.1);
    color: #f4b7b0;
    font-size: 13px;
  }

  .v-ok {
    padding: 11px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(79, 183, 154, 0.42);
    background: rgba(79, 183, 154, 0.09);
    color: #a9e6d5;
    font-size: 13px;
  }

  .player-showcase {
    padding: 22px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid var(--hair, #212734);
    background: linear-gradient(180deg, rgba(16, 19, 28, 0.94), rgba(9, 12, 18, 0.98));
    box-shadow: var(--shadow-2, 0 24px 70px rgba(0, 0, 0, 0.55));
    display: grid;
    grid-template-columns: 280px minmax(0, 1fr);
    gap: 24px;
    align-items: start;
  }

  .player-box {
    border-radius: 12px;
    overflow: hidden;
    background: #000;
    border: 1px solid rgba(200, 162, 74, 0.28);
    box-shadow: 0 14px 34px rgba(0, 0, 0, 0.55);
  }

  .player-box video {
    width: 100%;
    display: block;
    aspect-ratio: 9 / 16;
    object-fit: cover;
  }

  .player-meta {
    display: grid;
    gap: 12px;
    padding-top: 2px;
  }

  .meta-top {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .done-badge {
    font: 600 10.5px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.08em;
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid rgba(79, 183, 154, 0.45);
    background: rgba(79, 183, 154, 0.1);
    color: var(--jade, #4fb79a);
  }

  .meta-tag {
    font-size: 11px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid rgba(200, 162, 74, 0.3);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.08);
  }

  .player-meta h2 {
    margin: 0;
    font: 600 20px/1.38 var(--font-display, Georgia, serif);
    letter-spacing: 0.02em;
    color: var(--ivory, #efebe0);
  }

  .cap-label {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--muted, #8d95a3);
  }

  .cap-box {
    margin: 0;
    padding: 14px 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.85);
    color: var(--ivory-2, #cfc9bc);
    font: 13px/1.7 var(--font-ui, system-ui, sans-serif);
    white-space: pre-wrap;
    word-break: break-word;
  }

  .p-btns {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    padding-top: 4px;
  }

  .p-sec-btn {
    min-height: 44px;
    padding: 0 18px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .p-sec-btn:hover {
    border-color: rgba(200, 162, 74, 0.45);
    color: var(--ivory, #efebe0);
  }

  .p-sec-btn.accent {
    border-color: rgba(200, 162, 74, 0.36);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.08);
  }

  .shot-workbench { display:grid; gap:14px; padding:18px 20px; border:1px solid rgba(113,151,238,.28); border-radius:14px; background:linear-gradient(145deg,rgba(14,23,42,.94),rgba(8,12,20,.96)); box-shadow:inset 0 1px 0 rgba(255,255,255,.04); color:var(--ivory,#efebe0); }
  .shot-workbench-head { display:flex; align-items:flex-start; justify-content:space-between; gap:16px; flex-wrap:wrap; }
  .shot-workbench-head h3 { margin:5px 0 4px; font:600 18px/1.3 var(--font-display,Georgia,serif); color:#e9efff; }
  .shot-workbench-head p { margin:0; max-width:620px; color:var(--muted,#8d95a3); font-size:11px; line-height:1.55; }
  .shot-workbench-tools { display:flex; gap:8px; align-items:center; min-width:min(100%,360px); }
  .shot-workbench-tools select,.shot-edit-options select { min-height:38px; min-width:0; flex:1; padding:0 10px; border:1px solid var(--hair,#30394b); border-radius:8px; background:#090e18; color:var(--ivory-2,#cfc9bc); font-size:11px; }
  .shot-version-select { max-width:180px; min-height:38px; padding:0 9px; border:1px solid var(--hair,#30394b); border-radius:8px; background:#090e18; color:var(--ivory-2,#cfc9bc); font-size:11px; }
  .shot-refresh { min-height:38px; padding:0 13px; border:1px solid rgba(127,160,235,.4); border-radius:8px; background:rgba(55,84,145,.22); color:#dbe7ff; font-size:11px; cursor:pointer; }
  .shot-refresh:disabled { opacity:.5; cursor:wait; }
  .shot-run-meta { display:flex; flex-wrap:wrap; gap:7px; }
  .shot-run-meta span { padding:4px 8px; border:1px solid rgba(255,255,255,.08); border-radius:999px; color:#aebbd3; font:10px/1.2 var(--font-data,ui-monospace,monospace); }
  .shot-strip { display:grid; grid-auto-flow:column; grid-auto-columns:150px; gap:8px; overflow-x:auto; padding:2px 0 7px; }
  .shot-thumb { display:grid; gap:6px; min-width:0; padding:7px; border:1px solid var(--hair,#252e3c); border-radius:10px; background:rgba(5,9,16,.84); color:var(--ivory-2,#cfc9bc); text-align:left; cursor:pointer; }
  .shot-thumb.active { border-color:#91b5ff; background:rgba(65,99,165,.2); box-shadow:0 0 0 1px rgba(117,157,239,.15); }
  .shot-thumb-empty { display:grid; place-items:center; align-content:center; gap:3px; width:100%; aspect-ratio:16/9; border-radius:6px; background:radial-gradient(circle at 50% 42%,rgba(82,117,182,.2),rgba(5,8,14,.96) 70%); color:#9db4dc; }
  .shot-thumb-empty strong { font:700 22px/1 var(--font-data,ui-monospace,monospace); letter-spacing:.04em; }
  .shot-thumb-empty span { color:#71809b; font-size:9px; }
  .shot-thumb > span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:11px; font-weight:700; }
  .shot-thumb small { color:var(--muted,#8d95a3); font-size:9px; }
  .shot-editor-grid { display:grid; grid-template-columns:minmax(0,.95fr) minmax(320px,1.05fr); gap:12px; align-items:start; }
  .shot-preview-card,.shot-edit-card { display:grid; gap:10px; padding:12px; border:1px solid rgba(255,255,255,.08); border-radius:10px; background:rgba(5,9,16,.76); }
  .shot-preview-title,.shot-edit-title,.shot-version-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
  .shot-preview-title strong,.shot-edit-title strong,.shot-version-head strong { color:#e7edfb; font-size:12px; }
  .shot-preview-title span,.shot-edit-title span,.shot-version-head span { color:#91a8d4; font:10px/1.3 var(--font-data,ui-monospace,monospace); }
  .shot-main-preview { width:100%; max-height:420px; aspect-ratio:16/9; object-fit:contain; background:#03060b; border-radius:7px; }
  .shot-master-preview { width:100%; max-height:560px; aspect-ratio:16/9; object-fit:contain; background:#03060b; border-radius:7px; }
  .shot-media-error { color:#ffaaaa; border:1px solid rgba(224,115,115,.28); background:rgba(130,35,35,.12); padding:14px; text-align:left; }
  .shot-download-cta { justify-self:start; min-height:38px; padding:0 14px; border:1px solid rgba(144,180,255,.5); border-radius:8px; background:rgba(55,84,145,.22); color:#dbe7ff; font-size:11px; font-weight:700; cursor:pointer; }
  .shot-download-cta:disabled { opacity:.42; cursor:not-allowed; }
  .shot-main-empty { display:grid; place-items:center; min-height:180px; border-radius:7px; background:#03060b; color:#7e899c; font-size:11px; }
  .shot-facts,.shot-version-facts { display:flex; flex-wrap:wrap; gap:7px; }
  .shot-facts span,.shot-version-facts span { color:#aeb8c9; font-size:9px; }
  .shot-field-label { color:#9caccb; font-size:10px; font-weight:600; }
  .shot-direction-builder { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; padding:10px; border:1px solid rgba(123,157,224,.18); border-radius:8px; background:rgba(33,49,78,.2); }
  .shot-direction-builder label { display:grid; gap:5px; min-width:0; color:#9caccb; font-size:10px; }
  .shot-direction-builder select { min-height:36px; min-width:0; padding:0 9px; border:1px solid #2a3548; border-radius:7px; background:#070c15; color:#e8edf7; font-size:11px; }
  .shot-direction-apply { grid-column:1/-1; min-height:36px; border:1px solid rgba(144,180,255,.35); border-radius:7px; background:rgba(55,84,145,.18); color:#dbe7ff; font-size:11px; font-weight:700; cursor:pointer; }
  .shot-direction-apply:disabled { opacity:.45; cursor:not-allowed; }
  @media (max-width:560px) { .shot-direction-builder { grid-template-columns:1fr; } .shot-direction-apply { grid-column:auto; } }
  .shot-edit-card textarea { width:100%; min-height:96px; resize:vertical; padding:10px 11px; border:1px solid #2a3548; border-radius:8px; background:#070c15; color:#e8edf7; font:12px/1.6 var(--font-ui,system-ui,sans-serif); }
  .shot-edit-options { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  .shot-edit-options label { display:grid; gap:5px; min-width:0; color:#9caccb; font-size:10px; }
  .shot-operator-input { min-height:36px; padding:0 10px; border:1px solid #2a3548; border-radius:8px; background:#070c15; color:#e8edf7; font-size:11px; }
  .shot-approval-note { margin:0; color:#8291aa; font-size:9px; line-height:1.5; }
  .shot-rework-cta { min-height:42px; display:flex; justify-content:center; align-items:center; gap:8px; padding:0 14px; border:1px solid rgba(144,180,255,.72); border-radius:8px; background:linear-gradient(120deg,#b9d2ff,#7298df); color:#07101f; font-size:12px; font-weight:800; cursor:pointer; }
  .shot-rework-cta:disabled { opacity:.42; cursor:not-allowed; }
  .shot-inline-error,.shot-inline-success { margin:0; padding:8px 10px; border-radius:7px; font-size:10px; line-height:1.5; }
  .shot-inline-error { border:1px solid rgba(224,115,115,.3); background:rgba(130,35,35,.14); color:#ffaaaa; }
  .shot-inline-success { border:1px solid rgba(102,195,145,.3); background:rgba(35,110,72,.14); color:#a8edc6; }
  .shot-empty-state { display:grid; gap:5px; padding:18px; border:1px dashed rgba(133,157,204,.28); border-radius:9px; color:#cad5e8; }
  .shot-empty-state strong { font-size:12px; }
  .shot-empty-state span { color:var(--muted,#8d95a3); font-size:10px; line-height:1.5; }
  .shot-version-compare { display:grid; gap:10px; padding-top:12px; border-top:1px solid rgba(255,255,255,.08); }

  .history-box {
    padding: 18px 20px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid var(--hair, #212734);
    background: linear-gradient(180deg, rgba(16, 19, 28, 0.82), rgba(10, 13, 20, 0.9));
    display: grid;
    gap: 14px;
  }

  .history-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    border-bottom: 1px solid var(--hair-soft, #171c26);
    padding-bottom: 10px;
  }

  .history-head h3 {
    margin: 0;
    font: 600 15px/1.3 var(--font-display, Georgia, serif);
    letter-spacing: 0.04em;
    color: var(--gold-hi, #f0d79b);
  }

  .history-count {
    font: 11px/1 var(--font-data, ui-monospace, monospace);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .history-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .h-card {
    padding: 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(11, 14, 22, 0.9);
    display: flex;
    flex-direction: column;
    gap: 6px;
    transition: border-color 0.18s ease, transform 0.18s ease;
  }

  .h-card:hover {
    border-color: rgba(200, 162, 74, 0.36);
    transform: translateY(-1px);
  }

  .h-card b {
    font-size: 13px;
    line-height: 1.45;
    color: var(--ivory, #efebe0);
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .h-card small {
    font: 11px/1.2 var(--font-data, ui-monospace, monospace);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .h-btns {
    display: flex;
    gap: 7px;
    margin-top: auto;
    padding-top: 8px;
  }

  .h-btn {
    flex: 1;
    padding: 7px 10px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease, transform 0.14s ease;
  }

  .h-btn:hover {
    border-color: rgba(200, 162, 74, 0.42);
    color: var(--ivory, #efebe0);
    transform: translateY(-0.5px);
  }

  .h-btn.gold {
    border-color: rgba(200, 162, 74, 0.5);
    background: linear-gradient(180deg, rgba(60, 46, 17, 0.88), rgba(30, 24, 10, 0.94));
    color: var(--gold-hi, #f0d79b);
    font-weight: 600;
  }

  .h-btn.gold:hover {
    border-color: rgba(240, 215, 155, 0.78);
    background: linear-gradient(180deg, rgba(74, 57, 21, 0.94), rgba(38, 30, 12, 0.98));
  }

  @media (max-width: 900px) {
    .director-mode-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .shot-editor-grid,.shot-edit-options { grid-template-columns:1fr; }
    .shot-workbench-tools { width:100%; }

    .v-row,
    .v-steps,
    .vp-split,
    .player-showcase,
    .history-grid {
      grid-template-columns: 1fr;
    }
  }

  .shot-timeline-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin: 14px 0 16px;
    padding: 16px;
    border: 1px solid rgba(200, 162, 74, 0.28);
    border-radius: 14px;
    background: linear-gradient(145deg, rgba(17, 22, 33, 0.96), rgba(8, 12, 20, 0.96));
  }
  .shot-timeline-head,
  .shot-timeline-caption-title,
  .shot-timeline-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }
  .shot-timeline-head > div { display: grid; gap: 4px; }
  .shot-timeline-head strong { color: var(--ivory, #efebe0); font-size: 14px; }
  .shot-timeline-head span,
  .shot-timeline-actions > span,
  .shot-timeline-caption p {
    color: var(--muted, #8d95a3);
    font-size: 11.5px;
    line-height: 1.5;
  }
  .shot-timeline-head > b {
    color: var(--gold-hi, #f0d79b);
    font: 600 13px/1 var(--font-data, ui-monospace, monospace);
    font-variant-numeric: tabular-nums;
  }
  .shot-timeline-track {
    display: flex;
    gap: 5px;
    min-width: 0;
    overflow-x: auto;
    padding: 4px 1px 8px;
  }
  .shot-timeline-clip {
    flex: 1 1 0;
    min-width: 96px;
    min-height: 86px;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: space-between;
    gap: 5px;
    padding: 9px 10px;
    border: 1px solid rgba(141, 149, 163, 0.22);
    border-radius: 9px;
    background: linear-gradient(180deg, rgba(33, 42, 58, 0.86), rgba(17, 23, 34, 0.92));
    color: var(--ivory-2, #cfc9bc);
    text-align: left;
    cursor: pointer;
    overflow: hidden;
  }
  .shot-timeline-clip.active {
    border-color: rgba(232, 200, 122, 0.9);
    background: linear-gradient(180deg, rgba(82, 63, 28, 0.65), rgba(24, 25, 31, 0.98));
    box-shadow: inset 0 0 0 1px rgba(232, 200, 122, 0.14);
  }
  .shot-timeline-clip b {
    width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 11px;
  }
  .shot-timeline-clip small {
    color: var(--gold-hi, #f0d79b);
    font: 10px/1.2 var(--font-data, ui-monospace, monospace);
    white-space: nowrap;
  }
  .shot-timeline-clip span {
    max-width: 100%;
    color: var(--muted, #a5adba);
    font-size: 10px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .shot-timeline-caption {
    display: grid;
    gap: 7px;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
  }
  .shot-timeline-caption label { color: var(--ivory, #efebe0); font-size: 12px; font-weight: 600; }
  .shot-timeline-caption small {
    color: var(--muted, #8d95a3);
    font: 10px/1 var(--font-data, ui-monospace, monospace);
  }
  .shot-timeline-caption textarea {
    width: 100%;
    min-height: 64px;
    resize: vertical;
    padding: 10px 12px;
    border: 1px solid rgba(200, 162, 74, 0.24);
    border-radius: 9px;
    background: rgba(3, 6, 12, 0.72);
    color: var(--ivory, #efebe0);
    font: 13px/1.6 var(--font-ui, system-ui, sans-serif);
  }
  .shot-timeline-caption textarea:focus {
    outline: 2px solid rgba(200, 162, 74, 0.32);
    border-color: rgba(232, 200, 122, 0.72);
  }
  .shot-timeline-caption p { margin: 0; }
  .shot-timeline-render {
    min-height: 42px;
    padding: 0 16px;
    border: 1px solid rgba(143, 215, 176, 0.58);
    border-radius: 9px;
    background: linear-gradient(180deg, rgba(47, 83, 62, 0.88), rgba(22, 43, 33, 0.96));
    color: #d9f0e1;
    font-size: 12px;
    font-weight: 650;
    cursor: pointer;
  }
  .shot-timeline-render:disabled { opacity: 0.5; cursor: not-allowed; }
  .shot-timeline-actions > span { flex: 1 1 220px; }
  @media (max-width: 640px) {
    .shot-timeline-panel { padding: 12px; }
    .shot-timeline-clip { min-width: 118px; }
    .shot-timeline-actions { align-items: stretch; }
    .shot-timeline-render { width: 100%; }
  }

  .tts-studio {
    margin-top: 18px;
    padding: 16px;
    border: 1px solid rgba(143, 215, 176, 0.22);
    border-radius: 14px;
    background:
      linear-gradient(180deg, rgba(13, 31, 26, 0.82) 0%, rgba(10, 19, 20, 0.94) 100%),
      url("/assets/xuanji_voice_wave.jpg") center / cover no-repeat,
      rgba(255, 255, 255, 0.025);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .tts-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }
  .tts-title-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .tts-title {
    font-size: 14px;
    font-weight: 600;
    color: var(--ink, #f4f1ea);
  }
  .tts-chip {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(200, 162, 74, 0.14);
    color: #e4c97a;
    border: 1px solid rgba(200, 162, 74, 0.3);
  }
  .tts-modes {
    display: inline-flex;
    gap: 4px;
    padding: 3px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.25);
    border: 1px solid rgba(255, 255, 255, 0.07);
  }
  .tts-modes button {
    border: 0;
    background: transparent;
    color: rgba(244, 241, 234, 0.68);
    font-size: 12px;
    padding: 5px 10px;
    border-radius: 7px;
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease;
  }
  .tts-modes button.active {
    background: rgba(92, 137, 113, 0.28);
    color: #d8eee1;
    font-weight: 500;
  }
  .tts-grid {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .tts-action-row {
    display: flex;
    gap: 10px;
    align-items: center;
  }
  .tts-text-input {
    flex: 1;
    min-width: 0;
  }
  .tts-btn {
    white-space: nowrap;
  }
  .tts-output {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 12px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.06);
  }
  .tts-player-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .tts-player-row audio {
    flex: 1;
    min-width: 220px;
    height: 36px;
  }
  .tts-dl {
    text-decoration: none;
    display: inline-flex;
    align-items: center;
    white-space: nowrap;
  }
  .tts-details { color: rgba(244, 241, 234, 0.68); font-size: 12px; }
  .tts-details summary { width: fit-content; cursor: pointer; color: #b9d5c4; transition: color 160ms ease-out; }
  .tts-details summary:hover { color: #e3eee6; }
  .tts-stats {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 14px;
    margin-top: 9px;
    font-size: 12px;
    color: rgba(244, 241, 234, 0.72);
  }


  .direct-wall {
    margin-top: 16px;
    padding: 16px;
    border: 1px solid rgba(155, 178, 170, 0.16);
    border-radius: 14px;
    background: linear-gradient(155deg, rgba(20, 28, 34, 0.94), rgba(13, 19, 25, 0.96));
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .dw-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .dw-refresh {
    padding: 5px 12px;
    font-size: 12px;
  }
  .dw-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 12px;
  }
  .dw-state {
    margin: 0;
    padding: 14px 4px;
    color: rgba(244, 241, 234, 0.68);
    font-size: 13px;
  }
  .dw-error { color: #e8b7ad; }
  .dw-empty {
    display: grid;
    justify-items: center;
    gap: 8px;
    padding: 28px 18px 30px;
    text-align: center;
    border-radius: 10px;
    background: linear-gradient(145deg, rgba(105, 151, 128, 0.11), rgba(255, 255, 255, 0.018));
  }
  .dw-empty-mark { color: #9bb8aa; font-size: 25px; line-height: 1; }
  .dw-empty strong { color: #edf2ee; font-size: 14px; font-weight: 600; }
  .dw-empty p { max-width: 38ch; margin: 0; color: rgba(225, 234, 229, 0.62); font-size: 12px; line-height: 1.7; }
  .dw-card {
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding: 11px;
    border-radius: 11px;
    background: rgba(226, 237, 231, 0.035);
    border: 1px solid rgba(174, 197, 185, 0.11);
    transition: border-color 180ms ease-out, background 180ms ease-out;
  }
  .dw-card:hover {
    border-color: rgba(155, 190, 171, 0.28);
    background: rgba(226, 237, 231, 0.055);
  }
  .dw-card-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .dw-name {
    font-size: 13px;
    font-weight: 600;
    color: var(--ink, #edf2ee);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .dw-size {
    font-size: 11px;
    color: rgba(218, 230, 222, 0.52);
    white-space: nowrap;
  }
  .dw-video {
    width: 100%;
    max-height: 300px;
    border-radius: 8px;
    background: #0a1014;
    accent-color: #9bb8aa;
  }
  .dw-audio {
    width: 100%;
    height: 36px;
  }
  .dw-img {
    width: 100%;
    max-height: 220px;
    object-fit: cover;
    border-radius: 8px;
    background: #070a10;
  }
  .dw-foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    color: rgba(218, 230, 222, 0.48);
    font-size: 11px;
    font-variant-numeric: tabular-nums;
  }
  .dw-save {
    min-width: 84px;
    text-decoration: none;
    text-align: center;
    font-size: 12px;
    padding: 6px 12px;
    color: #dce9e1;
    border-color: rgba(155, 190, 171, 0.22);
  }
  .poster-studio {
    margin-top: 16px;
    padding: 16px;
    border: 1px solid rgba(230, 190, 108, 0.26);
    border-radius: 14px;
    background: linear-gradient(165deg, rgba(16, 21, 32, 0.92), rgba(9, 12, 19, 0.96));
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .poster-layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(240px, 340px);
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 820px) {
    .poster-layout {
      grid-template-columns: 1fr;
    }
  }
  .poster-controls {
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 0;
  }
  .poster-row-group {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .poster-label {
    font-size: 12px;
    color: rgba(244, 241, 234, 0.65);
    min-width: 52px;
  }
  .poster-dl {
    text-decoration: none;
    text-align: center;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    margin-top: 2px;
  }
  .poster-preview-wrap {
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 10px;
    border-radius: 12px;
    background: rgba(0, 0, 0, 0.34);
    border: 1px solid rgba(255, 255, 255, 0.08);
  }
  .poster-canvas {
    width: 100%;
    max-height: 360px;
    height: auto;
    object-fit: contain;
    border-radius: 8px;
    display: block;
  }
  .copy-studio {
    margin-top: 14px;
    padding: 16px;
    border: 1px solid rgba(230, 190, 108, 0.22);
    border-radius: 14px;
    background: linear-gradient(165deg, rgba(14, 19, 29, 0.92), rgba(8, 11, 18, 0.96));
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .copy-action-btn {
    padding: 6px 14px;
    font-size: 12.5px;
    white-space: nowrap;
  }
  .copy-preview {
    margin: 0;
    padding: 14px;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.08);
    background: rgba(0, 0, 0, 0.36);
    color: rgba(244, 241, 234, 0.92);
    font-family: inherit;
    font-size: 13px;
    line-height: 1.65;
    white-space: pre-wrap;
    word-break: break-word;
    user-select: text;
  }

  .grid-studio {
    display: grid;
    gap: 12px;
    padding: 16px;
    border-radius: 14px;
    border: 1px solid rgba(230, 190, 108, 0.24);
    background: linear-gradient(155deg, rgba(14, 18, 28, 0.94), rgba(10, 13, 21, 0.96));
  }
  .grid-actions {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .grid-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: rgba(236, 232, 222, 0.86);
    cursor: pointer;
    user-select: none;
  }
  .nine-grid-wrap {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    max-width: 540px;
  }
  .nine-grid-cell {
    position: relative;
    aspect-ratio: 1 / 1;
    border-radius: 8px;
    overflow: hidden;
    border: 1px solid rgba(230, 190, 108, 0.22);
    background: #0b1019;
  }
  .nine-grid-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
  .nine-grid-dl {
    position: absolute;
    left: 6px;
    right: 6px;
    bottom: 6px;
    text-align: center;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 6px;
    border-radius: 6px;
    color: #f6e3b4;
    background: rgba(11, 16, 25, 0.82);
    border: 1px solid rgba(230, 190, 108, 0.45);
    text-decoration: none;
    opacity: 0;
    transition: opacity 0.16s ease;
  }
  .nine-grid-cell:hover .nine-grid-dl,
  .nine-grid-cell:focus-within .nine-grid-dl {
    opacity: 1;
  }
  .poster-theme-row {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .theme-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    color: rgba(235, 238, 244, 0.85);
    background: rgba(14, 18, 28, 0.82);
    border: 1px solid rgba(255, 255, 255, 0.14);
    cursor: pointer;
    transition: border-color 0.15s ease, color 0.15s ease;
  }
  .theme-pill.active {
    border-color: rgba(230, 190, 108, 0.72);
    color: #f6e3b4;
    background: rgba(230, 190, 108, 0.12);
  }
  .theme-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
  }
  .upload-pill {
    border-style: dashed;
    border-color: rgba(230, 190, 108, 0.45);
    color: #f2cf7e;
  }
</style>
