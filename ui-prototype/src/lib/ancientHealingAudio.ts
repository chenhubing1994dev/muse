export type WuyinKey = "gong" | "shang" | "jue" | "zhi" | "yu";

export interface WuyinPrescription {
  key: WuyinKey;
  char: string;
  title: string;
  element: string;
  organ: string;
  effect: string;       // <= 4 chars
  poetic: string;
  baseHz: number;       // 432Hz-referenced fundamental
  scale: number[];      // pentatonic frequencies
  binauralDiff: number; // Hz difference for subtle alpha/theta calm (0 if off)
  tempoMs: number;
  instrument: "guqin" | "xiao" | "guzheng" | "pipa" | "bowl";
  accentHex: string;
}

// 432Hz-referenced classical Chinese Five-Tone Sonic Medicine (《黄帝内经》五音疗疾)
export const WUYIN_PRESCRIPTIONS: WuyinPrescription[] = [
  {
    key: "gong",
    char: "宫",
    title: "宫音 · 脾土安神",
    element: "土",
    organ: "脾",
    effect: "安神定心",
    poetic: "厚土载物，古琴泛音与颂钵共振，稳住纷乱思绪。",
    baseHz: 256.87, // C4 @ A4=432Hz
    scale: [256.87, 288.33, 323.63, 384.87, 432.0, 513.74],
    binauralDiff: 8.0, // Alpha calm
    tempoMs: 2600,
    instrument: "guqin",
    accentHex: "#c9a96a",
  },
  {
    key: "shang",
    char: "商",
    title: "商音 · 肺金清虑",
    element: "金",
    organ: "肺",
    effect: "清虑通气",
    poetic: "金声玉振，编钟清韵伴洞箫微息，涤荡胸中郁烦。",
    baseHz: 288.33, // D4 @ 432Hz
    scale: [288.33, 323.63, 384.87, 432.0, 513.74, 576.65],
    binauralDiff: 10.0, // Clear Alpha
    tempoMs: 2400,
    instrument: "xiao",
    accentHex: "#9db4ab",
  },
  {
    key: "jue",
    char: "角",
    title: "角音 · 肝木舒郁",
    element: "木",
    organ: "肝",
    effect: "舒肝解郁",
    poetic: "春木生发，古筝揉弦如山泉松风，轻盈化解郁结。",
    baseHz: 323.63, // E4 @ 432Hz
    scale: [323.63, 384.87, 432.0, 513.74, 576.65, 647.27],
    binauralDiff: 7.83, // Schumann grounding
    tempoMs: 2100,
    instrument: "guzheng",
    accentHex: "#3f6659",
  },
  {
    key: "zhi",
    char: "徵",
    title: "徵音 · 心火温煦",
    element: "火",
    organ: "心",
    effect: "温心提气",
    poetic: "暖阳融雪，丝弦温润起落，驱散倦意点亮心气。",
    baseHz: 384.87, // G4 @ 432Hz
    scale: [384.87, 432.0, 513.74, 576.65, 647.27, 769.74],
    binauralDiff: 10.5, // Uplifting Alpha
    tempoMs: 1850,
    instrument: "pipa",
    accentHex: "#b64234",
  },
  {
    key: "yu",
    char: "羽",
    title: "羽音 · 肾水沉眠",
    element: "水",
    organ: "肾",
    effect: "深沉安眠",
    poetic: "静水深流，古琴散音合六赫兹微振，卸下全身紧绷。",
    baseHz: 216.0, // A3 @ 432Hz
    scale: [216.0, 256.87, 288.33, 323.63, 384.87, 432.0],
    binauralDiff: 6.0, // Deep Theta rest
    tempoMs: 3100,
    instrument: "bowl",
    accentHex: "#496973",
  },
];

export const SEVEN_STRINGS = [
  { name: "宫", note: "C4", hz: 256.87 },
  { name: "商", note: "D4", hz: 288.33 },
  { name: "角", note: "E4", hz: 323.63 },
  { name: "徵", note: "G4", hz: 384.87 },
  { name: "羽", note: "A4", hz: 432.0 },
  { name: "少宫", note: "C5", hz: 513.74 },
  { name: "少商", note: "D5", hz: 576.65 },
];

interface EngineState {
  ctx: AudioContext | null;
  master: GainNode | null;
  reverbIn: GainNode | null;
  droneNodes: AudioNode[];
  timer: ReturnType<typeof setInterval> | null;
  playing: boolean;
  activeKey: WuyinKey;
  phraseStep: number;
}

const state: EngineState = {
  ctx: null,
  master: null,
  reverbIn: null,
  droneNodes: [],
  timer: null,
  playing: false,
  activeKey: "gong",
  phraseStep: 0,
};

