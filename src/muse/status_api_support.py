"""Support helpers, video job runner, and CLI entrypoint for Muse status_api."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from muse.agent_registry import AgentRegistry
from muse.error_journal import record_suppressed_error
from muse.improvement import ImprovementStore


def build_agent_org_chart(agent_db: str | Path, *, limit: int = 500) -> dict[str, object]:
    """Return the bounded, display-safe reporting tree without exposing runtime secrets."""
    with AgentRegistry(agent_db) as registry:
        return registry.org_chart(limit=limit)


def build_agents(agent_db: str | Path, *, limit: int = 100) -> list[dict[str, Any]]:
    """Return display-safe Agent state and aggregate outcome metrics."""
    with AgentRegistry(agent_db) as registry:
        agents = registry.list_agents(limit=limit)
        return [{
            "agent_id": agent["agent_id"], "role": agent["role"],
            "title": agent["title"], "reports_to": agent["reports_to"],
            "display_name": agent["display_name"], "capabilities": agent["capabilities"],
            "source": agent["source"], "enabled": agent["enabled"],
            "status": agent["status"], "last_seen_at": agent["last_seen_at"],
            "stale_after_seconds": agent["stale_after_seconds"],
            "reported_state": agent.get("reported_state"),
            "reported_at": agent.get("reported_at"),
            "reported_source": agent.get("reported_source"),
            "current_task_id": agent["current_task_id"],
            "effectiveness": registry.effectiveness(str(agent["agent_id"])),
        } for agent in agents]


def build_feedback(improvement_db: str | Path, *, limit: int = 50) -> list[dict[str, Any]]:
    """Return only allowlisted feedback fields; no free-text or identifiers."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ImprovementStore(improvement_db) as store:
        rows = store.list_feedback(limit=limit)
    return [
        {key: row[key] for key in ("category", "tag", "severity", "created_at")}
        for row in rows
    ]


