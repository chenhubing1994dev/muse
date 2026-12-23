"""Life-demand scenario engine for Muse (holiday / relationship_gift / hobby_monetize).

Zero third-party dependencies. Provides high-repeat practical scenario templates
that stay healthy, grounded, non-preachy, and free of fabricated product prices
or revenue guarantees. Outputs plug directly into ``run_omni_create_and_monetize()``.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Mapping

SCHEMA_VERSION = "muse.life_demand_scenarios.v1"

# Key 2026-2027 Gregorian & commonly used commercial/cultural calendar milestones.
# Traditional lunar dates use their verified 2026/2027 Gregorian equivalents.
_HOLIDAY_CALENDAR_2026_2027: tuple[dict[str, str], ...] = (
    {"date": "2026-12-25", "name": "圣诞节", "angle": "年末心意礼单 + 温暖陪伴仪式感"},
    {"date": "2027-01-01", "name": "元旦", "angle": "新年最小行动清单 + 年终轻复盘"},
    {"date": "2027-02-06", "name": "春节", "angle": "返乡伴手礼 + 家庭团聚沟通避坑"},
    {"date": "2027-02-14", "name": "情人节", "angle": "不踩雷心意表达 + 半天约会动线"},
    {"date": "2027-03-08", "name": "38 节", "angle": "实用悦己好物 + 省心生活效率升级"},
    {"date": "2027-05-09", "name": "母亲节", "angle": "真正省心的礼物方向 + 陪伴时间表"},
    {"date": "2027-06-18", "name": "618", "angle": "刚需囤货避坑清单 + 理性比价表"},
    {"date": "2027-06-20", "name": "父亲节", "angle": "务实耐用好物方向 + 轻松家宴安排"},
    {"date": "2027-08-08", "name": "七夕", "angle": "纪念日轻策划 + 走心手写卡片文案"},
    {"date": "2027-09-15", "name": "中秋节", "angle": "送客户/长辈体面礼单 + 简短祝福语"},
    {"date": "2027-11-11", "name": "双11", "angle": "需求分级清单 + 商家节点活动排期"},
    {"date": "2027-12-25", "name": "圣诞节", "angle": "年末心意礼单 + 温暖陪伴仪式感"},
)

_HOBBY_PRESETS: dict[str, dict[str, Any]] = {
    "咖啡": {
        "audience": "想在家做出好喝咖啡、又不想乱买设备的上班族新手",
        "pitfalls": ["一上来买太贵的半自动机器却不重视磨豆机", "只抄水温参数不记录豆子烘焙度", "忽视日常清洁导致风味发杂"],
        "lead_guide": "《新手 1 页手冲/意式避坑速查卡》（占位）",
    },
    "摄影": {
        "audience": "买了相机却总拍灰片、想用手机或入门机出片的普通记录者",
        "pitfalls": ["只纠结机身参数不练光线与构图", "原片堆满硬盘缺乏整理筛选流程", "过度套重滤镜掩盖曝光问题"],
        "lead_guide": "《出门就能用的 6 种光线构图对照表》（占位）",
    },
    "露营": {
        "audience": "想带家人或朋友轻松周末过夜、怕装备踩坑的轻露营新手",
        "pitfalls": ["买了一堆网红装饰件却漏掉睡垫保暖", "出发前没按清单点检配件", "忽视天气与营地撤离规则"],
        "lead_guide": "《两人周末轻露营防漏点检清单》（占位）",
    },
    "钓鱼": {
        "audience": "刚入坑野钓或路亚、想少空军少花冤枉钱的入门钓友",
        "pitfalls": ["盲目囤大量冷门饵料", "不记天气气压与作钓水域规律", "忽略基础防晒与安全装备"],
        "lead_guide": "《新手出钓前装备精简与复盘卡》（占位）",
    },
    "烘焙": {
        "audience": "想在家庭小烤箱里稳定做出好吃点心的零基础爱好者",
        "pitfalls": ["不买电子秤只靠感觉估算克重", "没摸清自家烤箱实际温差", "一次挑战过多高难度配方"],
        "lead_guide": "《家庭烘焙失败原因速查与基础配比卡》（占位）",
    },
    "养宠": {
        "audience": "刚接猫狗回家、希望科学省心照护的年轻铲屎官",
        "pitfalls": ["凭经验盲目喂食人类食物", "忽略定期体检与健康记录", "买过多华而不实的玩具与用品"],
        "lead_guide": "《新手养宠 30 天日常护理与物品分级表》（占位）",
    },
}


def _parse_ref_date(reference_date: str | date | datetime | None) -> date:
    if isinstance(reference_date, datetime):
        return reference_date.date()
    if isinstance(reference_date, date):
        return reference_date
    if isinstance(reference_date, str) and reference_date.strip():
        return date.fromisoformat(reference_date.strip()[:10])
    return date.today()


def list_upcoming_holidays(
    reference_date: str | date | datetime | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return upcoming key milestones sorted by days_until (>= 0)."""
    ref = _parse_ref_date(reference_date)
    items: list[dict[str, Any]] = []
    for entry in _HOLIDAY_CALENDAR_2026_2027:
        d = date.fromisoformat(entry["date"])
        delta = (d - ref).days
        if delta < 0:
            continue
        items.append(
            {
                "date": entry["date"],
                "name": entry["name"],
                "days_until": delta,
                "angle": entry["angle"],
                "countdown_label": "就是今天" if delta == 0 else f"还有 {delta} 天",
            }
        )
    items.sort(key=lambda x: (x["days_until"], x["date"]))
    return items[: max(1, int(limit))]


