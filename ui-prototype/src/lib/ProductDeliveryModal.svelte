<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import {
    fetchFactoryAssetBlob,
    fetchWealthFactoryManifest,
    openWealthFactoryFolder,
    type BeginnerMonetizationPlaybook,
    type MonetizationChannelCopy,
  } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let factoryId = "";
  export let initialTab: "app" | "sell" | "media" | "store" = "app";
  export let onClose: () => void = () => {};

  let activeTab: "app" | "sell" | "media" | "store" = initialTab;
  let loading = true;
  let errorMsg = "";
  let noticeMsg = "";
  let manifest: Record<string, any> | null = null;
  let appHtml = "";
  let storefrontHtml = "";
  let videoObjectUrl = "";
  let slideUrls: Array<{ name: string; url: string }> = [];
  let playbook: BeginnerMonetizationPlaybook | null = null;
  let selectedChannelId = "xiaohongshu";
  let synthReelBusy = false;
  let synthReelUrl = "";
  let synthReelProgress = 0;

  $: activeChannel =
    playbook?.channels?.find((c) => c.id === selectedChannelId) ??
    playbook?.channels?.[0] ??
    null;

  function revokeUrls(): void {
    if (videoObjectUrl) {
      URL.revokeObjectURL(videoObjectUrl);
      videoObjectUrl = "";
    }
    if (synthReelUrl) {
      URL.revokeObjectURL(synthReelUrl);
      synthReelUrl = "";
    }
    for (const s of slideUrls) {
      URL.revokeObjectURL(s.url);
    }
    slideUrls = [];
  }

  async function loadAllAssets(): Promise<void> {
    if (!baseUrl || !factoryId) return;
    loading = true;
    errorMsg = "";
    revokeUrls();
    try {
      const mRes = await fetchWealthFactoryManifest(baseUrl, token, factoryId);
      manifest = mRes.manifest;
      playbook = (manifest?.beginner_monetization_playbook as BeginnerMonetizationPlaybook) ?? null;
      if (playbook?.channels?.length) {
        selectedChannelId = playbook.channels[0].id;
      }

      const deliv = manifest?.deliverables ?? {};
      const primaryAppRel: string =
        deliv.primary_app_rel_path || "03_sellable_product/app/productivity_workbench.html";
      const storeRel: string = deliv.storefront_rel_path || "04_storefront/index.html";

      const [appBlob, storeBlob] = await Promise.all([
        fetchFactoryAssetBlob(baseUrl, token, factoryId, primaryAppRel).catch(() => null),
        fetchFactoryAssetBlob(baseUrl, token, factoryId, storeRel).catch(() => null),
      ]);
      if (appBlob) appHtml = await appBlob.text();
      if (storeBlob) storefrontHtml = await storeBlob.text();

      if (deliv.promo_video?.produced && deliv.promo_video?.rel_path) {
        const vBlob = await fetchFactoryAssetBlob(
          baseUrl,
          token,
          factoryId,
          deliv.promo_video.rel_path,
        ).catch(() => null);
        if (vBlob) videoObjectUrl = URL.createObjectURL(vBlob);
      }

      const slides: Array<{ file?: string }> = deliv.carousel_slides ?? [];
      const loadedSlides: Array<{ name: string; url: string }> = [];
      for (const sl of slides) {
        if (!sl?.file) continue;
        const b = await fetchFactoryAssetBlob(
          baseUrl,
          token,
          factoryId,
          `02_social_carousel/${sl.file}`,
        ).catch(() => null);
        if (b) loadedSlides.push({ name: sl.file, url: URL.createObjectURL(b) });
      }
      slideUrls = loadedSlides;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "加载成品详情失败";
    } finally {
      loading = false;
    }
  }

  async function handleOpenFolder(): Promise<void> {
    try {
      const res = await openWealthFactoryFolder(baseUrl, token, factoryId);
      noticeMsg = `已在系统文件管理器打开目录：${res.folder_path}`;
    } catch (err) {
      noticeMsg = err instanceof Error ? err.message : "无法自动打开文件夹";
    }
  }

  function playChime(freq = 740): void {
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now);
      g.gain.setValueAtTime(0.0001, now);
      g.gain.exponentialRampToValueAtTime(0.055, now + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, now + 0.25);
      osc.connect(g);
      g.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.27);
      setTimeout(() => { void ctx.close().catch(() => {}); }, 320);
    } catch {}
  }

  function loadImg(src: string): Promise<HTMLImageElement | null> {
    return new Promise((resolve) => {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = src;
    });
  }

  async function synthPromoReel(): Promise<void> {
    if (synthReelBusy) return;
    if (typeof MediaRecorder === "undefined") {
      noticeMsg = "当前环境暂不支持合成 .webm 视频";
      return;
    }
    synthReelBusy = true;
    synthReelProgress = 0;
    noticeMsg = "正在合成 6 秒有声宣传片…";
    let ac: AudioContext | null = null;
    try {
      const W = 720;
      const H = 960;
      const canvas = document.createElement("canvas");
      canvas.width = W;
      canvas.height = H;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas 初始化失败");

      const sources = slideUrls.length
        ? slideUrls.slice(0, 4).map((s) => s.url)
        : ["/assets/xuanji_delivery_header.jpg"];
      const imgs = (await Promise.all(sources.map((u) => loadImg(u)))).filter(
        (x): x is HTMLImageElement => Boolean(x),
      );

      const stream = canvas.captureStream(30);
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AC) {
        ac = new AC();
        const dest = ac.createMediaStreamDestination();
        const now = ac.currentTime + 0.05;
        const notes = [261.63, 329.63, 392.0, 440.0, 523.25, 659.25, 783.99, 523.25];
        notes.forEach((hz, idx) => {
          const osc = ac!.createOscillator();
          const gain = ac!.createGain();
          osc.type = idx % 2 === 0 ? "triangle" : "sine";
          osc.frequency.setValueAtTime(hz, now + idx * 0.65);
          gain.gain.setValueAtTime(0.0001, now + idx * 0.65);
          gain.gain.exponentialRampToValueAtTime(0.075, now + idx * 0.65 + 0.05);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.65 + 0.85);
          osc.connect(gain);
          gain.connect(dest);
          osc.start(now + idx * 0.65);
          osc.stop(now + idx * 0.65 + 0.9);
        });
        const pad = ac.createOscillator();
        const padG = ac.createGain();
        pad.type = "sine";
        pad.frequency.setValueAtTime(196.0, now);
        padG.gain.setValueAtTime(0.0001, now);
        padG.gain.linearRampToValueAtTime(0.032, now + 0.8);
        padG.gain.linearRampToValueAtTime(0.0001, now + 5.9);
        pad.connect(padG);
        padG.connect(dest);
        pad.start(now);
        pad.stop(now + 6.0);
        dest.stream.getAudioTracks().forEach((t) => stream.addTrack(t));
      }

      const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
        ? "video/webm;codecs=vp9,opus"
        : "video/webm";
      const rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 2_800_000 });
      const chunks: Blob[] = [];
      rec.ondataavailable = (ev) => { if (ev.data.size > 0) chunks.push(ev.data); };
      const done = new Promise<Blob>((resolve) => {
        rec.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
      });
      rec.start();

      const topic = String(manifest?.topic || "东方器物数字成品").slice(0, 22);
      const buyer = String(manifest?.target_buyer || "离线直出 · 即开即用").slice(0, 26);
      const price = String(activeChannel?.recommended_price || "精选成品").slice(0, 14);
      const totalMs = 6000;
      const t0 = performance.now();

      await new Promise<void>((resolve) => {
        function frame(nowMs: number) {
          const elapsed = nowMs - t0;
          const p = Math.min(1, elapsed / totalMs);
          synthReelProgress = Math.round(p * 100);

          ctx!.fillStyle = "#f6f1e7";
          ctx!.fillRect(0, 0, W, H);

          if (imgs.length > 0) {
            const seg = p * imgs.length;
            const idx = Math.min(imgs.length - 1, Math.floor(seg));
            const local = seg - idx;
            const img = imgs[idx];
            const zoom = 1.03 + local * 0.08;
            const scale = Math.max(W / img.width, H / img.height) * zoom;
            const dw = img.width * scale;
            const dh = img.height * scale;
            ctx!.save();
            ctx!.globalAlpha = 0.92;
            ctx!.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
            ctx!.restore();
          }

          const grad = ctx!.createLinearGradient(0, H * 0.45, 0, H);
          grad.addColorStop(0, "rgba(246, 241, 231, 0)");
          grad.addColorStop(0.58, "rgba(246, 241, 231, 0.88)");
          grad.addColorStop(1, "rgba(246, 241, 231, 0.98)");
          ctx!.fillStyle = grad;
          ctx!.fillRect(0, H * 0.45, W, H * 0.55);

          ctx!.strokeStyle = "rgba(201, 169, 106, 0.65)";
          ctx!.lineWidth = 2;
          ctx!.strokeRect(24, 24, W - 48, H - 48);

          const sweepX = -180 + p * (W + 360);
          const shimmer = ctx!.createLinearGradient(sweepX - 80, 0, sweepX + 80, H);
          shimmer.addColorStop(0, "rgba(201, 169, 106, 0)");
          shimmer.addColorStop(0.5, "rgba(255, 245, 214, 0.24)");
          shimmer.addColorStop(1, "rgba(201, 169, 106, 0)");
          ctx!.fillStyle = shimmer;
          ctx!.fillRect(0, 0, W, H);

          ctx!.fillStyle = "#3f6659";
          ctx!.font = "600 22px 'Noto Serif SC', serif";
          ctx!.fillText(price, 52, H - 196);

          ctx!.fillStyle = "#1f2a24";
          ctx!.font = "700 42px 'Noto Serif SC', serif";
          ctx!.fillText(topic, 52, H - 134);

          ctx!.fillStyle = "#5c645e";
          ctx!.font = "500 24px 'Noto Sans SC', sans-serif";
          ctx!.fillText(buyer, 52, H - 84);

          const pulse = 1 + Math.sin(p * Math.PI * 4) * 0.04;
          ctx!.save();
          ctx!.translate(W - 86, H - 110);
          ctx!.scale(pulse, pulse);
          ctx!.fillStyle = "#b64234";
          ctx!.fillRect(-28, -28, 56, 56);
          ctx!.fillStyle = "#f6f1e7";
          ctx!.font = "700 22px 'Noto Serif SC', serif";
          ctx!.textAlign = "center";
          ctx!.textBaseline = "middle";
          ctx!.fillText("璇玑", 0, 2);
          ctx!.restore();

          if (elapsed < totalMs) {
            requestAnimationFrame(frame);
          } else {
            resolve();
          }
        }
        requestAnimationFrame(frame);
      });

      rec.stop();
      const blob = await done;
      if (synthReelUrl) URL.revokeObjectURL(synthReelUrl);
      synthReelUrl = URL.createObjectURL(blob);
      playChime(880);
      noticeMsg = "6 秒有声宣传片已直出，可直接播放或保存";
    } catch (err) {
      noticeMsg = err instanceof Error ? err.message : "合成宣传片失败";
    } finally {
      if (ac) void ac.close().catch(() => {});
      synthReelBusy = false;
    }
  }

  async function copyChannelText(ch: MonetizationChannelCopy, full = true): Promise<void> {
    const text = full ? `${ch.title}\n\n${ch.copy_text}` : ch.title;
    try {
      await navigator.clipboard?.writeText(text);
      playChime(784);
      noticeMsg = `✓ 已复制【${ch.platform}】${full ? "完整文案" : "标题"}，直接粘贴发布即可`;
    } catch {
      noticeMsg = "剪贴板暂不可用，请手动选中复制";
    }
  }

  async function copyHookLine(ch: MonetizationChannelCopy): Promise<void> {
    const lines = ch.copy_text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const hook = lines.find((l) => l.includes("钩子") || l.includes("置顶")) ?? lines[0] ?? ch.title;
    try {
      await navigator.clipboard?.writeText(hook);
      playChime(659.25);
      noticeMsg = `✓ 已复制【${ch.platform}】钩子与置顶语`;
    } catch {
      noticeMsg = "剪贴板暂不可用，请手动选中复制";
    }
  }

  onMount(() => {
    void loadAllAssets();
  });

  onDestroy(() => {
    revokeUrls();
  });
