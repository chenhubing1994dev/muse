//! Muse「璇玑 Atelier」Native GPU Companion HUD (live-connected to Muse Status API).
//! Zero extra crate deps: uses std::net::TcpStream for fast local health polling.
//! Run headless snapshot: `./target/debug/hello --snap /tmp/muse-atelier-hud-live.png --scene active`

#![forbid(unsafe_code)]

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

use rune::tok::{motion, type_};
use rune::{AppSpec, Color, Cx, El, col, el, row, text};

struct HudState {
    autopilot: bool,
    sql_engine: String,
    api_online: bool,
    pulse_grade: String,
    pulse_score: String,
    disk_free_gb: String,
    services_label: String,
    approval_label: String,
    refresh_count: u32,
}

struct LivePulse {
    online: bool,
    sql_engine: String,
    grade: String,
    score: String,
    free_gb: String,
    services_label: String,
    approval_label: String,
}

impl Default for HudState {
    fn default() -> Self {
        let p = fetch_live_status();
        Self {
            autopilot: false,
            sql_engine: p.sql_engine,
            api_online: p.online,
            pulse_grade: p.grade,
            pulse_score: p.score,
            disk_free_gb: p.free_gb,
            services_label: p.services_label,
            approval_label: p.approval_label,
            refresh_count: 1,
        }
    }
}

fn fetch_live_status() -> LivePulse {
    let offline = || LivePulse {
        online: false,
        sql_engine: "Turso / WAL 64M".into(),
        grade: "offline".into(),
        score: "--".into(),
        free_gb: "--".into(),
        services_label: "Qwen4 / ComfyUI 待连接".into(),
        approval_label: "AAC 256k / 48kHz".into(),
    };
    let addr_str = std::env::var("MUSE_STATUS_ADDR").unwrap_or_else(|_| "127.0.0.1:8787".into());
    let Ok(addr) = addr_str.parse::<SocketAddr>() else {
        return offline();
    };
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(180)) else {
        return offline();
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(260)));
    let req = format!(
        "GET /api/v1/system/pulse HTTP/1.0\r\nHost: {addr_str}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return offline();
    }
    let mut buf = Vec::with_capacity(4096);
    let _ = stream.take(16384).read_to_end(&mut buf);
    let body = String::from_utf8_lossy(&buf);
    if !body.starts_with("HTTP/1.") || !body.contains(" 200") {
        return offline();
    }
    let sql_engine = extract_json_str(&body, "active_engine")
        .map(|e| format!("{e} (实时)"))
        .unwrap_or_else(|| "sqlite3 (实时)".into());
    let grade = extract_json_str(&body, "grade").unwrap_or_else(|| "unknown".into());
    let score = extract_json_num(&body, "score").unwrap_or_else(|| "--".into());
    let free_gb = extract_json_num(&body, "free_gb").unwrap_or_else(|| "--".into());
    let qwen_up = extract_json_bool(&body, "qwen4_online").unwrap_or(false);
    let comfy_up = extract_json_bool(&body, "comfyui_8188").unwrap_or(false);
    let waiting = extract_json_num(&body, "waiting_approval").unwrap_or_else(|| "0".into());
    let services_label = format!(
        "Qwen4 {} · Comfy {}",
        if qwen_up { "在线" } else { "离线" },
        if comfy_up { "在线" } else { "离线" }
    );
    let approval_label = if waiting == "0" {
        "队列畅通 · 无待审批".into()
    } else {
        format!("{waiting} 项待审批")
    };
    LivePulse {
        online: true,
        sql_engine,
        grade,
        score,
        free_gb,
        services_label,
        approval_label,
    }
}

fn extract_json_bool(haystack: &str, key: &str) -> Option<bool> {
    let needle = format!("\"{key}\"");
    let start = haystack.find(&needle)? + needle.len();
    let rest = haystack[start..].trim_start().strip_prefix(':')?.trim_start();
    if rest.starts_with("true") {
        Some(true)
    } else if rest.starts_with("false") {
        Some(false)
    } else {
        None
    }
}

fn extract_json_num(haystack: &str, key: &str) -> Option<String> {
    let needle = format!("\"{key}\"");
    let start = haystack.find(&needle)? + needle.len();
    let rest = haystack[start..].trim_start().strip_prefix(':')?.trim_start();
    let end = rest
        .find(|ch: char| !(ch.is_ascii_digit() || ch == '.' || ch == '-'))
        .unwrap_or(rest.len());
    (end > 0).then(|| rest[..end].to_string())
}

fn extract_json_str(haystack: &str, key: &str) -> Option<String> {
    let needle = format!("\"{key}\"");
    let start = haystack.find(&needle)? + needle.len();
    let rest = haystack[start..].trim_start();
    let rest = rest.strip_prefix(':')?.trim_start();
    let rest = rest.strip_prefix('"')?;
    let end = rest.find('"')?;
    Some(rest[..end].to_string())
}

