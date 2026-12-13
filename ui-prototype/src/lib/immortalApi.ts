/** Typed HTTP client for Muse Immortal (/api/v1/immortal/*). */

export interface SpiritRoot {
  primary: string;
  secondary: string;
  label: string;
  source: "user_confirmed" | "ai_suggestion";
  hypothesis_note?: string;
  hidden?: boolean;
  updated_at?: string;
}

export interface DaoHeart {
  vision: string;
  interests: string[];
  weekly_hours: number;
  boundaries: string;
  mentor_model?: string;
  mentor_base_url?: string;
}

export interface MentorModelsDiscovery {
  ok: boolean;
  default_base_url: string;
  default_model: string;
  endpoints: Array<{ base_url: string; online: boolean; models: string[]; error: string }>;
  available_models: Array<{ model_id: string; base_url: string; source: string }>;
  preset_models: Array<{ model_id: string; base_url: string; label: string }>;
  local_only_guard: boolean;
}

export interface ImmortalProfile {
  profile_id: string;
  owner_scope: string;
  nickname: string;
  avatar_style: string;
  mentor_persona: string;
  spirit_root: SpiritRoot;
  dao_heart: DaoHeart;
  selected_paths: string[];
  status: "active" | "deactivated" | "deleted";
  created_at: string;
  updated_at: string;
}

export interface GrowthDimension {
  key: string;
  name: string;
  theme: string;
  boundary: string;
  score: number;
  event_count: number;
  recent_sources: Array<{
    event_id: string;
    score_delta: number;
    reason: string;
    source_ref: string;
    evidence_ref: string;
    created_at: string;
  }>;
}

export interface RealmState {
  level: number;
  key: string;
  name: string;
  tagline: string;
  total_score: number;
  next_realm_name: string | null;
  next_realm_score: number | null;
  points_to_next: number;
  progress_pct: number;
  rule_version: string;
}

export interface GrowthSummary {
  profile_id: string;
  rule_version: string;
  total_score: number;
  realm: RealmState;
  dimensions: GrowthDimension[];
  counts: {
    official_events: number;
    simulation_events_excluded: number;
    candidate_events_excluded: number;
    revoked_events: number;
  };
}

export interface ImmortalGoal {
  goal_id: string;
  profile_id: string;
  title: string;
  description: string;
  dao_path: string;
  dimension: string;
  target_days: number;
  status: "active" | "paused" | "completed" | "archived";
  mentor_notes: string;
  created_at: string;
  updated_at: string;
}

export interface DailyAction {
  action_id: string;
  profile_id: string;
  goal_id: string | null;
  action_date: string;
  slot: "primary" | "alt_1" | "alt_2";
  title: string;
  concrete_step: string;
  verification_hint: string;
  reason: string;
  dimension: string;
  estimated_minutes: number;
  risk_level: "low" | "medium" | "high";
  status: "recommended" | "accepted" | "dispatched" | "completed" | "rejected" | "deferred" | "resting";
  commander_ticket_id: string | null;
  commander_ticket?: {
    ticket_id: string;
    status: string;
    title: string;
    updated_at: string;
    attempts: number;
    approved_by?: string | null;
    artifact_path?: string | null;
    artifact_sha256?: string | null;
    evidence_ref?: string | null;
  } | null;
  evidence_summary: string;
  created_at: string;
  updated_at: string;
}

export interface GrowthEvent {
  event_id: string;
  idempotency_key: string;
  profile_id: string;
  actor_kind: string;
  event_type: string;
  source_type: string;
  source_ref: string;
  dimension: string;
  evidence_ref: string;
  authorization_ref: string;
  verification_status: string;
  rule_version: string;
  score_delta: number;
  reason: string;
  created_at: string;
  corrected_by: string | null;
  revoked_at: string | null;
  revoked_reason: string | null;
}

