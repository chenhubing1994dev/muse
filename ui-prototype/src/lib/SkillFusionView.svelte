<script lang="ts">
  import { onMount } from "svelte";
  import type { ApiClient, FusionRecord } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;

  let fusionSourceUrl = "";
  let fusionFile: File | null = null;
  let fusionBusy = false;
  let fusionMessage = "";
  let fusionResult: FusionRecord | null = null;
  let fusionJobs: FusionRecord[] = [];

  async function loadFusionJobs(): Promise<void> {
    if (!client) return;
    try { fusionJobs = (await client.fusionJobs(20)).jobs; } catch { /* retain the last local snapshot */ }
  }

  function selectFusionFile(event: Event): void {
    const input = event.currentTarget as HTMLInputElement;
    const selected = input.files?.[0] ?? null;
    if (selected && (selected.size < 1 || selected.size > 8 * 1024 * 1024 || !selected.name.toLowerCase().endsWith(".zip"))) {
      fusionFile = null;
      input.value = "";
      fusionMessage = "只接受不超过 8 MiB 的 ZIP 源码压缩包。";
      return;
    }
    fusionFile = selected;
    fusionMessage = selected ? `已选择 ${selected.name} · ${(selected.size / 1024 / 1024).toFixed(2)} MiB` : "";
  }

  async function submitFusion(): Promise<void> {
    if (!client || fusionBusy) return;
    const sourceUrl = fusionSourceUrl.trim();
    if (Boolean(sourceUrl) === Boolean(fusionFile)) {
      fusionMessage = "请只提供一个 GitHub/GitLab 地址，或选择一个 ZIP 压缩包。";
      return;
    }
    fusionBusy = true;
    fusionMessage = "正在安全检查源码并提取可复用能力…";
    try {
      let response: { api_version: 1; fusion: FusionRecord };
      if (fusionFile) {
        const bytes = new Uint8Array(await fusionFile.arrayBuffer());
        let binary = "";
        for (let offset = 0; offset < bytes.length; offset += 0x8000) {
          binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
        }
        response = await client.submitFusion({
          archive_base64: btoa(binary), file_name: fusionFile.name,
        });
      } else {
        response = await client.submitFusion({ source_url: sourceUrl });
      }
      fusionResult = response.fusion;
      fusionMessage = fusionResult.duplicate
        ? "检测到相同源码，已载入既有融合记录。"
        : `分析完成并已自动接入候选能力图：检查 ${fusionResult.analysis.file_count} 个文件，识别 ${fusionResult.analysis.capabilities.length} 项候选能力。`;
      await loadFusionJobs();
    } catch (error) {
      fusionMessage = error instanceof Error ? error.message : "融合分析失败，请检查来源后重试。";
    } finally {
      fusionBusy = false;
    }
  }

  async function approveFusion(): Promise<void> {
    if (!client || !fusionResult || fusionBusy || fusionResult.status !== "integrated_unverified") return;
    fusionBusy = true;
    fusionMessage = "正在将已审阅的能力关系写入 Muse 能力图…";
    try {
      const response = await client.approveFusion(fusionResult.fusion_id);
      fusionResult = response.fusion;
      fusionMessage = "已记录人工审阅；外部代码仍保持未验证，尚未获准执行。";
      await loadFusionJobs();
    } catch (error) {
      fusionMessage = error instanceof Error ? error.message : "能力入库失败。";
    } finally {
      fusionBusy = false;
    }
  }

  async function rollbackFusion(): Promise<void> {
    if (!client || !fusionResult || fusionBusy || !["integrated_unverified", "approved_unverified"].includes(fusionResult.status)) return;
    fusionBusy = true;
    fusionMessage = "正在停用这次融合写入的候选能力…";
    try {
      const response = await client.rollbackFusion(fusionResult.fusion_id);
      fusionResult = response.fusion;
      fusionMessage = "已回滚：相关能力已标记为 disabled，原始压缩包和审计记录保留。";
      await loadFusionJobs();
    } catch (error) {
      fusionMessage = error instanceof Error ? error.message : "融合回滚失败。";
    } finally {
      fusionBusy = false;
    }
  }

  onMount(() => {
    void loadFusionJobs();
  });
</script>

