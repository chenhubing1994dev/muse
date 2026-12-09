<script lang="ts">
  import { filterQueueTasks } from "../../queue-filter.js";
  import PlanProgressView from "./PlanProgressView.svelte";
  import { relativeTime } from "./appFormatters";
  import type {
    CommanderStatusResponse,
    QueueSnapshot,
    WorkerRecord,
    WorkflowRunRecord,
  } from "./api";

  export let queueSnapshot: QueueSnapshot | null = null;
  export let workflowRuns: WorkflowRunRecord[] = [];
  export let commanderStatusSnapshot: CommanderStatusResponse["status"] | null = null;
  export let workers: WorkerRecord[] = [];
  export let connected = false;

  let queueQuery = "";
  let queueStatusFilter = "all";

  $: filteredQueueTasks = filterQueueTasks(queueSnapshot?.active ?? [], queueQuery, queueStatusFilter);
</script>

<header class="view-head">
  <div>
    <h1>任务<em>中心</em></h1>
    <p>只读监控 Commander 队列、工作流阶段与 Worker 心跳。撤销、重试与审批全部由后端策略裁决，界面不会绕过授权。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{queueSnapshot?.active.length ?? 0} 活跃任务</span>
    <span class="chip is-quiet">{workflowRuns.length} 工作流</span>
  </div>
</header>

<PlanProgressView queue={queueSnapshot} {workflowRuns} commanderStatus={commanderStatusSnapshot} {connected} />

