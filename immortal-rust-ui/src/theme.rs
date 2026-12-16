use crate::models::GrowthDimension;
use eframe::egui::{
    self, Color32, ColorImage, FontData, FontDefinitions, FontFamily, FontId, Pos2, Rect,
    RichText, Rounding, Stroke, TextureHandle, TextureOptions, Vec2,
};
use std::f32::consts::{PI, TAU};

pub const BG_DEEP: Color32 = Color32::from_rgb(8, 12, 20);
pub const BG_SIDEBAR: Color32 = Color32::from_rgba_premultiplied(10, 15, 25, 240);
pub const BG_CARD: Color32 = Color32::from_rgba_premultiplied(12, 18, 30, 212);
pub const BG_CARD_ALT: Color32 = Color32::from_rgba_premultiplied(18, 28, 44, 224);
pub const BORDER_SUBTLE: Color32 = Color32::from_rgb(44, 62, 88);

pub const GOLD: Color32 = Color32::from_rgb(242, 194, 78);
pub const GOLD_BRIGHT: Color32 = Color32::from_rgb(255, 226, 138);
pub const GOLD_SOFT: Color32 = Color32::from_rgba_premultiplied(68, 52, 18, 220);
pub const JADE: Color32 = Color32::from_rgb(56, 224, 198);
pub const JADE_SOFT: Color32 = Color32::from_rgba_premultiplied(18, 62, 58, 220);
pub const AZURE: Color32 = Color32::from_rgb(76, 198, 250);
pub const AZURE_SOFT: Color32 = Color32::from_rgba_premultiplied(18, 48, 72, 220);
pub const CRIMSON: Color32 = Color32::from_rgb(232, 92, 88);
pub const CRIMSON_SEAL: Color32 = Color32::from_rgb(178, 42, 42);
pub const CRIMSON_SOFT: Color32 = Color32::from_rgba_premultiplied(68, 24, 28, 225);
pub const VIOLET: Color32 = Color32::from_rgb(176, 146, 252);

pub const TEXT_MAIN: Color32 = Color32::from_rgb(242, 245, 248);
pub const TEXT_PARCHMENT: Color32 = Color32::from_rgb(236, 228, 206);
pub const TEXT_MUTED: Color32 = Color32::from_rgb(156, 174, 196);

const BG_PNG: &[u8] = include_bytes!("../assets/xianxia_bg.png");
const HERO_PNG: &[u8] = include_bytes!("../assets/hero_banner.png");
const SECT_PNG: &[u8] = include_bytes!("../assets/sect_hall_banner.png");

pub struct XianxiaTextures {
    pub backdrop: Option<TextureHandle>,
    pub hero_banner: Option<TextureHandle>,
    pub sect_banner: Option<TextureHandle>,
}

fn load_png_texture(ctx: &egui::Context, name: &str, bytes: &[u8]) -> Option<TextureHandle> {
    let img = image::load_from_memory(bytes).ok()?.to_rgba8();
    let size = [img.width() as usize, img.height() as usize];
    let color_img = ColorImage::from_rgba_unmultiplied(size, img.as_raw());
    Some(ctx.load_texture(name, color_img, TextureOptions::LINEAR))
}

impl XianxiaTextures {
    pub fn load(ctx: &egui::Context) -> Self {
        Self {
            backdrop: load_png_texture(ctx, "xianxia_bg", BG_PNG),
            hero_banner: load_png_texture(ctx, "hero_banner", HERO_PNG),
            sect_banner: load_png_texture(ctx, "sect_banner", SECT_PNG),
        }
    }
}

pub fn kai_font(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("kai".into()))
}

pub fn kai_text(text: impl Into<String>, size: f32, color: Color32) -> RichText {
    RichText::new(text).font(kai_font(size)).color(color)
}

pub fn install_cjk_fonts(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();

    // Primary UI CJK font across Windows, macOS, Arch Linux, ChromeOS, Android & HarmonyOS
    let body_candidates = [
        // Windows
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        // macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        // Arch Linux / Linux / ChromeOS Crostini
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/wenquanyi/wqy-microhei/wqy-microhei.ttc",
        "/usr/share/fonts/wenquanyi/wqy-zenhei/wqy-zenhei.ttc",
        "/usr/share/fonts/TTF/Sarasa-Regular.ttc",
        // HarmonyOS & Android
        "/system/fonts/HarmonyOS_Sans_SC.ttf",
        "/system/fonts/NotoSansCJK-Regular.ttc",
        "/system/fonts/DroidSansFallback.ttf",
    ];
    let mut loaded_body = false;
    for path in body_candidates {
        if let Ok(bytes) = std::fs::read(path) {
            fonts
                .font_data
                .insert("cjk_body".to_owned(), FontData::from_owned(bytes));
            if let Some(fam) = fonts.families.get_mut(&FontFamily::Proportional) {
                fam.insert(0, "cjk_body".to_owned());
            }
            if let Some(fam) = fonts.families.get_mut(&FontFamily::Monospace) {
                fam.insert(0, "cjk_body".to_owned());
            }
            loaded_body = true;
            break;
        }
    }

    // Calligraphy KaiTi / Serif font for Xianxia titles, realms, seals
    let kai_candidates = [
        r"C:\Windows\Fonts\simkai.ttf",
        r"C:\Windows\Fonts\simfang.ttf",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/Library/Fonts/Songti.ttc",
        "/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/system/fonts/HarmonyOS_Sans_SC.ttf",
    ];
    let mut kai_list = Vec::new();
    for path in kai_candidates {
        if let Ok(bytes) = std::fs::read(path) {
            fonts
                .font_data
                .insert("cjk_kai".to_owned(), FontData::from_owned(bytes));
            kai_list.push("cjk_kai".to_owned());
            break;
        }
    }
    if loaded_body {
        kai_list.push("cjk_body".to_owned());
    }
    fonts
        .families
        .insert(FontFamily::Name("kai".into()), kai_list);

    ctx.set_fonts(fonts);
}

