"""CLI entrypoint for Muse commercial monetization workflows (`muse business`)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence


def run_commercial_workflows_cli(argv: Sequence[str] | None = None) -> int:
    """Parse and dispatch `muse business` subcommands."""
    from muse import commercial_workflows as cw

    parser = argparse.ArgumentParser(
        prog="muse business",
        description="Muse 商业变现工作流统一 CLI（Commander 调度 · human.decision 复核 · RevenueLedger 核算）",
    )
    parser.add_argument("--workspace", default=str(cw._default_workspace()), help="工作区根目录（隔离演练时可指定临时目录）")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出所有开箱即用的商业变现工作流")

    p_ins = sub.add_parser("inspect", help="查看指定工作流的阶段、检查清单与约束")
    p_ins.add_argument("workflow_id")

    p_run = sub.add_parser("run", help="执行商业变现工作流直至人工复核闸门")
    p_run.add_argument("workflow_id")
    p_run.add_argument("--input", required=True, help="输入 brief JSON 文件路径")
    p_run.add_argument("--operator", default="user:local-operator")
    p_run.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))

    p_st = sub.add_parser("status", help="查看指定 run_id 的完整状态与任务链路")
    p_st.add_argument("run_id")

    p_rev = sub.add_parser("review", help="通过 TaskQueue human.decision 记录人工复核结论")
    p_rev.add_argument("run_id")
    p_rev.add_argument("--decision", required=True, choices=("approved", "rejected"))
    p_rev.add_argument("--actor", required=True, help="人类身份标识（必须以 user: 或 human: 开头）")
    p_rev.add_argument("--confirm", required=True, choices=("APPROVE", "REJECT"))
    p_rev.add_argument("--notes", default="")

    p_exp = sub.add_parser("export", help="导出经人工复核的平台草稿包或数字产品交付包")
    p_exp.add_argument("run_id")
    p_exp.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_rcpt = sub.add_parser("receipt", help="核验导出包哈希并签发本地交付回执")
    p_rcpt.add_argument("run_id")
    p_rcpt.add_argument("--delivered-to", default="local_operator_staging")
    p_rcpt.add_argument("--channel", default="local_verified_handoff")

    p_rv = sub.add_parser("revenue", help="查询关联的 RevenueLedger 已结算收入与单位经济毛利")
    p_rv.add_argument("run_id")
    p_rv.add_argument("--currency", default="USD")
    p_rv.add_argument("--record-cost-minor", type=int, default=None)
    p_rv.add_argument("--cost-kind", default="compute_cost", choices=("compute_cost", "tool_cost"))

    p_auto = sub.add_parser("autonomous", help="运行自主商业研究→评分→选题→生产→复盘周期 (Checkpoint 023/024)")
    p_auto.add_argument("--cycle-id", required=True)
    p_auto.add_argument("--seed-file", default=None, help="包含 research_sources 与 candidate_seeds 的 JSON 文件（与 --live-discover 二选一）")
    p_auto.add_argument("--live-discover", action="store_true", help="零种子模式：通过 BingRSSSearchAdapter 实时公网检索发现 >=10 个商机")
    p_auto.add_argument("--limit-per-query", type=int, default=4)
    p_auto.add_argument("--round", type=int, default=1)
    p_auto.add_argument("--operator", default="user:autonomous-operator")
    p_auto.add_argument("--human-reviewer", default=None)
    p_auto.add_argument("--auto-export", action="store_true")
    p_auto.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))
    p_auto.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_fb = sub.add_parser("feedback", help="录入真实观看/线索/试用反馈信号（仅计入信号，绝不冒充已结算收入）")
    p_fb.add_argument("run_id")
    p_fb.add_argument("--views", type=int, default=0)
    p_fb.add_argument("--likes", type=int, default=0)
    p_fb.add_argument("--leads", type=int, default=0)
    p_fb.add_argument("--inquiries", type=int, default=0)
    p_fb.add_argument("--notes", default="")
    p_fb.add_argument("--blockers", default="")
    p_fb.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_fb.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_opt = sub.add_parser("optimize", help="基于上一轮实测成本与质量执行下一轮自主优化")
    p_opt.add_argument("--prev-cycle", required=True)
    p_opt.add_argument("--new-cycle", required=True)
    p_opt.add_argument("--operator", default="user:autonomous-operator")
    p_opt.add_argument("--human-reviewer", default=None)
    p_opt.add_argument("--auto-export", action="store_true")
    p_opt.add_argument("--shot-source", default="pil", choices=("pil", "comfyui", "auto"))
    p_opt.add_argument("--data-origin", default="sandbox", choices=("sandbox", "test", "production"))

    p_tr = sub.add_parser("trace", help="查询从 opportunity_id 到 RevenueLedger 的完整商业追踪链")
    p_tr.add_argument("opportunity_id")

    p_ho = sub.add_parser("handoff", help="为已导出 run 生成人工发布交接包（Markdown + JSON）")
    p_ho.add_argument("run_id")

    p_pub = sub.add_parser("publish-receipt", help="录入人工确认的外部平台真实发布回执（绝不计为收入）")
    p_pub.add_argument("run_id")
    p_pub.add_argument("--platform", required=True, choices=tuple(cw._PLATFORM_URL_DOMAINS.keys()))
    p_pub.add_argument("--external-url", required=True)
    p_pub.add_argument("--external-id", required=True)
    p_pub.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_pub.add_argument("--notes", default="")

    p_rec = sub.add_parser("reconcile-settlement", help="基于官方结算对账单与确认 SHA-256 核验入账 RevenueLedger")
    p_rec.add_argument("run_id")
    p_rec.add_argument("--provider", required=True)
    p_rec.add_argument("--external-id", required=True)
    p_rec.add_argument("--amount-minor", required=True, type=int)
    p_rec.add_argument("--currency", default="USD")
    p_rec.add_argument("--statement", required=True, help="官方结算对账单本地路径")
    p_rec.add_argument("--statement-sha256", required=True, help="人工核验后的对账单 SHA-256")
    p_rec.add_argument("--actor", required=True, help="人类身份（user: 或 human:）")
    p_rec.add_argument("--note", default="")

    args = parser.parse_args(list(argv) if argv is not None else None)
    ws = Path(args.workspace).resolve()
    try:
        if args.command == "list":
            out: Any = {"workflows": cw.list_workflows()}
        elif args.command == "inspect":
            out = cw.inspect_workflow(args.workflow_id)
        elif args.command == "run":
            brief = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
            out = cw.run_commercial_workflow(
                ws,
                args.workflow_id,
                brief,
                operator=args.operator,
                shot_source=args.shot_source,
            )
        elif args.command == "status":
            out = cw.load_run_manifest(ws, args.run_id)
        elif args.command == "review":
            out = cw.review_commercial_run(
                ws,
                args.run_id,
                decision=args.decision,
                actor=args.actor,
                confirmation=args.confirm,
                notes=args.notes,
            )
        elif args.command == "export":
            out = cw.export_commercial_run(ws, args.run_id, data_origin=args.data_origin)
        elif args.command == "receipt":
            out = cw.issue_delivery_receipt(
                ws,
                args.run_id,
                delivered_to=args.delivered_to,
                channel=args.channel,
            )
        elif args.command == "revenue":
            out = cw.inspect_run_revenue(
                ws,
                args.run_id,
                currency=args.currency,
                record_cost_minor=args.record_cost_minor,
                cost_kind=args.cost_kind,
            )
        elif args.command == "autonomous":
            from muse.commercial_autonomy import fetch_live_market_candidates, run_autonomous_cycle
            if args.live_discover:
                seed_doc = fetch_live_market_candidates(limit_per_query=args.limit_per_query, round_number=args.round)
            elif args.seed_file:
                seed_doc = json.loads(Path(args.seed_file).read_text(encoding="utf-8-sig"))
            else:
                raise ValueError("must supply either --live-discover or --seed-file")
            out = run_autonomous_cycle(
                ws,
                cycle_id=args.cycle_id,
                research_sources=seed_doc.get("research_sources") or [],
                candidate_seeds=seed_doc.get("candidate_seeds") or [],
                round_number=args.round,
                operator=args.operator,
                human_reviewer=args.human_reviewer,
                auto_export_after_human_review=bool(args.auto_export),
                shot_source=args.shot_source,
                data_origin=args.data_origin,
            )
        elif args.command == "feedback":
            from muse.commercial_autonomy import record_commercial_feedback
            out = record_commercial_feedback(
                ws,
                args.run_id,
                views=args.views,
                likes=args.likes,
                leads=args.leads,
                inquiries=args.inquiries,
                tester_notes=args.notes,
                conversion_blockers=args.blockers,
                actor=args.actor,
                data_origin=args.data_origin,
            )
        elif args.command == "optimize":
            from muse.commercial_autonomy import optimize_next_round
            out = optimize_next_round(
                ws,
                prev_cycle_id=args.prev_cycle,
                new_cycle_id=args.new_cycle,
                operator=args.operator,
                human_reviewer=args.human_reviewer,
                auto_export_after_human_review=bool(args.auto_export),
                shot_source=args.shot_source,
                data_origin=args.data_origin,
            )
        elif args.command == "trace":
            from muse.commercial_autonomy import load_opportunity_lineage
            out = load_opportunity_lineage(ws, args.opportunity_id)
        elif args.command == "handoff":
            out = cw.generate_operator_handoff(ws, args.run_id)
        elif args.command == "publish-receipt":
            out = cw.record_platform_publish_receipt(
                ws,
                args.run_id,
                platform=args.platform,
                external_url=args.external_url,
                external_id=args.external_id,
                actor=args.actor,
                notes=args.notes,
            )
        elif args.command == "reconcile-settlement":
            out = cw.reconcile_verified_settlement(
                ws,
                args.run_id,
                provider=args.provider,
                external_id=args.external_id,
                amount_minor=args.amount_minor,
                currency=args.currency,
                statement_path=args.statement,
                statement_sha256=args.statement_sha256,
                actor=args.actor,
                note=args.note,
            )
        else:
            raise ValueError(f"unknown command: {args.command}")
    except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0
