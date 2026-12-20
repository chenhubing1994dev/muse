<script lang="ts">
  import CommandOrbit from "./CommandOrbit.svelte";
  import CommanderPanel from "./CommanderPanel.svelte";
  import Icon from "./Icon.svelte";
  import MemPalacePanel from "./MemPalacePanel.svelte";
  import PrometheusCorePanel from "./PrometheusCorePanel.svelte";
  import SynergyCommandHub from "./SynergyCommandHub.svelte";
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
  export let connectionLabel = "";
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
  export let onNavigate: (next: any) => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  let selectedRole = "";
  let proCockpit = false;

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
    <h1>Muse <em>智能创作与创富工作台</em></h1>
    <p>打开即用：选择你想做的事，一句话生成高清视频、深度研究报告或整套可售卖数字产品；无需配置复杂参数。</p>
  </div>
  <div class="view-head-meta">
    <button
      type="button"
      class="btn is-sm"
      aria-pressed={proCockpit}
      onclick={toggleProCockpit}
      title="在零门槛向导视图与专业调度视图之间切换"
    >
      {proCockpit ? "切回简洁向导" : "展开专业驾驶舱"}
    </button>
    <span class={`chip ${connected && !stale ? "is-live" : stale ? "is-stale" : "is-down"}`}>
      <i class="dot" aria-hidden="true"></i>{connectionLabel}
    </span>
  </div>
</header>

<SynergyCommandHub
  {baseUrl}
  {token}
  {connected}
  {onNavigate}
  onComplete={() => {
    void onRefresh();
  }}
/>

<section class="quick-nav-strip" aria-label="常用工作台快捷入口">
  <button type="button" class="quick-nav-card" onclick={() => onNavigate("studio")}>
    <b>进入影视创作台</b>
    <span>手动调整分镜、字幕、配音与成片审阅（当前 {products.length} 部作品）</span>
  </button>
  <button type="button" class="quick-nav-card" onclick={() => onNavigate("money")}>
    <b>进入创富与账本中心</b>
    <span>管理数字商品、客户报价、订单交付与收支明细</span>
  </button>
  <button type="button" class="quick-nav-card" onclick={() => onNavigate("knowledge")}>
    <b>浏览知识星图与报告</b>
    <span>查看所有沉淀的研究节点、推理依据与灵感档案</span>
  </button>
</section>

<div class="pro-cockpit-wrap" class:is-hidden={!proCockpit}>
<section class="card">
  <div class="card-h">
    <div>
      <h2>Muse <em>调度中枢</em></h2>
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
              <i>{stage.value}</i>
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

<section class="stats" aria-label="实时指标">
  <div class="stat">
    <small>已登记智能体</small>
    <b>{agents.length}</b>
    <em>Agent Registry 实连记录</em>
  </div>
  <div class="stat">
    <small>在线 / 执行中</small>
    <b class="is-jade">{activeCount}</b>
    <em>按最近心跳推导</em>
  </div>
  <div class="stat">
    <small>任务成功率</small>
    <b>{percent(successRate)}</b>
    <em>仅统计真实完成样本</em>
  </div>
  <div class="stat">
    <small>审查通过率</small>
    <b>{percent(reviewRate)}</b>
    <em>仅统计 Reviewer 样本</em>
  </div>
  <div class="stat">
    <small>排队 / 待批</small>
    <b class="is-gold">{queueSnapshot?.counts.queued ?? 0}<span class="stat-sep">/</span>{queueSnapshot?.counts.waiting_approval ?? 0}</b>
    <em>Commander 队列实时</em>
  </div>
  <div class="stat">
    <small>已交付产品</small>
    <b>{products.length}</b>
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

  .quick-nav-strip {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .quick-nav-card {
    text-align: left;
    padding: 14px 16px;
    border: 1px solid var(--hair, #202634);
    border-radius: var(--r-md, 8px);
    background: rgba(11, 14, 22, 0.82);
    color: inherit;
    cursor: pointer;
    display: grid;
    gap: 5px;
    transition: border-color 0.16s ease, background-color 0.16s ease;
  }

  .quick-nav-card:hover {
    border-color: rgba(200, 162, 74, 0.55);
    background: rgba(17, 22, 34, 0.94);
  }

  .quick-nav-card b {
    font-size: 14px;
    font-weight: 600;
    color: var(--ivory, #f3efe6);
  }

  .quick-nav-card span {
    font-size: 12px;
    line-height: 1.45;
    color: var(--ivory-dim, #9ea6b5);
  }

  @media (max-width: 860px) {
    .quick-nav-strip {
      grid-template-columns: minmax(0, 1fr);
    }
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

  @media (max-width: 1240px) {
    .overview-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
