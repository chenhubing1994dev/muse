//! Hyper-Fusion Zen Atmosphere, Procedural Ambient Soundscapes, Offline Expeditions,
//! Spark Constellation Graph, and Zed-style Ctrl+K Command Palette.
//! Synthesizes best ideas from 30 open-source GitHub projects (Moodist, Ambio, Blanket,
//! serenIT, bamboo-old-house, pplmx/xian, vue-idle-xiuxian, A Dark Room, VPet, Memos,
//! SiYuan, Quartz, Excalidraw, Zed, egui, Moonglow Toolset, etc.) in pure 60FPS Rust.

use crate::audio::{self, AmbientScene};
use crate::creator::CreatorState;
use crate::inspiration::InspirationState;
use crate::market::MarketState;
use crate::theme::{
    self, AZURE, BG_CARD, BG_CARD_ALT, BORDER_SUBTLE, GOLD, GOLD_BRIGHT, GOLD_SOFT, JADE,
    JADE_SOFT, TEXT_MAIN, TEXT_MUTED, TEXT_PARCHMENT, VIOLET,
};
use eframe::egui::{self, Color32, Pos2, Rect, RichText, Rounding, Stroke, Vec2};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

pub struct ExpeditionRoute {
    pub id: &'static str,
    pub name: &'static str,
    pub duration_secs: u64,
    pub vibe: &'static str,
    pub postcard_prompt: &'static str,
}

pub const EXPEDITION_ROUTES: &[ExpeditionRoute] = &[
    ExpeditionRoute {
        id: "bamboo_mist",
        name: "🎋 青云竹海采风（10 分钟）",
        duration_secs: 600,
        vibe: "静心听雨 · 捕捉灵感微光",
        postcard_prompt: "【竹海归来明信片】试着把你最近最顺手的一件小技能，拆成 3 步写给三年前的自己——这本身就是一份能帮到同好的付费手札。",
    },
    ExpeditionRoute {
        id: "ancient_town_food",
        name: "🍜 古镇烟火寻味（20 分钟）",
        duration_secs: 1200,
        vibe: "人间美食 · 治愈食疗与探店灵感",
        postcard_prompt: "【古镇寻味明信片】记录一家你最爱的小馆或一道 10 分钟治愈热饮配方，配上真实感受发到历练攻略茶馆，顺手打包进造物坊！",
    },
    ExpeditionRoute {
        id: "starlight_vault",
        name: "🌌 星海藏经探秘（30 分钟）",
        duration_secs: 1800,
        vibe: "跨界连结 · 盘活旧笔记与工具变现",
        postcard_prompt: "【星海藏经明信片】挑两个藏经阁里的旧素材放进天机灵感炉碰撞一次，做一个极简 9.9 元轻量模板包上架个人小店吧！",
    },
];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActiveExpedition {
    pub route_id: String,
    pub route_name: String,
    pub started_at_epoch: u64,
    pub duration_secs: u64,
    pub postcard_prompt: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
pub enum RealmTheme {
    #[default]
    InkGold,
    BambooJade,
    SunsetCinnabar,
    StarryVoid,
}

impl RealmTheme {
    pub fn label(self) -> &'static str {
        match self {
            Self::InkGold => "🌑 玄墨鎏金",
            Self::BambooJade => "🎋 青翠竹海",
            Self::SunsetCinnabar => "🌅 丹霞落日",
            Self::StarryVoid => "🌌 星海太虚",
        }
    }

    pub fn short_label(self) -> &'static str {
        match self {
            Self::InkGold => "🌑 玄墨",
            Self::BambooJade => "🎋 竹海",
            Self::SunsetCinnabar => "🌅 丹霞",
            Self::StarryVoid => "🌌 太虚",
        }
    }

    pub fn all() -> [Self; 4] {
        [
            Self::InkGold,
            Self::BambooJade,
            Self::SunsetCinnabar,
            Self::StarryVoid,
        ]
    }
}

pub fn paint_realm_theme_overlay(ui: &egui::Ui, rect: Rect, theme: RealmTheme) {
    let painter = ui.painter().with_clip_rect(rect);
    match theme {
        RealmTheme::InkGold => {}
        RealmTheme::BambooJade => {
            painter.rect_filled(
                rect,
                Rounding::ZERO,
                Color32::from_rgba_unmultiplied(12, 48, 38, 42),
            );
            painter.circle_filled(
                Pos2::new(rect.right() - 80.0, rect.top() + 80.0),
                220.0,
                Color32::from_rgba_unmultiplied(56, 224, 198, 16),
            );
        }
        RealmTheme::SunsetCinnabar => {
            painter.rect_filled(
                rect,
                Rounding::ZERO,
                Color32::from_rgba_unmultiplied(58, 22, 18, 44),
            );
            painter.circle_filled(
                Pos2::new(rect.right() - 90.0, rect.top() + 70.0),
                240.0,
                Color32::from_rgba_unmultiplied(245, 148, 86, 18),
            );
        }
        RealmTheme::StarryVoid => {
            painter.rect_filled(
                rect,
                Rounding::ZERO,
                Color32::from_rgba_unmultiplied(26, 18, 56, 48),
            );
            painter.circle_filled(
                Pos2::new(rect.left() + 140.0, rect.top() + 90.0),
                240.0,
                Color32::from_rgba_unmultiplied(156, 118, 250, 18),
            );
        }
    }
}

pub struct RevenuePlan {
    pub net_per_sale: f64,
    pub sales_per_month: u32,
    pub sales_per_week: f64,
}

pub fn compute_revenue_plan(price_rmb: f64, monthly_target_rmb: f64, fee_pct: f64) -> RevenuePlan {
    let clean_price = price_rmb.max(1.0);
    let clean_fee = fee_pct.clamp(0.0, 50.0);
    let net = (clean_price * (1.0 - clean_fee / 100.0)).max(0.5);
    let monthly = (monthly_target_rmb.max(1.0) / net).ceil() as u32;
    let weekly = (monthly as f64) / 4.3;
    RevenuePlan {
        net_per_sale: net,
        sales_per_month: monthly.max(1),
        sales_per_week: weekly,
    }
}

pub fn generate_hook_titles(topic: &str) -> [String; 3] {
    let t = if topic.trim().is_empty() {
        "轻量数字作品"
    } else {
        topic.trim()
    };
    [
        format!("把「{}」整理成开箱即用小包后，帮我省下了每周 3 小时！", t),
        format!("不卷不焦虑：我用 10 分钟做的「{}」，居然收到了同好的第一笔赞赏", t),
        format!("新手避坑实录｜关于「{}」，这 3 个小技巧早知道真的轻松太多", t),
    ]
}