pub fn is_compact_viewport(ctx: &egui::Context) -> bool {
    ctx.screen_rect().width() < 860.0
}

static LAST_SPACING_TIER: std::sync::atomic::AtomicU8 = std::sync::atomic::AtomicU8::new(0);

pub fn apply_responsive_spacing(ctx: &egui::Context) {
    use std::sync::atomic::Ordering;
    let w = ctx.screen_rect().width();
    let tier: u8 = if w < 640.0 {
        1
    } else if w < 860.0 {
        2
    } else {
        3
    };
    if LAST_SPACING_TIER.load(Ordering::Relaxed) == tier {
        return;
    }
    LAST_SPACING_TIER.store(tier, Ordering::Relaxed);
    let mut style = (*ctx.style()).clone();
    match tier {
        1 => {
            style.spacing.item_spacing = Vec2::new(6.0, 6.0);
            style.spacing.button_padding = Vec2::new(10.0, 7.0);
            style.spacing.interact_size = Vec2::new(36.0, 34.0);
        }
        2 => {
            style.spacing.item_spacing = Vec2::new(8.0, 7.0);
            style.spacing.button_padding = Vec2::new(10.0, 6.0);
            style.spacing.interact_size = Vec2::new(38.0, 30.0);
        }
        _ => {
            style.spacing.item_spacing = Vec2::new(8.0, 8.0);
            style.spacing.button_padding = Vec2::new(10.0, 5.0);
            style.spacing.interact_size = Vec2::new(40.0, 22.0);
        }
    }
    ctx.set_style(style);
}

pub fn apply_xianxia_theme(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.dark_mode = true;
    visuals.override_text_color = Some(TEXT_MAIN);
    visuals.panel_fill = BG_DEEP;
    visuals.window_fill = BG_CARD;
    visuals.extreme_bg_color = Color32::from_rgb(10, 16, 26);
    visuals.faint_bg_color = BG_CARD_ALT;
    visuals.selection.bg_fill = GOLD_SOFT;
    visuals.selection.stroke = Stroke::new(1.0_f32, GOLD);

    visuals.widgets.noninteractive.bg_fill = BG_CARD;
    visuals.widgets.noninteractive.weak_bg_fill = BG_CARD;
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, TEXT_MAIN);
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, BORDER_SUBTLE);

    visuals.widgets.inactive.bg_fill = BG_CARD_ALT;
    visuals.widgets.inactive.weak_bg_fill = Color32::from_rgb(24, 36, 54);
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, TEXT_MAIN);
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER_SUBTLE);
    visuals.widgets.inactive.rounding = Rounding::same(6.0_f32);

    visuals.widgets.hovered.bg_fill = Color32::from_rgb(32, 48, 72);
    visuals.widgets.hovered.weak_bg_fill = Color32::from_rgb(34, 52, 78);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, GOLD_BRIGHT);
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, GOLD);
    visuals.widgets.hovered.rounding = Rounding::same(6.0_f32);

    visuals.widgets.active.bg_fill = GOLD_SOFT;
    visuals.widgets.active.weak_bg_fill = GOLD_SOFT;
    visuals.widgets.active.fg_stroke = Stroke::new(1.2_f32, GOLD_BRIGHT);
    visuals.widgets.active.bg_stroke = Stroke::new(1.2_f32, GOLD);
    visuals.widgets.active.rounding = Rounding::same(6.0_f32);

    ctx.set_theme(egui::Theme::Dark);
    ctx.set_visuals_of(egui::Theme::Dark, visuals.clone());
    ctx.set_visuals_of(egui::Theme::Light, visuals.clone());
    ctx.set_visuals(visuals.clone());

    let mut style = (*ctx.style()).clone();
    style.visuals = visuals;
    style.spacing.item_spacing = Vec2::new(10.0, 8.0);
    style.spacing.button_padding = Vec2::new(11.0, 5.5);
    ctx.set_style(style);
}

