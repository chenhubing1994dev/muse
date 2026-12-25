<script lang="ts">
  let {
    open = false,
    onClose = () => {},
  }: {
    open: boolean;
    onClose: () => void;
  } = $props();

  type ThemeId = "obsidian" | "crimson" | "jade" | "paper";
  type TemplateId = "quote" | "promo" | "lead" | "daily";

  interface DealState {
    theme: ThemeId;
    template: TemplateId;
    badge: string;
    title: string;
    subtitle: string;
    points: string;
    price: string;
    contact: string;
    brand: string;
  }

  const STORAGE_KEY = "xuanji_deal_card_v1";

  const THEMES: Record<ThemeId, { label: string; bg1: string; bg2: string; accent: string; accentSoft: string; ink: string; muted: string; border: string; pillText: string }> = {
    obsidian: { label: "黑金经典", bg1: "#0c1018", bg2: "#19150d", accent: "#e2be6c", accentSoft: "rgba(226,190,108,0.16)", ink: "#f7efdc", muted: "#b7ab93", border: "rgba(226,190,108,0.48)", pillText: "#161209" },
    crimson: { label: "红金贺岁", bg1: "#2a0c0f", bg2: "#140709", accent: "#f0c975", accentSoft: "rgba(240,201,117,0.18)", ink: "#fff4de", muted: "#dec2a6", border: "rgba(240,201,117,0.52)", pillText: "#230a0c" },
    jade: { label: "翡翠清冷", bg1: "#091b18", bg2: "#0c1317", accent: "#6ee7b7", accentSoft: "rgba(110,231,183,0.14)", ink: "#ecfdf5", muted: "#9cc4b8", border: "rgba(110,231,183,0.42)", pillText: "#052019" },
    paper: { label: "暖纸人文", bg1: "#f7f1e5", bg2: "#ece2cf", accent: "#9e5c2c", accentSoft: "rgba(158,92,44,0.12)", ink: "#2b2118", muted: "#6c5c4c", border: "rgba(158,92,44,0.38)", pillText: "#fffaf2" },
  };

  const TEMPLATES: Array<{ id: TemplateId; label: string; defaultBadge: string }> = [
    { id: "quote", label: "黑金报价", defaultBadge: "定制报价" },
    { id: "promo", label: "限时活动", defaultBadge: "限时福利" },
    { id: "lead", label: "私域引流", defaultBadge: "加微领券" },
    { id: "daily", label: "日签金句", defaultBadge: "今日灵感" },
  ];

  const PRESETS: DealState[] = [
    {
      theme: "obsidian",
      template: "quote",
      badge: "定制报价",
      title: "高端海报与短视频\n当天直出交付",
      subtitle: "不用等排期 · 改到满意为止",
      points: "3:4 爆款封面 + 九宫格切图\n粤语/普通话本地高清配音\n可直接发小红书、抖音与朋友圈",
      price: "¥99 起",
      contact: "微信：xuanji_studio",
      brand: "璇玑造物局",
    },
    {
      theme: "crimson",
      template: "promo",
      badge: "节日特惠",
      title: "进店即享惊喜价\n前 20 名再送礼",
      subtitle: "活动仅限本周末 · 先到先得",
      points: "全场热门套餐立减 30%\n转发海报到朋友圈再减 20 元\n私信预约锁定专属时段",
      price: "¥59 抢购",
      contact: "到店/微信：门店主理人",
      brand: "诚意好店",
    },
    {
      theme: "jade",
      template: "lead",
      badge: "私域福利",
      title: "领一份拿来即用的\n行业避坑清单",
      subtitle: "真实踩坑总结 · 少走 90% 弯路",
      points: "高频成交话术 12 条\n报价防白嫖 3 条底线模板\n发朋友圈直接涨信任的排版法",
      price: "免费领",
      contact: "加微备注：清单",
      brand: "个人品牌手记",
    },
    {
      theme: "paper",
      template: "daily",
      badge: "今日日签",
      title: "先把 60 分作品\n端到用户面前",
      subtitle: "完美主义最容易耽误赚钱",
      points: "每天完成一件小而完整的交付\n美感与可用永远排在复杂前面\n能直接看到、听到、存下来的才是成果",
      price: "2026",
      contact: "早安 · 保持松弛与锋芒",
      brand: "璇玑日签",
    },
  ];

  function loadInitial(): DealState {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.title === "string") {
          return { ...PRESETS[0], ...parsed };
        }
      }
    } catch {}
    return { ...PRESETS[0] };
  }

  let state = $state<DealState>(loadInitial());
  let presetIdx = $state(0);
  let toast = $state("");
  let toastTimer: ReturnType<typeof setTimeout> | null = null;
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let bgImage = $state<HTMLImageElement | null>(null);
  let bgName = $state("");

  function showToast(msg: string) {
    toast = msg;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast = "";
      toastTimer = null;
    }, 2000);
  }

  function persist() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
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

  function drawCard() {
    if (!canvasEl) return;
    const ctx = canvasEl.getContext("2d");
    if (!ctx) return;
    const W = 1080;
    const H = 1440;
    const th = THEMES[state.theme];

    // Background gradient
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, th.bg1);
    grad.addColorStop(1, th.bg2);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // Optional uploaded image overlay
    if (bgImage) {
      ctx.save();
      ctx.globalAlpha = 0.28;
      const scale = Math.max(W / bgImage.width, H / bgImage.height);
      const dw = bgImage.width * scale;
      const dh = bgImage.height * scale;
      ctx.drawImage(bgImage, (W - dw) / 2, (H - dh) / 2, dw, dh);
      ctx.restore();
      const scrim = ctx.createLinearGradient(0, 0, 0, H);
      scrim.addColorStop(0, "rgba(0,0,0,0.52)");
      scrim.addColorStop(1, "rgba(0,0,0,0.72)");
      ctx.fillStyle = scrim;
      ctx.fillRect(0, 0, W, H);
    }

    // Subtle astrolabe corner arcs
    ctx.save();
    ctx.strokeStyle = th.border;
    ctx.lineWidth = 2;
    ctx.globalAlpha = 0.32;
    ctx.beginPath();
    ctx.arc(W - 90, 120, 290, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(W - 90, 120, 210, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(90, H - 140, 220, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Outer frame
    ctx.save();
    ctx.strokeStyle = th.border;
    ctx.lineWidth = 3;
    ctx.strokeRect(56, 56, W - 112, H - 112);
    ctx.lineWidth = 1;
    ctx.globalAlpha = 0.45;
    ctx.strokeRect(70, 70, W - 140, H - 140);
    ctx.restore();

    // Top badge pill
    const padX = 112;
    ctx.font = "700 32px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    const badgeText = (state.badge || "精选").trim();
    const bw = Math.max(170, ctx.measureText(badgeText).width + 64);
    ctx.fillStyle = th.accent;
    roundRect(ctx, padX, 128, bw, 62, 31);
    ctx.fill();
    ctx.fillStyle = th.pillText;
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.fillText(badgeText, padX + bw / 2, 160);

    // Brand top right
    ctx.textAlign = "right";
    ctx.fillStyle = th.muted;
    ctx.font = "600 30px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    ctx.fillText((state.brand || "璇玑").trim(), W - padX, 160);

    // Main title
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillStyle = th.ink;
    ctx.font = "800 84px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    const titleLines = wrapLines(ctx, state.title || "输入主标题", W - padX * 2).slice(0, 3);
    let y = 264;
    for (const line of titleLines) {
      ctx.fillText(line, padX, y);
      y += 110;
    }

    // Accent rule
    y += 18;
    ctx.fillStyle = th.accent;
    roundRect(ctx, padX, y, 120, 8, 4);
    ctx.fill();
    y += 42;

    // Subtitle
    ctx.fillStyle = th.accent;
    ctx.font = "600 38px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    const subLines = wrapLines(ctx, state.subtitle || "", W - padX * 2).slice(0, 2);
    for (const line of subLines) {
      ctx.fillText(line, padX, y);
      y += 56;
    }

    // Points panel
    const pts = state.points
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 4);
    if (pts.length > 0) {
      const panelTop = Math.max(y + 44, 710);
      const panelH = pts.length * 86 + 68;
      ctx.fillStyle = th.accentSoft;
      ctx.strokeStyle = th.border;
      ctx.lineWidth = 2;
      roundRect(ctx, padX, panelTop, W - padX * 2, panelH, 24);
      ctx.fill();
      ctx.stroke();

      let py = panelTop + 42;
      ctx.font = "600 34px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
      for (const pt of pts) {
        ctx.fillStyle = th.accent;
        ctx.beginPath();
        ctx.arc(padX + 44, py + 22, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = th.ink;
        const clipped = pt.length > 22 ? pt.slice(0, 22) + "…" : pt;
        ctx.fillText(clipped, padX + 74, py);
        py += 86;
      }
    }

    // Bottom price / highlight bar
    ctx.textAlign = "left";
    ctx.textBaseline = "bottom";
    ctx.fillStyle = th.accent;
    ctx.font = "800 88px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    ctx.fillText((state.price || "").trim(), padX, H - 188);

    // Contact pill
    ctx.fillStyle = th.ink;
    ctx.font = "600 32px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    ctx.fillText((state.contact || "").trim(), padX, H - 122);

    // Decorative seal right bottom
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.strokeStyle = th.accent;
    ctx.lineWidth = 3;
    roundRect(ctx, W - padX - 112, H - 224, 112, 112, 20);
    ctx.stroke();
    ctx.fillStyle = th.accent;
    ctx.font = "800 38px 'Noto Sans CJK SC', 'PingFang SC', sans-serif";
    const sealText = state.template === "daily" ? "日签" : state.template === "promo" ? "特惠" : state.template === "lead" ? "福利" : "璇玑";
    ctx.fillText(sealText, W - padX - 56, H - 168);
    ctx.restore();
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

  $effect(() => {
    if (!open || !canvasEl) return;
    // Track reactive state fields
    void state.theme;
    void state.template;
    void state.badge;
    void state.title;
    void state.subtitle;
    void state.points;
    void state.price;
    void state.contact;
    void state.brand;
    void bgImage;
    drawCard();
    persist();
  });

  function applyTemplate(tpl: TemplateId) {
    state.template = tpl;
    const hit = TEMPLATES.find((t) => t.id === tpl);
    if (hit) state.badge = hit.defaultBadge;
  }

  function cyclePreset() {
    presetIdx = (presetIdx + 1) % PRESETS.length;
    const next = PRESETS[presetIdx];
    state = { ...next };
    showToast(`已切换灵感：${next.badge}`);
  }

  function onBgUpload(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        bgImage = img;
        bgName = file.name;
        showToast("已应用自定义底图");
      };
      img.src = String(reader.result || "");
    };
    reader.readAsDataURL(file);
  }

  function clearBg() {
    bgImage = null;
    bgName = "";
    showToast("已恢复默认背景");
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
      a.download = `xuanji-deal-${Date.now()}.png`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      showToast("已保存 1080×1440 高清海报");
    }, "image/png");
  }

  function buildCopy(): string {
    const t = state.title.replace(/\n/g, " ");
    const pts = state.points
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean)
      .map((s) => `· ${s}`)
      .join("\n");
    return `${t}\n${state.subtitle}\n\n${pts}\n\n${state.price ? `参考：${state.price}` : ""}\n${state.contact}\n#${state.brand.replace(/\s+/g, "")} #高质感海报`;
  }

  async function copyPost() {
    const text = buildCopy().trim();
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        showToast("已复制配套文案，去发朋友圈/小红书吧");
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
      showToast(ok ? "已复制配套文案" : "复制失败，请重试");
    } catch {
      showToast("复制失败，请重试");
    }
  }
