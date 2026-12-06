<script lang="ts">
  import type { RustSkillReport, SystemDashboardResponse } from "./api";

  export let systemDashboard: SystemDashboardResponse | null = null;
  export let rustSkillCore: RustSkillReport | null = null;
  export let connected: boolean = false;
</script>

<section class="muse-panel" aria-label="技能与能力中心">
  <header class="muse-panel-header">
    <div>
      <h3>技能与能力中心 · Python 6 阶段生命周期 & Rust 强契约</h3>
      <p class="sub">统一展示 Muse 本地能力注册表与 Rust `muse-skill-core` 实时健康探测</p>
    </div>
    <span class="badge {rustSkillCore?.available && rustSkillCore?.ok ? 'ok' : 'warn'}">
      Rust 引擎: {rustSkillCore?.available ? (rustSkillCore.ok ? "在线" : "异常") : "未探测"}
    </span>
  </header>

  {#if !connected || !systemDashboard}
    <p class="empty-state">能力中心数据未加载。</p>
  {:else}
    {@const caps = systemDashboard.local_capabilities}
    {@const items = caps?.items ?? []}
    <div class="metrics-grid">
      <div class="metric-card">
        <span class="label">Python 已登记能力</span>
        <strong>{caps?.count ?? items.length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Ready / Runnable</span>
        <strong>{items.filter((i) => i.status === "ready" || i.status === "runnable" || i.status === "production").length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Unverified</span>
        <strong>{items.filter((i) => i.status === "unverified").length}</strong>
      </div>
      <div class="metric-card">
        <span class="label">Rust 注册技能数</span>
        <strong>{rustSkillCore?.skills?.length ?? 0}</strong>
      </div>
    </div>

    {#if rustSkillCore?.skills && rustSkillCore.skills.length > 0}
      <ul class="skill-list">
        {#each rustSkillCore.skills as sk (sk.id)}
          <li>
            <span><strong>{sk.id}</strong> <small>v{sk.version}</small></span>
            <span class="skill-meta">
              {sk.resource_class ?? "cpu"} · {sk.status}
              {#if sk.blocked_reason}（{sk.blocked_reason}）{/if}
            </span>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(63, 168, 140, 0.28);
    border-radius: 10px;
    background: rgba(14, 17, 24, 0.85);
    margin-bottom: 1rem;
  }
  .muse-panel-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-bottom: 0.75rem;
  }
  .muse-panel-header h3 { margin: 0; }
  .sub { margin: 0.2rem 0 0; font-size: 0.8rem; opacity: 0.75; }
  .metrics-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(115px, 1fr));
    gap: 0.5rem;
    margin-bottom: 0.75rem;
  }
  .metric-card {
    padding: 0.55rem 0.65rem;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.04);
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }
  .label { font-size: 0.75rem; opacity: 0.75; }
  .skill-list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.35rem;
  }
  .skill-list li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    padding: 0.35rem 0.55rem;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 4px;
    font-size: 0.83rem;
  }
  .skill-meta { font-size: 0.78rem; opacity: 0.85; }
  .badge.ok { color: #3fa88c; font-size: 0.8rem; }
  .badge.warn { color: #d4a359; font-size: 0.8rem; }
  .empty-state { font-size: 0.85rem; opacity: 0.75; margin: 0; }
</style>