pub fn paint_xianxia_backdrop(
    ui: &egui::Ui,
    rect: Rect,
    textures: &XianxiaTextures,
    reduce_motion: bool,
) {
    let painter = ui.painter_at(rect);
    if let Some(tex) = &textures.backdrop {
        painter.image(
            tex.id(),
            rect,
            Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0)),
            Color32::from_rgba_unmultiplied(255, 255, 255, 195),
        );
    } else {
        painter.rect_filled(rect, 0.0_f32, BG_DEEP);
    }

    // Subtle dark ink scrim so frosted cards & gold typography pop clearly
    painter.rect_filled(
        rect,
        0.0_f32,
        Color32::from_rgba_unmultiplied(6, 10, 18, 92),
    );

    // Floating luminous spirit-qi motes
    if !reduce_motion {
        let t = ui.input(|i| i.time) as f32;
        for idx in 0..26 {
            let fi = idx as f32;
            let x_norm = ((fi * 0.371 + 0.07).fract() + (t * 0.012 + fi).sin() * 0.015).clamp(0.0, 1.0);
            let y_norm = (1.0 - ((fi * 0.618 + t * (0.018 + (idx % 5) as f32 * 0.004)).fract())).clamp(0.0, 1.0);
            let pos = Pos2::new(
                rect.left() + x_norm * rect.width(),
                rect.top() + y_norm * rect.height(),
            );
            let alpha = (60.0 + 75.0 * (t * 1.4 + fi * 1.7).sin().abs()) as u8;
            let (col, r) = if idx % 3 == 0 {
                (Color32::from_rgba_unmultiplied(245, 205, 95, alpha), 2.3_f32)
            } else {
                (Color32::from_rgba_unmultiplied(72, 228, 204, alpha), 1.8_f32)
            };
            painter.circle_filled(pos, r * 2.2, col.gamma_multiply(0.35));
            painter.circle_filled(pos, r, col);
        }
    }
}

pub fn draw_cinnabar_seal(ui: &mut egui::Ui, ch: &str, size: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), egui::Sense::hover());
    let p = ui.painter_at(rect);
    p.rect_filled(rect, Rounding::same(4.0_f32), CRIMSON_SEAL);
    p.rect_stroke(
        rect.shrink(1.5_f32),
        Rounding::same(3.0_f32),
        Stroke::new(1.1_f32, Color32::from_rgb(252, 220, 198)),
    );
    p.text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        ch,
        kai_font(size * 0.62),
        Color32::from_rgb(255, 240, 226),
    );
}

pub fn draw_banner_header(
    ui: &mut egui::Ui,
    tex: Option<&TextureHandle>,
    seal: &str,
    title: &str,
    subtitle: &str,
    height: f32,
) {
    let width = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, height), egui::Sense::hover());
    let p = ui.painter_at(rect);

    if let Some(t) = tex {
        p.image(
            t.id(),
            rect,
            Rect::from_min_max(Pos2::ZERO, Pos2::new(1.0, 1.0)),
            Color32::WHITE,
        );
    } else {
        p.rect_filled(rect, Rounding::same(10.0_f32), BG_CARD_ALT);
    }

    // Ink vignette for crisp left-aligned calligraphy
    p.rect_filled(
        rect,
        Rounding::same(10.0_f32),
        Color32::from_rgba_unmultiplied(8, 14, 24, 108),
    );
    p.rect_stroke(
        rect,
        Rounding::same(10.0_f32),
        Stroke::new(1.2_f32, GOLD.gamma_multiply(0.75)),
    );
    draw_corner_ornaments(&p, rect, GOLD);

    // Seal + Calligraphy Title
    let seal_rect = Rect::from_min_size(Pos2::new(rect.left() + 18.0, rect.center().y - 22.0), Vec2::splat(44.0));
    p.rect_filled(seal_rect, Rounding::same(5.0_f32), CRIMSON_SEAL);
    p.rect_stroke(
        seal_rect.shrink(2.0_f32),
        Rounding::same(3.0_f32),
        Stroke::new(1.2_f32, Color32::from_rgb(252, 222, 196)),
    );
    p.text(
        seal_rect.center(),
        egui::Align2::CENTER_CENTER,
        seal,
        kai_font(26.0),
        Color32::from_rgb(255, 242, 226),
    );

    p.text(
        Pos2::new(seal_rect.right() + 16.0, rect.center().y - 12.0),
        egui::Align2::LEFT_CENTER,
        title,
        kai_font(26.0),
        GOLD_BRIGHT,
    );
    p.text(
        Pos2::new(seal_rect.right() + 16.0, rect.center().y + 16.0),
        egui::Align2::LEFT_CENTER,
        subtitle,
        FontId::proportional(12.5),
        TEXT_PARCHMENT,
    );
}

