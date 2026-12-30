<script lang="ts">
  import CommandOrbit from "./CommandOrbit.svelte";
  import NumberFlow from "@number-flow/svelte";
  import { xuanjiStaggerChildren, xuanjiSortable } from "./xuanjiMotion";
  import CommanderPanel from "./CommanderPanel.svelte";
  import Icon from "./Icon.svelte";
  import MemPalacePanel from "./MemPalacePanel.svelte";
  import PrometheusCorePanel from "./PrometheusCorePanel.svelte";
  import SynergyCommandHub from "./SynergyCommandHub.svelte";
  import LifeActionWorkbench from "./LifeActionWorkbench.svelte";
  import {
    aggregateRate,
    eventSource,
    eventTime,
    eventTitle,
    percent,
  } from "./appFormatters";
  import type {
    AgentRecord,
    ApiClient,
    GalaxyResponse,
    GpuResourceStatus,
    MemPalaceStatusResponse,
    MuseEvent,
    ProductRecord,
    PrometheusCoreResponse,
    QueueSnapshot,
    SelfImprovementStatus,
  } from "./api";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let stale = false;
  export let agents: AgentRecord[] = [];
  export let galaxySnapshot: GalaxyResponse | null = null;
  export let queueSnapshot: QueueSnapshot | null = null;
  export let prometheusCore: PrometheusCoreResponse | null = null;
  export let gpuResourceStatus: GpuResourceStatus | null = null;
  export let selfImprovementStatus: SelfImprovementStatus | null = null;
  export let products: ProductRecord[] = [];
  export let mempalaceStatus: MemPalaceStatusResponse | null = null;
  export let events: MuseEvent[] = [];
  export let pairingCode = "";
  export let lanUrls: string[] = [];
  export let quickLaunchRequest: { id: number; goal: string; mode: "full_loop" | "video_only" | "research_only" } | null = null;
  export let lifeMode = false;
  export let onNavigate: (next: any) => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  let selectedRole = "";
  let proCockpit = false;
  let suiteLaunchRequest: { id: number } | null = null;
  let suiteDetails: HTMLDetailsElement | null = null;

  function openFullLifeSuite(): void {
    suiteLaunchRequest = { id: Date.now() };
    if (suiteDetails) suiteDetails.open = true;
  }

  if (typeof window !== "undefined") {
    try {
      proCockpit = window.localStorage.getItem("muse.proCockpit") === "1";
    } catch {
      proCockpit = false;
    }
  }

  function toggleProCockpit(): void {
    proCockpit = !proCockpit;
    try {
      window.localStorage.setItem("muse.proCockpit", proCockpit ? "1" : "0");
    } catch {
      // ignore storage restriction
    }
  }

  function handleRoleSelect(id: string): void {
    selectedRole = selectedRole === id ? "" : id;
  }

  $: activeCount = agents.filter((agent) =>
    agent.status === "online" || agent.status === "busy",
  ).length;

  $: selectedRoleDetail = (galaxySnapshot?.specialist_profiles ?? []).find(
    (item) => item.specialist_id === selectedRole,
  ) ?? null;

  $: stageMaxima = prometheusCore
    ? {
        ignition: Math.max(1, prometheusCore.stages.ignition.inspirations_count + prometheusCore.stages.ignition.initiatives_count),
        discovery: Math.max(1, prometheusCore.stages.discovery.knowledge_nodes_total),
        synthesis: Math.max(1, prometheusCore.stages.synthesis.knowledge_edges_total),
        creation: Math.max(1, prometheusCore.stages.creation.products_count),
        transmission: Math.max(1, prometheusCore.stages.transmission.progress_events_count),
      }
    : { ignition: 1, discovery: 1, synthesis: 1, creation: 1, transmission: 1 };

  $: stageLadder = prometheusCore
    ? [
        { key: "ignition", label: "点火", value: prometheusCore.stages.ignition.inspirations_count, tone: "is-jade" },
        { key: "discovery", label: "求知", value: prometheusCore.stages.discovery.knowledge_nodes_total, tone: "is-jade" },
        { key: "synthesis", label: "融合", value: prometheusCore.stages.synthesis.knowledge_edges_total, tone: "is-cyan" },
        { key: "creation", label: "创造", value: prometheusCore.stages.creation.products_count, tone: "" },
        { key: "transmission", label: "传承", value: prometheusCore.stages.transmission.progress_events_count, tone: "" },
      ].map((row) => ({
        ...row,
        pct: Math.min(100, Math.round((row.value / (stageMaxima as Record<string, number>)[row.key]) * 100)),
      }))
    : [];

  $: successRate = aggregateRate(agents, "succeeded", "completed");
  $: reviewRate = aggregateRate(agents, "review_approved", "reviewed");
