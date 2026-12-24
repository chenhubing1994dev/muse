"""HTTP API facade for Muse Money Center (CP024–CP025).

All read endpoints (GET) read directly from MoneyEngine + existing SSOT stores.
All write endpoints (POST) execute strictly inside a MuseCommander ticket via
``commander_routes.submit_and_wait(..., handler=HANDLER_MONEY_CENTER)``.
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from muse.commander_routes import DEFAULT_WAIT_SECONDS, HANDLER_MONEY_CENTER, submit_and_wait
from muse.live_market_research import run_live_opportunity_research
from muse.local_llm_advisor import run_live_research_with_local_synthesis
from muse.money_engine import MoneyEngine, MoneyEngineError
from muse.money_os import AutonomousMoneyOS
from muse.skill_registry import build_default_skill_registry, get_specialist_agent_profiles

MAX_BODY = 256 * 1024

_POST_ACTION_MAP: dict[str, str] = {
    "/api/v1/money-center/products": "register_product",
    "/api/v1/money-center/customers": "create_customer",
    "/api/v1/money-center/customers/stage": "update_customer_stage",
    "/api/v1/money-center/customers/outreach-draft": "generate_outreach_draft",
    "/api/v1/money-center/quotes": "create_quote",
    "/api/v1/money-center/quotes/adjust": "adjust_quote",
    "/api/v1/money-center/orders": "create_order",
    "/api/v1/money-center/orders/delivery-evidence": "attach_delivery_evidence",
    "/api/v1/money-center/orders/deliver": "mark_order_delivered",
    "/api/v1/money-center/orders/accept": "record_order_acceptance",
    "/api/v1/money-center/finance/reconcile": "reconcile_order_statement",
    "/api/v1/money-center/marketing/pack": "generate_marketing_pack",
    "/api/v1/money-center/autopilot/run": "run_autopilot_cycle",
    "/api/v1/money-center/research": "create_research_report",
    "/api/v1/money-center/research/live": "run_live_opportunity_research",
    "/api/v1/money-center/research/synthesize": "run_live_research_with_local_synthesis",
    "/api/v1/money-center/costs/analyze": "analyze_costs_and_quote_v2",
    "/api/v1/money-center/sales/bundle": "generate_sales_bundle",
    "/api/v1/money-center/orders/package-zip": "build_and_verify_delivery_zip",
    "/api/v1/money-center/optimize": "run_business_optimizer",
    "/api/v1/money-center/pain-points/mine": "mine_high_wtp_pain_points",
    "/api/v1/money-center/monte-carlo": "analyze_offer_and_monte_carlo",
    "/api/v1/money-center/lead-magnet/forge": "forge_interactive_lead_magnet",
    "/api/v1/money-center/cognition/tribunal": "run_dialectical_cognition_tribunal",
    "/api/v1/money-center/wealth-flywheel": "run_wealth_flywheel_blueprint",
    "/api/v1/money-center/wealth-factory/build": "build_sovereign_wealth_package",
    "/api/v1/money-center/wealth-factory/autopilot": "configure_wealth_autopilot",
    "/api/v1/money-center/wealth-factory/cruise-tick": "run_autonomous_wealth_cruise_tick",
    "/api/v1/money-center/wealth-factory/open-folder": "open_wealth_factory_folder",
    "/api/v1/money-center/quick-sale": "record_creator_quick_sale",
    "/api/v1/money-center/synergy/run": "run_synergy_omniflow",
    "/api/v1/money-center/meridians/evolve": "run_autonomous_creative_evolution",
    "/api/v1/money-center/meridians/break-block": "break_heart_demon_and_ignite",
    "/api/v1/money-center/omni/create": "run_omni_create_and_monetize",
    "/api/v1/money-center/hobby-suite/build": "build_hobby_monetize_suite",
    "/api/v1/money-center/joy-suite/build": "build_joy_boost_suite",
    "/api/v1/money-center/wow-universe/build": "build_wow_universe",
    "/api/v1/money-center/habit/build": "build_habit_experiment",
    "/api/v1/money-center/followup/scan": "scan_followup_radar",
    "/api/v1/money-center/daily-life/build": "build_daily_life_suite",
}

# Heavy Money Center actions (video rendering, cover cards, local LLM tribunal, live web research)
# routinely exceed Commander's 30s default handler timeout; give them bounded task-specific budgets.
_ACTION_WAIT_SECONDS: dict[str, float] = {
    "run_synergy_omniflow": 300.0,
    "build_sovereign_wealth_package": 300.0,
    "run_omni_create_and_monetize": 240.0,
    "run_autonomous_creative_evolution": 180.0,
    "run_autonomous_wealth_cruise_tick": 180.0,
    "run_live_research_with_local_synthesis": 120.0,
    "run_live_opportunity_research": 90.0,
    "run_dialectical_cognition_tribunal": 90.0,
    "break_heart_demon_and_ignite": 90.0,
    "build_hobby_monetize_suite": 90.0,
    "build_joy_boost_suite": 90.0,
    "build_wow_universe": 90.0,
    "build_daily_life_suite": 90.0,
    "build_and_verify_delivery_zip": 90.0,
}



KIT_TYPE_DIRS: dict[str, str] = {
    "hobby": "hobby_monetize_kits",
    "joy": "joy_boost_kits",
    "wow": "wow_universes",
    "daily": "daily_life_kits",
}

KIT_ALLOWED_MIMES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".ics": "text/calendar; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".mmd": "text/plain; charset=utf-8",
    ".zip": "application/zip",
    ".png": "image/png",
}

KIT_ATTACHMENT_EXTS = {".zip", ".ics", ".csv"}


def resolve_kit_preview_asset(
    workspace_root: str | Path,
    kit_type: str,
    run_id: str,
    filename: str,
) -> tuple[Path, str, bool] | None:
    """Safely resolve a kit asset inside ``data/<kit_dir>/<run_id>/<filename>``."""
    subdir = KIT_TYPE_DIRS.get(str(kit_type or "").strip().lower())
    if not subdir:
        return None
    rid = str(run_id or "").strip()
    fn = str(filename or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", rid):
        return None
    if not fn or "/" in fn or "\\" in fn or ".." in fn or "\x00" in fn:
        return None
    base_dir = (Path(workspace_root).resolve() / "data" / subdir / rid).resolve()
    target = (base_dir / fn).resolve()
    try:
        target.relative_to(base_dir)
    except ValueError:
        return None
    if not target.is_file():
        return None
    ext = target.suffix.lower()
    mime = KIT_ALLOWED_MIMES.get(ext)
    if not mime:
        return None
    return target, mime, (ext in KIT_ATTACHMENT_EXTS)


def _kit_url(kit_type: str, run_id: str, filename: str, *, download: bool = False) -> str:
    from urllib.parse import quote
    base = f"/api/v1/money-center/kit-preview/{kit_type}/{run_id}/{quote(filename)}"
    return f"{base}?download=1" if download else base


def _attach_kit_urls(result: dict[str, Any], kit_type: str, list_key: str, copy_text: str) -> dict[str, Any]:
    run_id = str(result.get("run_id") or "")
    items = result.get(list_key) or []
    for item in items:
        fn = str(item.get("file") or "")
        if fn and run_id:
            item["preview_url"] = _kit_url(kit_type, run_id, fn)
            item["download_url"] = _kit_url(kit_type, run_id, fn, download=True)
    cockpit = result.get("cockpit_path")
    if cockpit and run_id:
        result["preview_url"] = _kit_url(kit_type, run_id, Path(str(cockpit)).name)
    elif items and run_id:
        result["preview_url"] = items[0].get("preview_url")
    zip_p = result.get("zip_path")
    if zip_p and run_id:
        result["download_url"] = _kit_url(kit_type, run_id, Path(str(zip_p)).name, download=True)
    result["kit_type"] = kit_type
    result["copy_text"] = copy_text
    return result


def dispatch_money_center_action(workspace_root: str | Path, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Execute one MoneyEngine action (called exclusively from commander_routes.money_center_action_core)."""
    with MoneyEngine(workspace_root) as engine:
        if action == "register_product":
            return engine.register_product(**payload)
        if action == "create_customer":
            return engine.create_customer(**payload)
        if action == "update_customer_stage":
            return engine.update_customer_stage(**payload)
        if action == "generate_outreach_draft":
            return engine.generate_outreach_draft(**payload)
        if action == "create_quote":
            return engine.create_quote(**payload)
        if action == "adjust_quote":
            return engine.adjust_quote(**payload)
        if action == "create_order":
            return engine.create_order(**payload)
        if action == "attach_delivery_evidence":
            return engine.attach_delivery_evidence(**payload)
        if action == "mark_order_delivered":
            return engine.mark_order_delivered(**payload)
        if action == "record_order_acceptance":
            return engine.record_order_acceptance(**payload)
        if action == "reconcile_order_statement":
            return engine.reconcile_order_statement(**payload)
        if action == "generate_marketing_pack":
            return engine.generate_marketing_pack(**payload)
        if action == "run_autopilot_cycle":
            return engine.run_autopilot_cycle(**payload)
    if action == "run_live_opportunity_research":
        return run_live_opportunity_research(str(workspace_root), **payload)
    if action == "run_live_research_with_local_synthesis":
        return run_live_research_with_local_synthesis(str(workspace_root), **payload)
    with AutonomousMoneyOS(workspace_root) as mos:
        if action == "create_research_report":
            return mos.create_research_report(**payload)
        if action == "analyze_costs_and_quote_v2":
            return mos.analyze_costs_and_quote_v2(**payload)
        if action == "generate_sales_bundle":
            return mos.generate_sales_bundle(**payload)
        if action == "build_and_verify_delivery_zip":
            return mos.build_and_verify_delivery_zip(**payload)
        if action == "run_business_optimizer":
            return mos.run_business_optimizer(**payload)
    if action == "mine_high_wtp_pain_points":
        from muse.value_monetization_hub import mine_high_wtp_pain_points

        return mine_high_wtp_pain_points(workspace_root, **payload)
    if action == "analyze_offer_and_monte_carlo":
        from muse.value_monetization_hub import analyze_offer_and_monte_carlo

        return analyze_offer_and_monte_carlo(**payload)
    if action == "forge_interactive_lead_magnet":
        from muse.value_monetization_hub import forge_interactive_lead_magnet

        return forge_interactive_lead_magnet(workspace_root, **payload)
    if action == "run_dialectical_cognition_tribunal":
        from muse.deep_cognition import run_dialectical_tribunal

        return run_dialectical_tribunal(
            str(payload.get("question") or payload.get("topic") or ""),
            context=str(payload.get("context") or ""),
            prior=float(payload.get("prior", 0.50)),
            include_symbolic_lens=bool(payload.get("include_symbolic_lens", True)),
            use_local_llm=bool(payload.get("use_local_llm", True)),
            workspace=Path(workspace_root).resolve(),
        )
    if action == "run_wealth_flywheel_blueprint":
        from muse.value_monetization_hub import run_wealth_flywheel_blueprint

        return run_wealth_flywheel_blueprint(workspace_root, **payload)
    if action == "build_sovereign_wealth_package":
        from muse.autonomous_wealth_factory import build_sovereign_wealth_package

        return build_sovereign_wealth_package(workspace_root, **payload)
    if action == "configure_wealth_autopilot":
        from muse.autonomous_wealth_factory import configure_wealth_autopilot

        return configure_wealth_autopilot(workspace_root, **payload)
    if action == "run_autonomous_wealth_cruise_tick":
        from muse.autonomous_wealth_factory import run_autonomous_wealth_cruise_tick

        return run_autonomous_wealth_cruise_tick(workspace_root, force=bool(payload.get("force", True)))
    if action == "open_wealth_factory_folder":
        import os
        import subprocess
        import sys
        from muse.process_utils import no_console_window_kwargs

        fid = str(payload.get("factory_id") or "").strip()
        if not re.fullmatch(r"swf-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", fid):
            raise MoneyEngineError("invalid factory_id")
        ws = Path(workspace_root).resolve()
        target_dir = (ws / "data" / "commerce" / "wealth_factory" / fid).resolve()
        try:
            target_dir.relative_to(ws / "data" / "commerce" / "wealth_factory")
        except ValueError as exc:
            raise MoneyEngineError("path outside wealth_factory") from exc
        if not target_dir.is_dir():
            raise MoneyEngineError("factory output directory not found")
        opened = False
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer", str(target_dir)], **no_console_window_kwargs())
                opened = True
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target_dir)])
                opened = True
            else:
                subprocess.Popen(["xdg-open", str(target_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                opened = True
        except Exception:
            opened = False
        return {"opened": opened, "factory_id": fid, "folder_path": str(target_dir)}
    if action == "record_creator_quick_sale":
        from datetime import datetime, timezone

        ws = Path(workspace_root).resolve()
        title = str(payload.get("product_title") or "Muse 数字生产力工具包").strip()[:120]
        channel = re.sub(r"[^a-zA-Z0-9_-]", "", str(payload.get("channel") or "direct_sale"))[:32] or "direct_sale"
        buyer_note = str(payload.get("buyer_note") or "实盘成交买家").strip()[:80]
        curr = str(payload.get("currency") or "USD").strip().upper()
        if curr not in {"USD", "CNY", "HKD"}:
            curr = "USD"
        amount_val = max(0.01, float(payload.get("amount", 39.0)))
        amount_minor = max(1, int(round(amount_val * 100)))

        receipts_dir = ws / "data" / "commerce" / "creator_receipts"
        receipts_dir.mkdir(parents=True, exist_ok=True)
        ext_id = f"sale_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
        stmt_path = receipts_dir / f"{ext_id}.json"
        stmt_path.write_text(
            json.dumps(
                {
                    "external_id": ext_id,
                    "channel": channel,
                    "product_title": title,
                    "buyer_note": buyer_note,
                    "currency": curr,
                    "amount_minor": amount_minor,
                    "confirmed_by_creator_at": datetime.now(timezone.utc).isoformat(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with MoneyEngine(ws) as me:
            cust = me.create_customer(
                name=buyer_note,
                contact_channel="wechat",
                source=channel,
                needs_summary=title,
                budget_minor=amount_minor,
                currency=curr,
                stage="won",
                data_origin="real",
                actor="human:creator",
            )
            quote = me.create_quote(
                tier="standard",
                billing_model="per_project",
                currency=curr,
                cost_items={},
                quoted_price_minor=amount_minor,
                customer_id=cust["id"],
                data_origin="real",
                actor="human:creator",
            )
            order = me.create_order(
                customer_id=cust["id"],
                quote_id=quote["id"],
                approval_credential="creator_manual_sale_confirmation",
                data_origin="real",
                actor="human:creator",
            )
            reconciled = me.reconcile_order_statement(
                order_id=order["id"],
                provider=channel,
                external_id=ext_id,
                statement_path=stmt_path,
                amount_minor=amount_minor,
                actor="human:creator",
            )

        cultivation_bonus = 0
        try:
            from muse.eight_meridians_engine import ensure_unified_cultivator_profile
            from muse.immortal_store import ImmortalStore

            prof_info = ensure_unified_cultivator_profile(ws)
            with ImmortalStore(ws) as store:
                ev_sale = store.record_growth_event(
                    profile_id=prof_info["profile_id"],
                    idempotency_key=f"quick_sale:{ext_id}",
                    actor_kind="system",
                    event_type="project_milestone",
                    source_type="project_milestone",
                    source_ref=order["id"],
                    dimension="yangqi",
                    evidence_ref=str(stmt_path.relative_to(ws).as_posix()),
                    authorization_ref=f"creator_sale:{ext_id}",
                    verification_status="external_verified",
                    reason=f"真实售出「{title[:28]}」入账 {curr} {amount_val:.2f}",
                )
                cultivation_bonus = int(ev_sale.get("score_delta", 35))
        except Exception:
            cultivation_bonus = 0

        return {
            "order_id": order["id"],
            "external_id": ext_id,
            "currency": curr,
            "amount": amount_val,
            "cultivation_xp_awarded": cultivation_bonus,
            "reconciled": reconciled,
        }
    if action == "run_synergy_omniflow":
        from muse.unified_synergy_hub import run_synergy_omniflow

        return run_synergy_omniflow(workspace_root, **payload)
    if action == "run_autonomous_creative_evolution":
        from muse.eight_meridians_engine import run_autonomous_creative_evolution

        return run_autonomous_creative_evolution(workspace_root, **payload)
    if action == "break_heart_demon_and_ignite":
        from muse.eight_meridians_engine import break_heart_demon_and_ignite

        return break_heart_demon_and_ignite(workspace_root, **payload)
    if action == "run_omni_create_and_monetize":
        from muse.omni_monetize_hub import run_omni_create_and_monetize

        run_id = uuid.uuid4().hex[:10]
        safe_out = Path(workspace_root).resolve() / "data" / "omni_bundles" / f"omni_{run_id}"
        return run_omni_create_and_monetize(
            user_idea=payload.get("user_idea"),
            auto_research=bool(payload.get("auto_research", True)),
            formats=payload.get("formats"),
            output_dir=safe_out,
            color_grade=str(payload.get("color_grade") or "obsidian_gold"),
            enable_network_radar=bool(payload.get("enable_network_radar", False)),
            local_documents=payload.get("local_documents"),
            cookies_dir=Path(workspace_root).resolve() / "data" / "publish_cookies",
            scenario_type=payload.get("scenario_type"),
            scenario_params=payload.get("scenario_params") if isinstance(payload.get("scenario_params"), dict) else None,
        )
    if action == "build_hobby_monetize_suite":
        from muse.hobby_monetize_suite import build_hobby_monetize_suite

        res = build_hobby_monetize_suite(
            workspace_root,
            hobby=str(payload.get("hobby") or "咖啡"),
            unit_price=float(payload.get("unit_price") or 29.0),
            monthly_sales=int(payload.get("monthly_sales") or 30),
            domain=str(payload.get("domain") or "https://your-domain.example"),
            currency=str(payload.get("currency") or "USD"),
            theme=str(payload.get("theme") or "trust_light"),
        )
        best = res.get("best_payment_platform") or {}
        promos = res.get("promo_copies") or []
        ct = promos[1]["text"] if len(promos) > 1 else f"已整理好「{res.get('hobby')}」全套工具，净到手最高：{best.get('platform', '')}。"
        return _attach_kit_urls(res, "hobby", "modules", ct)
    if action == "build_joy_boost_suite":
        from muse.joy_boost_suite import build_joy_boost_suite

        res = build_joy_boost_suite(
            workspace_root,
            mood=str(payload.get("mood") or "累了想回血"),
            focus_note=str(payload.get("focus_note") or ""),
            wheel_items=payload.get("wheel_items") if isinstance(payload.get("wheel_items"), list) else None,
            theme=str(payload.get("theme") or "calm_warm"),
        )
        ct = f"今天的自我照顾已就位（状态：{res.get('mood')}）：先深呼吸、听一会儿雨声，再给自己点一次庆祝～"
        return _attach_kit_urls(res, "joy", "modules", ct)
    if action == "build_wow_universe":
        from muse.wow_studio_suite import build_wow_universe

        res = build_wow_universe(
            workspace_root,
            topic=str(payload.get("topic") or "AI Agent"),
            goal=str(payload.get("goal") or "从零构建震撼级认知与作品"),
            theme=str(payload.get("theme") or "trust_light"),
        )
        ct = f"我刚把「{res.get('topic')}」拆成了一整套互动指南（含全景导图、演讲稿、时间轴和雷达评分），打开就能一步步看懂！"
        return _attach_kit_urls(res, "wow", "modules", ct)
    if action == "build_habit_experiment":
        from muse.habit_experiment_engine import build_habit_experiment_plan

        out_dir = Path(workspace_root).resolve() / "data" / "habit_experiments"
        return build_habit_experiment_plan(
            str(payload.get("goal") or "每天 20 分钟最小行动"),
            days=int(payload.get("days") or 14),
            freeze_days=int(payload.get("freeze_days") or 2),
            output_dir=out_dir,
        )
    if action == "scan_followup_radar":
        from datetime import date, timedelta
        from muse.followup_radar import scan_followup_radar

        records = payload.get("records")
        demo_sample = False
        if not isinstance(records, list) or not records:
            demo_sample = True
            today = date.today()
            records = [
                {"client": "示例客户 A（咖啡入门）", "stage": "已发 L1 免费卡", "last_contact_date": (today - timedelta(days=5)).isoformat(), "note": "待轻声确认"},
                {"client": "示例客户 B（副业选品）", "stage": "沟通 L2 工具包", "last_contact_date": (today - timedelta(days=2)).isoformat(), "note": "明天温和跟进"},
                {"client": "示例客户 C（1v1 诊断）", "stage": "已约时间", "last_contact_date": today.isoformat(), "note": "正常推进"},
            ]
        res = scan_followup_radar(records, sla_days=int(payload.get("sla_days") or 3))
        res["demo_sample"] = demo_sample
        return res
    if action == "build_daily_life_suite":
        from muse.daily_life_suite import build_daily_life_suite

        t_arg = str(payload.get("theme") or "").strip() or None
        res = build_daily_life_suite(
            workspace_root,
            theme=t_arg,
            owner_name=str(payload.get("owner_name") or "我"),
        )
        ct = "已备好 20 个日常省心小工具（今天吃啥、算预算、查订阅、高情商回消息、打包清单、密码体检等），打开就能直接用。"
        return _attach_kit_urls(res, "daily", "tools", ct)
    raise MoneyEngineError(f"unsupported money center action: {action}")


def handle_money_center(
    method: str,
    path: str,
    query: str,
    raw_body: bytes,
    workspace_root: str | Path,
) -> tuple[int, dict[str, Any]]:
    """Handle GET/POST requests under ``/api/v1/money-center/*``."""
    qs = parse_qs(query or "")
    currency = (qs.get("currency", ["USD"])[0] or "USD").upper()
    origin_param = qs.get("data_origin", [None])[0]

    if method == "GET":
        try:
            with MoneyEngine(workspace_root) as engine:
                if path == "/api/v1/money-center/snapshot":
                    return 200, {"api_version": 1, "ok": True, "snapshot": engine.get_money_center_snapshot(currency=currency)}
                if path == "/api/v1/money-center/finance":
                    return 200, {"api_version": 1, "ok": True, "finance": engine.get_financial_summary(currency=currency)}
                if path == "/api/v1/money-center/products":
                    return 200, {"api_version": 1, "ok": True, "products": engine.list_products(data_origin=origin_param)}
                if path == "/api/v1/money-center/customers":
                    return 200, {"api_version": 1, "ok": True, "customers": engine.list_customers(data_origin=origin_param, mask_pii=True)}
                if path == "/api/v1/money-center/quotes":
                    return 200, {"api_version": 1, "ok": True, "quotes": engine.list_quotes(data_origin=origin_param)}
                if path == "/api/v1/money-center/orders":
                    return 200, {"api_version": 1, "ok": True, "orders": engine.list_orders(data_origin=origin_param)}
                if path == "/api/v1/money-center/marketing":
                    return 200, {"api_version": 1, "ok": True, "marketing_packs": engine.list_marketing_packs(data_origin=origin_param)}
                if path == "/api/v1/money-center/skills":
                    reg = build_default_skill_registry(workspace_root)
                    return 200, {
                        "api_version": 1,
                        "ok": True,
                        "skills": reg.list_skills(),
                        "specialists": get_specialist_agent_profiles(),
                    }
            with AutonomousMoneyOS(workspace_root) as mos:
                if path == "/api/v1/money-center/research":
                    return 200, {"api_version": 1, "ok": True, "research_reports": mos.list_research_reports(data_origin=origin_param)}
                if path == "/api/v1/money-center/costs":
                    return 200, {"api_version": 1, "ok": True, "cost_analyses": mos.list_cost_analyses_v2(data_origin=origin_param)}
                if path == "/api/v1/money-center/finance/report":
                    return 200, {"api_version": 1, "ok": True, "report": mos.get_operating_report(currency=currency)}
                if path == "/api/v1/money-center/timeline":
                    return 200, {"api_version": 1, "ok": True, "timeline": mos.get_commercial_timeline()}
            if path == "/api/v1/money-center/omni/radar":
                from muse.trend_idea_radar import scan_trend_ideas

                limit_raw = (qs.get("limit", ["5"])[0] or "5").strip()
                try:
                    top_k = max(1, min(12, int(limit_raw)))
                except ValueError:
                    top_k = 5
                kw = str(qs.get("keyword", qs.get("niche", [""]))[0] or "").strip()
                from muse.life_demand_scenarios import list_upcoming_holidays

                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "radar": scan_trend_ideas(keyword_filter=kw, top_k=top_k, enable_network=False),
                    "upcoming_holidays": list_upcoming_holidays(limit=5),
                }
            if path == "/api/v1/money-center/wealth-flywheel":
                from muse.value_monetization_hub import get_wealth_flywheel_overview

                focus_q = str(qs.get("focus", [""])[0] or "")
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "overview": get_wealth_flywheel_overview(workspace_root, focus_domain=focus_q),
                }
            if path == "/api/v1/money-center/wealth-factory/status":
                from muse.autonomous_wealth_factory import get_wealth_factory_status

                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "factory": get_wealth_factory_status(workspace_root),
                }
            if path == "/api/v1/money-center/synergy/snapshot":
                from muse.unified_synergy_hub import get_synergy_hub_snapshot

                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "synergy": get_synergy_hub_snapshot(workspace_root),
                }
            if path == "/api/v1/money-center/meridians/snapshot":
                from muse.eight_meridians_engine import build_eight_meridians_snapshot

                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "meridians": build_eight_meridians_snapshot(workspace_root),
                }
            if path == "/api/v1/money-center/opportunity-board":
                from muse.polymorphic_product_forge import discover_beginner_opportunity_board

                cat = str(qs.get("category", ["all"])[0] or "all")
                seed = str(qs.get("seed", [""])[0] or "")
                live = str(qs.get("live", ["0"])[0] or "0") == "1"
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "board": discover_beginner_opportunity_board(
                        workspace_root,
                        category=cat,
                        refresh_seed=seed,
                        enable_live_signals=live,
                        limit=6,
                    ),
                }
            if path == "/api/v1/money-center/wealth-factory/manifest":
                fid = str(qs.get("factory_id", [""])[0] or "").strip()
                if not re.fullmatch(r"swf-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", fid):
                    return 400, {"error": "invalid factory_id"}
                mp = Path(workspace_root).resolve() / "data" / "commerce" / "wealth_factory" / fid / "factory_manifest.json"
                if not mp.is_file():
                    return 404, {"error": "manifest not found"}
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "manifest": json.loads(mp.read_text(encoding="utf-8")),
                }
            if path == "/api/v1/money-center/lead-magnet/preview":
                slug = re.sub(r"[^a-zA-Z0-9_-]", "", str(qs.get("slug", [""])[0] or ""))
                lm_file = Path(workspace_root).resolve() / "data" / "commerce" / "lead_magnets" / slug / "index.html"
                if not slug or not lm_file.is_file():
                    return 404, {"error": "lead magnet not found"}
                return 200, {
                    "api_version": 1,
                    "ok": True,
                    "slug": slug,
                    "html": lm_file.read_text(encoding="utf-8"),
                }
            return 404, {"error": f"unknown money-center endpoint: {path}"}
        except MoneyEngineError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"money-center read error: {type(exc).__name__}"}

    if method == "POST":
        action = _POST_ACTION_MAP.get(path)
        if not action:
            return 404, {"error": f"unknown money-center write endpoint: {path}"}
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return 400, {"error": "invalid JSON body"}
        if not isinstance(body, dict):
            return 400, {"error": "JSON object body required"}

        request_key = str(body.pop("request_key", "") or f"mc-{action}-{uuid.uuid4().hex[:12]}")
        outcome = submit_and_wait(
            workspace_root,
            handler=HANDLER_MONEY_CENTER,
            route_args={"action": action, "payload": body},
            title=f"Money Center: {action}",
            objective=f"Execute Money Center action '{action}' under MuseCommander governance",
            request_key=request_key,
            wait_seconds=_ACTION_WAIT_SECONDS.get(action, DEFAULT_WAIT_SECONDS),
        )
        if outcome["status"] == "succeeded":
            return 200, {
                "api_version": 1,
                "ok": True,
                "action": action,
                "ticket_id": outcome["ticket_id"],
                "receipt_sha256": outcome["receipt_sha256"],
                "result": outcome["output"],
            }
        if outcome["status"] == "pending_approval":
            return 202, {
                "api_version": 1,
                "ok": False,
                "status": "pending_approval",
                "ticket_id": outcome["ticket_id"],
                "detail": "action requires human approval",
            }
        if outcome.get("gate"):
            return 409, {"error": "commander gate closed", "gate": outcome["gate"], "ticket_id": outcome["ticket_id"]}
        return 400, {
            "error": outcome.get("detail") or outcome.get("error_code") or f"money-center action failed ({outcome['status']})",
            "ticket_id": outcome["ticket_id"],
        }

    return 405, {"error": "method not allowed"}