def build_improvements(improvement_db: str | Path, *, limit: int = 25) -> list[dict[str, Any]]:
    """Return bounded proposal summaries, excluding arbitrary metadata and audit notes."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with ImprovementStore(improvement_db) as store:
        rows = store.list_proposals()
    return [
        {
            key: row[key]
            for key in ("id", "title", "status", "priority", "created_at", "updated_at")
        }
        for row in rows[:limit]
    ]


def run_status_video_job(
    job_id: str,
    payload: dict[str, Any],
    *,
    video_jobs: dict[str, dict[str, Any]],
    video_jobs_lock: Any,
    video_job_slot: Any,
    initiatives_path: Path | None,
    products_path: Path | None,
    video_product_builder_cls: Any,
    discover_media_tools_fn: Callable[[], Any],
) -> None:
    """Execute a local-asset video product job on behalf of status_api."""
    from muse.initiative_engine import InitiativeStore

    with video_jobs_lock:
        video_jobs[job_id]["status"] = "running"
    try:
        if initiatives_path is not None:
            with InitiativeStore(initiatives_path) as attempts:
                attempts.mark_video_attempt_running(job_id)
        workspace = products_path.parent.parent if products_path is not None else Path.cwd()
        builder = video_product_builder_cls(workspace)
        if payload.get("mode", "local_assets") == "prompt_to_video":
            raise RuntimeError(
                "AI video generation must use Commander VideoTaskWorker after persisted approval and admission"
            )
        result = builder.build_from_source(
            payload["source"], payload["title"], audio_name=payload.get("audio"),
            audio_mode=payload.get("audio_mode", "music"),
            narration_script=payload.get("narration_script"),
            aspect_ratio=payload.get("aspect_ratio", "16:9"), fps=payload.get("fps", 30),
            image_seconds=payload.get("image_seconds", 4.0), encoder=payload.get("encoder", "auto"),
            creator_initiative_id=payload.get("creator_initiative_id"),
            evolution_cycle_id=payload.get("evolution_cycle_id"),
            motion_profile=payload.get("motion_profile", "none"),
        )
        if result.get("recipe_sha256") != payload.get("recipe_sha256"):
            raise RuntimeError("video product recipe fingerprint does not match the submitted attempt")
        visual_review_evidence = {"status": "unavailable", "reason": "product_store_not_configured", "can_publish": False}
        if products_path is not None:
            try:
                from muse.video_visual_evidence import create_visual_review_evidence_pack
                inventory = discover_media_tools_fn()
                media_tools = {item.tool_id: item.executable for item in inventory.tools}
                visual_review_evidence = create_visual_review_evidence_pack(
                    products_path, result["initiative_id"], result["version_id"],
                    ffmpeg_path=media_tools.get("ffmpeg"), ffprobe_path=media_tools.get("ffprobe"),
                )
            except Exception as evidence_error:
                visual_review_evidence = {
                    "status": "unavailable", "reason": str(evidence_error)[:240],
                    "can_publish": False, "human_review_required": True,
                }
        if initiatives_path is not None:
            with InitiativeStore(initiatives_path) as attempts:
                attempts.complete_video_attempt(
                    job_id, initiative_id=result["creator_initiative_id"],
                    product_id=result["initiative_id"], version_id=result["version_id"],
                    mp4_sha256=result["mp4_sha256"], package_sha256=result["package_sha256"],
                    manifest_sha256=result.get("manifest_sha256"),
                )
        outcome = {"status": "succeeded", "visual_review_evidence": visual_review_evidence, "product": {
            "initiative_id": result["initiative_id"], "version_id": result["version_id"],
            "title": result["title"], "kind": "video_creator",
            "creator_initiative_id": result["creator_initiative_id"],
            "ledger_event_id": result["ledger_event_id"],
            "mp4_sha256": result["mp4_sha256"], "package_sha256": result["package_sha256"],
        }}
    except Exception as exc:
        initiative_id = payload.get("creator_initiative_id")
        if initiatives_path is not None:
            try:
                with InitiativeStore(initiatives_path) as attempts:
                    attempts.fail_video_attempt(
                        job_id, failure_code="video.product_job_failed",
                        error_type=type(exc).__name__,
                    )
                    if isinstance(initiative_id, str):
                        attempts.record_product_failure(
                            initiative_id, failure_code="video.product_job_failed",
                            error_type=type(exc).__name__,
                            evolution_cycle_id=payload.get("evolution_cycle_id"),
                        )
            except Exception as _muse_suppressed:
                record_suppressed_error("status_api.py:1673", _muse_suppressed)
        outcome = {"status": "failed", "error": str(exc)[:500]}
    finally:
        video_job_slot.release()
    with video_jobs_lock:
        video_jobs[job_id].update(outcome, updated_at=datetime.now(timezone.utc).isoformat())


def run_status_api_cli(
    argv: list[str] | None = None,
    *,
    create_status_server_fn: Callable[..., tuple[Any, str]],
) -> int:
    """Parse CLI flags and run the loopback Muse status API server."""
    parser = argparse.ArgumentParser(description="Start Muse loopback status and structured-feedback API")
    parser.add_argument("--task-db", required=True)
    parser.add_argument("--progress-db", required=True)
    parser.add_argument("--capability-db", required=True)
    parser.add_argument("--agent-db")
    parser.add_argument("--improvement-db")
    parser.add_argument("--knowledge-db")
    parser.add_argument("--report-dir")
    parser.add_argument("--products-dir")
    parser.add_argument("--gpu-resource-db")
    parser.add_argument("--memory-db")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    task_root = Path(args.task_db).resolve().parent.parent
    knowledge_db = args.knowledge_db or str(task_root / "research" / "knowledge.sqlite3")
    report_dir = args.report_dir or str(task_root / "research" / "reports")
    products_dir = args.products_dir or str(task_root / "products")
    gpu_resource_db = args.gpu_resource_db or str(task_root / "gpu-resources.sqlite3")
    memory_db = args.memory_db or str(task_root / "memory" / "muse.sqlite3")

    for db_arg in (args.task_db, args.progress_db, args.capability_db, args.agent_db, args.improvement_db, knowledge_db, gpu_resource_db, memory_db):
        if db_arg:
            Path(db_arg).parent.mkdir(parents=True, exist_ok=True)
    Path(report_dir).mkdir(parents=True, exist_ok=True)
    Path(products_dir).mkdir(parents=True, exist_ok=True)

    if not Path(knowledge_db).exists():
        try:
            from muse.research_knowledge import ResearchKnowledgeStore
            with ResearchKnowledgeStore(knowledge_db):
                pass
        except Exception:
            pass

    server, token = create_status_server_fn(
        task_db=args.task_db, progress_db=args.progress_db,
        capability_db=args.capability_db, agent_db=args.agent_db,
        improvement_db=args.improvement_db, port=args.port,
        knowledge_db=knowledge_db if Path(knowledge_db).exists() else None,
        report_dir=report_dir if Path(report_dir).is_dir() else None,
        products_dir=products_dir if Path(products_dir).is_dir() else None,
        gpu_resource_db=gpu_resource_db,
        memory_db=memory_db,
    )
    print(json.dumps({"address": "127.0.0.1", "port": server.server_address[1], "token": token}))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
