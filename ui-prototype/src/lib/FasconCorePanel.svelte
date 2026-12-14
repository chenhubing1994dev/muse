<script lang="ts">
  import type {
    ApiClient,
    FasconCorePillars,
    FasconCoreStatusResponse,
    FasconTelemetrySummary,
  } from "./api";

  export let fasconStatus: FasconCoreStatusResponse | null = null;
  export let client: ApiClient | null = null;
  export let connected = false;
  export let onRefresh: (() => Promise<void> | void) | null = null;

  type ProbeKind = "dag" | "telemetry" | "pqc" | "phase2" | "phase3";

  interface ProbeResult {
    kind: ProbeKind;
    ok: boolean;
    title: string;
    elapsedMs: number;
    summary: string;
    detail: string;
  }

  let refreshing = false;
  let activeProbe: ProbeKind | null = null;
  let lastProbe: ProbeResult | null = null;
  let probeError = "";
  let liveTelemetryOverride: FasconTelemetrySummary | null = null;

  const PILLAR_META: Array<{ key: keyof FasconCorePillars; title: string; subtitle: string; tag: string }> = [
    { key: "dsp_7_kernels", title: "7-Kernel 原生 DSP", subtitle: "静音裁剪 · 淡入淡出 · RMS · 软限幅 · 混音 · PCM16", tag: "AVX2 / F32" },
    { key: "true_soa_telemetry_65536", title: "True-SoA 帧遥测", subtitle: "@frames[65536] 独立列连续存储 · 实时视频质检回流", tag: "SoA 64K" },
    { key: "seq_pipeline_scheduler_4096", title: "seq 7 阶段调度器", subtitle: "Commander 队列实时桥接 · ABA 防护 @jobs[4096]", tag: "@jobs 4096" },
    { key: "bump_arena_dag_validator_256", title: "bump_arena DAG 校验", subtitle: "256 节点 O(1) 零堆释放依赖环路门禁", tag: "Zero-Alloc" },
    { key: "pqc_crypto_sha3_chacha_mldsa65", title: "PQC 后量子签章", subtitle: "SHA3-256 · ChaCha20 保险库 · ML-DSA-65 清单防伪", tag: "FIPS-204" },
    { key: "sidechain_duck_mix_f64", title: "原生侧链人声闪避", subtitle: "0..4096 包络跟随自动压低 BGM + 软限幅混音", tag: "Duck-Mix" },
    { key: "frame_luma_diagnostics_u8", title: "单遍视觉亮度质检", subtitle: "单遍 uint8 直方图计算均值 / 对比度 / 分位数", tag: "1-Pass U8" },
    { key: "vector_cosine_topk_f32", title: "True-SoA 向量 Top-K", subtitle: "#[fast_math] f32 余弦相似度批扫与记忆召回", tag: "Cosine-K" },
    { key: "kg_bfs_bump_arena_256", title: "知识星图 BFS 内核", subtitle: "零拷贝 uint32 边表 · bump_arena @kg_scratch[256]", tag: "KG-BFS" },
    { key: "audio_loudness_stats_f64", title: "音频响度/真峰扫描", subtitle: "0..4096 单遍 RMS · 峰值 · 削波统计与增益校准", tag: "LUFS-Cal" },
    { key: "visual_laplacian_diff_u8", title: "清晰度与帧差切镜核", subtitle: "零分配 3×3 Laplacian 方差 + 0..4096 帧间 MAD", tag: "Lap+Diff" },
    { key: "memory_rrf_hybrid_rerank_f32", title: "记忆混合 RRF 重排", subtitle: "#[fast_math] 向量 + 词项 + 时效 + RRF 融合 Top-K", tag: "RRF-Fuse" },
    { key: "memory_simhash_dedup_u64", title: "SimHash 批量去重核", subtitle: "64-bit SWAR Popcount 汉明距离近似记忆查重", tag: "SimHash" },
  ];

  $: coreLibName = fasconStatus?.core_lib
    ? fasconStatus.core_lib.split(/[\\/]/).pop() ?? fasconStatus.core_lib
    : "未加载";

  $: readyPillarCount = fasconStatus?.pillars
    ? PILLAR_META.filter((item) => Boolean(fasconStatus?.pillars?.[item.key])).length
    : 0;

  $: scheduler = fasconStatus?.scheduler ?? null;
  $: telemetry = liveTelemetryOverride ?? fasconStatus?.telemetry ?? null;

  $: if (fasconStatus?.telemetry && liveTelemetryOverride && fasconStatus.telemetry.frames === liveTelemetryOverride.frames) {
    liveTelemetryOverride = null;
  }

  $: capacityPct = scheduler && scheduler.capacity > 0
    ? Math.min(100, Math.round((scheduler.live_jobs / scheduler.capacity) * 1000) / 10)
    : 0;

  $: stageEntries = fasconStatus?.stage_names
    ? Object.entries(fasconStatus.stage_names).sort((a, b) => Number(a[0]) - Number(b[0]))
    : [];

  async function handleRefresh(): Promise<void> {
    if (!onRefresh || refreshing) return;
    refreshing = true;
    probeError = "";
    try {
      await onRefresh();
    } finally {
      refreshing = false;
    }
  }

  async function runDagProbe(): Promise<void> {
    if (!client || activeProbe) return;
    activeProbe = "dag";
    probeError = "";
    const t0 = performance.now();
    try {
      const validEdges: Array<[number, number]> = [
        [0, 1], [1, 2], [0, 3], [2, 4], [3, 4], [4, 5], [5, 6],
      ];
      const cyclicEdges: Array<[number, number]> = [
        [0, 1], [1, 2], [2, 0],
      ];
      const [okRes, cycRes] = await Promise.all([
        client.fasconValidateDag(7, validEdges),
        client.fasconValidateDag(3, cyclicEdges),
      ]);
      const elapsedMs = performance.now() - t0;
      const passed = okRes.dag.valid === true && cycRes.dag.valid === false && cycRes.dag.reason === "cycle_detected";
      lastProbe = {
        kind: "dag",
        ok: passed,
        title: "bump_arena DAG 环路与深度实测",
        elapsedMs,
        summary: passed
          ? `7 节点一键成片菱形图通过（深度 ${okRes.dag.max_depth}），3 节点环图成功拦截（${cycRes.dag.reason}）`
          : `校验异常：正向=${okRes.dag.reason}，环路=${cycRes.dag.reason}`,
        detail: `正向 ${okRes.dag.node_count} 节点 / ${okRes.dag.edge_count} 边 -> max_depth=${okRes.dag.max_depth}；环路检测 -> valid=${String(cycRes.dag.valid)}`,
      };
    } catch (error) {
      probeError = error instanceof Error ? error.message : "DAG 自检请求失败";
    } finally {
      activeProbe = null;
    }
  }

  async function runTelemetryProbe(): Promise<void> {
    if (!client || activeProbe) return;
    activeProbe = "telemetry";
    probeError = "";
    const t0 = performance.now();
    try {
      const samplePayload = {
        rms_energy: [0.12, 0.45, 0.62, 0.58, 0.21, 0.08, 0.51, 0.74, 0.66, 0.39, 0.81, 0.24],
        motion_score: [0.05, 0.14, 0.28, 0.89, 0.19, 0.07, 0.22, 0.94, 0.35, 0.18, 0.91, 0.11],
        pitch_hz: [0, 185, 210, 198, 0, 0, 176, 224, 205, 190, 232, 0],
        flags: [0, 1, 1, 3, 0, 0, 1, 3, 1, 1, 2, 0],
        boost_speech_energy: 0.15,
      };
      const res = await client.fasconAnalyzeTelemetry(samplePayload);
      const elapsedMs = performance.now() - t0;
      liveTelemetryOverride = res.telemetry;
      lastProbe = {
        kind: "telemetry",
        ok: res.loaded === samplePayload.rms_energy.length,
        title: "True-SoA 帧遥测与掩码增强实测",
        elapsedMs,
        summary: `已载入 ${res.loaded} 帧 · 人声 ${res.telemetry.speech_count} 帧 · 切镜 ${res.telemetry.cut_count} 处 · 峰值动态 ${res.telemetry.peak_motion.toFixed(3)}`,
        detail: `total_energy=${res.telemetry.total_energy.toFixed(3)} · speech_energy=${res.telemetry.speech_energy.toFixed(3)}（已叠加 +0.15 人声掩码增强）`,
      };
      if (onRefresh) void onRefresh();
    } catch (error) {
      probeError = error instanceof Error ? error.message : "True-SoA 帧遥测自检失败";
    } finally {
      activeProbe = null;
    }
  }

  async function runPqcProbe(): Promise<void> {
    if (!client || activeProbe) return;
    activeProbe = "pqc";
    probeError = "";
    const t0 = performance.now();
    try {
      const sampleMessage = `muse-fascon-probe:${Date.now()}`;
      const [sha3Res, keypair] = await Promise.all([
        client.fasconSha3(sampleMessage),
        client.fasconMldsaKeygen(),
      ]);
      const signed = await client.fasconMldsaSign({
        secret_key_b64: keypair.secret_key_b64,
        message: sampleMessage,
        context: "muse-console-selftest-v1",
      });
      const verified = await client.fasconMldsaVerify({
        public_key_b64: keypair.public_key_b64,
        message: sampleMessage,
        signature_b64: signed.signature_b64,
        context: "muse-console-selftest-v1",
      });
      const elapsedMs = performance.now() - t0;
      const passed = verified.valid && signed.sha3_256 === sha3Res.digest_hex;
      lastProbe = {
        kind: "pqc",
        ok: passed,
        title: "SHA3-256 + ML-DSA-65 后量子闭环验真",
        elapsedMs,
        summary: passed
          ? `签名验真通过 · 公钥 ${keypair.public_key_bytes} B · 签名 ${signed.signature_bytes} B`
          : "后量子签名闭环验真未通过",
        detail: `SHA3-256 ${sha3Res.digest_hex.slice(0, 24)}… · ML-DSA-65 verify=${String(verified.valid)}`,
      };
    } catch (error) {
      probeError = error instanceof Error ? error.message : "PQC 后量子自检失败";
    } finally {
      activeProbe = null;
    }
  }

  async function runPhase2Probe(): Promise<void> {
    if (!client || activeProbe) return;
    activeProbe = "phase2";
    probeError = "";
    const t0 = performance.now();
    try {
      const [vecRes, bfsRes, duckRes] = await Promise.all([
        client.fasconVectorTopk(
          [1, 0, 0, 0],
          [
            [0.1, 0.9, 0, 0],
            [0.98, 0.2, 0, 0],
            [0.5, 0.5, 0.5, 0.5],
            [0, 0, 1, 0],
          ],
          2,
        ),
        client.fasconKgBfs(6, 0, [[0, 1], [1, 2], [2, 3], [0, 4]]),
        client.fasconDuckMix({
          voice: [0, 0, 0.45, 0.52, 0.48, 0.41, 0, 0],
          bgm: [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5],
          sample_rate: 24000,
        }),
      ]);
      const elapsedMs = performance.now() - t0;
      const topHit = vecRes.hits[0];
      const passed =
        topHit?.index === 1 &&
        bfsRes.bfs.reachable_count === 5 &&
        bfsRes.bfs.max_hops === 3 &&
        duckRes.samples === 8;
      lastProbe = {
        kind: "phase2",
        ok: passed,
        title: "Phase 2 向量 Top-K · 星图 BFS · 侧链闪避联合实测",
        elapsedMs,
        summary: passed
          ? `向量 Top-1 命中 #${topHit.index} (${topHit.score.toFixed(3)}) · 星图可达 ${bfsRes.bfs.reachable_count}/6 (最大 ${bfsRes.bfs.max_hops} 跳) · 闪避混音峰值 ${duckRes.peak_abs.toFixed(3)}`
          : "Phase 2 联合核验结果与预期不符",
        detail: `Top-K hits=${vecRes.hits.map((h) => `#${h.index}:${h.score.toFixed(3)}`).join(", ")} · BFS dist=[${bfsRes.bfs.distances.join(",")}]`,
      };
    } catch (error) {
      probeError = error instanceof Error ? error.message : "Phase 2 联合自检失败";
    } finally {
      activeProbe = null;
    }
  }

  async function runPhase3Probe(): Promise<void> {
    if (!client || activeProbe) return;
    activeProbe = "phase3";
    probeError = "";
    const t0 = performance.now();
    try {
      const [loudRes, visRes, rrfRes, dupRes] = await Promise.all([
        client.fasconAudioLoudness([0.1, -0.25, 0.42, -0.38, 0.15, -0.05, 0.31, -0.29], -16.0, 0.9),
        client.fasconVisualSharpnessDiff(
          [
            [20, 20, 20, 20],
            [20, 220, 220, 20],
            [20, 220, 220, 20],
            [20, 20, 20, 20],
          ],
          [
            [30, 30, 30, 30],
            [30, 180, 180, 30],
            [30, 180, 180, 30],
            [30, 30, 30, 30],
          ],
        ),
        client.fasconHybridRerank({
          vec_scores: [0.35, 0.94, 0.72, 0.15],
          lex_scores: [0.2, 0.85, 0.5, 0.1],
          recency_scores: [0.9, 0.8, 0.4, 0.2],
          top_k: 2,
        }),
        client.fasconSimhashDedup({
          texts: [
            "Fascon 原生内核加速 Muse 音视频与记忆检索",
            "Fascon 原生内核加速 Muse 音视频与记忆检索流程",
            "完全不相关的另一条远古天文观测日志",
          ],
          max_hamming: 18,
        }),
      ]);
      const elapsedMs = performance.now() - t0;
      const topRrf = rrfRes.hits[0];
      const passed =
        loudRes.loudness.samples === 8 &&
        visRes.sharpness_laplacian_variance > 100 &&
        topRrf?.index === 1 &&
        dupRes.pairs.some((p) => p.left === 0 && p.right === 1);
      lastProbe = {
        kind: "phase3",
        ok: passed,
        title: "Phase 3 响度校准 · Laplacian/帧差 · RRF 重排 · SimHash 去重联合实测",
        elapsedMs,
        summary: passed
          ? `响度 ${loudRes.loudness.active_rms_dbfs.toFixed(1)} dBFS (建议增益 ×${loudRes.loudness.recommended_gain.toFixed(2)}) · 清晰度方差 ${visRes.sharpness_laplacian_variance.toFixed(0)} · RRF Top-1=#${topRrf.index} · 去重命中 ${dupRes.pairs.length} 对`
          : "Phase 3 联合核验结果与预期不符",
        detail: `帧差 MAD=${visRes.diff ? visRes.diff.mean_abs_diff.toFixed(2) : "—"} · SimHash 命中=${dupRes.pairs.map((p) => `(${p.left},${p.right}:d=${p.hamming})`).join(", ") || "none"}`,
      };
    } catch (error) {
      probeError = error instanceof Error ? error.message : "Phase 3 联合自检失败";
    } finally {
      activeProbe = null;
    }
  }
