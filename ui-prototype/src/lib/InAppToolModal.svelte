<script lang="ts">
  import { isWuyinPlaying, playHealingSfx } from "./ancientHealingAudio";
  import { xuanjiSpringMount } from "./xuanjiMotion";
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

  let lastChimedOpen = false;
  $effect(() => {
    if (open && !lastChimedOpen && isWuyinPlaying()) {
      playHealingSfx("complete");
    }
    lastChimedOpen = open;
  });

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

  function playJadeChime(freq = 659.25) {
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.008, now + 0.14);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(0.055, now + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.24);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.26);
      setTimeout(() => { void ctx.close().catch(() => {}); }, 320);
    } catch {}
  }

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
        playJadeChime(784);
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
    playJadeChime(isFav ? 523.25 : 880);
    showToast(isFav ? "已移出常用" : "已加入常用");
  }

  function pickTheme(themeId: string) {
    if (!current) return;
    onThemeChange(themeId, current);
    playJadeChime(themeId === "night_soft" ? 440 : 659.25);
    const label = THEMES.find((t) => t.id === themeId)?.label ?? themeId;
    showToast(`已切换：${label}`);
  }


  function enhanceSrcdocWithXuanjiBridge(rawHtml: string | undefined): string | undefined {
    if (!rawHtml) return undefined;
    const bridgeScript = `<script>(function(){
      if(window.__xuanjiBridgeInstalled) return;
      window.__xuanjiBridgeInstalled = true;
      function sendToParent(href, filename){
        if(!href || (!href.startsWith("blob:") && !href.startsWith("data:"))) return false;
        var name = (filename || "").trim() || ("xuanji-work-" + Date.now() + ".bin");
        if(href.startsWith("data:")){
          var idx = href.indexOf(",");
          window.parent.postMessage({ type: "xuanji-save-blob", filename: name, dataBase64: idx >= 0 ? href.slice(idx + 1) : href }, "*");
          return true;
        }
        fetch(href).then(function(r){ return r.blob(); }).then(function(blob){
          var fr = new FileReader();
          fr.onloadend = function(){
            var s = typeof fr.result === "string" ? fr.result : "";
            var idx = s.indexOf(",");
            window.parent.postMessage({ type: "xuanji-save-blob", filename: name, dataBase64: idx >= 0 ? s.slice(idx + 1) : s }, "*");
          };
          fr.readAsDataURL(blob);
        }).catch(function(){});
        return true;
      }
      document.addEventListener("click", function(ev){
        var a = ev.target && ev.target.closest ? ev.target.closest("a[download]") : null;
        if(a){
          var href = a.getAttribute("href") || a.href || "";
          if(sendToParent(href, a.getAttribute("download") || a.download)){
            ev.preventDefault();
            ev.stopPropagation();
          }
        }
      }, true);
      var origClick = HTMLAnchorElement.prototype.click;
      HTMLAnchorElement.prototype.click = function(){
        if(this.hasAttribute("download")){
          var href = this.getAttribute("href") || this.href || "";
          if(sendToParent(href, this.getAttribute("download") || this.download)) return;
        }
        return origClick.call(this);
      };
      function extractCleanDefault(ph, type){
        if(!ph) return "";
        if(type === "number"){
          var m = ph.match(/\\d+(\\.\\d+)?/);
          return m ? m[0] : "1800";
        }
        var s = ph.replace(/^(比如|例如|如|可选|示例|输入|填写|添加)[：:\\s]*/g, "").trim();
        s = s.split(/[\\/｜|、；;]/)[0].replace(/[…\\.]+$/g, "").trim();
        if(!s || s.length < 2) return "今日灵感与轻盈实践";
        return s;
      }
      function autoProduceOnce(){
        if(window.__xuanjiAutoProduced) return;
        window.__xuanjiAutoProduced = true;
        var filledAny = false;
        var fields = document.querySelectorAll("input[placeholder], textarea[placeholder]");
        fields.forEach(function(el){
          if(el.disabled || el.readOnly) return;
          var t = (el.getAttribute("type") || "text").toLowerCase();
          if(["hidden","checkbox","radio","file","range","color","button","submit"].indexOf(t) >= 0) return;
          if(String(el.value || "").trim()) return;
          var ph = el.getAttribute("placeholder") || "";
          if(/自定义|搜索|筛选/.test(ph)) return;
          var val = extractCleanDefault(ph, t);
          if(val){
            el.value = val;
            el.dispatchEvent(new Event("input", { bubbles: true }));
            el.dispatchEvent(new Event("change", { bubbles: true }));
            filledAny = true;
          }
        });
        var btns = Array.prototype.slice.call(document.querySelectorAll("button"));
        var actionBtn = btns.find(function(b){
          if(b.disabled) return false;
          var txt = (b.textContent || "").trim();
          if(!txt || txt.length > 14) return false;
          if(/清空|删除|重置|关闭|保存|下载|复制|停止|暂停|录音|麦克风|视频|webm|mp4/i.test(txt)) return false;
          return /生成|拆解|出卡|抽一签|抽取|测算|开转|推演|算一笔|起卦|切磋|换一|刷新|预览|开始/.test(txt);
        });
        if(actionBtn && (filledAny || document.querySelectorAll("canvas").length === 0)){
          setTimeout(function(){ try { actionBtn.click(); } catch(e){} }, 140);
        }
      }
      if(document.readyState === "loading"){
        document.addEventListener("DOMContentLoaded", function(){ setTimeout(autoProduceOnce, 180); });
      } else {
        setTimeout(autoProduceOnce, 180);
      }
    })();<\/script>`;
    if (rawHtml.includes("</body>")) {
      return rawHtml.replace("</body>", bridgeScript + "</body>");
    }
    return rawHtml + bridgeScript;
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
    <div class="iat-shell xj-liquid-surface" class:is-night={current.theme === "night_soft"} use:xuanjiSpringMount>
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
              srcdoc={enhanceSrcdocWithXuanjiBridge(current.html)} class="iat-frame"></iframe>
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
    background: rgba(24, 32, 28, 0.44);
    backdrop-filter: blur(8px);
    display: grid;
    place-items: center;
    padding: 16px;
  }
  .iat-shell {
    width: min(1160px, 100%);
    height: min(88vh, 880px);
    background: #f6f1e7;
    border: 1px solid rgba(182, 152, 92, 0.45);
    border-radius: 18px;
    overflow: hidden;
    display: grid;
    grid-template-rows: auto 1fr;
    box-shadow: 0 24px 64px rgba(24, 32, 28, 0.24);
  }
  .iat-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    padding: 10px 14px;
    background:
      linear-gradient(90deg, rgba(246, 241, 231, 0.88), rgba(246, 241, 231, 0.78)),
      url('/assets/xuanji_modal_ribbon.jpg') center/cover no-repeat;
    border-bottom: 1px solid rgba(182, 152, 92, 0.28);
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
    border-radius: 9px;
    border: 1px solid rgba(182, 152, 92, 0.34);
    background: rgba(255, 252, 245, 0.86);
    color: #9e8a62;
    font-size: 16px;
    cursor: pointer;
    line-height: 1;
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }
  .iat-star.on {
    color: #b64234;
    border-color: rgba(182, 66, 52, 0.42);
    background: rgba(182, 66, 52, 0.08);
  }
  .iat-title {
    color: #1f2a24;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.01em;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .iat-count {
    font-size: 11.5px;
    color: #3f6659;
    background: rgba(63, 102, 89, 0.1);
    border: 1px solid rgba(63, 102, 89, 0.22);
    padding: 2px 8px;
    border-radius: 999px;
    font-weight: 600;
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
    gap: 3px;
    padding: 2px;
    border-radius: 10px;
    background: rgba(255, 252, 245, 0.78);
    border: 1px solid rgba(182, 152, 92, 0.28);
  }
  .iat-chip {
    border: none;
    background: transparent;
    color: #6b6456;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 8px;
    border-radius: 7px;
    cursor: pointer;
    transition: transform 0.15s ease, opacity 0.15s ease, background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }
  .iat-chip.active {
    background: #3f6659;
    color: #f6f1e7;
  }
  .iat-btn {
    padding: 6px 11px;
    border-radius: 9px;
    border: 1px solid rgba(182, 152, 92, 0.34);
    background: rgba(255, 252, 245, 0.88);
    color: #2b352f;
    font-size: 12px;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
    transition: transform 0.15s ease, opacity 0.15s ease, background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }
  .iat-btn:hover:not(:disabled) {
    border-color: #3f6659;
    background: #ffffff;
  }
  .iat-btn:disabled {
    opacity: 0.42;
    cursor: not-allowed;
  }
  .iat-gold-outline {
    border-color: rgba(182, 152, 92, 0.62);
    color: #7c5c1f;
    background: rgba(201, 169, 106, 0.16);
  }
  .iat-primary {
    background: #3f6659;
    border-color: #3f6659;
    color: #f6f1e7;
  }
  .iat-primary:hover:not(:disabled) {
    background: #335449;
    border-color: #335449;
  }
  .iat-close {
    background: rgba(246, 241, 231, 0.72);
    border-color: rgba(63, 102, 89, 0.2);
    color: #5b635d;
  }
  .iat-body {
    position: relative;
    background: #faf7f0;
    min-height: 0;
  }
  .iat-loading {
    width: 100%;
    height: 100%;
    display: grid;
    place-items: center;
    background:
      linear-gradient(180deg, rgba(246, 241, 231, 0.92), rgba(246, 241, 231, 0.96)),
      url('/assets/xuanji_modal_ribbon.jpg') center/cover no-repeat;
    color: #3f6659;
    font-size: 14px;
    font-weight: 600;
  }
  .iat-loading-box {
    text-align: center;
    max-width: 420px;
    padding: 24px;
    display: grid;
    gap: 10px;
    justify-items: center;
  }
  .iat-loading-box p {
    margin: 0;
    color: #6b6456;
    font-size: 13px;
    font-weight: 400;
  }
  .iat-frame {
    width: 100%;
    height: 100%;
    border: none;
    background: #faf7f0;
  }
  .iat-toast {
    position: absolute;
    left: 50%;
    bottom: 18px;
    transform: translateX(-50%);
    padding: 8px 16px;
    border-radius: 999px;
    background: rgba(31, 42, 36, 0.92);
    color: #f6f1e7;
    font-size: 12px;
    font-weight: 600;
    box-shadow: 0 8px 24px rgba(24, 32, 28, 0.24);
    pointer-events: none;
  }
  .iat-shell.is-night {
    background: #161c1a;
    border-color: rgba(201, 169, 106, 0.36);
  }
  .iat-shell.is-night .iat-bar {
    background:
      linear-gradient(90deg, rgba(22, 28, 26, 0.94), rgba(28, 36, 33, 0.9)),
      url('/assets/xuanji_modal_ribbon.jpg') center/cover no-repeat;
    border-bottom-color: rgba(201, 169, 106, 0.24);
  }
  .iat-shell.is-night .iat-title { color: #f1e6cf; }
  .iat-shell.is-night .iat-star,
  .iat-shell.is-night .iat-btn,
  .iat-shell.is-night .iat-themes {
    background: rgba(31, 40, 36, 0.9);
    border-color: rgba(201, 169, 106, 0.28);
    color: #e6dac0;
  }
  .iat-shell.is-night .iat-chip { color: #b6ab96; }
  .iat-shell.is-night .iat-chip.active { background: #c9a96a; color: #161c1a; }
  .iat-shell.is-night .iat-primary { background: #3f6659; border-color: #558474; color: #f6f1e7; }
  .iat-shell.is-night .iat-body,
  .iat-shell.is-night .iat-frame { background: #141917; }
  @media (max-width: 640px) {
    .iat-backdrop { padding: 6px; }
    .iat-shell { height: 94vh; border-radius: 12px; }
    .iat-themes { order: 10; width: 100%; justify-content: space-between; }
    .iat-chip { flex: 1; text-align: center; }
  }
</style>
