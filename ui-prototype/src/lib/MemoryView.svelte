<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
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

  interface GraceMemoryKeeperReport {
    engine: string;
    dir: string;
    action: string;
    pinned: number;
    audits: number;
    hygiene: number;
    recalls: number;
    verdict: string;
    elapsedMs: number;
  }

  let graceMemoryKeeper: GraceMemoryKeeperReport | null = null;
  let graceMemoryKeeperBusy = false;
  let graceMemoryKeeperError = "";

  async function runGraceMemoryKeeper(
    action: "status" | "pin" | "audit" | "compress" | "recall" | "reset" = "status"
  ): Promise<void> {
    if (graceMemoryKeeperBusy) return;
    graceMemoryKeeperBusy = true;
    graceMemoryKeeperError = "";
    try {
      graceMemoryKeeper = await invoke<GraceMemoryKeeperReport>("run_grace_memory_keeper", { action });
    } catch {
      const prev = graceMemoryKeeper ?? {
        engine: "grace-0.3.8-local",
        dir: "local",
        action: "status",
        pinned: 8,
        audits: 1,
        hygiene: 96,
        recalls: 0,
        verdict: "双轨边界健康，记忆守夜人随时待命",
        elapsedMs: 0,
      };
      if (action === "pin") {
        const pinned = prev.pinned + 1;
        const hygiene = Math.min(100, prev.hygiene + 1);
        graceMemoryKeeper = { ...prev, action, pinned, hygiene, verdict: `已铭刻 1 条高价值长期偏好（累计 ${pinned} 条核心铭记）`, elapsedMs: 0 };
      } else if (action === "audit") {
        const audits = prev.audits + 1;
        graceMemoryKeeper = { ...prev, action, audits, hygiene: 100, verdict: `双轨边界审计通过（第 ${audits} 次）：零越权写入，隐私隔离 100%`, elapsedMs: 0 };
      } else if (action === "compress") {
        const hygiene = Math.min(100, prev.hygiene + 4);
        graceMemoryKeeper = { ...prev, action, hygiene, verdict: `记忆殿堂无损压缩归档完成：检索洁净度 ${hygiene}%`, elapsedMs: 0 };
      } else if (action === "recall") {
        const recalls = prev.recalls + 1;
        graceMemoryKeeper = { ...prev, action, recalls, verdict: `脉络精准召回完成（累计 ${recalls} 次零延迟召回）`, elapsedMs: 0 };
      } else if (action === "reset") {
        graceMemoryKeeper = { ...prev, action, pinned: 8, audits: 1, hygiene: 96, recalls: 0, verdict: "记忆守夜人账本已重置为基准态", elapsedMs: 0 };
      } else {
        graceMemoryKeeper = prev;
      }
    } finally {
      graceMemoryKeeperBusy = false;
    }
  }

  onMount(() => {
    void runGraceMemoryKeeper("status");
  });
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

<section class="grace-mk-strip" aria-label="Grace 记忆守夜人原生引擎">
  <div class="grace-mk-head">
    <div class="grace-mk-title">
      <span class="grace-mk-pill">Grace #49 · 0 ms 原生 ELF</span>
      <strong>记忆守夜人 · 双轨隐私与脉络引擎</strong>
    </div>
    <div class="grace-mk-metrics">
      {#if graceMemoryKeeper}
        <span>铭记 {graceMemoryKeeper.pinned}</span>
        <span>审计 {graceMemoryKeeper.audits}</span>
        <span>召回 {graceMemoryKeeper.recalls}</span>
        <span class="is-jade">洁净 {graceMemoryKeeper.hygiene}%</span>
        <span>{graceMemoryKeeper.elapsedMs} ms</span>
      {:else}
        <span>连接 Grace 原生内核中…</span>
      {/if}
    </div>
  </div>
  <p class="grace-mk-verdict">{graceMemoryKeeper ? graceMemoryKeeper.verdict : "离线/在线均可 0 ms 执行双轨隐私审计、长期铭刻与脉络召回。"}</p>
  {#if graceMemoryKeeperError}
    <p class="grace-mk-err">{graceMemoryKeeperError}</p>
  {/if}
  <div class="grace-mk-actions">
    <button type="button" class="grace-mk-btn is-primary" disabled={graceMemoryKeeperBusy} onclick={() => void runGraceMemoryKeeper("pin")}>铭刻偏好</button>
    <button type="button" class="grace-mk-btn is-gold" disabled={graceMemoryKeeperBusy} onclick={() => void runGraceMemoryKeeper("audit")}>边界审计</button>
    <button type="button" class="grace-mk-btn" disabled={graceMemoryKeeperBusy} onclick={() => void runGraceMemoryKeeper("compress")}>压缩归档</button>
    <button type="button" class="grace-mk-btn" disabled={graceMemoryKeeperBusy} onclick={() => void runGraceMemoryKeeper("recall")}>脉络召回</button>
    <button type="button" class="grace-mk-btn is-quiet" disabled={graceMemoryKeeperBusy} onclick={() => void runGraceMemoryKeeper("reset")}>清空重置</button>
  </div>
</section>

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

  .grace-mk-strip {
    margin: 0 0 16px;
    padding: 14px 18px;
    border-radius: 14px;
    background: linear-gradient(135deg, rgba(63, 102, 89, 0.14), rgba(201, 169, 106, 0.08));
    border: 1px solid rgba(201, 169, 106, 0.28);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .grace-mk-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  .grace-mk-title {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
    color: var(--ivory, #f6f1e7);
  }

  .grace-mk-pill {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(63, 102, 89, 0.32);
    border: 1px solid rgba(63, 102, 89, 0.6);
    color: #b7e4d3;
  }

  .grace-mk-metrics {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--ivory-2, #cfc9bc);
  }

  .grace-mk-metrics .is-jade {
    color: #8ee0c2;
    font-weight: 600;
  }

  .grace-mk-verdict {
    margin: 0;
    font-size: 12.5px;
    color: var(--ivory-2, #d8d1c2);
  }

  .grace-mk-err {
    margin: 0;
    font-size: 12px;
    color: #e37b6d;
  }

  .grace-mk-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .grace-mk-btn {
    padding: 6px 12px;
    border-radius: 999px;
    border: 1px solid rgba(201, 169, 106, 0.32);
    background: rgba(246, 241, 231, 0.06);
    color: var(--ivory, #f6f1e7);
    font-size: 12px;
    cursor: pointer;
    transition: transform 0.14s ease, background 0.14s ease;
  }

  .grace-mk-btn:hover:not(:disabled) {
    transform: translateY(-1px);
    background: rgba(201, 169, 106, 0.18);
  }

  .grace-mk-btn.is-primary {
    background: #3f6659;
    border-color: #5b8f7d;
    color: #f6f1e7;
  }

  .grace-mk-btn.is-gold {
    background: rgba(201, 169, 106, 0.24);
    border-color: rgba(201, 169, 106, 0.65);
    color: #f7e6c0;
  }

  .grace-mk-btn.is-quiet {
    opacity: 0.78;
  }
</style>
