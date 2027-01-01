// grace/xuanji_grace_immortal_trial.grace — 璇玑 · Grace 0.3.8 《修仙功法与心魔试炼》原生账本引擎 (43rd Grace ELF · 150th Module Milestone!)
// Capability firewall: fs.Read + fs.Write (persists local cultivation ledger in works_dir/.xuanji_immortal_state.txt)
// Usage: xuanji-grace-immortal-trial <dir> [status|meditate|trial|spirit|breakthrough|reset]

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

fn realm_name(idx: i64) -> str {
    if idx == 0 { return "炼气期" }
    if idx == 1 { return "筑基期" }
    if idx == 2 { return "金丹期" }
    if idx == 3 { return "元婴期" }
    if idx == 4 { return "化神期" }
    if idx == 5 { return "合体期" }
    if idx == 6 { return "大乘期" }
    "渡劫飞升"
}

fn realm_need_xp(idx: i64) -> i64 {
    if idx == 0 { return 100 }
    if idx == 1 { return 160 }
    if idx == 2 { return 240 }
    if idx == 3 { return 340 }
    if idx == 4 { return 460 }
    if idx == 5 { return 600 }
    if idx == 6 { return 780 }
    999
}

fn main() -> i64 with fs.Read + fs.Write {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }
    let action = if argc > 2 { sys.arg(2) } else { "status" }

    let state_path = "$target_dir/.xuanji_immortal_state.txt"
    var realm_idx: i64 = 0
    var xp: i64 = 30
    var dao_heart: i64 = 72
    var spirit_power: i64 = 70
    var demons_slain: i64 = 0
    var breakthroughs: i64 = 0

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        realm_idx = clamp_i64(parse_pos_int(extract_line(raw, 0), 0), 0, 7)
        xp = clamp_i64(parse_pos_int(extract_line(raw, 1), 30), 0, 9999)
        dao_heart = clamp_i64(parse_pos_int(extract_line(raw, 2), 72), 0, 100)
        spirit_power = clamp_i64(parse_pos_int(extract_line(raw, 3), 70), 0, 100)
        demons_slain = parse_pos_int(extract_line(raw, 4), 0)
        breakthroughs = parse_pos_int(extract_line(raw, 5), 0)
    }

    var note = "仙途脉象已同步，随时可吐纳、斩心魔、调灵根或破境渡劫"
    var mutated: i64 = 0

    if action == "meditate" {
        xp = xp + 18
        dao_heart = clamp_i64(dao_heart + 6, 0, 100)
        spirit_power = clamp_i64(spirit_power + 5, 0, 100)
        note = "打坐吐纳周天圆满：修为+18 · 道心+6 · 灵力+5"
        mutated = 1
    } else if action == "trial" {
        xp = xp + 24
        dao_heart = clamp_i64(dao_heart + 12, 0, 100)
        demons_slain = demons_slain + 1
        note = "心魔试炼获胜：斩除心魔+1 · 修为+24 · 道心+12"
        mutated = 1
    } else if action == "spirit" {
        xp = xp + 16
        spirit_power = clamp_i64(spirit_power + 14, 0, 100)
        dao_heart = clamp_i64(dao_heart + 4, 0, 100)
        note = "五行灵根调和圆满：灵力+14 · 修为+16 · 道心+4"
        mutated = 1
    } else if action == "breakthrough" {
        let need = realm_need_xp(realm_idx)
        if realm_idx < 7 && xp >= need {
            xp = xp - need
            realm_idx = realm_idx + 1
            breakthroughs = breakthroughs + 1
            dao_heart = clamp_i64(dao_heart + 10, 0, 100)
            spirit_power = clamp_i64(spirit_power + 10, 0, 100)
            let new_r = realm_name(realm_idx)
            note = "天劫已过！成功破境晋升「$new_r」· 道心+10 · 灵力+10"
        } else if realm_idx >= 7 {
            xp = xp + 30
            dao_heart = 100
            spirit_power = 100
            note = "已证渡劫飞升之境，继续积蓄无上道果（修为+30）"
        } else {
            xp = xp + 28
            let remain = if need > xp { need - xp } else { 0 }
            note = "蓄力冲击境界：修为+28（距下重境界尚需 $remain 修为）"
        }
        mutated = 1
    } else if action == "reset" {
        realm_idx = 0
        xp = 30
        dao_heart = 72
        spirit_power = 70
        demons_slain = 0
        breakthroughs = 0
        note = "已散功重修道基，重归炼气期初心"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$realm_idx\n$xp\n$dao_heart\n$spirit_power\n$demons_slain\n$breakthroughs\n"
        fs.write_text(state_path, payload)
    }

    let r_name = realm_name(realm_idx)
    let next_need = realm_need_xp(realm_idx)
    let pct = clamp_i64((xp * 100) / next_need, 0, 100)
    let power_index = clamp_i64((dao_heart + spirit_power) / 2 + realm_idx * 4, 0, 100)
    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let act_esc = json_escape(action)

    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"action\":\"$act_esc\",\"realmIndex\":$realm_idx,\"realmName\":\"$r_name\",\"xp\":$xp,\"nextRealmXp\":$next_need,\"progressPct\":$pct,\"daoHeart\":$dao_heart,\"spiritPower\":$spirit_power,\"demonsSlain\":$demons_slain,\"breakthroughs\":$breakthroughs,\"powerIndex\":$power_index,\"actionNote\":\"$note\",\"elapsedMs\":$elapsed}")
    0
}
