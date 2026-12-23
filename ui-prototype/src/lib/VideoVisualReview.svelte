<script lang="ts">
  import { createEventDispatcher } from "svelte";
  import type { VisualReviewPayload, VisualReviewRecord, VisualReviewFinding, VisualRevisionBrief, VideoVisualQualityReport } from "./api";

  export let imageUrl = "";
  export let message = "";
  export let busy = false;
  export let reviews: VisualReviewRecord[] = [];
  export let revisionBrief: VisualRevisionBrief | null = null;
  export let visualQuality: VideoVisualQualityReport | null = null;
  export let alertDigest: {
    counts?: { critical?: number; warning?: number; info?: number; total?: number };
    alerts?: Array<{
      code: string;
      severity: string;
      start_seconds?: number | null;
      duration_seconds?: number | null;
      scene_id?: string | null;
      detail: string;
      action_hint?: string;
    }>;
  } | null = null;

  function alertSeverityLabel(severity: string): string {
    if (severity === "critical") return "严重";
    if (severity === "warning") return "提示";
    return "参考";
  }

  let rerunSceneIds: string[] = [];
  let rerunCopied = false;

  function toggleRerunScene(sceneId: string | null | undefined) {
    if (!sceneId) return;
    rerunCopied = false;
    rerunSceneIds = rerunSceneIds.includes(sceneId)
      ? rerunSceneIds.filter((id) => id !== sceneId)
      : [...rerunSceneIds, sceneId];
  }

  function copyRerunList() {
    if (rerunSceneIds.length === 0) return;
    const text = `需重跑分镜清单（共 ${rerunSceneIds.length} 镜）：${rerunSceneIds.join(", ")}`;
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    rerunCopied = true;
  }

  const dispatch = createEventDispatcher<{ submit: VisualReviewPayload }>();
  let reviewer = "";
  let reviewerRole = "video_editor";
  let rationale = "";
  let decision: VisualReviewPayload["decision"] = "changes_requested";
  let confirmation = "";
  let checklist = {
    subject_framing: false,
    shot_continuity: false,
    visual_anomalies: false,
    subtitle_visibility: false,
    full_video_playback: false,
  };
  let findings: VisualReviewFinding[] = [{
    timecode_ms: 0, shot_id: "", severity: "major", category: "continuity",
    description: "", expected_fix: "",
  }];
  $: checklistComplete = Object.values(checklist).every(Boolean);
  $: findingsComplete = decision !== "changes_requested" || (findings.length > 0 && findings.every((item) =>
    Number.isInteger(item.timecode_ms) && item.timecode_ms >= 0 && item.timecode_ms <= 86400000
    && item.description.trim().length >= 10 && item.expected_fix.trim().length >= 10));
  function addFinding() {
    if (findings.length >= 20) return;
    findings = [...findings, { timecode_ms: 0, shot_id: "", severity: "major", category: "continuity", description: "", expected_fix: "" }];
  }
  function removeFinding(index: number) {
    if (findings.length <= 1) return;
    findings = findings.filter((_, itemIndex) => itemIndex !== index);
  }
  function formatTimecode(milliseconds: number): string {
    const totalSeconds = Math.floor(milliseconds / 1000);
    return String(Math.floor(totalSeconds / 3600)).padStart(2, "0") + ":"
      + String(Math.floor(totalSeconds % 3600 / 60)).padStart(2, "0") + ":"
      + String(totalSeconds % 60).padStart(2, "0");
  }

  function formatVisualSeconds(seconds: number | undefined): string {
    if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return "时间未知";
    return seconds.toFixed(2) + "s";
  }
  function visualSignalLabel(code: string): string {
    const labels: Record<string, string> = {
      shadow_heavy_frame: "阴影占比偏高",
      highlight_clipping_risk: "高光剪切风险",
      low_contrast_frame: "对比度偏低",
      low_detail_or_soft_focus: "细节不足或焦点偏软",
      large_luminance_change: "亮度突变／可能转场",
    };
    return labels[code] ?? code;
  }
  function submitReview(event: SubmitEvent) {
    event.preventDefault();
    if (busy || !checklistComplete || !findingsComplete || confirmation !== "RECORD-VISUAL-REVIEW") return;
    dispatch("submit", {
      decision, reviewer, reviewer_role: reviewerRole, rationale,
      checklist: { ...checklist },
      findings: decision === "changes_requested" ? findings.map((item) => ({ ...item, shot_id: item.shot_id.trim(), description: item.description.trim(), expected_fix: item.expected_fix.trim() })) : [],
      confirmation: "RECORD-VISUAL-REVIEW",
    });
    // A second append requires a fresh, deliberate checklist and confirmation.
    confirmation = "";
    checklist = {
      subject_framing: false,
      shot_continuity: false,
      visual_anomalies: false,
      subtitle_visibility: false,
      full_video_playback: false,
    };
  }
