<script lang="ts">
  import { invoke } from "@tauri-apps/api/core";
  import { playHealingSfx } from "./ancientHealingAudio";
  import { saveBlobToAtelier } from "./atelierSave";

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

  let activeTab: "atelier" | "model" = "atelier";
  let works: LocalWorkItem[] = [];
  let summary: LocalStorageSummary | null = null;
  let loading = false;
  let clearing = false;
  let statusMsg = "";
  let isDesktopRuntime = true;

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

  $: if (open) {
    void refreshSummary();
  }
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
    <section class="mt-panel">
      <header class="mt-hero" class:mt-hero-ai={activeTab === "model"}>
        <div class="mt-hero-copy">
          <span class="mt-kicker">{activeTab === "model" ? "模型智脑 · 本地与在线" : "器物养护 · 本机直达"}</span>
          <h3>{activeTab === "model" ? "模型与智脑接入" : "作品匣与缓存清扫"}</h3>
          <p>
            {activeTab === "model"
              ? "原生直连本地 llama.cpp / Ollama 或在线 OpenAI 兼容接口，免跨域、密钥仅存本机。"
              : "直开本机作品文件夹、安全清扫临时缓存，绝不误删正式成品。"}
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
        {:else}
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
    .mt-form-grid {
      grid-template-columns: 1fr;
    }
    .mt-hero-copy {
      max-width: 100%;
    }
  }
</style>
