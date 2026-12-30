<script lang="ts">
  import { onDestroy, onMount } from "svelte";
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
    fusionMessage = "正在将已审阅的能力关系写入 璇玑 能力图…";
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

  let fusionCinemaBusy = false;
  let fusionCinemaUrl = "";
  let fusionCinemaLabel = "";

  function clearFusionCinema(): void {
    if (fusionCinemaUrl) {
      URL.revokeObjectURL(fusionCinemaUrl);
      fusionCinemaUrl = "";
    }
    fusionCinemaLabel = "";
  }

  async function recordFusionCinema(): Promise<void> {
    if (fusionCinemaBusy) return;
    fusionCinemaBusy = true;
    clearFusionCinema();
    try {
      const target = fusionResult ?? fusionJobs[0] ?? null;
      const titleText = target?.source?.label || fusionSourceUrl.trim() || "璇玑 · 万象技能合道";
      const fileCount = target?.analysis?.file_count ?? 0;
      const capCount = target?.analysis?.capabilities?.length ?? fusionJobs.length;
      const edgeCount = target?.analysis?.integration_edges?.length ?? 0;
      const firstCap = target?.analysis?.capabilities?.[0]?.name || "跨界技能静态解析 · 零执行安全合道";
      fusionCinemaLabel = titleText.slice(0, 26);

      const canvas = document.createElement("canvas");
      canvas.width = 960;
      canvas.height = 540;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("浏览器不支持画布合成");

      const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = "/assets/xuanji_fusion_cinema.jpg";
      });

      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const audioCtx = new AudioCtx();
      const dest = audioCtx.createMediaStreamDestination();
      const master = audioCtx.createGain();
      master.gain.setValueAtTime(0.001, audioCtx.currentTime);
      master.gain.exponentialRampToValueAtTime(0.22, audioCtx.currentTime + 0.35);
      master.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 4.95);
      master.connect(dest);

      // Resonant celadon drone
      const drone = audioCtx.createOscillator();
      const droneGain = audioCtx.createGain();
      drone.type = "sine";
      drone.frequency.setValueAtTime(164.81, audioCtx.currentTime);
      droneGain.gain.setValueAtTime(0.15, audioCtx.currentTime);
      drone.connect(droneGain);
      droneGain.connect(master);
      drone.start();
      drone.stop(audioCtx.currentTime + 5.05);

      // Pentatonic alchemy chime cascade
      const notes = [329.63, 392.0, 493.88, 587.33, 659.25, 987.77];
      notes.forEach((freq, i) => {
        const t0 = audioCtx.currentTime + 0.16 + i * 0.72;
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.type = i % 2 === 0 ? "triangle" : "sine";
        osc.frequency.setValueAtTime(freq, t0);
        g.gain.setValueAtTime(0.001, t0);
        g.gain.exponentialRampToValueAtTime(0.26, t0 + 0.04);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + 1.1);
        osc.connect(g);
        g.connect(master);
        osc.start(t0);
        osc.stop(t0 + 1.15);
      });

      const vStream = canvas.captureStream(30);
      const combined = new MediaStream([
        ...vStream.getVideoTracks(),
        ...dest.stream.getAudioTracks(),
      ]);
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
        ? "video/webm;codecs=vp9,opus"
        : MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
          ? "video/webm;codecs=vp8,opus"
          : "video/webm";
      const recorder = new MediaRecorder(combined, { mimeType });
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };
      const done = new Promise<Blob>((resolve) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
      });
      recorder.start(100);

      const durationMs = 5000;
      const startTs = performance.now();
      await new Promise<void>((resolve) => {
        const draw = (now: number) => {
          const p = Math.min(1, (now - startTs) / durationMs);
          ctx.clearRect(0, 0, 960, 540);
          ctx.fillStyle = "#162621";
          ctx.fillRect(0, 0, 960, 540);

          if (bgImg) {
            const zoom = 1 + p * 0.06;
            const w = 960 * zoom;
            const h = 540 * zoom;
            ctx.drawImage(bgImg, (960 - w) / 2, (540 - h) / 2, w, h);
          }

          const veil = ctx.createRadialGradient(480, 270, 90, 480, 270, 520);
          veil.addColorStop(0, "rgba(18, 33, 28, 0.72)");
          veil.addColorStop(1, "rgba(10, 18, 15, 0.88)");
          ctx.fillStyle = veil;
          ctx.fillRect(0, 0, 960, 540);

          // Dual counter-rotating interlocking alchemy rings
          ctx.save();
          ctx.translate(480, 270);
          ctx.rotate(p * Math.PI * 0.45);
          ctx.strokeStyle = "rgba(201, 169, 106, 0.36)";
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(0, 0, 210, 0.1, Math.PI * 1.65);
          ctx.stroke();
          ctx.rotate(-p * Math.PI * 0.85);
          ctx.strokeStyle = "rgba(116, 179, 155, 0.3)";
          ctx.lineWidth = 1.3;
          ctx.beginPath();
          ctx.arc(0, 0, 180, 0.5, Math.PI * 1.5);
          ctx.stroke();
          ctx.restore();

          // Gilded light sweep
          const sweepX = -240 + p * 1440;
          const sweep = ctx.createLinearGradient(sweepX - 90, 0, sweepX + 90, 540);
          sweep.addColorStop(0, "rgba(201,169,106,0)");
          sweep.addColorStop(0.5, "rgba(201,169,106,0.12)");
          sweep.addColorStop(1, "rgba(201,169,106,0)");
          ctx.fillStyle = sweep;
          ctx.fillRect(0, 0, 960, 540);

          ctx.textAlign = "center";
          ctx.fillStyle = "#c9a96a";
          ctx.font = "600 15px 'Noto Serif SC', serif";
          ctx.fillText("璇玑 · 万象技能合道简报", 480, 118);

          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 30px 'Noto Serif SC', serif";
          ctx.fillText(titleText.slice(0, 24), 480, 184);

          ctx.fillStyle = "rgba(246, 241, 231, 0.78)";
          ctx.font = "400 16px 'Noto Sans SC', sans-serif";
          ctx.fillText(firstCap.slice(0, 32), 480, 236);

          const plaques = [
            { label: "静态扫描文件", value: `${fileCount}` },
            { label: target ? "识别候选能力" : "已入库融合", value: `${capCount}` },
            { label: "跨界连接建议", value: `${edgeCount}` },
          ];
          plaques.forEach((k, idx) => {
            const x = 230 + idx * 250;
            const y = 336;
            ctx.fillStyle = "rgba(246, 241, 231, 0.08)";
            ctx.strokeStyle = "rgba(201, 169, 106, 0.42)";
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.roundRect(x - 102, y - 42, 204, 86, 12);
            ctx.fill();
            ctx.stroke();

            ctx.fillStyle = "rgba(246, 241, 231, 0.72)";
            ctx.font = "500 13px 'Noto Sans SC', sans-serif";
            ctx.fillText(k.label, x, y - 14);
            ctx.fillStyle = idx === 1 ? "#8fd3b8" : "#e8cc8f";
            ctx.font = "700 28px 'Noto Serif SC', serif";
            ctx.fillText(k.value, x, y + 24);
          });

          // Pulsing vermilion seal
          const pulse = 0.85 + Math.sin(p * Math.PI * 4) * 0.15;
          ctx.save();
          ctx.globalAlpha = pulse;
          ctx.fillStyle = "#b64234";
          ctx.beginPath();
          ctx.roundRect(858, 444, 52, 52, 8);
          ctx.fill();
          ctx.strokeStyle = "#f6f1e7";
          ctx.lineWidth = 1.4;
          ctx.strokeRect(863, 449, 42, 42);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 18px 'Noto Serif SC', serif";
          ctx.fillText("璇玑", 884, 477);
          ctx.restore();

          ctx.fillStyle = "rgba(201, 169, 106, 0.22)";
          ctx.fillRect(140, 468, 680, 3);
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect(140, 468, 680 * p, 3);

          if (p < 1) {
            requestAnimationFrame(draw);
          } else {
            resolve();
          }
        };
        requestAnimationFrame(draw);
      });

      recorder.stop();
      const blob = await done;
      await audioCtx.close().catch(() => undefined);
      fusionCinemaUrl = URL.createObjectURL(blob);
      fusionMessage = `已直出 5 秒合道声画片（${Math.max(1, Math.round(blob.size / 1024))} KB），可直接播放或保存。`;
    } catch (err) {
      fusionMessage = err instanceof Error ? err.message : "合道声画片合成失败";
    } finally {
      fusionCinemaBusy = false;
    }
  }

  onDestroy(() => {
    clearFusionCinema();
  });

  onMount(() => {
    void loadFusionJobs();
  });
