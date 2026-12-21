<script lang="ts">
  import { onDestroy } from "svelte";
  import {
    runSynergyOmniflow,
    type ApiClient,
    type ProductRecord,
  } from "./api";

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

  let topic = "";
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let busy = false;
  let stepIdx = 0;
  let stepTimer: ReturnType<typeof setInterval> | null = null;
  let errorMsg = "";
  let noticeMsg = "";

  let activeTitle = "";
  let activeCaption = "";
  let activeVideoUrl = "";
  let handledQuickId = 0;

  $: videoProducts = products.filter((p) => Boolean(p.video_path));

  function clearVideoBlob(): void {
    if (activeVideoUrl) {
      URL.revokeObjectURL(activeVideoUrl);
      activeVideoUrl = "";
    }
  }

  async function loadAndPlayProductVideo(initId: string, verId: string, titleText: string, captionText?: string): Promise<void> {
    if (!client) return;
    clearVideoBlob();
    const blob = await client.downloadVideo(initId, verId);
    activeVideoUrl = URL.createObjectURL(blob);
    activeTitle = titleText;
    activeCaption =
      captionText ||
      `${titleText} ✨ 建议先收藏慢慢看！ #实用干货 #效率提升 #认知破局 #实战分享`;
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
        render_video: true,
      });
      stepIdx = 3;
      await onRefresh();
      const st = res.result?.stages?.studio;
      if (st?.produced && st?.initiative_id && st?.version_id && client) {
        await loadAndPlayProductVideo(
          st.initiative_id,
          st.version_id,
          res.result.goal,
          st.viral_caption || undefined,
        );
        noticeMsg = `🎉 1080p 成片已自动生成完毕！下方可直接播放、下载 MP4 或一键复制发布文案。`;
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
    noticeMsg = "✓ 已复制短视频发布文案与热门标签！可直接发到抖音、视频号或小红书。";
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
    <div class="v-row">
      <input
        type="text"
        class="v-input"
        bind:value={topic}
        disabled={busy}
        placeholder="输入你想拍的短视频主题（不填也行！直接点右边按钮自动挑爆款选题出片）"
      />
      <select class="v-lang" bind:value={language} disabled={busy} aria-label="配音语言">
        <option value="zh-CN">普通话配音</option>
        <option value="zh-HK">粤语配音</option>
      </select>
      <button type="submit" class="v-cta" disabled={busy || !connected}>
        {#if busy}
          ⏳ 正在自动写词配音合成...
        {:else if !topic.trim()}
          🎬 没选题？随机爆款一键出 1080p 大片
        {:else}
          🎬 一键生成 1080p 配音字幕视频
        {/if}
      </button>
    </div>

    <div class="v-chips">
      <span>点一下试试热门选题：</span>
      {#each HOT_VIDEO_TOPICS as item (item)}
        <button type="button" class="v-chip" disabled={busy} onclick={() => generateOneButtonVideo(item)}>
          ⚡ {item}
        </button>
      {/each}
    </div>
  </form>

  {#if busy}
    <div class="v-steps" role="status">
      <div class="vs" class:on={stepIdx >= 1}><b>1</b> 自动撰写黄金3秒钩子口播稿</div>
      <div class="vs" class:on={stepIdx >= 2}><b>2</b> 自动合成语音配音与高清分镜画面</div>
      <div class="vs" class:on={stepIdx >= 3}><b>3</b> 自动压制精排字幕并输出 1080×1920 MP4</div>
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
        <span class="done-badge">✓ 1080×1920 竖屏高清成片就绪</span>
        <h2>{activeTitle}</h2>
        <p class="cap-label">已为你写好配套发布文案（可直接发抖音 / 视频号 / 小红书）：</p>
        <pre class="cap-box">{activeCaption}</pre>
        <div class="p-btns">
          <button type="button" class="v-cta" onclick={downloadActiveMp4}>
            ⬇️ 保存高清 MP4 视频到电脑
          </button>
          <button type="button" class="p-sec-btn" onclick={copyActiveCaption}>
            📋 一键复制发布文案与标签
          </button>
          <button
            type="button"
            class="p-sec-btn"
            onclick={() => onLaunchOneClick(activeTitle, "full_loop")}
          >
            ⚡ 把此视频主题一键做成可卖产品包
          </button>
        </div>
      </div>
    </div>
  {/if}

  {#if videoProducts.length > 0}
    <div class="history-box">
      <h3>🎞️ 我做过的视频库（共 {videoProducts.length} 部 · 点击即可播放或下载）</h3>
      <div class="history-grid">
        {#each videoProducts.slice(0, 9) as prod (prod.id)}
          <div class="h-card">
            <b>{prod.name}</b>
            <small>{prod.modified_at?.slice(0, 16).replace("T", " ") ?? ""}</small>
            <div class="h-btns">
              <button
                type="button"
                class="h-btn gold"
                onclick={() => loadAndPlayProductVideo(prod.initiative_id, prod.version_id, prod.name)}
              >
                ▶️ 立即播放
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
                ⬇️ 下载 MP4
              </button>
            </div>
          </div>
        {/each}
      </div>
    </div>
  {/if}
</section>

<style>
  .video-line {
    display: grid;
    gap: 16px;
    margin-bottom: 18px;
  }

  .v-composer {
    padding: 20px;
    border-radius: 14px;
    border: 1px solid rgba(218, 176, 84, 0.48);
    background: linear-gradient(165deg, rgba(20, 25, 38, 0.96), rgba(10, 13, 20, 0.98));
    display: grid;
    gap: 12px;
  }

  .v-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 10px;
  }

  .v-input {
    min-height: 52px;
    padding: 0 15px;
    border-radius: 10px;
    border: 1px solid #2d3850;
    background: #090d15;
    color: #f4f0e8;
    font-size: 15px;
  }

  .v-lang {
    min-height: 52px;
    padding: 0 12px;
    border-radius: 10px;
    border: 1px solid #2d3850;
    background: #101624;
    color: #e9eef7;
    font-size: 13.5px;
  }

  .v-cta {
    min-height: 52px;
    padding: 0 22px;
    border-radius: 10px;
    border: 1px solid rgba(242, 203, 116, 0.9);
    background: linear-gradient(135deg, #ecc265, #c7912e);
    color: #140f05;
    font-size: 15px;
    font-weight: 800;
    cursor: pointer;
    white-space: nowrap;
  }

  .v-chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: #96a1b5;
  }

  .v-chip {
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid #28334a;
    background: #111725;
    color: #d6dfef;
    font-size: 12px;
    cursor: pointer;
  }

  .v-chip:hover:not(:disabled) {
    border-color: #dfaf4d;
    color: #fae0a2;
  }

  .v-steps {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
  }

  .vs {
    padding: 12px;
    border-radius: 10px;
    border: 1px solid #242e42;
    background: #0f1420;
    color: #8893a7;
    font-size: 13px;
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .vs.on {
    border-color: rgba(224, 178, 82, 0.75);
    background: rgba(224, 178, 82, 0.12);
    color: #fae3ad;
    font-weight: 600;
  }

  .vs b {
    width: 20px;
    height: 20px;
    border-radius: 50%;
    background: rgba(224, 178, 82, 0.25);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 11.5px;
  }

  .v-err {
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(220, 120, 90, 0.14);
    border: 1px solid rgba(220, 120, 90, 0.4);
    color: #f7c5b4;
  }

  .v-ok {
    padding: 10px 14px;
    border-radius: 8px;
    background: rgba(69, 196, 158, 0.13);
    border: 1px solid rgba(69, 196, 158, 0.38);
    color: #9af0d4;
  }

  .player-showcase {
    padding: 18px;
    border-radius: 14px;
    border: 1px solid rgba(69, 196, 158, 0.42);
    background: #101623;
    display: grid;
    grid-template-columns: 280px minmax(0, 1fr);
    gap: 20px;
    align-items: start;
  }

  .player-box video {
    width: 100%;
    max-height: 490px;
    border-radius: 10px;
    background: #000;
    border: 1px solid #2b374e;
  }

  .done-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    background: rgba(69, 196, 158, 0.18);
    color: #84efc9;
    font-size: 12px;
    font-weight: 700;
  }

  .player-meta h2 {
    margin: 8px 0;
    font-size: 20px;
  }

  .cap-label {
    margin: 8px 0 6px;
    font-size: 12.5px;
    color: #9aa5b8;
  }

  .cap-box {
    padding: 12px;
    border-radius: 8px;
    background: #090d15;
    border: 1px solid #243048;
    white-space: pre-wrap;
    word-break: break-word;
    font-size: 13.5px;
    color: #e6ecf7;
  }

  .p-btns {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 14px;
  }

  .p-sec-btn {
    min-height: 52px;
    padding: 0 18px;
    border-radius: 10px;
    border: 1px solid #32405d;
    background: #172033;
    color: #edf2fa;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }

  .history-box {
    padding: 16px;
    border-radius: 12px;
    border: 1px solid #232d42;
    background: rgba(11, 15, 23, 0.86);
    display: grid;
    gap: 12px;
  }

  .history-box h3 {
    margin: 0;
    font-size: 15px;
    color: #f4dca0;
  }

  .history-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .h-card {
    padding: 12px;
    border-radius: 9px;
    border: 1px solid #253046;
    background: #121826;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .h-card b {
    font-size: 13.5px;
    line-height: 1.4;
  }

  .h-card small {
    font-size: 11.5px;
    color: #8893a7;
  }

  .h-btns {
    display: flex;
    gap: 6px;
    margin-top: auto;
    padding-top: 6px;
  }

  .h-btn {
    flex: 1;
    padding: 7px 11px;
    border-radius: 8px;
    border: 1px solid rgba(47, 59, 84, 0.9);
    background: linear-gradient(180deg, rgba(28, 36, 54, 0.92), rgba(18, 24, 37, 0.96));
    color: #e8edf6;
    font-size: 12px;
    cursor: pointer;
    box-shadow: inset 0 1px 0 rgba(255, 250, 236, 0.05);
    transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1), transform 0.14s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  }

  .h-btn:hover {
    border-color: rgba(200, 162, 74, 0.42);
    transform: translateY(-0.5px);
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 250, 236, 0.08);
  }

  .h-btn:active {
    transform: translateY(0) scale(0.985);
  }

  .h-btn.gold {
    border-color: rgba(224, 178, 82, 0.58);
    background: linear-gradient(180deg, rgba(58, 45, 16, 0.92), rgba(32, 25, 10, 0.96));
    color: #fae3aa;
    font-weight: 700;
    box-shadow: inset 0 1px 0 rgba(248, 224, 162, 0.22);
  }

  .h-btn.gold:hover {
    border-color: rgba(248, 224, 162, 0.85);
    background: linear-gradient(180deg, rgba(72, 56, 20, 0.95), rgba(40, 31, 12, 0.98));
    box-shadow: 0 8px 20px rgba(200, 162, 74, 0.2), inset 0 1px 0 rgba(255, 244, 212, 0.32);
  }

  @media (max-width: 900px) {
    .v-row,
    .v-steps,
    .player-showcase,
    .history-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
