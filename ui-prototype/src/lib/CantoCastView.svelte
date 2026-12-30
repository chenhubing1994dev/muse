<script lang="ts">
  import { onDestroy } from "svelte";

  type BeatKey = "hook" | "pain" | "vision";
  interface BeatPreset {
    key: BeatKey;
    index: string;
    label: string;
    timecode: string;
    headline: string;
    subtitle: string;
    notes: number[];
  }

  const beats: BeatPreset[] = [
    {
      key: "hook",
      index: "01",
      label: "观点切入",
      timecode: "00:08:42 — 00:09:28",
      headline: "AI 真正帮到中小企的地方",
      subtitle: "唔使写复杂流程，直接把重复工序变成声画成品。",
      notes: [392.0, 440.0, 523.25, 587.33, 659.25],
    },
    {
      key: "pain",
      index: "02",
      label: "痛点共鸣",
      timecode: "00:23:10 — 00:24:02",
      headline: "最易忽略的隐性剪辑成本",
      subtitle: "录完一集播客唔好封尘，五秒直出竖屏金句片。",
      notes: [329.63, 392.0, 440.0, 523.25, 587.33],
    },
    {
      key: "vision",
      index: "03",
      label: "金句收尾",
      timecode: "00:41:05 — 00:41:51",
      headline: "未来三年最值投资的表达力",
      subtitle: "创作者专注讲真话，节奏、字幕与配乐交给璇玑。",
      notes: [440.0, 523.25, 587.33, 659.25, 783.99],
    },
  ];

  let selectedBeatKey: BeatKey = "hook";
  let episodeTitle = "粤语科技播客 · 第 12 集";
  let episodeTopic = "AI Agent 如何重塑大湾区轻团队效率";
  let platform = "YouTube Shorts";
  let localFileName = "";
  let localFileSize = 0;
  let localMediaUrl = "";

  let recordingShort = false;
  let shortProgress = 0;
  let shortVideoUrl = "";
  let shortStatus = "";
  let posterPngUrl = "";
  let jinglePlaying = false;
  let jingleTimer: ReturnType<typeof setTimeout> | null = null;

  $: activeBeat = beats.find((b) => b.key === selectedBeatKey) ?? beats[0];

  function formatBytes(bytes: number): string {
    return bytes < 1024 * 1024
      ? Math.max(1, Math.round(bytes / 1024)) + " KB"
      : (bytes / 1024 / 1024).toFixed(1) + " MB";
  }

  function handleFileChange(event: Event): void {
    const file = (event.currentTarget as HTMLInputElement).files?.[0];
    if (!file) return;
    if (localMediaUrl) URL.revokeObjectURL(localMediaUrl);
    localFileName = file.name;
    localFileSize = file.size;
    localMediaUrl = URL.createObjectURL(file);
    shortStatus = `已载入本地素材：${file.name}`;
  }

  function loadImage(src: string): Promise<HTMLImageElement | null> {
    return new Promise((resolve) => {
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = src;
    });
  }

  function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
    const chars = Array.from(text.trim());
    const lines: string[] = [];
    let current = "";
    for (const ch of chars) {
      const test = current + ch;
      if (ctx.measureText(test).width > maxWidth && current) {
        lines.push(current);
        current = ch;
      } else {
        current = test;
      }
    }
    if (current) lines.push(current);
    return lines.slice(0, 3);
  }

  function drawVerticalFrame(
    ctx: CanvasRenderingContext2D,
    W: number,
    H: number,
    bg: HTMLImageElement | null,
    t: number,
    beat: BeatPreset,
    title: string,
    topic: string,
    plat: string
  ): void {
    ctx.clearRect(0, 0, W, H);
    if (bg) {
      ctx.drawImage(bg, 0, 0, W, H);
      ctx.fillStyle = "rgba(13, 22, 20, 0.34)";
      ctx.fillRect(0, 0, W, H);
    } else {
      const grad = ctx.createLinearGradient(0, 0, 0, H);
      grad.addColorStop(0, "#14211e");
      grad.addColorStop(0.5, "#1b2e29");
      grad.addColorStop(1, "#0d1614");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, H);
    }

    // Subtle brass frame
    ctx.strokeStyle = "rgba(201, 169, 106, 0.32)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(20, 20, W - 40, H - 40);

    // Top platform & timecode pill
    ctx.fillStyle = "rgba(246, 241, 231, 0.12)";
    ctx.beginPath();
    ctx.roundRect(38, 46, 178, 34, 17);
    ctx.fill();
    ctx.strokeStyle = "rgba(201, 169, 106, 0.45)";
    ctx.stroke();

    ctx.fillStyle = "#f6f1e7";
    ctx.font = "600 13px 'Noto Sans SC', system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`CANTOCAST · ${plat}`, 54, 68);

    ctx.fillStyle = "rgba(201, 169, 106, 0.9)";
    ctx.font = "500 12px ui-monospace, monospace";
    ctx.textAlign = "right";
    ctx.fillText(beat.timecode, W - 40, 68);

    // Episode title upper block
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(201, 169, 106, 0.92)";
    ctx.font = "600 14px 'Noto Serif SC', serif";
    ctx.fillText(`${beat.index} · ${beat.label} · ${title}`, W / 2, 134);

    // Center rotating brass acoustic halo + 28-bar equalizer
    const cx = W / 2;
    const cy = H * 0.44;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(t * 0.55);
    ctx.strokeStyle = "rgba(201, 169, 106, 0.42)";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([8, 6]);
    ctx.beginPath();
    ctx.arc(0, 0, 128, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.rotate(-t * 1.1);
    ctx.strokeStyle = "rgba(110, 168, 149, 0.45)";
    ctx.beginPath();
    ctx.arc(0, 0, 102, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Live acoustic waveform bars across center
    const barCount = 28;
    const barW = 5;
    const gap = 5;
    const totalW = barCount * barW + (barCount - 1) * gap;
    const startX = cx - totalW / 2;
    for (let i = 0; i < barCount; i++) {
      const wave =
        Math.sin(t * 6.5 + i * 0.48) * 0.5 +
        Math.cos(t * 4.2 - i * 0.31) * 0.5;
      const env = Math.sin((i / (barCount - 1)) * Math.PI);
      const bh = 16 + Math.abs(wave) * 76 * (0.35 + env * 0.65);
      const bx = startX + i * (barW + gap);
      const grad = ctx.createLinearGradient(0, cy - bh / 2, 0, cy + bh / 2);
      grad.addColorStop(0, "#e7cfa0");
      grad.addColorStop(0.5, "#6ea895");
      grad.addColorStop(1, "#c9a96a");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.roundRect(bx, cy - bh / 2, barW, bh, 3);
      ctx.fill();
    }

    // Headline & kinetic Cantonese subtitle card
    ctx.fillStyle = "rgba(13, 22, 20, 0.64)";
    ctx.beginPath();
    ctx.roundRect(36, H * 0.63, W - 72, 208, 18);
    ctx.fill();
    ctx.strokeStyle = "rgba(201, 169, 106, 0.38)";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.textAlign = "center";
    ctx.fillStyle = "#f6f1e7";
    ctx.font = "700 28px 'Noto Serif SC', serif";
    const headLines = wrapLines(ctx, beat.headline, W - 112);
    headLines.forEach((line, idx) => {
      ctx.fillText(line, cx, H * 0.63 + 52 + idx * 38);
    });

    ctx.fillStyle = "#dfca9f";
    ctx.font = "500 16px 'Noto Sans SC', system-ui, sans-serif";
    const subLines = wrapLines(ctx, `${topic} · ${beat.subtitle}`, W - 116);
    subLines.forEach((line, idx) => {
      ctx.fillText(line, cx, H * 0.63 + 128 + idx * 26);
    });

    // Bottom gilded progress bar + vermilion seal
    const prog = Math.min(1, t / 5.0);
    ctx.fillStyle = "rgba(246, 241, 231, 0.16)";
    ctx.beginPath();
    ctx.roundRect(42, H - 72, W - 144, 6, 3);
    ctx.fill();
    ctx.fillStyle = "#c9a96a";
    ctx.beginPath();
    ctx.roundRect(42, H - 72, (W - 144) * prog, 6, 3);
    ctx.fill();

    // Pulsing vermilion Xuanji seal
    const pulse = 0.88 + 0.12 * Math.sin(t * 4.5);
    ctx.save();
    ctx.translate(W - 64, H - 69);
    ctx.scale(pulse, pulse);
    ctx.fillStyle = "#b64234";
    ctx.beginPath();
    ctx.roundRect(-22, -22, 44, 44, 8);
    ctx.fill();
    ctx.strokeStyle = "rgba(246, 241, 231, 0.55)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = "#f6f1e7";
    ctx.font = "700 14px 'Noto Serif SC', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("璇玑", 0, 1);
    ctx.restore();
    ctx.textBaseline = "alphabetic";
  }

  async function playBroadcastJingle(): Promise<void> {
    if (jinglePlaying) return;
    jinglePlaying = true;
    shortStatus = `正在试听「${activeBeat.label}」岭南五声片头…`;
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const now = ctx.currentTime;
      const master = ctx.createGain();
      master.gain.setValueAtTime(0.2, now);
      master.connect(ctx.destination);

      // Warm celadon drone pad
      const pad = ctx.createOscillator();
      const padGain = ctx.createGain();
      pad.type = "sine";
      pad.frequency.setValueAtTime(activeBeat.notes[0] / 2, now);
      padGain.gain.setValueAtTime(0.001, now);
      padGain.gain.linearRampToValueAtTime(0.25, now + 0.4);
      padGain.gain.exponentialRampToValueAtTime(0.001, now + 2.9);
      pad.connect(padGain).connect(master);
      pad.start(now);
      pad.stop(now + 3.0);

      // Pentatonic brass chime melody
      activeBeat.notes.forEach((freq, i) => {
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = "triangle";
        const st = now + i * 0.42;
        osc.frequency.setValueAtTime(freq, st);
        g.gain.setValueAtTime(0.001, st);
        g.gain.linearRampToValueAtTime(0.32, st + 0.04);
        g.gain.exponentialRampToValueAtTime(0.001, st + 0.85);
        osc.connect(g).connect(master);
        osc.start(st);
        osc.stop(st + 0.9);
      });

      jingleTimer = setTimeout(() => {
        jinglePlaying = false;
        shortStatus = "片头声景试听完成。";
        void ctx.close();
      }, 3100);
    } catch {
      jinglePlaying = false;
      shortStatus = "浏览器音频引擎未就绪，请先点击页面任意处。";
    }
  }

  async function renderVerticalPoster(): Promise<void> {
    const W = 540;
    const H = 960;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const bg = await loadImage("/assets/xuanji_cantocast_short.jpg");
    drawVerticalFrame(ctx, W, H, bg, 2.5, activeBeat, episodeTitle, episodeTopic, platform);
    const url = canvas.toDataURL("image/png");
    posterPngUrl = url;
    const a = document.createElement("a");
    a.href = url;
    a.download = `cantocast-${activeBeat.key}-poster.png`;
    a.click();
    shortStatus = `已直出 9:16 竖屏封面 PNG（${activeBeat.label}）。`;
  }

  async function recordVerticalShort(): Promise<void> {
    if (recordingShort) return;
    recordingShort = true;
    shortProgress = 0;
    shortStatus = `正在合成 5 秒 9:16 声画竖屏片（${activeBeat.label}）…`;

    const W = 540;
    const H = 960;
    const FPS = 30;
    const DURATION = 5.0;

    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      recordingShort = false;
      return;
    }

    const bg = await loadImage("/assets/xuanji_cantocast_short.jpg");

    let audioCtx: AudioContext | null = null;
    let combinedStream: MediaStream;
    const videoStream = canvas.captureStream(FPS);

    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      audioCtx = new AudioCtx();
      const dest = audioCtx.createMediaStreamDestination();
      const now = audioCtx.currentTime;
      const master = audioCtx.createGain();
      master.gain.setValueAtTime(0.22, now);
      master.connect(dest);

      const pad = audioCtx.createOscillator();
      const padG = audioCtx.createGain();
      pad.type = "sine";
      pad.frequency.setValueAtTime(activeBeat.notes[0] / 2, now);
      padG.gain.setValueAtTime(0.001, now);
      padG.gain.linearRampToValueAtTime(0.24, now + 0.5);
      padG.gain.linearRampToValueAtTime(0.18, now + 4.3);
      padG.gain.exponentialRampToValueAtTime(0.001, now + 5.0);
      pad.connect(padG).connect(master);
      pad.start(now);
      pad.stop(now + 5.05);

      const seq = [...activeBeat.notes, ...activeBeat.notes.slice().reverse()];
      seq.forEach((freq, i) => {
        if (!audioCtx) return;
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.type = "triangle";
        const st = now + i * 0.48;
        osc.frequency.setValueAtTime(freq, st);
        g.gain.setValueAtTime(0.001, st);
        g.gain.linearRampToValueAtTime(0.28, st + 0.04);
        g.gain.exponentialRampToValueAtTime(0.001, st + 0.72);
        osc.connect(g).connect(master);
        osc.start(st);
        osc.stop(st + 0.78);
      });

      combinedStream = new MediaStream([
        ...videoStream.getVideoTracks(),
        ...dest.stream.getAudioTracks(),
      ]);
    } catch {
      combinedStream = videoStream;
    }

    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
      ? "video/webm;codecs=vp9,opus"
      : MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
        ? "video/webm;codecs=vp8,opus"
        : "video/webm";

    const chunks: BlobPart[] = [];
    const recorder = new MediaRecorder(combinedStream, { mimeType: mime, videoBitsPerSecond: 2_400_000 });
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data);
    };

    const finished = new Promise<Blob>((resolve) => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
    });

    recorder.start(100);
    const startMs = performance.now();

    await new Promise<void>((resolve) => {
      const tick = (nowMs: number) => {
        const elapsed = (nowMs - startMs) / 1000;
        shortProgress = Math.min(100, Math.round((elapsed / DURATION) * 100));
        drawVerticalFrame(ctx, W, H, bg, Math.min(DURATION, elapsed), activeBeat, episodeTitle, episodeTopic, platform);
        if (elapsed < DURATION) {
          requestAnimationFrame(tick);
        } else {
          resolve();
        }
      };
      requestAnimationFrame(tick);
    });

    recorder.stop();
    const blob = await finished;
    if (audioCtx) void audioCtx.close();

    if (shortVideoUrl) URL.revokeObjectURL(shortVideoUrl);
    shortVideoUrl = URL.createObjectURL(blob);
    recordingShort = false;
    shortProgress = 100;
    shortStatus = `9:16 声画竖屏片已直出（${formatBytes(blob.size)} · ${activeBeat.label}）。`;
  }

  function closePreview(): void {
    if (shortVideoUrl) {
      URL.revokeObjectURL(shortVideoUrl);
      shortVideoUrl = "";
    }
    posterPngUrl = "";
  }

  onDestroy(() => {
    if (shortVideoUrl) URL.revokeObjectURL(shortVideoUrl);
    if (localMediaUrl) URL.revokeObjectURL(localMediaUrl);
    if (jingleTimer) clearTimeout(jingleTimer);
  });