</script>

<header class="fusion-hero">
  <div class="fusion-hero-copy">
    <span class="fusion-eyebrow">璇玑 · 本地静态合道 · 零执行边界</span>
    <h1>万象<em>超融合</em></h1>
    <p>接入开源仓库或源码归档，静态拆解核心能力与跨界连接点，直出声画合道简报。</p>
  </div>
  <div class="fusion-hero-actions">
    <button type="button" class="fusion-cinema-btn" onclick={recordFusionCinema} disabled={fusionCinemaBusy}>
      {fusionCinemaBusy ? "合成中…" : "直出合道片"}
    </button>
    <button type="button" class="fusion-refresh-btn" onclick={loadFusionJobs}>刷新记录</button>
  </div>
</header>

{#if fusionCinemaUrl}
  <section class="fusion-cinema-deck" aria-label="万象合道声画简报">
    <div class="fusion-cinema-head">
      <div>
        <span class="fusion-cinema-tag">5秒声画直出 · 16:9</span>
        <b>{fusionCinemaLabel || "万象技能合道简报"}</b>
      </div>
      <div class="fusion-cinema-ops">
        <a class="fusion-save-link" href={fusionCinemaUrl} download={`xuanji-fusion-${Date.now()}.webm`}>保存 .webm</a>
        <button type="button" class="fusion-close-btn" onclick={clearFusionCinema}>收起</button>
      </div>
    </div>
    <video class="fusion-cinema-video" controls autoplay playsinline src={fusionCinemaUrl}>
      <track kind="captions" />
    </video>
  </section>
{/if}

<div class="fusion-grid">
  <section class="card fusion-source-card">
    <div class="card-h">
      <div><h2>接入<em>源代码</em></h2><p>支持 GitHub / GitLab 仓库地址或本地源码归档。</p></div>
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
      {fusionBusy ? "分析中…" : "开始超融合"}
    </button>
    {#if fusionMessage}<p class="fusion-message" role="status">{fusionMessage}</p>{/if}
    <p class="fusion-note">安全边界：只做静态读取，不安装依赖、不运行脚本、不启动未知服务。来源许可证及信任状态未确认前，不会激活外部代码。</p>
  </section>

  <section class="card fusion-result-card">
    <div class="card-h"><div><h2>能力<em>融合图谱</em></h2><p>显示新项目能为 璇玑 带来什么，以及可以连接哪些现有能力。</p></div></div>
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
            <div class="artifact-row"><span><b>{edge.from.replace("external:", "新能力 · ")}</b><small>连接到 {edge.to.replace("muse:", "璇玑 · ")}</small></span><span class="chip is-quiet">{edge.relationship === "overlap" ? "能力重叠" : "领域关联"}</span></div>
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
        <p class="fusion-note">候选能力及跨技能关系已自动写入 璇玑 能力图；仍为 unverified，不能被 Commander 调度或执行。</p>
        <button type="button" class="vs-btn" onclick={approveFusion} disabled={fusionBusy}>标为已审</button>
        <button type="button" class="vs-btn" onclick={rollbackFusion} disabled={fusionBusy}>回滚融合</button>
      {:else if fusionResult.status === "approved_unverified"}
        <p class="fusion-note">已记录人工审阅，但代码和依赖仍未执行；通过独立测试及信任审查前，不能进入可调度状态。</p>
        <button type="button" class="vs-btn" onclick={rollbackFusion} disabled={fusionBusy}>回滚融合</button>
      {:else if fusionResult.status === "rolled_back"}
        <p class="fusion-note">本次融合已回滚；相关候选能力均已停用，原始源码压缩包和审计记录仍保留。</p>
      {:else}
        <p class="fusion-note">没有识别到可安全注册的候选能力；源码和分析报告仍保留供复核。</p>
      {/if}
    {:else}
      <div class="empty fusion-empty"><b>等待第一个融合项目</b><span>接入源码仓库或归档，璇玑将生成能力图谱与跨技能连接建议。</span></div>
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
  .fusion-hero {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    padding: 26px 26px 22px;
    margin-bottom: 16px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.44);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.86) 52%, rgba(246, 241, 231, 0.14) 100%),
      url("/assets/xuanji_fusion_hero.jpg") right center / cover no-repeat;
    box-shadow: 0 10px 26px rgba(42, 62, 54, 0.08);
  }

  .fusion-hero-copy {
    max-width: 560px;
  }

  .fusion-eyebrow {
    display: inline-block;
    font-size: 12px;
    letter-spacing: 0.14em;
    color: #3f6659;
    font-weight: 600;
    margin-bottom: 6px;
  }

  .fusion-hero h1 {
    margin: 0;
    font-size: 26px;
    line-height: 1.24;
    color: #1c2c26;
    font-family: "Noto Serif SC", Georgia, serif;
  }

  .fusion-hero h1 em {
    font-style: normal;
    color: #3f6659;
  }

  .fusion-hero p {
    margin: 6px 0 0;
    color: #465851;
    font-size: 13.5px;
    line-height: 1.55;
  }

  .fusion-hero-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }

  .fusion-cinema-btn {
    padding: 9px 16px;
    border-radius: 10px;
    border: 1px solid rgba(201, 169, 106, 0.65);
    background: linear-gradient(135deg, #27443b, #3f6659);
    color: #f6f1e7;
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
    transition: transform 160ms ease, box-shadow 160ms ease;
  }

  .fusion-cinema-btn:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 6px 16px rgba(39, 68, 59, 0.24);
  }

  .fusion-cinema-btn:disabled {
    opacity: 0.6;
    cursor: wait;
  }

  .fusion-refresh-btn {
    padding: 9px 14px;
    border-radius: 10px;
    border: 1px solid rgba(63, 102, 89, 0.32);
    background: rgba(246, 241, 231, 0.9);
    color: #27443b;
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
  }

  .fusion-cinema-deck {
    background: #1b2d27;
    border: 1px solid rgba(201, 169, 106, 0.45);
    border-radius: 14px;
    padding: 14px 16px 16px;
    margin-bottom: 16px;
    display: grid;
    gap: 10px;
    color: #f6f1e7;
  }

  .fusion-cinema-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }

  .fusion-cinema-tag {
    display: inline-block;
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(201, 169, 106, 0.2);
    color: #e7cb8f;
    margin-right: 8px;
  }

  .fusion-cinema-ops {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .fusion-save-link {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid rgba(201, 169, 106, 0.55);
    color: #f6f1e7;
    text-decoration: none;
    font-size: 12px;
    background: rgba(63, 102, 89, 0.45);
  }

  .fusion-close-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid rgba(246, 241, 231, 0.28);
    background: transparent;
    color: #f6f1e7;
    font-size: 12px;
    cursor: pointer;
  }

  .fusion-cinema-video {
    width: 100%;
    max-height: 360px;
    border-radius: 10px;
    background: #0f1b17;
    border: 1px solid rgba(201, 169, 106, 0.3);
  }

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