function getPrescription(key: WuyinKey): WuyinPrescription {
  return WUYIN_PRESCRIPTIONS.find((p) => p.key === key) ?? WUYIN_PRESCRIPTIONS[0];
}

function buildWarmHallBus(ctx: AudioContext, dest: AudioNode): { dry: GainNode; reverbIn: GainNode } {
  const dry = ctx.createGain();
  dry.gain.value = 0.85;
  dry.connect(dest);

  const reverbIn = ctx.createGain();
  reverbIn.gain.value = 0.42;

  // Dual damped delay feedback network for serene wooden-courtyard decay
  const d1 = ctx.createDelay(1.0);
  const d2 = ctx.createDelay(1.0);
  d1.delayTime.value = 0.29;
  d2.delayTime.value = 0.43;

  const fb1 = ctx.createGain();
  const fb2 = ctx.createGain();
  fb1.gain.value = 0.36;
  fb2.gain.value = 0.32;

  const lp = ctx.createBiquadFilter();
  lp.type = "lowpass";
  lp.frequency.value = 2100;

  reverbIn.connect(lp);
  lp.connect(d1);
  lp.connect(d2);
  d1.connect(fb1).connect(d2);
  d2.connect(fb2).connect(d1);
  d1.connect(dest);
  d2.connect(dest);

  return { dry, reverbIn };
}

function ensureCtx(): { ctx: AudioContext; master: GainNode; reverbIn: GainNode } | null {
  try {
    if (!state.ctx) {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const master = ctx.createGain();
      master.gain.value = 0.32;
      master.connect(ctx.destination);
      const bus = buildWarmHallBus(ctx, master);
      state.ctx = ctx;
      state.master = bus.dry;
      state.reverbIn = bus.reverbIn;
    }
    if (state.ctx.state === "suspended") {
      void state.ctx.resume();
    }
    return state.ctx && state.master && state.reverbIn
      ? { ctx: state.ctx, master: state.master, reverbIn: state.reverbIn }
      : null;
  } catch {
    return null;
  }
}

function scheduleGuqinNote(
  ctx: AudioContext,
  dry: AudioNode,
  wet: AudioNode,
  freq: number,
  startTime: number,
  vol = 0.22,
  slideRatio = 0.985,
  dur = 3.2
): void {
  const lp = ctx.createBiquadFilter();
  lp.type = "lowpass";
  lp.frequency.setValueAtTime(Math.min(3400, freq * 5.2), startTime);
  lp.frequency.exponentialRampToValueAtTime(Math.max(420, freq * 1.4), startTime + dur * 0.75);

  const env = ctx.createGain();
  env.gain.setValueAtTime(0.0001, startTime);
  env.gain.linearRampToValueAtTime(vol, startTime + 0.018);
  env.gain.exponentialRampToValueAtTime(vol * 0.35, startTime + 0.45);
  env.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);

  // Silk string body (triangle + warm sine fundamental + gentle octave harmonic)
  const osc1 = ctx.createOscillator();
  osc1.type = "triangle";
  osc1.frequency.setValueAtTime(freq * slideRatio, startTime);
  osc1.frequency.exponentialRampToValueAtTime(freq, startTime + 0.14);

  const osc2 = ctx.createOscillator();
  osc2.type = "sine";
  osc2.frequency.setValueAtTime(freq * 1.0015, startTime);

  const harm = ctx.createOscillator();
  const harmG = ctx.createGain();
  harm.type = "sine";
  harm.frequency.setValueAtTime(freq * 2.0, startTime);
  harmG.gain.setValueAtTime(vol * 0.38, startTime);
  harmG.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.55);

  osc1.connect(lp);
  osc2.connect(lp);
  harm.connect(harmG).connect(lp);
  lp.connect(env);
  env.connect(dry);
  env.connect(wet);

  osc1.start(startTime);
  osc2.start(startTime);
  harm.start(startTime);
  osc1.stop(startTime + dur + 0.05);
  osc2.stop(startTime + dur + 0.05);
  harm.stop(startTime + 0.65);
}

function scheduleSingingBowl(
  ctx: AudioContext,
  dry: AudioNode,
  wet: AudioNode,
  baseFreq: number,
  startTime: number,
  vol = 0.18,
  dur = 5.4
): void {
  const partials = [
    { mult: 1.0, gain: 1.0, decay: dur },
    { mult: 2.756, gain: 0.34, decay: dur * 0.72 },
    { mult: 5.404, gain: 0.11, decay: dur * 0.45 },
  ];
  partials.forEach((p) => {
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(baseFreq * p.mult, startTime);
    g.gain.setValueAtTime(0.0001, startTime);
    g.gain.linearRampToValueAtTime(vol * p.gain, startTime + 0.16);
    g.gain.exponentialRampToValueAtTime(0.0001, startTime + p.decay);
    osc.connect(g);
    g.connect(dry);
    g.connect(wet);
    osc.start(startTime);
    osc.stop(startTime + p.decay + 0.06);
  });
}

