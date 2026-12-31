// grace/xuanji_grace_timeline.grace — 璇玑 · Grace 0.3.8 作品匣创作趋势时间轴原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-timeline <dir>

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
    let now_sec = t0 / 1000
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let d1: i64 = 86400
    let d3: i64 = 259200
    let d7: i64 = 604800
    let d14: i64 = 1209600
    let d30: i64 = 2592000

    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var b_1d: i64 = 0
    var b_3d: i64 = 0
    var b_7d: i64 = 0
    var b_14d: i64 = 0
    var b_30d: i64 = 0
    var b_old: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            let mt = fs.mtime_sec(p)
            let age = now_sec - mt
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if age <= d1 { b_1d = b_1d + 1 }
            else if age <= d3 { b_3d = b_3d + 1 }
            else if age <= d7 { b_7d = b_7d + 1 }
            else if age <= d14 { b_14d = b_14d + 1 }
            else if age <= d30 { b_30d = b_30d + 1 }
            else { b_old = b_old + 1 }
        }
        i = i + 1
    }

    var peak_label = "今日"
    var peak_cnt: i64 = b_1d
    if b_3d > peak_cnt { peak_cnt = b_3d; peak_label = "2-3日" }
    if b_7d > peak_cnt { peak_cnt = b_7d; peak_label = "4-7日" }
    if b_14d > peak_cnt { peak_cnt = b_14d; peak_label = "8-14日" }
    if b_30d > peak_cnt { peak_cnt = b_30d; peak_label = "15-30日" }
    if b_old > peak_cnt { peak_cnt = b_old; peak_label = "30日前" }
    if total_files == 0 { peak_label = "暂无"; peak_cnt = 0 }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"day1\":$b_1d,\"day3\":$b_3d,\"day7\":$b_7d,\"day14\":$b_14d,\"day30\":$b_30d,\"older\":$b_old,\"peakBucket\":\"$peak_label\",\"peakCount\":$peak_cnt,\"elapsedMs\":$elapsed}")
    0
}
