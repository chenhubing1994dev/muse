<script lang="ts">
  import { onDestroy } from "svelte";
  import { daemonAgeLabel, relativeTime } from "./appFormatters";
  import type { ApiClient, DaemonStatus, PipelineJob, PipelineRecipe } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let daemonStatus: DaemonStatus | null = null;
  export let pipelineRecipes: PipelineRecipe[] = [];
  export let pipelineJobs: PipelineJob[] = [];
  export let selectedRecipe = "high_value_short_v2";
  export let onRefresh: () => Promise<void> = async () => {};

  let daemonBusy = "";
  let daemonMessage = "";
  let pipelineBusy = false;
  let pipelineMessage = "";
  let pipelinePollHandle: ReturnType<typeof setInterval> | null = null;

  async function controlDaemon(action: "start" | "pause" | "resume" | "stop" | "once"): Promise<void> {
    if (!client || daemonBusy) return;
    daemonBusy = action;
    daemonMessage = "";
    try {
      const result = await client.daemonControl(action);
      const labels: Record<string, string> = {
        start: "已请求启动常驻运行时",
        pause: "已暂停（保留心跳与租约）",
        resume: "已恢复运行",
        stop: "已请求停止，等待当前工作完成",
        once: "单轮维护已执行完成",
      };
      daemonMessage = `${labels[action]}。当前状态：${result.result?.state ?? "未知"}。`;
      if (action === "once" && result.result?.task) {
        daemonMessage += " 本轮处理了一个任务。";
      }
      await onRefresh();
    } catch (error) {
      daemonMessage = error instanceof Error ? error.message : "运行时控制失败";
    } finally {
      daemonBusy = "";
    }
  }

  async function submitPipeline(): Promise<void> {
    if (!client || pipelineBusy || !selectedRecipe) return;
    pipelineBusy = true;
    pipelineMessage = "";
    try {
      const result = await client.submitPipeline({ recipe_id: selectedRecipe });
      pipelineMessage = `已提交「${result.job.recipe_label}」；${result.job.exists_before_run ? "注意：目标输出目录已存在，脚本可能拒绝覆盖。" : "任务已排队，正在本地渲染。"}`;
      await onRefresh();
      const jobId = result.job.job_id as string;
      if (pipelinePollHandle) clearInterval(pipelinePollHandle);
      pipelinePollHandle = window.setInterval(async () => {
        try {
          const response = await client?.pipelineJob(jobId);
          const job = response?.job;
          if (!job) return;
          pipelineJobs = [job, ...pipelineJobs.filter((item) => item.job_id !== jobId)];
          if (job.status === "succeeded" || job.status === "failed") {
            if (pipelinePollHandle) clearInterval(pipelinePollHandle);
            pipelinePollHandle = null;
            pipelineMessage = job.status === "succeeded"
              ? "流水线已完成，交付包已生成；请在产品库查看并人工审片。"
              : `流水线失败：${job.error ?? "未知错误"}`;
            await onRefresh();
          }
        } catch {
          // transient; keep polling
        }
      }, 3000);
    } catch (error) {
      pipelineMessage = error instanceof Error ? error.message : "流水线提交失败";
    } finally {
      pipelineBusy = false;
    }
  }

  onDestroy(() => {
    if (pipelinePollHandle) clearInterval(pipelinePollHandle);
  });
</script>

<header class="view-head">
  <div>
    <h1>运行<em>时</em></h1>
    <p>常驻监督循环与一键配方流水线。运行时使用确定性 allowlist 例行任务，不自动批准代码、不自动发布；生命周期操作全部写入本地审计日志。</p>
  </div>
  <div class="view-head-meta">
    <span class={`chip ${daemonStatus?.running ? "is-live" : daemonStatus?.state === "paused" ? "is-stale" : "is-quiet"}`}>
      <i class="dot" aria-hidden="true"></i>{daemonStatus?.running ? "运行时运行中" : daemonStatus?.state === "paused" ? "已暂停" : "未运行"}
    </span>
    <span class="chip is-quiet">配方 {pipelineRecipes.length}</span>
  </div>
</header>

