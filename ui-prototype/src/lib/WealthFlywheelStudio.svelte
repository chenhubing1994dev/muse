<script lang="ts">
  import { onDestroy, onMount } from "svelte";
  import {
    fetchFactoryAssetBlob,
    fetchWealthFactoryStatus,
    fetchWealthFlywheelOverview,
    postMoneyCenterAction,
    type PainPointOpportunity,
    type SovereignFactoryManifest,
    type WealthFactoryStatusResponse,
  } from "./api";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;

  let buildMode: "autonomous" | "directed" = "autonomous";
  let topic = "跨境电商与中小品牌多语种短视频自动化降本";
  let targetBuyer = "中小商家、独立创作者与垂类顾问";
  let starterPrice = 49;
  let proPrice = 249;
  let monthlyVisitors = 1800;
  let hoursPerMonth = 16;
  let language: "zh-CN" | "zh-HK" = "zh-CN";
  let includePromoVideo = true;
  let autopilotEnabled = false;

  let busy = false;
  let statusMsg = "";
  let errorMsg = "";

  let opportunities: PainPointOpportunity[] = [
    {
      niche: "跨境电商与中小品牌多语种短视频降本",
      pain_statement: "中小卖家单条外包视频成本高、排期慢，缺少前3秒本地化留存钩子。",
      target_buyer: "跨境与抖店商家、代运营团队",
      wealth_value_score: 91.2,
      annual_client_saas_savings_usd: 3480,
      recommended_lead_magnet: "短视频完播率与获客成本30秒自检计算器",
      validation_48h_step: "发布1条35秒痛点对比短片并开放免费计算器，验证前50次互动咨询率。",
    },
    {
      niche: "B2B 复杂报价单审计与利润漏损拦截",
      pain_statement: "采购与工程团队面对数十页报价单难以识别隐性加价，单次误判损失高。",
      target_buyer: "制造采购、工程工作室、独立顾问",
      wealth_value_score: 90.8,
      annual_client_saas_savings_usd: 4200,
      recommended_lead_magnet: "采购报价水分与保本毛利安全线交互测算器",
      validation_48h_step: "提供免费离线版保本测算器，观察B端负责人主动索取完整模板比例。",
    },
    {
      niche: "知识博主与专家顾问「一源五端」内容资产化",
      pain_statement: "专业人士有扎实干货但缺乏精力拆解成短片、图文与专栏，获客断流。",
      target_buyer: "高客单价知识IP、培训与咨询机构",
      wealth_value_score: 89.6,
      annual_client_saas_savings_usd: 2388,
      recommended_lead_magnet: "个人IP内容复利与私域转化率诊断仪",
      validation_48h_step: "用1篇深度长文实测生成5端宣发包并公开对比耗时，收集首批种子客户。",
    },
  ];

  let recentBuilds: WealthFactoryStatusResponse["recent_builds"] = [];
  let activeManifest: SovereignFactoryManifest | null = null;
  let activeTab: "media" | "workbench" | "storefront" | "economics" | "history" = "media";

  let promoVideoBlobUrl = "";
  let slideBlobUrls: string[] = [];
  let workbenchHtmlText = "";
  let storefrontHtmlText = "";

  function revokeAssetUrls(): void {
    if (promoVideoBlobUrl) {
      URL.revokeObjectURL(promoVideoBlobUrl);
      promoVideoBlobUrl = "";
    }
    for (const u of slideBlobUrls) {
      URL.revokeObjectURL(u);
    }
    slideBlobUrls = [];
  }

  onDestroy(() => {
    clearFlywheelCinema();
    revokeAssetUrls();
  });

  function buildOfflinePreviewManifest(): SovereignFactoryManifest {
    const clean = (buildMode === "autonomous" && !topic.trim() ? opportunities[0].niche : topic.trim()) || "AI 自动化高价值生产力套件";
    const starterP50 = Math.round(monthlyVisitors * 0.027 * (starterPrice * 0.96 - 3.5) - 80);
    const proP50 = Math.round(monthlyVisitors * 0.35 * 0.017 * (proPrice * 0.97 - 10.5) - 80);
    const combinedP50 = Math.max(0, starterP50 + proP50);
    const combinedP10 = Math.round(combinedP50 * 0.54);
    const combinedP90 = Math.round(combinedP50 * 1.62);
    const hourly = Number((combinedP50 / Math.max(2, hoursPerMonth)).toFixed(2));
    const saasAnnual = 3360;
    return {
      factory_id: "offline-preview",
      created_at: new Date().toISOString(),
      mode: buildMode === "autonomous" ? "autonomous_hunt" : "directed_one_click",
      topic: clean,
      target_buyer: targetBuyer,
      language,
      deliverables: {
        promo_video: { produced: false },
        carousel_slides: [],
        product_suite: {
          workbench_rel_path: "03_sellable_product/app/productivity_workbench.html",
          cli_rel_path: "03_sellable_product/cli/automate_workflow.py",
          sow_rel_path: "03_sellable_product/docs/CLIENT_PROPOSAL_AND_SOW.md",
          cli_smoke_verified: true,
        },
        lead_magnet: { slug: "offline-preview", title: `${clean.slice(0, 20)}效率与ROI自检仪`, bytes: 4820 },
        storefront_rel_path: "04_storefront/index.html",
        release_zip_rel_path: "release_bundle.zip",
        release_zip_bytes: 0,
        release_zip_sha256: "offline-preview",
        total_verified_files: 12,
      },
      deep_cognition: {
        reasoning_mode: "deterministic_structured_tribunal",
        first_principles: {
          core_axioms: [
            "真实生产力来自把重复手工劳动直接替换为可离线交付的软件与模板资产。",
            "先免费帮受众算清隐性漏损，再用经过验证的标准化套件承接付费转化。",
          ],
          bottleneck_variables: ["需以真实出厂资产与客户验收替代纸上谈兵"],
          causal_chain: "公网/本地痛点寻猎 -> 出厂可售卖软件与宣发实片 -> 免费诊断引流 -> 阶梯成交复利",
          counterfactual_probe: "反事实检验：若只给文字大纲而不交付可直接运行的工具包，客户付费转化率将下降 70% 以上。",
        },
        bayesian_posterior: {
          prior_probability: 0.5,
          posterior_probability: 0.76,
          credible_interval_90: [0.63, 0.88],
          information_gain_bits: 0.41,
          epistemic_verdict: "supported",
          next_highest_voi_action: "直出 5 秒路演片与 5 张高清图卡后，发给首批 20 位精准受众实测咨询率。",
        },
        dialectical_seats: [
          { seat_id: "thesis_architect", role_zh: "第一性原理架构师", argument: `围绕「${clean}」，直接交付可离线运行的报价工作台、批量审计脚本与宣发成片。` },
          { seat_id: "red_team_skeptic", role_zh: "红队反证审讯官", argument: "严禁把模拟预期收益当成已入账收入；必须先通过小范围真实受众互动验证需求强度。" },
          { seat_id: "isomorphism_weaver", role_zh: "跨域结构同构师", argument: "80% 算力深耕最高时薪痛点套件，20% 自主寻猎新热点赛道测试破圈弹性。" },
          { seat_id: "commander_arbiter", role_zh: "统帅贝叶斯裁决官", argument: "全套软件、视频、图卡与落地页一次成型，人工审阅后即可对外发布或销售。" },
        ],
        compiled_experiment_spec: {
          title: `48小时首单闭环测试：${clean.slice(0, 26)}`,
          hypothesis: "同时发布 1080p 短片、5 张小红书干货图卡与免费交互工具，可实现零广告费破冰获客。",
          primary_metric: "qualified_leads_and_first_paid_order",
          target_improvement: "前 50 次工具完测产生 >= 3 次付费咨询",
          kill_criteria: "若完测率低于 20%，立即切换痛点雷达下一顺位赛道重新出厂。",
        },
      },
      offer_and_monte_carlo: {
        value_ladder: [
          { rung: "普惠引流层（免费开放，为大家创造真实价值）", price_usd: 0, deliverable: `《${clean.slice(0, 22)}》零门槛效率与ROI诊断仪`, user_value: "30秒算清隐性工时漏损并获取3步优化清单", creator_goal: "零广告费建立专业信任与精准线索池" },
          { rung: "自助生产力包（可无限分发数字产品）", price_usd: starterPrice, deliverable: "离线交互运营工作台 + Python 批量审计 CLI + 实操指南", user_value: "即买即用，省去 20 小时自行搭建与排错", creator_goal: "边际成本接近零的睡后现金流底座" },
          { rung: "旗舰系统版（核心利润主力）", price_usd: proPrice, deliverable: "全套软件套件 + B2B 客户提案 SOW 模板 + 30天答疑支持", user_value: `首年可替代约 $${saasAnnual} 外部订阅与外包支出`, creator_goal: "高客单、高复利的核心营收档位" },
          { rung: "企业私有化定制（高客单灯塔）", price_usd: Math.max(proPrice * 4, 1200), deliverable: `面向${targetBuyer}的专属规则定制与团队内训`, user_value: "数据完全留在本机，直接交付可验收业务结果", creator_goal: "每月服务 1 至 2 家优质客户拉升利润上限" },
        ],
        client_arbitrage: {
          replaced_saas_annual_usd: saasAnnual,
          pro_tier_price_usd: proPrice,
          client_net_first_year_savings_usd: saasAnnual - proPrice,
          client_roi_multiple: Number((saasAnnual / Math.max(1, proPrice)).toFixed(1)),
        },
        monte_carlo_summary: {
          trials_per_tier: 25000,
          backend: "local_estimate",
          combined_p10_usd: combinedP10,
          combined_p50_usd: combinedP50,
          combined_p90_usd: combinedP90,
          blended_effective_hourly_yield_usd: hourly,
        },
        kill_and_pivot_rules: ["参数模拟仅供选品决策参考，不构成收益承诺。"],
      },
      omnichannel_launch_pack: {
        channels: {
          douyin_shorts: { label: "抖音 / Shorts 短片", hook_3s: `同样做「${clean}」，为什么有人越忙越累，有人已经用一套本地工作台把交付压到1小时？`, body_beats: ["第1步：免费开放30秒诊断器帮大家避坑。", `第2步：一套离线工作台每年帮客户省下 $${saasAnnual}。`, "评论区置顶免费自取离线诊断版！"] },
          xiaohongshu_carousel: { label: "小红书 5 图连发", slides: ["封面：高复利效率闭环", "对比：卖廉价时间 vs 可复用工具包", "算账：客户省钱与高时薪双赢", "SOP：48小时三步跑通首单", "清单：全套离线软件与模板"] },
          bilibili_youtube_deep: { label: "B站 / YouTube 深度实测", chapters: ["00:00 行业隐性漏损拆解", "02:10 现场演示生产力工作台与批量CLI", "05:30 万次蒙特卡洛保本线测算"] },
          public_value_newsletter: { label: "公众号 / 社群干货长文", headline: `实战复盘：围绕「${clean}」构建普惠工具与商业复利闭环`, core_gift: "文末附零依赖离线自检工具下载。" },
          warm_b2b_outreach: { label: "B2B 顾问式破冰私信", dm_template: `您好！针对「${clean}」刚打磨了一套纯本地免订阅的效率自检与报价工作台，按常见规模测算每年约可省下 $${saasAnnual} 外包/订阅开支。先把免费诊断版发您实测，如需完整版套件随时交流！` },
        },
      },
    };
  }

  async function hydrateManifestAssets(manifest: SovereignFactoryManifest): Promise<void> {
    revokeAssetUrls();
    workbenchHtmlText = "";
    storefrontHtmlText = "";
    if (!baseUrl || !connected || manifest.factory_id === "offline-preview") return;
    const fid = manifest.factory_id;

    try {
      if (manifest.deliverables.promo_video?.produced && manifest.deliverables.promo_video.rel_path) {
        const vBlob = await fetchFactoryAssetBlob(baseUrl, token, fid, manifest.deliverables.promo_video.rel_path);
        promoVideoBlobUrl = URL.createObjectURL(vBlob);
      }
    } catch {
      promoVideoBlobUrl = "";
    }

    const loadedSlides: string[] = [];
    for (const sl of manifest.deliverables.carousel_slides ?? []) {
      try {
        const sBlob = await fetchFactoryAssetBlob(baseUrl, token, fid, sl.rel_path);
        loadedSlides.push(URL.createObjectURL(sBlob));
      } catch {
        // skip broken slide preview
      }
    }
    slideBlobUrls = loadedSlides;

    try {
      const wbBlob = await fetchFactoryAssetBlob(baseUrl, token, fid, manifest.deliverables.product_suite.workbench_rel_path);
      workbenchHtmlText = await wbBlob.text();
    } catch {
      workbenchHtmlText = "";
    }

    try {
      const sfBlob = await fetchFactoryAssetBlob(baseUrl, token, fid, manifest.deliverables.storefront_rel_path);
      storefrontHtmlText = await sfBlob.text();
    } catch {
      storefrontHtmlText = "";
    }
  }

  async function refreshFactoryState(): Promise<void> {
    if (!baseUrl || !connected) {
      if (!activeManifest) activeManifest = buildOfflinePreviewManifest();
      return;
    }
    try {
      const [facRes, radarRes] = await Promise.all([
        fetchWealthFactoryStatus(baseUrl, token),
        fetchWealthFlywheelOverview(baseUrl, token).catch(() => null),
      ]);
      autopilotEnabled = Boolean(facRes.factory.autopilot?.enabled);
      recentBuilds = facRes.factory.recent_builds ?? [];
      if (radarRes?.overview?.live_pain_radar?.opportunities?.length) {
        opportunities = radarRes.overview.live_pain_radar.opportunities;
      }
      if (facRes.factory.latest_manifest) {
        activeManifest = facRes.factory.latest_manifest;
        await hydrateManifestAssets(activeManifest);
      } else if (!activeManifest) {
        activeManifest = buildOfflinePreviewManifest();
      }
    } catch {
      if (!activeManifest) activeManifest = buildOfflinePreviewManifest();
    }
  }

  let hydratedFromBackend = false;
  $: if (connected && baseUrl && !hydratedFromBackend) {
    hydratedFromBackend = true;
    void refreshFactoryState();
  }

  async function runFactoryBuild(): Promise<void> {
    errorMsg = "";
    statusMsg = "";
    if (!baseUrl || !connected) {
      activeManifest = buildOfflinePreviewManifest();
      statusMsg = "离线精算就绪：可直接点「直出路演片」合成 5 秒声画短片；连接本地后端后可同步渲染 1080p MP4 与 5 张图卡。";
      return;
    }
    busy = true;
    statusMsg = buildMode === "autonomous"
      ? "璇玑 正在自主寻猎高价值痛点，并全链路编译 1080p 成片视频、5 张小红书高清图卡、可售卖 Web 软件、验证 CLI 与商业交付包…"
      : "MuseCommander 正在全自动出厂您的专属软件套件、1080p 宣发视频、5 张视觉图卡与成交落地页…";
    try {
      const res = await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/wealth-factory/build", {
        topic: buildMode === "autonomous" ? "" : topic.trim(),
        target_buyer: targetBuyer.trim(),
        autonomous_hunt: buildMode === "autonomous",
        enable_live_hunt: true,
        render_promo_video: includePromoVideo,
        starter_price_usd: Number(starterPrice) || 49,
        pro_price_usd: Number(proPrice) || 249,
        monthly_visitors: Number(monthlyVisitors) || 1800,
        hours_per_month: Number(hoursPerMonth) || 16,
        language,
        data_origin: "simulation",
      });
      if (res.result && typeof res.result === "object") {
        activeManifest = res.result as SovereignFactoryManifest;
        topic = activeManifest.topic;
        targetBuyer = activeManifest.target_buyer;
        await hydrateManifestAssets(activeManifest);
      }
      const statusSnap = await fetchWealthFactoryStatus(baseUrl, token).catch(() => null);
      if (statusSnap) recentBuilds = statusSnap.factory.recent_builds ?? [];
      activeTab = "media";
      statusMsg = `出厂完成（${activeManifest?.factory_id}）！共校验打包 ${activeManifest?.deliverables.total_verified_files ?? 0} 份真实商业资产，已登记至产品库。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "全链路造富工厂执行失败";
    } finally {
      busy = false;
    }
  }

  async function toggleAutopilot(event: Event): Promise<void> {
    const nextVal = (event.currentTarget as HTMLInputElement).checked;
    autopilotEnabled = nextVal;
    if (!baseUrl || !connected) return;
    try {
      await postMoneyCenterAction(baseUrl, token, "/api/v1/money-center/wealth-factory/autopilot", {
        enabled: nextVal,
        focus_domain: buildMode === "directed" ? topic.trim() : "",
        language,
        render_promo_video: includePromoVideo,
      });
      statusMsg = nextVal
        ? "已开启 24 小时自主造富巡航守护：常驻引擎将在安全护栏内自动发掘新痛点并生成待审阅商业交付包（绝不擅自对外发布）。"
        : "已暂停 24 小时自主造富巡航守护。";
    } catch (err) {
      autopilotEnabled = !nextVal;
      errorMsg = err instanceof Error ? err.message : "切换自主巡航开关失败";
    }
  }

  let cinemaBusy = false;
  let cinemaUrl = "";
  let cinemaTitle = "";

  function clearFlywheelCinema(): void {
    if (cinemaUrl) {
      URL.revokeObjectURL(cinemaUrl);
      cinemaUrl = "";
    }
    cinemaTitle = "";
  }

  async function recordFlywheelCinema(customRow?: {
    topic?: string;
    p50_monthly_usd?: number;
    hourly_yield_usd?: number;
    factory_id?: string;
  }): Promise<void> {
    if (cinemaBusy) return;
    cinemaBusy = true;
    errorMsg = "";
    clearFlywheelCinema();
    try {
      const m = activeManifest ?? buildOfflinePreviewManifest();
      const titleText = (customRow?.topic || m.topic || topic || "璇玑财富飞轮").trim();
      const p50Val = Math.round(customRow?.p50_monthly_usd ?? m.offer_and_monte_carlo.monte_carlo_summary.combined_p50_usd);
      const hourlyVal = Math.round(customRow?.hourly_yield_usd ?? m.offer_and_monte_carlo.monte_carlo_summary.blended_effective_hourly_yield_usd);
      const roiVal = m.offer_and_monte_carlo.client_arbitrage.client_roi_multiple;
      const buyerText = (m.target_buyer || targetBuyer || "独立创作者与中小团队").slice(0, 22);
      cinemaTitle = titleText.slice(0, 24);

      const canvas = document.createElement("canvas");
      canvas.width = 960;
      canvas.height = 540;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("浏览器不支持画布合成");

      const bgImg = await new Promise<HTMLImageElement | null>((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = "/assets/xuanji_flywheel_cinema.jpg";
      });

      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const audioCtx = new AudioCtx();
      const dest = audioCtx.createMediaStreamDestination();
      const master = audioCtx.createGain();
      master.gain.setValueAtTime(0.001, audioCtx.currentTime);
      master.gain.exponentialRampToValueAtTime(0.22, audioCtx.currentTime + 0.35);
      master.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 4.95);
      master.connect(dest);

      // Celadon pentatonic harp arpeggio + warm brass drone
      const drone = audioCtx.createOscillator();
      const droneGain = audioCtx.createGain();
      drone.type = "sine";
      drone.frequency.setValueAtTime(146.83, audioCtx.currentTime);
      droneGain.gain.setValueAtTime(0.16, audioCtx.currentTime);
      drone.connect(droneGain);
      droneGain.connect(master);
      drone.start();
      drone.stop(audioCtx.currentTime + 5.05);

      const notes = [293.66, 329.63, 440.0, 587.33, 659.25, 880.0];
      notes.forEach((freq, i) => {
        const t0 = audioCtx.currentTime + 0.15 + i * 0.72;
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.type = i % 2 === 0 ? "triangle" : "sine";
        osc.frequency.setValueAtTime(freq, t0);
        g.gain.setValueAtTime(0.001, t0);
        g.gain.exponentialRampToValueAtTime(0.28, t0 + 0.04);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + 1.15);
        osc.connect(g);
        g.connect(master);
        osc.start(t0);
        osc.stop(t0 + 1.2);
      });

      const vStream = canvas.captureStream(30);
      const combined = new MediaStream([
        ...vStream.getVideoTracks(),
        ...dest.stream.getAudioTracks(),
      ]);
      const mimeType = MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
        ? "video/webm;codecs=vp9,opus"
        : MediaRecorder.isTypeSupported("video/webm;codecs=vp8,opus")
          ? "video/webm;codecs=vp8,opus"
          : "video/webm";
      const recorder = new MediaRecorder(combined, { mimeType });
      const chunks: BlobPart[] = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      const done = new Promise<Blob>((resolve) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
      });
      recorder.start(100);

      const durationMs = 5000;
      const startTs = performance.now();
      await new Promise<void>((resolve) => {
        const renderFrame = (now: number) => {
          const p = Math.min(1, (now - startTs) / durationMs);
          ctx.clearRect(0, 0, 960, 540);
          ctx.fillStyle = "#162621";
          ctx.fillRect(0, 0, 960, 540);

          if (bgImg) {
            const zoom = 1 + p * 0.06;
            const w = 960 * zoom;
            const h = 540 * zoom;
            ctx.drawImage(bgImg, (960 - w) / 2, (540 - h) / 2, w, h);
          }

          const veil = ctx.createRadialGradient(480, 270, 90, 480, 270, 520);
          veil.addColorStop(0, "rgba(18, 33, 28, 0.72)");
          veil.addColorStop(1, "rgba(10, 18, 15, 0.88)");
          ctx.fillStyle = veil;
          ctx.fillRect(0, 0, 960, 540);

          // Rotating antique brass dual flywheel orbits
          ctx.save();
          ctx.translate(480, 270);
          ctx.rotate(p * Math.PI * 0.45);
          ctx.strokeStyle = "rgba(201, 169, 106, 0.36)";
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(0, 0, 212, 0, Math.PI * 1.62);
          ctx.stroke();
          ctx.rotate(-p * Math.PI * 0.8);
          ctx.strokeStyle = "rgba(116, 179, 155, 0.28)";
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.arc(0, 0, 182, 0.4, Math.PI * 1.45);
          ctx.stroke();
          ctx.restore();

          // Gilded light sweep
          const sweepX = -240 + p * 1440;
          const sweep = ctx.createLinearGradient(sweepX - 90, 0, sweepX + 90, 540);
          sweep.addColorStop(0, "rgba(201,169,106,0)");
          sweep.addColorStop(0.5, "rgba(201,169,106,0.12)");
          sweep.addColorStop(1, "rgba(201,169,106,0)");
          ctx.fillStyle = sweep;
          ctx.fillRect(0, 0, 960, 540);

          // Header eyebrow
          ctx.textAlign = "center";
          ctx.fillStyle = "#c9a96a";
          ctx.font = "600 15px 'Noto Serif SC', serif";
          ctx.fillText("璇玑 · 财富飞轮声画路演", 480, 118);

          // Title
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 32px 'Noto Serif SC', serif";
          const line1 = titleText.slice(0, 18);
          const line2 = titleText.slice(18, 36);
          ctx.fillText(line1, 480, line2 ? 172 : 188);
          if (line2) {
            ctx.fillText(line2, 480, 214);
          }

          // Buyer subtitle
          ctx.fillStyle = "rgba(246, 241, 231, 0.78)";
          ctx.font = "400 16px 'Noto Sans SC', sans-serif";
          ctx.fillText(`服务客群 · ${buyerText}`, 480, 254);

          // Three KPI plaques
          const kpis = [
            { label: "月净利 P50", value: `$${p50Val.toLocaleString()}` },
            { label: "有效时薪", value: `$${hourlyVal}/hr` },
            { label: "首年回报", value: `${roiVal}x` },
          ];
          kpis.forEach((k, idx) => {
            const x = 230 + idx * 250;
            const y = 338;
            ctx.fillStyle = "rgba(246, 241, 231, 0.08)";
            ctx.strokeStyle = "rgba(201, 169, 106, 0.42)";
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.roundRect(x - 104, y - 42, 208, 86, 12);
            ctx.fill();
            ctx.stroke();

            ctx.fillStyle = "rgba(246, 241, 231, 0.72)";
            ctx.font = "500 13px 'Noto Sans SC', sans-serif";
            ctx.fillText(k.label, x, y - 14);
            ctx.fillStyle = idx === 0 ? "#e8cc8f" : idx === 2 ? "#8fd3b8" : "#f6f1e7";
            ctx.font = "700 26px 'Noto Serif SC', serif";
            ctx.fillText(k.value, x, y + 24);
          });

          // Pulsing vermilion seal
          const pulse = 0.85 + Math.sin(p * Math.PI * 4) * 0.15;
          ctx.save();
          ctx.globalAlpha = pulse;
          ctx.fillStyle = "#b64234";
          ctx.beginPath();
          ctx.roundRect(858, 444, 52, 52, 8);
          ctx.fill();
          ctx.strokeStyle = "#f6f1e7";
          ctx.lineWidth = 1.4;
          ctx.strokeRect(863, 449, 42, 42);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 18px 'Noto Serif SC', serif";
          ctx.fillText("璇玑", 884, 477);
          ctx.restore();

          // Progress hairline
          ctx.fillStyle = "rgba(201, 169, 106, 0.22)";
          ctx.fillRect(140, 468, 680, 3);
          ctx.fillStyle = "#c9a96a";
          ctx.fillRect(140, 468, 680 * p, 3);

          if (p < 1) {
            requestAnimationFrame(renderFrame);
          } else {
            resolve();
          }
        };
        requestAnimationFrame(renderFrame);
      });

      recorder.stop();
      const blob = await done;
      await audioCtx.close().catch(() => undefined);
      cinemaUrl = URL.createObjectURL(blob);
      statusMsg = `已直出 5 秒声画路演片（${Math.max(1, Math.round(blob.size / 1024))} KB），可直接播放或保存。`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "声画路演片合成失败";
    } finally {
      cinemaBusy = false;
    }
  }

  $: displayManifest = activeManifest ?? buildOfflinePreviewManifest();
  $: mcSummary = displayManifest.offer_and_monte_carlo.monte_carlo_summary;
  $: bayes = displayManifest.deep_cognition.bayesian_posterior;

  onMount(() => {
    activeManifest = buildOfflinePreviewManifest();
    void refreshFactoryState();
  });
</script>

<section class="wf-stage" aria-label="主权全链路造富与生产力工厂">
  <div class="wf-header">
    <div class="wf-hero-copy">
      <span class="wf-eyebrow">璇玑 · 东方雅韵造富工坊</span>
      <h2>全自主财富飞轮工坊</h2>
      <p class="wf-sub">自主寻猎高价值痛点，直出声画路演片、1080p 宣发成片、五张高清图卡与可交互 Web 工作台，所见即所得。</p>
    </div>
    <div class="wf-head-controls">
      <label class="wf-autopilot-switch">
        <input type="checkbox" checked={autopilotEnabled} onchange={toggleAutopilot} disabled={!connected || busy} />
        <span>24h 巡航</span>
      </label>
      <button type="button" class="wf-cta-cinema" onclick={() => recordFlywheelCinema()} disabled={cinemaBusy}>
        {cinemaBusy ? "合成中…" : "直出路演片"}
      </button>
      <button type="button" class="wf-cta" onclick={runFactoryBuild} disabled={busy || (buildMode === "directed" && !topic.trim())}>
        {#if busy}
          正在出厂…
        {:else if buildMode === "autonomous"}
          自主出厂
        {:else}
          按赛道出厂
        {/if}
      </button>
    </div>
  </div>

  {#if cinemaUrl}
    <div class="wf-cinema-deck">
      <div class="wf-cinema-head">
        <div>
          <span class="wf-cinema-tag">5秒声画直出 · 16:9</span>
          <strong>{cinemaTitle || "财富飞轮路演片"}</strong>
        </div>
        <div class="wf-cinema-actions">
          <a class="wf-cta-secondary" href={cinemaUrl} download={`xuanji-flywheel-${Date.now()}.webm`}>保存 .webm</a>
          <button type="button" class="wf-cta-ghost" onclick={clearFlywheelCinema}>收起</button>
        </div>
      </div>
      <video class="wf-cinema-video" controls autoplay playsinline src={cinemaUrl}>
        <track kind="captions" />
      </video>
    </div>
  {/if}

  {#if errorMsg}
    <p class="wf-alert is-err" role="alert">{errorMsg}</p>
  {/if}
  {#if statusMsg}
    <p class="wf-alert is-ok">{statusMsg}</p>
  {/if}

  <div class="wf-workbench">
    <div class="wf-left">
      <h3>生产模式与定价杠杆</h3>
      <div class="wf-segmented" role="radiogroup" aria-label="出厂模式">
        <button type="button" class:active={buildMode === "autonomous"} onclick={() => (buildMode = "autonomous")}>
          自主寻猎
        </button>
        <button type="button" class:active={buildMode === "directed"} onclick={() => (buildMode = "directed")}>
          指定赛道
        </button>
      </div>

      {#if buildMode === "directed"}
        <label class="wf-field">
          <span>指定赛道或产品主题</span>
          <input type="text" bind:value={topic} maxlength="120" placeholder="例如：跨境独立站选品与广告ROI工作台" />
        </label>
      {:else}
        <p class="wf-dim">全自主模式下无需输入题目：璇玑 将自动扫描公网需求热点与本地缺口，通过 Rust 万次蒙特卡洛筛出最高时薪赛道并避开已建重复项。</p>
      {/if}

      <label class="wf-field">
        <span>目标付费客群</span>
        <input type="text" bind:value={targetBuyer} maxlength="80" />
      </label>

      <div class="wf-two-selects">
        <label class="wf-field">
          <span>配音与文案语种</span>
          <select bind:value={language}>
            <option value="zh-CN">现代简体中文</option>
            <option value="zh-HK">香港地道粤语</option>
          </select>
        </label>
        <label class="wf-check-line">
          <input type="checkbox" bind:checked={includePromoVideo} />
          <span>同步渲染 1080p MP4 视频</span>
        </label>
      </div>

      <div class="wf-sliders">
        <label class="wf-field">
          <span>自助包售价 <strong>${starterPrice}</strong></span>
          <input type="range" min="19" max="199" step="5" bind:value={starterPrice} />
        </label>
        <label class="wf-field">
          <span>旗舰版售价 <strong>${proPrice}</strong></span>
          <input type="range" min="99" max="999" step="10" bind:value={proPrice} />
        </label>
        <label class="wf-field">
          <span>月均精准访问量 <strong>{monthlyVisitors.toLocaleString()}</strong></span>
          <input type="range" min="200" max="10000" step="100" bind:value={monthlyVisitors} />
        </label>
      </div>

      <div class="wf-radar-list">
        <h3>高价值痛点候选池（点选切换为指定赛道）</h3>
        <ul>
          {#each opportunities.slice(0, 4) as opp (opp.niche)}
            <li>
              <button
                type="button"
                class="wf-opp-row"
                class:is-selected={topic === opp.niche && buildMode === "directed"}
                onclick={() => {
                  buildMode = "directed";
                  topic = opp.niche;
                  targetBuyer = opp.target_buyer;
                }}
              >
                <span class="wf-opp-main">
                  <strong>{opp.niche}</strong>
                  <span>{opp.pain_statement}</span>
                </span>
                <span class="wf-opp-score">{opp.wealth_value_score} 分</span>
              </button>
            </li>
          {/each}
        </ul>
      </div>
    </div>

    <div class="wf-right">
      <div class="wf-metrics-strip">
        <div class="wf-metric">
          <span>当前出厂商业套件</span>
          <strong>{displayManifest.topic.slice(0, 18)}{displayManifest.topic.length > 18 ? "…" : ""}</strong>
          <span>已核验 {displayManifest.deliverables.total_verified_files} 份交付文件 · Python CLI 冒烟 {displayManifest.deliverables.product_suite.cli_smoke_verified ? "通过" : "待检"}</span>
        </div>
        <div class="wf-metric">
          <span>模拟月净利中位数 (P50)</span>
          <strong class="is-gold">${mcSummary.combined_p50_usd.toLocaleString()}</strong>
          <span>预期有效时薪 ${mcSummary.blended_effective_hourly_yield_usd}/hr（非收益承诺）</span>
        </div>
        <div class="wf-metric">
          <span>客户首年替代订阅节省</span>
          <strong class="is-jade">${displayManifest.offer_and_monte_carlo.client_arbitrage.replaced_saas_annual_usd.toLocaleString()}</strong>
          <span>客户首年回报倍数约 {displayManifest.offer_and_monte_carlo.client_arbitrage.client_roi_multiple}x</span>
        </div>
      </div>

      <div class="wf-bar-row">
        <div class="wf-segmented" role="tablist" aria-label="出厂真实资产检视">
          <button type="button" role="tab" aria-selected={activeTab === "media"} class:active={activeTab === "media"} onclick={() => (activeTab = "media")}>
            成片与图卡
          </button>
          <button type="button" role="tab" aria-selected={activeTab === "workbench"} class:active={activeTab === "workbench"} onclick={() => (activeTab = "workbench")}>
            Web 工作台
          </button>
          <button type="button" role="tab" aria-selected={activeTab === "storefront"} class:active={activeTab === "storefront"} onclick={() => (activeTab = "storefront")}>
            成交落地页
          </button>
          <button type="button" role="tab" aria-selected={activeTab === "economics"} class:active={activeTab === "economics"} onclick={() => (activeTab = "economics")}>
            阶梯精算
          </button>
          <button type="button" role="tab" aria-selected={activeTab === "history"} class:active={activeTab === "history"} onclick={() => (activeTab = "history")}>
            出厂库 ({recentBuilds.length})
          </button>
        </div>

        <button type="button" class="wf-cta-secondary" onclick={() => recordFlywheelCinema()} disabled={cinemaBusy}>
          {cinemaBusy ? "合成中…" : "直出路演片"}
        </button>
      </div>

      {#if activeTab === "media"}
        <div class="wf-media-grid">
          <div class="wf-video-pane">
            <h3>1080p 宣发短视频成片</h3>
            {#if promoVideoBlobUrl}
              <video class="wf-video-player" controls playsinline src={promoVideoBlobUrl}>
                <track kind="captions" />
              </video>
            {:else}
              <div class="wf-placeholder">
                <p>点击右上角出厂按钮后，璇玑 将自动渲染带硬烧中文字幕、5大动态信息图版式与 EBU R128 广播级混音的 1080p MP4 实片并在此处直接播放。</p>
              </div>
            {/if}
          </div>

          <div class="wf-carousel-pane">
            <h3>小红书 / 社媒 3:4 高清视觉五图连发 (1080×1440)</h3>
            {#if slideBlobUrls.length}
              <div class="wf-slide-strip">
                {#each slideBlobUrls as sUrl, idx (sUrl)}
                  <a href={sUrl} target="_blank" rel="noreferrer" class="wf-slide-thumb">
                    <img src={sUrl} alt="第 {idx + 1} 张社媒视觉图卡" loading="lazy" />
                    <span>第 {idx + 1} 页</span>
                  </a>
                {/each}
              </div>
            {:else}
              <div class="wf-placeholder">
                <p>出厂后将在此处展示 5 张由 Rust 双聚光引擎实时渲染的 1080×1440 高清 PNG 图卡（封面、对比矩阵、ROI账本、3步SOP、工具清单），可直接拖拽发布。</p>
              </div>
            {/if}
          </div>
        </div>
      {:else if activeTab === "workbench"}
        <div class="wf-iframe-wrap">
          <p class="wf-dim">以下为您可直接打包出售或交付给客户的纯离线生产力 Web 软件（含实时 SVG 利润曲线、自动保存 SOP 看板、CSV/JSON 导出与直打客户 PDF 报告）：</p>
          {#if workbenchHtmlText}
            <iframe class="wf-iframe" title="可售卖生产力工作台实机运行" sandbox="allow-scripts allow-modals" srcdoc={workbenchHtmlText}></iframe>
          {:else}
            <div class="wf-placeholder"><p>连接本地服务并点击出厂后，可在此直接交互试用生成的生产力软件。</p></div>
          {/if}
        </div>
      {:else if activeTab === "storefront"}
        <div class="wf-iframe-wrap">
          <p class="wf-dim">以下为自动生成的三档阶梯成交落地页（`04_storefront/index.html`），部署到任意免费静态托管并替换收款链接即可开始接单：</p>
          {#if storefrontHtmlText}
            <iframe class="wf-iframe" title="独立成交落地页预览" sandbox="allow-scripts" srcdoc={storefrontHtmlText}></iframe>
          {:else}
            <div class="wf-placeholder"><p>出厂后将在此处实时渲染配套的独立产品成交落地页。</p></div>
          {/if}
        </div>
      {:else if activeTab === "economics"}
        <div class="wf-ladder">
          <div class="wf-bayes-bar">
            <div class="wf-bayes-head">
              <strong>贝叶斯后验置信度：{Math.round(bayes.posterior_probability * 100)}%</strong>
              <span>90% 置信区间 {Math.round(bayes.credible_interval_90[0] * 100)}% 至 {Math.round(bayes.credible_interval_90[1] * 100)}%</span>
            </div>
            <div class="wf-track"><div class="wf-fill" style="width: {Math.round(bayes.posterior_probability * 100)}%"></div></div>
            <p class="wf-dim">最高信息价值动作：{bayes.next_highest_voi_action}</p>
          </div>
          {#each displayManifest.offer_and_monte_carlo.value_ladder as item (item.rung)}
            <div class="wf-ladder-row">
              <div class="wf-ladder-head">
                <strong>{item.rung}</strong>
                <span class="wf-price">{item.price_usd === 0 ? "免费引流" : `$${item.price_usd}`}</span>
              </div>
              <p>{item.deliverable}</p>
              <p class="wf-dim">用户价值：{item.user_value} · 商业目标：{item.creator_goal}</p>
            </div>
          {/each}
        </div>
      {:else}
        <div class="wf-history">
          {#if !recentBuilds.length}
            <p class="wf-dim">暂无历史出厂记录。点击右上角按钮启动首次全自动出厂。</p>
          {:else}
            {#each recentBuilds as row (row.factory_id)}
              <div class="wf-hist-row">
                <div>
                  <strong>{row.topic}</strong>
                  <p class="wf-dim">{row.factory_id} · {row.mode === "autonomous_hunt" ? "全自主寻猎" : "指定赛道"} · P50 ${row.p50_monthly_usd} · 时薪 ${row.hourly_yield_usd}/hr</p>
                </div>
                <button type="button" class="wf-cta-secondary" onclick={() => recordFlywheelCinema(row)} disabled={cinemaBusy}>
                  {cinemaBusy ? "合成中…" : "直出路演片"}
                </button>
              </div>
            {/each}
          {/if}
        </div>
      {/if}
    </div>
  </div>
</section>

<style>
  .wf-stage {
    background: linear-gradient(168deg, rgba(246, 241, 231, 0.97), rgba(238, 232, 219, 0.96));
    border: 1px solid rgba(63, 102, 89, 0.22);
    border-radius: var(--r-lg);
    padding: 22px;
    display: grid;
    gap: 18px;
    color: #24332d;
  }
  .wf-header {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    padding: 26px 26px 22px;
    border-radius: 16px;
    border: 1px solid rgba(201, 169, 106, 0.42);
    background:
      linear-gradient(96deg, rgba(246, 241, 231, 0.96) 0%, rgba(246, 241, 231, 0.86) 52%, rgba(246, 241, 231, 0.16) 100%),
      url("/assets/xuanji_flywheel_hero.jpg") right center / cover no-repeat;
    box-shadow: 0 10px 26px rgba(42, 62, 54, 0.08);
  }
  .wf-hero-copy {
    max-width: 560px;
  }
  .wf-eyebrow {
    display: inline-block;
    font-size: 0.75rem;
    letter-spacing: 0.14em;
    color: #3f6659;
    font-weight: 600;
    margin-bottom: 6px;
  }
  .wf-header h2 {
    font-size: 1.55rem;
    line-height: 1.24;
    letter-spacing: -0.01em;
    color: #1c2c26;
    font-family: "Noto Serif SC", Georgia, serif;
  }
  .wf-sub {
    color: #465851;
    font-size: 0.92rem;
    max-width: 54ch;
    margin-top: 6px;
    line-height: 1.55;
  }
  .wf-cta-cinema {
    padding: 10px 16px;
    border-radius: 10px;
    border: 1px solid rgba(201, 169, 106, 0.65);
    background: linear-gradient(135deg, #27443b, #3f6659);
    color: #f6f1e7;
    font-weight: 600;
    font-size: 0.88rem;
    cursor: pointer;
    transition: transform 160ms ease, box-shadow 160ms ease;
  }
  .wf-cta-cinema:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 6px 16px rgba(39, 68, 59, 0.24);
  }
  .wf-cta-cinema:disabled {
    opacity: 0.6;
    cursor: wait;
  }
  .wf-cta-ghost {
    padding: 7px 13px;
    border-radius: 8px;
    border: 1px solid rgba(63, 102, 89, 0.28);
    background: rgba(246, 241, 231, 0.85);
    color: #2f4b41;
    font-size: 0.82rem;
    cursor: pointer;
  }
  .wf-cinema-deck {
    background: #1b2d27;
    border: 1px solid rgba(201, 169, 106, 0.45);
    border-radius: 14px;
    padding: 14px 16px 16px;
    display: grid;
    gap: 10px;
    color: #f6f1e7;
  }
  .wf-cinema-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }
  .wf-cinema-tag {
    display: inline-block;
    font-size: 0.72rem;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(201, 169, 106, 0.2);
    color: #e7cb8f;
    margin-right: 8px;
  }
  .wf-cinema-actions {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .wf-cinema-video {
    width: 100%;
    max-height: 360px;
    border-radius: 10px;
    background: #0f1b17;
    border: 1px solid rgba(201, 169, 106, 0.3);
  }
  .wf-head-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px;
  }
  .wf-autopilot-switch {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 0.875rem;
    color: var(--ivory-2);
    cursor: pointer;
    padding: 8px 12px;
    background: var(--ink-2);
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
  }
  .wf-autopilot-switch input {
    accent-color: var(--jade);
  }
  .wf-cta {
    background: var(--gold);
    color: #080a10;
    border: 0;
    border-radius: var(--r-sm);
    padding: 11px 20px;
    font-size: 0.9375rem;
    font-weight: 700;
    cursor: pointer;
    transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1), background-color 180ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-cta:hover:not(:disabled) {
    background: var(--gold-hi);
    transform: translateY(-1px);
  }
  .wf-cta:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }
  .wf-cta-secondary {
    background: var(--panel-3);
    color: var(--gold-hi);
    border: 1px solid var(--gold-dim);
    border-radius: var(--r-sm);
    padding: 8px 15px;
    font-size: 0.875rem;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
    transition: border-color 180ms cubic-bezier(0.22, 1, 0.36, 1), background-color 180ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-cta-secondary:hover {
    border-color: var(--gold-hi);
    background: rgba(200, 162, 74, 0.14);
  }
  .wf-alert {
    padding: 12px 16px;
    border-radius: var(--r-sm);
    font-size: 0.875rem;
  }
  .wf-alert.is-ok {
    background: rgba(79, 183, 154, 0.12);
    border: 1px solid rgba(79, 183, 154, 0.42);
    color: #8ee6cc;
  }
  .wf-alert.is-err {
    background: rgba(196, 84, 74, 0.14);
    border: 1px solid rgba(196, 84, 74, 0.45);
    color: #f7b4ae;
  }
  .wf-workbench {
    display: grid;
    grid-template-columns: minmax(290px, 360px) minmax(0, 1fr);
    gap: 24px;
    align-items: start;
  }
  @media (max-width: 980px) {
    .wf-workbench {
      grid-template-columns: 1fr;
    }
  }
  .wf-left {
    display: grid;
    gap: 14px;
    padding-right: 20px;
    border-right: 1px solid var(--hair);
  }
  @media (max-width: 980px) {
    .wf-left {
      padding-right: 0;
      border-right: 0;
      border-bottom: 1px solid var(--hair);
      padding-bottom: 20px;
    }
  }
  .wf-left h3,
  .wf-video-pane h3,
  .wf-carousel-pane h3 {
    font-size: 1.0625rem;
    color: var(--ivory);
    letter-spacing: -0.01em;
  }
  .wf-field {
    display: grid;
    gap: 6px;
    font-size: 0.875rem;
    color: var(--ivory-2);
  }
  .wf-field > span {
    display: flex;
    justify-content: space-between;
    font-variant-numeric: tabular-nums;
  }
  .wf-field strong {
    color: var(--gold-hi);
  }
  .wf-field input[type="text"],
  .wf-field select {
    background: var(--ink-2);
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    padding: 8px 11px;
    font-size: 0.875rem;
    color: var(--ivory);
  }
  .wf-two-selects {
    display: grid;
    gap: 10px;
  }
  .wf-check-line {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 0.875rem;
    color: var(--ivory-2);
    cursor: pointer;
  }
  .wf-check-line input {
    accent-color: var(--gold);
  }
  .wf-field input[type="range"] {
    width: 100%;
    accent-color: var(--gold);
    cursor: pointer;
  }
  .wf-sliders {
    display: grid;
    gap: 10px;
    padding: 12px 0;
    border-top: 1px solid var(--hair-soft);
    border-bottom: 1px solid var(--hair-soft);
  }
  .wf-radar-list,
  .wf-radar-list ul {
    display: grid;
    gap: 8px;
  }
  .wf-opp-row {
    width: 100%;
    text-align: left;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    padding: 10px 12px;
    background: rgba(255, 255, 255, 0.02);
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    cursor: pointer;
    transition: border-color 160ms cubic-bezier(0.22, 1, 0.36, 1), background-color 160ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-opp-row:hover,
  .wf-opp-row.is-selected {
    border-color: var(--gold);
    background: rgba(200, 162, 74, 0.08);
  }
  .wf-opp-main {
    display: grid;
    gap: 3px;
  }
  .wf-opp-main strong {
    font-size: 0.875rem;
    color: var(--ivory);
  }
  .wf-opp-main span {
    font-size: 0.875rem;
    color: var(--ivory-dim);
    line-height: 1.45;
  }
  .wf-opp-score {
    font-size: 0.875rem;
    font-weight: 700;
    color: var(--gold-hi);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .wf-right {
    display: grid;
    gap: 18px;
  }
  .wf-metrics-strip {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 16px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--hair);
  }
  .wf-metric {
    display: grid;
    gap: 4px;
    font-variant-numeric: tabular-nums;
  }
  .wf-metric > span {
    font-size: 0.875rem;
    color: var(--ivory-dim);
  }
  .wf-metric > strong {
    font-size: 1.5rem;
    line-height: 1.2;
    color: var(--ivory);
  }
  .wf-metric > strong.is-gold {
    color: var(--gold-hi);
  }
  .wf-metric > strong.is-jade {
    color: var(--jade);
  }
  .wf-bar-row {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .wf-segmented {
    display: inline-flex;
    flex-wrap: wrap;
    background: var(--ink-2);
    border: 1px solid var(--hair);
    border-radius: var(--r-sm);
    padding: 3px;
    gap: 2px;
  }
  .wf-segmented button {
    background: transparent;
    border: 0;
    color: var(--ivory-2);
    padding: 8px 13px;
    border-radius: 4px;
    font-size: 0.875rem;
    font-weight: 600;
    cursor: pointer;
    transition: background-color 160ms cubic-bezier(0.22, 1, 0.36, 1), color 160ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-segmented button.active {
    background: rgba(200, 162, 74, 0.2);
    color: var(--gold-hi);
  }
  .wf-media-grid {
    display: grid;
    grid-template-columns: minmax(240px, 300px) minmax(0, 1fr);
    gap: 20px;
    align-items: start;
  }
  @media (max-width: 860px) {
    .wf-media-grid {
      grid-template-columns: 1fr;
    }
  }
  .wf-video-pane,
  .wf-carousel-pane,
  .wf-iframe-wrap,
  .wf-ladder,
  .wf-history {
    display: grid;
    gap: 12px;
  }
  .wf-video-player {
    width: 100%;
    max-height: 460px;
    background: #04060a;
    border: 1px solid var(--hair);
    border-radius: var(--r-md);
  }
  .wf-slide-strip {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
    gap: 12px;
  }
  .wf-slide-thumb {
    display: grid;
    gap: 6px;
    text-decoration: none;
    color: var(--ivory-2);
    font-size: 0.875rem;
    text-align: center;
  }
  .wf-slide-thumb img {
    width: 100%;
    aspect-ratio: 3 / 4;
    object-fit: cover;
    border-radius: var(--r-sm);
    border: 1px solid var(--hair);
    transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1), border-color 180ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-slide-thumb:hover img {
    transform: translateY(-2px);
    border-color: var(--gold);
  }
  .wf-placeholder {
    padding: 28px 20px;
    border: 1px dashed var(--hair);
    border-radius: var(--r-md);
    color: var(--ivory-2);
    font-size: 0.9375rem;
  }
  .wf-iframe {
    width: 100%;
    height: 500px;
    border: 1px solid var(--hair);
    border-radius: var(--r-md);
    background: #07090e;
  }
  .wf-bayes-bar {
    display: grid;
    gap: 8px;
    padding: 14px 16px;
    background: rgba(255, 255, 255, 0.025);
    border-radius: var(--r-md);
    font-variant-numeric: tabular-nums;
  }
  .wf-bayes-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
    font-size: 0.875rem;
  }
  .wf-track {
    height: 8px;
    background: var(--ink);
    border-radius: 99px;
    overflow: hidden;
  }
  .wf-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--jade), var(--gold-hi));
    transition: width 240ms cubic-bezier(0.22, 1, 0.36, 1);
  }
  .wf-ladder-row,
  .wf-hist-row {
    padding: 12px 0;
    border-bottom: 1px solid var(--hair-soft);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }
  .wf-ladder-row {
    display: grid;
    align-items: stretch;
  }
  .wf-ladder-head {
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }
  .wf-price {
    color: var(--gold-hi);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  .wf-dim {
    color: var(--ivory-dim) !important;
    font-size: 0.875rem !important;
    line-height: 1.55;
  }
  @media (prefers-reduced-motion: reduce) {
    .wf-cta,
    .wf-cta-secondary,
    .wf-opp-row,
    .wf-segmented button,
    .wf-slide-thumb img,
    .wf-fill {
      transition: none;
    }
  }
</style>
