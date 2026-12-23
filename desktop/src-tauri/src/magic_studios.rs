//! Pure-Rust embedded renderer for the 4 神奇的按钮 offline interactive studios.
//!
//! Serves HTML/Canvas/SVG studios directly from the compiled Tauri binary via
//! `include_str!` — zero Python process, zero HTTP round-trip, instant offline launch.

use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct MagicStudioPayload {
    pub slug: String,
    pub title: String,
    pub theme: String,
    pub copy_text: String,
    pub html: String,
}

fn theme_vars(theme: &str) -> &'static str {
    match theme {
        "calm_warm" => ":root{--bg:#f7f2e8;--card:#fffdf8;--panel:#efe7d8;--hair:#e2d7c3;--accent:#c26a3d;--accent-hi:#9f5129;--accent-soft:#f8ebe2;--ink:#342a21;--ivory:#342a21;--muted:#6e6052;--gold:#b45e33;--gold-hi:#8f441f;--ok:#2f855a;--shadow:0 8px 26px rgba(52,42,33,.07)}",
        "social_pop" => ":root{--bg:#fff4ec;--card:#ffffff;--panel:#ffe9df;--hair:#f7cfc0;--accent:#ef5b47;--accent-hi:#d6412d;--accent-soft:#fff0eb;--ink:#1f1b2e;--ivory:#1f1b2e;--muted:#615a72;--gold:#ef5b47;--gold-hi:#c83420;--ok:#10b981;--shadow:0 12px 32px rgba(239,91,71,.12)}",
        "night_soft" => ":root{--bg:#121722;--card:#1a2130;--panel:#151b28;--hair:#2a3447;--accent:#6aa9ff;--accent-hi:#93c1ff;--accent-soft:rgba(106,169,255,.14);--ink:#e6edf5;--ivory:#e6edf5;--muted:#9aa7b8;--gold:#6aa9ff;--gold-hi:#93c1ff;--ok:#4ec992;--shadow:0 14px 36px rgba(0,0,0,.32)}",
        _ => ":root{--bg:#f6f8fb;--card:#ffffff;--panel:#f0f3f8;--hair:#e2e8f0;--accent:#2563eb;--accent-hi:#1d4ed8;--accent-soft:#eff6ff;--ink:#0f172a;--ivory:#0f172a;--muted:#526071;--gold:#2563eb;--gold-hi:#1e40af;--ok:#059669;--shadow:0 8px 28px rgba(15,23,42,.06)}",
    }
}

fn inject_theme(html: &str, theme: &str) -> String {
    let vars = theme_vars(theme);
    let override_tag = format!("<style id=\"rust-theme-override\">{vars}</style></head>");
    html.replacen("</head>", &override_tag, 1)
}

#[tauri::command]
pub fn render_magic_studio(slug: String, theme: Option<String>) -> Result<MagicStudioPayload, String> {
    let (title, default_theme, copy_text, raw_html) = match slug.as_str() {
        "gift_card_studio" => (
            "一键送礼神卡",
            "social_pop",
            "给你准备了一张专属惊喜卡，点开就能拆信封看隐藏彩蛋。",
            include_str!("../assets/studios/gift_card_studio.html"),
        ),
        "date_night_wheel" => (
            "一键约会神策",
            "social_pop",
            "今晚安排好了，别再纠结吃啥去哪，直接按这张路线卡走！",
            include_str!("../assets/studios/date_night_wheel.html"),
        ),
        "fest_redpacket_game" => (
            "一键节日炸场",
            "social_pop",
            "来刮一张节日幸运卡，看看今晚谁手气最旺！",
            include_str!("../assets/studios/fest_redpacket_game.html"),
        ),
        "destiny_soul_card" => (
            "一键人格高光卡",
            "calm_warm",
            "刚测出我的灵魂高光卡，五维雷达图和签诗太准了。",
            include_str!("../assets/studios/destiny_soul_card.html"),
        ),
        _ => return Err(format!("unknown magic studio: {slug}")),
    };

    let eff_theme = match theme.as_deref() {
        Some(t @ ("trust_light" | "calm_warm" | "social_pop" | "night_soft")) => t,
        _ => default_theme,
    };

    Ok(MagicStudioPayload {
        slug,
        title: title.to_string(),
        theme: eff_theme.to_string(),
        copy_text: copy_text.to_string(),
        html: inject_theme(raw_html, eff_theme),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_four_studios_render_with_theme_override() {
        for slug in [
            "gift_card_studio",
            "date_night_wheel",
            "fest_redpacket_game",
            "destiny_soul_card",
        ] {
            let payload = render_magic_studio(slug.to_string(), Some("night_soft".to_string()))
                .expect("studio should render");
            assert!(payload.html.len() > 4000);
            assert!(payload.html.contains("rust-theme-override"));
            assert_eq!(payload.theme, "night_soft");
        }
    }
}
