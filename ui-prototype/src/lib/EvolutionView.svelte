<script lang="ts">
  import QualityExperienceView from "./QualityExperienceView.svelte";
  import { relativeTime } from "./appFormatters";
  import type {
    ApiClient,
    AutoresearchExperimentItem,
    FeedbackRecord,
    ImprovementDetail,
    ImprovementProposal,
    ProductRecord,
    SelfImprovementStatus,
  } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let autoresearchExperiments: AutoresearchExperimentItem[] = [];
  export let selfImprovementStatus: SelfImprovementStatus | null = null;
  export let feedbackRows: FeedbackRecord[] = [];
  export let proposals: ImprovementProposal[] = [];
  export let onRefresh: () => Promise<void> = async () => {};

  let selectedProposal: ImprovementDetail | null = null;
  let proposalBusy = false;
  let feedbackCategory = "usability";
  let feedbackTag = "workflow_gap";
  let feedbackSeverity = "3";
  let feedbackBusy = false;
  let feedbackMessage = "";
  let radarBusy = false;
  let radarMessage = "";

  async function submitFeedback(): Promise<void> {
    if (!client || feedbackBusy) return;
    feedbackBusy = true;
    feedbackMessage = "";
    try {
      await client.submitFeedback({
        category: feedbackCategory,
        tag: feedbackTag,
        severity: Number(feedbackSeverity),
      });
      feedbackMessage = "反馈已记录。达到触发条件后，能力雷达会生成改进提案。";
      await onRefresh();
    } catch (error) {
      feedbackMessage = error instanceof Error ? error.message : "反馈提交失败";
    } finally {
      feedbackBusy = false;
    }
  }

  async function runRadarScan(): Promise<void> {
    if (!client || radarBusy) return;
    radarBusy = true;
    radarMessage = "";
    try {
      const result = await client.runRadarScan();
      const trendLabels = { improving: "改善", worsening: "恶化", stable: "持平", insufficient_data: "样本不足" } as const;
      const trendText = trendLabels[result.trend.direction] + (result.trend.delta === null ? "" : `（变化 ${result.trend.delta > 0 ? "+" : ""}${result.trend.delta}）`);
      radarMessage = "扫描完成：发现 " + result.signals_seen.length + " 类信号，新建 " + result.created.length + " 项，已有 " + result.existing.length + " 项；跨窗口趋势：" + trendText + `（${result.trend.lookback_hours} 小时窗口）。所有提案仍需人工审批。`;
      await onRefresh();
    } catch (error) {
      radarMessage = error instanceof Error ? error.message : "能力扫描失败";
    } finally {
      radarBusy = false;
    }
  }

  async function openProposal(id: string): Promise<void> {
    if (!client || proposalBusy) return;
    proposalBusy = true;
    try {
      const result = await client.improvementDetail(id);
      selectedProposal = result.proposal;
    } catch (error) {
      radarMessage = error instanceof Error ? error.message : "无法读取提案详情";
    } finally {
      proposalBusy = false;
    }
  }
</script>

<header class="view-head">
  <div>
    <h1>进化<em>回路</em></h1>
    <p>反馈只记录 allowlist 标签与严重度，不采集自由文本；能力雷达生成的提案必须人工批准，界面不会自动改码或自动发布。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{proposals.length} 提案</span>
    <span class={`chip ${selfImprovementStatus?.automatic_code_changes ? "is-stale" : "is-live"}`}>{selfImprovementStatus?.automatic_code_changes ? "自动改码已启用" : "自动改码关闭"}</span>
  </div>
</header>

<QualityExperienceView {products} experiments={autoresearchExperiments} {client} {connected} onRefresh={onRefresh} />