pub const WARMUP_MICRO_STEPS: &[&str] = &[
    "☕ 先喝两口温水，只在灵光匣写下 3 个你脑海里飘过的关键词，写完就算赢！",
    "📸 拍下眼前让你觉得顺眼的一样小物件，给它起一个仙侠风的外号。",
    "📝 打开造物坊，只填一个作品标题和一句话卖点，剩下的明天再说。",
    "🎵 开启「竹林夜雨」听 30 秒，跟着呼吸灵球做 2 次深呼吸，放松肩膀。",
    "💌 给一位好久没聊的朋友发个表情包，顺手收获一点人间烟火气。",
];

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct ZenFusionState {
    pub ambient_scene: AmbientScene,
    pub realm_theme: RealmTheme,
    pub active_expedition: Option<ActiveExpedition>,
    pub completed_expeditions: u32,
    pub collected_postcards: Vec<String>,
    pub flow_sprints_completed: u32,
    pub total_flow_minutes: u32,
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

impl ZenFusionState {
    pub fn record_flow_sprint(&mut self, minutes: u32) {
        self.flow_sprints_completed += 1;
        self.total_flow_minutes += minutes.max(1);
        self.save();
    }

    pub fn storage_path() -> PathBuf {
        let dir = std::env::var("MUSE_IMMORTAL_DATA_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from(r"D:\muse-immortal-rust\test-data"));
        dir.join("immortal_zen_state.json")
    }

    pub fn load() -> Self {
        let p = Self::storage_path();
        std::fs::read_to_string(p)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default()
    }

    pub fn save(&self) {
        let p = Self::storage_path();
        if let Some(parent) = p.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        if let Ok(text) = serde_json::to_string_pretty(self) {
            let _ = std::fs::write(p, text);
        }
    }

    pub fn start_expedition(&mut self, route_idx: usize) -> ActiveExpedition {
        let r = &EXPEDITION_ROUTES[route_idx % EXPEDITION_ROUTES.len()];
        let exp = ActiveExpedition {
            route_id: r.id.to_string(),
            route_name: r.name.to_string(),
            started_at_epoch: now_epoch(),
            duration_secs: r.duration_secs,
            postcard_prompt: r.postcard_prompt.to_string(),
        };
        self.active_expedition = Some(exp.clone());
        self.save();
        exp
    }

    /// Claims the active expedition postcard (allows early joyful return with zero penalty).
    #[allow(dead_code)]
    pub fn claim_expedition(&mut self) -> Option<String> {
        let exp = self.active_expedition.take()?;
        self.completed_expeditions = self.completed_expeditions.saturating_add(1);
        self.collected_postcards
            .insert(0, exp.postcard_prompt.clone());
        self.collected_postcards.truncate(24);
        self.save();
        Some(exp.postcard_prompt)
    }

    /// 归来明信片自动盖上实时干支时辰、本卦吉门落款与藏经阁趣味彩蛋
    pub fn claim_expedition_with_oracle(
        &mut self,
        reading: &crate::metaphysics::MetaphysicsReading,
        vault_hint: Option<&str>,
    ) -> Option<String> {
        let exp = self.active_expedition.take()?;
        self.completed_expeditions = self.completed_expeditions.saturating_add(1);
        let shichen_short = reading
            .ganzhi
            .shichen_name
            .split(' ')
            .next()
            .unwrap_or("此时");
        let hex_short = reading
            .iching
            .name
            .split('·')
            .next()
            .unwrap_or(reading.iching.name)
            .trim();
        let gate_short = reading
            .qimen
            .gate_name
            .split('·')
            .next()
            .unwrap_or(reading.qimen.gate_name)
            .trim();
        let vault_note = vault_hint
            .filter(|v| !v.trim().is_empty())
            .map(|v| format!(" ｜ 藏经阁彩蛋：顺手把「{}」融进今日灵光！", v.trim()))
            .unwrap_or_default();
        let stamped = format!(
            "【{}·{}｜{}·{}】{}{}",
            reading.ganzhi.day_ganzhi,
            shichen_short,
            hex_short,
            gate_short,
            exp.postcard_prompt,
            vault_note
        );
        self.collected_postcards.insert(0, stamped.clone());
        self.collected_postcards.truncate(24);
        self.save();
        Some(stamped)
    }
}

pub struct ZenFusionRuntime {
    pub state: ZenFusionState,
    pub breath_active: bool,
    pub selected_node_label: String,
    pub toast: String,
    // Artifact Forge interactive state
    pub calc_price_rmb: f64,
    pub calc_monthly_target: f64,
    pub calc_fee_pct: f64,
    pub hook_topic_input: String,
    pub warmup_idx: usize,
    pub flow_goal_input: String,
    pub flow_target_mins: u32,
    pub flow_started_epoch: Option<u64>,
}

impl ZenFusionRuntime {
    pub fn new() -> Self {
        Self {
            state: ZenFusionState::load(),
            breath_active: true,
            selected_node_label: String::new(),
            toast: String::new(),
            calc_price_rmb: 19.9,
            calc_monthly_target: 1000.0,
            calc_fee_pct: 5.0,
            hook_topic_input: String::new(),
            warmup_idx: 0,
            flow_goal_input: String::new(),
            flow_target_mins: 20,
            flow_started_epoch: None,
        }
    }
}

/// Paints subtle, GPU-lightweight ambient particles synced to the active soundscape (Ambio + bamboo-old-house).
pub fn paint_ambient_particles(
    ui: &egui::Ui,
    rect: Rect,
    scene: AmbientScene,
    reduce_motion: bool,
) {
    if reduce_motion || scene == AmbientScene::Silent {
        return;
    }
    let t = ui.input(|i| i.time) as f32;
    let painter = ui.painter().with_clip_rect(rect);
    let count = 26usize;

    for i in 0..count {
        let fi = i as f32;
        let seed_x = ((fi * 73.13).sin() * 0.5 + 0.5).clamp(0.02, 0.98);
        let speed = 0.035 + (fi % 5.0) * 0.012;
        let phase = (t * speed + fi * 0.17) % 1.0;

        match scene {
            AmbientScene::BambooRain => {
                let x = rect.left() + seed_x * rect.width() - phase * 18.0;
                let y = rect.top() + phase * rect.height();
                let col = Color32::from_rgba_unmultiplied(110, 231, 183, 46);
                painter.line_segment(
                    [Pos2::new(x, y), Pos2::new(x - 4.0, y + 14.0)],
                    Stroke::new(1.1_f32, col),
                );
            }
            AmbientScene::MountainStream => {
                let x = rect.left() + ((seed_x + phase * 0.4) % 1.0) * rect.width();
                let y = rect.top()
                    + (((fi * 31.7).cos() * 0.5 + 0.5) * rect.height())
                    + (t * 1.4 + fi).sin() * 8.0;
                let col = Color32::from_rgba_unmultiplied(125, 211, 252, 52);
                painter.circle_filled(Pos2::new(x, y), 2.0 + (fi % 2.0), col);
            }
            AmbientScene::TempleDrone => {
                let x = rect.left() + seed_x * rect.width() + (t * 0.6 + fi).sin() * 14.0;
                let y = rect.bottom() - phase * rect.height();
                let alpha = (42.0 + 28.0 * (t * 1.8 + fi).sin().abs()) as u8;
                let col = Color32::from_rgba_unmultiplied(242, 207, 126, alpha);
                painter.circle_filled(Pos2::new(x, y), 2.2 + (fi % 2.5), col);
            }
            AmbientScene::NightBreeze => {
                let x = rect.left() + seed_x * rect.width() + (t * 0.9 + fi).cos() * 20.0;
                let y = rect.bottom() - phase * rect.height() * 0.85;
                let col = Color32::from_rgba_unmultiplied(248, 165, 108, 50);
                painter.circle_filled(Pos2::new(x, y), 1.8 + (fi % 2.0), col);
            }
            AmbientScene::Silent => {}
        }
    }
}

fn draw_breathing_orb(ui: &mut egui::Ui, active: bool, reduce_motion: bool) {
    let desired = Vec2::new(148.0, 148.0);
    let (rect, _) = ui.allocate_exact_size(desired, egui::Sense::hover());
    let painter = ui.painter_at(rect);
    let center = rect.center();
    let t = if active && !reduce_motion {
        (ui.input(|i| i.time) as f32) % 16.0
    } else {
        4.0
    };

    // 4-4-4-4 Box Breathing cycle (16s total)
    let (phase_label, scale, col) = if t < 4.0 {
        let k = t / 4.0;
        ("吸气 · 4秒", 0.55 + 0.40 * k, JADE)
    } else if t < 8.0 {
        ("屏息 · 4秒", 0.95, GOLD_BRIGHT)
    } else if t < 12.0 {
        let k = (t - 8.0) / 4.0;
        ("缓呼 · 4秒", 0.95 - 0.40 * k, AZURE)
    } else {
        ("静歇 · 4秒", 0.55, VIOLET)
    };

    let base_r = 56.0 * scale;
    painter.circle_filled(
        center,
        base_r + 12.0,
        Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 26),
    );
    painter.circle_filled(
        center,
        base_r,
        Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 56),
    );
    painter.circle_stroke(center, base_r, Stroke::new(1.8_f32, col));
    painter.text(
        center,
        egui::Align2::CENTER_CENTER,
        if active { phase_label } else { "已暂停" },
        egui::FontId::proportional(13.0),
        TEXT_MAIN,
    );
}

