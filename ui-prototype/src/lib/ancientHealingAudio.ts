export type WuyinKey = "gong" | "shang" | "jue" | "zhi" | "yu";
export type NatureKey = "none" | "rain" | "stream" | "wind" | "muyu";

export interface WuyinPrescription {
  key: WuyinKey;
  char: string;
  title: string;
  element: string;
  organ: string;
  effect: string;
  poetic: string;
  baseHz: number;
  scale: number[];
  binauralDiff: number;
  tempoMs: number;
  instrument: "guqin" | "xiao" | "guzheng" | "pipa" | "bowl";
  accentHex: string;
  guardianBeast: string;
  martialArt: string;
  immortalArt: string;
  liuzijue: string;
  acupointGuide: string;
  daoyiTip: string;
}

export interface NatureLayerSpec {
  key: NatureKey;
  label: string;
}

export interface MoodPulseSpec {
  id: string;
  label: string;
  tone: WuyinKey;
  nature: NatureKey;
}

export const NATURE_LAYERS: NatureLayerSpec[] = [
  { key: "none", label: "纯古乐" },
  { key: "rain", label: "夜雨竹檐" },
  { key: "stream", label: "山涧清泉" },
  { key: "wind", label: "松风竹海" },
  { key: "muyu", label: "古刹木鱼" },
];

export const MOOD_PULSES: MoodPulseSpec[] = [
  { id: "anxious", label: "焦虑紧绷", tone: "gong", nature: "rain" },
  { id: "irritable", label: "烦躁郁闷", tone: "shang", nature: "wind" },
  { id: "blocked", label: "压抑卡壳", tone: "jue", nature: "stream" },
  { id: "tired", label: "疲惫低落", tone: "zhi", nature: "muyu" },
  { id: "insomnia", label: "难眠多思", tone: "yu", nature: "rain" },
  { id: "taiji_qi", label: "太极行气", tone: "gong", nature: "wind" },
  { id: "jian_xin", label: "御剑明心", tone: "shang", nature: "stream" },
  { id: "shanhai_dream", label: "山海入定", tone: "yu", nature: "muyu" },
];