def _build_holiday_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    ref = _parse_ref_date(params.get("reference_date"))
    req_name = str(params.get("holiday_name") or params.get("keyword") or "").strip()
    req_date = str(params.get("date") or "").strip()

    chosen: dict[str, Any] | None = None
    upcoming = list_upcoming_holidays(ref, limit=12)
    if req_name:
        for h in upcoming:
            if req_name.lower() in h["name"].lower() or h["name"].lower() in req_name.lower():
                chosen = h
                break
    if chosen is None and req_date:
        try:
            d = date.fromisoformat(req_date[:10])
            delta = (d - ref).days
            chosen = {
                "date": d.isoformat(),
                "name": req_name or "自定义重要节点",
                "days_until": max(0, delta),
                "angle": "提前 7 天节奏预热 + 走心表达与实用清单",
                "countdown_label": f"还有 {delta} 天" if delta > 0 else ("就是今天" if delta == 0 else "已过期"),
            }
        except ValueError:
            chosen = None
    if chosen is None:
        chosen = upcoming[0] if upcoming else {
            "date": ref.isoformat(),
            "name": req_name or "近期节点",
            "days_until": 7,
            "angle": "提前 7 天预热 + 刚需清单",
            "countdown_label": "倒计时 7 天",
        }

    h_name = chosen["name"]
    countdown_topics = [
        {"day": "D-7", "topic": f"{h_name}准备清单：最容易被忽略的 3 件小事", "goal": "收藏引流"},
        {"day": "D-6", "topic": f"不同预算怎么选{h_name}心意（不盲目跟风）", "goal": "降低决策成本"},
        {"day": "D-5", "topic": f"{h_name}避坑指南：这 3 类冲动消费最易闲置", "goal": "建立信任"},
        {"day": "D-4", "topic": f"给忙碌人的{h_name}省时方案：30 分钟搞定安排", "goal": "强刚需触达"},
        {"day": "D-3", "topic": f"{h_name}走心祝福与手写卡片文案模板（直接抄）", "goal": "高转发"},
        {"day": "D-2", "topic": f"{h_name}商家/创作者最后 48 小时核对表", "goal": "紧迫感收口"},
        {"day": "D-1", "topic": f"{h_name}明日提醒：提前确认时间、配送与心意细节", "goal": "防忘闭环"},
    ]
    blessings = {
        "client": f"{h_name}将至，感谢这段时间的信任与配合。祝您与家人平安顺遂，节奏从容。",
        "family": f"{h_name}快乐，忙归忙别忘了好好吃饭早点休息，抽空一起吃顿热乎饭。",
        "friend_partner": f"{h_name}快乐。这一年谢谢你一直在旁边，今天把手机放下，专心过点舒服的时间。",
    }
    merchant_schedule = [
        {"stage": "预热期（D-7 ~ D-5）", "action": "释放需求清单与选购标准，收集评论区真实偏好"},
        {"stage": "主推期（D-4 ~ D-2）", "action": "上线明确交付内容与真实定价（禁止虚构原价或限量）"},
        {"stage": "收口期（D-1 ~ D0）", "action": "发送防忘提醒、祝福文案与物流/交付截止时间说明"},
    ]
    reminders = [
        f"核对物流与自提截止时间，避免 {h_name} 当天无法送达",
        "提前准备 2-3 条不同关系层的祝福语，不群发千篇一律的模板",
        "确认真实售价与售后规则后再发活动链接",
    ]
    return {
        "scenario_type": "holiday",
        "topic": f"{h_name}（{chosen['date']}）倒计时 7 天营销与祝福全案",
        "hook_angle": f"{chosen['countdown_label']} · {chosen['angle']}",
        "summary": f"{h_name}（{chosen['countdown_label']}）· 7 天选题 + 3 档祝福 + 商家排期",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.holiday",
            "milestone": chosen,
            "countdown_7d_topics": countdown_topics,
            "blessing_templates": blessings,
            "merchant_schedule": merchant_schedule,
            "anti_forget_reminders": reminders,
            "honesty_note": "节点日期基于 2026-2027 常见公历与已换算农历节日，活动定价与库存请以实际业务为准。",
        },
    }


