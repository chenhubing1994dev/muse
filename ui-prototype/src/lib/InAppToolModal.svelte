<script lang="ts">
  export interface ModalToolItem {
    title: string;
    url: string;
    downloadUrl?: string;
    copyText?: string;
  }

  let {
    open = false,
    items = [] as ModalToolItem[],
    activeIndex = 0,
    onClose = () => {},
    onSelect = (_idx: number) => {},
  }: {
    open: boolean;
    items: ModalToolItem[];
    activeIndex: number;
    onClose: () => void;
    onSelect: (idx: number) => void;
  } = $props();

  let copied = $state(false);
  const current = $derived(items[activeIndex] ?? items[0] ?? null);

  function handleKeydown(e: KeyboardEvent) {
    if (!open) return;
    if (e.key === "Escape") onClose();
    if (e.key === "ArrowLeft" && activeIndex > 0) onSelect(activeIndex - 1);
    if (e.key === "ArrowRight" && activeIndex < items.length - 1) onSelect(activeIndex + 1);
  }

  async function copyCurrent() {
    const text = current?.copyText?.trim();
    if (!text) return;
    try {
      await navigator.clipboard?.writeText(text);
      copied = true;
      setTimeout(() => (copied = false), 1800);
    } catch {
      copied = false;
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

{#if open && current}
  <div class="iat-backdrop" role="dialog" aria-modal="true" aria-label={current.title}>
    <div class="iat-shell">
      <header class="iat-bar">
        <div class="iat-title-wrap">
          <strong class="iat-title">{current.title}</strong>
          {#if items.length > 1}
            <span class="iat-count">{activeIndex + 1} / {items.length}</span>
          {/if}
        </div>
        <div class="iat-actions">
          {#if items.length > 1}
            <button
              type="button"
              class="iat-btn"
              disabled={activeIndex <= 0}
              onclick={() => onSelect(activeIndex - 1)}
            >← 上一项</button>
            <button
              type="button"
              class="iat-btn"
              disabled={activeIndex >= items.length - 1}
              onclick={() => onSelect(activeIndex + 1)}
            >下一项 →</button>
          {/if}
          {#if current.copyText}
            <button type="button" class="iat-btn iat-primary" onclick={copyCurrent}>
              {copied ? "✓ 已复制" : "一键复制"}
            </button>
          {/if}
          {#if current.downloadUrl}
            <a class="iat-btn" href={current.downloadUrl} download>保存/下载</a>
          {/if}
          <a class="iat-btn" href={current.url} target="_blank" rel="noreferrer">全屏打开</a>
          <button type="button" class="iat-btn iat-close" onclick={onClose}>关闭</button>
        </div>
      </header>
      <div class="iat-body">
        <iframe title={current.title} src={current.url} class="iat-frame"></iframe>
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
    width: min(1180px, 96vw);
    height: min(860px, 92vh);
    background: #ffffff;
    color: #0f172a;
    border-radius: 16px;
    overflow: hidden;
    display: grid;
    grid-template-rows: auto 1fr;
    box-shadow: 0 24px 64px rgba(15, 23, 42, 0.28);
    border: 1px solid #e2e8f0;
  }
  .iat-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 16px;
    background: #f8fafc;
    border-bottom: 1px solid #e2e8f0;
  }
  .iat-title-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
  }
  .iat-title {
    font-size: 15px;
    color: #0f172a;
  }
  .iat-count {
    font-size: 12px;
    color: #64748b;
    padding: 2px 8px;
    border-radius: 999px;
    background: #e2e8f0;
  }
  .iat-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .iat-btn {
    padding: 6px 11px;
    border-radius: 8px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
    color: #0f172a;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
  }
  .iat-btn:hover:not(:disabled) {
    background: #f1f5f9;
  }
  .iat-btn:disabled {
    opacity: 0.4;
    cursor: not-allowed;
  }
  .iat-primary {
    background: #2563eb;
    border-color: #2563eb;
    color: #ffffff;
  }
  .iat-primary:hover {
    background: #1d4ed8 !important;
  }
  .iat-close {
    border-color: #fca5a5;
    color: #b91c1c;
  }
  .iat-body {
    width: 100%;
    height: 100%;
    background: #f6f8fb;
  }
  .iat-frame {
    width: 100%;
    height: 100%;
    border: 0;
    background: #ffffff;
  }
</style>
