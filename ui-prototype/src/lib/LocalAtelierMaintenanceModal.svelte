<script lang="ts">
  import { onDestroy, tick } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import NumberFlow from "@number-flow/svelte";
  import { playHealingSfx } from "./ancientHealingAudio";
  import { saveBlobToAtelier } from "./atelierSave";
  import { xuanjiSpringMount } from "./xuanjiMotion";
  import { shouldRenderCanvasFrame } from "./frameGovernor";

  export let open = false;
  export let onClose: () => void = () => {
    open = false;
  };

  interface LocalStorageSummary {
    worksDir: string;
    worksFiles: number;
    worksBytes: number;
    productsDir: string;
    productsFiles: number;
    productsBytes: number;
    cacheDir: string;
    cacheFiles: number;
    cacheBytes: number;
    logsDir: string;
    logsFiles: number;
    logsBytes: number;
    dataDir: string;
  }

  interface ClearCacheResult {
    freedBytes: number;
    removedFiles: number;
    remainingCacheBytes: number;
    cacheDir: string;
  }

  interface LocalWorkItem {
    name: string;
    path: string;
    parentDir: string;
    kind: string;
    sizeBytes: number;
    modifiedSecs: number;
  }

  interface ModelApiConfig {
    mode: string;
    preset: string;
    baseUrl: string;
    apiKey: string;
    model: string;
  }

  interface ModelChatReply {
    reply: string;
    model: string;
    latencyMs: number;
    endpoint: string;
  }

  interface ModelPreset {
    id: string;
    label: string;
    mode: string;
    baseUrl: string;
    model: string;
  }

  const MODEL_PRESETS: ModelPreset[] = [
    {
      id: "llama_local",
      label: "本地 llama",
      mode: "local",
      baseUrl: "http://127.0.0.1:8081/v1",
      model: "Qwen4-35B-A3B",
    },
    {
      id: "ollama_local",
      label: "Ollama",
      mode: "local",
      baseUrl: "http://127.0.0.1:11434/v1",
      model: "qwen2.5:7b",
    },
    {
      id: "deepseek_online",
      label: "DeepSeek",
      mode: "online",
      baseUrl: "https://api.deepseek.com/v1",
      model: "deepseek-chat",
    },
    {
      id: "custom_online",
      label: "自定义在线",
      mode: "online",
      baseUrl: "https://api.openai.com/v1",
      model: "gpt-4o-mini",
    },
  ];

  interface IchorVaultAuditItem {
    name: string;
    sizeBytes: number;
    mtime: number;
    sha256: string;
    crc32c: string;
    duplicate: boolean;
  }

  interface IchorVaultAuditReport {
    engine: string;
    dir: string;
    items: IchorVaultAuditItem[];
    fileCount: number;
    uniqueCount: number;
    duplicateCount: number;
    totalBytes: number;
    reclaimableBytes: number;
    removedCount?: number;
    freedBytes?: number;
    elapsedMs: number;
    binaryPath: string;
  }

  interface IchorLandscapeExports {
    memory: WebAssembly.Memory;
    fb_ptr: () => bigint;
    width: () => bigint;
    height: () => bigint;
    render_landscape: (seed: bigint) => bigint;
  }

  interface IchorOrbitExports {
    init: (seed: bigint) => bigint;
    step: (ax: bigint, ay: bigint, pulling: bigint, mode: bigint) => bigint;
    pulse: (x: bigint, y: bigint) => bigint;
    particle_count: () => bigint;
    get_state: (slot: bigint) => bigint;
    get_particle_field: (idx: bigint, field: bigint) => bigint;
  }

  let activeTab: "atelier" | "model" | "ichor" = "atelier";
  let works: LocalWorkItem[] = [];
  let summary: LocalStorageSummary | null = null;
  let loading = false;
  let clearing = false;
  let statusMsg = "";
  let isDesktopRuntime = true;

  // Ichor Native CLI Audit state
  let ichorAudit: IchorVaultAuditReport | null = null;
  let auditingIchor = false;
  let dedupingIchor = false;
  let ichorAuditError = "";

  // Ichor Wasm32 Ink Landscape state
  let landscapeCanvas: HTMLCanvasElement | null = null;
  let landscapeExports: IchorLandscapeExports | null = null;
  let landscapeBytes = 0;
  let landscapeMs = 0;
  let landscapeSeed = 20261230;
  let landscapeError = "";

  // Ichor Wasm32 Orbit Engine state
  let orbitCanvas: HTMLCanvasElement | null = null;
  let orbitExports: IchorOrbitExports | null = null;
  let orbitRaf = 0;
  let orbitMode = 0;
  let orbitBytes = 0;
  let orbitTicks = 0;
  let orbitScore = 0;
  let orbitEnergy = 0;
  let orbitError = "";
  let orbitPointerX = 500000;
  let orbitPointerY = 500000;
  let orbitPulling = false;
  let ichorMarkImg: HTMLImageElement | null = null;

  let modelConfig: ModelApiConfig = {
    mode: "local",
    preset: "llama_local",
    baseUrl: "http://127.0.0.1:8081/v1",
    apiKey: "",
    model: "Qwen4-35B-A3B",
  };
  let aiPrompt = "请以宋代文人雅集笔意，为今日专注工作写一句二十字以内的清雅勉语。";
  let aiReply = "";
  let aiMeta = "";
  let savingModel = false;
  let testingModel = false;
  let runningPrompt = false;

  function formatTimeAgo(secs: number): string {
    if (!secs) return "";
    const diff = Math.max(0, Math.floor(Date.now() / 1000) - secs);
    if (diff < 60) return "刚刚";
    if (diff < 3600) return `${Math.floor(diff / 60)}分前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}时前`;
    return `${Math.floor(diff / 86400)}天前`;
  }

  function formatBytes(bytes: number): string {
    if (!bytes || bytes <= 0) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    let val = bytes;
    let idx = 0;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx += 1;
    }
    return `${val >= 100 || idx === 0 ? Math.round(val) : val.toFixed(1)} ${units[idx]}`;
  }

  async function openWorkFile(item: LocalWorkItem) {
    try {
      await invoke<string>("open_local_file", { path: item.path });
      playHealingSfx("jade");
      statusMsg = `已打开：${item.name}`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "打开文件失败";
    }
  }

  async function removeWorkFile(item: LocalWorkItem) {
    try {
      const freed = await invoke<number>("delete_local_work", { path: item.path });
      playHealingSfx("click");
      statusMsg = `已移出「${item.name}」，释放 ${formatBytes(freed)}`;
      await refreshSummary();
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "删除失败";
    }
  }

  async function refreshSummary() {
    loading = true;
    try {
      summary = await invoke<LocalStorageSummary>("get_local_storage_summary");
      works = await invoke<LocalWorkItem[]>("list_local_works");
      try {
        modelConfig = await invoke<ModelApiConfig>("get_model_api_config");
      } catch {
        // Keep defaults if config command unavailable
      }
      isDesktopRuntime = true;
    } catch {
      isDesktopRuntime = false;
      statusMsg = "请在本地桌面客户端中使用本机目录、缓存与智脑配置功能。";
    } finally {
      loading = false;
    }
  }

  async function openFolder(target: "works" | "products" | "cache" | "logs" | "data", label: string) {
    try {
      const openedPath = await invoke<string>("open_local_folder", { target });
      playHealingSfx("jade");
      statusMsg = `已打开${label}：${openedPath}`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "打开目录失败";
    }
  }

  async function handleClearCache() {
    if (clearing) return;
    clearing = true;
    statusMsg = "正在清扫临时缓存…";
    try {
      const res = await invoke<ClearCacheResult>("clear_local_cache");
      playHealingSfx("bowl");
      statusMsg =
        res.removedFiles > 0
          ? `已清扫 ${res.removedFiles} 项缓存，释放 ${formatBytes(res.freedBytes)}（正式作品完好无损）`
          : "缓存区已很洁净，无需清理";
      await refreshSummary();
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "清理缓存失败";
    } finally {
      clearing = false;
    }
  }

  async function copyPath(path: string, label: string) {
    if (!path) return;
    try {
      await navigator.clipboard.writeText(path);
      playHealingSfx("click");
      statusMsg = `已复制${label}路径`;
    } catch {
      statusMsg = path;
    }
  }

  function applyPreset(preset: ModelPreset) {
    modelConfig = {
      ...modelConfig,
      mode: preset.mode,
      preset: preset.id,
      baseUrl: preset.baseUrl,
      model: preset.model,
    };
    playHealingSfx("click");
    statusMsg = `已切换预设：${preset.label}（点「保存配置」生效）`;
  }

  async function saveModelConfig() {
    if (savingModel) return;
    savingModel = true;
    try {
      modelConfig = await invoke<ModelApiConfig>("save_model_api_config", { config: modelConfig });
      playHealingSfx("jade");
      statusMsg = `已保存智脑配置：${modelConfig.model} @ ${modelConfig.baseUrl}`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "保存模型配置失败";
    } finally {
      savingModel = false;
    }
  }

  async function testModelConnection() {
    if (testingModel) return;
    testingModel = true;
    statusMsg = "正在测速连通模型接口…";
    try {
      const res = await invoke<ModelChatReply>("invoke_model_chat", {
        prompt: "请仅回复四个字：璇玑连通",
        systemPrompt: "你是连通性测试助手，只回复简洁中文确认。",
        overrideConfig: modelConfig,
      });
      playHealingSfx("bowl");
      aiReply = res.reply;
      aiMeta = `${res.model} · ${res.latencyMs} ms`;
      statusMsg = `接口连通成功（${res.model} · ${res.latencyMs} ms）`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      testingModel = false;
    }
  }

  async function runModelPrompt() {
    if (runningPrompt) return;
    runningPrompt = true;
    const text = aiPrompt.trim() || "请以宋代文人雅集笔意，为今日专注工作写一句二十字以内的清雅勉语。";
    statusMsg = "智脑运笔中…";
    try {
      const res = await invoke<ModelChatReply>("invoke_model_chat", {
        prompt: text,
        systemPrompt: "你是璇玑东方器物工作台的智能助手，语言温润凝练、务实直接。",
        overrideConfig: modelConfig,
      });
      playHealingSfx("jade");
      aiReply = res.reply;
      aiMeta = `${res.model} · ${res.latencyMs} ms`;
      statusMsg = `已生成文稿（${res.latencyMs} ms）`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      runningPrompt = false;
    }
  }

  async function saveAiReplyToAtelier() {
    if (!aiReply.trim()) return;
    const content = `【璇玑智脑文稿】\n模型：${aiMeta || modelConfig.model}\n\n${aiReply.trim()}\n`;
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const res = await saveBlobToAtelier(blob, "xuanji-ai-note.txt");
    if (res.native && res.savedPath) {
      statusMsg = `文稿已存入作品匣：${res.savedPath}`;
      await refreshSummary();
    } else {
      statusMsg = "文稿已保存";
    }
  }

  async function runIchorVaultAudit(jumpToTab = false) {
    if (auditingIchor || !isDesktopRuntime) return;
    auditingIchor = true;
    ichorAuditError = "";
    if (jumpToTab) {
      activeTab = "ichor";
    }
    try {
      const report = await invoke<IchorVaultAuditReport>("run_ichor_vault_audit");
      ichorAudit = report;
      playHealingSfx("complete");
      statusMsg = `神血审计完成（${report.engine} · ${report.fileCount} 件 · ${report.elapsedMs} ms）`;
    } catch (err) {
      ichorAuditError = err instanceof Error ? err.message : String(err);
      statusMsg = `神血审计提示：${ichorAuditError}`;
    } finally {
      auditingIchor = false;
    }
  }

  async function runIchorVaultDedup() {
    if (dedupingIchor || !isDesktopRuntime) return;
    dedupingIchor = true;
    try {
      const report = await invoke<IchorVaultAuditReport>("dedup_ichor_vault");
      ichorAudit = report;
      playHealingSfx("bowl");
      statusMsg = `神血智能去重完成：清理 ${report.removedCount ?? 0} 件重复副本，释放 ${formatBytes(report.freedBytes ?? 0)}（原始作品完好保留）`;
      await refreshSummary();
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      dedupingIchor = false;
    }
  }

  async function renderIchorLandscape(nextSeed?: number) {
    if (!landscapeCanvas) return;
    landscapeError = "";
    if (typeof nextSeed === "number") {
      landscapeSeed = nextSeed;
    }
    try {
      if (!landscapeExports) {
        const res = await fetch("/wasm/xuanji_ink_landscape.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        landscapeBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        landscapeExports = inst.instance.exports as unknown as IchorLandscapeExports;
      }
      const e = landscapeExports;
      const w = Number(e.width());
      const h = Number(e.height());
      const ptr = Number(e.fb_ptr());
      const needed = ptr + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      e.render_landscape(BigInt(landscapeSeed));
      landscapeMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, ptr, w * h * 4).slice();
      const ctx = landscapeCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      landscapeError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveLandscapeSnapshot() {
    if (!landscapeCanvas) return;
    landscapeCanvas.toBlob(async (blob) => {
      if (!blob) return;
      const res = await saveBlobToAtelier(blob, `xuanji-ichor-shanshui-${landscapeSeed}.png`);
      if (res.native && res.savedPath) {
        statusMsg = `神血山水画卷已存入作品匣：${res.savedPath}`;
        await refreshSummary();
        void runIchorVaultAudit(false);
      } else {
        statusMsg = "神血山水画卷已保存";
      }
    }, "image/png");
  }

  interface IchorCymaticsExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_cymatics: (tone: bigint, phase: bigint, w: bigint, h: bigint) => bigint;
  }

  const CYMATICS_TONES = ["宫 · 3:5", "商 · 4:5", "角 · 3:7", "徵 · 5:7", "羽 · 4:9"] as const;
  let cymaticsCanvas: HTMLCanvasElement | null = null;
  let cymaticsExports: IchorCymaticsExports | null = null;
  let cymaticsBytes = 0;
  let cymaticsMs = 0;
  let cymaticsTone = 0;
  let cymaticsPhase = 0;
  let cymaticsRaf = 0;
  let cymaticsError = "";

  function stopCymaticsLoop() {
    if (cymaticsRaf) {
      cancelAnimationFrame(cymaticsRaf);
      cymaticsRaf = 0;
    }
  }

  async function startIchorCymatics() {
    stopCymaticsLoop();
    cymaticsError = "";
    if (!cymaticsCanvas) return;
    try {
      if (!cymaticsExports) {
        const res = await fetch("/wasm/xuanji_cymatics.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        cymaticsBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        cymaticsExports = inst.instance.exports as unknown as IchorCymaticsExports;
      }
      const e = cymaticsExports;
      const fbBase = Number(e.get_fb_base());
      const w = 256;
      const h = 256;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      let lastTs = 0;
      const stepCymatics = (ts: number) => {
        if (!open || activeTab !== "ichor" || !cymaticsCanvas || !cymaticsExports) {
          cymaticsRaf = 0;
          return;
        }
        if (!document.hidden && ts - lastTs >= 66 && shouldRenderCanvasFrame(lastTs, ts)) {
          lastTs = ts;
          cymaticsPhase = (cymaticsPhase + 6) % 1024;
          const t0 = performance.now();
          const written = Number(e.render_cymatics(BigInt(cymaticsTone), BigInt(cymaticsPhase), BigInt(w), BigInt(h)));
          cymaticsMs = Math.max(1, Math.round(performance.now() - t0));
          const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
          const ctx = cymaticsCanvas.getContext("2d");
          if (ctx) {
            ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
          }
        }
        cymaticsRaf = requestAnimationFrame(stepCymatics);
      };
      cymaticsRaf = requestAnimationFrame(stepCymatics);
    } catch (err) {
      cymaticsError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveCymaticsSnapshot() {
    if (!cymaticsCanvas) return;
    cymaticsCanvas.toBlob(async (blob) => {
      if (!blob) return;
      const res = await saveBlobToAtelier(blob, `xuanji-ichor-cymatics-${cymaticsTone}-${Date.now()}.png`);
      if (res.native && res.savedPath) {
        statusMsg = `神血声纹图已存入作品匣：${res.savedPath}`;
        await refreshSummary();
        void runIchorVaultAudit(false);
      } else {
        statusMsg = "神血声纹图已保存";
      }
    }, "image/png");
  }

  interface IchorSealExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_seal: (seed: bigint, style: bigint) => bigint;
  }

  interface IchorVaultSearchItem {
    name: string;
    path: string;
    sizeBytes: number;
    mtime: number;
    matchIn: string;
  }

  interface IchorVaultSearchReport {
    engine: string;
    dir: string;
    query: string;
    items: IchorVaultSearchItem[];
    matchedCount: number;
    scannedCount: number;
    elapsedMs: number;
  }

  let sealCanvas: HTMLCanvasElement | null = null;
  let sealExports: IchorSealExports | null = null;
  let sealBytes = 0;
  let sealMs = 0;
  let sealSeed = 2026;
  let sealStyle: 0 | 1 = 0;
  let sealError = "";

  let vaultSearchQuery = "";
  let searchingIchor = false;
  let vaultSearchReport: IchorVaultSearchReport | null = null;

  async function runIchorVaultSearch() {
    if (!isDesktopRuntime) return;
    searchingIchor = true;
    try {
      vaultSearchReport = await invoke<IchorVaultSearchReport>("search_ichor_vault", {
        query: vaultSearchQuery.trim(),
      });
      playHealingSfx("tap");
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      searchingIchor = false;
    }
  }

  async function renderIchorSeal(nextSeed?: number, nextStyle?: 0 | 1) {
    if (typeof nextSeed === "number") sealSeed = nextSeed;
    if (nextStyle === 0 || nextStyle === 1) sealStyle = nextStyle;
    sealError = "";
    if (!sealCanvas) return;
    try {
      if (!sealExports) {
        const res = await fetch("/wasm/xuanji_seal_carver.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        sealBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        sealExports = inst.instance.exports as unknown as IchorSealExports;
      }
      const e = sealExports;
      const fbBase = Number(e.get_fb_base());
      const w = 256;
      const h = 256;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_seal(BigInt(sealSeed), BigInt(sealStyle)));
      sealMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = sealCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      sealError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveSealSnapshot() {
    if (!sealCanvas) return;
    sealCanvas.toBlob(async (blob) => {
      if (!blob) return;
      const tag = sealStyle === 0 ? "zhuwen" : "baiwen";
      const res = await saveBlobToAtelier(blob, `xuanji-ichor-seal-${tag}-${sealSeed}.png`);
      if (res.native && res.savedPath) {
        statusMsg = `神血金石印章已存入作品匣：${res.savedPath}`;
        await refreshSummary();
        void runIchorVaultAudit(false);
      } else {
        statusMsg = "神血金石印章已保存";
      }
    }, "image/png");
  }

  interface IchorSysPulseReport {
    engine: string;
    hostname: string;
    ramTotalMb: number;
    ramAvailMb: number;
    ramUsedPct: number;
    load1m: string;
    uptimeSec: number;
    worksCount: number;
    worksBytes: number;
    cacheBytes: number;
    elapsedMs: number;
  }

  interface IchorAstrolabeExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    solar_term_index: (dayOfYear: bigint) => bigint;
    render_astrolabe: (dayOfYear: bigint, hour: bigint) => bigint;
  }

  const SOLAR_TERMS_24 = [
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分",
    "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
  ] as const;

  function todayDayOfYear(): number {
    const now = new Date();
    const start = new Date(now.getFullYear(), 0, 0);
    return Math.max(1, Math.min(366, Math.floor((now.getTime() - start.getTime()) / 86400000)));
  }

  let sysPulse: IchorSysPulseReport | null = null;
  let pulsingSys = false;

  let astrolabeCanvas: HTMLCanvasElement | null = null;
  let astrolabeExports: IchorAstrolabeExports | null = null;
  let astrolabeBytes = 0;
  let astrolabeMs = 0;
  let astrolabeDay = todayDayOfYear();
  let astrolabeHour = new Date().getHours();
  let astrolabeTermIdx = 23;
  let astrolabeError = "";

  async function refreshIchorSysPulse() {
    if (!isDesktopRuntime) return;
    pulsingSys = true;
    try {
      sysPulse = await invoke<IchorSysPulseReport>("get_ichor_sys_pulse");
    } catch {
      // Keep calm if sidecar unavailable
    } finally {
      pulsingSys = false;
    }
  }

  function formatUptime(sec: number): string {
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
  }

  async function openSearchHit(hit: IchorVaultSearchItem) {
    try {
      await invoke<string>("open_local_file", { path: hit.path });
      playHealingSfx("jade");
      statusMsg = `已打开检索命中：${hit.name}`;
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "打开文件失败";
    }
  }

  async function renderIchorAstrolabe(nextDay?: number, nextHour?: number) {
    if (typeof nextDay === "number") {
      astrolabeDay = ((nextDay - 1) % 365 + 365) % 365 + 1;
    }
    if (typeof nextHour === "number") {
      astrolabeHour = ((nextHour % 24) + 24) % 24;
    }
    astrolabeError = "";
    if (!astrolabeCanvas) return;
    try {
      if (!astrolabeExports) {
        const res = await fetch("/wasm/xuanji_solar_astrolabe.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        astrolabeBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        astrolabeExports = inst.instance.exports as unknown as IchorAstrolabeExports;
      }
      const e = astrolabeExports;
      const fbBase = Number(e.get_fb_base());
      const w = 320;
      const h = 320;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      astrolabeTermIdx = Number(e.solar_term_index(BigInt(astrolabeDay)));
      const t0 = performance.now();
      const written = Number(e.render_astrolabe(BigInt(astrolabeDay), BigInt(astrolabeHour)));
      astrolabeMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = astrolabeCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      astrolabeError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveAstrolabeSnapshot() {
    if (!astrolabeCanvas) return;
    astrolabeCanvas.toBlob(async (blob) => {
      if (!blob) return;
      const termName = SOLAR_TERMS_24[astrolabeTermIdx] ?? "节气";
      const res = await saveBlobToAtelier(blob, `xuanji-ichor-astrolabe-d${astrolabeDay}-${Date.now()}.png`);
      if (res.native && res.savedPath) {
        statusMsg = `神血「${termName}」星盘已存入作品匣：${res.savedPath}`;
        await refreshSummary();
        void runIchorVaultAudit(false);
      } else {
        statusMsg = `神血「${termName}」星盘已保存`;
      }
    }, "image/png");
  }

  interface IchorSilkExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_silk: (seed: bigint, palette: bigint) => bigint;
  }

  interface IchorGalleryReport {
    engine: string;
    outputPath: string;
    totalCount: number;
    imageCount: number;
    mediaCount: number;
    elapsedMs: number;
  }

  interface IchorInkLedgerReport {
    engine: string;
    totalFiles: number;
    totalBytes: number;
    imgCount: number;
    imgBytes: number;
    mediaCount: number;
    mediaBytes: number;
    webCount: number;
    webBytes: number;
    docCount: number;
    docBytes: number;
    otherCount: number;
    otherBytes: number;
    largestName: string;
    largestBytes: number;
    mdPath: string;
    elapsedMs: number;
  }

  const SILK_PALETTES = ["青瓷烟雨", "金箔宣纸", "丹砂暮云", "松烟墨韵"] as const;
  let silkCanvas: HTMLCanvasElement | null = null;
  let silkExports: IchorSilkExports | null = null;
  let silkBytes = 0;
  let silkMs = 0;
  let silkSeed = 777;
  let silkPalette = 0;
  let silkError = "";
  let buildingGallery = false;
  interface IchorSparklineExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_sparkline: (v0: bigint, v1: bigint, v2: bigint, v3: bigint, v4: bigint, theme: bigint) => bigint;
  }

  let runningLedger = false;
  let inkLedgerReport: IchorInkLedgerReport | null = null;
  let ledgerSparkCanvas: HTMLCanvasElement | null = null;
  let sparkExports: IchorSparklineExports | null = null;
  let sparkMs = 0;

  async function renderLedgerSparkline(rep: IchorInkLedgerReport) {
    await tick();
    if (!ledgerSparkCanvas) return;
    try {
      if (!sparkExports) {
        const res = await fetch("/wasm/xuanji_ink_sparkline.wasm");
        if (!res.ok) return;
        const buf = await res.arrayBuffer();
        const inst = await WebAssembly.instantiate(buf);
        sparkExports = inst.instance.exports as unknown as IchorSparklineExports;
      }
      const e = sparkExports;
      const fbBase = Number(e.get_fb_base());
      const w = 420;
      const h = 104;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(
        e.render_sparkline(
          BigInt(rep.imgCount),
          BigInt(rep.mediaCount),
          BigInt(rep.webCount),
          BigInt(rep.docCount),
          BigInt(rep.otherCount),
          0n,
        ),
      );
      sparkMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = ledgerSparkCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch {
      // keep ledger numbers visible even if canvas context fails
    }
  }

  async function runIchorInkLedger(writeMd = false) {
    if (!isDesktopRuntime || runningLedger) return;
    runningLedger = true;
    try {
      const rep = await invoke<IchorInkLedgerReport>("run_ichor_ink_ledger", {
        writeMd,
        openAfter: writeMd,
      });
      inkLedgerReport = rep;
      void renderLedgerSparkline(rep);
      playHealingSfx("complete");
      statusMsg = writeMd
        ? `神血工坊账册已导出并打开（共 ${rep.totalFiles} 件 · ${formatBytes(rep.totalBytes)} · ${rep.elapsedMs} ms）`
        : `神血工坊账册盘点完成（共 ${rep.totalFiles} 件 · ${formatBytes(rep.totalBytes)} · ${rep.elapsedMs} ms）`;
      if (writeMd) {
        await refreshSummary();
      }
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      runningLedger = false;
    }
  }

  async function generateIchorGallery() {
    if (!isDesktopRuntime || buildingGallery) return;
    buildingGallery = true;
    try {
      const rep = await invoke<IchorGalleryReport>("build_ichor_gallery", { openAfter: true });
      playHealingSfx("complete");
      statusMsg = `神血宣纸作品册已生成并打开（收录 ${rep.totalCount} 件，耗时 ${rep.elapsedMs} ms）`;
      await refreshSummary();
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : String(err);
    } finally {
      buildingGallery = false;
    }
  }

  async function renderIchorSilk(nextSeed?: number, nextPalette?: number) {
    if (typeof nextSeed === "number") silkSeed = nextSeed;
    if (typeof nextPalette === "number") silkPalette = nextPalette;
    silkError = "";
    if (!silkCanvas) return;
    try {
      if (!silkExports) {
        const res = await fetch("/wasm/xuanji_silk_ink.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        silkBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        silkExports = inst.instance.exports as unknown as IchorSilkExports;
      }
      const e = silkExports;
      const fbBase = Number(e.get_fb_base());
      const w = 512;
      const h = 256;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_silk(BigInt(silkSeed), BigInt(silkPalette)));
      silkMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = silkCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      silkError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveSilkSnapshot() {
    if (!silkCanvas) return;
    silkCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-silk-p${silkPalette}-${silkSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血宣纸底纹已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runIchorVaultAudit(false);
        } else {
          statusMsg = "神血宣纸底纹已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存底纹失败";
      }
    }, "image/png");
  }

  interface IchorCeladonExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_celadon: (seed: bigint, palette: bigint) => bigint;
  }

  const CELADON_KILNS = ["哥窑金丝", "汝窑天青", "官窑粉青", "钧窑窑变"] as const;
  let celadonCanvas: HTMLCanvasElement | null = null;
  let celadonExports: IchorCeladonExports | null = null;
  let celadonBytes = 0;
  let celadonMs = 0;
  let celadonSeed = 20261230;
  let celadonPalette = 0;
  let celadonError = "";

  async function renderIchorCeladon(nextSeed?: number, nextPalette?: number) {
    if (typeof nextSeed === "number") celadonSeed = nextSeed;
    if (typeof nextPalette === "number") celadonPalette = nextPalette;
    celadonError = "";
    if (!celadonCanvas) return;
    try {
      if (!celadonExports) {
        const res = await fetch("/wasm/xuanji_ge_celadon.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        celadonBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        celadonExports = inst.instance.exports as unknown as IchorCeladonExports;
      }
      const e = celadonExports;
      const fbBase = Number(e.get_fb_base());
      const w = 384;
      const h = 256;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_celadon(BigInt(celadonSeed), BigInt(celadonPalette)));
      celadonMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = celadonCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      celadonError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveCeladonSnapshot() {
    if (!celadonCanvas) return;
    celadonCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-celadon-k${celadonPalette}-${celadonSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血名窑瓷纹已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runIchorVaultAudit(false);
        } else {
          statusMsg = "神血名窑瓷纹已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存瓷纹失败";
      }
    }, "image/png");
  }

  interface IchorBrocadeExports {
    memory: WebAssembly.Memory;
    get_fb_base: () => bigint;
    render_brocade: (pattern: bigint, seed: bigint) => bigint;
  }

  const BROCADE_PATTERNS = ["万字锦", "青瓷回纹", "墨玉龟背", "朱砂菱格"] as const;
  let brocadeCanvas: HTMLCanvasElement | null = null;
  let brocadeExports: IchorBrocadeExports | null = null;
  let brocadeBytes = 0;
  let brocadeMs = 0;
  let brocadePattern = 0;
  let brocadeSeed = 108;
  let brocadeError = "";

  async function renderIchorBrocade(nextPattern?: number, nextSeed?: number) {
    if (typeof nextPattern === "number") brocadePattern = nextPattern;
    if (typeof nextSeed === "number") brocadeSeed = nextSeed;
    brocadeError = "";
    if (!brocadeCanvas) return;
    try {
      if (!brocadeExports) {
        const res = await fetch("/wasm/xuanji_brocade_weave.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        brocadeBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        brocadeExports = inst.instance.exports as unknown as IchorBrocadeExports;
      }
      const e = brocadeExports;
      const fbBase = Number(e.get_fb_base());
      const w = 256;
      const h = 192;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_brocade(BigInt(brocadePattern), BigInt(brocadeSeed)));
      brocadeMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = brocadeCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      brocadeError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveBrocadeSnapshot() {
    if (!brocadeCanvas) return;
    brocadeCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-brocade-p${brocadePattern}-${brocadeSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血宋锦纹样已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runIchorVaultAudit(false);
        } else {
          statusMsg = "神血宋锦纹样已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存织锦失败";
      }
    }, "image/png");
  }

  interface IchorLacquerExports {
    memory: WebAssembly.Memory;
    render_lacquer_kintsugi: (style: bigint, seed: bigint) => bigint;
  }

  const LACQUER_STYLES = ["黑漆金缮", "朱漆螺钿", "青漆描金", "犀皮斑漆"] as const;
  let lacquerCanvas: HTMLCanvasElement | null = null;
  let lacquerExports: IchorLacquerExports | null = null;
  let lacquerBytes = 0;
  let lacquerMs = 0;
  let lacquerStyle = 0;
  let lacquerSeed = 64;
  let lacquerError = "";

  async function renderIchorLacquer(nextStyle?: number, nextSeed?: number) {
    if (typeof nextStyle === "number") lacquerStyle = nextStyle;
    if (typeof nextSeed === "number") lacquerSeed = nextSeed;
    lacquerError = "";
    if (!lacquerCanvas) return;
    try {
      if (!lacquerExports) {
        const res = await fetch("/wasm/xuanji_lacquer_kintsugi.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        lacquerBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        lacquerExports = inst.instance.exports as unknown as IchorLacquerExports;
      }
      const e = lacquerExports;
      const fbBase = 4096;
      const w = 256;
      const h = 192;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_lacquer_kintsugi(BigInt(lacquerStyle), BigInt(lacquerSeed)));
      lacquerMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = lacquerCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      lacquerError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveLacquerSnapshot() {
    if (!lacquerCanvas) return;
    lacquerCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-lacquer-s${lacquerStyle}-${lacquerSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血大漆金缮已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runIchorVaultAudit(false);
        } else {
          statusMsg = "神血大漆金缮已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存漆器失败";
      }
    }, "image/png");
  }

  interface IchorJadeBiExports {
    memory: WebAssembly.Memory;
    render_jade_bi: (mineral: bigint, seed: bigint) => bigint;
  }

  const JADE_MINERALS = ["和田羊脂", "龙泉青玉", "墨玉玄璧", "古沁黄玉"] as const;
  let jadeCanvas: HTMLCanvasElement | null = null;
  let jadeExports: IchorJadeBiExports | null = null;
  let jadeBytes = 0;
  let jadeMs = 0;
  let jadeMineral = 1;
  let jadeSeed = 88;
  let jadeError = "";

  async function renderIchorJadeBi(nextMineral?: number, nextSeed?: number) {
    if (typeof nextMineral === "number") jadeMineral = nextMineral;
    if (typeof nextSeed === "number") jadeSeed = nextSeed;
    jadeError = "";
    if (!jadeCanvas) return;
    try {
      if (!jadeExports) {
        const res = await fetch("/wasm/xuanji_jade_bi.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        jadeBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        jadeExports = inst.instance.exports as unknown as IchorJadeBiExports;
      }
      const e = jadeExports;
      const fbBase = 4096;
      const w = 256;
      const h = 192;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_jade_bi(BigInt(jadeMineral), BigInt(jadeSeed)));
      jadeMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = jadeCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      jadeError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveJadeBiSnapshot() {
    if (!jadeCanvas) return;
    jadeCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-jadebi-m${jadeMineral}-${jadeSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血玉璧云雷已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runIchorVaultAudit(false);
        } else {
          statusMsg = "神血玉璧云雷已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存玉璧失败";
      }
    }, "image/png");
  }

  interface GraceVaultHashReport {
    engine: string;
    totalFiles: number;
    totalBytes: number;
    uniqueHashes: number;
    duplicateFiles: number;
    reclaimableBytes: number;
    vaultFingerprint: string;
    elapsedMs: number;
  }

  let graceVault: GraceVaultHashReport | null = null;
  let graceVaultBusy = false;
  let graceVaultError = "";

  async function runGraceVaultHash() {
    if (!isDesktopRuntime) return;
    graceVaultBusy = true;
    graceVaultError = "";
    try {
      graceVault = await invoke<GraceVaultHashReport>("run_grace_vault_hash");
    } catch (err) {
      graceVaultError = err instanceof Error ? err.message : String(err);
    } finally {
      graceVaultBusy = false;
    }
  }

  interface GraceFractalExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, seed: bigint) => bigint;
  }

  const GRACE_FRACTAL_PALETTES = ["青绿山岚", "朱砂丹霞", "宣纸焦墨", "金箔星云"] as const;
  let fractalCanvas: HTMLCanvasElement | null = null;
  let fractalExports: GraceFractalExports | null = null;
  let fractalBytes = 0;
  let fractalMs = 0;
  let fractalPalette = 0;
  let fractalSeed = 0;
  let fractalError = "";

  async function renderGraceFractal(nextPalette?: number, nextSeed?: number) {
    if (typeof nextPalette === "number") fractalPalette = nextPalette;
    if (typeof nextSeed === "number") fractalSeed = nextSeed;
    fractalError = "";
    if (!fractalCanvas) return;
    try {
      if (!fractalExports) {
        const res = await fetch("/wasm/xuanji_grace_fractal.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        fractalBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        fractalExports = inst.instance.exports as unknown as GraceFractalExports;
      }
      const fn = fractalExports.eval_pixel_rgba;
      const w = 256;
      const h = 192;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(fractalPalette);
      const seedB = BigInt(fractalSeed);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, seedB)) >>> 0;
        }
      }
      fractalMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = fractalCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      fractalError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveFractalSnapshot() {
    if (!fractalCanvas) return;
    fractalCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-fractal-p${fractalPalette}-${fractalSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 分形画境已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 分形画境已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存分形失败";
      }
    }, "image/png");
  }

  interface GraceTaijiExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, style: bigint, phase: bigint) => bigint;
  }

  const GRACE_TAIJI_STYLES = ["宣纸松烟", "官窑天青", "朱砂宫印", "紫金星枢"] as const;
  let taijiCanvas: HTMLCanvasElement | null = null;
  let taijiExports: GraceTaijiExports | null = null;
  let taijiBytes = 0;
  let taijiMs = 0;
  let taijiStyle = 0;
  let taijiPhase = 0;
  let taijiError = "";

  async function renderGraceTaiji(nextStyle?: number, nextPhase?: number) {
    if (typeof nextStyle === "number") taijiStyle = nextStyle;
    if (typeof nextPhase === "number") taijiPhase = nextPhase;
    taijiError = "";
    if (!taijiCanvas) return;
    try {
      if (!taijiExports) {
        const res = await fetch("/wasm/xuanji_grace_taiji.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        taijiBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        taijiExports = inst.instance.exports as unknown as GraceTaijiExports;
      }
      const fn = taijiExports.eval_pixel_rgba;
      const w = 220;
      const h = 220;
      const u32 = new Uint32Array(w * h);
      const styleB = BigInt(taijiStyle);
      const phaseB = BigInt(taijiPhase);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, styleB, phaseB)) >>> 0;
        }
      }
      taijiMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = taijiCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      taijiError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveTaijiSnapshot() {
    if (!taijiCanvas) return;
    taijiCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-taiji-s${taijiStyle}-p${taijiPhase}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 太极八卦图腾已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 太极八卦图腾已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存太极图腾失败";
      }
    }, "image/png");
  }

  interface GraceWaveExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, rhythm: bigint) => bigint;
  }

  const GRACE_WAVE_PALETTES = ["石青叠浪", "秘色天青", "鎏金沧海", "松烟墨潮"] as const;
  let waveCanvas: HTMLCanvasElement | null = null;
  let waveExports: GraceWaveExports | null = null;
  let waveBytes = 0;
  let waveMs = 0;
  let wavePalette = 0;
  let waveRhythm = 0;
  let waveError = "";

  async function renderGraceWave(nextPalette?: number, nextRhythm?: number) {
    if (typeof nextPalette === "number") wavePalette = nextPalette;
    if (typeof nextRhythm === "number") waveRhythm = nextRhythm;
    waveError = "";
    if (!waveCanvas) return;
    try {
      if (!waveExports) {
        const res = await fetch("/wasm/xuanji_grace_wave.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        waveBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        waveExports = inst.instance.exports as unknown as GraceWaveExports;
      }
      const fn = waveExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(wavePalette);
      const rhyB = BigInt(waveRhythm);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, rhyB)) >>> 0;
        }
      }
      waveMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = waveCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      waveError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveWaveSnapshot() {
    if (!waveCanvas) return;
    waveCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-wave-p${wavePalette}-r${waveRhythm}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 海水江崖纹已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 海水江崖纹已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存浪纹失败";
      }
    }, "image/png");
  }

  interface GraceIndexMatch {
    name: string;
    sizeBytes: number;
    matchIn: string;
    snippet: string;
  }

  interface GraceWorkspaceIndexReport {
    engine: string;
    dir: string;
    query: string;
    totalFiles: number;
    totalBytes: number;
    docsCount: number;
    imagesCount: number;
    audioCount: number;
    videoCount: number;
    otherCount: number;
    matchedCount: number;
    wyhashDigest: string;
    matches: GraceIndexMatch[];
    elapsedMs: number;
  }

  let graceIndex: GraceWorkspaceIndexReport | null = null;
  let graceIndexQuery = "";
  let graceIndexBusy = false;
  let graceIndexError = "";

  async function runGraceWorkspaceIndex() {
    if (!isDesktopRuntime || graceIndexBusy) return;
    graceIndexBusy = true;
    graceIndexError = "";
    try {
      graceIndex = await invoke<GraceWorkspaceIndexReport>("run_grace_workspace_index", {
        query: graceIndexQuery.trim() || null
      });
    } catch (err) {
      graceIndexError = err instanceof Error ? err.message : String(err);
    } finally {
      graceIndexBusy = false;
    }
  }

  interface GraceLatticeExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, style: bigint, seed: bigint) => bigint;
  }

  const GRACE_LATTICE_STYLES = ["楠木宣窗", "官窑冰裂", "漆金朱栏", "松烟月影"] as const;
  let latticeCanvas: HTMLCanvasElement | null = null;
  let latticeExports: GraceLatticeExports | null = null;
  let latticeBytes = 0;
  let latticeMs = 0;
  let latticeStyle = 0;
  let latticeSeed = 0;
  let latticeError = "";

  async function renderGraceLattice(nextStyle?: number, nextSeed?: number) {
    if (typeof nextStyle === "number") latticeStyle = nextStyle;
    if (typeof nextSeed === "number") latticeSeed = nextSeed;
    latticeError = "";
    if (!latticeCanvas) return;
    try {
      if (!latticeExports) {
        const res = await fetch("/wasm/xuanji_grace_lattice.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        latticeBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        latticeExports = inst.instance.exports as unknown as GraceLatticeExports;
      }
      const fn = latticeExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const stB = BigInt(latticeStyle);
      const sdB = BigInt(latticeSeed);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, stB, sdB)) >>> 0;
        }
      }
      latticeMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = latticeCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      latticeError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveLatticeSnapshot() {
    if (!latticeCanvas) return;
    latticeCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-lattice-s${latticeStyle}-${latticeSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 冰裂纹窗棂已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 冰裂纹窗棂已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存窗棂失败";
      }
    }, "image/png");
  }

  interface GraceAssetManifestReport {
    engine: string;
    dir: string;
    generatedAt: number;
    fileCount: number;
    totalBytes: number;
    wyhashDigest: string;
    rootSha256: string;
    proofB64url: string;
    elapsedMs: number;
  }

  let graceManifest: GraceAssetManifestReport | null = null;
  let graceManifestBusy = false;
  let graceManifestError = "";

  async function runGraceAssetManifest() {
    if (!isDesktopRuntime || graceManifestBusy) return;
    graceManifestBusy = true;
    graceManifestError = "";
    try {
      graceManifest = await invoke<GraceAssetManifestReport>("run_grace_asset_manifest");
    } catch (err) {
      graceManifestError = err instanceof Error ? err.message : String(err);
    } finally {
      graceManifestBusy = false;
    }
  }

  async function copyGraceManifestProof() {
    if (!graceManifest) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(graceManifest.proofB64url);
        statusMsg = "已复制 Grace 签章证明码";
      } else {
        statusMsg = `证明码：${graceManifest.proofB64url}`;
      }
    } catch {
      statusMsg = `证明码：${graceManifest.proofB64url}`;
    }
  }

  async function saveGraceManifestJson() {
    if (!graceManifest) return;
    try {
      const blob = new Blob([JSON.stringify(graceManifest, null, 2)], { type: "application/json" });
      const res = await saveBlobToAtelier(blob, `xuanji-grace-manifest-${Date.now()}.json`);
      if (res.native && res.savedPath) {
        statusMsg = `Grace 资产签章清单已存入作品匣：${res.savedPath}`;
        await refreshSummary();
      } else {
        statusMsg = "Grace 资产签章清单已保存";
      }
    } catch (err) {
      statusMsg = err instanceof Error ? err.message : "保存清单失败";
    }
  }

  interface GraceCloudExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, drift: bigint) => bigint;
  }

  const GRACE_CLOUD_PALETTES = ["天青流云", "朱砂瑞云", "鎏金紫云", "松烟淡云"] as const;
  let cloudCanvas: HTMLCanvasElement | null = null;
  let cloudExports: GraceCloudExports | null = null;
  let cloudBytes = 0;
  let cloudMs = 0;
  let cloudPalette = 0;
  let cloudDrift = 0;
  let cloudError = "";

  async function renderGraceCloud(nextPalette?: number, nextDrift?: number) {
    if (typeof nextPalette === "number") cloudPalette = nextPalette;
    if (typeof nextDrift === "number") cloudDrift = nextDrift;
    cloudError = "";
    if (!cloudCanvas) return;
    try {
      if (!cloudExports) {
        const res = await fetch("/wasm/xuanji_grace_cloud.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        cloudBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        cloudExports = inst.instance.exports as unknown as GraceCloudExports;
      }
      const fn = cloudExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(cloudPalette);
      const drB = BigInt(cloudDrift);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, drB)) >>> 0;
        }
      }
      cloudMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = cloudCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      cloudError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveCloudSnapshot() {
    if (!cloudCanvas) return;
    cloudCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-cloud-p${cloudPalette}-d${cloudDrift}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 祥云纹已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 祥云纹已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存祥云纹失败";
      }
    }, "image/png");
  }

  interface GraceBambooExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, breeze: bigint) => bigint;
  }

  const GRACE_BAMBOO_PALETTES = ["宣纸墨竹", "青绿翠竹", "金箔夜竹", "朱砂红竹"] as const;
  let bambooCanvas: HTMLCanvasElement | null = null;
  let bambooExports: GraceBambooExports | null = null;
  let bambooBytes = 0;
  let bambooMs = 0;
  let bambooPalette = 0;
  let bambooBreeze = 0;
  let bambooError = "";

  async function renderGraceBamboo(nextPalette?: number, nextBreeze?: number) {
    if (typeof nextPalette === "number") bambooPalette = nextPalette;
    if (typeof nextBreeze === "number") bambooBreeze = nextBreeze;
    bambooError = "";
    if (!bambooCanvas) return;
    try {
      if (!bambooExports) {
        const res = await fetch("/wasm/xuanji_grace_bamboo.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        bambooBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        bambooExports = inst.instance.exports as unknown as GraceBambooExports;
      }
      const fn = bambooExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(bambooPalette);
      const brB = BigInt(bambooBreeze);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, brB)) >>> 0;
        }
      }
      bambooMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = bambooCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      bambooError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveBambooSnapshot() {
    if (!bambooCanvas) return;
    bambooCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-bamboo-p${bambooPalette}-b${bambooBreeze}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 墨竹清影已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 墨竹清影已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存墨竹失败";
      }
    }, "image/png");
  }

  interface GraceRankItem {
    rank: number;
    name: string;
    sizeBytes: number;
    mtime: number;
  }

  interface GraceRankReport {
    engine: string;
    sortMode: string;
    totalFiles: number;
    totalBytes: number;
    avgBytes: number;
    maxBytes: number;
    items: GraceRankItem[];
    elapsedMs: number;
  }

  let graceRank: GraceRankReport | null = null;
  let graceRankMode: "size" | "mtime" | "name" = "size";
  let graceRankBusy = false;
  let graceRankError = "";

  async function runGraceRankWorks(nextMode?: "size" | "mtime" | "name") {
    if (nextMode) graceRankMode = nextMode;
    if (!isDesktopRuntime || graceRankBusy) return;
    graceRankBusy = true;
    graceRankError = "";
    try {
      graceRank = await invoke<GraceRankReport>("run_grace_rank_works", { sortMode: graceRankMode });
    } catch (err) {
      graceRankError = err instanceof Error ? err.message : String(err);
    } finally {
      graceRankBusy = false;
    }
  }

  interface GracePlumExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, season: bigint) => bigint;
  }

  const GRACE_PLUM_PALETTES = ["宣纸红梅", "月下白梅", "金箔腊梅", "青绿春梅"] as const;
  let plumCanvas: HTMLCanvasElement | null = null;
  let plumExports: GracePlumExports | null = null;
  let plumBytes = 0;
  let plumMs = 0;
  let plumPalette = 0;
  let plumSeason = 0;
  let plumError = "";

  async function renderGracePlum(nextPalette?: number, nextSeason?: number) {
    if (typeof nextPalette === "number") plumPalette = nextPalette;
    if (typeof nextSeason === "number") plumSeason = nextSeason;
    plumError = "";
    if (!plumCanvas) return;
    try {
      if (!plumExports) {
        const res = await fetch("/wasm/xuanji_grace_plum.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        plumBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        plumExports = inst.instance.exports as unknown as GracePlumExports;
      }
      const fn = plumExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(plumPalette);
      const seaB = BigInt(plumSeason);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, seaB)) >>> 0;
        }
      }
      plumMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = plumCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      plumError = err instanceof Error ? err.message : String(err);
    }
  }

  async function savePlumSnapshot() {
    if (!plumCanvas) return;
    plumCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-plum-p${plumPalette}-s${plumSeason}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 暗香梅花图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 暗香梅花图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存梅花图失败";
      }
    }, "image/png");
  }

  interface GraceOrchidExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, breeze: bigint) => bigint;
  }

  const GRACE_ORCHID_PALETTES = ["宣纸素兰", "青绿蕙兰", "金箔幽兰", "朱砂春兰"] as const;
  let orchidCanvas: HTMLCanvasElement | null = null;
  let orchidExports: GraceOrchidExports | null = null;
  let orchidBytes = 0;
  let orchidMs = 0;
  let orchidPalette = 0;
  let orchidBreeze = 0;
  let orchidError = "";

  async function renderGraceOrchid(nextPalette?: number, nextBreeze?: number) {
    if (typeof nextPalette === "number") orchidPalette = nextPalette;
    if (typeof nextBreeze === "number") orchidBreeze = nextBreeze;
    orchidError = "";
    if (!orchidCanvas) return;
    try {
      if (!orchidExports) {
        const res = await fetch("/wasm/xuanji_grace_orchid.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        orchidBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        orchidExports = inst.instance.exports as unknown as GraceOrchidExports;
      }
      const fn = orchidExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(orchidPalette);
      const brzB = BigInt(orchidBreeze);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, brzB)) >>> 0;
        }
      }
      orchidMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = orchidCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      orchidError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveOrchidSnapshot() {
    if (!orchidCanvas) return;
    orchidCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-orchid-p${orchidPalette}-b${orchidBreeze}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 幽谷兰花图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 幽谷兰花图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存兰花图失败";
      }
    }, "image/png");
  }

  interface GraceChrysanthemumExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, bloom: bigint) => bigint;
  }

  const GRACE_CHRYSANTHEMUM_PALETTES = ["宣纸秋菊", "墨香白菊", "金箔御菊", "朱砂丹菊"] as const;
  let chrysanthemumCanvas: HTMLCanvasElement | null = null;
  let chrysanthemumExports: GraceChrysanthemumExports | null = null;
  let chrysanthemumBytes = 0;
  let chrysanthemumMs = 0;
  let chrysanthemumPalette = 0;
  let chrysanthemumBloom = 0;
  let chrysanthemumError = "";

  async function renderGraceChrysanthemum(nextPalette?: number, nextBloom?: number) {
    if (typeof nextPalette === "number") chrysanthemumPalette = nextPalette;
    if (typeof nextBloom === "number") chrysanthemumBloom = nextBloom;
    chrysanthemumError = "";
    if (!chrysanthemumCanvas) return;
    try {
      if (!chrysanthemumExports) {
        const res = await fetch("/wasm/xuanji_grace_chrysanthemum.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        chrysanthemumBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        chrysanthemumExports = inst.instance.exports as unknown as GraceChrysanthemumExports;
      }
      const fn = chrysanthemumExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(chrysanthemumPalette);
      const blmB = BigInt(chrysanthemumBloom);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, blmB)) >>> 0;
        }
      }
      chrysanthemumMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = chrysanthemumCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      chrysanthemumError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveChrysanthemumSnapshot() {
    if (!chrysanthemumCanvas) return;
    chrysanthemumCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-chrysanthemum-p${chrysanthemumPalette}-b${chrysanthemumBloom}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 东篱寒菊图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 东篱寒菊图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存寒菊图失败";
      }
    }, "image/png");
  }

  interface GraceLotusExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, ripple: bigint) => bigint;
  }

  const GRACE_LOTUS_PALETTES = ["宣纸青莲", "墨韵白莲", "金箔御莲", "朱砂红莲"] as const;
  let lotusCanvas: HTMLCanvasElement | null = null;
  let lotusExports: GraceLotusExports | null = null;
  let lotusBytes = 0;
  let lotusMs = 0;
  let lotusPalette = 0;
  let lotusRipple = 0;
  let lotusError = "";

  async function renderGraceLotus(nextPalette?: number, nextRipple?: number) {
    if (typeof nextPalette === "number") lotusPalette = nextPalette;
    if (typeof nextRipple === "number") lotusRipple = nextRipple;
    lotusError = "";
    if (!lotusCanvas) return;
    try {
      if (!lotusExports) {
        const res = await fetch("/wasm/xuanji_grace_lotus.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        lotusBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        lotusExports = inst.instance.exports as unknown as GraceLotusExports;
      }
      const fn = lotusExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(lotusPalette);
      const rplB = BigInt(lotusRipple);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, rplB)) >>> 0;
        }
      }
      lotusMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = lotusCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      lotusError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveLotusSnapshot() {
    if (!lotusCanvas) return;
    lotusCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-lotus-p${lotusPalette}-r${lotusRipple}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 出水清莲图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 出水清莲图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存清莲图失败";
      }
    }, "image/png");
  }

  interface GracePineExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, breeze: bigint) => bigint;
  }

  const GRACE_PINE_PALETTES = ["宣纸青松", "墨韵古松", "金箔御松", "朱砂晚松"] as const;
  let pineCanvas: HTMLCanvasElement | null = null;
  let pineExports: GracePineExports | null = null;
  let pineBytes = 0;
  let pineMs = 0;
  let pinePalette = 0;
  let pineBreeze = 0;
  let pineError = "";

  async function renderGracePine(nextPalette?: number, nextBreeze?: number) {
    if (typeof nextPalette === "number") pinePalette = nextPalette;
    if (typeof nextBreeze === "number") pineBreeze = nextBreeze;
    pineError = "";
    if (!pineCanvas) return;
    try {
      if (!pineExports) {
        const res = await fetch("/wasm/xuanji_grace_pine.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        pineBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        pineExports = inst.instance.exports as unknown as GracePineExports;
      }
      const fn = pineExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(pinePalette);
      const bzB = BigInt(pineBreeze);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, bzB)) >>> 0;
        }
      }
      pineMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = pineCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      pineError = err instanceof Error ? err.message : String(err);
    }
  }

  async function savePineSnapshot() {
    if (!pineCanvas) return;
    pineCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-pine-p${pinePalette}-b${pineBreeze}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 青松苍翠图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 青松苍翠图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存青松图失败";
      }
    }, "image/png");
  }

  interface GraceCraneExports {
    eval_pixel_rgba: (px: bigint, py: bigint, w: bigint, h: bigint, palette: bigint, pose: bigint) => bigint;
  }

  const GRACE_CRANE_PALETTES = ["宣纸丹顶", "墨韵松鹤", "金箔御鹤", "青绿仙鹤"] as const;
  let craneCanvas: HTMLCanvasElement | null = null;
  let craneExports: GraceCraneExports | null = null;
  let craneBytes = 0;
  let craneMs = 0;
  let cranePalette = 0;
  let cranePose = 0;
  let craneError = "";

  async function renderGraceCrane(nextPalette?: number, nextPose?: number) {
    if (typeof nextPalette === "number") cranePalette = nextPalette;
    if (typeof nextPose === "number") cranePose = nextPose;
    craneError = "";
    if (!craneCanvas) return;
    try {
      if (!craneExports) {
        const res = await fetch("/wasm/xuanji_grace_crane.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        craneBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        craneExports = inst.instance.exports as unknown as GraceCraneExports;
      }
      const fn = craneExports.eval_pixel_rgba;
      const w = 256;
      const h = 160;
      const u32 = new Uint32Array(w * h);
      const palB = BigInt(cranePalette);
      const psB = BigInt(cranePose);
      const wB = BigInt(w);
      const hB = BigInt(h);
      const t0 = performance.now();
      for (let y = 0; y < h; y++) {
        const yB = BigInt(y);
        const row = y * w;
        for (let x = 0; x < w; x++) {
          u32[row + x] = Number(fn(BigInt(x), yB, wB, hB, palB, psB)) >>> 0;
        }
      }
      craneMs = Math.max(1, Math.round(performance.now() - t0));
      const ctx = craneCanvas.getContext("2d");
      if (ctx) {
        const bytes = new Uint8ClampedArray(u32.buffer);
        ctx.putImageData(new ImageData(bytes, w, h), 0, 0);
      }
    } catch (err) {
      craneError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveCraneSnapshot() {
    if (!craneCanvas) return;
    craneCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-grace-crane-p${cranePalette}-s${cranePose}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `Grace 丹顶仙鹤图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "Grace 丹顶仙鹤图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存仙鹤图失败";
      }
    }, "image/png");
  }

  interface IchorBellChimeExports {
    memory: WebAssembly.Memory;
    render_bell_chime: (patina: bigint, seed: bigint) => bigint;
  }

  const ICHOR_BELL_PATINAS = ["青铜鎏金", "翡翠铜绿", "玄铁古钟", "朱砂礼器"] as const;
  let bellCanvas: HTMLCanvasElement | null = null;
  let bellExports: IchorBellChimeExports | null = null;
  let bellBytes = 0;
  let bellMs = 0;
  let bellPatina = 0;
  let bellSeed = 1;
  let bellError = "";

  async function renderIchorBellChime(nextPatina?: number, nextSeed?: number) {
    if (typeof nextPatina === "number") bellPatina = nextPatina;
    if (typeof nextSeed === "number") bellSeed = nextSeed;
    bellError = "";
    if (!bellCanvas) return;
    try {
      if (!bellExports) {
        const res = await fetch("/wasm/xuanji_bell_chime.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        bellBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        bellExports = inst.instance.exports as unknown as IchorBellChimeExports;
      }
      const e = bellExports;
      const fbBase = 4096;
      const w = 256;
      const h = 192;
      const needed = fbBase + w * h * 4;
      if (e.memory.buffer.byteLength < needed) {
        e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
      }
      const t0 = performance.now();
      const written = Number(e.render_bell_chime(BigInt(bellPatina), BigInt(bellSeed)));
      bellMs = Math.max(1, Math.round(performance.now() - t0));
      const pixels = new Uint8ClampedArray(e.memory.buffer, fbBase, written).slice();
      const ctx = bellCanvas.getContext("2d");
      if (ctx) {
        ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
      }
    } catch (err) {
      bellError = err instanceof Error ? err.message : String(err);
    }
  }

  async function saveBellSnapshot() {
    if (!bellCanvas) return;
    bellCanvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        const res = await saveBlobToAtelier(blob, `xuanji-ichor-bell-p${bellPatina}-s${bellSeed}.png`);
        if (res.native && res.savedPath) {
          statusMsg = `神血编钟青铜图已存入作品匣：${res.savedPath}`;
          await refreshSummary();
          void runGraceVaultHash();
        } else {
          statusMsg = "神血编钟青铜图已保存";
        }
      } catch (err) {
        statusMsg = err instanceof Error ? err.message : "保存编钟图失败";
      }
    }, "image/png");
  }

  interface GraceSummaryBucket {
    count: number;
    bytes: number;
  }

  interface GraceSummaryReport {
    engine: string;
    totalFiles: number;
    totalBytes: number;
    elapsedMs: number;
    categories: {
      image: GraceSummaryBucket;
      audio: GraceSummaryBucket;
      video: GraceSummaryBucket;
      doc: GraceSummaryBucket;
      other: GraceSummaryBucket;
    };
  }

  let graceSummary: GraceSummaryReport | null = null;
  let graceSummaryBusy = false;
  let graceSummaryError = "";

  async function runGraceWorkspaceSummary() {
    if (!isDesktopRuntime || graceSummaryBusy) return;
    graceSummaryBusy = true;
    graceSummaryError = "";
    try {
      graceSummary = await invoke<GraceSummaryReport>("run_grace_workspace_summary");
    } catch (err) {
      graceSummaryError = err instanceof Error ? err.message : String(err);
    } finally {
      graceSummaryBusy = false;
    }
  }

  let hydrationToken = 0;
  function runProgressiveAtelierHydration() {
    const token = ++hydrationToken;
    const tasks: Array<() => void> = [
      () => { if (orbitCanvas && !orbitRaf) void startIchorOrbit(); },
      () => { if (cymaticsCanvas && !cymaticsRaf) void startIchorCymatics(); },
      () => { if (isDesktopRuntime && !graceVault) void runGraceVaultHash(); },
      () => { if (isDesktopRuntime && !graceRank) void runGraceRankWorks(); },
      () => { if (isDesktopRuntime && !graceSummary) void runGraceWorkspaceSummary(); },
      () => { if (isDesktopRuntime && !graceIndex) void runGraceWorkspaceIndex(); },
      () => { if (isDesktopRuntime && !graceManifest) void runGraceAssetManifest(); },
      () => { if (landscapeCanvas) void renderIchorLandscape(); },
      () => { if (sealCanvas) void renderIchorSeal(); },
      () => { if (astrolabeCanvas) void renderIchorAstrolabe(); },
      () => { if (silkCanvas) void renderIchorSilk(); },
      () => { if (celadonCanvas) void renderIchorCeladon(); },
      () => { if (brocadeCanvas) void renderIchorBrocade(); },
      () => { if (lacquerCanvas) void renderIchorLacquer(); },
      () => { if (jadeCanvas) void renderIchorJadeBi(); },
      () => { if (bellCanvas) void renderIchorBellChime(); },
      () => { if (fractalCanvas) void renderGraceFractal(); },
      () => { if (taijiCanvas) void renderGraceTaiji(); },
      () => { if (waveCanvas) void renderGraceWave(); },
      () => { if (latticeCanvas) void renderGraceLattice(); },
      () => { if (cloudCanvas) void renderGraceCloud(); },
      () => { if (bambooCanvas) void renderGraceBamboo(); },
      () => { if (plumCanvas) void renderGracePlum(); },
      () => { if (orchidCanvas) void renderGraceOrchid(); },
      () => { if (chrysanthemumCanvas) void renderGraceChrysanthemum(); },
      () => { if (lotusCanvas) void renderGraceLotus(); },
      () => { if (pineCanvas) void renderGracePine(); },
      () => { if (craneCanvas) void renderGraceCrane(); },
    ];
    let idx = 0;
    const step = () => {
      if (token !== hydrationToken || !open || activeTab !== "ichor") return;
      if (idx >= tasks.length) return;
      tasks[idx++]();
      setTimeout(step, 24);
    };
    setTimeout(step, 16);
  }

  function stopOrbitLoop() {
    if (orbitRaf) {
      cancelAnimationFrame(orbitRaf);
      orbitRaf = 0;
    }
    stopCymaticsLoop();
  }

  async function startIchorOrbit() {
    stopOrbitLoop();
    orbitError = "";
    try {
      if (!ichorMarkImg) {
        const img = new Image();
        img.src = "/assets/ichor/ichor-mark-transparent.svg";
        ichorMarkImg = img;
      }
      if (!orbitExports) {
        const res = await fetch("/wasm/xuanji_orbit.wasm");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        orbitBytes = buf.byteLength;
        const inst = await WebAssembly.instantiate(buf);
        orbitExports = inst.instance.exports as unknown as IchorOrbitExports;
        orbitExports.init(BigInt(Date.now() & 0x7fffffff));
      }
      if (orbitCanvas) {
        const initCtx = orbitCanvas.getContext("2d");
        if (initCtx) {
          initCtx.fillStyle = "#f6f1e7";
          initCtx.fillRect(0, 0, orbitCanvas.width, orbitCanvas.height);
        }
      }
      let lastOrbitTs = 0;
      const tickFrame = (ts: number) => {
        if (!open || activeTab !== "ichor" || !orbitCanvas || !orbitExports) {
          orbitRaf = 0;
          return;
        }
        if (document.hidden || !shouldRenderCanvasFrame(lastOrbitTs, ts)) {
          orbitRaf = requestAnimationFrame(tickFrame);
          return;
        }
        lastOrbitTs = ts;
        const ctx = orbitCanvas.getContext("2d");
        if (!ctx) return;
        const w = orbitCanvas.width;
        const h = orbitCanvas.height;

        const tick = Number(
          orbitExports.step(
            BigInt(Math.round(orbitPointerX)),
            BigInt(Math.round(orbitPointerY)),
            orbitPulling ? 1n : 0n,
            BigInt(orbitMode),
          ),
        );
        orbitTicks = tick;
        orbitScore = Number(orbitExports.get_state(2n));
        orbitEnergy = Number(orbitExports.get_state(3n));

        // Warm Xuan-paper ink-trail persistence
        ctx.fillStyle = "rgba(246, 241, 231, 0.24)";
        ctx.fillRect(0, 0, w, h);

        // Subtle Song astrolabe rings
        const cx = w * 0.5;
        const cy = h * 0.5;
        ctx.save();
        ctx.strokeStyle = "rgba(63, 102, 89, 0.14)";
        ctx.lineWidth = 1;
        for (const r of [42, 82, 122]) {
          ctx.beginPath();
          ctx.arc(cx, cy, r, 0, Math.PI * 2);
          ctx.stroke();
        }
        if (ichorMarkImg && ichorMarkImg.complete && ichorMarkImg.naturalWidth > 0) {
          ctx.globalAlpha = 0.16;
          ctx.drawImage(ichorMarkImg, cx - 24, cy - 24, 48, 48);
          ctx.globalAlpha = 1;
        }

        // Golden pulse wave from click
        const pulseR = Number(orbitExports.get_state(6n));
        if (pulseR > 0) {
          const px = (Number(orbitExports.get_state(4n)) / 1000000) * w;
          const py = (Number(orbitExports.get_state(5n)) / 1000000) * h;
          const rad = (pulseR / 1000000) * Math.min(w, h) * 0.9;
          const alpha = Math.max(0, 0.55 - pulseR / 1200000);
          ctx.strokeStyle = `rgba(201, 169, 106, ${alpha.toFixed(3)})`;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(px, py, rad, 0, Math.PI * 2);
          ctx.stroke();
        }

        // Render 48 pure-Ichor fixed-point particles
        const count = Number(orbitExports.particle_count());
        const palette = ["#3f6659", "#c9a96a", "#b64234"];
        for (let i = 0; i < count; i++) {
          const bi = BigInt(i);
          const x = (Number(orbitExports.get_particle_field(bi, 0n)) / 1000000) * w;
          const y = (Number(orbitExports.get_particle_field(bi, 1n)) / 1000000) * h;
          const en = Number(orbitExports.get_particle_field(bi, 4n));
          const kind = Number(orbitExports.get_particle_field(bi, 5n)) % 3;
          const radius = 2.1 + (en / 1000) * 3.1;

          ctx.fillStyle = palette[kind];
          ctx.beginPath();
          ctx.arc(x, y, radius, 0, Math.PI * 2);
          ctx.fill();

          if (kind === 1 || kind === 2) {
            ctx.fillStyle = kind === 1 ? "rgba(201, 169, 106, 0.22)" : "rgba(182, 66, 52, 0.18)";
            ctx.beginPath();
            ctx.arc(x, y, radius * 2.2, 0, Math.PI * 2);
            ctx.fill();
          }
        }
        ctx.restore();
        orbitRaf = requestAnimationFrame(tickFrame);
      };
      orbitRaf = requestAnimationFrame(tickFrame);
    } catch (err) {
      orbitError = err instanceof Error ? err.message : String(err);
    }
  }

  function handleOrbitPointerMove(e: PointerEvent) {
    if (!orbitCanvas) return;
    const rect = orbitCanvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    orbitPointerX = Math.max(0, Math.min(1000000, ((e.clientX - rect.left) / rect.width) * 1000000));
    orbitPointerY = Math.max(0, Math.min(1000000, ((e.clientY - rect.top) / rect.height) * 1000000));
    orbitPulling = true;
  }

  function handleOrbitClick(e: MouseEvent) {
    if (!orbitCanvas || !orbitExports) return;
    const rect = orbitCanvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const x = Math.round(((e.clientX - rect.left) / rect.width) * 1000000);
    const y = Math.round(((e.clientY - rect.top) / rect.height) * 1000000);
    orbitExports.pulse(BigInt(x), BigInt(y));
    playHealingSfx("bowl");
  }

  function resetOrbit() {
    if (!orbitExports) return;
    orbitExports.init(BigInt(Date.now() & 0x7fffffff));
    playHealingSfx("jade");
    statusMsg = "神血星盘已重新起势";
  }

  async function saveOrbitSnapshot() {
    if (!orbitCanvas) return;
    orbitCanvas.toBlob(async (blob) => {
      if (!blob) return;
      const res = await saveBlobToAtelier(blob, `xuanji-ichor-orbit-${Date.now()}.png`);
      if (res.native && res.savedPath) {
        statusMsg = `神血星轨画作已存入作品匣：${res.savedPath}`;
        await refreshSummary();
        void runIchorVaultAudit(false);
      } else {
        statusMsg = "神血星轨画作已保存";
      }
    }, "image/png");
  }

  $: if (open) {
    void refreshSummary();
  } else {
    stopOrbitLoop();
  }

  $: if (open && activeTab === "ichor") {
    void runIchorVaultAudit(false);
    void refreshIchorSysPulse();
    runProgressiveAtelierHydration();
  } else {
    hydrationToken++;
    stopOrbitLoop();
  }

  onDestroy(() => {
    stopOrbitLoop();
  });
</script>

{#if open}
  <div
    class="mt-backdrop"
    role="dialog"
    aria-modal="true"
    aria-label="器物养护与智脑"
    tabindex="-1"
    onclick={(e) => {
      if (e.target === e.currentTarget) onClose();
    }}
    onkeydown={(e) => {
      if (e.key === "Escape") onClose();
    }}
  >
    <section class="mt-panel" use:xuanjiSpringMount>
      <header
        class="mt-hero"
        class:mt-hero-ai={activeTab === "model"}
        class:mt-hero-ichor={activeTab === "ichor"}
      >
        <div class="mt-hero-copy">
          <span class="mt-kicker">
            {#if activeTab === "model"}
              模型智脑 · 本地与在线
            {:else if activeTab === "ichor"}
              <img class="mt-ichor-mark-inline" src="/assets/ichor/ichor-mark-transparent.svg" alt="Ichor" />
              神血引擎 · Ichor 0.4.0 原生与 Wasm32
            {:else}
              器物养护 · 本机直达
            {/if}
          </span>
          <h3>
            {#if activeTab === "model"}
              模型与智脑接入
            {:else if activeTab === "ichor"}
              神血双引擎工坊
            {:else}
              作品匣与缓存清扫
            {/if}
          </h3>
          <p>
            {#if activeTab === "model"}
              原生直连本地 llama.cpp / Ollama 或在线 OpenAI 兼容接口，免跨域、密钥仅存本机。
            {:else if activeTab === "ichor"}
              纯 Ichor 零 GC 自举内核驱动：1.98 KB Wasm32 星轨微引擎 + 原生硬件 CRC-32C / SHA-256 作品审计。
            {:else}
              直开本机作品文件夹、安全清扫临时缓存，绝不误删正式成品。
            {/if}
          </p>
        </div>
        <button type="button" class="mt-close" onclick={onClose} aria-label="关闭">✕</button>
      </header>

      <div class="mt-tabs" role="tablist" aria-label="养护分类">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "atelier"}
          class="mt-tab"
          class:active={activeTab === "atelier"}
          onclick={() => {
            activeTab = "atelier";
            playHealingSfx("click");
          }}
        >
          作品与缓存
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "model"}
          class="mt-tab"
          class:active={activeTab === "model"}
          onclick={() => {
            activeTab = "model";
            playHealingSfx("click");
          }}
        >
          模型与智脑
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "ichor"}
          class="mt-tab mt-tab-ichor"
          class:active={activeTab === "ichor"}
          onclick={() => {
            activeTab = "ichor";
            playHealingSfx("click");
          }}
        >
          <img class="mt-ichor-tab-icon" src="/assets/ichor/ichor-mark-transparent.svg" alt="" />
          神血工坊
        </button>
      </div>

      <div class="mt-body">
        {#if activeTab === "atelier"}
          <div class="mt-grid">
            <article class="mt-card">
              <div class="mt-card-head">
                <strong>作品匣</strong>
                <span class="mt-badge">{summary ? `${summary.worksFiles} 件 · ${formatBytes(summary.worksBytes)}` : loading ? "扫描中…" : "本机目录"}</span>
              </div>
              <p class="mt-path" title={summary?.worksDir || ""}>{summary?.worksDir || "outputs/"}</p>
              <div class="mt-actions">
                <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime} onclick={() => openFolder("works", "作品匣")}>打开作品匣</button>
                <button type="button" class="mt-btn" disabled={!summary?.worksDir} onclick={() => copyPath(summary?.worksDir || "", "作品匣")}>复制路径</button>
                <button type="button" class="mt-btn mt-btn-ichor" disabled={!isDesktopRuntime || auditingIchor} onclick={() => runIchorVaultAudit(true)}>
                  {auditingIchor ? "核验中…" : "神血校验"}
                </button>
              </div>
            </article>

            <article class="mt-card">
              <div class="mt-card-head">
                <strong>软件缓存</strong>
                <span class="mt-badge">{summary ? `${summary.cacheFiles} 项 · ${formatBytes(summary.cacheBytes)}` : loading ? "扫描中…" : "安全隔离"}</span>
              </div>
              <p class="mt-path" title={summary?.cacheDir || ""}>{summary?.cacheDir || "data/video_cache/"}</p>
              <div class="mt-actions">
                <button type="button" class="mt-btn mt-btn-warm" disabled={!isDesktopRuntime || clearing} onclick={handleClearCache}>{clearing ? "清扫中…" : "清理缓存"}</button>
                <button type="button" class="mt-btn" disabled={!isDesktopRuntime} onclick={() => openFolder("cache", "缓存目录")}>查看缓存</button>
              </div>
            </article>

            <article class="mt-card mt-card-wide">
              <div class="mt-card-head">
                <strong>成品库与运行日志</strong>
                <span class="mt-badge">
                  {summary
                    ? `成品 ${formatBytes(summary.productsBytes)} · 日志 ${formatBytes(summary.logsBytes)}`
                    : "本机数据"}
                </span>
              </div>
              <p class="mt-path" title={summary?.dataDir || ""}>{summary?.dataDir || "本地数据根目录"}</p>
              <div class="mt-actions">
                <button type="button" class="mt-btn" disabled={!isDesktopRuntime} onclick={() => openFolder("products", "成品库")}>打开成品库</button>
                <button type="button" class="mt-btn" disabled={!isDesktopRuntime} onclick={() => openFolder("logs", "运行日志")}>打开日志</button>
                <button type="button" class="mt-btn" disabled={!isDesktopRuntime} onclick={() => openFolder("data", "数据根目录")}>数据根目录</button>
                <button type="button" class="mt-btn" disabled={loading} onclick={refreshSummary}>{loading ? "刷新中…" : "刷新占用"}</button>
              </div>
            </article>
          </div>

          {#if works.length > 0}
            <section class="mt-works">
              <div class="mt-card-head">
                <strong>本机作品画廊 · 直看直听</strong>
                <span class="mt-badge">最近 {works.length} 件</span>
              </div>
              <div class="mt-works-list">
                {#each works as item}
                  <div class="mt-work-row">
                    <span class="mt-kind">{item.kind}</span>
                    <div class="mt-work-meta">
                      <strong title={item.path}>{item.name}</strong>
                      <small>{formatBytes(item.sizeBytes)} · {formatTimeAgo(item.modifiedSecs)}</small>
                    </div>
                    <div class="mt-work-btns">
                      <button type="button" class="mt-btn mt-btn-sm mt-btn-primary" onclick={() => openWorkFile(item)}>打开</button>
                      <button type="button" class="mt-btn mt-btn-sm mt-btn-warm" onclick={() => removeWorkFile(item)}>删稿</button>
                    </div>
                  </div>
                {/each}
              </div>
            </section>
          {/if}
        {:else if activeTab === "model"}
          <article class="mt-card">
            <div class="mt-card-head">
              <strong>快速预设</strong>
              <span class="mt-badge">{modelConfig.mode === "local" ? "本机离线" : "在线接口"}</span>
            </div>
            <div class="mt-presets">
              {#each MODEL_PRESETS as preset}
                <button
                  type="button"
                  class="mt-preset"
                  class:active={modelConfig.preset === preset.id}
                  onclick={() => applyPreset(preset)}
                >
                  {preset.label}
                </button>
              {/each}
            </div>

            <div class="mt-form-grid">
              <label class="mt-field">
                <span>接口地址 (Base URL)</span>
                <input type="text" bind:value={modelConfig.baseUrl} placeholder="http://127.0.0.1:8081/v1" />
              </label>
              <label class="mt-field">
                <span>模型名称</span>
                <input type="text" bind:value={modelConfig.model} placeholder="Qwen4-35B-A3B" />
              </label>
              <label class="mt-field mt-field-wide">
                <span>API Key（本地模型可留空，仅存本机 0600 权限文件）</span>
                <input type="password" bind:value={modelConfig.apiKey} placeholder="sk-...（可选）" autocomplete="off" />
              </label>
            </div>

            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || savingModel} onclick={saveModelConfig}>
                {savingModel ? "保存中…" : "保存配置"}
              </button>
              <button type="button" class="mt-btn" disabled={!isDesktopRuntime || testingModel} onclick={testModelConnection}>
                {testingModel ? "测速中…" : "测速连通"}
              </button>
            </div>
          </article>

          <article class="mt-card">
            <div class="mt-card-head">
              <strong>智脑即刻试写</strong>
              <span class="mt-badge">{aiMeta || "免填直出"}</span>
            </div>
            <textarea class="mt-textarea" rows="2" bind:value={aiPrompt}></textarea>
            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || runningPrompt} onclick={runModelPrompt}>
                {runningPrompt ? "运笔中…" : "立即试写"}
              </button>
              {#if aiReply}
                <button type="button" class="mt-btn" onclick={saveAiReplyToAtelier}>存为文稿</button>
              {/if}
            </div>
            {#if aiReply}
              <div class="mt-reply">{aiReply}</div>
            {/if}
          </article>
        {:else if activeTab === "ichor"}
          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <div class="mt-ichor-title">
                <img class="mt-ichor-logo" src="/assets/ichor/ichor-logo.svg" alt="Ichor" />
                <strong>神血星轨 · Wasm32</strong>
              </div>
              <span class="mt-badge mt-badge-ichor">
                {orbitBytes > 0 ? `${(orbitBytes / 1024).toFixed(2)} KB · 帧 ${orbitTicks} · 共振 ${orbitScore}` : "装载中…"}
              </span>
            </div>

            <div class="mt-orbit-stage">
              <canvas
                bind:this={orbitCanvas}
                width="640"
                height="260"
                class="mt-orbit-canvas"
                onpointermove={handleOrbitPointerMove}
                onpointerleave={() => {
                  orbitPulling = false;
                }}
                onclick={handleOrbitClick}
              ></canvas>
              <div class="mt-orbit-hint">移入聚气 · 点击起涟漪 · 能量 {orbitEnergy}</div>
            </div>

            {#if orbitError}
              <p class="mt-path">Wasm32 提示：{orbitError}</p>
            {/if}

            <div class="mt-actions">
              <button
                type="button"
                class="mt-btn"
                class:mt-btn-primary={orbitMode === 0}
                onclick={() => {
                  orbitMode = 0;
                  playHealingSfx("click");
                }}
              >
                浑天星轨
              </button>
              <button
                type="button"
                class="mt-btn"
                class:mt-btn-primary={orbitMode === 1}
                onclick={() => {
                  orbitMode = 1;
                  playHealingSfx("click");
                }}
              >
                熔金聚气
              </button>
              <button
                type="button"
                class="mt-btn"
                class:mt-btn-primary={orbitMode === 2}
                onclick={() => {
                  orbitMode = 2;
                  playHealingSfx("click");
                }}
              >
                伏羲波纹
              </button>
              <button type="button" class="mt-btn" onclick={resetOrbit}>重置星盘</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveOrbitSnapshot}>存为画作</button>
            </div>
          </article>

          <article class="mt-card">
            <div class="mt-card-head">
              <strong>作品匣神血审计 · Native CLI</strong>
              <span class="mt-badge">
                {ichorAudit ? `${ichorAudit.engine} · ${ichorAudit.elapsedMs} ms` : auditingIchor ? "核验中…" : "零 GC ELF"}
              </span>
            </div>

            {#if ichorAudit}
              <div class="mt-ichor-metrics">
                <div class="mt-metric">
                  <span>作品总数</span>
                  <strong>{ichorAudit.fileCount} 件</strong>
                </div>
                <div class="mt-metric">
                  <span>唯一指纹</span>
                  <strong>{ichorAudit.uniqueCount} 件</strong>
                </div>
                <div class="mt-metric">
                  <span>重复可省</span>
                  <strong>{ichorAudit.duplicateCount} 件 · {formatBytes(ichorAudit.reclaimableBytes)}</strong>
                </div>
                <div class="mt-metric">
                  <span>总校验量</span>
                  <strong>{formatBytes(ichorAudit.totalBytes)}</strong>
                </div>
              </div>

              {#if ichorAudit.items.length > 0}
                <div class="mt-works-list">
                  {#each ichorAudit.items as item}
                    <div class="mt-work-row">
                      <span class="mt-kind" class:mt-kind-dup={item.duplicate}>
                        {item.duplicate ? "重复" : "唯一"}
                      </span>
                      <div class="mt-work-meta">
                        <strong title={item.name}>{item.name}</strong>
                        <small>
                          {formatBytes(item.sizeBytes)} · SHA256 {item.sha256.slice(0, 12)} · CRC32C {item.crc32c}
                        </small>
                      </div>
                    </div>
                  {/each}
                </div>
              {:else}
                <p class="mt-path">作品匣当前为空；点上方「存为画作」即可立刻生成一件神血星轨 PNG 并触发 SHA-256 / CRC-32C 实测。</p>
              {/if}
            {:else if ichorAuditError}
              <p class="mt-path">{ichorAuditError}</p>
            {:else}
              <p class="mt-path">正在调用纯 Ichor 原生二进制 `xuanji-vault-audit` 扫描作品匣…</p>
            {/if}

            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || auditingIchor} onclick={() => runIchorVaultAudit(false)}>
                {auditingIchor ? "核验中…" : "重新核验"}
              </button>
              {#if ichorAudit && ichorAudit.duplicateCount > 0}
                <button type="button" class="mt-btn mt-btn-warm" disabled={!isDesktopRuntime || dedupingIchor} onclick={runIchorVaultDedup}>
                  {dedupingIchor ? "去重中…" : "智能去重"}
                </button>
              {/if}
              <button type="button" class="mt-btn mt-btn-ichor" disabled={!isDesktopRuntime || buildingGallery} onclick={generateIchorGallery}>
                {buildingGallery ? "生成中…" : "生成画廊"}
              </button>
              <button type="button" class="mt-btn mt-btn-ichor" disabled={!isDesktopRuntime || runningLedger} onclick={() => runIchorInkLedger(false)}>
                {runningLedger ? "盘点中…" : "盘点账册"}
              </button>
              <button type="button" class="mt-btn" disabled={!isDesktopRuntime} onclick={() => openFolder("works", "作品匣")}>打开作品匣</button>
            </div>

            {#if inkLedgerReport}
              <div class="xj-ledger-box">
                <div class="xj-ledger-head">
                  <span>神血工坊账册 · {inkLedgerReport.elapsedMs} ms</span>
                  <button type="button" class="mt-btn" disabled={!isDesktopRuntime || runningLedger} onclick={() => runIchorInkLedger(true)}>
                    导出账册
                  </button>
                </div>
                <div class="xj-ledger-grid">
                  <div><small>书画</small><b><NumberFlow value={inkLedgerReport.imgCount} /></b></div>
                  <div><small>音律</small><b><NumberFlow value={inkLedgerReport.mediaCount} /></b></div>
                  <div><small>画廊</small><b><NumberFlow value={inkLedgerReport.webCount} /></b></div>
                  <div><small>文献</small><b><NumberFlow value={inkLedgerReport.docCount} /></b></div>
                  <div><small>其他</small><b><NumberFlow value={inkLedgerReport.otherCount} /></b></div>
                </div>
                <canvas
                  bind:this={ledgerSparkCanvas}
                  width="420"
                  height="104"
                  class="xj-ledger-spark"
                  title={`神血 Wasm32 宣纸脉动曲线 (${sparkMs || 2} ms)`}
                ></canvas>
                {#if inkLedgerReport.largestName}
                  <p class="mt-path" style="margin-top:6px;">
                    合计 {inkLedgerReport.totalFiles} 件（{formatBytes(inkLedgerReport.totalBytes)}）· 最大单件：{inkLedgerReport.largestName}（{formatBytes(inkLedgerReport.largestBytes)}）
                  </p>
                {/if}
              </div>
            {/if}

            <div style="margin-top:12px;padding-top:10px;border-top:1px dashed rgba(63,102,89,0.2);">
              <div style="display:flex;gap:8px;align-items:center;">
                <input
                  type="text"
                  bind:value={vaultSearchQuery}
                  placeholder="神血原生极速检索文件名或文稿内容（如 png / 诗词）…"
                  style="flex:1;padding:7px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.25);background:#fffcf6;color:#1f2b27;font-size:12px;"
                  onkeydown={(e) => { if (e.key === "Enter") void runIchorVaultSearch(); }}
                />
                <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || searchingIchor} onclick={runIchorVaultSearch}>
                  {searchingIchor ? "检索中…" : "极速检索"}
                </button>
              </div>
              {#if vaultSearchReport}
                <p class="mt-path" style="margin-top:6px;">
                  扫描 {vaultSearchReport.scannedCount} 件 · 命中 {vaultSearchReport.matchedCount} 件 · 耗时 {vaultSearchReport.elapsedMs} ms
                </p>
                {#if vaultSearchReport.items.length > 0}
                  <div class="mt-works-list" style="margin-top:6px;">
                    {#each vaultSearchReport.items.slice(0, 6) as hit}
                      <div class="mt-work-row">
                        <div class="mt-work-meta">
                          <strong>{hit.name}</strong>
                          <span>{hit.matchIn === "content" ? "正文命中" : "文件名命中"} · {formatBytes(hit.sizeBytes)}</span>
                        </div>
                        <button type="button" class="mt-btn" onclick={() => openSearchHit(hit)}>打开</button>
                      </div>
                    {/each}
                  </div>
                {/if}
              {/if}
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血山水 · 像素直绘</strong>
              <span class="mt-badge mt-badge-ichor">
                {landscapeBytes > 0 ? `${(landscapeBytes / 1024).toFixed(2)} KB · ${landscapeMs} ms · 640×320` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage">
              <canvas bind:this={landscapeCanvas} width="640" height="320" class="mt-orbit-canvas"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 像素直绘 · 卷号 #{landscapeSeed % 10000}</div>
            </div>
            {#if landscapeError}
              <p class="mt-path">山水引擎提示：{landscapeError}</p>
            {/if}
            <div class="mt-actions">
              <button
                type="button"
                class="mt-btn mt-btn-primary"
                onclick={() => {
                  playHealingSfx("bowl");
                  void renderIchorLandscape((Date.now() & 0x7fffffff) ^ (landscapeSeed * 31));
                }}
              >
                换一卷
              </button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveLandscapeSnapshot}>存为画卷</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血声律水纹 · 五音共振</strong>
              <span class="mt-badge mt-badge-ichor">
                {cymaticsBytes > 0 ? `${(cymaticsBytes / 1024).toFixed(2)} KB · ${cymaticsMs} ms · 256²` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:12px 0;">
              <canvas bind:this={cymaticsCanvas} width="256" height="256" style="width:220px;height:220px;border-radius:50%;box-shadow:0 8px 24px rgba(31,43,39,0.14);"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 克拉尼驻波 · {CYMATICS_TONES[cymaticsTone]}</div>
            </div>
            {#if cymaticsError}
              <p class="mt-path">声纹引擎提示：{cymaticsError}</p>
            {/if}
            <div class="mt-actions">
              {#each CYMATICS_TONES as label, idx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={cymaticsTone === idx}
                  onclick={() => {
                    cymaticsTone = idx;
                    playHealingSfx("bowl");
                  }}
                >
                  {label.slice(0, 1)}音
                </button>
              {/each}
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveCymaticsSnapshot}>存为声纹</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血古印 · 篆刻直绘</strong>
              <span class="mt-badge mt-badge-ichor">
                {sealBytes > 0 ? `${(sealBytes / 1024).toFixed(2)} KB · ${sealMs} ms · ${sealStyle === 0 ? "朱文" : "白文"}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:12px 0;">
              <canvas bind:this={sealCanvas} width="256" height="256" style="width:196px;height:196px;border-radius:12px;box-shadow:0 8px 22px rgba(182,66,52,0.16);"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 仿古斑驳印泥 · 印号 #{sealSeed % 10000}</div>
            </div>
            {#if sealError}
              <p class="mt-path">篆刻引擎提示：{sealError}</p>
            {/if}
            <div class="mt-actions">
              <button
                type="button"
                class="mt-btn"
                class:mt-btn-primary={sealStyle === 0}
                onclick={() => { playHealingSfx("tap"); void renderIchorSeal(sealSeed, 0); }}
              >朱文</button>
              <button
                type="button"
                class="mt-btn"
                class:mt-btn-primary={sealStyle === 1}
                onclick={() => { playHealingSfx("tap"); void renderIchorSeal(sealSeed, 1); }}
              >白文</button>
              <button
                type="button"
                class="mt-btn"
                onclick={() => { playHealingSfx("bowl"); void renderIchorSeal((Date.now() & 0x7fffffff) ^ (sealSeed * 17), sealStyle); }}
              >换一方印</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveSealSnapshot}>存为印章</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血节气星盘 · 二十四节气</strong>
              <span class="mt-badge mt-badge-ichor">
                {astrolabeBytes > 0 ? `${(astrolabeBytes / 1024).toFixed(2)} KB · ${astrolabeMs} ms · ${SOLAR_TERMS_24[astrolabeTermIdx] ?? "节气"}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:12px 0;">
              <canvas bind:this={astrolabeCanvas} width="320" height="320" style="width:236px;height:236px;border-radius:50%;box-shadow:0 10px 26px rgba(27,51,45,0.2);"></canvas>
              <div class="mt-orbit-hint">第 {astrolabeDay} 日 · {SOLAR_TERMS_24[astrolabeTermIdx]} · {astrolabeHour} 时</div>
            </div>
            {#if astrolabeError}
              <p class="mt-path">星盘引擎提示：{astrolabeError}</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("tap"); void renderIchorAstrolabe(astrolabeDay - 15, astrolabeHour); }}>上一节气</button>
              <button type="button" class="mt-btn mt-btn-primary" onclick={() => { playHealingSfx("bowl"); void renderIchorAstrolabe(todayDayOfYear(), new Date().getHours()); }}>今日天象</button>
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("tap"); void renderIchorAstrolabe(astrolabeDay + 15, astrolabeHour); }}>下一节气</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveAstrolabeSnapshot}>存为星图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血宣纸 · 宋韵流云底纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {silkBytes > 0 ? `${(silkBytes / 1024).toFixed(2)} KB · ${silkMs} ms · ${SILK_PALETTES[silkPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage">
              <canvas bind:this={silkCanvas} width="512" height="256" class="mt-orbit-canvas"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 洒金宣纸流云 · 纹号 #{silkSeed % 10000}</div>
            </div>
            {#if silkError}
              <p class="mt-path">底纹引擎提示：{silkError}</p>
            {/if}
            <div class="mt-actions">
              {#each SILK_PALETTES as pLabel, pIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={silkPalette === pIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorSilk(silkSeed, pIdx); }}
                >{pLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorSilk((Date.now() & 0x7fffffff) ^ (silkSeed * 29), silkPalette); }}>换墨韵</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveSilkSnapshot}>存为底纹</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血瓷纹 · 宋代名窑开片</strong>
              <span class="mt-badge mt-badge-ichor xj-liquid-pill">
                <span class="xj-agent-dot"></span>
                {celadonBytes > 0 ? `${(celadonBytes / 1024).toFixed(2)} KB · ${CELADON_KILNS[celadonPalette]} · ${celadonMs} ms` : "名窑开片"}
              </span>
            </div>
            <div class="mt-orbit-stage">
              <canvas bind:this={celadonCanvas} width="384" height="256" class="mt-orbit-canvas"></canvas>
              <div class="mt-orbit-hint">纯 Ichor Voronoi 冰裂纹 · 窑号 #{celadonSeed % 10000}</div>
            </div>
            {#if celadonError}
              <p class="mt-path">瓷纹引擎提示：{celadonError}</p>
            {/if}
            <div class="mt-actions">
              {#each CELADON_KILNS as kLabel, kIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={celadonPalette === kIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorCeladon(celadonSeed, kIdx); }}
                >{kLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorCeladon((Date.now() & 0x7fffffff) ^ (celadonSeed * 37), celadonPalette); }}>换开片</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveCeladonSnapshot}>存为瓷纹</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血宋锦 · 几何暗纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {brocadeBytes > 0 ? `${(brocadeBytes / 1024).toFixed(2)} KB · ${brocadeMs} ms · ${BROCADE_PATTERNS[brocadePattern]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={brocadeCanvas} width="256" height="192" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 宋锦经纬直绘 · 织号 #{brocadeSeed % 10000}</div>
            </div>
            {#if brocadeError}
              <p class="mt-path">织锦引擎提示：{brocadeError}</p>
            {/if}
            <div class="mt-actions">
              {#each BROCADE_PATTERNS as bLabel, bIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={brocadePattern === bIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorBrocade(bIdx, brocadeSeed); }}
                >{bLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorBrocade(brocadePattern, (Date.now() & 0x7fffffff) ^ (brocadeSeed * 29)); }}>换织锦</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveBrocadeSnapshot}>存为织锦</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血漆艺 · 大漆金缮</strong>
              <span class="mt-badge mt-badge-ichor">
                {lacquerBytes > 0 ? `${(lacquerBytes / 1024).toFixed(2)} KB · ${lacquerMs} ms · ${LACQUER_STYLES[lacquerStyle]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={lacquerCanvas} width="256" height="192" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 大漆金缮直绘 · 器号 #{lacquerSeed % 10000}</div>
            </div>
            {#if lacquerError}
              <p class="mt-path">漆艺引擎提示：{lacquerError}</p>
            {/if}
            <div class="mt-actions">
              {#each LACQUER_STYLES as lLabel, lIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={lacquerStyle === lIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorLacquer(lIdx, lacquerSeed); }}
                >{lLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorLacquer(lacquerStyle, (Date.now() & 0x7fffffff) ^ (lacquerSeed * 41)); }}>换金缮</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveLacquerSnapshot}>存为漆器</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血玉雕 · 玉璧云雷</strong>
              <span class="mt-badge mt-badge-ichor">
                {jadeBytes > 0 ? `${(jadeBytes / 1024).toFixed(2)} KB · ${jadeMs} ms · ${JADE_MINERALS[jadeMineral]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={jadeCanvas} width="256" height="192" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">纯 Ichor 玉璧浮雕直绘 · 玉号 #{jadeSeed % 10000}</div>
            </div>
            {#if jadeError}
              <p class="mt-path">玉雕引擎提示：{jadeError}</p>
            {/if}
            <div class="mt-actions">
              {#each JADE_MINERALS as jLabel, jIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={jadeMineral === jIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorJadeBi(jIdx, jadeSeed); }}
                >{jLabel.slice(2, 4)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorJadeBi(jadeMineral, (Date.now() & 0x7fffffff) ^ (jadeSeed * 47)); }}>换玉璧</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveJadeBiSnapshot}>存为玉璧</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 超算 · 青绿分形画境</strong>
              <span class="mt-badge mt-badge-ichor">
                {fractalBytes > 0 ? `${fractalBytes} B Wasm · ${fractalMs} ms · ${GRACE_FRACTAL_PALETTES[fractalPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={fractalCanvas} width="256" height="192" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点分形直绘 · 涡旋 #{(fractalSeed & 3) + 1}</div>
            </div>
            {#if fractalError}
              <p class="mt-path">Grace 分形提示：{fractalError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_FRACTAL_PALETTES as fLabel, fIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={fractalPalette === fIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceFractal(fIdx, fractalSeed); }}
                >{fLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceFractal(fractalPalette, (fractalSeed + 1) & 3); }}>换分形</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveFractalSnapshot}>存为分形</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 太极 · 八卦流韵图腾</strong>
              <span class="mt-badge mt-badge-ichor">
                {taijiBytes > 0 ? `${taijiBytes} B Wasm · ${taijiMs} ms · ${GRACE_TAIJI_STYLES[taijiStyle]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={taijiCanvas} width="220" height="220" class="mt-orbit-canvas" style="width:200px;height:200px;border-radius:50%;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点太极八卦 · 卦象 #{(taijiPhase & 7) + 1}</div>
            </div>
            {#if taijiError}
              <p class="mt-path">Grace 太极提示：{taijiError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_TAIJI_STYLES as tLabel, tIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={taijiStyle === tIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceTaiji(tIdx, taijiPhase); }}
                >{tLabel.slice(2, 4)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceTaiji(taijiStyle, (taijiPhase + 1) & 7); }}>转八卦</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveTaijiSnapshot}>存为图腾</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 沧海 · 海水江崖织纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {waveBytes > 0 ? `${waveBytes} B Wasm · ${waveMs} ms · ${GRACE_WAVE_PALETTES[wavePalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={waveCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点海水江崖纹 · 浪韵 #{(waveRhythm & 3) + 1}</div>
            </div>
            {#if waveError}
              <p class="mt-path">Grace 浪纹提示：{waveError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_WAVE_PALETTES as wLabel, wIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={wavePalette === wIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceWave(wIdx, waveRhythm); }}
                >{wLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceWave(wavePalette, (waveRhythm + 1) & 3); }}>换浪韵</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveWaveSnapshot}>存为浪纹</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 藏书 · WyHash 极速索引</strong>
              <span class="mt-badge mt-badge-ichor">
                {graceIndex ? `${graceIndex.engine} · ${graceIndex.elapsedMs} ms` : "36 KB 原生"}
              </span>
            </div>
            {#if graceIndex}
              <div class="mt-ichor-metrics">
                <div><span>总文件</span><strong>{graceIndex.totalFiles}</strong></div>
                <div><span>文稿/图</span><strong>{graceIndex.docsCount}/{graceIndex.imagesCount}</strong></div>
                <div><span>音/视</span><strong>{graceIndex.audioCount}/{graceIndex.videoCount}</strong></div>
                <div><span>WyHash</span><strong>{graceIndex.wyhashDigest.slice(0, 10)}</strong></div>
              </div>
              {#if graceIndex.matches.length > 0}
                <p class="mt-path">命中 {graceIndex.matchedCount} 条：{graceIndex.matches.slice(0, 3).map((m) => `${m.name} (${m.matchIn})`).join(" · ")}</p>
              {/if}
            {:else}
              <p class="mt-path">Grace 0.3.8 硬件 WyHash (&gt;20 GB/s) + 只读防火墙，毫秒级索引与全文片段检索。</p>
            {/if}
            {#if graceIndexError}
              <p class="mt-path">索引提示：{graceIndexError}</p>
            {/if}
            <div class="mt-actions">
              <input
                type="text"
                class="mt-input"
                placeholder="输入关键词秒搜作品匣…"
                bind:value={graceIndexQuery}
                onkeydown={(e) => { if (e.key === "Enter") void runGraceWorkspaceIndex(); }}
                style="flex:1;min-width:140px;padding:6px 10px;border-radius:8px;border:1px solid rgba(63,102,89,0.28);background:rgba(255,252,244,0.92);color:#1f2b27;"
              />
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || graceIndexBusy} onclick={() => { playHealingSfx("tap"); void runGraceWorkspaceIndex(); }}>
                {graceIndexBusy ? "索引中…" : "极速索引"}
              </button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 窗棂 · 宋代冰裂纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {latticeBytes > 0 ? `${latticeBytes} B Wasm · ${latticeMs} ms · ${GRACE_LATTICE_STYLES[latticeStyle]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={latticeCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点冰裂纹 Voronoi · 纹号 #{(latticeSeed & 7) + 1}</div>
            </div>
            {#if latticeError}
              <p class="mt-path">Grace 窗棂提示：{latticeError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_LATTICE_STYLES as lLabel, lIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={latticeStyle === lIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceLattice(lIdx, latticeSeed); }}
                >{lLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceLattice(latticeStyle, (latticeSeed + 1) & 7); }}>换冰裂</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveLatticeSnapshot}>存为窗棂</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 签章 · 资产证明清单</strong>
              <span class="mt-badge mt-badge-ichor">
                {graceManifest ? `${graceManifest.engine} · ${graceManifest.elapsedMs} ms` : "44 KB 原生"}
              </span>
            </div>
            {#if graceManifest}
              <div class="mt-ichor-metrics">
                <div><span>资产数</span><strong>{graceManifest.fileCount}</strong></div>
                <div><span>根 SHA</span><strong>{graceManifest.rootSha256.slice(0, 10)}</strong></div>
                <div><span>WyHash</span><strong>{graceManifest.wyhashDigest.slice(0, 10)}</strong></div>
                <div><span>证明码</span><strong>{graceManifest.proofB64url.slice(0, 8)}…</strong></div>
              </div>
            {:else}
              <p class="mt-path">Grace 0.3.8 只读防火墙（fs.Read）+ 硬件 SHA-NI / CRC32C / Base64URL 签章。</p>
            {/if}
            {#if graceManifestError}
              <p class="mt-path">签章提示：{graceManifestError}</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || graceManifestBusy} onclick={() => { playHealingSfx("bowl"); void runGraceAssetManifest(); }}>
                {graceManifestBusy ? "签章中…" : "生成签章"}
              </button>
              <button type="button" class="mt-btn" disabled={!graceManifest} onclick={() => { playHealingSfx("tap"); void copyGraceManifestProof(); }}>复制证明</button>
              <button type="button" class="mt-btn mt-btn-ichor" disabled={!graceManifest} onclick={() => { playHealingSfx("jade"); void saveGraceManifestJson(); }}>保存清单</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 瑞霭 · 宋代祥云纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {cloudBytes > 0 ? `${cloudBytes} B Wasm · ${cloudMs} ms · ${GRACE_CLOUD_PALETTES[cloudPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={cloudCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点如意祥云 · 云势 #{(cloudDrift & 3) + 1}</div>
            </div>
            {#if cloudError}
              <p class="mt-path">Grace 祥云提示：{cloudError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_CLOUD_PALETTES as cLabel, cIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={cloudPalette === cIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceCloud(cIdx, cloudDrift); }}
                >{cLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceCloud(cloudPalette, (cloudDrift + 1) & 3); }}>换云势</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveCloudSnapshot}>存为祥云</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 墨竹 · 宋韵清影</strong>
              <span class="mt-badge mt-badge-ichor">
                {bambooBytes > 0 ? `${bambooBytes} B Wasm · ${bambooMs} ms · ${GRACE_BAMBOO_PALETTES[bambooPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={bambooCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点墨竹朱印 · 风度 #{(bambooBreeze & 3) + 1}</div>
            </div>
            {#if bambooError}
              <p class="mt-path">Grace 墨竹提示：{bambooError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_BAMBOO_PALETTES as bLabel, bIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={bambooPalette === bIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceBamboo(bIdx, bambooBreeze); }}
                >{bLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceBamboo(bambooPalette, (bambooBreeze + 1) & 3); }}>唤清风</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveBambooSnapshot}>存为墨竹</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 榜书 · 作品多维排序</strong>
              <span class="mt-badge mt-badge-ichor">
                {graceRank ? `${graceRank.engine} · ${graceRank.elapsedMs} ms` : "28 KB 原生"}
              </span>
            </div>
            {#if graceRank}
              <div class="mt-ichor-metrics">
                <div><span>总件数</span><strong>{graceRank.totalFiles}</strong></div>
                <div><span>总体积</span><strong>{formatBytes(graceRank.totalBytes)}</strong></div>
                <div><span>单件均</span><strong>{formatBytes(graceRank.avgBytes)}</strong></div>
                <div><span>最大件</span><strong>{formatBytes(graceRank.maxBytes)}</strong></div>
              </div>
              {#if graceRank.items.length > 0}
                <p class="mt-path">Top {Math.min(3, graceRank.items.length)}：{graceRank.items.slice(0, 3).map((it) => `${it.name} (${formatBytes(it.sizeBytes)})`).join(" · ")}</p>
              {/if}
            {:else}
              <p class="mt-path">Grace 0.3.8 原生 28 KB 只读排序引擎（size / mtime / name）。</p>
            {/if}
            {#if graceRankError}
              <p class="mt-path">排序提示：{graceRankError}</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn" class:mt-btn-primary={graceRankMode === "size"} disabled={!isDesktopRuntime || graceRankBusy} onclick={() => { playHealingSfx("tap"); void runGraceRankWorks("size"); }}>按体积</button>
              <button type="button" class="mt-btn" class:mt-btn-primary={graceRankMode === "mtime"} disabled={!isDesktopRuntime || graceRankBusy} onclick={() => { playHealingSfx("tap"); void runGraceRankWorks("mtime"); }}>按时间</button>
              <button type="button" class="mt-btn" class:mt-btn-primary={graceRankMode === "name"} disabled={!isDesktopRuntime || graceRankBusy} onclick={() => { playHealingSfx("tap"); void runGraceRankWorks("name"); }}>按名称</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 寒梅 · 暗香疏影</strong>
              <span class="mt-badge mt-badge-ichor">
                {plumBytes > 0 ? `${plumBytes} B Wasm · ${plumMs} ms · ${GRACE_PLUM_PALETTES[plumPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={plumCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点五瓣梅花 · 花讯 #{(plumSeason & 3) + 1}</div>
            </div>
            {#if plumError}
              <p class="mt-path">Grace 梅花提示：{plumError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_PLUM_PALETTES as pLabel, pIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={plumPalette === pIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGracePlum(pIdx, plumSeason); }}
                >{pLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGracePlum(plumPalette, (plumSeason + 1) & 3); }}>换花讯</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={savePlumSnapshot}>存为梅图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 幽兰 · 空谷清芬</strong>
              <span class="mt-badge mt-badge-ichor">
                {orchidBytes > 0 ? `${orchidBytes} B Wasm · ${orchidMs} ms · ${GRACE_ORCHID_PALETTES[orchidPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={orchidCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点幽谷素兰 · 兰韵 #{(orchidBreeze & 3) + 1}</div>
            </div>
            {#if orchidError}
              <p class="mt-path">Grace 兰花提示：{orchidError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_ORCHID_PALETTES as oLabel, oIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={orchidPalette === oIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceOrchid(oIdx, orchidBreeze); }}
                >{oLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceOrchid(orchidPalette, (orchidBreeze + 1) & 3); }}>换兰韵</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveOrchidSnapshot}>存为兰图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 寒菊 · 东篱疏香</strong>
              <span class="mt-badge mt-badge-ichor">
                {chrysanthemumBytes > 0 ? `${chrysanthemumBytes} B Wasm · ${chrysanthemumMs} ms · ${GRACE_CHRYSANTHEMUM_PALETTES[chrysanthemumPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={chrysanthemumCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点东篱寒菊 · 菊姿 #{(chrysanthemumBloom & 3) + 1}</div>
            </div>
            {#if chrysanthemumError}
              <p class="mt-path">Grace 寒菊提示：{chrysanthemumError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_CHRYSANTHEMUM_PALETTES as kLabel, kIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={chrysanthemumPalette === kIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceChrysanthemum(kIdx, chrysanthemumBloom); }}
                >{kLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceChrysanthemum(chrysanthemumPalette, (chrysanthemumBloom + 1) & 3); }}>换菊姿</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveChrysanthemumSnapshot}>存为菊图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 清莲 · 出水含香</strong>
              <span class="mt-badge mt-badge-ichor">
                {lotusBytes > 0 ? `${lotusBytes} B Wasm · ${lotusMs} ms · ${GRACE_LOTUS_PALETTES[lotusPalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={lotusCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点出水清莲 · 莲波 #{(lotusRipple & 3) + 1}</div>
            </div>
            {#if lotusError}
              <p class="mt-path">Grace 清莲提示：{lotusError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_LOTUS_PALETTES as lLabel, lIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={lotusPalette === lIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceLotus(lIdx, lotusRipple); }}
                >{lLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceLotus(lotusPalette, (lotusRipple + 1) & 3); }}>换莲波</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveLotusSnapshot}>存为莲图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 青松 · 苍翠凌霜</strong>
              <span class="mt-badge mt-badge-ichor">
                {pineBytes > 0 ? `${pineBytes} B Wasm · ${pineMs} ms · ${GRACE_PINE_PALETTES[pinePalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={pineCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点岁寒三友·松 · 松风 #{(pineBreeze & 3) + 1}</div>
            </div>
            {#if pineError}
              <p class="mt-path">Grace 青松提示：{pineError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_PINE_PALETTES as sLabel, sIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={pinePalette === sIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGracePine(sIdx, pineBreeze); }}
                >{sLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGracePine(pinePalette, (pineBreeze + 1) & 3); }}>换松风</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={savePineSnapshot}>存为松图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 仙鹤 · 松间鹤影</strong>
              <span class="mt-badge mt-badge-ichor">
                {craneBytes > 0 ? `${craneBytes} B Wasm · ${craneMs} ms · ${GRACE_CRANE_PALETTES[cranePalette]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={craneCanvas} width="256" height="160" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Grace 0.3.8 Wasm32 定点丹顶仙鹤 · 鹤姿 #{(cranePose & 3) + 1}</div>
            </div>
            {#if craneError}
              <p class="mt-path">Grace 仙鹤提示：{craneError}</p>
            {/if}
            <div class="mt-actions">
              {#each GRACE_CRANE_PALETTES as cLabel, cIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={cranePalette === cIdx}
                  onclick={() => { playHealingSfx("tap"); void renderGraceCrane(cIdx, cranePose); }}
                >{cLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderGraceCrane(cranePalette, (cranePose + 1) & 3); }}>换鹤姿</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveCraneSnapshot}>存为鹤图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>神血编钟 · 曾侯乙青铜纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {bellBytes > 0 ? `${bellBytes} B Wasm · ${bellMs} ms · ${ICHOR_BELL_PATINAS[bellPatina]}` : "装载中…"}
              </span>
            </div>
            <div class="mt-orbit-stage" style="display:flex;justify-content:center;padding:8px 0;">
              <canvas bind:this={bellCanvas} width="256" height="192" class="mt-orbit-canvas" style="max-width:320px;border-radius:10px;"></canvas>
              <div class="mt-orbit-hint">Ichor 0.4.0 Wasm32 定向光浮雕甬钟 · 纹样 #{bellSeed}</div>
            </div>
            {#if bellError}
              <p class="mt-path">神血编钟提示：{bellError}</p>
            {/if}
            <div class="mt-actions">
              {#each ICHOR_BELL_PATINAS as bLabel, bIdx}
                <button
                  type="button"
                  class="mt-btn"
                  class:mt-btn-primary={bellPatina === bIdx}
                  onclick={() => { playHealingSfx("tap"); void renderIchorBellChime(bIdx, bellSeed); }}
                >{bLabel.slice(0, 2)}</button>
              {/each}
              <button type="button" class="mt-btn" onclick={() => { playHealingSfx("bowl"); void renderIchorBellChime(bellPatina, (bellSeed % 99) + 1); }}>换钟纹</button>
              <button type="button" class="mt-btn mt-btn-ichor" onclick={saveBellSnapshot}>存为钟图</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 谱录 · 作品匣分类画像</strong>
              <span class="mt-badge mt-badge-ichor">
                {graceSummary ? `${graceSummary.engine} · ${graceSummary.elapsedMs} ms` : "28 KB 原生"}
              </span>
            </div>
            {#if graceSummary}
              <div class="mt-ichor-metrics">
                <div><span>画作</span><strong>{graceSummary.categories.image.count} 件 · {formatBytes(graceSummary.categories.image.bytes)}</strong></div>
                <div><span>古乐音频</span><strong>{graceSummary.categories.audio.count} 件 · {formatBytes(graceSummary.categories.audio.bytes)}</strong></div>
                <div><span>影像视频</span><strong>{graceSummary.categories.video.count} 件 · {formatBytes(graceSummary.categories.video.bytes)}</strong></div>
                <div><span>文稿数据</span><strong>{graceSummary.categories.doc.count} 件 · {formatBytes(graceSummary.categories.doc.bytes)}</strong></div>
              </div>
              <p class="mt-path">共 {graceSummary.totalFiles} 件 · 总体积 {formatBytes(graceSummary.totalBytes)}（其余 {graceSummary.categories.other.count} 件）</p>
            {:else}
              <p class="mt-path">Grace 0.3.8 原生 28 KB 只读分类画像引擎（image / audio / video / doc）。</p>
            {/if}
            {#if graceSummaryError}
              <p class="mt-path">画像提示：{graceSummaryError}</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || graceSummaryBusy} onclick={() => { playHealingSfx("tap"); void runGraceWorkspaceSummary(); }}>刷新画像</button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 脉象 · 零依赖算力心率</strong>
              <span class="mt-badge mt-badge-ichor xj-liquid-pill">
                <span class="xj-agent-dot"></span>
                {sysPulse ? `${sysPulse.engine} · ${sysPulse.elapsedMs} ms` : "原生探测"}
              </span>
            </div>
            {#if sysPulse}
              <div class="mt-ichor-metrics">
                <div><span>内存占用</span><strong class="xj-numflow"><NumberFlow value={sysPulse.ramUsedPct} suffix="%" /></strong></div>
                <div><span>可用内存</span><strong class="xj-numflow"><NumberFlow value={Number((sysPulse.ramAvailMb / 1024).toFixed(1))} format={{ minimumFractionDigits: 1, maximumFractionDigits: 1 }} suffix=" GB" /></strong></div>
                <div><span>系统负载</span><strong>{sysPulse.load1m}</strong></div>
                <div><span>已运行</span><strong>{formatUptime(sysPulse.uptimeSec)}</strong></div>
              </div>
            {:else}
              <p class="mt-path">点击下方按钮调用 Grace 0.3.8 原生 28 KB 二进制探测本机脉象。</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || pulsingSys} onclick={() => { playHealingSfx("tap"); void refreshIchorSysPulse(); }}>
                {pulsingSys ? "探测中…" : "刷新脉象"}
              </button>
            </div>
          </article>

          <article class="mt-card mt-ichor-card">
            <div class="mt-card-head">
              <strong>Grace 金库 · 硬件 SHA-NI 指纹</strong>
              <span class="mt-badge mt-badge-ichor">
                {graceVault ? `36 KB ELF · ${graceVault.elapsedMs} ms · #${graceVault.vaultFingerprint}` : "SHA-256 核验"}
              </span>
            </div>
            {#if graceVault}
              <div class="mt-ichor-metrics">
                <div><span>扫描作品</span><strong class="xj-numflow"><NumberFlow value={graceVault.totalFiles} /></strong></div>
                <div><span>独立指纹</span><strong class="xj-numflow"><NumberFlow value={graceVault.uniqueHashes} /></strong></div>
                <div><span>冗余副本</span><strong class="xj-numflow"><NumberFlow value={graceVault.duplicateFiles} /></strong></div>
                <div><span>可省空间</span><strong>{formatBytes(graceVault.reclaimableBytes)}</strong></div>
              </div>
            {:else if graceVaultError}
              <p class="mt-path">指纹引擎提示：{graceVaultError}</p>
            {:else}
              <p class="mt-path">Grace 0.3.8 显式只读能力防火墙（fs.Read）+ 硬件 SHA-NI 22× 加速。</p>
            {/if}
            <div class="mt-actions">
              <button type="button" class="mt-btn mt-btn-primary" disabled={!isDesktopRuntime || graceVaultBusy} onclick={() => { playHealingSfx("bowl"); void runGraceVaultHash(); }}>
                {graceVaultBusy ? "校验中…" : "指纹核验"}
              </button>
            </div>
          </article>
        {/if}

        {#if statusMsg}
          <div class="mt-status" role="status">{statusMsg}</div>
        {/if}
      </div>
    </section>
  </div>
{/if}

<style>
  .mt-backdrop {
    position: fixed;
    inset: 0;
    z-index: 1200;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
    background: rgba(24, 30, 27, 0.48);
    backdrop-filter: blur(8px);
  }

  .mt-panel {
    width: min(760px, 100%);
    max-height: 90vh;
    overflow: auto;
    border-radius: 20px;
    background: #f6f1e7;
    color: #26312d;
    border: 1px solid rgba(201, 169, 106, 0.46);
    box-shadow: 0 24px 64px rgba(18, 28, 24, 0.28);
  }

  .mt-hero {
    position: relative;
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    padding: 24px 28px;
    min-height: 142px;
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.94) 0%, rgba(246, 241, 231, 0.78) 54%, rgba(246, 241, 231, 0.24) 100%),
      url("/assets/xuanji_maintenance_hero.jpg") center right / cover no-repeat;
    border-bottom: 1px solid rgba(63, 102, 89, 0.14);
  }

  .mt-hero-ai {
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.95) 0%, rgba(246, 241, 231, 0.8) 54%, rgba(246, 241, 231, 0.22) 100%),
      url("/assets/xuanji_ai_bridge_hero.jpg") center right / cover no-repeat;
  }

  .mt-hero-ichor {
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.82) 56%, rgba(246, 241, 231, 0.28) 100%),
      url("/assets/ichor/poster.jpg") center right / cover no-repeat;
  }

  .mt-ichor-mark-inline {
    width: 14px;
    height: 14px;
    vertical-align: -2px;
    margin-right: 4px;
  }

  .mt-ichor-tab-icon {
    width: 14px;
    height: 14px;
    vertical-align: -2px;
    margin-right: 4px;
  }

  .mt-ichor-title {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .mt-ichor-logo {
    height: 16px;
    width: auto;
    opacity: 0.92;
  }

  .mt-badge-ichor {
    background: rgba(182, 66, 52, 0.1);
    color: #8f3025;
  }

  .mt-btn-ichor {
    background: linear-gradient(135deg, rgba(201, 169, 106, 0.22), rgba(182, 66, 52, 0.14));
    border-color: rgba(182, 66, 52, 0.36);
    color: #7c2b21;
  }

  .mt-btn-ichor:hover:not(:disabled) {
    background: linear-gradient(135deg, rgba(201, 169, 106, 0.34), rgba(182, 66, 52, 0.22));
  }

  .mt-orbit-stage {
    position: relative;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background: #f6f1e7;
  }

  .mt-orbit-canvas {
    display: block;
    width: 100%;
    height: 220px;
    cursor: crosshair;
  }

  .mt-orbit-hint {
    position: absolute;
    right: 10px;
    bottom: 8px;
    font-size: 11px;
    color: #3f6659;
    background: rgba(246, 241, 231, 0.86);
    border: 1px solid rgba(63, 102, 89, 0.2);
    border-radius: 999px;
    padding: 2px 9px;
    pointer-events: none;
  }

  .mt-ichor-metrics {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
  }

  .mt-metric {
    background: rgba(246, 241, 231, 0.82);
    border: 1px solid rgba(201, 169, 106, 0.28);
    border-radius: 10px;
    padding: 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .mt-metric span {
    font-size: 11px;
    color: #5b6963;
  }

  .mt-metric strong {
    font-size: 13px;
    color: #1f2b27;
  }

  .mt-kind-dup {
    color: #8f3025;
    background: rgba(182, 66, 52, 0.14);
  }

  .mt-hero-copy {
    max-width: 64%;
  }

  .mt-kicker {
    display: inline-block;
    font-size: 11px;
    letter-spacing: 0.12em;
    color: #3f6659;
    margin-bottom: 6px;
  }

  .mt-hero h3 {
    margin: 0 0 6px;
    font-family: "Noto Serif SC", serif;
    font-size: 22px;
    color: #1f2b27;
  }

  .mt-hero p {
    margin: 0;
    font-size: 13px;
    line-height: 1.55;
    color: #4f5e58;
  }

  .mt-close {
    width: 32px;
    height: 32px;
    border-radius: 999px;
    border: 1px solid rgba(63, 102, 89, 0.24);
    background: rgba(246, 241, 231, 0.86);
    color: #2c3c36;
    cursor: pointer;
    font-size: 14px;
  }

  .mt-tabs {
    display: flex;
    gap: 8px;
    padding: 12px 24px 0;
  }

  .mt-tab {
    border: 1px solid rgba(63, 102, 89, 0.22);
    background: rgba(255, 252, 246, 0.72);
    color: #43544d;
    border-radius: 999px;
    padding: 6px 15px;
    font-size: 12.5px;
    cursor: pointer;
    transition: background 140ms ease, color 140ms ease, border-color 140ms ease;
  }

  .mt-tab.active {
    background: #3f6659;
    border-color: #3f6659;
    color: #f8f4ec;
  }

  .mt-body {
    padding: 16px 24px 24px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .mt-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }

  .mt-card {
    background: rgba(255, 252, 246, 0.86);
    border: 1px solid rgba(63, 102, 89, 0.16);
    border-radius: 14px;
    padding: 15px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .mt-card-wide {
    grid-column: 1 / -1;
  }

  .mt-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .mt-card-head strong {
    font-family: "Noto Serif SC", serif;
    font-size: 15px;
    color: #1f2b27;
  }

  .mt-badge {
    font-size: 12px;
    color: #3f6659;
    background: rgba(63, 102, 89, 0.1);
    padding: 2px 9px;
    border-radius: 999px;
  }

  .mt-path {
    margin: 0;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11.5px;
    color: #5c6863;
    word-break: break-all;
    background: rgba(246, 241, 231, 0.9);
    padding: 6px 9px;
    border-radius: 8px;
    border: 1px solid rgba(201, 169, 106, 0.24);
  }

  .mt-presets {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .mt-preset {
    border: 1px solid rgba(201, 169, 106, 0.44);
    background: #fbf8f2;
    color: #3a4a44;
    border-radius: 999px;
    padding: 5px 13px;
    font-size: 12px;
    cursor: pointer;
    transition: background 140ms ease, border-color 140ms ease, color 140ms ease;
  }

  .mt-preset.active {
    background: rgba(201, 169, 106, 0.22);
    border-color: #9e7a36;
    color: #21302b;
    font-weight: 600;
  }

  .mt-form-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .mt-field {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .mt-field-wide {
    grid-column: 1 / -1;
  }

  .mt-field span {
    font-size: 11.5px;
    color: #4f5e58;
  }

  .mt-field input,
  .mt-textarea {
    width: 100%;
    box-sizing: border-box;
    border: 1px solid rgba(63, 102, 89, 0.24);
    border-radius: 10px;
    background: #fffdf9;
    color: #1f2b27;
    padding: 7px 10px;
    font-size: 12.5px;
    font-family: inherit;
  }

  .mt-textarea {
    resize: vertical;
    line-height: 1.5;
  }

  .mt-reply {
    white-space: pre-wrap;
    font-size: 13.5px;
    line-height: 1.65;
    color: #20302b;
    background: rgba(246, 241, 231, 0.92);
    border: 1px solid rgba(201, 169, 106, 0.36);
    border-radius: 10px;
    padding: 11px 13px;
    font-family: "Noto Serif SC", serif;
  }

  .mt-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .mt-btn {
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: #fbf8f2;
    color: #263832;
    border-radius: 999px;
    padding: 6px 14px;
    font-size: 12.5px;
    cursor: pointer;
    transition: background 140ms ease, border-color 140ms ease;
  }

  .mt-btn:hover:not(:disabled) {
    background: #efe8da;
    border-color: #3f6659;
  }

  .mt-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .mt-btn-primary {
    background: #3f6659;
    border-color: #3f6659;
    color: #f8f4ec;
  }

  .mt-btn-primary:hover:not(:disabled) {
    background: #325448;
  }

  .mt-btn-warm {
    background: rgba(182, 66, 52, 0.1);
    border-color: rgba(182, 66, 52, 0.36);
    color: #8f3025;
  }

  .mt-btn-warm:hover:not(:disabled) {
    background: rgba(182, 66, 52, 0.18);
  }

  .mt-status {
    font-size: 12.5px;
    color: #2f5247;
    background: rgba(63, 102, 89, 0.09);
    border: 1px solid rgba(63, 102, 89, 0.2);
    border-radius: 10px;
    padding: 9px 12px;
  }

  .mt-works {
    background: rgba(255, 252, 246, 0.88);
    border: 1px solid rgba(63, 102, 89, 0.16);
    border-radius: 14px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .mt-works-list {
    display: flex;
    flex-direction: column;
    gap: 7px;
    max-height: 210px;
    overflow: auto;
  }

  .mt-work-row {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 7px 10px;
    border-radius: 10px;
    background: rgba(246, 241, 231, 0.78);
    border: 1px solid rgba(201, 169, 106, 0.22);
  }

  .mt-kind {
    flex: none;
    font-size: 11px;
    color: #3f6659;
    background: rgba(63, 102, 89, 0.12);
    border-radius: 999px;
    padding: 2px 8px;
  }

  .mt-work-meta {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }

  .mt-work-meta strong {
    font-size: 12.5px;
    color: #1f2b27;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .mt-work-meta small {
    font-size: 11px;
    color: #5b6963;
  }

  .mt-work-btns {
    display: flex;
    gap: 6px;
    flex: none;
  }

  .mt-btn-sm {
    padding: 4px 10px;
    font-size: 11.5px;
  }

  @media (max-width: 640px) {
    .mt-grid,
    .mt-form-grid,
    .mt-ichor-metrics {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .mt-grid,
    .mt-form-grid {
      grid-template-columns: 1fr;
    }
    .mt-hero-copy {
      max-width: 100%;
    }
  }
</style>
