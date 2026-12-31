// grace/xuanji_grace_depth.grace — 璇玑 · Grace 0.3.8 作品匣层级拓扑原生引擎
// Capability firewall: strictly fs.Read only (zero disk writes)
// Usage: xuanji-grace-depth <dir>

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

fn count_slashes(s: str) -> i64 {
    let n = s.len()
    var c: i64 = 0
    var i: i64 = 0
    while i < n {
        if s.byte_at(i) == 47 { c = c + 1 }
        i = i + 1
    }
    c
}

fn walk_tree(dir: str, mut files: StrVec, mut dirs: StrVec) with fs.Read {
    if !fs.exists(dir) || !fs.is_dir(dir) { return }
    let entries = fs.list_dir(dir)
    var i: i64 = 0
    let n = entries.len()
    while i < n {
        let name = entries.get(i)
        if name.len() > 0 && name.byte_at(0) != 46 {
            let full = "$dir/$name"
            if fs.is_dir(full) {
                dirs.push(full)
                walk_tree(full, mut files, mut dirs)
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
    var dirs = StrVec.new()
    walk_tree(target_dir, mut files, mut dirs)

    let base_slashes = count_slashes(target_dir) + 1
    var total_dirs: i64 = dirs.len()
    var total_files: i64 = 0
    var total_bytes: i64 = 0
    var root_files: i64 = 0
    var nested_files: i64 = 0
    var max_depth: i64 = 0
    var deepest_name = "根目录"

    var di: i64 = 0
    while di < total_dirs {
        let dp = dirs.get(di)
        let d = count_slashes(dp) - base_slashes + 1
        if d > max_depth {
            max_depth = d
            deepest_name = dp
        }
        di = di + 1
    }

    let n = files.len()
    var i: i64 = 0
    while i < n {
        let p = files.get(i)
        let sz = fs.file_size(p)
        if sz >= 0 {
            total_files = total_files + 1
            total_bytes = total_bytes + sz
            let d = count_slashes(p) - base_slashes
            if d <= 0 {
                root_files = root_files + 1
            } else {
                nested_files = nested_files + 1
                if d > max_depth {
                    max_depth = d
                    deepest_name = p
                }
            }
        }
        i = i + 1
    }

    let elapsed = time.unix_ms() - t0
    let dir_esc = json_escape(target_dir)
    let deep_esc = json_escape(deepest_name)
    println("{\"engine\":\"grace-0.3.8\",\"dir\":\"$dir_esc\",\"totalDirs\":$total_dirs,\"totalFiles\":$total_files,\"totalBytes\":$total_bytes,\"rootFiles\":$root_files,\"nestedFiles\":$nested_files,\"maxDepth\":$max_depth,\"deepestPath\":\"$deep_esc\",\"elapsedMs\":$elapsed}")
    0
}
