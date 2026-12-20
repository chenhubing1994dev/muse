"""Entry-point registry (backlog A): every way work can start in Muse is enumerated and classified.

The diagnostic probe L4.12 enumerates the *actual* entry points from source (status_api POST blocks,
control-center POST routes, Commander/Omega prefixes, autonomous routines, worker handlers, the
video completion hook, console scripts and ``python -m`` modules) and fails when

* an actual entry point is missing here (new entries cannot slip in unclassified), or a registered
  one no longer exists (stale registry);
* an entry declared ``commander_ticket`` / ``approval_gated`` / ``kill_switch_gated`` /
  ``legacy_ticket`` lacks the matching evidence in its source segment;
* the number of ``debt`` entries exceeds :data:`DEBT_CEILING` (it may only go down).

Classes
-------
commander_ticket   runs inside a MuseCommander ticket (approval gate, review, receipt, cost ledger)
approval_gated     acts only after an explicit human decision / confirmation phrase (pre-Commander gate)
legacy_ticket      executes TaskQueue tickets claimed by the worker (same SSOT, no MuseCommander receipt)
kill_switch_gated  automated housekeeping that at least obeys the global Commander gate
safety_stop        stop/pause actions that only reduce activity: always allowed, audited, never start work
guard_only         request validation shared by several routes; performs no action itself
user_cli           a command a human types locally (direct user action; not an agent decision)
debt               writes / external work without any of the above — migration backlog, honestly listed
"""
from __future__ import annotations

CLASSES = ("commander_ticket", "approval_gated", "legacy_ticket", "kill_switch_gated", "safety_stop", "guard_only",
           "user_cli", "debt")

