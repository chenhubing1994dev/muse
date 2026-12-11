"""Tests for Phase 4 Dashboard Evolution Control Center service."""
from __future__ import annotations

from pathlib import Path
import pytest

from muse.capabilities import CapabilityRegistry
from muse.dual_track_memory import DualTrackMemory
from muse.genesis_dashboard_service import GenesisDashboardService
from muse.improvement import ImprovementStore
from muse.research_knowledge import ResearchKnowledgeStore
from muse.review_gate import ReviewFinding, ReviewResult, ReviewStore
from muse.task_queue import TaskQueue


def _seed_state(state_dir: Path) -> str:
    with ImprovementStore(state_dir / "improvements.sqlite3") as imp:
        imp.create_proposal(
            title="Fix warning",
            problem="Invalid escape sequence in docstring",
            hypothesis="Raw escape removes DeprecationWarning",
            metadata={"signal_id": "sig-1", "target_files": ["src/muse/a.py"]},
        )
    with TaskQueue(state_dir / "tasks.sqlite3") as q:
        task = q.enqueue(
            "Apply escape fix",
            {"kind": "code_change", "diff_sha256": "a" * 64, "candidate_fingerprint": "b" * 64, "score": 3.5},
            require_approval=True,
        )
        task_id = task["id"]
    with ReviewStore(state_dir / "reviews.sqlite3") as rs:
        rs.record(
            ReviewResult(
                review_id="rev-mech-1",
                artifact_id="art-1",
                builder_id="builder:genesis",
                reviewer_id="mechanical:rule_check",
                approved=True,
                findings=(),
                summary="Mechanical check passed",
                created_at="2026-12-10T00:00:00Z",
            )
        )
        rs.record(
            ReviewResult(
                review_id="rev-ind-1",
                artifact_id="art-1",
                builder_id="builder:genesis",
                reviewer_id="reviewer:independent_ctx",
                approved=True,
                findings=(ReviewFinding("info", "Clean", "Scoped diff"),),
                summary="Independent review passed",
                created_at="2026-12-10T00:01:00Z",
            )
        )
    with ResearchKnowledgeStore(state_dir / "research_knowledge.sqlite3") as rk:
        rk.upsert_node(
            "claim",
            "fast-anything v1.8.2 audit",
            summary="MIT OR Apache-2.0, zero telemetry",
            status="proposed",
            metadata={"outcome": "verified"},
        )
        rk.upsert_node(
            "failure",
            "Failed micro-opt attempt",
            summary="Did not beat noise floor",
            status="active",
            metadata={"outcome": "failed"},
        )
    with DualTrackMemory(state_dir / "dual_track_memory.sqlite3") as dtm:
        dtm.record_agent_experience(
            "Always run cProfile before porting",
            source="genesis_evolution",
        )
        dtm.remember_user_statement(
            "Private user preference never shown",
            source="user_chat",
        )
    with CapabilityRegistry(state_dir / "capabilities.sqlite3") as reg:
        reg.register(
            capability_id="perf.fast_anything",
            domain="performance",
            name="fast-anything",
            description="Local Rust profiler/porter",
            status="ready",
        )
    return task_id


def test_dashboard_snapshot_aggregates_real_stores_without_user_track_leak(tmp_path: Path) -> None:
    task_id = _seed_state(tmp_path)
    svc = GenesisDashboardService(tmp_path)
    snap = svc.build_control_center_snapshot()

    assert snap["control"]["status"] == "active"
    assert snap["overview"]["signal_count"] == 1
    assert snap["overview"]["proposal_count"] == 1
    assert snap["overview"]["pending_approval_count"] == 1
    assert snap["overview"]["review_count"] == 2
    assert snap["overview"]["agent_memory_clean"] is True

    assert snap["approval_center"]["self_approval_allowed"] is False
    assert snap["approval_center"]["items"][0]["task_id"] == task_id

    rev = snap["independent_review_center"]
    assert rev["mechanical_count"] == 1
    assert rev["independent_count"] == 1
    mech = [r for r in rev["reviews"] if r["review_kind"] == "mechanical_rule_check"][0]
    assert mech["sufficient_for_promotion"] is False

    assert len(snap["failure_and_rollback_center"]["failure_lessons"]) == 1
    assert snap["research_and_experience_graph"]["agent_memory"]["user_track_exposed"] is False
    assert snap["research_and_experience_graph"]["agent_memory"]["agent_memory_count"] == 1
    assert "Private user preference" not in str(snap)


