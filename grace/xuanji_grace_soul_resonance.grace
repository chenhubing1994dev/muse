// grace/xuanji_grace_soul_resonance.grace — 璇玑 · Grace 0.3.8 《灵枢共振》灵魂脉搏与灵感议事原生引擎 (46th Grace ELF · Module #153)
// Capability firewall: fs.Read + fs.Write (persists local soul resonance state in works_dir/.xuanji_soul_resonance.txt)
// Usage: xuanji-grace-soul-resonance <dir> [status|pulse|dream|parliament|symphony|reset]

use std.sys
use std.fs
use std.time

fn json_escape(s: str) -> str {
    let n = s.len()
    var out = ""
    var i: i64 = 0
    while i < n {
        let ch = s.byte_at(i)
        if ch == 34 {
            out = "$out\\\""
        } else if ch == 92 {
            out = "$out\\\\"
        } else if ch >= 32 {
            let sub = s.slice(i, i + 1)
            out = "$out$sub"
        }
        i = i + 1
    }
    out
}

fn clamp_i64(v: i64, lo: i64, hi: i64) -> i64 {
    if v < lo { return lo }
    if v > hi { return hi }
    v
}

fn parse_pos_int(s: str, fallback: i64) -> i64 {
    let n = s.len()
    if n == 0 { return fallback }
    var acc: i64 = 0
    var seen: i64 = 0
    var i: i64 = 0
    while i < n {
        let b = s.byte_at(i)
        if b >= 48 && b <= 57 {
            acc = acc * 10 + (b - 48)
            seen = 1
        }
        i = i + 1
    }
    if seen == 0 { return fallback }
    acc
}

fn extract_line(text: str, target_line: i64) -> str {
    let n = text.len()
    var line_idx: i64 = 0
    var start: i64 = 0
    var i: i64 = 0
    while i <= n {
        let is_end = i == n
        let is_nl = if !is_end { text.byte_at(i) == 10 } else { false }
        if is_end || is_nl {
            if line_idx == target_line {
                return text.slice(start, i)
            }
            line_idx = line_idx + 1
            start = i + 1
        }
        i = i + 1
    }
    ""
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }
    let mode = if argc > 2 { sys.arg(2) } else { "status" }

    let state_path = "$target_dir/.xuanji_soul_resonance.txt"
    var vitality: i64 = 74
    var resonance: i64 = 78
    var clarity: i64 = 76
    var sessions: i64 = 0

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        vitality = clamp_i64(parse_pos_int(extract_line(raw, 0), 74), 0, 100)
        resonance = clamp_i64(parse_pos_int(extract_line(raw, 1), 78), 0, 100)
        clarity = clamp_i64(parse_pos_int(extract_line(raw, 2), 76), 0, 100)
        sessions = parse_pos_int(extract_line(raw, 3), 0)
    }

    var insight = "灵枢脉搏平稳，可随时开启灵机梦境、三省议事或灵韵交响"
    var mutated: i64 = 0

    if mode == "pulse" {
        vitality = clamp_i64(vitality + 8, 0, 100)
        clarity = clamp_i64(clarity + 5, 0, 100)
        sessions = sessions + 1
        insight = "灵魂脉搏校准完成：生命力+8 · 清明度+5（双轨记忆边界完整）"
        mutated = 1
    } else if mode == "dream" {
        resonance = clamp_i64(resonance + 12, 0, 100)
        vitality = clamp_i64(vitality + 4, 0, 100)
        sessions = sessions + 1
        insight = "反常识灵机：把复杂多步流程压缩为单屏零输入瞬时成品，用 0 ms 本地引擎消除等待感"
        mutated = 1
    } else if mode == "parliament" {
        clarity = clamp_i64(clarity + 12, 0, 100)
        resonance = clamp_i64(resonance + 5, 0, 100)
        sessions = sessions + 1
        insight = "三省议事裁决：实干派主抓零依赖交付，审美派守住宋瓷青黛克制，风控派锁死本地读写权限"
        mutated = 1
    } else if mode == "symphony" {
        vitality = clamp_i64(vitality + 7, 0, 100)
        resonance = clamp_i64(resonance + 8, 0, 100)
        clarity = clamp_i64(clarity + 7, 0, 100)
        sessions = sessions + 1
        insight = "五音灵韵交响合鸣：宫商角徵羽同频共振，全链路创意势能拉满"
        mutated = 1
    } else if mode == "reset" {
        vitality = 74
        resonance = 78
        clarity = 76
        sessions = 0
        insight = "灵枢已静心复位，回归澄明初境"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$vitality\n$resonance\n$clarity\n$sessions\n"
        fs.write_text(state_path, payload)
    }

    let avg = (vitality + resonance + clarity) / 3
    var soul_state = "澄明初启 · 蓄势待发"
    if avg >= 92 {
        soul_state = "天人合一 · 灵思泉涌"
    } else if avg >= 82 {
        soul_state = "神清气朗 · 共振巅峰"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let mode_esc = json_escape(mode)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"mode\":\"$mode_esc\",\"vitality\":$vitality,\"resonance\":$resonance,\"clarity\":$clarity,\"sessions\":$sessions,\"soulState\":\"$soul_state\",\"insight\":\"$insight\",\"elapsedMs\":$elapsed}")
    0
}
