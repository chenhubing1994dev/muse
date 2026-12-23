"""Life-demand scenario engine for Muse (holiday / relationship_gift / hobby_monetize).

Zero third-party dependencies. Provides high-repeat practical scenario templates
that stay healthy, grounded, non-preachy, and free of fabricated product prices
or revenue guarantees. Outputs plug directly into ``run_omni_create_and_monetize()``.
"""
from __future__ import annotations

import json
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


# Approximate Gregorian dates for the 24 solar terms (late 2026 & full 2027)
# used only as a zero-dependency fallback when lunar_python / tyme4py are absent.
_SOLAR_TERMS_2026_2027: tuple[tuple[str, str], ...] = (
    ("2026-12-07", "大雪"),
    ("2026-12-22", "冬至"),
    ("2027-01-05", "小寒"),
    ("2027-01-20", "大寒"),
    ("2027-02-04", "立春"),
    ("2027-02-19", "雨水"),
    ("2027-03-06", "惊蛰"),
    ("2027-03-21", "春分"),
    ("2027-04-05", "清明"),
    ("2027-04-20", "谷雨"),
    ("2027-05-06", "立夏"),
    ("2027-05-21", "小满"),
    ("2027-06-06", "芒种"),
    ("2027-06-21", "夏至"),
    ("2027-07-07", "小暑"),
    ("2027-07-23", "大暑"),
    ("2027-08-07", "立秋"),
    ("2027-08-23", "处暑"),
    ("2027-09-08", "白露"),
    ("2027-09-23", "秋分"),
    ("2027-10-08", "寒露"),
    ("2027-10-23", "霜降"),
    ("2027-11-07", "立冬"),
    ("2027-11-22", "小雪"),
    ("2027-12-07", "大雪"),
    ("2027-12-22", "冬至"),
)

_BUILTIN_LUNAR_FESTIVALS: dict[str, str] = {
    "2026-12-25": "圣诞节（公历）",
    "2027-01-01": "元旦（公历）",
    "2027-02-06": "春节（农历正月初一）",
    "2027-02-20": "元宵节（农历正月十五）",
    "2027-04-05": "清明节",
    "2027-06-09": "端午节（农历五月初五）",
    "2027-08-08": "七夕（农历七月初七）",
    "2027-09-15": "中秋节（农历八月十五）",
    "2027-10-08": "重阳节（农历九月初九）",
}