def _build_relationship_gift_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    raw_target = str(params.get("recipient") or params.get("keyword") or "伴侣/女友").strip()
    occasion = str(params.get("occasion") or "纪念日 / 节日表达").strip()
    interests = str(params.get("interests") or "日常实用、轻松体验").strip()
    budget_tier = str(params.get("budget_tier") or "按自身预算分三档（占位）").strip()

    gift_tiers = [
        {
            "tier": "轻心意档（实用不压迫）",
            "direction": f"围绕「{interests}」选一件每天都会用到的小物件（如高品质日常消耗品或定制小物）",
            "placeholder_brand_or_link": "待替换为真实核验店铺/商品链接",
            "price_note": "占位区间：请填入你的实际预算",
            "is_placeholder": True,
        },
        {
            "tier": "进阶体验档（制造共同记忆）",
            "direction": "与其买易闲置摆件，不如安排一次双人体验（手作课、私厨晚餐、短途漫步或摄影记录）",
            "placeholder_brand_or_link": "待替换为真实预约门店/体验链接",
            "price_note": "占位区间：请填入你的实际预算",
            "is_placeholder": True,
        },
        {
            "tier": "长期贴心档（解决高频小麻烦）",
            "direction": "挑一件对方一直嫌贵没舍得换、但能明显提升日常舒适度的刚需用品，保留小票与退换说明",
            "placeholder_brand_or_link": "待替换为真实官方旗舰店链接",
            "price_note": "占位区间：请填入你的实际预算",
            "is_placeholder": True,
        },
    ]
    handwritten_card = (
        f"这段时间看你一直在忙，一直想找个由头好好谢谢你。{occasion}准备了这点小心意，"
        f"不是为了形式，就是希望你每天用得顺手、心情轻松。往后的日子继续慢慢走，有需要随时叫我。"
    )
    half_day_route = [
        {"slot": "14:00 - 15:00", "plan": "安静咖啡馆 / 散步开场，先放下工作聊最近开心的小事"},
        {"slot": "15:00 - 17:00", "plan": "完成一件低压力互动体验（看展 / 手作 / 公园拍照），不赶场"},
        {"slot": "17:30 - 19:00", "plan": "吃提前预订好的口碑餐厅，趁放松气氛递上礼物与手写卡"},
        {"slot": "19:30 收尾", "plan": "顺路散步回家，留出 10 分钟总结今天最喜欢的瞬间"},
    ]
    avoid_list = [
        "避免在没确认尺码、口味或过敏史时盲买贴身/入口礼物",
        "避免临时抱佛脚买廉价凑单礼盒，真诚比堆数量重要",
        "约会避免全天排满打卡点，留白才能好好说话",
    ]
    return {
        "scenario_type": "relationship_gift",
        "topic": f"给「{raw_target}」的{occasion}不踩雷送礼与约会方案",
        "hook_angle": f"围绕「{interests}」三档实用礼物方向 + 省心半天动线",
        "summary": f"{raw_target} · 3 档礼单 + 手写卡 + 半天动线",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.relationship_gift",
            "recipient": raw_target,
            "occasion": occasion,
            "interests": interests,
            "budget_tier": budget_tier,
            "gift_directions": gift_tiers,
            "handwritten_card_copy": handwritten_card,
            "half_day_date_route": half_day_route,
            "communication_avoid_list": avoid_list,
            "honesty_note": "本清单仅提供礼物方向与沟通框架，不含虚构品牌报价或推广链接。",
        },
    }