export const WUYIN_PRESCRIPTIONS: WuyinPrescription[] = [
  {
    key: "gong",
    char: "宫",
    title: "宫音 · 脾土安神",
    element: "土",
    organ: "脾",
    effect: "安神定心",
    poetic: "厚土载物，古琴泛音与颂钵共振，稳住纷乱思绪。",
    baseHz: 256.87,
    scale: [256.87, 288.33, 323.63, 384.87, 432.0, 513.74],
    binauralDiff: 8.0,
    tempoMs: 2600,
    instrument: "guqin",
    accentHex: "#c9a96a",
    guardianBeast: "中央麒麟",
    martialArt: "武当太极云手",
    immortalArt: "紫府固元诀",
    liuzijue: "呼（Hū）· 健脾培土",
    acupointGuide: "足三里 · 太白穴（顺时针轻揉中脘）",
    daoyiTip: "《黄庭经》云脾长一尺掩太仓，思虑过劳宜以宫音合「呼」字吐纳固中焦。",
  },
  {
    key: "shang",
    char: "商",
    title: "商音 · 肺金清虑",
    element: "金",
    organ: "肺",
    effect: "清虑通气",
    poetic: "金声玉振，编钟清韵伴洞箫微息，涤荡胸中郁烦。",
    baseHz: 288.33,
    scale: [288.33, 323.63, 384.87, 432.0, 513.74, 576.65],
    binauralDiff: 10.0,
    tempoMs: 2400,
    instrument: "xiao",
    accentHex: "#9db4ab",
    guardianBeast: "西极白虎",
    martialArt: "咏春寸劲破风",
    immortalArt: "太虚剑心诀",
    liuzijue: "呬（Sī）· 润肺清金",
    acupointGuide: "太渊 · 合谷穴（展肩扩胸宣降肺气）",
    daoyiTip: "道医重肺为华盖、朝百脉，秋燥悲忧时缓念「呬」字吐浊纳清。",
  },
  {
    key: "jue",
    char: "角",
    title: "角音 · 肝木舒郁",
    element: "木",
    organ: "肝",
    effect: "舒肝解郁",
    poetic: "春木生发，古筝揉弦如山泉松风，轻盈化解郁结。",
    baseHz: 323.63,
    scale: [323.63, 384.87, 432.0, 513.74, 576.65, 647.27],
    binauralDiff: 7.83,
    tempoMs: 2100,
    instrument: "guzheng",
    accentHex: "#3f6659",
    guardianBeast: "东海青龙",
    martialArt: "少林易筋行气",
    immortalArt: "青莲生发诀",
    liuzijue: "嘘（Xū）· 疏肝理木",
    acupointGuide: "太冲 · 期门穴（两手摩胁舒达少阳）",
    daoyiTip: "《千金方》载春宜嘘气以明目疏肝，怒郁卡壳时慢呼「嘘」字条达气机。",
  },
  {
    key: "zhi",
    char: "徵",
    title: "徵音 · 心火温煦",
    element: "火",
    organ: "心",
    effect: "温心提气",
    poetic: "暖阳融雪，丝弦温润起落，驱散倦意点亮心气。",
    baseHz: 384.87,
    scale: [384.87, 432.0, 513.74, 576.65, 647.27, 769.74],
    binauralDiff: 10.5,
    tempoMs: 1850,
    instrument: "pipa",
    accentHex: "#b64234",
    guardianBeast: "丹穴朱雀",
    martialArt: "形意五行炮拳",
    immortalArt: "南明离火诀",
    liuzijue: "呵（Hē）· 泻火养心",
    acupointGuide: "神门 · 内关穴（轻叩膻中安君火）",
    daoyiTip: "道医以心为君主之官、藏神之府，午间静坐合「呵」字调和心肾相交。",
  },
  {
    key: "yu",
    char: "羽",
    title: "羽音 · 肾水沉眠",
    element: "水",
    organ: "肾",
    effect: "深沉安眠",
    poetic: "静水深流，古琴散音合六赫兹微振，卸下全身紧绷。",
    baseHz: 216.0,
    scale: [216.0, 256.87, 288.33, 323.63, 384.87, 432.0],
    binauralDiff: 6.0,
    tempoMs: 3100,
    instrument: "bowl",
    accentHex: "#496973",
    guardianBeast: "北冥玄武",
    martialArt: "八卦游身掌",
    immortalArt: "玄冥归元诀",
    liuzijue: "吹（Chuī）· 固肾藏水",
    acupointGuide: "涌泉 · 太溪穴（搓热掌心温敷命门）",
    daoyiTip: "《抱朴子》言上药三品神与气精，夜深轻吐「吹」字引火归元、藏精安眠。",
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
  masterOut: GainNode | null;
  analyser: AnalyserNode | null;
  dry: GainNode | null;
  reverbIn: GainNode | null;
  droneNodes: AudioNode[];
  natureNodes: AudioNode[];
  natureTimer: ReturnType<typeof setInterval> | null;
  timer: ReturnType<typeof setInterval> | null;
  sleepTimeout: ReturnType<typeof setTimeout> | null;
  playing: boolean;
  activeKey: WuyinKey;
  natureKey: NatureKey;
  volume: number;
  phraseStep: number;
}

const state: EngineState = {
  ctx: null,
  masterOut: null,
  analyser: null,
  dry: null,
  reverbIn: null,
  droneNodes: [],
  natureNodes: [],
  natureTimer: null,
  timer: null,
  sleepTimeout: null,
  playing: false,
  activeKey: "gong",
  natureKey: "rain",
  volume: 0.72,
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

function ensureCtx(): { ctx: AudioContext; dry: GainNode; reverbIn: GainNode; masterOut: GainNode } | null {
  try {
    if (!state.ctx) {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const masterOut = ctx.createGain();
      masterOut.gain.value = 0.42 * state.volume;
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.84;
      masterOut.connect(analyser);
      analyser.connect(ctx.destination);
      state.analyser = analyser;
      const bus = buildWarmHallBus(ctx, masterOut);
      state.ctx = ctx;
      state.masterOut = masterOut;
      state.dry = bus.dry;
      state.reverbIn = bus.reverbIn;
    }
    if (state.ctx.state === "suspended") {
      void state.ctx.resume();
    }
    return state.ctx && state.dry && state.reverbIn && state.masterOut
      ? { ctx: state.ctx, dry: state.dry, reverbIn: state.reverbIn, masterOut: state.masterOut }
      : null;
  } catch {
    return null;
  }
}

function createPinkNoiseBuffer(ctx: AudioContext, seconds = 3): AudioBuffer {
  const sr = ctx.sampleRate;
  const buf = ctx.createBuffer(1, sr * seconds, sr);
  const out = buf.getChannelData(0);
  let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
  for (let i = 0; i < out.length; i++) {
    const white = Math.random() * 2 - 1;
    b0 = 0.99886 * b0 + white * 0.0555179;
    b1 = 0.99332 * b1 + white * 0.0750759;
    b2 = 0.96900 * b2 + white * 0.1538520;
    b3 = 0.86650 * b3 + white * 0.3104856;
    b4 = 0.55000 * b4 + white * 0.5329522;
    b5 = -0.7616 * b5 - white * 0.0168980;
    out[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.045;
    b6 = white * 0.115926;
  }
  return buf;
}

function scheduleMuyuTap(ctx: AudioContext, dry: AudioNode, wet: AudioNode, startTime: number): void {
  const osc = ctx.createOscillator();
  const body = ctx.createOscillator();
  const g = ctx.createGain();
  osc.type = "sine";
  body.type = "triangle";
  osc.frequency.setValueAtTime(640, startTime);
  osc.frequency.exponentialRampToValueAtTime(415, startTime + 0.08);
  body.frequency.setValueAtTime(210, startTime);
  body.frequency.exponentialRampToValueAtTime(165, startTime + 0.09);

  g.gain.setValueAtTime(0.0001, startTime);
  g.gain.linearRampToValueAtTime(0.11, startTime + 0.006);
  g.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.28);

  osc.connect(g);
  body.connect(g);
  g.connect(dry);
  g.connect(wet);
  osc.start(startTime);
  body.start(startTime);
  osc.stop(startTime + 0.32);
  body.stop(startTime + 0.32);
}

function stopNatureNodes(): void {
  if (state.natureTimer) {
    clearInterval(state.natureTimer);
    state.natureTimer = null;
  }
  state.natureNodes.forEach((n) => {
    try {
      if ("stop" in n && typeof (n as OscillatorNode).stop === "function") {
        (n as OscillatorNode).stop();
      }
      n.disconnect();
    } catch {
      // ignore
    }
  });
  state.natureNodes = [];
}

function startNatureNodes(ctx: AudioContext, dry: AudioNode, wet: AudioNode, nature: NatureKey): void {
  stopNatureNodes();
  if (nature === "none") return;

  if (nature === "muyu") {
    scheduleMuyuTap(ctx, dry, wet, ctx.currentTime + 0.05);
    state.natureTimer = setInterval(() => {
      if (!state.playing || !state.ctx || !state.dry || !state.reverbIn) return;
      scheduleMuyuTap(state.ctx, state.dry, state.reverbIn, state.ctx.currentTime + 0.02);
    }, 1000); // 60 BPM resting heart rate
    return;
  }

  const src = ctx.createBufferSource();
  src.buffer = createPinkNoiseBuffer(ctx, 3);
  src.loop = true;

  const filter = ctx.createBiquadFilter();
  const gain = ctx.createGain();
  const now = ctx.currentTime;

  if (nature === "rain") {
    filter.type = "lowpass";
    filter.frequency.value = 1150;
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(0.24, now + 1.2);
    src.connect(filter).connect(gain).connect(dry);
    src.start(now);
    state.natureNodes.push(src, filter, gain);
  } else if (nature === "stream") {
    filter.type = "bandpass";
    filter.frequency.value = 780;
    filter.Q.value = 1.4;
    const lfo = ctx.createOscillator();
    const lfoG = ctx.createGain();
    lfo.frequency.value = 0.24;
    lfoG.gain.value = 260;
    lfo.connect(lfoG).connect(filter.frequency);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(0.32, now + 1.2);
    src.connect(filter).connect(gain).connect(dry);
    src.start(now);
    lfo.start(now);
    state.natureNodes.push(src, filter, gain, lfo, lfoG);
  } else if (nature === "wind") {
    filter.type = "bandpass";
    filter.frequency.value = 460;
    filter.Q.value = 2.6;
    const lfo = ctx.createOscillator();
    const lfoG = ctx.createGain();
    lfo.frequency.value = 0.12;
    lfoG.gain.value = 210;
    lfo.connect(lfoG).connect(filter.frequency);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(0.28, now + 1.4);
    src.connect(filter).connect(gain).connect(dry);
    src.start(now);
    lfo.start(now);
    state.natureNodes.push(src, filter, gain, lfo, lfoG);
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
      // ignore
    }
  });
  state.droneNodes = [];
}

