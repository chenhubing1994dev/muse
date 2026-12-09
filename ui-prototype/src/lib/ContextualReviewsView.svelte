<script lang="ts">
  import { onDestroy } from "svelte";
  import type {
    ApiClient,
    ContextualInquiryReviewResult,
    ContextualInquiryReviewSummary,
  } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let refreshBusy = false;
  export let contextualReviewTickets: ContextualInquiryReviewSummary[] = [];
  export let onRefresh: () => Promise<void> = async () => {};

  let selectedContextualReviewId: string | null = null;
  let contextualReviewResult: ContextualInquiryReviewResult | null = null;
  let contextualReviewBusy = false;
  let contextualReviewMessage = "";

  function closeContextualInquiryReview(): void {
    selectedContextualReviewId = null;
    contextualReviewResult = null;
    contextualReviewMessage = "";
    contextualReviewBusy = false;
  }

  onDestroy(() => {
    closeContextualInquiryReview();
  });

  $: if (selectedContextualReviewId && !contextualReviewTickets.some((item) => item.task_id === selectedContextualReviewId)) {
    closeContextualInquiryReview();
  }

  async function openContextualInquiryReview(taskId: string): Promise<void> {
    if (!client || !/^[0-9a-f]{32}$/.test(taskId) || contextualReviewBusy) return;
    if (selectedContextualReviewId === taskId) {
      closeContextualInquiryReview();
      return;
    }
    selectedContextualReviewId = taskId;
    contextualReviewResult = null;
    contextualReviewMessage = "";
    contextualReviewBusy = true;
    try {
      const response = await client.contextualInquiryReviewResult(taskId);
      if (selectedContextualReviewId === taskId) contextualReviewResult = response.review;
    } catch (error) {
      if (selectedContextualReviewId === taskId) {
        contextualReviewMessage = error instanceof Error ? error.message : "无法读取加密审查结果";
      }
    } finally {
      if (selectedContextualReviewId === taskId) contextualReviewBusy = false;
    }
  }
</script>

<header class="view-head">
  <div>
    <h1>加密个案<em>人工复核</em></h1>
    <p>只读取已完成 review-only 审查的密文结果。打开时才在内存中解密显示；此处不会批准任务、写入长期知识库或执行实验。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{contextualReviewTickets.length} 项待复核</span>
  </div>
</header>

<section class="card">
  <div class="card-h">
    <div><h2>待人工复核<em>队列</em></h2><p>列表仅显示任务编号和时间，不显示用户目标或个案原文。</p></div>
    <button class="btn is-sm" type="button" onclick={onRefresh} disabled={!connected || refreshBusy}>刷新列表</button>
  </div>
  {#if contextualReviewTickets.length === 0}
    <div class="empty"><b>暂无可复核的加密结果</b><span>只有经过独立 review-only 授权、专用 Worker 审查并完成密文提交的任务才会出现在这里。</span></div>
  {:else}
    <div class="rows">
      {#each contextualReviewTickets as ticket (ticket.task_id)}
        <div class="row">
          <span>
            <b>个案 · {ticket.task_id.slice(0, 8)}</b>
            <small>创建 {ticket.created_at || "时间未知"} · 更新 {ticket.updated_at || "时间未知"}</small>
          </span>
          <button
            class="btn is-sm"
            type="button"
            onclick={() => openContextualInquiryReview(ticket.task_id)}
            disabled={contextualReviewBusy}
          >{selectedContextualReviewId === ticket.task_id ? "收起结果" : "读取加密结果"}</button>
        </div>
      {/each}
    </div>
  {/if}
</section>

{#if selectedContextualReviewId}
  <section class="card">
    <div class="card-h">
      <div><h2>审查结果<em>· {selectedContextualReviewId.slice(0, 8)}</em></h2><p>结果只在当前页面内存中展示；关闭或切换页面会清除展示状态。</p></div>
      <button class="btn is-sm" type="button" onclick={closeContextualInquiryReview}>清除显示</button>
    </div>
    {#if contextualReviewBusy}
      <div class="empty"><b>正在读取 DPAPI 加密结果…</b><span>读取过程不会修改任务状态。</span></div>
    {:else if contextualReviewMessage}
      <div class="notice is-bad" role="status">{contextualReviewMessage}</div>
    {:else if contextualReviewResult}
      <article class="proposal-detail">
        <h3>审查摘要</h3>
        <p>{contextualReviewResult.summary}</p>
        <small>结果版本 {contextualReviewResult.schema_version} · 个案编号 {contextualReviewResult.inquiry_id}</small>
      </article>
      <div class="rows">
        {#each contextualReviewResult.findings as finding (finding.finding_id)}
          <article class="proposal-detail">
            <div class="card-h">
              <h3>{finding.statement}</h3>
              <span class="chip is-quiet">
                {finding.assessment === "support_candidate" ? "支持线索候选" : finding.assessment === "counter_candidate" ? "反向线索候选" : "尚未解决"}
              </span>
            </div>
            <p>{finding.rationale}</p>
            <small>观察引用 {finding.observation_refs.length} 项 · 假设引用 {finding.hypothesis_refs.length} 项</small>
          </article>
        {/each}
      </div>
      <article class="proposal-detail">
        <h3>仍待查明</h3>
        {#if contextualReviewResult.unknowns.length}
          <ul>{#each contextualReviewResult.unknowns as item}<li>{item}</li>{/each}</ul>
        {:else}
          <p>本轮没有新增未知项；仍需人工核对来源与引用。</p>
        {/if}
        <small>候选判断不等于事实裁决。此页面没有批准、证据定案或知识入库操作。</small>
      </article>
    {/if}
  </section>
{/if}

<style>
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
</style>
