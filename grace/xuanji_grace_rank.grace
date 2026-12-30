// grace/xuanji_grace_rank.grace — 璇玑 · Grace 0.3.8 作品匣多维排序与体积/时间排行引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-rank <dir> [size|mtime|name]

use std.sys
use std.fs
use std.time
use std.str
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
    let sort_mode = if argc > 2 { str.to_lower(sys.arg(2)) } else { "size" }

    var files = StrVec.new()
    collect_files(target_dir, mut files)

    let n = files.len()
    var total_bytes: i64 = 0
    var max_size: i64 = 0
    var newest_mtime: i64 = 0
    var count: i64 = 0
    var valid_paths = StrVec.new()

    var i: i64 = 0
    while i < n {
        let path = files.get(i)
        let sz = fs.file_size(path)
        if sz >= 0 {
            let mt = fs.mtime_sec(path)
            valid_paths.push(path)
            total_bytes = total_bytes + sz
            if sz > max_size { max_size = sz }
            if mt > newest_mtime { newest_mtime = mt }
            count = count + 1
        }
        i = i + 1
    }

    // Select top-K (up to 12) entries directly using a picked StrVec (zero Vec[i64] lowering quirks)
    let top_k = if count < 12 { count } else { 12 }
    var picked = StrVec.new()
    var items_json = ""
    var k: i64 = 0
    while k < top_k {
        var best_idx: i64 = -1
        var best_size: i64 = -1
        var best_mtime: i64 = -1
        var best_name = ""
        var j: i64 = 0
        while j < count {
            let p = valid_paths.get(j)
            var already = false
            var pi: i64 = 0
            let pn = picked.len()
            while pi < pn {
                if picked.get(pi) == p {
                    already = true
                    break
                }
                pi = pi + 1
            }
            if !already {
                let sz = fs.file_size(p)
                let mt = fs.mtime_sec(p)
                let nm = basename(p)
                var better = best_idx < 0
                if !better {
                    if sort_mode == "mtime" {
                        if mt > best_mtime { better = true }
                    } else if sort_mode == "name" {
                        if str.to_lower(nm) < str.to_lower(best_name) { better = true }
                    } else {
                        if sz > best_size { better = true }
                    }
                }
                if better {
                    best_idx = j
                    best_size = sz
                    best_mtime = mt
                    best_name = nm
                }
            }
            j = j + 1
        }
        if best_idx < 0 { break }
        picked.push(valid_paths.get(best_idx))
        let jname = json_escape(best_name)
        let entry = "{\"rank\":$k,\"name\":\"$jname\",\"size_bytes\":$best_size,\"mtime\":$best_mtime}"
        if k > 0 {
            items_json = "$items_json,$entry"
        } else {
            items_json = entry
        }
        k = k + 1
    }

    let avg_bytes = if count > 0 { total_bytes / count } else { 0 }
    let elapsed = time.unix_ms() - t0
    let jdir = json_escape(target_dir)
    let jmode = json_escape(sort_mode)

    println("{\"engine\":\"grace-0.3.8-rank\",\"dir\":\"$jdir\",\"sort_mode\":\"$jmode\",\"total_files\":$count,\"total_bytes\":$total_bytes,\"avg_bytes\":$avg_bytes,\"max_bytes\":$max_size,\"newest_mtime\":$newest_mtime,\"items\":[$items_json],\"elapsed_ms\":$elapsed}")
    0
}