</script>

<style>
  .visual-review-workbench {
    display: grid;
    gap: 0.75rem;
    margin: 0.9rem 0;
    padding: 1rem;
    border: 1px solid var(--hair, #212734);
    border-radius: 0.8rem;
    background: rgba(8, 14, 28, 0.62);
  }
  .visual-quality-panel {
    display: grid; gap: 0.55rem; padding: 0.8rem;
    border: 1px solid rgba(232, 201, 139, 0.28); border-radius: 0.6rem;
    background: rgba(30, 26, 18, 0.28);
  }
  .visual-quality-heading { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.4rem; }
  .visual-quality-signals { margin: 0; padding-left: 1.1rem; }
  .qa-alert-panel {
    display: grid; gap: 0.5rem; padding: 0.75rem 0.85rem;
    border: 1px solid var(--hair, #212734); border-radius: 0.6rem;
    background: rgba(10, 14, 24, 0.55);
  }
  .qa-alert-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.45rem; }
  .qa-alert-badges { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .qa-badge {
    display: inline-flex; align-items: center; gap: 0.25rem;
    padding: 0.14rem 0.48rem; border-radius: 999px;
    font: 11px/1.3 var(--font-data, ui-monospace, monospace);
    border: 1px solid var(--hair, #212734); color: var(--ivory-2, #cfc9bc);
    background: rgba(16, 19, 28, 0.75);
  }
  .qa-badge.sev-critical { border-color: rgba(212, 115, 108, 0.55); color: #f29d94; background: rgba(212, 115, 108, 0.12); }
  .qa-badge.sev-warning { border-color: rgba(200, 162, 74, 0.52); color: #f0d79b; background: rgba(200, 162, 74, 0.1); }
  .qa-badge.sev-info { border-color: rgba(93, 114, 138, 0.48); color: #b7c9de; background: rgba(93, 114, 138, 0.1); }
  .qa-alert-list { margin: 0; padding: 0; list-style: none; display: grid; gap: 0.35rem; }
  .qa-alert-item {
    display: grid; gap: 0.15rem; padding: 0.45rem 0.6rem;
    border-radius: 0.45rem; border: 1px solid var(--hair-soft, #171c26);
    background: rgba(6, 8, 13, 0.56);
    font-size: 12px;
  }
  .qa-alert-item small { color: var(--muted, #8d95a3); overflow-wrap: anywhere; }
  .qa-alert-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.45rem; }
  .qa-rerun-btn {
    padding: 0.16rem 0.5rem; border-radius: 999px;
    font: 11px/1.3 var(--font-data, ui-monospace, monospace);
    border: 1px solid var(--hair, #212734);
    background: rgba(16, 19, 28, 0.72); color: var(--ivory-2, #cfc9bc);
    cursor: pointer;
  }
  .qa-rerun-btn.is-active {
    border-color: rgba(200, 162, 74, 0.6);
    background: rgba(200, 162, 74, 0.14);
    color: var(--gold-hi, #f0d79b);
  }
  .visual-review-workbench img {
    display: block;
    width: 100%;
    max-height: 38rem;
    object-fit: contain;
    background: var(--void, #05060a);
    border-radius: 0.55rem;
  }
  .visual-review-workbench ul {
    display: grid;
    gap: 0.55rem;
    margin: 0.25rem 0;
    padding-left: 1.2rem;
  }
  .visual-review-workbench small { color: var(--muted, #8d95a3); }
  .visual-review-workbench .visual-review-warning {
    color: var(--gold-hi, #f0d79b);
    border-left: 2px solid rgba(232, 201, 139, 0.6);
    padding-left: 0.7rem;
  }
  .visual-review-workbench form { display: grid; gap: 0.7rem; }
  .visual-review-workbench label { display: grid; gap: 0.3rem; }
  .visual-review-workbench input:not([type="checkbox"]), .visual-review-workbench select,
  .visual-review-workbench textarea {
    width: 100%; box-sizing: border-box; padding: 0.55rem 0.65rem;
    color: inherit; background: rgba(6, 8, 13, 0.92);
    border: 1px solid var(--hair, #212734); border-radius: 0.45rem;
  }
  .visual-review-workbench .review-check { display: flex; align-items: flex-start; gap: 0.5rem; }
  .visual-review-workbench button {
    justify-self: start; padding: 0.55rem 0.9rem; border-radius: 0.45rem;
    border: 1px solid rgba(200, 162, 74, 0.44); color: inherit;
    background: rgba(200, 162, 74, 0.14); cursor: pointer;
  }
  .visual-review-workbench button:disabled { opacity: 0.45; cursor: not-allowed; }
  .review-history { border-top: 1px solid var(--hair, #212734); padding-top: 0.75rem; }
  .review-history article { padding: 0.6rem 0; border-bottom: 1px solid var(--hair-soft, #171c26); }
  .revision-findings, .revision-brief { display: grid; gap: .65rem; border-top: 1px solid var(--hair, #212734); padding-top: .75rem; }
  .revision-findings fieldset, .revision-brief article { display: grid; gap: .5rem; border: 1px solid var(--hair, #212734); border-radius: .5rem; padding: .7rem; }
  .revision-findings legend { color: var(--muted, #8d95a3); }
  .revision-findings small, .revision-brief small { color: var(--muted, #8d95a3); overflow-wrap: anywhere; }
  .visual-review-workbench input:focus-visible,
  .visual-review-workbench select:focus-visible,
  .visual-review-workbench textarea:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }
</style>

<section class="visual-review-workbench" aria-label="视频人工视觉审片工作台">
  <div>
    <b>人工视觉审片 · 关键帧联系表</b>
    <p>先检查关键帧，再打开完整原片核对镜头之间的运动与连续性。</p>
  </div>
  {#if visualQuality}
    <div class="visual-quality-panel" aria-label="自动视觉诊断报告">
      <div class="visual-quality-heading">
        <b>自动视觉诊断 · {visualQuality.status === "observed" ? "已完成抽样" : "暂不可用"}</b>
        {#if visualQuality.status === "observed"}
          <small>{visualQuality.sampled_frame_count ?? 0} 帧 · {Number(visualQuality.duration_seconds ?? 0).toFixed(2)} 秒 · {Number(visualQuality.source_fps ?? 0).toFixed(2)} FPS</small>
        {/if}
      </div>
      {#if visualQuality.status === "observed"}
        {#if visualQuality.temporal}
          <small>相邻抽样帧：最大亮度变化 {visualQuality.temporal.max_mean_luma_delta.toFixed(2)} · 中位光流 {visualQuality.temporal.median_flow_pixels.toFixed(2)} px · 运动残差 P90 {visualQuality.temporal.p90_residual_flow_pixels.toFixed(2)} px</small>
        {/if}
        {#if (visualQuality.signals ?? []).length > 0}
          <b>待检查信号 · {visualQuality.signals?.length ?? 0} 项（最多显示 24 项）</b>
          <ul class="visual-quality-signals">
            {#each (visualQuality.signals ?? []).slice(0, 24) as signal, index}
              <li>
                <b>{visualSignalLabel(signal.code)}</b> · {formatVisualSeconds(signal.time_seconds)}
                {#if typeof signal.metric === "number" && Number.isFinite(signal.metric)} · 指标 {signal.metric.toFixed(2)}{/if}
                {#if signal.note} · {signal.note}{/if}
              </li>
            {/each}
          </ul>
        {:else}
          <small>未触发基础图像阈值；这不代表人物一致性、动作自然度或电影审美已经合格。</small>
        {/if}
        <details>
          <summary>抽样帧细节（最多 12 帧）</summary>
          <ul class="visual-quality-signals">
            {#each (visualQuality.frames ?? []).slice(0, 12) as frame}
              <li>{formatVisualSeconds(frame.time_seconds)} · 清晰度 {frame.sharpness_laplacian_variance.toFixed(1)} · 对比度 {frame.contrast_stddev.toFixed(1)} · 阴影 {(frame.shadow_fraction * 100).toFixed(1)}% · 高光 {(frame.highlight_fraction * 100).toFixed(1)}%</li>
            {/each}
          </ul>
        </details>
      {:else}
        <small>无法取得可解码帧：{visualQuality.reason ?? "本地解码器或分析依赖不可用"}。不会伪造视觉评分。</small>
      {/if}
      <small class="visual-review-warning">这是低层图像／光流诊断，不识别人脸、角色身份、人体动作或电影审美；不能替代逐镜人工审片，也不会自动批准发布。</small>
    </div>
  {:else}
    <small role="status">此版本尚无可核验的自动视觉诊断报告。</small>
  {/if}
  {#if alertDigest && (alertDigest.alerts?.length ?? 0) > 0}
    <div class="qa-alert-panel" aria-label="智能审片告警清单">
      <div class="qa-alert-head">
        <b>智能审片告警 · 共 {alertDigest.counts?.total ?? alertDigest.alerts?.length ?? 0} 项</b>
        <div class="qa-alert-badges">
          {#if (alertDigest.counts?.critical ?? 0) > 0}
            <span class="qa-badge sev-critical">严重 {alertDigest.counts?.critical}</span>
          {/if}
          {#if (alertDigest.counts?.warning ?? 0) > 0}
            <span class="qa-badge sev-warning">提示 {alertDigest.counts?.warning}</span>
          {/if}
          {#if (alertDigest.counts?.info ?? 0) > 0}
            <span class="qa-badge sev-info">参考 {alertDigest.counts?.info}</span>
          {/if}
          {#if rerunSceneIds.length > 0}
            <button type="button" class="qa-rerun-btn is-active" on:click={copyRerunList}>
              {rerunCopied ? "已复制重跑清单" : `复制重跑清单 (${rerunSceneIds.length})`}
            </button>
          {/if}
        </div>
      </div>
      <ul class="qa-alert-list">
        {#each (alertDigest.alerts ?? []).slice(0, 12) as item}
          <li class="qa-alert-item">
            <div class="qa-alert-row">
              <div>
                <span class="qa-badge sev-{item.severity}">{alertSeverityLabel(item.severity)}</span>
                <span>{item.detail}</span>
              </div>
              {#if item.scene_id}
                <button
                  type="button"
                  class="qa-rerun-btn"
                  class:is-active={rerunSceneIds.includes(item.scene_id)}
                  on:click={() => toggleRerunScene(item.scene_id)}
                >
                  {rerunSceneIds.includes(item.scene_id) ? "已标记重跑" : "标记需重跑"}
                </button>
              {/if}
            </div>
            <small>
              {#if item.scene_id}分镜 {item.scene_id} · {/if}{#if typeof item.start_seconds === "number"}{formatVisualSeconds(item.start_seconds)} · {/if}{item.action_hint ?? "建议在审片台逐帧核对"}
            </small>
          </li>
        {/each}
      </ul>
    </div>
  {/if}
  {#if imageUrl}
    <img src={imageUrl} alt="已通过本地产品证据校验的视频关键帧联系表" loading="lazy" />
    <small>联系表与原片 SHA-256 已由本地服务端核验，审核记录会绑定当前产品版本和两份素材哈希。</small>
  {:else}
    <small role="status">{message || "正在读取已核验的联系表…"}</small>
  {/if}
  <div>
    <b>审核清单</b>
    <ul>
      <li><label class="review-check"><input type="checkbox" bind:checked={checklist.subject_framing} /> 人物、主体和关键物体没有意外裁切</label></li>
      <li><label class="review-check"><input type="checkbox" bind:checked={checklist.shot_continuity} /> 镜头构图、景别、方向和动作衔接合理</label></li>
      <li><label class="review-check"><input type="checkbox" bind:checked={checklist.visual_anomalies} /> 已检查重复帧、黑帧、异常空镜和画面瑕疵</label></li>
      <li><label class="review-check"><input type="checkbox" bind:checked={checklist.subtitle_visibility} /> 字幕、标题没有遮挡主体或关键画面</label></li>
      <li><label class="review-check"><input type="checkbox" bind:checked={checklist.full_video_playback} /> 已打开并完整回看原片，不只看联系表</label></li>
    </ul>
  </div>
  <small class="visual-review-warning">审核人姓名和角色是本机用户自报信息，不是账号实名认证。SHA-256 可发现素材变化，不是数字签名。版权、肖像、音乐、事实和发布授权仍须分别审核。</small>
  <form on:submit={submitReview}>
    <label>审核人（本机自报）
      <input bind:value={reviewer} minlength="2" maxlength="80" required placeholder="填写审核人显示名称" />
    </label>
    <label>审核角色
      <input bind:value={reviewerRole} minlength="2" maxlength="60" required />
    </label>
    <label>审核结论
      <select bind:value={decision}>
        <option value="approved">画面审核通过</option>
        <option value="changes_requested">需要修改</option>
        <option value="rejected">不予通过</option>
      </select>
    </label>
    <label>审核理由（至少 20 字）
      <textarea bind:value={rationale} minlength="20" maxlength="2000" rows="3" required placeholder="记录发现的问题、关键时间点或通过理由…"></textarea>
    </label>
    {#if decision === "changes_requested"}
      <div class="revision-findings">
        <b>返工问题清单（每项必须绑定时间点）</b>
        {#each findings as finding, index}
          <fieldset>
            <legend>问题 {index + 1}</legend>
            <label>时间点（毫秒）
              <input type="number" min="0" max="86400000" step="1000" bind:value={finding.timecode_ms} required />
              <small>{formatTimecode(Number(finding.timecode_ms) || 0)}</small>
            </label>
            <label>镜头编号（可选）<input bind:value={finding.shot_id} maxlength="80" placeholder="例如 shot-03" /></label>
            <label>严重程度
              <select bind:value={finding.severity}><option value="blocker">阻断</option><option value="major">严重</option><option value="minor">一般</option></select>
            </label>
            <label>问题类别
              <select bind:value={finding.category}>
                <option value="framing">主体构图</option><option value="continuity">镜头连贯</option>
                <option value="visual_artifact">画面瑕疵</option><option value="subtitle">字幕</option>
                <option value="audio">音频</option><option value="other">其他</option>
              </select>
            </label>
            <label>问题描述（至少 10 字）<textarea bind:value={finding.description} minlength="10" maxlength="300" rows="2" required></textarea></label>
            <label>预期修复（至少 10 字）<textarea bind:value={finding.expected_fix} minlength="10" maxlength="300" rows="2" required></textarea></label>
            <button type="button" disabled={findings.length <= 1} on:click={() => removeFinding(index)}>移除此问题</button>
          </fieldset>
        {/each}
        <button type="button" disabled={findings.length >= 20} on:click={addFinding}>增加返工问题（最多 20 项）</button>
      </div>
    {/if}
    <label>明确确认（输入 RECORD-VISUAL-REVIEW）
      <input bind:value={confirmation} required autocomplete="off" placeholder="RECORD-VISUAL-REVIEW" />
    </label>
    <button type="submit" disabled={busy || !imageUrl || !checklistComplete || !findingsComplete || confirmation !== "RECORD-VISUAL-REVIEW" || reviewer.trim().length < 2 || rationale.trim().length < 20}>
      {busy ? "正在写入不可覆盖审核账本…" : "提交并追加视觉审核记录"}
    </button>
  </form>
  {#if message}<small role="status">{message}</small>{/if}
  {#if revisionBrief}
    <div class="revision-brief" aria-label="当前版本返工清单">
      <b>返工清单 · {revisionBrief.tasks.length} 项</b>
      <small>来源审核记录 {revisionBrief.source_review_id} · 原版本 {revisionBrief.source_version} · 视频 SHA-256 {revisionBrief.source_video_sha256.slice(0, 16)}… · {revisionBrief.evidence_status}</small>
      {#each revisionBrief.tasks as task}
        <article>
          <b>{task.severity === "blocker" ? "阻断" : task.severity === "major" ? "严重" : "一般"} · {task.category} · {formatTimecode(task.timecode_ms)}</b>
          {#if task.shot_id}<small> · {task.shot_id}</small>{/if}
          <p>{task.description}</p>
          <small>预期修复：{task.expected_fix}</small>
          <small>任务 ID：{task.task_id} · 待处理</small>
        </article>
      {/each}
      <small class="visual-review-warning">这是由最新审核摘要确定性生成的只读返工清单；不会自动改写视频，也不会创建新版本。</small>
    </div>
  {/if}
  <div class="review-history">
    <b>审核历史 · {reviews.length} 条</b>
    {#if reviews.length === 0}
      <small>当前版本尚无正式视觉审核记录。</small>
    {:else}
      {#each reviews as review (review.record_id)}
        <article>
          <b>{review.decision === "approved" ? "审核通过" : review.decision === "changes_requested" ? "需要修改" : "不予通过"}</b>
          <small> · {review.reviewer.label}（{review.reviewer.role}） · {new Date(review.reviewed_at).toLocaleString()}</small>
          <p>{review.rationale}</p>          {#if review.findings?.length}
            <ul>
              {#each review.findings as finding}
                <li><b>{formatTimecode(finding.timecode_ms)} · {finding.severity} · {finding.category}</b>：{finding.description}；预期修复：{finding.expected_fix}</li>
              {/each}
            </ul>
          {/if}
          <small>证据校验：{review.evidence_status || "已写入，待重新核验"} · SHA-256 {review.review_sha256.slice(0, 16)}…</small>
        </article>
      {/each}
    {/if}
  </div>
</section>
