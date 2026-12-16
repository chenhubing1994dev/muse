mod hall_gameplay;
mod hall_goals_sects;
mod hall_hub;
mod hall_mentor;
mod hall_settings;
mod palette_mini;

use crate::api::ImmortalClient;
use std::time::{Duration, Instant};
use crate::audio::{self, SfxKind};
use crate::backend::ManagedBackend;
use crate::cosmos;
use crate::gameplay::{self, GameplayRuntime, FORTUNE_SLIPS};
use crate::inspiration::{self, InspirationRuntime};
use crate::market::MarketRuntime;
use crate::models::{
    CommanderTicketsResponse,
    ImmortalSnapshot, LoreNoteDetail, LoreVaultResponse, MentorModelsDiscovery,
};
use crate::pet::{self, PetRuntime};
use crate::theme::{
    self, XianxiaTextures, AZURE, AZURE_SOFT, BG_CARD_ALT, BG_SIDEBAR, BORDER_SUBTLE, CRIMSON,
    CRIMSON_SOFT, GOLD, GOLD_BRIGHT, GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED,
    TEXT_PARCHMENT, VIOLET,
};
use crate::zen_fusion::{self, CommandPaletteState, PaletteAction, ZenFusionRuntime};
use eframe::egui::{self, RichText, Rounding, Stroke, Vec2};
use serde_json::{json, Value};
use std::collections::hash_map::DefaultHasher;
use std::hash::{Hash, Hasher};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::Arc;
use std::thread;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Hall {
    Hub,
    Gameplay,
    Market,
    Pet,
    Mentor,
    Goals,
    Sects,
    Chronicle,
    Settings,
}

enum WorkerMsg {
    Snapshot(Result<ImmortalSnapshot, String>),
    MentorModels(Result<MentorModelsDiscovery, String>),
    LoreVault(Result<LoreVaultResponse, String>),
    LoreNote(Result<LoreNoteDetail, String>),
    Tickets(Result<CommanderTicketsResponse, String>),
    ActionDone {
        label: String,
        result: Result<Value, String>,
        refresh: bool,
    },
    MentorStreamThinking(String),
    MentorStreamContent(String),
    MentorStreamDone {
        label: String,
        result: Result<Value, String>,
    },
    ExportDone(Result<Value, String>),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum ToastKind {
    Success,
    Info,
    Warning,
    Error,
}

pub(super) struct ToastItem {
    pub(super) message: String,
    pub(super) kind: ToastKind,
    pub(super) remaining_secs: f32,
}

struct CachedReading {
    fingerprint: u64,
    reading: Arc<crate::metaphysics::MetaphysicsReading>,
    starters: Arc<[crate::metaphysics::EnergyStarterOption; 3]>,
    easy_wins: Arc<[String; 3]>,
    oracle_prompts: Arc<[(&'static str, String); 3]>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum GameplaySubTab {
    Inspiration,
    Metaphysics,
    ZenFusion,
    Cosmos,
    Alchemy,
}

pub struct ImmortalApp {
    api_url: String,
    token: String,
    active_hall: Hall,
    reduce_motion: bool,
    sound_enabled: bool,
    mini_widget_mode: bool,
    daily_wins_done: [bool; 3],
    textures: XianxiaTextures,
    _managed_backend: Option<ManagedBackend>,
    gameplay: GameplayRuntime,
    inspiration: InspirationRuntime,
    meta_profile: crate::metaphysics::MetaphysicsProfile,
    zen_fusion: ZenFusionRuntime,
    palette: CommandPaletteState,
    gameplay_tab: GameplaySubTab,
    market: MarketRuntime,
    pet: PetRuntime,

    snapshot: Option<Arc<ImmortalSnapshot>>,
    mentor_models: Option<MentorModelsDiscovery>,
    busy: bool,
    status_banner: String,
    error_banner: Option<String>,
    last_action_output: String,
    toasts: Vec<ToastItem>,
    reading_cache: Option<CachedReading>,
    cached_shop_exists: Option<(Instant, bool)>,
    draft_raw_mode: bool,

    tx: Sender<WorkerMsg>,
    rx: Receiver<WorkerMsg>,

    // Onboarding
    onboard_nickname: String,
    onboard_persona: String,
    onboard_path: String,
    onboard_vision: String,

    // Mentor Hall
    mentor_question: String,
    custom_mentor_model: String,
    custom_mentor_base_url: String,
    last_mentor_answer: String,
    active_draft: Option<(String, String, String)>,
    drafting_action_id: Option<String>,
    custom_recipe_name: String,
    custom_recipe_ingredients: String,
    custom_recipe_note: String,
    classic_recipe_idx: usize,
    streaming_active: bool,
    streaming_thinking: String,
    show_thinking: bool,
    selected_persona: String,

    // Lore Vault (私藏秘阁)
    lore_vault: Option<Arc<LoreVaultResponse>>,
    lore_vault_open: bool,
    lore_search_query: String,
    lore_domain_filter: String,
    lore_hybrid_mode: bool,
    lore_selected_note: Option<LoreNoteDetail>,
    lore_delete_confirm: Option<(String, String)>,
    lore_editing: bool,
    lore_edit_title: String,
    lore_edit_source: String,
    lore_edit_tier: String,
    lore_edit_body: String,
    lore_new_domain: String,
    lore_new_tier: String,
    lore_new_title: String,
    lore_new_source: String,
    lore_new_text: String,
    lore_pack_json: String,
    lore_folder_path: String,
    lore_folder_preview: Option<Value>,
    mentor_clear_confirm: bool,

    // Goals & Evidence
    new_goal_title: String,
    new_goal_path: String,
    new_goal_days: i64,
    goal_status_filter: String,
    sect_search_query: String,
    timeline_filter: String,
    title_filter: String,
    git_max_commits: i64,
    artifact_subdir: String,
    connector_type: String,
    connector_file_path: String,

    // Sects & Founding
    custom_sect_name: String,
    custom_sect_path: String,
    custom_sect_creed: String,
    custom_sect_challenge: String,
    disciple_name: String,
    disciple_kind: String,
    disciple_role: String,
    import_pack_json: String,

    // Chronicle & Simulator
    sim_goal_text: String,
    sim_weekly_hours: i64,
    sim_horizon_weeks: i64,
    last_sim_result: Option<Value>,
    last_chronicle_result: Option<Value>,
    chronicle_topic: String,
    chronicle_platform: String,
    chronicle_dispatch_vf: bool,
    knowledge_title: String,
    knowledge_summary: String,
    imp_title: String,
    imp_problem: String,
    imp_hypothesis: String,
    exported_json_preview: String,

    // Sovereignty
    selected_profile_id: Option<String>,
    danger_phrase: String,
    commander_tickets: Option<Arc<CommanderTicketsResponse>>,
    ticket_status_filter: String,
    ticket_decision_confirm: Option<(String, String)>,
    backup_status: Option<crate::backup::BackupStatusSummary>,
    backup_restore_confirm: bool,
}

impl ImmortalApp {
    pub fn new(
        ctx: &egui::Context,
        api_url: String,
        token: String,
        managed_backend: Option<ManagedBackend>,
        startup_err: Option<String>,
    ) -> Self {
        let (tx, rx) = mpsc::channel();
        let textures = XianxiaTextures::load(ctx);
        let init_banner = if let Some(ref mb) = managed_backend {
            format!("灵脉已自动贯通 · 本地数据 {}", mb.data_dir.display())
        } else {
            "正在感应本地万道灵脉...".to_string()
        };
        let mut app = Self {
            api_url,
            token,
            active_hall: Hall::Hub,
            reduce_motion: false,
            sound_enabled: true,
            mini_widget_mode: false,
            daily_wins_done: [false; 3],
            textures,
            _managed_backend: managed_backend,
            gameplay: GameplayRuntime::new(),
            inspiration: InspirationRuntime::new(),
            meta_profile: crate::metaphysics::MetaphysicsProfile::load(),
            zen_fusion: ZenFusionRuntime::new(),
            palette: CommandPaletteState::default(),
            gameplay_tab: GameplaySubTab::Inspiration,
            market: MarketRuntime::new(),
            pet: PetRuntime::new(),
            snapshot: None,
            mentor_models: None,
            busy: false,
            status_banner: init_banner,
            error_banner: startup_err,
            last_action_output: String::new(),
            toasts: Vec::new(),
            reading_cache: None,
            cached_shop_exists: None,
            draft_raw_mode: false,
            tx,
            rx,
            onboard_nickname: "青云散修".to_string(),
            onboard_persona: "warm_daoist".to_string(),
            onboard_path: "yangsheng_dao".to_string(),
            onboard_vision: "稳步精进技艺与身心，以真实行动证道".to_string(),
            mentor_question: String::new(),
            custom_mentor_model: String::new(),
            custom_mentor_base_url: String::new(),
            last_mentor_answer: String::new(),
            active_draft: None,
            drafting_action_id: None,
            custom_recipe_name: String::new(),
            custom_recipe_ingredients: String::new(),
            custom_recipe_note: String::new(),
            classic_recipe_idx: 0,
            streaming_active: false,
            streaming_thinking: String::new(),
            show_thinking: true,
            selected_persona: "warm_daoist".to_string(),
            lore_vault: None,
            lore_vault_open: false,
            lore_search_query: String::new(),
            lore_domain_filter: "all".to_string(),
            lore_hybrid_mode: true,
            lore_selected_note: None,
            lore_delete_confirm: None,
            lore_editing: false,
            lore_edit_title: String::new(),
            lore_edit_source: String::new(),
            lore_edit_tier: "T3".to_string(),
            lore_edit_body: String::new(),
            lore_new_domain: "classics".to_string(),
            lore_new_tier: "T3".to_string(),
            lore_new_title: String::new(),
            lore_new_source: String::new(),
            lore_new_text: String::new(),
            lore_pack_json: String::new(),
            lore_folder_path: "docs".to_string(),
            lore_folder_preview: None,
            mentor_clear_confirm: false,
            new_goal_title: String::new(),
            new_goal_path: "chuangzuo_dao".to_string(),
            new_goal_days: 14,
            goal_status_filter: "all".to_string(),
            sect_search_query: String::new(),
            timeline_filter: "all".to_string(),
            title_filter: "all".to_string(),
            git_max_commits: 5,
            artifact_subdir: "docs".to_string(),
            connector_type: "local_ics_calendar".to_string(),
            connector_file_path: String::new(),
            custom_sect_name: String::new(),
            custom_sect_path: "yangsheng_dao".to_string(),
            custom_sect_creed: "以真实行动炼心证道，不虚妄、不内耗".to_string(),
            custom_sect_challenge: "七日精进试炼：每日记录一次真实产出".to_string(),
            disciple_name: String::new(),
            disciple_kind: "local_member".to_string(),
            disciple_role: "亲传弟子".to_string(),
            import_pack_json: String::new(),
            sim_goal_text: "未来30天稳步完成一项核心个人作品".to_string(),
            sim_weekly_hours: 6,
            sim_horizon_weeks: 4,
            last_sim_result: None,
            last_chronicle_result: None,
            chronicle_topic: String::new(),
            chronicle_platform: "douyin".to_string(),
            chronicle_dispatch_vf: false,
            knowledge_title: String::new(),
            knowledge_summary: String::new(),
            imp_title: String::new(),
            imp_problem: String::new(),
            imp_hypothesis: String::new(),
            exported_json_preview: String::new(),
            selected_profile_id: None,
            danger_phrase: String::new(),
            commander_tickets: None,
            ticket_status_filter: "all".to_string(),
            ticket_decision_confirm: None,
            backup_status: None,
            backup_restore_confirm: false,
        };
        app.trigger_refresh();
        app.trigger_discover_models();
        app.trigger_fetch_tickets();
        app
    }

    fn client(&self) -> ImmortalClient {
        ImmortalClient::new(&self.api_url, &self.token)
    }

    pub(super) fn creator_shop_exists(&mut self) -> bool {
        let now = Instant::now();
        if let Some((checked_at, cached)) = self.cached_shop_exists {
            if now.duration_since(checked_at) < Duration::from_secs(3) {
                return cached;
            }
        }
        let exists = crate::creator::CreatorState::storage_dir()
            .join("creator_shop")
            .join("index.html")
            .exists();
        self.cached_shop_exists = Some((now, exists));
        exists
    }

    fn current_profile_id(&self) -> Option<String> {
        self.selected_profile_id.clone().or_else(|| {
            self.snapshot
                .as_ref()
                .and_then(|s| s.profile.as_ref())
                .map(|p| p.profile_id.clone())
        })
    }

    fn trigger_approval(&mut self, ticket_id: &str, decision: &str) {
        self.busy = true;
        self.error_banner = None;
        let label = if decision == "approve" {
            "审批放行 Commander 工单"
        } else {
            "驳回 Commander 工单"
        };
        self.status_banner = format!("正在执行：{label}...");
        let client = self.client();
        let tid = ticket_id.to_string();
        let dec = decision.to_string();
        let lbl = label.to_string();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let reason = if dec == "approve" {
                "用户在 Rust 万道客户端审批放行修炼任务"
            } else {
                "用户在 Rust 万道客户端驳回修炼任务"
            };
            let res = client.decide_control_approval(&tid, &dec, reason);
            let _ = tx.send(WorkerMsg::ActionDone {
                label: lbl,
                result: res,
                refresh: true,
            });
        });
    }

