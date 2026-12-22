<script lang="ts">
  import {
    breakHeartDemonAndIgnite,
    runAutonomousCreativeEvolution,
    type CreativeBlueprintCandidate,
    type EightMeridiansSnapshot,
    type TieredElevationQuest,
  } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let runningSynergy = false;
  export let hub: EightMeridiansSnapshot | null = null;
  export let onLaunchGoal: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onNavigate: (view: any) => void = () => {};
  export let onRefresh: () => void = () => {};

  type TabId = "elevation" | "creativity" | "meridians";
  let activeTab: TabId = "elevation";
  let seedFocus = "";
  let evolving = false;
  let breakingBlock = false;
  let blockBrokenTip = "";
  let evolvedMetaphor = "";
  let blueprints: CreativeBlueprintCandidate[] = [];

  async function triggerCreativeEvolution(): Promise<void> {
    if (!connected || !baseUrl || evolving) return;
    evolving = true;
    try {
      const res = await runAutonomousCreativeEvolution(baseUrl, token, {
        seed_focus: seedFocus.trim(),
        execute_top_idea: false,
      });
      blueprints = res.result.creative_blueprints ?? [];
      evolvedMetaphor = res.result.symbolic_spark?.creative_metaphor ?? "";
      onRefresh();
    } catch {
      // Keep calm UI state
    } finally {
      evolving = false;
    }
  }

  async function triggerBreakBlock(): Promise<void> {
    if (!connected || !baseUrl || breakingBlock) return;
    breakingBlock = true;
    try {
      const res = await breakHeartDemonAndIgnite(baseUrl, token, {
        obstacle_kind: "procrastination",
        note: "希望以最小阻力产出一件对他人真正有用的数字工具",
      });
      const starter = res.result.instant_starter_goal || "高效率个人复盘与每日最重要三件事离线轻工具包";
      blockBrokenTip = `师尊已为你斩断启动阻力：先从最小高价值工具「${starter}」起步，已为你自动填入上方输入框！`;
      onLaunchGoal(starter, "full_loop");
      onRefresh();
    } catch {
      blockBrokenTip = "建议先点选上方第一张场景卡「填入示例」，30 秒先跑通第一件作品。";
    } finally {
      breakingBlock = false;
    }
  }

  function runQuest(quest: TieredElevationQuest): void {
    onLaunchGoal(quest.suggested_goal, quest.mode);
  }
</script>