</script>

<svelte:head>
  <title>CantoCast · 粤语播客声画工坊</title>
  <meta name="description" content="把粤语播客直出为 9:16 声画竖屏短片与封面。" />
</svelte:head>

<div class="cc-page">
  <section class="cc-hero">
    <div class="cc-hero-copy">
      <div class="cc-kicker">
        <span class="cc-seal">粤</span>
        <span>CANTOCAST · 粤语播客声画工坊</span>
      </div>
      <h1>一集粤语播客，<em>直出竖屏声画。</em></h1>
      <p class="cc-lead">
        告别冷冰冰的压缩包与等待。选定金句切点，当场听见岭南五声片头、看见 9:16 竖屏成片与封面直出。
      </p>
      <div class="cc-actions">
        <button class="cc-btn cc-btn-primary" type="button" disabled={recordingShort} onclick={recordVerticalShort}>
          {recordingShort ? `合成中 ${shortProgress}%` : "直出竖屏片"}
        </button>
        <button class="cc-btn cc-btn-jade" type="button" onclick={renderVerticalPoster}>
          存竖屏封面
        </button>
        <button class="cc-btn cc-btn-ghost" type="button" disabled={jinglePlaying} onclick={playBroadcastJingle}>
          {jinglePlaying ? "播放中…" : "试听片头声"}
        </button>
      </div>
      {#if shortStatus}
        <p class="cc-status" role="status">{shortStatus}</p>
      {/if}
    </div>
  </section>

  {#if shortVideoUrl || posterPngUrl}
    <section class="cc-stage-card">
      <div class="cc-stage-head">
        <div>
          <strong>直出成片预览 · {activeBeat.index} {activeBeat.label}</strong>
          <small>{episodeTitle} · {platform}</small>
        </div>
        <div class="cc-stage-actions">
          {#if shortVideoUrl}
            <a class="cc-btn cc-btn-primary" href={shortVideoUrl} download={`cantocast-${activeBeat.key}.webm`}>
              保存 .webm
            </a>
          {/if}
          <button class="cc-btn cc-btn-ghost" type="button" onclick={closePreview}>
            收起预览
          </button>
        </div>
      </div>

      <div class="cc-stage-media">
        {#if shortVideoUrl}
          <video class="cc-vertical-video" src={shortVideoUrl} controls autoplay loop playsinline><track kind="captions" /></video>
        {/if}
        {#if posterPngUrl}
          <img class="cc-vertical-poster" src={posterPngUrl} alt="9:16 竖屏封面预览" />
        {/if}
      </div>
    </section>
  {/if}

  <section class="cc-workspace">
    <div class="cc-panel">
      <div class="cc-panel-head">
        <h2>选定金句切点</h2>
        <small>点选即刻切换声画节奏</small>
      </div>
      <div class="cc-beats">
        {#each beats as beat}
          <button
            type="button"
            class="cc-beat-card"
            class:active={selectedBeatKey === beat.key}
            onclick={() => (selectedBeatKey = beat.key)}
          >
            <div class="cc-beat-top">
              <span class="cc-beat-idx">{beat.index} · {beat.label}</span>
              <span class="cc-beat-tc">{beat.timecode}</span>
            </div>
            <strong>{beat.headline}</strong>
            <p>{beat.subtitle}</p>
          </button>
        {/each}
      </div>
    </div>

    <div class="cc-panel">
      <div class="cc-panel-head">
        <h2>节目信息定制</h2>
        <small>实时写入成片字幕与封面</small>
      </div>
      <div class="cc-form">
        <label>
          <span>节目名称</span>
          <input bind:value={episodeTitle} maxlength="80" />
        </label>
        <label>
          <span>核心金句 / 主题</span>
          <textarea bind:value={episodeTopic} rows="2" maxlength="220"></textarea>
        </label>
        <label>
          <span>发布平台</span>
          <select bind:value={platform}>
            <option>YouTube Shorts</option>
            <option>Instagram Reels</option>
            <option>微信视频号</option>
            <option>TikTok</option>
          </select>
        </label>
        <div class="cc-upload-row">
          <label class="cc-btn cc-btn-ghost cc-upload-btn" for="cc-local-media">
            选本地素材
          </label>
          <input
            id="cc-local-media"
            class="cc-hidden"
            type="file"
            accept="video/*,audio/*"
            onchange={handleFileChange}
          />
          <span class="cc-file-meta">
            {localFileName ? `${localFileName}（${formatBytes(localFileSize)}）` : "可选：载入本地播客音视频"}
          </span>
        </div>
      </div>
    </div>
  </section>
</div>

<style>
  .cc-page {
    display: flex;
    flex-direction: column;
    gap: 18px;
    color: #2c2824;
    font-family: "Noto Sans SC", system-ui, -apple-system, sans-serif;
  }

  .cc-hero {
    position: relative;
    border-radius: 20px;
    padding: 28px 30px;
    border: 1px solid rgba(201, 169, 106, 0.38);
    background:
      linear-gradient(95deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.88) 46%, rgba(246, 241, 231, 0.28) 100%),
      url("/assets/xuanji_cantocast_hero.jpg") right center / cover no-repeat;
    box-shadow: 0 12px 32px rgba(44, 40, 36, 0.07);
    overflow: hidden;
  }

  .cc-hero-copy {
    max-width: 560px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .cc-kicker {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    letter-spacing: 0.08em;
    color: #3f6659;
    font-weight: 600;
  }

  .cc-seal {
    display: inline-grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 5px;
    background: #b64234;
    color: #f6f1e7;
    font-family: "Noto Serif SC", serif;
    font-size: 12px;
    font-weight: 700;
  }

  .cc-hero h1 {
    margin: 0;
    font-family: "Noto Serif SC", serif;
    font-size: 28px;
    line-height: 1.28;
    color: #23201c;
  }

  .cc-hero h1 em {
    font-style: normal;
    color: #3f6659;
  }

  .cc-lead {
    margin: 0;
    font-size: 14px;
    line-height: 1.65;
    color: #544d44;
  }

  .cc-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 4px;
  }

  .cc-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 9px 16px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    transition: transform 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
    border: 1px solid transparent;
  }

  .cc-btn:hover:not(:disabled) {
    transform: translateY(-1px);
  }

  .cc-btn:disabled {
    opacity: 0.65;
    cursor: wait;
  }

  .cc-btn-primary {
    background: #3f6659;
    color: #f6f1e7;
    box-shadow: 0 6px 16px rgba(63, 102, 89, 0.24);
  }

  .cc-btn-jade {
    background: rgba(201, 169, 106, 0.22);
    color: #4b3b1f;
    border-color: rgba(201, 169, 106, 0.55);
  }

  .cc-btn-ghost {
    background: rgba(246, 241, 231, 0.85);
    color: #3f6659;
    border-color: rgba(63, 102, 89, 0.3);
  }

  .cc-status {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: #3f6659;
    font-weight: 500;
  }

  .cc-stage-card {
    background: #f6f1e7;
    border: 1px solid rgba(201, 169, 106, 0.42);
    border-radius: 18px;
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .cc-stage-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .cc-stage-head strong {
    display: block;
    font-size: 15px;
    color: #23201c;
  }

  .cc-stage-head small {
    color: #6b6256;
    font-size: 12px;
  }

  .cc-stage-actions {
    display: flex;
    gap: 8px;
  }

  .cc-stage-media {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    justify-content: center;
    background: rgba(20, 33, 30, 0.06);
    border-radius: 14px;
    padding: 16px;
  }

  .cc-vertical-video,
  .cc-vertical-poster {
    width: 240px;
    aspect-ratio: 9 / 16;
    border-radius: 14px;
    border: 1px solid rgba(201, 169, 106, 0.45);
    box-shadow: 0 12px 28px rgba(20, 33, 30, 0.18);
    background: #0d1614;
    object-fit: cover;
  }

  .cc-workspace {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(310px, 1fr));
    gap: 16px;
  }

  .cc-panel {
    background: #faf6ee;
    border: 1px solid rgba(201, 169, 106, 0.34);
    border-radius: 18px;
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .cc-panel-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
  }

  .cc-panel-head h2 {
    margin: 0;
    font-family: "Noto Serif SC", serif;
    font-size: 17px;
    color: #23201c;
  }

  .cc-panel-head small {
    font-size: 12px;
    color: #776c5e;
  }

  .cc-beats {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .cc-beat-card {
    text-align: left;
    padding: 12px 14px;
    border-radius: 14px;
    border: 1px solid rgba(63, 102, 89, 0.18);
    background: #f6f1e7;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 4px;
    transition: border-color 0.15s ease, background 0.15s ease;
  }

  .cc-beat-card.active {
    border-color: #3f6659;
    background: rgba(63, 102, 89, 0.09);
    box-shadow: 0 4px 12px rgba(63, 102, 89, 0.1);
  }

  .cc-beat-top {
    display: flex;
    justify-content: space-between;
    font-size: 11.5px;
    color: #3f6659;
    font-weight: 600;
  }

  .cc-beat-tc {
    font-family: ui-monospace, monospace;
    color: #857867;
  }

  .cc-beat-card strong {
    font-size: 14.5px;
    color: #23201c;
  }

  .cc-beat-card p {
    margin: 0;
    font-size: 12.5px;
    color: #5c544a;
    line-height: 1.5;
  }

  .cc-form {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .cc-form label {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 12.5px;
    color: #5c544a;
    font-weight: 600;
  }

  .cc-form input,
  .cc-form textarea,
  .cc-form select {
    padding: 9px 12px;
    border-radius: 10px;
    border: 1px solid rgba(201, 169, 106, 0.45);
    background: #fffdf9;
    color: #23201c;
    font-size: 13.5px;
    font-family: inherit;
  }

  .cc-upload-row {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 2px;
  }

  .cc-upload-btn {
    flex-direction: row !important;
  }

  .cc-file-meta {
    font-size: 12px;
    color: #6b6256;
  }

  .cc-hidden {
    display: none;
  }
</style>