# status_api do_POST blocks, keyed by the exact (stripped) source line that opens the block.
STATUS_API_POST_BLOCKS: dict[str, tuple[str, str]] = {
    'if parsed.path.startswith("/api/v1/genesis/"):': ("approval_gated", "Genesis X Phase 4: delegates to genesis_dashboard_service.handle_genesis_dashboard (human actor prefix + explicit confirmation)"),
    'if parsed.path.startswith("/api/v1/omega/"):': ("approval_gated", "P1/C10: delegates to omega_api (all 10/10 POST routes individually AST-audited in OMEGA_POST_ROUTES via L4.12)"),
    'if parsed.path.startswith("/api/v1/money-center/"):': ("commander_ticket", "CP024: Money Center POST routes via commander_routes.submit_and_wait (route.money_center_action)"),
    'if parsed.path.startswith("/api/v1/studio/workbench/"):': ("commander_ticket", "Phase 1: Creative Studio workbench POST routes via commander_routes.submit_and_wait (route.creative_studio_action)"),
    'if parsed.path.startswith("/api/v1/soul/"):': ("commander_ticket", "Phase 2+3: Soul Spark & 12GB VRAM Relay POST routes via commander_routes.submit_and_wait (route.soul_engine_action)"),
    'if parsed.path == "/api/v1/immortal/mentor/ask_stream":': ("kill_switch_gated", "Muse Immortal mentor streaming guidance obeying check_global_gate"),
    'if parsed.path.startswith("/api/v1/immortal/"):': ("commander_ticket", "Muse Immortal POST routes via commander_routes.submit_and_wait (route.immortal_action)"),
    'if parsed.path.startswith("/api/v1/fascon/"):': ("kill_switch_gated", "Fascon native kernel loopback benchmark/telemetry calls obeying check_global_gate"),
    'if parsed.path in ("/api/v1/plan/preview", "/api/v1/plan/draft"):': ("user_cli", "Stateless in-memory DAG plan preview/draft computation with zero persistent side effects"),
    'if parsed.path.startswith("/api/v1/commander/"):': ("commander_ticket", "commander_api: approve/cancel/kill on MuseCommander"),
    'if parsed_path == "/v1/gemini/tasks":': ("approval_gated", "Gemini sidecar task intake creates waiting_approval Commander tickets"),
    'if parsed_path.startswith("/api/v1/approvals/") and handler._gemini_task_authorized():': ("guard_only", "blocks task-scoped tokens from accessing the human approval domain"),
    'if not re.fullmatch(r"/api/v1/approvals/[0-9a-f]{32}/decision", parsed_path):': ("approval_gated", "explicit human decision on Gemini sidecar ticket via decide()"),
    'if human_review_approval_match:': ("approval_gated", "explicit human review passphrase + APPROVE-HUMAN-REVIEW confirmation"),
    'if parsed.path.startswith("/api/v1/control/"):': ("approval_gated", "C7: delegates to control_center_api (every route audited in CONTROL_POST_ROUTES with confirmation / waiting_approval / submit_and_wait)"),
    'if decide_match or parsed.path == "/api/v1/reviewer-key/initialize":': ("approval_gated", "SIGN-REVIEW / INIT-REVIEWER-KEY confirmation phrases"),
    'if parsed.path == "/api/v1/plugins/discover" or parsed.path.startswith("/api/v1/plugins/"):': ("approval_gated", "plugin approve/enable require explicit human calls"),
    'if parsed.path.startswith("/api/v1/companion/"):': ("approval_gated", "pairing approve/deny/revoke are explicit human decisions"),
    'if parsed.path == "/api/v1/fusion/submit" or re.fullmatch(r"/api/v1/fusion/jobs/[a-f0-9]{32}/(?:approve|rollback)", parsed.path):': ("approval_gated", "FUSE-CAPABILITIES confirmation"),
    "if parsed.path in DAEMON_CONTROL_ROUTES:": ("guard_only", "Content-Length validation for daemon routes"),
    "if parsed.path in DAEMON_SAFETY_ROUTES:": ("safety_stop", "daemon stop/pause, audited to safety_actions.jsonl"),
    "if parsed.path in DAEMON_START_ROUTES:": ("commander_ticket", "C4: daemon start/resume/once via submit_and_wait"),
    "if parsed.path in {": ("commander_ticket", "P1/C10: creative studio search-media/generate-script/render/philosophy-inject via submit_and_wait (route.studio_action)"),
    "if visual_review_match:": ("approval_gated", "C6: RECORD-VISUAL-REVIEW explicit human confirmation + checklist"),
    "if subtitle_approval_match:": ("approval_gated", "human subtitle approval"),
    'if parsed.path == "/api/v1/pipelines/submit":': ("commander_ticket", "C9: pipeline controller submit via submit_and_wait"),
    "if initiative_performance_match:": ("commander_ticket", "C8: initiative performance write via submit_and_wait"),
    "if initiative_feedback_match:": ("commander_ticket", "C8: initiative feedback write via submit_and_wait"),
    'if parsed.path == "/api/v1/video-approval-requests":': ("approval_gated", "C7: creates waiting_approval one-time video approval ticket via commander_planner"),
    "if approval_match:": ("approval_gated", "video approval request approve"),
    'if parsed.path == "/api/v1/video-products":': ("commander_ticket", "C9: video product admission via submit_and_wait"),
    'if parsed.path == "/api/v1/radar/scan":': ("commander_ticket", "C5: capability radar via submit_and_wait"),
    'if parsed.path == "/api/v1/inspirations/evolve":': ("commander_ticket", "T2 commander_routes.submit_and_wait"),
    'if parsed.path == "/api/v1/inspirations":': ("commander_ticket", "T2 commander_routes.submit_and_wait"),
    'if parsed.path == "/api/v1/galaxy/route-preview":': ("commander_ticket", "C6: specialist route preview via submit_and_wait"),
    'if parsed.path == "/api/v1/metaphysics/yijing":': ("commander_ticket", "C6: symbolic yijing inquiry via submit_and_wait"),
    'if parsed.path != "/api/v1/feedback":': ("commander_ticket", "C6: structured feedback write via submit_and_wait"),
}

CONTROL_POST_ROUTES: dict[str, tuple[str, str]] = {
    "/api/v1/control/tasks": ("approval_gated", "submit_task creates waiting_approval tickets"),
    "/api/v1/control/tasks/({_TASK_ID})/(cancel|retry)": ("approval_gated", "explicit operator action with confirmation"),
    "/api/v1/control/approvals/({_TASK_ID})/decide": ("approval_gated", "APPROVE-TICKET confirmation"),
    "/api/v1/control/memory/candidates/([0-9]{1,12})/decide": ("approval_gated", "human memory candidate decision"),
    "/api/v1/control/xuanshu/hypotheses": ("commander_ticket", "T2 write_to_wiki via submit_and_wait"),
    "/api/v1/control/xuanshu/dispatch": ("approval_gated", "SUBMIT-TO-COMMANDER creates waiting_approval ticket"),
    "/api/v1/control/creation/feedback": ("approval_gated", "LINK-FEEDBACK-TO-CLAIM confirmation"),
}