<section class="ops-grid" id="daemon-runtime" aria-label="自主运行时">
  <section class="panel daemon-panel">
    <div class="panel-head">
      <div><small>AUTONOMOUS RUNTIME / 常驻引擎</small><h2>自主运行时</h2></div>
      <span class="tag" class:tag-live={daemonStatus?.running}>{daemonStatus?.running ? "运行中" : daemonStatus?.state === "paused" ? "已暂停" : "未运行"}</span>
    </div>
    <p class="panel-intro">本地常驻监督循环：定时检查健康、知识完整性、能力雷达、队列，并可在我空闲时做有来源的自主研究与视频派发。受本机 SQLite 单例租约约束，可随时暂停或停止。</p>
    <div class="daemon-status">
      <div><small>当前状态</small><strong>{daemonStatus?.state ?? "未知"}</strong></div>
      <div><small>心跳</small><strong>{daemonAgeLabel(daemonStatus?.heartbeat_age_seconds)} 前</strong></div>
      <div><small>托管进程</small><strong>{daemonStatus?.managed_pid ?? "—"}</strong></div>
      <div><small>最近错误</small><strong>{daemonStatus?.last_error ?? "无"}</strong></div>
    </div>
    <div class="daemon-actions">
      <button type="button" class="vs-btn primary" onclick={() => controlDaemon("start")} disabled={!connected || !!daemonBusy || daemonStatus?.running}>{daemonBusy === "start" ? "启动中…" : "启动 24h 运行时"}</button>
      <button type="button" class="vs-btn" onclick={() => controlDaemon("pause")} disabled={!connected || !!daemonBusy || !daemonStatus?.running}>{daemonBusy === "pause" ? "…" : "暂停"}</button>
      <button type="button" class="vs-btn" onclick={() => controlDaemon("resume")} disabled={!connected || !!daemonBusy || daemonStatus?.state !== "paused"}>{daemonBusy === "resume" ? "…" : "恢复"}</button>
      <button type="button" class="vs-btn" onclick={() => controlDaemon("stop")} disabled={!connected || !!daemonBusy || daemonStatus?.state === "stopped"}>{daemonBusy === "stop" ? "…" : "停止"}</button>
      <button type="button" class="vs-btn" onclick={() => controlDaemon("once")} disabled={!connected || !!daemonBusy || daemonStatus?.running}>{daemonBusy === "once" ? "执行中…" : "只跑一轮"}</button>
    </div>
    {#if daemonMessage}<p class="feedback-message" role="status">{daemonMessage}</p>{/if}
    <p class="vs-disclaimer">默认不开启 GPU 派发；模型推理需本地已配置。运行时使用确定性 allowlist 例行任务，不自动批准代码、不自动发布。所有生命周期操作写入 data/autonomy/control-log.jsonl 可审计。</p>
  </section>

  <section class="panel pipeline-panel" id="pipeline">
    <div class="panel-head">
      <div><small>ONE-CLICK PIPELINE / 创作流水线</small><h2>一键创作流水线</h2></div>
      <span class="tag">可复现配方</span>
    </div>
    <p class="panel-intro">选择一个经过验证的本地配方，Muse 会在后台运行并生成可下载交付包；进度实时刷新，产物仍需人工审片。</p>
    <div class="pipeline-form">
      <label for="pipeline-recipe">创作配方</label>
      <select id="pipeline-recipe" bind:value={selectedRecipe}>
        {#each pipelineRecipes as recipe (recipe.id)}
          <option value={recipe.id} disabled={!recipe.available}>{recipe.label}{recipe.available ? "" : "（暂不可用）"}</option>
        {:else}
          <option value="">加载中或不可用</option>
        {/each}
      </select>
      {#if pipelineRecipes.find((item) => item.id === selectedRecipe)}
        <small>{pipelineRecipes.find((item) => item.id === selectedRecipe)?.description ?? pipelineRecipes.find((item) => item.id === selectedRecipe)?.reason}</small>
      {/if}
      <div class="inspiration-actions">
        <small>单任务最长 30 分钟 · 输出位于 data/prometheus</small>
        <button type="button" class="vs-btn primary" onclick={submitPipeline} disabled={!connected || pipelineBusy || !selectedRecipe || pipelineRecipes.find((item) => item.id === selectedRecipe)?.available === false}>{pipelineBusy ? "提交中…" : "运行配方"}</button>
      </div>
    </div>
    {#if pipelineMessage}<p class="feedback-message" role="status">{pipelineMessage}</p>{/if}
    <div class="worker-heading"><b>流水线任务</b><span>{pipelineJobs.length} 条</span></div>
    {#if pipelineJobs.length}
      <div class="feedback-list">
        {#each pipelineJobs.slice(0, 8) as job (job.job_id)}
          <div class="pipeline-job">
            <span class="job-status job-{job.status}">{job.status === "succeeded" ? "已交付" : job.status === "failed" ? "失败" : job.status === "running" ? "运行中" : "排队"}</span>
            <span><b>{job.recipe_label}</b><small>{job.progress} · {relativeTime(job.created_at)}</small>
              {#if job.error}<small class="job-error">{job.error}</small>{/if}
              {#if job.status === "succeeded" && job.result?.bundle}<small>交付包：{String((job.result.bundle as { path?: string })?.path ?? "已生成")}</small>{/if}
            </span>
          </div>
        {/each}
      </div>
    {:else}
      <div class="empty-state compact">尚无流水线任务。选择一个配方开始。</div>
    {/if}
  </section>
</section>
