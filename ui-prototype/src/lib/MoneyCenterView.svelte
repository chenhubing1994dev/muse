<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import {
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
  let cinemaBusyId = "";
  let cinemaProgress = 0;

  function playJadeChime(freq = 587.33): void {
    try {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ac = new AC();
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, ac.currentTime);
      osc.frequency.exponentialRampToValueAtTime(freq * 1.25, ac.currentTime + 0.14);
      gain.gain.setValueAtTime(0.001, ac.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.11, ac.currentTime + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + 0.36);
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start();
      osc.stop(ac.currentTime + 0.38);
      setTimeout(() => void ac.close().catch(() => {}), 500);
    } catch { /* ignore */ }
  }

  async function recordVaultCinema(item: WealthBuildSummary): Promise<void> {
    if (cinemaBusyId || typeof window === "undefined" || typeof MediaRecorder === "undefined") return;
    cinemaBusyId = item.factory_id;
    cinemaProgress = 1;
    errorMsg = "";
    const w = 960;
    const h = 540;
    const durMs = 5000;

    try {
      const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = "/assets/xuanji_vault_cinema.jpg";
      });

      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("画布初始化失败");

      const vStream = canvas.captureStream(30);
      let audioCtx: AudioContext | null = null;
      const tracks: MediaStreamTrack[] = [...vStream.getVideoTracks()];
      try {
        const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        audioCtx = new AC();
        const dest = audioCtx.createMediaStreamDestination();
        const master = audioCtx.createGain();
        master.gain.value = 0.22;
        master.connect(dest);
        const notes = [261.63, 293.66, 392.0, 440.0, 523.25, 587.33, 523.25, 392.0];
        const t0 = audioCtx.currentTime + 0.05;
        notes.forEach((freq, i) => {
          if (!audioCtx) return;
          const osc = audioCtx.createOscillator();
          const g = audioCtx.createGain();
          osc.type = i % 2 === 0 ? "sine" : "triangle";
          osc.frequency.setValueAtTime(freq, t0 + i * 0.56);
          g.gain.setValueAtTime(0.001, t0 + i * 0.56);
          g.gain.exponentialRampToValueAtTime(0.30, t0 + i * 0.56 + 0.08);
          g.gain.exponentialRampToValueAtTime(0.001, t0 + i * 0.56 + 0.72);
          osc.connect(g);
          g.connect(master);
          osc.start(t0 + i * 0.56);
          osc.stop(t0 + i * 0.56 + 0.78);
        });
        tracks.push(...dest.stream.getAudioTracks());
      } catch {
        audioCtx = null;
      }

      const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
        ? "video/webm;codecs=vp9,opus"
        : MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
          ? "video/webm;codecs=vp8,opus"
          : "video/webm";
      const chunks: BlobPart[] = [];
      const rec = new MediaRecorder(new MediaStream(tracks), { mimeType: mime, videoBitsPerSecond: 2_400_000 });
      rec.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };
      const done = new Promise<void>((resolve) => {
        rec.onstop = () => resolve();
      });
      rec.start(120);

      const badge = (item.archetype_badge ?? "东方雅集成品").replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+\s*/, "");
      const title = item.topic || "璇玑精品套件";
      const buyer = item.target_buyer ? `适用人群 · ${item.target_buyer}` : "离线即用 · 边际复制零成本";
      const highlights = [
        "离线可交互成品，点开即用",
        "自带多平台发布文案与视觉首图",
        "本地有声直出，无需压缩解包",
      ];

      const startTs = performance.now();
      await new Promise<void>((resolve) => {
        const draw = (now: number) => {
          const elapsed = now - startTs;
          const p = Math.min(1, elapsed / durMs);
          cinemaProgress = Math.max(1, Math.min(99, Math.round(p * 100)));

          ctx.fillStyle = "#16221e";
          ctx.fillRect(0, 0, w, h);
          if (bgImg) {
            const scale = 1.0 + p * 0.08;
            const dw = w * scale;
            const dh = h * scale;
            ctx.save();
            ctx.globalAlpha = 0.90;
            ctx.drawImage(bgImg, (w - dw) * 0.5, (h - dh) * 0.5, dw, dh);
            ctx.restore();
          }

          const scrim = ctx.createLinearGradient(0, 0, w, h);
          scrim.addColorStop(0, "rgba(18, 29, 25, 0.70)");
          scrim.addColorStop(0.55, "rgba(21, 33, 28, 0.44)");
          scrim.addColorStop(1, "rgba(14, 21, 18, 0.78)");
          ctx.fillStyle = scrim;
          ctx.fillRect(0, 0, w, h);

          const sweepX = -220 + p * (w + 440);
          const sweep = ctx.createLinearGradient(sweepX - 110, 0, sweepX + 110, h);
          sweep.addColorStop(0, "rgba(201, 169, 106, 0)");
          sweep.addColorStop(0.5, "rgba(226, 200, 140, 0.16)");
          sweep.addColorStop(1, "rgba(201, 169, 106, 0)");
          ctx.fillStyle = sweep;
          ctx.fillRect(0, 0, w, h);

          ctx.strokeStyle = "rgba(201, 169, 106, 0.66)";
          ctx.lineWidth = 2;
          ctx.strokeRect(20, 20, w - 40, h - 40);
          ctx.strokeStyle = "rgba(201, 169, 106, 0.28)";
          ctx.lineWidth = 1;
          ctx.strokeRect(28, 28, w - 56, h - 56);

          ctx.fillStyle = "#d9bc7a";
          ctx.font = "600 15px 'Noto Serif SC', Georgia, serif";
          ctx.fillText(`璇玑藏经阁 · ${badge.slice(0, 14)}`, 56, 86);

          const titleA = Math.min(1, p * 4.5);
          ctx.save();
          ctx.globalAlpha = titleA;
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 42px 'Noto Serif SC', 'Songti SC', serif";
          ctx.fillText(title.slice(0, 18), 56, 152);
          ctx.fillStyle = "rgba(246, 241, 231, 0.84)";
          ctx.font = "500 19px 'Noto Sans SC', sans-serif";
          ctx.fillText(buyer.slice(0, 34), 56, 194);
          ctx.restore();

          highlights.forEach((line, idx) => {
            const ip = Math.max(0, Math.min(1, (p - 0.18 - idx * 0.14) * 4));
            if (ip <= 0) return;
            const y = 252 + idx * 58;
            const x = 56 + (1 - ip) * 26;
            ctx.save();
            ctx.globalAlpha = ip;
            ctx.fillStyle = "rgba(246, 241, 231, 0.12)";
            ctx.strokeStyle = "rgba(201, 169, 106, 0.48)";
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.roundRect(x, y, 520, 42, 10);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = "#d9bc7a";
            ctx.font = "700 15px monospace";
            ctx.fillText(`0${idx + 1}`, x + 16, y + 26);
            ctx.fillStyle = "#f6f1e7";
            ctx.font = "500 17px 'Noto Sans SC', sans-serif";
            ctx.fillText(line, x + 52, y + 27);
            ctx.restore();
          });

          const pulse = 0.88 + Math.sin(p * Math.PI * 4) * 0.12;
          ctx.save();
          ctx.globalAlpha = pulse;
          ctx.fillStyle = "#b64234";
          ctx.beginPath();
          ctx.roundRect(w - 118, h - 112, 62, 62, 8);
          ctx.fill();
          ctx.strokeStyle = "rgba(246, 241, 231, 0.72)";
          ctx.lineWidth = 1.5;
          ctx.strokeRect(w - 113, h - 107, 52, 52);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 22px 'Noto Serif SC', serif";
          ctx.fillText("璇", w - 98, h - 84);
          ctx.fillText("玑", w - 98, h - 60);
          ctx.restore();

          if (elapsed < durMs) {
            requestAnimationFrame(draw);
          } else {
            resolve();
          }
        };
        requestAnimationFrame(draw);
      });

      rec.stop();
      await done;
      if (audioCtx) {
        try { await audioCtx.close(); } catch { /* ignore */ }
      }
      const blob = new Blob(chunks, { type: "video/webm" });
      if (blob.size > 0) {
        if (playingVideoUrl) URL.revokeObjectURL(playingVideoUrl);
        playingVideoUrl = URL.createObjectURL(blob);
        playingVideoTitle = `${title} · 有声宣传片`;
        playJadeChime(659.25);
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "宣传片直出失败";
    } finally {
      cinemaBusyId = "";
      cinemaProgress = 0;
    }
  }

  interface GraceWealthLedgerReport {
    engine: string;
    dir: string;
    action: string;
    totalRevenue: number;
    totalCost: number;
    netProfit: number;
    orderCount: number;
    avgTicket: number;
    marginPct: number;
    streak: number;
    wealthGrade: string;
    actionNote: string;
    elapsedMs: number;
  }

  const isDesktopRuntime = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  let graceWealth: GraceWealthLedgerReport | null = null;
  let graceWealthBusy = false;

  async function runGraceWealthAction(action: "status" | "sale" | "cost" | "reset", amount = 99): Promise<void> {
    if (graceWealthBusy) return;
    graceWealthBusy = true;
    try {
      if (isDesktopRuntime) {
        graceWealth = await invoke<GraceWealthLedgerReport>("run_grace_wealth_ledger", { action, amount });
      } else {
        const cur = graceWealth ?? {
          engine: "grace-0.3.8-web",
          dir: "browser",
          action: "status",
          totalRevenue: 0,
          totalCost: 0,
          netProfit: 0,
          orderCount: 0,
          avgTicket: 0,
          marginPct: 100,
          streak: 0,
          wealthGrade: "蓄势开单 · 静待首捷",
          actionNote: "聚宝账本已同步",
          elapsedMs: 0,
        };
        let rev = cur.totalRevenue;
        let cost = cur.totalCost;
        let orders = cur.orderCount;
        let streak = cur.streak;
        let note = cur.actionNote;
        if (action === "sale") { rev += amount; orders += 1; streak += 1; note = `实收入账 ¥${amount}（累计 ${orders} 单）`; }
        else if (action === "cost") { cost += amount; note = `成本登记 ¥${amount}`; }
        else if (action === "reset") { rev = 0; cost = 0; orders = 0; streak = 0; note = "聚宝账本已归零重算"; }
        const net = rev - cost;
        graceWealth = {
          ...cur,
          action,
          totalRevenue: rev,
          totalCost: cost,
          netProfit: net,
          orderCount: orders,
          avgTicket: orders > 0 ? Math.floor(rev / orders) : 0,
          marginPct: rev > 0 ? Math.max(0, Math.min(100, Math.floor((net * 100) / rev))) : 100,
          streak,
          wealthGrade: net >= 5000 ? "金玉满堂 · 飞轮高转" : net >= 1000 ? "财源广进 · 稳步复利" : net > 0 ? "首单告捷 · 现金流转正" : "蓄势开单 · 静待首捷",
          actionNote: note,
          elapsedMs: 0,
        };
      }
      if (action !== "status" && graceWealth) {
        noticeMsg = `[Grace 聚宝账本] ${graceWealth.actionNote}`;
        playJadeChime(action === "sale" ? 659.25 : 523.25);
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "Grace 聚宝账本调用失败";
    } finally {
      graceWealthBusy = false;
    }
  }

  async function submitQuickSale(): Promise<void> {
    if (saleBusy) return;
    if (!baseUrl || !connected) {
      await runGraceWealthAction("sale", Math.max(1, Math.round(Number(saleAmount) || 39)));
      saleTitle = "";
      return;
    }
    saleBusy = true;
    errorMsg = "";
    try {
      const title = saleTitle.trim() || builtVault[0]?.topic || "璇玑 数字生产力工具包";
      const res = await recordCreatorQuickSaleApi(baseUrl, token, {
        product_title: title,
        channel: saleChannel,
        currency: "USD",
        amount: Number(saleAmount) || 39,
      });
      noticeMsg = `已记入真实营收账本（$${res.amount.toFixed(2)}），同步奖励 +${res.cultivation_xp_awarded} 点修为。`;
      playJadeChime(587.33);
      saleTitle = "";
      await runGraceWealthAction("sale", Math.max(1, Math.round(res.amount)));
      await loadSnapshot();
      await onRefresh();
    } catch (err) {
      await runGraceWealthAction("sale", Math.max(1, Math.round(Number(saleAmount) || 39)));
      if (!graceWealth) {
        errorMsg = err instanceof Error ? err.message : "记账失败";
      }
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
    void runGraceWealthAction("status");
    if (connected && baseUrl) void loadSnapshot();
  });

  $: if (connected && baseUrl && !snapshot && !loading) {
    void loadSnapshot();
  }
</script>

<section class="mc-shell">
  <header class="view-head vault-hero">
    <div class="vault-hero-copy">
      <span class="vault-kicker">璇玑藏经阁</span>
      <h1>我的成品库与卖货台</h1>
      <p>可交互成品、有声宣传片与多平台卖货文案集中陈列，点开即用、即看即听。</p>
    </div>
    <div class="view-head-meta mc-controls">
      <button type="button" class="v-btn gold" onclick={() => onNavigate("overview")}>
        再造新品
      </button>
      <button type="button" class="v-btn" onclick={() => (showAdvancedErp = !showAdvancedErp)}>
        {showAdvancedErp ? "收起账本" : "账本明细"}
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

    <div class="mc-card" style="margin-bottom:14px;border:1px solid rgba(201,169,106,0.48);background:linear-gradient(135deg,rgba(246,241,231,0.95),rgba(236,244,239,0.9));">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
        <div>
          <strong style="color:#3f6659;">Grace 聚宝账本 · 第 44 号 ELF（离线实时记账）</strong>
          <p class="mc-muted" style="margin:4px 0 0;">
            {#if graceWealth}
              {graceWealth.wealthGrade} · 实收 ¥{graceWealth.totalRevenue} · 成本 ¥{graceWealth.totalCost} · 净利 ¥{graceWealth.netProfit}（{graceWealth.marginPct}%）· {graceWealth.orderCount} 单 · {graceWealth.elapsedMs} ms
            {:else}
              零依赖 Grace 0.3.8 本地持久化账本，离线也能 0 ms 记账并核算净利率。
            {/if}
          </p>
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          <button type="button" class="v-btn gold" disabled={graceWealthBusy} onclick={() => void runGraceWealthAction("sale", 99)}>记收 ¥99</button>
          <button type="button" class="v-btn gold" disabled={graceWealthBusy} onclick={() => void runGraceWealthAction("sale", 299)}>记收 ¥299</button>
          <button type="button" class="v-btn" disabled={graceWealthBusy} onclick={() => void runGraceWealthAction("sale", 999)}>记收 ¥999</button>
          <button type="button" class="v-btn" disabled={graceWealthBusy} onclick={() => void runGraceWealthAction("cost", 50)}>记成本 ¥50</button>
          <button type="button" class="v-btn" disabled={graceWealthBusy} onclick={() => void runGraceWealthAction("reset")}>归零重算</button>
        </div>
      </div>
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
                试用成品
              </button>
              <button
                type="button"
                class="v-btn"
                onclick={() => {
                  vaultModalTab = "sell";
                  vaultModalFactoryId = item.factory_id;
                }}
              >
                卖货文案
              </button>
              <button
                type="button"
                class="v-btn"
                onclick={async () => {
                  const r = await openWealthFactoryFolder(baseUrl, token, item.factory_id);
                  noticeMsg = `已打开本地目录：${r.folder_path}`;
                }}
              >
                打开目录
              </button>
              <button
                type="button"
                class="v-btn jade"
                disabled={!!cinemaBusyId}
                onclick={() => recordVaultCinema(item)}
              >
                {cinemaBusyId === item.factory_id ? `直出 ${cinemaProgress}%` : "直出宣传片"}
              </button>
            </div>
          </div>
        {/each}
      </div>
    {:else}
      <div class="vault-empty">
        <p>成品库尚未入藏，前往造物台即可直出首套可交互成品与有声宣传片。</p>
        <button type="button" class="v-btn gold lg" onclick={() => onNavigate("overview")}>
          去造物台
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
          <button type="button" class="v-btn gold" disabled={saleBusy || graceWealthBusy} onclick={submitQuickSale}>
            {saleBusy ? "入账中…" : "确认入账"}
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
                <button type="button" class="v-btn" onclick={() => playStandaloneVideo(vp)}>播放</button>
                <button type="button" class="v-btn gold" onclick={() => onLaunchOneClick(vp.name, "full_loop")}>升级成品</button>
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
          <b>{playingVideoTitle}</b>
          <div style="display:flex;gap:8px;align-items:center;">
            <a class="v-btn gold" href={playingVideoUrl} download={`${playingVideoTitle || "璇玑宣传片"}.webm`}>保存 .webm</a>
            <button type="button" class="v-btn" onclick={() => { URL.revokeObjectURL(playingVideoUrl); playingVideoUrl = ""; }}>关闭</button>
          </div>
        </div>
        <!-- svelte-ignore a11y_media_has_caption -->
        <video controls autoplay loop playsinline src={playingVideoUrl} style="width:100%;max-height:70vh;border-radius:10px;background:#16221e;"></video>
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
    <div class="mc-empty">正在从 璇玑 Money Engine 加载实时数据...</div>
  {:else if !snapshot}
    <div class="mc-empty">暂未连接到本地 璇玑 API 服务，请先启动本地后端后点击刷新。</div>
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
  .vault-hero {
    position: relative;
    padding: 22px 24px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.48);
    background:
      linear-gradient(95deg, rgba(246, 241, 231, 0.94) 0%, rgba(246, 241, 231, 0.82) 52%, rgba(246, 241, 231, 0.34) 100%),
      url("/assets/xuanji_vault_hero.jpg") right center / cover no-repeat;
    color: #1f2c27;
    box-shadow: 0 10px 28px rgba(31, 44, 39, 0.08);
  }
  .vault-hero-copy { max-width: 620px; }
  .vault-kicker {
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
    color: #8f6b2f;
    margin-bottom: 4px;
  }
  .vault-hero h1 { margin: 0; font-size: 22px; color: #1f2c27; font-family: "Noto Serif SC", Georgia, serif; }
  .vault-hero p { margin: 6px 0 0; font-size: 13px; color: #475852; line-height: 1.55; }
  .vault-box { display: grid; gap: 14px; }
  .vault-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 14px; }
  .vault-card {
    background: linear-gradient(180deg, #faf6ee, #f2ebdc);
    border: 1px solid rgba(201, 169, 106, 0.42);
    border-radius: 14px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    color: #1f2c27;
    box-shadow: 0 6px 18px rgba(31, 44, 39, 0.06);
    transition: transform 0.18s ease, border-color 0.18s ease;
  }
  .vault-card:hover { transform: translateY(-2px); border-color: rgba(63, 102, 89, 0.55); }
  .vc-top { display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; color: #5b6d66; gap: 8px; }
  .vault-card h3 { margin: 2px 0; font-size: 15.5px; line-height: 1.4; color: #1f2c27; }
  .vc-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: auto; padding-top: 8px; }
  .v-btn {
    padding: 8px 11px;
    border-radius: 9px;
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: rgba(255, 252, 246, 0.88);
    color: #243731;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    text-align: center;
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }
  .v-btn:hover:not(:disabled) { border-color: #c9a96a; background: #fffdf9; }
  .v-btn:disabled { opacity: 0.55; cursor: not-allowed; }
  .v-btn.gold { border-color: rgba(181, 141, 69, 0.78); background: linear-gradient(135deg, #d8b572, #b98f46); color: #1c160b; font-weight: 700; }
  .v-btn.jade { border-color: rgba(63, 102, 89, 0.72); background: #3f6659; color: #f6f1e7; font-weight: 600; }
  .v-btn.jade:hover:not(:disabled) { background: #34564a; border-color: #c9a96a; }
  .v-btn.lg { padding: 11px 22px; font-size: 14px; }
  .vault-empty {
    padding: 36px 20px;
    text-align: center;
    border: 1px dashed rgba(201, 169, 106, 0.55);
    border-radius: 14px;
    background: linear-gradient(180deg, #faf6ee, #f2ebdc);
    display: grid;
    justify-items: center;
    gap: 12px;
    color: #4d5f58;
  }
  .quick-sale-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
  .quick-sale-row input, .quick-sale-row select { flex: 1; min-width: 120px; background: #fffdf9; border: 1px solid rgba(63, 102, 89, 0.28); color: #1f2c27; padding: 8px 10px; border-radius: 8px; font-size: 12.5px; }
  .vault-modal-bg { position: fixed; inset: 0; z-index: 945; background: rgba(20, 29, 25, 0.72); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 20px; }
  .vault-sub-dialog { margin: 0; width: min(680px, 94vw); border: 1px solid rgba(201, 169, 106, 0.62); border-radius: 14px; background: #f6f1e7; color: #1f2c27; padding: 16px; display: grid; gap: 12px; box-shadow: 0 20px 48px rgba(15, 24, 20, 0.34); }
  .vault-sub-dialog.wide { width: min(900px, 94vw); max-height: 85vh; }
  .vault-rep-pre { margin: 0; padding: 14px; background: #fffdf9; border: 1px solid rgba(63, 102, 89, 0.18); color: #1f2c27; border-radius: 10px; max-height: 70vh; overflow: auto; white-space: pre-wrap; word-break: break-word; font-size: 13px; line-height: 1.6; }
  .mc-shell { display: grid; gap: 14px; }
  .mc-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .mc-controls select, .mc-search { background: #fffdf9; border: 1px solid rgba(63, 102, 89, 0.28); color: #1f2c27; padding: 6px 10px; border-radius: 7px; font-size: 12px; }
  .mc-tabs { display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid rgba(201, 169, 106, 0.34); padding-bottom: 8px; }
  .mc-tab { background: rgba(246, 241, 231, 0.72); border: 1px solid rgba(63, 102, 89, 0.24); color: #465851; padding: 6px 12px; border-radius: 8px; cursor: pointer; font-size: 12px; transition: transform 0.18s ease, opacity 0.18s ease, background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease; }
  .mc-tab:hover { border-color: #c9a96a; color: #1f2c27; }
  .mc-tab.is-active { background: #3f6659; border-color: #3f6659; color: #f6f1e7; font-weight: 600; }
  .mc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  .mc-kpi, .mc-card { background: linear-gradient(180deg, #faf6ee, #f3ecde); border: 1px solid rgba(201, 169, 106, 0.38); border-radius: 14px; padding: 15px; color: #1f2c27; box-shadow: 0 6px 16px rgba(31, 44, 39, 0.05); transition: border-color 0.2s ease, box-shadow 0.2s ease; }
  .mc-kpi:hover, .mc-card:hover { border-color: rgba(63, 102, 89, 0.45); box-shadow: 0 10px 24px rgba(31, 44, 39, 0.09); }
  .mc-kpi span { font-size: 11.5px; color: #5b6d66; display: block; letter-spacing: 0.03em; }
  .mc-kpi strong { font-size: 22px; color: #1f2c27; display: block; margin: 6px 0; font-family: var(--font-data); font-variant-numeric: tabular-nums; }
  .mc-kpi small { font-size: 11px; color: #677972; }
  .mc-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
  .mc-list { display: grid; gap: 8px; margin-top: 10px; }
  .mc-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 11px 12px; border: 1px solid rgba(63, 102, 89, 0.18); border-radius: 10px; background: rgba(255, 253, 249, 0.72); transition: border-color 0.18s ease, background 0.18s ease; }
  .mc-row:hover { border-color: rgba(201, 169, 106, 0.55); background: #fffdf9; }
  .mc-row strong { display: block; color: #1f2c27; font-size: 13px; }
  .mc-row small { display: block; color: #5d6f68; font-size: 11.5px; margin-top: 2px; }
  .mc-badge { font-size: 10.5px; padding: 3px 9px; border-radius: 99px; border: 1px solid rgba(63, 102, 89, 0.36); background: rgba(63, 102, 89, 0.10); color: #2f5246; white-space: nowrap; font-weight: 600; }
  .mc-badge.is-sim, .mc-sim-tag { border-color: rgba(181, 141, 69, 0.55); background: rgba(201, 169, 106, 0.14); color: #8c6626; }
  .mc-kv { display: grid; gap: 8px; margin-top: 10px; }
  .mc-kv > div { display: flex; justify-content: space-between; font-size: 12.5px; border-bottom: 1px dashed rgba(63, 102, 89, 0.22); padding-bottom: 4px; color: #283a34; }
  .mc-form { display: grid; gap: 8px; margin-top: 10px; }
  .mc-form input, .mc-form select { background: #fffdf9; border: 1px solid rgba(63, 102, 89, 0.28); color: #1f2c27; padding: 8px 10px; border-radius: 7px; font-size: 12.5px; }
  .mc-banner { padding: 10px 12px; border-radius: 10px; font-size: 12.5px; }
  .mc-banner.is-error { background: rgba(182, 66, 52, 0.10); border: 1px solid rgba(182, 66, 52, 0.42); color: #8f2d22; }
  .mc-banner.is-ok { background: rgba(63, 102, 89, 0.12); border: 1px solid rgba(63, 102, 89, 0.42); color: #294c40; }
  .mc-empty { color: #5d6f68; font-size: 13px; padding: 16px 0; }
  .mc-muted { color: #5b6d66; font-size: 12px; margin-top: 4px; }
  .mc-mono { font-family: var(--font-data); }
  .quick-sale-row input:focus-visible, .quick-sale-row select:focus-visible,
  .mc-controls select:focus-visible, .mc-search:focus-visible,
  .mc-form input:focus-visible, .mc-form select:focus-visible {
    outline: none;
    border-color: #3f6659;
    box-shadow: 0 0 0 3px rgba(63, 102, 89, 0.14);
  }
</style>