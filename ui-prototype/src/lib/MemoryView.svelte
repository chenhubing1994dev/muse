<script lang="ts">
  import MemPalacePanel from "./MemPalacePanel.svelte";
  import { relativeTime } from "./appFormatters";
  import type {
    ApiClient,
    ArtifactRecord,
    InspirationRecord,
    MemPalaceStatusResponse,
  } from "./api";

  export let client: ApiClient | null = null;
  export let connected = false;
  export let mempalaceStatus: MemPalaceStatusResponse | null = null;
  export let inspirations: InspirationRecord[] = [];
  export let artifacts: ArtifactRecord[] = [];
  export let pairingCode = "";
  export let lanUrls: string[] = [];
  export let onRefresh: () => Promise<void> = async () => {};

  let inspirationContent = "";
  let inspirationTags = "";
  let inspirationDomains = "";
  let allowExternalResearch = false;
  let inspirationBusy = false;
  let evolvingInspirationId = "";
  let inspirationMessage = "";
  let downloadMessage = "";
  let copiedPairCode = false;

  async function copyPairingCode(): Promise<void> {
    if (!pairingCode || typeof navigator === "undefined" || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(pairingCode);
      copiedPairCode = true;
      setTimeout(() => { copiedPairCode = false; }, 1800);
    } catch {
      copiedPairCode = false;
    }
  }

  async function submitInspiration(): Promise<void> {
    if (!client || inspirationBusy || !inspirationContent.trim()) return;
    inspirationBusy = true;
    inspirationMessage = "";
    try {
      await client.submitInspiration({
        content: inspirationContent.trim(),
        allow_external_research: allowExternalResearch,
        tags: inspirationTags.split(/[，,]/).map((item) => item.trim()).filter(Boolean).slice(0, 12),
        research_domains: inspirationDomains.split(/[，,]/).map((item) => item.trim()).filter(Boolean).slice(0, 12),
        source: "muse_local_dashboard",
      });
      inspirationMessage = allowExternalResearch
        ? "灵感已保存，并进入 璇玑 自主研究候选池。联网检索只会在你明确勾选后使用这段内容。"
        : "灵感已保存到本地历史。默认不联网检索，也不会把内容发送给外部服务。";
      inspirationContent = "";
      inspirationTags = "";
      inspirationDomains = "";
      await onRefresh();
    } catch (error) {
      inspirationMessage = error instanceof Error ? error.message : "灵感保存失败";
    } finally {
      inspirationBusy = false;
    }
  }

  async function evolveSingleInspiration(inspirationId: string, enqueueVideo: boolean): Promise<void> {
    if (!client || evolvingInspirationId) return;
    evolvingInspirationId = inspirationId;
    inspirationMessage = "";
    try {
      const response = await client.evolveInspiration({
        inspiration_id: inspirationId,
        enqueue_video: enqueueVideo,
        aspect_ratios: ["9:16", "16:9"],
      });
      const evo = response.evolution;
      const proposalCount = evo.improvement_proposal_ids?.length ?? 0;
      const queuedCount = evo.queued_video_jobs?.length ?? 0;
      inspirationMessage = `已完成「${evo.inspiration_title}」闭环演化：生成 ${proposalCount} 项自我改进提案（待人工审核，不自动改码），分镜蓝图 ${evo.blueprint_path}${queuedCount ? `，并已向 Commander 入队 ${queuedCount} 条 9:16 + 16:9 成片流水线任务` : ""}。`;
      await onRefresh();
    } catch (error) {
      inspirationMessage = error instanceof Error ? error.message : "灵感深研进化失败";
    } finally {
      evolvingInspirationId = "";
    }
  }

  async function downloadArtifact(name: string): Promise<void> {
    if (!client) return;
    downloadMessage = "";
    try {
      const blob = await client.downloadArtifact(name);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = name;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      downloadMessage = error instanceof Error ? error.message : "研究报告下载失败";
    }
  }
</script>

<header class="view-head">
  <div>
    <h1>记忆<em>库</em></h1>
    <p>User Track 与 Agent Track 严格隔离：界面只显示计数与健康状态，从不读取记忆正文。灵感默认仅存本地，只有显式勾选才会用于公开资料检索。</p>
  </div>
  <div class="view-head-meta">
    <span class="chip is-quiet">{inspirations.length} 条灵感</span>
    <span class="chip is-quiet">{artifacts.length} 份报告</span>
  </div>
</header>

<section class="card" aria-label="记忆殿堂">
  <MemPalacePanel status={mempalaceStatus} {connected} />
</section>

