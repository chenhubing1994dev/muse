use crate::models::GrowthDimension;
use eframe::egui::{self, Color32, FontData, FontDefinitions, FontFamily, Pos2, Rounding, Stroke, Vec2};
use std::f32::consts::{PI, TAU};

pub const BG_DEEP: Color32 = Color32::from_rgb(9, 12, 18);
pub const BG_SIDEBAR: Color32 = Color32::from_rgb(13, 18, 28);
pub const BG_CARD: Color32 = Color32::from_rgb(19, 26, 39);
pub const BG_CARD_ALT: Color32 = Color32::from_rgb(24, 34, 52);
pub const BORDER_SUBTLE: Color32 = Color32::from_rgb(38, 52, 76);

pub const GOLD: Color32 = Color32::from_rgb(234, 179, 8);
pub const GOLD_SOFT: Color32 = Color32::from_rgb(66, 51, 18);
pub const JADE: Color32 = Color32::from_rgb(45, 212, 191);
pub const JADE_SOFT: Color32 = Color32::from_rgb(18, 58, 56);
pub const AZURE: Color32 = Color32::from_rgb(56, 189, 248);
pub const AZURE_SOFT: Color32 = Color32::from_rgb(20, 48, 68);
pub const CRIMSON: Color32 = Color32::from_rgb(248, 113, 113);
pub const CRIMSON_SOFT: Color32 = Color32::from_rgb(68, 25, 30);
pub const VIOLET: Color32 = Color32::from_rgb(167, 139, 250);

pub const TEXT_MAIN: Color32 = Color32::from_rgb(241, 245, 249);
pub const TEXT_MUTED: Color32 = Color32::from_rgb(148, 163, 184);

pub fn install_cjk_fonts(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    let candidates = [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ];
    for path in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            fonts
                .font_data
                .insert("cjk_system".to_owned(), FontData::from_owned(bytes));
            if let Some(fam) = fonts.families.get_mut(&FontFamily::Proportional) {
                fam.insert(0, "cjk_system".to_owned());
            }
            if let Some(fam) = fonts.families.get_mut(&FontFamily::Monospace) {
                fam.insert(0, "cjk_system".to_owned());
            }
            break;
        }
    }
    ctx.set_fonts(fonts);
}

pub fn apply_xianxia_theme(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.panel_fill = BG_DEEP;
    visuals.window_fill = BG_CARD;
    visuals.extreme_bg_color = Color32::from_rgb(7, 10, 15);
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
    visuals.widgets.hovered.bg_fill = Color32::from_rgb(33, 47, 72);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, GOLD);
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, GOLD);
    visuals.widgets.hovered.rounding = Rounding::same(6.0_f32);
    visuals.widgets.active.bg_fill = GOLD_SOFT;
    visuals.widgets.active.fg_stroke = Stroke::new(1.2_f32, GOLD);
    visuals.widgets.active.bg_stroke = Stroke::new(1.2_f32, GOLD);
    visuals.widgets.active.rounding = Rounding::same(6.0_f32);
    ctx.set_visuals(visuals);

    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = Vec2::new(10.0, 8.0);
    style.spacing.button_padding = Vec2::new(10.0, 5.0);
    ctx.set_style(style);
}

pub fn xianxia_card<R>(
    ui: &mut egui::Ui,
    accent: Color32,
    add_contents: impl FnOnce(&mut egui::Ui) -> R,
) -> R {
    egui::Frame::none()
        .fill(BG_CARD)
        .stroke(Stroke::new(1.0_f32, accent.gamma_multiply(0.45)))
        .rounding(Rounding::same(10.0_f32))
        .inner_margin(egui::Margin::same(14.0_f32))
        .show(ui, add_contents)
        .inner
}

pub fn pill(ui: &mut egui::Ui, text: &str, bg: Color32, fg: Color32) {
    egui::Frame::none()
        .fill(bg)
        .stroke(Stroke::new(1.0_f32, fg.gamma_multiply(0.5)))
        .rounding(Rounding::same(12.0_f32))
        .inner_margin(egui::Margin::symmetric(8.0, 2.0))
        .show(ui, |ui| {
            ui.label(egui::RichText::new(text).size(11.5).color(fg));
        });
}

pub fn gold_button(ui: &mut egui::Ui, text: &str) -> egui::Response {
    ui.add(
        egui::Button::new(egui::RichText::new(text).color(BG_DEEP).strong())
            .fill(GOLD)
            .rounding(Rounding::same(6.0)),
    )
}