fn draw_corner_ornaments(p: &egui::Painter, rect: Rect, color: Color32) {
    let c = color.gamma_multiply(0.85);
    let len = 10.0_f32;
    let ins = 4.0_f32;
    let s = Stroke::new(1.4_f32, c);
    let tl = Pos2::new(rect.left() + ins, rect.top() + ins);
    let tr = Pos2::new(rect.right() - ins, rect.top() + ins);
    let bl = Pos2::new(rect.left() + ins, rect.bottom() - ins);
    let br = Pos2::new(rect.right() - ins, rect.bottom() - ins);
    p.line_segment([tl, Pos2::new(tl.x + len, tl.y)], s);
    p.line_segment([tl, Pos2::new(tl.x, tl.y + len)], s);
    p.line_segment([tr, Pos2::new(tr.x - len, tr.y)], s);
    p.line_segment([tr, Pos2::new(tr.x, tr.y + len)], s);
    p.line_segment([bl, Pos2::new(bl.x + len, bl.y)], s);
    p.line_segment([bl, Pos2::new(bl.x, bl.y - len)], s);
    p.line_segment([br, Pos2::new(br.x - len, br.y)], s);
    p.line_segment([br, Pos2::new(br.x, br.y - len)], s);
}

pub fn xianxia_card<R>(
    ui: &mut egui::Ui,
    accent: Color32,
    add_contents: impl FnOnce(&mut egui::Ui) -> R,
) -> R {
    let avail = ui.available_width();
    let resp = egui::Frame::none()
        .fill(BG_CARD)
        .stroke(Stroke::new(1.0_f32, accent.gamma_multiply(0.55)))
        .rounding(Rounding::same(10.0_f32))
        .inner_margin(egui::Margin::same(14.0_f32))
        .show(ui, |ui| {
            ui.set_min_width((avail - 28.0).max(120.0));
            add_contents(ui)
        });
    draw_corner_ornaments(ui.painter(), resp.response.rect, accent);
    resp.inner
}

/// 自适应双栏瀑布流宏：宽度足够时并排双栏（同栏内多卡片紧贴无断层留空），窗口缩窄时自动单栏叠放，且无双闭包可变借用冲突。
#[macro_export]
macro_rules! responsive_two_cols {
    ($ui:expr, $min_w:expr, |$left:ident| $left_body:block, |$right:ident| $right_body:block $(,)?) => {{
        let __ui: &mut egui::Ui = $ui;
        if __ui.available_width() >= $min_w {
            __ui.columns(2, |__cols| {
                {
                    let $left = &mut __cols[0];
                    $left_body
                }
                {
                    let $right = &mut __cols[1];
                    $right_body
                }
            });
        } else {
            {
                let $left = &mut *__ui;
                $left_body
            }
            __ui.add_space(10.0);
            {
                let $right = &mut *__ui;
                $right_body
            }
        }
    }};
}

/// 自适应三栏布局宏：宽屏三栏，中屏双栏+全宽，窄屏单栏叠放。
#[macro_export]
macro_rules! responsive_three_cols {
    ($ui:expr, $min_w:expr, |$c0:ident| $b0:block, |$c1:ident| $b1:block, |$c2:ident| $b2:block $(,)?) => {{
        let __ui: &mut egui::Ui = $ui;
        let __w = __ui.available_width();
        if __w >= $min_w {
            __ui.columns(3, |__cols| {
                { let $c0 = &mut __cols[0]; $b0 }
                { let $c1 = &mut __cols[1]; $b1 }
                { let $c2 = &mut __cols[2]; $b2 }
            });
        } else if __w >= 660.0 {
            __ui.columns(2, |__cols| {
                { let $c0 = &mut __cols[0]; $b0 }
                { let $c1 = &mut __cols[1]; $b1 }
            });
            __ui.add_space(10.0);
            { let $c2 = &mut *__ui; $b2 }
        } else {
            { let $c0 = &mut *__ui; $b0 }
            __ui.add_space(10.0);
            { let $c1 = &mut *__ui; $b1 }
            __ui.add_space(10.0);
            { let $c2 = &mut *__ui; $b2 }
        }
    }};
}

pub fn pill(ui: &mut egui::Ui, text: &str, bg: Color32, fg: Color32) {
    egui::Frame::none()
        .fill(bg)
        .stroke(Stroke::new(1.0_f32, fg.gamma_multiply(0.55)))
        .rounding(Rounding::same(12.0_f32))
        .inner_margin(egui::Margin::symmetric(8.0_f32, 2.0_f32))
        .show(ui, |ui| {
            ui.label(RichText::new(text).size(11.5).color(fg));
        });
}

pub fn gold_button(ui: &mut egui::Ui, text: &str) -> egui::Response {
    ui.add(
        egui::Button::new(RichText::new(text).color(BG_DEEP).strong())
            .fill(GOLD)
            .stroke(Stroke::new(1.0_f32, GOLD_BRIGHT))
            .rounding(Rounding::same(6.0_f32)),
    )
}

