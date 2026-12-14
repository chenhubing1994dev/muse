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

pub fn apply_responsive_spacing(ctx: &egui::Context) {
    let w = ctx.screen_rect().width();
    let mut style = (*ctx.style()).clone();
    if w < 640.0 {
        style.spacing.item_spacing = Vec2::new(6.0, 6.0);
        style.spacing.button_padding = Vec2::new(10.0, 7.0);
        style.spacing.interact_size = Vec2::new(36.0, 34.0);
    } else if w < 860.0 {
        style.spacing.item_spacing = Vec2::new(8.0, 7.0);
        style.spacing.button_padding = Vec2::new(10.0, 6.0);
        style.spacing.interact_size = Vec2::new(38.0, 30.0);
    } else {
        style.spacing.item_spacing = Vec2::new(8.0, 8.0);
        style.spacing.button_padding = Vec2::new(10.0, 5.0);
        style.spacing.interact_size = Vec2::new(40.0, 22.0);
    }
    ctx.set_style(style);
}

pub fn apply_xianxia_theme(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.panel_fill = BG_DEEP;
    visuals.window_fill = BG_CARD;
    visuals.extreme_bg_color = Color32::from_rgb(7, 11, 18);
    visuals.faint_bg_color = BG_CARD_ALT;
    visuals.selection.bg_fill = GOLD_SOFT;
    visuals.selection.stroke = Stroke::new(1.0_f32, GOLD);
    visuals.widgets.noninteractive.bg_fill = BG_CARD;
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, TEXT_MAIN);
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, BORDER_SUBTLE);
    visuals.widgets.inactive.bg_fill = BG_CARD_ALT;
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, TEXT_MAIN);
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER_SUBTLE);
    visuals.widgets.inactive.rounding = Rounding::same(6.0_f32);
    visuals.widgets.hovered.bg_fill = Color32::from_rgb(30, 46, 68);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, GOLD_BRIGHT);
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, GOLD);
    visuals.widgets.hovered.rounding = Rounding::same(6.0_f32);
    visuals.widgets.active.bg_fill = GOLD_SOFT;
    visuals.widgets.active.fg_stroke = Stroke::new(1.2_f32, GOLD_BRIGHT);
    visuals.widgets.active.bg_stroke = Stroke::new(1.2_f32, GOLD);
    visuals.widgets.active.rounding = Rounding::same(6.0_f32);
    ctx.set_visuals(visuals);

    let mut style = (*ctx.style()).clone();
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
    let resp = egui::Frame::none()
        .fill(BG_CARD)
        .stroke(Stroke::new(1.0_f32, accent.gamma_multiply(0.55)))
        .rounding(Rounding::same(10.0_f32))
        .inner_margin(egui::Margin::same(14.0_f32))
        .show(ui, add_contents);
    draw_corner_ornaments(ui.painter(), resp.response.rect, accent);
    resp.inner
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
