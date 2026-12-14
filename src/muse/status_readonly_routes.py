"""Read-only GET route dispatchers extracted from muse.status_api."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs

from muse.cyber_cosmos import (
    build_agent_galaxy,
    build_celestial_catalog,
    build_knowledge_graph,
    build_knowledge_node_enriched,
    build_prometheus_core,
)
from muse.status_dashboard import build_capabilities


def dispatch_readonly_get(
    handler: Any,
    parsed: Any,
    *,
    workspace_root: Path,
    task_path: Path,
    progress_path: Path,
    capability_path: Path,
    improvement_path: Path | None,
    knowledge_path: Path | None,
    reports_path: Path | None,
    products_path: Path | None,
    agent_path: Path | None,
    initiatives_path: Path | None,
    daemon: Any,
    pipeline: Any,
    discover_media_tools: Callable[..., Any],
    inspect_video_engines: Callable[..., Any],
    _commander_planner_readiness: Callable[..., Any],
) -> bool:
    from muse import status_api as _sa

    build_agent_org_chart = _sa.build_agent_org_chart
    build_agents = _sa.build_agents
    build_claim_dossier = _sa.build_claim_dossier
    build_feedback = _sa.build_feedback
    build_improvement_detail = _sa.build_improvement_detail
    build_improvements = _sa.build_improvements
    build_inspirations = _sa.build_inspirations
    build_self_improvement_status = _sa.build_self_improvement_status
    if re.fullmatch(r"/api/v1/initiatives/[0-9a-f]{32}/performance", parsed.path):
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(503, {"error": "initiative store is not configured"})
            return True
        initiative_id = parsed.path.split("/")[4]
        from muse.initiative_engine import InitiativeStore
        with InitiativeStore(initiatives_path) as initiatives:
            try:
                snapshots = initiatives.list_performance(initiative_id=initiative_id, limit=100)
                summary = initiatives.aggregate_performance(initiative_id=initiative_id)
                analysis = initiatives.analyze_performance(initiative_id=initiative_id)
            except KeyError:
                handler._send(404, {"error": "initiative not found"})
                return True
        handler._send(200, {"api_version": 1, "snapshots": snapshots, "summary_by_currency": summary, "analysis": analysis})
    elif parsed.path == "/api/v1/video-attempts":
        if initiatives_path is None or not initiatives_path.is_file():
            handler._send(200, {"api_version": 1, "metrics": {
                "total": 0, "succeeded": 0, "failed": 0, "queued": 0,
                "running": 0, "leased": 0, "pending": 0,
                "terminal": 0, "success_rate": None,
                "success_rate_numerator": 0, "success_rate_denominator": 0,
                "scope": "persisted_video_attempts",
            }, "attempts": [], "attempts_truncated": False})
            return True
        from muse.initiative_engine import InitiativeStore
        with InitiativeStore(initiatives_path) as attempts_store:
            metrics = attempts_store.aggregate_video_attempt_metrics()
            # Product library returns up to 100 versions; expose the ledger maximum so older products can still resolve exact attempts.
            attempts = attempts_store.list_video_attempts(limit=200, prioritize_active=True)
        metrics["success_rate_numerator"] = metrics["succeeded"]
        metrics["success_rate_denominator"] = metrics["terminal"]
        public_attempts = [{
            "attempt_id": item["attempt_id"], "mode": item["mode"],
            "status": item["status"], "created_at": item["created_at"],
            "started_at": item["started_at"], "finished_at": item["finished_at"],
            "initiative_id": item["initiative_id"], "evolution_cycle_id": item["evolution_cycle_id"] or None,
            "product_id": item["product_id"], "version_id": item["version_id"],
            "failure_code": item["failure_code"], "error_type": item["error_type"],
            "worker_id": item.get("worker_id"), "lease_expires_at": item.get("lease_expires_at"),
            "attempt_count": item.get("attempt_count", 0),
            "cancel_requested": bool(item.get("cancel_requested", 0)),
        } for item in attempts]
        handler._send(200, {
            "api_version": 1, "metrics": metrics, "attempts": public_attempts,
            "attempts_truncated": metrics["total"] > len(attempts),
        })
    elif parsed.path == "/api/v1/daemon/status":
        handler._send(200, {"api_version": 1, **daemon.status()})
    elif parsed.path == "/api/v1/pipelines/recipes":
        handler._send(200, {"api_version": 1, "recipes": pipeline.recipes()})
    elif parsed.path == "/api/v1/pipelines/jobs":
        limit = int(parse_qs(parsed.query).get("limit", ["30"])[0])
        handler._send(200, {"api_version": 1, "count": len(pipeline.list_jobs(limit=limit)),
                         "jobs": pipeline.list_jobs(limit=limit)})
    elif re.fullmatch(r"/api/v1/pipelines/jobs/[0-9a-f]{32}", parsed.path):
        job_id = parsed.path.rsplit("/", 1)[-1]
        job = pipeline.get_job(job_id)
        if job is None:
            handler._send(404, {"error": "pipeline job not found"})
        else:
            handler._send(200, {"api_version": 1, "job": job})
    elif parsed.path == "/api/v1/video-engines":
        inventory = discover_media_tools()
        tools = {item.tool_id: item.executable for item in inventory.tools}
        engines = inspect_video_engines(timeout_seconds=0.5)
        handler._send(200, {
            "api_version": 1,
            "ffmpeg_available": bool(tools.get("ffmpeg")),
            "ffprobe_available": bool(tools.get("ffprobe")),
            "ffmpeg_version": inventory.ffmpeg_version,
            "hardware_encoders": list(inventory.hardware_encoders),
            "comfyui": engines["comfyui"],
            "velorn": engines["velorn"],
            "commander_planner": _commander_planner_readiness(),
        })
    elif parsed.path == "/api/v1/fusion/jobs":
        from muse.skill_fusion import SkillFusionService
        limit = int(parse_qs(parsed.query).get("limit", ["20"])[0])
        service = SkillFusionService(workspace_root, capability_path)
        handler._send(200, {"api_version": 1, "jobs": service.list_recent(limit=limit)})
    elif re.fullmatch(r"/api/v1/fusion/jobs/[a-f0-9]{32}", parsed.path):
        from muse.skill_fusion import SkillFusionService
        fusion_id = parsed.path.rsplit("/", 1)[-1]
        result = SkillFusionService(workspace_root, capability_path).get(fusion_id)
        if result is None:
            handler._send(404, {"error": "fusion submission not found"})
        else:
            handler._send(200, {"api_version": 1, "fusion": result})
    elif parsed.path == "/api/v1/capabilities":
        handler._send(200, {"api_version": 1, "capabilities": build_capabilities(capability_path)})
    elif parsed.path == "/api/v1/feedback":
        if improvement_path is None:
            handler._send(503, {"error": "feedback store is not configured"})
            return True
        limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
        feedback = build_feedback(improvement_path, limit=limit)
        handler._send(200, {"api_version": 1, "count": len(feedback), "feedback": feedback})
    elif parsed.path == "/api/v1/self-improvement":
        if improvement_path is None:
            handler._send(503, {"error": "improvement store is not configured"})
            return True
        handler._send(200, {"api_version": 1, **build_self_improvement_status(improvement_path, progress_path)})
    elif parsed.path == "/api/v1/improvements":
        if improvement_path is None:
            handler._send(503, {"error": "improvement store is not configured"})
            return True
        proposals = build_improvements(improvement_path)
        handler._send(200, {"api_version": 1, "count": len(proposals), "proposals": proposals})
    elif parsed.path.startswith("/api/v1/improvements/"):
        if improvement_path is None:
            handler._send(503, {"error": "improvement store is not configured"})
            return True
        proposal_id = parsed.path.rsplit("/", 1)[-1]
        detail = build_improvement_detail(improvement_path, proposal_id)
        if detail is None:
            handler._send(404, {"error": "proposal not found"})
        else:
            handler._send(200, {"api_version": 1, "proposal": detail})
    elif parsed.path == "/api/v1/prometheus/core":
        handler._send(200, {
            "api_version": 1,
            **build_prometheus_core(
                task_db=task_path,
                progress_db=progress_path,
                capability_db=capability_path,
                improvement_db=improvement_path,
                knowledge_db=knowledge_path,
                report_dir=reports_path,
                products_dir=products_path,
            ),
        })
    elif parsed.path == "/api/v1/galaxy":
        handler._send(200, {
            "api_version": 1,
            **build_agent_galaxy(
                task_path,
                agent_db=agent_path,
                capability_db=capability_path,
            ),
        })
    elif parsed.path == "/api/v1/metaphysics/celestial":
        handler._send(200, {"api_version": 1, **build_celestial_catalog()})
    elif re.fullmatch(r"/api/v1/knowledge/claims/[0-9a-f]{32}/dossier", parsed.path):
        if knowledge_path is None or not knowledge_path.is_file():
            handler._send(503, {"error": "knowledge store is not configured"})
            return True
        claim_id = parsed.path.split("/")[-2]
        evidence_limit = int(parse_qs(parsed.query).get("evidence_limit", ["12"])[0])
        dossier = build_claim_dossier(knowledge_path, claim_id, evidence_limit=evidence_limit)
        if dossier is None:
            handler._send(404, {"error": "claim not found"})
        else:
            handler._send(200, {"api_version": 1, "dossier": dossier})
    elif parsed.path == "/api/v1/knowledge/graph":
        qs = parse_qs(parsed.query)
        limit = int(qs.get("limit", ["160"])[0])
        raw_type = qs.get("node_type", [None])[0]
        node_type = raw_type if raw_type else None
        raw_query = qs.get("q", [None])[0]
        query_text = raw_query if raw_query else None
        handler._send(200, {
            "api_version": 1,
            **build_knowledge_graph(
                knowledge_path,
                limit=limit,
                node_type=node_type,
                query=query_text,
            ),
        })
    elif re.fullmatch(r"/api/v1/knowledge/nodes/[0-9a-f]{32}", parsed.path):
        if knowledge_path is None or not knowledge_path.is_file():
            handler._send(503, {"error": "knowledge store is not configured"})
            return True
        node_id = parsed.path.rsplit("/", 1)[-1]
        detail = build_knowledge_node_enriched(knowledge_path, node_id)
        if detail is None:
            handler._send(404, {"error": "knowledge node not found"})
        else:
            handler._send(200, {"api_version": 1, **detail})
    elif parsed.path == "/api/v1/agents":
        if agent_path is None:
            agents = []
            org_chart = {"nodes": [], "edges": [], "total": 0, "truncated": False, "unresolved_parent_count": 0}
        else:
            limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
            if not 1 <= limit <= 200:
                raise ValueError("limit must be between 1 and 200")
            agents = build_agents(agent_path, limit=limit)
            org_chart = build_agent_org_chart(agent_path, limit=500)
        handler._send(200, {
            "api_version": 1, "registry_configured": agent_path is not None,
            "count": len(agents), "agents": agents, "org_chart": org_chart,
        })
    elif parsed.path == "/api/v1/inspirations":
        if knowledge_path is None:
            handler._send(503, {"error": "inspiration store is not configured"})
            return True
        limit = int(parse_qs(parsed.query).get("limit", ["50"])[0])
        inspirations = build_inspirations(knowledge_path, limit=limit)
        handler._send(200, {"api_version": 1, "count": len(inspirations), "inspirations": inspirations})
    elif parsed.path.startswith("/api/v1/fascon/"):
        from muse.fascon_api import handle_fascon_get
        f_status, f_body = handle_fascon_get(parsed.path)
        handler._send(f_status, f_body)
    else:
        return False
    return True
