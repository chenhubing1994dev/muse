<script lang="ts">
  import { onMount } from "svelte";
  import {
    fetchSynergySnapshot,
    runSynergyOmniflow,
    type SynergyHubSnapshot,
    type SynergyRunReceipt,
  } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let onNavigate: (view: any) => void = () => {};
  export let onComplete: () => void = () => {};

  type ModeChoice = "smart_auto" | "full_loop" | "video_only" | "research_only";

  const MODES: Array<{ id: ModeChoice; label: string; desc: string }> = [
    { id: "smart_auto", label: "智能判断", desc: "按目标自动匹配最佳链路，留空则自主发掘高价值商机" },
    { id: "full_loop", label: "全链路创富", desc: "深研辩证 + 1080p 成片 + 可售卖软件与落地页 + 账本入库" },
    { id: "video_only", label: "精品成片", desc: "聚焦高留存脚本分镜、字幕合成与 EBU R128 响度质检" },
    { id: "research_only", label: "第一性深研", desc: "红蓝四席贝叶斯推演、知识星图沉淀与研究报告" },
  ];

  const QUICK_STARTERS = [
    "AI 自媒体矩阵自动化选题与变现工作台",
    "跨境独立站高转化落地页与客服增效套件",
    "知识博主私域引流诊断仪与短视频脚本包",
  ];

  let goal = "";
  let mode: ModeChoice = "smart_auto";
  let renderVideo = true;
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let running = false;
  let loadingSnapshot = false;
  let errorMsg = "";
  let snapshot: SynergyHubSnapshot | null = null;
  let latestReceipt: SynergyRunReceipt | null = null;

  async function loadSnapshot(): Promise<void> {
    if (!connected) return;
    loadingSnapshot = true;
    try {
      const res = await fetchSynergySnapshot(baseUrl, token);
      snapshot = res.synergy;
      if (!latestReceipt && res.synergy.latest_run) {
        latestReceipt = res.synergy.latest_run;
      }
    } catch {
      // Keep calm fallback state when server is starting up
    } finally {
      loadingSnapshot = false;
    }
  }

  async function executeFlow(): Promise<void> {
    if (running || !connected) return;
    running = true;
    errorMsg = "";
    try {
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: goal.trim(),
        mode,
        language,
        render_video: mode === "research_only" ? false : renderVideo,
      });
      latestReceipt = res.result;
      await loadSnapshot();
      onComplete();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "执行未完成，请检查本地核心连接状态";
    } finally {
      running = false;
    }
  }

  function resolveUrl(relOrAbs: string | null | undefined): string {
    if (!relOrAbs) return "#";
    if (relOrAbs.startsWith("http://") || relOrAbs.startsWith("https://")) return relOrAbs;
    return `${baseUrl}${relOrAbs}`;
  }

  $: if (connected && !snapshot && !loadingSnapshot) {
    void loadSnapshot();
  }

  onMount(() => {
    if (connected) {
      void loadSnapshot();
    }
  });
</script>