def resolve_lunar_solar_context(date_str: str | date | datetime | None = None) -> dict[str, Any]:
    """Resolve lunar date, solar term, and holiday/workday status for a date.

    Prefers installed exact libraries (``lunar_python`` / ``tyme4py`` /
    ``chinese_calendar``) and gracefully falls back to the built-in 2026-2027
    solar-term and milestone table when none are installed.
    """
    ref = _parse_ref_date(date_str)
    iso = ref.isoformat()
    engines_used: list[str] = []
    lunar_date: str | None = None
    lunar_festival: str | None = None
    solar_term: str | None = None
    next_solar_term: str | None = None
    next_solar_term_date: str | None = None
    days_to_next_solar_term: int | None = None
    holiday_status: str = "weekend" if ref.weekday() >= 5 else "workday"
    holiday_detail: str | None = None

    # 1) Try lunar_python for exact lunar date / solar term / festival
    try:
        from lunar_python import Solar  # type: ignore[import-not-found]

        solar = Solar.fromYmd(ref.year, ref.month, ref.day)
        lunar = solar.getLunar()
        engines_used.append("lunar_python")
        lunar_date = f"{lunar.getYearInGanZhi()}年{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
        fests = list(lunar.getFestivals() or []) + list(lunar.getOtherFestivals() or [])
        if fests:
            lunar_festival = " / ".join(str(x) for x in fests[:3])
        jq = lunar.getJieQi()
        if jq:
            solar_term = str(jq)
        nxt = lunar.getNextJieQi()
        if nxt is not None:
            next_solar_term = str(nxt.getName())
            ns = nxt.getSolar()
            nd = date(ns.getYear(), ns.getMonth(), ns.getDay())
            next_solar_term_date = nd.isoformat()
            days_to_next_solar_term = (nd - ref).days
    except Exception:
        pass

    # 2) Try tyme4py if lunar_date still missing
    if lunar_date is None:
        try:
            from tyme4py.solar import SolarDay  # type: ignore[import-not-found]

            sd = SolarDay.from_ymd(ref.year, ref.month, ref.day)
            ld = sd.get_lunar_day()
            engines_used.append("tyme4py")
            lunar_date = str(ld)
            term = sd.get_term()
            if term is not None and solar_term is None:
                solar_term = str(term.get_name())
            fest = ld.get_festival()
            if fest is not None and lunar_festival is None:
                lunar_festival = str(fest.get_name())
        except Exception:
            pass

    # 3) Try chinese_calendar for statutory holiday / makeup workday status
    try:
        import chinese_calendar  # type: ignore[import-not-found]

        engines_used.append("chinese_calendar")
        is_holiday, name = chinese_calendar.get_holiday_detail(ref)
        if is_holiday:
            holiday_status = "holiday" if name else "weekend"
            holiday_detail = str(name) if name else None
        else:
            holiday_status = "makeup_workday" if ref.weekday() >= 5 else "workday"
            holiday_detail = str(name) if name else None
    except Exception:
        pass

    # 4) Built-in lightweight fallback for any unresolved fields
    if not next_solar_term or solar_term is None:
        for t_iso, t_name in _SOLAR_TERMS_2026_2027:
            td = date.fromisoformat(t_iso)
            diff = (td - ref).days
            if diff == 0 and solar_term is None:
                solar_term = t_name
            elif diff > 0 and next_solar_term is None:
                next_solar_term = t_name
                next_solar_term_date = t_iso
                days_to_next_solar_term = diff
                break

    if lunar_festival is None and iso in _BUILTIN_LUNAR_FESTIVALS:
        lunar_festival = _BUILTIN_LUNAR_FESTIVALS[iso]

    if not engines_used:
        engine = "builtin_fallback"
        if iso in {"2027-01-01", "2027-02-06", "2027-04-05", "2027-09-15"}:
            holiday_status = "holiday"
            holiday_detail = _BUILTIN_LUNAR_FESTIVALS.get(iso)
    else:
        engine = "+".join(engines_used)

    return {
        "date": iso,
        "engine": engine,
        "lunar_date": lunar_date,
        "lunar_festival": lunar_festival,
        "solar_term": solar_term,
        "next_solar_term": next_solar_term,
        "next_solar_term_date": next_solar_term_date,
        "days_to_next_solar_term": days_to_next_solar_term,
        "holiday_status": holiday_status,
        "holiday_detail": holiday_detail,
        "is_exact": engine != "builtin_fallback",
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
                "lunar_solar_context": resolve_lunar_solar_context(entry["date"]),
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
            "lunar_solar_context": chosen.get("lunar_solar_context") or resolve_lunar_solar_context(chosen["date"]),
            "reference_date_context": resolve_lunar_solar_context(ref),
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




def _build_career_resume_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    role = str(params.get("role") or params.get("keyword") or "产品经理 / 运营").strip()
    experience = str(params.get("experience") or "待填真实年限与行业背景").strip()

    star_template = [
        {"part": "S · 情境（Situation）", "prompt": "当时面临什么业务/团队背景？规模或约束是什么？（填写真实事实，不夸大）"},
        {"part": "T · 任务（Task）", "prompt": "你个人直接负责的目标与交付边界是什么？（区分「团队做」与「我做」）"},
        {"part": "A · 行动（Action）", "prompt": "你做了哪 2-3 个关键决策或推进动作？为什么选这个方案而不是另一个？"},
        {"part": "R · 结果（Result）", "prompt": "客观可验证的结果是什么？（若无精确百分比，用定性事实描述，严禁编造数字）"},
    ]
    interview_qa = [
        {
            "question": f"为什么考虑从当前阶段转向「{role}」？",
            "structure": "过往积累交集 → 当前业务阶段局限 → 与目标岗位的 1-2 个匹配点。",
        },
        {
            "question": "讲一个你推进最难但最终落地的项目。",
            "structure": "直接套用 STAR 模板，重点讲清一次冲突取舍与复盘教训。",
        },
        {
            "question": "如果入职前 90 天要尽快产出价值，你会怎么安排？",
            "structure": "D1-30 摸清现状与对齐指标 → D31-60 跑通 1 个高杠杆闭环 → D61-90 沉淀可复用流程。",
        },
    ]
    jd_checklist = [
        "核对 JD 中重复出现 2 次以上的核心技能词，在简历首屏一一对应",
        "删掉与目标岗位无关的流水账职责，每条经历尽量用「动作 + 产物/结果」表述",
        "逐项自查时间线、项目角色与个人贡献是否经得起追问",
    ]
    salary_scripts = {
        "expectation": "我目前主要看岗位发展空间和职责匹配度；结合市场区间与我的过往经验，期望范围在【待填真实区间】，也想先听听贵司这个岗位的预算范围。",
        "counter_offer": "非常感谢认可，我对团队和方向都很期待。基于岗位实际承担的职责范围，想确认下总包是否有空间调整到【待填目标金额】？",
    }
    return {
        "scenario_type": "career_resume",
        "topic": f"「{role}」求职面试与跳槽谈薪实操包",
        "hook_angle": "STAR 故事结构 + 高频问法拆解 + 稳妥谈薪话术（零虚构履历）",
        "summary": f"{role} · STAR 模板 + JD 自查 + 谈薪话术",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.career_resume",
            "target_role": role,
            "experience_note": experience,
            "star_story_template": star_template,
            "interview_qa_structures": interview_qa,
            "jd_keyword_checklist": jd_checklist,
            "salary_negotiation_scripts": salary_scripts,
            "honesty_note": "本模板不编造虚假薪资、头衔或项目数据，面试前请逐项替换为真实可核验经历。",
        },
    }


