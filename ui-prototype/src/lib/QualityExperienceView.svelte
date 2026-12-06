<script lang="ts">
  import type { ProductRecord } from "./api";

  export let products: ProductRecord[] = [];
</script>

<section class="muse-panel" aria-label="经验与质检">
  <header class="muse-panel-header">
    <h3>经验与质检 · 产物 QA 与 R4 人工复核门禁</h3>
  </header>

  {#if products.length === 0}
    <p class="empty-state">暂无离线产物记录。</p>
  {:else}
    <ul class="product-list">
      {#each products.slice(0, 6) as p}
        <li>
          <span>{p.initiative_id} · {p.version_id}</span>
          <span class="status">
            QA: {p.quality_gate?.status ?? "unknown"} ·
            复核: {p.human_review?.status ?? "pending"}
          </span>
        </li>
      {/each}
    </ul>
    <p class="cli-hint">
      人工批准与发布前复验请在交互式终端执行：<code>py -3.11 -m muse.one_click_video approve-review</code>
    </p>
  {/if}
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(94, 139, 255, 0.28);
    border-radius: 10px;
    background: rgba(14, 17, 24, 0.85);
  }
  .muse-panel-header { margin-bottom: 0.75rem; }
  .product-list {
    list-style: none;
    padding: 0;
    margin: 0 0 0.6rem 0;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .product-list li {
    display: flex;
    justify-content: space-between;
    font-size: 0.85rem;
    padding: 0.35rem 0.5rem;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 4px;
  }
  .status { opacity: 0.85; font-size: 0.8rem; }
  .cli-hint { font-size: 0.78rem; opacity: 0.8; margin: 0; }
  .empty-state { font-size: 0.85rem; opacity: 0.75; }
</style>
