<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import PlanPreviewPanel from "./PlanPreviewPanel.svelte";
  import type { ApiClient, CommanderAdapterRow, CommanderApproval, CommanderStatusResponse, VideoGenerationTelemetry } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let apiBaseUrl = "";
  export let apiToken = "";

  $: _conn = (typeof window !== "undefined" ? (window as unknown as { __MUSE_LOCAL_CONNECTION__?: { baseUrl?: string; token?: string } }).__MUSE_LOCAL_CONNECTION__ : undefined);
  $: _dagBaseUrl = (apiBaseUrl || _conn?.baseUrl || "").replace(/\/$/, "");
  $: _dagToken = apiToken || _conn?.token || "";
  let dagDrawerOpen = false;
  let bridgedDagPlan: { plan_id: string; steps: Array<{ key: string; skill: string; resource: "cpu" | "io" | "network" | "gpu"; depends_on?: string[] }> } | null = null;

  $: liveGpuState = ((): "free" | "busy" | "unknown" | null => {
    if (!videoTelemetry) return null;
    if (!videoTelemetry.comfyui?.online) return "unknown";
    const freeGib = videoTelemetry.gpu?.vram_free_gib;
    if (typeof freeGib === "number") return freeGib >= 6 ? "free" : "busy";
    return "unknown";
  })();

  function inferResourceFromRole(role: string, title: string): "cpu" | "io" | "network" | "gpu" {
    const low = `${role} ${title}`.toLowerCase();
    if (/gpu|wan|render|video|comfy|渲染|视频|封面/.test(low)) return "gpu";
    if (/fetch|web|research|search|publish|social|网络|检索|发布/.test(low)) return "network";
    if (/tts|audio|file|zip|pack|memory|archive|音频|语音|打包|归档|记忆/.test(low)) return "io";
    return "cpu";
  }

  function sendPlanToDagPreview(): void {
    if (plannedSteps.length === 0) return;
    bridgedDagPlan = {
      plan_id: `commander-${Date.now().toString(36)}`,
      steps: plannedSteps.map((s) => ({
        key: s.step_key,
        skill: s.role || s.step_key,
        resource: inferResourceFromRole(s.role, s.title),
        ...(s.depends_on?.length ? { depends_on: s.depends_on } : {}),
      })),
    };
    dagDrawerOpen = true;
    message = `已将 ${plannedSteps.length} 个 Super Agent 步骤送入 DAG 波次预演（只读）。`;
  }

  let status: CommanderStatusResponse["status"] | null = null;
  let approvals: CommanderApproval[] = [];
  let adapters: CommanderAdapterRow[] = [];
  let videoTelemetry: VideoGenerationTelemetry | null = null;
  let superOverview: Awaited<ReturnType<ApiClient["commanderSuperAgentOverview"]>>["overview"] | null = null;
  let dispatchKind: "research_gap_scan" | "commerce_reconcile" | "improvement_audit" | "publish_draft_prep" = "research_gap_scan";
  let dispatchObjective = "";
  let planGoal = "";
  let plannedSteps: Array<{ step_key: string; title: string; role: string; risk_tier: string; needs_approval: boolean; depends_on: string[] }> = [];
  let planHighestRisk = "";
  let lifecycleTaskId = "";
  let lifecycleAction: "pause" | "resume" | "cancel" | "retry" | "verify_experience" = "pause";
  let lifecycleReason = "";
  let reworkPlanId = "";
  let reworkSceneId = "scene_core";
  let reworkReason = "";
  let reworkShotSource: "pil" | "comfyui" | "auto" = "pil";
  let operator = "user:owner";
  let killReason = "";
  let killArmed = false;
  let approvalRiskFilter: "all" | "high" | "medium" | "low" = "all";
  let approvalQuery = "";
  interface PulseAction {
    id: string;
    severity: "warning" | "attention" | "info";
    label: string;
    summary: string;
    command: string;
    ui_action: "scroll_approvals" | "open_dag" | "copy_cmd" | "refresh" | string;
  }

  interface HostPulse {
    grade: "healthy" | "attention" | "warning";
    score?: number;
    probe: {
      platform: string;
      arch: string;
      python: string;
      tools: Record<string, boolean>;
      services: { qwen4_8081?: boolean; qwen4_8080: boolean; qwen4_online?: boolean; comfyui_8188: boolean };
    };
    disk: { free_gb: number; total_gb: number };
    tasks: { available: boolean; total?: number; waiting_approval?: number };
    memory: { available: boolean; active_count?: number; pending_count?: number };
    sql_engine?: {
      active_engine: string;
      turso_available?: boolean;
      mvcc_concurrent_writes?: boolean;
      wal_cache_entries?: number;
      stats?: { turso_opens?: number; sqlite3_opens?: number; wal_cache_hits?: number };
    };
    tips: string[];
    actions?: PulseAction[];
  }
  let hostPulse: HostPulse | null = null;

  async function fetchHostProbe(): Promise<void> {
    if (!_dagBaseUrl) return;
    try {
      const headers: Record<string, string> = _dagToken ? { Authorization: `Bearer ${_dagToken}` } : {};
      const res = await fetch(`${_dagBaseUrl}/api/v1/system/pulse`, { headers });
      if (!res.ok) return;
      const data = await res.json();
      if (data?.ok && data.probe) hostPulse = data;
    } catch {
      // Best-effort pulse; keep UI clean if unreachable.
    }
  }

  async function runPulseAction(act: PulseAction): Promise<void> {
    if (act.ui_action === "open_dag") {
      dagDrawerOpen = true;
      message = `已打开 DAG 波次预演（${act.label}）。`;
      return;
    }
    if (act.ui_action === "scroll_approvals") {
      approvalRiskFilter = "all";
      approvalQuery = "";
      document.getElementById("commander-approvals")?.scrollIntoView({ behavior: document.documentElement.classList.contains("xj-sw-webkit") ? "auto" : "smooth", block: "start" });
      message = `已定位至审批中心：${act.summary}`;
      return;
    }
    if (act.ui_action === "refresh") {
      await fetchHostProbe();
      message = "已刷新系统健康脉搏。";
      return;
    }
    try {
      await navigator.clipboard?.writeText(act.command);
      message = `已复制命令：${act.command}`;
    } catch {
      message = `推荐命令：${act.command}`;
    }
  }

  async function copyPulseBriefing(): Promise<void> {
    if (!hostPulse) return;
    const hp = hostPulse.probe;
    const qwen = hp.services.qwen4_8081 ? "在线(:8081)" : hp.services.qwen4_8080 ? "在线(旧:8080)" : "离线";
    const comfy = hp.services.comfyui_8188 ? "在线" : "离线";
    const scoreText = typeof hostPulse.score === "number" ? ` · 就绪 ${hostPulse.score}/100` : "";
    const toolsLine = Object.entries(hp.tools).map(([k, ok]) => `${k} ${ok ? "✅" : "❌"}`).join(" / ");
    const lines = [
      `## 璇玑 系统作战简报（${hostPulse.grade}${scoreText}）`,
      `- **主机环境**：${hp.platform} ${hp.arch} · Python ${hp.python} · 磁盘可用 ${hostPulse.disk.free_gb}/${hostPulse.disk.total_gb} GB`,
      `- **工具链**：${toolsLine}`,
      `- **本地服务**：Qwen4 ${qwen} · ComfyUI(:8188) ${comfy}`,
      ...(hostPulse.sql_engine
        ? [`- **SQL 引擎**：${hostPulse.sql_engine.active_engine}${hostPulse.sql_engine.mvcc_concurrent_writes ? " (MVCC)" : " (WAL)"} · 缓存库 ${hostPulse.sql_engine.wal_cache_entries ?? 0} / 命中 ${hostPulse.sql_engine.stats?.wal_cache_hits ?? 0}`]
        : []),
    ];
    if (hostPulse.actions?.length) {
      lines.push("", "### 推荐下一步");
      for (const act of hostPulse.actions) {
        lines.push(`- **${act.label}**：${act.summary}（\`${act.command}\`）`);
      }
    }
    const md = lines.join("\n");
    try {
      await navigator.clipboard?.writeText(md);
      message = "已复制 Markdown 系统作战简报到剪贴板。";
    } catch {
      message = "当前浏览器环境无法访问剪贴板，请使用 CLI：muse pulse --markdown";
    }
  }

  $: filteredApprovals = approvals.filter((item) => {
    if (approvalRiskFilter !== "all" && (item.risk ?? "low") !== approvalRiskFilter) return false;
    const q = approvalQuery.trim().toLowerCase();
    if (!q) return true;
    const hay = `${item.title ?? ""} ${item.goal ?? ""} ${(item.risk_reasons ?? []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });

  $: liveAdapterCount = adapters.filter((row) => row.state === "LIVE_CONNECTED").length;
  const REWORK_REASONS = ["口型/字幕错位", "画面闪烁重绘", "配色/光影微调", "节奏/时长调整"];

  $: vramUsedPct = ((): number | null => {
    const free = videoTelemetry?.gpu?.vram_free_gib;
    const total = videoTelemetry?.gpu?.vram_total_gib;
    if (typeof free !== "number" || typeof total !== "number" || total <= 0) return null;
    return Math.min(100, Math.max(0, Math.round(((total - free) / total) * 100)));
  })();
  let busy = false;
  let message = "";
  let error = "";
  let timer: ReturnType<typeof setInterval> | null = null;

  const riskLabel = (risk?: string | null) => ({ high: "高风险", medium: "中风险", low: "低风险" }[risk ?? ""] ?? "未分级");
  const stateLabel = (state: string) => ({
    LIVE_CONNECTED: "已实连", CONTRACT_ONLY: "仅契约", SKIPPED_ENV: "本机缺环境", UNCONNECTED: "未接入",
  }[state] ?? state);

  async function refresh(): Promise<void> {
    if (!client || !connected) return;
    try {
      const [s, a, d, vt, so] = await Promise.all([
        client.commanderStatus(),
        client.commanderApprovals(),
        client.commanderAdapters(),
        client.commanderVideoTelemetry().catch(() => null),
        client.commanderSuperAgentOverview().catch(() => null),
      ]);
      status = s.status;
      approvals = a.approvals;
      adapters = d.adapters;
      if (so?.overview) superOverview = so.overview;
      void fetchHostProbe();
      if (vt?.telemetry) {
        videoTelemetry = vt.telemetry;
        if (!reworkPlanId && vt.telemetry.video_runs?.length > 0) {
          reworkPlanId = vt.telemetry.video_runs[0].plan_id;
        }
      }
      error = "";
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }

  async function submitSuperAgentTask(): Promise<void> {
    if (!client || busy) return;
    busy = true; message = ""; error = "";
    try {
      const res = await client.commanderSuperAgentDispatch({
        task_kind: dispatchKind,
        objective: dispatchObjective.trim(),
        requested_by: operator.trim(),
      });
      const d = res.dispatch;
      message = `SuperAgent 任务已入队璇玑统帅：${d.task_id}（状态：${d.status} · 审批：${d.approval_status}）`;
      dispatchObjective = "";
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
      await refresh();
    }
  }

  async function runSuperAgentPlan(): Promise<void> {
    if (!client || busy || !planGoal.trim()) return;
    busy = true; message = ""; error = "";
    try {
      const res = await client.commanderSuperAgentPlan({
        goal: planGoal.trim(),
        requested_by: operator.trim(),
      });
      plannedSteps = res.plan.steps;
      planHighestRisk = res.plan.highest_risk_tier;
      message = `已生成只读执行计划（${res.plan.step_count} 步 · 最高风险 ${res.plan.highest_risk_tier} · 未自动执行）`;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  async function runSuperAgentLifecycle(): Promise<void> {
    if (!client || busy || !lifecycleTaskId.trim()) return;
    busy = true; message = ""; error = "";
    try {
      const res = await client.commanderSuperAgentLifecycle({
        action: lifecycleAction,
        task_id: lifecycleTaskId.trim(),
        actor: operator.trim(),
        reason: lifecycleReason.trim(),
      });
      message = `生命周期操作 ${res.lifecycle.action} 完成：${res.lifecycle.task_id} -> ${res.lifecycle.status}`;
      lifecycleReason = "";
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
      await refresh();
    }
  }

  async function submitVideoRework(): Promise<void> {
    if (!client || busy) return;
    busy = true; message = ""; error = "";
    try {
      const res = await client.commanderVideoRework({
        plan_id: reworkPlanId.trim(),
        scene_id: reworkSceneId.trim(),
        revision_reason: reworkReason.trim(),
        shot_source: reworkShotSource,
        approved_by: operator.trim(),
      });
      message = res.rework.ok
        ? `单镜头返工已完成：${res.rework.rework_plan_id ?? reworkPlanId}`
        : `单镜头返工未通过（原片已无损保留）`;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
      await refresh();
    }
  }

  async function approve(item: CommanderApproval): Promise<void> {
    if (!client || busy) return;
    if (!window.confirm(`确认批准「${item.title}」？\n风险：${riskLabel(item.risk)}\n原因：${(item.risk_reasons ?? []).join("、") || "无"}`)) return;
    busy = true; message = ""; error = "";
    try { await client.commanderApprove(item.task_id, operator.trim()); message = `已批准：${item.title}`; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; await refresh(); }
  }

  async function reject(item: CommanderApproval): Promise<void> {
    if (!client || busy) return;
    busy = true; message = ""; error = "";
    try { await client.commanderCancel(item.task_id, operator.trim(), "rejected in control panel"); message = `已拒绝并取消：${item.title}`; }
    catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; await refresh(); }
  }

  async function kill(): Promise<void> {
    if (!client || busy) return;
    if (!killArmed) { killArmed = true; message = "再次点击「确认紧急停止」才会执行。"; return; }
    busy = true; error = "";
    try {
      const out = await client.commanderKill(operator.trim(), killReason.trim() || "控制台紧急停止");
      const cancelled = Array.isArray((out.result as { cancelled?: unknown[] }).cancelled) ? (out.result as { cancelled: unknown[] }).cancelled.length : 0;
      message = `紧急停止已生效：所有派发路径阻断，已取消 ${cancelled} 张未启动票据。复位只能在本机命令行执行 reset-kill。`;
    } catch (e) { error = e instanceof Error ? e.message : String(e); }
    finally { busy = false; killArmed = false; await refresh(); }
  }

  onMount(() => { refresh(); timer = setInterval(() => { if (!document.hidden) void refresh(); }, 5000); });
  onDestroy(() => { if (timer) clearInterval(timer); });
  $: if (connected && client) refresh();
</script>

<section class="commander-panel" id="commander" aria-label="璇玑 Commander 统帅控制">
  <div class="card-h">
    <div>
      <h2>统帅<em>控制台</em></h2>
      <p>唯一调度中心：高风险步骤在此人工审批；紧急停止会同时阻断 Commander、Ruflo 多智能体派发与自治运行时。</p>
    </div>
    <div class="header-right">
      {#if connected}
        <button type="button" class="refresh-mini" on:click={refresh} disabled={busy} title="立即刷新控制台状态" aria-label="刷新控制台状态">↻ 刷新</button>
      {/if}
      <span class="chip" class:is-quiet={status?.safety.mode === "running"}>{status ? (status.safety.mode === "running" ? "运行中" : status.safety.mode === "killed" ? "已紧急停止" : "已暂停") : "未知"}</span>
    </div>
  </div>

  {#if !connected}
    <p class="memory-empty">本地控制 API 尚未连接。</p>
  {:else}
    {#if hostPulse}
      {@const hp = hostPulse.probe}
      {@const qwenOn = Boolean(hp.services.qwen4_online ?? hp.services.qwen4_8081 ?? hp.services.qwen4_8080)}
      <div class="pulse-card" aria-label="系统健康脉搏">
        <div class="probe-strip">
          <span class="probe-pill grade-{hostPulse.grade}">{hostPulse.grade === "healthy" ? "健康" : hostPulse.grade === "warning" ? "告警" : "留意"}{typeof hostPulse.score === "number" ? ` · ${hostPulse.score}` : ""}</span>
          <span class="probe-pill">{hp.platform} {hp.arch} · Py {hp.python}</span>
          <span class="probe-pill" class:ok={hostPulse.disk.free_gb >= 10} class:miss={hostPulse.disk.free_gb < 10}>磁盘 {hostPulse.disk.free_gb}/{hostPulse.disk.total_gb} GB</span>
          {#each Object.entries(hp.tools) as [name, ok]}
            <span class="probe-pill" class:ok class:miss={!ok}>{name}</span>
          {/each}
          <span class="probe-pill" class:ok={qwenOn} class:standby={!qwenOn}>{qwenOn ? (hp.services.qwen4_8081 ? "Qwen4 :8081 在线" : "Qwen4 :8080 在线") : "Qwen4 按需启用"}</span>
          <span class="probe-pill" class:ok={hp.services.comfyui_8188} class:standby={!hp.services.comfyui_8188}>{hp.services.comfyui_8188 ? "ComfyUI 在线" : "ComfyUI 按需启用"}</span>
          {#if hostPulse.tasks.available}
            <span class="probe-pill" class:ok={(hostPulse.tasks.waiting_approval ?? 0) === 0}>待审批 {hostPulse.tasks.waiting_approval ?? 0}/{hostPulse.tasks.total ?? 0}</span>
          {/if}
          {#if hostPulse.memory.available}
            <span class="probe-pill" class:ok={(hostPulse.memory.pending_count ?? 0) === 0}>记忆 {hostPulse.memory.active_count ?? 0} / 待审 {hostPulse.memory.pending_count ?? 0}</span>
          {/if}
          {#if hostPulse.sql_engine}
            {@const se = hostPulse.sql_engine}
            <span
              class="probe-pill ok"
              title={`WAL 缓存库 ${se.wal_cache_entries ?? 0} · 缓存命中 ${se.stats?.wal_cache_hits ?? 0}`}
            >SQL {se.active_engine}{se.mvcc_concurrent_writes ? " · MVCC" : " · WAL"}</span>
          {/if}
          <span class="pulse-mini-tools">
            <button type="button" class="pulse-mini-btn" on:click={fetchHostProbe} title="刷新系统健康脉搏">刷新</button>
            <button type="button" class="pulse-mini-btn" on:click={copyPulseBriefing} title="复制 Markdown 系统作战简报">复制简报</button>
          </span>
        </div>
        {#if hostPulse.actions && hostPulse.actions.length > 0}
          <div class="pulse-actions" role="group" aria-label="推荐下一步动作">
            {#each hostPulse.actions as act (act.id)}
              <button
                type="button"
                class="pulse-action-chip sev-{act.severity}"
                title={`${act.summary}
命令: ${act.command}`}
                on:click={() => runPulseAction(act)}
              >
                {act.label}
              </button>
            {/each}
          </div>
        {:else if hostPulse.tips.length > 0}
          <ul class="pulse-tips">
            {#each hostPulse.tips as tip}
              <li>{tip}</li>
            {/each}
          </ul>
        {/if}
      </div>
    {/if}

    <label class="commander-operator">操作人身份 <input bind:value={operator} maxlength="70" aria-label="操作人身份（user: 或 human: 开头）" /></label>

    <div class="memory-grid">
      {#each Object.entries(status?.tasks ?? {}) as [k, v]}
        <div><small>{k}</small><b>{v}</b></div>
      {/each}
      <div><small>完成凭证链</small><b>{status ? (status.receipts.ok ? `完整 · ${status.receipts.count ?? 0}` : "已被篡改") : "—"}</b></div>
      <div>
        <small>待独立签名审查</small>
        <b>
          {#if (status?.pending_signed_reviews?.count ?? 0) > 0}
            <a href={status?.pending_signed_reviews?.review_desk_href ?? "/review-desk.html"}>
              {status?.pending_signed_reviews?.count} 张待签 →
            </a>
          {:else}
            0
          {/if}
        </b>
      </div>
    </div>

    <div class="section-h">
      <h3 id="commander-approvals">待人工审批（{filteredApprovals.length}/{approvals.length}）</h3>
      {#if approvals.length > 0}
        <div class="approval-filters" role="tablist" aria-label="按风险筛选">
          {#each [["all", "全部"], ["high", "高"], ["medium", "中"], ["low", "低"]] as [key, label]}
            <button
              type="button"
              class="rf-chip"
              class:active={approvalRiskFilter === key}
              on:click={() => (approvalRiskFilter = key as "all" | "high" | "medium" | "low")}
            >{label}</button>
          {/each}
          <input
            type="search"
            class="rf-search"
            placeholder="筛选标题/原因…"
            bind:value={approvalQuery}
            aria-label="搜索待审批票据"
          />
        </div>
      {/if}
    </div>
    {#if approvals.length === 0}
      <p class="memory-empty">当前没有等待审批的票据。</p>
    {:else if filteredApprovals.length === 0}
      <p class="memory-empty">没有符合当前筛选条件的待审批票据。</p>
    {:else}
      <ul class="commander-approvals">
        {#each filteredApprovals as item (item.task_id)}
          <li>
            <div><b>{item.title}</b> <span class="chip">{riskLabel(item.risk)}</span></div>
            <small>{item.goal ?? ""} · {(item.risk_reasons ?? []).join("、")}</small>
            <div class="commander-actions">
              <button type="button" disabled={busy} on:click={() => approve(item)}>批准</button>
              <button type="button" disabled={busy} on:click={() => reject(item)}>拒绝</button>
            </div>
          </li>
        {/each}
      </ul>
    {/if}

    <h3>适配器四态 <small class="adapter-count">已实连 {liveAdapterCount} / {adapters.length}</small></h3>
    <div class="memory-grid">
      {#each adapters as row (row.adapter)}
        <div title={row.detail}><small>{row.framework}</small><b>{stateLabel(row.state)}</b></div>
      {/each}
    </div>

    {#if superOverview}
      <h3>Super Agent 全局总控</h3>
      <div class="memory-grid">
        <div><small>Research Wiki</small><b>{superOverview.research_wiki.claims_count} 结论 · {superOverview.research_wiki.knowledge_gaps_count} 缺口 · {superOverview.research_wiki.contested_claims_count} 反证</b></div>
        <div><small>Autoresearch 进化</small><b>{superOverview.autoresearch.total_experiments} 实验 · {superOverview.autoresearch.promoted_count} 已晋升</b></div>
        <div><small>PhilosophyStore</small><b>{superOverview.philosophy_store.experiences_count} 经验</b></div>
        <div><small>商业归因流水</small><b>{superOverview.commerce.attributed_video_count} 视频 · {superOverview.commerce.attributed_leads_count} 线索 · 已到账 {superOverview.commerce.settled_net_minor}</b></div>
      </div>
      <div class="commander-rework">
        <select bind:value={dispatchKind} aria-label="SuperAgent 任务类型">
          <option value="research_gap_scan">只读 · 扫描知识缺口 (low)</option>
          <option value="commerce_reconcile">只读 · 核对商业账本 (low)</option>
          <option value="improvement_audit">中风险 · 改进审计 (需人工审批)</option>
          <option value="publish_draft_prep">高风险 · 发布草稿准备 (需人工审批)</option>
        </select>
        <input bind:value={dispatchObjective} maxlength="300" placeholder="输入 SuperAgent 任务目标（经璇玑统帅统一调度）" aria-label="SuperAgent 任务目标" />
        <button type="button" disabled={busy || !dispatchObjective.trim()} on:click={submitSuperAgentTask}>派发受控任务</button>
      </div>
      <div class="commander-rework">
        <input bind:value={planGoal} maxlength="500" placeholder="输入目标生成只读执行计划（规划与执行分离 · L0-L4 风险分级）" aria-label="SuperAgent 规划目标" />
        <button type="button" disabled={busy || !planGoal.trim()} on:click={runSuperAgentPlan}>生成只读计划</button>
      </div>
      {#if plannedSteps.length > 0}
        <div class="dag-bridge-bar">
          <span>已生成 {plannedSteps.length} 步计划（最高风险 {planHighestRisk}）</span>
          <button type="button" class="dag-bridge-btn" on:click={sendPlanToDagPreview}>→ 送入 DAG 波次预演</button>
        </div>
        <ul class="commander-approvals">
          {#each plannedSteps as step (step.step_key)}
            <li>
              <b>[{step.risk_tier}] {step.title}</b> ({step.role})
              <small>依赖：{step.depends_on.length ? step.depends_on.join(", ") : "无"} · {step.needs_approval ? "需人工审批" : "允许受控执行"} · 最高风险 {planHighestRisk}</small>
            </li>
          {/each}
        </ul>
      {/if}
      <div class="commander-rework">
        <input bind:value={lifecycleTaskId} maxlength="64" placeholder="任务编号 task_id" aria-label="生命周期目标任务编号" />
        <select bind:value={lifecycleAction} aria-label="生命周期操作">
          <option value="pause">暂停 (pause)</option>
          <option value="resume">恢复 (resume)</option>
          <option value="cancel">取消 (cancel)</option>
          <option value="retry">重试 (retry)</option>
          <option value="verify_experience">验证并回写经验</option>
        </select>
        <input bind:value={lifecycleReason} maxlength="300" placeholder="操作说明（可选）" aria-label="生命周期操作说明" />
        <button type="button" disabled={busy || !lifecycleTaskId.trim()} on:click={runSuperAgentLifecycle}>执行生命周期控制</button>
      </div>
    {/if}

    {#if videoTelemetry}
      <h3>Wan 2.1 分级遥测与单镜头局部返工</h3>
      <div class="memory-grid">
        <div>
          <small>ComfyUI :8188</small>
          <b>{videoTelemetry.comfyui.online ? "在线" : `离线 (${videoTelemetry.comfyui.blocker_code ?? "offline"})`}</b>
        </div>
        {#if videoTelemetry.gpu}
          <div>
            <small>{videoTelemetry.gpu.gpu_model ?? "本机 GPU"}</small>
            <b>可用 {videoTelemetry.gpu.vram_free_gib ?? "—"} / {videoTelemetry.gpu.vram_total_gib ?? "—"} GiB · 推荐 {videoTelemetry.gpu.recommended_tier ?? "S4"}</b>
            {#if vramUsedPct !== null}
              <div class="vram-bar" aria-label="显存占用 {vramUsedPct}%">
                <span class="vram-fill" class:high={vramUsedPct >= 85} style="width:{vramUsedPct}%"></span>
              </div>
            {/if}
          </div>
        {/if}
        {#each Object.values(videoTelemetry.wan21_tiers ?? {}) as tier (tier.tier)}
          <div>
            <small>{tier.tier} · {tier.target_frames === 0 ? "fallback" : `${tier.target_frames}f`} ({tier.vae_node})</small>
            <b>{tier.hardware_verified_on_host ? "已硬件实测" : (tier.admitted ? "推荐可运行" : "显存不足")} · {tier.verification_status ?? "UNAVAILABLE"}</b>
          </div>
        {/each}
      </div>
      {#if videoTelemetry.video_runs && videoTelemetry.video_runs.length > 0}
        <div class="quick-chips" aria-label="最近视频计划">
          <span class="qc-label">最近计划：</span>
          {#each videoTelemetry.video_runs.slice(0, 4) as run (run.plan_id)}
            <button
              type="button"
              class="qc-chip"
              class:active={reworkPlanId === run.plan_id}
              on:click={() => (reworkPlanId = run.plan_id)}
            >{run.plan_id}</button>
          {/each}
        </div>
      {/if}
      <div class="quick-chips" aria-label="常用返工原因">
        <span class="qc-label">快捷原因：</span>
        {#each REWORK_REASONS as reason}
          <button
            type="button"
            class="qc-chip"
            on:click={() => (reworkReason = reason)}
          >{reason}</button>
        {/each}
      </div>
      <div class="commander-rework">
        <input bind:value={reworkPlanId} maxlength="64" placeholder="视频计划编号 (如 vid-...)" aria-label="返工视频计划编号" />
        <input bind:value={reworkSceneId} maxlength="64" placeholder="镜头编号 (如 scene_core)" aria-label="返工镜头编号" />
        <select bind:value={reworkShotSource} aria-label="镜头生成源">
          <option value="pil">PIL 确定性渲染</option>
          <option value="comfyui">ComfyUI 扩散渲染</option>
          <option value="auto">自动选择</option>
        </select>
        <input bind:value={reworkReason} maxlength="300" placeholder="返工原因（必填，原片 SHA-256 保持不变）" aria-label="单镜头返工原因" />
        <button type="button" disabled={busy || !reworkPlanId.trim() || !reworkReason.trim()} on:click={submitVideoRework}>
          提交单镜头返工
        </button>
      </div>
    {/if}

    <div class="commander-kill">
      <input bind:value={killReason} maxlength="200" placeholder="紧急停止原因（可选）" aria-label="紧急停止原因" />
      <button type="button" class="danger" disabled={busy || status?.safety.mode === "killed"} on:click={kill}>
        {killArmed ? "确认紧急停止" : "紧急停止 Kill Switch"}
      </button>
    </div>
  {/if}

  <details class="commander-dag-drawer" bind:open={dagDrawerOpen}>
    <summary>DAG 调度波次预演（只读 · 不写入队列）</summary>
    <div class="commander-dag-body">
      <PlanPreviewPanel
        baseUrl={_dagBaseUrl}
        token={_dagToken}
        externalPlan={bridgedDagPlan}
        liveGpuState={liveGpuState}
      />
    </div>
  </details>
  {#if message}<p class="commander-msg" role="status">{message}</p>{/if}
  {#if error}<p class="commander-err" role="alert">{error}</p>{/if}
</section>

<style>
  .commander-panel { min-width: 0; max-width: 100%; box-sizing: border-box; }
  .commander-operator { display: flex; flex-wrap: wrap; gap: .65rem; align-items: center; margin: .5rem 0; color: var(--ivory-dim, var(--ivory-2)); }
  .commander-panel .card-h { flex-wrap: wrap; }
  .commander-panel .card-h > div { min-width: 0; flex: 1 1 220px; }
  .commander-panel .card-h p { max-width: 100%; white-space: normal; overflow-wrap: anywhere; }
  .commander-operator input { flex: 1 1 220px; min-width: 0; }
  .commander-panel .memory-grid {    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr));
    gap: .55rem;
    margin: .65rem 0 1rem;
  }
  .commander-panel .memory-grid > div {
    min-width: 0;
    padding: .65rem .75rem;
    border: 1px solid rgba(255,255,255,.12);
    border-radius: 8px;
    background: rgba(5,15,27,.55);
  }
  .commander-panel .memory-grid small,
  .commander-panel .memory-grid b { display: block; }
  .commander-panel .memory-grid small { color: var(--muted, var(--ivory-dim)); font-size: .72rem; line-height: 1.4; }
  .commander-panel .memory-grid b { margin-top: .35rem; color: var(--ivory, var(--ivory)); font-size: .88rem; line-height: 1.45; overflow-wrap: anywhere; }
  .commander-approvals { list-style: none; padding: 0; display: grid; gap: .5rem; }
  .commander-approvals li { border: 1px solid rgba(255,255,255,.12); border-radius: 8px; padding: .6rem; }
  .commander-approvals li > small { display: block; margin-top: .35rem; color: var(--muted, var(--ivory-dim)); line-height: 1.5; }
  .commander-actions { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .55rem; }
  .commander-kill { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1rem; }
  .commander-kill input { flex: 1 1 240px; min-width: 0; }
  .commander-rework { display: flex; flex-wrap: wrap; gap: .5rem; margin: .5rem 0 1rem; }
  .commander-rework input { flex: 1 1 180px; min-width: 0; }
  .danger { background: var(--crimson); color: var(--ivory); font-weight: 700; }
  .commander-err { color: var(--crimson); }
  .commander-msg { color: var(--jade); }
  .commander-dag-drawer { margin-top: 1rem; border: 1px solid rgba(255,255,255,.12); border-radius: 10px; padding: .5rem .7rem; background: rgba(5,15,27,.38); }
  .commander-dag-drawer > summary { cursor: pointer; font-size: .86rem; font-weight: 600; color: var(--ivory, var(--ivory)); }
  .commander-dag-body { margin-top: .75rem; }
  @media (max-width: 620px) {
    .commander-operator { align-items: stretch; flex-direction: column; }    .commander-panel { width: calc(100% - 16px); }
    .commander-panel .card-h > div { flex-basis: 100%; width: 100%; }
    .commander-panel .card-h p { overflow-wrap: anywhere; }
    .commander-operator input,
    .commander-kill input { width: 100%; }
  }  .dag-bridge-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
    margin: 0.35rem 0;
    font-size: 0.8rem;
  }
  .dag-bridge-btn {
    padding: 0.25rem 0.65rem;
    border-radius: 6px;
    border: 1px solid rgba(56, 189, 248, 0.45);
    background: rgba(56, 189, 248, 0.14);
    color: var(--cyan);
    font-size: 0.76rem;
    font-weight: 600;
    cursor: pointer;
  }
  .header-right { display: flex; align-items: center; gap: 0.45rem; }
  .refresh-mini {
    padding: 0.2rem 0.55rem;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: transparent;
    color: inherit;
    font-size: 0.74rem;
    cursor: pointer;
    opacity: 0.85;
  }
  .refresh-mini:hover:not(:disabled) { opacity: 1; }
  .section-h {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }
  .approval-filters { display: flex; flex-wrap: wrap; align-items: center; gap: 0.3rem; }
  .rf-chip {
    padding: 0.14rem 0.48rem;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: transparent;
    color: inherit;
    font-size: 0.72rem;
    cursor: pointer;
    opacity: 0.78;
  }
  .rf-chip.active {
    background: rgba(59, 130, 246, 0.28);
    border-color: rgba(59, 130, 246, 0.55);
    opacity: 1;
    font-weight: 600;
  }
  .rf-search {
    padding: 0.18rem 0.48rem;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(10, 12, 18, 0.72);
    color: inherit;
    font-size: 0.74rem;
    width: 9.5rem;
  }
  .adapter-count { font-size: 0.76rem; font-weight: 400; opacity: 0.72; margin-left: 0.35rem; }
  .vram-bar {
    height: 4px;
    margin-top: 0.3rem;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.12);
    overflow: hidden;
  }
  .vram-fill {
    display: block;
    height: 100%;
    background: linear-gradient(90deg, var(--jade), var(--cyan));
    transition: width 0.25s ease;
  }
  .vram-fill.high { background: linear-gradient(90deg, var(--amber), var(--crimson)); }
  .quick-chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.35rem;
    margin: 0.35rem 0;
    font-size: 0.74rem;
  }
  .qc-label { opacity: 0.7; }
  .qc-chip {
    padding: 0.14rem 0.5rem;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.04);
    color: inherit;
    font-size: 0.72rem;
    cursor: pointer;
  }
  .qc-chip.active {
    border-color: rgba(56, 189, 248, 0.55);
    background: rgba(56, 189, 248, 0.16);
    color: var(--cyan);
  }
  .probe-strip { display: flex; flex-wrap: wrap; gap: 0.35rem; margin: 0.35rem 0 0.5rem; }
  .probe-pill {
    padding: 0.14rem 0.48rem;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    background: rgba(255, 255, 255, 0.04);
    font-size: 0.7rem;
    opacity: 0.88;
  }
  .probe-pill.ok { border-color: rgba(52, 211, 153, 0.45); color: var(--jade); }
  .probe-pill.standby { border-color: rgba(148, 163, 184, 0.3); color: var(--ivory-2); opacity: 0.85; }
  .probe-pill.miss { border-color: rgba(245, 158, 11, 0.42); color: var(--gold-hi); opacity: 0.88; }
  .pulse-card {
    margin: 0.35rem 0 0.55rem;
    padding: 0.45rem 0.65rem;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    background: rgba(255, 255, 255, 0.03);
  }
  .pulse-card .probe-strip { margin: 0; align-items: center; }
  .pulse-mini-tools { display: inline-flex; gap: 0.3rem; margin-left: auto; }
  .pulse-mini-btn {
    padding: 0.12rem 0.48rem;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.05);
    color: inherit;
    font-size: 0.68rem;
    cursor: pointer;
  }
  .pulse-mini-btn:hover { background: rgba(255, 255, 255, 0.12); }
  .probe-pill.grade-healthy { border-color: rgba(52, 211, 153, 0.55); color: var(--jade); font-weight: 600; }
  .probe-pill.grade-attention { border-color: rgba(245, 158, 11, 0.5); color: var(--gold-hi); font-weight: 600; }
  .probe-pill.grade-warning { border-color: rgba(245, 158, 11, 0.55); color: var(--gold-hi); font-weight: 600; }
  .pulse-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
    margin-top: 0.42rem;
  }
  .pulse-action-chip {
    padding: 0.2rem 0.62rem;
    border-radius: 999px;
    border: 1px solid rgba(200, 162, 74, 0.22);
    background: linear-gradient(180deg, rgba(24, 30, 44, 0.85), rgba(14, 18, 28, 0.92));
    box-shadow: inset 0 1px 0 rgba(255, 250, 236, 0.06);
    color: inherit;
    font-size: 0.72rem;
    cursor: pointer;
    transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .pulse-action-chip:hover { background: rgba(200, 162, 74, 0.12); border-color: rgba(240, 215, 155, 0.48); transform: translateY(-0.5px); }
  .pulse-action-chip:active { transform: translateY(0) scale(0.97); }
  .pulse-action-chip.sev-attention { border-color: rgba(245, 158, 11, 0.5); color: var(--gold-hi); }
  .pulse-action-chip.sev-warning { border-color: rgba(245, 158, 11, 0.55); color: var(--gold-hi); }
  .pulse-action-chip.sev-info { border-color: rgba(56, 189, 248, 0.45); color: var(--ivory-2); }
  .pulse-tips {
    margin: 0.4rem 0 0;
    padding-left: 1.05rem;
    font-size: 0.72rem;
    line-height: 1.45;
    color: rgba(253, 230, 138, 0.9);
  }

  button:focus-visible,
  input:focus-visible,
  select:focus-visible,
  a:focus-visible {
    outline: 1.5px solid var(--gold-hi);
    outline-offset: 2px;
    box-shadow: var(--glow-gold);
  }
</style>