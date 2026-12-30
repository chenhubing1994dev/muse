<svelte:options runes={true} />

<script lang="ts">
  import { tick } from "svelte";
  import { xuanjiSpringMount } from "./xuanjiMotion";

  interface DealPrefill {
    seq?: number;
    sourceTitle?: string;
    theme?: ThemeId;
    template?: TemplateId;
    ratio?: RatioId;
    badge?: string;
    title?: string;
    subtitle?: string;
    points?: string;
    price?: string;
    contact?: string;
    brand?: string;
    seal?: string;
    qrCaption?: string;
  }

  let {
    open = false,
    prefill = null,
    onClose = () => {},
  }: {
    open: boolean;
    prefill?: DealPrefill | null;
    onClose: () => void;
  } = $props();

  type ThemeId = "obsidian" | "crimson" | "jade" | "paper";
  type TemplateId = "quote" | "promo" | "lead" | "daily";
  type RatioId = "3x4" | "9x16" | "1x1";
  type WatermarkMode = "clean" | "proof";

  interface DealState {
    theme: ThemeId;
    template: TemplateId;
    ratio: RatioId;
    badge: string;
    title: string;
    subtitle: string;
    points: string;
    price: string;
    contact: string;
    brand: string;
    seal: string;
    qrCaption: string;
    watermarkMode?: WatermarkMode;
    watermarkText?: string;
  }

  const DEFAULT_WATERMARK_MODE: WatermarkMode = "clean";
  const DEFAULT_WATERMARK_TEXT = "样稿预览 · 付尾款去水印";
  const STORAGE_KEY = "xuanji_deal_card_v2";
  const TPL_KEY = "xuanji_deal_saved_tpls_v1";

  interface SavedDealTpl {
    id: string;
    name: string;
    state: DealState;
  }

  function loadSavedTpls(): SavedDealTpl[] {
    try {
      const raw = localStorage.getItem(TPL_KEY);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) return arr.slice(0, 12);
      }
    } catch {}
    return [];
  }

  const RATIOS: Record<RatioId, { label: string; w: number; h: number }> = {
    "3x4": { label: "3:4 小红书", w: 1080, h: 1440 },
    "9x16": { label: "9:16 竖屏", w: 1080, h: 1920 },
    "1x1": { label: "1:1 方图", w: 1080, h: 1080 },
  };

  const THEMES: Record<ThemeId, { label: string; bg1: string; bg2: string; accent: string; accentSoft: string; ink: string; muted: string; border: string; pillText: string }> = {
    obsidian: { label: "黑金经典", bg1: "#0c1018", bg2: "#1a150c", accent: "#e2be6c", accentSoft: "rgba(226,190,108,0.15)", ink: "#f7efdc", muted: "#b7ab93", border: "rgba(226,190,108,0.48)", pillText: "#161209" },
    crimson: { label: "红金贺岁", bg1: "#2a0c0f", bg2: "#140709", accent: "#f0c975", accentSoft: "rgba(240,201,117,0.16)", ink: "#fff4de", muted: "#dec2a6", border: "rgba(240,201,117,0.52)", pillText: "#230a0c" },
    jade: { label: "翡翠清冷", bg1: "#091b18", bg2: "#0c1317", accent: "#6ee7b7", accentSoft: "rgba(110,231,183,0.14)", ink: "#ecfdf5", muted: "#9cc4b8", border: "rgba(110,231,183,0.42)", pillText: "#052019" },
    paper: { label: "暖纸人文", bg1: "#f7f1e5", bg2: "#ece2cf", accent: "#9e5c2c", accentSoft: "rgba(158,92,44,0.12)", ink: "#2b2118", muted: "#6c5c4c", border: "rgba(158,92,44,0.38)", pillText: "#fffaf2" },
  };

  const TEMPLATES: Array<{ id: TemplateId; label: string; defaultBadge: string; defaultSeal: string }> = [
    { id: "quote", label: "黑金报价", defaultBadge: "定制报价", defaultSeal: "璇玑" },
    { id: "promo", label: "限时活动", defaultBadge: "限时福利", defaultSeal: "特惠" },
    { id: "lead", label: "私域引流", defaultBadge: "加微领券", defaultSeal: "福利" },
    { id: "daily", label: "日签金句", defaultBadge: "今日灵感", defaultSeal: "日签" },
  ];

  const PRESETS: DealState[] = [
    { theme: "obsidian", template: "quote", ratio: "3x4", badge: "定制报价", seal: "璇玑", qrCaption: "扫码预约", title: "高端海报与短视频\n当天直出交付", subtitle: "不用等排期 · 改到满意为止", points: "3:4 爆款封面 + 九宫格切图\n粤语/普通话本地高清配音\n可直接发小红书、抖音与朋友圈", price: "¥99 起", contact: "微信：xuanji_studio", brand: "璇玑造物局" },
    { theme: "crimson", template: "promo", ratio: "3x4", badge: "开业特惠", seal: "开业", qrCaption: "扫码领券", title: "新店开业三日狂欢\n全场套餐立减", subtitle: "前 50 桌赠送招牌小菜一份", points: "双人招牌餐低至 5.8 折\n转发海报到朋友圈再减 20 元\n到店出示即可核销使用", price: "¥68 抢", contact: "地址/预约：门店主理人", brand: "风味小馆" },
    { theme: "jade", template: "lead", ratio: "3x4", badge: "私域福利", seal: "福利", qrCaption: "扫码领取", title: "免费领一份拿来即用\n行业避坑清单", subtitle: "真实踩坑总结 · 少走 90% 弯路", points: "高频成交话术 12 条\n报价防白嫖 3 条底线模板\n发朋友圈直接涨信任的排版法", price: "免费领", contact: "加微备注：清单", brand: "个人品牌手记" },
    { theme: "paper", template: "daily", ratio: "3x4", badge: "今日日签", seal: "日签", qrCaption: "扫码同行", title: "先把 60 分作品\n端到用户面前", subtitle: "完美主义最容易耽误赚钱", points: "每天完成一件小而完整的交付\n美感与可用永远排在复杂前面\n能直接看到、听到、存下来的才是成果", price: "2026", contact: "早安 · 保持松弛与锋芒", brand: "璇玑日签" },
    { theme: "obsidian", template: "promo", ratio: "3x4", badge: "美业预约", seal: "焕新", qrCaption: "扫码锁档", title: "节前焕肤美甲档期\n最后 8 个名额", subtitle: "老客带新客各享 50 元抵扣", points: "单人精致护理含全套卸护\n全程一对一不推销不办卡\n支持晚间 20:00 前加时预约", price: "¥128 起", contact: "预约微信：beauty_desk", brand: "星河美学" },
    { theme: "crimson", template: "quote", ratio: "3x4", badge: "知识付费", seal: "私教", qrCaption: "扫码咨询", title: "AI 实战陪跑营\n21 天跑通变现", subtitle: "零代码上手 · 交付可卖成品", points: "手把手搭建个人数字工具箱\n每周 2 次作品点评与改稿\n优秀学员直接对接接单渠道", price: "¥299/期", contact: "咨询备注：陪跑", brand: "独立造物社" },
    { theme: "jade", template: "promo", ratio: "3x4", badge: "健身私教", seal: "燃脂", qrCaption: "扫码体验", title: "28 天塑形体验课\n不满意全额退", subtitle: "科学减脂不节食 · 含体测报告", points: "一对一动作纠正与饮食拆解\n每周定制训练打卡清单\n前 10 名报名赠筋膜放松一次", price: "¥39.9", contact: "教练微信：fit_coach", brand: "曜石训练室" },
    { theme: "paper", template: "lead", ratio: "3x4", badge: "本地探店", seal: "推荐", qrCaption: "扫码拿券", title: "藏在老街里的\n宝藏手冲咖啡馆", subtitle: "安静好拍 · 适合办公一下午", points: "每日现烘耶加雪菲与招牌拿铁\n靠窗位配有电源与高速 Wi-Fi\n凭海报到店享第二杯半价", price: "¥22 起", contact: "营业 09:00 - 21:00", brand: "慢时光咖啡" },
    { theme: "obsidian", template: "quote", ratio: "1x1", badge: "设计接单", seal: "精选", qrCaption: "扫码发需求", title: "品牌主视觉与\n活动海报快出", subtitle: "24 小时初稿 · 源文件直交", points: "电商主图、详情页与活动页\n小红书封面套组与九宫格切图\n支持急单加急与按月包干", price: "¥199 起", contact: "微信：design_pro", brand: "曜金设计" },
    { theme: "crimson", template: "promo", ratio: "9x16", badge: "年终回馈", seal: "答谢", qrCaption: "扫码抢购", title: "老客户年度专属\n隐藏福利开放", subtitle: "仅限微信好友 · 售完即止", points: "全场精选好物享年度底价\n满 299 元顺丰包邮再送礼袋\n私信回复「福利」优先发货", price: "5 折起", contact: "主理人微信：vip_club", brand: "臻选百货" },
  ];

  function loadInitial(): DealState {
    try {
      const raw = localStorage.getItem(STORAGE_KEY) || localStorage.getItem("xuanji_deal_card_v1");
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.title === "string") {
          return { ...PRESETS[0], ...parsed };
        }
      }
    } catch {}
    return { ...PRESETS[0] };
  }

  let cardState = $state<DealState>((() => {
    const base = loadInitial();
    delete base.watermarkMode;
    delete base.watermarkText;
    return base;
  })());
  let presetIdx = $state(0);
  let toast = $state("");
  let toastTimer: ReturnType<typeof setTimeout> | null = null;
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let bgImage = $state<HTMLImageElement | null>(null);
  let bgName = $state("");
  let qrImage = $state<HTMLImageElement | null>(null);
  let qrName = $state("");
  let videoBusy = $state(false);
  let videoUrl = $state("");

  const PRESET_BGS = [
    { id: "gold_silk", label: "宣纸金箔", url: "/assets/xuanji_deal_gold_silk.jpg" },
    { id: "obsidian_lacquer", label: "黑金漆器", url: "/assets/xuanji_deal_obsidian_lacquer.jpg" },
  ] as const;

  function applyPresetBg(item: (typeof PRESET_BGS)[number]) {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      bgImage = img;
      bgName = item.label;
      showToast(`已套用底纹：${item.label}`);
    };
    img.src = item.url;
  }
  const initialFull = loadInitial();
  let savedTpls = $state<SavedDealTpl[]>(loadSavedTpls());
  let watermarkMode = $state<WatermarkMode>(
    initialFull.watermarkMode === "proof" ? "proof" : DEFAULT_WATERMARK_MODE
  );
  let watermarkText = $state<string>(
    typeof initialFull.watermarkText === "string" && initialFull.watermarkText.trim()
      ? initialFull.watermarkText
      : DEFAULT_WATERMARK_TEXT
  );
  let lastPrefillSeq = -1;

  $effect(() => {
    const p = prefill;
    if (!p) return;
    const seq = typeof p.seq === "number" ? p.seq : 0;
    if (seq === lastPrefillSeq) return;
    lastPrefillSeq = seq;
    const patch: Partial<DealState> = {};
    if (typeof p.title === "string" && p.title.trim()) patch.title = p.title.trim();
    if (typeof p.subtitle === "string" && p.subtitle.trim()) patch.subtitle = p.subtitle.trim();
    if (typeof p.points === "string" && p.points.trim()) patch.points = p.points.trim();
    if (typeof p.price === "string") patch.price = p.price.trim();
    if (typeof p.badge === "string" && p.badge.trim()) patch.badge = p.badge.trim();
    if (typeof p.seal === "string" && p.seal.trim()) patch.seal = p.seal.trim();
    if (typeof p.brand === "string" && p.brand.trim()) patch.brand = p.brand.trim();
    if (typeof p.contact === "string" && p.contact.trim()) patch.contact = p.contact.trim();
    if (typeof p.qrCaption === "string" && p.qrCaption.trim()) patch.qrCaption = p.qrCaption.trim();
    if (p.theme && p.theme in THEMES) patch.theme = p.theme;
    if (p.ratio && p.ratio in RATIOS) patch.ratio = p.ratio;
    if (p.template) patch.template = p.template;
    if (Object.keys(patch).length > 0) {
      cardState = { ...cardState, ...patch };
      persist();
      showToast(`已从「${p.sourceTitle || "工坊"}」预填内容`);
    }
  });

  const dims = $derived(RATIOS[cardState.ratio] ?? RATIOS["3x4"]);

  function showToast(msg: string) {
    toast = msg;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast = "";
      toastTimer = null;
    }, 2100);
  }

  function persist() {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ ...cardState, watermarkMode, watermarkText })
      );
    } catch {}
  }

  function wrapLines(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
    const out: string[] = [];
    for (const para of text.split("\n")) {
      const line = para.trim();
      if (!line) continue;
      let cur = "";
      for (const ch of line) {
        const next = cur + ch;
        if (ctx.measureText(next).width > maxWidth && cur) {
          out.push(cur);
          cur = ch;
        } else {
          cur = next;
        }
      }
      if (cur) out.push(cur);
    }
    return out;
  }

  function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawCard() {
    if (!canvasEl) return;
    const W = dims.w;
    const H = dims.h;
    if (canvasEl.width !== W) canvasEl.width = W;
    if (canvasEl.height !== H) canvasEl.height = H;
    const ctx = canvasEl.getContext("2d");
    if (!ctx) return;

    const th = THEMES[cardState.theme];
    const isSquare = cardState.ratio === "1x1";
    const isTall = cardState.ratio === "9x16";

    // Background gradient
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, th.bg1);
    grad.addColorStop(1, th.bg2);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // Optional uploaded image overlay
    if (bgImage) {
      ctx.save();
      ctx.globalAlpha = 0.30;
      const scale = Math.max(W / bgImage.width, H / bgImage.height);
      const dw = bgImage.width * scale;
      const dh = bgImage.height * scale;
      ctx.drawImage(bgImage, (W - dw) / 2, (H - dh) / 2, dw, dh);
      ctx.restore();
      const scrim = ctx.createLinearGradient(0, 0, 0, H);
      scrim.addColorStop(0, "rgba(0,0,0,0.48)");
      scrim.addColorStop(1, "rgba(0,0,0,0.74)");
      ctx.fillStyle = scrim;
      ctx.fillRect(0, 0, W, H);
    }

    // Astrolabe corner rings
    ctx.save();
    ctx.strokeStyle = th.border;
    ctx.lineWidth = 2;
    ctx.globalAlpha = 0.32;
    ctx.beginPath();
    ctx.arc(W - 90, 120, isTall ? 340 : 270, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(W - 90, 120, isTall ? 250 : 195, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(90, H - 140, 210, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Double gold border
    ctx.save();
    ctx.strokeStyle = th.border;
    ctx.lineWidth = 3;
    ctx.strokeRect(52, 52, W - 104, H - 104);
    ctx.lineWidth = 1;
    ctx.globalAlpha = 0.45;
    ctx.strokeRect(66, 66, W - 132, H - 132);
    ctx.restore();

    const padX = isSquare ? 96 : 108;
    const topY = isTall ? 150 : isSquare ? 104 : 124;

    // Badge pill
    ctx.font = "700 30px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    const badgeText = (cardState.badge || "精选").trim();
    const bw = Math.max(164, ctx.measureText(badgeText).width + 60);
    ctx.fillStyle = th.accent;
    roundRect(ctx, padX, topY, bw, 58, 29);
    ctx.fill();
    ctx.fillStyle = th.pillText;
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.fillText(badgeText, padX + bw / 2, topY + 30);

    // Brand top right
    ctx.textAlign = "right";
    ctx.fillStyle = th.muted;
    ctx.font = "600 28px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    ctx.fillText((cardState.brand || "璇玑").trim(), W - padX, topY + 30);

    // Headline
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillStyle = th.ink;
    const titleSize = isSquare ? 72 : isTall ? 92 : 84;
    const lineStep = isSquare ? 94 : isTall ? 120 : 108;
    ctx.font = `800 ${titleSize}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
    const titleLines = wrapLines(ctx, cardState.title || "输入主标题", W - padX * 2).slice(0, 3);
    let y = topY + (isTall ? 140 : isSquare ? 106 : 128);
    for (const line of titleLines) {
      ctx.fillText(line, padX, y);
      y += lineStep;
    }

    // Accent bar
    y += isSquare ? 12 : 18;
    ctx.fillStyle = th.accent;
    roundRect(ctx, padX, y, 120, 8, 4);
    ctx.fill();
    y += isSquare ? 28 : 40;

    // Subtitle
    ctx.fillStyle = th.accent;
    ctx.font = `600 ${isSquare ? 32 : 38}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
    const subLines = wrapLines(ctx, cardState.subtitle || "", W - padX * 2).slice(0, 2);
    for (const line of subLines) {
      ctx.fillText(line, padX, y);
      y += isSquare ? 46 : 54;
    }

    // Points panel
    const pts = cardState.points
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, isSquare ? 3 : 4);
    if (pts.length > 0) {
      const rowH = isSquare ? 68 : isTall ? 96 : 84;
      const panelTop = Math.max(y + (isSquare ? 24 : 44), isTall ? 880 : isSquare ? 530 : 700);
      const panelH = pts.length * rowH + (isSquare ? 46 : 64);
      ctx.fillStyle = th.accentSoft;
      ctx.strokeStyle = th.border;
      ctx.lineWidth = 2;
      roundRect(ctx, padX, panelTop, W - padX * 2, panelH, 24);
      ctx.fill();
      ctx.stroke();

      let py = panelTop + (isSquare ? 30 : 40);
      ctx.font = `600 ${isSquare ? 30 : 34}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
      for (const pt of pts) {
        ctx.fillStyle = th.accent;
        ctx.beginPath();
        ctx.arc(padX + 42, py + 20, 7, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = th.ink;
        const maxChars = isSquare ? 20 : 22;
        const clipped = pt.length > maxChars ? pt.slice(0, maxChars) + "…" : pt;
        ctx.fillText(clipped, padX + 70, py);
        py += rowH;
      }
    }

    // Bottom price & contact
    const footBottom = isSquare ? H - 104 : H - 122;
    ctx.textAlign = "left";
    ctx.textBaseline = "bottom";
    ctx.fillStyle = th.accent;
    ctx.font = `800 ${isSquare ? 72 : 86}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
    ctx.fillText((cardState.price || "").trim(), padX, footBottom - (isSquare ? 56 : 66));

    ctx.fillStyle = th.ink;
    ctx.font = `600 ${isSquare ? 28 : 32}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
    ctx.fillText((cardState.contact || "").trim(), padX, footBottom);

    // Bottom right: real QR code if uploaded, otherwise custom stamp seal
    if (qrImage) {
      const box = isSquare ? 150 : 186;
      const qx = W - padX - box;
      const qy = footBottom - box - 26;
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = th.accent;
      ctx.lineWidth = 3;
      roundRect(ctx, qx, qy, box, box, 18);
      ctx.fill();
      ctx.stroke();
      ctx.drawImage(qrImage, qx + 12, qy + 12, box - 24, box - 24);
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillStyle = th.muted;
      ctx.font = "600 22px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
      ctx.fillText((cardState.qrCaption || "扫码咨询").slice(0, 8), qx + box / 2, footBottom + 2);
    } else {
      const sBox = isSquare ? 104 : 114;
      const sx = W - padX - sBox;
      const sy = footBottom - sBox;
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.strokeStyle = th.accent;
      ctx.lineWidth = 3;
      roundRect(ctx, sx, sy, sBox, sBox, 20);
      ctx.stroke();
      ctx.fillStyle = th.accent;
      ctx.font = `800 ${isSquare ? 34 : 38}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
      const sealText = (cardState.seal || "璇玑").trim().slice(0, 2);
      ctx.fillText(sealText, sx + sBox / 2, sy + sBox / 2 + 2);
      ctx.restore();
    }

    if (watermarkMode === "proof") {
      const wm = (watermarkText || "样稿预览 · 付尾款去水印").trim();
      ctx.save();
      ctx.translate(W / 2, H / 2);
      ctx.rotate((-24 * Math.PI) / 180);
      ctx.font = `700 ${isSquare ? 34 : 38}px 'Noto Sans CJK SC', 'PingFang SC', sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const isLight = cardState.theme === "paper";
      ctx.fillStyle = isLight ? "rgba(43,33,24,0.12)" : "rgba(247,239,220,0.13)";
      const stepX = isSquare ? 420 : 460;
      const stepY = isSquare ? 220 : 240;
      for (let y = -H; y <= H; y += stepY) {
        const offset = Math.round(y / stepY) % 2 === 0 ? 0 : stepX / 2;
        for (let x = -W; x <= W; x += stepX) {
          ctx.fillText(wm, x + offset, y);
        }
      }
      ctx.restore();
    }
  }

  $effect(() => {
    if (!open || !canvasEl) return;
    void cardState.theme;
    void cardState.template;
    void cardState.ratio;
    void cardState.badge;
    void cardState.title;
    void cardState.subtitle;
    void cardState.points;
    void cardState.price;
    void cardState.contact;
    void cardState.brand;
    void cardState.seal;
    void cardState.qrCaption;
    void bgImage;
    void qrImage;
    void watermarkMode;
    void watermarkText;
    drawCard();
    persist();
  });

  function applyTemplate(tpl: TemplateId) {
    cardState.template = tpl;
    const hit = TEMPLATES.find((t) => t.id === tpl);
    if (hit) {
      cardState.badge = hit.defaultBadge;
      cardState.seal = hit.defaultSeal;
    }
  }

  function saveAsTemplate() {
    const label = (cardState.badge || cardState.title.split("\n")[0] || "我的模板").trim().slice(0, 10);
    const id = `${Date.now()}`;
    const entry: SavedDealTpl = {
      id,
      name: label,
      state: { ...cardState, watermarkMode, watermarkText },
    };
    savedTpls = [entry, ...savedTpls.filter((t) => t.name !== label)].slice(0, 12);
    try { localStorage.setItem(TPL_KEY, JSON.stringify(savedTpls)); } catch {}
    showToast(`已存为模板：${label}`);
  }

  function applySavedTpl(tpl: SavedDealTpl) {
    const nextState = { ...PRESETS[0], ...tpl.state };
    watermarkMode =
      nextState.watermarkMode === "proof" ? "proof" : DEFAULT_WATERMARK_MODE;
    watermarkText =
      typeof nextState.watermarkText === "string" && nextState.watermarkText.trim()
        ? nextState.watermarkText
        : DEFAULT_WATERMARK_TEXT;
    delete nextState.watermarkMode;
    delete nextState.watermarkText;
    cardState = nextState;
    showToast(`已载入：${tpl.name}`);
  }

  function deleteSavedTpl(id: string) {
    savedTpls = savedTpls.filter((t) => t.id !== id);
    try { localStorage.setItem(TPL_KEY, JSON.stringify(savedTpls)); } catch {}
    showToast("已删除模板");
  }

  function pickPreset(idx: number) {
    presetIdx = idx;
    const next = PRESETS[idx];
    if (!next) return;
    cardState = { ...next };
    showToast(`已切换：${next.badge}`);
  }

  function handleWindowKey(e: KeyboardEvent) {
    if (!open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && (e.key === "s" || e.key === "S")) {
      e.preventDefault();
      downloadPng();
    }
  }

  function cyclePreset() {
    presetIdx = (presetIdx + 1) % PRESETS.length;
    const next = PRESETS[presetIdx];
    cardState = { ...next };
    showToast(`已切换灵感 ${presetIdx + 1}/${PRESETS.length}：${next.badge}`);
  }

  function resetDefault() {
    presetIdx = 0;
    cardState = { ...PRESETS[0] };
    watermarkMode = DEFAULT_WATERMARK_MODE;
    watermarkText = DEFAULT_WATERMARK_TEXT;
    bgImage = null;
    bgName = "";
    qrImage = null;
    qrName = "";
    persist();
    showToast("已恢复默认设置");
  }

  function loadImageFile(e: Event, kind: "bg" | "qr") {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        if (kind === "bg") {
          bgImage = img;
          bgName = file.name;
          showToast("已应用自定义底图");
        } else {
          qrImage = img;
          qrName = file.name;
          showToast("已嵌入二维码");
        }
      };
      img.src = String(reader.result || "");
    };
    reader.readAsDataURL(file);
  }

  async function exportAllRatios() {
    if (!canvasEl) return;
    const orig = cardState.ratio;
    const list: RatioId[] = ["3x4", "9x16", "1x1"];
    const tag = watermarkMode === "proof" ? "样稿" : "交付";
    for (const r of list) {
      cardState.ratio = r;
      canvasEl.width = RATIOS[r].w;
      canvasEl.height = RATIOS[r].h;
      await tick();
      drawCard();
      await new Promise<void>((resolve) => {
        canvasEl!.toBlob((blob) => {
          if (blob) {
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `xuanji-deal-${tag}-${r}-${Date.now()}.png`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 5000);
          }
          resolve();
        }, "image/png");
      });
    }
    cardState.ratio = orig;
    canvasEl.width = RATIOS[orig].w;
    canvasEl.height = RATIOS[orig].h;
    await tick();
    drawCard();
    showToast(`已存 3 张${tag}图（3:4 / 9:16 / 1:1）`);
  }

  function clearDealVideo() {
    if (videoUrl) {
      try { URL.revokeObjectURL(videoUrl); } catch {}
      videoUrl = "";
    }
  }

  async function recordDealVideo() {
    if (!canvasEl || videoBusy) return;
    if (typeof MediaRecorder === "undefined") {
      showToast("当前浏览器不支持直出视频，请改存海报");
      return;
    }
    videoBusy = true;
    clearDealVideo();
    drawCard();
    showToast("正在直出 5 秒有声动态海报大片...");

    const snap = document.createElement("canvas");
    snap.width = canvasEl.width;
    snap.height = canvasEl.height;
    const sctx = snap.getContext("2d");
    if (!sctx) { videoBusy = false; return; }
    sctx.drawImage(canvasEl, 0, 0);

    const recW = 720;
    const recH = Math.round((recW * dims.h) / dims.w);
    const recCanvas = document.createElement("canvas");
    recCanvas.width = recW;
    recCanvas.height = recH;
    const rctx = recCanvas.getContext("2d");
    if (!rctx) { videoBusy = false; return; }

    const th = THEMES[cardState.theme];
    const sealText = (cardState.seal || "璇玑").trim().slice(0, 2);

    const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    let actx: AudioContext | null = null;
    let dest: MediaStreamAudioDestinationNode | null = null;
    try {
      actx = new AC();
      if (actx.state === "suspended") await actx.resume();
      dest = actx.createMediaStreamDestination();
      const now = actx.currentTime;
      // Pentatonic brass-jade opening arpeggio
      [261.63, 293.66, 329.63, 392.0, 523.25].forEach((f, idx) => {
        if (!actx || !dest) return;
        const o = actx.createOscillator();
        const g = actx.createGain();
        o.type = idx % 2 === 0 ? "triangle" : "sine";
        o.frequency.value = f;
        const t0 = now + 0.15 + idx * 0.24;
        g.gain.setValueAtTime(0.0001, t0);
        g.gain.linearRampToValueAtTime(0.075, t0 + 0.05);
        g.gain.exponentialRampToValueAtTime(0.0008, t0 + 1.45);
        o.connect(g);
        g.connect(dest);
        g.connect(actx.destination);
        o.start(t0);
        o.stop(t0 + 1.5);
      });
      // Tactile seal thud + warm harmonic sustain at t = 2.6s
      const thud = actx.createOscillator();
      const thudG = actx.createGain();
      thud.type = "sine";
      thud.frequency.setValueAtTime(124, now + 2.6);
      thud.frequency.exponentialRampToValueAtTime(48, now + 2.82);
      thudG.gain.setValueAtTime(0.18, now + 2.6);
      thudG.gain.exponentialRampToValueAtTime(0.001, now + 2.88);
      thud.connect(thudG);
      thudG.connect(dest);
      thudG.connect(actx.destination);
      thud.start(now + 2.6);
      thud.stop(now + 2.9);

      const chime = actx.createOscillator();
      const chimeG = actx.createGain();
      chime.type = "triangle";
      chime.frequency.setValueAtTime(784, now + 2.65);
      chimeG.gain.setValueAtTime(0.06, now + 2.65);
      chimeG.gain.exponentialRampToValueAtTime(0.0008, now + 4.7);
      chime.connect(chimeG);
      chimeG.connect(dest);
      chimeG.connect(actx.destination);
      chime.start(now + 2.65);
      chime.stop(now + 4.8);
    } catch {}

    const vStream = recCanvas.captureStream(30);
    const tracks: MediaStreamTrack[] = [...vStream.getVideoTracks()];
    if (dest) tracks.push(...dest.stream.getAudioTracks());
    const combined = new MediaStream(tracks);
    const mime = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m)) || "video/webm";
    const chunks: BlobPart[] = [];
    const mr = new MediaRecorder(combined, { mimeType: mime, videoBitsPerSecond: 2_600_000 });
    mr.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) chunks.push(ev.data); };

    const done = new Promise<void>((resolve) => {
      mr.onstop = () => {
        const blob = new Blob(chunks, { type: "video/webm" });
        videoUrl = URL.createObjectURL(blob);
        videoBusy = false;
        showToast("✓ 5 秒有声动态海报大片已直出");
        try { actx?.close(); } catch {}
        resolve();
      };
    });

    mr.start(120);
    const dur = 5000;
    const tStart = performance.now();
    const renderLoop = (nowTs: number) => {
      const p = Math.min(1, (nowTs - tStart) / dur);
      const ease = 1 - Math.pow(1 - p, 3);
      rctx.clearRect(0, 0, recW, recH);

      // Subtle Ken Burns zoom on the poster
      const scale = 1.0 + 0.036 * ease;
      const dw = recW * scale;
      const dh = recH * scale;
      rctx.save();
      rctx.globalAlpha = Math.min(1, p * 4.5);
      rctx.drawImage(snap, (recW - dw) / 2, (recH - dh) / 2, dw, dh);
      rctx.restore();

      // Rotating astrolabe brass arc accent
      rctx.save();
      rctx.translate(recW - 64, 84);
      rctx.rotate(p * Math.PI * 0.65);
      rctx.strokeStyle = th.accent;
      rctx.globalAlpha = 0.28;
      rctx.lineWidth = 2;
      rctx.beginPath();
      rctx.arc(0, 0, 148, 0, Math.PI * 1.35);
      rctx.stroke();
      rctx.restore();

      // Diagonal gilded light shimmer sweep (0.18 -> 0.72)
      if (p > 0.16 && p < 0.76) {
        const sp = (p - 0.16) / 0.6;
        const gx = -recW * 0.4 + sp * (recW * 1.8);
        const grad = rctx.createLinearGradient(gx - 120, 0, gx + 120, recH);
        grad.addColorStop(0, "rgba(255,244,210,0)");
        grad.addColorStop(0.5, "rgba(255,240,196,0.18)");
        grad.addColorStop(1, "rgba(255,244,210,0)");
        rctx.fillStyle = grad;
        rctx.fillRect(0, 0, recW, recH);
      }

      // Crimson seal drop-in halo pulse around t = 0.52
      if (p >= 0.52) {
        const sp = Math.min(1, (p - 0.52) / 0.16);
        const ringR = 36 + sp * 44;
        rctx.save();
        rctx.globalAlpha = (1 - sp) * 0.55;
        rctx.strokeStyle = "#c9a96a";
        rctx.lineWidth = 3;
        rctx.beginPath();
        rctx.arc(recW - 92, recH - 106, ringR, 0, Math.PI * 2);
        rctx.stroke();
        rctx.restore();
      }

      // Subtle bottom progress hairline
      rctx.fillStyle = th.accent;
      rctx.globalAlpha = 0.65;
      rctx.fillRect(36, recH - 22, (recW - 72) * p, 3);
      rctx.globalAlpha = 1;

      if (p < 1) {
        requestAnimationFrame(renderLoop);
      } else {
        setTimeout(() => { try { mr.stop(); } catch {} }, 120);
      }
    };
    requestAnimationFrame(renderLoop);
    await done;
  }

  function downloadDealVideo() {
    if (!videoUrl) return;
    const a = document.createElement("a");
    a.href = videoUrl;
    const tag = watermarkMode === "proof" ? "样稿" : "交付";
    a.download = `xuanji-deal-${tag}-${cardState.ratio}-${Date.now()}.webm`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    showToast("已保存 5 秒有声动态海报 (.webm)");
  }

  function downloadPng() {
    if (!canvasEl) return;
    drawCard();
    canvasEl.toBlob((blob) => {
      if (!blob) {
        showToast("导出失败");
        return;
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const tag = watermarkMode === "proof" ? "样稿" : "交付";
      a.download = `xuanji-deal-${tag}-${cardState.ratio}-${Date.now()}.png`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      showToast(`已保存 ${dims.w}×${dims.h} 高清海报`);
    }, "image/png");
  }

  async function copyImage() {
    if (!canvasEl) return;
    drawCard();
    canvasEl.toBlob(async (blob) => {
      if (!blob) {
        showToast("图片复制失败");
        return;
      }
      try {
        if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
          await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
          showToast("海报已复制，直接去微信粘贴");
          return;
        }
      } catch {}
      showToast("当前环境不支持直拷图片，已改用保存海报");
      downloadPng();
    }, "image/png");
  }

  function buildCopy(): string {
    const t = cardState.title.replace(/\n/g, " ");
    const pts = cardState.points
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((s) => `· ${s}`)
      .join("\n");
    return `${t}\n${cardState.subtitle}\n\n${pts}\n\n${cardState.price ? `参考：${cardState.price}` : ""}\n${cardState.contact}\n#${cardState.brand.replace(/\s+/g, "")} #${cardState.badge.replace(/\s+/g, "")}`;
  }

  async function copyPost() {
    const text = buildCopy().trim();
    if (!text) {
      showToast("请先填写海报标题或卖点");
      return;
    }
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        showToast("文案已复制，去发小红书/朋友圈");
        return;
      }
    } catch {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      showToast(ok ? "文案已复制" : "复制失败，请重试");
    } catch {
      showToast("复制失败，请重试");
    }
  }
