<script lang="ts">
  import FasconCorePanel from "./FasconCorePanel.svelte";
  import SkillCapabilityView from "./SkillCapabilityView.svelte";
  import { relativeTime } from "./appFormatters";
  import type {
    AgentRecord,
    ApiClient,
    DaemonStatus,
    FasconCoreStatusResponse,
    GpuResourceStatus,
    MemPalaceStatusResponse,
    QueueSnapshot,
    RustSkillReport,
    SelfImprovementStatus,
    SystemDashboardResponse,
    WorkerRecord,
  } from "./api";

  export let systemDashboard: SystemDashboardResponse | null = null;
  export let rustSkillCore: RustSkillReport | null = null;
  export let fasconStatus: FasconCoreStatusResponse | null = null;
  export let client: ApiClient | null = null;
  export let onRefreshFascon: (() => Promise<void> | void) | null = null;
  export let connected = false;
  export let agents: AgentRecord[] = [];
  export let workers: WorkerRecord[] = [];
  export let queueSnapshot: QueueSnapshot | null = null;
  export let mempalaceStatus: MemPalaceStatusResponse | null = null;
  export let daemonStatus: DaemonStatus | null = null;
  export let gpuResourceStatus: GpuResourceStatus | null = null;
  export let selfImprovementStatus: SelfImprovementStatus | null = null;
</script>

<header class="view-head">
  <div>
    <h1>万象<em>中枢</em></h1>
    <p>把 Muse 本机运行状态、能力注册表、文件资产与外部 Runner 观察汇总到一个只读控制台。每项都标明数据来源和新鲜度。</p>
  </div>
  <div class="view-head-meta">
    <span class={"chip " + (systemDashboard?.runner.status === "fresh" ? "is-live" : systemDashboard?.runner.status === "stale" ? "is-stale" : "is-quiet")}>
      <i class="dot" aria-hidden="true"></i>
      {systemDashboard?.runner.status === "fresh" ? "Runner 快照新鲜" : systemDashboard?.runner.status === "stale" ? "Runner 快照过期" : "Runner 未同步"}
    </span>
    <span class="chip is-quiet">只读 · 本地状态 5 秒刷新</span>
  </div>
</header>

<section class="stats" aria-label="系统总览">
  <div class="stat"><small>已登记项目</small><b>{systemDashboard?.runner.project_count ?? "—"}</b><em>WebCodex 外部快照</em></div>
  <div class="stat"><small>Runner 活跃任务</small><b>{systemDashboard?.runner.active_job_count ?? "—"}</b><em>运行 {systemDashboard?.runner.running_job_count ?? "—"} · 排队 {systemDashboard?.runner.queued_job_count ?? "—"}</em></div>
  <div class="stat"><small>Runner Skills</small><b>{systemDashboard?.runner.skill_count ?? "—"}</b><em>{systemDashboard?.runner.invalid_skill_count ?? "—"} 项定义异常</em></div>
  <div class="stat"><small>本地 Agent</small><b>{agents.length}</b><em>Agent Registry</em></div>
  <div class="stat"><small>执行中任务</small><b class="is-jade">{queueSnapshot?.counts.running ?? "—"}</b><em>本地 Commander 队列</em></div>
  <div class="stat"><small>本地能力</small><b>{systemDashboard?.local_capabilities.count ?? "—"}</b><em>Muse Capability Registry</em></div>
  <div class="stat"><small>Fascon 原生内核</small><b class={fasconStatus?.available ? "is-jade" : ""}>{fasconStatus?.available ? `v${fasconStatus.abi_version}` : "—"}</b><em>{fasconStatus?.available ? `${Object.values(fasconStatus.pillars).filter(Boolean).length}/${Object.keys(fasconStatus.pillars).length} 核在线` : "原生加速核心"}</em></div>
  <div class="stat"><small>工作区文件</small><b>{systemDashboard?.files.count ?? "—"}</b><em>安全白名单目录</em></div>
</section>

<FasconCorePanel {fasconStatus} {client} {connected} onRefresh={onRefreshFascon} />

<SkillCapabilityView {systemDashboard} {rustSkillCore} {connected} />

