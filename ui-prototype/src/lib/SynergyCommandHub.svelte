<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import EightMeridiansDeck from "./EightMeridiansDeck.svelte";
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

  interface ScenarioCard {
    id: ModeChoice;
    stepBadge: string;
    title: string;
    summary: string;
    deliverable: string;
    sampleGoal: string;
    placeholder: string;
  }

  const SCENARIO_CARDS: ScenarioCard[] = [
    {
      id: "full_loop",
      stepBadge: "最受欢迎 · 一键全套",
      title: "打造能赚钱的数字产品包",
      summary: "自动挖掘高付费痛点，一次性生成软件工具、1080p 宣传视频、小红书图卡与售卖网页。",
      deliverable: "产出：网页工具 + 竖屏视频 + 5 张图卡 + 售卖页 + 打包 ZIP",
      sampleGoal: "AI 自媒体矩阵自动化选题与变现工作台",
      placeholder: "输入想做的产品方向（不填也可以！直接点右侧按钮会自动寻找热门赚钱痛点）",
    },
    {
      id: "video_only",
      stepBadge: "短视频创作",
      title: "做一条 1080p 高清爆款视频",
      summary: "输入一句话主题，自动完成黄金 3 秒钩子脚本、配音节奏、双语字幕与竖屏成片合成。",
      deliverable: "产出：1080×1920 竖屏 MP4 + 字幕文件 + 响度质检报告",
      sampleGoal: "普通人用 AI 提升 5 倍工作效率的三个真实方法",
      placeholder: "输入视频主题，例如：新手做副业最容易踩的 3 个坑...",
    },
    {
      id: "research_only",
      stepBadge: "深度思考与报告",
      title: "深度调研并拆解一个问题",
      summary: "从正反多视角交叉推演，帮你理清底层逻辑、可行性与风险，并沉淀进知识星图。",
      deliverable: "产出：结构化深度研究报告 (.md) + 可视化知识星图节点",
      sampleGoal: "2026 年一人公司最值得切入的高复利 AI 细分方向",
      placeholder: "输入你想研究的问题、行业或商业点子...",
    },
  ];

  const QUICK_STARTERS = [
    "AI 自媒体矩阵自动化选题与变现工作台",
    "跨境独立站高转化落地页与客服增效套件",
    "知识博主私域引流诊断仪与短视频脚本包",
  ];

  let goal = "";
  let mode: ModeChoice = "full_loop";
  let renderVideo = true;
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let running = false;
  let activeRunStep = 0;
  let runTimer: ReturnType<typeof setInterval> | null = null;
  let loadingSnapshot = false;
  let errorMsg = "";
  let inputEl: HTMLInputElement | null = null;
  let snapshot: SynergyHubSnapshot | null = null;
  let latestReceipt: SynergyRunReceipt | null = null;

  $: currentScenario =
    SCENARIO_CARDS.find((item) => item.id === mode) ?? SCENARIO_CARDS[0];

  function selectScenario(card: ScenarioCard, fillSample = false): void {
    if (running) return;
    mode = card.id;
    if (card.id === "research_only") {
      renderVideo = false;
    } else if (card.id === "video_only") {
      renderVideo = true;
    }
    if (fillSample) {
      goal = card.sampleGoal;
    }
    inputEl?.focus();
  }

  function handleDeckLaunchGoal(nextGoal: string, nextMode: "full_loop" | "video_only" | "research_only"): void {
    if (running) return;
    goal = nextGoal;
    mode = nextMode;
    renderVideo = nextMode !== "research_only";
    inputEl?.focus();
    inputEl?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  async function loadSnapshot(): Promise<void> {
    if (!connected || !baseUrl) return;
    loadingSnapshot = true;
    try {
      const res = await fetchSynergySnapshot(baseUrl, token);
      snapshot = res.synergy;
      if (!latestReceipt && res.synergy.latest_run) {
        latestReceipt = res.synergy.latest_run;
      }
    } catch {
      // Keep calm initial state while backend warms up
    } finally {
      loadingSnapshot = false;
    }
  }

  async function executeFlow(): Promise<void> {
    if (running || !connected) return;
    running = true;
    activeRunStep = 1;
    errorMsg = "";
    if (runTimer) clearInterval(runTimer);
    runTimer = setInterval(() => {
      if (activeRunStep < 3) activeRunStep += 1;
    }, 3800);

    try {
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: goal.trim(),
        mode,
        language,
        render_video: mode === "research_only" ? false : renderVideo,
      });
      activeRunStep = 3;
      latestReceipt = res.result;
      await loadSnapshot();
      onComplete();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "执行未完成，请检查本地服务连接状态";
    } finally {
      if (runTimer) {
        clearInterval(runTimer);
        runTimer = null;
      }
      running = false;
    }
  }

  function resolveUrl(relOrAbs: string | null | undefined): string {
    if (!relOrAbs) return "#";
    if (relOrAbs.startsWith("http://") || relOrAbs.startsWith("https://")) return relOrAbs;
    return `${baseUrl}${relOrAbs}`;
  }

  $: if (connected && baseUrl && !snapshot && !loadingSnapshot) {
    void loadSnapshot();
  }

  onMount(() => {
    if (connected && baseUrl) {
      void loadSnapshot();
    }
  });

  onDestroy(() => {
    if (runTimer) clearInterval(runTimer);
  });