# Per-route governance classification for /api/v1/omega/* POST endpoints (Checkpoint 018–019).
# Classes: COMMANDER_REQUIRED | STATELESS_ALLOWED | HUMAN_APPROVAL_REQUIRED | BLOCKED
OMEGA_CLASSES = (
    "COMMANDER_REQUIRED",
    "STATELESS_ALLOWED",
    "HUMAN_APPROVAL_REQUIRED",
    "BLOCKED",
)

OMEGA_POST_ROUTES: dict[str, tuple[str, str]] = {
    "/api/v1/omega/safety/control": ("HUMAN_APPROVAL_REQUIRED", "SafetyController pause/resume/kill(KILL-SWITCH)/reset(KILL_RESET_PHRASE)"),
    "/api/v1/omega/evolution/rollback": ("HUMAN_APPROVAL_REQUIRED", "High-risk Commander ticket via submit_and_wait + ROLLBACK-<v> + human approval"),
    "/api/v1/omega/film/rework-shot": ("HUMAN_APPROVAL_REQUIRED", "REWORK-SINGLE-SHOT + user:/human: identity + rework_single_shot_via_commander"),
    "/api/v1/omega/feedback/upload": ("COMMANDER_REQUIRED", "Persists feedback & claim links via submit_and_wait (route.omega_feedback_upload)"),
    "/api/v1/omega/research/investigate": ("COMMANDER_REQUIRED", "Persists ClaimDossierStore dossier via submit_and_wait (route.omega_research_investigate)"),
    "/api/v1/omega/film/retention": ("COMMANDER_REQUIRED", "Persists Agent-Track retention candidates to MemoryStore via submit_and_wait (route.omega_film_retention)"),
    "/api/v1/omega/xuanshu/fuse": ("STATELESS_ALLOWED", "Pure in-memory symbolic fusion calculation with zero persistent side effects"),
    "/api/v1/omega/unit-economics/simulate": ("STATELESS_ALLOWED", "Pure in-memory unit-economics simulation with zero persistent side effects"),
    "/api/v1/omega/quotes/extract": ("STATELESS_ALLOWED", "Pure in-memory CSV/XLSX/PDF quote parser with zero persistent side effects"),
    "/api/v1/omega/film/plan": ("STATELESS_ALLOWED", "Pure in-memory CinematicFactory DAG planner with zero persistent side effects"),
}

ROUTINES: dict[str, tuple[str, str]] = {name: ("kill_switch_gated", "AutonomousSupervisor.run_tick checks the global Commander gate")
                                        for name in ("watchdog_check", "knowledge_lint", "capability_scan", "queue_health",
                                                     "autonomous_research", "video_worker", "autonomous_value_radar")}

WORKER_HANDLERS: dict[str, tuple[str, str]] = {
    name: ("legacy_ticket", "worker.run_once claims TaskQueue tickets (approval-respecting SSOT)")
    for name in ("echo", "approved_plan_intake", "trigger_work_proposal", "review_followup_research",
                 "local_workflow", "inspiration_evolution")
}

HOOKS: dict[str, tuple[str, str]] = {
    "video_task_worker.trigger_publish_bundle_after_video": ("commander_ticket", "T4 Workflow C plan per video package"),
}

# Current honest debt count, counted per source block. It may only be lowered when debt is migrated.
# History: 14 blocks (C3) → 13 (C4: daemon start/resume/once) → 12 (C5: radar scan)
# → 8 (C6: galaxy/route-preview, metaphysics/yijing, feedback via submit_and_wait; visual_review confirmation-gated)
# → 6 (C7: /api/v1/control/ per-route audited + /api/v1/video-approval-requests creates waiting_approval ticket)
# → 4 (C8 / ckpt016: initiative performance & feedback migrated to submit_and_wait Commander tickets)
# → 2 (C9 / ckpt017: /api/v1/pipelines/submit & /api/v1/video-products migrated to submit_and_wait Commander tickets)
# → 0 (C10 / P1: studio POST routes migrated to submit_and_wait Commander tickets; /api/v1/omega/ 10/10 per-route AST-audited).
DEBT_CEILING = 0


