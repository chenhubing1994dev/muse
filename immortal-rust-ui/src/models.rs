use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct SpiritRoot {
    pub primary: String,
    pub secondary: String,
    pub label: String,
    pub source: String,
    pub hypothesis_note: Option<String>,
    pub hidden: bool,
    pub updated_at: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct DaoHeart {
    pub vision: String,
    pub interests: Vec<String>,
    pub weekly_hours: f64,
    pub boundaries: String,
    pub mentor_model: Option<String>,
    pub mentor_base_url: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ImmortalProfile {
    pub profile_id: String,
    pub owner_scope: String,
    pub nickname: String,
    pub avatar_style: String,
    pub mentor_persona: String,
    pub spirit_root: SpiritRoot,
    pub dao_heart: DaoHeart,
    pub selected_paths: Vec<String>,
    pub status: String,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct GrowthDimension {
    pub key: String,
    pub name: String,
    pub theme: String,
    pub boundary: String,
    pub score: i64,
    pub event_count: i64,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct RealmState {
    pub level: i64,
    pub key: String,
    pub name: String,
    pub tagline: String,
    pub total_score: i64,
    pub next_realm_name: Option<String>,
    pub next_realm_score: Option<i64>,
    pub points_to_next: i64,
    pub progress_pct: f64,
    pub rule_version: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct GrowthCounts {
    pub official_events: i64,
    pub simulation_events_excluded: i64,
    pub candidate_events_excluded: i64,
    pub revoked_events: i64,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct GrowthSummary {
    pub profile_id: String,
    pub rule_version: String,
    pub total_score: i64,
    pub realm: RealmState,
    pub dimensions: Vec<GrowthDimension>,
    pub counts: GrowthCounts,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ImmortalGoal {
    pub goal_id: String,
    pub profile_id: String,
    pub title: String,
    pub description: String,
    pub dao_path: String,
    pub dimension: String,
    pub target_days: i64,
    pub status: String,
    pub mentor_notes: String,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct CommanderTicketInfo {
    pub ticket_id: String,
    pub status: String,
    pub title: String,
    pub updated_at: String,
    pub attempts: i64,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct DailyAction {
    pub action_id: String,
    pub profile_id: String,
    pub goal_id: Option<String>,
    pub action_date: String,
    pub slot: String,
    pub title: String,
    pub concrete_step: String,
    pub verification_hint: String,
    pub reason: String,
    pub dimension: String,
    pub estimated_minutes: i64,
    pub risk_level: String,
    pub status: String,
    pub commander_ticket_id: Option<String>,
    pub commander_ticket: Option<CommanderTicketInfo>,
    pub evidence_summary: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct GrowthEvent {
    pub event_id: String,
    pub profile_id: String,
    pub actor_kind: String,
    pub event_type: String,
    pub source_type: String,
    pub source_ref: String,
    pub dimension: String,
    pub evidence_ref: String,
    pub verification_status: String,
    pub score_delta: i64,
    pub reason: String,
    pub created_at: String,
    pub revoked_at: Option<String>,
    pub revoked_reason: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct WeeklySummary {
    pub window_days: i64,
    pub weekly_score_delta: i64,
    pub completed_count: i64,
    pub rest_or_decline_count: i64,
    pub dimension_deltas: HashMap<String, i64>,
    pub active_goals_count: i64,
    pub next_breakthrough: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct MentorPersona {
    pub key: String,
    pub name: String,
    pub title: String,
    pub style: String,
    pub greeting: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct MentorMessage {
    pub msg_id: String,
    pub role: String,
    pub content: String,
    pub model_id: String,
    pub created_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct DigitalAvatar {
    pub agent_id: String,
    pub display_name: String,
    pub role: String,
    pub title: String,
    pub registered: bool,
    pub enabled: bool,
    pub executable_now: bool,
    pub status_label: String,
    pub recent_success_count: i64,
    pub recent_failure_count: i64,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct AvatarsReport {
    pub avatars: Vec<DigitalAvatar>,
    pub registered_count: i64,
    pub executable_count: i64,
    pub honesty_note: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct SectCatalogItem {
    pub sect_id: String,
    pub name: String,
    pub dao_path: String,
    pub dimension: String,
    pub tagline: String,
    pub challenge_title: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct SectDisciple {
    pub disciple_id: String,
    pub sect_id: String,
    pub disciple_name: String,
    pub disciple_kind: String,
    pub role_title: String,
    pub bound_agent_id: String,
    pub note: String,
    pub joined_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct CustomSect {
    pub sect_id: String,
    pub name: String,
    pub dao_path: String,
    pub dimension: String,
    pub creed: String,
    pub challenge_title: String,
    pub invite_code: String,
    pub created_at: String,
    pub disciples: Vec<SectDisciple>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct SectFoundingStatus {
    pub eligible: bool,
    pub required_score: i64,
    pub required_realm: String,
    pub current_score: i64,
    pub current_realm: String,
    pub points_needed: i64,
    pub max_disciples: i64,
    pub honesty_note: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ConnectorRecord {
    pub connector_id: String,
    pub connector_type: String,
    pub scope: String,
    pub consent_status: String,
    pub imported_count: i64,
    pub last_synced_at: String,
    pub revoked_at: Option<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct MemoryItem {
    pub id: i64,
    pub content: String,
    pub kind: String,
    pub status: String,
    pub source: String,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct PhilosophyExperience {
    pub id: String,
    pub kind: String,
    pub summary: String,
    pub source_ref: String,
    pub created_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct DaoPathMeta {
    pub key: String,
    pub name: String,
    pub dimension: String,
    pub summary: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ConfirmationPhrases {
    pub deactivate: String,
    pub hard_delete: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct KnowledgeNode {
    pub id: String,
    pub node_type: String,
    pub title: String,
    pub summary: String,
    pub status: String,
    pub created_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ImprovementProposal {
    pub id: String,
    pub title: String,
    pub problem: String,
    pub hypothesis: String,
    pub status: String,
    pub priority: i64,
    pub created_at: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct RealOrder {
    pub order_id: String,
    pub title: String,
    pub status: String,
    pub data_origin: String,
    pub total_minor: i64,
    pub currency: String,
    pub qualifies_for_milestone: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct MoneyBridge {
    pub available: bool,
    pub currency: String,
    pub real_orders_count: i64,
    pub simulation_orders_isolated_count: i64,
    pub real_orders: Vec<RealOrder>,
    pub honesty_note: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct EcosystemSnapshot {
    pub knowledge_nodes: Vec<KnowledgeNode>,
    pub improvement_proposals: Vec<ImprovementProposal>,
    pub money_bridge: MoneyBridge,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ImmortalSnapshot {
    pub api_version: i64,
    pub ok: bool,
    pub needs_onboarding: bool,
    pub profile: Option<ImmortalProfile>,
    pub profiles: Vec<ImmortalProfile>,
    pub growth_summary: Option<GrowthSummary>,
    pub goals: Vec<ImmortalGoal>,
    pub daily_actions: Vec<DailyAction>,
    pub timeline: Vec<GrowthEvent>,
    pub weekly_summary: Option<WeeklySummary>,
    pub user_memories: Vec<MemoryItem>,
    pub memory_candidates: Vec<MemoryItem>,
    pub mentor_messages: Vec<MentorMessage>,
    pub connectors: Vec<ConnectorRecord>,
    pub sect_catalog: Vec<SectCatalogItem>,
    pub custom_sects: Vec<CustomSect>,
    pub sect_founding_status: Option<SectFoundingStatus>,
    pub philosophy_experiences: Vec<PhilosophyExperience>,
    pub ecosystem: Option<EcosystemSnapshot>,
    pub avatars_report: AvatarsReport,
    pub dao_paths: Vec<DaoPathMeta>,
    pub mentor_personas: Vec<MentorPersona>,
    pub rule_version: String,
    pub confirmation_phrases: ConfirmationPhrases,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct AvailableModel {
    pub model_id: String,
    pub base_url: String,
    pub source: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct PresetModel {
    pub model_id: String,
    pub base_url: String,
    pub label: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct MentorModelsDiscovery {
    pub ok: bool,
    pub default_base_url: String,
    pub default_model: String,
    pub available_models: Vec<AvailableModel>,
    pub preset_models: Vec<PresetModel>,
    pub local_only_guard: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct ActionEnvelope {
    pub ok: bool,
    pub ticket_id: Option<String>,
    pub receipt_sha256: Option<String>,
    pub result: Value,
    pub error: Option<String>,
}