<section class="card inspiration-panel" id="inspirations">
  <div class="card-h">
    <div><h2>灵感<em>工坊</em></h2><p>写下想法、问题或故事种子；默认只保存在本机，不联网。</p></div>
    <span class="chip is-quiet">本地保存 · 可选联网</span>
  </div>
  {#if pairingCode && lanUrls.length}
    <div class="lan-share">
      <div><b>局域网共享已开启</b><small>同一 Wi-Fi / 局域网的设备可打开以下地址；首次访问需要输入此配对码。</small></div>
      {#each lanUrls as lanUrl}<a href={lanUrl} target="_blank" rel="noreferrer">{lanUrl}</a>{/each}
      <div class="pair-code"><span>设备配对码：<strong>{pairingCode}</strong></span><button type="button" class="radar-scan" onclick={copyPairingCode}>{copiedPairCode ? "已复制" : "复制配对码"}</button></div>
      <small>配对授权有效 12 小时；璇玑 重启后会生成新配对码。</small>
    </div>
  {/if}

  <p class="panel-intro">把你的灵感、问题、故事种子或产品构想交给 璇玑。先保存到本地；只有勾选联网研究，璇玑 才会把相关内容用于公开资料检索。</p>
  <div class="inspiration-form">
    <label for="inspiration-content">写下你的灵感</label>
    <textarea id="inspiration-content" bind:value={inspirationContent} maxlength="2000" rows="4" placeholder="例如：我想把易经的变化观与多智能体协作结合，做成一个能自我复盘、不断创造新工具的系统……"></textarea>
    <label for="inspiration-tags">分类标签（逗号分隔）</label>
    <input id="inspiration-tags" type="text" bind:value={inspirationTags} maxlength="500" placeholder="例如：跨领域、产品创意、自动化" />
    <label for="inspiration-domains">研究领域（逗号分隔）</label>
    <input id="inspiration-domains" type="text" bind:value={inspirationDomains} maxlength="500" placeholder="例如：知识图谱、创意 AI、视频生成" />
    <label class="privacy-option"><input type="checkbox" bind:checked={allowExternalResearch} /> 允许 璇玑 使用这段灵感进行联网研究（不勾选则仅本地保存）</label>
    <div class="inspiration-actions">
      <small>{inspirationContent.length}/2000 字</small>
      <button type="button" class="feedback-submit" onclick={submitInspiration} disabled={!connected || inspirationBusy || !inspirationContent.trim()}>{inspirationBusy ? "正在保存…" : "保存灵感并交给 璇玑"}</button>
    </div>
  </div>
  {#if inspirationMessage}<p class="feedback-message" role="status">{inspirationMessage}</p>{/if}
  {#if downloadMessage}<p class="feedback-message" role="alert">下载 / 预览未完成：{downloadMessage}</p>{/if}
  <div class="feedback-columns">
    <div>
      <div class="worker-heading"><b>灵感历史</b><span>{inspirations.length} 条</span></div>
      {#if inspirations.length}
        <div class="feedback-list">
          {#each inspirations as item (item.id)}
            <article class="inspiration-row">
              <b>{item.title}</b>
              <p>{item.content}</p>
              {#if item.tags?.length}<small>标签：{item.tags.join(" · ")}</small>{/if}
              {#if item.research_domains?.length}<small>研究领域：{item.research_domains.join(" · ")}</small>{/if}
              <small>{relativeTime(item.created_at)} · {item.allow_external_research ? "已允许联网研究" : "仅本地保存"} · {item.status === "not_researched" ? "待研究" : item.status}{#if item.evolution_stage && item.evolution_stage !== "not_evolved"} · 闭环：{item.evolution_stage}{/if}{#if item.improvement_proposal_ids?.length} · 自我改进提案：{item.improvement_proposal_ids.length} 项{/if}</small>
              {#if item.blueprint_path}
                <small>分镜蓝图：{item.blueprint_path}</small>
              {/if}
              <div class="inspiration-row-actions">
                <button type="button" class="vs-btn" onclick={() => evolveSingleInspiration(item.id, false)} disabled={!connected || Boolean(evolvingInspirationId)}>
                  {evolvingInspirationId === item.id ? "演化中…" : "自主深研 + 自我改进提案"}
                </button>
                <button type="button" class="vs-btn primary" onclick={() => evolveSingleInspiration(item.id, true)} disabled={!connected || Boolean(evolvingInspirationId)}>
                  {evolvingInspirationId === item.id ? "排队中…" : "进化并生成双画幅视频 (YouTube/抖音/视频号)"}
                </button>
              </div>
            </article>
          {/each}
        </div>
      {:else}
        <div class="empty-state compact">还没有灵感记录。你可以从上方提交第一条。</div>
      {/if}
    </div>
    <div>
      <div class="worker-heading"><b>已交付研究报告</b><span>{artifacts.length} 份</span></div>
      {#if artifacts.length}
        <div class="feedback-list">
          {#each artifacts as artifact (artifact.id)}
            <div class="artifact-row">
              <span><b>{artifact.name}</b><small>研究报告 · {(artifact.size_bytes / 1024).toFixed(1)} KB · {relativeTime(artifact.modified_at)}</small></span>
              <button type="button" class="radar-scan" onclick={() => downloadArtifact(artifact.name)}>下载</button>
            </div>
          {/each}
        </div>
      {:else}
        <div class="empty-state compact">目前没有可下载的研究报告。璇玑 生成报告后会自动出现在这里。</div>
      {/if}
      <small class="artifact-note">报告原件保存在 璇玑 项目目录的 data/research/reports；下载后可用 Markdown 阅读器或编辑器打开。</small>
    </div>
  </div>
</section>

<style>
  .feedback-message {
    font-size: 11px;
    color: var(--jade);
    margin: 8px 0;
  }
</style>
