<script lang="ts">
  import type { CommanderStatusResponse, QueueSnapshot, WorkflowRunRecord } from "./api";

  export let queue: QueueSnapshot | null = null;
  export let workflowRuns: WorkflowRunRecord[] = [];
  export let commanderStatus: CommanderStatusResponse["status"] | null = null;
  export let connected: boolean = false;

  $: unifiedCounts = commanderStatus?.unified_queue?.counts ?? queue?.counts ?? null;
  $: consistency = commanderStatus?.queue_consistency ?? null;
  $: pendingSigned = commanderStatus?.pending_signed_reviews ?? null;
  $: pendingSignedCount = pendingSigned?.count ?? 0;
</script>

<section class="muse-panel" aria-label="计划与进度">
  <header class="muse-panel-header">
    <div>
      <h3>计划与进度 · Commander 统一视图</h3>
      <p class="sub">唯一调度账本（Runtime + Commander 去重聚合）与多任务 DAG 进度</p>
    </div>
    <div class="badges">
      {#if pendingSignedCount > 0}
        <a class="badge sign-alert" href={pendingSigned?.review_desk_href ?? "/review-desk.html"}>
          待 Ed25519 独立签名 ({pendingSignedCount}) →
        </a>
      {:else if connected}
        <span class="badge ok">待独立签名: 0</span>
      {/if}
      {#if consistency}
        <span class="badge {consistency.verdict === 'error' || (consistency.divergent_count ?? 0) > 0 ? 'warn' : 'ok'}">
          库一致性: {consistency.verdict}
        </span>
      {/if}
      <span class="badge {connected ? 'ok' : 'warn'}">{connected ? "已连接" : "未连接"}</span>
    </div>
  </header>

  {#if !connected}
    <p class="empty-state">未连接到本机 Muse Status API（仅展示空态，不伪造运行状态）。</p>
  {:else}
    <div class="metrics-grid">
      <div class="metric-card">
        <span class="label">Queued</span>
        <strong>{unifiedCounts?.queued ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Running</span>
        <strong>{unifiedCounts?.running ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Waiting Approval</span>
        <strong>{unifiedCounts?.waiting_approval ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Succeeded</span>
        <strong>{unifiedCounts?.succeeded ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">完成凭证链</span>
        <strong>{commanderStatus?.receipts ? (commanderStatus.receipts.ok ? `OK (${commanderStatus.receipts.count ?? 0})` : "异常") : "—"}</strong>
      </div>
      <div class="metric-card">
        <span class="label">待签名审查</span>
        <strong>{pendingSignedCount}</strong>
      </div>
    </div>

    {#if pendingSigned && pendingSigned.items.length > 0}
      <div class="signed-review-callout">
        <strong>待 Ed25519 独立签名票据（需离线私钥口令签署，Worker 不可自批）：</strong>
        <ul class="run-list">
          {#each pendingSigned.items.slice(0, 5) as item (item.task_id)}
            <li>
              <span class="run-title">{item.title} <code>{item.task_id.slice(0, 8)}</code></span>
              <a class="sign-link" href={pendingSigned.review_desk_href}>前往签名台</a>
            </li>
          {/each}
        </ul>
      </div>
    {/if}

    {#if workflowRuns.length > 0}
      <ul class="run-list">
        {#each workflowRuns.slice(0, 8) as run}
          <li>
            <span class="run-title">{run.title}</span>
            <span class="run-stage">{run.stage ?? run.status} · 尝试 {run.attempt ?? 0}</span>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="empty-state">当前无活动 DAG 工作流运行记录。</p>
    {/if}
  {/if}
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(212, 163, 89, 0.28);
    border-radius: 10px;
    background: rgba(14, 17, 24, 0.85);
    margin-bottom: 1rem;
  }
  .muse-panel-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-bottom: 0.75rem;
  }
  .muse-panel-header h3 { margin: 0; }
  .sub { margin: 0.2rem 0 0; font-size: 0.8rem; opacity: 0.75; }
  .badges { display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; font-size: 0.8rem; }
  .metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(115px, 1fr));
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }
  .metric-card {
    padding: 0.55rem 0.65rem;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }
  .label {
    font-size: 0.75rem;
    opacity: 0.75;
  }
  .run-list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .run-list li {
    display: flex;
    justify-content: space-between;
    font-size: 0.85rem;
    padding: 0.35rem 0.5rem;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 4px;
  }
  .badge.ok { color: #3fa88c; }
  .badge.warn { color: #d4a359; }
  .badge.sign-alert {
    color: var(--gold, #d4af73);
    border: 1px solid rgba(255, 213, 128, 0.5);
    padding: 0.15rem 0.5rem;
    border-radius: 999px;
    text-decoration: none;
    font-weight: 600;
  }
  .signed-review-callout {
    margin-bottom: 0.75rem;
    padding: 0.6rem 0.75rem;
    border-left: 3px solid #d4a359;
    background: rgba(212, 163, 89, 0.08);
    border-radius: 6px;
    font-size: 0.82rem;
  }
  .signed-review-callout strong { display: block; margin-bottom: 0.4rem; }
  .sign-link { color: var(--gold, #d4af73); text-decoration: underline; }
  .empty-state { font-size: 0.85rem; opacity: 0.75; margin: 0; }
</style>