</script>

<div
  class="delivery-backdrop"
  role="presentation"
  onclick={(e) => {
    if (e.target === e.currentTarget) onClose();
  }}
>
  <dialog open class="delivery-modal" aria-label="成品试用与交付舱">
    <header class="dm-head">
      <div>
        <div class="dm-badges">
          <span class="dm-pill gold">
            {manifest?.deliverables?.product_archetype?.badge ?? "🛠️ 完整可售卖数字产品"}
          </span>
          <span class="dm-pill ok">✓ 本地真实成品已通过质检</span>
        </div>
        <h2>{manifest?.topic ?? "正在加载成品包..."}</h2>
        {#if manifest?.target_buyer}
          <p class="dm-sub">精准买单人群：{manifest.target_buyer}</p>
        {/if}
      </div>

      <div class="dm-actions">
        <button type="button" class="dm-btn" onclick={handleOpenFolder}>
          打开目录
        </button>
        <button type="button" class="dm-btn ghost" onclick={onClose}>关闭</button>
      </div>
    </header>

    {#if noticeMsg}
      <div class="dm-notice" role="status">{noticeMsg}</div>
    {/if}

    <div class="dm-tabs" role="tablist">
      <button
        type="button"
        role="tab"
        class:is-active={activeTab === "app"}
        onclick={() => (activeTab = "app")}
      >
        试用成品
      </button>
      <button
        type="button"
        role="tab"
        class:is-active={activeTab === "sell"}
        onclick={() => (activeTab = "sell")}
      >
        上架文案
      </button>
      <button
        type="button"
        role="tab"
        class:is-active={activeTab === "media"}
        onclick={() => (activeTab = "media")}
      >
        视频图卡
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === "store"}
        class:is-active={activeTab === "store"}
        onclick={() => (activeTab = "store")}
      >
        售卖网页
      </button>
    </div>

    <div class="dm-body">
      {#if loading}
        <div class="dm-empty">正在读取本机成品软件、高清图卡与变现文案...</div>
      {:else if errorMsg}
        <div class="dm-empty">{errorMsg}</div>
      {:else if activeTab === "app"}
        {#if appHtml}
          <iframe
            class="dm-iframe"
            title="成品软件在线交互预览"
            srcdoc={appHtml}
            sandbox="allow-scripts allow-downloads allow-modals allow-forms"
          ></iframe>
        {:else}
          <div class="dm-empty">未找到主交互应用 HTML，请点击右上角打开本地文件夹查看。</div>
        {/if}
      {:else if activeTab === "sell"}
        <div class="sell-layout">
          {#if playbook?.beginner_3_step_guide?.length}
            <div class="step3-box">
              <b>🧭 纯小白 3 步拿去换钱指南（零门槛照做即可）：</b>
              <ol>
                {#each playbook.beginner_3_step_guide as step}
                  <li>{step}</li>
                {/each}
              </ol>
            </div>
          {/if}

          {#if playbook?.channels?.length}
            <div class="ch-pills">
              {#each playbook.channels as ch (ch.id)}
                <button
                  type="button"
                  class="ch-pill"
                  class:is-active={selectedChannelId === ch.id}
                  onclick={() => (selectedChannelId = ch.id)}
                >
                  {ch.platform}
                </button>
              {/each}
            </div>

            {#if activeChannel}
              <div class="ch-card">
                <div class="ch-top">
                  <div>
                    <span class="price-tag">建议挂牌价：{activeChannel.recommended_price}</span>
                    <h3>{activeChannel.title}</h3>
                  </div>
                  <div class="ch-btns">
                    <button
                      type="button"
                      class="dm-btn"
                      onclick={() => copyChannelText(activeChannel, false)}
                    >
                      复制标题
                    </button>
                    <button
                      type="button"
                      class="dm-btn"
                      onclick={() => copyHookLine(activeChannel)}
                    >
                      复制钩子
                    </button>
                    <button
                      type="button"
                      class="dm-btn gold"
                      onclick={() => copyChannelText(activeChannel, true)}
                    >
                      复制全文
                    </button>
                  </div>
                </div>
                <pre class="ch-copy">{activeChannel.copy_text}</pre>
              </div>
            {/if}
          {:else}
            <div class="dm-empty">该历史版本暂无多平台文案包，重新生成一套即可自动附带五大平台文案。</div>
          {/if}
        </div>
      {:else if activeTab === "media"}
        <div class="media-layout">
          <div class="video-col">
            <h3>有声宣传成片</h3>
            {#if synthReelUrl}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="dm-video" controls playsinline src={synthReelUrl}></video>
              <div class="dm-video-bar">
                <a href={synthReelUrl} download={`${factoryId || "xuanji-reel"}.webm`} class="slide-dl">保存 .webm</a>
                <button type="button" class="dm-btn" disabled={synthReelBusy} onclick={synthPromoReel}>重录大片</button>
              </div>
            {:else if videoObjectUrl}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="dm-video" controls playsinline src={videoObjectUrl}></video>
              <div class="dm-video-bar">
                <a href={videoObjectUrl} download={`${factoryId || "video"}.mp4`} class="slide-dl">保存 .mp4</a>
                <button type="button" class="dm-btn gold" disabled={synthReelBusy} onclick={synthPromoReel}>
                  {synthReelBusy ? `合成中 ${synthReelProgress}%` : "合成有声片"}
                </button>
              </div>
            {:else}
              <div class="dm-reel-card">
                <p>将当前图卡与卖点直出为 6 秒有声动效宣传片</p>
                <button type="button" class="dm-btn gold" disabled={synthReelBusy} onclick={synthPromoReel}>
                  {synthReelBusy ? `合成中 ${synthReelProgress}%` : "合成宣传片"}
                </button>
              </div>
            {/if}
          </div>
          <div class="slides-col">
            <h3>3:4 高清首图与轮播卡</h3>
            <div class="slides-grid">
              {#each slideUrls as sl (sl.name)}
                <div class="slide-item">
                  <img src={sl.url} alt={sl.name} />
                  <a href={sl.url} download={sl.name} class="slide-dl">保存图卡</a>
                </div>
              {/each}
            </div>
          </div>
        </div>
      {:else if activeTab === "store"}
        {#if storefrontHtml}
          <iframe
            class="dm-iframe"
            title="独立成交售卖页预览"
            srcdoc={storefrontHtml}
            sandbox="allow-scripts allow-modals"
          ></iframe>
        {:else}
          <div class="dm-empty">未读取到售卖落地页文件。</div>
        {/if}
      {/if}
    </div>
  </dialog>
</div>

<style>
  .delivery-backdrop {
    position: fixed;
    inset: 0;
    z-index: 950;
    background: rgba(24, 32, 28, 0.46);
    backdrop-filter: blur(8px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 18px;
  }

  .delivery-modal {
    position: relative;
    margin: 0;
    width: min(1240px, 96vw);
    height: min(860px, 92vh);
    border: 1px solid rgba(182, 152, 92, 0.48);
    border-radius: 18px;
    background: #f6f1e7;
    color: #1f2a24;
    padding: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    box-shadow: 0 28px 72px rgba(24, 32, 28, 0.24);
  }

  .dm-head {
    padding: 18px 22px;
    border-bottom: 1px solid rgba(182, 152, 92, 0.28);
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 14px;
    flex-wrap: wrap;
    background:
      linear-gradient(90deg, rgba(246, 241, 231, 0.94) 0%, rgba(246, 241, 231, 0.84) 55%, rgba(246, 241, 231, 0.56) 100%),
      url('/assets/xuanji_delivery_header.jpg') right center/cover no-repeat;
  }

  .dm-badges {
    display: flex;
    gap: 8px;
    margin-bottom: 6px;
  }

  .dm-pill {
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 10px;
    border-radius: 999px;
  }

  .dm-pill.gold {
    background: rgba(201, 169, 106, 0.22);
    color: #7c5c1f;
  }

  .dm-pill.ok {
    background: rgba(63, 102, 89, 0.14);
    color: #3f6659;
  }

  .dm-head h2 {
    margin: 0;
    font-size: 20px;
    color: #1f2a24;
  }

  .dm-sub {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: #5c645e;
  }

  .dm-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
  }

  .dm-btn {
    padding: 8px 13px;
    border-radius: 9px;
    border: 1px solid rgba(182, 152, 92, 0.36);
    background: rgba(255, 252, 245, 0.92);
    color: #2b352f;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }

  .dm-btn:hover:not(:disabled) {
    border-color: #3f6659;
    background: #ffffff;
  }

  .dm-btn:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }

  .dm-btn.gold {
    border-color: #3f6659;
    background: #3f6659;
    color: #f6f1e7;
  }

  .dm-btn.gold:hover:not(:disabled) {
    background: #335449;
  }

  .dm-btn.ghost {
    background: rgba(246, 241, 231, 0.72);
    color: #5c645e;
  }

  .dm-notice {
    padding: 8px 22px;
    background: rgba(63, 102, 89, 0.1);
    border-bottom: 1px solid rgba(63, 102, 89, 0.22);
    color: #2e5045;
    font-size: 12.5px;
    font-weight: 600;
  }

  .dm-tabs {
    display: flex;
    gap: 6px;
    padding: 10px 22px;
    border-bottom: 1px solid rgba(182, 152, 92, 0.22);
    background: #efe8da;
    overflow-x: auto;
  }

  .dm-tabs button {
    padding: 7px 14px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: transparent;
    color: #6b6456;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: transform 0.15s ease, opacity 0.15s ease, background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }

  .dm-tabs button.is-active {
    background: #3f6659;
    border-color: #3f6659;
    color: #f6f1e7;
  }

  .dm-body {
    flex: 1;
    min-height: 0;
    overflow: auto;
    padding: 18px 22px;
    background: #faf7f0;
  }

  .dm-iframe {
    width: 100%;
    height: 100%;
    min-height: 600px;
    border: 1px solid rgba(182, 152, 92, 0.28);
    border-radius: 12px;
    background: #ffffff;
  }

  .dm-empty {
    padding: 40px;
    text-align: center;
    color: #6b6456;
  }

  .sell-layout {
    display: grid;
    gap: 14px;
  }

  .step3-box {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid rgba(63, 102, 89, 0.22);
    background: rgba(63, 102, 89, 0.06);
    font-size: 13px;
    color: #2b352f;
  }

  .step3-box ol {
    margin: 8px 0 0;
    padding-left: 20px;
    display: grid;
    gap: 4px;
    color: #4a534d;
  }

  .ch-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .ch-pill {
    padding: 7px 14px;
    border-radius: 999px;
    border: 1px solid rgba(182, 152, 92, 0.34);
    background: #ffffff;
    color: #4a534d;
    font-size: 12.5px;
    cursor: pointer;
  }

  .ch-pill.is-active {
    border-color: #3f6659;
    background: #3f6659;
    color: #f6f1e7;
    font-weight: 700;
  }

  .ch-card {
    border: 1px solid rgba(182, 152, 92, 0.28);
    border-radius: 14px;
    padding: 16px;
    background: #ffffff;
  }

  .ch-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }

  .price-tag {
    font-size: 12px;
    color: #3f6659;
    font-weight: 700;
  }

  .ch-top h3 {
    margin: 4px 0 0;
    font-size: 16px;
    color: #1f2a24;
  }

  .ch-btns {
    display: flex;
    gap: 8px;
  }

  .ch-copy {
    margin: 0;
    padding: 14px;
    border-radius: 10px;
    background: #f6f1e7;
    border: 1px solid rgba(182, 152, 92, 0.24);
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 13.5px;
    line-height: 1.65;
    color: #2b352f;
  }

  .media-layout {
    display: grid;
    grid-template-columns: 320px 1fr;
    gap: 18px;
  }

  @media (max-width: 900px) {
    .media-layout {
      grid-template-columns: 1fr;
    }
  }

  .video-col h3,
  .slides-col h3 {
    margin: 0 0 10px;
    font-size: 14.5px;
    color: #3f6659;
  }

  .dm-video {
    width: 100%;
    max-height: 520px;
    border-radius: 12px;
    border: 1px solid rgba(182, 152, 92, 0.34);
    background: #1a211d;
  }

  .dm-video-bar {
    display: flex;
    gap: 8px;
    margin-top: 8px;
    align-items: center;
  }

  .dm-video-bar .slide-dl {
    flex: 1;
  }

  .dm-reel-card {
    border: 1px solid rgba(182, 152, 92, 0.32);
    border-radius: 14px;
    padding: 28px 18px;
    text-align: center;
    background:
      linear-gradient(180deg, rgba(246, 241, 231, 0.88), rgba(246, 241, 231, 0.96)),
      url('/assets/xuanji_delivery_header.jpg') center/cover no-repeat;
    display: grid;
    gap: 14px;
    justify-items: center;
  }

  .dm-reel-card p {
    margin: 0;
    font-size: 13px;
    color: #4a534d;
  }

  .slides-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
    gap: 12px;
  }

  .slide-item {
    border: 1px solid rgba(182, 152, 92, 0.28);
    border-radius: 12px;
    padding: 9px;
    background: #ffffff;
    display: flex;
    flex-direction: column;
    gap: 7px;
    transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
  }

  .slide-item:hover {
    border-color: #3f6659;
    transform: translateY(-2px);
    box-shadow: 0 10px 24px rgba(24, 32, 28, 0.1);
  }

  .slide-item img {
    width: 100%;
    border-radius: 8px;
    display: block;
  }

  .slide-dl {
    text-align: center;
    font-size: 12px;
    font-weight: 600;
    color: #3f6659;
    text-decoration: none;
    padding: 7px 10px;
    border: 1px solid rgba(63, 102, 89, 0.28);
    border-radius: 8px;
    background: rgba(63, 102, 89, 0.08);
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }

  .slide-dl:hover {
    border-color: #3f6659;
    background: #3f6659;
    color: #f6f1e7;
  }

  button:focus-visible {
    outline: none;
    border-color: #3f6659;
    box-shadow: 0 0 0 3px rgba(63, 102, 89, 0.16);
  }
</style>