function scheduleXiaoBreath(
  ctx: AudioContext,
  dry: AudioNode,
  wet: AudioNode,
  freq: number,
  startTime: number,
  vol = 0.11,
  dur = 3.6
): void {
  const osc = ctx.createOscillator();
  const lfo = ctx.createOscillator();
  const lfoG = ctx.createGain();
  const env = ctx.createGain();

  osc.type = "sine";
  osc.frequency.setValueAtTime(freq, startTime);
  lfo.type = "sine";
  lfo.frequency.value = 4.6;
  lfoG.gain.value = freq * 0.008;
  lfo.connect(lfoG).connect(osc.frequency);

  env.gain.setValueAtTime(0.0001, startTime);
  env.gain.linearRampToValueAtTime(vol, startTime + 0.75);
  env.gain.linearRampToValueAtTime(vol * 0.72, startTime + dur - 0.9);
  env.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);

  osc.connect(env);
  env.connect(dry);
  env.connect(wet);

  osc.start(startTime);
  lfo.start(startTime);
  osc.stop(startTime + dur + 0.05);
  lfo.stop(startTime + dur + 0.05);
}

function stopDrones(): void {
  state.droneNodes.forEach((n) => {
    try {
      if ("stop" in n && typeof (n as OscillatorNode).stop === "function") {
        (n as OscillatorNode).stop();
      }
      n.disconnect();
    } catch {
      // ignore already stopped
    }
  });
  state.droneNodes = [];
}

function startDrones(ctx: AudioContext, dry: AudioNode, wet: AudioNode, rx: WuyinPrescription): void {
  stopDrones();
  const now = ctx.currentTime;
  const droneFreq = rx.baseHz / 2;

  // Warm stereo binaural healing bed
  const leftOsc = ctx.createOscillator();
  const rightOsc = ctx.createOscillator();
  const leftPan = ctx.createStereoPanner();
  const rightPan = ctx.createStereoPanner();
  const bedGain = ctx.createGain();

  leftOsc.type = "sine";
  rightOsc.type = "sine";
  leftOsc.frequency.setValueAtTime(droneFreq, now);
  rightOsc.frequency.setValueAtTime(droneFreq + rx.binauralDiff * 0.5, now);
  leftPan.pan.value = -0.65;
  rightPan.pan.value = 0.65;

  bedGain.gain.setValueAtTime(0.0001, now);
  bedGain.gain.linearRampToValueAtTime(0.065, now + 1.8);

  leftOsc.connect(leftPan).connect(bedGain);
  rightOsc.connect(rightPan).connect(bedGain);
  bedGain.connect(dry);
  bedGain.connect(wet);

  leftOsc.start(now);
  rightOsc.start(now);
  state.droneNodes.push(leftOsc, rightOsc, leftPan, rightPan, bedGain);
}

const PENTATONIC_MOTIFS = [
  [0, 2, 4, 3],
  [2, 3, 5, 4],
  [4, 2, 1, 0],
  [1, 3, 4, 2],
];

function triggerHealingPhrase(): void {
  if (!state.playing) return;
  const env = ensureCtx();
  if (!env) return;
  const rx = getPrescription(state.activeKey);
  const now = env.ctx.currentTime + 0.03;
  const motif = PENTATONIC_MOTIFS[state.phraseStep % PENTATONIC_MOTIFS.length];
  const noteIdx = motif[Math.floor(state.phraseStep / 4) % motif.length];
  const freq = rx.scale[noteIdx % rx.scale.length];

  if (state.phraseStep % 4 === 0) {
    scheduleSingingBowl(env.ctx, env.master, env.reverbIn, rx.baseHz, now, 0.14, 5.2);
  }
  if (rx.instrument === "xiao" && state.phraseStep % 2 === 1) {
    scheduleXiaoBreath(env.ctx, env.master, env.reverbIn, freq, now, 0.095, 3.4);
  } else {
    const slide = rx.instrument === "guzheng" || rx.instrument === "guqin" ? 0.978 : 1.0;
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, freq, now, 0.19, slide, 3.3);
    if (state.phraseStep % 3 === 2) {
      const graceFreq = rx.scale[(noteIdx + 2) % rx.scale.length];
      scheduleGuqinNote(env.ctx, env.master, env.reverbIn, graceFreq, now + 0.52, 0.11, 0.992, 2.6);
    }
  }
  state.phraseStep += 1;
}

