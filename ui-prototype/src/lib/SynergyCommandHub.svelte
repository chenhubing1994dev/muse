<svelte:window onkeydown={handleGlobalQuickKey} />

<script lang="ts">
  import { invoke } from "@tauri-apps/api/core";
  import InAppToolModal, { type ModalToolItem } from "./InAppToolModal.svelte";
  import DealCardModal from "./DealCardModal.svelte";
  import WuyinHealingModal from "./WuyinHealingModal.svelte";
  import LocalAtelierMaintenanceModal from "./LocalAtelierMaintenanceModal.svelte";
  import { playHealingSfx, type WuyinKey } from "./ancientHealingAudio";
  let dealCardOpen = false;
  let dealCardPrefillSeq = 0;
  let dealCardPrefill: Record<string, unknown> | null = null;

  function openDealCardWithPrefill(raw: Record<string, unknown> | null | undefined) {
    dealCardPrefillSeq += 1;
    dealCardPrefill = { ...(raw || {}), seq: dealCardPrefillSeq };
    modalOpen = false;
    dealCardOpen = true;
  }

  function handleSendToolToDealCard(item: ModalToolItem) {
    const text = (item.copyText || "").trim();
    const lines = text.split(/\n+/).map((s) => s.trim()).filter(Boolean);
    const priceMatch = text.match(/¥\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*元/);
    const title = (item.title || lines[0] || "定制方案").slice(0, 28);
    const subtitle = lines.length > 0 ? lines[0].slice(0, 32) : "离线直出 · 当天可交付";
    const points = (lines.length > 1 ? lines.slice(1, 4) : lines.slice(0, 3))
      .map((s) => s.slice(0, 36))
      .join("\n");
    openDealCardWithPrefill({
      sourceTitle: item.title || "工坊",
      title,
      subtitle,
      points: points || undefined,
      price: priceMatch ? priceMatch[0].replace(/\s+/g, "") : undefined,
      badge: "精选成品",
      seal: "璇玑",
    });
  }
  import { onDestroy, onMount } from "svelte";
  import ProductDeliveryModal from "./ProductDeliveryModal.svelte";
  import {
    configureWealthAutopilotApi,
    fetchOmniRadar,
    fetchOpportunityBoard,
    fetchSynergySnapshot,
    openWealthFactoryFolder,
    buildDailyLifeSuite,
    buildHabitExperiment,
    buildHobbyMonetizeSuite,
    buildJoyBoostSuite,
    buildWowUniverse,
    scanFollowupRadarApi,
    runOmniCreate,
    runSynergyOmniflow,
    runWealthCruiseTickApi,
    type BeginnerOpportunityBoard,
    type DailyLifeSuiteResult,
    type FollowupRadarResult,
    type HabitExperimentResult,
    type HobbySuiteResult,
    type JoySuiteResult,
    type SceneThemeId,
    type OmniBundleSummary,
    type WowUniverseResult,
    type OmniRadarIdea,
    type BeginnerOpportunityCard,
    type SynergyHubSnapshot,
    type SynergyRunReceipt,
  } from "./api";
  import {
    resolveGradeStyleBundle,
    type VideoBgmStyle,
    type VideoSubtitleStyle,
    type VideoTransitionStyle,
  } from "./videoStylePresets";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let quickLaunchRequest: {
    id: number;
    goal: string;
    mode: "full_loop" | "video_only" | "research_only";
  } | null = null;
  export let dailyLifeLaunchRequest: { id: number } | null = null;
  export let lifeMode = false;
  export let onNavigate: (view: any) => void = () => {};
  export let onComplete: () => void = () => {};

  const ARCHETYPE_OPTIONS = [
    { id: "auto", label: "自动匹配最佳形态（推荐）" },
    { id: "interactive_saas_app", label: "微型 SaaS 诊断精算工具" },
    { id: "automation_agent_pack", label: "AI 智能体与工作流包" },
    { id: "viral_media_course_kit", label: "口播提词器与脚本包" },
    { id: "client_proposal_kit", label: "报价与合同生成器" },
    { id: "executive_research_dossier", label: "行业内参与盈亏沙盘" },
    { id: "micro_academy_course", label: "7天实战微课系统" },
  ] as const;

  let goal = "";
  let productArchetype = "auto";
  let renderVideo = true;
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let colorGrade = "obsidian_gold";
  let subtitleStyle: VideoSubtitleStyle = "editorial";
  let transitionStyle: VideoTransitionStyle = "cinema";
  let bgmStyle: VideoBgmStyle = "cinema_warm";

  function handleColorGradeChange() {
    const bundle = resolveGradeStyleBundle(colorGrade);
    subtitleStyle = bundle.subtitleStyle;
    transitionStyle = bundle.transitionStyle;
    bgmStyle = bundle.bgmStyle;
  }
  let running = false;
  let activeRunStep = 0;
  let runTimer: ReturnType<typeof setInterval> | null = null;
  let cruiseLoopTimer: ReturnType<typeof setInterval> | null = null;
  let loadingSnapshot = false;
  let errorMsg = "";
  let cruiseNotice = "";
  let snapshot: SynergyHubSnapshot | null = null;
  let latestReceipt: SynergyRunReceipt | null = null;

  let oppBoard: BeginnerOpportunityBoard | null = null;
  let oppSeedCounter = 0;
  let loadingBoard = false;
  let autopilotEnabled = false;
  let cruiseBusy = false;

  let deliveryModalFactoryId = "";
  let deliveryModalTab: "app" | "sell" | "media" | "store" = "app";
  let handledQuickLaunchId = 0;

  async function loadSnapshot(): Promise<void> {
    if (!connected || !baseUrl) {
      return;
    }
    loadingSnapshot = true;
    try {
      const [res, bRes] = await Promise.all([
        fetchSynergySnapshot(baseUrl, token),
        fetchOpportunityBoard(baseUrl, token, "all", oppSeedCounter ? String(oppSeedCounter) : "", false).catch(() => null),
      ]);
      snapshot = res.synergy;
      autopilotEnabled = Boolean(res.synergy.autopilot_enabled);
      syncCruiseLoop(autopilotEnabled);
      if (bRes?.board) oppBoard = bRes.board;
      if (!latestReceipt && res.synergy.latest_run) {
        latestReceipt = res.synergy.latest_run;
      }
    } catch {
      // Calm initial state
    } finally {
      loadingSnapshot = false;
    }
  }

  async function shuffleOpportunities(): Promise<void> {
    if (!connected || !baseUrl || loadingBoard) return;
    oppSeedCounter += 1;
    loadingBoard = true;
    try {
      const bRes = await fetchOpportunityBoard(
        baseUrl,
        token,
        "all",
        `${Date.now()}-${oppSeedCounter}`,
        true,
      );
      oppBoard = bRes.board;
    } catch {
      // Ignore transient error
    } finally {
      loadingBoard = false;
    }
  }

  function syncCruiseLoop(enabled: boolean): void {
    if (cruiseLoopTimer) {
      clearInterval(cruiseLoopTimer);
      cruiseLoopTimer = null;
    }
    if (enabled) {
      cruiseLoopTimer = setInterval(() => {
        if (!running && !cruiseBusy && connected) {
          void triggerSingleCruiseBuild(false);
        }
      }, 15 * 60 * 1000);
    }
  }

  async function toggleAutopilot(): Promise<void> {
    if (!connected || !baseUrl) return;
    const next = !autopilotEnabled;
    try {
      await configureWealthAutopilotApi(baseUrl, token, {
        enabled: next,
        focus_domain: "",
        language,
        max_daily_builds: 6,
        enable_live_hunt: true,
        render_promo_video: renderVideo,
      });
      autopilotEnabled = next;
      syncCruiseLoop(next);
      cruiseNotice = next
        ? "🟢 全自动无人值守造物已开启！软件将在空闲时自动寻找新机会并生成整套成品存入「成品」库。"
        : "已暂停无人值守自动造物。";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "切换自动巡航失败";
    }
  }

  async function triggerSingleCruiseBuild(manual = true): Promise<void> {
    if (running || cruiseBusy || !connected) return;
    cruiseBusy = true;
    errorMsg = "";
    cruiseNotice = "🤖 正在自动寻找新赚钱痛点并打包整套软件+视频+卖货文案，请稍候...";
    try {
      const tick = await runWealthCruiseTickApi(baseUrl, token, manual);
      if (tick?.ran && tick?.factory_id) {
        cruiseNotice = `🎉 已为你全自动做出新成品：「${tick.topic}」！已自动弹出成品试用与卖货文案窗口。`;
        await loadSnapshot();
        onComplete();
        openDeliveryModal(tick.factory_id, "app");
      } else {
        cruiseNotice = `当前状态：${tick?.reason || "已完成今日自动配额"}`;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "自动生成未完成";
    } finally {
      cruiseBusy = false;
    }
  }

  function openDeliveryModal(fid: string | null | undefined, tab: "app" | "sell" | "media" | "store" = "app"): void {
    if (!fid) return;
    deliveryModalTab = tab;
    deliveryModalFactoryId = fid;
  }

  async function handleQuickOpenFolder(fid: string | null | undefined): Promise<void> {
    if (!fid || !baseUrl) return;
    try {
      const r = await openWealthFactoryFolder(baseUrl, token, fid);
      cruiseNotice = `📂 已打开电脑本地文件夹：${r.folder_path}`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "打开文件夹失败";
    }
  }

  async function executeOneButtonProduct(customGoal?: string, customBuyer?: string, customArchetype?: string): Promise<void> {
    if (running || cruiseBusy || !connected) return;
    if (customGoal !== undefined) goal = customGoal;
    if (customArchetype) productArchetype = customArchetype;

    running = true;
    activeRunStep = 1;
    errorMsg = "";
    if (runTimer) clearInterval(runTimer);
    runTimer = setInterval(() => {
      if (activeRunStep < 3) activeRunStep += 1;
    }, 3500);

    try {
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: goal.trim(),
        mode: "full_loop",
        target_buyer: customBuyer || undefined,
        product_archetype: productArchetype,
        language,
        color_grade: colorGrade,
        subtitle_style: subtitleStyle,
        transition_style: transitionStyle,
        bgm_style: bgmStyle,
        render_video: renderVideo,
      });
      activeRunStep = 3;
      latestReceipt = res.result;
      await loadSnapshot();
      onComplete();
      // Immediately pop open the interactive finished product showcase so the user sees results with ZERO extra clicks!
      const fid = res.result?.stages?.wealth?.factory_id;
      if (fid) {
        openDeliveryModal(fid, "app");
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "生成未完成，请重试";
    } finally {
      if (runTimer) {
        clearInterval(runTimer);
        runTimer = null;
      }
      running = false;
    }
  }

  async function launchFromCard(card: BeginnerOpportunityCard): Promise<void> {
    await executeOneButtonProduct(card.title, card.target_buyer, card.recommended_archetype);
  }

  $: if (connected && baseUrl && !snapshot && !loadingSnapshot) {
    void loadSnapshot();
  }

  $: if (
    connected &&
    baseUrl &&
    quickLaunchRequest &&
    quickLaunchRequest.mode === "full_loop" &&
    quickLaunchRequest.id !== handledQuickLaunchId
  ) {
    handledQuickLaunchId = quickLaunchRequest.id;
    void executeOneButtonProduct(quickLaunchRequest.goal);
  }

  onMount(() => {
    try { atelierNight = localStorage.getItem("xuanji_atelier_night_v1") === "1"; } catch {}
    window.addEventListener("keydown", handleAtelierHotkeys);
    return () => {
      window.removeEventListener("keydown", handleAtelierHotkeys);
      try { globalRainSrc?.stop(); } catch {}
      try { globalToneOscA?.stop(); } catch {}
      try { globalToneOscB?.stop(); } catch {}
    };
  });

  onMount(() => {
    void refreshRecentKits();
    if (connected && baseUrl) void loadSnapshot();
  });

  onDestroy(() => {
    if (runTimer) clearInterval(runTimer);
    if (cruiseLoopTimer) clearInterval(cruiseLoopTimer);
  });

  // --- Omni Create & Monetize Hub (TrendRadar -> STORM Brief -> Multi-Format) ---
  type OmniFormatKey = "carousel" | "podcast" | "video_assets" | "report" | "ebook" | "landing_geo" | "newsletter" | "affiliate_compare" | "product_kit" | "chat_delivery";
  type OmniScenarioKey = "free" | "holiday" | "relationship_gift" | "hobby_monetize" | "career_resume" | "local_biz_promo" | "family_study" | "solo_stage" | "clarity_compass";
  type SoloStageKey = "icebreak" | "dating_prep" | "self_upgrade" | "solo_living";
  type ClarityBlockerKey = "no_direction" | "side_hustle" | "career_pivot" | "procrastination";
  let omniScenario: OmniScenarioKey = "free";
  let omniSoloStage: SoloStageKey = "icebreak";
  let omniClarityBlocker: ClarityBlockerKey = "no_direction";
  let omniScenarioKeyword = "";
  let omniIdea = "";
  let omniAutoResearch = true;
  let omniFormats: OmniFormatKey[] = ["carousel", "podcast", "video_assets", "report", "ebook", "landing_geo", "newsletter", "affiliate_compare", "product_kit", "chat_delivery"];
  let omniRadarIdeas: OmniRadarIdea[] = [];
  let omniRadarBusy = false;
  let omniCreateBusy = false;
  let omniError = "";
  let omniResult: OmniBundleSummary | null = null;
  let hobbySuiteBusy = false;
  const SCENE_THEMES: Array<{ id: SceneThemeId; label: string }> = [
    { id: "trust_light", label: "清透白昼" },
    { id: "calm_warm", label: "温暖纸感" },
    { id: "social_pop", label: "鲜活社交" },
    { id: "night_soft", label: "护眼深色" },
  ];
  let hobbyTheme: SceneThemeId = "trust_light";
  let joyTheme: SceneThemeId = "calm_warm";
  let wowTheme: SceneThemeId = "trust_light";
  let hobbySuitePrice = 29;
  let hobbySuiteSales = 30;
  let hobbySuiteResult: HobbySuiteResult | null = null;
  let copyNotice = "";
  let suiteTab: "none" | "daily" | "hobby" | "joy" | "wow" | "loop" = "none";
  let modalOpen = false;
  let modalItems: ModalToolItem[] = [];
  let modalIndex = 0;

  interface SavedToolRef {
    id: string;
    title: string;
    url: string;
    slug?: string;
    theme?: string;
    copyText?: string;
    updatedAt?: string;
  }

  const FAV_KEY = "muse_quick_favs_v1";
  const REC_KEY = "muse_quick_recents_v1";
  let favTools: SavedToolRef[] = [];
  let recentTools: SavedToolRef[] = [];
  let serverRecentKits: Array<{ title: string; label: string; updated_at: string; preview_url: string }> = [];

  function handleGlobalQuickKey(e: KeyboardEvent) {
    if (!e.altKey || (e.key !== "q" && e.key !== "Q")) return;
    if (!connected || !baseUrl) return;
    const tag = (e.target as HTMLElement | null)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    e.preventDefault();
    if (favTools.length > 0) {
      const ft = favTools[0];
      openKitModal([{ id: ft.id, slug: ft.slug, title: ft.title, theme: ft.theme, url: fullUrl(ft.url), copyText: ft.copyText }], 0);
    } else {
      void quickShortcut("relax");
    }
  }

  function loadSavedTools() {
    if (typeof localStorage === "undefined") return;
    try { favTools = JSON.parse(localStorage.getItem(FAV_KEY) || "[]"); } catch { favTools = []; }
    try { recentTools = JSON.parse(localStorage.getItem(REC_KEY) || "[]"); } catch { recentTools = []; }
  }

  function recordRecent(item: ModalToolItem) {
    const id = item.id || item.slug || item.url;
    if (!id) return;
    const entry: SavedToolRef = {
      id,
      title: item.title,
      url: item.url,
      slug: item.slug,
      theme: item.theme,
      copyText: item.copyText,
    };
    recentTools = [entry, ...recentTools.filter((r) => r.id !== id)].slice(0, 6);
    try { localStorage.setItem(REC_KEY, JSON.stringify(recentTools)); } catch {}
  }

  function handleToggleFav(item: ModalToolItem) {
    const id = item.id || item.slug || item.url;
    if (!id) return;
    if (favTools.some((f) => f.id === id)) {
      favTools = favTools.filter((f) => f.id !== id);
    } else {
      favTools = [{ id, title: item.title, url: item.url, slug: item.slug, theme: item.theme, copyText: item.copyText }, ...favTools].slice(0, 8);
    }
    try { localStorage.setItem(FAV_KEY, JSON.stringify(favTools)); } catch {}
  }

  async function fetchAuthorizedQuickHtml(url: string): Promise<{ html: string; title?: string; copy_text?: string } | null> {
    if (!url || !baseUrl) return null;
    try {
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
      if (url.includes("/api/v1/money-center/quick-tool/")) {
        const sep = url.includes("?") ? "&" : "?";
        const r = await fetch(url.includes("format=json") ? url : `${url}${sep}format=json`, { headers });
        if (!r.ok) return null;
        const data = await r.json();
        if (typeof data?.html === "string" && data.html.trim()) {
          return { html: data.html, title: data.title, copy_text: data.copy_text };
        }
        return null;
      }
      if (url.startsWith(baseUrl)) {
        const r = await fetch(url, { headers });
        if (!r.ok) return null;
        const ctype = (r.headers.get("content-type") || "").toLowerCase();
        if (ctype.includes("text/html")) {
          return { html: await r.text() };
        }
      }
    } catch {
      return null;
    }
    return null;
  }

  async function hydrateModalItemHtml(index: number, item: ModalToolItem) {
    if (item.html) return;
    const targetUrl = fullUrl(item.url);
    if (!targetUrl || !targetUrl.startsWith(baseUrl)) return;
    const payload = await fetchAuthorizedQuickHtml(targetUrl);
    if (!payload) {
      modalItems = modalItems.map((m, i) =>
        i === index && m.url === item.url ? { ...m, error: "本地接口未返回内容，请点重试或确认后端已就绪。" } : m
      );
      return;
    }
    modalItems = modalItems.map((m, i) => {
      if (i !== index || m.url !== item.url) return m;
      return {
        ...m,
        html: payload.html,
        error: undefined,
        title: m.title || payload.title || m.title,
        copyText: m.copyText || payload.copy_text,
      };
    });
  }

  async function handleModalThemeChange(theme: string, item: ModalToolItem) {
    if (!item.slug) return;
    if (RUST_MAGIC_SLUGS.has(item.slug)) {
      const rustPayload = await invokeRustMagicStudio(item.slug as any, theme);
      if (rustPayload?.html) {
        modalItems = modalItems.map((m, i) => (i === modalIndex ? { ...m, theme, html: rustPayload.html, copyText: rustPayload.copy_text || m.copyText } : m));
        return;
      }
    }
    if (!baseUrl) return;
    const nextUrl = `${baseUrl}/api/v1/money-center/quick-tool/${item.slug}?theme=${encodeURIComponent(theme)}`;
    const nextItem: ModalToolItem = { ...item, theme, url: nextUrl, html: undefined };
    modalItems = modalItems.map((m, i) => (i === modalIndex ? nextItem : m));
    await hydrateModalItemHtml(modalIndex, nextItem);
  }

  async function refreshRecentKits() {
    if (!connected || !baseUrl) return;
    try {
      const r = await fetch(`${baseUrl}/api/v1/money-center/kits/recent`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!r.ok) return;
      const data = await r.json();
      if (Array.isArray(data?.items)) serverRecentKits = data.items.slice(0, 6);
    } catch {}
  }

  loadSavedTools();

  onMount(() => {
    const onMsg = (ev: MessageEvent) => {
      const d = ev?.data;
      if (d && d.type === "muse-open-quick-tool" && typeof d.slug === "string" && baseUrl) {
        const hit = Object.values(QUICK_SLUGS).find((q) => q.slug === d.slug);
        const title = hit?.title || d.slug;
        const theme = hit?.theme || "calm_warm";
        const url = `${baseUrl}/api/v1/money-center/quick-tool/${encodeURIComponent(d.slug)}?theme=${encodeURIComponent(theme)}`;
        openKitModal([{ id: d.slug, slug: d.slug, title, theme, url, copyText: hit?.copy }], 0);
      }
      if (d && d.type === "muse-send-to-deal-card") {
        openDealCardWithPrefill((d.payload && typeof d.payload === "object") ? d.payload : {});
      }
    };
    window.addEventListener("message", onMsg);
    return () => window.removeEventListener("message", onMsg);
  });

  function fullUrl(rel?: string): string {
    if (!rel) return "";
    return rel.startsWith("http") ? rel : `${baseUrl}${rel}`;
  }

  function openKitModal(items: ModalToolItem[], startIndex = 0) {
    if (!items.length) return;
    modalItems = items;
    modalIndex = Math.max(0, Math.min(items.length - 1, startIndex));
    modalOpen = true;
    const cur = items[modalIndex];
    recordRecent(cur);
    if (!cur.html && cur.url) {
      void hydrateModalItemHtml(modalIndex, cur);
    }
  }

  async function downloadAuthorizedFile(relUrl: string | undefined, fallbackName: string) {
    const u = fullUrl(relUrl);
    if (!u) return;
    try {
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
      const r = await fetch(u, { headers });
      if (!r.ok) {
        omniError = `保存失败（HTTP ${r.status}）`;
        return;
      }
      const blob = await r.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = fallbackName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
    } catch {
      omniError = "保存失败，请确认本地后端已启动。";
    }
  }

  function openSingleUrl(title: string, relUrl?: string, copyTextStr?: string, relDl?: string) {
    const u = fullUrl(relUrl);
    if (!u) return;
    openKitModal([{ title, url: u, downloadUrl: relDl ? fullUrl(relDl) : undefined, copyText: copyTextStr }], 0);
  }

  function openHobbyList(startIdx = 0) {
    if (!hobbySuiteResult) return;
    const list: ModalToolItem[] = hobbySuiteResult.modules
      .filter((m) => m.preview_url)
      .map((m) => ({
        title: m.name,
        url: fullUrl(m.preview_url),
        downloadUrl: m.download_url ? fullUrl(m.download_url) : undefined,
        copyText: hobbySuiteResult?.copy_text,
      }));
    openKitModal(list, startIdx);
  }

  function openJoyList(startIdx = 0) {
    if (!joyResult) return;
    const list: ModalToolItem[] = joyResult.modules
      .filter((m) => m.preview_url)
      .map((m) => ({
        title: m.name,
        url: fullUrl(m.preview_url),
        downloadUrl: m.download_url ? fullUrl(m.download_url) : undefined,
        copyText: joyResult?.copy_text,
      }));
    openKitModal(list, startIdx);
  }

  function openWowList(startIdx = 0) {
    if (!wowResult) return;
    const list: ModalToolItem[] = wowResult.modules
      .filter((m) => m.preview_url)
      .map((m) => ({
        title: m.name,
        url: fullUrl(m.preview_url),
        downloadUrl: m.download_url ? fullUrl(m.download_url) : undefined,
        copyText: wowResult?.copy_text,
      }));
    openKitModal(list, startIdx);
  }

  function openDailyList(startIdx = 0) {
    if (!dlResult) return;
    const list: ModalToolItem[] = dlResult.tools
      .filter((t) => t.preview_url)
      .map((t) => ({
        title: t.name,
        url: fullUrl(t.preview_url),
        downloadUrl: t.download_url ? fullUrl(t.download_url) : undefined,
        copyText: dlResult?.copy_text,
      }));
    openKitModal(list, startIdx);
  }

  const QUICK_SLUGS: Record<"meal" | "eq" | "worth" | "relax" | "promo" | "report", { slug: string; title: string; theme: string; copy: string }> = {
    meal: { slug: "today_meal", title: "今天吃啥", theme: "social_pop", copy: "今天吃番茄滑蛋拌饭，备料：鸡蛋2个、番茄2个、葱花、生抽、白米饭。" },
    eq: { slug: "eq_reply", title: "高情商回消息", theme: "social_pop", copy: "谢谢想到我呀，这周安排得比较满，怕接了做不好耽误你，下次有空我一定优先找你！" },
    worth: { slug: "value_check", title: "算这东西值不值", theme: "trust_light", copy: "买前先算时薪成本，未来 3 个月会用超过 10 次再下单。" },
    relax: { slug: "breath_relax", title: "我要解压一下", theme: "calm_warm", copy: "停下来做了 3 轮深呼吸，整个人松下来不少。" },
    promo: { slug: "moments_copy", title: "发朋友圈文案", theme: "social_pop", copy: "今天把一件拖了好久的小事悄悄理顺了，先做出 60 分的草稿再改，真的轻松一半。" },
    report: { slug: "daily_review", title: "今日复盘战报", theme: "calm_warm", copy: "今日 3 句复盘：稳稳推进了手头最要紧的事，明天只盯唯一优先。" },
  };

  const RUST_MAGIC_SLUGS = new Set(["gift_card_studio", "date_night_wheel", "fest_redpacket_game", "destiny_soul_card"]);

  function canOpenMagicStudio(): boolean {
    const tauriInvoke = (window as unknown as { __TAURI__?: { core?: { invoke?: (cmd: string, args?: Record<string, unknown>) => Promise<unknown> } } })?.__TAURI__?.core?.invoke;
    return typeof tauriInvoke === "function" || (connected && Boolean(baseUrl));
  }

  async function invokeRustMagicStudio(slug: string, theme: string): Promise<{ html: string; title: string; copy_text: string } | null> {
    try {
      const tauriInvoke = (window as unknown as { __TAURI__?: { core?: { invoke?: (cmd: string, args?: Record<string, unknown>) => Promise<unknown> } } })?.__TAURI__?.core?.invoke;
      if (typeof tauriInvoke !== "function") return null;
      const res = await tauriInvoke("render_magic_studio", { slug, theme });
      if (res && typeof res === "object" && "html" in res) {
        return res as { html: string; title: string; copy_text: string };
      }
    } catch {
      // Fallback to HTTP preview only outside desktop shell
    }
    return null;
  }

  async function openMerchantCampaign() {
    const tauriInvoke = (window as unknown as { __TAURI__?: { core?: { invoke?: (cmd: string, args?: Record<string, unknown>) => Promise<unknown> } } })?.__TAURI__?.core?.invoke;
    if (typeof tauriInvoke !== "function") return;
    try {
      const res = await tauriInvoke("render_merchant_campaign");
      if (res && typeof res === "object" && "html" in res) {
        const payload = res as { html: string; title: string; copy_text: string };
        openKitModal([{ id: "merchant_campaign_studio", slug: "merchant_campaign_studio", title: payload.title, url: "", html: payload.html, copyText: payload.copy_text }], 0);
      }
    } catch (error) {
      console.error("打开商家活动失败", error);
    }
  }

  function canOpenMerchantCampaign(): boolean {
    const tauriInvoke = (window as unknown as { __TAURI__?: { core?: { invoke?: (cmd: string, args?: Record<string, unknown>) => Promise<unknown> } } })?.__TAURI__?.core?.invoke;
    return typeof tauriInvoke === "function";
  }

  let magicRealm: "play" | "grow" | "biz" = "play";
  let atelierNight = false;
  let globalRainOn = false;
  let wuyinOpen = false;
  let maintenanceOpen = false;
  let wuyinPlaying = false;
  let wuyinTone: WuyinKey = "gong";
  let globalRainCtx: AudioContext | null = null;
  let globalRainGain: GainNode | null = null;
  let globalRainFilter: BiquadFilterNode | null = null;
  let globalRainSrc: AudioBufferSourceNode | null = null;
  let globalToneOscA: OscillatorNode | null = null;
  let globalToneOscB: OscillatorNode | null = null;
  let globalToneGain: GainNode | null = null;
  let atelierStatus = "";

  const REALM_AUDIO_CFG = {
    play: { label: "青雨微澜", cutoff: 1080, f1: 261.63, f2: 392.0, chime: 784, gain: 0.018 },
    grow: { label: "松风入静", cutoff: 640, f1: 200.0, f2: 210.0, chime: 659.25, gain: 0.022 },
    biz: { label: "炉火定神", cutoff: 360, f1: 130.81, f2: 196.0, chime: 523.25, gain: 0.024 },
  } as const;

  function playRealmShiftChime(realm: "play" | "grow" | "biz") {
    if (!globalRainOn || !globalRainCtx) return;
    try {
      const now = globalRainCtx.currentTime;
      const cfg = REALM_AUDIO_CFG[realm];
      const o = globalRainCtx.createOscillator();
      const g = globalRainCtx.createGain();
      o.type = "triangle";
      o.frequency.setValueAtTime(cfg.chime, now);
      g.gain.setValueAtTime(0.04, now);
      g.gain.exponentialRampToValueAtTime(0.0008, now + 0.55);
      o.connect(g);
      g.connect(globalRainCtx.destination);
      o.start(now);
      o.stop(now + 0.58);
    } catch {}
  }

  function syncRealmSoundscape(realm: "play" | "grow" | "biz", withChime = true) {
    if (!globalRainOn || !globalRainCtx) return;
    const cfg = REALM_AUDIO_CFG[realm];
    const now = globalRainCtx.currentTime;
    try {
      globalRainFilter?.frequency.exponentialRampToValueAtTime(cfg.cutoff, now + 0.55);
      globalToneOscA?.frequency.exponentialRampToValueAtTime(cfg.f1, now + 0.55);
      globalToneOscB?.frequency.exponentialRampToValueAtTime(cfg.f2, now + 0.55);
      globalToneGain?.gain.linearRampToValueAtTime(cfg.gain, now + 0.55);
      if (withChime) playRealmShiftChime(realm);
      atelierStatus = `♪ ${cfg.label} · 随境共振中`;
    } catch {}
  }

  function switchMagicRealm(next: "play" | "grow" | "biz") {
    if (magicRealm === next) return;
    magicRealm = next;
    if (wuyinPlaying || globalRainOn) playHealingSfx("realm");
    syncRealmSoundscape(next, true);
  }

  function playAtelierSealSfx() {
    try {
      const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
      const now = ctx.currentTime;
      const thud = ctx.createOscillator();
      const thudG = ctx.createGain();
      thud.type = "sine";
      thud.frequency.setValueAtTime(118, now);
      thud.frequency.exponentialRampToValueAtTime(46, now + 0.16);
      thudG.gain.setValueAtTime(0.18, now);
      thudG.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
      thud.connect(thudG); thudG.connect(ctx.destination);
      thud.start(now); thud.stop(now + 0.2);

      const jade = ctx.createOscillator();
      const jadeG = ctx.createGain();
      jade.type = "triangle";
      jade.frequency.setValueAtTime(784, now + 0.05);
      jadeG.gain.setValueAtTime(0.06, now + 0.05);
      jadeG.gain.exponentialRampToValueAtTime(0.0008, now + 0.65);
      jade.connect(jadeG); jadeG.connect(ctx.destination);
      jade.start(now + 0.05); jade.stop(now + 0.68);
    } catch {}
  }

  function toggleAtelierNight() {
    atelierNight = !atelierNight;
    try { localStorage.setItem("xuanji_atelier_night_v1", atelierNight ? "1" : "0"); } catch {}
  }

  function toggleGlobalRain() {
    if (globalRainOn) {
      try { globalRainSrc?.stop(); } catch {}
      try { globalToneOscA?.stop(); } catch {}
      try { globalToneOscB?.stop(); } catch {}
      globalRainSrc = null;
      globalToneOscA = null;
      globalToneOscB = null;
      globalRainFilter = null;
      globalToneGain = null;
      globalRainOn = false;
      atelierStatus = "已暂停三境声景";
      return;
    }
    try {
      const Ctx = window.AudioContext || (window as any).webkitAudioContext;
      globalRainCtx = globalRainCtx || new Ctx();
      if (globalRainCtx.state === "suspended") globalRainCtx.resume();
      const sr = globalRainCtx.sampleRate;
      const buf = globalRainCtx.createBuffer(1, sr * 2, sr);
      const data = buf.getChannelData(0);
      let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
      for (let i = 0; i < data.length; i++) {
        const w = Math.random() * 2 - 1;
        b0 = 0.99886 * b0 + w * 0.0555179;
        b1 = 0.99332 * b1 + w * 0.0750759;
        b2 = 0.96900 * b2 + w * 0.1538520;
        b3 = 0.86650 * b3 + w * 0.3104856;
        b4 = 0.55000 * b4 + w * 0.5329522;
        b5 = -0.7616 * b5 - w * 0.0168980;
        data[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.05;
        b6 = w * 0.115926;
      }
      const cfg = REALM_AUDIO_CFG[magicRealm];
      const src = globalRainCtx.createBufferSource();
      src.buffer = buf;
      src.loop = true;
      const flt = globalRainCtx.createBiquadFilter();
      flt.type = "lowpass";
      flt.frequency.value = cfg.cutoff;
      const g = globalRainCtx.createGain();
      g.gain.value = 0.22;
      src.connect(flt); flt.connect(g); g.connect(globalRainCtx.destination);
      src.start();

      // Realm-adaptive harmonic voice (pentatonic shimmer / 10Hz Alpha / brass drone)
      const oscA = globalRainCtx.createOscillator();
      const oscB = globalRainCtx.createOscillator();
      const tg = globalRainCtx.createGain();
      oscA.type = "sine";
      oscB.type = "sine";
      oscA.frequency.value = cfg.f1;
      oscB.frequency.value = cfg.f2;
      tg.gain.value = cfg.gain;
      oscA.connect(tg);
      oscB.connect(tg);
      tg.connect(globalRainCtx.destination);
      oscA.start();
      oscB.start();

      globalRainSrc = src;
      globalRainFilter = flt;
      globalRainGain = g;
      globalToneOscA = oscA;
      globalToneOscB = oscB;
      globalToneGain = tg;
      globalRainOn = true;
      playRealmShiftChime(magicRealm);
      atelierStatus = `♪ ${cfg.label} · 随境共振中`;
    } catch {
      atelierStatus = "音频上下文未就绪，请先点击页面任意处";
    }
  }

  async function exportAtelierScrollPng() {
    const c = document.createElement("canvas");
    c.width = 1080;
    c.height = 1440;
    const x = c.getContext("2d");
    if (!x) return;
    x.fillStyle = atelierNight ? "#141816" : "#f6f3ed";
    x.fillRect(0, 0, c.width, c.height);

    // Composite active realm Eastern-craft hero banner artwork
    const bannerSrc = `/assets/xuanji_realm_${magicRealm}${atelierNight ? "_night" : ""}.jpg`;
    try {
      const heroImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const im = new Image();
        im.crossOrigin = "anonymous";
        im.onload = () => resolve(im);
        im.onerror = () => resolve(null);
        im.src = bannerSrc;
      });
      if (heroImg) {
        x.save();
        x.globalAlpha = atelierNight ? 0.42 : 0.34;
        const scale = Math.max(c.width / heroImg.width, 320 / heroImg.height);
        const dw = heroImg.width * scale;
        const dh = heroImg.height * scale;
        x.drawImage(heroImg, (c.width - dw) / 2, 0, dw, dh);
        x.restore();
        const fade = x.createLinearGradient(0, 120, 0, 340);
        fade.addColorStop(0, atelierNight ? "rgba(20,24,22,0.18)" : "rgba(246,243,237,0.18)");
        fade.addColorStop(1, atelierNight ? "#141816" : "#f6f3ed");
        x.fillStyle = fade;
        x.fillRect(0, 0, c.width, 340);
      }
    } catch {}

    x.strokeStyle = atelierNight ? "#6e5c39" : "#d8ccb8";
    x.lineWidth = 3;
    x.strokeRect(32, 32, c.width - 64, c.height - 64);

    x.fillStyle = atelierNight ? "#d9bc7a" : "#3f6659";
    x.font = "700 22px 'Noto Sans SC', sans-serif";
    x.fillText("璇玑 · 三境典藏长卷", 72, 98);
    x.fillStyle = atelierNight ? "#f4eee2" : "#24211c";
    x.font = "700 44px 'Noto Sans SC', sans-serif";
    x.fillText("趣玩 · 精进 · 成事", 72, 162);
    x.fillStyle = atelierNight ? "#bfb5a2" : "#5e564a";
    x.font = "500 18px 'Noto Sans SC', sans-serif";
    x.fillText("40 枚全有声直出工坊 · 三境 18 枚核心直通 · " + new Date().toLocaleDateString("zh-CN"), 72, 206);

    const blocks = [
      { tag: "趣玩境 · 6 枚", items: "音画节拍 · 动态金句 · 声景白噪 · 声纹唱片 · 粤影台词 · 胶片调色" },
      { tag: "精进境 · 6 枚", items: "声光呼吸 · 口播提词 · 观点切磋 · 开源平替 · 算力罗盘 · 提示词炉" },
      { tag: "成事境 · 6 枚", items: "成交海报 · 利润定价 · 客户跟进 · 收款确认 · 交付验收 · 商家活动" },
    ];
    let y = 290;
    blocks.forEach((b) => {
      x.fillStyle = atelierNight ? "#1d2420" : "#ffffff";
      x.fillRect(72, y, c.width - 144, 158);
      x.strokeStyle = atelierNight ? "#3c4b43" : "#e2d9c8";
      x.lineWidth = 2;
      x.strokeRect(72, y, c.width - 144, 158);
      x.fillStyle = atelierNight ? "#d9bc7a" : "#3f6659";
      x.font = "700 24px 'Noto Sans SC', sans-serif";
      x.fillText(b.tag, 104, y + 54);
      x.fillStyle = atelierNight ? "#eae3d5" : "#2e2a24";
      x.font = "500 21px 'Noto Sans SC', sans-serif";
      x.fillText(b.items, 104, y + 108);
      y += 192;
    });

    // Recent / flow highlight box
    x.fillStyle = atelierNight ? "#1b211e" : "#efe9dd";
    x.fillRect(72, y + 20, c.width - 144, 210);
    x.fillStyle = atelierNight ? "#d9bc7a" : "#a9874c";
    x.font = "700 20px 'Noto Sans SC', sans-serif";
    x.fillText("三境顺势心流 · 音画直出", 104, y + 68);
    x.fillStyle = atelierNight ? "#dfd8c8" : "#3a342c";
    x.font = "500 20px 'Noto Sans SC', sans-serif";
    x.fillText("① 音画节拍 → 动态金句 → 成交海报（全有声 .webm）", 104, y + 114);
    x.fillText("② 开源平替 → 观点切磋 → 算力罗盘（即算即得）", 104, y + 154);
    x.fillText("③ 声纹唱片 → 胶片调色 → 成交大片（直发微信）", 104, y + 194);

    // Crimson Xuanji Seal
    const sx = c.width - 190, sy = c.height - 190;
    x.fillStyle = "#a33329";
    x.fillRect(sx, sy, 96, 96);
    x.strokeStyle = "#f4e6d2";
    x.lineWidth = 3;
    x.strokeRect(sx + 6, sy + 6, 84, 84);
    x.fillStyle = "#faf3e6";
    x.font = "700 32px 'Noto Serif SC', serif";
    x.fillText("璇", sx + 16, sy + 44);
    x.fillText("玑", sx + 48, sy + 78);

    x.fillStyle = atelierNight ? "#8f8779" : "#7e7567";
    x.font = "500 16px 'Noto Sans SC', sans-serif";
    x.fillText("XUANJI ATELIER · 40/40 AUDIO-VIDEO · LOCAL-FIRST", 72, c.height - 76);

    playAtelierSealSfx();
    const a = document.createElement("a");
    a.download = "xuanji-atelier-scroll.png";
    a.href = c.toDataURL("image/png");
    a.click();
    atelierStatus = "✓ 已盖印直出「璇玑三境典藏长卷」PNG";
  }

  function handleAtelierHotkeys(ev: KeyboardEvent) {
    const tag = (ev.target as HTMLElement | null)?.tagName || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const k = ev.key.toLowerCase();
    if (k === "q") { switchMagicRealm("play"); return; }
    if (k === "w") { switchMagicRealm("grow"); return; }
    if (k === "e") { switchMagicRealm("biz"); return; }
    if (k === "d") { toggleAtelierNight(); return; }
    if (k === "r") { toggleGlobalRain(); return; }
  }

  async function openMagic(slug: "gift_card_studio" | "date_night_wheel" | "fest_redpacket_game" | "destiny_soul_card" | "quote_deal" | "profit_lab" | "client_followup" | "payment_receipt" | "delivery_check" | "voice_prompter" | "inspiration_draw" | "soundscape_mix" | "idea_spar" | "canto_cinema" | "oss_radar" | "audio_alchemy" | "color_lut" | "gpu_bench" | "prompt_forge" | "beat_canvas" | "kinetic_card" | "zen_pulse" | "resume_star" | "viral_script" | "risk_check" | "unworry" | "super_joy" | "liftoff" | "spark" | "rush", title: string, theme: string, copyText: string) {
    if (RUST_MAGIC_SLUGS.has(slug)) {
      const rustPayload = await invokeRustMagicStudio(slug, theme);
      if (rustPayload) {
        openKitModal([{ id: slug, slug, title: rustPayload.title || title, theme, url: "", html: rustPayload.html, copyText: rustPayload.copy_text || copyText }], 0);
        return;
      }
    }
    if (!connected || !baseUrl) return;
    const url = `${baseUrl}/api/v1/money-center/quick-tool/${slug}?theme=${encodeURIComponent(theme)}`;
    openKitModal([{ id: slug, slug, title, theme, url, copyText }], 0);
  }

  async function quickShortcut(kind: "meal" | "eq" | "worth" | "relax" | "promo" | "report") {
    if (!connected || !baseUrl) return;
    omniError = "";
    const q = QUICK_SLUGS[kind];
    const url = `${baseUrl}/api/v1/money-center/quick-tool/${q.slug}?theme=${encodeURIComponent(q.theme)}`;
    openKitModal([{ id: q.slug, slug: q.slug, title: q.title, theme: q.theme, url, copyText: q.copy }], 0);
    void refreshRecentKits();
  }
  let habitGoal = "每天 20 分钟最小行动";
  let habitBusy = false;
  let habitResult: HabitExperimentResult | null = null;
  let radarBusy = false;
  let radarResult: FollowupRadarResult | null = null;
  let dlTheme = "";
  let dlCat = "全部";
  let dlBusy = false;
  let dlResult: DailyLifeSuiteResult | null = null;
  let lastDailyLifeLaunchId = 0;
  let suiteVideoKey: "hobby" | "joy" | "wow" | "daily" | null = null;
  let suiteVideoBusy = false;
  let suiteVideoUrl = "";
  let suiteVideoProgress = 0;

  function clearSuiteVideo() {
    if (suiteVideoUrl) {
      URL.revokeObjectURL(suiteVideoUrl);
      suiteVideoUrl = "";
    }
    suiteVideoKey = null;
    suiteVideoProgress = 0;
  }

  async function recordSuiteCinema(
    key: "hobby" | "joy" | "wow" | "daily",
    title: string,
    subtitle: string,
    highlights: string[]
  ) {
    if (suiteVideoBusy || typeof window === "undefined" || typeof MediaRecorder === "undefined") return;
    clearSuiteVideo();
    suiteVideoKey = key;
    suiteVideoBusy = true;
    suiteVideoProgress = 1;
    const w = 960;
    const h = 540;
    const durMs = 5000;
    const bgSrc = key === "joy" || key === "wow"
      ? "/assets/xuanji_suite_joy.jpg"
      : "/assets/xuanji_suite_craft.jpg";

    const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = bgSrc;
    });

    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      suiteVideoBusy = false;
      return;
    }

    const vStream = canvas.captureStream(30);
    let audioCtx: AudioContext | null = null;
    const tracks: MediaStreamTrack[] = [...vStream.getVideoTracks()];
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      audioCtx = new AC();
      const dest = audioCtx.createMediaStreamDestination();
      const master = audioCtx.createGain();
      master.gain.value = 0.22;
      master.connect(dest);
      const notes = key === "joy" || key === "wow"
        ? [261.63, 329.63, 392.0, 523.25, 587.33, 659.25, 523.25, 392.0]
        : [220.0, 261.63, 293.66, 392.0, 440.0, 523.25, 440.0, 329.63];
      const t0 = audioCtx.currentTime + 0.05;
      notes.forEach((freq, i) => {
        if (!audioCtx) return;
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.type = i % 2 === 0 ? "sine" : "triangle";
        osc.frequency.setValueAtTime(freq, t0 + i * 0.56);
        g.gain.setValueAtTime(0.001, t0 + i * 0.56);
        g.gain.exponentialRampToValueAtTime(0.32, t0 + i * 0.56 + 0.09);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + i * 0.56 + 0.72);
        osc.connect(g);
        g.connect(master);
        osc.start(t0 + i * 0.56);
        osc.stop(t0 + i * 0.56 + 0.78);
      });
      tracks.push(...dest.stream.getAudioTracks());
    } catch {
      audioCtx = null;
    }

    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
      ? "video/webm;codecs=vp9,opus"
      : MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
        ? "video/webm;codecs=vp8,opus"
        : "video/webm";
    const chunks: BlobPart[] = [];
    const rec = new MediaRecorder(new MediaStream(tracks), { mimeType: mime, videoBitsPerSecond: 2_400_000 });
    rec.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data);
    };
    const done = new Promise<void>((resolve) => {
      rec.onstop = () => resolve();
    });
    rec.start(120);

    const safeHighlights = highlights.filter(Boolean).slice(0, 4);
    const startTs = performance.now();
    await new Promise<void>((resolve) => {
      const drawFrame = (now: number) => {
        const elapsed = now - startTs;
        const p = Math.min(1, elapsed / durMs);
        suiteVideoProgress = Math.max(1, Math.min(99, Math.round(p * 100)));

        // Background Ken Burns zoom
        ctx.fillStyle = "#16211d";
        ctx.fillRect(0, 0, w, h);
        if (bgImg) {
          const scale = 1.0 + p * 0.08;
          const dw = w * scale;
          const dh = h * scale;
          ctx.save();
          ctx.globalAlpha = 0.88;
          ctx.drawImage(bgImg, (w - dw) * 0.5, (h - dh) * 0.5, dw, dh);
          ctx.restore();
        }

        // Serene Eastern ink scrim
        const scrim = ctx.createLinearGradient(0, 0, w, h);
        scrim.addColorStop(0, "rgba(18, 28, 24, 0.72)");
        scrim.addColorStop(0.55, "rgba(20, 31, 27, 0.52)");
        scrim.addColorStop(1, "rgba(15, 22, 19, 0.82)");
        ctx.fillStyle = scrim;
        ctx.fillRect(0, 0, w, h);

        // Diagonal gilded light sweep
        const sweepX = -240 + p * (w + 480);
        const sweep = ctx.createLinearGradient(sweepX - 120, 0, sweepX + 120, h);
        sweep.addColorStop(0, "rgba(201, 169, 106, 0)");
        sweep.addColorStop(0.5, "rgba(226, 200, 140, 0.14)");
        sweep.addColorStop(1, "rgba(201, 169, 106, 0)");
        ctx.fillStyle = sweep;
        ctx.fillRect(0, 0, w, h);

        // Double brushed brass border
        ctx.strokeStyle = "rgba(201, 169, 106, 0.62)";
        ctx.lineWidth = 2;
        ctx.strokeRect(20, 20, w - 40, h - 40);
        ctx.strokeStyle = "rgba(201, 169, 106, 0.25)";
        ctx.lineWidth = 1;
        ctx.strokeRect(28, 28, w - 56, h - 56);

        // Kicker badge
        ctx.fillStyle = "#d9bc7a";
        ctx.font = "600 15px 'Noto Serif SC', Georgia, serif";
        ctx.fillText("璇玑 · 东方雅集直出", 56, 86);

        // Main title
        const titleAlpha = Math.min(1, p * 4.5);
        ctx.save();
        ctx.globalAlpha = titleAlpha;
        ctx.fillStyle = "#f6f1e7";
        ctx.font = "700 44px 'Noto Serif SC', 'Songti SC', serif";
        ctx.fillText(title.slice(0, 18), 56, 152);
        ctx.fillStyle = "rgba(246, 241, 231, 0.80)";
        ctx.font = "500 20px 'Noto Sans SC', sans-serif";
        ctx.fillText(subtitle.slice(0, 32), 56, 194);
        ctx.restore();

        // Highlight pills
        safeHighlights.forEach((item, idx) => {
          const itemP = Math.max(0, Math.min(1, (p - 0.16 - idx * 0.12) * 4));
          if (itemP <= 0) return;
          const y = 248 + idx * 54;
          const x = 56 + (1 - itemP) * 28;
          ctx.save();
          ctx.globalAlpha = itemP;
          ctx.fillStyle = "rgba(246, 241, 231, 0.12)";
          ctx.strokeStyle = "rgba(201, 169, 106, 0.45)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.roundRect(x, y, 520, 40, 10);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = "#c9a96a";
          ctx.font = "700 15px monospace";
          ctx.fillText(`0${idx + 1}`, x + 16, y + 25);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "500 17px 'Noto Sans SC', sans-serif";
          ctx.fillText(item.slice(0, 26), x + 52, y + 26);
          ctx.restore();
        });

        // Pulsing vermilion seal
        const sealPulse = 0.88 + Math.sin(p * Math.PI * 4) * 0.12;
        ctx.save();
        ctx.globalAlpha = sealPulse;
        ctx.fillStyle = "#b64234";
        ctx.beginPath();
        ctx.roundRect(w - 118, h - 112, 62, 62, 8);
        ctx.fill();
        ctx.strokeStyle = "rgba(246, 241, 231, 0.72)";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(w - 113, h - 107, 52, 52);
        ctx.fillStyle = "#f6f1e7";
        ctx.font = "700 22px 'Noto Serif SC', serif";
        ctx.fillText("璇", w - 98, h - 84);
        ctx.fillText("玑", w - 98, h - 60);
        ctx.restore();

        if (elapsed < durMs) {
          requestAnimationFrame(drawFrame);
        } else {
          resolve();
        }
      };
      requestAnimationFrame(drawFrame);
    });

    rec.stop();
    await done;
    if (audioCtx) {
      try { await audioCtx.close(); } catch { /* ignore */ }
    }
    const blob = new Blob(chunks, { type: "video/webm" });
    if (blob.size > 0) {
      suiteVideoUrl = URL.createObjectURL(blob);
    }
    suiteVideoProgress = 100;
    suiteVideoBusy = false;
  }

  async function triggerDailyLifeSuite() {
    if (!connected || !baseUrl || dlBusy) return;
    dlBusy = true;
    omniError = "";
    try {
      const res = await buildDailyLifeSuite(baseUrl, token, {
        theme: dlTheme || null,
      });
      dlResult = res.result;
      dlCat = "全部";
      if (res.result.preview_url) openSingleUrl("日常刚需 20 合 1 总控台", res.result.preview_url, res.result.copy_text, res.result.download_url);
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      dlBusy = false;
    }
  }

  $: if (dailyLifeLaunchRequest && dailyLifeLaunchRequest.id !== lastDailyLifeLaunchId) {
    lastDailyLifeLaunchId = dailyLifeLaunchRequest.id;
    suiteTab = "daily";
    if (connected && baseUrl) void triggerDailyLifeSuite();
    window.setTimeout(() => {
      const panel = document.getElementById("daily-life-suite");
      const fold = panel?.closest("details");
      if (fold instanceof HTMLDetailsElement) fold.open = true;
      panel?.scrollIntoView({ behavior: document.documentElement.classList.contains("xj-sw-webkit") ? "auto" : "smooth", block: "start" });
    }, 0);
  }

  async function copyText(text: string, label: string) {
    try {
      await navigator.clipboard?.writeText(text);
      copyNotice = `已复制：${label}`;
      setTimeout(() => (copyNotice = ""), 2200);
    } catch {
      copyNotice = "请手动选中文本复制";
    }
  }

  async function triggerHabitExperiment() {
    if (!connected || !baseUrl || habitBusy) return;
    habitBusy = true;
    omniError = "";
    try {
      const res = await buildHabitExperiment(baseUrl, token, {
        goal: habitGoal.trim() || "每天 20 分钟最小行动",
        days: 14,
        freeze_days: 2,
      });
      habitResult = res.result;
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      habitBusy = false;
    }
  }

  async function triggerFollowupRadar() {
    if (!connected || !baseUrl || radarBusy) return;
    radarBusy = true;
    omniError = "";
    try {
      const res = await scanFollowupRadarApi(baseUrl, token, { sla_days: 3 });
      radarResult = res.result;
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      radarBusy = false;
    }
  }
  let joyMood = "累了想回血";
  let joyBusy = false;
  let joyResult: JoySuiteResult | null = null;
  let joyPulse = false;
  let wowTopic = "";
  let wowBusy = false;
  let wowResult: WowUniverseResult | null = null;

  async function triggerWowUniverse() {
    if (!connected || !baseUrl || wowBusy) return;
    wowBusy = true;
    omniError = "";
    playJoyChime();
    try {
      const res = await buildWowUniverse(baseUrl, token, {
        topic: wowTopic.trim() || omniIdea.trim() || "AI Agent",
        theme: wowTheme,
      });
      wowResult = res.result;
      if (res.result.preview_url) openSingleUrl(`总控星舰舱 · ${res.result.topic}`, res.result.preview_url, res.result.copy_text, res.result.download_url);
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      wowBusy = false;
    }
  }

  function playJoyChime() {
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return;
      const ac = new AC();
      const now = ac.currentTime;
      [523.25, 659.25, 783.99, 1046.5].forEach((freq, i) => {
        const o = ac.createOscillator();
        const g = ac.createGain();
        o.type = "triangle";
        o.frequency.value = freq;
        g.gain.setValueAtTime(0.06, now + i * 0.045);
        g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.045 + 0.32);
        o.connect(g);
        g.connect(ac.destination);
        o.start(now + i * 0.045);
        o.stop(now + i * 0.045 + 0.36);
      });
    } catch {
      // Ignore blocked audio context in headless/autoplay-restricted browsers.
    }
  }

  async function triggerJoySuite() {
    if (!connected || !baseUrl || joyBusy) return;
    joyBusy = true;
    joyPulse = true;
    omniError = "";
    playJoyChime();
    setTimeout(() => (joyPulse = false), 700);
    try {
      const res = await buildJoyBoostSuite(baseUrl, token, {
        mood: joyMood,
        focus_note: omniIdea.trim() || undefined,
        theme: joyTheme,
      });
      joyResult = res.result;
      if (res.result.preview_url) openJoyList(0);
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      joyBusy = false;
    }
  }

  async function triggerHobbySuite() {
    if (!connected || !baseUrl || hobbySuiteBusy) return;
    hobbySuiteBusy = true;
    omniError = "";
    try {
      const hobbyName = omniScenarioKeyword.trim() || "咖啡";
      const res = await buildHobbyMonetizeSuite(baseUrl, token, {
        hobby: hobbyName,
        unit_price: Number(hobbySuitePrice) || 29,
        monthly_sales: Number(hobbySuiteSales) || 30,
        currency: "USD",
        theme: hobbyTheme,
      });
      hobbySuiteResult = res.result;
      if (res.result.preview_url) openHobbyList(0);
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      hobbySuiteBusy = false;
    }
  }

  function toggleOmniFormat(key: OmniFormatKey) {
    if (omniFormats.includes(key)) {
      if (omniFormats.length <= 1) return;
      omniFormats = omniFormats.filter((f) => f !== key);
    } else {
      omniFormats = [...omniFormats, key];
    }
  }

  async function refreshOmniRadar() {
    if (!connected || !baseUrl || omniRadarBusy) return;
    omniRadarBusy = true;
    omniError = "";
    try {
      const res = await fetchOmniRadar(baseUrl, token, { limit: 5 });
      omniRadarIdeas = res.radar?.ideas ?? [];
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      omniRadarBusy = false;
    }
  }

  async function triggerOmniCreate() {
    if (!connected || !baseUrl || omniCreateBusy) return;
    omniCreateBusy = true;
    omniError = "";
    try {
      const trimmed = omniIdea.trim();
      const sKw = omniScenarioKeyword.trim();
      const res = await runOmniCreate(baseUrl, token, {
        user_idea: omniAutoResearch && !trimmed ? null : trimmed || null,
        auto_research: omniAutoResearch || !trimmed,
        formats: omniFormats,
        color_grade: "obsidian_gold",
        scenario_type: omniScenario === "free" ? null : omniScenario,
        scenario_params:
          omniScenario === "free"
            ? null
            : omniScenario === "solo_stage"
              ? { stage: omniSoloStage, ...(sKw ? { keyword: sKw } : {}) }
              : omniScenario === "clarity_compass"
                ? { blocker: omniClarityBlocker, ...(sKw ? { keyword: sKw } : {}) }
                : sKw
                ? { keyword: sKw }
                : {},
      });
      omniResult = res.result;
    } catch (err) {
      omniError = err instanceof Error ? err.message : String(err);
    } finally {
      omniCreateBusy = false;
    }
  }

  interface GraceForgeSparkReport {
    engine: string;
    dir: string;
    mode: string;
    topic: string;
    archetype: string;
    blueprint: string;
    nextStep: string;
    forgedCount: number;
    momentum: number;
    elapsedMs: number;
  }

  const isDesktopRuntime = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  let graceSpark: GraceForgeSparkReport | null = null;
  let graceSparkBusy = false;

  async function runGraceForgeSpark(
    mode: "status" | "app" | "video" | "research" | "wealth" | "healing" | "reset",
    customTopic?: string,
  ): Promise<void> {
    if (graceSparkBusy) return;
    graceSparkBusy = true;
    try {
      const topic = (customTopic ?? goal ?? "").trim();
      if (isDesktopRuntime) {
        graceSpark = await invoke<GraceForgeSparkReport>("run_grace_forge_spark", { mode, topic });
      } else {
        const curCount = (graceSpark?.forgedCount ?? 0) + (mode === "status" ? 0 : mode === "reset" ? -(graceSpark?.forgedCount ?? 0) : 1);
        const map: Record<string, [string, string, string]> = {
          app: ["交互网页工具", "宋瓷宣纸单文件应用 · 零依赖秒开 · 本地持久化状态 + 导出分享卡", "已生成产品骨架与验收清单"],
          video: ["东方美学短片", "2.39:1 胶片宽银幕分镜 · 五声音阶原声配乐 · 逐字动效字幕母带", "已排定 5 镜头黄金开场节奏"],
          research: ["深度研究选题", "痛点雷达 → 竞品矩阵 → 差异化定价 → 可证伪 MVP 验证方案", "已收敛高信噪比行动结论"],
          wealth: ["轻量变现飞轮", "¥39–¥199 高毛利数字交付包 · 小红书/闲鱼/私域三端成交话术", "已配齐成交落地页与引流钩子"],
          healing: ["道医五音疗愈", "子午流注经络调息 + 432Hz 宫商角徵羽音疗 + 三宝精气神充能", "已同步身心节律，适合创作前回血"],
        };
        const [archetype, blueprint, nextStep] = map[mode] ?? ["宋韵交互工具", "离线单文件 Web App + 5 张首图 + 全平台分发文案", "点选任意方向 0 ms 锻造蓝图"];
        graceSpark = {
          engine: "grace-0.3.8-web",
          dir: "browser",
          mode,
          topic: topic || archetype,
          archetype,
          blueprint,
          nextStep,
          forgedCount: Math.max(0, curCount),
          momentum: Math.min(100, 72 + curCount * 6),
          elapsedMs: 0,
        };
      }
      if (mode !== "status") {
        playHealingSfx("bowl");
      }
    } catch {
      // keep existing state
    } finally {
      graceSparkBusy = false;
    }
  }