</script>

<header class="view-head">
  <div>
    {#if lifeMode}
      <h1 class="xj-blur-reveal">今天有什么事，我帮你直接搞定。</h1>
      <p>一句念头，直接变成精美图片、可分享文案和短视频成品。</p>
    {:else}
      <h1 class="xj-blur-reveal">第 1 线 · <em>直出造产品</em></h1>
      <p>无需准备：没想法直接寻猎赚钱机会，有想法写一句话，直出可交互软件、1080p 宣发成片、五张高清图卡与多平台文案。</p>
    {/if}
  </div>
  <div class="view-head-meta">
    {#if !lifeMode}
      <button
        type="button"
        class="btn is-sm is-ghost"
        aria-pressed={proCockpit}
        onclick={toggleProCockpit}
      >
        {proCockpit ? "收起后台监控" : "高级监控"}
      </button>
    {/if}
  </div>
</header>

{#if lifeMode}
  <LifeActionWorkbench onOpenFullSuite={openFullLifeSuite} {client} {baseUrl} {token} {connected} {products} {onRefresh} />
  <details class="full-life-suite" bind:this={suiteDetails}>
    <summary>打开完整 20 项离线工具箱</summary>
    <SynergyCommandHub
      {baseUrl}
      {token}
      {connected}
      lifeMode={true}
      dailyLifeLaunchRequest={suiteLaunchRequest}
      {onNavigate}
      onComplete={() => {
        void onRefresh();
      }}
    />
  </details>
{:else}
  <SynergyCommandHub
    {baseUrl}
    {token}
    {connected}
    {quickLaunchRequest}
    {onNavigate}
    onComplete={() => {
      void onRefresh();
    }}
  />
{/if}

<div class="pro-cockpit-wrap" class:is-hidden={!proCockpit}>
<section class="card xj-border-beam">
  <div class="card-h">
    <div>
      <h2>璇玑 <em>调度中枢</em></h2>
      <p>点选任一角色节点，右侧遥测会切换为该专家的信任等级、历史运行与实连状态。</p>
    </div>
    <div class="card-tools">
      <button class="btn is-sm" type="button" onclick={() => onNavigate("agents")}>角色目录</button>
      <button class="btn is-sm" type="button" onclick={() => onNavigate("tasks")}>任务队列</button>
    </div>
  </div>
  <div class="overview-grid">
    <CommandOrbit
      galaxy={galaxySnapshot}
      queue={queueSnapshot}
      prometheus={prometheusCore}
      {connected}
      {stale}
      selected={selectedRole}
      onSelect={handleRoleSelect}
    />
    <aside class="overview-side">
      <div class="side-block">
        <div class="sect"><b>五阶火种账本</b><span>PROMETHEUS</span></div>
        <div class="ladder">
          {#each stageLadder as stage (stage.key)}
            <div class="ladder-row">
              <b>{stage.label}</b>
              <span class="meter {stage.tone}">
                <svg viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">
                  <rect x="0" y="0" width={stage.pct} height="6" />
                </svg>
              </span>
              <i class="xj-numflow"><NumberFlow value={stage.value} /></i>
            </div>
          {/each}
        </div>
      </div>
      <div class="side-block">
        <div class="sect"><b>角色详情</b><span>{selectedRole ? selectedRole.toUpperCase() : "未选中"}</span></div>
        {#if selectedRoleDetail}
          <div class="kv">
            <div class="kv-row"><span>角色</span><b>{selectedRoleDetail.role}</b></div>
            <div class="kv-row"><span>信任等级</span><b>{selectedRoleDetail.trust_tier}</b></div>
            <div class="kv-row"><span>适配器</span><b class={selectedRoleDetail.live_adapter_connected ? "is-live" : "is-dim"}>{selectedRoleDetail.live_adapter_connected ? "实连在线" : "模板元数据"}</b></div>
            <div class="kv-row"><span>历史运行</span><b>{selectedRoleDetail.historical_runs.runs_total}</b></div>
            <div class="kv-row"><span>成功 / 失败</span><b>{selectedRoleDetail.historical_runs.runs_succeeded} / {selectedRoleDetail.historical_runs.runs_failed}</b></div>
          </div>
          <p class="side-copy">{selectedRoleDetail.description}</p>
        {:else}
          <p class="side-copy">尚未选择角色。点击环形节点查看该专家的真实元数据；模板角色不会被描述为在线进程。</p>
        {/if}
      </div>
      <div class="side-block">
        <div class="sect"><b>核心口径</b><span>GUARDRAILS</span></div>
        <div class="kv">
          <div class="kv-row"><span>调度权威</span><b>{galaxySnapshot?.commander?.sole_authority ? "唯一 Commander" : "未读取"}</b></div>
          <div class="kv-row"><span>竞态调度器</span><b class={galaxySnapshot?.commander?.competing_schedulers ? "is-warn" : "is-live"}>{galaxySnapshot?.commander?.competing_schedulers ?? "—"}</b></div>
          <div class="kv-row"><span>显存策略</span><b class="is-dim">{gpuResourceStatus?.status === "reserved" ? "已占租约" : "未知不超卖"}</b></div>
          <div class="kv-row"><span>自动改码</span><b class={selfImprovementStatus?.automatic_code_changes ? "is-warn" : "is-live"}>{selfImprovementStatus?.automatic_code_changes ? "已启用" : "关闭"}</b></div>
        </div>
      </div>
    </aside>
  </div>
</section>

<section class="stats" aria-label="实时指标" use:xuanjiStaggerChildren={":scope > .stat"} use:xuanjiSortable={":scope > .stat"}>
  <div class="stat" title="拖动卡片可自由排序">
    <small>已登记智能体</small>
    <b class="xj-numflow"><NumberFlow value={agents.length} /></b>
    <em>Agent Registry 实连记录</em>
  </div>
  <div class="stat" title="拖动卡片可自由排序">
    <small>在线 / 执行中</small>
    <b class="is-jade xj-numflow"><NumberFlow value={activeCount} /></b>
    <em>按最近心跳推导</em>
  </div>
  <div class="stat" title="拖动卡片可自由排序">
    <small>任务成功率</small>
    <b class="xj-numflow">{#if successRate !== null}<NumberFlow value={Math.round(successRate * 100)} suffix="%" />{:else}{percent(successRate)}{/if}</b>
    <em>仅统计真实完成样本</em>
  </div>
  <div class="stat" title="拖动卡片可自由排序">
    <small>审查通过率</small>
    <b class="xj-numflow">{#if reviewRate !== null}<NumberFlow value={Math.round(reviewRate * 100)} suffix="%" />{:else}{percent(reviewRate)}{/if}</b>
    <em>仅统计 Reviewer 样本</em>
  </div>
  <div class="stat" title="拖动卡片可自由排序">
    <small>排队 / 待批</small>
    <b class="is-gold xj-numflow"><NumberFlow value={queueSnapshot?.counts.queued ?? 0} /><span class="stat-sep">/</span><NumberFlow value={queueSnapshot?.counts.waiting_approval ?? 0} /></b>
    <em>Commander 队列实时</em>
  </div>
  <div class="stat" title="拖动卡片可自由排序">
    <small>已交付产品</small>
    <b class="xj-numflow"><NumberFlow value={products.length} /></b>
    <em>需人工验收后发布</em>
  </div>
</section>

<details class="deep-diagnostics">
  <summary class="deep-diagnostics-summary">
    <span>展开底层专家控制面、记忆宫殿与实时事件账本</span>
    <small>Commander · MemPalace · SSE · Prometheus</small>
  </summary>

  <div class="deep-diagnostics-body">
    <section class="card" id="commander-control">
      <CommanderPanel {client} {connected} />
    </section>

    <section class="card" id="mempalace">
      <MemPalacePanel status={mempalaceStatus} {connected} />
    </section>

    <div class="split">
      <section class="card" id="events">
        <div class="card-h">
          <div>
            <h2>星轨<em>事件流</em></h2>
            <p>SSE 实时推送；断线后自动重连并显示最后一次成功刷新时间。</p>
          </div>
          <span class="chip is-quiet">{events.length} 条</span>
        </div>
        {#if events.length === 0}
          <div class="empty"><b>暂无事件</b><span>后端产生进度事件后会实时出现在这里。</span></div>
        {:else}
          <ol class="rows">
            {#each events.slice(0, 12) as event, index (event.id ?? index)}
              <li class="row event-row">
                <span>
                  <b>{eventTitle(event)}</b>
                  <small>{eventSource(event) || "本地运行时"}</small>
                </span>
                <span class="row-meta">{eventTime(event)}</span>
              </li>
            {/each}
          </ol>
        {/if}
      </section>

      <section class="card" id="prometheus-core">
        <div class="card-h">
          <div>
            <h2>数据与<em>权限</em></h2>
            <p>界面只通过回环受限 API 读取状态与提交受控指令，从不直连 SQLite，也不会自动批准提案。</p>
          </div>
          <span class="chip is-quiet">本机受限</span>
        </div>
        <div class="kv">
          <div class="kv-row"><span>连接</span><b>127.0.0.1 · Bearer 会话</b></div>
          <div class="kv-row"><span>事件通道</span><b>SSE / Text-Event-Stream</b></div>
          <div class="kv-row"><span>写操作</span><b class="is-dim">灵感、反馈、审片、运行控制</b></div>
          <div class="kv-row"><span>禁止</span><b class="is-dim">自动改码 / 自动发布</b></div>
        </div>
        {#if pairingCode && lanUrls.length}
          <div class="notice is-spaced">
            <Icon name="lock" size={14} />
            <span>局域网配对已开启：{lanUrls.join(" · ")} · 配对码 {pairingCode}（12 小时有效）</span>
          </div>
        {/if}
        <p class="side-copy">玄学推演（八卦、星宿、干支）仅作为结构隐喻与假设生成工具，明确标注 symbolic_hypothesis_only，不会写入 User Track 记忆，也不作为事实证据。</p>
      </section>
    </div>

    <PrometheusCorePanel prometheus={prometheusCore} />
  </div>
</details>
</div>

<style>
  .pro-cockpit-wrap {
    display: grid;
    gap: 16px;
  }

  .pro-cockpit-wrap.is-hidden {
    display: none;
  }

  .deep-diagnostics {
    border: 1px solid var(--hair-soft, #1a202d);
    border-radius: var(--r-md, 8px);
    background: rgba(9, 12, 18, 0.65);
  }

  .deep-diagnostics-summary {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    cursor: pointer;
    font-size: 13px;
    color: var(--ivory-dim, #a7adb8);
    user-select: none;
  }

  .deep-diagnostics-summary small {
    font: 500 10.5px var(--font-data, monospace);
    color: #6b7382;
  }

  .deep-diagnostics-body {
    padding: 0 14px 14px;
    display: grid;
    gap: 14px;
  }

  .overview-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.5fr) minmax(268px, 1fr);
    gap: 20px;
    align-items: start;
  }

  .overview-side {
    display: grid;
    gap: 14px;
    align-content: start;
  }

  .side-block {
    padding: 13px 14px;
    border: 1px solid var(--hair-soft);
    border-radius: var(--r-md);
    background: #0a0d14;
  }

  .side-block .sect {
    margin: 0 0 9px;
  }

  .side-copy {
    margin-top: 8px;
    font-size: 10.5px;
    line-height: 1.7;
    color: var(--muted);
  }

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

  .stat-sep {
    margin: 0 3px;
    color: #4b5158;
    font-size: 15px;
  }

  .event-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: baseline;
  }

  .full-life-suite { max-width:1120px; margin:20px auto 36px; border-top:1px solid var(--hair-soft); padding-top:14px; }
  .full-life-suite > summary { color:var(--ivory-dim); cursor:pointer; padding:8px 0; font-weight:650; }
  .full-life-suite[open] > summary { margin-bottom:12px; }
  @media (max-width: 1240px) {
    .overview-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