<div class="cols-2">
  <section class="card" id="queue">
    <div class="card-h">
      <div><h2>任务<em>队列</em></h2><p>只读监控；筛选仅作用于当前已载入的任务。</p></div>
      <span class="chip is-quiet">只读</span>
    </div>
    {#if !queueSnapshot}
      <div class="empty"><b>队列数据不可用</b><span>本地 API 未返回任务快照。</span></div>
    {:else}
      <div class="stats is-spaced">
        <div class="stat"><small>排队中</small><b>{queueSnapshot.counts.queued}</b></div>
        <div class="stat"><small>执行中</small><b class="is-jade">{queueSnapshot.counts.running}</b></div>
        <div class="stat"><small>待审批</small><b class="is-gold">{queueSnapshot.counts.waiting_approval}</b></div>
        <div class="stat"><small>失败</small><b class="is-dim">{queueSnapshot.counts.failed}</b></div>
      </div>
      <div class="queue-tools" aria-label="任务筛选">
        <input id="queue-search" class="input" type="search" bind:value={queueQuery} placeholder="按任务名称或编号搜索…" aria-label="查找任务" />
        <select id="queue-status" class="select" bind:value={queueStatusFilter} aria-label="按状态筛选">
          <option value="all">全部状态</option>
          <option value="queued">排队中</option>
          <option value="running">执行中</option>
          <option value="waiting_approval">待审批</option>
          <option value="failed">失败</option>
        </select>
      </div>
      <p class="queue-note">显示 {filteredQueueTasks.length} / {queueSnapshot.active.length} 条已载入任务</p>
      {#if filteredQueueTasks.length}
        <div class="rows" aria-live="polite">
          {#each filteredQueueTasks as task (task.id)}
            <div class="task">
              <span class={`state state-${task.status}`}>{task.status}</span>
              <div class="task-title">
                <b>{task.title}</b>
                <small>{task.depends_on?.length ? `依赖 ${task.depends_on.length} 项 · ` : ""}尝试 {task.attempts} 次 · 更新于 {relativeTime(task.updated_at)}</small>
              </div>
              <span class="row-meta">{task.id.slice(0, 8)}</span>
            </div>
          {/each}
        </div>
      {:else if queueSnapshot.active.length}
        <div class="empty"><b>没有符合条件的任务</b><span>调整关键词或状态筛选。</span><button class="btn is-sm" type="button" onclick={() => { queueQuery = ""; queueStatusFilter = "all"; }}>清除筛选</button></div>
      {:else}
        <div class="empty"><b>队列已清空</b><span>当前没有排队、执行或等待审批的任务。</span></div>
      {/if}
      {#if queueSnapshot.active_truncated}
        <small class="queue-note">后端返回的活跃任务列表已截断；搜索与筛选仅作用于当前已载入的 {queueSnapshot.active.length} 条任务。</small>
      {/if}
    {/if}
    <div class="sect is-spaced"><b>Commander 工作流</b><span>{workflowRuns.length} 个活跃流程</span></div>
    {#if workflowRuns.length}
      <div class="rows">
        {#each workflowRuns as workflow (workflow.ticket_id)}
          <article class="wf">
            <div class="wf-head">
              <b>{workflow.title}</b>
              <span class={`state state-${workflow.status}`}>{workflow.status}</span>
            </div>
            <div class="wf-stage">
              <strong>{workflow.stage}</strong>
              <small>{workflow.profile_name ?? "team"} · v{workflow.profile_version} · 尝试 {workflow.attempt}</small>
            </div>
            {#if workflow.step_id}<small class="wf-note">当前 DAG 步骤：{workflow.step_id}</small>{/if}
            {#if workflow.next_action}<small class="wf-note">下一步：{workflow.next_action}</small>{/if}
            <small class="wf-id">Ticket {workflow.ticket_id.slice(0, 8)} · Flow {workflow.workflow_id.slice(0, 8)}</small>
          </article>
        {/each}
      </div>
    {:else}
      <div class="empty"><b>暂无工作流</b><span>Commander 绑定工作流后会出现在这里。</span></div>
    {/if}
  </section>

  <section class="card">
    <div class="card-h">
      <div><h2>执行<em>节点</em></h2><p>Worker 心跳与存活状态。</p></div>
      <span class="chip is-quiet">{workers.length} 记录</span>
    </div>
    {#if workers.length}
      <div class="rows">
        {#each workers.slice(0, 12) as worker (worker.worker_id)}
          <div class="worker-row">
            <span class:worker-stale={worker.stale} class="worker-indicator"></span>
            <b>{worker.worker_id}</b>
            <small>{worker.stale ? "心跳过期" : worker.state === "active" ? "运行中" : "已停止"} · {relativeTime(worker.heartbeat_at)}</small>
          </div>
        {/each}
      </div>
    {:else}
      <div class="empty"><b>尚无 Worker</b><span>Worker 启动并写入心跳后会显示在这里。</span></div>
    {/if}
  </section>
</div>

<style>
  .queue-tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 130px;
    gap: 8px;
  }

  .queue-note {
    margin: 8px 0 6px;
  }

  .wf {
    padding: 10px 0;
    border-bottom: 1px solid var(--hair-soft);
  }

  .wf:last-child {
    border-bottom: 0;
  }

  .wf-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }

  .wf-head b {
    font-size: 12px;
    font-weight: 500;
    color: var(--ivory);
  }

  .wf-stage {
    display: flex;
    align-items: baseline;
    gap: 8px;
    margin-top: 4px;
  }

  .wf-stage strong {
    font: 500 10.5px var(--font-data);
    color: var(--gold);
  }

  .wf-stage small,
  .wf-note,
  .wf-id {
    font-size: 10px;
    color: var(--muted);
  }

  .wf-note {
    display: block;
    margin-top: 3px;
  }

  .wf-id {
    display: block;
    margin-top: 4px;
    font-family: var(--font-data);
    color: #5a6068;
  }

  .worker-row {
    display: grid;
    grid-template-columns: 8px minmax(0, 1fr);
    gap: 3px 9px;
    align-items: center;
    padding: 9px 0;
    border-bottom: 1px solid var(--hair-soft);
  }

  .worker-row:last-child {
    border-bottom: 0;
  }

  .worker-row b {
    font-size: 11.5px;
    font-weight: 500;
    color: var(--ivory);
    overflow-wrap: anywhere;
  }

  .worker-row small {
    grid-column: 2;
    font-size: 10px;
    color: var(--muted);
  }

  .worker-indicator {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--jade);
    box-shadow: 0 0 7px rgba(79, 183, 154, 0.5);
  }

  .worker-indicator.worker-stale {
    background: var(--amber);
    box-shadow: none;
  }

  @media (max-width: 780px) {
    .queue-tools {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
