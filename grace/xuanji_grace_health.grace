// grace/xuanji_grace_health.grace — 璇玑 · Grace 0.3.8 作品匣健康体检原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-health <dir>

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

fn basename(path: str) -> str {
    let n = path.len()
    var last: i64 = -1
    var i: i64 = 0
    while i < n {
        if path.byte_at(i) == 47 { last = i }
        i = i + 1
    }
    if last >= 0 && last + 1 < n {
        return path.slice(last + 1, n)
    }
    path.slice(0, n)
}

fn collect_files(dir: str, mut out: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    let n = entries.len()
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                collect_files(full, mut out)
            } else {
                out.push(full)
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
    collect_files(target_dir, mut files)

    let large_threshold: i64 = 10485760 // 10 MiB
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var empty_count: i64 = 0
    var large_count: i64 = 0
    var largest_bytes: i64 = 0
    var largest_name = ""

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz == 0 {
                empty_count = empty_count + 1
            }
            if sz >= large_threshold {
                large_count = large_count + 1
            }
            if sz > largest_bytes {
                largest_bytes = sz
                largest_name = basename(p)
            }
        }
        i = i + 1
    }

    var score: i64 = 100 - empty_count * 5 - large_count * 3
    if score < 40 { score = 40 }
    if score > 100 { score = 100 }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let name_esc = json_escape(largest_name)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"emptyCount\":$empty_count,\"largeCount\":$large_count,\"largestBytes\":$largest_bytes,\"largestName\":\"$name_esc\",\"healthScore\":$score,\"elapsedMs\":$elapsed}")
    0
}