def _build_local_biz_promo_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    shop_type = str(params.get("shop_type") or params.get("keyword") or "咖啡店").strip()
    hooks_7d = [
        {"day": "D1", "hook": f"开{shop_type}第 N 年，劝你别再乱花冤枉钱的 1 个细节", "channel": "同城短视频 / 视频号"},
        {"day": "D2", "hook": f"今天帮一位回头客解决的小问题（真实日常实拍）", "channel": "朋友圈 / 小红书同城"},
        {"day": "D3", "hook": f"同样是{shop_type}，为什么老客总爱认准这 3 件事？", "channel": "短视频口播"},
        {"day": "D4", "hook": "到店前提前问清这 2 个点，体验直接省一半时间", "channel": "大众点评 / 朋友圈"},
        {"day": "D5", "hook": "周末预约/排期提醒：提前留位避免白跑一趟", "channel": "微信私域 / 社群"},
        {"day": "D6", "hook": "新手第一次来怎么选最不踩雷？店长直说版", "channel": "图文卡片 / 置顶笔记"},
        {"day": "D7", "hook": "本周老客专属回馈入口（【待填真实活动规则与有效期】）", "channel": "微信私聊 / 社群"},
    ]
    groupbuy_template = {
        "title": f"【占位活动名】{shop_type}新客体验卡 / 组合套餐",
        "price_note": "【待填真实门市价与活动价，严禁虚标原价】",
        "validity": "【待填可用时段与有效期】",
        "rules": "【待填是否需提前预约、是否可叠加其他优惠】",
        "is_placeholder": True,
    }
    reactivation_dm = (
        f"哈喽，有阵子没见你来啦。最近{shop_type}这边上/调了【待填真实新品或服务优化】，"
        "顺手给你留了张老客专享的小福利（【待填真实券面/折扣】，【待填截止日期】内有效）。最近有空路过的话提前跟我说一声就行。"
    )
    review_guide = (
        "如果今天体验还不错，方便的话可以在平台帮我们留句真实评价（不用刻意夸，说说你最喜欢哪一点或哪儿还能改得更好就行），对小店挺有帮助的。"
    )
    return {
        "scenario_type": "local_biz_promo",
        "topic": f"同城「{shop_type}」7 天获客与老客激活全案",
        "hook_angle": "低成本日常实拍钩子 + 老客微信召回 + 真诚评价引导",
        "summary": f"{shop_type} · 7 天同城钩子 + 团购模板 + 老客召回",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.local_biz_promo",
            "shop_type": shop_type,
            "local_hooks_7d": hooks_7d,
            "groupbuy_promo_template": groupbuy_template,
            "dormant_customer_reactivation_dm": reactivation_dm,
            "review_guide_copy": review_guide,
            "honesty_note": "所有活动价格、折扣、券面与有效期均为显式占位符，发布前必须替换为门店真实条款。",
        },
    }


