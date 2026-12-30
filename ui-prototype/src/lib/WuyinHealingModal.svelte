<script lang="ts">
  import { onDestroy } from "svelte";
  import {
    WUYIN_PRESCRIPTIONS,
    SEVEN_STRINGS,
    startWuyinBgm,
    switchWuyinBgm,
    stopWuyinBgm,
    pluckGuqinString,
    strikeSingingBowl,
    renderWuyinCinemaAudio,
    type WuyinKey,
  } from "./ancientHealingAudio";

  export let open = false;
  export let playing = false;
  export let activeTone: WuyinKey = "gong";

  let lastPluckedIdx = -1;
  let pluckClearTimer: ReturnType<typeof setTimeout> | null = null;
  let recordingCinema = false;
  let cinemaProgress = 0;
  let cinemaVideoUrl = "";
  let statusText = "";

  $: activeRx = WUYIN_PRESCRIPTIONS.find((p) => p.key === activeTone) ?? WUYIN_PRESCRIPTIONS[0];

  function togglePlayback(): void {
    if (playing) {
      stopWuyinBgm();
      playing = false;
      statusText = "古乐已收音，心境留白。";
    } else {
      startWuyinBgm(activeTone);
      playing = true;
      statusText = `正在流淌「${activeRx.title}」· ${activeRx.effect}`;
    }
  }

  function selectTone(key: WuyinKey): void {
    activeTone = key;
    const rx = WUYIN_PRESCRIPTIONS.find((p) => p.key === key) ?? WUYIN_PRESCRIPTIONS[0];
    switchWuyinBgm(key);
    statusText = playing
      ? `已切换药乐「${rx.title}」· ${rx.effect}`
      : `已选定「${rx.title}」，点击起乐疗愈即可聆听。`;
  }

  function handlePluck(idx: number, hz: number, name: string): void {
    pluckGuqinString(hz, 0.25);
    lastPluckedIdx = idx;
    statusText = `轻拨「${name}」弦（${Math.round(hz)} Hz）`;
    if (pluckClearTimer) clearTimeout(pluckClearTimer);
    pluckClearTimer = setTimeout(() => {
      lastPluckedIdx = -1;
    }, 650);
  }

  function handleBowl(): void {
    strikeSingingBowl(activeRx.baseHz, 0.24);
    statusText = `叩响「${activeRx.char}音」铜颂钵（${Math.round(activeRx.baseHz)} Hz 共振）`;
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

  function drawCinemaFrame(
    ctx: CanvasRenderingContext2D,
    W: number,
    H: number,
    bg: HTMLImageElement | null,
    t: number
  ): void {
    ctx.clearRect(0, 0, W, H);
    if (bg) {
      ctx.drawImage(bg, 0, 0, W, H);
      ctx.fillStyle = "rgba(10, 18, 17, 0.34)";
      ctx.fillRect(0, 0, W, H);
    } else {
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, "#101b19");
      g.addColorStop(1, "#0a1211");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);
    }

    // Brass hairline frame
    ctx.strokeStyle = "rgba(201, 169, 106, 0.35)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(22, 22, W - 44, H - 44);

    // Breathing harmonic rings in upper center
    const cx = W / 2;
    const cy = H * 0.44;
    const breath = 0.5 + 0.5 * Math.sin((t / 5.5) * Math.PI * 2 - Math.PI / 2);
    for (let i = 0; i < 5; i++) {
      const r = 46 + i * 26 + breath * 18;
      ctx.strokeStyle =
        i % 2 === 0
          ? `rgba(201, 169, 106, ${0.42 - i * 0.06})`
          : `rgba(110, 168, 149, ${0.38 - i * 0.05})`;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.ellipse(cx, cy, r * 1.45, r * 0.58, 0, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Center Five-Tone glyph
    ctx.fillStyle = "#f6f1e7";
    ctx.font = "700 44px 'Noto Serif SC', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(activeRx.char, cx, cy - 4);
    ctx.textBaseline = "alphabetic";

    // Header title & prescription subtitle
    ctx.fillStyle = "#dfca9f";
    ctx.font = "600 15px 'Noto Serif SC', serif";
    ctx.fillText(`五音疗愈药方 · ${activeRx.title} · ${activeRx.effect}`, cx, 78);

    ctx.fillStyle = "rgba(246, 241, 231, 0.88)";
    ctx.font = "500 18px 'Noto Serif SC', serif";
    ctx.fillText(activeRx.poetic, cx, 114);

    // 7 vibrating silk Guqin strings across lower third
    const strTop = H * 0.72;
    for (let s = 0; s < 7; s++) {
      const sy = strTop + s * 13;
      const amp = 2.6 * Math.sin(t * 7 + s * 0.9) * (0.4 + 0.6 * breath);
      ctx.strokeStyle = s === 0 || s === 4 ? "rgba(231, 207, 160, 0.72)" : "rgba(201, 169, 106, 0.42)";
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.moveTo(64, sy);
      ctx.quadraticCurveTo(cx, sy + amp, W - 64, sy);
      ctx.stroke();
    }

    // Breath guide & progress
    const phaseLabel = breath > 0.5 ? "吸气 · 纳清入脾肺" : "呼气 · 释压归宁静";
    ctx.fillStyle = "rgba(223, 202, 159, 0.9)";
    ctx.font = "500 14px 'Noto Sans SC', system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`${phaseLabel}  ·  ${Math.round(activeRx.baseHz)} Hz`, 54, H - 48);

    // Pulsing vermilion Xuanji seal
    const pulse = 0.9 + 0.1 * Math.sin(t * 4);
    ctx.save();
    ctx.translate(W - 64, H - 56);
    ctx.scale(pulse, pulse);
    ctx.fillStyle = "#b64234";
    ctx.beginPath();
    ctx.roundRect(-20, -20, 40, 40, 7);
    ctx.fill();
    ctx.strokeStyle = "rgba(246, 241, 231, 0.55)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = "#f6f1e7";
    ctx.font = "700 13px 'Noto Serif SC', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("璇玑", 0, 1);
    ctx.restore();
    ctx.textBaseline = "alphabetic";
  }

  async function recordHealingCinema(): Promise<void> {
    if (recordingCinema) return;
    recordingCinema = true;
    cinemaProgress = 0;
    statusText = `正在合成 8 秒「${activeRx.title}」声画药乐片…`;

    const W = 960;
    const H = 540;
    const FPS = 30;
    const DURATION = 8.0;

    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      recordingCinema = false;
      return;
    }

    const bg = await loadImage("/assets/xuanji_wuyin_cinema.jpg");
    const videoStream = canvas.captureStream(FPS);
    let audioCtx: AudioContext | null = null;
    let combinedStream: MediaStream = videoStream;

    try {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      audioCtx = new Ctx();
      const dest = audioCtx.createMediaStreamDestination();
      renderWuyinCinemaAudio(audioCtx, dest, activeTone, DURATION);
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

    const done = new Promise<Blob>((resolve) => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
    });

    recorder.start(120);
    const startMs = performance.now();

    await new Promise<void>((resolve) => {
      const tick = (nowMs: number) => {
        const elapsed = (nowMs - startMs) / 1000;
        cinemaProgress = Math.min(100, Math.round((elapsed / DURATION) * 100));
        drawCinemaFrame(ctx, W, H, bg, Math.min(DURATION, elapsed));
        if (elapsed < DURATION) {
          requestAnimationFrame(tick);
        } else {
          resolve();
        }
      };
      requestAnimationFrame(tick);
    });

    recorder.stop();
    const blob = await done;
    if (audioCtx) void audioCtx.close();

    if (cinemaVideoUrl) URL.revokeObjectURL(cinemaVideoUrl);
    cinemaVideoUrl = URL.createObjectURL(blob);
    recordingCinema = false;
    cinemaProgress = 100;
    statusText = `「${activeRx.title}」8 秒声画药乐片已直出，可直接播放或保存。`;
  }

  function closeCinema(): void {
    if (cinemaVideoUrl) {
      URL.revokeObjectURL(cinemaVideoUrl);
      cinemaVideoUrl = "";
    }
  }

  onDestroy(() => {
    if (cinemaVideoUrl) URL.revokeObjectURL(cinemaVideoUrl);
    if (pluckClearTimer) clearTimeout(pluckClearTimer);
  });