def _build_hobby_monetize_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    hobby = str(params.get("hobby") or params.get("keyword") or "咖啡").strip()
    preset = _HOBBY_PRESETS.get(hobby)
    if preset:
        audience = preset["audience"]
        pitfalls = list(preset["pitfalls"])
        lead_guide = preset["lead_guide"]
    else:
        audience = f"刚接触「{hobby}」、想少走弯路少花冤枉钱的入门爱好者"
        pitfalls = [
            f"一上来追高价器材，没先用最低成本验证自己是否长期喜欢「{hobby}」",
            "看了很多碎片教程，但缺少按顺序执行的点检表",
            "只输出自嗨过程，没站在新手角度解释「第一步怎么做」",
        ]
        lead_guide = f"《{hobby}新手 1 页避坑与起步清单》（占位）"

    growth_7d_topics = [
        {"day": "D1", "topic": f"如果重来一次，玩「{hobby}」我绝对不会买的第一件东西", "angle": "省钱避坑"},
        {"day": "D2", "topic": f"给零基础的「{hobby}」最低成本起步方案", "angle": "降低门槛"},
        {"day": "D3", "topic": f"新手最常犯的 3 个「{hobby}」误区与 1 分钟自检", "angle": "纠偏干货"},
        {"day": "D4", "topic": f"我每周固定复用的「{hobby}」准备清单", "angle": "可收藏工具"},
        {"day": "D5", "topic": f"实录一次从准备到复盘的「{hobby}」真实流程", "angle": "真实感建立"},
        {"day": "D6", "topic": f"评论区高频问答：关于「{hobby}」新手最关心的 3 件事", "angle": "互动选题"},
        {"day": "D7", "topic": f"整理好了：适合入门者的「{hobby}」速查表（引流钩子）", "angle": "线索承接"},
    ]
    monetization_ladder = [
        {
            "level": "L1 · 入门指南",
            "product": lead_guide,
            "role": "低门槛信任建立与私域引流",
            "placeholder_price_note": "免费或极低价引流（待填真实定价）",
            "is_placeholder": True,
        },
        {
            "level": "L2 · 工具清单",
            "product": f"{hobby}系统避坑清单 + 点检表 CSV + 选型对比卡",
            "role": "核心标准化数字产品，可复用交付",
            "placeholder_price_note": "占位定价：待根据交付深度填写单次买断价",
            "is_placeholder": True,
        },
        {
            "level": "L3 · 轻陪跑服务",
            "product": f"{hobby} 1v1 选型诊断 / 入门起步陪跑（按周答疑）",
            "role": "高客单定制服务，验证真实付费需求",
            "placeholder_price_note": "占位定价：待按实际投入工时填写报价",
            "is_placeholder": True,
        },
    ]
    return {
        "scenario_type": "hobby_monetize",
        "topic": f"「{hobby}」爱好变现路线：7 天涨粉选题与三级产品化",
        "hook_angle": f"面向{audience}，先避坑后清单化承接",
        "summary": f"{hobby} · 7 天涨粉选题 + 避坑 + 三级变现（占位价）",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.hobby_monetize",
            "hobby": hobby,
            "target_audience": audience,
            "beginner_pitfalls": pitfalls,
            "growth_7d_topics": growth_7d_topics,
            "monetization_ladder": monetization_ladder,
            "honesty_note": "本方案聚焦可验证的小步产品化路线，不承诺具体涨粉量或收入金额。",
        },
    }


def build_scenario_brief_seed(
    scenario_type: str,
    params: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a normalized ``topic`` / ``hook_angle`` / ``scenario_payload`` seed."""
    stype = str(scenario_type or "").strip().lower()
    p = dict(params or {})
    if stype == "holiday":
        return _build_holiday_scenario(p)
    if stype in {"relationship_gift", "gift", "date"}:
        return _build_relationship_gift_scenario(p)
    if stype in {"hobby_monetize", "hobby"}:
        return _build_hobby_monetize_scenario(p)
    raise ValueError(f"unsupported scenario_type: {scenario_type!r}")