# Console scripts (pyproject) and `python -m` modules: direct local user commands (class user_cli).
CONSOLE_SCRIPTS: frozenset[str] = frozenset({
    "muse=muse.cli:main",
    "muse-agent-status=muse.herdr_adapter:main",
    "muse-agents=muse.agent_discovery:main",
    "muse-autonomous=muse.autonomous_runtime:main",
    "muse-autonomy=muse.autonomy:main",
    "muse-autoresearch=muse.autoresearch_runner:main",
    "muse-bridge=muse.chatgpt_bridge:main",
    "muse-business=muse.business_opportunities:main",
    "muse-candidate-enqueue=muse.candidate_enqueuer:main",
    "muse-capabilities=muse.capability_cli:main",
    "muse-chat=muse.chat_cli:main",
    "muse-chatanywhere-smoke=muse.chatanywhere_smoke:main",
    "muse-chimera-voice=muse.chimera_vocal:main",
    "muse-companion-host=muse.companion_transport:main",
    "muse-consciousness=muse.consciousness_engine:main",
    "muse-desktop=muse.desktop_adapter:main",
    "muse-evolution=muse.evolution_guard:main",
    "muse-feedback=muse.feedback_cli:main",
    "muse-ffmpeg-skill=muse.ffmpeg_skill:main",
    "muse-film=muse.cinematic_factory:main",
    "muse-herdr-core-smoke=muse.herdr_core_smoke:main",
    "muse-idle-watch=muse.idle_watch:main",
    "muse-improve=muse.improvement_cli:main",
    "muse-inspire=muse.inspiration:main",
    "muse-intake=muse.intake_runtime:main",
    "muse-intent=muse.intent_cli:main",
    "muse-media=muse.media:main",
    "muse-memory=muse.memory_cli:main",
    "muse-mind=muse.consciousness_loop:main",
    "muse-model-supervisor=muse.model_supervisor:main",
    "muse-open-design=muse.open_design:main",
    "muse-philosophy=muse.philosophy:main",
    "muse-piper-tts=muse.piper_tts:main",
    "muse-plan-hour=muse.workload_cli:main",
    "muse-plugins=muse.plugin_platform:main",
    "muse-portal-admin=muse.web_portal_admin:main",
    "muse-portal-db=muse.portal_maintenance:main",
    "muse-product=muse.product_builder:main",
    "muse-progress=muse.progress_cli:main",
    "muse-prompt=muse.prompt_engine:main",
    "muse-prototype=muse.prototype_builder:main",
    "muse-quotes=muse.quote_intelligence:main",
    "muse-radar=muse.capability_radar:main",
    "muse-recreate=muse.software_recreation:main",
    "muse-ref-repair=muse.inspiration_ref_repair:main",
    "muse-reflect=muse.memory_reflection:main",
    "muse-reminders=muse.reminders:main",
    "muse-research=muse.research:main",
    "muse-research-pipeline=muse.research_pipeline:main",
    "muse-research-read=muse.research_fetch:main",
    "muse-research-wiki-audit=muse.research_wiki_audit:main",
    "muse-research-wiki-citation=muse.research_wiki_citation:main",
    "muse-research-wiki-review=muse.research_wiki_review:main",
    "muse-research-wiki-review-record=muse.research_wiki_review_record:main",
    "muse-resume=muse.handoff:main",
    "muse-revenue-ledger=muse.revenue_ledger:main",
    "muse-reviewer-attest=muse.reviewer_attestation:main",
    "muse-routines=muse.routines:main",
    "muse-ruflo=muse.ruflo_adapter:main",
    "muse-runtime=muse.unified_runtime:main",
    "muse-signed-review=muse.signed_review:main",
    "muse-software-craft=muse.software_crafting:main",
    "muse-source-identity=muse.source_identity_cli:main",
    "muse-status-api=muse.status_api:main",
    "muse-task=muse.task_cli:main",
    "muse-test=muse.test_runner:main",
    "muse-value=muse.value_forge:main",
    "muse-video=muse.video_factory:main",
    "muse-video-clips=muse.video_highlights:main",
    "muse-video-editable-export=muse.video_editable_export:main",
    "muse-video-fusion=muse.video_upstream_fusion:main",
    "muse-video-herk=muse.video_adapters.herk_edit_kit:main",
    "muse-video-product=muse.video_product_builder:main",
    "muse-video-publish-pack=muse.video_publish_package:main",
    "muse-video-qa=muse.video_qa:main",
    "muse-video-recipe-trace=muse.video_recipe_trace:main",
    "muse-video-reviewer-signer=muse.video_reviewer_signer:main",
    "muse-video-studio=muse.video_studio:main",
    "muse-video-talking-head=muse.video_adapters.chengfeng_videocut:main",
    "muse-video-worker=muse.video_task_worker:main",
    "muse-watchdog=muse.watchdog:main",
    "muse-web-portal=muse.web_portal:main",
    "muse-worker=muse.worker:main",
})
MAIN_MODULES: frozenset[str] = frozenset({
    "muse.__main__",
    "muse.audit",
    "muse.agent_discovery",
    "muse.autonomous_runtime",
    "muse.autonomy",
    "muse.autoresearch_runner",
    "muse.candidate_enqueuer",
    "muse.cantonese_copy_director",
    "muse.cantonese_tts",
    "muse.cantonese_wan21_composer",
    "muse.capability_cli",
    "muse.capability_radar",
    "muse.chat_cli",
    "muse.chatanywhere_smoke",
    "muse.chatgpt_bridge",
    "muse.chimera_vocal",
    "muse.cinematic_factory",
    "muse.cli",
    "muse.commercial_workflows",
    "muse.companion_transport",
    "muse.consciousness_engine",
    "muse.consciousness_loop",
    "muse.contextual_inquiry_cli",
    "muse.creative_batch_factory",
    "muse.creative_channel_matrix",
    "muse.creative_channel_producer",
    "muse.creative_client_crm",
    "muse.creative_delivery_diff",
    "muse.creative_delivery_signer",
    "muse.creative_exec_brief",
    "muse.creative_media_ratecard",
    "muse.creative_podcast_rss",
    "muse.creative_production_schedule",
    "muse.creative_project_pnl",
    "muse.creative_project_template",
    "muse.creative_receivables_ledger",
    "muse.creative_release_gate",
    "muse.creative_retention_policy",
    "muse.creative_review_pack",
    "muse.creative_sponsor_proposal",
    "muse.creative_studio_api",
    "muse.creative_studio_audit_all",
    "muse.creative_studio_telemetry",
    "muse.creative_studio_watch",
    "muse.creative_tax_pack",
    "muse.desktop_adapter",
    "muse.evolution_guard",
    "muse.feedback_cli",
    "muse.ffmpeg_skill",
    "muse.genesis_cpu_bench",
    "muse.handoff",
    "muse.herdr_adapter",
    "muse.herdr_core_smoke",
    "muse.idle_watch",
    "muse.improvement_cli",
    "muse.inspiration",
    "muse.inspiration_ref_repair",
    "muse.intake_runtime",
    "muse.intent_cli",
    "muse.lease_recovery",
    "muse.local_dashboard",
    "muse.main",
    "muse.media",
    "muse.memory_cli",
    "muse.memory_reflection",
    "muse.model_supervisor",
    "muse.money_cli",
    "muse.monetization_pilot",
    "muse.muse_commander",
    "muse.one_click_video",
    "muse.open_design",
    "muse.piper_tts",
    "muse.plugin_platform",
    "muse.portal_maintenance",
    "muse.product_builder",
    "muse.progress_cli",
    "muse.prompt_engine",
    "muse.prototype_builder",
    "muse.quote_intelligence",
    "muse.reminders",
    "muse.research",
    "muse.research_fetch",
    "muse.research_pipeline",
    "muse.research_wiki_audit",
    "muse.research_wiki_citation",
    "muse.research_wiki_review",
    "muse.research_wiki_review_record",
    "muse.creative_commander_bridge",
    "muse.revenue_ledger",
    "muse.reviewer_attestation",
    "muse.routines",
    "muse.ruflo_adapter",
    "muse.signed_review",
    "muse.soul_dialogue_engine",
    "muse.soul_dream_incubator",
    "muse.soul_evolution_studio",
    "muse.soul_aesthetic_podcast",
    "muse.soul_dna_director",
    "muse.soul_72_transformations",
    "muse.soul_autonomous_theater",
    "muse.soul_chronicle_worldview",
    "muse.soul_inner_parliament",
    "muse.soul_memory_distiller",
    "muse.soul_spark_engine",
    "muse.publish_distribution_hub",
    "muse.software_crafting",
    "muse.software_recreation",
    "muse.source_identity_cli",
    "muse.status_api",
    "muse.system_pulse",
    "muse.task_cli",
    "muse.test_runner",
    "muse.unified_runtime",
    "muse.value_forge",
    "muse.video_editable_export",
    "muse.video_factory",
    "muse.video_highlights",
    "muse.video_motion_diagnostics",
    "muse.video_product_builder",
    "muse.video_prompt_studio",
    "muse.video_publish_package",
    "muse.video_qa",
    "muse.video_recipe_trace",
    "muse.video_reviewer_signer",
    "muse.video_studio",
    "muse.video_task_worker",
    "muse.video_upstream_fusion",
    "muse.vram_pipeline_orchestrator",
    "muse.watchdog",
    "muse.web_portal",
    "muse.web_portal_admin",
    "muse.worker",
    "muse.workflow_a",
    "muse.workflow_c",
    "muse.workload_cli",
})