export function startWuyinBgm(key: WuyinKey = state.activeKey): void {
  const env = ensureCtx();
  if (!env) return;
  state.activeKey = key;
  state.playing = true;
  state.phraseStep = 0;
  if (state.timer) clearInterval(state.timer);

  const rx = getPrescription(key);
  startDrones(env.ctx, env.master, env.reverbIn, rx);
  triggerHealingPhrase();
  state.timer = setInterval(triggerHealingPhrase, rx.tempoMs);
}

export function switchWuyinBgm(key: WuyinKey): void {
  state.activeKey = key;
  if (state.playing) {
    startWuyinBgm(key);
  } else {
    const env = ensureCtx();
    if (!env) return;
    const rx = getPrescription(key);
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, rx.baseHz, env.ctx.currentTime + 0.01, 0.2, 0.985, 2.8);
  }
}

export function stopWuyinBgm(): void {
  state.playing = false;
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
  stopDrones();
}

export function isWuyinPlaying(): boolean {
  return state.playing;
}

export function getActiveWuyinKey(): WuyinKey {
  return state.activeKey;
}

export function pluckGuqinString(freq: number, vol = 0.24): void {
  const env = ensureCtx();
  if (!env) return;
  scheduleGuqinNote(env.ctx, env.master, env.reverbIn, freq, env.ctx.currentTime + 0.01, vol, 0.982, 3.2);
}

export function strikeSingingBowl(baseFreq?: number, vol = 0.22): void {
  const env = ensureCtx();
  if (!env) return;
  const rx = getPrescription(state.activeKey);
  scheduleSingingBowl(env.ctx, env.master, env.reverbIn, baseFreq ?? rx.baseHz, env.ctx.currentTime + 0.01, vol, 5.6);
}

export function playHealingSfx(kind: "tap" | "realm" | "bowl" | "complete"): void {
  const env = ensureCtx();
  if (!env) return;
  const now = env.ctx.currentTime + 0.01;
  const rx = getPrescription(state.activeKey);
  if (kind === "tap") {
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, rx.scale[2], now, 0.12, 0.99, 1.4);
  } else if (kind === "realm") {
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, rx.scale[0], now, 0.14, 0.985, 1.9);
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, rx.scale[3], now + 0.12, 0.11, 0.99, 2.0);
  } else if (kind === "bowl") {
    scheduleSingingBowl(env.ctx, env.master, env.reverbIn, rx.baseHz, now, 0.18, 4.5);
  } else {
    scheduleSingingBowl(env.ctx, env.master, env.reverbIn, rx.baseHz, now, 0.14, 3.8);
    scheduleGuqinNote(env.ctx, env.master, env.reverbIn, rx.scale[4], now + 0.2, 0.15, 0.99, 2.4);
  }
}

export function renderWuyinCinemaAudio(
  audioCtx: AudioContext,
  dest: MediaStreamAudioDestinationNode,
  key: WuyinKey,
  durationSec = 8.0
): void {
  const rx = getPrescription(key);
  const now = audioCtx.currentTime;
  const master = audioCtx.createGain();
  master.gain.setValueAtTime(0.36, now);
  master.connect(dest);
  const bus = buildWarmHallBus(audioCtx, master);

  // Warm resonant drone
  const pad = audioCtx.createOscillator();
  const padG = audioCtx.createGain();
  pad.type = "sine";
  pad.frequency.setValueAtTime(rx.baseHz / 2, now);
  padG.gain.setValueAtTime(0.0001, now);
  padG.gain.linearRampToValueAtTime(0.14, now + 0.9);
  padG.gain.linearRampToValueAtTime(0.12, now + durationSec - 1.2);
  padG.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);
  pad.connect(padG).connect(bus.dry);
  pad.start(now);
  pad.stop(now + durationSec + 0.05);

  // Opening & mid singing bowls
  scheduleSingingBowl(audioCtx, bus.dry, bus.reverbIn, rx.baseHz, now + 0.1, 0.22, 5.2);
  scheduleSingingBowl(audioCtx, bus.dry, bus.reverbIn, rx.scale[3], now + 4.1, 0.16, 4.0);

  // Guqin & Xiao healing melody arc
  const steps = [0, 2, 4, 3, 5, 4, 2, 0];
  steps.forEach((idx, i) => {
    const st = now + 0.45 + i * 0.88;
    if (st >= now + durationSec - 0.5) return;
    const f = rx.scale[idx % rx.scale.length];
    scheduleGuqinNote(audioCtx, bus.dry, bus.reverbIn, f, st, 0.22, 0.982, 2.8);
    if (i === 2 || i === 5) {
      scheduleXiaoBreath(audioCtx, bus.dry, bus.reverbIn, f, st + 0.2, 0.1, 2.5);
    }
  });
}
