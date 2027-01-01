<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import {
    decideControlApproval,
    fetchImmortalExport,
    fetchImmortalSnapshot,
    fetchMentorModels,
    postImmortalAction,
    type DailyAction,
    type GrowthDimension,
    type ImmortalSnapshot,
    type MentorModelsDiscovery,
  } from "./immortalApi";

  export let baseUrl = "";
  export let token = "";
  export let connected = false;
  export let onNavigate: (view: any) => void = () => {};
  export let onLaunchOneClick: (goal: string, mode: "full_loop" | "video_only" | "research_only") => void = () => {};

  type TabKey = "realm" | "mentor" | "timeline" | "avatars" | "ecosystem" | "vault";
  const TABS: Array<{ key: TabKey; label: string }> = [
    { key: "realm", label: "仙界总览" },
    { key: "mentor", label: "师尊道场" },
    { key: "timeline", label: "成长纪事" },
    { key: "avatars", label: "数字分身" },
    { key: "ecosystem", label: "藏经与万道" },
    { key: "vault", label: "洞府与数据" },
  ];

  let activeTab: TabKey = "realm";
  let reduceMotion = (() => {
    try {
      return typeof localStorage !== "undefined" && localStorage.getItem("muse_immortal_reduce_motion") === "1";
    } catch {
      return false;
    }
  })();
  let loading = false;
  let busy = false;
  let errorMsg = "";
  let noticeMsg = "";
  let snapshot: ImmortalSnapshot | null = null;
  let selectedProfileId = "";

  // Onboarding / Profile form
  let obNickname = "";
  let obAvatarStyle = "star_robe";
  let obMentor = "xiaoyao";
  let obVision = "";
  let obInterests = "编程, 摄影";
  let obWeeklyHours = 5;
  let rootPrimary = "木";
  let rootSecondary = "水";

  // Mentor wish & goal form
  let mentorWish = "";
  let mentorModel = "";
  let mentorBaseUrl = "";
  let mentorModelsInfo: MentorModelsDiscovery | null = null;
  let probingModels = false;
  let mentorLastReply = "";
  let mentorReview: {
    summary: string;
    findings: string[];
    recommended_breakthrough_wish: string;
    weakest_dimension_name: string;
  } | null = null;
  let mentorPlannerMeta: { mode: string; model_id?: string; fallback_reason?: string } | null = null;
  let mentorObstacles: Array<{ kind: string; title: string; advice: string }> = [];
  let dispatchRiskByAction: Record<string, "low" | "medium" | "high"> = {};
  let newGoalTitle = "";
  let newGoalDesc = "";
  let newGoalDim = "lingli";
  let newGoalPath = "zhihui_dao";

  // Completion modal/inline state
  let completingActionId = "";
  let completionEvidence = "";
  let completionReflection = "";
  let completionDistill = true;

  // Inline action modify state
  let editingActionId = "";
  let editActionTitle = "";
  let editActionStep = "";

  // Mentor Q&A (问道解惑)
  let mentorQuestion = "";
  let mentorAskAnswer = "";
  const QUICK_MENTOR_QUESTIONS = [
    "我最近拖延、启动阻力大怎么办？",
    "怎么平衡日常工作和个人修炼/副业？",
    "今天只做一件事，最该优先做什么？",
    "帮我分析当前境界和六维短板",
  ] as const;

  // 心魔试炼 (Heart Demon Trials — zero-typing obstacle cards)
  const HEART_DEMON_PRESETS = [
    { key: "procrastination", label: "拖延卡顿 · 启动阻力大" },
    { key: "too_many_goals", label: "目标过多 · 注意力分散" },
    { key: "overloaded_plan", label: "计划过重 · 步子太大" },
    { key: "missing_feedback", label: "缺少反馈 · 看不到进展" },
    { key: "low_energy", label: "精力不足 · 需要休整" },
  ] as const;
  let heartDemonReply = "";
  let heartDemonNotice = "";

  // 灵根探索面板
  let showRootEditor = false;
  const FIVE_ELEMENTS = ["金", "木", "水", "火", "土"] as const;

  // 渡劫成就卡与成长报告
  let growthReport: {
    card: {
      nickname: string;
      realm_title: string;
      total_score: number;
      weekly_score_delta: number;
      verified_events_count: number;
      active_goals_count: number;
      completed_goals_count: number;
      unverified_candidates_count: number;
      simulation_events_count: number;
      next_breakthrough: string;
      generated_at: string;
      dimensions: Array<{ key: string; name: string; score: number }>;
    };
    report_path: string;
    report_sha256: string;
    markdown: string;
  } | null = null;
  let artifactSubdir = "docs";

  // 本地兴趣宗门与可审核功法模板阁 (M6 local-first foundation — 12 宗门对应十二大道)
  const FALLBACK_SECTS = [
    { sect_id: "yaowang_sect", name: "药王丹宗 · 草药炼丹与本草养生", tagline: "草本茶饮、节气食疗与日常作息调养（非医疗诊断）" },
    { sect_id: "qidao_sect", name: "器道宗 · 编程与造物", tagline: "7日打造1个日常效率小工具（保留Git实证）" },
    { sect_id: "guangying_sect", name: "光影宗 · 摄影与视觉", tagline: "7日完成1组主题光影摄影作品" },
    { sect_id: "xingjian_sect", name: "行健宗 · 轻量体魄", tagline: "7日建立无焦虑微运动与恢复节律" },
    { sect_id: "danqing_sect", name: "丹青宗 · 写作与典籍", tagline: "7日沉淀3篇结构化思考笔记" },
    { sect_id: "baigong_sect", name: "百工宗 · 商业与创造", tagline: "7日验证1个最小价值交付方案" },
    { sect_id: "youfang_sect", name: "游方宗 · 探索与手工", tagline: "7日完成1件愉悦的生活小创作" },
    { sect_id: "qinyun_sect", name: "琴韵宗 · 音律与灵感", tagline: "乐器练习、声音采集与跨界灵感" },
    { sect_id: "qingxin_sect", name: "清心宗 · 禅修与心境", tagline: "呼吸静观与自我觉察（非心理诊断）" },
    { sect_id: "yidao_sect", name: "弈道宗 · 表达与结缘", tagline: "真诚沟通、表达分享与同行协作" },
    { sect_id: "jiandao_sect", name: "剑道宗 · 专注与自律", tagline: "每日25分钟单任务无干扰专注" },
    { sect_id: "tianji_sect", name: "天机阁 · 复盘与悟道", tagline: "提炼个人原则并沉淀至 PhilosophyStore" },
  ] as const;
  let exportedPackJson = "";
  let exportedPackMeta: { pack_path: string; sha256: string; goals_exported: number; privacy_note: string } | null = null;
  let importPackText = "";
  let importAuditFindings: string[] = [];

  // 本地日历/活动记录授权导入与撤权 (Spec §9)
  let connectorConsent = false;
  let connectorType: "local_ics_calendar" | "local_activity_csv" = "local_ics_calendar";
  let connectorRawText = "";
  const SAMPLE_ICS = `BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:muse-focus-1\nDTSTART:20261213T090000Z\nSUMMARY:深度专注编程 45 分钟\nEND:VEVENT\nEND:VCALENDAR`;
  const SAMPLE_CSV = `date,title,minutes\n2026-12-13,户外轻步行与拉伸,20`;

  // 开宗立派与招收弟子 (Realm-gated >= 120 筑基凝元)
  let customSectName = "";
  let customSectPath = "yangsheng_dao";
  let customSectDim = "yangqi";
  let customSectCreed = "";
  let discipleName = "";
  let discipleKind: "local_member" | "invited_peer" | "ai_avatar" = "local_member";
  let discipleRole = "记名弟子";
  const CUSTOM_SECT_PRESETS = [
    { name: "百草炼丹阁", dao_path: "yangsheng_dao", dimension: "yangqi", creed: "草本茶饮食养与温润作息共修（非医学诊断）" },
    { name: "青云垂钓宗", dao_path: "tansuo_dao", dimension: "xinjing", creed: "静心垂钓、亲近自然、记录山河渔获" },
    { name: "独立造物社", dao_path: "caifu_dao", dimension: "liliang", creed: "用代码与产品解决真实问题，诚实交付" },
    { name: "墨香书院", dao_path: "zhihui_dao", dimension: "lingli", creed: "以写促学，沉淀可复用的深度思考笔记" },
  ] as const;

  const AVATAR_STYLES = [
    { key: "star_robe", label: "星袍行者（天道观星）" },
    { key: "sword_scholar", label: "剑心书生（知行合一）" },
    { key: "alchemy_artisan", label: "丹器工匠（造物实干）" },
    { key: "astral_wanderer", label: "星海漫游（灵感探索）" },
  ] as const;

  // Dimension provenance drawer
  let inspectedDimension: GrowthDimension | null = null;

  // Data deletion confirmation
  let deleteMode: "deactivate" | "hard_delete" = "deactivate";
  let deleteConfirmText = "";

  // M2 Ecosystem (藏经阁 / 功法进化 / 天道模拟器)
  let knowTitle = "";
  let knowSummary = "";
  let knowType: "idea" | "claim" | "source" = "idea";
  let knowEvidence = "";
  let impTitle = "";
  let impProblem = "";
  let impHypothesis = "";
  let simWish = "";
  let simHours = 5;
  let simWeeks = 4;
  let simResult: {
    wish: string;
    disclaimer: string;
    low_cost_validation_step: string;
    assumptions: string[];
    unknowns: string[];
    scenarios: Array<{
      key: string;
      label: string;
      weekly_hours: number;
      total_hours: number;
      difficulty: string;
      expected_milestones: string[];
      risks: string[];
      suitable_when: string;
    }>;
  } | null = null;

  // Quick zero-typing presets ("非必要不输入")
  const QUICK_STARTS = [
    { label: "💻 编程筑基", nickname: "代码行者", mentor: "taixu", wish: "用 Python 写出日常效率小工具", interests: "编程, 自动化" },
    { label: "📷 光影摄影", nickname: "光影居士", mentor: "xiaoyao", wish: "拍出更有故事感的日常光影作品", interests: "摄影, 构图" },
    { label: "🏃 轻量体魄", nickname: "行健道友", mentor: "dandao", wish: "建立不焦虑的日常轻量运动节律", interests: "体魄, 拉伸" },
    { label: "💰 商业创造", nickname: "百工真人", mentor: "jiutian", wish: "把技能做成最小可交付产品验证收入", interests: "产品, 商业" },
    { label: "✨ 灵感创作", nickname: "灵犀散人", mentor: "tianji", wish: "每天积累灵感并完成微型内容创作", interests: "写作, 创作" },
  ];
  const QUICK_EVIDENCE_CHIPS = [
    "已完成今日核心练习并留存本地学习笔记",
    "已运行实操练习并记录 3 条可复用心得",
    "已完成自选轻量训练并确认当下体感良好",
  ];
  let chronicleResult: {
    topic: string;
    storyboard_path: string;
    storyboard_sha256: string;
    scenes_count: number;
    video_rendered?: boolean;
    video_ticket?: { ticket_id: string; status: string; requires_approval?: boolean } | null;
    honesty_note: string;
  } | null = null;

  $: profile = snapshot?.profile ?? null;
  $: ecosystem = snapshot?.ecosystem ?? null;
  $: growth = snapshot?.growth_summary ?? null;
  $: goals = snapshot?.goals ?? [];
  $: actions = snapshot?.daily_actions ?? [];
  $: timeline = snapshot?.timeline ?? [];
  $: weekly = snapshot?.weekly_summary ?? null;
  $: avatarsReport = snapshot?.avatars_report ?? null;

  async function loadSnapshot(profileId = selectedProfileId): Promise<void> {
    if (!baseUrl) return;
    loading = true;
    errorMsg = "";
    try {
      const data = await fetchImmortalSnapshot(baseUrl, token, profileId || undefined);
      snapshot = data;
      if (data.profile) {
        selectedProfileId = data.profile.profile_id;
        obNickname = data.profile.nickname;
        obAvatarStyle = data.profile.avatar_style || "star_robe";
        obMentor = data.profile.mentor_persona;
        obVision = data.profile.dao_heart?.vision ?? "";
        obInterests = (data.profile.dao_heart?.interests ?? []).join(", ");
        obWeeklyHours = data.profile.dao_heart?.weekly_hours ?? 5;
        mentorModel = data.profile.dao_heart?.mentor_model ?? "";
        mentorBaseUrl = data.profile.dao_heart?.mentor_base_url ?? "";
        rootPrimary = data.profile.spirit_root?.primary ?? "木";
        rootSecondary = data.profile.spirit_root?.secondary ?? "水";
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "加载万道仙界数据失败";
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    void loadSnapshot();
  });

  $: if (connected && baseUrl && !snapshot && !loading) {
    void loadSnapshot();
  }

  async function runAction(
    endpoint: string,
    payload: Record<string, unknown>,
    successText: string,
  ): Promise<Record<string, unknown> | null> {
    if (!baseUrl) {
      errorMsg = "尚未连接 璇玑 本地 API";
      return null;
    }
    busy = true;
    errorMsg = "";
    noticeMsg = "";
    try {
      const res = await postImmortalAction(baseUrl, token, endpoint, payload);
      noticeMsg = `${successText}${res.ticket_id ? `（Commander Ticket: ${res.ticket_id.slice(0, 10)}）` : ""}`;
      await loadSnapshot();
      return res.result;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "操作失败";
      return null;
    } finally {
      busy = false;
    }
  }

  async function submitProfile(confirmSpiritRoot = false): Promise<void> {
    const interests = obInterests
      .split(/[,，、]/)
      .map((s) => s.trim())
      .filter(Boolean);
    const payload: Record<string, unknown> = {
      nickname: obNickname.trim() || "问道行者",
      avatar_style: obAvatarStyle || "star_robe",
      mentor_persona: obMentor,
      dao_heart: {
        vision: obVision.trim(),
        interests,
        weekly_hours: Number(obWeeklyHours) || 5,
        boundaries: "不强制打卡，允许休息与调整",
        mentor_model: mentorModel.trim(),
        mentor_base_url: mentorBaseUrl.trim(),
      },
    };
    if (profile) {
      payload.profile_id = profile.profile_id;
    }
    if (confirmSpiritRoot) {
      payload.spirit_root = {
        primary: rootPrimary,
        secondary: rootSecondary,
        label: `${rootPrimary}${rootSecondary}灵根`,
        source: "user_confirmed",
        hypothesis_note: "由用户主动确认的灵根叙事，可随时修改",
      };
    }
    const res = await runAction(
      "/api/v1/immortal/profile",
      payload,
      profile ? "洞府档案已更新" : "修仙角色已创建",
    );
    if (res && typeof res === "object" && "profile" in res) {
      const p = res.profile as { profile_id?: string };
      if (p?.profile_id) {
        selectedProfileId = p.profile_id;
        await loadSnapshot(selectedProfileId);
      }
    }
  }

  async function probeMentorModels(): Promise<void> {
    if (!baseUrl) return;
    probingModels = true;
    errorMsg = "";
    try {
      mentorModelsInfo = await fetchMentorModels(baseUrl, token, mentorBaseUrl);
      const onlineCount = mentorModelsInfo.available_models.length;
      noticeMsg =
        onlineCount > 0
          ? `探测到 ${onlineCount} 个在线本地模型，可直接点选或手动填写`
          : "未探测到在线本地模型，可手动填写模型名/端口或使用规则引擎兜底";
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "探测本地模型失败";
    } finally {
      probingModels = false;
    }
  }

  async function submitMentorPlan(): Promise<void> {
    if (!profile || !mentorWish.trim()) return;
    const planPayload: Record<string, unknown> = {
      profile_id: profile.profile_id,
      wish: mentorWish.trim(),
      create_goal: true,
      propose_interest_memory: true,
    };
    if (mentorModel.trim()) {
      planPayload.local_llm_model = mentorModel.trim();
    }
    if (mentorBaseUrl.trim()) {
      planPayload.local_llm_base_url = mentorBaseUrl.trim();
    }
    const res = await runAction(
      "/api/v1/immortal/mentor/plan",
      planPayload,
      "AI 师尊已拆解目标并生成今日天命",
    );
    if (res) {
      mentorLastReply = String(res.mentor_message ?? "");
      mentorPlannerMeta =
        res.planner_meta && typeof res.planner_meta === "object"
          ? (res.planner_meta as { mode: string; model_id?: string; fallback_reason?: string })
          : null;
      mentorObstacles = Array.isArray(res.obstacles)
        ? (res.obstacles as Array<{ kind: string; title: string; advice: string }>)
        : [];
      mentorWish = "";
      activeTab = "realm";
    }
  }

  async function submitNewGoal(): Promise<void> {
    if (!profile || !newGoalTitle.trim()) return;
    await runAction(
      "/api/v1/immortal/goals",
      {
        profile_id: profile.profile_id,
        title: newGoalTitle.trim(),
        description: newGoalDesc.trim(),
        dimension: newGoalDim,
        dao_path: newGoalPath,
        target_days: 7,
      },
      "修炼目标已建立",
    );
    newGoalTitle = "";
    newGoalDesc = "";
  }

  async function respondAction(action: DailyAction, decision: "accept" | "reject" | "defer" | "rest"): Promise<void> {
    if (!profile) return;
    const labelMap = {
      accept: "已接下今日行动",
      reject: "已温和拒绝（不扣除任何成长值）",
      defer: "已延期（不扣除任何成长值）",
      rest: "已进入休整状态（不扣除任何成长值）",
    };
    await runAction(
      "/api/v1/immortal/actions/respond",
      { profile_id: profile.profile_id, action_id: action.action_id, decision },
      labelMap[decision],
    );
  }

  async function dispatchToCommander(action: DailyAction): Promise<void> {
    if (!profile) return;
    const chosenRisk = dispatchRiskByAction[action.action_id] || action.risk_level || "low";
    await runAction(
      "/api/v1/immortal/actions/dispatch",
      {
        profile_id: profile.profile_id,
        action_id: action.action_id,
        risk_level: chosenRisk,
      },
      chosenRisk === "low"
        ? "已提交至 璇玑 Commander 任务队列"
        : "已提交至 璇玑 Commander（中高风险，已进入待人工审批队列）",
    );
  }

  async function decideTicketApproval(ticketId: string, decision: "approve" | "reject"): Promise<void> {
    if (!baseUrl || !ticketId) return;
    busy = true;
    errorMsg = "";
    noticeMsg = "";
    try {
      await decideControlApproval(baseUrl, token, ticketId, decision);
      noticeMsg =
        decision === "approve"
          ? `已通过 /api/v1/control/approvals 放行 Ticket ${ticketId.slice(0, 10)}，现在可运行绑定执行器`
          : `已驳回 Ticket ${ticketId.slice(0, 10)}`;
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "审批操作失败";
    } finally {
      busy = false;
    }
  }

  async function executeBoundWorker(action: DailyAction): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/actions/execute_worker",
      {
        profile_id: profile.profile_id,
        action_id: action.action_id,
        work_notes: completionEvidence.trim() || `由绑定本地执行器落地行动「${action.title}」`,
      },
      "绑定本地执行器已完成产出并生成 SHA-256 证据，请核对后确认入账",
    );
    if (res && typeof res === "object" && "evidence_ref" in res && res.evidence_ref) {
      completingActionId = action.action_id;
      completionEvidence = String(res.evidence_ref);
    }
  }

  async function submitCompletion(action: DailyAction): Promise<void> {
    if (!profile || !completionEvidence.trim()) {
      errorMsg = "请填写具体完成证据（例如代码路径、笔记摘要或实测结果）";
      return;
    }
    const res = await runAction(
      "/api/v1/immortal/actions/complete",
      {
        profile_id: profile.profile_id,
        action_id: action.action_id,
        idempotency_key: `ui-complete:${profile.profile_id}:${action.action_id}`,
        evidence_ref: completionEvidence.trim(),
        distill_to_philosophy: completionDistill && Boolean(completionReflection.trim()),
        reflection: completionReflection.trim(),
      },
      "已完成确认并幂等入账个人成长账本",
    );
    if (res) {
      completingActionId = "";
      completionEvidence = "";
      completionReflection = "";
    }
  }

  async function revokeEvent(eventId: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/events/revoke",
      { profile_id: profile.profile_id, event_id: eventId, reason: "用户在成长纪事中主动撤销纠偏" },
      "已撤销该笔成长记录并重算总分",
    );
  }

  async function confirmMemoryCandidate(candidateId: number): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/memory/confirm",
      { profile_id: profile.profile_id, candidate_id: candidateId },
      "已确认晋升至 User Track 个人记忆",
    );
  }

  async function retractMemory(memoryId: number): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/memory/retract",
      { profile_id: profile.profile_id, memory_id: memoryId },
      "已撤回该条 User Track 记忆",
    );
  }

  async function downloadExport(): Promise<void> {
    if (!profile || !baseUrl) return;
    busy = true;
    errorMsg = "";
    try {
      const exported = await fetchImmortalExport(baseUrl, token, profile.profile_id);
      const blob = new Blob([JSON.stringify(exported, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `muse-immortal-export-${profile.profile_id}.json`;
      a.click();
      URL.revokeObjectURL(url);
      noticeMsg = `个人数据导出包已生成（SHA256: ${exported.bundle_sha256.slice(0, 14)}...）`;
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "导出个人数据失败";
    } finally {
      busy = false;
    }
  }

  async function submitDeleteProfile(): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/data/delete",
      {
        profile_id: profile.profile_id,
        mode: deleteMode,
        confirmation_phrase: deleteConfirmText.trim(),
      },
      deleteMode === "hard_delete" ? "个人档案与关联数据已清理" : "个人档案已停用",
    );
    if (res) {
      deleteConfirmText = "";
      selectedProfileId = "";
      await loadSnapshot("");
    }
  }

  async function submitKnowledgeNode(): Promise<void> {
    if (!profile || !knowTitle.trim()) return;
    const res = await runAction(
      "/api/v1/immortal/knowledge/capture",
      {
        profile_id: profile.profile_id,
        title: knowTitle.trim(),
        summary: knowSummary.trim(),
        node_type: knowType,
        evidence_ref: knowEvidence.trim(),
      },
      "已收录至 璇玑 ResearchKnowledgeStore 藏经阁",
    );
    if (res) {
      knowTitle = "";
      knowSummary = "";
      knowEvidence = "";
    }
  }

  async function submitImprovementProposal(): Promise<void> {
    if (!profile || !impTitle.trim() || !impProblem.trim() || !impHypothesis.trim()) return;
    const res = await runAction(
      "/api/v1/immortal/improvements/propose",
      {
        profile_id: profile.profile_id,
        title: impTitle.trim(),
        problem: impProblem.trim(),
        hypothesis: impHypothesis.trim(),
      },
      "已提交功法改良提案至 ImprovementStore（待人工评审，AI 不可自批）",
    );
    if (res) {
      impTitle = "";
      impProblem = "";
      impHypothesis = "";
    }
  }

  async function runSimulator(): Promise<void> {
    if (!profile || !simWish.trim()) return;
    const res = await runAction(
      "/api/v1/immortal/simulator/run",
      {
        profile_id: profile.profile_id,
        wish: simWish.trim(),
        weekly_hours: Number(simHours) || 5,
        horizon_weeks: Number(simWeeks) || 4,
      },
      "天道模拟器多路径推演完成（仅模拟参考，计 0 正式成长值）",
    );
    if (res) {
      simResult = res as typeof simResult;
    }
  }

  async function syncMoneyMilestone(orderId: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/money/sync_milestone",
      { profile_id: profile.profile_id, order_id: orderId, dimension: "liliang" },
      "已将真实交付订单幂等计入财富道成长里程碑",
    );
  }

  async function quickStartProfile(preset: (typeof QUICK_STARTS)[number]): Promise<void> {
    obNickname = preset.nickname;
    obMentor = preset.mentor;
    obVision = preset.wish;
    obInterests = preset.interests;
    await submitProfile(false);
    if (selectedProfileId) {
      mentorWish = preset.wish;
      await runAction(
        "/api/v1/immortal/mentor/plan",
        { profile_id: selectedProfileId, wish: preset.wish, create_goal: true, propose_interest_memory: true },
        "已建档并由 AI 师尊生成今日天命",
      );
      mentorWish = "";
      activeTab = "realm";
    }
  }

  const QUICK_IMPROVEMENTS = [
    {
      label: "缩小起步粒度（15分钟）",
      title: "将每日主修炼任务拆分为 15 分钟零阻力微步",
      problem: "单次行动超过 30 分钟时启动摩擦高，容易延期或中断",
      hypothesis: "把第一步压缩到 15 分钟可交付微产物后，连续 7 日完成率将明显提升",
    },
    {
      label: "并行目标减负（≤3个）",
      title: "收束同时推进的修炼目标至 3 个以内",
      problem: "并行目标过多导致精力分散，难以形成可核验作品闭环",
      hypothesis: "聚焦 1 个主大道 + 最多 2 个辅目标后，作品产出密度更高且无焦虑",
    },
    {
      label: "晚间轻量复盘锚点",
      title: "为每日天命增加 1 键晚间复盘与道韵沉淀",
      problem: "完成行动后缺少快速复盘入口，经验难沉淀为可复用方法",
      hypothesis: "通过证据芯片完成复盘，可持续积累个人 PhilosophyStore 经验",
    },
  ] as const;

  async function quickCaptureLatestKnowledge(): Promise<void> {
    if (!profile) return;
    const latest = timeline.find((e) => e.score_delta > 0 && !e.revoked_at);
    const visionText = profile.dao_heart?.vision || profile.nickname;
    knowTitle = latest
      ? `修炼实证：${latest.reason.slice(0, 32)}`
      : `道心方向：${visionText.slice(0, 32)}`;
    knowSummary = latest
      ? `在「${latest.dimension}」维度完成可核验现实行动（+${latest.score_delta}），来源 ${latest.source_ref}。`
      : `当前围绕「${visionText}」建立现实可验证修炼路径。`;
    knowEvidence = latest ? latest.evidence_ref || latest.event_id : `profile:${profile.profile_id}`;
    knowType = "idea";
    await submitKnowledgeNode();
  }

  async function quickSubmitImprovement(preset: (typeof QUICK_IMPROVEMENTS)[number]): Promise<void> {
    impTitle = preset.title;
    impProblem = preset.problem;
    impHypothesis = preset.hypothesis;
    await submitImprovementProposal();
  }

  async function approveChronicleTicket(): Promise<void> {
    if (!chronicleResult?.video_ticket?.ticket_id) return;
    busy = true;
    errorMsg = "";
    noticeMsg = "";
    try {
      const ticketId = chronicleResult.video_ticket.ticket_id;
      await decideControlApproval(baseUrl, token, ticketId, "approve", "用户在万道仙界审批放行渡劫纪录片 Video Factory 工单");
      chronicleResult = {
        ...chronicleResult,
        video_ticket: {
          ...chronicleResult.video_ticket,
          status: "queued",
          requires_approval: false,
        },
      };
      noticeMsg = "已审批放行 Video Factory 渡劫纪录片工单（queued，等待实际渲染与 MP4 验收）";
      await loadSnapshot();
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : String(err);
    } finally {
      busy = false;
    }
  }

  async function toggleDaoPath(pathKey: string): Promise<void> {
    if (!profile) return;
    const current = profile.selected_paths ?? [];
    const exists = current.includes(pathKey);
    const nextPaths = exists ? current.filter((p) => p !== pathKey) : [...current, pathKey];
    if (nextPaths.length === 0) {
      errorMsg = "请至少保留 1 条主修大道";
      return;
    }
    await runAction(
      "/api/v1/immortal/profile",
      {
        profile_id: profile.profile_id,
        nickname: profile.nickname,
        mentor_persona: profile.mentor_persona,
        dao_heart: profile.dao_heart,
        selected_paths: nextPaths,
      },
      exists ? "已从主修星图移除该大道" : "已点亮该大道至主修星图",
    );
  }

  async function requestMentorReview(): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/mentor/review",
      { profile_id: profile.profile_id },
      "AI 师尊已完成本周修行复盘与破境诊断",
    );
    if (res) {
      mentorReview = res as typeof mentorReview;
    }
  }

  async function distillEventToPhilosophy(eventId: string, reasonText: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/philosophy/distill",
      {
        profile_id: profile.profile_id,
        event_id: eventId,
        reflection: `经实证沉淀：${reasonText.slice(0, 120)}`,
        user_authorized: true,
      },
      "已授权沉淀该笔成长实证至 PhilosophyStore",
    );
  }

  async function planForWishDirect(wishText: string, createGoal = false): Promise<void> {
    if (!profile || !wishText.trim()) return;
    mentorWish = wishText.trim();
    const planPayload: Record<string, unknown> = {
      profile_id: profile.profile_id,
      wish: mentorWish,
      create_goal: createGoal,
      propose_interest_memory: false,
    };
    if (mentorModel.trim()) planPayload.local_llm_model = mentorModel.trim();
    if (mentorBaseUrl.trim()) planPayload.local_llm_base_url = mentorBaseUrl.trim();
    const res = await runAction("/api/v1/immortal/mentor/plan", planPayload, "AI 师尊已生成今日破境天命");
    if (res) {
      mentorLastReply = String(res.mentor_message ?? "");
      mentorPlannerMeta =
        res.planner_meta && typeof res.planner_meta === "object"
          ? (res.planner_meta as { mode: string; model_id?: string; fallback_reason?: string })
          : null;
      mentorWish = "";
      activeTab = "realm";
    }
  }

  async function submitActionModify(act: DailyAction): Promise<void> {
    if (!profile || !editActionTitle.trim()) return;
    const res = await runAction(
      "/api/v1/immortal/actions/respond",
      {
        profile_id: profile.profile_id,
        action_id: act.action_id,
        decision: "modify",
        updated_title: editActionTitle.trim(),
        updated_step: editActionStep.trim() || act.concrete_step,
      },
      "已更新该条每日天命内容",
    );
    if (res) {
      editingActionId = "";
      editActionTitle = "";
      editActionStep = "";
    }
  }

  async function submitMentorAsk(presetQ?: string): Promise<void> {
    if (!profile) return;
    const q = (presetQ ?? mentorQuestion).trim();
    if (!q) return;
    const payload: Record<string, unknown> = {
      profile_id: profile.profile_id,
      question: q,
    };
    if (mentorModel.trim()) payload.local_llm_model = mentorModel.trim();
    if (mentorBaseUrl.trim()) payload.local_llm_base_url = mentorBaseUrl.trim();
    const res = await runAction("/api/v1/immortal/mentor/ask", payload, "AI 师尊已解惑");
    if (res && typeof res.answer === "string") {
      mentorAskAnswer = res.answer;
      mentorQuestion = "";
    }
  }

  async function scanLocalGitEvidence(): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/evidence/scan_local",
      { profile_id: profile.profile_id, max_commits: 5, dimension: "lingli" },
      "已扫描最近本地 Git 提交并生成待确认候选实证（0 分，需确认后入账）",
    );
  }

  async function scanLocalArtifactEvidence(subdirOverride?: string): Promise<void> {
    if (!profile) return;
    const target = (subdirOverride ?? artifactSubdir).trim() || "docs";
    artifactSubdir = target;
    await runAction(
      "/api/v1/immortal/evidence/scan_artifacts",
      { profile_id: profile.profile_id, subdir: target, max_files: 6, dimension: "linggan" },
      `已扫描本地目录 ${target} 近期作品并计算 SHA-256（0 分候选，待确认入账）`,
    );
  }

  async function runHeartDemonTrial(obstacleKind: string, chooseRest: boolean): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/mentor/obstacle",
      {
        profile_id: profile.profile_id,
        obstacle_kind: obstacleKind,
        create_micro_action: !chooseRest,
        choose_rest: chooseRest,
      },
      chooseRest
        ? "已记录安心休整，不扣任何修为"
        : "心魔试炼已拆解出5分钟破冰微步并加入今日天命",
    );
    if (res) {
      heartDemonReply = String(res.guidance ?? "");
      heartDemonNotice = String(res.non_diagnostic_notice ?? "");
    }
  }

  async function updateSpiritRoot(primary: string, secondary: string, hidden: boolean): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/profile",
      {
        profile_id: profile.profile_id,
        nickname: profile.nickname,
        avatar_style: profile.avatar_style,
        mentor_persona: profile.mentor_persona,
        spirit_root: {
          primary,
          secondary,
          label: `${primary}${secondary}双灵根`,
          source: "user_confirmed",
          hypothesis_note: "用户已主动探索确认（随时可重测或隐藏，不构成固定诊断）",
          hidden,
        },
      },
      hidden ? "已隐藏灵根展示（数据仍保留，可随时恢复）" : `已确认灵根为「${primary}${secondary}双灵根」`,
    );
    showRootEditor = false;
  }

  async function generateGrowthReport(): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/chronicle/report",
      { profile_id: profile.profile_id },
      "已生成渡劫成就卡与 Markdown 成长报告（SHA-256 可校验）",
    );
    if (res && res.card) {
      growthReport = res as typeof growthReport;
    }
  }

  function downloadGrowthReportMarkdown(): void {
    if (!growthReport?.markdown) return;
    const blob = new Blob([growthReport.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `muse_immortal_growth_report_${profile?.profile_id ?? "profile"}.md`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function toggleReduceMotion(): void {
    reduceMotion = !reduceMotion;
    try {
      localStorage.setItem("muse_immortal_reduce_motion", reduceMotion ? "1" : "0");
    } catch {
      // ignore storage errors
    }
  }

  async function completeGoalMilestone(goal: { goal_id: string; title: string; dimension: string }): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/goals",
      { profile_id: profile.profile_id, goal_id: goal.goal_id, status: "completed" },
      `目标「${goal.title}」已标记完成`,
    );
    await runAction(
      "/api/v1/immortal/events/record",
      {
        profile_id: profile.profile_id,
        idempotency_key: `goal-milestone:${profile.profile_id}:${goal.goal_id}`,
        actor_kind: "user",
        event_type: "project_milestone",
        source_type: "project_milestone",
        source_ref: `goal:${goal.goal_id}`,
        goal_id: goal.goal_id,
        dimension: goal.dimension || "lingli",
        evidence_ref: `goal_completed:${goal.goal_id}`,
        authorization_ref: `user_milestone:${profile.profile_id}`,
        verification_status: "user_confirmed",
        reason: `渡劫里程碑达成：${goal.title}`,
      },
      `渡劫达成！目标「${goal.title}」已幂等入账 +35 里程碑修为`,
    );
  }

  async function confirmEvidenceCandidate(eventId: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/evidence/confirm",
      { profile_id: profile.profile_id, candidate_event_id: eventId },
      "已核验外部实证并幂等计入成长账本（+20）",
    );
  }

  async function executeChronicleHandoff(): Promise<void> {
    if (!profile || !chronicleResult?.video_ticket?.ticket_id) return;
    const res = await runAction(
      "/api/v1/immortal/chronicle/execute",
      { profile_id: profile.profile_id, ticket_id: chronicleResult.video_ticket.ticket_id },
      "已完成 Video Factory 审批交接与成片状态核验",
    );
    if (res) {
      chronicleResult = {
        ...chronicleResult,
        video_rendered: Boolean(res.video_rendered),
        honesty_note: String(res.honesty_note ?? chronicleResult.honesty_note),
        video_ticket: {
          ...chronicleResult.video_ticket,
          status: String(res.status ?? "succeeded"),
          requires_approval: false,
        },
      };
    }
  }

  async function triggerChronicle(dispatchVideo: boolean): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/chronicle/generate",
      { profile_id: profile.profile_id, dispatch_video_factory: dispatchVideo },
      dispatchVideo
        ? "已生成成长纪录片分镜包（SHA-256）并提交 Video Factory 待审批队列"
        : "已生成成长纪录片分镜包（SHA-256 可校验）",
    );
    if (res) {
      chronicleResult = res as typeof chronicleResult;
    }
  }

  async function joinSectChallenge(sectId: string, sectName: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/sect/join_challenge",
      { profile_id: profile.profile_id, sect_id: sectId },
      `已加入【${sectName}】7日挑战，并自动生成道场目标与今日起步天命`,
    );
  }

  async function exportMethodPack(): Promise<void> {
    if (!profile) return;
    const res = await runAction(
      "/api/v1/immortal/sect/export_pack",
      { profile_id: profile.profile_id },
      "已导出隐私脱敏功法模板包（SHA-256 可校验）",
    );
    if (res && res.pack) {
      exportedPackJson = JSON.stringify(res.pack, null, 2);
      importPackText = exportedPackJson;
      exportedPackMeta = {
        pack_path: String(res.pack_path ?? ""),
        sha256: String(res.sha256 ?? ""),
        goals_exported: Number(res.goals_exported ?? 0),
        privacy_note: String(res.privacy_note ?? ""),
      };
    }
  }

  function downloadMethodPackJson(): void {
    if (!exportedPackJson) return;
    const blob = new Blob([exportedPackJson], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `muse_immortal_method_pack_${exportedPackMeta?.sha256.slice(0, 8) ?? "local"}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function importAuditedMethodPack(): Promise<void> {
    if (!profile || !importPackText.trim()) return;
    importAuditFindings = [];
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(importPackText) as Record<string, unknown>;
    } catch {
      importAuditFindings = ["JSON 解析失败，请检查模板包格式"];
      return;
    }
    const res = await runAction(
      "/api/v1/immortal/sect/import_pack",
      { profile_id: profile.profile_id, pack: parsed, dry_run: false },
      "功法模板包安全审计通过，已导入道场目标",
    );
    if (res && res.audit_passed === false) {
      importAuditFindings = Array.isArray(res.findings) ? res.findings.map(String) : ["安全审计未通过"];
      noticeMsg = "";
      errorMsg = "模板包未通过安全审计，已拦截导入";
    }
  }

  async function importLocalConnector(
    typeOverride?: "local_ics_calendar" | "local_activity_csv",
    contentOverride?: string,
  ): Promise<void> {
    if (!profile) return;
    const cType = typeOverride ?? connectorType;
    const content = (contentOverride ?? connectorRawText).trim();
    if (!content) return;
    await runAction(
      "/api/v1/immortal/connectors/import_local",
      {
        profile_id: profile.profile_id,
        connector_type: cType,
        raw_content: content,
        consent_granted: true,
        scope: cType === "local_ics_calendar" ? "calendar_focus_read_only" : "activity_log_read_only",
      },
      "已按最小范围授权导入为候选实证（0 分，可前往成长纪事手动确认或随时撤权）",
    );
  }

  async function handleConnectorFileUpload(e: Event): Promise<void> {
    const input = e.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    connectorRawText = await file.text();
    connectorType = file.name.toLowerCase().endsWith(".csv") ? "local_activity_csv" : "local_ics_calendar";
    connectorConsent = true;
  }

  async function revokeLocalConnector(connectorId: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/connectors/revoke",
      { profile_id: profile.profile_id, connector_id: connectorId, revoke_unverified_candidates: true },
      "已撤销该数据源授权并清理未核验候选（已确认历史成果不受影响）",
    );
  }

  function applyCustomSectPreset(p: { name: string; dao_path: string; dimension: string; creed: string }): void {
    customSectName = p.name;
    customSectPath = p.dao_path;
    customSectDim = p.dimension;
    customSectCreed = p.creed;
  }

  async function foundCustomSect(): Promise<void> {
    if (!profile || !customSectName.trim()) return;
    const res = await runAction(
      "/api/v1/immortal/sect/found",
      {
        profile_id: profile.profile_id,
        name: customSectName.trim(),
        dao_path: customSectPath,
        dimension: customSectDim,
        creed: customSectCreed.trim(),
      },
      `恭喜开宗立派！「${customSectName.trim()}」已正式立宗并生成拜师令`,
    );
    if (res) {
      customSectName = "";
      customSectCreed = "";
    }
  }

  async function recruitDisciple(sectId: string, nameOverride?: string, kindOverride?: "local_member" | "invited_peer" | "ai_avatar", roleOverride?: string): Promise<void> {
    if (!profile) return;
    const targetName = (nameOverride ?? discipleName).trim();
    if (!targetName) return;
    const res = await runAction(
      "/api/v1/immortal/sect/recruit",
      {
        profile_id: profile.profile_id,
        sect_id: sectId,
        disciple_name: targetName,
        disciple_kind: kindOverride ?? discipleKind,
        role_title: roleOverride ?? discipleRole,
      },
      `已招收「${targetName}」入宗！`,
    );
    if (res && !nameOverride) {
      discipleName = "";
    }
  }

  async function dismissDisciple(discipleId: string): Promise<void> {
    if (!profile) return;
    await runAction(
      "/api/v1/immortal/sect/dismiss",
      { profile_id: profile.profile_id, disciple_id: discipleId },
      "已将该弟子请离宗门名册",
    );
  }

  function copyInviteCode(code: string, sectName: string): void {
    try {
      navigator.clipboard?.writeText(`【万道纪元 · ${sectName} 拜师令】邀请码：${code}`);
      noticeMsg = `已复制【${sectName}】拜师令：${code}`;
    } catch {
      noticeMsg = `拜师令：${code}`;
    }
  }
  let chronicleBusy = false;
  let chronicleProgress = 0;
  let chronicleVideoUrl = "";

  function clearChronicleVideo(): void {
    if (chronicleVideoUrl) {
      URL.revokeObjectURL(chronicleVideoUrl);
      chronicleVideoUrl = "";
    }
    chronicleProgress = 0;
  }

  async function recordRealmChronicle(): Promise<void> {
    if (chronicleBusy || typeof window === "undefined" || typeof MediaRecorder === "undefined") return;
    clearChronicleVideo();
    chronicleBusy = true;
    chronicleProgress = 1;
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
        img.src = "/assets/xuanji_immortal_cinema.jpg";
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
        const notes = [220.0, 261.63, 329.63, 392.0, 440.0, 523.25, 440.0, 329.63];
        const t0 = audioCtx.currentTime + 0.05;
        notes.forEach((freq, i) => {
          if (!audioCtx) return;
          const osc = audioCtx.createOscillator();
          const g = audioCtx.createGain();
          osc.type = i % 2 === 0 ? "sine" : "triangle";
          osc.frequency.setValueAtTime(freq, t0 + i * 0.58);
          g.gain.setValueAtTime(0.001, t0 + i * 0.58);
          g.gain.exponentialRampToValueAtTime(0.30, t0 + i * 0.58 + 0.09);
          g.gain.exponentialRampToValueAtTime(0.001, t0 + i * 0.58 + 0.74);
          osc.connect(g);
          g.connect(master);
          osc.start(t0 + i * 0.58);
          osc.stop(t0 + i * 0.58 + 0.80);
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

      const snapAny = snapshot as unknown as Record<string, any> | null;
      const nick = snapAny?.profile?.nickname || "清风道友";
      const realmName = snapAny?.realm?.name || snapAny?.profile?.realm_name || "炼气初境";
      const realmLv = snapAny?.realm?.level ?? snapAny?.profile?.realm_level ?? 1;
      const xp = snapAny?.profile?.total_xp ?? snapAny?.realm?.total_xp ?? 0;
      const vision = snapAny?.profile?.vision || "以实作证道，每一件真成果皆入成长志";
      const pills = [
        `当前境界 · Lv.${realmLv} ${realmName}`,
        `累计修为 · ${xp} 点真实成果积分`,
        `今日道心 · ${String(vision).slice(0, 22)}`,
      ];

      const startTs = performance.now();
      await new Promise<void>((resolve) => {
        const draw = (now: number) => {
          const elapsed = now - startTs;
          const p = Math.min(1, elapsed / durMs);
          chronicleProgress = Math.max(1, Math.min(99, Math.round(p * 100)));

          ctx.fillStyle = "#14201c";
          ctx.fillRect(0, 0, w, h);
          if (bgImg) {
            const scale = 1.0 + p * 0.08;
            const dw = w * scale;
            const dh = h * scale;
            ctx.save();
            ctx.globalAlpha = 0.92;
            ctx.drawImage(bgImg, (w - dw) * 0.5, (h - dh) * 0.5, dw, dh);
            ctx.restore();
          }

          const scrim = ctx.createLinearGradient(0, 0, w, h);
          scrim.addColorStop(0, "rgba(16, 27, 23, 0.70)");
          scrim.addColorStop(0.55, "rgba(19, 31, 27, 0.42)");
          scrim.addColorStop(1, "rgba(13, 20, 17, 0.76)");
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
          ctx.fillText("璇玑修真成长志 · 有声典藏", 56, 86);

          ctx.save();
          ctx.globalAlpha = Math.min(1, p * 4.5);
          ctx.fillStyle = "#f6f1e7";
          ctx.font = "700 42px 'Noto Serif SC', 'Songti SC', serif";
          ctx.fillText(`${nick} · 破境纪行`.slice(0, 18), 56, 152);
          ctx.fillStyle = "rgba(246, 241, 231, 0.84)";
          ctx.font = "500 19px 'Noto Sans SC', sans-serif";
          ctx.fillText(`Lv.${realmLv} ${realmName} · 修为 ${xp}`, 56, 194);
          ctx.restore();

          pills.forEach((line, idx) => {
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
        chronicleVideoUrl = URL.createObjectURL(blob);
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "成长志直出失败";
    } finally {
      chronicleBusy = false;
      chronicleProgress = 0;
    }
  }

  interface GraceImmortalTrialReport {
    engine: string;
    dir: string;
    action: string;
    realmIndex: number;
    realmName: string;
    xp: number;
    nextRealmXp: number;
    progressPct: number;
    daoHeart: number;
    spiritPower: number;
    demonsSlain: number;
    breakthroughs: number;
    powerIndex: number;
    actionNote: string;
    elapsedMs: number;
  }

  const isDesktopRuntime = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  let graceImmortal: GraceImmortalTrialReport | null = null;
  let graceImmortalBusy = false;

  async function runGraceImmortalAction(
    action: "status" | "meditate" | "trial" | "spirit" | "breakthrough" | "reset",
  ): Promise<void> {
    if (graceImmortalBusy) return;
    graceImmortalBusy = true;
    try {
      if (isDesktopRuntime) {
        graceImmortal = await invoke<GraceImmortalTrialReport>("run_grace_immortal_trial", { action });
      } else {
        const cur = graceImmortal ?? {
          engine: "grace-0.3.8-web",
          dir: "browser",
          action: "status",
          realmIndex: 0,
          realmName: "炼气期",
          xp: 30,
          nextRealmXp: 100,
          progressPct: 30,
          daoHeart: 72,
          spiritPower: 70,
          demonsSlain: 0,
          breakthroughs: 0,
          powerIndex: 71,
          actionNote: "仙途脉象已同步",
          elapsedMs: 0,
        };
        const realms = ["炼气期", "筑基期", "金丹期", "元婴期", "化神期", "合体期", "大乘期", "渡劫飞升"];
        const needs = [100, 160, 240, 340, 460, 600, 780, 999];
        let r = cur.realmIndex;
        let xp = cur.xp;
        let dh = cur.daoHeart;
        let sp = cur.spiritPower;
        let ds = cur.demonsSlain;
        let bt = cur.breakthroughs;
        let note = cur.actionNote;
        if (action === "meditate") { xp += 18; dh = Math.min(100, dh + 6); sp = Math.min(100, sp + 5); note = "打坐吐纳圆满：修为+18"; }
        else if (action === "trial") { xp += 24; dh = Math.min(100, dh + 12); ds += 1; note = "心魔试炼获胜：斩魔+1"; }
        else if (action === "spirit") { xp += 16; sp = Math.min(100, sp + 14); dh = Math.min(100, dh + 4); note = "五行灵根调和：灵力+14"; }
        else if (action === "breakthrough") {
          const need = needs[r] ?? 999;
          if (r < 7 && xp >= need) { xp -= need; r += 1; bt += 1; dh = Math.min(100, dh + 10); sp = Math.min(100, sp + 10); note = `成功破境晋升「${realms[r]}」`; }
          else { xp += 28; note = "蓄力冲击境界：修为+28"; }
        } else if (action === "reset") { r = 0; xp = 30; dh = 72; sp = 70; ds = 0; bt = 0; note = "已重修道基"; }
        const nextNeed = needs[r] ?? 999;
        graceImmortal = {
          ...cur,
          action,
          realmIndex: r,
          realmName: realms[r] ?? "渡劫飞升",
          xp,
          nextRealmXp: nextNeed,
          progressPct: Math.min(100, Math.floor((xp * 100) / nextNeed)),
          daoHeart: dh,
          spiritPower: sp,
          demonsSlain: ds,
          breakthroughs: bt,
          powerIndex: Math.min(100, Math.floor((dh + sp) / 2 + r * 4)),
          actionNote: note,
          elapsedMs: 0,
        };
      }
      if (action !== "status" && graceImmortal) {
        noticeMsg = `[Grace 原生修仙枢] ${graceImmortal.actionNote}`;
      }
    } catch (err) {
      errorMsg = err instanceof Error ? err.message : "Grace 修仙功法引擎调用失败";
    } finally {
      graceImmortalBusy = false;
    }
  }

  onMount(() => {
    void runGraceImmortalAction("status");
  });
</script>

<section class={`immortal-shell ${reduceMotion ? "reduce-motion" : ""}`}>
  <header class="immortal-hero">
    <div class="hero-left">
      <div class="eyebrow">璇玑 · 修真成长记</div>
      <h1>以实作证道，每件真成果升一阶修为</h1>
      <p class="subtitle">
        每完成一件交互成品、宣传视频或深度调研，自动记入修为、突破境界并演化灵宠，亦可直出有声成长志。
      </p>
    </div>
    <div class="hero-right">
      <button class="btn-gold" type="button" onclick={() => onNavigate("overview")}>
        造物攒修为
      </button>
      <button class="btn-astral" type="button" onclick={() => onLaunchOneClick("", "video_only")}>
        拍片攒修为
      </button>
      <button class="btn-jade" type="button" onclick={recordRealmChronicle} disabled={chronicleBusy}>
        {chronicleBusy ? `直出 ${chronicleProgress}%` : "直出成长志"}
      </button>
      <button class="btn-ghost" type="button" onclick={() => loadSnapshot()} disabled={loading || busy}>
        {loading ? "同步中…" : "刷新修为"}
      </button>
    </div>
  </header>

  {#if chronicleVideoUrl}
    <div class="chronicle-box">
      <!-- svelte-ignore a11y_media_has_caption -->
      <video src={chronicleVideoUrl} controls autoplay loop playsinline class="chronicle-video"></video>
      <div class="chronicle-bar">
        <a class="btn-gold" href={chronicleVideoUrl} download="璇玑修真成长志.webm">保存 .webm</a>
        <button type="button" class="btn-ghost" onclick={clearChronicleVideo}>收起</button>
      </div>
    </div>
  {/if}

  {#if errorMsg}
    <div class="banner is-error" role="alert">{errorMsg}</div>
  {/if}
  {#if noticeMsg}
    <div class="banner is-ok" role="status">{noticeMsg}</div>
  {/if}

  <div class="card" style="margin-bottom:14px;border:1px solid rgba(201,169,106,0.45);background:linear-gradient(135deg,rgba(246,241,231,0.92),rgba(236,244,239,0.92));">
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
      <div>
        <strong style="color:#3f6659;">Grace 原生修仙功法枢 · 第 43 号 ELF（150 模块里程碑）</strong>
        <p class="muted" style="margin:4px 0 0;">
          {#if graceImmortal}
            {graceImmortal.realmName} · 修为 {graceImmortal.xp}/{graceImmortal.nextRealmXp}（{graceImmortal.progressPct}%）· 道心 {graceImmortal.daoHeart} · 灵力 {graceImmortal.spiritPower} · 斩魔 {graceImmortal.demonsSlain} · 渡劫 {graceImmortal.breakthroughs} · {graceImmortal.elapsedMs} ms
          {:else}
            零依赖 Grace 0.3.8 原生修仙账本，离线亦可随时吐纳、斩心魔、调灵根与破境渡劫。
          {/if}
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;">
        <button type="button" class="btn-jade" disabled={graceImmortalBusy} onclick={() => void runGraceImmortalAction("meditate")}>打坐吐纳</button>
        <button type="button" class="btn-gold" disabled={graceImmortalBusy} onclick={() => void runGraceImmortalAction("trial")}>斩心魔劫</button>
        <button type="button" class="btn-astral" disabled={graceImmortalBusy} onclick={() => void runGraceImmortalAction("spirit")}>调和灵根</button>
        <button type="button" class="btn-gold" disabled={graceImmortalBusy} onclick={() => void runGraceImmortalAction("breakthrough")}>破境渡劫</button>
        <button type="button" class="btn-ghost" disabled={graceImmortalBusy} onclick={() => void runGraceImmortalAction("reset")}>重修道基</button>
      </div>
    </div>
  </div>

  {#if !snapshot && loading}
    <div class="card empty-card">正在连接天道中枢与个人成长账本…</div>
  {:else if snapshot?.needs_onboarding}
    <div class="card onboarding-card">
      <h2>开启你的修真成长档案</h2>
      <p class="muted">
        点选一个当前最感兴趣的方向即可建档并生成今日天命，也可在下方自定义道号与道心。
      </p>
      <div class="btn-row">
        {#each QUICK_STARTS as qs}
          <button type="button" class="btn-gold" onclick={() => quickStartProfile(qs)} disabled={busy}>
            {qs.label}
          </button>
        {/each}
      </div>
      <div class="form-grid">
        <label>
          <span>道号 / 昵称</span>
          <input type="text" bind:value={obNickname} placeholder="例如：清风道友" />
        </label>
        <label>
          <span>选择 AI 师尊人格（只改表达风格，不改权限）</span>
          <select bind:value={obMentor}>
            {#each snapshot.mentor_personas as persona}
              <option value={persona.key}>{persona.name} — {persona.title}</option>
            {/each}
          </select>
        </label>
        <label class="full">
          <span>此刻最想实现的一个愿望或现实目标（道心）</span>
          <input type="text" bind:value={obVision} placeholder="例如：学会 Python 写出实用工具 / 提升体能 / 拍出好照片" />
        </label>
        <label>
          <span>兴趣关键词（逗号分隔）</span>
          <input type="text" bind:value={obInterests} placeholder="编程, 摄影, 运动, 创作" />
        </label>
        <label>
          <span>每周可投入时长（小时）</span>
          <input type="number" min="1" max="60" bind:value={obWeeklyHours} />
        </label>
      </div>
      <div class="actions-row">
        <button class="btn-gold" type="button" onclick={() => submitProfile(false)} disabled={busy}>
          {busy ? "正在凝结道心…" : "创建修仙角色并进入仙界"}
        </button>
      </div>
    </div>
  {:else if profile && growth}
    <nav class="subnav" aria-label="万道仙界导航">
      {#each TABS as t}
        <button
          type="button"
          class:active={activeTab === t.key}
          onclick={() => (activeTab = t.key)}
        >
          {t.label}
        </button>
      {/each}
    </nav>

    {#if activeTab === "realm"}
      <div class="realm-grid">
        <article class="card realm-card">
          <div class="realm-head">
            <div>
              <span class="pill-gold">第 {growth.realm.level} 重境界</span>
              <h2>{profile.nickname} · {growth.realm.name}</h2>
              <p class="muted">{growth.realm.tagline}</p>
            </div>
            <div class="score-box">
              <div class="score-num">{growth.total_score}</div>
              <div class="score-label">账本重算成长值 ({growth.rule_version})</div>
            </div>
          </div>

          <div class="progress-wrap">
            <div class="progress-bar">
              <div class="progress-fill" style={`width: ${growth.realm.progress_pct}%`}></div>
            </div>
            <div class="progress-meta">
              <span>已核验真实事件：{growth.counts.official_events} 笔</span>
              <span>
                {#if growth.realm.next_realm_name}
                  距【{growth.realm.next_realm_name}】还需 {growth.realm.points_to_next} 点
                {:else}
                  已达当前纪元最高境界
                {/if}
              </span>
            </div>
          </div>

          <div class="spirit-row">
            <div class="section-head">
              <div>
                <strong>灵根：</strong>
                {#if profile.spirit_root?.hidden}
                  <span class="muted">已按你的偏好隐藏</span>
                {:else}
                  <span>{profile.spirit_root?.label || "待探索"}</span>
                  <span class={`badge ${profile.spirit_root?.source === "user_confirmed" ? "is-jade" : "is-amber"}`}>
                    {profile.spirit_root?.source === "user_confirmed" ? "用户已确认" : "AI 建议（可修改）"}
                  </span>
                {/if}
              </div>
              <div class="btn-row">
                <button type="button" class="btn-ghost" onclick={() => (showRootEditor = !showRootEditor)} disabled={busy}>
                  {showRootEditor ? "收起" : "重测/修改灵根"}
                </button>
                <button
                  type="button"
                  class="btn-ghost"
                  onclick={() =>
                    updateSpiritRoot(
                      profile.spirit_root?.primary || "木",
                      profile.spirit_root?.secondary || "水",
                      !Boolean(profile.spirit_root?.hidden),
                    )}
                  disabled={busy}
                >
                  {profile.spirit_root?.hidden ? "恢复显示" : "隐藏灵根"}
                </button>
              </div>
            </div>
            {#if !profile.spirit_root?.hidden}
              <div class="muted small">{profile.spirit_root?.hypothesis_note || "灵根非固定诊断，可随时探索重测或隐藏"}</div>
            {/if}
            {#if showRootEditor}
              <div class="provenance-drawer">
                <div class="btn-row">
                  <span class="muted small">主灵根：</span>
                  {#each FIVE_ELEMENTS as el}
                    <button
                      type="button"
                      class={rootPrimary === el ? "btn-astral" : "btn-ghost"}
                      onclick={() => (rootPrimary = el)}
                    >
                      {el}
                    </button>
                  {/each}
                </div>
                <div class="btn-row">
                  <span class="muted small">辅灵根：</span>
                  {#each FIVE_ELEMENTS as el}
                    <button
                      type="button"
                      class={rootSecondary === el ? "btn-astral" : "btn-ghost"}
                      onclick={() => (rootSecondary = el)}
                    >
                      {el}
                    </button>
                  {/each}
                </div>
                <div class="actions-row">
                  <button
                    type="button"
                    class="btn-gold"
                    onclick={() => updateSpiritRoot(rootPrimary, rootSecondary, false)}
                    disabled={busy}
                  >
                    确认保存为「{rootPrimary}{rootSecondary}双灵根」
                  </button>
                </div>
              </div>
            {/if}
          </div>

          <div class="spirit-row">
            <strong>万道星图 · 十二大道主修（点击点亮/收起）</strong>
            <div class="btn-row">
              {#each snapshot?.dao_paths ?? [] as dp (dp.key)}
                {@const isSelected = (profile.selected_paths ?? []).includes(dp.key)}
                {@const goalCount = goals.filter((g) => g.dao_path === dp.key && g.status === "active").length}
                <button
                  type="button"
                  class={isSelected ? "btn-astral" : "btn-ghost"}
                  onclick={() => toggleDaoPath(dp.key)}
                  disabled={busy}
                >
                  {dp.name}{goalCount > 0 ? ` (${goalCount})` : ""}
                </button>
              {/each}
            </div>
          </div>
        </article>

        <article class="card destiny-card">
          <div class="section-head">
            <h3>每日天命 · 今日最值得做的行动</h3>
            <button class="btn-ghost" type="button" onclick={() => (activeTab = "mentor")}>
              让师尊重新拆解
            </button>
          </div>
          {#if mentorLastReply}
            <div class="mentor-quote">{mentorLastReply}</div>
          {/if}
          {#if mentorObstacles.length > 0}
            {#each mentorObstacles as obs}
              <div class="obstacle-tip">
                <strong>{obs.title}</strong>：{obs.advice}
              </div>
            {/each}
          {/if}

          {#if actions.length === 0}
            <p class="muted">暂无今日行动。可直接点选下方快捷方向生成今日天命，或前往「师尊道场」自定义愿望：</p>
            <div class="btn-row">
              {#each QUICK_STARTS as qs}
                <button type="button" class="btn-gold" onclick={() => planForWishDirect(qs.wish, true)} disabled={busy}>
                  开启：{qs.label}
                </button>
              {/each}
            </div>
          {:else}
            <div class="action-list">
              {#each actions.slice(0, 5) as act (act.action_id)}
                <div class={`action-item slot-${act.slot} status-${act.status}`}>
                  <div class="action-top">
                    <span class="badge">{act.slot === "primary" ? "今日主行动" : "轻量备选"}</span>
                    <span class="badge is-dim">{act.dimension} · 约 {act.estimated_minutes} 分钟</span>
                    <span class="status-tag">{act.status}</span>
                  </div>
                  <h4>{act.title}</h4>
                  <p class="step-text">{act.concrete_step}</p>
                  {#if act.reason}
                    <p class="muted small">推荐原因：{act.reason}</p>
                  {/if}
                  {#if act.commander_ticket_id}
                    <p class="ticket-meta">
                      Commander Ticket: <code>{act.commander_ticket_id.slice(0, 12)}</code>
                      {#if act.commander_ticket}
                        · 队列权威状态：<strong>{act.commander_ticket.status}</strong>
                        {#if act.commander_ticket.approved_by}
                          · 审批放行：<code>{act.commander_ticket.approved_by}</code>
                        {/if}
                        {#if act.commander_ticket.artifact_sha256}
                          · 产物 SHA-256：<code>{act.commander_ticket.artifact_sha256.slice(0, 16)}</code>
                        {/if}
                      {/if}
                    </p>
                  {/if}

                  {#if act.status !== "completed"}
                    <div class="btn-row">
                      {#if act.status === "recommended"}
                        <button type="button" class="btn-astral" onclick={() => respondAction(act, "accept")} disabled={busy}>接受</button>
                      {/if}
                      {#if !act.commander_ticket_id}
                        <select
                          aria-label="任务风险等级"
                          value={dispatchRiskByAction[act.action_id] || act.risk_level || "low"}
                          onchange={(e) => {
                            const val = (e.currentTarget as HTMLSelectElement).value as "low" | "medium" | "high";
                            dispatchRiskByAction = { ...dispatchRiskByAction, [act.action_id]: val };
                          }}
                          disabled={busy}
                        >
                          <option value="low">低风险（直接入队）</option>
                          <option value="medium">中风险（需人工审批）</option>
                          <option value="high">高风险（强审批门禁）</option>
                        </select>
                        <button type="button" class="btn-astral" onclick={() => dispatchToCommander(act)} disabled={busy}>
                          派发 Commander 任务
                        </button>
                      {/if}
                      {#if act.commander_ticket?.status === "waiting_approval"}
                        <button
                          type="button"
                          class="btn-gold"
                          onclick={() => decideTicketApproval(act.commander_ticket!.ticket_id, "approve")}
                          disabled={busy}
                        >
                          批准放行（APPROVE-TICKET）
                        </button>
                        <button
                          type="button"
                          class="btn-ghost"
                          onclick={() => decideTicketApproval(act.commander_ticket!.ticket_id, "reject")}
                          disabled={busy}
                        >
                          驳回任务
                        </button>
                      {/if}
                      {#if act.commander_ticket?.status === "queued"}
                        <button
                          type="button"
                          class="btn-astral"
                          onclick={() => executeBoundWorker(act)}
                          disabled={busy}
                        >
                          运行绑定 Worker（生成 SHA-256 产物）
                        </button>
                      {/if}
                      <button
                        type="button"
                        class="btn-gold"
                        onclick={() => {
                          completingActionId = completingActionId === act.action_id ? "" : act.action_id;
                          if (!completionEvidence && act.commander_ticket?.evidence_ref) {
                            completionEvidence = act.commander_ticket.evidence_ref;
                          }
                        }}
                        disabled={busy || act.commander_ticket?.status === "waiting_approval"}
                      >
                        提交证据并完成
                      </button>
                      <button
                        type="button"
                        class="btn-ghost"
                        onclick={() => {
                          if (editingActionId === act.action_id) {
                            editingActionId = "";
                          } else {
                            editingActionId = act.action_id;
                            editActionTitle = act.title;
                            editActionStep = act.concrete_step;
                          }
                        }}
                        disabled={busy}
                      >
                        修改
                      </button>
                      <button type="button" class="btn-ghost" onclick={() => respondAction(act, "defer")} disabled={busy}>延期</button>
                      <button type="button" class="btn-ghost" onclick={() => respondAction(act, "rest")} disabled={busy}>休息</button>
                      <button type="button" class="btn-ghost" onclick={() => respondAction(act, "reject")} disabled={busy}>拒绝</button>
                    </div>
                  {:else}
                    <p class="evidence-done">已完成证据：{act.evidence_summary}</p>
                  {/if}

                  {#if editingActionId === act.action_id}
                    <div class="complete-box">
                      <label>
                        <span>修改行动标题</span>
                        <input type="text" bind:value={editActionTitle} />
                      </label>
                      <label>
                        <span>修改具体执行步骤</span>
                        <textarea rows="2" bind:value={editActionStep}></textarea>
                      </label>
                      <div class="btn-row">
                        <button type="button" class="btn-gold" onclick={() => submitActionModify(act)} disabled={busy || !editActionTitle.trim()}>
                          保存修改
                        </button>
                        <button type="button" class="btn-ghost" onclick={() => (editingActionId = "")}>取消</button>
                      </div>
                    </div>
                  {/if}

                  {#if completingActionId === act.action_id}
                    <div class="complete-box">
                      <div class="btn-row">
                        {#each QUICK_EVIDENCE_CHIPS as chip}
                          <button
                            type="button"
                            class="btn-ghost"
                            onclick={() => {
                              completionEvidence = chip;
                              if (!completionReflection) completionReflection = `执行「${act.title}」顺利收尾，保持低阻力节奏有效。`;
                            }}
                          >
                            填入：{chip.slice(0, 14)}…
                          </button>
                        {/each}
                      </div>
                      <label>
                        <span>完成证据（必填，例如文件路径、代码/笔记摘要或实测结果）</span>
                        <input
                          type="text"
                          bind:value={completionEvidence}
                          placeholder={act.verification_hint || "写下你真实完成的结果或产物路径"}
                        />
                      </label>
                      <label>
                        <span>修行心得（可选，勾选下方授权后沉淀至 PhilosophyStore）</span>
                        <input
                          type="text"
                          bind:value={completionReflection}
                          placeholder="这次行动中什么方法最有效？下次可以复用什么？"
                        />
                      </label>
                      <label class="check-row">
                        <input type="checkbox" bind:checked={completionDistill} />
                        <span>我明确授权将本条心得沉淀至 PhilosophyStore 经验库</span>
                      </label>
                      <button type="button" class="btn-gold" onclick={() => submitCompletion(act)} disabled={busy}>
                        确认入账成长事件
                      </button>
                    </div>
                  {/if}
                </div>
              {/each}
            </div>
          {/if}
        </article>
      </div>

      <article class="card dims-card">
        <div class="section-head">
          <h3>六大成长维度（点击卡片查看积分来源，非医学/心理诊断）</h3>
          <span class="muted small">已隔离模拟事件：{growth.counts.simulation_events_excluded} · 未核验候选：{growth.counts.candidate_events_excluded}</span>
        </div>
        <div class="dims-grid">
          {#each growth.dimensions as dim (dim.key)}
            <button
              type="button"
              class="dim-tile"
              class:selected={inspectedDimension?.key === dim.key}
              onclick={() => (inspectedDimension = inspectedDimension?.key === dim.key ? null : dim)}
            >
              <div class="dim-top">
                <span class="dim-name">{dim.name}</span>
                <span class="dim-score">{dim.score}</span>
              </div>
              <div class="dim-theme">{dim.theme}</div>
              <div class="dim-meta">{dim.event_count} 笔核验来源 · {dim.boundary}</div>
            </button>
          {/each}
        </div>
        {#if inspectedDimension}
          <div class="provenance-drawer">
            <h4>【{inspectedDimension.name}】积分来源追溯</h4>
            {#if inspectedDimension.recent_sources.length === 0}
              <p class="muted">该维度尚无已核验成长事件。</p>
            {:else}
              <ul>
                {#each inspectedDimension.recent_sources as src}
                  <li>
                    <strong>+{src.score_delta}</strong> · {src.reason}
                    <span class="muted">（证据：{src.evidence_ref} · 来源：{src.source_ref}）</span>
                  </li>
                {/each}
              </ul>
            {/if}
          </div>
        {/if}
      </article>
    {/if}

    {#if activeTab === "mentor"}
      <div class="two-col">
        <article class="card">
          <h3>AI 师尊 · 愿望拆解与今日天命</h3>
          <p class="muted">
            当前师尊：<strong>{snapshot?.mentor_personas.find((m) => m.key === profile.mentor_persona)?.name ?? profile.mentor_persona}</strong>
            （师尊基于 Super Agent 契约工作，只提供规划与建议，绝不未经授权直接改写 User Track 或执行高风险操作）
          </p>
          <div class="form-stack">
            <div class="btn-row">
              {#each QUICK_STARTS as qs}
                <button
                  type="button"
                  class="btn-ghost"
                  onclick={() => {
                    mentorWish = qs.wish;
                    void submitMentorPlan();
                  }}
                  disabled={busy}
                >
                  拆解：{qs.label}
                </button>
              {/each}
            </div>
            <div class="provenance-drawer">
              <div class="dim-top">
                <strong>师尊推理模型（可选预设 / 实时探测 / 自由填写）</strong>
                <button type="button" class="btn-ghost" onclick={probeMentorModels} disabled={probingModels || busy}>
                  {probingModels ? "探测中…" : "探测本地模型"}
                </button>
              </div>
              <div class="btn-row">
                <button
                  type="button"
                  class="btn-ghost"
                  onclick={() => {
                    mentorModel = "";
                    mentorBaseUrl = "";
                  }}
                >
                  自动选择
                </button>
                {#each mentorModelsInfo?.available_models ?? [] as lm (`${lm.base_url}:${lm.model_id}`)}
                  <button
                    type="button"
                    class="btn-astral"
                    onclick={() => {
                      mentorModel = lm.model_id;
                      mentorBaseUrl = lm.base_url;
                    }}
                  >
                    在线：{lm.model_id}
                  </button>
                {/each}
                {#each mentorModelsInfo?.preset_models ?? [
                  { model_id: "Qwen4-35B-A3B", base_url: "http://127.0.0.1:8080", label: "Qwen4-35B" },
                  { model_id: "qwen2.5:14b", base_url: "http://127.0.0.1:11434", label: "Qwen2.5 14B" },
                  { model_id: "qwen3:14b", base_url: "http://127.0.0.1:11434", label: "Qwen3 14B" },
                  { model_id: "deepseek-r1:14b", base_url: "http://127.0.0.1:11434", label: "DeepSeek-R1 14B" },
                  { model_id: "gemma3:12b", base_url: "http://127.0.0.1:1234", label: "Gemma3 12B" },
                ] as pm (`preset:${pm.model_id}`)}
                  <button
                    type="button"
                    class="btn-ghost"
                    onclick={() => {
                      mentorModel = pm.model_id;
                      mentorBaseUrl = pm.base_url;
                    }}
                  >
                    {pm.label}
                  </button>
                {/each}
              </div>
              <div class="form-grid">
                <label>
                  <span>自定义师尊模型名称（留空则自动选择）</span>
                  <input
                    type="text"
                    bind:value={mentorModel}
                    placeholder="例如：Qwen4-35B-A3B / qwen2.5:14b / deepseek-r1:14b"
                  />
                </label>
                <label>
                  <span>本地模型端点（仅本机回环地址，留空自动探测）</span>
                  <input
                    type="text"
                    bind:value={mentorBaseUrl}
                    placeholder="例如：http://127.0.0.1:1234 或 http://127.0.0.1:11434"
                  />
                </label>
              </div>
              <div class="actions-row">
                <button type="button" class="btn-astral" onclick={() => submitProfile(false)} disabled={busy}>
                  保存为默认师尊模型
                </button>
              </div>
            </div>
            <label>
              <span>告诉我你此刻想推进的愿望、兴趣或技能</span>
              <textarea
                rows="3"
                bind:value={mentorWish}
                placeholder="例如：我想学 Python 编程写出日常小工具 / 我喜欢摄影想拍出有故事感的光影 / 我想建立适合自己的体能节律"
              ></textarea>
            </label>
            <button type="button" class="btn-gold" onclick={submitMentorPlan} disabled={busy || !mentorWish.trim()}>
              {busy ? "师尊推演中…" : "请师尊拆解目标并生成今日天命"}
            </button>
            {#if mentorPlannerMeta}
              <p class="muted small">
                最近推演引擎：{mentorPlannerMeta.mode === "local_llm"
                  ? `本地模型 ${mentorPlannerMeta.model_id || "Qwen4 ROCm"}`
                  : `确定性规则引擎兜底（${mentorPlannerMeta.fallback_reason || "本地模型未启动"}）`}
              </p>
            {/if}

            <div class="provenance-drawer">
              <strong>向师尊问道解惑（直连已确认记忆与当前自定义模型）</strong>
              <div class="btn-row">
                {#each QUICK_MENTOR_QUESTIONS as q}
                  <button type="button" class="btn-ghost" onclick={() => submitMentorAsk(q)} disabled={busy}>
                    {q}
                  </button>
                {/each}
              </div>
              <div class="form-grid">
                <label class="full">
                  <span>自定义提问</span>
                  <input type="text" bind:value={mentorQuestion} placeholder="输入你的修行困惑、取舍难题或节律问题" />
                </label>
              </div>
              <div class="actions-row">
                <button type="button" class="btn-astral" onclick={() => submitMentorAsk()} disabled={busy || !mentorQuestion.trim()}>
                  请师尊解惑
                </button>
              </div>
              {#if mentorAskAnswer}
                <div class="mentor-quote">{mentorAskAnswer}</div>
              {/if}
              {#if snapshot?.mentor_messages?.length}
                <h4>近期问道记录（持久化多轮上下文 · 最近 {snapshot.mentor_messages.length} 条）</h4>
                {#each snapshot.mentor_messages.slice(-6) as mm (mm.msg_id)}
                  <div class="mem-row">
                    <span>
                      <strong>{mm.role === "mentor" ? "师尊" : "弟子"}：</strong>{mm.content}
                    </span>
                    {#if mm.role === "mentor"}
                      <button
                        type="button"
                        class="btn-ghost"
                        onclick={() => planForWishDirect(mm.content.slice(0, 60), false)}
                        disabled={busy}
                      >
                        拆入今日天命
                      </button>
                    {/if}
                  </div>
                {/each}
              {/if}
            </div>

            <div class="provenance-drawer">
              <strong>心魔试炼 · 温和识别阻力（零羞辱 · 不扣修为 · 拆5分钟微步）</strong>
              <div class="btn-row">
                {#each HEART_DEMON_PRESETS as card (card.key)}
                  <button
                    type="button"
                    class="btn-ghost"
                    onclick={() => runHeartDemonTrial(card.key, false)}
                    disabled={busy}
                  >
                    {card.label}
                  </button>
                {/each}
                <button
                  type="button"
                  class="btn-astral"
                  onclick={() => runHeartDemonTrial("low_energy", true)}
                  disabled={busy}
                >
                  今日安心休整（不扣修为）
                </button>
              </div>
              {#if heartDemonReply}
                <div class="mentor-quote">{heartDemonReply}</div>
              {/if}
              {#if heartDemonNotice}
                <p class="muted small">{heartDemonNotice}</p>
              {/if}
            </div>
          </div>
        </article>

        <article class="card">
          <h3>手动创建修炼目标</h3>
          <div class="form-stack">
            <label>
              <span>目标名称</span>
              <input type="text" bind:value={newGoalTitle} placeholder="例如：7 天完成 3 个 Python 实用脚本" />
            </label>
            <label>
              <span>目标说明</span>
              <input type="text" bind:value={newGoalDesc} placeholder="明确完成后能拿出什么可验证成果" />
            </label>
            <div class="form-grid">
              <label>
                <span>关联维度</span>
                <select bind:value={newGoalDim}>
                  {#each snapshot?.dimensions_meta ?? [] as d}
                    <option value={d.key}>{d.name}（{d.theme}）</option>
                  {/each}
                </select>
              </label>
              <label>
                <span>所属大道</span>
                <select bind:value={newGoalPath}>
                  {#each snapshot?.dao_paths ?? [] as dp}
                    <option value={dp.key}>{dp.name}</option>
                  {/each}
                </select>
              </label>
            </div>
            <button type="button" class="btn-astral" onclick={submitNewGoal} disabled={busy || !newGoalTitle.trim()}>
              创建目标
            </button>
          </div>
        </article>
      </div>

      <article class="card">
        <h3>当前道场目标（{goals.length}）</h3>
        {#if goals.length === 0}
          <p class="muted">尚未建立目标。</p>
        {:else}
          <div class="goal-list">
            {#each goals as g (g.goal_id)}
              <div class="goal-row">
                <div>
                  <strong>{g.title}</strong>
                  <span class="badge is-dim">{g.dimension}</span>
                  <span class="badge">{g.status}</span>
                  <p class="muted small">{g.description || g.mentor_notes}</p>
                </div>
                <div class="btn-row">
                  {#if g.status === "active"}
                    <button
                      type="button"
                      class="btn-gold"
                      onclick={() => planForWishDirect(g.title, false)}
                      disabled={busy}
                    >
                      拆今日行动
                    </button>
                    <button
                      type="button"
                      class="btn-astral"
                      onclick={() => completeGoalMilestone(g)}
                      disabled={busy}
                    >
                      渡劫达成（+35）
                    </button>
                    <button
                      type="button"
                      class="btn-ghost"
                      onclick={() =>
                        runAction("/api/v1/immortal/goals", { profile_id: profile.profile_id, goal_id: g.goal_id, status: "paused" }, "目标已暂停")}
                    >
                      暂停
                    </button>
                  {:else}
                    <button
                      type="button"
                      class="btn-astral"
                      onclick={() =>
                        runAction("/api/v1/immortal/goals", { profile_id: profile.profile_id, goal_id: g.goal_id, status: "active" }, "目标已恢复")}
                    >
                      恢复
                    </button>
                  {/if}
                </div>
              </div>
            {/each}
          </div>
        {/if}
      </article>
    {/if}

    {#if activeTab === "timeline"}
      {#if weekly}
        <article class="card weekly-card">
          <h3>近 7 日成长周报</h3>
          <div class="kpi-row">
            <div><span class="kpi-val">+{weekly.weekly_score_delta}</span><span class="kpi-lbl">本周核验成长</span></div>
            <div><span class="kpi-val">{weekly.completed_count}</span><span class="kpi-lbl">完成真实行动</span></div>
            <div><span class="kpi-val">{weekly.active_goals_count}</span><span class="kpi-lbl">推进中目标</span></div>
            <div><span class="kpi-val">{weekly.rest_or_decline_count}</span><span class="kpi-lbl">休整/调整（不扣分）</span></div>
          </div>
          <p class="muted">{weekly.next_breakthrough}</p>
          <div class="actions-row">
            <button type="button" class="btn-gold" onclick={requestMentorReview} disabled={busy}>
              请 AI 师尊复盘本周修行并给出破境建议
            </button>
          </div>
          {#if mentorReview}
            <div class="provenance-drawer">
              <p><strong>{mentorReview.summary}</strong></p>
              <ul class="small">
                {#each mentorReview.findings as f}<li>{f}</li>{/each}
              </ul>
              <div class="actions-row">
                <button
                  type="button"
                  class="btn-astral"
                  onclick={() => planForWishDirect(mentorReview?.recommended_breakthrough_wish ?? "", false)}
                  disabled={busy}
                >
                  按师尊建议破境（补强：{mentorReview.weakest_dimension_name}）
                </button>
              </div>
            </div>
          {/if}
        </article>
      {/if}

      <article class="card">
        <div class="section-head">
          <h3>渡劫成就卡与可核验成长报告</h3>
          <div class="btn-row">
            <button type="button" class="btn-gold" onclick={generateGrowthReport} disabled={busy}>
              生成渡劫成就卡
            </button>
            {#if growthReport}
              <button type="button" class="btn-astral" onclick={downloadGrowthReportMarkdown}>
                下载 Markdown 报告
              </button>
            {/if}
          </div>
        </div>
        {#if growthReport}
          <div class="provenance-drawer">
            <div class="tl-head">
              <span class="pill-gold">{growthReport.card.realm_title}</span>
              <strong>{growthReport.card.nickname} · 真实核验总修为 {growthReport.card.total_score}</strong>
              <span class="badge is-jade">近7日 +{growthReport.card.weekly_score_delta}</span>
            </div>
            <div class="btn-row">
              {#each growthReport.card.dimensions as d}
                <span class="badge is-dim">{d.name}: {d.score}</span>
              {/each}
            </div>
            <p class="muted small">
              已核验成果：{growthReport.card.verified_events_count} 笔 · 进行中目标：{growthReport.card.active_goals_count} 项 ·
              未核验候选（0分）：{growthReport.card.unverified_candidates_count} · 模拟隔离（0分）：{growthReport.card.simulation_events_count}
            </p>
            <p class="muted small">
              报告路径：<code>{growthReport.report_path}</code> · SHA-256：<code>{growthReport.report_sha256.slice(0, 16)}</code>
            </p>
          </div>
        {:else}
          <p class="muted small">
            基于本地 SQLite 成长账本实时重算，生成可归档的渡劫成就卡与 Markdown 报告（严格区分真实成果与候选/模拟）。
          </p>
        {/if}
      </article>

      <article class="card">
        <div class="section-head">
          <h3>成长事件账本时间线（追加式 · 幂等 · 可追溯证据）</h3>
          <div class="btn-row">
            <button type="button" class="btn-astral" onclick={scanLocalGitEvidence} disabled={busy}>
              扫描本地 Git 提交实证
            </button>
            <button type="button" class="btn-ghost" onclick={() => scanLocalArtifactEvidence("docs")} disabled={busy}>
              扫描 docs 作品文件
            </button>
            <button type="button" class="btn-ghost" onclick={() => scanLocalArtifactEvidence("src")} disabled={busy}>
              扫描 src 代码产物
            </button>
          </div>
        </div>
        {#if timeline.length === 0}
          <p class="muted">暂无成长事件记录。</p>
        {:else}
          <div class="timeline-list">
            {#each timeline as ev (ev.event_id)}
              <div class={`timeline-item ${ev.revoked_at ? "is-revoked" : ""}`}>
                <div class="tl-head">
                  <span class="badge">{ev.event_type}</span>
                  <span class="badge is-dim">{ev.dimension}</span>
                  <span class="badge">{ev.verification_status}</span>
                  <strong>{ev.score_delta > 0 ? `+${ev.score_delta}` : "0"}</strong>
                  <span class="muted small">{ev.created_at.slice(0, 19).replace("T", " ")}</span>
                </div>
                <p>{ev.reason || ev.source_ref}</p>
                <div class="muted small">
                  证据：{ev.evidence_ref || "无"} · 来源：{ev.source_ref} · 规则：{ev.rule_version} · 幂等键：<code>{ev.idempotency_key}</code>
                </div>
                {#if !ev.revoked_at && ev.verification_status === "candidate_unverified"}
                  <div class="btn-row">
                    <button
                      type="button"
                      class="btn-gold"
                      onclick={() => confirmEvidenceCandidate(ev.event_id)}
                      disabled={busy}
                    >
                      确认本人实证并入账（+20 external_verified）
                    </button>
                  </div>
                {/if}
                {#if !ev.revoked_at && ev.score_delta > 0}
                  <div class="btn-row">
                    <button
                      type="button"
                      class="btn-astral"
                      onclick={() => distillEventToPhilosophy(ev.event_id, ev.reason || ev.source_ref)}
                      disabled={busy}
                    >
                      沉淀为道韵经验（PhilosophyStore）
                    </button>
                    <button type="button" class="btn-ghost" onclick={() => revokeEvent(ev.event_id)} disabled={busy}>
                      撤销此笔错误积分
                    </button>
                  </div>
                {/if}
              </div>
            {/each}
          </div>
        {/if}
      </article>

      <article class="card">
        <h3>PhilosophyStore 已授权沉淀经验（{snapshot?.philosophy_experiences?.length ?? 0}）</h3>
        {#if !snapshot?.philosophy_experiences?.length}
          <p class="muted">暂无沉淀经验。完成行动时填写心得并勾选授权，即可写入 PhilosophyStore。</p>
        {:else}
          <ul class="phil-list">
            {#each snapshot.philosophy_experiences as exp}
              <li>
                <strong>[{exp.kind}]</strong> {exp.summary}
                <span class="muted small">（来源：{exp.source_ref}）</span>
              </li>
            {/each}
          </ul>
        {/if}
      </article>
    {/if}

    {#if activeTab === "avatars"}
      <article class="card">
        <h3>数字分身真实状态矩阵（直连 AgentRegistry + AdapterHub）</h3>
        <p class="muted">{avatarsReport?.honesty_note}</p>
        <div class="kpi-row">
          <div><span class="kpi-val">{avatarsReport?.registered_count ?? 0}</span><span class="kpi-lbl">已登记分身</span></div>
          <div><span class="kpi-val">{avatarsReport?.executable_count ?? 0}</span><span class="kpi-lbl">当前真实可执行</span></div>
          <div><span class="kpi-val">{avatarsReport?.adapters.length ?? 0}</span><span class="kpi-lbl">宿主 Adapter 探针</span></div>
        </div>

        {#if !avatarsReport?.avatars.length}
          <p class="muted">当前 AgentRegistry 中暂无已登记分身（系统不会伪造在线分身）。</p>
        {:else}
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>分身</th>
                  <th>已登记</th>
                  <th>已配置能力</th>
                  <th>执行器已绑定</th>
                  <th>Provider 可用</th>
                  <th>当前可执行</th>
                  <th>成功 / 失败</th>
                </tr>
              </thead>
              <tbody>
                {#each avatarsReport.avatars as av (av.agent_id)}
                  <tr>
                    <td><strong>{av.display_name}</strong><br /><small class="muted">{av.agent_id}</small></td>
                    <td>{av.registered ? "是" : "否"}</td>
                    <td>{av.capabilities_configured ? av.capabilities.join(", ") : "无"}</td>
                    <td>{av.executor_bound ? av.matched_adapters.join(", ") : "未绑定"}</td>
                    <td>{av.provider_available ? "可用" : av.provider_states.join(", ")}</td>
                    <td>
                      <span class={`badge ${av.executable_now ? "is-jade" : "is-amber"}`}>
                        {av.status_label}
                      </span>
                    </td>
                    <td>{av.recent_success_count} / {av.recent_failure_count}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}

        <h4>宿主 Adapter 真实探测</h4>
        <div class="adapter-grid">
          {#each avatarsReport?.adapters ?? [] as ad}
            <div class="adapter-tile">
              <div class="dim-top">
                <strong>{ad.adapter}</strong>
                <span class={`badge ${ad.executable_now ? "is-jade" : "is-dim"}`}>{ad.state}</span>
              </div>
              <div class="muted small">{ad.framework} · 风险：{ad.risk}</div>
              <div class="muted small">{ad.detail}</div>
            </div>
          {/each}
        </div>
      </article>
    {/if}

    {#if activeTab === "ecosystem"}
      <article class="card">
        <h3>天道模拟器 · 多路径情景推演（仅推演参考，计 0 正式成长值）</h3>
        <p class="muted small">
          比较保守 / 基准 / 冲刺三种投入路径的时间成本、风险与未知项；不预测命运，不承诺健康或收入结果。
        </p>
        <div class="btn-row">
          {#each QUICK_STARTS as qs}
            <button
              type="button"
              class="btn-ghost"
              onclick={() => {
                simWish = qs.wish;
                void runSimulator();
              }}
              disabled={busy}
            >
              推演：{qs.label}
            </button>
          {/each}
        </div>
        <div class="form-grid">
          <label class="full">
            <span>想要推演的目标或愿望</span>
            <input type="text" bind:value={simWish} placeholder="例如：4 周内做出一个开源效率工具并发布" />
          </label>
          <label>
            <span>每周预计投入（小时）</span>
            <input type="number" min="1" max="60" bind:value={simHours} />
          </label>
          <label>
            <span>推演周期（周）</span>
            <input type="number" min="1" max="52" bind:value={simWeeks} />
          </label>
        </div>
        <div class="actions-row">
          <button type="button" class="btn-gold" onclick={runSimulator} disabled={busy || !simWish.trim()}>
            启动天道推演（ai_simulation）
          </button>
        </div>
        {#if simResult}
          <p class="muted small">{simResult.disclaimer}</p>
          <div class="adapter-grid">
            {#each simResult.scenarios as sc (sc.key)}
              <div class="adapter-tile">
                <div class="dim-top">
                  <strong>{sc.label}</strong>
                  <span class="badge is-dim">难度：{sc.difficulty}</span>
                </div>
                <div class="muted small">每周 {sc.weekly_hours}h · 共约 {sc.total_hours}h</div>
                <ul class="small">
                  {#each sc.expected_milestones as m}<li>{m}</li>{/each}
                </ul>
                <div class="muted small">风险：{sc.risks.join("；")}</div>
              </div>
            {/each}
          </div>
          <div class="provenance-drawer">
            <strong>低成本现实校验步：</strong>{simResult.low_cost_validation_step}
            <div class="actions-row">
              <button
                type="button"
                class="btn-astral"
                onclick={() => {
                  mentorWish = simResult?.wish ?? "";
                  activeTab = "mentor";
                }}
              >
                交给 AI 师尊拆入今日天命
              </button>
            </div>
          </div>
        {/if}
      </article>

      <div class="two-col">
        <article class="card">
          <h3>藏经阁（对接 ResearchKnowledgeStore）</h3>
          <div class="btn-row">
            <button type="button" class="btn-gold" onclick={quickCaptureLatestKnowledge} disabled={busy}>
              收录成长记录
            </button>
          </div>
          <div class="form-stack">
            <label>
              <span>知识卡标题</span>
              <input type="text" bind:value={knowTitle} placeholder="例如：Python pathlib 跨平台文件处理要点" />
            </label>
            <label>
              <span>节点类型</span>
              <select bind:value={knowType}>
                <option value="idea">idea（灵感/方法卡）</option>
                <option value="claim">claim（待核验论断，默认 proposed）</option>
                <option value="source">source（外部资料索引）</option>
              </select>
            </label>
            <label>
              <span>摘要</span>
              <input type="text" bind:value={knowSummary} placeholder="提炼核心结论，不复制整段原文" />
            </label>
            <label>
              <span>证据/来源引用</span>
              <input type="text" bind:value={knowEvidence} placeholder="文件路径、事件 ID 或实测记录" />
            </label>
            <button type="button" class="btn-astral" onclick={submitKnowledgeNode} disabled={busy || !knowTitle.trim()}>
              收录至藏经阁
            </button>
          </div>
          <h4>已收录知识节点（{ecosystem?.knowledge_nodes.length ?? 0}）</h4>
          {#each ecosystem?.knowledge_nodes ?? [] as kn (kn.id)}
            <div class="mem-row">
              <span><strong>[{kn.node_type}/{kn.status}]</strong> {kn.title} — <small class="muted">{kn.summary}</small></span>
            </div>
          {/each}
        </article>

        <article class="card">
          <h3>功法进化（对接 ImprovementStore）</h3>
          <p class="muted small">提案者与 AI 均不可自批升级功法，所有提案保持 proposed 等待人工评审与对照验证。</p>
          <div class="btn-row">
            {#each QUICK_IMPROVEMENTS as qi}
              <button type="button" class="btn-ghost" onclick={() => quickSubmitImprovement(qi)} disabled={busy}>
                提案：{qi.label}
              </button>
            {/each}
          </div>
          <div class="form-stack">
            <label>
              <span>改良提案标题</span>
              <input type="text" bind:value={impTitle} placeholder="例如：把每日编程练习拆成 15 分钟微步" />
            </label>
            <label>
              <span>当前阻碍 / 问题</span>
              <input type="text" bind:value={impProblem} placeholder="例如：45 分钟任务启动阻力太大，经常延期" />
            </label>
            <label>
              <span>改进假设</span>
              <input type="text" bind:value={impHypothesis} placeholder="例如：缩小起步粒度后，7 日完成率可明显提升" />
            </label>
            <button
              type="button"
              class="btn-astral"
              onclick={submitImprovementProposal}
              disabled={busy || !impTitle.trim() || !impProblem.trim() || !impHypothesis.trim()}
            >
              提交功法改良提案
            </button>
          </div>
          <h4>功法提案记录（{ecosystem?.improvement_proposals.length ?? 0}）</h4>
          {#each ecosystem?.improvement_proposals ?? [] as pr (pr.id)}
            <div class="mem-row">
              <span><strong>[{pr.status}]</strong> {pr.title} — <small class="muted">{pr.hypothesis}</small></span>
            </div>
          {/each}
        </article>
      </div>

      <article class="card">
        <h3>财富道 · MoneyEngine 真实商业成果桥</h3>
        <p class="muted small">{ecosystem?.money_bridge.honesty_note}</p>
        <p class="small">
          真实订单（real）：<strong>{ecosystem?.money_bridge.real_orders_count ?? 0}</strong> ·
          已隔离模拟订单（simulation）：<strong>{ecosystem?.money_bridge.simulation_orders_isolated_count ?? 0}</strong>
        </p>
        {#if !(ecosystem?.money_bridge.real_orders.length)}
          <p class="muted small">当前 MoneyEngine 尚无 real 订单记录。</p>
        {:else}
          {#each ecosystem.money_bridge.real_orders as ord (ord.order_id)}
            <div class="mem-row">
              <span>
                <strong>{ord.title}</strong>（状态：{ord.status} · 来源：{ord.data_origin}）
              </span>
              {#if ord.qualifies_for_milestone}
                <button type="button" class="btn-gold" onclick={() => syncMoneyMilestone(ord.order_id)} disabled={busy}>
                  同步至财富道里程碑（+35）
                </button>
              {:else}
                <span class="badge is-dim">未交付验收（不可入账）</span>
              {/if}
            </div>
          {/each}
        {/if}
      </article>

      <article class="card">
        <h3>渡劫成长纪录片 · Video Factory 桥接（直出纪录片）</h3>
        <p class="muted small">
          基于已核验成长账本自动生成带 SHA-256 校验的分镜包；派发 Video Factory 渲染仍需人工审批，绝不以分镜冒充成片。
        </p>
        <div class="btn-row">
          <button type="button" class="btn-astral" onclick={() => triggerChronicle(false)} disabled={busy}>
            生成分镜脚本
          </button>
          <button type="button" class="btn-gold" onclick={() => triggerChronicle(true)} disabled={busy}>
            派发纪录片工单
          </button>
        </div>
        {#if chronicleResult}
          <div class="provenance-drawer">
            <strong>{chronicleResult.topic}</strong> · 分镜数：{chronicleResult.scenes_count}<br />
            <small class="muted">
              路径：<code>{chronicleResult.storyboard_path}</code> · SHA-256：<code>{chronicleResult.storyboard_sha256.slice(0, 16)}</code>
              {#if chronicleResult.video_ticket}
                · Video Ticket：<code>{chronicleResult.video_ticket.ticket_id.slice(0, 12)}</code>（{chronicleResult.video_ticket.status}）
              {/if}
            </small>
            {#if chronicleResult.video_ticket}
              <div class="actions-row">
                {#if chronicleResult.video_ticket.requires_approval}
                  <button type="button" class="btn-gold" onclick={approveChronicleTicket} disabled={busy}>
                    审批放行工单
                  </button>
                {:else if chronicleResult.video_ticket.status === "queued"}
                  <button type="button" class="btn-gold" onclick={executeChronicleHandoff} disabled={busy}>
                    执行 Video Factory 渲染交接与成片核验
                  </button>
                {/if}
                <a
                  class="btn-astral"
                  href={`/video-factory.html?immortal_topic=${encodeURIComponent(chronicleResult.topic)}&immortal_storyboard=${encodeURIComponent(chronicleResult.storyboard_path)}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  打开 Video Factory 自动载入分镜
                </a>
              </div>
              <p class="muted small">{chronicleResult.honesty_note}</p>
            {/if}
          </div>
        {/if}
      </article>

      <article class="card">
        <h3>兴趣宗门 7 日挑战与功法模板阁（本地离线版 · 隐私脱敏 · 不可信输入安全审计）</h3>
        <p class="muted small">
          当前为本机单用户离线宗门与功法模板阁：加入挑战会写入真实道场目标与今日天命，不虚构在线人数或排行榜。
        </p>
        <div class="btn-row">
          {#each snapshot?.sect_catalog?.length ? snapshot.sect_catalog : FALLBACK_SECTS as s (s.sect_id)}
            <button
              type="button"
              class="btn-ghost"
              title={s.tagline}
              onclick={() => joinSectChallenge(s.sect_id, s.name)}
              disabled={busy}
            >
              加入 {s.name}
            </button>
          {/each}
        </div>

        <div class="provenance-drawer">
          <div class="section-head">
            <strong>可复用功法模板包（默认隐私脱敏 · 严格安全审计）</strong>
            <div class="btn-row">
              <button type="button" class="btn-gold" onclick={exportMethodPack} disabled={busy}>
                导出脱敏功法
              </button>
              {#if exportedPackJson}
                <button type="button" class="btn-astral" onclick={downloadMethodPackJson}>
                  下载 JSON 模板包
                </button>
              {/if}
            </div>
          </div>
          {#if exportedPackMeta}
            <p class="muted small">
              已导出 {exportedPackMeta.goals_exported} 个目标 · 路径：<code>{exportedPackMeta.pack_path}</code> ·
              SHA-256：<code>{exportedPackMeta.sha256.slice(0, 16)}</code> · {exportedPackMeta.privacy_note}
            </p>
          {/if}
          <div class="form-stack">
            <label>
              <span>审计并导入外部功法模板包 JSON（所有导入内容按不可信输入检查脚本/注入特征）</span>
              <textarea
                rows="4"
                bind:value={importPackText}
                placeholder="粘贴或先点击上方导出预览功法模板包 JSON…"
              ></textarea>
            </label>
          </div>
          <div class="actions-row">
            <button
              type="button"
              class="btn-astral"
              onclick={importAuditedMethodPack}
              disabled={busy || !importPackText.trim()}
            >
              安全审计并导入道场
            </button>
          </div>
          {#if importAuditFindings.length}
            <ul class="phil-list">
              {#each importAuditFindings as f}
                <li class="muted small">拦截原因：{f}</li>
              {/each}
            </ul>
          {/if}
        </div>
      </article>

      <article class="card">
        <div class="section-head">
          <h3>开宗立派与招收弟子（需达「筑基凝元」真实修为 ≥ 120 解锁）</h3>
          {#if snapshot?.sect_founding_status}
            <span class={`badge ${snapshot.sect_founding_status.eligible ? "is-jade" : "is-amber"}`}>
              {snapshot.sect_founding_status.eligible
                ? `已解锁 · 单宗弟子上限 ${snapshot.sect_founding_status.max_disciples} 人`
                : `未解锁 · 还差 ${snapshot.sect_founding_status.points_needed} 点修为`}
            </span>
          {/if}
        </div>
        <p class="muted small">
          {snapshot?.sect_founding_status?.honesty_note ?? "达到筑基凝元（真实核验修为 ≥ 120）后可自创专属宗门、生成线下拜师令、登记亲传道友或编入护法分身。"}
        </p>

        <div class="btn-row">
          {#each CUSTOM_SECT_PRESETS as p (p.name)}
            <button type="button" class="btn-ghost" onclick={() => applyCustomSectPreset(p)} disabled={busy}>
              填入：{p.name}
            </button>
          {/each}
        </div>

        <div class="form-grid">
          <label>
            <span>自创宗门名号</span>
            <input type="text" bind:value={customSectName} placeholder="例如：百草炼丹阁、青云垂钓宗" />
          </label>
          <label>
            <span>所属大道</span>
            <select bind:value={customSectPath}>
              {#each snapshot?.dao_paths ?? [] as dp}
                <option value={dp.key}>{dp.name}</option>
              {/each}
            </select>
          </label>
          <label class="full">
            <span>宗门宗旨 / 门规</span>
            <input type="text" bind:value={customSectCreed} placeholder="写下宗门共修方向与门风（默认不设惩罚焦虑）" />
          </label>
        </div>
        <div class="actions-row">
          <button
            type="button"
            class="btn-gold"
            onclick={foundCustomSect}
            disabled={busy || !customSectName.trim() || !snapshot?.sect_founding_status?.eligible}
          >
            {snapshot?.sect_founding_status?.eligible
              ? "开宗立派（生成拜师令）"
              : `修为达 120 解锁（当前 ${snapshot?.sect_founding_status?.current_score ?? 0}）`}
          </button>
        </div>

        {#if snapshot?.custom_sects?.length}
          <div class="goal-list">
            {#each snapshot.custom_sects as cs (cs.sect_id)}
              <div class="provenance-drawer">
                <div class="section-head">
                  <div>
                    <strong>{cs.name}</strong>
                    <span class="badge is-dim">{cs.dao_path}</span>
                    <span class="badge is-jade">拜师令：{cs.invite_code}</span>
                    <span class="muted small">
                      弟子 {cs.disciples.length} / {snapshot?.sect_founding_status?.max_disciples ?? 3}
                    </span>
                  </div>
                  <button type="button" class="btn-ghost" onclick={() => copyInviteCode(cs.invite_code, cs.name)}>
                    复制拜师令
                  </button>
                </div>
                <p class="muted small">门规：{cs.creed}</p>

                <div class="btn-row">
                  <button
                    type="button"
                    class="btn-ghost"
                    onclick={() => recruitDisciple(cs.sect_id, "同修道友", "invited_peer", "内门弟子")}
                    disabled={busy}
                  >
                    + 登记受邀道友
                  </button>
                  <button
                    type="button"
                    class="btn-ghost"
                    onclick={() => recruitDisciple(cs.sect_id, "天机护法分身", "ai_avatar", "护法分身")}
                    disabled={busy}
                  >
                    + 编入护法数字分身
                  </button>
                </div>
                <div class="form-grid">
                  <label>
                    <span>招收弟子道号</span>
                    <input type="text" bind:value={discipleName} placeholder="输入线下伙伴/弟子道号" />
                  </label>
                  <label>
                    <span>身份类型</span>
                    <select bind:value={discipleKind}>
                      <option value="local_member">亲传/同机弟子</option>
                      <option value="invited_peer">凭拜师令受邀道友</option>
                      <option value="ai_avatar">护法数字分身</option>
                    </select>
                  </label>
                </div>
                <div class="actions-row">
                  <button
                    type="button"
                    class="btn-astral"
                    onclick={() => recruitDisciple(cs.sect_id)}
                    disabled={busy || !discipleName.trim()}
                  >
                    招收入宗
                  </button>
                </div>

                {#if cs.disciples.length}
                  <h4>宗门弟子名册（{cs.disciples.length}）</h4>
                  {#each cs.disciples as d (d.disciple_id)}
                    <div class="mem-row">
                      <span>
                        <strong>{d.disciple_name}</strong> · <span class="badge">{d.role_title}</span>
                        · <span class="muted small">{d.disciple_kind === "ai_avatar" ? "护法分身" : d.disciple_kind === "invited_peer" ? "受邀道友" : "亲传弟子"}</span>
                      </span>
                      <button type="button" class="btn-ghost" onclick={() => dismissDisciple(d.disciple_id)} disabled={busy}>
                        请离
                      </button>
                    </div>
                  {/each}
                {/if}
              </div>
            {/each}
          </div>
        {/if}
      </article>
    {/if}

    {#if activeTab === "vault"}
      <div class="two-col">
        <article class="card">
          <h3>洞府资料与灵根确认</h3>
          <div class="form-stack">
            <label>
              <span>道号</span>
              <input type="text" bind:value={obNickname} />
            </label>
            <label>
              <span>修仙角色形象</span>
              <select bind:value={obAvatarStyle}>
                {#each AVATAR_STYLES as av}
                  <option value={av.key}>{av.label}</option>
                {/each}
              </select>
            </label>
            <label>
              <span>AI 师尊人格</span>
              <select bind:value={obMentor}>
                {#each snapshot?.mentor_personas ?? [] as persona}
                  <option value={persona.key}>{persona.name} — {persona.title}</option>
                {/each}
              </select>
            </label>
            <div class="form-grid">
              <label>
                <span>主灵根（五行叙事）</span>
                <select bind:value={rootPrimary}>
                  {#each ["金", "木", "水", "火", "土"] as el}<option value={el}>{el}</option>{/each}
                </select>
              </label>
              <label>
                <span>辅灵根</span>
                <select bind:value={rootSecondary}>
                  {#each ["金", "木", "水", "火", "土"] as el}<option value={el}>{el}</option>{/each}
                </select>
              </label>
            </div>
            <label>
              <span>道心愿景</span>
              <input type="text" bind:value={obVision} />
            </label>
            <button type="button" class="btn-gold" onclick={() => submitProfile(true)} disabled={busy}>
              保存资料并确认我的灵根
            </button>
          </div>
        </article>

        <article class="card">
          <h3>双轨记忆治理（User Track 严格隔离）</h3>
          <h4>待用户确认的 AI 推断候选（{snapshot?.memory_candidates?.filter((c) => c.status === "pending").length ?? 0}）</h4>
          {#if !(snapshot?.memory_candidates?.filter((c) => c.status === "pending").length)}
            <p class="muted small">暂无待确认候选。</p>
          {:else}
            {#each snapshot.memory_candidates.filter((c) => c.status === "pending") as cand}
              <div class="mem-row">
                <span>{cand.content}</span>
                <button type="button" class="btn-astral" onclick={() => confirmMemoryCandidate(cand.id)} disabled={busy}>
                  确认写入 User Track
                </button>
              </div>
            {/each}
          {/if}

          <h4>已确认 User Track 记忆（{snapshot?.user_memories?.length ?? 0}）</h4>
          {#if !snapshot?.user_memories?.length}
            <p class="muted small">暂无已确认个人记忆。</p>
          {:else}
            {#each snapshot.user_memories as m}
              <div class="mem-row">
                <span>{m.content}</span>
                <button type="button" class="btn-ghost" onclick={() => retractMemory(m.id)} disabled={busy}>
                  撤回删除
                </button>
              </div>
            {/each}
          {/if}
        </article>
      </div>

      <article class="card">
        <h3>个人数据清单、导出与停用/删除</h3>
        <div class="btn-row">
          <button type="button" class="btn-astral" onclick={downloadExport} disabled={busy}>
            导出完整个人数据 JSON（含档案/目标/事件/记忆/经验/审计）
          </button>
        </div>

        {#if snapshot?.data_inventory}
          <div class="inv-list">
            {#each snapshot.data_inventory.stores as st}
              <div class="inv-row">
                <strong>{st.store}</strong>
                <div class="muted small">删除语义：{st.hard_delete_semantics}</div>
              </div>
            {/each}
          </div>
        {/if}

        <div class="provenance-drawer">
          <strong>本地日历 (.ics) 与活动记录 (.csv) 授权导入（最小范围 · 展示最后同步时间 · 随时撤权）</strong>
          <p class="muted small">
            所有导入记录仅生成未核验候选（0 分），绝不作健康/医学诊断，也绝不自动加分。
          </p>
          <div class="btn-row">
            <button
              type="button"
              class="btn-ghost"
              onclick={() => importLocalConnector("local_ics_calendar", SAMPLE_ICS)}
              disabled={busy}
            >
              导入日历片段
            </button>
            <button
              type="button"
              class="btn-ghost"
              onclick={() => importLocalConnector("local_activity_csv", SAMPLE_CSV)}
              disabled={busy}
            >
              导入活动记录
            </button>
            <input type="file" accept=".ics,.csv,.txt" onchange={handleConnectorFileUpload} />
          </div>
          {#if connectorRawText}
            <div class="form-stack">
              <label>
                <span>待导入内容预览（{connectorType === "local_ics_calendar" ? "iCalendar .ics" : "活动日志 .csv"}）</span>
                <textarea rows="3" bind:value={connectorRawText}></textarea>
              </label>
              <label class="checkbox-row">
                <input type="checkbox" bind:checked={connectorConsent} />
                <span>我明确授权以只读最小范围解析此本地文件，仅生成待确认候选</span>
              </label>
              <button
                type="button"
                class="btn-astral"
                onclick={() => importLocalConnector()}
                disabled={busy || !connectorConsent}
              >
                授权导入为候选实证
              </button>
            </div>
          {/if}
          {#if snapshot?.connectors?.length}
            <h4>已授权本地数据源记录（{snapshot.connectors.length}）</h4>
            {#each snapshot.connectors as cn (cn.connector_id)}
              <div class="mem-row">
                <span>
                  <strong>{cn.connector_type === "local_ics_calendar" ? "本地日历 (.ics)" : "本地活动日志 (.csv)"}</strong>
                  · 范围：<code>{cn.scope}</code> · 状态：
                  <span class={`badge ${cn.consent_status === "granted" ? "is-jade" : "is-amber"}`}>{cn.consent_status}</span>
                  · 累计导入 {cn.imported_count} 条 · 最后同步：{cn.last_synced_at.slice(0, 19).replace("T", " ")}
                </span>
                {#if cn.consent_status === "granted"}
                  <button
                    type="button"
                    class="btn-ghost"
                    onclick={() => revokeLocalConnector(cn.connector_id)}
                    disabled={busy}
                  >
                    撤销授权
                  </button>
                {/if}
              </div>
            {/each}
          {/if}
        </div>

        <div class="danger-box">
          <h4>停用或彻底删除个人档案</h4>
          <div class="form-grid">
            <label>
              <span>操作模式</span>
              <select bind:value={deleteMode}>
                <option value="deactivate">停用档案（保留历史数据）</option>
                <option value="hard_delete">级联删除档案与关联记录</option>
              </select>
            </label>
            <label>
              <span>
                请输入确认短语：
                <code>
                  {deleteMode === "hard_delete"
                    ? snapshot?.confirmation_phrases.hard_delete
                    : snapshot?.confirmation_phrases.deactivate}
                </code>
              </span>
              <input type="text" bind:value={deleteConfirmText} placeholder="严格输入上方确认短语" />
            </label>
          </div>
          <button type="button" class="btn-danger" onclick={submitDeleteProfile} disabled={busy || !deleteConfirmText.trim()}>
            执行{deleteMode === "hard_delete" ? "彻底删除" : "停用"}
          </button>
        </div>
      </article>
    {/if}
  {/if}
</section>

<style>
  .immortal-shell {
    display: flex;
    flex-direction: column;
    gap: 1rem;
    color: var(--ivory, #efebe0);
  }
  .immortal-hero {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    flex-wrap: wrap;
    gap: 1rem;
    padding: 1.4rem 1.6rem;
    border-radius: 16px;
    background:
      linear-gradient(95deg, rgba(246, 241, 231, 0.95) 0%, rgba(246, 241, 231, 0.84) 55%, rgba(246, 241, 231, 0.30) 100%),
      url("/assets/xuanji_immortal_hero.jpg") right center / cover no-repeat;
    border: 1px solid rgba(201, 169, 106, 0.52);
    color: #1f2c27;
    box-shadow: 0 10px 28px rgba(31, 44, 39, 0.08);
  }
  .eyebrow {
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    color: #8f6b2f;
    margin-bottom: 0.25rem;
  }
  .immortal-hero h1 {
    margin: 0;
    font-size: 1.45rem;
    font-weight: 700;
    color: #1f2c27;
    font-family: "Noto Serif SC", Georgia, serif;
  }
  .subtitle {
    margin: 0.4rem 0 0;
    color: #465851;
    font-size: 0.88rem;
    max-width: 58ch;
    line-height: 1.55;
  }
  .btn-jade {
    padding: 0.52rem 0.95rem;
    border-radius: 10px;
    border: 1px solid rgba(63, 102, 89, 0.72);
    background: #3f6659;
    color: #f6f1e7;
    font-weight: 600;
    font-size: 0.85rem;
    cursor: pointer;
    transition: transform 0.16s ease, opacity 0.16s ease, background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
  }
  .btn-jade:hover:not(:disabled) {
    background: #34564a;
    border-color: #c9a96a;
  }
  .btn-jade:disabled {
    opacity: 0.58;
    cursor: not-allowed;
  }
  .chronicle-box {
    padding: 12px;
    border-radius: 14px;
    border: 1px solid rgba(201, 169, 106, 0.48);
    background: linear-gradient(180deg, rgba(246, 241, 231, 0.94), rgba(238, 231, 217, 0.92));
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .chronicle-video {
    width: 100%;
    max-height: 360px;
    border-radius: 10px;
    background: #14201c;
    display: block;
  }
  .chronicle-bar {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .chronicle-bar a {
    text-decoration: none;
  }
  .subnav {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .subnav button {
    padding: 0.5rem 0.95rem;
    border-radius: 999px;
    border: 1px solid rgba(148, 163, 184, 0.25);
    background: rgba(15, 23, 42, 0.65);
    color: var(--ivory-2, #cfc9bc);
    cursor: pointer;
    font-size: 0.88rem;
  }
  .subnav button.active {
    background: linear-gradient(135deg, rgba(212, 175, 55, 0.28), rgba(56, 189, 248, 0.2));
    border-color: rgba(230, 198, 110, 0.7);
    color: var(--ivory, #efebe0);
    font-weight: 600;
  }
  .card {
    background: rgba(12, 18, 38, 0.88);
    border: 1px solid rgba(148, 163, 184, 0.2);
    border-radius: 14px;
    padding: 1.15rem 1.25rem;
  }
  .realm-grid,
  .two-col {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 1rem;
  }
  .realm-head,
  .section-head,
  .dim-top,
  .tl-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
  }
  .score-box {
    text-align: right;
  }
  .score-num {
    font-size: 2rem;
    font-weight: 700;
    color: var(--gold-hi, #f0d79b);
    line-height: 1;
  }
  .score-label,
  .muted {
    color: var(--muted, #8d95a3);
  }
  .small {
    font-size: 0.82rem;
  }
  .progress-wrap {
    margin: 0.9rem 0;
  }
  .progress-bar {
    height: 10px;
    border-radius: 999px;
    background: rgba(148, 163, 184, 0.16);
    overflow: hidden;
  }
  .progress-fill {
    height: 100%;
    background: linear-gradient(90deg, #38bdf8, var(--gold, #c8a24a));
    transition: width 0.3s ease;
  }
  .progress-meta {
    display: flex;
    justify-content: space-between;
    font-size: 0.82rem;
    color: var(--ivory-dim, #a6a298);
    margin-top: 0.35rem;
  }
  .spirit-row {
    margin-top: 0.8rem;
    padding-top: 0.8rem;
    border-top: 1px solid rgba(148, 163, 184, 0.16);
  }
  .dims-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 0.75rem;
    margin-top: 0.75rem;
  }
  .dim-tile {
    text-align: left;
    background: rgba(20, 29, 58, 0.75);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 12px;
    padding: 0.85rem;
    color: inherit;
    cursor: pointer;
  }
  .dim-tile.selected {
    border-color: var(--gold, #c8a24a);
    background: rgba(212, 175, 55, 0.12);
  }
  .dim-name {
    font-weight: 700;
    font-size: 1rem;
    color: var(--ivory, #efebe0);
  }
  .dim-score {
    font-weight: 700;
    font-size: 1.15rem;
    color: var(--cyan, #5ec8d8);
  }
  .dim-theme {
    font-size: 0.84rem;
    margin-top: 0.3rem;
    color: var(--ivory-2, #cfc9bc);
  }
  .dim-meta {
    font-size: 0.74rem;
    color: var(--muted, #8d95a3);
    margin-top: 0.35rem;
  }
  .provenance-drawer {
    margin-top: 0.9rem;
    padding: 0.85rem;
    border-radius: 10px;
    background: rgba(15, 23, 42, 0.8);
    border: 1px solid rgba(230, 198, 110, 0.35);
  }
  .action-list,
  .timeline-list,
  .goal-list,
  .inv-list {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    margin-top: 0.75rem;
  }
  .action-item,
  .timeline-item,
  .goal-row,
  .inv-row,
  .adapter-tile {
    padding: 0.85rem;
    border-radius: 10px;
    background: rgba(20, 28, 54, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.2);
  }
  .action-item.slot-primary {
    border-color: rgba(230, 198, 110, 0.45);
  }
  .timeline-item.is-revoked {
    opacity: 0.6;
  }
  .action-top {
    display: flex;
    gap: 0.45rem;
    align-items: center;
    flex-wrap: wrap;
    margin-bottom: 0.35rem;
  }
  .action-item h4 {
    margin: 0.15rem 0 0.3rem;
  }
  .step-text {
    margin: 0.2rem 0 0.4rem;
    font-size: 0.9rem;
  }
  .ticket-meta {
    font-size: 0.8rem;
    color: #93c5fd;
    margin: 0.3rem 0;
  }
  .evidence-done {
    font-size: 0.84rem;
    color: var(--cyan, #5ec8d8);
    margin: 0.4rem 0 0;
  }
  .complete-box {
    margin-top: 0.65rem;
    padding: 0.75rem;
    border-radius: 10px;
    background: rgba(10, 15, 32, 0.88);
    border: 1px solid rgba(94, 234, 212, 0.35);
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }
  .btn-row,
  .actions-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
    margin-top: 0.6rem;
  }
  .btn-gold {
    background: linear-gradient(135deg, var(--gold, #c8a24a), var(--gold-hi, #f0d79b));
    color: var(--panel, #10131c);
    border: none;
    border-radius: 8px;
    padding: 0.48rem 0.9rem;
    font-weight: 600;
    cursor: pointer;
  }
  .btn-astral {
    background: rgba(56, 189, 248, 0.18);
    color: #e0f2fe;
    border: 1px solid rgba(56, 189, 248, 0.45);
    border-radius: 8px;
    padding: 0.45rem 0.85rem;
    cursor: pointer;
  }
  .btn-ghost {
    background: transparent;
    color: var(--ivory-2, #cfc9bc);
    border: 1px solid rgba(148, 163, 184, 0.28);
    border-radius: 8px;
    padding: 0.42rem 0.75rem;
    cursor: pointer;
  }
  .btn-danger {
    background: rgba(239, 68, 68, 0.22);
    color: #f4b7b0;
    border: 1px solid rgba(239, 68, 68, 0.55);
    border-radius: 8px;
    padding: 0.48rem 0.9rem;
    cursor: pointer;
  }
  .pill-gold,
  .badge {
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    font-size: 0.75rem;
    background: rgba(212, 175, 55, 0.18);
    color: var(--gold-hi, #f0d79b);
  }
  .badge.is-jade {
    background: rgba(16, 185, 129, 0.2);
    color: var(--jade, #4fb79a);
  }
  .badge.is-amber {
    background: rgba(245, 158, 11, 0.2);
    color: var(--gold-hi, #f0d79b);
  }
  .badge.is-dim {
    background: rgba(148, 163, 184, 0.18);
    color: var(--ivory-2, #cfc9bc);
  }
  .status-tag {
    margin-left: auto;
    font-size: 0.78rem;
    color: #93c5fd;
  }
  .banner {
    padding: 0.7rem 1rem;
    border-radius: 10px;
    font-size: 0.88rem;
  }
  .banner.is-ok {
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.45);
    color: var(--jade, #4fb79a);
  }
  .banner.is-error {
    background: rgba(239, 68, 68, 0.16);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #f4b7b0;
  }
  .mentor-quote,
  .obstacle-tip {
    padding: 0.65rem 0.85rem;
    border-radius: 8px;
    margin-top: 0.5rem;
    font-size: 0.86rem;
    background: rgba(56, 189, 248, 0.12);
    border-left: 3px solid #38bdf8;
  }
  .obstacle-tip {
    background: rgba(245, 158, 11, 0.12);
    border-left-color: var(--amber, #d8a44a);
  }
  .form-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0.75rem;
    margin-top: 0.75rem;
  }
  .form-stack {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
    margin-top: 0.65rem;
  }
  .full {
    grid-column: 1 / -1;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
    font-size: 0.84rem;
    color: var(--ivory-2, #cfc9bc);
  }
  .check-row {
    flex-direction: row;
    align-items: center;
    gap: 0.5rem;
  }
  input,
  select,
  textarea {
    background: rgba(8, 13, 28, 0.9);
    border: 1px solid rgba(148, 163, 184, 0.3);
    border-radius: 8px;
    padding: 0.5rem 0.65rem;
    color: var(--ivory, #efebe0);
    font-size: 0.88rem;
  }
  .kpi-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 0.75rem;
    margin: 0.75rem 0;
  }
  .kpi-val {
    display: block;
    font-size: 1.45rem;
    font-weight: 700;
    color: var(--gold-hi, #f0d79b);
  }
  .kpi-lbl {
    font-size: 0.78rem;
    color: var(--muted, #8d95a3);
  }
  .table-wrap {
    overflow-x: auto;
    margin-top: 0.75rem;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.85rem;
  }
  th,
  td {
    text-align: left;
    padding: 0.55rem 0.65rem;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
  }
  .adapter-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 0.65rem;
    margin-top: 0.6rem;
  }
  .mem-row,
  .goal-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    padding: 0.65rem 0.85rem;
    border-radius: 9px;
    border: 1px solid rgba(200, 162, 74, 0.12);
    background: linear-gradient(180deg, rgba(20, 26, 42, 0.72), rgba(12, 16, 28, 0.8));
    box-shadow: inset 0 1px 0 rgba(255, 250, 236, 0.04);
    margin-top: 0.45rem;
    transition: border-color 0.18s cubic-bezier(0.22, 1, 0.36, 1), background 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  }
  .mem-row:hover,
  .goal-row:hover {
    border-color: rgba(200, 162, 74, 0.32);
    background: linear-gradient(180deg, rgba(26, 33, 52, 0.8), rgba(16, 20, 34, 0.86));
  }
  .danger-box {
    margin-top: 1rem;
    padding: 0.95rem 1rem;
    border-radius: 10px;
    border: 1px solid rgba(239, 68, 68, 0.38);
    background: linear-gradient(180deg, rgba(127, 29, 29, 0.2), rgba(88, 20, 20, 0.14));
    box-shadow: inset 0 1px 0 rgba(255, 190, 190, 0.06);
  }
  .immortal-shell.reduce-motion *,
  .immortal-shell.reduce-motion *::before,
  .immortal-shell.reduce-motion *::after {
    animation: none !important;
    transition: none !important;
    backdrop-filter: none !important;
  }

  button:focus-visible,
  input:focus-visible,
  select:focus-visible,
  textarea:focus-visible {
    outline: none;
    border-color: rgba(200, 162, 74, 0.72);
    box-shadow: 0 0 0 3px rgba(200, 162, 74, 0.14);
  }
</style>
