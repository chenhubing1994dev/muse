<script lang="ts">
  import type { SystemDashboardResponse } from "./api";

  export let systemDashboard: SystemDashboardResponse | null = null;
  export let connected: boolean = false;
</script>

<section class="muse-panel" aria-label="技能与能力中心">
  <header class="muse-panel-header">
    <h3>技能与能力中心 · Python 6 阶段 & Rust 技能契约</h3>
  </header>

  {#if !connected || !systemDashboard}
    <p class="empty-state">能力中心数据未加载。</p>
  {:else}
    {@const caps = systemDashboard.local_capabilities}
    {@const items = caps?.items ?? []}
    <div class="metrics-grid">
      <div class="metric-card">
        <span class="label">已登记能力</span>
        <strong>{caps?.count ?? items.length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Ready</span>
        <strong>{items.filter((i) => i.status === "ready").length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Unverified</span>
        <strong>{items.filter((i) => i.status === "unverified").length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Missing</span>
        <strong>{items.filter((i) => i.status === "missing").length}</strong>
      </div>
    </div>
  {/if}
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(63, 168, 140, 0.28);
    border-radius: 10px;
    background: rgba(14, 17, 24, 0.85);
  }
  .muse-panel-header { margin-bottom: 0.75rem; }
  .metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
    gap: 0.5rem;
  }
  .metric-card {
    padding: 0.5rem;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }
  .label { font-size: 0.75rem; opacity: 0.75; }
  .empty-state { font-size: 0.85rem; opacity: 0.75; }
</style>
