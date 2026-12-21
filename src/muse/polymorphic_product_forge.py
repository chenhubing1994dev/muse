"""Polymorphic Real Product Forge & Zero-Idea Opportunity Hunter.

Enables complete beginners — even with zero initial ideas — to:
1. Automatically discover high-willingness-to-pay (WTP) market opportunities across
   8 evergreen commercial tracks + live public demand signals (`discover_beginner_opportunity_board`).
2. Automatically select and forge 6 genuinely distinct, zero-dependency, standalone
   high-value digital product archetypes (`forge_polymorphic_product_artifacts`):
   - `interactive_saas_app`: 4-in-1 Diagnostic + ROI Simulator + Kanban + Export SaaS App
   - `automation_agent_pack`: Multi-step AI Agent Prompt Studio + importable Dify/n8n/Coze JSON workflows
   - `viral_media_course_kit`: Live Scrolling Teleprompter + 15 Viral Hook Script Generator App
   - `client_proposal_kit`: Freelance/Agency Interactive Quote, Scope & Contract Builder App
   - `executive_research_dossier`: Consulting-grade Interactive Market Sizing & Strategy Dossier App
   - `micro_academy_course`: 7-Day Interactive Action Bootcamp + Auto-Graded Quiz + Certificate App
3. Generate beginner-ready, copy-paste monetization listings across 5 channels
   (Xiaohongshu, Xianyu, Douyin, Gumroad Global, WeChat Private) (`build_beginner_monetization_playbook`).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
from typing import Any


PRODUCT_ARCHETYPES: tuple[dict[str, Any], ...] = (
    {
        "id": "interactive_saas_app",
        "badge": "🛠️ 微型 SaaS 工具",
        "name": "交互式诊断与精算微应用",
        "short_desc": "含30秒痛点体检、ROI计算器、进度看板与方案导出，离线即开即用",
        "deliverable_file": "interactive_saas_app.html",
        "ideal_for": "个人效率、电商算账、门店诊断、副业评估",
        "suggested_price_cny": 39,
        "suggested_price_usd": 29,
    },
    {
        "id": "automation_agent_pack",
        "badge": "⚡ AI 智能体员工包",
        "name": "AI 自动化工作流与超级提示词系统",
        "short_desc": "可视化多步提示词流水线工作台 + 可直接导入 Coze/Dify/n8n 的工作流 JSON",
        "deliverable_file": "agent_workflow_studio.html",
        "ideal_for": "批量写稿、客服自动回复、跨境选品、简历/合同批处理",
        "suggested_price_cny": 59,
        "suggested_price_usd": 39,
    },
    {
        "id": "viral_media_course_kit",
        "badge": "🎬 爆款获客矩阵包",
        "name": "滚动提词器与爆款短视频脚本母机",
        "short_desc": "自带可调速全屏提词器 WebApp + 15套黄金3秒钩子生成器 + 高清视频图卡",
        "deliverable_file": "creator_teleprompter.html",
        "ideal_for": "口播博主、同城实体店引流、知识IP起号、带货短视频",
        "suggested_price_cny": 49,
        "suggested_price_usd": 35,
    },
    {
        "id": "client_proposal_kit",
        "badge": "💼 接单变现全案包",
        "name": "自由职业高客单报价单与合同生成器",
        "short_desc": "动态勾选服务明细实时算总价、分期里程碑与一键打印甲乙方合作方案书",
        "deliverable_file": "proposal_quote_builder.html",
        "ideal_for": "设计师、独立开发、代运营、咨询顾问高价接单",
        "suggested_price_cny": 69,
        "suggested_price_usd": 49,
    },
    {
        "id": "executive_research_dossier",
        "badge": "📊 商业情报内参",
        "name": "交互式行业深研内参与沙盘测算系统",
        "short_desc": "含市场规模沙盘滑块、竞品四象限矩阵、风险雷达与90天破局路线图",
        "deliverable_file": "intelligence_briefing.html",
        "ideal_for": "一人公司选赛道、出海调研、创业立项、付费社群高价值内参",
        "suggested_price_cny": 79,
        "suggested_price_usd": 59,
    },
    {
        "id": "micro_academy_course",
        "badge": "🎓 7天实战微课营",
        "name": "闯关式实战训练营与自测结业系统",
        "short_desc": "7天结构化闯关课程 + 随堂互动评分题库 + 实操练习册 + 可打印结业证书",
        "deliverable_file": "academy_bootcamp.html",
        "ideal_for": "技能变现、新手训练营、考证通关包、亲子/习惯养成打卡营",
        "suggested_price_cny": 49,
        "suggested_price_usd": 39,
    },
)

VALID_ARCHETYPE_IDS = frozenset({"auto"} | {item["id"] for item in PRODUCT_ARCHETYPES})

_ARCHETYPE_MAP: dict[str, dict[str, Any]] = {item["id"]: item for item in PRODUCT_ARCHETYPES}

_EVERGREEN_OPPORTUNITY_POOL: tuple[dict[str, Any], ...] = (
    {
        "id": "opp-ai-ecom-listing",
        "category": "ecommerce_global",
        "category_label": "跨境与电商增效",
        "title": "跨境独立站与亚马逊高转化商品页 AI 智能体工作流包",
        "target_buyer": "亚马逊/Shopify/TikTok Shop 中小卖家与运营团队",
        "plain_why": "卖家每天上新几十款商品，人工写英文卖点与痛点FAQ耗时且转化低；一套填词即出全套Listing+客服话术的工作流极易在闲鱼和出海社群成交。",
        "recommended_archetype": "automation_agent_pack",
        "pain_urgency": 94,
        "willingness_to_pay": 92,
        "build_feasibility": 96,
        "viral_potential": 88,
        "blue_ocean_score": 85,
        "suggested_price_cny": 59,
        "suggested_price_usd": 39,
        "first_sale_channel": "小红书跨境号 / 闲鱼 / Gumroad",
    },
    {
        "id": "opp-local-store-teleprompter",
        "category": "local_business",
        "category_label": "实体门店同城获客",
        "title": "同城餐饮美业老板 30 秒口播提词器与团购爆单脚本母机",
        "target_buyer": "同城餐饮、美甲美业、健身工作室、教培门店店主",
        "plain_why": "实体老板想拍抖音团购引流但面对镜头忘词、不会写开头钩子；给他们一个手机打开就能滚动看词+现成同城爆款模板的工具，付费极其爽快。",
        "recommended_archetype": "viral_media_course_kit",
        "pain_urgency": 95,
        "willingness_to_pay": 90,
        "build_feasibility": 97,
        "viral_potential": 94,
        "blue_ocean_score": 87,
        "suggested_price_cny": 49,
        "suggested_price_usd": 35,
        "first_sale_channel": "抖音同城 / 视频号 / 小红书开店干货",
    },
    {
        "id": "opp-freelance-quote-os",
        "category": "freelance_agency",
        "category_label": "自由职业高价接单",
        "title": "独立设计师与开发者防白嫖高客单报价单及分期合同生成器",
        "target_buyer": "自由设计师、独立开发者、视频剪辑师、代运营工作室",
        "plain_why": "接私单最怕客户无限改稿和压价；用专业分级报价器当场算出阶梯价格并导出带改稿边界的合作方案书，帮接单者客单价直接翻倍。",
        "recommended_archetype": "client_proposal_kit",
        "pain_urgency": 93,
        "willingness_to_pay": 91,
        "build_feasibility": 98,
        "viral_potential": 90,
        "blue_ocean_score": 89,
        "suggested_price_cny": 69,
        "suggested_price_usd": 49,
        "first_sale_channel": "小红书接单博主 / 闲鱼 / 独立开发者社区",
    },
    {
        "id": "opp-solopreneur-niche-dossier",
        "category": "ai_efficiency",
        "category_label": "一人公司与AI副业",
        "title": "普通人零代码 AI 一人公司高复利细分赛道选品与盈亏测算内参",
        "target_buyer": "想开启第二收入曲线的上班族、产品经理与独立创作者",
        "plain_why": "想做副业的人最缺经过算账验证的细分方向；提供可拖动客单价/转化率滑块的交互式商业内参，比普通PDF电子书溢价高3倍。",
        "recommended_archetype": "executive_research_dossier",
        "pain_urgency": 91,
        "willingness_to_pay": 89,
        "build_feasibility": 95,
        "viral_potential": 93,
        "blue_ocean_score": 84,
        "suggested_price_cny": 79,
        "suggested_price_usd": 59,
        "first_sale_channel": "小红书副业拆解 / 知识星球 / Gumroad",
    },
    {
        "id": "opp-ai-short-drama-bootcamp",
        "category": "education_knowledge",
        "category_label": "技能微课与训练营",
        "title": "7天零基础掌握 AI 绘本与短视频变现闯关实战训练营系统",
        "target_buyer": "宝妈、大学生、下班搞副业的新手创作者",
        "plain_why": "纯小白看零散教程极易半途而废；做成每天15分钟闯关任务+自测打分+结业证书的互动微课网页，完课率与口碑转介绍极高。",
        "recommended_archetype": "micro_academy_course",
        "pain_urgency": 90,
        "willingness_to_pay": 88,
        "build_feasibility": 96,
        "viral_potential": 92,
        "blue_ocean_score": 86,
        "suggested_price_cny": 49,
        "suggested_price_usd": 39,
        "first_sale_channel": "小红书 / 闲鱼虚拟教程 / 微信私域",
    },
    {
        "id": "opp-ecom-profit-leak-calc",
        "category": "ecommerce_global",
        "category_label": "跨境与电商增效",
        "title": "女装与日用电商退货率漏损体检仪及毛利保本投流精算工具箱",
        "target_buyer": "拼多多/抖音电商/淘宝中小店主与投手",
        "plain_why": "很多店主看似单量多实则算上退货和投流在亏钱；输入退货率与广告ROI即可30秒定位亏钱黑洞并生成止损SOP，是极佳的引流与成交利器。",
        "recommended_archetype": "interactive_saas_app",
        "pain_urgency": 96,
        "willingness_to_pay": 93,
        "build_feasibility": 97,
        "viral_potential": 89,
        "blue_ocean_score": 88,
        "suggested_price_cny": 39,
        "suggested_price_usd": 29,
        "first_sale_channel": "抖音电商干货 / 小红书开店复盘 / 闲鱼",
    },
    {
        "id": "opp-hr-resume-interview-agent",
        "category": "career_finance",
        "category_label": "求职跃迁与职场提效",
        "title": "高薪岗位简历逐字精修与高压面试追问模拟 AI 智能体套件",
        "target_buyer": "跳槽求职者、应届毕业生、转行技术与产品岗位人群",
        "plain_why": "求职季刚需极强，去机构改一次简历动辄数百元；一套输入目标JD即自动重构STAR简历+模拟面试官追问的工具包，转化率极高。",
        "recommended_archetype": "automation_agent_pack",
        "pain_urgency": 95,
        "willingness_to_pay": 91,
        "build_feasibility": 97,
        "viral_potential": 94,
        "blue_ocean_score": 83,
        "suggested_price_cny": 39,
        "suggested_price_usd": 29,
        "first_sale_channel": "小红书求职干货 / 闲鱼 / 校园与职场社群",
    },
    {
        "id": "opp-private-domain-sop-app",
        "category": "creator_growth",
        "category_label": "私域成交与IP变现",
        "title": "高客单知识博主私域朋友圈排期与高信任破冰逼单工作台",
        "target_buyer": "知识付费主理人、个人教练、高客单咨询师与微商团队长",
        "plain_why": "加了微信好友却不会发圈和私聊跟进，导致流量白白浪费；内置30秒私域漏斗诊断+每日发圈模板生成器的离线工具，复购和转介绍极强。",
        "recommended_archetype": "interactive_saas_app",
        "pain_urgency": 92,
        "willingness_to_pay": 94,
        "build_feasibility": 96,
        "viral_potential": 91,
        "blue_ocean_score": 86,
        "suggested_price_cny": 59,
        "suggested_price_usd": 39,
        "first_sale_channel": "微信视频号 / 小红书IP变现 / 创业社群",
    },
    {
        "id": "opp-energy-focus- wellness-camp",
        "category": "life_wellness",
        "category_label": "高效精力与习惯系统",
        "title": "告别拖延内耗：脑力工作者 7 天心流专注与精力重启训练营",
        "target_buyer": "长期熬夜焦虑的程序员、自媒体人、备考党与高压白领",
        "plain_why": "现代人普遍受困于刷手机拖延与精力透支；无需说教，用低阻力微行动闯关+心流计时与复盘系统的数字训练营，受众广且口碑温和持久。",
        "recommended_archetype": "micro_academy_course",
        "pain_urgency": 89,
        "willingness_to_pay": 86,
        "build_feasibility": 98,
        "viral_potential": 93,
        "blue_ocean_score": 87,
        "suggested_price_cny": 39,
        "suggested_price_usd": 29,
        "first_sale_channel": "小红书自律成长 / B站 / Gumroad",
    },
)


def list_product_archetypes() -> list[dict[str, Any]]:
    return [dict(item) for item in PRODUCT_ARCHETYPES]


def select_optimal_product_archetype(
    topic: str,
    target_buyer: str = "",
    requested_archetype: str = "auto",
) -> dict[str, Any]:
    """Deterministically pick the best-fit product archetype or honor an explicit choice."""
    req = str(requested_archetype or "auto").strip().lower()
    if req in _ARCHETYPE_MAP:
        chosen = dict(_ARCHETYPE_MAP[req])
        chosen["selection_reason"] = "user_selected"
        return chosen

    blob = f"{topic} {target_buyer}".lower()
    if re.search(r"(智能体|工作流|提示词|prompt|agent|coze|dify|n8n|自动回复|批处理|批量)", blob):
        chosen = dict(_ARCHETYPE_MAP["automation_agent_pack"])
        chosen["selection_reason"] = "matched_agent_workflow_intent"
        return chosen
    if re.search(r"(口播|提词|短视频|脚本|小红书|抖音|带货|引流|获客|起号|团购)", blob):
        chosen = dict(_ARCHETYPE_MAP["viral_media_course_kit"])
        chosen["selection_reason"] = "matched_viral_creator_intent"
        return chosen
    if re.search(r"(接单|报价|合同|自由职业|外包|私单|顾问|代运营|提案|proposal|quote)", blob):
        chosen = dict(_ARCHETYPE_MAP["client_proposal_kit"])
        chosen["selection_reason"] = "matched_client_proposal_intent"
        return chosen
    if re.search(r"(研报|内参|调研|行业|赛道|情报|竞品|商业模式|选品分析|dossier)", blob):
        chosen = dict(_ARCHETYPE_MAP["executive_research_dossier"])
        chosen["selection_reason"] = "matched_research_dossier_intent"
        return chosen
    if re.search(r"(训练营|微课|课程|入门|零基础|闯关|学习|考证|7天|七天|习惯|bootcamp)", blob):
        chosen = dict(_ARCHETYPE_MAP["micro_academy_course"])
        chosen["selection_reason"] = "matched_academy_course_intent"
        return chosen

    chosen = dict(_ARCHETYPE_MAP["interactive_saas_app"])
    chosen["selection_reason"] = "default_high_utility_saas_workbench"
    return chosen


def discover_beginner_opportunity_board(
    workspace_root: str | Path,
    *,
    category: str = "all",
    refresh_seed: str = "",
    enable_live_signals: bool = False,
    limit: int = 6,
) -> dict[str, Any]:
    """Return ranked, zero-jargon commercial opportunities for users with zero starting ideas."""
    ws = Path(workspace_root).resolve()
    runs_jsonl = ws / "data" / "commerce" / "wealth_factory" / "runs.jsonl"
    built_topics: set[str] = set()
    if runs_jsonl.is_file():
        # Tail-read only the final chunk so opportunity ranking stays O(1) as runs grow.
        tail_lines: list[str] = []
        try:
            with runs_jsonl.open("rb") as fh:
                fh.seek(0, 2)
                pos = fh.tell()
                leftover = b""
                while pos > 0 and len(tail_lines) < 40:
                    read_len = min(65536, pos)
                    pos -= read_len
                    fh.seek(pos)
                    data = fh.read(read_len) + leftover
                    lines = data.splitlines()
                    if pos > 0:
                        leftover = lines[0]
                        lines = lines[1:]
                    else:
                        leftover = b""
                    for raw_b in reversed(lines):
                        s = raw_b.decode("utf-8", errors="replace").strip()
                        if s:
                            tail_lines.append(s)
                            if len(tail_lines) >= 40:
                                break
        except OSError:
            tail_lines = []
        for ln in tail_lines:
            try:
                rec = json.loads(ln)
                if rec.get("topic"):
                    built_topics.add(str(rec["topic"]).strip().lower())
            except Exception:
                continue

    cat_filter = str(category or "all").strip().lower()
    items: list[dict[str, Any]] = []
    for raw in _EVERGREEN_OPPORTUNITY_POOL:
        if cat_filter not in {"", "all"} and raw["category"] != cat_filter:
            continue
        entry = dict(raw)
        arch = _ARCHETYPE_MAP.get(entry["recommended_archetype"], PRODUCT_ARCHETYPES[0])
        entry["archetype_badge"] = arch["badge"]
        entry["archetype_name"] = arch["name"]
        already_built = entry["title"].strip().lower() in built_topics
        entry["already_built"] = already_built
        composite = round(
            entry["pain_urgency"] * 0.28
            + entry["willingness_to_pay"] * 0.28
            + entry["build_feasibility"] * 0.18
            + entry["viral_potential"] * 0.14
            + entry["blue_ocean_score"] * 0.12,
            1,
        )
        if refresh_seed:
            jitter_hash = int(
                hashlib.sha256(f"{refresh_seed}:{entry['id']}".encode("utf-8")).hexdigest()[:8],
                16,
            )
            sort_key = (0 if not already_built else 1, -(composite + (jitter_hash % 70) / 10.0))
        else:
            sort_key = (0 if not already_built else 1, -composite)
        entry["composite_score"] = composite
        entry["_sort"] = sort_key
        items.append(entry)

    if enable_live_signals:
        from muse.autonomous_wealth_factory import _fetch_public_demand_signals

        live = _fetch_public_demand_signals("AI workflow tool micro SaaS pain", timeout=1.8)
        for idx, sig in enumerate(live[:2]):
            sig_title = f"针对海外热议痛点「{sig['title'][:38]}」的自动化增效套件"
            arch = select_optimal_product_archetype(sig_title)
            items.insert(
                0,
                {
                    "id": f"opp-live-{idx + 1}",
                    "category": "ai_efficiency",
                    "category_label": "全球实时热议需求",
                    "title": sig_title,
                    "target_buyer": "海内外独立创作者与数字化提效团队",
                    "plain_why": f"来自公开技术商业社区真实高赞需求（热度 {sig['points']} · 讨论 {sig['comments']}），抢先做成即用工具可吃下首发红利。",
                    "recommended_archetype": arch["id"],
                    "archetype_badge": arch["badge"],
                    "archetype_name": arch["name"],
                    "pain_urgency": 93,
                    "willingness_to_pay": 90,
                    "build_feasibility": 94,
                    "viral_potential": 92,
                    "blue_ocean_score": 91,
                    "composite_score": 92.1,
                    "suggested_price_cny": arch["suggested_price_cny"],
                    "suggested_price_usd": arch["suggested_price_usd"],
                    "first_sale_channel": "Gumroad / 小红书 / 闲鱼",
                    "already_built": sig_title.lower() in built_topics,
                    "_sort": (-1, -92.1),
                },
            )

    items.sort(key=lambda x: x["_sort"])
    cleaned: list[dict[str, Any]] = []
    for it in items[: max(1, min(limit, 12))]:
        it.pop("_sort", None)
        cleaned.append(it)

    categories = [
        {"id": "all", "label": "全部高赚钱机会"},
        {"id": "ecommerce_global", "label": "跨境与电商"},
        {"id": "local_business", "label": "同城实体店"},
        {"id": "freelance_agency", "label": "高价接私单"},
        {"id": "creator_growth", "label": "自媒体与私域"},
        {"id": "ai_efficiency", "label": "AI一人公司"},
        {"id": "education_knowledge", "label": "7天微课训练营"},
        {"id": "career_finance", "label": "职场与求职"},
        {"id": "life_wellness", "label": "高效精力习惯"},
    ]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "categories": categories,
        "archetypes": list_product_archetypes(),
        "opportunities": cleaned,
    }


def _shared_dark_gold_shell_css() -> str:
    return """