function startDrones(ctx: AudioContext, dry: AudioNode, wet: AudioNode, rx: WuyinPrescription): void {
  stopDrones();
  const now = ctx.currentTime;
  const droneFreq = rx.baseHz / 2;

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
    scheduleSingingBowl(env.ctx, env.dry, env.reverbIn, rx.baseHz, now, 0.14, 5.2);
  }
  if (rx.instrument === "xiao" && state.phraseStep % 2 === 1) {
    scheduleXiaoBreath(env.ctx, env.dry, env.reverbIn, freq, now, 0.095, 3.4);
  } else {
    const slide = rx.instrument === "guzheng" || rx.instrument === "guqin" ? 0.978 : 1.0;
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, freq, now, 0.19, slide, 3.3);
    if (state.phraseStep % 3 === 2) {
      const graceFreq = rx.scale[(noteIdx + 2) % rx.scale.length];
      scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, graceFreq, now + 0.52, 0.11, 0.992, 2.6);
    }
  }
  state.phraseStep += 1;
}

export function startWuyinBgm(key: WuyinKey = state.activeKey, nature: NatureKey = state.natureKey): void {
  const env = ensureCtx();
  if (!env) return;
  state.activeKey = key;
  state.natureKey = nature;
  state.playing = true;
  state.phraseStep = 0;
  if (state.timer) clearInterval(state.timer);

  env.masterOut.gain.cancelScheduledValues(env.ctx.currentTime);
  env.masterOut.gain.setTargetAtTime(0.42 * state.volume, env.ctx.currentTime, 0.15);

  const rx = getPrescription(key);
  startDrones(env.ctx, env.dry, env.reverbIn, rx);
  startNatureNodes(env.ctx, env.dry, env.reverbIn, nature);
  triggerHealingPhrase();
  state.timer = setInterval(triggerHealingPhrase, rx.tempoMs);
  notifyListeners();
}

