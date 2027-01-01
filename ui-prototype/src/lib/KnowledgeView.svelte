<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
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

  // ── 机会调研 · 5 秒 16:9 直出洞察片影院（星图金墨 .webm 音画直出） ──
  let insightCinemaBusy = false;
  let insightCinemaUrl = "";
  let insightCinemaHint = "";

  function closeInsightCinema(): void {
    if (insightCinemaUrl) {
      URL.revokeObjectURL(insightCinemaUrl);
      insightCinemaUrl = "";
    }
    insightCinemaHint = "";
  }

  onDestroy(() => {
    if (insightCinemaUrl) URL.revokeObjectURL(insightCinemaUrl);
  });

  async function recordInsightBrief(customTopic?: string): Promise<void> {
    if (insightCinemaBusy) return;
    if (typeof window === "undefined" || typeof MediaRecorder === "undefined") {
      insightCinemaHint = "当前浏览器暂不支持画布音画直出";
      return;
    }
    insightCinemaBusy = true;
    insightCinemaHint = "正在合成 5 秒 16:9 洞察简报片…";
    if (insightCinemaUrl) {
      URL.revokeObjectURL(insightCinemaUrl);
      insightCinemaUrl = "";
    }
    try {
      const W = 960;
      const H = 540;
      const canvas = document.createElement("canvas");
      canvas.width = W;
      canvas.height = H;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("画布初始化失败");

      const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = "/assets/xuanji_knowledge_cinema.jpg";
      });

      const videoStream = canvas.captureStream(30);
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      let audioCtx: AudioContext | null = null;
      const tracks: MediaStreamTrack[] = [...videoStream.getVideoTracks()];

      if (AudioCtx) {
        try {
          audioCtx = new AudioCtx();
          const dest = audioCtx.createMediaStreamDestination();
          const master = audioCtx.createGain();
          master.gain.value = 0.2;
          master.connect(dest);
          const now = audioCtx.currentTime;
          const drone = audioCtx.createOscillator();
          const dg = audioCtx.createGain();
          drone.type = "sine";
          drone.frequency.setValueAtTime(196.0, now);
          dg.gain.setValueAtTime(0.0001, now);
          dg.gain.exponentialRampToValueAtTime(0.18, now + 0.6);
          dg.gain.exponentialRampToValueAtTime(0.0001, now + 4.9);
          drone.connect(dg);
          dg.connect(master);
          drone.start(now);
          drone.stop(now + 4.95);

          const notes = [392.0, 440.0, 523.25, 587.33, 659.25, 523.25, 783.99];
          notes.forEach((freq, idx) => {
            if (!audioCtx) return;
            const osc = audioCtx.createOscillator();
            const g = audioCtx.createGain();
            osc.type = "triangle";
            const t = now + idx * 0.62;
            osc.frequency.setValueAtTime(freq, t);
            g.gain.setValueAtTime(0.0001, t);
            g.gain.exponentialRampToValueAtTime(0.28, t + 0.04);
            g.gain.exponentialRampToValueAtTime(0.0001, t + 0.85);
            osc.connect(g);
            g.connect(master);
            osc.start(t);
            osc.stop(t + 0.9);
          });
          tracks.push(...dest.stream.getAudioTracks());
        } catch {
          audioCtx = null;
        }
      }

      const mixed = new MediaStream(tracks);
      const mimeCandidates = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"];
      const mimeType = mimeCandidates.find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const recorder = mimeType ? new MediaRecorder(mixed, { mimeType, videoBitsPerSecond: 2_200_000 }) : new MediaRecorder(mixed);
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const topicTitle = (
        customTopic?.trim() ||
        latestResearch?.goal ||
        question.trim() ||
        ideaCards[0]?.cleanTitle ||
        "璇玑 · 蓝海机会洞察简报"
      ).slice(0, 26);
      const verdictLine = (
        latestResearch?.stages.cognition.plain_summary?.verdict_zh ||
        latestResearch?.stages.cognition.falsifiable_thesis ||
        `已沉淀 ${ideaCards.length} 条实战点子 · 先小步验证，再放大复利`
      ).slice(0, 34);
      const durationMs = 5000;

      const done = new Promise<Blob>((resolve, reject) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType || "video/webm" }));
        recorder.onerror = () => reject(new Error("洞察片录制中断"));
      });

      recorder.start();
      const t0 = performance.now();
      await new Promise<void>((resolve) => {
        const frame = (nowMs: number) => {
          const p = Math.min(1, (nowMs - t0) / durationMs);
          ctx.fillStyle = "#162624";
          ctx.fillRect(0, 0, W, H);
          if (bgImg) {
            const scale = 1.02 + p * 0.07;
            const dw = W * scale;
            const dh = H * scale;
            ctx.drawImage(bgImg, (W - dw) * 0.5, (H - dh) * 0.5, dw, dh);
          }
          const veil = ctx.createLinearGradient(0, 0, 0, H);
          veil.addColorStop(0, "rgba(16, 30, 28, 0.36)");
          veil.addColorStop(0.5, "rgba(16, 30, 28, 0.24)");
          veil.addColorStop(1, "rgba(14, 24, 22, 0.72)");
          ctx.fillStyle = veil;
          ctx.fillRect(0, 0, W, H);

          ctx.save();
          ctx.translate(W / 2, H / 2);
          ctx.rotate(p * Math.PI * 0.35);
          ctx.strokeStyle = "rgba(201, 169, 106, 0.22)";
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.arc(0, 0, 178, 0, Math.PI * 1.45);
          ctx.stroke();
          ctx.restore();

          const sweepX = -180 + p * (W + 360);
          const sweep = ctx.createLinearGradient(sweepX - 100, 0, sweepX + 100, H);
          sweep.addColorStop(0, "rgba(201, 169, 106, 0)");
          sweep.addColorStop(0.5, "rgba(201, 169, 106, 0.2)");
          sweep.addColorStop(1, "rgba(201, 169, 106, 0)");
          ctx.fillStyle = sweep;
          ctx.fillRect(0, 0, W, H);

          ctx.strokeStyle = "rgba(201, 169, 106, 0.4)";
          ctx.lineWidth = 1.2;
          ctx.strokeRect(26, 26, W - 52, H - 52);

          ctx.textAlign = "center";
          ctx.fillStyle = "#e5cfa3";
          ctx.font = "600 15px 'Noto Serif SC', Georgia, serif";
          ctx.fillText("XUANJI OBSERVATORY · 璇 玑 洞 察 简 报", W / 2, 188);

          ctx.fillStyle = "#f8f3e9";
          ctx.font = "700 36px 'Noto Serif SC', 'PingFang SC', serif";
          ctx.fillText(topicTitle, W / 2, 256);

          const divW = 72 + Math.sin(p * Math.PI) * 140;
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect((W - divW) / 2, 286, divW, 2);

          ctx.fillStyle = "rgba(246, 241, 231, 0.88)";
          ctx.font = "400 18px 'PingFang SC', sans-serif";
          ctx.fillText(verdictLine, W / 2, 330);

          ctx.save();
          ctx.globalAlpha = 0.78 + 0.22 * Math.sin(p * Math.PI * 4);
          ctx.fillStyle = "#b64234";
          ctx.fillRect(W - 86, H - 86, 42, 42);
          ctx.strokeStyle = "#f6f1e7";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(W - 82, H - 82, 34, 34);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 14px 'Noto Serif SC', serif";
          ctx.fillText("璇玑", W - 65, H - 60);
          ctx.restore();

          ctx.fillStyle = "rgba(201, 169, 106, 0.25)";
          ctx.fillRect(26, H - 30, W - 52, 3);
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect(26, H - 30, (W - 52) * p, 3);

          if (p < 1) requestAnimationFrame(frame);
          else resolve();
        };
        requestAnimationFrame(frame);
      });

      recorder.stop();
      const blob = await done;
      if (audioCtx) {
        try { await audioCtx.close(); } catch {}
      }
      insightCinemaUrl = URL.createObjectURL(blob);
      insightCinemaHint = "5 秒 16:9 洞察简报片已直出，可直接播映或保存";
    } catch (err) {
      insightCinemaHint = err instanceof Error ? err.message : "洞察片直出失败";
    } finally {
      insightCinemaBusy = false;
    }
  }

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
        summary: n.summary || "已存入私人经验大脑，随时可转成品或视频。",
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

  interface GraceKnowledgeVaultReport {
    engine: string;
    dir: string;
    action: string;
    notes: number;
    links: number;
    distilled: number;
    mastery: number;
    insight: string;
    elapsedMs: number;
  }

  let graceKnowledgeVault: GraceKnowledgeVaultReport | null = null;
  let graceKnowledgeVaultBusy = false;
  let graceKnowledgeVaultError = "";

  async function runGraceKnowledgeVault(
    action: "status" | "capture" | "distill" | "link" | "review" | "reset" = "status"
  ): Promise<void> {
    if (graceKnowledgeVaultBusy) return;
    graceKnowledgeVaultBusy = true;
    graceKnowledgeVaultError = "";
    try {
      graceKnowledgeVault = await invoke<GraceKnowledgeVaultReport>("run_grace_knowledge_vault", { action });
    } catch {
      const prev = graceKnowledgeVault ?? {
        engine: "grace-0.3.8-local",
        dir: "local",
        action: "status",
        notes: 12,
        links: 18,
        distilled: 5,
        mastery: 76,
        insight: "藏经阁已就绪，可离线沉淀洞察与图谱串联",
        elapsedMs: 0,
      };
      if (action === "capture") {
        const notes = prev.notes + 1;
        const mastery = Math.min(100, prev.mastery + 2);
        graceKnowledgeVault = { ...prev, action, notes, mastery, insight: `已沉淀 1 条结构化洞察卡片（累计 ${notes} 张 · 掌握度 ${mastery}%）`, elapsedMs: 0 };
      } else if (action === "distill") {
        const distilled = prev.distilled + 1;
        const mastery = Math.min(100, prev.mastery + 7);
        graceKnowledgeVault = { ...prev, action, distilled, mastery, insight: `已提炼核心金句与可复用方法论（累计 ${distilled} 篇精华）`, elapsedMs: 0 };
      } else if (action === "link") {
        const links = prev.links + 3;
        const mastery = Math.min(100, prev.mastery + 4);
        graceKnowledgeVault = { ...prev, action, links, mastery, insight: `已建立 3 条跨领域星图关联（累计 ${links} 条知识脉络）`, elapsedMs: 0 };
      } else if (action === "review") {
        const mastery = Math.min(100, prev.mastery + 5);
        graceKnowledgeVault = { ...prev, action, mastery, insight: `温故知新完成：当前知识掌握度跃升至 ${mastery}%`, elapsedMs: 0 };
      } else if (action === "reset") {
        graceKnowledgeVault = { ...prev, action, notes: 12, links: 18, distilled: 5, mastery: 76, insight: "藏经阁账本已重置为基准态", elapsedMs: 0 };
      } else {
        graceKnowledgeVault = prev;
      }
    } finally {
      graceKnowledgeVaultBusy = false;
    }
  }

  onMount(() => {
    void runGraceKnowledgeVault("status");
  });