    fn trigger_fetch_tickets(&mut self) {
        let client = self.client();
        let tx = self.tx.clone();
        let status = self.ticket_status_filter.clone();
        thread::spawn(move || {
            let res = client.get_commander_tickets(&status, 30);
            let _ = tx.send(WorkerMsg::Tickets(res));
        });
    }

    fn trigger_refresh(&mut self) {
        self.busy = true;
        self.error_banner = None;
        let client = self.client();
        let pid = self.current_profile_id();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.fetch_snapshot(pid.as_deref());
            let _ = tx.send(WorkerMsg::Snapshot(res));
        });
    }

    fn trigger_discover_models(&mut self) {
        let client = self.client();
        let base = if self.custom_mentor_base_url.trim().is_empty() {
            None
        } else {
            Some(self.custom_mentor_base_url.clone())
        };
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.fetch_mentor_models(base.as_deref());
            let _ = tx.send(WorkerMsg::MentorModels(res));
        });
    }

    pub(super) fn push_toast(&mut self, msg: impl Into<String>, kind: ToastKind) {
        let text = msg.into();
        if text.trim().is_empty() {
            return;
        }
        if self.toasts.last().map(|t| t.message == text).unwrap_or(false) {
            if let Some(last) = self.toasts.last_mut() {
                last.remaining_secs = if kind == ToastKind::Error { 5.0 } else { 3.5 };
            }
            return;
        }
        let ttl = if kind == ToastKind::Error { 5.0 } else { 3.5 };
        self.toasts.push(ToastItem {
            message: text,
            kind,
            remaining_secs: ttl,
        });
        while self.toasts.len() > 4 {
            self.toasts.remove(0);
        }
    }

    pub(super) fn set_status(&mut self, msg: impl Into<String>, kind: ToastKind) {
        let text = msg.into();
        self.status_banner = text.clone();
        self.push_toast(text, kind);
    }

    fn compute_reading_fingerprint(&self, snap: &ImmortalSnapshot) -> u64 {
        let now_min = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs() / 60)
            .unwrap_or(0);
        let mut h = DefaultHasher::new();
        now_min.hash(&mut h);
        if let Some(ref p) = snap.profile {
            p.profile_id.hash(&mut h);
            p.nickname.hash(&mut h);
            p.mentor_persona.hash(&mut h);
        }
        if let Some(ref g) = snap.growth_summary {
            g.total_score.hash(&mut h);
            g.realm.level.hash(&mut h);
        }
        snap.goals.len().hash(&mut h);
        if let Some(g0) = snap.goals.first() {
            g0.title.hash(&mut h);
        }
        snap.daily_actions.len().hash(&mut h);
        self.inspiration.state.sparks.len().hash(&mut h);
        if let Some(s0) = self.inspiration.state.sparks.first() {
            s0.text.hash(&mut h);
        }
        self.inspiration.state.fused_ideas.len().hash(&mut h);
        self.market.state.vault.len().hash(&mut h);
        self.gameplay.fun.meditation_sessions_completed.hash(&mut h);
        self.gameplay.fun.fortune_draws_count.hash(&mut h);
        self.gameplay.fun.refined_pills.len().hash(&mut h);
        self.zen_fusion.state.realm_theme.short_label().hash(&mut h);
        if let Ok(meta_json) = serde_json::to_string(&self.meta_profile) {
            meta_json.hash(&mut h);
        }
        h.finish()
    }

    pub(super) fn cached_reading_bundle(
        &mut self,
        snap: &ImmortalSnapshot,
    ) -> (
        Arc<crate::metaphysics::MetaphysicsReading>,
        Arc<[crate::metaphysics::EnergyStarterOption; 3]>,
        Arc<[String; 3]>,
        Arc<[(&'static str, String); 3]>,
    ) {
        let fp = self.compute_reading_fingerprint(snap);
        if let Some(ref cached) = self.reading_cache {
            if cached.fingerprint == fp {
                return (
                    Arc::clone(&cached.reading),
                    Arc::clone(&cached.starters),
                    Arc::clone(&cached.easy_wins),
                    Arc::clone(&cached.oracle_prompts),
                );
            }
        }
        let reading = Arc::new(crate::metaphysics::deduce_personal_reading(
            snap,
            &self.inspiration.state,
            &self.market.state,
            &self.gameplay.fun,
            &self.zen_fusion.state,
            &self.meta_profile,
        ));
        let starters = Arc::new(crate::metaphysics::build_three_tier_starters(&reading));
        let easy_wins = Arc::new(crate::metaphysics::deduce_daily_three_easy_wins(
            &reading,
            self.market.state.vault.len(),
            self.inspiration.state.sparks.len(),
        ));
        let oracle_prompts = Arc::new(crate::metaphysics::deduce_mentor_oracle_prompts(
            &reading,
            &self.inspiration.state,
        ));
        self.reading_cache = Some(CachedReading {
            fingerprint: fp,
            reading: Arc::clone(&reading),
            starters: Arc::clone(&starters),
            easy_wins: Arc::clone(&easy_wins),
            oracle_prompts: Arc::clone(&oracle_prompts),
        });
        (reading, starters, easy_wins, oracle_prompts)
    }

    pub(super) fn cached_personal_reading(
        &mut self,
        snap: &ImmortalSnapshot,
    ) -> Arc<crate::metaphysics::MetaphysicsReading> {
        self.cached_reading_bundle(snap).0
    }

    pub(super) fn trigger_fetch_lore_vault(&mut self, query: String, persona: String) {
        let client = self.client();
        let domain = self.lore_domain_filter.clone();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.fetch_lore_vault(&query, &persona, &domain);
            let _ = tx.send(WorkerMsg::LoreVault(res));
        });
    }

    pub(super) fn trigger_fetch_lore_note(&mut self, domain: String, filename: String) {
        let client = self.client();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.fetch_lore_note(&domain, &filename);
            let _ = tx.send(WorkerMsg::LoreNote(res));
        });
    }

    fn trigger_post(&mut self, label: &str, endpoint: &str, payload: Value, refresh: bool) {
        self.busy = true;
        self.error_banner = None;
        self.status_banner = format!("正在执行：{label}...");
        let client = self.client();
        let ep = endpoint.to_string();
        let lbl = label.to_string();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.post_action(&ep, payload).map(|env| env.result);
            let _ = tx.send(WorkerMsg::ActionDone {
                label: lbl,
                result: res,
                refresh,
            });
        });
    }

    fn trigger_mentor_ask_stream(&mut self, label: &str, payload: Value) {
        self.busy = true;
        self.streaming_active = true;
        self.streaming_thinking.clear();
        self.last_mentor_answer.clear();
        self.show_thinking = true;
        self.error_banner = None;
        self.status_banner = format!("⏳ {label}：师尊正在实时推演思考…");
        let client = self.client();
        let lbl = label.to_string();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let mut final_done: Option<Value> = None;
            let mut stream_err: Option<String> = None;
            let res = client.post_mentor_ask_stream(payload, |ev| {
                match ev.get("type").and_then(|t| t.as_str()).unwrap_or("") {
                    "thinking" => {
                        if let Some(d) = ev.get("delta").and_then(|v| v.as_str()) {
                            let _ = tx.send(WorkerMsg::MentorStreamThinking(d.to_string()));
                        }
                    }
                    "content" => {
                        if let Some(d) = ev.get("delta").and_then(|v| v.as_str()) {
                            let _ = tx.send(WorkerMsg::MentorStreamContent(d.to_string()));
                        }
                    }
                    "done" => {
                        final_done = Some(ev);
                    }
                    "error" => {
                        stream_err = Some(
                            ev.get("error")
                                .and_then(|v| v.as_str())
                                .unwrap_or("流式响应异常")
                                .to_string(),
                        );
                    }
                    _ => {}
                }
            });
            let outcome = match res {
                Ok(()) => {
                    if let Some(err) = stream_err {
                        Err(err)
                    } else if let Some(done_val) = final_done {
                        Ok(done_val)
                    } else {
                        Err("流式连接已结束，但未收到最终结果".to_string())
                    }
                }
                Err(e) => Err(e),
            };
            let _ = tx.send(WorkerMsg::MentorStreamDone {
                label: lbl,
                result: outcome,
            });
        });
    }

    fn trigger_export(&mut self) {
        let Some(pid) = self.current_profile_id() else {
            return;
        };
        self.busy = true;
        let client = self.client();
        let tx = self.tx.clone();
        thread::spawn(move || {
            let res = client.fetch_export(&pid);
            let _ = tx.send(WorkerMsg::ExportDone(res));
        });
    }

    fn poll_worker(&mut self) {
        while let Ok(msg) = self.rx.try_recv() {
            match msg {
                WorkerMsg::Snapshot(res) => {
                    self.busy = false;
                    match res {
                        Ok(snap) => {
                            if let Some(ref p) = snap.profile {
                                self.selected_persona = p.mentor_persona.clone();
                                if self.custom_mentor_model.is_empty() {
                                    self.custom_mentor_model =
                                        p.dao_heart.mentor_model.clone().unwrap_or_default();
                                }
                                if self.custom_mentor_base_url.is_empty() {
                                    self.custom_mentor_base_url =
                                        p.dao_heart.mentor_base_url.clone().unwrap_or_default();
                                }
                            }
                            self.status_banner = format!(
                                "已连接本地灵脉 · 规则 {}",
                                if snap.rule_version.is_empty() {
                                    "immortal_v1.0"
                                } else {
                                    &snap.rule_version
                                }
                            );
                            self.snapshot = Some(Arc::new(snap));
                        }
                        Err(e) => {
                            self.error_banner = Some(e.clone());
                            self.status_banner = "未连接后端".to_string();
                            self.push_toast(format!("灵脉连接异常：{e}"), ToastKind::Error);
                        }
                    }
                }
                WorkerMsg::MentorModels(res) => {
                    if let Ok(m) = res {
                        self.mentor_models = Some(m);
                    }
                }
                WorkerMsg::LoreVault(res) => match res {
                    Ok(v) => {
                        self.lore_vault = Some(Arc::new(v));
                    }
                    Err(e) => {
                        self.error_banner = Some(e.clone());
                        self.push_toast(format!("读取私藏秘阁失败：{e}"), ToastKind::Error);
                    }
                },
                WorkerMsg::LoreNote(res) => match res {
                    Ok(note) => {
                        self.lore_editing = false;
                        self.lore_selected_note = Some(note);
                    }
                    Err(e) => {
                        self.error_banner = Some(e.clone());
                        self.push_toast(format!("读取秘阁全文失败：{e}"), ToastKind::Error);
                    }
                },
                WorkerMsg::Tickets(res) => match res {
                    Ok(resp) => {
                        self.commander_tickets = Some(Arc::new(resp));
                    }
                    Err(e) => {
                        self.push_toast(format!("读取治理工单队列失败：{e}"), ToastKind::Warning);
                    }
                },
                WorkerMsg::ActionDone {
                    label,
                    result,
                    refresh,
                } => {
                    self.busy = false;
                    self.drafting_action_id = None;
                    match result {
                        Ok(val) => {
                            let planner_meta = val
                                .get("planner_meta")
                                .or_else(|| val.get("plan").and_then(|p| p.get("planner_meta")));
                            if let Some(pm) = planner_meta {
                                let mode = pm.get("mode").and_then(|m| m.as_str()).unwrap_or("");
                                if mode == "deterministic_fallback" {
                                    let reason = pm
                                        .get("fallback_reason")
                                        .and_then(|r| r.as_str())
                                        .unwrap_or("local_llm_offline");
                                    let base = pm
                                        .get("base_url")
                                        .and_then(|b| b.as_str())
                                        .unwrap_or("");
                                    self.status_banner = format!(
                                        "⚠ {label} 未连上本地大模型（{base} · {reason}），已使用离线模板回复"
                                    );
                                } else if mode == "local_llm" {
                                    let model_id = pm
                                        .get("model_id")
                                        .and_then(|m| m.as_str())
                                        .unwrap_or("local");
                                    let lat = pm
                                        .get("latency_ms")
                                        .and_then(|l| l.as_u64())
                                        .unwrap_or(0);
                                    self.status_banner = format!(
                                        "✓ {label} 已由本地大模型回答（{model_id} · {lat}ms）"
                                    );
                                } else {
                                    self.status_banner = format!("✓ {label} 已完成");
                                }
                            } else {
                                self.status_banner = format!("✓ {label} 已完成");
                            }
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::BreakthroughGong, self.sound_enabled);
                            if let Some(draft_txt) = val.get("draft_content").and_then(|v| v.as_str()) {
                                if !draft_txt.trim().is_empty() {
                                    let d_title = val
                                        .get("title")
                                        .and_then(|v| v.as_str())
                                        .or_else(|| {
                                            val.get("action")
                                                .and_then(|a| a.get("title"))
                                                .and_then(|t| t.as_str())
                                        })
                                        .unwrap_or("分身草稿")
                                        .to_string();
                                    let d_path = val
                                        .get("artifact_abs_path")
                                        .or_else(|| val.get("artifact_path"))
                                        .and_then(|v| v.as_str())
                                        .unwrap_or("")
                                        .to_string();
                                    self.active_draft = Some((d_title, d_path, draft_txt.to_string()));
                                    if val.get("draft_mode").and_then(|v| v.as_str()) == Some("local_llm") {
                                        let m = val.get("draft_model").and_then(|v| v.as_str()).unwrap_or("本地大模型");
                                        self.set_status(
                                            format!("✓ {label} 已由 {m} 生成并弹出草稿预览"),
                                            ToastKind::Success,
                                        );
                                    } else {
                                        self.set_status(
                                            format!("✓ {label} 已打开草稿预览"),
                                            ToastKind::Success,
                                        );
                                    }
                                }
                            }
                            if label.starts_with("向师尊请教") || label.starts_with("测试默认模型") {
                                if let Some(ans) = val.get("answer").and_then(|v| v.as_str()) {
                                    self.last_mentor_answer = ans.to_string();
                                }
                            }
                            if label.starts_with("灵宠本地AI") {
                                if let Some(ans) = val.get("answer").and_then(|v| v.as_str()) {
                                    self.pet.state.mood_line = ans.chars().take(260).collect();
                                    self.pet.state.save();
                                }
                            }
                            if let Some(pretty) = serde_json::to_string_pretty(&val).ok() {
                                self.last_action_output =
                                    pretty.chars().take(1200).collect::<String>();
                            }
                            if label.contains("导出秘阁知识包") {
                                if let Some(pack) = val.get("pack") {
                                    if let Ok(pretty_pack) = serde_json::to_string_pretty(pack) {
                                        self.lore_pack_json = pretty_pack;
                                        let cnt = pack.get("entry_count").and_then(|v| v.as_u64()).unwrap_or(0);
                                        self.set_status(
                                            format!("✓ 已导出私藏秘阁知识包（共 {cnt} 条，含 SHA-256 校验码）"),
                                            ToastKind::Success,
                                        );
                                    }
                                }
                            }
                            if label.contains("导入秘阁知识包") {
                                let imp = val.get("imported_count").and_then(|v| v.as_u64()).unwrap_or(0);
                                let skip = val.get("skipped_duplicates").and_then(|v| v.as_u64()).unwrap_or(0);
                                self.lore_pack_json.clear();
                                self.set_status(
                                    format!("✓ 知识包校验通过：新增 {imp} 条，去重跳过 {skip} 条"),
                                    ToastKind::Success,
                                );
                                self.trigger_fetch_lore_vault(
                                    self.lore_search_query.clone(),
                                    self.selected_persona.clone(),
                                );
                            }
                            if label.contains("预检秘阁目录") || label.contains("批量导入秘阁目录") {
                                let dry = val.get("dry_run").and_then(|v| v.as_bool()).unwrap_or(false);
                                let imp = val.get("imported_count").and_then(|v| v.as_u64()).unwrap_or(0);
                                let skip = val.get("skipped_duplicates").and_then(|v| v.as_u64()).unwrap_or(0);
                                self.lore_folder_preview = Some(val.clone());
                                if dry {
                                    self.set_status(
                                        format!("🔍 目录预检完成：可导入 {imp} 篇，去重跳过 {skip} 篇"),
                                        ToastKind::Info,
                                    );
                                } else {
                                    self.set_status(
                                        format!("✓ 批量导入完成：新增 {imp} 篇，去重跳过 {skip} 篇"),
                                        ToastKind::Success,
                                    );
                                    self.trigger_fetch_lore_vault(
                                        self.lore_search_query.clone(),
                                        self.selected_persona.clone(),
                                    );
                                }
                            }
                            if label.contains("修订秘阁笔记") {
                                if let Some(note_val) = val.get("note") {
                                    if let Ok(parsed) =
                                        serde_json::from_value::<LoreNoteDetail>(note_val.clone())
                                    {
                                        self.lore_selected_note = Some(parsed);
                                    }
                                }
                                self.lore_editing = false;
                                self.set_status(
                                    "✓ 已保存私藏秘阁修订并刷新 Fascon 索引",
                                    ToastKind::Success,
                                );
                                self.trigger_fetch_lore_vault(
                                    self.lore_search_query.clone(),
                                    self.selected_persona.clone(),
                                );
                            }
                            if label.contains("导出隐私脱敏功法包") {
                                let pack_val = val.get("pack").unwrap_or(&val);
                                if let Ok(pretty_pack) = serde_json::to_string_pretty(pack_val) {
                                    self.import_pack_json = pretty_pack;
                                    self.set_status(
                                        "✓ 已导出脱敏功法包并填入下方文本框，可直接复制分享",
                                        ToastKind::Success,
                                    );
                                }
                            }
                            if label.contains("天道路径推演") {
                                self.last_sim_result = Some(val.clone());
                            }
                            if label.contains("生成破境分镜")
                                || label.contains("生成成长报告")
                                || label.contains("交接视频工坊")
                            {
                                self.last_chronicle_result = Some(val.clone());
                            }
                            if label.contains("删除秘阁笔记") {
                                self.lore_selected_note = None;
                                self.lore_delete_confirm = None;
                                self.set_status(
                                    "✓ 已从私藏秘阁移除该笔记并刷新 Fascon 索引",
                                    ToastKind::Success,
                                );
                                self.trigger_fetch_lore_vault(
                                    self.lore_search_query.clone(),
                                    self.selected_persona.clone(),
                                );
                            }
                            if label.contains("私藏秘阁") {
                                self.trigger_fetch_lore_vault(
                                    self.lore_search_query.clone(),
                                    self.selected_persona.clone(),
                                );
                            }
                            if label.contains("Commander 工单") {
                                self.ticket_decision_confirm = None;
                                self.set_status(
                                    format!("✓ {label} 已处理并刷新队列"),
                                    ToastKind::Success,
                                );
                                self.trigger_fetch_tickets();
                            }
                            let toast_kind = if self.status_banner.starts_with('⚠') {
                                ToastKind::Warning
                            } else {
                                ToastKind::Success
                            };
                            self.push_toast(self.status_banner.clone(), toast_kind);
                            if refresh {
                                self.trigger_refresh();
                            }
                        }
                        Err(e) => {
                            let err_msg = format!("{label} 失败: {e}");
                            self.error_banner = Some(err_msg.clone());
                            self.last_mentor_answer = format!("⚠ {label} 失败：{e}");
                            self.push_toast(err_msg, ToastKind::Error);
                        }
                    }
                }
                WorkerMsg::MentorStreamThinking(delta) => {
                    self.streaming_thinking.push_str(&delta);
                }
                WorkerMsg::MentorStreamContent(delta) => {
                    self.last_mentor_answer.push_str(&delta);
                }
                WorkerMsg::MentorStreamDone { label, result } => {
                    self.busy = false;
                    self.streaming_active = false;
                    match result {
                        Ok(val) => {
                            if let Some(ans) = val.get("answer").and_then(|v| v.as_str()) {
                                if !ans.is_empty() {
                                    self.last_mentor_answer = ans.to_string();
                                }
                            }
                            if let Some(pm) = val.get("planner_meta") {
                                let mode = pm.get("mode").and_then(|m| m.as_str()).unwrap_or("");
                                if mode == "deterministic_fallback" {
                                    let reason = pm
                                        .get("fallback_reason")
                                        .and_then(|r| r.as_str())
                                        .unwrap_or("local_llm_offline");
                                    let base = pm.get("base_url").and_then(|b| b.as_str()).unwrap_or("");
                                    self.status_banner = format!(
                                        "⚠ {label} 未连上本地大模型（{base} · {reason}），已使用离线模板回复"
                                    );
                                } else if mode == "local_llm" {
                                    let model_id = pm.get("model_id").and_then(|m| m.as_str()).unwrap_or("local");
                                    let lat = pm.get("latency_ms").and_then(|l| l.as_u64()).unwrap_or(0);
                                    self.status_banner = format!(
                                        "✓ {label} 已由本地大模型实时回答（{model_id} · {lat}ms）"
                                    );
                                } else {
                                    self.status_banner = format!("✓ {label} 已完成");
                                }
                            } else {
                                self.status_banner = format!("✓ {label} 已完成");
                            }
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::BreakthroughGong, self.sound_enabled);
                            let tk = if self.status_banner.starts_with('⚠') {
                                ToastKind::Warning
                            } else {
                                ToastKind::Success
                            };
                            self.push_toast(self.status_banner.clone(), tk);
                            self.trigger_refresh();
                        }
                        Err(e) => {
                            let err_msg = format!("{label} 失败: {e}");
                            self.error_banner = Some(err_msg.clone());
                            self.last_mentor_answer = format!("⚠ {label} 失败：{e}");
                            self.push_toast(err_msg, ToastKind::Error);
                        }
                    }
                }
                WorkerMsg::ExportDone(res) => {
                    self.busy = false;
                    match res {
                        Ok(val) => {
                            self.exported_json_preview =
                                serde_json::to_string_pretty(&val).unwrap_or_default();
                            self.set_status("✓ 已导出个人修炼档案 JSON", ToastKind::Success);
                        }
                        Err(e) => {
                            self.error_banner = Some(e.clone());
                            self.push_toast(format!("导出失败：{e}"), ToastKind::Error);
                        }
                    }
                }
            }
        }
    }

    fn render_sidebar(&mut self, ctx: &egui::Context) {
        egui::SidePanel::left("immortal_sidebar")
            .resizable(false)
            .exact_width(224.0)
            .frame(
                egui::Frame::none()
                    .fill(BG_SIDEBAR)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .inner_margin(egui::Margin::same(14.0_f32)),
            )
            .show(ctx, |ui| {
                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        theme::draw_cinnabar_seal(ui, "道", 36.0);
                        ui.vertical(|ui| {
                            ui.label(theme::kai_text("万道纪元", 24.0, GOLD_BRIGHT));
                            ui.label(
                                RichText::new("Muse Immortal · 国风原生版")
                                    .size(10.5)
                                    .color(TEXT_PARCHMENT),
                            );
                        });
                    });
                    ui.add_space(10.0);

                    let mut switch_to: Option<String> = None;
                    if let Some(snap) = &self.snapshot {
                        if snap.profiles.len() > 1 {
                            let active_id = snap
                                .profile
                                .as_ref()
                                .map(|p| p.profile_id.as_str())
                                .unwrap_or("");
                            egui::ComboBox::from_id_salt("profile_switcher")
                                .selected_text(
                                    snap.profile
                                        .as_ref()
                                        .map(|p| format!("道号: {}", p.nickname))
                                        .unwrap_or_else(|| "切换档案".to_string()),
                                )
                                .width(194.0)
                                .show_ui(ui, |ui| {
                                    for p in &snap.profiles {
                                        if ui
                                            .selectable_label(p.profile_id == active_id, &p.nickname)
                                            .clicked()
                                        {
                                            switch_to = Some(p.profile_id.clone());
                                        }
                                    }
                                });
                            ui.add_space(6.0);
                        }
                        if let (Some(p), Some(g)) = (&snap.profile, &snap.growth_summary) {
                            theme::xianxia_card(ui, GOLD, |ui| {
                                let name_text = if self.gameplay.fun.equipped_title.is_empty() {
                                    RichText::new(&p.nickname)
                                } else {
                                    RichText::new(format!(
                                        "{} 【{}】",
                                        p.nickname, self.gameplay.fun.equipped_title
                                    ))
                                };
                                ui.label(
                                    name_text
                                        .size(14.5)
                                        .color(GOLD_BRIGHT)
                                        .strong(),
                                );
                                ui.horizontal_wrapped(|ui| {
                                    theme::pill(
                                        ui,
                                        &format!("Lv.{} {}", g.realm.level, g.realm.name),
                                        GOLD_SOFT,
                                        GOLD,
                                    );
                                });
                                ui.add_space(4.0);
                                let stones = self.market.state.available_stones(
                                    snap,
                                    self.gameplay.fun.meditation_sessions_completed,
                                );
                                ui.label(
                                    RichText::new(format!(
                                        "道果 {} · 距下境 {} · 灵石 {}",
                                        g.total_score, g.realm.points_to_next, stones
                                    ))
                                    .size(11.5)
                                    .color(TEXT_MUTED),
                                );
                            });
                        }
                    }
                    if let Some(new_pid) = switch_to {
                        self.selected_profile_id = Some(new_pid);
                        self.trigger_refresh();
                    }

                    ui.add_space(12.0);
                    let theme_accent = self.zen_fusion.state.realm_theme.accent_color();
                    let theme_soft = self.zen_fusion.state.realm_theme.accent_soft();
                    let pending_approvals = self
                        .commander_tickets
                        .as_ref()
                        .map(|t| t.counts.waiting_approval)
                        .unwrap_or(0);
                    let settings_label = if pending_approvals > 0 {
                        format!("灵脉设置 · {pending_approvals} 待审")
                    } else {
                        "灵脉设置 · 数据主权".to_string()
                    };
                    let nav_items: [(Hall, &str, &str); 9] = [
                        (Hall::Hub, "问道中枢 · 每日功课", "^1"),
                        (Hall::Gameplay, "灵感奇遇 · 灵厨打坐", "^2"),
                        (Hall::Market, "下山坊市 · 攻略寻缘", "^3"),
                        (Hall::Pet, "伴生灵宠 · 灵感书童", "^4"),
                        (Hall::Mentor, "师尊问道 · 本地模型", "^5"),
                        (Hall::Goals, "大道志向 · 证据连接", "^6"),
                        (Hall::Sects, "万道宗门 · 开宗招徒", "^7"),
                        (Hall::Chronicle, "推演纪元 · 数字分身", "^8"),
                        (Hall::Settings, settings_label.as_str(), "^9"),
                    ];
                    for (hall, label, shortcut) in nav_items {
                        let selected = self.active_hall == hall;
                        if theme::sidebar_nav_button(
                            ui,
                            label,
                            shortcut,
                            selected,
                            theme_accent,
                            theme_soft,
                        )
                        .clicked()
                        {
                            self.active_hall = hall;
                        }
                        ui.add_space(2.0);
                    }

                    ui.add_space(10.0);
                    ui.separator();
                    ui.add_space(6.0);
                    ui.checkbox(&mut self.sound_enabled, "🔔 国风仙音音效");
                    ui.checkbox(&mut self.reduce_motion, "低功耗静心模式");
                    ui.horizontal(|ui| {
                        if ui.small_button("↻ 同步灵脉").clicked() {
                            self.trigger_refresh();
                        }
                        if ui.small_button("🪟 迷你挂件").clicked() {
                            self.enter_mini_widget(ctx);
                        }
                    });
                    ui.add_space(6.0);
                    ui.label(
                        RichText::new("本地优先 · 全程 D 盘缓存\n不伪造修为 / 不编造在线玩家")
                            .size(10.5)
                            .color(TEXT_MUTED),
                    );
                });
            });
    }

    fn render_top_bar(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("immortal_topbar")
            .frame(
                egui::Frame::none()
                    .fill(BG_SIDEBAR)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .inner_margin(egui::Margin::symmetric(16.0_f32, 8.0_f32)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    if self.busy {
                        ui.spinner();
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("连接配置").clicked() {
                            self.active_hall = Hall::Settings;
                        }
                        if ui.button("迷你挂件").clicked() {
                            self.enter_mini_widget(ctx);
                        }
                        let th_lbl = self.zen_fusion.state.realm_theme.short_label();
                        if ui
                            .button(RichText::new(th_lbl).color(VIOLET))
                            .on_hover_text("一键切换万象意境主题（玄墨鎏金 / 青翠竹海 / 丹霞落日 / 星海太虚）")
                            .clicked()
                        {
                            self.cycle_realm_theme();
                        }
                        let amb_lbl = self.zen_fusion.state.ambient_scene.short_label();
                        if ui
                            .button(RichText::new(amb_lbl).color(JADE))
                            .on_hover_text("一键切换山海氛围白噪音（竹雨 / 清溪 / 禅鸣 / 松风 / 静谧）")
                            .clicked()
                        {
                            self.cycle_ambient_scene();
                        }
                        if ui
                            .button(RichText::new("Ctrl+K 神念令").color(GOLD_BRIGHT))
                            .on_hover_text("打开全局极速命令面板（Ctrl+K）")
                            .clicked()
                        {
                            self.palette.open = !self.palette.open;
                        }
                        ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                            let llm_ready = self
                                .mentor_models
                                .as_ref()
                                .map(|m| !m.available_models.is_empty())
                                .unwrap_or(false);
                            let (dot_col, dot_tip) = if self.snapshot.is_some() && llm_ready {
                                (JADE, "灵脉已连通 · 本地大模型就绪")
                            } else if self.snapshot.is_some() {
                                (GOLD, "灵脉已连通 · 本地大模型待唤醒")
                            } else {
                                (CRIMSON, "尚未连接本地 Muse 后端")
                            };
                            let (dot_rect, dot_resp) =
                                ui.allocate_exact_size(Vec2::new(10.0, 10.0), egui::Sense::hover());
                            ui.painter().circle_filled(
                                dot_rect.center(),
                                4.5,
                                dot_col.gamma_multiply(0.32),
                            );
                            ui.painter().circle_filled(dot_rect.center(), 3.0, dot_col);
                            dot_resp.on_hover_text(dot_tip);
                            ui.add(
                                egui::Label::new(
                                    RichText::new(&self.status_banner).size(12.5).color(JADE),
                                )
                                .truncate(),
                            );
                        });
                    });
                });
                let mut clear_err = false;
                let mut copied_err = false;
                if let Some(err) = self.error_banner.as_deref() {
                    ui.add_space(4.0);
                    egui::Frame::none()
                        .fill(CRIMSON_SOFT)
                        .stroke(Stroke::new(1.0_f32, CRIMSON))
                        .rounding(Rounding::same(6.0))
                        .inner_margin(egui::Margin::symmetric(10.0, 5.0))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                ui.label(RichText::new(err).color(CRIMSON).size(12.0));
                                if ui.small_button("📋 复制报错").clicked() {
                                    ui.ctx().copy_text(err.to_string());
                                    copied_err = true;
                                }
                                if ui.small_button("关闭").clicked() {
                                    clear_err = true;
                                }
                            });
                        });
                }
                if clear_err {
                    self.error_banner = None;
                }
                if copied_err {
                    self.set_status("📋 已复制报错信息到剪贴板", ToastKind::Info);
                }
            });
    }

    fn render_onboarding(&mut self, ui: &mut egui::Ui) {
        theme::draw_banner_header(
            ui,
            self.textures.hero_banner.as_ref(),
            "启",
            "初入万道仙途 · 灵根启灵",
            "水墨观心，以现实微行动证道 · 非必要不输入，点选道途即刻开修",
            148.0,
        );
        ui.add_space(12.0);

        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label("道号：");
                let nw = (ui.available_width() - 56.0).clamp(160.0, 320.0);
                ui.add(
                    egui::TextEdit::singleline(&mut self.onboard_nickname)
                        .hint_text("起一个喜欢的道号/昵称")
                        .desired_width(nw),
                );
            });
            ui.add_space(8.0);
            ui.label(RichText::new("选择主修道途（零输入一键选定）：").color(JADE));
            ui.horizontal_wrapped(|ui| {
                let presets = [
                    ("yangsheng_dao", "养生道 · 本草炼丹与作息"),
                    ("chuangzuo_dao", "创作道 · 软件与作品产出"),
                    ("xinjing_dao", "心境道 · 垂钓静心与专注"),
                    ("jiyi_dao", "技艺道 · 专业手艺精进"),
                    ("tipo_dao", "体魄道 · 运动元气强身"),
                    ("caifu_dao", "财富道 · 项目交付与资粮"),
                ];
                for (key, label) in presets {
                    let sel = self.onboard_path == key;
                    if ui.selectable_label(sel, label).clicked() {
                        self.onboard_path = key.to_string();
                    }
                }
            });

            ui.add_space(8.0);
            ui.label(RichText::new("选择师尊风格：").color(AZURE));
            ui.horizontal_wrapped(|ui| {
                let personas = [
                    ("warm_daoist", "温和道长 · 循循善诱"),
                    ("strict_sword", "严厉剑修 · 直指要害"),
                    ("calm_strategist", "冷静谋士 · 拆解推演"),
                    ("companion_sage", "同行知己 · 轻松共修"),
                ];
                for (key, label) in personas {
                    if ui.selectable_label(self.onboard_persona == key, label).clicked() {
                        self.onboard_persona = key.to_string();
                    }
                }
            });

            ui.add_space(8.0);
            let mut enter_onboard = false;
            ui.horizontal_wrapped(|ui| {
                ui.label("道心愿景（可选）：");
                let vw = (ui.available_width() - 124.0).clamp(180.0, 420.0);
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut self.onboard_vision)
                        .hint_text("如：每天稳步创作与调养身心（回车启灵）")
                        .desired_width(vw),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    enter_onboard = true;
                }
            });

            ui.add_space(12.0);
            if theme::gold_button(ui, "✦ 踏入万道仙途").clicked() || enter_onboard {
                let payload = json!({
                    "nickname": self.onboard_nickname.trim(),
                    "mentor_persona": self.onboard_persona,
                    "selected_paths": [self.onboard_path],
                    "dao_heart": {
                        "vision": self.onboard_vision.trim(),
                        "weekly_hours": 6.0,
                        "interests": [self.onboard_path],
                        "boundaries": "绝不牺牲睡眠与健康"
                    }
                });
                self.trigger_post("创建修仙档案", "/api/v1/immortal/profile", payload, true);
            }
        });
    }

    fn reload_all_local_states(&mut self) {
        self.inspiration.state = inspiration::InspirationState::load();
        self.market.creator.state = crate::creator::CreatorState::load();
        self.market.state = crate::market::MarketState::load();
        self.market.adventure.state = crate::adventure::AdventureState::load();
        self.market.fellowship.state = crate::fellowship::FellowshipState::load();
        self.pet.state = pet::PetState::load();
        self.gameplay.fun = gameplay::FunState::load();
        self.zen_fusion.state = zen_fusion::ZenFusionState::load();
        self.meta_profile = crate::metaphysics::MetaphysicsProfile::load();
    }

    fn run_publish_full_universe(&mut self) {
        let snap = self
            .snapshot
            .clone()
            .unwrap_or_else(|| Arc::new(ImmortalSnapshot::default()));
        let base = crate::creator::CreatorState::storage_dir();
        match cosmos::publish_full_universe_suite(
            &snap,
            &self.inspiration.state,
            &self.market.creator.state,
            &self.gameplay.fun,
            &self.market.adventure.state,
            &self.market.fellowship.state,
            &self.zen_fusion.state,
            &self.pet.state,
            &self.market.state,
            &base,
        ) {
            Ok(rep) => {
                self.cached_shop_exists = None;
                #[cfg(target_os = "windows")]
                {
                    let _ = std::process::Command::new("cmd")
                        .args(["/C", "start", "", &rep.portal_path.display().to_string()])
                        .spawn();
                }
                let audit_tag = if rep.audit.privacy_clean && rep.audit.broken_links.is_empty() {
                    format!(
                        "体检绿灯（{} 页 · 0 断链 · 0 隐私泄漏）",
                        rep.audit.html_pages_checked
                    )
                } else {
                    format!(
                        "体检提醒：{} 断链 / {} 隐私告警",
                        rep.audit.broken_links.len(),
                        rep.audit.leaked_files.len()
                    )
                };
                self.set_status(
                    format!(
                        "🚀 已一键构建全站个人数字宇宙（{} 项文件已同步至 creator_shop/ · {}）并打开门户！",
                        rep.generated_files.len(),
                        audit_tag
                    ),
                    ToastKind::Success,
                );
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            Err(e) => {
                self.set_status(e, ToastKind::Error);
            }
        }
    }

    fn run_full_backup(&mut self) {
        self.inspiration.state.save();
        self.market.creator.state.save();
        self.market.state.save();
        self.market.adventure.state.save();
        self.market.fellowship.state.save();
        self.pet.state.save();
        self.gameplay.fun.save();
        self.zen_fusion.state.save();
        let dir = crate::backup::data_dir();
        match crate::backup::export_full_backup(&dir) {
            Ok((path, count)) => {
                self.backup_status = Some(crate::backup::inspect_backup_status(&dir));
                self.backup_restore_confirm = false;
                self.set_status(
                    format!("乾坤袋全量备份成功（{} 份资产）：{}", count, path.display()),
                    ToastKind::Success,
                );
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            Err(e) => {
                self.set_status(e, ToastKind::Error);
            }
        }
    }

    fn render_toasts(&mut self, ctx: &egui::Context) {
        if self.toasts.is_empty() {
            return;
        }
        let mut dismiss_idx: Option<usize> = None;
        egui::Area::new(egui::Id::new("xianxia_toast_overlay"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::RIGHT_BOTTOM, egui::vec2(-16.0, -16.0))
            .show(ctx, |ui| {
                ui.set_max_width(360.0);
                for (idx, toast) in self.toasts.iter().enumerate() {
                    let alpha = (toast.remaining_secs / 0.6).clamp(0.0, 1.0);
                    let (accent, bg) = match toast.kind {
                        ToastKind::Success => (JADE, egui::Color32::from_rgba_unmultiplied(12, 34, 34, (232.0 * alpha) as u8)),
                        ToastKind::Info => (GOLD_BRIGHT, egui::Color32::from_rgba_unmultiplied(28, 28, 40, (232.0 * alpha) as u8)),
                        ToastKind::Warning => (GOLD, egui::Color32::from_rgba_unmultiplied(40, 32, 16, (235.0 * alpha) as u8)),
                        ToastKind::Error => (CRIMSON, egui::Color32::from_rgba_unmultiplied(46, 18, 24, (238.0 * alpha) as u8)),
                    };
                    let resp = egui::Frame::none()
                        .fill(bg)
                        .stroke(Stroke::new(1.2_f32, accent.gamma_multiply(alpha)))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::symmetric(12.0, 8.0))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(
                                    RichText::new(&toast.message)
                                        .size(12.0)
                                        .color(TEXT_MAIN.gamma_multiply(alpha)),
                                );
                            });
                        })
                        .response
                        .interact(egui::Sense::click());
                    if resp.clicked() {
                        dismiss_idx = Some(idx);
                    }
                    ui.add_space(6.0);
                }
            });
        if let Some(i) = dismiss_idx {
            if i < self.toasts.len() {
                self.toasts.remove(i);
            }
        }
    }
}