pub fn jade_button(ui: &mut egui::Ui, text: &str) -> egui::Response {
    ui.add(
        egui::Button::new(RichText::new(text).color(BG_DEEP).strong())
            .fill(JADE)
            .rounding(Rounding::same(6.0_f32)),
    )
}

pub fn draw_realm_orb(
    ui: &mut egui::Ui,
    realm_name: &str,
    level: i64,
    total_score: i64,
    progress_pct: f64,
    next_label: &str,
    reduce_motion: bool,
) {
    let size = Vec2::new(204.0, 204.0);
    let (rect, _resp) = ui.allocate_exact_size(size, egui::Sense::hover());
    let painter = ui.painter_at(rect);
    let center = rect.center();
    let radius = 70.0_f32;

    let t = if reduce_motion {
        0.0_f32
    } else {
        ui.input(|i| i.time) as f32
    };
    let pulse = if reduce_motion {
        1.0_f32
    } else {
        0.90 + 0.10 * (t * 1.8).sin()
    };

    // Outer celestial Bagua spirit-array halo
    painter.circle_filled(
        center,
        radius + 26.0,
        Color32::from_rgba_unmultiplied(242, 194, 78, (16.0 * pulse) as u8),
    );
    painter.circle_stroke(
        center,
        radius + 22.0,
        Stroke::new(1.0_f32, GOLD.gamma_multiply(0.32)),
    );

    // Rotating Eight Trigrams (八卦聚灵阵)
    let trigrams = ["☰", "☱", "☲", "☳", "☴", "☵", "☶", "☷"];
    let rot = t * 0.16;
    for (i, sym) in trigrams.iter().enumerate() {
        let a = rot + (i as f32 / 8.0) * TAU;
        let p = Pos2::new(
            center.x + (radius + 14.0) * a.cos(),
            center.y + (radius + 14.0) * a.sin(),
        );
        painter.text(
            p,
            egui::Align2::CENTER_CENTER,
            *sym,
            FontId::proportional(11.5),
            GOLD.gamma_multiply(0.72),
        );
    }

    // Core dark jade-ink sphere
    painter.circle_filled(center, radius, Color32::from_rgba_unmultiplied(12, 22, 34, 240));
    painter.circle_stroke(center, radius, Stroke::new(5.0_f32, BORDER_SUBTLE));

    // Glowing golden cultivation progress arc
    let frac = (progress_pct / 100.0).clamp(0.0, 1.0) as f32;
    let segments = ((frac * 64.0).round() as usize).max(1);
    if frac > 0.005 {
        let mut pts = Vec::with_capacity(segments + 1);
        for i in 0..=segments {
            let a = -PI / 2.0 + (i as f32 / segments as f32) * frac * TAU;
            pts.push(Pos2::new(center.x + radius * a.cos(), center.y + radius * a.sin()));
        }
        painter.add(egui::Shape::line(
            pts.clone(),
            Stroke::new(9.0_f32, Color32::from_rgba_unmultiplied(242, 194, 78, 55)),
        ));
        painter.add(egui::Shape::line(pts, Stroke::new(5.5_f32, GOLD_BRIGHT)));
    }

    // Inner jade rune ring
    painter.circle_stroke(
        center,
        radius - 10.0,
        Stroke::new(1.0_f32, JADE.gamma_multiply(0.45)),
    );

    // Calligraphy Center Typography
    painter.text(
        Pos2::new(center.x, center.y - 26.0),
        egui::Align2::CENTER_CENTER,
        format!("第 {level} 境"),
        kai_font(13.5),
        JADE,
    );
    painter.text(
        Pos2::new(center.x, center.y - 2.0),
        egui::Align2::CENTER_CENTER,
        realm_name,
        kai_font(22.0),
        GOLD_BRIGHT,
    );
    painter.text(
        Pos2::new(center.x, center.y + 22.0),
        egui::Align2::CENTER_CENTER,
        format!("道果 {total_score}"),
        FontId::proportional(13.0),
        TEXT_PARCHMENT,
    );
    painter.text(
        Pos2::new(center.x, center.y + 39.0),
        egui::Align2::CENTER_CENTER,
        next_label,
        FontId::proportional(10.5),
        TEXT_MUTED,
    );
}