</script>

<section class="forge-hero" class:life-mode={lifeMode} aria-label={lifeMode ? "日常生活总台" : "造物主工作台"}>
  <!-- Single Pure 1-Button Action Card -->
  <form
    class="one-button-box"
    onsubmit={(e) => {
      e.preventDefault();
      if (connected) {
        void executeOneButtonProduct();
      } else {
        void runGraceForgeSpark("app", goal.trim());
      }
    }}
  >
    <div class="input-and-btn">
      <input
        class="idea-input"
        type="text"
        bind:value={goal}
        disabled={running || cruiseBusy}
        placeholder="输入一句产品灵感；留空则自动发掘高潜机会并生成全套成品"
        aria-label="输入你的产品点子（可留空）"
      />
      <button class="giant-gold-btn" type="submit" disabled={running || cruiseBusy || graceSparkBusy}>
        {#if running}
          全自动生成中...
        {:else if !connected}
          Grace 锻造
        {:else if !goal.trim()}
          发掘并生成
        {:else}
          生成全套
        {/if}
      </button>
    </div>

    <div class="sub-bar">
      <span class="sub-hint">
        一次生成：<b>交互网页应用</b> · <b>1080p 母带视频</b> · <b>5 张封面图卡</b> · <b>全平台分发文案</b>
      </span>

      <details class="prefs-fold">
        <summary>质感与形态调校</summary>
        <div class="prefs-pop">
          <label>
            <span>指定产品形态：</span>
            <select bind:value={productArchetype} disabled={running}>
              {#each ARCHETYPE_OPTIONS as arch (arch.id)}
                <option value={arch.id}>{arch.label}</option>
              {/each}
            </select>
          </label>
          <label>
            <span>视频配音：</span>
            <select bind:value={language} disabled={running}>
              <option value="zh-CN">普通话配音</option>
              <option value="zh-HK">粤语配音</option>
            </select>
          </label>
          <label>
            <span>视频调色：</span>
            <select bind:value={colorGrade} onchange={handleColorGradeChange} disabled={running || !renderVideo}>
              <option value="obsidian_gold">黑金 Atelier</option>
              <option value="midnight_slate">午夜石板</option>
              <option value="cinema_teal_orange">青橙电影</option>
              <option value="clean_editorial">清透纪实</option>
              <option value="hk_neon_cinema">港风霓虹</option>
            </select>
          </label>
          <label>
            <span>字幕排版：</span>
            <select bind:value={subtitleStyle} disabled={running || !renderVideo}>
              <option value="editorial">纪实精排</option>
              <option value="karaoke">动态卡拉OK</option>
            </select>
          </label>
          <label class="chk">
            <input type="checkbox" bind:checked={renderVideo} disabled={running} />
            <span>同步生成 1080p 母带视频</span>
          </label>
        </div>
      </details>
    </div>
  </form>

  <div style="margin:10px 0 14px;padding:12px 14px;border-radius:14px;border:1px solid rgba(201,169,106,0.45);background:linear-gradient(135deg,rgba(246,241,231,0.92),rgba(236,244,239,0.9));display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
    <div style="min-width:220px;flex:1;">
      <strong style="color:#3f6659;font-size:13px;">Grace 灵感锻造炉 · 第 45 号 ELF（0 ms 离线直出蓝图）</strong>
      <div style="font-size:12px;color:#5d574c;margin-top:3px;">
        {#if graceSpark}
          <b>{graceSpark.topic}</b>（{graceSpark.archetype} · 势能 {graceSpark.momentum} · 累计 {graceSpark.forgedCount} 次 · {graceSpark.elapsedMs} ms）：{graceSpark.blueprint}
        {:else}
          点选任一方向，Grace 原生引擎 0 ms 生成产品骨架、分镜节奏或变现方案。
        {/if}
      </div>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:6px;">
      <button type="button" class="uh-mini-btn" style="padding:5px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7;color:#2c3531;cursor:pointer;font-size:12px;" disabled={graceSparkBusy} onclick={() => void runGraceForgeSpark("app")}>造交互工具</button>
      <button type="button" class="uh-mini-btn" style="padding:5px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7;color:#2c3531;cursor:pointer;font-size:12px;" disabled={graceSparkBusy} onclick={() => void runGraceForgeSpark("video")}>拍宣传短片</button>
      <button type="button" class="uh-mini-btn" style="padding:5px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7;color:#2c3531;cursor:pointer;font-size:12px;" disabled={graceSparkBusy} onclick={() => void runGraceForgeSpark("research")}>深研选题</button>
      <button type="button" class="uh-mini-btn" style="padding:5px 10px;border-radius:8px;border:1px solid rgba(201,169,106,0.55);background:#3f6659;color:#f6f1e7;cursor:pointer;font-size:12px;" disabled={graceSparkBusy} onclick={() => void runGraceForgeSpark("wealth")}>变现方案</button>
      <button type="button" class="uh-mini-btn" style="padding:5px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.35);background:#f6f1e7;color:#2c3531;cursor:pointer;font-size:12px;" disabled={graceSparkBusy} onclick={() => void runGraceForgeSpark("healing")}>东方疗愈</button>
    </div>
  </div>

  {#if running || cruiseBusy}
    <div class="step-progress" role="status">
      <div class="sp-item" class:active={activeRunStep >= 1}><b>1</b> <span>寻找高付费痛点并设计产品结构</span></div>
      <div class="sp-item" class:active={activeRunStep >= 2}><b>2</b> <span>编写交互软件、5张高清图卡与1080p成片</span></div>
      <div class="sp-item" class:active={activeRunStep >= 3}><b>3</b> <span>生成5大平台卖货文案并自动打开交付窗</span></div>
    </div>
  {/if}

  {#if errorMsg}
    <div class="err-bar" role="alert">{errorMsg}</div>
  {/if}
  {#if cruiseNotice}
    <div class="ok-bar" role="status">{cruiseNotice}</div>
  {/if}

  <!-- Latest Finished Product Quick Bar -->
  {#if latestReceipt?.stages?.wealth?.factory_id}
    <div class="latest-ready-strip">
      <div>
        <span class="ready-tag">最新成品就绪</span>
        <b>{latestReceipt.goal}</b>
      </div>
      <div class="ready-btns">
        <button
          type="button"
          class="btn-gold-sm"
          onclick={() => openDeliveryModal(latestReceipt?.stages.wealth.factory_id, "app")}
        >
          打开交互预览
        </button>
        <button
          type="button"
          class="btn-outline-sm"
          onclick={() => openDeliveryModal(latestReceipt?.stages.wealth.factory_id, "sell")}
        >
          复制分发文案
        </button>
        <button
          type="button"
          class="btn-outline-sm"
          onclick={() => handleQuickOpenFolder(latestReceipt?.stages.wealth.factory_id)}
        >
          📂 打开本地文件夹
        </button>
      </div>
    </div>
  {/if}

  <!-- 3 Simple Opportunity Cards + Unmanned Autopilot Switch -->
  <div class="ideas-section">
    <div class="ideas-head">
      <div>
        <h2>🧭 选一张卡片，直接做成成品</h2>
        <p>也可以打开右侧「无人值守自动连造」，让软件在后台自己找机会帮你攒成品。</p>
      </div>
      <div class="ideas-actions">
        <button
          type="button"
          class="autopilot-pill"
          class:on={autopilotEnabled}
          disabled={!connected || running || cruiseBusy}
          onclick={toggleAutopilot}
        >
          {autopilotEnabled ? "🟢 无人值守自动连造：运行中" : "⚪ 开启无人值守自动连造"}
        </button>
        <button
          type="button"
          class="shuffle-btn"
          disabled={!connected || loadingBoard}
          onclick={shuffleOpportunities}
        >
          {loadingBoard ? "刷新中..." : "🔄 换 3 个赚钱机会"}
        </button>
      </div>
    </div>

    {#if oppBoard}
      <div class="opp-3-grid">
        {#each oppBoard.opportunities.slice(0, 3) as card (card.id)}
          <div class="simple-opp-card">
            <div class="soc-top">
              <span class="soc-type">{card.archetype_badge}</span>
              <span class="soc-price">建议售价 ¥{card.suggested_price_cny}</span>
            </div>
            <h3>{card.title}</h3>
            <p>{card.plain_why}</p>
            <button
              type="button"
              class="soc-go-btn"
              disabled={running || cruiseBusy || !connected}
              onclick={() => launchFromCard(card)}
            >
              做成全套
            </button>
          </div>
        {/each}
      </div>
    {/if}
  </div>

  <!-- Compact Omni Create & Monetize Panel -->
  <div class="unworry-hero" class:uh-night={atelierNight} class:uh-realm-play={magicRealm === "play"} class:uh-realm-grow={magicRealm === "grow"} class:uh-realm-biz={magicRealm === "biz"}>
    <div class="uh-head-row">
      <div class="uh-copy">
        <strong>神奇的按钮 · 趣玩 → 精进 → 成事</strong>
        <span>先因为好玩打开，再切磋沉淀，最后顺势变现。</span>
      </div>
      <div class="uh-realm-tabs" role="tablist" aria-label="三境切换">
        <button type="button" class="uh-realm-tab" class:active={magicRealm === "play"} onclick={() => switchMagicRealm("play")}>趣玩</button>
        <button type="button" class="uh-realm-tab" class:active={magicRealm === "grow"} onclick={() => switchMagicRealm("grow")}>精进</button>
        <button type="button" class="uh-realm-tab" class:active={magicRealm === "biz"} onclick={() => switchMagicRealm("biz")}>成事</button>
        <button type="button" class="uh-realm-tab uh-util-tab" class:active={globalRainOn} onclick={toggleGlobalRain} title="快捷键 R（随三境自动切换声景）">{globalRainOn ? `♪ ${REALM_AUDIO_CFG[magicRealm].label}` : "♪ 随境声景"}</button>
        <button type="button" class="uh-realm-tab uh-util-tab" class:active={wuyinPlaying || wuyinOpen} onclick={() => { wuyinOpen = true; playHealingSfx("bowl"); }} title="五音古乐疗愈 · 宫商角徵羽">♪ 五音药乐</button>
        <button type="button" class="uh-realm-tab uh-util-tab" class:active={maintenanceOpen} onclick={() => { maintenanceOpen = true; playHealingSfx("click"); }} title="打开作品文件夹与清理缓存">器物养护</button>
        <button type="button" class="uh-realm-tab uh-util-tab" onclick={toggleAtelierNight} title="快捷键 D">{atelierNight ? "☀ 暖昼" : "◐ 夜幕"}</button>
        <button type="button" class="uh-realm-tab uh-util-tab" onclick={exportAtelierScrollPng}>拼长卷</button>
      </div>
    </div>
    <div class="uh-grid-covers">
      {#if magicRealm === "play"}
        <button type="button" class="uh-card uh-c-beat" disabled={!canOpenMagicStudio()} onclick={() => openMagic("beat_canvas", "音画节拍", "calm_warm", "纯本地鼓机与青黛声谱实时共振，直出 6 秒有声 WebM 短视频或封面 PNG。")}>
          <strong>音画节拍</strong>
          <span>声光节拍器</span>
        </button>
        <button type="button" class="uh-card uh-c-kinetic" disabled={!canOpenMagicStudio()} onclick={() => openMagic("kinetic_card", "动态金句", "calm_warm", "60fps 影院逐字入画与五声音阶原声，直出 5 秒有声动效视频或剧照 PNG。")}>
          <strong>动态金句</strong>
          <span>影院动效卡</span>
        </button>
        <button type="button" class="uh-card uh-c-soundscape" disabled={!canOpenMagicStudio()} onclick={() => openMagic("soundscape_mix", "声景白噪台", "calm_warm", "纯本地实时合成细雨、壁炉、颂钵与 Alpha 脑波，点开即听。")}>
          <strong>声景白噪</strong>
          <span>白噪调音台</span>
        </button>
        <button type="button" class="uh-card uh-c-vinyl" disabled={!canOpenMagicStudio()} onclick={() => openMagic("audio_alchemy", "声纹唱片台", "calm_warm", "旋转黑胶同步金绿径向声谱，支持合成与麦克风实录，直出黑胶声纹 PNG。")}>
          <strong>声纹唱片</strong>
          <span>声波唱片机</span>
        </button>
        <button type="button" class="uh-card uh-c-canto" disabled={!canOpenMagicStudio()} onclick={() => openMagic("canto_cinema", "粤影台词馆", "calm_warm", "挑一句经典粤语对白，四种港片胶片调色，听声试读并直出 2.39:1 宽银幕剧照。")}>
          <strong>粤影台词</strong>
          <span>港片台词卡</span>
        </button>
        <button type="button" class="uh-card uh-c-lut" disabled={!canOpenMagicStudio()} onclick={() => openMagic("color_lut", "胶片调色台", "calm_warm", "上传照片或用暗房样片，五套像素级胶片滤镜实时对比，直出 2.39:1 剧照 PNG。")}>
          <strong>胶片调色</strong>
          <span>电影级调色</span>
        </button>
      {:else if magicRealm === "grow"}
        <button type="button" class="uh-card uh-c-zenpulse" disabled={!canOpenMagicStudio()} onclick={() => openMagic("zen_pulse", "声光呼吸", "calm_warm", "青黛琥珀光环同步 6Hz 双耳节拍与潮汐白噪，直出静心印记卡 PNG。")}>
          <strong>声光呼吸</strong>
          <span>视听减压仪</span>
        </button>
        <button type="button" class="uh-card uh-c-prompter" disabled={!canOpenMagicStudio()} onclick={() => openMagic("voice_prompter", "口播提词台", "calm_warm", "写好台词调好语速，倒计时听声开滚，边看边录并当场回听。")}>
          <strong>口播提词</strong>
          <span>提词录回听</span>
        </button>
        <button type="button" class="uh-card uh-c-spar" disabled={!canOpenMagicStudio()} onclick={() => openMagic("idea_spar", "观点切磋台", "calm_warm", "切换极客、架构师、客户视角过两招，直出可发群探讨的观点卡 PNG。")}>
          <strong>观点切磋</strong>
          <span>极客切磋台</span>
        </button>
        <button type="button" class="uh-card uh-c-oss" disabled={!canOpenMagicStudio()} onclick={() => openMagic("oss_radar", "开源平替库", "calm_warm", "勾掉付费订阅换成本地开源神器，实时算出年度白嫖省钱额并直出战报图。")}>
          <strong>开源平替</strong>
          <span>白嫖开源库</span>
        </button>
        <button type="button" class="uh-card uh-c-compass" disabled={!canOpenMagicStudio()} onclick={() => openMagic("gpu_bench", "算力罗盘", "calm_warm", "选好显卡、模型与量化，秒算显存占用与生成速度，直出 llama-server 启动命令与配置卡 PNG。")}>
          <strong>算力罗盘</strong>
          <span>显存算力算</span>
        </button>
        <button type="button" class="uh-card uh-c-forge" disabled={!canOpenMagicStudio()} onclick={() => openMagic("prompt_forge", "提示词炉", "calm_warm", "为本地开源模型锻造高信噪比 System+User 提示词，防幻觉约束直出规格卡 PNG。")}>
          <strong>提示词炉</strong>
          <span>极客提示炉</span>
        </button>
      {:else}
        <button type="button" class="uh-card uh-c-dealcard" onclick={() => (dealCardOpen = true)}>
          <strong>成交海报</strong>
          <span>直出成交图</span>
        </button>
        <button type="button" class="uh-card uh-c-profit" disabled={!canOpenMagicStudio()} onclick={() => openMagic("profit_lab", "利润定价器", "trust_light", "算清再报价：输入成本、人工、平台抽成和售价，马上算出单件净利、净利率和回本单量。")}>
          <strong>利润定价</strong>
          <span>算净利定价</span>
        </button>
        <button type="button" class="uh-card uh-c-followup" disabled={!canOpenMagicStudio()} onclick={() => openMagic("client_followup", "客户跟进板", "trust_light", "记下意向客户、报价和跟进日期，到期提醒配对应阶段话术，复制即发微信。")}>
          <strong>客户跟进</strong>
          <span>跟进不漏单</span>
        </button>
        <button type="button" class="uh-card uh-c-receipt" disabled={!canOpenMagicStudio()} onclick={() => openMagic("payment_receipt", "收款确认单", "trust_light", "填好总额和本次收款，自动算出待收尾款，直接复制微信确认话术或转成高清凭证图。")}>
          <strong>收款确认</strong>
          <span>定金尾款单</span>
        </button>
        <button type="button" class="uh-card uh-c-delivery" disabled={!canOpenMagicStudio()} onclick={() => openMagic("delivery_check", "交付验收单", "calm_warm", "按场景选清单，逐项勾选带轻柔提示音，全部通过直接发客户验收或转成交卡。")}>
          <strong>交付验收</strong>
          <span>听声核验单</span>
        </button>
        <button type="button" class="uh-card uh-c-campaign" disabled={!canOpenMerchantCampaign()} onclick={openMerchantCampaign}>
          <strong>商家活动</strong>
          <span>门店拓客卡</span>
        </button>
      {/if}
    </div>
    <div class="uh-flow-strip" aria-label="三境心流直通">
      <span class="uh-flow-lbl">顺势心流</span>
      <button type="button" class="uh-flow-chip" disabled={!canOpenMagicStudio()} onclick={() => { magicRealm = "play"; openMagic("beat_canvas", "音画节拍", "calm_warm", "纯本地鼓机与青黛声谱实时共振，直出 6 秒有声 WebM 短视频或封面 PNG。"); }}>音画节拍 → 动态金句 → 海报</button>
      <button type="button" class="uh-flow-chip" disabled={!canOpenMagicStudio()} onclick={() => { magicRealm = "play"; openMagic("canto_cinema", "粤影台词馆", "calm_warm", "挑一句经典粤语对白，四种港片胶片调色，听声试读并直出 2.39:1 宽银幕剧照。"); }}>港片台词 → 口播 → 海报</button>
      <button type="button" class="uh-flow-chip" disabled={!canOpenMagicStudio()} onclick={() => { magicRealm = "grow"; openMagic("oss_radar", "开源平替库", "calm_warm", "勾掉付费订阅换成本地开源神器，实时算出年度白嫖省钱额并直出战报图。"); }}>开源平替 → 切磋 → 算力</button>
      <button type="button" class="uh-flow-chip" disabled={!canOpenMagicStudio()} onclick={() => { magicRealm = "play"; openMagic("audio_alchemy", "声纹唱片台", "calm_warm", "旋转黑胶同步金绿径向声谱，支持合成与麦克风实录，直出黑胶声纹 PNG。"); }}>声纹唱片 → 调色 → 海报</button>
      {#if atelierStatus}<span class="uh-flow-st">{atelierStatus}</span>{/if}
    </div>
    <div class="uh-btns">
      <button type="button" class="uh-btn uh-pill" disabled={!canOpenMagicStudio()} onclick={() => openMagic("inspiration_draw", "灵感抽签台", "calm_warm", "摇出极客黑科技、开源白嫖、粤语影视或 ASMR 灵感签，直出日签图并顺流送去口播或切磋。")}>灵感抽签</button>
      <button type="button" class="uh-btn uh-pill" disabled={!canOpenMagicStudio()} onclick={() => openMagic("gift_card_studio", "送礼神卡", "social_pop", "给你准备了一张专属惊喜卡，点开就能拆信封看隐藏彩蛋。")}>送礼神卡</button>
      <button type="button" class="uh-btn uh-pill" disabled={!canOpenMagicStudio()} onclick={() => openMagic("date_night_wheel", "约会神策", "social_pop", "今晚安排好了，别再纠结吃啥去哪，直接按这张路线卡走！")}>约会神策</button>
      <button type="button" class="uh-btn uh-pill" disabled={!canOpenMagicStudio()} onclick={() => openMagic("fest_redpacket_game", "节日炸场", "social_pop", "来刮一张节日幸运卡，看看今晚谁手气最旺！")}>节日炸场</button>
      <button type="button" class="uh-btn uh-pill" disabled={!canOpenMagicStudio()} onclick={() => openMagic("destiny_soul_card", "人格高光卡", "calm_warm", "刚测出我的灵魂高光卡，五维雷达图和签诗太准了。")}>人格高光</button>
    </div>
  </div>

  <div class="quick-ready-bar" aria-label="拿来即用高频快捷栏">
    <span class="qr-label">拿来即用</span>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("meal")}>今天吃啥</button>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("eq")}>高情商回</button>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("worth")}>值不值</button>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("relax")}>解压呼吸</button>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("promo")}>发圈文案</button>
    <button type="button" class="qr-btn" disabled={!connected} onclick={() => quickShortcut("report")}>今日复盘</button>
  </div>

  {#if favTools.length > 0 || recentTools.length > 0 || serverRecentKits.length > 0}
    <div class="quick-ready-bar quick-saved-bar" aria-label="常用收藏与最近打开">
      {#if recentTools.length > 0}
        <button type="button" class="qr-btn qr-active" onclick={() => { const rt = recentTools[0]; openKitModal([{ id: rt.id, slug: rt.slug, title: rt.title, theme: rt.theme, url: fullUrl(rt.url), copyText: rt.copyText }], 0); }}>接着用：{recentTools[0].title}</button>
      {/if}
      {#if favTools.length > 0}
        <span class="qr-label">★ 常用</span>
        {#each favTools as ft (ft.id)}
          <button type="button" class="qr-btn" onclick={() => openKitModal([{ id: ft.id, slug: ft.slug, title: ft.title, theme: ft.theme, url: fullUrl(ft.url), copyText: ft.copyText }], 0)}>{ft.title}</button>
        {/each}
      {:else if recentTools.length > 0}
        <span class="qr-label">最近</span>
        {#each recentTools.slice(0, 4) as rt (rt.id)}
          <button type="button" class="qr-btn" onclick={() => openKitModal([{ id: rt.id, slug: rt.slug, title: rt.title, theme: rt.theme, url: fullUrl(rt.url), copyText: rt.copyText }], 0)}>{rt.title}</button>
        {/each}
      {/if}
      {#if serverRecentKits.length > 0}
        <button type="button" class="qr-btn" onclick={() => openKitModal(serverRecentKits.map((k) => ({ id: `${k.title}-${k.updated_at}`, title: `${k.title}（${k.updated_at}）`, url: fullUrl(k.preview_url) })), 0)}>历史生成 ({serverRecentKits.length})</button>
      {/if}
    </div>
  {/if}

  <details class="omni-fold">
    <summary class="omni-fold-sum">需要整套生成？点这里展开（变现 / 解压 / 造界 / 日常 20 合 1）</summary>
  <div class="omni-atelier-card" aria-label="全形态创作">
    <div class="omni-head">
      <div>
                <h3>全形态创作</h3>
      </div>
      <div class="omni-head-actions">
        <button type="button" class="link-pill" disabled={!connected || omniRadarBusy} onclick={refreshOmniRadar}>
          {omniRadarBusy ? "调研中…" : "刷新自主热榜"}
        </button>
        <button type="button" class="link-pill" onclick={() => (omniAutoResearch = !omniAutoResearch)}>
          {omniAutoResearch ? "模式：自主调研" : "模式：自填灵感"}
        </button>
      </div>
    </div>

    <div class="omni-formats">
      <button type="button" class="omni-chip" class:active={omniScenario === "free"} onclick={() => (omniScenario = "free")}>自由 / 热榜</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "holiday"} onclick={() => (omniScenario = "holiday")}>节日节点</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "relationship_gift"} onclick={() => (omniScenario = "relationship_gift")}>送礼约会</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "hobby_monetize"} onclick={() => (omniScenario = "hobby_monetize")}>爱好变现</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "career_resume"} onclick={() => (omniScenario = "career_resume")}>求职面试</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "local_biz_promo"} onclick={() => (omniScenario = "local_biz_promo")}>小店获客</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "family_study"} onclick={() => (omniScenario = "family_study")}>家庭学习</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "solo_stage"} onclick={() => (omniScenario = "solo_stage")}>单身阶段</button>
      <button type="button" class="omni-chip" class:active={omniScenario === "clarity_compass"} onclick={() => (omniScenario = "clarity_compass")}>迷茫破局</button>
    </div>

    {#if omniScenario === "solo_stage"}
      <div class="omni-formats">
        <button type="button" class="omni-chip" class:active={omniSoloStage === "icebreak"} onclick={() => (omniSoloStage = "icebreak")}>破冰拓圈</button>
        <button type="button" class="omni-chip" class:active={omniSoloStage === "dating_prep"} onclick={() => (omniSoloStage = "dating_prep")}>约会急救</button>
        <button type="button" class="omni-chip" class:active={omniSoloStage === "self_upgrade"} onclick={() => (omniSoloStage = "self_upgrade")}>独处搞钱</button>
        <button type="button" class="omni-chip" class:active={omniSoloStage === "solo_living"} onclick={() => (omniSoloStage = "solo_living")}>独居省心</button>
      </div>
    {/if}

    {#if omniScenario === "clarity_compass"}
      <div class="omni-formats">
        <button type="button" class="omni-chip" class:active={omniClarityBlocker === "no_direction"} onclick={() => (omniClarityBlocker = "no_direction")}>没方向</button>
        <button type="button" class="omni-chip" class:active={omniClarityBlocker === "side_hustle"} onclick={() => (omniClarityBlocker = "side_hustle")}>想搞副业</button>
        <button type="button" class="omni-chip" class:active={omniClarityBlocker === "career_pivot"} onclick={() => (omniClarityBlocker = "career_pivot")}>怕转错行</button>
        <button type="button" class="omni-chip" class:active={omniClarityBlocker === "procrastination"} onclick={() => (omniClarityBlocker = "procrastination")}>总拖延</button>
      </div>
    {/if}

    <div class="omni-input-row">
      {#if omniScenario !== "free"}
        <input
          type="text"
          class="omni-input"
          bind:value={omniScenarioKeyword}
          placeholder={omniScenario === "holiday" ? "输入节日名（如 元旦 / 情人节 / 母亲节，可留空）" : omniScenario === "relationship_gift" ? "输入送礼对象（如 伴侣 / 父母 / 客户）" : omniScenario === "career_resume" ? "输入目标岗位（如 产品经理 / 运营 / 前端）" : omniScenario === "local_biz_promo" ? "输入店类（如 咖啡店 / 美业 / 健身 / 维修）" : omniScenario === "family_study" ? "输入年级或目标（如 初一 / 习惯打卡）" : omniScenario === "solo_stage" ? "可选补充关键词（如 城市 / 兴趣 / 技能方向，可留空）" : omniScenario === "clarity_compass" ? "可选填写擅长或常被问到的事（如 做表格 / 写文案 / 装机，可留空）" : "输入爱好名（如 咖啡 / 摄影 / 露营 / 烘焙）"}
        />
      {:else}
        <input
          type="text"
          class="omni-input"
          bind:value={omniIdea}
          placeholder={omniAutoResearch ? "留空则自动选热榜 Top 1，也可直接填入灵感覆盖…" : "输入你的选题或变现灵感…"}
        />
      {/if}
      <button type="button" class="omni-go" disabled={!connected || omniCreateBusy} onclick={triggerOmniCreate}>
        {omniCreateBusy ? "生成中…" : "产出资产"}
      </button>
    </div>

    <div class="omni-formats">
      <button type="button" class="omni-chip" class:active={omniFormats.includes("carousel")} onclick={() => toggleOmniFormat("carousel")}>图文卡片 (3:4)</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("podcast")} onclick={() => toggleOmniFormat("podcast")}>双人播客</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("video_assets")} onclick={() => toggleOmniFormat("video_assets")}>视频资产包</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("report")} onclick={() => toggleOmniFormat("report")}>深度简报</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("ebook")} onclick={() => toggleOmniFormat("ebook")}>EPUB 电子书</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("landing_geo")} onclick={() => toggleOmniFormat("landing_geo")}>GEO 落地页</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("newsletter")} onclick={() => toggleOmniFormat("newsletter")}>邮件漏斗</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("affiliate_compare")} onclick={() => toggleOmniFormat("affiliate_compare")}>对比评测</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("product_kit")} onclick={() => toggleOmniFormat("product_kit")}>可售产品包</button>
      <button type="button" class="omni-chip" class:active={omniFormats.includes("chat_delivery")} onclick={() => toggleOmniFormat("chat_delivery")}>群发与交付</button>
    </div>

    {#if omniRadarIdeas.length > 0}
      <div class="omni-radar-list">
        {#each omniRadarIdeas as idea (idea.topic)}
          <button
            type="button"
            class="omni-radar-pill"
            onclick={() => {
              omniIdea = idea.topic;
              omniAutoResearch = false;
            }}
          >
            <span class="omni-score">{idea.composite_score.toFixed(0)}</span>
            <span>{idea.topic}</span>
          </button>
        {/each}
      </div>
    {/if}

    {#if omniError}
      <div class="omni-error" role="alert">{omniError}</div>
    {/if}

    {#if omniResult}
      <div class="omni-summary">
        <b>已生成：{omniResult.topic}</b>
        <div class="omni-metrics">
          {#if omniResult.outputs?.carousel}
            <span>图文卡片 {omniResult.outputs.carousel.card_count ?? 0} 张</span>
          {/if}
          {#if omniResult.outputs?.podcast}
            <span>播客 {omniResult.outputs.podcast.turns ?? 0} 轮 · {Math.round(omniResult.outputs.podcast.estimated_total_seconds ?? 0)}s</span>
          {/if}
          {#if omniResult.outputs?.video_assets?.hyperframes}
            <span>动态分镜 {omniResult.outputs.video_assets.hyperframes.scene_count ?? 0} 个</span>
          {/if}
          {#if omniResult.outputs?.video_assets?.covers}
            <span>双封面 {omniResult.outputs.video_assets.covers.status === "generated" ? "已就绪" : "规格就绪"}</span>
          {/if}
          {#if typeof omniResult.outputs?.video_assets?.publish_blocked_count === "number" && omniResult.outputs.video_assets.publish_blocked_count > 0}
            <span>待扫码平台 {omniResult.outputs.video_assets.publish_blocked_count} 个</span>
          {/if}
          {#if omniResult.outputs?.ebook}
            <span>EPUB {omniResult.outputs.ebook.chapter_count ?? 0} 章</span>
          {/if}
          {#if omniResult.outputs?.landing_geo}
            <span>GEO 落地页 + llms.txt</span>
          {/if}
          {#if omniResult.outputs?.newsletter}
            <span>邮件漏斗 {omniResult.outputs.newsletter.sequence_count ?? 0} 封</span>
          {/if}
          {#if omniResult.outputs?.affiliate_compare}
            <span>对比方案 {omniResult.outputs.affiliate_compare.offer_count ?? 0} 档</span>
          {/if}
          {#if omniResult.outputs?.product_kit}
            <span>SOP {omniResult.outputs.product_kit.sop_step_count ?? 0} 步</span>
            <span>ROI 测算器就绪</span>
            <span>报价 {omniResult.outputs.product_kit.offer_tier_count ?? 3} 档</span>
            <span>自检分 {omniResult.outputs.product_kit.readiness_score ?? 0}/100</span>
          {/if}
          {#if omniResult.outputs?.chat_delivery}
            <span>微信/飞书/钉钉就绪</span>
            <span>话术 {omniResult.outputs.chat_delivery.script_count ?? 0} 条</span>
            <span>交付台账 {omniResult.outputs.chat_delivery.table_row_count ?? 0} 行</span>
          {/if}
          {#if omniResult.delivery_package?.zip_path}
            <span>总包 {omniResult.delivery_package.zip_file_count ?? 0} 文件 · {Math.max(1, Math.round((omniResult.delivery_package.zip_bytes ?? 0) / 1024))}KB</span>
            <span>7天排期就绪</span>
            <span>体检：风险 {omniResult.delivery_package.compliance_summary?.risk_hit_count ?? 0} / 占位 {omniResult.delivery_package.compliance_summary?.placeholder_hit_count ?? 0}</span>
          {/if}
        </div>
        <small class="omni-path">{omniResult.bundle_path}</small>
      </div>
    {/if}

    {#if suiteTab === "hobby" || hobbySuiteResult}
      <div class="hobby-suite-panel" aria-label="爱好变现 10 件套">
        <div class="hobby-suite-head">
          <div>
                        <strong>爱好变现 10 件</strong>
          </div>
          <div class="hobby-suite-controls">
            <select class="hs-mini-sel" aria-label="爱好变现皮肤" bind:value={hobbyTheme}>
              {#each SCENE_THEMES as th (th.id)}
                <option value={th.id}>{th.label}</option>
              {/each}
            </select>
            <label class="hs-mini">
              客单 $
              <input type="number" min="1" max="9999" bind:value={hobbySuitePrice} />
            </label>
            <label class="hs-mini">
              月单
              <input type="number" min="1" max="99999" bind:value={hobbySuiteSales} />
            </label>
            <button
              type="button"
              class="hobby-suite-btn"
              disabled={!connected || hobbySuiteBusy}
              onclick={triggerHobbySuite}
            >
              {hobbySuiteBusy ? "正在生成 10 个模块…" : "生成10件套"}
            </button>
          </div>
        </div>

        {#if hobbySuiteResult}
          <div class="hobby-suite-meta">
            <span>爱好：{hobbySuiteResult.hobby}</span>
            <span>产物：{hobbySuiteResult.module_count} 个真实模块</span>
            <span>
              净到手最高：{hobbySuiteResult.best_payment_platform.platform}（${hobbySuiteResult.best_payment_platform.monthly_net.toFixed(2)}/月 · 综合费率 {hobbySuiteResult.best_payment_platform.effective_fee_pct}%）
            </span>
            <span>体积：{Math.max(1, Math.round(hobbySuiteResult.zip_bytes / 1024))} KB</span>
          </div>
          <div class="hobby-suite-grid">
            {#each hobbySuiteResult.modules as mod (mod.id)}
              <div class="hs-card">
                <div class="hs-card-top">
                  <span class="hs-num">#{String(mod.id).padStart(2, "0")}</span>
                  <strong class="hs-title">{mod.name}</strong>
                  <span class="hs-size">{Math.max(1, Math.round(mod.bytes / 1024))} KB</span>
                </div>
                <p class="hs-desc">{mod.summary}</p>
                <div class="hs-foot">
                  <span class="hs-file">{Math.max(1, Math.round(mod.bytes / 1024))} KB</span>
                  {#if mod.preview_url}<button type="button" class="hs-copy-btn" onclick={() => openSingleUrl(mod.name, mod.preview_url, hobbySuiteResult?.copy_text, mod.download_url)}>打开就能用</button>{/if}
                </div>
              </div>
            {/each}
          </div>
          {#if hobbySuiteResult.promo_copies?.length}
            <div class="hobby-suite-grid">
              {#each hobbySuiteResult.promo_copies as pc (pc.channel)}
                <div class="hs-card">
                  <div class="hs-card-top">
                    <strong class="hs-title">{pc.channel}</strong>
                    <button type="button" class="hs-copy-btn" onclick={() => copyText(pc.text, pc.channel)}>复制</button>
                  </div>
                  <p class="hs-desc" style="white-space:pre-line">{pc.text}</p>
                </div>
              {/each}
            </div>
          {/if}
          <div class="row-actions">
            {#if hobbySuiteResult.preview_url}
              <button type="button" class="hs-copy-btn" onclick={() => openHobbyList(0)}>打开套件</button>
            {/if}
            {#if hobbySuiteResult.copy_text}
              <button type="button" class="hs-copy-btn" onclick={() => copyText(hobbySuiteResult?.copy_text || "", "推广文案")}>复制结果</button>
            {/if}
            <button
              type="button"
              class="hs-copy-btn suite-cinema-btn"
              disabled={suiteVideoBusy}
              onclick={() => recordSuiteCinema("hobby", hobbySuiteResult?.hobby || "爱好变现套件", `${hobbySuiteResult?.module_count ?? 0} 件离线作品集`, (hobbySuiteResult?.modules || []).slice(0, 4).map((m) => m.name))}
            >{suiteVideoBusy && suiteVideoKey === "hobby" ? `直出 ${suiteVideoProgress}%` : "直出宣传片"}</button>
          </div>
          {#if suiteVideoKey === "hobby" && suiteVideoUrl}
            <div class="suite-cinema-box">
              <!-- svelte-ignore a11y_media_has_caption -->
              <video src={suiteVideoUrl} controls autoplay loop playsinline class="suite-cinema-video"></video>
              <div class="suite-cinema-bar">
                <a class="hs-copy-btn" href={suiteVideoUrl} download="爱好变现宣传片.webm">保存 .webm</a>
                <button type="button" class="hs-copy-btn" onclick={clearSuiteVideo}>收起</button>
              </div>
            </div>
          {/if}
        {/if}
      </div>
    {/if}

    <div class="suite-switcher" role="tablist" aria-label="更多工具箱">
      <span class="qr-label">更多</span>
      <button type="button" role="tab" aria-selected={suiteTab === "daily"} class="qr-btn" class:qr-active={suiteTab === "daily"} onclick={() => (suiteTab = suiteTab === "daily" ? "none" : "daily")}>日常 20 合 1</button>
      <button type="button" role="tab" aria-selected={suiteTab === "hobby"} class="qr-btn" class:qr-active={suiteTab === "hobby"} onclick={() => (suiteTab = suiteTab === "hobby" ? "none" : "hobby")}>爱好变现</button>
      <button type="button" role="tab" aria-selected={suiteTab === "joy"} class="qr-btn" class:qr-active={suiteTab === "joy"} onclick={() => (suiteTab = suiteTab === "joy" ? "none" : "joy")}>解压爽感</button>
      <button type="button" role="tab" aria-selected={suiteTab === "wow"} class="qr-btn" class:qr-active={suiteTab === "wow"} onclick={() => (suiteTab = suiteTab === "wow" ? "none" : "wow")}>一念造界</button>
      <button type="button" role="tab" aria-selected={suiteTab === "loop"} class="qr-btn" class:qr-active={suiteTab === "loop"} onclick={() => (suiteTab = suiteTab === "loop" ? "none" : "loop")}>跟进与习惯</button>
    </div>

    {#if suiteTab === "joy" || joyResult}
    <div class="hobby-suite-panel" class:joy-pulse={joyPulse} aria-label="解压包爽">
      <div class="hobby-suite-head">
        <div>
                    <strong>解压包爽（10 个离线交互模块）</strong>
        </div>
        <div class="hobby-suite-controls">
          <select class="hs-mini-sel" aria-label="解压包爽皮肤" bind:value={joyTheme}>
            {#each SCENE_THEMES as th (th.id)}
              <option value={th.id}>{th.label}</option>
            {/each}
          </select>
          <button
            type="button"
            class="hobby-suite-btn"
            disabled={!connected || joyBusy}
            onclick={triggerJoySuite}
          >
            {joyBusy ? "正在装配爽感…" : "开启爽感"}
          </button>
        </div>
      </div>
      <div class="omni-formats">
        {#each ["累了想回血", "想立刻进心流", "刚搞定大事", "焦虑想解压"] as m (m)}
          <button type="button" class="omni-chip" class:active={joyMood === m} onclick={() => (joyMood = m)}>{m}</button>
        {/each}
      </div>
      {#if joyResult}
        <div class="hobby-suite-meta">
          <span>状态：{joyResult.mood}</span>
          <span>模块：{joyResult.module_count} 个离线可开</span>
          <span>体积：{Math.max(1, Math.round(joyResult.zip_bytes / 1024))} KB</span>
        </div>
        <div class="hobby-suite-grid">
          {#each joyResult.modules as mod (mod.id)}
            <div class="hs-card">
              <div class="hs-card-top">
                <span class="hs-num">#{String(mod.id).padStart(2, "0")}</span>
                <strong class="hs-title">{mod.name}</strong>
                <span class="hs-size">{Math.max(1, Math.round(mod.bytes / 1024))} KB</span>
              </div>
              <p class="hs-desc">爽点：{mod.pain_joy} · {mod.summary}</p>
              <div class="hs-foot">
                <span class="hs-file">{mod.file}</span>
                <a href={mod.github_url} target="_blank" rel="noreferrer">{mod.github_ref}</a>
              </div>
            </div>
          {/each}
        </div>
        <div class="row-actions">
          {#if joyResult.preview_url}
            <button type="button" class="hs-copy-btn" onclick={() => openJoyList(0)}>打开体验</button>
          {/if}
          {#if joyResult.copy_text}
            <button type="button" class="hs-copy-btn" onclick={() => copyText(joyResult?.copy_text || "", "今日放松小结")}>复制结果</button>
          {/if}
          <button
            type="button"
            class="hs-copy-btn suite-cinema-btn"
            disabled={suiteVideoBusy}
            onclick={() => recordSuiteCinema("joy", "解压包爽", joyResult?.mood || "即刻回血", (joyResult?.modules || []).slice(0, 4).map((m) => m.name))}
          >{suiteVideoBusy && suiteVideoKey === "joy" ? `直出 ${suiteVideoProgress}%` : "直出宣传片"}</button>
        </div>
        {#if suiteVideoKey === "joy" && suiteVideoUrl}
          <div class="suite-cinema-box">
            <!-- svelte-ignore a11y_media_has_caption -->
            <video src={suiteVideoUrl} controls autoplay loop playsinline class="suite-cinema-video"></video>
            <div class="suite-cinema-bar">
              <a class="hs-copy-btn" href={suiteVideoUrl} download="解压爽感宣传片.webm">保存 .webm</a>
              <button type="button" class="hs-copy-btn" onclick={clearSuiteVideo}>收起</button>
            </div>
          </div>
        {/if}
      {/if}
    </div>

    {/if}

    {#if suiteTab === "wow" || wowResult}
    <div class="hobby-suite-panel" aria-label="一念造界交互宝藏舱">
      <div class="hobby-suite-head">
        <div>
                    <strong>一念造界 · 9 个互动小工具</strong>
        </div>
        <div class="hobby-suite-controls">
          <select class="hs-mini-sel" aria-label="一念造界皮肤" bind:value={wowTheme}>
            {#each SCENE_THEMES as th (th.id)}
              <option value={th.id}>{th.label}</option>
            {/each}
          </select>
          <input
            type="text"
            class="omni-input"
            style="width:190px;padding:6px 10px"
            bind:value={wowTopic}
            placeholder="输入任意词，如 量子计算 / 咖啡创业"
          />
          <button
            type="button"
            class="hobby-suite-btn"
            disabled={!connected || wowBusy}
            onclick={triggerWowUniverse}
          >
            {wowBusy ? "正在造界…" : "⚡ 一念造界"}
          </button>
        </div>
      </div>
      {#if wowResult}
        <div class="hobby-suite-meta">
          <span>主题：{wowResult.topic}</span>
          <span>神器：{wowResult.module_count} 个 + 星舰总控台</span>
          <span>体积：{Math.max(1, Math.round(wowResult.zip_bytes / 1024))} KB</span>
        </div>
        <div class="hobby-suite-grid">
          {#each wowResult.modules as mod (mod.id)}
            <div class="hs-card">
              <div class="hs-card-top">
                <span class="hs-num">#{String(mod.id).padStart(2, "0")}</span>
                <strong class="hs-title">{mod.name}</strong>
                <span class="hs-size">{Math.max(1, Math.round(mod.bytes / 1024))} KB</span>
              </div>
              <p class="hs-desc">{mod.summary}</p>
              <div class="hs-foot">
                <span class="hs-file">{mod.file}</span>
                <a href={mod.github_url} target="_blank" rel="noreferrer">{mod.github_ref}</a>
              </div>
            </div>
          {/each}
        </div>
        <div class="row-actions">
          {#if wowResult.preview_url}
            <button type="button" class="hs-copy-btn" onclick={() => openSingleUrl(`总控星舰舱 · ${wowResult?.topic}`, wowResult?.preview_url, wowResult?.copy_text, wowResult?.download_url)}>打开总控台</button>
          {/if}
          {#if wowResult.copy_text}
            <button type="button" class="hs-copy-btn" onclick={() => copyText(wowResult?.copy_text || "", "主题分享语")}>复制结果</button>
          {/if}
          <button
            type="button"
            class="hs-copy-btn suite-cinema-btn"
            disabled={suiteVideoBusy}
            onclick={() => recordSuiteCinema("wow", wowResult?.topic || "一念造界", `${wowResult?.module_count ?? 9} 个互动模块`, (wowResult?.modules || []).slice(0, 4).map((m) => m.name))}
          >{suiteVideoBusy && suiteVideoKey === "wow" ? `直出 ${suiteVideoProgress}%` : "直出宣传片"}</button>
        </div>
        {#if suiteVideoKey === "wow" && suiteVideoUrl}
          <div class="suite-cinema-box">
            <!-- svelte-ignore a11y_media_has_caption -->
            <video src={suiteVideoUrl} controls autoplay loop playsinline class="suite-cinema-video"></video>
            <div class="suite-cinema-bar">
              <a class="hs-copy-btn" href={suiteVideoUrl} download="一念造界宣传片.webm">保存 .webm</a>
              <button type="button" class="hs-copy-btn" onclick={clearSuiteVideo}>收起</button>
            </div>
          </div>
        {/if}
      {/if}
    </div>

    {/if}

    {#if suiteTab === "loop" || radarResult || habitResult}
    <div class="hobby-suite-panel" aria-label="不漏单跟进雷达与宽容习惯热力图">
      <div class="hobby-suite-head">
        <div>
                    <strong>不漏单跟进雷达 &amp; 宽容习惯热力图（断一天不算失败）</strong>
        </div>
        <div class="hobby-suite-controls">
          <button type="button" class="hobby-suite-btn" disabled={!connected || radarBusy} onclick={triggerFollowupRadar}>
            {radarBusy ? "扫描中…" : "扫描跟进雷达"}
          </button>
          <button type="button" class="hobby-suite-btn" disabled={!connected || habitBusy} onclick={triggerHabitExperiment}>
            {habitBusy ? "生成中…" : "生成 14 天宽容习惯"}
          </button>
        </div>
      </div>
      {#if copyNotice}
        <small class="omni-path" style="color:#59c08e">{copyNotice}</small>
      {/if}
      {#if radarResult}
        <div class="hobby-suite-meta">
          <span>{radarResult.demo_sample ? "示例台账演示" : "真实台账"}</span>
          <span>已逾期：{radarResult.counts.overdue}</span>
          <span>即将到期：{radarResult.counts.due_soon}</span>
          <span>正常推进：{radarResult.counts.on_track}</span>
          <button
            type="button"
            class="hs-copy-btn"
            onclick={() => copyText(`今日跟进战报（${radarResult?.reference_date}）：已逾期 ${radarResult?.counts.overdue} / 即将到期 ${radarResult?.counts.due_soon} / 正常推进 ${radarResult?.counts.on_track}。今天也稳稳推进了一步！`, "今日跟进战报")}
          >复制今日战报</button>
        </div>
        <div class="hobby-suite-grid">
          {#each radarResult.items as it (it.client + it.stage)}
            <div class="hs-card">
              <div class="hs-card-top">
                <strong class="hs-title">{it.client}</strong>
                <span class="hs-size">{it.status === "overdue" ? "已逾期" : it.status === "due_soon" ? "即将到期" : "正常"}</span>
              </div>
              <p class="hs-desc">{it.stage}{it.days_since_contact !== null ? ` · ${it.days_since_contact} 天未联系` : ""}</p>
              {#if it.followup_draft}
                <button type="button" class="hs-copy-btn" onclick={() => copyText(it.followup_draft, `${it.client}跟进草稿`)}>复制话术</button>
              {/if}
            </div>
          {/each}
        </div>
      {/if}
      {#if habitResult}
        <div class="hobby-suite-meta">
          <span>目标：{habitResult.goal}</span>
          <span>周期：{habitResult.days} 天（含 {habitResult.freeze_days} 个缓冲日）</span>
        </div>
        <small class="omni-path">{habitResult.forgiving_rule}</small>
        {#if habitResult.svg_path}
          <small class="omni-path">热力图 SVG：{habitResult.svg_path}</small>
        {/if}
      {/if}
    </div>

    {/if}

    {#if suiteTab === "daily" || dlResult}
    <div id="daily-life-suite" class="hobby-suite-panel" aria-label="日常刚需 20 合 1 一站式总台">
      <div class="hobby-suite-head">
        <div>
                    <strong>日常刚需 · 20 个实用小工具</strong>
        </div>
        <div class="hobby-suite-controls">
          <select class="hs-mini-sel" aria-label="日常工具皮肤" bind:value={dlTheme}>
            <option value="">按场景自动配色</option>
            {#each SCENE_THEMES as th (th.id)}
              <option value={th.id}>{th.label}</option>
            {/each}
          </select>
          <button
            type="button"
            class="hobby-suite-btn"
            disabled={!connected || dlBusy}
            onclick={triggerDailyLifeSuite}
          >
            {dlBusy ? "正在生成 20 合 1…" : "生成20合1"}
          </button>
        </div>
      </div>
      {#if !connected}
        <p class="hs-desc">请先启动本地服务；连接成功后，点击「生活」入口即可直接使用 20 个离线工具并直出有声宣传片。</p>
      {/if}
      {#if dlResult}
        <div class="omni-formats">
          {#each ["全部", ...dlResult.categories] as c (c)}
            <button type="button" class="omni-chip" class:active={dlCat === c} onclick={() => (dlCat = c)}>{c}</button>
          {/each}
        </div>
        <div class="hobby-suite-meta">
          <span>工具数：{dlResult.tool_count} 个离线可用</span>
          <span>总控默认皮肤：{dlResult.theme_label}</span>
          <span>体积：{Math.max(1, Math.round(dlResult.zip_bytes / 1024))} KB</span>
        </div>
        <div class="hobby-suite-grid">
          {#each dlResult.tools.filter((t) => dlCat === "全部" || t.category === dlCat) as tool (tool.id)}
            <div class="hs-card">
              <div class="hs-card-top">
                <span class="hs-num">#{String(tool.id).padStart(2, "0")}</span>
                <strong class="hs-title">{tool.name}</strong>
                <span class="hs-size">{tool.category}</span>
              </div>
              <p class="hs-desc">{tool.pain} · {tool.highlight}</p>
              <div class="hs-foot">
                <span class="hs-file">{tool.theme_label}</span>
                {#if tool.preview_url}<button type="button" class="hs-copy-btn" onclick={() => openSingleUrl(tool.name, tool.preview_url, dlResult?.copy_text, tool.download_url)}>立即打开</button>{/if}
              </div>
            </div>
          {/each}
        </div>
        <div class="row-actions">
          {#if dlResult.preview_url}
            <button type="button" class="hs-copy-btn" onclick={() => openSingleUrl("日常刚需 20 合 1 总控台", dlResult?.preview_url, dlResult?.copy_text, dlResult?.download_url)}>打开总台</button>
          {/if}
          {#if dlResult.copy_text}
            <button type="button" class="hs-copy-btn" onclick={() => copyText(dlResult?.copy_text || "", "日常工具总结")}>复制结果</button>
          {/if}
          <button
            type="button"
            class="hs-copy-btn suite-cinema-btn"
            disabled={suiteVideoBusy}
            onclick={() => recordSuiteCinema("daily", "日常刚需 20 合 1", dlResult?.theme_label || "离线即用", (dlResult?.tools || []).slice(0, 4).map((t) => t.name))}
          >{suiteVideoBusy && suiteVideoKey === "daily" ? `直出 ${suiteVideoProgress}%` : "直出宣传片"}</button>
        </div>
        {#if suiteVideoKey === "daily" && suiteVideoUrl}
          <div class="suite-cinema-box">
            <!-- svelte-ignore a11y_media_has_caption -->
            <video src={suiteVideoUrl} controls autoplay loop playsinline class="suite-cinema-video"></video>
            <div class="suite-cinema-bar">
              <a class="hs-copy-btn" href={suiteVideoUrl} download="日常刚需宣传片.webm">保存 .webm</a>
              <button type="button" class="hs-copy-btn" onclick={clearSuiteVideo}>收起</button>
            </div>
          </div>
        {/if}
      {/if}
    </div>
    {/if}
  </div>
  </details>

  <!-- Compact 1-Line Cultivation & Built Count Strip -->
  {#if snapshot?.eight_meridians_hub}
    {@const cult = snapshot.eight_meridians_hub.cultivator}
    <div class="cult-mini-strip">
      <div>
        <span class="cult-lv">Lv.{cult.realm.level} {cult.realm.name}</span>
        <span>修为 <b>{cult.total_score}</b> · 灵宠：<b>{cult.spirit_companion.name}</b> · 已攒成品 <b>{snapshot.recent_wealth_builds?.length ?? 0}</b> 套</span>
      </div>
      <div class="cult-links">
        <button type="button" class="link-pill" onclick={() => onNavigate("money")}>
          查看全部成品库 →
        </button>
        <button type="button" class="link-pill" onclick={() => onNavigate("immortal")}>
          进入修真成长记 →
        </button>
      </div>
    </div>
  {/if}

  {#if deliveryModalFactoryId}
    <ProductDeliveryModal
      {baseUrl}
      {token}
      factoryId={deliveryModalFactoryId}
      initialTab={deliveryModalTab}
      onClose={() => (deliveryModalFactoryId = "")}
    />
  {/if}
</section>

<InAppToolModal
  open={modalOpen}
  items={modalItems}
  activeIndex={modalIndex}
  favoriteIds={favTools.map((f) => f.id)}
  onClose={() => (modalOpen = false)}
  onSelect={(idx) => { modalIndex = idx; const cur = modalItems[idx]; if (cur) { recordRecent(cur); if (!cur.html && cur.url) void hydrateModalItemHtml(idx, cur); } }}
  onToggleFavorite={handleToggleFav}
  onThemeChange={handleModalThemeChange}
  onSendToDealCard={handleSendToolToDealCard}
  authToken={token}
/>

<DealCardModal open={dealCardOpen} prefill={dealCardPrefill} onClose={() => (dealCardOpen = false)} />

<WuyinHealingModal bind:open={wuyinOpen} bind:playing={wuyinPlaying} bind:activeTone={wuyinTone} />
<LocalAtelierMaintenanceModal bind:open={maintenanceOpen} onClose={() => (maintenanceOpen = false)} />
<style>

  .forge-hero.life-mode > :not(.omni-fold) {
    display: none !important;
  }
  .forge-hero.life-mode .omni-fold > summary,
  .forge-hero.life-mode .suite-switcher,
  .forge-hero.life-mode .hobby-suite-panel:not([aria-label="日常刚需 20 合 1 一站式总台"]) {
    display: none !important;
  }
  .forge-hero.life-mode .omni-fold {
    display: block;
    margin: 0;
    padding: 0;
    border: 0;
    background: transparent;
  }
  .omni-atelier-card {
    margin: 14px 0;
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid rgba(200, 162, 74, 0.24);
    background: rgba(10, 14, 22, 0.72);
    display: grid;
    gap: 10px;
  }
  .omni-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .omni-head h3 {
    margin: 2px 0 0;
    font-size: 14px;
    color: var(--ivory, #ece6d9);
  }
  .omni-head-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .omni-input-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
  }
  .omni-input {
    padding: 8px 12px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.9);
    color: var(--ivory, #ece6d9);
    font-size: 12.5px;
  }
  .omni-go {
    padding: 8px 14px;
    border-radius: 8px;
    border: 1px solid rgba(200, 162, 74, 0.56);
    background: rgba(200, 162, 74, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }
  .omni-go:disabled { opacity: 0.5; cursor: not-allowed; }
  .omni-formats, .omni-radar-list, .omni-metrics {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .omni-chip, .omni-radar-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.8);
    color: var(--ivory-2, #cfc9bc);
    font-size: 11.5px;
    cursor: pointer;
  }
  .omni-chip.active, .omni-radar-pill:hover {
    border-color: rgba(200, 162, 74, 0.55);
    background: rgba(200, 162, 74, 0.12);
    color: var(--gold-hi, #f0d79b);
  }
  .omni-score {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    color: var(--gold-hi, #f0d79b);
  }
  .omni-error {
    font-size: 12px;
    color: #f29d94;
  }
  .omni-summary {
    display: grid;
    gap: 5px;
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid rgba(200, 162, 74, 0.22);
    background: rgba(6, 8, 13, 0.65);
    font-size: 12px;
    color: var(--ivory, #ece6d9);
  }
  .omni-metrics span {
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(16, 19, 28, 0.72);
    font-size: 11px;
    color: var(--ivory-2, #cfc9bc);
  }
  .omni-path {
    color: var(--muted, #8d95a3);
    font: 10.5px/1.3 var(--font-data, ui-monospace, monospace);
    overflow-wrap: anywhere;
  }

  .hobby-suite-panel {
    display: grid;
    gap: 10px;
    padding: 12px;
    border-radius: 10px;
    border: 1px solid rgba(212, 175, 55, 0.34);
    background: linear-gradient(165deg, rgba(16, 20, 30, 0.92), rgba(8, 10, 16, 0.92));
  }
  .hobby-suite-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .hobby-suite-head strong {
    display: block;
    font-size: 13px;
    color: var(--gold-hi, #f0d79b);
  }
  .hobby-suite-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .hs-mini {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    color: var(--muted, #8d95a3);
  }
  .hs-mini input {
    width: 64px;
    padding: 4px 6px;
    border-radius: 6px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(6, 8, 13, 0.85);
    color: var(--ivory, #ece6d9);
    font-size: 12px;
  }
  .hobby-suite-btn {
    padding: 6px 13px;
    border-radius: 8px;
    border: 1px solid rgba(218, 176, 84, 0.65);
    background: linear-gradient(180deg, rgba(200, 162, 74, 0.28), rgba(140, 108, 36, 0.16));
    color: var(--gold-hi, #f0d79b);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    transition: border-color 0.18s ease, background 0.18s ease;
  }
  .hobby-suite-btn:hover:not(:disabled) {
    background: linear-gradient(180deg, rgba(218, 176, 84, 0.38), rgba(155, 120, 42, 0.24));
  }
  .hobby-suite-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  .hobby-suite-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .hobby-suite-meta span {
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid rgba(200, 162, 74, 0.26);
    background: rgba(200, 162, 74, 0.08);
    font-size: 11px;
    color: var(--ivory-2, #cfc9bc);
  }
  .hobby-suite-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 8px;
  }
  .hs-card {
    display: grid;
    gap: 5px;
    padding: 9px 10px;
    border-radius: 8px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 15, 22, 0.8);
  }
  .hs-card-top {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .hs-num {
    font: 700 10.5px/1 var(--font-data, ui-monospace, monospace);
    color: var(--gold, #c8a24a);
  }
  .hs-title {
    font-size: 12px;
    color: var(--ivory, #ece6d9);
    flex: 1;
    min-width: 0;
  }
  .hs-size {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    color: var(--muted, #8d95a3);
  }
  .hs-desc {
    margin: 0;
    font-size: 11px;
    color: var(--muted, #9aa3b2);
    line-height: 1.4;
  }
  .hs-foot {
    display: flex;
    justify-content: space-between;
    gap: 6px;
    font-size: 10px;
  }
  .hs-file {
    color: var(--ivory-2, #cfc9bc);
    font-family: var(--font-data, ui-monospace, monospace);
  }
  .hs-foot a {
    color: var(--gold, #c8a24a);
    text-decoration: none;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .hs-foot a:hover {
    text-decoration: underline;
  }
  .hs-mini-sel {
    padding: 5px 8px;
    border-radius: 7px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 15, 22, 0.9);
    color: var(--ivory, #ece6d9);
    font-size: 11.5px;
  }
  .hs-copy-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid rgba(200, 162, 74, 0.45);
    background: rgba(200, 162, 74, 0.14);
    color: var(--gold-hi, #f0d79b);
    font-size: 10.5px;
    cursor: pointer;
  }
  .suite-switcher {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    margin: 10px 0 6px;
  }
  .qr-btn.qr-active {
    background: linear-gradient(135deg, #c9a24b, #9f792c);
    color: #12100b;
    border-color: rgba(242, 207, 126, 0.72);
    font-weight: 700;
  }
  .unworry-hero {
    --uh-realm-bg: url("/assets/xuanji_realm_play.jpg");
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
    padding: 18px 20px;
    margin: 6px 0 12px;
    border-radius: 18px;
    background:
      linear-gradient(150deg, rgba(246, 243, 237, 0.86) 0%, rgba(243, 238, 228, 0.76) 55%, rgba(238, 232, 220, 0.88) 100%),
      var(--uh-realm-bg) center / cover no-repeat;
    border: 1px solid rgba(169, 135, 76, 0.34);
    box-shadow: 0 8px 24px rgba(24, 30, 27, 0.08);
    color: #2c261f;
    transition: background-image 0.38s ease, border-color 0.25s ease, color 0.25s ease;
  }
  .unworry-hero.uh-realm-play { --uh-realm-bg: url("/assets/xuanji_realm_play.jpg"); }
  .unworry-hero.uh-realm-grow { --uh-realm-bg: url("/assets/xuanji_realm_grow.jpg"); }
  .unworry-hero.uh-realm-biz { --uh-realm-bg: url("/assets/xuanji_realm_biz.jpg"); }
  .uh-copy {
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-width: 0;
  }
  .uh-copy strong {
    font-size: 16px;
    color: #342a21;
  }
  .uh-copy span {
    font-size: 13px;
    color: #6e6052;
  }
  .uh-btn {
    border: none;
    border-radius: 12px;
    padding: 12px 26px;
    font-size: 15px;
    font-weight: 700;
    color: #fff;
    background: #c26a3d;
    cursor: pointer;
    box-shadow: 0 6px 18px rgba(194, 106, 61, 0.28);
    transition: transform 0.12s ease, opacity 0.15s ease;
  }
  .uh-btn:hover:not(:disabled) {
    opacity: 0.94;
    transform: translateY(-1px);
  }
  .uh-btn:active:not(:disabled) {
    transform: scale(0.97);
  }
  .uh-btns {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
  }
  .uh-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  .omni-fold {
    margin: 10px 0 12px;
  }
  .omni-fold-sum {
    cursor: pointer;
    padding: 11px 14px;
    border-radius: 12px;
    border: 1px solid var(--hair, rgba(148, 163, 184, 0.25));
    background: var(--card, rgba(255, 255, 255, 0.04));
    font-size: 13px;
    font-weight: 600;
    list-style: none;
    user-select: none;
  }
  .omni-fold[open] .omni-fold-sum {
    margin-bottom: 10px;
  }
  .quick-ready-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding: 10px 12px;
    border-radius: 12px;
    border: 1px solid rgba(200, 162, 74, 0.28);
    background: rgba(18, 23, 35, 0.72);
  }
  .qr-label {
    font-size: 11.5px;
    font-weight: 700;
    color: var(--gold-hi, #f0d79b);
    letter-spacing: 0.06em;
  }
  .qr-btn {
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid rgba(212, 175, 55, 0.36);
    background: rgba(255, 255, 255, 0.06);
    color: var(--ivory, #ece6d9);
    font-size: 12px;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }
  .qr-btn:hover:not(:disabled) {
    background: rgba(200, 162, 74, 0.24);
    border-color: rgba(242, 216, 155, 0.68);
  }
  .qr-btn:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }
  .row-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .joy-pulse {
    box-shadow: 0 0 28px rgba(218, 176, 84, 0.36);
    border-color: rgba(242, 216, 155, 0.72);
    transition: box-shadow 0.35s ease, border-color 0.35s ease;
  }

  .forge-hero {
    display: grid;
    gap: 16px;
  }

  .one-button-box {
    padding: 22px;
    border-radius: 14px;
    border: 1px solid rgba(218, 176, 84, 0.5);
    background:
      linear-gradient(102deg, rgba(10, 13, 20, 0.94) 0%, rgba(10, 13, 20, 0.80) 56%, rgba(10, 13, 20, 0.36) 100%),
      url("/assets/xuanji_hero_astrolabe.jpg") right center / cover no-repeat,
      linear-gradient(165deg, rgba(20, 25, 38, 0.96), rgba(10, 13, 20, 0.98));
    display: grid;
    gap: 12px;
    box-shadow: 0 14px 40px rgba(0, 0, 0, 0.42);
  }

  .input-and-btn {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
  }

  .idea-input {
    width: 100%;
    min-height: 54px;
    padding: 0 16px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.92);
    color: var(--ivory, #efebe0);
    font-size: 15px;
  }

  .idea-input:focus {
    outline: none;
    border-color: var(--gold, #c8a24a);
  }

  .giant-gold-btn {
    min-height: 54px;
    padding: 0 26px;
    border-radius: 10px;
    border: 1px solid rgba(242, 203, 116, 0.9);
    background: linear-gradient(135deg, #ecc265, #c7912e);
    color: #140f05;
    font-size: 15.5px;
    font-weight: 800;
    cursor: pointer;
    white-space: nowrap;
    box-shadow: 0 6px 22px rgba(208, 158, 60, 0.28);
  }

  .giant-gold-btn:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }

  .sub-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    font-size: 12.5px;
    color: var(--muted, #8d95a3);
  }

  .sub-hint b {
    color: var(--gold-hi, #f0d79b);
  }

  .prefs-fold {
    position: relative;
  }

  .prefs-fold summary {
    cursor: pointer;
    color: var(--ivory-dim, #a6a298);
    user-select: none;
  }

  .prefs-pop {
    margin-top: 8px;
    padding: 12px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
  }

  .prefs-pop label {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12.5px;
  }

  .prefs-pop select {
    padding: 5px 8px;
    border-radius: 6px;
    border: 1px solid var(--hair, #212734);
    background: rgba(8, 10, 16, 0.9);
    color: var(--ivory, #efebe0);
  }

  .step-progress {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
  }

  .sp-item {
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 15, 22, 0.9);
    color: var(--muted, #8d95a3);
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
  }

  .sp-item.active {
    border-color: rgba(224, 178, 82, 0.75);
    background: rgba(224, 178, 82, 0.12);
    color: var(--gold-hi, #f0d79b);
    font-weight: 600;
  }

  .sp-item b {
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: rgba(224, 178, 82, 0.22);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
  }

  .err-bar {
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(220, 120, 90, 0.14);
    border: 1px solid rgba(220, 120, 90, 0.4);
    color: #f4b7b0;
    font-size: 13px;
  }

  .ok-bar {
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(69, 196, 158, 0.12);
    border: 1px solid rgba(69, 196, 158, 0.38);
    color: var(--jade, #4fb79a);
    font-size: 13px;
  }

  .latest-ready-strip {
    padding: 14px 18px;
    border-radius: 12px;
    border: 1px solid rgba(69, 196, 158, 0.45);
    background: linear-gradient(90deg, rgba(69, 196, 158, 0.13), rgba(14, 20, 30, 0.95));
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  .ready-tag {
    display: inline-block;
    margin-right: 8px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(69, 196, 158, 0.22);
    color: var(--jade, #4fb79a);
    font-size: 11.5px;
    font-weight: 700;
  }

  .ready-btns {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .btn-gold-sm {
    padding: 7px 14px;
    border-radius: 8px;
    border: none;
    background: linear-gradient(135deg, #e8be63, #c69130);
    color: #151006;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }

  .btn-outline-sm {
    padding: 7px 13px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12.5px;
    cursor: pointer;
  }

  .ideas-section {
    padding: 18px;
    border-radius: 14px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(11, 15, 23, 0.88);
    display: grid;
    gap: 14px;
  }

  .ideas-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
  }

  .ideas-head h2 {
    margin: 0;
    font-size: 16px;
    color: var(--ivory, #efebe0);
  }

  .ideas-head p {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: var(--muted, #8d95a3);
  }

  .ideas-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .autopilot-pill {
    padding: 7px 13px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }

  .autopilot-pill.on {
    border-color: rgba(69, 196, 158, 0.75);
    background: rgba(69, 196, 158, 0.16);
    color: var(--jade, #4fb79a);
  }

  .shuffle-btn {
    padding: 7px 12px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    cursor: pointer;
  }

  .opp-3-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .simple-opp-card {
    padding: 15px;
    border-radius: 11px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    display: flex;
    flex-direction: column;
    gap: 9px;
  }

  .soc-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11.5px;
  }

  .soc-type {
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(218, 176, 84, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-weight: 700;
  }

  .soc-price {
    color: var(--jade, #4fb79a);
    font-weight: 700;
  }

  .simple-opp-card h3 {
    margin: 0;
    font-size: 14.5px;
    line-height: 1.4;
    color: var(--ivory, #efebe0);
  }

  .simple-opp-card p {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.55;
    color: var(--muted, #8d95a3);
    flex: 1;
  }

  .soc-go-btn {
    width: 100%;
    padding: 9px 12px;
    border-radius: 8px;
    border: 1px solid rgba(224, 178, 82, 0.65);
    background: rgba(224, 178, 82, 0.15);
    color: var(--gold-hi, #f0d79b);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
  }

  .soc-go-btn {
    transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s cubic-bezier(0.22, 1, 0.36, 1), background 0.2s cubic-bezier(0.22, 1, 0.36, 1);
    box-shadow: inset 0 1px 0 rgba(255, 244, 212, 0.22);
  }

  .soc-go-btn:hover:not(:disabled) {
    background: linear-gradient(135deg, #f0cc78, #c8912d);
    color: #151006;
    transform: translateY(-1px);
    box-shadow: 0 8px 22px rgba(200, 162, 74, 0.24), inset 0 1px 0 rgba(255, 248, 224, 0.45);
  }

  .soc-go-btn:active:not(:disabled) {
    transform: translateY(0) scale(0.985);
  }

  .cult-mini-strip {
    padding: 12px 16px;
    border-radius: 11px;
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 16, 25, 0.82);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    font-size: 13px;
    color: var(--ivory-dim, #a6a298);
  }

  .cult-lv {
    margin-right: 10px;
    padding: 3px 10px;
    border-radius: 999px;
    background: rgba(218, 176, 84, 0.18);
    color: var(--gold-hi, #f0d79b);
    font-weight: 700;
  }

  .cult-links {
    display: flex;
    gap: 8px;
  }

  .link-pill {
    padding: 5px 12px;
    border-radius: 999px;
    border: 1px solid rgba(200, 162, 74, 0.24);
    background: rgba(20, 25, 38, 0.6);
    color: var(--gold-hi, #f0d79b);
    font-size: 12px;
    cursor: pointer;
    transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1), transform 0.16s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .link-pill:hover {
    border-color: rgba(240, 215, 155, 0.55);
    background: rgba(200, 162, 74, 0.12);
    transform: translateY(-0.5px);
  }

  @media (max-width: 900px) {
    .input-and-btn,
    .opp-3-grid,
    .step-progress {
      grid-template-columns: 1fr;
    }
  }

  .idea-input:focus-visible,
  .prefs-pop select:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }



  /* 0.1.0-48: Harmonious editorial cover cards (warm stone / sage jade / champagne) */
  .uh-grid-covers {
    width: 100%;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 11px;
    margin: 4px 0 2px;
  }
  @media (max-width: 720px) {
    .uh-grid-covers {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  .uh-card {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: flex-end;
    gap: 3px;
    min-height: 76px;
    padding: 12px 14px;
    border-radius: 14px;
    border: 1px solid rgba(208, 194, 162, 0.44);
    text-align: left;
    cursor: pointer;
    color: #f6efe2;
    text-shadow: 0 1px 6px rgba(15, 22, 19, 0.68);
    box-shadow: 0 4px 14px rgba(24, 30, 27, 0.18);
    transition: transform 0.16s ease, border-color 0.16s ease, filter 0.16s ease;
  }
  .uh-card strong {
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.02em;
    color: #fbf5e9;
  }
  .uh-card span {
    font-size: 12px;
    color: rgba(244, 236, 220, 0.86);
  }
  .uh-card:hover:not(:disabled) {
    transform: translateY(-2px);
    border-color: rgba(226, 200, 140, 0.78);
    filter: brightness(1.07);
  }
  .uh-card:active:not(:disabled) {
    transform: scale(0.98);
  }
  .uh-card:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
  .uh-c-profit {
    background:
      linear-gradient(180deg, rgba(22, 34, 30, 0.24) 0%, rgba(18, 28, 25, 0.80) 100%),
      url("/assets/xuanji_btn_profit.jpg") center / cover no-repeat;
  }
  .uh-c-followup {
    background:
      linear-gradient(180deg, rgba(26, 36, 32, 0.24) 0%, rgba(20, 29, 25, 0.80) 100%),
      url("/assets/xuanji_btn_followup.jpg") center / cover no-repeat;
  }
  .uh-c-receipt {
    background:
      linear-gradient(180deg, rgba(36, 30, 22, 0.24) 0%, rgba(24, 21, 17, 0.80) 100%),
      url("/assets/xuanji_btn_receipt.jpg") center / cover no-repeat;
  }
  .uh-c-delivery {
    background:
      linear-gradient(180deg, rgba(24, 34, 32, 0.24) 0%, rgba(17, 25, 23, 0.82) 100%),
      url("/assets/xuanji_btn_delivery.jpg") center / cover no-repeat;
  }
  .uh-c-prompter {
    background:
      linear-gradient(180deg, rgba(32, 28, 22, 0.24) 0%, rgba(20, 24, 21, 0.82) 100%),
      url("/assets/xuanji_btn_prompter.jpg") center / cover no-repeat;
  }
  .uh-head-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    width: 100%;
  }
  .uh-realm-tabs {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px;
    border-radius: 999px;
    background: rgba(246, 243, 237, 0.08);
    border: 1px solid rgba(201, 169, 106, 0.32);
  }
  .uh-realm-tab {
    border: 0;
    background: transparent;
    color: rgba(244, 236, 220, 0.78);
    font-size: 13px;
    font-weight: 600;
    padding: 6px 14px;
    border-radius: 999px;
    cursor: pointer;
    transition: background 0.18s ease, color 0.18s ease;
  }
  .uh-realm-tab.active {
    background: #3f6659;
    color: #faf5ea;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.24);
  }
  .uh-c-soundscape {
    background:
      linear-gradient(180deg, rgba(26, 33, 30, 0.22) 0%, rgba(18, 24, 21, 0.80) 100%),
      url("/assets/xuanji_btn_soundscape.jpg") center / cover no-repeat;
  }
  .uh-c-spar {
    background:
      linear-gradient(180deg, rgba(32, 28, 22, 0.22) 0%, rgba(20, 24, 21, 0.82) 100%),
      url("/assets/xuanji_btn_spar.jpg") center / cover no-repeat;
  }
  .uh-c-canto {
    background:
      linear-gradient(180deg, rgba(22, 30, 26, 0.22) 0%, rgba(16, 22, 19, 0.82) 100%),
      url("/assets/xuanji_btn_canto.jpg") center / cover no-repeat;
  }
  .uh-c-oss {
    background:
      linear-gradient(180deg, rgba(24, 32, 28, 0.22) 0%, rgba(17, 23, 20, 0.82) 100%),
      url("/assets/xuanji_btn_oss.jpg") center / cover no-repeat;
  }
  .uh-c-dealcard {
    background:
      linear-gradient(180deg, rgba(28, 34, 29, 0.24) 0%, rgba(19, 25, 22, 0.82) 100%),
      url("/assets/xuanji_btn_dealcard.jpg") center / cover no-repeat;
  }
  .uh-c-vinyl {
    background:
      linear-gradient(180deg, rgba(24, 30, 27, 0.22) 0%, rgba(16, 22, 19, 0.82) 100%),
      url("/assets/xuanji_btn_vinyl.jpg") center / cover no-repeat,
      radial-gradient(circle at 72% 30%, #a9874c 0%, #2b3f37 55%, #161c19 100%);
  }
  .uh-c-lut {
    background:
      linear-gradient(180deg, rgba(26, 28, 24, 0.22) 0%, rgba(17, 21, 19, 0.82) 100%),
      url("/assets/xuanji_btn_lut.jpg") center / cover no-repeat,
      radial-gradient(circle at 30% 28%, #b88c4a 0%, #31493f 56%, #181d1a 100%);
  }
  .uh-c-compass {
    background:
      linear-gradient(180deg, rgba(22, 30, 27, 0.22) 0%, rgba(16, 22, 19, 0.82) 100%),
      url("/assets/xuanji_btn_compass.jpg") center / cover no-repeat,
      radial-gradient(circle at 68% 32%, #3f6659 0%, #24332d 58%, #141917 100%);
  }
  .uh-c-forge {
    background:
      linear-gradient(180deg, rgba(28, 26, 22, 0.22) 0%, rgba(18, 22, 20, 0.82) 100%),
      url("/assets/xuanji_btn_forge.jpg") center / cover no-repeat,
      radial-gradient(circle at 64% 34%, #a9874c 0%, #3a3428 56%, #171a18 100%);
  }
  .uh-c-beat {
    background:
      linear-gradient(180deg, rgba(20, 30, 26, 0.20) 0%, rgba(15, 22, 19, 0.82) 100%),
      url("/assets/xuanji_btn_beat.jpg") center / cover no-repeat,
      radial-gradient(circle at 66% 30%, #c9a96a 0%, #2a463c 56%, #141917 100%);
  }
  .uh-c-kinetic {
    background:
      linear-gradient(180deg, rgba(24, 29, 26, 0.22) 0%, rgba(16, 21, 19, 0.84) 100%),
      url("/assets/xuanji_btn_kinetic.jpg") center / cover no-repeat,
      radial-gradient(circle at 34% 32%, #a9874c 0%, #31443c 56%, #161b19 100%);
  }
  .uh-c-zenpulse {
    background:
      linear-gradient(180deg, rgba(22, 32, 28, 0.20) 0%, rgba(15, 22, 19, 0.82) 100%),
      url("/assets/xuanji_btn_zenpulse.jpg") center / cover no-repeat,
      radial-gradient(circle at 50% 34%, #76b5a0 0%, #2b443b 58%, #131917 100%);
  }
  .uh-c-campaign {
    background:
      linear-gradient(180deg, rgba(30, 26, 20, 0.24) 0%, rgba(19, 22, 19, 0.84) 100%),
      url("/assets/xuanji_gift_card.jpg") center / cover no-repeat,
      radial-gradient(circle at 62% 30%, #a9874c 0%, #34443b 56%, #161a18 100%);
  }

  /* Unified serene secondary pills (celadon / warm stone, no clashing neon) */
  .uh-btn.uh-pill {
    padding: 7px 14px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 600;
    background: rgba(63, 102, 89, 0.10);
    color: #2f4d43;
    border: 1px solid rgba(63, 102, 89, 0.28);
    box-shadow: none;
  }
  .uh-btn.uh-pill:hover:not(:disabled) {
    background: rgba(63, 102, 89, 0.20);
    border-color: rgba(169, 135, 76, 0.62);
    color: #1f362f;
    transform: translateY(-1px);
  }
  .unworry-hero.uh-night .uh-btn.uh-pill {
    background: rgba(246, 243, 237, 0.08);
    color: #e9dfc9;
    border-color: rgba(201, 169, 106, 0.30);
  }
  .unworry-hero.uh-night .uh-btn.uh-pill:hover:not(:disabled) {
    background: rgba(63, 102, 89, 0.34);
    border-color: rgba(217, 188, 122, 0.65);
    color: #faf4e6;
  }

  .unworry-hero.uh-night {
    background:
      linear-gradient(155deg, rgba(16, 20, 18, 0.72) 0%, rgba(18, 24, 22, 0.44) 55%, rgba(14, 18, 16, 0.60) 100%),
      var(--uh-realm-bg) center / cover no-repeat !important;
    border-color: rgba(217, 188, 122, 0.36) !important;
    color: #f3ece0 !important;
  }
  .unworry-hero.uh-night.uh-realm-play { --uh-realm-bg: url("/assets/xuanji_realm_play_night.jpg"); }
  .unworry-hero.uh-night.uh-realm-grow { --uh-realm-bg: url("/assets/xuanji_realm_grow_night.jpg"); }
  .unworry-hero.uh-night.uh-realm-biz { --uh-realm-bg: url("/assets/xuanji_realm_biz_night.jpg"); }
  .unworry-hero.uh-night .uh-copy strong { color: #f6e7c8 !important; }
  .unworry-hero.uh-night .uh-copy span { color: rgba(235, 226, 208, 0.78) !important; }
  .uh-util-tab {
    border: 1px solid rgba(169, 135, 76, 0.34);
    font-size: 12px;
  }
  .uh-flow-strip {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin: 10px 0 8px;
  }
  .uh-flow-lbl {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
    color: #a9874c;
  }
  .uh-flow-chip {
    font-size: 12px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid rgba(63, 102, 89, 0.34);
    background: rgba(63, 102, 89, 0.10);
    color: inherit;
    cursor: pointer;
    transition: transform 0.18s ease, opacity 0.18s ease, background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease;
  }
  .uh-flow-chip:hover:not(:disabled) {
    background: rgba(63, 102, 89, 0.24);
    border-color: rgba(217, 188, 122, 0.65);
  }
  .uh-flow-st {
    font-size: 12px;
    color: #a9874c;
    margin-left: auto;
  }
  .suite-cinema-btn {
    border-color: rgba(201, 169, 106, 0.56);
    background: rgba(63, 102, 89, 0.16);
    color: #3f6659;
    font-weight: 600;
  }
  .suite-cinema-btn:hover:not(:disabled) {
    background: rgba(63, 102, 89, 0.26);
    border-color: #c9a96a;
  }
  .suite-cinema-box {
    margin-top: 10px;
    padding: 10px;
    border-radius: 12px;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background: rgba(22, 33, 29, 0.06);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .suite-cinema-video {
    width: 100%;
    max-height: 300px;
    border-radius: 10px;
    background: #16211d;
    display: block;
  }
  .suite-cinema-bar {
    display: flex;
    align-items: center;
    gap: 8px;
  }
</style>