<div class="cols-2">
  <section class="card">
    <div class="card-h">
      <div><h2>本地<em>文件清单</em></h2><p>只显示文档、脚本、源码与前端文件名和元数据，不读取文件内容。</p></div>
      <span class="chip is-quiet">{systemDashboard?.files.count ?? 0} 项</span>
    </div>
    {#if systemDashboard?.files.items.length}
      <div class="system-file-list">
        {#each systemDashboard.files.items.slice(0, 160) as file (file.path)}
          <div class="artifact-row">
            <span><b>{file.path}</b><small>{(file.size_bytes / 1024).toFixed(1)} KB · {relativeTime(file.modified_at)}</small></span>
          </div>
        {/each}
      </div>
      {#if systemDashboard.files.truncated}<p class="side-copy">清单已按安全规则截断，完整计数 {systemDashboard.files.count} 项。</p>{/if}
    {:else}
      <div class="empty"><b>文件清单暂不可用</b><span>本地 API 尚未返回工作区文件信息。</span></div>
    {/if}
  </section>

  <section class="card">
    <div class="card-h"><div><h2>本机<em>运行态势</em></h2><p>来自 Muse 本地状态 API，不把已安装误判为正在运行。</p></div></div>
    <div class="kv">
      <div class="kv-row"><span>MemPalace</span><b>{mempalaceStatus?.enabled ? "已启用" : mempalaceStatus?.connection_state === "disabled" ? "已关闭" : mempalaceStatus?.connection_state ?? "未读取"}</b></div>
      <div class="kv-row"><span>记忆存储</span><b>{mempalaceStatus?.memory_store_state === "ready" ? "可用" : mempalaceStatus?.memory_store_state ?? "未读取"}</b></div>
      <div class="kv-row"><span>向量索引</span><b>{mempalaceStatus ? (mempalaceStatus.vector_index_present ? "已建立" : "未建立") : "未读取"}</b></div>
      <div class="kv-row"><span>记忆投影队列</span><b>{mempalaceStatus?.projection_outbox.status === "not_initialized" ? "未初始化" : mempalaceStatus?.projection_outbox.status ?? "未读取"} · 待处理 {mempalaceStatus?.projection_outbox.pending ?? "—"}</b></div>
      <div class="kv-row"><span>Agent / Worker</span><b>{agents.length} / {workers.length}</b></div>
      <div class="kv-row"><span>任务队列</span><b>排队 {queueSnapshot?.counts.queued ?? "—"} · 执行 {queueSnapshot?.counts.running ?? "—"}</b></div>
      <div class="kv-row"><span>自主运行时</span><b class={daemonStatus?.running ? "is-live" : "is-dim"}>{daemonStatus?.running ? "运行中" : daemonStatus?.state ?? "未读取"}</b></div>
      <div class="kv-row"><span>GPU 资源</span><b>{gpuResourceStatus?.status ?? "未读取"}</b></div>
      <div class="kv-row"><span>自我进化</span><b>{selfImprovementStatus?.status ?? "未读取"}</b></div>
    </div>
    <div class="worker-heading"><b>Windows 计划任务</b><span>{systemDashboard?.scheduled_tasks.status ?? "未读取"}</span></div>
    {#if systemDashboard?.scheduled_tasks.items.length}
      <div class="feedback-list">
        {#each systemDashboard.scheduled_tasks.items as task (task.name)}
          <div class="artifact-row">
            <span><b>{task.name}</b><small>{task.state === "running" ? "正在运行" : task.state === "ready" ? "已注册 · 当前空闲" : task.state === "disabled" ? "已禁用" : task.state === "not_registered" ? "未注册" : "状态未知"}</small></span>
            <span class="chip is-quiet">{task.state === "running" ? "运行中" : task.state === "ready" ? "就绪" : task.state === "disabled" ? "已禁用" : task.state === "not_registered" ? "未注册" : "未知"}</span>
          </div>
        {/each}
      </div>
    {:else}
      <p class="side-copy">{systemDashboard?.scheduled_tasks.note ?? "尚未读取计划任务状态。"}</p>
    {/if}
  </section>
</div>

<div class="cols-2">
  <section class="card">
    <div class="card-h"><div><h2>Runner <em>项目空间</em></h2><p>外部 WebCodex 控制面只读快照，不等同于 Muse 本地 Space。</p></div><span class="chip is-quiet">{systemDashboard?.runner.status === "fresh" ? "快照新鲜" : systemDashboard?.runner.status === "stale" ? "快照过期" : "未同步"}</span></div>
    {#if systemDashboard?.runner.projects.length}
      <div class="feedback-list">
        {#each systemDashboard.runner.projects as project (project.name)}
          <div class="artifact-row">
            <span><b>{project.name}</b><small>{project.connected ? "Runner 已连接" : "Runner 未连接"}</small></span>
            <span class={project.connected ? "is-live" : "is-dim"}>{project.connected ? "在线" : "离线"}</span>
          </div>
        {/each}
      </div>
      <p class="side-copy">快照时间：{systemDashboard.runner.captured_at ? relativeTime(systemDashboard.runner.captured_at) : "未知"}。超过 15 分钟会标记为过期。</p>
      <div class="worker-heading"><b>Runner 运行队列</b><span class={systemDashboard.runner.connected ? "is-live" : "is-dim"}>{systemDashboard.runner.connected ? "在线" : "未知"}</span></div>
      <div class="kv">
        <div class="kv-row"><span>并发上限</span><b>{systemDashboard.runner.concurrency_limit ?? "—"}</b></div>
        <div class="kv-row"><span>运行中 / 排队</span><b>{systemDashboard.runner.running_job_count ?? "—"} / {systemDashboard.runner.queued_job_count ?? "—"}</b></div>
      </div>
      {#if systemDashboard.runner.active_jobs.length}
        <div class="feedback-list">
          {#each systemDashboard.runner.active_jobs as job, index (`${job.kind}-${index}`)}
            <div class="artifact-row"><span><b>{job.kind}</b><small>{job.project || "Runner"} · {job.elapsed_secs === null ? "运行时长未知" : `快照时已运行 ${Math.floor(job.elapsed_secs / 60)} 分 ${job.elapsed_secs % 60} 秒`}</small></span><span class="is-live">{job.status}</span></div>
          {/each}
        </div>
      {/if}
    {:else}
      <div class="empty"><b>尚无 Runner 快照</b><span>外部项目清单尚未同步到本地仪表盘。</span></div>
    {/if}
    <div class="worker-heading"><b>Muse Space</b><span>{systemDashboard?.spaces.status ?? "未读取"}</span></div>
    <p class="side-copy">{systemDashboard?.spaces.note ?? "Space 注册表状态未知。"}</p>
  </section>

  <section class="card">
    <div class="card-h"><div><h2>Runner <em>技能目录</em></h2><p>只展示技能名称，不在仪表盘执行技能内容。</p></div><span class="chip is-quiet">{systemDashboard?.runner.skill_count ?? "—"} 项</span></div>
    {#if systemDashboard?.runner.skills.length}
      <div class="system-skill-list">
        {#each systemDashboard.runner.skills as skill (skill.name)}
          <span class="chip is-quiet">{skill.name}</span>
        {/each}
      </div>
      {#if systemDashboard.runner.skill_sources.length}
        <div class="kv">
          {#each systemDashboard.runner.skill_sources as source (source.name)}
            <div class="kv-row"><span>{source.name === "project" ? "Muse 项目内" : source.name === "configured_runner_roots" ? "Runner 配置目录" : source.name === "managed_runner_store" ? "Runner 托管库" : source.name}</span><b>{source.count} 项 · 异常 {source.invalid_count}</b></div>
          {/each}
        </div>
      {/if}
      {#if (systemDashboard.runner.invalid_skill_count ?? 0) > 0}
        <p class="side-copy is-warn">{systemDashboard.runner.invalid_skill_count} 项技能定义存在异常；当前目录摘要没有提供异常项名称，故不猜测是哪几项。</p>
      {/if}
    {:else}
      <div class="empty"><b>技能目录未同步</b><span>Runner 技能不在 Muse 本地 API 的直接读取范围内。</span></div>
    {/if}
  </section>
</div>

<div class="cols-2">
  <section class="card">
    <div class="card-h"><div><h2>Muse <em>本地能力注册表</em></h2><p>这是本机能力元数据，与 Runner Skills 分开统计。</p></div><span class="chip is-quiet">{systemDashboard?.local_capabilities.count ?? 0} 项</span></div>
    {#if systemDashboard?.local_capabilities.items.length}
      <div class="feedback-list">
        {#each systemDashboard.local_capabilities.items.slice(0, 24) as capability (capability.capability_id)}
          <div class="artifact-row">
            <span><b>{capability.name ?? capability.capability_id}</b><small>{capability.domain ?? "能力"} · {capability.capability_id}</small></span>
            <span class="chip is-quiet">{capability.status ?? "未知"}</span>
          </div>
        {/each}
      </div>
    {:else}
      <div class="empty"><b>能力注册表未配置或为空</b><span>不会用 Skill 数量替代本地能力数量。</span></div>
    {/if}
  </section>

  <section class="card">
    <div class="card-h"><div><h2>外部<em>服务连接</em></h2><p>连接状态来自外部快照或本地连接检测。</p></div></div>
    <div class="feedback-list">
      {#each systemDashboard?.integrations ?? [] as integration (integration.id)}
        <div class="artifact-row">
          <span><b>{integration.label}</b><small>{integration.detail}</small></span>
          <span class={integration.status === "available" ? "is-live" : integration.status === "not_connected" ? "is-dim" : "is-warn"}>{integration.status === "snapshot_only" ? "快照同步" : integration.status === "available" ? "已连接" : integration.status === "empty" ? "暂无登记" : integration.status === "not_connected" ? "未连接" : "未桥接"}</span>
        </div>
      {/each}
    </div>
    <p class="side-copy">MCP、插件与邮件没有接入时会明确显示未连接；不会把功能代码或配置示例算作在线服务。</p>
  </section>
</div>

<style>
  .system-file-list {
    max-height: 430px;
    overflow: auto;
    padding-right: 4px;
  }

  .system-skill-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    max-height: 260px;
    overflow: auto;
    padding: 4px 0;
  }

  .system-file-list .artifact-row b {
    overflow-wrap: anywhere;
    font-family: var(--font-data);
    font-size: 10px;
  }

  .system-file-list .artifact-row small {
    font-size: 9px;
  }
</style>