def _build_family_study_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    grade = str(params.get("grade") or params.get("keyword") or "小学高年级 / 初中").strip()
    goal = str(params.get("goal") or "稳住基础、养成自主打卡习惯").strip()

    weekly_schedule = [
        {"day": "周一 ~ 周四", "focus": "先校内作业再 20 分钟薄弱点复盘，留足户外活动与早睡时间"},
        {"day": "周五", "focus": "轻复盘：把本周错题分类整理，不熬夜刷题"},
        {"day": "周六", "focus": "上午集中攻克 1 个专题（45 分钟+休息），下午完全放松运动"},
        {"day": "周日", "focus": "下午 30 分钟准备下周清单与书包，晚上轻松收心"},
    ]
    positive_scripts = [
        {"replace": "「怎么还不去写作业！」", "with": "「你打算先从最轻松的那科开始，还是先花 20 分钟搞定最难的？」"},
        {"replace": "「这么简单的题都能错！」", "with": "「这题卡在哪一步啦？你讲给我听听看，我们一起标个提醒。」"},
        {"replace": "「你看人家考得多好。」", "with": "「这周你比上周更主动开始打卡了，这个节奏很稳。」"},
    ]
    exam_7d_lightening = [
        "D-7 ~ D-5：只回看课本概念与已做过的错题本，不新开整套偏题怪题",
        "D-4 ~ D-2：按考试时间做 1-2 次轻节奏计时练习，其余时间正常作息",
        "D-1：提前装好证件文具、准备常吃食物，保证充足睡眠比多背两页更重要",
    ]
    reward_mechanism = [
        "连续打卡 3 天：孩子自选一次 30 分钟家庭桌游 / 散步 / 听喜欢的故事",
        "连续打卡 7 天：兑换一次周末小活动（公园野餐、博物馆、自选一本课外书）",
        "原则：奖励过程与坚持习惯，不把单一分数作为唯一奖惩标准",
    ]
    return {
        "scenario_type": "family_study",
        "topic": f"「{grade}」家庭学习规划与温和习惯打卡包",
        "hook_angle": f"围绕「{goal}」：用选择权代替催促，用轻复盘代替内耗",
        "summary": f"{grade} · 一周排期 + 正向沟通 + 考前 7 天减负",
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.family_study",
            "grade": grade,
            "goal": goal,
            "weekly_schedule_template": weekly_schedule,
            "positive_communication_scripts": positive_scripts,
            "exam_7d_lightening_checklist": exam_7d_lightening,
            "reward_mechanism": reward_mechanism,
            "honesty_note": "规划以规律作息与可持续习惯为优先，可根据孩子实际情况灵活减量。",
        },
    }




