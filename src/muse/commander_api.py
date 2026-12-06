"""HTTP surface for Muse Commander, mounted inside status_api's authenticated handler.

Routes (loopback + Bearer + Origin are enforced by status_api before dispatch here):
  GET  /api/v1/commander/status      task counts, safety state, receipt-chain verdict
  GET  /api/v1/commander/approvals   tickets waiting for a human decision
  GET  /api/v1/commander/capacity    observed host capacity (unknown stays unknown)
  GET  /api/v1/commander/adapters    four-state adapter health
  GET  /api/v1/commander/fleet       expert fleet executor bindings
  POST /api/v1/commander/approve     {"task_id", "approved_by": "user:…", "confirmation": "APPROVE"}
  POST /api/v1/commander/cancel      {"task_id", "by": "user:…"}
  POST /api/v1/commander/kill        {"actor": "user:…", "reason", "confirmation": "KILL"}
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

MAX_BODY = 65536
PREFIX = "/api/v1/commander/"


def commander_root(workspace_root: str | Path) -> Path:
    # Single resolver shared with commander_routes / commander_gate (honours MUSE_COMMANDER_ROOT).
    from muse.commander_gate import commander_root as shared_root
    return shared_root(workspace_root)


def _approvals(root: Path) -> list[dict[str, Any]]:
    db = root / "tasks.sqlite3"
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        rows = con.execute("SELECT id, title, payload_json, created_at FROM tasks WHERE status='waiting_approval' "
                           "ORDER BY created_at LIMIT 200").fetchall()
    finally:
        con.close()
    out = []
    for task_id, title, payload_json, created_at in rows:
        payload = json.loads(payload_json or "{}")
        out.append({"task_id": task_id, "title": title, "created_at": created_at,
                    "risk": payload.get("risk"), "risk_reasons": payload.get("risk_reasons", []),
                    "plan_id": payload.get("plan_id"), "goal": payload.get("goal")})
    return out


def handle_commander(method: str, path: str, raw: bytes, workspace_root: str | Path) -> tuple[int, dict[str, Any]]:
    from muse.muse_commander import MuseCommander

    route = path[len(PREFIX):] if path.startswith(PREFIX) else ""
    root = commander_root(workspace_root)
    if method == "GET":
        if route == "capacity":
            return 200, {"api_version": 1, "capacity": MuseCommander.capacity()}
        if route == "adapters":
            from muse.adapter_hub import health_report
            return 200, {"api_version": 1, "adapters": health_report()}
        if route == "fleet":
            from muse.expert_fleet import fleet_health
            return 200, {"api_version": 1, "fleet": fleet_health()}
        if route == "rust-skills":
            from muse.rust_skill_bridge import rust_health_report
            return 200, {"api_version": 1, "rust_skill_core": rust_health_report()}
        if route == "autoresearch":
            from muse.autoresearch_runner import list_autoresearch_experiments
            return 200, {"api_version": 1, "experiments": list_autoresearch_experiments(workspace_root, limit=50)}
        if route == "research-gaps":
            from muse.research_wiki import ResearchWiki
            wiki_db = Path(workspace_root).resolve() / "data" / "research" / "knowledge.sqlite3"
            if not wiki_db.is_file():
                return 200, {"api_version": 1, "gaps": {"counts": {}, "prioritized_next_topics": []}}
            with ResearchWiki(wiki_db) as wiki:
                return 200, {"api_version": 1, "gaps": wiki.detect_knowledge_gaps(limit=50)}
        if route == "approvals":
            return 200, {"api_version": 1, "approvals": _approvals(root)}
        if route == "status":
            from muse.muse_commander import unified_queue_snapshot
            from muse.rust_skill_bridge import rust_health_report
            from muse.task_store_governance import audit_task_store_consistency
            with MuseCommander(root) as commander:
                payload = commander.status()
                payload["unified_queue"] = unified_queue_snapshot(workspace_root, commander_db=commander.task_db)
                try:
                    payload["queue_consistency"] = audit_task_store_consistency(
                        workspace_root, commander_db=commander.task_db
                    )
                except Exception as exc:
                    payload["queue_consistency"] = {"verdict": "error", "error": str(exc)[:200]}
                try:
                    payload["rust_skill_core"] = rust_health_report()
                except Exception as exc:
                    payload["rust_skill_core"] = {
                        "ok": False,
                        "available": False,
                        "backend": "unavailable",
                        "error": str(exc)[:200],
                    }
                return 200, {"api_version": 1, "status": payload}
        return 404, {"error": "unknown commander route"}
    if method != "POST":
        return 405, {"error": "method not allowed"}
    body_limit = 65536 if route.startswith("autoresearch/") else 4096
    if len(raw) > body_limit:
        return 413, {"error": "body too large"}
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 400, {"error": "invalid JSON"}
    if not isinstance(body, dict):
        return 400, {"error": "JSON object required"}
    try:
        if route == "autoresearch/submit":
            if body.get("confirmation") != "SUBMIT-AUTORESEARCH":
                return 400, {"error": "explicit SUBMIT-AUTORESEARCH confirmation required"}
            title = str(body.get("title") or "").strip()
            hypothesis = str(body.get("hypothesis") or "").strip()
            baseline_script = str(body.get("baseline_script") or "")
            candidate_script = str(body.get("candidate_script") or "")
            objective_metric = str(body.get("objective_metric") or "").strip()
            direction = str(body.get("direction") or "minimize").strip()
            if not title or len(title) > 160 or not hypothesis or len(hypothesis) > 2000 or not objective_metric or len(objective_metric) > 80:
                return 400, {"error": "title, hypothesis and objective_metric are required and bounded"}
            if direction not in {"minimize", "maximize"}:
                return 400, {"error": "direction must be minimize or maximize"}
            if not baseline_script.strip() or not candidate_script.strip() or len(baseline_script) > 24000 or len(candidate_script) > 24000:
                return 400, {"error": "baseline_script and candidate_script must be non-empty bounded Python scripts"}
            min_imp = float(body.get("minimum_improvement", 0.0) or 0.0)
            timeout_s = max(5, min(300, int(body.get("timeout_seconds", 60) or 60)))
            from muse.autoresearch_runner import submit_autoresearch_experiment
            submitted = submit_autoresearch_experiment(
                workspace_root,
                title=title,
                hypothesis=hypothesis,
                baseline_script=baseline_script,
                candidate_script=candidate_script,
                objective_metric=objective_metric,
                direction=direction,
                minimum_improvement=min_imp,
                timeout_seconds=timeout_s,
                commander_root=root,
            )
            return 201, {"api_version": 1, "submission": submitted}
        if route == "autoresearch/approve":
            if body.get("confirmation") != "APPROVE-AUTORESEARCH":
                return 400, {"error": "explicit APPROVE-AUTORESEARCH confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not approved_by.startswith(("user:", "human:")):
                return 403, {"error": "Autoresearch approval requires a human identity (user: or human:)"}
            exp_id = str(body.get("experiment_id") or "").strip()
            from muse.autoresearch_runner import approve_autoresearch_experiment
            approved_exp = approve_autoresearch_experiment(
                workspace_root, exp_id, approved_by=approved_by, commander_root=root
            )
            return 200, {"api_version": 1, "approval": approved_exp}
        if route == "autoresearch/run":
            if body.get("confirmation") != "RUN-APPROVED-AUTORESEARCH":
                return 400, {"error": "explicit RUN-APPROVED-AUTORESEARCH confirmation required"}
            exp_id = str(body.get("experiment_id") or "").strip()
            sandbox_mode = str(body.get("sandbox_mode") or "auto").strip()
            from muse.autoresearch_runner import run_approved_autoresearch_experiment
            outcome = run_approved_autoresearch_experiment(
                workspace_root, exp_id, commander_root=root, sandbox_mode=sandbox_mode
            )
            http_code = 200 if outcome.get("ok") else (409 if outcome.get("status") == "waiting_approval" else 422)
            return http_code, {"api_version": 1, "outcome": outcome}
        if route == "autoresearch/promote":
            if body.get("confirmation") != "PROMOTE-AUTORESEARCH":
                return 400, {"error": "explicit PROMOTE-AUTORESEARCH confirmation required"}
            approved_by = str(body.get("approved_by") or "").strip()
            if not approved_by.startswith(("user:", "human:")):
                return 403, {"error": "Autoresearch promotion requires a human identity (user: or human:)"}
            exp_id = str(body.get("experiment_id") or "").strip()
            base_test = str(body.get("baseline_test_script") or "")
            cand_test = str(body.get("candidate_test_script") or "")
            if not base_test.strip() or not cand_test.strip() or len(base_test) > 24000 or len(cand_test) > 24000:
                return 400, {"error": "baseline_test_script and candidate_test_script must be non-empty bounded scripts"}
            from muse.autoresearch_runner import validate_and_promote_autoresearch_proposal
            promo = validate_and_promote_autoresearch_proposal(
                workspace_root,
                exp_id,
                approved_by=approved_by,
                baseline_test_script=base_test,
                candidate_test_script=cand_test,
                commander_root=root,
            )
            return (200 if promo.get("ok") else 422), {"api_version": 1, "promotion": promo}

        if route == "research-gaps/enqueue":
            if body.get("confirmation") != "ENQUEUE-NEXT-RESEARCH":
                return 400, {"error": "explicit ENQUEUE-NEXT-RESEARCH confirmation required"}
            max_tasks = max(1, min(10, int(body.get("max_tasks", 3) or 3)))
            from muse.workflow_a import enqueue_next_round_research_from_gaps
            out = enqueue_next_round_research_from_gaps(workspace_root, max_tasks=max_tasks, commander_root=root)
            return 201, {"api_version": 1, "next_round": out}

        with MuseCommander(root) as commander:
            if route == "approve":
                if body.get("confirmation") != "APPROVE":
                    return 400, {"error": "explicit APPROVE confirmation required"}
                task_id = str(body.get("task_id", ""))
                approved = commander.approve(task_id, approved_by=str(body.get("approved_by", "")))
                execution = None
                handler = str((approved.get("payload") or {}).get("handler", ""))
                if handler.startswith("route."):
                    # Commander-routed API tickets have a known in-process handler: run it now.
                    from muse.commander_routes import build_route_handlers
                    for name, fn in build_route_handlers(workspace_root).items():
                        commander.register_handler(name, fn)
                    execution = commander.run_next(task_id=task_id, timeout_seconds=30)
                    execution = {"status": execution.get("status"), "task_id": execution.get("task_id")}
                return 200, {"api_version": 1, "task": approved, "execution": execution}
            if route == "cancel":
                by = str(body.get("by", ""))
                if not by.startswith(("user:", "human:")):
                    return 403, {"error": "cancel requires a human identity"}
                return 200, {"api_version": 1, "result": commander.cancel(str(body.get("task_id", "")), by=by,
                                                                           reason=str(body.get("reason", ""))[:500])}
            if route == "kill":
                actor = str(body.get("actor", ""))
                if body.get("confirmation") != "KILL" or not actor.startswith(("user:", "human:")):
                    return 400, {"error": "explicit KILL confirmation and human actor required"}
                return 200, {"api_version": 1, "result": commander.kill(actor=actor, reason=str(body.get("reason", "manual"))[:300])}
    except PermissionError as exc:
        return 403, {"error": str(exc)[:300]}
    except (ValueError, RuntimeError) as exc:
        return 409, {"error": str(exc)[:300]}
    return 404, {"error": "unknown commander route"}