impl eframe::App for ImmortalApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll_worker();
        let (now_time, dt) = ctx.input(|i| (i.time, i.stable_dt.min(0.1)));
        self.gameplay.tick(now_time, dt);
        for t in &mut self.toasts {
            t.remaining_secs -= dt;
        }
        self.toasts.retain(|t| t.remaining_secs > 0.0);
        if self.busy
            || self.streaming_active
            || self.gameplay.med_running
            || self.gameplay.alchemy_brewing_secs > 0.0
            || self.gameplay.celebration_secs > 0.0
            || !self.toasts.is_empty()
        {
            ctx.request_repaint_after(std::time::Duration::from_millis(33));
        } else if !self.reduce_motion {
            ctx.request_repaint_after(std::time::Duration::from_millis(66));
        } else {
            ctx.request_repaint_after(std::time::Duration::from_millis(250));
        }

        // Global keyboard shortcuts: F5 refresh, Ctrl/Cmd+K palette, Ctrl/Cmd+1..9 halls, Ctrl/Cmd+Shift+T/A/M
        if ctx.input(|i| i.key_pressed(egui::Key::F5)) {
            self.trigger_refresh();
        }
        let (toggle_palette, switch_hall, cycle_theme, cycle_ambient, enter_mini) = ctx.input(|i| {
            let cmd = i.modifiers.command;
            let shift = i.modifiers.shift;
            let mut hall = None;
            if cmd && !shift {
                if i.key_pressed(egui::Key::Num1) { hall = Some(Hall::Hub); }
                if i.key_pressed(egui::Key::Num2) { hall = Some(Hall::Gameplay); }
                if i.key_pressed(egui::Key::Num3) { hall = Some(Hall::Market); }
                if i.key_pressed(egui::Key::Num4) { hall = Some(Hall::Pet); }
                if i.key_pressed(egui::Key::Num5) { hall = Some(Hall::Mentor); }
                if i.key_pressed(egui::Key::Num6) { hall = Some(Hall::Goals); }
                if i.key_pressed(egui::Key::Num7) { hall = Some(Hall::Sects); }
                if i.key_pressed(egui::Key::Num8) { hall = Some(Hall::Chronicle); }
                if i.key_pressed(egui::Key::Num9) { hall = Some(Hall::Settings); }
            }
            (
                cmd && !shift && i.key_pressed(egui::Key::K),
                hall,
                cmd && shift && i.key_pressed(egui::Key::T),
                cmd && shift && i.key_pressed(egui::Key::A),
                cmd && shift && i.key_pressed(egui::Key::M),
            )
        });
        if toggle_palette {
            self.palette.open = !self.palette.open;
            self.palette.selected_idx = 0;
        }
        if let Some(hall) = switch_hall {
            self.active_hall = hall;
        }
        if cycle_theme {
            self.cycle_realm_theme();
        }
        if cycle_ambient {
            self.cycle_ambient_scene();
        }
        if enter_mini {
            if self.mini_widget_mode {
                self.exit_mini_widget(ctx);
            } else {
                self.enter_mini_widget(ctx);
            }
        }

        if self.mini_widget_mode {
            self.render_mini_widget(ctx);
            return;
        }

        theme::apply_responsive_spacing(ctx);
        let compact = theme::is_compact_viewport(ctx);
        if compact {
            egui::TopBottomPanel::bottom("compact_adaptive_nav")
                .frame(
                    egui::Frame::none()
                        .fill(theme::BG_SIDEBAR)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .inner_margin(egui::Margin::symmetric(8.0_f32, 6.0_f32)),
                )
                .show(ctx, |ui| {
                    egui::ScrollArea::horizontal()
                        .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::AlwaysHidden)
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                for (hall, lbl) in [
                                    (Hall::Hub, "🏠 总览"),
                                    (Hall::Gameplay, "☯ 灵感"),
                                    (Hall::Market, "🏮 造物"),
                                    (Hall::Pet, "🐾 灵宠"),
                                    (Hall::Mentor, "🧠 师尊"),
                                    (Hall::Goals, "🌱 目标"),
                                    (Hall::Sects, "🏯 宗门"),
                                    (Hall::Chronicle, "📜 纪年"),
                                    (Hall::Settings, "⚙ 设置"),
                                ] {
                                    let active = self.active_hall == hall;
                                    if ui
                                        .selectable_label(
                                            active,
                                            RichText::new(lbl)
                                                .size(12.5)
                                                .color(if active { GOLD_BRIGHT } else { TEXT_MAIN }),
                                        )
                                        .clicked()
                                    {
                                        self.active_hall = hall;
                                    }
                                }
                            });
                        });
                });
        } else {
            self.render_sidebar(ctx);
        }
        self.render_top_bar(ctx);

        let panel_margin = if compact { 8.0_f32 } else { 16.0_f32 };
        egui::CentralPanel::default()
            .frame(
                egui::Frame::none()
                    .fill(theme::BG_DEEP)
                    .inner_margin(egui::Margin::same(panel_margin)),
            )
            .show(ctx, |ui| {
                let panel_rect = ui.max_rect().expand(panel_margin);
                theme::paint_xianxia_backdrop(ui, panel_rect, &self.textures, self.reduce_motion);
                zen_fusion::paint_realm_theme_overlay(
                    ui,
                    panel_rect,
                    self.zen_fusion.state.realm_theme,
                );
                zen_fusion::paint_ambient_particles(
                    ui,
                    panel_rect,
                    self.zen_fusion.state.ambient_scene,
                    self.reduce_motion,
                );
                gameplay::draw_celebration_burst(ui, panel_rect, self.gameplay.celebration_secs, self.reduce_motion);
                let scroll = if compact {
                    egui::ScrollArea::both()
                } else {
                    egui::ScrollArea::vertical()
                };
                scroll.show(ui, |ui| {
                    let snap_clone = self.snapshot.clone();
                    match self.active_hall {
                        Hall::Settings => self.render_settings(ui, snap_clone.as_deref()),
                        _ => match snap_clone.as_deref() {
                            Some(s) if s.needs_onboarding => self.render_onboarding(ui),
                            Some(s) => match self.active_hall {
                                Hall::Hub => self.render_hub(ui, s),
                                Hall::Gameplay => self.render_gameplay(ui, s),
                                Hall::Market => {
                                    let med_cnt = self.gameplay.fun.meditation_sessions_completed;
                                    let m_out = self.market.render_hall(
                                        ui,
                                        s,
                                        med_cnt,
                                        self.inspiration.state.sparks.len(),
                                        self.inspiration.state.fused_ideas.len(),
                                        self.inspiration.state.serendipity_stamps,
                                    );
                                    if m_out.celebrate {
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    if let Some(prompt) = m_out.ask_llm_prompt {
                                        if let Some(pid) = self.current_profile_id() {
                                            self.trigger_post(
                                                "造物坊 · 本地AI润色卖点",
                                                "/api/v1/immortal/mentor/ask",
                                                json!({
                                                    "profile_id": pid,
                                                    "question": prompt
                                                }),
                                                false,
                                            );
                                        }
                                    }
                                }
                                Hall::Pet => {
                                    let oracle_reading = self.cached_personal_reading(s);
                                    let outcome = pet::render_pet_hall(
                                        ui,
                                        &mut self.pet,
                                        &mut self.gameplay.fun,
                                        &mut self.market.state,
                                        s,
                                        &oracle_reading,
                                        self.reduce_motion,
                                    );
                                    if outcome.celebrate {
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    if let Some((spark_text, tag)) = outcome.save_spark {
                                        let _ = self.inspiration.state.add_spark(&spark_text, &tag);
                                        self.set_status(
                                            "已将灵宠观象天机笺收入灵光匣！",
                                            ToastKind::Success,
                                        );
                                    }
                                    if let Some((title, body)) = outcome.confirm_micro_step {
                                        audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
                                        if let Some(pid) = self.current_profile_id() {
                                            self.trigger_post(
                                                &title,
                                                "/api/v1/immortal/events/record",
                                                json!({
                                                    "profile_id": pid,
                                                    "event_type": "user_confirmed",
                                                    "dimension": "xinjing",
                                                    "reason": format!("灵宠伴修微步完成：{} — {}", title, body)
                                                }),
                                                true,
                                            );
                                        }
                                    }
                                    if let Some(prompt) = outcome.ask_local_llm {
                                        if let Some(pid) = self.current_profile_id() {
                                            self.trigger_post(
                                                "灵宠本地AI读藏经阁回话",
                                                "/api/v1/immortal/mentor/ask",
                                                json!({
                                                    "profile_id": pid,
                                                    "question": prompt
                                                }),
                                                false,
                                            );
                                        }
                                    }
                                }
                                Hall::Mentor => self.render_mentor(ui, s),
                                Hall::Goals => self.render_goals(ui, s),
                                Hall::Sects => self.render_sects(ui, s),
                                Hall::Chronicle => self.render_chronicle(ui, s),
                                Hall::Settings => unreachable!(),
                            },
                            None => {
                                theme::xianxia_card(ui, GOLD, |ui| {
                                    ui.label(
                                        RichText::new("等待连接本地 Muse Immortal 后端...")
                                            .size(16.0)
                                            .color(GOLD),
                                    );
                                    ui.label(
                                        RichText::new(format!("当前目标地址：{}", self.api_url))
                                            .color(TEXT_MUTED),
                                    );
                                    ui.add_space(4.0);
                                    ui.horizontal_wrapped(|ui| {
                                        if ui.button("↻ 重试连接").clicked() {
                                            self.trigger_refresh();
                                        }
                                        if ui.button("⚙ 前往连接配置").clicked() {
                                            self.active_hall = Hall::Settings;
                                        }
                                    });
                                });
                            }
                        },
                    }
                });
            });

        if let Some((d_title, d_path, d_content)) = self.active_draft.as_ref() {
            let mut open = true;
            let mut close_draft = ctx.input(|i| i.key_pressed(egui::Key::Escape));
            let mut copied_draft = false;
            let mut spark_to_save: Option<String> = None;
            egui::Window::new(format!("📜 分身草稿 · {}", d_title))
                .id(egui::Id::new("action_draft_preview_modal"))
                .open(&mut open)
                .collapsible(false)
                .resizable(true)
                .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
                .default_size(egui::vec2(700.0, 480.0))
                .frame(
                    egui::Frame::window(&ctx.style())
                        .fill(theme::BG_CARD)
                        .stroke(Stroke::new(1.5_f32, GOLD_BRIGHT))
                        .rounding(Rounding::same(10.0_f32))
                        .inner_margin(egui::Margin::same(14.0_f32)),
                )
                .show(ctx, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        if theme::gold_button(ui, "📋 复制草稿").clicked() {
                            ui.ctx().copy_text(d_content.clone());
                            copied_draft = true;
                        }
                        if ui.button("⚡ 收入灵光匣").clicked() {
                            let trimmed = d_content.trim();
                            let excerpt = trimmed
                                .char_indices()
                                .nth(160)
                                .map(|(i, _)| &trimmed[..i])
                                .unwrap_or(trimmed);
                            spark_to_save = Some(format!("【分身草稿·{}】{}", d_title, excerpt));
                        }
                        if !d_path.is_empty() && ui.button("📂 打开本地文件").clicked() {
                            #[cfg(windows)]
                            {
                                let _ = std::process::Command::new("cmd")
                                    .args(["/C", "start", "", d_path])
                                    .spawn();
                            }
                        }
                        ui.selectable_value(&mut self.draft_raw_mode, false, "✨ 排版视图");
                        ui.selectable_value(&mut self.draft_raw_mode, true, "📝 原始文本");
                        if ui.button("✕ 关闭").clicked() {
                            close_draft = true;
                        }
                    });
                    if !d_path.is_empty() {
                        ui.add_space(4.0);
                        ui.label(
                            RichText::new(format!("本地路径：{}", d_path))
                                .size(11.0)
                                .color(TEXT_MUTED),
                        );
                    }
                    ui.add_space(8.0);
                    ui.separator();
                    ui.add_space(6.0);
                    egui::ScrollArea::vertical()
                        .id_salt("action_draft_preview_scroll")
                        .auto_shrink([false, false])
                        .max_height(380.0)
                        .show(ui, |ui| {
                            if self.draft_raw_mode {
                                let mut preview_ref = d_content.as_str();
                                ui.add(
                                    egui::TextEdit::multiline(&mut preview_ref)
                                        .desired_width(f32::INFINITY)
                                        .frame(false)
                                        .font(egui::TextStyle::Body)
                                        .text_color(TEXT_MAIN)
                                        .interactive(false),
                                );
                            } else {
                                theme::render_styled_markdown(ui, d_content);
                            }
                        });
                });
            if copied_draft {
                self.set_status("已复制草稿全文到剪贴板", ToastKind::Info);
            }
            if let Some(spark_txt) = spark_to_save {
                match self.inspiration.state.add_spark(&spark_txt, "分身草稿") {
                    Ok(_) => {
                        self.inspiration.state.save();
                        self.set_status("已将分身草稿摘要收入灵光匣", ToastKind::Success);
                    }
                    Err(e) => {
                        self.set_status(format!("收入灵光匣失败：{e}"), ToastKind::Error);
                    }
                }
            }
            if !open || close_draft {
                self.active_draft = None;
            }
        }

        self.render_toasts(ctx);

        if let Some(act) = zen_fusion::render_command_palette(ctx, &mut self.palette) {
            self.execute_palette_action(ctx, act);
        }
    }
}
