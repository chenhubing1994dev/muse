#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod adventure;
mod api;
mod app;
mod audio;
mod backend;
mod backup;
mod cosmos;
mod creator;
mod fellowship;
mod gameplay;
mod inspiration;
mod market;
mod metaphysics;
mod models;
mod pet;
mod theme;
mod zen_fusion;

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
    let explicit_url = parse_arg(&args, "--api-url")
        .or_else(|| std::env::var("MUSE_IMMORTAL_API_URL").ok());
    let explicit_token = parse_arg(&args, "--token")
        .or_else(|| std::env::var("MUSE_IMMORTAL_TOKEN").ok())
        .unwrap_or_default();

    // Auto-start embedded local D-drive Muse backend when user double-clicks the EXE directly!
    let mut managed_backend = None;
    let mut startup_err: Option<String> = None;
    let (api_url, token) = if let Some(u) = explicit_url {
        (u, explicit_token)
    } else {
        match backend::start_local_d_drive_backend() {
            Ok(mb) => {
                let u = mb.api_url.clone();
                let t = mb.token.clone();
                managed_backend = Some(mb);
                (u, t)
            }
            Err(e) => {
                startup_err = Some(e);
                ("http://127.0.0.1:8765".to_string(), explicit_token)
            }
        }
    };

    if args.iter().any(|a| a == "--smoke-test") {
        if let Some(err) = startup_err {
            eprintln!("[SMOKE] FAIL (auto-backend): {err}");
            std::process::exit(1);
        }
        let code = match run_smoke_test(&api_url, &token) {
            Ok(()) => {
                println!("[SMOKE] PASS");
                0
            }
            Err(e) => {
                eprintln!("[SMOKE] FAIL: {e}");
                1
            }
        };
        drop(managed_backend);
        std::process::exit(code);
    }

    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("万道纪元 · Muse Immortal")
            .with_inner_size([1360.0, 860.0])
            .with_min_inner_size([360.0, 640.0]),
        ..Default::default()
    };

    eframe::run_native(
        "万道纪元 · Muse Immortal",
        options,
        Box::new(move |cc| {
            theme::install_cjk_fonts(&cc.egui_ctx);
            theme::apply_xianxia_theme(&cc.egui_ctx);
            Ok(Box::new(ImmortalApp::new(
                &cc.egui_ctx,
                api_url,
                token,
                managed_backend,
                startup_err,
            )))
        }),
    )
}