pub fn draw_dimension_radar(ui: &mut egui::Ui, dimensions: &[GrowthDimension]) {
    let size = Vec2::new(236.0, 204.0);
    let (rect, _resp) = ui.allocate_exact_size(size, egui::Sense::hover());
    let painter = ui.painter_at(rect);
    let center = rect.center();
    let max_r = 68.0_f32;
    let count = dimensions.len().max(6);
    let max_score = dimensions
        .iter()
        .map(|d| d.score)
        .max()
        .unwrap_or(60)
        .max(60) as f32;

    for ring in [0.33_f32, 0.66, 1.0] {
        let mut ring_pts = Vec::with_capacity(count);
        for i in 0..count {
            let a = -PI / 2.0 + (i as f32 / count as f32) * TAU;
            ring_pts.push(Pos2::new(
                center.x + max_r * ring * a.cos(),
                center.y + max_r * ring * a.sin(),
            ));
        }
        painter.add(egui::Shape::closed_line(
            ring_pts,
            Stroke::new(1.0_f32, GOLD.gamma_multiply(0.24)),
        ));
    }

    let mut data_pts = Vec::with_capacity(count);
    for (i, dim) in dimensions.iter().enumerate() {
        let a = -PI / 2.0 + (i as f32 / count as f32) * TAU;
        let outer = Pos2::new(center.x + max_r * a.cos(), center.y + max_r * a.sin());
        painter.line_segment([center, outer], Stroke::new(1.0_f32, BORDER_SUBTLE));

        let ratio = ((dim.score as f32) / max_score).clamp(0.14, 1.0);
        let p = Pos2::new(
            center.x + max_r * ratio * a.cos(),
            center.y + max_r * ratio * a.sin(),
        );
        data_pts.push(p);

        let label_pos = Pos2::new(
            center.x + (max_r + 24.0) * a.cos(),
            center.y + (max_r + 17.0) * a.sin(),
        );
        painter.text(
            label_pos,
            egui::Align2::CENTER_CENTER,
            format!("{} {}", dim.name, dim.score),
            kai_font(12.5),
            TEXT_PARCHMENT,
        );
    }

    if data_pts.len() >= 3 {
        painter.add(egui::Shape::convex_polygon(
            data_pts.clone(),
            Color32::from_rgba_unmultiplied(56, 224, 198, 56),
            Stroke::new(2.0_f32, JADE),
        ));
        for pt in data_pts {
            painter.circle_filled(pt, 4.8_f32, Color32::from_rgba_unmultiplied(242, 194, 78, 80));
            painter.circle_filled(pt, 3.0_f32, GOLD_BRIGHT);
        }
    }
}

