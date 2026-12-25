<script lang="ts">
  export interface ModalToolItem {
    id?: string;
    title: string;
    url: string;
    downloadUrl?: string;
    copyText?: string;
    slug?: string;
    theme?: string;
    html?: string;
    error?: string;
  }

  const THEMES: Array<{ id: string; label: string }> = [
    { id: "trust_light", label: "清透白" },
    { id: "calm_warm", label: "温暖纸" },
    { id: "social_pop", label: "鲜活" },
    { id: "night_soft", label: "护眼暗" },
  ];

  let {
    open = false,
    items = [] as ModalToolItem[],
    activeIndex = 0,
    favoriteIds = [] as string[],
    onClose = () => {},
    onSelect = (_idx: number) => {},
    onToggleFavorite = (_item: ModalToolItem) => {},
    onThemeChange = (_theme: string, _item: ModalToolItem) => {},
    onSendToDealCard = undefined,
    authToken = "",
  }: {
    open: boolean;
    items: ModalToolItem[];
    activeIndex: number;
    favoriteIds?: string[];
    onClose: () => void;
    onSelect: (idx: number) => void;
    onToggleFavorite?: (item: ModalToolItem) => void;
    onThemeChange?: (theme: string, item: ModalToolItem) => void;
    onSendToDealCard?: (item: ModalToolItem) => void;
    authToken?: string;
  } = $props();

  let toast = $state("");
  let toastTimer: ReturnType<typeof setTimeout> | null = null;
  const current = $derived(items[activeIndex] ?? items[0] ?? null);
  const currentKey = $derived(current ? (current.id || current.slug || current.url) : "");
  const isFav = $derived(Boolean(currentKey && favoriteIds.includes(currentKey)));

  function showToast(msg: string) {
    toast = msg;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast = "";
      toastTimer = null;
    }, 1800);
  }

  function handleKeydown(e: KeyboardEvent) {
    if (!open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
      return;
    }
    const el = e.target as HTMLElement | null;
    const inField = el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);
    if (!inField && e.key === "ArrowLeft" && activeIndex > 0) {
      e.preventDefault();
      onSelect(activeIndex - 1);
    }
    if (!inField && e.key === "ArrowRight" && activeIndex < items.length - 1) {
      e.preventDefault();
      onSelect(activeIndex + 1);
    }
    if (e.altKey && (e.key === "c" || e.key === "C") && current?.copyText) {
      e.preventDefault();
      void copyCurrent();
    }
    if ((e.ctrlKey || e.metaKey) && (e.key === "s" || e.key === "S") && (current?.html || current?.downloadUrl)) {
      e.preventDefault();
      void saveCurrent();
    }
  }

  async function copyCurrent() {
    const text = current?.copyText?.trim();
    if (!text) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        showToast("已复制，直接去微信粘贴就行");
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
      showToast(ok ? "已复制，直接去微信粘贴就行" : "复制失败，请手动选中");
    } catch {
      showToast("复制失败，请手动选中");
    }
  }

  function toggleFav() {
    if (!current) return;
    onToggleFavorite(current);
    showToast(isFav ? "已移出常用" : "已加入常用");
  }

  function pickTheme(themeId: string) {
    if (!current) return;
    onThemeChange(themeId, current);
    const label = THEMES.find((t) => t.id === themeId)?.label ?? themeId;
    showToast(`已切换：${label}`);
  }

  async function saveCurrent() {
    if (!current) return;
    const safeName = (current.title || "xuanji-tool").replace(/[\\/:*?"<>|\s]+/g, "-").slice(0, 48) || "xuanji-tool";
    if (current.html) {
      const blob = new Blob([current.html], { type: "text/html;charset=utf-8" });
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = `${safeName}.html`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
      showToast("已保存离线网页");
      return;
    }
    if (!current.downloadUrl) return;
    try {
      const headers: Record<string, string> = authToken ? { Authorization: `Bearer ${authToken}` } : {};
      const r = await fetch(current.downloadUrl, { headers });
      if (!r.ok) {
        showToast(`保存失败（HTTP ${r.status}）`);
        return;
      }
      const blob = await r.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = safeName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
      showToast("已开始保存");
    } catch {
      showToast("保存失败，请稍后重试");
    }
  }

  function openExternal() {
    if (!current) return;
    if (current.html) {
      const blob = new Blob([current.html], { type: "text/html;charset=utf-8" });
      const blobUrl = URL.createObjectURL(blob);
      window.open(blobUrl, "_blank", "noopener,noreferrer");
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      return;
    }
    if (current.url) {
      window.open(current.url, "_blank", "noopener,noreferrer");
    }
  }

  const needsAuthHydration = $derived(
    Boolean(current && !current.html && current.url && current.url.includes("/api/v1/money-center/"))
  );
</script>

<svelte:window onkeydown={handleKeydown} />

{#if open && current}
  <div class="iat-backdrop" role="dialog" aria-modal="true" aria-label={current.title} tabindex="-1" onclick={(e) => { if (e.target === e.currentTarget) onClose(); }} onkeydown={() => {}}>
    <div class="iat-shell">
      <header class="iat-bar">
        <div class="iat-title-wrap">
          <button
            type="button"
            class="iat-star"
            class:on={isFav}
            title={isFav ? "取消常用" : "加入常用"}
            aria-pressed={isFav}
            onclick={toggleFav}
          >{isFav ? "★" : "☆"}</button>
          <strong class="iat-title">{current.title}</strong>
          {#if items.length > 1}
            <span class="iat-count">{activeIndex + 1} / {items.length}</span>
          {/if}
        </div>
        <div class="iat-actions">
          {#if current.slug}
            <div class="iat-themes" role="group" aria-label="切换皮肤">
              {#each THEMES as th (th.id)}
                <button
                  type="button"
                  class="iat-chip"
                  class:active={current.theme === th.id}
                  onclick={() => pickTheme(th.id)}
                >{th.label}</button>
              {/each}
            </div>
          {/if}
          {#if items.length > 1}
            <button type="button" class="iat-btn" disabled={activeIndex <= 0} onclick={() => onSelect(activeIndex - 1)}>←</button>
            <button type="button" class="iat-btn" disabled={activeIndex >= items.length - 1} onclick={() => onSelect(activeIndex + 1)}>→</button>
          {/if}
          {#if current.copyText}
            <button type="button" class="iat-btn iat-primary" onclick={copyCurrent}>复制结果</button>
          {/if}
          {#if onSendToDealCard && (current.copyText || current.title)}
            <button type="button" class="iat-btn iat-gold-outline" onclick={() => onSendToDealCard(current)}>转成交卡</button>
          {/if}
          {#if current.html || current.downloadUrl}
            <button type="button" class="iat-btn" onclick={saveCurrent}>保存</button>
          {/if}
          <button type="button" class="iat-btn" disabled={!current.html && !current.url} onclick={openExternal}>新窗</button>
          <button type="button" class="iat-btn iat-close" onclick={onClose}>关闭</button>
        </div>
      </header>
      <div class="iat-body">
        {#if needsAuthHydration}
          <div class="iat-loading">
            <div class="iat-loading-box">
              <strong>{current.error ? "加载失败" : `正在打开「${current.title}」…`}</strong>
              {#if current.error}
                <p>{current.error}</p>
                <button type="button" class="iat-btn iat-primary" onclick={() => onThemeChange(current.theme || "social_pop", current)}>重试加载</button>
              {/if}
            </div>
          </div>
        {:else if !current.html && !current.url}
          <div class="iat-loading">
            <div class="iat-loading-box">
              <strong>暂无可预览内容</strong>
              <p>请重新选择左侧工坊或返回列表重试。</p>
            </div>
          </div>
        {:else}
          <iframe title={current.title} src={current.html ? undefined : current.url}
              srcdoc={current.html ?? undefined} class="iat-frame"></iframe>
        {/if}
        {#if toast}
          <div class="iat-toast" role="status" aria-live="polite">{toast}</div>
        {/if}
      </div>
    </div>
  </div>
{/if}

<style>
  .iat-backdrop {
    position: fixed;
    inset: 0;
    z-index: 1200;
    background: rgba(15, 23, 42, 0.56);
    backdrop-filter: blur(6px);
    display: grid;
    place-items: center;
    padding: 16px;
  }
  .iat-shell {
    width: min(1160px, 100%);
    height: min(88vh, 880px);
    background: #0e131d;
    border: 1px solid rgba(226, 190, 108, 0.42);
    border-radius: 16px;
    overflow: hidden;
    display: grid;
    grid-template-rows: auto 1fr;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);
  }
  .iat-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    padding: 10px 14px;
    background: #131926;
    border-bottom: 1px solid rgba(226, 190, 108, 0.26);
  }
  .iat-title-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }
  .iat-star {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    border: 1px solid rgba(226, 190, 108, 0.28);
    background: #1a2130;
    color: #9c8f73;
    font-size: 16px;
    cursor: pointer;
    line-height: 1;
  }
  .iat-star.on {
    color: #f3d27a;
    border-color: rgba(226, 190, 108, 0.72);
    background: rgba(226, 190, 108, 0.16);
  }
  .iat-title {
    color: #f3e2ba;
    font-size: 14px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .iat-count {
    font-size: 12px;
    color: #e6c678;
    background: rgba(226, 190, 108, 0.14);
    border: 1px solid rgba(226, 190, 108, 0.28);
    padding: 2px 7px;
    border-radius: 999px;
  }
  .iat-actions {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }
  .iat-themes {
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 2px;
    border-radius: 9px;
    background: #0b0f18;
    border: 1px solid rgba(226, 190, 108, 0.22);
  }
  .iat-chip {
    border: none;
    background: transparent;
    color: #b7ab93;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
    border-radius: 7px;
    cursor: pointer;
  }
  .iat-chip.active {
    background: linear-gradient(135deg, #c9a24b, #9f792c);
    color: #141009;
    box-shadow: none;
  }
  .iat-btn {
    padding: 6px 10px;
    border-radius: 8px;
    border: 1px solid rgba(226, 190, 108, 0.34);
    background: #1a2130;
    color: #f3e2ba;
    font-size: 12px;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
  }
  .iat-btn:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }
  .iat-gold-outline {
    border-color: rgba(226, 190, 108, 0.58);
    color: #f7df9c;
    background: rgba(226, 190, 108, 0.14);
  }
  .iat-primary {
    background: linear-gradient(135deg, #dfbc68, #b58c36);
    border-color: #f0d793;
    color: #151109;
  }
  .iat-close {
    background: #232837;
    border-color: rgba(148, 163, 184, 0.35);
    color: #cbd5e1;
  }
  .iat-body {
    position: relative;
    background: #f8fafc;
    min-height: 0;
  }
  .iat-loading {
    width: 100%;
    height: 100%;
    display: grid;
    place-items: center;
    background: #0f131d;
    color: #e6c678;
    font-size: 14px;
    font-weight: 600;
  }
  .iat-loading-box {
    text-align: center;
    max-width: 420px;
    padding: 20px;
    display: grid;
    gap: 10px;
    justify-items: center;
  }
  .iat-loading-box p {
    margin: 0;
    color: #cbd5e1;
    font-size: 13px;
    font-weight: 400;
  }
  .iat-frame {
    width: 100%;
    height: 100%;
    border: none;
    background: #ffffff;
  }
  .iat-toast {
    position: absolute;
    left: 50%;
    bottom: 18px;
    transform: translateX(-50%);
    padding: 8px 14px;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.88);
    color: #ffffff;
    font-size: 12px;
    font-weight: 600;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.25);
    pointer-events: none;
  }
  @media (max-width: 640px) {
    .iat-backdrop { padding: 6px; }
    .iat-shell { height: 94vh; border-radius: 12px; }
    .iat-themes { order: 10; width: 100%; justify-content: space-between; }
    .iat-chip { flex: 1; text-align: center; }
  }
</style>