export function switchWuyinBgm(key: WuyinKey): void {
  state.activeKey = key;
  if (state.playing) {
    startWuyinBgm(key, state.natureKey);
  } else {
    const env = ensureCtx();
    if (!env) return;
    const rx = getPrescription(key);
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.baseHz, env.ctx.currentTime + 0.01, 0.2, 0.985, 2.8);
  }
}

export function setNatureLayer(nature: NatureKey): void {
  state.natureKey = nature;
  notifyListeners();
  if (state.playing) {
    const env = ensureCtx();
    if (env) startNatureNodes(env.ctx, env.dry, env.reverbIn, nature);
  }
}

export function getNatureLayer(): NatureKey {
  return state.natureKey;
}

export function setWuyinVolume(vol01: number): void {
  state.volume = Math.max(0.05, Math.min(1, vol01));
  if (state.ctx && state.masterOut) {
    state.masterOut.gain.setTargetAtTime(0.42 * state.volume, state.ctx.currentTime, 0.08);
  }
}

export function setWuyinSleepTimer(minutes: number, onAutoStop?: () => void): void {
  if (state.sleepTimeout) {
    clearTimeout(state.sleepTimeout);
    state.sleepTimeout = null;
  }
  if (minutes <= 0) return;
  const ms = minutes * 60_000;
  state.sleepTimeout = setTimeout(() => {
    if (state.ctx && state.masterOut && state.playing) {
      const now = state.ctx.currentTime;
      state.masterOut.gain.linearRampToValueAtTime(0.0001, now + 4.0);
      setTimeout(() => {
        stopWuyinBgm();
        onAutoStop?.();
      }, 4100);
    } else {
      stopWuyinBgm();
      onAutoStop?.();
    }
  }, ms);
}

