//! Muse「璇玑 Atelier」Native GPU Companion HUD Prototype powered by anomalyco/rune.
//! Run headless snapshot: `./target/debug/hello --snap /tmp/muse-atelier-hud.png --scene active`

#![forbid(unsafe_code)]

use rune::tok::{motion, type_};
use rune::{AppSpec, Color, Cx, El, col, el, row, text};

#[derive(Default)]
struct HudState {
    autopilot: bool,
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

    let eyebrow = text("MUSE STUDIO · RUNE GPU HUD")
        .font(type_::MONO_CAPTION)
        .color(gold);
    let title = text("璇玑 Atelier 控制台")
        .font(type_::TITLE)
        .color(ivory);
    let subtitle = text("120Hz 原生解析弹簧 · 零 Chromium · Vulkan 直驱")
        .font(type_::LABEL)
        .color(muted);

    let row1 = row()
        .gap(10.0)
        .child(metric_pill("SQL 双引擎 (17 核心库)", "Turso MVCC / WAL 64M", jade))
        .child(metric_pill("成片母带规格", "Rec.709 · CRF 17", gold));

    let row2 = row()
        .gap(10.0)
        .child(metric_pill("音频与对谈", "AAC 256k / 48kHz", ivory))
        .child(metric_pill("字幕与脚本门禁", "Hook S 级 · CPS 遥测", jade));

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

    let footer = row()
        .gap(14.0)
        .center()
        .child(status_text)
        .child(switch);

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

    col()
        .w_full()
        .h_full()
        .center()
        .fill(bg)
        .child(panel)
}

fn main() {
    rune::run(AppSpec::<HudState> {
        scenes: &[("active", |s| s.autopilot = true)],
        ..AppSpec::new("Muse Atelier HUD", (520.0, 320.0), HudState::default, view)
    });
}
