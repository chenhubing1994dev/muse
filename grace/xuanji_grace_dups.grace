// grace/xuanji_grace_dups.grace — 璇玑 · Grace 0.3.8 作品匣同量级重件排查原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-dups <dir>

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

    var size_keys = StrVec.new()
    var non_empty = StrVec.new()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var empty_files: i64 = 0

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            if sz == 0 {
                empty_files = empty_files + 1
            } else {
                size_keys.push("$sz")
                non_empty.push(p)
            }
        }
        i = i + 1
    }

    let m = size_keys.len()
    var dup_groups: i64 = 0
    var dup_files: i64 = 0
    var reclaimable: i64 = 0
    var largest_dup: i64 = 0

    var a: i64 = 0
    while a < m {
        let sa = size_keys.get(a)
        var seen: i64 = 0
        var prev: i64 = 0
        while prev < a {
            if size_keys.get(prev) == sa {
                seen = 1
                prev = a
            } else {
                prev = prev + 1
            }
        }
        if seen == 0 {
            var cnt: i64 = 1
            var b: i64 = a + 1
            while b < m {
                if size_keys.get(b) == sa {
                    cnt = cnt + 1
                }
                b = b + 1
            }
            if cnt > 1 {
                let sz_val = fs.file_size(non_empty.get(a))
                dup_groups = dup_groups + 1
                dup_files = dup_files + cnt
                reclaimable = reclaimable + sz_val * (cnt - 1)
                if sz_val > largest_dup { largest_dup = sz_val }
            }
        }
        a = a + 1
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"emptyFiles\":$empty_files,\"dupGroups\":$dup_groups,\"dupFiles\":$dup_files,\"reclaimableBytes\":$reclaimable,\"largestDupSize\":$largest_dup,\"elapsedMs\":$elapsed}")
    0
}
