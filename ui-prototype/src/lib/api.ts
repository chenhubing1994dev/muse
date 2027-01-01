import {
  createApiClient as createClient,
  createCompanionRemoteClient as createRemoteCompanionClient,
  resolveDesktopConnection as resolveConnection,
} from "../../api.js";

function safeParseSseJson(raw: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export type AgentStatus = "online" | "busy" | "offline" | "disabled";

export interface AgentEffectiveness {
  completed?: number;
  succeeded?: number;
  reviewed?: number;
  review_approved?: number;
  success_rate?: number | null;
  review_pass_rate?: number | null;
}

export interface AgentRecord {
  agent_id: string;
  display_name?: string | null;
  title?: string | null;
  reports_to?: string | null;
  role?: string | null;
  source?: string | null;
  status: AgentStatus;
  capabilities?: string[];
  last_seen_at?: string | null;
  effectiveness?: AgentEffectiveness | null;
}

export interface MuseEvent {
  category?: string;
  event?: string;
  id?: string | number;
  created_at?: string | number | null;
  timestamp?: string | number | null;
  time?: string | number | null;
  summary?: string | null;
  message?: string | null;
  event_type?: string | null;
  kind?: string | null;
  source?: string | null;
  entity_id?: string | null;
  task_id?: string | null;
}

export interface ApiConnection {
  baseUrl: string;
  token: string;
}

export interface CompanionPairing {
  request_id: string;
  device_name: string;
  device_fingerprint: string;
  created_at: number;
  expires_at: number;
  status: "pending" | "approved";
  approved_at: number | null;
}
export interface CompanionDevice {
  device_id: string;
  device_name: string;
  device_fingerprint: string;
  permissions: string[];
  created_at: number;
  revoked_at: number | null;
  revoked_by: string | null;
  status: "active" | "revoked";
}
export interface CompanionAuditEvent {
  event_id: string;
  device_id: string | null;
  event_type: string;
  actor: string;
  details: Record<string, unknown>;
  created_at: number;
}
export interface CompanionPairingChallenge {
  challenge_id: string;
  code: string;
  expires_at: number;
}

export interface HealthResponse {
  api_version: number;
  agent_registry_configured?: boolean;
}

export interface AgentOrgChartNode {
  agent_id: string;
  title: string;
  role: string;
  display_name: string;
  status: string;
  enabled: boolean;
  reports_to: string | null;
  capabilities: string[];
}

export interface AgentOrgChartResponse {
  nodes: AgentOrgChartNode[];
  edges: Array<{ manager_id: string; report_id: string }>;
  total: number;
  truncated: boolean;
  unresolved_parent_count: number;
}

export interface AgentsResponse {
  api_version: number;
  registry_configured?: boolean;
  count?: number;
  agents: AgentRecord[];
  org_chart?: AgentOrgChartResponse;
}

export interface QueueTask {
  id: string;
  title: string;
  status: string;
  updated_at: string;
  lease_owner?: string | null;
  lease_expires_at?: string | null;
  attempts: number;
  depends_on?: string[];
}

export interface ContextualInquiryReviewSummary {
  task_id: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface ContextualInquiryReviewFinding {
  finding_id: string;
  statement: string;
  observation_refs: string[];
  hypothesis_refs: string[];
  assessment: "support_candidate" | "counter_candidate" | "unresolved";
  rationale: string;
}

export interface ContextualInquiryReviewResult {
  schema_version: 1;
  inquiry_id: string;
  summary: string;
  findings: ContextualInquiryReviewFinding[];
  unknowns: string[];
}

export interface QueueSnapshot {
  counts: {
    queued: number;
    running: number;
    waiting_approval: number;
    succeeded: number;
    failed: number;
    cancelled: number;
  };
  active: QueueTask[];
  active_truncated: boolean;
}
export interface WorkerRecord {
  worker_id: string;
  state: "active" | "stopped";
  heartbeat_at: string;
  stale: boolean;
}

export interface WorkflowRunRecord {
  ticket_id: string;
  title: string;
  workflow_id: string;
  profile_name: string;
  profile_version: number;
  status: string;
  stage: string;
  attempt: number;
  step_id?: string | null;
  next_action?: string | null;
}

export interface OverviewResponse {
  api_version: number;
  recent_events?: MuseEvent[];
  queue?: QueueSnapshot;
  workers?: WorkerRecord[];
  workflow_runs?: WorkflowRunRecord[];
}

export interface FeedbackRecord {
  category: string;
  tag: string;
  severity: number;
  created_at: string;
}
export interface ImprovementProposal {
  id: string;
  title: string;
  status: string;
  priority: number;
  created_at: string;
  updated_at: string;
}
export interface ImprovementDetail extends ImprovementProposal {
  problem: string;
  hypothesis: string;
  confidence: number | null;
  impact: string;
  evidence: Record<string, string | number | boolean | null>;
  acceptance_criteria: string[];
  rollback_plan: string;
  sources: Array<{ id: string; title: string; url: string; license_status: string; security_status: string; created_at: string }>;
  events: Array<{ from_status: string | null; to_status: string; actor: string; created_at: string }>;
  approval_required: true;
}
export interface RadarTrend {
  direction: "improving" | "worsening" | "stable" | "insufficient_data";
  current_total: number;
  previous_total: number | null;
  delta: number | null;
  lookback_hours: number;
}
export interface SelfImprovementStatus {
  status: string;
  proposal_counts: Record<string, number>;
  pending_research: number;
  pending_human_review: number;
  approved_waiting_execution: number;
  next_action: string;
  cycle_state: string;
  cycle_resumable: boolean;
  cycle_updated_at: string | null;
  topic_checkpoint_saved: boolean;
  approval_required: boolean;
  automatic_code_changes: boolean;
}

export interface InspirationRecord {
  id: string; title: string; content: string; created_at: string; updated_at: string;
  status: string; allow_external_research: boolean;
  tags?: string[]; research_domains?: string[]; source?: string;
  evolution_stage?: string; blueprint_path?: string;
  research_report_path?: string; improvement_proposal_ids?: string[];
}
export interface InspirationEvolutionResult {
  status: string;
  inspiration_id: string;
  inspiration_title: string;
  allow_external_research: boolean;
  external_network_called: boolean;
  evolution_cycle_id: string;
  research_report_path: string | null;
  synthesis_status: string | null;
  evidence_coverage_score: number;
  improvement_proposals: Array<{ proposal_id: string; title: string; status: string; dossier_path: string }>;
  improvement_proposal_ids: string[];
  approval_required: true;
  automatic_code_changes: false;
  blueprint_path: string;
  blueprint_title: string;
  queued_video_jobs: PipelineJob[];
}
export interface ArtifactRecord {
  id: string; name: string; kind: string; size_bytes: number; modified_at: string;
  download_path: string;
}
export interface ProductQualityGate {
  status: "passed" | "failed" | "blocked" | "unknown";
  status_semantics?: string;
  technical_qa_status?: "passed" | "failed" | "blocked" | "unknown";
  publication_status?: string;
  publication_blocking_reason?: string | null;
  ready_to_publish?: boolean;
  review_warning_count: number;
  review_warning_codes: string[];
  warning_review_required: boolean;
}
export interface ProductStoryboardMatch {
  scene_id: string; source_file: string;
  scene_start_seconds: number; scene_end_seconds: number;
  overlap_start_seconds: number; overlap_end_seconds: number; overlap_seconds: number;
}
export interface ProductQualityWarning {
  code: string; message?: string; start_seconds?: number; duration_seconds?: number;
  review_threshold_seconds?: number; value?: number; unit?: string;
  mapping_status?: "mapped" | "outside_storyboard" | "not_time_based";
  storyboard_matches?: ProductStoryboardMatch[];
}
export interface ProductSceneTimeline {
  scene_id: string; source_asset: string; camera_move?: "push_in" | "drift_left" | "pull_out" | "rise" | "drift_right";
  timeline_start_seconds?: number; timeline_end_seconds?: number; duration_seconds?: number;
  transition_in_seconds?: number; transition_out_seconds?: number;
}
export interface ProductMotionMetadata {
  profile: string;
  renderer: string;
  remotion_version?: string;
  composition_id?: string;
  transition?: string;
  transition_seconds?: number;
  scene_transition_seconds?: number;
  scene_count?: number;
  intro_seconds?: number;
  outro_seconds?: number;
  audio_mode?: "music" | "narration";
}
export interface SubtitleReviewSegment {
  index: number; start_seconds: number; end_seconds: number; asr_text: string;
  review_status: string; corrected_text: string | null;
}
export interface SubtitleReviewDocument {
  schema_version: number; review_status: string; human_approved: boolean;
  reference_script: string; raw_asr_transcript: string;
  segments: SubtitleReviewSegment[]; subtitle_cue_count: number;
}
export interface VideoVisualQualityFrame {
  frame_index: number; time_seconds: number; width: number; height: number;
  mean_luma: number; p05_luma: number; median_luma: number; p95_luma: number;
  contrast_stddev: number; sharpness_laplacian_variance: number; mean_saturation: number;
  shadow_fraction: number; highlight_fraction: number;
}
export interface VideoVisualQualitySignal {
  code: string; time_seconds?: number; severity?: string; metric?: number; note?: string;
}
export interface VideoVisualQualityReport {
  schema_version: number; status: "observed" | "unavailable"; method: string;
  semantic_recognition: false; source_name?: string; reason?: string; note?: string;
  duration_seconds?: number; source_fps?: number; source_frame_count?: number; sampled_frame_count?: number;
  frames?: VideoVisualQualityFrame[]; signals?: VideoVisualQualitySignal[]; review_required?: boolean;
  temporal?: { pair_count: number; max_mean_luma_delta: number; median_flow_pixels: number; p90_residual_flow_pixels: number; interpretation: string } | null;
}
export interface ProductNarrationMetadata {
  engine: string;
  model_repo?: string;
  model_revision?: string;
  license: string;
  non_commercial: boolean;
  audio_sha256: string;
  reference_source_count?: number;
}
export interface ProductNoiseFloor {
  status: "measured" | "unmeasurable" | "unavailable" | "not_applicable";
  value_dbfs?: number | null; detail?: string; measurement_scope?: string;
  window_count?: number; measured_duration_seconds?: number | null;
}
export interface ProductRecord {
  id: string; initiative_id: string; creator_initiative_id?: string | null; creator_feedback_enabled?: boolean; version_id: string; name: string;
  kind: string; status: string; version: string; size_bytes: number;
  modified_at: string; download_path: string; preview_path: string; video_path?: string;
  video_bytes?: number; video_metrics?: Record<string, string | number>; video_mp4_sha256?: string; video_package_sha256?: string;
  quality_gate?: ProductQualityGate; quality_warnings?: ProductQualityWarning[]; noise_floor?: ProductNoiseFloor; motion?: ProductMotionMetadata;
  scene_timeline?: ProductSceneTimeline[];
  narration?: ProductNarrationMetadata;
  subtitle_review?: { status: "approved" | "pending_human_review" | "unavailable" | "ambiguous"; human_approved: boolean; review_available?: boolean; approved_by?: string; revision_version_id?: string };
  human_review?: {
    status: string;
    approved: boolean;
    real_human_approved: boolean;
    test_fixture?: boolean;
    passphrase_verified?: boolean;
    hmac_present?: boolean;
    passphrase_fingerprint_valid?: boolean;
    hash_binding_valid?: boolean;
    publish_requires_passphrase_reverify?: boolean;
    http_approve_enabled?: boolean;
    cli_approve_command?: string;
    cli_verify_command?: string;
    decision?: string | null;
    reviewer?: string | null;
    reviewed_at?: string | null;
    notes?: string;
    review_package_ready?: boolean;
    review_package_path?: string;
  };
}
export interface InitiativeTimelineEvent {  id: string;
  event_type: "created" | "status_changed" | "feedback_recorded" | "product_built" | "product_failed" | "knowledge_linked";
  from_status: string | null;
  to_status: string | null;
  actor: string;
  source: string;
  created_at: string;
  details: Record<string, unknown>;
}
export interface InitiativeTimeline {
  initiative: {
    id: string; title: string; kind: string; status: string;
    created_at: string; updated_at: string;
  };
  events: InitiativeTimelineEvent[];
  history_complete: boolean;
}
export interface KnowledgeNodeNeighbor {
  id: string;
  node_type: string;
  title: string;
  status: string;
  direction: "outgoing" | "incoming";
  edge_type: string;
}
export interface KnowledgeNodeRecord {
  id: string; node_type: string; title: string; summary: string; status: string;
  provenance: string[]; created_at: string; updated_at: string;
  metadata: Record<string, string | number | boolean | null>;
}
export interface KnowledgeNodeDetailResponse {
  api_version: number;
  node: KnowledgeNodeRecord;
  neighbors?: KnowledgeNodeNeighbor[];
  evidence_summary?: { total: number; by_direction: Record<string, number>; reviewed_count: number };
}
export interface ClaimDossierEvidence {
  id: number;
  direction: string;
  evidence_type: string;
  quality: string;
  independence: string;
  source_node_id: string;
  source_title: string;
  source_ref: string | null;
  reviews: Array<{ verdict: string; reviewer_id: string; rationale: string; reviewed_at: string }>;
}
export interface ClaimDossier {
  claim_id: string;
  title: string;
  original_claim: string;
  original_source: string | null;
  claim_status: string;
  epistemic_status: string;
  evidence: ClaimDossierEvidence[];
  evidence_counts: Record<string, number>;
  evidence_coverage: { coverage_state: string; review_coverage_state: string; reviewed_evidence_count: number; unreviewed_evidence_count: number; evidence_conflict_state: string; retrieval_direction_is_not_evidence_verdict: boolean };
  confidence: { level: string; reviewer_id: string | null; basis: string; automatic_scoring: false };
  confidence_history: Array<{ sequence: number; created_at: string; reviewer_id: string; verdict: string; rationale: string; confidence_level: string; confidence_basis: string }>;
  retrieval_direction_is_not_evidence_verdict: true;
}
export interface KnowledgeGraphNode {
  id: string;
  node_type: "source" | "idea" | "experiment" | "claim" | "decision" | "failure";
  title: string;
  summary: string;
  status: string;
  updated_at: string;
  degree: number;
  epistemic_status: string;
  review_state: string;
  origin: string;
}export interface KnowledgeGraphEdge {
  id: string;
  source_id: string;
  target_id: string;
  edge_type: string;
}
export interface KnowledgeGraphResponse {
  api_version: number;
  configured: boolean;
  totals: {
    active_nodes: number;
    active_edges: number;
    by_type: Record<string, number>;
    by_status: Record<string, number>;
    by_edge_type: Record<string, number>;
    claim_evidence_total: number;
  };
  governance: {
    active_nodes: number;
    active_edges: number;
    lint_scope_isolated_nodes: number;
    claims_without_evidence: number;
    evidence_items_unreviewed: number;
    source_relationships: number;
    pending_source_identity_candidates: number;
    advanced_claims: number;
  } | null;
  nodes: KnowledgeGraphNode[];
  edges: KnowledgeGraphEdge[];
}
export interface PrometheusPrinciple {
  principle_key: string;
  title: string;
  description: string;
  practice: string;
  confidence: number;
  experience_count: number;
  experiment_count: number;
}
export interface ResourceGovernorSnapshot {
  recommended_workers: number;
  maximum_workers: number;
  cpu_cap: number;
  memory_cap: number;
  status: string;
  logical_cpu_count: number | null;
  available_memory_bytes: number | null;
  total_memory_bytes: number | null;
  gpu_available_memory_bytes: number | null;
  reasons: string[];
}
export interface CapabilityMatrixItem {
  id: string;
  title: string;
  pillar: string;
  status: "implemented" | "partial" | "backend_only" | "vision";
  status_label: string;
  summary: string;
  evidence: string;
  entry: string;
  boundary: string;
}
export interface PrometheusCoreResponse {
  api_version: number;
  mission: string;
  stages: {
    ignition: { label: string; inspirations_count: number; initiatives_count: number; reminders_count: number };
    discovery: { label: string; knowledge_nodes_total: number; nodes_by_type: Record<string, number>; claim_evidence_count: number; research_evidence_count: number; research_sites_count: number };
    synthesis: { label: string; knowledge_edges_total: number; edges_by_type: Record<string, number>; philosophy_principles_count: number; philosophy_experiences_count: number; philosophy_links_count: number; philosophy_proposals_count: number };
    creation: { label: string; products_count: number; artifacts_count: number; orchestration_runs_count: number; agent_runs_count: number; video_attempts_total: number; video_attempts_succeeded: number };
    transmission: { label: string; user_track_memories_count: number; agent_track_memories_count: number; progress_events_count: number; watchdog_checks_count: number; capabilities_count: number; improvement_proposals_count: number };
  };
  principles: PrometheusPrinciple[];
  resource_governor: ResourceGovernorSnapshot;
  capability_matrix: CapabilityMatrixItem[];
  memory_privacy_guard: { user_track_text_exposed: boolean; auto_writeback_enabled: boolean };
}
export interface SpecialistProfileItem {
  specialist_id: string;
  role: string;
  domains: string[];
  keywords: string[];
  capabilities: string[];
  description: string;
  trust_tier: string;
  live_adapter_connected: boolean;
  layer: "specialist_template_metadata";
  historical_runs: { runs_total: number; runs_succeeded: number; runs_failed: number };
}
export interface RolePolicyItem {
  role: string;
  allowed_capabilities: string[];
  trust_tier: string;
  description: string;
  updated_at: string;
}
export interface GalaxyResponse {
  api_version: number;
  commander: {
    id: string;
    title: string;
    sole_authority: boolean;
    competing_schedulers: number;
    max_workers_cap: number;
    queue_counts: QueueSnapshot["counts"];
  };
  registry_configured: boolean;
  live_agents: Array<AgentRecord & { layer?: string }>;
  role_policies: RolePolicyItem[];
  specialist_profiles: SpecialistProfileItem[];
  orchestration_summary: {
    total_runs: number;
    by_status: Record<string, number>;
    recent_runs: Array<{ run_id: string; status: string; created_at: string; updated_at: string; agent_count: number; roles: string[] }>;
  };
  capabilities: Array<{ capability_id: string; domain: string; name: string; description: string; capabilities: string[]; requirements: string[]; trust: string; license: string; status: string; version?: string | null }>;
  resource_governor: ResourceGovernorSnapshot;
}
export interface RoutePreviewCandidate {
  specialist_id: string;
  role: string;
  description: string;
  score: number;
  matched_domains: string[];
  matched_keywords: string[];
  trust_tier: string;
  live_adapter_connected: boolean;
  layer: string;
}
export interface RoutePreviewResponse {
  api_version: number;
  goal: string;
  readonly_preview: true;
  dispatched: false;
  live_ready_count: number;
  selected: RoutePreviewCandidate[];
  considered: RoutePreviewCandidate[];
}
export interface BaguaTrigramItem {
  bits_bottom_to_top: string;
  name: string;
  symbol: string;
  nature: string;
  direction: string;
  element: string;
  system_lens: string;
  inquiry_prompt: string;
}
export interface StarMansionItem {
  index: string;
  name: string;
  full_name: string;
  quadrant: "azure_dragon" | "black_tortoise" | "white_tiger" | "vermilion_bird";
  element: string;
  theme: string;
  inquiry: string;
}
export interface CelestialCatalogResponse {
  api_version: number;
  epistemic_status: string;
  is_evidence: false;
  is_prediction: false;
  calendar_reference: {
    local_iso: string;
    year_ganzhi_civil: string;
    day_ganzhi: string;
    hour_branch: string;
    hour_ganzhi: string;
    basis_note: string;
    reference_sources: string[];
  };
  bagua_trigrams: BaguaTrigramItem[];
  star_mansion_quadrants: Record<string, { name: string; season: string; color_token: string }>;
  star_mansions: StarMansionItem[];
  symbolic_lenses: Array<{ id: string; name: string; tradition: string; lens: string; questions: string[] }>;
  core_traditions: Array<{ id: string; name: string; knowledge_scope: string; interpretive_layers: string[]; school_variance_warning: string }>;
  optional_engines: Record<string, { label: string; status: string; reason: string }>;
}
export interface HexagramStructure {
  bits_bottom_to_top: string;
  king_wen_number: number;
  king_wen_name: string;
  unicode_symbol: string;
  lower_trigram: { bits_bottom_to_top: string; name: string };
  upper_trigram: { bits_bottom_to_top: string; name: string };
}
export interface YijingInquiryResponse {
  api_version: number;
  mode: "seeded_cast" | "manual_lines" | "trigram_pair";
  reading: {
    calculation_method: string;
    input_origin: string;
    line_order: string;
    lines: Array<{ position: number; value: number; label: string; yin_yang: "yin" | "yang"; changing: boolean; relating_yin_yang: "yin" | "yang" }>;
    line_values: number[];
    moving_lines: number[];
    primary: HexagramStructure;
    relating: HexagramStructure;
    structural_relations: { nuclear: HexagramStructure; opposite: HexagramStructure; inverse: HexagramStructure };
    king_wen_number: number;
    king_wen_name: string;
    unicode_symbol: string;
    epistemic_status: string;
    is_physical_cast: boolean;
    is_evidence: boolean;
    is_prediction: boolean;
    source_refs: string[];
    seed?: string;
    seed_sha256?: string;
  };
  cross_system: {
    goal: string;
    framework_ids: string[];
    comparison_axes: Array<{ axis_id: string; label: string; perspectives: Record<string, string> }>;
    shared_inquiry_questions: string[];
    divergence_prompts: string[];
    synthesis_candidates: Array<{ id: string; hypothesis: string; test_question: string; falsification_rule: string; alternative_explanations: string[]; uncertainty: string; epistemic_status: string }>;
  } | null;
  lens_seeds: Array<{ id: string; name: string; application_question?: string; hypothesis_seed?: string; falsification_rule?: string; validation_plan?: string }> | null;
  epistemic_status: string;
  is_evidence: false;
  is_prediction: false;
  automatic_memory_write: false;
  automatic_task_approval: false;
  notice: string;
}
export interface VideoJobRecord {
  id: string; status: string;
  worker_available?: boolean; worker_mode?: string; execution_ticket_id?: string | null;
  error?: string; product?: { initiative_id: string; version_id: string; title?: string; kind: string };
}
export interface VideoApprovalRequest {
  id: string; title: string; status: string; created_at?: string; updated_at?: string;
  opportunity_id?: string | null; initiative_id?: string | null; attempt_id?: string | null;
  approval_scope?: string | null; approved_by?: string | null;
  execution_ticket_id?: string | null; execution_status?: string | null; can_approve: boolean;
}
export interface VideoAttemptMetrics {
  total: number; succeeded: number; failed: number;
  queued: number; running: number; leased: number; pending: number; terminal: number;
  success_rate: number | null; success_rate_numerator: number; success_rate_denominator: number;
  scope: string;
}
export interface VideoAttemptSummary {
  api_version: number; metrics: VideoAttemptMetrics;
  attempts: Array<{ attempt_id: string; mode: string; status: string; created_at: string; started_at: string | null; finished_at: string | null; initiative_id: string | null; evolution_cycle_id: string | null; product_id: string | null; version_id: string | null; failure_code: string | null; error_type: string | null }>;
  attempts_truncated?: boolean;
}
export interface VideoRecipeTrace {
  read_only: true;
  attempt: { attempt_id: string; status: string; mode: string; approval_task_id: string | null; failure_code: string | null };
  candidate: { candidate_id: string | null; recipe_sha256: string | null; creator_brief_sha256: string | null; brief_fingerprint_matches_attempt: boolean; mapping_status: string | null };
  approval: { ticket_id: string | null; status: string; human_decision_verified: boolean; decision_actor: string | null; brief_matches_creator_brief?: boolean; attempt_matches_ticket?: boolean };
  product: { status: string; product_id?: string; version_id?: string; manifest_sha256?: string; manifest_matches_attempt?: boolean; recipe_matches_attempt?: boolean; mp4_sha256?: string; package_sha256?: string; quality_gate?: Record<string, unknown> };
  release_review: { status: string; can_publish: false; editorial_and_fact_review?: string; visual_and_model_rights_review?: string; privacy_and_person_release_review?: string; account_authorization?: string; official_publish_api?: string; quality_report_matches_package?: boolean; quality_report_sha256?: string | null; overall_status?: string; blocking_items?: string[]; checks?: Record<string, { status: string; evidence?: string; contact_sheet?: { status: string; evidence?: string | null; sha256?: string | null; human_review_required?: boolean }; [key: string]: unknown }> };
  chain_consistent: boolean; execution: string; publishing: "not_performed";
}
export interface VideoEngineStatus {
  ffmpeg_available: boolean; ffprobe_available: boolean; ffmpeg_version: string | null;
  hardware_encoders: string[];
  comfyui: { status: string; reason?: string };
  velorn: { status: string; reason?: string };
  commander_planner?: { status: string; reason?: string; model_count?: number; model?: string };
}

export interface GpuResourceStatus {
  api_version: number;
  status: "reserved" | "idle" | "unknown";
  lease: { owner_kind: string; expires_in_seconds: number; heartbeat_age_seconds: number } | null;
  model_supervisor: {
    status: string; action: string; heartbeat_age_seconds: number | null;
    restore_pending: boolean; managed_child: boolean;
  };
  comfyui_memory_release: {
    status: string; updated_age_seconds: number | null;
    vram_free_bytes?: number; vram_total_bytes?: number; vram_free_ratio?: number;
    queue_running?: number; queue_pending?: number;
  };
  policy: string;
}

export interface DaemonStatus {
  state: string;
  running: boolean;
  heartbeat_age_seconds: number | null;
  stale: boolean;
  last_error: string | null;
  started_at: string | null;
  owner_id: string | null;
  managed_pid: number | null;
  control_log: string;
}

// ── Muse 视频创作工作室 ──
export interface StylePreset {
  id: "hk-retro" | "pixel" | "cosmic" | "mix";
  label: string;
  sub_label: string;
  palette: string[];
  description: string;
  vfx: string;
  camera_moves: string[];
}
export interface NarrationStyleOption {
  id: "yujie_canto" | "cute_canto" | "news_canto" | "none";
  label: string;
  voice_style: string;
}
export interface StudioStylesResponse {
  api_version: number;
  styles: StylePreset[];
  narration_styles: NarrationStyleOption[];
  capabilities: Record<string, string>;
}
export interface NarrationSegment {
  index: number;
  text: string;
  estimated_duration_seconds: number;
}
export interface StudioJob {
  id: string;
  title: string;
  style: string;
  narration_style: string;
  status: string;
  progress: number;
  stage: string;
  result: Record<string, unknown>;
  error: string;
  created_at: string;
  updated_at: string;
}
export interface MediaAssetResult {
  url: string;
  title: string;
  license: string;
  source_ref: string;
}
export interface StudioRenderRequest {
  topic: string;
  research_text?: string;
  inspiration?: string;
  style?: "hk-retro" | "pixel" | "cosmic" | "mix";
  narration_style?: "yujie_canto" | "cute_canto" | "news_canto" | "none";
  query?: string;
  aspect_ratio?: "9:16" | "16:9" | "1:1";
  fps?: number;
  duration_seconds?: 15 | 30 | 45 | 60;
}

export interface PipelineRecipe {
  id: string;
  label: string;
  available: boolean;
  script?: string;
  output?: string;
  description?: string;
  reason?: string;
}
export interface PipelineJob {
  job_id: string;
  recipe_id: string;
  recipe_label: string;
  title: string;
  status: "queued" | "running" | "succeeded" | "failed";
  created_at: string;
  updated_at: string;
  output_dir: string;
  exists_before_run: boolean;
  progress: string;
  error: string | null;
  result: Record<string, unknown> | null;
}


export type InitiativeContentProfile = Partial<Record<"topic" | "hook_style" | "narrative_structure" | "editing_pace" | "visual_style" | "voice_language" | "cta_style" | "format", string>>;
export interface InitiativePerformanceSnapshot {
  id: string;
  initiative_id: string;
  platform: string;
  source: "official_analytics" | "manual_entry";
  currency: string;
  captured_at: string;
  published_at: string | null;
  views: number;
  likes: number;
  comments: number;
  saves: number;
  shares: number;
  cta_clicks: number;
  qualified_leads: number;
  orders: number;
  reported_revenue_minor: number;
  settled_revenue_minor: number;
  production_cost_minor: number;
  three_second_retention_pct: number | null;
  completion_rate_pct: number | null;
  avg_watch_seconds: number | null;
  content_profile: InitiativeContentProfile;
}
export interface InitiativePerformanceSummary {
  currency: string;
  views: number;
  likes: number;
  comments: number;
  saves: number;
  shares: number;
  cta_clicks: number;
  qualified_leads: number;
  orders: number;
  reported_revenue_minor: number;
  settled_revenue_minor: number;
  production_cost_minor: number;
}
export interface InitiativePerformanceRankedItem {
  source_reference: string;
  views: number;
  rates: Record<string, number | null>;
  content_profile: InitiativeContentProfile;
}
export interface InitiativePerformanceCohort {
  platform: string;
  source: string;
  currency: string;
  sample_count: number;
  min_sample_count: number;
  total_views: number;
  min_views: number;
  status: "ready_for_review" | "insufficient_sample";
  rates: Record<string, number | null>;
  item_comparisons: Record<string, {
    status: "descriptive_comparison" | "insufficient_item_samples";
    eligible_item_count: number;
    top: InitiativePerformanceRankedItem[];
    bottom: InitiativePerformanceRankedItem[];
  }>;
  item_comparison_min_views: number;
  comparison_note: string;
  counts: Record<string, number>;
  revenue_minor: { reported: number; settled: number; production_cost: number };
  warnings: string[];
  interpretation: string;
}
export interface InitiativePerformanceAnalysis {
  status: "ready" | "insufficient_data";
  cohorts: InitiativePerformanceCohort[];
  unidentified_snapshots_excluded: number;
  deduplication: string;
}
export interface InitiativePerformanceInput {
  idempotency_key: string;
  platform: "youtube" | "tiktok" | "douyin" | "instagram" | "facebook" | "bilibili" | "other";
  source: "manual_entry" | "official_analytics";
  currency?: string;
  published_at?: string;
  source_reference?: string;
  notes?: string;
  metrics: Record<string, number>;
  content_profile?: InitiativeContentProfile;
}
export interface MemPalaceStatusResponse {
  api_version: number;
  config_state: string;
  enabled: boolean;
  connection_state: string;
  palace_directory_present: boolean;
  vector_index_present: boolean;
  index_freshness: string;
  embedding_model: string;
  embedding_device: string;
  memory_store_state: string;
  projection_outbox: { initialized: boolean; status: string; total: number; pending: number; failed: number; delivered: number; oldest_pending_at: string | null; latest_delivered_at: string | null; latest_created_at: string | null; content_included: false };
  remote_process_started: false;
  private_content_exposed: false;
}

export interface SystemDashboardResponse {
  api_version: 1;
  workspace: { name: string; status: string };
  files: { status: string; count: number; items: Array<{ path: string; size_bytes: number; modified_at: string }>; truncated: boolean; content_included: false };
  spaces: { status: string; count: number; items: unknown[]; note: string };
  runner: {
    status: string; captured_at: string | null; age_seconds: number | null;
    runner_status: string; connected: boolean;
    project_count: number | null; skill_count: number | null; invalid_skill_count: number | null;
    active_job_count: number | null; running_job_count: number | null; queued_job_count: number | null; concurrency_limit: number | null;
    active_jobs: Array<{ kind: string; status: string; elapsed_secs: number | null; project: string }>;
    skill_sources: Array<{ name: string; count: number; invalid_count: number }>;
    projects: Array<{ name: string; connected: boolean }>;
    skills: Array<{ name: string }>;
    mcp_servers: string[]; plugins: string[];
  };
  projects: Array<{ name: string; connected: boolean }>;
  skills: Array<{ name: string }>;
  local_capabilities: {
    status: string; count: number;
    items: Array<{ capability_id: string; domain?: string; name?: string; description?: string; status?: string; trust?: string }>;
  };
  scheduled_tasks: {
    status: string; note: string;
    items: Array<{ name: string; state: string; next_run_time: string | null }>;
  };
  integrations: Array<{ id: string; label: string; status: string; detail: string }>;
  generated_at: string;
  read_only: true;
}



export interface VisualReviewRecord {
  schema_version: number;
  record_id: string;
  category: "visual_content";
  decision: "approved" | "changes_requested" | "rejected";
  reviewer: { label: string; role: string; identity_assurance: "self_asserted_local_session" };
  reviewed_at: string;
  subject: { initiative_id: string; version_id: string; video_sha256: string; artifact_sha256: Record<string, string>; release_manifest_sha256?: string };
  checklist: Record<string, boolean>;
  evidence_refs: string[];
  rationale: string;
  review_sha256: string;
  evidence_status?: string;
  findings?: VisualReviewFinding[];
}
export interface VisualReviewFinding {
  timecode_ms: number;
  shot_id: string;
  severity: "blocker" | "major" | "minor";
  category: "framing" | "continuity" | "visual_artifact" | "subtitle" | "audio" | "other";
  description: string;
  expected_fix: string;
}
export interface VisualRevisionBrief {
  brief_id: string; source_review_id: string; source_review_sha256: string;
  source_version: string; source_video_sha256: string; created_at: string; status: "open";
  tasks: Array<VisualReviewFinding & { task_id: string; status: "open" }>;
  evidence_status?: string;
}
export interface VisualReviewPayload {
  decision: "approved" | "changes_requested" | "rejected";
  reviewer: string;
  reviewer_role: string;
  rationale: string;
  checklist: Record<string, boolean>;
  confirmation: "RECORD-VISUAL-REVIEW";
  findings?: VisualReviewFinding[];
}

export interface FusionCapability {
  id: string; domain: string; name: string; description: string; confidence: number;
  signals: string[]; execution_state: "not_executed";
}
export interface FusionRecord {
  fusion_id: string; status: string;
  source: { kind: "url" | "archive"; label: string; sha256: string };
  analysis: {
    file_count: number; languages: Record<string, number>; manifests: string[];
    license_file_present: boolean; license_status: string; capabilities: FusionCapability[];
    integration_edges: Array<{ from: string; to: string; relationship: string; activation: string }>;
    matched_existing_capabilities: Array<{ candidate_id: string; capability_id: string; name: string; status: string; relationship: string }>;
  };
  safety: { external_code_executed: false; dependencies_installed: false; activation: string };
  registered_capability_ids?: string[]; activation?: string; approved_by?: string; duplicate?: boolean;
}
export interface CommanderApproval {
  task_id: string;
  title: string;
  created_at: string;
  risk?: string | null;
  risk_reasons?: string[];
  plan_id?: string | null;
  goal?: string | null;
}
export interface RustSkillReport {
  ok: boolean;
  available: boolean;
  backend: string;
  version?: string;
  skills?: Array<{ id: string; version: string; status: string; resource_class?: string; cost_tier?: string; blocked_reason?: string | null }>;
  error?: string;
}
export interface AutoresearchExperimentItem {
  experiment_id: string;
  title: string;
  objective_metric: string;
  direction: string;
  baseline_sha256: string;
  candidate_sha256: string;
  decision: string | null;
  proposal_id: string | null;
  promotion_status?: string | null;
}
export interface PendingSignedReviewItem {
  task_id: string;
  title: string;
  kind?: string | null;
  store: string;
  requested_at?: string | null;
}
export interface VideoGenerationTelemetry {
  probed_at?: string;
  comfyui: {
    online: boolean;
    api_health?: string;
    probed_at?: string;
    model_status?: string;
    active_queue_running?: number;
    active_queue_pending?: number;
    ready_for_diffusion?: boolean;
    gpu_device?: string | null;
    vram_total_bytes?: number | null;
    vram_used_bytes?: number | null;
    vram_free_bytes?: number | null;
    blocker_code?: string | null;
    actionable_hint?: string | null;
    error?: string | null;
  };
  gpu?: {
    gpu_model?: string | null;
    vram_total_gib?: number | null;
    vram_used_gib?: number | null;
    vram_free_gib?: number | null;
    vram_source?: string;
    current_tier?: string;
    recommended_tier?: string;
    recommended_tier_hardware_verified?: boolean;
  };
  wan21_tiers: Record<string, {
    tier: string;
    label?: string;
    target_frames: number;
    vae_node: string;
    estimated_vram_gib: number;
    observed_vram_free_gib: number | null;
    hardware_verified_on_host: boolean;
    verification_status?: string;
    admitted: boolean;
    reason?: string | null;
  }>;
  video_runs: Array<{
    video_id?: string;
    plan_id: string;
    topic?: string | null;
    platform?: string | null;
    created_at?: string | null;
    version_count?: number;
    duration_seconds?: number | null;
    scene_count?: number | null;
    width?: number | null;
    height?: number | null;
    fps?: number | null;
    shot_source_requested?: string | null;
    scene_sources?: Array<{ scene_id: string; actual_source: string }>;
    shots?: Array<{
      scene_id: string;
      scene_name: string;
      shot_source: string;
      prompt: string;
      actual_frames: number;
      resolution?: string | null;
      generation_time_seconds?: number | null;
      vram_peak_gib?: number | null;
      qa_passed?: boolean | null;
      clip_sha256?: string | null;
      preview_url?: string | null;
    }>;
    final_mp4_sha256?: string | null;
    qa_passed?: boolean | null;
    qa_warnings?: string[];
    preview_url?: string | null;
    download_url?: string | null;
    rework_versions?: Array<{
      version: number;
      scene_id: string;
      revision_reason: string;
      revision_prompt?: string | null;
      shot_source_used: string;
      wan21_num_frames?: number;
      commander_task_id?: string | null;
      approval_status?: string;
      approved_by?: string | null;
      original_scene_sha256?: string | null;
      new_scene_sha256?: string | null;
      untouched_scenes_preserved?: boolean;
      untouched_scene_count?: number;
      original_final_sha256?: string | null;
      new_final_sha256: string;
      ffprobe_summary?: Record<string, unknown>;
      full_decode_rc: number;
      created_at: string;
      preview_url?: string | null;
      download_url?: string | null;
    }>;
  }>;
}
export interface CommanderStatusResponse {
  api_version: 1;
  status: {
    tasks: Record<string, number>;
    safety: { mode: string; reason: string; kill_switch_file_present?: boolean };
    receipts: { ok: boolean; count?: number };
    unified_queue?: { counts: Record<string, number>; total?: number };
    queue_consistency?: { verdict: string; overlap_count?: number; divergent_count?: number; runtime_count?: number; commander_count?: number };
    rust_skill_core?: RustSkillReport;
    pending_signed_reviews?: { count: number; review_desk_href: string; items: PendingSignedReviewItem[] };
  };
}
export interface CommanderAdapterRow { adapter: string; framework: string; state: string; detail: string; risk: string }

export interface FasconCorePillars {
  dsp_7_kernels: boolean;
  true_soa_telemetry_65536: boolean;
  seq_pipeline_scheduler_4096: boolean;
  bump_arena_dag_validator_256: boolean;
  pqc_crypto_sha3_chacha_mldsa65: boolean;
  sidechain_duck_mix_f64?: boolean;
  frame_luma_diagnostics_u8?: boolean;
  vector_cosine_topk_f32?: boolean;
  kg_bfs_bump_arena_256?: boolean;
  audio_loudness_stats_f64?: boolean;
  visual_laplacian_diff_u8?: boolean;
  memory_rrf_hybrid_rerank_f32?: boolean;
  memory_simhash_dedup_u64?: boolean;
}

export interface FasconSchedulerSummary {
  live_jobs: number;
  capacity: number;
  queued: number;
  running: number;
  done: number;
  failed: number;
}

export interface FasconTelemetrySummary {
  frames: number;
  total_energy: number;
  speech_energy: number;
  speech_count: number;
  cut_count: number;
  peak_motion: number;
}

export interface FasconCoreStatusResponse {
  api_version: number;
  available: boolean;
  engine: string;
  abi_version: number;
  core_lib: string | null;
  numpy: boolean;
  pillars: FasconCorePillars;
  stage_names: Record<string, string>;
  state_names: Record<string, string>;
  scheduler?: FasconSchedulerSummary;
  telemetry?: FasconTelemetrySummary;
  queue_bridge?: { tracked_tasks: number; max_mirrored_jobs: number };
}

export interface FasconDagValidationResponse {
  api_version: number;
  dag: {
    valid: boolean;
    reason: string;
    max_depth: number;
    node_count: number;
    edge_count: number;
  };
}

export interface FasconTelemetryAnalyzeResponse {
  api_version: number;
  loaded: number;
  telemetry: FasconTelemetrySummary;
}

export interface FasconSha3Response {
  api_version: number;
  algorithm: string;
  bytes: number;
  digest_hex: string;
}

export interface FasconMldsaKeygenResponse {
  api_version: number;
  algorithm: string;
  public_key_bytes: number;
  secret_key_bytes: number;
  public_key_b64: string;
  secret_key_b64: string;
}

export interface FasconMldsaSignResponse {
  api_version: number;
  algorithm: string;
  signature_bytes: number;
  signature_b64: string;
  sha3_256: string;
}

export interface FasconMldsaVerifyResponse {
  api_version: number;
  algorithm: string;
  valid: boolean;
}

export interface ApiClient {
  companionPairings(limit?: number): Promise<{ api_version: 1; pairings: CompanionPairing[] }>;
  companionDevices(limit?: number): Promise<{ api_version: 1; devices: CompanionDevice[] }>;
  companionAudit(limit?: number): Promise<{ api_version: 1; events: CompanionAuditEvent[] }>;
  startCompanionPairing(expiresInSeconds?: number): Promise<{ api_version: 1; challenge: CompanionPairingChallenge }>;
  approveCompanionPairing(requestId: string): Promise<{ api_version: 1; pairing: CompanionPairing }>;
  denyCompanionPairing(requestId: string): Promise<{ api_version: 1; denied: boolean }>;
  revokeCompanionDevice(deviceId: string): Promise<{ api_version: 1; revoked: boolean }>;
  health(): Promise<HealthResponse>;
  agents(): Promise<AgentsResponse>;
  overview(): Promise<OverviewResponse>;
  contextualInquiryReviews(limit?: number): Promise<{ api_version: number; count: number; reviews: ContextualInquiryReviewSummary[] }>;
  contextualInquiryReviewResult(taskId: string): Promise<{ api_version: number; task_id: string; review: ContextualInquiryReviewResult }>;
  commanderStatus(): Promise<CommanderStatusResponse>;
  commanderApprovals(): Promise<{ api_version: 1; approvals: CommanderApproval[] }>;
  commanderCapacity(): Promise<{ api_version: 1; capacity: Record<string, unknown> }>;
  commanderAdapters(): Promise<{ api_version: 1; adapters: CommanderAdapterRow[] }>;
  commanderFleet(): Promise<{ api_version: 1; fleet: Array<Record<string, unknown>> }>;
  commanderRustSkills(): Promise<{ api_version: 1; rust_skill_core: RustSkillReport }>;
  commanderAutoresearch(): Promise<{ api_version: 1; experiments: AutoresearchExperimentItem[] }>;
  commanderVideoTelemetry(): Promise<{ api_version: 1; telemetry: VideoGenerationTelemetry }>;
  commanderVideoProduce(payload: {
    topic: string;
    platform?: "douyin" | "xiaohongshu" | "bilibili" | "youtube";
    language?: "zh-HK" | "zh-CN";
    shot_source?: "auto" | "pil" | "comfyui" | "wan21" | "hybrid_hook";
    template_id?: string;
    color_grade?: "obsidian_gold" | "hk_neon_cinema" | "vermilion_ink" | "shanhai_kunlun" | "wuxia_ink_blade" | "xianxia_jade_sword" | "cinema_teal_orange" | "clean_editorial" | "cyber_emerald" | "none";
    allow_studio_guide_fallback?: boolean;
    camera_easing?: "ease_in_out_cubic" | "ease_out_expo" | "linear";
    burn_ass_subtitles?: boolean;
    transition_seconds?: number;
    approved_by?: string;
    async?: boolean;
  }): Promise<VideoProduceResponse>;
  commanderVideoProduceStatus(taskId: string): Promise<{ api_version: 1; task: VideoProduceTaskSnapshot }>;
  subscribeVideoProduceEvents(taskId: string, options?: VideoProduceSubscriptionOptions): VideoProduceSubscriptionHandle;
  commanderVideoMediaBlob(planId: string, options?: { version?: number; scene_id?: string; artifact?: string; download?: boolean }): Promise<Blob>;
  commanderSuperAgentOverview(): Promise<{ api_version: 1; overview: {
    sole_scheduler: string;
    research_wiki: { available: boolean; claims_count: number; knowledge_gaps_count: number; contested_claims_count: number };
    autoresearch: { total_experiments: number; waiting_approval: number; kept_count: number; promoted_count: number };
    philosophy_store: { available: boolean; experiences_count: number };
    video_factory: { comfyui_online: boolean; gpu_model?: string | null; vram_free_gib?: number | null; vram_total_gib?: number | null; recommended_tier?: string; video_runs_count: number; rework_versions_total: number };
    commerce: { attributed_video_count: number; attributed_leads_count: number; settled_net_minor: number; revenue_by_state_minor: Record<string, number> };
    alerts: Array<{ severity: string; code: string; message: string }>;
  } }>;
  commanderSuperAgentDispatch(payload: {
    task_kind: "research_gap_scan" | "commerce_reconcile" | "improvement_audit" | "publish_draft_prep";
    objective: string;
    requested_by: string;
    idempotency_key?: string;
  }): Promise<{ api_version: 1; dispatch: { ok: boolean; deduplicated: boolean; task_id: string; task_kind: string; risk: string; status: string; approval_status: string; sole_scheduler: string } }>;
  commanderSuperAgentRiskTiers(): Promise<{ api_version: 1; risk_tiers: Record<string, { level: string; label: string; auto_executable: boolean; requires_human_approval: boolean }> }>;
  commanderSuperAgentPlan(payload: {
    goal: string;
    requested_by: string;
    goal_kind?: string;
  }): Promise<{ api_version: 1; plan: { planning_only: boolean; executed: boolean; goal: string; goal_kind: string; highest_risk_tier: string; requires_human_approval: boolean; step_count: number; steps: Array<{ step_key: string; title: string; role: string; depends_on: string[]; risk_tier: string; risk_label: string; needs_approval: boolean }> } }>;
  commanderSuperAgentLifecycle(payload: {
    action: "pause" | "resume" | "cancel" | "retry" | "verify_experience";
    task_id: string;
    actor: string;
    reason?: string;
  }): Promise<{ api_version: 1; lifecycle: { ok: boolean; action: string; task_id: string; status: string; sole_scheduler: string } }>;
  commanderVideoRework(payload: { plan_id: string; scene_id: string; revision_reason: string; revision_prompt?: string; shot_source?: "pil" | "comfyui" | "auto"; wan21_num_frames?: number; approved_by: string }): Promise<{ api_version: 1; rework: { ok: boolean; plan_id: string; rework_plan_id?: string; record?: Record<string, unknown> } }>;
  submitAutoresearch(payload: { title: string; hypothesis: string; objective_metric: string; direction?: "minimize" | "maximize"; minimum_improvement?: number; timeout_seconds?: number; baseline_script: string; candidate_script: string }): Promise<{ api_version: 1; submission: { ok: boolean; status: string; experiment_id: string; statuses: Record<string, string> } }>;
  approveAutoresearch(experimentId: string, approvedBy: string): Promise<{ api_version: 1; approval: { ok: boolean; status: string; experiment_id: string; approved_by: string; statuses: Record<string, string> } }>;
  runAutoresearch(experimentId: string, sandboxMode?: "auto" | "strict" | "job_only"): Promise<{ api_version: 1; outcome: { ok: boolean; status: string; experiment_id: string; result?: { decision?: string; proposal_id?: string | null; evaluation?: Record<string, unknown> } | null } }>;
  promoteAutoresearch(experimentId: string, approvedBy: string, baselineTestScript: string, candidateTestScript: string): Promise<{ api_version: 1; promotion: { ok: boolean; experiment_id: string; proposal_id: string; promotion_status: string; review_id: string } }>;
  commanderApprove(taskId: string, approvedBy: string): Promise<{ api_version: 1; task: Record<string, unknown> }>;
  commanderCancel(taskId: string, by: string, reason?: string): Promise<{ api_version: 1; result: Record<string, unknown> }>;
  commanderKill(actor: string, reason: string): Promise<{ api_version: 1; result: Record<string, unknown> }>;
  mempalaceStatus(): Promise<MemPalaceStatusResponse>;
  systemDashboard(): Promise<SystemDashboardResponse>;
  fasconStatus(): Promise<FasconCoreStatusResponse>;
  fasconSchedulerSummary(): Promise<{ api_version: number; scheduler: FasconSchedulerSummary }>;
  fasconTelemetrySummary(): Promise<{ api_version: number; telemetry: FasconTelemetrySummary }>;
  fasconValidateDag(nodeCount: number, edges?: Array<[number, number]>): Promise<FasconDagValidationResponse>;
  fasconAnalyzeTelemetry(payload: {
    rms_energy: number[];
    motion_score: number[];
    pitch_hz?: number[];
    flags?: number[];
    boost_speech_energy?: number | null;
    reset_cut_motion?: number | null;
  }): Promise<FasconTelemetryAnalyzeResponse>;
  fasconSha3(text: string): Promise<FasconSha3Response>;
  fasconMldsaKeygen(): Promise<FasconMldsaKeygenResponse>;
  fasconMldsaSign(payload: { secret_key_b64: string; message: string; context?: string }): Promise<FasconMldsaSignResponse>;
  fasconMldsaVerify(payload: { public_key_b64: string; message: string; signature_b64: string; context?: string }): Promise<FasconMldsaVerifyResponse>;
  fasconVectorTopk(query: number[], matrix: number[][], topK?: number): Promise<{ api_version: number; top_k: number; hits: Array<{ index: number; score: number }> }>;
  fasconKgBfs(nodeCount: number, sourceIdx: number, edges?: Array<[number, number]>): Promise<{ api_version: number; bfs: { node_count: number; source_idx: number; edge_count: number; reachable_count: number; max_hops: number; distances: number[] } }>;
  fasconDuckMix(payload: { voice: number[]; bgm: number[]; sample_rate?: number }): Promise<{ api_version: number; samples: number; peak_abs: number; preview: number[] }>;
  fasconAudioLoudness(samples: number[], targetRmsDbfs?: number, ceiling?: number): Promise<{ api_version: number; loudness: { samples: number; all_rms_dbfs: number; active_rms_dbfs: number; peak_abs: number; peak_dbfs: number; dc_offset: number; active_ratio: number; clip_count: number; recommended_gain: number } }>;
  fasconVisualSharpnessDiff(frameA: number[][], frameB?: number[][] | null, changeThresh?: number): Promise<{ api_version: number; sharpness_laplacian_variance: number; diff: { mean_abs_diff: number; mean_luma_delta: number; changed_fraction: number } | null }>;
  fasconHybridRerank(payload: { vec_scores: number[]; lex_scores: number[]; recency_scores: number[]; ranks?: number[]; top_k?: number }): Promise<{ api_version: number; hits: Array<{ index: number; score: number }> }>;
  fasconSimhashDedup(payload: { texts?: string[]; fingerprints?: number[]; max_hamming?: number }): Promise<{ api_version: number; count: number; max_hamming: number; pairs: Array<{ left: number; right: number; hamming: number }> }>;
  fusionJobs(limit?: number): Promise<{ api_version: 1; jobs: FusionRecord[] }>;
  submitFusion(payload: { source_url?: string; archive_base64?: string; file_name?: string }): Promise<{ api_version: 1; fusion: FusionRecord }>;
  approveFusion(fusionId: string): Promise<{ api_version: 1; fusion: FusionRecord }>;
  rollbackFusion(fusionId: string): Promise<{ api_version: 1; fusion: FusionRecord }>;
  feedback(limit?: number): Promise<{ api_version: number; count: number; feedback: FeedbackRecord[] }>;
  improvements(): Promise<{ api_version: number; count: number; proposals: ImprovementProposal[] }>;
  selfImprovement(): Promise<{ api_version: number } & SelfImprovementStatus>;
  genesisControlCenter(): Promise<GenesisControlCenterSnapshot>;
  inspirations(limit?: number): Promise<{ api_version: number; count: number; inspirations: InspirationRecord[] }>;
  artifacts(limit?: number): Promise<{ api_version: number; count: number; artifacts: ArtifactRecord[] }>;
  products(limit?: number): Promise<{ api_version: number; count: number; products: ProductRecord[] }>;
  initiativeTimeline(initiativeId: string, limit?: number): Promise<{ api_version: number } & InitiativeTimeline>;
  initiativePerformance(initiativeId: string): Promise<{ api_version: number; snapshots: InitiativePerformanceSnapshot[]; summary_by_currency: InitiativePerformanceSummary[]; analysis: InitiativePerformanceAnalysis }>;  recordInitiativePerformance(initiativeId: string, payload: InitiativePerformanceInput): Promise<{ api_version: number; snapshot: InitiativePerformanceSnapshot }>;
  knowledgeNode(nodeId: string): Promise<KnowledgeNodeDetailResponse>;
  knowledgeClaimDossier(claimId: string, evidenceLimit?: number): Promise<{ api_version: number; dossier: ClaimDossier }>;
  knowledgeGraph(options?: { limit?: number; nodeType?: string | null; q?: string }): Promise<KnowledgeGraphResponse>;
  prometheusCore(): Promise<PrometheusCoreResponse>;
  galaxy(): Promise<GalaxyResponse>;
  previewRoute(goal: string): Promise<RoutePreviewResponse>;
  celestialCatalog(): Promise<CelestialCatalogResponse>;
  castYijing(payload: { mode?: "seeded_cast" | "manual_lines" | "trigram_pair"; seed?: string; line_values?: number[]; lower_bits?: string; upper_bits?: string; goal?: string; frameworks?: string[] }): Promise<YijingInquiryResponse>;
  videoAttempts(): Promise<VideoAttemptSummary>;
  videoApprovalRequests(limit?: number): Promise<{ api_version: number; count: number; approval_requests: VideoApprovalRequest[] }>;
  videoRecipeTrace(attemptId: string): Promise<{ api_version: number; trace: VideoRecipeTrace }>;
  videoEngines(): Promise<{ api_version: number } & VideoEngineStatus>;
  gpuResources(): Promise<GpuResourceStatus>;
  daemonStatus(): Promise<DaemonStatus | null>;
  daemonControl(action: "start" | "pause" | "resume" | "stop" | "once"): Promise<{ api_version: number; result: Record<string, unknown> }>;
  pipelineRecipes(): Promise<{ api_version: number; recipes: PipelineRecipe[] } | null>;
  pipelineJobs(limit?: number): Promise<{ api_version: number; jobs: PipelineJob[] } | null>;
  pipelineJob(id: string): Promise<{ api_version: number; job: PipelineJob } | null>;
  studioStyles(): Promise<StudioStylesResponse>;
  studioJobs(limit?: number): Promise<{ api_version: number; jobs: StudioJob[] }>;
  studioJob(id: string): Promise<{ api_version: number; job: StudioJob }>;
  studioSearchMedia(payload: StudioRenderRequest): Promise<{ api_version: number; status: string; assets: MediaAssetResult[]; reason?: string }>;
  studioGenerateScript(payload: StudioRenderRequest): Promise<{ api_version: number; status: string; segments: NarrationSegment[]; reason?: string }>;
  studioPhilosophyInject(payload: StudioRenderRequest): Promise<{ api_version: number; status: string; principles?: unknown[]; note?: string; muse_note?: string; reason?: string }>;
  studioRender(payload: StudioRenderRequest): Promise<{ api_version: number; job: StudioJob; plan: Record<string, unknown> }>;
  submitPipeline(payload: { recipe_id: string; title?: string }): Promise<{ api_version: number; job: PipelineJob }>;
  downloadProduct(initiativeId: string, versionId: string): Promise<Blob>;
  previewProduct(initiativeId: string, versionId: string): Promise<Blob>;
  downloadVideo(initiativeId: string, versionId: string): Promise<Blob>;
  videoContactSheet(initiativeId: string, versionId: string): Promise<Blob>;
  visualReviews(initiativeId: string, versionId: string): Promise<{ api_version: number; identity_assurance: string; evidence: { video_sha256: string; artifact_sha256: Record<string, string>; release_manifest_sha256: string; visual_quality_report_sha256?: string | null }; visual_quality?: VideoVisualQualityReport | null; count: number; reviews: VisualReviewRecord[] }>;
  visualRevisionBrief(initiativeId: string, versionId: string): Promise<{ api_version: number; active: boolean; brief: VisualRevisionBrief | null; can_auto_modify_source: false; new_version_created: false }>;
  submitVisualReview(initiativeId: string, versionId: string, payload: VisualReviewPayload): Promise<{ api_version: number; identity_assurance: string; record: VisualReviewRecord; append_only: true; digital_signature: false }>;
  subtitleReview(initiativeId: string, versionId: string): Promise<{ api_version: number; review: SubtitleReviewDocument }>;
  approveSubtitleReview(initiativeId: string, versionId: string, payload: { reviewed_segment_indexes: number[]; corrections: Array<{ segment_index: number; corrected_text: string }>; reviewer: string; reviewer_id: string; reviewer_role: string; rationale: string; evidence_refs: string[]; confirmation: string }): Promise<{ api_version: number; product: { initiative_id: string; version_id: string; validated: boolean; status: string; quality_gate?: ProductQualityGate } }>;  createVideoProduct(payload: { mode?: "local_assets" | "prompt_to_video"; source?: string; title: string; prompt?: string; negative_prompt?: string; duration_seconds?: number; steps?: number; seed?: number; creator_initiative_id?: string; evolution_cycle_id?: string; audio?: string; audio_mode?: "music" | "narration"; narration_script?: string; aspect_ratio?: "16:9" | "9:16" | "1:1"; fps?: number; image_seconds?: number; encoder?: "auto" | "amf" | "software"; motion_profile?: "none" | "brand_intro_outro" | "brand_scene_transitions" }): Promise<{ api_version: number; job: { id: string; status: string } }>;
  createVideoApprovalRequest(payload: { request_id: string; title: string; prompt: string; negative_prompt?: string; aspect_ratio?: "9:16" | "16:9"; duration_seconds?: number; steps?: number; narration_script?: string; customer_segment?: string; customer_problem?: string; proposed_offer?: string; validation_test?: string; success_signal?: string }): Promise<{ api_version: number; approval_required: boolean; request_id: string; opportunity_id: string; initiative_id: string; evidence_state: string; approval: { task_id: string; status: string; scope: string }; attempt_id?: string }>;
  approveVideoApprovalRequest(taskId: string): Promise<{ api_version: number; approval_persisted: boolean; execution_queued: boolean; attempt_id: string; execution_ticket_id: string; gpu_execution: string }>;
  videoJob(id: string): Promise<{ api_version: number; job: VideoJobRecord }>;
  submitInspiration(value: { content: string; allow_external_research: boolean; title?: string; tags?: string[]; research_domains?: string[]; source?: "chatgpt_daily_inspiration" | "muse_local_dashboard" | "user_manual" }): Promise<{ api_version: number; inspiration: InspirationRecord }>;
  evolveInspiration(payload?: { inspiration_id?: string; enqueue_video?: boolean; aspect_ratios?: Array<"9:16" | "16:9"> }): Promise<{ api_version: number; evolution: InspirationEvolutionResult }>; 
  downloadArtifact(name: string): Promise<Blob>;
  improvementDetail(id: string): Promise<{ api_version: number; proposal: ImprovementDetail }>;
  submitFeedback(feedback: { category: string; tag: string; severity: number }): Promise<{ api_version: number; feedback: FeedbackRecord }>;
  submitInitiativeFeedback(initiativeId: string, review: { feedback: string; decision: "accept" | "revise" | "reject"; evolution_cycle_id?: string }): Promise<{ api_version: number; feedback: { id: string; decision: string; created_at: string; evolution_cycle_id: string | null } }>;
  runRadarScan(): Promise<{ api_version: number; signals_seen: Array<{ key: string; count: number; priority: number; confidence: number }>; created: ImprovementProposal[]; existing: ImprovementProposal[]; trend: RadarTrend; approval_required: true }>;
  streamEvents(options: { lastEventId?: string; signal: AbortSignal; onEvent: (event: MuseEvent) => void }): Promise<string>;
  events(limit?: number): Promise<{ api_version: number; events?: MuseEvent[] }>;
}

export const createApiClient = (connection: ApiConnection): ApiClient =>
  createClient(connection) as ApiClient;

export interface CompanionRemoteClientOptions {
  baseUrl: string;
  fetchImpl?: typeof fetch;
  cryptoImpl?: Crypto;
  timeoutMs?: number;
}

export interface CompanionRemoteEvent {
  id: string;
  category: string;
  event: string;
  created_at: number;
  error_code?: string | null;
}

export interface CompanionRemoteStatus {
  api_version: 1;
  host: { status: string; read_only: boolean };
  commander: { queue_counts: Record<string, number> };
  workers: { active: number; stale: number };
  device: { device_id: string; permissions: string[] };
  generated_at: number;
}

export interface CompanionRemoteEventBatch {
  api_version: 1;
  reset: boolean;
  events: CompanionRemoteEvent[];
}

export interface CompanionRemoteClient {
  requestPairing(input: { challengeId: string; code: string; deviceName?: string }): Promise<{ requestId: string; status: string; expiresAt: number }>;
  claim(): Promise<{ deviceId: string; permissions: string[] }>;
  getStatus(): Promise<CompanionRemoteStatus>;
  getEvents(cursor?: string): Promise<CompanionRemoteEventBatch>;
  forget(): void;
  readonly baseUrl: string;
  readonly isPaired: boolean;
  readonly hasPendingPairing: boolean;
  readonly pendingRequestId: string | null;
  readonly deviceId: string | null;
  readonly permissions: string[];
}

export const createCompanionRemoteClient = createRemoteCompanionClient as
  (options: CompanionRemoteClientOptions) => CompanionRemoteClient;

export const resolveDesktopConnection = async (): Promise<ApiConnection> =>
  (await resolveConnection()) as ApiConnection;

export interface MoneyCenterSnapshot {
  generated_at: string;
  overview: {
    opportunities_count: number;
    products_real_count: number;
    products_sim_count: number;
    orders_real_count: number;
    orders_sim_count: number;
    real_settled_revenue_formatted: string;
    real_net_profit_formatted: string;
    pending_approvals_count: number;
    audit_chain_ok: boolean;
  };
  opportunities: Array<{ id: string; title: string; customer_segment: string; status: string; score: number }>;
  products: Array<{
    id: string;
    name: string;
    product_type: string;
    version: string;
    render_tier: string;
    qa_status: string;
    package_sha256: string;
    data_origin: string;
  }>;
  quotes: Array<{
    id: string;
    tier: string;
    billing_model: string;
    version: number;
    quoted_price_formatted: string;
    total_cost_formatted: string;
    projected_margin_pct: number;
    break_even_units: number | null;
    data_origin: string;
  }>;
  customers: Array<{
    id: string;
    name: string;
    organization: string;
    stage: string;
    source: string;
    contact_value: string;
    needs_summary: string;
    data_origin: string;
  }>;
  orders: Array<{
    id: string;
    order_amount_formatted: string;
    paid_amount_formatted: string;
    order_status: string;
    revenue_status: string;
    approval_status: string;
    delivery_artifacts: Array<{ path: string; sha256: string }>;
    data_origin: string;
  }>;
  marketing_packs: Array<{
    id: string;
    title: string;
    platforms: string[];
    publish_mode: string;
    approval_status: string;
    data_origin: string;
  }>;
  finance: {
    currency: string;
    accounting_invariant: string;
    isolation_verified: boolean;
    real: {
      order_count: number;
      order_amount_minor: number;
      settled_revenue_formatted: string;
      measured_production_cost_minor: number;
      real_net_profit_formatted: string;
      ledger_chain_ok: boolean;
    };
    simulation: {
      order_count: number;
      settled_revenue_formatted: string;
      real_net_profit_formatted: string;
    };
  };
  agents: {
    commander: string;
    specialists: Array<{ role: string; title: string; permission_level: string; responsibility: string }>;
    skills: Array<{ skill_id: string; name: string; license: string; purpose: string; permission_level: string }>;
  };
  experiments: Array<{ id: string; title: string; target_capability: string; status: string; risk_level: string }>;
  approvals: Array<{ entity_type: string; entity_id: string; title: string; status: string; data_origin: string }>;
  audit: {
    ok: boolean;
    count: number;
    tail: Array<{ action: string; entity_id: string; at: string; actor: string; data_origin: string }>;
  };
}

export async function fetchMoneyCenterSnapshot(
  baseUrl: string,
  token: string,
  currency = "USD",
): Promise<{ api_version: 1; ok: boolean; snapshot: MoneyCenterSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/snapshot?currency=${encodeURIComponent(currency)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface MoneyCenterTimelineEvent {
  at: string;
  stage: string;
  entity_id: string;
  title: string;
  data_origin: string;
}

export async function fetchMoneyCenterTimeline(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; timeline: MoneyCenterTimelineEvent[] }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/timeline`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface SpiritMaterialMixReceipt {
  schema_version?: string;
  mix_id: string;
  audio_id: string;
  title: string;
  style: "vitality_chord" | "tide_ripple" | "astral_drone" | string;
  created_at: string;
  material_codes: string[];
  material_names: string[];
  elements_balance: Record<string, number>;
  synergy_score: number;
  total_aura_power: number;
  frequencies_hz: number[];
  wav_rel_path: string;
  audio: { channels: number; sample_rate: number; duration_sec: number; bytes: number; sha256: string };
  waveform_svg: string;
  fingerprint: string;
  mix_sha256: string;
}

export interface FourPlatformSignoffLedgerRow {
  pack_id: string;
  topic: string;
  language: string;
  status: string;
  approved: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  created_at: string;
  publish_mode: string;
  publish_allowed: boolean;
  platforms_count: number;
  platforms: string[];
  bundle_file: string;
  checklist_sha256: string;
}

export interface FourPlatformSignoffLedger {
  schema_version: string;
  generated_at: string;
  total_packs: number;
  approved_count: number;
  awaiting_count: number;
  auto_publish_count: number;
  publish_mode: string;
  entries: FourPlatformSignoffLedgerRow[];
}

export async function fetchSoul72SignoffLedger(
  baseUrl: string,
  token: string,
  limit = 20,
): Promise<{ ok: boolean; ledger: FourPlatformSignoffLedger }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-signoff-ledger?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function postMoneyCenterAction(
  baseUrl: string,
  token: string,
  path: string,
  payload: Record<string, unknown>,
): Promise<{ api_version: 1; ok: boolean; ticket_id: string; receipt_sha256?: string; result?: unknown }> {
  const res = await fetch(`${baseUrl}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface PainPointOpportunity {
  niche: string;
  pain_statement: string;
  target_buyer: string;
  wealth_value_score: number;
  annual_client_saas_savings_usd: number;
  recommended_lead_magnet: string;
  validation_48h_step: string;
}

export interface WealthFlywheelRunDetail {
  run_id: string;
  created_at: string;
  topic: string;
  target_buyer: string;
  language: string;
  pain_radar: {
    dedup_backend: string;
    unique_cluster_count: number;
    opportunities: PainPointOpportunity[];
  };
  deep_cognition: {
    reasoning_mode: string;
    first_principles: {
      core_axioms: string[];
      bottleneck_variables: string[];
      causal_chain: string;
      counterfactual_probe: string;
    };
    bayesian_posterior: {
      prior_probability: number;
      posterior_probability: number;
      credible_interval_90: [number, number];
      information_gain_bits: number;
      epistemic_verdict: string;
      next_highest_voi_action: string;
    };
    dialectical_seats: Array<{
      seat_id: string;
      role_zh: string;
      argument: string;
    }>;
    compiled_experiment_spec: {
      title: string;
      hypothesis: string;
      primary_metric: string;
      target_improvement: string;
      kill_criteria: string;
    };
  };
  offer_and_monte_carlo: {
    value_ladder: Array<{
      rung: string;
      price_usd: number;
      deliverable: string;
      user_value: string;
      creator_goal: string;
    }>;
    client_arbitrage: {
      replaced_saas_annual_usd: number;
      pro_tier_price_usd: number;
      client_net_first_year_savings_usd: number;
      client_roi_multiple: number;
    };
    monte_carlo_summary: {
      trials_per_tier: number;
      backend: string;
      combined_p10_usd: number;
      combined_p50_usd: number;
      combined_p90_usd: number;
      blended_effective_hourly_yield_usd: number;
    };
    kill_and_pivot_rules: string[];
  };
  lead_magnet: {
    slug: string;
    title: string;
    html_path: string;
    bytes: number;
    sha256: string;
  };
  omnichannel_launch_pack: {
    channels: {
      douyin_shorts: { label: string; hook_3s: string; body_beats: string[] };
      xiaohongshu_carousel: { label: string; slides: string[] };
      bilibili_youtube_deep: { label: string; chapters: string[] };
      public_value_newsletter: { label: string; headline: string; core_gift: string };
      warm_b2b_outreach: { label: string; dm_template: string };
    };
  };
  ready_video_storyboard: Array<{
    id: string;
    title: string;
    narration: string;
    visual_archetype?: string;
    highlight_keywords?: string[];
  }>;
}

export interface WealthFlywheelOverview {
  recent_runs: Array<{
    run_id: string;
    created_at: string;
    topic: string;
    target_buyer: string;
    blended_p50_usd: number;
    hourly_yield_usd: number;
    lead_magnet_slug: string;
  }>;
  latest_run_detail: WealthFlywheelRunDetail | null;
  live_pain_radar: {
    dedup_backend: string;
    unique_cluster_count: number;
    opportunities: PainPointOpportunity[];
  };
}

export async function fetchWealthFlywheelOverview(
  baseUrl: string,
  token: string,
  focus = "",
): Promise<{ api_version: 1; ok: boolean; overview: WealthFlywheelOverview }> {
  const qs = focus ? `?focus=${encodeURIComponent(focus)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/money-center/wealth-flywheel${qs}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchLeadMagnetPreview(
  baseUrl: string,
  token: string,
  slug: string,
): Promise<{ api_version: 1; ok: boolean; slug: string; html: string }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/lead-magnet/preview?slug=${encodeURIComponent(slug)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface SovereignFactoryManifest {
  factory_id: string;
  created_at: string;
  mode: string;
  topic: string;
  target_buyer: string;
  language: string;
  registered_money_engine_product_id?: string | null;
  hunt_metadata?: {
    selected_opportunity?: PainPointOpportunity;
    live_public_signals?: Array<{ title: string; points: number; comments: number; url: string }>;
  } | null;
  deliverables: {
    promo_video: {
      produced: boolean;
      rel_path?: string;
      bytes?: number;
      qa_passed?: boolean;
    };
    carousel_slides: Array<{
      slide_index: number;
      filename: string;
      rel_path: string;
      bytes: number;
    }>;
    product_suite: {
      workbench_rel_path: string;
      cli_rel_path: string;
      sow_rel_path: string;
      cli_smoke_verified: boolean;
    };
    lead_magnet: {
      slug: string;
      title: string;
      bytes: number;
    };
    storefront_rel_path: string;
    release_zip_rel_path: string;
    release_zip_bytes: number;
    release_zip_sha256: string;
    total_verified_files: number;
  };
  deep_cognition: WealthFlywheelRunDetail["deep_cognition"];
  offer_and_monte_carlo: WealthFlywheelRunDetail["offer_and_monte_carlo"];
  omnichannel_launch_pack: WealthFlywheelRunDetail["omnichannel_launch_pack"];
}

export interface WealthFactoryStatusResponse {
  autopilot: {
    enabled: boolean;
    focus_domain: string;
    language: string;
    max_daily_builds: number;
    enable_live_hunt: boolean;
    render_promo_video: boolean;
  };
  recent_builds: Array<{
    factory_id: string;
    created_at: string;
    mode: string;
    topic: string;
    target_buyer: string;
    video_produced: boolean;
    carousel_count: number;
    cli_verified: boolean;
    zip_bytes: number;
    p50_monthly_usd: number;
    hourly_yield_usd: number;
  }>;
  latest_manifest: SovereignFactoryManifest | null;
}

export async function fetchWealthFactoryStatus(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; factory: WealthFactoryStatusResponse }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/wealth-factory/status`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchFactoryAssetBlob(
  baseUrl: string,
  token: string,
  factoryId: string,
  relPath: string,
  download = false,
): Promise<Blob> {
  const url = `${baseUrl}/api/v1/money-center/wealth-factory/asset?factory_id=${encodeURIComponent(factoryId)}&file=${encodeURIComponent(relPath)}${download ? "&download=1" : ""}`;
  const res = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.blob();
}

export interface VideoProduceProgressEvent {
  id?: number;
  event?: "progress" | "done" | "error";
  task_id?: string;
  plan_id?: string;
  stage: string;
  percent: number;
  message: string;
  elapsed_seconds: number;
  cache_hit: boolean;
  scene_index?: number;
  scene_id?: string;
  total_scenes?: number;
  production?: VideoProduceProductionResult;
  error?: string;
}

export interface VideoProduceProductionResult {
  ok: boolean;
  plan_id: string;
  initiative_id?: string;
  version_id?: string;
  topic?: string;
  platform?: string;
  language?: string;
  shot_source?: string;
  color_grade?: string | null;
  camera_easing?: string;
  burn_ass_subtitles?: boolean;
  statuses?: Record<string, string>;
  failed_steps?: string[];
  errors?: Record<string, string>;
  qa_passed?: boolean;
  duration_seconds?: number | null;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  audio_lufs?: number | null;
  video_bytes?: number | null;
  zip_bytes?: number | null;
  video_sha256?: string | null;
  zip_sha256?: string | null;
  scene_sources?: Array<Record<string, unknown>>;
  dashboard_routes?: Record<string, string>;
  preview_url?: string;
  download_url?: string;
}

export interface VideoProduceResponse {
  api_version: 1;
  accepted?: boolean;
  async?: boolean;
  task_id?: string;
  plan_id?: string;
  status?: string;
  events_url?: string;
  status_url?: string;
  sole_scheduler?: string;
  production?: VideoProduceProductionResult;
}

export interface VideoProduceTaskSnapshot {
  task_id: string;
  plan_id: string;
  status: "queued" | "running" | "done" | "error";
  stage: string;
  percent: number;
  message: string;
  elapsed_seconds: number;
  cache_hit: boolean;
  events: VideoProduceProgressEvent[];
  production?: VideoProduceProductionResult | null;
  error?: string | null;
  sole_scheduler: string;
}

export interface VideoProduceSubscriptionOptions {
  onProgress?: (event: VideoProduceProgressEvent) => void;
  onDone?: (event: VideoProduceProgressEvent) => void;
  onError?: (error: Error) => void;
  onModeChange?: (mode: "sse" | "polling") => void;
  pollIntervalMs?: number;
}

export interface VideoProduceSubscriptionHandle {
  close: () => void;
}

export interface EvolutionLabExperimentRecord {
  experiment_name: string;
  verdict: "PASS" | "FAIL" | "INCONCLUSIVE" | "UNKNOWN";
  winner: string | null;
  variant_count: number;
  variants: Array<{
    variant_id: string;
    passed_correctness: boolean;
    median_ms: number | null;
    p95_ms: number | null;
    stdev_ms: number | null;
    samples_count: number | null;
    outcome: string;
  }>;
  updated_at?: string | null;
}

export interface EvolutionLabCenter {
  status: "active" | "no_experiments_yet";
  experiment_count: number;
  variant_record_count: number;
  verdict_counts: Record<string, number>;
  experiments: EvolutionLabExperimentRecord[];
}

export interface CapabilityDnaDependencyAudit {
  status: "ok" | "issues_found" | "unavailable";
  ok: boolean;
  issue_count: number;
  node_count?: number;
  edge_count?: number;
  missing_dependencies: Array<Record<string, unknown>>;
  disabled_dependencies: Array<Record<string, unknown>>;
  cycles: string[][];
  expired_evidence: Array<Record<string, unknown>>;
  error?: string;
}

export interface GenesisControlCenterSnapshot {
  generated_at: string;
  overview: {
    dna_count?: number;
    dna_dependency_ok?: boolean;
    dna_dependency_issue_count?: number;
    evolution_lab_experiment_count?: number;
    [key: string]: unknown;
  };
  capability_health_radar: {
    dna_dependency_audit?: CapabilityDnaDependencyAudit;
    [key: string]: unknown;
  };
  evolution_lab_center?: EvolutionLabCenter;
}

export interface SoulSparkItem {
  spark_id: string;
  created_at: string;
  seed_topic: string;
  language: string;
  epistemic_tag: string;
  symbolic_lens: string;
  philosophy_anchor: string;
  recommended_style: string;
  recommended_wan21_tier: string;
  novelty_score: number;
  title: string;
  contrarian_thesis: string;
  soul_resonance: string;
  cantonese_hook: string;
  wan21_visual_motif: string;
  monetization_angle: string;
  synthesis_source: string;
}

export interface VramEcosystemSnapshot {
  schema_version: string;
  probed_at: string;
  gpu_budget_gib: number;
  safe_peak_gib: number;
  relay_mode: string;
  gpu_device: string;
  vram_total_gib: number | null;
  vram_used_gib: number | null;
  vram_free_gib: number | null;
  vram_utilization_pct: number | null;
  services: {
    rocm_qwen4: { online: boolean; active_model: string | null; latency_ms: number; endpoint: string };
    lmstudio: { online: boolean; active_model: string | null; latency_ms: number; endpoint: string };
    comfyui: {
      online: boolean;
      ready_for_diffusion: boolean;
      pipeline_mode: string | null;
      model_status: string | null;
      queue_running: number;
      queue_pending: number;
      diffusion_models_count: number;
      vaes_count: number;
    };
  };
  gpu_lease: {
    db_present: boolean;
    leased: boolean;
    lease: { lease_id: string; owner_kind: string; owner_id: string; remaining_seconds: number } | null;
    supervisor_action: string | null;
  };
  adaptive_wan21: {
    recommended_tier: string;
    shot_source: string;
    cpu_vae_required: boolean;
    needs_vram_handoff: boolean;
    estimated_peak_gib: number;
    reason: string;
    tier_spec: Record<string, unknown> | null;
  };
}

export interface SoulPulseSnapshot {
  schema_version: string;
  generated_at: string;
  soul_signature: string;
  sovereignty_badge: string;
  affect: {
    code: string;
    label: string;
    voice: string;
    vitality_index: number;
    creative_resonance: number;
    mind_loop_cycles: number;
    mind_inner_state: Record<string, unknown>;
  };
  core_axioms: Array<{
    key: string;
    title: string;
    description: string;
    practice: string;
    confidence: number;
    source: string;
  }>;
  curiosity_frontier: Array<{
    id: string;
    node_type: string;
    title: string;
    summary: string;
    status: string;
  }>;
  memory_ecology: {
    user_track_count: number;
    agent_track_count: number;
    contamination_guard: string;
    recent_agent_reflections: Array<{ id: number; kind: string; content: string; created_at: string }>;
  };
  evolution_pulse: {
    total_proposals: number;
    open_proposals: number;
    by_status: Record<string, number>;
    protected_surfaces_invariant: string;
    latest_proposals: Array<{
      id: string;
      title: string;
      problem: string;
      hypothesis: string;
      status: string;
      priority: number;
      created_at: string;
    }>;
  };
  creative_playbook: {
    recommended_style: string;
    recommended_cover_variant: string;
    total_feedback_records: number;
    studio_bridge: {
      runs_count: number;
      control_plane?: string;
      ledger_settled_display?: string;
      ledger_net_display?: string;
      ledger_signals?: number;
    };
  };
  vram_ecosystem: VramEcosystemSnapshot;
  recent_sparks: SoulSparkItem[];
}

export interface VramRelayStage {
  stage_id: string;
  title: string;
  compute_owner: string;
  estimated_vram_gib: number;
  actions: string[];
}

export interface VramRelayPlan {
  topic: string;
  language: string;
  resolved_tier: string;
  shot_source: string;
  peak_estimated_vram_gib: number;
  within_12gb_guardrail: boolean;
  relay_mode: string;
  cli_command: string;
  plan_file?: string;
  stages: VramRelayStage[];
}

export async function fetchSoulPulse(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; pulse: SoulPulseSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/pulse`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function postSoulAction<T = Record<string, unknown>>(
  baseUrl: string,
  token: string,
  path: string,
  payload: Record<string, unknown>,
): Promise<{ api_version: 1; ok: boolean; ticket_id: string; receipt_sha256?: string; result: T }> {
  const res = await fetch(`${baseUrl}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchStudioWorkbenchSnapshot(
  baseUrl: string,
  token: string,
  currency = "USD",
): Promise<{ api_version: 1; ok: boolean; snapshot: Record<string, unknown> }> {
  const res = await fetch(`${baseUrl}/api/v1/studio/workbench/snapshot?currency=${encodeURIComponent(currency)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function postStudioWorkbenchAction<T = Record<string, unknown>>(
  baseUrl: string,
  token: string,
  path: string,
  payload: Record<string, unknown>,
): Promise<{ api_version: 1; ok: boolean; ticket_id: string; receipt_sha256?: string; result: T }> {
  const res = await fetch(`${baseUrl}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface SoulModeInfo {
  key: string;
  label: string;
  tagline: string;
}

export interface SoulDialogueTurn {
  turn_id: string;
  created_at: string;
  mode: string;
  mode_label: string;
  language: string;
  user_message: string;
  reply: string;
  brain_provider: string;
  brain_model: string;
  used_local_llm: boolean;
  voice_mode: string;
  speech_lang: string;
  spark_seed: string;
  evolution_seed: string;
}

export interface SoulVoicePayload {
  voice_mode: string;
  speech_lang: string;
  spoken_text: string;
  audio_mime?: string | null;
  audio_file?: string | null;
  audio_base64?: string | null;
}

export interface PlatformPublishCopy {
  platform: string;
  title: string;
  hook_3s: string;
  description: string;
  hashtags: string[];
  cover_ab: { variant_A: string; variant_B: string };
  pinned_comment: string;
}

export interface FourPlatformPublishPack {
  pack_id: string;
  created_at: string;
  topic: string;
  language: string;
  status: string;
  publish_allowed: boolean;
  publish_mode: string;
  approved_by: string | null;
  approved_at: string | null;
  rel_dir: string;
  checklist_file: string;
  bundle_file?: string;
  bundle_sha256?: string;
  platforms: Record<string, PlatformPublishCopy>;
}

export async function fetchSoulDialogueState(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  modes: SoulModeInfo[];
  brain: { online: boolean; provider: string; model_id: string; latency_ms: number };
  history: SoulDialogueTurn[];
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/dialogue`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchPublishPacks(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; packs: FourPlatformPublishPack[] }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/publish-packs`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface SoulConstellationNode {
  id: string;
  kind: string;
  label: string;
  detail: string;
  x: number;
  y: number;
  r: number;
  color: string;
  action_seed: string;
}

export interface SoulConstellationEdge {
  source: string;
  target: string;
  kind: string;
}

export interface PhilosophyProposalItem {
  id: string;
  title: string;
  rationale: string;
  suggested_practice: string;
  status: string;
  created_at: string;
}

export interface SoulConstellationSnapshot {
  schema_version: string;
  generated_at: string;
  viewport: { width: number; height: number };
  counts: {
    nodes: number;
    edges: number;
    axioms: number;
    sparks: number;
    dreams?: number;
    knowledge: number;
    agent_memories: number;
    evolution_proposals: number;
    philosophy_proposals: number;
  };
  nodes: SoulConstellationNode[];
  edges: SoulConstellationEdge[];
  philosophy_proposals: PhilosophyProposalItem[];
}

export async function fetchSoulConstellation(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; constellation: SoulConstellationSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/constellation`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface SoulDreamItem {
  dream_id: string;
  created_at: string;
  language: string;
  dream_title: string;
  surreal_metaphor: string;
  cantonese_poetic_hook: string;
  mutation_thesis: string;
  sensory_palette: { name: string; colors: string[]; mood: string; camera: string };
  one_click_film_prompt: string;
  resonance_score: number;
  synthesis_engine: string;
  source_stars: Array<{ kind: string; id: string; label: string }>;
}

export interface SoulFilmManifest {
  film_id: string;
  created_at: string;
  title: string;
  language: string;
  rel_dir: string;
  resolved_vram_tier: string;
  palette_name: string;
  shots_count: number;
  audio?: { file: string; engine: string; duration_sec: number; bytes: number; sha256: string } | null;
  storyboard_pngs?: Array<{ shot: number; file: string; width: number; height: number; bytes: number }>;
  teaser_mp4?: { file: string; codec: string; resolution: string; bytes: number; sha256: string } | null;
  publish_pack_id?: string | null;
  publish_pack_rel_dir?: string | null;
  manifest_sha256?: string;
}

export async function fetchSoulDreams(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  dreams: SoulDreamItem[];
  films: SoulFilmManifest[];
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/dreams`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface EvolutionWorkshopSnapshot {
  schema_version: string;
  generated_at: string;
  protected_surfaces_locked: boolean;
  human_sovereignty_required: boolean;
  counts: {
    evolution_total: number;
    evolution_open: number;
    evolution_approved: number;
    philosophy_pending: number;
    philosophy_accepted: number;
    active_principles: number;
    evolved_principles: number;
  };
  evolution_proposals: Array<{
    id: string;
    title: string;
    problem: string;
    hypothesis: string;
    status: string;
    priority: number;
    created_at: string;
    updated_at: string;
  }>;
  philosophy_proposals: PhilosophyProposalItem[];
  legacy_radar: {
    total_tracked: number;
    replaced_count: number;
    convergence_pct: number;
    items: Array<{
      legacy_module: string;
      legacy_role: string;
      replacement: string;
      status: string;
      phase: string;
      present_on_disk: boolean;
    }>;
  };
}

export interface Wan21DispatchResult {
  ok: boolean;
  title: string;
  tier: string;
  resolution: string;
  frames: number;
  steps: number;
  comfyui_online: boolean;
  dispatched: boolean;
  dispatch_mode: string;
  dispatch_detail: string;
  prompt_id: string | null;
  workflow_file: string;
  workflow_sha256: string;
}

export async function fetchEvolutionWorkshop(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; workshop: EvolutionWorkshopSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/evolution-workshop`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoulTalk(
  baseUrl: string,
  token: string,
  payload: Record<string, unknown>,
  onDelta: (chunk: string) => void,
): Promise<{
  turn: SoulDialogueTurn;
  voice: SoulVoicePayload;
  brain: { online: boolean; provider: string; model_id: string; latency_ms: number };
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/talk-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalResult: {
    turn: SoulDialogueTurn;
    voice: SoulVoicePayload;
    brain: { online: boolean; provider: string; model_id: string; latency_ms: number };
  } | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      let evName = "message";
      let dataStr = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const obj = safeParseSseJson(dataStr);
      if (!obj) continue;
      if (evName === "delta" && typeof obj.chunk === "string") {
        onDelta(obj.chunk);
      } else if (evName === "done") {
        finalResult = {
          turn: obj.turn as SoulDialogueTurn,
          voice: obj.voice as SoulVoicePayload,
          brain: obj.brain as { online: boolean; provider: string; model_id: string; latency_ms: number },
        };
      } else if (evName === "error") {
        throw new Error(String(obj.error || "soul stream failed"));
      }
    }
  }
  if (!finalResult) {
    throw new Error("soul stream closed before completion");
  }
  return finalResult;
}

export interface ParliamentVoice {
  id: string;
  name: string;
  archetype: string;
  color: string;
  stance: string;
  argument: string;
  challenge: string;
}

export interface ParliamentSession {
  session_id: string;
  created_at: string;
  topic: string;
  language: string;
  anchor_axiom: string;
  synthesis_engine: string;
  tension_index: number;
  voices: ParliamentVoice[];
  verdict: {
    breakthrough_thesis: string;
    dissenting_spark: string;
    cantonese_manifesto: string;
    next_72h_action: string;
  };
}

export interface SerendipityCruiseBriefing {
  cruise_id: string;
  created_at: string;
  focus: string;
  stages_completed: string[];
  dream_id: string;
  dream_title: string;
  dream_resonance_score: number;
  parliament_session_id: string;
  parliament_verdict: string;
  cantonese_manifesto: string;
  experiences_captured: number;
  principles_linked: number;
  new_philosophy_proposals: number;
  knowledge_nodes_grown: number;
}

export async function fetchSoulParliament(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  sessions: ParliamentSession[];
  cruises: SerendipityCruiseBriefing[];
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/parliament`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoulParliament(
  baseUrl: string,
  token: string,
  payload: Record<string, unknown>,
  onVoice: (voice: ParliamentVoice) => void,
): Promise<ParliamentSession> {
  const res = await fetch(`${baseUrl}/api/v1/soul/parliament-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalSession: ParliamentSession | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      let evName = "message";
      let dataStr = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const obj = safeParseSseJson(dataStr);
      if (!obj) continue;
      if (evName === "voice" && obj.voice) {
        onVoice(obj.voice as ParliamentVoice);
      } else if (evName === "done" && obj.session) {
        finalSession = obj.session as ParliamentSession;
      } else if (evName === "error") {
        throw new Error(String(obj.error || "parliament stream failed"));
      }
    }
  }
  if (!finalSession) {
    throw new Error("parliament stream closed before completion");
  }
  return finalSession;
}

// ── Phase 9: Soul Chronicle (Persona Evolution) & Series Worldview Continuity Bible ──
export interface SoulFingerprintAxis {
  axis: string;
  label: string;
  score: number;
}

export interface SoulChronicleChapter {
  chapter_id: string;
  chapter_number: number;
  created_at: string;
  title: string;
  epoch: { code: string; title: string; tagline: string };
  composite_index: number;
  fingerprint: SoulFingerprintAxis[];
  reflection: string;
  manifesto: string;
  chapter_sha256: string;
}

export interface SoulChronicleSnapshot {
  schema_version: string;
  generated_at: string;
  epoch: { code: string; title: string; tagline: string };
  composite_index: number;
  fingerprint: SoulFingerprintAxis[];
  manifesto: string;
  metrics: Record<string, number>;
  sealed_chapters: SoulChronicleChapter[];
  milestones: Array<{
    id: string;
    kind: string;
    timestamp: string;
    title: string;
    detail: string;
    epoch: string;
  }>;
}

export interface WorldviewEpisode {
  episode_id: string;
  episode_number: number;
  episode_code: string;
  created_at: string;
  bible_id: string;
  bible_title: string;
  episode_title: string;
  topic: string;
  featured_motif: string;
  cantonese_hook_3s: string;
  continuity_callback: string;
  core_story_beat: string;
  wan21_visual_prompt: string;
  cliffhanger_seed: string;
  continuity_score: number;
  one_click_film_payload: {
    title: string;
    hook: string;
    thesis: string;
    visual_motif: string;
    sensory_palette: { name: string; colors: string[]; lighting?: string; sound?: string };
    source_id: string;
  };
}

export interface WorldviewBible {
  bible_id: string;
  created_at: string;
  updated_at: string;
  title: string;
  language: string;
  anchor_axiom: string;
  core_myth: string;
  signature_catchphrase: string;
  visual_grammar: string;
  sensory_palette: { name: string; colors: string[]; lighting?: string; sound?: string };
  aesthetic_laws: string[];
  recurring_characters: Array<{ name: string; role: string }>;
  recurring_motifs: string[];
  continuity_lock: string;
  episodes: WorldviewEpisode[];
}

export async function fetchSoulChronicle(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; chronicle: SoulChronicleSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/chronicle`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchWorldviewBibles(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; bibles: WorldviewBible[] }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/worldviews`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// ── Phase 10: Autonomous Soul Grand Theater (6-Act SSE Symphony) & Live Creative Telemetry ──
export interface SymphonyActPlan {
  id: string;
  numeral: string;
  label: string;
  role: string;
}

export interface SymphonyActReceipt {
  id: string;
  numeral: string;
  label: string;
  status: string;
  elapsed_ms: number;
  summary: string;
  ref_id: string;
  film_dir?: string;
  wan21_workflow?: string;
  chapter_sha256?: string;
}

export interface SoulSymphonyRun {
  symphony_id: string;
  created_at: string;
  topic: string;
  language: string;
  elapsed_seconds: number;
  acts_completed: number;
  acts: SymphonyActReceipt[];
  parliament_session_id: string;
  cantonese_manifesto: string;
  bible_id: string;
  bible_title: string;
  episode_code: string;
  episode_title: string;
  continuity_score: number;
  film_id: string;
  film_dir: string;
  publish_pack_id: string;
  wan21_workflow: string;
  chronicle_chapter_id: string;
  chronicle_composite_index: number;
  soul_epoch: string;
  symphony_sha256: string;
}

export interface LiveSoulTelemetry {
  compounding_velocity_score: number;
  soul_epoch: { code: string; title: string; tagline: string };
  soul_composite_index: number;
  throughput: {
    symphonies_completed: number;
    avg_symphony_seconds: number;
    local_films_rendered: number;
    film_artifacts_mb: number;
    series_worldviews: number;
    canon_episodes: number;
    parliament_debates: number;
    serendipity_cruises: number;
    chronicle_chapters: number;
    creative_assets_total: number;
  };
  hardware_headroom: {
    recommended_wan21_tier: string;
    vram_limit_gib: number;
    vram_utilization_pct: number | null;
    comfyui_online: boolean;
    local_llm_online: boolean;
  };
  honest_revenue_policy: string;
}

export async function fetchSoulTheater(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  acts_plan: SymphonyActPlan[];
  telemetry: LiveSoulTelemetry;
  symphonies: SoulSymphonyRun[];
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/theater`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoulSymphony(
  baseUrl: string,
  token: string,
  payload: Record<string, unknown>,
  onAct: (act: SymphonyActReceipt) => void,
): Promise<{ symphony: SoulSymphonyRun; telemetry?: LiveSoulTelemetry }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/symphony-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let finalResult: { symphony: SoulSymphonyRun; telemetry?: LiveSoulTelemetry } | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      let evName = "message";
      let dataStr = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const obj = safeParseSseJson(dataStr);
      if (!obj) continue;
      if (evName === "act" && obj.act) {
        onAct(obj.act as SymphonyActReceipt);
      } else if (evName === "done" && obj.symphony) {
        finalResult = {
          symphony: obj.symphony as SoulSymphonyRun,
          telemetry: obj.telemetry as LiveSoulTelemetry | undefined,
        };
      } else if (evName === "error") {
        throw new Error(String(obj.error || "grand symphony stream failed"));
      }
    }
  }
  if (!finalResult) {
    throw new Error("grand symphony stream closed before completion");
  }
  return finalResult;
}

export interface AestheticCritique {
  schema_version: string;
  critique_id: string;
  created_at: string;
  film_id: string;
  film_title: string;
  film_dir: string | null;
  grade: string;
  overall_score: number;
  scores: {
    visual_tension: number;
    pacing_density: number;
    acoustic_presence: number;
    soul_signature: number;
  };
  physical_metrics: {
    visual: {
      frames_analyzed: number;
      avg_luminance: number;
      avg_contrast: number;
      color_richness: number;
      resolutions: string[];
    };
    acoustic: {
      present: boolean;
      duration_sec: number;
      sample_rate: number;
      channels?: number;
      rms_db: number;
      bytes: number;
    };
    mp4_present: boolean;
    mp4_bytes: number;
    sec_per_shot: number;
  };
  next_cut_mutations: string[];
  evolution_proposal_id: string;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface PodcastHostMeta {
  name: string;
  pitch_hz: number;
  rate: number;
  color: string;
}

export interface PodcastPairOption {
  key: string;
  label: string;
  tagline: string;
  host_a: PodcastHostMeta;
  host_b: PodcastHostMeta;
}

export interface PodcastTurn {
  turn: number;
  speaker: string;
  side: "A" | "B" | string;
  emotion: string;
  text: string;
}

export interface SoulPodcastEpisode {
  schema_version: string;
  podcast_id: string;
  created_at: string;
  topic: string;
  language: string;
  pair_key: string;
  pair_label: string;
  hosts: PodcastHostMeta[];
  used_local_llm: boolean;
  rel_dir: string;
  wav_rel_path: string;
  audio: {
    file: string;
    bytes: number;
    duration_sec: number;
    sample_rate: number;
    channels: number;
    sha256: string;
  };
  turns: PodcastTurn[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface AestheticHubSnapshot {
  schema_version: string;
  generated_at: string;
  replaces_legacy: string[];
  pairs: PodcastPairOption[];
  summary: {
    films_ready: number;
    critiques_count: number;
    avg_aesthetic_score: number;
    podcasts_count: number;
  };
  critiques: AestheticCritique[];
  podcasts: SoulPodcastEpisode[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export async function fetchSoulAestheticHub(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  hub: AestheticHubSnapshot;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/aesthetic-hub`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoulPodcastAudio(
  baseUrl: string,
  token: string,
  podcastId: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  podcast_id: string;
  bytes: number;
  mime: string;
  data_url: string;
}> {
  const res = await fetch(
    `${baseUrl}/api/v1/soul/podcast-audio?podcast_id=${encodeURIComponent(podcastId)}`,
    {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    },
  );
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface AestheticDnaGenome {
  schema_version: string;
  dna_id: string;
  created_at: string;
  name: string;
  archetype_key: string;
  mutation_seed: string;
  lineage_parents: Array<{
    film_id: string;
    title: string;
    grade: string;
    overall_score: number | null;
  }>;
  sensory_palette: {
    name: string;
    colors: string[];
    camera: string;
    mood: string;
  };
  target_metrics: {
    target_contrast_stddev: number;
    opening_cut_sec: number;
    target_loudness_db: number;
    sonic_signature: string;
  };
  dna_fingerprint: string;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface DirectorRecutReceipt {
  schema_version: string;
  recut_id: string;
  created_at: string;
  source_film_id: string;
  source_title: string;
  new_film_id: string;
  new_title: string;
  new_rel_dir: string | null;
  dna_id: string;
  dna_name: string;
  applied_mutations: string[];
  comparison: {
    before_grade: string | null;
    after_grade: string | null;
    before_score: number;
    after_score: number;
    score_delta: number;
    before_contrast: number;
    after_contrast: number;
    contrast_delta: number;
  };
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface SovereignSoulArchive {
  schema_version: string;
  archive_id: string;
  label: string;
  created_at: string;
  zip_rel_path: string;
  bytes: number;
  file_count: number;
  sha256: string;
  secrets_excluded: boolean;
  user_track_mutated: boolean;
}

export interface LocalTtsProbe {
  active_engine: string;
  cantonese_onnx_ready: boolean;
  cantonese_model_dir: string | null;
  piper_onnx_ready: boolean;
  piper_models_count: number;
  piper_first_model: string | null;
  browser_web_speech_available: boolean;
  offline_zero_network: boolean;
}

export interface DnaDirectorVaultSnapshot {
  schema_version: string;
  generated_at: string;
  replaces_legacy: string[];
  local_tts: LocalTtsProbe;
  summary: {
    genomes_count: number;
    recuts_count: number;
    archives_count: number;
    active_tts_engine: string;
  };
  genomes: AestheticDnaGenome[];
  recuts: DirectorRecutReceipt[];
  archives: SovereignSoulArchive[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export async function fetchSoulDnaVault(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  vault: DnaDirectorVaultSnapshot;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/dna-vault`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export interface TransformationRealm {
  key: string;
  name: string;
  accent: string;
  desc: string;
}

export interface TransformationSkill {
  code: string;
  number: number;
  name: string;
  realm: string;
  realm_name: string;
  element: string;
  motif_hz: number;
  tagline: string;
  engine_binding: string;
  prompt_lens: string;
  casts: number;
  xp: number;
  level: number;
}

export interface TransformationCombo {
  schema_version: string;
  combo_id: string;
  created_at: string;
  name: string;
  source_codes: string[];
  source_names: string[];
  realms: string[];
  elements: string[];
  motif_hz_chord: number[];
  intent: string;
  synergy_lens: string;
  fingerprint: string;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface TransformationCastReceipt {
  schema_version: string;
  cast_id: string;
  created_at: string;
  code: string;
  name: string;
  is_combo: boolean;
  realm_name: string;
  element: string;
  intent: string;
  elapsed_ms: number;
  mastery: { casts: number; xp: number; level: number; last_cast_at?: string };
  outcome: Record<string, unknown> & {
    engine?: string;
    summary?: string;
    wav_rel_path?: string;
    audio_id?: string;
    swarm_id?: string;
  };
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface CreativeSwarmAgent {
  role_id: string;
  role_name: string;
  accent: string;
  headline: string;
  contribution: string;
  deliverable_tag: string;
}

export interface CreativeSwarmRun {
  schema_version: string;
  swarm_id: string;
  created_at: string;
  topic: string;
  language: string;
  skill_codes: string[];
  skill_names: string[];
  dna_hint: string;
  agents: CreativeSwarmAgent[];
  blueprint_rel_path: string;
  wav_rel_path: string | null;
  audio: {
    channels: number;
    sample_rate: number;
    duration_sec: number;
    bytes: number;
    sha256: string;
  } | null;
  elapsed_ms: number;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface SkillChainPreset {
  key: string;
  name: string;
  tagline: string;
  codes: string[];
  default_goal: string;
}

export interface SkillChainPlanStep {
  step_index: number;
  code: string;
  name: string;
  realm: string;
  realm_name: string;
  element: string;
  engine_binding: string;
  tagline: string;
  reason: string;
}

export interface SkillChainTemplate {
  schema_version: string;
  template_id: string;
  created_at: string;
  updated_at: string;
  name: string;
  codes: string[];
  skill_names: string[];
  default_goal: string;
  language: string;
  auto_wan21_stage: boolean;
  run_count: number;
  last_run_at: string | null;
  fingerprint: string;
}

export interface RealmMasteryRadarItem {
  key: string;
  name: string;
  accent: string;
  total: number;
  awakened: number;
  coverage_pct: number;
  total_xp: number;
}

export interface Skill72EvolutionRadar {
  schema_version: string;
  generated_at: string;
  awakened_skills: number;
  total_skills: number;
  awakening_pct: number;
  total_xp: number;
  combos_count: number;
  chains_count: number;
  realm_radar: RealmMasteryRadarItem[];
  weakest_realm: { key: string; name: string };
  recommendations: {
    next_skill: { code: string; name: string; realm_name: string; tagline: string; reason: string };
    next_combo: { codes: string[]; names: string[]; suggested_name: string; reason: string };
    next_chain: { preset_key: string; name: string; codes: string[]; tagline: string; reason: string };
  };
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface SkillChainPlan {
  schema_version: string;
  goal: string;
  preset_used: string | null;
  template_used?: { template_id: string; name: string } | null;
  max_steps: number;
  step_count: number;
  steps: SkillChainPlanStep[];
  available_presets: SkillChainPreset[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface SkillChainStepReceipt {
  step_index: number;
  code: string;
  name: string;
  realm_name: string;
  engine: string;
  reason: string;
  cast_id: string;
  elapsed_ms: number;
  mastery_level: number;
  summary: string;
  wav_rel_path?: string | null;
  audio_id?: string | null;
  film_id?: string | null;
}

export interface SkillChainRun {
  schema_version: string;
  chain_id: string;
  created_at: string;
  goal: string;
  preset_used: string | null;
  template_used?: { template_id: string; name: string } | null;
  language: string;
  step_count: number;
  skill_codes: string[];
  skill_names: string[];
  steps: SkillChainStepReceipt[];
  carried_film_id?: string | null;
  primary_audio_id?: string | null;
  primary_wav_rel_path?: string | null;
  gpu_stage_receipt?: {
    auto_wan21_stage: boolean;
    recommended_tier: string;
    carried_film_id: string | null;
    wan21_workflow_file: string | null;
    primary_wav_rel_path: string | null;
    wan21_ready: boolean;
  } | null;
  report_rel_path: string;
  manifest_rel_path?: string;
  manifest_sha256: string;
  elapsed_ms: number;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface SkillArenaArmSummary {
  label: string;
  chain_id: string;
  skill_codes: string[];
  skill_names: string[];
  elapsed_ms: number;
  primary_audio_id?: string | null;
  primary_wav_rel_path?: string | null;
  report_rel_path: string;
  score: {
    total_score: number;
    dimensions: {
      asset_completeness: number;
      realm_diversity: number;
      execution_efficiency: number;
      sovereign_integrity: number;
    };
    distinct_realms: number;
    distinct_engines: number;
    has_wav: boolean;
    has_film: boolean;
  };
}

export interface SkillChainArenaRun {
  schema_version: string;
  arena_id: string;
  created_at: string;
  goal: string;
  language: string;
  winner_arm: "A" | "B";
  score_delta: number;
  winning_codes: string[];
  winning_names: string[];
  arm_a: SkillArenaArmSummary;
  arm_b: SkillArenaArmSummary;
  verdict_rel_path: string;
  manifest_rel_path?: string;
  arena_sha256: string;
  elapsed_ms: number;
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export interface Skill72PortablePack {
  schema_version: string;
  pack_id: string;
  label: string;
  created_at: string;
  combos_count: number;
  templates_count: number;
  custom_materials_count?: number;
  elixirs_count?: number;
  mixes_count?: number;
  json_rel_path: string;
  zip_rel_path: string;
  zip_bytes: number;
  pack_sha256: string;
  zip_sha256: string;
  secrets_excluded: boolean;
  user_track_excluded: boolean;
}

export interface Skill72GrimoireReceipt {
  schema_version: string;
  grimoire_id: string;
  title: string;
  created_at: string;
  html_rel_path: string;
  latest_rel_path: string;
  html_bytes: number;
  html_sha256: string;
  skills_count: number;
  combos_count: number;
  templates_count: number;
  arenas_count: number;
  chains_count: number;
  offline_zero_cdn: boolean;
  secrets_excluded: boolean;
}

export interface SpiritMaterialItem {
  code: string;
  name: string;
  grade: string;
  element: string;
  realm_key: string;
  aura_power: number;
  sonic_freq_hz: number;
  visual_palette: string;
  vitality_note: string;
  creative_hook: string;
  unlocked?: boolean;
  custom?: boolean;
  material_sha256?: string;
}

export interface SpiritTideReceipt {
  tide_id: string;
  created_at: string;
  tide_name: string;
  spirit_tide_index: number;
  material_code: string;
  material_name: string;
  material_grade: string;
  material_element: string;
  aura_power: number;
  vitality_note: string;
  visual_palette: string;
  creative_hook: string;
  focus: string;
  resonant_skill_code: string;
  resonant_skill_name: string;
  audio_id: string;
  wav_rel_path: string;
  brief_rel_path: string;
  manifest_sha256: string;
  audio?: { channels: number; sample_rate: number; duration_sec: number; bytes: number; sha256: string };
}

export interface Series72EpisodeItem {
  episode: number;
  arc_label: string;
  material_code: string;
  material_name: string;
  material_grade: string;
  visual_palette: string;
  vitality_note: string;
  skill_codes: string[];
  steps: Array<{ code: string; name: string; summary: string }>;
  continuity_bridge: string;
}

export interface Series72ScheduleRun {
  series_id: string;
  title: string;
  created_at: string;
  episodes_count: number;
  total_skill_casts: number;
  bible_rel_path: string;
  manifest_sha256: string;
  elapsed_ms: number;
  episodes: Series72EpisodeItem[];
}

export interface SpiritElixirReceipt {
  elixir_id: string;
  fingerprint: string;
  name: string;
  grade: string;
  created_at: string;
  material_codes: string[];
  material_names: string[];
  elements: string[];
  elixir_power: number;
  skill_code: string;
  skill_name: string;
  blended_palette: string;
  vitality_thesis: string;
  intent: string;
  audio_id: string;
  wav_rel_path: string;
  formula_rel_path: string;
  manifest_sha256: string;
  elapsed_ms: number;
  film?: {
    film_id?: string;
    title?: string;
    rel_dir?: string;
    resolved_vram_tier?: string;
    storyboard_count?: number;
    has_mp4?: boolean;
  } | null;
}

export interface SpiritElixirWan21Receipt {
  dispatch_id: string;
  created_at: string;
  elixir_id: string;
  elixir_name: string;
  elixir_grade: string;
  material_codes: string[];
  material_names: string[];
  skill_code: string;
  skill_name: string;
  resolved_tier: string;
  recommended_tier: string;
  execute_live: boolean;
  comfyui_status: string;
  submitted: boolean;
  workflow_file: string;
  linked_film_id?: string | null;
  wan_prompt: string;
  brief_rel_path: string;
  manifest_sha256: string;
  elapsed_ms: number;
}

export interface SpiritMilestoneItem {
  code: string;
  name: string;
  tier: string;
  icon: string;
  description: string;
  metric: string;
  current_value: number;
  target_value: number;
  progress_pct: number;
  reward_spirit_power: number;
  unlocked: boolean;
}

export interface SpiritMilestonesSnapshot {
  schema_version: string;
  generated_at: string;
  unlocked_count: number;
  total_count: number;
  completion_pct: number;
  bonus_spirit_power: number;
  wan21_dispatches_count: number;
  next_milestone: SpiritMilestoneItem | null;
  items: SpiritMilestoneItem[];
  recent_wan21_dispatches: SpiritElixirWan21Receipt[];
}

export interface SpiritOracleCard {
  oracle_id?: string;
  oracle_date: string;
  drawn_at?: string;
  seed: string;
  omen: string;
  active_tide_name: string;
  primary_material: SpiritMaterialItem;
  triad_material_codes: string[];
  triad_material_names: string[];
  skill_codes: string[];
  skills: Array<{ code: string; name: string; realm: string; tagline: string }>;
  creative_lens: string;
  blended_palette: string;
  suggested_topic: string;
}

export interface NinePalaceSymphonyStage {
  stage: number;
  name: string;
  status: string;
  detail: string;
}

export interface NinePalaceSymphonyReceipt {
  symphony_id: string;
  created_at: string;
  topic: string;
  omen: string;
  material_codes: string[];
  skill_codes: string[];
  combo_name?: string;
  tide_audio_id?: string;
  elixir_id?: string;
  elixir_name?: string;
  elixir_grade?: string;
  elixir_audio_id?: string;
  film?: { film_id?: string; rel_dir?: string; storyboard_count?: number; has_mp4?: boolean } | null;
  wan21_tier?: string;
  wan21_status?: string;
  wan21_workflow_file?: string;
  publish_pack?: {
    pack_id?: string;
    status?: string;
    platforms_count?: number;
    rel_dir?: string;
    manifest_sha256?: string;
    auto_published?: boolean;
  } | null;
  grimoire_rel_path?: string;
  grimoire_sha256?: string;
  report_rel_path: string;
  stages: NinePalaceSymphonyStage[];
  manifest_sha256: string;
  elapsed_ms: number;
}

export interface Soul72ReleaseZipReceipt {
  zip_id: string;
  created_at: string;
  source_kind: string;
  source_id: string;
  label: string;
  filename: string;
  rel_path: string;
  size_bytes: number;
  files_count: number;
  zip_sha256: string;
  secret_free?: boolean;
  user_track_excluded?: boolean;
  elapsed_ms?: number;
}

export interface SeriesNinePalaceEpisodeReceipt {
  episode: number;
  topic: string;
  material_codes: string[];
  material_names: string[];
  skill_codes: string[];
  combo_name?: string;
  tide_audio_id?: string;
  elixir_id?: string;
  elixir_name?: string;
  elixir_grade?: string;
  elixir_audio_id?: string;
  film?: { film_id?: string; rel_dir?: string; storyboard_count?: number; has_mp4?: boolean } | null;
  wan21_tier?: string;
  wan21_workflow_file?: string;
  publish_pack?: {
    pack_id?: string;
    status?: string;
    platforms_count?: number;
    rel_dir?: string;
    manifest_sha256?: string;
    auto_published?: boolean;
  } | null;
  continuity_from: string;
  continuity_to: string;
}

export interface SeriesNinePalaceBatchReceipt {
  batch_id: string;
  created_at: string;
  series_title: string;
  episodes_count: number;
  episodes: SeriesNinePalaceEpisodeReceipt[];
  bible_rel_path: string;
  grimoire_rel_path?: string;
  release_zip?: Soul72ReleaseZipReceipt | null;
  all_publish_packs_manual_only?: boolean;
  manifest_sha256: string;
  elapsed_ms: number;
}

export interface MixFilmBridgeReceipt {
  schema_version?: string;
  bridge_id: string;
  created_at: string;
  title: string;
  mix_id: string;
  mix_title: string;
  material_codes: string[];
  material_names: string[];
  synergy_score: number;
  skill_code: string;
  skill_name: string;
  source_wav_rel_path: string;
  film: {
    film_id?: string;
    title?: string;
    rel_dir?: string;
    resolved_vram_tier?: string;
    storyboard_count?: number;
    has_mp4?: boolean;
  };
  brief_rel_path: string;
  bridge_sha256: string;
}

export interface SeriesBranchEpisodeReceipt {
  episode: number;
  topic: string;
  material_codes: string[];
  material_names: string[];
  skill_codes: string[];
  combo_name?: string;
  mix_id?: string;
  mix_synergy?: number;
  mix_audio_id?: string;
  publish_pack?: {
    pack_id?: string;
    status?: string;
    platforms_count?: number;
    rel_dir?: string;
    manifest_sha256?: string;
    auto_published?: boolean;
  } | null;
  continuity_from?: string;
  cliffhanger_hook?: string;
}

export interface SeriesBranchReceipt {
  schema_version?: string;
  branch_id: string;
  parent_batch_id: string;
  parent_title: string;
  created_at: string;
  branch_title: string;
  branch_twist: string;
  inherited_hook: string;
  episodes_count: number;
  episodes: SeriesBranchEpisodeReceipt[];
  bible_rel_path: string;
  release_zip?: Soul72ReleaseZipReceipt | null;
  all_publish_packs_manual_only?: boolean;
  elapsed_ms: number;
  branch_sha256: string;
}

export interface BranchWan21WorkflowItem {
  episode: number;
  topic: string;
  material_codes: string[];
  skill_codes: string[];
  workflow_file: string;
  bytes: number;
  sha256: string;
}

export interface BranchWan21BatchReceipt {
  schema_version?: string;
  batch_id: string;
  created_at: string;
  branch_id: string;
  branch_title: string;
  parent_batch_id: string;
  resolved_tier: string;
  resolution: string;
  frames: number;
  workflows_count: number;
  workflows: BranchWan21WorkflowItem[];
  brief_rel_path: string;
  offline_export_only: boolean;
  elapsed_ms: number;
  manifest_sha256: string;
}

export interface GenealogyNodeSummary {
  node_id: string;
  node_kind: "series" | "branch" | "wan21" | string;
  parent_id: string;
  title: string;
  label: string;
  meta: string;
  sha256_prefix?: string;
}

export interface SeriesOmnibusZipReceipt {
  schema_version?: string;
  omnibus_id: string;
  zip_id: string;
  filename: string;
  zip_rel_path: string;
  label: string;
  parent_batch_id: string;
  parent_title: string;
  created_at: string;
  branches_count: number;
  wan21_batches_count: number;
  wan21_workflows_count: number;
  files_count: number;
  size_bytes: number;
  zip_sha256: string;
  include_audio: boolean;
  secret_free: boolean;
  verified_all_entries: boolean;
  publish_mode: string;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface GenealogyNodeInspection {
  api_version?: 1;
  ok: boolean;
  node_id: string;
  node_kind: "series" | "branch" | "wan21" | string;
  kind_label: string;
  title: string;
  created_at: string;
  parent_id: string;
  parent_title: string;
  root_series_id: string;
  summary: string;
  sha256: string;
  brief_rel_path: string;
  offline_export_only: boolean;
  human_publish_gate: string;
  material_codes?: string[];
  skill_codes?: string[];
  release_zip?: Soul72ReleaseZipReceipt | null;
  episodes: Array<{
    episode: number;
    topic: string;
    material_codes: string[];
    skill_codes: string[];
    audio_id?: string;
    publish_pack_id?: string;
    publish_mode?: string;
  }>;
  workflows: BranchWan21WorkflowItem[];
  children: Array<{ node_id: string; node_kind: string; label: string }>;
  related_omnibus: SeriesOmnibusZipReceipt[];
}

export interface FiveElementPrescription {
  api_version?: 1;
  ok: boolean;
  generated_at: string;
  root_element: string;
  goal: string;
  active_tide_name: string;
  synergy_score: number;
  total_aura_power: number;
  elements_sequence: string[];
  element_cycle_narrative: string;
  recommended_mix_style: "vitality_chord" | "tide_ripple" | "astral_drone" | string;
  material_codes: string[];
  material_names: string[];
  materials: Array<{
    code: string;
    name: string;
    element: string;
    grade: string;
    aura_power: number;
    sonic_freq_hz: number;
    custom: boolean;
  }>;
  skill_codes: string[];
  skill_names: string[];
  harmonic_freqs_hz: number[];
  blended_palette: string;
  elixir_name_suggestion: string;
  mix_title_suggestion: string;
}

export interface AppliedPrescriptionReceipt {
  prescription_id: string;
  created_at: string;
  root_element: string;
  goal: string;
  synergy_score: number;
  element_cycle_narrative: string;
  material_codes: string[];
  material_names: string[];
  skill_codes: string[];
  skill_names: string[];
  recommended_mix_style: string;
  mix_id: string;
  audio_id: string;
  wav_rel_path: string;
  mix_sha256: string;
  elapsed_ms: number;
}

export interface OmnibusImportReceipt {
  import_id: string;
  imported_at: string;
  filename: string;
  size_bytes: number;
  zip_sha256: string;
  restore_rel_dir: string;
  verified_entries_count: number;
  secret_free: boolean;
  verified_all_entries: boolean;
  restored_series_count: number;
  restored_branches_count: number;
  restored_wan21_count: number;
  skipped_duplicates_count: number;
  publish_mode: string;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface PrescriptionDualBridgeReceipt {
  bridge_id: string;
  created_at: string;
  title: string;
  prescription_id: string;
  mix_id: string;
  root_element: string;
  synergy_score: number;
  element_cycle_narrative: string;
  material_codes: string[];
  material_names: string[];
  skill_codes: string[];
  skill_names: string[];
  blended_palette: string;
  film_bridge_id: string;
  film_id: string;
  film_rel_path: string;
  wan21_workflow_rel_path: string;
  wan21_workflow_sha256: string;
  wan21_tier: string;
  manifest_rel_path: string;
  manifest_sha256: string;
  markdown_rel_path: string;
  offline_export_only: boolean;
  publish_mode: string;
  elapsed_ms: number;
}

export interface OmnibusDiffAudit {
  ok: boolean;
  audited_at: string;
  read_only: boolean;
  filename: string;
  size_bytes: number;
  zip_sha256: string;
  safe_to_import: boolean;
  secret_free: boolean;
  verified_all_entries: boolean;
  verified_entries_count: number;
  rejected_entries: string[];
  new_series: Array<{ id: string; title: string }>;
  duplicate_series: Array<{ id: string; title: string }>;
  new_branches: Array<{ id: string; title: string }>;
  duplicate_branches: Array<{ id: string; title: string }>;
  new_wan21_batches: Array<{ id: string; title: string }>;
  duplicate_wan21_batches: Array<{ id: string; title: string }>;
  would_restore_total: number;
  would_skip_total: number;
  publish_mode: string;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface PrescriptionBridgeZipReceipt {
  zip_id: string;
  created_at: string;
  bridge_id: string;
  prescription_id: string;
  title: string;
  label: string;
  element_cycle_narrative: string;
  material_codes: string[];
  skill_codes: string[];
  filename: string;
  zip_rel_path: string;
  size_bytes: number;
  files_count: number;
  included_audio: boolean;
  zip_sha256: string;
  secret_free: boolean;
  offline_export_only: boolean;
  publish_mode: string;
  elapsed_ms: number;
}

export interface SpiritStarMapElement {
  element: string;
  label: string;
  color: string;
  x: number;
  y: number;
  materials_count: number;
  custom_materials_count: number;
  prescriptions_count: number;
  bridges_count: number;
  mix_hits: number;
  energy: number;
  is_active_tide: boolean;
}

export interface SpiritStarMapResponse {
  ok: boolean;
  realm_name: string;
  spirit_power: number;
  awakened_skills: number;
  active_tide_element: string;
  active_tide_name: string;
  total_materials: number;
  total_bridges: number;
  total_bridge_zips: number;
  elements: SpiritStarMapElement[];
  svg: string;
  zero_cdn: boolean;
}

export interface BridgeZipDiffAudit {
  ok: boolean;
  audited_at: string;
  read_only: boolean;
  filename: string;
  size_bytes: number;
  zip_sha256: string;
  safe_to_import: boolean;
  secret_free: boolean;
  verified_all_entries: boolean;
  verified_entries_count: number;
  rejected_entries: string[];
  new_bridges: Array<{ id: string; title: string }>;
  duplicate_bridges: Array<{ id: string; title: string }>;
  new_prescriptions: Array<{ id: string; title: string }>;
  duplicate_prescriptions: Array<{ id: string; title: string }>;
  new_films: Array<{ id: string; title: string }>;
  duplicate_films: Array<{ id: string; title: string }>;
  would_restore_total: number;
  would_skip_total: number;
  publish_mode: string;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface BridgeZipImportReceipt {
  import_id: string;
  imported_at: string;
  filename: string;
  size_bytes: number;
  zip_sha256: string;
  restore_rel_dir: string;
  verified_entries_count: number;
  secret_free: boolean;
  verified_all_entries: boolean;
  restored_bridges_count: number;
  restored_prescriptions_count: number;
  restored_films_count: number;
  skipped_duplicates_count: number;
  publish_mode: string;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface SpiritAlmanacReceipt {
  almanac_id: string;
  created_at: string;
  title: string;
  realm_name: string;
  spirit_power_snapshot: number;
  awakened_skills: number;
  materials_count: number;
  custom_materials_count: number;
  bridges_count: number;
  bridge_zips_count: number;
  omnibus_zips_count: number;
  markdown_rel_path: string;
  markdown_sha256: string;
  markdown_bytes: number;
  manifest_rel_path: string;
  manifest_sha256: string;
  secret_free: boolean;
  offline_export_only: boolean;
  publish_mode: string;
  elapsed_ms: number;
}

export interface StarMapSnapshotItem {
  snapshot_id: string;
  created_at: string;
  label: string;
  realm_name: string;
  spirit_power: number;
  awakened_skills: number;
  active_tide_element: string;
  dominant_element: string;
  energies: Record<string, number>;
  elapsed_ms?: number;
}

export interface StarMapElementDelta {
  element: string;
  label: string;
  color: string;
  current: number;
  previous: number;
  delta: number;
}

export interface StarMapEvolutionPayload {
  ok: boolean;
  zero_cdn: boolean;
  snapshots_count: number;
  snapshots: StarMapSnapshotItem[];
  deltas: StarMapElementDelta[];
  top_rising_element: StarMapElementDelta;
  spirit_power_delta: number;
  svg: string;
  svg_bytes: number;
}

export interface AlmanacHtmlEditionReceipt {
  edition_id: string;
  created_at: string;
  title: string;
  realm_name: string;
  spirit_power_snapshot: number;
  html_rel_path: string;
  html_sha256: string;
  html_bytes: number;
  manifest_rel_path: string;
  manifest_sha256: string;
  zip_id: string;
  zip_rel_path: string;
  zip_sha256: string;
  zip_size_bytes: number;
  zip_files_count: number;
  zero_cdn: boolean;
  printable: boolean;
  secret_free: boolean;
  offline_export_only: boolean;
  publish_mode: string;
  elapsed_ms: number;
}

export interface Wan21RenderQcReceipt {
  qc_id: string;
  item_id: string;
  created_at: string;
  sharpness: number;
  motion_stability: number;
  elemental_resonance: number;
  composite_score: number;
  verdict: string;
  notes: string;
  publish_mode: string;
  offline_export_only: boolean;
}

export interface Wan21QueueItem {
  item_id: string;
  source_kind: string;
  title: string;
  created_at: string;
  priority: "high" | "normal" | "low";
  priority_note: string;
  resolution: string;
  quantization: string;
  workflow_rel_path: string;
  vram_fit_score: number;
  qc_score: number | null;
  qc_verdict: string;
  offline_export_only: boolean;
}

export interface Wan21PriorityQueuePayload {
  ok: boolean;
  gpu_budget_gb: number;
  gpu_target: string;
  offline_export_only: boolean;
  auto_start_comfyui: boolean;
  total_items: number;
  high_count: number;
  qc_passed_count: number;
  items: Wan21QueueItem[];
  recent_qc: Wan21RenderQcReceipt[];
}

export interface Wan21QcPublishPromotionReceipt {
  promotion_id: string;
  created_at: string;
  item_id: string;
  title: string;
  qc_score: number;
  qc_verdict: string;
  publish_pack_id: string;
  publish_status: string;
  publish_mode: string;
  markdown_rel_path: string;
  markdown_sha256: string;
  zip_id: string;
  zip_rel_path: string;
  zip_sha256: string;
  zip_size_bytes: number;
  zip_files_count: number;
  secret_free: boolean;
  offline_export_only: boolean;
  elapsed_ms: number;
}

export interface ComboBenchmarkRankRow {
  rank: number;
  combo_id: string;
  name: string;
  source_codes: string[];
  realms: string[];
  elements: string[];
  fingerprint: string;
  realm_diversity: number;
  elemental_vitality_synergy: number;
  mastery_resonance: number;
  production_readiness: number;
  total_score: number;
}

export interface ComboBenchmarkReceipt {
  benchmark_id: string;
  created_at: string;
  goal: string;
  active_tide_element: string;
  contenders_count: number;
  winner_combo_id: string;
  winner_name: string;
  winner_score: number;
  rankings: ComboBenchmarkRankRow[];
  elapsed_ms: number;
}

export interface ComboPackReceipt {
  pack_id?: string;
  import_id?: string;
  direction: "export" | "import";
  created_at: string;
  label: string;
  combos_count?: number;
  imported_count?: number;
  skipped_duplicates_count?: number;
  pack_sha256?: string;
  secret_free: boolean;
}

export interface PublishWaveSlot {
  slot_id: string;
  wave_label: string;
  platform: string;
  platform_label: string;
  pack_id: string;
  topic: string;
  origin: string;
  qc_badge: string;
  day_offset: number;
  target_date: string;
  recommended_window: string;
  vitality_motif: string;
  status: string;
  publish_mode: string;
  human_reviewer?: string;
}

export interface PublishWaveReceipt {
  wave_id: string;
  created_at: string;
  title: string;
  cadence_days: number;
  active_tide_name: string;
  active_tide_element: string;
  sources_count: number;
  slots_count: number;
  signed_ready_count: number;
  pending_count: number;
  slots: PublishWaveSlot[];
  calendar_md_rel_path: string;
  timeline_svg_rel_path: string;
  zip_id: string;
  zip_rel_path: string;
  zip_sha256: string;
  publish_mode: string;
  auto_post_enabled: boolean;
  secret_free: boolean;
}

export interface PublishWaveCalendarPayload {
  ok: boolean;
  waves_count: number;
  latest_wave: PublishWaveReceipt | null;
  waves: PublishWaveReceipt[];
  timeline_svg: string;
  publish_mode: string;
  auto_post_enabled: boolean;
}

export interface UnifiedMigrationBundleReceipt {
  bundle_id: string;
  source_bundle_id?: string;
  direction: "export" | "import";
  created_at: string;
  label: string;
  custom_materials_count?: number;
  custom_combos_count?: number;
  chain_templates_count?: number;
  total_added?: number;
  total_skipped?: number;
  bundle_sha256?: string;
  zip_id?: string;
  secret_free: boolean;
}

export interface UnifiedMigrationDiffPayload {
  ok: boolean;
  read_only: boolean;
  source_bundle_id: string;
  label: string;
  sha256_verified: boolean;
  secret_free: boolean;
  new_materials: string[];
  duplicate_materials: string[];
  new_combos: string[];
  duplicate_combos: string[];
  new_templates: string[];
  duplicate_templates: string[];
  total_will_add: number;
  total_will_skip: number;
}

export interface WaveReleaseSheetReceipt {
  sheet_id: string;
  wave_id: string;
  title: string;
  created_at: string;
  slots_count: number;
  signed_ready_count: number;
  pending_count: number;
  html_rel_path: string;
  html_bytes: number;
  html_sha256: string;
  zip_id?: string;
  zip_rel_path?: string;
  zip_sha256?: string;
  zip_size_bytes?: number;
  zip_files_count?: number;
  zero_cdn: boolean;
  printable: boolean;
  publish_mode: string;
  auto_post_enabled: boolean;
  secret_free: boolean;
}

export interface SovereignZipAuditEntry {
  zip_id: string;
  zip_rel_path: string;
  size_bytes: number;
  entries_count: number;
  manifest_present: boolean;
  manifest_verified: boolean;
  zip_slip_safe: boolean;
  secret_free: boolean;
  issues: string[];
}

export interface SovereignHealthAuditReceipt {
  audit_id: string;
  created_at: string;
  health_score: number;
  grade: string;
  pillars: {
    zip_sha256: number;
    zero_cdn: number;
    secret_free: number;
    ledger_integrity: number;
  };
  zips_scanned_count: number;
  zips_verified_count: number;
  zips_secret_clean_count: number;
  html_scanned_count: number;
  html_zero_cdn_ok_count: number;
  ledgers_scanned_count: number;
  ledgers_clean_count: number;
  zip_audits: SovereignZipAuditEntry[];
  html_audits: Array<{
    label: string;
    rel_path: string;
    bytes: number;
    zero_cdn: boolean;
    non_svg_urls_count: number;
    secret_free: boolean;
  }>;
  issues: string[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
  secret_free: boolean;
}

export interface SovereignHealthPayload {
  ok: boolean;
  audits_count: number;
  latest_audit: SovereignHealthAuditReceipt | null;
  audits: SovereignHealthAuditReceipt[];
  health_svg: string;
}

export interface SpiritAlbumTrackReceipt {
  track_no: number;
  filename: string;
  material_code: string;
  material_name: string;
  material_element: string;
  custom_material: boolean;
  swatch: string;
  skill_code: string;
  skill_name: string;
  base_freq_hz: number;
  duration_secs: number;
  rms_dbfs: number;
  peak_amplitude: number;
  wav_bytes: number;
  wav_sha256: string;
}

export interface SpiritSoundscapeAlbumReceipt {
  album_id: string;
  created_at: string;
  title: string;
  style: string;
  style_label: string;
  tracks_count: number;
  tracks: SpiritAlbumTrackReceipt[];
  total_duration_secs: number;
  master_wav_rel_path: string;
  master_wav_bytes: number;
  master_wav_sha256: string;
  exhibition_html_rel_path: string;
  exhibition_html_bytes: number;
  zip_id?: string;
  zip_sha256?: string;
  zero_cdn: boolean;
  secret_free: boolean;
}

export interface RealmGrowthCheckpointReceipt {
  checkpoint_id: string;
  created_at: string;
  note: string;
  realm_name: string;
  realm_stage: number;
  spirit_power: number;
  spirit_power_delta: number;
  awakened_skills: number;
  awakened_delta: number;
  total_xp: number;
  custom_materials_count: number;
  spirit_albums_count: number;
}

export interface RealmCheckpointHubPayload {
  ok: boolean;
  checkpoints_count: number;
  latest_checkpoint: RealmGrowthCheckpointReceipt | null;
  checkpoints: RealmGrowthCheckpointReceipt[];
  delta_svg: string;
}

export interface CultivationRealmState {
  schema_version: string;
  generated_at: string;
  spirit_power: number;
  total_xp: number;
  awakened_skills: number;
  current_realm: { stage: number; name: string; min_power: number; aura_color: string; motto: string };
  next_realm: { stage: number; name: string; min_power: number; aura_color: string; motto: string } | null;
  progress_pct: number;
  power_to_next: number;
  active_tide: {
    key: string;
    name: string;
    element: string;
    boost_material: string;
    vitality_phrase: string;
    spirit_tide_index: number;
  };
  unlocked_materials_count: number;
  total_materials_count: number;
  custom_materials_count?: number;
  materials: SpiritMaterialItem[];
  recent_tides: SpiritTideReceipt[];
  recent_series: Series72ScheduleRun[];
  recent_elixirs?: SpiritElixirReceipt[];
  recent_wan21_dispatches?: SpiritElixirWan21Receipt[];
  wan21_dispatches_count?: number;
  recent_grand_symphonies?: NinePalaceSymphonyReceipt[];
  grand_symphonies_count?: number;
  recent_release_zips?: Soul72ReleaseZipReceipt[];
  release_zips_count?: number;
  recent_series_symphonies?: SeriesNinePalaceBatchReceipt[];
  series_symphonies_count?: number;
  recent_spirit_mixes?: SpiritMaterialMixReceipt[];
  spirit_mixes_count?: number;
  recent_mix_films?: MixFilmBridgeReceipt[];
  mix_films_count?: number;
  recent_series_branches?: SeriesBranchReceipt[];
  series_branches_count?: number;
  recent_branch_wan21_batches?: BranchWan21BatchReceipt[];
  branch_wan21_batches_count?: number;
  recent_omnibus_zips?: SeriesOmnibusZipReceipt[];
  omnibus_zips_count?: number;
  recent_prescriptions?: AppliedPrescriptionReceipt[];
  prescriptions_count?: number;
  recent_omnibus_imports?: OmnibusImportReceipt[];
  omnibus_imports_count?: number;
  recent_prescription_bridges?: PrescriptionDualBridgeReceipt[];
  prescription_bridges_count?: number;
  recent_bridge_zips?: PrescriptionBridgeZipReceipt[];
  bridge_zips_count?: number;
  recent_bridge_zip_imports?: BridgeZipImportReceipt[];
  bridge_zip_imports_count?: number;
  recent_almanacs?: SpiritAlmanacReceipt[];
  almanacs_count?: number;
  recent_starmap_snapshots?: StarMapSnapshotItem[];
  starmap_snapshots_count?: number;
  recent_almanac_html_editions?: AlmanacHtmlEditionReceipt[];
  almanac_html_editions_count?: number;
  recent_wan21_qc?: Wan21RenderQcReceipt[];
  wan21_qc_count?: number;
  recent_qc_promotions?: Wan21QcPublishPromotionReceipt[];
  qc_promotions_count?: number;
  recent_combo_benchmarks?: ComboBenchmarkReceipt[];
  combo_benchmarks_count?: number;
  recent_combo_packs?: ComboPackReceipt[];
  combo_packs_count?: number;
  recent_publish_waves?: PublishWaveReceipt[];
  publish_waves_count?: number;
  recent_migration_bundles?: UnifiedMigrationBundleReceipt[];
  migration_bundles_count?: number;
  recent_wave_sheets?: WaveReleaseSheetReceipt[];
  wave_sheets_count?: number;
  recent_health_audits?: SovereignHealthAuditReceipt[];
  health_audits_count?: number;
  recent_spirit_albums?: SpiritSoundscapeAlbumReceipt[];
  spirit_albums_count?: number;
  recent_realm_checkpoints?: RealmGrowthCheckpointReceipt[];
  realm_checkpoints_count?: number;
}

export interface Soul72SkillsSnapshot {
  schema_version: string;
  generated_at: string;
  total_transformations: number;
  realms: TransformationRealm[];
  swarm_roles: Array<{ id: string; name: string; accent: string; duty: string }>;
  chain_presets?: SkillChainPreset[];
  chain_templates?: SkillChainTemplate[];
  recent_arenas?: SkillChainArenaRun[];
  recent_packs?: Skill72PortablePack[];
  latest_grimoire?: Skill72GrimoireReceipt | null;
  evolution_radar?: Skill72EvolutionRadar;
  cultivation_realm?: CultivationRealmState;
  milestones?: SpiritMilestonesSnapshot;
  daily_oracle?: SpiritOracleCard;
  recent_tides?: SpiritTideReceipt[];
  recent_series?: Series72ScheduleRun[];
  recent_elixirs?: SpiritElixirReceipt[];
  recent_wan21_dispatches?: SpiritElixirWan21Receipt[];
  recent_grand_symphonies?: NinePalaceSymphonyReceipt[];
  recent_release_zips?: Soul72ReleaseZipReceipt[];
  recent_series_symphonies?: SeriesNinePalaceBatchReceipt[];
  recent_spirit_mixes?: SpiritMaterialMixReceipt[];
  recent_mix_films?: MixFilmBridgeReceipt[];
  recent_series_branches?: SeriesBranchReceipt[];
  recent_branch_wan21_batches?: BranchWan21BatchReceipt[];
  recent_omnibus_zips?: SeriesOmnibusZipReceipt[];
  recent_prescriptions?: AppliedPrescriptionReceipt[];
  recent_omnibus_imports?: OmnibusImportReceipt[];
  recent_prescription_bridges?: PrescriptionDualBridgeReceipt[];
  recent_bridge_zips?: PrescriptionBridgeZipReceipt[];
  recent_bridge_zip_imports?: BridgeZipImportReceipt[];
  recent_almanacs?: SpiritAlmanacReceipt[];
  recent_starmap_snapshots?: StarMapSnapshotItem[];
  starmap_evolution_svg?: string;
  starmap_deltas?: StarMapElementDelta[];
  recent_almanac_html_editions?: AlmanacHtmlEditionReceipt[];
  recent_qc_promotions?: Wan21QcPublishPromotionReceipt[];
  recent_combo_benchmarks?: ComboBenchmarkReceipt[];
  recent_combo_packs?: ComboPackReceipt[];
  publish_wave_calendar?: PublishWaveCalendarPayload;
  recent_publish_waves?: PublishWaveReceipt[];
  recent_migration_bundles?: UnifiedMigrationBundleReceipt[];
  recent_wave_sheets?: WaveReleaseSheetReceipt[];
  sovereign_health?: SovereignHealthPayload;
  recent_spirit_albums?: SpiritSoundscapeAlbumReceipt[];
  realm_checkpoint_hub?: RealmCheckpointHubPayload;
  wan21_priority_queue?: Wan21PriorityQueuePayload;
  starmap_svg?: string;
  starmap_elements?: SpiritStarMapElement[];
  element_prescription?: FiveElementPrescription;
  genealogy_svg?: string;
  genealogy_nodes?: GenealogyNodeSummary[];
  signoff_ledger?: FourPlatformSignoffLedger;
  summary: {
    total_skills: number;
    realms_count: number;
    awakened_skills: number;
    total_xp: number;
    custom_combos_count: number;
    recent_casts_count: number;
    swarms_count: number;
    chains_count?: number;
    templates_count?: number;
    arenas_count?: number;
    packs_count?: number;
    grimoires_count?: number;
    spirit_power?: number;
    cultivation_realm_name?: string;
    tides_count?: number;
    series_count?: number;
    elixirs_count?: number;
    wan21_dispatches_count?: number;
    grand_symphonies_count?: number;
    release_zips_count?: number;
    series_symphonies_count?: number;
    spirit_mixes_count?: number;
    mix_films_count?: number;
    series_branches_count?: number;
    branch_wan21_batches_count?: number;
    milestones_unlocked?: number;
    milestones_total?: number;
  };
  skills: TransformationSkill[];
  combos: TransformationCombo[];
  recent_casts: TransformationCastReceipt[];
  recent_swarms: CreativeSwarmRun[];
  recent_chains?: SkillChainRun[];
  protected_surfaces_locked: boolean;
  user_track_mutated: boolean;
}

export async function fetchSoul72Skills(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  skills72: Soul72SkillsSnapshot;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-skills`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72Audio(
  baseUrl: string,
  token: string,
  audioId: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  audio_id: string;
  bytes: number;
  mime: string;
  data_url: string;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-audio?audio_id=${encodeURIComponent(audioId)}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoul72Swarm(
  baseUrl: string,
  token: string,
  payload: { topic?: string; skill_codes?: string[]; language?: string; auto_produce_audio?: boolean },
  onAgent: (agent: CreativeSwarmAgent) => void,
): Promise<{ swarm: CreativeSwarmRun }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-swarm-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let donePayload: { swarm: CreativeSwarmRun } | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let evName = "";
      let dataLine = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
      }
      if (!dataLine) continue;
      const parsed = safeParseSseJson(dataLine);
      if (!parsed) continue;
      if (evName === "agent" && parsed.agent) {
        onAgent(parsed.agent as CreativeSwarmAgent);
      } else if (evName === "done" && parsed.swarm) {
        donePayload = { swarm: parsed.swarm as CreativeSwarmRun };
      } else if (evName === "error") {
        throw new Error(String(parsed.error || "72-swarm stream error"));
      }
    }
  }
  if (!donePayload) throw new Error("72-swarm stream ended without done event");
  return donePayload;
}

export async function fetchSoul72ChainPlan(
  baseUrl: string,
  token: string,
  params: { goal?: string; preset?: string; template_id?: string; codes?: string[]; max_steps?: number },
): Promise<{
  api_version: 1;
  ok: boolean;
  plan: SkillChainPlan;
}> {
  const qs = new URLSearchParams();
  if (params.goal) qs.set("goal", params.goal);
  if (params.preset) qs.set("preset", params.preset);
  if (params.template_id) qs.set("template_id", params.template_id);
  if (params.codes?.length) qs.set("codes", params.codes.join(","));
  if (params.max_steps) qs.set("max_steps", String(params.max_steps));
  const res = await fetch(`${baseUrl}/api/v1/soul/72-chain-plan?${qs.toString()}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoul72Chain(
  baseUrl: string,
  token: string,
  payload: {
    goal?: string;
    preset?: string;
    template_id?: string;
    codes?: string[];
    max_steps?: number;
    language?: string;
    auto_wan21_stage?: boolean;
  },
  callbacks: {
    onPlan?: (plan: SkillChainPlan) => void;
    onStep?: (step: SkillChainStepReceipt) => void;
  },
): Promise<{ chain: SkillChainRun }> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-chain-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let donePayload: { chain: SkillChainRun } | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let evName = "";
      let dataLine = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
      }
      if (!dataLine) continue;
      const parsed = safeParseSseJson(dataLine);
      if (!parsed) continue;
      if (evName === "plan" && parsed.plan) {
        callbacks.onPlan?.(parsed.plan as SkillChainPlan);
      } else if (evName === "step" && parsed.step) {
        callbacks.onStep?.(parsed.step as SkillChainStepReceipt);
      } else if (evName === "done" && parsed.chain) {
        donePayload = { chain: parsed.chain as SkillChainRun };
      } else if (evName === "error") {
        throw new Error(String(parsed.error || "72-chain stream error"));
      }
    }
  }
  if (!donePayload) throw new Error("72-chain stream ended without done event");
  return donePayload;
}

export async function fetchSoul72GrimoireHtml(
  baseUrl: string,
  token: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  exists: boolean;
  html: string;
  html_bytes?: number;
  grimoire?: Skill72GrimoireReceipt | null;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-grimoire-html`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoul72GrandSymphony(
  baseUrl: string,
  token: string,
  payload: {
    topic?: string;
    material_codes?: string[];
    skill_codes?: string[];
    auto_render_film?: boolean;
    execute_live_wan21?: boolean;
    language?: string;
  },
  callbacks: {
    onStage?: (stage: NinePalaceSymphonyStage) => void;
  },
): Promise<{
  symphony: NinePalaceSymphonyReceipt;
  cultivation_realm?: CultivationRealmState;
  milestones?: SpiritMilestonesSnapshot;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-grand-symphony-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let donePayload: {
    symphony: NinePalaceSymphonyReceipt;
    cultivation_realm?: CultivationRealmState;
    milestones?: SpiritMilestonesSnapshot;
  } | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let evName = "";
      let dataLine = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
      }
      if (!dataLine) continue;
      const parsed = safeParseSseJson(dataLine);
      if (!parsed) continue;
      if (evName === "stage" && parsed.stage) {
        callbacks.onStage?.(parsed.stage as NinePalaceSymphonyStage);
      } else if (evName === "done" && parsed.symphony) {
        donePayload = {
          symphony: parsed.symphony as NinePalaceSymphonyReceipt,
          cultivation_realm: parsed.cultivation_realm as CultivationRealmState | undefined,
          milestones: parsed.milestones as SpiritMilestonesSnapshot | undefined,
        };
      } else if (evName === "error") {
        throw new Error(String(parsed.error || "72-grand-symphony stream error"));
      }
    }
  }
  if (!donePayload) throw new Error("72-grand-symphony stream ended without done event");
  return donePayload;
}

export async function fetchSoul72ReleaseZipDownload(
  baseUrl: string,
  token: string,
  zipId: string,
): Promise<{
  api_version: 1;
  ok: boolean;
  zip_id: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  mime: string;
  data_url: string;
}> {
  const q = encodeURIComponent(zipId);
  const res = await fetch(`${baseUrl}/api/v1/soul/72-release-zip?zip_id=${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoul72SeriesSymphony(
  baseUrl: string,
  token: string,
  payload: {
    series_title?: string;
    episodes?: number;
    auto_render_film?: boolean;
    auto_package_zip?: boolean;
    language?: string;
  },
  callbacks: {
    onEpisode?: (episode: SeriesNinePalaceEpisodeReceipt) => void;
  },
): Promise<{
  series_batch: SeriesNinePalaceBatchReceipt;
  release_zip?: Soul72ReleaseZipReceipt | null;
  cultivation_realm?: CultivationRealmState;
  milestones?: SpiritMilestonesSnapshot;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-series-symphony-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let donePayload: {
    series_batch: SeriesNinePalaceBatchReceipt;
    release_zip?: Soul72ReleaseZipReceipt | null;
    cultivation_realm?: CultivationRealmState;
    milestones?: SpiritMilestonesSnapshot;
  } | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      let evName = "";
      let dataLine = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
      }
      if (!dataLine) continue;
      const parsed = safeParseSseJson(dataLine);
      if (!parsed) continue;
      if (evName === "episode" && parsed.episode) {
        callbacks.onEpisode?.(parsed.episode as SeriesNinePalaceEpisodeReceipt);
      } else if (evName === "done" && parsed.series_batch) {
        donePayload = {
          series_batch: parsed.series_batch as SeriesNinePalaceBatchReceipt,
          release_zip: parsed.release_zip as Soul72ReleaseZipReceipt | null | undefined,
          cultivation_realm: parsed.cultivation_realm as CultivationRealmState | undefined,
          milestones: parsed.milestones as SpiritMilestonesSnapshot | undefined,
        };
      } else if (evName === "error") {
        throw new Error(String(parsed.error || "72-series-symphony stream error"));
      }
    }
  }
  if (!donePayload) throw new Error("72-series-symphony stream ended without done event");
  return donePayload;
}

export interface ReleaseZipManifestEntry {
  arcname: string;
  size_bytes: number;
  compressed_bytes: number;
  sha256: string;
  manifest_verified: boolean;
}

export interface ReleaseZipManifestInspection {
  api_version?: 1;
  ok: boolean;
  zip_id: string;
  filename: string;
  size_bytes: number;
  zip_sha256: string;
  secret_free: boolean;
  verified_all_entries: boolean;
  entries_count: number;
  manifest_meta?: {
    source_kind?: string;
    source_id?: string;
    label?: string;
    created_at?: string;
    publish_mode?: string;
    user_track_excluded?: boolean;
  };
  entries: ReleaseZipManifestEntry[];
}

export interface MaterialSoundscapePreview {
  api_version?: 1;
  ok: boolean;
  material: SpiritMaterialItem;
  audio_id: string;
  wav_rel_path: string;
  audio: { channels: number; sample_rate: number; duration_sec: number; bytes: number; sha256: string };
  mime: string;
  data_url: string;
}

export async function fetchSoul72ReleaseZipManifest(
  baseUrl: string,
  token: string,
  zipId: string,
): Promise<ReleaseZipManifestInspection> {
  const q = encodeURIComponent(zipId);
  const res = await fetch(`${baseUrl}/api/v1/soul/72-release-zip-manifest?zip_id=${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72MaterialPreview(
  baseUrl: string,
  token: string,
  code: string,
): Promise<MaterialSoundscapePreview> {
  const q = encodeURIComponent(code);
  const res = await fetch(`${baseUrl}/api/v1/soul/72-material-preview?code=${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72GenealogySvg(
  baseUrl: string,
  token: string,
): Promise<{
  api_version?: 1;
  ok: boolean;
  parents_count: number;
  branches_count: number;
  wan21_batches_count: number;
  omnibus_zips_count?: number;
  nodes?: GenealogyNodeSummary[];
  svg: string;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-genealogy-svg`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72GenealogyNode(
  baseUrl: string,
  token: string,
  nodeId: string,
  nodeKind = "",
): Promise<GenealogyNodeInspection> {
  const qs = new URLSearchParams({ node_id: nodeId });
  if (nodeKind) qs.set("node_kind", nodeKind);
  const res = await fetch(`${baseUrl}/api/v1/soul/72-genealogy-node?${qs.toString()}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72ElementPrescription(
  baseUrl: string,
  token: string,
  params?: { goal?: string; element?: string; count?: number },
): Promise<FiveElementPrescription> {
  const qs = new URLSearchParams();
  if (params?.goal) qs.set("goal", params.goal);
  if (params?.element) qs.set("element", params.element);
  if (params?.count) qs.set("count", String(params.count));
  const res = await fetch(`${baseUrl}/api/v1/soul/72-element-prescription?${qs.toString()}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72StarmapSvg(
  baseUrl: string,
  token: string,
): Promise<SpiritStarMapResponse> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-starmap-svg`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function streamSoul72SeriesBranch(
  baseUrl: string,
  token: string,
  payload: {
    parent_batch_id?: string;
    branch_title?: string;
    branch_twist?: string;
    episodes?: number;
    auto_package_zip?: boolean;
    language?: string;
  },
  callbacks: {
    onEpisode?: (ep: SeriesBranchEpisodeReceipt) => void;
  },
): Promise<{
  series_branch: SeriesBranchReceipt;
  release_zip?: Soul72ReleaseZipReceipt | null;
  cultivation_realm?: CultivationRealmState;
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-series-branch-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(errText || `HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let donePayload: {
    series_branch: SeriesBranchReceipt;
    release_zip?: Soul72ReleaseZipReceipt | null;
    cultivation_realm?: CultivationRealmState;
  } | null = null;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx = buffer.indexOf("\n\n");
    while (idx !== -1) {
      const frame = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      idx = buffer.indexOf("\n\n");
      let evName = "message";
      const dataLines: string[] = [];
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) evName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      const parsed = safeParseSseJson(dataLines.join("\n"));
      if (!parsed) continue;
      if (evName === "episode" && parsed.episode) {
        callbacks.onEpisode?.(parsed.episode as SeriesBranchEpisodeReceipt);
      } else if (evName === "done") {
        donePayload = {
          series_branch: parsed.series_branch as SeriesBranchReceipt,
          release_zip: (parsed.release_zip ?? null) as Soul72ReleaseZipReceipt | null,
          cultivation_realm: parsed.cultivation_realm as CultivationRealmState | undefined,
        };
      } else if (evName === "error") {
        throw new Error(String(parsed.error || "72-series-branch stream error"));
      }
    }
  }
  if (!donePayload) throw new Error("72-series-branch stream ended without done event");
  return donePayload;
}

export async function fetchSoul72StarmapHistory(
  baseUrl: string,
  token: string,
  limit = 12,
): Promise<{ api_version: 1 } & StarMapEvolutionPayload> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-starmap-history?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72AlmanacHtmlPreview(
  baseUrl: string,
  token: string,
  editionId = "",
): Promise<{
  api_version: 1;
  ok: boolean;
  edition_id: string;
  title: string;
  html: string;
  html_sha256: string;
  html_bytes: number;
  zip_id: string;
  zero_cdn: boolean;
  printable: boolean;
}> {
  const q = editionId ? `?edition_id=${encodeURIComponent(editionId)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/soul/72-almanac-html-preview${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72Wan21Queue(
  baseUrl: string,
  token: string,
  limit = 24,
): Promise<{ api_version: 1 } & Wan21PriorityQueuePayload> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-wan21-queue?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72PublishWaves(
  baseUrl: string,
  token: string,
  limit = 8,
): Promise<{ api_version: 1 } & PublishWaveCalendarPayload> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-publish-waves?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72MigrationBundles(
  baseUrl: string,
  token: string,
  limit = 12,
): Promise<{
  api_version: 1;
  ok: boolean;
  migration_bundles: UnifiedMigrationBundleReceipt[];
}> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-migration-bundles?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72WaveSheetPreview(
  baseUrl: string,
  token: string,
  sheetId = "",
): Promise<{
  api_version: 1;
  ok: boolean;
  sheet: WaveReleaseSheetReceipt | null;
  html: string;
  zero_cdn: boolean;
  printable: boolean;
}> {
  const q = sheetId ? `?sheet_id=${encodeURIComponent(sheetId)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/soul/72-wave-sheet-preview${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72SovereignHealth(
  baseUrl: string,
  token: string,
  limit = 8,
): Promise<{ api_version: 1 } & SovereignHealthPayload> {
  const res = await fetch(`${baseUrl}/api/v1/soul/72-sovereign-health?limit=${limit}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72AlbumPreview(
  baseUrl: string,
  token: string,
  albumId = "",
): Promise<{
  api_version: 1;
  ok: boolean;
  album: SpiritSoundscapeAlbumReceipt | null;
  html: string;
  zero_cdn: boolean;
  printable: boolean;
}> {
  const q = albumId ? `?album_id=${encodeURIComponent(albumId)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/soul/72-album-preview${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchSoul72AlbumAudio(
  baseUrl: string,
  token: string,
  albumId = "",
): Promise<{
  api_version: 1;
  ok: boolean;
  album_id: string;
  title: string;
  duration_secs: number;
  sha256: string;
  bytes: number;
  data_url: string;
}> {
  const q = albumId ? `?album_id=${encodeURIComponent(albumId)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/soul/72-album-audio${q}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}


export interface DagPlanStepInput {
  key: string;
  skill?: string;
  depends_on?: string[];
  resource?: "cpu" | "io" | "network" | "gpu";
  cost?: "local_free" | "cloud_paid";
  blocked_reason?: string;
}

export interface DagExecutionBatch {
  round: number;
  steps: string[];
  uses_gpu: boolean;
}

export interface DagPlanPreviewResponse {
  api_version: 1;
  ok: boolean;
  plan_id: string;
  total_steps: number;
  wave_count: number;
  waves: string[][];
  gpu_steps: string[];
  cpu_steps: string[];
  paid_excluded_steps: string[];
  gpu_state: "free" | "busy" | "unknown";
  cpu_slots_free: number;
  hard_cap: number;
  first_runnable_batch: string[];
  critical_path: string[];
  max_wave_width: number;
  parallelism_ratio: number;
  gpu_serial_rounds: number;
  execution_batches?: DagExecutionBatch[];
  deferred_steps?: string[];
  estimated_rounds?: number;
  bottlenecks?: string[];
  redundant_edges?: [string, string][];
  what_if_gpu_free_rounds?: number;
}

export interface DagPlanDraftResponse {
  api_version: 1;
  ok: boolean;
  draft: {
    plan_id: string;
    goal: string;
    engine?: "offline" | "local_llm" | "offline_fallback";
    matched_tags: string[];
    rationale: string;
    steps: DagPlanStepInput[];
  };
  preview: DagPlanPreviewResponse;
}

export async function draftDagPlan(
  baseUrl: string,
  token: string,
  payload: {
    goal: string;
    use_llm?: boolean;
    cpu_slots?: number;
    gpu_state?: "free" | "busy" | "unknown";
    hard_cap?: number;
  },
): Promise<DagPlanDraftResponse> {
  const res = await fetch(`${baseUrl}/api/v1/plan/draft`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function previewDagPlan(
  baseUrl: string,
  token: string,
  payload: {
    plan_id?: string;
    steps: DagPlanStepInput[];
    cpu_slots?: number;
    gpu_state?: "free" | "busy" | "unknown";
    hard_cap?: number;
  },
): Promise<DagPlanPreviewResponse> {
  const res = await fetch(`${baseUrl}/api/v1/plan/preview`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}


export interface SynergyPillarSummary {
  id: "spark" | "cognition" | "studio" | "wealth" | "evolution";
  step: number;
  title: string;
  subtitle: string;
  target_view: string;
  primary_count: number;
  primary_unit: string;
  detail: string;
  ready: boolean;
}

export interface SynergyRunReceipt {
  synergy_run_id: string;
  created_at: string;
  elapsed_seconds: number;
  goal: string;
  target_buyer: string;
  opportunity_source: string;
  intent: {
    requested_mode: string;
    resolved_mode: string;
    reason: string;
  };
  stages: {
    spark: {
      inspiration_node_id: string;
      user_context_recalled: number;
      symbolic_spark: {
        epistemic_labels: string[];
        is_evidence: boolean;
        is_prediction: boolean;
        summary: string;
      };
    };
    cognition: {
      idea_node_id: string;
      claim_node_id: string;
      experiment_node_id: string;
      decision_node_id: string;
      posterior_probability: number;
      kl_information_gain_bits: number;
      falsifiable_thesis: string;
      plain_summary?: {
        verdict_zh: string;
        who_pays_zh: string;
        first_step_zh: string;
        pitfall_zh: string;
      };
      report_rel_path: string;
      artifact_download_path: string;
    };
    studio: {
      executed: boolean;
      produced: boolean;
      plan_id?: string | null;
      initiative_id?: string | null;
      version_id?: string | null;
      qa_passed?: boolean;
      asset_url?: string | null;
      viral_caption?: string | null;
    };
    wealth: {
      executed: boolean;
      factory_id?: string | null;
      money_product_id?: string | null;
      product_archetype?: ProductArchetypeMeta | null;
      primary_app_rel_path?: string | null;
      primary_app_url?: string | null;
      release_zip_url?: string | null;
      storefront_url?: string | null;
      workbench_url?: string | null;
      carousel_count?: number;
      carousel_files?: string[];
      monetization_playbook?: BeginnerMonetizationPlaybook | null;
      monte_carlo?: Record<string, unknown> | null;
      pricing?: Record<string, unknown> | null;
    };
    evolution: {
      philosophy_experience_id: string;
      distilled_principles_count: number;
      agent_memory_id: number;
      improvement_proposal_id?: string | null;
    };
    cultivation?: {
      profile_id: string;
      nickname: string;
      score_before: number;
      score_after: number;
      score_gained: number;
      realm_before: string;
      realm_after: string;
      realm_level: number;
      realm_progress_pct: number;
      next_realm_name?: string | null;
      points_to_next?: number | null;
      realm_breakthrough: boolean;
      awarded_events: Array<{ dimension: string; delta: number }>;
      spirit_companion: {
        stage: number;
        max_stage: number;
        name: string;
        title: string;
        perk: string;
        next_evolution_score?: number | null;
      };
    };
  };
  human_governance_notice: string;
  receipt_sha256: string;
}

export interface EightMeridianItem {
  id: string;
  meridian: string;
  title: string;
  role: string;
  metric: string;
  active: boolean;
  target_view: string;
}

export interface TieredElevationQuest {
  tier: string;
  badge: string;
  title: string;
  benefit_self: string;
  benefit_others: string;
  mode: "full_loop" | "video_only" | "research_only";
  suggested_goal: string;
}

export interface EightMeridiansSnapshot {
  schema: string;
  generated_at: string;
  epistemic_notice: string;
  cultivator: {
    profile_id: string;
    nickname: string;
    total_score: number;
    realm: {
      level: number;
      key: string;
      name: string;
      tagline: string;
      next_realm_name?: string | null;
      next_realm_score?: number | null;
      points_to_next?: number | null;
      progress_pct: number;
    };
    dimensions: Array<{
      key: string;
      name: string;
      theme: string;
      score: number;
      event_count: number;
    }>;
    spirit_companion: {
      stage: number;
      max_stage: number;
      name: string;
      title: string;
      perk: string;
      next_evolution_score?: number | null;
    };
    mentor_review_summary: string;
  };
  eight_meridians: EightMeridianItem[];
  meridian_resonance_pct: number;
  lit_meridians_count: number;
  creator_elevation: {
    strongest_dimension: { name: string; score: number };
    breakthrough_dimension: { name: string; score: number };
    mentor_prescription: string;
    altruistic_impact: {
      products_helping_others: number;
      utility_modules_per_product: number;
      total_utility_tools_forged: number;
      estimated_hours_saved_per_10_users_yearly: number;
      merit_title: string;
    };
    tiered_quests: TieredElevationQuest[];
  };
}

export interface CreativeBlueprintCandidate {
  rank: number;
  creative_lens: string;
  product_title: string;
  target_beneficiary: string;
  convenience_for_others: string;
  suggested_pro_price_usd: number;
  one_click_goal: string;
}

export interface AutonomousCreativeEvolutionResult {
  evolution_run_id: string;
  created_at: string;
  seed_focus: string;
  symbolic_spark: {
    epistemic_labels: string[];
    is_evidence: boolean;
    creative_metaphor: string;
  };
  creative_blueprints: CreativeBlueprintCandidate[];
  self_evolution_proposal_id: string;
  philosophy_experience_id: string;
}

export interface ProductArchetypeMeta {
  id: string;
  badge: string;
  name: string;
  short_desc: string;
  deliverable_file: string;
  ideal_for: string;
  suggested_price_cny: number;
  suggested_price_usd: number;
  selection_reason?: string;
}

export interface MonetizationChannelCopy {
  id: string;
  platform: string;
  recommended_price: string;
  title: string;
  copy_text: string;
}

export interface BeginnerMonetizationPlaybook {
  schema: string;
  archetype: ProductArchetypeMeta;
  beginner_3_step_guide: string[];
  channels: MonetizationChannelCopy[];
}

export interface BeginnerOpportunityCard {
  id: string;
  category: string;
  category_label: string;
  title: string;
  target_buyer: string;
  plain_why: string;
  recommended_archetype: string;
  archetype_badge: string;
  archetype_name: string;
  pain_urgency: number;
  willingness_to_pay: number;
  build_feasibility: number;
  viral_potential: number;
  blue_ocean_score: number;
  composite_score: number;
  suggested_price_cny: number;
  suggested_price_usd: number;
  first_sale_channel: string;
  already_built: boolean;
}

export interface BeginnerOpportunityBoard {
  generated_at: string;
  categories: Array<{ id: string; label: string }>;
  archetypes: ProductArchetypeMeta[];
  opportunities: BeginnerOpportunityCard[];
}

export interface WealthBuildSummary {
  factory_id: string;
  created_at: string;
  mode: string;
  topic: string;
  target_buyer: string;
  archetype_id?: string;
  archetype_badge?: string;
  archetype_name?: string;
  primary_app_rel_path?: string;
  video_produced: boolean;
  carousel_count: number;
  cli_verified: boolean;
  zip_bytes: number;
  p50_monthly_usd: number;
  hourly_yield_usd: number;
}

export interface SynergyHubSnapshot {
  generated_at: string;
  sole_scheduler: string;
  native_rust_accelerated: boolean;
  cpu_cores: number;
  autopilot_enabled: boolean;
  autopilot_config?: {
    enabled: boolean;
    focus_domain: string;
    language: string;
    max_daily_builds: number;
    enable_live_hunt: boolean;
    render_promo_video: boolean;
  } | null;
  recent_wealth_builds?: WealthBuildSummary[];
  pillars: SynergyPillarSummary[];
  eight_meridians_hub?: EightMeridiansSnapshot | null;
  recent_runs: SynergyRunReceipt[];
  latest_run: SynergyRunReceipt | null;
}

export async function fetchSynergySnapshot(
  baseUrl: string,
  token: string,
): Promise<{ api_version: 1; ok: boolean; synergy: SynergyHubSnapshot }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/synergy/snapshot`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: "no-store",
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function runSynergyOmniflow(
  baseUrl: string,
  token: string,
  payload: {
    goal?: string;
    mode?: "smart_auto" | "full_loop" | "research_only" | "video_only" | "wealth_pack";
    target_buyer?: string;
    language?: "zh-CN" | "zh-HK";
    color_grade?: string;
    subtitle_style?: "karaoke" | "editorial";
    transition_style?: "auto" | "cinema";
    bgm_style?: "classic" | "cinema_warm";
    product_archetype?: string;
    render_video?: boolean;
  },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  receipt_sha256: string;
  result: SynergyRunReceipt;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/synergy/run`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export async function fetchOpportunityBoard(
  baseUrl: string,
  token: string,
  category = "all",
  seed = "",
  live = false,
): Promise<{ api_version: 1; ok: boolean; board: BeginnerOpportunityBoard }> {
  const qs = new URLSearchParams({
    category,
    seed,
    live: live ? "1" : "0",
  });
  const res = await fetch(`${baseUrl}/api/v1/money-center/opportunity-board?${qs.toString()}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: "no-store",
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function fetchWealthFactoryManifest(
  baseUrl: string,
  token: string,
  factoryId: string,
): Promise<{ api_version: 1; ok: boolean; manifest: Record<string, any> }> {
  const res = await fetch(
    `${baseUrl}/api/v1/money-center/wealth-factory/manifest?factory_id=${encodeURIComponent(factoryId)}`,
    {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      cache: "no-store",
    },
  );
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

export async function openWealthFactoryFolder(
  baseUrl: string,
  token: string,
  factoryId: string,
): Promise<{ opened: boolean; folder_path: string }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/wealth-factory/open-folder`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ factory_id: factoryId }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data.result;
}

export async function configureWealthAutopilotApi(
  baseUrl: string,
  token: string,
  payload: {
    enabled: boolean;
    focus_domain?: string;
    language?: string;
    max_daily_builds?: number;
    enable_live_hunt?: boolean;
    render_promo_video?: boolean;
  },
): Promise<Record<string, any>> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/wealth-factory/autopilot`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data.result;
}

export async function runWealthCruiseTickApi(
  baseUrl: string,
  token: string,
  force = true,
): Promise<Record<string, any>> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/wealth-factory/cruise-tick`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ force }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data.result;
}

export async function recordCreatorQuickSaleApi(
  baseUrl: string,
  token: string,
  payload: {
    product_title: string;
    buyer_note?: string;
    channel?: string;
    currency?: "USD" | "CNY" | "HKD";
    amount: number;
  },
): Promise<{
  order_id: string;
  currency: string;
  amount: number;
  cultivation_xp_awarded: number;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/quick-sale`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data.result;
}

export async function runAutonomousCreativeEvolution(
  baseUrl: string,
  token: string,
  payload: { seed_focus?: string; execute_top_idea?: boolean },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  result: AutonomousCreativeEvolutionResult;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/meridians/evolve`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export async function breakHeartDemonAndIgnite(
  baseUrl: string,
  token: string,
  payload: { obstacle_kind?: string; note?: string },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  result: {
    ok: boolean;
    profile_id: string;
    nickname: string;
    trial: Record<string, unknown>;
    instant_starter_goal: string;
  };
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/meridians/break-block`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}


export interface OmniRadarIdea {
  topic: string;
  source: string;
  heat_score: number;
  monetization_fit: number;
  composite_score: number;
  hook_angle: string;
  recommended_formats: string[];
}

export interface OmniBundleSummary {
  schema: string;
  topic: string;
  idea_source: string;
  formats: string[];
  color_grade: string;
  pacing_tempo?: string;
  emphasis_tokens?: string[];
  bundle_path: string;
  brief_path: string;
  scenario_type?: string | null;
  scenario_summary?: string | null;
  scenario_plan_path?: string | null;
  outputs: {
    carousel?: { card_count?: number; png_files?: string[]; html_files?: string[] };
    podcast?: { path?: string; turns?: number; estimated_total_seconds?: number };
    report?: { path?: string; bytes?: number };
    video_assets?: {
      hyperframes?: { scene_count?: number; render_mode?: string };
      covers?: { status?: string };
      publish_ready_count?: number;
      publish_blocked_count?: number;
    };
    ebook?: { epub_path?: string; chapter_count?: number; epub_bytes?: number };
    landing_geo?: { landing_page_path?: string; llms_txt_path?: string };
    newsletter?: { html_path?: string; sequence_count?: number };
    affiliate_compare?: { html_path?: string; offer_count?: number };
    product_kit?: {
      sop_step_count?: number;
      sop_md_path?: string;
      sop_csv_path?: string;
      roi_calculator_path?: string;
      offer_stack_path?: string;
      offer_tier_count?: number;
      launch_gate_path?: string;
      sales_page_path?: string;
      readiness_score?: number;
      ready_to_list?: boolean;
      missing_before_launch_count?: number;
    };
    chat_delivery?: {
      wechat_brief_path?: string;
      feishu_card_path?: string;
      dingtalk_markdown_path?: string;
      dm_scripts_path?: string;
      weekly_report_path?: string;
      delivery_table_csv_path?: string;
      script_count?: number;
      table_row_count?: number;
      channels_ready?: string[];
      auto_sent?: boolean;
    };
  };
  delivery_package?: {
    zip_path?: string;
    zip_bytes?: number;
    zip_file_count?: number;
    start_here_path?: string;
    execution_csv_path?: string;
    execution_days?: number;
    compliance_check_path?: string;
    safe_to_publish_raw?: boolean;
    compliance_summary?: {
      risk_hit_count?: number;
      placeholder_hit_count?: number;
      status?: string;
    };
    error?: string;
  };
}

export async function fetchOmniRadar(
  baseUrl: string,
  token: string,
  params?: { limit?: number; keyword?: string },
): Promise<{
  api_version: 1;
  ok: boolean;
  radar: { schema: string; mode: string; ideas: OmniRadarIdea[] };
  upcoming_holidays?: Array<{ date: string; name: string; days_until: number; angle: string; countdown_label: string }>;
}> {
  const qs = new URLSearchParams();
  if (params?.limit) qs.set("limit", String(params.limit));
  if (params?.keyword?.trim()) qs.set("keyword", params.keyword.trim());
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await fetch(`${baseUrl}/api/v1/money-center/omni/radar${suffix}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: "no-store",
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export async function runOmniCreate(
  baseUrl: string,
  token: string,
  payload: {
    user_idea?: string | null;
    auto_research?: boolean;
    formats?: Array<"carousel" | "podcast" | "video_assets" | "report" | "ebook" | "landing_geo" | "newsletter" | "affiliate_compare" | "product_kit" | "chat_delivery">;
    color_grade?: string;
    scenario_type?: "holiday" | "relationship_gift" | "hobby_monetize" | "career_resume" | "local_biz_promo" | "family_study" | "solo_stage" | "clarity_compass" | string | null;
    scenario_params?: Record<string, unknown> | null;
  },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  receipt_sha256: string;
  result: OmniBundleSummary;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/omni/create`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export interface HobbySuiteModule {
  id: number;
  name: string;
  github_ref: string;
  github_url: string;
  file: string;
  path: string;
  bytes: number;
  summary: string;
  preview_url?: string;
  download_url?: string;
}

export interface HobbySuiteResult {
  schema: string;
  run_id: string;
  hobby: string;
  currency: string;
  unit_price: number;
  monthly_sales: number;
  output_dir: string;
  module_count: number;
  total_bytes: number;
  best_payment_platform: {
    platform: string;
    monthly_net: number;
    effective_fee_pct: number;
  };
  modules: HobbySuiteModule[];
  manifest_path: string;
  zip_path: string;
  zip_bytes: number;
  preview_url?: string;
  download_url?: string;
  copy_text?: string;
  theme?: string;
  theme_label?: string;
  promo_copy_path?: string;
  promo_copies?: Array<{ channel: string; text: string }>;
  honesty_note: string;
}

export async function buildHobbyMonetizeSuite(
  baseUrl: string,
  token: string,
  payload: {
    hobby?: string;
    unit_price?: number;
    monthly_sales?: number;
    domain?: string;
    currency?: string;
    theme?: string;
  },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  receipt_sha256: string;
  result: HobbySuiteResult;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/hobby-suite/build`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export interface JoySuiteModule {
  id: number;
  pain_joy: string;
  name: string;
  github_ref: string;
  github_url: string;
  file: string;
  path: string;
  bytes: number;
  summary: string;
  preview_url?: string;
  download_url?: string;
}

export interface JoySuiteResult {
  schema: string;
  run_id: string;
  mood: string;
  output_dir: string;
  module_count: number;
  total_bytes: number;
  modules: JoySuiteModule[];
  manifest_path: string;
  zip_path: string;
  zip_bytes: number;
  preview_url?: string;
  download_url?: string;
  copy_text?: string;
}

export async function buildJoyBoostSuite(
  baseUrl: string,
  token: string,
  payload: {
    mood?: string;
    focus_note?: string;
    wheel_items?: string[];
    theme?: string;
  },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  receipt_sha256: string;
  result: JoySuiteResult;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/joy-suite/build`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export interface WowUniverseModule {
  id: number;
  name: string;
  github_ref: string;
  github_url: string;
  file: string;
  path: string;
  bytes: number;
  summary: string;
  preview_url?: string;
  download_url?: string;
}

export interface WowUniverseResult {
  schema: string;
  run_id: string;
  topic: string;
  goal: string;
  output_dir: string;
  cockpit_path: string;
  cockpit_bytes: number;
  module_count: number;
  total_bytes: number;
  modules: WowUniverseModule[];
  manifest_path: string;
  zip_path: string;
  zip_bytes: number;
  preview_url?: string;
  download_url?: string;
  copy_text?: string;
}

export async function buildWowUniverse(
  baseUrl: string,
  token: string,
  payload: { topic?: string; goal?: string; theme?: string },
): Promise<{
  api_version: 1;
  ok: boolean;
  ticket_id: string;
  receipt_sha256: string;
  result: WowUniverseResult;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/wow-universe/build`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export type SceneThemeId = "trust_light" | "calm_warm" | "social_pop" | "night_soft";

export interface HabitExperimentResult {
  schema: string;
  goal: string;
  days: number;
  freeze_days: number;
  start_date: string;
  csv_path?: string;
  svg_path?: string;
  forgiving_rule: string;
}

export interface FollowupRadarItem {
  client: string;
  stage: string;
  last_contact_date: string | null;
  days_since_contact: number | null;
  status: "overdue" | "due_soon" | "on_track" | "missing_date";
  note: string;
  followup_draft: string;
  auto_sent: boolean;
}

export interface FollowupRadarResult {
  schema: string;
  reference_date: string;
  sla_days: number;
  total: number;
  demo_sample?: boolean;
  counts: { overdue: number; due_soon: number; on_track: number; missing_date: number };
  items: FollowupRadarItem[];
}

export async function buildHabitExperiment(
  baseUrl: string,
  token: string,
  payload: { goal?: string; days?: number; freeze_days?: number },
): Promise<{ api_version: 1; ok: boolean; result: HabitExperimentResult }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/habit/build`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export async function scanFollowupRadarApi(
  baseUrl: string,
  token: string,
  payload?: { records?: Array<Record<string, unknown>>; sla_days?: number },
): Promise<{ api_version: 1; ok: boolean; result: FollowupRadarResult }> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/followup/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify(payload ?? {}),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

export interface DailyLifeTool {
  id: number;
  category: string;
  file: string;
  path: string;
  bytes: number;
  name: string;
  pain: string;
  github_ref: string;
  github_url: string;
  theme: string;
  theme_label: string;
  highlight: string;
  preview_url?: string;
  download_url?: string;
}

export interface DailyLifeSuiteResult {
  schema: string;
  run_id: string;
  theme: string;
  theme_label: string;
  output_dir: string;
  cockpit_path: string;
  cockpit_bytes: number;
  tool_count: number;
  total_bytes: number;
  categories: string[];
  tools: DailyLifeTool[];
  manifest_path: string;
  zip_path: string;
  zip_bytes: number;
  preview_url?: string;
  download_url?: string;
  copy_text?: string;
}

export async function buildDailyLifeSuite(
  baseUrl: string,
  token: string,
  payload?: { theme?: string | null; owner_name?: string },
): Promise<{
  api_version: 1;
  ok: boolean;
  result: DailyLifeSuiteResult;
}> {
  const res = await fetch(`${baseUrl}/api/v1/money-center/daily-life/build`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload ?? {}),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}
