// grace/xuanji_grace_balance.grace — 璇玑 · Grace 0.3.8 作品匣体量均衡度与重心偏斜分析原生引擎 (23rd Grace ELF · 94模块)
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-balance <dir>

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
    var i: i64 = 0
    let n = entries.len()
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

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var min_bytes: i64 = -1
    var max_bytes: i64 = 0
    var tiny_count: i64 = 0
    var heavy_count: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if min_bytes < 0 || sz < min_bytes { min_bytes = sz }
            if sz > max_bytes { max_bytes = sz }
            if sz < 4096 { tiny_count = tiny_count + 1 }
            if sz > 262144 { heavy_count = heavy_count + 1 }
        }
        i = i + 1
    }

    if min_bytes < 0 { min_bytes = 0 }
    var avg_bytes: i64 = 0
    var top1_pct: i64 = 0
    if total_files > 0 {
        avg_bytes = total_bytes / total_files
    }
    if total_bytes > 0 {
        top1_pct = (max_bytes * 100) / total_bytes
    }

    var score: i64 = 100
    if top1_pct > 50 {
        score = score - (top1_pct - 50)
    }
    if total_files > 0 && (tiny_count * 100) / total_files > 80 {
        score = score - 12
    }
    if score < 10 { score = 10 }

    var status = "匀称"
    if top1_pct >= 60 {
        status = "偏重"
    } else if total_files > 0 && (tiny_count * 100) / total_files >= 85 {
        status = "微精"
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"minBytes\":$min_bytes,\"maxBytes\":$max_bytes,\"avgBytes\":$avg_bytes,\"top1SharePct\":$top1_pct,\"tinyCount\":$tiny_count,\"heavyCount\":$heavy_count,\"balanceScore\":$score,\"status\":\"$status\",\"elapsedMs\":$elapsed}")
    0
}