export function stopWuyinBgm(): void {
  state.playing = false;
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
  if (state.sleepTimeout) {
    clearTimeout(state.sleepTimeout);
    state.sleepTimeout = null;
  }
  stopDrones();
  stopNatureNodes();
  notifyListeners();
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
  scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, freq, env.ctx.currentTime + 0.01, vol, 0.982, 3.2);
}

export function strikeSingingBowl(baseFreq?: number, vol = 0.22): void {
  const env = ensureCtx();
  if (!env) return;
  const rx = getPrescription(state.activeKey);
  scheduleSingingBowl(env.ctx, env.dry, env.reverbIn, baseFreq ?? rx.baseHz, env.ctx.currentTime + 0.01, vol, 5.6);
}

export function playHealingSfx(kind: "tap" | "click" | "realm" | "jade" | "bowl" | "complete"): void {
  const env = ensureCtx();
  if (!env) return;
  const now = env.ctx.currentTime + 0.01;
  const rx = getPrescription(state.activeKey);
  if (kind === "tap" || kind === "click") {
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[2], now, 0.12, 0.99, 1.4);
  } else if (kind === "realm" || kind === "jade") {
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[0], now, 0.14, 0.985, 1.9);
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[3], now + 0.12, 0.11, 0.99, 2.0);
  } else if (kind === "bowl") {
    scheduleSingingBowl(env.ctx, env.dry, env.reverbIn, rx.baseHz, now, 0.18, 4.5);
  } else {
    scheduleSingingBowl(env.ctx, env.dry, env.reverbIn, rx.baseHz, now, 0.14, 3.8);
    scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[4], now + 0.2, 0.15, 0.99, 2.4);
  }
}

export function playMeridianResonance(key: WuyinKey): void {
  const env = ensureCtx();
  if (!env) return;
  const now = env.ctx.currentTime + 0.01;
  const rx = getPrescription(key);
  scheduleSingingBowl(env.ctx, env.dry, env.reverbIn, rx.baseHz, now, 0.15, 4.0);
  scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[0], now + 0.04, 0.13, 0.988, 2.2);
  scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[2], now + 0.22, 0.12, 0.99, 2.0);
  scheduleGuqinNote(env.ctx, env.dry, env.reverbIn, rx.scale[4], now + 0.42, 0.13, 0.99, 2.4);
  scheduleXiaoBreath(env.ctx, env.dry, env.reverbIn, rx.scale[3], now + 0.26, 0.07, 2.1);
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

  scheduleSingingBowl(audioCtx, bus.dry, bus.reverbIn, rx.baseHz, now + 0.1, 0.22, 5.2);
  scheduleSingingBowl(audioCtx, bus.dry, bus.reverbIn, rx.scale[3], now + 4.1, 0.16, 4.0);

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


export interface ShichenPrescription {
  shichen: string;
  organ: string;
  meridian: string;
  daoyiRegimen: string;
  tip: string;
  tone: WuyinKey;
  nature: NatureKey;
}