</script>

<section class="synergy-shell" aria-label="快速开始工作台">
  <div class="synergy-top">
    <div class="synergy-headline">
      <h2>今天想让 Muse 帮你<em>完成什么？</em></h2>
      <p>选一个场景（第 1 步）→ 输入一句话或直接留空（第 2 步）→ 点击右侧金色按钮立即生成成果（第 3 步）。</p>
    </div>
    <div class="synergy-badges">
      {#if snapshot?.native_rust_accelerated}
        <span class="chip is-live">本机高速引擎已就绪</span>
      {/if}
      <span class={`chip ${connected ? "is-live" : "is-stale"}`}>
        <i class="dot" aria-hidden="true"></i>{connected ? "服务已连接" : "正在连接本机核心..."}
      </span>
    </div>
  </div>

  <!-- Step 1: Self-explanatory scenario cards -->
  <div class="scenario-grid" role="radiogroup" aria-label="选择任务类型">
    {#each SCENARIO_CARDS as card (card.id)}
      <div
        class="scenario-card"
        class:is-selected={mode === card.id}
        role="radio"
        tabindex="0"
        aria-checked={mode === card.id}
        onclick={() => selectScenario(card, false)}
        onkeydown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            selectScenario(card, false);
          }
        }}
      >
        <div class="scenario-top">
          <span class="scenario-tag">{card.stepBadge}</span>
          <span class="scenario-check" aria-hidden="true">{mode === card.id ? "✓ 已选" : "点击选择"}</span>
        </div>
        <h3>{card.title}</h3>
        <p class="scenario-desc">{card.summary}</p>
        <div class="scenario-foot">
          <small>{card.deliverable}</small>
          <button
            type="button"
            class="sample-fill-btn"
            disabled={running}
            onclick={(e) => {
              e.stopPropagation();
              selectScenario(card, true);
            }}
          >
            填入示例
          </button>
        </div>
      </div>
    {/each}
  </div>

  <!-- Step 2 & 3: Clear 1-line input + giant primary button -->
  <form
    class="synergy-composer"
    onsubmit={(e) => {
      e.preventDefault();
      void executeFlow();
    }}
  >
    <div class="composer-input-row">
      <input
        bind:this={inputEl}
        class="composer-input"
        type="text"
        bind:value={goal}
        disabled={running}
        placeholder={currentScenario.placeholder}
        aria-label="输入你的想法或课题"
      />
      <button class="composer-cta" type="submit" disabled={running || !connected}>
        {#if running}
          正在生成中，请稍候...
        {:else if !goal.trim() && mode === "full_loop"}
          一键自动寻猎并生成全套
        {:else if mode === "video_only"}
          一键生成 1080p 视频
        {:else if mode === "research_only"}
          开始深度研究
        {:else}
          立即开始生成
        {/if}
      </button>
    </div>

    <div class="composer-controls">
      <div class="starter-row">
        <span class="starter-label">点一下快速试玩：</span>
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

      <div class="composer-opts">
        {#if mode === "full_loop"}
          <label class="opt-toggle">
            <input type="checkbox" bind:checked={renderVideo} disabled={running} />
            <span>同时生成宣传视频</span>
          </label>
        {/if}
        {#if mode !== "research_only"}
          <select class="opt-select" bind:value={language} disabled={running} aria-label="配音语言">
            <option value="zh-CN">普通话配音</option>
            <option value="zh-HK">粤语配音</option>
          </select>
        {/if}
      </div>
    </div>
  </form>

  <!-- Live visual step progress when running -->
  {#if running}
    <div class="run-progress" role="status" aria-live="polite">
      <div class="run-step" class:is-active={activeRunStep >= 1} class:is-done={activeRunStep > 1}>
        <b>1</b>
        <span>分析痛点与撰写高留存脚本</span>
      </div>
      <div class="run-step" class:is-active={activeRunStep >= 2} class:is-done={activeRunStep > 2}>
        <b>2</b>
        <span>{mode === "research_only" ? "交叉验证并绘制知识图谱" : "合成高清画面、字幕与软件工具"}</span>
      </div>
      <div class="run-step" class:is-active={activeRunStep >= 3}>
        <b>3</b>
        <span>自动质检打包并准备下载链接</span>
      </div>
    </div>
  {/if}

  {#if errorMsg}
    <div class="synergy-error" role="alert">{errorMsg}</div>
  {/if}

  <!-- Latest Deliverable Showcase: Clear, clickable action buttons -->
  {#if latestReceipt}
    <div class="receipt-panel">
      <div class="receipt-head">
        <div>
          <h3>已为你生成完毕：{latestReceipt.goal}</h3>
          <p>
            总耗时 {latestReceipt.elapsed_seconds.toFixed(1)} 秒 · 适合人群：{latestReceipt.target_buyer} · 直接点击下方按钮即可查看或下载成果
          </p>
        </div>
        <div class="receipt-badges">
          {#if latestReceipt.stages.cultivation}
            <span class="receipt-xp">
              {#if latestReceipt.stages.cultivation.realm_breakthrough}
                破境晋升：{latestReceipt.stages.cultivation.realm_after} (+{latestReceipt.stages.cultivation.score_gained} 修为)
              {:else}
                修为 +{latestReceipt.stages.cultivation.score_gained} · {latestReceipt.stages.cultivation.realm_after}
              {/if}
            </span>
          {/if}
          <span class="receipt-hash">已完成质检</span>
        </div>
      </div>

      <p class="receipt-thesis">{latestReceipt.stages.cognition.falsifiable_thesis}</p>

      <div class="receipt-actions">
        {#if latestReceipt.stages.studio.produced && latestReceipt.stages.studio.asset_url}
          <a
            class="btn is-sm is-gold-solid"
            href={resolveUrl(latestReceipt.stages.studio.asset_url)}
            target="_blank"
            rel="noopener noreferrer"
          >
            播放 1080p 成片视频
          </a>
        {/if}

        {#if latestReceipt.stages.wealth.executed}
          {#if latestReceipt.stages.wealth.workbench_url}
            <a
              class="btn is-sm is-gold-outline"
              href={resolveUrl(latestReceipt.stages.wealth.workbench_url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              打开生成的软件工具网页
            </a>
          {/if}
          {#if latestReceipt.stages.wealth.storefront_url}
            <a
              class="btn is-sm"
              href={resolveUrl(latestReceipt.stages.wealth.storefront_url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              预览产品售卖落地页
            </a>
          {/if}
          {#if latestReceipt.stages.wealth.release_zip_url}
            <a
              class="btn is-sm is-gold-outline"
              href={resolveUrl(latestReceipt.stages.wealth.release_zip_url)}
              download
            >
              下载全套成果压缩包 (.zip)
            </a>
          {/if}
        {/if}

        <a
          class="btn is-sm"
          href={resolveUrl(latestReceipt.stages.cognition.artifact_download_path)}
          target="_blank"
          rel="noopener noreferrer"
        >
          查看深度研究报告
        </a>
        <button type="button" class="btn is-sm" onclick={() => onNavigate("knowledge")}>
          打开知识星图
        </button>
        {#if latestReceipt.stages.studio.produced}
          <button type="button" class="btn is-sm" onclick={() => onNavigate("studio")}>
            去视频工作台精修
          </button>
        {/if}
        {#if latestReceipt.stages.wealth.executed}
          <button type="button" class="btn is-sm" onclick={() => onNavigate("money")}>
            去创富中心管理商品
          </button>
        {/if}
      </div>
    </div>
  {/if}

  {#if snapshot?.eight_meridians_hub}
    <EightMeridiansDeck
      {baseUrl}
      {token}
      {connected}
      runningSynergy={running}
      hub={snapshot.eight_meridians_hub}
      onLaunchGoal={handleDeckLaunchGoal}
      {onNavigate}
      onRefresh={() => {
        void loadSnapshot();
      }}
    />
  {/if}

  <!-- Five-pillar live asset overview cards -->
  {#if snapshot}
    <div class="pillar-strip" aria-label="五大工作区成果总览">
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
</section>

<style>
  .synergy-shell {
    padding: clamp(16px, 2.2vw, 24px);
    border: 1px solid rgba(200, 162, 74, 0.3);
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
    font-size: clamp(18px, 2vw, 22px);
    font-weight: 600;
    color: var(--ivory, #f3efe6);
    letter-spacing: 0.01em;
  }

  .synergy-headline h2 em {
    font-style: normal;
    color: var(--gold, #c8a24a);
  }

  .synergy-headline p {
    margin: 6px 0 0;
    font-size: 13.5px;
    line-height: 1.55;
    color: var(--ivory-dim, #b4bac6);
    max-width: 72ch;
  }

  .synergy-badges {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .scenario-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .scenario-card {
    padding: 15px 16px;
    border: 1px solid #232a3a;
    border-radius: var(--r-md, 10px);
    background: rgba(12, 16, 25, 0.86);
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 8px;
    transition: border-color 0.16s ease, background-color 0.16s ease, box-shadow 0.16s ease;
  }

  .scenario-card:hover {
    border-color: rgba(200, 162, 74, 0.5);
    background: rgba(17, 22, 34, 0.95);
  }

  .scenario-card.is-selected {
    border-color: rgba(214, 174, 82, 0.85);
    background: linear-gradient(180deg, rgba(200, 162, 74, 0.13), rgba(14, 18, 28, 0.96));
    box-shadow: 0 0 0 1px rgba(200, 162, 74, 0.28);
  }

  .scenario-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
  }

  .scenario-tag {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(200, 162, 74, 0.14);
    color: #efd79f;
  }

  .scenario-check {
    font-size: 11.5px;
    color: #8f98a8;
  }

  .scenario-card.is-selected .scenario-check {
    color: #f3d58d;
    font-weight: 600;
  }

  .scenario-card h3 {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
    color: var(--ivory, #f3efe6);
  }

  .scenario-desc {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.55;
    color: #a9b0be;
    flex: 1;
  }

  .scenario-foot {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid rgba(38, 46, 64, 0.7);
  }

  .scenario-foot small {
    font-size: 11px;
    color: #8790a0;
    line-height: 1.35;
  }

  .sample-fill-btn {
    flex: none;
    padding: 4px 9px;
    border: 1px solid #2b3448;
    border-radius: 6px;
    background: #121724;
    color: #d6deec;
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease;
  }

  .sample-fill-btn:hover:not(:disabled) {
    border-color: rgba(200, 162, 74, 0.65);
    color: #f6e3b4;
  }

  .synergy-composer {
    display: grid;
    gap: 11px;
    padding: 14px;
    border: 1px solid var(--hair, #202634);
    border-radius: var(--r-md, 10px);
    background: rgba(7, 9, 14, 0.82);
  }

  .composer-input-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
  }

  .composer-input {
    width: 100%;
    min-height: 46px;
    padding: 11px 14px;
    border: 1px solid #2b3447;
    border-radius: var(--r-sm, 8px);
    background: #0b0f18;
    color: var(--ivory, #f3efe6);
    font-size: 14px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease;
  }

  .composer-input:focus {
    outline: none;
    border-color: var(--gold, #c8a24a);
    box-shadow: 0 0 0 2px rgba(200, 162, 74, 0.18);
  }

  .composer-cta {
    padding: 0 22px;
    min-height: 46px;
    border: 1px solid rgba(218, 179, 88, 0.72);
    border-radius: var(--r-sm, 8px);
    background: linear-gradient(180deg, #deb95f, #b88e34);
    color: #090b10;
    font-weight: 700;
    font-size: 13.5px;
    letter-spacing: 0.02em;
    cursor: pointer;
    white-space: nowrap;
    transition: opacity 0.16s ease;
  }

  .composer-cta:hover:not(:disabled) {
    opacity: 0.93;
  }

  .composer-cta:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }

  .composer-controls {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }

  .composer-opts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    font-size: 12.5px;
    color: var(--ivory-dim, #b4bac6);
  }

  .opt-toggle {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 32px;
    cursor: pointer;
  }

  .opt-select {
    min-height: 34px;
    padding: 5px 10px;
    border: 1px solid #283144;
    border-radius: var(--r-sm, 6px);
    background: #0d111a;
    color: var(--ivory, #f3efe6);
    font-size: 12.5px;
  }

  .starter-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    font-size: 12px;
  }

  .starter-label {
    color: #8b93a4;
  }

  .starter-chip {
    min-height: 30px;
    padding: 4px 10px;
    border: 1px solid #212838;
    border-radius: 999px;
    background: rgba(18, 23, 34, 0.78);
    color: #aeb6c5;
    font-size: 12px;
    cursor: pointer;
    transition: color 0.16s ease, border-color 0.16s ease;
  }

  .starter-chip:hover:not(:disabled) {
    color: var(--ivory, #f3efe6);
    border-color: rgba(200, 162, 74, 0.5);
  }

  .run-progress {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    padding: 12px 14px;
    border: 1px solid rgba(200, 162, 74, 0.38);
    border-radius: var(--r-md, 8px);
    background: rgba(22, 20, 12, 0.45);
  }

  .run-step {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 12.5px;
    color: #7d8594;
  }

  .run-step b {
    width: 22px;
    height: 22px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    font: 600 11.5px var(--font-data, monospace);
    border: 1px solid #30384a;
    background: #10141f;
    flex: none;
  }

  .run-step.is-active {
    color: #f4e3ba;
  }

  .run-step.is-active b {
    border-color: var(--gold, #c8a24a);
    background: rgba(200, 162, 74, 0.24);
    color: #ffeaaf;
  }

  .run-step.is-done b {
    border-color: rgba(79, 183, 154, 0.7);
    background: rgba(79, 183, 154, 0.2);
    color: #a9f0d8;
  }

  .synergy-error {
    padding: 10px 13px;
    border: 1px solid rgba(214, 92, 82, 0.5);
    border-radius: var(--r-sm, 6px);
    background: rgba(96, 28, 24, 0.35);
    color: #ffcfca;
    font-size: 13px;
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
    color: #8790a0;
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
    color: #959eae;
  }

  .pillar-detail {
    margin: 0;
    font-size: 11px;
    color: #949dad;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .receipt-panel {
    padding: 16px 18px;
    border: 1px solid rgba(74, 178, 138, 0.44);
    border-radius: var(--r-md, 10px);
    background: rgba(11, 26, 23, 0.48);
    display: grid;
    gap: 11px;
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
    font-size: 15px;
    font-weight: 600;
    color: #eefaf4;
  }

  .receipt-head p {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: #b4d0c5;
    font-variant-numeric: tabular-nums;
  }

  .receipt-badges {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .receipt-xp {
    font: 600 11.5px var(--font-ui, sans-serif);
    color: #fff2c6;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid rgba(218, 179, 88, 0.65);
    background: rgba(200, 162, 74, 0.22);
  }

  .receipt-hash {
    font: 600 11.5px var(--font-ui, sans-serif);
    color: #9ce2c6;
    padding: 4px 10px;
    border-radius: 999px;
    background: rgba(18, 48, 40, 0.8);
  }

  .receipt-thesis {
    margin: 0;
    font-size: 13px;
    line-height: 1.55;
    color: #dcebe5;
  }

  .receipt-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .is-gold-solid {
    background: linear-gradient(180deg, #deb95f, #b88e34);
    border-color: rgba(218, 179, 88, 0.8);
    color: #090b10;
    font-weight: 600;
  }

  .is-gold-outline {
    border-color: rgba(200, 162, 74, 0.68);
    color: #f5dfab;
  }

  @media (max-width: 1160px) {
    .scenario-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .pillar-strip {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }

  @media (max-width: 820px) {
    .scenario-grid {
      grid-template-columns: minmax(0, 1fr);
    }
    .composer-input-row {
      grid-template-columns: minmax(0, 1fr);
    }
    .composer-cta {
      width: 100%;
    }
    .run-progress {
      grid-template-columns: minmax(0, 1fr);
    }
    .pillar-strip {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 520px) {
    .pillar-strip {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (pointer: coarse) {
    .sample-fill-btn,
    .starter-chip,
    .opt-select {
      min-height: 40px;
      padding: 8px 12px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .scenario-card,
    .composer-input,
    .composer-cta,
    .sample-fill-btn,
    .starter-chip,
    .pillar-node {
      transition: none;
    }
  }
</style>