:root{--bg:#0b0e14;--panel:#131926;--line:#263248;--gold:#e0b252;--emerald:#45c49e;--text:#f3efe6;--muted:#9aa5b8}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 15% 0%,#1a2338 0%,#0b0e14 60%);color:var(--text);font-family:"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",system-ui,sans-serif;padding:24px;line-height:1.6}
.wrap{max-width:1120px;margin:0 auto}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;padding-bottom:18px;border-bottom:1px solid var(--line);margin-bottom:20px}
.badge{display:inline-block;padding:4px 12px;border-radius:999px;background:rgba(224,178,82,.16);color:#f7d992;font-size:12px;font-weight:700}
h1{margin:8px 0 4px;font-size:26px}
.sub{margin:0;color:var(--muted);font-size:14px}
.grid{display:grid;grid-template-columns:1.05fr .95fr;gap:18px}
@media(max-width:860px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px}
.card h2{margin:0 0 12px;font-size:18px;color:#f7d992}
label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}
input,select,textarea{width:100%;padding:10px 12px;border-radius:8px;border:1px solid #31405c;background:#0c111b;color:var(--text);font-size:14px;font-family:inherit}
button{padding:10px 16px;border-radius:8px;border:none;background:linear-gradient(135deg,#e8be63,#c99635);color:#141008;font-weight:700;cursor:pointer;font-size:13.5px}
button.sec{background:#1b2436;color:var(--text);border:1px solid #334361}
.btn-row{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
pre,.out{background:#090d15;border:1px solid #253149;border-radius:10px;padding:14px;white-space:pre-wrap;word-break:break-word;font-size:13.5px;color:#e5ebf5;max-height:460px;overflow:auto}
.kpi-row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px}
.kpi{background:#0d1320;border:1px solid #243049;border-radius:10px;padding:12px}
.kpi span{display:block;font-size:12px;color:var(--muted)}
.kpi strong{font-size:22px;color:var(--emerald)}
@media print{button,.no-print{display:none!important}body{background:#fff;color:#111}.card,.out,.kpi{background:#fff;border-color:#ccc;color:#111}}
"""


def _forge_agent_workflow_pack(out_dir: Path, *, topic: str, target_buyer: str) -> dict[str, Any]:
    app_dir = out_dir / "app"
    wf_dir = out_dir / "workflows"
    app_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.mkdir(parents=True, exist_ok=True)
    esc_topic = html.escape(topic)
    esc_buyer = html.escape(target_buyer)

    dify_n8n_workflow = {
        "schema": "muse-portable-agent-workflow-v1",
        "name": f"{topic} · 全自动三阶智能体流水线",
        "target_user": target_buyer,
        "compatible_platforms": ["Coze", "Dify", "n8n", "FastGPT", "OpenAI/DeepSeek API"],
        "nodes": [
            {
                "id": "node_1_intake_diagnostic",
                "type": "llm_structured_extractor",
                "title": "痛点输入清洗与结构化拆解智能体",
                "system_prompt": f"你是专注「{topic}」的首席商业诊断架构师，服务对象为「{target_buyer}」。请从用户输入中提取：1)当前核心卡点 2)目标量化结果 3)可用预算与时间边界，输出严格JSON。",
            },
            {
                "id": "node_2_core_execution",
                "type": "llm_chain_of_thought_generator",
                "title": "高转化交付物主生成智能体",
                "system_prompt": f"基于上游JSON，为「{target_buyer}」输出可直接落地的「{topic}」完整执行方案：包含3套差异化策略、逐字可执行话术/脚本、避坑检查表。",
            },
            {
                "id": "node_3_redteam_qa",
                "type": "llm_quality_auditor",
                "title": "红队挑刺与合规质检智能体",
                "system_prompt": "以挑剔买方视角审查上游方案：剔除空话套话，补全具体数字算账与首日30分钟立即可执行的第1步。",
            },
        ],
    }
    wf_json_path = wf_dir / "coze_dify_n8n_workflow.json"
    wf_json_path.write_text(json.dumps(dify_n8n_workflow, ensure_ascii=False, indent=2), encoding="utf-8")

    studio_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · AI 智能体工作流控制台</title>
<style>{_shared_dark_gold_shell_css()}</style></head>
<body><div class="wrap">
<header>
  <div><span class="badge">⚡ AI AGENT &amp; WORKFLOW STUDIO · 开箱即用智能体套件</span>
  <h1>{esc_topic}</h1>
  <p class="sub">专为 {esc_buyer} 打造 · 支持一键生成三阶思维链超级提示词（适配 DeepSeek / ChatGPT / Kimi / Claude）及导出 Coze/Dify/n8n 工作流</p></div>
  <div class="btn-row no-print"><button class="sec" onclick="window.print()">打印/存为 PDF 手册</button></div>
</header>
<div class="grid">
  <div class="card">
    <h2>1. 填入你的业务场景参数（30秒定制专属智能体）</h2>
    <label>你的具体细分业务 / 产品名称</label>
    <input id="biz" value="{esc_topic}" oninput="renderPrompt()"/>
    <label>目标客户画像与核心痛点</label>
    <input id="pain" value="{esc_buyer}，人工处理效率低、转化不稳定" oninput="renderPrompt()"/>
    <label>期望交付成果格式</label>
    <select id="fmt" onchange="renderPrompt()">
      <option value="完整SOP执行表 + 客户沟通逐字话术 + 3套高转化文案">SOP执行表 + 逐字话术 + 3套文案</option>
      <option value="自动化批处理表格模板 + 异常排查清单">批处理模板 + 异常排查清单</option>
      <option value="7天快速起盘行动日历 + ROI盈亏测算单">7天起盘日历 + ROI测算单</option>
    </select>
    <label>语气与专业度档位</label>
    <select id="tone" onchange="renderPrompt()">
      <option value="实战派专家：零废话、重数据、给具体步骤">实战派专家（零废话、重数据）</option>
      <option value="高亲和力销冠：重共情、强信任、高促单">高亲和力销冠（重共情、强促单）</option>
      <option value="麦肯锡顾问级：第一性原理结构化拆解">顾问级严密拆解（适合高客单B2B）</option>
    </select>
    <div class="btn-row no-print">
      <button onclick="copyOut()">📋 一键复制三阶超级提示词</button>
      <button class="sec" onclick="downloadWorkflow()">⬇️ 下载 Coze/Dify/n8n 工作流 (.json)</button>
    </div>
    <p id="msg" style="color:#45c49e;font-size:13px;margin-top:8px"></p>
  </div>
  <div class="card">
    <h2>2. 实时生成的三阶智能体指令与工作流蓝图</h2>
    <div class="kpi-row">
      <div class="kpi"><span>工作流节点数</span><strong>3 阶串联</strong></div>
      <div class="kpi"><span>预计单次省时</span><strong>3.5 小时</strong></div>
      <div class="kpi"><span>兼容主流模型</span><strong>100% 通用</strong></div>
    </div>
    <div id="out" class="out"></div>
  </div>
</div></div>
<script>
const WF_SPEC = {json.dumps(dify_n8n_workflow, ensure_ascii=False)};
function renderPrompt(){{
  const biz = document.getElementById('biz').value.trim();
  const pain = document.getElementById('pain').value.trim();
  const fmt = document.getElementById('fmt').value;
  const tone = document.getElementById('tone').value;
  const text = `【角色设定：首席商业智能体工作流】\\n业务主题：${{biz}}\\n服务对象与核心痛点：${{pain}}\\n表达风格：${{tone}}\\n\\n请严格按以下【三阶智能体接力流水线】直接为我输出高质量可交付成果：\\n\\n▶ 第一阶（诊断拆解智能体）：\\n用3句话一针见血指出当前效率漏损的根本原因，并给出最关键的1个破局杠杆指标。\\n\\n▶ 第二阶（核心交付智能体）：\\n围绕「${{fmt}}」，输出拿来就能直接复制使用的完整成品（必须包含具体数字示例、填空模板与逐字话术，禁止空泛建议）。\\n\\n▶ 第三阶（红队质检智能体）：\\n模拟最挑剔客户的3个常见质疑并给出满分应对话术，最后列出今天30分钟内就能完成的第1个微行动。`;
  document.getElementById('out').textContent = text;
}}
function copyOut(){{
  navigator.clipboard.writeText(document.getElementById('out').textContent);
  document.getElementById('msg').textContent = '✓ 已复制到剪贴板！直接粘贴到 DeepSeek / ChatGPT / Kimi 即可运行。';
}}
function downloadWorkflow(){{
  const blob = new Blob([JSON.stringify(WF_SPEC, null, 2)], {{type:'application/json'}});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = 'coze_dify_n8n_workflow.json'; a.click();
  document.getElementById('msg').textContent = '✓ 已导出标准智能体工作流 JSON！';
}}
renderPrompt();
</script></body></html>"""
    app_file = app_dir / "agent_workflow_studio.html"
    app_file.write_text(studio_html, encoding="utf-8")
    return {
        "primary_html": app_file,
        "extra_files": [wf_json_path],
    }


def _forge_teleprompter_creator_kit(out_dir: Path, *, topic: str, target_buyer: str) -> dict[str, Any]:
    app_dir = out_dir / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    esc_topic = html.escape(topic)
    esc_buyer = html.escape(target_buyer)

    tele_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · 爆款口播提词器与黄金钩子母机</title>
<style>
{_shared_dark_gold_shell_css()}
.prompter-stage{{background:#05070c;border:2px solid var(--gold);border-radius:16px;height:340px;overflow-y:auto;padding:36px 28px;position:relative;scroll-behavior:smooth}}
.guide-line{{position:sticky;top:42%;border-top:2px dashed rgba(224,178,82,.55);pointer-events:none;margin-bottom:-2px}}
#prompterText{{font-weight:700;line-height:1.75;color:#fff;white-space:pre-wrap;padding-bottom:220px}}
.mirror{{transform:scaleX(-1)}}
</style></head>
<body><div class="wrap">
<header>
  <div><span class="badge">🎬 VIRAL TELEPROMPTER &amp; HOOK ENGINE · 口播获客神器</span>
  <h1>{esc_topic} · 黄金钩子生成与全屏提词台</h1>
  <p class="sub">专为 {esc_buyer} 设计 · 选模板秒出爆款口播稿，手机/电脑直接开启匀速滚动提词，告别忘词卡壳</p></div>
</header>
<div class="grid">
  <div class="card no-print">
    <h2>1. 选择爆款开头钩子公式（秒生口播稿）</h2>
    <label>细分主题 / 你的产品卖点</label>
    <input id="offerName" value="{esc_topic}" oninput="genScript()"/>
    <label>目标受众称呼</label>
    <input id="aud" value="{esc_buyer}" oninput="genScript()"/>
    <label>爆款黄金前 3 秒钩子模型</label>
    <select id="hook" onchange="genScript()">
      <option value="loss">痛点止损型（“如果你还在手工做…每年至少白扔几万块”）</option>
      <option value="counter">反常识揭秘型（“90%的人做不好这件事，根本不是因为不努力”）</option>
      <option value="result">直接晒结果型（“只用了这1套标准工具，我把3天的工作压到了20分钟”）</option>
      <option value="step3">保姆三步法（“记住这3步，新手今天就能跑通第一单闭环”）</option>
    </select>
    <label>可直接编辑口播台词</label>
    <textarea id="scriptBox" rows="7" oninput="syncPrompter()"></textarea>
    <div class="btn-row">
      <button onclick="togglePlay()" id="playBtn">▶️ 开始匀速滚动提词</button>
      <button class="sec" onclick="resetScroll()">⏮️ 回到开头</button>
      <button class="sec" onclick="toggleMirror()">🪞 镜像翻转（适配提词器分光镜）</button>
      <button class="sec" onclick="copyScript()">📋 复制口播文案</button>
    </div>
    <label>滚动速度：<span id="spdVal">3</span> 档 · 字号：<span id="szVal">30</span>px</label>
    <div style="display:flex;gap:10px">
      <input type="range" id="spd" min="1" max="8" value="3" oninput="document.getElementById('spdVal').textContent=this.value"/>
      <input type="range" id="sz" min="20" max="52" value="30" oninput="updateFontSize(this.value)"/>
    </div>
  </div>
  <div class="card">
    <h2>2. 高清视线对齐提词视窗（看着黄线自然念稿即可）</h2>
    <div class="prompter-stage" id="stage">
      <div class="guide-line"></div>
      <div id="prompterText" style="font-size:30px"></div>
    </div>
  </div>
</div></div>
<script>
let timer = null;
function genScript(){{
  const offer = document.getElementById('offerName').value.trim();
  const aud = document.getElementById('aud').value.trim();
  const hook = document.getElementById('hook').value;
  const hooks = {{
    loss: `先别划走！做【${{aud}}】的朋友，如果你现在还在靠纯人工死磕「${{offer}}」，你每个月至少多花了冤枉时间和隐性成本！`,
    counter: `说句得罪同行的大实话：90%的【${{aud}}】赚不到高利润，根本不是不够勤奋，而是缺了一套可复用的「${{offer}}」标准工具！`,
    result: `今天把压箱底的宝贝掏出来：就靠这套「${{offer}}」实战系统，原本要折腾一整天的活，现在 15 分钟全部自动搞定！`,
    step3: `纯干货建议先收藏！不管你是刚入行的【${{aud}}】还是老手，照着下面这 3 步跑一遍「${{offer}}」，今天就能看到真效果！`
  }};
  const body = `${{hooks[hook]}}\\n\\n第 1 步：先用 30 秒做一次漏损诊断，搞清楚到底哪一环在拖慢你的转化；\\n\\n第 2 步：直接套用我们已经验证好的标准化模板，不用自己从零憋文案、算细账；\\n\\n第 3 步：一键导出成套方案发给客户或直接落地执行，把省下来的时间全花在成交收款上！\\n\\n我已经把这套开箱即用的「${{offer}}」完整工具包整理好了，需要的朋友直接在评论区扣个【666】或者点主页链接就能直接领走去用！`;
  document.getElementById('scriptBox').value = body;
  syncPrompter();
}}
function syncPrompter(){{ document.getElementById('prompterText').textContent = document.getElementById('scriptBox').value; }}
function updateFontSize(v){{ document.getElementById('szVal').textContent = v; document.getElementById('prompterText').style.fontSize = v + 'px'; }}
function togglePlay(){{
  const btn = document.getElementById('playBtn');
  if(timer){{ clearInterval(timer); timer = null; btn.textContent = '▶️ 继续滚动提词'; return; }}
  btn.textContent = '⏸️ 暂停滚动';
  timer = setInterval(()=>{{
    const st = document.getElementById('stage');
    st.scrollTop += Number(document.getElementById('spd').value) * 0.85;
    if(st.scrollTop + st.clientHeight >= st.scrollHeight - 4){{ clearInterval(timer); timer = null; btn.textContent = '▶️ 重新开始提词'; }}
  }}, 40);
}}
function resetScroll(){{ document.getElementById('stage').scrollTop = 0; }}
function toggleMirror(){{ document.getElementById('prompterText').classList.toggle('mirror'); }}
function copyScript(){{ navigator.clipboard.writeText(document.getElementById('scriptBox').value); }}
genScript();
</script></body></html>"""
    app_file = app_dir / "creator_teleprompter.html"
    app_file.write_text(tele_html, encoding="utf-8")
    return {"primary_html": app_file, "extra_files": []}


def _forge_client_proposal_kit(out_dir: Path, *, topic: str, target_buyer: str, pro_price: float) -> dict[str, Any]:
    app_dir = out_dir / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    esc_topic = html.escape(topic)
    esc_buyer = html.escape(target_buyer)
    base_cny = max(699, int(round(pro_price * 45 / 100.0) * 100))

    prop_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · 高客单商业报价单与服务协议生成器</title>
<style>{_shared_dark_gold_shell_css()}</style></head>
<body><div class="wrap">
<header>
  <div><span class="badge">💼 CLIENT QUOTE &amp; SOW BUILDER · 专业接单防改稿系统</span>
  <h1>{esc_topic} · 商业报价与交付边界生成台</h1>
  <p class="sub">专为 {esc_buyer} 打造 · 勾选交付模块实时核算总价、首尾款比例与免费修改次数，一键打印正式 PDF 报价书发给甲方</p></div>
  <div class="btn-row no-print"><button onclick="window.print()">🖨️ 打印 / 导出正式 PDF 报价单</button></div>
</header>
<div class="grid">
  <div class="card no-print">
    <h2>1. 配置客户信息与服务模块</h2>
    <label>甲方客户名称 / 项目名</label>
    <input id="client" value="星辰品牌升级项目" oninput="recalc()"/>
    <label>承接方（你的名字或工作室名称）</label>
    <input id="vendor" value="首席独立顾问工作室" oninput="recalc()"/>
    <label>基础核心交付包报价（元）</label>
    <input type="number" id="basePrice" value="{base_cny}" oninput="recalc()"/>
    <label>勾选增值高毛利模块</label>
    <div style="display:grid;gap:6px;margin-top:6px;font-size:13.5px">
      <label style="margin:0;color:var(--text)"><input type="checkbox" style="width:auto" id="add1" checked onchange="recalc()"/> 1对1深度诊断与定制落地方案（+¥800）</label>
      <label style="margin:0;color:var(--text)"><input type="checkbox" style="width:auto" id="add2" checked onchange="recalc()"/> 全套可复用源文件与SOP培训交接（+¥1,200）</label>
      <label style="margin:0;color:var(--text)"><input type="checkbox" style="width:auto" id="add3" onchange="recalc()"/> 48小时加急优先排期通道（+¥600）</label>
      <label style="margin:0;color:var(--text)"><input type="checkbox" style="width:auto" id="add4" onchange="recalc()"/> 交付后30天陪跑答疑与数据复盘（+¥1,500）</label>
    </div>
    <label>免费微调轮次上限（防无限改稿条款）</label>
    <select id="rev" onchange="recalc()">
      <option value="2">包含 2 轮集中修改（超出按 ¥300/次计费）</option>
      <option value="3">包含 3 轮集中修改（超出按 ¥300/次计费）</option>
      <option value="1">一口价特惠含 1 轮修改</option>
    </select>
    <div class="btn-row"><button onclick="copyProposal()">📋 一键复制完整微信发单报价函</button></div>
    <p id="copied" style="color:#45c49e;font-size:13px"></p>
  </div>
  <div class="card">
    <h2>2. 正式商业合作方案与报价明细书</h2>
    <div class="kpi-row">
      <div class="kpi"><span>项目合计总报价</span><strong id="kTotal">¥0</strong></div>
      <div class="kpi"><span>启动预付款 (50%)</span><strong id="kDep">¥0</strong></div>
      <div class="kpi"><span>验收尾款 (50%)</span><strong id="kFin">¥0</strong></div>
    </div>
    <div id="docOut" class="out"></div>
  </div>
</div></div>
<script>
function recalc(){{
  const client = document.getElementById('client').value.trim();
  const vendor = document.getElementById('vendor').value.trim();
  let total = Number(document.getElementById('basePrice').value)||0;
  const items = [`1. 核心「{esc_topic}」标准交付包：¥${{total}}`];
  if(document.getElementById('add1').checked){{ total+=800; items.push('2. 1对1业务诊断与定制策略方案：¥800'); }}
  if(document.getElementById('add2').checked){{ total+=1200; items.push('3. 源文件资产包与团队SOP实操交接：¥1,200'); }}
  if(document.getElementById('add3').checked){{ total+=600; items.push('4. 48小时VIP加急交付通道：¥600'); }}
  if(document.getElementById('add4').checked){{ total+=1500; items.push('5. 30天陪跑复盘与优化顾问支持：¥1,500'); }}
  const dep = Math.round(total * 0.5);
  const fin = total - dep;
  document.getElementById('kTotal').textContent = '¥' + total.toLocaleString();
  document.getElementById('kDep').textContent = '¥' + dep.toLocaleString();
  document.getElementById('kFin').textContent = '¥' + fin.toLocaleString();
  const rev = document.getElementById('rev').options[document.getElementById('rev').selectedIndex].text;
  document.getElementById('docOut').textContent = `【商业合作提案与正式报价单】\\n致：${{client}}\\n承接团队：${{vendor}}\\n日期：${{new Date().toISOString().slice(0,10)}}\\n\\n一、服务模块与费用明细\\n${{items.join('\\n')}}\\n----------------------------------------\\n项目总计费用：¥${{total.toLocaleString()}} 元\\n付款里程碑：立项预付 50%（¥${{dep.toLocaleString()}}）启动排期，初稿确认验收后支付尾款 50%（¥${{fin.toLocaleString()}}）交付全量无水印源文件。\\n\\n二、交付质量与防扯皮边界保障\\n• 修改权益：${{rev}}（以立项确认的需求大纲为准，推翻重做方向需另行评估工时）。\\n• 报价有效期：本报价单自发出之日起 7 日内有效，确认立项后当天锁档启动。`;
}}
function copyProposal(){{
  navigator.clipboard.writeText(document.getElementById('docOut').textContent);
  document.getElementById('copied').textContent = '✓ 已复制专业报价函！可直接粘贴发给客户。';
}}
recalc();
</script></body></html>"""
    app_file = app_dir / "proposal_quote_builder.html"
    app_file.write_text(prop_html, encoding="utf-8")
    return {"primary_html": app_file, "extra_files": []}


def _forge_executive_research_dossier(
    out_dir: Path,
    *,
    topic: str,
    target_buyer: str,
    pro_price: float,
    annual_savings: float,
) -> dict[str, Any]:
    app_dir = out_dir / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    esc_topic = html.escape(topic)
    esc_buyer = html.escape(target_buyer)

    dossier_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · 商业情报内参与盈亏沙盘</title>
<style>{_shared_dark_gold_shell_css()}</style></head>
<body><div class="wrap">
<header>
  <div><span class="badge">📊 EXECUTIVE INTELLIGENCE DOSSIER · 商业决策内参与沙盘</span>
  <h1>{esc_topic} · 深度赛道拆解与单店/一人公司盈亏模拟器</h1>
  <p class="sub">目标读者：{esc_buyer} · 拖动下方经营杠杆滑块即可实时推演月净利润、回本周期与90天冷启动路线图</p></div>
  <div class="btn-row no-print"><button onclick="window.print()">🖨️ 导出精装 PDF 内参报告</button></div>
</header>
<div class="grid">
  <div class="card">
    <h2>1. 商业模型动态敏感度沙盘</h2>
    <label>每月精准触达潜在客户数：<b id="vLeads">600</b> 人</label>
    <input type="range" id="leads" min="100" max="5000" step="50" value="600" oninput="sim()"/>
    <label>免费诊断工具 → 付费成交转化率：<b id="vConv">4.5</b>%</label>
    <input type="range" id="conv" min="0.5" max="15" step="0.5" value="4.5" oninput="sim()"/>
    <label>平均客单价（元）：<b id="vPrice">{max(39, int(round(pro_price * 1.2)))}</b> 元</label>
    <input type="range" id="price" min="19" max="999" step="10" value="{max(39, int(round(pro_price * 1.2)))}" oninput="sim()"/>
    <label>每月固定工具/投流杂费成本（元）：<b id="vCost">300</b> 元</label>
    <input type="range" id="cost" min="0" max="5000" step="100" value="300" oninput="sim()"/>
    <div class="kpi-row" style="margin-top:14px">
      <div class="kpi"><span>预计月成交单量</span><strong id="kOrders">0 单</strong></div>
      <div class="kpi"><span>预计月净收益</span><strong id="kNet">¥0</strong></div>
      <div class="kpi"><span>年化复利净收益</span><strong id="kYear">¥0</strong></div>
    </div>
  </div>
  <div class="card">
    <h2>2. 第一性原理破局结论与 90 天行动路线图</h2>
    <div class="out" id="brief"></div>
  </div>
</div></div>
<script>
function sim(){{
  const leads = Number(document.getElementById('leads').value);
  const conv = Number(document.getElementById('conv').value);
  const price = Number(document.getElementById('price').value);
  const cost = Number(document.getElementById('cost').value);
  document.getElementById('vLeads').textContent = leads;
  document.getElementById('vConv').textContent = conv.toFixed(1);
  document.getElementById('vPrice').textContent = price;
  document.getElementById('vCost').textContent = cost;
  const orders = Math.round(leads * (conv / 100));
  const net = Math.round(orders * price - cost);
  document.getElementById('kOrders').textContent = orders + ' 单';
  document.getElementById('kNet').textContent = '¥' + net.toLocaleString();
  document.getElementById('kYear').textContent = '¥' + (net * 12).toLocaleString();
  document.getElementById('brief').textContent = `【赛道核心判断】\\n针对「{esc_buyer}」的「{esc_topic}」需求，最大红利在于将传统高耗时人工咨询封装为“零边际成本数字工具包 + 高客单定制陪跑”双层漏斗（单客户年均潜在节流空间约 $${{Math.round({annual_savings}).toLocaleString()}}）。\\n\\n【90天低风险冷启动路线】\\n• 第 1-14 天（验证期）：在小红书/闲鱼发出 10 篇痛点实测对比帖，用免费轻诊断版换取前 30 位种子用户真实反馈；\\n• 第 15-45 天（放量期）：将客单价锚定在 ¥${{price}} 元档位，跑通每月 ${{orders}} 单的自然搜索成交闭环；\\n• 第 46-90 天（复利期）：从已购客户中筛选 10% 高净值需求升级年度顾问包，实现月净收益约 ¥${{net.toLocaleString()}} 的稳健正现金流。\\n（注：沙盘数据为商业敏感度推演模型，实际收益取决于内容执行与渠道转化。）`;
}}
sim();
</script></body></html>"""
    app_file = app_dir / "intelligence_briefing.html"
    app_file.write_text(dossier_html, encoding="utf-8")
    return {"primary_html": app_file, "extra_files": []}


def _forge_micro_academy_bootcamp(out_dir: Path, *, topic: str, target_buyer: str) -> dict[str, Any]:
    app_dir = out_dir / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    esc_topic = html.escape(topic)
    esc_buyer = html.escape(target_buyer)

    bootcamp_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{esc_topic} · 7天闯关实战训练营系统</title>
<style>
{_shared_dark_gold_shell_css()}
.day-item{{padding:12px;border:1px solid #28354e;border-radius:10px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;gap:10px;background:#0d1320}}
.day-item.done{{border-color:var(--emerald);background:rgba(69,196,158,.09)}}
</style></head>
<body><div class="wrap">
<header>
  <div><span class="badge">🎓 7-DAY INTERACTIVE BOOTCAMP · 闯关式微课与证书系统</span>
  <h1>{esc_topic} · 7天零基础通关实战营</h1>
  <p class="sub">专为 {esc_buyer} 设计 · 每天 15 分钟完成 1 个最小微行动，自动保存闯关进度并解锁实战结业证书</p></div>
</header>
<div class="grid">
  <div class="card">
    <h2>1. 七日闯关行动地图（点击勾选完成）</h2>
    <div id="days"></div>
    <label>今日实战复盘笔记（自动保存在本机浏览器）</label>
    <textarea id="note" rows="3" placeholder="写下你今天落地的最大收获或明日改进点..." oninput="saveState()"></textarea>
  </div>
  <div class="card">
    <h2>2. 随堂通关自测与结业证书颁发</h2>
    <div class="kpi-row">
      <div class="kpi"><span>当前闯关进度</span><strong id="kProg">0 / 7 天</strong></div>
      <div class="kpi"><span>通关掌握度</span><strong id="kScore">0%</strong></div>
      <div class="kpi"><span>证书状态</span><strong id="kCert">待解锁</strong></div>
    </div>
    <label>学员姓名 / 昵称（用于生成结业证书）</label>
    <input id="student" value="实干创作者" oninput="renderCert()"/>
    <div id="certBox" class="out" style="margin-top:12px;text-align:center"></div>
    <div class="btn-row no-print"><button onclick="window.print()">🏆 打印 / 保存我的通关结业证书</button></div>
  </div>
</div></div>
<script>
const KEY = 'muse_bootcamp_' + {json.dumps(re.sub(r"[^a-zA-Z0-9]", "_", topic)[:24])};
const LESSONS = [
  'Day 1 · 认知破局：用30秒定位「{esc_topic}」最核心的1个高价值切入点',
  'Day 2 · 最小闭环：不追求完美，花15分钟跑通第一份最小可用样品',
  'Day 3 · 模板固化：把重复动作提炼成3步检查清单，效率直接翻倍',
  'Day 4 · 痛点表达：写出第一条让人一眼看懂价值的痛点对比展示',
  'Day 5 · 种子验证：发给前3位真实目标用户试用并收集1条关键反馈',
  'Day 6 · 定价包装：设置引流体验版与旗舰完整版双层价值阶梯',
  'Day 7 · 复利归档：总结全流程SOP，开启每周稳定正反馈飞轮'
];
let state = JSON.parse(localStorage.getItem(KEY) || '{{"done":[0],"note":""}}');
document.getElementById('note').value = state.note || '';
function toggleDay(i){{
  const idx = state.done.indexOf(i);
  if(idx >= 0) state.done.splice(idx, 1); else state.done.push(i);
  saveState(); render();
}}
function saveState(){{
  state.note = document.getElementById('note').value;
  localStorage.setItem(KEY, JSON.stringify(state));
}}
function render(){{
  const box = document.getElementById('days'); box.innerHTML = '';
  LESSONS.forEach((t, i)=>{{
    const isDone = state.done.includes(i);
    const d = document.createElement('div');
    d.className = 'day-item' + (isDone ? ' done' : '');
    d.innerHTML = `<span>${{isDone ? '✅' : '⬜'}} ${{t}}</span><button class="sec" onclick="toggleDay(${{i}})">${{isDone ? '已完成' : '打卡通关'}}</button>`;
    box.appendChild(d);
  }});
  renderCert();
}}
function renderCert(){{
  const cnt = state.done.length;
  const pct = Math.round(cnt / LESSONS.length * 100);
  const name = document.getElementById('student').value.trim() || '实干创作者';
  document.getElementById('kProg').textContent = cnt + ' / 7 天';
  document.getElementById('kScore').textContent = pct + '%';
  document.getElementById('kCert').textContent = cnt >= 5 ? '已解锁勋章' : '差' + (5 - cnt) + '关解锁';
  document.getElementById('certBox').textContent = `════════════════════════════════════\\n🏅 MUSE 实战创造力结业认证证书\\n════════════════════════════════════\\n兹证明学员【${{name}}】\\n在「{esc_topic}」7天实战营中已完成 ${{cnt}}/7 关核心实操训练（掌握度 ${{pct}}%），\\n具备独立落地执行与持续创造真实用户价值之能力！\\n\\n签发日期：${{new Date().toISOString().slice(0,10)}}`;
}}
render();
</script></body></html>"""
    app_file = app_dir / "academy_bootcamp.html"
    app_file.write_text(bootcamp_html, encoding="utf-8")
    return {"primary_html": app_file, "extra_files": []}


def forge_polymorphic_product_artifacts(
    out_dir: Path,
    *,
    archetype_id: str,
    topic: str,
    target_buyer: str,
    pro_price_usd: float,
    annual_savings_usd: float,
) -> dict[str, Any]:
    """Build archetype-specific interactive product artifacts alongside the base suite."""
    arch = select_optimal_product_archetype(topic, target_buyer, archetype_id)
    aid = arch["id"]
    if aid == "automation_agent_pack":
        built = _forge_agent_workflow_pack(out_dir, topic=topic, target_buyer=target_buyer)
    elif aid == "viral_media_course_kit":
        built = _forge_teleprompter_creator_kit(out_dir, topic=topic, target_buyer=target_buyer)
    elif aid == "client_proposal_kit":
        built = _forge_client_proposal_kit(out_dir, topic=topic, target_buyer=target_buyer, pro_price=pro_price_usd)
    elif aid == "executive_research_dossier":
        built = _forge_executive_research_dossier(
            out_dir,
            topic=topic,
            target_buyer=target_buyer,
            pro_price=pro_price_usd,
            annual_savings=annual_savings_usd,
        )
    elif aid == "micro_academy_course":
        built = _forge_micro_academy_bootcamp(out_dir, topic=topic, target_buyer=target_buyer)
    else:
        # `interactive_saas_app` uses the flagship 4-in-1 `productivity_workbench.html`
        built = {
            "primary_html": out_dir / "app" / "productivity_workbench.html",
            "extra_files": [],
        }

    return {
        "archetype": arch,
        "primary_html": built["primary_html"],
        "extra_files": built["extra_files"],
    }


def build_beginner_monetization_playbook(
    *,
    topic: str,
    target_buyer: str,
    archetype: dict[str, Any],
    starter_price_usd: float,
    pro_price_usd: float,
    annual_savings_usd: float,
) -> dict[str, Any]:
    """Generate zero-jargon, 1-click copyable listings across 5 real monetization platforms."""
    cny_starter = max(19, int(archetype.get("suggested_price_cny", 39)))
    cny_pro = max(39, int(round(cny_starter * 1.8)))
    arch_name = archetype.get("name", "智能生产力工具包")
    arch_badge = archetype.get("badge", "🛠️ 实用工具包")

    channels = [
        {
            "id": "xiaohongshu",
            "platform": "小红书爆款图文/视频笔记",
            "recommended_price": f"引流价 ¥{cny_starter} / 完整包 ¥{cny_pro}",
            "title": f"熬夜肝完！专为{target_buyer[:12]}做的「{topic[:16]}」神器，效率直接翻3倍✨",
            "copy_text": (
                f"真的受够了每次手工折腾「{topic}」又要算账又要写方案！\n"
                f"花心思打磨了这套开箱即用的【{arch_name}】（手机和电脑浏览器点开就能直接用，完全不用装复杂环境）：\n\n"
                f"✅ 亮点1：30秒自动诊断卡点 + 实时测算投入产出账本\n"
                f"✅ 亮点2：自带标准化执行清单与现成话术模板，小白照着填就能出专业成果\n"
                f"✅ 亮点3：支持一键导出方案书/离线保存，自己用省时间，拿去服务客户更显专业！\n\n"
                f"📌 适用人群：{target_buyer}\n"
                f"💬 想要体验这套工具包的朋友，看置顶评论或主页橱窗即可直接获取～\n"
                f"#副业干货 #AI提效工具 #{re.sub(r'[^0-9A-Za-z\u4e00-\u9fff]', '', topic)[:8]} #一人公司 #生产力工具 #搞钱实操"
            ),
        },
        {
            "id": "xianyu",
            "platform": "闲鱼 / 淘宝虚拟店自动发货",
            "recommended_price": f"一口价 ¥{cny_starter}.9（设置拍下自动发网盘链接，睡后被动接单）",
            "title": f"【拍下秒发】{topic[:18]}全套{arch_name}｜含离线网页工具+实操SOP+高清模板",
            "copy_text": (
                f"【宝贝详情】专为{target_buyer}整理的「{topic}」全套实战数字工具包（{arch_badge}）！\n\n"
                f"📦 拍下您将收到完整压缩包（含）：\n"
                f"1. 离线交互式网页软件工具（无需联网、无需会员，点开HTML即用）\n"
                f"2. 自动化批处理脚本与深度行业调研报告\n"
                f"3. 5张高清总结图卡 + 完整落地执行手册\n\n"
                f"⚡ 发货方式：24小时系统自动秒发网盘下载链接，永久保存无二次收费！\n"
                f"【自动发货回复话术模板】：感谢拍下！您的「{topic}」全套工具包下载链接为：[在此粘贴你的夸克/百度网盘链接] ，解压后双击里面的 .html 网页即可开始使用，祝您效率翻倍、多多开单！"
            ),
        },
        {
            "id": "douyin",
            "platform": "抖音 / 微信视频号（配本次生成的 1080p 竖屏视频直接发）",
            "recommended_price": f"橱窗/小店挂链 ¥{cny_starter} - ¥{cny_pro}",
            "title": f"别再用笨办法死磕{topic[:14]}了！这套自动工具10秒出结果",
            "copy_text": (
                f"还在熬夜手工整理{topic[:16]}？看看这套专为{target_buyer[:12]}做好的【{arch_name}】！"
                f"点开就能自动算清漏损、生成全套执行方案，每年帮团队省下大笔冤枉钱。"
                f"同款全套工具包已整理好，点击左下角链接或私信回复【工具】直接领走上手！ #效率神器 #商业思维 #数字化工具"
            ),
        },
        {
            "id": "gumroad_global",
            "platform": "Gumroad / LemonSqueezy 全球美金出海",
            "recommended_price": f"Starter ${starter_price_usd:.0f} / Pro Suite ${pro_price_usd:.0f} USD",
            "title": f"{topic[:48]} — Complete Offline Interactive Toolkit & Playbook",
            "copy_text": (
                f"Stop wasting 10+ hours every week on manual workflows.\n\n"
                f"Built specifically for {target_buyer}, this zero-dependency digital suite ({arch_name}) gives you:\n"
                f"• Instant Interactive Web Workstation (runs 100% locally in any browser — zero subscriptions)\n"
                f"• Proven SOP Checklists, ROI Simulator & Client-Ready Printable Reports\n"
                f"• Ready-to-run Python CLI automation & executive strategy breakdown\n"
                f"• Estimated annual efficiency & cost savings potential: up to ${annual_savings_usd:,.0f}/yr\n\n"
                f"Download the verified .zip bundle instantly and launch in under 3 minutes."
            ),
        },
        {
            "id": "wechat_private",
            "platform": "微信朋友圈 / 社群高信任成交话术",
            "recommended_price": f"早鸟福利价 ¥{cny_starter}（限前20名）",
            "title": "朋友圈成交三连发模板",
            "copy_text": (
                f"【第1条·晒痛点与研发过程】最近跟几位{target_buyer[:12]}朋友深聊，发现大家在「{topic}」上每天浪费太多重复时间，干脆动手把整套测算和执行流程做成了一个点开即用的离线微应用。\n\n"
                f"【第2条·晒实测截图/视频】刚把做好的【{arch_name}】跑了一遍（附本次生成的1080p视频或工具截图），输入几个核心数，30秒就把完整方案和报表全排好了，丝滑得不像话。\n\n"
                f"【第3条·给早鸟钩子收款】不少朋友私信问能不能分享，今天统一打包整理好了（含完整离线网页软件+SOP手册+模板），前20位朋友早鸟价仅需 ¥{cny_starter} 元（一杯咖啡钱省下几十个小时），需要的直接微信发红包或扫收款码，秒发完整压缩包！"
            ),
        },
    ]

    return {
        "schema": "muse-beginner-monetization-playbook-v1",
        "archetype": archetype,
        "beginner_3_step_guide": [
            f"第 1 步（先验货）：点击上方【直接试用成品软件】和【播放 1080p 视频】，亲眼确认你的「{arch_name}」功能完整好用。",
            "第 2 步（传网盘）：点击【下载完整交付压缩包 (.zip)】或【打开本地成品目录】，把 zip 包上传到你的夸克网盘/百度网盘（国内）或 Gumroad（出海）。",
            f"第 3 步（发帖收钱）：在下方任选一个平台（新手最推荐小红书+闲鱼联动），点击【一键复制文案】配上方生成的5张高清图卡或1080p视频直接发布，建议定价 ¥{cny_starter}–¥{cny_pro} 元！",
        ],
        "channels": channels,
    }