_SOLO_STAGE_PRESETS: dict[str, dict[str, Any]] = {
    "icebreak": {
        "label": "破冰拓圈",
        "topic_tpl": "单身破冰拓圈：{focus}自然社交与开场包",
        "hook": "零油腻、低压力、先展示真实生活再聊共同兴趣",
        "details": {
            "bio_options": [
                "【克制松弛版】平日忙{focus}，周末喜欢散步/喝杯手冲。慢热但真诚，期待遇到能聊到一块的朋友。",
                "【直接清晰版】作息规律、爱收拾屋子也爱探索好吃的。不搞套路，合得来就一起把周末过舒服。",
                "【轻松幽默版】擅长把生活小事排成清单，缺点是对好咖啡和好天气没有抵抗力。",
            ],
            "moments_topics": [
                "一次真实的周末小记录（干净构图 + 一句平实感受）",
                "自己最近在学或坚持的小习惯（展现稳定生活节奏）",
                "一次踩雷或好玩的小日常（比硬凹人设更容易引发自然评论）",
            ],
            "openers": [
                "看到你上次发的那家店/活动，感觉光线和氛围挺舒服的，你去过觉得哪道或哪个时间段最好？",
                "刚看你也在关注这块，顺便问一句——新手入门有没有你觉得最不踩雷的小建议？",
            ],
            "weekend_activities": [
                "同城小型兴趣局（手冲体验 / 城市徒步 / 读书分享会 / 桌游）",
                "先从 2-3 人轻松聚会或公开体验课开始，降低一对一压力",
            ],
        },
    },
    "dating_prep": {
        "label": "约会急救",
        "topic_tpl": "约会急救：{focus}半天动线与不冷场话题卡",
        "hook": "留出松弛空间 + 雨天/冷场备选方案 + 见面后自然收尾",
        "details": {
            "half_day_route": [
                {"slot": "14:00 - 15:00", "plan": "安静、光线好的咖啡馆开场，座位尽量选 90° 或并排减少面试感"},
                {"slot": "15:00 - 17:00", "plan": "轻互动体验（逛小展 / 公园漫步 / 独立书店），边走边聊更自然"},
                {"slot": "17:30 - 19:00", "plan": "提前预订口碑稳定且不用久等的晚餐，控制好整体时长在 3-4 小时"},
            ],
            "backup_plans": {
                "rainy_day": "将公园散步替换为室内美术馆、书店或安静手作体验，提前备一把宽伞",
                "awkward_silence": "直接借眼前环境开启话题（音乐、菜单、店面设计），或提议先走 5 分钟换个场景",
            },
            "topic_cards": [
                "最近有没有哪件很小但让你突然觉得「今天挺值」的事？",
                "如果下个月突然多出 3 天完全自由的假期，你最想怎么度过？",
                "你小时候最喜欢、现在想起来还觉得好笑的一件小事是什么？",
            ],
            "followup_message": "今天挺开心的，跟你聊天很放松。到家记得早点休息，下次要是有空我们再去你刚才提到的那家店。",
        },
    },
    "self_upgrade": {
        "label": "独处搞钱",
        "topic_tpl": "独处搞钱：{focus}30 天微习惯与技能行动包",
        "hook": "先稳精力与形象，再每天 45 分钟推进一个可复用产出",
        "details": {
            "micro_habits_30d": [
                "晚间固定 45 分钟专注做 1 个可沉淀小作品/技能练习（手机放远）",
                "睡前 10 分钟写下明天唯一的 1 件头号任务，减少早上内耗",
                "每周日做一次 15 分钟复盘：哪些动作带来真实反馈，哪些直接砍掉",
            ],
            "energy_and_image": [
                "低成本形象升级：合身基础款 + 干净发型/鞋面 + 规律作息",
                "精力管理优先顺序：睡眠 > 喝水与轻运动 > 信息断食 > 工具折腾",
            ],
            "weekly_side_plan": [
                {"day": "周一 ~ 周二", "task": "梳理自己已会但别人常卡住的 3 个小问题，写成清晰笔记"},
                {"day": "周三 ~ 周四", "task": "把其中一个问题封装成可直接照做的清单/模板"},
                {"day": "周五 ~ 周日", "task": "公开分享实操过程，根据真实提问迭代下一版"},
            ],
        },
    },
    "solo_living": {
        "label": "独居省心",
        "topic_tpl": "独居省心：{focus}一人食与周末松弛指南",
        "hook": "吃好饭、睡好觉、把一个人住的日子过得省心又有温度",
        "details": {
            "quick_solo_meals": [
                "番茄鸡蛋拌面（10 分钟，少洗锅）：备好挂面、鸡蛋、熟番茄或番茄酱",
                "香菇鸡腿焖饭（电饭煲一键）：米、去骨鸡腿块、香菇、生抽蚝油一次搞定",
                "蒜蓉西兰花 + 煎三文鱼/豆腐（15 分钟）：高蛋白低负担，适合工作日晚上",
            ],
            "grocery_basics": [
                "常备耐久底料：鸡蛋、冷冻虾仁/鸡胸、洋葱、土豆、面条、基础酱油蚝油",
                "原则：每次采购只买 3 天内确定会吃的绿叶菜，避免坏在冰箱里",
            ],
            "weekend_relax_route": [
                "周六上午：洗晒床单 + 15 分钟桌面微整理 + 买束喜欢的小花或水果",
                "周六下午：去附近公园晒太阳 / 看场电影 / 做一顿认真吃饭的晚饭",
                "周日晚上：提前配好周一晨起衣物与出门包，安心早睡",
            ],
            "ritual_and_low_mood": [
                "节点仪式感：生日或节假日哪怕独自一人，也认真点一道喜欢的菜或写下今年 3 个小进步",
                "低谷期舒缓卡：先喝一杯温水 → 洗个热水澡 → 出去楼下走 10 分钟 → 明天再做大决定",
            ],
        },
    },
}


def _build_solo_stage_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    raw_stage = str(params.get("stage") or "icebreak").strip().lower()
    stage = raw_stage if raw_stage in _SOLO_STAGE_PRESETS else "icebreak"
    preset = _SOLO_STAGE_PRESETS[stage]
    focus = str(params.get("keyword") or "").strip()
    focus_label = f"「{focus}」" if focus else ""

    details_rendered = json.loads(
        json.dumps(preset["details"], ensure_ascii=False).replace("{focus}", focus or "日常工作与兴趣")
    )
    topic = preset["topic_tpl"].format(focus=focus_label)
    return {
        "scenario_type": "solo_stage",
        "topic": topic,
        "hook_angle": preset["hook"],
        "summary": f"单身 · {preset['label']}" + (f"（{focus}）" if focus else ""),
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.solo_stage",
            "stage": stage,
            "stage_label": preset["label"],
            "keyword": focus,
            "pack": details_rendered,
            "honesty_note": "健康务实建议，不含情感操控话术、虚假商品价或收益承诺。",
        },
    }


