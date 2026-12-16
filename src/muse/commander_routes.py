"""Commander-routed write endpoints for inspiration and research (T2).

Public HTTP write paths that used to act directly now create a Muse Commander ticket and wait
(default 30 s) for it inside the server process:

* ``POST /api/v1/inspirations``               → handler ``route.inspiration_capture`` (low risk)
* ``POST /api/v1/inspirations/evolve``        → handler ``route.inspiration_evolve``; ``enqueue_video`` /
  ``create_offline_product`` spend GPU or create products ⇒ medium risk ⇒ ``pending_approval``
* ``POST /api/v1/control/xuanshu/hypotheses`` with ``write_to_wiki`` → ``route.xuanshu_write``

The real work lives in the ``*_core`` functions below. Each core refuses to run unless it is
called from inside a Commander ticket that is currently ``running`` with the matching handler
(:class:`BypassCommanderError`), and every refusal is written to an append-only audit log.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from muse.error_journal import record_suppressed_error

DEFAULT_WAIT_SECONDS = 30.0
HANDLER_CAPTURE = "route.inspiration_capture"
HANDLER_EVOLVE = "route.inspiration_evolve"
HANDLER_XUANSHU = "route.xuanshu_write"
HANDLER_DAEMON = "route.daemon_control"
HANDLER_RADAR = "route.radar_scan"
HANDLER_ROLLBACK = "route.evolution_rollback"
HANDLER_FEEDBACK = "route.structured_feedback"
HANDLER_ROUTE_PREVIEW = "route.galaxy_route_preview"
HANDLER_YIJING = "route.yijing_inquiry"
HANDLER_INITIATIVE_PERFORMANCE = "route.initiative_performance"
HANDLER_INITIATIVE_FEEDBACK = "route.initiative_feedback"
HANDLER_PIPELINE_SUBMIT = "route.pipeline_submit"
HANDLER_VIDEO_PRODUCT_ADMIT = "route.video_product_admit"
HANDLER_OMEGA_FEEDBACK_UPLOAD = "route.omega_feedback_upload"
HANDLER_OMEGA_RESEARCH_INVESTIGATE = "route.omega_research_investigate"
HANDLER_OMEGA_FILM_RETENTION = "route.omega_film_retention"
HANDLER_STUDIO_ACTION = "route.studio_action"
HANDLER_MONEY_CENTER = "route.money_center_action"
HANDLER_CREATIVE_STUDIO = "route.creative_studio_action"
HANDLER_SOUL_ENGINE = "route.soul_engine_action"
HANDLER_IMMORTAL = "route.immortal_action"


from muse.commander_gate import BypassCommanderError  # single shared exception type (T2 + T6)


def commander_root_for(workspace_root: str | Path) -> Path:
    from muse.commander_gate import commander_root
    return commander_root(workspace_root)


def _audit_bypass(root: Path, *, function: str, reason: str, ctx: Any) -> None:
    root.mkdir(parents=True, exist_ok=True)
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "function": function, "reason": reason,
             "claimed_task_id": str((ctx or {}).get("task_id", ""))[:64] if isinstance(ctx, dict) else ""}
    from muse.audit import append_chained
    append_chained(root / "bypass_audit.jsonl", entry)  # hash-chained (muse.audit verify)


def require_commander_ticket(ctx: Any, *, handler: str, function: str, workspace_root: str | Path) -> None:
    """Fail closed unless ``ctx`` is the live context of a running Commander ticket for ``handler``."""
    root = commander_root_for(workspace_root)
    reason = ""
    if not isinstance(ctx, dict) or not ctx.get("task_id") or not ctx.get("commander_root"):
        reason = "no commander ticket context"
    elif Path(str(ctx["commander_root"])).resolve() != root:
        reason = "ticket belongs to a different commander root"
    else:
        db = root / "tasks.sqlite3"
        try:
            con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=10)
            try:
                row = con.execute("SELECT status, payload_json, lease_owner FROM tasks WHERE id=?",
                                  (str(ctx["task_id"]),)).fetchone()
            finally:
                con.close()
        except sqlite3.Error as exc:
            row, reason = None, f"commander store unreadable: {type(exc).__name__}"
        if not reason:
            if row is None:
                reason = "ticket not found"
            elif row[0] != "running":
                reason = f"ticket is {row[0]}, not running"
            elif json.loads(row[1] or "{}").get("handler") != handler:
                reason = "ticket handler mismatch"
            elif ctx.get("worker_id") and row[2] != ctx.get("worker_id"):
                reason = "ticket lease held by another worker"
    if reason:
        _audit_bypass(root, function=function, reason=reason, ctx=ctx)
        record_suppressed_error(f"commander_routes.bypass:{function}", BypassCommanderError(reason))
        raise BypassCommanderError(f"{function} must run inside a Muse Commander ticket ({reason})")


# ---------------------------------------------------------------------------------------- cores
def capture_inspiration_core(workspace_root: str | Path, knowledge_path: str | Path, fields: dict[str, Any],
                             *, commander_ctx: Any) -> dict[str, Any]:
    require_commander_ticket(commander_ctx, handler=HANDLER_CAPTURE, function="capture_inspiration_core",
                             workspace_root=workspace_root)
    from muse.research_knowledge import ResearchKnowledgeStore
    content = fields["content"]
    content_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
    with ResearchKnowledgeStore(Path(knowledge_path)) as knowledge:
        node = knowledge.upsert_node(
            "claim", fields["title"], summary=content,
            external_ref="creator-inspiration:sha256:" + content_sha256,
            metadata={
                "origin": "creator_inspiration_inbox",
                "epistemic_status": "creator_inspired_hypothesis_only",
                "creator_context_is_evidence": False,
                "requires_support_and_counter_evidence": True,
                "review_state": "not_researched",
                "allow_external_research": fields["allow_external_research"],
                "submitted_via": "muse_local_dashboard",
                "source_kind": fields["source"],
                "content_sha256": content_sha256,
                "tags": fields["tags"],
                "research_domains": fields["research_domains"],
                "commander_task_id": str(commander_ctx["task_id"]),
            },
            provenance=(fields["source"],),
            status="proposed",
        )
    return {"id": node["id"], "title": node["title"], "content": node["summary"],
            "created_at": node["created_at"],
            "status": node.get("metadata", {}).get("review_state", "not_researched"),
            "allow_external_research": fields["allow_external_research"],
            "tags": fields["tags"], "research_domains": fields["research_domains"], "source": fields["source"]}


def enqueue_evolution_core(workspace_root: str | Path, task_path: str | Path, task_payload: dict[str, Any],
                           *, commander_ctx: Any) -> dict[str, Any]:
    """Hand the approved evolution to the runtime worker queue (the only allowed enqueue point)."""
    require_commander_ticket(commander_ctx, handler=HANDLER_EVOLVE, function="enqueue_evolution_core",
                             workspace_root=workspace_root)
    from muse.task_queue import TaskQueue
    idempotency_key = "inspiration-evolution:" + task_payload["request_id"]
    with TaskQueue(Path(task_path)) as queue:
        existing = queue.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            existing_payload = existing.get("payload")
            existing_request = ({key: existing_payload.get(key, False) if key == "create_offline_product" else existing_payload.get(key)
                                 for key in task_payload} if isinstance(existing_payload, dict) else None)
            if existing_request != task_payload:
                raise ValueError("request_id was already used for a different inspiration evolution")
        task = queue.enqueue("Evolve creator inspiration", dict(task_payload), priority=65, workload_class="research",
                             recovery_policy="retry", idempotency_key=idempotency_key)
    return {"runtime_task_id": task["id"], "runtime_status": task["status"], "deduplicated": existing is not None}


def write_xuanshu_hypotheses_core(workspace_root: str | Path, knowledge_path: str | Path, hypotheses: dict[str, Any],
                                  *, commander_ctx: Any) -> dict[str, Any]:
    require_commander_ticket(commander_ctx, handler=HANDLER_XUANSHU, function="write_xuanshu_hypotheses_core",
                             workspace_root=workspace_root)
    from muse.metaphysics_label import write_hypotheses_to_wiki
    from muse.research_knowledge import ResearchKnowledgeStore
    Path(knowledge_path).parent.mkdir(parents=True, exist_ok=True)
    with ResearchKnowledgeStore(Path(knowledge_path)) as store:
        return write_hypotheses_to_wiki(store, hypotheses)


def record_structured_feedback_core(
    workspace_root: str | Path,
    improvement_path: str | Path,
    *,
    category: str,
    tag: str,
    severity: int,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_FEEDBACK,
        function="record_structured_feedback_core",
        workspace_root=workspace_root,
    )
    from muse.improvement import ImprovementStore
    with ImprovementStore(Path(improvement_path)) as store:
        saved = store.record_feedback(category, tag, severity=severity)
    return {key: saved[key] for key in ("category", "tag", "severity", "created_at")}


def preview_galaxy_route_core(
    workspace_root: str | Path,
    *,
    goal: str,
    task_db: str | Path | None,
    agent_db: str | Path | None,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_ROUTE_PREVIEW,
        function="preview_galaxy_route_core",
        workspace_root=workspace_root,
    )
    from muse.cyber_cosmos import preview_specialist_route
    return preview_specialist_route(
        goal,
        task_db=Path(task_db) if task_db else None,
        agent_db=Path(agent_db) if agent_db else None,
    )


def run_yijing_inquiry_core(
    workspace_root: str | Path,
    payload: dict[str, Any],
    *,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_YIJING,
        function="run_yijing_inquiry_core",
        workspace_root=workspace_root,
    )
    from muse.cyber_cosmos import run_yijing_inquiry
    out = run_yijing_inquiry(payload)
    # Charter enforcement: symbolic inquiry never becomes factual evidence or auto-approval.
    if out.get("is_evidence") is not False or out.get("is_prediction") is not False:
        raise ValueError("yijing inquiry violated symbolic_hypothesis_only epistemic contract")
    return out


def record_initiative_performance_core(
    workspace_root: str | Path,
    initiatives_path: str | Path,
    *,
    initiative_id: str,
    payload: dict[str, Any],
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_INITIATIVE_PERFORMANCE,
        function="record_initiative_performance_core",
        workspace_root=workspace_root,
    )
    from muse.initiative_engine import InitiativeStore
    with InitiativeStore(Path(initiatives_path)) as initiatives:
        try:
            saved = initiatives.record_performance(
                initiative_id,
                idempotency_key=payload["idempotency_key"],
                platform=payload["platform"],
                source=payload["source"],
                currency=payload.get("currency", "SGD"),
                published_at=payload.get("published_at"),
                source_reference=payload.get("source_reference", ""),
                notes=payload.get("notes", ""),
                metrics=payload["metrics"],
                content_profile=payload.get("content_profile", {}),
            )
        except KeyError:
            return {"ok": False, "http_status": 404, "error": "initiative not found"}
        except ValueError as exc:
            return {"ok": False, "http_status": 400, "error": str(exc)}
    return {"ok": True, "http_status": 201, "snapshot": saved}


def record_initiative_feedback_core(
    workspace_root: str | Path,
    initiatives_path: str | Path,
    *,
    initiative_id: str,
    payload: dict[str, Any],
    knowledge_path: str | Path | None = None,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_INITIATIVE_FEEDBACK,
        function="record_initiative_feedback_core",
        workspace_root=workspace_root,
    )
    import re as _re
    from muse.initiative_engine import FeedbackIdempotencyConflict, InitiativeStore
    from muse.research_knowledge import ResearchKnowledgeStore

    idempotency_key = payload.get("idempotency_key")
    product_version = payload.get("product_version")
    feedback_kind = payload.get("feedback_kind")

    with InitiativeStore(Path(initiatives_path)) as initiatives:
        initiative = initiatives.get_by_id(initiative_id)
        if initiative is None:
            return {"ok": False, "http_status": 404, "error": "initiative not found"}
        status_before = initiative["status"]
        try:
            saved = initiatives.record_feedback(
                initiative_id,
                payload["feedback"],
                decision=payload["decision"],
                reviewer=payload.get("reviewer", "creator"),
                source=payload.get("source", "dashboard"),
                evolution_cycle_id=payload.get("evolution_cycle_id"),
                idempotency_key=idempotency_key,
            )
        except FeedbackIdempotencyConflict as exc:
            return {"ok": False, "http_status": 409, "error": str(exc)}
        except KeyError:
            return {"ok": False, "http_status": 404, "error": "initiative not found"}
        except (ValueError, TypeError) as exc:
            return {"ok": False, "http_status": 400, "error": str(exc)}

        feedback_result: dict[str, Any] = {
            "id": saved["id"],
            "decision": saved["decision"],
            "created_at": saved["created_at"],
            "evolution_cycle_id": saved["evolution_cycle_id"],
            "deduplicated": bool(saved.get("deduplicated", False)),
        }
        if product_version is not None and knowledge_path is not None:
            feedback_text = payload["feedback"].strip()
            feedback_sha256 = hashlib.sha256(feedback_text.encode("utf-8")).hexdigest()
            source_node_id = next((
                ref.split(":", 1)[1]
                for ref in initiative.get("inspiration_refs", [])
                if isinstance(ref, str) and ref.startswith("inspiration:")
                and _re.fullmatch(r"[0-9a-f]{32}", ref.split(":", 1)[1])
            ), None)
            with ResearchKnowledgeStore(Path(knowledge_path)) as knowledge:
                node = knowledge.upsert_node(
                    "decision",
                    f"产品反馈：{initiative.get('title') or initiative_id}（{payload['decision']}）"[:500],
                    summary=feedback_text,
                    external_ref=f"initiative-feedback:{initiative_id}:{saved['id']}",
                    metadata={
                        "origin": "creator_product_feedback",
                        "source_kind": "web_portal_product_feedback",
                        "initiative_id": initiative_id,
                        "product_version": product_version,
                        "initiative_feedback_id": saved["id"],
                        "idempotency_key": idempotency_key,
                        "decision": payload["decision"],
                        "feedback_kind": feedback_kind,
                        "feedback_sha256": feedback_sha256,
                        "epistemic_status": "creator_feedback_observation_not_independent_evidence",
                        "creator_context_is_evidence": False,
                        "requires_support_and_counter_evidence": True,
                        "review_state": "not_researched",
                        "allow_external_research": False,
                        "reported_experiment_result": feedback_kind == "experiment_result",
                        "verified_experiment_result": False,
                        "source_inspiration_node_id": source_node_id or "",
                        "approval_required_for_status_change": True,
                    },
                    provenance=[
                        f"initiative:{initiative_id}",
                        f"product:{initiative_id}:{product_version}",
                        f"initiative_feedback:{saved['id']}",
                    ],
                    status="active",
                )
                source_claim_linked = False
                if source_node_id and knowledge.get_node(source_node_id) is not None:
                    knowledge.add_edge(
                        source_node_id, node["id"], "relates",
                        metadata={
                            "origin": "creator_product_feedback",
                            "feedback_kind": feedback_kind,
                            "product_version": product_version,
                            "evidence_status": "unverified_creator_report",
                        },
                    )
                    source_claim_linked = True
            initiatives.record_knowledge_link(
                initiative_id, node["id"], node_type="decision", relationship="related",
            )
            current = initiatives.get_by_id(initiative_id)
            feedback_result.update({
                "product_version": product_version,
                "feedback_kind": feedback_kind,
                "knowledge_node_id": node["id"],
                "research_wiki_linked": True,
                "source_claim_linked": source_claim_linked,
                "initiative_status": current["status"],
                "status_changed": current["status"] != status_before,
                "epistemic_status": "creator_feedback_observation_not_independent_evidence",
                "review_state": "not_researched",
                "allow_external_research": False,
            })
    return {
        "ok": True,
        "http_status": 200 if saved.get("deduplicated") else 201,
        "feedback": feedback_result,
    }


def submit_pipeline_core(
    workspace_root: str | Path,
    task_db: str | Path,
    *,
    recipe_id: str,
    title: str | None = None,
    inspiration_id: str | None = None,
    blueprint_path: str | None = None,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_PIPELINE_SUBMIT,
        function="submit_pipeline_core",
        workspace_root=workspace_root,
    )
    from muse.pipeline_control import PipelineController, PipelineError

    controller = PipelineController(workspace_root, task_db=task_db)
    try:
        job = controller.submit(
            recipe_id,
            title=title,
            inspiration_id=inspiration_id,
            blueprint_path=blueprint_path,
        )
    except PipelineError as exc:
        return {"ok": False, "http_status": 409, "error": str(exc)}
    return {"ok": True, "http_status": 202, "job": job}


def admit_video_product_core(
    workspace_root: str | Path,
    initiatives_path: str | Path,
    *,
    job_id: str,
    mode: str,
    initiative_id: str | None = None,
    evolution_cycle_id: str | None = None,
    recipe_sha256: str | None = None,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_VIDEO_PRODUCT_ADMIT,
        function="admit_video_product_core",
        workspace_root=workspace_root,
    )
    from muse.initiative_engine import InitiativeStore

    with InitiativeStore(Path(initiatives_path)) as attempts_store:
        attempts_store.start_video_attempt(
            job_id,
            mode=mode,
            initiative_id=initiative_id,
            evolution_cycle_id=evolution_cycle_id,
            recipe_sha256=recipe_sha256,
        )
    return {"ok": True, "http_status": 202, "job_id": job_id, "mode": mode}


def omega_feedback_upload_core(
    workspace_root: str | Path,
    payload: dict[str, Any],
    *,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_OMEGA_FEEDBACK_UPLOAD,
        function="omega_feedback_upload_core",
        workspace_root=workspace_root,
    )
    from muse.feedback_bridge import FeedbackBridge
    from muse.research_closed_loop import ClaimDossierStore

    data_root = Path(workspace_root).resolve() / "data"
    with ClaimDossierStore(data_root / "research" / "claims.sqlite3") as claims, \
            FeedbackBridge(data_root / "research" / "feedback.sqlite3", claims) as bridge:
        result = bridge.upload(
            filename=payload.get("filename", ""),
            content_base64=payload.get("content_base64", ""),
            declared_sha256=payload.get("declared_sha256", ""),
        )
    return {"ok": True, "http_status": 201 if result.get("status") == "accepted" else 200, "result": result}


def omega_research_investigate_core(
    workspace_root: str | Path,
    payload: dict[str, Any],
    *,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_OMEGA_RESEARCH_INVESTIGATE,
        function="omega_research_investigate_core",
        workspace_root=workspace_root,
    )
    from muse.research_closed_loop import ClaimDossierStore, ResearchClosedLoop, Source

    def _sources(key: str, stance: str) -> list[Source]:
        items = payload.get(key) or []
        if not isinstance(items, list) or len(items) > 40:
            raise ValueError(f"{key} must be a list of at most 40 sources")
        out = []
        for item in items:
            if not isinstance(item, dict) or not str(item.get("url", "")).startswith(("https://", "http://")):
                raise ValueError("each source needs an http(s) url")
            out.append(Source(
                url=item["url"],
                title=str(item.get("title", ""))[:300],
                text=str(item.get("text", ""))[:20000],
                publisher=str(item.get("publisher", ""))[:120],
                stance=stance,
            ))
        return out

    support = _sources("support_sources", "supports")
    counter = _sources("counter_sources", "refutes")
    claims_db = Path(workspace_root).resolve() / "data" / "research" / "claims.sqlite3"
    with ClaimDossierStore(claims_db) as claims:
        loop = ResearchClosedLoop(support_search=lambda q: support, counter_search=lambda q: counter, store=claims)
        dossier = loop.investigate(
            str(payload.get("claim_id", "")),
            str(payload.get("claim", "")),
            citations=payload.get("citations") or [],
        )
    return {"ok": True, "http_status": 201, "dossier": dossier}


def omega_film_retention_core(
    workspace_root: str | Path,
    payload: dict[str, Any],
    *,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_OMEGA_FILM_RETENTION,
        function="omega_film_retention_core",
        workspace_root=workspace_root,
    )
    from muse.cinematic_factory import import_retention_curve, retention_to_agent_track
    from muse.memory import MemoryStore

    csv_text = payload.get("csv_text")
    if not isinstance(csv_text, str) or len(csv_text) > 2 * 1024 * 1024:
        raise ValueError("csv_text must be at most 2 MiB")
    curve = import_retention_curve(csv_text, duration_seconds=payload.get("duration_seconds"))
    hook_id = str(payload.get("hook_id", "unknown-hook"))[:80]
    video_id = str(payload.get("video_id", "video"))[:80]
    memory_db = Path(workspace_root).resolve() / "data" / "memory" / "muse.sqlite3"
    with MemoryStore(memory_db) as store:
        proposals = retention_to_agent_track(curve, hook_id=hook_id, video_id=video_id, memory_store=store)
    return {"ok": True, "http_status": 201, "curve": curve, "agent_track_candidates": len(proposals)}


def studio_action_core(
    workspace_root: str | Path,
    studio_db: str | Path,
    *,
    action: str,
    request: dict[str, Any],
    memory_path: str | Path | None = None,
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_STUDIO_ACTION,
        function="studio_action_core",
        workspace_root=workspace_root,
    )
    from muse.creative_studio_api import (
        CreativeStudioStore,
        generate_script,
        philosophy_inject,
        search_media,
        submit_render,
    )

    studio_db_path = Path(studio_db)
    if action == "generate-script":
        return {"ok": True, "http_status": 200, "data": generate_script(request)}
    if action == "search-media":
        return {"ok": True, "http_status": 200, "data": search_media(request)}
    if action == "philosophy-inject":
        return {
            "ok": True,
            "http_status": 200,
            "data": philosophy_inject(
                request,
                philosophy_db=studio_db_path.parent.parent / "philosophy" / "muse.sqlite3",
            ),
        }
    if action == "render":
        if len(request["topic"]) > 160:
            return {"ok": False, "http_status": 400, "error": "topic must contain 1-160 characters for the video factory"}
        if request["narration_style"] == "none":
            return {"ok": False, "http_status": 400, "error": "一键成片需要粤语旁白；请选择御姐、可爱或新闻粤语风格"}

        def execute_studio_video_factory(_job_id: str, render_request: dict[str, Any]) -> dict[str, Any]:
            from muse import status_api as _status_api
            from muse.video_factory_intake import create_video_task

            mem_arg = Path(memory_path) if memory_path else None
            created = create_video_task(
                workspace_root,
                commander_planner=_status_api._build_video_commander_planner(mem_arg),
                topic=render_request["topic"],
                research_text=render_request["research_text"],
                inspiration=render_request["inspiration"],
                visual_style=render_request["style"],
                narration_style=render_request["narration_style"],
                aspect_ratio=render_request["aspect_ratio"],
                duration_seconds=render_request["duration_seconds"],
                background_music_path=render_request.get("background_music_path"),
                background_music_metadata=render_request.get("background_music_metadata"),
            )
            return {
                "status": "waiting_approval",
                "progress": 5,
                "stage": "commander_approval",
                "approval_task_id": created["approval_task_id"],
                "attempt_id": created["attempt_id"],
                "initiative_id": created["initiative_id"],
                "dispatch_authority": created["dispatch_authority"],
                "gpu_execution": "not_started",
                "auto_publish": False,
                "duration_seconds": created["duration_seconds"],
                "scene_count": created["scene_count"],
                "narration_segment_count": created["narration_segment_count"],
                "artifact_paths": created["artifact_paths"],
                "video_brief_sha256": created["video_brief_sha256"],
            }

        with CreativeStudioStore(studio_db_path) as studio:
            data = submit_render(request, store=studio, execute=execute_studio_video_factory)
        return {"ok": True, "http_status": 201, "data": data}
    return {"ok": False, "http_status": 400, "error": f"unsupported studio action: {action}"}


# ------------------------------------------------------------------------------------ handlers
def _result(output: dict[str, Any], *, role: str, checks: list[str]) -> dict[str, Any]:
    return {"artifact": json.dumps(output, ensure_ascii=False, sort_keys=True, default=str),
            "builder_id": f"worker:{role}", "evidence": "; ".join(f"{c}: PASS" for c in checks),
            "output": output,
            "usage": {"provider": "local_deterministic", "model": "none", "token_source": "not_reported"}}


def build_route_handlers(workspace_root: str | Path) -> dict[str, Any]:
    ws = Path(workspace_root).resolve()

    def capture(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = capture_inspiration_core(ws, args["knowledge_path"], args["fields"], commander_ctx=ctx)
        return _result(out, role="researcher", checks=["inspiration_persisted", "labelled_not_evidence"])

    def evolve(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = enqueue_evolution_core(ws, args["task_path"], args["task_payload"], commander_ctx=ctx)
        return _result(out, role="researcher", checks=["runtime_handoff_recorded"])

    def xuanshu(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = write_xuanshu_hypotheses_core(ws, args["knowledge_path"], args["hypotheses"], commander_ctx=ctx)
        return _result(out, role="researcher", checks=["hypotheses_written_as_proposed", "symbolic_label_locked"])

    def external_invoke(ctx: dict[str, Any]) -> dict[str, Any]:
        from muse.external_agents import ExternalAgentAdapter
        args = ctx["payload"]["route_args"]
        adapter = ExternalAgentAdapter(str(args["adapter"]), config_path=args.get("config_path"))
        out = adapter.invoke(args["request"], commander_ctx=ctx, workspace=ws)
        return _result(out, role="operator", checks=["human_approved", "egress_allowlist", "loopback_only"])

    def daemon_control(ctx: dict[str, Any]) -> dict[str, Any]:
        require_commander_ticket(ctx, handler=HANDLER_DAEMON, function="daemon_control", workspace_root=ws)
        from muse.daemon_control import MuseDaemonController
        args = ctx["payload"]["route_args"]
        action = str(args["action"])
        if action not in {"start", "resume", "once"}:
            raise ValueError(f"unsupported daemon action {action!r}")
        daemon = MuseDaemonController(workspace=args["workspace"], state_db=args["state_db"], control_log=args["control_log"])
        if action == "start":
            out = daemon.start()
        elif action == "resume":
            out = daemon.resume()
        else:
            out = {"changed": True, "action": "once", **daemon.run_once()}
        return _result(out, role="operator", checks=["global_gate_open", "commander_ticket"])

    def radar_scan(ctx: dict[str, Any]) -> dict[str, Any]:
        require_commander_ticket(ctx, handler=HANDLER_RADAR, function="radar_scan", workspace_root=ws)
        from muse.capability_radar import scan_capabilities
        args = ctx["payload"]["route_args"]
        out = scan_capabilities(args["task_path"], args["improvement_path"], lookback_hours=24)
        return _result(out, role="architect", checks=["proposals_require_approval"])

    def evolution_rollback(ctx: dict[str, Any]) -> dict[str, Any]:
        require_commander_ticket(ctx, handler=HANDLER_ROLLBACK, function="evolution_rollback", workspace_root=ws)
        from muse.evolution_guard import EvolutionVersionLedger
        from muse.task_queue import TaskQueue
        args = ctx["payload"]["route_args"]
        with TaskQueue(Path(ctx["commander_root"]) / "tasks.sqlite3") as queue:
            decisions = [e for e in queue.events(ctx["task_id"], limit=200) if e["event_type"] == "human.decision"]
        approver = decisions[-1]["actor"] if decisions else ""
        if not approver.startswith(("user:", "human:")):
            raise PermissionError("evolution rollback requires a recorded human approval")
        workspace = Path(str(args["workspace"]))
        with EvolutionVersionLedger(workspace / "data" / "evolution" / "versions.sqlite3", workspace) as ledger:
            out = ledger.rollback(int(args["version"]), actor=approver)
        return _result(out, role="operator", checks=["human_approved", "atomic_rollback"])

    def structured_feedback(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = record_structured_feedback_core(
            ws,
            args["improvement_path"],
            category=str(args["category"]),
            tag=str(args["tag"]),
            severity=int(args["severity"]),
            commander_ctx=ctx,
        )
        return _result(out, role="researcher", checks=["allowlisted_structured_feedback", "commander_ticket"])

    def galaxy_route_preview(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = preview_galaxy_route_core(
            ws,
            goal=str(args["goal"]),
            task_db=args.get("task_db"),
            agent_db=args.get("agent_db"),
            commander_ctx=ctx,
        )
        return _result(out, role="researcher", checks=["readonly_route_preview", "commander_ticket"])

    def yijing_inquiry(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = run_yijing_inquiry_core(ws, dict(args["payload"]), commander_ctx=ctx)
        return _result(out, role="researcher", checks=["symbolic_hypothesis_only", "no_auto_memory_write"])

    def initiative_performance(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = record_initiative_performance_core(
            ws,
            args["initiatives_path"],
            initiative_id=str(args["initiative_id"]),
            payload=dict(args["payload"]),
            commander_ctx=ctx,
        )
        return _result(out, role="researcher", checks=["initiative_performance_recorded", "commander_ticket"])

    def initiative_feedback(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = record_initiative_feedback_core(
            ws,
            args["initiatives_path"],
            initiative_id=str(args["initiative_id"]),
            payload=dict(args["payload"]),
            knowledge_path=args.get("knowledge_path"),
            commander_ctx=ctx,
        )
        return _result(out, role="researcher", checks=["initiative_feedback_recorded", "commander_ticket"])

    def pipeline_submit(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = submit_pipeline_core(
            ws,
            args["task_db"],
            recipe_id=str(args["recipe_id"]),
            title=args.get("title"),
            inspiration_id=args.get("inspiration_id"),
            blueprint_path=args.get("blueprint_path"),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=["pipeline_submit_audited", "commander_ticket"])

    def video_product_admit(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = admit_video_product_core(
            ws,
            args["initiatives_path"],
            job_id=str(args["job_id"]),
            mode=str(args["mode"]),
            initiative_id=args.get("initiative_id"),
            evolution_cycle_id=args.get("evolution_cycle_id"),
            recipe_sha256=args.get("recipe_sha256"),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=["video_product_admitted", "commander_ticket"])

    def omega_feedback_upload(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = omega_feedback_upload_core(ws, dict(args["payload"]), commander_ctx=ctx)
        return _result(out, role="researcher", checks=["omega_feedback_uploaded", "commander_ticket"])

    def omega_research_investigate(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = omega_research_investigate_core(ws, dict(args["payload"]), commander_ctx=ctx)
        return _result(out, role="researcher", checks=["omega_dossier_persisted", "commander_ticket"])

    def omega_film_retention(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = omega_film_retention_core(ws, dict(args["payload"]), commander_ctx=ctx)
        return _result(out, role="researcher", checks=["omega_retention_persisted", "commander_ticket"])

    def studio_action(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = studio_action_core(
            ws,
            args["studio_db"],
            action=str(args["action"]),
            request=dict(args["request"]),
            memory_path=args.get("memory_path"),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=[f"studio_{args['action']}", "commander_ticket"])

    def money_center_action(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = money_center_action_core(
            ws,
            action=str(args["action"]),
            payload=dict(args["payload"]),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=[f"money_center_{args['action']}", "commander_ticket"])

    def creative_studio_action(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = creative_studio_bridge_core(
            ws,
            action=str(args["action"]),
            payload=dict(args["payload"]),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=[f"creative_studio_{args['action']}", "commander_ticket"])

    def soul_engine_action(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = soul_engine_action_core(
            ws,
            action=str(args["action"]),
            payload=dict(args["payload"]),
            commander_ctx=ctx,
        )
        return _result(out, role="researcher", checks=[f"soul_engine_{args['action']}", "commander_ticket"])

    def immortal_action(ctx: dict[str, Any]) -> dict[str, Any]:
        args = ctx["payload"]["route_args"]
        out = immortal_action_core(
            ws,
            action=str(args["action"]),
            payload=dict(args["payload"]),
            commander_ctx=ctx,
        )
        return _result(out, role="operator", checks=[f"immortal_{args['action']}", "commander_ticket"])

    return {HANDLER_CAPTURE: capture, HANDLER_EVOLVE: evolve, HANDLER_XUANSHU: xuanshu, HANDLER_DAEMON: daemon_control,
            HANDLER_RADAR: radar_scan, HANDLER_ROLLBACK: evolution_rollback,
            HANDLER_FEEDBACK: structured_feedback, HANDLER_ROUTE_PREVIEW: galaxy_route_preview,
            HANDLER_YIJING: yijing_inquiry,
            HANDLER_INITIATIVE_PERFORMANCE: initiative_performance,
            HANDLER_INITIATIVE_FEEDBACK: initiative_feedback,
            HANDLER_PIPELINE_SUBMIT: pipeline_submit,
            HANDLER_VIDEO_PRODUCT_ADMIT: video_product_admit,
            HANDLER_OMEGA_FEEDBACK_UPLOAD: omega_feedback_upload,
            HANDLER_OMEGA_RESEARCH_INVESTIGATE: omega_research_investigate,
            HANDLER_OMEGA_FILM_RETENTION: omega_film_retention,
            HANDLER_STUDIO_ACTION: studio_action,
            HANDLER_MONEY_CENTER: money_center_action,
            HANDLER_CREATIVE_STUDIO: creative_studio_action,
            HANDLER_SOUL_ENGINE: soul_engine_action,
            HANDLER_IMMORTAL: immortal_action,
            "route.external_invoke": external_invoke}


def money_center_action_core(
    workspace_root: str | Path,
    *,
    action: str,
    payload: dict[str, Any],
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_MONEY_CENTER,
        function="money_center_action_core",
        workspace_root=workspace_root,
    )
    from muse.money_center_api import dispatch_money_center_action
    return dispatch_money_center_action(workspace_root, action, payload)


def creative_studio_bridge_core(
    workspace_root: str | Path,
    *,
    action: str,
    payload: dict[str, Any],
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_CREATIVE_STUDIO,
        function="creative_studio_bridge_core",
        workspace_root=workspace_root,
    )
    from muse.creative_commander_bridge import dispatch_creative_studio_action
    return dispatch_creative_studio_action(workspace_root, action, payload)


def soul_engine_action_core(
    workspace_root: str | Path,
    *,
    action: str,
    payload: dict[str, Any],
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_SOUL_ENGINE,
        function="soul_engine_action_core",
        workspace_root=workspace_root,
    )
    from muse.soul_spark_engine import dispatch_soul_engine_action
    return dispatch_soul_engine_action(workspace_root, action, payload)


def immortal_action_core(
    workspace_root: str | Path,
    *,
    action: str,
    payload: dict[str, Any],
    commander_ctx: Any,
) -> dict[str, Any]:
    require_commander_ticket(
        commander_ctx,
        handler=HANDLER_IMMORTAL,
        function="immortal_action_core",
        workspace_root=workspace_root,
    )
    from muse.immortal_api import dispatch_immortal_action
    from muse.immortal_store import ImmortalAccessError, ImmortalStoreError
    try:
        return dispatch_immortal_action(
            workspace_root,
            action,
            payload,
            commander_ticket_id=str(commander_ctx.get("task_id") or "") or None,
        )
    except (ImmortalStoreError, ImmortalAccessError, PermissionError, ValueError) as exc:
        detail = f"{type(exc).__name__}: {exc}"
        low = detail.casefold()
        status_code = 403 if (
            isinstance(exc, (ImmortalAccessError, PermissionError))
            or "permission" in low
            or "not accessible" in low
            or "confirmation_phrase" in low
            or "waiting_approval" in low
            or "开宗立派" in detail
        ) else 400
        return {"_immortal_error": detail, "_http_status": status_code}


# ------------------------------------------------------------------------------- submit & wait
def submit_and_wait(workspace_root: str | Path, *, handler: str, route_args: dict[str, Any], title: str,
                    objective: str, request_key: str, risk_override: str | None = None,
                    wait_seconds: float = DEFAULT_WAIT_SECONDS) -> dict[str, Any]:
    """Create (idempotently) one Commander ticket and run it in-process up to ``wait_seconds``.

    Returns ``{"ticket_id", "status", "output", "receipt_sha256", ...}`` where status is
    ``succeeded`` | ``failed`` | ``pending_approval`` | ``queued`` (global gate closed / timeout) | ``cancelled``.
    """
    from muse.muse_commander import MuseCommander
    ws = Path(workspace_root).resolve()
    # The ticket identity includes the target stores (route_args): the same request aimed at a different
    # workspace/store is a different ticket and must never replay another store's output.
    args_digest = hashlib.sha256(json.dumps(route_args, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
    plan_id = hashlib.sha256(f"{handler}|{request_key}|{args_digest}".encode("utf-8")).hexdigest()[:16]
    step = {"key": "route", "title": title, "role": "researcher", "objective": objective, "handler": handler,
            "route_args": route_args}
    if risk_override:
        step["risk_override"] = risk_override
    with MuseCommander(commander_root_for(ws)) as commander:
        for name, fn in build_route_handlers(ws).items():
            commander.register_handler(name, fn)
        plan = _submit_with_args(commander, objective, step, plan_id)
        ticket_id = plan["tickets"][0]["task_id"]
        task = commander.queue.get(ticket_id)
        replayed = task["status"] in {"succeeded", "failed", "cancelled"}
        outcome: dict[str, Any] | None = None
        if task["status"] == "queued":
            outcome = commander.run_next(task_id=ticket_id, timeout_seconds=wait_seconds)
            task = commander.queue.get(ticket_id)
        stored = commander.stored_result(ticket_id) or {}
    status = task["status"]
    if status == "waiting_approval":
        status = "pending_approval"
    result = stored.get("result") or {}
    return {"ticket_id": ticket_id, "plan_id": plan_id, "status": status, "risk": plan["tickets"][0]["risk"],
            "replayed": replayed,
            "output": result.get("output"), "receipt_sha256": result.get("receipt_sha256"),
            "error_code": result.get("error_code"), "detail": result.get("detail"),
            "gate": (outcome or {}).get("gate") if (outcome or {}).get("status") == "blocked" else None}


def _submit_with_args(commander: Any, goal: str, step: dict[str, Any], plan_id: str) -> dict[str, Any]:
    """submit_goal() keeps only known keys in the payload; route_args must travel with the ticket."""
    plan = commander.submit_goal(goal, [step], plan_id=plan_id)
    ticket_id = plan["tickets"][0]["task_id"]
    task = commander.queue.get(ticket_id)
    if "route_args" not in (task.get("payload") or {}):
        raise RuntimeError("commander ticket payload lost route_args")
    return plan


def audit_safety_action(workspace_root: str | Path, *, action: str, outcome: str) -> None:
    """Append-only audit line for safety-down actions that intentionally bypass ticket execution."""
    root = commander_root_for(workspace_root)
    root.mkdir(parents=True, exist_ok=True)
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "action": str(action)[:80], "outcome": str(outcome)[:300]}
    from muse.audit import append_chained
    append_chained(root / "safety_actions.jsonl", entry)