export function getCurrentShichenPrescription(date = new Date()): ShichenPrescription {
  const h = date.getHours();
  if (h >= 23 || h < 1) return { shichen: "子时", organ: "养胆安眠", meridian: "足少阳胆经", daoyiRegimen: "一阳初生，宜静卧养胆气、忌熬夜耗精", tip: "夜深藏精，羽音沉眠", tone: "yu", nature: "rain" };
  if (h < 3) return { shichen: "丑时", organ: "养肝舒气", meridian: "足厥阴肝经", daoyiRegimen: "人卧血归于肝，深眠以推陈出新", tip: "深睡养血，羽音静流", tone: "yu", nature: "rain" };
  if (h < 5) return { shichen: "寅时", organ: "润肺清气", meridian: "手太阴肺经", daoyiRegimen: "肺朝百脉，气血始布周身，宜安睡保暖", tip: "寅时初醒，商音清虑", tone: "shang", nature: "wind" };
  if (h < 7) return { shichen: "卯时", organ: "舒木生发", meridian: "手阳明大肠经", daoyiRegimen: "晨起叩齿咽津、饮温水以通腑气", tip: "晨光初起，角音醒神", tone: "jue", nature: "stream" };
  if (h < 9) return { shichen: "辰时", organ: "健脾稳心", meridian: "足阳明胃经", daoyiRegimen: "阳气渐旺，宜温热早餐、细嚼培中气", tip: "辰时启程，宫音定神", tone: "gong", nature: "wind" };
  if (h < 11) return { shichen: "巳时", organ: "运脾专注", meridian: "足太阴脾经", daoyiRegimen: "脾主运化清阳，乃日间思虑创作黄金时", tip: "专注成事，宫音聚气", tone: "gong", nature: "none" };
  if (h < 13) return { shichen: "午时", organ: "养心小憩", meridian: "手少阴心经", daoyiRegimen: "心肾相交之刻，闭目养神一刻钟胜服参", tip: "午间温煦，徵音舒心", tone: "zhi", nature: "muyu" };
  if (h < 15) return { shichen: "未时", organ: "温心提气", meridian: "手太阳小肠经", daoyiRegimen: "分清泌浊，宜小口饮温茶助水谷精微输布", tip: "午后提振，徵音暖韵", tone: "zhi", nature: "stream" };
  if (h < 17) return { shichen: "申时", organ: "清虑高效", meridian: "足太阳膀胱经", daoyiRegimen: "津液上承入脑，宜舒展背脊通督脉", tip: "申时清透，商音通气", tone: "shang", nature: "wind" };
  if (h < 19) return { shichen: "酉时", organ: "滋肾归宁", meridian: "足少阴肾经", daoyiRegimen: "肾藏五脏之精，宜轻食缓步、忌剧烈耗气", tip: "日落归静，羽音收心", tone: "yu", nature: "muyu" };
  if (h < 21) return { shichen: "戌时", organ: "护心安神", meridian: "手厥阴心包经", daoyiRegimen: "代心受邪之经当令，宜静坐听琴卸烦虑", tip: "晚间卸压，宫音安神", tone: "gong", nature: "rain" };
  return { shichen: "亥时", organ: "三焦入眠", meridian: "手少阳三焦经", daoyiRegimen: "百脉通于三焦，亥时入寝则百脉休养生息", tip: "亥时息念，羽音助眠", tone: "yu", nature: "rain" };
}

export function readWuyinWaveform(target: Float32Array<ArrayBuffer>): number {
  if (!state.analyser) {
    target.fill(0);
    return 0;
  }
  state.analyser.getFloatTimeDomainData(target);
  let sum = 0;
  for (let i = 0; i < target.length; i++) {
    sum += target[i] * target[i];
  }
  return Math.min(1, Math.sqrt(sum / target.length) * 4.5);
}