</script>

{#if open}
  <div
    class="dc-backdrop"
    role="dialog"
    aria-modal="true"
    aria-label="成交卡工坊"
    tabindex="-1"
    onclick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    onkeydown={(e) => { if (e.key === "Escape") onClose(); }}
  >
    <div class="dc-shell">
      <header class="dc-bar">
        <div>
          <strong>成交卡工坊</strong>
          <span>1080×1440 高清直出 · 离线即用</span>
        </div>
        <div class="dc-bar-actions">
          <button type="button" class="dc-btn" onclick={cyclePreset}>换个灵感</button>
          <button type="button" class="dc-btn" onclick={copyPost}>复制文案</button>
          <button type="button" class="dc-btn dc-primary" onclick={downloadPng}>保存海报</button>
          <button type="button" class="dc-btn dc-close" onclick={onClose}>关闭</button>
        </div>
      </header>

      <div class="dc-grid">
        <div class="dc-preview-pane">
          <canvas bind:this={canvasEl} width={1080} height={1440} class="dc-canvas"></canvas>
          {#if toast}
            <div class="dc-toast">{toast}</div>
          {/if}
        </div>

        <div class="dc-controls">
          <div class="dc-row">
            <span class="dc-label">版式</span>
            <div class="dc-chips">
              {#each TEMPLATES as tpl (tpl.id)}
                <button type="button" class="dc-chip" class:active={state.template === tpl.id} onclick={() => applyTemplate(tpl.id)}>{tpl.label}</button>
              {/each}
            </div>
          </div>

          <div class="dc-row">
            <span class="dc-label">配色</span>
            <div class="dc-chips">
              {#each Object.entries(THEMES) as [id, meta] (id)}
                <button type="button" class="dc-chip" class:active={state.theme === id} onclick={() => (state.theme = id as ThemeId)}>{meta.label}</button>
              {/each}
            </div>
          </div>

          <label class="dc-field">
            <span>主标题（可换行）</span>
            <textarea rows="2" bind:value={state.title}></textarea>
          </label>

          <label class="dc-field">
            <span>副标题</span>
            <input type="text" bind:value={state.subtitle} />
          </label>

          <label class="dc-field">
            <span>核心卖点（每行一条，最多 4 条）</span>
            <textarea rows="3" bind:value={state.points}></textarea>
          </label>

          <div class="dc-two">
            <label class="dc-field">
              <span>价格/年份</span>
              <input type="text" bind:value={state.price} />
            </label>
            <label class="dc-field">
              <span>顶部角标</span>
              <input type="text" bind:value={state.badge} />
            </label>
          </div>

          <div class="dc-two">
            <label class="dc-field">
              <span>联系方式</span>
              <input type="text" bind:value={state.contact} />
            </label>
            <label class="dc-field">
              <span>品牌署名</span>
              <input type="text" bind:value={state.brand} />
            </label>
          </div>

          <div class="dc-row">
            <span class="dc-label">自定义底图</span>
            <div class="dc-upload">
              <label class="dc-btn dc-file">
                {bgName ? `已选：${bgName.slice(0, 14)}` : "上传底图"}
                <input type="file" accept="image/*" hidden onchange={onBgUpload} />
              </label>
              {#if bgImage}
                <button type="button" class="dc-btn" onclick={clearBg}>清除底图</button>
              {/if}
            </div>
          </div>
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
    width: min(1120px, 100%);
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
    grid-template-columns: minmax(300px, 430px) 1fr;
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
    width: 100%;
    max-width: 390px;
    height: auto;
    border-radius: 10px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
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
  }
  .dc-controls {
    display: grid;
    gap: 12px;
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
    padding: 8px 10px;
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
    gap: 8px;
    align-items: center;
  }
  .dc-file {
    display: inline-block;
  }
  @media (max-width: 820px) {
    .dc-grid {
      grid-template-columns: 1fr;
    }
  }
</style>
