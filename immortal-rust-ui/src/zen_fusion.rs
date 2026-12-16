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
use std::sync::OnceLock;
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

    pub fn accent_color(self) -> Color32 {
        match self {
            Self::InkGold => Color32::from_rgb(242, 194, 78),
            Self::BambooJade => Color32::from_rgb(56, 224, 198),
            Self::SunsetCinnabar => Color32::from_rgb(248, 134, 92),
            Self::StarryVoid => Color32::from_rgb(178, 132, 245),
        }
    }

    pub fn accent_soft(self) -> Color32 {
        match self {
            Self::InkGold => Color32::from_rgba_unmultiplied(242, 194, 78, 38),
            Self::BambooJade => Color32::from_rgba_unmultiplied(56, 224, 198, 34),
            Self::SunsetCinnabar => Color32::from_rgba_unmultiplied(248, 134, 92, 36),
            Self::StarryVoid => Color32::from_rgba_unmultiplied(178, 132, 245, 36),
        }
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
    pub cached_hook_topic: String,
    pub cached_hook_titles: [String; 3],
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
            cached_hook_topic: String::new(),
            cached_hook_titles: generate_hook_titles(""),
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

    let mut nodes: Vec<(Pos2, Color32, String, String)> = Vec::with_capacity(13);
    let rx = (rect.width() * 0.40).min(240.0);
    let ry = rect.height() * 0.36;
    fn short_slice(s: &str, max_chars: usize) -> &str {
        s.char_indices()
            .nth(max_chars)
            .map(|(i, _)| &s[..i])
            .unwrap_or(s)
    }

    for (i, s) in insp.sparks.iter().take(4).enumerate() {
        let ang = -2.6 + (i as f32) * 0.42;
        let pos = Pos2::new(center.x + ang.cos() * rx, center.y + ang.sin() * ry);
        nodes.push((
            pos,
            AZURE,
            format!("⚡ {}", short_slice(&s.text, 8)),
            format!("灵光匣：{}", s.text),
        ));
    }
    for (i, f) in insp.fused_ideas.iter().take(3).enumerate() {
        let ang = -0.8 + (i as f32) * 0.55;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.85, center.y + ang.sin() * ry * 0.9);
        nodes.push((
            pos,
            VIOLET,
            format!("🔮 {}", short_slice(&f.title, 8)),
            format!("灵感炉创意：{}", f.title),
        ));
    }
    for (i, p) in creator.packs.iter().take(3).enumerate() {
        let ang = 0.85 + (i as f32) * 0.52;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.9, center.y + ang.sin() * ry * 0.95);
        nodes.push((
            pos,
            GOLD_BRIGHT,
            format!("📦 {}", short_slice(&p.title, 8)),
            format!("造物坊作品：{}（¥{:.1}）", p.title, p.price_rmb),
        ));
    }
    for (i, v) in market.vault.iter().take(3).enumerate() {
        let ang = 2.4 + (i as f32) * 0.38;
        let pos = Pos2::new(center.x + ang.cos() * rx * 0.82, center.y + ang.sin() * ry * 0.88);
        nodes.push((
            pos,
            JADE,
            format!("📚 {}", short_slice(&v.title, 8)),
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
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, JADE, |ui| {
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
            ui.horizontal_wrapped(|ui| {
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
    }, |ui| {
        theme::xianxia_card(ui, GOLD, |ui| {
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("🗺 山海离线历练派遣 · 挂机采风带回灵感明信片")
                        .size(14.5)
                        .color(GOLD_BRIGHT)
                        .strong(),
                );
                theme::pill(
                    ui,
                    &format!("累计归来 {} 次", rt.state.completed_expeditions),
                    GOLD_SOFT,
                    GOLD,
                );
            });
            ui.label(
                RichText::new(
                    "融合玄枢录 / 放置仙途 / VPet：按真实时钟离线计时，随时可提前召回，带回一份灵感明信片一键收入灵光匣。",
                )
                .size(11.5)
                .color(TEXT_MUTED),
            );
            ui.add_space(6.0);
            let mut claim_requested = false;
            if let Some(exp) = rt.state.active_expedition.as_ref() {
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
                        let prog_text: std::borrow::Cow<'static, str> = if rem == 0 {
                            std::borrow::Cow::Borrowed("已圆满归来！点击拆开灵感明信片")
                        } else {
                            std::borrow::Cow::Owned(format!(
                                "剩余 {} 分 {} 秒（关闭软件也会继续计时）",
                                rem / 60,
                                rem % 60
                            ))
                        };
                        ui.add(egui::ProgressBar::new(prog).text(prog_text.as_ref()));
                        ui.add_space(6.0);
                        let btn_lbl = if rem == 0 {
                            "🎁 拆开明信片并收入灵光匣"
                        } else {
                            "✨ 提前采风归来（零惩罚）"
                        };
                        if theme::gold_button(ui, btn_lbl).clicked() {
                            claim_requested = true;
                        }
                    });
            } else {
                for (idx, r) in EXPEDITION_ROUTES.iter().enumerate() {
                    ui.horizontal_wrapped(|ui| {
                        if ui.button(r.name).clicked() {
                            let started = rt.state.start_expedition(idx);
                            rt.toast = format!("已派遣出发：{}", started.route_name);
                        }
                        ui.label(RichText::new(r.vibe).size(11.5).color(TEXT_PARCHMENT));
                    });
                }
            }
            if claim_requested {
                let vault_hint = if market.vault.is_empty() {
                    None
                } else {
                    Some(
                        market.vault[reading.ganzhi.shichen_index % market.vault.len()]
                            .title
                            .as_str(),
                    )
                };
                if let Some(card) = rt.state.claim_expedition_with_oracle(reading, vault_hint) {
                    let _ = insp.add_spark(&card, "山海历练明信片");
                    rt.toast =
                        "历练归来！已盖上时辰玄学落款的灵感明信片已自动收入「⚡ 灵光匣」！"
                            .into();
                    celebrate = true;
                }
            }
            let mut postcard_toast: Option<String> = None;
            if let Some(latest) = rt.state.collected_postcards.first() {
                ui.add_space(6.0);
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("📮 最近明信片：{}", latest))
                            .size(11.5)
                            .color(JADE),
                    );
                    if ui.small_button("📋 复制明信片分享文案").clicked() {
                        let copy = crate::metaphysics::format_postcard_share_copy(latest, reading);
                        ui.ctx().copy_text(copy);
                        postcard_toast = Some("📮 已复制明信片朋友圈/即刻分享文案！".into());
                        celebrate = true;
                    }
                });
                let total_cards = rt.state.collected_postcards.len();
                if total_cards > 1 {
                    ui.add_space(4.0);
                    egui::CollapsingHeader::new(
                        RichText::new(format!("📮 展开历次游历明信片集（共 {} 封）", total_cards))
                            .size(11.5)
                            .color(GOLD),
                    )
                    .id_salt("zen_postcards_drawer")
                    .default_open(false)
                    .show(ui, |ui| {
                        ui.horizontal_wrapped(|ui| {
                            if ui.small_button("📚 复制全部明信片 (MD)").clicked() {
                                use std::fmt::Write as _;
                                let mut md = format!(
                                    "# 📮 山海历练灵感明信片集（共 {} 封）\n\n",
                                    total_cards
                                );
                                for (i, card) in rt.state.collected_postcards.iter().enumerate() {
                                    let _ = writeln!(md, "{}. {}", i + 1, card);
                                }
                                ui.ctx().copy_text(md);
                                postcard_toast = Some(format!(
                                    "📚 已复制全部 {} 封游历明信片（Markdown）！",
                                    total_cards
                                ));
                            }
                        });
                        ui.add_space(4.0);
                        egui::ScrollArea::vertical()
                            .id_salt("zen_postcards_scroll")
                            .max_height(180.0)
                            .show(ui, |ui| {
                                for (i, card) in rt.state.collected_postcards.iter().enumerate() {
                                    ui.horizontal_wrapped(|ui| {
                                        ui.label(
                                            RichText::new(format!("#{} {}", i + 1, card))
                                                .size(11.0)
                                                .color(TEXT_PARCHMENT),
                                        );
                                        if ui.small_button("📋 复制").clicked() {
                                            let copy = crate::metaphysics::format_postcard_share_copy(
                                                card, reading,
                                            );
                                            ui.ctx().copy_text(copy);
                                            postcard_toast = Some(format!(
                                                "📮 已复制第 {} 封明信片分享文案！",
                                                i + 1
                                            ));
                                        }
                                        if ui.small_button("⚡ 收入灵光").clicked() {
                                            let _ = insp.add_spark(card, "山海历练明信片");
                                            postcard_toast = Some(format!(
                                                "⚡ 已将第 {} 封明信片收入「灵光匣」！",
                                                i + 1
                                            ));
                                        }
                                    });
                                }
                            });
                    });
                }
            }
            if let Some(msg) = postcard_toast {
                rt.toast = msg;
            }
        });
    });

    ui.add_space(10.0);

    // Row 2: Spark ↔ Idea ↔ Product ↔ Vault Constellation Graph
    theme::xianxia_card(ui, AZURE, |ui| {
        ui.horizontal_wrapped(|ui| {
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
    crate::responsive_two_cols!(ui, 760.0, |ui| {
        theme::xianxia_card(ui, GOLD, |ui| {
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
            ui.add_space(3.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("常用定价档位：").size(11.0).color(TEXT_MUTED));
                for (price, lbl) in [
                    (9.9, "¥9.9 轻体验"),
                    (19.9, "¥19.9 爆款手札"),
                    (49.9, "¥49.9 深度工具包"),
                    (199.0, "¥199 伴跑咨询"),
                ] {
                    let active = (rt.calc_price_rmb - price).abs() < 0.05;
                    if ui.selectable_label(active, RichText::new(lbl).size(11.0)).clicked() && !active {
                        rt.calc_price_rmb = price;
                    }
                }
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
                    ui.horizontal_wrapped(|ui| {
                        ui.label(
                            RichText::new(format!(
                                "☀ 拆解后是不是轻松多了？每周真诚帮到 {:.1} 位同好解决一个小痛点，就能稳稳实现 ¥{:.0}/月！",
                                plan.sales_per_week, rt.calc_monthly_target
                            ))
                            .size(11.5)
                            .color(TEXT_PARCHMENT),
                        );
                        if ui.small_button("📋 复制拆解方案").clicked() {
                            let md = format!(
                                "## 🧭 聚宝罗盘 · 定价与月收拆解方案\n- 作品单价：¥{:.1}\n- 平台费率：{:.1}%\n- 单笔净到手：¥{:.2}\n- 月度目标：¥{:.0}\n- 每月仅需：{} 单\n- 每周约帮到：{:.1} 位同好\n",
                                rt.calc_price_rmb,
                                rt.calc_fee_pct,
                                plan.net_per_sale,
                                rt.calc_monthly_target,
                                plan.sales_per_month,
                                plan.sales_per_week,
                            );
                            ui.ctx().copy_text(md);
                            rt.toast = "🧭 已复制聚宝罗盘月收拆解方案（Markdown）！".into();
                        }
                        if ui.small_button("⚡ 收入灵光匣").clicked() {
                            match insp.add_spark(
                                &format!(
                                    "【月收目标拆解】单价 ¥{:.1}（净到手 ¥{:.2}），月目标 ¥{:.0} 只需每月 {} 单 / 每周约 {:.1} 位同好",
                                    rt.calc_price_rmb,
                                    plan.net_per_sale,
                                    rt.calc_monthly_target,
                                    plan.sales_per_month,
                                    plan.sales_per_week,
                                ),
                                "聚宝罗盘拆解",
                            ) {
                                Ok(_) => {
                                    rt.toast = "🧭 已将聚宝罗盘月收拆解方案收入灵光匣！".into();
                                    celebrate = true;
                                }
                                Err(e) => rt.toast = e,
                            }
                        }
                    });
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
    }, |ui| {
        theme::xianxia_card(ui, VIOLET, |ui| {
            ui.label(
                RichText::new("🪄 本命法宝 · 乾坤锦囊（爆款非油腻标题 + 2分钟无痛微步）")
                    .size(14.5)
                    .color(VIOLET)
                    .strong(),
            );
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                let tw = (ui.available_width() - 190.0).clamp(160.0, 420.0);
                ui.add(
                    egui::TextEdit::singleline(&mut rt.hook_topic_input)
                        .hint_text("输入你的作品或灵光主题（如：养生甜水 / 效率脚本）")
                        .desired_width(tw),
                );
                if !insp.sparks.is_empty() && ui.small_button("⚡ 取首条灵光").clicked() {
                    rt.hook_topic_input = insp.sparks[0].text.clone();
                }
                if ui.small_button("📋 复制全部标题").clicked() {
                    if rt.hook_topic_input != rt.cached_hook_topic {
                        rt.cached_hook_topic.clone_from(&rt.hook_topic_input);
                        rt.cached_hook_titles = generate_hook_titles(&rt.cached_hook_topic);
                    }
                    let mut md = String::new();
                    for (i, t) in rt.cached_hook_titles.iter().enumerate() {
                        md.push_str(&format!("{}. {}\n", i + 1, t));
                    }
                    ui.ctx().copy_text(md);
                    rt.toast = "已复制全部推荐标题到剪贴板！".into();
                }
            });
            ui.add_space(4.0);
            if rt.hook_topic_input != rt.cached_hook_topic {
                rt.cached_hook_topic.clone_from(&rt.hook_topic_input);
                rt.cached_hook_titles = generate_hook_titles(&rt.cached_hook_topic);
            }
            for (idx, t) in rt.cached_hook_titles.iter().enumerate() {
                ui.horizontal_wrapped(|ui| {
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
                    ui.horizontal_wrapped(|ui| {
                        ui.label(RichText::new("🍵 清心茶盏 · 2分钟无痛微步").size(12.0).color(JADE).strong());
                        if ui.small_button("🎲 换一个").clicked() {
                            rt.warmup_idx = (rt.warmup_idx + 1) % WARMUP_MICRO_STEPS.len();
                        }
                        if ui.small_button("📋 复制微步").clicked() {
                            ui.ctx().copy_text(step.to_string());
                            rt.toast = "已复制 2 分钟无痛微步到剪贴板！".into();
                        }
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
        let mut enter_start_flow = false;
        ui.horizontal_wrapped(|ui| {
            let fw = (ui.available_width() * 0.44).clamp(180.0, 340.0);
            ui.label(RichText::new("本次轻目标：").size(12.0).color(TEXT_MUTED));
            let goal_resp = ui.add(
                egui::TextEdit::singleline(&mut rt.flow_goal_input)
                    .hint_text("如：写完 1 篇探店攻略 / 打磨作品包卖点（Enter 开启冲刺）")
                    .desired_width(fw),
            );
            if rt.flow_started_epoch.is_none()
                && goal_resp.lost_focus()
                && ui.input(|i| i.key_pressed(egui::Key::Enter))
            {
                enter_start_flow = true;
            }
            for mins in [10u32, 20, 35, 45] {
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
                let bar_w = (ui.available_width() * 0.42).clamp(160.0, 280.0);
                ui.add(
                    egui::ProgressBar::new(frac)
                        .desired_width(bar_w)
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
        } else if theme::jade_button(ui, "🔥 开启心流冲刺").clicked() || enter_start_flow {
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
    GoGoals,
    GoSects,
    GoChronicle,
    GoLoreVault,
    GoApprovalQueue,
    RefreshSnapshot,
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
    PaletteItem { title: "📚 私藏秘阁 · 本地古籍与异闻检索 (Fascon RRF)", keywords: "lore vault fascon classics 秘阁 古籍 异闻 偏方 知识库 检索", hint: "Ctrl+5", action: PaletteAction::GoLoreVault },
    PaletteItem { title: "🌱 大道志向 · 目标拆解与现实证据连接", keywords: "goals evidence git connector 目标 志向 证据 连接器", hint: "Ctrl+6", action: PaletteAction::GoGoals },
    PaletteItem { title: "🏯 万道宗门 · 十二宗门试炼与开宗招徒", keywords: "sect founding disciple 宗门 门派 开宗 招徒 功法包", hint: "Ctrl+7", action: PaletteAction::GoSects },
    PaletteItem { title: "📜 推演纪元 · 天道沙盘 / 数字分身 / 复盘", keywords: "chronicle simulator avatar review 纪年 推演 沙盘 分身 复盘", hint: "Ctrl+8", action: PaletteAction::GoChronicle },
    PaletteItem { title: "🏠 修仙总览 · 今日灵感与生财罗盘", keywords: "hub home 首页 总览 罗盘", hint: "Ctrl+1", action: PaletteAction::GoHub },
    PaletteItem { title: "🪟 切换桌面置顶迷你挂件（3秒记灵光）", keywords: "mini widget 挂件 置顶", hint: "即刻执行", action: PaletteAction::ToggleMiniWidget },
    PaletteItem { title: "🌿 休养一日（无负罪感调息）", keywords: "rest 休养 休息 放松", hint: "即刻执行", action: PaletteAction::RestDay },
    PaletteItem { title: "📦 万道乾坤袋 · 一键全量备份本地资产", keywords: "backup export save 备份 乾坤袋 迁移", hint: "即刻执行", action: PaletteAction::BackupNow },
    PaletteItem { title: "⚙ 设置与全量数据备份", keywords: "settings backup 设置 备份", hint: "Ctrl+9", action: PaletteAction::GoSettings },
    PaletteItem { title: "⚖ 打开 Commander 治理与待审批工单队列", keywords: "commander approval ticket queue 审批 工单 治理 队列", hint: "即刻执行", action: PaletteAction::GoApprovalQueue },
    PaletteItem { title: "↻ 立即同步全量灵脉快照", keywords: "refresh sync snapshot 刷新 同步 快照", hint: "即刻执行", action: PaletteAction::RefreshSnapshot },
];

pub struct CommandPaletteState {
    pub open: bool,
    pub query: String,
    pub selected_idx: usize,
    recent_actions: Vec<PaletteAction>,
    recent_version: u64,
    cached_query: String,
    cached_recent_version: u64,
    cached_indices: Vec<usize>,
    cache_initialized: bool,
}

impl Default for CommandPaletteState {
    fn default() -> Self {
        Self {
            open: false,
            query: String::new(),
            selected_idx: 0,
            recent_actions: Vec::new(),
            recent_version: 0,
            cached_query: String::new(),
            cached_recent_version: 0,
            cached_indices: Vec::new(),
            cache_initialized: false,
        }
    }
}

impl CommandPaletteState {
    pub fn record_recent(&mut self, action: PaletteAction) {
        self.recent_actions.retain(|&a| a != action);
        self.recent_actions.insert(0, action);
        self.recent_actions.truncate(5);
        self.recent_version = self.recent_version.wrapping_add(1);
    }

    #[cfg(test)]
    pub fn recent_actions(&self) -> &[PaletteAction] {
        &self.recent_actions
    }

    fn ensure_cached_matches(&mut self) {
        if self.cache_initialized
            && self.cached_query == self.query
            && self.cached_recent_version == self.recent_version
        {
            return;
        }
        self.cached_indices.clear();
        let trimmed = self.query.trim();
        if trimmed.is_empty() {
            for &act in &self.recent_actions {
                if let Some(pos) = PALETTE_ITEMS.iter().position(|item| item.action == act) {
                    self.cached_indices.push(pos);
                }
            }
            for (i, item) in PALETTE_ITEMS.iter().enumerate() {
                if !self.recent_actions.contains(&item.action) {
                    self.cached_indices.push(i);
                }
            }
        } else {
            let q_lower = trimmed.to_lowercase();
            let tokens: Vec<&str> = q_lower.split_whitespace().collect();
            let idx = palette_search_index();
            for (i, (title_lc, kw_lc)) in idx.iter().enumerate() {
                if tokens
                    .iter()
                    .all(|tok| title_lc.contains(tok) || kw_lc.contains(tok))
                {
                    self.cached_indices.push(i);
                }
            }
        }
        self.cached_query.clear();
        self.cached_query.push_str(&self.query);
        self.cached_recent_version = self.recent_version;
        self.cache_initialized = true;
    }
}

fn palette_search_index() -> &'static [(String, String)] {
    static PALETTE_LOWER_INDEX: OnceLock<Vec<(String, String)>> = OnceLock::new();
    PALETTE_LOWER_INDEX.get_or_init(|| {
        PALETTE_ITEMS
            .iter()
            .map(|item| (item.title.to_lowercase(), item.keywords.to_lowercase()))
            .collect()
    })
}

#[cfg(test)]
pub fn filter_palette_items(query: &str) -> Vec<&'static PaletteItem> {
    let trimmed = query.trim();
    if trimmed.is_empty() {
        return PALETTE_ITEMS.iter().collect();
    }
    let q_lower = trimmed.to_lowercase();
    let tokens: Vec<&str> = q_lower.split_whitespace().collect();
    let idx = palette_search_index();
    PALETTE_ITEMS
        .iter()
        .zip(idx.iter())
        .filter(|(_, (title_lc, kw_lc))| {
            tokens
                .iter()
                .all(|tok| title_lc.contains(tok) || kw_lc.contains(tok))
        })
        .map(|(item, _)| item)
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
        if !st.query.is_empty() {
            st.query.clear();
            st.selected_idx = 0;
        } else {
            st.open = false;
            return None;
        }
    }

    st.ensure_cached_matches();
    let match_count = st.cached_indices.len();
    if st.selected_idx >= match_count && match_count > 0 {
        st.selected_idx = 0;
    }

    let mut nav_moved = false;
    let (go_next, go_prev, go_home, go_end) = ctx.input(|i| {
        let tab = i.key_pressed(egui::Key::Tab);
        (
            i.key_pressed(egui::Key::ArrowDown) || (tab && !i.modifiers.shift),
            i.key_pressed(egui::Key::ArrowUp) || (tab && i.modifiers.shift),
            i.key_pressed(egui::Key::Home),
            i.key_pressed(egui::Key::End),
        )
    });
    if match_count > 0 {
        if go_next {
            st.selected_idx = (st.selected_idx + 1) % match_count;
            nav_moved = true;
        } else if go_prev {
            st.selected_idx = (st.selected_idx + match_count - 1) % match_count;
            nav_moved = true;
        } else if go_home && st.selected_idx != 0 {
            st.selected_idx = 0;
            nav_moved = true;
        } else if go_end && st.selected_idx + 1 != match_count {
            st.selected_idx = match_count - 1;
            nav_moved = true;
        }
    }
    if ctx.input(|i| i.key_pressed(egui::Key::Enter)) {
        if let Some(&item_idx) = st.cached_indices.get(st.selected_idx) {
            let action = PALETTE_ITEMS[item_idx].action;
            st.record_recent(action);
            chosen = Some(action);
            st.open = false;
            st.query.clear();
            return chosen;
        }
    }

    let mut clicked_action: Option<PaletteAction> = None;
    let mut close_clicked = false;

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
            ui.horizontal(|ui| {
                let clear_btn_w = if st.query.is_empty() { 0.0 } else { 52.0 };
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut st.query)
                        .hint_text("支持多词空格组合（如：玄学 签卡 / 小店 导出）↑↓/Tab选择，Enter直达，Esc清空/关闭...")
                        .desired_width((ui.available_width() - clear_btn_w).max(160.0)),
                );
                resp.request_focus();
                if !st.query.is_empty() && ui.small_button("✕ 清空").clicked() {
                    st.query.clear();
                    st.selected_idx = 0;
                }
            });
            st.ensure_cached_matches();
            let cur_match_count = st.cached_indices.len();
            if st.selected_idx >= cur_match_count && cur_match_count > 0 {
                st.selected_idx = 0;
            }
            let showing_recent = st.query.trim().is_empty() && !st.recent_actions.is_empty();
            ui.add_space(8.0);
            egui::ScrollArea::vertical().max_height(320.0).show(ui, |ui| {
                for (i, &item_idx) in st.cached_indices.iter().enumerate() {
                    let item = &PALETTE_ITEMS[item_idx];
                    let is_sel = i == st.selected_idx;
                    let is_recent = showing_recent && st.recent_actions.contains(&item.action);
                    let fill = if is_sel { GOLD_SOFT } else { BG_CARD_ALT };
                    let stroke = if is_sel { GOLD } else { BORDER_SUBTLE };
                    let label = if is_recent {
                        format!("🕒 {}    [最近 · {}]", item.title, item.hint)
                    } else {
                        format!("{}    [{}]", item.title, item.hint)
                    };
                    let btn = egui::Button::new(
                        RichText::new(label)
                            .size(13.0)
                            .color(if is_sel { GOLD_BRIGHT } else { TEXT_MAIN }),
                    )
                    .fill(fill)
                    .stroke(Stroke::new(1.0_f32, stroke))
                    .rounding(Rounding::same(7.0))
                    .min_size(Vec2::new(ui.available_width(), 32.0));
                    let btn_resp = ui.add(btn);
                    if is_sel && nav_moved {
                        btn_resp.scroll_to_me(Some(egui::Align::Center));
                    }
                    if btn_resp.clicked() {
                        clicked_action = Some(item.action);
                    }
                    ui.add_space(3.0);
                }
                if st.cached_indices.is_empty() {
                    ui.label(
                        RichText::new("未匹配到指令，换个词试试（如：灵感、造物、声景、小店 导出）")
                            .size(12.0)
                            .color(TEXT_MUTED),
                    );
                }
            });
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new(format!(
                        "匹配 {} / {} 条 · Esc 关闭 · ↑↓ 切换 · Enter 执行",
                        cur_match_count,
                        PALETTE_ITEMS.len()
                    ))
                    .size(11.0)
                    .color(TEXT_MUTED),
                );
                if ui.small_button("关闭").clicked() {
                    close_clicked = true;
                }
            });
        });

    if let Some(action) = clicked_action {
        st.record_recent(action);
        chosen = Some(action);
        st.open = false;
        st.query.clear();
    } else if close_clicked {
        st.open = false;
    }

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

    #[test]
    fn palette_filter_uses_prelowercased_index_case_insensitively() {
        let upper = filter_palette_items("APPROVAL");
        let lower = filter_palette_items("approval");
        assert!(!upper.is_empty());
        assert_eq!(upper.len(), lower.len());
        assert!(upper
            .iter()
            .any(|i| i.action == PaletteAction::GoApprovalQueue));
        let cn = filter_palette_items(" 审批 ");
        assert!(cn.iter().any(|i| i.action == PaletteAction::GoApprovalQueue));
    }

    #[test]
    fn palette_supports_multi_token_and_recent_ordering() {
        let multi = filter_palette_items("玄学 签卡");
        assert_eq!(multi.len(), 1);
        assert_eq!(multi[0].action, PaletteAction::ExportOracleCard);

        let none = filter_palette_items("玄学 审批");
        assert!(none.is_empty());

        let mut st = CommandPaletteState::default();
        st.record_recent(PaletteAction::GoSettings);
        st.record_recent(PaletteAction::BackupNow);
        st.record_recent(PaletteAction::GoSettings);
        assert_eq!(
            st.recent_actions(),
            &[PaletteAction::GoSettings, PaletteAction::BackupNow]
        );
        st.ensure_cached_matches();
        assert_eq!(PALETTE_ITEMS[st.cached_indices[0]].action, PaletteAction::GoSettings);
        assert_eq!(PALETTE_ITEMS[st.cached_indices[1]].action, PaletteAction::BackupNow);
        assert_eq!(st.cached_indices.len(), PALETTE_ITEMS.len());
    }
}