/// Sleek sidebar navigation item with a 3px glowing left indicator bar and right-aligned shortcut hint.
pub fn sidebar_nav_button(
    ui: &mut egui::Ui,
    label: &str,
    shortcut: &str,
    selected: bool,
    accent: Color32,
    accent_soft: Color32,
) -> egui::Response {
    let desired = Vec2::new(194.0, 34.0);
    let (rect, resp) = ui.allocate_exact_size(desired, egui::Sense::click());
    if ui.is_rect_visible(rect) {
        let hovered = resp.hovered();
        let bg = if selected {
            accent_soft
        } else if hovered {
            Color32::from_rgb(22, 33, 50)
        } else {
            BG_SIDEBAR
        };
        let border = if selected {
            accent.gamma_multiply(0.85)
        } else if hovered {
            accent.gamma_multiply(0.35)
        } else {
            BORDER_SUBTLE.gamma_multiply(0.6)
        };
        let painter = ui.painter();
        painter.rect(rect, Rounding::same(7.0), bg, Stroke::new(1.0_f32, border));
        if selected {
            let bar = Rect::from_min_max(
                Pos2::new(rect.left() + 2.5, rect.top() + 5.0),
                Pos2::new(rect.left() + 5.5, rect.bottom() - 5.0),
            );
            painter.rect_filled(bar.expand(1.5), Rounding::same(2.0), accent.gamma_multiply(0.28));
            painter.rect_filled(bar, Rounding::same(1.5), accent);
        }
        let text_color = if selected {
            accent
        } else if hovered {
            GOLD_BRIGHT
        } else {
            TEXT_MAIN
        };
        painter.text(
            Pos2::new(rect.left() + 12.0, rect.center().y),
            egui::Align2::LEFT_CENTER,
            label,
            FontId::proportional(13.0),
            text_color,
        );
        if !shortcut.is_empty() {
            painter.text(
                Pos2::new(rect.right() - 8.0, rect.center().y),
                egui::Align2::RIGHT_CENTER,
                shortcut,
                FontId::monospace(9.5),
                if selected {
                    accent.gamma_multiply(0.85)
                } else {
                    TEXT_MUTED.gamma_multiply(0.75)
                },
            );
        }
    }
    resp
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MdInlineStyle {
    Normal,
    Bold,
    Code,
    TierHigh,
    TierMid,
    TierLow,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum MdLineKind<'a> {
    Blank,
    Heading(u8, &'a str),
    Quote(&'a str),
    Bullet(&'a str),
    Numbered(&'a str, &'a str),
    Rule,
    Paragraph(&'a str),
}

pub fn classify_md_line(raw: &str) -> MdLineKind<'_> {
    let line = raw.trim();
    if line.is_empty() {
        return MdLineKind::Blank;
    }
    if line == "---" || line == "***" || line == "___" {
        return MdLineKind::Rule;
    }
    if let Some(rest) = line.strip_prefix("### ") {
        return MdLineKind::Heading(3, rest.trim());
    }
    if let Some(rest) = line.strip_prefix("## ") {
        return MdLineKind::Heading(2, rest.trim());
    }
    if let Some(rest) = line.strip_prefix("# ") {
        return MdLineKind::Heading(1, rest.trim());
    }
    if let Some(rest) = line.strip_prefix("> ") {
        return MdLineKind::Quote(rest.trim());
    }
    if let Some(rest) = line
        .strip_prefix("- ")
        .or_else(|| line.strip_prefix("* "))
        .or_else(|| line.strip_prefix("• "))
    {
        return MdLineKind::Bullet(rest.trim());
    }
    let bytes = line.as_bytes();
    let mut digits = 0usize;
    while digits < bytes.len() && bytes[digits].is_ascii_digit() {
        digits += 1;
    }
    if digits > 0 && digits <= 3 && digits + 1 < bytes.len() {
        let sep = bytes[digits];
        if (sep == b'.' || sep == b')') && bytes[digits + 1] == b' ' {
            return MdLineKind::Numbered(&line[..=digits], line[digits + 2..].trim());
        }
    }
    MdLineKind::Paragraph(line)
}

pub fn parse_inline_spans(line: &str) -> Vec<(&str, MdInlineStyle)> {
    let mut out: Vec<(&str, MdInlineStyle)> = Vec::new();
    let mut rest = line;
    while !rest.is_empty() {
        let bold_pos = rest.find("**");
        let code_pos = rest.find('`');
        let bracket_pos = rest.find('[');
        let next = [bold_pos, code_pos, bracket_pos]
            .into_iter()
            .flatten()
            .min();
        let Some(pos) = next else {
            out.push((rest, MdInlineStyle::Normal));
            break;
        };
        if pos > 0 {
            out.push((&rest[..pos], MdInlineStyle::Normal));
            rest = &rest[pos..];
            continue;
        }
        if rest.starts_with("**") {
            if let Some(end) = rest[2..].find("**") {
                if end > 0 {
                    out.push((&rest[2..2 + end], MdInlineStyle::Bold));
                }
                rest = &rest[4 + end..];
                continue;
            }
            out.push(("**", MdInlineStyle::Normal));
            rest = &rest[2..];
        } else if rest.starts_with('`') {
            if let Some(end) = rest[1..].find('`') {
                if end > 0 {
                    out.push((&rest[1..1 + end], MdInlineStyle::Code));
                }
                rest = &rest[2 + end..];
                continue;
            }
            out.push(("`", MdInlineStyle::Normal));
            rest = &rest[1..];
        } else if rest.starts_with('[') {
            if let Some(end) = rest[1..].find(']') {
                let inner = &rest[1..1 + end];
                let tier_style = if inner.contains("T1") || inner.contains("T2") {
                    Some(MdInlineStyle::TierHigh)
                } else if inner.contains("T3") {
                    Some(MdInlineStyle::TierMid)
                } else if inner.contains("T4") || inner.contains("T5") {
                    Some(MdInlineStyle::TierLow)
                } else {
                    None
                };
                if let Some(st) = tier_style {
                    out.push((&rest[..2 + end], st));
                    rest = &rest[2 + end..];
                    continue;
                }
            }
            out.push(("[", MdInlineStyle::Normal));
            rest = &rest[1..];
        }
    }
    out
}

fn build_inline_layout_job(line: &str, base_size: f32, base_color: Color32) -> egui::text::LayoutJob {
    let mut job = egui::text::LayoutJob::default();
    for (seg, style) in parse_inline_spans(line) {
        let fmt = match style {
            MdInlineStyle::Normal => egui::TextFormat {
                font_id: FontId::proportional(base_size),
                color: base_color,
                ..Default::default()
            },
            MdInlineStyle::Bold => egui::TextFormat {
                font_id: FontId::proportional(base_size),
                color: GOLD_BRIGHT,
                ..Default::default()
            },
            MdInlineStyle::Code => egui::TextFormat {
                font_id: FontId::monospace((base_size - 1.0).max(11.0)),
                color: AZURE,
                background: Color32::from_rgba_unmultiplied(15, 24, 38, 220),
                ..Default::default()
            },
            MdInlineStyle::TierHigh => egui::TextFormat {
                font_id: FontId::monospace((base_size - 1.0).max(11.0)),
                color: JADE,
                background: JADE_SOFT,
                ..Default::default()
            },
            MdInlineStyle::TierMid => egui::TextFormat {
                font_id: FontId::monospace((base_size - 1.0).max(11.0)),
                color: AZURE,
                background: AZURE_SOFT,
                ..Default::default()
            },
            MdInlineStyle::TierLow => egui::TextFormat {
                font_id: FontId::monospace((base_size - 1.0).max(11.0)),
                color: GOLD_BRIGHT,
                background: GOLD_SOFT,
                ..Default::default()
            },
        };
        job.append(seg, 0.0, fmt);
    }
    job
}

/// Zero-dependency Xianxia Markdown renderer for Mentor replies, streaming text, and lore previews.
pub fn render_styled_markdown(ui: &mut egui::Ui, text: &str) {
    let mut prev_blank = true;
    for raw_line in text.lines() {
        match classify_md_line(raw_line) {
            MdLineKind::Blank => {
                if !prev_blank {
                    ui.add_space(4.0);
                    prev_blank = true;
                }
            }
            MdLineKind::Rule => {
                ui.add_space(3.0);
                ui.separator();
                ui.add_space(3.0);
                prev_blank = true;
            }
            MdLineKind::Heading(level, content) => {
                if !prev_blank {
                    ui.add_space(5.0);
                }
                let (sz, col) = match level {
                    1 => (16.5_f32, GOLD_BRIGHT),
                    2 => (15.0_f32, GOLD),
                    _ => (13.8_f32, JADE),
                };
                ui.label(build_inline_layout_job(content, sz, col));
                prev_blank = false;
            }
            MdLineKind::Quote(content) => {
                egui::Frame::none()
                    .fill(Color32::from_rgba_unmultiplied(24, 34, 52, 165))
                    .stroke(Stroke::new(1.0_f32, GOLD.gamma_multiply(0.35)))
                    .rounding(Rounding::same(4.0))
                    .inner_margin(egui::Margin::symmetric(8.0, 4.0))
                    .show(ui, |ui| {
                        ui.label(build_inline_layout_job(content, 12.5, TEXT_PARCHMENT));
                    });
                prev_blank = false;
            }
            MdLineKind::Bullet(content) => {
                ui.horizontal_top(|ui| {
                    ui.add_space(4.0);
                    ui.label(RichText::new("◆").size(10.0).color(GOLD));
                    ui.label(build_inline_layout_job(content, 13.0, TEXT_MAIN));
                });
                prev_blank = false;
            }
            MdLineKind::Numbered(num, content) => {
                ui.horizontal_top(|ui| {
                    ui.add_space(2.0);
                    ui.label(RichText::new(num).size(12.5).color(JADE).strong());
                    ui.label(build_inline_layout_job(content, 13.0, TEXT_MAIN));
                });
                prev_blank = false;
            }
            MdLineKind::Paragraph(content) => {
                ui.label(build_inline_layout_job(content, 13.0, TEXT_MAIN));
                prev_blank = false;
            }
        }
    }
}

/// 高效不区分大小写子串匹配（`needle_lower` 需已转小写）：
/// 中文/纯小写文本与纯 ASCII 文本均零堆分配，仅在含非 ASCII 大写字符时回退到 `to_lowercase()`。
pub fn contains_ignore_case(haystack: &str, needle_lower: &str) -> bool {
    if needle_lower.is_empty() {
        return true;
    }
    if haystack.contains(needle_lower) {
        return true;
    }
    if haystack.is_ascii() && needle_lower.is_ascii() {
        let nb = needle_lower.as_bytes();
        return haystack
            .as_bytes()
            .windows(nb.len())
            .any(|w| w.eq_ignore_ascii_case(nb));
    }
    if !haystack.chars().any(|c| c.is_uppercase()) {
        return false;
    }
    haystack.to_lowercase().contains(needle_lower)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn contains_ignore_case_handles_ascii_and_cjk() {
        assert!(contains_ignore_case("Rust 异步编程", "rust"));
        assert!(contains_ignore_case("《山海经》考据", "山海经"));
        assert!(contains_ignore_case("Muse Immortal UI", "immortal"));
        assert!(!contains_ignore_case("《道德经》", "庄子"));
        assert!(contains_ignore_case("任意文本", ""));
    }

    #[test]
    fn markdown_line_classifier_recognizes_structures() {
        assert_eq!(classify_md_line("  ## 古籍考据  "), MdLineKind::Heading(2, "古籍考据"));
        assert_eq!(classify_md_line("- 第一条线索"), MdLineKind::Bullet("第一条线索"));
        assert_eq!(classify_md_line("1. 查《道藏》"), MdLineKind::Numbered("1.", "查《道藏》"));
        assert_eq!(classify_md_line("> 原文引录"), MdLineKind::Quote("原文引录"));
        assert_eq!(classify_md_line("---"), MdLineKind::Rule);
    }

    #[test]
    fn markdown_inline_parser_highlights_bold_code_and_tiers() {
        let spans = parse_inline_spans("据**《山海经》**[T1]与`fascon_rrf`考证[坊间·T4]。");
        assert!(spans.contains(&("《山海经》", MdInlineStyle::Bold)));
        assert!(spans.contains(&("[T1]", MdInlineStyle::TierHigh)));
        assert!(spans.contains(&("fascon_rrf", MdInlineStyle::Code)));
        assert!(spans.contains(&("[坊间·T4]", MdInlineStyle::TierLow)));
    }
}
