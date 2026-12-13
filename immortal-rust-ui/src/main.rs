mod api;
mod app;
mod models;
mod theme;

use api::ImmortalClient;
use app::ImmortalApp;
use eframe::egui;

fn parse_arg(args: &[String], flag: &str) -> Option<String> {
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1))
        .cloned()
}

fn run_smoke_test(api_url: &str, token: &str) -> Result<(), String> {
    let client = ImmortalClient::new(api_url, token);
    let mut snap = client.fetch_snapshot(None)?;
    println!(
        "[SMOKE] initial snapshot ok={} needs_onboarding={} dao_paths={}",
        snap.ok,
        snap.needs_onboarding,
        snap.dao_paths.len()
    );
    let models = client.fetch_mentor_models(None)?;
    println!(
        "[SMOKE] mentor_models ok={} presets={}",
        models.ok,
        models.preset_models.len()
    );
    if !snap.ok || !models.ok {
        return Err("API returned ok=false".to_string());
    }
    if snap.needs_onboarding {
        let env = client.post_action(
            "/api/v1/immortal/profile",
            serde_json::json!({
                "nickname": "青云测试道友",
                "mentor_persona": "warm_daoist",
                "selected_paths": ["yangsheng_dao", "chuangzuo_dao"],
                "dao_heart": {
                    "vision": "D盘本地测试版端到端冒烟验证",
                    "weekly_hours": 5.0
                }
            }),
        )?;
        if !env.ok {
            return Err("Onboarding POST returned ok=false".to_string());
        }
        snap = client.fetch_snapshot(None)?;
        println!(
            "[SMOKE] post-onboard snapshot ok={} needs_onboarding={} sect_catalog={} founding_eligible={}",
            snap.ok,
            snap.needs_onboarding,
            snap.sect_catalog.len(),
            snap.sect_founding_status.as_ref().map(|s| s.eligible).unwrap_or(false)
        );
    }
    if snap.sect_catalog.len() < 12 {
        return Err(format!("Expected 12 sects, got {}", snap.sect_catalog.len()));
    }
    if snap.sect_founding_status.is_none() {
        return Err("Missing sect_founding_status in snapshot".to_string());
    }
    Ok(())
}

fn main() -> eframe::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let api_url = parse_arg(&args, "--api-url")
        .or_else(|| std::env::var("MUSE_IMMORTAL_API_URL").ok())
        .unwrap_or_else(|| "http://127.0.0.1:8765".to_string());
    let token = parse_arg(&args, "--token")
        .or_else(|| std::env::var("MUSE_IMMORTAL_TOKEN").ok())
        .unwrap_or_default();

    if args.iter().any(|a| a == "--smoke-test") {
        match run_smoke_test(&api_url, &token) {
            Ok(()) => {
                println!("[SMOKE] PASS");
                std::process::exit(0);
            }
            Err(e) => {
                eprintln!("[SMOKE] FAIL: {e}");
                std::process::exit(1);
            }
        }
    }

    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("万道纪元 · Muse Immortal (Rust Native)")
            .with_inner_size([1320.0, 840.0])
            .with_min_inner_size([960.0, 640.0]),
        ..Default::default()
    };

    eframe::run_native(
        "万道纪元 · Muse Immortal",
        options,
        Box::new(move |cc| {
            theme::install_cjk_fonts(&cc.egui_ctx);
            theme::apply_xianxia_theme(&cc.egui_ctx);
            Ok(Box::new(ImmortalApp::new(api_url, token)))
        }),
    )
}