/// Interactive orbital constellation connecting Sparks ↔ Fused Ideas ↔ Creator Packs ↔ Vault (Memos + SiYuan + Quartz).
fn draw_constellation_canvas(
    ui: &mut egui::Ui,
    insp: &InspirationState,
    creator: &CreatorState,
    market: &MarketState,
    selected_label: &mut String,
) {
    let desired = Vec2::new(ui.available_width().max(320.0), 210.0);
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, Rounding::same(10.0), BG_CARD_ALT);
    painter.rect_stroke(rect, Rounding::same(10.0), Stroke::new(1.0_f32, BORDER_SUBTLE));

    let center = rect.center();
    // Central core node: 万道灵核
    painter.circle_filled(center, 20.0, GOLD_SOFT);
    painter.circle_stroke(center, 20.0, Stroke::new(1.6_f32, GOLD_BRIGHT));
    painter.text(
        center,
        egui::Align2::CENTER_CENTER,
        "灵核",
        egui::FontId::proportional(12.0),
        GOLD_BRIGHT,
    );

    let mut nodes: Vec<(Pos2, Color32, String, String)> = Vec::new();
    let rx = (rect.width() * 0.40).min(240.0);
    let ry = rect.height() * 0.36;

    for (i, s) in insp.sparks.iter().take(4).enumerate() {
        let ang = -2.6 + (i as f32) * 0.42;
        let pos = Pos2::new(center.x + ang.cos() * rx, center.y + ang.sin() * ry);
        nodes.push((
            pos,
            AZURE,
            format!("⚡ {}", s.text.chars().take(8).collect::<String>()),
            format!("灵光匣：{}", s.text),
        ));
    }
    for (i, f) in insp.fused_ideas.iter().take(3).enumerate() {
        let ang = -0.8 + (i as f32) * 0.55;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.85, center.y + ang.sin() * ry * 0.9);
        nodes.push((
            pos,
            VIOLET,
            format!("🔮 {}", f.title.chars().take(8).collect::<String>()),
            format!("灵感炉创意：{}", f.title),
        ));
    }
    for (i, p) in creator.packs.iter().take(3).enumerate() {
        let ang = 0.85 + (i as f32) * 0.52;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.9, center.y + ang.sin() * ry * 0.95);
        nodes.push((
            pos,
            GOLD_BRIGHT,
            format!("📦 {}", p.title.chars().take(8).collect::<String>()),
            format!("造物坊作品：{}（¥{:.1}）", p.title, p.price_rmb),
        ));
    }
    for (i, v) in market.vault.iter().take(3).enumerate() {
        let ang = 2.4 + (i as f32) * 0.38;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.82, center.y + ang.sin() * ry * 0.88);
        nodes.push((
            pos,
            JADE,
            format!("📚 {}", v.title.chars().take(8).collect::<String>()),
            format!("藏经阁典籍：{}", v.title),
        ));
    }

    if nodes.is_empty() {
        painter.text(
            Pos2::new(center.x, center.y + 52.0),
            egui::Align2::CENTER_CENTER,
            "记下第一条灵光或打包作品后，星图会自动连点成脉！",
            egui::FontId::proportional(11.5),
            TEXT_MUTED,
        );
        return;
    }

    // Draw subtle connecting threads to core & adjacent nodes
    for (idx, (pos, col, _, _)) in nodes.iter().enumerate() {
        painter.line_segment(
            [center, *pos],
            Stroke::new(
                1.0_f32,
                Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 80),
            ),
        );
        if idx + 1 < nodes.len() {
            let next_pos = nodes[idx + 1].0;
            painter.line_segment(
                [*pos, next_pos],
                Stroke::new(0.7_f32, Color32::from_rgba_unmultiplied(212, 175, 95, 45)),
            );
        }
    }

    let click_pos = if resp.clicked() {
        resp.interact_pointer_pos()
    } else {
        None
    };

    for (pos, col, short, full) in &nodes {
        painter.circle_filled(
            *pos,
            8.0,
            Color32::from_rgba_unmultiplied(col.r(), col.g(), col.b(), 65),
        );
        painter.circle_stroke(*pos, 8.0, Stroke::new(1.5_f32, *col));
        painter.text(
            Pos2::new(pos.x, pos.y + 15.0),
            egui::Align2::CENTER_TOP,
            short,
            egui::FontId::proportional(10.5),
            TEXT_MAIN,
        );
        if let Some(cp) = click_pos {
            if cp.distance(*pos) <= 18.0 {
                *selected_label = full.clone();
            }
        }
    }
}

