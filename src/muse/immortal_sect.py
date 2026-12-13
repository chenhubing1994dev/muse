"""Local-first Interest Sects, 7-Day Zero-Typing Challenges, and Audited Method Packs (万道宗门与功法模板阁).

Architecture & M6 Governance invariants:
- Strictly local-first & honest: no fake online users, no fake leaderboards, no fake payments.
- Joining a challenge materializes real Goals and Daily Actions inside `ImmortalStore`
  (reusing the single Commander/TaskQueue/growth-ledger pipeline).
- Exported Method Packs (`muse_immortal_method_pack_v1`) are privacy-scrubbed by default
  (no profile_id, no raw User Track memories, no local paths) and SHA-256 signed.
- Imported Method Packs are treated as UNTRUSTED input: audited against dangerous shell/script
  patterns, size limits, and schema rules before any goal is materialized.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

from muse.immortal_store import DAO_PATH_KEYS, DIMENSION_KEYS, ImmortalStore, ImmortalStoreError

PACK_SCHEMA = "muse_immortal_method_pack_v1"

# Strict untrusted-content safety patterns (reject executable scripts/injection in imported packs)
_UNSAFE_PATTERNS = (
    re.compile(r"<\s*script\b", re.IGNORECASE),
    re.compile(r"\b(rm\s+-rf|powershell\s+-enc|invoke-expression|curl\s+.*\|\s*sh|eval\s*\(|exec\s*\()", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"file://", re.IGNORECASE),
)

INTEREST_SECTS: list[dict[str, Any]] = [
    {
        "sect_id": "qidao_sect",
        "name": "器道宗 · 编程与造物",
        "dao_path": "jiyi_dao",
        "dimension": "lingli",
        "tagline": "以代码与自动化工具解决现实问题，七日产出可运行小工具",
        "challenge_title": "7日器道筑基：打造1个日常效率小工具",
        "challenge_desc": "每天投入15–20分钟，完成1个自己真正会用的脚本/小工具并保留Git实证。",
        "first_step_title": "确定小工具痛点并写出最小原型框架",
        "first_step_detail": "用15分钟写下你想省掉的1个重复动作，并创建最初的可运行脚本文件。",
        "target_days": 7,
    },
    {
        "sect_id": "guangying_sect",
        "name": "光影宗 · 摄影与视觉",
        "dao_path": "chuangzuo_dao",
        "dimension": "linggan",
        "tagline": "记录日常光影与构图故事，不追器材只重观察与成片",
        "challenge_title": "7日光影采风：完成1组主题摄影作品",
        "challenge_desc": "围绕光影、街头或静物拍下3–5张有故事感的照片，整理成作品文件夹。",
        "first_step_title": "定下本周光影主题并拍下第1张测试片",
        "first_step_detail": "花10分钟用手机或相机捕捉身边的自然光影，挑选1张留存并记录拍摄思路。",
        "target_days": 7,
    },
    {
        "sect_id": "xingjian_sect",
        "name": "行健宗 · 轻量体魄",
        "dao_path": "tipo_dao",
        "dimension": "tipo",
        "tagline": "无焦虑建立日常活动与恢复节律，量力而行、允许休整",
        "challenge_title": "7日行健节律：建立轻松可持续的微运动习惯",
        "challenge_desc": "每次10–20分钟拉伸、散步或自重训练，注重安全边界与身体恢复。",
        "first_step_title": "完成10分钟肩颈拉伸或户外轻步行",
        "first_step_detail": "离开屏幕活动10分钟，不追求强度，完成后记录体感状态（非医学指标）。",
        "target_days": 7,
    },
    {
        "sect_id": "danqing_sect",
        "name": "丹青宗 · 写作与沉淀",
        "dao_path": "zhihui_dao",
        "dimension": "lingli",
        "tagline": "把阅读、思考与复盘沉淀为清晰可复用的结构化笔记",
        "challenge_title": "7日丹青问道：沉淀3篇结构化思考笔记",
        "challenge_desc": "围绕自己关心的主题，用输出倒逼输入，形成可核验的本地Markdown作品。",
        "first_step_title": "写下第1篇300字核心观点草稿",
        "first_step_detail": "打开笔记软件写下近期最有启发的一件事及3条要点，不追求完美排版。",
        "target_days": 7,
    },
    {
        "sect_id": "baigong_sect",
        "name": "百工宗 · 商业与创造",
        "dao_path": "caifu_dao",
        "dimension": "liliang",
        "tagline": "将个人技能转化为最小可交付服务或作品，诚实核算成本与价值",
        "challenge_title": "7日百工试水：验证1个最小价值交付方案",
        "challenge_desc": "明确目标人群、痛点与最小交付物，先做低成本真实验证而非空想。",
        "first_step_title": "用1页纸写清「能帮谁解决什么问题」",
        "first_step_detail": "花15分钟列出目标用户、核心痛点、最小交付形态与预计耗时成本。",
        "target_days": 7,
    },
    {
        "sect_id": "youfang_sect",
        "name": "游方宗 · 生活探索与手工",
        "dao_path": "tansuo_dao",
        "dimension": "xinjing",
        "tagline": "烹饪、园艺、音乐、手工与城市探索，在现实生活里找回松弛感",
        "challenge_title": "7日游方寻趣：完成1件令自己愉悦的生活小创作",
        "challenge_desc": "学做一道新菜、打理一盆绿植、练一段乐器或完成一次慢游记录。",
        "first_step_title": "选定本周生活小实验并准备好材料",
        "first_step_detail": "花10分钟确定最想尝试的一件生活趣事，列出极简清单并迈出第一步。",
        "target_days": 7,
    },
]

_SECTS_BY_ID = {s["sect_id"]: s for s in INTEREST_SECTS}


def get_sect_catalog() -> dict[str, Any]:
    """Return the local-first interest sect catalog with explicit honesty boundaries."""
    return {
        "sects": INTEREST_SECTS,
        "count": len(INTEREST_SECTS),
        "governance_mode": "local_first_audited",
        "honesty_note": (
            "当前为本机单用户离线兴趣宗门与可审核功法模板阁：加入挑战会直接写入真实道场目标与今日天命；"
            "未接入远程多人社群、排行榜或真实在线支付。"
        ),
    }


def join_sect_challenge(
    store: ImmortalStore,
    profile_id: str,
    *,
    sect_id: str,
) -> dict[str, Any]:
    """Join a local 7-day interest sect challenge: creates a real Goal + first Daily Action."""
    store.require_active_profile(profile_id)
    sect = _SECTS_BY_ID.get(str(sect_id or "").strip())
    if sect is None:
        raise ImmortalStoreError(f"unknown sect_id: {sect_id}")

    goal = store.create_goal(
        profile_id,
        title=sect["challenge_title"],
        description=sect["challenge_desc"],
        dao_path=sect["dao_path"],
        dimension=sect["dimension"],
        target_days=sect["target_days"],
        mentor_notes=f"来自【{sect['name']}】7日挑战（自愿参与，随时可暂停或调整，无惩罚）",
    )
    action = store.upsert_daily_action(
        profile_id,
        goal_id=goal["goal_id"],
        title=sect["first_step_title"],
        concrete_step=sect["first_step_detail"],
        verification_hint="完成第一步后手动确认并附简短记录即可",
        reason=f"加入【{sect['name']}】自动生成的低阻力起步行动",
        dimension=sect["dimension"],
        estimated_minutes=15,
        slot="alt_1",
        risk_level="low",
    )
    return {
        "sect": sect,
        "goal": goal,
        "daily_action": action,
    }


def export_method_pack(
    store: ImmortalStore,
    profile_id: str,
    *,
    pack_title: str = "",
) -> dict[str, Any]:
    """Export a privacy-scrubbed, SHA-256 signed reusable Method Pack from active goals.

    Strict privacy boundary: never includes profile_id, raw User Track memories,
    local file paths, or personal reflections.
    """
    profile = store.require_active_profile(profile_id)
    goals = [g for g in store.list_goals(profile_id) if g["status"] in {"active", "completed"}][:8]
    clean_title = str(pack_title or "").strip()[:80] or f"{profile['nickname']}的功法修炼模板包"

    pack_body = {
        "schema": PACK_SCHEMA,
        "title": clean_title,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "privacy_scrubbed": True,
        "license": "CC-BY-4.0-local-share",
        "goals": [
            {
                "title": g["title"],
                "description": g["description"],
                "dao_path": g["dao_path"],
                "dimension": g["dimension"],
                "target_days": int(g["target_days"]),
            }
            for g in goals
        ],
    }
    canonical = json.dumps(pack_body, ensure_ascii=False, sort_keys=True, indent=2)
    sha256 = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    pack_body["sha256"] = sha256

    out_dir = store.workspace_root / "immortal_packs"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts_slug = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    pack_file = out_dir / f"method_pack_{ts_slug}_{sha256[:8]}.json"
    pack_file.write_text(json.dumps(pack_body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "pack": pack_body,
        "pack_path": pack_file.relative_to(store.workspace_root).as_posix(),
        "sha256": sha256,
        "goals_exported": len(pack_body["goals"]),
        "privacy_note": "已自动剥离道号 ID、私人记忆与本地路径，仅保留可复用目标结构与 SHA-256 校验。",
    }


def audit_and_import_method_pack(
    store: ImmortalStore,
    profile_id: str,
    *,
    pack: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    """Audit an untrusted Method Pack for safety & schema compliance before materializing goals."""
    store.require_active_profile(profile_id)
    if not isinstance(pack, dict):
        raise ImmortalStoreError("pack must be a JSON object")

    findings: list[str] = []
    if pack.get("schema") != PACK_SCHEMA:
        findings.append(f"schema 必须为 {PACK_SCHEMA}")

    title = str(pack.get("title") or "").strip()
    if not title or len(title) > 100:
        findings.append("title 不能为空且不超过 100 字")

    goals_raw = pack.get("goals")
    if not isinstance(goals_raw, list) or not (1 <= len(goals_raw) <= 8):
        findings.append("goals 必须包含 1–8 条目标模板")
        goals_raw = []

    serialized = json.dumps(pack, ensure_ascii=False)
    if len(serialized.encode("utf-8")) > 32 * 1024:
        findings.append("模板包体积超过 32KB 安全上限")

    for pat in _UNSAFE_PATTERNS:
        if pat.search(serialized):
            findings.append(f"检测到禁止的可执行脚本或注入特征：{pat.pattern}")

    validated_goals: list[dict[str, Any]] = []
    for idx, item in enumerate(goals_raw):
        if not isinstance(item, dict):
            findings.append(f"第 {idx + 1} 条目标格式非法")
            continue
        g_title = str(item.get("title") or "").strip()
        g_desc = str(item.get("description") or "").strip()
        dao_path = str(item.get("dao_path") or "zhihui_dao").strip()
        dimension = str(item.get("dimension") or "lingli").strip()
        target_days = int(item.get("target_days") or 7)
        if not g_title or len(g_title) > 120:
            findings.append(f"第 {idx + 1} 条目标标题不合规")
            continue
        if dao_path not in DAO_PATH_KEYS:
            findings.append(f"第 {idx + 1} 条目标 dao_path 不受支持：{dao_path}")
            continue
        if dimension not in DIMENSION_KEYS:
            findings.append(f"第 {idx + 1} 条目标 dimension 不受支持：{dimension}")
            continue
        validated_goals.append(
            {
                "title": g_title,
                "description": g_desc[:600],
                "dao_path": dao_path,
                "dimension": dimension,
                "target_days": max(1, min(90, target_days)),
            }
        )

    if findings:
        return {
            "audit_passed": False,
            "imported_count": 0,
            "findings": findings,
            "goals": [],
        }

    if dry_run:
        return {
            "audit_passed": True,
            "dry_run": True,
            "imported_count": 0,
            "findings": [],
            "goals": validated_goals,
        }

    created: list[dict[str, Any]] = []
    for vg in validated_goals:
        created.append(
            store.create_goal(
                profile_id,
                title=vg["title"],
                description=vg["description"],
                dao_path=vg["dao_path"],
                dimension=vg["dimension"],
                target_days=vg["target_days"],
                mentor_notes=f"经安全审计导入自功法模板包：{title}",
            )
        )
    return {
        "audit_passed": True,
        "dry_run": False,
        "imported_count": len(created),
        "findings": [],
        "goals": created,
    }


# ------------------------------------------------------------------ 本地授权日历/活动导出文件导入与撤权

def _parse_ics_events(raw_text: str, max_items: int = 10) -> list[dict[str, str]]:
    """Minimal, dependency-free iCalendar (.ics) VEVENT parser."""
    entries: list[dict[str, str]] = []
    in_event = False
    summary = ""
    dtstart = ""
    uid = ""
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            summary = ""
            dtstart = ""
            uid = ""
        elif line == "END:VEVENT" and in_event:
            in_event = False
            if summary:
                entries.append({"title": summary[:120], "when": dtstart[:32], "uid": uid[:64]})
                if len(entries) >= max_items:
                    break
        elif in_event:
            if line.startswith("SUMMARY:"):
                summary = line[len("SUMMARY:"):].strip()
            elif line.startswith("DTSTART"):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    dtstart = parts[1].strip()
            elif line.startswith("UID:"):
                uid = line[len("UID:"):].strip()
    return entries


def _parse_activity_csv(raw_text: str, max_items: int = 10) -> list[dict[str, str]]:
    """Minimal CSV parser for local activity/focus logs (date,title,minutes)."""
    import csv
    import io

    entries: list[dict[str, str]] = []
    reader = csv.reader(io.StringIO(raw_text.strip()))
    for idx, row in enumerate(reader):
        if not row or len(row) < 2:
            continue
        if idx == 0 and row[0].strip().lower() in {"date", "日期", "time"}:
            continue
        when = row[0].strip()[:32]
        title = row[1].strip()[:120]
        minutes = row[2].strip()[:16] if len(row) >= 3 else ""
        if not title:
            continue
        entries.append({"title": title, "when": when, "minutes": minutes})
        if len(entries) >= max_items:
            break
    return entries


def import_local_connector_data(
    store: ImmortalStore,
    profile_id: str,
    *,
    connector_type: str,
    raw_content: str,
    consent_granted: bool,
    scope: str = "minimal_read_only",
    dimension: str = "",
) -> dict[str, Any]:
    """Import local .ics calendar or .csv activity records with explicit consent & zero auto-crediting.

    Strict privacy & anti-diagnostic invariants:
    - Requires explicit `consent_granted=True`.
    - Records parsed items ONLY as `candidate_unverified` (0 score) until user manually confirms.
    - Never performs medical/health diagnosis.
    """
    store.require_active_profile(profile_id)
    if not consent_granted:
        raise ImmortalStoreError("explicit user consent (consent_granted=true) is required before importing external data")
    if connector_type not in {"local_ics_calendar", "local_activity_csv"}:
        raise ImmortalStoreError(f"unsupported connector_type: {connector_type}")
    text = str(raw_content or "").strip()
    if not text or len(text.encode("utf-8")) > 64 * 1024:
        raise ImmortalStoreError("raw_content must be non-empty and under 64KB")

    if connector_type == "local_ics_calendar":
        parsed = _parse_ics_events(text, max_items=10)
        default_dim = "lingli"
        label = "本地日历片段"
    else:
        parsed = _parse_activity_csv(text, max_items=10)
        default_dim = "tipo"
        label = "本地活动记录"

    target_dim = dimension if dimension in DIMENSION_KEYS else default_dim
    recorded: list[dict[str, Any]] = []
    for item in parsed:
        sig = hashlib.sha256(f"{connector_type}|{item['when']}|{item['title']}".encode("utf-8")).hexdigest()[:16]
        idem_key = f"conn-cand:{profile_id}:{connector_type}:{sig}"
        suffix = f" ({item['when']})" if item.get("when") else ""
        res = store.record_growth_event(
            profile_id=profile_id,
            idempotency_key=idem_key,
            actor_kind="external_tool",
            event_type="agent_observed_candidate",
            source_type="external_tool",
            source_ref=f"{connector_type}:{sig}",
            dimension=target_dim,
            evidence_ref=f"{connector_type}:{sig}",
            authorization_ref=f"consent:{connector_type}:{scope}",
            verification_status="candidate_unverified",
            reason=f"{label}候选：{item['title']}{suffix}",
        )
        recorded.append({"title": item["title"], "when": item.get("when", ""), "deduplicated": res["deduplicated"], "event": res["event"]})

    conn = store.upsert_connector_sync(
        profile_id,
        connector_type=connector_type,
        scope=scope or "minimal_read_only",
        imported_count=len(recorded),
    )
    return {
        "connector": conn,
        "imported_count": len(recorded),
        "candidates": recorded,
        "honesty_note": "已按最小范围授权导入为未核验候选（0 分），不作健康/医学诊断；需用户手动确认后才计入正式成长值，且随时可一键撤权。",
    }


def revoke_local_connector(
    store: ImmortalStore,
    profile_id: str,
    *,
    connector_id: str,
    revoke_unverified_candidates: bool = True,
) -> dict[str, Any]:
    """Revoke a local connector authorization and optionally clean up its unverified candidates."""
    return store.revoke_connector(
        profile_id,
        str(connector_id or "").strip(),
        revoke_unverified_candidates=bool(revoke_unverified_candidates),
    )