fn c(hex: u32) -> Color {
    Color {
        r: ((hex >> 16) & 0xFF) as f32 / 255.0,
        g: ((hex >> 8) & 0xFF) as f32 / 255.0,
        b: (hex & 0xFF) as f32 / 255.0,
        a: 1.0,
    }
}

fn metric_pill(label: &str, value: &str, accent: Color) -> El {
    let tag = text(label).font(type_::SECTION).color(c(0x949DAA));
    let val = text(value).font(type_::BODY).color(accent);
    col()
        .gap(4.0)
        .size(216.0, 62.0)
        .center()
        .radius(10.0)
        .fill(c(0x1B212E))
        .child(tag)
        .child(val)
}

fn view(s: &HudState, _: &mut Cx<HudState>) -> El {
    let bg = c(0x0B0E14);
    let card = c(0x131823);
    let gold = c(0xD4AF73);
    let jade = c(0x6FB8A3);
    let ivory = c(0xFFFDF7);
    let muted = c(0x8C95A6);
    let track_off = c(0x2A3140);

    let eyebrow = text(if s.api_online {
        "MUSE STUDIO · LIVE PULSE CONNECTED"
    } else {
        "MUSE STUDIO · RUNE GPU HUD (OFFLINE)"
    })
    .font(type_::MONO_CAPTION)
    .color(if s.api_online { jade } else { gold });

    let title = text("璇玑 Atelier 控制台").font(type_::TITLE).color(ivory);
    let subtitle = text(if s.api_online {
        format!(
            "脉冲 {} · 就绪 {}/100 · 可用 {} GB · 采样 #{}",
            s.pulse_grade, s.pulse_score, s.disk_free_gb, s.refresh_count
        )
    } else {
        format!(
            "120Hz 原生解析弹簧 · Vulkan 直驱 · 采样 #{}",
            s.refresh_count
        )
    })
    .font(type_::LABEL)
    .color(muted);

    let row1 = row()
        .gap(10.0)
        .child(metric_pill("SQL 双引擎 (54 核心库)", &s.sql_engine, jade))
        .child(metric_pill("本地推理与渲染", &s.services_label, if s.api_online { ivory } else { muted }));

    let row2 = row()
        .gap(10.0)
        .child(metric_pill("任务审批状态", &s.approval_label, if s.approval_label.contains("项待审批") { gold } else { jade }))
        .child(metric_pill("成片母带规格", "Rec.709 · CRF 17", gold));

    let status_text = text(if s.autopilot {
        "自主巡航：已开启"
    } else {
        "自主巡航：待命"
    })
    .font(type_::BODY)
    .color(if s.autopilot { gold } else { ivory });

    let knob = el()
        .key("autopilot_knob")
        .size(18.0, 18.0)
        .radius(9.0)
        .fill(ivory)
        .absolute(if s.autopilot { 18.0 } else { 2.0 }, 2.0);

    let switch = el()
        .key("autopilot_switch")
        .role("switch")
        .label("Autopilot")
        .checked(s.autopilot)
        .focusable(true)
        .size(38.0, 22.0)
        .radius(11.0)
        .fill(if s.autopilot { gold } else { track_off })
        .motion(motion::SNAPPY)
        .on_press(|s: &mut HudState| s.autopilot = !s.autopilot)
        .child(knob);

    let refresh_btn = el()
        .key("refresh_btn")
        .role("button")
        .label("Refresh status")
        .focusable(true)
        .size(64.0, 24.0)
        .center()
        .radius(7.0)
        .fill(c(0x232B3B))
        .on_press(|s: &mut HudState| {
            let p = fetch_live_status();
            s.api_online = p.online;
            s.sql_engine = p.sql_engine;
            s.pulse_grade = p.grade;
            s.pulse_score = p.score;
            s.disk_free_gb = p.free_gb;
            s.services_label = p.services_label;
            s.approval_label = p.approval_label;
            s.refresh_count += 1;
        })
        .child(text("刷新").font(type_::LABEL).color(gold));

    let footer = row()
        .gap(14.0)
        .center()
        .child(status_text)
        .child(switch)
        .child(refresh_btn);

    let panel = col()
        .gap(12.0)
        .center()
        .size(480.0, 276.0)
        .radius(16.0)
        .fill(card)
        .child(eyebrow)
        .child(title)
        .child(subtitle)
        .child(row1)
        .child(row2)
        .child(footer);

    col().w_full().h_full().center().fill(bg).child(panel)
}

fn main() {
    rune::run(AppSpec::<HudState> {
        scenes: &[("active", |s| {
            s.autopilot = true;
            s.api_online = true;
            s.sql_engine = "turso (实时)".into();
        })],
        ..AppSpec::new("Muse Atelier HUD", (520.0, 320.0), HudState::default, view)
    });
}
