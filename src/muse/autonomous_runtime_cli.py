"""CLI entrypoint and local workflow enqueue helper extracted from muse.autonomous_runtime."""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def enqueue_local_workflow_impl(
    database: str | Path,
    title: str,
    steps: list[dict[str, Any]],
    *,
    supervisor_cls: Any,
    task_queue_cls: Any,
) -> dict[str, Any]:
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise ValueError("title must be 1-160 characters")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise ValueError("steps must contain 1-8 allowlisted actions")
    allowed = supervisor_cls.WORKFLOW_ACTIONS
    for step in steps:
        if not isinstance(step, dict) or set(step) - {"action", "query"} or step.get("action") not in allowed:
            raise ValueError("workflow contains an unsupported action or field")
        if "query" in step and step["action"] != "knowledge_search":
            raise ValueError("query is only valid for knowledge_search")
        if step["action"] == "knowledge_search" and (
            not isinstance(step.get("query"), str) or not step["query"].strip() or len(step["query"]) > 1000
        ):
            raise ValueError("knowledge_search requires a query of 1-1000 characters")
    with task_queue_cls(database) as queue:
        return queue.enqueue(
            title.strip(), {"kind": "local_workflow", "steps": steps,
                            "execution_mode": "deterministic_local", "model_required": False},
            recovery_policy="retry", idempotency_key="local-workflow:" + uuid.uuid4().hex,
        )


def run_autonomous_runtime_cli(
    argv: Sequence[str] | None = None,
    *,
    supervisor_cls: Any,
    state_store_cls: Any,
    enqueue_local_workflow_fn: Any,
) -> int:
    project_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Run Muse local autonomy; contextual review uses an explicit loopback-model opt-in"
    )
    parser.add_argument("--task-db", default=str(project_root / "data/tasks/muse.sqlite3"))
    parser.add_argument("--routine-db", default=str(project_root / "data/routines/muse.sqlite3"))
    parser.add_argument("--state-db", default=str(project_root / "data/autonomy/runtime.sqlite3"))
    parser.add_argument("--improvement-db", default=str(project_root / "data/improvements/muse.sqlite3"))
    parser.add_argument("--knowledge-db", default=str(project_root / "data/research/knowledge.sqlite3"))
    parser.add_argument("--reminder-db", default=str(project_root / "data/reminders/muse.sqlite3"))
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser(
        "run", help="start foreground supervisor; contextual review is opt-in and loopback-only"
    )
    run.add_argument("--poll-seconds", type=int, default=5)
    once = sub.add_parser("once", help="run one supervisor tick; local model review is opt-in")

    def add_contextual_review_options(command_parser: argparse.ArgumentParser) -> None:
        command_parser.add_argument(
            "--enable-contextual-review", action="store_true",
            help="explicitly enable review-only analysis through the configured local loopback model",
        )
        command_parser.add_argument(
            "--contextual-review-timeout", type=float, default=90.0,
            help="local contextual-review model timeout in seconds (1-180; default: 90)",
        )

    add_contextual_review_options(run)
    add_contextual_review_options(once)
    sub.add_parser("research-once", help="run one bookmark-led autonomous research cycle")
    sub.add_parser("status", help="show runtime, queue and routine status")
    sub.add_parser("pause", help="pause work while retaining runtime heartbeat")
    sub.add_parser("resume", help="resume a paused runtime")
    sub.add_parser("stop", help="ask the active runtime to stop")
    enqueue = sub.add_parser("enqueue", help="queue a bounded deterministic local workflow")
    enqueue.add_argument("--title", required=True)
    enqueue.add_argument("--steps-json", required=True,
                         help='JSON list, e.g. [{"action":"queue_snapshot"},{"action":"knowledge_lint"}]')
    args = parser.parse_args(argv)
    contextual_review_handler = None
    if getattr(args, "enable_contextual_review", False):
        try:
            from muse.contextual_inquiry_local_review import build_local_contextual_review_handler
            contextual_review_handler = build_local_contextual_review_handler(
                project_root, timeout_seconds=args.contextual_review_timeout,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            parser.error(f"cannot enable local contextual review: {exc}")

    video_admission_runtime = None
    if args.command in {"once", "run"} and os.environ.get("MUSE_ENABLE_VIDEO_WORKER", "").strip() == "1":
        try:
            from muse.video_admission_runtime import build_video_admission_runtime
            video_admission_runtime = build_video_admission_runtime(
                project_root, task_database=Path(args.task_db).resolve(),
            )
            readiness = video_admission_runtime.readiness()
            if readiness.get("status") != "ready":
                print(
                    "Muse video worker remains fail-closed: "
                    + str(readiness.get("reason") or "admission preflight is not ready"),
                    file=sys.stderr,
                )
        except (OSError, ValueError, RuntimeError) as exc:
            print(
                f"Muse video admission runtime unavailable; no video task will be claimed: "
                f"{type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            video_admission_runtime = None

    try:
        supervisor = supervisor_cls(
            task_db=args.task_db, routine_db=args.routine_db, state_db=args.state_db,
            improvement_db=args.improvement_db, knowledge_db=args.knowledge_db,
            reminder_db=args.reminder_db,
            memory_db=str(project_root / "data/memory/muse.sqlite3"),
            conversation_db=str(project_root / "data/conversations/muse.sqlite3"),
            workspace=project_root,
            contextual_review_handler=contextual_review_handler,
            video_admission_provider=video_admission_runtime,
            video_admission_request_factory=(
                video_admission_runtime.request_factory if video_admission_runtime is not None else None
            ),
        )
        if args.command == "status":
            print(json.dumps(supervisor.status(), ensure_ascii=False, indent=2))
        elif args.command in {"pause", "resume", "stop"}:
            target = {"pause": "paused", "resume": "running", "stop": "stopping"}[args.command]
            with state_store_cls(args.state_db) as state:
                result = state.set_control(target)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "enqueue":
            steps = json.loads(args.steps_json)
            task = enqueue_local_workflow_fn(args.task_db, args.title, steps)
            print(json.dumps({"task_id": task["id"], "status": task["status"],
                              "execution_mode": "deterministic_local", "model_used": False},
                             ensure_ascii=False, indent=2))
        elif args.command == "once":
            supervisor.ensure_default_routines()
            print(json.dumps(supervisor.run_tick(), ensure_ascii=False, indent=2))
        elif args.command == "research-once":
            print(json.dumps(supervisor._autonomous_research({"workspace": supervisor.workspace}), ensure_ascii=False, indent=2))
        elif args.command == "run":
            stats = supervisor.run_forever(poll_seconds=args.poll_seconds)
            print(json.dumps({"stopped": True, **stats}, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Muse autonomous runtime: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    finally:
        if video_admission_runtime is not None:
            try:
                video_admission_runtime.close()
            except Exception as exc:
                print(
                    f"Muse video admission registry cleanup warning: {type(exc).__name__}",
                    file=sys.stderr,
                )
    return 0
