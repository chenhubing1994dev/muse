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

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct ZenFusionState {
    pub ambient_scene: AmbientScene,
    pub active_expedition: Option<ActiveExpedition>,
    pub completed_expeditions: u32,
    pub collected_postcards: Vec<String>,
}

fn now_epoch() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(1_700_000_000)
}

impl ZenFusionState {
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
    pub fn claim_expedition(&mut self) -> Option<String> {
        let exp = self.active_expedition.take()?;
        self.completed_expeditions = self.completed_expeditions.saturating_add(1);
        self.collected_postcards
            .insert(0, exp.postcard_prompt.clone());
        self.collected_postcards.truncate(24);
        self.save();
        Some(exp.postcard_prompt)
    }
}

pub struct ZenFusionRuntime {
    pub state: ZenFusionState,
    pub breath_active: bool,
    pub selected_node_label: String,
    pub toast: String,
}

impl ZenFusionRuntime {
    pub fn new() -> Self {
        Self {
            state: ZenFusionState::load(),
            breath_active: true,
            selected_node_label: String::new(),
            toast: String::new(),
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
                            if let Some(card) = rt.state.claim_expedition() {
                                let _ = insp.add_spark(&card, "山海历练明信片");
                                rt.toast = "历练归来！灵感明信片已自动收入「⚡ 灵光匣」！".into();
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
            if let Some(latest) = rt.state.collected_postcards.first() {
                ui.add_space(6.0);
                ui.label(
                    RichText::new(format!("📮 最近明信片：{}", latest))
                        .size(11.5)
                        .color(JADE),
                );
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

    celebrate
}

/// Zed-style Global Ctrl+K Command Palette (speed of thought navigation & instant actions).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PaletteAction {
    GoHub,
    GoInspiration,
    GoZenFusion,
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
    ToggleMiniWidget,
    CycleAmbient,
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
    PaletteItem { title: "🎋 山海意境工坊 · 声景白噪音 / 呼吸 / 离线派遣 / 星图", keywords: "zen audio rain 声景 白噪音 呼吸 派遣 星图", hint: "Ctrl+2", action: PaletteAction::GoZenFusion },
    PaletteItem { title: "💎 造物坊 · 打包可售数字作品与收益看板", keywords: "creator shop money 造物 变现 赚钱 打包", hint: "Ctrl+3", action: PaletteAction::GoCreatorStudio },
    PaletteItem { title: "🏮 一键生成并预览个人小店聚合页 (SHOP_HOME.html)", keywords: "shop html store 小店 主页 导出", hint: "即刻执行", action: PaletteAction::ExportShopHome },
    PaletteItem { title: "🎉 一键生成快乐与生财喜报卡 (JOY_REPORT.html)", keywords: "joy poster report 喜报 海报 正能量", hint: "即刻执行", action: PaletteAction::ExportJoyReport },
    PaletteItem { title: "🎵 切换下一首山海氛围声景（竹雨/清溪/禅鸣/松风/静谧）", keywords: "music ambient sound 声音 静音 白噪音", hint: "即刻执行", action: PaletteAction::CycleAmbient },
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
        let all = filter_palette_items("");
        assert_eq!(all.len(), PALETTE_ITEMS.len());
    }
}
