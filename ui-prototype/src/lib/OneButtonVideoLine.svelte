<script lang="ts">
  import { onDestroy } from "svelte";
  import {
    runSynergyOmniflow,
    type ApiClient,
    type ProductRecord,
  } from "./api";
  import {
    resolveGradeStyleBundle,
    type VideoBgmStyle,
    type VideoSubtitleStyle,
    type VideoTransitionStyle,
  } from "./videoStylePresets";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let quickLaunchRequest: {
    id: number;
    goal: string;
    mode: "full_loop" | "video_only" | "research_only";
  } | null = null;
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  const HOT_VIDEO_TOPICS = [
    "普通人用 AI 提升 5 倍效率的三个真实方法",
    "新手下班做副业最容易踩的 3 个大坑",
    "同城实体小店零广告费吸引精准顾客的秘诀",
    "每天只需 15 分钟告别拖延内耗的行动法则",
  ] as const;

  const COLOR_GRADES = [
    { id: "obsidian_gold", label: "黑金 Atelier", swatch: "#c8a24a" },
    { id: "midnight_slate", label: "午夜石板", swatch: "#5d728a" },
    { id: "cinema_teal_orange", label: "青橙电影", swatch: "#3d949b" },
    { id: "clean_editorial", label: "清透纪实", swatch: "#b8c0cc" },
    { id: "hk_neon_cinema", label: "港风霓虹", swatch: "#d4736c" },
  ] as const;

  let topic = "";
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let subtitleStyle: VideoSubtitleStyle = "editorial";
  let colorGrade: string = "obsidian_gold";
  let transitionStyle: VideoTransitionStyle = "cinema";
  let bgmStyle: VideoBgmStyle = "cinema_warm";

  function selectColorGrade(id: string) {
    colorGrade = id;
    const bundle = resolveGradeStyleBundle(id);
    subtitleStyle = bundle.subtitleStyle;
    transitionStyle = bundle.transitionStyle;
    bgmStyle = bundle.bgmStyle;
  }

  let busy = false;
  let stepIdx = 0;
  let stepTimer: ReturnType<typeof setInterval> | null = null;
  let errorMsg = "";
  let noticeMsg = "";

  let activeTitle = "";
  let activeCaption = "";
  let activeVideoUrl = "";
  let handledQuickId = 0;
  let showPresets = false;
  let showSafeZone = true;
  let previewAspect: "9:16" | "16:9" = "9:16";
  let cacheTelemetry: { hitRatePct: number; bytesSavedKb: number } | null = null;

  const GRADE_PREVIEW_STYLES: Record<string, { bg: string; accent: string; filter: string; subGlow: string }> = {
    obsidian_gold: {
      bg: "radial-gradient(circle at 28% 24%, rgba(200,162,74,0.28), rgba(11,14,22,0.96) 66%)",
      accent: "#e8c87a",
      filter: "contrast(1.06) saturate(0.95)",
      subGlow: "rgba(200,162,74,0.22)",
    },
    midnight_slate: {
      bg: "radial-gradient(circle at 30% 22%, rgba(93,114,138,0.34), rgba(9,13,20,0.96) 68%)",
      accent: "#b7c9de",
      filter: "contrast(1.04) saturate(0.88)",
      subGlow: "rgba(93,114,138,0.24)",
    },
    cinema_teal_orange: {
      bg: "radial-gradient(circle at 75% 24%, rgba(224,142,84,0.28), transparent 52%), radial-gradient(circle at 22% 70%, rgba(61,148,155,0.32), rgba(7,12,18,0.96) 70%)",
      accent: "#f0b07a",
      filter: "contrast(1.1) saturate(1.12)",
      subGlow: "rgba(61,148,155,0.25)",
    },
    clean_editorial: {
      bg: "radial-gradient(circle at 30% 25%, rgba(184,192,204,0.24), rgba(16,19,26,0.94) 68%)",
      accent: "#e6ebf2",
      filter: "contrast(1.02) brightness(1.04)",
      subGlow: "rgba(184,192,204,0.2)",
    },
    hk_neon_cinema: {
      bg: "radial-gradient(circle at 78% 22%, rgba(212,115,108,0.32), transparent 52%), radial-gradient(circle at 22% 78%, rgba(84,174,168,0.26), rgba(9,10,16,0.96) 70%)",
      accent: "#f29d94",
      filter: "contrast(1.12) saturate(1.16)",
      subGlow: "rgba(212,115,108,0.24)",
    },
  };

  $: previewTone = GRADE_PREVIEW_STYLES[colorGrade] ?? GRADE_PREVIEW_STYLES.obsidian_gold;
  $: previewHeadline = topic.trim() ? topic.trim().slice(0, 14) : "每日 15 分钟行动法则";

  $: videoProducts = products.filter((p) => Boolean(p.video_path));
  $: activeGrade = COLOR_GRADES.find((g) => g.id === colorGrade) ?? COLOR_GRADES[0];

  function clearVideoBlob(): void {
    if (activeVideoUrl) {
      URL.revokeObjectURL(activeVideoUrl);
      activeVideoUrl = "";
    }
  }

  async function loadAndPlayProductVideo(
    initId: string,
    verId: string,
    titleText: string,
    captionText?: string,
  ): Promise<void> {
    if (!client) return;
    clearVideoBlob();
    const blob = await client.downloadVideo(initId, verId);
    activeVideoUrl = URL.createObjectURL(blob);
    activeTitle = titleText;
    activeCaption =
      captionText ||
      `${titleText}\n建议先收藏慢看，按步骤直接落地。\n#实用干货 #效率提升 #认知破局 #实战分享`;
  }

  async function generateOneButtonVideo(overrideTopic?: string): Promise<void> {
    if (busy || !connected || !baseUrl) return;
    if (overrideTopic !== undefined) topic = overrideTopic;
    busy = true;
    stepIdx = 1;
    errorMsg = "";
    noticeMsg = "";
    if (stepTimer) clearInterval(stepTimer);
    stepTimer = setInterval(() => {
      if (stepIdx < 3) stepIdx += 1;
    }, 2800);

    try {
      const chosenTopic =
        topic.trim() ||
        HOT_VIDEO_TOPICS[Math.floor(Math.random() * HOT_VIDEO_TOPICS.length)];
      const res = await runSynergyOmniflow(baseUrl, token, {
        goal: chosenTopic,
        mode: "video_only",
        language,
        color_grade: colorGrade,
        subtitle_style: subtitleStyle,
        transition_style: transitionStyle,
        bgm_style: bgmStyle,
        render_video: true,
      });
      stepIdx = 3;
      await onRefresh();
      const st = res.result?.stages?.studio;
      const rawCache = (st as Record<string, any> | undefined)?.cache_stats;
      if (rawCache && typeof rawCache === "object") {
        const rate = typeof rawCache.scene_hit_rate === "number"
          ? rawCache.scene_hit_rate
          : typeof rawCache.store?.hit_rate === "number"
            ? rawCache.store.hit_rate
            : null;
        const savedBytes = typeof rawCache.store?.bytes_saved === "number" ? rawCache.store.bytes_saved : 0;
        if (rate !== null) {
          cacheTelemetry = {
            hitRatePct: Math.round(rate * 100),
            bytesSavedKb: Math.round(savedBytes / 1024),
          };
        }
      }
      if (st?.produced && st?.initiative_id && st?.version_id && client) {
        await loadAndPlayProductVideo(
          st.initiative_id,
          st.version_id,
          res.result.goal,
          st.viral_caption || undefined,
        );
        noticeMsg = "1080×1920 母带成片已就绪，可直接预览、下载 MP4 或复制配套文案。";
      } else {
        errorMsg = "视频合成未返回有效文件，请确认本机已安装 ffmpeg。";
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "视频生成失败";
    } finally {
      if (stepTimer) {
        clearInterval(stepTimer);
        stepTimer = null;
      }
      busy = false;
    }
  }

  function downloadActiveMp4(): void {
    if (!activeVideoUrl) return;
    const a = document.createElement("a");
    a.href = activeVideoUrl;
    a.download = `${(activeTitle || "muse_video").slice(0, 24)}.mp4`;
    a.click();
  }

  function copyActiveCaption(): void {
    if (!activeCaption) return;
    navigator.clipboard?.writeText(activeCaption);
    noticeMsg = "已复制配套发布文案与标签，可直接粘贴至抖音、视频号或小红书。";
  }

  $: if (
    connected &&
    baseUrl &&
    quickLaunchRequest &&
    quickLaunchRequest.mode === "video_only" &&
    quickLaunchRequest.id !== handledQuickId
  ) {
    handledQuickId = quickLaunchRequest.id;
    void generateOneButtonVideo(quickLaunchRequest.goal);
  }

  onDestroy(() => {
    if (stepTimer) clearInterval(stepTimer);
    clearVideoBlob();
  });
</script>

<section class="video-line">
  <form
    class="v-composer"
    onsubmit={(e) => {
      e.preventDefault();
      void generateOneButtonVideo();
    }}
  >
    <header class="v-head">
      <div class="v-kicker-wrap">
        <span class="v-kicker">STUDIO · 02</span>
        <span class="v-dot" aria-hidden="true"></span>
        <span class="v-spec">1080×1920 · BT.709 · AAC 256k</span>
      </div>
      <button
        type="button"
        class="v-preset-toggle"
        class:open={showPresets}
        aria-expanded={showPresets}
        onclick={() => (showPresets = !showPresets)}
      >
        <span class="swatch" style="background: {activeGrade.swatch};"></span>
        <span>{activeGrade.label}</span>
        <span class="sep">·</span>
        <span>{subtitleStyle === "editorial" ? "纪实精排" : "动态卡拉OK"}</span>
        <span class="chev" aria-hidden="true">{showPresets ? "收起" : "调校"}</span>
      </button>
    </header>

    <div class="v-row">
      <input
        type="text"
        class="v-input"
        bind:value={topic}
        disabled={busy}
        placeholder="输入你想拍摄的主题；留空则自动挑选高潜选题开拍"
      />
      <select class="v-lang" bind:value={language} disabled={busy} aria-label="配音语言">
        <option value="zh-CN">普通话</option>
        <option value="zh-HK">粤语</option>
      </select>
      <button type="submit" class="v-cta" disabled={busy || !connected}>
        {#if busy}
          <span class="spinner" aria-hidden="true"></span>
          <span>合成成片中</span>
        {:else if !topic.trim()}
          <span>随机选题 · 一键成片</span>
        {:else}
          <span>一键生成成片</span>
        {/if}
      </button>
    </div>

    {#if showPresets}
      <div class="v-presets" role="group" aria-label="成片质感预设">
        <div class="vp-group">
          <span class="vp-label">调色方案</span>
          <div class="vp-pills">
            {#each COLOR_GRADES as g (g.id)}
              <button
                type="button"
                class="vp-pill"
                class:active={colorGrade === g.id}
                disabled={busy}
                onclick={() => selectColorGrade(g.id)}
              >
                <span class="swatch sm" style="background: {g.swatch};"></span>
                <span>{g.label}</span>
              </button>
            {/each}
          </div>
        </div>

        <div class="vp-split">
          <div class="vp-group">
            <span class="vp-label">字幕排版</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={subtitleStyle === "editorial"}
                disabled={busy}
                onclick={() => (subtitleStyle = "editorial")}
              >
                纪实精排
              </button>
              <button
                type="button"
                class:active={subtitleStyle === "karaoke"}
                disabled={busy}
                onclick={() => (subtitleStyle = "karaoke")}
              >
                动态卡拉OK
              </button>
            </div>
          </div>

          <div class="vp-group">
            <span class="vp-label">镜头转场</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={transitionStyle === "cinema"}
                disabled={busy}
                onclick={() => (transitionStyle = "cinema")}
              >
                电影叠化
              </button>
              <button
                type="button"
                class:active={transitionStyle === "auto"}
                disabled={busy}
                onclick={() => (transitionStyle = "auto")}
              >
                自动节奏
              </button>
            </div>
          </div>

          <div class="vp-group">
            <span class="vp-label">氛围配乐</span>
            <div class="vp-seg">
              <button
                type="button"
                class:active={bgmStyle === "cinema_warm"}
                disabled={busy}
                onclick={() => (bgmStyle = "cinema_warm")}
              >
                暖调氛围
              </button>
              <button
                type="button"
                class:active={bgmStyle === "classic"}
                disabled={busy}
                onclick={() => (bgmStyle = "classic")}
              >
                经典铺底
              </button>
            </div>
          </div>
        </div>

        <div class="vp-preview-row" aria-label="即时风格预览">
          <div
            class="vp-preview-stage"
            class:is-portrait={previewAspect === "9:16"}
            style="background: {previewTone.bg}; filter: {previewTone.filter};"
          >
            <div class="vp-preview-grain"></div>
            {#if showSafeZone}
              <div class="vp-safe-top" aria-hidden="true"><span>顶栏安全区</span></div>
              <div class="vp-safe-bottom" aria-hidden="true"><span>交互安全区</span></div>
            {/if}
            <div class="vp-preview-kicker" style="color: {previewTone.accent};">
              {transitionStyle === "cinema" ? "电影叠化" : "自动节奏"} · {bgmStyle === "cinema_warm" ? "暖调氛围" : "经典铺底"}
            </div>
            <div
              class="vp-preview-sub"
              class:is-karaoke={subtitleStyle === "karaoke"}
              style="--accent: {previewTone.accent}; --sub-glow: {previewTone.subGlow};"
            >
              {#if subtitleStyle === "karaoke"}
                <span>{previewHeadline.slice(0, 4)}</span><mark>{previewHeadline.slice(4, 9) || "核心节奏"}</mark><span>{previewHeadline.slice(9)}</span>
              {:else}
                {previewHeadline}
              {/if}
            </div>
          </div>

          <div class="vp-preview-meta">
            <div class="vp-preview-title">即时风格预览</div>
            <p class="vp-preview-desc">
              无需等待 FFmpeg 渲染，切换调色、字幕排版与安全区即刻核对构图比例。
            </p>
            <div class="vp-preview-actions">
              <button
                type="button"
                class="vp-pill"
                class:active={previewAspect === "9:16"}
                onclick={() => (previewAspect = "9:16")}
              >
                <span>9:16</span>
              </button>
              <button
                type="button"
                class="vp-pill"
                class:active={previewAspect === "16:9"}
                onclick={() => (previewAspect = "16:9")}
              >
                <span>16:9</span>
              </button>
              <button
                type="button"
                class="vp-pill"
                class:active={showSafeZone}
                onclick={() => (showSafeZone = !showSafeZone)}
              >
                <span>{showSafeZone ? "隐藏安全区" : "显示安全区"}</span>
              </button>
              {#if cacheTelemetry}
                <span class="vp-cache-pill">
                  缓存命中 {cacheTelemetry.hitRatePct}%{#if cacheTelemetry.bytesSavedKb > 0} · 省 {cacheTelemetry.bytesSavedKb} KB{/if}
                </span>
              {/if}
            </div>
          </div>
        </div>
      </div>
    {/if}

    <div class="v-chips">
      <span class="v-chips-label">灵感选题</span>
      {#each HOT_VIDEO_TOPICS as item (item)}
        <button type="button" class="v-chip" disabled={busy} onclick={() => generateOneButtonVideo(item)}>
          {item}
        </button>
      {/each}
    </div>
  </form>

  {#if busy}
    <div class="v-steps" role="status" aria-live="polite">
      <div class="vs" class:on={stepIdx >= 1} class:cur={stepIdx === 1}>
        <span class="vs-num">01</span>
        <span class="vs-text">黄金开场与结构化口播脚本</span>
      </div>
      <div class="vs" class:on={stepIdx >= 2} class:cur={stepIdx === 2}>
        <span class="vs-num">02</span>
        <span class="vs-text">语音合成与五原型分镜渲染</span>
      </div>
      <div class="vs" class:on={stepIdx >= 3} class:cur={stepIdx === 3}>
        <span class="vs-num">03</span>
        <span class="vs-text">精排字幕压制与 BT.709 母带封装</span>
      </div>
    </div>
  {/if}

  {#if errorMsg}
    <div class="v-err" role="alert">{errorMsg}</div>
  {/if}
  {#if noticeMsg}
    <div class="v-ok" role="status">{noticeMsg}</div>
  {/if}

  {#if activeVideoUrl}
    <div class="player-showcase">
      <div class="player-box">
        <!-- svelte-ignore a11y_media_has_caption -->
        <video controls autoplay playsinline src={activeVideoUrl}></video>
      </div>
      <div class="player-meta">
        <div class="meta-top">
          <span class="done-badge">母带就绪 · 1080×1920</span>
          <span class="meta-tag">{activeGrade.label}</span>
        </div>
        <h2>{activeTitle}</h2>
        <p class="cap-label">配套发行文案（抖音 / 视频号 / 小红书）</p>
        <pre class="cap-box">{activeCaption}</pre>
        <div class="p-btns">
          <button type="button" class="v-cta" onclick={downloadActiveMp4}>
            下载高清 MP4
          </button>
          <button type="button" class="p-sec-btn" onclick={copyActiveCaption}>
            复制文案与标签
          </button>
          <button
            type="button"
            class="p-sec-btn accent"
            onclick={() => onLaunchOneClick(activeTitle, "full_loop")}
          >
            升级为可售产品包
          </button>
        </div>
      </div>
    </div>
  {/if}

  {#if videoProducts.length > 0}
    <div class="history-box">
      <header class="history-head">
        <h3>成片档案馆</h3>
        <span class="history-count">{videoProducts.length} 部作品</span>
      </header>
      <div class="history-grid">
        {#each videoProducts.slice(0, 9) as prod (prod.id)}
          <article class="h-card">
            <b title={prod.name}>{prod.name}</b>
            <small>{prod.modified_at?.slice(0, 16).replace("T", " ") ?? ""}</small>
            <div class="h-btns">
              <button
                type="button"
                class="h-btn gold"
                onclick={() => loadAndPlayProductVideo(prod.initiative_id, prod.version_id, prod.name)}
              >
                预览
              </button>
              <button
                type="button"
                class="h-btn"
                onclick={async () => {
                  if (!client) return;
                  const b = await client.downloadVideo(prod.initiative_id, prod.version_id);
                  const u = URL.createObjectURL(b);
                  const a = document.createElement("a");
                  a.href = u;
                  a.download = `${prod.name.slice(0, 20)}.mp4`;
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(u), 3000);
                }}
              >
                下载
              </button>
            </div>
          </article>
        {/each}
      </div>
    </div>
  {/if}
</section>

<style>
  .video-line {
    display: grid;
    gap: 18px;
    margin-bottom: 22px;
    color: var(--ivory, #efebe0);
  }

  .v-composer {
    padding: 22px 24px 20px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid rgba(200, 162, 74, 0.34);
    background:
      radial-gradient(120% 90% at 100% 0%, rgba(200, 162, 74, 0.08), transparent 55%),
      linear-gradient(180deg, rgba(20, 24, 36, 0.92), rgba(10, 13, 20, 0.96));
    box-shadow:
      var(--shadow-1, 0 10px 30px rgba(0, 0, 0, 0.45)),
      inset 0 1px 0 rgba(240, 215, 155, 0.14);
    backdrop-filter: blur(18px);
    display: grid;
    gap: 14px;
  }

  .v-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .v-kicker-wrap {
    display: inline-flex;
    align-items: center;
    gap: 9px;
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.14em;
    color: var(--muted, #8d95a3);
  }

  .v-kicker {
    color: var(--gold, #c8a24a);
    font-weight: 600;
  }

  .v-dot {
    width: 3px;
    height: 3px;
    border-radius: 999px;
    background: rgba(200, 162, 74, 0.55);
  }

  .v-preset-toggle {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 12px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.85);
    color: var(--ivory-2, #cfc9bc);
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
  }

  .v-preset-toggle:hover,
  .v-preset-toggle.open {
    border-color: rgba(200, 162, 74, 0.48);
    color: var(--ivory, #efebe0);
    background: rgba(24, 29, 42, 0.95);
  }

  .v-preset-toggle .sep {
    color: var(--hair, #212734);
  }

  .v-preset-toggle .chev {
    color: var(--gold, #c8a24a);
    font-weight: 600;
    margin-left: 2px;
  }

  .swatch {
    width: 8px;
    height: 8px;
    border-radius: 999px;
    box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.24);
  }

  .swatch.sm {
    width: 7px;
    height: 7px;
  }

  .v-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 108px auto;
    gap: 10px;
  }

  .v-input {
    min-height: 48px;
    padding: 0 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.92);
    color: var(--ivory, #efebe0);
    font-size: 14px;
    box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.42);
    transition: border-color 0.18s ease, box-shadow 0.18s ease;
  }

  .v-input::placeholder {
    color: rgba(141, 149, 163, 0.72);
  }

  .v-input:focus-visible,
  .v-lang:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14), inset 0 1px 3px rgba(0, 0, 0, 0.42);
  }

  .v-lang {
    min-height: 48px;
    padding: 0 12px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    color: var(--ivory-2, #cfc9bc);
    font-size: 13px;
    cursor: pointer;
  }

  .v-cta {
    min-height: 48px;
    padding: 0 22px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(240, 215, 155, 0.75);
    background: linear-gradient(135deg, #e7c476 0%, #c8a24a 52%, #a87f2e 100%);
    color: #120d05;
    font-size: 13.5px;
    font-weight: 700;
    letter-spacing: 0.03em;
    cursor: pointer;
    white-space: nowrap;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    box-shadow: 0 6px 18px rgba(200, 162, 74, 0.2), inset 0 1px 0 rgba(255, 248, 224, 0.48);
    transition: transform 0.14s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.18s ease, filter 0.18s ease;
  }

  .v-cta:hover:not(:disabled) {
    filter: brightness(1.06);
    transform: translateY(-1px);
    box-shadow: 0 10px 24px rgba(200, 162, 74, 0.28), inset 0 1px 0 rgba(255, 248, 224, 0.56);
  }

  .v-cta:active:not(:disabled) {
    transform: translateY(0) scale(0.985);
  }

  .v-cta:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }

  .spinner {
    width: 13px;
    height: 13px;
    border-radius: 999px;
    border: 2px solid rgba(18, 13, 5, 0.26);
    border-top-color: #120d05;
    animation: muse-spin 0.8s linear infinite;
  }

  @keyframes muse-spin {
    to {
      transform: rotate(360deg);
    }
  }

  .v-presets {
    padding: 14px 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(8, 10, 16, 0.72);
    display: grid;
    gap: 12px;
  }

  .vp-split {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .vp-group {
    display: grid;
    gap: 7px;
  }

  .vp-label {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.12em;
    color: var(--muted, #8d95a3);
  }

  .vp-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .vp-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel, #10131c);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .vp-pill.active,
  .vp-pill:hover:not(:disabled) {
    border-color: rgba(200, 162, 74, 0.56);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.09);
  }


  .vp-preview-row {
    display: grid;
    grid-template-columns: 196px minmax(0, 1fr);
    gap: 14px;
    align-items: center;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
  }

  .vp-preview-stage {
    position: relative;
    aspect-ratio: 16 / 9;
    border-radius: 9px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    overflow: hidden;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 14px 12px 22px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
    transition: background 0.25s ease, filter 0.25s ease;
  }

  .vp-preview-grain {
    position: absolute;
    inset: 0;
    pointer-events: none;
    background: linear-gradient(180deg, rgba(0, 0, 0, 0.18), transparent 36%, rgba(0, 0, 0, 0.44));
  }

  .vp-safe-top,
  .vp-safe-bottom {
    position: absolute;
    left: 6px;
    right: 6px;
    border: 1px dashed rgba(240, 215, 155, 0.34);
    pointer-events: none;
    display: flex;
    justify-content: flex-end;
    padding: 1px 4px;
  }

  .vp-safe-top {
    top: 4px;
    height: 15%;
    border-bottom-style: dashed;
    align-items: flex-start;
  }

  .vp-safe-bottom {
    bottom: 4px;
    height: 20%;
    align-items: flex-end;
  }

  .vp-safe-top span,
  .vp-safe-bottom span {
    font: 9px/1 var(--font-data, ui-monospace, monospace);
    color: rgba(240, 215, 155, 0.72);
    letter-spacing: 0.04em;
  }

  .vp-preview-kicker {
    position: relative;
    z-index: 1;
    font: 9px/1.2 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.08em;
    opacity: 0.88;
    margin-bottom: 5px;
  }

  .vp-preview-sub {
    position: relative;
    z-index: 1;
    max-width: 92%;
    text-align: center;
    font-size: 12px;
    line-height: 1.3;
    letter-spacing: 0.04em;
    color: #f4efe3;
    padding: 3px 8px;
    border-radius: 5px;
    background: rgba(8, 10, 16, 0.56);
    border: 1px solid rgba(255, 255, 255, 0.12);
    box-shadow: 0 2px 10px var(--sub-glow, rgba(0, 0, 0, 0.35));
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .vp-preview-sub.is-karaoke {
    font-weight: 600;
    letter-spacing: 0.02em;
    background: rgba(6, 8, 14, 0.68);
  }

  .vp-preview-stage.is-portrait {
    aspect-ratio: 9 / 16;
    max-width: 118px;
    justify-self: center;
    padding: 18px 8px 28px;
  }

  .vp-preview-sub mark {
    background: transparent;
    color: var(--accent, #f0d79b);
    text-shadow: 0 0 10px var(--sub-glow, rgba(200, 162, 74, 0.35));
    animation: atelierBeat 2.4s ease-in-out infinite;
  }

  @keyframes atelierBeat {
    0%, 100% { opacity: 0.92; filter: brightness(1); }
    50% { opacity: 1; filter: brightness(1.18); }
  }

  .vp-cache-pill {
    display: inline-flex;
    align-items: center;
    padding: 4px 9px;
    border-radius: 999px;
    font: 10px/1.2 var(--font-data, ui-monospace, monospace);
    border: 1px solid rgba(200, 162, 74, 0.36);
    background: rgba(200, 162, 74, 0.08);
    color: var(--gold-hi, #f0d79b);
  }

  .vp-preview-meta {
    display: grid;
    gap: 6px;
  }

  .vp-preview-title {
    font-size: 12px;
    font-weight: 600;
    color: var(--ivory, #ece6d9);
    letter-spacing: 0.03em;
  }

  .vp-preview-desc {
    margin: 0;
    font-size: 11px;
    line-height: 1.5;
    color: var(--muted, #8d95a3);
  }

  .vp-preview-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 7px;
    margin-top: 2px;
  }

  .vp-seg {
    display: grid;
    grid-template-columns: 1fr 1fr;
    padding: 3px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.85);
    gap: 2px;
  }

  .vp-seg button {
    padding: 5px 8px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: var(--muted, #8d95a3);
    font-size: 12px;
    cursor: pointer;
    transition: background 0.16s ease, color 0.16s ease;
  }

  .vp-seg button.active {
    background: rgba(200, 162, 74, 0.16);
    color: var(--gold-hi, #f0d79b);
    font-weight: 600;
  }

  .v-chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 7px;
  }

  .v-chips-label {
    font: 10px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.12em;
    color: var(--muted, #8d95a3);
    margin-right: 4px;
  }

  .v-chip {
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.65);
    color: var(--ivory-2, #cfc9bc);
    font-size: 11.5px;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .v-chip:hover:not(:disabled) {
    border-color: rgba(200, 162, 74, 0.48);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.06);
  }

  .v-steps {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
  }

  .vs {
    padding: 13px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair-soft, #171c26);
    background: rgba(12, 15, 22, 0.88);
    color: var(--muted, #8d95a3);
    font-size: 12.5px;
    display: flex;
    align-items: center;
    gap: 10px;
    transition: border-color 0.25s ease, color 0.25s ease, background 0.25s ease;
  }

  .vs-num {
    font: 600 11px/1 var(--font-data, ui-monospace, monospace);
    padding: 5px 7px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .vs.on {
    border-color: rgba(200, 162, 74, 0.34);
    color: var(--ivory, #efebe0);
  }

  .vs.on .vs-num {
    background: rgba(200, 162, 74, 0.16);
    color: var(--gold-hi, #f0d79b);
  }

  .vs.cur {
    border-color: rgba(200, 162, 74, 0.68);
    background: rgba(200, 162, 74, 0.06);
  }

  .v-err {
    padding: 11px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(196, 84, 74, 0.45);
    background: rgba(196, 84, 74, 0.1);
    color: #f4b7b0;
    font-size: 13px;
  }

  .v-ok {
    padding: 11px 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid rgba(79, 183, 154, 0.42);
    background: rgba(79, 183, 154, 0.09);
    color: #a9e6d5;
    font-size: 13px;
  }

  .player-showcase {
    padding: 22px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid var(--hair, #212734);
    background: linear-gradient(180deg, rgba(16, 19, 28, 0.94), rgba(9, 12, 18, 0.98));
    box-shadow: var(--shadow-2, 0 24px 70px rgba(0, 0, 0, 0.55));
    display: grid;
    grid-template-columns: 280px minmax(0, 1fr);
    gap: 24px;
    align-items: start;
  }

  .player-box {
    border-radius: 12px;
    overflow: hidden;
    background: #000;
    border: 1px solid rgba(200, 162, 74, 0.28);
    box-shadow: 0 14px 34px rgba(0, 0, 0, 0.55);
  }

  .player-box video {
    width: 100%;
    display: block;
    aspect-ratio: 9 / 16;
    object-fit: cover;
  }

  .player-meta {
    display: grid;
    gap: 12px;
    padding-top: 2px;
  }

  .meta-top {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .done-badge {
    font: 600 10.5px/1 var(--font-data, ui-monospace, monospace);
    letter-spacing: 0.08em;
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid rgba(79, 183, 154, 0.45);
    background: rgba(79, 183, 154, 0.1);
    color: var(--jade, #4fb79a);
  }

  .meta-tag {
    font-size: 11px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid rgba(200, 162, 74, 0.3);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.08);
  }

  .player-meta h2 {
    margin: 0;
    font: 600 20px/1.38 var(--font-display, Georgia, serif);
    letter-spacing: 0.02em;
    color: var(--ivory, #efebe0);
  }

  .cap-label {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--muted, #8d95a3);
  }

  .cap-box {
    margin: 0;
    padding: 14px 16px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(6, 8, 13, 0.85);
    color: var(--ivory-2, #cfc9bc);
    font: 13px/1.7 var(--font-ui, system-ui, sans-serif);
    white-space: pre-wrap;
    word-break: break-word;
  }

  .p-btns {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    padding-top: 4px;
  }

  .p-sec-btn {
    min-height: 44px;
    padding: 0 18px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
  }

  .p-sec-btn:hover {
    border-color: rgba(200, 162, 74, 0.45);
    color: var(--ivory, #efebe0);
  }

  .p-sec-btn.accent {
    border-color: rgba(200, 162, 74, 0.36);
    color: var(--gold-hi, #f0d79b);
    background: rgba(200, 162, 74, 0.08);
  }

  .history-box {
    padding: 18px 20px;
    border-radius: var(--r-lg, 14px);
    border: 1px solid var(--hair, #212734);
    background: linear-gradient(180deg, rgba(16, 19, 28, 0.82), rgba(10, 13, 20, 0.9));
    display: grid;
    gap: 14px;
  }

  .history-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    border-bottom: 1px solid var(--hair-soft, #171c26);
    padding-bottom: 10px;
  }

  .history-head h3 {
    margin: 0;
    font: 600 15px/1.3 var(--font-display, Georgia, serif);
    letter-spacing: 0.04em;
    color: var(--gold-hi, #f0d79b);
  }

  .history-count {
    font: 11px/1 var(--font-data, ui-monospace, monospace);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .history-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .h-card {
    padding: 14px;
    border-radius: var(--r-md, 10px);
    border: 1px solid var(--hair, #212734);
    background: rgba(11, 14, 22, 0.9);
    display: flex;
    flex-direction: column;
    gap: 6px;
    transition: border-color 0.18s ease, transform 0.18s ease;
  }

  .h-card:hover {
    border-color: rgba(200, 162, 74, 0.36);
    transform: translateY(-1px);
  }

  .h-card b {
    font-size: 13px;
    line-height: 1.45;
    color: var(--ivory, #efebe0);
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .h-card small {
    font: 11px/1.2 var(--font-data, ui-monospace, monospace);
    color: var(--muted, #8d95a3);
    font-variant-numeric: tabular-nums;
  }

  .h-btns {
    display: flex;
    gap: 7px;
    margin-top: auto;
    padding-top: 8px;
  }

  .h-btn {
    flex: 1;
    padding: 7px 10px;
    border-radius: 8px;
    border: 1px solid var(--hair, #212734);
    background: var(--panel-2, #141824);
    color: var(--ivory-2, #cfc9bc);
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease, transform 0.14s ease;
  }

  .h-btn:hover {
    border-color: rgba(200, 162, 74, 0.42);
    color: var(--ivory, #efebe0);
    transform: translateY(-0.5px);
  }

  .h-btn.gold {
    border-color: rgba(200, 162, 74, 0.5);
    background: linear-gradient(180deg, rgba(60, 46, 17, 0.88), rgba(30, 24, 10, 0.94));
    color: var(--gold-hi, #f0d79b);
    font-weight: 600;
  }

  .h-btn.gold:hover {
    border-color: rgba(240, 215, 155, 0.78);
    background: linear-gradient(180deg, rgba(74, 57, 21, 0.94), rgba(38, 30, 12, 0.98));
  }

  @media (max-width: 900px) {
    .v-row,
    .v-steps,
    .vp-split,
    .player-showcase,
    .history-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