pub fn render_zen_fusion_tab(
    ui: &mut egui::Ui,
    rt: &mut ZenFusionRuntime,
    insp: &mut InspirationState,
    creator: &CreatorState,
    market: &MarketState,
    reading: &crate::metaphysics::MetaphysicsReading,
    sound_enabled: bool,
    reduce_motion: bool,
) -> bool {
    let mut celebrate = false;

    if !rt.toast.is_empty() {
        theme::pill(ui, &rt.toast, JADE_SOFT, JADE);
        ui.add_space(6.0);
    }

    // Row 1: Procedural GuoFeng Soundscape Mixer + 4-4-4 Breathing Orb
    ui.columns(2, |cols| {
        theme::xianxia_card(&mut cols[0], JADE, |ui| {
            ui.label(
                RichText::new("🎋 山海声景台 · 纯 Rust 离线氛围音 + 呼吸灵球")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            ui.label(
                RichText::new(
                    "融合 Moodist / Blanket / Ambio 理念：点击即播纯程序化无损循环环境音，背景粒子同步流动。",
                )
                .size(11.5)
                .color(TEXT_MUTED),
            );
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    for scene in AmbientScene::all() {
                        let sel = rt.state.ambient_scene == scene;
                        if ui
                            .selectable_label(sel, RichText::new(scene.label()).size(13.0))
                            .clicked()
                        {
                            rt.state.ambient_scene = scene;
                            rt.state.save();
                            audio::set_ambient_scene(scene, sound_enabled);
                            rt.toast = format!("已切换山海声景：{}", scene.label());
                        }
                    }
                    ui.add_space(6.0);
                    ui.checkbox(&mut rt.breath_active, "开启 4-4-4-4 呼吸引导");
                });
                ui.add_space(16.0);
                ui.vertical_centered(|ui| {
                    draw_breathing_orb(ui, rt.breath_active, reduce_motion);
                });
            });
        });

        theme::xianxia_card(&mut cols[1], GOLD, |ui| {
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new("🗺 山海离线历练派遣 · 挂机采风带回灵感明信片")
                        .size(14.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    theme::pill(
                        ui,
                        &format!("累计归来 {} 次", rt.state.completed_expeditions),
                        GOLD_SOFT,
                        GOLD,
                    );
                });
            });
            ui.label(
                RichText::new(
                    "融合玄枢录 / 放置仙途 / VPet：按真实时钟离线计时，随时可提前召回，带回一份灵感明信片一键收入灵光匣。",
                )
                .size(11.5)
                .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            if let Some(exp) = rt.state.active_expedition.clone() {
                let elapsed = now_epoch().saturating_sub(exp.started_at_epoch);
                let rem = exp.duration_secs.saturating_sub(elapsed);
                let prog = (elapsed as f32 / exp.duration_secs.max(1) as f32).clamp(0.0, 1.0);
                egui::Frame::none()
                    .fill(BG_CARD_ALT)
                    .stroke(Stroke::new(1.2_f32, GOLD))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(10.0))
                    .show(ui, |ui| {
                        ui.label(
                            RichText::new(format!("正在历练：{}", exp.route_name))
                                .size(13.5)
                                .color(GOLD_BRIGHT)
                                .strong(),
                        );
                        ui.add(
                            egui::ProgressBar::new(prog).text(if rem == 0 {
                                "已圆满归来！点击拆开灵感明信片".to_string()
                            } else {
                                format!("剩余 {} 分 {} 秒（关闭软件也会继续计时）", rem / 60, rem % 60)
                            }),
                        );
                        ui.add_space(6.0);
                        let btn_lbl = if rem == 0 {
                            "🎁 拆开明信片并收入灵光匣"
                        } else {
                            "✨ 提前采风归来（零惩罚）"
                        };
                        if theme::gold_button(ui, btn_lbl).clicked() {
                            let vault_hint = if market.vault.is_empty() {
                                None
                            } else {
                                Some(
                                    market.vault
                                        [reading.ganzhi.shichen_index % market.vault.len()]
                                        .title
                                        .as_str(),
                                )
                            };
                            if let Some(card) =
                                rt.state.claim_expedition_with_oracle(reading, vault_hint)
                            {
                                let _ = insp.add_spark(&card, "山海历练明信片");
                                rt.toast =
                                    "历练归来！已盖上时辰玄学落款的灵感明信片已自动收入「⚡ 灵光匣」！"
                                        .into();
                                celebrate = true;
                            }
                        }
                    });
            } else {
                for (idx, r) in EXPEDITION_ROUTES.iter().enumerate() {
                    ui.horizontal(|ui| {
                        if ui.button(r.name).clicked() {
                            let started = rt.state.start_expedition(idx);
                            rt.toast = format!("已派遣出发：{}", started.route_name);
                        }
                        ui.label(RichText::new(r.vibe).size(11.5).color(TEXT_PARCHMENT));
                    });
                }
            }
            if let Some(latest) = rt.state.collected_postcards.first().cloned() {
                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("📮 最近明信片：{}", latest))
                            .size(11.5)
                            .color(JADE),
                    );
                    if ui.small_button("📋 复制明信片分享文案").clicked() {
                        let copy = crate::metaphysics::format_postcard_share_copy(&latest, reading);
                        ui.ctx().copy_text(copy);
                        rt.toast = "📮 已复制明信片朋友圈/即刻分享文案！".into();
                        celebrate = true;
                    }
                });
            }
        });
    });

    ui.add_space(10.0);

    // Row 2: Spark ↔ Idea ↔ Product ↔ Vault Constellation Graph
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.horizontal(|ui| {
            ui.label(
                RichText::new("🌌 灵光脉络星图 · 灵感 → 创意 → 作品 → 藏经阁全景图谱")
                    .size(14.5)
                    .color(AZURE)
                    .strong(),
            );
            ui.label(
                RichText::new("（点击星图任意节点查看详情）")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
        });
        ui.add_space(6.0);
        draw_constellation_canvas(ui, insp, creator, market, &mut rt.selected_node_label);
        if !rt.selected_node_label.is_empty() {
            ui.add_space(6.0);
            theme::pill(ui, &rt.selected_node_label, GOLD_SOFT, GOLD_BRIGHT);
        }
    });

    ui.add_space(10.0);

    // Row 3: Artifact Forge (本命法宝阁 — 4 real-utility creator & joy artifacts)
    ui.columns(2, |cols| {
        theme::xianxia_card(&mut cols[0], GOLD, |ui| {
            ui.label(
                RichText::new("🧭 本命法宝 · 聚宝罗盘（定价与月收拆解器）")
                    .size(14.5)
                    .color(GOLD_BRIGHT)
                    .strong(),
            );
            ui.label(
                RichText::new("把赚钱目标拆解成轻松可及的小数字：看看每周帮到几位同好就能达成目标。")
                    .size(11.5)
                    .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                ui.label("作品单价 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.calc_price_rmb)
                        .speed(1.0)
                        .range(1.0..=1999.0)
                        .fixed_decimals(1),
                );
                ui.label("月度目标 ¥：");
                ui.add(
                    egui::DragValue::new(&mut rt.calc_monthly_target)
                        .speed(50.0)
                        .range(50.0..=50000.0)
                        .fixed_decimals(0),
                );
                ui.label("平台费率 %：");
                ui.add(
                    egui::DragValue::new(&mut rt.calc_fee_pct)
                        .speed(0.5)
                        .range(0.0..=30.0)
                        .fixed_decimals(1),
                );
            });
            ui.add_space(6.0);
            let plan = compute_revenue_plan(
                rt.calc_price_rmb,
                rt.calc_monthly_target,
                rt.calc_fee_pct,
            );
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, GOLD))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::same(10.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        theme::pill(
                            ui,
                            &format!("净到手 ¥{:.2}/单", plan.net_per_sale),
                            JADE_SOFT,
                            JADE,
                        );
                        theme::pill(
                            ui,
                            &format!("每月仅需 {} 单", plan.sales_per_month),
                            GOLD_SOFT,
                            GOLD_BRIGHT,
                        );
                        theme::pill(
                            ui,
                            &format!("每周约 {:.1} 位同好", plan.sales_per_week),
                            GOLD_SOFT,
                            AZURE,
                        );
                    });
                    ui.add_space(4.0);
                    ui.label(
                        RichText::new(format!(
                            "☀ 拆解后是不是轻松多了？每周真诚帮到 {:.1} 位同好解决一个小痛点，就能稳稳实现 ¥{:.0}/月！",
                            plan.sales_per_week, rt.calc_monthly_target
                        ))
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                    );
                });
            ui.add_space(8.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("🎨 万象换肤印：").size(12.0).color(GOLD));
                for th in RealmTheme::all() {
                    let sel = rt.state.realm_theme == th;
                    if ui.selectable_label(sel, th.label()).clicked() {
                        rt.state.realm_theme = th;
                        rt.state.save();
                        rt.toast = format!("已切换万象意境主题：{}", th.label());
                    }
                }
            });
        });

        theme::xianxia_card(&mut cols[1], VIOLET, |ui| {
            ui.label(
                RichText::new("🪄 本命法宝 · 乾坤锦囊（爆款非油腻标题 + 2分钟无痛微步）")
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut rt.hook_topic_input)
                        .hint_text("输入你的作品或灵光主题（如：养生甜水 / 效率脚本）")
                        .desired_width(f32::INFINITY),
                );
                if !insp.sparks.is_empty() && ui.small_button("⚡ 取首条灵光").clicked() {
                    rt.hook_topic_input = insp.sparks[0].text.clone();
                }
            });
            ui.add_space(4.0);
            let titles = generate_hook_titles(&rt.hook_topic_input);
            for (idx, t) in titles.iter().enumerate() {
                ui.horizontal(|ui| {
                    if ui.small_button("📋 复制").clicked() {
                        ui.ctx().copy_text(t.clone());
                        rt.toast = format!("已复制第 {} 条推荐标题到剪贴板！", idx + 1);
                    }
                    ui.label(RichText::new(t).size(11.5).color(TEXT_MAIN));
                });
            }
            ui.add_space(8.0);
            let step = WARMUP_MICRO_STEPS[rt.warmup_idx % WARMUP_MICRO_STEPS.len()];
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .stroke(Stroke::new(1.0_f32, JADE))
                .rounding(Rounding::same(8.0))
                .inner_margin(egui::Margin::same(8.0))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("🍵 清心茶盏 · 2分钟无痛微步").size(12.0).color(JADE).strong());
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui.small_button("🎲 换一个").clicked() {
                                rt.warmup_idx = (rt.warmup_idx + 1) % WARMUP_MICRO_STEPS.len();
                            }
                        });
                    });
                    ui.label(RichText::new(step).size(11.5).color(TEXT_PARCHMENT));
                });
        });
    });

    ui.add_space(10.0);

    // Row 4: Zero-Pressure Flow Creation Sprint (心流创作冲刺)
    theme::xianxia_card(ui, JADE, |ui| {
        ui.horizontal_wrapped(|ui| {
            ui.label(
                RichText::new("🔥 零压力心流创作冲刺（无惩罚 · 随时收官 · 战果直入灵光匣）")
                    .size(14.5)
                    .color(JADE)
                    .strong(),
            );
            theme::pill(
                ui,
                &format!(
                    "已完成 {} 次心流 · 累计 {} 分钟",
                    rt.state.flow_sprints_completed, rt.state.total_flow_minutes
                ),
                JADE_SOFT,
                JADE,
            );
        });
        ui.add_space(6.0);
        let ritual = crate::metaphysics::deduce_breath_ritual(reading, rt.flow_target_mins);
        egui::Frame::none()
            .fill(BG_CARD_ALT)
            .rounding(Rounding::same(8.0))
            .stroke(Stroke::new(1.0_f32, BORDER_SUBTLE))
            .inner_margin(egui::Margin::symmetric(10.0, 7.0))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new("🌬️ 今日五行调息开场")
                            .size(12.0)
                            .color(GOLD_BRIGHT)
                            .strong(),
                    );
                    if ui
                        .small_button(format!("🎶 吐纳定心（{} + 环境音）", ritual.note_label))
                        .clicked()
                    {
                        rt.breath_active = true;
                        rt.state.ambient_scene = ritual.ambient_scene;
                        rt.state.save();
                        audio::set_ambient_scene(ritual.ambient_scene, sound_enabled);
                        audio::play_wuxing_chord(ritual.element_idx, sound_enabled);
                        rt.toast = format!(
                            "🌬️ 已奏响{}并切至「{}」，跟着呼吸引导放松 3 轮再动笔！",
                            ritual.note_label,
                            ritual.ambient_scene.label()
                        );
                    }
                });
                ui.label(
                    RichText::new(&ritual.breath_cue)
                        .size(11.5)
                        .color(TEXT_PARCHMENT),
                );
            });
        ui.add_space(6.0);
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("本次轻目标：").size(12.0).color(TEXT_MUTED));
            ui.add(
                egui::TextEdit::singleline(&mut rt.flow_goal_input)
                    .hint_text("如：写完 1 篇探店攻略 / 打磨作品包卖点（可留空）")
                    .desired_width(280.0),
            );
            for mins in [10u32, 20, 35] {
                if ui
                    .selectable_label(rt.flow_target_mins == mins, format!("{} 分钟", mins))
                    .clicked()
                    && rt.flow_started_epoch.is_none()
                {
                    rt.flow_target_mins = mins;
                }
            }
        });
        ui.add_space(6.0);
        if let Some(started) = rt.flow_started_epoch {
            let elapsed_secs = now_epoch().saturating_sub(started);
            let target_secs = (rt.flow_target_mins as u64).max(1) * 60;
            let rem_secs = target_secs.saturating_sub(elapsed_secs);
            let frac = (elapsed_secs as f32 / target_secs as f32).clamp(0.0, 1.0);
            ui.horizontal_wrapped(|ui| {
                ui.add(
                    egui::ProgressBar::new(frac)
                        .desired_width(240.0)
                        .fill(JADE)
                        .text(if rem_secs == 0 {
                            "✨ 心流已圆满！".to_string()
                        } else {
                            format!("剩余 {:02}:{:02}", rem_secs / 60, rem_secs % 60)
                        }),
                );
                if theme::gold_button(ui, "✨ 收官并把战果收入灵光匣").clicked() {
                    let mins_done = ((elapsed_secs + 59) / 60).max(1) as u32;
                    rt.state.record_flow_sprint(mins_done);
                    let goal_txt = if rt.flow_goal_input.trim().is_empty() {
                        format!("完成一次 {} 分钟心流创作冲刺", mins_done)
                    } else {
                        format!(
                            "【心流战果 · {}分钟】{}",
                            mins_done,
                            rt.flow_goal_input.trim()
                        )
                    };
                    let _ = insp.add_spark(&goal_txt, "心流战果");
                    rt.flow_started_epoch = None;
                    rt.flow_goal_input.clear();
                    rt.toast = format!("太棒了！已记录 {} 分钟心流并存入灵光匣！", mins_done);
                    celebrate = true;
                }
                if ui.small_button("🌿 轻放退出（无惩罚）").clicked() {
                    rt.flow_started_epoch = None;
                    rt.toast = "已轻松暂停心流冲刺，想写的时候随时再来！".into();
                }
            });
        } else if theme::jade_button(ui, "🔥 开启心流冲刺").clicked() {
            rt.flow_started_epoch = Some(now_epoch());
            rt.toast = format!(
                "已开启 {} 分钟零压力心流冲刺，配上竹雨或松风声景更丝滑！",
                rt.flow_target_mins
            );
            celebrate = true;
        }
        if rt.state.flow_sprints_completed > 0 {
            ui.add_space(6.0);
            egui::Frame::none()
                .fill(BG_CARD_ALT)
                .rounding(Rounding::same(8.0))
                .stroke(Stroke::new(1.0_f32, GOLD))
                .inner_margin(egui::Margin::symmetric(10.0, 6.0))
                .show(ui, |ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(&ritual.closing_stamp)
                                .size(11.5)
                                .color(TEXT_PARCHMENT),
                        );
                        if ui.small_button("✨ 存入收功火花").clicked() {
                            if insp.add_spark(&ritual.spark_draft, "收功灵感签").is_ok() {
                                rt.toast = "🎴 已把收功灵感签收入灵光匣！".into();
                                celebrate = true;
                            }
                        }
                    });
                });
        }
    });

    celebrate
}

