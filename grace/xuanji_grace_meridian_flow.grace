// grace/xuanji_grace_meridian_flow.grace — 璇玑 · Grace 0.3.8 《功夫经脉》任督二脉周天畅通度原生引擎 (35th Grace ELF · Module #129)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-meridian-flow <dir>

use std.sys
use std.fs
use std.time
use std.collections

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

fn walk_meridian(dir: str, depth: i64, mut stats: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                stats.push("D:$depth:$name")
                walk_meridian(full, depth + 1, mut stats)
            } else {
                stats.push("F:$depth:$name")
            }
        }
        i = i + 1
    }
}

fn parse_depth(entry: str) -> i64 {
    if entry.len() < 3 { return 0 }
    let ch = entry.byte_at(2)
    if ch >= 48 && ch <= 57 { return ch - 48 }
    0
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var stats = StrVec.new()
    walk_meridian(target_dir, 1, mut stats)

    let ns = stats.len()
    var dir_count: i64 = 0
    var file_count: i64 = 0
    var max_depth: i64 = 0
    var blocked_nodes: i64 = 0

    var i: i64 = 0
    while i < ns {
        let row = stats.get(i)
        let d = parse_depth(row)
        if d > max_depth { max_depth = d }
        if row.len() > 0 && row.byte_at(0) == 68 {
            dir_count = dir_count + 1
        } else {
            file_count = file_count + 1
            if d >= 6 {
                blocked_nodes = blocked_nodes + 1
            }
        }
        i = i + 1
    }

    var meridian_score: i64 = 98
    if max_depth >= 7 {
        meridian_score = meridian_score - 12
    } else if max_depth >= 5 {
        meridian_score = meridian_score - 5
    }
    if blocked_nodes > 0 {
        meridian_score = meridian_score - blocked_nodes
    }
    if meridian_score < 60 { meridian_score = 60 }

    var cycle_state = "大周天圆满"
    var breathing_mantra = "气沉丹田 · 任督自通 · 动静如一"
    if meridian_score < 85 {
        cycle_state = "小周天疏通"
        breathing_mantra = "松肩坠肘 · 逐层理气 · 去繁就简"
    } else if file_count == 0 {
        cycle_state = "百会初开"
        breathing_mantra = "虚领顶劲 · 静待万象落匣"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"dirCount\":$dir_count,\"fileCount\":$file_count,\"maxDepth\":$max_depth,\"blockedNodes\":$blocked_nodes,\"meridianScore\":$meridian_score,\"cycleState\":\"$cycle_state\",\"breathingMantra\":\"$breathing_mantra\",\"elapsedMs\":$elapsed}")
    0
}