function encodeWavFromAudioBuffer(buffer: AudioBuffer): Blob {
  const numCh = buffer.numberOfChannels;
  const sr = buffer.sampleRate;
  const len = buffer.length;
  const bytesPerSample = 2;
  const dataSize = len * numCh * bytesPerSample;
  const ab = new ArrayBuffer(44 + dataSize);
  const view = new DataView(ab);

  const writeStr = (off: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i));
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, numCh, true);
  view.setUint32(24, sr, true);
  view.setUint32(28, sr * numCh * bytesPerSample, true);
  view.setUint16(32, numCh * bytesPerSample, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, dataSize, true);

  const channels: Float32Array[] = [];
  for (let c = 0; c < numCh; c++) channels.push(buffer.getChannelData(c));

  let offset = 44;
  for (let i = 0; i < len; i++) {
    for (let c = 0; c < numCh; c++) {
      const s = Math.max(-1, Math.min(1, channels[c][i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
  }
  return new Blob([ab], { type: "audio/wav" });
}

export async function renderWuyinWavBlob(key: WuyinKey, durationSec = 15.0): Promise<Blob> {
  const sr = 44100;
  const offline = new OfflineAudioContext(2, Math.floor(sr * durationSec), sr);
  const rx = getPrescription(key);
  const master = offline.createGain();
  master.gain.setValueAtTime(0.45, 0);
  master.connect(offline.destination);
  const bus = buildWarmHallBus(offline as unknown as AudioContext, master);

  // Stereo binaural calm bed
  const leftOsc = offline.createOscillator();
  const rightOsc = offline.createOscillator();
  const leftPan = offline.createStereoPanner();
  const rightPan = offline.createStereoPanner();
  const bedGain = offline.createGain();
  leftOsc.type = "sine";
  rightOsc.type = "sine";
  leftOsc.frequency.setValueAtTime(rx.baseHz / 2, 0);
  rightOsc.frequency.setValueAtTime(rx.baseHz / 2 + rx.binauralDiff * 0.5, 0);
  leftPan.pan.value = -0.65;
  rightPan.pan.value = 0.65;
  bedGain.gain.setValueAtTime(0.0001, 0);
  bedGain.gain.linearRampToValueAtTime(0.11, 1.2);
  bedGain.gain.linearRampToValueAtTime(0.09, durationSec - 1.8);
  bedGain.gain.exponentialRampToValueAtTime(0.0001, durationSec);
  leftOsc.connect(leftPan).connect(bedGain);
  rightOsc.connect(rightPan).connect(bedGain);
  bedGain.connect(bus.dry);
  leftOsc.start(0);
  rightOsc.start(0);
  leftOsc.stop(durationSec);
  rightOsc.stop(durationSec);

  // Singing bowl anchors
  scheduleSingingBowl(offline as unknown as AudioContext, bus.dry, bus.reverbIn, rx.baseHz, 0.15, 0.24, 5.8);
  scheduleSingingBowl(offline as unknown as AudioContext, bus.dry, bus.reverbIn, rx.scale[3], 5.6, 0.18, 5.2);
  scheduleSingingBowl(offline as unknown as AudioContext, bus.dry, bus.reverbIn, rx.baseHz, 10.4, 0.2, 4.4);

  // Evolving 15-second Guqin + Xiao healing phrases
  const seq = [0, 2, 4, 3, 5, 4, 2, 1, 0, 2, 3, 4, 2, 0];
  seq.forEach((idx, i) => {
    const st = 0.55 + i * 0.96;
    if (st >= durationSec - 0.8) return;
    const f = rx.scale[idx % rx.scale.length];
    scheduleGuqinNote(offline as unknown as AudioContext, bus.dry, bus.reverbIn, f, st, 0.22, 0.982, 3.0);
    if (i % 4 === 2) {
      scheduleXiaoBreath(offline as unknown as AudioContext, bus.dry, bus.reverbIn, f, st + 0.18, 0.1, 2.8);
    }
  });

  const rendered = await offline.startRendering();
  return encodeWavFromAudioBuffer(rendered);
}

type WuyinListener = (snap: { playing: boolean; activeKey: WuyinKey; natureKey: NatureKey }) => void;
const listeners = new Set<WuyinListener>();

function notifyListeners(): void {
  const snap = { playing: state.playing, activeKey: state.activeKey, natureKey: state.natureKey };
  listeners.forEach((fn) => {
    try { fn(snap); } catch {}
  });
}

export function subscribeWuyinState(fn: WuyinListener): () => void {
  listeners.add(fn);
  fn({ playing: state.playing, activeKey: state.activeKey, natureKey: state.natureKey });
  return () => {
    listeners.delete(fn);
  };
}
