"""Zero-dependency chat delivery & agency fulfillment pack for Muse.

Generates 6 ready-to-send operational files directly from a Muse ``brief``:
  - ``wechat-brief.txt`` (group brief / Moments short copy / 1v1 DM opener)
  - ``feishu-card.json`` (Feishu / Lark interactive card webhook payload)
  - ``dingtalk-markdown.json`` (DingTalk robot markdown webhook payload)
  - ``dm-closing-scripts.json`` (practical DM closing, objections & renewal scripts)
  - ``client-weekly-report.md`` (Done-for-You client weekly report template)
  - ``client-delivery-table.csv`` (Bitable / Excel / Notion importable ledger)

Includes ``send_webhook_dry_run()`` which validates payloads & URLs offline
without ever firing an unsolicited outbound HTTP request.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

SCHEMA_VERSION = "muse.chat_delivery_pack.v1"

DELIVERY_TABLE_HEADERS: list[str] = [
    "序号",
    "平台",
    "内容形态",
    "选题标题",
    "核心钩子",
    "状态",
    "负责人",
    "发布日期",
    "曝光量",
    "私信线索数",
    "备注",
]


def _extract_insights(brief: Mapping[str, Any]) -> list[str]:
    insights: list[str] = []
    for p in list(brief.get("perspectives") or [])[:3]:
        label = str(p.get("label") or p.get("role") or "视角").strip()
        takeaway = str(p.get("takeaway") or "").strip()
        if takeaway:
            insights.append(f"{label}：{takeaway}")
    if not insights:
        insights = [
            "先用反常识切入，3 秒内讲清痛点对比。",
            "把方法压成能照做的清单，减少理解摩擦。",
            "先跑通最小版本再迭代，别一开始追求完美。",
        ]
    return insights[:3]


def _render_wechat_brief(brief: Mapping[str, Any], insights: list[str]) -> str:
    topic = str(brief.get("topic") or "本周核心主题").strip()
    hook = str(brief.get("hook_angle") or "先做减法，跑通最小闭环").strip()
    emphasis = [str(t).strip() for t in (brief.get("emphasis_tokens") or []) if str(t).strip()]
    key_tag = " / ".join(emphasis[:3]) if emphasis else "最小闭环"

    group_lines = [
        f"早上好，今天聊个实在的：{topic}",
        "",
        f"切入点很简单：{hook}",
        "拆开看就 3 件小事：",
        f"1. {insights[0]}",
        f"2. {insights[1] if len(insights) > 1 else '砍掉多余步骤，只留每天能坚持的动作。'}",
        f"3. {insights[2] if len(insights) > 2 else '做完记一笔结果，下次直接复用。'}",
        "",
        f"今天关键词：{key_tag}。需要的朋友回个 1，我把对应清单发群里。",
    ]

    moments_lines = [
        f"最近复盘「{topic}」，最大的体感就一句：别一上来铺太大。",
        f"核心抓手：{hook}。",
        "先把 1 个最小动作跑顺，剩下的模板化复用就行。同频的私我拿清单。",
    ]

    dm_lines = [
        f"哈喽，看你最近也在关注「{topic}」这块，随手跟你同步个刚整理好的简版思路：",
        f"如果现在时间有限，先盯「{key_tag}」跑一遍就够了。你这边目前卡得最狠的是哪一步？方便说下我帮你对对。",
    ]

    return (
        "=== ① 微信群 / 私域晨报简版 ===\n"
        + "\n".join(group_lines)
        + "\n\n=== ② 朋友圈短文案 ===\n"
        + "\n".join(moments_lines)
        + "\n\n=== ③ 1v1 私聊破冰版 ===\n"
        + "\n".join(dm_lines)
        + "\n"
    )


def _build_feishu_card(brief: Mapping[str, Any], insights: list[str]) -> dict[str, Any]:
    topic = str(brief.get("topic") or "今日内容交付").strip()
    hook = str(brief.get("hook_angle") or "最小闭环先跑通").strip()
    tempo = str(brief.get("pacing_tempo") or "steady").strip()
    scenes = list(brief.get("scenes") or [])
    first_action = (
        str(scenes[2].get("narration") or "").strip()
        if len(scenes) >= 3
        else "按清单先完成 1 条最小版本并记录真实反馈。"
    )
    bullet_md = "\n".join(f"• {item}" for item in insights)

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "title": {"tag": "plain_text", "content": f"【交付速递】{topic[:40]}"},
                "template": "wathet",
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**核心切角**：{hook}\n**节奏基调**：`{tempo}`",
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**核心 3 点洞察**\n{bullet_md}",
                    },
                },
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**下一步执行动作**\n{first_action}",
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "note",
                    "elements": [
                        {
                            "tag": "plain_text",
                            "content": "数据/待补提醒：请补齐真实发布日期、曝光量与私信线索数后再对外汇报；本 JSON 未自动发送任何外部请求。",
                        }
                    ],
                },
            ],
        },
    }


def _build_dingtalk_markdown(brief: Mapping[str, Any], insights: list[str]) -> dict[str, Any]:
    topic = str(brief.get("topic") or "今日内容交付").strip()
    hook = str(brief.get("hook_angle") or "最小闭环先跑通").strip()
    fact_checks = [str(c).strip() for c in (brief.get("fact_check_checklist") or []) if str(c).strip()]
    reminder = fact_checks[0] if fact_checks else "发布前请核对真实数据与价格信息，禁止虚构数字。"

    lines = [
        f"### 【交付速递】{topic}",
        f"- **核心切角**：{hook}",
        "- **核心 3 点洞察**：",
        *[f"  {i}. {item}" for i, item in enumerate(insights, start=1)],
        "- **待办动作**：将本周排期导入交付台账，确认负责人与发布日期。",
        f"- **提醒**：{reminder}",
        "",
        "> 说明：当前仅生成 webhook JSON 载荷，未自动触发真实发送。",
    ]
    return {
        "msgtype": "markdown",
        "markdown": {
            "title": f"交付速递：{topic[:24]}",
            "text": "\n".join(lines),
        },
    }


def _build_dm_closing_scripts(brief: Mapping[str, Any]) -> dict[str, Any]:
    topic = str(brief.get("topic") or "内容与交付方案").strip()
    emphasis = [str(t).strip() for t in (brief.get("emphasis_tokens") or []) if str(t).strip()]
    kw = " / ".join(emphasis[:2]) if emphasis else "最小闭环"

    scripts = [
        {
            "id": "opener",
            "stage": "开场破冰",
            "text": f"哈喽，刚看你对「{topic}」感兴趣，我是直接按能落地的版本做的整理。你现在是打算自己做，还是想省时间直接找人跑通？",
        },
        {
            "id": "pain_check",
            "stage": "痛点确认",
            "text": f"明白，大多数人做「{topic}」其实不缺资料，卡的是每天要重头写、发完也不知道哪步有效。你这边每周大概能挤出多少时间花在「{kw}」上？",
        },
        {
            "id": "offer_pitch",
            "stage": "报价递出",
            "text": "按你的情况，我这边有两档合适：① 标准工具包（拿到就能照做），费用为【待填真实价格】/【待填交付形式】；② 代做陪跑（按周交稿+周报+台账），费用为【待填月费/周期】。你更倾向哪一档，我把明细发你。",
            "requires_fill": ["真实价格", "交付形式/月费周期"],
        },
        {
            "id": "objection_price",
            "stage": "异议应答 · 预算偏紧/太贵",
            "text": "理解，预算要花在刀刃上。如果你现在先不急着上代做，完全可以先从低门槛的标准清单版试起（【待填真实价格】），跑顺有正反馈再升级。",
            "requires_fill": ["真实价格"],
        },
        {
            "id": "objection_time",
            "stage": "异议应答 · 怕没时间执行",
            "text": "正因为没时间才别从零折腾。我这边把动作拆成了按天/按周能勾选的小卡，每天花 15 分钟照着粘就能推进；实在没空也可以直接走代做排期。",
        },
        {
            "id": "objection_result",
            "stage": "异议应答 · 担心没效果",
            "text": "说句实在话，我不会给你拍胸脯保证一定涨多少粉或赚多少钱——结果还得看行业和真实素材。我能保证的是：每周准时交齐约定清单、台账与复盘，哪里数据差我们就改哪里。",
        },
        {
            "id": "onboarding_welcome",
            "stage": "交付后欢迎语",
            "text": "收到，合作正式开始。接下来【待填周期】我先按沟通的方向出第一批排期和交付台账，发你确认后再推进。有什么避讳的表达或必须突出的卖点，随时丢群里就行。",
            "requires_fill": ["交付周期"],
        },
        {
            "id": "renewal_reminder",
            "stage": "月费续费提醒",
            "text": "哈喽，提醒下咱们这期服务还有【待填剩余天数】天到期。我把本期已交付的台账和待优化点都放在周报里了，如果下月继续按【待填月费/周期】推进，跟我说一声我提前帮你锁下周排期。",
            "requires_fill": ["剩余天数", "月费/周期"],
        },
    ]
    return {
        "schema": "muse.dm_closing_scripts.v1",
        "topic": topic,
        "script_count": len(scripts),
        "scripts": scripts,
        "honesty_note": "所有涉及价格、周期、剩余天数的字段均为显式占位符，发送前必须替换为真实报价与服务条款。",
    }


def _render_client_weekly_report(brief: Mapping[str, Any]) -> str:
    topic = str(brief.get("topic") or "本周交付主题").strip()
    scenes = list(brief.get("scenes") or [])
    topics_list = [str(s.get("title") or "").strip() for s in scenes if str(s.get("title") or "").strip()]
    if not topics_list:
        topics_list = [topic]

    lines = [
        f"# 客户交付周报 · {topic}",
        "",
        "- 统计周期：`[待填开始日期]` ~ `[待填结束日期]`",
        "- 负责人：`[待填负责人]`",
        "- 诚实声明：本模板不包含任何预填播放量、线索数或营收数据，请填入平台后台真实导出值。",
        "",
        "## 一、本周产出明细",
        "",
        "| 交付项 | 计划数量 | 实际完成 | 交付链接 / 文件名 | 备注 |",
        "| :--- | :---: | :---: | :--- | :--- |",
        "| 微信/私域简版文案 (`wechat-brief.txt`) | 1 份 | `[待核对]` | `[待填路径]` |  |",
        "| 飞书/钉钉群推卡片载荷 | 2 份 | `[待核对]` | `[待填路径]` | 确认 webhook 后发送 |",
        "| 交付台账 CSV (`client-delivery-table.csv`) | 1 份 | `[待核对]` | `[待填路径]` | 已留空指标列 |",
        "",
        "## 二、核心数据回填（留空不编造）",
        "",
        "- 本周总曝光量：`[待填真实数据]`",
        "- 本周私信线索数：`[待填真实数据]`",
        "- 本周成交 / 转化数：`[待填真实数据]`",
        "- 较上周变化：`[待填真实对比]`",
        "",
        "## 三、重点选题清单",
        "",
    ]
    for i, t in enumerate(topics_list, start=1):
        lines.append(f"{i}. {t}")
    lines.extend(
        [
            "",
            "## 四、下周排期建议",
            "",
            "- 周一：`[待填选题 / 负责人 / 平台]`",
            "- 周三：`[待填选题 / 负责人 / 平台]`",
            "- 周五：`[待填复盘 / 数据回收 / 周报更新]`",
            "",
            "## 五、需客户确认项",
            "",
            "- [ ] 确认下周重点选题与禁用表述",
            "- [ ] 确认真实报价、活动周期或收款链接是否有变更",
            "- [ ] 补充可公开引用的真实客户反馈或业务截图",
            "",
        ]
    )
    return "\n".join(lines)


def _write_client_delivery_csv(brief: Mapping[str, Any], csv_path: Path) -> int:
    topic = str(brief.get("topic") or "核心主题").strip()
    hook = str(brief.get("hook_angle") or "最小闭环切入").strip()
    scenes = list(brief.get("scenes") or [])

    base_rows: list[tuple[str, str, str, str]] = [
        ("微信/私域", "群发晨报+朋友圈", f"{topic} · 晨报简版", hook),
        ("飞书/Lark", "交互卡片", f"{topic} · 团队同步卡", hook),
        ("钉钉", "Markdown 机器人", f"{topic} · 群播报", hook),
        ("微信私信", "成交话术库", f"{topic} · 异议与续费跟进", "先诊断卡点再递报价"),
    ]
    for sc in scenes[:4]:
        st = str(sc.get("title") or topic).strip()
        sn = str(sc.get("narration") or hook).strip()[:40]
        base_rows.append(("短视频/图文", str(sc.get("archetype") or "分镜"), st, sn))

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(DELIVERY_TABLE_HEADERS)
        for idx, (platform, fmt, title, core_hook) in enumerate(base_rows, start=1):
            writer.writerow(
                [
                    f"{idx:02d}",
                    platform,
                    fmt,
                    title,
                    core_hook,
                    "待开始",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
    return len(base_rows)


def send_webhook_dry_run(
    payload: Mapping[str, Any],
    webhook_url: str,
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Validate webhook JSON payload & target URL offline without sending requests.

    Safety contract: ``dry_run`` defaults to ``True``. Even if called with
    ``dry_run=False``, this zero-dependency helper refuses to perform outbound
    network I/O and reports that callers must opt in via an explicit transport.
    """
    errors: list[str] = []
    try:
        serialized = json.dumps(payload, ensure_ascii=False)
        payload_bytes = len(serialized.encode("utf-8"))
    except (TypeError, ValueError) as exc:
        return {
            "ok": False,
            "dry_run": dry_run,
            "sent": False,
            "errors": [f"payload_not_json_serializable: {exc}"],
        }

    url = str(webhook_url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        errors.append("invalid_webhook_url: must be http(s):// with a host")

    is_feishu = payload.get("msg_type") == "interactive" and isinstance(payload.get("card"), Mapping)
    is_dingtalk = payload.get("msgtype") == "markdown" and isinstance(payload.get("markdown"), Mapping)
    if not (is_feishu or is_dingtalk):
        errors.append("unrecognized_webhook_schema: expected Feishu interactive card or DingTalk markdown")

    if not dry_run:
        errors.append("live_send_disabled: send_webhook_dry_run never fires outbound HTTP requests automatically")

    return {
        "ok": len(errors) == 0,
        "dry_run": dry_run,
        "sent": False,
        "channel": "feishu" if is_feishu else ("dingtalk" if is_dingtalk else "unknown"),
        "payload_bytes": payload_bytes,
        "target_host": parsed.netloc or "",
        "errors": errors,
    }


def generate_chat_delivery_pack(
    brief: Mapping[str, Any],
    out_dir: str | Path,
) -> dict[str, Any]:
    """Generate the 6-file daily chat delivery & agency fulfillment pack."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    topic = str(brief.get("topic") or "标准化内容交付").strip()
    insights = _extract_insights(brief)

    wechat_path = target / "wechat-brief.txt"
    wechat_path.write_text(_render_wechat_brief(brief, insights), encoding="utf-8")

    feishu_payload = _build_feishu_card(brief, insights)
    feishu_path = target / "feishu-card.json"
    feishu_path.write_text(json.dumps(feishu_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    dingtalk_payload = _build_dingtalk_markdown(brief, insights)
    dingtalk_path = target / "dingtalk-markdown.json"
    dingtalk_path.write_text(json.dumps(dingtalk_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    dm_scripts = _build_dm_closing_scripts(brief)
    dm_scripts_path = target / "dm-closing-scripts.json"
    dm_scripts_path.write_text(json.dumps(dm_scripts, ensure_ascii=False, indent=2), encoding="utf-8")

    weekly_path = target / "client-weekly-report.md"
    weekly_path.write_text(_render_client_weekly_report(brief), encoding="utf-8")

    csv_path = target / "client-delivery-table.csv"
    table_row_count = _write_client_delivery_csv(brief, csv_path)

    return {
        "schema": SCHEMA_VERSION,
        "topic": topic,
        "output_dir": str(target),
        "wechat_brief_path": str(wechat_path),
        "feishu_card_path": str(feishu_path),
        "dingtalk_markdown_path": str(dingtalk_path),
        "dm_scripts_path": str(dm_scripts_path),
        "weekly_report_path": str(weekly_path),
        "delivery_table_csv_path": str(csv_path),
        "script_count": dm_scripts["script_count"],
        "table_row_count": table_row_count,
        "channels_ready": ["wechat", "feishu", "dingtalk"],
        "auto_sent": False,
    }


def build_chat_followup_radar(
    source: str | Path | Sequence[Mapping[str, Any]],
    *,
    output_path: str | Path | None = None,
    sla_days: int = 3,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Run the zero-dependency client follow-up radar on a CSV/JSON ledger."""
    from muse.followup_radar import scan_followup_radar

    return scan_followup_radar(
        source,
        reference_date=reference_date,
        sla_days=sla_days,
        output_path=output_path,
    )
