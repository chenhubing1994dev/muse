// grace/xuanji_grace_recent.grace — 璇玑 · Grace 0.3.8 作品匣近期活跃度窗口统计引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-recent <dir>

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
    let now_sec = t0 / 1000
    let argc = sys.argc()
    let target_dir = if argc > 1 { sys.arg(1) } else { "." }

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let sec_24h: i64 = 86400
    let sec_7d: i64 = 604800
    let sec_30d: i64 = 2592000

    var total_files: i64 = 0
    var count_24h: i64 = 0
    var count_7d: i64 = 0
    var count_30d: i64 = 0
    var bytes_24h: i64 = 0
    var newest_mtime: i64 = 0
    var newest_name = ""

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            let mt = fs.mtime_sec(p)
            total_files = total_files + 1
            let age = now_sec - mt
            if age <= sec_24h {
                count_24h = count_24h + 1
                bytes_24h = bytes_24h + sz
            }
            if age <= sec_7d {
                count_7d = count_7d + 1
            }
            if age <= sec_30d {
                count_30d = count_30d + 1
            }
            if mt > newest_mtime {
                newest_mtime = mt
                newest_name = basename(p)
            }
        }
        i = i + 1
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let name_esc = json_escape(newest_name)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"count24h\":$count_24h,\"count7d\":$count_7d,\"count30d\":$count_30d,\"bytes24h\":$bytes_24h,\"newestName\":\"$name_esc\",\"newestMtime\":$newest_mtime,\"elapsedMs\":$elapsed}")
    0
}