<header class="view-head">
  <div>
    <h1>万象<em>超融合</em></h1>
    <p>提交一个源码地址或 ZIP。Muse 会拆解项目、识别能力，并寻找与现有技能和工作流的连接点。</p>
  </div>
  <div class="view-head-meta"><span class="chip is-live">本地分析 · 不执行外部代码</span></div>
</header>

<div class="fusion-grid">
  <section class="card fusion-source-card">
    <div class="card-h">
      <div><h2>一键<em>接入源代码</em></h2><p>支持 GitHub 仓库地址、GitHub/GitLab ZIP 和本地 ZIP。</p></div>
      <span class="chip is-quiet">单次提交</span>
    </div>
    <label class="fusion-field">
      <span>源码网址</span>
      <input class="fusion-input" type="url" bind:value={fusionSourceUrl} placeholder="https://github.com/owner/repository" disabled={fusionBusy || !!fusionFile} />
    </label>
    <div class="fusion-orbit"><span></span>或</div>
    <label class="fusion-field">
      <span>上传源码压缩包</span>
      <input class="fusion-input fusion-file" type="file" accept=".zip,application/zip,application/x-zip-compressed" onchange={selectFusionFile} disabled={fusionBusy || !!fusionSourceUrl.trim()} />
      <small>ZIP · 最大 8 MiB；压缩展开后最多 32 MiB、300 个文件</small>
    </label>
    {#if fusionFile}
      <div class="fusion-selected"><b>{fusionFile.name}</b><span>{(fusionFile.size / 1024 / 1024).toFixed(2)} MiB</span><button type="button" class="fusion-clear" onclick={() => { fusionFile = null; fusionMessage = ""; }}>移除</button></div>
    {/if}
    <button type="button" class="feedback-submit fusion-submit" onclick={submitFusion} disabled={!connected || fusionBusy || (!fusionSourceUrl.trim() && !fusionFile)}>
      {fusionBusy ? "正在融合分析…" : "启动一键超融合"}
    </button>
    {#if fusionMessage}<p class="fusion-message" role="status">{fusionMessage}</p>{/if}
    <p class="fusion-note">安全边界：只做静态读取，不安装依赖、不运行脚本、不启动未知服务。来源许可证及信任状态未确认前，不会激活外部代码。</p>
  </section>

  <section class="card fusion-result-card">
    <div class="card-h"><div><h2>能力<em>融合图谱</em></h2><p>显示新项目能为 Muse 带来什么，以及可以连接哪些现有能力。</p></div></div>
    {#if fusionResult}
      <div class="fusion-result-head">
        <span class="chip {fusionResult.status === "approved_unverified" ? "is-stale" : fusionResult.status === "rolled_back" ? "is-quiet" : "is-live"}">{fusionResult.status === "integrated_unverified" ? "已自动接入候选图" : fusionResult.status === "approved_unverified" ? "已审阅 · 未激活" : fusionResult.status === "rolled_back" ? "已回滚" : "无候选能力"}</span>
        <b>{fusionResult.source.label}</b>
        <small>SHA-256 · {fusionResult.source.sha256.slice(0, 20)}…</small>
      </div>
      <div class="fusion-metrics">
        <div><b>{fusionResult.analysis.file_count}</b><small>检查文件</small></div>
        <div><b>{fusionResult.analysis.capabilities.length}</b><small>候选能力</small></div>
        <div><b>{fusionResult.analysis.integration_edges.length}</b><small>连接建议</small></div>
      </div>
      <div class="fusion-capabilities">
        {#each fusionResult.analysis.capabilities as capability (capability.id)}
          <article class="fusion-capability">
            <div><b>{capability.name}</b><span>{capability.domain}</span></div>
            <p>{capability.description}</p>
            <small>匹配信号：{capability.signals.join(" · ")}</small>
          </article>
        {:else}
          <div class="empty"><b>未识别到明确能力</b><span>项目已安全读取，但当前规则没有足够信号形成能力候选。</span></div>
        {/each}
      </div>
      {#if fusionResult.analysis.integration_edges.length}
        <div class="worker-heading"><b>跨技能连接建议</b><span>{fusionResult.analysis.integration_edges.length} 条</span></div>
        <div class="feedback-list">
          {#each fusionResult.analysis.integration_edges as edge, index (index)}
            <div class="artifact-row"><span><b>{edge.from.replace("external:", "新能力 · ")}</b><small>连接到 {edge.to.replace("muse:", "Muse · ")}</small></span><span class="chip is-quiet">{edge.relationship === "overlap" ? "能力重叠" : "领域关联"}</span></div>
          {/each}
        </div>
      {:else}
        <p class="side-copy">暂未找到足够强的现有能力匹配；候选仍可进入人工审阅。</p>
      {/if}
      <div class="fusion-safety">
        <b>安全与验证状态</b>
        <span>源码已检查 · 未执行代码 · 未安装依赖 · 许可证：{fusionResult.analysis.license_status}</span>
      </div>
      {#if fusionResult.status === "integrated_unverified"}
        <p class="fusion-note">候选能力及跨技能关系已自动写入 Muse 能力图；仍为 unverified，不能被 Commander 调度或执行。</p>
        <button type="button" class="vs-btn" onclick={approveFusion} disabled={fusionBusy}>标记为已审阅</button>
        <button type="button" class="vs-btn" onclick={rollbackFusion} disabled={fusionBusy}>回滚本次融合</button>
      {:else if fusionResult.status === "approved_unverified"}
        <p class="fusion-note">已记录人工审阅，但代码和依赖仍未执行；通过独立测试及信任审查前，不能进入可调度状态。</p>
        <button type="button" class="vs-btn" onclick={rollbackFusion} disabled={fusionBusy}>回滚本次融合</button>
      {:else if fusionResult.status === "rolled_back"}
        <p class="fusion-note">本次融合已回滚；相关候选能力均已停用，原始源码压缩包和审计记录仍保留。</p>
      {:else}
        <p class="fusion-note">没有识别到可安全注册的候选能力；源码和分析报告仍保留供复核。</p>
      {/if}
    {:else}
      <div class="empty fusion-empty"><b>等待第一个融合项目</b><span>提交一个源码仓库或 ZIP，Muse 会生成能力清单和跨技能连接建议。</span></div>
    {/if}
  </section>
</div>

<section class="card fusion-history">
  <div class="card-h"><div><h2>融合<em>记录</em></h2><p>已分析的来源及其入库状态。</p></div><button type="button" class="vs-btn" onclick={loadFusionJobs}>刷新</button></div>
  {#if fusionJobs.length}
    <div class="feedback-list">
      {#each fusionJobs as job (job.fusion_id)}
        <button type="button" class="fusion-history-row" onclick={() => { fusionResult = job; fusionMessage = ""; }}>
          <span><b>{job.source.label}</b><small>{job.analysis.file_count} 个文件 · {job.analysis.capabilities.length} 项能力 · {job.fusion_id.slice(0, 8)}</small></span>
          <span class="chip is-quiet">{job.status === "integrated_unverified" ? "已自动入图" : job.status === "approved_unverified" ? "已审阅" : job.status === "rolled_back" ? "已回滚" : job.status === "analyzed_no_capabilities" ? "无候选" : "候选记录"}</span>
        </button>
      {/each}
    </div>
  {:else}
    <p class="side-copy">尚无融合记录。</p>
  {/if}
</section>

<style>
  .fusion-grid {
    display: grid;
    grid-template-columns: minmax(260px, .82fr) minmax(0, 1.18fr);
    gap: 14px;
    align-items: start;
  }

  .fusion-source-card,
  .fusion-result-card,
  .fusion-history {
    min-width: 0;
  }

  .fusion-field {
    display: grid;
    gap: 7px;
    margin: 16px 0;
    color: var(--ivory-2);
    font-size: 12px;
  }

  .fusion-field > span {
    color: var(--gold-hi);
    font-weight: 650;
  }

  .fusion-input {
    width: 100%;
    min-width: 0;
    box-sizing: border-box;
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    background: var(--ink-2);
    color: var(--ivory);
    padding: 11px 12px;
    font: 12px var(--font-ui);
  }

  .fusion-input:focus-visible,
  .fusion-clear:focus-visible,
  .fusion-history-row:focus-visible {
    outline: 2px solid var(--cyan);
    outline-offset: 2px;
  }

  .fusion-file {
    padding: 10px;
  }

  .fusion-field small,
  .fusion-note,
  .fusion-result-head small,
  .fusion-capability small {
    color: var(--muted);
    font-size: 10px;
    line-height: 1.6;
  }

  .fusion-orbit {
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--muted);
    font-size: 10px;
  }

  .fusion-orbit::before,
  .fusion-orbit::after {
    content: "";
    height: 1px;
    flex: 1;
    background: var(--hair);
  }

  .fusion-orbit span {
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: var(--jade);
    box-shadow: 0 0 12px var(--jade);
  }

  .fusion-selected,
  .fusion-result-head,
  .fusion-safety {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 9px;
    padding: 10px;
    margin: 12px 0;
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    background: var(--ink-2);
  }

  .fusion-selected b,
  .fusion-result-head b {
    min-width: 0;
    overflow-wrap: anywhere;
    color: var(--ivory);
    font-size: 11px;
  }

  .fusion-selected span {
    color: var(--muted);
    font: 10px var(--font-data);
  }

  .fusion-clear {
    margin-left: auto;
    border: 0;
    background: transparent;
    color: var(--cyan);
    cursor: pointer;
    font-size: 11px;
  }

  .fusion-submit {
    width: 100%;
    margin-top: 12px;
    min-height: 42px;
  }

  .fusion-submit:disabled {
    opacity: .45;
    cursor: not-allowed;
  }

  .fusion-message {
    color: var(--jade);
    font-size: 11px;
    line-height: 1.6;
    overflow-wrap: anywhere;
  }

  .fusion-note {
    display: block;
    margin: 12px 0 0;
  }

  .fusion-result-head {
    align-items: flex-start;
    flex-direction: column;
  }

  .fusion-result-head small {
    font-family: var(--font-data);
    overflow-wrap: anywhere;
  }

  .fusion-metrics {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    margin: 14px 0;
  }

  .fusion-metrics > div {
    padding: 12px;
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    background: var(--ink-2);
  }

  .fusion-metrics b,
  .fusion-metrics small {
    display: block;
  }

  .fusion-metrics b {
    color: var(--gold-hi);
    font: 600 22px var(--font-data);
  }

  .fusion-metrics small {
    margin-top: 4px;
    color: var(--muted);
    font-size: 10px;
  }

  .fusion-capabilities {
    display: grid;
    gap: 8px;
    max-height: 300px;
    overflow: auto;
  }

  .fusion-capability {
    padding: 12px;
    border: 1px solid var(--hair);
    border-left: 2px solid var(--jade);
    border-radius: var(--r-sm);
    background: var(--panel-2);
  }

  .fusion-capability > div {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
  }

  .fusion-capability b {
    color: var(--ivory);
    font-size: 12px;
  }

  .fusion-capability > div span {
    color: var(--cyan);
    font: 10px var(--font-data);
  }

  .fusion-capability p {
    margin: 6px 0;
    color: var(--ivory-2);
    font-size: 11px;
    line-height: 1.55;
  }

  .fusion-capability small {
    display: block;
    overflow-wrap: anywhere;
  }

  .fusion-safety {
    align-items: flex-start;
    flex-direction: column;
    border-color: var(--gold-dim);
  }

  .fusion-safety b {
    color: var(--gold-hi);
    font-size: 11px;
  }

  .fusion-safety span {
    color: var(--ivory-2);
    font-size: 10px;
    line-height: 1.6;
  }

  .fusion-empty {
    min-height: 220px;
  }

  .fusion-history {
    margin-top: 14px;
  }

  .fusion-history-row {
    display: flex;
    width: 100%;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 4px;
    border: 0;
    border-bottom: 1px solid var(--hair-soft);
    background: transparent;
    color: inherit;
    text-align: left;
    cursor: pointer;
  }

  .fusion-history-row > span:first-child {
    display: grid;
    min-width: 0;
    gap: 4px;
  }

  .fusion-history-row b {
    color: var(--ivory);
    font-size: 11px;
    overflow-wrap: anywhere;
  }

  .fusion-history-row small {
    color: var(--muted);
    font-size: 10px;
  }

  @media (max-width: 900px) {
    .fusion-grid {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (max-width: 520px) {
    .fusion-metrics b {
      font-size: 18px;
    }

    .fusion-history-row {
      align-items: flex-start;
      flex-direction: column;
    }
  }
</style>