</script>

<section id="fascon-core" class="fascon-panel" aria-label="Fascon 原生内核实时状态">
  <header class="fascon-head">
    <div>
      <div class="fascon-title-row">
        <h2>Fascon <em>原生内核</em></h2>
        <span class={"chip " + (fasconStatus?.available ? "is-live" : connected ? "is-warn" : "is-quiet")}>
          <i class="dot" aria-hidden="true"></i>
          {fasconStatus?.available
            ? `在线 · ABI v${fasconStatus.abi_version}`
            : connected
              ? "原生内核未就绪"
              : "等待连接"}
        </span>
        {#if fasconStatus?.available}
          <span class="chip is-quiet">{readyPillarCount} / {PILLAR_META.length} 原生内核就绪</span>
          {#if fasconStatus.queue_bridge}
            <span class="chip is-quiet">队列桥接 {fasconStatus.queue_bridge.tracked_tasks} 项</span>
          {/if}
        {/if}
      </div>
      <p class="fascon-sub">
        引擎 <code>{fasconStatus?.engine ?? "fascon-1.0.0-unified-core"}</code>
        · 动态库 <code title={fasconStatus?.core_lib ?? ""}>{coreLibName}</code>
        · NumPy 桥接 <b>{fasconStatus ? (fasconStatus.numpy ? "已启用" : "未检测到") : "—"}</b>
      </p>
    </div>

    <div class="fascon-actions">
      <button
        type="button"
        class="fascon-btn"
        disabled={!connected || refreshing}
        onclick={handleRefresh}
      >
        {refreshing ? "刷新中…" : "刷新状态"}
      </button>
    </div>
  </header>

  {#if !connected && !fasconStatus}
    <div class="empty">
      <b>尚未连接到本地 Muse API</b>
      <span>建立本地连接后将每 5 秒同步 Fascon 原生内核、True-SoA 帧遥测与调度器实时计数。</span>
    </div>
  {:else if !fasconStatus}
    <div class="empty">
      <b>正在读取 Fascon 内核状态…</b>
      <span>请求 <code>/api/v1/fascon/status</code> 中，请稍候。</span>
    </div>
  {:else}
    <div class="pillar-grid" aria-label="Fascon 五大原生支柱">
      {#each PILLAR_META as pillar (pillar.key)}
        {@const ready = Boolean(fasconStatus.pillars?.[pillar.key])}
        <div class={"pillar-card " + (ready ? "is-ready" : "is-off")}>
          <div class="pillar-top">
            <strong>{pillar.title}</strong>
            <span class={"pillar-badge " + (ready ? "ok" : "warn")}>
              {ready ? pillar.tag : "未激活"}
            </span>
          </div>
          <small>{pillar.subtitle}</small>
        </div>
      {/each}
    </div>

    <div class="fascon-cols">
      <div class="subpanel">
        <div class="subpanel-head">
          <div>
            <h3>@jobs 原生调度器</h3>
            <p>Generation-Tagged ABA 防护 · 固定容量零堆分配</p>
          </div>
          <span class="mono-pill">
            {scheduler ? `${scheduler.live_jobs} / ${scheduler.capacity}` : "—"}
          </span>
        </div>

        <div class="cap-bar" aria-label="调度槽位占用率">
          <div class="cap-fill" style={`width: ${capacityPct}%`}></div>
        </div>

        <div class="mini-metrics">
          <div class="mini-metric"><span>活跃槽位</span><b>{scheduler?.live_jobs ?? "—"}</b></div>
          <div class="mini-metric"><span>排队中</span><b>{scheduler?.queued ?? "—"}</b></div>
          <div class="mini-metric"><span>执行中</span><b class="is-jade">{scheduler?.running ?? "—"}</b></div>
          <div class="mini-metric"><span>已完成</span><b>{scheduler?.done ?? "—"}</b></div>
          <div class="mini-metric"><span>失败</span><b class={(scheduler?.failed ?? 0) > 0 ? "is-warn" : ""}>{scheduler?.failed ?? "—"}</b></div>
        </div>

        {#if stageEntries.length > 0}
          <div class="stage-strip" aria-label="seq 7 阶段状态机">
            <span class="stage-label">seq 状态机</span>
            <div class="stage-pills">
              {#each stageEntries as [idx, name] (idx)}
                <span class="stage-pill"><em>{idx}</em> {name}</span>
              {/each}
            </div>
          </div>
        {/if}
      </div>

      <div class="subpanel">
        <div class="subpanel-head">
          <div>
            <h3>@frames True-SoA 帧遥测</h3>
            <p>独立列存储（RMS / Motion / Pitch / Flags）实时汇总</p>
          </div>
          <span class="mono-pill">{telemetry ? `${telemetry.frames} 帧` : "—"}</span>
        </div>

        <div class="mini-metrics cols-3">
          <div class="mini-metric"><span>已载入帧数</span><b>{telemetry?.frames ?? "—"}</b></div>
          <div class="mini-metric"><span>人声帧</span><b class="is-jade">{telemetry?.speech_count ?? "—"}</b></div>
          <div class="mini-metric"><span>切镜点</span><b>{telemetry?.cut_count ?? "—"}</b></div>
          <div class="mini-metric"><span>总能量</span><b>{telemetry ? telemetry.total_energy.toFixed(2) : "—"}</b></div>
          <div class="mini-metric"><span>人声能量</span><b>{telemetry ? telemetry.speech_energy.toFixed(2) : "—"}</b></div>
          <div class="mini-metric"><span>峰值动态</span><b>{telemetry ? telemetry.peak_motion.toFixed(3) : "—"}</b></div>
        </div>

        <div class="probe-bar">
          <span class="probe-label">实机内核自检</span>
          <div class="probe-buttons">
            <button
              type="button"
              class="fascon-btn is-accent"
              disabled={!connected || !fasconStatus.available || !client || activeProbe !== null}
              onclick={runDagProbe}
            >
              {activeProbe === "dag" ? "校验中…" : "DAG 环路实测"}
            </button>
            <button
              type="button"
              class="fascon-btn is-accent"
              disabled={!connected || !fasconStatus.available || !client || activeProbe !== null}
              onclick={runTelemetryProbe}
            >
              {activeProbe === "telemetry" ? "分析中…" : "True-SoA 帧实测"}
            </button>
            <button
              type="button"
              class="fascon-btn is-accent"
              disabled={!connected || !fasconStatus.available || !client || activeProbe !== null}
              onclick={runPqcProbe}
            >
              {activeProbe === "pqc" ? "验签中…" : "SHA3 + ML-DSA 验真"}
            </button>
            <button
              type="button"
              class="fascon-btn is-accent"
              disabled={!connected || !fasconStatus.available || !client || activeProbe !== null}
              onclick={runPhase2Probe}
            >
              {activeProbe === "phase2" ? "实测中…" : "向量/BFS/闪避联合实测"}
            </button>
            <button
              type="button"
              class="fascon-btn is-accent"
              disabled={!connected || !fasconStatus.available || !client || activeProbe !== null}
              onclick={runPhase3Probe}
            >
              {activeProbe === "phase3" ? "实测中…" : "响度/清晰度/RRF/去重实测"}
            </button>
          </div>
        </div>
      </div>
    </div>

    {#if probeError}
      <div class="probe-result is-fail" role="alert">
        <strong>自检调用失败</strong>
        <span>{probeError}</span>
      </div>
    {:else if lastProbe}
      <div class={"probe-result " + (lastProbe.ok ? "is-pass" : "is-fail")}>
        <div class="probe-res-head">
          <strong>{lastProbe.ok ? "PASS" : "FAIL"} · {lastProbe.title}</strong>
          <span class="mono-pill">往返 {lastProbe.elapsedMs.toFixed(1)} ms</span>
        </div>
        <p>{lastProbe.summary}</p>
        <small>{lastProbe.detail}</small>
      </div>
    {/if}
  {/if}
</section>

<style>
  .fascon-panel {
    padding: 1.05rem 1.1rem;
    border: 1px solid rgba(63, 168, 140, 0.34);
    border-radius: 12px;
    background: linear-gradient(155deg, rgba(12, 20, 26, 0.92), rgba(14, 17, 24, 0.88));
    margin-bottom: 1rem;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.22);
  }

  .fascon-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.75rem;
    flex-wrap: wrap;
    margin-bottom: 0.85rem;
  }

  .fascon-title-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
  }

  .fascon-title-row h2 {
    margin: 0;
    font-size: 1.05rem;
    letter-spacing: 0.02em;
  }

  .fascon-title-row h2 em {
    font-style: normal;
    color: #5fd6b6;
  }

  .fascon-sub {
    margin: 0.3rem 0 0;
    font-size: 0.78rem;
    opacity: 0.82;
    line-height: 1.5;
  }

  .fascon-sub code {
    font-family: var(--font-data, monospace);
    font-size: 0.75rem;
    padding: 0.08rem 0.32rem;
    border-radius: 4px;
    background: rgba(255, 255, 255, 0.06);
  }

  .fascon-actions {
    display: flex;
    gap: 0.45rem;
    align-items: center;
  }

  .fascon-btn {
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: rgba(255, 255, 255, 0.05);
    color: inherit;
    font-size: 0.76rem;
    padding: 0.34rem 0.68rem;
    border-radius: 7px;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }

  .fascon-btn:hover:not(:disabled) {
    background: rgba(255, 255, 255, 0.11);
    border-color: rgba(95, 214, 182, 0.55);
  }

  .fascon-btn.is-accent {
    border-color: rgba(63, 168, 140, 0.42);
    background: rgba(63, 168, 140, 0.12);
    color: #9ff0da;
  }

  .fascon-btn.is-accent:hover:not(:disabled) {
    background: rgba(63, 168, 140, 0.24);
  }

  .fascon-btn:disabled {
    opacity: 0.48;
    cursor: not-allowed;
  }

  .pillar-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 0.55rem;
    margin-bottom: 0.85rem;
  }

  .pillar-card {
    padding: 0.6rem 0.72rem;
    border-radius: 8px;
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.08);
    display: flex;
    flex-direction: column;
    gap: 0.28rem;
  }

  .pillar-card.is-ready {
    border-color: rgba(63, 168, 140, 0.3);
    background: rgba(63, 168, 140, 0.06);
  }

  .pillar-card.is-off {
    border-color: rgba(212, 163, 89, 0.3);
  }

  .pillar-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.4rem;
  }

  .pillar-top strong {
    font-size: 0.82rem;
  }

  .pillar-card small {
    font-size: 0.72rem;
    opacity: 0.74;
    line-height: 1.35;
  }

  .pillar-badge {
    font-family: var(--font-data, monospace);
    font-size: 0.68rem;
    padding: 0.1rem 0.38rem;
    border-radius: 999px;
    white-space: nowrap;
  }

  .pillar-badge.ok {
    color: #5fd6b6;
    background: rgba(63, 168, 140, 0.18);
  }

  .pillar-badge.warn {
    color: #d4a359;
    background: rgba(212, 163, 89, 0.16);
  }

  .fascon-cols {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 0.75rem;
  }

  .subpanel {
    padding: 0.75rem 0.85rem;
    border-radius: 9px;
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid rgba(255, 255, 255, 0.07);
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }

  .subpanel-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.5rem;
  }

  .subpanel-head h3 {
    margin: 0;
    font-size: 0.88rem;
  }

  .subpanel-head p {
    margin: 0.15rem 0 0;
    font-size: 0.73rem;
    opacity: 0.72;
  }

  .mono-pill {
    font-family: var(--font-data, monospace);
    font-size: 0.74rem;
    padding: 0.16rem 0.48rem;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.06);
    white-space: nowrap;
  }

  .cap-bar {
    height: 6px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
  }

  .cap-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #3fa88c, #6ef0ca);
    transition: width 0.25s ease;
  }

  .mini-metrics {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 0.4rem;
  }

  .mini-metrics.cols-3 {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .mini-metric {
    padding: 0.42rem 0.5rem;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.035);
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
  }

  .mini-metric span {
    font-size: 0.7rem;
    opacity: 0.72;
  }

  .mini-metric b {
    font-family: var(--font-data, monospace);
    font-size: 0.92rem;
  }

  .stage-strip {
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }

  .stage-label,
  .probe-label {
    font-size: 0.72rem;
    opacity: 0.74;
  }

  .stage-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 0.32rem;
  }

  .stage-pill {
    font-family: var(--font-data, monospace);
    font-size: 0.7rem;
    padding: 0.14rem 0.42rem;
    border-radius: 5px;
    background: rgba(255, 255, 255, 0.045);
    border: 1px solid rgba(255, 255, 255, 0.07);
  }

  .stage-pill em {
    font-style: normal;
    color: #5fd6b6;
    margin-right: 0.15rem;
  }

  .probe-bar {
    display: flex;
    flex-direction: column;
    gap: 0.38rem;
    padding-top: 0.2rem;
    border-top: 1px dashed rgba(255, 255, 255, 0.08);
  }

  .probe-buttons {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }

  .probe-result {
    margin-top: 0.75rem;
    padding: 0.65rem 0.8rem;
    border-radius: 8px;
    display: flex;
    flex-direction: column;
    gap: 0.22rem;
    font-size: 0.8rem;
  }

  .probe-result.is-pass {
    background: rgba(63, 168, 140, 0.12);
    border: 1px solid rgba(63, 168, 140, 0.38);
  }

  .probe-result.is-fail {
    background: rgba(212, 163, 89, 0.12);
    border: 1px solid rgba(212, 163, 89, 0.4);
  }

  .probe-res-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
  }

  .probe-result p {
    margin: 0;
    font-size: 0.8rem;
  }

  .probe-result small {
    font-family: var(--font-data, monospace);
    font-size: 0.72rem;
    opacity: 0.8;
    overflow-wrap: anywhere;
  }

  @media (max-width: 640px) {
    .mini-metrics {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }
</style>
