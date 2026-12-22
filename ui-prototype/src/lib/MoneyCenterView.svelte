<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import {
    fetchFactoryAssetBlob,
    fetchMoneyCenterSnapshot,
    fetchMoneyCenterTimeline,
    fetchSynergySnapshot,
    openWealthFactoryFolder,
    postMoneyCenterAction,
    recordCreatorQuickSaleApi,
    type ApiClient,
    type ArtifactRecord,
    type MoneyCenterSnapshot,
    type MoneyCenterTimelineEvent,
    type ProductRecord,
    type WealthBuildSummary,
  } from "./api";
  import ProductDeliveryModal from "./ProductDeliveryModal.svelte";
  import WealthFlywheelStudio from "./WealthFlywheelStudio.svelte";

  export let client: ApiClient | null = null;
  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let products: ProductRecord[] = [];
  export let artifacts: ArtifactRecord[] = [];
  export let onNavigate: (next: any) => void = () => {};
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};

  let showAdvancedErp = false;
  let builtVault: WealthBuildSummary[] = [];
  let vaultModalFactoryId = "";
  let vaultModalTab: "app" | "sell" | "media" | "store" = "app";

  // Quick real-sale entry state
  let saleTitle = "";
  let saleAmount = 39;
  let saleChannel = "xiaohongshu";
  let saleBusy = false;

  // Inline video & report preview modals inside Vault
  let playingVideoUrl = "";
  let playingVideoTitle = "";
  let readingReportText = "";
  let readingReportTitle = "";

  async function submitQuickSale(): Promise<void> {
    if (!baseUrl || saleBusy) return;
    saleBusy = true;
    errorMsg = "";
    try {
      const title = saleTitle.trim() || builtVault[0]?.topic || "Muse 数字生产力工具包";
      const res = await recordCreatorQuickSaleApi(baseUrl, token, {
        product_title: title,
        channel: saleChannel,
        currency: "USD",
        amount: Number(saleAmount) || 39,
      });
      noticeMsg = `🎉 恭喜开单入账！已记入真实营收账本（$${res.amount.toFixed(2)}），并同步奖励 +${res.cultivation_xp_awarded} 点修真修为！`;
      saleTitle = "";
      await loadSnapshot();
      await onRefresh();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "记账失败";
    } finally {
      saleBusy = false;
    }
  }

  async function playStandaloneVideo(prod: ProductRecord): Promise<void> {
    if (!client) return;
    if (playingVideoUrl) URL.revokeObjectURL(playingVideoUrl);
    try {
      const blob = await client.downloadVideo(prod.initiative_id, prod.version_id);
      playingVideoUrl = URL.createObjectURL(blob);
      playingVideoTitle = prod.name;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "视频读取失败";
    }
  }

  async function openReportArtifact(art: ArtifactRecord): Promise<void> {
    if (!baseUrl) return;
    try {
      const res = await fetch(`${baseUrl}${art.download_path}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      readingReportText = await res.text();
      readingReportTitle = art.name;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "读取报告失败";
    }
  }

  onDestroy(() => {
    if (playingVideoUrl) URL.revokeObjectURL(playingVideoUrl);
  });

  type SectionKey =
    | "flywheel"
    | "overview"
    | "opportunities"
    | "products"
    | "quotes"
    | "customers"
    | "orders"
    | "marketing"
    | "finance"
    | "agents"
    | "experiments"
    | "approvals"
    | "audit";

  const SECTIONS: Array<{ key: SectionKey; label: string }> = [
    { key: "flywheel", label: "创富与价值飞轮" },
    { key: "overview", label: "总览" },
    { key: "opportunities", label: "商机雷达" },
    { key: "products", label: "产品中心" },
    { key: "quotes", label: "报价中心" },
    { key: "customers", label: "客户中心" },
    { key: "orders", label: "订单中心" },
    { key: "marketing", label: "营销中心" },
    { key: "finance", label: "财务中心" },
    { key: "agents", label: "Agent与技能" },
    { key: "experiments", label: "实验中心" },
    { key: "approvals", label: "审批中心" },
    { key: "audit", label: "审计中心" },
  ];

  let activeSection: SectionKey = "flywheel";
  let currency = "USD";
  let originFilter: "all" | "real" | "simulation" = "all";
  let searchQuery = "";
  let loading = false;
  let busy = false;
  let errorMsg = "";
  let noticeMsg = "";
  let snapshot: MoneyCenterSnapshot | null = null;
  let timeline: MoneyCenterTimelineEvent[] = [];

  // Interactive Commander-routed form states (default simulation unless operator explicitly switches)
  let newCustName = "";
  let newCustNeeds = "";
  let newCustOrigin: "real" | "simulation" = "simulation";

  let newProdName = "";
  let newProdType = "cantonese_tech_video";
  let newProdOrigin: "real" | "simulation" = "simulation";

  let newQuoteTier: "starter" | "standard" | "pro" | "enterprise" = "standard";
  let newQuoteBilling: "per_unit" | "per_project" | "monthly" | "usage_based" | "custom" = "per_project";
  let newQuotePriceMinor = 4900;
  let newQuoteGpuCostMinor = 200;
  let newQuoteHumanCostMinor = 600;
  let newQuoteOrigin: "real" | "simulation" = "simulation";

  let newResearchTitle = "";
  let newResearchTarget = "";
  let newResearchCounter = "需通过种子客户实测验证付费意愿";
  let newResearchOrigin: "real" | "simulation" = "simulation";
  let liveResearchQuery = "";

  async function loadSnapshot(): Promise<void> {
    if (!baseUrl) return;
    loading = true;
    errorMsg = "";
    try {
      const [res, tl, synRes] = await Promise.all([
        fetchMoneyCenterSnapshot(baseUrl, token, currency),
        fetchMoneyCenterTimeline(baseUrl, token).catch(() => ({ timeline: [] as MoneyCenterTimelineEvent[] })),
        fetchSynergySnapshot(baseUrl, token).catch(() => null),
      ]);
      snapshot = res.snapshot;
      timeline = Array.isArray(tl.timeline) ? tl.timeline : [];
      if (synRes?.synergy?.recent_wealth_builds) {
        builtVault = synRes.synergy.recent_wealth_builds;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "加载 Money Center 数据失败";
    } finally {
      loading = false;
    }
  }

  async function runAutopilot(): Promise<void> {
    if (!baseUrl || busy) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/optimize", {
        data_origin: originFilter === "simulation" ? "simulation" : "real",
      });
      noticeMsg = `自主经营优化（Observe→Analyze→Propose）已完成（Ticket ${res.ticket_id}），改进提案已写入 ImprovementStore 等待人工评审（未自动晋级）。`;
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "执行自主经营优化失败";
    } finally {
      busy = false;
    }
  }

  async function createProductForm(): Promise<void> {
    if (!baseUrl || busy || !newProdName.trim()) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/products", {
        name: newProdName.trim(),
        product_type: newProdType,
        version: "1.0.0",
        data_origin: newProdOrigin,
      });
      noticeMsg = `已通过 Commander 注册产品档案（Ticket ${res.ticket_id} · ${newProdOrigin.toUpperCase()}）。`;
      newProdName = "";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "创建产品失败";
    } finally {
      busy = false;
    }
  }

  async function createCostQuoteForm(): Promise<void> {
    if (!baseUrl || busy) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/costs/analyze", {
        tier: newQuoteTier,
        billing_model: newQuoteBilling,
        currency,
        quoted_price_minor: Number(newQuotePriceMinor) || 0,
        cost_items: {
          gpu_compute: { amount_minor: Number(newQuoteGpuCostMinor) || 0, provenance: "MEASURED", note: "本地 RX 6750 GRE" },
          human_time: { amount_minor: Number(newQuoteHumanCostMinor) || 0, provenance: "ESTIMATED", note: "人工 QA 与交付" },
        },
        data_origin: newQuoteOrigin,
      });
      noticeMsg = `已通过 Commander 完成 15 类成本核算与智能报价 2.0（Ticket ${res.ticket_id} · ${newQuoteOrigin.toUpperCase()}）。`;
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "成本核算与报价生成失败";
    } finally {
      busy = false;
    }
  }

  async function createResearchForm(): Promise<void> {
    if (!baseUrl || busy || !newResearchTitle.trim()) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/research", {
        title: newResearchTitle.trim(),
        target_customer: newResearchTarget.trim() || "中小科技团队与独立创作者",
        market_demand: { summary: `商业中枢发起研究：${newResearchTitle.trim()}`, epistemic_status: "ESTIMATED" },
        pain_points: ["本地化部署成本高", "内容与交付缺乏可复用模板"],
        competitors: [],
        competitor_price_range: { min_minor: 1900, max_minor: 19900, epistemic_status: "ESTIMATED" },
        estimated_cost_minor: 600,
        estimated_price_minor: 4900,
        currency,
        evidence_sources: [],
        counter_evidence: [newResearchCounter.trim() || "需通过真实客户验证付费意愿"],
        validation_tasks: ["采集竞品公开定价与目标客户访谈"],
        data_origin: newResearchOrigin,
      });
      noticeMsg = `已通过 Commander 生成结构化商业研究报告（Ticket ${res.ticket_id} · 结论已标注 ESTIMATED）。`;
      newResearchTitle = "";
      newResearchTarget = "";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "生成商业研究报告失败";
    } finally {
      busy = false;
    }
  }

  async function runLiveResearchForm(): Promise<void> {
    if (!baseUrl || busy || !liveResearchQuery.trim()) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/research/live", {
        query: liveResearchQuery.trim(),
        target_customer: newResearchTarget.trim() || "独立创作者与中小科技团队",
        currency,
        data_origin: newResearchOrigin,
      });
      noticeMsg = `已通过 Commander 完成公网实时商业信号采集与入库（Ticket ${res.ticket_id}）。`;
      liveResearchQuery = "";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "公网实时研究失败";
    } finally {
      busy = false;
    }
  }

  async function runLocalSynthesisForm(): Promise<void> {
    if (!baseUrl || busy || !liveResearchQuery.trim()) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/research/synthesize", {
        query: liveResearchQuery.trim(),
        target_customer: newResearchTarget.trim() || "独立创作者与中小科技团队",
        currency,
        data_origin: newResearchOrigin,
      });
      noticeMsg = `已通过 Commander 完成公网信号 + 本地 LM Studio 商业蓝图综合（Ticket ${res.ticket_id} · 综合结论已标 ESTIMATED）。`;
      liveResearchQuery = "";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "本地 LM Studio 综合调研失败";
    } finally {
      busy = false;
    }
  }

  async function createCustomerQuick(): Promise<void> {
    if (!baseUrl || busy || !newCustName.trim()) return;
    busy = true;
    noticeMsg = "";
    errorMsg = "";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/customers", {
        name: newCustName.trim(),
        needs_summary: newCustNeeds.trim() || "待需求沟通",
        data_origin: newCustOrigin,
      });
      noticeMsg = `已通过 Commander 创建客户档案（Ticket ${res.ticket_id} · ${newCustOrigin.toUpperCase()}）。`;
      newCustName = "";
      newCustNeeds = "";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "创建客户失败";
    } finally {
      busy = false;
    }
  }

  function matchesFilter<T extends { data_origin?: string }>(items: T[]): T[] {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (originFilter !== "all" && item.data_origin && item.data_origin !== originFilter) {
        return false;
      }
      if (!q) return true;
      return JSON.stringify(item).toLowerCase().includes(q);
    });
  }

  onMount(() => {
    if (connected && baseUrl) void loadSnapshot();
  });

  $: if (connected && baseUrl && !snapshot && !loading) {
    void loadSnapshot();
  }
</script>

<section class="mc-shell">
  <header class="view-head">
    <div>
      <h1>第 4 线 · <em>我的成品库与卖货台</em></h1>
      <p>你用 Muse 做出来的所有可交互软件、宣传视频和五大平台卖货文案都存放在这里，随时点开试用、复制文案去发帖，或下载 ZIP 发给买家。</p>
    </div>
    <div class="view-head-meta mc-controls">
      <button type="button" class="btn is-primary" onclick={() => onNavigate("overview")}>
        ⚡ 去一键再造一套新产品
      </button>
      <button type="button" class="btn is-ghost" onclick={() => (showAdvancedErp = !showAdvancedErp)}>
        {showAdvancedErp ? "收起高级店铺账本" : "展开高级店铺账本与CRM"}
      </button>
    </div>
  </header>

  {#if errorMsg}
    <div class="mc-banner is-error">{errorMsg}</div>
  {/if}
  {#if noticeMsg}
    <div class="mc-banner is-ok">{noticeMsg}</div>
  {/if}

  <!-- Clean Beginner Product Vault -->
  <div class="vault-box">
    <div class="mc-kpis" style="margin-bottom: 14px;">
      <article class="mc-kpi">
        <span>已做好的全套可卖产品包</span>
        <strong>{builtVault.length} 套</strong>
        <small>含离线软件 + 视频 + 5张首图 + 卖货文案</small>
      </article>
      <article class="mc-kpi">
        <span>真实已入账收入</span>
        <strong>{snapshot?.overview?.real_settled_revenue_formatted ?? "$0.00"}</strong>
        <small>成交后可在高级账本登记实收订单</small>
      </article>
      <article class="mc-kpi">
        <span>真实净利润</span>
        <strong>{snapshot?.overview?.real_net_profit_formatted ?? "$0.00"}</strong>
        <small>数字产品边际复制成本为 0</small>
      </article>
    </div>

    {#if builtVault.length > 0}
      <div class="vault-grid">
        {#each builtVault as item (item.factory_id)}
          <div class="vault-card">
            <div class="vc-top">
              <span class="mc-badge">{item.archetype_badge ?? "🛠️ 完整套件"}</span>
              <small>{item.created_at?.slice(0, 16).replace("T", " ")}</small>
            </div>
            <h3>{item.topic}</h3>
            <p class="mc-muted">适合卖给：{item.target_buyer}</p>
            <div class="vc-btns">
              <button
                type="button"
                class="v-btn gold"
                onclick={() => {
                  vaultModalTab = "app";
                  vaultModalFactoryId = item.factory_id;
                }}
              >
                🖥️ 直接试用软件成品
              </button>
              <button
                type="button"
                class="v-btn"
                onclick={() => {
                  vaultModalTab = "sell";
                  vaultModalFactoryId = item.factory_id;
                }}
              >
                💰 一键复制卖货文案
              </button>
              <button
                type="button"
                class="v-btn"
                onclick={async () => {
                  const r = await openWealthFactoryFolder(baseUrl, token, item.factory_id);
                  noticeMsg = `📂 已打开本地文件夹：${r.folder_path}`;
                }}
              >
                📂 打开电脑文件夹
              </button>
              <button
                type="button"
                class="v-btn"
                onclick={async () => {
                  const b = await fetchFactoryAssetBlob(baseUrl, token, item.factory_id, "release_bundle.zip", true);
                  const u = URL.createObjectURL(b);
                  const a = document.createElement("a");
                  a.href = u;
                  a.download = `${item.factory_id}_完整可卖成品包.zip`;
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(u), 3000);
                }}
              >
                📦 下载发货包 (.zip)
              </button>
            </div>
          </div>
        {/each}
      </div>
    {:else}
      <div class="vault-empty">
        <p>你的成品库还是空的，不需要任何准备，现在点一下按钮就能自动生成第 1 套完整产品！</p>
        <button type="button" class="v-btn gold lg" onclick={() => onNavigate("overview")}>
          ⚡ 去「造物」一键生成我的第 1 套赚钱产品
        </button>
      </div>
    {/if}

    <!-- Standalone Videos & Research Reports + 10-Second Real Sale Bookkeeping -->
    <div class="mc-grid-2" style="margin-top: 8px;">
      <div class="mc-card">
        <h3>💰 卖出第一单了？10 秒记一笔真实收入（同步加修真修为）</h3>
        <p class="mc-muted">把成品发到小红书/闲鱼/微信收款后，在这里记一笔真实入账，同时自动点亮奇经八脉与修为！</p>
        <div class="quick-sale-row">
          <input
            type="text"
            bind:value={saleTitle}
            placeholder={builtVault[0]?.topic ?? "卖出的产品名称（不填默认选最新产品）"}
          />
          <select bind:value={saleChannel}>
            <option value="xiaohongshu">小红书成交</option>
            <option value="xianyu">闲鱼自动发货</option>
            <option value="wechat">微信私域收款</option>
            <option value="gumroad">Gumroad 出海</option>
          </select>
          <input type="number" min="1" step="1" bind:value={saleAmount} style="max-width: 96px;" title="入账金额 (USD)" />
          <button type="button" class="v-btn gold" disabled={saleBusy || !connected} onclick={submitQuickSale}>
            {saleBusy ? "入账中..." : "✓ 确认收款入账"}
          </button>
        </div>
      </div>

      <div class="mc-card">
        <h3>🎬 独立视频（{products.filter((p) => p.video_path).length} 部）与 📄 调研报告（{artifacts.length} 份）</h3>
        <div class="mc-list" style="max-height: 180px; overflow: auto;">
          {#each products.filter((p) => p.video_path).slice(0, 4) as vp (vp.id)}
            <div class="mc-row">
              <div>
                <strong>🎬 {vp.name}</strong>
                <small>{vp.modified_at?.slice(0, 16).replace("T", " ")}</small>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="v-btn" onclick={() => playStandaloneVideo(vp)}>▶️ 播放</button>
                <button type="button" class="v-btn gold" onclick={() => onLaunchOneClick(vp.name, "full_loop")}>⚡ 升级成产品包</button>
              </div>
            </div>
          {/each}
          {#each artifacts.slice(0, 4) as art (art.id)}
            <div class="mc-row">
              <div>
                <strong>📄 {art.name}</strong>
                <small>{art.modified_at?.slice(0, 16).replace("T", " ")}</small>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="v-btn" onclick={() => openReportArtifact(art)}>阅读报告</button>
              </div>
            </div>
          {/each}
          {#if products.filter((p) => p.video_path).length === 0 && artifacts.length === 0}
            <p class="mc-muted">暂无独立视频或报告，在「视频」或「调研」生成后会自动汇总到这里。</p>
          {/if}
        </div>
      </div>
    </div>
  </div>

  {#if playingVideoUrl}
    <div class="vault-modal-bg" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) { URL.revokeObjectURL(playingVideoUrl); playingVideoUrl = ""; } }}>
      <dialog open class="vault-sub-dialog">
        <div class="vc-top">
          <b>🎬 {playingVideoTitle}</b>
          <button type="button" class="v-btn" onclick={() => { URL.revokeObjectURL(playingVideoUrl); playingVideoUrl = ""; }}>关闭</button>
        </div>
        <!-- svelte-ignore a11y_media_has_caption -->
        <video controls autoplay playsinline src={playingVideoUrl} style="width:100%;max-height:70vh;border-radius:8px;background:#000;"></video>
      </dialog>
    </div>
  {/if}

  {#if readingReportText}
    <div class="vault-modal-bg" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) readingReportText = ""; }}>
      <dialog open class="vault-sub-dialog wide">
        <div class="vc-top">
          <b>📄 {readingReportTitle}</b>
          <button type="button" class="v-btn" onclick={() => (readingReportText = "")}>关闭</button>
        </div>
        <pre class="vault-rep-pre">{readingReportText}</pre>
      </dialog>
    </div>
  {/if}

  {#if vaultModalFactoryId}
    <ProductDeliveryModal
      {baseUrl}
      {token}
      factoryId={vaultModalFactoryId}
      initialTab={vaultModalTab}
      onClose={() => (vaultModalFactoryId = "")}
    />
  {/if}

  {#if showAdvancedErp}
    <div class="mc-controls" style="margin-top: 8px;">
      <select bind:value={currency} onchange={() => loadSnapshot()} aria-label="币种">
        <option value="USD">USD</option>
        <option value="HKD">HKD</option>
        <option value="CNY">CNY</option>
      </select>
      <select bind:value={originFilter} aria-label="数据来源筛选">
        <option value="all">全部数据 (REAL + SIM)</option>
        <option value="real">仅真实数据 (REAL)</option>
        <option value="simulation">仅模拟数据 (SIMULATION)</option>
      </select>
      <input
        type="search"
        bind:value={searchQuery}
        placeholder="搜索商机 / 产品 / 客户 / 订单..."
        class="mc-search"
      />
      <button type="button" class="btn" onclick={() => loadSnapshot()} disabled={loading}>
        {loading ? "刷新中..." : "刷新账本"}
      </button>
    </div>

  <nav class="mc-tabs" aria-label="Money Center 模块导航">
    {#each SECTIONS as sec (sec.key)}
      <button
        type="button"
        class="mc-tab"
        class:is-active={activeSection === sec.key}
        onclick={() => (activeSection = sec.key)}
      >
        {sec.label}
      </button>
    {/each}
  </nav>

  {#if activeSection === "flywheel"}
    <div id="wealth-flywheel">
      <WealthFlywheelStudio {baseUrl} {token} {connected} />
    </div>
  {:else if !snapshot && loading}
    <div class="mc-empty">正在从 Muse Money Engine 加载实时数据...</div>
  {:else if !snapshot}
    <div class="mc-empty">暂未连接到本地 Muse API 服务，请先启动本地后端后点击刷新。</div>
  {:else if activeSection === "overview"}
    <div class="mc-kpis">
      <article class="mc-kpi">
        <span>真实已结算收入 (REAL)</span>
        <strong>{snapshot.overview.real_settled_revenue_formatted}</strong>
        <small>仅含经核验凭证 · 模拟永不混入</small>
      </article>
      <article class="mc-kpi">
        <span>真实净利润 (REAL)</span>
        <strong>{snapshot.overview.real_net_profit_formatted}</strong>
        <small>实收 - 退款 - 手续费 - 已测成本</small>
      </article>
      <article class="mc-kpi">
        <span>商机池 / 真实产品</span>
        <strong>{snapshot.overview.opportunities_count} / {snapshot.overview.products_real_count}</strong>
        <small>模拟产品: {snapshot.overview.products_sim_count}</small>
      </article>
      <article class="mc-kpi">
        <span>真实订单 / 待审批项</span>
        <strong>{snapshot.overview.orders_real_count} / {snapshot.overview.pending_approvals_count}</strong>
        <small>审计链状态: {snapshot.overview.audit_chain_ok ? "VERIFIED" : "ALERT"}</small>
      </article>
    </div>

    <div class="mc-grid-2">
      <div class="mc-card">
        <h3>真实账本 vs 模拟账本隔离状态</h3>
        <p class="mc-muted">{snapshot.finance.accounting_invariant}</p>
        <div class="mc-kv">
          <div><span>REAL 订单数</span><b>{snapshot.finance.real.order_count}</b></div>
          <div><span>REAL 实收</span><b>{snapshot.finance.real.settled_revenue_formatted}</b></div>
          <div><span>SIMULATION 订单数</span><b class="mc-sim-tag">{snapshot.finance.simulation.order_count} [SIM]</b></div>
          <div><span>SIMULATION 模拟实收</span><b class="mc-sim-tag">{snapshot.finance.simulation.settled_revenue_formatted} [SIM]</b></div>
        </div>
      </div>

      <div class="mc-card">
        <h3>快速录入客户线索（经 Commander 调度）</h3>
        <div class="mc-form">
          <input type="text" bind:value={newCustName} placeholder="客户/联系人名称" />
          <input type="text" bind:value={newCustNeeds} placeholder="需求摘要（如：粤语 AI 科技短视频系列）" />
          <select bind:value={newCustOrigin}>
            <option value="simulation">SIMULATION（测试/演练）</option>
            <option value="real">REAL（真实业务线索）</option>
          </select>
          <button type="button" class="btn is-primary" onclick={createCustomerQuick} disabled={busy || !newCustName.trim()}>
            提交 Commander 创建
          </button>
        </div>
      </div>
    </div>

    <div class="mc-card">
      <h3>统一商业任务时间线（研究 → 产品 → 报价 → 订单 → 利润）</h3>
      {#if !timeline.length}
        <p class="mc-empty">暂无商业时间线记录。通过下方表单或 `muse money` CLI 创建记录后自动呈现。</p>
      {:else}
        <div class="mc-list">
          {#each matchesFilter(timeline) as ev (`${ev.stage}-${ev.entity_id}-${ev.at}`)}
            <div class="mc-row">
              <div>
                <strong>[{ev.stage.toUpperCase()}] {ev.title}</strong>
                <small>{ev.entity_id} · {ev.at}</small>
              </div>
              <span class="mc-badge" class:is-sim={ev.data_origin === "simulation"}>{ev.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "opportunities"}
    <div class="mc-card">
      <h3>公网实时商业信号采集（GitHub API · 提示注入过滤 · VERIFIED 证据留痕）</h3>
      <div class="mc-form">
        <input type="text" bind:value={liveResearchQuery} placeholder="输入实时检索关键词（如：cantonese tts video automation）" />
        <button type="button" class="btn is-primary" onclick={runLiveResearchForm} disabled={busy || !liveResearchQuery.trim()}>
          提交 Commander 执行公网实时调研
        </button>
        <button type="button" class="btn" onclick={runLocalSynthesisForm} disabled={busy || !liveResearchQuery.trim()}>
          实时采集 + 本地 LM Studio 商业综合
        </button>
      </div>
    </div>
    <div class="mc-card">
      <h3>发起结构化商业研究（自动标注 MEASURED / VERIFIED / ESTIMATED / MISSING）</h3>
      <div class="mc-form">
        <input type="text" bind:value={newResearchTitle} placeholder="研究课题名称（如：粤语科技短视频批量生产套餐）" />
        <input type="text" bind:value={newResearchTarget} placeholder="目标客户画像" />
        <input type="text" bind:value={newResearchCounter} placeholder="必填反向证据 / 风险假设" />
        <select bind:value={newResearchOrigin}>
          <option value="simulation">SIMULATION</option>
          <option value="real">REAL</option>
        </select>
        <button type="button" class="btn is-primary" onclick={createResearchForm} disabled={busy || !newResearchTitle.trim()}>
          提交 Commander 生成研究报告
        </button>
      </div>
    </div>
    <div class="mc-card">
      <h3>商机雷达（{snapshot.opportunities.length}）</h3>
      {#if !snapshot.opportunities.length}
        <p class="mc-empty">暂无商机记录。可运行 <code>python -m muse.cli business autonomous --live-discover</code> 发现真实机会。</p>
      {:else}
        <div class="mc-list">
          {#each snapshot.opportunities as opp (opp.id)}
            <div class="mc-row">
              <div>
                <strong>{opp.title}</strong>
                <small>{opp.customer_segment} · 状态: {opp.status}</small>
              </div>
              <span class="mc-badge">评分 {opp.score}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "products"}
    {@const items = matchesFilter(snapshot.products)}
    <div class="mc-card">
      <h3>产品创建表单（经 Commander 注册产品工厂档案）</h3>
      <div class="mc-form">
        <input type="text" bind:value={newProdName} placeholder="产品名称（如：粤语科技短视频本地工作流 v1）" />
        <select bind:value={newProdType}>
          <option value="cantonese_tech_video">粤语科技短视频</option>
          <option value="ai_short_video">AI 短视频服务</option>
          <option value="digital_product_kit">数字产品与工具包</option>
          <option value="ai_automation_workflow">AI 自动化工作流</option>
          <option value="enterprise_knowledge_assistant">企业知识库助手</option>
          <option value="industry_solution">行业解决方案</option>
        </select>
        <select bind:value={newProdOrigin}>
          <option value="simulation">SIMULATION</option>
          <option value="real">REAL</option>
        </select>
        <button type="button" class="btn is-primary" onclick={createProductForm} disabled={busy || !newProdName.trim()}>
          提交 Commander 创建产品
        </button>
      </div>
    </div>
    <div class="mc-card">
      <h3>产品工厂档案（{items.length}）</h3>
      {#if !items.length}
        <p class="mc-empty">当前筛选条件下暂无产品记录。</p>
      {:else}
        <div class="mc-list">
          {#each items as prod (prod.id)}
            <div class="mc-row">
              <div>
                <strong>{prod.name}</strong>
                <small>{prod.product_type} · v{prod.version} · 渲染层级: {prod.render_tier} · QA: {prod.qa_status}</small>
                {#if prod.package_sha256}
                  <small class="mc-mono">SHA256: {prod.package_sha256.slice(0, 16)}...</small>
                {/if}
              </div>
              <span class="mc-badge" class:is-sim={prod.data_origin === "simulation"}>{prod.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "quotes"}
    {@const items = matchesFilter(snapshot.quotes)}
    <div class="mc-card">
      <h3>成本录入与智能报价 2.0 表单（15 类成本 · 区分已测/估算/缺失）</h3>
      <div class="mc-form">
        <select bind:value={newQuoteTier}>
          <option value="starter">入门版 (starter)</option>
          <option value="standard">标准版 (standard)</option>
          <option value="pro">专业版 (pro)</option>
          <option value="enterprise">企业定制版 (enterprise)</option>
        </select>
        <select bind:value={newQuoteBilling}>
          <option value="per_project">按项目计费</option>
          <option value="per_unit">按件计费</option>
          <option value="monthly">按月订阅</option>
          <option value="usage_based">按使用量计费</option>
          <option value="custom">定制报价</option>
        </select>
        <input type="number" bind:value={newQuotePriceMinor} placeholder="报价（分/minor units）" />
        <input type="number" bind:value={newQuoteGpuCostMinor} placeholder="本地 GPU 实测成本（分）" />
        <input type="number" bind:value={newQuoteHumanCostMinor} placeholder="人工估算成本（分）" />
        <select bind:value={newQuoteOrigin}>
          <option value="simulation">SIMULATION</option>
          <option value="real">REAL</option>
        </select>
        <button type="button" class="btn is-primary" onclick={createCostQuoteForm} disabled={busy}>
          提交 Commander 核算成本并报价
        </button>
      </div>
    </div>
    <div class="mc-card">
      <h3>成本与多档报价中心（{items.length}）</h3>
      {#if !items.length}
        <p class="mc-empty">暂无报价记录。</p>
      {:else}
        <div class="mc-list">
          {#each items as qt (qt.id)}
            <div class="mc-row">
              <div>
                <strong>{qt.id} · {qt.tier.toUpperCase()} ({qt.billing_model}) · v{qt.version}</strong>
                <small>报价 {qt.quoted_price_formatted} · 总成本 {qt.total_cost_formatted} · 预计毛利率 {qt.projected_margin_pct}% · 盈亏平衡 {qt.break_even_units ?? "N/A"} 单</small>
              </div>
              <span class="mc-badge" class:is-sim={qt.data_origin === "simulation"}>{qt.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "customers"}
    {@const items = matchesFilter(snapshot.customers)}
    <div class="mc-card">
      <h3>CRM 客户中心（联系方式自动脱敏 · {items.length}）</h3>
      {#if !items.length}
        <p class="mc-empty">暂无客户记录。</p>
      {:else}
        <div class="mc-list">
          {#each items as c (c.id)}
            <div class="mc-row">
              <div>
                <strong>{c.name} {c.organization ? `(${c.organization})` : ""}</strong>
                <small>阶段: {c.stage} · 来源: {c.source} · 联系: {c.contact_value || "未填写"} · 需求: {c.needs_summary}</small>
              </div>
              <span class="mc-badge" class:is-sim={c.data_origin === "simulation"}>{c.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "orders"}
    {@const items = matchesFilter(snapshot.orders)}
    <div class="mc-card">
      <h3>订单与交付追踪中心（无交付凭据不可标为已交付 · {items.length}）</h3>
      {#if !items.length}
        <p class="mc-empty">暂无订单记录。</p>
      {:else}
        <div class="mc-list">
          {#each items as o (o.id)}
            <div class="mc-row">
              <div>
                <strong>{o.id} · {o.order_amount_formatted}（已核验实收 {o.paid_amount_formatted}）</strong>
                <small>订单状态: {o.order_status} · 收入状态: {o.revenue_status} · 审批: {o.approval_status} · 交付文件数: {o.delivery_artifacts.length}</small>
              </div>
              <span class="mc-badge" class:is-sim={o.data_origin === "simulation"}>{o.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "marketing"}
    {@const items = matchesFilter(snapshot.marketing_packs)}
    <div class="mc-card">
      <h3>多平台营销中心（默认 DRAFT_ONLY · {items.length}）</h3>
      {#if !items.length}
        <p class="mc-empty">暂无营销素材包。</p>
      {:else}
        <div class="mc-list">
          {#each items as m (m.id)}
            <div class="mc-row">
              <div>
                <strong>{m.title}</strong>
                <small>平台: {m.platforms.join(", ")} · 模式: {m.publish_mode} · 审批: {m.approval_status}</small>
              </div>
              <span class="mc-badge" class:is-sim={m.data_origin === "simulation"}>{m.data_origin.toUpperCase()}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "finance"}
    <div class="mc-grid-2">
      <div class="mc-card">
        <h3>真实经营账本 (REAL · {snapshot.finance.currency})</h3>
        <div class="mc-kv">
          <div><span>订单总额</span><b>{snapshot.finance.real.order_amount_minor} minor</b></div>
          <div><span>已核验实收</span><b>{snapshot.finance.real.settled_revenue_formatted}</b></div>
          <div><span>已测生产成本</span><b>{snapshot.finance.real.measured_production_cost_minor} minor</b></div>
          <div><span>真实净利润</span><b>{snapshot.finance.real.real_net_profit_formatted}</b></div>
          <div><span>账本哈希链校验</span><b>{snapshot.finance.real.ledger_chain_ok ? "PASS" : "FAIL"}</b></div>
        </div>
      </div>
      <div class="mc-card">
        <h3>模拟演练账本 (SIMULATION · 严格隔离)</h3>
        <div class="mc-kv">
          <div><span>模拟订单数</span><b class="mc-sim-tag">{snapshot.finance.simulation.order_count}</b></div>
          <div><span>模拟已收</span><b class="mc-sim-tag">{snapshot.finance.simulation.settled_revenue_formatted}</b></div>
          <div><span>模拟净利润</span><b class="mc-sim-tag">{snapshot.finance.simulation.real_net_profit_formatted}</b></div>
          <div><span>隔离状态</span><b>{snapshot.finance.isolation_verified ? "ISOLATED" : "CHECK"}</b></div>
        </div>
      </div>
    </div>
  {:else if activeSection === "agents"}
    <div class="mc-grid-2">
      <div class="mc-card">
        <h3>13 个按需专业 Agent 岗位（唯一调度：{snapshot.agents.commander}）</h3>
        <div class="mc-list">
          {#each snapshot.agents.specialists as ag (ag.role)}
            <div class="mc-row">
              <div>
                <strong>{ag.title}</strong>
                <small>{ag.responsibility}</small>
              </div>
              <span class="mc-badge">{ag.permission_level}</span>
            </div>
          {/each}
        </div>
      </div>
      <div class="mc-card">
        <h3>统一 Skill Registry 与 Top-30 融合技能（{snapshot.agents.skills.length}）</h3>
        <div class="mc-list">
          {#each snapshot.agents.skills as sk (sk.skill_id)}
            <div class="mc-row">
              <div>
                <strong>{sk.name}</strong>
                <small>{sk.skill_id} · {sk.license} · {sk.purpose}</small>
              </div>
              <span class="mc-badge">{sk.permission_level}</span>
            </div>
          {/each}
        </div>
      </div>
    </div>
  {:else if activeSection === "experiments"}
    <div class="mc-card">
      <h3>实验与持续进化中心（禁止自批 · {snapshot.experiments.length}）</h3>
      {#if !snapshot.experiments.length}
        <p class="mc-empty">暂无改进提案。点击右上角「运行 Autopilot 诊断」可基于当前基线生成待审提案。</p>
      {:else}
        <div class="mc-list">
          {#each snapshot.experiments as exp (exp.id)}
            <div class="mc-row">
              <div>
                <strong>{exp.title}</strong>
                <small>目标: {exp.target_capability} · 状态: {exp.status} · 风险: {exp.risk_level}</small>
              </div>
              <span class="mc-badge">{exp.status}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "approvals"}
    <div class="mc-card">
      <h3>高风险与外部动作审批中心（L3/L4 · {snapshot.approvals.length}）</h3>
      {#if !snapshot.approvals.length}
        <p class="mc-empty">当前无待审批事项。</p>
      {:else}
        <div class="mc-list">
          {#each snapshot.approvals as item (item.entity_id)}
            <div class="mc-row">
              <div>
                <strong>{item.title}</strong>
                <small>{item.entity_type} · {item.entity_id}</small>
              </div>
              <span class="mc-badge is-sim">{item.status}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else if activeSection === "audit"}
    <div class="mc-card">
      <h3>防篡改审计中心（Hash-Chain {snapshot.audit.ok ? "VALID" : "INVALID"} · 共 {snapshot.audit.count} 条）</h3>
      {#if !snapshot.audit.tail.length}
        <p class="mc-empty">暂无审计记录。</p>
      {:else}
        <div class="mc-list">
          {#each snapshot.audit.tail as row, idx (idx)}
            <div class="mc-row">
              <div>
                <strong>{row.action} · {row.entity_id}</strong>
                <small>{row.at} · 执行主体: {row.actor} · 来源: {row.data_origin}</small>
              </div>
              <span class="mc-badge" class:is-sim={row.data_origin === "simulation"}>{row.data_origin}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
  {/if}
</section>

<style>
  .vault-box { display: grid; gap: 12px; }
  .vault-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 14px; }
  .vault-card { background: var(--panel, #10131c); border: 1px solid var(--hair, #212734); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 8px; }
  .vc-top { display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; color: var(--muted); }
  .vault-card h3 { margin: 2px 0; font-size: 15.5px; line-height: 1.4; color: var(--ivory); }
  .vc-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: auto; padding-top: 8px; }
  .v-btn { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--hair, #212734); background: var(--panel-2, #141824); color: var(--ivory-2, #cfc9bc); font-size: 12px; font-weight: 600; cursor: pointer; }
  .v-btn.gold { border-color: rgba(224, 178, 82, 0.8); background: linear-gradient(135deg, #e8be63, #c69130); color: #120d05; font-weight: 700; }
  .v-btn.lg { padding: 12px 22px; font-size: 14.5px; }
  .vault-empty { padding: 40px 20px; text-align: center; border: 1px dashed var(--hair, #212734); border-radius: 12px; background: rgba(13, 18, 28, 0.7); display: grid; justify-items: center; gap: 12px; color: var(--muted, #8d95a3); }
  .quick-sale-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .quick-sale-row input, .quick-sale-row select { flex: 1; min-width: 120px; background: rgba(6, 8, 13, 0.92); border: 1px solid var(--hair-soft); color: var(--ivory); padding: 8px 10px; border-radius: 7px; font-size: 12.5px; }
  .vault-modal-bg { position: fixed; inset: 0; z-index: 945; background: rgba(4, 6, 11, 0.82); display: flex; align-items: center; justify-content: center; padding: 20px; }
  .vault-sub-dialog { margin: 0; width: min(440px, 92vw); border: 1px solid rgba(224, 178, 82, 0.5); border-radius: 12px; background: var(--ink-2, #0b0e16); color: var(--ivory, #efebe0); padding: 14px; display: grid; gap: 10px; }
  .vault-sub-dialog.wide { width: min(900px, 94vw); max-height: 85vh; }
  .vault-rep-pre { margin: 0; padding: 14px; background: var(--ink, #080a10); border-radius: 8px; max-height: 70vh; overflow: auto; white-space: pre-wrap; word-break: break-word; font-size: 13px; line-height: 1.6; }
  .mc-shell { display: grid; gap: 14px; }
  .mc-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .mc-controls select, .mc-search { background: rgba(6, 8, 13, 0.92); border: 1px solid var(--hair-soft); color: var(--ivory); padding: 6px 10px; border-radius: 6px; font-size: 12px; }
  .mc-tabs { display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--hair-soft); padding-bottom: 8px; }
  .mc-tab { background: transparent; border: 1px solid var(--hair-soft); color: var(--muted); padding: 6px 12px; border-radius: 7px; cursor: pointer; font-size: 12px; transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1), color 0.18s cubic-bezier(0.22, 1, 0.36, 1); }
  .mc-tab:hover { border-color: rgba(200, 162, 74, 0.35); color: var(--ivory); }
  .mc-tab.is-active { background: linear-gradient(180deg, rgba(200, 162, 74, 0.2), rgba(140, 108, 36, 0.12)); border-color: rgba(212, 175, 55, 0.58); color: var(--gold-hi, #f0d79b); box-shadow: inset 0 1px 0 rgba(255, 244, 212, 0.18); }
  .mc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .mc-kpi, .mc-card { background: linear-gradient(180deg, rgba(16, 20, 31, 0.94), rgba(10, 13, 21, 0.97)); border: 1px solid var(--hair-soft); border-radius: 12px; padding: 15px; box-shadow: inset 0 1px 0 rgba(255, 250, 236, 0.045); transition: border-color 0.22s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.22s cubic-bezier(0.22, 1, 0.36, 1); }
  .mc-kpi:hover, .mc-card:hover { border-color: rgba(200, 162, 74, 0.24); box-shadow: 0 14px 32px rgba(0, 0, 0, 0.38), inset 0 1px 0 rgba(255, 250, 236, 0.06); }
  .mc-kpi span { font-size: 11px; color: var(--muted); display: block; letter-spacing: 0.03em; }
  .mc-kpi strong { font-size: 22px; color: var(--ivory); display: block; margin: 6px 0; font-family: var(--font-data); font-variant-numeric: tabular-nums; }
  .mc-kpi small { font-size: 11px; color: var(--muted); }
  .mc-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
  .mc-list { display: grid; gap: 8px; margin-top: 10px; }
  .mc-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 11px 12px; border: 1px solid var(--hair-soft); border-radius: 9px; background: rgba(255,255,255,0.02); transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1); }
  .mc-row:hover { border-color: rgba(200, 162, 74, 0.28); background: rgba(200, 162, 74, 0.04); }
  .mc-row strong { display: block; color: var(--ivory); font-size: 13px; }
  .mc-row small { display: block; color: var(--muted); font-size: 11.5px; margin-top: 2px; }
  .mc-badge { font-size: 10.5px; padding: 3px 8px; border-radius: 99px; border: 1px solid rgba(110, 231, 183, 0.4); color: var(--jade, #4fb79a); white-space: nowrap; }
  .mc-badge.is-sim, .mc-sim-tag { border-color: rgba(251, 191, 36, 0.55); color: var(--amber, #d8a44a); }
  .mc-kv { display: grid; gap: 8px; margin-top: 10px; }
  .mc-kv > div { display: flex; justify-content: space-between; font-size: 12.5px; border-bottom: 1px dashed var(--hair-soft); padding-bottom: 4px; }
  .mc-form { display: grid; gap: 8px; margin-top: 10px; }
  .mc-form input, .mc-form select { background: rgba(6, 8, 13, 0.92); border: 1px solid var(--hair-soft); color: var(--ivory); padding: 8px 10px; border-radius: 6px; font-size: 12.5px; }
  .mc-banner { padding: 10px 12px; border-radius: 8px; font-size: 12.5px; }
  .mc-banner.is-error { background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.45); color: #f4b7b0; }
  .mc-banner.is-ok { background: rgba(16, 185, 129, 0.14); border: 1px solid rgba(16, 185, 129, 0.45); color: var(--jade, #4fb79a); }
  .mc-empty { color: var(--muted); font-size: 13px; padding: 16px 0; }
  .mc-muted { color: var(--muted); font-size: 12px; margin-top: 4px; }
  .mc-mono { font-family: var(--font-data); }
  .quick-sale-row input:focus-visible, .quick-sale-row select:focus-visible,
  .mc-controls select:focus-visible, .mc-search:focus-visible,
  .mc-form input:focus-visible, .mc-form select:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }
</style>
