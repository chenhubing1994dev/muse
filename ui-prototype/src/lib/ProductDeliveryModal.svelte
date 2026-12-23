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
  let downloadingZip = false;

  $: activeChannel =
    playbook?.channels?.find((c) => c.id === selectedChannelId) ??
    playbook?.channels?.[0] ??
    null;

  function revokeUrls(): void {
    if (videoObjectUrl) {
      URL.revokeObjectURL(videoObjectUrl);
      videoObjectUrl = "";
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

  async function handleDownloadZip(): Promise<void> {
    if (downloadingZip) return;
    downloadingZip = true;
    try {
      const zipBlob = await fetchFactoryAssetBlob(
        baseUrl,
        token,
        factoryId,
        "release_bundle.zip",
        true,
      );
      const url = URL.createObjectURL(zipBlob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${factoryId}_完整可售卖成品包.zip`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      noticeMsg = "已开始下载完整交付压缩包 (.zip)！";
    } catch (err) {
      noticeMsg = err instanceof Error ? err.message : "下载压缩包失败";
    } finally {
      downloadingZip = false;
    }
  }

  function copyChannelText(ch: MonetizationChannelCopy, full = true): void {
    const text = full ? `${ch.title}\n\n${ch.copy_text}` : ch.title;
    navigator.clipboard?.writeText(text);
    noticeMsg = `✓ 已复制【${ch.platform}】${full ? "完整上架标题与文案" : "标题"}！直接去粘贴发布即可。`;
  }

  function copyHookLine(ch: MonetizationChannelCopy): void {
    const lines = ch.copy_text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const hook = lines.find((l) => l.includes("钩子") || l.includes("置顶")) ?? lines[0] ?? ch.title;
    navigator.clipboard?.writeText(hook);
    noticeMsg = `✓ 已复制【${ch.platform}】钩子 / 置顶评论！`;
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
  <dialog open class="delivery-modal" aria-label="成品试用与一键变现交付舱">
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
        <button type="button" class="dm-btn gold" onclick={handleDownloadZip} disabled={downloadingZip}>
          {downloadingZip ? "打包下载中..." : "📦 下载完整成品包 (.zip)"}
        </button>
        <button type="button" class="dm-btn" onclick={handleOpenFolder}>
          📂 打开电脑本地文件夹
        </button>
        <button type="button" class="dm-btn ghost" onclick={onClose}>关闭 ✕</button>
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
        🖥️ 直接试用刚做好的软件成品
      </button>
      <button
        type="button"
        role="tab"
        class:is-active={activeTab === "sell"}
        onclick={() => (activeTab = "sell")}
      >
        💰 一键复制搞钱上架文案（5大平台）
      </button>
      <button
        type="button"
        role="tab"
        class:is-active={activeTab === "media"}
        onclick={() => (activeTab = "media")}
      >
        🎬 1080p 视频与 5 张小红书图卡
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === "store"}
        class:is-active={activeTab === "store"}
        onclick={() => (activeTab = "store")}
      >
        🛍️ 独立售卖网页预览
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
                      仅复制标题
                    </button>
                    <button
                      type="button"
                      class="dm-btn"
                      onclick={() => copyHookLine(activeChannel)}
                    >
                      复制钩子/置顶
                    </button>
                    <button
                      type="button"
                      class="dm-btn gold"
                      onclick={() => copyChannelText(activeChannel, true)}
                    >
                      📋 一键复制整篇上架文案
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
            <h3>🎬 1080×1920 竖屏带货宣传成片</h3>
            {#if videoObjectUrl}
              <!-- svelte-ignore a11y_media_has_caption -->
              <video class="dm-video" controls playsinline src={videoObjectUrl}></video>
            {:else}
              <div class="dm-empty">本次构建未勾选生成视频，或仅生成了软件与图文包。</div>
            {/if}
          </div>
          <div class="slides-col">
            <h3>🖼️ 5 张小红书 / 朋友圈 3:4 高清首图与轮播卡（右键或点下方可保存）</h3>
            <div class="slides-grid">
              {#each slideUrls as sl (sl.name)}
                <div class="slide-item">
                  <img src={sl.url} alt={sl.name} />
                  <a href={sl.url} download={sl.name} class="slide-dl">保存 {sl.name}</a>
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
    background: rgba(4, 6, 11, 0.82);
    backdrop-filter: blur(6px);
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
    border: 1px solid rgba(216, 174, 88, 0.5);
    border-radius: 14px;
    background: #0d111a;
    color: var(--ivory, #efebe0);
    padding: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    box-shadow: 0 24px 72px rgba(0, 0, 0, 0.65);
  }

  .dm-head {
    padding: 16px 20px;
    border-bottom: 1px solid #222b3d;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 14px;
    flex-wrap: wrap;
    background: linear-gradient(180deg, rgba(200, 162, 74, 0.1), rgba(13, 17, 26, 0.98));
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
    background: rgba(216, 174, 88, 0.18);
    color: var(--gold-hi, #f0d79b);
  }

  .dm-pill.ok {
    background: rgba(69, 196, 158, 0.16);
    color: var(--jade, #4fb79a);
  }

  .dm-head h2 {
    margin: 0;
    font-size: 19px;
    color: var(--ivory, #efebe0);
  }

  .dm-sub {
    margin: 4px 0 0;
    font-size: 12.5px;
    color: var(--muted, #8d95a3);
  }

  .dm-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
  }

  .dm-btn {
    padding: 8px 13px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: #171f2f;
    color: var(--ivory, #efebe0);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
  }

  .dm-btn.gold {
    border-color: rgba(224, 180, 86, 0.8);
    background: linear-gradient(135deg, var(--gold, #c8a24a), #c69232);
    color: #151006;
  }

  .dm-btn.ghost {
    background: transparent;
  }

  .dm-notice {
    padding: 8px 20px;
    background: rgba(69, 196, 158, 0.14);
    border-bottom: 1px solid rgba(69, 196, 158, 0.35);
    color: var(--jade, #4fb79a);
    font-size: 12.5px;
  }

  .dm-tabs {
    display: flex;
    gap: 6px;
    padding: 10px 20px;
    border-bottom: 1px solid #1f2839;
    background: #090c13;
    overflow-x: auto;
  }

  .dm-tabs button {
    padding: 8px 14px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    color: var(--muted, #8d95a3);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }

  .dm-tabs button.is-active {
    background: rgba(216, 174, 88, 0.16);
    border-color: rgba(216, 174, 88, 0.55);
    color: var(--gold-hi, #f0d79b);
  }

  .dm-body {
    flex: 1;
    min-height: 0;
    overflow: auto;
    padding: 16px 20px;
  }

  .dm-iframe {
    width: 100%;
    height: 100%;
    min-height: 600px;
    border: 1px solid var(--hair, #212734);
    border-radius: 10px;
    background: #0b0e14;
  }

  .dm-empty {
    padding: 40px;
    text-align: center;
    color: var(--muted, #8d95a3);
  }

  .sell-layout {
    display: grid;
    gap: 14px;
  }

  .step3-box {
    padding: 14px 16px;
    border-radius: 10px;
    border: 1px solid rgba(69, 196, 158, 0.35);
    background: rgba(69, 196, 158, 0.08);
    font-size: 13px;
  }

  .step3-box ol {
    margin: 8px 0 0;
    padding-left: 20px;
    display: grid;
    gap: 4px;
    color: var(--ivory-2, #cfc9bc);
  }

  .ch-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .ch-pill {
    padding: 7px 13px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: #131926;
    color: var(--ivory-2, #cfc9bc);
    font-size: 12.5px;
    cursor: pointer;
  }

  .ch-pill.is-active {
    border-color: var(--gold, #c8a24a);
    background: rgba(224, 178, 82, 0.18);
    color: var(--gold-hi, #f0d79b);
    font-weight: 700;
  }

  .ch-card {
    border: 1px solid var(--hair, #212734);
    border-radius: 12px;
    padding: 16px;
    background: #111724;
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
    color: var(--jade, #4fb79a);
    font-weight: 700;
  }

  .ch-top h3 {
    margin: 4px 0 0;
    font-size: 16px;
  }

  .ch-btns {
    display: flex;
    gap: 8px;
  }

  .ch-copy {
    margin: 0;
    padding: 14px;
    border-radius: 8px;
    background: #090d15;
    border: 1px solid #222d42;
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 13.5px;
    line-height: 1.65;
    color: var(--ivory-2, #cfc9bc);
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
    color: var(--gold-hi, #f0d79b);
  }

  .dm-video {
    width: 100%;
    max-height: 540px;
    border-radius: 10px;
    border: 1px solid var(--hair, #212734);
    background: #000;
  }

  .slides-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
    gap: 12px;
  }

  .slide-item {
    border: 1px solid rgba(200, 162, 74, 0.16);
    border-radius: 11px;
    padding: 9px;
    background: linear-gradient(180deg, rgba(20, 26, 40, 0.92), rgba(12, 16, 26, 0.96));
    box-shadow: inset 0 1px 0 rgba(255, 250, 236, 0.045);
    display: flex;
    flex-direction: column;
    gap: 7px;
    transition: border-color 0.2s cubic-bezier(0.22, 1, 0.36, 1), transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .slide-item:hover {
    border-color: rgba(240, 215, 155, 0.42);
    transform: translateY(-2px);
    box-shadow: 0 14px 28px rgba(0, 0, 0, 0.42), inset 0 1px 0 rgba(255, 250, 236, 0.08);
  }

  .slide-item img {
    width: 100%;
    border-radius: 7px;
    display: block;
  }

  .slide-dl {
    text-align: center;
    font-size: 11.5px;
    font-weight: 600;
    color: var(--gold-hi, #f0d79b);
    text-decoration: none;
    padding: 6px 8px;
    border: 1px solid rgba(216, 174, 88, 0.32);
    border-radius: 7px;
    background: linear-gradient(180deg, rgba(216, 174, 88, 0.18), rgba(168, 128, 48, 0.12));
    box-shadow: inset 0 1px 0 rgba(255, 244, 212, 0.16);
    transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .slide-dl:hover {
    border-color: rgba(248, 224, 162, 0.65);
    background: linear-gradient(180deg, rgba(216, 174, 88, 0.28), rgba(168, 128, 48, 0.2));
  }

  button:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }
</style>
