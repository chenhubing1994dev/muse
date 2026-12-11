"""Status reader and CLI entrypoint extracted from muse.consciousness_loop."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from muse.inner_state import read_snapshot


def read_mind_status(workspace_root: str | Path) -> dict[str, Any]:
    from muse.consciousness_loop import (
        MAX_CYCLE_REASONING_SUMMARY_CHARS,
        MIND_STEP_KIND,
        _aggregate_reasoning_summary,
        _safe_reasoning_traces,
        summarize_reasoning,
    )
    """Read-only status for the Status API: never creates databases or writes state."""
    root = Path(workspace_root)
    mind = root / "data" / "mind"
    result: dict[str, Any] = {"inner_state": read_snapshot(mind / "state.json"), "recent_cycles": [], "pending_approvals": 0}
    journal = mind / "journal.sqlite3"
    if journal.is_file():
        try:
            # as_uri() percent-encodes spaces/CJK in Windows paths such as "D:\\My Projects\\Muse".
            with closing(sqlite3.connect(journal.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
                db.row_factory = sqlite3.Row
                rows = db.execute("SELECT cycle_id, started_at, finished_at, source, status, summary_json FROM mind_cycles "
                                  "ORDER BY started_at DESC LIMIT 10").fetchall()
                cycles: list[dict[str, Any]] = []
                for row in rows:
                    item = dict(row)
                    raw_summary = item.pop("summary_json", "{}")
                    try:
                        parsed_summary = json.loads(raw_summary or "{}")
                    except ValueError:
                        parsed_summary = {}
                    if not isinstance(parsed_summary, dict):
                        parsed_summary = {}
                    reflection = parsed_summary.get("reflection")
                    item["intent"] = reflection.get("intent") if isinstance(reflection, dict) else None
                    duration_ms = parsed_summary.get("duration_ms")
                    item["duration_ms"] = (
                        int(duration_ms)
                        if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool) and duration_ms >= 0
                        else None
                    )
                    traces = _safe_reasoning_traces(parsed_summary.get("reasoning_traces"), max_items=6)
                    item["reasoning_traces"] = traces
                    item["reasoning_summary"] = (
                        summarize_reasoning(parsed_summary.get("reasoning_summary"), max_chars=MAX_CYCLE_REASONING_SUMMARY_CHARS)
                        or _aggregate_reasoning_summary(traces)
                    )
                    cycles.append(item)
                result["recent_cycles"] = cycles
        except sqlite3.Error as exc:
            result["journal_error"] = type(exc).__name__
    tasks = root / "data" / "tasks" / "muse.sqlite3"
    if tasks.is_file():
        try:
            with closing(sqlite3.connect(tasks.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
                result["pending_approvals"] = int(db.execute(
                    "SELECT COUNT(*) FROM tasks WHERE status='waiting_approval' AND json_extract(payload_json,'$.kind')=?",
                    (MIND_STEP_KIND,)).fetchone()[0])
        except sqlite3.Error as exc:
            result["task_error"] = type(exc).__name__
    knowledge = root / "data" / "knowledge" / "muse.sqlite3"
    result["wiki_research_gaps"] = {
        "available": False,
        "active_claims": 0,
        "unread_sources": 0,
        "unaddressed_failures": 0,
    }
    if knowledge.is_file():
        try:
            with closing(sqlite3.connect(knowledge.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
                claims_n = int(db.execute(
                    "SELECT COUNT(*) FROM knowledge_nodes WHERE deleted_at IS NULL AND node_type='claim'"
                ).fetchone()[0])
                unread_n = int(db.execute(
                    "SELECT COUNT(*) FROM knowledge_nodes WHERE deleted_at IS NULL AND node_type='source' "
                    "AND json_extract(metadata_json, '$.fetch_status')='pending_fetch'"
                ).fetchone()[0])
                unaddr_fail_n = int(db.execute(
                    "SELECT COUNT(*) FROM knowledge_nodes f WHERE f.deleted_at IS NULL AND f.node_type='failure' "
                    "AND NOT EXISTS (SELECT 1 FROM knowledge_edges e WHERE (e.source_id=f.id OR e.target_id=f.id) "
                    "AND e.edge_type='addresses_gap')"
                ).fetchone()[0])
                result["wiki_research_gaps"] = {
                    "available": True,
                    "active_claims": claims_n,
                    "unread_sources": unread_n,
                    "unaddressed_failures": unaddr_fail_n,
                }
        except sqlite3.Error as exc:
            result["knowledge_error"] = type(exc).__name__
    return result


def _build_model(url: str | None, model: str | None, *, workspace: str | Path | None = None, disabled: bool = False):
    from muse.consciousness_loop import is_loopback_url
    if disabled:
        return None
    resolved_url = url
    resolved_model = model
    if not resolved_url and workspace is not None:
        try:
            from muse.ruflo_adapter import load_muse_model_config
            config = load_muse_model_config(workspace)
        except (OSError, ValueError):
            config = {}
        if config.get("provider") in {"llama_cpp", "lmstudio"} and config.get("base_url"):
            candidate = config["base_url"]
            if is_loopback_url(candidate):
                resolved_url = candidate
                if not resolved_model and config.get("model"):
                    resolved_model = config["model"]
    if not resolved_url:
        return None
    if not is_loopback_url(resolved_url):
        raise SystemExit("--llm-url must be a credential-free localhost/loopback URL; private context stays local")
    from muse.model_client import LMStudioClient
    return LMStudioClient(resolved_url, model=resolved_model, timeout=90.0, max_retries=2, bypass_proxies=True)


def run_consciousness_loop_cli(
    argv: list[str] | None = None,
    *,
    mind_loop_cls: Any,
    build_model_fn: Any = None,
) -> int:
    from muse.consciousness_loop import MIND_STEP_KIND
    parser = argparse.ArgumentParser(description="Muse mind loop: perceive, reflect, plan, gate, act, learn")
    parser.add_argument("--workspace", default=str(Path.cwd()))
    parser.add_argument("--llm-url", default=os.environ.get("MUSE_MIND_LLM_URL"), help="loopback OpenAI-compatible URL (defaults to config/muse.toml local route)")
    parser.add_argument("--model", default=os.environ.get("MUSE_MIND_MODEL"))
    parser.add_argument("--no-llm", action="store_true", help="disable local model and run deterministic heuristic mode only")
    parser.add_argument("--auto-approve", choices=("low", "none"), default="low")
    commands = parser.add_subparsers(dest="command", required=True)
    perceive = commands.add_parser("perceive", help="run one full cycle on an input")
    perceive.add_argument("text")
    commands.add_parser("tick", help="one autonomous heartbeat")
    run = commands.add_parser("run", help="foreground heartbeat loop (Ctrl+C stops)")
    run.add_argument("--interval", type=float, default=60.0)
    run.add_argument("--max-ticks", type=int, default=None)
    commands.add_parser("status")
    goal = commands.add_parser("goal", help="add an active goal")
    goal.add_argument("text")
    goal.add_argument("--priority", type=float, default=0.5)
    approve = commands.add_parser("approve", help="human approval of a parked mind_step ticket")
    approve.add_argument("task_id")
    approve.add_argument("--by", required=True)
    reject = commands.add_parser("reject", help="human rejection of a parked mind_step ticket")
    reject.add_argument("task_id")
    reject.add_argument("--by", required=True)
    reject.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    loop = mind_loop_cls(
        args.workspace,
        model=(build_model_fn or _build_model)(args.llm_url, args.model, workspace=args.workspace, disabled=args.no_llm),
        auto_approve=args.auto_approve,
    )
    if args.command == "perceive":
        output: Any = loop.perceive(args.text)
    elif args.command == "tick":
        output = loop.idle_tick()
    elif args.command == "run":
        try:
            output = {"ticks": loop.run(interval_seconds=args.interval, max_ticks=args.max_ticks)}
        except KeyboardInterrupt:
            output = {"stopped": "keyboard_interrupt"}
    elif args.command == "status":
        output = loop.status()
    elif args.command == "goal":
        output = loop.state.add_goal(args.text, priority=args.priority)
        loop.state.save()
    elif args.command in {"approve", "reject"}:
        cascaded: list[str] = []
        with loop._queue() as queue:
            task = queue.get(args.task_id)
            if task is None or task["payload"].get("kind") != MIND_STEP_KIND:
                print(json.dumps({"ok": False, "error": "not a mind_step ticket"}, ensure_ascii=False))
                return 2
            if args.command == "approve":
                updated = queue.approve(args.task_id, approved_by=args.by)
            else:
                updated = queue.cancel(args.task_id, cancelled_by=args.by, reason=args.reason)
                cascaded = loop._cascade_cancel(queue, [args.task_id])
                loop.state.apply_event("approval_rejected")
                loop.state.save()
        output = {"ok": True, "task_id": updated["id"], "status": updated["status"],
                  "cascaded_cancellations": cascaded,
                  "next": "run `muse-mind tick` to execute approved steps" if args.command == "approve" else None}
    else:  # pragma: no cover - argparse enforces choices
        parser.error("unknown command")
        return 2
    sys.stdout.write(json.dumps(output, ensure_ascii=False, indent=2, default=str) + "\n")
    return 0
