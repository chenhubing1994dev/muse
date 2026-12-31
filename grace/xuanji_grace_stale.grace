// grace/xuanji_grace_stale.grace — 璇玑 · Grace 0.3.8 作品匣零字节与大档巡检原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-stale <dir>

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
    var empty_files: i64 = 0
    var tiny_files: i64 = 0
    var large_files: i64 = 0
    var largest_bytes: i64 = 0
    var largest_path = "无"
    var sample_empty = "无空档"

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz == 0 {
                if empty_files == 0 {
                    sample_empty = p
                }
                empty_files = empty_files + 1
            } else if sz <= 1024 {
                tiny_files = tiny_files + 1
            }
            if sz >= 1048576 {
                large_files = large_files + 1
            }
            if sz > largest_bytes {
                largest_bytes = sz
                largest_path = p
            }
        }
        i = i + 1
    }

    var clean_score: i64 = 100 - empty_files * 12 - large_files * 2
    if clean_score < 0 { clean_score = 0 }
    if clean_score > 100 { clean_score = 100 }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let large_esc = json_escape(largest_path)
    let empty_esc = json_escape(sample_empty)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"emptyFiles\":$empty_files,\"tinyFiles\":$tiny_files,\"largeFiles\":$large_files,\"largestBytes\":$largest_bytes,\"largestPath\":\"$large_esc\",\"sampleEmpty\":\"$empty_esc\",\"cleanScore\":$clean_score,\"elapsedMs\":$elapsed}")
    0
}
