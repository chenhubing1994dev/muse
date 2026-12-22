<script lang="ts">
  import { draftDagPlan, previewDagPlan, type DagPlanPreviewResponse, type DagPlanStepInput } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let externalPlan: { plan_id: string; steps: DagPlanStepInput[] } | null = null;
  export let liveGpuState: "free" | "busy" | "unknown" | null = null;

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
    draftMeta = null;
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

  let viewMode: "waves" | "timeline" = "waves";
  let mermaidCopied = false;
  const RESOURCE_ORDER: Array<"cpu" | "io" | "network" | "gpu"> = ["cpu", "io", "network", "gpu"];

  function updatePayload(mutator: (payload: { plan_id?: string; steps: DagPlanStepInput[] }) => boolean): void {
    let payload: { plan_id?: string; steps: DagPlanStepInput[] };
    try {
      payload = JSON.parse(jsonText);
      if (!Array.isArray(payload.steps)) payload.steps = [];
    } catch (err) {
      errorMsg = `JSON 格式有误：${err instanceof Error ? err.message : String(err)}`;
      return;
    }
    if (!mutator(payload)) return;
    jsonText = JSON.stringify(payload, null, 2);
    errorMsg = "";
    void runPreview();
  }

  function removeStep(key: string): void {
    updatePayload((payload) => {
      if (payload.steps.length <= 1) {
        errorMsg = "至少保留 1 个步骤";
        return false;
      }
      payload.steps = payload.steps
        .filter((s) => s.key !== key)
        .map((s) => {
          if (!Array.isArray(s.depends_on) || !s.depends_on.includes(key)) return s;
          const nextDeps = s.depends_on.filter((d) => d !== key);
          return nextDeps.length > 0 ? { ...s, depends_on: nextDeps } : { ...s, depends_on: undefined };
        });
      return true;
    });
  }

  function cycleStepResource(key: string): void {
    updatePayload((payload) => {
      payload.steps = payload.steps.map((s) => {
        if (s.key !== key) return s;
        const cur = (s.resource || "cpu") as "cpu" | "io" | "network" | "gpu";
        const next = RESOURCE_ORDER[(RESOURCE_ORDER.indexOf(cur) + 1) % RESOURCE_ORDER.length];
        return { ...s, resource: next };
      });
      return true;
    });
  }

  function toggleStepCost(key: string): void {
    updatePayload((payload) => {
      payload.steps = payload.steps.map((s) => {
        if (s.key !== key) return s;
        const next = s.cost === "cloud_paid" ? "local_free" : "cloud_paid";
        return { ...s, cost: next };
      });
      return true;
    });
  }

  async function copyMermaid(): Promise<void> {
    try {
      const payload = JSON.parse(jsonText) as { plan_id?: string; steps?: DagPlanStepInput[] };
      const crit = new Set(result?.critical_path || []);
      const lines = ["flowchart LR"];
      for (const s of payload.steps || []) {
        const res = (s.resource || "cpu").toUpperCase();
        const tag = s.cost === "cloud_paid" ? " · 付费" : "";
        const id = s.key.replace(/[^a-zA-Z0-9_]/g, "_");
        lines.push(`  ${id}["${s.key} (${res}${tag})"]`);
        for (const dep of s.depends_on || []) {
          lines.push(`  ${dep.replace(/[^a-zA-Z0-9_]/g, "_")} --> ${id}`);
        }
        if (crit.has(s.key)) {
          lines.push(`  style ${id} stroke:#f59e0b,stroke-width:2.5px`);
        }
      }
      await navigator.clipboard.writeText(lines.join("\n"));
      mermaidCopied = true;
      setTimeout(() => (mermaidCopied = false), 1600);
    } catch (err) {
      errorMsg = `无法生成 Mermaid：${err instanceof Error ? err.message : String(err)}`;
    }
  }

  let goalText = "";
  let drafting = false;
  let useLocalLlm = false;
  let draftMeta: { engine?: string; matched_tags: string[]; rationale: string } | null = null;
  let draftPackCopied = false;

  async function generateFromGoal(): Promise<void> {
    const goal = goalText.trim();
    if (!goal) {
      errorMsg = "请输入一句工作流目标";
      return;
    }
    errorMsg = "";
    drafting = true;
    try {
      const resp = await draftDagPlan(baseUrl, token, {
        goal,
        use_llm: useLocalLlm,
        cpu_slots: cpuSlots,
        gpu_state: gpuState,
        hard_cap: hardCap,
      });
      activePresetId = "custom";
      jsonText = JSON.stringify({ plan_id: resp.draft.plan_id, steps: resp.draft.steps }, null, 2);
      draftMeta = { engine: resp.draft.engine, matched_tags: resp.draft.matched_tags, rationale: resp.draft.rationale };
      result = resp.preview;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      drafting = false;
    }
  }

  async function copyCommanderDraft(): Promise<void> {
    try {
      const payload = JSON.parse(jsonText) as { plan_id?: string; steps?: DagPlanStepInput[] };
      const pack = {
        mode: "draft_only",
        approval_required: true,
        plan_id: payload.plan_id || "draft",
        steps: payload.steps || [],
        summary: result
          ? {
              total_steps: result.total_steps,
              wave_count: result.wave_count,
              estimated_rounds: result.estimated_rounds,
              critical_path: result.critical_path,
              paid_excluded_steps: result.paid_excluded_steps,
            }
          : null,
      };
      await navigator.clipboard.writeText(JSON.stringify(pack, null, 2));
      draftPackCopied = true;
      setTimeout(() => (draftPackCopied = false), 1600);
    } catch (err) {
      errorMsg = `无法复制草稿包：${err instanceof Error ? err.message : String(err)}`;
    }
  }

  const SAVED_KEY = "muse.dag.saved_drafts.v1";
  const QUICK_GOALS = [
    "研究本地大模型量化，做一条带字幕和封面的粤语短视频并打包",
    "八字九宫灵境配音封面与交付打包，可选云端润色",
  ];

  interface SavedDraft {
    id: string;
    label: string;
    jsonText: string;
    steps: number;
    waves: number;
  }

  let savedDrafts: SavedDraft[] = [];
  if (typeof window !== "undefined") {
    try {
      const raw = window.localStorage.getItem(SAVED_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) savedDrafts = parsed.slice(0, 6);
      }
    } catch {
      savedDrafts = [];
    }
  }

  function persistDrafts(next: SavedDraft[]): void {
    savedDrafts = next.slice(0, 6);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(SAVED_KEY, JSON.stringify(savedDrafts));
      } catch {
        // Ignore quota / privacy mode storage errors.
      }
    }
  }

  function saveCurrentDraft(): void {
    try {
      const payload = JSON.parse(jsonText) as { plan_id?: string; steps?: DagPlanStepInput[] };
      const label = (payload.plan_id || "custom").slice(0, 22);
      const entry: SavedDraft = {
        id: `${Date.now()}`,
        label,
        jsonText,
        steps: Array.isArray(payload.steps) ? payload.steps.length : 0,
        waves: result?.wave_count ?? 0,
      };
      persistDrafts([entry, ...savedDrafts.filter((d) => d.label !== label)]);
    } catch (err) {
      errorMsg = `无法收藏：${err instanceof Error ? err.message : String(err)}`;
    }
  }

  function loadSavedDraft(draft: SavedDraft): void {
    activePresetId = "custom";
    draftMeta = null;
    jsonText = draft.jsonText;
    errorMsg = "";
    void runPreview();
  }

  function deleteSavedDraft(id: string): void {
    persistDrafts(savedDrafts.filter((d) => d.id !== id));
  }

  function useQuickGoal(text: string): void {
    goalText = text;
    void generateFromGoal();
  }

  function pruneRedundantEdges(): void {
    const edges = result?.redundant_edges;
    if (!edges || edges.length === 0) return;
    const dropMap = new Map<string, Set<string>>();
    for (const [src, dst] of edges) {
      if (!dropMap.has(dst)) dropMap.set(dst, new Set());
      dropMap.get(dst)!.add(src);
    }
    updatePayload((payload) => {
      payload.steps = payload.steps.map((s) => {
        const drop = dropMap.get(s.key);
        if (!drop || !Array.isArray(s.depends_on)) return s;
        const kept = s.depends_on.filter((d) => !drop.has(d));
        return kept.length > 0 ? { ...s, depends_on: kept } : { ...s, depends_on: undefined };
      });
      return true;
    });
  }

  let lastExternalKey = "";
  $: if (externalPlan && externalPlan.steps.length > 0) {
    const key = `${externalPlan.plan_id}:${externalPlan.steps.map((s) => s.key).join(",")}`;
    if (key !== lastExternalKey) {
      lastExternalKey = key;
      activePresetId = "custom";
      draftMeta = {
        engine: "offline",
        matched_tags: ["Commander 计划导入"],
        rationale: `已从 Super Agent 导入 ${externalPlan.steps.length} 个步骤，自动按依赖与资源预演。`,
      };
      jsonText = JSON.stringify({ plan_id: externalPlan.plan_id, steps: externalPlan.steps }, null, 2);
      errorMsg = "";
      void runPreview();
    }
  }

  function applyLiveGpu(): void {
    if (!liveGpuState) return;
    gpuState = liveGpuState;
    void runPreview();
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

  <div class="goal-bar" aria-label="一句话生成工作流">
    <input
      type="text"
      class="goal-input"
      placeholder="输入目标一键编排，例如：研究本地大模型量化，做一条带字幕和封面的粤语短视频并打包"
      bind:value={goalText}
      on:keydown={(e) => e.key === "Enter" && generateFromGoal()}
    />
    <label class="llm-toggle" title="启用本地 Qwen4 (127.0.0.1:8080) 增强编排，不可用时自动无感回退离线引擎">
      <input type="checkbox" bind:checked={useLocalLlm} />
      <span>Qwen4</span>
    </label>
    <button type="button" class="btn-draft" on:click={generateFromGoal} disabled={drafting}>
      {drafting ? "编排中…" : "智能编排"}
    </button>
  </div>

  <div class="quick-goals" aria-label="灵感示例">
    {#each QUICK_GOALS as q}
      <button type="button" class="qg-chip" on:click={() => useQuickGoal(q)}>✨ {q}</button>
    {/each}
  </div>

  {#if draftMeta}
    <div class="draft-note">
      <span class="draft-tags">
        {#if draftMeta.engine === "local_llm"}
          <span class="d-tag d-tag-llm">本地 Qwen4</span>
        {:else if draftMeta.engine === "offline_fallback"}
          <span class="d-tag d-tag-fb">离线回退</span>
        {/if}
        {#each draftMeta.matched_tags as tag}
          <span class="d-tag">{tag}</span>
        {/each}
      </span>
      <span>{draftMeta.rationale}</span>
    </div>
  {/if}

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
    <button type="button" class="chip chip-ghost" on:click={copyMermaid}>
      {mermaidCopied ? "已复制流程图" : "复制 Mermaid"}
    </button>
    <button type="button" class="chip chip-ghost" on:click={copyCommanderDraft}>
      {draftPackCopied ? "已复制草稿包" : "复制审批草稿"}
    </button>
    <button type="button" class="chip chip-save" on:click={saveCurrentDraft}>
      ★ 收藏方案
    </button>
    <button type="button" class="chip chip-ghost-plain" on:click={() => (showEditor = !showEditor)}>
      {showEditor ? "收起 JSON" : "编辑 JSON"}
    </button>
  </div>

  {#if savedDrafts.length > 0}
    <div class="saved-row" aria-label="本地收藏草稿">
      <span class="saved-label">已收藏：</span>
      {#each savedDrafts as d}
        <span class="saved-pill">
          <button type="button" class="saved-load" on:click={() => loadSavedDraft(d)}>
            {d.label} ({d.steps}步/{d.waves}波)
          </button>
          <button type="button" class="saved-del" aria-label="删除收藏 {d.label}" on:click={() => deleteSavedDraft(d.id)}>×</button>
        </span>
      {/each}
    </div>
  {/if}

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
    {#if liveGpuState}
      <button type="button" class="chip chip-live" on:click={applyLiveGpu} title="来自 Wan 2.1 本机实时遥测">
        同步本机 GPU：{liveGpuState}
      </button>
    {/if}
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

    {#if (result.bottlenecks && result.bottlenecks.length > 0) || (result.redundant_edges && result.redundant_edges.length > 0) || (result.gpu_state !== "free" && result.gpu_steps.length > 0 && typeof result.what_if_gpu_free_rounds === "number")}
      <div class="bottlenecks-box" role="note" aria-label="调度瓶颈诊断">
        {#each result.bottlenecks || [] as hint}
          <span>⚡ {hint}</span>
        {/each}
        {#if result.gpu_state !== "free" && result.gpu_steps.length > 0 && typeof result.what_if_gpu_free_rounds === "number"}
          <span>💡 What-If：若 GPU 切为 free，可解锁 {result.gpu_steps.join(", ")}（预计 {result.what_if_gpu_free_rounds} 轮完成）</span>
        {/if}
        {#if result.redundant_edges && result.redundant_edges.length > 0}
          <span class="prune-row">
            🧹 检测到冗余依赖：{result.redundant_edges.map(([a, b]) => `${a}→${b}`).join(", ")}
            <button type="button" class="prune-btn" on:click={pruneRedundantEdges}>一键精简</button>
          </span>
        {/if}
      </div>
    {/if}

    <div class="summary-strip">
      <span><strong>{result.plan_id}</strong></span>
      <span>{result.total_steps} 步 / {result.wave_count} 波</span>
      {#if typeof result.estimated_rounds === "number"}
        <span>推演轮次：<strong>{result.estimated_rounds} 轮</strong></span>
      {/if}
      <span>首波可执行：<strong>{result.first_runnable_batch.join(", ") || "（无）"}</strong></span>
      <div class="view-toggle" role="tablist" aria-label="视图切换">
        <button
          type="button"
          class="vt-btn"
          class:active={viewMode === "waves"}
          on:click={() => (viewMode = "waves")}
        >拓扑波次</button>
        <button
          type="button"
          class="vt-btn"
          class:active={viewMode === "timeline"}
          on:click={() => (viewMode = "timeline")}
        >模拟轮次</button>
      </div>
    </div>

    {#if viewMode === "timeline" && result.execution_batches}
      <div class="wave-grid">
        {#if result.execution_batches.length === 0}
          <div class="timeline-empty">当前资源约束下没有可执行轮次，请将 GPU 切为 free 或提高 CPU 槽位。</div>
        {:else}
          {#each result.execution_batches as batch}
            <div class="wave-col" class:gpu-round={batch.uses_gpu}>
              <div class="wave-title">
                第 {batch.round} 轮
                {#if batch.uses_gpu}<span class="badge badge-gpu">GPU 串行</span>{/if}
              </div>
              <div class="wave-steps">
                {#each batch.steps as stepKey}
                  {@const badge = resourceBadge(stepKey)}
                  <div class="step-card ready" class:critical={result.critical_path.includes(stepKey)}>
                    <span class="step-key">{stepKey}</span>
                    <span class="badge {badge.cls}">{badge.label}</span>
                  </div>
                {/each}
              </div>
            </div>
          {/each}
        {/if}
        {#if result.deferred_steps && result.deferred_steps.length > 0}
          <div class="wave-col deferred-col">
            <div class="wave-title">暂缓 / 阻断</div>
            <div class="wave-steps">
              {#each result.deferred_steps as stepKey}
                {@const badge = resourceBadge(stepKey)}
                <div class="step-card paid">
                  <span class="step-key">{stepKey}</span>
                  <span class="badge {badge.cls}">{badge.label}</span>
                </div>
              {/each}
            </div>
          </div>
        {/if}
      </div>
    {:else}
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
                  <button
                    type="button"
                    class="badge badge-btn {badge.cls}"
                    title="点击切换资源类型 (CPU → IO → NET → GPU)"
                    on:click={() => cycleStepResource(stepKey)}
                  >{badge.label}</button>
                  <button
                    type="button"
                    class="mini-btn"
                    title={isPaid ? "切换为本地免费" : "切换为云端付费（自动排除）"}
                    on:click={() => toggleStepCost(stepKey)}
                  >{isPaid ? "付费" : "免费"}</button>
                  <button
                    type="button"
                    class="mini-btn btn-del"
                    title="移除此步骤并自动清理依赖"
                    aria-label="移除步骤 {stepKey}"
                    on:click={() => removeStep(stepKey)}
                  >×</button>
                  {#if isCritical}
                    <span class="tag-critical">关键</span>
                  {/if}
                  {#if isReady}
                    <span class="tag-ready">可执行</span>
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
    background: var(--cyan);
    color: var(--ivory);
    font-weight: 600;
    cursor: pointer;
    transition: background-color 0.15s ease;
  }
  .btn-primary:hover:not(:disabled) {
    background: var(--cyan);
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
    border-color: var(--cyan);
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
    color: var(--ivory-2);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.8rem;
  }
  .alert-error {
    padding: 0.6rem 0.8rem;
    border-radius: 8px;
    background: rgba(239, 68, 68, 0.16);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: var(--ivory-2);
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
    color: var(--gold-hi);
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
    border-color: var(--jade);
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
  .badge-gpu { background: rgba(168, 85, 247, 0.28); color: var(--ivory-2); }
  .badge-io { background: rgba(14, 165, 233, 0.28); color: var(--ivory-2); }
  .badge-net { background: rgba(245, 158, 11, 0.28); color: var(--gold-hi); }
  .badge-cpu { background: rgba(100, 116, 139, 0.3); color: var(--ivory-2); }
  .tag-ready { font-size: 0.68rem; color: var(--jade); }
  .tag-paid { font-size: 0.68rem; color: var(--gold-hi); }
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
    color: var(--cyan);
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
    border-left: 3px solid var(--amber);
  }
  .tag-critical {
    font-size: 0.66rem;
    padding: 0.08rem 0.34rem;
    border-radius: 4px;
    background: rgba(245, 158, 11, 0.22);
    color: var(--gold-hi);
  }
  .step-deps { width: 100%; font-size: 0.7rem; opacity: 0.68; }
  .bottlenecks-box {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    padding: 0.5rem 0.7rem;
    border-radius: 8px;
    border: 1px solid rgba(245, 158, 11, 0.35);
    background: rgba(245, 158, 11, 0.08);
    color: var(--gold-hi);
    font-size: 0.78rem;
  }
  .view-toggle {
    margin-left: auto;
    display: inline-flex;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 6px;
    overflow: hidden;
  }
  .vt-btn {
    padding: 0.18rem 0.55rem;
    border: 0;
    background: transparent;
    color: inherit;
    font-size: 0.74rem;
    cursor: pointer;
    opacity: 0.75;
  }
  .vt-btn.active {
    background: rgba(59, 130, 246, 0.32);
    opacity: 1;
    font-weight: 600;
  }
  .badge-btn { border: 0; cursor: pointer; }
  .mini-btn {
    padding: 0.08rem 0.32rem;
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: transparent;
    color: inherit;
    font-size: 0.66rem;
    cursor: pointer;
    opacity: 0.78;
  }
  .mini-btn:hover { opacity: 1; }
  .btn-del:hover { border-color: var(--crimson); color: var(--crimson); }
  .gpu-round { border-color: rgba(168, 85, 247, 0.45); }
  .deferred-col { opacity: 0.72; border-style: dashed; }
  .timeline-empty { font-size: 0.82rem; opacity: 0.76; padding: 0.6rem; }
  .goal-bar {
    display: flex;
    gap: 0.5rem;
    align-items: center;
  }
  .goal-input {
    flex: 1 1 auto;
    padding: 0.45rem 0.7rem;
    border-radius: 8px;
    border: 1px solid rgba(56, 189, 248, 0.35);
    background: rgba(10, 14, 22, 0.9);
    color: inherit;
    font-size: 0.84rem;
  }
  .btn-draft {
    padding: 0.45rem 0.9rem;
    border: 0;
    border-radius: 8px;
    background: linear-gradient(135deg, var(--cyan), var(--violet));
    color: var(--ivory);
    font-weight: 600;
    font-size: 0.84rem;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn-draft:disabled { opacity: 0.6; cursor: default; }
  .draft-note {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.78rem;
    opacity: 0.88;
  }
  .draft-tags { display: inline-flex; gap: 0.3rem; flex-wrap: wrap; }
  .d-tag {
    padding: 0.1rem 0.4rem;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.2);
    color: var(--cyan);
    font-size: 0.7rem;
  }
  .quick-goals { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .qg-chip {
    padding: 0.18rem 0.55rem;
    border-radius: 999px;
    border: 1px dashed rgba(56, 189, 248, 0.35);
    background: rgba(56, 189, 248, 0.06);
    color: var(--ivory-2);
    font-size: 0.72rem;
    cursor: pointer;
  }
  .qg-chip:hover { background: rgba(56, 189, 248, 0.15); }
  .chip-save { border-color: rgba(250, 204, 21, 0.45); color: var(--gold-hi); }
  .saved-row { display: flex; flex-wrap: wrap; gap: 0.38rem; align-items: center; font-size: 0.74rem; }
  .saved-label { opacity: 0.7; }
  .saved-pill {
    display: inline-flex;
    align-items: center;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.05);
    overflow: hidden;
  }
  .saved-load, .saved-del {
    border: 0;
    background: transparent;
    color: inherit;
    font-size: 0.72rem;
    cursor: pointer;
    padding: 0.16rem 0.45rem;
  }
  .saved-del { padding: 0.16rem 0.38rem; opacity: 0.65; }
  .saved-del:hover { color: var(--crimson); opacity: 1; }
  .prune-row { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 0.45rem; }
  .prune-btn {
    padding: 0.12rem 0.45rem;
    border-radius: 5px;
    border: 1px solid rgba(245, 158, 11, 0.55);
    background: rgba(245, 158, 11, 0.2);
    color: var(--gold-hi);
    font-size: 0.7rem;
    font-weight: 600;
    cursor: pointer;
  }
  .llm-toggle {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    font-size: 0.74rem;
    opacity: 0.86;
    white-space: nowrap;
    cursor: pointer;
  }
  .d-tag-llm {
    background: linear-gradient(180deg, rgba(168, 85, 247, 0.24), rgba(126, 58, 210, 0.16));
    border: 1px solid rgba(192, 132, 252, 0.32);
    color: var(--ivory-2);
  }
  .d-tag-fb {
    background: linear-gradient(180deg, rgba(245, 158, 11, 0.2), rgba(180, 115, 10, 0.14));
    border: 1px solid rgba(251, 191, 36, 0.34);
    color: var(--gold-hi);
  }
  .chip-live {
    align-self: flex-end;
    border-color: rgba(79, 183, 154, 0.48);
    background: linear-gradient(180deg, rgba(79, 183, 154, 0.14), rgba(40, 110, 92, 0.08));
    box-shadow: inset 0 1px 0 rgba(167, 243, 208, 0.14);
    color: var(--jade);
    font-size: 0.74rem;
  }

  button:focus-visible,
  input:focus-visible,
  select:focus-visible,
  textarea:focus-visible {
    outline: 1.5px solid var(--gold-hi);
    outline-offset: 2px;
    box-shadow: var(--glow-gold);
  }
</style>
