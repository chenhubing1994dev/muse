use crate::api::ImmortalClient;
use crate::audio::{self, SfxKind};
use crate::backend::ManagedBackend;
use crate::cosmos;
use crate::gameplay::{self, GameplayRuntime, FORTUNE_SLIPS};
use crate::inspiration::{self, InspirationRuntime};
use crate::market::MarketRuntime;
use crate::models::{ImmortalSnapshot, MentorModelsDiscovery};
use crate::pet::{self, PetRuntime};
use crate::theme::{
    self, XianxiaTextures, AZURE, AZURE_SOFT, BG_CARD_ALT, BG_SIDEBAR, BORDER_SUBTLE, CRIMSON,
    CRIMSON_SOFT, GOLD, GOLD_BRIGHT, GOLD_SOFT, JADE, JADE_SOFT, TEXT_MAIN, TEXT_MUTED,
    TEXT_PARCHMENT, VIOLET,
};
use crate::zen_fusion::{self, CommandPaletteState, PaletteAction, ZenFusionRuntime};
use eframe::egui::{self, RichText, Rounding, Stroke, Vec2};
use serde_json::{json, Value};
use std::sync::mpsc::{self, Receiver, Sender};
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
    ActionDone {
        label: String,
        result: Result<Value, String>,
        refresh: bool,
    },
    ExportDone(Result<Value, String>),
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

    snapshot: Option<ImmortalSnapshot>,
    mentor_models: Option<MentorModelsDiscovery>,
    busy: bool,
    status_banner: String,
    error_banner: Option<String>,
    last_action_output: String,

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
    selected_persona: String,

    // Goals & Evidence
    new_goal_title: String,
    new_goal_path: String,
    new_goal_days: i64,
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
    knowledge_title: String,
    knowledge_summary: String,
    exported_json_preview: String,

    // Sovereignty
    selected_profile_id: Option<String>,
    danger_phrase: String,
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
            selected_persona: "warm_daoist".to_string(),
            new_goal_title: String::new(),
            new_goal_path: "chuangzuo_dao".to_string(),
            new_goal_days: 14,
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
            knowledge_title: String::new(),
            knowledge_summary: String::new(),
            exported_json_preview: String::new(),
            selected_profile_id: None,
            danger_phrase: String::new(),
        };
        app.trigger_refresh();
        app.trigger_discover_models();
        app
    }

    fn client(&self) -> ImmortalClient {
        ImmortalClient::new(&self.api_url, &self.token)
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
                            self.snapshot = Some(snap);
                        }
                        Err(e) => {
                            self.error_banner = Some(e);
                            self.status_banner = "未连接后端".to_string();
                        }
                    }
                }
                WorkerMsg::MentorModels(res) => {
                    if let Ok(m) = res {
                        self.mentor_models = Some(m);
                    }
                }
                WorkerMsg::ActionDone {
                    label,
                    result,
                    refresh,
                } => {
                    self.busy = false;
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
                            if refresh {
                                self.trigger_refresh();
                            }
                        }
                        Err(e) => {
                            self.error_banner = Some(format!("{label} 失败: {e}"));
                        }
                    }
                }
                WorkerMsg::ExportDone(res) => {
                    self.busy = false;
                    match res {
                        Ok(val) => {
                            self.exported_json_preview =
                                serde_json::to_string_pretty(&val).unwrap_or_default();
                            self.status_banner = "✓ 已导出个人修炼档案 JSON".to_string();
                        }
                        Err(e) => self.error_banner = Some(e),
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
                                .map(|p| p.profile_id.clone())
                                .unwrap_or_default();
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
                                let title_suffix = if self.gameplay.fun.equipped_title.is_empty() {
                                    String::new()
                                } else {
                                    format!(" 【{}】", self.gameplay.fun.equipped_title)
                                };
                                ui.label(
                                    RichText::new(format!("{}{}", p.nickname, title_suffix))
                                        .size(14.5)
                                        .color(GOLD_BRIGHT)
                                        .strong(),
                                );
                                ui.horizontal(|ui| {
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
                    let nav_items = [
                        (Hall::Hub, "问道中枢 · 每日功课"),
                        (Hall::Gameplay, "灵感奇遇 · 灵厨打坐"),
                        (Hall::Market, "下山坊市 · 攻略寻缘"),
                        (Hall::Pet, "伴生灵宠 · 灵感书童"),
                        (Hall::Mentor, "师尊问道 · 本地模型"),
                        (Hall::Goals, "大道志向 · 证据连接"),
                        (Hall::Sects, "万道宗门 · 开宗招徒"),
                        (Hall::Chronicle, "推演纪元 · 数字分身"),
                        (Hall::Settings, "灵脉设置 · 数据主权"),
                    ];
                    for (hall, label) in nav_items {
                        let selected = self.active_hall == hall;
                        let btn = egui::Button::new(
                            RichText::new(label)
                                .size(13.5)
                                .color(if selected { GOLD } else { TEXT_MAIN }),
                        )
                        .fill(if selected { GOLD_SOFT } else { BG_SIDEBAR })
                        .stroke(Stroke::new(
                            1.0_f32,
                            if selected { GOLD } else { BORDER_SUBTLE },
                        ))
                        .min_size(Vec2::new(194.0, 34.0))
                        .rounding(Rounding::same(7.0));
                        if ui.add(btn).clicked() {
                            self.active_hall = hall;
                        }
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
                    ui.label(RichText::new(&self.status_banner).size(12.5).color(JADE));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("连接配置").clicked() {
                            self.active_hall = Hall::Settings;
                        }
                        if ui.button("🪟 迷你挂件").clicked() {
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
                            .button(RichText::new("⌘ Ctrl+K 神念令").color(GOLD_BRIGHT))
                            .on_hover_text("打开全局极速命令面板（Ctrl+K）")
                            .clicked()
                        {
                            self.palette.open = !self.palette.open;
                        }
                        ui.label(RichText::new("Ctrl+K 命令 · F5 刷新").size(10.5).color(TEXT_MUTED));
                        ui.label(RichText::new(&self.api_url).size(11.5).color(TEXT_MUTED));
                    });
                });
                if let Some(err) = self.error_banner.clone() {
                    ui.add_space(4.0);
                    egui::Frame::none()
                        .fill(CRIMSON_SOFT)
                        .stroke(Stroke::new(1.0_f32, CRIMSON))
                        .rounding(Rounding::same(6.0))
                        .inner_margin(egui::Margin::symmetric(10.0, 5.0))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(err).color(CRIMSON).size(12.0));
                                if ui.small_button("关闭").clicked() {
                                    self.error_banner = None;
                                }
                            });
                        });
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
            ui.horizontal(|ui| {
                ui.label("道号：");
                ui.text_edit_singleline(&mut self.onboard_nickname);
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
            ui.horizontal(|ui| {
                ui.label("道心愿景（可选）：");
                ui.text_edit_singleline(&mut self.onboard_vision);
            });

            ui.add_space(12.0);
            if theme::gold_button(ui, "✦ 踏入万道仙途").clicked() {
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

    fn render_hub(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        let hero_sub = snap
            .growth_summary
            .as_ref()
            .map(|g| {
                format!(
                    "{} · 第{}境「{}」 · 道果 {} · {}",
                    profile.nickname, g.realm.level, g.realm.name, g.total_score, g.realm.tagline
                )
            })
            .unwrap_or_else(|| format!("{} · 灵脉贯通，大道可期", profile.nickname));
        theme::draw_banner_header(
            ui,
            self.textures.hero_banner.as_ref(),
            "灵",
            "万道仙山 · 问道中枢",
            &hero_sub,
            132.0,
        );
        ui.add_space(12.0);

        // Quick Metaphysics Shichen Inspiration Strip on Hub
        let hub_reading = crate::metaphysics::deduce_personal_reading(
            snap,
            &self.inspiration.state,
            &self.market.state,
            &self.gameplay.fun,
            &self.zen_fusion.state,
            &self.meta_profile,
        );
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.horizontal_wrapped(|ui| {
                theme::pill(
                    ui,
                    &format!(
                        "☯ {} · {}",
                        hub_reading.ganzhi.day_ganzhi,
                        hub_reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时")
                    ),
                    CRIMSON_SOFT,
                    VIOLET,
                );
                theme::pill(ui, hub_reading.iching.name, GOLD_SOFT, GOLD_BRIGHT);
                theme::pill(ui, hub_reading.qimen.gate_name, AZURE_SOFT, AZURE);
                ui.label(
                    RichText::new(format!(
                        "借{}生{} · {}",
                        hub_reading.five_elements.bridge.name(),
                        hub_reading.five_elements.lacking.name(),
                        hub_reading.iching.creative_angle
                    ))
                    .size(12.0)
                    .color(TEXT_PARCHMENT),
                );
                if ui.small_button("⚡ 顺手收灵感").clicked() {
                    let _ = self.inspiration.state.add_spark(
                        &format!(
                            "{} — {}",
                            hub_reading.deduced_inspiration_title,
                            hub_reading.iching.creative_angle
                        ),
                        "首页时辰灵感",
                    );
                    self.status_banner = "已将此刻时辰灵感收入灵光匣！".to_string();
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
                if ui.small_button("☯ 打开万象盘").clicked() {
                    self.gameplay_tab = GameplaySubTab::Metaphysics;
                    self.active_hall = Hall::Gameplay;
                }
            });
            let starters = crate::metaphysics::build_three_tier_starters(&hub_reading);
            let rec_scene =
                crate::metaphysics::recommended_ambient(hub_reading.five_elements.lacking);
            ui.add_space(6.0);
            ui.columns(3, |cols| {
                for (i, opt) in starters.iter().enumerate() {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::symmetric(8.0, 6.0))
                        .show(&mut cols[i], |ui| {
                            theme::pill(ui, opt.tier_badge, GOLD_SOFT, GOLD_BRIGHT);
                            ui.add_space(2.0);
                            ui.label(
                                RichText::new(&opt.title)
                                    .size(11.8)
                                    .color(TEXT_MAIN)
                                    .strong(),
                            );
                            ui.label(
                                RichText::new(&opt.subtitle)
                                    .size(10.8)
                                    .color(TEXT_MUTED),
                            );
                            ui.add_space(3.0);
                            if ui.small_button(opt.btn_label).clicked() {
                                self.zen_fusion.state.ambient_scene = rec_scene;
                                self.zen_fusion.state.save();
                                audio::set_ambient_scene(rec_scene, self.sound_enabled);
                                match i {
                                    0 => {
                                        self.gameplay_tab = GameplaySubTab::Metaphysics;
                                        self.active_hall = Hall::Gameplay;
                                        self.status_banner = format!(
                                            "🌀 已开启「{}」并切入吐槽变卦小玩具！",
                                            rec_scene.label()
                                        );
                                    }
                                    1 => {
                                        self.gameplay_tab = GameplaySubTab::Inspiration;
                                        self.active_hall = Hall::Gameplay;
                                        self.status_banner = format!(
                                            "☯ 已开启「{}」并进入命盘定向撞灵感！",
                                            rec_scene.label()
                                        );
                                    }
                                    _ => {
                                        let body = format!(
                                            "### 万象推演起手式\n- 锚点：{}\n- 卦象与奇门：{} × {}\n- 切口：{}\n",
                                            hub_reading.personal_anchor,
                                            hub_reading.iching.name,
                                            hub_reading.qimen.gate_name,
                                            hub_reading.iching.creative_angle
                                        );
                                        self.market.creator.prefill_from_draft(
                                            &hub_reading.deduced_inspiration_title,
                                            hub_reading.iching.creative_angle,
                                            &body,
                                        );
                                        self.market.active_tab =
                                            crate::market::MarketTab::CreatorStudio;
                                        self.active_hall = Hall::Market;
                                        self.status_banner = format!(
                                            "🚀 已开启「{}」并为你铺好造物坊草稿！",
                                            rec_scene.label()
                                        );
                                    }
                                }
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        });
                }
            });
            ui.add_space(6.0);
            let easy_wins = crate::metaphysics::deduce_daily_three_easy_wins(
                &hub_reading,
                self.market.state.vault.len(),
                self.inspiration.state.sparks.len(),
            );
            let done_cnt = self.daily_wins_done.iter().filter(|&&d| d).count();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("🌿 今日三件不费力小事 ({}/3)：", done_cnt))
                        .size(11.5)
                        .color(JADE)
                        .strong(),
                );
                for (idx, text) in easy_wins.iter().enumerate() {
                    let was_done = self.daily_wins_done[idx];
                    let lbl = if was_done {
                        format!("✓ {}", text)
                    } else {
                        format!("○ {}", text)
                    };
                    if ui.selectable_label(was_done, RichText::new(lbl).size(11.0)).clicked() {
                        self.daily_wins_done[idx] = !was_done;
                        if self.daily_wins_done[idx] {
                            audio::play_wuxing_chord(
                                hub_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                            let now_done = self.daily_wins_done.iter().filter(|&&d| d).count();
                            self.status_banner = if now_done == 3 {
                                "✨ 今日三件不费力小事全点亮啦！松弛又有成就感的一天～".into()
                            } else {
                                format!("🌿 已轻点亮第 {} 件顺手小事，好节奏！", idx + 1)
                            };
                            if now_done == 3 {
                                self.gameplay.trigger_celebration();
                            }
                        }
                    }
                }
            });
        });
        ui.add_space(8.0);

        // Top Overview Row: Realm Orb + 6-Axis Radar + Spirit Root Seal
        ui.columns(3, |cols| {
            theme::xianxia_card(&mut cols[0], GOLD, |ui| {
                ui.label(RichText::new("境界法印").color(GOLD).strong());
                if let Some(g) = &snap.growth_summary {
                    let next_lbl = g
                        .realm
                        .next_realm_name
                        .as_deref()
                        .map(|n| format!("下一境: {n} (-{})", g.realm.points_to_next))
                        .unwrap_or_else(|| "已臻至境".to_string());
                    ui.vertical_centered(|ui| {
                        theme::draw_realm_orb(
                            ui,
                            &g.realm.name,
                            g.realm.level,
                            g.total_score,
                            g.realm.progress_pct,
                            &next_lbl,
                            self.reduce_motion,
                        );
                    });
                    ui.label(RichText::new(&g.realm.tagline).size(11.5).color(TEXT_MUTED));
                }
            });

            theme::xianxia_card(&mut cols[1], JADE, |ui| {
                ui.label(RichText::new("六维修为星图").color(JADE).strong());
                if let Some(g) = &snap.growth_summary {
                    ui.vertical_centered(|ui| {
                        theme::draw_dimension_radar(ui, &g.dimensions);
                    });
                    ui.label(
                        RichText::new(format!(
                            "正式记录 {} · 推演隔离 {} · 待证 {}",
                            g.counts.official_events,
                            g.counts.simulation_events_excluded,
                            g.counts.candidate_events_excluded
                        ))
                        .size(11.0)
                        .color(TEXT_MUTED),
                    );
                }
            });

            theme::xianxia_card(&mut cols[2], AZURE, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("灵根印记").color(AZURE).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        let toggle_txt = if profile.spirit_root.hidden {
                            "显露灵根"
                        } else {
                            "隐藏灵根"
                        };
                        if ui.small_button(toggle_txt).clicked() {
                            let mut sr = serde_json::to_value(&profile.spirit_root).unwrap_or(json!({}));
                            if let Some(obj) = sr.as_object_mut() {
                                obj.insert("hidden".to_string(), json!(!profile.spirit_root.hidden));
                            }
                            self.trigger_post(
                                "切换灵根显隐",
                                "/api/v1/immortal/profile",
                                json!({
                                    "profile_id": pid,
                                    "nickname": profile.nickname,
                                    "avatar_style": profile.avatar_style,
                                    "mentor_persona": profile.mentor_persona,
                                    "spirit_root": sr
                                }),
                                true,
                            );
                        }
                    });
                });
                ui.add_space(6.0);
                if profile.spirit_root.hidden {
                    ui.label(RichText::new("已隐去灵根标签，专注当下行动。").color(TEXT_MUTED));
                } else {
                    let lbl = if profile.spirit_root.label.is_empty() {
                        "万道初生灵根"
                    } else {
                        &profile.spirit_root.label
                    };
                    ui.label(RichText::new(lbl).size(16.0).color(GOLD).strong());
                    ui.label(
                        RichText::new("（仅作成长倾向参考，可随时重置或隐藏）")
                            .size(11.0)
                            .color(TEXT_MUTED),
                    );
                }
                ui.add_space(10.0);
                ui.label(RichText::new("快捷操作").color(TEXT_MUTED).size(11.5));
                if theme::gold_button(ui, "✦ 今日问师尊 · 生成三件功课").clicked() {
                    self.trigger_post(
                        "生成今日修炼功课",
                        "/api/v1/immortal/mentor/plan",
                        json!({ "profile_id": pid }),
                        true,
                    );
                }
                if ui.button("🌿 休养一日（无负罪感）").clicked() {
                    self.trigger_post(
                        "记录休养一日",
                        "/api/v1/immortal/events/record",
                        json!({
                            "profile_id": pid,
                            "event_type": "user_rest_or_decline",
                            "dimension": "xinjing",
                            "reason": "主动休养调息，保护长期可持续修炼"
                        }),
                        true,
                    );
                }
            });
        });

        ui.add_space(12.0);

        // Uplifting Inspiration & Value Compass (zero restriction, instant joy & creator momentum)
        theme::xianxia_card(ui, JADE, |ui| {
            let (mile_title, _) = self.market.creator.state.milestone_badge();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("☀ 今日灵感与生财罗盘")
                        .size(15.5)
                        .color(JADE)
                        .strong(),
                );
                theme::pill(
                    ui,
                    &format!("⚡ 灵光匣 {} 条", self.inspiration.state.sparks.len()),
                    AZURE_SOFT,
                    AZURE,
                );
                theme::pill(
                    ui,
                    &format!("📦 造物坊作品 {} 件", self.market.creator.state.packs.len()),
                    GOLD_SOFT,
                    GOLD,
                );
                theme::pill(
                    ui,
                    &format!(
                        "💰 现实实收 ¥{:.2} · {}",
                        self.market.creator.state.total_rmb(),
                        mile_title
                    ),
                    CRIMSON_SOFT,
                    GOLD_BRIGHT,
                );
                theme::pill(
                    ui,
                    &format!("🎁 奇遇印章 {} 枚", self.inspiration.state.serendipity_stamps),
                    JADE_SOFT,
                    JADE,
                );
            });
            ui.add_space(6.0);
            // Interactive 5-Step Inspiration -> Creation -> Storefront -> Income Value Loop
            let shop_exists = crate::creator::CreatorState::storage_dir()
                .join("creator_shop")
                .join("index.html")
                .exists();
            let loop_steps = cosmos::evaluate_value_loop(
                &self.inspiration.state,
                &self.market.creator.state,
                shop_exists,
            );
            let done_steps = loop_steps.iter().filter(|s| s.done).count();
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!("🌟 五步生财流光（{}/5）：", done_steps))
                        .size(11.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                for st in &loop_steps {
                    let prefix = if st.done { "✦" } else { "○" };
                    let btn_txt = format!("{} {} ({})", prefix, st.label, st.detail);
                    let fg = if st.done { JADE } else { TEXT_PARCHMENT };
                    let bg = if st.done { JADE_SOFT } else { BG_CARD_ALT };
                    if ui
                        .add(
                            egui::Button::new(RichText::new(btn_txt).size(11.5).color(fg))
                                .fill(bg)
                                .stroke(Stroke::new(
                                    1.0_f32,
                                    if st.done { JADE } else { BORDER_SUBTLE },
                                ))
                                .rounding(Rounding::same(12.0)),
                        )
                        .clicked()
                    {
                        match st.step_no {
                            1 | 2 => {
                                self.gameplay_tab = GameplaySubTab::Inspiration;
                                self.active_hall = Hall::Gameplay;
                            }
                            _ => {
                                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                                self.active_hall = Hall::Market;
                            }
                        }
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if ui.small_button("⚡ 去记一条灵光 / 碰撞生财点子").clicked() {
                    self.gameplay_tab = GameplaySubTab::Inspiration;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("💎 进入造物坊打包作品并生成落地页").clicked() {
                    self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                    self.active_hall = Hall::Market;
                }
                if ui.small_button("🎋 打开山海声景 / 呼吸 / 离线派遣").clicked() {
                    self.gameplay_tab = GameplaySubTab::ZenFusion;
                    self.active_hall = Hall::Gameplay;
                }
                let term = cosmos::current_solar_term();
                if ui
                    .small_button(format!("🌿 节气【{}】与万道技能树", term.name))
                    .clicked()
                {
                    self.gameplay_tab = GameplaySubTab::Cosmos;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("🎁 抽一张山海奇遇盲盒").clicked() {
                    self.gameplay_tab = GameplaySubTab::Inspiration;
                    self.active_hall = Hall::Gameplay;
                }
                if ui.small_button("🚀 一键构建全站个人宇宙").clicked() {
                    self.run_publish_full_universe();
                }
            });
        });

        ui.add_space(12.0);

        // Today's 3 Daily Actions
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("今日三件修炼功课").size(16.0).color(GOLD).strong());
                ui.label(
                    RichText::new("（非必要不输入：点选接令、派发 Commander 工单或直接完成）")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
            });
            ui.add_space(6.0);
            if snap.daily_actions.is_empty() {
                ui.label(RichText::new("今日尚未生成功课，点击上方「今日问师尊」一键规划。").color(TEXT_MUTED));
            } else {
                for act in &snap.daily_actions {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(8.0_f32))
                        .inner_margin(egui::Margin::same(10.0_f32))
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(ui, &act.slot, GOLD_SOFT, GOLD);
                                theme::pill(ui, &act.status, JADE_SOFT, JADE);
                                theme::pill(ui, &format!("{} 分钟", act.estimated_minutes), AZURE_SOFT, AZURE);
                                if let Some(tk) = &act.commander_ticket {
                                    let (bg, fg) = if tk.status == "waiting_approval" {
                                        (CRIMSON_SOFT, CRIMSON)
                                    } else {
                                        (GOLD_SOFT, GOLD)
                                    };
                                    theme::pill(ui, &format!("工单: {}", tk.status), bg, fg);
                                }
                                ui.label(RichText::new(&act.title).size(14.5).color(TEXT_MAIN).strong());
                            });
                            ui.label(RichText::new(&act.concrete_step).size(12.5).color(TEXT_MAIN));
                            if !act.reason.is_empty() {
                                ui.label(RichText::new(format!("师尊点拨：{}", act.reason)).size(11.5).color(TEXT_MUTED));
                            }
                            ui.horizontal_wrapped(|ui| {
                                if act.status == "recommended" {
                                    if ui.button("接令").clicked() {
                                        self.trigger_post(
                                            "接令功课",
                                            "/api/v1/immortal/actions/respond",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "decision": "accept"
                                            }),
                                            true,
                                        );
                                    }
                                }
                                if let Some(tk) = &act.commander_ticket {
                                    if tk.status == "waiting_approval" {
                                        if theme::gold_button(ui, "✓ 审批放行").clicked() {
                                            self.trigger_approval(&tk.ticket_id, "approve");
                                        }
                                        if ui.button("✗ 驳回工单").clicked() {
                                            self.trigger_approval(&tk.ticket_id, "reject");
                                        }
                                    } else if tk.status == "queued" || tk.status == "approved" {
                                        if ui.button("⚡ 护法分身执行").clicked() {
                                            self.trigger_post(
                                                "护法分身执行工单",
                                                "/api/v1/immortal/actions/execute_worker",
                                                json!({
                                                    "profile_id": pid,
                                                    "action_id": act.action_id
                                                }),
                                                true,
                                            );
                                        }
                                    }
                                }
                                if act.status != "completed" && act.status != "resting" {
                                    if theme::jade_button(ui, "✓ 功成证道 (+15)").clicked() {
                                        self.trigger_post(
                                            "完成修炼功课",
                                            "/api/v1/immortal/actions/complete",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "evidence_summary": "Rust 客户端用户确认完成"
                                            }),
                                            true,
                                        );
                                    }
                                    if act.commander_ticket_id.is_none() && ui.button("派发 Commander 工单").clicked() {
                                        self.trigger_post(
                                            "派发 Commander 工单",
                                            "/api/v1/immortal/actions/dispatch",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id
                                            }),
                                            true,
                                        );
                                    }
                                    if ui.button("暂缓").clicked() {
                                        self.trigger_post(
                                            "暂缓功课",
                                            "/api/v1/immortal/actions/respond",
                                            json!({
                                                "profile_id": pid,
                                                "action_id": act.action_id,
                                                "decision": "defer"
                                            }),
                                            true,
                                        );
                                    }
                                }
                            });
                        });
                    ui.add_space(6.0);
                }
            }
        });

        ui.add_space(12.0);

        // Heart Demon 5-card Zero-Typing Relief
        theme::xianxia_card(ui, CRIMSON, |ui| {
            ui.label(RichText::new("心魔试炼 · 零输入破障").size(15.0).color(CRIMSON).strong());
            ui.label(
                RichText::new("遇阻或疲惫时直接点选状态，师尊立即给出 5 分钟极小步或无负罪感休养：")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                let obstacles = [
                    ("procrastination", "拖延卡顿 · 启动阻力大"),
                    ("too_many_goals", "目标过多 · 注意力分散"),
                    ("overloaded_plan", "计划过重 · 步子太大"),
                    ("missing_feedback", "缺少反馈 · 看不到进展"),
                    ("low_energy", "精力不足 · 需要休整"),
                ];
                for (key, label) in obstacles {
                    if ui.button(label).clicked() {
                        self.trigger_post(
                            &format!("破除心魔：{label}"),
                            "/api/v1/immortal/mentor/obstacle",
                            json!({
                                "profile_id": pid,
                                "obstacle_kind": key,
                                "create_micro_action": true,
                                "choose_rest": key == "low_energy"
                            }),
                            true,
                        );
                    }
                }
            });
        });
    }

    fn render_gameplay(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        theme::draw_banner_header(
            ui,
            self.textures.sect_banner.as_ref(),
            "灵",
            "天机灵感炉 · 奇遇灵厨与打坐",
            "零束缚激发灵感与生财切口 · 灵光发酵 · 山海奇遇盲盒 · 药食同源灵厨与沉浸打坐",
            124.0,
        );
        ui.add_space(8.0);
        ui.horizontal_wrapped(|ui| {
            let is_insp = self.gameplay_tab == GameplaySubTab::Inspiration;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("✨ 天机灵感炉 · 灵光生财与奇遇")
                            .size(13.0)
                            .color(if is_insp { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(if is_insp { GOLD_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_insp { GOLD } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(225.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Inspiration;
            }
            let is_meta = self.gameplay_tab == GameplaySubTab::Metaphysics;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("☯ 万象玄学推演 · 五行·周易·奇门·紫微")
                            .size(13.0)
                            .color(if is_meta { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(if is_meta { CRIMSON_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_meta { VIOLET } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(260.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Metaphysics;
            }
            let is_zen = self.gameplay_tab == GameplaySubTab::ZenFusion;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🎋 山海意境工坊 · 声景·派遣·星图")
                            .size(13.0)
                            .color(if is_zen { AZURE } else { TEXT_MAIN }),
                    )
                    .fill(if is_zen { AZURE_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_zen { AZURE } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(240.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::ZenFusion;
            }
            let is_cosmos = self.gameplay_tab == GameplaySubTab::Cosmos;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🌿 节气洞天 · 万道技能树")
                            .size(13.0)
                            .color(if is_cosmos { VIOLET } else { TEXT_MAIN }),
                    )
                    .fill(if is_cosmos { CRIMSON_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_cosmos { VIOLET } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(195.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Cosmos;
            }
            let is_alc = self.gameplay_tab == GameplaySubTab::Alchemy;
            if ui
                .add(
                    egui::Button::new(
                        RichText::new("🍲 药王灵厨 · 打坐与灵签称号")
                            .size(13.0)
                            .color(if is_alc { JADE } else { TEXT_MAIN }),
                    )
                    .fill(if is_alc { JADE_SOFT } else { BG_CARD_ALT })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if is_alc { JADE } else { BORDER_SUBTLE },
                    ))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(220.0, 32.0)),
                )
                .clicked()
            {
                self.gameplay_tab = GameplaySubTab::Alchemy;
            }
        });
        ui.add_space(10.0);

        if self.gameplay_tab == GameplaySubTab::Metaphysics {
            let m_out = crate::metaphysics::render_metaphysics_tab(
                ui,
                &mut self.meta_profile,
                snap,
                &mut self.inspiration.state,
                &self.market.state,
                &self.market.fellowship.state,
                &self.gameplay.fun,
                &self.zen_fusion.state,
                &mut self.status_banner,
            );
            if m_out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(scene) = m_out.set_ambient {
                self.zen_fusion.state.ambient_scene = scene;
                self.zen_fusion.state.save();
                audio::set_ambient_scene(scene, self.sound_enabled);
                self.status_banner = format!("🎵 已按五行补缺切换调候声景：{}", scene.label());
            }
            if let Some(el_idx) = m_out.play_wuxing_chord {
                audio::play_wuxing_chord(el_idx, self.sound_enabled);
                self.status_banner = format!(
                    "🎶 正在奏响今日主卦五音和弦：{}",
                    audio::wuxing_note_label(el_idx)
                );
            }
            if let Some((title, pitch, body)) = m_out.send_to_creator {
                self.market.creator.prefill_from_draft(&title, &pitch, &body);
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
                self.status_banner = format!("💎 已将「{}」送入造物坊草稿！", title);
                return;
            }
            if let Some(prompt) = m_out.ask_llm_prompt {
                self.trigger_post(
                    "万象玄学盘 · 师尊深度解盘",
                    "/api/v1/immortal/mentor/ask",
                    json!({
                        "profile_id": pid,
                        "question": prompt
                    }),
                    false,
                );
            }
            return;
        }

        if self.gameplay_tab == GameplaySubTab::Cosmos {
            let c_out = cosmos::render_cosmos_tab(
                ui,
                &mut self.inspiration.state,
                &self.market.creator.state,
                &self.gameplay.fun,
                &self.market.adventure.state,
                &self.market.fellowship.state,
                &self.zen_fusion.state,
                &mut self.status_banner,
            );
            if c_out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(prompt) = c_out.ask_llm_prompt {
                if let Some(pid) = self.current_profile_id() {
                    self.trigger_post(
                        "天机周报 · 本地AI定制下周方案",
                        "/api/v1/immortal/mentor/ask",
                        json!({
                            "profile_id": pid,
                            "question": prompt
                        }),
                        false,
                    );
                }
            }
            return;
        }

        if self.gameplay_tab == GameplaySubTab::ZenFusion {
            let zen_reading = crate::metaphysics::deduce_personal_reading(
                snap,
                &self.inspiration.state,
                &self.market.state,
                &self.gameplay.fun,
                &self.zen_fusion.state,
                &self.meta_profile,
            );
            if zen_fusion::render_zen_fusion_tab(
                ui,
                &mut self.zen_fusion,
                &mut self.inspiration.state,
                &self.market.creator.state,
                &self.market.state,
                &zen_reading,
                self.sound_enabled,
                self.reduce_motion,
            ) {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            return;
        }

        if self.gameplay_tab == GameplaySubTab::Inspiration {
            let insp_reading = crate::metaphysics::deduce_personal_reading(
                snap,
                &self.inspiration.state,
                &self.market.state,
                &self.gameplay.fun,
                &self.zen_fusion.state,
                &self.meta_profile,
            );
            let out = inspiration::render_inspiration_tab(
                ui,
                &mut self.inspiration,
                &mut self.market.state,
                &insp_reading,
            );
            if out.celebrate {
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            if let Some(idea) = out.send_to_creator {
                self.market.creator.prefill_from_idea(&idea);
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                return;
            }
            if let Some(prompt) = out.ask_llm_prompt {
                self.trigger_post(
                    "天机灵感炉 · 本地AI生财展开",
                    "/api/v1/immortal/mentor/ask",
                    json!({
                        "profile_id": pid,
                        "question": prompt
                    }),
                    false,
                );
            }
            return;
        }

        // Row 1: Daily Fortune Tube + Immersive Meditation Focus Timer
        ui.columns(2, |cols| {
            theme::xianxia_card(&mut cols[0], GOLD, |ui| {
                ui.horizontal(|ui| {
                    ui.label(theme::kai_text("天机灵签 · 每日奇遇", 19.0, GOLD_BRIGHT));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if theme::gold_button(ui, "🎋 摇签问天机").clicked() {
                            self.gameplay.fun.fortune_draws_count += 1;
                            let idx = gameplay::pick_fortune_index(self.gameplay.fun.fortune_draws_count);
                            self.gameplay.fun.last_fortune_idx = Some(idx);
                            self.gameplay.fun.save();
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::FortuneRattle, self.sound_enabled);
                        }
                    });
                });
                ui.add_space(6.0);
                if let Some(idx) = self.gameplay.fun.last_fortune_idx {
                    let slip = &FORTUNE_SLIPS[idx % FORTUNE_SLIPS.len()];
                    ui.horizontal(|ui| {
                        theme::pill(ui, slip.rank, GOLD_SOFT, GOLD_BRIGHT);
                        ui.label(theme::kai_text(slip.title, 17.0, GOLD));
                    });
                    ui.label(RichText::new(format!("「{}」", slip.poem)).size(13.0).color(TEXT_PARCHMENT));
                    ui.label(RichText::new(format!("今日吉道：{}", slip.lucky_dao)).size(11.5).color(JADE));
                    ui.add_space(6.0);
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                        .rounding(Rounding::same(8.0_f32))
                        .inner_margin(egui::Margin::same(10.0_f32))
                        .show(ui, |ui| {
                            ui.label(RichText::new(slip.quest_title).color(TEXT_MAIN).strong());
                            ui.label(RichText::new(slip.quest_step).size(11.5).color(TEXT_MUTED));
                            ui.add_space(4.0);
                            ui.horizontal_wrapped(|ui| {
                                if theme::jade_button(ui, "✓ 我已完成此奇遇微步 (+12)").clicked() {
                                    self.trigger_post(
                                        slip.quest_title,
                                        "/api/v1/immortal/events/record",
                                        json!({
                                            "profile_id": pid,
                                            "event_type": "user_confirmed",
                                            "dimension": slip.dimension,
                                            "reason": format!("天机奇遇完成：{} — {}", slip.title, slip.quest_title)
                                        }),
                                        true,
                                    );
                                }
                                if ui.small_button("⚡ 收入灵光匣").clicked() {
                                    let _ = self.inspiration.state.add_spark(
                                        &format!("【{}·{}】{} — {}", slip.rank, slip.title, slip.quest_title, slip.quest_step),
                                        "今日灵签",
                                    );
                                    self.status_banner = format!("已将灵签「{}」收入灵光匣！", slip.title);
                                    self.gameplay.trigger_celebration();
                                }
                            });
                        });
                } else {
                    ui.label(
                        RichText::new("点击右上角「摇签问天机」，抽取今日仙途灵签与 5 分钟零压力奇遇微步。")
                            .color(TEXT_MUTED),
                    );
                }
            });

            theme::xianxia_card(&mut cols[1], JADE, |ui| {
                ui.horizontal(|ui| {
                    ui.label(theme::kai_text("聚灵打坐 · 沉浸专注", 19.0, JADE));
                    ui.label(
                        RichText::new(format!("累计圆满 {} 次", self.gameplay.fun.meditation_sessions_completed))
                            .size(11.5)
                            .color(TEXT_MUTED),
                    );
                });
                ui.horizontal(|ui| {
                    ui.vertical_centered(|ui| {
                        let prog = (self.gameplay.med_elapsed_secs / self.gameplay.med_target_secs.max(1.0)) as f32;
                        let rem = (self.gameplay.med_target_secs - self.gameplay.med_elapsed_secs).max(0.0);
                        gameplay::draw_meditation_vortex(
                            ui,
                            prog,
                            rem,
                            self.gameplay.med_running,
                            self.reduce_motion,
                        );
                    });
                    ui.vertical(|ui| {
                        ui.label(RichText::new("选择周天时长：").size(12.0).color(TEXT_MUTED));
                        ui.horizontal_wrapped(|ui| {
                            for (mins, lbl) in [(5.0, "5分破冰"), (15.0, "15分小周天"), (25.0, "25分大周天")] {
                                if ui
                                    .add_enabled(
                                        !self.gameplay.med_running,
                                        egui::Button::new(lbl),
                                    )
                                    .clicked()
                                {
                                    self.gameplay.med_target_secs = mins * 60.0;
                                    self.gameplay.med_elapsed_secs = 0.0;
                                    self.gameplay.med_completed_banner = false;
                                }
                            }
                        });
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            if !self.gameplay.med_running {
                                if theme::jade_button(ui, "▶ 开始入定").clicked() {
                                    if self.gameplay.med_elapsed_secs >= self.gameplay.med_target_secs {
                                        self.gameplay.med_elapsed_secs = 0.0;
                                    }
                                    self.gameplay.med_completed_banner = false;
                                    self.gameplay.med_running = true;
                                }
                            } else if ui.button("⏸ 暂歇收功").clicked() {
                                self.gameplay.med_running = false;
                            }
                            if ui.button("↺ 重置").clicked() {
                                self.gameplay.med_running = false;
                                self.gameplay.med_elapsed_secs = 0.0;
                                self.gameplay.med_completed_banner = false;
                            }
                        });
                        if self.gameplay.med_completed_banner {
                            ui.add_space(6.0);
                            ui.label(RichText::new("✦ 周天圆满！灵气归元").color(GOLD_BRIGHT).strong());
                            if theme::gold_button(ui, "记入真实专注道果 (+15)").clicked() {
                                self.gameplay.med_completed_banner = false;
                                let mins = (self.gameplay.med_target_secs / 60.0).round() as i64;
                                self.trigger_post(
                                    "聚灵打坐圆满记道果",
                                    "/api/v1/immortal/events/record",
                                    json!({
                                        "profile_id": pid,
                                        "event_type": "user_completed",
                                        "dimension": "xinjing",
                                        "reason": format!("完成 {mins} 分钟沉浸式聚灵打坐专注")
                                    }),
                                    true,
                                );
                            }
                        }
                    });
                });
            });
        });

        ui.add_space(10.0);

        // Row 2: Dual-Mode Alchemy Furnace & Culinary Kitchen (药王丹房 · 药食同源灵厨) + Collectible Titles
        ui.columns(2, |cols| {
            theme::xianxia_card(&mut cols[0], VIOLET, |ui| {
                ui.horizontal(|ui| {
                    ui.label(theme::kai_text("药王丹房 · 药食同源灵厨", 19.0, GOLD_BRIGHT));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.selectable_value(
                            &mut self.gameplay.furnace_mode,
                            gameplay::FurnaceMode::AlchemyPill,
                            "🔥 丹炉炼丹",
                        );
                        ui.selectable_value(
                            &mut self.gameplay.furnace_mode,
                            gameplay::FurnaceMode::CulinaryCuisine,
                            "🍲 仙厨灵膳",
                        );
                    });
                });
                let is_food = self.gameplay.furnace_mode == gameplay::FurnaceMode::CulinaryCuisine;
                ui.label(
                    RichText::new(if is_food {
                        "药食同源不苦口：六维修为凝聚温润食材，任选 2~3 味烹制治愈灵膳茶饮（附现实饮食灵感，可投喂灵宠）："
                    } else {
                        "传统仙侠丹道：六维真实修为自动凝聚本草灵草，任选 2~3 味投入丹炉炼制纪念灵丹（不虚增正式道果）："
                    })
                    .size(11.5)
                    .color(TEXT_MUTED),
                );
                ui.add_space(6.0);
                let herbs = gameplay::derive_herbs_from_snapshot(snap);
                let seasonal_secret = gameplay::current_seasonal_secret();
                let secret_req_labels: Vec<&str> = seasonal_secret
                    .required_dims
                    .iter()
                    .filter_map(|req| {
                        herbs.iter().find(|h| h.dim_key == *req).map(|h| {
                            if is_food { h.food_name } else { h.herb_name }
                        })
                    })
                    .collect();
                let secret_title = if is_food {
                    seasonal_secret.dish_name
                } else {
                    seasonal_secret.pill_name
                };
                ui.horizontal_wrapped(|ui| {
                    theme::pill(
                        ui,
                        &format!("✨ {}", seasonal_secret.season_label),
                        GOLD_SOFT,
                        GOLD_BRIGHT,
                    );
                    ui.label(
                        RichText::new(format!(
                            "当季秘方「{}」配伍：{}",
                            secret_title,
                            secret_req_labels.join(" + ")
                        ))
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                    );
                    if ui.small_button("✨ 一键配齐当季秘方").clicked() {
                        self.gameplay.selected_herbs = seasonal_secret
                            .required_dims
                            .iter()
                            .map(|s| (*s).to_string())
                            .collect();
                    }
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    gameplay::draw_alchemy_furnace(
                        ui,
                        self.gameplay.alchemy_brewing_secs,
                        self.gameplay.selected_herbs.len(),
                        self.reduce_motion,
                    );
                    ui.vertical(|ui| {
                        ui.horizontal_wrapped(|ui| {
                            for h in &herbs {
                                let sel = self.gameplay.selected_herbs.iter().any(|k| k == h.dim_key);
                                let display_name = if is_food { h.food_name } else { h.herb_name };
                                let txt = format!("{display_name} ×{}", h.count);
                                if ui.selectable_label(sel, txt).on_hover_text(h.flavor).clicked() {
                                    if sel {
                                        self.gameplay.selected_herbs.retain(|k| k != h.dim_key);
                                    } else if self.gameplay.selected_herbs.len() < 3 {
                                        self.gameplay.selected_herbs.push(h.dim_key.to_string());
                                    }
                                }
                            }
                        });
                        ui.add_space(6.0);
                        let can_brew = self.gameplay.alchemy_brewing_secs <= 0.0
                            && !self.gameplay.selected_herbs.is_empty();
                        let brew_btn_txt = if is_food { "🍲 开火烹制灵膳" } else { "🔥 开炉炼丹" };
                        ui.horizontal_wrapped(|ui| {
                            if ui
                                .add_enabled(can_brew, egui::Button::new(RichText::new(brew_btn_txt).color(theme::BG_DEEP).strong()).fill(GOLD))
                                .clicked()
                            {
                                self.gameplay.alchemy_brewing_secs = 2.0;
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                            if ui
                                .add(
                                    egui::Button::new(
                                        RichText::new("☯ 按我命盘辨证开炉（零失败奇丹）")
                                            .color(GOLD_BRIGHT)
                                            .strong(),
                                    )
                                    .fill(CRIMSON_SOFT)
                                    .stroke(Stroke::new(1.0_f32, VIOLET)),
                                )
                                .clicked()
                            {
                                let reading = crate::metaphysics::deduce_personal_reading(
                                    snap,
                                    &self.inspiration.state,
                                    &self.market.state,
                                    &self.gameplay.fun,
                                    &self.zen_fusion.state,
                                    &self.meta_profile,
                                );
                                let deduced = crate::metaphysics::deduce_alchemy_pill(
                                    &reading,
                                    &self.gameplay.selected_herbs,
                                );
                                self.gameplay.fun.record_pill(
                                    &deduced.name,
                                    &deduced.grade,
                                    &deduced.effect_note,
                                );
                                let _ = self.inspiration.state.add_spark(
                                    &deduced.inspiration_hook,
                                    "辨证炼丹",
                                );
                                self.gameplay.last_refined_toast = format!(
                                    "☯ 辨证补{}成丹「{}」（{}）！{} — 专属丹评灵感已自动收入灵光匣！",
                                    deduced.target_element.name(),
                                    deduced.name,
                                    deduced.grade,
                                    deduced.effect_note
                                );
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                            if ui
                                .button("🍵 按节气+五行配今日茶饮并导出食单卡")
                                .clicked()
                            {
                                let tea_reading = crate::metaphysics::deduce_personal_reading(
                                    snap,
                                    &self.inspiration.state,
                                    &self.market.state,
                                    &self.gameplay.fun,
                                    &self.zen_fusion.state,
                                    &self.meta_profile,
                                );
                                let tea = crate::metaphysics::deduce_seasonal_wuxing_tea(&tea_reading);
                                self.gameplay.fun.record_pill(
                                    &tea.name,
                                    &tea.grade,
                                    &tea.story_note,
                                );
                                let base = crate::creator::CreatorState::storage_dir();
                                match gameplay::export_recipe_card_html(
                                    &tea.name,
                                    &tea.grade,
                                    &tea.story_note,
                                    &tea.ingredients,
                                    &base,
                                ) {
                                    Ok(path) => {
                                        crate::cosmos::open_path_in_os(&path.display().to_string());
                                        self.gameplay.last_refined_toast = format!(
                                            "🍵 今日节气五行茶饮「{}」已生成并导出食单卡：{}",
                                            tea.name,
                                            path.display()
                                        );
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    Err(e) => self.gameplay.last_refined_toast = e,
                                }
                            }
                            let drink_reading = crate::metaphysics::deduce_personal_reading(
                                snap,
                                &self.inspiration.state,
                                &self.market.state,
                                &self.gameplay.fun,
                                &self.zen_fusion.state,
                                &self.meta_profile,
                            );
                            let drink = crate::metaphysics::deduce_three_min_wuxing_drink(&drink_reading);
                            if ui
                                .button(format!("🥤 今日 3 分钟微补饮：{}", drink.drink_name))
                                .on_hover_text(format!("{}｜{}", drink.prep_line, drink.mood_tip))
                                .clicked()
                            {
                                self.gameplay.fun.record_pill(
                                    drink.drink_name,
                                    "三分钟微补饮",
                                    &drink.mood_tip,
                                );
                                let _ = self.inspiration.state.add_spark(
                                    &format!("【今日微补饮·{}】{}（{}）", drink.drink_name, drink.prep_line, drink.mood_tip),
                                    "药食治愈",
                                );
                                self.gameplay.last_refined_toast = format!(
                                    "🥤 已记为今日治愈小事：「{}」— {}",
                                    drink.drink_name, drink.prep_line
                                );
                                self.gameplay.trigger_celebration();
                                audio::play_wuxing_chord(
                                    drink_reading.five_elements.lacking.index(),
                                    self.sound_enabled,
                                );
                            }
                            let has_recipe_source = !self.gameplay.selected_herbs.is_empty()
                                || !self.gameplay.fun.refined_pills.is_empty();
                            if ui
                                .add_enabled(
                                    has_recipe_source,
                                    egui::Button::new("🌐 导出食谱海报 (RECIPE_CARD.html)"),
                                )
                                .clicked()
                            {
                                let (r_name, r_grade, r_note, r_ings): (String, String, String, Vec<String>) =
                                    if !self.gameplay.selected_herbs.is_empty() {
                                        let month = gameplay::current_month_now();
                                        let (n, g, e, _) = if is_food {
                                            gameplay::match_culinary_recipe_with_month(
                                                &self.gameplay.selected_herbs,
                                                month,
                                            )
                                        } else {
                                            gameplay::match_alchemy_recipe_with_month(
                                                &self.gameplay.selected_herbs,
                                                month,
                                            )
                                        };
                                        let ings = self
                                            .gameplay
                                            .selected_herbs
                                            .iter()
                                            .filter_map(|k| {
                                                herbs.iter().find(|h| h.dim_key == k).map(|h| {
                                                    if is_food { h.food_name } else { h.herb_name }.to_string()
                                                })
                                            })
                                            .collect();
                                        (n.to_string(), g.to_string(), e.to_string(), ings)
                                    } else {
                                        let last = self.gameplay.fun.refined_pills.last().unwrap();
                                        (
                                            last.name.clone(),
                                            last.grade.clone(),
                                            last.effect_note.clone(),
                                            vec!["当季六维灵材".to_string()],
                                        )
                                    };
                                let base = crate::creator::CreatorState::storage_dir();
                                match gameplay::export_recipe_card_html(&r_name, &r_grade, &r_note, &r_ings, &base) {
                                    Ok(path) => {
                                        crate::cosmos::open_path_in_os(&path.display().to_string());
                                        self.gameplay.last_refined_toast = format!(
                                            "食谱海报已生成并在浏览器打开（门户将自动收录）：{}",
                                            path.display()
                                        );
                                        self.gameplay.trigger_celebration();
                                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                                    }
                                    Err(e) => self.gameplay.last_refined_toast = e,
                                }
                            }
                            if ui
                                .add_enabled(has_recipe_source, egui::Button::new("⚡ 收入灵光匣"))
                                .clicked()
                            {
                                let (r_name, r_grade, r_note) = if !self.gameplay.selected_herbs.is_empty() {
                                    let month = gameplay::current_month_now();
                                    let (n, g, e, _) = if is_food {
                                        gameplay::match_culinary_recipe_with_month(
                                            &self.gameplay.selected_herbs,
                                            month,
                                        )
                                    } else {
                                        gameplay::match_alchemy_recipe_with_month(
                                            &self.gameplay.selected_herbs,
                                            month,
                                        )
                                    };
                                    (n.to_string(), g.to_string(), e.to_string())
                                } else {
                                    let last = self.gameplay.fun.refined_pills.last().unwrap();
                                    (last.name.clone(), last.grade.clone(), last.effect_note.clone())
                                };
                                let _ = self.inspiration.state.add_spark(
                                    &format!("【药食同源】{}（{}）— {}", r_name, r_grade, r_note),
                                    "药食同源灵厨",
                                );
                                self.gameplay.last_refined_toast =
                                    format!("已将「{}」收入灵光匣，可发酵为食疗内容或数字作品！", r_name);
                                self.gameplay.trigger_celebration();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        });
                        if !self.gameplay.last_refined_toast.is_empty() {
                            ui.label(RichText::new(&self.gameplay.last_refined_toast).size(11.5).color(JADE));
                        }
                    });
                });
                if !self.gameplay.fun.refined_pills.is_empty() {
                    ui.add_space(6.0);
                    ui.label(RichText::new("我的灵膳 & 丹药图鉴（可去 Ctrl+4 投喂伴生灵宠）：").size(11.5).color(GOLD));
                    ui.horizontal_wrapped(|ui| {
                        for pill in &self.gameplay.fun.refined_pills {
                            theme::pill(
                                ui,
                                &format!("{} ×{} ({})", pill.name, pill.count, pill.grade),
                                GOLD_SOFT,
                                GOLD_BRIGHT,
                            );
                        }
                    });
                }
            });

            theme::xianxia_card(&mut cols[1], AZURE, |ui| {
                ui.label(theme::kai_text("仙途称号 · 成就勋章墙", 19.0, AZURE));
                ui.label(
                    RichText::new("全部称号均由真实修炼里程碑解锁，点击已解锁称号即可佩戴在道号旁：")
                        .size(11.5)
                        .color(TEXT_MUTED),
                );
                ui.add_space(6.0);
                let badges = gameplay::compute_titles(snap, &self.gameplay.fun);
                for b in badges {
                    ui.horizontal(|ui| {
                        if b.unlocked {
                            let eq = self.gameplay.fun.equipped_title == b.title;
                            theme::pill(
                                ui,
                                &format!("【{}】", b.title),
                                if eq { GOLD_SOFT } else { JADE_SOFT },
                                if eq { GOLD_BRIGHT } else { JADE },
                            );
                            ui.label(RichText::new(b.desc).size(11.5).color(TEXT_MAIN));
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                if eq {
                                    ui.label(RichText::new("佩戴中").size(11.0).color(GOLD));
                                } else if ui.small_button("佩戴").clicked() {
                                    self.gameplay.fun.equipped_title = b.title.to_string();
                                    self.gameplay.fun.save();
                                    self.gameplay.trigger_celebration();
                                }
                            });
                        } else {
                            theme::pill(ui, &format!("未解锁 · {}", b.title), BG_CARD_ALT, TEXT_MUTED);
                            ui.label(RichText::new(b.desc).size(11.0).color(TEXT_MUTED));
                        }
                    });
                }
            });
        });
    }

    fn render_mentor(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        // Local Mentor Model Selector
        theme::xianxia_card(ui, AZURE, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("师尊本地模型配置").size(16.0).color(AZURE).strong());
                if ui.small_button("🔍 探测本机模型").clicked() {
                    self.trigger_discover_models();
                }
            });
            ui.add_space(6.0);
            if let Some(m) = &self.mentor_models {
                if !m.available_models.is_empty() {
                    ui.label(RichText::new("已发现本机在线模型（点击选用）：").size(11.5).color(JADE));
                    ui.horizontal_wrapped(|ui| {
                        for am in &m.available_models {
                            if ui.button(format!("{} ({})", am.model_id, am.source)).clicked() {
                                self.custom_mentor_model = am.model_id.clone();
                                self.custom_mentor_base_url = am.base_url.clone();
                            }
                        }
                    });
                }
                if !m.preset_models.is_empty() {
                    ui.label(RichText::new("常用本地预设：").size(11.5).color(TEXT_MUTED));
                    ui.horizontal_wrapped(|ui| {
                        for pm in &m.preset_models {
                            if ui.small_button(&pm.label).clicked() {
                                self.custom_mentor_model = pm.model_id.clone();
                                self.custom_mentor_base_url = pm.base_url.clone();
                            }
                        }
                    });
                }
            }
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label("自定义模型名：");
                ui.text_edit_singleline(&mut self.custom_mentor_model);
                ui.label("本地接口地址：");
                ui.text_edit_singleline(&mut self.custom_mentor_base_url);
            });
            ui.horizontal_wrapped(|ui| {
                ui.label("师尊风格：");
                for p in &snap.mentor_personas {
                    if ui.selectable_label(self.selected_persona == p.key, &p.name).clicked() {
                        self.selected_persona = p.key.clone();
                    }
                }
                if theme::gold_button(ui, "保存师尊设定").clicked() {
                    let mut dh = serde_json::to_value(&profile.dao_heart).unwrap_or(json!({}));
                    if let Some(obj) = dh.as_object_mut() {
                        obj.insert("mentor_model".to_string(), json!(self.custom_mentor_model.trim()));
                        obj.insert(
                            "mentor_base_url".to_string(),
                            json!(self.custom_mentor_base_url.trim()),
                        );
                    }
                    self.trigger_post(
                        "保存师尊模型与风格",
                        "/api/v1/immortal/profile",
                        json!({
                            "profile_id": pid,
                            "nickname": profile.nickname,
                            "avatar_style": profile.avatar_style,
                            "mentor_persona": self.selected_persona,
                            "dao_heart": dh
                        }),
                        true,
                    );
                }
                if ui.button("🚀 启动本地大模型").clicked() {
                    self.trigger_post(
                        "启动本地大模型",
                        "/api/v1/immortal/mentor/start_llm",
                        json!({}),
                        false,
                    );
                }
                if ui.button("⚡ 测试默认/当前模型").clicked() {
                    let test_model = self.custom_mentor_model.trim();
                    let test_base = self.custom_mentor_base_url.trim();
                    self.trigger_post(
                        "测试默认模型",
                        "/api/v1/immortal/mentor/ask",
                        json!({
                            "profile_id": pid,
                            "question": "请用两句话确认你当前已连通，并给我一条今天10分钟可落地的微行动建议。",
                            "use_local_llm": true,
                            "mentor_model": test_model,
                            "mentor_base_url": test_base,
                            "local_llm_model": test_model,
                            "local_llm_base_url": test_base
                        }),
                        true,
                    );
                }
            });
        });

        ui.add_space(10.0);

        // Quick Mentor Actions + Multi-turn Q&A
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("师尊问答传功").size(16.0).color(GOLD).strong());
                if ui.button("📜 本周复盘").clicked() {
                    self.trigger_post(
                        "生成周度复盘",
                        "/api/v1/immortal/mentor/review",
                        json!({ "profile_id": pid }),
                        true,
                    );
                }
                if ui.button("💡 悟道沉淀").clicked() {
                    if let Some(ev) = snap.timeline.iter().find(|e| {
                        e.revoked_at.is_none()
                            && e.source_type != "simulation"
                            && e.event_type != "ai_simulation"
                    }) {
                        let q_draft = self.mentor_question.trim();
                        let reflection: String = if !q_draft.is_empty() {
                            q_draft.chars().take(600).collect()
                        } else if let Some(last_mentor) = snap
                            .mentor_messages
                            .iter()
                            .rev()
                            .find(|m| m.role != "user" && !m.content.trim().is_empty())
                        {
                            last_mentor.content.trim().chars().take(600).collect()
                        } else if !ev.reason.trim().is_empty() {
                            format!("悟道沉淀：{}", ev.reason.trim())
                                .chars()
                                .take(600)
                                .collect()
                        } else {
                            "今日悟道沉淀：专注现实微动作与实践复盘。".to_string()
                        };
                        self.trigger_post(
                            "提炼悟道心法",
                            "/api/v1/immortal/philosophy/distill",
                            json!({
                                "profile_id": pid,
                                "event_id": ev.event_id,
                                "reflection": reflection,
                                "user_authorized": true
                            }),
                            true,
                        );
                    } else {
                        self.status_banner =
                            "请先完成至少 1 项真实修炼行动或休养记录，再点击悟道沉淀。".into();
                    }
                }
            });
            ui.add_space(6.0);

            if self.busy {
                ui.label(RichText::new("⏳ 师尊正在思考，本地大模型生成中，请稍候（最长约 2 分钟）…").color(GOLD));
            }
            if !self.last_mentor_answer.is_empty() {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.label(RichText::new("师尊最新回复").color(GOLD).strong());
                        ui.label(RichText::new(&self.last_mentor_answer).color(TEXT_MAIN));
                    });
                ui.add_space(6.0);
            }

            egui::ScrollArea::vertical()
                .max_height(300.0)
                .stick_to_bottom(true)
                .show(ui, |ui| {
                    if snap.mentor_messages.is_empty() {
                        ui.label(RichText::new("尚未请教师尊，可在下方直接发问或点击快捷问题。").color(TEXT_MUTED));
                    }
                    for msg in &snap.mentor_messages {
                        let is_user = msg.role == "user";
                        egui::Frame::none()
                            .fill(if is_user { AZURE_SOFT } else { BG_CARD_ALT })
                            .rounding(Rounding::same(8.0))
                            .inner_margin(egui::Margin::same(10.0))
                            .show(ui, |ui| {
                                ui.horizontal(|ui| {
                                    ui.label(
                                        RichText::new(if is_user { "弟子" } else { "师尊" })
                                            .color(if is_user { AZURE } else { GOLD })
                                            .strong(),
                                    );
                                    if !msg.model_id.is_empty() {
                                        theme::pill(ui, &msg.model_id, GOLD_SOFT, GOLD);
                                    }
                                    if !is_user {
                                        ui.with_layout(
                                            egui::Layout::right_to_left(egui::Align::Center),
                                            |ui| {
                                                if ui.small_button("⚡ 收入灵光匣").clicked() {
                                                    let snippet: String = msg.content.chars().take(180).collect();
                                                    let _ = self.inspiration.state.add_spark(
                                                        &format!("【师尊传功】{snippet}"),
                                                        "师尊悟道",
                                                    );
                                                    self.status_banner = "已将师尊答复收入灵光匣！".into();
                                                    self.gameplay.trigger_celebration();
                                                }
                                                if ui.small_button("📋 复制").clicked() {
                                                    ui.output_mut(|o| o.copied_text = msg.content.clone());
                                                    self.status_banner = "已复制师尊答复到剪贴板".into();
                                                }
                                            },
                                        );
                                    }
                                });
                                ui.label(RichText::new(&msg.content).color(TEXT_MAIN));
                            });
                        ui.add_space(6.0);
                    }
                });

            ui.add_space(8.0);
            let mentor_reading = crate::metaphysics::deduce_personal_reading(
                snap,
                &self.inspiration.state,
                &self.market.state,
                &self.gameplay.fun,
                &self.zen_fusion.state,
                &self.meta_profile,
            );
            let oracle_prompts = crate::metaphysics::deduce_mentor_oracle_prompts(
                &mentor_reading,
                &self.inspiration.state,
            );
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("☯ 命盘定制直问：")
                        .size(11.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                for (btn_lbl, full_q) in oracle_prompts {
                    if ui
                        .small_button(btn_lbl)
                        .on_hover_text(&full_q)
                        .clicked()
                    {
                        self.trigger_post(
                            "向师尊请教",
                            "/api/v1/immortal/mentor/ask",
                            json!({
                                "profile_id": pid,
                                "question": full_q,
                                "mentor_model": self.custom_mentor_model.trim(),
                                "mentor_base_url": self.custom_mentor_base_url.trim()
                            }),
                            true,
                        );
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                for q in [
                    "我今天只有20分钟，该先做哪件最关键的事？",
                    "帮我拆解当前最大目标的第一小步",
                    "如何平衡技艺精进与身心休养？",
                    "结合我当前藏经阁与技能树，推荐一个本周最顺手的小作品",
                    "帮我为自创宗门写一段真诚不油腻的 7 日招贤宣言",
                    "给我一个 15 分钟就能完成的无痛破冰微步",
                ] {
                    if ui.small_button(q).clicked() {
                        self.mentor_question = q.to_string();
                    }
                }
            });
            ui.horizontal(|ui| {
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut self.mentor_question)
                        .desired_width(540.0)
                        .hint_text("向师尊请教修炼或现实目标问题（按 Enter 发送）..."),
                );
                let enter_pressed =
                    resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                if (theme::gold_button(ui, "传音问师尊").clicked() || enter_pressed)
                    && !self.mentor_question.trim().is_empty()
                {
                    let q = self.mentor_question.trim().to_string();
                    self.mentor_question.clear();
                    self.trigger_post(
                        "向师尊请教",
                        "/api/v1/immortal/mentor/ask",
                        json!({
                            "profile_id": pid,
                            "question": q,
                            "mentor_model": self.custom_mentor_model.trim(),
                            "mentor_base_url": self.custom_mentor_base_url.trim()
                        }),
                        true,
                    );
                }
            });
        });
    }

    fn render_goals(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        let goal_reading = crate::metaphysics::deduce_personal_reading(
            snap,
            &self.inspiration.state,
            &self.market.state,
            &self.gameplay.fun,
            &self.zen_fusion.state,
            &self.meta_profile,
        );
        let active_goal_title = snap
            .goals
            .first()
            .map(|g| g.title.as_str())
            .unwrap_or(self.new_goal_title.as_str());
        let micro_step =
            crate::metaphysics::deduce_goal_micro_step(active_goal_title, &goal_reading);
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(&micro_step.headline)
                        .size(12.2)
                        .color(TEXT_PARCHMENT),
                );
                if ui.small_button("✨ 收入灵光匣").clicked() {
                    if self
                        .inspiration
                        .state
                        .add_spark(&micro_step.spark_text, "目标微步")
                        .is_ok()
                    {
                        self.status_banner = "🌱 已将今日 5 分钟目标微步收入灵光匣！".into();
                        self.gameplay.trigger_celebration();
                        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                    }
                }
            });
        });
        ui.add_space(6.0);

        theme::xianxia_card(ui, GOLD, |ui| {
            ui.label(RichText::new("大道志向与渡劫里程碑").size(16.0).color(GOLD).strong());
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("零输入道志预设：").size(11.5).color(TEXT_MUTED));
                for (title, path, days) in [
                    ("7日打磨并上架1份轻量作品包", "chuangzuo_dao", 7_i64),
                    ("14日整理藏经阁10篇精选笔记", "zhihui_dao", 14_i64),
                    ("7日温润早睡与本草茶饮节律", "yangsheng_dao", 7_i64),
                    ("21日每天25分钟专注剑心块", "zilv_dao", 21_i64),
                ] {
                    if ui.small_button(title).clicked() {
                        self.new_goal_title = title.to_string();
                        self.new_goal_path = path.to_string();
                        self.new_goal_days = days;
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut self.new_goal_title)
                        .desired_width(260.0)
                        .hint_text("输入新的阶段目标..."),
                );
                let selected_path_name = snap
                    .dao_paths
                    .iter()
                    .find(|d| d.key == self.new_goal_path)
                    .map(|d| d.name.as_str())
                    .unwrap_or(&self.new_goal_path);
                egui::ComboBox::from_id_salt("goal_dao_path_cb")
                    .selected_text(selected_path_name)
                    .width(110.0)
                    .show_ui(ui, |ui| {
                        for dp in &snap.dao_paths {
                            ui.selectable_value(&mut self.new_goal_path, dp.key.clone(), &dp.name);
                        }
                    });
                ui.add(egui::DragValue::new(&mut self.new_goal_days).range(3..=365).suffix(" 天"));
                if theme::gold_button(ui, "+ 立下道志").clicked() && !self.new_goal_title.trim().is_empty() {
                    let title = self.new_goal_title.trim().to_string();
                    self.new_goal_title.clear();
                    self.trigger_post(
                        "创建大道志向",
                        "/api/v1/immortal/goals",
                        json!({
                            "profile_id": pid,
                            "title": title,
                            "dao_path": self.new_goal_path,
                            "target_days": self.new_goal_days
                        }),
                        true,
                    );
                }
            });
            ui.add_space(8.0);
            for g in &snap.goals {
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            theme::pill(ui, &g.status, JADE_SOFT, JADE);
                            ui.label(RichText::new(&g.title).size(14.0).color(TEXT_MAIN).strong());
                            ui.label(RichText::new(format!("({}天 · {})", g.target_days, g.dao_path)).size(11.5).color(TEXT_MUTED));
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                if g.status == "active" {
                                    if theme::gold_button(ui, "⚡ 渡劫达成 (+35)").clicked() {
                                        self.trigger_post(
                                            &format!("渡劫达成：{}", g.title),
                                            "/api/v1/immortal/events/record",
                                            json!({
                                                "profile_id": pid,
                                                "event_type": "project_milestone",
                                                "dimension": g.dimension,
                                                "source_ref": g.goal_id,
                                                "evidence_ref": format!("goal-milestone:{}", g.goal_id),
                                                "reason": format!("完成阶段志向：{}", g.title)
                                            }),
                                            true,
                                        );
                                    }
                                    if ui.small_button("🧠 请师尊拆解").clicked() {
                                        self.mentor_question = format!(
                                            "请帮我把「{}」（{}天）拆解成今天 15 分钟就能开始的无痛第一步。",
                                            g.title, g.target_days
                                        );
                                        self.active_hall = Hall::Mentor;
                                    }
                                }
                            });
                        });
                    });
                ui.add_space(5.0);
            }
        });

        ui.add_space(10.0);

        ui.columns(2, |cols| {
            theme::xianxia_card(&mut cols[0], JADE, |ui| {
                ui.label(RichText::new("本地现实证据采集").size(15.0).color(JADE).strong());
                ui.horizontal(|ui| {
                    ui.label("扫描最近 Git 提交数：");
                    ui.add(egui::DragValue::new(&mut self.git_max_commits).range(1..=20));
                    if ui.button("扫描 Git 候选证据").clicked() {
                        self.trigger_post(
                            "扫描本地 Git 证据",
                            "/api/v1/immortal/evidence/scan_local",
                            json!({
                                "profile_id": pid,
                                "max_commits": self.git_max_commits,
                                "dimension": "lingli"
                            }),
                            true,
                        );
                    }
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label("工作区子目录：");
                    ui.add(egui::TextEdit::singleline(&mut self.artifact_subdir).desired_width(140.0));
                    if ui.button("扫描作品文件").clicked() {
                        self.trigger_post(
                            "扫描本地作品文件",
                            "/api/v1/immortal/evidence/scan_artifacts",
                            json!({
                                "profile_id": pid,
                                "subdir": self.artifact_subdir.trim(),
                                "max_files": 6,
                                "dimension": "linggan"
                            }),
                            true,
                        );
                    }
                });

                let candidates: Vec<_> = snap
                    .timeline
                    .iter()
                    .filter(|ev| ev.verification_status == "candidate_unverified" && ev.revoked_at.is_none())
                    .take(6)
                    .collect();
                if !candidates.is_empty() {
                    ui.add_space(8.0);
                    ui.label(
                        RichText::new(format!("待确认候选证据（{} 条，确认后计入 +20 道果）：", candidates.len()))
                            .size(11.5)
                            .color(GOLD),
                    );
                    for ev in candidates {
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new(&ev.reason).size(11.5).color(TEXT_MAIN));
                            if theme::jade_button(ui, "✓ 确认计入修为").clicked() {
                                self.trigger_post(
                                    "确认候选证据",
                                    "/api/v1/immortal/evidence/confirm",
                                    json!({
                                        "profile_id": pid,
                                        "candidate_event_id": ev.event_id,
                                        "dimension": ev.dimension
                                    }),
                                    true,
                                );
                            }
                        });
                    }
                }
            });

            theme::xianxia_card(&mut cols[1], AZURE, |ui| {
                ui.label(RichText::new("本地授权连接器（.ics / .csv）").size(15.0).color(AZURE).strong());
                ui.horizontal(|ui| {
                    ui.selectable_value(&mut self.connector_type, "local_ics_calendar".to_string(), "日历 .ics");
                    ui.selectable_value(&mut self.connector_type, "local_activity_csv".to_string(), "活动 .csv");
                });
                ui.text_edit_singleline(&mut self.connector_file_path);
                if ui.button("明确授权并导入本地文件").clicked() && !self.connector_file_path.trim().is_empty() {
                    self.trigger_post(
                        "导入本地授权连接器",
                        "/api/v1/immortal/connectors/import_local",
                        json!({
                            "profile_id": pid,
                            "connector_type": self.connector_type,
                            "file_path": self.connector_file_path.trim(),
                            "consent_granted": true
                        }),
                        true,
                    );
                }
                ui.add_space(6.0);
                for c in &snap.connectors {
                    ui.horizontal(|ui| {
                        theme::pill(ui, &c.consent_status, JADE_SOFT, JADE);
                        ui.label(RichText::new(format!("{} (导入 {})", c.connector_type, c.imported_count)).size(11.5));
                        if c.consent_status == "granted" && ui.small_button("撤销授权").clicked() {
                            self.trigger_post(
                                "撤销连接器授权",
                                "/api/v1/immortal/connectors/revoke",
                                json!({ "profile_id": pid, "connector_id": c.connector_id }),
                                true,
                            );
                        }
                    });
                }
            });
        });
    }

    fn render_sects(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        theme::draw_banner_header(
            ui,
            self.textures.sect_banner.as_ref(),
            "宗",
            "万道宗门 · 丹鼎问道与开宗立派",
            "十二大道兴趣宗门（含药王丹宗）· 筑基凝元解锁自创宗门与招收弟子",
            124.0,
        );
        ui.add_space(10.0);

        let sect_reading = crate::metaphysics::deduce_personal_reading(
            snap,
            &self.inspiration.state,
            &self.market.state,
            &self.gameplay.fun,
            &self.zen_fusion.state,
            &self.meta_profile,
        );
        let (bell_name, bell_creed) = snap
            .custom_sects
            .first()
            .map(|s| (s.name.as_str(), s.creed.as_str()))
            .unwrap_or((self.custom_sect_name.as_str(), self.custom_sect_creed.as_str()));
        let bell = crate::metaphysics::deduce_sect_morning_bell(bell_name, bell_creed, &sect_reading);
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new(&bell.bell_line).size(12.0).color(TEXT_PARCHMENT));
                if ui.small_button("📋 复制今日招贤短帖").clicked() {
                    ui.ctx().copy_text(bell.recruit_post.clone());
                    self.status_banner = "🔔 已复制今日宗门招贤短帖！".into();
                    self.gameplay.trigger_celebration();
                }
            });
        });
        ui.add_space(8.0);

        // Custom Sect Founding & Disciple Recruitment
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("🏯 开宗立派与招收弟子").size(16.0).color(GOLD).strong());
                if let Some(st) = &snap.sect_founding_status {
                    if st.eligible {
                        theme::pill(
                            ui,
                            &format!("已解锁开宗 · 弟子上限 {} 人", st.max_disciples),
                            JADE_SOFT,
                            JADE,
                        );
                    } else {
                        theme::pill(
                            ui,
                            &format!("需 {}（还差 {} 道果）", st.required_realm, st.points_needed),
                            CRIMSON_SOFT,
                            CRIMSON,
                        );
                    }
                }
                if ui
                    .small_button("🏯 导出宗门公开招生页 (SECT_CARD.html)")
                    .clicked()
                {
                    let base = crate::creator::CreatorState::storage_dir();
                    let term = cosmos::current_solar_term();
                    match cosmos::export_sect_card_html(snap, &self.market.creator.state, term, &base)
                    {
                        Ok(path) => {
                            cosmos::open_path_in_os(&path.display().to_string());
                            self.status_banner =
                                format!("🏯 宗门公开招生页已生成并打开：{}", path.display());
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        Err(e) => self.error_banner = Some(e),
                    }
                }
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("零输入开宗预设：").size(11.5).color(TEXT_MUTED));
                for (name, path, creed) in [
                    ("百草炼丹阁", "yangsheng_dao", "采本草之精华，调饮食与作息以养元神"),
                    ("青云垂钓宗", "xinjing_dao", "观水静心，稳杆待机，不急不躁"),
                    ("独立造物社", "chuangzuo_dao", "以真实可运行作品证道，拒绝空谈"),
                    ("墨香书院", "zhihui_dao", "日积跬步，著书立说，以文字明心见性"),
                ] {
                    if ui.small_button(name).clicked() {
                        self.custom_sect_name = name.to_string();
                        self.custom_sect_path = path.to_string();
                        self.custom_sect_creed = creed.to_string();
                    }
                }
            });
            ui.horizontal(|ui| {
                ui.label("宗门名：");
                ui.add(egui::TextEdit::singleline(&mut self.custom_sect_name).desired_width(170.0));
                ui.label("宗旨：");
                ui.add(egui::TextEdit::singleline(&mut self.custom_sect_creed).desired_width(280.0));
                let eligible = snap
                    .sect_founding_status
                    .as_ref()
                    .map(|s| s.eligible)
                    .unwrap_or(false);
                if ui
                    .add_enabled(eligible, egui::Button::new("✦ 开宗立派").fill(GOLD))
                    .clicked()
                    && !self.custom_sect_name.trim().is_empty()
                {
                    self.trigger_post(
                        "开宗立派",
                        "/api/v1/immortal/sect/found",
                        json!({
                            "profile_id": pid,
                            "name": self.custom_sect_name.trim(),
                            "dao_path": self.custom_sect_path,
                            "creed": self.custom_sect_creed.trim(),
                            "challenge_title": self.custom_sect_challenge.trim()
                        }),
                        true,
                    );
                }
            });

            if !snap.custom_sects.is_empty() {
                ui.add_space(8.0);
                for sect in &snap.custom_sects {
                    egui::Frame::none()
                        .fill(BG_CARD_ALT)
                        .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.5)))
                        .rounding(Rounding::same(8.0))
                        .inner_margin(egui::Margin::same(10.0))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(&sect.name).size(15.0).color(GOLD).strong());
                                theme::pill(ui, &format!("拜师令 {}", sect.invite_code), GOLD_SOFT, GOLD);
                                if ui.small_button("复制拜师令").clicked() {
                                    ui.output_mut(|o| o.copied_text = sect.invite_code.clone());
                                    self.status_banner = format!("已复制拜师令 {}", sect.invite_code);
                                }
                                ui.label(
                                    RichText::new(format!("门下弟子 {} 人", sect.disciples.len()))
                                        .size(11.5)
                                        .color(JADE),
                                );
                            });
                            ui.label(RichText::new(&sect.creed).size(12.0).color(TEXT_MUTED));
                            ui.horizontal(|ui| {
                                ui.add(
                                    egui::TextEdit::singleline(&mut self.disciple_name)
                                        .desired_width(140.0)
                                        .hint_text("弟子道号"),
                                );
                                ui.selectable_value(&mut self.disciple_kind, "local_member".to_string(), "亲传/同修");
                                ui.selectable_value(&mut self.disciple_kind, "invited_peer".to_string(), "受邀道友");
                                ui.selectable_value(&mut self.disciple_kind, "ai_avatar".to_string(), "护法AI分身");
                                if theme::jade_button(ui, "+ 收入门墙").clicked() {
                                    let dname = if self.disciple_name.trim().is_empty() {
                                        "青囊护法分身".to_string()
                                    } else {
                                        self.disciple_name.trim().to_string()
                                    };
                                    self.disciple_name.clear();
                                    self.trigger_post(
                                        &format!("招收弟子：{dname}"),
                                        "/api/v1/immortal/sect/recruit",
                                        json!({
                                            "profile_id": pid,
                                            "sect_id": sect.sect_id,
                                            "disciple_name": dname,
                                            "disciple_kind": self.disciple_kind,
                                            "role_title": self.disciple_role
                                        }),
                                        true,
                                    );
                                }
                            });
                            for d in &sect.disciples {
                                ui.horizontal(|ui| {
                                    theme::pill(ui, &d.disciple_kind, AZURE_SOFT, AZURE);
                                    ui.label(RichText::new(format!("{} · {}", d.disciple_name, d.role_title)).size(12.0));
                                    if ui.small_button("请离").clicked() {
                                        self.trigger_post(
                                            "请离弟子",
                                            "/api/v1/immortal/sect/dismiss",
                                            json!({
                                                "profile_id": pid,
                                                "sect_id": sect.sect_id,
                                                "disciple_id": d.disciple_id
                                            }),
                                            true,
                                        );
                                    }
                                });
                            }
                        });
                    ui.add_space(6.0);
                }
            }
        });

        ui.add_space(10.0);

        // 12 Interest Sects Grid
        theme::xianxia_card(ui, JADE, |ui| {
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(format!("十二万道宗门（共 {} 宗 · 含药王丹宗）", snap.sect_catalog.len()))
                        .size(15.5)
                        .color(JADE)
                        .strong(),
                );
                if ui.small_button("📦 导出功法包").clicked() {
                    self.trigger_post(
                        "导出隐私脱敏功法包",
                        "/api/v1/immortal/sect/export_pack",
                        json!({ "profile_id": pid }),
                        false,
                    );
                }
            });
            ui.add_space(6.0);
            egui::Grid::new("sect_grid_12")
                .num_columns(3)
                .spacing(Vec2::new(10.0, 10.0))
                .show(ui, |ui| {
                    for (idx, sect) in snap.sect_catalog.iter().enumerate() {
                        egui::Frame::none()
                            .fill(BG_CARD_ALT)
                            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
                            .rounding(Rounding::same(8.0))
                            .inner_margin(egui::Margin::same(10.0))
                            .show(ui, |ui| {
                                ui.set_width(300.0);
                                ui.label(RichText::new(&sect.name).color(GOLD).strong());
                                ui.label(RichText::new(&sect.tagline).size(11.5).color(TEXT_MUTED));
                                ui.add_space(4.0);
                                if ui.small_button("加入 7 日试炼").clicked() {
                                    self.trigger_post(
                                        &format!("加入{}", sect.name),
                                        "/api/v1/immortal/sect/join_challenge",
                                        json!({ "profile_id": pid, "sect_id": sect.sect_id }),
                                        true,
                                    );
                                }
                            });
                        if (idx + 1) % 3 == 0 {
                            ui.end_row();
                        }
                    }
                });
        });

        ui.add_space(10.0);
        theme::xianxia_card(ui, AZURE, |ui| {
            ui.label(RichText::new("导入外部功法包（自动安全审计）").color(AZURE).strong());
            ui.add(
                egui::TextEdit::multiline(&mut self.import_pack_json)
                    .desired_rows(2)
                    .desired_width(f32::INFINITY)
                    .hint_text("粘贴功法包 JSON..."),
            );
            if ui.button("安全审计并导入").clicked() && !self.import_pack_json.trim().is_empty() {
                if let Ok(pack) = serde_json::from_str::<Value>(&self.import_pack_json) {
                    self.trigger_post(
                        "审计并导入功法包",
                        "/api/v1/immortal/sect/import_pack",
                        json!({ "profile_id": pid, "pack": pack }),
                        true,
                    );
                } else {
                    self.error_banner = Some("功法包不是合法 JSON".to_string());
                }
            }
        });
    }

    fn render_chronicle(&mut self, ui: &mut egui::Ui, snap: &ImmortalSnapshot) {
        let Some(profile) = &snap.profile else {
            self.render_onboarding(ui);
            return;
        };
        let pid = profile.profile_id.clone();

        ui.columns(2, |cols| {
            theme::xianxia_card(&mut cols[0], VIOLET, |ui| {
                ui.label(RichText::new("天道推演沙盘（纯推演，不计入正式修为）").color(VIOLET).strong());
                ui.text_edit_singleline(&mut self.sim_goal_text);
                if theme::gold_button(ui, "🔮 推演 3 条路径").clicked() {
                    self.trigger_post(
                        "天道路径推演",
                        "/api/v1/immortal/simulator/run",
                        json!({
                            "profile_id": pid,
                            "wish": self.sim_goal_text.trim(),
                            "weekly_hours": 6,
                            "horizon_weeks": 4
                        }),
                        true,
                    );
                }
                ui.add_space(8.0);
                ui.label(RichText::new("破境纪念与成长报告").color(GOLD).strong());
                ui.horizontal(|ui| {
                    if ui.button("🎬 生成破境短片分镜").clicked() {
                        self.trigger_post(
                            "生成破境分镜",
                            "/api/v1/immortal/chronicle/generate",
                            json!({ "profile_id": pid }),
                            false,
                        );
                    }
                    if ui.button("📄 导出 Markdown 成长报告").clicked() {
                        self.trigger_post(
                            "生成成长报告",
                            "/api/v1/immortal/chronicle/report",
                            json!({ "profile_id": pid }),
                            false,
                        );
                    }
                });
            });

            theme::xianxia_card(&mut cols[1], AZURE, |ui| {
                ui.label(
                    RichText::new(format!(
                        "数字分身实态（注册 {} · 可执行 {}）",
                        snap.avatars_report.registered_count, snap.avatars_report.executable_count
                    ))
                    .color(AZURE)
                    .strong(),
                );
                for av in &snap.avatars_report.avatars {
                    ui.horizontal(|ui| {
                        theme::pill(
                            ui,
                            &av.status_label,
                            if av.executable_now { JADE_SOFT } else { CRIMSON_SOFT },
                            if av.executable_now { JADE } else { CRIMSON },
                        );
                        ui.label(RichText::new(format!("{} · {}", av.display_name, av.title)).size(12.0));
                    });
                }
            });
        });

        ui.add_space(10.0);
        ui.columns(2, |cols| {
            theme::xianxia_card(&mut cols[0], GOLD, |ui| {
                ui.label(RichText::new("周度复盘与悟道心法墙").color(GOLD).strong());
                if let Some(ws) = &snap.weekly_summary {
                    ui.label(
                        RichText::new(format!(
                            "近 {} 天道果 {:+} · 完成 {} 次 · 休养 {} 次 · 进行中目标 {}",
                            ws.window_days,
                            ws.weekly_score_delta,
                            ws.completed_count,
                            ws.rest_or_decline_count,
                            ws.active_goals_count
                        ))
                        .size(12.0)
                        .color(JADE),
                    );
                    if !ws.next_breakthrough.is_empty() {
                        ui.label(RichText::new(&ws.next_breakthrough).size(11.5).color(TEXT_MUTED));
                    }
                }
                ui.add_space(6.0);
                if snap.philosophy_experiences.is_empty() {
                    ui.label(RichText::new("尚未沉淀悟道心法，可在「师尊问道」点击悟道沉淀。").size(11.5).color(TEXT_MUTED));
                } else {
                    for ph in snap.philosophy_experiences.iter().take(5) {
                        ui.label(RichText::new(format!("• [{}] {}", ph.kind, ph.summary)).size(11.5).color(TEXT_MAIN));
                    }
                }
            });

            theme::xianxia_card(&mut cols[1], JADE, |ui| {
                ui.label(RichText::new("生态知识沉淀与真金桥").color(JADE).strong());
                ui.horizontal(|ui| {
                    ui.add(egui::TextEdit::singleline(&mut self.knowledge_title).desired_width(140.0).hint_text("知识标题"));
                    ui.add(egui::TextEdit::singleline(&mut self.knowledge_summary).desired_width(180.0).hint_text("一句话摘要"));
                    if ui.small_button("沉淀节点").clicked() && !self.knowledge_title.trim().is_empty() {
                        let t = self.knowledge_title.trim().to_string();
                        let s = self.knowledge_summary.trim().to_string();
                        self.knowledge_title.clear();
                        self.knowledge_summary.clear();
                        self.trigger_post(
                            "沉淀修仙知识节点",
                            "/api/v1/immortal/knowledge/capture",
                            json!({ "profile_id": pid, "title": t, "summary": s, "node_type": "method" }),
                            true,
                        );
                    }
                });
                if let Some(eco) = &snap.ecosystem {
                    ui.label(
                        RichText::new(format!(
                            "知识节点 {} · 改进提案 {} · 真实订单 {}（沙盘隔离 {}）",
                            eco.knowledge_nodes.len(),
                            eco.improvement_proposals.len(),
                            eco.money_bridge.real_orders_count,
                            eco.money_bridge.simulation_orders_isolated_count
                        ))
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    for ord in eco.money_bridge.real_orders.iter().filter(|o| o.qualifies_for_milestone).take(3) {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(format!("{} ({})", ord.title, ord.status)).size(11.5));
                            if ui.small_button("同步真实里程碑").clicked() {
                                self.trigger_post(
                                    "同步真实成交里程碑",
                                    "/api/v1/immortal/money/sync_milestone",
                                    json!({ "profile_id": pid, "order_id": ord.order_id, "dimension": "liliang" }),
                                    true,
                                );
                            }
                        });
                    }
                }
            });
        });

        ui.add_space(10.0);
        theme::xianxia_card(ui, JADE, |ui| {
            ui.label(RichText::new("近期成长时间线（可撤回）").color(JADE).strong());
            for ev in snap.timeline.iter().take(12) {
                ui.horizontal(|ui| {
                    theme::pill(ui, &format!("{:+}分", ev.score_delta), GOLD_SOFT, GOLD);
                    theme::pill(ui, &ev.verification_status, AZURE_SOFT, AZURE);
                    ui.label(RichText::new(&ev.reason).size(12.0).color(TEXT_MAIN));
                    if ev.revoked_at.is_none() && ev.score_delta > 0 && ui.small_button("撤回").clicked() {
                        self.trigger_post(
                            "撤回成长记录",
                            "/api/v1/immortal/events/revoke",
                            json!({
                                "profile_id": pid,
                                "event_id": ev.event_id,
                                "reason": "Rust 客户端用户主动撤回"
                            }),
                            true,
                        );
                    }
                });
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
        let snap = self.snapshot.clone().unwrap_or_default();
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
                self.status_banner = format!(
                    "🚀 已一键构建全站个人数字宇宙（{} 项文件已同步至 creator_shop/ · {}）并打开门户！",
                    rep.generated_files.len(),
                    audit_tag
                );
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            Err(e) => {
                self.status_banner = e;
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
                self.status_banner = format!(
                    "乾坤袋全量备份成功（{} 份资产）：{}",
                    count,
                    path.display()
                );
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            Err(e) => {
                self.status_banner = e;
            }
        }
    }

    fn render_settings(&mut self, ui: &mut egui::Ui, snap: Option<&ImmortalSnapshot>) {
        // One-Click Local Sovereign Asset Backup & Restore (万道乾坤袋)
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.label(
                RichText::new("📦 万道乾坤袋 · 全量本地资产一键备份与跨机恢复")
                    .size(16.0)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            ui.label(
                RichText::new(
                    "把你的灵光匣、创意发酵、数字作品包、真实收益账本、同修名片、灵宠羁绊与山海声景打包成单个 JSON 乾坤袋，随时安心迁移。",
                )
                .size(12.0)
                .color(TEXT_PARCHMENT),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                if theme::gold_button(ui, "📦 一键打包全量备份").clicked() {
                    self.run_full_backup();
                }
                if ui.button("♻ 从最新乾坤袋恢复并热重载").clicked() {
                    let dir = crate::backup::data_dir();
                    match crate::backup::restore_latest_backup(&dir) {
                        Ok(count) => {
                            self.reload_all_local_states();
                            self.status_banner = format!(
                                "已从最新乾坤袋恢复 {} 份本地资产并完成热重载！",
                                count
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        Err(e) => {
                            self.status_banner = e;
                        }
                    }
                }
                if ui.button("📂 打开备份目录").clicked() {
                    crate::backup::open_backups_dir(&crate::backup::data_dir());
                }
            });
        });
        ui.add_space(10.0);

        theme::xianxia_card(ui, AZURE, |ui| {
            ui.label(RichText::new("本地后端灵脉连接").size(16.0).color(AZURE).strong());
            ui.horizontal(|ui| {
                ui.label("API 地址：");
                ui.add(egui::TextEdit::singleline(&mut self.api_url).desired_width(260.0));
                ui.label("Bearer Token：");
                ui.add(egui::TextEdit::singleline(&mut self.token).password(true).desired_width(220.0));
                if theme::gold_button(ui, "重新连接").clicked() {
                    self.trigger_refresh();
                    self.trigger_discover_models();
                }
            });
        });

        if let Some(s) = snap {
            if let Some(p) = &s.profile {
                let pid = p.profile_id.clone();
                ui.add_space(10.0);
                theme::xianxia_card(ui, JADE, |ui| {
                    ui.label(RichText::new("数据导出与记忆主权").size(15.0).color(JADE).strong());
                    if !s.memory_candidates.is_empty() {
                        ui.label(
                            RichText::new(format!("待审阅记忆候选（{} 条，未经确认不写入长期记忆）：", s.memory_candidates.len()))
                                .size(12.0)
                                .color(GOLD),
                        );
                        for mc in &s.memory_candidates {
                            ui.horizontal_wrapped(|ui| {
                                theme::pill(ui, &mc.kind, GOLD_SOFT, GOLD);
                                ui.label(RichText::new(&mc.content).size(12.0));
                                if theme::jade_button(ui, "确认记住").clicked() {
                                    self.trigger_post(
                                        "确认长期记忆",
                                        "/api/v1/immortal/memory/confirm",
                                        json!({ "profile_id": pid, "candidate_id": mc.id }),
                                        true,
                                    );
                                }
                            });
                        }
                        ui.add_space(6.0);
                    }
                    if !s.user_memories.is_empty() {
                        ui.label(RichText::new(format!("已确认记忆（{} 条，可随时遗忘）：", s.user_memories.len())).size(12.0).color(AZURE));
                        for mem in s.user_memories.iter().take(6) {
                            ui.horizontal_wrapped(|ui| {
                                ui.label(RichText::new(format!("• {}", mem.content)).size(11.5));
                                if ui.small_button("撤回遗忘").clicked() {
                                    self.trigger_post(
                                        "撤回个人记忆",
                                        "/api/v1/immortal/memory/retract",
                                        json!({ "profile_id": pid, "memory_id": mem.id }),
                                        true,
                                    );
                                }
                            });
                        }
                        ui.add_space(6.0);
                    }
                    ui.horizontal(|ui| {
                        if ui.button("📤 导出后端修仙主档 (JSON)").clicked() {
                            self.trigger_export();
                        }
                        if theme::gold_button(ui, "📦 导出全量合集（主档+丹房+市集+灵宠）").clicked() {
                            let bundle = json!({
                                "format": "muse_immortal_full_backup_v1",
                                "snapshot": s,
                                "fun_state": self.gameplay.fun,
                                "inspiration_state": self.inspiration.state,
                                "zen_fusion_state": self.zen_fusion.state,
                                "creator_state": self.market.creator.state,
                                "market_state": self.market.state,
                                "adventure_state": self.market.adventure.state,
                                "fellowship_state": self.market.fellowship.state,
                                "pet_state": self.pet.state,
                                "metaphysics_profile": self.meta_profile,
                            });
                            if let Ok(pretty) = serde_json::to_string_pretty(&bundle) {
                                let out_dir = crate::market::MarketState::storage_dir();
                                let _ = std::fs::create_dir_all(&out_dir);
                                let out_path = out_dir.join("muse_immortal_full_backup.json");
                                let _ = std::fs::write(&out_path, &pretty);
                                self.exported_json_preview = pretty.chars().take(4000).collect();
                                self.status_banner = format!("✓ 全量档案已备份至 {}", out_path.display());
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        }
                    });
                    if !self.exported_json_preview.is_empty() {
                        egui::ScrollArea::vertical().max_height(150.0).show(ui, |ui| {
                            ui.monospace(&self.exported_json_preview);
                        });
                    }
                });

                ui.add_space(10.0);
                theme::xianxia_card(ui, CRIMSON, |ui| {
                    ui.label(RichText::new("危险区：停用或彻底删除档案").color(CRIMSON).strong());
                    ui.label(
                        RichText::new(format!(
                            "停用确认口令：{}  |  彻底删除口令：{}",
                            s.confirmation_phrases.deactivate, s.confirmation_phrases.hard_delete
                        ))
                        .size(11.5)
                        .color(TEXT_MUTED),
                    );
                    ui.horizontal(|ui| {
                        ui.text_edit_singleline(&mut self.danger_phrase);
                        if ui.button("停用档案").clicked() {
                            self.trigger_post(
                                "停用档案",
                                "/api/v1/immortal/data/delete",
                                json!({
                                    "profile_id": pid,
                                    "mode": "deactivate",
                                    "confirmation_phrase": self.danger_phrase.trim()
                                }),
                                true,
                            );
                        }
                        if ui.button("彻底删除").clicked() {
                            self.trigger_post(
                                "彻底删除档案",
                                "/api/v1/immortal/data/delete",
                                json!({
                                    "profile_id": pid,
                                    "mode": "hard_delete",
                                    "confirmation_phrase": self.danger_phrase.trim()
                                }),
                                true,
                            );
                        }
                    });
                });
            }
        }
    }
    fn cycle_realm_theme(&mut self) {
        let all = zen_fusion::RealmTheme::all();
        let cur = all
            .iter()
            .position(|t| *t == self.zen_fusion.state.realm_theme)
            .unwrap_or(0);
        let next = all[(cur + 1) % all.len()];
        self.zen_fusion.state.realm_theme = next;
        self.zen_fusion.state.save();
        self.status_banner = format!("🎨 万象意境主题已切换：{}", next.label());
    }

    fn cycle_ambient_scene(&mut self) {
        let all = audio::AmbientScene::all();
        let cur = all
            .iter()
            .position(|s| *s == self.zen_fusion.state.ambient_scene)
            .unwrap_or(0);
        let next = all[(cur + 1) % all.len()];
        self.zen_fusion.state.ambient_scene = next;
        self.zen_fusion.state.save();
        audio::set_ambient_scene(next, self.sound_enabled);
        self.status_banner = format!("🎵 山海声景已切换：{}", next.label());
    }

    fn execute_palette_action(&mut self, ctx: &egui::Context, action: PaletteAction) {
        match action {
            PaletteAction::GoHub => self.active_hall = Hall::Hub,
            PaletteAction::GoInspiration => {
                self.gameplay_tab = GameplaySubTab::Inspiration;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoMetaphysics => {
                self.gameplay_tab = GameplaySubTab::Metaphysics;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoZenFusion => {
                self.gameplay_tab = GameplaySubTab::ZenFusion;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoCosmos => {
                self.gameplay_tab = GameplaySubTab::Cosmos;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoAlchemy => {
                self.gameplay_tab = GameplaySubTab::Alchemy;
                self.active_hall = Hall::Gameplay;
            }
            PaletteAction::GoCreatorStudio => {
                self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoMarket => {
                self.market.active_tab = crate::market::MarketTab::DownMountainMarket;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoVault => {
                self.market.active_tab = crate::market::MarketTab::ScriptureVault;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoAdventure => {
                self.market.active_tab = crate::market::MarketTab::AdventureHub;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoFellowship => {
                self.market.active_tab = crate::market::MarketTab::FellowshipHall;
                self.active_hall = Hall::Market;
            }
            PaletteAction::GoPet => self.active_hall = Hall::Pet,
            PaletteAction::GoMentor => self.active_hall = Hall::Mentor,
            PaletteAction::GoSettings => self.active_hall = Hall::Settings,
            PaletteAction::ExportShopHome => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_shop_home_html(&base) {
                    #[cfg(target_os = "windows")]
                    {
                        let _ = std::process::Command::new("cmd")
                            .args(["/C", "start", "", &path.display().to_string()])
                            .spawn();
                    }
                    self.status_banner = format!("🏮 个人小店主页已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportJoyReport => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_joy_report_html(
                    &base,
                    self.inspiration.state.sparks.len(),
                    self.inspiration.state.fused_ideas.len(),
                    self.inspiration.state.serendipity_stamps,
                ) {
                    #[cfg(target_os = "windows")]
                    {
                        let _ = std::process::Command::new("cmd")
                            .args(["/C", "start", "", &path.display().to_string()])
                            .spawn();
                    }
                    self.status_banner = format!("🎉 快乐与生财喜报卡已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportUniversePortal => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                let unlocked = nodes.iter().filter(|n| n.unlocked).count();
                if let Ok(path) = cosmos::export_universe_portal_html(
                    &self.market.creator.state,
                    term,
                    unlocked,
                    nodes.len(),
                    &base,
                ) {
                    #[cfg(target_os = "windows")]
                    {
                        let _ = std::process::Command::new("cmd")
                            .args(["/C", "start", "", &path.display().to_string()])
                            .spawn();
                    }
                    self.status_banner = format!("🌌 万道个人门户全站已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::PublishFullUniverse => {
                self.run_publish_full_universe();
            }
            PaletteAction::ExportTestimonialWall => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_testimonial_wall_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("🌟 真实买家回音墙已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportVaultIndex => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.state.export_vault_index_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("📚 藏经阁公开数字书架已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportServicesCard => {
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok(path) = self.market.creator.state.export_services_card_html(&base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("🤝 创作者合作价目单已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportSkillTree => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                if let Ok(path) = cosmos::export_skill_tree_html(
                    &self.market.creator.state,
                    &nodes,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("🌳 万道现实技能树图鉴已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportAboutPage => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let nodes = cosmos::evaluate_skill_tree(
                    &self.inspiration.state,
                    &self.market.creator.state,
                    &self.gameplay.fun,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                );
                if let Ok(path) = cosmos::export_about_page_html(
                    &self.market.creator.state,
                    &self.inspiration.state,
                    &self.market.adventure.state,
                    &self.market.fellowship.state,
                    &self.zen_fusion.state,
                    &nodes,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("🪪 创作者自述与近况页已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportSectCard => {
                let base = crate::creator::CreatorState::storage_dir();
                let term = cosmos::current_solar_term();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                if let Ok(path) = cosmos::export_sect_card_html(
                    snap_ref,
                    &self.market.creator.state,
                    term,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("🏯 宗门公开招生页已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportOracleCard => {
                let base = crate::creator::CreatorState::storage_dir();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                if let Ok(path) = crate::metaphysics::export_oracle_card_html(&reading, &base) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("☯ 万象玄学灵感签卡已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportOracleJournal => {
                let base = crate::creator::CreatorState::storage_dir();
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                if let Ok(path) = crate::metaphysics::export_oracle_journal_html(
                    &self.meta_profile,
                    &reading,
                    &base,
                ) {
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner = format!("📓 玄学历谱手账已生成：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::PlayLackingAmbient => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let scene =
                    crate::metaphysics::recommended_ambient(reading.five_elements.lacking);
                self.zen_fusion.state.ambient_scene = scene;
                self.zen_fusion.state.save();
                audio::set_ambient_scene(scene, self.sound_enabled);
                self.status_banner = format!(
                    "🎵 已按五行补{}切换调候声景：{}",
                    reading.five_elements.lacking.name(),
                    scene.label()
                );
                self.gameplay.trigger_celebration();
            }
            PaletteAction::RollDestinedSpark => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let _ = self.inspiration.state.next_serendipity();
                let destined = crate::metaphysics::deduce_destined_serendipity(
                    &reading,
                    &self.inspiration.state,
                    &self.market.state,
                    self.inspiration.state.current_serendipity_idx,
                );
                let _ = self.inspiration.state.add_spark(
                    &format!("{} — {}", destined.title, destined.prompt),
                    "命盘奇遇",
                );
                self.status_banner = format!("☯ 已撞出并收入灵光匣：{}", destined.title);
                self.gameplay.trigger_celebration();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            PaletteAction::ExportSparkDigest => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok((path, md)) = crate::metaphysics::export_wuxing_spark_digest_md(
                    &self.inspiration.state,
                    &reading,
                    &base,
                ) {
                    ctx.copy_text(md);
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner =
                        format!("📰 五行灵感微刊已合成并复制 Markdown：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::ExportMonthlyHighlight => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let base = crate::creator::CreatorState::storage_dir();
                if let Ok((path, md)) = crate::metaphysics::export_monthly_highlight_md(
                    &self.meta_profile,
                    &reading,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.zen_fusion.state,
                    &base,
                ) {
                    ctx.copy_text(md);
                    cosmos::open_path_in_os(&path.display().to_string());
                    self.status_banner =
                        format!("📅 月度高光一页纸已生成并复制 Markdown：{}", path.display());
                    self.gameplay.trigger_celebration();
                    audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                }
            }
            PaletteAction::CopyOraclePaletteCss => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let pal = crate::metaphysics::deduce_oracle_color_palette(&reading);
                ctx.copy_text(pal.css_vars);
                self.status_banner = format!("🎨 已复制今日东方色卡「{}」CSS 变量！", pal.theme_name);
                audio::play_wuxing_chord(
                    reading.five_elements.lacking.index(),
                    self.sound_enabled,
                );
            }
            PaletteAction::CopyOracleEmbed => {
                let snap_fallback = ImmortalSnapshot::default();
                let snap_ref = self.snapshot.as_ref().unwrap_or(&snap_fallback);
                let reading = crate::metaphysics::deduce_personal_reading(
                    snap_ref,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let snippet = crate::metaphysics::build_oracle_embed_snippet(&reading);
                ctx.copy_text(snippet);
                self.status_banner =
                    "🔮 已复制「今日一签」博客/Notion 嵌入代码！".into();
                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
            }
            PaletteAction::BackupNow => {
                self.run_full_backup();
            }
            PaletteAction::ToggleMiniWidget => {
                if self.mini_widget_mode {
                    self.exit_mini_widget(ctx);
                } else {
                    self.enter_mini_widget(ctx);
                }
            }
            PaletteAction::CycleAmbient => self.cycle_ambient_scene(),
            PaletteAction::CycleTheme => self.cycle_realm_theme(),
            PaletteAction::RestDay => {
                if let Some(pid) = self.current_profile_id() {
                    self.trigger_post(
                        "记录休养一日",
                        "/api/v1/immortal/events/record",
                        json!({
                            "profile_id": pid,
                            "event_type": "user_rest_or_decline",
                            "dimension": "xinjing",
                            "reason": "通过神念令主动休养调息，无负罪感"
                        }),
                        true,
                    );
                }
            }
        }
    }

    fn enter_mini_widget(&mut self, ctx: &egui::Context) {
        self.mini_widget_mode = true;
        ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(Vec2::new(340.0, 460.0)));
        ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(
            egui::WindowLevel::AlwaysOnTop,
        ));
        audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
    }

    fn exit_mini_widget(&mut self, ctx: &egui::Context) {
        self.mini_widget_mode = false;
        ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(
            egui::WindowLevel::Normal,
        ));
        ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(Vec2::new(1360.0, 860.0)));
        audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
    }

    fn render_mini_widget(&mut self, ctx: &egui::Context) {
        egui::CentralPanel::default()
            .frame(
                egui::Frame::none()
                    .fill(theme::BG_DEEP)
                    .inner_margin(egui::Margin::same(12.0_f32)),
            )
            .show(ctx, |ui| {
                let snap = self.snapshot.clone().unwrap_or_default();
                let species = pet::PetState::derive_species(&snap);
                let stage = self.pet.state.evolution_stage(&snap);
                let stones = self
                    .market
                    .state
                    .available_stones(&snap, self.gameplay.fun.meditation_sessions_completed);

                ui.horizontal(|ui| {
                    ui.label(theme::kai_text("万道伴修挂件", 17.0, GOLD_BRIGHT));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if theme::gold_button(ui, "展开完整九殿").clicked() {
                            self.exit_mini_widget(ctx);
                        }
                        let amb_short = self.zen_fusion.state.ambient_scene.short_label();
                        if ui.small_button(amb_short).clicked() {
                            self.cycle_ambient_scene();
                        }
                    });
                });
                ui.add_space(6.0);

                ui.vertical_centered(|ui| {
                    pet::draw_pet_canvas(
                        ui,
                        species,
                        stage,
                        &self.pet.state.pet_name,
                        self.reduce_motion,
                    );
                });
                ui.add_space(6.0);

                ui.horizontal_wrapped(|ui| {
                    if let Some(ref g) = snap.growth_summary {
                        theme::pill(
                            ui,
                            &format!("Lv.{} {}", g.realm.level, g.realm.name),
                            GOLD_SOFT,
                            GOLD,
                        );
                    }
                    theme::pill(ui, &format!("💎 {} 灵石", stones), AZURE_SOFT, AZURE);
                });

                ui.add_space(6.0);
                let mini_reading = crate::metaphysics::deduce_personal_reading(
                    &snap,
                    &self.inspiration.state,
                    &self.market.state,
                    &self.gameplay.fun,
                    &self.zen_fusion.state,
                    &self.meta_profile,
                );
                let mini_pal = crate::metaphysics::deduce_oracle_color_palette(&mini_reading);
                let [pr, pg, pb] = mini_pal.colors[0].2;
                let mini_accent = egui::Color32::from_rgb(pr, pg, pb);
                theme::xianxia_card(ui, mini_accent, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "☯ {} · {}",
                                mini_reading.ganzhi.shichen_name.split(' ').next().unwrap_or("此时"),
                                mini_reading.iching.name.split('·').next().unwrap_or(mini_reading.iching.name).trim()
                            ))
                            .size(12.5)
                            .color(GOLD_BRIGHT)
                            .strong(),
                        );
                        theme::pill(
                            ui,
                            mini_reading.qimen.gate_name.split('·').next().unwrap_or(mini_reading.qimen.gate_name).trim(),
                            AZURE_SOFT,
                            AZURE,
                        );
                    });
                    ui.label(
                        RichText::new(mini_reading.iching.creative_angle)
                            .size(11.0)
                            .color(TEXT_PARCHMENT),
                    );
                    let mini_pet_nudge = crate::metaphysics::deduce_pet_oracle_nudge(
                        species,
                        &self.pet.state.pet_name,
                        &mini_reading,
                    );
                    ui.label(
                        RichText::new(format!("🐾 {}", mini_pet_nudge.whisper))
                            .size(10.5)
                            .color(JADE),
                    );
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("⚡ 收灵感").clicked() {
                            let _ = self.inspiration.state.add_spark(
                                &format!(
                                    "{} — {}",
                                    mini_reading.deduced_inspiration_title,
                                    mini_reading.iching.creative_angle
                                ),
                                "迷你挂件灵感",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        if ui.small_button("🎵 补缺声景").clicked() {
                            let scene = crate::metaphysics::recommended_ambient(
                                mini_reading.five_elements.lacking,
                            );
                            self.zen_fusion.state.ambient_scene = scene;
                            self.zen_fusion.state.save();
                            audio::set_ambient_scene(scene, self.sound_enabled);
                            self.gameplay.trigger_celebration();
                        }
                        if ui.small_button("🎶 五音").clicked() {
                            audio::play_wuxing_chord(
                                mini_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                        }
                        if ui.small_button("🥤 微补饮").clicked() {
                            let drink =
                                crate::metaphysics::deduce_three_min_wuxing_drink(&mini_reading);
                            self.gameplay.fun.record_pill(
                                drink.drink_name,
                                "三分钟微补饮",
                                &drink.mood_tip,
                            );
                            let _ = self.inspiration.state.add_spark(
                                &format!("【今日微补饮·{}】{}", drink.drink_name, drink.prep_line),
                                "迷你挂件治愈",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_wuxing_chord(
                                mini_reading.five_elements.lacking.index(),
                                self.sound_enabled,
                            );
                        }
                        if ui.small_button("🎲 撞灵光").clicked() {
                            let _ = self.inspiration.state.next_serendipity();
                            let hit = crate::metaphysics::deduce_destined_serendipity(
                                &mini_reading,
                                &self.inspiration.state,
                                &self.market.state,
                                self.inspiration.state.current_serendipity_idx,
                            );
                            let _ = self.inspiration.state.add_spark(
                                &format!("{} — {}", hit.title, hit.prompt),
                                "迷你挂件奇遇",
                            );
                            self.gameplay.trigger_celebration();
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                        if ui.small_button("☯ 万象盘").clicked() {
                            self.gameplay_tab = GameplaySubTab::Metaphysics;
                            self.active_hall = Hall::Gameplay;
                            self.exit_mini_widget(ctx);
                        }
                    });
                });

                ui.add_space(6.0);
                theme::xianxia_card(ui, JADE, |ui| {
                    let rem = (self.gameplay.med_target_secs - self.gameplay.med_elapsed_secs)
                        .max(0.0) as u64;
                    ui.horizontal(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "🧘 聚灵打坐 {:02}:{:02}",
                                rem / 60,
                                rem % 60
                            ))
                            .size(14.0)
                            .color(JADE)
                            .strong(),
                        );
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if self.gameplay.med_running {
                                if ui.small_button("暂停").clicked() {
                                    self.gameplay.med_running = false;
                                    self.gameplay.med_last_frame_time = None;
                                }
                            } else if theme::jade_button(ui, "起修").clicked() {
                                self.gameplay.med_running = true;
                                self.gameplay.med_last_frame_time = None;
                                audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
                            }
                            if ui.small_button("重置").clicked() {
                                self.gameplay.med_running = false;
                                self.gameplay.med_elapsed_secs = 0.0;
                                self.gameplay.med_last_frame_time = None;
                            }
                        });
                    });
                });

                ui.add_space(4.0);
                // Daily Solar Term & Micro-Monetization Fortune Spark in Floating Spirit Orb
                let mini_term = cosmos::current_solar_term();
                let daily_prompt = cosmos::daily_spark_prompt(self.inspiration.state.twist_seed as usize);
                theme::xianxia_card(ui, GOLD, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(ui, &format!("🌿 {}", mini_term.name), GOLD_SOFT, GOLD_BRIGHT);
                        if ui.small_button("🎲 换一签").clicked() {
                            self.inspiration.state.twist_seed =
                                self.inspiration.state.twist_seed.wrapping_add(1);
                            self.inspiration.state.save();
                            audio::play_sfx(SfxKind::WoodenFish, self.sound_enabled);
                        }
                        if ui.small_button("⚡ 收灵签").clicked() {
                            if self
                                .inspiration
                                .state
                                .add_spark(daily_prompt, "挂件顺风灵签")
                                .is_ok()
                            {
                                self.pet.state.mood_line =
                                    "已帮主子收好今日顺风生财灵签！".into();
                                audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                            }
                        }
                    });
                    ui.add_space(3.0);
                    ui.label(RichText::new(daily_prompt).size(11.0).color(TEXT_MAIN));
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("🛠 直达造物坊").clicked() {
                            self.exit_mini_widget(ctx);
                            self.market.active_tab = crate::market::MarketTab::CreatorStudio;
                            self.active_hall = Hall::Market;
                        }
                        if ui.small_button("📜 直达天机周报").clicked() {
                            self.exit_mini_widget(ctx);
                            self.gameplay_tab = GameplaySubTab::Cosmos;
                            self.active_hall = Hall::Gameplay;
                        }
                        if ui.small_button("🧠 问灵宠AI").clicked() {
                            self.exit_mini_widget(ctx);
                            self.active_hall = Hall::Mentor;
                            if let Some(pid) = self.current_profile_id() {
                                let prompt = format!(
                                    "请以温暖可爱的伴生灵宠「{}」的口吻，结合当前【{}】节气与今天这条顺风灵签「{}」，给我一句鼓励和 1 个 10 分钟内就能轻松动手的小行动建议！",
                                    self.pet.state.pet_name, mini_term.name, daily_prompt
                                );
                                self.trigger_post(
                                    "灵宠挂件 · 本地AI暖心灵感",
                                    "/api/v1/immortal/mentor/ask",
                                    json!({
                                        "profile_id": pid,
                                        "question": prompt
                                    }),
                                    false,
                                );
                            }
                        }
                    });
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.inspiration.spark_input)
                            .desired_width(220.0)
                            .hint_text("⚡ 3秒记一闪灵光..."),
                    );
                    if ui.small_button("收入匣").clicked()
                        && !self.inspiration.spark_input.trim().is_empty()
                    {
                        let txt = self.inspiration.spark_input.clone();
                        if self.inspiration.state.add_spark(&txt, "挂件灵光").is_ok() {
                            self.inspiration.spark_input.clear();
                            self.pet.state.mood_line = format!("帮主子把「{}」收进灵光匣啦！", txt.chars().take(18).collect::<String>());
                            audio::play_sfx(SfxKind::JadeChime, self.sound_enabled);
                        }
                    }
                });
                ui.add_space(4.0);
                ui.label(
                    RichText::new(format!(
                        "💭 {}：{}",
                        self.pet.state.pet_name, self.pet.state.mood_line
                    ))
                    .size(11.0)
                    .color(TEXT_PARCHMENT),
                );
            });
    }
}

impl eframe::App for ImmortalApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll_worker();
        let (now_time, dt) = ctx.input(|i| (i.time, i.stable_dt.min(0.1)));
        self.gameplay.tick(now_time, dt);
        if self.busy || self.gameplay.med_running || self.gameplay.alchemy_brewing_secs > 0.0 || self.gameplay.celebration_secs > 0.0 {
            ctx.request_repaint_after(std::time::Duration::from_millis(33));
        } else if !self.reduce_motion {
            ctx.request_repaint_after(std::time::Duration::from_millis(50));
        }

        // Global keyboard shortcuts: F5 refresh, Ctrl+1..9 switch halls
        if ctx.input(|i| i.key_pressed(egui::Key::F5)) {
            self.trigger_refresh();
        }
        ctx.input(|i| {
            if i.modifiers.ctrl {
                if i.key_pressed(egui::Key::K) {
                    self.palette.open = !self.palette.open;
                    self.palette.selected_idx = 0;
                }
                if i.key_pressed(egui::Key::Num1) { self.active_hall = Hall::Hub; }
                if i.key_pressed(egui::Key::Num2) { self.active_hall = Hall::Gameplay; }
                if i.key_pressed(egui::Key::Num3) { self.active_hall = Hall::Market; }
                if i.key_pressed(egui::Key::Num4) { self.active_hall = Hall::Pet; }
                if i.key_pressed(egui::Key::Num5) { self.active_hall = Hall::Mentor; }
                if i.key_pressed(egui::Key::Num6) { self.active_hall = Hall::Goals; }
                if i.key_pressed(egui::Key::Num7) { self.active_hall = Hall::Sects; }
                if i.key_pressed(egui::Key::Num8) { self.active_hall = Hall::Chronicle; }
                if i.key_pressed(egui::Key::Num9) { self.active_hall = Hall::Settings; }
            }
        });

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
                        Hall::Settings => self.render_settings(ui, snap_clone.as_ref()),
                        _ => match &snap_clone {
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
                                    let oracle_reading = crate::metaphysics::deduce_personal_reading(
                                        s,
                                        &self.inspiration.state,
                                        &self.market.state,
                                        &self.gameplay.fun,
                                        &self.zen_fusion.state,
                                        &self.meta_profile,
                                    );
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
                                        self.status_banner = "已将灵宠观象天机笺收入灵光匣！".to_string();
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
                                    if ui.button("重试连接").clicked() {
                                        self.trigger_refresh();
                                    }
                                });
                            }
                        },
                    }

                    if !self.last_action_output.is_empty() {
                        ui.add_space(12.0);
                        theme::xianxia_card(ui, BORDER_SUBTLE, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("最近一次操作回执").size(12.0).color(TEXT_MUTED));
                                if ui.small_button("清除").clicked() {
                                    self.last_action_output.clear();
                                }
                            });
                            ui.monospace(&self.last_action_output);
                        });
                    }
                });
            });

        if let Some(act) = zen_fusion::render_command_palette(ctx, &mut self.palette) {
            self.execute_palette_action(ctx, act);
        }
    }
}
