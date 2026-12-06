<script lang="ts">
  import type { QueueSnapshot, WorkflowRunRecord } from "./api";

  export let queue: QueueSnapshot | null = null;
  export let workflowRuns: WorkflowRunRecord[] = [];
  export let connected: boolean = false;
</script>

<section class="muse-panel" aria-label="计划与进度">
  <header class="muse-panel-header">
    <h3>计划与进度 · Commander 统一视图</h3>
    <span class="badge {connected ? 'ok' : 'warn'}">{connected ? "已连接" : "未连接"}</span>
  </header>

  {#if !connected}
    <p class="empty-state">未连接到本机 Muse Status API（仅展示空态，不伪造运行状态）。</p>
  {:else}
    <div class="metrics-grid">
      <div class="metric-card">
        <span class="label">Queued</span>
        <strong>{queue?.counts?.queued ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Running</span>
        <strong>{queue?.counts?.running ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Waiting Approval</span>
        <strong>{queue?.counts?.waiting_approval ?? 0}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Succeeded</span>
        <strong>{queue?.counts?.succeeded ?? 0}</strong>
      </div>
    </div>

    {#if workflowRuns.length > 0}
      <ul class="run-list">
        {#each workflowRuns.slice(0, 8) as run}
          <li>
            <span class="run-title">{run.title}</span>
            <span class="run-stage">{run.stage ?? run.status}</span>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="empty-state">当前无活动工作流运行记录。</p>
    {/if}
  {/if}
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(212, 163, 89, 0.28);
    border-radius: 10px;
    background: rgba(14, 17, 24, 0.85);
  }
  .muse-panel-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.75rem;
  }
  .metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }
  .metric-card {
    padding: 0.5rem;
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
  .empty-state { font-size: 0.85rem; opacity: 0.75; }
</style>