export interface WeeklySummary {
  window_days: number;
  weekly_score_delta: number;
  completed_count: number;
  rest_or_decline_count: number;
  dimension_deltas: Record<string, number>;
  active_goals_count: number;
  next_breakthrough: string;
  recent_verified_events: GrowthEvent[];
}

export interface MentorPersona {
  key: string;
  name: string;
  title: string;
  style: string;
  greeting: string;
}

export interface DigitalAvatar {
  agent_id: string;
  display_name: string;
  role: string;
  title: string;
  registered: boolean;
  enabled: boolean;
  capabilities: string[];
  capabilities_configured: boolean;
  matched_adapters: string[];
  executor_bound: boolean;
  provider_available: boolean;
  provider_states: string[];
  executable_now: boolean;
  status_label: string;
  recent_success_count: number;
  recent_failure_count: number;
  last_outcome_at: string | null;
  last_seen_at: string | null;
}

export interface AvatarsReport {
  avatars: DigitalAvatar[];
  registered_count: number;
  executable_count: number;
  adapters: Array<{
    adapter: string;
    framework: string;
    state: string;
    risk: string;
    detail: string;
    executable_now: boolean;
  }>;
  registry_db_present: boolean;
  honesty_note: string;
}

export interface EcosystemSnapshot {
  knowledge_nodes: Array<{
    id: string;
    node_type: string;
    title: string;
    summary: string;
    status: string;
    provenance: string[];
    created_at: string;
  }>;
  improvement_proposals: Array<{
    id: string;
    title: string;
    problem: string;
    hypothesis: string;
    status: string;
    priority: number;
    created_at: string;
  }>;
  money_bridge: {
    available: boolean;
    currency: string;
    real_orders_count: number;
    simulation_orders_isolated_count: number;
    real_orders: Array<{
      order_id: string;
      title: string;
      status: string;
      data_origin: string;
      total_minor: number;
      currency: string;
      qualifies_for_milestone: boolean;
    }>;
    honesty_note: string;
  };
}

export interface ImmortalSnapshot {
  api_version: number;
  ok: boolean;
  needs_onboarding: boolean;
  profile: ImmortalProfile | null;
  profiles: ImmortalProfile[];
  growth_summary?: GrowthSummary;
  goals?: ImmortalGoal[];
  daily_actions?: DailyAction[];
  timeline?: GrowthEvent[];
  weekly_summary?: WeeklySummary;
  user_memories?: Array<{ id: number; content: string; kind: string; source: string; updated_at: string }>;
  memory_candidates?: Array<{ id: number; content: string; kind: string; status: string; source: string; created_at: string }>;
  mentor_messages?: Array<{ msg_id: string; role: "user" | "mentor"; content: string; model_id: string; created_at: string }>;
  connectors?: Array<{
    connector_id: string;
    connector_type: "local_ics_calendar" | "local_activity_csv";
    scope: string;
    consent_status: "granted" | "revoked";
    imported_count: number;
    last_synced_at: string;
    revoked_at?: string | null;
  }>;
  sect_catalog?: Array<{
    sect_id: string;
    name: string;
    dao_path: string;
    dimension: string;
    tagline: string;
    challenge_title: string;
  }>;
  custom_sects?: Array<{
    sect_id: string;
    name: string;
    dao_path: string;
    dimension: string;
    creed: string;
    challenge_title: string;
    invite_code: string;
    created_at: string;
    disciples: Array<{
      disciple_id: string;
      sect_id: string;
      disciple_name: string;
      disciple_kind: "local_member" | "invited_peer" | "ai_avatar";
      role_title: string;
      bound_agent_id: string;
      note: string;
      joined_at: string;
    }>;
  }>;
  sect_founding_status?: {
    eligible: boolean;
    required_score: number;
    required_realm: string;
    current_score: number;
    current_realm: string;
    points_needed: number;
    max_disciples: number;
    honesty_note: string;
  };
  philosophy_experiences?: Array<{ id: string; kind: string; summary: string; source_ref: string; created_at: string }>;
  ecosystem?: EcosystemSnapshot;
  data_inventory?: {
    profile_id: string;
    profile_status: string;
    stores: Array<{
      store: string;
      path: string;
      counts: Record<string, number>;
      hard_delete_semantics: string;
    }>;
  };
  avatars_report: AvatarsReport;
  dimensions_meta: Array<{ key: string; name: string; theme: string; boundary: string }>;
  dao_paths: Array<{ key: string; name: string; dimension: string; summary: string }>;
  mentor_personas: MentorPersona[];
  rule_version: string;
  confirmation_phrases: {
    deactivate: string;
    hard_delete: string;
  };
}

