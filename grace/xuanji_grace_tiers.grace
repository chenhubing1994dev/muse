// grace/xuanji_grace_tiers.grace — 璇玑 · Grace 0.3.8 体积阶梯与传输带宽预估原生引擎 (31st Grace ELF · Module #109)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-tiers <dir>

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

fn walk_files(dir: str, mut files: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    let n = entries.len()
    var i: i64 = 0
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                walk_files(full, mut files)
            } else {
                files.push(full)
            }
        }
        i = i + 1
    }
}

fn main() -> i64 with fs.Read {
    let t0 = time.unix_ms()
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    walk_files(target_dir, mut files)

    let nf = files.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var micro_count: i64 = 0
    var standard_count: i64 = 0
    var heavy_count: i64 = 0
    var giant_count: i64 = 0

    var i: i64 = 0
    while i < nf {
        let sz = fs.file_size(files.get(i))
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz < 16384 {
                micro_count = micro_count + 1
            } else if sz < 1048576 {
                standard_count = standard_count + 1
            } else if sz < 20971520 {
                heavy_count = heavy_count + 1
            } else {
                giant_count = giant_count + 1
            }
        }
        i = i + 1
    }

    let total_kb = total_bytes / 1024
    // Estimated 100Mbps LAN sync time (~12,500 KB/s) in milliseconds
    let sync_ms = (total_kb * 1000) / 12500

    var tier_profile = "均衡工坊"
    if giant_count > 0 {
        tier_profile = "母带巨匣"
    } else if heavy_count >= 5 {
        tier_profile = "影音重仓"
    } else if total_files > 0 && (micro_count * 100) / total_files >= 70 {
        tier_profile = "轻量灵动"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalKb\":$total_kb,\"microCount\":$micro_count,\"standardCount\":$standard_count,\"heavyCount\":$heavy_count,\"giantCount\":$giant_count,\"syncMs100m\":$sync_ms,\"tierProfile\":\"$tier_profile\",\"elapsedMs\":$elapsed}")
    0
}
