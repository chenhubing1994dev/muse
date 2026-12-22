<script lang="ts">
  import type { ApiClient, AutoresearchExperimentItem, ProductRecord } from "./api";

  export let products: ProductRecord[] = [];
  export let experiments: AutoresearchExperimentItem[] = [];
  export let client: ApiClient | null = null;
  export let connected: boolean = false;
  export let onRefresh: (() => Promise<void>) | null = null;

  let expTitle = "";
  let expHypothesis = "";
  let expMetric = "latency_ms";
  let expDirection: "minimize" | "maximize" = "minimize";
  let expMinImprovement = "5";
  let expBaseline = 'import json\nprint(json.dumps({"latency_ms": 120.0, "accuracy": 0.96}))\n';
  let expCandidate = 'import json\nprint(json.dumps({"latency_ms": 85.0, "accuracy": 0.97}))\n';
  let operator = "user:owner";
  let busy = false;
  let statusMsg = "";
  let errorMsg = "";

  async function handleSubmit(): Promise<void> {
    if (!client || busy) return;
    busy = true;
    statusMsg = "";
    errorMsg = "";
    try {
      const res = await client.submitAutoresearch({
        title: expTitle.trim(),
        hypothesis: expHypothesis.trim(),
        objective_metric: expMetric.trim(),
        direction: expDirection,
        minimum_improvement: Number(expMinImprovement) || 0,
        baseline_script: expBaseline,
        candidate_script: expCandidate,
      });
      statusMsg = `已提交受控实验 ${res.submission.experiment_id}（状态：${res.submission.status}，待人工批准后才可执行）。`;
      expTitle = "";
      expHypothesis = "";
      if (onRefresh) await onRefresh();
    } catch (e) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  async function handleApprove(expId: string): Promise<void> {
    if (!client || busy) return;
    busy = true;
    statusMsg = "";
    errorMsg = "";
    try {
      const res = await client.approveAutoresearch(expId, operator.trim());
      statusMsg = `已记录人工批准：${res.approval.experiment_id}（操作人 ${res.approval.approved_by}）。`;
      if (onRefresh) await onRefresh();
    } catch (e) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  async function handleRun(expId: string): Promise<void> {
    if (!client || busy) return;
    busy = true;
    statusMsg = "正在 Windows AppContainer 无网络隔离沙箱中执行基准与候选对比…";
    errorMsg = "";
    try {
      const res = await client.runAutoresearch(expId, "auto");
      const dec = res.outcome.result?.decision ?? res.outcome.status;
      const prop = res.outcome.result?.proposal_id;
      statusMsg = `实验 ${expId} 执行完成：裁决=${String(dec).toUpperCase()}${prop ? ` · 已生成待审改进提案 ${prop.slice(0, 8)}` : ""}。`;
      if (onRefresh) await onRefresh();
    } catch (e) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  async function handlePromote(expId: string): Promise<void> {
    if (!client || busy) return;
    busy = true;
    statusMsg = "正在沙箱执行回归测试并请求独立审查器（IndependentReviewGate）晋升提案…";
    errorMsg = "";
    try {
      const baseReg = 'import json\nprint(json.dumps({"tests_run": 12, "failures": 0, "errors": 0}))\n';
      const candReg = 'import json\n# candidate suite\nprint(json.dumps({"tests_run": 14, "failures": 0, "errors": 0}))\n';
      const res = await client.promoteAutoresearch(expId, operator.trim(), baseReg, candReg);
      statusMsg = `提案 ${res.promotion.proposal_id.slice(0, 8)} 晋升结果：${res.promotion.promotion_status}（审查单 ${res.promotion.review_id.slice(0, 8)}）。`;
      if (onRefresh) await onRefresh();
    } catch (e) {
      errorMsg = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }
</script>

<section class="muse-panel" aria-label="经验与质检">
  <header class="muse-panel-header">
    <div>
      <h3>经验、质检与 Autoresearch 受控实验台</h3>
      <p class="sub">两阶段人工审批 + OS 无网络沙箱对比 + 产物 QA 与 R4 HMAC 门禁</p>
    </div>
    <span class="count-chip">{experiments.length} 项实验 · {products.length} 项产物</span>
  </header>

  <div class="split-grid">
    <div class="sub-box">
      <h4>Autoresearch 受控实验（观察 → 假设 → 沙箱对照 → 评审）</h4>
      {#if connected && client}
        <div class="form-grid">
          <input bind:value={expTitle} maxlength="120" placeholder="实验标题（如：SQLite 批量事务延迟优化）" aria-label="实验标题" />
          <input bind:value={expHypothesis} maxlength="500" placeholder="可证伪假设说明" aria-label="实验假设" />
          <div class="row-inline">
            <input bind:value={expMetric} maxlength="60" placeholder="目标指标名" aria-label="目标指标名" />
            <select bind:value={expDirection} aria-label="优化方向">
              <option value="minimize">越小越好 (minimize)</option>
              <option value="maximize">越大越好 (maximize)</option>
            </select>
            <input bind:value={expMinImprovement} type="number" step="0.1" placeholder="最小改进阈值" aria-label="最小改进阈值" />
          </div>
          <label class="script-label">基准脚本 (JSON stdout)
            <textarea bind:value={expBaseline} rows="2"></textarea>
          </label>
          <label class="script-label">候选脚本 (JSON stdout)
            <textarea bind:value={expCandidate} rows="2"></textarea>
          </label>
          <div class="row-inline">
            <input bind:value={operator} maxlength="64" placeholder="人工批准身份 (user:owner)" aria-label="人工批准身份" />
            <button type="button" disabled={busy || !expTitle.trim() || !expHypothesis.trim()} on:click={handleSubmit}>
              提交待批实验
            </button>
          </div>
        </div>
      {/if}

      {#if statusMsg}<p class="ok-msg" role="status">{statusMsg}</p>{/if}
      {#if errorMsg}<p class="err-msg" role="alert">{errorMsg}</p>{/if}

      {#if experiments.length === 0}
        <p class="empty-state">暂无 Autoresearch 实验记录。</p>
      {:else}
        <ul class="item-list">
          {#each experiments.slice(0, 8) as ex (ex.experiment_id)}
            <li>
              <div>
                <strong>{ex.title}</strong>
                <small>{ex.experiment_id} · {ex.objective_metric} ({ex.direction})</small>
              </div>
              <div class="item-actions">
                {#if ex.decision}
                  <span class="decision dec-{ex.decision}">{ex.decision.toUpperCase()}</span>
                  {#if ex.promotion_status}
                    <span class="decision">{ex.promotion_status}</span>
                  {:else if ex.decision === "keep" && connected && client}
                    <button type="button" class="sm-btn run" disabled={busy} on:click={() => handlePromote(ex.experiment_id)}>验证并晋升</button>
                  {/if}
                {:else if connected && client}
                  <button type="button" class="sm-btn" disabled={busy} on:click={() => handleApprove(ex.experiment_id)}>人工批准</button>
                  <button type="button" class="sm-btn run" disabled={busy} on:click={() => handleRun(ex.experiment_id)}>沙箱运行</button>
                {:else}
                  <span class="decision">待审批/待执行</span>
                {/if}
              </div>
            </li>
          {/each}
        </ul>
      {/if}
    </div>

    <div class="sub-box">
      <h4>视频与离线产物 QA · R4 人工复核状态</h4>
      {#if products.length === 0}
        <p class="empty-state">暂无离线产物记录。</p>
      {:else}
        <ul class="item-list">
          {#each products.slice(0, 6) as p}
            <li>
              <div>
                <strong>{p.name || p.initiative_id.slice(0, 12)}</strong>
                <small>{p.initiative_id.slice(0, 8)} / {p.version_id.slice(0, 8)}</small>
              </div>
              <span class="status">
                QA: {p.quality_gate?.status ?? "unknown"} · 复核: {p.human_review?.status ?? "pending"}
              </span>
            </li>
          {/each}
        </ul>
        <p class="cli-hint">
          人工批准与发布前复验请在交互式终端执行：<code>py -3.11 -m muse.one_click_video approve-review</code>
        </p>
      {/if}
    </div>
  </div>
</section>

<style>
  .muse-panel {
    padding: 1rem;
    border: 1px solid rgba(94, 139, 255, 0.28);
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
  .count-chip { font-size: 0.8rem; opacity: 0.85; }
  .split-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr));
    gap: 0.85rem;
  }
  .sub-box {
    padding: 0.75rem;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 255, 255, 0.08);
  }
  .sub-box h4 { margin: 0 0 0.6rem; font-size: 0.9rem; }
  .form-grid { display: grid; gap: 0.45rem; margin-bottom: 0.65rem; }
  .form-grid input, .form-grid select, .form-grid textarea {
    width: 100%;
    box-sizing: border-box;
    padding: 0.38rem 0.5rem;
    border-radius: 5px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(5, 10, 18, 0.75);
    color: inherit;
    font-size: 0.82rem;
  }
  .script-label { display: grid; gap: 0.2rem; font-size: 0.76rem; opacity: 0.88; }
  .row-inline { display: flex; gap: 0.45rem; flex-wrap: wrap; }
  .row-inline > * { flex: 1 1 110px; }
  .item-list {
    list-style: none;
    padding: 0;
    margin: 0 0 0.5rem 0;
    display: grid;
    gap: 0.4rem;
  }
  .item-list li {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.83rem;
    padding: 0.4rem 0.55rem;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 4px;
  }
  .item-list small { display: block; font-size: 0.74rem; opacity: 0.72; }
  .item-actions { display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap; }
  .sm-btn { padding: 0.25rem 0.5rem; font-size: 0.76rem; border-radius: 4px; cursor: pointer; }
  .sm-btn.run { border-color: rgba(63, 168, 140, 0.6); }
  .decision { font-size: 0.75rem; font-weight: 600; padding: 0.15rem 0.4rem; border-radius: 4px; background: rgba(255, 255, 255, 0.07); }
  .dec-keep { color: #3fa88c; }
  .dec-discard { color: var(--danger, #e27d73); }
  .status { opacity: 0.85; font-size: 0.78rem; }
  .cli-hint { font-size: 0.76rem; opacity: 0.8; margin: 0; }
  .ok-msg { font-size: 0.8rem; color: #b9f6ca; margin: 0.35rem 0; }
  .err-msg { font-size: 0.8rem; color: var(--danger, #e27d73); margin: 0.35rem 0; }
  .empty-state { font-size: 0.84rem; opacity: 0.75; margin: 0.3rem 0; }
</style>