function buildHeaders(token: string, json = false): Record<string, string> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json) headers["Content-Type"] = "application/json";
  return headers;
}

async function parseResponse<T>(res: Response): Promise<T> {
  const text = await res.text();
  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error(`HTTP ${res.status}: ${text.slice(0, 160)}`);
    }
  }
  if (!res.ok) {
    const errMsg =
      typeof data === "object" && data !== null && "error" in data
        ? String((data as { error: unknown }).error)
        : `HTTP ${res.status}`;
    throw new Error(errMsg);
  }
  return data as T;
}

export async function fetchImmortalSnapshot(
  baseUrl: string,
  token: string,
  profileId?: string,
): Promise<ImmortalSnapshot> {
  const qs = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
  const res = await fetch(`${baseUrl}/api/v1/immortal/snapshot${qs}`, {
    method: "GET",
    headers: buildHeaders(token),
  });
  return parseResponse<ImmortalSnapshot>(res);
}

export async function fetchMentorModels(
  baseUrl: string,
  token: string,
  customBaseUrl?: string,
): Promise<MentorModelsDiscovery> {
  const qs = customBaseUrl?.trim() ? `?base_url=${encodeURIComponent(customBaseUrl.trim())}` : "";
  const res = await fetch(`${baseUrl}/api/v1/immortal/mentor/models${qs}`, {
    method: "GET",
    headers: buildHeaders(token),
  });
  return parseResponse<MentorModelsDiscovery>(res);
}

export async function fetchImmortalExport(
  baseUrl: string,
  token: string,
  profileId: string,
): Promise<{ ok: boolean; bundle: Record<string, unknown>; bundle_sha256: string }> {
  const res = await fetch(
    `${baseUrl}/api/v1/immortal/data/export?profile_id=${encodeURIComponent(profileId)}`,
    { method: "GET", headers: buildHeaders(token) },
  );
  return parseResponse(res);
}

export async function postImmortalAction<T = Record<string, unknown>>(
  baseUrl: string,
  token: string,
  endpoint: string,
  payload: Record<string, unknown>,
): Promise<{ ok: boolean; ticket_id?: string; receipt_sha256?: string; result: T }> {
  const res = await fetch(`${baseUrl}${endpoint}`, {
    method: "POST",
    headers: buildHeaders(token, true),
    body: JSON.stringify(payload),
  });
  return parseResponse(res);
}

export async function decideControlApproval(
  baseUrl: string,
  token: string,
  ticketId: string,
  decision: "approve" | "reject",
  reason = "",
): Promise<{ api_version: number; task: Record<string, unknown>; decision: string }> {
  const res = await fetch(`${baseUrl}/api/v1/control/approvals/${encodeURIComponent(ticketId)}/decide`, {
    method: "POST",
    headers: buildHeaders(token, true),
    body: JSON.stringify({
      decision,
      confirmation: decision === "approve" ? "APPROVE-TICKET" : "REJECT-TICKET",
      reason: reason || (decision === "approve" ? "用户在万道仙界审批放行修炼任务" : "用户在万道仙界驳回修炼任务"),
    }),
  });
  return parseResponse(res);
}
