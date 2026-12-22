<script lang="ts">
  import CelestialBaguaLab from "./CelestialBaguaLab.svelte";
  import KnowledgeStarMap from "./KnowledgeStarMap.svelte";
  import {
    runSynergyOmniflow,
    type ApiClient,
    type CelestialCatalogResponse,
    type KnowledgeGraphResponse,
    type SynergyRunReceipt,
  } from "./api";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let knowledgeGraph: KnowledgeGraphResponse | null = null;
  export let celestialCatalog: CelestialCatalogResponse | null = null;
  export let presetLowerBits = "";
  export let quickLaunchRequest: {
    id: number;
    goal: string;
    mode: "full_loop" | "video_only" | "research_only";
  } | null = null;
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onQueryGraph: (opts: { nodeType: string | null; q: string }) => Promise<void> = async () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  const SAMPLE_QUESTIONS = [
    "2026 年普通人零成本一人公司最容易赚钱的 3 个细分方向",
    "同城实体小店如何靠 AI 短视频与团购低成本引流",
    "自由职业者怎么把散单包装成可重复售卖的数字产品",
  ] as const;

  let question = "";
  let busy = false;
  let errorMsg = "";
  let latestResearch: SynergyRunReceipt | null = null;
  let reportModalText = "";
  let showReportModal = false;
  let handledQuickId = 0;

  async function viewFullReport(downloadPath: string | undefined): Promise<void> {
    if (!baseUrl || !downloadPath) return;
    errorMsg = "";
    try {
      const res = await fetch(`${baseUrl}${downloadPath}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      reportModalText = await res.text();
      showReportModal = true;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "读取完整报告失败";
    }
  }

  function cleanNodeTitle(raw: string): string {
    return raw
      .replace(/^(灵感火种|第一性原理构想|可证伪核心命题|预注册验证|全链路交付决策)[：:]\s*/g, "")
      .trim();
  }

  $: ideaCards = (() => {
    const seen = new Set<string>();
    const out: Array<{ id: string; cleanTitle: string; summary: string; kindLabel: string }> = [];
    for (const n of knowledgeGraph?.nodes ?? []) {
      const ct = cleanNodeTitle(n.title || "");
      if (!ct || seen.has(ct)) continue;
      seen.add(ct);
      const kindLabel =
        n.node_type === "idea"
          ? "商业点子"
          : n.node_type === "experiment"
            ? "验证方法"
            : "核心结论";
      out.push({
        id: n.id,
        cleanTitle: ct,
        summary: n.summary || "已存入你的私人经验大脑，随时可一键做成产品或视频。",
        kindLabel,
      });
      if (out.length >= 9) break;
    }
    return out;
  })();

  async function runOneButtonResearch(overrideQ?: string): Promise<void> {
    if (busy || !connected || !baseUrl) return;
    if (overrideQ !== undefined) question = overrideQ;
    busy = true;
    errorMsg = "";
    try {
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: question.trim(),
        mode: "research_only",
        render_video: false,
      });
      latestResearch = res.result;
      await onRefresh();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "调研执行失败";
    } finally {
      busy = false;
    }
  }

  async function saveHypothesisInspiration(payload: {
    title: string;
    content: string;
    tags: string[];
    domains: string[];
  }): Promise<void> {
    if (!client) return;
    await client.submitInspiration({
      title: payload.title,
      content: payload.content,
      tags: payload.tags,
      research_domains: payload.domains,
      allow_external_research: false,
      source: "muse_local_dashboard",
    });
    await onRefresh();
  }

  $: if (
    connected &&
    baseUrl &&
    quickLaunchRequest &&
    quickLaunchRequest.mode === "research_only" &&
    quickLaunchRequest.id !== handledQuickId
  ) {
    handledQuickId = quickLaunchRequest.id;
    void runOneButtonResearch(quickLaunchRequest.goal);
  }
</script>

<header class="view-head">
  <div>
    <h1>第 3 线 · <em>调研与知识中枢</em></h1>
    <p>一句话快速拆解商业可行性与潜在风险；所有沉淀洞察均可直接送入产品或视频工坊。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">已积累 {ideaCards.length} 个核心点子</span>
  </div>
</header>

<section class="research-line">
  <!-- 1-Button Research Bar -->
  <form
    class="r-box"
    onsubmit={(e) => {
      e.preventDefault();
      void runOneButtonResearch();
    }}
  >
    <div class="r-row">
      <input
        type="text"
        class="r-input"
        bind:value={question}
        disabled={busy}
        placeholder="输入你想打听的行业、副业或疑问（不填也行！点右边按钮会自动帮你深挖一个新蓝海方向）"
      />
      <button type="submit" class="r-cta" disabled={busy || !connected}>
        {#if busy}
          ⏳ 正在多角度推演可行性与避坑指南...
        {:else if !question.trim()}
          🔍 自动挑新蓝海方向帮我调研
        {:else}
          🔍 一键调研能不能做
        {/if}
      </button>
    </div>

    <div class="r-samples">
      <span>点一下直接查：</span>
      {#each SAMPLE_QUESTIONS as sq (sq)}
        <button type="button" class="r-chip" disabled={busy} onclick={() => runOneButtonResearch(sq)}>
          {sq}
        </button>
      {/each}
    </div>
  </form>

  {#if errorMsg}
    <div class="r-err" role="alert">{errorMsg}</div>
  {/if}

  <!-- Plain-Chinese 4-Point Conclusion Card -->
  {#if latestResearch}
    {@const ps = latestResearch.stages.cognition.plain_summary}
    <div class="verdict-card">
      <div class="vc-head">
        <div>
          <span class="vc-badge">✓ 大白话调研结论已生成</span>
          <h2>课题：{latestResearch.goal}</h2>
        </div>
        <div class="vc-actions">
          <button
            type="button"
            class="r-cta sm"
            onclick={() => onLaunchOneClick(latestResearch?.goal ?? "", "full_loop")}
          >
            ⚡ 直接按这个方向一键造产品
          </button>
          <button
            type="button"
            class="r-sec-btn"
            onclick={() => onLaunchOneClick(latestResearch?.goal ?? "", "video_only")}
          >
            🎬 直接按这个方向一键做视频
          </button>
          <button
            type="button"
            class="r-sec-btn"
            onclick={() => viewFullReport(latestResearch?.stages.cognition.artifact_download_path)}
          >
            📄 查看完整调研报告原文
          </button>
        </div>
      </div>

      <div class="vc-grid">
        <div class="vc-item">
          <b>1. 值不值得做？</b>
          <p>{ps?.verdict_zh ?? latestResearch.stages.cognition.falsifiable_thesis}</p>
        </div>
        <div class="vc-item">
          <b>2. 谁会花钱买单？</b>
          <p>{ps?.who_pays_zh ?? `核心受众：${latestResearch.target_buyer}`}</p>
        </div>
        <div class="vc-item">
          <b>3. 今天第一步怎么干？</b>
          <p>{ps?.first_step_zh ?? "点击右上角【直接一键造产品】，先把第一版工具和卖货文案发出去验证反馈。"}</p>
        </div>
        <div class="vc-item warn">
          <b>4. 最容易踩的坑（避坑提醒）</b>
          <p>{ps?.pitfall_zh ?? "不要花几周准备完美物料，用现成轻工具先服务好前10个真实用户。"}</p>
        </div>
      </div>
    </div>
  {/if}

  <!-- Actionable Idea Cards from Knowledge Graph -->
  <div class="brain-section">
    <div class="brain-head">
      <h2>💡 我的点子与经验大脑（以前查过、做过的好方向都在这，点一下直接变作品）</h2>
    </div>

    {#if ideaCards.length > 0}
      <div class="idea-grid">
        {#each ideaCards as item (item.id)}
          <div class="idea-card">
            <span class="idea-tag">{item.kindLabel}</span>
            <h3>{item.cleanTitle}</h3>
            <p>{item.summary}</p>
            <div class="idea-btns">
              <button
                type="button"
                class="ib-gold"
                onclick={() => onLaunchOneClick(item.cleanTitle, "full_loop")}
              >
                ⚡ 一键做成产品
              </button>
              <button
                type="button"
                class="ib-sec"
                onclick={() => onLaunchOneClick(item.cleanTitle, "video_only")}
              >
                🎬 一键做成视频
              </button>
            </div>
          </div>
        {/each}
      </div>
    {:else}
      <div class="empty-brain">
        还没有积累历史点子。点上方金色按钮查一次行业，或者去「造物」做一套产品，这里就会自动帮你把经验存起来！
      </div>
    {/if}
  </div>

  <!-- Optional Visual Graph & Inspiration Compass -->
  <details class="graph-fold">
    <summary>展开知识星图与跨界灵感罗盘</summary>
    <div class="graph-fold-body">
      <KnowledgeStarMap
        {client}
        {connected}
        graph={knowledgeGraph}
        {onQueryGraph}
      />

      <CelestialBaguaLab
        {client}
        {connected}
        celestial={celestialCatalog}
        {presetLowerBits}
        onSaveHypothesisInspiration={saveHypothesisInspiration}
      />
    </div>
  </details>

  {#if showReportModal}
    <div
      class="rep-backdrop"
      role="presentation"
      onclick={(e) => {
        if (e.target === e.currentTarget) showReportModal = false;
      }}
    >
      <dialog open class="rep-dialog">
        <div class="rep-head">
          <b>完整深度研究报告</b>
          <button type="button" class="r-sec-btn" onclick={() => (showReportModal = false)}>关闭</button>
        </div>
        <pre class="rep-pre">{reportModalText}</pre>
      </dialog>
    </div>
  {/if}
</section>

<style>
  .research-line {
    display: grid;
    gap: 16px;
  }

  .r-box {
    padding: 20px;
    border-radius: 14px;
    border: 1px solid rgba(218, 176, 84, 0.48);
    background: linear-gradient(165deg, rgba(20, 25, 38, 0.96), rgba(10, 13, 20, 0.98));
    display: grid;
    gap: 12px;
  }

  .r-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
  }

  .r-input {
    min-height: 52px;
    padding: 0 15px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.92);
    color: var(--ivory, #efebe0);
    font-size: 15px;
  }

  .r-cta {
    min-height: 52px;
    padding: 0 24px;
    border-radius: 10px;
    border: 1px solid rgba(242, 203, 116, 0.9);
    background: linear-gradient(135deg, #ecc265, #c7912e);
    color: #140f05;
    font-size: 15px;
    font-weight: 800;
    cursor: pointer;
    white-space: nowrap;
  }

  .r-cta.sm {
    min-height: 40px;
    padding: 0 16px;
    font-size: 13px;
  }

  .r-sec-btn {
    min-height: 40px;
    padding: 0 15px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }

  .r-samples {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--muted, #8d95a3);
  }

  .r-chip {
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    cursor: pointer;
  }

  .r-err {
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(220, 120, 90, 0.14);
    border: 1px solid rgba(220, 120, 90, 0.4);
    color: #f4b7b0;
  }

  .verdict-card {
    padding: 20px;
    border-radius: 14px;
    border: 1px solid rgba(69, 196, 158, 0.45);
    background: var(--panel, #10131c);
    display: grid;
    gap: 16px;
  }

  .vc-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
  }

  .vc-badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 999px;
    background: rgba(69, 196, 158, 0.18);
    color: var(--jade, #4fb79a);
    font-size: 12px;
    font-weight: 700;
  }

  .vc-head h2 {
    margin: 6px 0 0;
    font-size: 19px;
  }

  .vc-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .vc-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .vc-item {
    padding: 14px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: rgba(9, 12, 18, 0.92);
  }

  .vc-item.warn {
    border-color: rgba(224, 178, 82, 0.4);
  }

  .vc-item b {
    display: block;
    margin-bottom: 6px;
    color: var(--gold-hi, #f0d79b);
    font-size: 14px;
  }

  .vc-item p {
    margin: 0;
    font-size: 13.5px;
    line-height: 1.55;
    color: var(--ivory-2, #cfc9bc);
  }

  .brain-section {
    padding: 18px;
    border-radius: 14px;
    border: 1px solid var(--hair, #212734);
    background: rgba(11, 15, 23, 0.88);
    display: grid;
    gap: 14px;
  }

  .brain-head h2 {
    margin: 0;
    font-size: 16px;
    color: var(--ivory, #efebe0);
  }

  .idea-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .idea-card {
    padding: 14px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .idea-tag {
    align-self: flex-start;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(218, 176, 84, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-size: 11.5px;
    font-weight: 700;
  }

  .idea-card h3 {
    margin: 0;
    font-size: 14.5px;
    line-height: 1.4;
  }

  .idea-card p {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.5;
    color: var(--muted, #8d95a3);
    flex: 1;
  }

  .idea-btns {
    display: flex;
    gap: 6px;
    padding-top: 6px;
  }

  .ib-gold {
    flex: 1;
    padding: 7px 10px;
    border-radius: 7px;
    border: 1px solid rgba(224, 178, 82, 0.7);
    background: rgba(224, 178, 82, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }

  .ib-sec {
    flex: 1;
    padding: 7px 10px;
    border-radius: 7px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    cursor: pointer;
  }

  .empty-brain {
    padding: 24px;
    text-align: center;
    color: var(--muted, #8d95a3);
    font-size: 13.5px;
  }

  .graph-fold {
    border: 1px solid var(--hair-soft, #171c26);
    border-radius: 12px;
    padding: 12px 16px;
    background: rgba(10, 14, 22, 0.8);
  }

  .graph-fold summary {
    cursor: pointer;
    font-size: 13.5px;
    color: var(--ivory-2, #cfc9bc);
    font-weight: 600;
  }

  .graph-fold-body {
    margin-top: 14px;
    display: grid;
    gap: 16px;
  }

  .rep-backdrop {
    position: fixed;
    inset: 0;
    z-index: 940;
    background: rgba(4, 6, 11, 0.82);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }

  .rep-dialog {
    margin: 0;
    width: min(920px, 94vw);
    max-height: 86vh;
    border: 1px solid rgba(218, 176, 84, 0.5);
    border-radius: 12px;
    background: var(--ink-2, #0b0e16);
    color: var(--ivory, #efebe0);
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .rep-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .rep-pre {
    margin: 0;
    padding: 16px 18px;
    background: linear-gradient(180deg, rgba(10, 13, 20, 0.96), rgba(7, 10, 16, 0.98));
    border: 1px solid rgba(200, 162, 74, 0.14);
    border-radius: 10px;
    box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.36);
    overflow: auto;
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 13.5px;
    line-height: 1.72;
    color: var(--ivory-2, #cfc9bc);
  }

  @media (max-width: 900px) {
    .r-row,
    .vc-grid,
    .idea-grid {
      grid-template-columns: 1fr;
    }
  }

  .r-input:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }
</style>
