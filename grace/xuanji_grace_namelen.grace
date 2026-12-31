// grace/xuanji_grace_namelen.grace — 璇玑 · Grace 0.3.8 作品匣路径与命名规范巡检原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-namelen <dir>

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

fn base_name(s: str) -> str {
    let n = s.len()
    var last_slash: i64 = -1
    var i: i64 = 0
    while i < n {
        if s.byte_at(i) == 47 { last_slash = i }
        i = i + 1
    }
    if last_slash >= 0 && last_slash + 1 < n {
        return s.slice(last_slash + 1, n)
    }
    s.slice(0, n)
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
    var ascii_files: i64 = 0
    var utf8_files: i64 = 0
    var space_files: i64 = 0
    var long_path_files: i64 = 0
    var max_path_len: i64 = 0
    var sum_name_len: i64 = 0
    var longest_path = "无"

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let plen = p.len()
        let bn = base_name(p)
        let blen = bn.len()
        total_files = total_files + 1
        sum_name_len = sum_name_len + blen
        if plen > max_path_len {
            max_path_len = plen
            longest_path = p
        }
        if plen > 100 {
            long_path_files = long_path_files + 1
        }
        var has_utf8: i64 = 0
        var has_space: i64 = 0
        var j: i64 = 0
        while j < blen {
            let b = bn.byte_at(j)
            if b >= 128 { has_utf8 = 1 }
            if b == 32 { has_space = 1 }
            j = j + 1
        }
        if has_utf8 == 1 {
            utf8_files = utf8_files + 1
        } else {
            ascii_files = ascii_files + 1
        }
        if has_space == 1 {
            space_files = space_files + 1
        }
        i = i + 1
    }

    var avg_name_len: i64 = 0
    if total_files > 0 {
        avg_name_len = sum_name_len / total_files
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let long_esc = json_escape(longest_path)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalFiles\":$total_files,\"asciiFiles\":$ascii_files,\"utf8Files\":$utf8_files,\"spaceFiles\":$space_files,\"longPathFiles\":$long_path_files,\"maxPathLen\":$max_path_len,\"avgNameLen\":$avg_name_len,\"longestPath\":\"$long_esc\",\"elapsedMs\":$elapsed}")
    0
}