</script>

{#if open}
  <div class="wy-backdrop" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) open = false; }}>
    <div class="wy-modal" role="dialog" aria-modal="true" aria-label="五音药乐疗愈阁">
      <section class="wy-hero">
        <div class="wy-hero-copy">
          <div class="wy-kicker">
            <span class="wy-seal">乐</span>
            <span>《黄帝内经》五音疗疾 · 432Hz 古乐药方</span>
          </div>
          <h2>古乐入心，<em>以音调气。</em></h2>
          <p class="wy-poetic">{activeRx.poetic}</p>
          <div class="wy-actions">
            <button type="button" class="wy-btn wy-btn-primary" onclick={togglePlayback}>
              {playing ? "暂歇收音" : "起乐疗愈"}
            </button>
            <button type="button" class="wy-btn wy-btn-gold" onclick={handleBowl}>
              叩响颂钵
            </button>
            <button type="button" class="wy-btn wy-btn-jade" disabled={recordingCinema} onclick={recordHealingCinema}>
              {recordingCinema ? `合成中 ${cinemaProgress}%` : "直出药乐片"}
            </button>
            <button type="button" class="wy-btn wy-btn-ghost" onclick={() => (open = false)}>
              收起药乐
            </button>
          </div>
          {#if statusText}
            <p class="wy-status" role="status">{statusText}</p>
          {/if}
        </div>
        <div class="wy-breath-wrap" class:active={playing} aria-hidden="true">
          <div class="wy-breath-ring"></div>
          <div class="wy-breath-core">
            <strong>{activeRx.char}</strong>
            <small>{activeRx.effect}</small>
          </div>
        </div>
      </section>

      <section class="wy-tones">
        {#each WUYIN_PRESCRIPTIONS as rx}
          <button
            type="button"
            class="wy-tone-card"
            class:active={activeTone === rx.key}
            onclick={() => selectTone(rx.key)}
          >
            <span class="wy-tone-char" style={`color:${rx.accentHex}`}>{rx.char}</span>
            <strong>{rx.element} · {rx.organ}</strong>
            <small>{rx.effect}</small>
          </button>
        {/each}
      </section>

      <section class="wy-guqin">
        <div class="wy-guqin-head">
          <strong>七弦指尖拨奏</strong>
          <small>轻点丝弦，当场听见古琴泛音</small>
        </div>
        <div class="wy-strings">
          {#each SEVEN_STRINGS as str, idx}
            <button
              type="button"
              class="wy-string-btn"
              class:plucked={lastPluckedIdx === idx}
              onclick={() => handlePluck(idx, str.hz, str.name)}
            >
              <span class="wy-str-line"></span>
              <span class="wy-str-label">{str.name}</span>
            </button>
          {/each}
        </div>
      </section>

      {#if cinemaVideoUrl}
        <section class="wy-cinema">
          <div class="wy-cinema-head">
            <strong>{activeRx.title} · 8 秒声画药乐片</strong>
            <div class="wy-cinema-actions">
              <a class="wy-btn wy-btn-primary" href={cinemaVideoUrl} download={`xuanji-wuyin-${activeRx.key}.webm`}>
                保存 .webm
              </a>
              <button type="button" class="wy-btn wy-btn-ghost" onclick={closeCinema}>
                收起成片
              </button>
            </div>
          </div>
          <video class="wy-video" src={cinemaVideoUrl} controls autoplay loop playsinline>
            <track kind="captions" />
          </video>
        </section>
      {/if}
    </div>
  </div>
{/if}

<style>
  .wy-backdrop {
    position: fixed;
    inset: 0;
    z-index: 95;
    background: rgba(20, 31, 28, 0.56);
    backdrop-filter: blur(8px);
    display: grid;
    place-items: center;
    padding: 20px;
    overflow-y: auto;
  }

  .wy-modal {
    width: min(880px, 100%);
    background: #f6f1e7;
    border: 1px solid rgba(201, 169, 106, 0.48);
    border-radius: 22px;
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 16px;
    box-shadow: 0 24px 64px rgba(15, 24, 22, 0.28);
    color: #26221e;
    font-family: "Noto Sans SC", system-ui, -apple-system, sans-serif;
  }

  .wy-hero {
    border-radius: 16px;
    padding: 22px 24px;
    border: 1px solid rgba(201, 169, 106, 0.36);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.86) 52%, rgba(246, 241, 231, 0.26) 100%),
      url("/assets/xuanji_wuyin_hero.jpg") right center / cover no-repeat;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    flex-wrap: wrap;
  }

  .wy-hero-copy {
    max-width: 540px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .wy-kicker {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: #3f6659;
    font-weight: 600;
    letter-spacing: 0.06em;
  }

  .wy-seal {
    width: 22px;
    height: 22px;
    border-radius: 5px;
    display: inline-grid;
    place-items: center;
    background: #b64234;
    color: #f6f1e7;
    font-family: "Noto Serif SC", serif;
    font-size: 12px;
    font-weight: 700;
  }

  .wy-hero h2 {
    margin: 0;
    font-family: "Noto Serif SC", serif;
    font-size: 25px;
    color: #211d19;
  }

  .wy-hero h2 em {
    font-style: normal;
    color: #3f6659;
  }

  .wy-poetic {
    margin: 0;
    font-size: 13.5px;
    line-height: 1.6;
    color: #554d43;
  }

  .wy-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 2px;
  }

  .wy-btn {
    padding: 8px 14px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    border: 1px solid transparent;
    text-decoration: none;
    transition: transform 0.15s ease, background 0.15s ease;
  }

  .wy-btn:hover:not(:disabled) {
    transform: translateY(-1px);
  }

  .wy-btn:disabled {
    opacity: 0.65;
    cursor: wait;
  }

  .wy-btn-primary {
    background: #3f6659;
    color: #f6f1e7;
  }

  .wy-btn-gold {
    background: rgba(201, 169, 106, 0.24);
    color: #4f3d1d;
    border-color: rgba(201, 169, 106, 0.58);
  }

  .wy-btn-jade {
    background: rgba(63, 102, 89, 0.12);
    color: #2d4e43;
    border-color: rgba(63, 102, 89, 0.32);
  }

  .wy-btn-ghost {
    background: rgba(246, 241, 231, 0.88);
    color: #5c544a;
    border-color: rgba(92, 84, 74, 0.24);
  }

  .wy-status {
    margin: 0;
    font-size: 12px;
    color: #3f6659;
    font-weight: 500;
  }

  .wy-breath-wrap {
    position: relative;
    width: 108px;
    height: 108px;
    display: grid;
    place-items: center;
    flex-shrink: 0;
  }

  .wy-breath-ring {
    position: absolute;
    inset: 4px;
    border-radius: 50%;
    border: 1.5px solid rgba(201, 169, 106, 0.55);
    background: radial-gradient(circle, rgba(63, 102, 89, 0.16) 0%, rgba(246, 241, 231, 0.02) 70%);
    transition: transform 0.6s ease;
  }

  .wy-breath-wrap.active .wy-breath-ring {
    animation: wyBreath 5.5s ease-in-out infinite;
  }

  @keyframes wyBreath {
    0%, 100% { transform: scale(0.88); opacity: 0.65; }
    50% { transform: scale(1.1); opacity: 1; }
  }

  .wy-breath-core {
    position: relative;
    width: 74px;
    height: 74px;
    border-radius: 50%;
    background: rgba(246, 241, 231, 0.92);
    border: 1px solid rgba(63, 102, 89, 0.32);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
  }

  .wy-breath-core strong {
    font-family: "Noto Serif SC", serif;
    font-size: 24px;
    line-height: 1;
    color: #3f6659;
  }

  .wy-breath-core small {
    font-size: 10px;
    color: #6f6457;
  }

  .wy-tones {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
  }

  @media (max-width: 640px) {
    .wy-tones {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  .wy-tone-card {
    background: #faf6ee;
    border: 1px solid rgba(201, 169, 106, 0.34);
    border-radius: 14px;
    padding: 12px 10px;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    transition: border-color 0.15s ease, background 0.15s ease, transform 0.15s ease;
  }

  .wy-tone-card:hover {
    transform: translateY(-1px);
  }

  .wy-tone-card.active {
    border-color: #3f6659;
    background: rgba(63, 102, 89, 0.1);
    box-shadow: 0 6px 16px rgba(63, 102, 89, 0.12);
  }

  .wy-tone-char {
    font-family: "Noto Serif SC", serif;
    font-size: 24px;
    font-weight: 700;
    line-height: 1.1;
  }

  .wy-tone-card strong {
    font-size: 12.5px;
    color: #2c2722;
  }

  .wy-tone-card small {
    font-size: 11.5px;
    color: #6b6256;
  }

  .wy-guqin {
    background: #faf6ee;
    border: 1px solid rgba(201, 169, 106, 0.34);
    border-radius: 14px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .wy-guqin-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
  }

  .wy-guqin-head strong {
    font-family: "Noto Serif SC", serif;
    font-size: 14.5px;
    color: #26221e;
  }

  .wy-guqin-head small {
    font-size: 12px;
    color: #776c5e;
  }

  .wy-strings {
    display: grid;
    grid-template-columns: repeat(7, minmax(0, 1fr));
    gap: 8px;
  }

  .wy-string-btn {
    position: relative;
    height: 44px;
    border-radius: 10px;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background: linear-gradient(180deg, #f6f1e7 0%, #efe7d8 100%);
    cursor: pointer;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    transition: border-color 0.14s ease, background 0.14s ease;
  }

  .wy-string-btn.plucked {
    border-color: #3f6659;
    background: rgba(63, 102, 89, 0.14);
  }

  .wy-str-line {
    width: 72%;
    height: 1.5px;
    background: linear-gradient(90deg, rgba(201, 169, 106, 0.3), #c9a96a, rgba(201, 169, 106, 0.3));
  }

  .wy-str-label {
    font-family: "Noto Serif SC", serif;
    font-size: 12px;
    font-weight: 600;
    color: #3f6659;
  }

  .wy-cinema {
    background: #14211e;
    border: 1px solid rgba(201, 169, 106, 0.42);
    border-radius: 16px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    color: #f6f1e7;
  }

  .wy-cinema-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .wy-cinema-head strong {
    font-family: "Noto Serif SC", serif;
    font-size: 14px;
  }

  .wy-cinema-actions {
    display: flex;
    gap: 8px;
  }

  .wy-video {
    width: 100%;
    max-height: 320px;
    border-radius: 12px;
    background: #0a1211;
  }
</style>