/// Zed-style Global Ctrl+K Command Palette (speed of thought navigation & instant actions).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PaletteAction {
    GoHub,
    GoInspiration,
    GoMetaphysics,
    GoZenFusion,
    GoCosmos,
    GoAlchemy,
    GoCreatorStudio,
    GoMarket,
    GoVault,
    GoAdventure,
    GoFellowship,
    GoPet,
    GoMentor,
    GoSettings,
    ExportShopHome,
    ExportJoyReport,
    ExportUniversePortal,
    ExportTestimonialWall,
    ExportVaultIndex,
    ExportServicesCard,
    ExportSkillTree,
    ExportAboutPage,
    ExportSectCard,
    ExportOracleCard,
    ExportOracleJournal,
    PlayLackingAmbient,
    RollDestinedSpark,
    ExportSparkDigest,
    ExportMonthlyHighlight,
    CopyOraclePaletteCss,
    CopyOracleEmbed,
    PublishFullUniverse,
    BackupNow,
    ToggleMiniWidget,
    CycleAmbient,
    CycleTheme,
    RestDay,
}

pub struct PaletteItem {
    pub title: &'static str,
    pub keywords: &'static str,
    pub hint: &'static str,
    pub action: PaletteAction,
}

pub const PALETTE_ITEMS: &[PaletteItem] = &[
    PaletteItem { title: "⚡ 天机灵感炉 · 3秒记灵光与生财碰撞", keywords: "linggan spark idea 灵感 生财", hint: "Ctrl+2", action: PaletteAction::GoInspiration },
    PaletteItem { title: "☯ 万象玄学推演盘 · 五行/周易/奇门/紫微/塔罗合参", keywords: "metaphysics iching qimen ziwei tarot wuxing 玄学 推演 易经 奇门 紫微 塔罗 五行 卦象", hint: "Ctrl+2", action: PaletteAction::GoMetaphysics },
    PaletteItem { title: "🎋 山海意境工坊 · 声景白噪音 / 呼吸 / 离线派遣 / 星图", keywords: "zen audio rain 声景 白噪音 呼吸 派遣 星图", hint: "Ctrl+2", action: PaletteAction::GoZenFusion },
    PaletteItem { title: "🌿 二十四节气洞天与万道现实技能树", keywords: "cosmos solar skill tree 节气 技能树 食疗", hint: "Ctrl+2", action: PaletteAction::GoCosmos },
    PaletteItem { title: "💎 造物坊 · 打包可售数字作品与收益看板", keywords: "creator shop money 造物 变现 赚钱 打包", hint: "Ctrl+3", action: PaletteAction::GoCreatorStudio },
    PaletteItem { title: "🏮 一键生成并预览个人小店聚合页 (SHOP_HOME.html)", keywords: "shop html store 小店 主页 导出", hint: "即刻执行", action: PaletteAction::ExportShopHome },
    PaletteItem { title: "🎉 一键生成快乐与生财喜报卡 (JOY_REPORT.html)", keywords: "joy poster report 喜报 海报 正能量", hint: "即刻执行", action: PaletteAction::ExportJoyReport },
    PaletteItem { title: "🚀 一键发布全站数字宇宙（小店+周报+寻缘+攻略+手札+账本+门户）", keywords: "publish all universe deploy 全站 一键发布 宇宙", hint: "即刻执行", action: PaletteAction::PublishFullUniverse },
    PaletteItem { title: "🌌 一键生成万道个人门户全站 (PORTAL.html)", keywords: "portal website hub 门户 个人网站 全站", hint: "即刻执行", action: PaletteAction::ExportUniversePortal },
    PaletteItem { title: "🌟 一键导出真实买家回音墙 (TESTIMONIAL_WALL.html)", keywords: "testimonial echo review 回音墙 好评 口碑", hint: "即刻执行", action: PaletteAction::ExportTestimonialWall },
    PaletteItem { title: "📚 一键导出藏经阁公开数字书架 (VAULT_INDEX.html)", keywords: "vault bookshelf library 藏经阁 书架 导出", hint: "即刻执行", action: PaletteAction::ExportVaultIndex },
    PaletteItem { title: "🤝 一键导出创作者合作与服务价目单 (SERVICES_CARD.html)", keywords: "services rate card collab 合作 价目单 咨询 商务", hint: "即刻执行", action: PaletteAction::ExportServicesCard },
    PaletteItem { title: "🌳 一键导出万道现实技能树图鉴 (SKILL_TREE.html)", keywords: "skill tree dao 技能树 道果 图谱 导出", hint: "即刻执行", action: PaletteAction::ExportSkillTree },
    PaletteItem { title: "🪪 一键导出创作者自述与近况页 (ABOUT.html)", keywords: "about now bio profile 关于我 自述 简介 近况 导出", hint: "即刻执行", action: PaletteAction::ExportAboutPage },
    PaletteItem { title: "🏯 一键导出宗门公开招生页 (SECT_CARD.html)", keywords: "sect recruit invite 宗门 招生 拜师令 门派 导出", hint: "即刻执行", action: PaletteAction::ExportSectCard },
    PaletteItem { title: "☯ 一键导出个人万象玄学灵感签卡 (ORACLE_CARD.html)", keywords: "oracle card metaphysics html 玄学 签卡 卦象 灵感 海报 导出", hint: "即刻执行", action: PaletteAction::ExportOracleCard },
    PaletteItem { title: "📓 一键导出玄学历谱手账 (ORACLE_JOURNAL.html)", keywords: "oracle journal history metaphysics 历谱 手账 玄学 记录 导出", hint: "即刻执行", action: PaletteAction::ExportOracleJournal },
    PaletteItem { title: "🎵 一键播放五行补缺调候声景", keywords: "wuxing ambient sound audio 五行 补缺 调候 声景 白噪音", hint: "即刻执行", action: PaletteAction::PlayLackingAmbient },
    PaletteItem { title: "☯ 按命盘定向撞一条灵光并收入灵光匣", keywords: "destined spark serendipity oracle 命盘 定向 撞灵光 奇遇 灵感", hint: "即刻执行", action: PaletteAction::RollDestinedSpark },
    PaletteItem { title: "📰 一键合成五行灵感微刊草稿 (SPARK_DIGEST.md)", keywords: "spark digest newsletter markdown 微刊 周刊 灵感 合成 导出", hint: "即刻执行", action: PaletteAction::ExportSparkDigest },
    PaletteItem { title: "📅 一键导出月度高光一页纸 (MONTHLY_HIGHLIGHT.md)", keywords: "monthly highlight review markdown 月度 高光 复盘 导出", hint: "即刻执行", action: PaletteAction::ExportMonthlyHighlight },
    PaletteItem { title: "🎨 一键复制今日东方色卡 CSS 变量", keywords: "palette color css swatch 色卡 配色 变量 东方", hint: "即刻执行", action: PaletteAction::CopyOraclePaletteCss },
    PaletteItem { title: "🔮 一键复制今日一签博客/Notion嵌入代码", keywords: "oracle embed widget notion blog 今日一签 嵌入 博客", hint: "即刻执行", action: PaletteAction::CopyOracleEmbed },
    PaletteItem { title: "🎵 切换下一首山海氛围声景（竹雨/清溪/禅鸣/松风/静谧）", keywords: "music ambient sound 声音 静音 白噪音", hint: "即刻执行", action: PaletteAction::CycleAmbient },
    PaletteItem { title: "🎨 切换万象意境主题（玄墨鎏金/青翠竹海/丹霞落日/星海太虚）", keywords: "theme skin color 主题 换肤 皮肤", hint: "即刻执行", action: PaletteAction::CycleTheme },
    PaletteItem { title: "🍲 药王灵厨 · 药食同源与打坐灵签", keywords: "alchemy food cook 丹房 美食 食疗 打坐", hint: "Ctrl+2", action: PaletteAction::GoAlchemy },
    PaletteItem { title: "🏮 下山市集 · 摆摊淘货", keywords: "market stall 市集 摆摊", hint: "Ctrl+3", action: PaletteAction::GoMarket },
    PaletteItem { title: "📚 藏经阁 · 私家珍藏库", keywords: "vault book 藏经阁 资料", hint: "Ctrl+3", action: PaletteAction::GoVault },
    PaletteItem { title: "🗺 历练攻略茶馆 · 旅游美食分享", keywords: "adventure travel food 攻略 游玩 探店", hint: "Ctrl+3", action: PaletteAction::GoAdventure },
    PaletteItem { title: "🤝 寻缘阁 · 寻找道友 / 道侣 / 同修", keywords: "fellowship friend 道友 道侣 同修", hint: "Ctrl+3", action: PaletteAction::GoFellowship },
    PaletteItem { title: "🐾 伴生灵宠 · 投喂互动与树洞", keywords: "pet 灵宠 桌宠 陪伴", hint: "Ctrl+4", action: PaletteAction::GoPet },
    PaletteItem { title: "🧠 师尊传道 · 本地大模型问答", keywords: "mentor ai llm 师尊 大模型", hint: "Ctrl+5", action: PaletteAction::GoMentor },
    PaletteItem { title: "🏠 修仙总览 · 今日灵感与生财罗盘", keywords: "hub home 首页 总览 罗盘", hint: "Ctrl+1", action: PaletteAction::GoHub },
    PaletteItem { title: "🪟 切换桌面置顶迷你挂件（3秒记灵光）", keywords: "mini widget 挂件 置顶", hint: "即刻执行", action: PaletteAction::ToggleMiniWidget },
    PaletteItem { title: "🌿 休养一日（无负罪感调息）", keywords: "rest 休养 休息 放松", hint: "即刻执行", action: PaletteAction::RestDay },
    PaletteItem { title: "📦 万道乾坤袋 · 一键全量备份本地资产", keywords: "backup export save 备份 乾坤袋 迁移", hint: "即刻执行", action: PaletteAction::BackupNow },
    PaletteItem { title: "⚙ 设置与全量数据备份", keywords: "settings backup 设置 备份", hint: "Ctrl+9", action: PaletteAction::GoSettings },
];

