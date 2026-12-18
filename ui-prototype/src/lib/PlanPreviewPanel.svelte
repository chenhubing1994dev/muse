<script lang="ts">
  import { previewDagPlan, type DagPlanPreviewResponse, type DagPlanStepInput } from "./api";

  export let baseUrl = "";
  export let token = "";

  interface Preset {
    id: string;
    label: string;
    plan_id: string;
    steps: DagPlanStepInput[];
  }

  const PRESETS: Preset[] = [
    {
      id: "video",
      label: "粤语短视频工厂",
      plan_id: "cantonese-video-demo",
      steps: [
        { key: "script", skill: "copy_director", resource: "cpu" },
        { key: "tts", skill: "cantonese_tts", resource: "io", depends_on: ["script"] },
        { key: "wan_video", skill: "wan21_render", resource: "gpu", depends_on: ["tts"] },
        { key: "qa_mux", skill: "video_qa_mux", resource: "cpu", depends_on: ["wan_video"] },
        { key: "cloud_polish", skill: "cloud_api", resource: "network", cost: "cloud_paid" },
      ],
    },
    {
      id: "research",
      label: "双轨深度研究",
      plan_id: "deep-research-dual",
      steps: [
        { key: "web_fetch", skill: "research_fetch", resource: "network" },
        { key: "mem_search", skill: "memory_lookup", resource: "io" },
        { key: "synthesize", skill: "research_synth", resource: "cpu", depends_on: ["web_fetch", "mem_search"] },
        { key: "wiki_audit", skill: "wiki_review", resource: "cpu", depends_on: ["synthesize"] },
      ],
    },
    {
      id: "symphony",
      label: "九宫灵境合奏",
      plan_id: "nine-palace-symphony",
      steps: [
        { key: "bazi_chart", skill: "metaphysics_bazi", resource: "cpu" },
        { key: "soundscape", skill: "audio_mix", resource: "io" },
        { key: "wan_cover", skill: "wan_cover", resource: "gpu", depends_on: ["bazi_chart"] },
        { key: "grimoire", skill: "grimoire_html", resource: "cpu", depends_on: ["bazi_chart", "soundscape"] },
        { key: "release_zip", skill: "soul_release_zip", resource: "io", depends_on: ["wan_cover", "grimoire"] },
      ],
    },
  ];

  let activePresetId = PRESETS[0].id;
  let gpuState: "free" | "busy" | "unknown" = "unknown";
  let cpuSlots = 2;
  let hardCap = 4;
  let showEditor = false;
  let jsonText = JSON.stringify({ plan_id: PRESETS[0].plan_id, steps: PRESETS[0].steps }, null, 2);

  let loading = false;
  let errorMsg = "";
  let result: DagPlanPreviewResponse | null = null;

  $: parsedMeta = (() => {
    try {
      const obj = JSON.parse(jsonText);
      const map = new Map<string, DagPlanStepInput>();
      for (const s of obj.steps || []) {
        if (s && s.key) map.set(String(s.key), s);
      }
      return map;
    } catch {
      return new Map<string, DagPlanStepInput>();
    }
  })();

  function selectPreset(preset: Preset): void {
    activePresetId = preset.id;
    jsonText = JSON.stringify({ plan_id: preset.plan_id, steps: preset.steps }, null, 2);
    errorMsg = "";
    result = null;
    void runPreview();
  }

  async function runPreview(): Promise<void> {
    errorMsg = "";
    let payload: { plan_id?: string; steps: DagPlanStepInput[] };
    try {
      payload = JSON.parse(jsonText);
    } catch (err) {
      errorMsg = `JSON 格式有误：${err instanceof Error ? err.message : String(err)}`;
      result = null;
      return;
    }
    loading = true;
    try {
      result = await previewDagPlan(baseUrl, token, {
        ...payload,
        cpu_slots: cpuSlots,
        gpu_state: gpuState,
        hard_cap: hardCap,
      });
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
      result = null;
    } finally {
      loading = false;
    }
  }

  function resourceBadge(key: string): { label: string; cls: string } {
    const step = parsedMeta.get(key);
    const res = step?.resource || "cpu";
    if (res === "gpu") return { label: "GPU", cls: "badge-gpu" };
    if (res === "io") return { label: "IO", cls: "badge-io" };
    if (res === "network") return { label: "NET", cls: "badge-net" };
    return { label: "CPU", cls: "badge-cpu" };
  }

  let copied = false;

  function buildCliCommand(): string {
    const compact = (() => {
      try {
        return JSON.stringify(JSON.parse(jsonText));
      } catch {
        return jsonText.replace(/\s+/g, " ").trim();
      }
    })();
    const escaped = compact.replace(/'/g, "'\\''");
    return `printf '%s' '${escaped}' | PYTHONPATH=src python3 -m muse.cli plan-preview --stdin --gpu-state ${gpuState} --cpu-slots ${cpuSlots} --hard-cap ${hardCap}`;
  }

  async function copyCliCommand(): Promise<void> {
    try {
      await navigator.clipboard.writeText(buildCliCommand());
      copied = true;
      setTimeout(() => (copied = false), 1600);
    } catch (err) {
      errorMsg = `无法复制剪贴板：${err instanceof Error ? err.message : String(err)}`;
    }
  }

  let newStepKey = "";
  let newStepResource: "cpu" | "io" | "network" | "gpu" = "cpu";
  let newStepDeps = "";

  function addStep(): void {
    const key = newStepKey.trim();
    if (!key) {
      errorMsg = "请先填写步骤名";
      return;
    }
    let payload: { plan_id?: string; steps: DagPlanStepInput[] };
    try {
      payload = JSON.parse(jsonText);
      if (!Array.isArray(payload.steps)) payload.steps = [];
    } catch (err) {
      errorMsg = `JSON 格式有误：${err instanceof Error ? err.message : String(err)}`;
      return;
    }
    if (payload.steps.some((s) => s.key === key)) {
      errorMsg = `步骤 "${key}" 已存在`;
      return;
    }
    const deps = newStepDeps
      .split(",")
      .map((d) => d.trim())
      .filter(Boolean);
    const step: DagPlanStepInput = {
      key,
      skill: key,
      resource: newStepResource,
      ...(deps.length > 0 ? { depends_on: deps } : {}),
    };
    payload.steps = [...payload.steps, step];
    jsonText = JSON.stringify(payload, null, 2);
    newStepKey = "";
    newStepDeps = "";
    errorMsg = "";
    void runPreview();
  }

  function stepDeps(key: string): string[] {
    return parsedMeta.get(key)?.depends_on || [];
  }
</script>

<section class="plan-preview" aria-label="DAG 调度波次预览">
  <header class="preview-header">
    <div>
      <h3>DAG 调度波次预览</h3>
      <p class="subtitle">只读预演拓扑分层、GPU 串行保护与付费步骤自动排除，不写入任务队列。</p>
    </div>
    <button type="button" class="btn-primary" on:click={runPreview} disabled={loading}>
      {loading ? "计算中…" : "立即预演"}
    </button>
  </header>

  <div class="preset-row" role="tablist" aria-label="工作流预设">
    {#each PRESETS as preset}
      <button
        type="button"
        role="tab"
        aria-selected={activePresetId === preset.id}
        class="chip"
        class:active={activePresetId === preset.id}
        on:click={() => selectPreset(preset)}
      >
        {preset.label}
      </button>
    {/each}
    <button type="button" class="chip chip-ghost" on:click={copyCliCommand}>
      {copied ? "已复制 CLI" : "复制 CLI 命令"}
    </button>
    <button type="button" class="chip chip-ghost-plain" on:click={() => (showEditor = !showEditor)}>
      {showEditor ? "收起 JSON" : "编辑 JSON"}
    </button>
  </div>

  <div class="controls">
    <label>
      <span>GPU 状态</span>
      <select bind:value={gpuState} on:change={runPreview}>
        <option value="unknown">unknown（保守阻断）</option>
        <option value="free">free（每批限 1）</option>
        <option value="busy">busy（跳过 GPU）</option>
      </select>
    </label>
    <label>
      <span>CPU 空闲槽</span>
      <input type="number" min="0" max="64" bind:value={cpuSlots} on:change={runPreview} />
    </label>
    <label>
      <span>单批上限</span>
      <input type="number" min="0" max="64" bind:value={hardCap} on:change={runPreview} />
    </label>
  </div>

  <div class="quick-add" aria-label="快捷添加步骤">
    <input
      type="text"
      class="qa-key"
      placeholder="新步骤名，如 thumb"
      bind:value={newStepKey}
      on:keydown={(e) => e.key === "Enter" && addStep()}
    />
    <select bind:value={newStepResource} aria-label="新步骤资源类型">
      <option value="cpu">CPU</option>
      <option value="io">IO</option>
      <option value="network">NET</option>
      <option value="gpu">GPU</option>
    </select>
    <input
      type="text"
      class="qa-deps"
      placeholder="依赖（逗号分隔，可空）"
      bind:value={newStepDeps}
      on:keydown={(e) => e.key === "Enter" && addStep()}
    />
    <button type="button" class="chip chip-add" on:click={addStep}>+ 添加步骤</button>
  </div>

  {#if showEditor}
    <textarea class="json-editor" rows="8" bind:value={jsonText} spellcheck="false"></textarea>
  {/if}

  {#if errorMsg}
    <div class="alert-error" role="alert">{errorMsg}</div>
  {/if}

  {#if result}
    <div class="metrics-strip" aria-label="调度关键指标">
      <div class="metric-pill">
        <span class="metric-label">加速比</span>
        <strong>{result.parallelism_ratio}x</strong>
      </div>
      <div class="metric-pill">
        <span class="metric-label">峰值并发</span>
        <strong>{result.max_wave_width}</strong>
      </div>
      <div class="metric-pill">
        <span class="metric-label">GPU 串行</span>
        <strong>{result.gpu_serial_rounds} 轮</strong>
      </div>
      <div class="metric-pill metric-path">
        <span class="metric-label">关键路径</span>
        <strong>{result.critical_path.join(" → ") || "（无）"}</strong>
      </div>
    </div>

    <div class="summary-strip">
      <span><strong>{result.plan_id}</strong></span>
      <span>{result.total_steps} 步 / {result.wave_count} 波</span>
      <span>首波可执行：<strong>{result.first_runnable_batch.join(", ") || "（无）"}</strong></span>
      {#if result.paid_excluded_steps.length > 0}
        <span class="paid-note">已排除付费：{result.paid_excluded_steps.join(", ")}</span>
      {/if}
    </div>

    <div class="wave-grid">
      {#each result.waves as wave, idx}
        <div class="wave-col">
          <div class="wave-title">第 {idx + 1} 波</div>
          <div class="wave-steps">
            {#each wave as stepKey}
              {@const badge = resourceBadge(stepKey)}
              {@const isReady = result.first_runnable_batch.includes(stepKey)}
              {@const isPaid = result.paid_excluded_steps.includes(stepKey)}
              {@const isCritical = result.critical_path.includes(stepKey)}
              <div
                class="step-card"
                class:ready={isReady}
                class:paid={isPaid}
                class:critical={isCritical}
                title={isCritical ? "位于关键路径" : undefined}
              >
                <span class="step-key">{stepKey}</span>
                <span class="badge {badge.cls}">{badge.label}</span>
                {#if isCritical}
                  <span class="tag-critical">关键</span>
                {/if}
                {#if isReady}
                  <span class="tag-ready">可执行</span>
                {:else if isPaid}
                  <span class="tag-paid">已排除</span>
                {/if}
                {#if stepDeps(stepKey).length > 0}
                  <span class="step-deps">← {stepDeps(stepKey).join(", ")}</span>
                {/if}
              </div>
            {/each}
          </div>
        </div>
      {/each}
    </div>
  {/if}
</section>

<style>
  .plan-preview {
    display: flex;
    flex-direction: column;
    gap: 0.9rem;
    padding: 1.1rem;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 14px;
    background: rgba(18, 22, 30, 0.72);
  }
  .preview-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1rem;
  }
  .preview-header h3 {
    margin: 0;
    font-size: 1.05rem;
  }
  .subtitle {
    margin: 0.25rem 0 0;
    font-size: 0.85rem;
    opacity: 0.78;
  }
  .btn-primary {
    padding: 0.48rem 0.95rem;
    border: 0;
    border-radius: 8px;
    background: #3b82f6;
    color: #fff;
    font-weight: 600;
    cursor: pointer;
    transition: background-color 0.15s ease;
  }
  .btn-primary:hover:not(:disabled) {
    background: #2563eb;
  }
  .btn-primary:disabled {
    opacity: 0.6;
    cursor: default;
  }
  .preset-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .chip {
    padding: 0.35rem 0.75rem;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 999px;
    background: transparent;
    color: inherit;
    font-size: 0.82rem;
    cursor: pointer;
    transition: border-color 0.15s ease, background-color 0.15s ease;
  }
  .chip.active {
    border-color: #60a5fa;
    background: rgba(59, 130, 246, 0.22);
  }
  .chip-ghost {
    margin-left: auto;
    opacity: 0.85;
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    gap: 0.9rem;
  }
  .controls label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    font-size: 0.8rem;
    opacity: 0.9;
  }
  .controls select,
  .controls input {
    padding: 0.35rem 0.55rem;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.18);
    background: rgba(10, 12, 18, 0.85);
    color: inherit;
  }
  .json-editor {
    width: 100%;
    padding: 0.65rem;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(10, 12, 18, 0.9);
    color: #e2e8f0;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.8rem;
  }
  .alert-error {
    padding: 0.6rem 0.8rem;
    border-radius: 8px;
    background: rgba(239, 68, 68, 0.16);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #fecaca;
    font-size: 0.85rem;
  }
  .summary-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.85rem;
    font-size: 0.84rem;
    padding: 0.5rem 0.75rem;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.05);
  }
  .paid-note {
    color: #fcd34d;
  }
  .wave-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 0.75rem;
  }
  .wave-col {
    padding: 0.65rem;
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.1);
    background: rgba(255, 255, 255, 0.03);
  }
  .wave-title {
    margin-bottom: 0.5rem;
    font-size: 0.78rem;
    font-weight: 600;
    opacity: 0.75;
  }
  .wave-steps {
    display: flex;
    flex-direction: column;
    gap: 0.45rem;
  }
  .step-card {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.35rem;
    padding: 0.45rem 0.6rem;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(15, 18, 26, 0.9);
    font-size: 0.82rem;
  }
  .step-card.ready {
    border-color: #34d399;
    box-shadow: 0 0 0 1px rgba(52, 211, 153, 0.25);
  }
  .step-card.paid {
    opacity: 0.6;
    text-decoration: line-through;
  }
  .step-key {
    font-weight: 600;
    margin-right: auto;
  }
  .badge {
    padding: 0.12rem 0.4rem;
    border-radius: 4px;
    font-size: 0.68rem;
    font-weight: 700;
  }
  .badge-gpu { background: rgba(168, 85, 247, 0.28); color: #e9d5ff; }
  .badge-io { background: rgba(14, 165, 233, 0.28); color: #bae6fd; }
  .badge-net { background: rgba(245, 158, 11, 0.28); color: #fde68a; }
  .badge-cpu { background: rgba(100, 116, 139, 0.3); color: #e2e8f0; }
  .tag-ready { font-size: 0.68rem; color: #6ee7b7; }
  .tag-paid { font-size: 0.68rem; color: #fcd34d; }
  .chip-ghost-plain { opacity: 0.85; }
  .quick-add {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
    align-items: center;
  }
  .quick-add input,
  .quick-add select {
    padding: 0.34rem 0.55rem;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(10, 12, 18, 0.85);
    color: inherit;
    font-size: 0.8rem;
  }
  .qa-key { width: 9.5rem; }
  .qa-deps { flex: 1 1 10rem; min-width: 8rem; }
  .chip-add {
    border-color: rgba(56, 189, 248, 0.45);
    color: #7dd3fc;
  }
  .metrics-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 0.55rem;
  }
  .metric-pill {
    display: inline-flex;
    align-items: baseline;
    gap: 0.4rem;
    padding: 0.34rem 0.65rem;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(255, 255, 255, 0.04);
    font-size: 0.8rem;
  }
  .metric-path {
    border-color: rgba(245, 158, 11, 0.38);
    background: rgba(245, 158, 11, 0.08);
  }
  .metric-label {
    opacity: 0.72;
    font-size: 0.74rem;
  }
  .step-card.critical {
    border-left: 3px solid #f59e0b;
  }
  .tag-critical {
    font-size: 0.66rem;
    padding: 0.08rem 0.34rem;
    border-radius: 4px;
    background: rgba(245, 158, 11, 0.22);
    color: #fde68a;
  }
  .step-deps { width: 100%; font-size: 0.7rem; opacity: 0.68; }
</style>