</script>

<svelte:window onkeydown={handleWindowKey} />

{#if open}
  <div
    class="dc-backdrop"
    role="dialog"
    aria-modal="true"
    aria-label="成交卡工坊"
    tabindex="-1"
    onclick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    onkeydown={() => {}}
  >
    <div class="dc-shell xj-liquid-surface" use:xuanjiSpringMount>
      <header class="dc-bar">
        <div>
          <strong>成交卡工坊</strong>
          <span>选一套就能直接改字存图 · 10 套精选模板</span>
        </div>
        <div class="dc-bar-actions">
          <button type="button" class="dc-btn" onclick={saveAsTemplate}>存为模板</button>
          <button type="button" class="dc-btn" onclick={cyclePreset}>换个灵感</button>
          <button type="button" class="dc-btn" onclick={resetDefault}>恢复默认</button>
          <button type="button" class="dc-btn" onclick={copyPost}>复制文案</button>
          <button type="button" class="dc-btn" onclick={copyImage}>复制图片</button>
          <button type="button" class="dc-btn" onclick={exportAllRatios}>存三尺寸</button>
          <button type="button" class="dc-btn" disabled={videoBusy} onclick={recordDealVideo}>{videoBusy ? "录制中..." : "直出大片"}</button>
          <button type="button" class="dc-btn dc-primary" onclick={downloadPng}>保存海报</button>
          <button type="button" class="dc-btn dc-close" onclick={onClose}>关闭</button>
        </div>
      </header>

      <div class="dc-grid">
        <div class="dc-preview-pane">
          {#if videoUrl}
            <div class="dc-video-wrap">
              <!-- svelte-ignore a11y_media_has_caption -->
              <video src={videoUrl} controls autoplay loop playsinline class="dc-canvas"></video>
              <div class="dc-video-bar">
                <button type="button" class="dc-btn dc-primary" onclick={downloadDealVideo}>保存 .webm</button>
                <button type="button" class="dc-btn" onclick={clearDealVideo}>返回海报</button>
              </div>
            </div>
          {:else}
            <canvas bind:this={canvasEl} width={dims.w} height={dims.h} class="dc-canvas"></canvas>
          {/if}
          {#if toast}
            <div class="dc-toast">{toast}</div>
          {/if}
        </div>

        <div class="dc-controls">
          <div class="dc-row">
            <span class="dc-label">商用模板（点一下即套用）</span>
            <div class="dc-chips">
              {#each PRESETS as p, idx (p.badge)}
                <button type="button" class="dc-chip" class:active={presetIdx === idx && cardState.badge === p.badge} onclick={() => pickPreset(idx)}>{p.badge}</button>
              {/each}
            </div>
          </div>

          {#if savedTpls.length > 0}
            <div class="dc-row">
              <span class="dc-label">我的模板库（最多 12 个）</span>
              <div class="dc-chips">
                {#each savedTpls as tpl (tpl.id)}
                  <span class="dc-saved-pill">
                    <button type="button" class="dc-saved-load" onclick={() => applySavedTpl(tpl)}>{tpl.name}</button>
                    <button type="button" class="dc-saved-del" aria-label={`删除 ${tpl.name}`} onclick={() => deleteSavedTpl(tpl.id)}>×</button>
                  </span>
                {/each}
              </div>
            </div>
          {/if}

          <div class="dc-row">
            <span class="dc-label">画幅</span>
            <div class="dc-chips">
              {#each Object.entries(RATIOS) as [id, meta] (id)}
                <button type="button" class="dc-chip" class:active={cardState.ratio === id} onclick={() => (cardState.ratio = id as RatioId)}>{meta.label}</button>
              {/each}
            </div>
          </div>

          <div class="dc-row">
            <span class="dc-label">版式</span>
            <div class="dc-chips">
              {#each TEMPLATES as tpl (tpl.id)}
                <button type="button" class="dc-chip" class:active={cardState.template === tpl.id} onclick={() => applyTemplate(tpl.id)}>{tpl.label}</button>
              {/each}
            </div>
          </div>

          <div class="dc-row">
            <span class="dc-label">配色</span>
            <div class="dc-chips">
              {#each Object.entries(THEMES) as [id, meta] (id)}
                <button type="button" class="dc-chip" class:active={cardState.theme === id} onclick={() => (cardState.theme = id as ThemeId)}>{meta.label}</button>
              {/each}
            </div>
          </div>

          <div class="dc-row">
            <span class="dc-label">水印</span>
            <div class="dc-chips">
              <button type="button" class="dc-chip" class:active={watermarkMode === "clean"} onclick={() => (watermarkMode = "clean")}>高清无水印</button>
              <button type="button" class="dc-chip" class:active={watermarkMode === "proof"} onclick={() => (watermarkMode = "proof")}>样稿水印</button>
            </div>
          </div>

          {#if watermarkMode === "proof"}
            <label class="dc-field">
              <span>水印文字（发客户确认初稿用）</span>
              <input type="text" maxlength="24" bind:value={watermarkText} />
            </label>
          {/if}

          <label class="dc-field">
            <span>主标题（可换行）</span>
            <textarea rows="2" bind:value={cardState.title}></textarea>
          </label>

          <label class="dc-field">
            <span>副标题</span>
            <input type="text" bind:value={cardState.subtitle} />
          </label>

          <label class="dc-field">
            <span>核心卖点（每行一条）</span>
            <textarea rows="3" bind:value={cardState.points}></textarea>
          </label>

          <div class="dc-three">
            <label class="dc-field">
              <span>价格/年份</span>
              <input type="text" bind:value={cardState.price} />
            </label>
            <label class="dc-field">
              <span>顶部角标</span>
              <input type="text" bind:value={cardState.badge} />
            </label>
            <label class="dc-field">
              <span>印章字</span>
              <input type="text" maxlength="2" bind:value={cardState.seal} />
            </label>
          </div>

          <div class="dc-two">
            <label class="dc-field">
              <span>联系方式</span>
              <input type="text" bind:value={cardState.contact} />
            </label>
            <label class="dc-field">
              <span>品牌署名</span>
              <input type="text" bind:value={cardState.brand} />
            </label>
          </div>

          <div class="dc-two">
            <div class="dc-row">
              <span class="dc-label">底图（内置东方纹理或上传）</span>
              <div class="dc-upload">
                {#each PRESET_BGS as bg (bg.id)}
                  <button type="button" class="dc-chip" class:active={bgName === bg.label} onclick={() => applyPresetBg(bg)}>{bg.label}</button>
                {/each}
                <label class="dc-btn dc-file">
                  {bgName && !PRESET_BGS.some((b) => b.label === bgName) ? bgName.slice(0, 8) : "上传"}
                  <input type="file" accept="image/*" hidden onchange={(e) => loadImageFile(e, "bg")} />
                </label>
                {#if bgImage}
                  <button type="button" class="dc-btn" onclick={() => { bgImage = null; bgName = ""; }}>清除</button>
                {/if}
              </div>
            </div>
            <div class="dc-row">
              <span class="dc-label">二维码（替换印章）</span>
              <div class="dc-upload">
                <label class="dc-btn dc-file">
                  {qrName ? qrName.slice(0, 10) : "上传二维码"}
                  <input type="file" accept="image/*" hidden onchange={(e) => loadImageFile(e, "qr")} />
                </label>
                {#if qrImage}
                  <button type="button" class="dc-btn" onclick={() => { qrImage = null; qrName = ""; }}>清除</button>
                {/if}
              </div>
            </div>
          </div>

          {#if qrImage}
            <label class="dc-field">
              <span>二维码引导词</span>
              <input type="text" maxlength="8" bind:value={cardState.qrCaption} />
            </label>
          {/if}
        </div>
      </div>
    </div>
  </div>
{/if}

<style>
  .dc-backdrop {
    position: fixed;
    inset: 0;
    z-index: 1250;
    background: rgba(6, 9, 15, 0.78);
    backdrop-filter: blur(8px);
    display: grid;
    place-items: center;
    padding: 16px;
  }
  .dc-shell {
    width: min(1140px, 100%);
    max-height: 92vh;
    background: #0e131d;
    border: 1px solid rgba(226, 190, 108, 0.42);
    border-radius: 16px;
    overflow: hidden;
    display: grid;
    grid-template-rows: auto 1fr;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
  }
  .dc-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding: 12px 16px;
    background: #131926;
    border-bottom: 1px solid rgba(226, 190, 108, 0.25);
  }
  .dc-bar strong {
    color: #f3e2ba;
    font-size: 16px;
    margin-right: 10px;
  }
  .dc-bar span {
    color: #a99f8c;
    font-size: 12px;
  }
  .dc-bar-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .dc-btn {
    border: 1px solid rgba(226, 190, 108, 0.35);
    background: #1a2130;
    color: #f3e2ba;
    font-size: 12px;
    font-weight: 600;
    padding: 7px 12px;
    border-radius: 8px;
    cursor: pointer;
  }
  .dc-btn:hover {
    border-color: rgba(242, 207, 126, 0.8);
  }
  .dc-primary {
    background: linear-gradient(135deg, #dfbc68, #b58c36);
    color: #151109;
    border-color: #f0d793;
  }
  .dc-close {
    background: #232837;
    color: #cbd5e1;
    border-color: rgba(148, 163, 184, 0.35);
  }
  .dc-grid {
    display: grid;
    grid-template-columns: minmax(290px, 420px) 1fr;
    gap: 16px;
    padding: 16px;
    overflow: auto;
  }
  .dc-preview-pane {
    position: relative;
    display: grid;
    place-items: center;
    background: #080b12;
    border-radius: 12px;
    padding: 10px;
    border: 1px solid rgba(226, 190, 108, 0.18);
  }
  .dc-canvas {
    max-width: 100%;
    max-height: 70vh;
    width: auto;
    height: auto;
    border-radius: 10px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
  }
  .dc-video-wrap {
    display: grid;
    gap: 10px;
    justify-items: center;
  }
  .dc-video-bar {
    display: flex;
    gap: 8px;
    justify-content: center;
  }
  .dc-toast {
    position: absolute;
    bottom: 20px;
    left: 50%;
    transform: translateX(-50%);
    padding: 7px 14px;
    border-radius: 999px;
    background: rgba(16, 20, 30, 0.92);
    border: 1px solid rgba(226, 190, 108, 0.48);
    color: #f6e7be;
    font-size: 12px;
    font-weight: 600;
    pointer-events: none;
    white-space: nowrap;
  }
  .dc-controls {
    display: grid;
    gap: 10px;
    align-content: start;
  }
  .dc-row {
    display: grid;
    gap: 6px;
  }
  .dc-label {
    color: #c8bc9e;
    font-size: 12px;
    font-weight: 600;
  }
  .dc-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .dc-chip {
    border: 1px solid rgba(226, 190, 108, 0.28);
    background: #141b28;
    color: #d6cbb4;
    font-size: 12px;
    font-weight: 600;
    padding: 6px 11px;
    border-radius: 8px;
    cursor: pointer;
  }
  .dc-chip.active {
    background: linear-gradient(135deg, #c9a24b, #9f792c);
    color: #141009;
    border-color: rgba(242, 207, 126, 0.8);
  }
  .dc-two {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .dc-three {
    display: grid;
    grid-template-columns: 1fr 1fr 0.7fr;
    gap: 10px;
  }
  .dc-field {
    display: grid;
    gap: 5px;
    color: #c8bc9e;
    font-size: 12px;
  }
  .dc-field input,
  .dc-field textarea {
    background: #0a0f18;
    border: 1px solid rgba(226, 190, 108, 0.28);
    border-radius: 8px;
    color: #f6eedb;
    padding: 7px 10px;
    font-size: 13px;
    font-family: inherit;
    resize: vertical;
  }
  .dc-field input:focus,
  .dc-field textarea:focus {
    outline: none;
    border-color: #e2be6c;
  }
  .dc-upload {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .dc-saved-pill {
    display: inline-flex;
    align-items: center;
    border: 1px solid rgba(226, 190, 108, 0.42);
    border-radius: 8px;
    background: #1a2130;
    overflow: hidden;
  }
  .dc-saved-load {
    border: none;
    background: transparent;
    color: #f3e2ba;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 8px 5px 10px;
    cursor: pointer;
  }
  .dc-saved-del {
    border: none;
    border-left: 1px solid rgba(226, 190, 108, 0.25);
    background: transparent;
    color: #b7ab93;
    font-size: 13px;
    padding: 5px 7px;
    cursor: pointer;
  }
  .dc-saved-del:hover {
    color: #fda4af;
  }
  .dc-file {
    display: inline-block;
  }
  @media (max-width: 820px) {
    .dc-grid {
      grid-template-columns: 1fr;
    }
    .dc-three {
      grid-template-columns: 1fr 1fr;
    }
  }
</style>