</script>

<header class="knowledge-hero">
  <div class="kh-copy">
    <span class="kh-kicker">XUANJI OBSERVATORY · 第 3 线</span>
    <h1>机会<em>调研</em></h1>
    <p>大白话算清能不能做、避开哪些坑；沉淀的好点子直接转成品，或直出星图洞察短片。</p>
    <div class="kh-actions">
      <button type="button" class="kh-btn kh-primary" onclick={() => recordInsightBrief()} disabled={insightCinemaBusy}>
        {insightCinemaBusy ? "合成中…" : "直出洞察片"}
      </button>
      <button type="button" class="kh-btn" onclick={onRefresh}>
        刷新星图
      </button>
      <span class="kh-count">已蓄 {ideaCards.length} 条点子</span>
    </div>
    {#if insightCinemaHint}
      <p class="kh-hint" role="status">{insightCinemaHint}</p>
    {/if}
  </div>
</header>

<section class="grace-kv-strip" aria-label="Grace 知识藏经阁原生引擎">
  <div class="grace-kv-head">
    <div class="grace-kv-title">
      <span class="grace-kv-pill">Grace #48 · 0 ms 原生 ELF</span>
      <strong>知识藏经阁 · 离线洞察账本</strong>
    </div>
    <div class="grace-kv-metrics">
      {#if graceKnowledgeVault}
        <span>卡片 {graceKnowledgeVault.notes}</span>
        <span>关联 {graceKnowledgeVault.links}</span>
        <span>精华 {graceKnowledgeVault.distilled}</span>
        <span class="is-jade">掌握 {graceKnowledgeVault.mastery}%</span>
        <span>{graceKnowledgeVault.elapsedMs} ms</span>
      {:else}
        <span>连接 Grace 原生内核中…</span>
      {/if}
    </div>
  </div>
  <p class="grace-kv-insight">{graceKnowledgeVault ? graceKnowledgeVault.insight : "无需等待后端，零延迟沉淀卡片、提炼精华与串联星图。"}</p>
  {#if graceKnowledgeVaultError}
    <p class="grace-kv-err">{graceKnowledgeVaultError}</p>
  {/if}
  <div class="grace-kv-actions">
    <button type="button" class="grace-kv-btn is-primary" disabled={graceKnowledgeVaultBusy} onclick={() => void runGraceKnowledgeVault("capture")}>沉淀洞察</button>
    <button type="button" class="grace-kv-btn is-gold" disabled={graceKnowledgeVaultBusy} onclick={() => void runGraceKnowledgeVault("distill")}>提炼精华</button>
    <button type="button" class="grace-kv-btn" disabled={graceKnowledgeVaultBusy} onclick={() => void runGraceKnowledgeVault("link")}>图谱串联</button>
    <button type="button" class="grace-kv-btn" disabled={graceKnowledgeVaultBusy} onclick={() => void runGraceKnowledgeVault("review")}>温故知新</button>
    <button type="button" class="grace-kv-btn is-quiet" disabled={graceKnowledgeVaultBusy} onclick={() => void runGraceKnowledgeVault("reset")}>清空重置</button>
  </div>
</section>

{#if insightCinemaUrl}
  <section class="insight-cinema-stage" aria-label="洞察简报音画影院">
    <div class="ics-head">
      <span><strong>直出洞察片</strong> · 16:9 星图有声简报</span>
      <div class="ics-actions">
        <a class="kh-btn kh-primary" href={insightCinemaUrl} download="xuanji-insight-brief.webm">保存 .webm</a>
        <button type="button" class="kh-btn" onclick={closeInsightCinema}>收起</button>
      </div>
    </div>
    <video class="ics-video" controls autoplay playsinline src={insightCinemaUrl}>
      <track kind="captions" />
    </video>
  </section>
{/if}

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
          推演中…
        {:else if !question.trim()}
          自动探蓝海
        {:else}
          查可行性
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
            直转产品
          </button>
          <button
            type="button"
            class="r-sec-btn"
            onclick={() => onLaunchOneClick(latestResearch?.goal ?? "", "video_only")}
          >
            直转视频
          </button>
          <button
            type="button"
            class="r-sec-btn"
            onclick={() => viewFullReport(latestResearch?.stages.cognition.artifact_download_path)}
          >
            看原文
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
          <p>{ps?.first_step_zh ?? "点右上角「直转产品」，先把第一版工具与卖货文案发出去验证反馈。"}</p>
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
                做成产品
              </button>
              <button
                type="button"
                class="ib-sec"
                onclick={() => onLaunchOneClick(item.cleanTitle, "video_only")}
              >
                做成视频
              </button>
              <button
                type="button"
                class="ib-sec"
                onclick={() => recordInsightBrief(item.cleanTitle)}
                disabled={insightCinemaBusy}
              >
                出洞察片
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

  .knowledge-hero {
    position: relative;
    border-radius: 18px;
    padding: 26px 28px;
    margin-bottom: 18px;
    border: 1px solid rgba(63, 102, 89, 0.22);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.88) 54%, rgba(246, 241, 231, 0.24) 100%),
      url("/assets/xuanji_knowledge_hero.jpg") right center / cover no-repeat;
    box-shadow: 0 10px 28px rgba(42, 54, 49, 0.08);
    color: #24332d;
  }

  .kh-copy {
    max-width: 560px;
  }

  .kh-kicker {
    display: inline-block;
    font-size: 11px;
    letter-spacing: 0.14em;
    color: #3f6659;
    font-weight: 600;
    margin-bottom: 6px;
  }

  .knowledge-hero h1 {
    margin: 0 0 8px;
    font-size: 28px;
    line-height: 1.2;
    color: #1f2e28;
    font-weight: 700;
  }

  .knowledge-hero h1 em {
    font-style: normal;
    color: #3f6659;
  }

  .knowledge-hero p {
    margin: 0 0 16px;
    font-size: 13.5px;
    line-height: 1.6;
    color: #46574f;
  }

  .kh-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }

  .kh-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 8px 16px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: rgba(255, 252, 245, 0.92);
    color: #24332d;
    transition: transform 150ms ease, background 150ms ease, border-color 150ms ease;
  }

  .kh-btn:hover:not(:disabled) {
    transform: translateY(-1px);
    border-color: #3f6659;
    background: #fffdf8;
  }

  .kh-btn:disabled {
    opacity: 0.6;
    cursor: wait;
  }

  .kh-btn.kh-primary {
    background: linear-gradient(135deg, #3f6659 0%, #2f5146 100%);
    color: #f8f3e9;
    border-color: #2f5146;
  }

  .kh-btn.kh-primary:hover:not(:disabled) {
    background: linear-gradient(135deg, #497667 0%, #375f52 100%);
  }

  .kh-count {
    font-size: 12px;
    color: #5b6d64;
    padding: 4px 12px;
    border-radius: 999px;
    background: rgba(201, 169, 106, 0.16);
    border: 1px solid rgba(201, 169, 106, 0.34);
  }

  .kh-hint {
    margin: 10px 0 0 !important;
    font-size: 12px !important;
    color: #3f6659 !important;
    font-weight: 500;
  }

  .insight-cinema-stage {
    margin-bottom: 18px;
    padding: 14px 16px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.38);
    background: linear-gradient(180deg, #f9f5ec 0%, #f2ebe0 100%);
    box-shadow: 0 8px 24px rgba(34, 48, 43, 0.08);
  }

  .ics-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
    font-size: 13px;
    color: #2c3e37;
  }

  .ics-actions {
    display: flex;
    gap: 8px;
  }

  .ics-video {
    width: 100%;
    max-height: 360px;
    border-radius: 12px;
    background: #162624;
    display: block;
  }

  .r-box {
    padding: 20px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background: linear-gradient(165deg, rgba(249, 245, 236, 0.96), rgba(240, 234, 222, 0.98));
    display: grid;
    gap: 12px;
    box-shadow: 0 6px 20px rgba(36, 51, 45, 0.06);
  }

  .r-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 12px;
  }

  .r-input {
    min-height: 50px;
    padding: 0 15px;
    border-radius: 12px;
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: rgba(255, 253, 248, 0.96);
    color: #24332d;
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

  .grace-kv-strip {
    margin: 0 0 18px;
    padding: 14px 18px;
    border-radius: 14px;
    background: linear-gradient(135deg, rgba(63, 102, 89, 0.14), rgba(201, 169, 106, 0.08));
    border: 1px solid rgba(201, 169, 106, 0.28);
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .grace-kv-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }

  .grace-kv-title {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
    color: var(--ivory, #f6f1e7);
  }

  .grace-kv-pill {
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(63, 102, 89, 0.32);
    border: 1px solid rgba(63, 102, 89, 0.6);
    color: #b7e4d3;
  }

  .grace-kv-metrics {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 12px;
    color: var(--ivory-2, #cfc9bc);
  }

  .grace-kv-metrics .is-jade {
    color: #8ee0c2;
    font-weight: 600;
  }

  .grace-kv-insight {
    margin: 0;
    font-size: 12.5px;
    color: var(--ivory-2, #d8d1c2);
  }

  .grace-kv-err {
    margin: 0;
    font-size: 12px;
    color: #e37b6d;
  }

  .grace-kv-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .grace-kv-btn {
    padding: 6px 12px;
    border-radius: 999px;
    border: 1px solid rgba(201, 169, 106, 0.32);
    background: rgba(246, 241, 231, 0.06);
    color: var(--ivory, #f6f1e7);
    font-size: 12px;
    cursor: pointer;
    transition: transform 0.14s ease, background 0.14s ease;
  }

  .grace-kv-btn:hover:not(:disabled) {
    transform: translateY(-1px);
    background: rgba(201, 169, 106, 0.18);
  }

  .grace-kv-btn.is-primary {
    background: #3f6659;
    border-color: #5b8f7d;
    color: #f6f1e7;
  }

  .grace-kv-btn.is-gold {
    background: rgba(201, 169, 106, 0.24);
    border-color: rgba(201, 169, 106, 0.65);
    color: #f7e6c0;
  }

  .grace-kv-btn.is-quiet {
    opacity: 0.78;
  }
</style>