_CLARITY_BLOCKER_PRESETS: dict[str, dict[str, Any]] = {
    "no_direction": {
        "label": "不知道做什么",
        "topic_tpl": "迷茫破局：{focus}72 小时低成本试错与止损指南",
        "hook": "先用 2 小时最小实验拿到真实反馈，再决定要不要继续投入",
        "experiments": [
            {
                "direction": "把「{focus}」拆成 1 页避坑清单",
                "audience": "刚遇到同类问题、不想自己翻几十篇帖子的上班族或新手",
                "action_2h": "用 2 小时整理自己踩过的 5 个真实坑和对应做法，排成 1 页可截图转发的清单",
                "positive_signal": "发出后 48 小时内有人收藏、追问细节，或表示直接省了时间",
                "stop_loss_signal": "无人提问且你自己也完全不想继续补第 2 页，直接收工换题",
            },
            {
                "direction": "做一次「20 分钟匿名小答疑」收集真痛点",
                "audience": "在相关群、朋友圈或评论区刚问过类似问题的朋友",
                "action_2h": "整理 3 个高频疑问，发一条克制不硬广的征集，挑 2 个问题认真回复并记录卡点",
                "positive_signal": "至少 2 人主动发来具体场景，并愿意继续聊后续怎么落地",
                "stop_loss_signal": "发出后 72 小时零有效回复，说明切口太泛或不是眼前急事",
            },
            {
                "direction": "写一篇「真实踩坑对比记录」",
                "audience": "在两个方案之间犹豫、需要真实体验参考的人",
                "action_2h": "选两个你亲测过的工具或方法，按耗时、门槛、踩坑点写清对比结论",
                "positive_signal": "评论区出现“我也纠结这个”或有人请教你的取舍标准",
                "stop_loss_signal": "自己写起来干瘪、缺乏真实细节，先回到实际使用再写",
            },
        ],
        "plan_72h": {
            "tonight_30m": "写下过去半年别人主动问过你最多的 3 件小事，圈出最顺手的 1 件（围绕「{focus}」），不再多想。",
            "tomorrow_1h": "用 1 小时做出最糙但能看懂的 1 页清单或对比笔记，只追求讲清楚，不抠排版。",
            "day3_external_action": "选 1 个真实渠道（朋友圈/小群/笔记平台）发出去，只问一句：这里哪一点最卡你？",
        },
        "stop_loss_rules": [
            {"trigger": "连续查资料超过 2 小时仍没写下第一行", "action": "立刻关掉新标签页，用现有认知写出 3 条大白话"},
            {"trigger": "还没对外发过就想买课、买设备或注册新账号", "action": "强制暂停 7 天，零花钱先验证需求"},
            {"trigger": "纠结“完美选题”超过 1 晚", "action": "直接选当前最顺手的 1 个先发，错的选题也是数据"},
        ],
        "first_output_suggestion": "《关于「{focus}」的 5 个真实避坑点（1 页速查卡）》",
    },
    "side_hustle": {
        "label": "想副业没方向",
        "topic_tpl": "迷茫破局：围绕「{focus}」的 72 小时轻副业验证包",
        "hook": "不辞职、不囤货、不交学费，先看有没有人愿意为你的整理和经验停下来",
        "experiments": [
            {
                "direction": "可复用模板 / 点检表试水",
                "audience": "想直接抄作业省时间的同圈层新手",
                "action_2h": "把「{focus}」里你每次都重复做的步骤，压缩成 1 张可填空模板或自检表",
                "positive_signal": "有人主动问“能不能发我一份”或询问适用场景",
                "stop_loss_signal": "只有礼貌点赞、没人想实际拿走用，说明省时价值不够明显",
            },
            {
                "direction": "微诊断 / 1v1 轻复盘体验",
                "audience": "卡在具体一步、愿意花 20 分钟听实话的人",
                "action_2h": "写清你能帮对方看什么、不承诺什么，在熟人圈或垂直社区开放 2 个免费试看名额",
                "positive_signal": "有人提交具体材料，并在聊完后给出明确的“下一步我这么改”反馈",
                "stop_loss_signal": "一周内零有效报名，先缩小问题范围或换更刚需的人群",
            },
            {
                "direction": "实操拆解短帖（过程公开）",
                "audience": "喜欢看真实过程而非空谈概念的同行或初学者",
                "action_2h": "记录你完成「{focus}」某一个小任务的真实步骤、耗时和踩过的坑",
                "positive_signal": "有人追问你用的方法，或把内容转给同样需要的朋友",
                "stop_loss_signal": "连着发 3 条都无人互动且你觉得消耗大，果断换切口",
            },
        ],
        "plan_72h": {
            "tonight_30m": "列出 3 个你下班后 1 小时内能独立完成、且零资金投入的「{focus}」小交付物，只留 1 个。",
            "tomorrow_1h": "做完 1 个最小样品（1 页清单、1 张模板或 1 篇实操拆解），附上“不承诺结果、仅作参考”说明。",
            "day3_external_action": "发给 2 个可能有需要的人或发到 1 个精准小圈子，收集 1 条真实修改意见。",
        },
        "stop_loss_rules": [
            {"trigger": "看到“保底月入”“零门槛躺赚”等宣传心动想掏钱", "action": "立刻退出，零囤货零加盟是底线"},
            {"trigger": "还没拿到 1 个真实好评就想搭官网或做品牌", "action": "砍掉包装动作，先用纯文字或表格完成首轮验证"},
            {"trigger": "影响主业睡眠或连续 3 天情绪焦虑", "action": "立刻降频到每周 2 小时，保住基本盘"},
        ],
        "first_output_suggestion": "《「{focus}」1 小时可落地自检模板（零成本试水版）》",
    },
    "career_pivot": {
        "label": "想转行怕踩坑",
        "topic_tpl": "迷茫破局：目标「{focus}」的 72 小时低风险转行探路包",
        "hook": "先用 2 小时做一次微体验和真信息核验，不凭想象盲目裸辞",
        "experiments": [
            {
                "direction": "可迁移能力对照表",
                "audience": "想评估自己和目标方向差距有多大的在职转型者",
                "action_2h": "拿 5 条目标岗位真实 JD，逐条对照你已有经验，标注“直接能用 / 差半步 / 需补课”",
                "positive_signal": "发现至少一半核心要求能迁移，且缺口能拆成 4 周内可验证的小练习",
                "stop_loss_signal": "核心门槛全是硬性资质或你看完工作日常明显排斥，及时止损",
            },
            {
                "direction": "1 个迷你行业作业（不报班先试做）",
                "audience": "怕“听起来光鲜、做起来崩溃”的观望者",
                "action_2h": "围绕「{focus}」模拟完成一件该岗位最常见的日常小任务，记录自己是否耐得住",
                "positive_signal": "做完后不觉得折磨，反而愿意继续优化细节",
                "stop_loss_signal": "2 小时都极其抗拒且无成就感，直接划掉该备选",
            },
            {
                "direction": "2 份真实从业者访谈提纲",
                "audience": "想避开滤镜、了解真实加班/薪资区间/日常碎事的人",
                "action_2h": "列出 5 个只问事实的问题（最耗时的琐事、最常见踩坑、入门最看重什么），联系 1~2 位一线从业者",
                "positive_signal": "对方给出了你网上查不到的具体劝退点与务实入门路径",
                "stop_loss_signal": "盲目只看成功故事或焦虑视频而不核验一线事实，立即停刷",
            },
        ],
        "plan_72h": {
            "tonight_30m": "写下你想离开现状的 2 个真实原因，以及对「{focus}」最不确定的 2 个问题。",
            "tomorrow_1h": "按 5 条真实招聘要求完成 1 张可迁移能力对照表，标出 1 个最该先补的小技能。",
            "day3_external_action": "联系 1 位做过相关工作的熟人或同行，发送 3 个简洁问题，请求 15 分钟真实反馈。",
        },
        "stop_loss_rules": [
            {"trigger": "冲动想立刻裸辞“先歇着再想”", "action": "至少先完成 2 次周末迷你作业和 2 次一线访谈再评估"},
            {"trigger": "一上来花几千上万买全套转行课", "action": "先用免费公开资料和真实任务试做 1 周确认不排斥"},
            {"trigger": "只问“前景好不好”不看具体工作内容", "action": "把问题改成“一天里 70% 时间在干嘛”"},
        ],
        "first_output_suggestion": "《「{focus}」转行可行性 1 页核验表（能力对照 + 劝退点清单）》",
    },
    "procrastination": {
        "label": "有想法总拖延",
        "topic_tpl": "迷茫破局：治好「{focus}」拖延的 72 小时启动包",
        "hook": "不是懒，是第一步太大太模糊；把任务砍到 15 分钟就能开动",
        "experiments": [
            {
                "direction": "把大想法砍成「丑陋初稿」",
                "audience": "一想到要做完美就卡在原地的人",
                "action_2h": "给「{focus}」定硬闹钟 25 分钟，只允许写最粗的提纲或框架，禁止美化排版和查资料",
                "positive_signal": "闹钟响时屏幕上已经有了能改的草稿，启动阻力明显下降",
                "stop_loss_signal": "如果 25 分钟还在纠结标题，立刻改成手写 3 条关键词拍照收工",
            },
            {
                "direction": "设定公开但低压力的「小截止线」",
                "audience": "一个人默默计划总无限延期的人",
                "action_2h": "发一条简短预告给 1 位靠谱朋友：“明晚 9 点前我把「{focus}」的 1 页草稿发你帮忙看一眼”",
                "positive_signal": "有具体交付对象后，反而能在 1 小时内做完 60 分版本",
                "stop_loss_signal": "连续改期 2 次仍没动手，说明这件事当下根本不是真优先级，直接搁置 2 周",
            },
            {
                "direction": "能量分级清单（低电量也能动）",
                "audience": "下班累到不想动、一拖就自责内耗的人",
                "action_2h": "把「{focus}」拆成 3 分钟（建文档写标题）、15 分钟（列 3 条要点）、45 分钟（补完内容）三档",
                "positive_signal": "即使很累也能完成 3 分钟档，不断链且没有强烈愧疚感",
                "stop_loss_signal": "连 3 分钟档都不想碰，先睡一觉或散步，不要熬夜硬撑",
            },
        ],
        "plan_72h": {
            "tonight_30m": "只做 1 件小事：打开空白文档，写下「{focus}」的 3 条要点，到点立刻合上电脑。",
            "tomorrow_1h": "开启 2 个 25 分钟番茄钟，把这 3 条扩成能让人看懂的 60 分草稿，不许返工挑刺。",
            "day3_external_action": "把 60 分版本发给 1 位朋友或公开平台，写一句“先发出来边做边改”。",
        },
        "stop_loss_rules": [
            {"trigger": "发现自己在折腾笔记软件、换字体、调配色", "action": "立刻切回纯文本，先有内容再谈好看"},
            {"trigger": "因昨天没做到而自责半天、索性整周摆烂", "action": "跳过补账，直接做今天的 3 分钟最小动作"},
            {"trigger": "同时开了超过 3 个新计划", "action": "只留 1 个本周必动，其余写进“以后再说”清单封存"},
        ],
        "first_output_suggestion": "《「{focus}」60 分启动草稿（3 条要点 + 1 个外部反馈）》",
    },
}