pub struct CommandPaletteState {
    pub open: bool,
    pub query: String,
    pub selected_idx: usize,
}

impl Default for CommandPaletteState {
    fn default() -> Self {
        Self {
            open: false,
            query: String::new(),
            selected_idx: 0,
        }
    }
}

pub fn filter_palette_items(query: &str) -> Vec<&'static PaletteItem> {
    let q = query.trim().to_lowercase();
    if q.is_empty() {
        return PALETTE_ITEMS.iter().collect();
    }
    PALETTE_ITEMS
        .iter()
        .filter(|item| {
            item.title.to_lowercase().contains(&q) || item.keywords.to_lowercase().contains(&q)
        })
        .collect()
}

pub fn render_command_palette(
    ctx: &egui::Context,
    st: &mut CommandPaletteState,
) -> Option<PaletteAction> {
    if !st.open {
        return None;
    }
    let mut chosen: Option<PaletteAction> = None;

    if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
        st.open = false;
        st.query.clear();
        return None;
    }

    let matches = filter_palette_items(&st.query);
    if st.selected_idx >= matches.len() && !matches.is_empty() {
        st.selected_idx = 0;
    }

    if ctx.input(|i| i.key_pressed(egui::Key::ArrowDown)) && !matches.is_empty() {
        st.selected_idx = (st.selected_idx + 1) % matches.len();
    }
    if ctx.input(|i| i.key_pressed(egui::Key::ArrowUp)) && !matches.is_empty() {
        st.selected_idx = (st.selected_idx + matches.len() - 1) % matches.len();
    }
    if ctx.input(|i| i.key_pressed(egui::Key::Enter)) {
        if let Some(item) = matches.get(st.selected_idx) {
            chosen = Some(item.action);
            st.open = false;
            st.query.clear();
            return chosen;
        }
    }

    egui::Window::new("⌘ 天机神念令 · 全局极速命令面板 (Ctrl+K)")
        .collapsible(false)
        .resizable(false)
        .anchor(egui::Align2::CENTER_TOP, Vec2::new(0.0, 68.0))
        .default_width(560.0)
        .max_width(560.0)
        .frame(
            egui::Frame::none()
                .fill(BG_CARD)
                .stroke(Stroke::new(1.5_f32, GOLD))
                .rounding(Rounding::same(12.0))
                .inner_margin(egui::Margin::same(14.0)),
        )
        .show(ctx, |ui| {
            let resp = ui.add(
                egui::TextEdit::singleline(&mut st.query)
                    .hint_text("输入关键词（如：灵感 / 小店 / 喜报 / 声景 / 美食 / 道友）↑↓选择，Enter直达...")
                    .desired_width(f32::INFINITY),
            );
            resp.request_focus();
            ui.add_space(8.0);
            egui::ScrollArea::vertical().max_height(320.0).show(ui, |ui| {
                for (i, item) in matches.iter().enumerate() {
                    let is_sel = i == st.selected_idx;
                    let fill = if is_sel { GOLD_SOFT } else { BG_CARD_ALT };
                    let stroke = if is_sel { GOLD } else { BORDER_SUBTLE };
                    let btn = egui::Button::new(
                        RichText::new(format!("{}    [{}]", item.title, item.hint))
                            .size(13.0)
                            .color(if is_sel { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(fill)
                    .stroke(Stroke::new(1.0_f32, stroke))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(ui.available_width(), 32.0));
                    if ui.add(btn).clicked() {
                        chosen = Some(item.action);
                        st.open = false;
                        st.query.clear();
                    }
                    ui.add_space(3.0);
                }
                if matches.is_empty() {
                    ui.label(
                        RichText::new("未匹配到指令，换个词试试（如：灵感、造物、声景、小店）")
                            .size(12.0)
                            .color(TEXT_MUTED),
                    );
                }
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new("Esc 关闭 · ↑↓ 切换 · Enter 执行")
                        .size(11.0)
                        .color(TEXT_MUTED),
                );
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui.small_button("关闭").clicked() {
                        st.open = false;
                    }
                });
            });
        });

    chosen
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expedition_starts_and_completes_into_spark_postcard() {
        let mut st = ZenFusionState::default();
        let exp = st.start_expedition(0);
        assert_eq!(exp.route_id, "bamboo_mist");
        assert!(st.active_expedition.is_some());

        let postcard = st.claim_expedition().expect("claimed postcard");
        assert!(postcard.contains("竹海归来明信片"));
        assert_eq!(st.completed_expeditions, 1);
        assert!(st.active_expedition.is_none());
    }

    #[test]
    fn command_palette_filters_fuzzy_queries() {
        let m1 = filter_palette_items("小店");
        assert!(m1.iter().any(|i| i.action == PaletteAction::ExportShopHome));
        let m2 = filter_palette_items("声景");
        assert!(m2.iter().any(|i| i.action == PaletteAction::GoZenFusion));
        let m3 = filter_palette_items("玄学");
        assert!(m3.iter().any(|i| i.action == PaletteAction::GoMetaphysics));
        let m4 = filter_palette_items("签卡");
        assert!(m4.iter().any(|i| i.action == PaletteAction::ExportOracleCard));
        let m5 = filter_palette_items("手账");
        assert!(m5.iter().any(|i| i.action == PaletteAction::ExportOracleJournal));
        let m6 = filter_palette_items("调候");
        assert!(m6.iter().any(|i| i.action == PaletteAction::PlayLackingAmbient));
        let m7 = filter_palette_items("撞灵光");
        assert!(m7.iter().any(|i| i.action == PaletteAction::RollDestinedSpark));
        let m8 = filter_palette_items("微刊");
        assert!(m8.iter().any(|i| i.action == PaletteAction::ExportSparkDigest));
        let m9 = filter_palette_items("色卡");
        assert!(m9.iter().any(|i| i.action == PaletteAction::CopyOraclePaletteCss));
        let m10 = filter_palette_items("嵌入");
        assert!(m10.iter().any(|i| i.action == PaletteAction::CopyOracleEmbed));
        let m11 = filter_palette_items("月度高光");
        assert!(m11.iter().any(|i| i.action == PaletteAction::ExportMonthlyHighlight));
        let all = filter_palette_items("");
        assert_eq!(all.len(), PALETTE_ITEMS.len());
    }

    #[test]
    fn revenue_compass_computes_net_and_weekly_sales() {
        let plan = compute_revenue_plan(20.0, 1000.0, 5.0);
        assert!((plan.net_per_sale - 19.0).abs() < 0.01);
        assert_eq!(plan.sales_per_month, 53);
        assert!(plan.sales_per_week > 12.0 && plan.sales_per_week < 13.0);
    }

    #[test]
    fn hook_titles_generate_three_distinct_angles() {
        let titles = generate_hook_titles("药食同源茶饮");
        assert_eq!(titles.len(), 3);
        assert!(titles.iter().all(|t| t.contains("药食同源茶饮")));
        assert_ne!(titles[0], titles[1]);
        assert_ne!(titles[1], titles[2]);
    }

    #[test]
    fn flow_sprint_records_honest_minutes_and_count() {
        let mut st = ZenFusionState::default();
        assert_eq!(st.flow_sprints_completed, 0);
        st.record_flow_sprint(20);
        st.record_flow_sprint(0); // clamps to 1 min minimum
        assert_eq!(st.flow_sprints_completed, 2);
        assert_eq!(st.total_flow_minutes, 21);
    }
}
