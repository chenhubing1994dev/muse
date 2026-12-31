// grace/xuanji_grace_buckets.grace — 璇玑 · Grace 0.3.8 作品匣体积量级分布原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-buckets <dir>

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

    let k4: i64 = 4096
    let k64: i64 = 65536
    let m1: i64 = 1048576
    let m16: i64 = 16777216

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var c_tiny: i64 = 0
    var c_small: i64 = 0
    var c_med: i64 = 0
    var c_large: i64 = 0
    var c_huge: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz < k4 { c_tiny = c_tiny + 1 }
            else if sz < k64 { c_small = c_small + 1 }
            else if sz < m1 { c_med = c_med + 1 }
            else if sz < m16 { c_large = c_large + 1 }
            else { c_huge = c_huge + 1 }
        }
        i = i + 1
    }

    let avg_bytes: i64 = if total_files > 0 { total_bytes / total_files } else { 0 }
    var dom_label = "微件(<4K)"
    var dom_cnt: i64 = c_tiny
    if c_small > dom_cnt { dom_cnt = c_small; dom_label = "小件(4-64K)" }
    if c_med > dom_cnt { dom_cnt = c_med; dom_label = "中件(64K-1M)" }
    if c_large > dom_cnt { dom_cnt = c_large; dom_label = "大件(1-16M)" }
    if c_huge > dom_cnt { dom_cnt = c_huge; dom_label = "巨件(>=16M)" }
    if total_files == 0 { dom_label = "暂无"; dom_cnt = 0 }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"avgBytes\":$avg_bytes,\"tiny\":$c_tiny,\"small\":$c_small,\"medium\":$c_med,\"large\":$c_large,\"huge\":$c_huge,\"dominantTier\":\"$dom_label\",\"dominantCount\":$dom_cnt,\"elapsedMs\":$elapsed}")
    0
}