{#if hub}
  <section class="meridian-deck" aria-label="以实修真与奇经八脉进化中枢">
    <!-- Unified Realm + Spirit Companion + Altruistic Merit Strip -->
    <div class="cultivation-banner">
      <div class="realm-block">
        <div class="realm-badge">
          <span class="realm-lv">Lv.{hub.cultivator.realm.level}</span>
          <strong>{hub.cultivator.realm.name}</strong>
        </div>
        <div class="realm-progress-wrap">
          <div class="realm-meta">
            <span>{hub.cultivator.nickname} · 总修为 <b>{hub.cultivator.total_score}</b></span>
            {#if hub.cultivator.realm.next_realm_name}
              <small>距「{hub.cultivator.realm.next_realm_name}」还需 {hub.cultivator.realm.points_to_next} 修为</small>
            {:else}
              <small>已登顶万道大乘之境</small>
            {/if}
          </div>
          <div class="xp-bar" aria-label="境界修为进度">
            <div class="xp-fill" style={`width: ${Math.max(4, Math.min(100, hub.cultivator.realm.progress_pct))}%`}></div>
          </div>
        </div>
      </div>

      <div class="companion-block" title={hub.cultivator.spirit_companion.perk}>
        <span class="comp-tag">本命灵宠 · {hub.cultivator.spirit_companion.stage}/{hub.cultivator.spirit_companion.max_stage}阶</span>
        <b>{hub.cultivator.spirit_companion.name}</b>
        <small>{hub.cultivator.spirit_companion.title}</small>
      </div>

      <div class="merit-block">
        <span class="comp-tag">利他功德 · 造福他人</span>
        <b>{hub.creator_elevation.altruistic_impact.merit_title}</b>
        <small>
          已铸造 {hub.creator_elevation.altruistic_impact.products_helping_others} 套产品（共 {hub.creator_elevation.altruistic_impact.total_utility_tools_forged} 件便民工具）
        </small>
      </div>

      <div class="meridian-score-block">
        <span class="comp-tag">奇经八脉贯通度</span>
        <b>{hub.lit_meridians_count} / 8 脉（{hub.meridian_resonance_pct}%）</b>
        <button type="button" class="link-btn" onclick={() => onNavigate("immortal")}>
          进入宗门与师尊洞府 →
        </button>
      </div>
    </div>

    <!-- Clean 3-Tab Switcher -->
    <div class="deck-tabs-bar">
      <div class="deck-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "elevation"}
          class:is-active={activeTab === "elevation"}
          onclick={() => (activeTab = "elevation")}
        >
          阶梯升维 · 提升自我与利他价值
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "creativity"}
          class:is-active={activeTab === "creativity"}
          onclick={() => (activeTab = "creativity")}
        >
          自主创造 · 无限想象力裂变
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "meridians"}
          class:is-active={activeTab === "meridians"}
          onclick={() => (activeTab = "meridians")}
        >
          奇经八脉 · 全能力贯通图 ({hub.lit_meridians_count}/8)
        </button>
      </div>

      <button
        type="button"
        class="demon-btn"
        disabled={!connected || breakingBlock || runningSynergy}
        onclick={triggerBreakBlock}
        title="没头绪或启动困难？一键由师尊拆解5分钟最小创富行动"
      >
        {breakingBlock ? "正在推演破局点..." : "没灵感 / 卡壳？一键破除心魔"}
      </button>
    </div>

    {#if blockBrokenTip}
      <div class="mentor-tip-box" role="status">{blockBrokenTip}</div>
    {/if}

    {#if activeTab === "elevation"}
      <div class="mentor-guidance">
        <div class="mentor-copy">
          <b>师尊因材施教 · 破境指点：</b>
          <span>
            你当前最强长板为「{hub.creator_elevation.strongest_dimension.name}」（{hub.creator_elevation.strongest_dimension.score}），建议优先突破「{hub.creator_elevation.breakthrough_dimension.name}」：{hub.creator_elevation.mentor_prescription}
          </span>
        </div>
        <div class="six-dims">
          {#each hub.cultivator.dimensions as dim (dim.key)}
            <span class="dim-pill">{dim.name} <b>{dim.score}</b></span>
          {/each}
        </div>
      </div>

      <div class="quest-grid">
        {#each hub.creator_elevation.tiered_quests as quest (quest.tier)}
          <article class="quest-card">
            <div class="quest-top">
              <span class="quest-tier">{quest.tier}</span>
              <span class="quest-xp">{quest.badge}</span>
            </div>
            <h4>{quest.title}</h4>
            <p class="quest-line"><b>提升你自己：</b>{quest.benefit_self}</p>
            <p class="quest-line"><b>便利其他人：</b>{quest.benefit_others}</p>
            <button
              type="button"
              class="quest-run-btn"
              disabled={runningSynergy || !connected}
              onclick={() => runQuest(quest)}
            >
              一键领命历练（填入并准备生成）
            </button>
          </article>
        {/each}
      </div>
    {/if}

    {#if activeTab === "creativity"}
      <div class="creativity-box">
        <div class="creativity-form">
          <input
            type="text"
            class="creativity-input"
            bind:value={seedFocus}
            placeholder="输入任意兴趣、行业或人群（留空则自动跨界探索高价值利他新物种）..."
          />
          <button
            type="button"
            class="creativity-btn"
            disabled={!connected || evolving}
            onclick={triggerCreativeEvolution}
          >
            {evolving ? "正在跨界裂变与进化..." : "激发自主创意裂变 + 系统自进化"}
          </button>
        </div>

        {#if evolvedMetaphor}
          <p class="metaphor-note">
            结构创意启发（仅作灵感假设）：{evolvedMetaphor} · 已同步沉淀自进化改进提案与治学经验。
          </p>
        {/if}

        {#if blueprints.length > 0}
          <div class="quest-grid">
            {#each blueprints as bp (bp.rank)}
              <article class="quest-card is-blueprint">
                <div class="quest-top">
                  <span class="quest-tier">创意法则 · {bp.creative_lens}</span>
                  <span class="quest-xp">建议定价 ${bp.suggested_pro_price_usd.toFixed(0)}</span>
                </div>
                <h4>{bp.product_title}</h4>
                <p class="quest-line"><b>服务受众：</b>{bp.target_beneficiary}</p>
                <p class="quest-line"><b>给他人带来的便利与高价值：</b>{bp.convenience_for_others}</p>
                <button
                  type="button"
                  class="quest-run-btn is-gold"
                  disabled={runningSynergy || !connected}
                  onclick={() => onLaunchGoal(bp.one_click_goal, "full_loop")}
                >
                  一键把这个高价值产品造出来
                </button>
              </article>
            {/each}
          </div>
        {:else}
          <p class="creativity-hint">
            点击右上角「激发自主创意裂变」，Muse 会自动融合知识星图、高付费意愿痛点与跨界重构法则，为你构思 3 个真正能帮别人省时间、创造高价值的新产品蓝图，并自动推动系统自进化。
          </p>
        {/if}
      </div>
    {/if}

    {#if activeTab === "meridians"}
      <div class="meridian-grid">
        {#each hub.eight_meridians as item (item.id)}
          <button
            type="button"
            class="meridian-card"
            class:is-lit={item.active}
            onclick={() => onNavigate(item.target_view)}
          >
            <div class="meridian-head">
              <span class="meridian-tag">{item.meridian}</span>
              <span class="meridian-dot">{item.active ? "已贯通" : "待激活"}</span>
            </div>
            <b>{item.title}</b>
            <p>{item.role}</p>
            <small>{item.metric}</small>
          </button>
        {/each}
      </div>
    {/if}
  </section>
{/if}

<style>
  .meridian-deck {
    padding: 16px 18px;
    border: 1px solid rgba(200, 162, 74, 0.26);
    border-radius: var(--r-lg, 12px);
    background: linear-gradient(170deg, rgba(13, 17, 27, 0.94), rgba(8, 11, 18, 0.97));
    display: grid;
    gap: 14px;
  }

  .cultivation-banner {
    display: grid;
    grid-template-columns: minmax(240px, 1.5fr) repeat(3, minmax(160px, 1fr));
    gap: 12px;
    padding-bottom: 14px;
    border-bottom: 1px solid rgba(38, 46, 64, 0.8);
  }

  .realm-block {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(200, 162, 74, 0.09);
    border: 1px solid rgba(200, 162, 74, 0.34);
  }

  .realm-badge {
    flex: none;
    padding: 6px 10px;
    border-radius: 8px;
    background: linear-gradient(180deg, rgba(218, 179, 88, 0.25), rgba(140, 105, 34, 0.25));
    text-align: center;
  }

  .realm-lv {
    display: block;
    font: 600 10.5px var(--font-data, monospace);
    color: var(--gold-hi);
  }

  .realm-badge strong {
    font-size: 14px;
    color: var(--gold-hi);
  }

  .realm-progress-wrap {
    flex: 1;
    min-width: 0;
    display: grid;
    gap: 6px;
  }

  .realm-meta {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 4px 8px;
    font-size: 12px;
    color: var(--ivory-2);
    font-variant-numeric: tabular-nums;
  }

  .realm-meta b {
    color: var(--gold-hi);
  }

  .realm-meta small {
    font-size: 11px;
    color: var(--ivory-dim);
  }

  .xp-bar {
    height: 7px;
    border-radius: 999px;
    background: var(--panel-2);
    overflow: hidden;
  }

  .xp-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, var(--gold), var(--jade));
    transition: width 0.25s ease;
  }

  .companion-block,
  .merit-block,
  .meridian-score-block {
    padding: 10px 12px;
    border-radius: 10px;
    background: rgba(14, 19, 30, 0.85);
    border: 1px solid var(--hair);
    display: grid;
    gap: 3px;
    align-content: center;
  }

  .comp-tag {
    font-size: 10.5px;
    color: var(--muted);
  }

  .companion-block b,
  .merit-block b,
  .meridian-score-block b {
    font-size: 13.5px;
    color: var(--ivory);
    font-variant-numeric: tabular-nums;
  }

  .companion-block small,
  .merit-block small {
    font-size: 11px;
    color: var(--ivory-dim);
    line-height: 1.35;
  }

  .link-btn {
    padding: 0;
    border: 0;
    background: none;
    color: var(--gold-hi);
    font-size: 11.5px;
    text-align: left;
    cursor: pointer;
  }

  .link-btn:hover {
    text-decoration: underline;
  }

  .deck-tabs-bar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }

  .deck-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .deck-tabs button {
    padding: 7px 13px;
    border: 1px solid var(--hair);
    border-radius: 999px;
    background: var(--ink-2);
    color: var(--ivory-dim);
    font-size: 12.5px;
    cursor: pointer;
    transition: border-color 0.16s ease, background-color 0.16s ease, color 0.16s ease;
  }

  .deck-tabs button.is-active {
    border-color: rgba(200, 162, 74, 0.72);
    background: rgba(200, 162, 74, 0.15);
    color: var(--gold-hi);
    font-weight: 600;
  }

  .demon-btn {
    padding: 7px 13px;
    border: 1px solid rgba(79, 183, 154, 0.45);
    border-radius: 999px;
    background: rgba(15, 38, 33, 0.55);
    color: var(--jade);
    font-size: 12px;
    cursor: pointer;
  }

  .mentor-tip-box {
    padding: 10px 13px;
    border-radius: 8px;
    border: 1px solid rgba(79, 183, 154, 0.45);
    background: rgba(13, 35, 30, 0.5);
    color: var(--jade);
    font-size: 12.5px;
  }

  .mentor-guidance {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    padding: 11px 14px;
    border-radius: 8px;
    background: rgba(18, 23, 35, 0.78);
    border: 1px solid var(--hair);
    font-size: 12.5px;
    line-height: 1.5;
  }

  .mentor-copy {
    flex: 1;
    min-width: 260px;
    color: var(--ivory-2);
  }

  .mentor-copy b {
    color: var(--gold-hi);
  }

  .six-dims {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .dim-pill {
    padding: 3px 9px;
    border-radius: 999px;
    background: var(--panel);
    border: 1px solid var(--hair);
    font-size: 11.5px;
    color: var(--ivory-dim);
    font-variant-numeric: tabular-nums;
  }

  .dim-pill b {
    color: var(--gold-hi);
  }

  .quest-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }

  .quest-card {
    padding: 14px 15px;
    border-radius: 10px;
    border: 1px solid var(--hair);
    background: rgba(12, 16, 25, 0.9);
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .quest-card.is-blueprint {
    border-color: rgba(94, 200, 216, 0.35);
  }

  .quest-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
  }

  .quest-tier {
    font-size: 11px;
    font-weight: 600;
    color: var(--gold-hi);
  }

  .quest-xp {
    font-size: 11px;
    color: var(--jade);
    font-variant-numeric: tabular-nums;
  }

  .quest-card h4 {
    margin: 0;
    font-size: 14px;
    color: var(--ivory);
    line-height: 1.4;
  }

  .quest-line {
    margin: 0;
    font-size: 12px;
    line-height: 1.5;
    color: var(--ivory-dim);
    flex: 1;
  }

  .quest-line b {
    color: var(--ivory-2);
  }

  .quest-run-btn {
    margin-top: 4px;
    min-height: 36px;
    padding: 7px 12px;
    border-radius: 7px;
    border: 1px solid rgba(200, 162, 74, 0.52);
    background: rgba(200, 162, 74, 0.13);
    color: var(--gold-hi);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: background-color 0.16s ease;
  }

  .quest-run-btn.is-gold {
    background: linear-gradient(180deg, var(--gold), var(--gold-dim));
    color: var(--void);
  }

  .quest-run-btn:hover:not(:disabled) {
    background: rgba(200, 162, 74, 0.24);
  }

  .creativity-box {
    display: grid;
    gap: 12px;
  }

  .creativity-form {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 10px;
  }

  .creativity-input {
    min-height: 42px;
    padding: 9px 13px;
    border-radius: 8px;
    border: 1px solid var(--hair);
    background: var(--ink-2);
    color: var(--ivory);
    font-size: 13.5px;
  }

  .creativity-btn {
    min-height: 42px;
    padding: 0 18px;
    border-radius: 8px;
    border: 1px solid rgba(94, 200, 216, 0.55);
    background: rgba(16, 42, 52, 0.72);
    color: var(--cyan);
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
  }

  .metaphor-note,
  .creativity-hint {
    margin: 0;
    font-size: 12.5px;
    line-height: 1.55;
    color: var(--ivory-dim);
  }

  .meridian-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }

  .meridian-card {
    text-align: left;
    padding: 12px 13px;
    border-radius: 9px;
    border: 1px solid var(--hair);
    background: rgba(11, 15, 24, 0.85);
    color: inherit;
    cursor: pointer;
    display: grid;
    gap: 5px;
    transition: border-color 0.16s ease, background-color 0.16s ease;
  }

  .meridian-card.is-lit {
    border-color: rgba(79, 183, 154, 0.42);
    background: rgba(11, 24, 23, 0.52);
  }

  .meridian-card:hover {
    border-color: rgba(200, 162, 74, 0.6);
  }

  .meridian-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .meridian-tag {
    font-size: 11.5px;
    font-weight: 700;
    color: var(--gold-hi);
  }

  .meridian-dot {
    font-size: 10.5px;
    color: var(--jade);
  }

  .meridian-card:not(.is-lit) .meridian-dot {
    color: var(--muted);
  }

  .meridian-card b {
    font-size: 13px;
    color: var(--ivory);
  }

  .meridian-card p {
    margin: 0;
    font-size: 11.5px;
    line-height: 1.45;
    color: var(--muted);
  }

  .meridian-card small {
    font: 500 11px var(--font-data, monospace);
    color: var(--ivory-2);
    font-variant-numeric: tabular-nums;
  }

  @media (max-width: 1140px) {
    .cultivation-banner {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .quest-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .meridian-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 760px) {
    .cultivation-banner,
    .quest-grid,
    .meridian-grid,
    .creativity-form {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .xp-fill,
    .deck-tabs button,
    .quest-run-btn,
    .meridian-card {
      transition: none;
    }
  }

  button:focus-visible,
  input:focus-visible {
    outline: 1.5px solid var(--gold-hi);
    outline-offset: 2px;
    box-shadow: var(--glow-gold);
  }
</style>
