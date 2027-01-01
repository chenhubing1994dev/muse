<script lang="ts">
  import { onDestroy } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { xuanjiSpringMount } from "./xuanjiMotion";
  import { shouldRenderCanvasFrame } from "./frameGovernor";
  import { saveUrlToAtelier, openAtelierFile } from "./atelierSave";
  import {
    WUYIN_PRESCRIPTIONS,
    SEVEN_STRINGS,
    NATURE_LAYERS,
    MOOD_PULSES,
    startWuyinBgm,
    switchWuyinBgm,
    stopWuyinBgm,
    setNatureLayer,
    setWuyinVolume,
    setWuyinSleepTimer,
    pluckGuqinString,
    strikeSingingBowl,
    playHealingSfx,
    playMeridianResonance,
    renderWuyinCinemaAudio,
    getCurrentShichenPrescription,
    readWuyinWaveform,
    renderWuyinWavBlob,
    type WuyinKey,
    type NatureKey,
    type MoodPulseSpec,
  } from "./ancientHealingAudio";

  export let open = false;
  export let playing = false;
  export let activeTone: WuyinKey = "gong";

  let activeMoodId = "anxious";
  let activeNature: NatureKey = "rain";
  let volumePct = 72;
  let sleepMins = 0; // 0 = 常伴, 15, 30
  let lastPluckedIdx = -1;
  let pluckClearTimer: ReturnType<typeof setTimeout> | null = null;
  let recordingCinema = false;
  let cinemaProgress = 0;
  let cinemaVideoUrl = "";
  let cardPngUrl = "";
  let wavAudioUrl = "";
  let renderingWav = false;
  let statusText = "";
  let pondCanvas: HTMLCanvasElement | null = null;
  let pondRaf = 0;
  let ripplePulse = 0;
  const waveBuf = new Float32Array(128);
  const shichenNow = getCurrentShichenPrescription();

  $: activeRx = WUYIN_PRESCRIPTIONS.find((p) => p.key === activeTone) ?? WUYIN_PRESCRIPTIONS[0];
  $: activeNatureObj = NATURE_LAYERS.find((n) => n.key === activeNature) ?? NATURE_LAYERS[0];
  $: activeMoodObj = MOOD_PULSES.find((m) => m.id === activeMoodId) ?? MOOD_PULSES[0];

  function togglePlayback(): void {
    if (playing) {
      stopWuyinBgm();
      playing = false;
      statusText = "古乐已收音，心境留白。";
    } else {
      startWuyinBgm(activeTone, activeNature);
      playing = true;
      if (sleepMins > 0) {
        setWuyinSleepTimer(sleepMins, () => {
          playing = false;
          statusText = "定时收音已轻柔淡出。";
        });
      }
      statusText = `正在流淌「${activeRx.title}」+ ${activeNatureObj.label}`;
    }
  }

  function applyMoodPulse(mood: MoodPulseSpec): void {
    activeMoodId = mood.id;
    activeTone = mood.tone;
    activeNature = mood.nature;
    startWuyinBgm(mood.tone, mood.nature);
    playing = true;
    const rx = WUYIN_PRESCRIPTIONS.find((p) => p.key === mood.tone) ?? WUYIN_PRESCRIPTIONS[0];
    const nat = NATURE_LAYERS.find((n) => n.key === mood.nature) ?? NATURE_LAYERS[0];
    statusText = `已为「${mood.label}」配药：${rx.title} · ${nat.label}`;
  }

  function selectTone(key: WuyinKey): void {
    activeTone = key;
    const rx = WUYIN_PRESCRIPTIONS.find((p) => p.key === key) ?? WUYIN_PRESCRIPTIONS[0];
    switchWuyinBgm(key);
    statusText = playing
      ? `已切换药乐「${rx.title}」· ${rx.effect}`
      : `已选定「${rx.title}」，点按起乐疗愈即可聆听。`;
  }

  function selectNature(key: NatureKey): void {
    activeNature = key;
    setNatureLayer(key);
    const nat = NATURE_LAYERS.find((n) => n.key === key) ?? NATURE_LAYERS[0];
    statusText = `伴音已切换为「${nat.label}」`;
  }

  function handleVolumeInput(): void {
    setWuyinVolume(volumePct / 100);
  }

  function cycleSleepTimer(): void {
    sleepMins = sleepMins === 0 ? 15 : sleepMins === 15 ? 30 : 0;
    setWuyinSleepTimer(sleepMins, () => {
      playing = false;
      statusText = "定时收音已轻柔淡出。";
    });
    statusText = sleepMins === 0 ? "收音模式：常伴不息" : `已设 ${sleepMins} 分钟后轻柔淡出`;
  }

  function handlePluck(idx: number, hz: number, name: string): void {
    pluckGuqinString(hz, 0.25);
    lastPluckedIdx = idx;
    ripplePulse = 1.0;
    statusText = `轻拨「${name}」弦（${Math.round(hz)} Hz）`;
    if (pluckClearTimer) clearTimeout(pluckClearTimer);
    pluckClearTimer = setTimeout(() => {
      lastPluckedIdx = -1;
    }, 650);
  }

  function handleBowl(): void {
    strikeSingingBowl(activeRx.baseHz, 0.24);
    ripplePulse = 1.0;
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

  async function exportPrescriptionCard(): Promise<void> {
    const W = 960;
    const H = 540;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const bg = await loadImage("/assets/xuanji_wuyin_card.jpg");
    if (bg) {
      ctx.drawImage(bg, 0, 0, W, H);
    } else {
      ctx.fillStyle = "#f6f1e7";
      ctx.fillRect(0, 0, W, H);
    }

    // Calligraphy prescription layout on Xuan-paper
    ctx.fillStyle = "#3f6659";
    ctx.font = "600 15px 'Noto Serif SC', serif";
    ctx.textAlign = "left";
    ctx.fillText(`《黄帝内经》五音疗愈药方笺  ·  此刻心境：${activeMoodObj.label}`, 72, 92);

    ctx.fillStyle = "#23201c";
    ctx.font = "700 46px 'Noto Serif SC', serif";
    ctx.fillText(`${activeRx.char}音 · ${activeRx.effect}`, 72, 168);

    ctx.fillStyle = "#6a5f51";
    ctx.font = "500 19px 'Noto Serif SC', serif";
    ctx.fillText(activeRx.poetic, 72, 224);

    // Three harmonic spec plaques
    const specs = [
      { k: "对应五行", v: `${activeRx.element}行 · 调${activeRx.organ}` },
      { k: "疗愈主频", v: `${Math.round(activeRx.baseHz)} Hz · ${activeRx.binauralDiff} Hz 微振` },
      { k: "自然伴音", v: activeNatureObj.label },
    ];
    specs.forEach((sp, i) => {
      const bx = 72 + i * 246;
      const by = 278;
      ctx.fillStyle = "rgba(255, 253, 248, 0.78)";
      ctx.beginPath();
      ctx.roundRect(bx, by, 228, 92, 12);
      ctx.fill();
      ctx.strokeStyle = "rgba(201, 169, 106, 0.55)";
      ctx.lineWidth = 1.2;
      ctx.stroke();

      ctx.fillStyle = "#7a6f61";
      ctx.font = "500 13px 'Noto Sans SC', system-ui, sans-serif";
      ctx.fillText(sp.k, bx + 18, by + 32);

      ctx.fillStyle = "#2d4e43";
      ctx.font = "700 17px 'Noto Serif SC', serif";
      ctx.fillText(sp.v, bx + 18, by + 64);
    });

    ctx.fillStyle = "#8a7e6d";
    ctx.font = "500 14px 'Noto Sans SC', system-ui, sans-serif";
    ctx.fillText("调息法：吸气三秒纳清，呼气五秒释压 · 璇玑古乐疗愈阁", 72, 434);

    const url = canvas.toDataURL("image/png");
    cardPngUrl = url;
    const a = document.createElement("a");
    a.href = url;
    a.download = `xuanji-wuyin-card-${activeRx.key}.png`;
    a.click();
    statusText = `已直出「${activeRx.title}」宣纸药方笺 PNG。`;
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

    ctx.strokeStyle = "rgba(201, 169, 106, 0.35)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(22, 22, W - 44, H - 44);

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

    ctx.fillStyle = "#f6f1e7";
    ctx.font = "700 44px 'Noto Serif SC', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(activeRx.char, cx, cy - 4);
    ctx.textBaseline = "alphabetic";

    ctx.fillStyle = "#dfca9f";
    ctx.font = "600 15px 'Noto Serif SC', serif";
    ctx.fillText(`五音疗愈药方 · ${activeRx.title} · ${activeRx.effect} · ${activeNatureObj.label}`, cx, 78);

    ctx.fillStyle = "rgba(246, 241, 231, 0.88)";
    ctx.font = "500 18px 'Noto Serif SC', serif";
    ctx.fillText(activeRx.poetic, cx, 114);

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

    const phaseLabel = breath > 0.5 ? "吸气 · 纳清入脾肺" : "呼气 · 释压归宁静";
    ctx.fillStyle = "rgba(223, 202, 159, 0.9)";
    ctx.font = "500 14px 'Noto Sans SC', system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.fillText(`${phaseLabel}  ·  ${Math.round(activeRx.baseHz)} Hz`, 54, H - 48);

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

  function applyShichen(): void {
    const sc = getCurrentShichenPrescription();
    activeTone = sc.tone;
    activeNature = sc.nature;
    startWuyinBgm(sc.tone, sc.nature);
    playing = true;
    ripplePulse = 1.0;
    statusText = `子午流注 · ${sc.shichen}（${sc.organ}）：${sc.tip}`;
  }

  interface IchorWuyinDspExports {
    memory: WebAssembly.Memory;
    wav_ptr: () => bigint;
    sample_rate: () => bigint;
    render_wuyin_wav: (toneIdx: bigint, durationSecs: bigint) => bigint;
  }

  let ichorDspExports: IchorWuyinDspExports | null = null;
  let ichorDspBytes = 0;

  async function renderIchorWuyinWavBlob(tone: WuyinKey, durationSecs = 12): Promise<{ blob: Blob; elapsedMs: number; wasmBytes: number }> {
    const toneMap: Record<WuyinKey, number> = { gong: 0, shang: 1, jue: 2, zhi: 3, yu: 4 };
    const toneIdx = toneMap[tone] ?? 0;
    if (!ichorDspExports) {
      const res = await fetch("/wasm/xuanji_wuyin_dsp.wasm");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const buf = await res.arrayBuffer();
      ichorDspBytes = buf.byteLength;
      const inst = await WebAssembly.instantiate(buf);
      ichorDspExports = inst.instance.exports as unknown as IchorWuyinDspExports;
    }
    const e = ichorDspExports;
    const secs = Math.max(2, Math.min(12, Math.round(durationSecs)));
    const sr = Number(e.sample_rate());
    const ptr = Number(e.wav_ptr());
    const needed = ptr + 44 + secs * sr * 2;
    if (e.memory.buffer.byteLength < needed) {
      e.memory.grow(Math.ceil((needed - e.memory.buffer.byteLength) / 65536));
    }
    const t0 = performance.now();
    const wavLen = Number(e.render_wuyin_wav(BigInt(toneIdx), BigInt(secs)));
    const elapsedMs = Math.max(1, Math.round(performance.now() - t0));
    const wavCopy = new Uint8Array(e.memory.buffer, ptr, wavLen).slice();
    return {
      blob: new Blob([wavCopy], { type: "audio/wav" }),
      elapsedMs,
      wasmBytes: ichorDspBytes,
    };
  }

  async function renderDirectWav(): Promise<void> {
    if (renderingWav) return;
    renderingWav = true;
    statusText = `神血 Wasm32 正在合成 12 秒 432Hz「${activeRx.title}」无损纯音 .wav…`;
    try {
      const { blob, elapsedMs, wasmBytes } = await renderIchorWuyinWavBlob(activeTone, 12);
      if (wavAudioUrl) URL.revokeObjectURL(wavAudioUrl);
      wavAudioUrl = URL.createObjectURL(blob);
      statusText = `神血 Wasm32（${(wasmBytes / 1024).toFixed(2)} KB）仅用 ${elapsedMs} ms 直出 12 秒「${activeRx.title}」432Hz 无损 .wav，可直接试听或保存。`;
    } catch {
      try {
        const blob = await renderWuyinWavBlob(activeTone, 15.0);
        if (wavAudioUrl) URL.revokeObjectURL(wavAudioUrl);
        wavAudioUrl = URL.createObjectURL(blob);
        statusText = `15 秒「${activeRx.title}」432Hz 纯音 .wav 已直出，可直接试听或保存。`;
      } catch {
        statusText = "纯音合成受限，请稍后重试。";
      }
    } finally {
      renderingWav = false;
    }
  }

  $: if (open && pondCanvas) {
    cancelAnimationFrame(pondRaf);
    const canvas = pondCanvas;
    const ctx = canvas.getContext("2d");
    let phase = 0;
    let lastPondTs = 0;
    const drawPond = (ts: number) => {
      if (!open || !ctx) return;
      if (!shouldRenderCanvasFrame(lastPondTs, ts)) {
        pondRaf = requestAnimationFrame(drawPond);
        return;
      }
      lastPondTs = ts;
      const W = canvas.width;
      const H = canvas.height;
      const energy = readWuyinWaveform(waveBuf);
      ripplePulse = Math.max(0, ripplePulse * 0.94);
      const boost = Math.min(1, energy + ripplePulse * 0.7);
      phase += 0.025 + boost * 0.05;

      ctx.clearRect(0, 0, W, H);
      const cx = W / 2;
      const cy = H / 2;

      // Expanding golden-jade water ripples
      for (let i = 0; i < 4; i++) {
        const r = ((phase * 26 + i * 32) % 130) + 14;
        const alpha = Math.max(0, (1 - r / 145) * (0.22 + boost * 0.52));
        ctx.strokeStyle = i % 2 === 0 ? `rgba(223, 202, 159, ${alpha})` : `rgba(110, 168, 149, ${alpha})`;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.ellipse(cx, cy, r * 2.2, r * 0.52, 0, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Live real-time silk waveform ribbon
      ctx.beginPath();
      for (let i = 0; i < waveBuf.length; i++) {
        const x = (i / (waveBuf.length - 1)) * W;
        const sample = waveBuf[i];
        const idle = Math.sin(phase * 1.4 + i * 0.14) * (playing ? 3.5 : 1.5);
        const y = cy + sample * H * 1.65 + idle;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = "rgba(231, 207, 160, 0.88)";
      ctx.lineWidth = 1.8;
      ctx.stroke();

      pondRaf = requestAnimationFrame(drawPond);
    };
    pondRaf = requestAnimationFrame(drawPond);
  } else {
    cancelAnimationFrame(pondRaf);
  }


  interface BreathPattern {
    id: string;
    label: string;
    tone: WuyinKey;
    phases: { name: string; secs: number }[];
  }

  const BREATH_PATTERNS: BreathPattern[] = [
    { id: "478", label: "四七八安神", tone: "yu", phases: [{ name: "缓吸", secs: 4 }, { name: "屏息", secs: 7 }, { name: "长呼", secs: 8 }] },
    { id: "box", label: "方息舒肝", tone: "jue", phases: [{ name: "缓吸", secs: 4 }, { name: "屏息", secs: 4 }, { name: "长呼", secs: 4 }, { name: "静停", secs: 4 }] },
    { id: "calm", label: "慢吐清心", tone: "gong", phases: [{ name: "缓吸", secs: 4 }, { name: "长呼", secs: 6 }] },
    { id: "sleep", label: "归元助眠", tone: "yu", phases: [{ name: "缓吸", secs: 5 }, { name: "屏息", secs: 2 }, { name: "长呼", secs: 7 }] },
  ];

  let activeBreathId = "478";
  let breathRunning = false;
  let breathPhaseLabel = "缓吸";
  let breathRemaining = 4;
  let breathScale = 0.78;
  let breathTimer: number | null = null;
  let renderingBreathWebm = false;

  $: activeBreath = BREATH_PATTERNS.find((b) => b.id === activeBreathId) || BREATH_PATTERNS[0];

  function stopBreathGuide() {
    breathRunning = false;
    if (breathTimer !== null) {
      window.clearInterval(breathTimer);
      breathTimer = null;
    }
    breathScale = 0.78;
  }

  function startBreathGuide(patternId?: string) {
    if (patternId) activeBreathId = patternId;
    const pat = BREATH_PATTERNS.find((b) => b.id === activeBreathId) || BREATH_PATTERNS[0];
    stopBreathGuide();
    breathRunning = true;
    let phaseIdx = 0;
    let elapsedInPhase = 0;
    const tickPhase = () => {
      const ph = pat.phases[phaseIdx];
      breathPhaseLabel = ph.name;
      breathRemaining = Math.max(1, Math.ceil(ph.secs - elapsedInPhase));
      const ratio = Math.min(1, elapsedInPhase / Math.max(1, ph.secs));
      if (ph.name === "缓吸") breathScale = 0.74 + ratio * 0.34;
      else if (ph.name === "长呼") breathScale = 1.08 - ratio * 0.34;
      else if (ph.name === "屏息") breathScale = 1.08;
      else breathScale = 0.74;

      if (elapsedInPhase === 0) {
        if (ph.name === "缓吸") playHealingSfx("jade");
        else if (ph.name === "屏息") playHealingSfx("bowl");
        else if (ph.name === "长呼") {
          const rxTone = WUYIN_PRESCRIPTIONS.find((p) => p.key === pat.tone) ?? WUYIN_PRESCRIPTIONS[0];
          pluckGuqinString(rxTone.baseHz);
        }
      }
      elapsedInPhase += 0.25;
      if (elapsedInPhase >= ph.secs) {
        elapsedInPhase = 0;
        phaseIdx = (phaseIdx + 1) % pat.phases.length;
      }
    };
    tickPhase();
    breathTimer = window.setInterval(tickPhase, 250);
  }

  function toggleBreathGuide() {
    if (breathRunning) stopBreathGuide();
    else startBreathGuide();
  }

  async function renderBreathWebm() {
    if (renderingBreathWebm) return;
    renderingBreathWebm = true;
    try {
      const pat = activeBreath;
      const rx = WUYIN_PRESCRIPTIONS.find((p) => p.key === pat.tone) ?? WUYIN_PRESCRIPTIONS[0];
      const canvas = document.createElement("canvas");
      canvas.width = 960;
      canvas.height = 540;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const bgImg = new Image();
      bgImg.crossOrigin = "anonymous";
      bgImg.src = "/assets/xuanji_breath_cinema.jpg";
      await new Promise<void>((resolve) => {
        bgImg.onload = () => resolve();
        bgImg.onerror = () => resolve();
      });

      const DURATION = 10;
      const audioCtx = new AudioContext();
      const dest = audioCtx.createMediaStreamDestination();
      renderWuyinCinemaAudio(audioCtx, dest, pat.tone, DURATION);

      const stream = canvas.captureStream(30);
      dest.stream.getAudioTracks().forEach((t) => stream.addTrack(t));
      const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
        ? "video/webm;codecs=vp9,opus"
        : "video/webm";
      const rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 2_600_000 });
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };

      const done = new Promise<Blob>((resolve) => {
        rec.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
      });
      rec.start();
      const t0 = performance.now();
      const cycleTotal = pat.phases.reduce((s, x) => s + x.secs, 0);

      const drawFrame = () => {
        const elapsed = (performance.now() - t0) / 1000;
        if (elapsed >= DURATION) {
          rec.stop();
          void audioCtx.close();
          return;
        }
        ctx.fillStyle = "#101b19";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        if (bgImg.complete && bgImg.naturalWidth > 0) {
          ctx.globalAlpha = 0.88;
          ctx.drawImage(bgImg, 0, 0, canvas.width, canvas.height);
          ctx.globalAlpha = 1;
        }
        let rem = elapsed % cycleTotal;
        let cur = pat.phases[0];
        for (const ph of pat.phases) {
          if (rem < ph.secs) { cur = ph; break; }
          rem -= ph.secs;
        }
        const ratio = Math.min(1, rem / Math.max(1, cur.secs));
        const r = cur.name === "缓吸" ? 72 + ratio * 54 : cur.name === "长呼" ? 126 - ratio * 54 : cur.name === "屏息" ? 126 : 72;

        const cx = canvas.width / 2;
        const cy = canvas.height / 2;
        const grad = ctx.createRadialGradient(cx, cy, r * 0.15, cx, cy, r * 1.45);
        grad.addColorStop(0, "rgba(212, 186, 130, 0.34)");
        grad.addColorStop(0.65, "rgba(63, 102, 89, 0.24)");
        grad.addColorStop(1, "rgba(16, 27, 25, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, r * 1.45, 0, Math.PI * 2);
        ctx.fill();

        ctx.strokeStyle = "rgba(223, 202, 159, 0.82)";
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.stroke();

        ctx.fillStyle = "#f6f1e7";
        ctx.textAlign = "center";
        ctx.font = '600 30px "Noto Serif SC", serif';
        ctx.fillText(cur.name, cx, cy + 6);
        ctx.font = '400 15px "Noto Serif SC", serif';
        ctx.fillStyle = "rgba(223, 202, 159, 0.92)";
        ctx.fillText(`${pat.label} · ${rx.char}音 ${Math.round(rx.baseHz)}Hz · ${Math.max(1, Math.ceil(cur.secs - rem))}s`, cx, cy + 36);

        requestAnimationFrame(drawFrame);
      };
      requestAnimationFrame(drawFrame);

      const blob = await done;
      if (cinemaVideoUrl) URL.revokeObjectURL(cinemaVideoUrl);
      cinemaVideoUrl = URL.createObjectURL(blob);
      playHealingSfx("bowl");
    } finally {
      renderingBreathWebm = false;
    }
  }


  interface IncensePreset {
    id: string;
    label: string;
    mins: number;
  }

  const INCENSE_PRESETS: IncensePreset[] = [
    { id: "sit5", label: "静坐5分", mins: 5 },
    { id: "tea15", label: "半盏茶", mins: 15 },
    { id: "inc25", label: "一炷香", mins: 25 },
    { id: "go45", label: "一局棋", mins: 45 },
  ];

  let incensePresetId = "inc25";
  let incenseRunning = false;
  let incenseTotalSecs = 25 * 60;
  let incenseLeftSecs = 25 * 60;
  let incenseTimer: number | null = null;

  $: activeIncense = INCENSE_PRESETS.find((x) => x.id === incensePresetId) || INCENSE_PRESETS[2];
  $: incenseProgress = incenseTotalSecs > 0 ? Math.min(1, Math.max(0, 1 - incenseLeftSecs / incenseTotalSecs)) : 0;

  function formatMmSs(total: number): string {
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function stopIncense() {
    incenseRunning = false;
    if (incenseTimer !== null) {
      window.clearInterval(incenseTimer);
      incenseTimer = null;
    }
  }

  function selectIncensePreset(id: string) {
    incensePresetId = id;
    const hit = INCENSE_PRESETS.find((x) => x.id === id) || INCENSE_PRESETS[2];
    stopIncense();
    incenseTotalSecs = hit.mins * 60;
    incenseLeftSecs = hit.mins * 60;
    playHealingSfx("click");
  }

  function toggleIncense() {
    if (incenseRunning) {
      stopIncense();
      playHealingSfx("click");
      return;
    }
    if (incenseLeftSecs <= 0) {
      incenseTotalSecs = activeIncense.mins * 60;
      incenseLeftSecs = activeIncense.mins * 60;
    }
    incenseRunning = true;
    playHealingSfx("bowl");
    incenseTimer = window.setInterval(() => {
      if (incenseLeftSecs > 1) {
        incenseLeftSecs -= 1;
      } else {
        incenseLeftSecs = 0;
        stopIncense();
        playHealingSfx("bowl");
        window.setTimeout(() => playHealingSfx("jade"), 700);
        window.setTimeout(() => playHealingSfx("bowl"), 1450);
      }
    }, 1000);
  }

  async function exportIncenseCardPng() {
    const rx = activeRx;
    const canvas = document.createElement("canvas");
    canvas.width = 1280;
    canvas.height = 720;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const bg = new Image();
    bg.crossOrigin = "anonymous";
    bg.src = "/assets/xuanji_incense_card.jpg";
    await new Promise<void>((resolve) => {
      bg.onload = () => resolve();
      bg.onerror = () => resolve();
    });
    ctx.fillStyle = "#f6f1e7";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (bg.complete && bg.naturalWidth > 0) {
      ctx.drawImage(bg, 0, 0, canvas.width, canvas.height);
    }

    const doneMins = Math.max(1, Math.round((incenseTotalSecs - incenseLeftSecs) / 60) || activeIncense.mins);
    const today = new Date().toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" });

    ctx.fillStyle = "#3f6659";
    ctx.font = '500 22px "Noto Serif SC", serif';
    ctx.fillText("璇玑 · 焚香静修雅笺", 104, 150);

    ctx.fillStyle = "#1f2b27";
    ctx.font = '700 62px "Noto Serif SC", serif';
    ctx.fillText(`${activeIncense.label} · 心定神安`, 104, 248);

    ctx.fillStyle = "#4d5c56";
    ctx.font = '400 28px "Noto Serif SC", serif';
    ctx.fillText(`伴乐：${rx.title}（${Math.round(rx.baseHz)} Hz）`, 104, 326);
    ctx.fillText(`静修时长：${doneMins} 分钟 · 进度 ${Math.round(incenseProgress * 100)}%`, 104, 376);
    ctx.fillText(`岁次记录：${today}`, 104, 426);

    ctx.fillStyle = "#3f6659";
    ctx.font = '400 24px "Noto Serif SC", serif';
    ctx.fillText("「一炷清香伴古韵，心无旁骛自生慧。」", 104, 520);

    // Vermilion Xuanji seal
    ctx.fillStyle = "#b64234";
    ctx.fillRect(104, 560, 74, 74);
    ctx.strokeStyle = "#f6f1e7";
    ctx.lineWidth = 2.5;
    ctx.strokeRect(110, 566, 62, 62);
    ctx.fillStyle = "#f6f1e7";
    ctx.font = '700 26px "Noto Serif SC", serif';
    ctx.fillText("璇", 128, 594);
    ctx.fillText("玑", 128, 624);

    if (cardPngUrl) URL.revokeObjectURL(cardPngUrl);
    const blob = await new Promise<Blob | null>((r) => canvas.toBlob(r, "image/png"));
    if (!blob) return;
    cardPngUrl = URL.createObjectURL(blob);
    playHealingSfx("jade");
  }


  let savedFileToast = "";
  let lastSavedPath = "";

  async function saveMediaAsset(url: string, filename: string) {
    if (!url) return;
    try {
      const res = await saveUrlToAtelier(url, filename);
      playHealingSfx("jade");
      if (res.native && res.savedPath) {
        lastSavedPath = res.savedPath;
        savedFileToast = `已存入作品匣：${res.savedPath}`;
      } else {
        savedFileToast = `已保存：${filename}`;
      }
    } catch {
      savedFileToast = "保存失败，请重试";
    }
  }


  let aiVerse = "";
  let aiVerseMeta = "";
  let generatingVerse = false;
  let verseFallbackIdx = 0;

  const FALLBACK_VERSES: Record<WuyinKey, string[]> = {
    gong: [
      "松风拂案定中宫，一盏清茶万虑空。",
      "厚土无言承百物，心安处处是晴风。",
    ],
    shang: [
      "秋声入竹洗尘埃，玉露清商自遣怀。",
      "素月微明收乱绪，静听金石落苍苔。",
    ],
    jue: [
      "春风解冻柳先知，一曲青角舒旧眉。",
      "疏影横窗生暖意，放怀天地自逶迤。",
    ],
    zhi: [
      "暖日融烟照曲廊，徵音轻动暖心房。",
      "炉边慢煮半壶雪，笑看流光岁月长。",
    ],
    yu: [
      "夜深泉落静无声，羽调清寒润玉衡。",
      "归去来兮收倦影，星河低垂枕松风。",
    ],
  };

  async function generateAiVerse(): Promise<void> {
    if (generatingVerse) return;
    generatingVerse = true;
    statusText = "正在为当前药乐题诗…";
    try {
      const res = await invoke<{ reply: string; model: string; latencyMs: number; endpoint: string }>(
        "invoke_model_chat",
        {
          prompt: `当前五音药方为「${activeRx.title}」（${activeRx.char}音 · ${activeRx.organ} · ${activeRx.effect}），心境为「${activeMoodObj.label}」。请题一首两句七言宋风疗愈清诗，只输出诗句本身，不要标题和解释。`,
          systemPrompt: "你是精通宋代诗词与《黄帝内经》五音疗愈的雅士，诗句温润克制。",
        }
      );
      aiVerse = res.reply.trim();
      aiVerseMeta = `${res.model} · ${res.latencyMs} ms`;
      playHealingSfx("jade");
      statusText = `已由智脑题诗（${res.latencyMs} ms）`;
    } catch {
      const pool = FALLBACK_VERSES[activeTone] || FALLBACK_VERSES.gong;
      aiVerse = pool[verseFallbackIdx % pool.length];
      verseFallbackIdx += 1;
      aiVerseMeta = "雅集词库 · 可在器物养护接入模型 API";
      playHealingSfx("jade");
      statusText = "已奉上宋风雅集题诗（接入本地/在线模型后将实时创作）";
    } finally {
      generatingVerse = false;
    }
  }

  function closeMediaPreview(): void {
    if (cinemaVideoUrl) {
      URL.revokeObjectURL(cinemaVideoUrl);
      cinemaVideoUrl = "";
    }
    cardPngUrl = "";
    if (wavAudioUrl) { URL.revokeObjectURL(wavAudioUrl); wavAudioUrl = ""; }
  }

  // 融会贯通 · 任督二脉 × 子午流注双盘联动 (xuanji_rendu_meridian.wasm + xuanji_daoyi_ziwu_clock.wasm + run_grace_rendu_circuit)
  const WUYIN_RENDU_ACUPOINTS = ["百会", "印堂", "膻中", "气海丹田", "会阴", "命门", "大椎"] as const;
  let wyRenduCanvas: HTMLCanvasElement | null = null;
  let wyZiwuCanvas: HTMLCanvasElement | null = null;
  let wyRenduExports: { memory: WebAssembly.Memory; render_rendu_meridian: (s: bigint, k: bigint) => bigint } | null = null;
  let wyZiwuExports: { memory: WebAssembly.Memory; render_daoyi_ziwu_clock: (s: bigint, k: bigint) => bigint } | null = null;
  let wyRenduStep = 0;
  let wyRenduBusy = false;
  let wyRenduSummary = "";

  async function renderWuyinRenduCanvas(step = wyRenduStep): Promise<void> {
    if (!wyRenduCanvas) return;
    try {
      if (!wyRenduExports) {
        const res = await fetch("/wasm/xuanji_rendu_meridian.wasm");
        if (!res.ok) return;
        const buf = await res.arrayBuffer();
        const inst = await WebAssembly.instantiate(buf);
        wyRenduExports = inst.instance.exports as unknown as {
          memory: WebAssembly.Memory;
          render_rendu_meridian: (s: bigint, k: bigint) => bigint;
        };
      }
      const ex = wyRenduExports;
      const fbBase = 4096;
      const w = 256;
      const h = 192;
      const needBytes = fbBase + w * h * 4;
      if (ex.memory.buffer.byteLength < needBytes) {
        ex.memory.grow(Math.ceil((needBytes - ex.memory.buffer.byteLength) / 65536));
      }
      const toneStyleMap: Record<WuyinKey, number> = { gong: 0, jue: 1, zhi: 2, shang: 0, yu: 3 };
      const styleIdx = toneStyleMap[activeTone] ?? 0;
      const written = Number(ex.render_rendu_meridian(BigInt(styleIdx), BigInt(step)));
      const pixels = new Uint8ClampedArray(ex.memory.buffer, fbBase, written).slice();
      const ctx = wyRenduCanvas.getContext("2d");
      if (ctx) ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
    } catch {
      // Keep healing modal smooth if wasm unavailable
    }
  }

  async function renderWuyinZiwuCanvas(): Promise<void> {
    if (!wyZiwuCanvas) return;
    try {
      if (!wyZiwuExports) {
        const res = await fetch("/wasm/xuanji_daoyi_ziwu_clock.wasm");
        if (!res.ok) return;
        const buf = await res.arrayBuffer();
        const inst = await WebAssembly.instantiate(buf);
        wyZiwuExports = inst.instance.exports as unknown as {
          memory: WebAssembly.Memory;
          render_daoyi_ziwu_clock: (s: bigint, k: bigint) => bigint;
        };
      }
      const ex = wyZiwuExports;
      const fbBase = 4096;
      const w = 256;
      const h = 192;
      const needBytes = fbBase + w * h * 4;
      if (ex.memory.buffer.byteLength < needBytes) {
        ex.memory.grow(Math.ceil((needBytes - ex.memory.buffer.byteLength) / 65536));
      }
      const toneStyleMap: Record<WuyinKey, number> = { gong: 0, jue: 0, zhi: 1, shang: 2, yu: 3 };
      const styleIdx = toneStyleMap[activeTone] ?? 0;
      const shichenIdx = Math.floor(((new Date().getHours() + 1) % 24) / 2);
      const written = Number(ex.render_daoyi_ziwu_clock(BigInt(styleIdx), BigInt(shichenIdx)));
      const pixels = new Uint8ClampedArray(ex.memory.buffer, fbBase, written).slice();
      const ctx = wyZiwuCanvas.getContext("2d");
      if (ctx) ctx.putImageData(new ImageData(pixels, w, h), 0, 0);
    } catch {
      // Keep healing modal smooth if wasm unavailable
    }
  }

  async function pulseWuyinRendu(): Promise<void> {
    if (wyRenduBusy) return;
    wyRenduBusy = true;
    wyRenduStep = (wyRenduStep + 1) % WUYIN_RENDU_ACUPOINTS.length;
    playMeridianResonance(activeTone);
    await Promise.all([renderWuyinRenduCanvas(wyRenduStep), renderWuyinZiwuCanvas()]);
    try {
      if (typeof window !== "undefined" && "__TAURI_INTERNALS__" in window) {
        const res = await invoke<{
          grandQiScore: number;
          enginesFired: number;
          totalElapsedMs: number;
          rendu: { renduState: string };
          daoyi?: { jingScore: number; qiScore: number; shenScore: number } | null;
          wuxing?: { harmonyScore: number } | null;
        }>("run_grace_rendu_circuit");
        const sanbaoStr = res.daoyi ? ` · 精${res.daoyi.jingScore}/气${res.daoyi.qiScore}/神${res.daoyi.shenScore}` : "";
        const wxStr = res.wuxing ? ` · 五行${res.wuxing.harmonyScore}` : "";
        wyRenduSummary = `${res.rendu.renduState} · ${res.enginesFired}脉合道 ${res.grandQiScore}分${sanbaoStr}${wxStr}（${res.totalElapsedMs} ms）`;
      } else {
        wyRenduSummary = `五音共振 · ${shichenNow.shichen}行气至「${WUYIN_RENDU_ACUPOINTS[wyRenduStep]}」`;
      }
    } catch {
      wyRenduSummary = `五音共振 · ${shichenNow.shichen}行气至「${WUYIN_RENDU_ACUPOINTS[wyRenduStep]}」`;
    } finally {
      statusText = `融会贯通：${shichenNow.shichen} ${activeRx.char}音行气至「${WUYIN_RENDU_ACUPOINTS[wyRenduStep]}」穴`;
      wyRenduBusy = false;
    }
  }

  $: if (open && wyRenduCanvas) {
    void renderWuyinRenduCanvas(wyRenduStep);
  }
  $: if (open && wyZiwuCanvas) {
    void renderWuyinZiwuCanvas();
  }

  let wySanbao = { jing: 68, qi: 66, shen: 70, rounds: 0, realmState: "初养元气 · 渐入佳境", actionNote: "可随时采精微休、丹田吐纳或颂钵养神" };
  let wySanbaoBusy = false;

  async function triggerWySanbao(mode: "status" | "jing" | "qi" | "shen" | "boost"): Promise<void> {
    if (wySanbaoBusy) return;
    wySanbaoBusy = true;
    const toneMap: Record<string, WuyinKey> = { jing: "yu", qi: "jue", shen: "zhi", boost: "gong", status: activeTone };
    if (mode !== "status") playMeridianResonance(toneMap[mode] ?? activeTone);
    try {
      if (typeof window !== "undefined" && "__TAURI_INTERNALS__" in window) {
        const res = await invoke<{
          jing: number; qi: number; shen: number; rounds: number; realmState: string; actionNote: string;
        }>("run_grace_sanbao_recharge", { mode });
        wySanbao = res;
      } else if (mode !== "status") {
        const delta: Record<string, [number, number, number, string]> = {
          jing: [12, 3, 4, "采精微休圆满（精+12 气+3 神+4）"],
          qi: [2, 10, 3, "丹田吐纳圆满（气+10 精+2 神+3）"],
          shen: [4, 5, 15, "颂钵养神圆满（神+15 气+5 精+4）"],
          boost: [8, 8, 8, "三宝合充圆满（精+8 气+8 神+8）"],
        };
        const [dj, dq, ds, note] = delta[mode] ?? [0, 0, 0, ""];
        const jing = Math.min(100, wySanbao.jing + dj);
        const qi = Math.min(100, wySanbao.qi + dq);
        const shen = Math.min(100, wySanbao.shen + ds);
        const avg = Math.round((jing + qi + shen) / 3);
        wySanbao = {
          jing, qi, shen, rounds: wySanbao.rounds + 1,
          realmState: avg >= 92 ? "三宝圆满 · 精气神合道" : avg >= 80 ? "气血充盈 · 神清气爽" : "阴阳调和 · 稳步培元",
          actionNote: note,
        };
      }
      if (mode !== "status") statusText = wySanbao.actionNote;
    } catch {
      // Keep UI responsive
    } finally {
      wySanbaoBusy = false;
    }
  }

  $: if (open) {
    void triggerWySanbao("status");
  }

  onDestroy(() => {
    if (cinemaVideoUrl) URL.revokeObjectURL(cinemaVideoUrl);
    if (wavAudioUrl) URL.revokeObjectURL(wavAudioUrl);
    cancelAnimationFrame(pondRaf);
    if (pluckClearTimer) clearTimeout(pluckClearTimer);
  });
</script>

{#if open}
  <div class="wy-backdrop" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) open = false; }}>
    <div class="wy-modal xj-liquid-surface" role="dialog" aria-modal="true" aria-label="五音药乐疗愈阁" use:xuanjiSpringMount>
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
            <button type="button" class="wy-btn wy-btn-jade" onclick={exportPrescriptionCard}>
              存药方卡
            </button>
            <button type="button" class="wy-btn wy-btn-jade" disabled={renderingWav} onclick={renderDirectWav}>
              {renderingWav ? "合成纯音…" : "直出纯音"}
            </button>
            <button type="button" class="wy-btn wy-btn-gold" disabled={generatingVerse} onclick={generateAiVerse}>
              {generatingVerse ? "题诗中…" : "AI 题诗"}
            </button>
            <button type="button" class="wy-btn wy-btn-ghost" onclick={() => (open = false)}>
              收起药乐
            </button>
          </div>
          {#if statusText}
            <p class="wy-status" role="status">{statusText}</p>
          {/if}
          {#if aiVerse}
            <div class="wy-ai-verse">
              <p>{aiVerse}</p>
              <small>{aiVerseMeta}</small>
            </div>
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

      <section class="wy-strip">
        <span class="wy-strip-label">此刻心境</span>
        <div class="wy-pills">
          {#each MOOD_PULSES as mood}
            <button
              type="button"
              class="wy-pill"
              class:active={activeMoodId === mood.id}
              onclick={() => applyMoodPulse(mood)}
            >
              {mood.label}
            </button>
          {/each}
          <button type="button" class="wy-pill wy-pill-gold" onclick={applyShichen} title={`当前 ${shichenNow.shichen} · ${shichenNow.organ}`}>
            顺应时辰
          </button>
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

      <section class="wy-strip wy-mix-row">
        <div class="wy-mix-left">
          <span class="wy-strip-label">自然伴音</span>
          <div class="wy-pills">
            {#each NATURE_LAYERS as nat}
              <button
                type="button"
                class="wy-pill"
                class:active={activeNature === nat.key}
                onclick={() => selectNature(nat.key)}
              >
                {nat.label}
              </button>
            {/each}
          </div>
        </div>
        <div class="wy-mix-right">
          <label class="wy-vol">
            <span>音量</span>
            <input type="range" min="10" max="100" bind:value={volumePct} oninput={handleVolumeInput} />
          </label>
          <button type="button" class="wy-pill" class:active={sleepMins > 0} onclick={cycleSleepTimer}>
            {sleepMins === 0 ? "定时收音" : `${sleepMins}分淡出`}
          </button>
        </div>
      </section>

      <section class="wy-pond-wrap">
        <canvas bind:this={pondCanvas} class="wy-pond" width="840" height="96"></canvas>
        <div class="wy-pond-tag">{shichenNow.shichen} · {activeRx.guardianBeast} · {activeRx.martialArt} · {activeRx.immortalArt} · {Math.round(activeRx.baseHz)} Hz</div>
      </section>

      <section class="wy-guqin" style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
        <div style="display:flex;gap:8px;flex-shrink:0;">
          <canvas bind:this={wyRenduCanvas} width="256" height="192" style="width:116px;height:87px;border-radius:10px;border:1px solid rgba(201,169,106,0.38);"></canvas>
          <canvas bind:this={wyZiwuCanvas} width="256" height="192" style="width:116px;height:87px;border-radius:10px;border:1px solid rgba(63,102,89,0.45);"></canvas>
        </div>
        <div style="flex:1;min-width:200px;">
          <div class="wy-guqin-head" style="margin-bottom:6px;">
            <strong>融会贯通 · 任督二脉 × 子午流注双盘联动</strong>
            <small>当前穴位：{WUYIN_RENDU_ACUPOINTS[wyRenduStep]} · {shichenNow.shichen} · {wyRenduSummary || `${activeRx.char}音联动 103 台 Wasm32 与七脉 Grace 引擎`}</small>
          </div>
          <div class="wy-actions" style="margin-top:6px;">
            <button type="button" class="wy-btn wy-btn-jade" disabled={wyRenduBusy} onclick={pulseWuyinRendu}>
              {wyRenduBusy ? "贯通中…" : "融会贯通"}
            </button>
          </div>
        </div>
      </section>

      <section class="wy-guqin">
        <div class="wy-guqin-head" style="margin-bottom:6px;">
          <strong>三宝充能 · 实时获取精气神（Grace 原生账本）</strong>
          <small>精 {wySanbao.jing}% · 气 {wySanbao.qi}% · 神 {wySanbao.shen}% · 已修 {wySanbao.rounds} 轮 · {wySanbao.realmState}</small>
        </div>
        <div style="font-size:12px;opacity:0.86;margin-bottom:8px;">{wySanbao.actionNote}</div>
        <div class="wy-actions">
          <button type="button" class="wy-btn wy-btn-jade" disabled={wySanbaoBusy} onclick={() => void triggerWySanbao("jing")}>采精微休</button>
          <button type="button" class="wy-btn" disabled={wySanbaoBusy} onclick={() => void triggerWySanbao("qi")}>丹田吐纳</button>
          <button type="button" class="wy-btn wy-btn-gold" disabled={wySanbaoBusy} onclick={() => void triggerWySanbao("shen")}>颂钵养神</button>
          <button type="button" class="wy-btn wy-btn-primary" disabled={wySanbaoBusy} onclick={() => void triggerWySanbao("boost")}>三宝合充</button>
        </div>
      </section>

      <section class="wy-guqin">
        <div class="wy-guqin-head">
          <strong>道医子午流注 · 六字诀导引</strong>
          <small>{shichenNow.shichen}当令：{shichenNow.meridian}（传统道医养生文化参考）</small>
        </div>
        <div style="display:grid;gap:6px;font-size:12.5px;line-height:1.55;opacity:0.92;">
          <div><strong>子午起居：</strong>{shichenNow.daoyiRegimen}</div>
          <div><strong>六字诀吐纳：</strong>{activeRx.liuzijue} · <strong>配穴导引：</strong>{activeRx.acupointGuide}</div>
          <div><strong>道医精义：</strong>{activeRx.daoyiTip}</div>
        </div>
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


      <section class="wy-breath">
        <div class="wy-breath-head">
          <div>
            <strong>息调雅境 · 古乐调息</strong>
            <small>{activeBreath.label} · {breathRunning ? `${breathPhaseLabel} ${breathRemaining}s` : "随古琴洞箫节律慢呼吸"}</small>
          </div>
          <div class="wy-breath-actions">
            <button type="button" class="wy-btn wy-btn-primary" onclick={toggleBreathGuide}>
              {breathRunning ? "暂歇调息" : "开始调息"}
            </button>
            <button type="button" class="wy-btn wy-btn-gold" disabled={renderingBreathWebm} onclick={renderBreathWebm}>
              {renderingBreathWebm ? "录制中…" : "直出调息片"}
            </button>
          </div>
        </div>
        <div class="wy-breath-row">
          <div class="wy-breath-pills">
            {#each BREATH_PATTERNS as pat}
              <button
                type="button"
                class="wy-pill"
                class:active={activeBreathId === pat.id}
                onclick={() => { activeBreathId = pat.id; if (breathRunning) startBreathGuide(pat.id); else playHealingSfx("click"); }}
              >
                {pat.label}
              </button>
            {/each}
          </div>
          <div class="wy-breath-orb-wrap" aria-live="polite">
            <div class="wy-breath-orb" style={`transform: scale(${breathScale.toFixed(3)})`}>
              <span>{breathRunning ? breathPhaseLabel : "静息"}</span>
            </div>
          </div>
        </div>
      </section>


      <section class="wy-incense">
        <div class="wy-breath-head">
          <div>
            <strong>焚香专注 · 一炷香</strong>
            <small>{activeIncense.label} · 剩余 {formatMmSs(incenseLeftSecs)} · 配 {activeRx.char}音疗愈</small>
          </div>
          <div class="wy-breath-actions">
            <button type="button" class="wy-btn wy-btn-primary" onclick={toggleIncense}>
              {incenseRunning ? "熄香暂歇" : "燃香专注"}
            </button>
            <button type="button" class="wy-btn wy-btn-gold" onclick={exportIncenseCardPng}>
              存专注雅笺
            </button>
          </div>
        </div>
        <div class="wy-breath-pills">
          {#each INCENSE_PRESETS as item}
            <button
              type="button"
              class="wy-pill"
              class:active={incensePresetId === item.id}
              onclick={() => selectIncensePreset(item.id)}
            >
              {item.label}
            </button>
          {/each}
        </div>
        <div class="wy-incense-bar" aria-label="燃香进度">
          <div class="wy-incense-ash" style={`width: ${(incenseProgress * 100).toFixed(2)}%`}></div>
          <span class="wy-incense-ember" class:glowing={incenseRunning}></span>
        </div>
      </section>

      {#if cinemaVideoUrl || cardPngUrl || wavAudioUrl}
        <section class="wy-cinema">
          <div class="wy-cinema-head">
            <strong>{activeRx.title} · 直出成品</strong>
            <div class="wy-cinema-actions">
              {#if cinemaVideoUrl}
                <button type="button" class="wy-btn wy-btn-primary" onclick={() => saveMediaAsset(cinemaVideoUrl, `xuanji-wuyin-${activeRx.key}.webm`)}>
                  保存 .webm
                </button>
              {/if}
              {#if wavAudioUrl}
                <button type="button" class="wy-btn wy-btn-gold" onclick={() => saveMediaAsset(wavAudioUrl, `xuanji-wuyin-${activeRx.key}-432hz.wav`)}>
                  保存 .wav
                </button>
              {/if}
              <button type="button" class="wy-btn wy-btn-ghost" onclick={closeMediaPreview}>
                收起成片
              </button>
            </div>
          </div>
          {#if cinemaVideoUrl}
            <video class="wy-video" src={cinemaVideoUrl} controls autoplay loop playsinline>
              <track kind="captions" />
            </video>
          {/if}
          {#if cardPngUrl}
            <img class="wy-card-img" src={cardPngUrl} alt="五音疗愈药方笺" />
            <div class="wy-cinema-actions">
              <button type="button" class="wy-btn wy-btn-gold" onclick={() => saveMediaAsset(cardPngUrl, `xuanji-wuyin-card-${activeRx.key}.png`)}>存入作品匣</button>
            </div>
          {/if}
          {#if savedFileToast}
            <div class="wy-save-note">
              <span>{savedFileToast}</span>
              {#if lastSavedPath}
                <button type="button" class="wy-btn wy-btn-primary" onclick={() => openAtelierFile(lastSavedPath)}>立即打开</button>
              {/if}
            </div>
          {/if}
          {#if wavAudioUrl}
            <audio class="wy-audio" src={wavAudioUrl} controls autoplay></audio>
          {/if}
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
    padding: 18px;
    overflow-y: auto;
  }

  .wy-modal {
    width: min(900px, 100%);
    background: #f6f1e7;
    border: 1px solid rgba(201, 169, 106, 0.48);
    border-radius: 22px;
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    gap: 13px;
    box-shadow: 0 24px 64px rgba(15, 24, 22, 0.28);
    color: #26221e;
    font-family: "Noto Sans SC", system-ui, -apple-system, sans-serif;
  }

  .wy-hero {
    border-radius: 16px;
    padding: 20px 22px;
    border: 1px solid rgba(201, 169, 106, 0.36);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.86) 52%, rgba(246, 241, 231, 0.26) 100%),
      url("/assets/xuanji_wuyin_hero.jpg") right center / cover no-repeat;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }

  .wy-hero-copy {
    max-width: 560px;
    display: flex;
    flex-direction: column;
    gap: 9px;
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
    font-size: 24px;
    color: #211d19;
  }

  .wy-hero h2 em {
    font-style: normal;
    color: #3f6659;
  }

  .wy-poetic {
    margin: 0;
    font-size: 13.5px;
    line-height: 1.58;
    color: #554d43;
  }

  .wy-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 2px;
  }

  .wy-btn {
    padding: 7px 13px;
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
    width: 102px;
    height: 102px;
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
    width: 70px;
    height: 70px;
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
    font-size: 22px;
    line-height: 1;
    color: #3f6659;
  }

  .wy-breath-core small {
    font-size: 10px;
    color: #6f6457;
  }

  .wy-strip {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    background: #faf6ee;
    border: 1px solid rgba(201, 169, 106, 0.3);
    border-radius: 13px;
    padding: 9px 13px;
  }

  .wy-mix-row {
    justify-content: space-between;
  }

  .wy-mix-left,
  .wy-mix-right {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .wy-strip-label {
    font-family: "Noto Serif SC", serif;
    font-size: 12.5px;
    font-weight: 700;
    color: #3f6659;
    white-space: nowrap;
  }

  .wy-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .wy-pill {
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    border: 1px solid rgba(63, 102, 89, 0.22);
    background: #f6f1e7;
    color: #4f483f;
    cursor: pointer;
    transition: background 0.14s ease, border-color 0.14s ease, color 0.14s ease;
  }

  .wy-pill.active {
    background: #3f6659;
    border-color: #3f6659;
    color: #f6f1e7;
  }

  .wy-vol {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: #5c544a;
    font-weight: 600;
  }

  .wy-vol input {
    width: 78px;
    accent-color: #3f6659;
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
    padding: 11px 9px;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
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
    font-size: 23px;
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
    padding: 12px 15px;
    display: flex;
    flex-direction: column;
    gap: 9px;
  }

  .wy-guqin-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
  }

  .wy-guqin-head strong {
    font-family: "Noto Serif SC", serif;
    font-size: 14px;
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
    height: 42px;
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

  .wy-video,
  .wy-card-img {
    width: 100%;
    max-height: 300px;
    border-radius: 12px;
    background: #0a1211;
    object-fit: contain;
  }

  .wy-pill-gold {
    background: rgba(201, 169, 106, 0.22);
    border-color: rgba(201, 169, 106, 0.62);
    color: #4f3d1d;
  }

  .wy-pond-wrap {
    position: relative;
    border-radius: 14px;
    overflow: hidden;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background:
      linear-gradient(180deg, rgba(19, 33, 30, 0.56), rgba(13, 22, 20, 0.62)),
      url("/assets/xuanji_wuyin_ripple.jpg") center / cover no-repeat;
    height: 92px;
  }

  .wy-pond {
    width: 100%;
    height: 100%;
    display: block;
  }

  .wy-pond-tag {
    position: absolute;
    right: 12px;
    bottom: 8px;
    font-size: 11px;
    color: rgba(223, 202, 159, 0.88);
    letter-spacing: 0.04em;
    pointer-events: none;
  }

  .wy-audio {
    width: 100%;
    height: 40px;
    border-radius: 10px;
  }

  .wy-breath {
    border-radius: 14px;
    padding: 14px 16px;
    border: 1px solid rgba(201, 169, 106, 0.36);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.94) 0%, rgba(246, 241, 231, 0.78) 58%, rgba(246, 241, 231, 0.32) 100%),
      url("/assets/xuanji_breath_hero.jpg") center right / cover no-repeat;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .wy-breath-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }

  .wy-breath-head strong {
    display: block;
    font-family: "Noto Serif SC", serif;
    font-size: 14px;
    color: #1f2d28;
  }

  .wy-breath-head small {
    font-size: 12px;
    color: #4f615a;
  }

  .wy-breath-actions,
  .wy-breath-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .wy-breath-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .wy-breath-orb-wrap {
    width: 64px;
    height: 64px;
    display: grid;
    place-items: center;
  }

  .wy-breath-orb {
    width: 52px;
    height: 52px;
    border-radius: 999px;
    background: radial-gradient(circle, rgba(201, 169, 106, 0.36), rgba(63, 102, 89, 0.24));
    border: 1.5px solid rgba(63, 102, 89, 0.56);
    display: grid;
    place-items: center;
    font-family: "Noto Serif SC", serif;
    font-size: 12px;
    color: #213730;
    transition: transform 240ms ease;
  }


  .wy-incense {
    border-radius: 14px;
    padding: 14px 16px;
    border: 1px solid rgba(201, 169, 106, 0.36);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.94) 0%, rgba(246, 241, 231, 0.76) 58%, rgba(246, 241, 231, 0.28) 100%),
      url("/assets/xuanji_incense_hero.jpg") center right / cover no-repeat;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .wy-incense-bar {
    height: 8px;
    border-radius: 999px;
    background: rgba(154, 128, 86, 0.26);
    display: flex;
    align-items: center;
    overflow: hidden;
  }

  .wy-incense-ash {
    height: 100%;
    background: linear-gradient(90deg, rgba(160, 164, 156, 0.68), rgba(63, 102, 89, 0.72));
    transition: width 350ms linear;
  }

  .wy-incense-ember {
    width: 10px;
    height: 10px;
    border-radius: 999px;
    background: #b64234;
    flex: none;
    opacity: 0.45;
  }

  .wy-incense-ember.glowing {
    opacity: 1;
    box-shadow: 0 0 10px rgba(182, 66, 52, 0.85);
  }


  .wy-save-note {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    font-size: 12px;
    color: #2f5247;
    background: rgba(63, 102, 89, 0.1);
    border: 1px solid rgba(63, 102, 89, 0.24);
    border-radius: 10px;
    padding: 8px 12px;
  }

  .wy-ai-verse {
    margin-top: 10px;
    padding: 10px 14px;
    border-radius: 12px;
    background: rgba(255, 252, 246, 0.86);
    border: 1px solid rgba(201, 169, 106, 0.42);
    color: #1f2d28;
  }

  .wy-ai-verse p {
    margin: 0 0 4px;
    font-family: "Noto Serif SC", serif;
    font-size: 14.5px;
    line-height: 1.65;
    white-space: pre-wrap;
  }

  .wy-ai-verse small {
    font-size: 11px;
    color: #4f635c;
  }
</style>
