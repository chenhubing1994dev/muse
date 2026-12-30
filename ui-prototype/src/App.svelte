<script lang="ts">
  import { onMount } from "svelte";

  type LazyViewKey =
    | "immortal"
    | "soul"
    | "studio"
    | "money"
    | "cantocast"
    | "knowledge"
    | "fusion"
    | "system"
    | "runtime"
    | "memory"
    | "agents"
    | "tasks"
    | "evolve"
    | "reviews";
  const LAZY_VIEW_LOADERS: Record<LazyViewKey, () => Promise<{ default: any }>> = {
    immortal: () => import("./lib/ImmortalRealmView.svelte"),
    soul: () => import("./lib/SoulStudioHubView.svelte"),
    studio: () => import("./lib/StudioView.svelte"),
    money: () => import("./lib/MoneyCenterView.svelte"),
    cantocast: () => import("./lib/CantoCastView.svelte"),
    knowledge: () => import("./lib/KnowledgeView.svelte"),
    fusion: () => import("./lib/SkillFusionView.svelte"),
    system: () => import("./lib/SystemDashboardView.svelte"),
    runtime: () => import("./lib/AutonomousRuntimeView.svelte"),
    memory: () => import("./lib/MemoryView.svelte"),
    agents: () => import("./lib/AgentsView.svelte"),
    tasks: () => import("./lib/TasksCenterView.svelte"),
    evolve: () => import("./lib/EvolutionView.svelte"),
    reviews: () => import("./lib/ContextualReviewsView.svelte"),
  };
  const lazyViewPromises: Partial<Record<LazyViewKey, Promise<{ default: any }>>> = {};
  let lazyViewCache: Partial<Record<LazyViewKey, any>> = {};

  function ensureLazyView(key: LazyViewKey): Promise<{ default: any }> {
    const existing = lazyViewPromises[key];
    if (existing) return existing;
    const p = LAZY_VIEW_LOADERS[key]().then((mod) => {
      lazyViewCache = { ...lazyViewCache, [key]: mod.default };
      return mod;
    });
    lazyViewPromises[key] = p;
    return p;
  }

  function prefetchLazyView(key: ViewKey) {
    if (key in LAZY_VIEW_LOADERS) {
      void ensureLazyView(key as LazyViewKey).catch(() => {});
    }
  }
  import { filterCommands, isCommandPaletteShortcut } from "../command-palette.js";
  import { USER_GUIDE_STEPS, getGuideProgress, getGuideStep } from "../user-guide.js";
  import "./design/muse.css";
  import "./design/bridge.css";
  import "./design/demolab.css";
  import Icon from "./lib/Icon.svelte";
  import WindowChrome from "./lib/WindowChrome.svelte";
  import SkillCapabilityView from "./lib/SkillCapabilityView.svelte";
  import CompanionPanel from "./lib/CompanionPanel.svelte";
  import MobileCompanionPanel from "./lib/MobileCompanionPanel.svelte";
  import OverviewView from "./lib/OverviewView.svelte";
  import NumberFlow from "@number-flow/svelte";
  import { xuanjiSpringMount, xuanjiStaggerChildren, xuanjiViewEnter } from "./lib/xuanjiMotion";
