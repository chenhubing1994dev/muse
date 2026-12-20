"""Unified CLI for Muse Autonomous Money Operating System (`muse money ...`, CP027–CP030).

All read subcommands query MoneyEngine / AutonomousMoneyOS directly.
All write subcommands route strictly through MuseCommander (`HANDLER_MONEY_CENTER`)
so CLI invocations obey the same approval, kill-switch, receipt, and audit invariants.
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Sequence

from muse.audit import verify_chained_file
from muse.commander_routes import HANDLER_MONEY_CENTER, submit_and_wait
from muse.money_engine import MoneyEngine, MoneyEngineError
from muse.money_os import AutonomousMoneyOS


def _default_workspace() -> Path:
    return Path(__file__).resolve().parents[2]


def _run_commander_action(workspace: Path, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    outcome = submit_and_wait(
        workspace,
        handler=HANDLER_MONEY_CENTER,
        route_args={"action": action, "payload": payload},
        title=f"CLI Money: {action}",
        objective=f"Execute CLI money action '{action}' through MuseCommander",
        request_key=f"cli-money-{action}-{uuid.uuid4().hex[:12]}",
    )
    if outcome["status"] != "succeeded":
        raise MoneyEngineError(outcome.get("detail") or f"commander action failed: {outcome['status']}")
    return {
        "ok": True,
        "action": action,
        "ticket_id": outcome["ticket_id"],
        "receipt_sha256": outcome["receipt_sha256"],
        "result": outcome["output"],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="muse money", description="Muse Autonomous Money Operating System CLI")
    parser.add_argument("--workspace", default="", help="Workspace root directory (default: repo root)")
    parser.add_argument("--currency", default="USD", help="ISO-4217 currency code (default: USD)")
    parser.add_argument("--origin", choices=["real", "simulation"], default=None, help="Filter by data_origin")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Show Money Center overview & audit health")
    sub.add_parser("opportunities", help="List commercial opportunities")
    sub.add_parser("products", help="List registered products")
    sub.add_parser("costs", help="List Cost Intelligence 2.0 analyses")
    sub.add_parser("customers", help="List CRM customers (PII masked)")
    sub.add_parser("delivery", help="List orders & delivery receipt status")
    sub.add_parser("finance", help="Show REAL vs SIMULATION financial summary")
    sub.add_parser("profit", help="Show REAL product & customer profit rankings")
    sub.add_parser("report", help="Generate full operating report & anomaly alerts")
    sub.add_parser("audit", help="Verify MoneyEngine tamper-evident audit chain")

    p_research = sub.add_parser("research", help="List or create a structured commercial research report")
    p_research.add_argument("--live", action="store_true", help="Fetch real public GitHub market signals")
    p_research.add_argument("--synthesize", action="store_true", help="Synthesize ESTIMATED blueprint via local LM Studio")
    p_research.add_argument("--model", default="", help="Optional preferred local LM Studio model ID")
    p_research.add_argument("--query", default="", help="Live market search query (used with --live)")
    p_research.add_argument("--title", default="")
    p_research.add_argument("--target", default="")
    p_research.add_argument("--cost-minor", type=int, default=500)
    p_research.add_argument("--price-minor", type=int, default=4900)
    p_research.add_argument("--counter", default="需先通过种子客户实测验证付费意愿")
    p_research.add_argument("--data-origin", choices=["real", "simulation"], default="real")

    p_prod = sub.add_parser("product", help="Product Factory operations (e.g. `muse money product create`)")
    p_prod_sub = p_prod.add_subparsers(dest="product_cmd", required=True)
    p_pc = p_prod_sub.add_parser("create", help="Register a product via MuseCommander")
    p_pc.add_argument("--name", required=True)
    p_pc.add_argument("--type", dest="product_type", default="digital_product_kit")
    p_pc.add_argument("--version", default="1.0.0")
    p_pc.add_argument("--package-path", default="")
    p_pc.add_argument("--data-origin", choices=["real", "simulation"], default="real")

    p_quote = sub.add_parser("quote", help="List quotes or show a specific quote (`muse money quote show <id>`)")
    p_quote.add_argument("quote_action", nargs="?", default="list")
    p_quote.add_argument("quote_id", nargs="?", default="")

    p_orders = sub.add_parser("orders", help="List orders or show a specific order (`muse money orders show <id>`)")
    p_orders.add_argument("order_action", nargs="?", default="list")
    p_orders.add_argument("order_id", nargs="?", default="")

    p_opt = sub.add_parser("optimize", help="Run Autonomous Business Optimizer via MuseCommander")
    p_opt.add_argument("--data-origin", choices=["real", "simulation"], default="real")

    p_fac = sub.add_parser("factory", help="Sovereign Wealth & Productivity Factory (one-click or autonomous hunt & build)")
    p_fac.add_argument("factory_action", choices=["build", "hunt", "status", "autopilot-on", "autopilot-off"], default="build", nargs="?")
    p_fac.add_argument("--topic", default="", help="Topic/niche to build (omit with `hunt` for autonomous discovery)")
    p_fac.add_argument("--target", default="中小团队与独立创作者")
    p_fac.add_argument("--starter-price", type=float, default=49.0)
    p_fac.add_argument("--pro-price", type=float, default=249.0)
    p_fac.add_argument("--language", choices=["zh-CN", "zh-HK"], default="zh-CN")
    p_fac.add_argument("--no-video", action="store_true", help="Skip MP4 promo video render for ultra-fast software-only build")
    p_fac.add_argument("--data-origin", choices=["real", "simulation"], default="simulation")

    p_syn = sub.add_parser("synergy", help="Unified Five-Pillar Synergy Omniflow (Memory -> Research -> Video -> Wealth -> Evolution)")
    p_syn.add_argument("synergy_action", choices=["run", "status"], default="run", nargs="?")
    p_syn.add_argument("--goal", default="", help="Natural language goal/topic (leave empty for autonomous opportunity discovery)")
    p_syn.add_argument("--mode", choices=["smart_auto", "full_loop", "research_only", "video_only", "wealth_pack"], default="smart_auto")
    p_syn.add_argument("--target", default="")
    p_syn.add_argument("--starter-price", type=float, default=29.0)
    p_syn.add_argument("--pro-price", type=float, default=79.0)
    p_syn.add_argument("--language", choices=["zh-CN", "zh-HK"], default="zh-CN")
    p_syn.add_argument("--no-video", action="store_true", help="Skip MP4 render when running full_loop")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    workspace = Path(args.workspace).resolve() if args.workspace else _default_workspace()
    currency = str(args.currency or "USD").upper()

    try:
        if args.command == "status":
            with MoneyEngine(workspace) as eng:
                out: Any = eng.get_money_center_snapshot(currency=currency)["overview"]
        elif args.command == "opportunities":
            with MoneyEngine(workspace) as eng:
                out = {"opportunities": eng.get_money_center_snapshot(currency=currency)["opportunities"]}
        elif args.command == "products":
            with MoneyEngine(workspace) as eng:
                out = {"products": eng.list_products(data_origin=args.origin)}
        elif args.command == "product" and args.product_cmd == "create":
            out = _run_commander_action(
                workspace,
                "register_product",
                {
                    "name": args.name,
                    "product_type": args.product_type,
                    "version": args.version,
                    "package_path": args.package_path,
                    "data_origin": args.data_origin,
                },
            )
        elif args.command == "research":
            if args.live and args.query and args.synthesize:
                out = _run_commander_action(
                    workspace,
                    "run_live_research_with_local_synthesis",
                    {
                        "query": args.query,
                        "target_customer": args.target or "独立创作者与中小科技团队",
                        "estimated_cost_minor": args.cost_minor,
                        "estimated_price_minor": args.price_minor,
                        "currency": currency,
                        "data_origin": args.data_origin,
                        "model": args.model,
                    },
                )
            elif args.live and args.query:
                out = _run_commander_action(
                    workspace,
                    "run_live_opportunity_research",
                    {
                        "query": args.query,
                        "target_customer": args.target or "独立创作者与中小科技团队",
                        "estimated_cost_minor": args.cost_minor,
                        "estimated_price_minor": args.price_minor,
                        "currency": currency,
                        "data_origin": args.data_origin,
                    },
                )
            elif args.title:
                out = _run_commander_action(
                    workspace,
                    "create_research_report",
                    {
                        "title": args.title,
                        "target_customer": args.target or "中小科技团队与创作者",
                        "market_demand": {"summary": f"CLI 发起调研：{args.title}", "epistemic_status": "ESTIMATED"},
                        "pain_points": ["本地化部署复杂", "云端按次付费成本高"],
                        "competitors": [],
                        "competitor_price_range": {"min_minor": 1900, "max_minor": 19900, "epistemic_status": "ESTIMATED"},
                        "estimated_cost_minor": args.cost_minor,
                        "estimated_price_minor": args.price_minor,
                        "currency": currency,
                        "evidence_sources": [],
                        "counter_evidence": [args.counter],
                        "validation_tasks": ["采集公开竞品报价与 5 位目标用户访谈"],
                        "data_origin": args.data_origin,
                    },
                )
            else:
                with AutonomousMoneyOS(workspace) as mos:
                    out = {"research_reports": mos.list_research_reports(data_origin=args.origin)}
        elif args.command == "costs":
            with AutonomousMoneyOS(workspace) as mos:
                out = {"cost_analyses_v2": mos.list_cost_analyses_v2(data_origin=args.origin)}
        elif args.command == "quote":
            with MoneyEngine(workspace) as eng:
                if args.quote_action == "show" and args.quote_id:
                    out = eng.get_quote(args.quote_id)
                else:
                    out = {"quotes": eng.list_quotes(data_origin=args.origin)}
        elif args.command == "customers":
            with MoneyEngine(workspace) as eng:
                out = {"customers": eng.list_customers(data_origin=args.origin, mask_pii=True)}
        elif args.command == "orders":
            with MoneyEngine(workspace) as eng:
                if args.order_action == "show" and args.order_id:
                    out = eng.get_order(args.order_id)
                else:
                    out = {"orders": eng.list_orders(data_origin=args.origin)}
        elif args.command == "delivery":
            with MoneyEngine(workspace) as eng:
                orders = eng.list_orders(data_origin=args.origin)
                out = {
                    "deliveries": [
                        {
                            "order_id": o["id"],
                            "order_status": o["order_status"],
                            "artifact_count": len(o["delivery_artifacts"]),
                            "receipt_sha256": o["delivery_receipt"].get("receipt_sha256", ""),
                            "data_origin": o["data_origin"],
                        }
                        for o in orders
                    ]
                }
        elif args.command == "finance":
            with MoneyEngine(workspace) as eng:
                out = eng.get_financial_summary(currency=currency)
        elif args.command == "profit":
            with MoneyEngine(workspace) as eng:
                fin = eng.get_financial_summary(currency=currency)
                out = {
                    "currency": currency,
                    "real_net_profit_formatted": fin["real"]["real_net_profit_formatted"],
                    "product_profit_ranking": fin["real"]["product_profit_ranking"],
                    "customer_profit_ranking": fin["real"]["customer_profit_ranking"],
                }
        elif args.command == "report":
            with AutonomousMoneyOS(workspace) as mos:
                out = mos.get_operating_report(currency=currency)
        elif args.command == "optimize":
            out = _run_commander_action(workspace, "run_business_optimizer", {"data_origin": args.data_origin})
        elif args.command == "factory":
            from muse.autonomous_wealth_factory import get_wealth_factory_status

            act = args.factory_action
            if act == "status":
                out = get_wealth_factory_status(workspace)
            elif act in {"autopilot-on", "autopilot-off"}:
                out = _run_commander_action(
                    workspace,
                    "configure_wealth_autopilot",
                    {"enabled": act == "autopilot-on", "focus_domain": args.topic, "language": args.language},
                )
            else:
                out = _run_commander_action(
                    workspace,
                    "build_sovereign_wealth_package",
                    {
                        "topic": args.topic,
                        "target_buyer": args.target,
                        "autonomous_hunt": (act == "hunt" or not args.topic.strip()),
                        "render_promo_video": not bool(args.no_video),
                        "starter_price_usd": args.starter_price,
                        "pro_price_usd": args.pro_price,
                        "language": args.language,
                        "data_origin": args.data_origin,
                    },
                )
        elif args.command == "synergy":
            from muse.unified_synergy_hub import get_synergy_hub_snapshot

            if args.synergy_action == "status":
                out = get_synergy_hub_snapshot(workspace)
            else:
                out = _run_commander_action(
                    workspace,
                    "run_synergy_omniflow",
                    {
                        "goal": args.goal,
                        "mode": args.mode,
                        "target_buyer": args.target,
                        "starter_price_usd": args.starter_price,
                        "pro_price_usd": args.pro_price,
                        "language": args.language,
                        "render_video": not bool(args.no_video),
                    },
                )
        elif args.command == "audit":
            with MoneyEngine(workspace) as eng:
                check = verify_chained_file(eng.audit_log_path) if eng.audit_log_path.exists() else {"ok": True, "count": 0}
                out = {"audit_log": str(eng.audit_log_path), "verification": check}
        else:
            parser.print_help()
            return 2
    except MoneyEngineError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