def test_dashboard_blocks_agent_self_approval_and_allows_human_control(tmp_path: Path) -> None:
    task_id = _seed_state(tmp_path)
    svc = GenesisDashboardService(tmp_path)

    with pytest.raises(PermissionError):
        svc.issue_human_approval(task_id=task_id, issuer="agent:evolution_loop", confirmation="APPROVE")

    with pytest.raises(PermissionError):
        svc.issue_human_approval(task_id=task_id, issuer="user:owner", confirmation="yes")

    issued = svc.issue_human_approval(task_id=task_id, issuer="user:owner", confirmation="APPROVE")
    assert issued["credential_issued"] is True
    assert issued["approval_token"]

    with pytest.raises(PermissionError):
        svc.pause(actor="agent:loop", reason="no")

    assert svc.pause(actor="user:owner", reason="maintenance")["status"] == "paused"
    assert svc.resume(actor="user:owner")["status"] == "active"
    assert svc.stop(actor="human:admin", reason="halt")["status"] == "stopped"


def test_dashboard_surfaces_real_evolution_lab_and_dna_dependency_audit(tmp_path: Path) -> None:
    from muse.genesis_advanced_capabilities import (
        CapabilityDNARegistry,
        CapabilityDNASpec,
        EvolutionLab,
        LabVariant,
    )

    # Empty state reports explicit unavailable / no_experiments_yet without fabricated numbers.
    empty_snap = GenesisDashboardService(tmp_path).build_control_center_snapshot()
    assert empty_snap["evolution_lab_center"]["status"] == "no_experiments_yet"
    assert empty_snap["evolution_lab_center"]["experiment_count"] == 0
    assert empty_snap["overview"]["evolution_lab_experiment_count"] == 0
    assert empty_snap["capability_health_radar"]["dna_dependency_audit"]["status"] == "unavailable"
    assert empty_snap["overview"]["dna_dependency_ok"] is True

    # Run a real EvolutionLab comparison persisted into research_knowledge.sqlite3
    expected_sum = sum(range(400))
    lab = EvolutionLab(tmp_path / "research_knowledge.sqlite3")
    lab.run_comparison(
        experiment_name="r31_dashboard_probe",
        variants=[
            LabVariant(
                variant_id="baseline",
                description="baseline loop",
                fn=lambda: sum(range(400)),
            ),
            LabVariant(
                variant_id="candidate",
                description="formula",
                fn=lambda: 399 * 400 // 2,
            ),
        ],
        oracle_validator=lambda out: out == expected_sum,
        repeats=5,
        interleaved=True,
    )

    # Register a CapabilityDNA with a missing dependency to verify real graph audit exposure
    dna_reg = CapabilityDNARegistry(tmp_path / "capabilities.sqlite3")
    dna_reg.register_dna(
        CapabilityDNASpec(
            capability_id="dna.r31_probe",
            domain="testing",
            name="R31 Probe",
            description="Probe DNA with missing dependency",
            upstream_repo="local:muse",
            commit_sha="eb37ef5",
            version="1.0.0",
            license="MIT",
            rollback_command="git revert HEAD",
            verified_evidence_path="artifacts/genesis_x/main_self_improve_r31_evidence.json",
            dependencies=("dna.missing_dep",),
            evidence_level="L2",
        )
    )

    snap = GenesisDashboardService(tmp_path).build_control_center_snapshot()
    evo = snap["evolution_lab_center"]
    assert evo["status"] == "active"
    assert evo["experiment_count"] == 1
    assert evo["variant_record_count"] == 2
    assert evo["experiments"][0]["experiment_name"] == "r31_dashboard_probe"
    assert evo["experiments"][0]["verdict"] in {"PASS", "FAIL", "INCONCLUSIVE"}
    assert snap["overview"]["evolution_lab_experiment_count"] == 1

    audit = snap["capability_health_radar"]["dna_dependency_audit"]
    assert audit["status"] == "issues_found"
    assert audit["ok"] is False
    assert audit["issue_count"] >= 1
    assert snap["overview"]["dna_dependency_ok"] is False
    assert snap["overview"]["dna_dependency_issue_count"] >= 1