<div class="cols-2">
  <section class="card" id="feedback">
    <div class="card-h">
      <div><h2>反馈 · <em>自我改进</em></h2><p>只记录预设分类标签和严重程度，不收集聊天原文或自由文本。</p></div>
      <span class="chip is-quiet">人工输入</span>
    </div>
    {#if selfImprovementStatus}
      <div class="stats is-spaced" aria-label="自我进化状态">
        <div class="stat"><small>待研究</small><b>{selfImprovementStatus.pending_research}</b></div>
        <div class="stat"><small>待人工审查</small><b class="is-gold">{selfImprovementStatus.pending_human_review}</b></div>
        <div class="stat"><small>已批待执行</small><b>{selfImprovementStatus.approved_waiting_execution}</b></div>
        <div class="stat"><small>拒绝 / 回滚</small><b class="is-dim">{selfImprovementStatus.proposal_counts.rejected + selfImprovementStatus.proposal_counts.rolled_back}</b></div>
      </div>
      <div class="kv">
        <div class="kv-row"><span>Evolution Cycle</span><b>{selfImprovementStatus.cycle_state === "progress" ? "运行中 / 可恢复" : selfImprovementStatus.cycle_state === "started" ? "已启动 / 可恢复" : selfImprovementStatus.cycle_state === "completed" ? "最近周期已完成" : selfImprovementStatus.cycle_state === "failed" ? "最近周期失败" : selfImprovementStatus.cycle_state === "cancelled" ? "最近周期已取消" : "尚未运行"}</b></div>
        <div class="kv-row"><span>下一步</span><b>{selfImprovementStatus.next_action}</b></div>
        <div class="kv-row"><span>主题检查点</span><b class={selfImprovementStatus.topic_checkpoint_saved ? "is-live" : "is-dim"}>{selfImprovementStatus.topic_checkpoint_saved ? "已保存" : "待保存"}</b></div>
        <div class="kv-row"><span>安全门</span><b class={selfImprovementStatus.approval_required ? "is-live" : "is-warn"}>{selfImprovementStatus.approval_required ? "需要人工批准" : "未启用批准"}</b></div>
      </div>
    {/if}
    <div class="feedback-form">
      <label>反馈类别
        <select bind:value={feedbackCategory} class="select">
          <option value="reliability">可靠性</option>
          <option value="accuracy">准确性</option>
          <option value="usability">易用性</option>
          <option value="capability">能力缺口</option>
          <option value="performance">性能</option>
        </select>
      </label>
      <label>问题标签
        <select bind:value={feedbackTag} class="select">
          <option value="workflow_gap">流程缺口</option>
          <option value="repeated_manual_fix">重复手工修正</option>
          <option value="repeated_retry">重复重试</option>
          <option value="missing_tool">缺少工具</option>
          <option value="incorrect_result">结果不准确</option>
          <option value="slow_response">响应缓慢</option>
          <option value="hard_to_use">操作困难</option>
        </select>
      </label>
      <label>严重程度
        <select bind:value={feedbackSeverity} class="select">
          <option value="1">1 · 轻微</option>
          <option value="2">2</option>
          <option value="3">3 · 一般</option>
          <option value="4">4</option>
          <option value="5">5 · 严重</option>
        </select>
      </label>
      <button type="button" class="btn is-primary" onclick={submitFeedback} disabled={feedbackBusy || !connected}>
        {feedbackBusy ? "正在提交…" : "记录反馈"}
      </button>
    </div>
    {#if feedbackMessage}
      <p class="feedback-message" role="status">{feedbackMessage}</p>
    {/if}
    <div class="sect is-spaced"><b>最近反馈</b><span>{feedbackRows.length} 条</span></div>
    {#if feedbackRows.length}
      <div class="rows">
        {#each feedbackRows.slice(0, 6) as item, index}
          <div class="row" data-feedback-index={index}>
            <span><b>{item.tag}</b><small>{item.category} · {relativeTime(item.created_at)}</small></span>
            <span class="row-meta">严重度 {item.severity}/5</span>
          </div>
        {/each}
      </div>
    {:else}
      <div class="empty"><b>还没有用户反馈</b><span>提交一条反馈即可启动学习回路。</span></div>
    {/if}
  </section>

  <section class="card">
    <div class="card-h">
      <div><h2>改进<em>提案</em></h2><p>能力雷达扫描现有反馈与运行信号，生成待人工审批的改进候选。</p></div>
      <button type="button" class="btn is-sm" onclick={runRadarScan} disabled={radarBusy || !connected}>{radarBusy ? "扫描中…" : "扫描改进机会"}</button>
    </div>
    {#if radarMessage}<p class="feedback-message" role="status">{radarMessage}</p>{/if}
    {#if proposals.length}
      <div class="rows">
        {#each proposals.slice(0, 6) as proposal (proposal.id)}
          <button type="button" class="row proposal-row" onclick={() => openProposal(proposal.id)} disabled={proposalBusy}>
            <span><b>{proposal.title}</b><small>{proposal.status} · 更新于 {relativeTime(proposal.updated_at)} · 查看详情</small></span>
            <span class="row-meta">P{proposal.priority}</span>
          </button>
        {/each}
      </div>
      {#if selectedProposal}
        <article class="proposal-detail">
          <div class="card-h"><div><h2>提案详情 · {selectedProposal.status}</h2></div><button type="button" class="btn is-sm" onclick={() => selectedProposal = null}>收起</button></div>
          <h3>{selectedProposal.title}</h3>
          <p>{selectedProposal.problem}</p>
          <p><b>研究假设：</b>{selectedProposal.hypothesis}</p>
          <p><b>预期影响：</b>{selectedProposal.impact} · 置信度 {selectedProposal.confidence === null ? "—" : Math.round(selectedProposal.confidence * 100) + "%"}</p>
          <b>验收标准</b>
          <ul>{#each selectedProposal.acceptance_criteria as criterion}<li>{criterion}</li>{/each}</ul>
          <p><b>回滚方案：</b>{selectedProposal.rollback_plan}</p>
          <b>研究来源 · {selectedProposal.sources.length}</b>
          {#if selectedProposal.sources.length}
            <ul>{#each selectedProposal.sources as source}<li><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> · {source.license_status} / {source.security_status}</li>{/each}</ul>
          {:else}<p>尚无已登记研究来源。</p>{/if}
          <small>审批仍由人工完成；详情页不会自动批准或执行提案。</small>
        </article>
      {/if}
    {:else}
      <div class="empty"><b>尚无改进提案</b><span>反馈达到触发条件后可运行能力雷达生成。</span></div>
    {/if}
  </section>
</div>

<style>
  .feedback-form {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    align-items: end;
    margin: 14px 0;
  }

  .feedback-form label {
    display: grid;
    gap: 6px;
    font-size: 10.5px;
    color: var(--muted);
  }

  .feedback-message {
    font-size: 11px;
    color: var(--jade);
    margin: 8px 0;
  }

  .proposal-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
    align-items: baseline;
    width: 100%;
    text-align: left;
    padding: 10px 0;
    border: 0;
    border-bottom: 1px solid var(--hair-soft);
    background: none;
    cursor: pointer;
  }

  .proposal-row:hover b {
    color: var(--gold-hi);
  }

  .proposal-detail {
    margin-top: 12px;
    padding: 14px;
    border: 1px solid var(--hair);
    border-radius: var(--r-md);
    background: #0a0d14;
  }

  .proposal-detail h3 {
    font: 600 14px var(--font-display);
    color: var(--ivory);
    margin: 0 0 8px;
  }

  .proposal-detail p,
  .proposal-detail li {
    font-size: 11px;
    line-height: 1.7;
    color: var(--ivory-2);
  }

  .proposal-detail ul {
    padding-left: 16px;
    list-style: disc;
    margin: 6px 0;
  }

  @media (max-width: 780px) {
    .feedback-form {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