import { subscribeWuyinState, stopWuyinBgm, strikeSingingBowl, WUYIN_PRESCRIPTIONS, type WuyinKey } from "./lib/ancientHealingAudio";
  import {
    subscribeAtelierSaveToast,
    dismissAtelierSaveToast,
    openAtelierFile,
    openAtelierWorksFolder,
    installGlobalAtelierSaveInterceptor,
    type AtelierSaveToastState,
  } from "./lib/atelierSave";
  let globalWuyinPlaying = false;
  let globalWuyinKey: WuyinKey = "gong";
  $: globalWuyinRx = WUYIN_PRESCRIPTIONS.find((p) => p.key === globalWuyinKey) ?? WUYIN_PRESCRIPTIONS[0];
  const unsubWuyin = subscribeWuyinState((snap) => {
    globalWuyinPlaying = snap.playing;
    globalWuyinKey = snap.activeKey;
  });
  let saveToast: AtelierSaveToastState = { visible: false, filename: "", savedPath: "" };
  const unsubSaveToast = subscribeAtelierSaveToast((st) => {
    saveToast = st;
  });

  import {
    eventSource,
    eventTime,
    eventTitle,
    percent,
  } from "./lib/appFormatters";
  import {
    createApiClient,
    resolveDesktopConnection,
    type AgentRecord,
    type AgentOrgChartResponse,
    type ApiClient,
    type CompanionRemoteClient,
    type CelestialCatalogResponse,
    type FeedbackRecord,
    type GalaxyResponse,
    type ImprovementProposal,
    type KnowledgeGraphResponse,
    type MuseEvent,
    type ProductRecord,
    type PrometheusCoreResponse,
    type VideoAttemptSummary,
    type VideoEngineStatus,
    type GpuResourceStatus,
    type QueueSnapshot,
    type WorkerRecord,
    type WorkflowRunRecord,
    type SelfImprovementStatus,
    type MemPalaceStatusResponse,
    type SystemDashboardResponse,
    type ContextualInquiryReviewSummary,
    type CommanderStatusResponse,
    type FasconCoreStatusResponse,
    type RustSkillReport,
    type AutoresearchExperimentItem,
  } from "./lib/api";
  const POLL_INTERVAL_MS = 5000;

  interface Snapshot {
    agents: AgentRecord[];
    orgChart: AgentOrgChartResponse | null;
    registryConfigured: boolean;
    events: MuseEvent[];
    queue: QueueSnapshot | null;
    workers: WorkerRecord[];
    workflowRuns: WorkflowRunRecord[];
    updatedAt: number;
  }
  let client: ApiClient | null = null;
  let connectionBaseUrl = "";
  let connectionToken = "";
  let lastSnapshot: Snapshot | null = null;
  let pollHandle: ReturnType<typeof setInterval> | null = null;
  let eventStreamController: AbortController | null = null;
  let inFlight = false;
  let refreshBusy = false;
  let connected = false;
  let mobileCompanion = false;
  let mobileCompanionConnected = false;
  let mobileCompanionClient: CompanionRemoteClient | null = null;
  let stale = false;
  let message = "";
  let registryConfigured = false;
  let agents: AgentRecord[] = [];
  let agentOrgChart: AgentOrgChartResponse | null = null;
  let events: MuseEvent[] = [];
  let updatedAt: number | null = null;
  let queueSnapshot: QueueSnapshot | null = null;
  let workers: WorkerRecord[] = [];
  let workflowRuns: WorkflowRunRecord[] = [];
  let feedbackRows: FeedbackRecord[] = [];
  let proposals: ImprovementProposal[] = [];
  let selfImprovementStatus: SelfImprovementStatus | null = null;
  let mempalaceStatus: MemPalaceStatusResponse | null = null;
  let systemDashboard: SystemDashboardResponse | null = null;
  let fasconStatus: FasconCoreStatusResponse | null = null;
  let commanderStatusSnapshot: CommanderStatusResponse["status"] | null = null;
  let rustSkillCoreSnapshot: RustSkillReport | null = null;
  let autoresearchExperiments: AutoresearchExperimentItem[] = [];
  let contextualReviewTickets: ContextualInquiryReviewSummary[] = [];
  let inspirations: import("./lib/api").InspirationRecord[] = [];
  let artifacts: import("./lib/api").ArtifactRecord[] = [];
  let products: ProductRecord[] = [];
  let videoAttemptSummary: VideoAttemptSummary | null = null;
  let videoEngineStatus: VideoEngineStatus | null = null;
  let gpuResourceStatus: GpuResourceStatus | null = null;
  let pairingCode = "";
  let videoApprovalRequests: Array<{
    id: string; title: string; status: string; can_approve: boolean;
    attempt_id?: string | null; execution_ticket_id?: string | null; execution_status?: string | null;
    approved_by?: string | null;
  }> = [];
  let lanUrls: string[] = [];

  // ── 自主运行时（长驻守护进程） ──
  let daemonStatus: import("./lib/api").DaemonStatus | null = null;
  // ── 极速创作流水线 ──
  let pipelineRecipes: import("./lib/api").PipelineRecipe[] = [];
  let pipelineJobs: import("./lib/api").PipelineJob[] = [];
  let selectedRecipe = "high_value_short_v2";

  // ── 赛博玄枢 · 星环 / 八卦星宿 / 知识星图 / Agent星系 / 普罗米修斯核心 ──
  let celestialCatalog: CelestialCatalogResponse | null = null;
  let prometheusCore: PrometheusCoreResponse | null = null;
  let knowledgeGraph: KnowledgeGraphResponse | null = null;
  let galaxySnapshot: GalaxyResponse | null = null;
  let graphNodeTypeFilter: string | null = null;
  let graphSearchQuery = "";
  let presetLowerBits = "";
  let reducedFx = false;
  let telemetryOpen = false;
  let moreModulesOpen = false;

  type ViewKey = "overview" | "life" | "immortal" | "soul" | "money" | "cantocast" | "fusion" | "system" | "companion" | "tasks" | "agents" | "memory" | "knowledge" | "studio" | "evolve" | "runtime" | "reviews";
  const CORE_PILLAR_KEYS: ViewKey[] = ["overview", "studio", "knowledge", "money", "immortal"];
  const VIEWS: Array<{ key: ViewKey; label: string; icon: string; hint: string; group?: "core" | "cognition" | "ops" | "special" }> = [
    { key: "overview", label: "造物", icon: "core", hint: "第1线·造物工坊：自动找机会，直出软件、视频与卖货文案", group: "core" },
    { key: "life", label: "生活", icon: "spark", hint: "高频生活台：顺手解决吃饭、预算、日程、沟通与文件", group: "core" },
    { key: "studio", label: "视频", icon: "studio", hint: "第2线·影像工坊：无需备素材，自动写词配音上字幕直出成片", group: "core" },
    { key: "knowledge", label: "调研", icon: "knowledge", hint: "第3线·机会调研：大白话算清值不值得做，好点子直转成品", group: "core" },
    { key: "money", label: "成品", icon: "core", hint: "第4线·我的成品库：所有做好的软件、视频和卖货文案，直接试用、复制或记账", group: "core" },
    { key: "immortal", label: "修真", icon: "flame", hint: "第5线·修真成长记：每做出真成果自动涨修为、升境界、进化灵宠，防拖延", group: "core" },
    { key: "tasks", label: "任务进度", icon: "tasks", hint: "查看后台正在执行的任务与审批记录", group: "ops" },
    { key: "soul", label: "灵感工坊", icon: "flame", hint: "跨界脑洞激发与创意火花记录", group: "cognition" },
    { key: "memory", label: "私人记忆", icon: "memory", hint: "记录你的个人偏好与历史灵感卡片", group: "cognition" },
    { key: "evolve", label: "自我进化", icon: "evolve", hint: "查看软件根据你的使用反馈生成的优化建议", group: "cognition" },
    { key: "agents", label: "AI员工表", icon: "agents", hint: "查看内置的八位虚拟助手分工状态", group: "cognition" },
    { key: "runtime", label: "后台巡航", icon: "flame", hint: "控制后台自动运行与定时任务开关", group: "ops" },
    { key: "system", label: "电脑状态", icon: "core", hint: "查看本机加速引擎与硬件连接健康度", group: "ops" },
    { key: "fusion", label: "扩展插件", icon: "knowledge", hint: "导入外部扩展工具包", group: "ops" },
    { key: "companion", label: "手机配对", icon: "shield", hint: "连接手机查看进度与安全授权", group: "ops" },
    { key: "reviews", label: "安全复核", icon: "lock", hint: "重要操作的人工确认记录", group: "ops" },
    { key: "cantocast", label: "粤语专席", icon: "studio", hint: "粤语播客与口播视频专项工具", group: "special" },
  ];

  let quickLaunchRequest: { id: number; goal: string; mode: "full_loop" | "video_only" | "research_only" } | null = null;
  function launchOneClickLine(goal: string, mode: "full_loop" | "video_only" | "research_only"): void {
    quickLaunchRequest = { id: Date.now(), goal, mode };
    if (mode === "video_only") {
      setView("studio");
    } else if (mode === "research_only") {
      setView("knowledge");
    } else {
      setView("overview");
    }
  }
  $: visibleViews = mobileCompanion ? VIEWS.filter((item) => item.key === "companion") : VIEWS;
  $: primaryRailViews = mobileCompanion
    ? visibleViews
    : visibleViews.filter((item) => CORE_PILLAR_KEYS.includes(item.key) || item.key === "life");
  $: secondaryRailViews = mobileCompanion
    ? []
    : visibleViews.filter((item) => !CORE_PILLAR_KEYS.includes(item.key) && item.key !== "life");
  $: activeSecondaryView = secondaryRailViews.find((item) => item.key === view) ?? null;
  const ANCHOR_VIEW: Record<string, ViewKey> = {

    "#overview": "overview",
    "#daily-life-suite": "life",
    "#life-action-workbench": "life",
    "#wealth-flywheel": "money",
    "#immortal": "immortal",
    "#soul-hub": "soul",
    "#celestial-lab": "knowledge",
    "#knowledge-starmap": "knowledge",
    "#agents": "agents",
    "#prometheus-core": "overview",
    "#fascon-core": "system",
    "#value-studio": "studio",
    "#creative-studio": "studio",
    "#daemon-runtime": "runtime",
    "#pipeline": "runtime",
    "#inspirations": "memory",
    "#mempalace": "memory",
    "#products": "studio",
    "#queue": "tasks",
    "#feedback": "evolve",
    "#events": "overview",
  };
  let view: ViewKey = "overview";
  let clockLabel = "";
  let dateLabel = "";

  function tickClock(): void {
    if (typeof document !== "undefined" && document.hidden) return;
    const now = new Date();
    const nextClock = now.toLocaleTimeString("zh-CN", { hour12: false });
    if (nextClock !== clockLabel) clockLabel = nextClock;
    const nextDate = now.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit", weekday: "short" });
    if (nextDate !== dateLabel) dateLabel = nextDate;
  }

  function setView(next: ViewKey): void {
    view = next;
    moreModulesOpen = false;
    document.querySelector(".stage")?.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
  }

  function focusAnchor(selector: string): void {
    const next = ANCHOR_VIEW[selector] ?? "overview";
    view = next;
    moreModulesOpen = false;
    window.setTimeout(() => {
      const target = document.querySelector(selector);
      target?.closest(".pro-cockpit-wrap")?.classList.remove("is-hidden");
      const fold = target?.closest("details");
      if (fold) fold.open = true;
      target?.scrollIntoView({ behavior: document.documentElement.classList.contains("xj-sw-webkit") ? "auto" : "smooth", block: "start" });
    }, 60);
  }

  async function refreshFasconStatus(): Promise<void> {
    if (!client) return;
    try {
      const next = await client.fasconStatus();
      if (next) fasconStatus = next;
    } catch {
      // keep last known Fascon snapshot on transient error
    }
  }

  async function queryKnowledgeGraph(opts: { nodeType: string | null; q: string }): Promise<void> {
    graphNodeTypeFilter = opts.nodeType;
    graphSearchQuery = opts.q;
    if (!client) return;
    try {
      knowledgeGraph = await client.knowledgeGraph({
        limit: 160,
        nodeType: graphNodeTypeFilter,
        q: graphSearchQuery,
      });
    } catch {
      // keep previous graph snapshot on transient error
    }
  }

  function handleInspectBagua(bits: string): void {
    presetLowerBits = bits;
    jumpToAnchor("#celestial-lab");
  }

  function jumpToAnchor(selector: string): void {
    focusAnchor(selector);
  }

  let commandPaletteOpen = false;
  let commandQuery = "";
  let commandInput: HTMLInputElement;
  let guideOpen = false;
  let guideIndex = 0;
  $: guideStep = getGuideStep(guideIndex);
  $: guideProgress = getGuideProgress(guideIndex);

  function openGuide(): void {
    guideOpen = true;
    guideIndex = 0;
  }

  function closeGuide(): void {
    guideOpen = false;
  }

  function moveGuide(delta: number): void {
    guideIndex = Math.max(0, Math.min(USER_GUIDE_STEPS.length - 1, guideIndex + delta));
  }

  function visitGuideTarget(): void {
    const targetSelector = guideStep.target;
    closeGuide();
    jumpToAnchor(targetSelector);
  }
  const quickCommands = [
    { id: "wealth-flywheel", label: "创富与普惠价值飞轮", description: "痛点雷达、万次蒙特卡洛收益精算、免费HTML引流工具与五端宣发包", keywords: ["赚钱", "变现", "商业", "飞轮", "引流", "roi", "蒙特卡洛"], target: "#wealth-flywheel" },
    { id: "overview", label: "赛博星环浑天仪", description: "查看三重星环、实时状态与算力护栏", keywords: ["总览", "星环", "状态", "主页"], target: "#overview" },
    { id: "daily-life", label: "日常生活总台", description: "回消息、发内容、报价收钱、给小店获客；完整20项工具按需打开", keywords: ["生活", "日常", "吃饭", "预算", "日程", "文件", "家庭", "社交", "赚钱", "报价"], target: "#life-action-workbench" },
    { id: "celestial", label: "八卦与星宿工坊", description: "易经六十四卦推演、二十八星宿与四体系提问", keywords: ["八卦", "易经", "星宿", "玄学", "假设"], target: "#celestial-lab" },
    { id: "starmap", label: "知识星图", description: "交互式漫游 Research Wiki 星体与治理审计", keywords: ["知识", "星图", "wiki", "图谱", "节点"], target: "#knowledge-starmap" },
    { id: "agents", label: "AI Agent 星系", description: "唯一 Commander、专家行星与路由沙盒预演", keywords: ["agent", "智能体", "星系", "commander", "路由"], target: "#agents" },
    { id: "prometheus", label: "普罗米修斯核心", description: "五阶火种账本、演化原则与现实/愿景矩阵", keywords: ["普罗米修斯", "愿景", "能力", "核心", "哲学"], target: "#prometheus-core" },
    { id: "fascon-core", label: "Fascon 原生内核", description: "查看五支柱实时状态、True-SoA 遥测、seq 调度器与 PQC 后量子自检", keywords: ["fascon", "内核", "原生", "dsp", "soa", "pqc", "mldsa", "dag", "加速"], target: "#fascon-core" },
    { id: "creative-studio", label: "视频创作工作室", description: "选东方青绿/港风/像素风格，配音解说并直出成片", keywords: ["视频", "工作室", "港风", "像素", "宇宙", "粤语", "解说", "风格"], target: "#creative-studio" },
    { id: "studio", label: "价值创作台", description: "评估灵感价值并串起研究、视频与变现假设", keywords: ["价值", "选题", "变现", "创作台", "评分"], target: "#value-studio" },
    { id: "daemon", label: "自主运行时", description: "启动/暂停/恢复 24 小时常驻运行时", keywords: ["运行时", "常驻", "守护", "24小时", "daemon"], target: "#daemon-runtime" },
    { id: "pipeline", label: "创作流水线", description: "运行研究型高价值短片配方", keywords: ["流水线", "直出", "短片", "pipeline", "配方"], target: "#pipeline" },
    { id: "inspiration", label: "灵感工坊", description: "提交想法，启动本地记录或研究", keywords: ["灵感", "想法", "研究"], target: "#inspirations" },
    { id: "video", label: "视频创作", description: "Wan 2.1 文生视频或 FFmpeg 素材剪辑", keywords: ["视频", "wan", "mp4", "剪辑"], target: "#products" },
    { id: "products", label: "成果产品库", description: "预览、下载 MP4 与工程 ZIP", keywords: ["成果", "产品", "下载", "成片"], target: "#products" },
    { id: "queue", label: "任务队列", description: "查看排队、运行、审批与失败任务", keywords: ["任务", "队列", "commander"], target: "#queue" },
    { id: "feedback", label: "进化实验室", description: "记录反馈并扫描改进机会", keywords: ["反馈", "进化", "提案"], target: "#feedback" },
    { id: "events", label: "星轨日志", description: "查看最近系统事件", keywords: ["事件", "日志", "历史"], target: "#events" },
  ];
  $: filteredCommands = filterCommands(quickCommands, commandQuery, 10);

  function openCommandPalette(): void {
    commandPaletteOpen = true;
    commandQuery = "";
    window.setTimeout(() => commandInput?.focus(), 0);
  }

  function closeCommandPalette(): void {
    commandPaletteOpen = false;
    commandQuery = "";
  }

  function handleGlobalKeydown(event: KeyboardEvent): void {
    if (event.key === "Escape" && guideOpen) {
      event.preventDefault();
      closeGuide();
      return;
    }
    if (event.key === "Escape" && commandPaletteOpen) {
      event.preventDefault();
      closeCommandPalette();
      return;
    }
    if (isCommandPaletteShortcut({
      key: event.key,
      ctrlKey: event.ctrlKey,
      metaKey: event.metaKey,
      targetTag: (event.target as HTMLElement | null)?.tagName,
    })) {
      event.preventDefault();
      if (commandPaletteOpen) closeCommandPalette();
      else openCommandPalette();
      return;
    }
    if (!event.altKey || event.ctrlKey || event.metaKey || mobileCompanion) return;
    const targetEl = event.target as HTMLElement | null;
    const tag = targetEl?.tagName?.toLowerCase() ?? "";
    if (tag === "input" || tag === "textarea" || tag === "select" || targetEl?.isContentEditable) return;
    const idx = ["1", "2", "3", "4", "5"].indexOf(event.key);
    if (idx !== -1 && CORE_PILLAR_KEYS[idx]) {
      event.preventDefault();
      setView(CORE_PILLAR_KEYS[idx]);
      return;
    }
    if (event.key.toLowerCase() === "r") {
      event.preventDefault();
      void refresh();
    }
  }


  $: pendingAttention = (queueSnapshot?.counts.waiting_approval ?? 0);
  $: ramLabel = prometheusCore?.resource_governor
    ? (() => {
        const g = prometheusCore!.resource_governor;
        if (typeof g.available_memory_bytes !== "number" || typeof g.total_memory_bytes !== "number") return "未探测";
        return `${(g.available_memory_bytes / 1024 ** 3).toFixed(1)} / ${(g.total_memory_bytes / 1024 ** 3).toFixed(0)} GiB`;
      })()
    : "未读取";
  $: gpuLabel = gpuResourceStatus?.status === "reserved"
    ? `占用 · ${gpuResourceStatus.lease?.owner_kind ?? "task"}`
    : gpuResourceStatus?.status === "idle"
      ? "空闲（显存未测）"
      : "未知 · 不超卖";
  $: queueLadder = (() => {
    const c = queueSnapshot?.counts;
    const peak = Math.max(1, c ? Math.max(c.queued, c.running, c.waiting_approval, c.failed, c.succeeded) : 1);
    return [
      { label: "排队", value: c?.queued ?? 0, tone: "" },
      { label: "执行", value: c?.running ?? 0, tone: "is-cyan" },
      { label: "待批", value: c?.waiting_approval ?? 0, tone: "" },
      { label: "失败", value: c?.failed ?? 0, tone: "is-dim" },
    ].map((row) => ({ ...row, pct: Math.min(100, Math.round((row.value / peak) * 100)) }));
  })();

  $: connectionStatusKey = (mobileCompanion ? mobileCompanionConnected : connected && !stale) ? "online" : (stale || refreshBusy) ? "stale" : "offline";
  $: connectionLabel = mobileCompanion ? (mobileCompanionConnected ? "神奇的按钮 · 已连接" : "手机端 · 未配对") : connected ? "本地核心 · 在线" : stale ? "连接中断 · 数据已过期" : refreshBusy ? "本地核心 · 连接中" : "本地核心 · 待连接";
  $: connectionBadge = mobileCompanion ? (mobileCompanionConnected ? "SECURE" : "UNPAIRED") : connected ? "LIVE" : stale ? "STALE" : refreshBusy ? "BOOTING" : "STANDBY";
  $: updatedLabel = updatedAt ? `更新于 ${new Date(updatedAt).toLocaleTimeString()}` : "尚无实时数据";

  function applySnapshot(snapshot: Snapshot): void {
    agents = snapshot.agents;
    agentOrgChart = snapshot.orgChart;
    registryConfigured = snapshot.registryConfigured;
    events = snapshot.events;
    updatedAt = snapshot.updatedAt;
    queueSnapshot = snapshot.queue;
    workers = snapshot.workers;
    workflowRuns = snapshot.workflowRuns;
  }

  function setConnection(isConnected: boolean, isStale = false, detail = ""): void {
    connected = isConnected;
    stale = isStale;
    message = detail;
  }

  function handleMobileClientChange(next: CompanionRemoteClient | null): void {
    mobileCompanionClient = next;
  }

  function handleMobileConnectionChange(isConnected: boolean): void {
    mobileCompanionConnected = isConnected;
    message = isConnected ? "璇玑 Companion 已建立安全只读连接。" : "璇玑 Companion 尚未配对。";
  }

  async function refresh(): Promise<void> {
    if (inFlight) return;
    inFlight = true;
    refreshBusy = true;
    try {
      let lastError: unknown = null;
      for (let attempt = 0; attempt < 3; attempt += 1) {
        try {
          if (!client) {
            const conn = await resolveDesktopConnection();
            connectionBaseUrl = conn.baseUrl;
            connectionToken = conn.token;
            client = createApiClient(conn);
          }
          const [health, agentResponse, overview, feedbackResponse, improvementResponse, selfImprovementResponse, inspirationResponse, artifactResponse, productResponse, engineResponse, videoAttemptResponse, videoApprovalResponse, gpuResourceResponse, daemonResponse, recipesResponse, jobsResponse, celestialResponse, prometheusResponse, graphResponse, galaxyResponse, mempalaceResponse, contextualReviewResponse, systemDashboardResponse, fasconStatusRes, commanderStatusRes, rustSkillsRes, autoresearchRes] = await Promise.all([
            client.health(),
            client.agents().catch(() => ({ agents: [], org_chart: null, registry_configured: false })),
            client.overview().catch(() => ({ recent_events: [], queue: null, workers: [], workflow_runs: [] })),
            client.feedback(20).catch(() => ({ feedback: [] })),
            client.improvements().catch(() => ({ proposals: [] })),
            client.selfImprovement().catch(() => null),
            client.inspirations(50).catch(() => ({ inspirations: [] })),
            client.artifacts(50).catch(() => ({ artifacts: [] })),
            client.products(50).catch(() => null),
            client.videoEngines().catch(() => null),
            client.videoAttempts().catch(() => null),
            client.videoApprovalRequests(30).catch(() => null),
            client.gpuResources().catch(() => null),
            client.daemonStatus().catch(() => null),
            client.pipelineRecipes().catch(() => null),
            client.pipelineJobs(30).catch(() => null),
            client.celestialCatalog().catch(() => null),
            client.prometheusCore().catch(() => null),
            client.knowledgeGraph({ limit: 160, nodeType: graphNodeTypeFilter, q: graphSearchQuery }).catch(() => null),
            client.galaxy().catch(() => null),
            client.mempalaceStatus().catch(() => null),
            client.contextualInquiryReviews(100).catch(() => null),
            client.systemDashboard().catch(() => null),
            client.fasconStatus().catch(() => null),
            client.commanderStatus().catch(() => null),
            client.commanderRustSkills().catch(() => null),
            client.commanderAutoresearch().catch(() => null),
          ]);
          if (!health) throw new Error("本地健康探针未响应");
          lastSnapshot = {
            agents: Array.isArray(agentResponse.agents) ? agentResponse.agents : [],
            orgChart: agentResponse.org_chart ?? null,
            registryConfigured: Boolean(agentResponse.registry_configured),
            events: Array.isArray(overview.recent_events) ? overview.recent_events : [],
            updatedAt: Date.now(),
            queue: overview.queue ?? null,
            workers: Array.isArray(overview.workers) ? overview.workers : [],
            workflowRuns: Array.isArray(overview.workflow_runs) ? overview.workflow_runs : [],
          };
          applySnapshot(lastSnapshot);
          feedbackRows = Array.isArray(feedbackResponse.feedback) ? feedbackResponse.feedback : [];
          proposals = Array.isArray(improvementResponse.proposals) ? improvementResponse.proposals : [];
          selfImprovementStatus = selfImprovementResponse;
          if (mempalaceResponse) mempalaceStatus = mempalaceResponse;
          if (systemDashboardResponse) systemDashboard = systemDashboardResponse;
          if (fasconStatusRes) fasconStatus = fasconStatusRes;
          if (commanderStatusRes?.status) commanderStatusSnapshot = commanderStatusRes.status;
          if (rustSkillsRes?.rust_skill_core) rustSkillCoreSnapshot = rustSkillsRes.rust_skill_core;
          else if (commanderStatusRes?.status?.rust_skill_core) rustSkillCoreSnapshot = commanderStatusRes.status.rust_skill_core;
          if (autoresearchRes?.experiments) autoresearchExperiments = autoresearchRes.experiments;
          if (contextualReviewResponse) {
            contextualReviewTickets = Array.isArray(contextualReviewResponse.reviews) ? contextualReviewResponse.reviews : [];
          }
          inspirations = Array.isArray(inspirationResponse.inspirations) ? inspirationResponse.inspirations : [];
          artifacts = Array.isArray(artifactResponse.artifacts) ? artifactResponse.artifacts : [];
          products = Array.isArray(productResponse?.products) ? productResponse.products : [];
          videoAttemptSummary = videoAttemptResponse;
          videoApprovalRequests = Array.isArray(videoApprovalResponse?.approval_requests) ? videoApprovalResponse.approval_requests : [];
          videoEngineStatus = engineResponse;
          gpuResourceStatus = gpuResourceResponse;
          daemonStatus = daemonResponse;
          if (celestialResponse) celestialCatalog = celestialResponse;
          if (prometheusResponse) prometheusCore = prometheusResponse;
          if (graphResponse) knowledgeGraph = graphResponse;
          if (galaxyResponse) galaxySnapshot = galaxyResponse;
          if (recipesResponse?.recipes) {
            pipelineRecipes = recipesResponse.recipes;
            if (!pipelineRecipes.some((item) => item.id === selectedRecipe) && pipelineRecipes.length) {
              selectedRecipe = pipelineRecipes[0].id;
            }
          }
          if (jobsResponse?.jobs) pipelineJobs = jobsResponse.jobs;
          setConnection(true, false, "");
          return;
        } catch (error) {
          lastError = error;
          // A restarted Python API gets a new ephemeral port and Bearer token.
          // Drop the stale client so the next attempt asks Rust IPC for fresh credentials.
          client = null;
          if (attempt < 2) {
            await new Promise((resolve) => window.setTimeout(resolve, 500 * (attempt + 1)));
          }
        }
      }
      throw lastError instanceof Error ? lastError : new Error("本地 API 连接失败");
    } catch (error) {
      const detail = error instanceof Error ? error.message : "未知连接错误";
      if (lastSnapshot) {
        applySnapshot(lastSnapshot);
        setConnection(false, true, `无法刷新实时数据：${detail}。当前显示的是上次成功读取的数据。`);
      } else {
        agents = [];
        events = [];
        setConnection(false, false, `连接失败：${detail}`);
      }
    } finally {
      inFlight = false;
      refreshBusy = false;
    }
  }
  function stopPolling(): void {
    if (pollHandle !== null) {
      clearInterval(pollHandle);
      pollHandle = null;
    }
  }

  async function runEventStream(signal: AbortSignal): Promise<void> {
    let cursor = "";
    while (!signal.aborted) {
      if (!client) {
        try {
          client = createApiClient(await resolveDesktopConnection());
        } catch {
          await new Promise((resolve) => setTimeout(resolve, 1000));
          continue;
        }
      }
      try {
        cursor = await client.streamEvents({
          lastEventId: cursor,
          signal,
          onEvent: (event) => {
            const item: MuseEvent = { ...event, summary: `${event.category}.${event.event}` };
            events = [item, ...events.filter((existing) => existing.id !== item.id)].slice(0, 20);
            if (lastSnapshot) lastSnapshot = { ...lastSnapshot, events };
            updatedAt = Date.now();
          },
        });
      } catch {
        if (signal.aborted) break;
        // Force the next loop to reacquire the current port/token via Rust IPC.
        client = null;
        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
    }
  }
  onMount(() => {
    installGlobalAtelierSaveInterceptor();
    const warmCoreViews = () => {
      prefetchLazyView("studio");
      prefetchLazyView("money");
    };
    const w = window as unknown as { requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number };
    if (typeof w.requestIdleCallback === "function") {
      w.requestIdleCallback(warmCoreViews, { timeout: 2500 });
    } else {
      window.setTimeout(warmCoreViews, 1500);
    }
    let disposed = false;
    const localConfig = (window as Window & { __MUSE_LOCAL_CONNECTION__?: { pairingCode?: string | null; lanUrls?: string[] } }).__MUSE_LOCAL_CONNECTION__;
    pairingCode = localConfig?.pairingCode ?? "";
    lanUrls = Array.isArray(localConfig?.lanUrls) ? localConfig.lanUrls : [];

    eventStreamController = new AbortController();
    window.addEventListener("keydown", handleGlobalKeydown);
    tickClock();
    const clockHandle = window.setInterval(tickClock, 1000);
    void (async () => {
      const invokeMobile = (window as Window & {
        __TAURI__?: { core?: { invoke?: (command: string) => Promise<unknown> } };
      }).__TAURI__?.core?.invoke;
      mobileCompanion = invokeMobile
        ? await invokeMobile("is_mobile_companion").then((value) => value === true).catch(() => false)
        : false;
      if (disposed) return;
      if (mobileCompanion) {
        setView("companion");
        setConnection(false, false, "璇玑 Companion 尚未配对。请使用 HTTPS Host 地址发起设备配对。");
        return;
      }
      void refresh();
      if (eventStreamController) void runEventStream(eventStreamController.signal);
      pollHandle = window.setInterval(() => { if (!document.hidden) void refresh(); }, POLL_INTERVAL_MS);
    })();
    return () => {
      disposed = true;
      window.removeEventListener("keydown", handleGlobalKeydown);
      window.clearInterval(clockHandle);
      stopPolling();
      eventStreamController?.abort();
      eventStreamController = null;
    };
  });
</script>
<svelte:head>
  <title>璇玑</title>
  <meta name="description" content="神奇的按钮：直出日常刚需、解压回血、社交文案与副业变现" />
</svelte:head>

<div class="app">
<header class="titlebar">
  <div class="tb-brand">
    <svg class="tb-mark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2" aria-hidden="true">
      <circle cx="12" cy="12" r="9.2" opacity="0.34" />
      <circle cx="12" cy="12" r="5.6" opacity="0.6" />
      <path d="M12 2.8v18.4M2.8 12h18.4" opacity="0.22" />
      <path d="M12 6.6c2.4 0 4.3 2.4 4.3 5.4S14.4 17.4 12 17.4 7.7 15 7.7 12s1.9-5.4 4.3-5.4z" />
    </svg>
    <div class="tb-word">
      <b>璇玑</b>
      <span>COMMAND CENTER</span>
    </div>
  </div>

  <div class="tb-mid">
    <span class={`chip ${connected && !stale ? "is-live" : (stale || refreshBusy) ? "is-stale" : "is-quiet"}`}>
      <i class="dot" aria-hidden="true"></i>
      {mobileCompanion ? (connected ? "已连接" : "未配对") : connected && !stale ? "已就绪 · 打开即用" : stale ? "正在同步..." : refreshBusy ? "正在连接..." : "待机中"}
    </span>
  </div>

  <div class="tb-right">
    <div class="tb-clock" aria-live="off">
      <b>{clockLabel || "--:--:--"}</b>
      <span>{dateLabel || "本地时间"}</span>
    </div>
    <div class="tb-tools">
      <button class="btn is-sm is-ghost" type="button" onclick={openCommandPalette} aria-keyshortcuts="Control+K Meta+K" title="快速搜索功能 Ctrl K">
        <Icon name="search" size={13} /><span>搜索</span>
      </button>
      <button class="btn is-sm is-ghost" type="button" onclick={openGuide} title="30秒新手指南">新手说明</button>
      <button class="btn is-sm" type="button" onclick={refresh} disabled={refreshBusy}>
        <Icon name="refresh" size={13} />{refreshBusy ? "刷新中" : "刷新"}
      </button>
    </div>
    <WindowChrome title="璇玑" />
  </div>
</header>

{#if guideOpen}
  <div class="guide-backdrop" role="presentation" onclick={(event) => { if (event.target === event.currentTarget) closeGuide(); }}>
    <dialog open class="guide-dialog" aria-labelledby="guide-title" aria-describedby="guide-purpose">
      <header class="guide-header">
        <div><small>神奇的按钮 / 使用说明</small><h2 id="guide-title">一分钟上手神奇的按钮</h2><p>每一页都告诉你这个模块做什么、怎么操作，以及当前真实能力边界。</p></div>
        <button type="button" class="command-close" onclick={closeGuide} aria-label="关闭使用指南">关闭</button>
      </header>
      <svg class="svg-bar-guide" viewBox="0 0 100 5" preserveAspectRatio="none" aria-label="指南进度">
        <rect class="svg-bar-guide-fill" x="0" y="0" width={guideProgress.percent} height="5" />
      </svg>
      <div class="guide-step-count">第 {guideProgress.current} / {guideProgress.total} 步 <span>{guideStep.availability}</span></div>
      <div class="guide-visual" aria-hidden="true">
        <div class="guide-orbit"><span>✧</span></div>
        <div class="guide-flow"><b>输入</b><i></i><b>处理</b><i></i><b>成果</b></div>
      </div>
      <article class="guide-copy">
        <h3>{guideStep.title}</h3>
        <p id="guide-purpose">{guideStep.purpose}</p>
        <div><b>你要怎样使用</b><p>{guideStep.howToUse}</p></div>
        <div><b>你会得到什么</b><p>{guideStep.result}</p></div>
        <aside><b>当前能力边界</b><p>{guideStep.boundary}</p></aside>
      </article>
      <footer class="guide-actions">
        <button type="button" class="radar-scan" onclick={() => moveGuide(-1)} disabled={guideIndex === 0}>上一步</button>
        <button type="button" class="feedback-submit" onclick={visitGuideTarget}>{guideStep.action}</button>
        {#if guideIndex < USER_GUIDE_STEPS.length - 1}
          <button type="button" class="feedback-submit" onclick={() => moveGuide(1)}>下一步</button>
        {:else}
          <button type="button" class="feedback-submit" onclick={closeGuide}>完成指南</button>
        {/if}
      </footer>
    </dialog>
  </div>
{/if}

{#if commandPaletteOpen}
  <div class="command-backdrop" role="presentation" onclick={(event) => { if (event.target === event.currentTarget) closeCommandPalette(); }}>
    <div class="command-dialog" role="dialog" aria-modal="true" aria-labelledby="command-title" tabindex="-1">
      <div class="command-title-row">        <div><small>神奇的按钮 / 快速跳转</small><h2 id="command-title">你现在要去哪里？</h2></div>
        <button type="button" class="command-close" onclick={closeCommandPalette} aria-label="关闭快速跳转">Esc</button>
      </div>
      <input bind:this={commandInput} bind:value={commandQuery} class="command-search" type="search" placeholder="搜索星环、八卦、星图、Agent、普罗米修斯、视频、任务…" aria-label="搜索功能" />
      <div class="command-results" role="listbox" aria-label="可跳转功能">
        {#each filteredCommands as command (command.id)}
          <a
            class="command-result"
            href={command.target}
            role="option"
            aria-selected="false"
            onclick={(e) => { e.preventDefault(); closeCommandPalette(); jumpToAnchor(command.target); }}
          >
            <span class="command-result-glyph">◇</span>
            <span><b>{command.label}</b><small>{command.description}</small></span>
            <kbd>↵</kbd>
          </a>
        {:else}
          <p class="command-empty">没有找到匹配功能。试试「星环」「八卦」「星图」「视频」或「任务」。</p>
        {/each}
      </div>
      <footer><span><kbd>Ctrl K</kbd> 或 <kbd>/</kbd> 打开</span><span><kbd>Esc</kbd> 关闭</span></footer>
    </div>
  </div>{/if}

<div class="body" class:is-telemetry-closed={!telemetryOpen}>
<nav class="rail" aria-label="主导航">
  {#each primaryRailViews as item (item.key)}
    <button
      class="rail-item"
      type="button"
      aria-current={view === item.key ? "page" : undefined}
      title={CORE_PILLAR_KEYS.includes(item.key) && !mobileCompanion ? `${item.hint}（Alt+${CORE_PILLAR_KEYS.indexOf(item.key) + 1}）` : item.hint}
      onmouseenter={() => prefetchLazyView(item.key)}
            onfocus={() => prefetchLazyView(item.key)}
            onclick={() => setView(item.key)}
    >
      <Icon name={item.icon} size={19} />
      <span>{item.label}</span>
      {#if item.key === "tasks" && pendingAttention > 0}<i aria-hidden="true"></i>{/if}
    </button>
  {/each}

  {#if activeSecondaryView}
    <div class="rail-sep" aria-hidden="true"></div>
    <button
      class="rail-item"
      type="button"
      aria-current="page"
      title={activeSecondaryView.hint}
      onmouseenter={() => prefetchLazyView(activeSecondaryView.key)}
            onfocus={() => prefetchLazyView(activeSecondaryView.key)}
            onclick={() => setView(activeSecondaryView.key)}
    >
      <Icon name={activeSecondaryView.icon} size={19} />
      <span>{activeSecondaryView.label.slice(0, 4)}</span>
    </button>
  {/if}

  {#if secondaryRailViews.length > 0}
    <div class="rail-sep" aria-hidden="true"></div>
    <button
      class="rail-item"
      type="button"
      aria-expanded={moreModulesOpen}
      title="打开全部专业工作台与实验舱"
      onclick={() => (moreModulesOpen = !moreModulesOpen)}
    >
      <Icon name="agents" size={18} />
      <span>更多</span>
      {#if (selfImprovementStatus && selfImprovementStatus.pending_human_review > 0) || contextualReviewTickets.length > 0}
        <i aria-hidden="true"></i>
      {/if}
    </button>
  {/if}

  <div class="rail-foot">
    <b>璇</b>
    <small>LOCAL<br />FIRST</small>
  </div>
</nav>

{#if moreModulesOpen}
  <div
    class="more-drawer-backdrop"
    role="presentation"
    onclick={(e) => {
      if (e.target === e.currentTarget) moreModulesOpen = false;
    }}
  >
    <aside class="more-drawer" aria-label="专业工作台目录">
      <div class="more-drawer-head">
        <div>
          <b>专业工作台与专席</b>
          <small>主栏仅保留五大高频核心能力，其余专席收纳于此，按需即达</small>
        </div>
        <button type="button" class="btn is-sm is-ghost" onclick={() => (moreModulesOpen = false)}>关闭</button>
      </div>

      <div class="more-drawer-group">
        <h4>认知、记忆与自进化</h4>
        <div class="more-drawer-grid">
          {#each secondaryRailViews.filter((v) => v.group === "cognition") as item (item.key)}
            <button
              type="button"
              class="more-card"
              class:is-active={view === item.key}
              onmouseenter={() => prefetchLazyView(item.key)}
            onfocus={() => prefetchLazyView(item.key)}
            onclick={() => setView(item.key)}
            >
              <b>{item.label}</b>
              <small>{item.hint}</small>
            </button>
          {/each}
        </div>
      </div>

      <div class="more-drawer-group">
        <h4>工程运行时与安全审计</h4>
        <div class="more-drawer-grid">
          {#each secondaryRailViews.filter((v) => v.group === "ops") as item (item.key)}
            <button
              type="button"
              class="more-card"
              class:is-active={view === item.key}
              onmouseenter={() => prefetchLazyView(item.key)}
            onfocus={() => prefetchLazyView(item.key)}
            onclick={() => setView(item.key)}
            >
              <b>{item.label}</b>
              <small>{item.hint}</small>
            </button>
          {/each}
        </div>
      </div>

      <div class="more-drawer-group">
        <h4>垂类专席与独立实验舱</h4>
        <div class="more-drawer-grid">
          {#each secondaryRailViews.filter((v) => v.group === "special") as item (item.key)}
            <button
              type="button"
              class="more-card"
              class:is-active={view === item.key}
              onmouseenter={() => prefetchLazyView(item.key)}
            onfocus={() => prefetchLazyView(item.key)}
            onclick={() => setView(item.key)}
            >
              <b>{item.label}</b>
              <small>{item.hint}</small>
            </button>
          {/each}
          <a class="more-card" href="./video-factory.html"><b>电影级视频独立舱</b><small>独立全屏成片流水线</small></a>
          <a class="more-card" href="./unit-economics.html"><b>单位经济模拟器</b><small>报价拆解与盈亏试算</small></a>
          <a class="more-card" href="./review-desk.html"><b>签名审查台</b><small>待人工复核与加密回执</small></a>
          <a class="more-card" href="./os.html"><b>Super Agent OS</b><small>全屏多任务控制台</small></a>
        </div>
      </div>
    </aside>
  </div>
{/if}

<main class="stage" id="overview">
  <div class="stage-inner">
    {#if message}
      <div class={`notice ${connected && !stale ? "is-ok" : "is-bad"}`} role="status" use:xuanjiSpringMount={{ y: -6, scale: 0.99 }}>
        <Icon name={connected && !stale ? "shield" : "leave"} size={14} />
        <span>{message}</span>
      </div>
    {/if}

    {#key view}
    <div class="xj-stage-view" use:xuanjiViewEnter>
    {#if view === "overview" || view === "life"}
      <OverviewView
        {client}
        baseUrl={connectionBaseUrl}
        token={connectionToken}
        {connected}
        {stale}
        {agents}
        {galaxySnapshot}
        {queueSnapshot}
        {prometheusCore}
        {gpuResourceStatus}
        {selfImprovementStatus}
        {products}
        {mempalaceStatus}
        {events}
        {pairingCode}
        {lanUrls}
        {quickLaunchRequest}
        lifeMode={view === "life"}
        onNavigate={setView}
        onRefresh={refresh}
      />
    {/if}

    {#if view === "immortal"}
      {#if lazyViewCache.immortal}
        <svelte:component this={lazyViewCache.immortal} baseUrl={connectionBaseUrl} token={connectionToken} {connected} onNavigate={setView} onLaunchOneClick={launchOneClickLine} />
      {:else}
        {#await ensureLazyView("immortal")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} baseUrl={connectionBaseUrl} token={connectionToken} {connected} onNavigate={setView} onLaunchOneClick={launchOneClickLine} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "soul"}
      {#if lazyViewCache.soul}
        <svelte:component this={lazyViewCache.soul} baseUrl={connectionBaseUrl} token={connectionToken} {connected} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("soul")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} baseUrl={connectionBaseUrl} token={connectionToken} {connected} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "studio"}
      {#if lazyViewCache.studio}
        <svelte:component this={lazyViewCache.studio} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {products} {videoEngineStatus} {gpuResourceStatus} {videoAttemptSummary} {videoApprovalRequests} {quickLaunchRequest} onLaunchOneClick={launchOneClickLine} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("studio")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {products} {videoEngineStatus} {gpuResourceStatus} {videoAttemptSummary} {videoApprovalRequests} {quickLaunchRequest} onLaunchOneClick={launchOneClickLine} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "money"}
      {#if lazyViewCache.money}
        <svelte:component this={lazyViewCache.money} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {products} {artifacts} onNavigate={setView} onLaunchOneClick={launchOneClickLine} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("money")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {products} {artifacts} onNavigate={setView} onLaunchOneClick={launchOneClickLine} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "cantocast"}
      {#if lazyViewCache.cantocast}
        <svelte:component this={lazyViewCache.cantocast} />
      {:else}
        {#await ensureLazyView("cantocast")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "fusion"}
      {#if lazyViewCache.fusion}
        <svelte:component this={lazyViewCache.fusion} {client} {connected} />
      {:else}
        {#await ensureLazyView("fusion")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "system"}
      {#if lazyViewCache.system}
        <svelte:component this={lazyViewCache.system} {systemDashboard} rustSkillCore={rustSkillCoreSnapshot} {fasconStatus} {client} onRefreshFascon={refreshFasconStatus} {connected} {agents} {workers} {queueSnapshot} {mempalaceStatus} {daemonStatus} {gpuResourceStatus} {selfImprovementStatus} />
      {:else}
        {#await ensureLazyView("system")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {systemDashboard} rustSkillCore={rustSkillCoreSnapshot} {fasconStatus} {client} onRefreshFascon={refreshFasconStatus} {connected} {agents} {workers} {queueSnapshot} {mempalaceStatus} {daemonStatus} {gpuResourceStatus} {selfImprovementStatus} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "companion"}
      <header class="view-head">
        <div>
          <h1>跨端<em>设备安全</em></h1>
          <p>Host 本机设备信任中心。配对审批与凭据撤销留在 璇玑 Host；移动端不会获得桌面 Bearer，也不会绕过唯一 Commander。</p>
        </div>
        <div class="view-head-meta"><span class="chip is-quiet">{mobileCompanion ? "HTTPS · DEVICE HMAC · READ-ONLY" : "LOOPBACK · BEARER · READ-ONLY DEVICE SCOPE"}</span></div>
      </header>
      {#if mobileCompanion}
        <section class="card"><MobileCompanionPanel client={mobileCompanionClient} onClientChange={handleMobileClientChange} onConnectionChange={handleMobileConnectionChange} /></section>
      {:else}
        <section class="card"><CompanionPanel {client} connected={connected && !stale} /></section>
      {/if}
    {/if}

    {#if view === "runtime"}
      {#if lazyViewCache.runtime}
        <svelte:component this={lazyViewCache.runtime} {client} {connected} {daemonStatus} {pipelineRecipes} bind:pipelineJobs bind:selectedRecipe onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("runtime")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} {daemonStatus} {pipelineRecipes} bind:pipelineJobs bind:selectedRecipe onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "memory"}
      {#if lazyViewCache.memory}
        <svelte:component this={lazyViewCache.memory} {client} {connected} {mempalaceStatus} {inspirations} {artifacts} {pairingCode} {lanUrls} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("memory")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} {mempalaceStatus} {inspirations} {artifacts} {pairingCode} {lanUrls} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}


    {#if view === "knowledge"}
      {#if lazyViewCache.knowledge}
        <svelte:component this={lazyViewCache.knowledge} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {knowledgeGraph} {celestialCatalog} {presetLowerBits} {quickLaunchRequest} onLaunchOneClick={launchOneClickLine} onQueryGraph={queryKnowledgeGraph} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("knowledge")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} baseUrl={connectionBaseUrl} token={connectionToken} {connected} {knowledgeGraph} {celestialCatalog} {presetLowerBits} {quickLaunchRequest} onLaunchOneClick={launchOneClickLine} onQueryGraph={queryKnowledgeGraph} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "agents"}
      {#if lazyViewCache.agents}
        <svelte:component this={lazyViewCache.agents} {client} {connected} {agents} {registryConfigured} {agentOrgChart} {galaxySnapshot} />
      {:else}
        {#await ensureLazyView("agents")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} {agents} {registryConfigured} {agentOrgChart} {galaxySnapshot} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "tasks"}
      {#if lazyViewCache.tasks}
        <svelte:component this={lazyViewCache.tasks} {queueSnapshot} {workflowRuns} {commanderStatusSnapshot} {workers} {connected} />
      {:else}
        {#await ensureLazyView("tasks")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {queueSnapshot} {workflowRuns} {commanderStatusSnapshot} {workers} {connected} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "evolve"}
      {#if lazyViewCache.evolve}
        <svelte:component this={lazyViewCache.evolve} {client} {connected} {products} {autoresearchExperiments} {selfImprovementStatus} {feedbackRows} {proposals} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("evolve")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} {products} {autoresearchExperiments} {selfImprovementStatus} {feedbackRows} {proposals} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}

    {#if view === "runtime"}
      <section class="card" id="events">
        <div class="card-h">
          <div><h2>星轨<em>事件</em></h2><p>SSE 实时推送；断线自动重连。</p></div>
          <span class="chip is-quiet">{events.length} 条</span>
        </div>
        {#if events.length === 0}
          <div class="empty"><b>暂无事件</b><span>后端产生事件后会显示在这里。</span></div>
        {:else}
          <div class="rows">
            {#each events.slice(0, 24) as event, index}
              <div class="row event-row" data-event-index={index}>
                <span><b>{eventTitle(event)}</b><small>{eventSource(event) || "本地运行时"}</small></span>
                <span class="row-meta">{eventTime(event)}</span>
              </div>
            {/each}
          </div>
        {/if}
      </section>
    {/if}

    {#if view === "reviews"}
      {#if lazyViewCache.reviews}
        <svelte:component this={lazyViewCache.reviews} {client} {connected} {refreshBusy} {contextualReviewTickets} onRefresh={refresh} />
      {:else}
        {#await ensureLazyView("reviews")}
          <div class="view-lazy-shell" role="status" aria-live="polite"><span class="view-lazy-dot"></span><span>正在展开视图…</span></div>
        {:then mod}
          <svelte:component this={mod.default} {client} {connected} {refreshBusy} {contextualReviewTickets} onRefresh={refresh} />
        {:catch}
          <div class="view-lazy-shell is-error">视图加载失败，请刷新重试。</div>
        {/await}
      {/if}
    {/if}
    </div>
    {/key}

    <footer class="stage-foot">
      <span>璇玑 · LOCAL-FIRST SUPER AGENT COMMAND CENTER</span>
      <span>所有状态来自本地 API；玄学推演仅作启发假设，绝不冒充事实证据。</span>
    </footer>
  </div>
</main>

{#if telemetryOpen}
<aside class="telemetry" aria-label="系统遥测" use:xuanjiStaggerChildren={":scope > .tele-card"}>
  <div class="tele-head"><b>系统遥测</b><span><span class="xj-agent-dot" aria-hidden="true"></span>LIVE · 5s</span></div>

  <div class="tele-card">
    <div class="kv">
      <div class="kv-row"><span>核心</span><b class={connected && !stale ? "is-live" : "is-warn"}>{connectionBadge}</b></div>
      <div class="kv-row"><span>更新时间</span><b class="is-dim">{updatedLabel}</b></div>
      <div class="kv-row"><span>网关</span><b class="is-dim">{mobileCompanion ? "等待安全配对" : "127.0.0.1 · Bearer"}</b></div>
    </div>
  </div>

  <div class="tele-card">
    <div class="sect"><b>队列</b><span>QUEUE</span></div>
    <div class="ladder">
      {#each queueLadder as row (row.label)}
        <div class="ladder-row">
          <b>{row.label}</b>
          <span class="meter {row.tone}">
            <svg viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true"><rect x="0" y="0" width={row.pct} height="6" /></svg>
          </span>
          <i class="xj-numflow"><NumberFlow value={row.value} /></i>
        </div>
      {/each}
    </div>
  </div>

  <div class="tele-card">
    <div class="sect"><b>资源护栏</b><span>GOVERNOR</span></div>
    <div class="kv">
      <div class="kv-row"><span>逻辑核</span><b>{prometheusCore?.resource_governor.logical_cpu_count ?? "—"}</b></div>
      <div class="kv-row"><span>安全并发</span><b class="is-gold">{prometheusCore?.resource_governor.recommended_workers ?? "—"} / {prometheusCore?.resource_governor.maximum_workers ?? "—"}</b></div>
      <div class="kv-row"><span>可用内存</span><b>{ramLabel}</b></div>
      <div class="kv-row"><span>GPU 显存</span><b class={gpuResourceStatus?.status === "reserved" ? "is-warn" : "is-dim"}>{gpuLabel}</b></div>
    </div>
  </div>

  <div class="tele-card">
    <div class="sect"><b>知识</b><span>WIKI</span></div>
    <div class="kv">
      <div class="kv-row"><span>星体</span><b class="xj-numflow"><NumberFlow value={prometheusCore?.stages.discovery.knowledge_nodes_total ?? 0} /></b></div>
      <div class="kv-row"><span>连边</span><b class="xj-numflow"><NumberFlow value={prometheusCore?.stages.synthesis.knowledge_edges_total ?? 0} /></b></div>
      <div class="kv-row"><span>候选证据</span><b class="xj-numflow"><NumberFlow value={prometheusCore?.stages.discovery.claim_evidence_count ?? 0} /></b></div>
      <div class="kv-row"><span>已收入库</span><b class="is-dim xj-numflow"><NumberFlow value={prometheusCore?.stages.transmission.user_track_memories_count ?? 0} /> / <NumberFlow value={prometheusCore?.stages.transmission.agent_track_memories_count ?? 0} /></b></div>
    </div>
  </div>

  <div class="tele-card">
    <div class="sect"><b>最新动态</b><span>STREAM</span></div>
    {#if events.length}
      <div class="rows">
        {#each events.slice(0, 5) as event, index (event.id ?? index)}
          <div class="tele-event">
            <i aria-hidden="true"></i>
            <span><b>{eventTitle(event)}</b><small>{eventTime(event)}</small></span>
          </div>
        {/each}
      </div>
    {:else}
      <p class="side-copy">暂无事件。</p>
    {/if}
  </div>
</aside>
{/if}
</div>

<nav class="dock" aria-label="快捷指令坞">
  <button type="button" class="dock-item is-key" class:is-active={commandPaletteOpen} onclick={openCommandPalette}>
    <Icon name="search" size={18} /><span>搜索</span>
  </button>
  <button type="button" class="dock-item" class:is-active={view === "knowledge"} onmouseenter={() => prefetchLazyView("knowledge")} onfocus={() => prefetchLazyView("knowledge")} onclick={() => setView("knowledge")}>
    <Icon name="knowledge" size={18} /><span>深研</span>
  </button>
  <div class="dock-key">
    <button type="button" onclick={() => setView("overview")} aria-label="回到主工作台">
      <Icon name="core" size={21} />
    </button>
  </div>
  <button type="button" class="dock-item" class:is-active={view === "studio"} onmouseenter={() => prefetchLazyView("studio")} onfocus={() => prefetchLazyView("studio")} onclick={() => setView("studio")}>
    <Icon name="studio" size={18} /><span>视频</span>
  </button>
  <button type="button" class="dock-item" class:is-active={view === "money"} onmouseenter={() => prefetchLazyView("money")} onfocus={() => prefetchLazyView("money")} onclick={() => setView("money")}>
    <Icon name="core" size={18} /><span>创富</span>
  </button>
  {#if secondaryRailViews.length > 0}
    <button
      type="button"
      class="dock-item is-mobile-more"
      class:is-active={moreModulesOpen || activeSecondaryView !== null}
      onclick={() => (moreModulesOpen = !moreModulesOpen)}
    >
      <Icon name="agents" size={18} /><span>更多</span>
    </button>
  {/if}
</nav>
</div>

{#if globalWuyinPlaying}
  <aside class="wuyin-float-pill xj-liquid-surface" aria-label="五音药乐正在流淌" use:xuanjiSpringMount={{ y: 16, scale: 0.94 }}>
    <span class="wfp-dot" aria-hidden="true"></span>
    <span class="wfp-title">{globalWuyinRx.char}音 · {globalWuyinRx.effect}</span>
    <button type="button" class="wfp-btn" onclick={() => strikeSingingBowl(globalWuyinRx.baseHz, 0.2)}>叩钵</button>
    <button type="button" class="wfp-btn wfp-stop" onclick={() => stopWuyinBgm()}>暂歇</button>
  </aside>
{/if}

{#if saveToast.visible}
  <aside class="xj-save-toast xj-liquid-surface" role="status" aria-live="polite" use:xuanjiSpringMount={{ y: 16, scale: 0.95 }}>
    <div class="xj-save-copy">
      <strong>已存作品匣</strong>
      <span title={saveToast.savedPath}>{saveToast.filename}</span>
    </div>
    <button type="button" class="xj-save-btn primary" onclick={() => openAtelierFile(saveToast.savedPath)}>打开</button>
    <button type="button" class="xj-save-btn" onclick={() => openAtelierWorksFolder()}>作品匣</button>
    <button type="button" class="xj-save-close" onclick={dismissAtelierSaveToast} aria-label="关闭">✕</button>
  </aside>
{/if}

<style>
  /* shell-scoped layout details that belong to this view only */

  .ladder {
    display: grid;
    gap: 2px;
  }

  .ladder-row {
    display: grid;
    grid-template-columns: 46px minmax(0, 1fr) 52px;
    align-items: center;
    gap: 9px;
    padding: 4px 0;
    font-size: 10.5px;
    color: var(--ivory-dim);
  }

  .ladder-row b {
    font-weight: 400;
    color: var(--muted);
  }

  .ladder-row i {
    font: 500 10.5px var(--font-data);
    font-style: normal;
    color: var(--ivory);
    text-align: right;
    font-variant-numeric: tabular-nums;
  }

  .event-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: baseline;
  }

  .tele-card {
    padding: 12px 13px;
    border: 1px solid var(--hair-soft);
    border-radius: var(--r-md);
    background: #0a0d14;
  }

  .tele-card .sect {
    margin: 0 0 8px;
    letter-spacing: 0.04em;
  }

  .tele-card .sect::after {
    display: none;
  }

  .tele-event {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    padding: 5px 0;
    border-bottom: 1px dashed rgba(33, 39, 52, 0.8);
  }

  .tele-event:last-child {
    border-bottom: 0;
  }

  .tele-event i {
    width: 5px;
    height: 5px;
    margin-top: 5px;
    flex: none;
    border-radius: 50%;
    background: var(--gold);
    box-shadow: 0 0 7px rgba(200, 162, 74, 0.6);
  }

  .tele-event b {
    display: -webkit-box;
    display: block;
    font-size: 10.5px;
    font-weight: 400;
    line-height: 1.5;
    color: var(--ivory-2);
    overflow: hidden;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  .tele-event small {
    display: block;
    margin-top: 2px;
    font: 9px var(--font-data);
    color: #5f6672;
  }

  .stage-foot {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px 18px;
    margin-top: 6px;
    padding-top: 14px;
    border-top: 1px solid var(--hair-soft);
    font: 9.5px var(--font-data);
    letter-spacing: 0.06em;
    color: #4f545c;
  }

  .stage-foot span:last-child {
    font-family: var(--font-ui);
    letter-spacing: 0;
  }

  .more-drawer-backdrop {
    position: fixed;
    inset: var(--titlebar-h) 0 var(--dock-h) var(--rail-w);
    z-index: 45;
    background: rgba(4, 6, 10, 0.72);
    display: flex;
    align-items: flex-start;
  }

  .more-drawer {
    width: min(760px, 92vw);
    max-height: calc(100vh - var(--titlebar-h) - var(--dock-h) - 24px);
    margin: 12px;
    padding: 18px 20px;
    border: 1px solid var(--hair);
    border-radius: var(--r-lg, 12px);
    background: #0b0e16;
    overflow-y: auto;
    display: grid;
    gap: 16px;
    box-shadow: 0 22px 48px rgba(0, 0, 0, 0.55);
  }

  .more-drawer-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--hair-soft);
  }

  .more-drawer-head b {
    display: block;
    font-size: 15px;
    color: var(--ivory);
  }

  .more-drawer-head small {
    display: block;
    margin-top: 3px;
    font-size: 12px;
    color: var(--muted);
  }

  .more-drawer-group {
    display: grid;
    gap: 8px;
  }

  .more-drawer-group h4 {
    margin: 0;
    font-size: 11.5px;
    font-weight: 600;
    color: var(--gold);
    letter-spacing: 0.04em;
  }

  .more-drawer-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
    gap: 8px;
  }

  .more-card {
    text-align: left;
    text-decoration: none;
    padding: 10px 12px;
    border: 1px solid var(--hair-soft);
    border-radius: var(--r-md);
    background: #0f131e;
    color: inherit;
    cursor: pointer;
    display: grid;
    gap: 4px;
    transition: border-color 0.16s ease, background-color 0.16s ease;
  }

  .more-card:hover,
  .more-card.is-active {
    border-color: rgba(200, 162, 74, 0.55);
    background: rgba(200, 162, 74, 0.08);
  }

  .more-card b {
    font-size: 13px;
    font-weight: 600;
    color: var(--ivory);
  }

  .more-card small {
    font-size: 11.5px;
    line-height: 1.45;
    color: #8f97a6;
  }
  @media (max-width: 768px) {
    .more-drawer-backdrop {
      inset: var(--titlebar-h) 0 var(--dock-h) 0;
    }
    .more-drawer {
      width: 100%;
      margin: 0;
      border-radius: 0;
      max-height: 100%;
    }
  }

  .view-lazy-shell {
    min-height: 220px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    color: var(--ivory-dim);
    font-size: 13px;
    letter-spacing: 0.08em;
    border: 1px solid var(--hair-soft);
    border-radius: var(--r-md);
    background: linear-gradient(180deg, rgba(20, 24, 36, 0.55), rgba(8, 10, 16, 0.35));
    backdrop-filter: blur(12px);
  }
  .view-lazy-shell.is-error {
    color: var(--crimson);
  }
  .view-lazy-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--gold);
    box-shadow: var(--glow-gold);
    animation: view-lazy-pulse 1.2s ease-in-out infinite;
  }
  @keyframes view-lazy-pulse {
    0%, 100% { opacity: 0.4; transform: scale(0.9); }
    50% { opacity: 1; transform: scale(1.15); }
  }

  .wuyin-float-pill {
    position: fixed;
    right: 18px;
    bottom: 18px;
    z-index: 82;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 999px;
    background: rgba(246, 241, 231, 0.94);
    border: 1px solid rgba(201, 169, 106, 0.62);
    box-shadow: 0 10px 28px rgba(20, 33, 30, 0.18);
    backdrop-filter: blur(8px);
    color: #26221e;
    font-size: 12px;
    font-weight: 600;
  }
  .wfp-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #3f6659;
    box-shadow: 0 0 0 4px rgba(63, 102, 89, 0.18);
    animation: view-lazy-pulse 2.2s ease-in-out infinite;
  }
  .wfp-title {
    font-family: "Noto Serif SC", serif;
    color: #2d4e43;
    letter-spacing: 0.04em;
  }
  .wfp-btn {
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid rgba(201, 169, 106, 0.55);
    background: rgba(201, 169, 106, 0.18);
    color: #4f3d1d;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .wfp-stop {
    background: rgba(63, 102, 89, 0.1);
    border-color: rgba(63, 102, 89, 0.28);
    color: #3f6659;
  }

  .xj-save-toast {
    position: fixed;
    left: 20px;
    bottom: 20px;
    z-index: 1250;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 9px 12px;
    border-radius: 14px;
    background: rgba(246, 241, 231, 0.96);
    border: 1px solid rgba(63, 102, 89, 0.34);
    box-shadow: 0 12px 32px rgba(24, 38, 33, 0.22);
    color: #1f2d28;
    max-width: min(440px, calc(100vw - 40px));
  }
  .xj-save-copy {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .xj-save-copy strong {
    font-size: 12px;
    color: #3f6659;
  }
  .xj-save-copy span {
    font-size: 11.5px;
    color: #465750;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .xj-save-btn {
    border: 1px solid rgba(63, 102, 89, 0.3);
    background: #fbf8f2;
    color: #253832;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 11.5px;
    cursor: pointer;
    flex: none;
  }
  .xj-save-btn.primary {
    background: #3f6659;
    border-color: #3f6659;
    color: #f6f1e7;
  }
  .xj-save-close {
    border: none;
    background: transparent;
    color: #5b6a64;
    cursor: pointer;
    font-size: 12px;
    padding: 2px 4px;
  }

</style>