pub fn jade_button(ui: &mut egui::Ui, text: &str) -> egui::Response {
    ui.add(
        egui::Button::new(egui::RichText::new(text).color(BG_DEEP).strong())
            .fill(JADE)
            .rounding(Rounding::same(6.0)),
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
    let size = Vec2::new(178.0, 178.0);
    let (rect, _resp) = ui.allocate_exact_size(size, egui::Sense::hover());
    let painter = ui.painter_at(rect);
    let center = rect.center();
    let radius = 72.0;

    // Outer faint aura
    let pulse = if reduce_motion {
        1.0
    } else {
        let t = ui.input(|i| i.time) as f32;
        0.92 + 0.08 * (t * 2.0).sin()
    };
    painter.circle_filled(
        center,
        radius + 10.0,
        Color32::from_rgba_unmultiplied(234, 179, 8, (18.0 * pulse) as u8),
    );
    painter.circle_filled(center, radius, BG_CARD_ALT);
    painter.circle_stroke(center, radius, Stroke::new(5.0_f32, BORDER_SUBTLE));

    // Progress arc
    let frac = (progress_pct / 100.0).clamp(0.0, 1.0) as f32;
    let segments = ((frac * 64.0).round() as usize).max(1);
    if frac > 0.005 {
        let mut pts = Vec::with_capacity(segments + 1);
        for i in 0..=segments {
            let a = -PI / 2.0 + (i as f32 / segments as f32) * frac * TAU;
            pts.push(Pos2::new(center.x + radius * a.cos(), center.y + radius * a.sin()));
        }
        painter.add(egui::Shape::line(pts, Stroke::new(6.0_f32, GOLD)));
    }

    // Inner rune ring
    painter.circle_stroke(
        center,
        radius - 11.0,
        Stroke::new(1.0_f32, JADE.gamma_multiply(0.35)),
    );

    // Center typography
    painter.text(
        Pos2::new(center.x, center.y - 24.0),
        egui::Align2::CENTER_CENTER,
        format!("Lv.{level}"),
        egui::FontId::proportional(13.0),
        JADE,
    );
    painter.text(
        Pos2::new(center.x, center.y - 2.0),
        egui::Align2::CENTER_CENTER,
        realm_name,
        egui::FontId::proportional(19.0),
        GOLD,
    );
    painter.text(
        Pos2::new(center.x, center.y + 22.0),
        egui::Align2::CENTER_CENTER,
        format!("道果 {total_score}"),
        egui::FontId::proportional(13.0),
        TEXT_MAIN,
    );
    painter.text(
        Pos2::new(center.x, center.y + 40.0),
        egui::Align2::CENTER_CENTER,
        next_label,
        egui::FontId::proportional(10.5),
        TEXT_MUTED,
    );
}

pub fn draw_dimension_radar(ui: &mut egui::Ui, dimensions: &[GrowthDimension]) {
    let size = Vec2::new(230.0, 200.0);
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

    // Web rings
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
            Stroke::new(1.0_f32, BORDER_SUBTLE),
        ));
    }

    // Spokes + labels
    let mut data_pts = Vec::with_capacity(count);
    for (i, dim) in dimensions.iter().enumerate() {
        let a = -PI / 2.0 + (i as f32 / count as f32) * TAU;
        let outer = Pos2::new(center.x + max_r * a.cos(), center.y + max_r * a.sin());
        painter.line_segment([center, outer], Stroke::new(1.0_f32, BORDER_SUBTLE));

        let ratio = ((dim.score as f32) / max_score).clamp(0.12, 1.0);
        let p = Pos2::new(
            center.x + max_r * ratio * a.cos(),
            center.y + max_r * ratio * a.sin(),
        );
        data_pts.push(p);

        let label_pos = Pos2::new(
            center.x + (max_r + 22.0) * a.cos(),
            center.y + (max_r + 16.0) * a.sin(),
        );
        painter.text(
            label_pos,
            egui::Align2::CENTER_CENTER,
            format!("{} {}", dim.name, dim.score),
            egui::FontId::proportional(11.0),
            TEXT_MAIN,
        );
    }

    if data_pts.len() >= 3 {
        painter.add(egui::Shape::convex_polygon(
            data_pts.clone(),
            Color32::from_rgba_unmultiplied(45, 212, 191, 48),
            Stroke::new(2.0_f32, JADE),
        ));
        for pt in data_pts {
            painter.circle_filled(pt, 3.2, GOLD);
        }
    }
}