<section class="synergy-shell" aria-label="全链路融汇中枢">
  <div class="synergy-top">
    <div class="synergy-headline">
      <h2>全能力融汇 · <em>一键贯通</em></h2>
      <p>输入一个课题或留空自主寻猎，由唯一 Commander 串联记忆启发、辩证深研、1080p 短视频、可售卖软件套件与经验复利。</p>
    </div>
    <div class="synergy-badges">
      {#if snapshot?.native_rust_accelerated}
        <span class="chip is-live">Rust 原生加速已启用</span>
      {/if}
      <span class="chip is-quiet">唯一 Commander 门禁</span>
    </div>
  </div>

  <form
    class="synergy-composer"
    onsubmit={(e) => {
      e.preventDefault();
      void executeFlow();
    }}
  >
    <div class="composer-input-row">
      <input
        class="composer-input"
        type="text"
        bind:value={goal}
        disabled={running}
        placeholder="输入你想研究、出片或变现的方向（留空则自动探测高付费意愿痛点并全套生成）"
        aria-label="全链路目标输入"
      />
      <button class="composer-cta" type="submit" disabled={running || !connected}>
        {#if running}
          正在贯通五阶能力...
        {:else if !goal.trim()}
          自主寻猎并一键生成
        {:else}
          立即贯通执行
        {/if}
      </button>
    </div>

    <div class="composer-controls">
      <div class="mode-pills" role="radiogroup" aria-label="执行模式">
        {#each MODES as item (item.id)}
          <button
            type="button"
            role="radio"
            aria-checked={mode === item.id}
            class="mode-pill"
            class:is-active={mode === item.id}
            title={item.desc}
            disabled={running}
            onclick={() => (mode = item.id)}
          >
            {item.label}
          </button>
        {/each}
      </div>

      <div class="composer-opts">
        {#if mode !== "research_only"}
          <label class="opt-toggle">
            <input type="checkbox" bind:checked={renderVideo} disabled={running} />
            <span>合成 1080p 成片</span>
          </label>
        {/if}
        <select class="opt-select" bind:value={language} disabled={running} aria-label="语音语种">
          <option value="zh-CN">普通话</option>
          <option value="zh-HK">粤语</option>
        </select>
      </div>
    </div>

    <div class="starter-row">
      <span class="starter-label">灵感速填：</span>
      {#each QUICK_STARTERS as sample (sample)}
        <button
          type="button"
          class="starter-chip"
          disabled={running}
          onclick={() => (goal = sample)}
        >
          {sample}
        </button>
      {/each}
    </div>
  </form>

  {#if errorMsg}
    <div class="synergy-error" role="alert">{errorMsg}</div>
  {/if}

  {#if snapshot}
    <div class="pillar-strip" aria-label="五阶能力脉络">
      {#each snapshot.pillars as pillar (pillar.id)}
        <button
          type="button"
          class="pillar-node"
          onclick={() => onNavigate(pillar.target_view)}
          title={`点击进入${pillar.title}`}
        >
          <div class="pillar-head">
            <span class="pillar-step">0{pillar.step}</span>
            <span class="pillar-sub">{pillar.subtitle}</span>
          </div>
          <div class="pillar-main">
            <b class="pillar-title">{pillar.title}</b>
            <span class="pillar-metric">
              <strong>{pillar.primary_count}</strong>
              <small>{pillar.primary_unit}</small>
            </span>
          </div>
          <p class="pillar-detail">{pillar.detail}</p>
        </button>
      {/each}
    </div>
  {/if}

  {#if latestReceipt}
    <div class="receipt-panel">
      <div class="receipt-head">
        <div>
          <h3>最近贯通成果：{latestReceipt.goal}</h3>
          <p>
            模式：{latestReceipt.intent.resolved_mode} · 耗时 {latestReceipt.elapsed_seconds.toFixed(1)}s ·
            辩证后验置信度 {(latestReceipt.stages.cognition.posterior_probability * 100).toFixed(1)}% ·
            面向受众：{latestReceipt.target_buyer}
          </p>
        </div>
        <span class="receipt-hash" title={latestReceipt.receipt_sha256}>
          回执 {latestReceipt.receipt_sha256.slice(0, 10)}
        </span>
      </div>

      <p class="receipt-thesis">{latestReceipt.stages.cognition.falsifiable_thesis}</p>

      <div class="receipt-actions">
        <button type="button" class="btn is-sm" onclick={() => onNavigate("knowledge")}>
          在知识星图查看命题
        </button>
        <a
          class="btn is-sm"
          href={resolveUrl(latestReceipt.stages.cognition.artifact_download_path)}
          target="_blank"
          rel="noopener noreferrer"
        >
          阅读深研报告 (.md)
        </a>

        {#if latestReceipt.stages.studio.produced}
          <button type="button" class="btn is-sm" onclick={() => onNavigate("studio")}>
            前往创作台审片
          </button>
          {#if latestReceipt.stages.studio.asset_url}
            <a
              class="btn is-sm"
              href={resolveUrl(latestReceipt.stages.studio.asset_url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              播放 1080p 宣发视频
            </a>
          {/if}
        {/if}

        {#if latestReceipt.stages.wealth.executed}
          {#if latestReceipt.stages.wealth.workbench_url}
            <a
              class="btn is-sm"
              href={resolveUrl(latestReceipt.stages.wealth.workbench_url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              打开生产力 Web 工具
            </a>
          {/if}
          {#if latestReceipt.stages.wealth.storefront_url}
            <a
              class="btn is-sm"
              href={resolveUrl(latestReceipt.stages.wealth.storefront_url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              预览成交独立站
            </a>
          {/if}
          {#if latestReceipt.stages.wealth.release_zip_url}
            <a
              class="btn is-sm is-gold-outline"
              href={resolveUrl(latestReceipt.stages.wealth.release_zip_url)}
              download
            >
              下载全套交付包 (.zip)
            </a>
          {/if}
          <button type="button" class="btn is-sm" onclick={() => onNavigate("money")}>
            进入创富与账本中心
          </button>
        {/if}
      </div>
    </div>
  {/if}
</section>

<style>
  .synergy-shell {
    padding: 20px 22px;
    border: 1px solid rgba(200, 162, 74, 0.28);
    border-radius: var(--r-lg, 12px);
    background: linear-gradient(165deg, rgba(16, 20, 30, 0.96), rgba(9, 12, 18, 0.98));
    display: grid;
    gap: 16px;
  }

  .synergy-top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
  }

  .synergy-headline h2 {
    margin: 0;
    font-size: 20px;
    font-weight: 600;
    color: var(--ivory, #f3efe6);
    letter-spacing: 0.02em;
  }

  .synergy-headline h2 em {
    font-style: normal;
    color: var(--gold, #c8a24a);
  }

  .synergy-headline p {
    margin: 6px 0 0;
    font-size: 13px;
    line-height: 1.55;
    color: var(--ivory-dim, #a7adb8);
    max-width: 74ch;
  }

  .synergy-badges {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .synergy-composer {
    display: grid;
    gap: 11px;
    padding: 14px;
    border: 1px solid var(--hair, #202634);
    border-radius: var(--r-md, 8px);
    background: rgba(7, 9, 14, 0.78);
  }

  .composer-input-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
  }

  .composer-input {
    width: 100%;
    padding: 11px 14px;
    border: 1px solid #283041;
    border-radius: var(--r-sm, 6px);
    background: #0b0e16;
    color: var(--ivory, #f3efe6);
    font-size: 13.5px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease;
  }

  .composer-input:focus {
    outline: none;
    border-color: var(--gold, #c8a24a);
    box-shadow: 0 0 0 2px rgba(200, 162, 74, 0.16);
  }

  .composer-cta {
    padding: 0 20px;
    height: 42px;
    border: 1px solid rgba(218, 179, 88, 0.65);
    border-radius: var(--r-sm, 6px);
    background: linear-gradient(180deg, #d4af57, #b58d35);
    color: #090b10;
    font-weight: 600;
    font-size: 13px;
    letter-spacing: 0.02em;
    cursor: pointer;
    white-space: nowrap;
    transition: opacity 0.16s ease, transform 0.12s ease;
  }

  .composer-cta:hover:not(:disabled) {
    opacity: 0.93;
  }

  .composer-cta:disabled {
    opacity: 0.52;
    cursor: not-allowed;
  }

  .composer-controls {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }

  .mode-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .mode-pill {
    padding: 5px 11px;
    border: 1px solid #232a3a;
    border-radius: 999px;
    background: #0e121c;
    color: var(--ivory-dim, #a7adb8);
    font-size: 12px;
    cursor: pointer;
    transition: border-color 0.16s ease, background-color 0.16s ease, color 0.16s ease;
  }

  .mode-pill.is-active {
    border-color: rgba(200, 162, 74, 0.65);
    background: rgba(200, 162, 74, 0.14);
    color: #f6e7c1;
  }

  .composer-opts {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 12px;
    color: var(--ivory-dim, #a7adb8);
  }

  .opt-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
  }

  .opt-select {
    padding: 4px 8px;
    border: 1px solid #252d3e;
    border-radius: var(--r-sm, 6px);
    background: #0d111a;
    color: var(--ivory, #f3efe6);
    font-size: 12px;
  }

  .starter-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    font-size: 11.5px;
  }

  .starter-label {
    color: #7c8494;
  }

  .starter-chip {
    padding: 3px 9px;
    border: 1px solid #1e2433;
    border-radius: 999px;
    background: rgba(18, 23, 34, 0.7);
    color: #9ea6b5;
    font-size: 11.5px;
    cursor: pointer;
    transition: color 0.16s ease, border-color 0.16s ease;
  }

  .starter-chip:hover:not(:disabled) {
    color: var(--ivory, #f3efe6);
    border-color: rgba(200, 162, 74, 0.45);
  }

  .synergy-error {
    padding: 10px 13px;
    border: 1px solid rgba(214, 92, 82, 0.5);
    border-radius: var(--r-sm, 6px);
    background: rgba(96, 28, 24, 0.35);
    color: #ffcfca;
    font-size: 12.5px;
  }

  .pillar-strip {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
  }

  .pillar-node {
    text-align: left;
    padding: 12px 13px;
    border: 1px solid var(--hair, #202634);
    border-radius: var(--r-md, 8px);
    background: rgba(12, 16, 24, 0.85);
    color: inherit;
    cursor: pointer;
    display: grid;
    gap: 6px;
    transition: border-color 0.16s ease, background-color 0.16s ease;
  }

  .pillar-node:hover {
    border-color: rgba(200, 162, 74, 0.5);
    background: rgba(18, 23, 35, 0.95);
  }

  .pillar-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
  }

  .pillar-step {
    font: 600 11px var(--font-data, monospace);
    color: var(--gold, #c8a24a);
    font-variant-numeric: tabular-nums;
  }

  .pillar-sub {
    font-size: 10.5px;
    color: #7c8494;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .pillar-main {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }

  .pillar-title {
    font-size: 13px;
    font-weight: 600;
    color: var(--ivory, #f3efe6);
  }

  .pillar-metric {
    display: inline-flex;
    align-items: baseline;
    gap: 3px;
    font-variant-numeric: tabular-nums;
  }

  .pillar-metric strong {
    font: 600 15px var(--font-data, monospace);
    color: #f3e4bc;
  }

  .pillar-metric small {
    font-size: 10.5px;
    color: #8a92a1;
  }

  .pillar-detail {
    margin: 0;
    font-size: 11px;
    color: #8e96a5;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .receipt-panel {
    padding: 14px 16px;
    border: 1px solid rgba(74, 178, 138, 0.36);
    border-radius: var(--r-md, 8px);
    background: rgba(11, 24, 22, 0.42);
    display: grid;
    gap: 10px;
  }

  .receipt-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
  }

  .receipt-head h3 {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
    color: #e9f6f0;
  }

  .receipt-head p {
    margin: 4px 0 0;
    font-size: 12px;
    color: #a9c4b9;
    font-variant-numeric: tabular-nums;
  }

  .receipt-hash {
    font: 500 11px var(--font-data, monospace);
    color: #88b5a3;
    padding: 3px 8px;
    border-radius: 4px;
    background: rgba(15, 36, 31, 0.7);
  }

  .receipt-thesis {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.55;
    color: #d5e5de;
  }

  .receipt-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .is-gold-outline {
    border-color: rgba(200, 162, 74, 0.65);
    color: #f5dfab;
  }

  @media (max-width: 1160px) {
    .pillar-strip {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 720px) {
    .composer-input-row {
      grid-template-columns: minmax(0, 1fr);
    }
    .pillar-strip {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .composer-input,
    .composer-cta,
    .mode-pill,
    .starter-chip,
    .pillar-node {
      transition: none;
    }
  }
</style>