def test_r31_modularization_line_bounds_and_exports() -> None:
    from muse import (
        autonomous_research,
        autonomous_research_initiative_links,
        autonomous_research_llm_ops,
        autonomous_research_persistence,
        autonomous_research_report_writer,
        autonomous_research_topics,
        autonomous_runtime,
        autonomous_runtime_value_radar,
        commercial_autonomy,
        commercial_autonomy_live_feedback,
        commercial_workflows,
        commercial_workflows_cli,
        commercial_workflows_delivery,
        commercial_workflows_export,
        initiative_engine,
        initiative_performance,
        initiative_video_attempts,
        initiative_video_checkpoints,
        initiative_video_grants,
        money_engine,
        money_engine_reporting,
        one_click_video,
        one_click_video_commander,
        one_click_video_packaging,
        one_click_video_planning,
        research_knowledge,
        research_knowledge_failure_ops,
        research_knowledge_identity,
        research_knowledge_queries,
        software_crafting,
        software_crafting_rebuild,
        status_admin_routes,
        status_api,
        status_api_support,
        status_domain_routes,
        status_gemini_routes,
        status_review_routes,
        status_video_studio_routes,
        task_queue,
        task_queue_lifecycle_ops,
        task_queue_metrics,
        task_queue_signed_review,
        unified_runtime,
        unified_runtime_video_validation,
        one_click_video_audio,
        video_product_audio_mux,
        video_product_builder,
        video_product_media_probe,
        video_product_package_finalize,
        video_product_package_verify,
        video_product_prompt_ops,
        video_product_source_ops,
        video_product_staging,
        video_production_templates,
        video_task_worker,
        video_task_worker_admission,
        video_task_worker_verify,
        autonomous_research_lifecycle,
        inspiration_evolution,
        inspiration_video_blueprint,
        video_shot_consistency,
        money_engine_schema,
        consciousness_loop,
        consciousness_loop_cli,
        autonomous_runtime_cli,
        video_product_scenes_ops,
        cyber_cosmos,
        cyber_cosmos_knowledge,
        unified_runtime_video_dispatch,
        research_knowledge_improvement_ops,
        web_portal,
        web_portal_cli,
        web_portal_sessions,
        task_queue_lease_ops,
        initiative_video_leases,
        one_click_video_compose,
        status_readonly_routes,
        commercial_workflows_video,
        autonomous_research_cycle,
        video_isolated_process_tree,
        commander_api_video_state,
    )

    assert hasattr(autonomous_research_report_writer, "persist_autonomous_research_report")
    assert hasattr(autonomous_research_persistence, "complete_feedback_proposal_research")
    assert hasattr(autonomous_research_persistence, "persist_cross_source_discrepancy_candidates")
    assert hasattr(status_gemini_routes, "send_gemini_artifact")
    assert hasattr(status_gemini_routes, "dispatch_gemini_get")
    assert hasattr(status_gemini_routes, "dispatch_gemini_post_pre_auth")
    assert hasattr(status_gemini_routes, "dispatch_gemini_post_authed")
    assert hasattr(status_admin_routes, "read_bounded_json_bytes")
    assert hasattr(status_admin_routes, "dispatch_admin_get")
    assert hasattr(status_admin_routes, "dispatch_admin_post")
    assert hasattr(status_review_routes, "dispatch_product_review_post")
    assert hasattr(status_review_routes, "dispatch_initiative_post")
    assert hasattr(video_product_source_ops, "build_video_product_from_source")
    assert hasattr(video_product_source_ops, "package_generated_clip_with_cantonese_narration")
    assert hasattr(video_product_source_ops, "record_creator_artifact")
    assert hasattr(one_click_video_packaging, "run_quality_gate_stage")
    assert hasattr(one_click_video_packaging, "run_package_product_stage")
    assert hasattr(one_click_video_packaging, "run_record_experience_stage")
    assert hasattr(research_knowledge_queries, "list_claim_evidence")
    assert hasattr(research_knowledge_queries, "claim_evidence_coverage")
    assert hasattr(research_knowledge_queries, "claim_dossier")
    assert hasattr(research_knowledge_queries, "search_context")
    assert hasattr(commercial_workflows_cli, "run_commercial_workflows_cli")
    assert hasattr(initiative_video_grants, "create_video_admission_grant")
    assert hasattr(initiative_video_grants, "consume_video_admission_grant")
    assert hasattr(initiative_video_grants, "revoke_video_admission_grant")
    assert hasattr(initiative_video_grants, "expire_video_admission_grant")
    assert hasattr(video_product_prompt_ops, "build_video_product_from_prompt")
    assert hasattr(autonomous_research_llm_ops, "synthesize_research_report")
    assert hasattr(autonomous_research_llm_ops, "review_research_claim")
    assert hasattr(autonomous_research_llm_ops, "create_research_improvement_proposals")
    assert hasattr(commercial_workflows_delivery, "issue_delivery_receipt")
    assert hasattr(commercial_workflows_delivery, "generate_operator_handoff")
    assert hasattr(commercial_workflows_delivery, "reconcile_verified_settlement")
    assert hasattr(video_task_worker_admission, "build_commander_approval_evidence")
    assert hasattr(video_task_worker_admission, "consume_commander_admission_grant")
    assert hasattr(initiative_performance, "record_initiative_performance")
    assert hasattr(initiative_performance, "analyze_initiative_performance")
    assert hasattr(one_click_video_commander, "execute_one_click_video_via_commander")
    assert hasattr(video_product_media_probe, "_probe_media_duration_seconds")
    assert hasattr(video_product_media_probe, "_inspect_product_video")
    assert hasattr(status_video_studio_routes, "dispatch_video_get")
    assert hasattr(status_video_studio_routes, "dispatch_fusion_and_studio_post")
    assert hasattr(autonomous_research_initiative_links, "plan_and_queue_creator_video_approval")
    assert hasattr(autonomous_research_initiative_links, "link_research_knowledge_and_build_product")
    assert hasattr(one_click_video_planning, "diagnose_video_environment_impl")
    assert hasattr(one_click_video_planning, "run_plan_script_stage")
    assert hasattr(research_knowledge_queries, "source_lineage_snapshot")
    assert hasattr(task_queue_metrics, "runtime_estimate_seconds")
    assert hasattr(task_queue_metrics, "aggregate_attempt_metrics")
    assert hasattr(task_queue_metrics, "aggregate_failure_metrics")
    assert hasattr(video_product_staging, "apply_motion_profile")
    assert hasattr(video_product_staging, "resolve_attempt_staging_directory")
    assert hasattr(video_product_staging, "resolve_checkpoint_scene_artifact")
    assert hasattr(video_product_staging, "write_packaged_clip_artifacts")
    assert hasattr(autonomous_research_initiative_links, "propose_and_merge_creator_initiative")
    assert hasattr(money_engine_reporting, "build_financial_summary")
    assert hasattr(money_engine_reporting, "generate_marketing_pack_record")
    assert hasattr(money_engine_reporting, "build_money_center_snapshot")
    assert hasattr(one_click_video_planning, "run_synthesize_narration_stage")
    assert hasattr(initiative_video_checkpoints, "record_video_stage_checkpoint")
    assert hasattr(initiative_video_checkpoints, "list_video_stage_checkpoints")
    assert hasattr(research_knowledge_identity, "record_source_identity_candidate")
    assert hasattr(research_knowledge_identity, "list_source_identity_candidates")
    assert hasattr(research_knowledge_identity, "review_source_identity_candidate")
    assert hasattr(task_queue_signed_review, "finish_pending_signed_review")
    assert hasattr(task_queue_signed_review, "pending_signed_reviews")
    assert hasattr(task_queue_signed_review, "complete_signed_review")
    assert hasattr(autonomous_runtime_value_radar, "persist_value_radar_input")
    assert hasattr(autonomous_runtime_value_radar, "load_value_radar_reports")
    assert hasattr(status_domain_routes, "dispatch_product_artifact_get")
    assert hasattr(status_domain_routes, "handle_status_options")
    assert hasattr(status_domain_routes, "dispatch_domain_prefix_post")
    assert hasattr(unified_runtime_video_validation, "validate_video_pipeline_execution_ticket")
    assert hasattr(unified_runtime_video_validation, "validate_video_pipeline_completion")
    assert hasattr(commercial_workflows_export, "_write_atomic_zip")
    assert hasattr(commercial_workflows_export, "export_commercial_run")
    assert hasattr(commercial_workflows_export, "read_commercial_workflows_summary")
    assert hasattr(video_product_package_verify, "verify_video_product_package")
    assert hasattr(commercial_autonomy_live_feedback, "fetch_live_market_candidates")
    assert hasattr(commercial_autonomy_live_feedback, "record_commercial_feedback")
    assert hasattr(video_product_audio_mux, "prepare_and_mux_narration_audio")
    assert hasattr(video_task_worker_admission, "finalize_approved_ticket_impl")
    assert hasattr(autonomous_research_topics, "DYNAMIC_RESEARCH_GAPS")
    assert hasattr(autonomous_research_topics, "RESEARCH_TOPICS")
    assert hasattr(software_crafting_rebuild, "validate_static_artifacts_impl")
    assert hasattr(software_crafting_rebuild, "execute_rebuild_impl")
    assert hasattr(money_engine_reporting, "run_autopilot_cycle_impl")
    assert hasattr(research_knowledge_failure_ops, "record_classified_failure_research_impl")
    assert hasattr(research_knowledge_failure_ops, "record_classified_failure_experiment_impl")
    assert hasattr(initiative_video_attempts, "complete_video_attempt_impl")
    assert hasattr(initiative_video_attempts, "fail_video_attempt_impl")
    assert hasattr(web_portal_cli, "resolve_portal_data_paths")
    assert hasattr(web_portal_cli, "run_web_portal_cli")
    assert hasattr(status_api_support, "build_agent_org_chart")
    assert hasattr(status_api_support, "build_agents")
    assert hasattr(status_api_support, "build_feedback")
    assert hasattr(status_api_support, "build_improvements")
    assert hasattr(status_api_support, "run_status_video_job")
    assert hasattr(status_api_support, "run_status_api_cli")
    assert hasattr(task_queue_lifecycle_ops, "cancel_task_impl")
    assert hasattr(task_queue_lifecycle_ops, "pause_task_impl")
    assert hasattr(task_queue_lifecycle_ops, "resume_task_impl")
    assert hasattr(task_queue_lifecycle_ops, "retry_task_impl")
    assert hasattr(one_click_video_audio, "produce_mixed_audio_track")
    assert hasattr(video_task_worker_verify, "_verify_background_music_reference")
    assert hasattr(video_task_worker_verify, "load_prebuilt_narration_script")
    assert hasattr(video_task_worker_verify, "verify_video_package_artifacts")
    assert hasattr(video_product_package_finalize, "finalize_packaged_clip_qa_and_storyboard")
    assert hasattr(video_product_package_finalize, "run_video_product_builder_cli")
    assert hasattr(autonomous_research_lifecycle, "refresh_browser_capabilities_impl")
    assert hasattr(autonomous_research_lifecycle, "interrupted_cycle_checkpoint_impl")
    assert hasattr(autonomous_research_lifecycle, "run_once_scoped_impl")
    assert hasattr(inspiration_video_blueprint, "compile_viral_video_blueprint")
    assert hasattr(video_shot_consistency, "evaluate_shot_consistency")
    assert hasattr(video_shot_consistency, "compare_shot_rework_consistency")
    assert hasattr(money_engine_schema, "init_money_engine_schema")
    assert hasattr(consciousness_loop_cli, "read_mind_status")
    assert hasattr(consciousness_loop_cli, "run_consciousness_loop_cli")
    assert hasattr(autonomous_runtime_cli, "enqueue_local_workflow_impl")
    assert hasattr(autonomous_runtime_cli, "run_autonomous_runtime_cli")
    assert hasattr(video_product_scenes_ops, "build_video_product_from_scenes")
    assert hasattr(cyber_cosmos_knowledge, "build_knowledge_graph")
    assert hasattr(cyber_cosmos_knowledge, "build_knowledge_node_enriched")
    assert hasattr(unified_runtime_video_dispatch, "dispatch_video_pipeline_once_impl")
    assert hasattr(research_knowledge_improvement_ops, "record_commander_outcome_impl")
    assert hasattr(research_knowledge_improvement_ops, "aggregate_improvement_signals_impl")
    assert hasattr(research_knowledge_improvement_ops, "sync_improvement_proposal_state_impl")
    assert hasattr(web_portal_sessions, "PortalError")
    assert hasattr(web_portal_sessions, "PortalSessionStore")
    assert hasattr(task_queue_lease_ops, "claim_next_task_impl")
    assert hasattr(task_queue_lease_ops, "heartbeat_task_impl")
    assert hasattr(task_queue_lease_ops, "finish_task_impl")
    assert hasattr(initiative_video_leases, "claim_next_video_attempt_impl")
    assert hasattr(initiative_video_leases, "renew_video_attempt_lease_impl")
    assert hasattr(initiative_video_leases, "release_video_attempt_impl")
    assert hasattr(initiative_video_leases, "cancel_video_attempt_impl")
    assert hasattr(initiative_video_leases, "retry_failed_video_attempt_impl")
    assert hasattr(one_click_video_compose, "run_compose_video_stage")
    assert hasattr(status_readonly_routes, "dispatch_readonly_get")
    assert hasattr(commercial_workflows_video, "run_cantonese_video_workflow_impl")
    assert hasattr(autonomous_research_cycle, "run_once_with_cycle_impl")
    assert hasattr(video_isolated_process_tree, "_terminate_process_tree")
    assert hasattr(video_isolated_process_tree, "_windows_process_tree")
    assert hasattr(commander_api_video_state, "iter_video_produce_sse_frames")
    assert hasattr(commander_api_video_state, "complete_video_produce_task")
    assert hasattr(commander_api_video_state, "register_video_produce_task")

    ar_lines = len(Path(autonomous_research.__file__).read_text(encoding="utf-8").splitlines())
    wp_lines = len(Path(web_portal.__file__).read_text(encoding="utf-8").splitlines())
    sc_lines = len(Path(software_crafting.__file__).read_text(encoding="utf-8").splitlines())
    ar_rt_lines = len(Path(autonomous_runtime.__file__).read_text(encoding="utf-8").splitlines())
    ca_lines = len(Path(commercial_autonomy.__file__).read_text(encoding="utf-8").splitlines())
    ur_lines = len(Path(unified_runtime.__file__).read_text(encoding="utf-8").splitlines())
    vpt_lines = len(Path(video_production_templates.__file__).read_text(encoding="utf-8").splitlines())
    sa_lines = len(Path(status_api.__file__).read_text(encoding="utf-8").splitlines())
    vpb_lines = len(Path(video_product_builder.__file__).read_text(encoding="utf-8").splitlines())
    ocv_lines = len(Path(one_click_video.__file__).read_text(encoding="utf-8").splitlines())
    rk_lines = len(Path(research_knowledge.__file__).read_text(encoding="utf-8").splitlines())
    cw_lines = len(Path(commercial_workflows.__file__).read_text(encoding="utf-8").splitlines())
    ie_lines = len(Path(initiative_engine.__file__).read_text(encoding="utf-8").splitlines())
    vtw_lines = len(Path(video_task_worker.__file__).read_text(encoding="utf-8").splitlines())
    tq_lines = len(Path(task_queue.__file__).read_text(encoding="utf-8").splitlines())
    me_lines = len(Path(money_engine.__file__).read_text(encoding="utf-8").splitlines())
    cl_lines = len(Path(consciousness_loop.__file__).read_text(encoding="utf-8").splitlines())
    cc_lines = len(Path(cyber_cosmos.__file__).read_text(encoding="utf-8").splitlines())
    assert ar_lines < 1200, f"autonomous_research.py unexpectedly large: {ar_lines}"
    assert sc_lines < 1200, f"software_crafting.py unexpectedly large: {sc_lines}"
    assert ar_rt_lines < 1200, f"autonomous_runtime.py unexpectedly large: {ar_rt_lines}"
    assert sa_lines < 1200, f"status_api.py unexpectedly large: {sa_lines}"
    assert ca_lines < 1200, f"commercial_autonomy.py unexpectedly large: {ca_lines}"
    assert vpb_lines < 1200, f"video_product_builder.py unexpectedly large: {vpb_lines}"
    assert cl_lines < 1200, f"consciousness_loop.py unexpectedly large: {cl_lines}"
    assert cc_lines < 1200, f"cyber_cosmos.py unexpectedly large: {cc_lines}"
    assert me_lines < 1200, f"money_engine.py unexpectedly large: {me_lines}"
    assert ocv_lines < 1200, f"one_click_video.py unexpectedly large: {ocv_lines}"
    assert rk_lines < 1200, f"research_knowledge.py unexpectedly large: {rk_lines}"
    assert wp_lines < 1200, f"web_portal.py unexpectedly large: {wp_lines}"
    assert tq_lines < 1200, f"task_queue.py unexpectedly large: {tq_lines}"
    assert cw_lines < 1200, f"commercial_workflows.py unexpectedly large: {cw_lines}"
    assert ur_lines < 1200, f"unified_runtime.py unexpectedly large: {ur_lines}"
    assert vpt_lines < 1200, f"video_production_templates.py unexpectedly large: {vpt_lines}"
    assert ie_lines < 1200, f"initiative_engine.py unexpectedly large: {ie_lines}"
    assert vtw_lines < 1200, f"video_task_worker.py unexpectedly large: {vtw_lines}"
    pkg_dir = Path(research_knowledge.__file__).parent
    oversized = [
        (p.name, len(p.read_text(encoding="utf-8").splitlines()))
        for p in pkg_dir.rglob("*.py")
        if len(p.read_text(encoding="utf-8").splitlines()) >= 1200
    ]
    assert not oversized, f"src/muse contains >=1200-line modules: {oversized}"