def all_entries() -> dict[str, tuple[str, str]]:
    merged: dict[str, tuple[str, str]] = {}
    for prefix, table in (("http:status_api:", STATUS_API_POST_BLOCKS), ("http:control:", CONTROL_POST_ROUTES),
                          ("routine:", ROUTINES), ("worker:", WORKER_HANDLERS), ("hook:", HOOKS)):
        for key, value in table.items():
            merged[prefix + key] = value
    return merged


def audit_omega_post_routes(
    omega_source: str,
    *,
    registry: dict[str, tuple[str, str]] | None = None,
    registry_source: str | None = None,
    commander_routes_source: str | None = None,
) -> dict[str, Any]:
    """AST-audit all /api/v1/omega/* POST routes in omega_api.py against OMEGA_POST_ROUTES."""
    import ast
    import re

    reg_map = OMEGA_POST_ROUTES if registry is None else registry
    problems: list[str] = []

    # 1. Detect duplicate keys in OMEGA_POST_ROUTES source literal (Python dicts silently overwrite duplicates)
    if registry_source is not None:
        try:
            reg_tree = ast.parse(registry_source)
            for node in ast.walk(reg_tree):
                target_name = None
                dict_node = None
                if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                    target_name = node.target.id
                    dict_node = node.value
                elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    target_name = node.targets[0].id
                    dict_node = node.value
                if target_name == "OMEGA_POST_ROUTES" and isinstance(dict_node, ast.Dict):
                    seen_keys: set[str] = set()
                    for k_node in dict_node.keys:
                        if isinstance(k_node, ast.Constant) and isinstance(k_node.value, str):
                            if k_node.value in seen_keys:
                                problems.append(f"duplicate omega registration: {k_node.value}")
                            seen_keys.add(k_node.value)
        except SyntaxError as exc:
            problems.append(f"registry_source syntax error: {exc}")

    # 2. Parse omega_api.py and discover all POST sub-routes in def _post(...)
    tree = ast.parse(omega_source)
    post_fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_post"), None)
    if post_fn is None:
        return {
            "ok": False,
            "actual_routes": [],
            "registered_routes": sorted(reg_map),
            "counts_by_class": {},
            "problems": problems + ["omega_api.py missing def _post"],
        }

    actual_segments: dict[str, list[str]] = {}
    for stmt in post_fn.body:
        if not isinstance(stmt, ast.If):
            continue
        seg = ast.get_source_segment(omega_source, stmt) or ""
        found_in_test: list[str] = []
        for node in ast.walk(stmt.test):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/api/v1/omega/"):
                found_in_test.append(node.value)
        for route in found_in_test:
            actual_segments.setdefault(route, []).append(seg)

    for route, segs in sorted(actual_segments.items()):
        if len(segs) > 1:
            problems.append(f"duplicate omega route branch in source: {route}")

    actual_set = set(actual_segments)
    reg_set = set(reg_map)
    for r in sorted(actual_set - reg_set):
        problems.append(f"unregistered omega route: {r}")
    for r in sorted(reg_set - actual_set):
        problems.append(f"stale omega registration: {r}")

    # 3. Parse commander_routes.py handler bindings if supplied
    registered_cmd_handlers: set[str] = set()
    handler_const_values: dict[str, str] = {}
    core_has_ticket_check = False
    if commander_routes_source is not None:
        for m in re.finditer(r'^(HANDLER_[A-Z0-9_]+)\s*=\s*"([^"]+)"', commander_routes_source, re.M):
            handler_const_values[m.group(1)] = m.group(2)
        for m in re.finditer(r'(HANDLER_[A-Z0-9_]+)\s*:', commander_routes_source):
            registered_cmd_handlers.add(m.group(1))
        core_has_ticket_check = "require_commander_ticket(" in commander_routes_source

    # 4. Validate classification and implementation evidence per route
    counts_by_class: dict[str, int] = {c: 0 for c in OMEGA_CLASSES}
    persist_write_re = re.compile(
        r"\b(sqlite3\.connect|ClaimDossierStore|MemoryStore|FeedbackStore)\s*\(|\.(write_text|write_bytes)\s*\("
    )
    commander_call_re = re.compile(r"\b(submit_and_wait|rework_single_shot_via_commander)\s*\(")
    human_gate_re = re.compile(r"(confirmation|KILL-SWITCH|KILL_RESET_PHRASE|ROLLBACK-|REWORK-SINGLE-SHOT|approved_by)")
    blocked_re = re.compile(r"(raise\s+(PermissionError|ValueError)|return\s+(403|409|410)\b)")

    for route, entry in sorted(reg_map.items()):
        if not isinstance(entry, tuple) or len(entry) < 1 or not entry[0]:
            problems.append(f"omega {route}: missing classification")
            continue
        cls = entry[0]
        if cls not in OMEGA_CLASSES:
            problems.append(f"omega {route}: invalid class {cls!r} (expected one of {OMEGA_CLASSES})")
            continue
        counts_by_class[cls] = counts_by_class.get(cls, 0) + 1
        if route not in actual_segments:
            continue
        seg = "\n".join(actual_segments[route])
        if cls == "COMMANDER_REQUIRED":
            if "submit_and_wait(" not in seg:
                problems.append(f"omega {route}: COMMANDER_REQUIRED missing submit_and_wait()")
            handler_refs = re.findall(r"\b(HANDLER_[A-Z0-9_]+)\b", seg)
            if not handler_refs:
                problems.append(f"omega {route}: COMMANDER_REQUIRED missing HANDLER_* binding")
            elif commander_routes_source is not None:
                for href in handler_refs:
                    if href not in handler_const_values or href not in registered_cmd_handlers:
                        problems.append(f"omega {route}: COMMANDER_REQUIRED handler {href} not registered in commander_routes.py")
                if not core_has_ticket_check:
                    problems.append(f"omega {route}: commander_routes.py missing require_commander_ticket() enforcement")
            if persist_write_re.search(seg):
                problems.append(f"omega {route}: COMMANDER_REQUIRED directly invokes persistent write in omega_api._post")
        elif cls == "STATELESS_ALLOWED":
            if commander_call_re.search(seg) or persist_write_re.search(seg) or "MuseCommander" in seg or "TaskQueue" in seg:
                problems.append(f"omega {route}: STATELESS_ALLOWED contains persistent or Commander write evidence")
        elif cls == "HUMAN_APPROVAL_REQUIRED":
            if not human_gate_re.search(seg):
                problems.append(f"omega {route}: HUMAN_APPROVAL_REQUIRED missing confirmation or human identity check")
            if ("rollback" in route or "rework" in route) and not commander_call_re.search(seg):
                problems.append(f"omega {route}: high-risk HUMAN_APPROVAL_REQUIRED route missing Commander invocation")
        elif cls == "BLOCKED":
            if not blocked_re.search(seg) or commander_call_re.search(seg):
                problems.append(f"omega {route}: BLOCKED route must fail-closed without execution fallback")

    return {
        "ok": len(problems) == 0,
        "actual_routes": sorted(actual_set),
        "registered_routes": sorted(reg_set),
        "counts_by_class": counts_by_class,
        "problems": problems,
    }