def _build_clarity_compass_scenario(params: Mapping[str, Any]) -> dict[str, Any]:
    raw_blocker = str(params.get("blocker") or "no_direction").strip().lower()
    blocker = raw_blocker if raw_blocker in _CLARITY_BLOCKER_PRESETS else "no_direction"
    preset = _CLARITY_BLOCKER_PRESETS[blocker]
    focus = str(params.get("keyword") or "").strip()
    focus_display = focus or "当前最顺手的经验或日常小事"
    focus_label = f"「{focus}」" if focus else ""

    def _render(obj: Any) -> Any:
        return json.loads(json.dumps(obj, ensure_ascii=False).replace("{focus}", focus_display))

    experiments = _render(preset["experiments"])
    plan_72h = _render(preset["plan_72h"])
    stop_loss_rules = _render(preset["stop_loss_rules"])
    first_output_suggestion = str(preset["first_output_suggestion"]).replace("{focus}", focus_display)
    topic = preset["topic_tpl"].format(focus=focus_label)

    return {
        "scenario_type": "clarity_compass",
        "topic": topic,
        "hook_angle": preset["hook"],
        "summary": f"迷茫破局 · {preset['label']}" + (f"（{focus}）" if focus else ""),
        "scenario_payload": {
            "schema": f"{SCHEMA_VERSION}.clarity_compass",
            "blocker": blocker,
            "blocker_label": preset["label"],
            "keyword": focus,
            "experiments": experiments,
            "plan_72h": plan_72h,
            "stop_loss_rules": stop_loss_rules,
            "first_output_suggestion": first_output_suggestion,
            "honesty_note": "健康务实、零鸡汤、零虚假收益承诺；所有试错均以零辞职、零囤货、低成本验证真实反馈为前提。",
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
    if stype in {"career_resume", "career", "resume"}:
        return _build_career_resume_scenario(p)
    if stype in {"local_biz_promo", "local_biz", "shop"}:
        return _build_local_biz_promo_scenario(p)
    if stype in {"family_study", "study", "family"}:
        return _build_family_study_scenario(p)
    if stype in {"solo_stage", "solo"}:
        return _build_solo_stage_scenario(p)
    if stype in {"clarity_compass", "clarity", "compass"}:
        return _build_clarity_compass_scenario(p)
    raise ValueError(f"unsupported scenario_type: {scenario_type!r}")
