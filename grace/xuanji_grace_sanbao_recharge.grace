// grace/xuanji_grace_sanbao_recharge.grace — 璇玑 · Grace 0.3.8 《三宝充能》精气神修养账本原生引擎 (40th Grace ELF Milestone · Module #147)
// Capability firewall: fs.Read + fs.Write (persists local Sanbao ledger in works_dir/.xuanji_sanbao_state.txt)
// Usage: xuanji-grace-sanbao-recharge <dir> [status|jing|qi|shen|boost|reset]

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

    let state_path = "$target_dir/.xuanji_sanbao_state.txt"
    var jing: i64 = 68
    var qi: i64 = 66
    var shen: i64 = 70
    var rounds: i64 = 0

    if fs.exists(state_path) {
        let raw = fs.read_text(state_path)
        jing = clamp_i64(parse_pos_int(extract_line(raw, 0), 68), 0, 100)
        qi = clamp_i64(parse_pos_int(extract_line(raw, 1), 66), 0, 100)
        shen = clamp_i64(parse_pos_int(extract_line(raw, 2), 70), 0, 100)
        rounds = parse_pos_int(extract_line(raw, 3), 0)
    }

    var note = "三宝脉象已同步，可随时采精、纳气、养神"
    var mutated: i64 = 0

    if mode == "jing" {
        jing = clamp_i64(jing + 12, 0, 100)
        qi = clamp_i64(qi + 3, 0, 100)
        shen = clamp_i64(shen + 4, 0, 100)
        rounds = rounds + 1
        note = "采精微休圆满：护目叩齿固本（精+12 气+3 神+4）"
        mutated = 1
    } else if mode == "qi" {
        jing = clamp_i64(jing + 2, 0, 100)
        qi = clamp_i64(qi + 10, 0, 100)
        shen = clamp_i64(shen + 3, 0, 100)
        rounds = rounds + 1
        note = "丹田吐纳圆满：六字诀行气周天（气+10 精+2 神+3）"
        mutated = 1
    } else if mode == "shen" {
        jing = clamp_i64(jing + 4, 0, 100)
        qi = clamp_i64(qi + 5, 0, 100)
        shen = clamp_i64(shen + 15, 0, 100)
        rounds = rounds + 1
        note = "颂钵养神圆满：432Hz清心凝神（神+15 气+5 精+4）"
        mutated = 1
    } else if mode == "boost" {
        jing = clamp_i64(jing + 8, 0, 100)
        qi = clamp_i64(qi + 8, 0, 100)
        shen = clamp_i64(shen + 8, 0, 100)
        rounds = rounds + 1
        note = "三宝合充圆满：五音相生灌顶（精+8 气+8 神+8）"
        mutated = 1
    } else if mode == "reset" {
        jing = 60
        qi = 60
        shen = 60
        rounds = 0
        note = "已归零重修，重新开启今日精气神修养"
        mutated = 1
    }

    if mutated == 1 || !fs.exists(state_path) {
        let payload = "$jing\n$qi\n$shen\n$rounds\n"
        fs.write_text(state_path, payload)
    }

    let avg = (jing + qi + shen) / 3
    var realm = "初养元气 · 渐入佳境"
    if avg >= 92 {
        realm = "三宝圆满 · 精气神合道"
    } else if avg >= 80 {
        realm = "气血充盈 · 神清气爽"
    } else if avg >= 70 {
        realm = "阴阳调和 · 稳步培元"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let mode_esc = json_escape(mode)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"mode\":\"$mode_esc\",\"jing\":$jing,\"qi\":$qi,\"shen\":$shen,\"rounds\":$rounds,\"sanbaoAverage\":$avg,\"realmState\":\"$realm\",\"actionNote\":\"$note\",\"elapsedMs\":$elapsed}")
    0
}
